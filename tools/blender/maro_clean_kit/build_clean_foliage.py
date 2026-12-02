"""Build Genshin/Ghibli organic foliage primitives and bush GLBs (Blender 4.5 LTS)."""

import math
import os
import sys
import traceback
import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _maro_kit_common as kit

SUN_DIR_B = Vector((0.52, -0.58, 0.62)).normalized()


def _hash01(idx: int, seed: int) -> float:
    x = math.sin(idx * 12.9898 + seed * 78.233) * 43758.5453
    return x - math.floor(x)


def _lerp3(
    a: tuple[float, float, float], b: tuple[float, float, float], t: float
) -> tuple[float, float, float]:
    tc = max(0.0, min(1.0, t))
    return (
        a[0] + (b[0] - a[0]) * tc,
        a[1] + (b[1] - a[1]) * tc,
        a[2] + (b[2] - a[2]) * tc,
    )


def _sample_stops(
    stops: list[tuple[float, float, float]], t: float
) -> tuple[float, float, float]:
    if len(stops) == 1:
        return stops[0]
    tc = max(0.0, min(1.0, t))
    scaled = tc * (len(stops) - 1)
    idx = min(len(stops) - 2, int(math.floor(scaled)))
    return _lerp3(stops[idx], stops[idx + 1], scaled - idx)


def sample_catmull_rom_tube(
    ctrl_pts: list[tuple[Vector, float]], max_step_m: float = 0.40
) -> list[tuple[Vector, float]]:
    if len(ctrl_pts) < 2:
        return list(ctrl_pts)
    pts = [p for p, _ in ctrl_pts]
    rads = [r for _, r in ctrl_pts]
    n = len(pts)

    def _p(i: int) -> Vector:
        if i < 0:
            return pts[0] * 2.0 - pts[1]
        if i >= n:
            return pts[-1] * 2.0 - pts[-2]
        return pts[i]

    def _r(i: int) -> float:
        if i < 0:
            return rads[0] * 2.0 - rads[1]
        if i >= n:
            return rads[-1] * 2.0 - rads[-2]
        return rads[i]

    out: list[tuple[Vector, float]] = [(pts[0].copy(), rads[0])]
    for i in range(n - 1):
        p0, p1, p2, p3 = _p(i - 1), _p(i), _p(i + 1), _p(i + 2)
        r0, r1, r2, r3 = _r(i - 1), _r(i), _r(i + 1), _r(i + 2)
        seg_len = (p2 - p1).length
        steps = max(2, int(math.ceil(seg_len / max(0.08, max_step_m))))
        for s in range(1, steps + 1):
            t = s / float(steps)
            t2 = t * t
            t3 = t2 * t
            pos = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            rad = 0.5 * (
                (2.0 * r1)
                + (-r0 + r2) * t
                + (2.0 * r0 - 5.0 * r1 + 4.0 * r2 - r3) * t2
                + (-r0 + 3.0 * r1 - 3.0 * r2 + r3) * t3
            )
            rad = max(min(r1, r2) * 0.85, min(max(r1, r2) * 1.15, rad))
            out.append((pos, max(0.015, rad)))
    return out


def _metaball_normal(
    pos: Vector,
    masses: list[dict],
    min_z: float = -0.20,
    hull_weight: float = 0.68,
    up_bias: float = 0.52,
) -> Vector:
    grad = Vector((0.0, 0.0, 0.0))
    for m in masses:
        c = m["center"]
        r = max(0.15, float(m["radius"]))
        rz = max(0.10, r * float(m["z_squash"]))
        d = pos - c
        q2 = (d.x / r) ** 2 + (d.y / r) ** 2 + (d.z / rz) ** 2
        w = math.exp(-q2 * 1.4)
        grad.x += w * (d.x / (r * r))
        grad.y += w * (d.y / (r * r))
        grad.z += w * (d.z / (rz * rz))
    n_hull = grad.normalized() if grad.length_squared > 1e-10 else Vector((0.0, 0.0, 1.0))
    n_final = (n_hull * hull_weight + Vector((0.0, 0.0, up_bias))).normalized()
    if n_final.z < min_z:
        horiz_sq = n_final.x * n_final.x + n_final.y * n_final.y
        rem = math.sqrt(max(1e-6, 1.0 - min_z * min_z))
        if horiz_sq > 1e-8:
            sc = rem / math.sqrt(horiz_sq)
            n_final = Vector((n_final.x * sc, n_final.y * sc, min_z)).normalized()
        else:
            n_final = Vector((0.0, 0.0, 1.0))
    return n_final


