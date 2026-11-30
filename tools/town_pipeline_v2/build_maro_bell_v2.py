#!/usr/bin/env python3
"""Town Pipeline v2.4 — True Circular 6-District Maro Bell 3D City Builder (Blender 4.5.11 LTS).

Reads Single-Source-of-Truth:
  game-client/assets/data/towns/maro_bell_v2.json

Outputs plain glTF 2.0 GLBs (all <= 2.9 MiB) into:
  game-client/assets/models/env/maro-v2-full/
"""

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

WT = Path(__file__).resolve().parents[2]
KIT_DIR = WT / "tools/blender/maro_clean_kit"
SPEC_PATH = WT / "game-client/assets/data/towns/maro_bell_v2.json"
OUT_DIR = WT / "game-client/assets/models/env/maro-v2-full"
CLEAN_DIR = WT / "game-client/assets/models/env/maro-clean"
V3_KIT = WT / "game-client/assets/models/env/maro-bell-v3/kit"
SK_V1 = Path("/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/sculpted-kit-v1")

sys.path.insert(0, str(KIT_DIR))
import _maro_kit_common as kit

kit.FROZEN_MATERIALS.update({
    "mat_v2_market_cobble": {"hex": "#B8A68E", "roughness": 0.86},
    "mat_v2_terrace_slate": {"hex": "#9EA5B0", "roughness": 0.82},
    "mat_v2_alpine_terrain": {"hex": "#3B7A2C", "roughness": 0.90},
})


