import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

WORKTREE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = WORKTREE_ROOT / "game-client" / "assets" / "models" / "env" / "maro-bell-v3" / "kit"
MAX_GLB_BYTES = 3 * 1024 * 1024

MATERIAL_SPECS = {
    "mat_plaster": {"hex": "#EFE6D6", "roughness": 0.86, "uv_m": 2.4},
    "mat_stone_plinth": {"hex": "#C8B99F", "roughness": 0.84, "uv_m": 2.0},
    "mat_ashlar": {"hex": "#DED2BC", "roughness": 0.80, "uv_m": 2.0},
    "mat_oak_timber": {"hex": "#4F3322", "roughness": 0.74, "uv_m": 1.8},
    "mat_roof_terracotta": {"hex": "#C56343", "roughness": 0.66, "uv_m": 1.6},
    "mat_roof_blue": {"hex": "#486278", "roughness": 0.68, "uv_m": 1.6},
    "mat_window_glow": {
        "hex": "#FFD98E",
        "roughness": 0.12,
        "emission_hex": "#FFBC55",
        "emission_strength": 0.55,
        "uv_m": 1.0,
    },
    "mat_wrought_iron": {"hex": "#2A2E36", "metallic": 0.78, "roughness": 0.38, "uv_m": 1.0},
    "mat_brass": {"hex": "#E8B84B", "metallic": 0.55, "roughness": 0.24, "uv_m": 1.0},
}

TILE_MAP = {
    "mat_plaster": (0, 0.5),
    "mat_stone_plinth": (1, 0.0),
    "mat_ashlar": (2, 0.0),
    "mat_oak_timber": (3, 0.0),
    "mat_roof_terracotta": (4, 1.0),
    "mat_roof_blue": (5, 1.0),
    "mat_wrought_iron": (6, 0.0),
    "mat_brass": (7, 0.0),
}

EXPORT_SPECS = {
    "mat_house_trim_atlas": {"hex": "#DFD4BE", "roughness": 0.80},
    "mat_window_glow": MATERIAL_SPECS["mat_window_glow"],
}


def _srgb_hex_to_linear(hex_str: str) -> tuple[float, float, float]:
    h = hex_str.lstrip("#")
    vals = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals)


def _clamp_ao(v: float) -> float:
    return max(0.76, min(1.0, float(v)))


