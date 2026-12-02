import json
import math
import os
import random
import struct
import sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector, Matrix

WORKTREE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = WORKTREE_ROOT / "game-client" / "assets" / "models" / "env" / "maro-bell-v3" / "kit"
if "--" in sys.argv and sys.argv.index("--") + 1 < len(sys.argv):
    OUT_DIR = sys.argv[sys.argv.index("--") + 1]
else:
    OUT_DIR = str(DEFAULT_OUT_DIR)
os.makedirs(OUT_DIR, exist_ok=True)
MAX_GLB_BYTES = 3 * 1024 * 1024

MAT_COLORS = {
    "mat_ashlar": (0.76, 0.71, 0.62, 1.0),
    "mat_stone_coping": (0.84, 0.79, 0.70, 1.0),
    "mat_stone_plinth": (0.58, 0.55, 0.50, 1.0),
    "mat_plaster": (0.94, 0.89, 0.79, 1.0),
    "mat_oak_timber": (0.36, 0.23, 0.14, 1.0),
    "mat_roof_terracotta": (0.74, 0.32, 0.22, 1.0),
    "mat_window_glow": (1.00, 0.80, 0.42, 1.0),
    "mat_wrought_iron": (0.14, 0.15, 0.17, 1.0),
    "mat_brass": (0.82, 0.65, 0.28, 1.0),
}

