"""Build smooth 48-segment circular classical Maro Bell v3 Plaza Fountain GLB (Blender 4.5 LTS).

Outputs game-client/assets/models/env/maro-bell-v3/kit/maro_v3_plaza_fountain.glb
with zero embedded textures (material slots bound in Godot to normal-mapped shaders):
  - Fountain_Stone: smooth 48-seg revolved circular stepped basin, bullnose coping rim,
    sculpted classical brackets, smoothly fluted circular pedestal, lotus upper bowl,
    4 carved spout troughs, and circular apron curb (slot 0 = mat_ashlar, slot 1 = mat_cobble)
  - Fountain_Brass: turned astrolabe armillary sphere & spout collar accents
  - WaterSurface_Main & WaterSurface_Upper: 48-seg circular water discs matching rim exactly
  - WaterJet_0..3: slender gravity-tapered parabolic water ribbons pouring from inside each spout
"""

import math
import os
import sys
import traceback
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLEAN_KIT_DIR = os.path.join(os.path.dirname(__file__), "maro_clean_kit")
sys.path.insert(0, CLEAN_KIT_DIR)

import _maro_kit_common as kit
import build_clean_fountain as ftn

OUT_PATH = os.path.join(
    REPO_ROOT,
    "game-client",
    "assets",
    "models",
    "env",
    "maro-bell-v3",
    "kit",
    "maro_v3_plaza_fountain.glb",
)

# Clean mortar-free carved limestone slab UV patch inside ashlar_limestone_albedo.png (valid at both uv_scale=1.0 and 0.85)
CLEAN_STONE_U0 = 0.10
CLEAN_STONE_U1 = 0.26
CLEAN_STONE_V0 = 0.81
CLEAN_STONE_V1 = 0.94


def _tri_wave(t: float) -> float:
    return 1.0 - abs((t % 2.0) - 1.0)


def _clean_stone_uv(u_cycles: float, v_cycles: float) -> tuple[float, float]:
    u = CLEAN_STONE_U0 + (CLEAN_STONE_U1 - CLEAN_STONE_U0) * _tri_wave(u_cycles)
    v = CLEAN_STONE_V0 + (CLEAN_STONE_V1 - CLEAN_STONE_V0) * _tri_wave(v_cycles)
    return (u, v)


def _add_lathe_profile(
    bm: bmesh.types.BMesh,
    profile_rz: list[tuple[float, float]],
    segs: int = 48,
    mat_idx: int = 0,
    close_loop: bool = False,
    vcol_fn=None,
    flute_count: int = 0,
    flute_depth: float = 0.0,
    flute_z_range: tuple[float, float] = (0.0, 0.0),
) -> None:
    tmp = bmesh.new()
    rings = []
    for r_base, z in profile_rz:
        in_flute = flute_count > 0 and flute_z_range[0] <= z <= flute_z_range[1]
        z_t = 0.0
        if in_flute and flute_z_range[1] > flute_z_range[0]:
            u = (z - flute_z_range[0]) / (flute_z_range[1] - flute_z_range[0])
            z_t = math.sin(max(0.0, min(1.0, u)) * math.pi)
        ring = []
        for s in range(segs):
            th = (2.0 * math.pi * s) / segs
            r = r_base
            if in_flute:
                r -= flute_depth * z_t * (0.5 - 0.5 * math.cos(th * flute_count))
            ring.append(tmp.verts.new((r * math.cos(th), r * math.sin(th), z)))
        rings.append(ring)

    n_rings = len(rings)
    pairs = list(range(n_rings - 1))
    if close_loop:
        pairs.append(n_rings - 1)

    col_layer = kit.ensure_vcol_layer(tmp, name="Col", default=(0.98, 0.96, 0.92, 1.0))
    uv_layer = tmp.loops.layers.uv.new("UVMap")

    cum_v = [0.0]
    for idx in range(1, n_rings):
        dr = profile_rz[idx][0] - profile_rz[idx - 1][0]
        dz = profile_rz[idx][1] - profile_rz[idx - 1][1]
        cum_v.append(cum_v[-1] + math.hypot(dr, dz))

    for ir in pairs:
        ir_next = (ir + 1) % n_rings
        r0 = rings[ir]
        r1 = rings[ir_next]
        rad_avg = max(0.25, 0.5 * (profile_rz[ir][0] + profile_rz[ir_next][0]))
        u_half_cycles = max(4, 2 * int(round((math.pi * rad_avg) * 0.95)))
        v0_c = cum_v[ir] * 1.45
        v1_c = (cum_v[ir_next] if ir_next > ir else cum_v[ir] + 0.1) * 1.45
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            u0_c = u_half_cycles * (s / float(segs))
            u1_c = u_half_cycles * ((s + 1) / float(segs))
            uvs = [
                _clean_stone_uv(u0_c, v0_c),
                _clean_stone_uv(u1_c, v0_c),
                _clean_stone_uv(u1_c, v1_c),
                _clean_stone_uv(u0_c, v1_c),
            ]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
                if vcol_fn is not None:
                    loop[col_layer] = vcol_fn(loop.vert.co)
                else:
                    loop[col_layer] = (0.98, 0.96, 0.92, 1.0)

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=True)


