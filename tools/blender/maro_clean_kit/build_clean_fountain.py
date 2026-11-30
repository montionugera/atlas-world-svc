"""Phase 2D: Build Hero Astrolabe Fountain GLB (Blender 4.5 LTS).

Outputs game-client/assets/models/env/maro-clean/astrolabe_fountain_clean.glb
with separate cleanly named shader water nodes:
  - Fountain_Stone (slimmer classical stepped stone molding profile + carved dentils)
  - Fountain_Brass (turned gimbal cradle, graduated ecliptic/armillary bands, pierced celestial sphere, 8-pt starburst finial)
  - WaterSurface_Main
  - WaterSurface_Upper
  - WaterJet_0..3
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


def _oct_verts_xy(radius: float, phase: float = math.pi / 8.0) -> list[tuple[float, float]]:
    return [
        (radius * math.cos(phase + i * math.pi / 4.0), radius * math.sin(phase + i * math.pi / 4.0))
        for i in range(8)
    ]


def _merge_tinted(
    dst: bmesh.types.BMesh,
    src: bmesh.types.BMesh,
    mat_idx: int = 0,
    base_rgb: tuple[float, float, float] = (0.98, 0.96, 0.92),
    part_index: int | None = None,
    min_mul: float = 0.95,
    max_mul: float = 1.04,
    warm_shift: float = 0.020,
) -> None:
    kit.set_bm_vcol(src, base_rgb)
    if part_index is not None:
        kit.mul_bm_vcol_by_part(
            src,
            part_index=part_index,
            min_mul=min_mul,
            max_mul=max_mul,
            warm_shift=warm_shift,
        )
    kit.merge_tmp_bm(dst, src, mat_idx=mat_idx)


def _add_tinted_box(
    bm: bmesh.types.BMesh,
    center_b: tuple[float, float, float] | Vector,
    size_b: tuple[float, float, float],
    bevel: float = 0.014,
    mat_idx: int = 0,
    rot_euler_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    base_rgb: tuple[float, float, float] = (0.96, 0.93, 0.88),
    part_index: int | None = None,
) -> None:
    tmp = bmesh.new()
    kit.add_bm_box_beveled(tmp, center_b, size_b, bevel=bevel, mat_idx=0, rot_euler_b=rot_euler_b)
    _merge_tinted(bm, tmp, mat_idx=mat_idx, base_rgb=base_rgb, part_index=part_index)


def _lerp_rgb(c0: tuple[float, float, float], c1: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    u = max(0.0, min(1.0, t))
    return (
        c0[0] + (c1[0] - c0[0]) * u,
        c0[1] + (c1[1] - c0[1]) * u,
        c0[2] + (c1[2] - c0[2]) * u,
    )


def _build_fountain_stone() -> bpy.types.Object:
    bm = bmesh.new()
    # Materials: 0 = mat_ashlar, 1 = mat_cobble
    phase = math.pi / 8.0
    plinth_rgb = (1.03, 1.01, 0.98)
    ashlar_rgb = (0.99, 0.97, 0.93)
    coping_rgb = (1.00, 0.99, 0.96)
    pedestal_rgb = (0.96, 0.94, 0.90)
    bowl_rgb = (0.99, 0.97, 0.93)

    # 1. Stepped octagonal plinth (y=0.00..0.18m) with individual beveled ashlar curb stones + recessed inner core
    tmp_core = bmesh.new()
    kit.add_bm_prism_extrude(tmp_core, _oct_verts_xy(2.16), 0.00, 0.132, bevel=0.008, mat_idx=0)
    _merge_tinted(bm, tmp_core, mat_idx=0, base_rgb=(0.95, 0.93, 0.89))

    for i in range(8):
        a0 = phase + i * (math.pi / 4.0)
        a1 = phase + (i + 1) * (math.pi / 4.0)
        amid = 0.5 * (a0 + a1)
        tan_x, tan_y = -math.sin(amid), math.cos(amid)
        u0x, u0y = math.cos(a0), math.sin(a0)
        u1x, u1y = math.cos(a1), math.sin(a1)
        # Tier 1: 8 large beveled plinth blocks (z=0.00..0.09m, 4mm recessed corner joints)
        pts_t1 = [
            (2.10 * u0x + 0.002 * tan_x, 2.10 * u0y + 0.002 * tan_y),
            (2.84 * u0x + 0.002 * tan_x, 2.84 * u0y + 0.002 * tan_y),
            (2.84 * u1x - 0.002 * tan_x, 2.84 * u1y - 0.002 * tan_y),
            (2.10 * u1x - 0.002 * tan_x, 2.10 * u1y - 0.002 * tan_y),
        ]
        tmp_t1 = bmesh.new()
        kit.add_bm_prism_extrude(tmp_t1, pts_t1, 0.00, 0.09, bevel=0.015, mat_idx=0)
        _merge_tinted(bm, tmp_t1, mat_idx=0, base_rgb=plinth_rgb, part_index=10 + i)

        # Tier 2: 16 staggered plinth blocks (z=0.09..0.18m, 4mm joints)
        umx, umy = math.cos(amid), math.sin(amid)
        for b, (pa, pb) in enumerate((( (u0x, u0y), (umx, umy) ), ( (umx, umy), (u1x, u1y) ))):
            pts_t2 = [
                (2.06 * pa[0] + 0.002 * tan_x, 2.06 * pa[1] + 0.002 * tan_y),
                (2.62 * pa[0] + 0.002 * tan_x, 2.62 * pa[1] + 0.002 * tan_y),
                (2.62 * pb[0] - 0.002 * tan_x, 2.62 * pb[1] - 0.002 * tan_y),
                (2.06 * pb[0] - 0.002 * tan_x, 2.06 * pb[1] - 0.002 * tan_y),
            ]
            tmp_t2 = bmesh.new()
            dz_j = 0.0012 if ((i + b) % 2 == 0) else -0.0010
            kit.add_bm_prism_extrude(tmp_t2, pts_t2, 0.09, 0.18 + dz_j, bevel=0.014, mat_idx=0)
            _merge_tinted(bm, tmp_t2, mat_idx=0, base_rgb=plinth_rgb, part_index=30 + i * 2 + b)

    # 2. Radial 3-ring stone basin floor (y=0.14m top surface, mat_cobble) with baked radial damp/crevice Col
    tmp_floor = bmesh.new()
    floor_sectors = 16
    floor_radii = (0.76, 1.46, 2.12)
    floor_rgbs = (
        (0.36, 0.50, 0.60),  # r <= 0.80: pedestal collar shadow
        (0.62, 0.76, 0.84),  # r ~ 1.46: mid basin floor
        (0.52, 0.66, 0.76),  # r >= 1.98: outer wall crevice AO
    )
    floor_col = kit.ensure_vcol_layer(tmp_floor, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    center_v = tmp_floor.verts.new((0.0, 0.0, 0.14))
    floor_rings = []
    for r_f in floor_radii:
        ring = []
        for s in range(floor_sectors):
            ang = phase + (2.0 * math.pi * s) / floor_sectors
            ring.append(tmp_floor.verts.new((r_f * math.cos(ang), r_f * math.sin(ang), 0.14)))
        floor_rings.append(ring)

    for s in range(floor_sectors):
        sn = (s + 1) % floor_sectors
        f = tmp_floor.faces.new([center_v, floor_rings[0][s], floor_rings[0][sn]])
        f.smooth = True
    for ir in range(len(floor_rings) - 1):
        r0, r1 = floor_rings[ir], floor_rings[ir + 1]
        for s in range(floor_sectors):
            sn = (s + 1) % floor_sectors
            f = tmp_floor.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
            f.smooth = True

    for f in tmp_floor.faces:
        for loop in f.loops:
            r_v = math.hypot(loop.vert.co.x, loop.vert.co.y)
            if r_v <= 0.80:
                rgb_f = floor_rgbs[0]
            elif r_v >= 1.98:
                rgb_f = floor_rgbs[2]
            else:
                rgb_f = floor_rgbs[1]
            loop[floor_col] = (rgb_f[0], rgb_f[1], rgb_f[2], 1.0)
    kit.merge_tmp_bm(bm, tmp_floor, mat_idx=1)

    # 3. Octagonal beveled basin wall (outer_r=2.36m, inner_r=2.08m, y=0.14..0.58m)
    for i in range(8):
        ang = phase + (i + 0.5) * (math.pi / 4.0)
        ca, sa = math.cos(ang), math.sin(ang)
        tan_x, tan_y = -sa, ca
        side_len = 2.0 * 2.36 * math.sin(math.pi / 8.0)

        # Inner basin wall & recessed mortar backing behind outer ashlar blocks
        _add_tinted_box(
            bm, (2.205 * ca, 2.205 * sa, 0.36), (0.25, side_len * 0.96, 0.44),
            bevel=0.010, mat_idx=0, rot_euler_b=(0.0, 0.0, ang),
            base_rgb=ashlar_rgb, part_index=80 + i,
        )
        # Two outer ashlar facing blocks per side with 4mm center mortar joint
        blk_span = 0.5 * (side_len * 0.96) - 0.002
        blk_off = 0.5 * blk_span + 0.002
        for b, sgn in enumerate((-1.0, 1.0)):
            off = sgn * blk_off
            _add_tinted_box(
                bm,
                (2.342 * ca + tan_x * off, 2.342 * sa + tan_y * off, 0.36),
                (0.042, blk_span, 0.43),
                bevel=0.008,
                mat_idx=0,
                rot_euler_b=(0.0, 0.0, ang),
                base_rgb=ashlar_rgb,
                part_index=100 + i * 2 + b,
            )

        # Base & lower frieze molding strips (clean crisp edges)
        for f_idx, (dz, h_strip) in enumerate(((-0.15, 0.055), (0.16, 0.045))):
            _add_tinted_box(
                bm, (2.385 * ca, 2.385 * sa, 0.36 + dz), (0.055, side_len * 0.86, h_strip),
                bevel=0.0, mat_idx=0, rot_euler_b=(0.0, 0.0, ang),
                base_rgb=ashlar_rgb, part_index=130 + i * 2 + f_idx,
            )

        # Carved classical dentil blocks under coping rim (y=0.55..0.59m)
        for dk in (-3, -2, -1, 0, 1, 2, 3):
            off_t = dk * (side_len * 0.105)
            _add_tinted_box(
                bm,
                (2.395 * ca + tan_x * off_t, 2.395 * sa + tan_y * off_t, 0.565),
                (0.065, 0.065, 0.048),
                bevel=0.0,
                mat_idx=0,
                rot_euler_b=(0.0, 0.0, ang),
                base_rgb=ashlar_rgb,
                part_index=160 + i * 7 + (dk + 3),
            )

        # Slimmer classical stepped coping molding profile (y=0.58..0.67m)
        # Step 1: continuous lower ovolo/astragal band (outer_r=2.42, inner_r=2.05) backing coping joints
        r_m1 = 0.5 * (2.42 + 2.05)
        s_len1 = 2.0 * 2.42 * math.sin(math.pi / 8.0)
        _add_tinted_box(
            bm, (r_m1 * ca, r_m1 * sa, 0.605), (2.42 - 2.05, s_len1 * 0.99, 0.045),
            bevel=0.012, mat_idx=0, rot_euler_b=(0.0, 0.0, ang),
            base_rgb=ashlar_rgb, part_index=190 + i,
        )

        # Step 2: 16 individual coping stone blocks (2 per side) with 4mm recessed joints & subtle variation
        r_m2 = 0.5 * (2.46 + 2.06)
        s_len2 = 2.0 * 2.46 * math.sin(math.pi / 8.0)
        cop_len = 0.5 * (s_len2 * 0.86) - 0.002
        cop_off = 0.5 * cop_len + 0.002
        for b, sgn in enumerate((-1.0, 1.0)):
            off = sgn * cop_off
            dz_v = 0.0012 if ((i + b) % 2 == 0) else -0.0012
            dr_v = 0.002 if ((i * 3 + b) % 2 == 0) else -0.002
            _add_tinted_box(
                bm,
                (r_m2 * ca + tan_x * off, r_m2 * sa + tan_y * off, 0.648 + dz_v),
                ((2.46 - 2.06) + dr_v, cop_len, 0.046),
                bevel=0.012,
                mat_idx=0,
                rot_euler_b=(0.0, 0.0, ang),
                base_rgb=coping_rgb,
                part_index=200 + i * 2 + b,
            )

        # Corner pilasters + stepped cap bosses at the 8 vertices
        c_ang = phase + i * (math.pi / 4.0)
        cca, csa = math.cos(c_ang), math.sin(c_ang)
        _add_tinted_box(
            bm, (2.36 * cca, 2.36 * csa, 0.39), (0.21, 0.21, 0.52),
            bevel=0.018, mat_idx=0, rot_euler_b=(0.0, 0.0, c_ang),
            base_rgb=ashlar_rgb, part_index=230 + i,
        )
        _add_tinted_box(
            bm, (2.37 * cca, 2.37 * csa, 0.66), (0.25, 0.25, 0.05),
            bevel=0.012, mat_idx=0, rot_euler_b=(0.0, 0.0, c_ang),
            base_rgb=coping_rgb, part_index=250 + i,
        )

    # 4. Slimmer tiered octagonal central pedestal (y=0.14..0.58m, r=0.68..0.41m)
    pedestal_profile = [
        (0.68, 0.14), (0.68, 0.23), (0.58, 0.29),
        (0.55, 0.41), (0.44, 0.51), (0.41, 0.58),
    ]
    tmp_ped = bmesh.new()
    kit.add_bm_lathe(tmp_ped, pedestal_profile, segments=8, phase_offset=phase, mat_idx=0, smooth=False)
    _merge_tinted(bm, tmp_ped, mat_idx=0, base_rgb=pedestal_rgb, part_index=300)

    # Slimmer fluted column shaft (16 alternating ribs, y=0.58..1.38m, r=0.38..0.32m) with baked flute valley AO
    tmp_col = bmesh.new()
    rings = []
    n_sec = 32
    for z_step, r_base in ((0.58, 0.38), (0.98, 0.35), (1.38, 0.32)):
        ring = []
        for s in range(n_sec):
            ang = (2.0 * math.pi * s) / n_sec
            flute = 0.020 if (s % 2 == 0) else -0.012
            r = r_base + flute
            ring.append(tmp_col.verts.new((r * math.cos(ang), r * math.sin(ang), z_step)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        for s in range(n_sec):
            sn = (s + 1) % n_sec
            f = tmp_col.faces.new([rings[k][s], rings[k][sn], rings[k + 1][sn], rings[k + 1][s]])
            f.smooth = True
    tmp_col.faces.new(list(reversed(rings[0])))
    tmp_col.faces.new(rings[-1])
    col_layer_tmp = kit.ensure_vcol_layer(tmp_col, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    for f in tmp_col.faces:
        for loop in f.loops:
            # Darken recessed odd-sector flute valleys (0.78..0.80) vs ribs
            ang_v = math.atan2(loop.vert.co.y, loop.vert.co.x)
            flute_phase = 0.5 - 0.5 * math.cos(ang_v * 16.0)
            val = 1.0 - 0.20 * flute_phase
            loop[col_layer_tmp] = (
                pedestal_rgb[0] * val,
                pedestal_rgb[1] * val,
                pedestal_rgb[2] * val,
                1.0,
            )
    kit.merge_tmp_bm(bm, tmp_col, mat_idx=0)

    # Sculpted 4-step ogee collar transition: pedestal -> fluted column (z=0.56..0.64m)
    lower_collar_profile = [
        (0.415, 0.560), (0.398, 0.585), (0.410, 0.614), (0.382, 0.640),
    ]
    tmp_lcollar = bmesh.new()
    kit.add_bm_lathe(tmp_lcollar, lower_collar_profile, segments=24, mat_idx=0, cap_bottom=True, cap_top=True, smooth=True)
    _merge_tinted(bm, tmp_lcollar, mat_idx=0, base_rgb=pedestal_rgb, part_index=310)

    # Sculpted 4-step ogee collar transition: fluted column -> upper bowl (z=1.34..1.44m)
    upper_collar_profile = [
        (0.325, 1.340), (0.372, 1.366), (0.390, 1.404), (0.486, 1.440),
    ]
    tmp_ucollar = bmesh.new()
    kit.add_bm_lathe(tmp_ucollar, upper_collar_profile, segments=32, mat_idx=0, cap_bottom=True, cap_top=True, smooth=True)
    _merge_tinted(bm, tmp_ucollar, mat_idx=0, base_rgb=bowl_rgb, part_index=390)

    # Upper catch-basin bowl (outer_r=0.92m at y=1.62..1.72m, 32 segs for crisp spill band alignment)
    bowl_profile = [
        (0.32, 1.38), (0.48, 1.44), (0.76, 1.54), (0.92, 1.63),
        (0.94, 1.70), (0.88, 1.72), (0.80, 1.70), (0.74, 1.56), (0.28, 1.54),
    ]
    tmp_bowl = bmesh.new()
    kit.add_bm_lathe(tmp_bowl, bowl_profile, segments=32, mat_idx=0, cap_bottom=True, cap_top=True, smooth=True)
    _merge_tinted(bm, tmp_bowl, mat_idx=0, base_rgb=bowl_rgb, part_index=400)

    # Central upper spire pedestal supporting brass astrolabe gimbal base (y=1.54..2.26m)
    upper_ped = [
        (0.28, 1.54), (0.28, 1.72), (0.22, 1.82),
        (0.20, 2.16), (0.25, 2.22), (0.23, 2.26),
    ]
    tmp_up = bmesh.new()
    kit.add_bm_lathe(tmp_up, upper_ped, segments=8, phase_offset=phase, mat_idx=0, smooth=False)
    _merge_tinted(bm, tmp_up, mat_idx=0, base_rgb=bowl_rgb, part_index=500)

    # 5. Bake cavity AO + coping overhang, pedestal crevices, basin waterline, 4 damp spill bands & ground AO
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.14, z_bands=None)

    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    spout_angles = (0.0, math.pi * 0.5, math.pi, math.pi * 1.5)
    damp_spill_rgb = (0.74, 0.78, 0.80)
    waterline_rgb = (0.76, 0.79, 0.80)
    submerged_rgb = (0.82, 0.86, 0.87)

    for f in bm.faces:
        if f.material_index != 0:
            continue
        for loop in f.loops:
            co = loop.vert.co
            x, y, z = co.x, co.y, co.z
            r_xy = math.hypot(x, y)
            c = loop[col_layer]
            rgb = (c[0], c[1], c[2])

            # Under coping shadow lip (outer basin wall & dentils z=0.52..0.605m)
            if r_xy >= 2.02 and 0.52 <= z <= 0.605:
                t = max(0.0, min(1.0, (z - 0.52) / 0.085))
                s = t * t * (3.0 - 2.0 * t)
                ao = 1.0 - 0.22 * s
                rgb = (rgb[0] * ao, rgb[1] * ao, rgb[2] * ao)

            # Pedestal step crevices & column end collars
            if r_xy <= 0.75 and 0.14 <= z <= 0.61:
                step_ao = 1.0
                for z_step in (0.14, 0.23, 0.29, 0.41, 0.51, 0.58):
                    dz = abs(z - z_step)
                    if dz < 0.045:
                        u = 1.0 - dz / 0.045
                        step_ao = min(step_ao, 1.0 - 0.18 * u * u)
                rgb = (rgb[0] * step_ao, rgb[1] * step_ao, rgb[2] * step_ao)
            if r_xy <= 0.42 and 1.33 <= z <= 1.39:
                u = 1.0 - abs(z - 1.38) / 0.05
                ao = 1.0 - 0.18 * max(0.0, u)
                rgb = (rgb[0] * ao, rgb[1] * ao, rgb[2] * ao)

            # Basin inner waterline darkening (z=0.52..0.59m, cool damp) + gentle submerged damping
            in_basin_wall = (1.92 <= r_xy <= 2.12) or (r_xy <= 0.64 and z >= 0.30)
            if in_basin_wall and 0.51 <= z <= 0.60:
                w_line = max(0.0, 1.0 - abs(z - 0.555) / 0.045)
                rgb = _lerp_rgb(rgb, waterline_rgb, 0.85 * w_line * w_line)
            elif r_xy <= 2.10 and 0.14 <= z < 0.51:
                rgb = _lerp_rgb(rgb, submerged_rgb, 0.26)

            # 4 damp spill bands on upper bowl outer wall & fluted column directly under spouts
            on_bowl_outer = (1.37 <= z <= 1.69 and 0.31 <= r_xy <= 0.96)
            on_column = (0.57 <= z <= 1.38 and 0.28 <= r_xy <= 0.46)
            if (on_bowl_outer or on_column) and r_xy > 0.15:
                ang_v = math.atan2(y, x)
                min_d = min(abs(math.atan2(math.sin(ang_v - sa), math.cos(ang_v - sa))) for sa in spout_angles)
                half_w = 0.34 if on_bowl_outer else 0.40
                if min_d < half_w:
                    w_ang = 1.0 - (min_d / half_w) ** 2
                    w_ang = w_ang * w_ang
                    w_z = 1.0
                    if z > 1.62:
                        w_z = max(0.0, (1.69 - z) / 0.07)
                    elif z < 0.63:
                        w_z = max(0.0, (z - 0.57) / 0.06)
                    rgb = _lerp_rgb(rgb, damp_spill_rgb, 0.88 * w_ang * w_z)

            loop[col_layer] = (
                max(0.62, min(1.04, rgb[0])),
                max(0.62, min(1.04, rgb[1])),
                max(0.62, min(1.04, rgb[2])),
                c[3],
            )

    # Apply gentle plinth ground contact AO (kept subtle so mat_ashlar's damp_strength doesn't create a dark octagon)
    for f in bm.faces:
        if f.material_index == 0:
            for loop in f.loops:
                z = loop.vert.co.z
                if z <= 0.08:
                    t = max(0.0, min(1.0, z / 0.08))
                    s = t * t * (3.0 - 2.0 * t)
                    ao = 0.91 + 0.09 * s
                    c = loop[col_layer]
                    loop[col_layer] = (
                        max(0.76, c[0] * ao),
                        max(0.76, c[1] * ao),
                        max(0.76, c[2] * ao),
                        c[3],
                    )

    return kit.finalize_mesh_object(
        "Fountain_Stone",
        bm,
        ["mat_ashlar", "mat_cobble"],
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=2.0,
    )


def _add_star_medallion(
    bm: bmesh.types.BMesh,
    center_b: Vector,
    normal_b: Vector,
    radius: float,
    depth: float,
    bevel: float = 0.005,
) -> None:
    pts = []
    for i in range(16):
        r = radius if (i % 2 == 0) else radius * 0.40
        ang = (2.0 * math.pi * i) / 16.0
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    z_up = normal_b.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_up.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_up).normalized()
    y_ax = z_up.cross(x_ax).normalized()
    rot = Matrix((x_ax, y_ax, z_up)).transposed().to_4x4()
    kit.add_bm_prism_extrude(bm, pts, -depth * 0.5, depth * 0.5, bevel=bevel, mat_idx=0, rot_matrix=rot, translate_b=center_b)


def _build_fountain_brass() -> bpy.types.Object:
    bm = bmesh.new()
    phase = math.pi / 8.0

    # 1. Alternating panel star medallions on outer basin wall
    for i in range(0, 8, 2):
        ang = phase + (i + 0.5) * (math.pi / 4.0)
        nrm = Vector((math.cos(ang), math.sin(ang), 0.0))
        _add_star_medallion(bm, nrm * 2.38 + Vector((0.0, 0.0, 0.36)), nrm, radius=0.14, depth=0.035, bevel=0.0)

    # 2. Brass collar rings on central column & upper pedestal
    for z_c, r_o, r_i in ((0.58, 0.43, 0.34), (1.38, 0.40, 0.30), (2.26, 0.27, 0.16)):
        kit.add_bm_ring_beveled(bm, r_o, r_i, 0.025, bevel=0.008, segments=16, center_b=(0.0, 0.0, z_c), mat_idx=0)

    # 3. Four sculpted brass water spouts at ±X and ±Y
    for ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        ca, sa = math.cos(ang), math.sin(ang)
        nrm = Vector((ca, sa, 0.0))
        _add_star_medallion(bm, nrm * 0.90 + Vector((0.0, 0.0, 1.63)), nrm, radius=0.09, depth=0.03, bevel=0.0)
        pts = [nrm * 0.78 + Vector((0.0, 0.0, 1.63)), nrm * 0.89 + Vector((0.0, 0.0, 1.64)), nrm * 0.98 + Vector((0.0, 0.0, 1.61))]
        kit.add_bm_tube(bm, pts, [0.048, 0.040, 0.030], segments=10, mat_idx=0, smooth=True)

    # 4. Solid central turned brass gimbal pedestal & sculptural 4-rib mounting cradle (y=2.26..3.36m)
    gimbal_ped = [
        (0.24, 2.26), (0.24, 2.31), (0.17, 2.36), (0.12, 2.44),
        (0.16, 2.50), (0.11, 2.54), (0.14, 2.58),
    ]
    kit.add_bm_lathe(bm, gimbal_ped, segments=16, mat_idx=0, smooth=True)
    kit.add_bm_lathe(bm, [(0.055, 2.56), (0.045, 2.38)], segments=10, mat_idx=0, smooth=True)

    # 4-rib orthogonal crescent cradle (±X and ±Y yokes) + trunnion collars + outer compass horizon ring
    astro_c = Vector((0.0, 0.0, 3.36))
    yoke_x_pts = [
        Vector((-1.10, 0.0, 3.36)),
        Vector((-1.00, 0.0, 2.86)),
        Vector((-0.73, 0.0, 2.52)),
        Vector((-0.36, 0.0, 2.38)),
        Vector((0.00, 0.0, 2.36)),
        Vector((0.36, 0.0, 2.38)),
        Vector((0.73, 0.0, 2.52)),
        Vector((1.00, 0.0, 2.86)),
        Vector((1.10, 0.0, 3.36)),
    ]
    yoke_y_pts = [Vector((p.y, p.x, p.z)) for p in yoke_x_pts]
    yoke_rads = [0.052, 0.047, 0.050, 0.054, 0.060, 0.054, 0.050, 0.047, 0.052]
    kit.add_bm_tube(bm, yoke_x_pts, yoke_rads, segments=10, mat_idx=0, smooth=True)
    kit.add_bm_tube(bm, yoke_y_pts, yoke_rads, segments=10, mat_idx=0, smooth=True)

    # Central cradle bottom bolster collar & 4 trunnion bearing collars at ±X and ±Y
    kit.add_bm_ring_beveled(bm, 0.125, 0.055, 0.032, bevel=0.006, segments=14, center_b=Vector((0.0, 0.0, 2.36)), mat_idx=0)
    for sx in (-1.0, 1.0):
        kit.add_bm_ring_beveled(
            bm, 0.105, 0.048, 0.032, bevel=0.006, segments=14,
            center_b=Vector((sx * 1.10, 0.0, 3.36)), rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "Y"), mat_idx=0
        )
    for sy in (-1.0, 1.0):
        kit.add_bm_ring_beveled(
            bm, 0.105, 0.048, 0.032, bevel=0.006, segments=14,
            center_b=Vector((0.0, sy * 1.10, 3.36)), rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "X"), mat_idx=0
        )

    # Horizontal Horizon / Compass Ring with stepped rim rails & 12 compass studs connecting all 4 cradle trunnions
    kit.add_bm_ring_beveled(
        bm, outer_r=1.18, inner_r=1.06, half_t=0.036, bevel=0.007, segments=36, center_b=astro_c
    )
    for k in range(12):
        a = (2.0 * math.pi * k) / 12.0
        nrm_c = Vector((math.cos(a), math.sin(a), 0.0))
        stud_p = astro_c + nrm_c * 1.185
        _add_star_medallion(bm, stud_p, nrm_c, radius=0.042 if (k % 3 == 0) else 0.030, depth=0.024, bevel=0.003)

    def _add_stepped_band(outer_r: float, inner_r: float, half_t: float, segs: int, rot_m: Matrix) -> None:
        kit.add_bm_ring_beveled(
            bm, outer_r=outer_r, inner_r=inner_r, half_t=half_t, bevel=0.008, segments=segs, center_b=astro_c, rot_matrix=rot_m
        )
        z_ax = rot_m.to_3x3() @ Vector((0.0, 0.0, 1.0))
        rail_off = max(0.008, half_t - 0.010)
        for s_z in (-1.0, 1.0):
            kit.add_bm_ring_beveled(
                bm, outer_r=outer_r + 0.014, inner_r=outer_r - 0.016, half_t=0.012, bevel=0.003,
                segments=segs, center_b=astro_c + z_ax * (s_z * rail_off), rot_matrix=rot_m
            )

    # 5. Ornate 4-rib Cradled Brass Astrolabe centered at Z=3.36m (thickened bands with stepped raised rim rails)
    # 1) Meridian Ring (outer_r=1.10, inner_r=0.93, half_t=0.068) with 12 degree lugs
    mer_eul = Euler((math.radians(90.0), math.radians(14.0), math.radians(8.0)), "XYZ")
    mer_rot = mer_eul.to_matrix().to_4x4()
    _add_stepped_band(outer_r=1.10, inner_r=0.93, half_t=0.068, segs=36, rot_m=mer_rot)
    for k in range(12):
        a = (2.0 * math.pi * k) / 12.0
        lp = Vector((1.115 * math.cos(a), 1.115 * math.sin(a), 0.0))
        wp = astro_c + (mer_rot.to_3x3() @ lp)
        tick_h = 0.042 if (k % 2 == 0) else 0.026
        kit.add_bm_box_beveled(
            bm, wp, (tick_h, 0.032, 0.056), bevel=0.0, mat_idx=0,
            rot_euler_b=(mer_rot @ Matrix.Rotation(a, 4, "Z")).to_euler("XYZ")
        )

    # 2) Ecliptic Band (outer_r=0.90, inner_r=0.75, half_t=0.068) with 8 bold star bosses
    ec_eul = Euler((math.radians(18.0), math.radians(-10.0), 0.0), "XYZ")
    ec_rot = ec_eul.to_matrix().to_4x4()
    _add_stepped_band(outer_r=0.90, inner_r=0.75, half_t=0.068, segs=32, rot_m=ec_rot)
    for k in range(8):
        a = (2.0 * math.pi * k) / 8.0
        lnrm = (ec_rot.to_3x3() @ Vector((math.cos(a), math.sin(a), 0.0))).normalized()
        wp = astro_c + lnrm * 0.908
        _add_star_medallion(bm, wp, lnrm, radius=0.058, depth=0.026, bevel=0.0)

    # 3) Inner Equatorial Ring (outer_r=0.64, inner_r=0.51, half_t=0.048)
    eq_rot = Euler((math.radians(42.0), math.radians(20.0), math.radians(12.0)), "XYZ").to_matrix().to_4x4()
    _add_stepped_band(outer_r=0.64, inner_r=0.51, half_t=0.048, segs=28, rot_m=eq_rot)

    # Central Celestial Sphere + single Equatorial Brass Band
    tmp_orb = bmesh.new()
    bmesh.ops.create_icosphere(tmp_orb, subdivisions=2, radius=0.20)
    bmesh.ops.translate(tmp_orb, vec=astro_c, verts=tmp_orb.verts)
    for f in tmp_orb.faces:
        f.smooth = True
    kit.merge_tmp_bm(bm, tmp_orb, mat_idx=0)
    kit.add_bm_ring_beveled(bm, 0.25, 0.20, 0.016, bevel=0.005, segments=16, center_b=astro_c)

    # Solid Axial Rod piercing through celestial sphere (turned collar stops + arrowhead tip & ornate sun-disc counterweight)
    arrow_dir = Vector((0.60, 0.22, 0.77)).normalized()
    a0 = astro_c - arrow_dir * 0.98
    a1 = astro_c + arrow_dir * 1.04
    kit.add_bm_tube(bm, [a0, a1], [0.024, 0.024], segments=8, mat_idx=0, smooth=True)
    for s_off in (-0.24, 0.24):
        c_stop = astro_c + arrow_dir * s_off
        _add_star_medallion(bm, c_stop, arrow_dir, radius=0.068, depth=0.024, bevel=0.0)
    # Arrowhead tip
    kit.add_bm_tube(bm, [a1 - arrow_dir * 0.02, a1 + arrow_dir * 0.22], [0.068, 0.004], segments=4, mat_idx=0, smooth=False)
    # Ornate sun-disc counterweight at tail end a0
    sun_c = a0 - arrow_dir * 0.04
    sun_nrm = Vector((-arrow_dir.y, arrow_dir.x, 0.0)).normalized()
    _add_star_medallion(bm, sun_c, sun_nrm, radius=0.145, depth=0.024, bevel=0.003)
    sun_rot = Matrix((sun_nrm.cross(arrow_dir).normalized(), arrow_dir, sun_nrm)).transposed().to_4x4()
    kit.add_bm_ring_beveled(bm, 0.100, 0.068, 0.016, bevel=0.004, segments=14, center_b=sun_c, rot_matrix=sun_rot, mat_idx=0)

    # Crescent-topped Starburst Finial crowning the apex (y=4.40..4.85m)
    kit.add_bm_lathe(
        bm,
        [(0.085, 4.38), (0.115, 4.43), (0.052, 4.48), (0.080, 4.52), (0.038, 4.56)],
        segments=12, mat_idx=0, smooth=True,
    )
    star_c = Vector((0.0, 0.0, 4.62))
    _add_star_medallion(bm, star_c, Vector((0.0, 1.0, 0.0)), radius=0.135, depth=0.028, bevel=0.0)
    _add_star_medallion(bm, star_c, Vector((1.0, 0.0, 0.0)), radius=0.135, depth=0.028, bevel=0.0)
    tmp_gem = bmesh.new()
    bmesh.ops.create_icosphere(tmp_gem, subdivisions=1, radius=0.052)
    bmesh.ops.translate(tmp_gem, vec=star_c, verts=tmp_gem.verts)
    for f in tmp_gem.faces:
        f.smooth = True
    kit.merge_tmp_bm(bm, tmp_gem, mat_idx=0)
    # Crescent crown horns sweeping upward (y=4.68..4.85m)
    crescent_pts = []
    crescent_rads = []
    for k in range(9):
        u = (k / 4.0) - 1.0  # -1..+1
        ang_c = u * (math.pi * 0.44)
        cx = 0.145 * math.sin(ang_c)
        cz = 4.825 - 0.145 * math.cos(ang_c)
        crescent_pts.append(Vector((cx, 0.0, cz)))
        crescent_rads.append(0.006 + 0.026 * (1.0 - u * u))
    kit.add_bm_tube(bm, crescent_pts, crescent_rads, segments=8, mat_idx=0, smooth=True)
    # Central mini crown spike peaking cleanly at 4.845m
    kit.add_bm_lathe(
        bm, [(0.028, 4.71), (0.014, 4.78), (0.004, 4.845)],
        segments=8, mat_idx=0, smooth=True,
    )

    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            z_t = max(0.0, min(1.0, (co.z - 0.6) / 3.4))
            r_t = max(0.0, min(1.0, math.hypot(co.x, co.y) / 1.15))
            v_sheen = 0.84 + 0.13 * z_t + 0.03 * r_t
            loop[col_layer] = (
                v_sheen,
                min(1.0, v_sheen * 0.99 + 0.008 * z_t),
                max(0.76, v_sheen * 0.96 - 0.01 * (1.0 - z_t)),
                1.0,
            )
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18, z_bands=None)

    return kit.finalize_mesh_object(
        "Fountain_Brass",
        bm,
        ["mat_brass"],
        smooth_sharp_angle_deg=38.0,
        box_uv_scale=1.0,
    )


def _build_water_disc(name: str, radius: float, height_z: float, radial_rings: int, sectors: int) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    center_v = bm.verts.new((0.0, 0.0, height_z))

    rings = []
    for ir in range(1, radial_rings + 1):
        r = radius * (ir / float(radial_rings))
        ring = []
        for s in range(sectors):
            ang = (math.pi / 8.0) + (2.0 * math.pi * s) / sectors
            ring.append(bm.verts.new((r * math.cos(ang), r * math.sin(ang), height_z)))
        rings.append(ring)

    for s in range(sectors):
        sn = (s + 1) % sectors
        f = bm.faces.new([center_v, rings[0][s], rings[0][sn]])
        f.smooth = True
    for ir in range(len(rings) - 1):
        r0, r1 = rings[ir], rings[ir + 1]
        for s in range(sectors):
            sn = (s + 1) % sectors
            f = bm.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
            f.smooth = True

    inv_d = 1.0 / (2.0 * radius)
    for f in bm.faces:
        if f.material_index != 0:
            continue
        for loop in f.loops:
            co = loop.vert.co
            loop[uv_layer].uv = (0.5 + co.x * inv_d, 0.5 - co.y * inv_d)

    return kit.finalize_mesh_object(
        name,
        bm,
        ["mat_water_basin"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
    )


def _build_water_jet(idx: int, ang: float) -> bpy.types.Object:
    bm = bmesh.new()
    nrm = Vector((math.cos(ang), math.sin(ang), 0.0))
    steps = 24
    pts = []
    radii = []
    for k in range(steps + 1):
        s = k / float(steps)
        # Spout (s=0: r=0.96, z=1.60) -> WaterSurface_Main (y=0.56 at r≈1.55) -> basin submerge (s=1: r=1.562, z=0.50)
        r = 0.96 + (1.562 - 0.96) * s
        z = (1.0 - s) * (1.0 - s) * 1.60 + 2.0 * s * (1.0 - s) * 1.88 + s * s * 0.50
        pts.append(nrm * r + Vector((0.0, 0.0, z)))

        r_base = 0.046 - 0.014 * s + 0.014 * s * s
        env = min(1.0, s / 0.12) * (1.0 - min(1.0, max(0.0, (s - 0.88) / 0.08)))
        rad = r_base * (1.0 + 0.22 * env * math.sin(s * 22.0 + idx * 1.9))
        radii.append(rad)

    # Sweep basin->spout with flip_v=True so Blender UVMap has V=1.0 at basin and V=0.0 at spout;
    # Blender's glTF exporter flips V_gltf = 1.0 - V_blender -> TEXCOORD_0.y = 1.0 at spout, 0.0 at basin.
    kit.add_bm_tube(
        bm,
        list(reversed(pts)),
        list(reversed(radii)),
        segments=12,
        mat_idx=0,
        cap_start=True,
        cap_end=True,
        smooth=True,
        uv_mode="normalized",
        flip_v=True,
        vcol_rgb=(1.0, 1.0, 1.0),
    )

    # Flared aerated splash skirt (s=0.92..1.00, r_skirt=0.048->0.145m at z=0.590..0.562m) landing at (±1.55, 0)/(0, ±1.55)
    tmp_skirt = bmesh.new()
    skirt_uv = tmp_skirt.loops.layers.uv.new("UVMap")
    skirt_col = kit.ensure_vcol_layer(tmp_skirt, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    skirt_secs = 18
    skirt_center = nrm * 1.55
    skirt_rings_spec = (
        (0.048, 0.590, 0.92),  # t=0 (s=0.92): V_blender=0.92 -> V_gltf=0.08
        (0.092, 0.573, 0.96),  # t=0.5 (s=0.96): V_blender=0.96 -> V_gltf=0.04
        (0.145, 0.562, 1.00),  # t=1.0 (s=1.00): V_blender=1.00 -> V_gltf=0.00
    )
    skirt_rings = []
    for r_sk, z_sk, _v_bl in skirt_rings_spec:
        ring = []
        for s_i in range(skirt_secs):
            th = (2.0 * math.pi * s_i) / skirt_secs
            wave = 1.0 + (0.12 if r_sk > 0.06 else 0.03) * math.sin(th * 6.0 + idx * 1.7)
            rr = r_sk * wave
            ring.append(tmp_skirt.verts.new((
                skirt_center.x + rr * math.cos(th),
                skirt_center.y + rr * math.sin(th),
                z_sk,
            )))
        skirt_rings.append(ring)

    for ir in range(len(skirt_rings) - 1):
        r0, r1 = skirt_rings[ir], skirt_rings[ir + 1]
        v0_bl = skirt_rings_spec[ir][2]
        v1_bl = skirt_rings_spec[ir + 1][2]
        for s_i in range(skirt_secs):
            sn = (s_i + 1) % skirt_secs
            f = tmp_skirt.faces.new([r0[s_i], r1[s_i], r1[sn], r0[sn]])
            f.smooth = True
            u0 = s_i / float(skirt_secs)
            u1 = (s_i + 1) / float(skirt_secs)
            uvs = [(u0, v0_bl), (u0, v1_bl), (u1, v1_bl), (u1, v0_bl)]
            for loop, uv in zip(f.loops, uvs):
                loop[skirt_uv].uv = uv
                loop[skirt_col] = (1.0, 1.0, 1.0, 1.0)
    kit.merge_tmp_bm(bm, tmp_skirt, mat_idx=0, preserve_uv=True)
    return kit.finalize_mesh_object(
        f"WaterJet_{idx}",
        bm,
        ["mat_water_jet"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
    )


def main() -> None:
    kit.reset_scene()
    objs = [
        _build_fountain_stone(),
        _build_fountain_brass(),
        _build_water_disc("WaterSurface_Main", radius=2.12, height_z=0.56, radial_rings=10, sectors=32),
        _build_water_disc("WaterSurface_Upper", radius=0.80, height_z=1.68, radial_rings=4, sectors=24),
    ]
    for idx, ang in enumerate((0.0, math.pi * 0.5, math.pi, math.pi * 1.5)):
        objs.append(_build_water_jet(idx, ang))

    kit.export_glb(objs, "astrolabe_fountain_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