def _point_in_poly(x: float, z: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, zi = poly[i]
        xj, zj = poly[j]
        if ((zi > z) != (zj > z)) and (x < (xj - xi) * (z - zi) / ((zj - zi) + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _dist_to_polyline(x: float, z: float, pts: list[list[float]]) -> float:
    best = 1e9
    for i in range(len(pts) - 1):
        x0, z0 = pts[i]
        x1, z1 = pts[i + 1]
        dx, dz = x1 - x0, z1 - z0
        l2 = dx * dx + dz * dz
        if l2 < 1e-9:
            d = math.hypot(x - x0, z - z0)
        else:
            t = max(0.0, min(1.0, ((x - x0) * dx + (z - z0) * dz) / l2))
            d = math.hypot(x - (x0 + t * dx), z - (z0 + t * dz))
        if d < best:
            best = d
    return best


def _box_g(bm, x0, x1, y0, y1, z0, z1, mat_idx=0, bevel=0.0, vcol=(1.0, 1.0, 1.0), rot_b=(0.0, 0.0, 0.0)):
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    size_b = (max(abs(x1 - x0), 1e-4), max(abs(z1 - z0), 1e-4), max(abs(y1 - y0), 1e-4))
    eff_bevel = bevel if bevel >= 0.022 else 0.0
    kit.add_bm_box_beveled(bm, kit.g2b(cx, cy, cz), size_b, bevel=eff_bevel, mat_idx=mat_idx, rot_euler_b=rot_b, vcol_rgb=vcol)


def _oriented_box_g(bm, cx, cy, cz, len_x, height_y, thick_z, ang_b_rad, mat_idx=0, vcol=(1.0, 1.0, 1.0), pitch_b_rad=0.0):
    kit.add_bm_box_beveled(
        bm,
        kit.g2b(cx, cy, cz),
        (max(len_x, 1e-4), max(thick_z, 1e-4), max(height_y, 1e-4)),
        bevel=0.0,
        mat_idx=mat_idx,
        rot_euler_b=(0.0, pitch_b_rad, ang_b_rad),
        vcol_rgb=vcol,
    )


def _extrude_poly_slab(bm, poly_xz: list[list[float]], y_bot: float, y_top: float, mat_top: int, mat_side: int, vcol_top=(0.96, 0.93, 0.88), vcol_side=(0.84, 0.80, 0.74)):
    pts = list(poly_xz)
    if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3:
        pts.pop()
    if len(pts) < 3:
        return
    # Ensure positive area in Blender XY (x, -z) so top normal points +Z_b (+Y_g)
    area_b = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i][0], -pts[i][1]
        x1, y1 = pts[(i + 1) % n][0], -pts[(i + 1) % n][1]
        area_b += x0 * y1 - x1 * y0
    if area_b < 0.0:
        pts.reverse()

    tmp = bmesh.new()
    col_l = kit.ensure_vcol_layer(tmp, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    v_top = [tmp.verts.new(kit.g2b(p[0], y_top, p[1])) for p in pts]
    v_bot = [tmp.verts.new(kit.g2b(p[0], y_bot, p[1])) for p in pts]

    top_f = tmp.faces.new(v_top)
    top_f.material_index = mat_top
    res = bmesh.ops.triangulate(tmp, faces=[top_f])
    for f in res["faces"]:
        f.material_index = mat_top
        f.smooth = False
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()
        for lp in f.loops:
            lp[col_l] = (*vcol_top, 1.0)

    for i in range(n):
        inext = (i + 1) % n
        sf = tmp.faces.new([v_bot[i], v_bot[inext], v_top[inext], v_top[i]])
        sf.material_index = mat_side
        sf.smooth = False
        for lp in sf.loops:
            lp[col_l] = (*vcol_side, 1.0)

    dst_col = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = f.material_index
            nf.smooth = f.smooth
            for sl, dl in zip(f.loops, nf.loops):
                dl[dst_col] = sl[col_l]
        except ValueError:
            pass
    tmp.free()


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
        export_vertex_color="ACTIVE",
        export_draco_mesh_compression_enable=False,
    )
    if jpeg_tex:
        kwargs["export_image_format"] = "JPEG"
        kwargs["export_jpeg_quality"] = 90
    bpy.ops.export_scene.gltf(**kwargs)
    sz_kib = out_path.stat().st_size / 1024.0
    if sz_kib > 3072.0:
        raise RuntimeError(f"{filename} exceeds 3.00 MiB budget ({sz_kib:.1f} KiB)")
    print(f"[V2 CIRCULAR] {filename:34s} {sz_kib:6.1f} KiB  tris={len(obj.data.polygons):6d}", flush=True)
    return out_path


def _regrade_tex(src_png: Path, dst_jpg: Path, mode: str, tex_size: int = 1024) -> None:
    code = f"""
from PIL import Image, ImageEnhance
im = Image.open({str(src_png)!r}).convert('RGB')
if im.size != ({tex_size}, {tex_size}):
    im = im.resize(({tex_size}, {tex_size}), Image.Resampling.LANCZOS)
mode = {mode!r}
px = im.load()
w, h = im.size
if mode == 'warm_terracotta_roof':
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if b > r + 12 and b > g + 3:
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                amt = min(1.0, (b - r) / 68.0)
                tr = min(255, int(lum * 1.44 + 20))
                tg = min(255, int(lum * 0.84 + 8))
                tb = min(255, int(lum * 0.60 + 5))
                px[x, y] = (int(r*(1-amt)+tr*amt), int(g*(1-amt)+tg*amt), int(b*(1-amt)+tb*amt))
            else:
                px[x, y] = (min(255, int(r * 1.04)), max(0, int(g * 0.96)), max(0, int(b * 0.86)))
    im = ImageEnhance.Color(im).enhance(1.12)
    im = ImageEnhance.Contrast(im).enhance(1.08)
elif mode == 'rich_1f_cottage':
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            px[x, y] = (min(255, int(r * 1.03)), max(0, int(g * 0.97)), max(0, int(b * 0.90)))
    im = ImageEnhance.Color(im).enhance(1.14)
    im = ImageEnhance.Contrast(im).enhance(1.10)
elif mode == 'warm_maro_cottage':
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if b > r + 18:
                px[x, y] = (max(0, int(r * 0.88)), max(0, int(g * 0.91)), min(255, int(b * 0.98)))
            else:
                px[x, y] = (min(255, int(r * 1.02)), max(0, int(g * 0.97)), max(0, int(b * 0.88)))
elif mode == 'blue_stripe_stall':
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
im = ImageEnhance.Contrast(im).enhance(1.03)
im.save({str(dst_jpg)!r}, format='JPEG', quality=90, optimize=True)
"""
    subprocess.run(["/opt/homebrew/bin/python3", "-c", code], check=True)


def build_sculpted_hero(src_path: Path, dst_name: str, slot_name: str, yaw_deg: float, size_whd: tuple[float, float, float], strip_skirt: bool = False, color_mode: str = "none", tex_size: int = 1024):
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

    bm_ao = bmesh.new()
    bm_ao.from_mesh(obj.data)
    col_l = bm_ao.loops.layers.color.get("Col") or bm_ao.loops.layers.color.new("Col")
    for f in bm_ao.faces:
        for lp in f.loops:
            t = max(0.0, min(1.0, lp.vert.co.z / 0.95))
            ao = 0.72 + 0.28 * (t * t * (3.0 - 2.0 * t))
            lp[col_l] = (ao, ao * 0.99, ao * 0.97, 1.0)
    bm_ao.to_mesh(obj.data)
    bm_ao.free()
    if "Col" in obj.data.color_attributes:
        obj.data.color_attributes.active_color = obj.data.color_attributes["Col"]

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
        _regrade_tex(raw_png, opt_jpg, color_mode, tex_size)
        new_mat = bpy.data.materials.new(name=slot_name)
        new_mat.use_nodes = True
        nt = new_mat.node_tree
        nt.nodes.clear()
        out_n = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.84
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


def build_baroque_sanctuary():
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    mat_names = [
        "mat_ashlar", "mat_stone_plinth", "mat_stone_coping", "mat_roof_civic_indigo",
        "mat_brass", "mat_bronze_bell", "mat_oak_timber", "mat_window_glow", "mat_maro_banner",
    ]
    M = {"ashlar": 0, "plinth": 1, "coping": 2, "roof": 3, "brass": 4, "bell": 5, "oak": 6, "glow": 7, "banner": 8}

    _box_g(bm, -9.0, 9.0, 0.0, 0.72, -6.8, 6.8, mat_idx=M["plinth"], bevel=0.03, vcol=(0.76, 0.74, 0.70))
    _box_g(bm, -8.5, 8.5, 0.70, 1.35, -6.2, 6.2, mat_idx=M["coping"], bevel=0.025, vcol=(0.90, 0.87, 0.82))
    for si in range(3):
        _box_g(bm, -4.6 - si * 0.25, 4.6 + si * 0.25, 0.0, 0.42 * (3 - si), 5.6 + si * 0.46, 6.1 + si * 0.46, mat_idx=M["coping"], vcol=(0.92, 0.89, 0.84))

    for sx in (-1.0, 1.0):
        px0, px1 = (sx * 2.55, sx * 5.65) if sx > 0 else (sx * 5.65, sx * 2.55)
        _box_g(bm, px0, px1, 1.30, 11.2, -3.6, 3.6, mat_idx=M["ashlar"], bevel=0.03, vcol=(0.90, 0.86, 0.80))
        for bz in (-3.6, 3.6):
            bx_out = sx * 5.65
            _box_g(bm, bx_out - 0.65, bx_out + 0.65, 1.30, 10.6, bz - 0.65, bz + 0.65, mat_idx=M["ashlar"], bevel=0.025, vcol=(0.85, 0.81, 0.75))
            _box_g(bm, bx_out - 0.74, bx_out + 0.74, 10.45, 10.95, bz - 0.74, bz + 0.74, mat_idx=M["coping"], vcol=(0.95, 0.91, 0.85))
            kit.add_bm_lathe(bm, [(0.42, 10.95), (0.28, 12.1), (0.04, 13.0)], segments=8, center_b=kit.g2b(bx_out, 0.0, bz), mat_idx=M["brass"])
        wx = sx * 4.10
        _box_g(bm, wx - 0.65, wx + 0.65, 3.8, 7.6, 3.50, 3.74, mat_idx=M["brass"])
        _box_g(bm, wx - 0.48, wx + 0.48, 4.0, 7.4, 3.58, 3.80, mat_idx=M["glow"])

    _box_g(bm, -6.2, 6.2, 8.6, 11.4, -3.9, 3.9, mat_idx=M["ashlar"], bevel=0.03, vcol=(0.90, 0.86, 0.80))
    _box_g(bm, -6.5, 6.5, 11.15, 11.75, -4.25, 4.25, mat_idx=M["coping"], bevel=0.025, vcol=(0.96, 0.92, 0.86))
    _box_g(bm, -6.65, 6.65, 11.65, 11.95, -4.35, 4.35, mat_idx=M["brass"])
    _box_g(bm, -2.55, 2.55, 1.30, 8.65, -3.55, -2.10, mat_idx=M["ashlar"], vcol=(0.82, 0.78, 0.72))
    _box_g(bm, -1.85, 1.85, 1.32, 6.20, -2.25, -1.90, mat_idx=M["oak"], vcol=(0.86, 0.78, 0.68))
    _box_g(bm, -1.10, 1.10, 6.60, 8.10, -2.25, -1.85, mat_idx=M["glow"])
    pts_lo = [kit.g2b(2.65 * math.cos(math.pi * k / 12), 6.05 + 2.65 * math.sin(math.pi * k / 12), 3.72) for k in range(13)]
    kit.add_bm_tube(bm, pts_lo, [0.22] * 13, segments=8, mat_idx=M["brass"], smooth=True)

    for sx in (-1.0, 1.0):
        cx = sx * 7.25
        _box_g(bm, cx - 2.1, cx + 2.1, 1.30, 8.4, -3.2, 3.2, mat_idx=M["ashlar"], bevel=0.028, vcol=(0.88, 0.85, 0.79))
        _box_g(bm, cx - 2.3, cx + 2.3, 8.25, 8.75, -3.4, 3.4, mat_idx=M["coping"], vcol=(0.95, 0.91, 0.85))
        _box_g(bm, cx - 0.65, cx + 0.65, 3.6, 6.6, 3.12, 3.35, mat_idx=M["glow"])
        kit.add_bm_lathe(bm, [(1.95, 8.70), (1.95, 10.30), (2.10, 10.45)], segments=10, center_b=kit.g2b(cx, 0.0, 0.0), mat_idx=M["ashlar"], smooth=False, vcol_rgb=(0.92, 0.88, 0.82))
        kit.add_bm_lathe(bm, [(2.08, 10.45), (2.22, 11.45), (1.75, 12.65), (0.92, 13.55), (0.28, 14.15)], segments=12, center_b=kit.g2b(cx, 0.0, 0.0), mat_idx=M["roof"], smooth=True)
        kit.add_bm_lathe(bm, [(0.34, 14.10), (0.22, 14.70), (0.30, 14.95), (0.04, 16.20)], segments=8, center_b=kit.g2b(cx, 0.0, 0.0), mat_idx=M["brass"], smooth=True)

    for sx in (-1.0, 1.0):
        px0, px1 = (sx * 2.80, sx * 5.20) if sx > 0 else (sx * 5.20, sx * 2.80)
        _box_g(bm, px0, px1, 11.8, 19.6, -2.8, 2.8, mat_idx=M["ashlar"], bevel=0.025, vcol=(0.92, 0.88, 0.82))
        _box_g(bm, px0 - 0.18, px1 + 0.18, 19.4, 20.1, -3.05, 3.05, mat_idx=M["coping"], vcol=(0.96, 0.93, 0.88))
        for bz in (-2.85, 2.85):
            kit.add_bm_lathe(bm, [(0.68, 20.0), (0.52, 21.8), (0.06, 23.6)], segments=6, center_b=kit.g2b(sx * 4.85, 0.0, bz), mat_idx=M["roof"], smooth=False)
            kit.add_bm_lathe(bm, [(0.16, 23.5), (0.03, 24.5)], segments=6, center_b=kit.g2b(sx * 4.85, 0.0, bz), mat_idx=M["brass"], smooth=True)

    for az in (2.82, -2.82):
        pts_hi = [kit.g2b(3.15 * math.cos(math.pi * k / 16), 16.55 + 3.25 * math.sin(math.pi * k / 16), az) for k in range(17)]
        kit.add_bm_tube(bm, pts_hi, [0.34] * 17, segments=8, mat_idx=M["brass"], smooth=True)
        pts_in = [kit.g2b(2.75 * math.cos(math.pi * k / 16), 16.55 + 2.85 * math.sin(math.pi * k / 16), az) for k in range(17)]
        kit.add_bm_tube(bm, pts_in, [0.16] * 17, segments=6, mat_idx=M["coping"], smooth=True)

    _box_g(bm, -3.4, 3.4, 18.25, 18.95, -0.55, 0.55, mat_idx=M["oak"], bevel=0.03, vcol=(0.86, 0.76, 0.64))
    _box_g(bm, -1.1, 1.1, 17.85, 19.25, -0.75, 0.75, mat_idx=M["brass"], bevel=0.025)
    kit.add_bm_lathe(bm, [(0.45, 18.30), (0.95, 17.75), (1.18, 16.65), (1.42, 15.20), (1.98, 14.15), (2.28, 13.70), (2.15, 13.52), (1.85, 13.65)], segments=20, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=M["bell"], smooth=True)
    kit.add_bm_lathe(bm, [(0.34, 13.05), (0.42, 13.38), (0.16, 13.90)], segments=10, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=M["brass"], smooth=True)
    kit.add_bm_ring_beveled(bm, 2.24, 2.02, 0.09, bevel=0.02, segments=20, center_b=kit.g2b(0.0, 13.85, 0.0), mat_idx=M["brass"])
    kit.add_bm_ring_beveled(bm, 1.38, 1.22, 0.08, bevel=0.02, segments=20, center_b=kit.g2b(0.0, 15.80, 0.0), mat_idx=M["brass"])

    _box_g(bm, -5.6, 5.6, 19.8, 20.6, -3.2, 3.2, mat_idx=M["ashlar"], vcol=(0.94, 0.90, 0.84))
    kit.add_bm_ring_beveled(bm, 1.25, 0.95, 0.16, bevel=0.02, segments=16, center_b=kit.g2b(0.0, 21.8, 3.05), rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "X"), mat_idx=M["brass"])
    kit.add_bm_lathe(bm, [(4.65, 20.4), (3.85, 22.0), (2.55, 23.8), (1.10, 25.1), (0.30, 25.6)], segments=8, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=M["roof"], smooth=False)
    kit.add_bm_lathe(bm, [(0.42, 25.4), (0.28, 26.0), (0.36, 26.25), (0.04, 27.0)], segments=8, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=M["brass"], smooth=True)

    for bx in (-3.95, 3.95):
        _box_g(bm, bx - 0.85, bx + 0.85, 18.75, 18.92, 2.86, 3.06, mat_idx=M["brass"])
        tmp_b = bmesh.new()
        uv_b = tmp_b.loops.layers.uv.new("UVMap")
        col_b = kit.ensure_vcol_layer(tmp_b, name="Col", default=(0.98, 0.96, 0.92, 1.0))
        rows = []
        for iy in range(7):
            vf = iy / 6.0
            by = 18.80 - vf * 5.40
            bz = 2.98 + 0.10 * math.sin(vf * math.pi * 1.6)
            rows.append((tmp_b.verts.new(kit.g2b(bx - 0.72, by, bz)), tmp_b.verts.new(kit.g2b(bx + 0.72, by, bz)), 1.0 - vf))
        for iy in range(6):
            a0, b0, vv0 = rows[iy]
            a1, b1, vv1 = rows[iy + 1]
            fb = tmp_b.faces.new([a1, b1, b0, a0])
            fb.smooth = True
            for lp, uv in zip(fb.loops, [(0.0, vv1), (1.0, vv1), (1.0, vv0), (0.0, vv0)]):
                lp[uv_b].uv = uv
                lp[col_b] = (0.98, 0.96, 0.92, 1.0)
        kit.merge_tmp_bm(bm, tmp_b, mat_idx=M["banner"], preserve_uv=True)

    bm.normal_update()
    kit.apply_world_box_uv(bm, scale_m=2.2, skip_mat_indices={M["banner"]})
    # Grand towering Great Bell Sanctuary Cathedral (dominant 32m royal-blue crown of the skyline!)
    for v in bm.verts:
        v.co.x *= 0.80
        v.co.y *= 0.80
        v.co.z *= 1.18
    obj = kit.finalize_mesh_object(
        "MaroV2BaroqueSanctuary", bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=None,
        preserve_existing_uv=True, ground_ao_height=1.6, ground_ao_min=0.65, recalc_normals=False,
    )
    _export_single(obj, "maro_v2_baroque_sanctuary.glb")


def build_live_fountain(spec: dict):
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
    for n in obj.data.materials[0].node_tree.nodes:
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
        obj.data.materials.append(base_mat)
        obj.data.materials.append(basin_mat)
        obj.data.materials.append(jet_mat)

        bm = bmesh.new()
        bm.from_mesh(obj.data)
        uv_layer = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")

        wz, wr, n_seg = 1.29, 1.98, 32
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

        n_arc, n_tube = 14, 8
        for dir_ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
            ca, sa = math.cos(dir_ang), math.sin(dir_ang)
            tx, ty = -sa, ca
            tube_rings = []
            for i in range(n_arc + 1):
                s = i / float(n_arc)
                r_p = 0.60 + 0.70 * s
                z_p = 2.18 + 0.19 * math.sin(s * math.pi * 0.65) - 0.99 * (s ** 1.85)
                rad = 0.068 + 0.042 * s
                center = Vector((ca * r_p, sa * r_p, z_p))
                ds = 0.01
                r_n = 0.60 + 0.70 * (s + ds)
                z_n = 2.18 + 0.19 * math.sin((s + ds) * math.pi * 0.65) - 0.99 * ((s + ds) ** 1.85)
                tang = (Vector((ca * r_n, sa * r_n, z_n)) - center).normalized()
                side = Vector((tx, ty, 0.0))
                up_n = side.cross(tang).normalized()
                ring_v = [bm.verts.new(center + (side * math.cos(2 * math.pi * j / n_tube) + up_n * math.sin(2 * math.pi * j / n_tube)) * rad) for j in range(n_tube)]
                tube_rings.append((ring_v, 1.0 - s))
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
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(CLEAN_DIR / "hydrangea_planter_clean.glb"))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in meshes:
        for m in o.data.materials:
            if not m:
                continue
            if m.name.startswith("mat_foliage_emerald"):
                m.name = "mat_v2_foliage_potted"
            elif m.name.startswith("mat_hydrangea_purple"):
                m.name = "mat_v2_hydrangea_purple"
            elif m.name.startswith("mat_hydrangea_pink"):
                m.name = "mat_v2_hydrangea_pink"
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "MaroV2PlanterCalm"
    _export_single(obj, "maro_v2_planter_calm.glb")


