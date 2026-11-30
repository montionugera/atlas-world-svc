#!/usr/bin/env python3
"""Town Pipeline v2 — Data-Driven 1-Block Proof Spike Builder (Blender 4.5.11 LTS).

Reads tools/town_pipeline_v2/maro_block1_spec.json and outputs clean, game-budgeted GLBs into
game-client/assets/models/env/maro-v2-spike/ (plain glTF 2.0, <= 2.5 MiB each, min_y clean):
  1. maro_v2_block1_skeleton.glb   (Promenade, Plaza, Seawall, Grand & East Stairs, Arched Retaining
                                    Walls w/ Banners, Framed Soil Garden Beds, Dock, Coastal Cliffs,
                                    Serene Green Alpine Backdrop & Hero 3-Arch Bridge Vista!)
  2. maro_v2_block1_river.glb      (Isolated RiverWater plane for real-time Planar Mirror Reflections)
  3. maro_v2_fountain_live.glb     (6.4m x 5.8m Sculpted Astrolabe Fountain + 4 animated parabolic
                                    WaterJet_0..3 tubes + visible shimmering WaterSurface_Main disc!)
  4. maro_v2_house_{1f_a,1f_b,2f_a,2f_b,2f_c}.glb  (True ref_10 MMO-scale sculpted buildings!)
  5. maro_v2_stall_{red,blue}.glb  (Full-scale sculpted red/blue market stalls!)
  6. maro_v2_planter_calm.glb      (Hydrangea planter mapped to mat_v2_foliage_potted <= 3mm sway!)
"""

import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

WT = Path(__file__).resolve().parents[2]
KIT_DIR = WT / "tools/blender/maro_clean_kit"
SPEC_PATH = WT / "tools/town_pipeline_v2/maro_block1_spec.json"
OUT_DIR = WT / "game-client/assets/models/env/maro-v2-spike"
CLEAN_DIR = WT / "game-client/assets/models/env/maro-clean"
V3_KIT = WT / "game-client/assets/models/env/maro-bell-v3/kit"
SK_V1 = Path("/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/sculpted-kit-v1")

sys.path.insert(0, str(KIT_DIR))
import _maro_kit_common as kit


def _box_g(bm, x0, x1, y0, y1, z0, z1, mat_idx=0, bevel=0.015, vcol=(1.0, 1.0, 1.0), rot_b=(0.0, 0.0, 0.0)):
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    size_b = (max(abs(x1 - x0), 1e-4), max(abs(z1 - z0), 1e-4), max(abs(y1 - y0), 1e-4))
    kit.add_bm_box_beveled(bm, kit.g2b(cx, cy, cz), size_b, bevel=bevel, mat_idx=mat_idx, rot_euler_b=rot_b, vcol_rgb=vcol)


