import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

WORKTREE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = WORKTREE_ROOT / "game-client" / "assets" / "models" / "env" / "maro-bell-v3" / "kit"

MATERIAL_SPECS = {
    "mat_stone_plinth": {"hex": "#C8B99F", "roughness": 0.84, "uv_m": 2.0},
    "mat_ashlar": {"hex": "#DED2BC", "roughness": 0.80, "uv_m": 2.0},
    "mat_plaster": {"hex": "#EFE6D6", "roughness": 0.86, "uv_m": 2.4},
    "mat_oak_timber": {"hex": "#4F3322", "roughness": 0.74, "uv_m": 1.8},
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

OCT_PHASE = math.pi / 8.0
APOTHEM = math.cos(OCT_PHASE)


def _srgb_hex_to_linear(hex_str: str) -> tuple[float, float, float]:
    h = hex_str.lstrip("#")
    vals = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals)


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _get_or_create_material(name: str) -> bpy.types.Material:
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    spec = MATERIAL_SPECS[name]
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


class WindmillBuilder:
    def __init__(self, name: str):
        self.name = name
        self.mat_names = list(MATERIAL_SPECS.keys())
        self.mat_idx = {m: i for i, m in enumerate(self.mat_names)}
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")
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
        smooth: bool = False,
        preserve_uv: bool = False,
    ) -> None:
        mid = self.mat_idx[mat_name]
        uv_m = MATERIAL_SPECS[mat_name]["uv_m"]
        for f in faces:
            f.material_index = mid
            f.smooth = smooth
            nrm = f.normal
            for loop in f.loops:
                co = loop.vert.co
                if not preserve_uv:
                    loop[self.uv_layer].uv = self._box_uv(co, nrm, uv_m)
                ao = 1.0
                if ao_y is not None:
                    y0, y1, lo, hi = ao_y
                    t = max(0.0, min(1.0, (co.y - y0) / max(y1 - y0, 1e-4)))
                    ao = lo + (hi - lo) * (t * t * (3.0 - 2.0 * t))
                loop[self.col_layer] = (
                    _clamp01(tint[0] * ao),
                    _clamp01(tint[1] * ao),
                    _clamp01(tint[2] * ao),
                    1.0,
                )

    def add_box(
        self,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        mat_name: str,
        rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        transform: Matrix | None = None,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
        bevel: float = 0.0,
    ) -> list[bmesh.types.BMFace]:
        sx, sy, sz = size
        if sx <= 1e-5 or sy <= 1e-5 or sz <= 1e-5:
            return []
        existing = set(self.bm.faces)
        ret = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = ret["verts"]
        bmesh.ops.scale(self.bm, vec=(sx, sy, sz), verts=verts)
        if bevel > 1e-4:
            edges = list({e for v in verts for e in v.link_edges})
            eff = min(bevel, 0.38 * min(sx, sy, sz))
            bmesh.ops.bevel(
                self.bm,
                geom=edges,
                offset=eff,
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            faces = [f for f in self.bm.faces if f not in existing]
            verts = list({v for f in faces for v in f.verts})
        else:
            faces = [f for f in self.bm.faces if f not in existing]
        if transform is not None:
            bmesh.ops.transform(self.bm, matrix=transform, verts=verts)
        else:
            if any(abs(a) > 1e-6 for a in rot_euler):
                bmesh.ops.transform(self.bm, matrix=Euler(rot_euler, "XYZ").to_matrix().to_4x4(), verts=verts)
            bmesh.ops.translate(self.bm, vec=Vector(center), verts=verts)
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y)
        return faces

    def add_strut(
        self,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        w: float,
        d: float,
        mat_name: str,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> list[bmesh.types.BMFace]:
        v0, v1 = Vector(p0), Vector(p1)
        delta = v1 - v0
        length = delta.length
        if length <= 1e-4:
            return []
        y_ax = delta.normalized()
        up_ref = Vector((0.0, 0.0, 1.0)) if abs(y_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        x_ax = up_ref.cross(y_ax).normalized()
        z_ax = x_ax.cross(y_ax).normalized()
        rot_m = Matrix((
            (x_ax.x, y_ax.x, z_ax.x, 0.0),
            (x_ax.y, y_ax.y, z_ax.y, 0.0),
            (x_ax.z, y_ax.z, z_ax.z, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))
        mid = 0.5 * (v0 + v1)
        xf = Matrix.Translation(mid) @ rot_m
        return self.add_box((0.0, 0.0, 0.0), (w, length, d), mat_name, transform=xf, tint=tint)

    def add_lathe_y(
        self,
        profile_ry: list[tuple[float, float]],
        segments: int,
        mat_name: str,
        phase: float = OCT_PHASE,
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        cap_bottom: bool = True,
        cap_top: bool = True,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        ao_y: tuple[float, float, float, float] | None = None,
        smooth: bool = False,
    ) -> list[bmesh.types.BMFace]:
        existing = set(self.bm.faces)
        cx, cy, cz = center
        rings = []
        for r, y in profile_ry:
            ring = []
            for s in range(segments):
                ang = phase + (2.0 * math.pi * s) / segments
                ring.append(self.bm.verts.new((cx + r * math.cos(ang), cy + y, cz + r * math.sin(ang))))
            rings.append(ring)
        for k in range(len(rings) - 1):
            r0, r1 = rings[k], rings[k + 1]
            for s in range(segments):
                sn = (s + 1) % segments
                self.bm.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
        if cap_bottom and profile_ry[0][0] > 1e-4:
            self.bm.faces.new(rings[0])
        if cap_top and profile_ry[-1][0] > 1e-4:
            self.bm.faces.new(list(reversed(rings[-1])))
        faces = [f for f in self.bm.faces if f not in existing]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._paint_faces(faces, mat_name, tint=tint, ao_y=ao_y, smooth=smooth)
        return faces

    def add_ring_band(
        self,
        y0: float,
        y1: float,
        r_inner: float,
        r_outer: float,
        mat_name: str,
        segments: int = 8,
        phase: float = OCT_PHASE,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> list[bmesh.types.BMFace]:
        profile = [
            (r_inner, y0),
            (r_outer, y0),
            (r_outer, y1),
            (r_inner, y1),
        ]
        return self.add_lathe_y(
            profile, segments=segments, mat_name=mat_name, phase=phase,
            cap_bottom=False, cap_top=False, tint=tint,
        )

    def add_arched_window(
        self,
        yaw: float,
        face_dist: float,
        y_bot: float,
        w: float,
        h: float,
    ) -> None:
        rot = Matrix.Rotation(yaw, 4, "Y")
        base_xf = rot @ Matrix.Translation((0.0, y_bot, face_dist))

        def place_box(lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, mat: str, tint=(1.0, 1.0, 1.0)):
            xf = base_xf @ Matrix.Translation((lx, ly, lz))
            self.add_box((0.0, 0.0, 0.0), (sx, sy, sz), mat, transform=xf, tint=tint)

        hw = w * 0.5
        place_box(0.0, h * 0.5, 0.04, w, h, 0.06, "mat_window_glow", tint=(1.0, 0.96, 0.86))
        place_box(0.0, -0.06, 0.14, w + 0.34, 0.14, 0.24, "mat_ashlar", tint=(0.94, 0.92, 0.88))
        place_box(-hw - 0.09, h * 0.5, 0.09, 0.16, h + 0.08, 0.16, "mat_ashlar", tint=(0.95, 0.93, 0.89))
        place_box(hw + 0.09, h * 0.5, 0.09, 0.16, h + 0.08, 0.16, "mat_ashlar", tint=(0.95, 0.93, 0.89))
        place_box(0.0, h + 0.09, 0.11, w + 0.36, 0.18, 0.18, "mat_ashlar", tint=(0.96, 0.94, 0.90))
        place_box(0.0, h + 0.22, 0.13, w * 0.56, 0.14, 0.18, "mat_ashlar", tint=(0.98, 0.95, 0.91))
        place_box(0.0, h * 0.5, 0.09, 0.045, h, 0.04, "mat_wrought_iron")
        place_box(0.0, h * 0.56, 0.09, w, 0.045, 0.04, "mat_wrought_iron")
        place_box(0.0, h * 0.28, 0.09, w, 0.035, 0.035, "mat_wrought_iron")

    def add_roof_dormer(self, side_sign: float) -> None:
        yaw = side_sign * math.pi * 0.5
        rot = Matrix.Rotation(yaw, 4, "Y")
        base_xf = rot @ Matrix.Translation((0.0, 16.55, 2.02))

        def place_box(lx: float, ly: float, lz: float, sx: float, sy: float, sz: float, mat: str, tint=(1.0, 1.0, 1.0), rx: float = 0.0, rz: float = 0.0):
            xf = base_xf @ Matrix.Translation((lx, ly, lz)) @ Euler((rx, 0.0, rz), "XYZ").to_matrix().to_4x4()
            self.add_box((0.0, 0.0, 0.0), (sx, sy, sz), mat, transform=xf, tint=tint)

        place_box(0.0, 0.45, -0.30, 1.16, 1.05, 1.15, "mat_plaster", tint=(0.98, 0.96, 0.92))
        place_box(-0.56, 0.45, 0.25, 0.12, 1.08, 0.12, "mat_oak_timber")
        place_box(0.56, 0.45, 0.25, 0.12, 1.08, 0.12, "mat_oak_timber")
        place_box(0.0, -0.05, 0.28, 1.30, 0.12, 0.18, "mat_oak_timber")
        place_box(0.0, 0.48, 0.28, 0.72, 0.82, 0.06, "mat_window_glow", tint=(1.0, 0.96, 0.86))
        place_box(0.0, 0.48, 0.32, 0.04, 0.82, 0.04, "mat_wrought_iron")
        place_box(0.0, 0.52, 0.32, 0.72, 0.04, 0.04, "mat_wrought_iron")
        for sx in (-1.0, 1.0):
            place_box(sx * 0.38, 1.24, -0.22, 0.94, 0.10, 1.48, "mat_roof_blue", tint=(0.94, 0.95, 0.98), rz=-sx * 0.76)
        place_box(0.0, 1.56, -0.22, 0.12, 0.14, 1.52, "mat_oak_timber")
        place_box(0.0, 1.78, 0.48, 0.05, 0.42, 0.05, "mat_wrought_iron")
        place_box(0.0, 1.98, 0.48, 0.10, 0.10, 0.10, "mat_brass")

    def add_windmill_sails(self, hub_y: float = 14.55, hub_z: float = 3.55, arm_radius: float = 8.20) -> None:
        self.add_box((0.0, hub_y, 2.48), (1.36, 1.22, 1.64), "mat_oak_timber", tint=(0.92, 0.90, 0.88))
        self.add_box((0.0, hub_y + 0.68, 2.46), (1.58, 0.24, 1.88), "mat_roof_blue", tint=(0.94, 0.95, 0.98))
        for sx in (-0.54, 0.54):
            self.add_strut((sx, hub_y - 1.15, 2.02), (sx, hub_y - 0.56, 3.12), 0.16, 0.16, "mat_oak_timber")

        hub_xf = Matrix.Translation((0.0, hub_y, hub_z)) @ Matrix.Rotation(math.radians(-7.0), 4, "X")

        self.add_box((0.0, 0.0, -0.18), (0.68, 0.68, 0.76), "mat_oak_timber", transform=hub_xf)
        self.add_box((0.0, 0.0, 0.02), (0.76, 0.76, 0.16), "mat_wrought_iron", transform=hub_xf)
        self.add_box((0.0, 0.0, 0.24), (0.50, 0.50, 0.24), "mat_brass", transform=hub_xf)

        sail_tint = (0.98, 0.95, 0.88)
        pitch_m = Matrix.Rotation(math.radians(12.0), 4, "Y")

        for k in range(4):
            ang = math.radians(45.0 + 90.0 * k)
            arm_xf = hub_xf @ Matrix.Rotation(ang, 4, "Z")

            spar_inner = arm_xf @ Matrix.Translation((0.0, 2.10, 0.0))
            self.add_box((0.0, 0.0, 0.0), (0.22, 4.20, 0.22), "mat_oak_timber", transform=spar_inner, tint=(0.94, 0.92, 0.90))
            spar_outer = arm_xf @ Matrix.Translation((0.0, 6.20, 0.0))
            self.add_box((0.0, 0.0, 0.0), (0.15, 4.00, 0.15), "mat_oak_timber", transform=spar_outer, tint=(0.94, 0.92, 0.90))
            collar_xf = arm_xf @ Matrix.Translation((0.0, 0.82, 0.0))
            self.add_box((0.0, 0.0, 0.0), (0.28, 0.22, 0.28), "mat_wrought_iron", transform=collar_xf)

            sail_xf = arm_xf @ pitch_m
            r_start = 1.65
            r_end = arm_radius - 0.18
            sail_len = r_end - r_start
            r_mid = 0.5 * (r_start + r_end)
            sail_w = 1.72
            trail_offset = 0.10 + sail_w * 0.5

            self.add_box(
                (0.0, 0.0, 0.0),
                (0.09, sail_len, 0.09),
                "mat_oak_timber",
                transform=sail_xf @ Matrix.Translation((0.10 + sail_w, r_mid, 0.0)),
            )
            self.add_box(
                (0.0, 0.0, 0.0),
                (0.075, sail_len, 0.075),
                "mat_oak_timber",
                transform=sail_xf @ Matrix.Translation((0.10 + sail_w * 0.52, r_mid, 0.0)),
            )
            n_rungs = 6
            for ri in range(n_rungs):
                ry = r_start + sail_len * ri / float(n_rungs - 1)
                self.add_box(
                    (0.0, 0.0, 0.0),
                    (sail_w + 0.12, 0.09, 0.085),
                    "mat_oak_timber",
                    transform=sail_xf @ Matrix.Translation((trail_offset, ry, 0.0)),
                )

            canvas_start = r_start + 0.22
            canvas_end = r_end - 0.22
            canvas_len = canvas_end - canvas_start
            canvas_mid = 0.5 * (canvas_start + canvas_end)
            self.add_box(
                (0.0, 0.0, 0.0),
                (sail_w - 0.14, canvas_len, 0.032),
                "mat_plaster",
                transform=sail_xf @ Matrix.Translation((trail_offset, canvas_mid, -0.026)),
                tint=sail_tint,
            )

    def apply_overhang_ao(self, bands: list[tuple[float, float, float]]) -> None:
        for f in self.bm.faces:
            if f.material_index == self.mat_idx["mat_window_glow"]:
                continue
            for loop in f.loops:
                vy = loop.vert.co.y
                mul = 1.0
                for y_lo, y_hi, dark in bands:
                    if y_lo <= vy <= y_hi:
                        t = (vy - y_lo) / max(y_hi - y_lo, 1e-4)
                        m = 1.0 - (1.0 - dark) * (t * t)
                        mul = min(mul, m)
                if mul < 0.999:
                    c = loop[self.col_layer]
                    loop[self.col_layer] = (
                        _clamp01(c[0] * mul),
                        _clamp01(c[1] * mul),
                        _clamp01(c[2] * mul),
                        c[3],
                    )

    def export(self, filepath: Path) -> None:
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

        for mname in self.mat_names:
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
        tris = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
        print(f"[EXPORT] {filepath.name}: tris={tris}, size={filepath.stat().st_size/1024:.1f} KiB")


def build_windmill_tower(out_dir: Path) -> None:
    _reset_scene()
    b = WindmillBuilder("MaroV3WindmillTower")

    b.add_lathe_y(
        [
            (3.55, -5.50),
            (3.26, -2.50),
            (2.90, 0.00),
            (2.78, 2.20),
            (2.66, 4.20),
        ],
        segments=8,
        mat_name="mat_stone_plinth",
        tint=(0.95, 0.93, 0.89),
        ao_y=(-5.50, 4.20, 0.78, 0.98),
    )

    for s in range(8):
        ang = OCT_PHASE + s * (math.pi / 4.0)
        cx_bot = 3.35 * math.cos(ang)
        cz_bot = 3.35 * math.sin(ang)
        cx_top = 2.66 * math.cos(ang)
        cz_top = 2.66 * math.sin(ang)
        yaw = math.atan2(math.cos(ang), math.sin(ang))
        rot_y = Matrix.Rotation(yaw, 4, "Y")
        pier_xf = Matrix.Translation((0.5 * (cx_bot + cx_top), -0.72, 0.5 * (cz_bot + cz_top))) @ rot_y @ Matrix.Rotation(math.radians(-4.2), 4, "X")
        b.add_box((0.0, 0.0, 0.0), (0.58, 9.40, 0.72), "mat_stone_plinth", transform=pier_xf, tint=(0.91, 0.89, 0.86))
        cap_xf = Matrix.Translation((2.76 * math.cos(ang), 4.06, 2.76 * math.sin(ang))) @ rot_y
        b.add_box((0.0, 0.0, 0.0), (0.64, 0.24, 0.64), "mat_ashlar", transform=cap_xf, tint=(0.97, 0.95, 0.91))

    b.add_ring_band(4.12, 4.38, 2.52, 2.86, "mat_ashlar", tint=(0.98, 0.96, 0.92))

    b.add_lathe_y(
        [
            (2.55, 4.20),
            (2.44, 7.60),
            (2.34, 10.90),
            (2.24, 13.80),
            (2.16, 15.80),
        ],
        segments=8,
        mat_name="mat_plaster",
        tint=(0.99, 0.97, 0.94),
        ao_y=(4.20, 15.80, 0.92, 1.00),
    )

    for s in range(8):
        ang = OCT_PHASE + s * (math.pi / 4.0)
        yaw = math.atan2(math.cos(ang), math.sin(ang))
        rot_y = Matrix.Rotation(yaw, 4, "Y")
        for qi in range(3):
            qy = 4.72 + qi * 0.92
            qr = 2.54 - (qy - 4.20) * 0.032
            qlen = 0.46 if qi % 2 == 0 else 0.32
            q_xf = Matrix.Translation((qr * math.cos(ang), qy, qr * math.sin(ang))) @ rot_y
            b.add_box((0.0, 0.0, 0.0), (qlen, 0.40, 0.30), "mat_ashlar", transform=q_xf, tint=(0.95, 0.93, 0.89))

    door_z = 2.66 * APOTHEM + 0.14
    b.add_box((0.0, 0.06, door_z + 0.34), (1.96, 0.28, 0.74), "mat_ashlar", tint=(0.93, 0.91, 0.87))
    b.add_box((0.0, 1.18, door_z), (1.16, 2.28, 0.16), "mat_oak_timber", tint=(0.88, 0.85, 0.82))
    b.add_box((-0.68, 1.24, door_z + 0.06), (0.24, 2.40, 0.28), "mat_ashlar", tint=(0.96, 0.94, 0.90))
    b.add_box((0.68, 1.24, door_z + 0.06), (0.24, 2.40, 0.28), "mat_ashlar", tint=(0.96, 0.94, 0.90))
    b.add_box((0.0, 2.44, door_z + 0.10), (1.76, 0.28, 0.34), "mat_ashlar", tint=(0.97, 0.95, 0.91))
    b.add_box((0.0, 2.68, door_z + 0.12), (1.10, 0.22, 0.34), "mat_ashlar", tint=(0.98, 0.96, 0.92))
    b.add_box((0.0, 2.94, door_z + 0.34), (0.06, 0.06, 0.44), "mat_wrought_iron")
    b.add_box((0.0, 2.74, door_z + 0.50), (0.18, 0.26, 0.18), "mat_window_glow", tint=(1.0, 0.95, 0.82))
    b.add_box((0.0, 2.90, door_z + 0.50), (0.22, 0.06, 0.22), "mat_brass")

    for ry, r_out in ((4.38, 2.66), (7.60, 2.53), (10.90, 2.42), (14.28, 2.31), (15.62, 2.26)):
        b.add_ring_band(ry - 0.10, ry + 0.10, r_out - 0.18, r_out, "mat_oak_timber", tint=(0.94, 0.92, 0.90))

    for s in range(8):
        ang = OCT_PHASE + s * (math.pi / 4.0)
        p0 = (2.56 * math.cos(ang), 4.38, 2.56 * math.sin(ang))
        p1 = (2.19 * math.cos(ang), 15.65, 2.19 * math.sin(ang))
        b.add_strut(p0, p1, 0.16, 0.16, "mat_oak_timber", tint=(0.93, 0.91, 0.89))

    b.add_ring_band(12.08, 12.42, 2.26, 2.64, "mat_ashlar", tint=(0.96, 0.94, 0.90))
    for s in range(8):
        ang = s * (math.pi / 4.0)
        yaw = math.atan2(math.cos(ang), math.sin(ang))
        c_xf = Matrix.Translation((2.46 * math.cos(ang), 11.96, 2.46 * math.sin(ang))) @ Matrix.Rotation(yaw, 4, "Y")
        b.add_box((0.0, 0.0, 0.0), (0.28, 0.36, 0.36), "mat_ashlar", transform=c_xf, tint=(0.94, 0.92, 0.88))

    b.add_ring_band(12.42, 12.66, 2.22, 3.08, "mat_oak_timber", tint=(0.94, 0.92, 0.89))
    b.add_ring_band(12.66, 12.82, 2.90, 3.12, "mat_ashlar", tint=(0.97, 0.95, 0.91))
    b.add_ring_band(13.52, 13.66, 2.94, 3.10, "mat_oak_timber", tint=(0.95, 0.93, 0.90))
    for s in range(8):
        ang = OCT_PHASE + s * (math.pi / 4.0)
        b.add_strut(
            (2.30 * math.cos(ang), 11.08, 2.30 * math.sin(ang)),
            (2.98 * math.cos(ang), 12.44, 2.98 * math.sin(ang)),
            0.15, 0.15, "mat_oak_timber",
        )
        b.add_box((3.00 * math.cos(ang), 13.14, 3.00 * math.sin(ang)), (0.14, 0.92, 0.14), "mat_oak_timber")
        ang_next = OCT_PHASE + ((s + 1) % 8) * (math.pi / 4.0)
        for frac in (0.34, 0.66):
            bx = 2.98 * (math.cos(ang) * (1.0 - frac) + math.cos(ang_next) * frac)
            bz = 2.98 * (math.sin(ang) * (1.0 - frac) + math.sin(ang_next) * frac)
            b.add_box((bx, 13.16, bz), (0.06, 0.74, 0.06), "mat_wrought_iron")
        ang_mid = 0.5 * (ang + ang_next)
        b.add_strut(
            (2.34 * math.cos(ang_mid), 11.70, 2.34 * math.sin(ang_mid)),
            (2.86 * math.cos(ang_mid), 12.44, 2.86 * math.sin(ang_mid)),
            0.06, 0.06, "mat_wrought_iron",
        )

    for yaw in (0.0, math.pi * 0.5, math.pi, -math.pi * 0.5):
        b.add_arched_window(yaw, 2.41 * APOTHEM, 8.20, w=0.86, h=1.52)
    for yaw in (math.pi * 0.5, math.pi, -math.pi * 0.5):
        b.add_arched_window(yaw, 2.31 * APOTHEM, 11.15, w=0.72, h=0.92)

    b.add_lathe_y(
        [
            (3.04, 15.56),
            (2.92, 15.86),
            (2.26, 17.10),
            (1.48, 18.75),
            (0.76, 20.15),
            (0.16, 21.05),
        ],
        segments=8,
        mat_name="mat_roof_blue",
        tint=(0.94, 0.96, 1.00),
        ao_y=(15.56, 21.05, 0.88, 1.00),
    )
    b.add_ring_band(15.46, 15.64, 2.15, 2.98, "mat_oak_timber", tint=(0.90, 0.88, 0.86))

    for s in range(8):
        ang = OCT_PHASE + s * (math.pi / 4.0)
        b.add_strut(
            (3.00 * math.cos(ang), 15.66, 3.00 * math.sin(ang)),
            (0.18 * math.cos(ang), 21.02, 0.18 * math.sin(ang)),
            0.10, 0.10, "mat_roof_blue", tint=(0.86, 0.90, 0.96),
        )

    b.add_roof_dormer(-1.0)
    b.add_roof_dormer(1.0)

    b.add_box((0.0, 21.40, 0.0), (0.07, 0.82, 0.07), "mat_wrought_iron")
    b.add_box((0.0, 21.14, 0.0), (0.24, 0.24, 0.24), "mat_brass")
    b.add_box((0.0, 21.56, 0.0), (0.96, 0.05, 0.05), "mat_wrought_iron")
    b.add_box((0.0, 21.56, 0.0), (0.05, 0.05, 0.72), "mat_wrought_iron")
    b.add_box((0.46, 21.56, 0.0), (0.24, 0.16, 0.04), "mat_brass")
    b.add_box((-0.44, 21.56, 0.0), (0.20, 0.22, 0.04), "mat_wrought_iron")
    b.add_box((0.0, 21.74, 0.0), (0.12, 0.12, 0.12), "mat_brass")

    b.add_windmill_sails(hub_y=14.55, hub_z=3.55, arm_radius=8.20)

    b.apply_overhang_ao([
        (3.80, 4.18, 0.84),
        (11.60, 12.42, 0.82),
        (15.05, 15.62, 0.82),
    ])
    b.export(out_dir / "maro_v3_windmill_tower.glb")


def main() -> None:
    out_dir = DEFAULT_OUT_DIR
    if "--" in sys.argv:
        idx = sys.argv.index("--")
        if idx + 1 < len(sys.argv):
            out_dir = Path(sys.argv[idx + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    build_windmill_tower(out_dir)


if __name__ == "__main__":
    main()