def _add_polyline_wall(bm, pts_xz: list[list[float]], y_bot: float, y_top: float, thick: float, M: dict, battlement: bool = False, pilasters: bool = False):
    for i in range(len(pts_xz) - 1):
        x0, z0 = pts_xz[i]
        x1, z1 = pts_xz[i + 1]
        dx, dz = x1 - x0, z1 - z0
        seg_len = math.hypot(dx, dz)
        if seg_len < 0.25:
            continue
        ang_b = math.atan2(-dz, dx)
        mx, mz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
        h = y_top - y_bot
        _oriented_box_g(bm, mx, y_bot + 0.5 * h, mz, seg_len + thick * 0.42, h, thick, ang_b, mat_idx=M["ashlar"], vcol=(0.88, 0.84, 0.78))
        _oriented_box_g(bm, mx, y_top + 0.12, mz, seg_len + thick * 0.5, 0.26, thick + 0.28, ang_b, mat_idx=M["coping"], vcol=(0.95, 0.91, 0.85))
        if pilasters:
            _oriented_box_g(bm, x0, y_bot + 0.5 * h, z0, 0.65, h + 0.12, thick + 0.36, ang_b, mat_idx=M["coping"], vcol=(0.92, 0.88, 0.82))
            if i % 2 == 0 and h >= 2.2:
                _oriented_box_g(bm, mx, y_top - 0.55, mz, seg_len * 0.55, 0.24, thick + 0.16, ang_b, mat_idx=M["brass"], vcol=(0.95, 0.86, 0.62))
        if battlement and seg_len >= 2.2:
            n_m = max(1, int(seg_len / 3.0))
            for k in range(n_m):
                u = (k + 0.5) / n_m
                bx = x0 + dx * u
                bz = z0 + dz * u
                _oriented_box_g(bm, bx, y_top + 0.68, bz, 1.35, 0.88, thick * 0.72, ang_b, mat_idx=M["ashlar"], vcol=(0.90, 0.86, 0.80))


def _add_oriented_gatehouse(bm, lm: dict, M: dict):
    gx, gy, gz = lm["x"], lm["y"], lm["z"]
    yaw_rad = math.radians(lm["yaw_deg"])
    rot_m = Matrix.Rotation(yaw_rad, 4, "Z")
    base_b = kit.g2b(gx, gy, gz)
    tmp = bmesh.new()
    kit.ensure_vcol_layer(tmp, name="Col", default=(0.90, 0.86, 0.80, 1.0))

    # Authentic ref_10 flat-topped crenellated medieval limestone gatehouse (NO competing giant blue witch hats!)
    for sx in (-5.6, 5.6):
        kit.add_bm_box_beveled(tmp, (sx, 0.0, 2.0), (3.4, 3.6, 8.2), bevel=0.0, mat_idx=M["ashlar"], vcol_rgb=(0.88, 0.84, 0.78))
        kit.add_bm_box_beveled(tmp, (sx, 0.0, 6.25), (3.85, 4.05, 0.45), bevel=0.0, mat_idx=M["coping"], vcol_rgb=(0.95, 0.91, 0.85))
        for mx in (-1.2, 0.0, 1.2):
            for my in (-1.45, 1.45):
                kit.add_bm_box_beveled(tmp, (sx + mx, my, 6.85), (0.68, 0.45, 0.75), bevel=0.0, mat_idx=M["ashlar"], vcol_rgb=(0.91, 0.87, 0.81))
        kit.add_bm_box_beveled(tmp, (sx, -1.85, 3.8), (0.80, 0.25, 1.9), bevel=0.0, mat_idx=M["lantern"])

    kit.add_bm_box_beveled(tmp, (0.0, 0.0, 5.75), (8.4, 2.9, 1.9), bevel=0.0, mat_idx=M["ashlar"], vcol_rgb=(0.89, 0.85, 0.79))
    for k in range(10):
        a0, a1 = math.pi * k / 10.0, math.pi * (k + 1) / 10.0
        xm = 3.92 * 0.5 * (math.cos(a0) + math.cos(a1))
        w_sp = abs(3.92 * (math.cos(a0) - math.cos(a1))) + 0.14
        z_arch = 2.8 + 2.15 * math.sin(0.5 * (a0 + a1))
        if z_arch < 4.92:
            h_sp = 4.95 - z_arch
            kit.add_bm_box_beveled(tmp, (xm, 0.0, z_arch + 0.5 * h_sp), (w_sp, 2.65, h_sp), bevel=0.0, mat_idx=M["ashlar"], vcol_rgb=(0.88, 0.84, 0.78))
    kit.add_bm_box_beveled(tmp, (0.0, 0.0, 6.82), (8.8, 3.2, 0.34), bevel=0.0, mat_idx=M["coping"], vcol_rgb=(0.95, 0.91, 0.85))
    for cx_m in (-3.0, -1.5, 0.0, 1.5, 3.0):
        kit.add_bm_box_beveled(tmp, (cx_m, -1.35, 7.32), (0.78, 0.42, 0.70), bevel=0.0, mat_idx=M["ashlar"], vcol_rgb=(0.90, 0.86, 0.80))
        kit.add_bm_box_beveled(tmp, (cx_m,  1.35, 7.32), (0.78, 0.42, 0.70), bevel=0.0, mat_idx=M["ashlar"], vcol_rgb=(0.90, 0.86, 0.80))
    for ay in (-1.34, 1.34):
        pts_ga = [Vector((3.92, ay, 0.0))] + [
            Vector((3.92 * math.cos(math.pi * k / 10), ay, 2.8 + 2.15 * math.sin(math.pi * k / 10)))
            for k in range(11)
        ] + [Vector((-3.92, ay, 0.0))]
        kit.add_bm_tube(tmp, pts_ga, [0.30] * len(pts_ga), segments=6, mat_idx=M["coping"], smooth=True)

    bmesh.ops.transform(tmp, matrix=Matrix.Translation(base_b) @ rot_m, verts=tmp.verts)
    dst_col = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    src_col = tmp.loops.layers.color.get("Col")
    vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = f.material_index
            nf.smooth = f.smooth
            if src_col is not None:
                for sl, dl in zip(f.loops, nf.loops):
                    dl[dst_col] = sl[src_col]
        except ValueError:
            pass
    tmp.free()