def _export_single(obj, filename: str, jpeg_tex: bool = False) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / filename
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    kwargs = dict(
        filepath=str(out_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_draco_mesh_compression_enable=False,
    )
    if jpeg_tex:
        kwargs["export_image_format"] = "JPEG"
        kwargs["export_jpeg_quality"] = 92
    bpy.ops.export_scene.gltf(**kwargs)
    print(f"[V2 OK] {filename:34s} {out_path.stat().st_size/1024.0:6.1f} KiB  tris={len(obj.data.polygons):5d}", flush=True)
    return out_path


def _regrade_tex(src_png: Path, dst_jpg: Path, mode: str, tex_size: int = 1024) -> None:
    code = f"""
from PIL import Image, ImageEnhance
im = Image.open({str(src_png)!r}).convert('RGB')
if im.size != ({tex_size}, {tex_size}):
    im = im.resize(({tex_size}, {tex_size}), Image.Resampling.LANCZOS)
mode = {mode!r}
if mode == 'warm_terracotta_roof':
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if b > r + 14 and b > g + 4:
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                amt = min(1.0, (b - r) / 70.0)
                tr = min(255, int(lum * 1.40 + 22))
                tg = min(255, int(lum * 0.86 + 10))
                tb = min(255, int(lum * 0.64 + 6))
                px[x, y] = (int(r*(1-amt)+tr*amt), int(g*(1-amt)+tg*amt), int(b*(1-amt)+tb*amt))
elif mode == 'warm_maro_cottage':
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if b > r + 18:
                px[x, y] = (max(0, int(r * 0.88)), max(0, int(g * 0.91)), min(255, int(b * 0.98)))
            else:
                px[x, y] = (min(255, int(r * 1.02)), max(0, int(g * 0.97)), max(0, int(b * 0.88)))
elif mode == 'blue_stripe_stall':
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > 170 and (r - g) > 52 and (r - b) > 62 and (g - b) < 38 and (r / max(g, 1)) > 1.44:
                lum = 0.35 * r + 0.45 * g + 0.20 * b
                amt = min(1.0, (r - g - 48) / 40.0)
                br = max(0, int(lum * 0.36))
                bg = max(0, int(lum * 0.72))
                bb = min(255, int(lum * 1.45 + 32))
                px[x, y] = (int(r*(1-amt)+br*amt), int(g*(1-amt)+bg*amt), int(b*(1-amt)+bb*amt))
im = ImageEnhance.Contrast(im).enhance(1.02)
im.save({str(dst_jpg)!r}, format='JPEG', quality=92, optimize=True)
"""
    subprocess.run(["/opt/homebrew/bin/python3", "-c", code], check=True)


def build_sculpted_hero(src_path: Path, dst_name: str, slot_name: str, yaw_deg: float, size_whd: tuple[float, float, float], strip_skirt: bool = False, color_mode: str = "none"):
    target_w, target_h, target_d = size_whd
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src_path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if obj.parent:
        mw = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = mw
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.data.objects):
        if o != obj:
            bpy.data.objects.remove(o, do_unlink=True)

    if strip_skirt:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        sk_idx = {i for i, m in enumerate(obj.data.materials) if m and ("skirt" in m.name.lower() or "foundation" in m.name.lower())}
        del_f = [f for f in bm.faces if f.material_index in sk_idx]
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context="FACES")
            iso = [v for v in bm.verts if len(v.link_faces) == 0]
            if iso:
                bmesh.ops.delete(bm, geom=iso, context="VERTS")
        for f in bm.faces:
            f.material_index = 0
        bm.to_mesh(obj.data)
        bm.free()
        while len(obj.data.materials) > 1:
            obj.data.materials.pop(index=1)

    if abs(yaw_deg) > 1e-4:
        obj.data.transform(Matrix.Rotation(math.radians(yaw_deg), 4, "Z"))

    verts = [v.co for v in obj.data.vertices]
    mn_x, mx_x = min(v.x for v in verts), max(v.x for v in verts)
    mn_y, mx_y = min(v.y for v in verts), max(v.y for v in verts)
    mn_z, mx_z = min(v.z for v in verts), max(v.z for v in verts)
    cx, cy = 0.5 * (mn_x + mx_x), 0.5 * (mn_y + mx_y)
    sx = target_w / max(mx_x - mn_x, 1e-4)
    sy = target_d / max(mx_y - mn_y, 1e-4)
    sz = target_h / max(mx_z - mn_z, 1e-4)
    for v in obj.data.vertices:
        v.co.x = (v.co.x - cx) * sx
        v.co.y = (v.co.y - cy) * sy
        v.co.z = (v.co.z - mn_z) * sz
    obj.data.update()

    albedo_img = None
    mat = obj.data.materials[0] if obj.data.materials else None
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image is not None:
                albedo_img = n.image
                break
    with tempfile.TemporaryDirectory() as td:
        raw_png = Path(td) / "raw.png"
        albedo_img.filepath_raw = str(raw_png)
        albedo_img.file_format = "PNG"
        albedo_img.save()
        opt_jpg = Path(td) / f"{slot_name}.jpg"
        _regrade_tex(raw_png, opt_jpg, color_mode, 1024)
        new_mat = bpy.data.materials.new(name=slot_name)
        new_mat.use_nodes = True
        nt = new_mat.node_tree
        nt.nodes.clear()
        out_n = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.85
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        loaded = bpy.data.images.load(str(opt_jpg))
        loaded.pack()
        tex_n.image = loaded
        nt.links.new(tex_n.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
        obj.data.materials.clear()
        obj.data.materials.append(new_mat)
        for p in obj.data.polygons:
            p.material_index = 0
            p.use_smooth = True
        obj.name = Path(dst_name).stem
        _export_single(obj, dst_name, jpeg_tex=True)


def build_live_fountain(spec: dict):
    """Build 6.4m x 5.8m Sculpted Astrolabe Fountain + 4 REAL animated parabolic WaterJet tubes
    (mat_water_jet) + visible elevated WaterSurface_Main disc (mat_water_basin) + upper bowl water!"""
    fspec = spec["hero_fountain"]
    tw, th, td_sz = fspec["size"]
    src_path = SK_V1 / "maro_astrolabe_fountain/raw/model.glb"

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src_path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.data.objects):
        if o != obj:
            bpy.data.objects.remove(o, do_unlink=True)

    verts = [v.co for v in obj.data.vertices]
    mn_x, mx_x = min(v.x for v in verts), max(v.x for v in verts)
    mn_y, mx_y = min(v.y for v in verts), max(v.y for v in verts)
    mn_z, mx_z = min(v.z for v in verts), max(v.z for v in verts)
    cx, cy = 0.5 * (mn_x + mx_x), 0.5 * (mn_y + mx_y)
    sx, sy, sz = tw / (mx_x - mn_x), td_sz / (mx_y - mn_y), th / (mx_z - mn_z)
    for v in obj.data.vertices:
        v.co.x = (v.co.x - cx) * sx
        v.co.y = (v.co.y - cy) * sy
        v.co.z = (v.co.z - mn_z) * sz
    obj.data.update()

    albedo_img = None
    mat = obj.data.materials[0]
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image is not None:
            albedo_img = n.image
            break
    with tempfile.TemporaryDirectory() as td:
        raw_png = Path(td) / "f.png"
        albedo_img.filepath_raw = str(raw_png)
        albedo_img.file_format = "PNG"
        albedo_img.save()
        opt_jpg = Path(td) / "f.jpg"
        _regrade_tex(raw_png, opt_jpg, "none", 1024)
        base_mat = bpy.data.materials.new(name="mat_sculpted_v2_fountain")
        base_mat.use_nodes = True
        nt = base_mat.node_tree
        nt.nodes.clear()
        out_n = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.80
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        loaded = bpy.data.images.load(str(opt_jpg))
        loaded.pack()
        tex_n.image = loaded
        nt.links.new(tex_n.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

        basin_mat = bpy.data.materials.new(name="mat_water_basin")
        basin_mat.use_nodes = True
        jet_mat = bpy.data.materials.new(name="mat_water_jet")
        jet_mat.use_nodes = True

        obj.data.materials.clear()
        obj.data.materials.append(base_mat)   # 0
        obj.data.materials.append(basin_mat)  # 1
        obj.data.materials.append(jet_mat)    # 2

        bm = bmesh.new()
        bm.from_mesh(obj.data)
        uv_layer = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")

        # 1. Prominent visible animated WaterSurface_Main disc ABOVE solid sculpted basin floor (scaled to fountain height!)
        wz = 1.29
        wr = 2.12
        n_seg = 32
        c_v = bm.verts.new((0.0, 0.0, wz))
        ring = [bm.verts.new((wr * math.cos(2 * math.pi * k / n_seg), wr * math.sin(2 * math.pi * k / n_seg), wz)) for k in range(n_seg)]
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            f = bm.faces.new([c_v, ring[k], ring[kn]])
            f.material_index = 1
            f.smooth = True
            a0, a1 = 2 * math.pi * k / n_seg, 2 * math.pi * kn / n_seg
            for lp, uv in zip(f.loops, [(0.5, 0.5), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1))]):
                lp[uv_layer].uv = uv

        # 2. FOUR HERO ANIMATED PARABOLIC POURING WATER ARCS (UV.y = 1.0 spout -> 0.0 splash basin!)
        n_arc = 14
        n_tube = 8
        for dir_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
            ca, sa = math.cos(dir_ang), math.sin(dir_ang)
            tx, ty = -sa, ca
            tube_rings = []
            for i in range(n_arc + 1):
                s = i / float(n_arc)
                r_p = 0.63 + 0.72 * s
                z_p = 2.18 + 0.19 * math.sin(s * math.pi * 0.65) - 0.99 * (s ** 1.85)
                rad = 0.068 + 0.042 * s
                center = Vector((ca * r_p, sa * r_p, z_p))
                ds = 0.01
                r_n = 0.63 + 0.72 * (s + ds)
                z_n = 2.18 + 0.19 * math.sin((s + ds) * math.pi * 0.65) - 0.99 * ((s + ds) ** 1.85)
                tang = (Vector((ca * r_n, sa * r_n, z_n)) - center).normalized()
                side = Vector((tx, ty, 0.0))
                up_n = side.cross(tang).normalized()
                ring_v = []
                for j in range(n_tube):
                    phi = 2.0 * math.pi * j / n_tube
                    pt = center + (side * math.cos(phi) + up_n * math.sin(phi)) * rad
                    ring_v.append(bm.verts.new(pt))
                tube_rings.append((ring_v, 1.0 - s))  # UV.y = 1.0 at spout -> 0.0 at splash!
            for i in range(n_arc):
                r0, v0 = tube_rings[i]
                r1, v1 = tube_rings[i + 1]
                for j in range(n_tube):
                    jn = (j + 1) % n_tube
                    u0, u1 = j / float(n_tube), (j + 1) / float(n_tube)
                    f = bm.faces.new([r0[j], r0[jn], r1[jn], r1[j]])
                    f.material_index = 2
                    f.smooth = True
                    for lp, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                        lp[uv_layer].uv = uv

        bm.to_mesh(obj.data)
        bm.free()
        obj.name = "MaroV2FountainLive"
        _export_single(obj, "maro_v2_fountain_live.glb", jpeg_tex=True)


