"""Stage 2 Layer 2C: Build Clean Harbor, Market & Vista Kits (Blender 4.5.11 LTS).

Outputs into game-client/assets/models/env/maro-clean/ (plain glTF 2.0, <= 3.00 MiB, min_y=0.000m):
  - maro_quay_railing.glb       (4.0m modular timber-and-ashlar harbor railing w/ X-bracing & rope)
  - maro_wooden_dock.glb        (4.0m W x 6.2m D heavy oak pier: pilings min_y=0, deck top y=3.60m,
                                 integrated 5-step stair up to y=4.80m quay, bollards, iron straps, rope)
  - maro_sailboat_clean.glb     (6.8m L x 2.3m W x 6.6m H clinker oak sailboat, keel min_y=0.000m,
                                 waterline draft 0.38m, billowing canvas sail, brass lantern, pennant)
  - maro_windmill_clean.glb     (13.5m H stylized hillside windmill w/ 0.00..1.40m stone foundation skirt,
                                 timber balcony, royal-indigo conical roof & 4 lattice canvas sails)
  - maro_distant_hills.glb      (smooth outer rolling hills r~128..310m + distant stone aqueduct & woodland,
                                 <= 2.00 MiB, min_y=0.000m)
  - maro_fallen_petals.glb      (thin ground-hugging sakura petal scatter, y <= 0.03m, min_y=0.000m)
  - maro_lilypad_cluster.glb    (notched emerald lilypads & lotus blossoms, y <= 0.06m, min_y=0.000m)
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
import build_clean_landform as bcl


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
    bevel: float = 0.014,
    mat_idx: int = 0,
    rot_euler_b: tuple[float, float, float] = (0.0, 0.0, 0.0),
    vcol_rgb: tuple[float, float, float] | None = None,
    part_idx: int | None = None,
    min_mul: float = 0.90,
    max_mul: float = 1.05,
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


def _beam_between_g(
    bm: bmesh.types.BMesh,
    p0_g: Vector,
    p1_g: Vector,
    width: float,
    depth: float,
    bevel: float = 0.008,
    mat_idx: int = 0,
    part_idx: int | None = None,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    p0_b = kit.g2b(p0_g.x, p0_g.y, p0_g.z)
    p1_b = kit.g2b(p1_g.x, p1_g.y, p1_g.z)
    delta = p1_b - p0_b
    length = delta.length
    if length < 1e-4:
        return
    mid = 0.5 * (p0_b + p1_b)
    quat = Vector((0.0, 1.0, 0.0)).rotation_difference(delta.normalized())
    rot_e = quat.to_euler("XYZ")
    tmp = bmesh.new()
    kit.add_bm_box_beveled(
        tmp, Vector((0.0, 0.0, 0.0)), (width, length, depth),
        bevel=bevel, mat_idx=0, rot_euler_b=(0.0, 0.0, 0.0), vcol_rgb=vcol_rgb,
    )
    if part_idx is not None:
        kit.mul_bm_vcol_by_part(tmp, part_idx, min_mul=0.90, max_mul=1.05, warm_shift=0.024)
    bmesh.ops.transform(tmp, matrix=Euler(rot_e, "XYZ").to_matrix().to_4x4(), verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=mid, verts=tmp.verts)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def _add_coiled_rope(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    r_inner: float,
    turns: int,
    tube_r: float,
    mat_idx: int,
    vcol_rgb: tuple[float, float, float] = (0.85, 0.73, 0.52),
) -> None:
    pts: list[Vector] = []
    segs_per_turn = 14
    total_pts = turns * segs_per_turn + 1
    for i in range(total_pts):
        t = i / float(segs_per_turn)
        ang = t * 2.0 * math.pi
        rad = r_inner + t * tube_r * 2.05
        gx = center_g.x + rad * math.cos(ang)
        gz = center_g.z + rad * math.sin(ang)
        gy = center_g.y + tube_r + 0.005 * math.sin(ang * 2.0)
        pts.append(kit.g2b(gx, gy, gz))
    kit.add_bm_tube(bm, pts, [tube_r] * len(pts), segments=6, mat_idx=mat_idx, smooth=True, vcol_rgb=vcol_rgb)


def _add_draped_rope(
    bm: bmesh.types.BMesh,
    p0_g: Vector,
    p1_g: Vector,
    sag: float,
    tube_r: float,
    mat_idx: int,
    vcol_rgb: tuple[float, float, float] = (0.85, 0.73, 0.52),
) -> None:
    pts: list[Vector] = []
    for k in range(11):
        t = k / 10.0
        p = p0_g.lerp(p1_g, t)
        p.y -= sag * math.sin(t * math.pi)
        pts.append(kit.g2b(p.x, p.y, p.z))
    kit.add_bm_tube(bm, pts, [tube_r] * len(pts), segments=6, mat_idx=mat_idx, smooth=True, vcol_rgb=vcol_rgb)


# ---------------------------------------------------------------------------
# 1. maro_quay_railing.glb (4.0m modular harbor balustrade w/ X-bracing)
# ---------------------------------------------------------------------------
def build_quay_railing() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # Materials: 0=mat_ashlar, 1=mat_oak_timber, 2=mat_wrought_iron, 3=mat_brass, 4=mat_fabric_cream
    post_xs = (-1.86, 0.00, 1.86)

    for idx_p, px in enumerate(post_xs):
        # Ashlar stone base shoe (min_y = 0.000)
        _box_g(bm, px - 0.16, px + 0.16, 0.00, 0.22, -0.16, 0.16, bevel=0.018, mat_idx=0, part_idx=1 + idx_p)
        _box_g(bm, px - 0.14, px + 0.14, 0.20, 0.28, -0.14, 0.14, bevel=0.012, mat_idx=0, part_idx=10 + idx_p)
        # Beveled oak timber post + beveled cap
        _box_g(bm, px - 0.105, px + 0.105, 0.26, 0.95, -0.105, 0.105, bevel=0.016, mat_idx=1, part_idx=20 + idx_p)
        _box_g(bm, px - 0.13, px + 0.13, 0.94, 1.00, -0.13, 0.13, bevel=0.014, mat_idx=1, part_idx=30 + idx_p)
        # Iron post collar band & brass cap stud
        _box_g(bm, px - 0.114, px + 0.114, 0.80, 0.84, -0.114, 0.114, bevel=0.006, mat_idx=2)
        kit.add_bm_lathe(
            bm, [(0.055, 1.00), (0.048, 1.03), (0.012, 1.06)],
            segments=8, center_b=kit.g2b(px, 0.0, 0.0), mat_idx=3, smooth=True,
        )

    # Top rail (y=0.84..0.93) & lower rail (y=0.22..0.29) spanning full 4.00m module
    _box_g(bm, -2.00, 2.00, 0.84, 0.93, -0.075, 0.075, bevel=0.014, mat_idx=1, part_idx=40)
    _box_g(bm, -2.00, 2.00, 0.22, 0.29, -0.062, 0.062, bevel=0.010, mat_idx=1, part_idx=41)

    # Diagonal X-bracing in each bay [-1.86..0.00] and [0.00..+1.86]
    for b_idx, (x_a, x_b) in enumerate(((-1.82, -0.04), (0.04, 1.82))):
        _beam_between_g(bm, Vector((x_a, 0.28, 0.0)), Vector((x_b, 0.84, 0.0)), 0.072, 0.068, bevel=0.008, mat_idx=1, part_idx=50 + b_idx * 2)
        _beam_between_g(bm, Vector((x_a, 0.84, 0.0)), Vector((x_b, 0.28, 0.0)), 0.072, 0.068, bevel=0.008, mat_idx=1, part_idx=51 + b_idx * 2)
        cx_mid = 0.5 * (x_a + x_b)
        _box_g(bm, cx_mid - 0.07, cx_mid + 0.07, 0.51, 0.61, -0.045, 0.045, bevel=0.008, mat_idx=2)
        _box_g(bm, cx_mid - 0.025, cx_mid + 0.025, 0.545, 0.575, -0.055, 0.055, bevel=0.004, mat_idx=3)

    # Draped mooring hemp rope on east bay + coiled rope loop on post
    _add_draped_rope(bm, Vector((0.08, 0.85, 0.08)), Vector((1.78, 0.85, 0.08)), sag=0.16, tube_r=0.018, mat_idx=4)
    _add_coiled_rope(bm, Vector((1.86, 0.22, 0.0)), r_inner=0.135, turns=2, tube_r=0.017, mat_idx=4)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.16)
    obj = kit.finalize_mesh_object(
        "MaroQuayRailing",
        bm,
        ["mat_ashlar", "mat_oak_timber", "mat_wrought_iron", "mat_brass", "mat_fabric_cream"],
        smooth_sharp_angle_deg=40.0,
        box_uv_scale=1.5,
        ground_ao_height=0.14,
        ground_ao_z=0.0,
        ground_ao_min=0.64,
    )
    kit.export_glb([obj], "maro_quay_railing.glb", expected_min_y=0.0, min_y_tol=0.01)


# ---------------------------------------------------------------------------
# 2. maro_wooden_dock.glb (4.0m W x 6.2m D heavy oak pier + 5-step quay stair)
# ---------------------------------------------------------------------------
def build_wooden_dock() -> None:
    """Piling base min_y=0.000m; placed at y=-2.35m on riverbed -> deck top at y=+1.25m, 5-step stair up to y=+2.45m."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    # Materials: 0=mat_oak_timber, 1=mat_wrought_iron, 2=mat_brass, 3=mat_fabric_cream

    # Main pier deck footprint: X in [-2.00, 2.00], Z in [-1.10, +3.10] (local deck top y = 3.60m)
    # Integrated 5-step timber landing stair: Z in [-3.10, -1.10], rising local y=3.60 -> 4.80m
    deck_y = 3.60
    plank_thick = 0.08

    # 8 heavy round oak pilings extending down to local y=0.000m
    piling_specs = [
        (-1.82, 2.90, 4.55, True),
        (1.82, 2.90, 4.55, True),
        (-1.82, 0.90, 4.42, True),
        (1.82, 0.90, 4.42, True),
        (-1.82, -1.02, 4.55, True),
        (1.82, -1.02, 4.55, True),
        (-0.65, 2.80, 3.46, False),
        (0.65, 2.80, 3.46, False),
        (-0.65, 0.40, 3.46, False),
        (0.65, 0.40, 3.46, False),
        (-1.42, -2.92, 5.68, True),
        (1.42, -2.92, 5.68, True),
    ]
    for idx_p, (px, pz, top_y, is_bollard) in enumerate(piling_specs):
        r_bot = 0.18 if is_bollard else 0.15
        r_top = 0.155 if is_bollard else 0.135
        prof = [(r_bot, 0.00), (r_bot * 0.96, 2.40), (r_top, top_y - 0.04), (r_top * 0.85, top_y)]
        cb = kit.g2b(px, 0.0, pz)
        tmp_pl = bmesh.new()
        kit.add_bm_lathe(tmp_pl, prof, segments=8, center_b=(cb.x, cb.y, 0.0), mat_idx=0, smooth=True)
        kit.mul_bm_vcol_by_part(tmp_pl, 10 + idx_p, min_mul=0.84, max_mul=1.02, warm_shift=0.025)
        kit.merge_tmp_bm(bm, tmp_pl, mat_idx=0)
        if is_bollard:
            band_y = top_y - 0.24
            kit.add_bm_lathe(
                bm, [(r_top * 1.03, band_y - 0.03), (r_top * 1.05, band_y), (r_top * 1.03, band_y + 0.03)],
                segments=8, center_b=(cb.x, cb.y, 0.0), mat_idx=1, cap_bottom=False, cap_top=False, smooth=True,
            )
            kit.add_bm_lathe(
                bm, [(r_top * 0.84, top_y), (r_top * 0.60, top_y + 0.035), (0.015, top_y + 0.055)],
                segments=8, center_b=(cb.x, cb.y, 0.0), mat_idx=2, cap_bottom=False, cap_top=True, smooth=True,
            )

    # Heavy longitudinal stringers & cross-girders under pier deck (y = 3.24..3.52m)
    for sx in (-1.78, -0.65, 0.65, 1.78):
        _box_g(bm, sx - 0.10, sx + 0.10, 3.26, 3.52, -1.10, 3.05, bevel=0.012, mat_idx=0, part_idx=30)
    for gz in (-0.98, 0.40, 1.65, 2.86):
        _box_g(bm, -1.96, 1.96, 3.18, 3.44, gz - 0.11, gz + 0.11, bevel=0.012, mat_idx=0, part_idx=35)
        # Iron corner strap plates
        for sx in (-1.82, 1.82):
            _box_g(bm, sx - 0.13, sx + 0.13, 3.24, 3.48, gz - 0.13, gz + 0.13, bevel=0.004, mat_idx=1)

    # Individual beveled oak deck planks (Z in [-1.10..+3.10], top at y=3.60m)
    n_planks = 15
    z_start, z_end = -1.08, 3.08
    dz = (z_end - z_start) / n_planks
    for i in range(n_planks):
        za = z_start + i * dz + 0.008
        zb = z_start + (i + 1) * dz - 0.008
        dy = 0.004 * math.sin(i * 1.9)
        _box_g(bm, -2.00, 2.00, deck_y - plank_thick, deck_y + dy, za, zb, bevel=0.010, mat_idx=0, part_idx=50 + i)

    # Edge curbrail trim along sides of pier deck
    for sx in (-1.94, 1.94):
        _box_g(bm, sx - 0.06, sx + 0.06, deck_y, deck_y + 0.09, -1.06, 3.08, bevel=0.010, mat_idx=0, part_idx=80)

    # Integrated 5-step timber landing stair (Z in [-3.10, -1.10], rising y=3.60 -> 4.80m)
    # 5 steps + top quay landing apron at y=4.80m (riser = 0.20m)
    n_steps = 5
    for s in range(n_steps):
        y_top = deck_y + (s + 1) * 0.20  # 3.80, 4.00, 4.20, 4.40, 4.60
        zf = -1.10 - s * 0.34
        zb = zf - 0.36
        _box_g(bm, -1.32, 1.32, y_top - 0.14, y_top, zb, zf + 0.03, bevel=0.012, mat_idx=0, part_idx=90 + s)
    # Top quay connection landing (y=4.62..4.80, z=-3.10..-2.74)
    _box_g(bm, -1.48, 1.48, 4.56, 4.80, -3.10, -2.72, bevel=0.014, mat_idx=0, part_idx=98)

    # Sloped heavy stair stringers & handrail ropes flanking the 5-step stair
    for side_idx, sx in enumerate((-1.42, 1.42)):
        _beam_between_g(
            bm, Vector((sx, 3.52, -1.04)), Vector((sx, 4.74, -2.96)),
            0.16, 0.26, bevel=0.012, mat_idx=0, part_idx=100 + side_idx,
        )
        _add_draped_rope(
            bm, Vector((sx, 4.44, -1.02)), Vector((sx, 5.52, -2.92)),
            sag=0.12, tube_r=0.020, mat_idx=3,
        )

    # Draped side mooring ropes & coiled rope on outer deck
    _add_draped_rope(bm, Vector((-1.82, 4.26, -1.02)), Vector((-1.82, 4.20, 0.90)), sag=0.18, tube_r=0.018, mat_idx=3)
    _add_draped_rope(bm, Vector((-1.82, 4.20, 0.90)), Vector((-1.82, 4.28, 2.90)), sag=0.18, tube_r=0.018, mat_idx=3)
    _add_draped_rope(bm, Vector((1.82, 4.26, -1.02)), Vector((1.82, 4.20, 0.90)), sag=0.18, tube_r=0.018, mat_idx=3)
    _add_coiled_rope(bm, Vector((1.35, deck_y, 2.45)), r_inner=0.14, turns=3, tube_r=0.020, mat_idx=3)
    _add_coiled_rope(bm, Vector((-1.38, deck_y, 2.55)), r_inner=0.11, turns=2, tube_r=0.018, mat_idx=3)

    # Brass mooring rings on outer corner bollards
    for bx, bz in ((-1.66, 2.90), (1.66, 2.90)):
        kit.add_bm_ring_beveled(
            bm, 0.085, 0.062, 0.022, bevel=0.004, segments=12,
            center_b=kit.g2b(bx, 4.05, bz),
            rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "Y"),
            mat_idx=2,
        )

    # Working harbor cargo neatly along outer pier flank (barrels + trade crates, central walk clear!)
    for idx_b, (bx, bz, bh, br) in enumerate(((-1.32, 0.45, 0.78, 0.28), (-1.42, 1.05, 0.72, 0.25))):
        cb = kit.g2b(bx, deck_y, bz)
        b_prof = [(br * 0.86, 0.0), (br, bh * 0.38), (br, bh * 0.62), (br * 0.86, bh)]
        kit.add_bm_lathe(bm, b_prof, segments=10, center_b=(cb.x, cb.y, cb.z), mat_idx=0, smooth=True, vcol_rgb=(0.92, 0.84, 0.74))
        for hy in (bh * 0.22, bh * 0.78):
            kit.add_bm_lathe(
                bm, [(br * 0.99, hy - 0.025), (br * 1.02, hy), (br * 0.99, hy + 0.025)],
                segments=10, center_b=(cb.x, cb.y, cb.z), mat_idx=1, cap_bottom=False, cap_top=False, smooth=True,
            )
    # Strapped oak cargo crate + burlap sack on east deck flank
    _box_g(bm, 1.04, 1.66, deck_y, deck_y + 0.56, 0.72, 1.34, bevel=0.016, mat_idx=0, part_idx=115)
    _box_g(bm, 1.02, 1.68, deck_y + 0.18, deck_y + 0.24, 0.70, 1.36, bevel=0.004, mat_idx=1)
    _box_g(bm, 1.12, 1.56, deck_y + 0.56, deck_y + 0.96, 0.82, 1.24, bevel=0.014, mat_idx=0, rot_euler_b=(0.0, 0.0, 0.28), part_idx=116)
    _box_g(bm, 1.06, 1.58, deck_y, deck_y + 0.34, 1.46, 1.88, bevel=0.060, mat_idx=3, vcol_rgb=(0.88, 0.80, 0.66))

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.16)
    obj = kit.finalize_mesh_object(
        "MaroWoodenDock",
        bm,
        ["mat_oak_timber", "mat_wrought_iron", "mat_brass", "mat_fabric_cream"],
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=1.5,
        ground_ao_height=0.35,
        ground_ao_z=0.0,
        ground_ao_min=0.65,
    )
    kit.export_glb([obj], "maro_wooden_dock.glb", expected_min_y=0.0, min_y_tol=0.01)


