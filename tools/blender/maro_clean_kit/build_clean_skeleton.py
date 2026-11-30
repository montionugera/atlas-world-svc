"""Stage 2 Layer 2A: Build Deterministic Clean Architectural Skeleton GLBs (Blender 4.5 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - maro_quay_seawall_8m.glb
  - maro_retaining_wall_straight_8m.glb
  - maro_retaining_wall_arched_8m.glb
  - maro_retaining_wall_high_8m.glb
  - maro_retaining_pier_corner.glb
  - maro_retaining_pier_tall.glb
  - maro_grand_stair_275cm.glb  (16 steps x 0.1719m riser <= 0.18m, 6.0m clear, 0.50m skirt)
  - maro_side_stair_275cm.glb   (16 steps x 0.1719m riser <= 0.18m, 3.8m clear, 0.50m skirt)
  - maro_grand_stair_465cm.glb  (27 steps x 0.1722m riser <= 0.18m, 6.0m clear, 0.50m skirt)
  - maro_bridge_three_arch.glb  (36.04m span + approaches, 3 arches, 1.08m x 0.50m solid parapets)
  - maro_paving_pad_24x16.glb
  - maro_paving_pad_24x13.glb
  - maro_paving_pad_12x12.glb
  - maro_paving_pad_12x5.glb
  - maro_paving_pad_12x4.glb
  - maro_paving_pad_8x8.glb
  - maro_paving_pad_6x12.glb
  - maro_paving_circle_r10.glb
  - maro_paving_landing_8x4.glb
  - maro_curb_curved_r6.glb
  - maro_curb_corner_90.glb
  - maro_cliff_outcrop_a.glb
  - maro_cliff_outcrop_b.glb

All exported as plain glTF 2.0, <= 3.00 MiB, min_y = 0.000m, VCOL baked AO, outward normals.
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


def _box_g(
    bm: bmesh.types.BMesh,
    gx0: float,
    gx1: float,
    gy0: float,
    gy1: float,
    gz0: float,
    gz1: float,
    bevel: float = 0.018,
    mat_idx: int = 0,
    rot_euler_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    vcol_rgb: tuple[float, float, float] | None = None,
    part_idx: int | None = None,
    min_mul: float = 0.90,
    max_mul: float = 1.05,
    warm_shift: float = 0.030,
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


def _add_blind_arch_blocks(
    bm: bmesh.types.BMesh,
    center_x: float,
    spring_y: float,
    front_z: float,
    radius: float,
    depth: float,
    mat_voussoir: int,
    mat_keystone: int,
    part_base: int,
    n_seg: int = 11,
) -> None:
    """Add radial voussoir blocks & raised keystone framing a blind arch on the +Z face."""
    thick = 0.16
    for i in range(n_seg):
        a0 = math.pi * i / n_seg
        a1 = math.pi * (i + 1) / n_seg
        am = 0.5 * (a0 + a1)
        is_key = i == n_seg // 2
        r_in = radius - (0.025 if is_key else 0.0)
        r_out = radius + thick + (0.055 if is_key else 0.0)
        r_mid = 0.5 * (r_in + r_out)
        arc_len = (a1 - a0) * r_mid * 0.95
        rad_h = r_out - r_in
        vx = center_x + r_mid * math.cos(am)
        vy = spring_y + r_mid * math.sin(am)
        vz = front_z + (0.020 if is_key else 0.0)
        tmp = bmesh.new()
        kit.add_bm_box_beveled(
            tmp,
            kit.g2b(vx, vy, vz),
            (arc_len, depth + (0.04 if is_key else 0.0), rad_h),
            bevel=0.012,
            mat_idx=0,
            rot_euler_b=(0.0, am - math.pi * 0.5, 0.0),
        )
        kit.mul_bm_vcol_by_part(tmp, part_base + i, min_mul=0.88, max_mul=1.06, warm_shift=0.04)
        kit.merge_tmp_bm(bm, tmp, mat_idx=mat_keystone if is_key else mat_voussoir)


def build_quay_seawall_8m() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_stone_plinth, 1=mat_ashlar, 2=mat_stone_coping
    _box_g(bm, -4.00, 4.00, 0.00, 1.85, -0.82, 0.82, bevel=0.022, mat_idx=0, vcol_rgb=(0.70, 0.74, 0.76))
    _box_g(bm, -4.00, 4.00, 1.80, 4.02, -0.75, 0.56, bevel=0.018, mat_idx=1, part_idx=1)
    p_id = 10
    courses = [(1.80, 2.24), (2.24, 2.68), (2.68, 3.12), (3.12, 3.56), (3.56, 4.00)]
    for c_idx, (y0, y1) in enumerate(courses):
        n_blocks = 10
        bw = 8.0 / n_blocks
        for b in range(n_blocks):
            bx0 = -4.0 + b * bw + (0.006 if b > 0 else 0.0)
            bx1 = -4.0 + (b + 1) * bw - (0.006 if b < n_blocks - 1 else 0.0)
            dz = 0.014 * math.sin(c_idx * 1.9 + b * 2.3)
            _box_g(
                bm, bx0, bx1, y0 + 0.005, y1 - 0.005, 0.46, 0.72 + dz,
                bevel=0.016, mat_idx=1, part_idx=p_id, min_mul=0.88, max_mul=1.05, warm_shift=0.035,
            )
            p_id += 1
    for px in (-3.72, 3.72):
        _box_g(bm, px - 0.28, px + 0.28, 0.00, 1.90, -0.86, 0.88, bevel=0.020, mat_idx=0, part_idx=p_id); p_id += 1
        _box_g(bm, px - 0.24, px + 0.24, 1.88, 4.02, -0.80, 0.82, bevel=0.018, mat_idx=1, part_idx=p_id); p_id += 1
    for b in range(8):
        cx0 = -4.0 + b * 1.0 + (0.005 if b > 0 else 0.0)
        cx1 = -4.0 + (b + 1) * 1.0 - (0.005 if b < 7 else 0.0)
        _box_g(bm, cx0, cx1, 4.00, 4.14, -0.82, 0.82, bevel=0.020, mat_idx=2, part_idx=p_id); p_id += 1

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.34, z_bands=[(0.0, 1.85, 0.70, "down"), (3.85, 4.00, 0.80, "down")])
    obj = kit.finalize_mesh_object(
        "MaroQuaySeawall8m", bm, ["mat_stone_plinth", "mat_ashlar", "mat_stone_coping"],
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0, ground_ao_height=0.55, ground_ao_z=0.0, ground_ao_min=0.52,
    )
    kit.export_glb([obj], "maro_quay_seawall_8m.glb", expected_min_y=0.0, min_y_tol=0.01)


def _build_retaining_wall_common(filename: str, obj_name: str, height: float, arched: bool) -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_stone_plinth, 1=mat_ashlar, 2=mat_stone_coping
    plinth_h = 0.60 if height < 4.0 else 0.70
    coping_h = 0.14
    wall_top = height - coping_h

    _box_g(bm, -4.00, 4.00, 0.00, plinth_h, -0.76, 0.78, bevel=0.020, mat_idx=0, vcol_rgb=(0.78, 0.76, 0.72))
    core_front_z = 0.36 if arched else 0.56
    _box_g(bm, -4.00, 4.00, plinth_h - 0.02, wall_top, -0.70, core_front_z, bevel=0.016, mat_idx=1, part_idx=2)
    _box_g(bm, -4.00, 4.00, 0.00, height - 0.18, -2.10, -0.70, bevel=0.014, mat_idx=0, vcol_rgb=(0.80, 0.78, 0.74))
    _box_g(bm, -4.00, 4.00, height - 0.24, height - 0.16, -2.10, -0.75, bevel=0.014, mat_idx=2, vcol_rgb=(0.90, 0.88, 0.84))

    p_id = 10
    if arched:
        arch_r = 1.12
        spring_y = wall_top - 1.38
        for px, hw in ((-3.56, 0.44), (0.0, 0.40), (3.56, 0.44)):
            _box_g(bm, px - hw, px + hw, plinth_h - 0.02, wall_top, 0.32, 0.70, bevel=0.018, mat_idx=1, part_idx=p_id); p_id += 1
            _box_g(bm, px - hw - 0.05, px + hw + 0.05, 0.00, plinth_h + 0.06, -0.78, 0.80, bevel=0.018, mat_idx=0, part_idx=p_id); p_id += 1
        _box_g(bm, -4.00, 4.00, spring_y + arch_r + 0.10, wall_top, 0.34, 0.68, bevel=0.016, mat_idx=1, part_idx=p_id); p_id += 1
        for idx_a, ax in enumerate((-1.78, 1.78)):
            _add_blind_arch_blocks(bm, ax, spring_y, 0.54, arch_r, 0.14, 1, 2, part_base=50 + idx_a * 20, n_seg=11)
            _box_g(bm, ax - 1.06, ax + 1.06, plinth_h, spring_y + 0.22, 0.34, 0.42, bevel=0.012, mat_idx=1, vcol_rgb=(0.81, 0.79, 0.77))
    else:
        n_courses = 6 if height < 4.0 else 9
        ch = (wall_top - plinth_h) / n_courses
        n_blocks = 10
        bw = 8.0 / n_blocks
        for c_idx in range(n_courses):
            y0 = plinth_h + c_idx * ch
            y1 = y0 + ch
            for b in range(n_blocks):
                bx0 = -4.0 + b * bw + (0.006 if b > 0 else 0.0)
                bx1 = -4.0 + (b + 1) * bw - (0.006 if b < n_blocks - 1 else 0.0)
                dz = 0.012 * math.sin(c_idx * 2.1 + b * 1.7)
                _box_g(
                    bm, bx0, bx1, y0 + 0.005, y1 - 0.005, 0.50, 0.69 + dz,
                    bevel=0.015, mat_idx=1, part_idx=p_id, min_mul=0.88, max_mul=1.05, warm_shift=0.035,
                )
                p_id += 1
        for px in (-3.68, 3.68):
            _box_g(bm, px - 0.26, px + 0.26, plinth_h - 0.02, wall_top, -0.74, 0.74, bevel=0.018, mat_idx=1, part_idx=p_id); p_id += 1
        if height > 4.0:
            _box_g(bm, -0.28, 0.28, plinth_h - 0.02, wall_top, 0.50, 0.74, bevel=0.018, mat_idx=1, part_idx=p_id); p_id += 1
            _box_g(bm, -0.33, 0.33, 0.00, plinth_h + 0.06, -0.78, 0.80, bevel=0.018, mat_idx=0, part_idx=p_id); p_id += 1

    for b in range(8):
        cx0 = -4.0 + b * 1.0 + (0.005 if b > 0 else 0.0)
        cx1 = -4.0 + (b + 1) * 1.0 - (0.005 if b < 7 else 0.0)
        _box_g(bm, cx0, cx1, wall_top, height, -0.79, 0.80, bevel=0.020, mat_idx=2, part_idx=p_id); p_id += 1

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.34, z_bands=[(wall_top - 0.25, wall_top, 0.82, "down")])
    obj = kit.finalize_mesh_object(
        obj_name, bm, ["mat_stone_plinth", "mat_ashlar", "mat_stone_coping"],
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0, ground_ao_height=0.55, ground_ao_z=0.0, ground_ao_min=0.52,
    )
    kit.export_glb([obj], filename, expected_min_y=0.0, min_y_tol=0.01)


def _build_retaining_pier(filename: str, obj_name: str, width: float, height: float) -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    hw = width * 0.5
    plinth_h = 0.65
    _box_g(bm, -hw - 0.08, hw + 0.08, 0.00, plinth_h, -hw - 0.08, hw + 0.08, bevel=0.022, mat_idx=0, part_idx=1)
    _box_g(bm, -hw, hw, plinth_h - 0.02, height - 0.24, -hw, hw, bevel=0.020, mat_idx=1, part_idx=2)
    _box_g(bm, -hw - 0.06, hw + 0.06, height - 0.24, height - 0.09, -hw - 0.06, hw + 0.06, bevel=0.018, mat_idx=2, part_idx=3)
    _box_g(bm, -hw + 0.14, hw - 0.14, height - 0.09, height, -hw + 0.14, hw - 0.14, bevel=0.018, mat_idx=2, part_idx=4)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.34)
    obj = kit.finalize_mesh_object(
        obj_name, bm, ["mat_stone_plinth", "mat_ashlar", "mat_stone_coping"],
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0, ground_ao_height=0.55, ground_ao_z=0.0, ground_ao_min=0.52,
    )
    kit.export_glb([obj], filename, expected_min_y=0.0, min_y_tol=0.01)


def _build_grand_stair(
    filename: str,
    obj_name: str,
    steps_lower: int,
    steps_upper: int,
    rise_total: float,
    clear_width: float,
    mid_landing_d: float,
    cheek_w: float = 0.55,
) -> None:
    """Build flush open-ended grand staircase with riser <= 0.18m, 0.50m base skirt, cheek walls & brass finials.

    Local coordinates:
      y = 0.00..0.50m : buried base apron skirt
      y = 0.50m       : step 0 base flush at +Z_front (bot_apron tucked -0.025m under pad)
      y = 0.50 + rise_total : top landing flush at -Z_back (top_apron tucked -0.025m under pad)
    """
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_ashlar, 1=mat_plaza_flagstone, 2=mat_stone_coping, 3=mat_brass

    total_steps = steps_lower + steps_upper
    riser = rise_total / total_steps
    assert riser <= 0.18 + 1e-6, f"Riser {riser:.4f}m exceeds 0.18m cap!"
    tread = 0.36
    bot_apron = 0.60
    top_apron = 0.76
    total_run = bot_apron + steps_lower * tread + mid_landing_d + steps_upper * tread + top_apron
    z_bot_edge = 0.5 * total_run
    z_top_edge = -0.5 * total_run
    hw = 0.5 * clear_width

    skirt_h = 0.50
    top_y = skirt_h + rise_total

    # Structural foundation core + tucked bottom apron (-0.025m below pad deck -> zero coplanar overlap)
    z_step0_front = z_bot_edge - bot_apron
    _box_g(bm, -hw - cheek_w, hw + cheek_w, 0.00, skirt_h - 0.08, z_top_edge, z_bot_edge, bevel=0.014, mat_idx=0, vcol_rgb=(0.76, 0.74, 0.72))
    _box_g(bm, -hw, hw, skirt_h - 0.10, skirt_h - 0.025, z_step0_front, z_bot_edge, bevel=0.010, mat_idx=1, part_idx=1)

    p_id = 10
    for s in range(steps_lower):
        y_step_top = skirt_h + (s + 1) * riser
        zf = z_step0_front - s * tread
        zb = zf - tread
        _box_g(bm, -hw, hw, 0.00, y_step_top - 0.055, zb - 0.04, zf - 0.015, bevel=0.008, mat_idx=0, vcol_rgb=(0.78, 0.77, 0.75))
        _box_g(bm, -hw, hw, y_step_top - 0.060, y_step_top, zb - 0.01, zf - 0.032, bevel=0.010, mat_idx=1, part_idx=p_id); p_id += 1
        _box_g(bm, -hw, hw, y_step_top - 0.064, y_step_top, zf - 0.036, zf + 0.035, bevel=0.012, mat_idx=2, vcol_rgb=(0.98, 0.95, 0.91))

    y_mid = skirt_h + steps_lower * riser
    z_mid_front = z_step0_front - steps_lower * tread
    z_mid_back = z_mid_front - mid_landing_d
    _box_g(bm, -hw, hw, 0.00, y_mid - 0.07, z_mid_back - 0.04, z_mid_front, bevel=0.014, mat_idx=0, part_idx=p_id); p_id += 1
    _box_g(bm, -hw, hw, y_mid - 0.075, y_mid, z_mid_back, z_mid_front, bevel=0.012, mat_idx=1, part_idx=p_id); p_id += 1

    for s in range(steps_upper):
        y_step_top = y_mid + (s + 1) * riser
        zf = z_mid_back - s * tread
        zb = zf - tread
        _box_g(bm, -hw, hw, 0.00, y_step_top - 0.055, zb - 0.04, zf - 0.015, bevel=0.008, mat_idx=0, vcol_rgb=(0.78, 0.77, 0.75))
        _box_g(bm, -hw, hw, y_step_top - 0.060, y_step_top, zb - 0.01, zf - 0.032, bevel=0.010, mat_idx=1, part_idx=p_id); p_id += 1
        _box_g(bm, -hw, hw, y_step_top - 0.064, y_step_top, zf - 0.036, zf + 0.035, bevel=0.012, mat_idx=2, vcol_rgb=(0.98, 0.95, 0.91))

    # Tucked top apron (-0.025m below pad deck -> zero coplanar overlap)
    z_top_apron_front = z_mid_back - steps_upper * tread
    _box_g(bm, -hw, hw, 0.00, top_y - 0.08, z_top_edge, z_top_apron_front, bevel=0.014, mat_idx=0, part_idx=p_id); p_id += 1
    _box_g(bm, -hw, hw, top_y - 0.085, top_y - 0.025, z_top_edge, z_top_apron_front, bevel=0.012, mat_idx=1, part_idx=p_id); p_id += 1

    for sx in (-1.0, 1.0):
        x0 = sx * hw if sx > 0 else sx * (hw + cheek_w)
        x1 = sx * (hw + cheek_w) if sx > 0 else sx * hw
        for s in range(steps_lower):
            yc = skirt_h + (s + 1) * riser + 0.48
            zf = z_step0_front - s * tread + 0.04
            zb = zf - tread - 0.06
            _box_g(bm, x0, x1, 0.00, yc, zb, zf, bevel=0.014, mat_idx=0, part_idx=p_id); p_id += 1
            _box_g(bm, x0 - 0.025, x1 + 0.025, yc - 0.07, yc + 0.04, zb - 0.02, zf + 0.02, bevel=0.014, mat_idx=2, part_idx=p_id); p_id += 1
        _box_g(bm, x0, x1, 0.00, y_mid + 0.60, z_mid_back - 0.1, z_mid_front + 0.1, bevel=0.016, mat_idx=0, part_idx=p_id); p_id += 1
        _box_g(bm, x0 - 0.03, x1 + 0.03, y_mid + 0.56, y_mid + 0.70, z_mid_back - 0.12, z_mid_front + 0.12, bevel=0.016, mat_idx=2, part_idx=p_id); p_id += 1
        for s in range(steps_upper):
            yc = y_mid + (s + 1) * riser + 0.48
            zf = z_mid_back - s * tread + 0.04
            zb = zf - tread - 0.06
            _box_g(bm, x0, x1, 0.00, yc, zb, zf, bevel=0.014, mat_idx=0, part_idx=p_id); p_id += 1
            _box_g(bm, x0 - 0.025, x1 + 0.025, yc - 0.07, yc + 0.04, zb - 0.02, zf + 0.02, bevel=0.014, mat_idx=2, part_idx=p_id); p_id += 1
        pier_cx = sx * (hw + cheek_w * 0.5)
        for pz, py_base in ((z_step0_front + 0.24, skirt_h), (0.5 * (z_mid_front + z_mid_back), y_mid), (z_top_edge + 0.34, top_y)):
            _box_g(bm, pier_cx - 0.30, pier_cx + 0.30, 0.00, py_base + 0.86, pz - 0.30, pz + 0.30, bevel=0.018, mat_idx=0, part_idx=p_id); p_id += 1
            _box_g(bm, pier_cx - 0.34, pier_cx + 0.34, py_base + 0.84, py_base + 0.98, pz - 0.34, pz + 0.34, bevel=0.018, mat_idx=2, part_idx=p_id); p_id += 1
            fin_prof = [
                (0.10, py_base + 0.98), (0.105, py_base + 1.01), (0.055, py_base + 1.06),
                (0.10, py_base + 1.13), (0.08, py_base + 1.20), (0.028, py_base + 1.26), (0.008, py_base + 1.30),
            ]
            kit.add_bm_lathe(bm, fin_prof, segments=10, center_b=(pier_cx, -pz, 0.0), mat_idx=3, smooth=True)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.34)
    obj = kit.finalize_mesh_object(
        obj_name, bm, ["mat_ashlar", "mat_plaza_flagstone", "mat_stone_coping", "mat_brass"],
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0, ground_ao_height=0.55, ground_ao_z=0.0, ground_ao_min=0.52,
    )
    kit.export_glb([obj], filename, expected_min_y=0.0, min_y_tol=0.01)


def _bridge_deck_y(z: float) -> float:
    az = abs(z)
    if az >= 13.5:
        return 5.05
    return 5.05 + 1.80 * 0.5 * (1.0 + math.cos(math.pi * az / 13.5))


def _bridge_arch_intrados_y(z: float) -> float | None:
    if abs(z) < 4.48:
        return 1.75 + math.sqrt(max(0.0, 4.5 * 4.5 - z * z))
    for cz in (-10.2, 10.2):
        dz = z - cz
        if abs(dz) < 3.08:
            return 1.60 + math.sqrt(max(0.0, 3.1 * 3.1 - dz * dz))
    return None


def build_bridge_three_arch() -> None:
    """Build 3-arch dressed-limestone river bridge matching ref_05 & ref_10."""
    kit.reset_scene()
    bm = bmesh.new()
    col_layer = kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_ashlar, 1=mat_stone_plinth, 2=mat_stone_coping, 3=mat_plaza_flagstone

    z_samples = [-18.02 + 36.04 * k / 180.0 for k in range(181)]
    half_w_body = 3.10
    half_w_road = 2.60
    parapet_h = 1.08

    prev_ring = None
    for z_idx, z in enumerate(z_samples):
        y_top = _bridge_deck_y(z)
        y_arch = _bridge_arch_intrados_y(z)
        y_bot = y_arch if y_arch is not None else 0.0
        if y_bot > y_top - 0.35:
            y_bot = y_top - 0.35

        v_bl = bm.verts.new(kit.g2b(-half_w_body, y_bot, z))
        v_br = bm.verts.new(kit.g2b(half_w_body, y_bot, z))
        v_tr = bm.verts.new(kit.g2b(half_w_body, y_top, z))
        v_tl = bm.verts.new(kit.g2b(-half_w_body, y_top, z))
        ring = (v_bl, v_br, v_tr, v_tl)

        if prev_ring is not None:
            p_bl, p_br, p_tr, p_tl = prev_ring
            f_bot = bm.faces.new([p_bl, v_bl, v_br, p_br])
            f_bot.material_index = 1 if (y_arch is None and y_bot < 0.5) else 0
            f_e = bm.faces.new([p_br, v_br, v_tr, p_tr])
            f_e.material_index = 0
            f_w = bm.faces.new([v_bl, p_bl, p_tl, v_tl])
            f_w.material_index = 0
            f_top = bm.faces.new([p_tl, p_tr, v_tr, v_tl])
            f_top.material_index = 3
            sp_var = 0.965 + 0.035 * math.sin(z_idx * 0.65)
            sp_col = (min(1.0, sp_var + 0.015), sp_var, max(0.94, sp_var - 0.015), 1.0)
            for f_sp in (f_e, f_w):
                for loop in f_sp.loops:
                    loop[col_layer] = sp_col
            if y_arch is not None:
                for loop in f_bot.loops:
                    loop[col_layer] = (1.00, 0.99, 0.97, 1.0)
        else:
            f_cap = bm.faces.new([v_bl, v_br, v_tr, v_tl])
            f_cap.material_index = 0
        prev_ring = ring
    p_bl, p_br, p_tr, p_tl = prev_ring
    f_end = bm.faces.new([p_tl, p_tr, p_br, p_bl])
    f_end.material_index = 0

    p_id = 10
    for pz in (-5.80, 5.80):
        _box_g(bm, -3.55, 3.55, 0.00, 3.10, pz - 1.32, pz + 1.32, bevel=0.025, mat_idx=1, part_idx=p_id); p_id += 1
        for sx in (-1.0, 1.0):
            nose_pts = [(sx * 3.50, -1.15), (sx * 4.35, 0.0), (sx * 3.50, 1.15)]
            tmp_n = bmesh.new()
            kit.add_bm_prism_extrude(tmp_n, nose_pts, 0.00, 3.15, bevel=0.022, mat_idx=0)
            bmesh.ops.translate(tmp_n, vec=Vector((0.0, -pz, 0.0)), verts=tmp_n.verts)
            kit.mul_bm_vcol_by_part(tmp_n, p_id, min_mul=0.88, max_mul=1.04)
            kit.merge_tmp_bm(bm, tmp_n, mat_idx=1); p_id += 1
            _box_g(bm, min(sx * 3.50, sx * 4.05), max(sx * 3.50, sx * 4.05), 3.12, 3.45, pz - 0.85, pz + 0.85, bevel=0.035, mat_idx=2, part_idx=p_id); p_id += 1
            deck_y = _bridge_deck_y(pz)
            _box_g(bm, min(sx * 2.58, sx * 3.45), max(sx * 2.58, sx * 3.45), 3.40, deck_y + 1.32, pz - 0.46, pz + 0.46, bevel=0.020, mat_idx=0, part_idx=p_id); p_id += 1
            _box_g(bm, min(sx * 2.52, sx * 3.52), max(sx * 2.52, sx * 3.52), deck_y + 1.30, deck_y + 1.44, pz - 0.52, pz + 0.52, bevel=0.020, mat_idx=2, part_idx=p_id); p_id += 1

    for idx_a, (cz, radius, y_sp, n_seg) in enumerate([
        (0.0, 4.5, 1.75, 15),
        (-10.2, 3.1, 1.60, 11),
        (10.2, 3.1, 1.60, 11),
    ]):
        for sx in (-1.0, 1.0):
            thick = 0.18
            for i in range(n_seg):
                a0 = math.pi * i / n_seg
                a1 = math.pi * (i + 1) / n_seg
                am = 0.5 * (a0 + a1)
                is_key = i == n_seg // 2
                r_in = radius - 0.02
                r_out = radius + thick + (0.06 if is_key else 0.0)
                r_mid = 0.5 * (r_in + r_out)
                arc_len = (a1 - a0) * r_mid * 0.95
                rad_h = r_out - r_in
                vz = cz - r_mid * math.cos(am)
                vy = y_sp + r_mid * math.sin(am)
                vx = sx * (half_w_body + (0.03 if is_key else 0.01))
                tmp_v = bmesh.new()
                kit.add_bm_box_beveled(
                    tmp_v,
                    kit.g2b(vx, vy, vz),
                    (0.15 + (0.04 if is_key else 0.0), arc_len, rad_h),
                    bevel=0.012,
                    mat_idx=0,
                    rot_euler_b=(am - math.pi * 0.5, 0.0, 0.0),
                )
                kit.mul_bm_vcol_by_part(tmp_v, 100 + idx_a * 30 + i, min_mul=0.88, max_mul=1.06, warm_shift=0.04)
                kit.merge_tmp_bm(bm, tmp_v, mat_idx=2 if is_key else 0)

    parapet_segs = 36
    for sx in (-1.0, 1.0):
        px0 = sx * half_w_road if sx > 0 else sx * half_w_body
        px1 = sx * half_w_body if sx > 0 else sx * half_w_road
        for k in range(parapet_segs):
            za = -16.52 + 33.04 * k / parapet_segs
            zb = -16.52 + 33.04 * (k + 1) / parapet_segs
            zm = 0.5 * (za + zb)
            ya = _bridge_deck_y(za)
            yb = _bridge_deck_y(zb)
            ym = 0.5 * (ya + yb)
            pitch = math.atan2(yb - ya, zb - za)
            seg_len = math.hypot(zb - za, yb - ya) + 0.02
            _box_g(
                bm, px0, px1, ym - 0.05, ym + 0.94, zm - 0.5 * seg_len, zm + 0.5 * seg_len,
                bevel=0.014, mat_idx=0, rot_euler_b=(-pitch, 0.0, 0.0), part_idx=p_id,
            ); p_id += 1
            _box_g(
                bm, px0 - 0.03, px1 + 0.03, ym + 0.94, ym + parapet_h, zm - 0.5 * seg_len, zm + 0.5 * seg_len,
                bevel=0.016, mat_idx=2, rot_euler_b=(-pitch, 0.0, 0.0), part_idx=p_id,
            ); p_id += 1

    for az in (-16.35, 16.35):
        dy = _bridge_deck_y(az)
        for sx in (-1.0, 1.0):
            bx = sx * 2.86
            _box_g(bm, bx - 0.38, bx + 0.38, dy - 0.05, dy + 1.16, az - 0.38, az + 0.38, bevel=0.020, mat_idx=0, part_idx=p_id); p_id += 1
            _box_g(bm, bx - 0.42, bx + 0.42, dy + 1.14, dy + 1.30, az - 0.42, az + 0.42, bevel=0.018, mat_idx=2, part_idx=p_id); p_id += 1

    # Monumental pier lamp pylons, carved dentil cornice & iconic ref_05 triple-lantern standards + draped bell banners on ALL 4 piers!
    # Materials 4=mat_wrought_iron, 5=mat_brass, 6=mat_lantern_glass, 7=mat_maro_banner
    for sx in (-1.0, 1.0):
        # Continuous carved limestone dentil cornice band tracing the bridge arch deck profile
        for k in range(36):
            za = -17.2 + 34.4 * k / 36.0
            zb = -17.2 + 34.4 * (k + 1) / 36.0
            zm = 0.5 * (za + zb)
            ya, yb = _bridge_deck_y(za), _bridge_deck_y(zb)
            ym = 0.5 * (ya + yb)
            pitch = math.atan2(yb - ya, zb - za)
            seg_len = math.hypot(zb - za, yb - ya) + 0.02
            cx_c = sx * (half_w_body + 0.14)
            _box_g(bm, cx_c - 0.16, cx_c + 0.16, ym - 0.24, ym + 0.04, zm - 0.5 * seg_len, zm + 0.5 * seg_len,
                   bevel=0.015, mat_idx=2, rot_euler_b=(-pitch, 0.0, 0.0), vcol_rgb=(0.98, 0.96, 0.92))

    for pz, is_main in ((-15.60, False), (-5.80, True), (5.80, True), (15.60, False)):
        dy = _bridge_deck_y(pz)
        for sx in (-1.0, 1.0):
            lx = sx * 3.06
            base_y = dy + (1.44 if is_main else 1.24)
            pylon_h = 2.05 if is_main else 1.35
            # Tall monumental carved limestone pylon tower + gilded collar + stepped cornice cap
            _box_g(bm, lx - 0.44, lx + 0.44, base_y - 0.12, base_y + pylon_h, pz - 0.44, pz + 0.44, bevel=0.022, mat_idx=0, part_idx=p_id); p_id += 1
            _box_g(bm, lx - 0.52, lx + 0.52, base_y + pylon_h - 0.04, base_y + pylon_h + 0.22, pz - 0.52, pz + 0.52, bevel=0.018, mat_idx=2, part_idx=p_id); p_id += 1
            _box_g(bm, lx - 0.48, lx + 0.48, base_y + pylon_h - 0.24, base_y + pylon_h - 0.14, pz - 0.48, pz + 0.48, bevel=0.008, mat_idx=5)
            # Grand wrought-iron triple-lantern candelabrum (visible clearly from T01 & T02 like ref_05!)
            post_bot = base_y + pylon_h + 0.22
            post_top = post_bot + (2.75 if is_main else 1.85)
            kit.add_bm_lathe(bm, [(0.19, post_bot), (0.10, post_bot + 0.35), (0.072, post_top)], segments=8, center_b=kit.g2b(lx, 0.0, pz), mat_idx=4, smooth=True)
            arm_span = 0.96 if is_main else 0.68
            _box_g(bm, lx - 0.06, lx + 0.06, post_top - 0.66, post_top - 0.56, pz - arm_span, pz + arm_span, bevel=0.006, mat_idx=4)
            lamp_specs = ((0.0, post_top), (-arm_span * 0.92, post_top - 0.42), (arm_span * 0.92, post_top - 0.42)) if is_main else ((0.0, post_top),)
            for l_off_z, l_top_y in lamp_specs:
                lz = pz + l_off_z
                kit.add_bm_lathe(bm, [(0.16, l_top_y - 0.06), (0.24, l_top_y + 0.06), (0.22, l_top_y + 0.54), (0.26, l_top_y + 0.62)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=6, smooth=False)
                kit.add_bm_lathe(bm, [(0.30, l_top_y + 0.60), (0.16, l_top_y + 0.80), (0.02, l_top_y + 1.02)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=5, smooth=False)
            if is_main:
                # Iconic ref_05 wide royal-blue & gold Maro Bell pier banners draped proudly down outer pier faces!
                bx_out = sx * 3.62
                _box_g(bm, bx_out - 0.08, bx_out + 0.08, base_y + 1.48, base_y + 1.60, pz - 0.86, pz + 0.86, bevel=0.008, mat_idx=5)
                tmp_b = bmesh.new()
                uv_b = tmp_b.loops.layers.uv.new("UVMap")
                col_b = kit.ensure_vcol_layer(tmp_b, name="Col", default=(0.98, 0.96, 0.92, 1.0))
                b_rows = []
                for iy in range(6):
                    vf = iy / 5.0
                    by_p = base_y + 1.50 - vf * 4.15
                    bx_w = bx_out + sx * (0.05 + 0.08 * math.sin(vf * math.pi * 1.4))
                    v0 = tmp_b.verts.new(kit.g2b(bx_w, by_p, pz - 0.74))
                    v1 = tmp_b.verts.new(kit.g2b(bx_w, by_p, pz + 0.74))
                    b_rows.append((v0, v1, 1.0 - vf))
                for iy in range(5):
                    a0, b0, vv0 = b_rows[iy]
                    a1, b1, vv1 = b_rows[iy + 1]
                    fb = tmp_b.faces.new([a0, b0, b1, a1] if sx > 0 else [b0, a0, a1, b1])
                    fb.smooth = True
                    for lp, uv in zip(fb.loops, [(0.0, vv0), (1.0, vv0), (1.0, vv1), (0.0, vv1)]):
                        lp[uv_b].uv = uv
                        lp[col_b] = (0.98, 0.96, 0.92, 1.0)
                kit.merge_tmp_bm(bm, tmp_b, mat_idx=7, preserve_uv=True)

    for k in range(36):
        za = -17.98 + 35.96 * k / 36.0
        zb = -17.98 + 35.96 * (k + 1) / 36.0
        zm = 0.5 * (za + zb)
        ya = _bridge_deck_y(za)
        yb = _bridge_deck_y(zb)
        ym = 0.5 * (ya + yb)
        pitch = math.atan2(yb - ya, zb - za)
        seg_len = math.hypot(zb - za, yb - ya) + 0.03
        _box_g(
            bm, -2.54, 2.54, ym - 0.08, ym + 0.01, zm - 0.5 * seg_len, zm + 0.5 * seg_len,
            bevel=0.008, mat_idx=3, rot_euler_b=(-pitch, 0.0, 0.0), part_idx=300 + k, min_mul=0.94, max_mul=1.04, warm_shift=0.02,
        )
        for sx in (-1.0, 1.0):
            cx = sx * 2.46
            _box_g(
                bm, cx - 0.14, cx + 0.14, ym - 0.02, ym + 0.06, zm - 0.5 * seg_len, zm + 0.5 * seg_len,
                bevel=0.012, mat_idx=2, rot_euler_b=(-pitch, 0.0, 0.0), vcol_rgb=(0.95, 0.93, 0.89),
            )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18, z_bands=[(0.0, 1.50, 0.72, "down")])
    obj = kit.finalize_mesh_object(
        "MaroBridgeThreeArch", bm,
        ["mat_ashlar", "mat_stone_plinth", "mat_stone_coping", "mat_plaza_flagstone", "mat_wrought_iron", "mat_brass", "mat_lantern_glass", "mat_maro_banner"],
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0, preserve_uv_mats={7},
        ground_ao_height=0.55, ground_ao_z=0.0, ground_ao_min=0.52,
    )
    kit.export_glb([obj], "maro_bridge_three_arch.glb", expected_min_y=0.0, min_y_tol=0.01)


def _build_paving_pad(filename: str, obj_name: str, width_x: float, depth_z: float, thick_y: float = 0.46) -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_plaza_flagstone, 1=mat_stone_plinth, 2=mat_stone_coping
    hw, hd = 0.5 * width_x, 0.5 * depth_z
    _box_g(bm, -hw, hw, 0.00, thick_y - 0.08, -hd, hd, bevel=0.014, mat_idx=1, vcol_rgb=(0.82, 0.80, 0.76))

    # Multi-slab flagstone grid with subtle per-bay tonal contrast + flush stone border curb
    border = min(0.32, 0.12 * min(width_x, depth_z))
    nx = max(2, int(round((width_x - 2 * border) / 4.0)))
    nz = max(2, int(round((depth_z - 2 * border) / 4.0)))
    dx = (width_x - 2 * border) / nx
    dz = (depth_z - 2 * border) / nz
    p_id = 10
    for iz in range(nz):
        for ix in range(nx):
            x0 = -hw + border + ix * dx + 0.004
            x1 = -hw + border + (ix + 1) * dx - 0.004
            z0 = -hd + border + iz * dz + 0.004
            z1 = -hd + border + (iz + 1) * dz - 0.004
            _box_g(
                bm, x0, x1, thick_y - 0.09, thick_y, z0, z1,
                bevel=0.008, mat_idx=0, part_idx=p_id, min_mul=0.92, max_mul=1.04, warm_shift=0.026,
            )
            p_id += 1

    # Flush stone border slabs (same top height = thick_y, zero overlap with inner grid)
    _box_g(bm, -hw, hw, thick_y - 0.09, thick_y, -hd, -hd + border - 0.004, bevel=0.010, mat_idx=2, part_idx=p_id); p_id += 1
    _box_g(bm, -hw, hw, thick_y - 0.09, thick_y, hd - border + 0.004, hd, bevel=0.010, mat_idx=2, part_idx=p_id); p_id += 1
    _box_g(bm, -hw, -hw + border - 0.004, thick_y - 0.09, thick_y, -hd + border, hd - border, bevel=0.010, mat_idx=2, part_idx=p_id); p_id += 1
    _box_g(bm, hw - border + 0.004, hw, thick_y - 0.09, thick_y, -hd + border, hd - border, bevel=0.010, mat_idx=2, part_idx=p_id)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18)
    obj = kit.finalize_mesh_object(
        obj_name, bm, ["mat_plaza_flagstone", "mat_stone_plinth", "mat_stone_coping"],
        smooth_sharp_angle_deg=35.0, box_uv_scale=2.0, ground_ao_height=0.18, ground_ao_z=0.0, ground_ao_min=0.72,
    )
    kit.export_glb([obj], filename, expected_min_y=0.0, min_y_tol=0.01)


def build_paving_circle_r10() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_plaza_flagstone, 1=mat_stone_plinth, 2=mat_stone_coping
    segs = 28
    r_outer = 10.50
    r_inner = 9.95
    # Base stone drum (0.00..0.40m)
    kit.add_bm_lathe(bm, [(r_outer, 0.00), (r_outer, 0.40), (r_inner, 0.40), (0.01, 0.40)], segments=segs, mat_idx=1, smooth=False, vcol_rgb=(0.84, 0.82, 0.78))
    # Top flagstone field (0.38..0.46m -> at Y=4.765, top=5.225m, +0.025m above PlazaApron 5.20m)
    kit.add_bm_lathe(bm, [(r_inner, 0.38), (r_inner, 0.46), (0.01, 0.46)], segments=segs, mat_idx=0, smooth=False, vcol_rgb=(0.98, 0.96, 0.93))
    # Beveled perimeter stone coping ring (y=0.39..0.50m -> top=5.265m, > +0.05m over PlazaApron)
    ring_prof = [
        (r_inner - 0.02, 0.39), (r_outer + 0.04, 0.39),
        (r_outer + 0.04, 0.48), (r_outer, 0.50),
        (r_inner + 0.02, 0.50), (r_inner - 0.02, 0.48),
    ]
    kit.add_bm_lathe(bm, ring_prof, segments=segs, mat_idx=2, smooth=False, vcol_rgb=(0.98, 0.95, 0.90))

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.22)
    obj = kit.finalize_mesh_object(
        "MaroPavingCircleR10", bm, ["mat_plaza_flagstone", "mat_stone_plinth", "mat_stone_coping"],
        smooth_sharp_angle_deg=35.0, box_uv_scale=2.0, ground_ao_height=0.20, ground_ao_z=0.0, ground_ao_min=0.72,
    )
    kit.export_glb([obj], "maro_paving_circle_r10.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_curb_curved_r6() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    n_seg = 12
    r = 6.0
    for i in range(n_seg):
        a0 = 0.5 * math.pi * i / n_seg
        a1 = 0.5 * math.pi * (i + 1) / n_seg
        am = 0.5 * (a0 + a1)
        seg_l = (a1 - a0) * r * 0.96
        cx = r * math.cos(am)
        cz = r * math.sin(am)
        _box_g(
            bm, cx - 0.16, cx + 0.16, 0.00, 0.20, cz - 0.5 * seg_l, cz + 0.5 * seg_l,
            bevel=0.022, mat_idx=0, rot_euler_b=(0.0, 0.0, am), part_idx=10 + i,
        )
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18)
    obj = kit.finalize_mesh_object(
        "MaroCurbCurvedR6", bm, ["mat_stone_coping"],
        smooth_sharp_angle_deg=35.0, box_uv_scale=2.0, ground_ao_height=0.10, ground_ao_z=0.0, ground_ao_min=0.70,
    )
    kit.export_glb([obj], "maro_curb_curved_r6.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_curb_corner_90() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    _box_g(bm, -0.16, 1.84, 0.00, 0.20, -0.16, 0.16, bevel=0.022, mat_idx=0, part_idx=1)
    _box_g(bm, -0.16, 0.16, 0.00, 0.20, 0.16, 1.84, bevel=0.022, mat_idx=0, part_idx=2)
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18)
    obj = kit.finalize_mesh_object(
        "MaroCurbCorner90", bm, ["mat_stone_coping"],
        smooth_sharp_angle_deg=35.0, box_uv_scale=2.0, ground_ao_height=0.10, ground_ao_z=0.0, ground_ao_min=0.70,
    )
    kit.export_glb([obj], "maro_curb_corner_90.glb", expected_min_y=0.0, min_y_tol=0.01)


def _quad_prism_g(
    bm: bmesh.types.BMesh,
    pts_xz: list[tuple[float, float]],
    gy0: float,
    gy1: float,
    mat_idx: int = 0,
    part_idx: int | None = None,
    min_mul: float = 0.92,
    max_mul: float = 1.04,
    warm_shift: float = 0.026,
) -> None:
    tmp = bmesh.new()
    kit.ensure_vcol_layer(tmp, default=(1.0, 1.0, 1.0, 1.0))
    b_verts = [tmp.verts.new(kit.g2b(gx, gy0, gz)) for gx, gz in pts_xz]
    t_verts = [tmp.verts.new(kit.g2b(gx, gy1, gz)) for gx, gz in pts_xz]
    tmp.faces.new(list(reversed(b_verts)))
    tmp.faces.new(t_verts)
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        tmp.faces.new([b_verts[i], b_verts[j], t_verts[j], t_verts[i]])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if part_idx is not None:
        kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=min_mul, max_mul=max_mul, warm_shift=warm_shift)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def build_paving_quay_curve(
    filename: str,
    obj_name: str,
    z_south_pts: list[tuple[float, float]],
    width_x: float = 12.0,
    z_north: float = -6.0,
    thick_y: float = 0.46,
) -> None:
    """Build trapezoidal curved quay paving apron flush to angled seawalls."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # 0=mat_plaza_flagstone, 1=mat_stone_plinth, 2=mat_stone_coping
    hw = 0.5 * width_x
    border = 0.32

    def _zs(gx: float) -> float:
        for i in range(len(z_south_pts) - 1):
            x0, z0 = z_south_pts[i]
            x1, z1 = z_south_pts[i + 1]
            if x0 - 1e-5 <= gx <= x1 + 1e-5:
                t = (gx - x0) / max(x1 - x0, 1e-6)
                return z0 + (z1 - z0) * max(0.0, min(1.0, t))
        return z_south_pts[-1][1]

    for i in range(len(z_south_pts) - 1):
        xa, za = z_south_pts[i]
        xb, zb = z_south_pts[i + 1]
        _quad_prism_g(
            bm, [(xa, z_north), (xb, z_north), (xb, zb), (xa, za)],
            0.00, thick_y - 0.08, mat_idx=1,
        )

    p_id = 10
    _box_g(bm, -hw, hw, thick_y - 0.09, thick_y, z_north, z_north + border - 0.004, bevel=0.010, mat_idx=2, part_idx=p_id); p_id += 1
    _box_g(bm, -hw, -hw + border - 0.004, thick_y - 0.09, thick_y, z_north + border, _zs(-hw) - border, bevel=0.010, mat_idx=2, part_idx=p_id); p_id += 1
    _box_g(bm, hw - border + 0.004, hw, thick_y - 0.09, thick_y, z_north + border, _zs(hw) - border, bevel=0.010, mat_idx=2, part_idx=p_id); p_id += 1
    for i in range(len(z_south_pts) - 1):
        xa, za = z_south_pts[i]
        xb, zb = z_south_pts[i + 1]
        _quad_prism_g(
            bm,
            [(xa, za - border + 0.004), (xb, zb - border + 0.004), (xb, zb), (xa, za)],
            thick_y - 0.09, thick_y, mat_idx=2, part_idx=p_id,
        )
        p_id += 1

    x_inner_min = -hw + border
    x_inner_max = hw - border
    bps = [x_inner_min] + [x for x, _ in z_south_pts if x_inner_min + 0.2 < x < x_inner_max - 0.2] + [x_inner_max]
    nz = 3
    for s_idx in range(len(bps) - 1):
        sx0, sx1 = bps[s_idx], bps[s_idx + 1]
        nx = max(1, int(round((sx1 - sx0) / 3.0)))
        dx = (sx1 - sx0) / nx
        for ix in range(nx):
            xa = sx0 + ix * dx + 0.004
            xb = sx0 + (ix + 1) * dx - 0.004
            za_end = _zs(xa) - border
            zb_end = _zs(xb) - border
            zn_start = z_north + border
            for iz in range(nz):
                t0 = iz / nz
                t1 = (iz + 1) / nz
                za0 = zn_start + (za_end - zn_start) * t0 + 0.004
                za1 = zn_start + (za_end - zn_start) * t1 - 0.004
                zb0 = zn_start + (zb_end - zn_start) * t0 + 0.004
                zb1 = zn_start + (zb_end - zn_start) * t1 - 0.004
                _quad_prism_g(
                    bm,
                    [(xa, za0), (xb, zb0), (xb, zb1), (xa, za1)],
                    thick_y - 0.09, thick_y, mat_idx=0, part_idx=p_id,
                )
                p_id += 1

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18)
    obj = kit.finalize_mesh_object(
        obj_name, bm, ["mat_plaza_flagstone", "mat_stone_plinth", "mat_stone_coping"],
        smooth_sharp_angle_deg=35.0, box_uv_scale=2.0, ground_ao_height=0.18, ground_ao_z=0.0, ground_ao_min=0.72,
    )
    kit.export_glb([obj], filename, expected_min_y=0.0, min_y_tol=0.01)


