"""Phase 2D / M1 Stage 1: Build 8 Clean Modular Props & Terrace Stairs GLBs (Blender 4.5 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - curb_border_straight.glb    (4.0m L x 0.30m W x 0.12m H + -0.08m skirt, VCOL + ground AO)
  - terrace_stairs_120cm.glb    (6.4m W x 4.6m D x 1.20m H + -0.12m skirt, 6 steps, VCOL + cavity/ground AO)
  - street_lantern_clean.glb    (3.14m H octagonal stone plinth + slim wrought-iron post/scroll/ribs + translucent glass + flame, 800-1,050 tris)
  - plaza_bench_clean.glb       (1.85m W x 0.56m D x 0.88m H, <= 900 tris, VCOL + ground AO)
  - market_stall_clean.glb      (<= 3,500 tris, single 16x10 curved hemmed striped awning, 4 sculpted produce in 2x2 atlas, balance scale, cloth, jars, floor basket)
  - maro_bell_banner_clean.glb  (3.85m H oak post + iron loops + billowing banner, VCOL + ground AO)
  - hydrangea_planter_clean.glb (1.40m W x 0.72m D box + core + cupped cluster cards, all primitives VCOL=True)
  - tree_planter_bed_clean.glb  (octagonal beveled stone curb r=1.04..1.38m, y=-0.04..0.24m + dark soil + 14 fallen petal cards)
"""

import math
import os
import sys
import traceback
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(__file__))
import _maro_kit_common as kit


def _hash01(idx: int, seed: int) -> float:
    x = math.sin(idx * 12.9898 + seed * 78.233) * 43758.5453
    return x - math.floor(x)


def _box_g(
    bm: bmesh.types.BMesh,
    gx0: float,
    gx1: float,
    gy0: float,
    gy1: float,
    gz0: float,
    gz1: float,
    bevel: float = 0.015,
    mat_idx: int = 0,
    rot_euler_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    vcol_rgb: tuple[float, float, float] | None = None,
    part_idx: int | None = None,
    min_mul: float = 0.92,
    max_mul: float = 1.04,
    warm_shift: float = 0.025,
) -> None:
    cx, cy, cz = 0.5 * (gx0 + gx1), 0.5 * (gy0 + gy1), 0.5 * (gz0 + gz1)
    size_b = (abs(gx1 - gx0), abs(gz1 - gz0), abs(gy1 - gy0))
    if part_idx is None:
        kit.add_bm_box_beveled(
            bm, kit.g2b(cx, cy, cz), size_b, bevel=bevel, mat_idx=mat_idx, rot_euler_b=rot_euler_b, vcol_rgb=vcol_rgb
        )
        return
    tmp = bmesh.new()
    kit.add_bm_box_beveled(
        tmp, kit.g2b(cx, cy, cz), size_b, bevel=bevel, mat_idx=0, rot_euler_b=rot_euler_b, vcol_rgb=vcol_rgb
    )
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=min_mul, max_mul=max_mul, warm_shift=warm_shift)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def _box_oriented(
    bm: bmesh.types.BMesh,
    center_b: Vector,
    size_b: tuple[float, float, float],
    bevel: float = 0.010,
    mat_idx: int = 0,
    rot_euler_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    vcol_rgb: tuple[float, float, float] | None = None,
    part_idx: int | None = None,
    min_mul: float = 0.92,
    max_mul: float = 1.04,
    warm_shift: float = 0.025,
) -> None:
    if part_idx is None:
        kit.add_bm_box_beveled(
            bm, center_b, size_b, bevel=bevel, mat_idx=mat_idx, rot_euler_b=rot_euler_b, vcol_rgb=vcol_rgb
        )
        return
    tmp = bmesh.new()
    kit.add_bm_box_beveled(
        tmp, center_b, size_b, bevel=bevel, mat_idx=0, rot_euler_b=rot_euler_b, vcol_rgb=vcol_rgb
    )
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=min_mul, max_mul=max_mul, warm_shift=warm_shift)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def bake_metal_sheen_vcol(
    bm: bmesh.types.BMesh,
    mat_indices: set[int] | int,
    z_lo: float = 0.0,
    z_hi: float = 3.5,
) -> None:
    """Apply smooth 0.82..1.00 height + radial + upward-normal sheen Col variation to metal faces."""
    mats = {mat_indices} if isinstance(mat_indices, int) else set(mat_indices)
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    bm.normal_update()
    span = max(z_hi - z_lo, 1e-4)
    for f in bm.faces:
        if f.material_index not in mats:
            continue
        for loop in f.loops:
            co = loop.vert.co
            t_z = max(0.0, min(1.0, (co.z - z_lo) / span))
            t_r = min(1.0, math.hypot(co.x, co.y) / 2.2)
            nrm_up = 0.5 + 0.25 * (f.normal.z + loop.vert.normal.z)
            sheen = max(0.82, min(1.00, 0.82 + 0.09 * t_z + 0.04 * (1.0 - t_r) + 0.05 * nrm_up))
            warm = 0.015 * (nrm_up - 0.5)
            c = loop[col_layer]
            loop[col_layer] = (
                max(0.0, min(1.0, c[0] * min(1.0, sheen + warm))),
                max(0.0, min(1.0, c[1] * sheen)),
                max(0.0, min(1.0, c[2] * max(0.0, sheen - warm))),
                c[3],
            )


def build_curb_border() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    _box_g(bm, -2.00, 2.00, -0.08, 0.02, -0.145, 0.145, bevel=0.008, mat_idx=0, vcol_rgb=(0.76, 0.75, 0.74))
    for i in range(8):
        x0 = -2.00 + i * 0.50 + (0.003 if i > 0 else 0.0)
        x1 = -2.00 + (i + 1) * 0.50 - (0.003 if i < 7 else 0.0)
        dy = 0.003 * math.sin(i * 2.1)
        dz = 0.003 * math.cos(i * 1.7)
        _box_g(
            bm, x0, x1, 0.00, 0.12 + dy, -0.15 + dz, 0.15 + dz,
            bevel=0.025, mat_idx=0, part_idx=10 + i, min_mul=0.91, max_mul=1.05, warm_shift=0.028,
        )

    obj = kit.finalize_mesh_object(
        "CurbBorderStraight",
        bm,
        ["mat_ashlar"],
        smooth_sharp_angle_deg=35.0,
        box_uv_scale=2.0,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.60,
    )
    kit.export_glb([obj], "curb_border_straight.glb", expected_min_y=-0.08, min_y_tol=0.01)


def build_terrace_stairs() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    _box_g(bm, -3.20, 3.20, -0.12, 0.04, -2.30, 2.30, bevel=0.010, mat_idx=0, vcol_rgb=(0.76, 0.75, 0.74))
    _box_g(bm, -3.20, 3.20, 0.00, 1.12, -2.30, 0.14, bevel=0.020, mat_idx=0, part_idx=1)
    _box_g(bm, -3.20, -1.40, 0.00, 1.12, 0.14, 2.30, bevel=0.020, mat_idx=0, part_idx=2)
    _box_g(bm, 1.40, 3.20, 0.00, 1.12, 0.14, 2.30, bevel=0.020, mat_idx=0, part_idx=3)

    _box_g(bm, -3.16, 3.16, 1.12, 1.20, -2.26, 0.14, bevel=0.012, mat_idx=1, part_idx=4)
    _box_g(bm, -3.16, -1.42, 1.12, 1.20, 0.14, 2.26, bevel=0.012, mat_idx=1, part_idx=5)
    _box_g(bm, 1.42, 3.16, 1.12, 1.20, 0.14, 2.26, bevel=0.012, mat_idx=1, part_idx=6)

    _box_g(bm, -3.25, 3.25, 1.08, 1.20, -2.35, -2.24, bevel=0.018, mat_idx=0, part_idx=7)
    _box_g(bm, -3.25, -3.14, 1.08, 1.20, -2.30, 2.35, bevel=0.018, mat_idx=0, part_idx=8)
    _box_g(bm, 3.14, 3.25, 1.08, 1.20, -2.30, 2.35, bevel=0.018, mat_idx=0, part_idx=9)
    _box_g(bm, -3.25, -1.40, 1.08, 1.20, 2.24, 2.35, bevel=0.018, mat_idx=0, part_idx=10)
    _box_g(bm, 1.40, 3.25, 1.08, 1.20, 2.24, 2.35, bevel=0.018, mat_idx=0, part_idx=11)

    p_idx = 20
    for px in (-3.04, 3.04):
        for pz in (-2.14, 2.14):
            _box_g(bm, px - 0.18, px + 0.18, 1.20, 1.78, pz - 0.18, pz + 0.18, bevel=0.018, mat_idx=0, part_idx=p_idx)
            _box_g(bm, px - 0.21, px + 0.21, 1.78, 1.86, pz - 0.21, pz + 0.21, bevel=0.015, mat_idx=0, part_idx=p_idx + 1)
            p_idx += 2
    for sx in (-1.0, 1.0):
        px = sx * 1.54
        _box_g(bm, px - 0.16, px + 0.16, 1.20, 1.78, 2.02, 2.34, bevel=0.018, mat_idx=0, part_idx=p_idx)
        _box_g(bm, min(sx * 1.54, sx * 3.04), max(sx * 1.54, sx * 3.04), 1.60, 1.72, 2.08, 2.26, bevel=0.014, mat_idx=0, part_idx=p_idx + 1)
        p_idx += 2
        for bx in (sx * 1.95, sx * 2.32, sx * 2.68):
            _box_g(bm, bx - 0.06, bx + 0.06, 1.20, 1.60, 2.11, 2.23, bevel=0.010, mat_idx=0, part_idx=p_idx)
            p_idx += 1

    for s in range(6):
        y_top = (s + 1) * 0.20
        z_front = 2.30 - s * 0.36
        z_back = z_front - 0.36
        # Recessed shaded riser
        _box_g(bm, -1.40, 1.40, 0.00, y_top - 0.055, z_back - 0.04, z_front - 0.02, bevel=0.010, mat_idx=0, vcol_rgb=(0.76, 0.75, 0.74))
        # Flat cobble tread pad behind bullnose
        _box_g(bm, -1.40, 1.40, y_top - 0.060, y_top, z_back - 0.02, z_front - 0.030, bevel=0.010, mat_idx=1, part_idx=51 + s * 2)
        # Bright sunlit 4.5cm overhanging ashlar bullnose nosing
        _box_g(bm, -1.40, 1.40, y_top - 0.065, y_top, z_front - 0.035, z_front + 0.045, bevel=0.016, mat_idx=0, vcol_rgb=(1.04, 1.01, 0.96))

    for idx_s, sx in enumerate((-1.0, 1.0)):
        x_in, x_out = sx * 1.40, sx * 1.68
        x0, x1 = min(x_in, x_out), max(x_in, x_out)
        for s in range(6):
            y_cap = (s + 1) * 0.20 + 0.26
            z_f = 2.34 - s * 0.36
            z_b = z_f - 0.40
            _box_g(bm, x0, x1, 0.00, y_cap, z_b, z_f, bevel=0.016, mat_idx=0, part_idx=70 + idx_s * 6 + s)
        # Sculpted brass acorn/orb finial atop front stair newel post (+/-1.54, 1.84, 2.18)
        finial_prof = [
            (0.110, 1.77),
            (0.112, 1.795),
            (0.082, 1.815),
            (0.052, 1.835),
            (0.092, 1.870),
            (0.106, 1.915),
            (0.094, 1.960),
            (0.064, 2.005),
            (0.028, 2.040),
            (0.008, 2.070),
        ]
        kit.add_bm_lathe(
            bm,
            finial_prof,
            segments=12,
            center_b=(sx * 1.54, -2.18, 0.0),
            mat_idx=2,
            smooth=True,
        )

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.14, z_bands=[(1.02, 1.14, 0.86, "down")])
    bake_metal_sheen_vcol(bm, {2}, z_lo=1.75, z_hi=2.10)
    obj = kit.finalize_mesh_object(
        "TerraceStairs120cm",
        bm,
        ["mat_ashlar", "mat_cobble", "mat_brass"],
        smooth_sharp_angle_deg=38.0,
        box_uv_scale=2.0,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.60,
    )
    kit.export_glb([obj], "terrace_stairs_120cm.glb", expected_min_y=-0.12, min_y_tol=0.01)