# ---------------------------------------------------------------------------
# 3. maro_sailboat_clean.glb (6.8m L x 2.3m W x 6.6m H; keel min_y=0, draft=0.38m)
# ---------------------------------------------------------------------------
def build_sailboat_clean() -> None:
    """Keel bottom min_y=0.000m, waterline draft=0.38m (place at Y=-0.38m on Y=0.00m river)."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    uv0_main = bm.loops.layers.uv.new("UVMap")
    # Materials:
    # 0=mat_oak_timber, 1=mat_wrought_iron, 2=mat_brass, 3=mat_fabric_sail (preserve UV),
    # 4=mat_maro_banner (preserve UV), 5=mat_fabric_cream, 6=mat_lantern_glass, 7=mat_ember_flame

    # Hull stations along Z (-3.25 stern -> +3.40 bow): (z, half_beam, keel_y, chine_y, gunwale_y)
    stations = [
        (-3.25, 0.56, 0.24, 0.62, 1.24),
        (-2.60, 0.84, 0.14, 0.46, 1.16),
        (-1.60, 1.04, 0.06, 0.34, 1.08),
        (-0.40, 1.14, 0.02, 0.28, 1.04),
        (0.80,  1.06, 0.04, 0.32, 1.08),
        (1.85,  0.80, 0.12, 0.44, 1.18),
        (2.70,  0.40, 0.24, 0.62, 1.32),
        (3.40,  0.03, 0.48, 0.90, 1.48),
    ]

    # Build curved clinker oak hull shell (outer + inner thickness)
    tmp_hull = bmesh.new()
    col_h = kit.ensure_vcol_layer(tmp_hull, default=(0.95, 0.91, 0.84, 1.0))
    n_prof = 9  # port gunwale -> port chine -> keel -> stbd chine -> stbd gunwale
    hull_rings = []
    for st_idx, (gz, hb, ky, cy, gy) in enumerate(stations):
        deck_y = gy - 0.20
        ring_pts = [
            (-hb * 0.96, gy, gz),
            (-hb,        0.5 * (cy + gy), gz),
            (-hb * 0.82, cy, gz),
            (-hb * 0.36, 0.5 * (ky + cy), gz),
            (0.0,        ky, gz),
            (hb * 0.36,  0.5 * (ky + cy), gz),
            (hb * 0.82,  cy, gz),
            (hb,         0.5 * (cy + gy), gz),
            (hb * 0.96,  gy, gz),
        ]
        hull_rings.append([tmp_hull.verts.new(kit.g2b(x, y, z)) for (x, y, z) in ring_pts])

    for i in range(len(hull_rings) - 1):
        r0, r1 = hull_rings[i], hull_rings[i + 1]
        for j in range(n_prof - 1):
            f = tmp_hull.faces.new([r0[j], r1[j], r1[j + 1], r0[j + 1]])
            f.smooth = True
            # Warm honey-cedar oak hull VCOL (0.84..0.96) so boats stay luminous on turquoise water
            y_avg = 0.25 * (r0[j].co.z + r1[j].co.z + r1[j + 1].co.z + r0[j + 1].co.z)
            wet = 0.90 if y_avg < 0.42 else (0.94 + 0.04 * ((j % 2) * 2 - 1) * 0.5)
            for loop in f.loops:
                loop[col_h] = (wet, wet * 0.97, wet * 0.91, 1.0)

    # Stern transom & inner hull wall/bulwark cap
    transom_r = hull_rings[0]
    tmp_hull.faces.new(transom_r[:]).smooth = False
    # Inner deck surface (stations 0..6)
    deck_rings = []
    for gz, hb, ky, cy, gy in stations:
        dy = gy - 0.22
        pts_d = [(-hb * 0.90, dy, gz), (0.0, dy + 0.025, gz), (hb * 0.90, dy, gz)]
        deck_rings.append([tmp_hull.verts.new(kit.g2b(x, y, z)) for (x, y, z) in pts_d])
    for i in range(len(deck_rings) - 1):
        r0, r1 = deck_rings[i], deck_rings[i + 1]
        for j in range(2):
            fd = tmp_hull.faces.new([r0[j], r0[j + 1], r1[j + 1], r1[j]])
            fd.smooth = False
            shade = 0.96 if i % 2 == 0 else 0.91
            for loop in fd.loops:
                loop[col_h] = (shade, shade * 0.98, shade * 0.94, 1.0)
    # Bulwark inner walls & gunwale rails
    for i in range(len(stations) - 1):
        # Port inner wall + gunwale cap
        f_pi = tmp_hull.faces.new([hull_rings[i][0], deck_rings[i][0], deck_rings[i + 1][0], hull_rings[i + 1][0]])
        f_si = tmp_hull.faces.new([deck_rings[i][2], hull_rings[i][8], hull_rings[i + 1][8], deck_rings[i + 1][2]])
        for f in (f_pi, f_si):
            f.smooth = True
            for loop in f.loops:
                loop[col_h] = (0.92, 0.89, 0.83, 1.0)

    kit.merge_tmp_bm(bm, tmp_hull, mat_idx=0)

    # Keel timber & bowsprit (min_y = 0.000m!)
    _box_g(bm, -0.075, 0.075, 0.00, 0.18, -3.15, 2.75, bevel=0.014, mat_idx=0, vcol_rgb=(0.88, 0.84, 0.78))
    _beam_between_g(bm, Vector((0.0, 1.46, 3.20)), Vector((0.0, 1.88, 4.45)), 0.10, 0.10, bevel=0.010, mat_idx=0, part_idx=12)
    # Rudder & wooden tiller at stern
    _box_g(bm, -0.04, 0.04, 0.14, 1.28, -3.54, -3.22, bevel=0.008, mat_idx=0, part_idx=14)
    _beam_between_g(bm, Vector((0.0, 1.24, -3.35)), Vector((0.0, 1.28, -2.42)), 0.06, 0.06, bevel=0.006, mat_idx=0, part_idx=15)

    # Brass gunwale trim ribs & iron keel bands
    for gz in (-2.4, -0.8, 0.8, 2.2):
        idx_s = min(range(len(stations)), key=lambda k: abs(stations[k][0] - gz))
        hb = stations[idx_s][1]
        gy = stations[idx_s][4]
        for sx in (-1.0, 1.0):
            _box_g(bm, sx * hb * 0.94 - 0.04, sx * hb * 0.94 + 0.04, gy - 0.04, gy + 0.04, gz - 0.08, gz + 0.08, bevel=0.006, mat_idx=2)

    # Deck cargo: 2 coopered oak barrels + wooden crate + coiled rope
    for b_idx, (bx, by, bz) in enumerate(((-0.46, 0.86, -1.15), (0.48, 0.87, -0.95))):
        cb = kit.g2b(bx, by, bz)
        b_prof = [(0.19, 0.00), (0.225, 0.28), (0.195, 0.58), (0.165, 0.58), (0.015, 0.55)]
        kit.add_bm_lathe(bm, b_prof, segments=8, center_b=(cb.x, cb.y, cb.z), mat_idx=0, smooth=True, vcol_rgb=(0.94, 0.90, 0.84))
        for hy in (0.14, 0.44):
            kit.add_bm_lathe(
                bm, [(0.212, hy - 0.018), (0.224, hy), (0.212, hy + 0.018)],
                segments=8, center_b=(cb.x, cb.y, cb.z), mat_idx=1, cap_bottom=False, cap_top=False, smooth=True,
            )
    _box_g(bm, -0.58, 0.02, 0.88, 1.32, 0.85, 1.45, bevel=0.014, mat_idx=0, part_idx=25)
    _add_coiled_rope(bm, Vector((0.42, 0.92, 1.55)), r_inner=0.12, turns=3, tube_r=0.018, mat_idx=5)

    # Brass stern post lantern (glowing amber core)
    lx, ly, lz = 0.0, 1.24, -3.16
    _box_g(bm, lx - 0.045, lx + 0.045, ly, ly + 0.68, lz - 0.045, lz + 0.045, bevel=0.008, mat_idx=0, part_idx=30)
    kit.add_bm_lathe(bm, [(0.05, ly + 0.68), (0.12, ly + 0.72), (0.13, ly + 0.76)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=2, smooth=False)
    kit.add_bm_lathe(bm, [(0.11, ly + 0.76), (0.125, ly + 0.96), (0.09, ly + 1.00)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=6, smooth=False)
    kit.add_bm_lathe(bm, [(0.015, ly + 0.80), (0.055, ly + 0.85), (0.01, ly + 0.93)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=7, smooth=True)
    kit.add_bm_lathe(bm, [(0.15, ly + 0.98), (0.08, ly + 1.07), (0.01, ly + 1.14)], segments=6, center_b=kit.g2b(lx, 0.0, lz), mat_idx=2, smooth=False)

    # Central tapered mast + yardarm + boom + rigging stays
    mast_z = 0.25
    kit.add_bm_lathe(
        bm, [(0.105, 0.82), (0.092, 2.40), (0.072, 4.60), (0.052, 6.28), (0.015, 6.55)],
        segments=8, center_b=kit.g2b(0.0, 0.0, mast_z), mat_idx=0, smooth=True, vcol_rgb=(0.94, 0.90, 0.84),
    )
    kit.add_bm_lathe(
        bm, [(0.068, 6.26), (0.085, 6.32), (0.025, 6.60)],
        segments=8, center_b=kit.g2b(0.0, 0.0, mast_z), mat_idx=2, smooth=True,
    )
    # Yardarm & lower boom
    _beam_between_g(bm, Vector((-1.62, 5.10, mast_z + 0.09)), Vector((1.62, 5.10, mast_z + 0.09)), 0.085, 0.085, bevel=0.008, mat_idx=0, part_idx=40)
    _beam_between_g(bm, Vector((-1.48, 1.92, mast_z + 0.09)), Vector((1.48, 1.92, mast_z + 0.09)), 0.075, 0.075, bevel=0.008, mat_idx=0, part_idx=41)
    # Rigging stays
    for sx in (-1.04, 1.04):
        kit.add_bm_tube(bm, [kit.g2b(sx * 0.98, 1.08, -0.20), kit.g2b(0.0, 5.85, mast_z)], [0.011, 0.010], segments=4, mat_idx=5, smooth=True, vcol_rgb=(0.76, 0.68, 0.54))
    kit.add_bm_tube(bm, [kit.g2b(0.0, 1.85, 4.35), kit.g2b(0.0, 6.15, mast_z)], [0.012, 0.010], segments=4, mat_idx=5, smooth=True, vcol_rgb=(0.76, 0.68, 0.54))
    kit.add_bm_tube(bm, [kit.g2b(0.0, 1.24, -3.15), kit.g2b(0.0, 6.15, mast_z)], [0.012, 0.010], segments=4, mat_idx=5, smooth=True, vcol_rgb=(0.76, 0.68, 0.54))

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.08)
    kit.apply_world_box_uv(bm, scale_m=1.5)

    # Billowing canvas mainsail (mat_idx=3 mat_fabric_sail, preserve UV)
    # v_uv: 0.0 at bottom hem (v=0..0.18 in image is bottom navy/gold stripe) -> 1.0 at top yardarm
    # Wait: in glTF/Godot UV (0,0) is top-left! In make_sail_prior(), stripe is at y=824..934 (near bottom of image, v ~ 0.85..0.91).
    # So map top yardarm to v=0.0 and bottom hem to v=1.0!
    sail_bm = bmesh.new()
    uv_s = sail_bm.loops.layers.uv.new("UVMap")
    col_s = kit.ensure_vcol_layer(sail_bm, default=(1.0, 1.0, 1.0, 1.0))
    nx, ny = 14, 14
    sf, sb = [[None] * (ny + 1) for _ in range(nx + 1)], [[None] * (ny + 1) for _ in range(nx + 1)]
    uv_grid = [[(0.0, 0.0)] * (ny + 1) for _ in range(nx + 1)]
    sh_grid = [[1.0] * (ny + 1) for _ in range(nx + 1)]
    thick = 0.014
    for i in range(nx + 1):
        u = i / float(nx)
        for j in range(ny + 1):
            t_up = j / float(ny)  # 0=bottom boom, 1=top yardarm
            half_w = 1.40 + 0.14 * t_up
            gx = (-1.0 + 2.0 * u) * half_w
            gy = 1.96 + t_up * 3.10
            belly = 0.52 * math.sin(t_up * math.pi) * math.sin(u * math.pi)
            ripple = 0.025 * math.sin(u * math.pi * 4.0) * (1.0 - t_up * 0.5)
            gz = mast_z + 0.12 + belly + ripple
            sf[i][j] = sail_bm.verts.new(kit.g2b(gx, gy, gz + thick * 0.5))
            sb[i][j] = sail_bm.verts.new(kit.g2b(gx, gy, gz - thick * 0.5))
            uv_grid[i][j] = (u, 1.0 - t_up)
            sh_grid[i][j] = 0.88 + 0.12 * math.sin(t_up * math.pi) * (0.7 + 0.3 * math.sin(u * math.pi))

    for i in range(nx):
        for j in range(ny):
            f1 = sail_bm.faces.new([sf[i][j], sf[i + 1][j], sf[i + 1][j + 1], sf[i][j + 1]])
            f2 = sail_bm.faces.new([sb[i + 1][j], sb[i][j], sb[i][j + 1], sb[i + 1][j + 1]])
            for f, mul in ((f1, 1.0), (f2, 0.92)):
                f.smooth = True
                pts_idx = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)] if mul == 1.0 else [(i + 1, j), (i, j), (i, j + 1), (i + 1, j + 1)]
                for loop, (ii, jj) in zip(f.loops, pts_idx):
                    loop[uv_s].uv = uv_grid[ii][jj]
                    sh = sh_grid[ii][jj] * mul
                    loop[col_s] = (sh, sh * 0.99, sh * 0.97, 1.0)
    for i in range(nx):
        sail_bm.faces.new([sb[i][0], sb[i + 1][0], sf[i + 1][0], sf[i][0]])
        sail_bm.faces.new([sf[i][ny], sf[i + 1][ny], sb[i + 1][ny], sb[i][ny]])
    for j in range(ny):
        sail_bm.faces.new([sb[0][j], sf[0][j], sf[0][j + 1], sb[0][j + 1]])
        sail_bm.faces.new([sf[nx][j], sb[nx][j], sb[nx][j + 1], sf[nx][j + 1]])
    kit.merge_tmp_bm(bm, sail_bm, mat_idx=3, preserve_uv=True)

    # Royal-blue & gold Maro Bell masthead pennant (mat_idx=4 mat_maro_banner, preserve UV)
    pen_bm = bmesh.new()
    uv_p = pen_bm.loops.layers.uv.new("UVMap")
    col_p = kit.ensure_vcol_layer(pen_bm, default=(1.0, 1.0, 1.0, 1.0))
    pnx = 10
    p_top, p_bot = [[None] * 2 for _ in range(pnx + 1)], [[None] * 2 for _ in range(pnx + 1)]
    for i in range(pnx + 1):
        u = i / float(pnx)
        gz = mast_z - 0.06 - u * 1.15
        gx = 0.09 * math.sin(u * math.pi * 2.2)
        half_h = 0.22 * (1.0 - 0.72 * u)
        yc = 6.18 + 0.05 * math.sin(u * math.pi)
        for s_idx, sx_off in enumerate((-0.005, 0.005)):
            pass
        p_top[i][0] = pen_bm.verts.new(kit.g2b(gx + 0.004, yc + half_h, gz))
        p_top[i][1] = pen_bm.verts.new(kit.g2b(gx - 0.004, yc + half_h, gz))
        p_bot[i][0] = pen_bm.verts.new(kit.g2b(gx + 0.004, yc - half_h, gz))
        p_bot[i][1] = pen_bm.verts.new(kit.g2b(gx - 0.004, yc - half_h, gz))
    for i in range(pnx):
        u0, u1 = i / float(pnx), (i + 1) / float(pnx)
        f_r = pen_bm.faces.new([p_bot[i][0], p_bot[i + 1][0], p_top[i + 1][0], p_top[i][0]])
        f_l = pen_bm.faces.new([p_bot[i + 1][1], p_bot[i][1], p_top[i][1], p_top[i + 1][1]])
        for f in (f_r, f_l):
            f.smooth = True
            for loop, uv in zip(f.loops, [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]):
                loop[uv_p].uv = uv
                loop[col_p] = (1.0, 1.0, 1.0, 1.0)
    kit.merge_tmp_bm(bm, pen_bm, mat_idx=4, preserve_uv=True)

    obj = kit.finalize_mesh_object(
        "MaroSailboatClean",
        bm,
        [
            "mat_oak_timber", "mat_wrought_iron", "mat_brass", "mat_fabric_sail",
            "mat_maro_banner", "mat_fabric_cream", "mat_lantern_glass", "mat_ember_flame",
        ],
        smooth_sharp_angle_deg=44.0,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=None,
    )
    kit.export_glb([obj], "maro_sailboat_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


# ---------------------------------------------------------------------------
# 4. maro_windmill_clean.glb (~13.5m H, min_y=0.000m w/ 0..1.40m stone skirt)
# ---------------------------------------------------------------------------
def build_windmill_clean() -> None:
    """~13.5m H hillside windmill; 0.00..1.40m stone foundation skirt allows burying -0.60..-0.80m on slopes."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, default=(1.0, 1.0, 1.0, 1.0))
    uv0_main = bm.loops.layers.uv.new("UVMap")
    # Materials:
    # 0=mat_stone_plinth, 1=mat_plaster, 2=mat_oak_timber, 3=mat_roof_civic_indigo,
    # 4=mat_window_glow, 5=mat_brass, 6=mat_wrought_iron, 7=mat_fabric_sail (preserve UV)

    # 1. Battered stone foundation skirt (y=0.00..1.75m, min_y=0.000m)
    skirt_prof = [
        (3.38, 0.00), (3.34, 0.70), (3.12, 1.35), (2.94, 1.72), (2.76, 1.76),
    ]
    kit.add_bm_lathe(bm, skirt_prof, segments=12, mat_idx=0, smooth=False, vcol_rgb=(0.94, 0.92, 0.88))

    # 2. Tapered cream plaster body (y=1.72..8.90m, r=2.76 -> 2.02m)
    body_prof = [
        (2.76, 1.72), (2.54, 4.20), (2.28, 6.60), (2.06, 8.85), (1.92, 8.92),
    ]
    kit.add_bm_lathe(bm, body_prof, segments=12, mat_idx=1, smooth=True, vcol_rgb=(0.98, 0.96, 0.92))

    # 3. Exposed timber rings & vertical ribs + braces
    for ry, rr in ((1.78, 2.80), (4.25, 2.58), (6.50, 2.34), (8.72, 2.12)):
        kit.add_bm_lathe(
            bm, [(rr - 0.08, ry - 0.12), (rr + 0.06, ry - 0.10), (rr + 0.06, ry + 0.10), (rr - 0.08, ry + 0.12)],
            segments=12, mat_idx=2, cap_bottom=False, cap_top=False, smooth=False,
        )
    for k in range(6):
        ang = (2.0 * math.pi * k) / 6.0 + math.pi / 12.0
        ca, sa = math.cos(ang), math.sin(ang)
        _beam_between_g(
            bm, Vector((2.76 * ca, 1.75, 2.76 * sa)), Vector((2.08 * ca, 8.80, 2.08 * sa)),
            0.18, 0.18, bevel=0.012, mat_idx=2, part_idx=10 + k,
        )

    # 4. Cantilevered timber balcony gallery at y=6.35m
    bal_prof = [(2.28, 6.28), (3.08, 6.28), (3.08, 6.42), (2.28, 6.42)]
    kit.add_bm_lathe(bm, bal_prof, segments=12, mat_idx=2, smooth=False, vcol_rgb=(0.94, 0.90, 0.84))
    for k in range(12):
        ang = (2.0 * math.pi * k) / 12.0
        ca, sa = math.cos(ang), math.sin(ang)
        _box_g(bm, 2.98 * ca - 0.06, 2.98 * ca + 0.06, 6.42, 7.22, 2.98 * sa - 0.06, 2.98 * sa + 0.06, bevel=0.008, mat_idx=2, part_idx=30 + k)
        _beam_between_g(
            bm, Vector((2.32 * ca, 5.75, 2.32 * sa)), Vector((2.98 * ca, 6.30, 2.98 * sa)),
            0.11, 0.11, bevel=0.008, mat_idx=2, part_idx=50 + k,
        )
        ang_n = (2.0 * math.pi * (k + 1)) / 12.0
        _beam_between_g(
            bm, Vector((2.98 * ca, 7.18, 2.98 * sa)), Vector((2.98 * math.cos(ang_n), 7.18, 2.98 * math.sin(ang_n))),
            0.09, 0.09, bevel=0.008, mat_idx=2, part_idx=70 + k,
        )

    # 5. Recessed stone door (front +Z) + wrought-iron strap hinges & 4 warm glowing windows
    _box_g(bm, -0.78, 0.78, 1.35, 3.35, 2.48, 2.84, bevel=0.020, mat_idx=0, part_idx=90)
    _box_g(bm, -0.52, 0.52, 1.45, 3.05, 2.60, 2.86, bevel=0.012, mat_idx=2, part_idx=91)
    for hy_hinge in (1.75, 2.65):
        _box_g(bm, -0.48, 0.12, hy_hinge - 0.04, hy_hinge + 0.04, 2.83, 2.89, bevel=0.004, mat_idx=6)
    for bpx, bpz in ((2.98, 0.0), (-2.98, 0.0), (0.0, 2.98), (0.0, -2.98)):
        _box_g(bm, bpx - 0.072, bpx + 0.072, 6.62, 6.68, bpz - 0.072, bpz + 0.072, bevel=0.004, mat_idx=6)
    for ang_deg, wy in ((0.0, 4.95), (90.0, 4.95), (180.0, 4.95), (270.0, 4.95)):
        ang = math.radians(ang_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        wr = 2.44
        tmp_w = bmesh.new()
        # Window frame + warm glass pane
        kit.add_bm_box_beveled(tmp_w, kit.g2b(0.0, wy, 0.0), (0.82, 0.24, 1.06), bevel=0.014, mat_idx=0)
        kit.merge_tmp_bm(bm, bmesh.new(), mat_idx=2)
        bmesh.ops.transform(tmp_w, matrix=Matrix.Rotation(-ang, 4, "Z"), verts=tmp_w.verts)
        bmesh.ops.translate(tmp_w, vec=kit.g2b(wr * sa, 0.0, wr * ca), verts=tmp_w.verts)
        kit.merge_tmp_bm(bm, tmp_w, mat_idx=2)

        tmp_g = bmesh.new()
        kit.add_bm_box_beveled(tmp_g, kit.g2b(0.0, wy, 0.04), (0.60, 0.22, 0.82), bevel=0.004, mat_idx=0)
        bmesh.ops.transform(tmp_g, matrix=Matrix.Rotation(-ang, 4, "Z"), verts=tmp_g.verts)
        bmesh.ops.translate(tmp_g, vec=kit.g2b(wr * sa, 0.0, wr * ca), verts=tmp_g.verts)
        kit.merge_tmp_bm(bm, tmp_g, mat_idx=4)

    # 6. Flared conical royal-indigo slate roof (y=8.85..13.10m) + brass spire (13.50m)
    roof_prof = [
        (2.68, 8.75), (2.42, 9.25), (1.88, 10.20), (1.16, 11.40), (0.48, 12.50), (0.14, 13.08), (0.02, 13.15),
    ]
    kit.add_bm_lathe(bm, roof_prof, segments=12, mat_idx=3, smooth=True, vcol_rgb=(0.98, 0.98, 1.00))
    kit.add_bm_lathe(
        bm, [(0.18, 13.02), (0.22, 13.14), (0.09, 13.28), (0.02, 13.52)],
        segments=10, mat_idx=5, smooth=True,
    )
    # Dormer rotor housing projecting at +Z (y=8.8..10.4, z=1.7..2.7)
    _box_g(bm, -0.58, 0.58, 8.70, 9.75, 1.65, 2.65, bevel=0.020, mat_idx=2, part_idx=95)
    _box_g(bm, -0.72, 0.72, 9.65, 10.20, 1.55, 2.75, bevel=0.020, mat_idx=3, part_idx=96)

    # 7. Rotor hub & 4 wooden lattice windmill sails (45-deg X angle at z=+2.80, y=9.15)
    hub_y, hub_z = 9.15, 2.82
    kit.add_bm_lathe(
        bm, [(0.34, 2.55), (0.38, 2.82), (0.28, 3.04), (0.06, 3.16)],
        segments=10, center_b=Vector((0.0, 0.0, 0.0)), mat_idx=2, smooth=True,
    )
    # Wait: lathe rotates around Z_blender (up), so let's build hub oriented along -Y_blender (+Z_gltf)
    hub_bm = bmesh.new()
    kit.add_bm_lathe(hub_bm, [(0.34, -0.22), (0.38, 0.04), (0.28, 0.24), (0.05, 0.36)], segments=10, mat_idx=0, smooth=True)
    bmesh.ops.transform(hub_bm, matrix=Matrix.Rotation(math.radians(90.0), 4, "X"), verts=hub_bm.verts)
    bmesh.ops.translate(hub_bm, vec=kit.g2b(0.0, hub_y, hub_z), verts=hub_bm.verts)
    kit.merge_tmp_bm(bm, hub_bm, mat_idx=5)

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.08)
    kit.apply_world_box_uv(bm, scale_m=2.0)

    # 4 lattice arms + cambered canvas sails (mat_idx=7 mat_fabric_sail, preserve UV)
    sail_bm = bmesh.new()
    uv_ws = sail_bm.loops.layers.uv.new("UVMap")
    col_ws = kit.ensure_vcol_layer(sail_bm, default=(0.98, 0.96, 0.92, 1.0))

    for arm_i in range(4):
        ang = math.radians(45.0 + arm_i * 90.0)
        ca, sa = math.cos(ang), math.sin(ang)
        # Main heavy oak spar (length 4.75m along radial direction in XY_gltf plane)
        p_in = Vector((0.30 * ca, hub_y + 0.30 * sa, hub_z))
        p_out = Vector((4.85 * ca, hub_y + 4.85 * sa, hub_z))
        _beam_between_g(bm, p_in, p_out, 0.13, 0.13, bevel=0.012, mat_idx=2, part_idx=110 + arm_i)
        # Tangent direction in XY plane
        tx, ty = -sa, ca
        # Outer border rail + 6 cross rungs
        _beam_between_g(
            bm,
            Vector((1.05 * ca + 0.92 * tx, hub_y + 1.05 * sa + 0.92 * ty, hub_z + 0.05)),
            Vector((4.78 * ca + 0.92 * tx, hub_y + 4.78 * sa + 0.92 * ty, hub_z + 0.05)),
            0.06, 0.06, bevel=0.006, mat_idx=2, part_idx=120 + arm_i,
        )
        for r_i in range(7):
            rr = 1.05 + (3.70 * r_i) / 6.0
            _beam_between_g(
                bm,
                Vector((rr * ca - 0.08 * tx, hub_y + rr * sa - 0.08 * ty, hub_z + 0.05)),
                Vector((rr * ca + 0.94 * tx, hub_y + rr * sa + 0.94 * ty, hub_z + 0.05)),
                0.05, 0.05, bevel=0.005, mat_idx=2, part_idx=130 + arm_i * 7 + r_i,
            )

        # Canvas sail panel spanning r in [1.10..4.72], lateral [0.06..0.90]
        nu, nv = 4, 8
        grid_f, grid_b = [[None] * (nv + 1) for _ in range(nu + 1)], [[None] * (nv + 1) for _ in range(nu + 1)]
        for iu in range(nu + 1):
            uu = iu / float(nu)
            lat = 0.06 + uu * 0.84
            for iv in range(nv + 1):
                vv = iv / float(nv)
                rr = 1.10 + vv * 3.62
                camber = 0.06 * math.sin(uu * math.pi) * math.sin(vv * math.pi)
                gx = rr * ca + lat * tx
                gy = hub_y + rr * sa + lat * ty
                gz = hub_z + 0.08 + camber
                grid_f[iu][iv] = sail_bm.verts.new(kit.g2b(gx, gy, gz + 0.006))
                grid_b[iu][iv] = sail_bm.verts.new(kit.g2b(gx, gy, gz - 0.006))
        for iu in range(nu):
            for iv in range(nv):
                ff = sail_bm.faces.new([grid_f[iu][iv], grid_f[iu + 1][iv], grid_f[iu + 1][iv + 1], grid_f[iu][iv + 1]])
                fb = sail_bm.faces.new([grid_b[iu + 1][iv], grid_b[iu][iv], grid_b[iu][iv + 1], grid_b[iu + 1][iv + 1]])
                for f, pts in (
                    (ff, [(iu, iv), (iu + 1, iv), (iu + 1, iv + 1), (iu, iv + 1)]),
                    (fb, [(iu + 1, iv), (iu, iv), (iu, iv + 1), (iu + 1, iv + 1)]),
                ):
                    f.smooth = True
                    for loop, (pi, pj) in zip(f.loops, pts):
                        loop[uv_ws].uv = (pi / float(nu), pj / float(nv) * 0.78)
                        loop[col_ws] = (0.98, 0.96, 0.92, 1.0)

    kit.merge_tmp_bm(bm, sail_bm, mat_idx=7, preserve_uv=True)

    obj = kit.finalize_mesh_object(
        "MaroWindmillClean",
        bm,
        [
            "mat_stone_plinth", "mat_plaster", "mat_oak_timber", "mat_roof_civic_indigo",
            "mat_window_glow", "mat_brass", "mat_wrought_iron", "mat_fabric_sail",
        ],
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=0.45,
        ground_ao_z=0.0,
        ground_ao_min=0.72,
    )
    kit.export_glb([obj], "maro_windmill_clean.glb", expected_min_y=0.0, min_y_tol=0.01)


