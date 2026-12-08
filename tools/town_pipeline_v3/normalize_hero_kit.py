#!/usr/bin/env python3
"""Normalize Plate 4 Hero Kit raw Tripo/Meshy GLBs into Godot 4.7 game-ready assets.

Pipeline per piece:
  1. Orient hero facade strictly to glTF -Z (+Y up, transforms applied scale=1).
  2. Clean AI artifacts (base plates < 0.02 m, H5a X-end planarize/cap at +-5.000 m,
     H7 foliage/grass-skirt + spindly-twig strip + Data-Transfer spherical-normal
     multi-lobed rounded alpha-card canopy spanning y = 3.60..9.00 m).
  3. Normalize to canonical [W, H, D] metres with min_y = 0.0 and XZ centered at (0, 0).
  4. Export external 1024x1024 VRAM-ready albedo PNG + plain GLB (ZERO embedded images,
     ZERO colliders, ZERO forbidden glTF extensions, <= 2.8 MiB).
  5. Generate $0 terracotta roof variant for H3 via roof-UV-masked PIL HSV remap.
  6. Write <piece>.env.json sidecars and deterministic .glb.import / .png.import files.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path

WORKTREE_ROOT = Path(__file__).resolve().parents[2]
HERO_OUT_DIR = WORKTREE_ROOT / "game-client/assets/models/env/maro-bell-v3/hero"
LEAVES_EMERALD_REL = "../textures/maro_v3_genshin_leaves_emerald.png"
LEAVES_EMERALD_ABS = WORKTREE_ROOT / "game-client/assets/models/env/maro-bell-v3/textures/maro_v3_genshin_leaves_emerald.png"
AUDIT_SCRIPT = WORKTREE_ROOT / ".agents/skills/godot-asset-integration/scripts/audit_godot_imports.py"
MAX_GLB_BYTES = int(2.8 * 1024 * 1024)


@dataclass(frozen=True)
class HeroPieceSpec:
    piece_id: str
    out_stem: str
    raw_path: str
    canon_whd: tuple[float, float, float]
    rot_z_deg: float | None
    max_tris: int
    tier: str
    kind: str = "building"  # building | wall | cliff | tree


HERO_SPECS: dict[str, HeroPieceSpec] = {
    "h1_sanctuary": HeroPieceSpec(
        piece_id="h1_sanctuary",
        out_stem="hero_maro_bell_sanctuary",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h1_sanctuary/raw/model.glb",
        canon_whd=(15.6, 26.0, 15.0),
        rot_z_deg=90.0 - 29.35,
        max_tris=60_000,
        tier="XLarge",
        kind="building",
    ),
    "h2_cottage_1f": HeroPieceSpec(
        piece_id="h2_cottage_1f",
        out_stem="hero_house_cottage_1f",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h2_cottage_1f/raw/model.glb",
        canon_whd=(6.8, 7.6, 5.6),
        rot_z_deg=90.0 - 37.10,
        max_tris=20_000,
        tier="Med",
        kind="building",
    ),
    "h3_market_2f": HeroPieceSpec(
        piece_id="h3_market_2f",
        out_stem="hero_house_market_2f",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h3_market_2f/raw/model.glb",
        canon_whd=(7.6, 11.2, 6.2),
        rot_z_deg=90.0 - 38.39,
        max_tris=40_000,
        tier="Large",
        kind="building",
    ),
    "h4_guild_2f": HeroPieceSpec(
        piece_id="h4_guild_2f",
        out_stem="hero_house_guild_2f",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h4_guild_2f/raw/model.glb",
        canon_whd=(12.2, 14.5, 13.2),
        rot_z_deg=90.0 - 25.37,
        max_tris=40_000,
        tier="Large",
        kind="building",
    ),
    "h5a_curtain_wall": HeroPieceSpec(
        piece_id="h5a_curtain_wall",
        out_stem="hero_curtain_wall",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h5a_curtain_wall/raw/model.glb",
        canon_whd=(10.0, 7.5, 2.4),
        rot_z_deg=90.0 - 31.46,
        max_tris=20_000,
        tier="Med",
        kind="wall",
    ),
    "h5b_bastion_tower": HeroPieceSpec(
        piece_id="h5b_bastion_tower",
        out_stem="hero_bastion_tower",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h5b_bastion_tower/raw/model.glb",
        canon_whd=(6.8, 13.5, 6.8),
        rot_z_deg=90.0 - 40.33,
        max_tris=20_000,
        tier="Med",
        kind="building",
    ),
    "h6_cliff": HeroPieceSpec(
        piece_id="h6_cliff",
        out_stem="hero_cliff_rock_faceted",
        raw_path="/tmp/maro-v3-hero-raw/meshy/h6_cliff/raw/model.glb",
        canon_whd=(14.0, 12.0, 10.0),
        rot_z_deg=180.0,
        max_tris=20_000,
        tier="Med",
        kind="cliff",
    ),
    "h7_tree_broadleaf": HeroPieceSpec(
        piece_id="h7_tree_broadleaf",
        out_stem="hero_tree_broadleaf",
        raw_path="/tmp/maro-v3-hero-raw/tripo/h7_tree_broadleaf/raw/model.glb",
        canon_whd=(6.8, 9.0, 6.8),
        rot_z_deg=90.0,
        max_tris=12_000,
        tier="Med",
        kind="tree",
    ),
    "res_2f": HeroPieceSpec(
        piece_id="res_2f",
        out_stem="hero_house_res_2f_slate",
        raw_path=str(HERO_OUT_DIR / "hero_house_market_2f.glb"),
        canon_whd=(7.6, 11.2, 6.2),
        rot_z_deg=180.0,
        max_tris=40_000,
        tier="Large",
        kind="res_2f",
    ),
}

DEFAULT_ACTIVE_IDS = [
    "h1_sanctuary",
    "h2_cottage_1f",
    "h3_market_2f",
    "h4_guild_2f",
    "h5a_curtain_wall",
    "h5b_bastion_tower",
    "h6_cliff",
    "h7_tree_broadleaf",
]


def _pack_gltf_to_glb(gltf_path: Path, glb_path: Path, uri_overrides: dict[int, str] | None = None) -> None:
    """Pack GLTF_SEPARATE (.gltf + .bin) into a binary GLB with external image URIs."""
    gltf = json.loads(gltf_path.read_text(encoding="utf-8"))
    bin_uri = gltf["buffers"][0]["uri"]
    bin_data = (gltf_path.parent / bin_uri).read_bytes()

    del gltf["buffers"][0]["uri"]
    gltf["buffers"][0]["byteLength"] = len(bin_data)

    for idx, im in enumerate(gltf.get("images", [])):
        im.pop("bufferView", None)
        if uri_overrides and idx in uri_overrides:
            im["uri"] = uri_overrides[idx]

    # Strip any forbidden extensions defensively
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in gltf:
            kept = [
                ext for ext in gltf[key]
                if ext not in ("KHR_mesh_quantization", "EXT_meshopt_compression", "KHR_draco_mesh_compression", "EXT_texture_webp")
            ]
            if kept:
                gltf[key] = kept
            else:
                del gltf[key]

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    bin_padded = bin_data
    while len(bin_padded) % 4 != 0:
        bin_padded += b"\x00"

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_padded)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    json_hdr = struct.pack("<II", len(json_bytes), 0x4E4F534A)
    bin_hdr = struct.pack("<II", len(bin_padded), 0x004E4942)
    glb_path.write_bytes(header + json_hdr + json_bytes + bin_hdr + bin_padded)


def _write_env_sidecar(out_dir: Path, stem: str, variant: str, footprint_wh: tuple[float, float]) -> None:
    sidecar = {
        "recipe": "F-315-plate4-hero",
        "variant": variant,
        "footprint_m": [round(footprint_wh[0], 3), round(footprint_wh[1], 3)],
        "center_xz": [0, 0],
    }
    (out_dir / f"{stem}.env.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")


def _write_glb_import(out_dir: Path, stem: str) -> None:
    import_path = out_dir / f"{stem}.glb.import"
    if import_path.is_file():
        return
    res_src = f"res://assets/models/env/maro-bell-v3/hero/{stem}.glb"
    content = f"""[remap]

importer="scene"
importer_version=1
type="PackedScene"

[deps]

source_file="{res_src}"

[params]

nodes/root_type=""
nodes/root_name=""
nodes/root_script=null
mesh_library/use_node_names_as_mesh_names=false
array_mesh/deduplicate_surfaces=true
nodes/apply_root_scale=true
nodes/root_scale=1.0
nodes/import_as_skeleton_bones=false
nodes/use_name_suffixes=true
nodes/use_node_type_suffixes=true
meshes/ensure_tangents=true
meshes/generate_lods=true
meshes/create_shadow_meshes=true
meshes/light_baking=1
meshes/lightmap_texel_size=0.2
meshes/force_disable_compression=false
skins/use_named_skins=true
animation/import=true
animation/fps=30
animation/trimming=false
animation/remove_immutable_tracks=true
animation/import_rest_as_RESET=false
import_script/path=""
materials/extract=0
materials/extract_format=0
materials/extract_path=""
_subresources={{}}
gltf/naming_version=2
gltf/embedded_image_handling=1
gltf/texture_map_mode=1
"""
    import_path.write_text(content, encoding="utf-8")


def _write_png_import(png_path: Path) -> None:
    import_path = png_path.with_name(png_path.name + ".import")
    if import_path.is_file():
        return
    res_src = f"res://assets/models/env/maro-bell-v3/hero/{png_path.name}"
    content = f"""[remap]