def _add_lobe_core(
    bm: bmesh.types.BMesh,
    uv0_layer,
    uv2_layer,
    col_layer,
    center_b: Vector,
    radius: float,
    z_squash: float,
    seed: int,
    vert_normals_out: list[Vector],
    masses: list[dict],
    core_col: tuple[float, float, float],
    core_scale: float = 0.62,
    min_z_clamp: float | None = None,
    max_z_clamp: float | None = None,
    max_horiz_radius: float | None = None,
    max_height_m: float = 10.0,
    sway_base_z: float = 1.5,
    sway_cap: float = 1.0,
    min_normal_z: float = -0.20,
) -> None:
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=2, radius=radius * core_scale)
    bmesh.ops.scale(tmp, vec=(1.0, 0.95, z_squash), verts=tmp.verts)
    vert_cols: dict[bmesh.types.BMVert, tuple[float, float, float, float]] = {}
    for idx_v, v in enumerate(tmp.verts):
        d = v.co.normalized() if v.co.length_squared > 1e-8 else Vector((0.0, 0.0, 1.0))
        bump = 0.90 + 0.16 * _hash01(idx_v, seed + 5)
        v.co *= bump
        v.co += center_b
        if min_z_clamp is not None and v.co.z < min_z_clamp:
            v.co.z = min_z_clamp
        if max_z_clamp is not None and v.co.z > max_z_clamp:
            v.co.z = max_z_clamp
        if max_horiz_radius is not None:
            r_xy = math.hypot(v.co.x, v.co.y)
            if r_xy > max_horiz_radius:
                sc = max_horiz_radius / r_xy
                v.co.x *= sc
                v.co.y *= sc

        sun_fac = max(0.0, min(1.0, 0.5 + 0.5 * (0.68 * d.dot(SUN_DIR_B) + 0.32 * d.z)))
        shade = 0.96 + 0.18 * sun_fac
        vert_cols[v] = (
            max(0.47, min(1.0, core_col[0] * shade)),
            max(0.47, min(1.0, core_col[1] * shade)),
            max(0.47, min(1.0, core_col[2] * shade)),
            1.0,
        )

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    vert_map = {}
    nv_cols: dict[bmesh.types.BMVert, tuple[float, float, float, float]] = {}
    for v in tmp.verts:
        nv = bm.verts.new(v.co)
        vert_map[v] = nv
        nv_cols[nv] = vert_cols[v]
        vert_normals_out.append(_metaball_normal(v.co, masses, min_z=min_normal_z))
    for f in tmp.faces:
        nf = bm.faces.new([vert_map[v] for v in f.verts])
        nf.smooth = True
        for loop in nf.loops:
            loop[uv0_layer].uv = (0.25, 0.75)
            h_sway = max(
                0.0,
                min(sway_cap, (loop.vert.co.z - sway_base_z) / max(0.25, max_height_m - sway_base_z)),
            )
            loop[uv2_layer].uv = (h_sway, 0.12)
            loop[col_layer] = nv_cols[loop.vert]
    tmp.free()


def _quadrant_uv(
    ix: int, iy: int, quad_idx: int, uv_rot: int, flip_u: bool, inset: float = 0.015
) -> tuple[float, float]:
    qx = quad_idx & 1
    qy = (quad_idx >> 1) & 1
    su = ix * 0.5
    sv = iy * 0.5
    if flip_u:
        su = 1.0 - su
    r = uv_rot & 3
    if r == 1:
        su, sv = 1.0 - sv, su
    elif r == 2:
        su, sv = 1.0 - su, 1.0 - sv
    elif r == 3:
        su, sv = sv, 1.0 - su
    u0 = qx * 0.5 + inset
    u1 = (qx + 1) * 0.5 - inset
    v0 = qy * 0.5 + inset
    v1 = (qy + 1) * 0.5 - inset
    return (u0 + su * (u1 - u0), v0 + sv * (v1 - v0))


