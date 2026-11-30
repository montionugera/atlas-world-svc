"""Neon Lookdev World-Scale Upgrade: Build Maro Bell Outer Terraced Districts,
Domed Civic Pavilions, Perimeter Walls/Watchtowers, Hillside Villages, Dense
Woodland Masses, Cascading Wall Ivy & Overhanging T01 Framing Oak (Blender 4.5.11 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - maro_outer_districts.glb (<= 2.40 MiB, plain glTF 2.0, min_y >= 0.000m)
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


def _merge_multi_mat_bm(dst: bmesh.types.BMesh, src: bmesh.types.BMesh, preserve_uv: bool = False) -> None:
    bmesh.ops.recalc_face_normals(src, faces=src.faces)
    src_uv0 = (src.loops.layers.uv.get("UVMap") or src.loops.layers.uv.active) if preserve_uv else None
    dst_uv0 = (dst.loops.layers.uv.get("UVMap") or dst.loops.layers.uv.new("UVMap")) if src_uv0 is not None else None
    src_uv2 = src.loops.layers.uv.get("UV2") if preserve_uv else None
    dst_uv2 = (dst.loops.layers.uv.get("UV2") or dst.loops.layers.uv.new("UV2")) if src_uv2 is not None else None
    src_col = src.loops.layers.color.get("Col") or src.loops.layers.color.active
    dst_col = dst.loops.layers.color.get("Col") or kit.ensure_vcol_layer(dst, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    vert_map = {v: dst.verts.new(v.co) for v in src.verts}
    for f in src.faces:
        try:
            nf = dst.faces.new([vert_map[v] for v in f.verts])
            nf.material_index = f.material_index
            nf.smooth = f.smooth
            if src_uv0 is not None and dst_uv0 is not None:
                for sl, dl in zip(f.loops, nf.loops):
                    dl[dst_uv0].uv = sl[src_uv0].uv
            if src_uv2 is not None and dst_uv2 is not None:
                for sl, dl in zip(f.loops, nf.loops):
                    dl[dst_uv2].uv = sl[src_uv2].uv
            if src_col is not None:
                for sl, dl in zip(f.loops, nf.loops):
                    dl[dst_col] = sl[src_col]
        except ValueError:
            pass
    src.free()


def _box_local(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat_idx: int,
    vcol: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> None:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    size_b = (abs(x1 - x0), abs(z1 - z0), abs(y1 - y0))
    kit.add_bm_box_beveled(
        bm,
        kit.g2b(cx, cy, cz),
        size_b,
        bevel=0.0,
        mat_idx=mat_idx,
        vcol_rgb=vcol,
    )


def _add_stylized_house(
    bm: bmesh.types.BMesh,
    wx: float,
    wy: float,
    wz: float,
    yaw_deg: float,
    width: float,
    depth: float,
    wall_h: float,
    roof_h: float,
    roof_mat: int,
    mats: dict[str, int],
    seed: int,
    has_dormer: bool = False,
    has_chimney: bool = True,
    skirt_depth: float = 4.2,
) -> None:
    """Clean stylized half-timbered hillside house with deep foundation skirt, overhanging gabled roof,
    timber beams, eaves trim, recessed glowing windows, and optional dormer/chimney."""
    tmp = bmesh.new()
    kit.ensure_vcol_layer(tmp, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    hw = width * 0.5
    hd = depth * 0.5
    plinth_h = 1.15
    tint_v = 0.90 + 0.14 * _hash01(seed, 11)
    plaster_c = (min(1.0, tint_v * 1.02), min(1.0, tint_v * 0.99), min(1.0, tint_v * 0.94))
    roof_v = 0.88 + 0.18 * _hash01(seed, 23)
    roof_c = (min(1.0, roof_v * 1.02), min(1.0, roof_v), min(1.0, roof_v * 0.98))

    # Deep stone plinth skirt sinking cleanly into steep hillsides (zero floating corners!)
    _box_local(tmp, -hw - 0.10, hw + 0.10, -skirt_depth, plinth_h, -hd - 0.10, hd + 0.10, mats["plinth"], (0.84, 0.82, 0.78))
    _box_local(tmp, -hw - 0.16, hw + 0.16, plinth_h - 0.10, plinth_h + 0.08, -hd - 0.16, hd + 0.16, mats["coping"], (0.94, 0.92, 0.88))

    # Upper plaster body (slight medieval jetty overhang on 2F houses)
    jetty = 0.14 if wall_h >= 5.2 else 0.0
    _box_local(tmp, -hw - jetty, hw + jetty, plinth_h, wall_h, -hd - jetty, hd + jetty, mats["plaster"], plaster_c)

    # Corner oak posts + horizontal belly & eaves timber beams
    tw = 0.22
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            px = sx * (hw + jetty - 0.04)
            pz = sz * (hd + jetty - 0.04)
            _box_local(tmp, px - tw * 0.5, px + tw * 0.5, plinth_h, wall_h + 0.04, pz - tw * 0.5, pz + tw * 0.5, mats["oak"], (0.92, 0.88, 0.82))
    mid_y = plinth_h + (wall_h - plinth_h) * 0.50
    for by in (mid_y, wall_h - 0.12):
        _box_local(tmp, -hw - jetty - 0.06, hw + jetty + 0.06, by - 0.11, by + 0.11, -hd - jetty - 0.06, hd + jetty + 0.06, mats["oak"], (0.90, 0.86, 0.80))

    # Glowing warm arched/framed windows on front (+Z) & back (-Z) facades
    is_distant = math.hypot(wx, wz) > 64.0
    n_win = 1 if is_distant else (2 if width >= 5.2 else 1)
    win_ys = [plinth_h + 1.15] + ([mid_y + 1.10] if (wall_h >= 5.2 and not is_distant) else [])
    for wy_l in win_ys:
        for wi in range(n_win):
            wx_l = 0.0 if n_win == 1 else (-hw * 0.44 + wi * (hw * 0.88))
            for sz in (-1.0, 1.0):
                fz = sz * (hd + jetty + 0.03)
                _box_local(tmp, wx_l - 0.42, wx_l + 0.42, wy_l - 0.52, wy_l + 0.52, fz - 0.04, fz + 0.04, mats["glow"], (1.0, 0.95, 0.82))
                if not is_distant:
                    _box_local(tmp, wx_l - 0.54, wx_l + 0.54, wy_l - 0.62, wy_l - 0.48, fz - 0.08, fz + 0.08, mats["oak"], (0.88, 0.84, 0.78))
                    _box_local(tmp, wx_l - 0.54, wx_l + 0.54, wy_l + 0.48, wy_l + 0.60, fz - 0.08, fz + 0.08, mats["oak"], (0.88, 0.84, 0.78))

    # Gable triangles (front +Z and back -Z)
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    gable_pts = [(-hw - jetty, wall_h), (hw + jetty, wall_h), (0.0, wall_h + roof_h)]
    kit.add_bm_prism_extrude(tmp, gable_pts, -hd - jetty, hd + jetty, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=plaster_c)

    # Pitched overhanging roof slopes + timber ridge cap & fascia bargeboards
    eave_x = hw + jetty + 0.58
    eave_z = hd + jetty + 0.54
    eave_drop = 0.36
    ridge_y = wall_h + roof_h + 0.16
    slope_dx = eave_x
    slope_dy = ridge_y - (wall_h - eave_drop)
    slope_len = math.hypot(slope_dx, slope_dy)
    slope_ang = math.atan2(slope_dy, slope_dx)
    for sx in (-1.0, 1.0):
        cx_s = sx * (0.5 * eave_x)
        cy_s = 0.5 * (ridge_y + (wall_h - eave_drop)) + 0.08
        kit.add_bm_box_beveled(
            tmp,
            kit.g2b(cx_s, cy_s, 0.0),
            (slope_len + 0.12, eave_z * 2.0, 0.24),
            bevel=0.0,
            mat_idx=roof_mat,
            rot_euler_b=(0.0, sx * slope_ang, 0.0),
            vcol_rgb=roof_c,
        )
        if not is_distant:
            for sz in (-1.0, 1.0):
                kit.add_bm_box_beveled(
                    tmp,
                    kit.g2b(cx_s, cy_s - 0.04, sz * (eave_z - 0.06)),
                    (slope_len + 0.16, 0.16, 0.28),
                    bevel=0.0,
                    mat_idx=mats["oak"],
                    rot_euler_b=(0.0, sx * slope_ang, 0.0),
                    vcol_rgb=(0.90, 0.85, 0.78),
                )
    # Crest ridge beam
    _box_local(tmp, -0.18, 0.18, ridge_y - 0.04, ridge_y + 0.24, -eave_z - 0.06, eave_z + 0.06, mats["trim"], (0.96, 0.92, 0.84))

    if has_dormer:
        d_y0 = wall_h + roof_h * 0.22
        d_x = hw * 0.45
        _box_local(tmp, d_x - 0.72, d_x + 0.90, d_y0, d_y0 + 1.35, -0.75, 0.75, mats["plaster"], plaster_c)
        _box_local(tmp, d_x + 0.86, d_x + 0.96, d_y0 + 0.25, d_y0 + 1.05, -0.34, 0.34, mats["glow"], (1.0, 0.94, 0.80))
        _box_local(tmp, d_x - 0.88, d_x + 1.15, d_y0 + 1.30, d_y0 + 1.62, -0.96, 0.96, roof_mat, roof_c)

    if has_chimney:
        ch_x = -hw * 0.52 if (seed % 2 == 0) else hw * 0.48
        ch_z = -hd * 0.28
        _box_local(tmp, ch_x - 0.42, ch_x + 0.42, wall_h + 0.2, ridge_y + 1.05, ch_z - 0.42, ch_z + 0.42, mats["ashlar"], (0.92, 0.89, 0.84))
        _box_local(tmp, ch_x - 0.50, ch_x + 0.50, ridge_y + 1.02, ridge_y + 1.20, ch_z - 0.50, ch_z + 0.50, mats["coping"], (0.98, 0.96, 0.92))

    # Transform to world coordinates
    rot_m = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    bmesh.ops.transform(tmp, matrix=rot_m, verts=tmp.verts)
    bmesh.ops.translate(tmp, vec=kit.g2b(wx, wy, wz), verts=tmp.verts)
    for f in tmp.faces:
        f.smooth = False
    _merge_multi_mat_bm(bm, tmp)


def _add_domed_civic_pavilion(
    bm: bmesh.types.BMesh,
    wx: float,
    wy: float,
    wz: float,
    radius: float,
    mats: dict[str, int],
) -> None:
    """Hero royal-blue domed civic rotunda with gold dome ribs, stone drum colonnade & lantern spire (ref_05/ref_10!)."""
    tmp = bmesh.new()
    kit.ensure_vcol_layer(tmp, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    # Deep terraced stone pedestal skirt (-4.5m -> +1.8m)
    kit.add_bm_lathe(
        tmp,
        [(radius * 1.16, -4.5), (radius * 1.14, 1.4), (radius * 1.08, 1.85)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["plinth"], smooth=False, vcol_rgb=(0.86, 0.84, 0.80),
    )
    kit.add_bm_lathe(
        tmp,
        [(radius * 1.12, 1.82), (radius * 1.12, 2.04), (radius * 1.02, 2.08)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["coping"], smooth=False, vcol_rgb=(0.98, 0.96, 0.92),
    )
    # Recessed inner cream drum + glowing tall arched windows
    kit.add_bm_lathe(
        tmp,
        [(radius * 0.86, 2.04), (radius * 0.86, 5.45)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["plaster"], smooth=False, vcol_rgb=(0.98, 0.95, 0.88),
    )
    # 8 perimeter ashlar columns + glowing windows between
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        px = radius * 0.98 * math.cos(ang)
        pz = radius * 0.98 * math.sin(ang)
        _box_local(tmp, px - 0.24, px + 0.24, 2.04, 5.42, pz - 0.24, pz + 0.24, mats["ashlar"], (0.96, 0.94, 0.90))
        ang_w = ang + math.pi / 8.0
        wx_p = radius * 0.88 * math.cos(ang_w)
        wz_p = radius * 0.88 * math.sin(ang_w)
        _box_local(tmp, wx_p - 0.34, wx_p + 0.34, 2.65, 4.75, wz_p - 0.34, wz_p + 0.34, mats["glow"], (1.0, 0.95, 0.82))

    # Cornice + brass entablature ring
    kit.add_bm_lathe(
        tmp,
        [(radius * 1.08, 5.40), (radius * 1.14, 5.68), (radius * 1.04, 5.85)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["coping"], smooth=False, vcol_rgb=(0.98, 0.96, 0.92),
    )
    kit.add_bm_lathe(
        tmp,
        [(radius * 1.15, 5.65), (radius * 1.15, 5.80)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["brass"], smooth=True, vcol_rgb=(1.0, 0.94, 0.78),
    )

    # Graceful scalloped royal-indigo dome (y = 5.82 -> 10.2m) + 8 gold ribs + brass cupola finial (12.6m)
    dome_prof = [
        (radius * 1.04, 5.82),
        (radius * 0.96, 6.85),
        (radius * 0.76, 8.05),
        (radius * 0.46, 9.20),
        (radius * 0.22, 9.95),
        (radius * 0.16, 10.35),
    ]
    kit.add_bm_lathe(tmp, dome_prof, segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["roof_civic"], smooth=False, vcol_rgb=(0.98, 0.98, 1.0))
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        pts_rib = [kit.g2b(r * 1.02 * math.cos(ang), y, r * 1.02 * math.sin(ang)) for r, y in dome_prof]
        kit.add_bm_tube(tmp, pts_rib, [0.06] * len(pts_rib), segments=4, mat_idx=mats["brass"], smooth=False, vcol_rgb=(1.0, 0.94, 0.76))

    # Brass celestial lantern finial
    kit.add_bm_lathe(
        tmp,
        [(0.42, 10.30), (0.36, 10.85), (0.48, 11.10), (0.18, 11.75), (0.04, 12.65)],
        segments=8, center_b=(0.0, 0.0, 0.0), mat_idx=mats["brass"], smooth=True, vcol_rgb=(1.0, 0.94, 0.76),
    )

    bmesh.ops.translate(tmp, vec=kit.g2b(wx, wy, wz), verts=tmp.verts)
    _merge_multi_mat_bm(bm, tmp)


def _add_watchtower(
    bm: bmesh.types.BMesh,
    wx: float,
    wy: float,
    wz: float,
    radius: float,
    shaft_h: float,
    roof_h: float,
    mats: dict[str, int],
) -> None:
    """Conical-blue-roofed limestone watchtower / cliffside chapel tower (ref_10!)."""
    tmp = bmesh.new()
    kit.ensure_vcol_layer(tmp, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    kit.add_bm_lathe(
        tmp,
        [(radius * 1.15, -4.5), (radius * 1.06, 1.2), (radius * 0.94, shaft_h - 0.6), (radius * 1.08, shaft_h - 0.15), (radius * 1.10, shaft_h + 0.15)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["ashlar"], smooth=False, vcol_rgb=(0.95, 0.92, 0.87),
    )
    # Conical royal-blue roof + gold finial
    kit.add_bm_lathe(
        tmp,
        [(radius * 1.28, shaft_h + 0.12), (radius * 0.84, shaft_h + roof_h * 0.42), (radius * 0.36, shaft_h + roof_h * 0.78), (0.08, shaft_h + roof_h)],
        segments=10, center_b=(0.0, 0.0, 0.0), mat_idx=mats["roof_civic"], smooth=False, vcol_rgb=(0.98, 0.98, 1.0),
    )
    kit.add_bm_lathe(
        tmp,
        [(0.18, shaft_h + roof_h - 0.05), (0.09, shaft_h + roof_h + 0.45), (0.02, shaft_h + roof_h + 1.15)],
        segments=8, center_b=(0.0, 0.0, 0.0), mat_idx=mats["brass"], smooth=True, vcol_rgb=(1.0, 0.93, 0.76),
    )
    bmesh.ops.translate(tmp, vec=kit.g2b(wx, wy, wz), verts=tmp.verts)
    _merge_multi_mat_bm(bm, tmp)


def _add_curtain_wall_segment(
    bm: bmesh.types.BMesh,
    p0_xz: tuple[float, float],
    p1_xz: tuple[float, float],
    wall_h: float,
    mats: dict[str, int],
) -> None:
    """Crenellated limestone curtain wall segment hugging terrain between p0 and p1."""
    x0, z0 = p0_xz
    x1, z1 = p1_xz
    dx, dz = x1 - x0, z1 - z0
    seg_len = math.hypot(dx, dz)
    if seg_len < 1.0:
        return
    n_sub = max(1, int(seg_len / 7.5))
    yaw = math.atan2(-dz, dx)
    for k in range(n_sub):
        t0, t1 = k / n_sub, (k + 1) / n_sub
        tm = 0.5 * (t0 + t1)
        mx, mz = x0 + dx * tm, z0 + dz * tm
        my = bcl.eval_terrain_world_y_and_splat(mx, mz)[0]
        sub_l = seg_len / n_sub + 0.35
        tmp = bmesh.new()
        kit.ensure_vcol_layer(tmp, name="Col", default=(1.0, 1.0, 1.0, 1.0))
        _box_local(tmp, -sub_l * 0.5, sub_l * 0.5, -3.5, wall_h, -0.65, 0.65, mats["ashlar"], (0.94, 0.91, 0.86))
        _box_local(tmp, -sub_l * 0.5, sub_l * 0.5, wall_h, wall_h + 0.22, -0.76, 0.76, mats["coping"], (0.98, 0.96, 0.92))
        # Merlons (battlements)
        n_m = max(2, int(sub_l / 2.1))
        for mi in range(n_m):
            mx_l = -sub_l * 0.5 + (mi + 0.5) * (sub_l / n_m)
            _box_local(tmp, mx_l - 0.36, mx_l + 0.36, wall_h + 0.20, wall_h + 0.82, -0.68, 0.68, mats["ashlar"], (0.96, 0.94, 0.89))
        bmesh.ops.transform(tmp, matrix=Matrix.Rotation(yaw, 4, "Z"), verts=tmp.verts)
        bmesh.ops.translate(tmp, vec=kit.g2b(mx, my, mz), verts=tmp.verts)
        _merge_multi_mat_bm(bm, tmp)


def _add_foliage_cluster(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    rx: float,
    ry: float,
    rz: float,
    card_mat: int,
    core_mat: int,
    seed: int,
    n_cards: int = 16,
    is_blossom: bool = False,
    with_core: bool = True,
) -> None:
    """Lush overlapping multi-card stylized canopy mass with spherical radial normals (Genshin painterly trees!)."""
    if with_core:
        # Small deeply recessed sunlit-olive interior core
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=1, radius=1.0)
        crx, cry, crz = rx * 0.34, ry * 0.32, rz * 0.34
        bmesh.ops.scale(tmp, vec=(crx, crz, cry), verts=tmp.verts)
        bmesh.ops.translate(tmp, vec=kit.g2b(center_g.x, center_g.y, center_g.z), verts=tmp.verts)
        col_t = kit.ensure_vcol_layer(tmp, name="Col", default=(0.82, 0.94, 0.72, 1.0))
        for f in tmp.faces:
            f.smooth = True
            for loop in f.loops:
                loop[col_t] = (0.94, 0.82, 0.86, 1.0) if is_blossom else (0.82, 0.95, 0.70, 1.0)
        kit.merge_tmp_bm(bm, tmp, mat_idx=core_mat)

    cbm = bmesh.new()
    uv0 = cbm.loops.layers.uv.new("UVMap")
    uv2 = cbm.loops.layers.uv.new("UV2")
    col_c = kit.ensure_vcol_layer(cbm, name="Col", default=(0.92, 0.98, 0.76, 1.0))
    c_center_b = kit.g2b(center_g.x, center_g.y, center_g.z)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for ci in range(n_cards):
        t_idx = (ci + 0.5) / float(n_cards)
        elev = -0.22 + 1.18 * t_idx + 0.14 * (_hash01(ci + seed, 23) - 0.5)
        elev = max(-0.32, min(1.38, elev))
        ang = ci * golden + 0.40 * _hash01(ci + seed, 11)
        ca, sa = math.cos(ang), math.sin(ang)
        ce, se = math.cos(elev), math.sin(elev)
        rad_jit = 0.72 + 0.28 * _hash01(ci + seed, 37)
        px = center_g.x + rx * rad_jit * ce * ca
        py = center_g.y + ry * rad_jit * se
        pz = center_g.z + rz * rad_jit * ce * sa
        card_pos_b = kit.g2b(px, py, pz)
        n_dir = (card_pos_b - c_center_b).normalized()
        up_ref = Vector((0.0, 0.0, 1.0)) if abs(n_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
        u_ax = n_dir.cross(up_ref).normalized()
        v_ax = n_dir.cross(u_ax).normalized()
        roll = 0.95 * (_hash01(ci + seed, 53) - 0.5)
        cr, sr = math.cos(roll), math.sin(roll)
        u_rot = u_ax * cr + v_ax * sr
        v_rot = -u_ax * sr + v_ax * cr
        hw = (0.50 + 0.18 * _hash01(ci + seed, 61)) * max(rx, rz)
        hh = (0.48 + 0.16 * _hash01(ci + seed, 67)) * max(ry * 1.12, rx * 0.48)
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
        up_w = max(0.0, min(1.0, 0.38 + 0.62 * se))
        hue_j = (_hash01(ci + seed, 89) - 0.5) * 0.08
        if is_blossom:
            vc = (min(1.0, 0.90 + 0.10 * up_w), min(1.0, 0.76 + 0.14 * up_w), min(1.0, 0.84 + 0.10 * up_w), 1.0)
        else:
            vc = (
                max(0.55, min(1.0, 0.74 + 0.24 * up_w + hue_j)),
                max(0.65, min(1.0, 0.86 + 0.14 * up_w)),
                max(0.45, min(0.95, 0.56 + 0.18 * up_w - hue_j)),
                1.0,
            )
        for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            loop[uv0].uv = uv
            loop[uv2].uv = (0.18, 0.35)
            loop[col_c] = vc
        f.material_index = card_mat
    _merge_multi_mat_bm(bm, cbm, preserve_uv=True)


def _add_draping_ivy_garland(
    bm: bmesh.types.BMesh,
    p0_g: Vector,
    p1_g: Vector,
    drop_h: float,
    mats: dict[str, int],
    seed: int,
    n_tufts: int = 7,
) -> None:
    """Hanging sunlit ivy vine tufts draping off retaining walls and stone curbs (ref_05/ref_10!)."""
    cbm = bmesh.new()
    uv0 = cbm.loops.layers.uv.new("UVMap")
    uv2 = cbm.loops.layers.uv.new("UV2")
    col_c = kit.ensure_vcol_layer(cbm, name="Col", default=(0.82, 0.94, 0.68, 1.0))
    span = p1_g - p0_g
    fwd = Vector((-span.z, 0.0, span.x))
    if fwd.length < 1e-4:
        fwd = Vector((0.0, 0.0, 1.0))
    else:
        fwd.normalize()
    for i in range(n_tufts):
        t = (i + 0.5) / float(n_tufts)
        base_p = p0_g.lerp(p1_g, t) + fwd * 0.24
        h_t = drop_h * (0.55 + 0.65 * _hash01(seed + i, 41))
        w_t = 0.52 + 0.28 * _hash01(seed + i, 53)
        p_b = kit.g2b(base_p.x, base_p.y - h_t * 0.45, base_p.z)
        u_v = kit.g2b(span.normalized().x, 0.0, span.normalized().z)
        v_v = Vector((0.0, 0.0, 1.0))
        out_b = kit.g2b(fwd.x, 0.0, fwd.z)
        verts = [
            cbm.verts.new(p_b - u_v * w_t - v_v * (h_t * 0.55) + out_b * 0.08),
            cbm.verts.new(p_b + u_v * w_t - v_v * (h_t * 0.55) + out_b * 0.08),
            cbm.verts.new(p_b + u_v * w_t + v_v * (h_t * 0.45) - out_b * 0.05),
            cbm.verts.new(p_b - u_v * w_t + v_v * (h_t * 0.45) - out_b * 0.05),
        ]
        f = cbm.faces.new(verts)
        f.smooth = True
        shade = 0.78 + 0.20 * _hash01(seed + i, 73)
        for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            loop[uv0].uv = uv
            loop[uv2].uv = (0.10, 0.25)
            loop[col_c] = (shade * 0.84, shade * 0.96, shade * 0.66, 1.0)
        f.material_index = mats["foliage"]
    _merge_multi_mat_bm(bm, cbm, preserve_uv=True)


def build_outer_districts() -> None:
    """Build maro_outer_districts.glb (architecture <= 2.2 MiB) + maro_outer_woodlands.glb (foliage <= 1.8 MiB)."""
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    bm.loops.layers.uv.new("UVMap")

    mat_names = [
        "mat_plaster",              # 0
        "mat_oak_timber",           # 1
        "mat_ashlar",               # 2
        "mat_stone_plinth",         # 3
        "mat_stone_coping",         # 4
        "mat_roof_terracotta",      # 5
        "mat_roof_maro_blue",       # 6
        "mat_roof_civic_indigo",    # 7
        "mat_roof_trim",            # 8
        "mat_window_glow",          # 9
        "mat_brass",                # 10
    ]
    mats = {
        "plaster": 0, "oak": 1, "ashlar": 2, "plinth": 3, "coping": 4,
        "roof_terra": 5, "roof_blue": 6, "roof_civic": 7, "trim": 8,
        "glow": 9, "brass": 10,
    }

    # 1. EXPANDED TERRACED TOWN DISTRICTS (West Wing, East Wing, Upper Sanctuary Arc)
    # Strictly outside the 24 playable Layer2B_Architecture footprints & clear of all staircases/roads/cameras!
    # Format: (wx, wz, yaw_deg, w, d, wall_h, roof_h, roof_key, dormer)
    district_houses = [
        # --- WEST TERRACED DISTRICT (fills T02 bare left flank & frames behind T01 market!) ---
        (-31.5,   9.5,  14.0, 6.2, 5.2, 5.6, 3.0, "roof_terra", True),
        (-39.0,   9.8,  18.0, 5.6, 4.8, 4.4, 2.6, "roof_blue",  False),
        (-28.5,   1.5,  22.0, 6.0, 5.0, 6.2, 3.2, "roof_terra", True),
        (-36.5,  -1.5,  26.0, 6.4, 5.2, 5.8, 3.0, "roof_terra", False),
        (-44.0,   1.0,  20.0, 5.4, 4.6, 4.4, 2.6, "roof_blue",  False),
        (-28.0,  -9.0,  24.0, 6.0, 5.0, 6.2, 3.2, "roof_blue",  True),
        (-36.8, -11.8,  30.0, 6.4, 5.2, 6.0, 3.0, "roof_terra", True),
        (-44.5,  -9.5,  26.0, 5.6, 4.8, 4.8, 2.8, "roof_terra", False),
        (-32.0, -21.5,  28.0, 6.2, 5.0, 6.0, 3.2, "roof_terra", True),
        (-40.5, -21.0,  32.0, 5.8, 4.8, 5.2, 2.8, "roof_blue",  False),
        (-30.5, -33.5,  24.0, 6.2, 5.2, 6.2, 3.2, "roof_terra", True),
        (-38.5, -35.0,  28.0, 5.6, 4.8, 5.0, 2.8, "roof_terra", False),
        (-23.5, -47.0,  18.0, 6.0, 5.0, 6.0, 3.2, "roof_blue",  True),
        (-31.5, -48.5,  22.0, 5.6, 4.8, 5.2, 2.8, "roof_terra", False),

        # --- EAST TERRACED DISTRICT (fills T02 bare right flank & layers above bridge in T01/E03!) ---
        ( 35.5,  14.8, -18.0, 5.8, 4.8, 4.8, 2.8, "roof_terra", False),
        ( 42.8,  15.2, -24.0, 5.6, 4.8, 5.2, 2.8, "roof_blue",  True),
        ( 38.5,   4.5, -26.0, 6.2, 5.0, 5.8, 3.0, "roof_terra", True),
        ( 46.2,   4.2, -28.0, 5.6, 4.8, 4.6, 2.6, "roof_terra", False),
        ( 35.5,  -8.5, -26.0, 6.4, 5.2, 6.2, 3.2, "roof_blue",  True),
        ( 43.8,  -9.5, -30.0, 5.8, 4.8, 5.4, 2.8, "roof_terra", False),
        ( 31.8, -19.5, -24.0, 6.2, 5.0, 6.0, 3.2, "roof_terra", True),
        ( 40.5, -20.5, -28.0, 5.8, 4.8, 5.2, 2.8, "roof_blue",  False),
        ( 30.0, -32.5, -22.0, 6.0, 5.0, 5.8, 3.0, "roof_terra", True),
        ( 37.8, -33.8, -26.0, 5.4, 4.6, 4.8, 2.6, "roof_terra", False),
        ( 22.8, -46.5, -18.0, 6.0, 5.0, 6.0, 3.2, "roof_blue",  True),
        ( 30.8, -48.0, -22.0, 5.6, 4.8, 5.2, 2.8, "roof_terra", False),

        # --- UPPER SANCTUARY BACKDROP ARC (crowns skyline behind Great Bell Sanctuary in T02!) ---
        (-19.5, -58.5,  14.0, 6.0, 5.0, 5.8, 3.0, "roof_terra", True),
        ( 19.5, -58.5, -14.0, 6.0, 5.0, 5.8, 3.0, "roof_terra", True),
        (-28.0, -59.5,  18.0, 5.6, 4.6, 5.0, 2.8, "roof_blue",  False),
        ( 28.0, -59.5, -18.0, 5.6, 4.6, 5.0, 2.8, "roof_blue",  False),

        # --- GROUNDED EAST BRIDGEHEAD HAMLET (tightly clustered behind bridge with woodland cover — ZERO scattered solo boxes!) ---
        ( 66.0,  22.0, -24.0, 5.2, 4.2, 4.2, 2.5, "roof_terra", False),
        ( 72.5,  19.0, -18.0, 4.8, 4.0, 3.8, 2.4, "roof_blue",  False),
        ( 70.5,  26.0, -30.0, 4.6, 3.8, 3.6, 2.3, "roof_terra", False),
        ( 78.5,  22.5, -22.0, 5.0, 4.2, 4.0, 2.4, "roof_terra", False),
        # South riverbank cottage cluster nestled in trees across the harbor (breaks bare far bank in T01/E01-E03!)
        ( 62.0,  62.0, 155.0, 5.2, 4.2, 4.0, 2.4, "roof_terra", False),
        ( 69.5,  60.0, 165.0, 4.8, 4.0, 3.8, 2.3, "roof_blue",  False),
        ( 78.0,  57.0, 148.0, 5.0, 4.2, 3.9, 2.4, "roof_terra", False),
    ]
    import json as _json
    outer_sculpted_manifest = []
    for idx, (wx, wz, yaw, w, d, wh, rh, rk, dorm) in enumerate(district_houses):
        wy = bcl.eval_terrain_world_y_and_splat(wx, wz)[0]
        # Dramatic vertical hillside amphitheater stepping on upper & inner tiers (ref_10 stacked city silhouette!)
        tier_boost = 0.0
        if wz < -36.0 and abs(wx) < 42.0:
            tier_boost = 4.2
        elif wz < -14.0 and abs(wx) < 48.0:
            tier_boost = 2.6
        elif wz < 8.0 and abs(wx) < 48.0:
            tier_boost = 1.4
        pad_top = wy + tier_boost
        # Build sculpted warm limestone retaining foundation pedestal sinking -7.5m into steep slopes (ZERO floating corners!)
        tmp_p = bmesh.new()
        kit.ensure_vcol_layer(tmp_p, name="Col", default=(1.0, 1.0, 1.0, 1.0))
        pw = max(w, 6.2) * 0.54
        pd = max(d, 5.4) * 0.54
        _box_local(tmp_p, -pw - 0.20, pw + 0.20, -7.5, -0.18, -pd - 0.20, pd + 0.20, mats["plinth"], (0.85, 0.83, 0.78))
        _box_local(tmp_p, -pw - 0.08, pw + 0.08, -2.4, -0.14, -pd - 0.08, pd + 0.08, mats["ashlar"], (0.94, 0.91, 0.86))
        _box_local(tmp_p, -pw - 0.28, pw + 0.28, -0.18, 0.06, -pd - 0.28, pd + 0.28, mats["coping"], (0.98, 0.95, 0.90))
        rot_m = Matrix.Rotation(math.radians(yaw), 4, "Z")
        bmesh.ops.transform(tmp_p, matrix=rot_m, verts=tmp_p.verts)
        bmesh.ops.translate(tmp_p, vec=kit.g2b(wx, pad_top, wz), verts=tmp_p.verts)
        _merge_multi_mat_bm(bm, tmp_p, preserve_uv=False)

        # Assign matching sculpted hero townhouse variant for GPU instancing in maro_bell_town.tscn (ZERO boxes!)
        is_2f = wh >= 5.2
        if rk == "roof_terra":
            prefab = "36_house_2fb" if is_2f else "34_house_1fb"
        else:
            if is_2f:
                prefab = "37_house_2fc" if (idx % 3 == 0) else "35_house_2fa"
            else:
                prefab = "33_house_1fa"
        sc_xz = max(0.86, min(1.18, w / 6.1))
        sc_y = max(0.88, min(1.22, (wh + rh) / (9.6 if is_2f else 7.2)))
        outer_sculpted_manifest.append({
            "name": f"OuterSculptedHouse_{idx:02d}",
            "ext_id": prefab,
            "x": round(wx, 3),
            "y": round(pad_top + 0.04, 3),
            "z": round(wz, 3),
            "yaw_deg": round(yaw, 2),
            "sx": round(sc_xz, 3),
            "sy": round(sc_y, 3),
            "sz": round(sc_xz, 3),
        })
    with open("/tmp/outer_sculpted_houses.json", "w") as _mf:
        _json.dump(outer_sculpted_manifest, _mf, indent=2)

    # 2. FIVE SIGNATURE ROYAL-BLUE DOMED CIVIC PAVILIONS (ref_05 & ref_10 skyline landmarks!)
    for dx, dz, rad, boost_y in (
        ( 31.5,   6.2, 4.7, 1.4),  # East waterfront domed hall prominently above bridge approach (T01 & T02!)
        (-22.5, -26.5, 4.6, 2.2),  # West mid-upper grand domed civic hall rising in T01 & T02 skyline!
        (-16.2, -48.5, 4.4, 2.4),  # West Sanctuary flanking domed chapel pavilion (frames Bell Sanctuary!)
        ( 16.2, -48.5, 4.4, 2.4),  # East Sanctuary flanking domed chapel pavilion (frames Bell Sanctuary!)
        (  0.0, -70.5, 4.0, 2.6),  # High rear citadel apse rotunda crowning upper ridge behind Sanctuary!
    ):
        dy = bcl.eval_terrain_world_y_and_splat(dx, dz)[0]
        _add_domed_civic_pavilion(bm, dx, dy + boost_y, dz, rad, mats)

    # 2b. TERRACED STONE RETAINING BASTIONS & CLIFFSIDE WATERFRONT BUTTRESSES (ties town organically into cliffs!)
    bastion_runs = [
        ((-46.5, 16.5), (-32.0, 15.5), 5.6),   # West waterfall-to-quay stepped terrace wall
        (( 35.5, 16.0), ( 50.5, 17.0), 5.8),   # East bridge-to-waterfall stepped terrace wall
        ((-34.0, -4.5), (-22.0, -6.5), 5.2),   # West mid-tier stone terrace wall
        (( 25.0, -5.0), ( 38.0, -4.0), 5.2),   # East mid-tier stone terrace wall
        ((-28.0,-38.0), (-15.0,-40.0), 6.2),   # Upper West Sanctuary citadel bastion
        (( 15.0,-40.0), ( 28.0,-38.0), 6.2),   # Upper East Sanctuary citadel bastion
    ]
    for p0, p1, bh in bastion_runs:
        _add_curtain_wall_segment(bm, p0, p1, wall_h=bh, mats=mats)

    # 2c. EYE-LEVEL QUAYSIDE MERCHANT CLUSTERS + OVERHEAD FESTIVAL PENNANT BUNTING (brings T01 & E01-E03 alive!)
    street_clusters = [
        (-26.8, 2.45, 16.9),
        (-20.6, 2.45, 16.8),
        (-14.2, 2.45, 16.9),
        ( -7.4, 2.45, 16.7),
        (  1.2, 2.45, 16.5),
        (  8.8, 2.45, 16.8),
        ( 16.6, 2.45, 20.4),
        ( 23.4, 2.45, 23.0),
    ]
    for si, (sx_p, sy_p, sz_p) in enumerate(street_clusters):
        cb = kit.g2b(sx_p, sy_p, sz_p)
        kit.add_bm_lathe(
            bm, [(0.23, 0.0), (0.28, 0.34), (0.28, 0.54), (0.23, 0.82)],
            segments=8, center_b=(cb.x, cb.y, cb.z), mat_idx=mats["oak"], smooth=True, vcol_rgb=(0.94, 0.88, 0.78),
        )
        _box_local(bm, sx_p + 0.34, sx_p + 0.90, sy_p, sy_p + 0.54, sz_p - 0.26, sz_p + 0.26, mats["oak"], (0.90, 0.84, 0.74))
        if si % 2 == 0:
            _box_local(bm, sx_p + 0.42, sx_p + 0.82, sy_p + 0.54, sy_p + 0.92, sz_p - 0.18, sz_p + 0.18, mats["oak"], (0.95, 0.88, 0.78))
        # Warm stone flower planter urn paired along alternate quay facades
        if si % 2 == 1:
            ux, uz = sx_p - 0.52, sz_p + 0.08
            kit.add_bm_lathe(
                bm, [(0.22, sy_p), (0.17, sy_p + 0.18), (0.29, sy_p + 0.46), (0.31, sy_p + 0.54)],
                segments=8, center_b=kit.g2b(ux, 0.0, uz), mat_idx=mats["coping"], smooth=True, vcol_rgb=(0.94, 0.91, 0.86),
            )

    # Overhead Festival Pennant Garlands gently draping high across the Quay Promenade (y=5.6..6.5m — ZERO corridor overlap!)
    bunting_spans = [
        (Vector((-23.5, 6.2, 16.2)), Vector((-14.5, 6.2, 16.4))),
        (Vector((-14.5, 6.2, 16.4)), Vector(( -4.5, 6.2, 16.2))),
        (Vector((  2.5, 6.2, 16.0)), Vector(( 12.0, 6.2, 16.8))),
        (Vector(( 12.0, 6.2, 16.8)), Vector(( 21.5, 6.2, 22.0))),
    ]
    pen_mats = (mats["roof_blue"], mats["roof_terra"], mats["brass"])
    for bi, (bp0, bp1) in enumerate(bunting_spans):
        rope_pts = []
        n_pen = 7
        for k in range(n_pen + 1):
            t = k / float(n_pen)
            p = bp0.lerp(bp1, t)
            p.y -= 0.72 * math.sin(t * math.pi)
            rope_pts.append(kit.g2b(p.x, p.y, p.z))
            if 0 < k < n_pen:
                # Hanging triangular festival pennant flag (0.34m W x 0.48m H)
                pm = pen_mats[(bi + k) % len(pen_mats)]
                dir_v = (bp1 - bp0).normalized()
                p_top_l = kit.g2b(p.x - dir_v.x * 0.17, p.y - 0.02, p.z - dir_v.z * 0.17)
                p_top_r = kit.g2b(p.x + dir_v.x * 0.17, p.y - 0.02, p.z + dir_v.z * 0.17)
                p_tip = kit.g2b(p.x, p.y - 0.48, p.z)
                v0, v1, v2 = bm.verts.new(p_top_l), bm.verts.new(p_top_r), bm.verts.new(p_tip)
                for fv in ([v0, v1, v2], [v1, v0, v2]):
                    try:
                        f = bm.faces.new(fv)
                        f.material_index = pm
                        f.smooth = False
                    except ValueError:
                        pass
        kit.add_bm_tube(bm, rope_pts, [0.018] * len(rope_pts), segments=4, mat_idx=mats["oak"], smooth=True, vcol_rgb=(0.82, 0.76, 0.66))

    # 3. CRENELLATED TOWN PERIMETER WALL & WATCHTOWERS + DISTANT NW CLIFFSIDE CHAPEL TOWER (ref_10!)
    wall_ring = [
        (-49.0,  11.0), (-49.5,  -4.0), (-46.5, -22.0), (-41.5, -40.0),
        (-31.0, -56.5), (-16.5, -71.0), (  0.0, -75.0), ( 16.5, -71.0),
        ( 31.0, -56.5), ( 43.0, -40.0), ( 49.5, -20.0), ( 51.5,   4.0),
    ]
    for i in range(len(wall_ring) - 1):
        _add_curtain_wall_segment(bm, wall_ring[i], wall_ring[i + 1], wall_h=3.6, mats=mats)

    watchtowers = [
        (-49.5,  -4.0, 2.2, 7.6, 4.8),
        (-41.5, -40.0, 2.3, 8.2, 5.2),
        (-16.5, -71.0, 2.4, 8.8, 5.4),
        ( 16.5, -71.0, 2.4, 8.8, 5.4),
        ( 43.0, -40.0, 2.3, 8.2, 5.2),
        ( 51.5,   4.0, 2.2, 7.6, 4.8),
    ]
    for tx, tz, tr, th, trh in watchtowers:
        ty = bcl.eval_terrain_world_y_and_splat(tx, tz)[0]
        _add_watchtower(bm, tx, ty, tz, tr, th, trh, mats)

    # 3b. LIVED-IN CENTRAL PLAZA STORYTELLING CLUSTERS (outdoor café parasols + tables + decorative fountain paving ring!)
    # Strictly positioned outside main plaza walkways & existing stalls/benches (fountain center=(1.0, 5.20, -4.0))
    cafe_sites = [
        ( 6.6, 5.20,  2.2, "roof_blue"),
        (-5.2, 5.20,  2.6, "roof_terra"),
        ( 8.2, 5.20, -6.8, "roof_terra"),
    ]
    for cx_c, cy_c, cz_c, para_mat in cafe_sites:
        # Round oak café table + central parasol pole + scalloped striped canopy + 2 curved café chairs
        kit.add_bm_lathe(bm, [(0.36, cy_c), (0.10, cy_c + 0.08), (0.08, cy_c + 0.72), (0.62, cy_c + 0.74), (0.62, cy_c + 0.80)], segments=10, center_b=kit.g2b(cx_c, 0.0, cz_c), mat_idx=mats["oak"], smooth=False, vcol_rgb=(0.94, 0.88, 0.80))
        kit.add_bm_lathe(bm, [(0.04, cy_c + 0.80), (0.035, cy_c + 2.45)], segments=6, center_b=kit.g2b(cx_c, 0.0, cz_c), mat_idx=mats["oak"], smooth=True)
        kit.add_bm_lathe(bm, [(1.32, cy_c + 2.15), (0.95, cy_c + 2.42), (0.38, cy_c + 2.66), (0.05, cy_c + 2.78)], segments=8, center_b=kit.g2b(cx_c, 0.0, cz_c), mat_idx=mats[para_mat], smooth=False, vcol_rgb=(0.98, 0.96, 0.92))
        kit.add_bm_lathe(bm, [(0.07, cy_c + 2.76), (0.02, cy_c + 2.94)], segments=6, center_b=kit.g2b(cx_c, 0.0, cz_c), mat_idx=mats["brass"], smooth=True)
        for ch_a in (0.4, 3.55):
            ch_x, ch_z = cx_c + 0.86 * math.cos(ch_a), cz_c + 0.86 * math.sin(ch_a)
            _box_local(bm, ch_x - 0.22, ch_x + 0.22, cy_c + 0.42, cy_c + 0.48, ch_z - 0.22, ch_z + 0.22, mats["oak"], (0.92, 0.86, 0.78))
            for lx in (-0.17, 0.17):
                for lz in (-0.17, 0.17):
                    _box_local(bm, ch_x + lx - 0.03, ch_x + lx + 0.03, cy_c, cy_c + 0.44, ch_z + lz - 0.03, ch_z + lz + 0.03, mats["oak"], (0.86, 0.80, 0.72))

    # Decorative inlaid limestone & bronze compass-ring border around Central Plaza Astrolabe Fountain (breaks pale paving!)
    kit.add_bm_ring_beveled(bm, 6.25, 5.75, 0.025, bevel=0.005, segments=32, center_b=kit.g2b(1.0, 5.215, -4.0), mat_idx=mats["plinth"], smooth=False, vcol_rgb=(0.82, 0.78, 0.72))
    kit.add_bm_ring_beveled(bm, 6.32, 6.22, 0.030, bevel=0.004, segments=32, center_b=kit.g2b(1.0, 5.218, -4.0), mat_idx=mats["brass"], smooth=False, vcol_rgb=(0.94, 0.86, 0.66))

    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0

    kit.apply_world_box_uv(bm, scale_m=3.2)
    obj = kit.finalize_mesh_object(
        "MaroOuterDistricts", bm, mat_names,
        smooth_sharp_angle_deg=None, box_uv_scale=None,
        preserve_existing_uv=True, ground_ao_height=None, recalc_normals=False,
    )
    out_arch = kit.export_glb([obj], "maro_outer_districts.glb", expected_min_y=0.0, min_y_tol=0.02)
    print(f"[build_clean_outer_districts] exported {out_arch.name} ({out_arch.stat().st_size / 1024.0:.1f} KiB)")

    # --- PART 2: maro_outer_woodlands.glb (overhanging oak + dense hillside woodlands + wall ivy) ---
    kit.reset_scene()
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    bm.loops.layers.uv.new("UVMap")
    bm.loops.layers.uv.new("UV2")
    w_mat_names = [
        "mat_bark",                 # 0
        "mat_canopy_core_emerald",  # 1
        "mat_foliage_emerald",      # 2 (preserve UV)
        "mat_canopy_core_blossom",  # 3
        "mat_foliage_blossom",      # 4 (preserve UV)
    ]
    mats = {"bark": 0, "core_em": 1, "foliage": 2, "core_bl": 3, "blossom": 4}

    # 4. GRACEFULLY CURVED OVERHANGING SUNLIT OAK FRAMING CANOPY FOR T01 (smooth 12-point organic spline — ZERO angular kink!)
    oak_x, oak_z = -28.4, 12.6
    oak_y = bcl.eval_terrain_world_y_and_splat(oak_x, oak_z)[0]
    trunk_pts = []
    trunk_rads = []
    for k in range(11):
        t = k / 10.0
        tx = oak_x + 0.95 * (t ** 1.6) + 0.14 * math.sin(t * math.pi * 1.3)
        ty = (0.0 if k == 0 else oak_y) + 7.2 * t
        tz = oak_z + 2.9 * (t ** 1.45)
        trunk_pts.append(kit.g2b(tx, ty, tz))
        trunk_rads.append(0.56 * (1.0 - t) + 0.18 * t)
    kit.add_bm_tube(bm, trunk_pts, trunk_rads, segments=10, mat_idx=mats["bark"], smooth=True, vcol_rgb=(0.82, 0.75, 0.66))
    # Primary sweeping arch bough curving gently up and across upper-left corner of T01
    bough_pts = []
    bough_rads = []
    for k in range(13):
        t = k / 12.0
        bx = oak_x + 0.72 + 4.4 * t + 0.25 * math.sin(t * math.pi)
        by = oak_y + 6.35 + 2.35 * math.sin(t * math.pi * 0.62) + 0.22 * math.sin(t * math.pi * 2.0)
        bz = oak_z + 2.35 + 6.4 * t
        bough_pts.append(kit.g2b(bx, by, bz))
        bough_rads.append(0.20 * (1.0 - t) + 0.035 * t)
    kit.add_bm_tube(bm, bough_pts, bough_rads, segments=8, mat_idx=mats["bark"], smooth=True, vcol_rgb=(0.84, 0.77, 0.68))
    # Forked secondary twig arching softly northward
    fork_pts = [
        kit.g2b(oak_x + 2.1, oak_y + 7.45, oak_z + 4.4),
        kit.g2b(oak_x + 3.2, oak_y + 8.15, oak_z + 3.8),
        kit.g2b(oak_x + 4.3, oak_y + 8.45, oak_z + 3.1),
        kit.g2b(oak_x + 5.2, oak_y + 8.55, oak_z + 2.4),
    ]
    kit.add_bm_tube(bm, fork_pts, [0.11, 0.085, 0.055, 0.025], segments=6, mat_idx=mats["bark"], smooth=True, vcol_rgb=(0.84, 0.77, 0.68))
    for ci, (ox, oy, oz, rx, ry, rz) in enumerate((
        (oak_x + 0.8, oak_y + 8.45, oak_z + 2.8, 3.3, 1.55, 3.1),
        (oak_x + 2.8, oak_y + 8.95, oak_z + 5.6, 3.2, 1.45, 3.0),
        (oak_x + 4.6, oak_y + 9.05, oak_z + 8.1, 2.7, 1.30, 2.5),
        (oak_x + 4.2, oak_y + 8.85, oak_z + 3.0, 2.5, 1.25, 2.4),
        (oak_x - 1.2, oak_y + 8.10, oak_z + 1.4, 2.9, 1.50, 2.7),
    )):
        _add_foliage_cluster(bm, Vector((ox, oy, oz)), rx, ry, rz, mats["foliage"], mats["core_em"], seed=500 + ci, n_cards=16, with_core=False)

    # 4b. LUSH CASCADE IVY & PLANTED WALL-TOP GREENERY INTEGRATING RETAINING WALLS INTO TERRACES (GPT Defect #3!)
    ivy_wall_sites = [
        (-16.0, 5.15,  9.2, 2.4, 1.8), (-10.5, 5.15,  8.6, 2.2, 1.6), ( 11.5, 5.15,  8.4, 2.5, 1.8), ( 17.5, 5.15,  9.4, 2.3, 1.6),
        (-14.5, 9.75, -22.5, 2.6, 2.2), ( 13.5, 9.75, -22.5, 2.6, 2.2), (-23.5, 9.75, -20.0, 2.4, 2.0), ( 22.0, 9.75, -20.0, 2.4, 2.0),
        (-12.0, 14.35, -38.0, 2.5, 2.2), ( 12.0, 14.35, -38.0, 2.5, 2.2), (-36.0, 6.20, 15.8, 3.2, 2.4), ( 42.0, 6.20, 16.4, 3.2, 2.4),
    ]
    for ii, (ix, iy, iz, irx, iry) in enumerate(ivy_wall_sites):
        _add_foliage_cluster(bm, Vector((ix, iy, iz)), irx, iry * 0.55, 1.15, mats["foliage"], mats["core_em"], seed=1200 + ii, n_cards=9, with_core=False)

    # 5. DENSE OVERLAPPING WOODLAND MASSES (eliminates bald green slopes in T02, T01, E01-E03!)
    # (cx, cz, rx, ry, rz, is_blossom)
    woodland_specs = [
        # West hillside & cliff woodland framing town left flank (T02)
        (-56.0,   4.0, 6.2, 3.8, 6.2, False),
        (-62.0,  -8.0, 7.0, 4.2, 7.0, False),
        (-56.0, -22.0, 6.8, 4.0, 6.8, False),
        (-54.0, -38.0, 7.2, 4.4, 7.2, False),
        (-46.0, -56.0, 7.4, 4.4, 7.4, True),
        (-68.0, -44.0, 8.2, 4.8, 8.2, False),
        (-78.0, -24.0, 8.5, 4.8, 8.5, False),
        (-74.0,   6.0, 7.5, 4.4, 7.5, False),
        (-86.0, -64.0, 9.0, 5.2, 9.0, False),
        (-62.0, -76.0, 8.8, 5.0, 8.8, False),
        # Upper Sanctuary & N ridge woodland belt (behind town, anchoring mountain foothills in T02)
        (-36.0, -78.0, 8.2, 4.8, 8.2, False),
        (-14.0, -86.0, 8.5, 5.0, 8.5, True),
        (  6.0, -88.0, 8.8, 5.2, 8.8, False),
        ( 26.0, -84.0, 8.5, 5.0, 8.5, False),
        ( 46.0, -74.0, 8.2, 4.8, 8.2, True),
        ( 64.0, -60.0, 8.8, 5.0, 8.8, False),
        ( 84.0, -76.0, 9.5, 5.4, 9.5, False),
        (-52.0, -98.0, 10.0, 5.6, 10.0, False),
        (  0.0, -112.0, 11.0, 6.0, 11.0, False),
        ( 52.0, -108.0, 10.5, 5.8, 10.5, False),
        # East flank & waterfall amphitheater woodland (T02 right + T01 midground!)
        ( 56.0,  -8.0, 6.8, 4.0, 6.8, False),
        ( 62.0, -24.0, 7.2, 4.2, 7.2, False),
        ( 58.0, -42.0, 7.6, 4.4, 7.6, True),
        ( 68.0,  10.0, 6.6, 4.0, 6.6, False),
        ( 74.0,  -6.0, 7.4, 4.4, 7.4, False),
        ( 88.0, -18.0, 8.4, 4.8, 8.4, False),
        ( 96.0, -44.0, 9.2, 5.2, 9.2, False),
        (114.0, -56.0, 9.8, 5.4, 9.8, False),
        # Across-river & East bend forested shoreline (directly visible in T01, E01, E02, E03!)
        ( 54.0,  58.0, 6.8, 4.2, 6.8, False),
        ( 66.0,  54.0, 7.2, 4.4, 7.2, False),
        ( 78.0,  52.0, 7.6, 4.4, 7.6, False),
        ( 92.0,  48.0, 8.0, 4.6, 8.0, True),
        (108.0,  46.0, 8.6, 4.8, 8.6, False),
        (124.0,  44.0, 9.0, 5.0, 9.0, False),
        (142.0,  38.0, 9.4, 5.2, 9.4, False),
        (160.0,  28.0, 9.8, 5.4, 9.8, False),
        (112.0,  26.0, 8.2, 4.6, 8.2, False),
        (134.0,   4.0, 9.0, 5.0, 9.0, False),
        (158.0, -28.0, 10.0, 5.6, 10.0, False),
        # Dense continuous mid-slope & hillside forest banks filling bald slopes in T02 & T01/E01-E03!
        (-102.0, -48.0, 12.5, 6.5, 12.5, False),
        ( -82.0, -86.0, 13.0, 6.8, 13.0, False),
        ( -48.0,-118.0, 14.0, 7.2, 14.0, False),
        ( -18.0,-130.0, 14.5, 7.4, 14.5, False),
        (  22.0,-132.0, 14.5, 7.4, 14.5, False),
        (  64.0,-122.0, 14.0, 7.2, 14.0, False),
        ( 104.0,-104.0, 14.0, 7.2, 14.0, False),
        ( 142.0, -84.0, 13.5, 7.0, 13.5, False),
        ( 176.0, -52.0, 13.5, 7.0, 13.5, False),
        ( 178.0, -10.0, 13.5, 7.0, 13.5, False),
        ( 182.0,  22.0, 13.0, 6.8, 13.0, False),
        ( 146.0, -24.0, 12.0, 6.4, 12.0, False),
        ( 118.0,  -4.0, 11.5, 6.2, 11.5, False),
        (  94.0,  16.0, 10.5, 5.8, 10.5, False),
        (  84.0,  32.0,  9.5, 5.4,  9.5, False),
        # Lush waterfall rim woodland crowning West & East waterfalls (ref_10 vegetated cliffs!)
        ( -58.0,  17.0,  7.2, 4.2,  7.2, False),
        ( -64.0,  22.0,  6.8, 4.0,  6.8, False),
        (  62.0,  17.0,  7.2, 4.2,  7.2, False),
        (  68.0,  21.0,  6.8, 4.0,  6.8, False),
        # South foreground riverbank lush foliage framing bottom of T02 & across-river bank
        ( 12.0,  66.0, 6.4, 3.8, 6.4, False),
        ( -8.0,  68.0, 6.8, 4.0, 6.8, False),
        (-28.0,  66.0, 6.6, 4.0, 6.6, False),
        ( 26.0,  66.0, 6.2, 3.8, 6.2, False),
    ]
    for wi, (cx, cz, rx, ry, rz, is_bl) in enumerate(woodland_specs):
        wy = bcl.eval_terrain_world_y_and_splat(cx, cz)[0]
        if wy < 0.8:
            continue
        # Grounded, varied multi-tier forest clumps (taller oak crown + flanking shrub + vertical cypress spires — ZERO flat moss pads!)
        tall_ry = ry * 1.18
        _add_foliage_cluster(
            bm, Vector((cx, wy + tall_ry * 0.72, cz)), rx * 0.96, tall_ry, rz * 0.96,
            mats["blossom"] if is_bl else mats["foliage"],
            mats["core_bl"] if is_bl else mats["core_em"],
            seed=700 + wi * 7, n_cards=10, is_blossom=is_bl,
        )
        # Tall trunk anchoring closer hillside groves so canopies never look like floating pads
        if math.hypot(cx, cz) < 125.0:
            kit.add_bm_lathe(
                bm, [(rx * 0.14, wy - 1.5), (rx * 0.08, wy + tall_ry * 0.78)],
                segments=6, center_b=kit.g2b(cx, 0.0, cz), mat_idx=mats["bark"], smooth=True, vcol_rgb=(0.86, 0.80, 0.72),
            )
        # Companion stepped upper-side crown + grounded lower understory bush
        ang_s = wi * 2.399
        sx_o, sz_o = cx + rx * 0.68 * math.cos(ang_s), cz + rz * 0.68 * math.sin(ang_s)
        sy_o = bcl.eval_terrain_world_y_and_splat(sx_o, sz_o)[0]
        if sy_o >= 0.8:
            _add_foliage_cluster(
                bm, Vector((sx_o, sy_o + tall_ry * 0.44, sz_o)), rx * 0.72, tall_ry * 0.66, rz * 0.72,
                mats["foliage"], mats["core_em"], seed=1100 + wi * 5, n_cards=7, is_blossom=False,
            )
        # Tapered leafy Mediterranean Cypress spire built from feathery stacked foliage cards (ZERO black solid cones!)
        if wi % 3 == 0:
            cy_x = cx - rx * 0.56 * math.sin(ang_s)
            cy_z = cz + rz * 0.56 * math.cos(ang_s)
            cy_y = bcl.eval_terrain_world_y_and_splat(cy_x, cy_z)[0]
            if cy_y >= 1.2:
                cy_h = max(7.5, ry * 2.35)
                cy_r = max(1.9, rx * 0.28)
                for ti, (hf, rf) in enumerate(((0.24, 1.00), (0.56, 0.78), (0.84, 0.48))):
                    _add_foliage_cluster(
                        bm, Vector((cy_x, cy_y + cy_h * hf, cy_z)), cy_r * rf, cy_h * 0.24, cy_r * rf,
                        mats["foliage"], mats["core_em"], seed=1400 + wi * 9 + ti, n_cards=6, with_core=False,
                    )

    # 5b. DENSE LUSH EAST & SOUTHEAST RIVER-BEND FOREST BELT (dresses entire far right hillside visible in T01 & E01-E03!)
    east_hill_belt = [
        ( 64.0, 42.0, 6.4, 5.4), ( 74.0, 36.0, 7.0, 5.8), ( 84.0, 28.0, 7.4, 6.0),
        ( 96.0, 38.0, 7.8, 6.2), (112.0, 36.0, 8.4, 6.6), (128.0, 30.0, 8.8, 6.8),
        (146.0, 22.0, 9.2, 7.0), (164.0, 12.0, 9.4, 7.2), (118.0, 56.0, 8.6, 6.4),
        (138.0, 52.0, 9.0, 6.6), (156.0, 44.0, 9.4, 7.0), (176.0, 34.0, 9.8, 7.2),
        # Far-right T01 sightline slope (z=58..92, x=75..195)
        ( 86.0, 64.0, 8.2, 6.0), (104.0, 68.0, 8.8, 6.4), (126.0, 70.0, 9.4, 6.8),
        (150.0, 66.0, 9.8, 7.0), (174.0, 58.0, 10.2, 7.2), (194.0, 48.0, 10.5, 7.4),
        ( 96.0, 82.0, 8.8, 6.4), (120.0, 86.0, 9.4, 6.8), (146.0, 82.0, 9.8, 7.0),
    ]
    for ei, (ex, ez, erx, ery) in enumerate(east_hill_belt):
        ey = bcl.eval_terrain_world_y_and_splat(ex, ez)[0]
        if ey < 1.0:
            continue
        _add_foliage_cluster(
            bm, Vector((ex, ey + ery * 0.72, ez)), erx, ery, erx,
            mats["foliage"], mats["core_em"], seed=1600 + ei * 11, n_cards=9, with_core=False,
        )
        # Leafy companion cypress tuft (ZERO dark cones!)
        if ei % 2 == 0:
            _add_foliage_cluster(
                bm, Vector((ex + erx * 0.50, ey + ery * 1.15, ez - erx * 0.32)), erx * 0.42, ery * 0.95, erx * 0.42,
                mats["foliage"], mats["core_em"], seed=1900 + ei * 7, n_cards=7, with_core=False,
            )

    # 6. CASCADING WALL IVY GARLANDS ON RETAINING WALLS (softens stone-to-ground transitions!)
    ivy_spans = [
        (Vector((-23.5, 5.05,  6.9)), Vector((-16.5, 5.05,  7.7)), 1.45),
        (Vector((-16.0, 5.05,  7.8)), Vector(( -9.2, 5.05,  7.4)), 1.35),
        (Vector((  1.8, 5.05,  7.1)), Vector((  9.0, 5.05,  7.2)), 1.40),
        (Vector(( 10.0, 5.05,  7.2)), Vector(( 17.5, 5.05,  7.1)), 1.35),
        (Vector((-15.0, 9.75, -22.2)), Vector(( -8.2, 9.75, -23.4)), 1.65),
        (Vector((  6.2, 9.75, -23.4)), Vector(( 13.8, 9.75, -22.2)), 1.65),
        (Vector((-14.0, 14.35, -37.2)), Vector(( -7.2, 14.35, -38.5)), 1.55),
        (Vector((  7.2, 14.35, -38.5)), Vector(( 14.0, 14.35, -37.2)), 1.55),
    ]
    for ii, (p0, p1, dh) in enumerate(ivy_spans):
        _add_draping_ivy_garland(bm, p0, p1, dh, mats, seed=950 + ii * 19, n_tufts=7)

    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0

    kit.apply_world_box_uv(bm, scale_m=3.2, skip_mat_indices={mats["foliage"], mats["blossom"]})

    obj_w = kit.finalize_mesh_object(
        "MaroOuterWoodlands",
        bm,
        w_mat_names,
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
        ground_ao_height=None,
        recalc_normals=False,
    )
    out_path = kit.export_glb([obj_w], "maro_outer_woodlands.glb", expected_min_y=0.0, min_y_tol=0.02)
    sz = out_path.stat().st_size
    print(f"[build_clean_outer_districts] exported {out_path.name} ({sz / 1024.0:.1f} KiB)")
    if sz > int(2.6 * 1024 * 1024):
        raise RuntimeError(f"maro_outer_woodlands.glb exceeds 2.60 MiB ({sz} bytes)")


def main() -> None:
    try:
        build_outer_districts()
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