class HouseBuilder:
    def __init__(self, name: str, roof_mat: str):
        self.name = name
        self.roof_mat = roof_mat
        self.mat_names = [
            "mat_plaster",
            "mat_stone_plinth",
            "mat_ashlar",
            "mat_oak_timber",
            roof_mat,
            "mat_window_glow",
            "mat_wrought_iron",
            "mat_brass",
        ]
        self.mat_idx = {m: i for i, m in enumerate(self.mat_names)}
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")
        self.uv_tile_layer = self.bm.loops.layers.uv.new("UVMap_Tile")
        self.col_layer = self.bm.loops.layers.color.new("Col")

    def _box_uv(self, co: Vector, nrm: Vector, scale_m: float) -> tuple[float, float]:
        inv = 1.0 / max(scale_m, 1e-4)
        ax, ay, az = abs(nrm.x), abs(nrm.y), abs(nrm.z)
        if ay >= ax and ay >= az:
            return (co.x * inv, co.z * inv)
        if ax >= az:
            return (co.z * inv, co.y * inv)
        return (co.x * inv, co.y * inv)

    def _paint_faces(
        self,
        faces: list[bmesh.types.BMFace],
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
        preserve_uv: bool = False,
    ) -> None:
        mid = self.mat_idx[mat_name]
        uv_m = MATERIAL_SPECS[mat_name]["uv_m"]
        tile_id, tint_mask = TILE_MAP.get(mat_name, (0, 0.0))
        uv2 = (tile_id / 7.0, 1.0 - tint_mask)
        for f in faces:
            f.material_index = mid
            f.smooth = False
            nrm = f.normal
            for loop in f.loops:
                co = loop.vert.co
                if not preserve_uv:
                    loop[self.uv_layer].uv = self._box_uv(co, nrm, uv_m)
                loop[self.uv_tile_layer].uv = uv2
                ao = 1.0
                if ao_y is not None:
                    y0, y1, lo, hi = ao_y
                    t = max(0.0, min(1.0, (co.y - y0) / max(y1 - y0, 1e-4)))
                    ao = lo + (hi - lo) * (t * t * (3.0 - 2.0 * t))
                loop[self.col_layer] = (
                    _clamp_ao(tint[0] * ao),
                    _clamp_ao(tint[1] * ao),
                    _clamp_ao(tint[2] * ao),
                    1.0,
                )

    def add_box(
        self,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        mat_name: str,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
        local_uv: bool = False,
        cull_local_dir: tuple[float, float, float] | None = None,
    ) -> list[bmesh.types.BMFace]:
        sx, sy, sz = size
        if sx <= 1e-5 or sy <= 1e-5 or sz <= 1e-5:
            return []
        existing = set(self.bm.faces)
        ret = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = ret["verts"]
        bmesh.ops.scale(self.bm, vec=(sx, sy, sz), verts=verts)
        faces = [f for f in self.bm.faces if f not in existing]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        if cull_local_dir is not None:
            cd = Vector(cull_local_dir).normalized()
            to_del = [f for f in faces if f.normal.dot(cd) > 0.7]
            if to_del:
                bmesh.ops.delete(self.bm, geom=to_del, context="FACES")
                faces = [f for f in faces if f.is_valid]
                verts = list({v for f in faces for v in f.verts})
        if local_uv:
            inv = 1.0 / max(MATERIAL_SPECS[mat_name]["uv_m"], 1e-4)
            for f in faces:
                n = f.normal
                ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
                for loop in f.loops:
                    co = loop.vert.co
                    if ay >= ax and ay >= az:
                        loop[self.uv_layer].uv = (co.x * inv, co.z * inv)
                    elif ax >= az:
                        loop[self.uv_layer].uv = (co.z * inv, co.y * inv)
                    else:
                        loop[self.uv_layer].uv = (co.x * inv, co.y * inv)
        if any(abs(a) > 1e-6 for a in rot_euler):
            bmesh.ops.transform(self.bm, matrix=Euler(rot_euler, "XYZ").to_matrix().to_4x4(), verts=verts)
        bmesh.ops.translate(self.bm, vec=Vector(center), verts=verts)
        for f in faces:
            f.normal_update()
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y, preserve_uv=local_uv)
        return faces

    def add_quad(
        self,
        center: Vector,
        u_axis: Vector,
        v_axis: Vector,
        width: float,
        height: float,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        unit_uv: bool = False,
    ) -> None:
        u_n = u_axis.normalized()
        v_n = v_axis.normalized()
        hw, hh = width * 0.5, height * 0.5
        vs = [
            self.bm.verts.new(center - u_n * hw - v_n * hh),
            self.bm.verts.new(center + u_n * hw - v_n * hh),
            self.bm.verts.new(center + u_n * hw + v_n * hh),
            self.bm.verts.new(center - u_n * hw + v_n * hh),
        ]
        f = self.bm.faces.new(vs)
        f.normal_update()
        if unit_uv:
            for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
                loop[self.uv_layer].uv = uv
        self._paint_faces([f], mat_name, tint=tint, preserve_uv=unit_uv)

    def add_bounds_box(
        self,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        z0: float,
        z1: float,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
        local_uv: bool = False,
    ) -> None:
        self.add_box(
            (0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)),
            (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)),
            mat_name,
            tint=tint,
            ao_y=ao_y,
            local_uv=local_uv,
        )

    def add_frustum(
        self,
        center_xz: tuple[float, float],
        y0: float,
        y1: float,
        bot_xz: tuple[float, float],
        top_xz: tuple[float, float],
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
    ) -> None:
        cx, cz = center_xz
        bx, bz = bot_xz[0] * 0.5, bot_xz[1] * 0.5
        tx, tz = top_xz[0] * 0.5, top_xz[1] * 0.5
        pts = [
            (cx - bx, y0, cz - bz),
            (cx + bx, y0, cz - bz),
            (cx + bx, y0, cz + bz),
            (cx - bx, y0, cz + bz),
            (cx - tx, y1, cz - tz),
            (cx + tx, y1, cz - tz),
            (cx + tx, y1, cz + tz),
            (cx - tx, y1, cz + tz),
        ]
        vs = [self.bm.verts.new(p) for p in pts]
        quads = [
            (0, 1, 2, 3),
            (4, 7, 6, 5),
            (0, 4, 5, 1),
            (1, 5, 6, 2),
            (2, 6, 7, 3),
            (3, 7, 4, 0),
        ]
        faces = [self.bm.faces.new([vs[i] for i in q]) for q in quads]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y)

    def add_prism(
        self,
        pts_2d: list[tuple[float, float]],
        axis: str,
        a0: float,
        a1: float,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
    ) -> list[bmesh.types.BMFace]:
        def to_3d(u: float, v: float, a: float) -> tuple[float, float, float]:
            if axis == "z":
                return (u, v, a)
            if axis == "x":
                return (a, v, u)
            return (u, a, v)

        v0 = [self.bm.verts.new(to_3d(u, v, a0)) for (u, v) in pts_2d]
        v1 = [self.bm.verts.new(to_3d(u, v, a1)) for (u, v) in pts_2d]
        faces = [self.bm.faces.new(list(reversed(v0))), self.bm.faces.new(v1)]
        n = len(pts_2d)
        for i in range(n):
            j = (i + 1) % n
            faces.append(self.bm.faces.new([v0[i], v0[j], v1[j], v1[i]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y)
        return faces

    def add_strut(
        self,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        width: float,
        depth: float,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> None:
        v0, v1 = Vector(p0), Vector(p1)
        delta = v1 - v0
        length = delta.length
        if length < 1e-4:
            return
        mid = 0.5 * (v0 + v1)
        direction = delta / length
        up_ref = Vector((0.0, 1.0, 0.0)) if abs(direction.y) < 0.92 else Vector((1.0, 0.0, 0.0))
        side = direction.cross(up_ref).normalized()
        up = side.cross(direction).normalized()
        rot_m = Matrix((direction, up, side)).transposed().to_4x4()
        existing = set(self.bm.faces)
        ret = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = ret["verts"]
        bmesh.ops.scale(self.bm, vec=(length, width, depth), verts=verts)
        faces = [f for f in self.bm.faces if f not in existing]
        inv = 1.0 / max(MATERIAL_SPECS[mat_name]["uv_m"], 1e-4)
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        for f in faces:
            for loop in f.loops:
                co = loop.vert.co
                loop[self.uv_layer].uv = (co.x * inv, (co.y + co.z) * inv)
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation(mid) @ rot_m, verts=verts)
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint, preserve_uv=True)

    def add_lathe(
        self,
        center_xz: tuple[float, float],
        profile_ry: list[tuple[float, float]],
        segments: int,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> None:
        cx, cz = center_xz
        rings = []
        for r, y in profile_ry:
            ring = []
            for s in range(segments):
                ang = (2.0 * math.pi * s) / segments
                ring.append(self.bm.verts.new((cx + r * math.cos(ang), y, cz + r * math.sin(ang))))
            rings.append(ring)
        faces = []
        for k in range(len(rings) - 1):
            r0, r1 = rings[k], rings[k + 1]
            for s in range(segments):
                sn = (s + 1) % segments
                faces.append(self.bm.faces.new([r0[s], r0[sn], r1[sn], r1[s]]))
        if profile_ry[0][0] > 1e-4:
            faces.append(self.bm.faces.new(list(reversed(rings[0]))))
        if profile_ry[-1][0] > 1e-4:
            faces.append(self.bm.faces.new(rings[-1]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint)

    def add_slope_panel(
        self,
        center: tuple[float, float, float],
        size_uvt: tuple[float, float, float],
        u_axis: Vector,
        v_axis: Vector,
        origin: Vector,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
    ) -> None:
        u_n = u_axis.normalized()
        v_n = v_axis.normalized()
        n_n = u_n.cross(v_n).normalized()
        v_n = n_n.cross(u_n).normalized()
        rot_m = Matrix((u_n, v_n, n_n)).transposed().to_4x4()
        existing = set(self.bm.faces)
        ret = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = ret["verts"]
        bmesh.ops.scale(self.bm, vec=size_uvt, verts=verts)
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation(Vector(center)) @ rot_m, verts=verts)
        faces = [f for f in self.bm.faces if f not in existing]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        inv = 1.0 / max(MATERIAL_SPECS[mat_name]["uv_m"], 1e-4)
        for f in faces:
            for loop in f.loops:
                d = loop.vert.co - origin
                loop[self.uv_layer].uv = (d.dot(u_n) * inv, d.dot(v_n) * inv)
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y, preserve_uv=True)

    def add_window_pane(
        self,
        center: Vector,
        u_axis: Vector,
        v_axis: Vector,
        n_axis: Vector,
        width: float,
        height: float,
        thickness: float = 0.024,
    ) -> None:
        u_n = u_axis.normalized()
        v_n = v_axis.normalized()
        n_n = n_axis.normalized()
        if u_n.cross(v_n).dot(n_n) < 0.0:
            u_n = -u_n
        self.add_quad(center, u_n, v_n, width, height, "mat_window_glow", tint=(1.0, 1.0, 1.0), unit_uv=True)

    def add_tapered_bounds(
        self,
        x0_b: float,
        x1_b: float,
        z0_b: float,
        z1_b: float,
        x0_t: float,
        x1_t: float,
        z0_t: float,
        z1_t: float,
        y0: float,
        y1: float,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
    ) -> None:
        if x1_b - x0_b <= 1e-4 or z1_b - z0_b <= 1e-4 or x1_t - x0_t <= 1e-4 or z1_t - z0_t <= 1e-4:
            return
        pts = [
            (x0_b, y0, z0_b),
            (x1_b, y0, z0_b),
            (x1_b, y0, z1_b),
            (x0_b, y0, z1_b),
            (x0_t, y1, z0_t),
            (x1_t, y1, z0_t),
            (x1_t, y1, z1_t),
            (x0_t, y1, z1_t),
        ]
        vs = [self.bm.verts.new(p) for p in pts]
        quads = [
            (0, 1, 2, 3),
            (4, 7, 6, 5),
            (0, 4, 5, 1),
            (1, 5, 6, 2),
            (2, 6, 7, 3),
            (3, 7, 4, 0),
        ]
        faces = [self.bm.faces.new([vs[i] for i in q]) for q in quads]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y)

    def add_plinth_base(
        self,
        hx: float,
        hz: float,
        plinth_top: float = 0.85,
        skirt_bot: float = -0.65,
        door_cut: tuple[float, float] | None = None,
    ) -> None:
        self.add_frustum(
            (0.0, 0.0),
            skirt_bot,
            0.0,
            (hx * 2.0 + 0.24, hz * 2.0 + 0.24),
            (hx * 2.0 + 0.12, hz * 2.0 + 0.12),
            "mat_stone_plinth",
            tint=(0.94, 0.92, 0.90),
            ao_y=(skirt_bot, 0.0, 0.80, 0.94),
        )
        if door_cut is None:
            self.add_frustum(
                (0.0, 0.0),
                0.0,
                plinth_top,
                (hx * 2.0 + 0.12, hz * 2.0 + 0.12),
                (hx * 2.0 + 0.04, hz * 2.0 + 0.04),
                "mat_stone_plinth",
                tint=(0.97, 0.95, 0.92),
                ao_y=(0.0, plinth_top, 0.86, 0.99),
            )
            self.add_frustum(
                (0.0, 0.0),
                plinth_top - 0.02,
                plinth_top + 0.09,
                (hx * 2.0 + 0.12, hz * 2.0 + 0.12),
                (hx * 2.0 + 0.08, hz * 2.0 + 0.08),
                "mat_ashlar",
                tint=(0.99, 0.97, 0.94),
            )
            return

        cut_x0, cut_x1 = door_cut
        z_split = -hz + 0.22
        layers = [
            (0.0, plinth_top, 0.06, 0.02, "mat_stone_plinth", (0.97, 0.95, 0.92), (0.0, plinth_top, 0.86, 0.99)),
            (plinth_top - 0.02, plinth_top + 0.09, 0.06, 0.04, "mat_ashlar", (0.99, 0.97, 0.94), None),
        ]
        for y0, y1, b_out, t_out, mat_name, tint, ao_y in layers:
            self.add_tapered_bounds(
                -hx - b_out, hx + b_out, z_split, hz + b_out,
                -hx - t_out, hx + t_out, z_split, hz + t_out,
                y0, y1, mat_name, tint=tint, ao_y=ao_y,
            )
            if cut_x0 > -hx - t_out + 0.02:
                self.add_tapered_bounds(
                    -hx - b_out, cut_x0, -hz - b_out, z_split,
                    -hx - t_out, cut_x0, -hz - t_out, z_split,
                    y0, y1, mat_name, tint=tint, ao_y=ao_y,
                )
            if cut_x1 < hx + t_out - 0.02:
                self.add_tapered_bounds(
                    cut_x1, hx + b_out, -hz - b_out, z_split,
                    cut_x1, hx + t_out, -hz - t_out, z_split,
                    y0, y1, mat_name, tint=tint, ao_y=ao_y,
                )

    def add_corner_quoins(
        self,
        hx: float,
        hz: float,
        y0: float,
        y1: float,
        courses: int = 5,
        long_len: float = 0.44,
        short_len: float = 0.24,
        outset: float = 0.035,
    ) -> None:
        ch = (y1 - y0) / max(courses, 1)
        for k in range(courses):
            cy0 = y0 + k * ch + 0.012
            cy1 = y0 + (k + 1) * ch - 0.012
            lx = long_len if k % 2 == 0 else short_len
            lz = short_len if k % 2 == 0 else long_len
            v = 0.94 + ((k * 29) % 7) * 0.01
            tint = (v, v * 0.98, v * 0.95)
            for sx in (-1.0, 1.0):
                for sz in (-1.0, 1.0):
                    x_outer = sx * (hx + outset)
                    x_inner = sx * (hx + outset - lx)
                    z_outer = sz * (hz + outset)
                    z_inner = sz * (hz + outset - lz)
                    cx = 0.5 * (x_inner + x_outer)
                    cy = 0.5 * (cy0 + cy1)
                    cz = 0.5 * (z_inner + z_outer)
                    self.add_box(
                        (cx, cy, cz),
                        (abs(x_outer - x_inner), abs(cy1 - cy0), abs(z_outer - z_inner)),
                        "mat_ashlar",
                        tint=tint,
                        cull_local_dir=(-sx, 0.0, 0.0),
                    )

    def add_wall_half_timber(
        self,
        face: str,
        hx: float,
        hz: float,
        y0: float,
        y1: float,
        bays: int = 3,
        add_braces: bool = True,
        mid_rail_y: float | None = None,
        skip_x_range: tuple[float, float] | None = None,
    ) -> None:
        t_out = 0.052
        post_w = 0.14
        beam_h = 0.14
        if face in ("-z", "+z"):
            s = -1.0 if face == "-z" else 1.0
            z_c = s * hz + s * (t_out * 0.45)
            cull = (0.0, 0.0, -s)
            if skip_x_range is None:
                self.add_box((0.0, y0 + beam_h * 0.5, z_c), (hx * 2.0 + 0.10, beam_h, t_out + 0.03), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            else:
                if skip_x_range[0] > -hx - 0.03:
                    w_l = skip_x_range[0] - (-hx - 0.05)
                    self.add_box((-hx - 0.05 + w_l * 0.5, y0 + beam_h * 0.5, z_c), (w_l, beam_h, t_out + 0.03), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
                if skip_x_range[1] < hx + 0.03:
                    w_r = (hx + 0.05) - skip_x_range[1]
                    self.add_box((skip_x_range[1] + w_r * 0.5, y0 + beam_h * 0.5, z_c), (w_r, beam_h, t_out + 0.03), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            self.add_box((0.0, y1 - beam_h * 0.5, z_c), (hx * 2.0 + 0.10, beam_h, t_out + 0.03), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            if mid_rail_y is not None:
                if skip_x_range is None:
                    self.add_box((0.0, mid_rail_y, z_c), (hx * 2.0 + 0.06, 0.11, t_out + 0.02), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
                else:
                    if skip_x_range[0] > -hx - 0.01:
                        w_l = skip_x_range[0] - (-hx - 0.03)
                        self.add_box((-hx - 0.03 + w_l * 0.5, mid_rail_y, z_c), (w_l, 0.11, t_out + 0.02), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
                    if skip_x_range[1] < hx + 0.01:
                        w_r = (hx + 0.03) - skip_x_range[1]
                        self.add_box((skip_x_range[1] + w_r * 0.5, mid_rail_y, z_c), (w_r, 0.11, t_out + 0.02), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            xs = [-hx + 0.04 + (2.0 * hx - 0.08) * i / bays for i in range(bays + 1)]
            for x in xs:
                if skip_x_range is not None and skip_x_range[0] < x < skip_x_range[1]:
                    continue
                self.add_box((x, 0.5 * (y0 + y1), z_c), (post_w, y1 - y0, t_out + 0.02), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            if add_braces:
                by0 = y0 + beam_h
                by1 = y1 - beam_h
                span_x = min(0.60, (2.0 * hx) / max(bays, 2) * 0.42)
                for sx in (-1.0, 1.0):
                    px_edge = sx * (hx - 0.06)
                    if skip_x_range is not None and skip_x_range[0] - 0.2 < px_edge - sx * span_x < skip_x_range[1] + 0.2:
                        continue
                    self.add_strut((px_edge, by1 - 0.58, z_c), (px_edge - sx * span_x, by1, z_c), 0.095, t_out, "mat_oak_timber", tint=(0.94, 0.92, 0.90))
                    self.add_strut((px_edge, by0 + 0.56, z_c), (px_edge - sx * span_x, by0, z_c), 0.090, t_out, "mat_oak_timber", tint=(0.92, 0.90, 0.88))
        else:
            s = -1.0 if face == "-x" else 1.0
            x_c = s * hx + s * (t_out * 0.45)
            cull = (-s, 0.0, 0.0)
            self.add_box((x_c, y0 + beam_h * 0.5, 0.0), (t_out + 0.03, beam_h, hz * 2.0 + 0.10), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            self.add_box((x_c, y1 - beam_h * 0.5, 0.0), (t_out + 0.03, beam_h, hz * 2.0 + 0.10), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            if mid_rail_y is not None:
                self.add_box((x_c, mid_rail_y, 0.0), (t_out + 0.02, 0.11, hz * 2.0 + 0.06), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            zs = [-hz + 0.04 + (2.0 * hz - 0.08) * i / bays for i in range(bays + 1)]
            for z in zs:
                self.add_box((x_c, 0.5 * (y0 + y1), z), (t_out + 0.02, y1 - y0, post_w), "mat_oak_timber", local_uv=True, cull_local_dir=cull)
            if add_braces:
                by0 = y0 + beam_h
                by1 = y1 - beam_h
                span_z = min(0.56, (2.0 * hz) / max(bays, 2) * 0.42)
                for sz in (-1.0, 1.0):
                    pz_edge = sz * (hz - 0.06)
                    self.add_strut((x_c, by1 - 0.56, pz_edge), (x_c, by1, pz_edge - sz * span_z), 0.095, t_out, "mat_oak_timber", tint=(0.94, 0.92, 0.90))
                    self.add_strut((x_c, by0 + 0.54, pz_edge), (x_c, by0, pz_edge - sz * span_z), 0.090, t_out, "mat_oak_timber", tint=(0.92, 0.90, 0.88))

    def add_window(
        self,
        face: str,
        wall_coord: float,
        lateral: float,
        y0: float,
        y1: float,
        width: float,
        shutters: bool = True,
        arched_stone: bool = False,
        double_mullion: bool = False,
    ) -> None:
        if face == "-z":
            n_v, u_v = Vector((0.0, 0.0, -1.0)), Vector((-1.0, 0.0, 0.0))
            base = Vector((lateral, 0.0, wall_coord))
        elif face == "+z":
            n_v, u_v = Vector((0.0, 0.0, 1.0)), Vector((1.0, 0.0, 0.0))
            base = Vector((lateral, 0.0, wall_coord))
        elif face == "-x":
            n_v, u_v = Vector((-1.0, 0.0, 0.0)), Vector((0.0, 0.0, 1.0))
            base = Vector((wall_coord, 0.0, lateral))
        else:
            n_v, u_v = Vector((1.0, 0.0, 0.0)), Vector((0.0, 0.0, -1.0))
            base = Vector((wall_coord, 0.0, lateral))

        v_v = Vector((0.0, 1.0, 0.0))
        h = y1 - y0
        ym = 0.5 * (y0 + y1)
        rot_m = Matrix((u_v, v_v, n_v)).transposed().to_4x4()

        def place(lu: float, ly: float, ln: float, su: float, sy: float, sn: float, mat: str, tint=(1.0, 1.0, 1.0), yaw_extra: float = 0.0, cull_back: bool = True):
            p = base + u_v * lu + v_v * ly + n_v * ln
            rm = rot_m @ Matrix.Rotation(yaw_extra, 4, "Y") if abs(yaw_extra) > 1e-5 else rot_m
            cull = (0.0, 0.0, -1.0) if cull_back else None
            self.add_box(tuple(p), (su, sy, sn), mat, rot_euler=tuple(rm.to_euler("XYZ")), tint=tint, local_uv=(mat == "mat_oak_timber"), cull_local_dir=cull)

        frame_d = 0.16
        place(0.0, y0 - 0.05, frame_d * 0.52, width + 0.28, 0.10, frame_d + 0.10, "mat_ashlar", tint=(0.98, 0.96, 0.93))

        if arched_stone:
            place(0.0, y1 + 0.07, frame_d * 0.45, width + 0.30, 0.16, frame_d + 0.04, "mat_ashlar", tint=(0.96, 0.94, 0.90))
            place(0.0, y1 + 0.11, frame_d * 0.52, 0.22, 0.20, frame_d + 0.08, "mat_ashlar", tint=(1.0, 0.98, 0.94))
        else:
            place(0.0, y1 + 0.06, frame_d * 0.52, width + 0.28, 0.12, frame_d + 0.08, "mat_oak_timber", tint=(0.95, 0.92, 0.89))

        for sx in (-1.0, 1.0):
            j_mat = "mat_ashlar" if arched_stone else "mat_oak_timber"
            place(sx * (width * 0.5 + 0.045), ym, frame_d * 0.42, 0.095, h + 0.02, frame_d, j_mat, tint=(0.92, 0.90, 0.87))

        pane_c = base + v_v * ym + n_v * 0.036
        self.add_window_pane(pane_c, u_v, v_v, n_v, width - 0.04, h - 0.04, thickness=0.024)

        mull_n = 0.058
        if double_mullion:
            for ux in (-width * 0.17, width * 0.17):
                place(ux, ym, mull_n, 0.036, h - 0.04, 0.034, "mat_oak_timber", tint=(0.86, 0.84, 0.82))
        else:
            place(0.0, ym, mull_n, 0.042, h - 0.04, 0.034, "mat_oak_timber", tint=(0.86, 0.84, 0.82))
        place(0.0, ym + h * 0.08, mull_n, width - 0.04, 0.040, 0.034, "mat_oak_timber", tint=(0.86, 0.84, 0.82))

        if shutters:
            sh_w = min(0.36, max(0.24, width * 0.36))
            for sx in (-1.0, 1.0):
                hinge_u = sx * (width * 0.5 + 0.105)
                ang = sx * math.radians(-16.0)
                su_c = hinge_u + sx * (sh_w * 0.48 * math.cos(abs(ang)))
                sn_c = 0.078 + sh_w * 0.48 * math.sin(abs(ang))
                place(su_c, ym, sn_c, sh_w, h - 0.04, 0.040, "mat_oak_timber", tint=(0.90, 0.88, 0.85), yaw_extra=ang, cull_back=False)
                rm = rot_m @ Matrix.Rotation(ang, 4, "Y")
                sh_u = (rm @ Vector((1.0, 0.0, 0.0))).normalized()
                sh_n = (rm @ Vector((0.0, 0.0, 1.0))).normalized()
                if sh_u.cross(v_v).dot(sh_n) < 0.0:
                    sh_u = -sh_u
                for hy in (-h * 0.24, h * 0.24):
                    hc = base + u_v * (su_c - sx * sh_w * 0.10) + v_v * (ym + hy) + n_v * sn_c + sh_n * 0.024
                    self.add_quad(hc, sh_u, v_v, sh_w * 0.68, 0.032, "mat_wrought_iron")

    def add_front_arched_door(
        self,
        door_cx: float,
        wall_z: float,
        door_w: float = 1.24,
        spring_y: float = 1.62,
        with_porch: bool = False,
        with_lantern: bool = True,
    ) -> None:
        hw = door_w * 0.5
        r_in = hw
        r_out = hw + 0.22
        z_out = wall_z - 0.15
        z_door = wall_z + 0.04

        for sx in (-1.0, 1.0):
            x0 = door_cx + sx * hw if sx > 0 else door_cx + sx * r_out
            x1 = door_cx + sx * r_out if sx > 0 else door_cx + sx * hw
            self.add_bounds_box(x0, x1, 0.0, spring_y, z_out, wall_z + 0.08, "mat_ashlar", tint=(0.95, 0.93, 0.89))

        n_v = 7
        for k in range(n_v):
            a0 = math.pi * k / n_v
            a1 = math.pi * (k + 1) / n_v
            is_key = k == n_v // 2
            ro = r_out + (0.055 if is_key else 0.0)
            pts = [
                (door_cx + r_in * math.cos(a0), spring_y + r_in * math.sin(a0)),
                (door_cx + ro * math.cos(a0), spring_y + ro * math.sin(a0)),
                (door_cx + ro * math.cos(a1), spring_y + ro * math.sin(a1)),
                (door_cx + r_in * math.cos(a1), spring_y + r_in * math.sin(a1)),
            ]
            t = 0.99 if is_key else (0.93 + (k % 2) * 0.04)
            self.add_prism(pts, "z", z_out - (0.03 if is_key else 0.0), wall_z + 0.06, "mat_ashlar", tint=(t, t * 0.98, t * 0.94))

        r_leaf = hw - 0.015
        door_pts = [(door_cx - r_leaf, 0.24), (door_cx + r_leaf, 0.24)]
        n_arc = 10
        for k in range(n_arc + 1):
            ang = math.pi * k / n_arc
            door_pts.append((door_cx + r_leaf * math.cos(ang), spring_y + r_leaf * math.sin(ang)))
        self.add_prism(door_pts, "z", wall_z - 0.02, z_door + 0.06, "mat_oak_timber", tint=(0.86, 0.84, 0.82))
        for px in (-0.34, 0.0, 0.34):
            top_p = spring_y + math.sqrt(max(0.0, (r_leaf - 0.02) ** 2 - px * px)) - 0.02
            self.add_bounds_box(door_cx + px - 0.02, door_cx + px + 0.02, 0.25, top_p, wall_z - 0.04, wall_z - 0.01, "mat_oak_timber", tint=(0.80, 0.78, 0.76))
        for hy in (0.66, 1.48):
            self.add_bounds_box(door_cx - hw + 0.05, door_cx - hw + 0.56, hy - 0.03, hy + 0.03, wall_z - 0.05, wall_z - 0.02, "mat_wrought_iron")
        self.add_box((door_cx + hw - 0.22, 1.06, wall_z - 0.06), (0.11, 0.14, 0.05), "mat_brass")

        step_w = door_w + 0.72
        self.add_bounds_box(door_cx - step_w * 0.5, door_cx + step_w * 0.5, -0.65, 0.12, wall_z - 0.52, wall_z + 0.06, "mat_stone_plinth", tint=(0.93, 0.91, 0.88), ao_y=(-0.65, 0.12, 0.80, 0.94))
        self.add_bounds_box(door_cx - step_w * 0.52, door_cx + step_w * 0.52, 0.08, 0.16, wall_z - 0.56, wall_z + 0.04, "mat_ashlar", tint=(0.97, 0.95, 0.91))
        self.add_bounds_box(door_cx - step_w * 0.44, door_cx + step_w * 0.44, 0.16, 0.26, wall_z - 0.32, wall_z + 0.04, "mat_ashlar", tint=(0.99, 0.97, 0.93))

        if with_porch:
            pw = door_w * 0.5 + 0.46
            pz = wall_z - 0.46
            for sx in (-1.0, 1.0):
                px = door_cx + sx * pw
                self.add_bounds_box(px - 0.12, px + 0.12, -0.65, 0.88, pz - 0.12, pz + 0.12, "mat_stone_plinth", tint=(0.94, 0.92, 0.89))
                self.add_bounds_box(px - 0.14, px + 0.14, 0.88, 0.98, pz - 0.14, pz + 0.14, "mat_ashlar")
                self.add_bounds_box(px - 0.085, px + 0.085, 0.98, 2.52, pz - 0.085, pz + 0.085, "mat_oak_timber")
                self.add_strut((px, 2.08, pz), (px, 2.46, wall_z), 0.075, 0.075, "mat_oak_timber")
            self.add_bounds_box(door_cx - pw - 0.14, door_cx + pw + 0.14, 2.44, 2.58, pz - 0.09, wall_z + 0.05, "mat_oak_timber")
            run = pw + 0.26
            eave_y = 2.54
            peak_y = 3.20
            ang = math.atan2(peak_y - eave_y, run)
            slen = math.hypot(run, peak_y - eave_y)
            p_orig = Vector((door_cx, peak_y, pz))
            u_ax = Vector((0.0, 0.0, 1.0))
            for sx in (-1.0, 1.0):
                v_ax = Vector((-sx * math.cos(ang), math.sin(ang), 0.0))
                self.add_slope_panel(
                    (door_cx + sx * 0.5 * run, 0.5 * (eave_y + peak_y), 0.5 * (pz - 0.12 + wall_z + 0.08)),
                    ((wall_z + 0.08) - (pz - 0.12), slen + 0.06, 0.10),
                    u_ax,
                    v_ax,
                    p_orig,
                    self.roof_mat,
                )
            self.add_prism(
                [(door_cx - pw, eave_y), (door_cx + pw, eave_y), (door_cx, peak_y - 0.06)],
                "z",
                pz - 0.04,
                pz + 0.08,
                "mat_plaster",
                tint=(0.98, 0.96, 0.94),
            )
            self.add_bounds_box(door_cx - 0.07, door_cx + 0.07, peak_y - 0.02, peak_y + 0.09, pz - 0.14, wall_z + 0.08, "mat_ashlar")

        if with_lantern:
            lx = door_cx + (r_out + 0.26 if door_cx <= 0.2 else -(r_out + 0.26))
            ly = 2.42
            lz = wall_z - 0.26
            self.add_bounds_box(lx - 0.028, lx + 0.028, ly - 0.028, ly + 0.028, lz - 0.04, wall_z + 0.02, "mat_wrought_iron")
            self.add_strut((lx, ly - 0.22, wall_z), (lx, ly, lz + 0.04), 0.024, 0.024, "mat_wrought_iron")
            self.add_lathe((lx, lz), [(0.075, ly - 0.28), (0.105, ly - 0.16), (0.085, ly - 0.06)], 6, "mat_window_glow")
            self.add_lathe((lx, lz), [(0.125, ly - 0.06), (0.055, ly + 0.02), (0.018, ly + 0.06)], 6, "mat_brass")

    def add_roof_gable_z(
        self,
        hx: float,
        hz: float,
        eave_y: float,
        ridge_y: float,
        oh_x: float,
        oh_z: float,
        gable_windows: bool = True,
        finials: bool = True,
    ) -> None:
        eave_x = hx + oh_x
        z0 = -hz - oh_z
        z1 = hz + oh_z
        y_mid = eave_y + (ridge_y - eave_y) * 0.46
        hw_mid = hx * 0.56

        gable_pts = [(-hx, eave_y), (hx, eave_y), (0.0, ridge_y - 0.08)]
        for gz0, gz1, sign_z in ((-hz - 0.02, -hz + 0.14, -1.0), (hz - 0.14, hz + 0.02, 1.0)):
            self.add_prism(gable_pts, "z", gz0, gz1, "mat_plaster", tint=(0.98, 0.96, 0.94), ao_y=(eave_y, ridge_y, 0.90, 1.0))
            gz_t = (gz0 - 0.025) if sign_z < 0 else (gz1 + 0.025)
            self.add_box((0.0, eave_y + 0.07, gz_t), (hx * 2.0 + 0.06, 0.13, 0.07), "mat_oak_timber", local_uv=True)
            self.add_box((0.0, y_mid, gz_t), (hw_mid * 2.0, 0.11, 0.07), "mat_oak_timber", local_uv=True)
            self.add_box((0.0, 0.5 * (eave_y + ridge_y - 0.16), gz_t), (0.11, ridge_y - eave_y - 0.18, 0.07), "mat_oak_timber", local_uv=True)
            for sx in (-1.0, 1.0):
                self.add_box((sx * hx * 0.46, 0.5 * (eave_y + y_mid), gz_t), (0.09, y_mid - eave_y, 0.065), "mat_oak_timber", local_uv=True)
                self.add_strut((sx * hx * 0.84, eave_y + 0.08, gz_t), (sx * hx * 0.46, y_mid, gz_t), 0.085, 0.055, "mat_oak_timber")
                self.add_strut((sx * hw_mid * 0.82, y_mid + 0.04, gz_t), (0.0, ridge_y - 0.34, gz_t), 0.08, 0.055, "mat_oak_timber")
            if gable_windows:
                face = "-z" if sign_z < 0 else "+z"
                wc = gz0 if sign_z < 0 else gz1
                self.add_window(face, wc, 0.0, eave_y + 0.28, eave_y + 1.24, 0.78, shutters=True)

        run = eave_x
        rise = ridge_y - eave_y
        ang = math.atan2(rise, run)
        slen = math.hypot(run, rise)
        orig = Vector((0.0, ridge_y, 0.0))
        u_ax = Vector((0.0, 0.0, 1.0))

        for sx in (-1.0, 1.0):
            v_ax = Vector((-sx * math.cos(ang), math.sin(ang), 0.0))
            cx = sx * 0.5 * run
            cy = 0.5 * (eave_y + ridge_y)
            self.add_slope_panel((cx, cy, 0.0), (z1 - z0, slen + 0.08, 0.15), u_ax, v_ax, orig, self.roof_mat, tint=(0.98, 0.97, 0.96), ao_y=(eave_y, ridge_y, 0.86, 1.0))
            for bz in (z0 + 0.07, z1 - 0.07):
                self.add_box((cx, cy - 0.04, bz), (slen + 0.06, 0.22, 0.12), "mat_oak_timber", rot_euler=(0.0, 0.0, -sx * ang), local_uv=True)
            n_raf = max(5, int((z1 - z0) / 1.05))
            for k in range(n_raf + 1):
                rz = (z0 + 0.26) + (z1 - z0 - 0.52) * k / n_raf
                self.add_box((sx * (hx + oh_x * 0.48), eave_y - 0.06, rz), (oh_x + 0.14, 0.09, 0.08), "mat_oak_timber", rot_euler=(0.0, 0.0, -sx * ang * 0.55), tint=(0.86, 0.84, 0.82))
            for bz in (-hz * 0.72, 0.0, hz * 0.72):
                self.add_strut((sx * (hx - 0.03), eave_y - 0.42, bz), (sx * (eave_x - 0.14), eave_y - 0.06, bz), 0.085, 0.085, "mat_oak_timber", tint=(0.88, 0.86, 0.84))

        self.add_bounds_box(-0.11, 0.11, ridge_y - 0.02, ridge_y + 0.14, z0 - 0.02, z1 + 0.02, "mat_ashlar", tint=(0.96, 0.94, 0.90))
        if finials:
            for fz in (z0 + 0.08, z1 - 0.08):
                self.add_lathe((0.0, fz), [(0.08, ridge_y + 0.12), (0.045, ridge_y + 0.28), (0.065, ridge_y + 0.34), (0.014, ridge_y + 0.44)], 6, "mat_brass")

    def add_roof_gable_x(
        self,
        hx: float,
        hz: float,
        eave_y: float,
        ridge_y: float,
        oh_x: float,
        oh_z: float,
        gable_windows: bool = True,
        finials: bool = True,
    ) -> None:
        eave_z = hz + oh_z
        x0 = -hx - oh_x
        x1 = hx + oh_x
        y_mid = eave_y + (ridge_y - eave_y) * 0.46
        hz_mid = hz * 0.56

        gable_pts = [(-hz, eave_y), (hz, eave_y), (0.0, ridge_y - 0.08)]
        for gx0, gx1, sign_x in ((-hx - 0.02, -hx + 0.14, -1.0), (hx - 0.14, hx + 0.02, 1.0)):
            self.add_prism(gable_pts, "x", gx0, gx1, "mat_plaster", tint=(0.98, 0.96, 0.94), ao_y=(eave_y, ridge_y, 0.90, 1.0))
            gx_t = (gx0 - 0.025) if sign_x < 0 else (gx1 + 0.025)
            self.add_box((gx_t, eave_y + 0.07, 0.0), (0.07, 0.13, hz * 2.0 + 0.06), "mat_oak_timber", local_uv=True)
            self.add_box((gx_t, y_mid, 0.0), (0.07, 0.11, hz_mid * 2.0), "mat_oak_timber", local_uv=True)
            self.add_box((gx_t, 0.5 * (eave_y + ridge_y - 0.16), 0.0), (0.07, ridge_y - eave_y - 0.18, 0.11), "mat_oak_timber", local_uv=True)
            for sz in (-1.0, 1.0):
                self.add_box((gx_t, 0.5 * (eave_y + y_mid), sz * hz * 0.46), (0.065, y_mid - eave_y, 0.09), "mat_oak_timber", local_uv=True)
                self.add_strut((gx_t, eave_y + 0.08, sz * hz * 0.84), (gx_t, y_mid, sz * hz * 0.46), 0.085, 0.055, "mat_oak_timber")
                self.add_strut((gx_t, y_mid + 0.04, sz * hz_mid * 0.82), (gx_t, ridge_y - 0.34, 0.0), 0.08, 0.055, "mat_oak_timber")
            if gable_windows:
                face = "-x" if sign_x < 0 else "+x"
                wc = gx0 if sign_x < 0 else gx1
                self.add_window(face, wc, 0.0, eave_y + 0.28, eave_y + 1.24, 0.78, shutters=True)

        run = eave_z
        rise = ridge_y - eave_y
        ang = math.atan2(rise, run)
        slen = math.hypot(run, rise)
        orig = Vector((0.0, ridge_y, 0.0))
        u_ax = Vector((1.0, 0.0, 0.0))

        for sz in (-1.0, 1.0):
            v_ax = Vector((0.0, math.sin(ang), -sz * math.cos(ang)))
            cz = sz * 0.5 * run
            cy = 0.5 * (eave_y + ridge_y)
            self.add_slope_panel((0.0, cy, cz), (x1 - x0, slen + 0.08, 0.15), u_ax, v_ax, orig, self.roof_mat, tint=(0.98, 0.97, 0.96), ao_y=(eave_y, ridge_y, 0.86, 1.0))
            for bx in (x0 + 0.07, x1 - 0.07):
                self.add_box((bx, cy - 0.04, cz), (0.12, 0.22, slen + 0.06), "mat_oak_timber", rot_euler=(sz * ang, 0.0, 0.0), local_uv=True)
            n_raf = max(5, int((x1 - x0) / 1.05))
            for k in range(n_raf + 1):
                rx = (x0 + 0.26) + (x1 - x0 - 0.52) * k / n_raf
                self.add_box((rx, eave_y - 0.06, sz * (hz + oh_z * 0.48)), (0.08, 0.09, oh_z + 0.14), "mat_oak_timber", rot_euler=(sz * ang * 0.55, 0.0, 0.0), tint=(0.86, 0.84, 0.82))
            for bx in (-hx * 0.72, 0.0, hx * 0.72):
                self.add_strut((bx, eave_y - 0.42, sz * (hz - 0.03)), (bx, eave_y - 0.06, sz * (eave_z - 0.14)), 0.085, 0.085, "mat_oak_timber", tint=(0.88, 0.86, 0.84))

        self.add_bounds_box(x0 - 0.02, x1 + 0.02, ridge_y - 0.02, ridge_y + 0.14, -0.11, 0.11, "mat_ashlar", tint=(0.96, 0.94, 0.90))
        if finials:
            for fx in (x0 + 0.08, x1 - 0.08):
                self.add_lathe((fx, 0.0), [(0.08, ridge_y + 0.12), (0.045, ridge_y + 0.28), (0.065, ridge_y + 0.34), (0.014, ridge_y + 0.44)], 6, "mat_brass")

    def add_dormer(self, face: str, lateral: float, base_y: float, out_coord: float, width: float = 1.24, height: float = 1.12, finial: bool = False) -> None:
        hw = width * 0.5
        top_y = base_y + height
        peak_y = top_y + 0.72
        depth = 1.45
        if face in ("-z", "+z"):
            s = -1.0 if face == "-z" else 1.0
            z_front = out_coord
            z_back = out_coord - s * depth
            self.add_bounds_box(lateral - hw, lateral + hw, base_y - 0.20, top_y, min(z_front, z_back), max(z_front, z_back), "mat_plaster", tint=(0.98, 0.96, 0.94))
            self.add_prism([(lateral - hw, top_y - 0.02), (lateral + hw, top_y - 0.02), (lateral, peak_y)], "z", min(z_front, z_back), max(z_front, z_back), "mat_plaster", tint=(0.98, 0.96, 0.94))
            self.add_window(face, z_front, lateral, base_y + 0.14, top_y - 0.06, width * 0.62, shutters=False)
            run = hw + 0.22
            rise = peak_y - (top_y - 0.06)
            ang = math.atan2(rise, run)
            slen = math.hypot(run, rise)
            zf_oh = z_front + s * 0.22
            orig = Vector((lateral, peak_y, zf_oh))
            u_ax = Vector((0.0, 0.0, 1.0))
            for sx in (-1.0, 1.0):
                v_ax = Vector((-sx * math.cos(ang), math.sin(ang), 0.0))
                self.add_slope_panel(
                    (lateral + sx * 0.5 * run, 0.5 * (peak_y + top_y - 0.06), 0.5 * (z_back + zf_oh)),
                    (abs(zf_oh - z_back), slen + 0.06, 0.11),
                    u_ax,
                    v_ax,
                    orig,
                    self.roof_mat,
                )
            self.add_bounds_box(lateral - 0.07, lateral + 0.07, peak_y - 0.01, peak_y + 0.09, min(z_back, zf_oh), max(z_back, zf_oh), "mat_ashlar")
            if finial:
                self.add_lathe((lateral, zf_oh - s * 0.06), [(0.07, peak_y + 0.08), (0.035, peak_y + 0.30), (0.012, peak_y + 0.48)], 6, "mat_brass")
        else:
            s = -1.0 if face == "-x" else 1.0
            x_front = out_coord
            x_back = out_coord - s * depth
            self.add_bounds_box(min(x_front, x_back), max(x_front, x_back), base_y - 0.20, top_y, lateral - hw, lateral + hw, "mat_plaster", tint=(0.98, 0.96, 0.94))
            self.add_prism([(lateral - hw, top_y - 0.02), (lateral + hw, top_y - 0.02), (lateral, peak_y)], "x", min(x_front, x_back), max(x_front, x_back), "mat_plaster", tint=(0.98, 0.96, 0.94))
            self.add_window(face, x_front, lateral, base_y + 0.14, top_y - 0.06, width * 0.62, shutters=False)
            run = hw + 0.22
            rise = peak_y - (top_y - 0.06)
            ang = math.atan2(rise, run)
            slen = math.hypot(run, rise)
            xf_oh = x_front + s * 0.22
            orig = Vector((xf_oh, peak_y, lateral))
            u_ax = Vector((1.0, 0.0, 0.0))
            for sz in (-1.0, 1.0):
                v_ax = Vector((0.0, math.sin(ang), -sz * math.cos(ang)))
                self.add_slope_panel(
                    (0.5 * (x_back + xf_oh), 0.5 * (peak_y + top_y - 0.06), lateral + sz * 0.5 * run),
                    (abs(xf_oh - x_back), slen + 0.06, 0.11),
                    u_ax,
                    v_ax,
                    orig,
                    self.roof_mat,
                )
            self.add_bounds_box(min(x_back, xf_oh), max(x_back, xf_oh), peak_y - 0.01, peak_y + 0.09, lateral - 0.07, lateral + 0.07, "mat_ashlar")

    def add_chimney(self, cx: float, cz: float, y0: float, y1: float, half_w: float = 0.36) -> None:
        self.add_bounds_box(cx - half_w, cx + half_w, y0, y1 - 0.36, cz - half_w, cz + half_w, "mat_ashlar", tint=(0.94, 0.92, 0.89), ao_y=(y0, y1, 0.86, 0.98))
        self.add_bounds_box(cx - half_w - 0.07, cx + half_w + 0.07, y1 - 0.36, y1 - 0.16, cz - half_w - 0.07, cz + half_w + 0.07, "mat_ashlar", tint=(0.98, 0.96, 0.93))
        self.add_lathe((cx, cz), [(0.16, y1 - 0.16), (0.13, y1 - 0.04), (0.17, y1)], 6, "mat_ashlar", tint=(0.92, 0.90, 0.87))

    def add_bay_window(self, face: str, wall_coord: float, lateral: float, y0: float, y1: float, width: float = 1.64, proj: float = 0.44) -> None:
        hw = width * 0.5
        if face == "-z":
            z0, z1 = wall_coord - proj, wall_coord + 0.04
            self.add_bounds_box(lateral - hw, lateral + hw, y0, y1, z0, z1, "mat_plaster", tint=(0.98, 0.96, 0.94))
            self.add_bounds_box(lateral - hw - 0.06, lateral + hw + 0.06, y0 - 0.10, y0 + 0.04, z0 - 0.04, z1, "mat_oak_timber")
            for sx in (-0.75, 0.75):
                self.add_strut((lateral + sx * hw, y0 - 0.40, wall_coord), (lateral + sx * hw, y0 - 0.06, z0 + 0.06), 0.08, 0.08, "mat_oak_timber")
            for sx in (-1.0, 1.0):
                self.add_box((lateral + sx * hw, 0.5 * (y0 + y1), z0), (0.11, y1 - y0, 0.11), "mat_oak_timber")
            self.add_window("-z", z0, lateral, y0 + 0.34, y1 - 0.22, width * 0.74, shutters=False, double_mullion=True)
            self.add_slope_panel(
                (lateral, y1 + 0.24, 0.5 * (z0 - 0.12 + wall_coord)),
                (width + 0.32, math.hypot(proj + 0.16, 0.46), 0.10),
                Vector((1.0, 0.0, 0.0)),
                Vector((0.0, 0.46, proj + 0.16)),
                Vector((lateral, y1 + 0.46, wall_coord)),
                self.roof_mat,
            )
        elif face in ("-x", "+x"):
            s = -1.0 if face == "-x" else 1.0
            x0, x1 = (wall_coord - proj, wall_coord + 0.04) if s < 0 else (wall_coord - 0.04, wall_coord + proj)
            x_out = wall_coord + s * proj
            self.add_bounds_box(x0, x1, y0, y1, lateral - hw, lateral + hw, "mat_plaster", tint=(0.98, 0.96, 0.94))
            self.add_bounds_box(x0 - (0.04 if s < 0 else 0.0), x1 + (0.04 if s > 0 else 0.0), y0 - 0.10, y0 + 0.04, lateral - hw - 0.06, lateral + hw + 0.06, "mat_oak_timber")
            for sz in (-0.75, 0.75):
                self.add_strut((wall_coord, y0 - 0.40, lateral + sz * hw), (x_out - s * 0.06, y0 - 0.06, lateral + sz * hw), 0.08, 0.08, "mat_oak_timber")
            for sz in (-1.0, 1.0):
                self.add_box((x_out, 0.5 * (y0 + y1), lateral + sz * hw), (0.11, y1 - y0, 0.11), "mat_oak_timber")
            self.add_window(face, x_out, lateral, y0 + 0.34, y1 - 0.22, width * 0.74, shutters=False, double_mullion=True)
            self.add_slope_panel(
                (0.5 * (x_out + s * 0.12 + wall_coord), y1 + 0.24, lateral),
                (width + 0.32, math.hypot(proj + 0.16, 0.46), 0.10),
                Vector((0.0, 0.0, 1.0)),
                Vector((-s * (proj + 0.16), 0.46, 0.0)),
                Vector((wall_coord, y1 + 0.46, lateral)),
                self.roof_mat,
            )

    def apply_overhang_ao(self, bands: list[tuple[float, float, float]]) -> None:
        for f in self.bm.faces:
            if f.material_index == self.mat_idx["mat_window_glow"]:
                continue
            for loop in f.loops:
                y = loop.vert.co.y
                ao = 1.0
                for y_lo, y_hi, min_ao in bands:
                    if y_lo <= y <= y_hi:
                        t = max(0.0, min(1.0, (y_hi - y) / max(y_hi - y_lo, 1e-4)))
                        s = t * t * (3.0 - 2.0 * t)
                        ao = min(ao, min_ao + (1.0 - min_ao) * s)
                if ao < 0.999:
                    c = loop[self.col_layer]
                    loop[self.col_layer] = (
                        _clamp_ao(c[0] * ao),
                        _clamp_ao(c[1] * ao),
                        _clamp_ao(c[2] * ao),
                        1.0,
                    )

    def add_rose_window(self, cx: float, cy: float, wall_z: float, radius: float, spokes: int = 12) -> None:
        z_glass = wall_z - 0.04
        z_tracery = wall_z - 0.09
        ring_vs = [
            self.bm.verts.new((cx + (radius - 0.06) * math.cos(2.0 * math.pi * i / spokes), cy + (radius - 0.06) * math.sin(2.0 * math.pi * i / spokes), z_glass))
            for i in range(spokes)
        ]
        center_v = self.bm.verts.new((cx, cy, z_glass))
        glass_faces = [self.bm.faces.new([center_v, ring_vs[(i + 1) % spokes], ring_vs[i]]) for i in range(spokes)]
        bmesh.ops.recalc_face_normals(self.bm, faces=glass_faces)
        for f in glass_faces:
            if f.normal.z > 0.0:
                f.normal_flip()
            for loop in f.loops:
                d = loop.vert.co - Vector((cx, cy, z_glass))
                loop[self.uv_layer].uv = (d.x / (2.0 * radius) + 0.5, d.y / (2.0 * radius) + 0.5)
        self._paint_faces(glass_faces, "mat_window_glow", tint=(1.0, 1.0, 1.0), preserve_uv=True)

        r_in = radius - 0.08
        r_out = radius + 0.24
        for i in range(spokes):
            a0 = 2.0 * math.pi * i / spokes
            a1 = 2.0 * math.pi * (i + 1) / spokes
            pts = [
                (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)),
                (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)),
                (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)),
                (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)),
            ]
            t = 0.94 + (i % 2) * 0.04
            self.add_prism(pts, "z", wall_z - 0.16, wall_z + 0.04, "mat_ashlar", tint=(t, t * 0.98, t * 0.94))
            self.add_strut((cx, cy, z_tracery), (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0), z_tracery), 0.06, 0.06, "mat_ashlar", tint=(0.94, 0.92, 0.88))
            am = 0.5 * (a0 + a1)
            r_mid = radius * 0.54
            self.add_strut(
                (cx + r_mid * math.cos(a0), cy + r_mid * math.sin(a0), z_tracery),
                (cx + r_mid * math.cos(a1), cy + r_mid * math.sin(a1), z_tracery),
                0.06,
                0.06,
                "mat_ashlar",
                tint=(0.95, 0.93, 0.89),
            )
            self.add_box((cx + r_out * math.cos(am), cy + r_out * math.sin(am), wall_z - 0.14), (0.14, 0.14, 0.12), "mat_brass")
        self.add_box((cx, cy, z_tracery - 0.03), (0.28, 0.28, 0.10), "mat_brass")

    def export(self, filepath: Path) -> None:
        glass_idx = self.mat_idx["mat_window_glow"]
        for f in self.bm.faces:
            f.material_index = 1 if f.material_index == glass_idx else 0

        ngons = [f for f in self.bm.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(self.bm, faces=ngons)

        mesh = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(mesh)
        self.bm.free()

        if "Col" in mesh.color_attributes:
            col_attr = mesh.color_attributes["Col"]
            mesh.color_attributes.active_color = col_attr
            if hasattr(mesh.color_attributes, "render_color_index"):
                mesh.color_attributes.render_color_index = list(mesh.color_attributes).index(col_attr)

        for mname in ("mat_house_trim_atlas", "mat_window_glow"):
            mesh.materials.append(_get_or_create_material(mname))

        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

        bpy.ops.export_scene.gltf(
            filepath=str(filepath),
            export_format="GLB",
            use_selection=True,
            export_apply=True,
            export_draco_mesh_compression_enable=False,
            export_normals=True,
            export_tangents=False,
            export_texcoords=True,
            export_vertex_color="ACTIVE",
            export_active_vertex_color_when_no_material=True,
            export_yup=True,
            export_materials="EXPORT",
        )
        _verify_exported_glb(filepath, ["mat_house_trim_atlas", "mat_window_glow"])
        tris = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
        print(f"[EXPORT] {filepath.name}: tris={tris}, size={filepath.stat().st_size/1024:.1f} KiB")


def _verify_exported_glb(filepath: Path, expected_mats: list[str]) -> None:
    data = filepath.read_bytes()
    assert len(data) < MAX_GLB_BYTES, f"{filepath.name} exceeds 3 MiB: {len(data)}"
    c0_len, _ = struct.unpack("<II", data[12:20])
    gltf = json.loads(data[20 : 20 + c0_len].decode("utf-8"))
    c1_off = 20 + c0_len
    c1_len = struct.unpack("<I", data[c1_off : c1_off + 4])[0]
    bin_blob = data[c1_off + 8 : c1_off + 8 + c1_len]

    assert gltf.get("images", []) == [], f"{filepath.name} has embedded images"
    assert gltf.get("textures", []) == [], f"{filepath.name} has embedded textures"
    for node in gltf.get("nodes", []):
        n = node.get("name", "").lower()
        assert not n.endswith(("-col", "-colonly", "-convcol", "-convcolonly")), f"Collider node in {filepath.name}: {n}"

    mat_names = [m.get("name") for m in gltf.get("materials", [])]
    assert mat_names == expected_mats, f"{filepath.name} mats={mat_names} != {expected_mats}"

    prims = [pr for m in gltf.get("meshes", []) for pr in m.get("primitives", [])]
    assert len(prims) == len(expected_mats), f"{filepath.name} surface_count={len(prims)} != {len(expected_mats)}"
    for idx, pr in enumerate(prims):
        attrs = pr.get("attributes", {})
        for req in ("POSITION", "NORMAL", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0"):
            assert req in attrs, f"{filepath.name} prim {idx} missing {req}"
        assert "COLOR_1" not in attrs, f"{filepath.name} prim {idx} has unexpected COLOR_1"

    acc = gltf["accessors"][prims[0]["attributes"]["TEXCOORD_1"]]
    bv = gltf["bufferViews"][acc["bufferView"]]
    stride = bv.get("byteStride") or 8
    base_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    valid_u = {k / 7.0 for k in range(8)}
    for i in range(acc["count"]):
        u, v = struct.unpack_from("<ff", bin_blob, base_off + i * stride)
        tile_id = round(u * 7.0)
        assert abs(u - tile_id / 7.0) < 1e-4 and tile_id in range(8), f"{filepath.name} bad UV2.x={u}"
        exp_v = 0.5 if tile_id == 0 else (1.0 if tile_id in (4, 5) else 0.0)
        assert abs(v - exp_v) < 1e-4, f"{filepath.name} tile {tile_id} UV2.y={v} != {exp_v}"


def _reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _get_or_create_material(name: str) -> bpy.types.Material:
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    spec = EXPORT_SPECS[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    r, g, b = _srgb_hex_to_linear(spec["hex"])
    bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
    bsdf.inputs["Metallic"].default_value = spec.get("metallic", 0.0)
    bsdf.inputs["Roughness"].default_value = spec.get("roughness", 0.78)
    if "emission_hex" in spec:
        er, eg, eb = _srgb_hex_to_linear(spec["emission_hex"])
        bsdf.inputs["Emission Color"].default_value = (er, eg, eb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = spec.get("emission_strength", 0.5)
    return mat


def build_house_1f_a(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3House1FA", "mat_roof_terracotta")
    hx, hz = 2.74, 2.16
    plinth_top, wall_top = 0.85, 3.65
    door_cx, door_w = -0.80, 1.22
    hw_d = door_w * 0.5

    b.add_plinth_base(hx, hz, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(door_cx - hw_d - 0.14, door_cx + hw_d + 0.14))
    b.add_bounds_box(-hx, hx, plinth_top, wall_top, -hz, hz, "mat_plaster", tint=(0.99, 0.97, 0.94), ao_y=(plinth_top, wall_top, 0.90, 1.0))
    b.add_corner_quoins(hx, hz, plinth_top + 0.08, wall_top - 0.16, courses=5, long_len=0.42, short_len=0.22)

    b.add_wall_half_timber("-z", hx, hz, plinth_top + 0.06, wall_top, bays=3, skip_x_range=(door_cx - hw_d - 0.22, door_cx + hw_d + 0.22))
    b.add_wall_half_timber("+z", hx, hz, plinth_top + 0.06, wall_top, bays=3)
    b.add_wall_half_timber("-x", hx, hz, plinth_top + 0.06, wall_top, bays=2)
    b.add_wall_half_timber("+x", hx, hz, plinth_top + 0.06, wall_top, bays=2)

    b.add_front_arched_door(door_cx, -hz, door_w=door_w, spring_y=1.60, with_porch=True, with_lantern=True)
    b.add_window("-z", -hz, 1.18, 1.24, 2.60, 1.02, shutters=True, arched_stone=True)
    b.add_bounds_box(0.62, 1.74, 0.98, 1.16, -hz - 0.28, -hz - 0.04, "mat_oak_timber", tint=(0.88, 0.85, 0.82))
    b.add_window("+z", hz, -1.06, 1.24, 2.58, 0.94, shutters=True)
    b.add_window("+z", hz, 1.06, 1.24, 2.58, 0.94, shutters=True)
    b.add_window("-x", -hx, -0.82, 1.26, 2.52, 0.74, shutters=True)
    b.add_window("-x", -hx, 0.82, 1.26, 2.52, 0.74, shutters=True)
    b.add_window("+x", hx, 0.18, 1.24, 2.58, 1.06, shutters=True, arched_stone=True)

    b.add_roof_gable_z(hx, hz, wall_top + 0.02, 7.12, oh_x=0.48, oh_z=0.48, gable_windows=True, finials=True)
    b.add_dormer("+x", -0.32, 4.18, hx + 0.08, width=1.18, height=1.04)
    b.add_chimney(-1.50, 0.55, 4.20, 7.58, half_w=0.34)

    b.apply_overhang_ao([(3.20, 3.68, 0.80)])
    b.export(out_dir / "maro_v3_house_1f_a.glb")


def build_house_1f_b(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3House1FB", "mat_roof_blue")
    hx, hz = 2.98, 2.34
    plinth_top, wall_top = 0.85, 3.72
    door_cx, door_w = 0.92, 1.24
    hw_d = door_w * 0.5

    b.add_plinth_base(hx, hz, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(door_cx - hw_d - 0.14, door_cx + hw_d + 0.14))
    b.add_bounds_box(-hx, hx, plinth_top, wall_top, -hz, hz, "mat_plaster", tint=(0.98, 0.97, 0.95), ao_y=(plinth_top, wall_top, 0.90, 1.0))
    b.add_corner_quoins(hx, hz, plinth_top + 0.08, wall_top - 0.16, courses=5, long_len=0.44, short_len=0.24)

    b.add_wall_half_timber("-z", hx, hz, plinth_top + 0.06, wall_top, bays=4, mid_rail_y=2.84, skip_x_range=(door_cx - hw_d - 0.22, door_cx + hw_d + 0.22))
    b.add_wall_half_timber("+z", hx, hz, plinth_top + 0.06, wall_top, bays=4)
    b.add_wall_half_timber("-x", hx, hz, plinth_top + 0.06, wall_top, bays=2)
    b.add_wall_half_timber("+x", hx, hz, plinth_top + 0.06, wall_top, bays=3)

    b.add_front_arched_door(door_cx, -hz, door_w=door_w, spring_y=1.62, with_porch=False, with_lantern=True)
    b.add_window("-z", -hz, -1.16, 1.24, 2.58, 1.36, shutters=True, double_mullion=True)
    b.add_slope_panel(
        (-1.16, 2.96, -hz - 0.28),
        (2.14, 0.72, 0.09),
        Vector((1.0, 0.0, 0.0)),
        Vector((0.0, 0.28, 0.60)),
        Vector((-1.16, 3.10, -hz)),
        "mat_oak_timber",
        tint=(0.88, 0.85, 0.82),
    )
    for ax in (-2.06, -0.26):
        b.add_strut((ax, 2.34, -hz), (ax, 2.82, -hz - 0.48), 0.075, 0.075, "mat_oak_timber")

    b.add_window("+z", hz, -1.24, 1.24, 2.58, 0.96, shutters=True)
    b.add_window("+z", hz, 0.0, 1.24, 2.58, 0.86, shutters=False)
    b.add_window("+z", hz, 1.24, 1.24, 2.58, 0.96, shutters=True)
    b.add_window("-x", -hx, 0.0, 1.24, 2.62, 1.24, shutters=True, arched_stone=True, double_mullion=True)
    b.add_window("+x", hx, -0.88, 1.24, 2.54, 0.84, shutters=True)
    b.add_window("+x", hx, 0.88, 1.24, 2.54, 0.84, shutters=True)

    b.add_roof_gable_x(hx, hz, wall_top + 0.02, 7.46, oh_x=0.48, oh_z=0.48, gable_windows=True, finials=True)
    b.add_dormer("-z", -0.55, 4.30, -hz - 0.08, width=1.62, height=1.22, finial=True)
    b.add_dormer("+z", 1.28, 4.34, hz + 0.06, width=1.04, height=0.96)
    b.add_chimney(1.96, 0.96, 4.10, 7.96, half_w=0.36)

    b.apply_overhang_ao([(3.26, 3.74, 0.80)])
    b.export(out_dir / "maro_v3_house_1f_b.glb")


def build_house_2f_a(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3House2FA", "mat_roof_terracotta")
    hx1, hz1 = 3.04, 2.34
    hx2, hz2 = 3.22, 2.52
    plinth_top, y_1f, y_2f = 0.85, 3.65, 6.95
    door_cx, door_w = -0.90, 1.26
    hw_d = door_w * 0.5

    b.add_plinth_base(hx1, hz1, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(door_cx - hw_d - 0.14, door_cx + hw_d + 0.14))
    b.add_bounds_box(-hx1, hx1, plinth_top, y_1f, -hz1, hz1, "mat_plaster", tint=(0.98, 0.96, 0.93), ao_y=(plinth_top, y_1f, 0.88, 1.0))
    b.add_corner_quoins(hx1, hz1, plinth_top + 0.08, y_1f - 0.14, courses=5, long_len=0.44, short_len=0.24)

    b.add_bounds_box(-hx2 - 0.04, hx2 + 0.04, y_1f, y_1f + 0.22, -hz2 - 0.04, hz2 + 0.04, "mat_oak_timber", tint=(0.90, 0.88, 0.86))
    for jx in (-2.3, -0.78, 0.78, 2.3):
        for sz in (-1.0, 1.0):
            b.add_strut((jx, y_1f - 0.36, sz * hz1), (jx, y_1f + 0.06, sz * (hz2 - 0.04)), 0.09, 0.09, "mat_oak_timber", tint=(0.86, 0.84, 0.82))
    for jz in (-1.6, 0.0, 1.6):
        for sx in (-1.0, 1.0):
            b.add_strut((sx * hx1, y_1f - 0.36, jz), (sx * (hx2 - 0.04), y_1f + 0.06, jz), 0.09, 0.09, "mat_oak_timber", tint=(0.86, 0.84, 0.82))

    b.add_bounds_box(-hx2, hx2, y_1f + 0.22, y_2f, -hz2, hz2, "mat_plaster", tint=(0.99, 0.97, 0.94), ao_y=(y_1f + 0.22, y_2f, 0.92, 1.0))

    b.add_wall_half_timber("-z", hx1, hz1, plinth_top + 0.06, y_1f, bays=3, skip_x_range=(door_cx - hw_d - 0.22, door_cx + hw_d + 0.22))
    b.add_wall_half_timber("+z", hx1, hz1, plinth_top + 0.06, y_1f, bays=3)
    b.add_wall_half_timber("-x", hx1, hz1, plinth_top + 0.06, y_1f, bays=2)
    b.add_wall_half_timber("+x", hx1, hz1, plinth_top + 0.06, y_1f, bays=2)

    b.add_wall_half_timber("-z", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.92)
    b.add_wall_half_timber("+z", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.92)
    b.add_wall_half_timber("-x", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.92)
    b.add_wall_half_timber("+x", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.92)

    b.add_front_arched_door(door_cx, -hz1, door_w=door_w, spring_y=1.64, with_porch=False, with_lantern=True)
    b.add_window("-z", -hz1, 1.20, 1.26, 2.64, 1.10, shutters=True, arched_stone=True)
    b.add_window("+z", hz1, -1.20, 1.26, 2.64, 1.00, shutters=True)
    b.add_window("+z", hz1, 1.20, 1.26, 2.64, 1.00, shutters=True)
    b.add_window("-x", -hx1, 0.0, 1.26, 2.64, 1.06, shutters=True)
    b.add_window("+x", hx1, 0.0, 1.26, 2.64, 1.06, shutters=True)

    b.add_bay_window("-z", -hz2, 0.0, y_1f + 0.72, y_2f - 0.44, width=1.80, proj=0.44)
    b.add_window("-z", -hz2, -2.02, y_1f + 0.96, y_2f - 0.56, 0.88, shutters=True)
    b.add_window("-z", -hz2, 2.02, y_1f + 0.96, y_2f - 0.56, 0.88, shutters=True)
    b.add_window("+z", hz2, -1.26, y_1f + 0.96, y_2f - 0.56, 1.02, shutters=True)
    b.add_window("+z", hz2, 1.26, y_1f + 0.96, y_2f - 0.56, 1.02, shutters=True)
    b.add_window("-x", -hx2, -0.92, y_1f + 0.96, y_2f - 0.56, 0.90, shutters=True)
    b.add_window("-x", -hx2, 0.92, y_1f + 0.96, y_2f - 0.56, 0.90, shutters=True)
    b.add_window("+x", hx2, -0.92, y_1f + 0.96, y_2f - 0.56, 0.90, shutters=True)
    b.add_window("+x", hx2, 0.92, y_1f + 0.96, y_2f - 0.56, 0.90, shutters=True)

    b.add_roof_gable_z(hx2, hz2, y_2f + 0.02, 10.74, oh_x=0.50, oh_z=0.50, gable_windows=True, finials=True)
    b.add_chimney(-1.70, 0.45, 7.10, 11.18, half_w=0.38)

    b.apply_overhang_ao([(3.20, 3.66, 0.80), (6.48, 6.96, 0.80)])
    b.export(out_dir / "maro_v3_house_2f_a.glb")


def build_house_2f_b(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3House2FB", "mat_roof_blue")
    hx1, hz1 = 3.36, 2.50
    hx2, hz2 = 3.56, 2.70
    plinth_top, y_1f, y_2f = 0.85, 3.72, 7.10
    door_cx, door_w = 1.04, 1.34
    hw_d = door_w * 0.5

    b.add_plinth_base(hx1, hz1, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(door_cx - hw_d - 0.14, door_cx + hw_d + 0.14))
    b.add_bounds_box(-hx1, hx1, plinth_top, y_1f, -hz1, hz1, "mat_plaster", tint=(0.98, 0.96, 0.94), ao_y=(plinth_top, y_1f, 0.88, 1.0))
    b.add_corner_quoins(hx1, hz1, plinth_top + 0.08, y_1f - 0.14, courses=5, long_len=0.50, short_len=0.28)

    b.add_bounds_box(-hx2 - 0.04, hx2 + 0.04, y_1f, y_1f + 0.22, -hz2 - 0.04, hz2 + 0.04, "mat_oak_timber", tint=(0.90, 0.88, 0.86))
    for jx in (-2.5, -0.95, 0.95, 2.5):
        for sz in (-1.0, 1.0):
            b.add_strut((jx, y_1f - 0.38, sz * hz1), (jx, y_1f + 0.06, sz * (hz2 - 0.04)), 0.095, 0.095, "mat_oak_timber")
    for jz in (-1.7, 0.0, 1.7):
        for sx in (-1.0, 1.0):
            b.add_strut((sx * hx1, y_1f - 0.38, jz), (sx * (hx2 - 0.04), y_1f + 0.06, jz), 0.095, 0.095, "mat_oak_timber")

    b.add_bounds_box(-hx2, hx2, y_1f + 0.22, y_2f, -hz2, hz2, "mat_plaster", tint=(0.99, 0.97, 0.94), ao_y=(y_1f + 0.22, y_2f, 0.92, 1.0))

    b.add_wall_half_timber("-z", hx1, hz1, plinth_top + 0.06, y_1f, bays=4, skip_x_range=(door_cx - hw_d - 0.22, door_cx + hw_d + 0.22))
    b.add_wall_half_timber("+z", hx1, hz1, plinth_top + 0.06, y_1f, bays=4)
    b.add_wall_half_timber("-x", hx1, hz1, plinth_top + 0.06, y_1f, bays=3)
    b.add_wall_half_timber("+x", hx1, hz1, plinth_top + 0.06, y_1f, bays=3)

    b.add_wall_half_timber("-z", hx2, hz2, y_1f + 0.22, y_2f, bays=4, mid_rail_y=y_1f + 0.94)
    b.add_wall_half_timber("+z", hx2, hz2, y_1f + 0.22, y_2f, bays=4, mid_rail_y=y_1f + 0.94)
    b.add_wall_half_timber("-x", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.94)
    b.add_wall_half_timber("+x", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.94)

    b.add_front_arched_door(door_cx, -hz1, door_w=door_w, spring_y=1.68, with_porch=False, with_lantern=True)
    b.add_window("-z", -hz1, -1.42, 1.24, 2.70, 1.44, shutters=True, arched_stone=True, double_mullion=True)
    b.add_window("+z", hz1, -1.42, 1.24, 2.70, 1.12, shutters=True, arched_stone=True)
    b.add_window("+z", hz1, 1.42, 1.24, 2.70, 1.12, shutters=True, arched_stone=True)
    b.add_window("-x", -hx1, 0.0, 1.24, 2.70, 1.28, shutters=True, arched_stone=True, double_mullion=True)
    b.add_window("+x", hx1, 0.0, 1.24, 2.70, 1.28, shutters=True, arched_stone=True, double_mullion=True)

    b.add_window("-z", -hz2, -1.58, y_1f + 1.00, y_2f - 0.56, 1.16, shutters=True, double_mullion=True)
    b.add_window("-z", -hz2, 1.58, y_1f + 1.00, y_2f - 0.56, 1.16, shutters=True, double_mullion=True)
    b.add_window("-z", -hz2, 0.0, y_1f + 1.00, y_2f - 0.56, 0.92, shutters=False)
    b.add_window("+z", hz2, -1.45, y_1f + 1.00, y_2f - 0.56, 1.10, shutters=True)
    b.add_window("+z", hz2, 1.45, y_1f + 1.00, y_2f - 0.56, 1.10, shutters=True)
    b.add_window("-x", -hx2, -1.00, y_1f + 1.00, y_2f - 0.56, 1.00, shutters=True)
    b.add_window("-x", -hx2, 1.00, y_1f + 1.00, y_2f - 0.56, 1.00, shutters=True)
    b.add_window("+x", hx2, -1.00, y_1f + 1.00, y_2f - 0.56, 1.00, shutters=True)
    b.add_window("+x", hx2, 1.00, y_1f + 1.00, y_2f - 0.56, 1.00, shutters=True)

    bz0, bz1 = -hz2 - 0.50, -hz2 + 0.04
    b.add_bounds_box(-2.06, 2.06, y_1f + 0.14, y_1f + 0.28, bz0, bz1, "mat_oak_timber")
    b.add_bounds_box(-2.10, 2.10, y_1f + 1.06, y_1f + 1.15, bz0 - 0.02, bz0 + 0.08, "mat_oak_timber")
    for sx in (-2.02, 2.02):
        b.add_bounds_box(sx - 0.05, sx + 0.05, y_1f + 1.06, y_1f + 1.15, bz0, bz1, "mat_oak_timber")
    for px in (-2.02, -1.01, 0.0, 1.01, 2.02):
        b.add_bounds_box(px - 0.055, px + 0.055, y_1f + 0.28, y_1f + 1.10, bz0, bz0 + 0.08, "mat_oak_timber")
        b.add_strut((px, y_1f - 0.38, -hz1), (px, y_1f + 0.16, bz0 + 0.08), 0.08, 0.08, "mat_oak_timber")
    for k in range(9):
        bx = -1.78 + 3.56 * k / 8.0
        b.add_bounds_box(bx - 0.016, bx + 0.016, y_1f + 0.28, y_1f + 1.06, bz0 + 0.02, bz0 + 0.06, "mat_wrought_iron")

    sign_x = -2.42
    sign_y = 3.16
    b.add_bounds_box(sign_x - 0.03, sign_x + 0.03, sign_y, sign_y + 0.06, -hz1 - 0.72, -hz1 + 0.04, "mat_wrought_iron")
    b.add_strut((sign_x, sign_y - 0.36, -hz1), (sign_x, sign_y + 0.02, -hz1 - 0.56), 0.03, 0.03, "mat_wrought_iron")
    b.add_bounds_box(sign_x - 0.04, sign_x + 0.04, sign_y - 0.52, sign_y - 0.08, -hz1 - 0.66, -hz1 - 0.16, "mat_oak_timber")
    b.add_bounds_box(sign_x - 0.052, sign_x + 0.052, sign_y - 0.36, sign_y - 0.24, -hz1 - 0.50, -hz1 - 0.32, "mat_brass")

    b.add_roof_gable_x(hx2, hz2, y_2f + 0.02, 11.14, oh_x=0.52, oh_z=0.52, gable_windows=True, finials=True)
    b.add_dormer("-z", -1.54, 7.68, -hz2 - 0.04, width=1.26, height=1.12, finial=True)
    b.add_dormer("-z", 1.54, 7.68, -hz2 - 0.04, width=1.26, height=1.12, finial=True)
    b.add_chimney(2.02, 1.12, 7.20, 11.58, half_w=0.38)

    b.apply_overhang_ao([(3.24, 3.74, 0.80), (6.62, 7.12, 0.80)])
    b.export(out_dir / "maro_v3_house_2f_b.glb")


def build_house_2f_c(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3House2FC", "mat_roof_terracotta")
    hx1, hz1 = 2.84, 2.24
    hx2, hz2 = 3.04, 2.44
    plinth_top, y_1f, y_2f = 0.85, 3.55, 6.75
    door_cx, door_w = 0.84, 1.24
    hw_d = door_w * 0.5

    b.add_plinth_base(hx1, hz1, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(door_cx - hw_d - 0.14, door_cx + hw_d + 0.14))
    b.add_bounds_box(-hx1, hx1, plinth_top, y_1f, -hz1, hz1, "mat_ashlar", tint=(0.95, 0.93, 0.89), ao_y=(plinth_top, y_1f, 0.86, 0.98))
    b.add_corner_quoins(hx1, hz1, plinth_top + 0.08, y_1f - 0.14, courses=5, long_len=0.44, short_len=0.24)

    b.add_bounds_box(-hx2 - 0.04, hx2 + 0.04, y_1f, y_1f + 0.22, -hz2 - 0.04, hz2 + 0.04, "mat_oak_timber")
    for jx in (-2.15, -0.68, 0.68, 2.15):
        for sz in (-1.0, 1.0):
            b.add_strut((jx, y_1f - 0.36, sz * hz1), (jx, y_1f + 0.06, sz * (hz2 - 0.04)), 0.09, 0.09, "mat_oak_timber")
    for jz in (-1.45, 0.0, 1.45):
        for sx in (-1.0, 1.0):
            b.add_strut((sx * hx1, y_1f - 0.36, jz), (sx * (hx2 - 0.04), y_1f + 0.06, jz), 0.09, 0.09, "mat_oak_timber")

    b.add_bounds_box(-hx2, hx2, y_1f + 0.22, y_2f, -hz2, hz2, "mat_plaster", tint=(0.99, 0.97, 0.94), ao_y=(y_1f + 0.22, y_2f, 0.92, 1.0))

    b.add_wall_half_timber("-z", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.88)
    b.add_wall_half_timber("+z", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.88)
    b.add_wall_half_timber("-x", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.88)
    b.add_wall_half_timber("+x", hx2, hz2, y_1f + 0.22, y_2f, bays=3, mid_rail_y=y_1f + 0.88)

    b.add_front_arched_door(door_cx, -hz1, door_w=door_w, spring_y=1.60, with_porch=False, with_lantern=True)
    b.add_window("-z", -hz1, -1.14, 1.18, 2.60, 1.24, shutters=True, arched_stone=True, double_mullion=True)
    b.add_window("+z", hz1, -1.08, 1.18, 2.58, 1.02, shutters=True, arched_stone=True)
    b.add_window("+z", hz1, 1.08, 1.18, 2.58, 1.02, shutters=True, arched_stone=True)
    b.add_window("-x", -hx1, 0.0, 1.18, 2.58, 1.10, shutters=True, arched_stone=True)
    b.add_window("+x", hx1, 0.0, 1.18, 2.58, 1.10, shutters=True, arched_stone=True)

    b.add_window("-z", -hz2, -1.22, y_1f + 0.92, y_2f - 0.52, 1.02, shutters=True)
    b.add_window("-z", -hz2, 1.22, y_1f + 0.92, y_2f - 0.52, 1.02, shutters=True)
    b.add_window("+z", hz2, -1.18, y_1f + 0.92, y_2f - 0.52, 1.00, shutters=True)
    b.add_window("+z", hz2, 1.18, y_1f + 0.92, y_2f - 0.52, 1.00, shutters=True)
    b.add_window("-x", -hx2, -0.86, y_1f + 0.92, y_2f - 0.52, 0.86, shutters=True)
    b.add_window("-x", -hx2, 0.86, y_1f + 0.92, y_2f - 0.52, 0.86, shutters=True)
    b.add_bay_window("+x", hx2, 0.0, y_1f + 0.68, y_2f - 0.42, width=1.64, proj=0.44)

    b.add_roof_gable_x(hx2, hz2, y_2f + 0.02, 10.28, oh_x=0.50, oh_z=0.50, gable_windows=True, finials=True)
    b.add_dormer("-z", 0.0, 7.26, -hz2 - 0.12, width=1.80, height=1.32, finial=True)
    b.add_dormer("+z", 0.0, 7.36, hz2 + 0.04, width=1.28, height=1.10)
    b.add_chimney(-1.64, 0.92, 6.95, 10.74, half_w=0.36)

    b.apply_overhang_ao([(3.10, 3.56, 0.80), (6.30, 6.76, 0.80)])
    b.export(out_dir / "maro_v3_house_2f_c.glb")


def build_guild_hall(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3GuildHall", "mat_roof_blue")
    hx1, hz1 = 4.65, 4.85
    hx2, hz2 = 4.95, 5.05
    plinth_top, y_1f, y_2f = 1.05, 4.25, 8.15

    b.add_plinth_base(hx1, hz1, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(-2.35, 2.35))
    b.add_bounds_box(-hx1, hx1, plinth_top, y_1f, -hz1, hz1, "mat_ashlar", tint=(0.96, 0.94, 0.90), ao_y=(plinth_top, y_1f, 0.86, 0.99))
    b.add_corner_quoins(hx1, hz1, plinth_top + 0.08, y_1f - 0.16, courses=6, long_len=0.56, short_len=0.30)

    b.add_bounds_box(-hx2 - 0.05, hx2 + 0.05, y_1f, y_1f + 0.24, -hz2 - 0.05, hz2 + 0.05, "mat_oak_timber", tint=(0.90, 0.88, 0.86))
    for jx in (-3.8, -2.0, 2.0, 3.8):
        for sz in (-1.0, 1.0):
            b.add_strut((jx, y_1f - 0.42, sz * hz1), (jx, y_1f + 0.06, sz * (hz2 - 0.04)), 0.11, 0.11, "mat_oak_timber")
    for jz in (-3.5, -1.2, 1.2, 3.5):
        for sx in (-1.0, 1.0):
            b.add_strut((sx * hx1, y_1f - 0.42, jz), (sx * (hx2 - 0.04), y_1f + 0.06, jz), 0.11, 0.11, "mat_oak_timber")

    b.add_bounds_box(-hx2, hx2, y_1f + 0.24, y_2f, -hz2, hz2, "mat_plaster", tint=(0.99, 0.97, 0.94), ao_y=(y_1f + 0.24, y_2f, 0.90, 1.0))
    b.add_wall_half_timber("-z", hx2, hz2, y_1f + 0.24, y_2f, bays=5, mid_rail_y=y_1f + 1.08)
    b.add_wall_half_timber("+z", hx2, hz2, y_1f + 0.24, y_2f, bays=5, mid_rail_y=y_1f + 1.08)
    b.add_wall_half_timber("-x", hx2, hz2, y_1f + 0.24, y_2f, bays=4, mid_rail_y=y_1f + 1.08)
    b.add_wall_half_timber("+x", hx2, hz2, y_1f + 0.24, y_2f, bays=4, mid_rail_y=y_1f + 1.08)

    # Double-arched Guild Entry vestibule on -Z reaching z=-6.60
    vz_in, vz_out = -hz1, -5.92
    b.add_bounds_box(-2.45, 2.45, -0.65, 0.34, -6.60, vz_in, "mat_stone_plinth", tint=(0.94, 0.92, 0.89), ao_y=(-0.65, 0.34, 0.80, 0.96))
    b.add_bounds_box(-2.30, 2.30, 0.34, 0.50, -6.32, vz_in, "mat_ashlar", tint=(0.98, 0.96, 0.92))
    b.add_bounds_box(-2.40, 2.40, 0.50, 4.10, vz_out, vz_in + 0.06, "mat_ashlar", tint=(0.97, 0.95, 0.91))
    for door_cx in (-1.06, 1.06):
        b.add_front_arched_door(door_cx, vz_out, door_w=1.22, spring_y=2.05, with_porch=False, with_lantern=(door_cx < 0))
    b.add_bounds_box(-0.22, 0.22, 0.50, 3.70, vz_out - 0.12, vz_out + 0.04, "mat_ashlar", tint=(0.99, 0.97, 0.93))
    b.add_box((0.0, 3.45, vz_out - 0.16), (0.64, 0.64, 0.12), "mat_brass")
    b.add_prism([(-2.55, 4.08), (2.55, 4.08), (0.0, 5.42)], "z", vz_out - 0.06, vz_in + 0.08, "mat_plaster", tint=(0.98, 0.96, 0.94))
    for sx in (-1.0, 1.0):
        ang = math.atan2(1.34, 2.75)
        b.add_slope_panel(
            (sx * 1.38, 4.75, 0.5 * (vz_out - 0.26 + vz_in)),
            (abs(vz_in - (vz_out - 0.26)), math.hypot(2.75, 1.34) + 0.08, 0.14),
            Vector((0.0, 0.0, 1.0)),
            Vector((-sx * math.cos(ang), math.sin(ang), 0.0)),
            Vector((0.0, 5.42, vz_out)),
            "mat_roof_blue",
        )

    # Rear Council Apse (+Z) reaching z=+6.60
    b.add_bounds_box(-2.85, 2.85, -0.65, 1.05, hz1, 6.45, "mat_stone_plinth", tint=(0.94, 0.92, 0.89))
    b.add_bounds_box(-2.75, 2.75, 1.05, 4.35, hz1, 6.38, "mat_ashlar", tint=(0.97, 0.95, 0.91))
    b.add_bounds_box(-2.85, 2.85, 4.35, 7.65, hz2, 6.42, "mat_plaster", tint=(0.98, 0.96, 0.93))
    b.add_frustum((0.0, 5.75), 7.65, 9.00, (6.10, 1.70), (4.20, 0.60), "mat_roof_blue")
    for wx in (-1.35, 1.35):
        b.add_window("+z", 6.38, wx, 1.70, 3.65, 1.04, shutters=True, arched_stone=True)
        b.add_window("+z", 6.42, wx, 5.10, 6.95, 1.02, shutters=True, double_mullion=True)

    # Side Bay Wings (-X, +X) reaching x=+-6.10
    for face, s in (("-x", -1.0), ("+x", 1.0)):
        b.add_window(face, s * hx1, -2.55, 1.60, 3.50, 1.18, shutters=True, arched_stone=True, double_mullion=True)
        b.add_window(face, s * hx1, 2.55, 1.60, 3.50, 1.18, shutters=True, arched_stone=True, double_mullion=True)
        b.add_bay_window(face, s * hx2, 0.0, y_1f + 0.72, y_2f - 0.56, width=2.40, proj=0.94)
        b.add_window(face, s * hx2, -2.75, y_1f + 1.05, y_2f - 0.65, 1.08, shutters=True)
        b.add_window(face, s * hx2, 2.75, y_1f + 1.05, y_2f - 0.65, 1.08, shutters=True)

    for wx in (-3.25, 3.25):
        b.add_window("-z", -hz1, wx, 1.60, 3.45, 1.08, shutters=True, arched_stone=True)
        b.add_window("-z", -hz2, wx, y_1f + 1.05, y_2f - 0.65, 1.08, shutters=True)
        b.add_window("+z", hz1, wx * 1.06, 1.60, 3.45, 1.02, shutters=True, arched_stone=True)
        b.add_window("+z", hz2, wx * 1.06, y_1f + 1.05, y_2f - 0.65, 1.02, shutters=True)
    b.add_window("-z", -hz2, -1.20, y_1f + 1.05, y_2f - 0.65, 1.04, shutters=False)
    b.add_window("-z", -hz2, 1.20, y_1f + 1.05, y_2f - 0.65, 1.04, shutters=False)

    b.add_roof_gable_z(hx2, hz2, y_2f + 0.02, 12.25, oh_x=0.65, oh_z=0.55, gable_windows=True, finials=True)
    for face, sx in (("-x", -1.0), ("+x", 1.0)):
        b.add_dormer(face, -2.25, 8.75, sx * (hx2 + 0.08), width=1.45, height=1.22, finial=True)
        b.add_dormer(face, 2.25, 8.75, sx * (hx2 + 0.08), width=1.45, height=1.22, finial=True)
    b.add_chimney(-2.90, 2.30, 8.20, 12.75, half_w=0.44)

    # Crest Bell Turret topping at y=14.50
    tz = -1.55
    b.add_bounds_box(-1.05, 1.05, 10.60, 12.15, tz - 1.05, tz + 1.05, "mat_ashlar", tint=(0.96, 0.94, 0.90))
    b.add_bounds_box(-1.14, 1.14, 12.05, 12.28, tz - 1.14, tz + 1.14, "mat_ashlar")
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            b.add_box((sx * 0.88, 12.88, tz + sz * 0.88), (0.20, 1.24, 0.20), "mat_oak_timber")
    b.add_lathe((0.0, tz), [(0.34, 12.42), (0.24, 12.72), (0.20, 13.02), (0.06, 13.14)], 8, "mat_brass")
    b.add_frustum((0.0, tz), 13.45, 13.95, (2.52, 2.52), (1.35, 1.35), "mat_roof_blue")
    b.add_frustum((0.0, tz), 13.95, 14.25, (1.35, 1.35), (0.24, 0.24), "mat_roof_blue")
    b.add_lathe((0.0, tz), [(0.12, 14.22), (0.06, 14.38), (0.02, 14.50)], 8, "mat_brass")

    b.apply_overhang_ao([(3.80, 4.28, 0.80), (7.60, 8.18, 0.80)])
    b.export(out_dir / "maro_v3_guild_hall.glb")


def build_cathedral(out_dir: Path) -> None:
    _reset_scene()
    b = HouseBuilder("MaroV3Cathedral", "mat_roof_blue")
    hx, hz = 4.50, 5.60
    plinth_top, wall_top = 1.35, 13.60

    b.add_plinth_base(hx, hz, plinth_top=plinth_top, skirt_bot=-0.65, door_cut=(-2.05, 2.05))
    b.add_bounds_box(-hx, hx, plinth_top, 9.20, -hz, hz, "mat_ashlar", tint=(0.96, 0.94, 0.90), ao_y=(plinth_top, 9.20, 0.86, 0.99))
    b.add_bounds_box(-hx, hx, 9.20, wall_top, -hz, hz, "mat_plaster", tint=(0.98, 0.96, 0.93), ao_y=(9.20, wall_top, 0.90, 1.0))
    for sy in (5.60, 9.20, 13.45):
        b.add_bounds_box(-hx - 0.14, hx + 0.14, sy - 0.14, sy + 0.14, -hz - 0.14, hz + 0.14, "mat_ashlar", tint=(0.99, 0.97, 0.93))
    b.add_corner_quoins(hx, hz, plinth_top + 0.10, 9.10, courses=8, long_len=0.62, short_len=0.34)

    # Side Aisles & Flying Buttress Piers reaching x=+-7.80
    for s in (-1.0, 1.0):
        ax0, ax1 = (hx, 6.60) if s > 0 else (-6.60, -hx)
        b.add_bounds_box(ax0, ax1, -0.65, 1.25, -4.30, 4.70, "mat_stone_plinth", tint=(0.94, 0.92, 0.89))
        b.add_bounds_box(ax0, ax1, 1.25, 6.40, -4.25, 4.65, "mat_ashlar", tint=(0.96, 0.94, 0.90))
        ang_aisle = math.atan2(1.55, 2.25)
        b.add_slope_panel(
            (s * 5.60, 7.12, 0.20),
            (9.25, math.hypot(2.25, 1.55), 0.16),
            Vector((0.0, 0.0, 1.0)),
            Vector((-s * math.cos(ang_aisle), math.sin(ang_aisle), 0.0)),
            Vector((s * hx, 7.90, 0.20)),
            "mat_roof_blue",
        )
        face = "+x" if s > 0 else "-x"
        for wz in (-2.40, 2.40):
            b.add_window(face, s * 6.60, wz, 2.35, 5.20, 0.98, shutters=False, arched_stone=True)
            b.add_window(face, s * hx, wz, 9.85, 12.50, 0.94, shutters=False, arched_stone=True)
        for bz in (-3.60, 0.0, 3.60):
            bx0, bx1 = (6.45, 7.80) if s > 0 else (-7.80, -6.45)
            b.add_bounds_box(bx0, bx1, -0.65, 1.40, bz - 0.56, bz + 0.56, "mat_stone_plinth", tint=(0.93, 0.91, 0.88))
            b.add_bounds_box(bx0 + (0.0 if s > 0 else 0.18), bx1 - (0.18 if s > 0 else 0.0), 1.40, 8.60, bz - 0.44, bz + 0.44, "mat_ashlar", tint=(0.97, 0.95, 0.91))
            b.add_frustum((s * 7.02, bz), 8.60, 9.75, (0.96, 0.92), (0.16, 0.16), "mat_ashlar", tint=(0.99, 0.97, 0.93))
            b.add_strut((s * 7.02, 7.90, bz), (s * (hx - 0.08), 11.45, bz), 0.36, 0.34, "mat_ashlar", tint=(0.97, 0.95, 0.91))

    # Front Narthex Triple-Arch Portal (-Z) reaching z=-7.50 & Rose Window
    b.add_bounds_box(-2.90, 2.90, -0.65, 0.48, -7.50, -hz, "mat_stone_plinth", tint=(0.94, 0.92, 0.89))
    b.add_bounds_box(-2.65, 2.65, 0.48, 0.72, -7.15, -hz, "mat_ashlar", tint=(0.98, 0.96, 0.92))
    b.add_bounds_box(-2.45, 2.45, 0.72, 6.90, -6.72, -hz + 0.10, "mat_ashlar", tint=(0.97, 0.95, 0.91))
    b.add_front_arched_door(0.0, -6.72, door_w=2.36, spring_y=3.10, with_porch=False, with_lantern=True)
    for sx in (-1.0, 1.0):
        b.add_box((sx * 1.95, 2.25, -7.02), (0.36, 3.20, 0.36), "mat_ashlar")
        b.add_lathe((sx * 1.95, -7.02), [(0.12, 3.85), (0.15, 4.02), (0.11, 4.18)], 6, "mat_window_glow")
        b.add_lathe((sx * 1.95, -7.02), [(0.18, 4.18), (0.04, 4.34)], 6, "mat_brass")
    b.add_prism([(-2.55, 6.90), (2.55, 6.90), (0.0, 8.75)], "z", -6.78, -hz + 0.08, "mat_ashlar", tint=(0.98, 0.96, 0.92))
    for sx in (-1.0, 1.0):
        ang_p = math.atan2(1.85, 2.80)
        b.add_slope_panel(
            (sx * 1.40, 7.82, -6.22),
            (1.36, math.hypot(2.80, 1.85), 0.14),
            Vector((0.0, 0.0, 1.0)),
            Vector((-sx * math.cos(ang_p), math.sin(ang_p), 0.0)),
            Vector((0.0, 8.75, -6.78)),
            "mat_roof_blue",
        )
    b.add_rose_window(0.0, 11.20, -hz, radius=1.62, spokes=12)

    # Rear Sanctuary Apse (+Z) reaching z=+7.50
    b.add_lathe((0.0, hz - 1.45), [(3.35, -0.65), (3.35, 1.35), (3.30, 10.60), (3.35, 10.90), (0.20, 14.20)], 8, "mat_ashlar", tint=(0.96, 0.94, 0.90))
    b.add_lathe((0.0, hz - 1.45), [(3.35, 10.85), (0.22, 14.40)], 8, "mat_roof_blue")
    b.add_window("+z", 7.36, 0.0, 4.60, 8.40, 1.10, shutters=False, arched_stone=True)

    # Main Nave Roof
    b.add_roof_gable_z(hx, hz, wall_top + 0.02, 18.80, oh_x=0.55, oh_z=0.45, gable_windows=False, finials=True)
    b.add_window("-z", -hz, 0.0, 14.35, 16.75, 0.92, shutters=False, arched_stone=True)
    b.add_window("+z", hz, 0.0, 14.35, 16.75, 0.92, shutters=False, arched_stone=True)

    # Twin Bell Belfries flanking -Z facade
    for sx in (-1.0, 1.0):
        bx, bz = sx * 4.25, -4.45
        bw = 1.28
        b.add_bounds_box(bx - bw - 0.12, bx + bw + 0.12, -0.65, 1.35, bz - bw - 0.12, bz + bw + 0.12, "mat_stone_plinth", tint=(0.94, 0.92, 0.89))
        b.add_bounds_box(bx - bw, bx + bw, 1.35, 16.40, bz - bw, bz + bw, "mat_ashlar", tint=(0.97, 0.95, 0.91))
        b.add_bounds_box(bx - bw + 0.08, bx + bw - 0.08, 16.40, 18.75, bz - bw + 0.08, bz + bw - 0.08, "mat_plaster", tint=(0.98, 0.96, 0.94))
        for cx in (-1.0, 1.0):
            for cz in (-1.0, 1.0):
                b.add_box((bx + cx * (bw - 0.12), 17.55, bz + cz * (bw - 0.12)), (0.34, 2.35, 0.34), "mat_ashlar")
        b.add_lathe((bx, bz), [(0.32, 16.85), (0.22, 17.25), (0.18, 17.65), (0.05, 17.80)], 8, "mat_brass")
        b.add_window("-z", bz - bw + 0.06, bx, 10.60, 14.20, 0.92, shutters=False, arched_stone=True)
        b.add_window("-z", bz - bw + 0.08, bx, 16.65, 18.30, 0.96, shutters=False)
        b.add_bounds_box(bx - bw - 0.14, bx + bw + 0.14, 18.68, 18.96, bz - bw - 0.14, bz + bw + 0.14, "mat_ashlar")
        b.add_frustum((bx, bz), 18.96, 20.60, (bw * 2.15, bw * 2.15), (bw * 1.20, bw * 1.20), "mat_roof_blue")
        b.add_frustum((bx, bz), 20.60, 23.10, (bw * 1.20, bw * 1.20), (0.16, 0.16), "mat_roof_blue")
        b.add_lathe((bx, bz), [(0.11, 23.08), (0.05, 23.45), (0.016, 23.80)], 8, "mat_brass")

    # Tall Central Crossing Spire topping at y=28.00
    sz_c = 0.85
    b.add_bounds_box(-1.65, 1.65, 17.40, 19.80, sz_c - 1.65, sz_c + 1.65, "mat_ashlar", tint=(0.97, 0.95, 0.91))
    b.add_bounds_box(-1.82, 1.82, 19.65, 19.95, sz_c - 1.82, sz_c + 1.82, "mat_ashlar")
    b.add_lathe((0.0, sz_c), [(1.55, 19.95), (1.42, 22.40)], 8, "mat_plaster", tint=(0.98, 0.96, 0.93))
    for ang_d in (0, 90, 180, 270):
        rad = math.radians(ang_d)
        ux, uz = math.cos(rad), math.sin(rad)
        b.add_window_pane(Vector((ux * 1.48, 21.15, sz_c + uz * 1.48)), Vector((-uz, 0.0, ux)), Vector((0.0, 1.0, 0.0)), Vector((ux, 0.0, uz)), 0.64, 1.45)
    b.add_lathe((0.0, sz_c), [(1.76, 22.35), (1.02, 24.40), (0.20, 26.85)], 8, "mat_roof_blue")
    b.add_lathe((0.0, sz_c), [(0.24, 26.80), (0.14, 27.15), (0.20, 27.32), (0.06, 27.65), (0.02, 28.00)], 8, "mat_brass")

    b.apply_overhang_ao([(13.00, 13.65, 0.80)])
    b.export(out_dir / "maro_v3_cathedral.glb")


def main() -> None:
    out_dir = DEFAULT_OUT_DIR
    if "--" in sys.argv:
        idx = sys.argv.index("--")
        if idx + 1 < len(sys.argv):
            out_dir = Path(sys.argv[idx + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    build_house_1f_a(out_dir)
    build_house_1f_b(out_dir)
    build_house_2f_a(out_dir)
    build_house_2f_b(out_dir)
    build_house_2f_c(out_dir)
    build_guild_hall(out_dir)
    build_cathedral(out_dir)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