def _emit_card_quad_grid(
    bm: bmesh.types.BMesh,
    uv0_layer,
    uv2_layer,
    col_layer,
    card_center: Vector,
    ax_u: Vector,
    ax_v: Vector,
    card_nrm: Vector,
    width: float,
    height: float,
    cup_depth: float,
    masses: list[dict],
    crown_center_b: Vector,
    crown_radius: float,
    max_height_m: float,
    min_z_clamp: float | None,
    max_z_clamp: float | None,
    mat_idx: int,
    vert_normals_out: list[Vector],
    col_stops: list[tuple[float, float, float]],
    cluster_bias: float,
    is_interior: bool,
    flip_u: bool,
    sway_base_z: float,
    sway_cap: float,
    min_normal_z: float = -0.20,
    quad_idx: int = 0,
    uv_rot: int = 0,
    max_horiz_radius: float | None = None,
    mass_center_b: Vector | None = None,
    mass_radius: float = 1.0,
    mass_z_squash: float = 0.5,
    local_shade_weight: float = 0.0,
    strict_horiz_clamp: bool = False,
) -> None:
    half_u = width * 0.5
    half_v = height * 0.5
    raw_positions = [[None] * 3 for _ in range(3)]
    min_pz = float("inf")
    max_pz = float("-inf")
    max_r_xy = 0.0
    far_xy = Vector((0.0, 0.0, 0.0))

    for gy in range(3):
        for gx in range(3):
            nx = gx - 1.0
            ny = gy - 1.0
            dist_norm = math.sqrt(nx * nx + ny * ny) / math.sqrt(2.0)
            cup = (1.0 - dist_norm * dist_norm) * cup_depth
            pos = card_center + ax_u * (nx * half_u) + ax_v * (ny * half_v) + card_nrm * cup
            raw_positions[gy][gx] = pos
            min_pz = min(min_pz, pos.z)
            max_pz = max(max_pz, pos.z)
            r_xy = math.hypot(pos.x, pos.y)
            if r_xy > max_r_xy:
                max_r_xy = r_xy
                far_xy = Vector((pos.x, pos.y, 0.0))

    z_shift = 0.0
    if min_z_clamp is not None and min_pz < min_z_clamp:
        z_shift += min_z_clamp - min_pz
    if max_z_clamp is not None and max_pz + z_shift > max_z_clamp:
        z_shift -= (max_pz + z_shift) - max_z_clamp

    xy_shift = Vector((0.0, 0.0, 0.0))
    if max_horiz_radius is not None and max_r_xy > max_horiz_radius and max_r_xy > 1e-4:
        excess = max_r_xy - max_horiz_radius
        pull = 1.00 if strict_horiz_clamp else 0.60
        xy_shift = -(far_xy / max_r_xy) * (excess * pull)

    grid = [[None] * 3 for _ in range(3)]

    for gy in range(3):
        for gx in range(3):
            pos = raw_positions[gy][gx] + xy_shift + Vector((0.0, 0.0, z_shift))
            if strict_horiz_clamp and max_horiz_radius is not None:
                r_xy = math.hypot(pos.x, pos.y)
                if r_xy > max_horiz_radius and r_xy > 1e-4:
                    sc = max_horiz_radius / r_xy
                    pos.x *= sc
                    pos.y *= sc
            if min_z_clamp is not None and pos.z < min_z_clamp:
                pos.z = min_z_clamp
            if max_z_clamp is not None and pos.z > max_z_clamp:
                pos.z = max_z_clamp
            v = bm.verts.new(pos)
            grid[gy][gx] = v
            vert_normals_out.append(_metaball_normal(pos, masses, min_z=min_normal_z))

    for qy in range(2):
        for qx in range(2):
            v00, v10, v11, v01 = (
                grid[qy][qx],
                grid[qy][qx + 1],
                grid[qy + 1][qx + 1],
                grid[qy + 1][qx],
            )
            f = bm.faces.new([v00, v10, v11, v01])
            f.material_index = mat_idx
            f.smooth = True

            for loop, (ix, iy) in zip(
                f.loops, [(qx, qy), (qx + 1, qy), (qx + 1, qy + 1), (qx, qy + 1)]
            ):
                loop[uv0_layer].uv = _quadrant_uv(ix, iy, quad_idx, uv_rot, flip_u)

                h_sway = max(
                    0.0,
                    min(
                        sway_cap,
                        (loop.vert.co.z - sway_base_z) / max(0.25, max_height_m - sway_base_z),
                    ),
                )
                edge_dist = math.sqrt((ix - 1) ** 2 + (iy - 1) ** 2) / math.sqrt(2.0)
                flutter_w = (0.12 + 0.08 * edge_dist) if is_interior else (0.70 + 0.30 * edge_dist)
                loop[uv2_layer].uv = (h_sway, flutter_w)

                to_v = loop.vert.co - crown_center_b
                depth_t = max(0.0, min(1.0, to_v.length / max(0.4, crown_radius)))
                if is_interior:
                    depth_t *= 0.72
                v_dir = to_v.normalized() if to_v.length > 1e-4 else Vector((0.0, 0.0, 1.0))
                sun_t = max(0.0, min(1.0, 0.5 + 0.5 * (0.72 * v_dir.dot(SUN_DIR_B) + 0.28 * v_dir.z)))

                global_t = 0.54 * depth_t + 0.46 * sun_t
                if local_shade_weight > 0.0 and mass_center_b is not None:
                    lv = loop.vert.co - mass_center_b
                    half_h = max(0.22, mass_radius * mass_z_squash)
                    lz_t = max(0.0, min(1.0, 0.5 + 0.52 * (lv.z / half_h)))
                    ldir = Vector((lv.x, lv.y, lv.z / max(0.22, mass_z_squash)))
                    ldir = ldir.normalized() if ldir.length_squared > 1e-6 else Vector((0.0, 0.0, 1.0))
                    lsun = max(0.0, min(1.0, 0.5 + 0.5 * (0.45 * ldir.dot(SUN_DIR_B) + 0.55 * ldir.z)))
                    local_t = 0.62 * lz_t + 0.38 * lsun
                    if is_interior:
                        local_t *= 0.76
                    base_t = (1.0 - local_shade_weight) * global_t + local_shade_weight * local_t
                else:
                    base_t = global_t

                grade_t = max(0.0, min(1.0, base_t + cluster_bias))
                col_rgb = _sample_stops(col_stops, grade_t)
                loop[col_layer] = (col_rgb[0], col_rgb[1], col_rgb[2], 1.0)