def _add_circular_basin_floor(bm: bmesh.types.BMesh, r_max: float = 2.24, z_floor: float = 0.09, segs: int = 48, mat_idx: int = 1) -> None:
    tmp = bmesh.new()
    uv_layer = tmp.loops.layers.uv.new("UVMap")
    col_layer = kit.ensure_vcol_layer(tmp, name="Col", default=(0.86, 0.90, 0.92, 1.0))
    radii = [0.42, 0.95, 1.48, 1.92, r_max]
    rings = []
    for rr in radii:
        ring = []
        for s in range(segs):
            th = (2.0 * math.pi * s) / segs
            ring.append(tmp.verts.new((rr * math.cos(th), rr * math.sin(th), z_floor)))
        rings.append(ring)

    for ir in range(len(rings) - 1):
        r0, r1 = rings[ir], rings[ir + 1]
        u_rep = round(max(6.0, math.pi * (radii[ir] + radii[ir + 1]) * 1.15))
        v0 = radii[ir] * 1.15
        v1 = radii[ir + 1] * 1.15
        for s in range(segs):
            sn = (s + 1) % segs
            f = tmp.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
            f.material_index = mat_idx
            f.smooth = True
            u0 = u_rep * (s / float(segs))
            u1 = u_rep * ((s + 1) / float(segs))
            for loop, uv in zip(f.loops, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]):
                loop[uv_layer].uv = uv
                rad = math.hypot(loop.vert.co.x, loop.vert.co.y)
                ao = 0.78 + 0.16 * max(0.0, min(1.0, (rad - 0.55) / 1.4))
                loop[col_layer] = (ao * 0.92, ao * 0.96, ao, 1.0)
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=True)


def _apply_box_uv(bm: bmesh.types.BMesh, scale: float = 0.72) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = _clean_stone_uv(co.x * scale * 2.2, co.y * scale * 2.2)
            elif ax >= ay:
                loop[uv_layer].uv = _clean_stone_uv(co.y * scale * 2.2, co.z * scale * 2.2)
            else:
                loop[uv_layer].uv = _clean_stone_uv(co.x * scale * 2.2, co.z * scale * 2.2)


def _add_spout_trough(bm: bmesh.types.BMesh, angle: float, mat_idx: int = 0) -> None:
    tmp = bmesh.new()
    ux, uy = math.cos(angle), math.sin(angle)
    tx, ty = -uy, ux
    # Sculpted curved stone spout channel projecting radially from upper bowl rim (r=0.86..1.16, z=1.68..1.77)
    r_steps = [0.84, 0.94, 1.05, 1.14, 1.18]
    cross_pts = [
        (-0.088, 0.055),
        (-0.082, -0.025),
        (-0.042, -0.052),
        (0.042, -0.052),
        (0.082, -0.025),
        (0.088, 0.055),
        (0.054, 0.055),
        (0.046, 0.004),
        (-0.046, 0.004),
        (-0.054, 0.055),
    ]
    rings = []
    for idx, rr in enumerate(r_steps):
        t = idx / float(len(r_steps) - 1)
        scale_w = 1.12 - 0.28 * t
        z_center = 1.745 - 0.026 * (t * t)
        ring = []
        for cx, cz in cross_pts:
            px = ux * rr + tx * (cx * scale_w)
            py = uy * rr + ty * (cx * scale_w)
            pz = z_center + cz * (1.0 - 0.14 * t)
            ring.append(tmp.verts.new((px, py, pz)))
        rings.append(ring)

    n_c = len(cross_pts)
    for ir in range(len(rings) - 1):
        r0, r1 = rings[ir], rings[ir + 1]
        for j in range(n_c):
            jn = (j + 1) % n_c
            f = tmp.faces.new([r0[j], r1[j], r1[jn], r0[jn]])
            f.smooth = True
            f.material_index = mat_idx
    tmp.faces.new(rings[-1]).smooth = False
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    kit.set_bm_vcol(tmp, (0.96, 0.94, 0.89))
    _apply_box_uv(tmp, scale=0.75)
    kit.merge_tmp_bm(bm, tmp, mat_idx=mat_idx, preserve_uv=True)


