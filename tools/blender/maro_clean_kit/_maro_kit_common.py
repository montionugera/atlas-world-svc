"""Shared deterministic Blender 4.5 LTS utilities for Maro Bell Clean Asset Zoo."""

import math
from pathlib import Path
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

WORKTREE_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = WORKTREE_ROOT / "game-client" / "assets" / "models" / "env" / "maro-clean"

# Frozen material slot contract (Phase 2A/2C Godot binding keys)
FROZEN_MATERIALS = {
    "mat_ashlar": {"hex": "#E5D9C3", "roughness": 0.78},
    "mat_plaster": {"hex": "#F4ECE0", "roughness": 0.86},
    "mat_roof_slate": {"hex": "#2F4A7A", "roughness": 0.55},
    "mat_roof_terracotta": {"hex": "#C4603A", "roughness": 0.62},
    "mat_oak_timber": {"hex": "#4F3322", "roughness": 0.72},
    "mat_bark": {"hex": "#6D4A35", "roughness": 0.85},
    "mat_cobble": {"hex": "#DDD2BC", "roughness": 0.80},
    "mat_brass": {"hex": "#D9AE4E", "metallic": 0.86, "roughness": 0.26},
    "mat_wrought_iron": {"hex": "#2C3038", "metallic": 0.78, "roughness": 0.36},
    "mat_window_glow": {
        "hex": "#FFE4A0",
        "roughness": 0.15,
        "emission_hex": "#FFCC66",
        "emission_strength": 0.60,
    },
    "mat_fabric_blue": {"hex": "#2B5CA3", "roughness": 0.88},
    "mat_fabric_red": {"hex": "#B83B32", "roughness": 0.88},
    "mat_fabric_cream": {"hex": "#F5EFE2", "roughness": 0.88},
    "mat_maro_banner": {"hex": "#1D428A", "roughness": 0.85},
    "mat_hydrangea_purple": {"hex": "#9E78D8", "roughness": 0.82},
    "mat_hydrangea_pink": {"hex": "#E38AB8", "roughness": 0.82},
    "mat_water_basin": {"hex": "#26C2CC", "roughness": 0.10, "alpha": 0.85, "blend": True},
    "mat_water_jet": {"hex": "#A8F2FF", "roughness": 0.08, "alpha": 0.82, "blend": True},
    "mat_foliage_emerald": {"hex": "#4AA84A", "roughness": 0.65},
    "mat_foliage_blossom": {"hex": "#F2A7C3", "roughness": 0.65},
    "mat_canopy_core_emerald": {"hex": "#234B26", "roughness": 0.90},
    "mat_canopy_core_blossom": {"hex": "#B9627D", "roughness": 0.90},
    "mat_stone_plinth": {"hex": "#CFC0A5", "roughness": 0.82},
    "mat_roof_trim": {"hex": "#A94F31", "roughness": 0.64},
    "mat_lantern_glass": {
        "hex": "#FFCB70",
        "roughness": 0.14,
        "alpha": 0.58,
        "blend": True,
        "emission_hex": "#FFAE42",
        "emission_strength": 0.42,
    },
    "mat_ember_flame": {
        "hex": "#FF9C38",
        "roughness": 0.35,
        "emission_hex": "#FF8C24",
        "emission_strength": 1.15,
    },
    "mat_fabric_striped": {"hex": "#D8B6A4", "roughness": 0.86},
    "mat_produce_atlas": {"hex": "#D89A58", "roughness": 0.68},
    "mat_ivy": {"hex": "#336F3A", "roughness": 0.72},
    "mat_terrain_splat": {"hex": "#5E7B34", "roughness": 0.90},
    "mat_river_water": {"hex": "#1B7BA8", "roughness": 0.08, "alpha": 0.88, "blend": True},
    "mat_plaza_flagstone": {"hex": "#DFD4BE", "roughness": 0.78},
    "mat_stone_coping": {"hex": "#EFE5D2", "roughness": 0.74},
    "mat_roof_civic_indigo": {"hex": "#2E3E6E", "roughness": 0.56},
    "mat_bronze_bell": {"hex": "#A6864C", "metallic": 0.72, "roughness": 0.34},
    "mat_fabric_striped_blue": {"hex": "#2B5AA8", "roughness": 0.86},
    "mat_fabric_sail": {"hex": "#F0E6D2", "roughness": 0.84},
    "mat_cliff_rock": {"hex": "#6E767E", "roughness": 0.85},
    "mat_waterfall_cascade": {"hex": "#4AD2E6", "roughness": 0.14, "alpha": 0.88, "blend": True},
    "mat_guild_runner_royal": {"hex": "#1E428A", "roughness": 0.84},
    "mat_roof_maro_blue": {"hex": "#3E5684", "roughness": 0.62},
}