def _add_clustered_cards_for_mass(
    bm: bmesh.types.BMesh,
    uv0_layer,
    uv2_layer,
    col_layer,
    mass_center_b: Vector,
    radius: float,
    z_squash: float,
    sub_tufts: list[tuple[Vector, float, int, int]],
    interior_count: int,
    interior_size_range: tuple[float, float],
    outer_size_range: tuple[float, float],
    masses: list[dict],
    crown_center_b: Vector,
    crown_radius: float,
    max_height_m: float,
    min_z_clamp: float | None,
    max_z_clamp: float | None,
    mat_idx: int,
    seed: int,
    vert_normals_out: list[Vector],
    col_stops: list[tuple[float, float, float]],
    cream_shift_stops: list[tuple[float, float, float]] | None = None,
    sway_base_z: float = 1.5,
    sway_cap: float = 1.0,
    min_normal_z: float = -0.20,
    size_scale: float = 1.0,
    max_horiz_radius: float | None = None,
    max_card_radial: float | None = None,
    local_shade_weight: float = 0.0,
    strict_horiz_clamp: bool = False,
    conifer_skirt: bool = False,
) -> None:
    golden = math.pi * (3.0 - math.sqrt(5.0))

    for i in range(interior_count):
        frac = (i + 0.5) / float(max(1, interior_count))
        if conifer_skirt:
            cos_t = 0.78 - frac * 1.44
        else:
            cos_t = 0.88 - frac * 1.52
        sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
        phi = golden * i + seed * 0.87

        dir_unit = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
        shell_r = radius * ((0.30 + 0.34 * _hash01(i, seed + 13)) if conifer_skirt else (0.58 + 0.24 * _hash01(i, seed + 13)))
        card_center = mass_center_b + Vector(
            (dir_unit.x * shell_r, dir_unit.y * shell_r, dir_unit.z * shell_r * z_squash)
        )
        if conifer_skirt:
            r_xy = math.hypot(card_center.x - mass_center_b.x, card_center.y - mass_center_b.y)
            card_center.z -= (r_xy / max(0.3, radius)) * (radius * z_squash * 0.38)

        up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_unit.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        tangent_u = dir_unit.cross(up_ref).normalized()
        tangent_v = tangent_u.cross(dir_unit).normalized()

        roll = (_hash01(i, seed + 23) - 0.5) * 0.90
        cr, sr = math.cos(roll), math.sin(roll)
        ax_u = (tangent_u * cr + tangent_v * sr).normalized()
        ax_v = (tangent_v * cr - tangent_u * sr).normalized()

        tilt_u = (_hash01(i, seed + 37) - 0.5) * (0.36 if conifer_skirt else 0.56)
        tilt_v = (_hash01(i, seed + 41) - 0.5) * (0.36 if conifer_skirt else 0.56)
        card_nrm = (dir_unit + ax_u * tilt_u + ax_v * tilt_v).normalized()
        ax_u = card_nrm.cross(ax_v).normalized()
        ax_v = ax_u.cross(card_nrm).normalized()

        base_sz = (
            interior_size_range[0]
            + (interior_size_range[1] - interior_size_range[0]) * _hash01(i, seed + 53)
        ) * size_scale
        aspect = 0.84 + 0.34 * _hash01(i, seed + 61)
        q_idx = int(_hash01(i, seed + 83) * 4.0) & 3
        uv_rot = int(_hash01(i, seed + 89) * 4.0) & 3
        _emit_card_quad_grid(
            bm,
            uv0_layer,
            uv2_layer,
            col_layer,
            card_center,
            ax_u,
            ax_v,
            card_nrm,
            width=base_sz * aspect,
            height=base_sz / math.sqrt(aspect),
            cup_depth=base_sz * 0.12,
            masses=masses,
            crown_center_b=crown_center_b,
            crown_radius=crown_radius,
            max_height_m=max_height_m,
            min_z_clamp=min_z_clamp,
            max_z_clamp=max_z_clamp,
            mat_idx=mat_idx,
            vert_normals_out=vert_normals_out,
            col_stops=col_stops,
            cluster_bias=-0.08 + 0.04 * _hash01(i, seed + 71),
            is_interior=True,
            flip_u=(_hash01(i, seed + 97) >= 0.5),
            sway_base_z=sway_base_z,
            sway_cap=sway_cap,
            min_normal_z=min_normal_z,
            quad_idx=q_idx,
            uv_rot=uv_rot,
            max_horiz_radius=max_horiz_radius,
            mass_center_b=mass_center_b,
            mass_radius=radius,
            mass_z_squash=z_squash,
            local_shade_weight=local_shade_weight,
            strict_horiz_clamp=strict_horiz_clamp,
        )

    for t_idx, (tuft_offset, tuft_r_scale, tuft_cnt, cluster_idx) in enumerate(sub_tufts):
        tuft_center = mass_center_b + tuft_offset
        tuft_r = radius * tuft_r_scale
        use_cream = (cream_shift_stops is not None) and (cluster_idx % 4 == 1)
        stops = cream_shift_stops if use_cream else col_stops
        cluster_bias = ((cluster_idx % 5) - 2) * 0.025

        bough_xy = Vector((tuft_offset.x, tuft_offset.y, 0.0))
        bough_len = bough_xy.length
        bough_dir = bough_xy / bough_len if bough_len > 1e-4 else Vector((1.0, 0.0, 0.0))
        bough_side = Vector((-bough_dir.y, bough_dir.x, 0.0))

        for i in range(tuft_cnt):
            frac = (i + 0.5) / float(max(1, tuft_cnt))
            if conifer_skirt and bough_len > 0.08:
                along = 0.14 + 0.82 * frac
                spread = (_hash01(i, seed + t_idx * 47 + 9) - 0.5) * 0.88 * tuft_r * (1.20 - 0.42 * along)
                dz = (0.48 - 0.88 * along + (_hash01(i, seed + t_idx * 31 + 7) - 0.5) * 0.42) * (radius * z_squash)
                card_center = (
                    mass_center_b
                    + bough_dir * (bough_len * (0.36 + 0.92 * along) + tuft_r * 0.34 * along)
                    + bough_side * spread
                    + Vector((0.0, 0.0, tuft_offset.z * (0.35 + 0.72 * along) + dz))
                )
                dir_unit = (bough_dir * 0.62 + bough_side * ((_hash01(i, seed + t_idx * 17 + 3) - 0.5) * 0.52) + Vector((0.0, 0.0, 0.74 - 0.46 * along))).normalized()
            else:
                cos_t = 0.96 - frac * 1.32
                sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
                phi = golden * i + (seed + t_idx * 37) * 1.21
                dir_unit = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
                shell_r = tuft_r * (0.68 + 0.42 * _hash01(i, seed + t_idx * 47 + 9))
                card_center = tuft_center + Vector(
                    (dir_unit.x * shell_r, dir_unit.y * shell_r, dir_unit.z * shell_r * z_squash)
                )

            if max_card_radial is not None:
                dx = card_center.x - mass_center_b.x
                dy = card_center.y - mass_center_b.y
                r_xy = math.hypot(dx, dy)
                if r_xy > max_card_radial and r_xy > 1e-4:
                    sc = max_card_radial / r_xy
                    card_center = Vector((mass_center_b.x + dx * sc, mass_center_b.y + dy * sc, card_center.z))

            up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_unit.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            tangent_u = dir_unit.cross(up_ref).normalized()
            tangent_v = tangent_u.cross(dir_unit).normalized()

            roll = (_hash01(i, seed + t_idx * 19 + 17) - 0.5) * (0.55 if conifer_skirt else 0.90)
            cr, sr = math.cos(roll), math.sin(roll)
            ax_u = (tangent_u * cr + tangent_v * sr).normalized()
            ax_v = (tangent_v * cr - tangent_u * sr).normalized()

            tilt_u = (_hash01(i, seed + t_idx * 29 + 31) - 0.5) * (0.34 if conifer_skirt else 0.56)
            tilt_v = (_hash01(i, seed + t_idx * 29 + 43) - 0.5) * (0.34 if conifer_skirt else 0.56)
            card_nrm = (dir_unit + ax_u * tilt_u + ax_v * tilt_v).normalized()
            ax_u = card_nrm.cross(ax_v).normalized()
            ax_v = ax_u.cross(card_nrm).normalized()

            base_sz = (
                outer_size_range[0]
                + (outer_size_range[1] - outer_size_range[0]) * _hash01(i, seed + t_idx * 59 + 11)
            ) * size_scale
            aspect = 0.84 + 0.34 * _hash01(i, seed + t_idx * 67 + 13)
            q_idx = int(_hash01(i, seed + t_idx * 79 + 19) * 4.0) & 3
            uv_rot = int(_hash01(i, seed + t_idx * 83 + 23) * 4.0) & 3
            _emit_card_quad_grid(
                bm,
                uv0_layer,
                uv2_layer,
                col_layer,
                card_center,
                ax_u,
                ax_v,
                card_nrm,
                width=base_sz * aspect,
                height=base_sz / math.sqrt(aspect),
                cup_depth=base_sz * 0.11,
                masses=masses,
                crown_center_b=crown_center_b,
                crown_radius=crown_radius,
                max_height_m=max_height_m,
                min_z_clamp=min_z_clamp,
                max_z_clamp=max_z_clamp,
                mat_idx=mat_idx,
                vert_normals_out=vert_normals_out,
                col_stops=stops,
                cluster_bias=cluster_bias + 0.03 * (_hash01(i, seed + t_idx * 73) - 0.5),
                is_interior=False,
                flip_u=(_hash01(i, seed + t_idx * 97 + 29) >= 0.5),
                sway_base_z=sway_base_z,
                sway_cap=sway_cap,
                min_normal_z=min_normal_z,
                quad_idx=q_idx,
                uv_rot=uv_rot,
                max_horiz_radius=max_horiz_radius,
                mass_center_b=mass_center_b,
                mass_radius=radius,
                mass_z_squash=z_squash,
                local_shade_weight=local_shade_weight,
                strict_horiz_clamp=strict_horiz_clamp,
            )