def _stone_vcol(co: Vector) -> tuple[float, float, float, float]:
    rad = math.hypot(co.x, co.y)
    z = co.z
    base = 0.98
    if z < 0.14:
        base *= 0.87
    elif 0.48 <= z <= 0.56 and rad > 2.40:
        base *= 0.90
    elif 0.58 < z < 0.74 and rad > 2.12:
        base *= 1.04
    elif 1.38 <= z <= 1.56 and rad < 0.92:
        base *= 0.90
    elif 1.76 <= z <= 1.88 and rad > 0.88:
        base *= 1.03
    if rad < 2.20 and z < 0.58:
        base *= 0.85
    if 0.56 <= z <= 1.32 and rad < 0.52:
        ang = math.atan2(co.y, co.x)
        flute_ao = 0.965 + 0.035 * (0.5 + 0.5 * math.cos(ang * 24.0))
        base *= flute_ao
    return (min(1.0, base), min(1.0, base * 0.985), min(1.0, base * 0.95), 1.0)


def _build_smooth_fountain_stone() -> bpy.types.Object:
    bm = bmesh.new()

    basin_profile = [
        (3.28, -0.04),
        (3.26, 0.00),
        (3.26, 0.112),
        (3.235, 0.136),
        (3.20, 0.142),
        (2.94, 0.145),
        (2.92, 0.220),
        (2.88, 0.246),
        (2.83, 0.254),
        (2.60, 0.258),
        (2.56, 0.295),
        (2.54, 0.325),
        (2.54, 0.520),
        (2.62, 0.560),
        (2.68, 0.595),
        (2.70, 0.655),
        (2.66, 0.705),
        (2.58, 0.725),
        (2.26, 0.725),
        (2.19, 0.700),
        (2.16, 0.655),
        (2.16, 0.580),
        (2.18, 0.090),
    ]
    _add_lathe_profile(bm, basin_profile, segs=56, mat_idx=0, vcol_fn=_stone_vcol)

    _add_circular_basin_floor(bm, r_max=2.22, z_floor=0.09, segs=48, mat_idx=1)

    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        tmp_p = bmesh.new()
        kit.add_bm_box_beveled(
            tmp_p,
            (2.57 * math.cos(ang), 2.57 * math.sin(ang), 0.405),
            (0.11, 0.15, 0.31),
            bevel=0.016,
            mat_idx=0,
            rot_euler_b=(0.0, 0.0, ang),
        )
        kit.set_bm_vcol(tmp_p, (1.01, 0.99, 0.95))
        _apply_box_uv(tmp_p, scale=0.72)
        kit.merge_tmp_bm(bm, tmp_p, mat_idx=0, preserve_uv=True)

    pedestal_profile = [
        (0.92, 0.08),
        (0.92, 0.19),
        (0.86, 0.23),
        (0.74, 0.26),
        (0.70, 0.34),
        (0.62, 0.39),
        (0.55, 0.44),
        (0.52, 0.50),
        (0.47, 0.58),
        (0.455, 0.72),
        (0.450, 0.95),
        (0.445, 1.18),
        (0.450, 1.32),
        (0.52, 1.38),
        (0.58, 1.43),
        (0.66, 1.48),
        (0.84, 1.56),
        (0.98, 1.64),
        (1.06, 1.72),
        (1.08, 1.79),
        (1.05, 1.84),
        (0.98, 1.85),
        (0.93, 1.83),
        (0.91, 1.77),
        (0.88, 1.66),
        (0.54, 1.60),
        (0.36, 1.66),
        (0.34, 1.94),
        (0.39, 2.00),
        (0.36, 2.08),
        (0.28, 2.12),
        (0.02, 2.12),
    ]
    _add_lathe_profile(
        bm,
        pedestal_profile,
        segs=96,
        mat_idx=0,
        vcol_fn=_stone_vcol,
        flute_count=24,
        flute_depth=0.007,
        flute_z_range=(0.56, 1.32),
    )

    for ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        _add_spout_trough(bm, ang, mat_idx=0)

    obj = kit.finalize_mesh_object(
        "Fountain_Stone",
        bm,
        ["mat_ashlar", "mat_cobble"],
        smooth_sharp_angle_deg=52.0,
        box_uv_scale=None,
        preserve_existing_uv=True,
    )
    wn_mod = obj.modifiers.new(name="WeightedNormal", type="WEIGHTED_NORMAL")
    wn_mod.mode = "FACE_AREA"
    wn_mod.weight = 50
    wn_mod.keep_sharp = False
    return obj