def srgb_hex_to_linear_rgb(hex_str: str) -> tuple[float, float, float]:
    h = hex_str.lstrip("#")
    vals = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    out = []
    for c in vals:
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2])


def g2b(gx: float, gy_up: float, gz_front: float) -> Vector:
    """Convert glTF (+Y up, +Z front) coordinates to Blender (+Z up, -Y front)."""
    return Vector((gx, -gz_front, gy_up))


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)


def get_material(name: str) -> bpy.types.Material:
    if name not in FROZEN_MATERIALS:
        raise ValueError(f"Unknown material slot '{name}' (not in frozen contract)")
    if name in bpy.data.materials:
        return bpy.data.materials[name]

    spec = FROZEN_MATERIALS[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    r, g, b = srgb_hex_to_linear_rgb(spec["hex"])
    alpha = spec.get("alpha", 1.0)
    bsdf.inputs["Base Color"].default_value = (r, g, b, alpha)
    bsdf.inputs["Metallic"].default_value = spec.get("metallic", 0.0)
    bsdf.inputs["Roughness"].default_value = spec.get("roughness", 0.75)
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if "emission_hex" in spec:
        er, eg, eb = srgb_hex_to_linear_rgb(spec["emission_hex"])
        bsdf.inputs["Emission Color"].default_value = (er, eg, eb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = spec.get("emission_strength", 1.0)

    if spec.get("blend"):
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
    return mat


def _normalize_rgba(
    rgb: tuple[float, float, float] | tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    if len(rgb) == 3:
        r, g, b = rgb
        a = 1.0
    elif len(rgb) == 4:
        r, g, b, a = rgb
    else:
        raise ValueError(f"Expected RGB or RGBA tuple, got len={len(rgb)}")
    return (
        max(0.0, min(1.0, float(r))),
        max(0.0, min(1.0, float(g))),
        max(0.0, min(1.0, float(b))),
        max(0.0, min(1.0, float(a))),
    )


def ensure_vcol_layer(
    bm: bmesh.types.BMesh,
    name: str = "Col",
    default: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
) -> bmesh.types.BMLayerItem:
    """Return existing color layer or create it and initialize all existing loops to default."""
    layer = bm.loops.layers.color.get(name)
    if layer is None:
        layer = bm.loops.layers.color.new(name)
        rgba = _normalize_rgba(default)
        for f in bm.faces:
            for loop in f.loops:
                loop[layer] = rgba
    return layer


def set_bm_vcol(
    bm: bmesh.types.BMesh,
    rgb: tuple[float, float, float] | tuple[float, float, float, float],
    name: str = "Col",
    faces: list[bmesh.types.BMFace] | None = None,
) -> None:
    """Assign a uniform vertex color to all (or selected) faces on bm."""
    rgba = _normalize_rgba(rgb)
    layer = ensure_vcol_layer(bm, name=name)
    target_faces = bm.faces if faces is None else faces
    for f in target_faces:
        for loop in f.loops:
            loop[layer] = rgba


def set_tmp_vcol(
    bm: bmesh.types.BMesh,
    rgb: tuple[float, float, float] | tuple[float, float, float, float],
    name: str = "Col",
) -> None:
    """Convenience helper to set vertex color on a temporary BMesh before merging."""
    set_bm_vcol(bm, rgb, name=name)


def mul_bm_vcol_by_part(
    bm: bmesh.types.BMesh,
    part_index: int,
    min_mul: float = 0.92,
    max_mul: float = 1.04,
    warm_shift: float = 0.025,
    faces: list[bmesh.types.BMFace] | None = None,
    name: str = "Col",
) -> None:
    """Apply deterministic per-part value and slight warm/cool shift to Col on bm."""
    layer = ensure_vcol_layer(bm, name=name, default=(1.0, 1.0, 1.0, 1.0))
    idx = int(part_index) & 0x7FFFFFFF
    h1 = ((idx * 1103515245 + 12345) & 0x7FFFFFFF) / float(0x7FFFFFFF)
    h2 = ((idx * 2246822519 + 3266489917) & 0x7FFFFFFF) / float(0x7FFFFFFF)
    lum = min_mul + (max_mul - min_mul) * h1
    warm = (h2 * 2.0 - 1.0) * warm_shift
    r_mul = max(0.0, lum + warm)
    g_mul = max(0.0, lum + warm * 0.25)
    b_mul = max(0.0, lum - warm * 0.75)

    target_faces = bm.faces if faces is None else faces
    for f in target_faces:
        for loop in f.loops:
            c = loop[layer]
            loop[layer] = (
                max(0.0, min(1.0, c[0] * r_mul)),
                max(0.0, min(1.0, c[1] * g_mul)),
                max(0.0, min(1.0, c[2] * b_mul)),
                c[3],
            )


def merge_tmp_bm(
    dst: bmesh.types.BMesh,
    src: bmesh.types.BMesh,
    mat_idx: int = 0,
    preserve_uv: bool = False,
    default_vcol: tuple[float, float, float] | tuple[float, float, float, float] | None = None,
) -> None:
    bmesh.ops.recalc_face_normals(src, faces=src.faces)
    src_uv = (src.loops.layers.uv.get("UVMap") or src.loops.layers.uv.active) if preserve_uv else None
    dst_uv = (dst.loops.layers.uv.get("UVMap") or dst.loops.layers.uv.new("UVMap")) if src_uv is not None else None

    src_col = src.loops.layers.color.get("Col") or src.loops.layers.color.active
    dst_col = dst.loops.layers.color.get("Col")
    if dst_col is None and (src_col is not None or default_vcol is not None):
        dst_col = ensure_vcol_layer(dst, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    fill_rgba = _normalize_rgba(default_vcol) if default_vcol is not None else (1.0, 1.0, 1.0, 1.0)

    vert_map = {v: dst.verts.new(v.co) for v in src.verts}
    for f in src.faces:
        try:
            nf = dst.faces.new([vert_map[v] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = f.smooth
            if src_uv is not None and dst_uv is not None:
                for sl, dl in zip(f.loops, nf.loops):
                    dl[dst_uv].uv = sl[src_uv].uv
            if dst_col is not None:
                if src_col is not None:
                    for sl, dl in zip(f.loops, nf.loops):
                        dl[dst_col] = sl[src_col]
                else:
                    for dl in nf.loops:
                        dl[dst_col] = fill_rgba
        except ValueError:
            pass
    src.free()


def add_bm_box_beveled(
    bm: bmesh.types.BMesh,
    center_b: tuple[float, float, float] | Vector,
    size_b: tuple[float, float, float],
    bevel: float = 0.02,
    segments: int = 1,
    mat_idx: int = 0,
    rot_euler_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth: bool = False,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    sx, sy, sz = size_b
    if sx <= 1e-5 or sy <= 1e-5 or sz <= 1e-5:
        return
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    bmesh.ops.scale(tmp, vec=(sx, sy, sz), verts=tmp.verts)
    eff_bevel = min(bevel, 0.42 * min(sx, sy, sz))
    if eff_bevel > 1e-4:
        bmesh.ops.bevel(
            tmp,
            geom=list(tmp.edges),
            offset=eff_bevel,
            offset_type="OFFSET",
            segments=segments,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    if any(abs(a) > 1e-6 for a in rot_euler_b):
        rot_m = Euler(rot_euler_b, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(tmp, matrix=rot_m, verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=Vector(center_b), verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = smooth
    if vcol_rgb is not None:
        set_bm_vcol(tmp, vcol_rgb)
    merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def add_bm_prism_extrude(
    bm: bmesh.types.BMesh,
    pts_2d: list[tuple[float, float]],
    z0: float,
    z1: float,
    bevel: float = 0.015,
    segments: int = 1,
    mat_idx: int = 0,
    rot_matrix: Matrix | None = None,
    translate_b: Vector | tuple[float, float, float] = (0.0, 0.0, 0.0),
    smooth: bool = False,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    """Extrude a 2D XY polygon from z0 to z1 in Blender space with clean edge bevels."""
    tmp = bmesh.new()
    bottom_verts = [tmp.verts.new((x, y, z0)) for (x, y) in pts_2d]
    top_verts = [tmp.verts.new((x, y, z1)) for (x, y) in pts_2d]
    tmp.faces.new(list(reversed(bottom_verts)))
    tmp.faces.new(top_verts)
    n = len(pts_2d)
    for i in range(n):
        j = (i + 1) % n
        tmp.faces.new([bottom_verts[i], bottom_verts[j], top_verts[j], top_verts[i]])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if bevel > 1e-4:
        bmesh.ops.bevel(
            tmp,
            geom=list(tmp.edges),
            offset=bevel,
            offset_type="OFFSET",
            segments=segments,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    if rot_matrix is not None:
        bmesh.ops.transform(tmp, matrix=rot_matrix, verts=tmp.verts)
    if Vector(translate_b).length > 1e-6:
        bmesh.ops.translate(tmp, vec=Vector(translate_b), verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = smooth
    if vcol_rgb is not None:
        set_bm_vcol(tmp, vcol_rgb)
    merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def add_bm_lathe(
    bm: bmesh.types.BMesh,
    profile_rz: list[tuple[float, float]],
    segments: int = 16,
    center_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat_idx: int = 0,
    cap_bottom: bool = True,
    cap_top: bool = True,
    phase_offset: float = 0.0,
    smooth: bool = True,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    """Revolve (radius, z) profile around local Z axis."""
    tmp = bmesh.new()
    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segments):
            ang = phase_offset + (2.0 * math.pi * s) / segments
            ring.append(tmp.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        rings.append(ring)

    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]])

    if cap_bottom and profile_rz[0][0] > 1e-4:
        tmp.faces.new(list(reversed(rings[0])))
    if cap_top and profile_rz[-1][0] > 1e-4:
        tmp.faces.new(rings[-1])

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bmesh.ops.translate(tmp, vec=Vector(center_b), verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = smooth
    if vcol_rgb is not None:
        set_bm_vcol(tmp, vcol_rgb)
    merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def add_bm_ring_beveled(
    bm: bmesh.types.BMesh,
    outer_r: float,
    inner_r: float,
    half_t: float,
    bevel: float = 0.008,
    segments: int = 48,
    center_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_matrix: Matrix | None = None,
    mat_idx: int = 0,
    smooth: bool = True,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    """Build a crisp machined ring with an 8-point chamfered rectangular section."""
    b = min(bevel, 0.4 * (outer_r - inner_r), 0.4 * half_t)
    section = [
        (inner_r + b, -half_t),
        (outer_r - b, -half_t),
        (outer_r, -half_t + b),
        (outer_r, half_t - b),
        (outer_r - b, half_t),
        (inner_r + b, half_t),
        (inner_r, half_t - b),
        (inner_r, -half_t + b),
    ]
    tmp = bmesh.new()
    rings = []
    for s in range(segments):
        ang = (2.0 * math.pi * s) / segments
        ca, sa = math.cos(ang), math.sin(ang)
        loop = [tmp.verts.new((r * ca, r * sa, z)) for (r, z) in section]
        rings.append(loop)

    m = len(section)
    for s in range(segments):
        sn = (s + 1) % segments
        for k in range(m):
            kn = (k + 1) % m
            tmp.faces.new([rings[s][k], rings[sn][k], rings[sn][kn], rings[s][kn]])

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if rot_matrix is not None:
        bmesh.ops.transform(tmp, matrix=rot_matrix, verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=Vector(center_b), verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = smooth
    if vcol_rgb is not None:
        set_bm_vcol(tmp, vcol_rgb)
    merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def add_bm_tube(
    bm: bmesh.types.BMesh,
    points_b: list[Vector],
    radii: list[float],
    segments: int = 10,
    mat_idx: int = 0,
    cap_start: bool = True,
    cap_end: bool = True,
    smooth: bool = True,
    uv_flow_v: bool = False,
    uv_mode: str = "none",
    flip_v: bool = False,
    v_scale_m: float = 1.5,
    u_scale_m: float = 0.8,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    """Sweep a circular cross-section along points_b using twist-free parallel transport."""
    if len(points_b) < 2:
        return
    if uv_mode not in ("none", "normalized", "world_flow"):
        raise ValueError(f"Unsupported uv_mode='{uv_mode}' (expected 'none'|'normalized'|'world_flow')")
    eff_uv_mode = "normalized" if (uv_flow_v and uv_mode == "none") else uv_mode
    has_uv = eff_uv_mode != "none"

    tmp = bmesh.new()
    uv_layer = tmp.loops.layers.uv.new("UVMap") if has_uv else None

    tangents = []
    for i in range(len(points_b)):
        if i == 0:
            t = points_b[1] - points_b[0]
        elif i == len(points_b) - 1:
            t = points_b[-1] - points_b[-2]
        else:
            t = points_b[i + 1] - points_b[i - 1]
        if t.length < 1e-6:
            t = Vector((0.0, 0.0, 1.0))
        tangents.append(t.normalized())

    t0 = tangents[0]
    ref = Vector((1.0, 0.0, 0.0)) if abs(t0.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    n_vec = t0.cross(ref).normalized()
    b_vec = t0.cross(n_vec).normalized()

    rings = []
    for idx, (pt, rad, tang) in enumerate(zip(points_b, radii, tangents)):
        if idx > 0:
            prev_t = tangents[idx - 1]
            axis = prev_t.cross(tang)
            if axis.length > 1e-6:
                ang = prev_t.angle(tang)
                rot = Matrix.Rotation(ang, 3, axis.normalized())
                n_vec = (rot @ n_vec).normalized()
                b_vec = tang.cross(n_vec).normalized()
        ring = []
        for s in range(segments):
            theta = (2.0 * math.pi * s) / segments
            offset = (n_vec * math.cos(theta) + b_vec * math.sin(theta)) * rad
            ring.append(tmp.verts.new(pt + offset))
        rings.append(ring)

    n_rings = len(rings)
    if eff_uv_mode == "normalized":
        v_rings = [
            (1.0 - k / float(n_rings - 1)) if flip_v else (k / float(n_rings - 1))
            for k in range(n_rings)
        ]
        u_repeats = 1.0
    elif eff_uv_mode == "world_flow":
        cum_s = [0.0]
        for i in range(1, len(points_b)):
            cum_s.append(cum_s[-1] + (Vector(points_b[i]) - Vector(points_b[i - 1])).length)
        total_s = cum_s[-1]
        inv_v = 1.0 / max(v_scale_m, 1e-4)
        v_rings = [((total_s - s_val) * inv_v) if flip_v else (s_val * inv_v) for s_val in cum_s]
        avg_r = sum(radii) / max(1, len(radii))
        u_repeats = float(max(1, round((2.0 * math.pi * avg_r) / max(u_scale_m, 1e-4))))
    else:
        v_rings = []
        u_repeats = 1.0

    for k in range(n_rings - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            f = tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
            if uv_layer is not None:
                v0, v1 = v_rings[k], v_rings[k + 1]
                u0 = (s / float(segments)) * u_repeats
                u1 = ((s + 1) / float(segments)) * u_repeats
                uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                for loop, uv in zip(f.loops, uvs):
                    loop[uv_layer].uv = uv

    if cap_start and radii[0] > 1e-4:
        f = tmp.faces.new(list(reversed(rings[0])))
        if uv_layer is not None:
            if eff_uv_mode == "world_flow":
                cap_r = radii[0] / max(u_scale_m, 1e-4)
                for idx_l, loop in enumerate(f.loops):
                    ang = (2.0 * math.pi * (segments - 1 - idx_l)) / segments
                    loop[uv_layer].uv = (0.5 + cap_r * math.cos(ang), 0.5 + cap_r * math.sin(ang))
            else:
                for loop in f.loops:
                    loop[uv_layer].uv = (0.5, v_rings[0])
    if cap_end and radii[-1] > 1e-4:
        f = tmp.faces.new(rings[-1])
        if uv_layer is not None:
            if eff_uv_mode == "world_flow":
                cap_r = radii[-1] / max(u_scale_m, 1e-4)
                for idx_l, loop in enumerate(f.loops):
                    ang = (2.0 * math.pi * idx_l) / segments
                    loop[uv_layer].uv = (0.5 + cap_r * math.cos(ang), 0.5 + cap_r * math.sin(ang))
            else:
                for loop in f.loops:
                    loop[uv_layer].uv = (0.5, v_rings[-1])

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    for f in tmp.faces:
        f.smooth = smooth
    if vcol_rgb is not None:
        set_bm_vcol(tmp, vcol_rgb)
    merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=has_uv)


def bake_ground_contact_ao(
    bm: bmesh.types.BMesh,
    ground_z_b: float = 0.0,
    height_m: float = 0.15,
    min_ao: float = 0.58,
) -> None:
    """Multiply Col.rgb smoothly near ground_z_b..ground_z_b+height_m for contact grounding AO."""
    col_layer = ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    h = max(height_m, 1e-4)
    min_ao_clamped = max(0.0, min(1.0, min_ao))
    top_z = ground_z_b + h
    for f in bm.faces:
        for loop in f.loops:
            z = loop.vert.co.z
            if z <= top_z:
                t = max(0.0, min(1.0, (z - ground_z_b) / h))
                s = t * t * (3.0 - 2.0 * t)
                ao = min_ao_clamped + (1.0 - min_ao_clamped) * s
                c = loop[col_layer]
                loop[col_layer] = (c[0] * ao, c[1] * ao, c[2] * ao, c[3])


def _eval_z_bands(
    z: float,
    z_bands: list[tuple[float, float, float] | tuple[float, float, float, str | int]],
) -> float:
    ao = 1.0
    for band in z_bands:
        if len(band) == 3:
            z0, z1, min_ao = band
            direction: str | int = "down"
        elif len(band) == 4:
            z0, z1, min_ao, direction = band
        else:
            raise ValueError(f"Expected 3- or 4-tuple z_band, got {band!r}")
        lo, hi = (z0, z1) if z0 <= z1 else (z1, z0)
        if lo <= z <= hi:
            span = max(hi - lo, 1e-4)
            min_clamped = max(0.0, min(1.0, min_ao))
            if direction in ("down", "under", "top", -1):
                t = (hi - z) / span
            elif direction in ("up", "ground", "bottom", 1):
                t = (z - lo) / span
            elif direction in ("mid", "center", "band", 0):
                t = min(1.0, abs(z - 0.5 * (lo + hi)) / (0.5 * span))
            else:
                raise ValueError(f"Unsupported z_band direction '{direction}'")
            t = max(0.0, min(1.0, t))
            s = t * t * (3.0 - 2.0 * t)
            ao = min(ao, min_clamped + (1.0 - min_clamped) * s)
    return ao


def bake_cavity_and_band_ao(
    bm: bmesh.types.BMesh,
    cavity_strength: float = 0.24,
    z_bands: list[tuple[float, float, float] | tuple[float, float, float, str | int]] | None = None,
) -> None:
    """Bake concave edge-dihedral cavity AO and optional Z-band overhang AO into Col."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    col_layer = ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    bm.normal_update()

    strength = max(0.0, min(0.95, cavity_strength))
    vert_cavity: dict[bmesh.types.BMVert, float] = {}
    if strength > 1e-5:
        for v in bm.verts:
            max_conc = 0.0
            for e in v.link_edges:
                if len(e.link_faces) != 2:
                    continue
                f0, f1 = e.link_faces[0], e.link_faces[1]
                n0, n1 = f0.normal, f1.normal
                if n0.length_squared <= 1e-8 or n1.length_squared <= 1e-8:
                    continue
                c0 = f0.calc_center_median()
                c1 = f1.calc_center_median()
                if (c0 - c1).dot(n0 - n1) < -1e-6:
                    conc = max(0.0, min(1.0, 1.0 - n0.dot(n1)))
                    if conc > max_conc:
                        max_conc = conc
            if max_conc > 0.0:
                vert_cavity[v] = 1.0 - strength * max_conc

    for f in bm.faces:
        for loop in f.loops:
            ao = vert_cavity.get(loop.vert, 1.0)
            if z_bands:
                ao *= _eval_z_bands(loop.vert.co.z, z_bands)
            if ao < 0.9999:
                c = loop[col_layer]
                loop[col_layer] = (
                    max(0.0, min(1.0, c[0] * ao)),
                    max(0.0, min(1.0, c[1] * ao)),
                    max(0.0, min(1.0, c[2] * ao)),
                    c[3],
                )


def _normalize_mat_indices(mat_indices: set[int] | list[int] | tuple[int, ...] | int | None) -> set[int] | None:
    if mat_indices is None:
        return None
    if isinstance(mat_indices, int):
        return {mat_indices}
    return set(mat_indices)


def apply_slope_aligned_uv(
    bm: bmesh.types.BMesh,
    mat_indices: set[int] | int,
    origin_b: Vector | tuple[float, float, float],
    u_axis_b: Vector | tuple[float, float, float],
    v_axis_b: Vector | tuple[float, float, float],
    scale_u: float = 1.6,
    scale_v: float = 1.6,
) -> None:
    """Project faces matching mat_indices onto local slope axes (u_axis_b, v_axis_b)."""
    mats = _normalize_mat_indices(mat_indices)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    orig = Vector(origin_b)
    u_ax = Vector(u_axis_b).normalized()
    v_ax = Vector(v_axis_b).normalized()
    inv_u = 1.0 / max(scale_u, 1e-4)
    inv_v = 1.0 / max(scale_v, 1e-4)
    for f in bm.faces:
        if mats is None or f.material_index in mats:
            for loop in f.loops:
                d = loop.vert.co - orig
                loop[uv_layer].uv = (d.dot(u_ax) * inv_u, d.dot(v_ax) * inv_v)


def apply_planar_uv(
    bm: bmesh.types.BMesh,
    mat_indices: set[int] | int | None = None,
    origin_b: Vector | tuple[float, float, float] = (0.0, 0.0, 0.0),
    u_axis_b: Vector | tuple[float, float, float] = (1.0, 0.0, 0.0),
    v_axis_b: Vector | tuple[float, float, float] = (0.0, 1.0, 0.0),
    u_range: tuple[float, float] = (0.0, 1.0),
    v_range: tuple[float, float] = (0.0, 1.0),
    span_u: float = 1.0,
    span_v: float = 1.0,
    faces: list[bmesh.types.BMFace] | None = None,
) -> None:
    """Project faces along planar (u_axis_b, v_axis_b) spans into explicit (u_range, v_range)."""
    mats = _normalize_mat_indices(mat_indices)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    orig = Vector(origin_b)
    u_ax = Vector(u_axis_b).normalized()
    v_ax = Vector(v_axis_b).normalized()
    inv_su = 1.0 / max(span_u, 1e-4)
    inv_sv = 1.0 / max(span_v, 1e-4)
    du = u_range[1] - u_range[0]
    dv = v_range[1] - v_range[0]
    target_faces = bm.faces if faces is None else faces
    for f in target_faces:
        if mats is None or f.material_index in mats:
            for loop in f.loops:
                d = loop.vert.co - orig
                tu = d.dot(u_ax) * inv_su
                tv = d.dot(v_ax) * inv_sv
                loop[uv_layer].uv = (u_range[0] + tu * du, v_range[0] + tv * dv)


def apply_atlas_box_uv(
    bm: bmesh.types.BMesh,
    uv_rect: tuple[float, float, float, float],
    scale_m: float = 0.25,
    mat_indices: set[int] | int | None = None,
    faces: list[bmesh.types.BMFace] | None = None,
) -> None:
    """Box-project faces wrapped into [0, 1] and remapped into an atlas rect (u0, v0, u1, v1)."""
    u0, v0, u1, v1 = uv_rect
    du, dv = u1 - u0, v1 - v0
    mats = _normalize_mat_indices(mat_indices)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    bm.normal_update()
    inv = 1.0 / max(scale_m, 1e-4)
    target_faces = bm.faces if faces is None else faces
    for f in target_faces:
        if mats is not None and f.material_index not in mats:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        # Project using face centroid anchor so wrapped coords stay inside [0, 1] without crossing seams
        c = f.calc_center_median()
        for loop in f.loops:
            d = loop.vert.co - c
            if az >= ax and az >= ay:
                lu, lv = d.x * inv + 0.5, d.y * inv + 0.5
            elif ay >= ax and ay >= az:
                lu, lv = d.x * inv + 0.5, d.z * inv + 0.5
            else:
                lu, lv = d.y * inv + 0.5, d.z * inv + 0.5
            lu = max(0.0, min(1.0, lu))
            lv = max(0.0, min(1.0, lv))
            loop[uv_layer].uv = (u0 + lu * du, v0 + lv * dv)


def apply_world_box_uv(
    bm: bmesh.types.BMesh,
    scale_m: float = 2.0,
    skip_mat_indices: set[int] | int | None = None,
) -> None:
    """Assign world-scale box projection UVs (1 UV unit = scale_m metres)."""
    skip_mats = _normalize_mat_indices(skip_mat_indices)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    inv = 1.0 / max(scale_m, 1e-4)
    for f in bm.faces:
        if skip_mats is not None and f.material_index in skip_mats:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * inv, co.y * inv
            elif ay >= ax and ay >= az:
                u, v = co.x * inv, co.z * inv
            else:
                u, v = co.y * inv, co.z * inv
            loop[uv_layer].uv = (u, v)


def finalize_mesh_object(
    name: str,
    bm: bmesh.types.BMesh,
    mat_names: list[str],
    smooth_sharp_angle_deg: float | None = 40.0,
    box_uv_scale: float | None = 2.0,
    preserve_existing_uv: bool = False,
    preserve_uv_mats: set[int] | None = None,
    ground_ao_height: float | None = None,
    ground_ao_z: float = 0.0,
    ground_ao_min: float = 0.58,
    recalc_normals: bool = True,
) -> bpy.types.Object:
    """Clean, ensure Col VCOL, triangulate ngons, split sharp edges, assign UVs & materials."""
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    if ground_ao_height is not None and ground_ao_height > 0.0:
        bake_ground_contact_ao(bm, ground_z_b=ground_ao_z, height_m=ground_ao_height, min_ao=ground_ao_min)

    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)

    if box_uv_scale is not None and not preserve_existing_uv:
        apply_world_box_uv(bm, scale_m=box_uv_scale, skip_mat_indices=preserve_uv_mats)

    if smooth_sharp_angle_deg is not None:
        thresh = math.radians(smooth_sharp_angle_deg)
        bm.edges.ensure_lookup_table()
        sharp = [
            e
            for e in bm.edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh
        ]
        if sharp:
            bmesh.ops.split_edges(bm, edges=sharp)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if "Col" in mesh.color_attributes:
        col_attr = mesh.color_attributes["Col"]
        mesh.color_attributes.active_color = col_attr
        if hasattr(mesh.color_attributes, "render_color_index"):
            mesh.color_attributes.render_color_index = list(mesh.color_attributes).index(col_attr)

    for m_name in mat_names:
        mesh.materials.append(get_material(m_name))

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export_glb(
    objects: list[bpy.types.Object],
    filename: str,
    expected_min_y: float = 0.0,
    min_y_tol: float = 0.02,
) -> Path:
    """Validate grounding & export plain glTF 2.0 GLB with Blender 4.5 settings."""
    if not objects:
        raise RuntimeError(f"No objects provided for export {filename}")

    bpy.ops.object.select_all(action="DESELECT")
    min_x = min_y_g = min_z_g = float("inf")
    max_x = max_y_g = max_z_g = float("-inf")
    total_tris = 0

    for obj in objects:
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        me = obj.data
        total_tris += sum(max(1, len(p.vertices) - 2) for p in me.polygons)
        for v in me.vertices:
            w = obj.matrix_world @ v.co
            gx, gy_up, gz_front = w.x, w.z, -w.y
            min_x, max_x = min(min_x, gx), max(max_x, gx)
            min_y_g, max_y_g = min(min_y_g, gy_up), max(max_y_g, gy_up)
            min_z_g, max_z_g = min(min_z_g, gz_front), max(max_z_g, gz_front)

    if abs(min_y_g - expected_min_y) > min_y_tol:
        raise RuntimeError(
            f"{filename}: min_y={min_y_g:.4f}m violates expected {expected_min_y:.4f}m ± {min_y_tol}m"
        )

    out_path = OUT_DIR / filename
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        use_selection=True,
        export_format="GLB",
        export_apply=True,
        export_draco_mesh_compression_enable=False,
        export_normals=True,
        export_tangents=True,
        export_texcoords=True,
        export_vertex_color="ACTIVE",
        export_active_vertex_color_when_no_material=True,
        export_yup=True,
        export_materials="EXPORT",
    )

    size_bytes = out_path.stat().st_size
    size_mib = size_bytes / (1024.0 * 1024.0)
    if size_mib > 3.0:
        raise RuntimeError(f"{filename}: {size_mib:.2f} MiB exceeds 3.00 MiB budget")

    print(
        f"[EXPORT OK] {filename}: tris≈{total_tris}, size={size_bytes/1024:.1f} KiB, "
        f"gltf_bounds=({min_x:.3f}..{max_x:.3f}, y={min_y_g:.3f}..{max_y_g:.3f}, z={min_z_g:.3f}..{max_z_g:.3f})"
    )
    return out_path