TILE_MAP = {
    "mat_plaster": (0, 0.5),
    "mat_stone_plinth": (1, 0.0),
    "mat_ashlar": (2, 0.0),
    "mat_stone_coping": (2, 0.0),
    "mat_oak_timber": (3, 0.0),
    "mat_roof_terracotta": (4, 1.0),
    "mat_wrought_iron": (6, 0.0),
    "mat_brass": (7, 0.0),
}


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {}
    for name in list(MAT_COLORS.keys()) + ["mat_house_trim_atlas"]:
        rgba = MAT_COLORS.get(name, (0.85, 0.80, 0.72, 1.0))
        m = bpy.data.materials.new(name=name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = 0.80
        mats[name] = m
    return mats


class MeshBuilder:
    def __init__(self, name, mats):
        self.name = name
        self.mats = mats
        self.mat_list = list(MAT_COLORS.keys())
        self.mat_idx = {k: i for i, k in enumerate(self.mat_list)}
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")
        self.uv_tile_layer = self.bm.loops.layers.uv.new("UVMap_Tile")
        self.col_layer = self.bm.loops.layers.color.new("Col")
        self.rng = random.Random(42)

    def _box_uv(self, p, n, rate=0.36):
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if ay >= ax and ay >= az:
            return (p.x * rate, p.z * rate)
        if ax >= az:
            return (p.z * rate, p.y * rate)
        return (p.x * rate, p.y * rate)

    def _finish_faces(self, faces, mat_name, uv_rate=0.36, tint=(1.0, 1.0, 1.0), ao_y_range=None, ao_lo=0.72):
        mid = self.mat_idx[mat_name]
        tile_id, tint_mask = TILE_MAP.get(mat_name, (0, 0.0))
        uv2 = (tile_id / 7.0, 1.0 - tint_mask)
        for f in faces:
            f.material_index = mid
            f.smooth = False
            n = f.normal
            for loop in f.loops:
                co = loop.vert.co
                loop[self.uv_layer].uv = self._box_uv(co, n, uv_rate)
                loop[self.uv_tile_layer].uv = uv2
                ao = 1.0
                if ao_y_range is not None:
                    y0, y1 = ao_y_range
                    t = max(0.0, min(1.0, (co.y - y0) / max(y1 - y0, 0.01)))
                    ao = ao_lo + (1.0 - ao_lo) * t
                loop[self.col_layer] = (
                    max(0.0, min(1.0, tint[0] * ao)),
                    max(0.0, min(1.0, tint[1] * ao)),
                    max(0.0, min(1.0, tint[2] * ao)),
                    1.0,
                )

    def add_box(self, center, size, mat_name, rot=None, bevel=0.0, uv_rate=0.36, tint=(1.0, 1.0, 1.0), ao_y_range=None, ao_lo=0.74):
        existing_faces = set(self.bm.faces)
        ret = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = ret["verts"]
        sx, sy, sz = size
        scale_m = Matrix.Diagonal((sx, sy, sz, 1.0))
        rot_m = rot.to_matrix().to_4x4() if rot is not None else Matrix.Identity(4)
        xf = Matrix.Translation(Vector(center)) @ rot_m @ scale_m
        bmesh.ops.transform(self.bm, matrix=xf, verts=verts)
        if bevel > 0.0:
            edges = list({e for v in verts for e in v.link_edges})
            bmesh.ops.bevel(self.bm, geom=edges, offset=bevel, offset_type="OFFSET", segments=1, profile=0.5, affect="EDGES")
        faces = [f for f in self.bm.faces if f not in existing_faces]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._finish_faces(faces, mat_name, uv_rate, tint, ao_y_range, ao_lo)

    def add_frustum(self, center_y0, bot_xz, top_xz, h, mat_name, uv_rate=0.36, tint=(1.0, 1.0, 1.0), ao_y_range=None, ao_lo=0.70):
        cx, cy, cz = center_y0
        bx, bz = bot_xz[0] * 0.5, bot_xz[1] * 0.5
        tx, tz = top_xz[0] * 0.5, top_xz[1] * 0.5
        pts = [
            (cx - bx, cy, cz - bz), (cx + bx, cy, cz - bz), (cx + bx, cy, cz + bz), (cx - bx, cy, cz + bz),
            (cx - tx, cy + h, cz - tz), (cx + tx, cy + h, cz - tz), (cx + tx, cy + h, cz + tz), (cx - tx, cy + h, cz + tz),
        ]
        vs = [self.bm.verts.new(p) for p in pts]
        quads = [
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
        ]
        faces = [self.bm.faces.new([vs[i] for i in q]) for q in quads]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._finish_faces(faces, mat_name, uv_rate, tint, ao_y_range, ao_lo)

    def add_quad_prism(self, p0, p1, p2, p3, depth_vec, mat_name, uv_rate=0.38, tint=(1.0, 1.0, 1.0), ao_y_range=None):
        dv = Vector(depth_vec)
        pts = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
        front = [self.bm.verts.new(p) for p in pts]
        back = [self.bm.verts.new(p + dv) for p in pts]
        faces = [
            self.bm.faces.new(front),
            self.bm.faces.new(list(reversed(back))),
        ]
        for i in range(4):
            j = (i + 1) % 4
            faces.append(self.bm.faces.new([front[i], back[i], back[j], front[j]]))
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        self._finish_faces(faces, mat_name, uv_rate, tint, ao_y_range)

    def add_recessed_arched_window(self, face_center, normal_z, win_w, win_h, recess_d, include_shutters=True):
        cx, cy, cz = face_center
        s = 1.0 if normal_z >= 0 else -1.0
        # Outer stone frame surround (proud of wall)
        frame_t = 0.20
        frame_d = 0.24
        self.add_box((cx, cy - win_h * 0.5 - 0.10, cz + s * 0.14), (win_w + 0.56, 0.24, 0.42), "mat_stone_coping", bevel=0.03, tint=(0.98, 0.96, 0.92))
        for side in (-1.0, 1.0):
            self.add_box((cx + side * (win_w * 0.5 + frame_t * 0.5), cy, cz + s * 0.06), (frame_t, win_h, frame_d), "mat_stone_coping", bevel=0.02, tint=(0.95, 0.92, 0.87))
        # Arched voussoir crown over window
        n_v = 5
        r_in = win_w * 0.5
        r_out = r_in + 0.28
        arch_cy = cy + win_h * 0.5 - r_in * 0.25
        for i in range(n_v):
            a0 = math.pi * i / n_v
            a1 = math.pi * (i + 1) / n_v
            p0 = (cx - math.cos(a0) * r_in, arch_cy + math.sin(a0) * r_in * 0.72, cz - s * 0.04)
            p1 = (cx - math.cos(a1) * r_in, arch_cy + math.sin(a1) * r_in * 0.72, cz - s * 0.04)
            p2 = (cx - math.cos(a1) * r_out, arch_cy + math.sin(a1) * r_out * 0.72, cz - s * 0.04)
            p3 = (cx - math.cos(a0) * r_out, arch_cy + math.sin(a0) * r_out * 0.72, cz - s * 0.04)
            t = 0.94 + (i % 2) * 0.06
            self.add_quad_prism(p0, p1, p2, p3, (0.0, 0.0, s * 0.26), "mat_stone_coping", tint=(t, t * 0.97, t * 0.92))
        # Deep dark recess box shadow cavity
        self.add_box((cx, cy + 0.08, cz - s * (recess_d * 0.35)), (win_w + 0.02, win_h + 0.20, recess_d), "mat_oak_timber", tint=(0.45, 0.40, 0.36))
        # Recessed warm glowing amber glass deep inside
        glass_z = cz - s * (recess_d * 0.10)
        self.add_box((cx, cy + 0.04, glass_z), (win_w - 0.14, win_h - 0.12, 0.08), "mat_window_glow", tint=(1.0, 0.94, 0.80))
        # Recessed leaded oak/iron mullions in front of glass
        mull_z = cz + s * 0.02
        self.add_box((cx, cy + 0.04, mull_z), (0.08, win_h - 0.08, 0.10), "mat_oak_timber", tint=(0.75, 0.70, 0.65))
        self.add_box((cx, cy + 0.08, mull_z), (win_w - 0.10, 0.08, 0.10), "mat_oak_timber", tint=(0.75, 0.70, 0.65))
        self.add_box((cx, cy - 0.32, mull_z), (win_w - 0.10, 0.06, 0.08), "mat_wrought_iron", tint=(0.8, 0.8, 0.8))
        # Optional hinged oak shutters flanking window
        if include_shutters:
            sh_w = win_w * 0.44
            for side in (-1.0, 1.0):
                sx = cx + side * (win_w * 0.5 + frame_t + sh_w * 0.45)
                self.add_box((sx, cy, cz + s * 0.08), (sh_w, win_h - 0.06, 0.09), "mat_oak_timber", bevel=0.015, tint=(0.95, 0.88, 0.82))
                for hy in (-0.36, 0.36):
                    self.add_box((sx - side * sh_w * 0.18, cy + hy, cz + s * 0.13), (sh_w * 0.55, 0.06, 0.03), "mat_wrought_iron")

    def finalize_and_export(self, filepath):
        glass_idx = self.mat_idx["mat_window_glow"]
        has_glass = any(f.material_index == glass_idx for f in self.bm.faces)
        for f in self.bm.faces:
            f.material_index = 1 if (has_glass and f.material_index == glass_idx) else 0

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

        export_mats = ["mat_house_trim_atlas", "mat_window_glow"] if has_glass else ["mat_house_trim_atlas"]
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.collection.objects.link(obj)
        for mname in export_mats:
            obj.data.materials.append(self.mats[mname])
        obj.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        bpy.ops.export_scene.gltf(
            filepath=filepath,
            export_format="GLB",
            use_selection=True,
            export_apply=True,
            export_draco_mesh_compression_enable=False,
            export_yup=True,
            export_normals=True,
            export_tangents=False,
            export_texcoords=True,
            export_vertex_color="ACTIVE",
            export_active_vertex_color_when_no_material=True,
            export_materials="EXPORT",
        )
        _verify_exported_glb(Path(filepath), export_mats)
        print(f"Exported {filepath} ({os.path.getsize(filepath)} bytes, verts={len(mesh.vertices)}, polys={len(mesh.polygons)}, surfaces={len(export_mats)})")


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
    for i in range(acc["count"]):
        u, v = struct.unpack_from("<ff", bin_blob, base_off + i * stride)
        tile_id = round(u * 7.0)
        assert abs(u - tile_id / 7.0) < 1e-4 and tile_id in range(8), f"{filepath.name} bad UV2.x={u}"
        exp_v = 0.5 if tile_id == 0 else (1.0 if tile_id in (4, 5) else 0.0)
        assert abs(v - exp_v) < 1e-4, f"{filepath.name} tile {tile_id} UV2.y={v} != {exp_v}"


def build_gate_tower(mats):
    # Fits baked tower: W=5.0m (X), H=12.0m (Y: 0..12 above road, skirt down to -5.5), D=6.0m (Z)
    W, D, H = 5.0, 6.0, 12.0
    b = MeshBuilder("MaroV3GateTower", mats)

    # 1. Battered dressed-stone foundation & plinth (y = -5.5 .. 2.3)
    b.add_frustum((0.0, -5.5, 0.0), (W + 1.15, D + 1.15), (W + 0.58, D + 0.58), 5.5, "mat_stone_plinth", uv_rate=0.34, tint=(0.88, 0.86, 0.84), ao_y_range=(-5.5, 0.0), ao_lo=0.58)
    b.add_frustum((0.0, 0.0, 0.0), (W + 0.58, D + 0.58), (W + 0.14, D + 0.14), 2.2, "mat_stone_plinth", uv_rate=0.36, tint=(0.94, 0.91, 0.86), ao_y_range=(0.0, 2.2), ao_lo=0.72)
    b.add_box((0.0, 2.30, 0.0), (W + 0.34, 0.28, D + 0.34), "mat_stone_coping", bevel=0.04, tint=(0.98, 0.95, 0.90))

    # 2. Main stone tower masonry shaft (y = 2.4 .. 9.0)
    b.add_box((0.0, 5.70, 0.0), (W, 6.60, D), "mat_ashlar", uv_rate=0.34, tint=(0.98, 0.94, 0.88), ao_y_range=(2.4, 9.0), ao_lo=0.82)

    # 3. Alternating beveled corner quoins up all 4 corners (breaks boxy flat wall!)
    n_courses = 10
    course_h = 6.4 / n_courses
    for k in range(n_courses):
        cy = 2.55 + (k + 0.5) * course_h
        long_x = 0.82 if (k % 2 == 0) else 0.52
        long_z = 0.52 if (k % 2 == 0) else 0.82
        warm = 0.90 + ((k * 37) % 11) * 0.014
        tint = (warm, warm * 0.96, warm * 0.90)
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                qx = sx * (W * 0.5 - long_x * 0.5 + 0.09)
                qz = sz * (D * 0.5 - long_z * 0.5 + 0.09)
                b.add_box((qx, cy, qz), (long_x, course_h - 0.04, long_z), "mat_stone_coping", bevel=0.03, tint=tint)

    # 4. Mid belt molding & stone corbelled machicolation ledge (y = 8.65 .. 9.18)
    b.add_box((0.0, 8.85, 0.0), (W + 0.42, 0.26, D + 0.42), "mat_stone_coping", bevel=0.03, tint=(0.98, 0.95, 0.89))
    b.add_box((0.0, 9.12, 0.0), (W + 0.62, 0.28, D + 0.62), "mat_stone_coping", bevel=0.04, tint=(1.0, 0.97, 0.91))
    for side_z in (-1.0, 1.0):
        for cx in (-1.9, -0.95, 0.0, 0.95, 1.9):
            b.add_box((cx, 8.56, side_z * (D * 0.5 + 0.14)), (0.30, 0.42, 0.34), "mat_stone_coping", bevel=0.02, tint=(0.90, 0.87, 0.82))
    for side_x in (-1.0, 1.0):
        for cz in (-2.2, -1.1, 0.0, 1.1, 2.2):
            b.add_box((side_x * (W * 0.5 + 0.14), 8.56, cz), (0.34, 0.42, 0.30), "mat_stone_coping", bevel=0.02, tint=(0.90, 0.87, 0.82))

    # 5. Upper half-timbered watch gallery (y = 9.25 .. 12.05) — matches Maro Bell townhouses!
    gw, gd, gh = W + 0.44, D + 0.44, 2.80
    b.add_box((0.0, 10.65, 0.0), (gw - 0.10, gh, gd - 0.10), "mat_plaster", uv_rate=0.45, tint=(1.0, 0.97, 0.91), ao_y_range=(9.25, 12.05), ao_lo=0.86)
    # Corner & intermediate timber posts + top/bottom plates
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            b.add_box((sx * (gw * 0.5 - 0.10), 10.65, sz * (gd * 0.5 - 0.10)), (0.26, gh + 0.06, 0.26), "mat_oak_timber", bevel=0.02)
    for sz in (-1.0, 1.0):
        b.add_box((0.0, 9.35, sz * (gd * 0.5 - 0.06)), (gw + 0.04, 0.22, 0.22), "mat_oak_timber", bevel=0.02)
        b.add_box((0.0, 11.95, sz * (gd * 0.5 - 0.06)), (gw + 0.12, 0.26, 0.26), "mat_oak_timber", bevel=0.02)
        for px in (-1.30, 1.30):
            b.add_box((px, 10.65, sz * (gd * 0.5 - 0.06)), (0.20, gh, 0.18), "mat_oak_timber", bevel=0.015)
    for sx in (-1.0, 1.0):
        b.add_box((sx * (gw * 0.5 - 0.06), 9.35, 0.0), (0.22, 0.22, gd + 0.04), "mat_oak_timber", bevel=0.02)
        b.add_box((sx * (gw * 0.5 - 0.06), 11.95, 0.0), (0.26, 0.26, gd + 0.12), "mat_oak_timber", bevel=0.02)
        for pz in (-1.50, 0.0, 1.50):
            b.add_box((sx * (gw * 0.5 - 0.06), 10.65, pz), (0.18, gh, 0.20), "mat_oak_timber", bevel=0.015)

    # 6. Deep recessed arched windows (mid shaft + upper gallery on both front +Z and rear -Z)
    for sz in (1.0, -1.0):
        b.add_recessed_arched_window((0.0, 5.75, sz * (D * 0.5)), sz, 1.18, 1.90, 0.42, include_shutters=True)
        b.add_recessed_arched_window((0.0, 10.55, sz * (gd * 0.5 - 0.04)), sz, 1.05, 1.38, 0.34, include_shutters=False)

    # 7. Steep flared fairytale bell-cast hipped terracotta turret roof (y = 12.0 .. 16.9)
    # 3 stacked frustum tiers for graceful concave bell-cast flare!
    b.add_frustum((0.0, 11.95, 0.0), (gw + 1.30, gd + 1.30), (gw + 0.10, gd + 0.10), 1.05, "mat_roof_terracotta", uv_rate=0.45, tint=(0.94, 0.90, 0.86), ao_y_range=(11.95, 13.0), ao_lo=0.78)
    b.add_frustum((0.0, 13.00, 0.0), (gw + 0.10, gd + 0.10), (2.20, 2.75), 2.10, "mat_roof_terracotta", uv_rate=0.45, tint=(1.0, 0.96, 0.92))
    b.add_frustum((0.0, 15.10, 0.0), (2.20, 2.75), (0.24, 0.72), 1.75, "mat_roof_terracotta", uv_rate=0.45, tint=(1.02, 0.98, 0.94))
    # Dark oak eave soffit & trim beams under overhang
    b.add_box((0.0, 11.94, 0.0), (gw + 1.10, 0.16, gd + 1.10), "mat_oak_timber", tint=(0.75, 0.70, 0.65))
    # Peaked dormer window on front & back roof slopes
    for sz in (1.0, -1.0):
        dz = sz * (gd * 0.5 - 0.35)
        b.add_box((0.0, 13.55, dz), (1.28, 1.25, 1.20), "mat_plaster", tint=(0.98, 0.94, 0.88))
        b.add_box((0.0, 13.52, dz + sz * 0.58), (0.72, 0.84, 0.12), "mat_window_glow", tint=(1.0, 0.92, 0.76))
        b.add_box((0.0, 13.52, dz + sz * 0.63), (0.07, 0.86, 0.06), "mat_oak_timber")
        b.add_box((0.0, 13.52, dz + sz * 0.63), (0.74, 0.07, 0.06), "mat_oak_timber")
        b.add_frustum((0.0, 14.15, dz), (1.62, 1.56), (0.14, 1.36), 0.88, "mat_roof_terracotta", uv_rate=0.48, tint=(0.96, 0.92, 0.88))
    # Brass ridge crest & finial spire
    b.add_box((0.0, 16.92, 0.0), (0.26, 0.24, 0.86), "mat_brass", bevel=0.04)
    b.add_box((0.0, 17.55, 0.0), (0.14, 1.25, 0.14), "mat_brass", bevel=0.02)
    b.add_box((0.0, 17.95, 0.0), (0.42, 0.42, 0.42), "mat_brass", bevel=0.12)

    b.finalize_and_export(os.path.join(OUT_DIR, "maro_v3_gate_tower.glb"))


def build_gate_arch_bridge(mats):
    # Fits baked lintel: opening_w=8.2m (X), lintel_h=6.0m (Y: 0..6.0), D=6.0m (Z)
    # Vaulted arch spandrels curve cleanly down from y=0.0 at crown (x=0) to y=-2.1 at outer piers (x=+-4.1)
    W, D, H = 8.2, 6.0, 6.0
    hw, hd = W * 0.5, D * 0.5
    arch_drop = 2.05
    b = MeshBuilder("MaroV3GateArchBridge", mats)

    # 1. Sculpted barrel-vault arch spandrels & stone soffit (16 segments)
    segs = 16
    for i in range(segs):
        t0 = math.pi * i / segs
        t1 = math.pi * (i + 1) / segs
        x0, x1 = -math.cos(t0) * hw, -math.cos(t1) * hw
        y0, y1 = -arch_drop + math.sin(t0) * arch_drop, -arch_drop + math.sin(t1) * arch_drop
        # Main spandrel masonry between arch curve and y=0.85
        b.add_quad_prism((x0, y0, -hd), (x1, y1, -hd), (x1, 0.90, -hd), (x0, 0.90, -hd), (0.0, 0.0, D), "mat_ashlar", uv_rate=0.34, tint=(0.96, 0.93, 0.88))
        # Protruding individual beveled stone voussoirs on front (+Z) and back (-Z) faces
        r_out = 0.62 if (i % 2 == 0) else 0.50
        if i in (segs // 2 - 1, segs // 2):
            r_out = 0.74
        xm = 0.5 * (x0 + x1)
        ym = 0.5 * (y0 + y1)
        nx = -math.cos(0.5 * (t0 + t1))
        ny = math.sin(0.5 * (t0 + t1))
        v_len = math.hypot(x1 - x0, y1 - y0)
        warm = 0.92 + ((i * 5) % 7) * 0.018
        vtint = (warm, warm * 0.96, warm * 0.90)
        for sz in (-1.0, 1.0):
            p0 = (x0, y0 - 0.04, sz * hd)
            p1 = (x1, y1 - 0.04, sz * hd)
            p2 = (x1 + (-math.cos(t1)) * r_out, y1 + math.sin(t1) * r_out, sz * hd)
            p3 = (x0 + (-math.cos(t0)) * r_out, y0 + math.sin(t0) * r_out, sz * hd)
            b.add_quad_prism(p0, p1, p2, p3, (0.0, 0.0, sz * 0.28), "mat_stone_coping", uv_rate=0.45, tint=vtint)
        # Sculpted inner stone vault rib rings
        if i % 2 == 0:
            for rz in (-hd + 0.55, 0.0, hd - 0.55):
                b.add_quad_prism((x0, y0 - 0.08, rz - 0.22), (x1, y1 - 0.08, rz - 0.22), (x1, y1 + 0.16, rz - 0.22), (x0, y0 + 0.16, rz - 0.22), (0.0, 0.0, 0.44), "mat_stone_coping", tint=(0.90, 0.87, 0.82))

    # 2. Bold carved central keystone + brass Maro Bell emblem on both sides
    b.add_frustum((0.0, -0.18, 0.0), (0.76, D + 0.74), (1.16, D + 0.82), 1.18, "mat_stone_coping", tint=(1.0, 0.97, 0.90))
    for sz in (-1.0, 1.0):
        # Brass heraldic shield & sculpted bell silhouette above keystone
        b.add_box((0.0, 1.48, sz * (hd + 0.20)), (1.10, 1.15, 0.18), "mat_stone_coping", bevel=0.06, tint=(0.98, 0.94, 0.86))
        b.add_frustum((0.0, 1.15, sz * (hd + 0.30)), (0.62, 0.22), (0.30, 0.18), 0.58, "mat_brass", tint=(1.0, 0.94, 0.78))
        b.add_box((0.0, 1.08, sz * (hd + 0.30)), (0.18, 0.18, 0.18), "mat_brass", bevel=0.04)

    # 3. Main lintel masonry body (y = 0.85 .. 5.85) + corbelled upper gallery
    b.add_box((0.0, 3.35, 0.0), (W + 0.10, 5.00, D), "mat_ashlar", uv_rate=0.34, tint=(0.97, 0.93, 0.87), ao_y_range=(0.85, 5.85), ao_lo=0.84)
    # Stone stringcourse & corbelled machicolation parapet cornice
    b.add_box((0.0, 2.25, 0.0), (W + 0.16, 0.26, D + 0.38), "mat_stone_coping", bevel=0.03, tint=(0.97, 0.94, 0.88))
    b.add_box((0.0, 5.74, 0.0), (W + 0.22, 0.34, D + 0.66), "mat_stone_coping", bevel=0.04, tint=(1.0, 0.97, 0.92))
    b.add_box((0.0, 5.34, 0.0), (W + 0.16, 0.24, D + 0.44), "mat_stone_coping", bevel=0.03, tint=(0.95, 0.92, 0.87))
    for sz in (-1.0, 1.0):
        for cx in (-3.3, -2.2, -1.1, 0.0, 1.1, 2.2, 3.3):
            b.add_box((cx, 5.04, sz * (hd + 0.18)), (0.30, 0.46, 0.36), "mat_stone_coping", bevel=0.02, tint=(0.90, 0.86, 0.80))

    # 4. Three deeply recessed arched gallery windows on front (+Z) and rear (-Z)
    for sz in (-1.0, 1.0):
        for wx in (-2.45, 0.0, 2.45):
            b.add_recessed_arched_window((wx, 3.68, sz * hd), sz, 1.00, 1.48, 0.36, include_shutters=False)

    # 5. Beveled crenellated merlons with sloped capstones along both parapet faces (y = 5.9 .. 7.05)
    for sz in (-1.0, 1.0):
        b.add_box((0.0, 6.08, sz * (hd - 0.12)), (W, 0.36, 0.54), "mat_ashlar", tint=(0.95, 0.92, 0.87))
        for mx in (-3.2, -1.6, 0.0, 1.6, 3.2):
            b.add_box((mx, 6.62, sz * (hd - 0.10)), (0.98, 0.78, 0.56), "mat_ashlar", bevel=0.02, tint=(0.96, 0.93, 0.88))
            b.add_frustum((mx, 6.98, sz * (hd - 0.10)), (1.14, 0.72), (0.86, 0.48), 0.20, "mat_stone_coping", tint=(1.0, 0.97, 0.92))

    # 6. Hero Forged Wrought-Iron Portcullis (raised cleanly in upper arch — unmistakable!)
    port_z = hd - 1.15
    port_bot = -0.82
    port_top = 0.28
    # Horizontal forged cross-beams with rivets
    for py in (port_bot + 0.14, port_bot + 0.62):
        # Compute half-width inside arch at py
        span_w = W - 1.25
        b.add_box((0.0, py, port_z), (span_w, 0.16, 0.16), "mat_wrought_iron", bevel=0.02, tint=(0.88, 0.90, 0.95))
    # 9 thick vertical wrought-iron bars with forged spear spikes
    for k in range(9):
        u = (k + 0.5) / 9.0 - 0.5
        px = u * (W - 1.75)
        bar_h = port_top - port_bot
        b.add_box((px, port_bot + bar_h * 0.5, port_z), (0.13, bar_h, 0.13), "mat_wrought_iron", bevel=0.015, tint=(0.85, 0.88, 0.94))
        b.add_frustum((px, port_bot - 0.26, port_z), (0.04, 0.04), (0.16, 0.16), 0.28, "mat_wrought_iron", tint=(0.92, 0.94, 1.0))
        b.add_box((px, port_bot + 0.14, port_z), (0.20, 0.20, 0.22), "mat_brass", bevel=0.02)

    # 7. Twin heavy arched oak-and-iron gate doors swung open flush against inner piers (clear of walkable lane!)
    for sx in (-1.0, 1.0):
        dx = sx * (hw - 0.16)
        b.add_box((dx, -2.55, 0.0), (0.22, 3.85, 2.75), "mat_oak_timber", bevel=0.02, tint=(0.86, 0.80, 0.74))
        for hy in (-3.65, -2.55, -1.45):
            b.add_box((dx - sx * 0.10, hy, 0.0), (0.06, 0.16, 2.65), "mat_wrought_iron")
        # Forged iron ring pull
        b.add_box((dx - sx * 0.14, -2.95, 0.65), (0.08, 0.34, 0.34), "mat_brass", bevel=0.03)

    b.finalize_and_export(os.path.join(OUT_DIR, "maro_v3_gate_arch_bridge.glb"))


def build_curtain_wall(mats):
    # Fits baked wall: W=10.0m (X), H=7.0m (Y: 0..7.0 above road, skirt down to -5.5), D=1.6m (Z)
    W, D, H = 10.0, 1.6, 7.0
    b = MeshBuilder("MaroV3CurtainWall", mats)

    # Battered foundation plinth
    b.add_frustum((0.0, -5.5, 0.0), (W + 0.20, D + 0.90), (W + 0.08, D + 0.44), 5.5, "mat_stone_plinth", uv_rate=0.34, tint=(0.88, 0.86, 0.83), ao_y_range=(-5.5, 0.0), ao_lo=0.58)
    b.add_frustum((0.0, 0.0, 0.0), (W + 0.08, D + 0.44), (W + 0.02, D + 0.08), 1.6, "mat_stone_plinth", uv_rate=0.36, tint=(0.94, 0.91, 0.86), ao_y_range=(0.0, 1.6), ao_lo=0.74)
    b.add_box((0.0, 1.68, 0.0), (W + 0.08, 0.22, D + 0.24), "mat_stone_coping", bevel=0.03, tint=(0.97, 0.94, 0.88))

    # Main wall masonry shaft (y = 1.75 .. 6.85)
    b.add_box((0.0, 4.30, 0.0), (W, 5.10, D), "mat_ashlar", uv_rate=0.34, tint=(0.97, 0.93, 0.87), ao_y_range=(1.75, 6.85), ao_lo=0.82)

    # Rhythmic stone buttress pilasters along both faces (breaks flat tiled facade!)
    for bx in (-3.4, 0.0, 3.4):
        b.add_frustum((bx, -4.5, 0.0), (1.15, D + 1.05), (0.92, D + 0.56), 9.6, "mat_stone_coping", uv_rate=0.36, tint=(0.93, 0.90, 0.84), ao_y_range=(-4.5, 5.1), ao_lo=0.72)
        b.add_frustum((bx, 5.10, 0.0), (0.98, D + 0.62), (0.84, D + 0.12), 0.48, "mat_stone_coping", tint=(0.99, 0.96, 0.90))

    # Recessed arrow slits between buttresses
    for ax in (-1.7, 1.7):
        for sz in (-1.0, 1.0):
            b.add_box((ax, 4.45, sz * (D * 0.5 - 0.04)), (0.28, 1.35, 0.24), "mat_oak_timber", tint=(0.30, 0.28, 0.26))
            b.add_box((ax, 4.45, sz * (D * 0.5 + 0.04)), (0.48, 0.20, 0.14), "mat_stone_coping", bevel=0.02)
            b.add_box((ax, 5.18, sz * (D * 0.5 + 0.04)), (0.50, 0.18, 0.14), "mat_stone_coping", bevel=0.02)
            b.add_box((ax, 3.72, sz * (D * 0.5 + 0.04)), (0.50, 0.18, 0.14), "mat_stone_coping", bevel=0.02)

    # Corbelled parapet cornice & beveled merlons
    b.add_box((0.0, 6.86, 0.0), (W + 0.06, 0.30, D + 0.44), "mat_stone_coping", bevel=0.03, tint=(0.99, 0.96, 0.90))
    for sz in (-1.0, 1.0):
        for cx in (-4.2, -3.0, -1.8, -0.6, 0.6, 1.8, 3.0, 4.2):
            b.add_box((cx, 6.50, sz * (D * 0.5 + 0.12)), (0.26, 0.42, 0.28), "mat_stone_coping", bevel=0.02, tint=(0.90, 0.87, 0.82))
    for mx in (-3.9, -1.95, 0.0, 1.95, 3.9):
        for sz in (-1.0, 1.0):
            b.add_box((mx, 7.42, sz * (D * 0.5 - 0.18)), (1.06, 0.82, 0.52), "mat_ashlar", bevel=0.02, tint=(0.96, 0.93, 0.88))
            b.add_frustum((mx, 7.82, sz * (D * 0.5 - 0.18)), (1.20, 0.68), (0.94, 0.46), 0.18, "mat_stone_coping", tint=(1.0, 0.97, 0.92))

    b.finalize_and_export(os.path.join(OUT_DIR, "maro_v3_curtain_wall.glb"))


def main():
    mats = reset_scene()
    build_gate_tower(mats)
    mats = reset_scene()
    build_gate_arch_bridge(mats)
    mats = reset_scene()
    build_curtain_wall(mats)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