importer="texture"
type="CompressedTexture2D"

[deps]

source_file="{res_src}"

[params]

compress/mode=2
compress/high_quality=false
compress/lossy_quality=0.7
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map=0
compress/channel_pack=0
mipmaps/generate=true
mipmaps/limit=-1
roughness/mode=0
roughness/src_normal=""
process/channel_remap/red=0
process/channel_remap/green=1
process/channel_remap/blue=2
process/channel_remap/alpha=3
process/fix_alpha_border=true
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to=1
"""
    import_path.write_text(content, encoding="utf-8")


def _write_png_rgb_or_quantized(im, out_png: Path, max_bytes: int = 980 * 1024) -> None:
    """Save 1024px RGB PNG, falling back to 256-color Floyd-Steinberg PNG if > max_bytes."""
    im.save(out_png, format="PNG", optimize=True)
    if out_png.stat().st_size > max_bytes:
        from PIL import Image

        q = im.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)
        q.save(out_png, format="PNG", optimize=True)


def _clone_glb_with_albedo(
    src_glb: Path,
    dst_glb: Path,
    mat_name: str,
    img_name: str,
    png_name: str,
    variant: str,
    footprint_wh: tuple[float, float],
) -> None:
    """Clone a normalized GLB while swapping its material name and external PNG albedo URI."""
    data = src_glb.read_bytes()
    jlen, _ = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20 : 20 + jlen])
    bin_off = 20 + jlen + 8
    blen, _ = struct.unpack_from("<II", data, 20 + jlen)
    bin_bytes = data[bin_off : bin_off + blen]

    if gltf.get("materials"):
        gltf["materials"][0]["name"] = mat_name
    if gltf.get("images"):
        gltf["images"][0]["name"] = img_name
        gltf["images"][0]["uri"] = png_name

    jbytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(jbytes) % 4 != 0:
        jbytes += b" "
    total_len = 12 + 8 + len(jbytes) + 8 + len(bin_bytes)
    dst_glb.write_bytes(
        struct.pack("<III", 0x46546C67, 2, total_len)
        + struct.pack("<II", len(jbytes), 0x4E4F534A)
        + jbytes
        + struct.pack("<II", len(bin_bytes), 0x004E4942)
        + bin_bytes
    )
    _write_env_sidecar(dst_glb.parent, dst_glb.stem, variant, footprint_wh)
    _write_glb_import(dst_glb.parent, dst_glb.stem)


def _generate_h3_terracotta_variant(out_dir: Path, src_rgb_png: Path, roof_mask_path: Path) -> Path:
    """Create hero_house_townhouse_2f_terra.glb + HSV-remapped 1024px terracotta roof PNG."""
    from PIL import Image, ImageFilter

    dst_png = out_dir / "hero_house_townhouse_2f_terra_albedo.png"
    src_glb = out_dir / "hero_house_market_2f.glb"
    dst_glb = out_dir / "hero_house_townhouse_2f_terra.glb"

    im = Image.open(src_rgb_png).convert("RGB")
    if im.size != (1024, 1024):
        im = im.resize((1024, 1024), Image.Resampling.LANCZOS)
    mask = Image.open(roof_mask_path).convert("L").resize(im.size, Image.Resampling.NEAREST)
    # Dilate mask slightly to cover UV tile seam borders on the roof
    mask = mask.filter(ImageFilter.MaxFilter(9))

    w, h = im.size
    src_px = im.load()
    msk_px = mask.load()
    out_im = im.copy()
    out_px = out_im.load()

    # Target Plate-4 terracotta #C96E42 -> HSV ~(0.054, 0.672, 0.788)
    shifted_count = 0
    for y in range(h):
        for x in range(w):
            if msk_px[x, y] < 128:
                continue
            r, g, b = src_px[x, y]
            rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
            hv, sv, vv = colorsys.rgb_to_hsv(rf, gf, bf)
            # Only remap cool slate-blue / blue-grey roof pixels (keep gold finials, stone, plaster)
            is_slate_blue = (0.48 <= hv <= 0.76 and sv >= 0.08 and bf > rf + 0.015)
            if not is_slate_blue:
                continue
            new_h = 0.056 + (hv - 0.59) * 0.06
            new_s = max(0.42, min(0.74, sv * 1.50 + 0.22))
            new_v = max(0.28, min(0.95, vv * 1.30 + 0.08))
            nr, ng, nb = colorsys.hsv_to_rgb(new_h % 1.0, new_s, new_v)
            out_px[x, y] = (
                int(max(0, min(255, round(nr * 255)))),
                int(max(0, min(255, round(ng * 255)))),
                int(max(0, min(255, round(nb * 255)))),
            )
            shifted_count += 1

    _write_png_rgb_or_quantized(out_im, dst_png)
    _clone_glb_with_albedo(
        src_glb,
        dst_glb,
        "mat_hero_house_townhouse_2f_terra",
        "hero_house_townhouse_2f_terra_albedo",
        dst_png.name,
        "h3_townhouse_2f_terra",
        (7.6, 6.2),
    )
    _write_png_import(dst_png)
    print(f"[TERRA OK] {dst_glb.name} shifted_pixels={shifted_count} png={dst_png.stat().st_size//1024}KiB")
    return dst_glb


def _downsample_png_1024(raw_png: Path, out_png: Path) -> None:
    from PIL import Image

    im = Image.open(raw_png).convert("RGB")
    if im.size != (1024, 1024):
        im = im.resize((1024, 1024), Image.Resampling.LANCZOS)
    _write_png_rgb_or_quantized(im, out_png)


# ---------------------------------------------------------------------------
# Blender Worker Section
# ---------------------------------------------------------------------------

def _blender_run(piece_ids: list[str], stage_dir: Path) -> None:
    import bpy
    import bmesh
    from mathutils import Euler, Matrix, Vector, kdtree

    def hash01(idx: int, seed: int) -> float:
        x = math.sin(idx * 12.9898 + seed * 78.233) * 43758.5453
        return x - math.floor(x)

    def lerp3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
        tc = max(0.0, min(1.0, t))
        return (a[0] + (b[0] - a[0]) * tc, a[1] + (b[1] - a[1]) * tc, a[2] + (b[2] - a[2]) * tc)

    def sample_stops(stops: list[tuple[float, float, float]], t: float) -> tuple[float, float, float]:
        if len(stops) == 1:
            return stops[0]
        tc = max(0.0, min(1.0, t))
        scaled = tc * (len(stops) - 1)
        idx = min(len(stops) - 2, int(math.floor(scaled)))
        return lerp3(stops[idx], stops[idx + 1], scaled - idx)

    def load_merged_raw(raw_glb: str, rot_z_deg: float | None):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=raw_glb)
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        if not meshes:
            raise RuntimeError(f"No mesh objects in {raw_glb}")
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        obj = bpy.context.active_object
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
        obj.rotation_mode = "XYZ"
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

        if rot_z_deg is None:
            # Auto-align dominant vertical wall normal to +Y (glTF -Z)
            bins = [0.0] * 180
            for p in obj.data.polygons:
                if abs(p.normal.z) > 0.25 or math.hypot(p.normal.x, p.normal.y) < 0.2:
                    continue
                ang = math.degrees(math.atan2(p.normal.y, p.normal.x)) % 90.0
                bins[int(ang * 2.0) % 180] += p.area
            best_b = max(range(180), key=lambda i: bins[i])
            dom = (best_b + 0.5) * 0.5
            # Pick cardinal direction with largest horizontal face area pointing toward front
            best_ang, best_area = dom, -1.0
            for k in range(4):
                cand = dom + k * 90.0
                area = sum(
                    p.area for p in obj.data.polygons
                    if abs(p.normal.z) <= 0.25
                    and abs(((math.degrees(math.atan2(p.normal.y, p.normal.x)) - cand + 180.0) % 360.0) - 180.0) <= 15.0
                )
                if area > best_area:
                    best_area = area
                    best_ang = cand
            rot_z_deg = 90.0 - best_ang

        rm = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")
        for v in obj.data.vertices:
            v.co = rm @ v.co
        obj.data.update()
        return obj

    def extract_albedo_raw_png(obj, dst_raw_png: Path) -> bpy.types.Image:
        img = None
        for m in obj.data.materials:
            if m and m.use_nodes:
                bsdf = m.node_tree.nodes.get("Principled BSDF")
                if bsdf and bsdf.inputs["Base Color"].is_linked:
                    src = bsdf.inputs["Base Color"].links[0].from_node
                    if src.type == "TEX_IMAGE" and src.image is not None and src.image.size[0] > 0:
                        img = src.image
                        break
        if img is None:
            imgs = [im for im in bpy.data.images if im.size[0] > 0 and im.size[1] > 0]
            if not imgs:
                raise RuntimeError("No texture image found in imported GLB")
            img = max(imgs, key=lambda i: i.size[0] * i.size[1])
        img.filepath_raw = str(dst_raw_png)
        img.file_format = "PNG"
        img.save()
        return img

    def strip_base_plate(obj, z_frac_cut: float = 0.012) -> None:
        """Remove stray disconnected flat ground-skirt shards below 2 cm normalized."""
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        zs = [v.co.z for v in bm.verts]
        zmin, zmax = min(zs), max(zs)
        dz = zmax - zmin
        # Only delete tiny isolated horizontal triangles sitting right on the bottom plane
        # that protrude outward beyond the main footprint at z = zmin + 0.03*dz
        upper_pts = [v.co for v in bm.verts if zmin + 0.03 * dz <= v.co.z <= zmin + 0.20 * dz]
        if upper_pts:
            ux0, ux1 = min(p.x for p in upper_pts), max(p.x for p in upper_pts)
            uy0, uy1 = min(p.y for p in upper_pts), max(p.y for p in upper_pts)
            pad_x = (ux1 - ux0) * 0.06
            pad_y = (uy1 - uy0) * 0.06
            to_del = []
            for f in bm.faces:
                c = f.calc_center_median()
                if c.z < zmin + z_frac_cut * dz:
                    if c.x < ux0 - pad_x or c.x > ux1 + pad_x or c.y < uy0 - pad_y or c.y > uy1 + pad_y:
                        to_del.append(f)
            if to_del:
                bmesh.ops.delete(bm, geom=to_del, context="FACES")
                loose = [v for v in bm.verts if not v.link_faces]
                if loose:
                    bmesh.ops.delete(bm, geom=loose, context="VERTS")
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
        bm.to_mesh(me)
        bm.free()
        me.update()

    def normalize_whd(obj, canon_whd: tuple[float, float, float]) -> None:
        tw, th, td = canon_whd
        me = obj.data
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        dx, dy, dz = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        zmin = min(zs)
        sx, sy, sz = tw / dx, td / dy, th / dz
        for v in me.vertices:
            v.co = Vector(((v.co.x - cx) * sx, (v.co.y - cy) * sy, (v.co.z - zmin) * sz))
        me.update()

    def sculpt_h6_back_facets(obj, canon_whd: tuple[float, float, float]) -> None:
        """Subdivide and sculpt outward stepped rock buttresses on Meshy's flat +Z back slab without self-intersection."""
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        ys = [v.co.y for v in bm.verts]
        zs = [v.co.z for v in bm.verts]
        ymin, ymax = min(ys), max(ys)
        yspan = max(1e-4, ymax - ymin)
        zmin, zmax = min(zs), max(zs)
        zspan = max(1e-4, zmax - zmin)

        # Subdivide flat back faces (Blender -Y = glTF +Z back) so facets have crisp rock geometry
        back_edges = list({
            e
            for f in bm.faces
            if f.calc_center_median().y < ymin + 0.14 * yspan and f.normal.y < -0.35
            for e in f.edges
        })
        if back_edges:
            bmesh.ops.subdivide_edges(bm, edges=back_edges, cuts=1, use_grid_fill=True)

        bm.verts.ensure_lookup_table()
        xs = [v.co.x for v in bm.verts]
        xmin, xmax = min(xs), max(xs)
        xspan = max(1e-4, xmax - xmin)

        # Displace ONLY strictly outward (-Y) to prevent back-to-front self-intersection, preserving original winding!
        for v in bm.verts:
            if v.co.y >= ymin + 0.18 * yspan:
                continue
            y_t = max(0.0, min(1.0, (ymin + 0.18 * yspan - v.co.y) / (0.18 * yspan)))
            u = (v.co.x - xmin) / xspan
            h = (v.co.z - zmin) / zspan
            edge_fade = min(1.0, min(u, 1.0 - u) * 4.5) * min(1.0, (1.0 - h) * 3.0 + 0.15)
            # Three angular rock buttresses + stepped horizontal strata tapering toward the crest
            ridge_a = abs(((u * 2.8 + 0.15) % 1.0) - 0.5) * 2.0
            ridge_b = abs(((u * 5.6 + h * 0.40) % 1.0) - 0.5) * 2.0
            step_zone = math.floor(h * 3.5 + 0.15 * math.sin(u * 6.0)) / 3.5
            outward = ((1.0 - ridge_a) * 0.55 + (1.0 - ridge_b) * 0.25 + 0.20) * (1.0 - step_zone * 0.72)
            v.co.y -= outward * yspan * 0.34 * y_t * edge_fade

        # Flat-shade newly sculpted back facets so rock ridges catch crisp angular lighting (NEVER recalc whole mesh normals!)
        for f in bm.faces:
            if f.calc_center_median().y < ymin + 0.16 * yspan and f.normal.y < -0.25:
                f.smooth = False

        ngons = [f for f in bm.faces if len(f.verts) > 3]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons)
        bm.to_mesh(me)
        bm.free()
        me.validate(clean_customdata=False)
        me.update()
        normalize_whd(obj, canon_whd)

    def planarize_and_cap_h5a(obj, canon_whd: tuple[float, float, float]) -> None:
        """Trim outer 2.2% stray protrusions on both X ends, bisect planar, cap stone ends, and scale exact [-5, +5]."""
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.active

        # Sample a verified neutral cream-limestone UV from wall faces (avoiding moss/banners!)
        img = max((im for im in bpy.data.images if im.size[0] > 0), key=lambda i: i.size[0] * i.size[1])
        iw, ih = img.size
        px_data = list(img.pixels[:])
        stone_uv = (0.5, 0.5)
        xs = [v.co.x for v in bm.verts]
        xmin, xmax = min(xs), max(xs)
        xspan = xmax - xmin
        for f in bm.faces:
            c = f.calc_center_median()
            if not (xmin + 0.25 * xspan <= c.x <= xmax - 0.25 * xspan and abs(f.normal.y) > 0.65):
                continue
            if uv_layer:
                u = sum(l[uv_layer].uv.x for l in f.loops) / len(f.loops)
                v = sum(l[uv_layer].uv.y for l in f.loops) / len(f.loops)
                ix = min(iw - 1, max(0, int((u % 1.0) * iw)))
                iy = min(ih - 1, max(0, int((v % 1.0) * ih)))
                idx = (iy * iw + ix) * 4
                r, g, b = px_data[idx], px_data[idx + 1], px_data[idx + 2]
                # Cream limestone: bright warm grey-beige, not green moss or blue banner
                if r > 0.68 and g > 0.64 and b > 0.52 and abs(r - g) < 0.12 and (r - b) < 0.22:
                    stone_uv = (u, v)
                    break

        x_lo = xmin + 0.024 * xspan
        x_hi = xmax - 0.024 * xspan

        # Bisect left & right ends cleanly without flipping existing wall face normals
        for p_x, nx in [(x_lo, -1.0), (x_hi, 1.0)]:
            geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
            bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                plane_co=(p_x, 0.0, 0.0),
                plane_no=(nx, 0.0, 0.0),
                clear_outer=True,
            )

        # Merge boundary vertices strictly on each cut plane separately so holes_fill closes cleanly
        cap_faces_all = []
        for p_x, want_nx in [(x_lo, -1.0), (x_hi, 1.0)]:
            bverts = [v for v in bm.verts if abs(v.co.x - p_x) < 1e-3]
            if bverts:
                bmesh.ops.remove_doubles(bm, verts=bverts, dist=2.5e-3)
            bm.edges.ensure_lookup_table()
            open_edges = [
                e for e in bm.edges
                if e.is_boundary and abs(e.verts[0].co.x - p_x) < 2e-3 and abs(e.verts[1].co.x - p_x) < 2e-3
            ]
            if open_edges:
                res = bmesh.ops.holes_fill(bm, edges=open_edges, sides=0)
                for cf in res.get("faces", []):
                    cf.normal_update()
                    if cf.normal.x * want_nx < 0:
                        cf.normal_flip()
                    if uv_layer:
                        for l in cf.loops:
                            l[uv_layer].uv = stone_uv
                    cap_faces_all.append(cf)

        # Clamp overshoot & triangulate ONLY ngons (preserve original wall winding!)
        for v in bm.verts:
            v.co.x = max(x_lo, min(x_hi, v.co.x))
        ngons = [f for f in bm.faces if len(f.verts) > 3]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons)
        # Drop any zero-area degenerate faces cleanly without touching normal winding
        degen = [f for f in bm.faces if f.calc_area() < 1e-9]
        if degen:
            bmesh.ops.delete(bm, geom=degen, context="FACES")
            loose_v = [v for v in bm.verts if not v.link_faces]
            if loose_v:
                bmesh.ops.delete(bm, geom=loose_v, context="VERTS")

        bm.to_mesh(me)
        bm.free()
        me.validate(clean_customdata=False)
        me.update()
        normalize_whd(obj, canon_whd)
        # Snap exact endpoints to +-5.000 m
        half_w = canon_whd[0] * 0.5
        for v in me.vertices:
            if abs(v.co.x + half_w) < 0.01:
                v.co.x = -half_w
            elif abs(v.co.x - half_w) < 0.01:
                v.co.x = half_w
        me.validate(clean_customdata=False)
        me.update()

    def build_h3_roof_mask(obj, mask_out_path: Path) -> None:
        """Rasterize UV triangles belonging to H3 upper sloped roof (excluding vertical shutters)."""
        me = obj.data
        uv_layer = me.uv_layers.active
        if uv_layer is None:
            return
        uv_data = uv_layer.data
        zs = [v.co.z for v in me.vertices]
        zmin, zmax = min(zs), max(zs)
        dz = max(1e-4, zmax - zmin)

        size = 512
        buf = bytearray(size * size)
        for p in me.polygons:
            zn = (p.center.z - zmin) / dz
            # Include all roof slopes, fascia & eaves above 52% height, excluding ONLY 2F window shutter boxes
            if zn < 0.52:
                continue
            is_shutter_box = zn < 0.74 and abs(p.center.x) < 1.35 and abs(p.center.y) > 1.75 and abs(p.normal.z) < 0.25
            if is_shutter_box:
                continue
            uvs = [uv_data[li].uv for li in p.loop_indices]
            if len(uvs) < 3:
                continue
            pts = [(u.x % 1.0 * (size - 1), (1.0 - (u.y % 1.0)) * (size - 1)) for u in uvs]
            minx = max(0, int(math.floor(min(x for x, _ in pts))))
            maxx = min(size - 1, int(math.ceil(max(x for x, _ in pts))))
            miny = max(0, int(math.floor(min(y for _, y in pts))))
            maxy = min(size - 1, int(math.ceil(max(y for _, y in pts))))
            (x0, y0), (x1, y1), (x2, y2) = pts[0], pts[1], pts[2]
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-6:
                continue
            inv_d = 1.0 / denom
            for py in range(miny, maxy + 1):
                for px in range(minx, maxx + 1):
                    w0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) * inv_d
                    w1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) * inv_d
                    w2 = 1.0 - w0 - w1
                    if w0 >= -0.02 and w1 >= -0.02 and w2 >= -0.02:
                        buf[py * size + px] = 255

        # Write PGM (stdlib, zero PIL dependency inside Blender!)
        hdr = f"P5\n{size} {size}\n255\n".encode("ascii")
        mask_out_path.write_bytes(hdr + bytes(buf))

    def process_h7_tree(obj, trunk_png_stage: Path) -> None:
        """Strip Tripo foliage & grass skirt, keep watertight trunk+boughs, build 13-lobe 3.6..9.0m rounded canopy."""
        me = obj.data
        img = max((im for im in bpy.data.images if im.size[0] > 0), key=lambda i: i.size[0] * i.size[1])
        iw, ih = img.size
        px = list(img.pixels[:])

        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bm.verts.ensure_lookup_table()
        uv_bm = bm.loops.layers.uv.active
        zmin = min(v.co.z for v in bm.verts)
        zmax = max(v.co.z for v in bm.verts)
        dz = zmax - zmin

        # 1. Strip green foliage & wide grass ground-skirt
        to_del = []
        for f in bm.faces:
            u = sum(l[uv_bm].uv.x for l in f.loops) / len(f.loops)
            v = sum(l[uv_bm].uv.y for l in f.loops) / len(f.loops)
            ix = min(iw - 1, max(0, int((u % 1.0) * iw)))
            iy = min(ih - 1, max(0, int((v % 1.0) * ih)))
            idx = (iy * iw + ix) * 4
            r, g, b = px[idx], px[idx + 1], px[idx + 2]
            hv, sv, vv = colorsys.rgb_to_hsv(r, g, b)
            hdeg = hv * 360.0
            c = f.calc_center_median()
            rxy = math.hypot(c.x, c.y)
            is_foliage = (52.0 <= hdeg <= 155.0 and sv > 0.24 and vv > 0.20)
            is_skirt = (c.z < zmin + 0.095 * dz and (rxy > 0.14 or is_foliage))
            is_flat_pad = (c.z < zmin + 0.055 * dz and ((f.normal.z > 0.65 and rxy > 0.085) or (c.z < zmin + 0.028 * dz and rxy > 0.105)))
            if is_foliage or is_skirt or is_flat_pad:
                to_del.append(f)

        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        loose_v = [v for v in bm.verts if not v.link_faces]
        if loose_v:
            bmesh.ops.delete(bm, geom=loose_v, context="VERTS")

        # 2. Keep only spatially connected trunk + primary boughs via KDTree (ZERO face deletion inside trunk!)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        kd = kdtree.KDTree(len(bm.verts))
        for i, v in enumerate(bm.verts):
            kd.insert(v.co, i)
        kd.balance()
        parent = list(range(len(bm.verts)))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for i, v in enumerate(bm.verts):
            for _, j, _ in kd.find_range(v.co, 0.008):
                if j != i:
                    union(i, j)
        for f in bm.faces:
            v0 = f.verts[0].index
            for v in f.verts[1:]:
                union(v0, v.index)

        comps: dict[int, list] = {}
        for f in bm.faces:
            comps.setdefault(find(f.verts[0].index), []).append(f)
        sorted_comps = sorted(comps.values(), key=len, reverse=True)
        if len(sorted_comps) > 1:
            del_float = [f for comp in sorted_comps[1:] for f in comp]
            bmesh.ops.delete(bm, geom=del_float, context="FACES")
            loose_v = [v for v in bm.verts if not v.link_faces]
            if loose_v:
                bmesh.ops.delete(bm, geom=loose_v, context="VERTS")

        # 3. Ground, scale, and weld-safe inflate along position-averaged normals (ZERO split UV seams!)
        bm.verts.ensure_lookup_table()
        bm.normal_update()
        kd_w = kdtree.KDTree(len(bm.verts))
        for i, v in enumerate(bm.verts):
            kd_w.insert(v.co, i)
        kd_w.balance()
        welded_n: list[Vector] = []
        for i, v in enumerate(bm.verts):
            acc = Vector((0.0, 0.0, 0.0))
            for _, j, _ in kd_w.find_range(v.co, 0.002):
                acc += bm.verts[j].normal
            if acc.length > 1e-5:
                acc.normalize()
            else:
                acc = v.normal
            welded_n.append(acc)

        tzs = [v.co.z for v in bm.verts]
        tz0, tz1 = min(tzs), max(tzs)
        tdz = max(1e-4, tz1 - tz0)
        base_pts = [v.co for v in bm.verts if v.co.z <= tz0 + 0.25 * tdz]
        cx = 0.5 * (min(p.x for p in base_pts) + max(p.x for p in base_pts))
        cy = 0.5 * (min(p.y for p in base_pts) + max(p.y for p in base_pts))
        sc_xy = 3.20 / tdz
        sc_z = 4.65 / tdz
        for i, v in enumerate(bm.verts):
            x = (v.co.x - cx) * sc_xy
            y = (v.co.y - cy) * sc_xy
            z = (v.co.z - tz0) * sc_z
            wn = welded_n[i]
            n_dir = Vector((wn.x, wn.y, wn.z * 0.35))
            if n_dir.length > 1e-4:
                n_dir.normalize()
            root_t = max(0.0, min(1.0, z / 0.45))
            inflate = (0.070 if z <= 2.3 else max(0.045, 0.070 - 0.025 * ((z - 2.3) / 2.3))) * root_t
            x += n_dir.x * inflate
            y += n_dir.y * inflate
            z += n_dir.z * inflate
            # Smoothly tuck and sweep outer branch tips inside the 3.6m canopy underside (zero exposed antlers/twigs)
            if z > 1.45:
                rxy = math.hypot(x, y)
                r_funnel = 0.36 + max(0.0, z - 1.45) * 0.28
                if rxy > r_funnel:
                    excess = rxy - r_funnel
                    new_r = r_funnel + excess * 0.14
                    x *= new_r / rxy
                    y *= new_r / rxy
                    z += min(1.85, excess * 1.45)
            v.co = Vector((x, y, min(4.85, max(0.0, z))))

        # Ensure white Col vertex color and UV2 on trunk so Surface 0 matches Surface 1 attributes
        col_layer = bm.loops.layers.color.get("Col") or bm.loops.layers.color.new("Col")
        uv2_layer = bm.loops.layers.uv.get("UV2") or bm.loops.layers.uv.new("UV2")
        for f in bm.faces:
            f.material_index = 0
            f.smooth = True
            for l in f.loops:
                l[col_layer] = (1.0, 1.0, 1.0, 1.0)
                h_sway = max(0.0, min(1.0, (l.vert.co.z - 1.5) / 7.5))
                l[uv2_layer].uv = (h_sway, 0.0)
        ngons = [f for f in bm.faces if len(f.verts) > 3]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons)
        bm.to_mesh(me)
        bm.free()
        me.validate(clean_customdata=False)
        me.update()

        # Assign Trunk material (Surface 0)
        mat_trunk = bpy.data.materials.new("mat_hero_tree_trunk")
        mat_trunk.use_nodes = True
        mat_trunk.use_backface_culling = True
        nt = mat_trunk.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.90
        tex_t = nt.nodes.new("ShaderNodeTexImage")
        tex_t.image = bpy.data.images.load(str(trunk_png_stage))
        nt.links.new(tex_t.outputs["Color"], bsdf.inputs["Base Color"])
        me.materials.clear()
        me.materials.append(mat_trunk)

        # 4. Build lush, full, multi-lobed rounded Plate-4 canopy (13 cloud puffs, y=3.60..9.00m, r~3.4m)
        crown_center = Vector((0.0, 0.0, 6.20))
        sun_dir = Vector((0.46, 0.58, 0.68)).normalized()
        # Bright neutral-warm AO stops so shared mesh tints vividly across Emerald, ApricotGolden, and Blossom
        oak_stops = [
            (0.66, 0.68, 0.72),
            (0.85, 0.86, 0.86),
            (0.97, 0.98, 0.95),
            (1.00, 1.00, 1.00),
        ]
        masses = [
            # 1 lower-center belly puff wrapping cleanly around the main trunk fork (y=3.68..5.90m)
            {"c": Vector((0.00, 0.00, 4.78)), "r": 1.38, "zs": 0.78, "in_cnt": 18, "sub": [(Vector((0.0, -0.36, -0.04)), 0.76, 16), (Vector((0.0, 0.36, -0.04)), 0.76, 16)]},
            # 4 lower-outer cloud puffs hugging the upper boughs down to y=3.60m (no flat pancake!)
            {"c": Vector((-1.62, -1.24, 4.82)), "r": 1.52, "zs": 0.80, "in_cnt": 16, "sub": [(Vector((-0.42, -0.34, 0.06)), 0.76, 16), (Vector((0.20, -0.44, -0.10)), 0.72, 16)]},
            {"c": Vector((1.66, -1.14, 4.94)), "r": 1.54, "zs": 0.80, "in_cnt": 16, "sub": [(Vector((0.44, -0.32, 0.08)), 0.76, 16), (Vector((-0.14, -0.44, -0.08)), 0.72, 16)]},
            {"c": Vector((-1.54, 1.30, 4.90)), "r": 1.48, "zs": 0.80, "in_cnt": 16, "sub": [(Vector((-0.40, 0.36, 0.08)), 0.76, 16), (Vector((0.16, 0.42, -0.08)), 0.72, 16)]},
            {"c": Vector((1.52, 1.34, 4.78)), "r": 1.48, "zs": 0.80, "in_cnt": 16, "sub": [(Vector((0.42, 0.34, 0.06)), 0.76, 16), (Vector((-0.16, 0.42, -0.10)), 0.72, 16)]},
            # 1 deep interior heart puff filling core volume
            {"c": Vector((0.00, 0.00, 5.95)), "r": 2.02, "zs": 0.86, "in_cnt": 30, "sub": [(Vector((0.48, 0.42, 0.14)), 0.76, 16), (Vector((-0.48, -0.40, 0.12)), 0.76, 16)]},
            # 4 broad mid-shoulder cloud puffs (full ~6.8m width)
            {"c": Vector((-1.90, 0.14, 6.20)), "r": 1.50, "zs": 0.82, "in_cnt": 18, "sub": [(Vector((-0.46, 0.12, 0.10)), 0.78, 22), (Vector((-0.20, -0.42, -0.06)), 0.72, 18)]},
            {"c": Vector((1.90, -0.12, 6.28)), "r": 1.50, "zs": 0.82, "in_cnt": 18, "sub": [(Vector((0.46, -0.10, 0.10)), 0.78, 22), (Vector((0.20, 0.42, -0.06)), 0.72, 18)]},
            {"c": Vector((-0.14, -1.86, 6.12)), "r": 1.52, "zs": 0.82, "in_cnt": 18, "sub": [(Vector((-0.10, -0.46, 0.10)), 0.78, 22), (Vector((0.36, -0.22, -0.04)), 0.72, 18)]},
            {"c": Vector((0.16, 1.84, 6.22)), "r": 1.52, "zs": 0.82, "in_cnt": 18, "sub": [(Vector((0.12, 0.46, 0.10)), 0.78, 22), (Vector((-0.36, 0.22, -0.04)), 0.72, 18)]},
            # 3 upper crown & rounded summit dome lobes peaking smoothly at y=9.00m
            {"c": Vector((-0.96, -0.34, 7.42)), "r": 1.42, "zs": 0.84, "in_cnt": 18, "sub": [(Vector((-0.42, -0.18, 0.14)), 0.78, 22), (Vector((0.10, 0.36, 0.12)), 0.74, 18)]},
            {"c": Vector((0.98, 0.30, 7.48)), "r": 1.40, "zs": 0.84, "in_cnt": 18, "sub": [(Vector((0.42, 0.16, 0.14)), 0.78, 22), (Vector((-0.12, -0.36, 0.12)), 0.74, 18)]},
            {"c": Vector((0.02, -0.06, 7.80)), "r": 1.42, "zs": 0.84, "in_cnt": 22, "sub": [(Vector((0.22, -0.28, 0.22)), 0.78, 24), (Vector((-0.24, 0.26, 0.22)), 0.78, 24)]},
        ]

        # Build exterior-only smooth proxy hull (culling interior overlaps) for outward spherical normals
        def inside_other_lobe(pt: Vector, self_idx: int) -> bool:
            for oi, om in enumerate(masses):
                if oi == self_idx:
                    continue
                d = pt - om["c"]
                rx = om["r"]
                rz = om["r"] * om["zs"]
                if (d.x * d.x + d.y * d.y) / (rx * rx) + (d.z * d.z) / (rz * rz) < 0.88:
                    return True
            return False

        bm_proxy = bmesh.new()
        for mi, m in enumerate(masses):
            tmp = bmesh.new()
            bmesh.ops.create_icosphere(tmp, subdivisions=3, radius=m["r"])
            bmesh.ops.scale(tmp, vec=(1.0, 1.0, m["zs"]), verts=tmp.verts)
            bmesh.ops.translate(tmp, vec=m["c"], verts=tmp.verts)
            kept_faces = [f for f in tmp.faces if not inside_other_lobe(f.calc_center_median(), mi)]
            vmap = {}
            for f in kept_faces:
                for v in f.verts:
                    if v not in vmap:
                        vmap[v] = bm_proxy.verts.new(v.co)
                try:
                    nf = bm_proxy.faces.new([vmap[v] for v in f.verts])
                    nf.smooth = True
                except ValueError:
                    pass
            tmp.free()
        bmesh.ops.recalc_face_normals(bm_proxy, faces=bm_proxy.faces)
        me_proxy = bpy.data.meshes.new("CanopyNormalProxy")
        bm_proxy.to_mesh(me_proxy)
        bm_proxy.free()
        proxy_obj = bpy.data.objects.new("CanopyNormalProxy", me_proxy)
        bpy.context.scene.collection.objects.link(proxy_obj)

        # Build cupped 3x3 leaf-card clusters (8 tris per card, <= 12,000 total tree tris)
        bm_cards = bmesh.new()
        uv0 = bm_cards.loops.layers.uv.new("UVMap")
        uv2 = bm_cards.loops.layers.uv.new("UV2")
        col = bm_cards.loops.layers.color.new("Col")
        golden = math.pi * (3.0 - math.sqrt(5.0))
        min_leaf_z = 3.60
        max_leaf_z = 9.00
        max_horiz_xy = 3.40

        def quad_uv(ix: int, iy: int, q_idx: int, rot: int, flip_u: bool) -> tuple[float, float]:
            qx, qy = q_idx & 1, (q_idx >> 1) & 1
            su, sv = ix * 0.5, iy * 0.5
            if flip_u:
                su = 1.0 - su
            r = rot & 3
            if r == 1:
                su, sv = 1.0 - sv, su
            elif r == 2:
                su, sv = 1.0 - su, 1.0 - sv
            elif r == 3:
                su, sv = sv, 1.0 - su
            inset = 0.015
            return (qx * 0.5 + inset + su * (0.5 - 2 * inset), qy * 0.5 + inset + sv * (0.5 - 2 * inset))

        def emit_card(center: Vector, ax_u: Vector, ax_v: Vector, nrm: Vector, w: float, h: float, cup: float, q_idx: int, rot: int, flip_u: bool, is_int: bool, bias: float, mass_c: Vector) -> None:
            hu, hv = w * 0.5, h * 0.5
            grid = [[None] * 3 for _ in range(3)]
            for gy in range(3):
                for gx in range(3):
                    nx, ny = gx - 1.0, gy - 1.0
                    dn = math.hypot(nx, ny) / math.sqrt(2.0)
                    p = center + ax_u * (nx * hu) + ax_v * (ny * hv) + nrm * ((1.0 - dn * dn) * cup)
                    r_xy = math.hypot(p.x, p.y)
                    if r_xy > max_horiz_xy:
                        p.x *= max_horiz_xy / r_xy
                        p.y *= max_horiz_xy / r_xy
                    p.z = max(min_leaf_z, min(max_leaf_z, p.z))
                    grid[gy][gx] = bm_cards.verts.new(p)
            for qy in range(2):
                for qx in range(2):
                    f = bm_cards.faces.new([grid[qy][qx], grid[qy][qx + 1], grid[qy + 1][qx + 1], grid[qy + 1][qx]])
                    f.smooth = True
                    for loop, (ix, iy) in zip(f.loops, [(qx, qy), (qx + 1, qy), (qx + 1, qy + 1), (qx, qy + 1)]):
                        loop[uv0].uv = quad_uv(ix, iy, q_idx, rot, flip_u)
                        h_sway = max(0.0, min(1.0, (loop.vert.co.z - 1.5) / 7.5))
                        ed = math.hypot(ix - 1, iy - 1) / math.sqrt(2.0)
                        loop[uv2].uv = (h_sway, (0.14 + 0.08 * ed) if is_int else (0.72 + 0.28 * ed))
                        tv = loop.vert.co - crown_center
                        dt = max(0.0, min(1.0, tv.length / 3.2)) * (0.68 if is_int else 1.0)
                        vd = tv.normalized() if tv.length > 1e-4 else Vector((0, 0, 1))
                        st = 0.5 + 0.5 * (0.72 * vd.dot(sun_dir) + 0.28 * vd.z)
                        lv = loop.vert.co - mass_c
                        lt = max(0.0, min(1.0, 0.5 + 0.55 * (lv.z / 0.95))) * (0.75 if is_int else 1.0)
                        grade = max(0.0, min(1.0, 0.52 * (0.54 * dt + 0.46 * st) + 0.48 * lt + bias))
                        rgb = sample_stops(oak_stops, grade)
                        loop[col] = (rgb[0], rgb[1], rgb[2], 1.0)

        for m_idx, m in enumerate(masses):
            mc, mr, mzs = m["c"], m["r"], m["zs"]
            seed = 107 + m_idx * 43
            for i in range(m["in_cnt"]):
                frac = (i + 0.5) / max(1, m["in_cnt"])
                cos_t = 0.90 - frac * 1.68
                sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
                phi = golden * i + seed * 0.87
                du = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
                sr = mr * (0.48 + 0.26 * hash01(i, seed + 13))
                cc = mc + Vector((du.x * sr, du.y * sr, du.z * sr * mzs))
                up_ref = Vector((0, 0, 1)) if abs(du.z) < 0.92 else Vector((1, 0, 0))
                tu = du.cross(up_ref).normalized()
                tv = tu.cross(du).normalized()
                roll = (hash01(i, seed + 23) - 0.5) * 0.9
                cr, srr = math.cos(roll), math.sin(roll)
                au = (tu * cr + tv * srr).normalized()
                av = (tv * cr - tu * srr).normalized()
                nrm = (du + au * ((hash01(i, seed + 37) - 0.5) * 0.55) + av * ((hash01(i, seed + 41) - 0.5) * 0.55)).normalized()
                au = nrm.cross(av).normalized()
                av = au.cross(nrm).normalized()
                sz = 0.82 + 0.24 * hash01(i, seed + 53)
                asp = 0.85 + 0.30 * hash01(i, seed + 61)
                emit_card(cc, au, av, nrm, sz * asp, sz / math.sqrt(asp), sz * 0.14, int(hash01(i, seed + 83) * 4) & 3, int(hash01(i, seed + 89) * 4) & 3, hash01(i, seed + 97) >= 0.5, True, -0.06, mc)

            for t_idx, (toff, trs, tcnt) in enumerate(m["sub"]):
                tc = mc + toff
                tr = mr * trs
                for i in range(tcnt):
                    frac = (i + 0.5) / max(1, tcnt)
                    cos_t = 0.95 - frac * 1.65
                    sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
                    phi = golden * i + (seed + t_idx * 37) * 1.21
                    du = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
                    sr = tr * (0.62 + 0.34 * hash01(i, seed + t_idx * 47 + 9))
                    cc = tc + Vector((du.x * sr, du.y * sr, du.z * sr * mzs))
                    up_ref = Vector((0, 0, 1)) if abs(du.z) < 0.92 else Vector((1, 0, 0))
                    tu = du.cross(up_ref).normalized()
                    tv = tu.cross(du).normalized()
                    roll = (hash01(i, seed + t_idx * 19 + 17) - 0.5) * 0.9
                    cr, srr = math.cos(roll), math.sin(roll)
                    au = (tu * cr + tv * srr).normalized()
                    av = (tv * cr - tu * srr).normalized()
                    nrm = (du + au * ((hash01(i, seed + t_idx * 29 + 31) - 0.5) * 0.55) + av * ((hash01(i, seed + t_idx * 29 + 43) - 0.5) * 0.55)).normalized()
                    au = nrm.cross(av).normalized()
                    av = au.cross(nrm).normalized()
                    sz = 0.88 + 0.26 * hash01(i, seed + t_idx * 59 + 11)
                    asp = 0.86 + 0.28 * hash01(i, seed + t_idx * 67 + 13)
                    emit_card(cc, au, av, nrm, sz * asp, sz / math.sqrt(asp), sz * 0.13, int(hash01(i, seed + t_idx * 79 + 19) * 4) & 3, int(hash01(i, seed + t_idx * 83 + 23) * 4) & 3, hash01(i, seed + t_idx * 97 + 29) >= 0.5, False, 0.08 + 0.04 * ((t_idx % 3) - 1), mc)

        bmesh.ops.triangulate(bm_cards, faces=[f for f in bm_cards.faces if len(f.verts) > 3])
        me_cards = bpy.data.meshes.new("CanopyCards")
        bm_cards.to_mesh(me_cards)
        bm_cards.free()
        me_cards.polygons.foreach_set("use_smooth", [True] * len(me_cards.polygons))
        if "Col" in me_cards.color_attributes:
            ca = me_cards.color_attributes["Col"]
            me_cards.color_attributes.active_color = ca

        # Canopy material (Surface 1) using maro_v3_genshin_leaves_emerald.png
        mat_canopy = bpy.data.materials.new("mat_hero_tree_canopy")
        mat_canopy.use_nodes = True
        mat_canopy.use_backface_culling = False
        mat_canopy.blend_method = "CLIP" if hasattr(mat_canopy, "blend_method") else "OPAQUE"
        mat_canopy.alpha_threshold = 0.5
        nt_c = mat_canopy.node_tree
        bsdf_c = nt_c.nodes.get("Principled BSDF")
        bsdf_c.inputs["Metallic"].default_value = 0.0
        bsdf_c.inputs["Roughness"].default_value = 0.85
        tex_c = nt_c.nodes.new("ShaderNodeTexImage")
        tex_c.image = bpy.data.images.load(str(LEAVES_EMERALD_ABS))
        vcol_node = nt_c.nodes.new("ShaderNodeVertexColor")
        vcol_node.layer_name = "Col"
        mix_col = nt_c.nodes.new("ShaderNodeMix")
        mix_col.data_type = "RGBA"
        mix_col.blend_type = "MULTIPLY"
        mix_col.inputs["Factor"].default_value = 1.0
        nt_c.links.new(tex_c.outputs["Color"], mix_col.inputs[6])
        nt_c.links.new(vcol_node.outputs["Color"], mix_col.inputs[7])
        nt_c.links.new(mix_col.outputs[2], bsdf_c.inputs["Base Color"])
        nt_c.links.new(tex_c.outputs["Alpha"], bsdf_c.inputs["Alpha"])
        em_mix = nt_c.nodes.new("ShaderNodeMix")
        em_mix.data_type = "RGBA"
        em_mix.blend_type = "MULTIPLY"
        em_mix.inputs["Factor"].default_value = 1.0
        em_mix.inputs[7].default_value = (0.26, 0.34, 0.10, 1.0)
        nt_c.links.new(mix_col.outputs[2], em_mix.inputs[6])
        nt_c.links.new(em_mix.outputs[2], bsdf_c.inputs["Emission Color"])
        bsdf_c.inputs["Emission Strength"].default_value = 1.0
        me_cards.materials.append(mat_canopy)

        cards_obj = bpy.data.objects.new("CanopyCards", me_cards)
        bpy.context.scene.collection.objects.link(cards_obj)

        # Apply Blender DATA_TRANSFER modifier to transfer spherical outward normals from proxy hull
        bpy.context.view_layer.objects.active = cards_obj
        dt = cards_obj.modifiers.new(name="SphericalNormals", type="DATA_TRANSFER")
        dt.object = proxy_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier=dt.name)
        bpy.data.objects.remove(proxy_obj, do_unlink=True)

        # Join Trunk (Surface 0) + CanopyCards (Surface 1) -> preserves custom normals on Surface 1!
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        cards_obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.join()
        joined = bpy.context.active_object
        joined.data.validate(clean_customdata=False)
        if "Col" in joined.data.color_attributes:
            ca = joined.data.color_attributes["Col"]
            joined.data.color_attributes.active_color = ca
            if hasattr(joined.data.color_attributes, "render_color_index"):
                joined.data.color_attributes.render_color_index = list(joined.data.color_attributes).index(ca)

        # Final bounds verification on Surface 1 (canopy) & whole tree
        canopy_zs = [
            joined.data.vertices[vi].co.z
            for p in joined.data.polygons
            if p.material_index == 1
            for vi in p.vertices
        ]
        if min(canopy_zs) < 3.55 or max(canopy_zs) > 9.10:
            raise RuntimeError(f"H7 canopy_z [{min(canopy_zs):.3f}, {max(canopy_zs):.3f}] outside [3.55, 9.10] m")
        total_tris = sum(max(1, len(p.vertices) - 2) for p in joined.data.polygons)
        if total_tris > 12_000:
            raise RuntimeError(f"H7 tris={total_tris} exceeds 12,000 cap")
        all_zs = [v.co.z for v in joined.data.vertices]
        all_xs = [v.co.x for v in joined.data.vertices]
        all_ys = [v.co.y for v in joined.data.vertices]
        print(
            f"[H7 TREE] tris={total_tris} canopy_z=[{min(canopy_zs):.3f}, {max(canopy_zs):.3f}] "
            f"full=({max(all_xs)-min(all_xs):.2f}, {max(all_zs)-min(all_zs):.2f}, {max(all_ys)-min(all_ys):.2f})"
        )

    def process_res_2f(obj, canon_whd: tuple[float, float, float]) -> None:
        """Remove bakery awning/bread-bin, mirror clean 1F facade onto back, add recessed arched oak front door on +Y (glTF -Z)."""
        me = obj.data
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.active

        # Mirror clean +Y ground floor + jetty beam (y >= 1.15, z <= 3.98) onto -Y (glTF +Z back)
        bm_clean = bm.copy()
        bm_clean.verts.ensure_lookup_table()
        bm_clean.faces.ensure_lookup_table()
        bmesh.ops.bisect_plane(
            bm_clean,
            geom=list(bm_clean.verts) + list(bm_clean.edges) + list(bm_clean.faces),
            plane_co=(0.0, 1.15, 0.0),
            plane_no=(0.0, -1.0, 0.0),
            clear_outer=True,
        )
        bmesh.ops.bisect_plane(
            bm_clean,
            geom=list(bm_clean.verts) + list(bm_clean.edges) + list(bm_clean.faces),
            plane_co=(0.0, 0.0, 3.98),
            plane_no=(0.0, 0.0, 1.0),
            clear_outer=True,
        )
        for v in bm_clean.verts:
            v.co.y = -v.co.y
        for f in bm_clean.faces:
            f.normal_flip()

        # Bisect & delete bakery ground floor + awning + lantern bracket on -Y (y < -1.15, z < 3.98)
        sub_faces = [f for f in bm.faces if any(v.co.z < 4.02 and v.co.y < -1.10 for v in f.verts)]
        if sub_faces:
            sub_edges = list({e for f in sub_faces for e in f.edges})
            sub_verts = list({v for f in sub_faces for v in f.verts})
            bmesh.ops.bisect_plane(
                bm,
                geom=sub_verts + sub_edges + sub_faces,
                plane_co=(0.0, -1.15, 0.0),
                plane_no=(0.0, -1.0, 0.0),
                clear_outer=False,
            )
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
        sub_faces2 = [f for f in bm.faces if any(v.co.z < 4.02 and v.co.y < -1.14 for v in f.verts)]
        if sub_faces2:
            sub_edges2 = list({e for f in sub_faces2 for e in f.edges})
            sub_verts2 = list({v for f in sub_faces2 for v in f.verts})
            bmesh.ops.bisect_plane(
                bm,
                geom=sub_verts2 + sub_edges2 + sub_faces2,
                plane_co=(0.0, 0.0, 3.98),
                plane_no=(0.0, 0.0, 1.0),
                clear_outer=False,
            )
            bm.faces.ensure_lookup_table()
        to_del = [f for f in bm.faces if f.calc_center_median().y < -1.15 and f.calc_center_median().z < 3.98]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            loose = [v for v in bm.verts if not v.link_faces]
            if loose:
                bmesh.ops.delete(bm, geom=loose, context="VERTS")

        uv_clean = bm_clean.loops.layers.uv.active
        vmap = {v.index: bm.verts.new(v.co) for v in bm_clean.verts}
        for f in bm_clean.faces:
            try:
                nf = bm.faces.new([vmap[v.index] for v in f.verts])
                nf.smooth = f.smooth
                for l_dst, l_src in zip(nf.loops, f.loops):
                    l_dst[uv_layer].uv = l_src[uv_clean].uv
            except ValueError:
                pass
        bm_clean.free()

        # Tuck protruding 1F center window shutters on +Y front behind clean plaster wall & new oak door
        for v in bm.verts:
            if abs(v.co.x) < 0.94 and 0.40 <= v.co.z <= 2.90 and v.co.y > 1.63:
                v.co.y = 1.63

        def add_uv_box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, uv_pt: tuple[float, float]) -> None:
            c000 = bm.verts.new((x0, y0, z0))
            c100 = bm.verts.new((x1, y0, z0))
            c110 = bm.verts.new((x1, y1, z0))
            c010 = bm.verts.new((x0, y1, z0))
            c001 = bm.verts.new((x0, y0, z1))
            c101 = bm.verts.new((x1, y0, z1))
            c111 = bm.verts.new((x1, y1, z1))
            c011 = bm.verts.new((x0, y1, z1))
            for q in [
                (c000, c010, c110, c100),
                (c001, c101, c111, c011),
                (c000, c100, c101, c001),
                (c010, c011, c111, c110),
                (c000, c001, c011, c010),
                (c100, c110, c111, c101),
            ]:
                f = bm.faces.new(q)
                f.smooth = False
                for l in f.loops:
                    l[uv_layer].uv = uv_pt

        # Clean shared UV patches verified identical on both slate & terracotta textures
        uv_oak = (0.414, 0.992)
        uv_oak_dark = (0.746, 0.473)
        uv_stone = (0.445, 0.703)
        uv_stone_mid = (0.230, 0.605)
        uv_plaster = (0.404, 0.690)
        uv_iron = (0.809, 0.379)

        add_uv_box(-0.90, 0.90, 1.58, 1.685, 0.40, 2.86, uv_plaster)
        add_uv_box(-1.02, 1.02, 1.60, 2.30, 0.00, 0.24, uv_stone)
        add_uv_box(-0.90, 0.90, 1.60, 2.14, 0.24, 0.40, uv_stone_mid)
        add_uv_box(-0.84, -0.54, 1.64, 1.98, 0.40, 2.02, uv_stone_mid)
        add_uv_box(0.54, 0.84, 1.64, 1.98, 0.40, 2.02, uv_stone_mid)
        add_uv_box(-0.58, -0.49, 1.66, 1.94, 0.40, 2.02, uv_oak)
        add_uv_box(0.49, 0.58, 1.66, 1.94, 0.40, 2.02, uv_oak)

        n_arch = 12
        y_back, y_front = 1.64, 1.98
        r_in, r_oak, r_out = 0.49, 0.58, 0.84
        z_spring = 2.02
        for k in range(n_arch):
            a0 = math.pi * (1.0 - k / n_arch)
            a1 = math.pi * (1.0 - (k + 1) / n_arch)
            xi0, zi0 = r_oak * math.cos(a0), z_spring + r_oak * math.sin(a0)
            xo0, zo0 = r_out * math.cos(a0), z_spring + r_out * math.sin(a0)
            xi1, zi1 = r_oak * math.cos(a1), z_spring + r_oak * math.sin(a1)
            xo1, zo1 = r_out * math.cos(a1), z_spring + r_out * math.sin(a1)
            vi0b = bm.verts.new((xi0, y_back, zi0))
            vi0f = bm.verts.new((xi0, y_front, zi0))
            vo0b = bm.verts.new((xo0, y_back, zo0))
            vo0f = bm.verts.new((xo0, y_front, zo0))
            vi1b = bm.verts.new((xi1, y_back, zi1))
            vi1f = bm.verts.new((xi1, y_front, zi1))
            vo1b = bm.verts.new((xo1, y_back, zo1))
            vo1f = bm.verts.new((xo1, y_front, zo1))
            uv_seg = uv_stone if k in (5, 6) else uv_stone_mid
            for q in [
                (vi0f, vo0f, vo1f, vi1f),
                (vo0b, vi0b, vi1b, vo1b),
                (vo0f, vo0b, vo1b, vo1f),
                (vi0b, vi0f, vi1f, vi1b),
            ]:
                f = bm.faces.new(q)
                f.smooth = False
                for l in f.loops:
                    l[uv_layer].uv = uv_seg

            qi0, qz0 = r_in * math.cos(a0), z_spring + r_in * math.sin(a0)
            qi1, qz1 = r_in * math.cos(a1), z_spring + r_in * math.sin(a1)
            ui0b = bm.verts.new((qi0, y_back, qz0))
            ui0f = bm.verts.new((qi0, 1.94, qz0))
            uo0b = bm.verts.new((xi0, y_back, zi0))
            uo0f = bm.verts.new((xi0, 1.94, zi0))
            ui1b = bm.verts.new((qi1, y_back, qz1))
            ui1f = bm.verts.new((qi1, 1.94, qz1))
            uo1b = bm.verts.new((xi1, y_back, zi1))
            uo1f = bm.verts.new((xi1, 1.94, zi1))
            for q in [(ui0f, uo0f, uo1f, ui1f), (uo0b, ui0b, ui1b, uo1b), (ui0b, ui0f, ui1f, ui1b)]:
                f = bm.faces.new(q)
                f.smooth = False
                for l in f.loops:
                    l[uv_layer].uv = uv_oak

        n_planks = 5
        pw = 0.98 / n_planks
        for pi in range(n_planks):
            px0 = -0.49 + pi * pw + 0.008
            px1 = -0.49 + (pi + 1) * pw - 0.008
            add_uv_box(px0, px1, 1.66, 1.79, 0.40, 2.03, uv_oak)
            if pi < n_planks - 1:
                add_uv_box(px1, px1 + 0.016, 1.66, 1.76, 0.40, 2.03, uv_oak_dark)

        c_hub_f = bm.verts.new((0.0, 1.79, z_spring))
        for k in range(n_arch):
            a0 = math.pi * (1.0 - k / n_arch)
            a1 = math.pi * (1.0 - (k + 1) / n_arch)
            p0f = bm.verts.new((r_in * math.cos(a0), 1.79, z_spring + r_in * math.sin(a0)))
            p1f = bm.verts.new((r_in * math.cos(a1), 1.79, z_spring + r_in * math.sin(a1)))
            f = bm.faces.new((c_hub_f, p0f, p1f))
            f.smooth = False
            for l in f.loops:
                l[uv_layer].uv = uv_oak_dark if k % 2 == 0 else uv_oak

        add_uv_box(-0.47, -0.04, 1.78, 1.815, 1.68, 1.76, uv_iron)
        add_uv_box(-0.47, -0.04, 1.78, 1.815, 0.74, 0.82, uv_iron)
        add_uv_box(0.28, 0.37, 1.78, 1.845, 1.16, 1.29, uv_iron)

        ngons = [f for f in bm.faces if len(f.verts) > 3]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons)
        bm.to_mesh(me)
        bm.free()
        me.validate(clean_customdata=False)
        me.update()
        normalize_whd(obj, canon_whd)

    for pid in piece_ids:
        spec = HERO_SPECS[pid]
        if not os.path.isfile(spec.raw_path):
            raise FileNotFoundError(f"Raw GLB missing for {pid}: {spec.raw_path}")

        obj = load_merged_raw(spec.raw_path, spec.rot_z_deg)
        raw_png = HERO_OUT_DIR / "hero_house_market_2f_albedo.png" if spec.kind == "res_2f" else (stage_dir / f"{spec.out_stem}_raw.png")
        if spec.kind != "res_2f":
            extract_albedo_raw_png(obj, raw_png)

        if spec.kind == "tree":
            process_h7_tree(obj, raw_png)
        else:
            if spec.kind == "res_2f":
                process_res_2f(obj, spec.canon_whd)
            else:
                strip_base_plate(obj)
                if spec.kind == "wall":
                    planarize_and_cap_h5a(obj, spec.canon_whd)
                elif spec.kind == "cliff":
                    sculpt_h6_back_facets(obj, spec.canon_whd)
                else:
                    normalize_whd(obj, spec.canon_whd)

            if pid == "h3_market_2f":
                build_h3_roof_mask(obj, stage_dir / "h3_roof_mask.pgm")

            # Clean single material pointing to staged raw PNG (later swapped to external 1024px PNG URI)
            me = obj.data
            mat_name = f"mat_{spec.out_stem}"
            mat = bpy.data.materials.new(mat_name)
            mat.use_nodes = True
            mat.use_backface_culling = True
            nt = mat.node_tree
            bsdf = nt.nodes.get("Principled BSDF")
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.88
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(str(raw_png))
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            me.materials.clear()
            me.materials.append(mat)

        # Clean node/mesh naming and export GLTF_SEPARATE into piece staging folder
        obj.name = spec.out_stem
        obj.data.name = f"{spec.out_stem}_mesh"
        piece_stage = stage_dir / pid
        piece_stage.mkdir(parents=True, exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.gltf(
            filepath=str(piece_stage / f"{spec.out_stem}.gltf"),
            export_format="GLTF_SEPARATE",
            use_selection=True,
            export_image_format="AUTO",
            export_keep_originals=True,
            export_yup=True,
            export_apply=True,
            export_normals=True,
            export_tangents=True,
            export_texcoords=True,
            export_vertex_color="ACTIVE" if spec.kind == "tree" else "NONE",
            export_materials="EXPORT",
        )
        print(f"[BLENDER OK] {pid} -> {spec.out_stem}.gltf tris={sum(max(1, len(p.vertices)-2) for p in obj.data.polygons)}")


def _host_main(args: argparse.Namespace) -> int:
    piece_ids = args.only if args.only else list(DEFAULT_ACTIVE_IDS)
    for pid in piece_ids:
        if pid not in HERO_SPECS:
            print(f"ERROR: unknown piece id '{pid}'. Valid: {list(HERO_SPECS.keys())}", file=sys.stderr)
            return 2

    HERO_OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="norm_hero_") as tmp:
        stage_dir = Path(tmp)
        cmd = [
            "blender",
            "--background",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--stage-dir",
            str(stage_dir),
            "--only",
            *piece_ids,
        ]
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            return res.returncode

        for pid in piece_ids:
            spec = HERO_SPECS[pid]
            if spec.kind == "res_2f":
                slate_png = HERO_OUT_DIR / "hero_house_market_2f_albedo.png"
                terra_png = HERO_OUT_DIR / "hero_house_townhouse_2f_terra_albedo.png"
                if not slate_png.is_file() or not terra_png.is_file():
                    raise FileNotFoundError("Missing H3 slate/terra albedo PNGs for res_2f variant")
                gltf_path = stage_dir / pid / f"{spec.out_stem}.gltf"
                slate_glb = HERO_OUT_DIR / "hero_house_res_2f_slate.glb"
                _pack_gltf_to_glb(gltf_path, slate_glb, uri_overrides={0: slate_png.name})
                if slate_glb.stat().st_size > MAX_GLB_BYTES:
                    raise RuntimeError(f"{slate_glb.name} size {slate_glb.stat().st_size} B > {MAX_GLB_BYTES} B")
                _write_env_sidecar(HERO_OUT_DIR, "hero_house_res_2f_slate", "res_2f_slate", (spec.canon_whd[0], spec.canon_whd[2]))
                _write_glb_import(HERO_OUT_DIR, "hero_house_res_2f_slate")

                terra_glb = HERO_OUT_DIR / "hero_house_res_2f_terra.glb"
                _clone_glb_with_albedo(
                    slate_glb,
                    terra_glb,
                    "mat_hero_house_res_2f_terra",
                    "hero_house_townhouse_2f_terra_albedo",
                    terra_png.name,
                    "res_2f_terra",
                    (spec.canon_whd[0], spec.canon_whd[2]),
                )
                if terra_glb.stat().st_size > MAX_GLB_BYTES:
                    raise RuntimeError(f"{terra_glb.name} size {terra_glb.stat().st_size} B > {MAX_GLB_BYTES} B")
                print(
                    f"[RES_2F OK] {slate_glb.name} ({slate_glb.stat().st_size/1024:.1f} KiB) + "
                    f"{terra_glb.name} ({terra_glb.stat().st_size/1024:.1f} KiB)"
                )
                continue

            raw_png = stage_dir / f"{spec.out_stem}_raw.png"
            out_png = HERO_OUT_DIR / f"{spec.out_stem}_albedo.png"
            _downsample_png_1024(raw_png, out_png)
            _write_png_import(out_png)

            gltf_path = stage_dir / pid / f"{spec.out_stem}.gltf"
            glb_path = HERO_OUT_DIR / f"{spec.out_stem}.glb"
            if spec.kind == "tree":
                gltf_json = json.loads(gltf_path.read_text(encoding="utf-8"))
                uri_map: dict[int, str] = {}
                for idx, im in enumerate(gltf_json.get("images", [])):
                    src_uri = im.get("uri", "") or im.get("name", "")
                    if "genshin_leaves" in src_uri:
                        uri_map[idx] = LEAVES_EMERALD_REL
                    else:
                        uri_map[idx] = out_png.name
                _pack_gltf_to_glb(gltf_path, glb_path, uri_overrides=uri_map)
            else:
                _pack_gltf_to_glb(gltf_path, glb_path, uri_overrides={0: out_png.name})

            if glb_path.stat().st_size > MAX_GLB_BYTES:
                raise RuntimeError(f"{glb_path.name} size {glb_path.stat().st_size} B > {MAX_GLB_BYTES} B")

            _write_env_sidecar(HERO_OUT_DIR, spec.out_stem, spec.piece_id, (spec.canon_whd[0], spec.canon_whd[2]))
            _write_glb_import(HERO_OUT_DIR, spec.out_stem)
            print(f"[EXPORT OK] {glb_path.name} ({glb_path.stat().st_size/1024:.1f} KiB) + {out_png.name} ({out_png.stat().st_size/1024:.1f} KiB)")

            if pid == "h3_market_2f":
                _generate_h3_terracotta_variant(HERO_OUT_DIR, raw_png, stage_dir / "h3_roof_mask.pgm")

    if not args.skip_godot_import:
        godot_bin = shutil.which("godot-bg") or "/Users/pasitnusso/.local/bin/godot-bg"
        if os.path.isfile(godot_bin):
            print("[GODOT] Running --headless --import ...")
            imp = subprocess.run(
                [godot_bin, "--headless", "--path", str(WORKTREE_ROOT / "game-client"), "--import"],
                check=False,
            )
            if imp.returncode != 0:
                print(f"WARNING: godot --import exited {imp.returncode}", file=sys.stderr)

    if AUDIT_SCRIPT.is_file():
        audit = subprocess.run([sys.executable, str(AUDIT_SCRIPT), "--strict-3d"], check=False)
        if audit.returncode != 0:
            return audit.returncode
    return 0


def main() -> int:
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1 :]
    else:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser(description="Normalize Plate 4 Hero Kit GLBs into Maro Bell v3 hero/.")
    parser.add_argument("--only", nargs="+", default=None, help="Subset of piece IDs to process (e.g. h6_cliff).")
    parser.add_argument("--skip-godot-import", action="store_true", help="Skip Godot headless --import step.")
    parser.add_argument("--blender-worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--stage-dir", type=Path, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.blender_worker:
        try:
            _blender_run(args.only or list(DEFAULT_ACTIVE_IDS), args.stage_dir)
            return 0
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return 1

    return _host_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