def build_calm_planter():
    """Copy hydrangea_planter_clean.glb and remap its foliage slot to mat_v2_foliage_potted (<= 3mm sway!)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(CLEAN_DIR / "hydrangea_planter_clean.glb"))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in meshes:
        for i, m in enumerate(o.data.materials):
            if m and m.name.startswith("mat_foliage_emerald"):
                m.name = "mat_v2_foliage_potted"
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "MaroV2PlanterCalm"
    _export_single(obj, "maro_v2_planter_calm.glb")


def build_skeleton_and_river(spec: dict):
    """Build ONE merged, low-draw-call architectural urban skeleton (maro_v2_block1_skeleton.glb)
    + isolated river surface (maro_v2_block1_river.glb) straight from maro_block1_spec.json!"""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    uv0 = bm.loops.layers.uv.new("UVMap")

    mat_names = [
        "mat_plaza_flagstone",  # 0
        "mat_ashlar",           # 1
        "mat_stone_plinth",     # 2
        "mat_stone_coping",     # 3
        "mat_oak_timber",       # 4
        "mat_wrought_iron",     # 5
        "mat_brass",            # 6
        "mat_maro_banner",      # 7 (preserve UV!)
        "mat_terrain_splat",    # 8 (soil/grass/cliff splat!)
        "mat_cliff_rock",       # 9 (RTX 3090 stratified coastal limestone!)
        "mat_lantern_glass",    # 10
        "mat_fabric_cream",     # 11
    ]
    M = {
        "paving": 0, "ashlar": 1, "plinth": 2, "coping": 3, "oak": 4,
        "iron": 5, "brass": 6, "banner": 7, "terrain": 8, "cliff": 9,
        "lantern": 10, "rope": 11,
    }

    # 1. CONTINUOUS FLUSH PAVED ZONES (zero lip gaps between pads!)
    # Lower Promenade deck: x in [-30, 28], z in [6.0, 24.0], top y = 2.40m
    _box_g(bm, -30.0, 28.0, 2.00, 2.40, 6.0, 24.0, mat_idx=M["paving"], bevel=0.01, vcol=(0.96, 0.93, 0.88))
    # Dressed Limestone Quay Seawall facing river (+Z = 24.0..24.8, y = -2.20..2.42m)
    _box_g(bm, -30.4, 28.4, -2.20, 0.65, 23.4, 24.75, mat_idx=M["plinth"], bevel=0.02, vcol=(0.72, 0.74, 0.76))
    _box_g(bm, -30.4, 28.4, 0.60, 2.30, 23.5, 24.55, mat_idx=M["ashlar"], bevel=0.02, vcol=(0.86, 0.82, 0.76))
    _box_g(bm, -30.5, 28.5, 2.28, 2.43, 23.4, 24.72, mat_idx=M["coping"], bevel=0.018, vcol=(0.94, 0.90, 0.84))
    # Seawall pilaster piers & warm timber marine fenders every 6m
    for px in range(-28, 28, 6):
        _box_g(bm, px - 0.42, px + 0.42, -2.20, 2.44, 24.30, 24.86, mat_idx=M["ashlar"], bevel=0.018, vcol=(0.84, 0.80, 0.74))
        _box_g(bm, px - 0.14, px + 0.14, -1.60, 2.25, 24.78, 25.02, mat_idx=M["oak"], bevel=0.012, vcol=(0.78, 0.72, 0.64))

    # Broken-rhythm Quay Timber Balustrade (leaves OPEN 4.4m gap at x in [-4.2, +0.2] for the Dock Stair!)
    rail_spans = [(-29.2, -4.2), (0.2, 27.6)]
    for rx0, rx1 in rail_spans:
        n_bay = max(1, int(round((rx1 - rx0) / 3.2)))
        bw = (rx1 - rx0) / n_bay
        for bi in range(n_bay + 1):
            px = rx0 + bi * bw
            _box_g(bm, px - 0.16, px + 0.16, 2.40, 2.62, 23.92, 24.28, mat_idx=M["ashlar"], bevel=0.014, vcol=(0.86, 0.82, 0.76))
            _box_g(bm, px - 0.11, px + 0.11, 2.60, 3.36, 23.98, 24.22, mat_idx=M["oak"], bevel=0.012, vcol=(0.90, 0.84, 0.76))
            kit.add_bm_lathe(bm, [(0.06, 3.36), (0.04, 3.43), (0.01, 3.47)], segments=8, center_b=kit.g2b(px, 0.0, 24.10), mat_idx=M["brass"])
        _box_g(bm, rx0, rx1, 3.24, 3.34, 24.02, 24.18, mat_idx=M["oak"], bevel=0.010)
        _box_g(bm, rx0, rx1, 2.64, 2.72, 24.04, 24.16, mat_idx=M["oak"], bevel=0.008)

    # 2. UPPER CENTRAL MARKET PLAZA DECK (x in [-24, 26.5], z in [-20, 6.0], flush top y = 4.80m!)
    _box_g(bm, -24.0, 26.5, 2.35, 4.80, -20.0, 6.0, mat_idx=M["paving"], bevel=0.01, vcol=(0.97, 0.94, 0.89))
    # Subtle warm inlaid plaza compass ring flush around fountain (0, 4.80, -5.2) — ONLY +0.014m (zero snag!)
    kit.add_bm_ring_beveled(bm, 6.45, 5.90, 0.014, bevel=0.004, segments=36, center_b=kit.g2b(0.0, 4.807, -5.2), mat_idx=M["coping"], vcol_rgb=(0.92, 0.88, 0.81))
    kit.add_bm_ring_beveled(bm, 6.52, 6.42, 0.018, bevel=0.003, segments=36, center_b=kit.g2b(0.0, 4.809, -5.2), mat_idx=M["brass"])

    # 3. CARVED ARCHED LIMESTONE RETAINING WALLS (z = 6.0, y = 2.40..4.84m) + DRAPED ROYAL BLUE BELL BANNERS!
    for wx0, wx1 in ((-24.2, -3.9), (3.9, 21.1)):
        _box_g(bm, wx0, wx1, 2.38, 3.00, 5.45, 6.26, mat_idx=M["plinth"], bevel=0.018, vcol=(0.76, 0.74, 0.70))
        _box_g(bm, wx0, wx1, 2.96, 4.74, 5.45, 6.18, mat_idx=M["ashlar"], bevel=0.018, vcol=(0.86, 0.82, 0.76))
        _box_g(bm, wx0 - 0.1, wx1 + 0.1, 4.72, 4.90, 5.36, 6.38, mat_idx=M["coping"], bevel=0.018, vcol=(0.94, 0.90, 0.84))
        n_arch = max(2, int((wx1 - wx0) / 4.2))
        aw = (wx1 - wx0) / n_arch
        for ai in range(n_arch + 1):
            px = wx0 + ai * aw
            _box_g(bm, px - 0.36, px + 0.36, 2.38, 4.84, 5.95, 6.44, mat_idx=M["ashlar"], bevel=0.018, vcol=(0.82, 0.79, 0.74))
            if ai < n_arch:
                ax_mid = px + 0.5 * aw
                _box_g(bm, ax_mid - 1.15, ax_mid + 1.15, 4.18, 4.46, 6.12, 6.34, mat_idx=M["coping"], bevel=0.014, vcol=(0.92, 0.88, 0.82))
                _box_g(bm, ax_mid - 0.22, ax_mid + 0.22, 4.12, 4.56, 6.18, 6.42, mat_idx=M["coping"], bevel=0.012, vcol=(0.96, 0.92, 0.86))
    # Grand Upper Sanctuary Terrace Podium & Retaining Wall behind North Plaza (grounds GreatBellSanctuary_N at z=-46, y=10.62m!)
    _box_g(bm, -34.0, 34.0, 2.0, 10.50, -58.0, -33.5, mat_idx=M["ashlar"], bevel=0.02, vcol=(0.85, 0.81, 0.75))
    _box_g(bm, -34.2, 34.2, 10.48, 10.62, -58.2, -33.3, mat_idx=M["paving"], bevel=0.015, vcol=(0.96, 0.93, 0.88))
    _box_g(bm, -34.5, 34.5, 10.46, 10.68, -33.6, -33.05, mat_idx=M["coping"], bevel=0.018, vcol=(0.94, 0.90, 0.84))
    _box_g(bm, -34.2, 34.2, 4.65, 5.45, -33.8, -32.9, mat_idx=M["plinth"], bevel=0.02, vcol=(0.76, 0.74, 0.70))
    for spx in range(-30, 34, 6):
        if -4.5 < spx < 4.5:
            continue  # Open center for the Grand Sanctuary Staircase landing!
        _box_g(bm, spx - 0.55, spx + 0.55, 2.0, 10.70, -33.8, -32.75, mat_idx=M["ashlar"], bevel=0.02, vcol=(0.82, 0.78, 0.72))
        if spx < 30 and not (-5.0 <= spx + 3.0 <= 5.0):
            ax_m = spx + 3.0
            _box_g(bm, ax_m - 1.85, ax_m + 1.85, 9.25, 9.65, -33.6, -33.15, mat_idx=M["coping"], bevel=0.015, vcol=(0.91, 0.87, 0.81))
            _box_g(bm, ax_m - 0.34, ax_m + 0.34, 9.15, 9.80, -33.6, -33.05, mat_idx=M["coping"], bevel=0.014, vcol=(0.95, 0.91, 0.85))
    # Rear North Plaza stone parapet wall — SPLIT cleanly around the Grand Sanctuary Staircase opening (x in [-4.0, +4.0])!
    for px0, px1 in ((-24.2, -4.1), (4.1, 26.6)):
        _box_g(bm, px0, px1, 4.78, 5.62, -20.55, -19.95, mat_idx=M["ashlar"], bevel=0.016, vcol=(0.86, 0.82, 0.76))
        _box_g(bm, px0 - 0.1, px1 + 0.1, 5.60, 5.76, -20.65, -19.85, mat_idx=M["coping"], bevel=0.016, vcol=(0.94, 0.90, 0.84))
    # Framed lush stepped stone planter walls flanking the Grand Sanctuary Staircase (z = -20..-33, x = +-4.5..+-11.5)
    for sx in (-1.0, 1.0):
        tx0, tx1 = (sx * 4.5, sx * 10.8) if sx > 0 else (sx * 10.8, sx * 4.5)
        _box_g(bm, tx0, tx1, 4.75, 7.60, -27.2, -20.4, mat_idx=M["ashlar"], bevel=0.016, vcol=(0.85, 0.81, 0.75))
        _box_g(bm, tx0, tx1, 7.55, 7.72, -27.3, -20.3, mat_idx=M["coping"], bevel=0.014, vcol=(0.93, 0.89, 0.83))
        tmp_st = bmesh.new()
        kit.ensure_vcol_layer(tmp_st, name="Col", default=(0.0, 1.0, 0.0, 0.0))
        _box_g(tmp_st, tx0 + 0.35, tx1 - 0.35, 7.50, 7.68, -26.8, -20.8, mat_idx=0, bevel=0.01, vcol=(0.0, 1.0, 0.0))
        kit.merge_tmp_bm(bm, tmp_st, mat_idx=M["terrain"])
    # Draped royal-blue Maro Bell banners flanking Grand Staircase (x=+-4.8, z=6.45) & Upper Sanctuary Wall (x=+-8.8, z=-32.7)
    for bx, btop_y, bz_base, bw_half, bh in (
        (-4.8, 4.58, 6.46, 0.52, 1.95),
        ( 4.8, 4.58, 6.46, 0.52, 1.95),
        (-8.8, 9.60, -32.72, 0.95, 3.60),
        ( 8.8, 9.60, -32.72, 0.95, 3.60),
    ):
        _box_g(bm, bx - bw_half - 0.12, bx + bw_half + 0.12, btop_y - 0.04, btop_y + 0.08, bz_base - 0.08, bz_base + 0.08, mat_idx=M["brass"])
        tmp_b = bmesh.new()
        uv_b = tmp_b.loops.layers.uv.new("UVMap")
        col_b = kit.ensure_vcol_layer(tmp_b, name="Col", default=(0.98, 0.96, 0.92, 1.0))
        rows = []
        for iy in range(6):
            vf = iy / 5.0
            by = btop_y - vf * bh
            bz = bz_base + 0.06 * math.sin(vf * math.pi * 1.4)
            rows.append((tmp_b.verts.new(kit.g2b(bx - bw_half, by, bz)), tmp_b.verts.new(kit.g2b(bx + bw_half, by, bz)), 1.0 - vf))
        for iy in range(5):
            a0, b0, vv0 = rows[iy]
            a1, b1, vv1 = rows[iy + 1]
            fb = tmp_b.faces.new([a1, b1, b0, a0])
            fb.smooth = True
            for lp, uv in zip(fb.loops, [(0.0, vv1), (1.0, vv1), (1.0, vv0), (0.0, vv0)]):
                lp[uv_b].uv = uv
                lp[col_b] = (0.98, 0.96, 0.92, 1.0)
        kit.merge_tmp_bm(bm, tmp_b, mat_idx=M["banner"], preserve_uv=True)

    # 4. ALL 3 SMOOTH STAIRCASES (exact spec risers <= 0.16m + carved cheek walls + brass finials!)
    for st in spec["stairs"]:
        cx, w, n = st["cx"], st["width"], st["steps"]
        hw = w * 0.5
        yb, yt = st["y_bot"], st["y_top"]
        zb, zt = st["z_bot"], st["z_top"]
        for s in range(n):
            f0 = s / float(n)
            f1 = (s + 1) / float(n)
            sy_top = yb + (yt - yb) * f1
            sz0 = zb + (zt - zb) * f0
            sz1 = zb + (zt - zb) * f1
            mat_s = M["oak"] if "dock" in st["id"] else M["paving"]
            _box_g(bm, cx - hw, cx + hw, min(yb, sy_top) - 0.25, sy_top, min(sz0, sz1) - 0.02, max(sz0, sz1) + 0.02, mat_idx=mat_s, bevel=0.010)
        if "dock" not in st["id"]:
            # Stepped stone cheek balustrades following the staircase slope cleanly (NO towering flat wall slab!)
            n_cheek = max(3, n // 4)
            for sx in (-1.0, 1.0):
                cwx = cx + sx * (hw + 0.36)
                for ci in range(n_cheek):
                    t0, t1 = ci / float(n_cheek), (ci + 1) / float(n_cheek)
                    cz0, cz1 = zb + (zt - zb) * t0, zb + (zt - zb) * t1
                    cy_top = yb + (yt - yb) * t1 + 0.52
                    _box_g(bm, cwx - 0.34, cwx + 0.34, yb - 0.1, cy_top, min(cz0, cz1), max(cz0, cz1), mat_idx=M["ashlar"], bevel=0.015, vcol=(0.86, 0.82, 0.76))
                    _box_g(bm, cwx - 0.40, cwx + 0.40, cy_top - 0.04, cy_top + 0.12, min(cz0, cz1) - 0.04, max(cz0, cz1) + 0.04, mat_idx=M["coping"], bevel=0.014, vcol=(0.94, 0.90, 0.84))
                # Brass finials at stair foot & top newel posts
                for pz, py_fin in ((zb, yb + 0.78), (zt, yt + 0.64)):
                    _box_g(bm, cwx - 0.42, cwx + 0.42, yb - 0.1, py_fin, pz - 0.42, pz + 0.42, mat_idx=M["ashlar"], bevel=0.015, vcol=(0.84, 0.80, 0.74))
                    kit.add_bm_lathe(bm, [(0.14, py_fin), (0.09, py_fin + 0.22), (0.02, py_fin + 0.38)], segments=8, center_b=kit.g2b(cwx, 0.0, pz), mat_idx=M["brass"])

    # 5. STEPPED TIMBER HARBOR DOCK (z in [27.4, 33.4], x in [-5.0, +1.0], deck y = 1.15m!) + Cargo Crates & Mooring Bollards!
    _box_g(bm, -5.0, 1.0, 0.96, 1.15, 27.4, 33.4, mat_idx=M["oak"], bevel=0.014, vcol=(0.92, 0.86, 0.78))
    for px in (-4.75, -2.0, 0.75):
        for pz in (27.7, 30.5, 33.1):
            kit.add_bm_lathe(bm, [(0.20, -2.20), (0.17, 1.95), (0.14, 2.02)], segments=8, center_b=kit.g2b(px, 0.0, pz), mat_idx=M["oak"], smooth=True)
            kit.add_bm_lathe(bm, [(0.14, 2.02), (0.06, 2.09), (0.01, 2.13)], segments=8, center_b=kit.g2b(px, 0.0, pz), mat_idx=M["brass"], smooth=True)
    # Cozy quayside cargo crates & barrels tucked on West edge of dock (clear of WP05 at x=-2.0!)
    _box_g(bm, -4.6, -3.7, 1.15, 1.88, 28.4, 29.3, mat_idx=M["oak"], bevel=0.02, vcol=(0.88, 0.80, 0.68))
    _box_g(bm, -4.5, -3.85, 1.88, 2.42, 28.5, 29.15, mat_idx=M["oak"], bevel=0.02, vcol=(0.94, 0.86, 0.74))
    kit.add_bm_lathe(bm, [(0.24, 1.15), (0.29, 1.48), (0.24, 1.82)], segments=10, center_b=kit.g2b(-4.1, 0.0, 30.0), mat_idx=M["oak"], smooth=True)
    kit.add_bm_lathe(bm, [(0.22, 1.15), (0.27, 1.44), (0.22, 1.74)], segments=10, center_b=kit.g2b(0.25, 0.0, 31.8), mat_idx=M["oak"], smooth=True)

    # 6. FRAMED RAISED STONE SOIL GARDEN BEDS (Zone B — 100% physically separated from flagstone paving!)
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    for bed in spec["garden_beds"]:
        if "flank" in bed["id"]:
            continue
        x0, x1, z0, z1, by = bed["x0"], bed["x1"], bed["z0"], bed["z1"], bed["y"]
        curb_h = 0.38
        # Carved ashlar stone border curb around all 4 sides
        _box_g(bm, x0, x1, by, by + curb_h, z0, z0 + 0.34, mat_idx=M["coping"], bevel=0.016)
        _box_g(bm, x0, x1, by, by + curb_h, z1 - 0.34, z1, mat_idx=M["coping"], bevel=0.016)
        _box_g(bm, x0, x0 + 0.34, by, by + curb_h, z0, z1, mat_idx=M["coping"], bevel=0.016)
        _box_g(bm, x1 - 0.34, x1, by, by + curb_h, z0, z1, mat_idx=M["coping"], bevel=0.016)
        # Lush soil/grass bed fill inside curb (splat Channel G = lush meadow grass!)
        tmp_g = bmesh.new()
        kit.ensure_vcol_layer(tmp_g, name="Col", default=(0.0, 1.0, 0.0, 0.0))
        _box_g(tmp_g, x0 + 0.30, x1 - 0.30, by + 0.05, by + curb_h - 0.04, z0 + 0.30, z1 - 0.30, mat_idx=0, bevel=0.02, vcol=(0.0, 1.0, 0.0))
        kit.merge_tmp_bm(bm, tmp_g, mat_idx=M["terrain"])

    # 7. SURROUNDING RIVERBED, EMERALD HILLSIDE FLANKS, SCULPTED STRATIFIED LIMESTONE CLIFFS & SERENE ALPINE BACKDROP!
    # Riverbed below y=0.00m so depth_tex works accurately
    tmp_rb = bmesh.new()
    kit.ensure_vcol_layer(tmp_rb, name="Col", default=(0.0, 0.0, 0.0, 1.0))
    _box_g(tmp_rb, -120.0, 140.0, -2.60, -2.20, 22.0, 110.0, mat_idx=0, bevel=0.0, vcol=(0.0, 0.0, 0.0))
    kit.merge_tmp_bm(bm, tmp_rb, mat_idx=M["terrain"])

    # Lush emerald terraced garden flanks East & West + Rolling North Alpine Valley behind the Plaza!
    # NOTE: Merge directly into bm (WITHOUT kit.merge_tmp_bm's recalc_face_normals, which flips open terrain sheets upside down!)
    nx_t, nz_t = 52, 42
    t_bm = bmesh.new()
    col_t = kit.ensure_vcol_layer(t_bm, name="Col", default=(0.0, 1.0, 0.0, 0.0))
    grid = [[None] * (nz_t + 1) for _ in range(nx_t + 1)]
    for ix in range(nx_t + 1):
        gx = -165.0 + 340.0 * (ix / float(nx_t))
        for iz in range(nz_t + 1):
            gz = -210.0 + 315.0 * (iz / float(nz_t))
            # Keep interior paved town footprint sunk cleanly below stone decks (zero poke-through!)
            if -23.5 <= gx <= 23.5 and -19.5 <= gz <= 23.5:
                gy = 1.55 if gz > 5.8 else 4.05
                sp = (0.0, 1.0, 0.0, 0.0)
            elif -33.0 <= gx <= 33.0 and -56.0 <= gz <= -33.5:
                gy = 9.60
                sp = (0.0, 1.0, 0.0, 0.0)
            elif gz > 23.2 and gz < 64.0 and gx > -55.0 and gx < 95.0:
                # River channel & harbor basin
                gy = -2.35
                sp = (0.0, 0.0, 0.0, 1.0)
            elif gz >= 64.0:
                # Far South-East river bank gentle sunlit meadow
                dz_s = gz - 64.0
                gy = -1.2 + 0.24 * dz_s + 2.8 * math.sin(gx * 0.035) * min(1.0, dz_s / 18.0)
                sp = (0.0, 0.92, 0.08, 0.0) if gy > 0.5 else (0.0, 0.25, 0.0, 0.75)
            else:
                # Gentle rolling Mediterranean/Alpine pastoral foothills (preserves wide open cerulean sky behind rooftops!)
                dx_out = max(0.0, abs(gx) - 24.0)
                dz_back = max(0.0, -19.5 - gz)
                dist_hill = math.hypot(dx_out, dz_back)
                # Soft pastoral hills near town; higher serene alpine mountain silhouettes ONLY far north (gz < -85)
                far_mtn = max(0.0, (-82.0 - gz) / 115.0)
                gy = 4.65 + 0.068 * min(dist_hill, 85.0) + 0.045 * max(0.0, dist_hill - 85.0)
                gy += 24.0 * (far_mtn ** 1.35) * (0.65 + 0.35 * math.sin(gx * 0.030 + 0.8))
                # Soft emerald valley meadow connecting North Plaza (-20) smoothly up to Sanctuary Podium (-34, y=10.5)
                if abs(gx) <= 34.0 and -35.0 <= gz <= -19.5:
                    t_ramp = (-19.5 - gz) / 15.5
                    gy = 4.72 + t_ramp * 3.9
                # Natural gentle rolling undulations (zero towering ski-slope walls!)
                gy += 2.6 * math.sin(gx * 0.042 + 0.7) * math.cos(gz * 0.036) * min(1.0, dist_hill / 30.0)
                # Smooth coastal taper around the East/West riverbanks & 3-arch bridge vista (zero sharp cut-off cliff!)
                if gz > 8.0:
                    t_coast = max(0.0, min(1.0, (gz - 8.0) / 26.0))
                    t_smooth = t_coast * t_coast * (3.0 - 2.0 * t_coast)
                    gy = gy * (1.0 - t_smooth) + (-1.9) * t_smooth
                # Lush vibrant emerald grass across all hills; rock reserved ONLY for far alpine peaks
                is_rock = 0.22 if gy > 24.0 else 0.02
                sp = (0.0, 1.0 - is_rock, is_rock, 0.0)
            grid[ix][iz] = (t_bm.verts.new(kit.g2b(gx, gy, gz)), sp)
    for ix in range(nx_t):
        for iz in range(nz_t):
            v00, s00 = grid[ix][iz]
            v10, s10 = grid[ix + 1][iz]
            v11, s11 = grid[ix + 1][iz + 1]
            v01, s01 = grid[ix][iz + 1]
            f = t_bm.faces.new([v00, v10, v11, v01])
            f.smooth = True
            for lp, sp in zip(f.loops, [s00, s10, s11, s01]):
                lp[col_t] = sp
    t_bm.normal_update()
    for f in t_bm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    # Direct upward-normal-preserving copy into bm (ZERO recalc_face_normals inversion!)
    dst_col = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    t_vmap = {v: bm.verts.new(v.co) for v in t_bm.verts}
    for f in t_bm.faces:
        nf = bm.faces.new([t_vmap[v] for v in f.verts])
        nf.material_index = M["terrain"]
        nf.smooth = True
        for sl, dl in zip(f.loops, nf.loops):
            dl[dst_col] = sl[col_t]
    t_bm.free()

    # Broad Organic Coastal Limestone Headland Ledges flanking West & East waterfront (NOT pointy cones!)
    for cx, cz, rx, rz, ph, sd in (
        (-36.0, 18.5, 9.5, 7.2, 8.8, 1.2),
        (-42.0,  9.0, 11.5, 8.5, 11.2, 2.5),
        ( 36.5, 18.0, 9.8, 7.4, 8.6, 3.7),
        ( 42.5,  8.5, 11.8, 8.8, 10.8, 4.9),
    ):
        tmp_c = bmesh.new()
        kit.ensure_vcol_layer(tmp_c, name="Col", default=(0.0, 0.14, 0.86, 0.0))
        n_s = 12
        rings = []
        for ri, (zh, rs) in enumerate([(0.0, 1.05), (2.4, 0.98), (4.8, 0.90), (7.0, 0.78), (ph - 0.6, 0.64), (ph, 0.52)]):
            rv = []
            for k in range(n_s):
                ang = 2 * math.pi * k / n_s
                jit = 1.0 + 0.12 * math.sin(k * 2.1 + ri * 1.3 + sd)
                rv.append(tmp_c.verts.new(kit.g2b(cx + rx * rs * jit * math.cos(ang), zh - 2.2, cz + rz * rs * jit * math.sin(ang))))
            rings.append(rv)
        for ri in range(len(rings) - 1):
            for k in range(n_s):
                kn = (k + 1) % n_s
                f = tmp_c.faces.new([rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]])
                f.smooth = False
        tmp_c.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(tmp_c, faces=tmp_c.faces)
        kit.merge_tmp_bm(bm, tmp_c, mat_idx=M["cliff"])

    # Ornate Curved-Arm European Wrought-Iron Harbor Lanterns (matching ref_05 — positioned clear of hero camera sightlines!)
    for lx, ly, lz, arm_dir_z in (
        (-24.0, 2.40, 23.1, -1.0), (-8.5, 2.40, 23.1, -1.0), (8.5, 2.40, 23.1, -1.0), (19.5, 2.40, 23.1, -1.0),
        (-8.8, 4.80, 4.6, -1.0), (8.8, 4.80, 4.6, -1.0), (-8.5, 4.80, -8.8, 1.0), (8.5, 4.80, -8.8, 1.0),
        (-5.2, 4.80, -19.2, 1.0), (5.2, 4.80, -19.2, 1.0),
    ):
        # Fluted stone plinth + slender dark wrought-iron post
        _box_g(bm, lx - 0.22, lx + 0.22, ly, ly + 0.32, lz - 0.22, lz + 0.22, mat_idx=M["ashlar"], bevel=0.015, vcol=(0.86, 0.82, 0.76))
        kit.add_bm_lathe(bm, [(0.14, ly + 0.30), (0.09, ly + 0.65), (0.055, ly + 3.20), (0.075, ly + 3.28)], segments=8, center_b=kit.g2b(lx, 0.0, lz), mat_idx=M["iron"], smooth=True)
        # Graceful shepherd's-crook curved iron bracket overhanging the street!
        crook_pts = [
            kit.g2b(lx, ly + 3.24, lz),
            kit.g2b(lx, ly + 3.68, lz + arm_dir_z * 0.16),
            kit.g2b(lx, ly + 3.84, lz + arm_dir_z * 0.48),
            kit.g2b(lx, ly + 3.64, lz + arm_dir_z * 0.68),
        ]
        kit.add_bm_tube(bm, crook_pts, [0.042, 0.036, 0.032, 0.026], segments=6, mat_idx=M["iron"], smooth=True)
        # Hanging brass-capped hexagonal warm glowing amber lantern
        lz_lan = lz + arm_dir_z * 0.68
        kit.add_bm_lathe(bm, [(0.02, ly + 3.64), (0.20, ly + 3.48), (0.17, ly + 3.44)], segments=6, center_b=kit.g2b(lx, 0.0, lz_lan), mat_idx=M["brass"], smooth=False)
        kit.add_bm_lathe(bm, [(0.12, ly + 3.06), (0.16, ly + 3.44)], segments=6, center_b=kit.g2b(lx, 0.0, lz_lan), mat_idx=M["lantern"], smooth=False)
        kit.add_bm_lathe(bm, [(0.02, ly + 2.96), (0.13, ly + 3.07)], segments=6, center_b=kit.g2b(lx, 0.0, lz_lan), mat_idx=M["brass"], smooth=False)

    # Oak street benches tucked cleanly along Promenade & Plaza (ZERO walkway obstruction!)
    for bx, by, bz in ((-15.8, 2.40, 22.8), (12.0, 2.40, 22.8), (-6.8, 4.80, -11.5), (6.8, 4.80, -11.5), (-13.0, 4.80, -1.0), (13.0, 4.80, -1.0)):
        _box_g(bm, bx - 0.95, bx + 0.95, by + 0.42, by + 0.48, bz - 0.28, bz + 0.28, mat_idx=M["oak"], bevel=0.01)
        _box_g(bm, bx - 0.95, bx + 0.95, by + 0.50, by + 0.88, bz - 0.28, bz - 0.20, mat_idx=M["oak"], bevel=0.01)
        for sx in (-0.75, 0.75):
            _box_g(bm, bx + sx - 0.06, bx + sx + 0.06, by, by + 0.44, bz - 0.24, bz + 0.24, mat_idx=M["iron"], bevel=0.005)

    # CRITICAL: Update face normals BEFORE box-UV projection! Use finer 1.45m flagstone paving & 1.90m ashlar masonry!
    bm.normal_update()
    kit.apply_world_box_uv(bm, scale_m=1.90, skip_mat_indices={M["banner"], M["paving"]})
    kit.apply_world_box_uv(bm, scale_m=1.42, skip_mat_indices={i for i in range(len(mat_names)) if i != M["paving"]})
    obj = kit.finalize_mesh_object(
        "MaroV2Block1Skeleton", bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=None,
        preserve_existing_uv=True, ground_ao_height=None, recalc_normals=False,
    )
    _export_single(obj, "maro_v2_block1_skeleton.glb")

    # Isolated RiverWater mesh (y = 0.00m) for crisp Planar Mirror Reflections!
    kit.reset_scene()
    rbm = bmesh.new()
    kit.ensure_vcol_layer(rbm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    nx_w, nz_w = 24, 16
    wgrid = [[rbm.verts.new(kit.g2b(-120.0 + 260.0 * ix / nx_w, 0.000, 23.0 + 55.0 * iz / nz_w)) for iz in range(nz_w + 1)] for ix in range(nx_w + 1)]
    for ix in range(nx_w):
        for iz in range(nz_w):
            f = rbm.faces.new([wgrid[ix][iz], wgrid[ix][iz + 1], wgrid[ix + 1][iz + 1], wgrid[ix + 1][iz]])
            f.smooth = True
    bmesh.ops.recalc_face_normals(rbm, faces=rbm.faces)
    for f in rbm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    wobj = kit.finalize_mesh_object("MaroV2Block1River", rbm, ["mat_river_water"], smooth_sharp_angle_deg=None, box_uv_scale=4.0, ground_ao_height=None)
    _export_single(wobj, "maro_v2_block1_river.glb")


def main():
    spec = json.loads(SPEC_PATH.read_text())
    build_skeleton_and_river(spec)
    build_live_fountain(spec)
    build_calm_planter()
    # Character-calibrated ref_10 MMO-scale sculpted houses & stalls (doors ~2.4-2.8m vs 1.30m Player D!)
    build_sculpted_hero(V3_KIT / "maro_cottage_a.glb", "maro_v2_house_1f_a.glb", "mat_sculpted_v2_1fa", 180.0, (7.4, 7.8, 6.2), strip_skirt=True, color_mode="none")
    build_sculpted_hero(V3_KIT / "maro_shop_b.glb", "maro_v2_house_1f_b.glb", "mat_sculpted_v2_1fb", 180.0, (7.4, 7.8, 6.2), strip_skirt=True, color_mode="warm_terracotta_roof")
    build_sculpted_hero(SK_V1 / "maro_townhouse_2f/raw/model.glb", "maro_v2_house_2f_a.glb", "mat_sculpted_v2_2fa", -135.0, (8.4, 11.6, 7.0), strip_skirt=False, color_mode="none")
    build_sculpted_hero(SK_V1 / "maro_hearth_inn_2f/raw/model.glb", "maro_v2_house_2f_b.glb", "mat_sculpted_v2_2fb", -135.0, (8.6, 11.4, 7.4), strip_skirt=False, color_mode="none")
    build_sculpted_hero(SK_V1 / "linde_porcelain_cottage/raw/model.glb", "maro_v2_house_2f_c.glb", "mat_sculpted_v2_2fc", -135.0, (7.8, 11.2, 7.0), strip_skirt=False, color_mode="warm_maro_cottage")
    build_sculpted_hero(SK_V1 / "maro_market_stall/raw/model.glb", "maro_v2_stall_red.glb", "mat_sculpted_v2_stall_red", -135.0, (4.4, 3.1, 2.6), strip_skirt=False, color_mode="none")
    build_sculpted_hero(SK_V1 / "maro_market_stall/raw/model.glb", "maro_v2_stall_blue.glb", "mat_sculpted_v2_stall_blue", -135.0, (4.4, 3.1, 2.6), strip_skirt=False, color_mode="blue_stripe_stall")
    print("[V2 SPIKE BUILD COMPLETE]", flush=True)


if __name__ == "__main__":
    main()