def _finalize_foliage_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    mat_names: list[str],
    vert_normals: list[Vector],
) -> bpy.types.Object:
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    mesh = bpy.data.meshes.new(name)
    bm.verts.ensure_lookup_table()
    if len(vert_normals) != len(bm.verts):
        raise RuntimeError(f"{name}: normal count {len(vert_normals)} != verts {len(bm.verts)}")
    bm.to_mesh(mesh)
    bm.free()

    for m_name in mat_names:
        mesh.materials.append(kit.get_material(m_name))

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    if "Col" in mesh.color_attributes:
        col_attr = mesh.color_attributes["Col"]
        mesh.color_attributes.active_color = col_attr
        if hasattr(mesh.color_attributes, "render_color_index"):
            mesh.color_attributes.render_color_index = list(mesh.color_attributes).index(col_attr)
    mesh.normals_split_custom_set_from_vertices([tuple(n) for n in vert_normals])

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _bake_bark_shading(
    bm: bmesh.types.BMesh,
    crotch_points: list[tuple[Vector, float, float]],
) -> None:
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    bm.normal_update()
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.08)

    for f in bm.faces:
        for loop in f.loops:
            v = loop.vert
            p = v.co
            n = v.normal

            sun_fac = 0.5 + 0.5 * (n.dot(SUN_DIR_B) if n.length_squared > 1e-6 else 0.0)
            limb_tint = _lerp3((0.90, 0.91, 0.94), (1.06, 1.03, 0.98), sun_fac)

            crotch_ao = 1.0
            for cp, rad, min_ao in crotch_points:
                dist = (p - cp).length
                if dist < rad:
                    t = dist / max(rad, 1e-4)
                    s = t * t * (3.0 - 2.0 * t)
                    ao = min_ao + (1.0 - min_ao) * s
                    if ao < crotch_ao:
                        crotch_ao = ao
            crotch_ao = max(0.84, crotch_ao)

            c = loop[col_layer]
            loop[col_layer] = (
                max(0.68, min(1.0, c[0] * limb_tint[0] * crotch_ao)),
                max(0.68, min(1.0, c[1] * limb_tint[1] * crotch_ao)),
                max(0.68, min(1.0, c[2] * limb_tint[2] * crotch_ao)),
                1.0,
            )