# ---------------------------------------------------------------------------
# 5. maro_distant_hills.glb (Exact ±238..240m seam + closed river mouths + crags + aqueduct + Giant World Tree)
# ---------------------------------------------------------------------------
def _add_strata_crag_to_bm(
    bm: bmesh.types.BMesh,
    cx_g: float,
    base_y_g: float,
    cz_g: float,
    rx: float,
    rz: float,
    peak_h: float,
    seed: float,
    mat_idx: int,
    n_sides: int = 8,
    tilt_x: float = 0.25,
    tilt_z: float = -0.15,
) -> None:
    tmp = bmesh.new()
    col_t = kit.ensure_vcol_layer(tmp, name="Col", default=(0.0, 0.05, 0.95, 0.0))
    angles = [(2.0 * math.pi * i) / n_sides + 0.14 * math.sin(i * 2.1 + seed) for i in range(n_sides)]
    radii = [0.78 + 0.26 * _hash01(i + int(seed * 13), 71) for i in range(n_sides)]
    tiers = [
        (0.00, 1.00, 0.00),
        (0.28 * peak_h, 0.88, 0.06),
        (0.55 * peak_h, 0.72, 0.14),
        (0.57 * peak_h, 0.62, 0.16),
        (0.82 * peak_h, 0.42, 0.22),
        (peak_h, 0.16, 0.28),
    ]
    rings = []
    for r_i, (yh, rs, sh) in enumerate(tiers):
        ring = []
        sx = tilt_x * sh * rx
        sz = tilt_z * sh * rz
        for i in range(n_sides):
            ang = angles[i]
            jit = 1.0 if r_i == 0 else (0.94 + 0.12 * _hash01(r_i * 19 + i, int(seed * 7)))
            rad = radii[i] * rs * jit
            gx = cx_g + rx * rad * math.cos(ang) + sx
            gz = cz_g + rz * rad * math.sin(ang) + sz
            gy = base_y_g + yh + (0.45 * math.sin(i * 1.7 + seed) if r_i >= 4 else 0.0)
            ring.append(tmp.verts.new(kit.g2b(gx, gy, gz)))
        rings.append(ring)

    tmp.faces.new(list(reversed(rings[0])))
    for r_i in range(len(rings) - 1):
        ra, rb = rings[r_i], rings[r_i + 1]
        for i in range(n_sides):
            j = (i + 1) % n_sides
            tmp.faces.new([ra[i], ra[j], rb[j], rb[i]])
    tmp.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bmesh.ops.triangulate(tmp, faces=list(tmp.faces))
    for f in tmp.faces:
        f.smooth = False
        up = max(0.0, f.normal.z)
        moss = 0.52 if up > 0.72 else (0.18 + 0.24 * max(0.0, (up - 0.35) / 0.40))
        rock = 1.0 - moss
        for loop in f.loops:
            loop[col_t] = (0.0, moss, rock, 0.0)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def _add_rounded_mossy_ledge_to_bm(
    bm: bmesh.types.BMesh,
    cx_g: float,
    base_y_g: float,
    cz_g: float,
    rx: float,
    rz: float,
    peak_h: float,
    seed: float,
    mat_idx: int,
    n_sides: int = 12,
    tilt_x: float = 0.14,
    tilt_z: float = -0.10,
    top_scale: float = 0.62,
    moss_bias: float = 0.86,
) -> None:
    tmp = bmesh.new()
    col_t = kit.ensure_vcol_layer(tmp, name="Col", default=(0.0, 0.12, 0.88, 0.0))
    angles = [(2.0 * math.pi * i) / n_sides + 0.10 * math.sin(i * 1.9 + seed) for i in range(n_sides)]
    radii = [0.84 + 0.18 * _hash01(i + int(seed * 13), 71) for i in range(n_sides)]
    tiers = [
        (0.00, 1.04, 0.00),
        (0.28 * peak_h, 0.96, 0.04),
        (0.54 * peak_h, 0.86, 0.09),
        (0.60 * peak_h, 0.80, 0.11),
        (0.82 * peak_h, 0.72, 0.15),
        (0.94 * peak_h, top_scale, 0.18),
        (peak_h, top_scale * 0.62, 0.20),
    ]
    rings = []
    for r_i, (yh, rs, sh) in enumerate(tiers):
        ring = []
        sx = tilt_x * sh * rx
        sz = tilt_z * sh * rz
        for i in range(n_sides):
            ang = angles[i]
            jit = 1.0 if r_i == 0 else (0.95 + 0.10 * _hash01(r_i * 19 + i, int(seed * 7)))
            rad = radii[i] * rs * jit
            gx = cx_g + rx * rad * math.cos(ang) + sx
            gz = cz_g + rz * rad * math.sin(ang) + sz
            undul = 0.24 * math.sin(i * 1.5 + seed) if r_i >= 5 else 0.0
            gy = base_y_g + yh + undul
            ring.append(tmp.verts.new(kit.g2b(gx, gy, gz)))
        rings.append(ring)

    # Rounded dome cap at center peak
    sx_top = tilt_x * 0.20 * rx
    sz_top = tilt_z * 0.20 * rz
    cap_v = tmp.verts.new(kit.g2b(cx_g + sx_top, base_y_g + peak_h + 0.22, cz_g + sz_top))
    tmp.faces.new(list(reversed(rings[0])))
    for r_i in range(len(rings) - 1):
        ra, rb = rings[r_i], rings[r_i + 1]
        for i in range(n_sides):
            j = (i + 1) % n_sides
            tmp.faces.new([ra[i], ra[j], rb[j], rb[i]])
    top_r = rings[-1]
    for i in range(n_sides):
        j = (i + 1) % n_sides
        tmp.faces.new([top_r[i], top_r[j], cap_v])

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    for f in tmp.faces:
        f.smooth = True
        up = max(0.0, f.normal.z)
        avg_h = sum(v.co.z for v in f.verts) / max(len(f.verts), 1)
        rel_h = (avg_h - base_y_g) / max(peak_h, 0.5)
        if up > 0.52 or rel_h > 0.86:
            moss = min(0.96, moss_bias + 0.12 * max(0.0, up - 0.52))
        elif up > 0.34 or rel_h > 0.54 and up > 0.26:
            moss = 0.42 + 0.32 * max(0.0, (up - 0.26) / 0.30)
        else:
            moss = 0.06 + 0.12 * up
        rock = 1.0 - moss
        for loop in f.loops:
            loop[col_t] = (0.0, moss, rock, 0.0)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def _add_distant_canopy_lobe(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    rx: float,
    ry: float,
    rz: float,
    mat_idx: int,
    seed: int,
    subdiv: int = 1,
    with_cards_mat: int | None = None,
    n_cards: int = 0,
    core_scale: float = 1.0,
    core_splat_mode: bool = False,
) -> None:
    if core_scale > 0.05:
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=subdiv, radius=1.0)
        crx, cry, crz = rx * core_scale, ry * core_scale, rz * core_scale
        bmesh.ops.scale(tmp, vec=(crx, crz, cry), verts=tmp.verts)
        for v in tmp.verts:
            nx, ny_b = v.co.x / max(crx, 0.1), v.co.y / max(crz, 0.1)
            wobble = 1.0 + 0.14 * math.sin(nx * 3.1 + seed) * math.cos(ny_b * 2.7 - seed * 0.5)
            v.co.x *= wobble
            v.co.y *= wobble
            v.co.z *= (0.94 + 0.12 * wobble)
        bmesh.ops.translate(tmp, vec=kit.g2b(center_g.x, center_g.y, center_g.z), verts=tmp.verts)
        col_t = kit.ensure_vcol_layer(tmp, name="Col", default=(0.0, 1.0, 0.0, 0.0) if core_splat_mode else (0.78, 0.92, 0.72, 1.0))
        for f in tmp.faces:
            f.smooth = True
            for loop in f.loops:
                if core_splat_mode:
                    loop[col_t] = (0.0, 1.0, 0.0, 0.0)
                else:
                    up = max(0.0, min(1.0, (loop.vert.co.z - (center_g.y - cry * 0.8)) / max(cry * 1.6, 0.2)))
                    shade = 0.72 + 0.28 * up
                    loop[col_t] = (shade * 0.92, shade * 1.00, shade * 0.82, 1.0)
        kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)

    if with_cards_mat is not None and n_cards > 0:
        cbm = bmesh.new()
        uv0 = cbm.loops.layers.uv.new("UVMap")
        uv2 = cbm.loops.layers.uv.new("UV2")
        col_c = kit.ensure_vcol_layer(cbm, name="Col", default=(0.88, 0.96, 0.74, 1.0))
        c_center_b = kit.g2b(center_g.x, center_g.y, center_g.z)
        golden = math.pi * (3.0 - math.sqrt(5.0))
        for ci in range(n_cards):
            t_idx = (ci + 0.5) / float(n_cards)
            elev = -0.25 + 1.15 * t_idx + 0.12 * (_hash01(ci + seed, 23) - 0.5)
            elev = max(-0.35, min(1.35, elev))
            ang = ci * golden + 0.35 * _hash01(ci + seed, 11)
            ca, sa = math.cos(ang), math.sin(ang)
            ce, se = math.cos(elev), math.sin(elev)
            rad_jit = 0.74 + 0.24 * _hash01(ci + seed, 37)
            px = center_g.x + rx * rad_jit * ce * ca
            py = center_g.y + ry * rad_jit * se
            pz = center_g.z + rz * rad_jit * ce * sa
            card_pos_b = kit.g2b(px, py, pz)
            n_dir = (card_pos_b - c_center_b).normalized()
            up_ref = Vector((0.0, 0.0, 1.0)) if abs(n_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            u_ax = n_dir.cross(up_ref).normalized()
            v_ax = n_dir.cross(u_ax).normalized()
            roll = 0.85 * (_hash01(ci + seed, 53) - 0.5)
            cr, sr = math.cos(roll), math.sin(roll)
            u_rot = u_ax * cr + v_ax * sr
            v_rot = -u_ax * sr + v_ax * cr
            hw = (0.52 + 0.14 * _hash01(ci + seed, 61)) * max(rx, rz)
            hh = (0.50 + 0.14 * _hash01(ci + seed, 67)) * max(ry * 1.15, rx * 0.48)
            verts = [
                cbm.verts.new(card_pos_b - u_rot * hw - v_rot * hh),
                cbm.verts.new(card_pos_b + u_rot * hw - v_rot * hh),
                cbm.verts.new(card_pos_b + u_rot * hw + v_rot * hh),
                cbm.verts.new(card_pos_b - u_rot * hw + v_rot * hh),
            ]
            f = cbm.faces.new(verts)
            f.smooth = True
            f.normal_update()
            if f.normal.dot(n_dir) < 0.0:
                f.normal_flip()
            up_w = max(0.0, min(1.0, 0.42 + 0.58 * se))
            # Sunlit olive-emerald gradient (0.78..0.96)
            r_c = 0.78 + 0.18 * up_w
            g_c = 0.88 + 0.10 * up_w
            b_c = 0.62 + 0.16 * up_w
            for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
                loop[uv0].uv = uv
                loop[uv2].uv = (0.02, 0.02)
                loop[col_c] = (r_c, g_c, b_c, 1.0)
        kit.merge_tmp_bm(bm, cbm, mat_idx=with_cards_mat, preserve_uv=True)


def build_distant_hills() -> None:
    """Exact ±238..240m terrain-matched hills, closed E/W river bends, crags, multi-arch aqueduct, woodland & World Tree."""
    kit.reset_scene()
    bm = bmesh.new()
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(0.0, 1.0, 0.0, 0.0))
    uv0_main = bm.loops.layers.uv.new("UVMap")
    uv2_main = bm.loops.layers.uv.new("UV2")
    # Materials:
    # 0=mat_terrain_splat, 1=mat_cliff_rock, 2=mat_ashlar, 3=mat_stone_coping,
    # 4=mat_bark, 5=mat_canopy_core_emerald, 6=mat_foliage_emerald (preserve UV), 7=mat_river_water,
    # 8=mat_brass, 9=mat_maro_banner (preserve UV)
    mat_names = [
        "mat_terrain_splat",
        "mat_cliff_rock",
        "mat_ashlar",
        "mat_stone_coping",
        "mat_bark",
        "mat_canopy_core_emerald",
        "mat_foliage_emerald",
        "mat_river_water",
        "mat_brass",
        "mat_maro_banner",
    ]
    mats = {
        "terrain": 0, "cliff": 1, "ashlar": 2, "coping": 3,
        "bark": 4, "canopy": 5, "foliage": 6, "water": 7,
        "brass": 8, "banner": 9,
    }

    # Build exact perimeter unit-square coordinates matching TerrainMesh boundary vertices 1:1
    g_coords = bcl._build_grid_coords()  # [-240.0 .. +240.0], 153 samples per side
    perim_u: list[tuple[float, float]] = []
    # Top edge (z = -240, x: -240 -> +240)
    for x in g_coords[:-1]:
        perim_u.append((x / 240.0, -1.0))
    # Right edge (x = +240, z: -240 -> +240)
    for z in g_coords[:-1]:
        perim_u.append((1.0, z / 240.0))
    # Bottom edge (z = +240, x: +240 -> -240)
    for x in reversed(g_coords[1:]):
        perim_u.append((x / 240.0, 1.0))
    # Left edge (x = -240, z: +240 -> -240)
    for z in reversed(g_coords[1:]):
        perim_u.append((-1.0, z / 240.0))
    n_ang = len(perim_u)

    ring_specs = [
        (238.0, 1.00),  # r_idx=0: 2.0m inside TerrainMesh ±240.0m border
        (240.0, 1.00),  # r_idx=1: exact TerrainMesh ±240.0m perimeter (1:1 vertex match!)
        (258.0, 1.00),
        (278.0, 0.96),
        (302.0, 0.88),
        (328.0, 0.74),
        (356.0, 0.56),
        (386.0, 0.36),
        (416.0, 0.18),
        (444.0, 0.06),
        (466.0, 0.00),
    ]

    def ring_xy(u_idx: int, radius: float, sq_blend: float) -> tuple[float, float, float]:
        ux, uz = perim_u[u_idx]
        ang = math.atan2(uz, ux)
        sx, sz = radius * ux, radius * uz
        cx, cz = radius * math.cos(ang), radius * math.sin(ang)
        return sx * sq_blend + cx * (1.0 - sq_blend), sz * sq_blend + cz * (1.0 - sq_blend), ang

    def ext_river_center_z(x: float) -> float:
        if x >= 240.0:
            dx = x - 240.0
            return 35.0 - 0.16 * dx - 0.0022 * dx * dx
        if x <= -240.0:
            dx = -240.0 - x
            return 56.0 - 0.18 * dx - 0.0020 * dx * dx
        return bcl.river_center_z(x)

    def _smoothstep(edge0: float, edge1: float, val: float) -> float:
        t = max(0.0, min(1.0, (val - edge0) / max(edge1 - edge0, 1e-6)))
        return t * t * (3.0 - 2.0 * t)

    def eval_ridge_y_and_splat(u_idx: int, radius: float, sq_blend: float, r_idx: int) -> tuple[float, float, tuple[float, float, float, float]]:
        x, z, ang = ring_xy(u_idx, radius, sq_blend)
        ca, sa = math.cos(ang), math.sin(ang)
        cx = max(-240.0, min(240.0, x))
        cz = max(-240.0, min(240.0, z))
        base_y, base_splat = bcl.eval_terrain_world_y_and_splat(cx, cz)

        if r_idx <= 1:
            return base_y, base_y, base_splat

        rc_z = ext_river_center_z(x)
        # River valley bend only persists through |x| <= 320..352m; beyond 352m outer ridge closes horizon
        end_close = _smoothstep(320.0, 352.0, abs(x))
        dz_r = abs(z - rc_z)
        bank_t = _smoothstep(13.5, 28.0, dz_r)
        river_mask = (1.0 - bank_t) * (1.0 - end_close) if abs(x) >= 235.0 else 0.0

        roll = (
            15.0 * math.sin(ang * 3.0 + 0.4)
            + 10.5 * math.cos(ang * 5.0 - 1.1)
            + 6.5 * math.sin(ang * 8.0 + radius * 0.022)
        )
        # Sweeping craggy alpine mountain ranges w/ sharp diagonal rocky ridges & valleys (ref_10 — NO ice-cream blobs!)
        north_boost = max(0.0, -sa) * 54.0
        east_patch = max(0.0, ca) * 16.0
        ridge_crest = 0.0
        if r_idx >= 3 and sa < 0.38:
            # Ridged-multifractal alpine spine w/ asymmetric diagonal glacial valleys & craggy serrated spurs
            phase_r = radius * 0.011
            r_a = 1.0 - abs(math.sin(ang * 4.2 + 0.55 + phase_r * 0.7))
            r_b = 1.0 - abs(math.cos(ang * 8.5 - 1.10 - phase_r * 1.1))
            r_c = 1.0 - abs(math.sin(ang * 15.0 + 2.10 + phase_r * 1.5))
            # Sharp alpine ridge profile (pow 1.85 gives crisp triangular mountain crests instead of smooth domes!)
            ridge_f = (r_a ** 1.75) * 0.52 + (r_b ** 1.95) * 0.32 + (r_c ** 2.10) * 0.16
            ring_mul = 115.0 if r_idx >= 7 else (72.0 if r_idx >= 5 else 30.0)
            ridge_crest = ridge_f * ring_mul * max(0.0, -sa + 0.32)
        t_out = (r_idx - 1) / float(len(ring_specs) - 2)
        target_ridge = min(215.0, max(28.0, base_y * 0.78 + 24.0 + north_boost + east_patch + roll + ridge_crest))
        hill_y = base_y + (target_ridge - base_y) * (t_out ** 0.85)
        if river_mask > 0.01:
            bed_y = -2.35 * _smoothstep(0.35, 0.85, river_mask)
            hill_y = hill_y * (1.0 - river_mask) + bed_y * river_mask

        rock_w = 0.0
        if 0.15 < river_mask < 0.75:
            rock_w = 0.36 * math.sin(((river_mask - 0.15) / 0.60) * math.pi)
        elif hill_y > 54.0:
            rock_w = min(0.92, _smoothstep(54.0, 118.0, hill_y) * 0.92)
        grass_w = 1.0 - rock_w
        return hill_y, hill_y, (0.0, grass_w, rock_w, 0.0)

    rings = []
    for r_idx, (radius, sq_blend) in enumerate(ring_specs):
        ring_v = []
        ring_s = []
        ring_raw_y = []
        ring_xz = []
        for a_idx in range(n_ang):
            x, z, _ = ring_xy(a_idx, radius, sq_blend)
            wy, raw_y, splat = eval_ridge_y_and_splat(a_idx, radius, sq_blend, r_idx)
            v = bm.verts.new(kit.g2b(x, wy, z))
            ring_v.append(v)
            ring_s.append(splat)
            ring_raw_y.append(raw_y)
            ring_xz.append((x, z))
        rings.append((ring_v, ring_s, ring_raw_y, ring_xz))

    for ri in range(len(rings) - 1):
        v0_row, s0_row, ry0_row, _ = rings[ri]
        v1_row, s1_row, ry1_row, _ = rings[ri + 1]
        for ai in range(n_ang):
            an = (ai + 1) % n_ang
            # Skip underwater channel floor quads inside 238..240m so TerrainMesh owns inside ±240m seamlessly
            if ri == 0 and ry0_row[ai] < -0.05 and ry0_row[an] < -0.05 and ry1_row[ai] < -0.05 and ry1_row[an] < -0.05:
                continue
            # Preserve diagonal consistency with outer square ring winding
            f = bm.faces.new([v0_row[ai], v0_row[an], v1_row[an], v1_row[ai]])
            f.material_index = mats["terrain"]
            f.smooth = True
            for loop, sp in zip(f.loops, [s0_row[ai], s0_row[an], s1_row[an], s1_row[ai]]):
                loop[col_layer] = sp

    def eval_hill_y(qx: float, qz: float) -> float:
        if abs(qx) <= 240.0 and abs(qz) <= 240.0:
            return bcl.eval_terrain_world_y_and_splat(qx, qz)[0]
        ang = math.atan2(qz, qx)
        rad = math.hypot(qx, qz)
        # Find nearest perimeter index for ang
        best_idx = min(range(n_ang), key=lambda idx: abs((math.atan2(perim_u[idx][1], perim_u[idx][0]) - ang + math.pi) % (2.0 * math.pi) - math.pi))
        for ri_k in range(len(ring_specs) - 1):
            r0, b0 = ring_specs[ri_k]
            r1, b1 = ring_specs[ri_k + 1]
            x0, z0, _ = ring_xy(best_idx, r0, b0)
            x1, z1, _ = ring_xy(best_idx, r1, b1)
            d0, d1 = math.hypot(x0, z0), math.hypot(x1, z1)
            if rad <= d1 or ri_k == len(ring_specs) - 2:
                t = max(0.0, min(1.0, (rad - d0) / max(d1 - d0, 1e-4)))
                y0, _, _ = eval_ridge_y_and_splat(best_idx, r0, b0, ri_k)
                y1, _, _ = eval_ridge_y_and_splat(best_idx, r1, b1, ri_k + 1)
                return y0 + (y1 - y0) * t
        return 24.0

    # Extend curved RiverWater sheets cleanly outside |x| >= 240.0m (zero inside-240 overlap, real -2.35m riverbed below)
    for side_sign in (1.0, -1.0):
        w_bm = bmesh.new()
        col_w = kit.ensure_vcol_layer(w_bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
        nx_w, nz_w = 22, 10
        w_grid = []
        for ix in range(nx_w + 1):
            x_val = side_sign * (240.0 + (112.0 * ix) / nx_w)
            cz_r = ext_river_center_z(x_val)
            row = []
            for iz in range(nz_w + 1):
                u_z = -1.0 + 2.0 * (iz / float(nz_w))
                z_val = cz_r + u_z * 21.5
                row.append(w_bm.verts.new(kit.g2b(x_val, 0.000, z_val)))
            w_grid.append(row)
        for ix in range(nx_w):
            for iz in range(nz_w):
                v00, v10 = w_grid[ix][iz], w_grid[ix + 1][iz]
                v11, v01 = w_grid[ix + 1][iz + 1], w_grid[ix][iz + 1]
                f = w_bm.faces.new([v00, v01, v11, v10] if side_sign > 0 else [v00, v10, v11, v01])
                f.smooth = True
                for loop in f.loops:
                    loop[col_w] = (1.0, 1.0, 1.0, 1.0)
        bmesh.ops.recalc_face_normals(w_bm, faces=w_bm.faces)
        for f in w_bm.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        kit.merge_tmp_bm(bm, w_bm, mat_idx=mats["water"])

    # 1. Organic sculpted cliff shoulders & rock outcrops anchoring aqueduct ends (NO flat-topped drums!)
    # Anchor aqueduct cleanly at deck_top_y = 90.0m tucked seamlessly INTO both mountain spurs!
    aq_p0 = Vector((112.0, 0.0, -250.0))
    aq_p1 = Vector((234.0, 0.0, -158.0))
    aq_dir = (aq_p1 - aq_p0).normalized()
    aq_len = (aq_p1 - aq_p0).length
    aq_rot_b = Matrix.Rotation(math.atan2(-aq_dir.z, aq_dir.x), 4, "Z")

    # 1b. Subtle terraced meadow/golden agricultural field ribbons on visible ENE hillside (x=135..235m, z=-40..+20m)
    for t_i in range(5):
        tx_mid = 148.0 + t_i * 18.0
        z_start = -42.0 + t_i * 2.0
        z_end = 16.0 - t_i * 2.0
        n_seg_t = 10
        w_rib = 11.5
        t_bm = bmesh.new()
        col_tr = kit.ensure_vcol_layer(t_bm, name="Col", default=(0.0, 0.85, 0.0, 0.15))
        rows_t = []
        for iz in range(n_seg_t + 1):
            frac = iz / float(n_seg_t)
            pz = z_start + (z_end - z_start) * frac
            px_curve = tx_mid + 5.0 * math.sin(frac * math.pi + t_i * 0.7)
            y_in = eval_hill_y(px_curve + w_rib * 0.5, pz)
            y_out = eval_hill_y(px_curve - w_rib * 0.5, pz)
            y_deck = max(y_in, y_out) + 0.35
            end_taper = math.sin(frac * math.pi)
            lip_drop = 0.85 * end_taper + 0.35
            v_back = t_bm.verts.new(kit.g2b(px_curve + w_rib * 0.55, y_in - 0.90, pz))
            v_top_out = t_bm.verts.new(kit.g2b(px_curve - w_rib * 0.40, y_deck - (1.0 - end_taper) * 0.55, pz))
            v_toe = t_bm.verts.new(kit.g2b(px_curve - w_rib * 0.72, y_out - lip_drop, pz))
            rows_t.append((v_back, v_top_out, v_toe))
        for iz in range(n_seg_t):
            b0, u0, d0 = rows_t[iz]
            b1, u1, d1 = rows_t[iz + 1]
            f_deck = t_bm.faces.new([u0, u1, b1, b0])
            f_face = t_bm.faces.new([d0, d1, u1, u0])
            for f_t, sp_t in ((f_deck, (0.0, 0.85, 0.0, 0.15)), (f_face, (0.0, 0.92, 0.08, 0.0))):
                f_t.smooth = True
                for loop in f_t.loops:
                    loop[col_tr] = sp_t
        kit.merge_tmp_bm(bm, t_bm, mat_idx=mats["terrain"])

    # 2. Crisp Sculpted Distant 9-Arch Stone Aqueduct spanning NNE hillside saddle (100% deeply grounded — ZERO tin-can abutments!)
    n_bays = 9
    bay_w = aq_len / n_bays
    pier_w = 4.5
    arch_r = 0.5 * (bay_w - pier_w)
    deck_top_y = 99.5
    spring_y = deck_top_y - arch_r - 3.6
    aq_half_d = 3.5

    for bi in range(n_bays + 1):
        s_pier = bi * bay_w
        p_world = aq_p0 + aq_dir * s_pier
        # Sink every pier deeply (-38m) so ZERO pier foot can EVER float above uneven mountain terrain!
        base_h_y = max(0.0, eval_hill_y(p_world.x, p_world.z) - 38.0)
        pier_cy = 0.5 * (base_h_y + spring_y)
        pier_h = max(6.0, spring_y - base_h_y)
        tmp_p = bmesh.new()
        kit.add_bm_box_beveled(tmp_p, (0.0, 0.0, pier_cy), (pier_w, aq_half_d * 2.0, pier_h), bevel=0.0, mat_idx=0, vcol_rgb=(0.98, 0.96, 0.92))
        kit.add_bm_box_beveled(tmp_p, (0.0, 0.0, spring_y - 0.4), (pier_w + 0.9, aq_half_d * 2.4, 1.2), bevel=0.0, mat_idx=0, vcol_rgb=(1.00, 0.98, 0.94))
        bmesh.ops.transform(tmp_p, matrix=aq_rot_b, verts=tmp_p.verts)
        bmesh.ops.translate(tmp_p, vec=kit.g2b(p_world.x, 0.0, p_world.z), verts=tmp_p.verts)
        kit.merge_tmp_bm(bm, tmp_p, mat_idx=mats["ashlar"])

    # Open semicircular arch spandrels + continuous top channel deck & coping
    for bi in range(n_bays):
        s_mid = (bi + 0.5) * bay_w
        p_mid = aq_p0 + aq_dir * s_mid
        tmp_a = bmesh.new()
        n_seg = 8
        for k in range(n_seg):
            a0 = math.pi * k / n_seg
            a1 = math.pi * (k + 1) / n_seg
            x0, y0 = arch_r * math.cos(a0), spring_y + arch_r * math.sin(a0)
            x1, y1 = arch_r * math.cos(a1), spring_y + arch_r * math.sin(a1)
            top_sp = deck_top_y - 1.4
            pts_sp = [(x0, y0), (x1, y1), (x1, top_sp), (x0, top_sp)]
            kit.add_bm_prism_extrude(
                tmp_a, pts_sp, -aq_half_d, aq_half_d, bevel=0.0, mat_idx=0,
                rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "X"),
                vcol_rgb=(0.98, 0.96, 0.92),
            )
            r_out = arch_r + 1.05
            pts_v = [
                (arch_r * math.cos(a0), spring_y + arch_r * math.sin(a0)),
                (r_out * math.cos(a0), spring_y + r_out * math.sin(a0)),
                (r_out * math.cos(a1), spring_y + r_out * math.sin(a1)),
                (arch_r * math.cos(a1), spring_y + arch_r * math.sin(a1)),
            ]
            kit.add_bm_prism_extrude(
                tmp_a, pts_v, -aq_half_d - 0.35, aq_half_d + 0.35, bevel=0.0, mat_idx=0,
                rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "X"),
                vcol_rgb=(1.00, 0.98, 0.94),
            )
        bmesh.ops.transform(tmp_a, matrix=aq_rot_b, verts=tmp_a.verts)
        bmesh.ops.translate(tmp_a, vec=kit.g2b(p_mid.x, 0.0, p_mid.z), verts=tmp_a.verts)
        kit.merge_tmp_bm(bm, tmp_a, mat_idx=mats["ashlar"])

    # Aqueduct continuous cornice & parapet coping
    aq_mid = 0.5 * (aq_p0 + aq_p1)
    tmp_top = bmesh.new()
    kit.add_bm_box_beveled(tmp_top, (0.0, 0.0, deck_top_y - 0.7), (aq_len + 4.0, aq_half_d * 2.5, 1.4), bevel=0.0, mat_idx=0, vcol_rgb=(1.00, 0.98, 0.94))
    for sy in (-1.0, 1.0):
        kit.add_bm_box_beveled(tmp_top, (0.0, sy * (aq_half_d - 0.35), deck_top_y + 0.55), (aq_len + 3.6, 0.8, 1.1), bevel=0.0, mat_idx=0, vcol_rgb=(0.98, 0.96, 0.92))
    bmesh.ops.transform(tmp_top, matrix=aq_rot_b, verts=tmp_top.verts)
    bmesh.ops.translate(tmp_top, vec=kit.g2b(aq_mid.x, 0.0, aq_mid.z), verts=tmp_top.verts)
    kit.merge_tmp_bm(bm, tmp_top, mat_idx=mats["coping"])

    # 3. Sunlit Olive-Emerald Mid-Slope Grove Clusters (tucked into mid-slope hollows/valleys — NEVER dark domes on skyline crests!)
    grove_hollows = [
        # (cx, cz, yaw_deg, n_lobes, span_m, rx_base, ry_base)
        (215.0,  -12.0,  72.0, 3, 24.0,  8.5, 4.4),   # ENE terrace flank hollow
        (218.0,  -56.0,  56.0, 3, 24.0,  9.0, 4.6),   # ENE World Tree lower hollow
        (232.0, -110.0,  42.0, 3, 26.0,  9.2, 4.8),   # NE aqueduct foothill hollow
        (145.0, -145.0,  28.0, 3, 26.0,  9.5, 4.8),   # NNE valley hollow
        ( 75.0, -172.0,  14.0, 3, 28.0, 10.0, 5.0),   # NNE saddle hollow
        (-22.0, -168.0,  -4.0, 3, 26.0,  9.5, 4.8),   # N Sanctuary flank hollow
        (-95.0, -135.0, -24.0, 3, 26.0,  9.0, 4.6),   # NNW slope hollow
        (-195.0,-120.0, -48.0, 3, 28.0,  9.5, 4.8),   # NW valley hollow
        (228.0,   68.0,  64.0, 3, 24.0,  8.8, 4.5),   # ESE riverbend slope
    ]
    for h_i, (hx, hz, yaw_deg, n_lobes, span_m, rx_b, ry_b) in enumerate(grove_hollows):
        yaw = math.radians(yaw_deg)
        ca, sa = math.cos(yaw), math.sin(yaw)
        for li in range(n_lobes):
            u = -0.5 + li / max(n_lobes - 1, 1)
            lat = 4.0 * (_hash01(h_i * 13 + li, 17) - 0.5)
            lx = hx + u * span_m * ca - lat * sa
            lz = hz + u * span_m * sa + lat * ca
            hy = eval_hill_y(lx, lz)
            if hy < 1.8:
                continue
            rx = max(7.0, min(11.5, rx_b * (0.86 + 0.28 * _hash01(h_i * 17 + li, 29))))
            ry = max(3.8, min(5.8, ry_b * (0.86 + 0.28 * _hash01(h_i * 19 + li, 37))))
            rz = max(7.0, min(11.5, rx * (0.88 + 0.20 * _hash01(h_i * 23 + li, 43))))
            _add_distant_canopy_lobe(
                bm, Vector((lx, hy + ry * 0.12, lz)),
                rx, ry, rz,
                mat_idx=mats["terrain"], seed=h_i * 31 + li, subdiv=1,
                with_cards_mat=mats["foliage"], n_cards=14,
                core_scale=0.44, core_splat_mode=True,
            )

    # 4. Iconic ref_05 Giant World Tree Silhouette on ENE ridge (framed proudly in BOTH T02 & T01 right skyline!)
    gt_x, gt_z = 208.0, -14.0
    gt_base_y = max(2.0, eval_hill_y(gt_x, gt_z) - 3.0)
    # Stone sanctuary sky-ring + golden brass trim + 6 hanging Maro Bell banners (matching ref_05!)
    kit.add_bm_ring_beveled(
        bm, 17.5, 15.0, 0.95, bevel=0.22, segments=24,
        center_b=kit.g2b(gt_x, gt_base_y + 20.6, gt_z),
        mat_idx=mats["ashlar"], smooth=True, vcol_rgb=(0.98, 0.95, 0.90),
    )
    kit.add_bm_ring_beveled(
        bm, 17.85, 17.25, 0.35, bevel=0.06, segments=24,
        center_b=kit.g2b(gt_x, gt_base_y + 21.15, gt_z),
        mat_idx=mats["brass"], smooth=True, vcol_rgb=(1.00, 0.92, 0.72),
    )
    for b_i in range(6):
        bang = (2.0 * math.pi * b_i) / 6.0 + 0.45
        bx = gt_x + 17.6 * math.cos(bang)
        bz = gt_z + 17.6 * math.sin(bang)
        tan_x, tan_z = -math.sin(bang), math.cos(bang)
        ban_bm = bmesh.new()
        uv_b = ban_bm.loops.layers.uv.new("UVMap")
        col_b = kit.ensure_vcol_layer(ban_bm, name="Col", default=(0.98, 0.96, 0.92, 1.0))
        bw_h = 0.95
        bh = 5.2
        y_top_b = gt_base_y + 20.2
        y_bot_b = y_top_b - bh
        pts_ban = [
            Vector((bx - tan_x * bw_h, y_bot_b, bz - tan_z * bw_h)),
            Vector((bx + tan_x * bw_h, y_bot_b, bz + tan_z * bw_h)),
            Vector((bx + tan_x * bw_h, y_top_b, bz + tan_z * bw_h)),
            Vector((bx - tan_x * bw_h, y_top_b, bz - tan_z * bw_h)),
        ]
        # Double-sided thin hanging banner strip
        v_f = [ban_bm.verts.new(kit.g2b(p.x, p.y, p.z)) for p in pts_ban]
        v_r = [ban_bm.verts.new(kit.g2b(p.x + 0.08 * math.cos(bang), p.y, p.z + 0.08 * math.sin(bang))) for p in reversed(pts_ban)]
        for f_v, uvs in ((v_f, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]), (v_r, [(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)])):
            fb = ban_bm.faces.new(f_v)
            fb.smooth = True
            for loop, uv in zip(fb.loops, uvs):
                loop[uv_b].uv = uv
                loop[col_b] = (0.98, 0.96, 0.92, 1.0)
        kit.merge_tmp_bm(bm, ban_bm, mat_idx=mats["banner"], preserve_uv=True)

    # Massive flared gnarled trunk + 6 spreading root buttresses gripping the hillside
    kit.add_bm_lathe(
        bm,
        [(6.2, gt_base_y - 1.5), (4.4, gt_base_y + 4.0), (3.0, gt_base_y + 11.5), (2.7, gt_base_y + 20.0), (3.6, gt_base_y + 25.5)],
        segments=12, center_b=kit.g2b(gt_x, 0.0, gt_z), mat_idx=mats["bark"], smooth=True, vcol_rgb=(0.86, 0.80, 0.72),
    )
    for r_i in range(6):
        rang = (2.0 * math.pi * r_i) / 6.0 + 0.18
        _beam_between_g(
            bm,
            Vector((gt_x + 2.2 * math.cos(rang), gt_base_y + 6.8, gt_z + 2.2 * math.sin(rang))),
            Vector((gt_x + 9.2 * math.cos(rang), gt_base_y - 2.2, gt_z + 9.2 * math.sin(rang))),
            2.1, 2.2, bevel=0.28, mat_idx=mats["bark"], vcol_rgb=(0.82, 0.76, 0.68),
        )
    # 7 primary gnarled boughs & secondary forks supporting the multi-tiered crown
    for b_i in range(7):
        bang = (2.0 * math.pi * b_i) / 7.0 + 0.25
        tip_y = gt_base_y + 24.5 + 3.0 * math.sin(b_i * 1.7)
        tip_r = 14.5 + 1.8 * math.cos(b_i * 2.1)
        _beam_between_g(
            bm,
            Vector((gt_x + 1.6 * math.cos(bang), gt_base_y + 17.5, gt_z + 1.6 * math.sin(bang))),
            Vector((gt_x + tip_r * math.cos(bang), tip_y, gt_z + tip_r * math.sin(bang))),
            1.6, 1.6, bevel=0.22, mat_idx=mats["bark"], vcol_rgb=(0.84, 0.78, 0.70),
        )
        _beam_between_g(
            bm,
            Vector((gt_x + (tip_r * 0.62) * math.cos(bang), gt_base_y + 22.0, gt_z + (tip_r * 0.62) * math.sin(bang))),
            Vector((gt_x + (tip_r * 0.92) * math.cos(bang + 0.28), tip_y + 4.8, gt_z + (tip_r * 0.92) * math.sin(bang + 0.28))),
            1.05, 1.05, bevel=0.14, mat_idx=mats["bark"], vcol_rgb=(0.86, 0.80, 0.72),
        )

    # Multi-tiered asymmetric painterly leaf-cloud clusters (dense sunlit olive-emerald cards over small recessed cores!)
    crown_lobes = [
        # (ox, oy, oz, rx, ry, rz, n_cards)
        (-1.2, 33.8,  0.8, 12.2, 6.2, 12.0, 24),   # lofty asymmetric central crest cloud
        ( 6.8, 35.6, -2.8,  9.0, 4.8,  9.2, 18),   # upper-right sunlit crown tuft
        (-7.4, 30.8,  4.2,  9.6, 5.0,  9.6, 18),   # upper-left stepped cloud
        ( 0.5, 27.6,  0.0, 14.5, 6.4, 14.5, 22),   # broad mid-upper canopy heart
        (-12.2,26.4,  4.8, 11.2, 5.4, 11.2, 20),   # WSW overhanging shelf
        ( 12.6,27.0, -4.0, 11.4, 5.6, 11.4, 20),   # ENE overhanging shelf
        (-3.8, 26.8,-11.5, 10.8, 5.2, 10.8, 18),   # NNW overhanging shelf
        ( 5.0, 26.2, 11.2, 10.8, 5.2, 10.8, 18),   # SSE overhanging shelf
        (-11.8,21.8,  5.2,  8.8, 4.4,  8.8, 16),   # lower-left billowing tier around ring
        ( 6.4, 22.4, 11.4,  8.8, 4.5,  8.8, 16),   # lower-front tier around ring
        ( 7.8, 21.6,-10.6,  9.0, 4.5,  9.0, 16),   # lower-back tier around ring
    ]
    for l_i, (ox, oy, oz, rx, ry, rz, nc) in enumerate(crown_lobes):
        _add_distant_canopy_lobe(
            bm, Vector((gt_x + ox, gt_base_y + oy, gt_z + oz)),
            rx, ry, rz, mat_idx=mats["canopy"], seed=900 + l_i, subdiv=1,
            with_cards_mat=mats["foliage"], n_cards=nc,
            core_scale=0.40, core_splat_mode=False,
        )

    # World box UVs on non-foliage/non-banner surfaces (preserve UV0 & UV2 on foliage cards & banner!)
    kit.apply_world_box_uv(bm, scale_m=8.0, skip_mat_indices={mats["foliage"], mats["banner"]})

    obj = kit.finalize_mesh_object(
        "MaroDistantHills",
        bm,
        mat_names,
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=None,
        recalc_normals=False,
    )
    out_path = kit.export_glb([obj], "maro_distant_hills.glb", expected_min_y=-2.35, min_y_tol=0.15)
    if out_path.stat().st_size > 2 * 1024 * 1024:
        raise RuntimeError(f"maro_distant_hills.glb exceeds 2.00 MiB ({out_path.stat().st_size} bytes)")