def build_street_lantern() -> None:
    """M1 Z10: Enlarged shapely wrought-iron street lantern (<=1,080 tris), bell-cupola + brass collar + scroll brackets + hanging bell tag."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # Materials: 0 = mat_stone_plinth, 1 = mat_wrought_iron, 2 = mat_lantern_glass, 3 = mat_ember_flame, 4 = mat_brass

    # 1. Octagonal stone plinth base (y = 0..0.54m)
    ped_prof = [
        (0.28, 0.00), (0.28, 0.10), (0.23, 0.16), (0.19, 0.22),
        (0.17, 0.44), (0.22, 0.50), (0.19, 0.54),
    ]
    kit.add_bm_lathe(bm, ped_prof, segments=8, phase_offset=math.pi / 8.0, mat_idx=0, smooth=False, vcol_rgb=(0.98, 0.96, 0.92))

    # 2. Slim wrought-iron post (r = 0.042 -> 0.032m, 8-seg) + base flange + collar beads + spire finial
    post_prof = [
        (0.115, 0.54), (0.088, 0.60), (0.042, 0.68),
        (0.048, 0.71), (0.038, 1.65),
        (0.034, 2.40), (0.032, 2.88), (0.048, 2.95), (0.024, 3.05), (0.005, 3.15),
    ]
    kit.add_bm_lathe(bm, post_prof, segments=8, mat_idx=1, smooth=True, vcol_rgb=(0.95, 0.96, 0.98))
    # Brass junction collar ring on post at bracket root (y=2.42m)
    kit.add_bm_lathe(
        bm, [(0.035, 2.39), (0.056, 2.42), (0.034, 2.45)],
        segments=8, mat_idx=4, smooth=True,
    )

    # 3. Graceful S-scroll wrought-iron bracket arm extending to +Z_gltf (+0.48m) + lower volute brace
    arm_pts = [
        kit.g2b(0.0, 2.42, 0.03),
        kit.g2b(0.0, 2.68, 0.14),
        kit.g2b(0.0, 2.96, 0.26),
        kit.g2b(0.0, 3.10, 0.40),
        kit.g2b(0.0, 3.02, 0.49),
        kit.g2b(0.0, 2.89, 0.48),
    ]
    kit.add_bm_tube(bm, arm_pts, [0.017, 0.017, 0.016, 0.015, 0.014, 0.012], segments=6, mat_idx=1, smooth=True)
    brace_pts = [
        kit.g2b(0.0, 2.20, 0.03),
        kit.g2b(0.0, 2.40, 0.22),
        kit.g2b(0.0, 2.66, 0.25),
        kit.g2b(0.0, 2.83, 0.12),
    ]
    kit.add_bm_tube(bm, brace_pts, [0.012, 0.012, 0.011, 0.010], segments=5, mat_idx=1, smooth=True)
    volute_pts = [
        kit.g2b(0.0, 2.52, 0.21),
        kit.g2b(0.0, 2.62, 0.31),
        kit.g2b(0.0, 2.73, 0.28),
        kit.g2b(0.0, 2.71, 0.19),
    ]
    kit.add_bm_tube(bm, volute_pts, [0.009] * 4, segments=4, mat_idx=1, smooth=True)

    # 4. Enlarged lantern head (centered at z_gltf=+0.48m, cage h=0.38m, r_max=0.175m)
    lc = (0.0, -0.48)
    # Compact suspension loop (6-seg closed tube)
    ring_pts = [
        Vector((lc[0], lc[1] - 0.022, 2.89 + 0.022 * math.sin(a))) if False else
        Vector((lc[0], lc[1] + 0.022 * math.cos(a), 2.89 + 0.022 * math.sin(a)))
        for a in [k * (2.0 * math.pi / 6.0) for k in range(7)]
    ]
    kit.add_bm_tube(bm, ring_pts, [0.006] * len(ring_pts), segments=4, mat_idx=1, cap_start=False, cap_end=False, smooth=True)
    # Beveled top bell-cupola (z=2.59..2.94m)
    cap_prof = [
        (0.005, 2.94), (0.022, 2.88), (0.064, 2.81), (0.124, 2.74),
        (0.220, 2.63), (0.188, 2.605), (0.156, 2.59),
    ]
    kit.add_bm_lathe(bm, cap_prof, segments=6, center_b=(lc[0], lc[1], 0.0), mat_idx=1, smooth=False)
    # Brass cupola collar ring (z=2.79..2.83m)
    kit.add_bm_lathe(
        bm, [(0.056, 2.79), (0.088, 2.805), (0.088, 2.825), (0.056, 2.84)],
        segments=6, center_b=(lc[0], lc[1], 0.0), mat_idx=4, smooth=True,
    )
    # Side scroll bracket ears flanking the bell-cupola & cage shoulder
    for sx in (-1.0, 1.0):
        ear_pts = [
            Vector((lc[0] + sx * 0.14, lc[1], 2.72)),
            Vector((lc[0] + sx * 0.22, lc[1], 2.66)),
            Vector((lc[0] + sx * 0.21, lc[1], 2.54)),
            Vector((lc[0] + sx * 0.17, lc[1], 2.48)),
        ]
        kit.add_bm_tube(bm, ear_pts, [0.008, 0.008, 0.007, 0.006], segments=4, mat_idx=1, cap_start=False, cap_end=False, smooth=True)

    # Bottom cup & hanging brass bell tag (z=1.94..2.22m)
    bot_prof = [
        (0.118, 2.22), (0.138, 2.21), (0.144, 2.18), (0.072, 2.12), (0.022, 2.08), (0.006, 2.04),
    ]
    kit.add_bm_lathe(bm, bot_prof, segments=6, center_b=(lc[0], lc[1], 0.0), mat_idx=1, smooth=False)
    bell_tag_prof = [
        (0.005, 2.05), (0.014, 2.025), (0.018, 1.995), (0.032, 1.955), (0.008, 1.945),
    ]
    kit.add_bm_lathe(bm, bell_tag_prof, segments=6, center_b=(lc[0], lc[1], 0.0), mat_idx=4, smooth=True)

    # 6 curved 0.008m corner frame ribs spanning h=0.38m cage (2.60 -> 2.22m)
    for k in range(6):
        ang = (2.0 * math.pi * k) / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        rt = Vector((lc[0] + 0.162 * ca, lc[1] + 0.162 * sa, 2.60))
        rm = Vector((lc[0] + 0.180 * ca, lc[1] + 0.180 * sa, 2.47))
        rb = Vector((lc[0] + 0.125 * ca, lc[1] + 0.125 * sa, 2.22))
        kit.add_bm_tube(bm, [rt, rm, rb], [0.008, 0.008, 0.007], segments=4, mat_idx=1, cap_start=False, cap_end=False, smooth=False)

    # 5. Warm translucent 6-sided shapely glass cage (r_max=0.175m, h=0.38m) with amber-to-cool Col gradient
    tmp_glass = bmesh.new()
    glass_prof = [(0.118, 2.22), (0.164, 2.40), (0.175, 2.51), (0.154, 2.60)]
    kit.add_bm_lathe(tmp_glass, glass_prof, segments=6, center_b=(lc[0], lc[1], 0.0), mat_idx=0, smooth=False)
    col_g = kit.ensure_vcol_layer(tmp_glass, default=(1.0, 0.86, 0.60, 1.0))
    for f in tmp_glass.faces:
        for loop in f.loops:
            t_h = max(0.0, min(1.0, (loop.vert.co.z - 2.22) / 0.38))
            r_c = 1.00 - 0.24 * t_h
            g_c = 0.84 - 0.12 * t_h
            b_c = 0.54 + 0.32 * t_h
            loop[col_g] = (r_c, g_c, b_c, 1.0)
    kit.merge_tmp_bm(bm, tmp_glass, mat_idx=2)

    # 6. Inner candle column & teardrop flame (mat_ember_flame)
    kit.add_bm_lathe(
        bm, [(0.028, 2.225), (0.025, 2.345), (0.009, 2.350)],
        segments=5, center_b=(lc[0], lc[1], 0.0), mat_idx=3, smooth=True, vcol_rgb=(0.76, 0.62, 0.44),
    )
    kit.add_bm_lathe(
        bm, [(0.009, 2.352), (0.026, 2.395), (0.018, 2.445), (0.004, 2.495)],
        segments=5, center_b=(lc[0], lc[1], 0.0), mat_idx=3, smooth=True, vcol_rgb=(1.00, 0.92, 0.72),
    )

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.14)
    bake_metal_sheen_vcol(bm, {1, 4}, z_lo=0.0, z_hi=3.2)
    obj = kit.finalize_mesh_object(
        "StreetLanternClean",
        bm,
        ["mat_stone_plinth", "mat_wrought_iron", "mat_lantern_glass", "mat_ember_flame", "mat_brass"],
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=1.5,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.60,
    )
    # Keep placeholder glTF plain 2.0 (avoid KHR_materials_emissive_strength; Godot binds mat_ember_flame.tres)
    for mat in obj.data.materials:
        if mat and mat.use_nodes:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Emission Strength" in bsdf.inputs and bsdf.inputs["Emission Strength"].default_value > 1.0:
                bsdf.inputs["Emission Strength"].default_value = 1.0
    kit.export_glb([obj], "street_lantern_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_plaza_bench() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    leg_pts = [
        (-0.26, 0.00), (0.26, 0.00), (0.28, 0.08), (0.23, 0.16),
        (0.25, 0.36), (0.28, 0.44), (-0.12, 0.44), (-0.18, 0.78),
        (-0.26, 0.86), (-0.30, 0.82), (-0.24, 0.40), (-0.23, 0.12),
    ]
    for idx_l, lx in enumerate((-0.72, 0.72)):
        tmp = bmesh.new()
        kit.add_bm_prism_extrude(tmp, leg_pts, -0.075, 0.075, bevel=0.014, mat_idx=0)
        m_orient = Matrix((
            (0.0, 0.0, 1.0, lx),
            (-1.0, 0.0, 0.0, 0.0),
            (0.0, 1.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))
        bmesh.ops.transform(tmp, matrix=m_orient, verts=tmp.verts)
        kit.mul_bm_vcol_by_part(tmp, 10 + idx_l, min_mul=0.92, max_mul=1.04, warm_shift=0.025)
        kit.merge_tmp_bm(bm, tmp, mat_idx=0)

    for idx_s, (gz, gy, tilt) in enumerate(((-0.12, 0.435, 0.06), (-0.01, 0.445, 0.02), (0.10, 0.455, -0.02), (0.21, 0.460, -0.08))):
        _box_oriented(
            bm, kit.g2b(0.0, gy, gz), (1.85, 0.092, 0.036),
            bevel=0.008, mat_idx=1, rot_euler_b=(tilt, 0.0, 0.0), part_idx=20 + idx_s, min_mul=0.89, max_mul=1.06, warm_shift=0.03,
        )
        for lx in (-0.72, 0.72):
            kit.add_bm_box_beveled(bm, kit.g2b(lx, gy + 0.020, gz), (0.026, 0.026, 0.012), bevel=0.0, mat_idx=2)

    for idx_b, (gz, gy) in enumerate(((-0.18, 0.57), (-0.21, 0.70), (-0.24, 0.83))):
        _box_oriented(
            bm, kit.g2b(0.0, gy, gz), (1.85, 0.036, 0.095),
            bevel=0.008, mat_idx=1, rot_euler_b=(math.radians(-14.0), 0.0, 0.0), part_idx=30 + idx_b, min_mul=0.89, max_mul=1.06, warm_shift=0.03,
        )
        for lx in (-0.72, 0.72):
            kit.add_bm_box_beveled(bm, kit.g2b(lx, gy, gz + 0.020), (0.026, 0.012, 0.026), bevel=0.0, mat_idx=2)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.20)
    bake_metal_sheen_vcol(bm, {2}, z_lo=0.40, z_hi=0.90)
    obj = kit.finalize_mesh_object(
        "PlazaBenchClean",
        bm,
        ["mat_ashlar", "mat_oak_timber", "mat_brass"],
        smooth_sharp_angle_deg=35.0,
        box_uv_scale=1.5,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.60,
    )
    kit.export_glb([obj], "plaza_bench_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


def _add_hollow_crate(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    size_xyz: tuple[float, float, float],
    yaw: float,
    tilt_front_deg: float,
    mat_idx: int,
    part_idx: int,
) -> Matrix:
    """Build a low-poly forward-tilted open-top wooden display crate and return its 4x4 Blender transform."""
    sx, sy, sz = size_xyz
    c_b = kit.g2b(center_g.x, center_g.y, center_g.z)
    eul = (math.radians(tilt_front_deg), 0.0, yaw)
    rm4 = Matrix.Translation(c_b) @ Euler(eul, "XYZ").to_matrix().to_4x4()

    def local_box(ox: float, oy_b: float, oz_b: float, bx: float, by_b: float, bz_b: float, bev: float, p_off: int) -> None:
        pos = rm4 @ Vector((ox, oy_b, oz_b))
        _box_oriented(bm, pos, (bx, by_b, bz_b), bevel=bev, mat_idx=mat_idx, rot_euler_b=eul, part_idx=part_idx + p_off)

    local_box(0.0, 0.0, -sy * 0.42, sx * 0.94, sz * 0.94, 0.030, 0.0, 0)
    local_box(-sx * 0.46, 0.0, 0.0, 0.036, sz, sy, 0.0, 1)
    local_box(sx * 0.46, 0.0, 0.0, 0.036, sz, sy, 0.0, 2)
    local_box(0.0, -sz * 0.46, -sy * 0.16, sx, 0.036, sy * 0.65, 0.0, 3)
    local_box(0.0, sz * 0.46, 0.0, sx, 0.036, sy, 0.0, 4)
    return rm4


# 2x2 Produce Atlas UV safe boxes (Blender UV space -> glTF flips V cleanly into respective quadrants)
UV_APPLE = (0.02, 0.52, 0.48, 0.98)
UV_PUMPKIN = (0.52, 0.52, 0.98, 0.98)
UV_CABBAGE = (0.02, 0.02, 0.48, 0.48)
UV_BREAD = (0.52, 0.02, 0.98, 0.48)


def _add_dimpled_apple(
    bm: bmesh.types.BMesh,
    pos_b: Vector,
    scale: float,
    rot_eul: tuple[float, float, float],
    part_idx: int,
    mat_atlas: int,
    mat_wood: int,
    with_stem: bool = True,
) -> None:
    tmp = bmesh.new()
    prof = [
        (0.010 * scale, -0.044 * scale),
        (0.058 * scale, 0.002 * scale),
        (0.010 * scale, 0.030 * scale),
    ]
    kit.add_bm_lathe(tmp, prof, segments=8, mat_idx=0, cap_bottom=False, cap_top=True, smooth=True)
    bmesh.ops.transform(tmp, matrix=Euler(rot_eul, "XYZ").to_matrix().to_4x4(), verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=pos_b, verts=tmp.verts)
    kit.apply_atlas_box_uv(tmp, UV_APPLE, scale_m=0.14 * scale)
    kit.ensure_vcol_layer(tmp, default=(1.0, 0.96, 0.94, 1.0))
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=0.88, max_mul=1.06, warm_shift=0.04)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_atlas, preserve_uv=True)
    if with_stem:
        stem_top = pos_b + (Euler(rot_eul, "XYZ").to_matrix() @ Vector((0.004 * scale, 0.0, 0.042 * scale)))
        stem_bot = pos_b + (Euler(rot_eul, "XYZ").to_matrix() @ Vector((0.0, 0.0, 0.014 * scale)))
        kit.add_bm_tube(bm, [stem_bot, stem_top], [0.005 * scale, 0.003 * scale], segments=4, mat_idx=mat_wood, cap_start=False, smooth=False, vcol_rgb=(0.55, 0.45, 0.35))


def _add_ribbed_pumpkin(
    bm: bmesh.types.BMesh,
    pos_b: Vector,
    radius: float,
    height_scale: float,
    yaw: float,
    part_idx: int,
    mat_atlas: int,
    mat_wood: int,
) -> None:
    tmp = bmesh.new()
    segs = 8  # 4 pronounced sculpted pumpkin ribs
    rings_spec = [
        (0.24 * radius, -0.76 * radius * height_scale),
        (0.98 * radius, -0.05 * radius * height_scale),
        (0.24 * radius, 0.60 * radius * height_scale),
    ]
    rings = []
    for r_base, z_off in rings_spec:
        ring = []
        for s in range(segs):
            ang = yaw + (2.0 * math.pi * s) / segs
            rib = 1.06 if (s % 2 == 0) else 0.86
            r = r_base * rib
            ring.append(tmp.verts.new((r * math.cos(ang), r * math.sin(ang), z_off)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            f = tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
            f.smooth = True
    tmp.faces.new(rings[-1]).smooth = True
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bmesh.ops.translate(tmp, vec=pos_b, verts=tmp.verts)
    kit.apply_atlas_box_uv(tmp, UV_PUMPKIN, scale_m=radius * 2.5)
    kit.ensure_vcol_layer(tmp, default=(1.0, 0.96, 0.90, 1.0))
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=0.90, max_mul=1.05, warm_shift=0.03)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_atlas, preserve_uv=True)

    stem_pts = [
        pos_b + Vector((0.0, 0.0, 0.54 * radius * height_scale)),
        pos_b + Vector((0.12 * radius, 0.03 * radius, 0.94 * radius * height_scale)),
    ]
    kit.add_bm_tube(bm, stem_pts, [0.15 * radius, 0.08 * radius], segments=4, mat_idx=mat_wood, smooth=False, vcol_rgb=(0.52, 0.44, 0.34))


def _add_orange(
    bm: bmesh.types.BMesh,
    pos_b: Vector,
    radius: float,
    part_idx: int,
    mat_atlas: int,
) -> None:
    tmp = bmesh.new()
    prof = [(0.14 * radius, -0.90 * radius), (0.98 * radius, 0.0), (0.14 * radius, 0.90 * radius)]
    kit.add_bm_lathe(tmp, prof, segments=8, mat_idx=0, cap_bottom=False, cap_top=True, smooth=True)
    bmesh.ops.translate(tmp, vec=pos_b, verts=tmp.verts)
    kit.apply_atlas_box_uv(tmp, UV_PUMPKIN, scale_m=radius * 2.2)
    kit.ensure_vcol_layer(tmp, default=(1.02, 0.94, 0.84, 1.0))
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=0.92, max_mul=1.06, warm_shift=0.03)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_atlas, preserve_uv=True)


def _add_cupped_cabbage(
    bm: bmesh.types.BMesh,
    pos_b: Vector,
    radius: float,
    yaw: float,
    part_idx: int,
    mat_atlas: int,
) -> None:
    # Compact inner head
    tmp = bmesh.new()
    prof = [(0.18 * radius, -0.76 * radius), (0.86 * radius, 0.05 * radius), (0.18 * radius, 0.82 * radius)]
    kit.add_bm_lathe(tmp, prof, segments=8, mat_idx=0, cap_bottom=False, cap_top=True, smooth=True)
    bmesh.ops.translate(tmp, vec=pos_b, verts=tmp.verts)
    kit.apply_atlas_box_uv(tmp, UV_CABBAGE, scale_m=radius * 2.2)
    kit.ensure_vcol_layer(tmp, default=(0.82, 0.88, 0.80, 1.0))
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=0.90, max_mul=1.04, warm_shift=0.02)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_atlas, preserve_uv=True)

    # 3 cupped outer leaf shells wrapping the head (closed 3D bipyramid leaf wedges)
    for k in range(3):
        ang = yaw + (2.0 * math.pi * k) / 3.0
        tmp_l = bmesh.new()
        w = radius * 0.72
        h = radius * 1.08
        v0 = tmp_l.verts.new((-w * 0.45, 0.80 * radius, -0.42 * radius))
        v1 = tmp_l.verts.new((w * 0.45, 0.80 * radius, -0.42 * radius))
        v2 = tmp_l.verts.new((0.0, 1.12 * radius, 0.76 * h))
        v_in = tmp_l.verts.new((0.0, 0.96 * radius, 0.14 * h))
        v_out = tmp_l.verts.new((0.0, 1.16 * radius, 0.14 * h))
        for tri in ([v0, v1, v_out], [v1, v2, v_out], [v2, v0, v_out], [v1, v0, v_in], [v2, v1, v_in], [v0, v2, v_in]):
            tmp_l.faces.new(tri).smooth = True
        bmesh.ops.recalc_face_normals(tmp_l, faces=tmp_l.faces)
        bmesh.ops.transform(tmp_l, matrix=Matrix.Rotation(ang, 4, "Z"), verts=tmp_l.verts)
        bmesh.ops.translate(tmp_l, vec=pos_b, verts=tmp_l.verts)
        kit.apply_atlas_box_uv(tmp_l, UV_CABBAGE, scale_m=radius * 2.2)
        kit.ensure_vcol_layer(tmp_l, default=(0.98, 1.02, 0.94, 1.0))
        kit.mul_bm_vcol_by_part(tmp_l, part_idx + k + 1, min_mul=0.92, max_mul=1.06, warm_shift=0.025)
        kit.merge_tmp_bm(bm, tmp_l, mat_idx=mat_atlas, preserve_uv=True)


def _add_bread_loaf(
    bm: bmesh.types.BMesh,
    pos_b: Vector,
    length: float,
    width: float,
    height: float,
    rot_eul: tuple[float, float, float],
    part_idx: int,
    mat_atlas: int,
) -> None:
    tmp = bmesh.new()
    # Elongated scored artisan boule along local X (3 length rings x 6 cross-section verts)
    n_len = 3
    segs = 6
    rings = []
    for k in range(n_len):
        t = (k / float(n_len - 1)) * 2.0 - 1.0
        lx = t * 0.5 * length
        w_taper = math.sqrt(max(0.10, 1.0 - 0.80 * t * t))
        score = 0.08 * math.sin(t * math.pi * 3.0)
        ring = []
        for s in range(segs):
            ang = (2.0 * math.pi * s) / segs
            ly = 0.5 * width * w_taper * math.cos(ang)
            lz = 0.5 * height * w_taper * math.sin(ang)
            lz *= (1.0 + score) if lz > 0.0 else 0.65
            ring.append(tmp.verts.new((lx, ly, lz)))
        rings.append(ring)
    for k in range(n_len - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]]).smooth = True
    tmp.faces.new(list(reversed(rings[0]))).smooth = True
    tmp.faces.new(rings[-1]).smooth = True
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bmesh.ops.transform(tmp, matrix=Euler(rot_eul, "XYZ").to_matrix().to_4x4(), verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=pos_b, verts=tmp.verts)
    kit.apply_atlas_box_uv(tmp, UV_BREAD, scale_m=length)
    col_l = kit.ensure_vcol_layer(tmp, default=(1.0, 0.96, 0.90, 1.0))
    for f in tmp.faces:
        for loop in f.loops:
            if loop.vert.co.z > pos_b.z + 0.2 * height:
                loop[col_l] = (1.06, 1.02, 0.95, 1.0)
            else:
                loop[col_l] = (0.88, 0.80, 0.72, 1.0)
    kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=0.92, max_mul=1.05, warm_shift=0.03)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_atlas, preserve_uv=True)


def _add_leaf_sprig(
    bm: bmesh.types.BMesh,
    pos_b: Vector,
    scale: float,
    yaw: float,
    mat_atlas: int,
) -> None:
    for side in (-0.38, 0.38):
        tmp = bmesh.new()
        w = 0.030 * scale
        l = 0.085 * scale
        t = 0.006 * scale
        v0 = tmp.verts.new((0.0, 0.0, 0.0))
        v1 = tmp.verts.new((w, 0.45 * l, 0.01 * scale))
        v2 = tmp.verts.new((0.0, l, -0.005 * scale))
        v3 = tmp.verts.new((-w, 0.45 * l, 0.01 * scale))
        vt = tmp.verts.new((0.0, 0.45 * l, t + 0.012 * scale))
        vb = tmp.verts.new((0.0, 0.45 * l, -t + 0.006 * scale))
        for tri in ([v0, v1, vt], [v1, v2, vt], [v2, v3, vt], [v3, v0, vt], [v1, v0, vb], [v2, v1, vb], [v3, v2, vb], [v0, v3, vb]):
            tmp.faces.new(tri).smooth = False
        bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
        bmesh.ops.transform(tmp, matrix=Euler((0.18, 0.0, yaw + side), "XYZ").to_matrix().to_4x4(), verts=tmp.verts)
        bmesh.ops.translate(tmp, vec=pos_b, verts=tmp.verts)
        kit.apply_atlas_box_uv(tmp, UV_CABBAGE, scale_m=0.14 * scale)
        kit.ensure_vcol_layer(tmp, default=(0.72, 0.94, 0.58, 1.0))
        kit.merge_tmp_bm(bm, tmp, mat_idx=mat_atlas, preserve_uv=True)


def build_market_stall(blue_variant: bool = False) -> None:
    """M1/M4 Z10: <= 6,500 tris, open honey-oak paneled counter on 6 legs, smooth cosine awning, 1.25x abundant 8-seg produce, 2nd basket, 3 herb bundles."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    uv0_main = bm.loops.layers.uv.new("UVMap")
    uv2_main = bm.loops.layers.uv.new("UV2")
    mat_names = [
        "mat_oak_timber",     # 0
        "mat_fabric_striped_blue" if blue_variant else "mat_fabric_striped", # 1 (preserve UV)
        "mat_produce_atlas",  # 2 (preserve UV)
        "mat_fabric_cream",   # 3
        "mat_brass",          # 4
        "mat_wrought_iron",   # 5
        "mat_ivy",            # 6 (preserve UV + UV2)
    ]

    # 1. Open Honey-Oak frame + rafters + open rear posts/low wainscot + paneled counter on 6 carved legs
    p_id = 1
    for px in (-1.52, 1.52):
        _box_g(bm, px - 0.06, px + 0.06, 0.00, 2.12, 0.84, 0.96, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
        _box_g(bm, px - 0.06, px + 0.06, 0.00, 2.68, -0.96, -0.84, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
        # Raised side stretcher at apron level (leaves y=0.00..0.14 open underneath!)
        _box_g(bm, px - 0.045, px + 0.045, 0.14, 0.22, -0.90, 0.90, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
        _box_oriented(
            bm, kit.g2b(px, 1.82, 0.56), (0.068, 0.54, 0.068),
            bevel=0.0, mat_idx=0, rot_euler_b=(math.radians(40.0), 0.0, 0.0), part_idx=p_id, min_mul=0.88, max_mul=1.04,
        ); p_id += 1
    # Intermediate open vertical rear posts (leaving y=0.94..2.58 open behind shelves!)
    for rx in (-0.51, 0.51):
        _box_g(bm, rx - 0.045, rx + 0.045, 0.14, 2.64, -0.95, -0.85, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    # 4 sloped roof rafters supporting the 3-bay sagging awning
    rafter_pitch = math.atan2(0.58, 1.88)
    for rx in (-1.52, -0.51, 0.51, 1.52):
        _box_oriented(
            bm, kit.g2b(rx, 2.38, 0.04), (0.085, 2.16, 0.092),
            bevel=0.0, mat_idx=0, rot_euler_b=(rafter_pitch, 0.0, 0.0), part_idx=p_id, min_mul=0.88, max_mul=1.04,
        ); p_id += 1

    _box_g(bm, -1.58, 1.58, 2.06, 2.16, 0.84, 0.96, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.58, 1.58, 2.58, 2.70, -0.96, -0.84, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    for px in (-1.52, 1.52):
        sx = 1.0 if px < 0 else -1.0
        _box_oriented(
            bm, kit.g2b(px + sx * 0.28, 1.90, 0.89), (0.56, 0.070, 0.070),
            bevel=0.0, mat_idx=0, rot_euler_b=(0.0, sx * 0.78, 0.0), part_idx=p_id, min_mul=0.88, max_mul=1.04,
        ); p_id += 1

    # Lower rear wainscot (y=0.14..0.94) + cap rail + 2 open-backed rear shelves
    _box_g(bm, -1.46, 1.46, 0.14, 0.92, -0.92, -0.86, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.48, 1.48, 0.90, 0.95, -0.95, -0.83, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    for sy in (1.16, 1.62):
        _box_g(bm, -1.44, 1.44, sy, sy + 0.055, -0.85, -0.52, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1

    # Counter apron raised on 6 carved legs (y=0.00..0.14 open underneath!)
    for lx in (-1.40, 0.0, 1.40):
        # 3 front carved legs (foot + ankle + stile)
        _box_g(bm, lx - 0.052, lx + 0.052, 0.00, 0.06, 0.798, 0.902, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
        _box_g(bm, lx - 0.036, lx + 0.036, 0.06, 0.14, 0.814, 0.886, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
        _box_g(bm, lx - 0.046, lx + 0.046, 0.14, 0.88, 0.804, 0.896, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
        # 3 rear counter legs
        _box_g(bm, lx - 0.046, lx + 0.046, 0.00, 0.88, 0.234, 0.326, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1

    # Open-apron paneled front service counter (y=0.14..0.94m)
    _box_g(bm, -1.46, 1.46, 0.14, 0.22, 0.24, 0.88, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.46, 1.46, 0.78, 0.88, 0.24, 0.88, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.46, -1.38, 0.22, 0.78, 0.24, 0.88, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, 1.38, 1.46, 0.22, 0.78, 0.24, 0.88, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.38, 1.38, 0.22, 0.78, 0.24, 0.80, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    # Front oak stiles, horizontal molding rails & 3 recessed warm-cream/ochre wood panels
    for fx in (-1.42, -0.47, 0.47, 1.42):
        _box_g(bm, fx - 0.05, fx + 0.05, 0.14, 0.88, 0.82, 0.90, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.38, 1.38, 0.22, 0.25, 0.83, 0.875, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    _box_g(bm, -1.38, 1.38, 0.75, 0.78, 0.83, 0.875, bevel=0.0, mat_idx=0, part_idx=p_id, min_mul=0.88, max_mul=1.04); p_id += 1
    for px0, px1 in ((-1.35, -0.54), (-0.40, 0.40), (0.54, 1.35)):
        _box_g(bm, px0, px1, 0.24, 0.76, 0.80, 0.845, bevel=0.0, mat_idx=3, vcol_rgb=(0.90, 0.78, 0.58))
    # 4 curved front counter corbels supporting counter slab overhang
    for cx in (-1.40, -0.47, 0.47, 1.40):
        _box_g(bm, cx - 0.042, cx + 0.042, 0.80, 0.88, 0.89, 0.97, bevel=0.0, mat_idx=0, part_idx=p_id); p_id += 1
        _box_g(bm, cx - 0.036, cx + 0.036, 0.71, 0.80, 0.89, 0.94, bevel=0.0, mat_idx=0, part_idx=p_id); p_id += 1
    # Counter top slab
    _box_g(bm, -1.50, 1.50, 0.88, 0.94, 0.16, 0.98, bevel=0.014, mat_idx=0, part_idx=p_id); p_id += 1

    # 2. Two woven floor baskets at left (x=-1.78, z=+0.55) and right (x=+1.72, z=+0.52)
    basket_prof = [
        (0.18, 0.00), (0.23, 0.14), (0.28, 0.34),
        (0.30, 0.365), (0.25, 0.370), (0.20, 0.18), (0.04, 0.17),
    ]
    for bx_pos, bz_pos in ((-1.78, 0.55), (1.72, 0.52)):
        basket_b = kit.g2b(bx_pos, 0.0, bz_pos)
        tmp_basket = bmesh.new()
        kit.add_bm_lathe(tmp_basket, basket_prof, segments=8, center_b=(basket_b.x, basket_b.y, 0.0), mat_idx=0, smooth=True)
        col_bk = kit.ensure_vcol_layer(tmp_basket, default=(1.08, 0.98, 0.80, 1.0))
        for f in tmp_basket.faces:
            for loop in f.loops:
                if loop.vert.co.z < 0.26 and (Vector((loop.vert.co.x - basket_b.x, loop.vert.co.y - basket_b.y)).length < 0.235):
                    loop[col_bk] = (0.80, 0.72, 0.58, 1.0)
        kit.merge_tmp_bm(bm, tmp_basket, mat_idx=0)

    # 2b. Coopered oak produce barrel (r=0.20m, h=0.52m, segments=8) beside left stall leg (-1.78, 0.0, -0.05)
    barrel_b = kit.g2b(-1.78, 0.0, -0.05)
    barrel_prof = [
        (0.174, 0.00), (0.200, 0.25), (0.180, 0.52),
        (0.156, 0.52), (0.152, 0.485), (0.015, 0.485),
    ]
    tmp_barrel = bmesh.new()
    kit.add_bm_lathe(tmp_barrel, barrel_prof, segments=8, center_b=(barrel_b.x, barrel_b.y, 0.0), mat_idx=0, smooth=True)
    col_br = kit.ensure_vcol_layer(tmp_barrel, default=(1.0, 0.96, 0.90, 1.0))
    for f in tmp_barrel.faces:
        fc = f.calc_center_median()
        ang_stave = math.atan2(fc.y - barrel_b.y, fc.x - barrel_b.x)
        stave_idx = int(round((ang_stave + math.pi) / (2.0 * math.pi / 8.0))) % 8
        stave_mul = 0.90 + 0.02 * (stave_idx % 4) + (0.04 if stave_idx % 2 == 0 else 0.0)
        is_lid = fc.z <= 0.495 and math.hypot(fc.x - barrel_b.x, fc.y - barrel_b.y) < 0.154
        for loop in f.loops:
            if is_lid:
                loop[col_br] = (0.82, 0.78, 0.72, 1.0)
            else:
                loop[col_br] = (min(1.04, stave_mul), min(1.02, stave_mul * 0.98), min(1.00, stave_mul * 0.94), 1.0)
    kit.merge_tmp_bm(bm, tmp_barrel, mat_idx=0)
    for hoop_prof in (
        [(0.185, 0.110), (0.194, 0.114), (0.194, 0.141), (0.185, 0.145)],
        [(0.189, 0.380), (0.198, 0.384), (0.198, 0.411), (0.189, 0.415)],
    ):
        kit.add_bm_lathe(
            bm, hoop_prof, segments=8, center_b=(barrel_b.x, barrel_b.y, 0.0),
            mat_idx=5, cap_bottom=False, cap_top=False, smooth=True,
        )

    # 3. Three tilted shallow crates + wood/joinery AO pass before adding cloth/awning/atlas
    if blue_variant:
        crate_specs = [
            (Vector((-0.98, 1.05, 0.62)), (0.60, 0.13, 0.44), 0.08, 18.0, "pumpkins"),
            (Vector((-0.26, 1.04, 0.60)), (0.58, 0.13, 0.44), -0.04, 18.0, "bread"),
            (Vector((0.46, 1.04, 0.58)), (0.58, 0.13, 0.44), 0.04, 16.0, "apples"),
        ]
    else:
        crate_specs = [
            (Vector((-0.98, 1.05, 0.62)), (0.60, 0.13, 0.44), 0.08, 18.0, "cabbages"),
            (Vector((-0.26, 1.04, 0.60)), (0.58, 0.13, 0.44), -0.04, 18.0, "apples"),
            (Vector((0.46, 1.04, 0.58)), (0.58, 0.13, 0.44), 0.04, 16.0, "bread"),
        ]
    crate_transforms = []
    for idx_c, (c_pos, c_sz, c_yaw, c_tilt, kind) in enumerate(crate_specs):
        rm4 = _add_hollow_crate(bm, c_pos, c_sz, c_yaw, c_tilt, mat_idx=0, part_idx=80 + idx_c * 6)
        crate_transforms.append((rm4, kind))

    # Lifted joinery cavity AO & under-beam / under-counter Z-band AO (keeps warm crisp honey-oak joinery!)
    kit.bake_cavity_and_band_ao(
        bm,
        cavity_strength=0.14,
        z_bands=[(1.82, 2.16, 0.86, "down"), (0.72, 0.88, 0.86, "down")],
    )

    # 4. Abundant 1.25x sculpted produce in 3 tilted crates (cabbages, apples, bread) + barrel apples + 2 overflowing floor baskets
    p_sc = 1.25
    for rm4, kind in crate_transforms:
        if kind == "cabbages":
            cabbage_offsets = [
                (-0.14, -0.07, 0.068, 0.102, 0.3),
                (0.12, -0.08, 0.068, 0.098, 1.5),
                (-0.08, 0.08, 0.084, 0.100, 2.4),
                (0.15, 0.08, 0.082, 0.096, 0.9),
            ]
            for idx_cb, (lx, ly, lz, crad, cyaw) in enumerate(cabbage_offsets):
                _add_cupped_cabbage(bm, rm4 @ Vector((lx, ly, lz)), crad, cyaw, 110 + idx_cb * 4, mat_atlas=2)
            _add_leaf_sprig(bm, rm4 @ Vector((-0.01, -0.14, 0.115)), 1.15, 0.4, mat_atlas=2)
            _add_leaf_sprig(bm, rm4 @ Vector((0.20, 0.01, 0.120)), 1.10, -0.7, mat_atlas=2)
        elif kind == "pumpkins":
            pumpkin_offsets = [
                (-0.18, -0.09, 0.072, 0.086 * p_sc, 0.88, 0.2),
                (0.01, -0.10, 0.074, 0.088 * p_sc, 0.90, 1.1),
                (0.18, -0.08, 0.072, 0.082 * p_sc, 0.88, 2.0),
                (-0.11, 0.09, 0.080, 0.088 * p_sc, 0.86, 0.7),
                (0.12, 0.09, 0.078, 0.084 * p_sc, 0.90, 1.8),
            ]
            for idx_p, (lx, ly, lz, rad, hs, pyaw) in enumerate(pumpkin_offsets):
                _add_ribbed_pumpkin(bm, rm4 @ Vector((lx, ly, lz)), rad, hs, pyaw, 110 + idx_p, mat_atlas=2, mat_wood=0)
            orange_offsets = [
                (-0.20, 0.04, 0.068), (0.20, 0.04, 0.068),
                (-0.11, -0.02, 0.138), (0.11, -0.01, 0.136), (0.00, 0.01, 0.145),
            ]
            for idx_o, (lx, ly, lz) in enumerate(orange_offsets):
                _add_orange(bm, rm4 @ Vector((lx, ly, lz)), 0.048 * p_sc, 125 + idx_o, mat_atlas=2)
            _add_leaf_sprig(bm, rm4 @ Vector((-0.02, -0.13, 0.148)), 1.15, 0.4, mat_atlas=2)
        elif kind == "apples":
            apple_offsets = [
                (-0.20, -0.12, 0.054, 0.94 * p_sc, 0.3), (-0.07, -0.13, 0.056, 0.98 * p_sc, 1.2),
                (0.07, -0.13, 0.054, 0.96 * p_sc, 2.1), (0.20, -0.11, 0.054, 0.94 * p_sc, 0.8),
                (-0.17, 0.04, 0.058, 0.98 * p_sc, 1.7), (-0.02, 0.05, 0.060, 1.02 * p_sc, 0.9),
                (0.14, 0.05, 0.058, 0.98 * p_sc, 2.5),
                (-0.10, -0.04, 0.124, 0.98 * p_sc, 0.6), (0.08, -0.03, 0.126, 1.00 * p_sc, 1.9),
                (-0.01, 0.05, 0.130, 0.96 * p_sc, 2.8),
            ]
            for idx_a, (lx, ly, lz, sc, ayaw) in enumerate(apple_offsets):
                _add_dimpled_apple(
                    bm, rm4 @ Vector((lx, ly, lz)), sc, (0.22 * math.sin(idx_a), 0.18 * math.cos(idx_a), ayaw),
                    140 + idx_a, mat_atlas=2, mat_wood=0, with_stem=(idx_a >= 7),
                )
            _add_leaf_sprig(bm, rm4 @ Vector((0.15, -0.11, 0.112)), 1.10, -0.6, mat_atlas=2)
        elif kind == "bread":
            bread_offsets = [
                (-0.16, -0.10, 0.066, 0.23 * p_sc, 0.108 * p_sc, 0.080 * p_sc, 0.28, -0.15),
                (0.02, -0.11, 0.068, 0.24 * p_sc, 0.112 * p_sc, 0.082 * p_sc, -0.12, 0.12),
                (0.17, -0.09, 0.066, 0.22 * p_sc, 0.106 * p_sc, 0.078 * p_sc, 0.45, -0.08),
                (-0.11, 0.08, 0.074, 0.23 * p_sc, 0.110 * p_sc, 0.082 * p_sc, 0.05, 0.20),
                (0.11, 0.08, 0.074, 0.23 * p_sc, 0.110 * p_sc, 0.082 * p_sc, -0.25, 0.15),
                (0.01, -0.01, 0.142, 0.24 * p_sc, 0.114 * p_sc, 0.086 * p_sc, 0.32, -0.10),
            ]
            for idx_b, (lx, ly, lz, bl, bw, bh, byaw, btilt) in enumerate(bread_offsets):
                _add_bread_loaf(bm, rm4 @ Vector((lx, ly, lz)), bl, bw, bh, (btilt, 0.08, byaw), 160 + idx_b, mat_atlas=2)

    # Left & right overflowing woven floor baskets (swapped arrangement on blue variant for promenade variety)
    if blue_variant:
        left_pumpkins = [
            (Vector((-1.86, 0.31, 0.48)), 0.096, 0.88, 0.3),
            (Vector((-1.69, 0.31, 0.50)), 0.098, 0.90, 1.4),
            (Vector((-1.77, 0.43, 0.56)), 0.102, 0.92, 0.9),
        ]
        for idx_rp, (rp, rrad, rhs, ryaw) in enumerate(left_pumpkins):
            _add_ribbed_pumpkin(bm, kit.g2b(rp.x, rp.y, rp.z), rrad, rhs, ryaw, 195 + idx_rp, mat_atlas=2, mat_wood=0)
        _add_orange(bm, kit.g2b(-1.85, 0.42, 0.62), 0.056, 200, mat_atlas=2)
        _add_orange(bm, kit.g2b(-1.69, 0.41, 0.61), 0.054, 201, mat_atlas=2)
        _add_leaf_sprig(bm, kit.g2b(-1.86, 0.43, 0.63), 1.20, 0.7, mat_atlas=2)

        basket_cabbages = [
            (Vector((1.64, 0.29, 0.46)), 0.098, 0.4),
            (Vector((1.81, 0.29, 0.48)), 0.100, 1.8),
            (Vector((1.72, 0.30, 0.62)), 0.095, 3.1),
            (Vector((1.73, 0.41, 0.52)), 0.102, 0.9),
        ]
        for idx_cb, (cg, crad, cyaw) in enumerate(basket_cabbages):
            _add_cupped_cabbage(bm, kit.g2b(cg.x, cg.y, cg.z), crad, cyaw, 180 + idx_cb * 4, mat_atlas=2)
        _add_leaf_sprig(bm, kit.g2b(1.62, 0.39, 0.57), 1.20, -0.8, mat_atlas=2)
    else:
        basket_cabbages = [
            (Vector((-1.86, 0.29, 0.49)), 0.098, 0.4),
            (Vector((-1.69, 0.29, 0.51)), 0.100, 1.8),
            (Vector((-1.78, 0.30, 0.65)), 0.095, 3.1),
            (Vector((-1.77, 0.41, 0.55)), 0.102, 0.9),
        ]
        for idx_cb, (cg, crad, cyaw) in enumerate(basket_cabbages):
            _add_cupped_cabbage(bm, kit.g2b(cg.x, cg.y, cg.z), crad, cyaw, 180 + idx_cb * 4, mat_atlas=2)
        _add_leaf_sprig(bm, kit.g2b(-1.66, 0.39, 0.60), 1.20, 0.8, mat_atlas=2)

        right_pumpkins = [
            (Vector((1.64, 0.31, 0.45)), 0.096, 0.88, 0.3),
            (Vector((1.81, 0.31, 0.47)), 0.098, 0.90, 1.4),
            (Vector((1.72, 0.43, 0.53)), 0.102, 0.92, 0.9),
        ]
        for idx_rp, (rp, rrad, rhs, ryaw) in enumerate(right_pumpkins):
            _add_ribbed_pumpkin(bm, kit.g2b(rp.x, rp.y, rp.z), rrad, rhs, ryaw, 195 + idx_rp, mat_atlas=2, mat_wood=0)
        _add_orange(bm, kit.g2b(1.64, 0.42, 0.60), 0.056, 200, mat_atlas=2)
        _add_orange(bm, kit.g2b(1.80, 0.41, 0.59), 0.054, 201, mat_atlas=2)
        _add_leaf_sprig(bm, kit.g2b(1.62, 0.43, 0.62), 1.20, -0.7, mat_atlas=2)

    # 3 bright red apples atop left coopered oak produce barrel (-1.78, 0.0, -0.05)
    barrel_apples = [
        ((-1.835, 0.530, -0.085), 1.08, (0.18, -0.10, 0.5), True),
        ((-1.725, 0.532, -0.075), 1.12, (-0.14, 0.16, 1.8), True),
        ((-1.780, 0.535, 0.015), 1.14, (0.10, 0.12, 2.7), False),
    ]
    for idx_ba, ((ax, ay, az), asc, arot, astem) in enumerate(barrel_apples):
        _add_dimpled_apple(
            bm, kit.g2b(ax, ay, az), asc, arot,
            205 + idx_ba, mat_atlas=2, mat_wood=0, with_stem=astem,
        )

    # 5. Draped cream/gold-bordered counter cloth (10x6 grid, 5-wave pleat folds, tapered hem, corner droop)
    cloth_bm = bmesh.new()
    col_c = kit.ensure_vcol_layer(cloth_bm, default=(0.98, 0.95, 0.89, 1.0))
    cnx, cnz = 10, 6
    ctop = [[None] * (cnz + 1) for _ in range(cnx + 1)]
    cbot = [[None] * (cnz + 1) for _ in range(cnx + 1)]
    u_cloth = [[0.0] * (cnz + 1) for _ in range(cnx + 1)]
    v_cloth = [[0.0] * (cnz + 1) for _ in range(cnx + 1)]
    c_thick = 0.008
    half_cnz = cnz // 2
    for i in range(cnx + 1):
        u = i / float(cnx)
        for j in range(cnz + 1):
            v = j / float(cnz)
            u_cloth[i][j] = u
            v_cloth[i][j] = v
            if v <= 0.50:
                tv = v / 0.50
                gx = 0.86 + 0.58 * u
                gz = 0.30 + 0.685 * tv
                gy = 0.946 + 0.004 * math.sin(u * math.pi * 5.0) * tv
            else:
                tv = (v - 0.50) / 0.50
                taper = 0.015 * tv  # 3cm total width taper toward bottom hem
                gx = (0.86 + taper) + (0.58 - 2.0 * taper) * u
                fold = 0.018 * math.sin(u * math.pi * 5.0) * tv
                corner_droop = 0.036 * ((2.0 * u - 1.0) ** 2) * tv
                gz = 0.988 + 0.014 * math.sin(tv * math.pi * 0.5) + fold
                gy = 0.944 - 0.32 * tv - corner_droop - 0.014 * math.sin(u * math.pi * 2.0) * tv
            ctop[i][j] = cloth_bm.verts.new(kit.g2b(gx, gy, gz))
            cbot[i][j] = cloth_bm.verts.new(kit.g2b(gx, gy - c_thick * (0.45 if v > 0.50 else 1.0), gz - c_thick * (0.9 if v > 0.50 else 0.0)))

    def _cloth_col(u_val: float, v_val: float) -> tuple[float, float, float, float]:
        is_drop = v_val > 0.50
        tv_d = (v_val - 0.50) / 0.50 if is_drop else 0.0
        fold_shd = 0.86 + 0.14 * math.sin(u_val * math.pi * 5.0) * tv_d if is_drop else 0.98
        border_t = max(
            max(0.0, (v_val - 0.84) / 0.16),
            max(0.0, (0.10 - u_val) / 0.10) * (0.35 + 0.65 * tv_d),
            max(0.0, (u_val - 0.90) / 0.10) * (0.35 + 0.65 * tv_d),
        )
        border_t = min(1.0, border_t)
        base_r = 0.98 * (1.0 - border_t) + 0.94 * border_t
        base_g = 0.95 * (1.0 - border_t) + 0.78 * border_t
        base_b = 0.89 * (1.0 - border_t) + 0.46 * border_t
        sh = max(0.78, min(1.00, fold_shd))
        return (base_r * sh, base_g * sh, base_b * sh, 1.0)

    for i in range(cnx):
        for j in range(cnz):
            f_out = cloth_bm.faces.new([ctop[i][j], ctop[i + 1][j], ctop[i + 1][j + 1], ctop[i][j + 1]])
            f_out.smooth = True
            for loop, (ii, jj) in zip(f_out.loops, [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]):
                loop[col_c] = _cloth_col(u_cloth[ii][jj], v_cloth[ii][jj])
            # Skip buried bottom faces flat against the wooden counter top (j < half_cnz)
            if j >= half_cnz:
                f_in = cloth_bm.faces.new([cbot[i + 1][j], cbot[i][j], cbot[i][j + 1], cbot[i + 1][j + 1]])
                f_in.smooth = True
                for loop, (ii, jj) in zip(f_in.loops, [(i + 1, j), (i, j), (i, j + 1), (i + 1, j + 1)]):
                    c_u = _cloth_col(u_cloth[ii][jj], v_cloth[ii][jj])
                    loop[col_c] = (c_u[0] * 0.88, c_u[1] * 0.88, c_u[2] * 0.90, 1.0)
    for i in range(cnx):
        fbk = cloth_bm.faces.new([cbot[i][0], cbot[i + 1][0], ctop[i + 1][0], ctop[i][0]])
        fbk.smooth = False
        for loop, ii in zip(fbk.loops, (i, i + 1, i + 1, i)):
            loop[col_c] = _cloth_col(u_cloth[ii][0], 0.0)
        ffr = cloth_bm.faces.new([ctop[i][cnz], ctop[i + 1][cnz], cbot[i + 1][cnz], cbot[i][cnz]])
        ffr.smooth = False
        for loop, ii in zip(ffr.loops, (i, i + 1, i + 1, i)):
            loop[col_c] = _cloth_col(u_cloth[ii][cnz], 1.0)
    for j in range(cnz):
        fl = cloth_bm.faces.new([cbot[0][j], ctop[0][j], ctop[0][j + 1], cbot[0][j + 1]])
        fl.smooth = False
        for loop, jj in zip(fl.loops, (j, j, j + 1, j + 1)):
            loop[col_c] = _cloth_col(0.0, v_cloth[0][jj])
        fr = cloth_bm.faces.new([ctop[cnx][j], cbot[cnx][j], cbot[cnx][j + 1], ctop[cnx][j + 1]])
        fr.smooth = False
        for loop, jj in zip(fr.loops, (j, j, j + 1, j + 1)):
            loop[col_c] = _cloth_col(1.0, v_cloth[cnx][jj])
    kit.merge_tmp_bm(bm, cloth_bm, mat_idx=3)

    # 5b. Two tied burlap grain/spice sacks resting beside left counter leg/barrel (~(-1.32, 0.0, 0.94))
    sack_specs = [
        # (gx, gz, rx_scale, rz_scale, profile[(r, gy)], neck_y, base_col)
        (-1.32, 0.960, 1.00, 0.62, [(0.064, 0.00), (0.088, 0.11), (0.034, 0.25), (0.060, 0.34)], 0.25, (0.84, 0.72, 0.54)),
        (-1.13, 0.954, 1.00, 0.76, [(0.056, 0.00), (0.080, 0.085), (0.030, 0.19), (0.052, 0.26)], 0.19, (0.84, 0.72, 0.54)),
    ]
    for sx_k, sz_k, rx_s, rz_s, s_prof, neck_y, s_col in sack_specs:
        tmp_sk = bmesh.new()
        kit.add_bm_lathe(tmp_sk, s_prof, segments=5, mat_idx=0, cap_bottom=False, cap_top=True, smooth=True)
        for v in tmp_sk.verts:
            v.co.x *= rx_s
            v.co.y *= rz_s
        bmesh.ops.translate(tmp_sk, vec=kit.g2b(sx_k, 0.0, sz_k), verts=tmp_sk.verts)
        col_sk = kit.ensure_vcol_layer(tmp_sk, default=(s_col[0], s_col[1], s_col[2], 1.0))
        for f in tmp_sk.faces:
            for loop in f.loops:
                dy_n = abs(loop.vert.co.z - neck_y)
                mul = 0.88 if dy_n < 0.035 else (1.03 if loop.vert.co.z > neck_y + 0.03 else 1.0)
                loop[col_sk] = (
                    min(1.0, s_col[0] * mul),
                    min(1.0, s_col[1] * mul),
                    min(1.0, s_col[2] * mul),
                    1.0,
                )
        kit.merge_tmp_bm(bm, tmp_sk, mat_idx=3)
        tmp_tw = bmesh.new()
        tw_prof = [(0.038, neck_y - 0.010), (0.041, neck_y + 0.010)]
        kit.add_bm_lathe(tmp_tw, tw_prof, segments=5, mat_idx=0, cap_bottom=False, cap_top=False, smooth=True)
        for v in tmp_tw.verts:
            v.co.x *= rx_s
            v.co.y *= rz_s
        bmesh.ops.translate(tmp_tw, vec=kit.g2b(sx_k, 0.0, sz_k), verts=tmp_tw.verts)
        kit.set_bm_vcol(tmp_tw, (0.56, 0.42, 0.26))
        kit.merge_tmp_bm(bm, tmp_tw, mat_idx=0)

    # 6. Grouped varied ceramic/amber jars + indigo-blue dyed linen roll + 2 woven rear-shelf spice baskets
    jar_specs = [
        (1.04, 0.950, 0.64, 1.02, (0.86, 0.52, 0.26), 4),   # warm amber amphora on cloth
        (1.24, 0.950, 0.52, 0.86, (0.52, 0.72, 0.62), 5),   # sage celadon spice jar
        (0.98, 0.950, 0.42, 0.78, (0.36, 0.52, 0.78), 4),   # cobalt apothecary jar
        (-1.05, 1.215, -0.68, 1.04, (0.88, 0.56, 0.28), 4), # rear shelf amber
        (0.84, 1.675, -0.68, 0.98, (0.58, 0.76, 0.64), 4),  # upper shelf celadon
    ]
    for jx, jy, jz, sc, glaze, cap_mat in jar_specs:
        cb = kit.g2b(jx, jy, jz)
        jar_prof = [
            (0.056 * sc, 0.00), (0.090 * sc, 0.12 * sc), (0.048 * sc, 0.28 * sc),
        ]
        kit.add_bm_lathe(bm, jar_prof, segments=7, center_b=(cb.x, cb.y, cb.z), mat_idx=3, cap_bottom=False, cap_top=True, smooth=True, vcol_rgb=glaze)
        kit.add_bm_lathe(bm, [(0.048 * sc, 0.28 * sc), (0.014 * sc, 0.32 * sc)], segments=7, center_b=(cb.x, cb.y, cb.z), mat_idx=cap_mat, cap_bottom=False, cap_top=True, smooth=True)

    # Deep indigo-blue dyed linen roll with dark leather strap rings (replacing blank white cb_bolt)
    roll_c = kit.g2b(-0.10, 1.28, -0.68)
    kit.add_bm_tube(
        bm,
        [roll_c - Vector((0.17, 0.008, 0.0)), roll_c + Vector((0.17, -0.008, 0.0))],
        [0.064, 0.064],
        segments=8,
        mat_idx=3,
        smooth=True,
        vcol_rgb=(0.24, 0.44, 0.78),
    )
    for rx_off in (-0.10, 0.10):
        strap_c = roll_c + Vector((rx_off, -0.004 * (rx_off / 0.17), 0.0))
        kit.add_bm_tube(
            bm,
            [strap_c - Vector((0.014, 0.0, 0.0)), strap_c + Vector((0.014, 0.0, 0.0))],
            [0.068, 0.068],
            segments=8,
            mat_idx=0,
            smooth=True,
            vcol_rgb=(0.44, 0.30, 0.20),
        )

    # 2 small woven rear-shelf spice baskets (warm straw Col) heaped with apples/oranges
    spice_basket_prof = [
        (0.082, 0.00), (0.122, 0.060), (0.136, 0.120), (0.040, 0.052),
    ]
    for idx_sb, (sbx, kind_sb) in enumerate(((-0.58, "apples"), (0.36, "oranges"))):
        sb_c = kit.g2b(sbx, 1.215, -0.68)
        tmp_sb = bmesh.new()
        kit.add_bm_lathe(tmp_sb, spice_basket_prof, segments=6, center_b=(sb_c.x, sb_c.y, sb_c.z), mat_idx=0, smooth=True)
        col_sb = kit.ensure_vcol_layer(tmp_sb, default=(1.06, 0.96, 0.76, 1.0))
        for f in tmp_sb.faces:
            for loop in f.loops:
                if loop.vert.co.z < sb_c.z + 0.095 and math.hypot(loop.vert.co.x - sb_c.x, loop.vert.co.y - sb_c.y) < 0.105:
                    loop[col_sb] = (0.78, 0.70, 0.56, 1.0)
        kit.merge_tmp_bm(bm, tmp_sb, mat_idx=0)
        if kind_sb == "apples":
            _add_dimpled_apple(bm, sb_c + Vector((-0.040, -0.022, 0.090)), 0.85, (0.2, 0.1, 0.4), 210, mat_atlas=2, mat_wood=0, with_stem=False)
            _add_dimpled_apple(bm, sb_c + Vector((0.042, -0.018, 0.092)), 0.88, (-0.1, 0.2, 1.5), 211, mat_atlas=2, mat_wood=0, with_stem=True)
            _add_orange(bm, sb_c + Vector((0.000, 0.024, 0.118)), 0.050, 212, mat_atlas=2)
        else:
            _add_orange(bm, sb_c + Vector((-0.040, -0.020, 0.090)), 0.050, 220, mat_atlas=2)
            _add_orange(bm, sb_c + Vector((0.042, -0.016, 0.092)), 0.049, 221, mat_atlas=2)
            _add_dimpled_apple(bm, sb_c + Vector((0.000, 0.024, 0.118)), 0.85, (0.15, 0.12, 0.9), 222, mat_atlas=2, mat_wood=0, with_stem=True)

    # 2 small pumpkins resting on lower rear shelf (y=1.215m)
    _add_ribbed_pumpkin(bm, kit.g2b(0.84, 1.267, -0.66), 0.080, 0.88, 0.5, 225, mat_atlas=2, mat_wood=0)
    _add_ribbed_pumpkin(bm, kit.g2b(1.06, 1.263, -0.69), 0.072, 0.90, 1.7, 226, mat_atlas=2, mat_wood=0)

    # 7. Hanging brass balance scale under front beam (x = -0.95m, y = 1.52..2.06m, z = 0.96m)
    sx_sc, sz_sc = -0.95, 0.96
    hook_pts = [kit.g2b(sx_sc, 2.06, sz_sc), kit.g2b(sx_sc, 1.98, sz_sc + 0.018), kit.g2b(sx_sc, 1.90, sz_sc)]
    kit.add_bm_tube(bm, hook_pts, [0.008, 0.007, 0.007], segments=4, mat_idx=5, smooth=True)
    tilt_sc = 0.06
    bar_l = kit.g2b(sx_sc - 0.20, 1.88 - 0.20 * math.sin(tilt_sc), sz_sc)
    bar_r = kit.g2b(sx_sc + 0.20, 1.88 + 0.20 * math.sin(tilt_sc), sz_sc)
    kit.add_bm_tube(bm, [bar_l, bar_r], [0.008, 0.008], segments=4, mat_idx=4, smooth=True)
    kit.add_bm_tube(bm, [kit.g2b(sx_sc, 1.87, sz_sc), kit.g2b(sx_sc, 1.96, sz_sc)], [0.006, 0.003], segments=4, mat_idx=4, smooth=False)
    for end_b, pan_y in ((bar_l, 1.54), (bar_r, 1.57)):
        pan_c = Vector((end_b.x, end_b.y, pan_y))
        for ang_c in (0.0, 2.094, 4.188):
            rim_p = pan_c + Vector((0.076 * math.cos(ang_c), 0.076 * math.sin(ang_c), 0.015))
            kit.add_bm_tube(bm, [end_b, rim_p], [0.003, 0.003], segments=4, mat_idx=5, cap_start=False, cap_end=False, smooth=False)
        kit.add_bm_lathe(
            bm, [(0.005, 0.0), (0.062, 0.008), (0.082, 0.018)],
            segments=6, center_b=(pan_c.x, pan_c.y, pan_c.z), mat_idx=4, smooth=True,
        )
    kit.add_bm_lathe(bm, [(0.022, 1.578), (0.018, 1.615), (0.006, 1.625)], segments=5, center_b=(bar_r.x, bar_r.y, 0.0), mat_idx=4, smooth=True)

    # 7b. Hanging market plaque sign under right front beam (x=+1.18, y=1.60..2.00, z=+0.94)
    for rx_ring in (1.00, 1.36):
        rc = kit.g2b(rx_ring, 2.025, 0.94)
        ring_pts = [
            rc + Vector((0.0, -0.022, 0.0)),
            rc + Vector((0.0, 0.0, 0.035)),
            rc + Vector((0.0, 0.022, 0.0)),
            rc + Vector((0.0, 0.0, -0.035)),
            rc + Vector((0.0, -0.022, 0.0)),
        ]
        kit.add_bm_tube(bm, ring_pts, [0.008] * len(ring_pts), segments=4, mat_idx=5, cap_start=False, cap_end=False, smooth=True)
    # Oak frame backing + warm cream outer board + royal-indigo central panel
    _box_g(bm, 0.92, 1.44, 1.60, 2.00, 0.924, 0.956, bevel=0.0, mat_idx=0, part_idx=230)
    _box_g(bm, 0.96, 1.40, 1.64, 1.96, 0.920, 0.960, bevel=0.0, mat_idx=3, vcol_rgb=(0.98, 0.93, 0.80))
    _box_g(bm, 1.00, 1.36, 1.67, 1.93, 0.918, 0.962, bevel=0.0, mat_idx=3, vcol_rgb=(0.24, 0.45, 0.82))
    # Enlarged sunlit brass fruit emblem embossed on both faces
    for fz_em in (0.915, 0.965):
        _box_oriented(
            bm, kit.g2b(1.18, 1.79, fz_em), (0.090, 0.010, 0.090),
            bevel=0.0, mat_idx=4, rot_euler_b=(0.0, math.radians(45.0), 0.0),
        )
        _box_g(bm, 1.170, 1.190, 1.848, 1.885, fz_em - 0.005, fz_em + 0.005, bevel=0.0, mat_idx=4)

    # 7c. Three hanging herb/garlic bundles under front & side eaves (mat_ivy + mat_fabric_cream)
    herb_bundles = [
        (-1.54, 2.12, 0.48, 0.15),   # left side eave
        (0.18, 2.08, 0.92, -0.10),   # front center-right eave
        (1.54, 2.12, 0.48, 0.25),    # right side eave
    ]
    col_main = kit.ensure_vcol_layer(bm)
    for idx_hb, (hx, hy_top, hz, hyaw) in enumerate(herb_bundles):
        # Hanging twine cord & braided neck
        cord_top = kit.g2b(hx, hy_top, hz)
        cord_mid = kit.g2b(hx, hy_top - 0.16, hz)
        kit.add_bm_tube(bm, [cord_top, cord_mid], [0.006, 0.012], segments=4, mat_idx=3, cap_start=False, smooth=True, vcol_rgb=(0.86, 0.78, 0.62))
        # 2 cream garlic bulbs clustered at bottom of braid
        for kb in range(2):
            ba = hyaw + math.pi * kb
            bx = hx + 0.032 * math.cos(ba)
            bz = hz + 0.032 * math.sin(ba)
            bc = kit.g2b(bx, hy_top - 0.27, bz)
            bulb_prof = [(0.005, -0.038), (0.038, -0.012), (0.010, 0.046)]
            kit.add_bm_lathe(bm, bulb_prof, segments=5, center_b=(bc.x, bc.y, bc.z), mat_idx=3, cap_bottom=True, cap_top=True, smooth=True, vcol_rgb=(0.98, 0.94, 0.86))
        # 2 crossed emerald herb-sprig leaf cards (mat_idx=6 mat_ivy, UV=(0..1, 0..1), UV2=(0.002, 0.002))
        card_c = kit.g2b(hx, hy_top - 0.30, hz)
        for kc in range(2):
            ang_c = hyaw + (math.pi * kc) * 0.5
            ca, sa = math.cos(ang_c), math.sin(ang_c)
            hw, hh = 0.090, 0.135
            pts_c = [
                card_c + Vector((-hw * ca, -hw * sa, hh)),
                card_c + Vector((hw * ca, hw * sa, hh)),
                card_c + Vector((hw * ca, hw * sa, -hh)),
                card_c + Vector((-hw * ca, -hw * sa, -hh)),
            ]
            verts_c = [bm.verts.new(p) for p in pts_c]
            fc = bm.faces.new(verts_c)
            fc.material_index = 6
            fc.smooth = True
            for idx_l, (loop, uv) in enumerate(zip(fc.loops, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])):
                loop[uv0_main].uv = uv
                loop[uv2_main].uv = (0.002, 0.002)
                loop[col_main] = (0.92, 1.00, 0.78, 1.0) if idx_l < 2 else (0.74, 0.90, 0.60, 1.0)

    # 8. Smooth supple 32x6 canvas awning (mat_idx = 1, thick=0.012m, smooth cosine scallops, gentle catenary sag)
    aw_bm = bmesh.new()
    uv_aw = aw_bm.loops.layers.uv.new("UVMap")
    col_aw = kit.ensure_vcol_layer(aw_bm, default=(1.0, 1.0, 1.0, 1.0))

    nx, nz_slope = 32, 4  # 4 slope rows + 2 valance rows = 6 quad bands (32x6)
    nz_total = nz_slope + 2
    thick = 0.012
    rafters_x = (-1.52, -0.51, 0.51, 1.52)

    def _awning_pt(u_norm: float, j_row: int) -> tuple[Vector, float, float]:
        gx = -1.72 + 3.44 * u_norm
        if j_row <= nz_slope:
            t_s = j_row / float(nz_slope)
            gz = -1.06 + 2.28 * t_s
            y_line = 2.75 - 0.67 * t_s
            # Smooth catenary sag (-0.120m) between rafters
            sag = 0.0
            for b_i in range(3):
                xa, xb = rafters_x[b_i], rafters_x[b_i + 1]
                if xa <= gx <= xb:
                    bt = (gx - xa) / (xb - xa)
                    sag = -0.120 * math.sin(bt * math.pi) * math.sin(t_s * math.pi)
                    break
            else:
                over = (abs(gx) - 1.52) / 0.20
                sag = -0.022 * over * t_s
            fold = 0.018 * math.sin(u_norm * math.pi * 5.0 + t_s * 1.4) * math.sin(t_s * math.pi)
            gy = y_line + sag + fold
            v_uv = 0.85 * t_s
            return kit.g2b(gx, gy, gz), v_uv, fold
        else:
            # Smooth cosine-scalloped supple front valance edge (NO zigzags!)
            frac = (j_row - nz_slope) / 2.0
            scallop = 0.5 - 0.5 * math.cos(u_norm * math.pi * 8.0)
            drop = 0.16 + 0.082 * scallop
            over = (abs(gx) - 1.52) / 0.20 if abs(gx) > 1.52 else 0.0
            y_eave = 2.08 - 0.022 * over
            gy = y_eave - drop * frac
            gz = 1.22 + 0.016 * frac + 0.012 * math.sin(u_norm * math.pi * 5.0 + 1.4) * frac
            v_uv = 0.85 + 0.15 * frac
            return kit.g2b(gx, gy, gz), v_uv, 0.0

    top_grid = [[None] * (nz_total + 1) for _ in range(nx + 1)]
    bot_grid = [[None] * (nz_total + 1) for _ in range(nx + 1)]
    uv_grid = [[(0.0, 0.0)] * (nz_total + 1) for _ in range(nx + 1)]
    fold_grid = [[0.0] * (nz_total + 1) for _ in range(nx + 1)]

    for i in range(nx + 1):
        u_n = i / float(nx)
        for j in range(nz_total + 1):
            p_b, v_uv, fold_val = _awning_pt(u_n, j)
            n_dir = Vector((0.0, 0.28, 0.96)).normalized() if j <= nz_slope else Vector((0.0, -1.0, 0.10)).normalized()
            top_grid[i][j] = aw_bm.verts.new(p_b)
            bot_grid[i][j] = aw_bm.verts.new(p_b - n_dir * thick)
            uv_grid[i][j] = (u_n * 4.0, v_uv)
            fold_grid[i][j] = fold_val

    for i in range(nx):
        for j in range(nz_total):
            # Top / outer surface
            ft = aw_bm.faces.new([top_grid[i][j], top_grid[i + 1][j], top_grid[i + 1][j + 1], top_grid[i][j + 1]])
            ft.smooth = True
            for loop, (ii, jj) in zip(ft.loops, [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]):
                loop[uv_aw].uv = uv_grid[ii][jj]
                u_ii = ii / float(nx)
                if jj > nz_slope:
                    scallop_ii = 0.5 - 0.5 * math.cos(u_ii * math.pi * 8.0)
                    plank_var = 0.03 * math.sin(u_ii * math.pi * 5.0 + 0.6)
                    shade = max(0.84, min(1.03, 0.88 + 0.12 * (1.0 - scallop_ii) + plank_var))
                else:
                    shade = max(0.84, min(1.03, 0.935 + 0.095 * (fold_grid[ii][jj] / 0.018)))
                loop[col_aw] = (
                    min(1.0, shade),
                    min(1.0, shade * 0.99),
                    min(1.0, shade * 0.97),
                    1.0,
                )

            # Underside / inner surface with gentle Col bounce (0.80..0.92)
            fb = aw_bm.faces.new([bot_grid[i + 1][j], bot_grid[i][j], bot_grid[i][j + 1], bot_grid[i + 1][j + 1]])
            fb.smooth = True
            for loop, (ii, jj) in zip(fb.loops, [(i + 1, j), (i, j), (i, j + 1), (i + 1, j + 1)]):
                loop[uv_aw].uv = uv_grid[ii][jj]
                t_v = jj / float(nz_total)
                under_ao = 0.80 + 0.12 * t_v
                if jj > nz_slope:
                    u_ii = ii / float(nx)
                    scallop_ii = 0.5 - 0.5 * math.cos(u_ii * math.pi * 8.0)
                    under_ao *= 0.94 + 0.06 * (1.0 - scallop_ii)
                loop[col_aw] = (under_ao, under_ao * 0.99, min(1.0, under_ao * 1.02), 1.0)

    # Perimeter edge caps
    for i in range(nx):
        f_bk = aw_bm.faces.new([bot_grid[i][0], bot_grid[i + 1][0], top_grid[i + 1][0], top_grid[i][0]])
        for loop, ii in zip(f_bk.loops, (i, i + 1, i + 1, i)):
            loop[uv_aw].uv = uv_grid[ii][0]
            loop[col_aw] = (0.86, 0.86, 0.86, 1.0)
        f_fr = aw_bm.faces.new([top_grid[i][nz_total], top_grid[i + 1][nz_total], bot_grid[i + 1][nz_total], bot_grid[i][nz_total]])
        for loop, ii in zip(f_fr.loops, (i, i + 1, i + 1, i)):
            loop[uv_aw].uv = uv_grid[ii][nz_total]
            loop[col_aw] = (0.88, 0.88, 0.88, 1.0)
    for j in range(nz_total):
        f_l = aw_bm.faces.new([bot_grid[0][j], top_grid[0][j], top_grid[0][j + 1], bot_grid[0][j + 1]])
        for loop, jj in zip(f_l.loops, (j, j, j + 1, j + 1)):
            loop[uv_aw].uv = uv_grid[0][jj]
            loop[col_aw] = (0.90, 0.90, 0.90, 1.0)
        f_r = aw_bm.faces.new([top_grid[nx][j], bot_grid[nx][j], bot_grid[nx][j + 1], top_grid[nx][j + 1]])
        for loop, jj in zip(f_r.loops, (j, j, j + 1, j + 1)):
            loop[uv_aw].uv = uv_grid[nx][jj]
            loop[col_aw] = (0.90, 0.90, 0.90, 1.0)

    # Supple rolled hem tube (0.011m) along cosine-scalloped front valance bottom edge
    hem_pts = [0.5 * (top_grid[i][nz_total].co + bot_grid[i][nz_total].co) for i in range(0, nx + 1, 2)]
    kit.add_bm_tube(aw_bm, hem_pts, [0.011] * len(hem_pts), segments=4, mat_idx=0, smooth=True, vcol_rgb=(0.90, 0.89, 0.88))
    # Project planar UVs across awning + rolled hem cleanly (u=0..4, v=0..1)
    slope_v_dir = (kit.g2b(0.0, 2.08, 1.22) - kit.g2b(0.0, 2.75, -1.06)).normalized()
    kit.apply_planar_uv(
        aw_bm,
        origin_b=kit.g2b(-1.72, 2.75, -1.06),
        u_axis_b=(1.0, 0.0, 0.0),
        v_axis_b=slope_v_dir,
        u_range=(0.0, 4.0),
        v_range=(0.0, 1.0),
        span_u=3.44,
        span_v=2.60,
    )
    kit.merge_tmp_bm(bm, aw_bm, mat_idx=1, preserve_uv=True)

    # Brass awning front rod + finials
    kit.add_bm_tube(bm, [kit.g2b(-1.76, 2.04, 1.15), kit.g2b(1.76, 2.04, 1.15)], [0.015, 0.015], segments=5, mat_idx=4)
    for bx in (-1.78, 1.78):
        kit.add_bm_lathe(bm, [(0.008, -0.025), (0.032, 0.0), (0.008, 0.025)], segments=5, center_b=kit.g2b(bx, 2.04, 1.15), mat_idx=4, smooth=True)

    bake_metal_sheen_vcol(bm, {4, 5}, z_lo=0.80, z_hi=2.15)
    for f in bm.faces:
        if f.material_index != 6:
            for loop in f.loops:
                loop[uv2_main].uv = (0.002, 0.002)

    obj_name = "MarketStallBlueClean" if blue_variant else "MarketStallClean"
    glb_name = "market_stall_blue_clean.glb" if blue_variant else "market_stall_clean.glb"
    max_tris = 6800 if blue_variant else 5800
    max_bytes = 720000 if blue_variant else 625000

    obj = kit.finalize_mesh_object(
        obj_name,
        bm,
        mat_names,
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=1.5,
        preserve_uv_mats={1, 2, 6},
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.68,
    )
    out_glb = kit.export_glb([obj], glb_name, expected_min_y=0.0, min_y_tol=0.01)
    me = obj.data
    total_tris = sum(max(1, len(p.vertices) - 2) for p in me.polygons)
    size_bytes = out_glb.stat().st_size
    assert total_tris <= max_tris, f"{glb_name} tris {total_tris} > {max_tris}"
    assert size_bytes <= max_bytes, f"{glb_name} size {size_bytes} > {max_bytes}"
    low_xs = [v.co.x for v in me.vertices if v.co.z < 1.80]
    low_zs = [-v.co.y for v in me.vertices if v.co.z < 1.80]
    assert min(low_xs) >= -2.10 and max(low_xs) <= 2.04, f"lower X out of Col_MarketStall: {min(low_xs):.4f}..{max(low_xs):.4f}"
    assert min(low_zs) >= -0.99 and max(low_zs) <= 1.05, f"lower Z out of Col_MarketStall: {min(low_zs):.4f}..{max(low_zs):.4f}"
    print(
        f"[ASSERT OK] {glb_name}: tris={total_tris}<={max_tris}, bytes={size_bytes}<={max_bytes}, "
        f"lower_x={min(low_xs):.4f}..{max(low_xs):.4f}, lower_z={min(low_zs):.4f}..{max(low_zs):.4f}"
    )


def build_maro_bell_banner() -> None:
    """Natural 3D vertical cloth waves & breeze billow, wrought-iron loops, gold-tasseled trim, VCOL + ground AO."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # Materials: 0 = mat_oak_timber, 1 = mat_wrought_iron, 2 = mat_brass, 3 = mat_maro_banner
    _box_g(bm, -0.14, 0.14, 0.00, 0.34, -0.14, 0.14, bevel=0.020, mat_idx=0, part_idx=1)
    _box_g(bm, -0.11, 0.11, 0.34, 0.42, -0.11, 0.11, bevel=0.015, mat_idx=0, part_idx=2)
    _box_g(bm, -0.075, 0.075, 0.40, 3.66, -0.075, 0.075, bevel=0.016, mat_idx=0, part_idx=3)
    _box_g(bm, -0.105, 0.105, 3.60, 3.70, -0.105, 0.105, bevel=0.015, mat_idx=0, part_idx=4)
    kit.add_bm_lathe(
        bm, [(0.075, 3.70), (0.055, 3.73), (0.042, 3.77), (0.018, 3.82), (0.007, 3.85)],
        segments=12, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=2, smooth=True,
    )

    for y0, y1 in ((2.80, 2.88), (3.38, 3.48)):
        _box_g(bm, -0.086, 0.086, y0, y1, -0.086, 0.086, bevel=0.008, mat_idx=1)

    kit.add_bm_tube(bm, [kit.g2b(-0.14, 3.43, 0.0), kit.g2b(1.16, 3.43, 0.0)], [0.021, 0.021], segments=10, mat_idx=1, smooth=True)
    for fx in (-0.17, 1.19):
        tmp_f = bmesh.new()
        bmesh.ops.create_icosphere(tmp_f, subdivisions=1, radius=0.040)
        bmesh.ops.translate(tmp_f, vec=kit.g2b(fx, 3.43, 0.0), verts=tmp_f.verts)
        for f in tmp_f.faces:
            f.smooth = True
        kit.merge_tmp_bm(bm, tmp_f, mat_idx=2)
    for rx in (-0.13, 1.15):
        kit.add_bm_ring_beveled(
            bm, 0.034, 0.020, 0.012, bevel=0.004, segments=14,
            center_b=kit.g2b(rx, 3.43, 0.0), rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "Y"), mat_idx=2,
        )

    lower_brace = [
        kit.g2b(0.06, 2.84, 0.0), kit.g2b(0.20, 2.93, 0.0),
        kit.g2b(0.32, 3.16, 0.0), kit.g2b(0.46, 3.35, 0.0), kit.g2b(0.64, 3.43, 0.0),
    ]
    kit.add_bm_tube(bm, lower_brace, [0.017, 0.016, 0.015, 0.015, 0.015], segments=8, mat_idx=1, smooth=True)
    volute_pts = [
        kit.g2b(0.28, 3.12, 0.0), kit.g2b(0.18, 3.20, 0.0), kit.g2b(0.18, 3.31, 0.0),
        kit.g2b(0.27, 3.33, 0.0), kit.g2b(0.31, 3.26, 0.0), kit.g2b(0.25, 3.23, 0.0),
    ]
    kit.add_bm_tube(bm, volute_pts, [0.011] * len(volute_pts), segments=8, mat_idx=1, smooth=True)
    upper_brace = [kit.g2b(0.06, 3.60, 0.0), kit.g2b(0.24, 3.58, 0.0), kit.g2b(0.44, 3.50, 0.0), kit.g2b(0.68, 3.44, 0.0)]
    kit.add_bm_tube(bm, upper_brace, [0.013, 0.012, 0.012, 0.012], segments=8, mat_idx=1, smooth=True)

    w_banner = 0.85
    h_banner = 2.15
    x_left = 0.20
    y_top = 3.37
    y_min = y_top - h_banner  # 1.22m
    notch_h = 0.32
    half_t = 0.008

    for rx in (0.26, 0.50, 0.75, 0.99):
        kit.add_bm_ring_beveled(
            bm, 0.042, 0.028, 0.011, bevel=0.003, segments=14,
            center_b=kit.g2b(rx, 3.40, 0.0), rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "Y"), mat_idx=1,
        )
        _box_g(bm, rx - 0.025, rx + 0.025, 3.33, 3.39, -0.022, 0.022, bevel=0.004, mat_idx=2)

    def banner_wave(u_norm: float, s: float) -> tuple[float, float]:
        t_down = 1.0 - s
        gz = (
            0.16 * (t_down ** 1.05) * math.sin(t_down * math.pi * 1.35 + u_norm * 0.95)
            + 0.036 * math.sin(u_norm * math.pi * 3.0) * (t_down ** 0.75)
        )
        gx_sway = 0.075 * math.sin(t_down * math.pi * 0.85)
        gx_pull = -0.014 * (t_down ** 1.2) * (u_norm - 0.5)
        return (gx_sway + gx_pull, gz)

    trim_pts_l, trim_pts_r = [], []
    for k in range(11):
        u_l = 0.5 * (k / 10.0)
        u_r = 0.5 + 0.5 * (k / 10.0)
        for u_val, lst in ((u_l, trim_pts_l), (u_r, trim_pts_r)):
            y_b = y_min + notch_h * (1.0 - abs(2.0 * u_val - 1.0))
            dx_p, gz_w = banner_wave(u_val, 0.0)
            lst.append(kit.g2b(x_left + w_banner * u_val + dx_p, y_b, gz_w))
    kit.add_bm_tube(bm, trim_pts_l, [0.013] * len(trim_pts_l), segments=8, mat_idx=2, smooth=True)
    kit.add_bm_tube(bm, trim_pts_r, [0.013] * len(trim_pts_r), segments=8, mat_idx=2, smooth=True)

    for u_t in (0.0, 0.5, 1.0):
        yb = y_min + notch_h * (1.0 - abs(2.0 * u_t - 1.0))
        dx_p, gz_w = banner_wave(u_t, 0.0)
        tx = x_left + w_banner * u_t + dx_p
        cb = kit.g2b(tx, 0.0, gz_w)
        tassel_prof = [
            (0.008, yb - 0.14), (0.028, yb - 0.12), (0.022, yb - 0.06),
            (0.012, yb - 0.03), (0.024, yb - 0.01), (0.010, yb + 0.01),
        ]
        kit.add_bm_lathe(bm, tassel_prof, segments=10, center_b=(cb.x, cb.y, 0.0), mat_idx=2, smooth=True)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.20)
    bake_metal_sheen_vcol(bm, {1, 2}, z_lo=1.0, z_hi=3.9)
    kit.apply_world_box_uv(bm, scale_m=1.5)

    nx, ny = 14, 22
    cloth_bm = bmesh.new()
    uv_layer = cloth_bm.loops.layers.uv.new("UVMap")
    col_layer = kit.ensure_vcol_layer(cloth_bm, default=(1.0, 1.0, 1.0, 1.0))
    vf = [[None] * (ny + 1) for _ in range(nx + 1)]
    vb = [[None] * (ny + 1) for _ in range(nx + 1)]
    uv_grid = [[(0.0, 0.0)] * (ny + 1) for _ in range(nx + 1)]
    shade_grid = [[1.0] * (ny + 1) for _ in range(nx + 1)]

    for i in range(nx + 1):
        u_norm = i / float(nx)
        y_bot = y_min + notch_h * (1.0 - abs(2.0 * u_norm - 1.0))
        for j in range(ny + 1):
            s = j / float(ny)
            gy = y_bot + s * (y_top - y_bot)
            dx_p, gz_mid = banner_wave(u_norm, s)
            gx = x_left + w_banner * u_norm + dx_p
            v_uv = max(0.0, min(1.0, (gy - y_min) / h_banner))
            vf[i][j] = cloth_bm.verts.new(kit.g2b(gx, gy, gz_mid + half_t))
            vb[i][j] = cloth_bm.verts.new(kit.g2b(gx, gy, gz_mid - half_t))
            uv_grid[i][j] = (u_norm, v_uv)
            fold_sh = 0.88 + 0.12 * math.sin(u_norm * math.pi * 3.0) * (1.0 - s)
            top_sh = 0.84 + 0.16 * min(1.0, (1.0 - s) / 0.15)
            shade_grid[i][j] = fold_sh * top_sh

    for i in range(nx):
        for j in range(ny):
            f = cloth_bm.faces.new([vf[i][j], vf[i + 1][j], vf[i + 1][j + 1], vf[i][j + 1]])
            f.smooth = True
            for loop, (ii, jj) in zip(f.loops, [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]):
                loop[uv_layer].uv = uv_grid[ii][jj]
                sh = shade_grid[ii][jj]
                loop[col_layer] = (sh, sh, sh, 1.0)

    for i in range(nx):
        for j in range(ny):
            f = cloth_bm.faces.new([vb[i + 1][j], vb[i][j], vb[i][j + 1], vb[i + 1][j + 1]])
            f.smooth = True
            uvs = [
                (1.0 - uv_grid[i + 1][j][0], uv_grid[i + 1][j][1]),
                (1.0 - uv_grid[i][j][0], uv_grid[i][j][1]),
                (1.0 - uv_grid[i][j + 1][0], uv_grid[i][j + 1][1]),
                (1.0 - uv_grid[i + 1][j + 1][0], uv_grid[i + 1][j + 1][1]),
            ]
            shs = [shade_grid[i + 1][j], shade_grid[i][j], shade_grid[i][j + 1], shade_grid[i + 1][j + 1]]
            for loop, uv, sh in zip(f.loops, uvs, shs):
                loop[uv_layer].uv = uv
                loop[col_layer] = (sh * 0.94, sh * 0.94, sh * 0.96, 1.0)

    for i in range(nx):
        fb = cloth_bm.faces.new([vb[i][0], vb[i + 1][0], vf[i + 1][0], vf[i][0]])
        fb.smooth = False
        for loop, uv in zip(fb.loops, [uv_grid[i][0], uv_grid[i + 1][0], uv_grid[i + 1][0], uv_grid[i][0]]):
            loop[uv_layer].uv = uv
        ft = cloth_bm.faces.new([vf[i][ny], vf[i + 1][ny], vb[i + 1][ny], vb[i][ny]])
        ft.smooth = False
        for loop, uv in zip(ft.loops, [uv_grid[i][ny], uv_grid[i + 1][ny], uv_grid[i + 1][ny], uv_grid[i][ny]]):
            loop[uv_layer].uv = uv
    for j in range(ny):
        fl = cloth_bm.faces.new([vb[0][j], vf[0][j], vf[0][j + 1], vb[0][j + 1]])
        fl.smooth = False
        for loop, uv in zip(fl.loops, [uv_grid[0][j], uv_grid[0][j], uv_grid[0][j + 1], uv_grid[0][j + 1]]):
            loop[uv_layer].uv = uv
        fr = cloth_bm.faces.new([vf[nx][j], vb[nx][j], vb[nx][j + 1], vf[nx][j + 1]])
        fr.smooth = False
        for loop, uv in zip(fr.loops, [uv_grid[nx][j], uv_grid[nx][j], uv_grid[nx][j + 1], uv_grid[nx][j + 1]]):
            loop[uv_layer].uv = uv

    kit.merge_tmp_bm(bm, cloth_bm, mat_idx=3, preserve_uv=True)

    obj = kit.finalize_mesh_object(
        "MaroBellBannerClean",
        bm,
        ["mat_oak_timber", "mat_wrought_iron", "mat_brass", "mat_maro_banner"],
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.60,
    )
    kit.export_glb([obj], "maro_bell_banner_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


def _add_planter_cupped_cards(
    bm: bmesh.types.BMesh,
    uv0_layer,
    uv2_layer,
    col_layer,
    center_g: Vector,
    radius: float,
    card_count: int,
    size_range: tuple[float, float],
    col_lit: tuple[float, float, float],
    col_shade: tuple[float, float, float],
    mat_idx: int,
    seed: int,
    vert_normals_out: list[Vector],
    theta_min_deg: float = 4.0,
    theta_max_deg: float = 128.0,
) -> None:
    """Create 3D cupped radial sphere-normal blossom/foliage cluster cards around center_g."""
    c_b = kit.g2b(center_g.x, center_g.y, center_g.z)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    t_min_cos = math.cos(math.radians(theta_max_deg))
    t_max_cos = math.cos(math.radians(theta_min_deg))

    for i in range(card_count):
        frac = (i + 0.5) / float(card_count)
        cos_t = t_max_cos - frac * (t_max_cos - t_min_cos)
        sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
        phi = golden * i + seed * 1.17

        dir_unit = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
        shell_r = radius * (0.80 + 0.24 * _hash01(i, seed + 5))
        card_center = c_b + dir_unit * shell_r

        up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_unit.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        tu = dir_unit.cross(up_ref).normalized()
        tv = tu.cross(dir_unit).normalized()
        roll = (_hash01(i, seed + 19) - 0.5) * 1.6
        cr, sr = math.cos(roll), math.sin(roll)
        ax_u = (tu * cr + tv * sr).normalized()
        ax_v = (tv * cr - tu * sr).normalized()

        tilt_u = (_hash01(i, seed + 31) - 0.5) * 0.55
        tilt_v = (_hash01(i, seed + 43) - 0.5) * 0.55
        card_nrm = (dir_unit + ax_u * tilt_u + ax_v * tilt_v).normalized()
        ax_u = card_nrm.cross(ax_v).normalized()
        ax_v = ax_u.cross(card_nrm).normalized()

        size = size_range[0] + (size_range[1] - size_range[0]) * _hash01(i, seed + 59)
        half = size * 0.5
        cup_depth = size * 0.14

        grid = [[None] * 3 for _ in range(3)]
        uv_vals = [0.0, 0.5, 1.0]
        for gy in range(3):
            for gx in range(3):
                nx = gx - 1.0
                ny = gy - 1.0
                dist_norm = math.sqrt(nx * nx + ny * ny) / math.sqrt(2.0)
                cup = (1.0 - dist_norm * dist_norm) * cup_depth
                pos = card_center + ax_u * (nx * half) + ax_v * (ny * half) + card_nrm * cup
                if pos.z < 0.34:
                    pos.z = 0.34 + 0.02 * _hash01(i * 9 + gy * 3 + gx, seed)
                v = bm.verts.new(pos)
                grid[gy][gx] = v
                sphere_nrm = (pos - c_b + Vector((0.0, 0.0, 0.16))).normalized()
                vert_normals_out.append(sphere_nrm)

        for qy in range(2):
            for qx in range(2):
                f = bm.faces.new([grid[qy][qx], grid[qy][qx + 1], grid[qy + 1][qx + 1], grid[qy + 1][qx]])
                f.material_index = mat_idx
                f.smooth = True
                for loop, (ix, iy) in zip(f.loops, [(qx, qy), (qx + 1, qy), (qx + 1, qy + 1), (qx, qy + 1)]):
                    loop[uv0_layer].uv = (uv_vals[ix], uv_vals[iy])
                    edge_dist = math.sqrt((ix - 1) ** 2 + (iy - 1) ** 2) / math.sqrt(2.0)
                    loop[uv2_layer].uv = (0.14, edge_dist * 0.65)
                    sun_t = max(0.0, min(1.0, 0.5 + 0.5 * ((loop.vert.co - c_b).normalized().z)))
                    r_c = col_shade[0] + (col_lit[0] - col_shade[0]) * sun_t
                    g_c = col_shade[1] + (col_lit[1] - col_shade[1]) * sun_t
                    b_c = col_shade[2] + (col_lit[2] - col_shade[2]) * sun_t
                    loop[col_layer] = (r_c, g_c, b_c, 1.0)


def build_hydrangea_planter() -> None:
    """PlanterBox, PlanterLeafCore & HydrangeaCards — all primitives VCOL=True + ground AO."""
    kit.reset_scene()
    bm_box = bmesh.new()
    kit.ensure_vcol_layer(bm_box, default=(1.0, 1.0, 1.0, 1.0))
    # Materials for box: 0=mat_ashlar, 1=mat_oak_timber, 2=mat_wrought_iron
    _box_g(bm_box, -0.71, 0.71, 0.00, 0.11, -0.37, 0.37, bevel=0.018, mat_idx=0, part_idx=1)
    _box_g(bm_box, -0.68, 0.68, 0.10, 0.16, -0.34, 0.34, bevel=0.012, mat_idx=0, part_idx=2)
    _box_g(bm_box, -0.64, 0.64, 0.14, 0.52, -0.31, 0.31, bevel=0.012, mat_idx=1, part_idx=3)
    for idx_b, bx in enumerate((-0.36, 0.0, 0.36)):
        _box_g(bm_box, bx - 0.032, bx + 0.032, 0.14, 0.51, -0.325, 0.325, bevel=0.006, mat_idx=1, part_idx=10 + idx_b)
    p_idx = 20
    for px in (-0.63, 0.63):
        for pz in (-0.30, 0.30):
            _box_g(bm_box, px - 0.075, px + 0.075, 0.12, 0.56, pz - 0.068, pz + 0.068, bevel=0.014, mat_idx=1, part_idx=p_idx)
            p_idx += 1
            for sy in (0.20, 0.44):
                _box_g(bm_box, px - 0.082, px + 0.082, sy - 0.020, sy + 0.020, pz - 0.075, pz + 0.075, bevel=0.004, mat_idx=2)
    _box_g(bm_box, -0.70, 0.70, 0.50, 0.57, -0.36, -0.25, bevel=0.015, mat_idx=0, part_idx=30)
    _box_g(bm_box, -0.70, 0.70, 0.50, 0.57, 0.25, 0.36, bevel=0.015, mat_idx=0, part_idx=31)
    _box_g(bm_box, -0.70, -0.57, 0.50, 0.57, -0.36, 0.36, bevel=0.015, mat_idx=0, part_idx=32)
    _box_g(bm_box, 0.57, 0.70, 0.50, 0.57, -0.36, 0.36, bevel=0.015, mat_idx=0, part_idx=33)

    kit.bake_cavity_and_band_ao(bm_box, cavity_strength=0.22)
    bake_metal_sheen_vcol(bm_box, {2}, z_lo=0.16, z_hi=0.50)
    box_obj = kit.finalize_mesh_object(
        "PlanterBox",
        bm_box,
        ["mat_ashlar", "mat_oak_timber", "mat_wrought_iron"],
        smooth_sharp_angle_deg=38.0,
        box_uv_scale=1.5,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.58,
    )

    bm_core = bmesh.new()
    col_core = bm_core.loops.layers.color.new("Col")
    core_normals: list[Vector] = []
    for cx, cy, cz, cr in (
        (-0.40, 0.60, 0.02, 0.11), (-0.14, 0.62, -0.02, 0.12),
        (0.14, 0.63, 0.02, 0.12), (0.40, 0.60, -0.02, 0.11),
    ):
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=1, radius=cr)
        c_b = kit.g2b(cx, cy, cz)
        bmesh.ops.translate(tmp, vec=c_b, verts=tmp.verts)
        vmap = {v: bm_core.verts.new(v.co) for v in tmp.verts}
        for v in tmp.verts:
            core_normals.append((v.co - c_b + Vector((0, 0, 0.15))).normalized())
        for f in tmp.faces:
            nf = bm_core.faces.new([vmap[v] for v in f.verts])
            nf.smooth = True
            for loop in nf.loops:
                rel_n = (loop.vert.co - c_b).normalized()
                sun_t = max(0.0, min(1.0, 0.5 + 0.5 * (0.78 * rel_n.z + 0.22 * rel_n.x)))
                loop[col_core] = (
                    0.22 + 0.22 * sun_t,
                    0.40 + 0.24 * sun_t,
                    0.30 + 0.18 * sun_t,
                    1.0,
                )
        tmp.free()
    kit.apply_world_box_uv(bm_core, scale_m=1.5)
    core_mesh = bpy.data.meshes.new("PlanterLeafCore")
    bm_core.verts.ensure_lookup_table()
    bm_core.to_mesh(core_mesh)
    bm_core.free()
    core_mesh.materials.append(kit.get_material("mat_canopy_core_emerald"))
    core_mesh.polygons.foreach_set("use_smooth", [True] * len(core_mesh.polygons))
    if len(core_mesh.color_attributes) > 0:
        core_mesh.color_attributes.active_color = core_mesh.color_attributes[0]
        if hasattr(core_mesh.color_attributes, "render_color_index"):
            core_mesh.color_attributes.render_color_index = 0
    core_mesh.normals_split_custom_set_from_vertices([tuple(n) for n in core_normals])
    core_obj = bpy.data.objects.new("PlanterLeafCore", core_mesh)
    bpy.context.scene.collection.objects.link(core_obj)

    bm_cards = bmesh.new()
    uv0 = bm_cards.loops.layers.uv.new("UVMap")
    uv2 = bm_cards.loops.layers.uv.new("UV2")
    col = bm_cards.loops.layers.color.new("Col")
    card_normals: list[Vector] = []

    rim_leaves = [
        (Vector((-0.56, 0.56, 0.14)), 0.21, 9, 101),
        (Vector((-0.24, 0.57, 0.24)), 0.22, 9, 102),
        (Vector((0.08, 0.57, 0.25)), 0.22, 9, 103),
        (Vector((0.40, 0.57, 0.22)), 0.22, 9, 104),
        (Vector((0.58, 0.55, 0.04)), 0.20, 8, 105),
        (Vector((-0.44, 0.56, -0.22)), 0.21, 9, 106),
        (Vector((0.02, 0.57, -0.24)), 0.22, 9, 107),
        (Vector((0.46, 0.56, -0.22)), 0.21, 9, 108),
    ]
    for c_g, rad, cnt, sd in rim_leaves:
        _add_planter_cupped_cards(
            bm_cards, uv0, uv2, col, c_g, rad, cnt, (0.24, 0.34),
            col_lit=(0.56, 0.80, 0.68), col_shade=(0.24, 0.48, 0.40),
            mat_idx=2, seed=sd, vert_normals_out=card_normals, theta_min_deg=35.0, theta_max_deg=135.0,
        )

    # Neutral-bright VCOL modulation so mat_hydrangea_purple (mat_idx=0) and mat_hydrangea_pink (mat_idx=1)
    # drive saturated royal-violet, periwinkle-blue, and rose-pink hydrangea globes matching ref_05
    violet_lit = (0.98, 0.94, 1.00)
    violet_shade = (0.76, 0.70, 0.88)
    periwinkle_lit = (0.86, 0.94, 1.00)
    periwinkle_shade = (0.64, 0.74, 0.90)
    rose_lit = (1.00, 0.94, 0.98)
    rose_shade = (0.82, 0.70, 0.80)

    umbels = [
        # (center_g, radius, count, lit, shade, mat_idx [0=purple, 1=pink], seed)
        (Vector((-0.52, 0.72, 0.10)), 0.18, 14, violet_lit, violet_shade, 0, 201),
        (Vector((-0.28, 0.82, -0.08)), 0.20, 15, rose_lit, rose_shade, 1, 202),
        (Vector((-0.04, 0.78, 0.16)), 0.19, 15, periwinkle_lit, periwinkle_shade, 0, 203),
        (Vector((0.22, 0.83, -0.05)), 0.20, 15, violet_lit, violet_shade, 0, 204),
        (Vector((0.50, 0.73, 0.11)), 0.18, 14, rose_lit, rose_shade, 1, 205),
        (Vector((-0.50, 0.66, -0.17)), 0.16, 12, periwinkle_lit, periwinkle_shade, 0, 206),
        (Vector((-0.14, 0.68, -0.21)), 0.17, 13, violet_lit, violet_shade, 0, 207),
        (Vector((0.16, 0.68, 0.23)), 0.17, 13, rose_lit, rose_shade, 1, 208),
        (Vector((0.48, 0.66, -0.16)), 0.16, 12, violet_lit, violet_shade, 0, 209),
        (Vector((-0.32, 0.68, 0.21)), 0.16, 12, periwinkle_lit, periwinkle_shade, 0, 210),
        (Vector((-0.62, 0.63, -0.02)), 0.15, 11, rose_lit, rose_shade, 1, 211),
        (Vector((0.62, 0.63, -0.01)), 0.15, 11, periwinkle_lit, periwinkle_shade, 0, 212),
        (Vector((0.02, 0.85, -0.02)), 0.18, 14, violet_lit, violet_shade, 0, 213),
        (Vector((0.36, 0.70, 0.18)), 0.16, 12, rose_lit, rose_shade, 1, 214),
    ]
    for c_g, rad, cnt, c_lit, c_shd, m_idx, sd in umbels:
        _add_planter_cupped_cards(
            bm_cards, uv0, uv2, col, c_g, rad, cnt, (0.22, 0.33),
            col_lit=c_lit, col_shade=c_shd,
            mat_idx=m_idx, seed=sd, vert_normals_out=card_normals, theta_min_deg=4.0, theta_max_deg=128.0,
        )

    # Preserve exact 1.73 x 1.05 x 1.08m Stage 1 footprint
    for v in bm_cards.verts:
        v.co.x = max(-0.86, min(0.86, v.co.x))
        v.co.y = max(-0.535, min(0.535, v.co.y))
        v.co.z = max(0.34, min(1.045, v.co.z))

    cards_mesh = bpy.data.meshes.new("HydrangeaCards")
    bm_cards.verts.ensure_lookup_table()
    if len(card_normals) != len(bm_cards.verts):
        raise RuntimeError(f"HydrangeaCards normal count {len(card_normals)} != {len(bm_cards.verts)}")
    bm_cards.to_mesh(cards_mesh)
    bm_cards.free()
    cards_mesh.materials.append(kit.get_material("mat_hydrangea_purple"))
    cards_mesh.materials.append(kit.get_material("mat_hydrangea_pink"))
    cards_mesh.materials.append(kit.get_material("mat_foliage_emerald"))
    cards_mesh.polygons.foreach_set("use_smooth", [True] * len(cards_mesh.polygons))
    if len(cards_mesh.color_attributes) > 0:
        cards_mesh.color_attributes.active_color = cards_mesh.color_attributes[0]
        if hasattr(cards_mesh.color_attributes, "render_color_index"):
            cards_mesh.color_attributes.render_color_index = 0
    cards_mesh.normals_split_custom_set_from_vertices([tuple(n) for n in card_normals])
    cards_obj = bpy.data.objects.new("HydrangeaCards", cards_mesh)
    bpy.context.scene.collection.objects.link(cards_obj)

    kit.export_glb([box_obj, core_obj, cards_obj], "hydrangea_planter_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_tree_planter_bed() -> None:
    """NEW M1 prop: Low 0.13m octagonal beveled stone tree-bed curb (r=1.04..1.38m, y=-0.04..0.13m) + mossy humus soil + 16 spilling grass/fern tufts + flower clusters + 24 clamped petals."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    uv0_main = bm.loops.layers.uv.new("UVMap")
    uv2 = bm.loops.layers.uv.new("UV2")
    # Materials: 0 = mat_stone_plinth, 1 = mat_bark (soil), 2 = mat_foliage_blossom (fallen petals & flowers), 3 = mat_foliage_emerald (spilling grass/fern tufts)

    outer_r = 1.38
    inner_r = 1.04
    n_sides = 8
    gap_rad = 0.003

    # 1. Foundation ring skirt (y = -0.04..0.04m)
    skirt_prof = [(inner_r - 0.02, -0.04), (outer_r - 0.02, -0.04), (outer_r - 0.02, 0.04), (inner_r - 0.02, 0.04)]
    kit.add_bm_lathe(bm, skirt_prof, segments=8, phase_offset=math.pi / 8.0, mat_idx=0, smooth=False, vcol_rgb=(0.86, 0.85, 0.83))

    # 2. 8 beveled stone curb blocks (0.13m low profile) with soft stone Col + 3mm mortar gaps
    for i in range(n_sides):
        a0 = (2.0 * math.pi * i) / n_sides + math.pi / 8.0 + gap_rad
        a1 = (2.0 * math.pi * (i + 1)) / n_sides + math.pi / 8.0 - gap_rad
        dy = 0.003 * math.sin(i * 2.3)
        pts_2d = [
            (inner_r * math.cos(a0), inner_r * math.sin(a0)),
            (outer_r * math.cos(a0), outer_r * math.sin(a0)),
            (outer_r * math.cos(a1), outer_r * math.sin(a1)),
            (inner_r * math.cos(a1), inner_r * math.sin(a1)),
        ]
        tmp_st = bmesh.new()
        kit.add_bm_prism_extrude(tmp_st, pts_2d, 0.0, 0.13 + dy, bevel=0.018, mat_idx=0, smooth=False, vcol_rgb=(0.98, 0.96, 0.92))
        kit.mul_bm_vcol_by_part(tmp_st, 10 + i, min_mul=0.95, max_mul=1.04, warm_shift=0.018)
        kit.merge_tmp_bm(bm, tmp_st, mat_idx=0)

    # 3. Warm mossy humus soil mound inside 0.13m curb (y = 0.092..0.125m)
    tmp_soil = bmesh.new()
    soil_rings_r = [0.0, 0.42, 0.80, 1.08]
    soil_rings_z = [0.125, 0.118, 0.105, 0.092]
    c_v = tmp_soil.verts.new((0.0, 0.0, soil_rings_z[0]))
    soil_rings = []
    for rad, zz in zip(soil_rings_r[1:], soil_rings_z[1:]):
        ring = []
        for s in range(16):
            ang = (2.0 * math.pi * s) / 16.0
            und = 0.006 * math.sin(ang * 3.0 + rad * 4.0)
            ring.append(tmp_soil.verts.new((rad * math.cos(ang), rad * math.sin(ang), zz + und)))
        soil_rings.append(ring)
    for s in range(16):
        sn = (s + 1) % 16
        tmp_soil.faces.new([c_v, soil_rings[0][s], soil_rings[0][sn]]).smooth = True
    for k in range(len(soil_rings) - 1):
        r0, r1 = soil_rings[k], soil_rings[k + 1]
        for s in range(16):
            sn = (s + 1) % 16
            tmp_soil.faces.new([r0[s], r0[sn], r1[sn], r1[s]]).smooth = True
    col_s = kit.ensure_vcol_layer(tmp_soil, default=(0.84, 0.76, 0.62, 1.0))
    for f in tmp_soil.faces:
        for loop in f.loops:
            r_xy = math.hypot(loop.vert.co.x, loop.vert.co.y)
            t_rim = max(0.0, min(1.0, (r_xy - 0.15) / 0.90))
            t_rim = t_rim * t_rim * (3.0 - 2.0 * t_rim)
            loop[col_s] = (
                0.84 + (0.70 - 0.84) * t_rim,
                0.76 + (0.66 - 0.76) * t_rim,
                0.62 + (0.56 - 0.62) * t_rim,
                1.0,
            )
    kit.merge_tmp_bm(bm, tmp_soil, mat_idx=1)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.14)

    # 4. 16 spilling grass/fern tufts around & draping softly over the 0.13m curb (mat_foliage_emerald, y <= 0.34m, r <= 1.44m, UV2=(0.002, 0.002))
    tmp_grass = bmesh.new()
    uv0_g = tmp_grass.loops.layers.uv.new("UVMap")
    uv2_g = tmp_grass.loops.layers.uv.new("UV2")
    col_g = kit.ensure_vcol_layer(tmp_grass, default=(0.78, 0.94, 0.62, 1.0))
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0 + 0.18 * (_hash01(i, 111) - 0.5)
        r_base = 0.88 + 0.16 * _hash01(i, 113)
        z_base = 0.105 + 0.020 * _hash01(i, 117)
        w = 0.28 + 0.08 * _hash01(i, 121)
        len_out = 0.32 + 0.12 * _hash01(i, 127)
        h_arch = 0.12 + 0.04 * _hash01(i, 131)
        rad_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan_dir = Vector((-math.sin(ang), math.cos(ang), 0.0))
        base_c = rad_dir * r_base + Vector((0.0, 0.0, z_base))
        tip_c = rad_dir * (r_base + len_out) + Vector((0.0, 0.0, max(0.045, z_base + h_arch - 0.14)))
        mid_c = 0.5 * (base_c + tip_c) + Vector((0.0, 0.0, h_arch))
        # Two arched blades per tuft for lush 3D spilling fern silhouette
        for b_idx, (yaw_off, z_off) in enumerate(((0.0, 0.0), (0.35, 0.025))):
            t_ax = (tan_dir * math.cos(yaw_off) + rad_dir * math.sin(yaw_off)).normalized()
            row_pts = [
                (base_c - t_ax * (w * 0.38), base_c + t_ax * (w * 0.38)),
                (mid_c - t_ax * (w * 0.52) + Vector((0.0, 0.0, z_off)), mid_c + t_ax * (w * 0.52) + Vector((0.0, 0.0, z_off))),
                (tip_c - t_ax * (w * 0.30) + Vector((0.0, 0.0, z_off * 0.5)), tip_c + t_ax * (w * 0.30) + Vector((0.0, 0.0, z_off * 0.5))),
            ]
            clamped_rows = []
            for p_l, p_r in row_pts:
                pair = []
                for p in (p_l, p_r):
                    r_xy = math.hypot(p.x, p.y)
                    if r_xy > 1.44:
                        sc = 1.44 / r_xy
                        p = Vector((p.x * sc, p.y * sc, p.z))
                    p.z = max(0.035, min(0.32, p.z))
                    pair.append(p)
                clamped_rows.append(pair)
            v_rows = [[tmp_grass.verts.new(p) for p in pair] for pair in clamped_rows]
            for rq in range(2):
                fg = tmp_grass.faces.new([v_rows[rq][0], v_rows[rq][1], v_rows[rq + 1][1], v_rows[rq + 1][0]])
                fg.smooth = True
                v0_u = 0.5 * rq
                v1_u = 0.5 * (rq + 1)
                for idx_l, (loop, uv) in enumerate(zip(fg.loops, [(0.0, v0_u), (1.0, v0_u), (1.0, v1_u), (0.0, v1_u)])):
                    loop[uv0_g].uv = uv
                    loop[uv2_g].uv = (0.002, 0.002)
                    t_c = v0_u if idx_l < 2 else v1_u
                    loop[col_g] = (
                        0.66 + 0.24 * t_c,
                        0.82 + 0.16 * t_c,
                        0.52 + 0.18 * t_c,
                        1.0,
                    )

    # 5. 24 fallen petal cards + 8 blooming flower clusters strictly inside curb (r_xy <= 1.34m, y <= 0.34m, mat_foliage_blossom, UV2=(0.002, 0.002))
    tmp_pet = bmesh.new()
    uv0_p = tmp_pet.loops.layers.uv.new("UVMap")
    uv2_p = tmp_pet.loops.layers.uv.new("UV2")
    col_p = kit.ensure_vcol_layer(tmp_pet, default=(1.0, 0.90, 0.92, 1.0))
    petal_palette = [
        (1.00, 0.88, 0.92),
        (1.00, 0.95, 0.90),
        (0.96, 0.80, 0.88),
        (1.00, 0.92, 0.86),
    ]
    for i in range(24):
        on_curb = i >= 16
        ang = (2.0 * math.pi * (i - 16 if on_curb else i)) / (8.0 if on_curb else 16.0) + 0.35 * _hash01(i, 71)
        if on_curb:
            r_p = 1.08 + 0.14 * _hash01(i, 73)
            z_p = 0.136 + 0.004 * _hash01(i, 79)
        else:
            r_p = 0.40 + 0.56 * _hash01(i, 83)
            t_s = max(0.0, min(1.0, (r_p - 0.42) / 0.66))
            z_soil = 0.118 - 0.026 * t_s + 0.006 * math.sin(ang * 3.0 + r_p * 4.0)
            z_p = z_soil + 0.008 + 0.005 * _hash01(i, 85)
        cx = r_p * math.cos(ang)
        cy = r_p * math.sin(ang)
        sz = 0.14 + 0.10 * _hash01(i, 89)
        h = sz * 0.5
        yaw = _hash01(i, 97) * math.pi * 2.0
        ca, sa = math.cos(yaw), math.sin(yaw)
        corners = [(-h, -h), (h, -h), (h, h), (-h, h)]
        verts = []
        for px, py in corners:
            vx = cx + px * ca - py * sa
            vy = cy + px * sa + py * ca
            r_v = math.hypot(vx, vy)
            if r_v > 1.34:
                scale_r = 1.34 / r_v
                vx *= scale_r
                vy *= scale_r
            verts.append(tmp_pet.verts.new((vx, vy, z_p)))
        f = tmp_pet.faces.new(verts)
        f.smooth = True
        tint = petal_palette[i % len(petal_palette)]
        for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            loop[uv0_p].uv = uv
            loop[uv2_p].uv = (0.002, 0.002)  # prevents shader wind fallback
            loop[col_p] = (tint[0], tint[1], tint[2], 1.0)

    # 8 cupped flower clusters nestled along inner curb tufts (strictly r_xy <= 1.32m <= 1.34m, y <= 0.28m <= 0.34m)
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0 + 0.32
        r_f = 0.96 + 0.14 * _hash01(k, 211)
        fc_pos = Vector((r_f * math.cos(ang), r_f * math.sin(ang), 0.175))
        tint = petal_palette[k % len(petal_palette)]
        for c_off in (0.0, math.pi * 0.5):
            ca, sa = math.cos(ang + c_off), math.sin(ang + c_off)
            hw, hh = 0.11, 0.095
            pts_f = [
                fc_pos + Vector((-hw * ca, -hw * sa, -0.04)),
                fc_pos + Vector((hw * ca, hw * sa, -0.04)),
                fc_pos + Vector((hw * ca, hw * sa, hh)),
                fc_pos + Vector((-hw * ca, -hw * sa, hh)),
            ]
            clamped_f = []
            for p in pts_f:
                rv = math.hypot(p.x, p.y)
                if rv > 1.32:
                    sc = 1.32 / rv
                    p = Vector((p.x * sc, p.y * sc, p.z))
                p.z = max(0.11, min(0.30, p.z))
                clamped_f.append(p)
            ff = tmp_pet.faces.new([tmp_pet.verts.new(p) for p in clamped_f])
            ff.smooth = True
            for loop, uv in zip(ff.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
                loop[uv0_p].uv = uv
                loop[uv2_p].uv = (0.002, 0.002)
                loop[col_p] = (tint[0], tint[1], tint[2], 1.0)

    # Copy UV2 + UVMap + Col into main bm for petals/flowers (mat_idx=2) and spilling grass tufts (mat_idx=3)
    col_main = kit.ensure_vcol_layer(bm)
    for src_bm, s_uv0, s_uv2, s_col, m_idx in (
        (tmp_pet, uv0_p, uv2_p, col_p, 2),
        (tmp_grass, uv0_g, uv2_g, col_g, 3),
    ):
        vmap = {v: bm.verts.new(v.co) for v in src_bm.verts}
        for f in src_bm.faces:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = m_idx
            nf.smooth = True
            for sl, dl in zip(f.loops, nf.loops):
                dl[uv0_main].uv = sl[s_uv0].uv
                dl[uv2].uv = sl[s_uv2].uv
                dl[col_main] = sl[s_col]
        src_bm.free()

    obj = kit.finalize_mesh_object(
        "TreePlanterBedClean",
        bm,
        ["mat_stone_plinth", "mat_bark", "mat_foliage_blossom", "mat_foliage_emerald"],
        smooth_sharp_angle_deg=35.0,
        box_uv_scale=1.5,
        preserve_uv_mats={2, 3},
        ground_ao_height=0.12,
        ground_ao_z=0.0,
        ground_ao_min=0.68,
    )
    kit.export_glb([obj], "tree_planter_bed_clean.glb", expected_min_y=-0.04, min_y_tol=0.01)


def main() -> None:
    build_curb_border()
    build_terrace_stairs()
    build_street_lantern()
    build_plaza_bench()
    build_market_stall(blue_variant=False)
    build_market_stall(blue_variant=True)
    build_maro_bell_banner()
    build_hydrangea_planter()
    build_tree_planter_bed()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