def _add_organic_strata_crag(
    bm: bmesh.types.BMesh,
    cx: float,
    cy_b: float,
    rx: float,
    ry: float,
    peak_h: float,
    seed: float,
    n_sides: int = 10,
    tilt_x: float = 0.0,
    tilt_y: float = 0.0,
) -> None:
    """Create a stepped-strata displaced limestone crag with a 3.00m root skirt and zero overhangs."""
    tmp = bmesh.new()
    base_angles = [
        2.0 * math.pi * i / n_sides + 0.10 * math.sin(seed * 3.1 + i * 1.7)
        for i in range(n_sides)
    ]
    base_radii = [
        1.0 + 0.16 * math.sin(i * 2.3 + seed) + 0.08 * math.cos(i * 3.7 - seed * 0.5)
        for i in range(n_sides)
    ]

    ring_specs = [
        (0.00, 1.00, 0.00),
        (1.50, 0.96, 0.00),
        (3.00, 0.90, 0.04),
        (min(4.60, peak_h * 0.48), 0.78, 0.08),
        (min(4.62, peak_h * 0.49), 0.68, 0.09),
        (min(6.20, peak_h * 0.68), 0.56, 0.12),
        (min(7.80, peak_h * 0.84), 0.38, 0.15),
        (peak_h, 0.16, 0.18),
    ]

    rings: list[list[bmesh.types.BMVert]] = []
    for r_idx, (zh, r_scale, shift_t) in enumerate(ring_specs):
        ring_v: list[bmesh.types.BMVert] = []
        max_shift = max(0.0, (0.94 - r_scale) * min(rx, ry) * 0.65)
        sx = max(-max_shift, min(max_shift, tilt_x * shift_t * rx))
        sy = max(-max_shift, min(max_shift, tilt_y * shift_t * ry))
        for i in range(n_sides):
            ang = base_angles[i]
            jitter = 1.0 if r_idx == 0 else (1.0 + 0.05 * math.sin(r_idx * 2.1 + i * 1.9 + seed))
            rad = min(base_radii[i] * r_scale * jitter, base_radii[i] * (1.0 if r_idx == 0 else 0.95))
            vx = cx + rx * rad * math.cos(ang) + sx
            vy = cy_b + ry * rad * math.sin(ang) + sy
            if r_idx == 0:
                vz = 0.0
            elif r_idx == len(ring_specs) - 1:
                vz = max(3.40, zh + 0.45 * tilt_x * math.cos(ang) + 0.35 * math.sin(i * 1.9 + seed))
            elif r_idx in (3, 4):
                vz = zh + 0.04 * math.sin(i * 2.1 + seed)
            elif r_idx >= 5:
                vz = zh + 0.18 * math.sin(i * 2.1 + r_idx + seed)
            else:
                vz = zh
            ring_v.append(tmp.verts.new((vx, vy, vz)))
        rings.append(ring_v)

    tmp.faces.new(list(reversed(rings[0])))
    for r_idx in range(len(rings) - 1):
        ra = rings[r_idx]
        rb = rings[r_idx + 1]
        for i in range(n_sides):
            j = (i + 1) % n_sides
            tmp.faces.new([ra[i], ra[j], rb[j], rb[i]])
    tmp.faces.new(rings[-1])

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bmesh.ops.triangulate(tmp, faces=list(tmp.faces))
    for f in tmp.faces:
        f.smooth = False
    kit.merge_tmp_bm(bm, tmp, mat_idx=0)