# ---------------------------------------------------------------------------
# 5b. maro_cliff_waterfall.glb (Rounded moss-topped layered cliff ledges + misty painterly cascade + plunge pool at local y=2.40m, <= 800 KiB)
# ---------------------------------------------------------------------------
def build_cliff_waterfall() -> None:
    """Sculpted craggy stratified coastal limestone cliff escarpments + overhanging cliff-rim shrubs + 3-stream cascade (ref_10!)."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(0.0, 0.15, 0.85, 0.0))
    bm.loops.layers.uv.new("UVMap")
    bm.loops.layers.uv.new("UV2")
    # Materials: 0=mat_cliff_rock, 1=mat_waterfall_cascade, 2=mat_foliage_emerald (cliff-lip overhanging shrubs & vines!)
    mat_names = ["mat_cliff_rock", "mat_waterfall_cascade", "mat_foliage_emerald"]

    # 1. CRAGGY ANGULAR STRATIFIED LIMESTONE ESCARPMENT MASSES (stepped rocky facets, ZERO smooth clay drums or flat green caps!)
    crag_specs = [
        # (cx, base_y, cz, rx, rz, peak_h, seed, n_sides, tilt_x, tilt_z)
        # Main fractured canyon headland cradling the waterfall gorge
        (-8.8, 0.0, -3.2,  8.6, 5.8, 19.2, 11.0,  9,  0.14, -0.06),
        ( 8.8, 0.0, -3.2,  8.6, 5.8, 18.8, 23.0,  9, -0.14, -0.06),
        ( 0.0, 0.0, -5.0,  8.2, 4.4, 15.6, 37.0,  8,  0.00, -0.04),
        # Angular jutting strata buttresses stepping irregularly toward the river
        (-12.6, 0.0, -0.4, 6.4, 4.8, 13.8, 41.0,  8,  0.22,  0.10),
        ( 12.6, 0.0, -0.4, 6.4, 4.8, 13.4, 53.0,  8, -0.22,  0.10),
        ( -6.2, 0.0,  1.0, 4.6, 3.6, 11.4, 61.0,  8,  0.18,  0.14),
        (  6.2, 0.0,  1.0, 4.6, 3.6, 11.2, 73.0,  8, -0.18,  0.14),
        # Lower jagged coastal rock shoulders & river boulders grounding cliff organically into the water
        (-13.8, 0.0,  2.8, 4.8, 3.8,  7.6, 83.0,  7,  0.18,  0.12),
        ( 13.8, 0.0,  2.8, 4.8, 3.8,  7.4, 97.0,  7, -0.18,  0.12),
        ( -7.8, 0.0,  4.2, 3.4, 2.8,  5.2,101.0,  7,  0.14,  0.16),
        (  7.8, 0.0,  4.2, 3.4, 2.8,  5.0,109.0,  7, -0.14,  0.16),
        ( -4.6, 0.0,  4.6, 2.4, 2.0,  3.8,127.0,  7,  0.10,  0.08),
        (  4.8, 0.0,  4.5, 2.5, 2.1,  3.9,139.0,  7, -0.10,  0.08),
        ( -1.8, 0.0,  1.2, 2.4, 1.8,  7.8,149.0,  7,  0.08,  0.12),
        (  2.1, 0.0,  1.4, 2.2, 1.7,  6.4,157.0,  7, -0.08,  0.12),
    ]
    for cx, by, cz, rx, rz, ph, sd, ns, tx, tz in crag_specs:
        _add_strata_crag_to_bm(
            bm, cx, by, cz, rx, rz, ph, seed=sd, mat_idx=0, n_sides=ns, tilt_x=tx, tilt_z=tz,
        )

    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    kit.apply_world_box_uv(bm, scale_m=2.8)

    # 1b. LUSH OVERHANGING CLIFF-LIP SHRUBS & MOSSY LEDGE FOLIAGE (breaks EVERY rock-to-grass edge naturally — ref_10!)
    cliff_shrubs = [
        (-8.6, 17.8, -2.0, 4.4, 2.4, 3.8, 12),
        ( 8.6, 17.4, -2.0, 4.4, 2.4, 3.8, 12),
        (-4.8, 15.2, -1.2, 3.0, 2.0, 2.8, 10),
        ( 4.8, 15.0, -1.2, 3.0, 2.0, 2.8, 10),
        (-12.2,12.8,  0.4, 3.6, 2.2, 3.2, 10),
        ( 12.2,12.6,  0.4, 3.6, 2.2, 3.2, 10),
        ( -6.2,10.6,  1.8, 2.8, 1.8, 2.6,  9),
        (  6.2,10.4,  1.8, 2.8, 1.8, 2.6,  9),
        (-13.4, 7.0,  3.2, 2.8, 1.8, 2.6,  8),
        ( 13.4, 6.8,  3.2, 2.8, 1.8, 2.6,  8),
        ( -7.8, 4.8,  4.4, 2.4, 1.5, 2.2,  8),
        (  7.8, 4.6,  4.4, 2.4, 1.5, 2.2,  8),
    ]
    for si, (sx, sy, sz, srx, sry, srz, snc) in enumerate(cliff_shrubs):
        _add_distant_canopy_lobe(
            bm, Vector((sx, sy, sz)), srx, sry, srz,
            mat_idx=0, seed=2100 + si * 13, subdiv=1,
            with_cards_mat=2, n_cards=snc, core_scale=0.0,
        )

    # 2a. Upper creek feed sheet flowing through rocky canyon notch (z=-4.4..0.75, y=15.4 -> 14.95m)
    creek_bm = bmesh.new()
    uv_ck = creek_bm.loops.layers.uv.new("UVMap")
    col_ck = kit.ensure_vcol_layer(creek_bm, name="Col", default=(1.0, 1.0, 0.0, 1.0))
    nx_ck, ny_ck = 10, 6
    ck_grid = [[None] * (ny_ck + 1) for _ in range(nx_ck + 1)]
    for iy in range(ny_ck + 1):
        t_ck = iy / float(ny_ck)
        gy = 15.40 - 0.45 * (t_ck ** 1.6)
        gz = -4.40 + 5.15 * t_ck
        hw = 2.15 + 0.40 * t_ck
        for ix in range(nx_ck + 1):
            u = ix / float(nx_ck)
            gx = (-1.0 + 2.0 * u) * hw
            ck_grid[ix][iy] = creek_bm.verts.new(kit.g2b(gx, gy, gz))
    for ix in range(nx_ck):
        for iy in range(ny_ck):
            f = creek_bm.faces.new([ck_grid[ix][iy], ck_grid[ix + 1][iy], ck_grid[ix + 1][iy + 1], ck_grid[ix][iy + 1]])
            f.smooth = True
            u0, u1 = ix / float(nx_ck), (ix + 1) / float(nx_ck)
            v0, v1 = -0.22 * (1.0 - iy / float(ny_ck)), -0.22 * (1.0 - (iy + 1) / float(ny_ck))
            for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                loop[uv_ck].uv = uv
                loop[col_ck] = (1.0, 1.0, 0.0, 1.0)
    kit.merge_tmp_bm(bm, creek_bm, mat_idx=1, preserve_uv=True)

    # 2b. Multi-Stream Broken Whitewater Cascades (broad hero stream + 2 bouncing side rivulets!)
    stream_specs = [
        # (x_off, y_top, z_top, z_bot, w_top, w_bot, nx, ny)
        ( 0.00, 14.95, 0.72, 3.85, 2.35, 3.35, 14, 20),  # wide hero whitewater curtain
        (-2.55, 13.85, 0.95, 4.10, 0.85, 1.45,  8, 14),  # west side rock-bouncing stream
        ( 2.45, 13.60, 0.90, 4.00, 0.80, 1.35,  8, 14),  # east side rock-bouncing stream
    ]
    for x_off, y_top, z_top, z_bot, w_top, w_bot, nx_c, ny_c in stream_specs:
        cas_bm = bmesh.new()
        uv_c = cas_bm.loops.layers.uv.new("UVMap")
        col_c = kit.ensure_vcol_layer(cas_bm, name="Col", default=(1.0, 1.0, 0.0, 1.0))
        c_grid = [[None] * (ny_c + 1) for _ in range(nx_c + 1)]
        for iy in range(ny_c + 1):
            v = iy / float(ny_c)
            gy = y_top * (1.0 - v ** 1.38) + 2.36 * (v ** 1.38)
            gz_base = z_top + (z_bot - z_top) * (v ** 0.78)
            # Subtle mid-fall boulder bounce kick at v ~ 0.55
            bounce = 0.28 * math.exp(-((v - 0.55) / 0.14) ** 2)
            half_w = w_top + (w_bot - w_top) * (v ** 0.85)
            for ix in range(nx_c + 1):
                u = ix / float(nx_c)
                gx = x_off + (-1.0 + 2.0 * u) * half_w
                lobe_z = 0.24 * math.sin(u * math.pi) + 0.10 * math.sin(u * math.pi * 3.0 + v * 1.6)
                c_grid[ix][iy] = cas_bm.verts.new(kit.g2b(gx, gy, gz_base + bounce + lobe_z))
        for ix in range(nx_c):
            for iy in range(ny_c):
                f = cas_bm.faces.new([c_grid[ix][iy], c_grid[ix + 1][iy], c_grid[ix + 1][iy + 1], c_grid[ix][iy + 1]])
                f.smooth = True
                u0, u1 = ix / float(nx_c), (ix + 1) / float(nx_c)
                v0, v1 = iy / float(ny_c), (iy + 1) / float(ny_c)
                for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    loop[uv_c].uv = uv
                    loop[col_c] = (1.0, 1.0, 0.0, 1.0)
        kit.merge_tmp_bm(bm, cas_bm, mat_idx=1, preserve_uv=True)

    # 3. Wide Foaming Plunge Pool & Billowing Mist Apron at local y=2.40m (sits at world Y=0.00m!)
    plunge_bm = bmesh.new()
    uv_p = plunge_bm.loops.layers.uv.new("UVMap")
    col_p = kit.ensure_vcol_layer(plunge_bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    n_rad, n_ring = 24, 5
    prx, prz = 6.2, 4.2
    p_cz = 4.10
    c_vert = plunge_bm.verts.new(kit.g2b(0.0, 2.74, p_cz))
    p_rings = []
    for ir in range(1, n_ring + 1):
        rf = ir / float(n_ring)
        gy = 2.74 - 0.34 * (rf ** 1.35)
        ring = []
        for ia in range(n_rad):
            ang = (2.0 * math.pi * ia) / n_rad
            gx = prx * rf * math.cos(ang)
            gz = p_cz + prz * rf * math.sin(ang)
            ring.append((plunge_bm.verts.new(kit.g2b(gx, gy, gz)), 0.5 + 0.5 * rf * math.cos(ang), 0.5 + 0.5 * rf * math.sin(ang)))
        p_rings.append(ring)
    for ia in range(n_rad):
        inext = (ia + 1) % n_rad
        v1, u1, w1 = p_rings[0][ia]
        v2, u2, w2 = p_rings[0][inext]
        f = plunge_bm.faces.new([c_vert, v1, v2])
        f.smooth = True
        for loop, uv in zip(f.loops, [(0.5, 0.5), (u1, w1), (u2, w2)]):
            loop[uv_p].uv = uv
            loop[col_p] = (1.0, 1.0, 1.0, 1.0)
    for ir in range(len(p_rings) - 1):
        r0, r1 = p_rings[ir], p_rings[ir + 1]
        for ia in range(n_rad):
            inext = (ia + 1) % n_rad
            v00, u00, w00 = r0[ia]
            v01, u01, w01 = r0[inext]
            v11, u11, w11 = r1[inext]
            v10, u10, w10 = r1[ia]
            f = plunge_bm.faces.new([v00, v10, v11, v01])
            f.smooth = True
            for loop, uv in zip(f.loops, [(u00, w00), (u10, w10), (u11, w11), (u01, w01)]):
                loop[uv_p].uv = uv
                loop[col_p] = (1.0, 1.0, 1.0, 1.0)
    kit.merge_tmp_bm(bm, plunge_bm, mat_idx=1, preserve_uv=True)

    obj = kit.finalize_mesh_object(
        "MaroCliffWaterfall",
        bm,
        mat_names,
        smooth_sharp_angle_deg=42.0,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=None,
        recalc_normals=False,
    )
    out_path = kit.export_glb([obj], "maro_cliff_waterfall.glb", expected_min_y=0.0, min_y_tol=0.01)
    if out_path.stat().st_size > 800 * 1024:
        raise RuntimeError(f"maro_cliff_waterfall.glb exceeds 800 KiB ({out_path.stat().st_size} bytes)")


# ---------------------------------------------------------------------------
# 6. maro_fallen_petals.glb (y <= 0.03m, min_y=0.000m)
# ---------------------------------------------------------------------------
def build_fallen_petals() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    uv0 = bm.loops.layers.uv.new("UVMap")
    uv2 = bm.loops.layers.uv.new("UV2")
    col = kit.ensure_vcol_layer(bm, default=(1.0, 0.90, 0.94, 1.0))
    palette = [
        (1.00, 0.90, 0.94),
        (1.00, 0.96, 0.92),
        (0.96, 0.82, 0.90),
        (0.98, 0.88, 0.96),
    ]
    for i in range(26):
        ang = (2.0 * math.pi * i) / 26.0 + 0.42 * (_hash01(i, 31) - 0.5)
        rad = 0.08 + 0.84 * math.sqrt((i + 0.5) / 26.0)
        cx = rad * math.cos(ang)
        cz = rad * math.sin(ang)
        gy = 0.000 if i == 0 else (0.003 + 0.012 * _hash01(i, 41))
        sz = 0.13 + 0.09 * _hash01(i, 53)
        h = sz * 0.5
        yaw = _hash01(i, 61) * math.pi * 2.0
        ca, sa = math.cos(yaw), math.sin(yaw)
        verts = []
        for lx, lz in ((-h, -h), (h, -h), (h, h), (-h, h)):
            vx = cx + lx * ca - lz * sa
            vz = cz + lx * sa + lz * ca
            vy = min(0.026, gy + 0.004 * (1.0 if lx * lz > 0 else 0.0))
            verts.append(bm.verts.new(kit.g2b(vx, vy, vz)))
        f = bm.faces.new(verts)
        f.smooth = True
        tint = palette[i % len(palette)]
        for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            loop[uv0].uv = uv
            loop[uv2].uv = (0.002, 0.002)
            loop[col] = (tint[0], tint[1], tint[2], 1.0)

    obj = kit.finalize_mesh_object(
        "MaroFallenPetals",
        bm,
        ["mat_foliage_blossom"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=None,
    )
    kit.export_glb([obj], "maro_fallen_petals.glb", expected_min_y=0.0, min_y_tol=0.005)


# ---------------------------------------------------------------------------
# 7. maro_lilypad_cluster.glb (y <= 0.06m, min_y=0.000m)
# ---------------------------------------------------------------------------
def build_lilypad_cluster() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    col = kit.ensure_vcol_layer(bm, default=(0.40, 0.76, 0.32, 1.0))
    # Uses mat_fabric_cream driven by crisp VCOL shading so notched lilypads & lotus petals render sharp & luminous
    pads = [
        (0.00, 0.00, 0.24, 0.4),
        (-0.34, 0.16, 0.19, 1.8),
        (0.32, 0.22, 0.21, 3.1),
        (-0.22, -0.32, 0.18, 4.4),
        (0.36, -0.24, 0.16, 5.2),
        (0.04, 0.42, 0.15, 2.3),
        (-0.48, -0.10, 0.14, 0.9),
    ]
    for p_idx, (px, pz, rad, yaw) in enumerate(pads):
        tmp = bmesh.new()
        col_t = kit.ensure_vcol_layer(tmp, default=(0.36, 0.72, 0.28, 1.0))
        c_v = tmp.verts.new(kit.g2b(px, 0.000 if p_idx == 0 else 0.004, pz))
        n_seg = 12
        notch_rad = 0.45
        ring = []
        for s in range(n_seg + 1):
            ang = yaw + notch_rad * 0.5 + (2.0 * math.pi - notch_rad) * (s / float(n_seg))
            curl_y = 0.014 + 0.006 * math.sin(s * 1.4)
            ring.append(tmp.verts.new(kit.g2b(px + rad * math.cos(ang), curl_y, pz + rad * math.sin(ang))))
        for s in range(n_seg):
            f = tmp.faces.new([c_v, ring[s], ring[s + 1]])
            f.smooth = True
            for loop in f.loops:
                is_center = loop.vert == c_v
                loop[col_t] = (0.24, 0.56, 0.22, 1.0) if is_center else (0.44, 0.80, 0.34, 1.0)
        kit.merge_tmp_bm(bm, tmp, mat_idx=0)

    # 2 delicate 6-petal waterlily blossoms (y <= 0.056m)
    for fx, fz, sc in ((-0.18, 0.08, 1.0), (0.22, -0.06, 0.82)):
        tmp_f = bmesh.new()
        col_f = kit.ensure_vcol_layer(tmp_f, default=(1.00, 0.90, 0.94, 1.0))
        c_bot = tmp_f.verts.new(kit.g2b(fx, 0.012, fz))
        for k in range(6):
            ang = (2.0 * math.pi * k) / 6.0 + 0.25
            ca, sa = math.cos(ang), math.sin(ang)
            tx, tz = -sa, ca
            p_mid = tmp_f.verts.new(kit.g2b(fx + 0.055 * sc * ca + 0.025 * sc * tx, 0.036 * sc, fz + 0.055 * sc * sa + 0.025 * sc * tz))
            p_mid2 = tmp_f.verts.new(kit.g2b(fx + 0.055 * sc * ca - 0.025 * sc * tx, 0.036 * sc, fz + 0.055 * sc * sa - 0.025 * sc * tz))
            p_tip = tmp_f.verts.new(kit.g2b(fx + 0.095 * sc * ca, 0.052 * sc, fz + 0.095 * sc * sa))
            f1 = tmp_f.faces.new([c_bot, p_mid2, p_tip, p_mid])
            f1.smooth = True
            for loop in f1.loops:
                loop[col_f] = (0.98, 0.72, 0.82, 1.0) if loop.vert == c_bot else (1.00, 0.94, 0.96, 1.0)
        # Golden center bud
        bud = bmesh.new()
        bmesh.ops.create_icosphere(bud, subdivisions=1, radius=0.022 * sc)
        bmesh.ops.translate(bud, vec=kit.g2b(fx, 0.036 * sc, fz), verts=bud.verts)
        kit.set_bm_vcol(bud, (1.00, 0.84, 0.28))
        kit.merge_tmp_bm(tmp_f, bud, mat_idx=0)
        kit.merge_tmp_bm(bm, tmp_f, mat_idx=0)

    obj = kit.finalize_mesh_object(
        "MaroLilypadCluster",
        bm,
        ["mat_fabric_cream"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=1.0,
        ground_ao_height=None,
    )
    kit.export_glb([obj], "maro_lilypad_cluster.glb", expected_min_y=0.0, min_y_tol=0.005)


def main() -> None:
    build_quay_railing()
    build_wooden_dock()
    build_sailboat_clean()
    build_windmill_clean()
    build_distant_hills()
    build_cliff_waterfall()
    build_fallen_petals()
    build_lilypad_cluster()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
