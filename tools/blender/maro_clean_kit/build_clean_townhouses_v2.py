"""Stage 2 Layer 2B: Build 5 Compact Solid-Facade Townhouse Variants (Blender 4.5.11 LTS).

Outputs into game-client/assets/models/env/maro-clean/ (all min_y=0.000m, <=1.0 MiB, body<=5.70x4.76m, roof<=6.42x5.40m):
  - maro_townhouse_1f_a.glb  (5.20m W x 4.70m D x 6.65m H, Front-Gable, terracotta roof, side chimney + pot)
  - maro_townhouse_1f_b.glb  (5.60m W x 4.60m D x 6.55m H, Side-Gable + front dormer + chimney, terracotta roof)
  - maro_townhouse_2f_a.glb  (5.52m W x 4.64m D x 11.45m H, Tall Front-Gable + 2F jetty + chimney, >=0.34m door recess, terracotta roof)
  - maro_townhouse_2f_b.glb  (5.70m W x 4.76m D x 11.80m H, Side-Gable + 2F flower balcony + dormer, dusty slate-blue roof)
  - maro_townhouse_2f_c.glb  (5.50m W x 4.70m D x 11.65m H, L-Shaped Cross-Gable + side bay + chimney, terracotta roof)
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
    bevel: float = 0.012,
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


def _beam_g(
    bm: bmesh.types.BMesh,
    p0_g: Vector,
    p1_g: Vector,
    radius: float,
    mat_idx: int,
    segments: int = 4,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    kit.add_bm_tube(
        bm,
        [kit.g2b(p0_g.x, p0_g.y, p0_g.z), kit.g2b(p1_g.x, p1_g.y, p1_g.z)],
        [radius, radius],
        segments=segments, mat_idx=mat_idx, smooth=False, vcol_rgb=vcol_rgb,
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
    mat_idx: int,
    h_sway: float,
    edge_flutter: float,
    vcol_rgb: tuple[float, float, float],
) -> None:
    uv0_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    uv2_layer = bm.loops.layers.uv.get("UV2") or bm.loops.layers.uv.new("UV2")
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    u_n, v_n = ax_u.normalized(), ax_v.normalized()
    hw, hh = width * 0.5, height * 0.5
    rgba = (vcol_rgb[0], vcol_rgb[1], vcol_rgb[2], 1.0)
    verts = [bm.verts.new(center_b + u_n * (cx * hw) + v_n * (cy * hh)) for cx, cy in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))]
    f = bm.faces.new(verts)
    f.material_index = mat_idx
    f.smooth = True
    for loop, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv0_layer].uv = uv
        loop[uv2_layer].uv = (h_sway, edge_flutter)
        loop[col_layer] = rgba


def _add_slope_panel_with_uv(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    size_b: tuple[float, float, float],
    rot_euler_b: tuple[float, float, float],
    origin_b: Vector,
    u_axis_b: Vector,
    v_axis_b: Vector,
    mat_idx: int,
    bevel: float = 0.014,
    scale_u: float = 1.6,
    scale_v: float = 1.6,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    tmp = bmesh.new()
    kit.add_bm_box_beveled(
        tmp, kit.g2b(center_g.x, center_g.y, center_g.z), size_b,
        bevel=bevel, mat_idx=0, rot_euler_b=rot_euler_b, vcol_rgb=vcol_rgb,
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
    tmp = bmesh.new()
    n_arc = 4
    pts_arc = [(radius * math.cos(math.pi * i / float(n_arc)), height * math.sin(math.pi * i / float(n_arc))) for i in range(n_arc + 1)]
    pts_arc.reverse()
    hl = length * 0.5
    if extrude_along_y:
        ring0 = [tmp.verts.new((px, -hl, pz)) for px, pz in pts_arc]
        ring1 = [tmp.verts.new((px, hl, pz)) for px, pz in pts_arc]
    else:
        ring0 = [tmp.verts.new((-hl, px, pz)) for px, pz in pts_arc]
        ring1 = [tmp.verts.new((hl, px, pz)) for px, pz in pts_arc]
    tmp.faces.new(list(reversed(ring0)))
    tmp.faces.new(ring1)
    for i in range(len(pts_arc)):
        j = (i + 1) % len(pts_arc)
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


def _add_story_shell_with_recessed_front_door(
    bm: bmesh.types.BMesh,
    hx: float,
    hz: float,
    y0: float,
    y1: float,
    door_cx: float | None,
    door_hw: float,
    door_apex_y: float,
    mat_idx: int,
    recess_d: float = 0.38,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
    """Build a solid story mass leaving a >=0.34m recessed pocket in front of any doorway opening."""
    if door_cx is None or y0 >= door_apex_y:
        _box_g(bm, -hx, hx, y0, y1, -hz, hz, bevel=0.012, mat_idx=mat_idx, vcol_rgb=vcol_rgb)
        return

    z_back_door = hz - recess_d - 0.04
    _box_g(bm, -hx, hx, y0, y1, -hz, z_back_door, bevel=0.012, mat_idx=mat_idx, vcol_rgb=vcol_rgb)
    if door_cx - door_hw > -hx + 0.02:
        _box_g(bm, -hx, door_cx - door_hw, y0, min(y1, door_apex_y), z_back_door, hz, bevel=0.010, mat_idx=mat_idx, vcol_rgb=vcol_rgb)
    if door_cx + door_hw < hx - 0.02:
        _box_g(bm, door_cx + door_hw, hx, y0, min(y1, door_apex_y), z_back_door, hz, bevel=0.010, mat_idx=mat_idx, vcol_rgb=vcol_rgb)
    if y1 > door_apex_y + 0.02:
        _box_g(bm, -hx, hx, door_apex_y, y1, z_back_door, hz, bevel=0.010, mat_idx=mat_idx, vcol_rgb=vcol_rgb)


def _add_recessed_arched_door(
    bm: bmesh.types.BMesh,
    center_x: float,
    wall_face_z: float,
    mats: dict[str, int],
    door_hw: float = 0.70,
    spring_y: float = 1.52,
    recess_d: float = 0.38,
) -> None:
    """Build >=0.33m recessed arched doorway (2.22m apex) facing +Z with carved oak door & stone arch."""
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    z_out = wall_face_z + 0.06
    z_door = wall_face_z - recess_d
    r_arch = door_hw + 0.22

    for sx in (-1.0, 1.0):
        jx0, jx1 = (center_x + sx * door_hw, center_x + sx * r_arch) if sx > 0 else (center_x + sx * r_arch, center_x + sx * door_hw)
        _box_g(bm, jx0, jx1, 0.00, spring_y, z_door, z_out, bevel=0.012, mat_idx=mats["plinth"], vcol_rgb=(0.94, 0.92, 0.89))

    # Recessed solid carved oak door + stiles strictly <= wall_face_z - 0.34m (>= 0.31m L1 clearance!)
    _box_g(bm, center_x - door_hw, center_x + door_hw, 0.06, spring_y + door_hw, z_door - 0.04, z_door + 0.02, bevel=0.010, mat_idx=mats["oak"], vcol_rgb=(0.90, 0.86, 0.82))
    for px in (-0.34, 0.0, 0.34):
        _box_g(bm, center_x + px - 0.025, center_x + px + 0.025, 0.08, spring_y + door_hw - 0.08, z_door + 0.01, z_door + 0.035, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=(0.76, 0.72, 0.68))
    _box_g(bm, center_x + 0.40, center_x + 0.54, 0.92, 1.06, z_door + 0.01, z_door + 0.055, bevel=0.004, mat_idx=mats["brass"])
    _box_g(bm, center_x - door_hw - 0.04, center_x + door_hw + 0.04, 0.00, 0.06, z_door, z_out, bevel=0.006, mat_idx=mats["ashlar"])

    n_v = 9
    for k in range(n_v):
        a0 = math.pi * k / n_v
        a1 = math.pi * (k + 1) / n_v
        is_key = (k == 4)
        re = r_arch + (0.05 if is_key else 0.0)
        pts = [
            (center_x + door_hw * math.cos(a0), spring_y + door_hw * math.sin(a0)),
            (center_x + re * math.cos(a0), spring_y + re * math.sin(a0)),
            (center_x + re * math.cos(a1), spring_y + re * math.sin(a1)),
            (center_x + door_hw * math.cos(a1), spring_y + door_hw * math.sin(a1)),
        ]
        kit.add_bm_prism_extrude(bm, pts, z_door, z_out + (0.02 if is_key else 0.0), bevel=0.008, mat_idx=mats["ashlar"] if is_key else mats["plinth"], rot_matrix=rot_xz)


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
    shutter_w: float = 0.26,
) -> None:
    n_g = facing_dir_g.normalized()
    t_g = Vector((-n_g.z, 0.0, n_g.x)).normalized()
    n_b = kit.g2b(n_g.x, 0.0, n_g.z).normalized()
    t_b = kit.g2b(t_g.x, 0.0, t_g.z).normalized()
    u_b = Vector((0.0, 0.0, 1.0))
    rot_mat = Matrix((t_b, n_b, u_b)).transposed().to_4x4()
    rot_eul = rot_mat.to_euler("XYZ")

    def place_local(lu: float, ln: float, lz: float, su: float, sn: float, sz: float, bev: float, mat_k: str, vcol_rgb=None):
        pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lu + n_b * ln + u_b * lz
        kit.add_bm_box_beveled(bm, pos_b, (su, sn, sz), bevel=bev, mat_idx=mats[mat_k], rot_euler_b=tuple(rot_eul), vcol_rgb=vcol_rgb)

    h = y1 - y0
    ym = 0.5 * (y0 + y1)
    pane_n = 0.025
    frame_out_n = 0.265
    place_local(0.0, 0.5 * frame_out_n, y0 - 0.045, width + 0.20, frame_out_n + 0.04, 0.09, 0.012, "ashlar", vcol_rgb=(0.98, 0.96, 0.92))
    place_local(0.0, 0.5 * frame_out_n, y1 + 0.05, width + 0.20, frame_out_n + 0.03, 0.10, 0.010, "oak")
    for sx in (-1.0, 1.0):
        place_local(sx * (width * 0.5 - 0.04), 0.5 * (frame_out_n - 0.02), ym, 0.08, frame_out_n, h, 0.0, "oak")

    place_local(0.0, pane_n + 0.02, ym, 0.034, 0.035, h - 0.05, 0.0, "oak")
    place_local(0.0, pane_n + 0.02, ym, width - 0.08, 0.035, 0.034, 0.0, "oak")
    _add_planar_glazing_pane(bm, kit.g2b(center_g.x, 0.0, center_g.z) + n_b * pane_n + u_b * ym, t_b, u_b, n_b, width - 0.10, h - 0.08, 0.028, mats["glow"])

    if with_shutters:
        for sx in (-1.0, 1.0):
            su_c = sx * (width * 0.5 + shutter_w * 0.5 + 0.04)
            place_local(su_c, 0.04, ym, shutter_w, 0.04, h - 0.04, 0.006, "oak", vcol_rgb=(0.88, 0.86, 0.84))
            place_local(su_c, 0.06, ym + 0.18, shutter_w * 0.65, 0.012, 0.024, 0.0, "iron")
            place_local(su_c, 0.06, ym - 0.18, shutter_w * 0.65, 0.012, 0.024, 0.0, "iron")

    if with_flower_box:
        bw = width + 0.04
        place_local(0.0, 0.14, y0 - 0.17, bw, 0.16, 0.14, 0.008, "oak")
        for k in range(3):
            lx = (k - 1) * (bw * 0.30)
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lx + n_b * 0.17 + u_b * (y0 - 0.07)
            cn = (n_b * 0.7 + u_b * 0.7).normalized()
            _add_foliage_card(bm, pos_b, t_b, cn.cross(t_b).normalized(), cn, 0.24, 0.22, mats["ivy"], 0.15, 0.4, (0.78, 0.90, 0.68))
        for k in range(2):
            lx = (k - 0.5) * (bw * 0.32)
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lx + n_b * 0.18 + u_b * (y0 - 0.03)
            cn = (n_b * 0.55 + u_b * 0.83).normalized()
            _add_foliage_card(bm, pos_b, t_b, cn.cross(t_b).normalized(), cn, 0.20, 0.19, mats["blossom"], 0.18, 0.45, (1.0, 0.88 + 0.06 * k, 0.92))


def _add_side_wall_half_timbering(
    bm: bmesh.types.BMesh,
    x_wall: float,
    y0: float,
    y1: float,
    hz: float,
    sign_x: float,
    mats: dict[str, int],
) -> None:
    """Break up side/rear plaster expanses with oak posts, mid rails, and diagonal knee braces."""
    xo = x_wall + sign_x * 0.02
    for pz in (-hz * 0.62, hz * 0.62):
        _box_g(bm, xo - 0.04, xo + 0.04, y0, y1, pz - 0.055, pz + 0.055, bevel=0.008, mat_idx=mats["oak"])
        _beam_g(bm, Vector((xo, y0 + 0.08, pz)), Vector((xo, y1 - 0.14, pz + (0.55 if pz < 0 else -0.55))), 0.042, mats["oak"])


def _build_pitched_roof_along_z(
    bm: bmesh.types.BMesh,
    hx_body: float,
    hz_body: float,
    eave_y: float,
    ridge_y: float,
    overhang_x: float,
    overhang_z: float,
    mats: dict[str, int],
    trim_mat_key: str = "trim",
    with_gable_window: bool = True,
) -> None:
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    eave_x = hx_body + overhang_x
    z_front = hz_body + overhang_z
    z_back = -hz_body - overhang_z
    x_k = hx_body * 0.72
    y_k = eave_y + (ridge_y - eave_y) * 0.30
    mid_y = eave_y + (ridge_y - eave_y) * 0.48
    mid_hw = hx_body * 0.56

    gable_pts = [(-hx_body, eave_y), (hx_body, eave_y), (x_k, y_k - 0.08), (0.0, ridge_y - 0.10), (-x_k, y_k - 0.08)]
    for gz0, gz1 in ((-hz_body - 0.04, -hz_body + 0.12), (hz_body - 0.12, hz_body + 0.04)):
        sign_z = 1.0 if gz1 > 0 else -1.0
        kit.add_bm_prism_extrude(bm, gable_pts, gz0, gz1, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=(0.98, 0.96, 0.93))
        gz_out = gz1 + 0.02 if sign_z > 0 else gz0 - 0.02
        # Rich oak tie-beam, collar-beam, king-post, side studs & diagonal chevron braces!
        _box_g(bm, -hx_body, hx_body, eave_y, eave_y + 0.13, gz_out - 0.04, gz_out + 0.04, bevel=0.006, mat_idx=mats["oak"])
        _box_g(bm, -mid_hw, mid_hw, mid_y, mid_y + 0.12, gz_out - 0.04, gz_out + 0.04, bevel=0.006, mat_idx=mats["oak"])
        _box_g(bm, -0.055, 0.055, eave_y, ridge_y - 0.18, gz_out - 0.04, gz_out + 0.04, bevel=0.006, mat_idx=mats["oak"])
        for sx in (-1.0, 1.0):
            _box_g(bm, sx * (hx_body * 0.44) - 0.045, sx * (hx_body * 0.44) + 0.045, eave_y, mid_y + 0.06, gz_out - 0.035, gz_out + 0.035, bevel=0.005, mat_idx=mats["oak"])
            _beam_g(bm, Vector((sx * (hx_body * 0.82), eave_y + 0.08, gz_out)), Vector((sx * (hx_body * 0.44), mid_y + 0.04, gz_out)), 0.045, mats["oak"])
            _beam_g(bm, Vector((sx * (mid_hw * 0.85), mid_y + 0.06, gz_out)), Vector((0.0, ridge_y - 0.40, gz_out)), 0.042, mats["oak"])
        if with_gable_window:
            _add_window_assembly(
                bm, Vector((0.0, 0.0, gz1 if sign_z > 0 else gz0)),
                0.76, eave_y + 0.24, eave_y + 1.24, Vector((0, 0, sign_z)),
                mats, with_flower_box=False, with_shutters=True, shutter_w=0.22,
            )

    u_ridge_b = kit.g2b(0.0, 0.0, 1.0)
    ridge_orig = kit.g2b(0.0, ridge_y, 0.0)
    sl_u = math.hypot(x_k, ridge_y - y_k)
    ang_u = math.atan2(ridge_y - y_k, x_k)
    sl_f = math.hypot(eave_x - x_k, y_k - eave_y)
    ang_f = math.atan2(y_k - eave_y, eave_x - x_k)

    for sx in (-1.0, 1.0):
        v_u = kit.g2b(-sx * math.cos(ang_u), math.sin(ang_u), 0.0)
        v_f = kit.g2b(-sx * math.cos(ang_f), math.sin(ang_f), 0.0)
        up_c = Vector((sx * 0.5 * x_k, 0.5 * (ridge_y + y_k), 0.0))
        fl_c = Vector((sx * 0.5 * (x_k + eave_x), 0.5 * (y_k + eave_y), 0.0))
        _add_slope_panel_with_uv(bm, up_c, (sl_u + 0.05, z_front - z_back, 0.14), (0.0, sx * ang_u, 0.0), ridge_orig, u_ridge_b, v_u, mats["roof"])
        _add_slope_panel_with_uv(bm, fl_c, (sl_f + 0.05, z_front - z_back, 0.12), (0.0, sx * ang_f, 0.0), ridge_orig, u_ridge_b, v_f, mats["roof"])

        fl_tang = Vector((sx * math.cos(ang_f), -math.sin(ang_f), 0.0))
        fl_nrm = Vector((sx * math.sin(ang_f), math.cos(ang_f), 0.0))
        n_tiles = 14
        span_z = (z_front - z_back) - 0.24
        t_base = fl_c + fl_tang * (sl_f * 0.5 - 0.11) + fl_nrm * 0.058
        for tk in range(n_tiles):
            tz = (z_back + 0.12) + (tk + 0.5) * (span_z / float(n_tiles))
            _add_half_barrel_tile(
                bm, kit.g2b(t_base.x, t_base.y, tz), (0.0, sx * ang_f, 0.0),
                radius=0.135, height=0.075, length=0.38, origin_b=ridge_orig,
                u_axis_b=u_ridge_b, v_axis_b=v_f, mat_idx=mats["roof"],
                vcol_rgb=(0.94 + 0.04 * ((tk % 3) - 1), 0.94, 0.94), extrude_along_y=False,
            )

        for gz in (z_front - 0.06, z_back + 0.06):
            kit.add_bm_box_beveled(bm, kit.g2b(up_c.x, up_c.y - 0.03, gz), (sl_u + 0.04, 0.13, 0.20), bevel=0.008, mat_idx=mats["oak"], rot_euler_b=(0.0, sx * ang_u, 0.0))
            kit.add_bm_box_beveled(bm, kit.g2b(fl_c.x, fl_c.y - 0.03, gz), (sl_f + 0.04, 0.13, 0.20), bevel=0.008, mat_idx=mats["oak"], rot_euler_b=(0.0, sx * ang_f, 0.0))
        # Carved oak eave corbel brackets
        for bz in (-hz_body * 0.65, 0.0, hz_body * 0.65):
            _beam_g(bm, Vector((sx * (hx_body - 0.04), eave_y - 0.36, bz)), Vector((sx * (eave_x - 0.10), eave_y - 0.06, bz)), 0.038, mats["oak"])

    _add_half_barrel_tile(
        bm, kit.g2b(0.0, ridge_y + 0.01, 0.0), (0.0, 0.0, 0.0),
        radius=0.145, height=0.165, length=(z_front - z_back), origin_b=ridge_orig,
        u_axis_b=u_ridge_b, v_axis_b=kit.g2b(1.0, 0.0, 0.0), mat_idx=mats[trim_mat_key], extrude_along_y=True,
    )


def _build_pitched_roof_along_x(
    bm: bmesh.types.BMesh,
    hx_body: float,
    hz_body: float,
    eave_y: float,
    ridge_y: float,
    overhang_x: float,
    overhang_z: float,
    mats: dict[str, int],
    trim_mat_key: str = "trim",
    with_gable_window: bool = True,
    roof_vcol: tuple[float, float, float] | None = None,
) -> None:
    rot_yz = Matrix.Rotation(math.radians(90.0), 4, "Y")
    eave_z = hz_body + overhang_z
    x_left = -hx_body - overhang_x
    x_right = hx_body + overhang_x
    z_k = hz_body * 0.72
    y_k = eave_y + (ridge_y - eave_y) * 0.30
    mid_y = eave_y + (ridge_y - eave_y) * 0.48
    mid_hz = hz_body * 0.56

    gable_pts = [(-y_k + 0.08, -z_k), (-eave_y, -hz_body), (-eave_y, hz_body), (-y_k + 0.08, z_k), (-(ridge_y - 0.10), 0.0)]
    for gx0, gx1 in ((-hx_body - 0.04, -hx_body + 0.12), (hx_body - 0.12, hx_body + 0.04)):
        sign_x = 1.0 if gx1 > 0 else -1.0
        kit.add_bm_prism_extrude(bm, gable_pts, gx0, gx1, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_yz, vcol_rgb=(0.98, 0.96, 0.93))
        gx_out = gx1 + 0.02 if sign_x > 0 else gx0 - 0.02
        _box_g(bm, gx_out - 0.04, gx_out + 0.04, eave_y, eave_y + 0.13, -hz_body, hz_body, bevel=0.006, mat_idx=mats["oak"])
        _box_g(bm, gx_out - 0.04, gx_out + 0.04, mid_y, mid_y + 0.12, -mid_hz, mid_hz, bevel=0.006, mat_idx=mats["oak"])
        _box_g(bm, gx_out - 0.04, gx_out + 0.04, eave_y, ridge_y - 0.18, -0.055, 0.055, bevel=0.006, mat_idx=mats["oak"])
        for sz in (-1.0, 1.0):
            _box_g(bm, gx_out - 0.035, gx_out + 0.035, eave_y, mid_y + 0.06, sz * (hz_body * 0.44) - 0.045, sz * (hz_body * 0.44) + 0.045, bevel=0.005, mat_idx=mats["oak"])
            _beam_g(bm, Vector((gx_out, eave_y + 0.08, sz * (hz_body * 0.82))), Vector((gx_out, mid_y + 0.04, sz * (hz_body * 0.44))), 0.045, mats["oak"])
            _beam_g(bm, Vector((gx_out, mid_y + 0.06, sz * (mid_hz * 0.85))), Vector((gx_out, ridge_y - 0.40, 0.0)), 0.042, mats["oak"])
        if with_gable_window:
            _add_window_assembly(
                bm, Vector((gx1 if sign_x > 0 else gx0, 0.0, 0.0)),
                0.70, eave_y + 0.24, eave_y + 1.22, Vector((sign_x, 0, 0)),
                mats, with_flower_box=False, with_shutters=True, shutter_w=0.20,
            )

    u_ridge_b = kit.g2b(1.0, 0.0, 0.0)
    ridge_orig = kit.g2b(0.0, ridge_y, 0.0)
    sl_u = math.hypot(z_k, ridge_y - y_k)
    ang_u = math.atan2(ridge_y - y_k, z_k)
    sl_f = math.hypot(eave_z - z_k, y_k - eave_y)
    ang_f = math.atan2(y_k - eave_y, eave_z - z_k)

    for sz in (-1.0, 1.0):
        v_u = kit.g2b(0.0, math.sin(ang_u), -sz * math.cos(ang_u))
        v_f = kit.g2b(0.0, math.sin(ang_f), -sz * math.cos(ang_f))
        up_c = Vector((0.0, 0.5 * (ridge_y + y_k), sz * 0.5 * z_k))
        fl_c = Vector((0.0, 0.5 * (y_k + eave_y), sz * 0.5 * (z_k + eave_z)))
        _add_slope_panel_with_uv(bm, up_c, (x_right - x_left, sl_u + 0.05, 0.14), (sz * ang_u, 0.0, 0.0), ridge_orig, u_ridge_b, v_u, mats["roof"], vcol_rgb=roof_vcol)
        _add_slope_panel_with_uv(bm, fl_c, (x_right - x_left, sl_f + 0.05, 0.12), (sz * ang_f, 0.0, 0.0), ridge_orig, u_ridge_b, v_f, mats["roof"], vcol_rgb=roof_vcol)

        fl_tang = Vector((0.0, -math.sin(ang_f), sz * math.cos(ang_f)))
        fl_nrm = Vector((0.0, math.cos(ang_f), sz * math.sin(ang_f)))
        n_tiles = 15
        span_x = (x_right - x_left) - 0.24
        t_base = fl_c + fl_tang * (sl_f * 0.5 - 0.11) + fl_nrm * 0.058
        rc = roof_vcol if roof_vcol is not None else (1.0, 1.0, 1.0)
        for tk in range(n_tiles):
            tx = (x_left + 0.12) + (tk + 0.5) * (span_x / float(n_tiles))
            _add_half_barrel_tile(
                bm, kit.g2b(tx, t_base.y, t_base.z), (sz * ang_f, 0.0, math.radians(90.0)),
                radius=0.135, height=0.075, length=0.38, origin_b=ridge_orig,
                u_axis_b=u_ridge_b, v_axis_b=v_f, mat_idx=mats["roof"],
                vcol_rgb=((0.94 + 0.04 * ((tk % 3) - 1)) * rc[0], 0.94 * rc[1], 0.94 * rc[2]), extrude_along_y=False,
            )

        for gx in (x_left + 0.06, x_right - 0.06):
            kit.add_bm_box_beveled(bm, kit.g2b(gx, up_c.y - 0.03, up_c.z), (0.13, sl_u + 0.04, 0.20), bevel=0.008, mat_idx=mats["oak"], rot_euler_b=(sz * ang_u, 0.0, 0.0))
            kit.add_bm_box_beveled(bm, kit.g2b(gx, fl_c.y - 0.03, fl_c.z), (0.13, sl_f + 0.04, 0.20), bevel=0.008, mat_idx=mats["oak"], rot_euler_b=(sz * ang_f, 0.0, 0.0))
        for bx in (-hx_body * 0.65, 0.0, hx_body * 0.65):
            _beam_g(bm, Vector((bx, eave_y - 0.36, sz * (hz_body - 0.04))), Vector((bx, eave_y - 0.06, sz * (eave_z - 0.10))), 0.038, mats["oak"])

    _add_half_barrel_tile(
        bm, kit.g2b(0.0, ridge_y + 0.01, 0.0), (0.0, 0.0, math.radians(90.0)),
        radius=0.145, height=0.165, length=(x_right - x_left), origin_b=ridge_orig,
        u_axis_b=u_ridge_b, v_axis_b=kit.g2b(0.0, 0.0, 1.0), mat_idx=mats[trim_mat_key], extrude_along_y=True,
    )


def _add_front_dormer(bm: bmesh.types.BMesh, cx: float, base_y: float, z_front: float, mats: dict[str, int], roof_vcol: tuple[float, float, float] | None = None) -> None:
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    hw = 0.60
    top_y = base_y + 1.02
    peak_y = top_y + 0.65
    z0 = z_front - 1.30
    _box_g(bm, cx - hw, cx + hw, base_y - 0.2, top_y, z0, z_front, bevel=0.010, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
    kit.add_bm_prism_extrude(bm, [(cx - hw, top_y - 0.02), (cx + hw, top_y - 0.02), (cx, peak_y)], z0, z_front, bevel=0.008, mat_idx=mats["plaster"], rot_matrix=rot_xz)
    _add_planar_glazing_pane(bm, kit.g2b(cx, 0.5 * (base_y + top_y), z_front + 0.02), kit.g2b(1, 0, 0), kit.g2b(0, 1, 0), kit.g2b(0, 0, 1), 0.68, 0.68, 0.03, mats["glow"])
    _box_g(bm, cx - 0.025, cx + 0.025, base_y + 0.1, top_y - 0.08, z_front + 0.03, z_front + 0.06, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, cx - hw - 0.04, cx + hw + 0.04, base_y + 0.04, base_y + 0.14, z_front - 0.02, z_front + 0.09, bevel=0.008, mat_idx=mats["oak"])

    run = hw + 0.18
    rise = peak_y - (top_y - 0.04)
    ang = math.atan2(rise, run)
    slen = math.hypot(run, rise)
    orig = kit.g2b(cx, peak_y, z_front + 0.18)
    u_ax = kit.g2b(0.0, 0.0, 1.0)
    for sx in (-1.0, 1.0):
        v_ax = kit.g2b(-sx * math.cos(ang), math.sin(ang), 0.0)
        _add_slope_panel_with_uv(bm, Vector((cx + sx * 0.5 * run, 0.5 * (peak_y + top_y - 0.04), 0.5 * (z0 + z_front + 0.18))), (slen + 0.06, (z_front + 0.18) - z0, 0.10), (0.0, sx * ang, 0.0), orig, u_ax, v_ax, mats["roof"], vcol_rgb=roof_vcol)


def _add_chimney_with_pot(bm: bmesh.types.BMesh, cx: float, cz: float, y0: float, y1: float, mats: dict[str, int], cap_key: str = "trim") -> None:
    _box_g(bm, cx - 0.34, cx + 0.34, y0, y1 - 0.22, cz - 0.34, cz + 0.34, bevel=0.014, mat_idx=mats["ashlar"])
    _box_g(bm, cx - 0.40, cx + 0.40, y1 - 0.22, y1, cz - 0.40, cz + 0.40, bevel=0.012, mat_idx=mats[cap_key])
    kit.add_bm_lathe(bm, [(0.15, y1), (0.12, y1 + 0.20), (0.16, y1 + 0.26)], segments=10, center_b=kit.g2b(cx, 0.0, cz), mat_idx=mats[cap_key])


def _finalize_townhouse(bm: bmesh.types.BMesh, mat_names: list[str], mats: dict[str, int], obj_name: str, out_file: str, z_bands: list) -> None:
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.22, z_bands=z_bands)
    obj = kit.finalize_mesh_object(
        obj_name, bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0,
        preserve_uv_mats={mats["roof"], mats["trim"], mats["glow"], mats["ivy"], mats["blossom"]},
        ground_ao_height=0.16, ground_ao_z=0.0, ground_ao_min=0.62,
    )
    for mat in obj.data.materials:
        if mat and mat.use_nodes:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Emission Strength" in bsdf.inputs and bsdf.inputs["Emission Strength"].default_value > 1.0:
                bsdf.inputs["Emission Strength"].default_value = 1.0
    kit.export_glb([obj], out_file, expected_min_y=0.0, min_y_tol=0.01)


def build_townhouse_1f_a() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = ["mat_plaster", "mat_stone_plinth", "mat_ashlar", "mat_oak_timber", "mat_roof_terracotta", "mat_roof_trim", "mat_window_glow", "mat_wrought_iron", "mat_brass", "mat_ivy", "mat_foliage_blossom"]
    mats = {"plaster": 0, "plinth": 1, "ashlar": 2, "oak": 3, "roof": 4, "trim": 5, "glow": 6, "iron": 7, "brass": 8, "ivy": 9, "blossom": 10}

    hx, hz = 2.60, 2.35
    plinth_h, wall_top = 0.95, 3.35
    door_cx, door_hw, door_apex = -0.72, 0.70, 2.24
    _add_story_shell_with_recessed_front_door(bm, hx, hz, 0.00, plinth_h, door_cx, door_hw, door_apex, mats["plinth"], recess_d=0.38, vcol_rgb=(0.94, 0.92, 0.89))
    _add_story_shell_with_recessed_front_door(bm, hx - 0.04, hz - 0.04, plinth_h, wall_top, door_cx, door_hw, door_apex, mats["plaster"], recess_d=0.38, vcol_rgb=(0.98, 0.96, 0.93))
    _box_g(bm, -hx - 0.03, door_cx - door_hw, plinth_h - 0.05, plinth_h + 0.05, hz - 0.06, hz + 0.03, bevel=0.010, mat_idx=mats["ashlar"])
    _box_g(bm, door_cx + door_hw, hx + 0.03, plinth_h - 0.05, plinth_h + 0.05, hz - 0.06, hz + 0.03, bevel=0.010, mat_idx=mats["ashlar"])
    _box_g(bm, -hx - 0.03, hx + 0.03, plinth_h - 0.05, plinth_h + 0.05, -hz - 0.03, hz - 0.42, bevel=0.010, mat_idx=mats["ashlar"])
    for cx in (-hx + 0.03, hx - 0.03):
        for cz in (-hz + 0.03, hz - 0.03):
            _box_g(bm, cx - 0.09, cx + 0.09, plinth_h, wall_top, cz - 0.09, cz + 0.09, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -hx - 0.03, hx + 0.03, wall_top - 0.14, wall_top, -hz - 0.03, hz + 0.03, bevel=0.010, mat_idx=mats["oak"])
    _add_side_wall_half_timbering(bm, -hx + 0.04, plinth_h, wall_top, hz - 0.10, -1.0, mats)
    _add_side_wall_half_timbering(bm, hx - 0.04, plinth_h, wall_top, hz - 0.10, 1.0, mats)

    _add_recessed_arched_door(bm, door_cx, hz - 0.04, mats, door_hw=door_hw, recess_d=0.38)
    _add_window_assembly(bm, Vector((1.05, 0.0, hz - 0.04)), 0.92, 1.05, 2.38, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((-hx + 0.04, 0.0, 0.0)), 0.98, 1.05, 2.38, Vector((-1, 0, 0)), mats, True, True)
    _add_window_assembly(bm, Vector((hx - 0.04, 0.0, 0.0)), 0.98, 1.05, 2.38, Vector((1, 0, 0)), mats, True, True)

    _build_pitched_roof_along_z(bm, hx, hz, wall_top + 0.04, 6.38, overhang_x=0.36, overhang_z=0.32, mats=mats)
    _add_chimney_with_pot(bm, -1.55, -0.45, 3.80, 6.42, mats)
    # Brass gable finials + carved oak timber window hood w/ warm brass hanging lantern & stone doorstep!
    for fz in (-hz - 0.24, hz + 0.24):
        kit.add_bm_lathe(bm, [(0.09, 6.38), (0.045, 6.72), (0.015, 7.04)], segments=8, center_b=kit.g2b(0.0, 0.0, fz), mat_idx=mats["brass"])
    _box_g(bm, 0.34, 1.76, 2.52, 2.66, hz - 0.04, hz + 0.34, bevel=0.012, mat_idx=mats["oak"], rot_euler_b=(math.radians(22.0), 0.0, 0.0))
    for bx_s in (0.46, 1.64):
        _beam_g(bm, Vector((bx_s, 2.18, hz - 0.02)), Vector((bx_s, 2.54, hz + 0.28)), 0.036, mats["oak"])
    # Hanging wrought-iron bracket & warm glowing brass storefront sconce beside front doorway
    _box_g(bm, 0.02, 0.10, 2.48, 2.54, hz - 0.02, hz + 0.32, bevel=0.004, mat_idx=mats["iron"])
    kit.add_bm_lathe(bm, [(0.08, 2.18), (0.11, 2.30), (0.09, 2.42)], segments=6, center_b=kit.g2b(0.06, 0.0, hz + 0.28), mat_idx=mats["glow"])
    kit.add_bm_lathe(bm, [(0.13, 2.42), (0.06, 2.49), (0.02, 2.52)], segments=6, center_b=kit.g2b(0.06, 0.0, hz + 0.28), mat_idx=mats["brass"])

    _finalize_townhouse(bm, mat_names, mats, "Townhouse1FA", "maro_townhouse_1f_a.glb", [(3.00, 3.35, 0.66, "down")])


def build_townhouse_1f_b() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = ["mat_plaster", "mat_stone_plinth", "mat_ashlar", "mat_oak_timber", "mat_roof_terracotta", "mat_roof_trim", "mat_window_glow", "mat_wrought_iron", "mat_brass", "mat_ivy", "mat_foliage_blossom"]
    mats = {"plaster": 0, "plinth": 1, "ashlar": 2, "oak": 3, "roof": 4, "trim": 5, "glow": 6, "iron": 7, "brass": 8, "ivy": 9, "blossom": 10}

    hx, hz = 2.80, 2.30
    plinth_h, wall_top = 0.92, 3.28
    door_cx, door_hw, door_apex = 0.62, 0.70, 2.24
    _add_story_shell_with_recessed_front_door(bm, hx, hz, 0.00, plinth_h, door_cx, door_hw, door_apex, mats["plinth"], recess_d=0.38, vcol_rgb=(0.94, 0.92, 0.89))
    _add_story_shell_with_recessed_front_door(bm, hx - 0.04, hz - 0.04, plinth_h, wall_top, door_cx, door_hw, door_apex, mats["plaster"], recess_d=0.38, vcol_rgb=(0.98, 0.96, 0.93))
    _box_g(bm, -hx - 0.03, door_cx - door_hw, plinth_h - 0.05, plinth_h + 0.05, hz - 0.06, hz + 0.03, bevel=0.010, mat_idx=mats["ashlar"])
    _box_g(bm, door_cx + door_hw, hx + 0.03, plinth_h - 0.05, plinth_h + 0.05, hz - 0.06, hz + 0.03, bevel=0.010, mat_idx=mats["ashlar"])
    _box_g(bm, -hx - 0.03, hx + 0.03, plinth_h - 0.05, plinth_h + 0.05, -hz - 0.03, hz - 0.42, bevel=0.010, mat_idx=mats["ashlar"])
    for cx in (-hx + 0.03, hx - 0.03):
        for cz in (-hz + 0.03, hz - 0.03):
            _box_g(bm, cx - 0.09, cx + 0.09, plinth_h, wall_top, cz - 0.09, cz + 0.09, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -hx - 0.03, hx + 0.03, wall_top - 0.14, wall_top, -hz - 0.03, hz + 0.03, bevel=0.010, mat_idx=mats["oak"])
    _add_side_wall_half_timbering(bm, -hx + 0.04, plinth_h, wall_top, hz - 0.10, -1.0, mats)
    _add_side_wall_half_timbering(bm, hx - 0.04, plinth_h, wall_top, hz - 0.10, 1.0, mats)

    _add_recessed_arched_door(bm, door_cx, hz - 0.04, mats, door_hw=door_hw, recess_d=0.38)
    _add_window_assembly(bm, Vector((-1.15, 0.0, hz - 0.04)), 0.96, 1.02, 2.34, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((-hx + 0.04, 0.0, 0.0)), 0.96, 1.02, 2.34, Vector((-1, 0, 0)), mats, True, True)
    _add_window_assembly(bm, Vector((hx - 0.04, 0.0, 0.0)), 0.96, 1.02, 2.34, Vector((1, 0, 0)), mats, True, True)

    _build_pitched_roof_along_x(bm, hx, hz, wall_top + 0.04, 6.26, overhang_x=0.36, overhang_z=0.32, mats=mats)
    _add_front_dormer(bm, -1.15, 3.82, hz - 0.10, mats)
    _add_chimney_with_pot(bm, 1.55, -1.25, 3.60, 6.32, mats)
    for fx in (-hx - 0.24, hx + 0.24):
        kit.add_bm_lathe(bm, [(0.09, 6.26), (0.045, 6.60), (0.015, 6.92)], segments=8, center_b=kit.g2b(fx, 0.0, 0.0), mat_idx=mats["brass"])
    _box_g(bm, -1.88, -0.42, 2.48, 2.62, hz - 0.04, hz + 0.34, bevel=0.012, mat_idx=mats["oak"], rot_euler_b=(math.radians(22.0), 0.0, 0.0))
    for bx_s in (-1.74, -0.56):
        _beam_g(bm, Vector((bx_s, 2.14, hz - 0.02)), Vector((bx_s, 2.50, hz + 0.28)), 0.036, mats["oak"])
    _box_g(bm, -0.18, -0.10, 2.46, 2.52, hz - 0.02, hz + 0.32, bevel=0.004, mat_idx=mats["iron"])
    kit.add_bm_lathe(bm, [(0.08, 2.16), (0.11, 2.28), (0.09, 2.40)], segments=6, center_b=kit.g2b(-0.14, 0.0, hz + 0.28), mat_idx=mats["glow"])
    kit.add_bm_lathe(bm, [(0.13, 2.40), (0.06, 2.47), (0.02, 2.50)], segments=6, center_b=kit.g2b(-0.14, 0.0, hz + 0.28), mat_idx=mats["brass"])

    _finalize_townhouse(bm, mat_names, mats, "Townhouse1FB", "maro_townhouse_1f_b.glb", [(2.95, 3.28, 0.66, "down")])


def build_townhouse_2f_a() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = ["mat_plaster", "mat_stone_plinth", "mat_ashlar", "mat_oak_timber", "mat_roof_terracotta", "mat_roof_trim", "mat_window_glow", "mat_wrought_iron", "mat_brass", "mat_ivy", "mat_foliage_blossom"]
    mats = {"plaster": 0, "plinth": 1, "ashlar": 2, "oak": 3, "roof": 4, "trim": 5, "glow": 6, "iron": 7, "brass": 8, "ivy": 9, "blossom": 10}

    hx1, hz1 = 2.60, 2.16
    hx2, hz2 = 2.76, 2.32
    y_1f, y_2f = 3.25, 6.35
    door_cx, door_hw, door_apex = -0.72, 0.70, 2.24

    _add_story_shell_with_recessed_front_door(bm, hx1, hz1, 0.00, y_1f, door_cx, door_hw, door_apex, mats["plinth"], recess_d=0.38, vcol_rgb=(0.94, 0.92, 0.89))
    _box_g(bm, -hx1 - 0.04, door_cx - door_hw, 0.95, 1.05, hz1 - 0.06, hz1 + 0.04, bevel=0.010, mat_idx=mats["ashlar"])
    _box_g(bm, door_cx + door_hw, hx1 + 0.04, 0.95, 1.05, hz1 - 0.06, hz1 + 0.04, bevel=0.010, mat_idx=mats["ashlar"])
    _box_g(bm, -hx1 - 0.04, hx1 + 0.04, 0.95, 1.05, -hz1 - 0.04, hz1 - 0.42, bevel=0.010, mat_idx=mats["ashlar"])
    # Strict >=0.34m recess even to proudest oak door stile (Challenger L1 fixed!)
    _add_recessed_arched_door(bm, door_cx, hz1, mats, door_hw=door_hw, recess_d=0.38)
    _add_window_assembly(bm, Vector((1.05, 0.0, hz1)), 0.92, 1.12, 2.38, Vector((0, 0, 1)), mats, True, True)

    _box_g(bm, -hx2, hx2, y_1f, y_1f + 0.22, -hz2, hz2, bevel=0.012, mat_idx=mats["oak"])
    for jx in (-1.9, -0.65, 0.65, 1.9):
        _box_g(bm, jx - 0.07, jx + 0.07, y_1f - 0.24, y_1f + 0.04, hz1 - 0.04, hz2 - 0.02, bevel=0.008, mat_idx=mats["oak"])
    _box_g(bm, -hx2 + 0.04, hx2 - 0.04, y_1f + 0.22, y_2f, -hz2 + 0.04, hz2 - 0.04, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))
    for cx in (-hx2 + 0.03, hx2 - 0.03):
        for cz in (-hz2 + 0.03, hz2 - 0.03):
            _box_g(bm, cx - 0.09, cx + 0.09, y_1f, y_2f, cz - 0.09, cz + 0.09, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -hx2 - 0.03, hx2 + 0.03, y_2f - 0.14, y_2f, -hz2 - 0.03, hz2 + 0.03, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -0.055, 0.055, y_1f + 0.22, y_2f - 0.14, hz2 - 0.03, hz2 + 0.04, bevel=0.006, mat_idx=mats["oak"])
    _add_side_wall_half_timbering(bm, -hx2 + 0.04, y_1f + 0.22, y_2f - 0.14, hz2 - 0.10, -1.0, mats)
    _add_side_wall_half_timbering(bm, hx2 - 0.04, y_1f + 0.22, y_2f - 0.14, hz2 - 0.10, 1.0, mats)

    _add_window_assembly(bm, Vector((-1.08, 0.0, hz2 - 0.04)), 0.90, y_1f + 0.85, y_1f + 2.20, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((1.08, 0.0, hz2 - 0.04)), 0.90, y_1f + 0.85, y_1f + 2.20, Vector((0, 0, 1)), mats, True, True)
    # Sculpted cantilevered 2F carved-oak balcony + curved brackets & flowerbox on 2F_A facade (breaks flat-box monotony!)
    b_z0, b_z1 = hz2 - 0.04, hz2 + 0.42
    _box_g(bm, -1.65, 1.65, y_1f + 0.06, y_1f + 0.18, b_z0, b_z1, bevel=0.012, mat_idx=mats["oak"])
    _box_g(bm, -1.68, 1.68, y_1f + 0.84, y_1f + 0.94, b_z1 - 0.08, b_z1 + 0.02, bevel=0.010, mat_idx=mats["oak"])
    for bx_p in (-1.60, -0.80, 0.0, 0.80, 1.60):
        _box_g(bm, bx_p - 0.045, bx_p + 0.045, y_1f + 0.16, y_1f + 0.88, b_z1 - 0.07, b_z1 + 0.01, bevel=0.006, mat_idx=mats["oak"])
        _beam_g(bm, Vector((bx_p, y_1f - 0.34, hz1)), Vector((bx_p, y_1f + 0.10, b_z1 - 0.06)), 0.036, mats["oak"])
    for sx_b in (-1.60, 1.60):
        _box_g(bm, sx_b - 0.045, sx_b + 0.045, y_1f + 0.84, y_1f + 0.94, b_z0, b_z1, bevel=0.008, mat_idx=mats["oak"])
    # Decorative timber gable finial at front ridge apex
    kit.add_bm_lathe(bm, [(0.11, 10.75), (0.06, 11.15), (0.02, 11.55)], segments=8, center_b=kit.g2b(0.0, 0.0, hz2 + 0.24), mat_idx=mats["brass"])
    _add_window_assembly(bm, Vector((-hx2 + 0.04, 0.0, 0.0)), 0.94, y_1f + 0.85, y_1f + 2.20, Vector((-1, 0, 0)), mats, False, True)
    _add_window_assembly(bm, Vector((hx2 - 0.04, 0.0, 0.0)), 0.94, y_1f + 0.85, y_1f + 2.20, Vector((1, 0, 0)), mats, False, True)

    _build_pitched_roof_along_z(bm, hx2, hz2, y_2f + 0.04, 10.75, overhang_x=0.40, overhang_z=0.34, mats=mats)
    _add_chimney_with_pot(bm, -1.60, -0.35, 6.40, 11.18, mats)

    _finalize_townhouse(bm, mat_names, mats, "Townhouse2FA", "maro_townhouse_2f_a.glb", [(6.00, 6.35, 0.66, "down"), (2.95, 3.25, 0.72, "down")])


def build_townhouse_2f_b() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = ["mat_plaster", "mat_stone_plinth", "mat_ashlar", "mat_oak_timber", "mat_roof_terracotta", "mat_roof_trim", "mat_window_glow", "mat_wrought_iron", "mat_brass", "mat_ivy", "mat_foliage_blossom"]
    mats = {"plaster": 0, "plinth": 1, "ashlar": 2, "oak": 3, "roof": 4, "trim": 5, "glow": 6, "iron": 7, "brass": 8, "ivy": 9, "blossom": 10}

    hx, hz = 2.85, 2.38
    y_1f, y_2f = 3.25, 6.45
    door_cx, door_hw, door_apex = 0.78, 0.70, 2.24

    _add_story_shell_with_recessed_front_door(bm, hx, hz, 0.00, y_1f, door_cx, door_hw, door_apex, mats["plinth"], recess_d=0.38, vcol_rgb=(0.94, 0.92, 0.89))
    _box_g(bm, -hx + 0.04, hx - 0.04, y_1f, y_2f, -hz + 0.04, hz - 0.04, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
    _box_g(bm, -hx - 0.03, hx + 0.03, y_1f - 0.10, y_1f + 0.10, -hz - 0.03, hz + 0.03, bevel=0.010, mat_idx=mats["oak"])
    for cx in (-hx + 0.03, hx - 0.03):
        for cz in (-hz + 0.03, hz - 0.03):
            _box_g(bm, cx - 0.09, cx + 0.09, y_1f, y_2f, cz - 0.09, cz + 0.09, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -hx - 0.03, hx + 0.03, y_2f - 0.14, y_2f, -hz - 0.03, hz + 0.03, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -0.055, 0.055, y_1f + 0.10, y_2f - 0.14, hz - 0.03, hz + 0.04, bevel=0.006, mat_idx=mats["oak"])
    _add_side_wall_half_timbering(bm, -hx + 0.04, y_1f + 0.10, y_2f - 0.14, hz - 0.10, -1.0, mats)
    _add_side_wall_half_timbering(bm, hx - 0.04, y_1f + 0.10, y_2f - 0.14, hz - 0.10, 1.0, mats)

    _add_recessed_arched_door(bm, door_cx, hz - 0.04, mats, door_hw=door_hw, recess_d=0.38)
    _add_window_assembly(bm, Vector((-1.15, 0.0, hz - 0.04)), 0.96, 1.05, 2.38, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((-1.15, 0.0, hz - 0.04)), 0.96, y_1f + 0.85, y_1f + 2.25, Vector((0, 0, 1)), mats, False, True)
    _add_window_assembly(bm, Vector((1.05, 0.0, hz - 0.04)), 0.96, y_1f + 0.85, y_1f + 2.25, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((-hx + 0.04, 0.0, 0.0)), 0.94, y_1f + 0.85, y_1f + 2.25, Vector((-1, 0, 0)), mats, False, True)
    _add_window_assembly(bm, Vector((hx - 0.04, 0.0, 0.0)), 0.94, y_1f + 0.85, y_1f + 2.25, Vector((1, 0, 0)), mats, False, True)

    _box_g(bm, -0.74, 0.74, y_1f + 0.25, y_1f + 0.36, hz - 0.04, hz + 0.38, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -0.72, 0.72, y_1f + 0.95, y_1f + 1.02, hz + 0.30, hz + 0.38, bevel=0.008, mat_idx=mats["oak"])
    for px in (-0.64, -0.32, 0.0, 0.32, 0.64):
        _box_g(bm, px - 0.03, px + 0.03, y_1f + 0.36, y_1f + 0.96, hz + 0.31, hz + 0.37, bevel=0.0, mat_idx=mats["oak"])

    _build_pitched_roof_along_x(bm, hx, hz, y_2f + 0.04, 10.85, overhang_x=0.36, overhang_z=0.32, mats=mats, trim_mat_key="trim", roof_vcol=(0.86, 0.77, 0.73))
    _add_front_dormer(bm, -1.12, 7.10, hz - 0.08, mats, roof_vcol=(0.86, 0.77, 0.73))
    _add_chimney_with_pot(bm, 1.45, -1.25, 6.50, 11.25, mats, cap_key="ashlar")
    for fx in (-hx - 0.22, hx + 0.22):
        kit.add_bm_lathe(bm, [(0.09, 10.95), (0.04, 11.18), (0.015, 11.45)], segments=8, center_b=kit.g2b(fx, 0.0, 0.0), mat_idx=mats["trim"])

    _finalize_townhouse(bm, mat_names, mats, "Townhouse2FB", "maro_townhouse_2f_b.glb", [(6.05, 6.45, 0.66, "down"), (2.95, 3.25, 0.72, "down")])


def build_townhouse_2f_c() -> None:
    """L-shaped / Cross-Gable 2F Townhouse Variant (5.50m W x 4.70m D x 11.65m H, terracotta roof)."""
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = ["mat_plaster", "mat_stone_plinth", "mat_ashlar", "mat_oak_timber", "mat_roof_terracotta", "mat_roof_trim", "mat_window_glow", "mat_wrought_iron", "mat_brass", "mat_ivy", "mat_foliage_blossom"]
    mats = {"plaster": 0, "plinth": 1, "ashlar": 2, "oak": 3, "roof": 4, "trim": 5, "glow": 6, "iron": 7, "brass": 8, "ivy": 9, "blossom": 10}

    hx, hz = 2.75, 2.35
    y_1f, y_2f = 3.20, 6.30
    door_cx, door_hw, door_apex = 0.95, 0.70, 2.24

    # Main 1F plinth + recessed right doorway + 2F plaster body
    _add_story_shell_with_recessed_front_door(bm, hx, hz, 0.00, y_1f, door_cx, door_hw, door_apex, mats["plinth"], recess_d=0.38, vcol_rgb=(0.94, 0.92, 0.89))
    _box_g(bm, -hx + 0.04, hx - 0.04, y_1f, y_2f, -hz + 0.04, hz - 0.04, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
    _box_g(bm, -hx - 0.03, hx + 0.03, y_1f - 0.10, y_1f + 0.10, -hz - 0.03, hz + 0.03, bevel=0.010, mat_idx=mats["oak"])
    for cx in (-hx + 0.03, hx - 0.03):
        for cz in (-hz + 0.03, hz - 0.03):
            _box_g(bm, cx - 0.09, cx + 0.09, y_1f, y_2f, cz - 0.09, cz + 0.09, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -hx - 0.03, hx + 0.03, y_2f - 0.14, y_2f, -hz - 0.03, hz + 0.03, bevel=0.010, mat_idx=mats["oak"])
    _add_side_wall_half_timbering(bm, -hx + 0.04, y_1f + 0.10, y_2f - 0.14, hz - 0.10, -1.0, mats)
    _add_side_wall_half_timbering(bm, hx - 0.04, y_1f + 0.10, y_2f - 0.14, hz - 0.10, 1.0, mats)

    _add_recessed_arched_door(bm, door_cx, hz - 0.04, mats, door_hw=door_hw, recess_d=0.38)
    _add_window_assembly(bm, Vector((-1.25, 0.0, hz - 0.04)), 0.96, 1.05, 2.38, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((-1.25, 0.0, hz - 0.04)), 0.96, y_1f + 0.85, y_1f + 2.22, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((1.05, 0.0, hz - 0.04)), 0.92, y_1f + 0.85, y_1f + 2.22, Vector((0, 0, 1)), mats, True, True)
    _add_window_assembly(bm, Vector((-hx + 0.04, 0.0, 0.0)), 0.94, y_1f + 0.85, y_1f + 2.22, Vector((-1, 0, 0)), mats, False, True)
    _add_window_assembly(bm, Vector((hx - 0.04, 0.0, 0.0)), 0.94, y_1f + 0.85, y_1f + 2.22, Vector((1, 0, 0)), mats, False, True)

    # Main Side-Gable Roof (along X)
    _build_pitched_roof_along_x(bm, hx, hz, y_2f + 0.04, 10.65, overhang_x=0.34, overhang_z=0.30, mats=mats)

    # Prominent Left Front Cross-Gable Wing (x in [-2.65, -0.05], z in [-0.20, +2.65], peak y=10.40m) -> crisp L-silhouette!
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    cg_x0, cg_x1 = -2.62, -0.08
    cg_cx = 0.5 * (cg_x0 + cg_x1)
    cg_hw = 0.5 * (cg_x1 - cg_x0)
    cg_z0, cg_z1 = -0.20, hz + 0.24
    cg_eave_y, cg_peak_y = 6.32, 10.35
    _box_g(bm, cg_x0, cg_x1, y_1f + 0.10, cg_eave_y, hz - 0.15, cg_z1, bevel=0.010, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))
    _box_g(bm, cg_x0 - 0.03, cg_x1 + 0.03, cg_eave_y - 0.12, cg_eave_y, cg_z0, cg_z1 + 0.03, bevel=0.008, mat_idx=mats["oak"])
    kit.add_bm_prism_extrude(bm, [(cg_x0, cg_eave_y), (cg_x1, cg_eave_y), (cg_cx, cg_peak_y - 0.08)], cg_z0, cg_z1, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz)
    _box_g(bm, cg_cx - 0.045, cg_cx + 0.045, cg_eave_y, cg_peak_y - 0.15, cg_z1 - 0.02, cg_z1 + 0.04, bevel=0.006, mat_idx=mats["oak"])
    _box_g(bm, cg_x0 + 0.25, cg_x1 - 0.25, cg_eave_y + 1.45, cg_eave_y + 1.56, cg_z1 - 0.02, cg_z1 + 0.04, bevel=0.006, mat_idx=mats["oak"])
    _add_window_assembly(bm, Vector((cg_cx, 0.0, cg_z1)), 0.72, cg_eave_y + 0.28, cg_eave_y + 1.28, Vector((0, 0, 1)), mats, False, True, shutter_w=0.20)

    cg_run = cg_hw + 0.26
    cg_rise = cg_peak_y - cg_eave_y
    cg_ang = math.atan2(cg_rise, cg_run)
    cg_slen = math.hypot(cg_run, cg_rise)
    cg_orig = kit.g2b(cg_cx, cg_peak_y, cg_z1 + 0.18)
    u_ax = kit.g2b(0.0, 0.0, 1.0)
    for sx in (-1.0, 1.0):
        v_ax = kit.g2b(-sx * math.cos(cg_ang), math.sin(cg_ang), 0.0)
        _add_slope_panel_with_uv(bm, Vector((cg_cx + sx * 0.5 * cg_run, 0.5 * (cg_peak_y + cg_eave_y), 0.5 * (cg_z0 + cg_z1 + 0.20))), (cg_slen + 0.06, (cg_z1 + 0.20) - cg_z0, 0.12), (0.0, sx * cg_ang, 0.0), cg_orig, u_ax, v_ax, mats["roof"])
        kit.add_bm_box_beveled(bm, kit.g2b(cg_cx + sx * 0.5 * cg_run, 0.5 * (cg_peak_y + cg_eave_y) - 0.03, cg_z1 + 0.16), (cg_slen + 0.04, 0.11, 0.18), bevel=0.008, mat_idx=mats["oak"], rot_euler_b=(0.0, sx * cg_ang, 0.0))
    _add_half_barrel_tile(bm, kit.g2b(cg_cx, cg_peak_y + 0.01, 0.5 * (cg_z0 + cg_z1 + 0.22)), (0.0, 0.0, 0.0), radius=0.135, height=0.155, length=(cg_z1 + 0.22) - cg_z0, origin_b=cg_orig, u_axis_b=u_ax, v_axis_b=kit.g2b(1.0, 0.0, 0.0), mat_idx=mats["trim"], extrude_along_y=True)

    _add_chimney_with_pot(bm, 1.45, -1.10, 6.40, 11.20, mats)
    # Sculpted brass ridge finials + cantilevered oak balcony under right 2F window
    kit.add_bm_lathe(bm, [(0.10, 10.35), (0.05, 10.75), (0.018, 11.15)], segments=8, center_b=kit.g2b(cg_cx, 0.0, cg_z1 + 0.16), mat_idx=mats["brass"])
    _box_g(bm, 0.28, 1.82, y_1f + 0.18, y_1f + 0.28, hz - 0.04, hz + 0.38, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, 0.26, 1.84, y_1f + 0.88, y_1f + 0.96, hz + 0.30, hz + 0.38, bevel=0.008, mat_idx=mats["oak"])
    for px_c in (0.34, 0.72, 1.08, 1.44, 1.76):
        _box_g(bm, px_c - 0.03, px_c + 0.03, y_1f + 0.28, y_1f + 0.90, hz + 0.31, hz + 0.37, bevel=0.0, mat_idx=mats["oak"])

    _finalize_townhouse(bm, mat_names, mats, "Townhouse2FC", "maro_townhouse_2f_c.glb", [(5.95, 6.30, 0.66, "down"), (2.90, 3.20, 0.72, "down")])


def main() -> None:
    build_townhouse_1f_a()
    build_townhouse_1f_b()
    build_townhouse_2f_a()
    build_townhouse_2f_b()
    build_townhouse_2f_c()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