def build_cliff_outcrop(filename: str, obj_name: str, variant: int) -> None:
    """Build sculpted organic stepped-strata limestone crags with 3.00m root skirts."""
    kit.reset_scene()
    bm = bmesh.new()
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(0.0, 0.08, 0.92, 0.0))

    if variant == 0:
        # Outcrop A: 6 overlapping stepped-strata limestone crags (~11x9m, peak ~9.2m)
        spires = [
            (-1.2, -0.4, 3.6, 3.0, 8.9, 1.1, 12, -0.35, 0.25),
            ( 1.9,  0.6, 3.2, 2.7, 7.6, 2.4, 12,  0.40, -0.20),
            (-2.8,  1.2, 2.7, 2.4, 6.2, 3.7, 10, -0.45, -0.30),
            ( 0.4, -1.9, 3.0, 2.5, 6.9, 4.9, 10,  0.20, 0.40),
            ( 2.9, -1.3, 2.4, 2.2, 5.4, 6.2, 10,  0.50, 0.15),
            (-0.3,  2.1, 2.8, 2.3, 5.8, 7.5, 10, -0.15, -0.45),
        ]
    else:
        # Outcrop B: 7 overlapping stepped-strata bluff crags (~13x10m, peak ~11.2m)
        spires = [
            (-1.4, -0.5, 4.2, 3.5, 11.1, 1.7, 12, -0.30, 0.20),
            ( 2.2,  0.7, 3.7, 3.1,  9.4, 2.9, 12,  0.45, -0.25),
            (-3.4,  1.4, 3.1, 2.8,  7.4, 4.1, 10, -0.50, -0.35),
            ( 0.5, -2.3, 3.5, 2.9,  8.3, 5.3, 10,  0.25, 0.45),
            ( 3.4, -1.5, 2.8, 2.5,  6.5, 6.7, 10,  0.55, 0.20),
            (-0.4,  2.5, 3.2, 2.7,  6.8, 7.9, 10, -0.20, -0.50),
            (-2.6, -2.1, 2.6, 2.3,  5.9, 9.1, 10, -0.40, 0.35),
        ]

    for cx, cy_b, rx, ry, peak_h, seed, ns, tx, ty in spires:
        _add_organic_strata_crag(bm, cx, cy_b, rx, ry, peak_h, seed, n_sides=ns, tilt_x=tx, tilt_y=ty)

    bm.normal_update()
    for f in bm.faces:
        up = max(0.0, f.normal.z)
        for loop in f.loops:
            vco = loop.vert.co
            local_y = vco.z
            if up >= 0.86 and local_y > 4.2:
                pocket = math.sin(vco.x * 0.9 + vco.y * 0.7) > 0.25
                if pocket:
                    moss = min(0.36, 0.18 + 0.18 * (up - 0.86) / 0.14)
                else:
                    moss = 0.04
            else:
                moss = 0.01 + 0.04 * max(0.0, min(1.0, (up - 0.45) / 0.40))
            rock = 1.0 - moss
            loop[col_layer] = (0.0, moss, rock, 0.0)

    obj = kit.finalize_mesh_object(
        obj_name, bm, ["mat_terrain_splat"],
        smooth_sharp_angle_deg=32.0, box_uv_scale=2.5, ground_ao_height=None,
    )
    kit.export_glb([obj], filename, expected_min_y=0.0, min_y_tol=0.01)