def _add_arched_bridge(bm, br: dict, M: dict):
    x0, z0, x1, z1 = br["x0"], br["z0"], br["x1"], br["z1"]
    y0 = br.get("y0", br["y"])
    y1 = br.get("y1", br["y"])
    w = br.get("width", 7.5)
    dx, dz = x1 - x0, z1 - z0
    run = max(1.0, math.hypot(dx, dz))
    ang_b = math.atan2(-dz, dx)
    ux, uz = dx / run, dz / run
    nx, nz = -uz, ux

    # Smooth 8-segment sloped cobble bridge deck + stone parapets
    n_seg = 8
    seg_l = run / n_seg
    pitch_b = -math.atan2(y1 - y0, run)
    slope_seg = math.hypot(seg_l, (y1 - y0) / n_seg) + 0.08
    for i in range(n_seg):
        u = (i + 0.5) / n_seg
        cx = x0 + dx * u
        cz = z0 + dz * u
        cy = y0 + (y1 - y0) * u
        _oriented_box_g(bm, cx, cy - 0.30, cz, slope_seg, 0.60, w, ang_b, mat_idx=M["cobble"], vcol=(0.95, 0.92, 0.87), pitch_b_rad=pitch_b)
        for side in (-1.0, 1.0):
            px = cx + nx * side * (w * 0.5 - 0.30)
            pz = cz + nz * side * (w * 0.5 - 0.30)
            _oriented_box_g(bm, px, cy + 0.48, pz, slope_seg, 0.96, 0.62, ang_b, mat_idx=M["ashlar"], vcol=(0.88, 0.84, 0.78), pitch_b_rad=pitch_b)
            _oriented_box_g(bm, px, cy + 1.02, pz, slope_seg + 0.05, 0.16, 0.76, ang_b, mat_idx=M["coping"], vcol=(0.95, 0.91, 0.85), pitch_b_rad=pitch_b)

    # 3 Arched stone bridge piers + curved stone arch spans plunging into river!
    pier_u = (0.14, 0.50, 0.86)
    for u in pier_u:
        px = x0 + dx * u
        pz = z0 + dz * u
        py = y0 + (y1 - y0) * u - 0.45
        h_pier = py + 2.8
        _oriented_box_g(bm, px, -2.8 + 0.5 * h_pier, pz, 2.0, h_pier, w + 0.6, ang_b, mat_idx=M["ashlar"], vcol=(0.82, 0.79, 0.75))
    for u0, u1 in ((0.14, 0.50), (0.50, 0.86)):
        for side in (-1.0, 1.0):
            pts_ar = []
            for k in range(9):
                t = k / 8.0
                uu = u0 + (u1 - u0) * t
                ay = (y0 + (y1 - y0) * uu) - 1.95 + 1.45 * math.sin(t * math.pi)
                ax = x0 + dx * uu + nx * side * (w * 0.48)
                az = z0 + dz * uu + nz * side * (w * 0.48)
                pts_ar.append(kit.g2b(ax, ay, az))
            kit.add_bm_tube(bm, pts_ar, [0.34] * 9, segments=6, mat_idx=M["coping"], smooth=True)