def _build_tree_bark(
    trunk_pts: list[tuple[Vector, float]],
    boughs: list[list[tuple[Vector, float]]],
    twigs: list[list[tuple[Vector, float]]],
    root_count: int,
    seed: int,
    max_step_m: float = 0.40,
    root_reach_range: tuple[float, float] = (0.58, 0.72),
) -> bpy.types.Object:
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    trunk_dense = sample_catmull_rom_tube(trunk_pts, max_step_m=min(0.36, max_step_m))
    p_base, r_base = trunk_dense[0]
    p_top, r_top = trunk_dense[-1]
    trunk_capped = [(p_base, 0.01), (p_base, r_base * 0.52)] + trunk_dense + [(p_top, r_top * 0.50), (p_top, 0.01)]
    kit.add_bm_tube(
        bm,
        [p for p, _ in trunk_capped],
        [r for _, r in trunk_capped],
        segments=14,
        mat_idx=0,
        cap_start=False,
        cap_end=False,
        smooth=True,
        uv_mode="world_flow",
        v_scale_m=1.4,
        u_scale_m=0.8,
        vcol_rgb=(1.0, 1.0, 1.0),
    )

    crotch_points: list[tuple[Vector, float, float]] = []
    base_pt, base_r = trunk_pts[0]

    for i in range(root_count):
        ang = (2.0 * math.pi * i) / root_count + 0.22 * (_hash01(i, seed + 3) - 0.5)
        ca, sa = math.cos(ang), math.sin(ang)
        tan_x, tan_y = -sa, ca
        curl = (_hash01(i, seed + 13) - 0.5) * 0.09
        reach = root_reach_range[0] + (root_reach_range[1] - root_reach_range[0]) * _hash01(i, seed + 9)
        ctrl_root = [
            (Vector((base_pt.x + ca * base_r * 0.24, base_pt.y + sa * base_r * 0.24, 0.55)), base_r * 0.48),
            (
                Vector((
                    base_pt.x + ca * reach * 0.44 + tan_x * curl * 0.35,
                    base_pt.y + sa * reach * 0.44 + tan_y * curl * 0.35,
                    0.24,
                )),
                base_r * 0.35,
            ),
            (
                Vector((
                    base_pt.x + ca * reach * 0.76 + tan_x * curl * 0.70,
                    base_pt.y + sa * reach * 0.76 + tan_y * curl * 0.70,
                    0.01,
                )),
                base_r * 0.22,
            ),
            (
                Vector((base_pt.x + ca * reach + tan_x * curl, base_pt.y + sa * reach + tan_y * curl, -0.25)),
                0.08,
            ),
        ]
        root_dense = sample_catmull_rom_tube(ctrl_root, max_step_m=0.20)
        rp0, rr0 = root_dense[0]
        rp1, rr1 = root_dense[-1]
        root_capped = [(rp0, 0.01), (rp0, rr0 * 0.50)] + root_dense + [(rp1, 0.01)]
        kit.add_bm_tube(
            bm,
            [p for p, _ in root_capped],
            [r for _, r in root_capped],
            segments=10,
            mat_idx=0,
            cap_start=False,
            cap_end=False,
            smooth=True,
            uv_mode="world_flow",
            v_scale_m=1.4,
            u_scale_m=0.8,
            vcol_rgb=(1.0, 1.0, 1.0),
        )
        crotch_points.append((ctrl_root[1][0] + Vector((0.0, 0.0, 0.08)), 0.34, 0.86))

    for bough in boughs:
        bough_dense = sample_catmull_rom_tube(bough, max_step_m=min(0.36, max_step_m))
        bp0, br0 = bough_dense[0]
        bp1, br1 = bough_dense[-1]
        bough_capped = [(bp0, 0.01)] + bough_dense + [(bp1, 0.01)]
        kit.add_bm_tube(
            bm,
            [p for p, _ in bough_capped],
            [r for _, r in bough_capped],
            segments=10,
            mat_idx=0,
            cap_start=False,
            cap_end=False,
            smooth=True,
            uv_mode="world_flow",
            v_scale_m=1.4,
            u_scale_m=0.8,
            vcol_rgb=(1.0, 1.0, 1.0),
        )
        crotch_points.append((bough[0][0] + Vector((0.0, 0.0, 0.10)), 0.44, 0.84))

    for twig in twigs:
        twig_dense = sample_catmull_rom_tube(twig, max_step_m=0.34)
        kit.add_bm_tube(
            bm,
            [p for p, _ in twig_dense],
            [r for _, r in twig_dense],
            segments=7,
            mat_idx=0,
            cap_start=True,
            cap_end=True,
            smooth=True,
            uv_mode="world_flow",
            v_scale_m=1.4,
            u_scale_m=0.8,
            vcol_rgb=(1.0, 1.0, 1.0),
        )
        crotch_points.append((twig[0][0], 0.28, 0.86))

    for v in bm.verts:
        if v.co.z < -0.25:
            v.co.z = -0.25

    _bake_bark_shading(bm, crotch_points)

    return kit.finalize_mesh_object(
        "Trunk",
        bm,
        ["mat_bark"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=2.0,
        preserve_uv_mats={0},
        ground_ao_height=0.22,
        ground_ao_z=0.0,
        ground_ao_min=0.86,
    )


def _build_canopy_for_masses(
    masses: list[dict],
    core_mat: str,
    core_col: tuple[float, float, float],
    leaf_mat_list: list[tuple[str, int]],
    interior_size_range: tuple[float, float],
    outer_size_range: tuple[float, float],
    crown_center_b: Vector,
    crown_radius: float,
    max_height_m: float,
    min_z_clamp: float | None,
    max_z_clamp: float | None,
    seed: int,
    col_stops: list[tuple[float, float, float]],
    cream_shift_stops: list[tuple[float, float, float]] | None = None,
    sway_base_z: float = 1.5,
    sway_cap: float = 1.0,
    core_scale: float = 0.62,
    min_normal_z: float = -0.20,
    max_horiz_radius: float | None = None,
    fallback_fork_core: Vector | None = None,
    local_shade_weight: float = 0.0,
    strict_horiz_clamp: bool = False,
    conifer_skirt: bool = False,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    bm_core = bmesh.new()
    core_uv0 = bm_core.loops.layers.uv.new("UVMap")
    core_uv2 = bm_core.loops.layers.uv.new("UV2")
    core_col_layer = bm_core.loops.layers.color.new("Col")
    core_normals: list[Vector] = []
    for idx, m in enumerate(masses):
        if not m.get("emit_core", True):
            continue
        _add_lobe_core(
            bm_core,
            core_uv0,
            core_uv2,
            core_col_layer,
            m["center"],
            m["radius"],
            m["z_squash"],
            seed + idx * 17,
            core_normals,
            masses=masses,
            core_col=m.get("core_col", core_col),
            core_scale=m.get("core_scale", core_scale),
            min_z_clamp=min_z_clamp,
            max_z_clamp=max_z_clamp,
            max_horiz_radius=max_horiz_radius,
            max_height_m=max_height_m,
            sway_base_z=sway_base_z,
            sway_cap=sway_cap,
            min_normal_z=min_normal_z,
        )
    if len(bm_core.verts) == 0:
        anchor = fallback_fork_core if fallback_fork_core is not None else Vector((0.0, 0.0, min_z_clamp or 1.0))
        _add_lobe_core(
            bm_core,
            core_uv0,
            core_uv2,
            core_col_layer,
            anchor,
            0.08,
            0.85,
            seed + 911,
            core_normals,
            masses=masses,
            core_col=core_col,
            core_scale=1.0,
            min_z_clamp=None,
            max_z_clamp=None,
            max_horiz_radius=None,
            max_height_m=max_height_m,
            sway_base_z=sway_base_z,
            sway_cap=sway_cap,
            min_normal_z=min_normal_z,
        )
    core_obj = _finalize_foliage_mesh("CanopyCore", bm_core, [core_mat], core_normals)

    bm_cards = bmesh.new()
    uv0 = bm_cards.loops.layers.uv.new("UVMap")
    uv2 = bm_cards.loops.layers.uv.new("UV2")
    col = bm_cards.loops.layers.color.new("Col")
    card_normals: list[Vector] = []

    for idx, m in enumerate(masses):
        _add_clustered_cards_for_mass(
            bm_cards,
            uv0,
            uv2,
            col,
            mass_center_b=m["center"],
            radius=m["radius"],
            z_squash=m["z_squash"],
            sub_tufts=m["sub_tufts"],
            interior_count=m["interior_count"],
            interior_size_range=interior_size_range,
            outer_size_range=outer_size_range,
            masses=masses,
            crown_center_b=crown_center_b,
            crown_radius=crown_radius,
            max_height_m=max_height_m,
            min_z_clamp=min_z_clamp,
            max_z_clamp=max_z_clamp,
            mat_idx=m.get("mat_idx", 0),
            seed=seed + idx * 43,
            vert_normals_out=card_normals,
            col_stops=m.get("col_stops", col_stops),
            cream_shift_stops=cream_shift_stops,
            sway_base_z=sway_base_z,
            sway_cap=sway_cap,
            min_normal_z=min_normal_z,
            size_scale=m.get("size_scale", 1.0),
            max_horiz_radius=m.get("max_horiz_radius", max_horiz_radius),
            max_card_radial=m.get("max_card_radial", None),
            local_shade_weight=m.get("local_shade_weight", local_shade_weight),
            strict_horiz_clamp=m.get("strict_horiz_clamp", strict_horiz_clamp),
            conifer_skirt=m.get("conifer_skirt", conifer_skirt),
        )

    mat_names = [m for m, _ in leaf_mat_list]
    cards_obj = _finalize_foliage_mesh("LeafCards", bm_cards, mat_names, card_normals)
    return core_obj, cards_obj


def _assert_vcol_active(obj: bpy.types.Object) -> None:
    me = obj.data
    if len(me.color_attributes) == 0 or me.color_attributes.active_color is None:
        raise AssertionError(f"{obj.name}: Col vertex color attribute is missing or inactive")


def _col_ptp(obj: bpy.types.Object) -> float:
    attr = obj.data.color_attributes.active_color
    cols = [tuple(item.color[:3]) for item in attr.data]
    if not cols:
        return 0.0
    return max(max(c[ch] for c in cols) - min(c[ch] for c in cols) for ch in range(3))


def _clamp_bush_grounded(objs: list[bpy.types.Object]) -> None:
    min_z = min((o.matrix_world @ v.co).z for o in objs for v in o.data.vertices)
    if abs(min_z) > 1e-4:
        for o in objs:
            for v in o.data.vertices:
                v.co.z -= min_z


def _assert_bush_contract(
    label: str,
    core: bpy.types.Object,
    cards: bpy.types.Object,
    max_allowed_z: float,
) -> None:
    for obj in (core, cards):
        _assert_vcol_active(obj)
        if _col_ptp(obj) <= 0.0:
            raise AssertionError(f"{label}: {obj.name} Col ptp == 0.0")

    zs = [(o.matrix_world @ v.co).z for o in (core, cards) for v in o.data.vertices]
    xs = [(o.matrix_world @ v.co).x for o in (core, cards) for v in o.data.vertices]
    ys = [(o.matrix_world @ v.co).y for o in (core, cards) for v in o.data.vertices]
    min_z, max_z = min(zs), max(zs)
    width_x = max(xs) - min(xs)
    width_y = max(ys) - min(ys)
    card_count = len(cards.data.vertices) // 9

    if abs(min_z) > 0.005:
        raise AssertionError(f"{label}: min_z={min_z:.4f}m != 0.0m")
    if max_z > max_allowed_z + 0.02 or max_z > 0.68:
        raise AssertionError(f"{label}: max_z={max_z:.4f}m exceeds {max_allowed_z:.2f}m")
    if not (65 <= card_count <= 95):
        raise AssertionError(f"{label}: card_count={card_count} outside 65..95")
    print(
        f"[ASSERT OK] {label}: z={min_z:.3f}..{max_z:.3f}m, cards={card_count}, "
        f"footprint={width_x:.2f}m x {width_y:.2f}m"
    )


def build_bush_emerald_large() -> None:
    kit.reset_scene()
    masses = [
        {
            "center": Vector((-0.05, 0.04, 0.28)),
            "radius": 0.42,
            "z_squash": 0.62,
            "interior_count": 10,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.02, 0.02, 0.05)), 0.88, 10, 0),
                (Vector((-0.12, -0.09, -0.02)), 0.74, 7, 1),
            ],
        },
        {
            "center": Vector((-0.32, -0.06, 0.22)),
            "radius": 0.32,
            "z_squash": 0.58,
            "interior_count": 8,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.06, 0.02, 0.04)), 0.86, 8, 2),
                (Vector((0.04, -0.08, -0.02)), 0.70, 5, 3),
            ],
        },
        {
            "center": Vector((0.30, -0.08, 0.20)),
            "radius": 0.30,
            "z_squash": 0.56,
            "interior_count": 8,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.06, -0.03, 0.04)), 0.86, 8, 4),
                (Vector((-0.04, 0.06, -0.02)), 0.70, 5, 5),
            ],
        },
        {
            "center": Vector((0.14, 0.18, 0.24)),
            "radius": 0.30,
            "z_squash": 0.60,
            "interior_count": 6,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.04, 0.04, 0.03)), 0.84, 7, 6),
            ],
        },
    ]
    bush_col_stops = [
        (0.49, 0.67, 0.63),
        (0.66, 0.80, 0.66),
        (0.84, 0.90, 0.72),
        (0.95, 0.96, 0.82),
    ]
    core, cards = _build_canopy_for_masses(
        masses=masses,
        core_mat="mat_canopy_core_emerald",
        core_col=(0.48, 0.66, 0.62),
        leaf_mat_list=[("mat_foliage_emerald", 0)],
        interior_size_range=(0.42, 0.50),
        outer_size_range=(0.46, 0.58),
        crown_center_b=Vector((-0.02, 0.01, 0.24)),
        crown_radius=0.72,
        max_height_m=0.64,
        min_z_clamp=0.01,
        max_z_clamp=0.64,
        seed=303,
        col_stops=bush_col_stops,
        sway_base_z=0.08,
        sway_cap=0.42,
        core_scale=0.58,
        min_normal_z=-0.15,
    )
    _clamp_bush_grounded([core, cards])
    _assert_bush_contract("bush_emerald_large", core, cards, max_allowed_z=0.64)
    kit.export_glb([core, cards], "bush_emerald_large.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_bush_blossom_small() -> None:
    kit.reset_scene()
    sakura_pink_stops = [
        (0.62, 0.54, 0.70),
        (0.78, 0.72, 0.82),
        (0.92, 0.88, 0.92),
        (0.97, 0.95, 0.96),
    ]
    sakura_cream_stops = [
        (0.64, 0.58, 0.70),
        (0.82, 0.76, 0.82),
        (0.94, 0.90, 0.91),
        (0.98, 0.96, 0.94),
    ]
    emerald_skirt_stops = [
        (0.49, 0.66, 0.62),
        (0.64, 0.78, 0.65),
        (0.82, 0.89, 0.72),
        (0.93, 0.95, 0.80),
    ]
    masses = [
        {
            "center": Vector((-0.14, 0.05, 0.25)),
            "radius": 0.30,
            "z_squash": 0.60,
            "interior_count": 9,
            "emit_core": True,
            "mat_idx": 0,
            "sub_tufts": [
                (Vector((-0.03, 0.02, 0.05)), 0.88, 9, 0),
                (Vector((0.05, -0.06, -0.01)), 0.72, 6, 1),
            ],
        },
        {
            "center": Vector((0.18, -0.05, 0.20)),
            "radius": 0.26,
            "z_squash": 0.58,
            "interior_count": 8,
            "emit_core": True,
            "mat_idx": 0,
            "sub_tufts": [
                (Vector((0.04, -0.03, 0.04)), 0.86, 8, 2),
                (Vector((-0.04, 0.05, -0.01)), 0.70, 5, 3),
            ],
        },
        {
            "center": Vector((0.03, 0.14, 0.22)),
            "radius": 0.25,
            "z_squash": 0.60,
            "interior_count": 6,
            "emit_core": True,
            "mat_idx": 0,
            "sub_tufts": [
                (Vector((0.02, 0.04, 0.03)), 0.84, 7, 5),
            ],
        },
        {
            "center": Vector((0.02, -0.02, 0.14)),
            "radius": 0.36,
            "z_squash": 0.52,
            "interior_count": 7,
            "emit_core": False,
            "mat_idx": 1,
            "col_stops": emerald_skirt_stops,
            "sub_tufts": [
                (Vector((-0.04, -0.03, -0.02)), 0.90, 6, 4),
                (Vector((0.06, 0.03, -0.02)), 0.84, 6, 6),
            ],
        },
    ]
    core, cards = _build_canopy_for_masses(
        masses=masses,
        core_mat="mat_canopy_core_blossom",
        core_col=(0.62, 0.54, 0.68),
        leaf_mat_list=[("mat_foliage_blossom", 0), ("mat_foliage_emerald", 1)],
        interior_size_range=(0.42, 0.48),
        outer_size_range=(0.44, 0.56),
        crown_center_b=Vector((0.01, 0.01, 0.21)),
        crown_radius=0.56,
        max_height_m=0.56,
        min_z_clamp=0.01,
        max_z_clamp=0.56,
        seed=404,
        col_stops=sakura_pink_stops,
        cream_shift_stops=sakura_cream_stops,
        sway_base_z=0.06,
        sway_cap=0.38,
        core_scale=0.58,
        min_normal_z=-0.15,
    )
    _clamp_bush_grounded([core, cards])
    _assert_bush_contract("bush_blossom_small", core, cards, max_allowed_z=0.56)
    kit.export_glb([core, cards], "bush_blossom_small.glb", expected_min_y=0.0, min_y_tol=0.01)


def main() -> None:
    build_bush_emerald_large()
    build_bush_blossom_small()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