def main() -> None:
    try:
        build_quay_seawall_8m()
        _build_retaining_wall_common("maro_retaining_wall_straight_8m.glb", "MaroRetainingWallStraight8m", 3.30, arched=False)
        _build_retaining_wall_common("maro_retaining_wall_arched_8m.glb", "MaroRetainingWallArched8m", 3.30, arched=True)
        _build_retaining_wall_common("maro_retaining_wall_high_8m.glb", "MaroRetainingWallHigh8m", 5.20, arched=True)
        _build_retaining_wall_common("maro_retaining_wall_high_straight_8m.glb", "MaroRetainingWallHighStraight8m", 5.20, arched=False)
        _build_retaining_pier("maro_retaining_pier_corner.glb", "MaroRetainingPierCorner", 1.80, 3.50)
        _build_retaining_pier("maro_retaining_pier_tall.glb", "MaroRetainingPierTall", 1.90, 5.40)
        _build_grand_stair("maro_grand_stair_275cm.glb", "MaroGrandStair275cm", 8, 8, 2.75, 6.00, 1.40, cheek_w=0.55)
        _build_grand_stair("maro_side_stair_275cm.glb", "MaroSideStair275cm", 8, 8, 2.75, 3.80, 1.20, cheek_w=0.50)
        _build_grand_stair("maro_grand_stair_465cm.glb", "MaroGrandStair465cm", 13, 14, 4.65, 6.00, 1.60, cheek_w=0.60)
        build_bridge_three_arch()
        _build_paving_pad("maro_paving_pad_24x16.glb", "MaroPavingPad24x16", 24.0, 16.0, 0.46)
        _build_paving_pad("maro_paving_pad_24x12.glb", "MaroPavingPad24x12", 24.0, 12.0, 0.46)
        _build_paving_pad("maro_paving_pad_12x12.glb", "MaroPavingPad12x12", 12.0, 12.0, 0.46)
        _build_paving_pad("maro_paving_pad_12x5.glb", "MaroPavingPad12x5", 12.0, 5.0, 0.46)
        _build_paving_pad("maro_paving_pad_12x4.glb", "MaroPavingPad12x4", 12.0, 4.0, 0.46)
        _build_paving_pad("maro_paving_pad_8x8.glb", "MaroPavingPad8x8", 8.0, 8.0, 0.46)
        _build_paving_pad("maro_paving_pad_6x12.glb", "MaroPavingPad6x12", 6.0, 12.0, 0.46)
        _build_paving_pad("maro_paving_pad_6x10.glb", "MaroPavingPad6x10", 6.0, 10.0, 0.46)
        build_paving_quay_curve(
            "maro_paving_quay_curve_ce.glb", "MaroPavingQuayCurveCE",
            [(-6.0, 6.05), (-2.87, 6.35), (6.0, 8.20)],
        )
        build_paving_quay_curve(
            "maro_paving_quay_curve_e.glb", "MaroPavingQuayCurveE",
            [(-6.0, 6.30), (0.52, 8.10), (6.0, 9.80)],
        )
        build_paving_circle_r10()
        _build_paving_pad("maro_paving_landing_8x4.glb", "MaroPavingLanding8x4", 8.0, 4.0, 0.46)
        build_curb_curved_r6()
        build_curb_corner_90()
        build_cliff_outcrop("maro_cliff_outcrop_a.glb", "MaroCliffOutcropA", 0)
        build_cliff_outcrop("maro_cliff_outcrop_b.glb", "MaroCliffOutcropB", 1)
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