def _add_oriented_stair(bm, st: dict, M: dict):
    xb, zb, xt, zt = st["x_bot"], st["z_bot"], st["x_top"], st["z_top"]
    yb, yt = st["y_bot"], st["y_top"]
    w = st["width"]
    n = st["steps"]
    dx, dz = xt - xb, zt - zb
    run = max(0.5, math.hypot(dx, dz))
    ang_b = math.atan2(-dz, dx)
    nx, nz = -dz / run, dx / run
    step_l = run / n + 0.04

    for s in range(n):
        u = (s + 0.5) / n
        sy_top = yb + (yt - yb) * ((s + 1) / float(n))
        sy_bot = min(yb, sy_top) - 0.35
        cx = xb + dx * u
        cz = zb + dz * u
        _oriented_box_g(bm, cx, 0.5 * (sy_bot + sy_top), cz, step_l, sy_top - sy_bot, w, ang_b, mat_idx=M["flagstone"], vcol=(0.94, 0.91, 0.86))

    n_ck = max(3, n // 4)
    ck_l = run / n_ck + 0.08
    for side in (-1.0, 1.0):
        off = side * (w * 0.5 + 0.34)
        for ci in range(n_ck):
            u = (ci + 0.5) / n_ck
            cy_top = yb + (yt - yb) * ((ci + 1) / float(n_ck)) + 0.55
            cx = xb + dx * u + nx * off
            cz = zb + dz * u + nz * off
            h_ck = cy_top - (yb - 0.20)
            _oriented_box_g(bm, cx, (yb - 0.20) + 0.5 * h_ck, cz, ck_l, h_ck, 0.64, ang_b, mat_idx=M["ashlar"], vcol=(0.86, 0.82, 0.76))
            _oriented_box_g(bm, cx, cy_top + 0.08, cz, ck_l + 0.06, 0.16, 0.76, ang_b, mat_idx=M["coping"], vcol=(0.95, 0.91, 0.85))
        for px, pz, py_fin in ((xb + nx * off, zb + nz * off, yb + 0.75), (xt + nx * off, zt + nz * off, yt + 0.65)):
            kit.add_bm_lathe(bm, [(0.14, py_fin), (0.09, py_fin + 0.22), (0.02, py_fin + 0.36)], segments=6, center_b=kit.g2b(px, 0.0, pz), mat_idx=M["brass"])


def _sample_paving_y(x: float, z: float, zones: list[dict], default_y: float = 5.20) -> float:
    hits = [pz["y"] for pz in zones if "polygon" in pz and _point_in_poly(x, z, pz["polygon"])]
    return max(hits) if hits else default_y


def build_city_architecture(spec: dict):
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    mat_names = [
        "mat_plaza_flagstone",    # 0
        "mat_v2_market_cobble",   # 1
        "mat_v2_terrace_slate",   # 2
        "mat_ashlar",             # 3
        "mat_stone_plinth",       # 4
        "mat_stone_coping",       # 5
        "mat_oak_timber",         # 6
        "mat_wrought_iron",       # 7
        "mat_brass",              # 8
        "mat_maro_banner",        # 9
        "mat_v2_alpine_terrain",  # 10
        "mat_lantern_glass",      # 11
        "mat_roof_civic_indigo",  # 12
    ]
    M = {
        "flagstone": 0, "cobble": 1, "slate": 2, "ashlar": 3, "plinth": 4,
        "coping": 5, "oak": 6, "iron": 7, "brass": 8, "banner": 9,
        "soil": 10, "lantern": 11, "roof": 12,
    }
    style_to_mat = {
        "plaza_flagstone": M["flagstone"],
        "promenade_cobble": M["cobble"],
        "market_cobble": M["cobble"],
        "terrace_slate": M["slate"],
    }

    zones = spec["paving_zones"]
    # 1. POLYGON-EXTRUDED CIRCULAR & TERRACED PAVING SLABS
    for pz in zones:
        mi = style_to_mat.get(pz.get("style", "plaza_flagstone"), M["flagstone"])
        y_top = pz["y"] + (0.015 if pz["id"] == "central_compass_plaza" else 0.0)
        y_bot = -2.2 if pz["y"] <= 5.5 else (pz["y"] - 4.2)
        _extrude_poly_slab(bm, pz["polygon"], y_bot, y_top, mi, M["ashlar"])

    # Central Astrolabe Compass Plaza flush inlaid golden compass rings (+0.016m -> ZERO snag!)
    kit.add_bm_ring_beveled(bm, 6.2, 5.55, 0.014, bevel=0.0, segments=40, center_b=kit.g2b(0.0, 5.222, 0.0), mat_idx=M["coping"], vcol_rgb=(0.94, 0.90, 0.84))
    kit.add_bm_ring_beveled(bm, 6.32, 6.18, 0.018, bevel=0.0, segments=40, center_b=kit.g2b(0.0, 5.224, 0.0), mat_idx=M["brass"])
    kit.add_bm_ring_beveled(bm, 11.4, 10.9, 0.012, bevel=0.0, segments=48, center_b=kit.g2b(0.0, 5.221, 0.0), mat_idx=M["coping"], vcol_rgb=(0.92, 0.88, 0.82))

    # 1B. BRIGHT CREAM-FLAGSTONE RADIAL & RING STREET RIBBONS (+0.022m flush — unmistakable ref_10 circular web!)
    stairs_list = spec.get("stairs", [])
    for rd in spec.get("roads", []):
        rpts = list(rd.get("points", []))
        if rd.get("closed") and len(rpts) >= 3:
            rpts.append(rpts[0])
        rw = max(2.6, rd.get("width", 5.2) * 0.68)
        for i in range(len(rpts) - 1):
            x0, z0 = rpts[i]
            x1, z1 = rpts[i + 1]
            dx, dz = x1 - x0, z1 - z0
            seg_len = math.hypot(dx, dz)
            if seg_len < 0.4:
                continue
            n_sub = max(1, int(math.ceil(seg_len / 5.5)))
            ang_b = math.atan2(-dz, dx)
            for s in range(n_sub):
                u0, u1 = s / float(n_sub), (s + 1) / float(n_sub)
                um = 0.5 * (u0 + u1)
                mx, mz = x0 + dx * um, z0 + dz * um
                if math.hypot(mx, mz) > 64.5:
                    continue
                if any(_dist_to_polyline(mx, mz, [[st["x_bot"], st["z_bot"]], [st["x_top"], st["z_top"]]]) < st["width"] * 0.55 for st in stairs_list):
                    continue
                y_s0 = _sample_paving_y(x0 + dx * u0, z0 + dz * u0, zones, -99.0)
                y_s1 = _sample_paving_y(x0 + dx * u1, z0 + dz * u1, zones, -99.0)
                if y_s0 < 2.0 or abs(y_s0 - y_s1) > 0.25:
                    continue
                sub_l = seg_len / n_sub + 0.35
                _oriented_box_g(bm, mx, y_s0 + 0.011, mz, sub_l, 0.022, rw, ang_b, mat_idx=M["flagstone"], vcol=(1.0, 0.98, 0.93))
                # Subtle bright limestone edge curb strips framing each street
                ux, uz = dx / seg_len, dz / seg_len
                nx, nz = -uz, ux
                for side in (-1.0, 1.0):
                    cx_e = mx + nx * side * (rw * 0.5 + 0.14)
                    cz_e = mz + nz * side * (rw * 0.5 + 0.14)
                    _oriented_box_g(bm, cx_e, y_s0 + 0.015, cz_e, sub_l, 0.030, 0.28, ang_b, mat_idx=M["coping"], vcol=(0.94, 0.91, 0.85))

    # 2. CIRCULAR STONE CURTAIN WALLS & 12 CONICAL-ROOFED BASTION TOWERS
    for wl in spec["city_walls"]:
        pts = wl["points"]
        for i in range(len(pts) - 1):
            mx, mz = 0.5 * (pts[i][0] + pts[i + 1][0]), 0.5 * (pts[i][1] + pts[i + 1][1])
            y_surf = _sample_paving_y(mx * 0.94, mz * 0.94, zones, wl["y_base"])
            _add_polyline_wall(bm, [pts[i], pts[i + 1]], y_surf - 5.5, y_surf + 3.6, 1.65, M, battlement=True)

    # Authentic ref_10 flat-topped crenellated stone bastion watchtowers (NO giant blue cones stealing Sanctuary hierarchy!)
    for tw in spec["wall_towers"]:
        tx, tz = tw["x"], tw["z"]
        y_surf = _sample_paving_y(tx * 0.92, tz * 0.92, zones, 5.20)
        r_t = max(2.1, tw.get("radius", 1.75) + 0.35)
        kit.add_bm_lathe(bm, [(r_t * 1.12, y_surf - 5.5), (r_t * 1.02, y_surf + 0.5), (r_t * 0.96, y_surf + 4.9)], segments=10, center_b=kit.g2b(tx, 0.0, tz), mat_idx=M["ashlar"], smooth=False, vcol_rgb=(0.88, 0.84, 0.78))
        kit.add_bm_lathe(bm, [(r_t * 1.10, y_surf + 4.85), (r_t * 1.14, y_surf + 5.30), (0.05, y_surf + 5.30)], segments=10, center_b=kit.g2b(tx, 0.0, tz), mat_idx=M["coping"], smooth=False, vcol_rgb=(0.95, 0.91, 0.85))
        for mi in range(6):
            ma = 2.0 * math.pi * mi / 6.0
            mx = tx + (r_t * 0.92) * math.cos(ma)
            mz = tz + (r_t * 0.92) * math.sin(ma)
            _oriented_box_g(bm, mx, y_surf + 5.72, mz, 0.85, 0.82, 0.52, -ma + math.pi * 0.5, mat_idx=M["ashlar"], vcol=(0.91, 0.87, 0.81))

    # 3. INTERIOR TERRACE RETAINING WALLS (pilastered limestone arches + golden frieze) & PLAZA BALUSTRADE
    for tw in spec.get("terrace_walls", []):
        is_plaza = "plaza" in tw["id"]
        is_citadel = "citadel" in tw["id"]
        yb = tw["y_base"]
        yt = yb + tw["height"]
        _add_polyline_wall(bm, tw["points"], yb - 0.25, yt, 0.62 if is_plaza else 1.15, M, battlement=is_citadel, pilasters=not is_plaza)

    # 4. ORIENTED TWIN-TOWER ARCHED CITY GATES
    for lm in spec["landmarks"]:
        if lm.get("kind") == "gate":
            _add_oriented_gatehouse(bm, lm, M)

    # 5. TWO TRUE ARCHED STONE RIVER BRIDGES
    for br in spec["bridges"]:
        _add_arched_bridge(bm, br, M)

    # 6. ALL RADIAL & RING STEPPED STAIRCASES
    for st in spec["stairs"]:
        _add_oriented_stair(bm, st, M)

    # 7. TIMBER HARBOR DOCK + STONE JETTY STAIRS CONNECTING DOCK TO SHORE + SE OVERLOOK BALCONY PARAPET!
    for dk in spec["docks"]:
        _box_g(bm, dk["x0"], dk["x1"], dk["y"] - 0.22, dk["y"], dk["z0"], dk["z1"], mat_idx=M["oak"], vcol=(0.90, 0.84, 0.76))
        # Connected stone shore causeway & stepped landing tying dock back into South Harbor cliff!
        _box_g(bm, dk["x0"] + 1.4, dk["x1"] - 1.4, -2.0, dk["y"], dk["z0"] - 7.5, dk["z0"] + 0.4, mat_idx=M["ashlar"], vcol=(0.86, 0.82, 0.76))
        for si in range(6):
            sy = dk["y"] + 0.55 * (si + 1)
            sz = dk["z0"] - 1.5 - si * 1.0
            _box_g(bm, dk["x0"] + 1.8, dk["x1"] - 1.8, dk["y"] - 0.5, sy, sz - 1.05, sz + 0.05, mat_idx=M["flagstone"], vcol=(0.94, 0.90, 0.84))
        for px in (dk["x0"] + 0.35, 0.5 * (dk["x0"] + dk["x1"]), dk["x1"] - 0.35):
            for pz in (dk["z0"] + 0.35, dk["z1"] - 0.35):
                kit.add_bm_lathe(bm, [(0.20, -2.40), (0.16, dk["y"] + 0.85)], segments=8, center_b=kit.g2b(px, 0.0, pz), mat_idx=M["oak"], smooth=True)
                kit.add_bm_lathe(bm, [(0.14, dk["y"] + 0.85), (0.02, dk["y"] + 1.00)], segments=6, center_b=kit.g2b(px, 0.0, pz), mat_idx=M["brass"])
        _box_g(bm, dk["x0"] + 0.5, dk["x0"] + 1.4, dk["y"], dk["y"] + 0.78, dk["z0"] + 0.9, dk["z0"] + 1.8, mat_idx=M["oak"], vcol=(0.86, 0.78, 0.66))

    # Stone overlook balustrade rim framing the SE Cliff Overlook Terrace & recessed stone culvert piers flanking SE Waterfall!
    _add_polyline_wall(bm, [[55.5, 42.5], [64.0, 51.0], [58.0, 61.5], [47.5, 58.0]], 2.35, 3.55, 0.62, M, battlement=False)
    se_ang_b = math.atan2(-13.5, 4.0) + math.pi * 0.5
    for side in (-1.0, 1.0):
        px = 41.5 + side * 5.2 * (13.5 / 14.08)
        pz = 63.5 - side * 5.2 * (4.0 / 14.08)
        _oriented_box_g(bm, px, 2.75, pz, 1.35, 5.5, 2.6, se_ang_b, mat_idx=M["ashlar"], vcol=(0.86, 0.82, 0.77))
        _oriented_box_g(bm, px, 5.58, pz, 1.55, 0.24, 2.8, se_ang_b, mat_idx=M["coping"], vcol=(0.94, 0.90, 0.84))

    # 8. FRAMED RAISED STONE SOIL GARDEN BEDS (Zone B — 100% separated from paving!)
    for bed in spec["garden_beds"]:
        x0, x1, z0, z1, by = bed["x0"], bed["x1"], bed["z0"], bed["z1"], bed["y"]
        curb_h = 0.38
        _box_g(bm, x0, x1, by, by + curb_h, z0, z0 + 0.34, mat_idx=M["coping"], vcol=(0.92, 0.88, 0.82))
        _box_g(bm, x0, x1, by, by + curb_h, z1 - 0.34, z1, mat_idx=M["coping"], vcol=(0.92, 0.88, 0.82))
        _box_g(bm, x0, x0 + 0.34, by, by + curb_h, z0, z1, mat_idx=M["coping"], vcol=(0.92, 0.88, 0.82))
        _box_g(bm, x1 - 0.34, x1, by, by + curb_h, z0, z1, mat_idx=M["coping"], vcol=(0.92, 0.88, 0.82))
        tmp_g = bmesh.new()
        kit.ensure_vcol_layer(tmp_g, name="Col", default=(0.0, 1.0, 0.0, 0.0))
        _box_g(tmp_g, x0 + 0.30, x1 - 0.30, by + 0.05, by + curb_h - 0.04, z0 + 0.30, z1 - 0.30, mat_idx=0, vcol=(0.0, 1.0, 0.0))
        kit.merge_tmp_bm(bm, tmp_g, mat_idx=M["soil"])

    # 9. CURVED-ARM EUROPEAN STREET LANTERNS AROUND PLAZA & RADIAL AVENUES (16 lamps)
    for ang_deg in (-95, -42, 22, 82, 142, -154):
        rad = math.radians(ang_deg)
        lx, lz = 11.4 * math.cos(rad), 11.4 * math.sin(rad)
        ly = 5.20
        _box_g(bm, lx - 0.20, lx + 0.20, ly, ly + 0.30, lz - 0.20, lz + 0.20, mat_idx=M["ashlar"], vcol=(0.86, 0.82, 0.76))
        kit.add_bm_lathe(bm, [(0.12, ly + 0.28), (0.08, ly + 0.60), (0.05, ly + 3.25)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=M["iron"], smooth=True)
        kit.add_bm_lathe(bm, [(0.02, ly + 3.55), (0.18, ly + 3.38)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=M["brass"])
        kit.add_bm_lathe(bm, [(0.11, ly + 3.00), (0.15, ly + 3.38)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=M["lantern"])

    bm.normal_update()
    kit.apply_world_box_uv(bm, scale_m=2.0, skip_mat_indices={M["banner"], M["flagstone"], M["cobble"], M["slate"]})
    kit.apply_world_box_uv(bm, scale_m=1.45, skip_mat_indices={i for i in range(len(mat_names)) if i != M["flagstone"]})
    kit.apply_world_box_uv(bm, scale_m=1.18, skip_mat_indices={i for i in range(len(mat_names)) if i != M["cobble"]})
    kit.apply_world_box_uv(bm, scale_m=1.65, skip_mat_indices={i for i in range(len(mat_names)) if i != M["slate"]})

    obj = kit.finalize_mesh_object(
        "MaroV2CityArch", bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=None,
        preserve_existing_uv=True, ground_ao_height=None, recalc_normals=False,
    )
    _export_single(obj, "maro_v2_city_arch.glb")


def _signed_dist_poly(x: float, z: float, poly: list[list[float]]) -> float:
    d = _dist_to_polyline(x, z, poly + [poly[0]])
    return -d if _point_in_poly(x, z, poly) else d


def _bridge_corridor_clamp(gx: float, gz: float, spec: dict) -> tuple[float | None, float]:
    """Return (max_allowed_y, blend_weight) so terrain NEVER pokes through any bridge deck or gate archway."""
    best_cap: float | None = None
    best_w = 0.0
    for br in spec.get("bridges", []):
        x0, z0, x1, z1 = br["x0"], br["z0"], br["x1"], br["z1"]
        y0, y1 = br.get("y0", br["y"]), br.get("y1", br["y"])
        dx, dz = x1 - x0, z1 - z0
        run = max(1.0, math.hypot(dx, dz))
        ux, uz = dx / run, dz / run
        along = (gx - x0) * ux + (gz - z0) * uz
        if -5.0 <= along <= run + 5.0:
            t_clamped = max(0.0, min(1.0, along / run))
            deck_y = y0 + (y1 - y0) * t_clamped
            lat = abs((gx - x0) * (-uz) + (gz - z0) * ux)
            hw = br.get("width", 7.4) * 0.5 + 1.8
            if lat < hw + 3.6:
                end_fade = 1.0
                if along < 0.0:
                    end_fade = max(0.0, 1.0 - (-along) / 5.0)
                elif along > run:
                    end_fade = max(0.0, 1.0 - (along - run) / 5.0)
                lat_t = max(0.0, min(1.0, (lat - hw) / 3.6))
                lat_w = 1.0 - (lat_t * lat_t * (3.0 - 2.0 * lat_t))
                w = lat_w * end_fade
                cap = deck_y - 1.65
                if w > best_w:
                    best_w = w
                    best_cap = cap
    # Also keep East Valley Gate archway threshold cleanly below Y_TOWN=5.20
    de = math.hypot(gx - 65.5, gz - 4.6)
    if de < 7.5:
        t_e = max(0.0, min(1.0, (de - 4.0) / 3.5))
        w_e = 1.0 - (t_e * t_e * (3.0 - 2.0 * t_e))
        if w_e > best_w:
            best_w = w_e
            best_cap = 4.55
    return best_cap, best_w


def eval_circular_valley_height(gx: float, gz: float, spec: dict) -> tuple[float, tuple[float, float, float, float]]:
    river_poly = spec["river_polygon"]
    zones = spec["paving_zones"]

    # 1. Keep circular city slabs cleanly clear beneath stone foundations (ZERO grass poke-through!)
    for pz in zones:
        if "polygon" in pz and _point_in_poly(gx, gz, pz["polygon"]):
            sub_y = -2.55 if pz["y"] <= 4.0 else (pz["y"] - 1.55)
            return sub_y, (0.0, 1.0, 0.0, 0.0)

    # 2. Compute base lush alpine hillside height first, then carve smooth SDF river gorge (ZERO jagged shoreline!)
    if gx < -82.0 and -48.0 <= gz <= 62.0:
        d_w = max(0.0, -86.0 - gx)
        gy_w = 5.10 + 0.12 * d_w + 1.8 * math.sin(gz * 0.04) * min(1.0, d_w / 18.0)
        t_n = max(0.0, min(1.0, (-22.0 - gz) / 26.0))
        t_n = t_n * t_n * (3.0 - 2.0 * t_n)
        land_y = gy_w * (1.0 - t_n) + (18.2 + 0.09 * d_w) * t_n
    elif gz > 74.0 and gx < 120.0:
        df = math.hypot(gx + 44.0, gz - 86.0)
        if df < 24.0:
            land_y = 3.10 + 0.08 * max(0.0, df - 14.0)
        else:
            dz_s = max(0.0, gz - 92.0)
            land_y = 2.4 + 0.14 * dz_s + 2.4 * math.sin(gx * 0.028) * min(1.0, dz_s / 20.0)
    else:
        r = math.hypot(gx, gz)
        dist_out = max(0.0, r - 64.0)
        north_rise = max(0.0, -56.0 - gz)
        far_mtn = max(0.0, (math.hypot(gx * 0.70, max(0.0, -96.0 - gz)) - 38.0) / 120.0)
        land_y = 5.4 + 0.12 * min(dist_out, 75.0) + 0.08 * max(0.0, dist_out - 75.0) + 0.11 * north_rise
        t_nw_x = max(0.0, min(1.0, (-48.0 - gx) / 28.0))
        t_nw_z = max(0.0, min(1.0, (-46.0 - gz) / 18.0))
        t_nw = (t_nw_x * t_nw_x * (3.0 - 2.0 * t_nw_x)) * (t_nw_z * t_nw_z * (3.0 - 2.0 * t_nw_z))
        land_y = land_y * (1.0 - t_nw) + max(land_y, 18.5 + 0.08 * max(0.0, -56.0 - gz)) * t_nw
        land_y += 22.0 * (far_mtn ** 1.35) * (0.62 + 0.38 * math.sin(gx * 0.024 + 0.6) * math.cos(gz * 0.018))
        land_y += 2.6 * math.sin(gx * 0.036 + 0.5) * math.cos(gz * 0.032) * min(1.0, dist_out / 26.0)

    # Apply smooth bridge & gate archway terrain depression BEFORE river blend so grass NEVER pokes through bridges!
    b_cap, b_w = _bridge_corridor_clamp(gx, gz, spec)
    if b_cap is not None and b_w > 0.0 and land_y > b_cap:
        land_y = land_y * (1.0 - b_w) + b_cap * b_w

    # Smooth signed-distance carve for river + NW/SE waterfall plunge basins!
    sd_r = _signed_dist_poly(gx, gz, river_poly)
    sd_nw = math.hypot(gx + 75.5, gz + 41.0) - 11.5
    sd_se = math.hypot(gx - 44.5, gz - 71.5) - 10.5
    sd = min(sd_r, sd_nw, sd_se)
    if sd < 0.0:
        return -2.55, (0.0, 0.0, 0.0, 1.0)
    if sd < 5.5:
        t = max(0.0, min(1.0, sd / 5.5))
        ts = t * t * (3.0 - 2.0 * t)
        gy = -2.55 * (1.0 - ts) + land_y * ts
        rock_w = max(0.0, min(0.85, 4.0 * ts * (1.0 - ts) * 1.1))
        sand_w = max(0.0, (1.0 - ts) * 0.65)
        grass_w = max(0.05, 1.0 - rock_w - sand_w)
        return gy, (0.0, grass_w, rock_w, sand_w)

    nw_stream = spec["upper_streams"][0]["points"]
    if gz < -52.0:
        ds = _dist_to_polyline(gx, gz, nw_stream)
        if ds < 5.5:
            return 16.5, (0.0, 0.20, 0.20, 0.60)

    return land_y, (0.0, 0.96, 0.04, 0.0)


def _assert_bridge_terrain_clearance(spec: dict) -> None:
    violations: list[str] = []
    for br in spec.get("bridges", []):
        x0, z0, x1, z1 = br["x0"], br["z0"], br["x1"], br["z1"]
        y0, y1 = br.get("y0", br["y"]), br.get("y1", br["y"])
        dx, dz = x1 - x0, z1 - z0
        run = max(1.0, math.hypot(dx, dz))
        ux, uz = dx / run, dz / run
        hw = br.get("width", 7.4) * 0.5
        for iu in range(31):
            t = iu / 30.0
            cx, cz = x0 + dx * t, z0 + dz * t
            deck_y = y0 + (y1 - y0) * t
            for il in range(7):
                lat = ((il / 6.0) * 2.0 - 1.0) * hw
                gx, gz = cx + (-uz) * lat, cz + ux * lat
                gy, _ = eval_circular_valley_height(gx, gz, spec)
                if gy > deck_y - 0.50:
                    violations.append(f"{br['id']} t={t:.2f} ({gx:.1f},{gz:.1f}) terrain_y={gy:.2f} deck_y={deck_y:.2f}")
                    break
            if violations:
                break
    if violations:
        raise SystemExit(f"BRIDGE_TERRAIN_CLEARANCE FAILED: {violations[0]}")
    print("[BRIDGE_TERRAIN_CLEARANCE OK] 0 terrain poke-through across all bridges & gate thresholds")


def build_city_landscape_and_river(spec: dict):
    _assert_bridge_terrain_clearance(spec)
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(0.0, 1.0, 0.0, 0.0))
    uv0 = bm.loops.layers.uv.new("UVMap")

    mat_names = ["mat_v2_alpine_terrain", "mat_cliff_rock", "mat_waterfall_cascade"]
    M = {"terrain": 0, "cliff": 1, "waterfall": 2}

    # Non-uniform clustered terrain grid (~2.1m fine shoreline precision around town & river!)
    def _clustered_coords(lo: float, hi: float, focus_lo: float, focus_hi: float, n_lo: int, n_mid: int, n_hi: int) -> list[float]:
        xs = [lo + (focus_lo - lo) * i / n_lo for i in range(n_lo)]
        xs += [focus_lo + (focus_hi - focus_lo) * i / n_mid for i in range(n_mid)]
        xs += [focus_hi + (hi - focus_hi) * i / n_hi for i in range(n_hi + 1)]
        return xs

    xs_t = _clustered_coords(-230.0, 230.0, -110.0, 110.0, 10, 86, 10)
    zs_t = _clustered_coords(-230.0, 160.0, -95.0, 112.0, 10, 84, 8)
    nx_t, nz_t = len(xs_t) - 1, len(zs_t) - 1
    t_bm = bmesh.new()
    col_t = kit.ensure_vcol_layer(t_bm, name="Col", default=(0.0, 1.0, 0.0, 0.0))
    grid = [[None] * (nz_t + 1) for _ in range(nx_t + 1)]
    for ix, gx in enumerate(xs_t):
        for iz, gz in enumerate(zs_t):
            gy, sp = eval_circular_valley_height(gx, gz, spec)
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
    dst_col = kit.ensure_vcol_layer(bm, name="Col", default=(0.0, 1.0, 0.0, 0.0))
    vmap = {v: bm.verts.new(v.co) for v in t_bm.verts}
    for f in t_bm.faces:
        nf = bm.faces.new([vmap[v] for v in f.verts])
        nf.material_index = M["terrain"]
        nf.smooth = True
        for sl, dl in zip(f.loops, nf.loops):
            dl[dst_col] = sl[col_t]
    t_bm.free()

    # Stratified Limestone Cliffs framing NW Waterfall Gorge & SE Harbor Bluff (clear of both bridges!)
    cliffs = [
        (-86.0, -56.0, 12.5, 10.5, 22.0, 1.1),
        (-64.0, -58.0, 11.5,  9.5, 21.0, 2.2),
        (-92.0, -28.0, 10.0, 12.0, 16.0, 3.3),
        ( 32.0,  66.0,  9.0,  6.5,  7.2, 4.4),
        ( 56.0,  64.0,  9.5,  7.0,  7.8, 5.5),
        ( 76.0,  52.0, 11.5,  9.0, 11.0, 6.6),
    ]
    for cx, cz, rx, rz, ph, sd in cliffs:
        tmp_c = bmesh.new()
        kit.ensure_vcol_layer(tmp_c, name="Col", default=(0.0, 0.10, 0.90, 0.0))
        n_s = 12
        rings = []
        for ri, (zh, rs) in enumerate([(0.0, 1.08), (ph * 0.28, 0.96), (ph * 0.60, 0.84), (ph * 0.88, 0.70), (ph, 0.54)]):
            rv = []
            for k in range(n_s):
                ang = 2 * math.pi * k / n_s
                jit = 1.0 + 0.13 * math.sin(k * 2.2 + ri * 1.4 + sd)
                rv.append(tmp_c.verts.new(kit.g2b(cx + rx * rs * jit * math.cos(ang), zh - 2.6, cz + rz * rs * jit * math.sin(ang))))
            rings.append(rv)
        for ri in range(len(rings) - 1):
            for k in range(n_s):
                kn = (k + 1) % n_s
                f = tmp_c.faces.new([rings[ri][k], rings[ri][kn], rings[ri + 1][kn], rings[ri + 1][k]])
                f.smooth = False
        tmp_c.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(tmp_c, faces=tmp_c.faces)
        kit.merge_tmp_bm(bm, tmp_c, mat_idx=M["cliff"])

    # TWIN ANIMATED CASCADING WATERFALL CHUTES + BOILING PLUNGE FOAM RINGS!
    # Shader contract: COLOR.b = 0.0 -> cascading curtain; COLOR.b = 1.0 -> circular plunge foam pool!
    for wf in spec["waterfalls"]:
        xt, zt, yt = wf["x_top"], wf["z_top"], wf["y_top"] + 0.15
        xb, zb, yb = wf["x_bot"], wf["z_bot"], wf["y_bot"]
        width = wf.get("width", 10.5) * 1.18
        pool_r = wf.get("pool_r", 9.0)
        dx, dz = xb - xt, zb - zt
        run = max(1.0, math.hypot(dx, dz))
        fx, fz = dx / run, dz / run
        rx, rz = -fz, fx

        tmp_w = bmesh.new()
        uv_w = tmp_w.loops.layers.uv.new("UVMap")
        col_w = kit.ensure_vcol_layer(tmp_w, name="Col", default=(0.0, 0.0, 0.0, 1.0))
        n_u, n_v = 8, 12
        wgrid = []
        for iv in range(n_v + 1):
            s = iv / float(n_v)
            along = (run * 0.55) * (s ** 0.72) + 2.4 * s
            local_y = yt - (yt - (yb - 0.35)) * (s ** 1.42)
            row = []
            for iu in range(n_u + 1):
                u = iu / float(n_u)
                lat = (u - 0.5) * width * (0.88 + 0.32 * s)
                bulge = 0.85 * math.sin(u * math.pi)
                gx = xt + fx * (along + bulge) + rx * lat
                gz = zt + fz * (along + bulge) + rz * lat
                # UV.y = 0 at top lip -> 1 at plunge bottom (matches maro_waterfall_cascade.gdshader!)
                row.append((tmp_w.verts.new(kit.g2b(gx, local_y, gz)), u, s))
            wgrid.append(row)
        for iv in range(n_v):
            for iu in range(n_u):
                a00, u00, v00 = wgrid[iv][iu]
                a10, u10, v10 = wgrid[iv][iu + 1]
                a11, u11, v11 = wgrid[iv + 1][iu + 1]
                a01, u01, v01 = wgrid[iv + 1][iu]
                fw = tmp_w.faces.new([a00, a10, a11, a01])
                fw.smooth = True
                for lp, uv in zip(fw.loops, [(u00, v00), (u10, v10), (u11, v11), (u01, v01)]):
                    lp[uv_w].uv = uv
                    lp[col_w] = (0.0, 0.0, 0.0, 1.0)
        # Boiling circular plunge pool foam disc right at water surface (COLOR.b = 1.0!)
        px_c = xt + fx * (run * 0.55 + 2.4)
        pz_c = zt + fz * (run * 0.55 + 2.4)
        n_disc = 20
        vc = tmp_w.verts.new(kit.g2b(px_c, 0.12, pz_c))
        ring_p = [tmp_w.verts.new(kit.g2b(px_c + pool_r * math.cos(2 * math.pi * k / n_disc), 0.12, pz_c + pool_r * math.sin(2 * math.pi * k / n_disc))) for k in range(n_disc)]
        for k in range(n_disc):
            kn = (k + 1) % n_disc
            a0, a1 = 2 * math.pi * k / n_disc, 2 * math.pi * kn / n_disc
            fp = tmp_w.faces.new([vc, ring_p[kn], ring_p[k]])
            fp.smooth = True
            for lp, uv in zip(fp.loops, [(0.5, 0.5), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0))]):
                lp[uv_w].uv = uv
                lp[col_w] = (0.0, 0.0, 1.0, 1.0)
        wf_vmap = {v: bm.verts.new(v.co) for v in tmp_w.verts}
        for fw in tmp_w.faces:
            nf = bm.faces.new([wf_vmap[v] for v in fw.verts])
            nf.material_index = M["waterfall"]
            nf.smooth = True
            for sl, dl in zip(fw.loops, nf.loops):
                dl[uv0].uv = sl[uv_w].uv
                dl[dst_col] = sl[col_w]
        tmp_w.free()

    # Flowing NW Highland Creek water ribbon leading smoothly from the northern alpine plateau right into NW Waterfall lip!
    nw_pts = spec["upper_streams"][0]["points"]
    if len(nw_pts) >= 2:
        tmp_s = bmesh.new()
        uv_s = tmp_s.loops.layers.uv.new("UVMap")
        col_s = kit.ensure_vcol_layer(tmp_s, name="Col", default=(0.0, 0.0, 0.0, 1.0))
        s_rows = []
        hw_s = 4.6
        for i, (px, pz) in enumerate(nw_pts):
            if i < len(nw_pts) - 1:
                dx, dz = nw_pts[i + 1][0] - px, nw_pts[i + 1][1] - pz
            else:
                dx, dz = px - nw_pts[i - 1][0], pz - nw_pts[i - 1][1]
            l = max(1e-3, math.hypot(dx, dz))
            rx, rz = -dz / l, dx / l
            vy = 18.6 - 0.6 * (i / max(1, len(nw_pts) - 1))
            vL = tmp_s.verts.new(kit.g2b(px - rx * hw_s, vy, pz - rz * hw_s))
            vR = tmp_s.verts.new(kit.g2b(px + rx * hw_s, vy, pz + rz * hw_s))
            s_rows.append((vL, vR, i / float(len(nw_pts) - 1)))
        for i in range(len(s_rows) - 1):
            a0, b0, t0 = s_rows[i]
            a1, b1, t1 = s_rows[i + 1]
            fs = tmp_s.faces.new([a0, b0, b1, a1])
            fs.smooth = True
            for lp, uv in zip(fs.loops, [(0.0, t0), (1.0, t0), (1.0, t1), (0.0, t1)]):
                lp[uv_s].uv = uv
                lp[col_s] = (0.0, 0.0, 0.0, 1.0)
        sv_map = {v: bm.verts.new(v.co) for v in tmp_s.verts}
        for fs in tmp_s.faces:
            nf = bm.faces.new([sv_map[v] for v in fs.verts])
            nf.material_index = M["waterfall"]
            nf.smooth = True
            for sl, dl in zip(fs.loops, nf.loops):
                dl[uv0].uv = sl[uv_s].uv
                dl[dst_col] = sl[col_s]
        tmp_s.free()

    bm.normal_update()
    kit.apply_world_box_uv(bm, scale_m=4.0, skip_mat_indices={M["waterfall"]})
    obj = kit.finalize_mesh_object(
        "MaroV2CityLandscape", bm, mat_names,
        smooth_sharp_angle_deg=48.0, box_uv_scale=None,
        preserve_existing_uv=True, ground_ao_height=None, recalc_normals=False,
    )
    _export_single(obj, "maro_v2_city_landscape.glb")

    # ISOLATED SWEEPING RIVER WATER SURFACE (y = 0.00m) for Real-Time Planar Mirror Reflections!
    kit.reset_scene()
    rbm = bmesh.new()
    kit.ensure_vcol_layer(rbm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    nx_w, nz_w = 38, 34
    wgrid = [[rbm.verts.new(kit.g2b(-115.0 + 250.0 * ix / nx_w, 0.000, -56.0 + 170.0 * iz / nz_w)) for iz in range(nz_w + 1)] for ix in range(nx_w + 1)]
    for ix in range(nx_w):
        for iz in range(nz_w):
            f = rbm.faces.new([wgrid[ix][iz], wgrid[ix][iz + 1], wgrid[ix + 1][iz + 1], wgrid[ix + 1][iz]])
            f.smooth = True
    rbm.normal_update()
    for f in rbm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    wobj = kit.finalize_mesh_object("MaroV2CityRiver", rbm, ["mat_river_water"], smooth_sharp_angle_deg=None, box_uv_scale=4.5, ground_ao_height=None, recalc_normals=False)
    _export_single(wobj, "maro_v2_city_river.glb")


def main():
    arch_only = "--arch-only" in sys.argv
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    build_city_architecture(spec)
    build_city_landscape_and_river(spec)
    if not arch_only:
        build_baroque_sanctuary()
        build_live_fountain(spec)
        build_calm_planter()
        # Warm ref_10 terracotta/amber village roofs so the royal-blue Great Bell Sanctuary & Guild Hall stand out as unique royal landmarks!
        build_sculpted_hero(V3_KIT / "maro_cottage_a.glb", "maro_v2_house_1f_a.glb", "mat_sculpted_v2_1fa", 180.0, (6.6, 7.6, 5.4), strip_skirt=True, color_mode="warm_terracotta_roof")
        build_sculpted_hero(V3_KIT / "maro_shop_b.glb", "maro_v2_house_1f_b.glb", "mat_sculpted_v2_1fb", 180.0, (7.0, 7.8, 5.8), strip_skirt=True, color_mode="warm_terracotta_roof")
        build_sculpted_hero(SK_V1 / "maro_townhouse_2f/raw/model.glb", "maro_v2_house_2f_a.glb", "mat_sculpted_v2_2fa", -135.0, (7.6, 11.2, 6.2), strip_skirt=False, color_mode="warm_terracotta_roof")
        build_sculpted_hero(SK_V1 / "maro_hearth_inn_2f/raw/model.glb", "maro_v2_house_2f_b.glb", "mat_sculpted_v2_2fb", -135.0, (8.2, 11.6, 6.6), strip_skirt=False, color_mode="none")
        build_sculpted_hero(SK_V1 / "linde_porcelain_cottage/raw/model.glb", "maro_v2_house_2f_c.glb", "mat_sculpted_v2_2fc", -135.0, (7.2, 10.8, 6.0), strip_skirt=False, color_mode="warm_terracotta_roof")
        build_sculpted_hero(SK_V1 / "maro_townhouse_2f/raw/model.glb", "maro_v2_guild_hall.glb", "mat_sculpted_v2_guild", -135.0, (11.0, 14.5, 8.6), strip_skirt=False, color_mode="none")
        build_sculpted_hero(SK_V1 / "maro_market_stall/raw/model.glb", "maro_v2_stall_red.glb", "mat_sculpted_v2_stall_red", -135.0, (3.8, 2.9, 2.3), strip_skirt=False, color_mode="none")
        build_sculpted_hero(SK_V1 / "maro_market_stall/raw/model.glb", "maro_v2_stall_blue.glb", "mat_sculpted_v2_stall_blue", -135.0, (3.8, 2.9, 2.3), strip_skirt=False, color_mode="blue_stripe_stall")
    print("[V2.4 CIRCULAR 6-DISTRICT BUILD COMPLETE]", flush=True)


if __name__ == "__main__":
    main()