def _build_circular_water_disc(name: str, radius: float, height_z: float, rings: int = 14, segs: int = 48) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    center_v = bm.verts.new((0.0, 0.0, height_z))
    ring_verts = []
    for ir in range(1, rings + 1):
        rr = radius * (ir / float(rings))
        rv = []
        for s in range(segs):
            th = (2.0 * math.pi * s) / segs
            rv.append(bm.verts.new((rr * math.cos(th), rr * math.sin(th), height_z)))
        ring_verts.append(rv)

    for s in range(segs):
        sn = (s + 1) % segs
        f = bm.faces.new([center_v, ring_verts[0][s], ring_verts[0][sn]])
        f.smooth = True
        for loop in f.loops:
            c = loop.vert.co
            loop[uv_layer].uv = (0.5 + c.x / (2.0 * radius), 0.5 + c.y / (2.0 * radius))
            loop[col_layer] = (1.0, 1.0, 1.0, 1.0)

    for ir in range(len(ring_verts) - 1):
        r0, r1 = ring_verts[ir], ring_verts[ir + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
            f.smooth = True
            for loop in f.loops:
                c = loop.vert.co
                loop[uv_layer].uv = (0.5 + c.x / (2.0 * radius), 0.5 + c.y / (2.0 * radius))
                loop[col_layer] = (1.0, 1.0, 1.0, 1.0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit.finalize_mesh_object(
        name,
        bm,
        ["mat_water_basin"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
    )


def _build_slender_water_jet(idx: int, angle: float) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    ux, uy = math.cos(angle), math.sin(angle)
    tx, ty = -uy, ux
    steps = 28
    rad_segs = 14
    r_start = 1.08
    r_end = 1.56
    z_start = 1.752
    z_end = 0.50

    rings = []
    centers = []
    for i in range(steps + 1):
        s = i / float(steps)
        rr = r_start + (r_end - r_start) * (s * (1.22 - 0.22 * s))
        zz = z_start + 0.025 * s - (z_start - z_end + 0.025) * (s * s)
        centers.append(Vector((ux * rr, uy * rr, zz)))

    for i in range(steps + 1):
        s = i / float(steps)
        c = centers[i]
        if i == 0:
            tang = (centers[1] - centers[0]).normalized()
        elif i == steps:
            tang = (centers[-1] - centers[-2]).normalized()
        else:
            tang = (centers[i + 1] - centers[i - 1]).normalized()
        side = Vector((tx, ty, 0.0)).normalized()
        up_n = side.cross(tang).normalized()

        # Slender ribbon at spout (0.022m) -> stretches slightly thinner mid-arc (0.017m) -> aerated misty flare at impact (0.046m)
        rad_side = 0.024 * (1.0 - 0.22 * math.sin(s * math.pi)) + 0.026 * (s ** 3.2)
        rad_up = 0.018 * (1.0 - 0.15 * math.sin(s * math.pi)) + 0.024 * (s ** 3.2)
        ring = []
        for j in range(rad_segs + 1):
            th = (2.0 * math.pi * j) / rad_segs
            pt = c + side * (rad_side * math.cos(th)) + up_n * (rad_up * math.sin(th))
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(steps):
        r0, r1 = rings[i], rings[i + 1]
        v0 = 1.0 - (i / float(steps))
        v1 = 1.0 - ((i + 1) / float(steps))
        for j in range(rad_segs):
            u0 = j / float(rad_segs)
            u1 = (j + 1) / float(rad_segs)
            f = bm.faces.new([r0[j], r1[j], r1[j + 1], r0[j + 1]])
            f.smooth = True
            for loop, uv in zip(f.loops, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]):
                loop[uv_layer].uv = uv
                loop[col_layer] = (1.0, 1.0, 1.0, 1.0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit.finalize_mesh_object(
        f"WaterJet_{idx}",
        bm,
        ["mat_water_jet"],
        smooth_sharp_angle_deg=None,
        box_uv_scale=None,
        preserve_existing_uv=True,
    )


def _add_rosette_collar(bm: bmesh.types.BMesh, center_b: Vector, normal_b: Vector, radius: float, depth: float, petals: int = 12) -> None:
    pts = []
    n_pts = petals * 2
    for i in range(n_pts):
        r = radius if (i % 2 == 0) else radius * 0.62
        ang = (2.0 * math.pi * i) / n_pts
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    z_up = normal_b.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_up.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_up).normalized()
    y_ax = z_up.cross(x_ax).normalized()
    rot = Matrix((x_ax, y_ax, z_up)).transposed().to_4x4()
    kit.add_bm_prism_extrude(bm, pts, -depth * 0.5, depth * 0.5, bevel=0.005, mat_idx=0, rot_matrix=rot, translate_b=center_b)


def _enrich_and_seat_brass(brass_obj: bpy.types.Object, target_base_z: float = 2.09) -> None:
    bm = bmesh.new()
    bm.from_mesh(brass_obj.data)
    del_faces = [f for f in bm.faces if f.calc_center_median().z < 2.06]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    loose_verts = [v for v in bm.verts if not v.link_faces]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    dz = 0.0
    if bm.verts:
        min_z = min(v.co.z for v in bm.verts)
        dz = target_base_z - min_z
        for v in bm.verts:
            v.co.z += dz

    astro_c = Vector((0.0, 0.0, 3.36 + dz))
    add_bm = bmesh.new()

    collar_specs = [
        (0.525, 0.530, 0.460, 0.022, 0.006, 24),
        (0.562, 0.505, 0.455, 0.012, 0.004, 24),
        (1.345, 0.520, 0.445, 0.022, 0.006, 24),
        (1.382, 0.555, 0.485, 0.013, 0.004, 24),
        (1.848, 1.062, 0.972, 0.016, 0.005, 32),
        (2.115, 0.312, 0.220, 0.024, 0.006, 20),
    ]
    for z_c, r_o, r_i, ht, bv, segs in collar_specs:
        kit.add_bm_ring_beveled(add_bm, r_o, r_i, ht, bevel=bv, segments=segs, center_b=(0.0, 0.0, z_c), mat_idx=0)

    for ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        nrm = Vector((math.cos(ang), math.sin(ang), 0.0))
        rot_sp = Matrix((Vector((-nrm.y, nrm.x, 0.0)), Vector((0.0, 0.0, 1.0)), nrm)).transposed().to_4x4()
        _add_rosette_collar(add_bm, nrm * 1.04 + Vector((0.0, 0.0, 1.732)), nrm, radius=0.118, depth=0.032, petals=8)
        kit.add_bm_ring_beveled(
            add_bm, outer_r=0.088, inner_r=0.056, half_t=0.022, bevel=0.006,
            segments=14, center_b=nrm * 1.13 + Vector((0.0, 0.0, 1.724)), rot_matrix=rot_sp, mat_idx=0,
        )
        bracket_pts = [
            nrm * 0.88 + Vector((0.0, 0.0, 1.58)),
            nrm * 0.99 + Vector((0.0, 0.0, 1.63)),
            nrm * 1.10 + Vector((0.0, 0.0, 1.69)),
        ]
        kit.add_bm_tube(add_bm, bracket_pts, [0.028, 0.022, 0.018], segments=8, mat_idx=0, smooth=True)

    for s_z in (-0.036, 0.036):
        kit.add_bm_ring_beveled(
            add_bm, outer_r=1.202, inner_r=1.158, half_t=0.014, bevel=0.004,
            segments=32, center_b=astro_c + Vector((0.0, 0.0, s_z)), mat_idx=0,
        )
    for ang in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
        nrm = Vector((math.cos(ang), math.sin(ang), 0.0))
        stud_p = astro_c + nrm * 1.21
        kit.add_bm_tube(add_bm, [stud_p, stud_p + nrm * 0.09], [0.028, 0.006], segments=6, mat_idx=0, smooth=False)

    fin_z0 = 4.38 + dz
    kit.add_bm_ring_beveled(add_bm, 0.132, 0.068, 0.020, bevel=0.006, segments=16, center_b=Vector((0.0, 0.0, fin_z0 + 0.04)), mat_idx=0)
    kit.add_bm_ring_beveled(add_bm, 0.105, 0.050, 0.016, bevel=0.005, segments=16, center_b=Vector((0.0, 0.0, fin_z0 + 0.11)), mat_idx=0)
    kit.add_bm_ring_beveled(
        add_bm, outer_r=0.165, inner_r=0.132, half_t=0.014, bevel=0.004,
        segments=20, center_b=Vector((0.0, 0.0, fin_z0 + 0.24)),
        rot_matrix=Matrix.Rotation(math.radians(90.0), 4, "X"), mat_idx=0,
    )

    bmesh.ops.recalc_face_normals(add_bm, faces=add_bm.faces)
    ngons = [f for f in add_bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(add_bm, faces=ngons)
    kit.apply_world_box_uv(add_bm, scale_m=1.0)
    add_sharp = [
        e
        for e in add_bm.edges
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(38.0)
    ]
    if add_sharp:
        bmesh.ops.split_edges(add_bm, edges=add_sharp)

    kit.merge_tmp_bm(bm, add_bm, mat_idx=0, preserve_uv=True)

    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(0.98, 0.90, 0.68, 1.0))
    bm.normal_update()
    for f in bm.faces:
        for loop in f.loops:
            v = loop.vert
            co = v.co
            up_lift = max(0.0, v.normal.z)
            z_t = max(0.0, min(1.0, (co.z - 0.50) / 4.20))
            r_t = max(0.0, min(1.0, math.hypot(co.x, co.y) / 1.20))
            sheen = 0.84 + 0.10 * z_t + 0.04 * up_lift + 0.02 * r_t
            loop[col_layer] = (
                min(1.0, sheen * 1.02),
                min(1.0, sheen * 0.95 + 0.02 * up_lift),
                max(0.58, sheen * 0.78 + 0.04 * up_lift),
                1.0,
            )

    bm.to_mesh(brass_obj.data)
    bm.free()
    if "Col" in brass_obj.data.color_attributes:
        col_attr = brass_obj.data.color_attributes["Col"]
        brass_obj.data.color_attributes.active_color = col_attr
        if hasattr(brass_obj.data.color_attributes, "render_color_index"):
            brass_obj.data.color_attributes.render_color_index = list(brass_obj.data.color_attributes).index(col_attr)
    brass_obj.data.update()


def main() -> None:
    kit.reset_scene()
    brass = ftn._build_fountain_brass()
    _enrich_and_seat_brass(brass, target_base_z=2.09)
    objs = [
        _build_smooth_fountain_stone(),
        brass,
        _build_circular_water_disc("WaterSurface_Main", radius=2.19, height_z=0.58, rings=14, segs=48),
        _build_circular_water_disc("WaterSurface_Upper", radius=0.92, height_z=1.77, rings=6, segs=36),
    ]
    for idx, ang in enumerate((0.0, math.pi * 0.5, math.pi, math.pi * 1.5)):
        objs.append(_build_slender_water_jet(idx, ang))

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=OUT_PATH,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_tangents=False,
        export_texcoords=True,
        export_attributes=True,
        export_vertex_color="ACTIVE",
        export_materials="EXPORT",
        export_image_format="NONE",
    )
    print(f"[FountainV3] Exported smooth circular fountain {OUT_PATH} ({os.path.getsize(OUT_PATH) / 1024:.1f} KB)")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
