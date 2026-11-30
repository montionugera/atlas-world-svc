"""Phase 2D: Build Walk-In Townhouse / Guild Hall Body & Cutaway Roof GLBs (Blender 4.5 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - maro_townhouse_walkin_body.glb      (8.4m W x 6.8m D x 3.85m H, min_y=0.000m, open +Z 2.24m arch door)
  - maro_townhouse_walkin_roof.glb      (aligned at (0,0,0), y=3.32..8.45m, civic royal-indigo slate + ceiling joists)
  - maro_townhouse_terracotta_roof.glb  (aligned at (0,0,0), y=3.32..8.45m, warm terracotta roof + ceiling joists)
ZERO Boolean cutting — pure modular beveled wall piers, sills, lintels, scalloped eaves, and radial arch sectors.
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

# Canonical glTF coordinates -> Blender via kit.g2b(gx, gy_up, gz_front)
W_HALF = 4.20
D_HALF = 3.40
WALL_T = 0.36
PLINTH_H = 1.05
WALL_TOP = 3.85
DOOR_HALF_W = 0.96
DOOR_SPRING_Y = 1.32
DOOR_APEX_Y = 2.28  # spring_y + DOOR_HALF_W = 1.32 + 0.96 = 2.28m (M6 2.24m scale)


def _hash01(idx: int, seed: int = 0) -> float:
    x = ((idx + 1) * 1103515245 + (seed + 7) * 12345) & 0x7FFFFFFF
    return (x % 10007) / 10007.0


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
) -> None:
    cx = 0.5 * (gx0 + gx1)
    cy = 0.5 * (gy0 + gy1)
    cz = 0.5 * (gz0 + gz1)
    sx, sy, sz = abs(gx1 - gx0), abs(gz1 - gz0), abs(gy1 - gy0)
    kit.add_bm_box_beveled(
        bm,
        kit.g2b(cx, cy, cz),
        (sx, sy, sz),
        bevel=bevel,
        mat_idx=mat_idx,
        rot_euler_b=rot_euler_b,
        vcol_rgb=vcol_rgb,
    )


def _add_planar_glazing_pane(
    bm: bmesh.types.BMesh,
    center_b: Vector,
    ax_u: Vector,
    ax_v: Vector,
    ax_n: Vector,
    width: float,
    height: float,
    thickness: float,
    mat_idx: int,
) -> None:
    """Create an un-beveled window glass box with [0,1]x[0,1] UVs on front/back faces."""
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    bmesh.ops.scale(tmp, vec=(width, thickness, height), verts=tmp.verts)
    uv_layer = tmp.loops.layers.uv.new("UVMap")
    for f in tmp.faces:
        for loop in f.loops:
            co = loop.vert.co
            u = (co.x / max(width, 1e-4)) + 0.5
            v = (co.z / max(height, 1e-4)) + 0.5
            loop[uv_layer].uv = (u, v)

    rot_mat = Matrix((ax_u.normalized(), ax_n.normalized(), ax_v.normalized())).transposed().to_4x4()
    bmesh.ops.transform(tmp, matrix=rot_mat, verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=center_b, verts=tmp.verts)
    kit.set_tmp_vcol(tmp, (1.0, 1.0, 1.0))
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=True)


def _add_foliage_card(
    bm: bmesh.types.BMesh,
    center_b: Vector,
    ax_u: Vector,
    ax_v: Vector,
    card_nrm: Vector,
    width: float,
    height: float,
    cup_depth: float,
    mat_idx: int,
    h_sway: float,
    edge_flutter: float,
    vcol_rgb: tuple[float, float, float],
    subdiv_2x2: bool = True,
) -> None:
    """Add a cupped leaf/blossom card with UVMap [0..1], UV2 wind weights, and Col."""
    uv0_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    uv2_layer = bm.loops.layers.uv.get("UV2") or bm.loops.layers.uv.new("UV2")
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    u_n = ax_u.normalized()
    v_n = ax_v.normalized()
    n_n = card_nrm.normalized()
    hw = width * 0.5
    hh = height * 0.5
    rgba = (vcol_rgb[0], vcol_rgb[1], vcol_rgb[2], 1.0)

    if subdiv_2x2:
        grid = [[None] * 3 for _ in range(3)]
        uv_vals = (0.0, 0.5, 1.0)
        for gy in range(3):
            for gx in range(3):
                nx = gx - 1.0
                ny = gy - 1.0
                dist_norm = math.sqrt(nx * nx + ny * ny) / math.sqrt(2.0)
                cup = (1.0 - dist_norm * dist_norm) * cup_depth
                pos = center_b + u_n * (nx * hw) + v_n * (ny * hh) + n_n * cup
                grid[gy][gx] = bm.verts.new(pos)
        for qy in range(2):
            for qx in range(2):
                f = bm.faces.new([grid[qy][qx], grid[qy][qx + 1], grid[qy + 1][qx + 1], grid[qy + 1][qx]])
                f.material_index = mat_idx
                f.smooth = True
                for loop, (ix, iy) in zip(f.loops, ((qx, qy), (qx + 1, qy), (qx + 1, qy + 1), (qx, qy + 1))):
                    loop[uv0_layer].uv = (uv_vals[ix], uv_vals[iy])
                    edge_dist = math.sqrt((ix - 1) ** 2 + (iy - 1) ** 2) / math.sqrt(2.0)
                    loop[uv2_layer].uv = (h_sway, min(1.0, edge_flutter * (0.25 + 0.75 * edge_dist)))
                    loop[col_layer] = rgba
    else:
        corners = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
        verts = [bm.verts.new(center_b + u_n * (cx * hw) + v_n * (cy * hh)) for cx, cy in corners]
        f = bm.faces.new(verts)
        f.material_index = mat_idx
        f.smooth = True
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        for loop, uv in zip(f.loops, uvs):
            loop[uv0_layer].uv = uv
            loop[uv2_layer].uv = (h_sway, edge_flutter)
            loop[col_layer] = rgba


def _add_window_assembly(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    width: float,
    y0: float,
    y1: float,
    facing_dir_g: Vector,
    mats: dict[str, int],
    with_flower_box: bool = True,
    with_shutters: bool = True,
    shutter_w: float = 0.40,
    shutter_yaws_deg: tuple[float, float] = (6.5, 8.0),
    recess_n: float = -0.26,
    seed: int = 0,
) -> None:
    """Build >=0.30m deep-recessed mullioned window, carved stone sill, louvered shutters & leafy flower box."""
    n_g = facing_dir_g.normalized()
    t_g = Vector((-n_g.z, 0.0, n_g.x)).normalized()

    n_b = kit.g2b(n_g.x, 0.0, n_g.z).normalized()
    t_b = kit.g2b(t_g.x, 0.0, t_g.z).normalized()
    u_b = Vector((0.0, 0.0, 1.0))
    rot_mat = Matrix((t_b, n_b, u_b)).transposed().to_4x4()
    rot_eul = rot_mat.to_euler("XYZ")

    def place_local(
        lu: float,
        ln: float,
        lz: float,
        su: float,
        sn: float,
        sz: float,
        bev: float,
        mat_k: str,
        local_tilt_u: float = 0.0,
        local_yaw_z: float = 0.0,
        pivot_lu: float | None = None,
        pivot_ln: float | None = None,
        vcol_rgb: tuple[float, float, float] | None = None,
    ) -> None:
        if abs(local_yaw_z) > 1e-5 and pivot_lu is not None and pivot_ln is not None:
            du = lu - pivot_lu
            dn = ln - pivot_ln
            cy, sy = math.cos(local_yaw_z), math.sin(local_yaw_z)
            ru = pivot_lu + du * cy - dn * sy
            rn = pivot_ln + du * sy + dn * cy
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * ru + n_b * rn + u_b * lz
            m_full = rot_mat @ Matrix.Rotation(local_yaw_z, 4, "Z")
            if abs(local_tilt_u) > 1e-5:
                m_full = m_full @ Matrix.Rotation(local_tilt_u, 4, "X")
            eul = m_full.to_euler("XYZ")
        else:
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lu + n_b * ln + u_b * lz
            if abs(local_tilt_u) > 1e-5:
                m_full = rot_mat @ Matrix.Rotation(local_tilt_u, 4, "X")
                eul = m_full.to_euler("XYZ")
            else:
                eul = rot_eul
        kit.add_bm_box_beveled(
            bm,
            pos_b,
            (su, sn, sz),
            bevel=bev,
            mat_idx=mats[mat_k],
            rot_euler_b=tuple(eul),
            vcol_rgb=vcol_rgb,
        )

    h = y1 - y0
    ym = 0.5 * (y0 + y1)

    # Carved beveled ashlar stone sill & twin stone corbel lugs beneath
    place_local(0.0, 0.07, y0 - 0.055, width + 0.30, 0.34, 0.12, 0.020, "ashlar", vcol_rgb=(0.98, 0.96, 0.92))
    place_local(0.0, 0.12, y0 - 0.005, width + 0.22, 0.14, 0.04, 0.0, "ashlar")
    for cx in (-width * 0.38, width * 0.38):
        place_local(cx, 0.07, y0 - 0.17, 0.12, 0.20, 0.13, 0.0, "ashlar", vcol_rgb=(0.92, 0.90, 0.87))

    # Top carved oak lintel hood & drip molding (+0.09m proud -> >=0.33m total reveal to glazing!)
    place_local(0.0, 0.04, y1 + 0.065, width + 0.28, 0.32, 0.13, 0.016, "oak")
    place_local(0.0, 0.09, y1 + 0.13, width + 0.34, 0.15, 0.055, 0.0, "oak")

    # Deep outer oak jambs spanning full recess
    jamb_depth = abs(recess_n) + 0.09
    jamb_center_n = 0.5 * (recess_n - 0.02 + 0.07)
    for sx in (-1.0, 1.0):
        place_local(sx * (width * 0.5 - 0.05), jamb_center_n, ym, 0.11, jamb_depth, h, 0.0, "oak")

    # Deep-recessed (>=0.30m behind outer trim) mullioned casement & glazing pane
    mullion_n = recess_n + 0.045
    place_local(0.0, mullion_n, ym, 0.042, 0.052, h - 0.08, 0.0, "oak")
    for tz in (y0 + h * 0.34, y0 + h * 0.67):
        place_local(0.0, mullion_n, tz, width - 0.10, 0.048, 0.042, 0.0, "oak")

    pane_center_b = kit.g2b(center_g.x, 0.0, center_g.z) + n_b * recess_n + u_b * ym
    _add_planar_glazing_pane(
        bm,
        pane_center_b,
        t_b,
        u_b,
        n_b,
        width - 0.14,
        h - 0.10,
        0.036,
        mats["glow"],
    )

    # Louvered wooden shutters with slightly varied yaw angles & 4 un-beveled slats per shutter
    if with_shutters:
        sh_w = shutter_w
        sh_h = h - 0.04
        for idx_s, sx in enumerate((-1.0, 1.0)):
            yaw_deg = shutter_yaws_deg[idx_s]
            # Swing outward (+n_b) around the hinge edge closest to the window
            hinge_u = sx * (width * 0.5 + 0.035)
            hinge_n = 0.045
            yaw_rad = sx * math.radians(yaw_deg)
            su_c = sx * (width * 0.5 + sh_w * 0.5 + 0.040)

            # Outer stile beveled, inner stile & rails un-beveled (saves tris while keeping outer edge crisp)
            for st_x in (-sh_w * 0.5 + 0.035, sh_w * 0.5 - 0.035):
                is_outer = (st_x * sx) > 0.0
                place_local(
                    su_c + st_x, hinge_n, ym, 0.065, 0.058, sh_h, 0.008 if is_outer else 0.0, "oak",
                    local_yaw_z=yaw_rad, pivot_lu=hinge_u, pivot_ln=hinge_n,
                )
            for rz in (y0 + 0.055, ym, y1 - 0.055):
                place_local(
                    su_c, hinge_n, rz, sh_w - 0.02, 0.058, 0.075, 0.0, "oak",
                    local_yaw_z=yaw_rad, pivot_lu=hinge_u, pivot_ln=hinge_n,
                )
            # Recessed solid backing board inside shutter frame for crisp panel shadow depth
            place_local(
                su_c, hinge_n - 0.012, ym, sh_w - 0.10, 0.018, sh_h - 0.12, 0.0, "oak",
                local_yaw_z=yaw_rad, pivot_lu=hinge_u, pivot_ln=hinge_n,
                vcol_rgb=(0.86, 0.84, 0.82),
            )
            # 4 un-beveled angled louver slats (2 upper bay, 2 lower bay)
            for frac in (0.18, 0.34, 0.66, 0.82):
                lz = y0 + 0.11 + frac * (sh_h - 0.22)
                place_local(
                    su_c, hinge_n + 0.004, lz, sh_w - 0.12, 0.044, 0.024, 0.0, "oak",
                    local_tilt_u=math.radians(24.0),
                    local_yaw_z=yaw_rad, pivot_lu=hinge_u, pivot_ln=hinge_n,
                )
            # Wrought-iron strap hinges (un-beveled slim straps)
            if "iron" in mats:
                hinge_x = su_c - sx * (sh_w * 0.22)
                for hz in (y0 + sh_h * 0.22, y0 + sh_h * 0.78):
                    place_local(
                        hinge_x, hinge_n + 0.030, hz, sh_w * 0.56, 0.014, 0.032, 0.0, "iron",
                        local_yaw_z=yaw_rad, pivot_lu=hinge_u, pivot_ln=hinge_n,
                    )

    # Window flower box with cupped ivy & blossom cards (zero icosphere blobs!)
    if with_flower_box and "ivy" in mats and "blossom" in mats:
        box_w = width + 0.10
        place_local(0.0, 0.19, y0 - 0.22, box_w, 0.26, 0.20, 0.012, "oak")
        for bx in (-box_w * 0.35, box_w * 0.35):
            place_local(bx, 0.14, y0 - 0.38, 0.09, 0.18, 0.16, 0.0, "oak")

        # Trailing & upright cupped ivy sprigs
        for k in range(5):
            frac = (k - 2) / 2.0
            lx = frac * (box_w * 0.36) + (_hash01(k, seed + 3) - 0.5) * 0.06
            drape_z = -0.07 if k in (0, 3) else 0.03
            fwd_n = 0.27 if k in (0, 3) else 0.19
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lx + n_b * fwd_n + u_b * (y0 - 0.08 + drape_z)
            tilt = n_b * (0.65 if k in (0, 3) else 0.35) + u_b * (0.25 if k in (0, 3) else 0.75)
            card_n = (tilt + t_b * ((_hash01(k, seed + 11) - 0.5) * 0.45)).normalized()
            ax_u = (t_b + n_b * ((_hash01(k, seed + 19) - 0.5) * 0.35)).normalized()
            ax_v = card_n.cross(ax_u).normalized()
            ax_u = ax_v.cross(card_n).normalized()
            col_i = (0.72 + 0.24 * _hash01(k, seed + 23), 0.84 + 0.16 * _hash01(k, seed + 29), 0.68)
            _add_foliage_card(
                bm, pos_b, ax_u, ax_v, card_n,
                width=0.34, height=0.32, cup_depth=0.045,
                mat_idx=mats["ivy"], h_sway=0.18, edge_flutter=0.45, vcol_rgb=col_i, subdiv_2x2=False,
            )

        # Blossom accent sprigs
        for k in range(3):
            lx = (k - 1) * (box_w * 0.28) + (_hash01(k, seed + 41) - 0.5) * 0.08
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lx + n_b * 0.21 + u_b * (y0 - 0.01)
            card_n = (n_b * 0.55 + u_b * 0.80 + t_b * ((_hash01(k, seed + 47) - 0.5) * 0.35)).normalized()
            ax_u = t_b.cross(card_n).normalized() if abs(t_b.dot(card_n)) < 0.9 else u_b.cross(card_n).normalized()
            ax_v = card_n.cross(ax_u).normalized()
            col_b = (1.00, 0.86 + 0.10 * (k % 2), 0.90 + 0.06 * (k % 2))
            _add_foliage_card(
                bm, pos_b, ax_u, ax_v, card_n,
                width=0.28, height=0.28, cup_depth=0.035,
                mat_idx=mats["blossom"], h_sway=0.20, edge_flutter=0.50, vcol_rgb=col_b, subdiv_2x2=False,
            )


def _add_flat_band_ring(
    bm: bmesh.types.BMesh,
    outer_r: float,
    inner_r: float,
    half_t: float,
    segments: int,
    center_b: tuple[float, float, float],
    mat_idx: int,
    rot_matrix: Matrix | None = None,
) -> None:
    """Build a crisp un-beveled rectangular-section band ring (40 tris at segments=10)."""
    tmp = bmesh.new()
    section = [
        (inner_r, -half_t),
        (outer_r, -half_t),
        (outer_r, half_t),
        (inner_r, half_t),
    ]
    rings = []
    for s in range(segments):
        ang = (2.0 * math.pi * s) / segments
        ca, sa = math.cos(ang), math.sin(ang)
        rings.append([tmp.verts.new((r * ca, r * sa, z)) for (r, z) in section])
    for s in range(segments):
        sn = (s + 1) % segments
        for k in range(4):
            kn = (k + 1) % 4
            tmp.faces.new([rings[s][k], rings[sn][k], rings[sn][kn], rings[s][kn]])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if rot_matrix is not None:
        bmesh.ops.transform(tmp, matrix=rot_matrix, verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=Vector(center_b), verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = False
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx)


def _add_coopered_barrel(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    radius: float,
    height: float,
    mat_oak: int,
    mat_iron: int,
    segments: int = 10,
    hoop_fracs: tuple[tuple[float, float], ...] = ((0.12, 0.89), (0.34, 0.99), (0.66, 0.99), (0.88, 0.89)),
) -> None:
    """Build a coopered oak barrel with un-beveled iron hoops grounded at center_g.y."""
    cb = kit.g2b(center_g.x, center_g.y, center_g.z)
    prof = [
        (radius * 0.78, 0.00),
        (radius * 0.88, height * 0.14),
        (radius * 0.98, height * 0.35),
        (radius * 1.00, height * 0.50),
        (radius * 0.98, height * 0.65),
        (radius * 0.88, height * 0.86),
        (radius * 0.78, height),
    ]
    kit.add_bm_lathe(bm, prof, segments=segments, center_b=(cb.x, cb.y, cb.z), mat_idx=mat_oak, smooth=True)
    for hf, hr in hoop_fracs:
        r_hoop = radius * hr
        _add_flat_band_ring(
            bm,
            outer_r=r_hoop + 0.013,
            inner_r=r_hoop - 0.005,
            half_t=0.017,
            segments=segments,
            center_b=(cb.x, cb.y, cb.z + height * hf),
            mat_idx=mat_iron,
        )


def _add_oak_chair(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    yaw_rad: float,
    mat_oak: int,
) -> None:
    """Build a grounded carved oak tavern/reading chair at center_g (y=floor)."""
    rm = Matrix.Rotation(yaw_rad, 3, "Z")
    cb = kit.g2b(center_g.x, center_g.y, center_g.z)

    def cbox(lx: float, ly_g: float, lz_g: float, sx: float, sy_d: float, sz_h: float, bev: float = 0.0) -> None:
        off = rm @ kit.g2b(lx, ly_g, lz_g)
        kit.add_bm_box_beveled(bm, cb + off, (sx, sy_d, sz_h), bevel=bev, mat_idx=mat_oak, rot_euler_b=(0.0, 0.0, yaw_rad))

    for sx in (-0.18, 0.18):
        for sz in (-0.18, 0.18):
            h_leg = 0.92 if sz < 0 else 0.44
            cbox(sx, h_leg * 0.5, sz, 0.055, 0.055, h_leg, 0.0)
    cbox(0.0, 0.44, 0.0, 0.44, 0.44, 0.045, 0.008)
    cbox(0.0, 0.88, -0.18, 0.42, 0.045, 0.08, 0.0)
    cbox(0.0, 0.64, -0.18, 0.36, 0.035, 0.045, 0.0)
    for bx in (-0.09, 0.0, 0.09):
        cbox(bx, 0.72, -0.18, 0.04, 0.03, 0.36, 0.0)


def _add_potted_plant(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    pot_r: float,
    pot_h: float,
    pot_col: tuple[float, float, float],
    mats: dict[str, int],
    seed: int,
    card_scale: float = 1.0,
) -> None:
    """Add a stone/terracotta-tinted porch pot with cupped ivy & blossom sprigs."""
    cb = kit.g2b(center_g.x, center_g.y, center_g.z)
    prof = [
        (pot_r * 0.72, 0.0),
        (pot_r * 0.96, pot_h * 0.78),
        (pot_r * 1.08, pot_h * 0.84),
        (pot_r * 1.08, pot_h),
        (pot_r * 0.86, pot_h),
        (pot_r * 0.84, pot_h * 0.82),
    ]
    kit.add_bm_lathe(bm, prof, segments=8, center_b=(cb.x, cb.y, cb.z), mat_idx=mats["plinth"], smooth=False, vcol_rgb=pot_col)

    for k in range(4):
        ang = (2.0 * math.pi * k) / 4.0 + seed * 0.7
        dir_xy = Vector((math.cos(ang), math.sin(ang), 0.0))
        pos_b = cb + Vector((0.0, 0.0, pot_h + 0.08 * card_scale)) + dir_xy * (pot_r * 0.55)
        card_n = (dir_xy * 0.70 + Vector((0.0, 0.0, 0.72))).normalized()
        ax_u = Vector((-math.sin(ang), math.cos(ang), 0.0))
        ax_v = card_n.cross(ax_u).normalized()
        _add_foliage_card(
            bm, pos_b, ax_u, ax_v, card_n,
            width=0.30 * card_scale, height=0.28 * card_scale, cup_depth=0.04 * card_scale,
            mat_idx=mats["ivy"], h_sway=0.12, edge_flutter=0.40,
            vcol_rgb=(0.76, 0.88, 0.68), subdiv_2x2=False,
        )
    for k in range(2):
        ang = k * math.pi + seed * 0.9 + 0.4
        pos_b = cb + Vector((math.cos(ang) * 0.06 * card_scale, math.sin(ang) * 0.06 * card_scale, pot_h + 0.16 * card_scale))
        card_n = Vector((math.cos(ang) * 0.45, math.sin(ang) * 0.45, 0.85)).normalized()
        ax_u = Vector((-math.sin(ang), math.cos(ang), 0.0))
        ax_v = card_n.cross(ax_u).normalized()
        _add_foliage_card(
            bm, pos_b, ax_u, ax_v, card_n,
            width=0.24 * card_scale, height=0.24 * card_scale, cup_depth=0.03 * card_scale,
            mat_idx=mats["blossom"], h_sway=0.14, edge_flutter=0.45,
            vcol_rgb=(1.0, 0.88 + 0.08 * k, 0.92), subdiv_2x2=False,
        )


def _add_climbing_ivy(bm: bmesh.types.BMesh, mats: dict[str, int]) -> None:
    """Add 36 varied climbing mat_ivy leaf cards & forked woody stems on front-west & front-east corners."""
    vine_paths = [
        [kit.g2b(-4.12, 0.08, 3.43), kit.g2b(-3.98, 1.05, 3.44), kit.g2b(-3.84, 2.15, 3.44), kit.g2b(-3.68, 3.22, 3.43)],
        [kit.g2b(-3.96, 0.12, 3.43), kit.g2b(-4.22, 0.92, 3.45), kit.g2b(-4.29, 1.85, 3.22)],
        [kit.g2b(4.06, 0.08, 3.43), kit.g2b(3.96, 0.72, 3.45), kit.g2b(4.14, 1.48, 3.44), kit.g2b(4.22, 2.24, 3.36)],
        [kit.g2b(3.86, 0.12, 3.43), kit.g2b(3.62, 0.56, 3.45), kit.g2b(3.56, 0.94, 3.44)],
    ]
    for path in vine_paths:
        radii = [0.021, 0.016, 0.012, 0.008][: len(path)]
        kit.add_bm_tube(bm, path, radii, segments=4, mat_idx=mats["oak"], smooth=False, vcol_rgb=(0.56, 0.50, 0.44))

    # 36 varied-size (0.22..0.44m) cupped ivy cards across front-west & front-east plinth/post
    ivy_nodes = [
        # Front-west corner (22 cards)
        (-4.16, 0.24, 3.48, -0.25, 0.96, 0.36, 0.10),
        (-3.94, 0.32, 3.49, 0.10, 0.99, 0.42, 0.20),
        (-3.72, 0.26, 3.48, 0.20, 0.98, 0.28, 0.20),
        (-4.28, 0.46, 3.36, -0.88, 0.48, 0.35, 0.25),
        (-4.08, 0.58, 3.50, -0.15, 0.98, 0.44, 0.30),
        (-3.82, 0.68, 3.49, 0.18, 0.98, 0.34, 0.35),
        (-3.62, 0.52, 3.48, 0.22, 0.97, 0.26, 0.25),
        (-4.30, 0.88, 3.24, -0.94, 0.34, 0.38, 0.40),
        (-4.12, 0.96, 3.50, -0.20, 0.98, 0.42, 0.45),
        (-3.88, 1.04, 3.51, 0.12, 0.99, 0.36, 0.50),
        (-3.68, 1.18, 3.49, 0.15, 0.98, 0.30, 0.52),
        (-4.28, 1.38, 3.44, -0.78, 0.62, 0.40, 0.55),
        (-4.02, 1.48, 3.51, 0.05, 0.99, 0.36, 0.60),
        (-3.76, 1.62, 3.48, 0.20, 0.98, 0.28, 0.62),
        (-4.31, 1.82, 3.18, -0.96, 0.28, 0.34, 0.65),
        (-4.14, 1.94, 3.52, -0.22, 0.97, 0.40, 0.70),
        (-3.88, 2.08, 3.49, 0.14, 0.99, 0.32, 0.75),
        (-4.22, 2.38, 3.48, -0.55, 0.83, 0.38, 0.80),
        (-3.96, 2.52, 3.50, 0.08, 0.99, 0.34, 0.84),
        (-3.74, 2.74, 3.48, 0.16, 0.98, 0.25, 0.88),
        (-4.08, 2.98, 3.50, -0.18, 0.98, 0.34, 0.92),
        (-3.82, 3.26, 3.49, 0.12, 0.99, 0.24, 0.96),
        # Front-east plinth & corner post (14 cards, avoiding east shutter at x<=3.75 for y>1.04)
        (3.58, 0.26, 3.48, -0.18, 0.98, 0.32, 0.15),
        (3.82, 0.30, 3.49, 0.05, 0.99, 0.40, 0.22),
        (4.08, 0.28, 3.48, 0.24, 0.97, 0.35, 0.28),
        (3.66, 0.56, 3.49, -0.12, 0.99, 0.28, 0.34),
        (3.94, 0.62, 3.50, 0.15, 0.98, 0.42, 0.40),
        (4.24, 0.54, 3.38, 0.78, 0.62, 0.34, 0.42),
        (3.56, 0.86, 3.48, -0.16, 0.98, 0.24, 0.46),
        (3.86, 0.94, 3.50, 0.10, 0.99, 0.38, 0.52),
        (4.28, 0.92, 3.24, 0.92, 0.38, 0.36, 0.56),
        (4.06, 1.24, 3.50, 0.22, 0.97, 0.36, 0.64),
        (4.26, 1.46, 3.44, 0.72, 0.69, 0.34, 0.70),
        (3.98, 1.72, 3.50, 0.18, 0.98, 0.30, 0.78),
        (4.24, 1.96, 3.36, 0.84, 0.54, 0.28, 0.86),
        (4.10, 2.24, 3.48, 0.32, 0.95, 0.22, 0.94),
    ]
    palette_stops = [
        (0.66, 0.78, 0.58),  # deep cool forest ivy
        (0.74, 0.88, 0.64),  # mid emerald
        (0.84, 0.94, 0.68),  # sunlit leaf green
        (0.96, 0.98, 0.66),  # warm gold-tip highlight
        (0.78, 0.86, 0.60),  # olive-green accent
    ]
    for idx, (gx, gy, gz, ngx, ngz, sz, sun_t) in enumerate(ivy_nodes):
        pos_b = kit.g2b(gx, gy, gz)
        card_n = kit.g2b(ngx, 0.18, ngz).normalized()
        roll = (_hash01(idx, 91) - 0.5) * 0.9
        ref_up = Vector((0.0, 0.0, 1.0))
        ax_u = ref_up.cross(card_n).normalized()
        ax_v = card_n.cross(ax_u).normalized()
        cr, sr = math.cos(roll), math.sin(roll)
        ru = (ax_u * cr + ax_v * sr).normalized()
        rv = (ax_v * cr - ax_u * sr).normalized()

        base_c = palette_stops[idx % len(palette_stops)]
        col_i = (
            min(1.0, base_c[0] * (0.86 + 0.24 * sun_t)),
            min(1.0, base_c[1] * (0.88 + 0.18 * sun_t)),
            min(1.0, base_c[2] * (0.86 + 0.16 * sun_t)),
        )
        h_sway = max(0.05, min(0.45, (gy - 0.15) / 4.0))
        _add_foliage_card(
            bm, pos_b, ru, rv, card_n,
            width=sz, height=sz * 0.94, cup_depth=sz * 0.12,
            mat_idx=mats["ivy"], h_sway=h_sway, edge_flutter=0.55,
            vcol_rgb=col_i, subdiv_2x2=False,
        )


def _bake_metal_sheen_vcol(bm: bmesh.types.BMesh, mat_indices: set[int]) -> None:
    """Apply smooth vertical + radial sheen Col (0.84..1.00) to metal faces so COLOR_0 ptp > 0."""
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    for m_idx in sorted(mat_indices):
        faces = [f for f in bm.faces if f.material_index == m_idx]
        if not faces:
            continue
        zs = [v.co.z for f in faces for v in f.verts]
        xs = [v.co.x for f in faces for v in f.verts]
        ys = [v.co.y for f in faces for v in f.verts]
        z_lo, z_hi = min(zs), max(zs)
        z_span = max(z_hi - z_lo, 0.15)
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        r_max = max(max(math.hypot(v.co.x - cx, v.co.y - cy) for f in faces for v in f.verts), 0.15)
        for f in faces:
            for loop in f.loops:
                co = loop.vert.co
                tz = max(0.0, min(1.0, (co.z - z_lo) / z_span))
                tr = max(0.0, min(1.0, math.hypot(co.x - cx, co.y - cy) / r_max))
                ripple = 0.5 + 0.5 * math.sin(co.x * 4.2 + co.y * 3.7 + co.z * 5.1)
                sheen = 0.84 + 0.08 * tz + 0.04 * tr + 0.04 * ripple
                c = loop[col_layer]
                loop[col_layer] = (
                    max(0.0, min(1.0, c[0] * sheen)),
                    max(0.0, min(1.0, c[1] * sheen)),
                    max(0.0, min(1.0, c[2] * (sheen * 0.985))),
                    c[3],
                )


def _add_oak_peg(bm: bmesh.types.BMesh, gx: float, gy: float, gz: float, axis_g: str, mat_oak: int) -> None:
    """Add a 0.04m wooden joinery peg protruding cleanly at timber mortise joints."""
    if axis_g == "z":
        _box_g(bm, gx - 0.02, gx + 0.02, gy - 0.02, gy + 0.02, gz - 0.025, gz + 0.025, bevel=0.0, mat_idx=mat_oak, vcol_rgb=(0.74, 0.68, 0.62))
    else:
        _box_g(bm, gx - 0.025, gx + 0.025, gy - 0.02, gy + 0.02, gz - 0.02, gz + 0.02, bevel=0.0, mat_idx=mat_oak, vcol_rgb=(0.74, 0.68, 0.62))


def _add_coursed_plinth_x(
    bm: bmesh.types.BMesh,
    x_splits_courses: tuple[tuple[float, ...], ...],
    z0: float,
    z1: float,
    mat_plinth: int,
    seed_base: int,
    z_inset_cap0: float,
    z_inset_cap1: float,
) -> None:
    """Build 3 running-bond courses of beveled ashlar plinth blocks (y=0.00..0.99) plus recessed sill backing."""
    course_ys = ((0.00, 0.33), (0.33, 0.66), (0.66, 0.99))
    for ci, ((y0, y1), splits) in enumerate(zip(course_ys, x_splits_courses)):
        for bi in range(len(splits) - 1):
            bx0, bx1 = splits[bi], splits[bi + 1]
            t = _hash01(ci * 31 + bi, seed_base)
            lum = 0.86 + 0.14 * t
            warm = (_hash01(ci * 17 + bi, seed_base + 53) - 0.5) * 0.03
            vcol = (
                min(1.0, lum + warm),
                min(1.0, lum * 0.985 + warm * 0.4),
                max(0.0, lum * 0.96 - warm * 0.6),
            )
            _box_g(bm, bx0, bx1, y0, y1, z0, z1, bevel=0.004, mat_idx=mat_plinth, vcol_rgb=vcol)
    _box_g(bm, x_splits_courses[0][0], x_splits_courses[0][-1], 0.98, PLINTH_H, z_inset_cap0, z_inset_cap1, bevel=0.0, mat_idx=mat_plinth, vcol_rgb=(0.88, 0.86, 0.83))


def _add_coursed_plinth_z(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    z_splits_courses: tuple[tuple[float, ...], ...],
    mat_plinth: int,
    seed_base: int,
    x_inset_cap0: float,
    x_inset_cap1: float,
) -> None:
    """Build 3 running-bond courses of beveled ashlar plinth blocks along Z (y=0.00..0.99)."""
    course_ys = ((0.00, 0.33), (0.33, 0.66), (0.66, 0.99))
    for ci, ((y0, y1), splits) in enumerate(zip(course_ys, z_splits_courses)):
        for bi in range(len(splits) - 1):
            bz0, bz1 = splits[bi], splits[bi + 1]
            t = _hash01(ci * 31 + bi, seed_base)
            lum = 0.86 + 0.14 * t
            warm = (_hash01(ci * 17 + bi, seed_base + 53) - 0.5) * 0.03
            vcol = (
                min(1.0, lum + warm),
                min(1.0, lum * 0.985 + warm * 0.4),
                max(0.0, lum * 0.96 - warm * 0.6),
            )
            _box_g(bm, x0, x1, y0, y1, bz0, bz1, bevel=0.004, mat_idx=mat_plinth, vcol_rgb=vcol)
    _box_g(bm, x_inset_cap0, x_inset_cap1, 0.98, PLINTH_H, z_splits_courses[0][0], z_splits_courses[0][-1], bevel=0.0, mat_idx=mat_plinth, vcol_rgb=(0.88, 0.86, 0.83))


def build_townhouse_body() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = [
        "mat_stone_plinth",     # 0: ground plinth, water-table, door arch/jambs, threshold, pots
        "mat_ashlar",           # 1: carved window sills/corbels, interior fireplace stone
        "mat_plaster",          # 2: upper warm cream walls
        "mat_oak_timber",       # 3: thickened timbers, corbels, pegs, shutters, doors, interior wood
        "mat_cobble",           # 4: interior floor
        "mat_brass",            # 5: handles, mantel shield, candle holders, guild emblem, cup
        "mat_window_glow",      # 6: recessed window glazing ONLY
        "mat_ember_flame",      # 7: fireplace embers/flames + candle flames
        "mat_fabric_cream",     # 8: VCOL-tinted rug, book clusters, open ledger, guild sign face
        "mat_wrought_iron",     # 9: shutter hinges, guild bracket, fire-dogs, barrel hoops
        "mat_ivy",              # 10: climbing wall ivy + window-box/pot greenery
        "mat_foliage_blossom",  # 11: window-box & porch-pot blossom clusters
    ]
    mats = {
        "plinth": 0, "ashlar": 1, "plaster": 2, "oak": 3, "cobble": 4,
        "brass": 5, "glow": 6, "ember": 7, "cream": 8, "iron": 9,
        "ivy": 10, "blossom": 11,
    }

    z_front_out = D_HALF            # +3.40
    z_front_in = D_HALF - WALL_T    # +3.04
    z_back_in = -D_HALF + WALL_T    # -3.04
    z_back_out = -D_HALF            # -3.40
    x_left_out = -W_HALF            # -4.20
    x_left_in = -W_HALF + WALL_T    # -3.84
    x_right_in = W_HALF - WALL_T    # +3.84
    x_right_out = W_HALF            # +4.20

    # 1. Grounded Interior Cobble Floor (y=0.00..0.06m), Stepped Welcome Flagstone Apron & Entry Threshold
    _box_g(bm, -W_HALF + 0.08, W_HALF - 0.08, 0.00, 0.06, z_back_out + 0.08, z_front_out - 0.08, bevel=0.008, mat_idx=mats["cobble"])
    _box_g(bm, -1.52, 1.52, 0.00, 0.032, z_front_out + 0.04, z_front_out + 0.68, bevel=0.014, mat_idx=mats["plinth"], vcol_rgb=(0.90, 0.88, 0.85))
    _box_g(bm, -1.32, 1.32, 0.00, 0.06, z_front_in - 0.04, z_front_out + 0.48, bevel=0.015, mat_idx=mats["plinth"], vcol_rgb=(0.94, 0.92, 0.89))
    _box_g(bm, -0.82, 0.82, 0.060, 0.072, 1.85, 2.85, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.68, 0.36, 0.24))

    # 2. Front Wall (z = +3.04..+3.40) with left/right windows & open 2.24m semicircular arched doorway
    r_out = DOOR_HALF_W + 0.15  # 1.11m slim surround
    arch_top_y = DOOR_SPRING_Y + r_out  # 2.43m

    _add_coursed_plinth_x(
        bm,
        (
            (x_left_out, -3.45, -2.68, -1.90, -r_out),
            (x_left_out, -3.62, -2.96, -2.30, -1.68, -r_out),
            (x_left_out, -3.40, -2.62, -1.86, -r_out),
        ),
        z_front_in, z_front_out, mats["plinth"], seed_base=101,
        z_inset_cap0=z_front_in, z_inset_cap1=z_front_out - 0.015,
    )
    _box_g(bm, x_left_in, -3.33, PLINTH_H, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
    _box_g(bm, -2.03, -r_out, PLINTH_H, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(1.00, 0.99, 0.96))
    _box_g(bm, -3.33, -2.03, 2.65, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.96, 0.94, 0.91))

    _add_coursed_plinth_x(
        bm,
        (
            (r_out, 1.92, 2.70, 3.46, x_right_out),
            (r_out, 1.68, 2.34, 3.00, 3.63, x_right_out),
            (r_out, 1.88, 2.66, 3.44, x_right_out),
        ),
        z_front_in, z_front_out, mats["plinth"], seed_base=203,
        z_inset_cap0=z_front_in, z_inset_cap1=z_front_out - 0.015,
    )
    _box_g(bm, r_out, 2.03, PLINTH_H, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
    _box_g(bm, 3.33, x_right_in, PLINTH_H, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.95))
    _box_g(bm, 2.03, 3.33, 2.65, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.95, 0.93, 0.90))

    # Slim 0.15m stone doorway jamb pilasters, stepped plinth bases, proud keystone + hood-mold (0.47m depth >= 0.30m!)
    arch_z0 = z_front_in - 0.06   # 2.98
    arch_z1 = z_front_out + 0.05  # 3.45
    for sx in (-1.0, 1.0):
        jx0 = min(sx * DOOR_HALF_W, sx * r_out)
        jx1 = max(sx * DOOR_HALF_W, sx * r_out)
        _box_g(bm, jx0, jx1, 0.00, DOOR_SPRING_Y, arch_z0, arch_z1, bevel=0.012, mat_idx=mats["plinth"], vcol_rgb=(0.94, 0.92, 0.90))
        # Stepped jamb plinth base (y=0.00..0.38, strictly >= DOOR_HALF_W so doorway opening stays clear)
        bx0 = min(sx * DOOR_HALF_W, sx * (r_out + 0.045))
        bx1 = max(sx * DOOR_HALF_W, sx * (r_out + 0.045))
        _box_g(bm, bx0, bx1, 0.00, 0.22, arch_z0 - 0.02, arch_z1 + 0.045, bevel=0.012, mat_idx=mats["plinth"], vcol_rgb=(0.88, 0.86, 0.84))
        cx0 = min(sx * DOOR_HALF_W, sx * (r_out + 0.025))
        cx1 = max(sx * DOOR_HALF_W, sx * (r_out + 0.025))
        _box_g(bm, cx0, cx1, 0.22, 0.38, arch_z0 - 0.01, arch_z1 + 0.025, bevel=0.010, mat_idx=mats["plinth"], vcol_rgb=(0.92, 0.90, 0.88))

    n_arch = 13
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    for k in range(n_arch):
        a0 = math.pi * k / n_arch
        a1 = math.pi * (k + 1) / n_arch
        is_keystone = (k == 6)
        kr_out = r_out + 0.05 if is_keystone else r_out
        kz1 = arch_z1 + 0.05 if is_keystone else arch_z1
        ix0, iy0 = DOOR_HALF_W * math.cos(a0), DOOR_SPRING_Y + DOOR_HALF_W * math.sin(a0)
        ix1, iy1 = DOOR_HALF_W * math.cos(a1), DOOR_SPRING_Y + DOOR_HALF_W * math.sin(a1)
        ox0, oy0 = kr_out * math.cos(a0), DOOR_SPRING_Y + kr_out * math.sin(a0)
        ox1, oy1 = kr_out * math.cos(a1), DOOR_SPRING_Y + kr_out * math.sin(a1)
        pts_2d = [(ix0, iy0), (ox0, oy0), (ox1, oy1), (ix1, iy1)]
        v_tone = 0.88 + 0.14 * _hash01(k, 17)
        if is_keystone:
            v_tone = min(1.0, v_tone + 0.05)
        kit.add_bm_prism_extrude(
            bm, pts_2d, arch_z0, kz1, bevel=0.010, mat_idx=mats["plinth"], rot_matrix=rot_xz,
            vcol_rgb=(v_tone, v_tone * 0.99, v_tone * 0.97),
        )
        # Carved ashlar hood-mold ring framing the voussoirs
        if not is_keystone:
            hm_in = r_out - 0.01
            hm_out = r_out + 0.065
            pts_hm = [
                (hm_in * math.cos(a0), DOOR_SPRING_Y + hm_in * math.sin(a0)),
                (hm_out * math.cos(a0), DOOR_SPRING_Y + hm_out * math.sin(a0)),
                (hm_out * math.cos(a1), DOOR_SPRING_Y + hm_out * math.sin(a1)),
                (hm_in * math.cos(a1), DOOR_SPRING_Y + hm_in * math.sin(a1)),
            ]
            kit.add_bm_prism_extrude(
                bm, pts_hm, z_front_out - 0.01, arch_z1 + 0.025, bevel=0.008, mat_idx=mats["ashlar"], rot_matrix=rot_xz,
                vcol_rgb=(0.95, 0.93, 0.90),
            )
    for sx in (-1.0, 1.0):
        tx0 = min(sx * (r_out - 0.01), sx * (r_out + 0.10))
        tx1 = max(sx * (r_out - 0.01), sx * (r_out + 0.10))
        _box_g(bm, tx0, tx1, DOOR_SPRING_Y - 0.04, DOOR_SPRING_Y + 0.04, z_front_out - 0.01, arch_z1 + 0.025, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.94, 0.92, 0.89))

    _box_g(bm, -r_out, r_out, arch_top_y, WALL_TOP, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.94))
    r_sp_arc = r_out - 0.02
    for sx in (-1.0, 1.0):
        pts_sp = [
            (sx * r_out, DOOR_SPRING_Y),
            (sx * r_out, arch_top_y),
            (0.0, arch_top_y),
        ]
        for deg in (75.0, 60.0, 45.0, 30.0, 15.0):
            rad = math.radians(deg)
            pts_sp.append((sx * r_sp_arc * math.cos(rad), DOOR_SPRING_Y + r_sp_arc * math.sin(rad)))
        if sx < 0:
            pts_sp = list(reversed(pts_sp))
        kit.add_bm_prism_extrude(bm, pts_sp, z_front_in, z_front_out, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=(0.99 if sx < 0 else 0.96, 0.97 if sx < 0 else 0.94, 0.94 if sx < 0 else 0.91))

    # 3. Back Wall (z = -3.40..-3.04; plaster stops at x_left_in..x_right_in to avoid corner overlap)
    back_c0 = tuple(round(x_left_out + i * (2.0 * W_HALF / 11.0), 4) for i in range(12))
    back_c1 = (-4.20, -3.55, -2.85, -2.15, -1.45, -0.75, 0.0, 0.75, 1.45, 2.15, 2.85, 3.55, 4.20)
    _add_coursed_plinth_x(
        bm,
        (back_c0, back_c1, back_c0),
        z_back_out, z_back_in, mats["plinth"], seed_base=307,
        z_inset_cap0=z_back_out + 0.015, z_inset_cap1=z_back_in,
    )
    _box_g(bm, x_left_in, x_right_in, PLINTH_H, WALL_TOP, z_back_out, z_back_in, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.96, 0.94, 0.91))

    # 4. Left & Right Side Walls with recessed window [-0.75..+0.75] y=[1.05..2.65] (full Z span -> 0 overlap at z=+-3.04!)
    side_c0 = tuple(round(z_back_in + i * ((z_front_in - z_back_in) / 8.0), 4) for i in range(9))
    side_c1 = (-3.04, -2.42, -1.72, -1.04, -0.34, 0.34, 1.04, 1.72, 2.42, 3.04)
    for idx_w, (x0, x1) in enumerate(((x_left_out, x_left_in), (x_right_in, x_right_out))):
        _add_coursed_plinth_z(
            bm,
            x0, x1,
            (side_c0, side_c1, side_c0),
            mats["plinth"], seed_base=409 + idx_w * 97,
            x_inset_cap0=x0 + (0.015 if idx_w == 0 else 0.0),
            x_inset_cap1=x1 - (0.015 if idx_w == 1 else 0.0),
        )
        _box_g(bm, x0, x1, PLINTH_H, WALL_TOP, z_back_out, -0.75, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98 - 0.02 * idx_w, 0.96 - 0.01 * idx_w, 0.93))
        _box_g(bm, x0, x1, PLINTH_H, WALL_TOP, 0.75, z_front_out, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.96 + 0.03 * idx_w, 0.95 + 0.02 * idx_w, 0.92))
        _box_g(bm, x0, x1, 2.65, WALL_TOP, -0.75, 0.75, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.99 - 0.03 * idx_w, 0.97 - 0.02 * idx_w, 0.94))

    # 5. Water-Table Sill Ledge (mat_stone_plinth) & Slimmer Varied Oak Timbers (proud 0.07m, varied VCOL!)
    _box_g(bm, x_left_out - 0.05, -r_out - 0.02, 0.97, 1.06, z_front_out - 0.05, z_front_out + 0.06, bevel=0.014, mat_idx=mats["plinth"])
    _box_g(bm, r_out + 0.02, x_right_out + 0.05, 0.97, 1.06, z_front_out - 0.05, z_front_out + 0.06, bevel=0.014, mat_idx=mats["plinth"])
    _box_g(bm, x_left_out - 0.05, x_right_out + 0.05, 0.97, 1.06, z_back_out - 0.06, z_back_out + 0.05, bevel=0.014, mat_idx=mats["plinth"])
    for x0, x1 in ((x_left_out - 0.06, x_left_out + 0.05), (x_right_out - 0.05, x_right_out + 0.06)):
        _box_g(bm, x0, x1, 0.97, 1.06, z_back_out - 0.03, z_front_out + 0.03, bevel=0.014, mat_idx=mats["plinth"])

    def _oak_vcol(seed_i: int) -> tuple[float, float, float]:
        t = _hash01(seed_i, 401)
        lum = 0.88 + 0.12 * t
        return (min(1.0, lum * 1.02), lum, max(0.0, lum * 0.96))

    # Slimmer 0.19x0.19m corner posts (proud 0.07m beyond wall faces -> +-4.27m, +-3.47m)
    for ci, (cx, cz) in enumerate((
        (-W_HALF + 0.025, -D_HALF + 0.025),
        (-W_HALF + 0.025, D_HALF - 0.025),
        (W_HALF - 0.025, -D_HALF + 0.025),
        (W_HALF - 0.025, D_HALF - 0.025),
    )):
        _box_g(bm, cx - 0.095, cx + 0.095, PLINTH_H, WALL_TOP, cz - 0.095, cz + 0.095, bevel=0.014, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(ci + 1))

    # 0.17m-tall bressummer belt beams (proud 0.07m, split cleanly around doorway at |x|=r_out=1.11)
    _box_g(bm, -W_HALF - 0.05, -r_out, 1.05, 1.22, z_front_out - 0.04, z_front_out + 0.07, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(10))
    _box_g(bm, r_out, W_HALF + 0.05, 1.05, 1.22, z_front_out - 0.04, z_front_out + 0.07, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(11))
    _box_g(bm, -W_HALF - 0.05, W_HALF + 0.05, 1.05, 1.22, z_back_out - 0.07, z_back_out + 0.04, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(12))
    _box_g(bm, -W_HALF - 0.07, -W_HALF + 0.05, 1.05, 1.22, z_back_out - 0.02, z_front_out + 0.02, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(13))
    _box_g(bm, W_HALF - 0.05, W_HALF + 0.07, 1.05, 1.22, z_back_out - 0.02, z_front_out + 0.02, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(14))

    # 0.18m-tall top plate beams (y=3.67..3.85, proud 0.07m)
    _box_g(bm, -W_HALF - 0.05, W_HALF + 0.05, 3.67, 3.85, z_front_out - 0.04, z_front_out + 0.07, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(20))
    _box_g(bm, -W_HALF - 0.05, W_HALF + 0.05, 3.67, 3.85, z_back_out - 0.07, z_back_out + 0.04, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(21))
    _box_g(bm, -W_HALF - 0.07, -W_HALF + 0.05, 3.67, 3.85, z_back_out - 0.02, z_front_out + 0.02, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(22))
    _box_g(bm, W_HALF - 0.05, W_HALF + 0.07, 3.67, 3.85, z_back_out - 0.02, z_front_out + 0.02, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(23))

    # Structural vertical mullions (0.13m wide, proud 0.055m)
    for mi, px in enumerate((-3.44, -1.94, 1.94, 3.44)):
        _box_g(bm, px - 0.065, px + 0.065, PLINTH_H, WALL_TOP, z_front_out - 0.04, z_front_out + 0.055, bevel=0.010, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(30 + mi))
        _add_oak_peg(bm, px, 1.135, z_front_out + 0.07, "z", mats["oak"])
        _add_oak_peg(bm, px, 3.76, z_front_out + 0.07, "z", mats["oak"])

    for si, sx in enumerate((-1.0, 1.0)):
        wx_in = sx * (W_HALF - 0.04)
        wx_out = sx * (W_HALF + 0.055)
        wx0, wx1 = (min(wx_in, wx_out), max(wx_in, wx_out))
        for pi, pz in enumerate((-1.85, -0.84, 0.84, 1.85)):
            _box_g(bm, wx0, wx1, PLINTH_H, WALL_TOP, pz - 0.065, pz + 0.065, bevel=0.010, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(40 + si * 4 + pi))
            _add_oak_peg(bm, sx * (W_HALF + 0.07), 1.135, pz, "x", mats["oak"])
            _add_oak_peg(bm, sx * (W_HALF + 0.07), 3.76, pz, "x", mats["oak"])
        # Side wall mid-rail horizontal oak timber bands (y=2.65..2.79) in outer bays
        for rz0, rz1 in ((-3.40, -0.88), (0.88, 3.40)):
            _box_g(bm, wx0, wx1, 2.65, 2.79, rz0, rz1, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(50 + si))

    # East-plinth stone bench & stacked oak firewood/barrel cluster (x=+4.20..+4.68, z=-2.40..-1.10, y=0.00..0.72)
    _box_g(bm, 4.22, 4.64, 0.36, 0.44, -2.38, -1.66, bevel=0.012, mat_idx=mats["ashlar"], vcol_rgb=(0.95, 0.93, 0.89))
    for bz in (-2.28, -1.76):
        _box_g(bm, 4.25, 4.60, 0.00, 0.36, bz - 0.06, bz + 0.06, bevel=0.0, mat_idx=mats["plinth"], vcol_rgb=(0.90, 0.88, 0.85))
    # Stacked split oak firewood logs tucked against east plinth
    for row_i, (ly, n_logs) in enumerate(((0.06, 3), (0.16, 2), (0.26, 2))):
        for li in range(n_logs):
            lx = 4.30 + li * 0.12 + 0.05 * (row_i % 2)
            kit.add_bm_tube(
                bm,
                [kit.g2b(lx, ly, -1.58), kit.g2b(lx, ly, -1.16)],
                [0.058, 0.054], segments=5, mat_idx=mats["oak"], smooth=False,
                vcol_rgb=(0.86 + 0.08 * ((li + row_i) % 2), 0.78, 0.68),
            )
    _add_coopered_barrel(
        bm, Vector((4.44, 0.00, -2.68)), radius=0.22, height=0.62,
        mat_oak=mats["oak"], mat_iron=mats["iron"],
        segments=8, hoop_fracs=((0.14, 0.89), (0.50, 1.00), (0.86, 0.89)),
    )

    # Back wall structural vertical posts (clean 3-bay timber rhythm)
    for pi, px in enumerate((-2.15, 0.0, 2.15)):
        _box_g(bm, px - 0.065, px + 0.065, PLINTH_H, WALL_TOP, z_back_out - 0.055, z_back_out + 0.04, bevel=0.010, mat_idx=mats["oak"], vcol_rgb=_oak_vcol(70 + pi))
        _add_oak_peg(bm, px, 3.76, z_back_out - 0.07, "z", mats["oak"])

    # Corner pegs & curved timber knee-corbels supporting top plates (zero clutter X-braces!)
    for sx in (-1.0, 1.0):
        _add_oak_peg(bm, sx * (W_HALF - 0.025), 1.135, z_front_out + 0.07, "z", mats["oak"])
        _add_oak_peg(bm, sx * (W_HALF - 0.025), 3.76, z_front_out + 0.07, "z", mats["oak"])
        # Front corner knee-corbels curving inward from corner posts toward top plate
        pts_fc = [
            kit.g2b(sx * (W_HALF - 0.03), 3.18, z_front_out + 0.035),
            kit.g2b(sx * (W_HALF - 0.24), 3.46, z_front_out + 0.035),
            kit.g2b(sx * (W_HALF - 0.56), 3.69, z_front_out + 0.035),
        ]
        kit.add_bm_tube(bm, pts_fc, [0.050, 0.045, 0.040], segments=4, mat_idx=mats["oak"], smooth=False, vcol_rgb=_oak_vcol(80))
        for sz in (-1.0, 1.0):
            pts_sc = [
                kit.g2b(sx * (W_HALF + 0.02), 3.18, sz * (D_HALF - 0.03)),
                kit.g2b(sx * (W_HALF + 0.02), 3.46, sz * (D_HALF - 0.24)),
                kit.g2b(sx * (W_HALF + 0.02), 3.69, sz * (D_HALF - 0.56)),
            ]
            kit.add_bm_tube(bm, pts_sc, [0.050, 0.045, 0.040], segments=4, mat_idx=mats["oak"], smooth=False, vcol_rgb=_oak_vcol(81))

    # Asymmetric Projecting Guild Sign (x=+1.72m, mat_fabric_cream + Col royal-blue tint + brass crest)
    sign_x = 1.72
    kit.add_bm_tube(
        bm,
        [kit.g2b(sign_x, 2.74, z_front_out), kit.g2b(sign_x, 2.74, z_front_out + 0.60)],
        [0.018, 0.015],
        segments=6,
        mat_idx=mats["iron"],
    )
    kit.add_bm_tube(
        bm,
        [kit.g2b(sign_x, 2.40, z_front_out), kit.g2b(sign_x, 2.59, z_front_out + 0.24), kit.g2b(sign_x, 2.74, z_front_out + 0.46)],
        [0.014, 0.013, 0.011],
        segments=6,
        mat_idx=mats["iron"],
    )
    for hz in (z_front_out + 0.22, z_front_out + 0.50):
        _box_g(bm, sign_x - 0.01, sign_x + 0.01, 2.66, 2.74, hz - 0.015, hz + 0.015, bevel=0.0, mat_idx=mats["iron"])
    _box_g(bm, sign_x - 0.05, sign_x + 0.05, 2.18, 2.66, z_front_out + 0.14, z_front_out + 0.58, bevel=0.010, mat_idx=mats["oak"])
    _box_g(
        bm, sign_x - 0.06, sign_x + 0.06, 2.22, 2.62, z_front_out + 0.18, z_front_out + 0.54,
        bevel=0.005, mat_idx=mats["cream"], vcol_rgb=(0.20, 0.38, 0.72),
    )
    _box_g(bm, sign_x - 0.066, sign_x + 0.066, 2.35, 2.49, z_front_out + 0.29, z_front_out + 0.43, bevel=0.004, mat_idx=mats["brass"])

    # 6. 4 Deep-Recessed (>=0.32m) Shuttered Mullioned Windows + Asymmetric Bench/Lantern + Climbing Ivy + Porch Pots
    _add_window_assembly(bm, Vector((-2.68, 0.0, z_front_out)), 1.30, 1.08, 2.65, Vector((0, 0, 1)), mats, True, True, 0.38, (14.5, 12.0), -0.32, seed=1)
    _add_window_assembly(bm, Vector((2.68, 0.0, z_front_out)), 1.30, 1.08, 2.65, Vector((0, 0, 1)), mats, False, True, 0.38, (12.5, 15.5), -0.32, seed=2)
    _add_window_assembly(bm, Vector((x_left_out, 0.0, 0.0)), 1.50, 1.08, 2.65, Vector((-1, 0, 0)), mats, True, True, 0.44, (15.0, 12.5), -0.32, seed=3)
    _add_window_assembly(bm, Vector((x_right_out, 0.0, 0.0)), 1.50, 1.08, 2.65, Vector((1, 0, 0)), mats, True, True, 0.44, (12.0, 15.0), -0.32, seed=4)

    # Rustic oak window-side bench + stacked terracotta herb pots beneath right front window (x=+2.25..+3.15, z=+3.42..+3.78)
    _box_g(bm, 2.25, 3.15, 0.38, 0.44, 3.42, 3.78, bevel=0.010, mat_idx=mats["oak"], vcol_rgb=(0.94, 0.91, 0.87))
    _box_g(bm, 2.30, 3.10, 0.31, 0.38, 3.45, 3.49, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=(0.88, 0.85, 0.82))
    _box_g(bm, 2.30, 3.10, 0.31, 0.38, 3.71, 3.75, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=(0.88, 0.85, 0.82))
    _box_g(bm, 2.33, 3.07, 0.14, 0.19, 3.58, 3.62, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=(0.84, 0.82, 0.79))
    for lx in (2.33, 3.07):
        for lz in (3.48, 3.72):
            _box_g(bm, lx - 0.035, lx + 0.035, 0.00, 0.38, lz - 0.035, lz + 0.035, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=(0.86, 0.84, 0.81))
    _add_potted_plant(bm, Vector((2.94, 0.44, 3.58)), pot_r=0.10, pot_h=0.16, pot_col=(0.92, 0.54, 0.36), mats=mats, seed=31, card_scale=0.58)
    _add_potted_plant(bm, Vector((2.68, 0.44, 3.62)), pot_r=0.075, pot_h=0.12, pot_col=(0.96, 0.62, 0.44), mats=mats, seed=37, card_scale=0.45)
    _add_potted_plant(bm, Vector((2.14, 0.00, 3.58)), pot_r=0.11, pot_h=0.18, pot_col=(0.90, 0.52, 0.35), mats=mats, seed=43, card_scale=0.60)

    # Left doorway wrought-iron wall lantern balancing right guild sign (x=-1.48, y=2.36..2.72, z=3.44..3.76)
    _box_g(bm, -1.52, -1.44, 2.40, 2.70, z_front_out, z_front_out + 0.03, bevel=0.0, mat_idx=mats["iron"])
    kit.add_bm_tube(
        bm,
        [kit.g2b(-1.48, 2.66, z_front_out + 0.02), kit.g2b(-1.48, 2.71, z_front_out + 0.14), kit.g2b(-1.48, 2.66, z_front_out + 0.25)],
        [0.015, 0.013, 0.011], segments=6, mat_idx=mats["iron"],
    )
    kit.add_bm_tube(
        bm,
        [kit.g2b(-1.48, 2.44, z_front_out + 0.02), kit.g2b(-1.48, 2.54, z_front_out + 0.12), kit.g2b(-1.48, 2.63, z_front_out + 0.21)],
        [0.012, 0.011, 0.010], segments=6, mat_idx=mats["iron"],
    )
    lan_z = z_front_out + 0.25
    kit.add_bm_lathe(
        bm, [(0.105, 2.57), (0.075, 2.61), (0.025, 2.64), (0.012, 2.66)],
        segments=6, center_b=kit.g2b(-1.48, 0.0, lan_z), mat_idx=mats["brass"], smooth=False,
    )
    _box_g(bm, -1.54, -1.42, 2.42, 2.57, lan_z - 0.06, lan_z + 0.06, bevel=0.006, mat_idx=mats["glow"], vcol_rgb=(1.0, 0.96, 0.86))
    _box_g(bm, -1.555, -1.405, 2.39, 2.42, lan_z - 0.075, lan_z + 0.075, bevel=0.0, mat_idx=mats["iron"])
    kit.add_bm_lathe(
        bm, [(0.008, 2.36), (0.035, 2.39)],
        segments=6, center_b=kit.g2b(-1.48, 0.0, lan_z), mat_idx=mats["iron"], smooth=False,
    )
    for cx_off in (-0.062, 0.062):
        for cz_off in (-0.062, 0.062):
            _box_g(bm, -1.48 + cx_off - 0.008, -1.48 + cx_off + 0.008, 2.42, 2.58, lan_z + cz_off - 0.008, lan_z + cz_off + 0.008, bevel=0.0, mat_idx=mats["iron"])

    _add_climbing_ivy(bm, mats)
    _add_potted_plant(bm, Vector((-1.48, 0.0, z_front_out + 0.26)), pot_r=0.19, pot_h=0.30, pot_col=(0.94, 0.58, 0.42), mats=mats, seed=11)
    _add_potted_plant(bm, Vector((1.58, 0.0, z_front_out + 0.22)), pot_r=0.16, pot_h=0.24, pot_col=(0.98, 0.95, 0.90), mats=mats, seed=23)

    # 7. Carved Oak Double Doors Swung Wide Open Inside (+82 deg inward -> clear of |x|<=0.895 walk-in!)
    for sx in (-1.0, 1.0):
        hinge_g = Vector((sx * (DOOR_HALF_W - 0.04), 0.06, z_front_in + 0.04))
        ang = sx * math.radians(82.0)
        door_w = 0.88
        door_h = 1.98
        dir_x = -sx * math.cos(ang)
        dir_z = -math.sin(abs(ang))
        center_door = Vector((hinge_g.x + dir_x * door_w * 0.5, 0.08 + door_h * 0.5, hinge_g.z + dir_z * door_w * 0.5))
        rot_z_b = sx * math.radians(82.0)
        kit.add_bm_box_beveled(
            bm, kit.g2b(center_door.x, center_door.y, center_door.z), (door_w, 0.085, door_h), bevel=0.012, mat_idx=mats["oak"], rot_euler_b=(0.0, 0.0, rot_z_b)
        )
        handle_g = Vector((hinge_g.x + dir_x * door_w * 0.82, 1.02, hinge_g.z + dir_z * door_w * 0.82))
        _add_flat_band_ring(
            bm, 0.065, 0.042, 0.011, segments=8, center_b=kit.g2b(handle_g.x, handle_g.y, handle_g.z),
            mat_idx=mats["brass"], rot_matrix=Euler((math.radians(90), 0, rot_z_b)).to_matrix().to_4x4(),
        )

    # 8. Dressed Cozy Walk-In Interior (Ceiling joists live in roof GLB so cutaway Z08 is 100% clear)
    # Stone baseboard (y=0.06..0.20), oak wainscoting (y=0.20..1.08), & oak chair-rail (y=1.08..1.14)
    _box_g(bm, x_left_in, x_right_in, 0.06, 0.20, z_back_in, z_back_in + 0.055, bevel=0.0, mat_idx=mats["plinth"], vcol_rgb=(0.90, 0.88, 0.85))
    _box_g(bm, x_left_in, x_left_in + 0.055, 0.06, 0.20, z_back_in + 0.055, z_front_in - 0.055, bevel=0.0, mat_idx=mats["plinth"], vcol_rgb=(0.90, 0.88, 0.85))
    _box_g(bm, x_right_in - 0.055, x_right_in, 0.06, 0.20, z_back_in + 0.055, z_front_in - 0.055, bevel=0.0, mat_idx=mats["plinth"], vcol_rgb=(0.90, 0.88, 0.85))

    _box_g(bm, x_left_in, x_right_in, 0.20, 1.08, z_back_in, z_back_in + 0.048, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, x_left_in, x_left_in + 0.048, 0.20, 1.08, z_back_in + 0.048, z_front_in - 0.048, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, x_right_in - 0.048, x_right_in, 0.20, 1.08, z_back_in + 0.048, z_front_in - 0.048, bevel=0.0, mat_idx=mats["oak"])

    _box_g(bm, x_left_in, x_right_in, 1.08, 1.14, z_back_in, z_back_in + 0.065, bevel=0.008, mat_idx=mats["oak"], vcol_rgb=(0.94, 0.92, 0.90))
    _box_g(bm, x_left_in, x_left_in + 0.065, 1.08, 1.14, z_back_in + 0.065, z_front_in - 0.065, bevel=0.008, mat_idx=mats["oak"], vcol_rgb=(0.94, 0.92, 0.90))
    _box_g(bm, x_right_in - 0.065, x_right_in, 1.08, 1.14, z_back_in + 0.065, z_front_in - 0.065, bevel=0.008, mat_idx=mats["oak"], vcol_rgb=(0.94, 0.92, 0.90))

    # Back-left royal-blue & gold wall tapestry (x=-2.58..-1.82, y=1.40..2.52, z=-3.02..-2.97, outside WALKIN_CHECK)
    _box_g(bm, -2.66, -1.74, 2.50, 2.55, z_back_in + 0.02, z_back_in + 0.07, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -2.58, -1.82, 1.42, 2.50, z_back_in + 0.02, z_back_in + 0.05, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.20, 0.38, 0.72))
    _box_g(bm, -2.50, -1.90, 1.48, 1.54, z_back_in + 0.045, z_back_in + 0.060, bevel=0.0, mat_idx=mats["brass"])
    _box_g(bm, -2.50, -1.90, 2.38, 2.44, z_back_in + 0.045, z_back_in + 0.060, bevel=0.0, mat_idx=mats["brass"])
    _box_g(bm, -2.26, -2.14, 1.88, 2.04, z_back_in + 0.045, z_back_in + 0.065, bevel=0.004, mat_idx=mats["brass"])

    # Warm woven red-and-gold interior floor rug (mat_fabric_cream + VCOL crimson tint!)
    _box_g(bm, -1.62, 1.62, 0.060, 0.072, -2.05, 0.45, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.98, 0.94, 0.86))
    _box_g(bm, -1.52, 1.52, 0.062, 0.074, -1.94, 0.34, bevel=0.0, mat_idx=mats["brass"])
    _box_g(bm, -1.36, 1.36, 0.063, 0.075, -1.78, 0.18, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.74, 0.24, 0.20))
    _box_g(bm, -0.58, 0.58, 0.064, 0.076, -1.16, -0.44, bevel=0.0, mat_idx=mats["brass"])

    # Carved Fireplace Mantel + Tapered Ashlar Hood + Framed Crest + Ember Coals under Charred Firewood
    _box_g(bm, -1.22, 1.22, 0.06, 0.18, -3.04, -2.30, bevel=0.016, mat_idx=mats["ashlar"])
    _box_g(bm, -1.08, -0.58, 0.18, 1.36, -3.04, -2.50, bevel=0.014, mat_idx=mats["ashlar"])
    _box_g(bm, 0.58, 1.08, 0.18, 1.36, -3.04, -2.50, bevel=0.014, mat_idx=mats["ashlar"])
    _box_g(bm, -1.18, 1.18, 1.36, 1.54, -3.04, -2.42, bevel=0.018, mat_idx=mats["ashlar"])
    _box_g(bm, -1.28, 1.28, 1.54, 1.66, -3.04, -2.34, bevel=0.016, mat_idx=mats["oak"])
    for mx in (-0.98, 0.98):
        _box_g(bm, mx - 0.08, mx + 0.08, 1.38, 1.54, -2.50, -2.36, bevel=0.0, mat_idx=mats["oak"])
    # Stepped tapered ashlar chimney hood (y=1.66..2.50..WALL_TOP)
    _box_g(bm, -0.86, 0.86, 1.66, 2.50, -3.04, -2.48, bevel=0.014, mat_idx=mats["ashlar"], vcol_rgb=(0.95, 0.93, 0.90))
    _box_g(bm, -0.68, 0.68, 2.50, WALL_TOP, -3.04, -2.66, bevel=0.014, mat_idx=mats["ashlar"], vcol_rgb=(0.92, 0.90, 0.87))
    # Framed oak mantel panel + dark wrought-iron crest shield + small sculpted brass bell emblem (r <= 0.10m)
    _box_g(bm, -0.34, 0.34, 1.82, 2.40, -2.50, -2.44, bevel=0.010, mat_idx=mats["oak"])
    shield_pts = [(-0.24, 2.32), (0.24, 2.32), (0.22, 2.04), (0.0, 1.88), (-0.22, 2.04)]
    kit.add_bm_prism_extrude(bm, shield_pts, -2.46, -2.40, bevel=0.005, mat_idx=mats["iron"], rot_matrix=rot_xz)
    kit.add_bm_lathe(
        bm,
        [(0.092, 2.01), (0.068, 2.05), (0.056, 2.15), (0.036, 2.20), (0.012, 2.22)],
        segments=10,
        center_b=kit.g2b(0.0, 0.0, -2.37),
        mat_idx=mats["brass"],
    )
    _add_flat_band_ring(
        bm, 0.026, 0.014, 0.008, segments=8,
        center_b=kit.g2b(0.0, 2.24, -2.37),
        mat_idx=mats["brass"],
        rot_matrix=rot_xz,
    )
    for cx in (-0.90, 0.90):
        kit.add_bm_lathe(bm, [(0.055, 1.66), (0.032, 1.78), (0.06, 1.82)], segments=8, center_b=kit.g2b(cx, 0.0, -2.45), mat_idx=mats["brass"])
        kit.add_bm_lathe(bm, [(0.025, 1.82), (0.012, 1.92)], segments=6, center_b=kit.g2b(cx, 0.0, -2.45), mat_idx=mats["ember"])
    for fx in (-0.36, 0.36):
        _box_g(bm, fx - 0.03, fx + 0.03, 0.18, 0.36, -2.94, -2.56, bevel=0.0, mat_idx=mats["iron"])
    # Soot-darkened ashlar fireback slab + dark ash hearth pad + 10 glowing ember coals + 5 taller flame tongues
    _box_g(bm, -0.54, 0.54, 0.20, 1.12, -2.98, -2.90, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.50, 0.44, 0.40))
    _box_g(bm, -0.46, 0.46, 0.18, 0.215, -2.96, -2.62, bevel=0.010, mat_idx=mats["plinth"], vcol_rgb=(0.34, 0.32, 0.31))
    ember_coals = [
        (-0.30, 0.255, -2.84, 0.056, (1.20, 0.72, 0.95), (1.00, 0.72, 0.34)),
        (-0.19, 0.275, -2.72, 0.068, (1.10, 0.70, 1.12), (1.00, 0.78, 0.38)),
        (-0.08, 0.295, -2.85, 0.082, (1.22, 0.75, 1.02), (1.00, 0.88, 0.50)),
        (0.03,  0.310, -2.76, 0.085, (1.08, 0.72, 1.15), (1.00, 0.90, 0.52)),
        (0.14,  0.285, -2.84, 0.074, (1.15, 0.68, 1.05), (1.00, 0.82, 0.42)),
        (0.26,  0.265, -2.74, 0.062, (1.05, 0.70, 0.96), (1.00, 0.75, 0.36)),
        (-0.24, 0.252, -2.68, 0.055, (1.10, 0.66, 1.00), (1.00, 0.74, 0.35)),
        (0.09,  0.270, -2.87, 0.064, (1.16, 0.68, 0.98), (1.00, 0.84, 0.45)),
        (-0.02, 0.262, -2.67, 0.058, (1.06, 0.70, 1.04), (1.00, 0.80, 0.40)),
        (0.21,  0.335, -2.80, 0.060, (1.12, 0.74, 1.02), (1.00, 0.86, 0.46)),
    ]
    for ex, ey, ez, er, escale, ecol in ember_coals:
        ec = bmesh.new()
        bmesh.ops.create_icosphere(ec, subdivisions=1, radius=er)
        bmesh.ops.scale(ec, vec=escale, verts=ec.verts)
        bmesh.ops.translate(ec, vec=kit.g2b(ex, ey, ez), verts=ec.verts)
        for f in ec.faces:
            f.smooth = True
        kit.set_tmp_vcol(ec, ecol)
        kit.merge_tmp_bm(bm, ec, mat_idx=mats["ember"])
    kit.add_bm_tube(bm, [kit.g2b(-0.36, 0.34, -2.84), kit.g2b(0.36, 0.38, -2.72)], [0.068, 0.060], segments=6, mat_idx=mats["oak"], vcol_rgb=(0.52, 0.40, 0.32))
    kit.add_bm_tube(bm, [kit.g2b(-0.28, 0.37, -2.70), kit.g2b(0.32, 0.32, -2.86)], [0.062, 0.056], segments=6, mat_idx=mats["oak"], vcol_rgb=(0.50, 0.38, 0.30))
    kit.add_bm_tube(bm, [kit.g2b(-0.14, 0.36, -2.87), kit.g2b(0.18, 0.44, -2.74)], [0.052, 0.048], segments=6, mat_idx=mats["oak"], vcol_rgb=(0.54, 0.42, 0.34))
    for fx, fy, fz, fr in (
        (-0.11, 0.56, -2.78, 0.078),
        (0.01,  0.62, -2.81, 0.114),
        (0.14,  0.59, -2.76, 0.096),
        (0.26,  0.55, -2.82, 0.082),
        (-0.04, 0.54, -2.71, 0.076),
    ):
        fl = bmesh.new()
        bmesh.ops.create_icosphere(fl, subdivisions=1, radius=fr)
        bmesh.ops.scale(fl, vec=(0.74, 0.74, 1.90), verts=fl.verts)
        bmesh.ops.translate(fl, vec=kit.g2b(fx, fy, fz), verts=fl.verts)
        for f in fl.faces:
            f.smooth = True
        kit.set_tmp_vcol(fl, (1.0, 0.86, 0.44))
        kit.merge_tmp_bm(bm, fl, mat_idx=mats["ember"])

    # Side-wall oak & iron supply chest/crate (x=3.35, z=-1.05, clear of WALKIN_CHECK path)
    _box_g(bm, 3.08, 3.62, 0.06, 0.44, -1.42, -0.68, bevel=0.010, mat_idx=mats["oak"], vcol_rgb=(0.92, 0.90, 0.88))
    _box_g(bm, 3.06, 3.64, 0.44, 0.52, -1.44, -0.66, bevel=0.012, mat_idx=mats["oak"], vcol_rgb=(0.98, 0.96, 0.93))
    for cz in (-1.36, -0.74):
        _box_g(bm, 3.05, 3.65, 0.08, 0.53, cz - 0.02, cz + 0.02, bevel=0.0, mat_idx=mats["iron"])
    _box_g(bm, 3.04, 3.08, 0.36, 0.46, -1.10, -1.00, bevel=0.004, mat_idx=mats["brass"])

    # Wooden Bookshelf with Simplified 3-Book Cluster Blocks (mat_fabric_cream + VCOL tints!)
    _box_g(bm, -3.80, -3.34, 0.06, 2.38, -2.78, -2.70, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -3.80, -3.34, 0.06, 2.38, -1.56, -1.48, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -3.80, -3.73, 0.06, 2.38, -2.74, -1.52, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -3.82, -3.28, 2.34, 2.46, -2.82, -1.44, bevel=0.0, mat_idx=mats["oak"])
    cluster_cols = [
        (0.76, 0.24, 0.22),  # crimson leather
        (0.22, 0.40, 0.72),  # royal blue
        (0.84, 0.66, 0.28),  # ochre gold
        (0.32, 0.56, 0.38),  # forest green
    ]
    for s_idx, sy in enumerate((0.28, 0.80, 1.32, 1.84)):
        _box_g(bm, -3.76, -3.34, sy - 0.04, sy, -2.72, -1.54, bevel=0.0, mat_idx=mats["oak"])
        for ck in range(3):
            bz0 = -2.66 + ck * 0.37
            bz1 = bz0 + 0.31
            bh = 0.25 + 0.05 * ((ck + s_idx) % 3)
            c_rgb = cluster_cols[(ck + s_idx) % len(cluster_cols)]
            _box_g(bm, -3.68, -3.40, sy, sy + bh, bz0, bz1, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=c_rgb)

    # Oak Guild Reception Counter (x=+0.90..+2.70, z=-1.32..-0.68) with Brass Candle-Lamp & Ledger Book
    _box_g(bm, 0.90, 2.70, 0.06, 0.96, -1.32, -0.68, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, 0.82, 2.78, 0.96, 1.04, -1.40, -0.60, bevel=0.014, mat_idx=mats["oak"])
    kit.add_bm_lathe(bm, [(0.08, 1.04), (0.04, 1.12), (0.03, 1.24), (0.09, 1.26), (0.07, 1.28)], segments=8, center_b=kit.g2b(1.16, 0.0, -0.86), mat_idx=mats["brass"])
    kit.add_bm_lathe(bm, [(0.032, 1.28), (0.022, 1.40), (0.005, 1.45)], segments=6, center_b=kit.g2b(1.16, 0.0, -0.86), mat_idx=mats["ember"])
    _box_g(bm, 1.52, 2.02, 1.04, 1.065, -1.16, -0.82, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.74, 0.24, 0.20))
    _box_g(bm, 1.55, 1.76, 1.065, 1.095, -1.14, -0.84, bevel=0.0, mat_idx=mats["cream"])
    _box_g(bm, 1.78, 1.99, 1.065, 1.095, -1.14, -0.84, bevel=0.0, mat_idx=mats["cream"])
    kit.add_bm_lathe(bm, [(0.04, 1.04), (0.035, 1.13), (0.05, 1.15)], segments=8, center_b=kit.g2b(2.36, 0.0, -0.96), mat_idx=mats["brass"])

    # 2 Coopered Oak Barrels in NE corner
    _add_coopered_barrel(bm, Vector((3.24, 0.06, -2.42)), radius=0.34, height=0.86, mat_oak=mats["oak"], mat_iron=mats["iron"])
    _add_coopered_barrel(bm, Vector((2.48, 0.06, -2.54)), radius=0.31, height=0.80, mat_oak=mats["oak"], mat_iron=mats["iron"])

    # Timber Reading Table + Bench + 2 Carved Oak Chairs (x=-2.1, z=-0.8)
    _box_g(bm, -2.85, -1.35, 0.70, 0.78, -1.22, -0.38, bevel=0.012, mat_idx=mats["oak"])
    for lx in (-2.72, -1.48):
        _box_g(bm, lx - 0.05, lx + 0.05, 0.06, 0.70, -1.12, -0.48, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -2.32, -1.96, 0.78, 0.82, -0.94, -0.68, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.22, 0.40, 0.72))
    kit.add_bm_lathe(bm, [(0.045, 0.78), (0.052, 0.90), (0.048, 0.92)], segments=8, center_b=kit.g2b(-1.68, 0.0, -0.78), mat_idx=mats["brass"])
    _box_g(bm, -2.65, -1.55, 0.40, 0.46, -0.18, 0.12, bevel=0.010, mat_idx=mats["oak"])
    for lx in (-2.52, -1.68):
        _box_g(bm, lx - 0.04, lx + 0.04, 0.06, 0.40, -0.14, 0.08, bevel=0.0, mat_idx=mats["oak"])
    _add_oak_chair(bm, Vector((-2.10, 0.06, -1.58)), yaw_rad=0.0, mat_oak=mats["oak"])
    _add_oak_chair(bm, Vector((-0.96, 0.06, -0.80)), yaw_rad=math.radians(90.0), mat_oak=mats["oak"])

    # Round oak side stool + parchment stack beside reading table (x=+0.15, z=-1.55)
    stool_c = Vector((0.15, 0.06, -1.55))
    kit.add_bm_lathe(
        bm, [(0.19, 0.40), (0.205, 0.42), (0.20, 0.46), (0.01, 0.46)],
        segments=8, center_b=kit.g2b(stool_c.x, 0.0, stool_c.z), mat_idx=mats["oak"], smooth=True,
    )
    for lx, lz in ((-0.12, -0.10), (0.12, -0.10), (0.0, 0.13)):
        kit.add_bm_tube(
            bm,
            [kit.g2b(stool_c.x + lx * 1.25, 0.06, stool_c.z + lz * 1.25), kit.g2b(stool_c.x + lx * 0.78, 0.41, stool_c.z + lz * 0.78)],
            [0.026, 0.024], segments=4, mat_idx=mats["oak"], smooth=False,
        )
    for pi, (py, yaw_p, col_p) in enumerate((
        (0.460, 0.08, (0.98, 0.94, 0.84)),
        (0.478, -0.14, (0.94, 0.89, 0.78)),
        (0.496, 0.22, (0.99, 0.96, 0.88)),
    )):
        kit.add_bm_box_beveled(
            bm, kit.g2b(stool_c.x + 0.01 * pi, py + 0.008, stool_c.z), (0.22, 0.17, 0.016),
            bevel=0.0, mat_idx=mats["cream"], rot_euler_b=(0.0, 0.0, yaw_p), vcol_rgb=col_p,
        )

    # Smaller open kettle (r_max=0.11m, y=0.66..0.84m) hung left on angled crane arm, keeping central sightline x in [-0.22, +0.42] clear
    kit.add_bm_tube(
        bm, [kit.g2b(-0.56, 0.92, -2.78), kit.g2b(-0.34, 0.90, -2.78), kit.g2b(-0.34, 0.84, -2.78)],
        [0.013, 0.012, 0.010], segments=5, mat_idx=mats["iron"], smooth=False,
    )
    kit.add_bm_tube(
        bm, [kit.g2b(-0.56, 0.78, -2.78), kit.g2b(-0.42, 0.90, -2.78)],
        [0.011, 0.010], segments=5, mat_idx=mats["iron"], smooth=False,
    )
    kit.add_bm_lathe(
        bm,
        [(0.045, 0.66), (0.098, 0.69), (0.110, 0.74), (0.095, 0.80), (0.105, 0.84), (0.086, 0.84), (0.080, 0.72)],
        segments=10, center_b=kit.g2b(-0.34, 0.0, -2.78), mat_idx=mats["iron"], smooth=True,
    )

    # Wall-mounted guild notice board with parchment sheets on bare east interior wall (z=-1.58..-0.86)
    _box_g(bm, 3.77, 3.84, 1.22, 2.06, -1.58, -0.86, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, 3.755, 3.79, 1.28, 2.00, -1.52, -0.92, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.72, 0.58, 0.42))
    parchments = [
        (1.66, 1.94, -1.46, -1.24, (0.98, 0.94, 0.84)),
        (1.62, 1.92, -1.18, -0.96, (0.82, 0.89, 0.98)),
        (1.34, 1.59, -1.44, -1.18, (0.96, 0.90, 0.78)),
        (1.36, 1.56, -1.14, -0.95, (0.98, 0.96, 0.88)),
    ]
    for py0, py1, pz0, pz1, pcol in parchments:
        _box_g(bm, 3.742, 3.758, py0, py1, pz0, pz1, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=pcol)
        _box_g(bm, 3.732, 3.744, py1 - 0.04, py1 - 0.015, 0.5 * (pz0 + pz1) - 0.014, 0.5 * (pz0 + pz1) + 0.014, bevel=0.0, mat_idx=mats["brass"])

    # Two brass wall sconces with warm candle flames (west clear of bookshelf/window at z=-1.20; east at z=-1.75)
    for sx_sign, sc_x, sc_z in ((1.0, 3.72, -1.75), (-1.0, -3.72, -1.20)):
        wall_x = sx_sign * 3.83
        _box_g(bm, min(wall_x, sc_x) - 0.01, max(wall_x, sc_x) + 0.01, 2.08, 2.13, sc_z - 0.025, sc_z + 0.025, bevel=0.0, mat_idx=mats["brass"])
        _box_g(bm, wall_x - sx_sign * 0.02, wall_x + sx_sign * 0.01, 2.00, 2.24, sc_z - 0.045, sc_z + 0.045, bevel=0.0, mat_idx=mats["brass"])
        kit.add_bm_lathe(
            bm, [(0.055, 2.13), (0.028, 2.17), (0.026, 2.25), (0.010, 2.26)],
            segments=6, center_b=kit.g2b(sc_x, 0.0, sc_z), mat_idx=mats["brass"],
        )
        kit.add_bm_lathe(
            bm, [(0.022, 2.26), (0.018, 2.34), (0.005, 2.40)],
            segments=5, center_b=kit.g2b(sc_x, 0.0, sc_z), mat_idx=mats["ember"],
        )

    # Bake cavity AO + under-eave & under-water-table shadow bands into Col
    kit.bake_cavity_and_band_ao(
        bm,
        cavity_strength=0.24,
        z_bands=[
            (3.48, 3.85, 0.64, "down"),  # under-eave overhang shadow on upper walls & top plate
            (0.84, 1.05, 0.72, "down"),  # under water-table sill ledge shadow
        ],
    )
    _bake_metal_sheen_vcol(bm, {mats["brass"], mats["iron"]})

    obj = kit.finalize_mesh_object(
        "TownhouseBody",
        bm,
        mat_names,
        smooth_sharp_angle_deg=38.0,
        box_uv_scale=2.0,
        preserve_uv_mats={mats["glow"], mats["ivy"], mats["blossom"]},
        ground_ao_height=0.18,
        ground_ao_z=0.0,
        ground_ao_min=0.60,
    )
    # Clamp placeholder BSDF Emission Strength <= 1.0 so glTF exports extensionsUsed=[]
    for mat in obj.data.materials:
        if mat and mat.use_nodes:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Emission Strength" in bsdf.inputs and bsdf.inputs["Emission Strength"].default_value > 1.0:
                bsdf.inputs["Emission Strength"].default_value = 1.0
    kit.export_glb([obj], "maro_townhouse_walkin_body.glb", expected_min_y=0.0, min_y_tol=0.01)


def _add_slope_panel_with_uv(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    size_b: tuple[float, float, float],
    rot_euler_b: tuple[float, float, float],
    origin_b: Vector,
    u_axis_b: Vector,
    v_axis_b: Vector,
    mat_idx: int,
    bevel: float = 0.018,
    scale_u: float = 1.6,
    scale_v: float = 1.6,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    """Create a beveled/flat roof panel and project slope-aligned UVs before merging into bm."""
    tmp = bmesh.new()
    kit.add_bm_box_beveled(
        tmp,
        kit.g2b(center_g.x, center_g.y, center_g.z),
        size_b,
        bevel=bevel,
        mat_idx=0,
        rot_euler_b=rot_euler_b,
        vcol_rgb=vcol_rgb,
    )
    kit.apply_slope_aligned_uv(tmp, {0}, origin_b, u_axis_b, v_axis_b, scale_u=scale_u, scale_v=scale_v)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=True)


def _add_half_barrel_tile(
    bm: bmesh.types.BMesh,
    center_b: Vector,
    rot_euler_b: tuple[float, float, float],
    radius: float,
    height: float,
    length: float,
    origin_b: Vector,
    u_axis_b: Vector,
    v_axis_b: Vector,
    mat_idx: int,
    scale_u: float = 1.6,
    scale_v: float = 1.6,
    vcol_rgb: tuple[float, float, float] | None = None,
    extrude_along_y: bool = False,
) -> None:
    """Build a closed 4-segment half-barrel scalloped tile extruded along local X (or Y for ridge cap)."""
    tmp = bmesh.new()
    n_arc = 4
    pts_arc = []
    for i in range(n_arc + 1):
        ang = math.pi * i / float(n_arc)
        pts_arc.append((radius * math.cos(ang), height * math.sin(ang)))
    pts_arc.reverse()  # CCW in 2D cross-section

    hl = length * 0.5
    if extrude_along_y:
        # Cross-section in XZ, extruded along local Y (Blender ridge axis)
        ring0 = [tmp.verts.new((px, -hl, pz)) for px, pz in pts_arc]
        ring1 = [tmp.verts.new((px, hl, pz)) for px, pz in pts_arc]
    else:
        # Cross-section in YZ, extruded along local X (down-slope axis)
        ring0 = [tmp.verts.new((-hl, px, pz)) for px, pz in pts_arc]
        ring1 = [tmp.verts.new((hl, px, pz)) for px, pz in pts_arc]

    tmp.faces.new(list(reversed(ring0)))
    tmp.faces.new(ring1)
    n_p = len(pts_arc)
    for i in range(n_p):
        j = (i + 1) % n_p
        tmp.faces.new([ring0[i], ring0[j], ring1[j], ring1[i]])

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if any(abs(a) > 1e-6 for a in rot_euler_b):
        bmesh.ops.transform(tmp, matrix=Euler(rot_euler_b, "XYZ").to_matrix().to_4x4(), verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=center_b, verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = False
    if vcol_rgb is not None:
        kit.set_bm_vcol(tmp, vcol_rgb)
    kit.apply_slope_aligned_uv(tmp, {0}, origin_b, u_axis_b, v_axis_b, scale_u=scale_u, scale_v=scale_v)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=True)


def build_townhouse_roof(
    roof_mat: str = "mat_roof_slate",
    out_filename: str = "maro_townhouse_walkin_roof.glb",
    obj_name: str = "TownhouseRoof",
) -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = [
        roof_mat,               # 0
        "mat_plaster",          # 1
        "mat_oak_timber",       # 2
        "mat_ashlar",           # 3
        "mat_brass",            # 4
        "mat_window_glow",      # 5
        "mat_wrought_iron",     # 6
        "mat_roof_trim",        # 7
        "mat_ivy",              # 8
        "mat_foliage_blossom",  # 9
    ]
    mats = {
        "roof": 0, "plaster": 1, "oak": 2, "ashlar": 3,
        "brass": 4, "glow": 5, "iron": 6, "trim": 7,
        "ivy": 8, "blossom": 9,
    }

    # Deeper 1.02m eaves overhang with taller 48.8 deg upper pitch & seamless bell-cast knuckle
    eave_y = 4.02
    eave_x = W_HALF + 1.02      # 5.22m
    ridge_y = 8.85
    x_k, y_k = 3.15, 5.25
    z_front = D_HALF + 1.02     # +4.42m
    z_back = -D_HALF - 1.02     # -4.42m
    x_left_in = -W_HALF + WALL_T
    x_right_in = W_HALF - WALL_T
    z_front_in = D_HALF - WALL_T
    z_back_in = -D_HALF + WALL_T

    # 0. Interior Exposed Ceiling Spine Beam & 5 Transverse Joists (cut away in Z08)
    _box_g(bm, -0.14, 0.14, 3.55, 3.78, z_back_in, z_front_in, bevel=0.012, mat_idx=mats["oak"])
    for jz in (-2.2, -1.1, 0.0, 1.1, 2.2):
        _box_g(bm, x_left_in, x_right_in, 3.60, 3.78, jz - 0.09, jz + 0.09, bevel=0.010, mat_idx=mats["oak"])

    # 1. Overhanging Upper Timber-Bracketed Gable/Attic Band (y=3.78..4.16m; oak band tucked behind fascia)
    _box_g(bm, -W_HALF - 0.18, W_HALF + 0.18, 3.82, 4.16, -D_HALF - 0.18, D_HALF + 0.18, bevel=0.016, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
    _box_g(bm, -W_HALF - 0.14, W_HALF + 0.14, 3.78, 3.86, -D_HALF - 0.14, D_HALF + 0.14, bevel=0.010, mat_idx=mats["oak"])

    # Carved curved timber knee-brackets under the 1.02m eaves (outer front only; 5 back; 3 side bays)
    for sz_sign, sz, bx_list in (
        (-1.0, -D_HALF - 0.04, (-3.55, -1.80, 0.0, 1.80, 3.55)),
        (1.0, D_HALF + 0.04, (-3.55, 3.55)),
    ):
        for bx in bx_list:
            _box_g(bm, bx - 0.065, bx + 0.065, 3.74, 3.96, sz - 0.16, sz + 0.16, bevel=0.0, mat_idx=mats["oak"])
            pts_k = [
                kit.g2b(bx, 3.40, sz - sz_sign * 0.02),
                kit.g2b(bx, 3.62, sz + sz_sign * 0.18),
                kit.g2b(bx, 3.78, sz + sz_sign * 0.42),
            ]
            kit.add_bm_tube(bm, pts_k, [0.050, 0.044, 0.038], segments=6, mat_idx=mats["oak"], smooth=False)
    for bz in (-2.40, 0.0, 2.40):
        for sx_sign, sx in ((-1.0, -W_HALF - 0.04), (1.0, W_HALF + 0.04)):
            _box_g(bm, sx - 0.16, sx + 0.16, 3.74, 3.88, bz - 0.06, bz + 0.06, bevel=0.0, mat_idx=mats["oak"])
            pts_ks = [
                kit.g2b(sx - sx_sign * 0.02, 3.34, bz),
                kit.g2b(sx + sx_sign * 0.28, 3.62, bz),
                kit.g2b(sx + sx_sign * 0.62, 3.84, bz),
            ]
            kit.add_bm_tube(bm, pts_ks, [0.048, 0.042, 0.036], segments=6, mat_idx=mats["oak"], smooth=False)

    # 2. Front & Back 5-Point Profiled Plaster Gables + Asymmetric Front Timber Framing & Arched Loft Window
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    gable_pts = [(-W_HALF - 0.06, 4.15), (W_HALF + 0.06, 4.15), (x_k, 5.06), (0.0, ridge_y - 0.16), (-x_k, 5.06)]
    for gz0, gz1 in ((-D_HALF - 0.14, -D_HALF + 0.14), (D_HALF - 0.14, D_HALF + 0.14)):
        is_front = gz1 > 0
        kit.add_bm_prism_extrude(
            bm, gable_pts, gz0, gz1, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz,
            vcol_rgb=(1.00, 0.98, 0.95) if is_front else (0.96, 0.94, 0.91),
        )
        g_out = gz1 + 0.04 if is_front else gz0 - 0.04
        # Gable base tie-beam (y=4.15..4.34)
        _box_g(bm, -W_HALF - 0.06, W_HALF + 0.06, 4.15, 4.34, g_out - 0.06, g_out + 0.06, bevel=0.008, mat_idx=mats["oak"])
        if is_front:
            # Left bay: curved knee-strut + left jetty arch brace + left vertical stud
            left_strut_pts = [
                kit.g2b(-3.25, 4.24, g_out),
                kit.g2b(-2.55, 4.92, g_out),
                kit.g2b(-1.80, 5.56, g_out),
            ]
            kit.add_bm_tube(bm, left_strut_pts, [0.064, 0.060, 0.056], segments=4, mat_idx=mats["oak"], smooth=False)
            left_arch_pts = [
                kit.g2b(-2.35, 4.28, g_out),
                kit.g2b(-2.02, 4.66, g_out),
                kit.g2b(-1.70, 5.02, g_out),
            ]
            kit.add_bm_tube(bm, left_arch_pts, [0.056, 0.052, 0.048], segments=4, mat_idx=mats["oak"], smooth=False)
            _box_g(bm, -1.775, -1.625, 4.15, 5.80, g_out - 0.055, g_out + 0.055, bevel=0.010, mat_idx=mats["oak"])
            # Right bay: 2 staggered vertical oak studs + horizontal mid-rail (strictly inside gable slope!)
            _box_g(bm, 2.535, 2.665, 4.28, 5.25, g_out - 0.055, g_out + 0.055, bevel=0.008, mat_idx=mats["oak"])
            _box_g(bm, 3.285, 3.415, 4.28, 4.86, g_out - 0.055, g_out + 0.055, bevel=0.008, mat_idx=mats["oak"])
            _box_g(bm, 2.15, 3.36, 4.74, 4.86, g_out - 0.05, g_out + 0.05, bevel=0.008, mat_idx=mats["oak"])
            # Upper gable: diagonal chevron queen-braces flanking the attic loft window
            for sx in (-1.0, 1.0):
                chevron_pts = [
                    kit.g2b(sx * 0.58, 5.94, g_out),
                    kit.g2b(sx * 0.92, 6.28, g_out),
                    kit.g2b(sx * 1.25, 6.62, g_out),
                ]
                kit.add_bm_tube(bm, chevron_pts, [0.054, 0.050, 0.046], segments=4, mat_idx=mats["oak"], smooth=False)
        else:
            for sx in (-1.0, 1.0):
                strut_pts = [
                    kit.g2b(sx * 3.45, 4.24, g_out),
                    kit.g2b(sx * 2.65, 5.02, g_out),
                    kit.g2b(sx * 1.70, 5.64, g_out),
                ]
                kit.add_bm_tube(bm, strut_pts, [0.068, 0.064, 0.060], segments=4, mat_idx=mats["oak"], smooth=False)
                upper_brace_pts = [
                    kit.g2b(sx * 1.55, 5.92, g_out),
                    kit.g2b(sx * 1.12, 6.56, g_out),
                    kit.g2b(sx * 0.72, 7.18, g_out),
                ]
                kit.add_bm_tube(bm, upper_brace_pts, [0.056, 0.052, 0.048], segments=4, mat_idx=mats["oak"], smooth=False)
            for px in (-1.70, 1.70):
                _box_g(bm, px - 0.075, px + 0.075, 4.15, 5.80, g_out - 0.055, g_out + 0.055, bevel=0.010, mat_idx=mats["oak"])
        _box_g(bm, -2.32, 2.32, 5.74, 5.94, g_out - 0.06, g_out + 0.06, bevel=0.010, mat_idx=mats["oak"])
        if is_front:
            # Split front king-post around the taller arched attic loft window (y=6.50..7.45)
            _box_g(bm, -0.09, 0.09, 5.94, 6.50, g_out - 0.06, g_out + 0.06, bevel=0.008, mat_idx=mats["oak"])
            _box_g(bm, -0.09, 0.09, 7.45, ridge_y - 0.27, g_out - 0.06, g_out + 0.06, bevel=0.008, mat_idx=mats["oak"])
        else:
            _box_g(bm, -0.09, 0.09, 5.94, ridge_y - 0.27, g_out - 0.06, g_out + 0.06, bevel=0.010, mat_idx=mats["oak"])

    # Taller arched attic loft louvered oak frame + diamond-mullioned glazing (x=-0.36..+0.36, y=6.50..7.45, z=D_HALF+0.08..0.22)
    az0, az1 = D_HALF + 0.08, D_HALF + 0.22
    _box_g(bm, -0.38, 0.38, 6.50, 6.57, az0, az1 + 0.03, bevel=0.008, mat_idx=mats["oak"])
    _box_g(bm, -0.38, 0.38, 7.10, 7.17, az0, az1 + 0.02, bevel=0.008, mat_idx=mats["oak"])
    # Arched oak tympanum hood over attic loft window (y=7.15..7.45)
    attic_arch_pts = []
    for k_a in range(9):
        ang = math.pi * k_a / 8.0
        attic_arch_pts.append((0.36 * math.cos(ang), 7.15 + 0.30 * math.sin(ang)))
    kit.add_bm_prism_extrude(bm, attic_arch_pts, az0, az1 + 0.02, bevel=0.006, mat_idx=mats["oak"], rot_matrix=rot_xz, vcol_rgb=(0.90, 0.88, 0.86))
    for sx in (-1.0, 1.0):
        _box_g(bm, sx * 0.32 - 0.04, sx * 0.32 + 0.04, 6.57, 7.10, az0, az1, bevel=0.0, mat_idx=mats["oak"])
        # Louvered side shutters flanking the attic window
        for lx in range(4):
            ly = 6.62 + lx * 0.13
            kit.add_bm_box_beveled(
                bm, kit.g2b(sx * 0.46, ly, az1 - 0.02), (0.18, 0.04, 0.035),
                bevel=0.0, mat_idx=mats["oak"], rot_euler_b=(math.radians(22.0), 0.0, 0.0),
            )
        _box_g(bm, sx * 0.46 - 0.10, sx * 0.46 + 0.10, 6.56, 6.60, az0, az1, bevel=0.0, mat_idx=mats["oak"])
        _box_g(bm, sx * 0.46 - 0.10, sx * 0.46 + 0.10, 7.06, 7.10, az0, az1, bevel=0.0, mat_idx=mats["oak"])
    _add_planar_glazing_pane(
        bm, kit.g2b(0.0, 6.84, az0 + 0.05),
        kit.g2b(1.0, 0.0, 0.0), kit.g2b(0.0, 1.0, 0.0), kit.g2b(0.0, 0.0, 1.0),
        0.56, 0.54, 0.03, mats["glow"],
    )
    # Finer diamond-mullioned oak lattice over attic glazing
    _box_g(bm, -0.018, 0.018, 6.57, 7.10, az1 - 0.03, az1, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -0.28, 0.28, 6.82, 6.86, az1 - 0.03, az1, bevel=0.0, mat_idx=mats["oak"])
    for rot_d in (math.radians(45.0), math.radians(-45.0)):
        kit.add_bm_box_beveled(
            bm, kit.g2b(0.0, 6.84, az1 - 0.015), (0.38, 0.025, 0.028),
            bevel=0.0, mat_idx=mats["oak"], rot_euler_b=(0.0, rot_d, 0.0),
        )

    # 3. Projecting Front Upper-Story Jetty (y=3.84..5.68, z=D_HALF..D_HALF+0.28) + 4 Jetty Corbels + Balcony & Hood
    jetty_z0 = D_HALF
    jetty_z1 = D_HALF + 0.28
    _box_g(bm, -2.15, 2.15, 3.84, 5.68, jetty_z0, jetty_z1, bevel=0.014, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))
    _box_g(bm, -2.20, 2.20, 3.84, 4.02, jetty_z0 - 0.02, jetty_z1 + 0.04, bevel=0.012, mat_idx=mats["oak"])
    _box_g(bm, -2.20, 2.20, 5.58, 5.72, jetty_z0 - 0.02, jetty_z1 + 0.04, bevel=0.010, mat_idx=mats["oak"])
    for jpx in (-2.10, -1.10, 1.10, 2.10):
        _box_g(bm, jpx - 0.075, jpx + 0.075, 4.02, 5.58, jetty_z1 - 0.03, jetty_z1 + 0.04, bevel=0.010, mat_idx=mats["oak"])
    # 4 carved oak jetty corbels supporting the projecting upper-story bressummer
    for jcx in (-1.95, -0.95, 0.95, 1.95):
        pts_jc = [
            kit.g2b(jcx, 3.56, jetty_z0 + 0.02),
            kit.g2b(jcx, 3.72, jetty_z0 + 0.14),
            kit.g2b(jcx, 3.88, jetty_z1 + 0.01),
        ]
        kit.add_bm_tube(bm, pts_jc, [0.056, 0.052, 0.046], segments=6, mat_idx=mats["oak"], smooth=False)

    _box_g(bm, -1.42, 1.42, 4.14, 4.28, jetty_z1 - 0.04, D_HALF + 0.92, bevel=0.014, mat_idx=mats["oak"])
    for cx in (-1.20, 0.0, 1.20):
        kit.add_bm_tube(
            bm,
            [kit.g2b(cx, 3.84, jetty_z1 - 0.02), kit.g2b(cx, 4.02, D_HALF + 0.50), kit.g2b(cx, 4.16, D_HALF + 0.84)],
            [0.062, 0.058, 0.050],
            segments=6,
            mat_idx=mats["oak"],
            smooth=False,
        )
    _box_g(bm, -1.40, 1.40, 4.84, 4.93, D_HALF + 0.80, D_HALF + 0.91, bevel=0.012, mat_idx=mats["oak"])
    for sx in (-1.0, 1.0):
        _box_g(bm, sx * 1.36 - 0.07, sx * 1.36 + 0.07, 4.28, 5.76, D_HALF + 0.78, D_HALF + 0.91, bevel=0.012, mat_idx=mats["oak"])
        _box_g(bm, sx * 1.40 - 0.05, sx * 1.40 + 0.05, 4.84, 4.93, jetty_z1 - 0.04, D_HALF + 0.86, bevel=0.0, mat_idx=mats["oak"])
    for px in (-0.98, -0.60, -0.22, 0.22, 0.60, 0.98):
        _box_g(bm, px - 0.04, px + 0.04, 4.28, 4.86, D_HALF + 0.81, D_HALF + 0.89, bevel=0.0, mat_idx=mats["oak"])

    # Two hanging oak/brass flower boxes on balcony rail (x=+-0.88, y=4.62..4.82, z=D_HALF+0.86..1.04)
    for box_idx, bx in enumerate((-0.88, 0.88)):
        _box_g(bm, bx - 0.34, bx + 0.34, 4.62, 4.82, D_HALF + 0.86, D_HALF + 1.04, bevel=0.008, mat_idx=mats["oak"])
        for br_x in (bx - 0.22, bx + 0.22):
            _box_g(bm, br_x - 0.02, br_x + 0.02, 4.58, 4.92, D_HALF + 0.84, D_HALF + 0.88, bevel=0.0, mat_idx=mats["brass"])
            _box_g(bm, br_x - 0.02, br_x + 0.02, 4.58, 4.63, D_HALF + 0.86, D_HALF + 1.05, bevel=0.0, mat_idx=mats["brass"])
        for k in range(3):
            ox = bx + (k - 1) * 0.20
            pos_b = kit.g2b(ox, 4.84 + 0.03 * (k % 2), D_HALF + 0.98)
            card_n = kit.g2b((k - 1) * 0.25, 0.55, 0.80).normalized()
            ax_u = Vector((1.0, 0.0, 0.0)).cross(card_n).normalized()
            ax_v = card_n.cross(ax_u).normalized()
            _add_foliage_card(
                bm, pos_b, ax_u, ax_v, card_n,
                width=0.28, height=0.26, cup_depth=0.035,
                mat_idx=mats["ivy"], h_sway=0.35, edge_flutter=0.45,
                vcol_rgb=(0.74 + 0.08 * k, 0.88, 0.64), subdiv_2x2=False,
            )
        for k in range(2):
            ox = bx + (k - 0.5) * 0.22
            pos_b = kit.g2b(ox, 4.88, D_HALF + 0.96)
            card_n = kit.g2b((k - 0.5) * 0.25, 0.78, 0.58).normalized()
            ax_u = Vector((1.0, 0.0, 0.0)).cross(card_n).normalized()
            ax_v = card_n.cross(ax_u).normalized()
            _add_foliage_card(
                bm, pos_b, ax_u, ax_v, card_n,
                width=0.24, height=0.24, cup_depth=0.03,
                mat_idx=mats["blossom"], h_sway=0.38, edge_flutter=0.50,
                vcol_rgb=(1.0, 0.86 + 0.08 * ((k + box_idx) % 2), 0.92), subdiv_2x2=False,
            )

    hood_ang = math.radians(24.0)
    u_ridge_b = kit.g2b(0.0, 0.0, 1.0)
    hood_origin_b = kit.g2b(0.0, 6.32, D_HALF + 0.56)
    for sx in (-1.0, 1.0):
        v_hood_b = kit.g2b(-sx * math.cos(hood_ang), math.sin(hood_ang), 0.0)
        _add_slope_panel_with_uv(
            bm,
            Vector((sx * 0.78, 5.98, D_HALF + 0.56)),
            (1.74, 1.08, 0.11),
            (0.0, sx * hood_ang, 0.0),
            hood_origin_b,
            u_ridge_b,
            v_hood_b,
            mat_idx=mats["roof"],
            bevel=0.015,
            scale_u=1.2,
            scale_v=1.2,
        )
        kit.add_bm_box_beveled(
            bm,
            kit.g2b(sx * 0.78, 5.90, D_HALF + 1.04),
            (1.74, 0.08, 0.14),
            bevel=0.010,
            mat_idx=mats["oak"],
            rot_euler_b=(0.0, sx * hood_ang, 0.0),
        )
    # Molded mat_roof_trim ridge cap on balcony hood
    _add_half_barrel_tile(
        bm,
        kit.g2b(0.0, 6.26, D_HALF + 0.55),
        (0.0, 0.0, 0.0),
        radius=0.11,
        height=0.13,
        length=1.08,
        origin_b=hood_origin_b,
        u_axis_b=u_ridge_b,
        v_axis_b=kit.g2b(1.0, 0.0, 0.0),
        mat_idx=mats["trim"],
        scale_u=1.0,
        scale_v=1.0,
        extrude_along_y=True,
    )

    _add_window_assembly(
        bm,
        Vector((0.0, 0.0, jetty_z1)),
        1.14,
        4.32,
        5.50,
        Vector((0, 0, 1)),
        mats,
        with_flower_box=False,
        with_shutters=True,
        shutter_w=0.32,
        shutter_yaws_deg=(13.5, 11.5),
        recess_n=-0.24,
        seed=5,
    )

    # 4. Seamless Bell-Cast Overhanging Roof Slopes meeting edge-to-edge at knuckle (x_k=3.15, y_k=5.25)
    slope_len_u = math.hypot(x_k, ridge_y - y_k)          # 4.7836m
    slope_ang = math.atan2(ridge_y - y_k, x_k)            # 48.81 deg
    slope_len_f = math.hypot(eave_x - x_k, y_k - eave_y)  # 2.408m
    flare_ang = math.atan2(y_k - eave_y, eave_x - x_k)    # 30.72 deg
    ridge_origin_b = kit.g2b(0.0, ridge_y, 0.0)

    for sx in (-1.0, 1.0):
        v_slope_b = kit.g2b(-sx * math.cos(slope_ang), math.sin(slope_ang), 0.0)
        v_flare_b = kit.g2b(-sx * math.cos(flare_ang), math.sin(flare_ang), 0.0)

        up_c = Vector((sx * (0.5 * x_k), 0.5 * (ridge_y + y_k), 0.0))
        _add_slope_panel_with_uv(
            bm, up_c, (slope_len_u + 0.06, z_front - z_back, 0.18),
            (0.0, sx * slope_ang, 0.0),
            ridge_origin_b, u_ridge_b, v_slope_b, mat_idx=mats["roof"], bevel=0.018,
        )

        fl_c = Vector((sx * (0.5 * (x_k + eave_x)), 0.5 * (y_k + eave_y), 0.0))
        _add_slope_panel_with_uv(
            bm, fl_c, (slope_len_f + 0.06, z_front - z_back, 0.16),
            (0.0, sx * flare_ang, 0.0),
            ridge_origin_b, u_ridge_b, v_flare_b, mat_idx=mats["roof"], bevel=0.018,
        )

        # 4 subtle stepped horizontal tile-course ledges (~0.018m proud step down each slope)
        up_tang_g = Vector((sx * math.cos(slope_ang), -math.sin(slope_ang), 0.0))
        up_nrm_g = Vector((sx * math.sin(slope_ang), math.cos(slope_ang), 0.0))
        for ci, s_off in enumerate((-1.55, -0.35, 0.85)):
            lc = up_c + up_tang_g * s_off + up_nrm_g * 0.088
            _add_slope_panel_with_uv(
                bm, lc, (0.34, z_front - z_back - 0.04, 0.028),
                (0.0, sx * slope_ang, 0.0),
                ridge_origin_b, u_ridge_b, v_slope_b, mat_idx=mats["roof"], bevel=0.0,
                vcol_rgb=(0.94 - 0.02 * ci, 0.94 - 0.02 * ci, 0.94 - 0.02 * ci),
            )
        fl_tang_g = Vector((sx * math.cos(flare_ang), -math.sin(flare_ang), 0.0))
        fl_nrm_g = Vector((sx * math.sin(flare_ang), math.cos(flare_ang), 0.0))
        lc_fl = fl_c + fl_tang_g * (-0.25) + fl_nrm_g * 0.078
        _add_slope_panel_with_uv(
            bm, lc_fl, (0.34, z_front - z_back - 0.04, 0.028),
            (0.0, sx * flare_ang, 0.0),
            ridge_origin_b, u_ridge_b, v_flare_b, mat_idx=mats["roof"], bevel=0.0,
            vcol_rgb=(0.90, 0.90, 0.90),
        )

        # 22 Modeled 3D Scalloped Half-Barrel Eaves Tiles (segments=4) overhanging eave edges
        n_eave_tiles = 22
        tile_span_z = (z_front - z_back) - 0.36
        eave_tip_s = slope_len_f * 0.5 - 0.14
        tile_base_g = fl_c + fl_tang_g * eave_tip_s + fl_nrm_g * 0.076
        for tk in range(n_eave_tiles):
            tz = (z_back + 0.18) + (tk + 0.5) * (tile_span_z / float(n_eave_tiles))
            tb_pos = kit.g2b(tile_base_g.x, tile_base_g.y, tz)
            v_t = 0.92 + 0.10 * _hash01(tk + (0 if sx < 0 else 40), 71)
            _add_half_barrel_tile(
                bm,
                tb_pos,
                (0.0, sx * flare_ang, 0.0),
                radius=0.165,
                height=0.092,
                length=0.52,
                origin_b=ridge_origin_b,
                u_axis_b=u_ridge_b,
                v_axis_b=v_flare_b,
                mat_idx=mats["roof"],
                vcol_rgb=(v_t, v_t * 0.99, v_t * 0.98),
                extrude_along_y=False,
            )

        # 2-segment bent oak bargeboards matching slope_ang & flare_ang + curved knee brackets
        for gz_sign, gz in ((1.0, z_front - 0.08), (-1.0, z_back + 0.08)):
            kit.add_bm_box_beveled(
                bm,
                kit.g2b(up_c.x, up_c.y - 0.04, gz),
                (slope_len_u + 0.04, 0.17, 0.26),
                bevel=0.012,
                mat_idx=mats["oak"],
                rot_euler_b=(0.0, sx * slope_ang, 0.0),
            )
            kit.add_bm_box_beveled(
                bm,
                kit.g2b(fl_c.x, fl_c.y - 0.04, gz),
                (slope_len_f + 0.04, 0.17, 0.26),
                bevel=0.012,
                mat_idx=mats["oak"],
                rot_euler_b=(0.0, sx * flare_ang, 0.0),
            )
            g_wall_z = gz_sign * (D_HALF + 0.12)
            for frac in (0.30, 0.58, 0.82):
                bx_abs = eave_x * frac
                bx = sx * bx_abs
                if bx_abs <= x_k:
                    by = ridge_y - ((ridge_y - y_k) / x_k) * bx_abs - 0.12
                else:
                    by = y_k - ((y_k - eave_y) / (eave_x - x_k)) * (bx_abs - x_k) - 0.12
                b_pts = [
                    kit.g2b(bx, by - 0.42, g_wall_z),
                    kit.g2b(bx, by - 0.18, g_wall_z + gz_sign * 0.34),
                    kit.g2b(bx, by - 0.02, gz - gz_sign * 0.04),
                ]
                kit.add_bm_tube(bm, b_pts, [0.056, 0.050, 0.044], segments=6, mat_idx=mats["oak"], smooth=False)

        # Exposed oak rafter tails cleanly tucked -0.12m along flare normal (x=4.24..5.07), clear of side brackets
        rafter_mid_g = Vector((sx * 4.72, y_k - ((y_k - eave_y) / (eave_x - x_k)) * (4.72 - x_k), 0.0)) - fl_nrm_g * 0.12
        for rz in (-3.75, -2.25, -0.75, 0.75, 2.25, 3.75):
            kit.add_bm_box_beveled(
                bm,
                kit.g2b(rafter_mid_g.x, rafter_mid_g.y, rz),
                (0.96, 0.095, 0.105),
                bevel=0.0,
                mat_idx=mats["oak"],
                rot_euler_b=(0.0, sx * flare_ang, 0.0),
            )

    # 5. Molded mat_roof_trim Ridge Cap Tiles + Apex Drop-Finials + Brass Finials & Cresting
    n_ridge_caps = 14
    ridge_span = z_front - z_back
    cap_len = (ridge_span / float(n_ridge_caps)) + 0.04
    for rk in range(n_ridge_caps):
        rz = z_back + (rk + 0.5) * (ridge_span / float(n_ridge_caps))
        v_r = 0.93 + 0.09 * _hash01(rk, 33)
        _add_half_barrel_tile(
            bm,
            kit.g2b(0.0, ridge_y - 0.01, rz),
            (0.0, 0.0, 0.0),
            radius=0.17,
            height=0.19,
            length=cap_len,
            origin_b=ridge_origin_b,
            u_axis_b=u_ridge_b,
            v_axis_b=kit.g2b(1.0, 0.0, 0.0),
            mat_idx=mats["trim"],
            scale_u=1.0,
            scale_v=1.0,
            vcol_rgb=(v_r, v_r, v_r * 0.98),
            extrude_along_y=True,
        )

    for fz in (z_front - 0.24, z_back + 0.24):
        finial_prof = [
            (0.11, ridge_y + 0.12),
            (0.06, ridge_y + 0.19),
            (0.09, ridge_y + 0.25),
            (0.035, ridge_y + 0.31),
            (0.012, ridge_y + 0.37),
        ]
        kit.add_bm_lathe(bm, finial_prof, segments=10, center_b=kit.g2b(0.0, 0.0, fz), mat_idx=mats["brass"])

    for cz in (-3.15, -2.10, -1.05, 0.0, 1.05, 2.10, 3.15):
        kit.add_bm_ring_beveled(
            bm, 0.095, 0.065, 0.014, bevel=0.003, segments=8,
            center_b=kit.g2b(0.0, ridge_y + 0.24, cz),
            rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "Y"), mat_idx=mats["brass"],
        )
        _box_g(bm, -0.02, 0.02, ridge_y + 0.17, ridge_y + 0.33, cz - 0.02, cz + 0.02, bevel=0.0, mat_idx=mats["brass"])

    for gz_sign, gz_face in ((1.0, z_front - 0.03), (-1.0, z_back + 0.03)):
        # Turned oak apex drop-finial hanging cleanly beneath the ridge bargeboard junction
        drop_gz = gz_sign * (z_front - 0.08)
        drop_prof = [
            (0.012, ridge_y - 0.44),
            (0.052, ridge_y - 0.36),
            (0.034, ridge_y - 0.28),
            (0.064, ridge_y - 0.18),
            (0.048, ridge_y - 0.04),
        ]
        kit.add_bm_lathe(bm, drop_prof, segments=8, center_b=kit.g2b(0.0, 0.0, drop_gz), mat_idx=mats["oak"])

        kit.add_bm_ring_beveled(
            bm, 0.20, 0.15, 0.018, bevel=0.004, segments=10,
            center_b=kit.g2b(0.0, ridge_y - 0.72, gz_face),
            rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "X"), mat_idx=mats["brass"],
        )
        for sx in (-1.0, 1.0):
            scroll_pts = [
                kit.g2b(sx * 0.18, ridge_y - 0.66, gz_face),
                kit.g2b(sx * 0.42, ridge_y - 0.74, gz_face),
                kit.g2b(sx * 0.60, ridge_y - 0.88, gz_face),
                kit.g2b(sx * 0.50, ridge_y - 0.98, gz_face),
            ]
            kit.add_bm_tube(bm, scroll_pts, [0.018, 0.016, 0.014, 0.011], segments=5, mat_idx=mats["brass"], smooth=True)

    # 6. Stepped Stone Chimney on Front-West Roof Slope (x=-2.45m, z=+1.45m) scaled to taller ridge_y=8.85m
    ch_x, ch_z = -2.45, 1.45
    _box_g(bm, ch_x - 0.48, ch_x + 0.48, 5.20, 6.95, ch_z - 0.48, ch_z + 0.48, bevel=0.018, mat_idx=mats["ashlar"], vcol_rgb=(0.94, 0.92, 0.90))
    _box_g(bm, ch_x - 0.40, ch_x + 0.40, 6.95, 8.32, ch_z - 0.40, ch_z + 0.40, bevel=0.018, mat_idx=mats["ashlar"], vcol_rgb=(0.99, 0.97, 0.94))
    _box_g(bm, ch_x - 0.45, ch_x + 0.45, 8.14, 8.24, ch_z - 0.45, ch_z + 0.45, bevel=0.012, mat_idx=mats["ashlar"])
    _box_g(bm, ch_x - 0.50, ch_x + 0.50, 8.32, 8.50, ch_z - 0.50, ch_z + 0.50, bevel=0.018, mat_idx=mats["trim"], vcol_rgb=(0.96, 0.94, 0.92))
    for pz in (ch_z - 0.20, ch_z + 0.20):
        kit.add_bm_lathe(
            bm, [(0.13, 8.50), (0.11, 8.76), (0.145, 8.80)],
            segments=8, center_b=kit.g2b(ch_x, 0.0, pz), mat_idx=mats["trim"], vcol_rgb=(0.94, 0.92, 0.90),
        )

    # 7. Pitched Gable Dormer on East Roof Slope (x=+1.68..+3.28m, z=+0.40m, facing +X)
    dm_z = 0.40
    dm_w_half = 0.76
    dm_x0, dm_x1 = 1.68, 3.28
    dm_roof_x0 = 0.94
    dm_y0_cheek = 5.10
    dm_y0, dm_y1 = 5.38, 6.64
    dm_peak_y = 7.42
    # Plaster cheek body & front gable triangle (+90 deg Y maps (px,py,pz) -> (pz,py,-px), so +X in [dm_x0, dm_x1])
    _box_g(bm, dm_x0, dm_x1, dm_y0_cheek, dm_y1, dm_z - dm_w_half, dm_z + dm_w_half, bevel=0.012, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
    rot_yz = Matrix.Rotation(math.radians(90.0), 4, "Y")
    dormer_gable_pts = [
        (-(dm_y1 - 0.02), -dm_z - dm_w_half),
        (-(dm_y1 - 0.02), -dm_z + dm_w_half),
        (-dm_peak_y, -dm_z),
    ]
    kit.add_bm_prism_extrude(bm, dormer_gable_pts, dm_x0, dm_x1, bevel=0.010, mat_idx=mats["plaster"], rot_matrix=rot_yz, vcol_rgb=(0.98, 0.96, 0.93))

    # Dormer oak corner posts, sill, carved sill brackets, brass gable crest diamond & sill flower box
    for sz in (-1.0, 1.0):
        pz = dm_z + sz * (dm_w_half - 0.04)
        _box_g(bm, dm_x1 - 0.06, dm_x1 + 0.04, dm_y0 + 0.20, dm_y1, pz - 0.055, pz + 0.055, bevel=0.008, mat_idx=mats["oak"])
        _box_g(bm, dm_x1 - 0.04, dm_x1 + 0.12, dm_y0 + 0.06, dm_y0 + 0.20, dm_z + sz * 0.52 - 0.045, dm_z + sz * 0.52 + 0.045, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, dm_x1 - 0.04, dm_x1 + 0.14, dm_y0 + 0.20, dm_y0 + 0.30, dm_z - dm_w_half - 0.04, dm_z + dm_w_half + 0.04, bevel=0.010, mat_idx=mats["oak"])
    kit.add_bm_box_beveled(
        bm,
        kit.g2b(dm_x1 + 0.04, dm_peak_y - 0.34, dm_z),
        (0.03, 0.14, 0.14),
        bevel=0.004,
        mat_idx=mats["brass"],
        rot_euler_b=(math.radians(45.0), 0.0, 0.0),
    )

    # Compact dormer sill flower box (3 ivy + 2 blossom cards)
    _box_g(bm, dm_x1 + 0.08, dm_x1 + 0.24, dm_y0 + 0.22, dm_y0 + 0.36, dm_z - 0.50, dm_z + 0.50, bevel=0.006, mat_idx=mats["oak"])
    for k in range(3):
        dz = dm_z + (k - 1) * 0.30
        pos_b = kit.g2b(dm_x1 + 0.22, dm_y0 + 0.38, dz)
        card_n = kit.g2b(0.76, 0.52, (k - 1) * 0.32).normalized()
        ax_u = Vector((0.0, 0.0, 1.0)).cross(card_n).normalized()
        ax_v = card_n.cross(ax_u).normalized()
        _add_foliage_card(
            bm, pos_b, ax_u, ax_v, card_n,
            width=0.26, height=0.24, cup_depth=0.03,
            mat_idx=mats["ivy"], h_sway=0.40, edge_flutter=0.45,
            vcol_rgb=(0.74 + 0.08 * k, 0.88, 0.64), subdiv_2x2=False,
        )
    for k in range(2):
        dz = dm_z + (k - 0.5) * 0.32
        pos_b = kit.g2b(dm_x1 + 0.19, dm_y0 + 0.42, dz)
        card_n = kit.g2b(0.62, 0.72, (k - 0.5) * 0.30).normalized()
        ax_u = Vector((0.0, 0.0, 1.0)).cross(card_n).normalized()
        ax_v = card_n.cross(ax_u).normalized()
        _add_foliage_card(
            bm, pos_b, ax_u, ax_v, card_n,
            width=0.22, height=0.22, cup_depth=0.025,
            mat_idx=mats["blossom"], h_sway=0.42, edge_flutter=0.50,
            vcol_rgb=(1.0, 0.88 + 0.08 * k, 0.92), subdiv_2x2=False,
        )

    # Dormer recessed glowing casement window facing +X
    d_pane_c = kit.g2b(dm_x1 - 0.03, 0.5 * (dm_y0 + 0.32 + dm_y1 - 0.08), dm_z)
    _add_planar_glazing_pane(
        bm, d_pane_c,
        kit.g2b(0.0, 0.0, -1.0), kit.g2b(0.0, 1.0, 0.0), kit.g2b(1.0, 0.0, 0.0),
        0.92, 0.82, 0.04, mats["glow"],
    )
    _box_g(bm, dm_x1 - 0.01, dm_x1 + 0.04, dm_y0 + 0.32, dm_y1 - 0.08, dm_z - 0.028, dm_z + 0.028, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, dm_x1 - 0.01, dm_x1 + 0.04, 6.12, 6.17, dm_z - 0.48, dm_z + 0.48, bevel=0.0, mat_idx=mats["oak"])

    # Dormer pitched roof slopes (+sz * d_ang forms true A-frame gable, ridge y~7.42 > outer eave y~6.56)
    d_run = dm_w_half + 0.24  # 1.00
    d_rise = dm_peak_y - (dm_y1 - 0.08)  # 0.86
    d_ang = math.atan2(d_rise, d_run)
    d_slen = math.hypot(d_run, d_rise)
    d_origin_b = kit.g2b(dm_roof_x0, dm_peak_y, dm_z)
    d_u_axis_b = kit.g2b(1.0, 0.0, 0.0)
    for sz in (-1.0, 1.0):
        v_dorm_b = kit.g2b(0.0, math.sin(d_ang), -sz * math.cos(d_ang))
        _add_slope_panel_with_uv(
            bm,
            Vector((0.5 * (dm_roof_x0 + dm_x1 + 0.26), 0.5 * (dm_peak_y + dm_y1 - 0.08), dm_z + sz * (d_run * 0.50))),
            (dm_x1 - dm_roof_x0 + 0.30, d_slen * 1.04, 0.11),
            (sz * d_ang, 0.0, 0.0),
            d_origin_b, d_u_axis_b, v_dorm_b,
            mat_idx=mats["roof"], bevel=0.012, scale_u=1.2, scale_v=1.2,
        )
        # Dormer front oak bargeboard
        kit.add_bm_box_beveled(
            bm,
            kit.g2b(dm_x1 + 0.24, 0.5 * (dm_peak_y + dm_y1 - 0.08) - 0.03, dm_z + sz * (d_run * 0.50)),
            (0.09, d_slen * 1.04, 0.14),
            bevel=0.008,
            mat_idx=mats["oak"],
            rot_euler_b=(sz * d_ang, 0.0, 0.0),
        )
    # Dormer mat_roof_trim ridge cap
    _add_half_barrel_tile(
        bm,
        kit.g2b(0.5 * (dm_roof_x0 + dm_x1 + 0.32), dm_peak_y + 0.02, dm_z),
        (0.0, 0.0, 0.0),
        radius=0.11,
        height=0.13,
        length=dm_x1 - dm_roof_x0 + 0.34,
        origin_b=d_origin_b,
        u_axis_b=d_u_axis_b,
        v_axis_b=kit.g2b(0.0, 0.0, 1.0),
        mat_idx=mats["trim"],
        scale_u=1.0,
        scale_v=1.0,
        extrude_along_y=False,
    )

    # Bake cavity AO + under-eave shadow band + metal VCOL sheen
    kit.bake_cavity_and_band_ao(
        bm,
        cavity_strength=0.25,
        z_bands=[
            (3.34, 4.02, 0.62, "down"),  # under-eave brackets, rafters & soffit band
        ],
    )
    _bake_metal_sheen_vcol(bm, {mats["brass"], mats["iron"]})

    obj = kit.finalize_mesh_object(
        obj_name,
        bm,
        mat_names,
        smooth_sharp_angle_deg=38.0,
        box_uv_scale=2.0,
        preserve_uv_mats={mats["roof"], mats["trim"], mats["glow"], mats["ivy"], mats["blossom"]},
    )
    for mat in obj.data.materials:
        if mat and mat.use_nodes:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Emission Strength" in bsdf.inputs and bsdf.inputs["Emission Strength"].default_value > 1.0:
                bsdf.inputs["Emission Strength"].default_value = 1.0
    kit.export_glb([obj], out_filename, expected_min_y=3.32, min_y_tol=0.05)


def main() -> None:
    build_townhouse_body()
    build_townhouse_roof("mat_roof_slate", "maro_townhouse_walkin_roof.glb", "TownhouseRoof")
    build_townhouse_roof("mat_roof_terracotta", "maro_townhouse_terracotta_roof.glb", "TownhouseRoofTerracotta")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
