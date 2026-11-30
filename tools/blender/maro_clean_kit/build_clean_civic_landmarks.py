"""Stage 2 Layer 2B: Build Hero Civic Landmarks (Blender 4.5.11 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - maro_guild_hall_body.glb        (9.20m W x 6.80m D x 5.00m H stepped civic hall, min_y=0.000m, walk-in +Z 2.56m arch door)
  - maro_guild_hall_roof.glb        (aligned at (0,0,0), y=3.52..16.80m, stepped wings, rose gable window, royal-slate cupola & gold spire)
  - maro_bell_sanctuary_arch.glb    (12.20m W x 6.00m D x 26.20m H, min_y=0.000m, stepped buttresses, 3D niches, arched belfry + bronze bell)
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
    bevel: float = 0.014,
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
    p0_b = kit.g2b(p0_g.x, p0_g.y, p0_g.z)
    p1_b = kit.g2b(p1_g.x, p1_g.y, p1_g.z)
    kit.add_bm_tube(
        bm, [p0_b, p1_b], [radius, radius],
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


def _add_disc_glazing_pane(
    bm: bmesh.types.BMesh,
    center_g: Vector,
    radius: float,
    thickness: float,
    facing_dir_g: Vector,
    mat_idx: int,
    segments: int = 16,
) -> None:
    n_g = facing_dir_g.normalized()
    t_g = Vector((-n_g.z, 0.0, n_g.x)).normalized()
    n_b = kit.g2b(n_g.x, 0.0, n_g.z).normalized()
    t_b = kit.g2b(t_g.x, 0.0, t_g.z).normalized()
    u_b = Vector((0.0, 0.0, 1.0))
    tmp = bmesh.new()
    uv_layer = tmp.loops.layers.uv.new("UVMap")
    pts = [(radius * math.cos(2.0 * math.pi * i / segments), radius * math.sin(2.0 * math.pi * i / segments)) for i in range(segments)]
    c_b = kit.g2b(center_g.x, center_g.y, center_g.z)
    for sign in (-1.0, 1.0):
        off = n_b * (sign * thickness * 0.5)
        vs = [tmp.verts.new(c_b + off + t_b * px + u_b * pz) for px, pz in pts]
        f = tmp.faces.new(vs if sign > 0 else list(reversed(vs)))
        for loop in f.loops:
            rel = loop.vert.co - c_b
            u = (rel.dot(t_b) / max(2.0 * radius, 1e-4)) + 0.5
            v = (rel.dot(u_b) / max(2.0 * radius, 1e-4)) + 0.5
            loop[uv_layer].uv = (u, v)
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
) -> None:
    uv0_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    uv2_layer = bm.loops.layers.uv.get("UV2") or bm.loops.layers.uv.new("UV2")
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    u_n = ax_u.normalized()
    v_n = ax_v.normalized()
    hw = width * 0.5
    hh = height * 0.5
    rgba = (vcol_rgb[0], vcol_rgb[1], vcol_rgb[2], 1.0)

    corners = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    verts = [bm.verts.new(center_b + u_n * (cx * hw) + v_n * (cy * hh) + card_nrm.normalized() * (cup_depth * 0.2)) for cx, cy in corners]
    f = bm.faces.new(verts)
    f.material_index = mat_idx
    f.smooth = True
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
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
    bevel: float = 0.016,
    scale_u: float = 1.6,
    scale_v: float = 1.6,
    vcol_rgb: tuple[float, float, float] | None = None,
) -> None:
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
    tmp = bmesh.new()
    n_arc = 4
    pts_arc = []
    for i in range(n_arc + 1):
        ang = math.pi * i / float(n_arc)
        pts_arc.append((radius * math.cos(ang), height * math.sin(ang)))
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


def _bake_metal_sheen_vcol(bm: bmesh.types.BMesh, metal_mats: set[int]) -> None:
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    for f in bm.faces:
        if f.material_index in metal_mats:
            for loop in f.loops:
                c = loop[col_layer]
                n = loop.vert.normal
                sheen = 0.88 + 0.14 * max(0.0, n.z) + 0.08 * max(0.0, abs(n.x) - 0.3)
                loop[col_layer] = (
                    min(1.0, max(0.76, c[0] * sheen)),
                    min(1.0, max(0.76, c[1] * sheen)),
                    min(1.0, max(0.74, c[2] * sheen)),
                    c[3],
                )


def _clamp_emission_for_gltf(obj: bpy.types.Object) -> None:
    for mat in obj.data.materials:
        if mat and mat.use_nodes:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Emission Strength" in bsdf.inputs and bsdf.inputs["Emission Strength"].default_value > 1.0:
                bsdf.inputs["Emission Strength"].default_value = 1.0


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
    shutter_w: float = 0.34,
    recess_n: float = -0.24,
    max_out_n: float = 0.075,
    seed: int = 0,
) -> None:
    n_g = facing_dir_g.normalized()
    t_g = Vector((-n_g.z, 0.0, n_g.x)).normalized()
    n_b = kit.g2b(n_g.x, 0.0, n_g.z).normalized()
    t_b = kit.g2b(t_g.x, 0.0, t_g.z).normalized()
    u_b = Vector((0.0, 0.0, 1.0))
    rot_mat = Matrix((t_b, n_b, u_b)).transposed().to_4x4()
    rot_eul = rot_mat.to_euler("XYZ")

    def place_local(
        lu: float, ln: float, lz: float, su: float, sn: float, sz: float, bev: float, mat_k: str,
        local_yaw_z: float = 0.0, pivot_lu: float | None = None, pivot_ln: float | None = None,
        vcol_rgb: tuple[float, float, float] | None = None,
    ) -> None:
        if abs(local_yaw_z) > 1e-5 and pivot_lu is not None and pivot_ln is not None:
            du = lu - pivot_lu
            dn = ln - pivot_ln
            cy, sy = math.cos(local_yaw_z), math.sin(local_yaw_z)
            ru = pivot_lu + du * cy - dn * sy
            rn = pivot_ln + du * sy + dn * cy
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * ru + n_b * rn + u_b * lz
            eul = (rot_mat @ Matrix.Rotation(local_yaw_z, 4, "Z")).to_euler("XYZ")
        else:
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lu + n_b * ln + u_b * lz
            eul = rot_eul
        kit.add_bm_box_beveled(bm, pos_b, (su, sn, sz), bevel=bev, mat_idx=mats[mat_k], rot_euler_b=tuple(eul), vcol_rgb=vcol_rgb)

    h = y1 - y0
    ym = 0.5 * (y0 + y1)
    sill_n = min(0.03, max_out_n - 0.02)

    place_local(0.0, sill_n, y0 - 0.05, width + 0.24, 0.22, 0.11, 0.015, "ashlar", vcol_rgb=(0.98, 0.96, 0.92))
    place_local(0.0, sill_n - 0.01, y1 + 0.06, width + 0.24, 0.22, 0.12, 0.014, "oak")
    jamb_d = abs(recess_n) + 0.06
    jamb_c = 0.5 * (recess_n + 0.04)
    for sx in (-1.0, 1.0):
        place_local(sx * (width * 0.5 - 0.045), jamb_c, ym, 0.09, jamb_d, h, 0.0, "oak")

    mullion_n = recess_n + 0.035
    place_local(0.0, mullion_n, ym, 0.038, 0.044, h - 0.06, 0.0, "oak")
    for tz in (y0 + h * 0.34, y0 + h * 0.67):
        place_local(0.0, mullion_n, tz, width - 0.08, 0.042, 0.038, 0.0, "oak")

    pane_center_b = kit.g2b(center_g.x, 0.0, center_g.z) + n_b * recess_n + u_b * ym
    _add_planar_glazing_pane(bm, pane_center_b, t_b, u_b, n_b, width - 0.12, h - 0.08, 0.03, mats["glow"])

    if with_shutters:
        sh_h = h - 0.04
        for sx in (-1.0, 1.0):
            hinge_u = sx * (width * 0.5 + 0.03)
            hinge_n = 0.025
            yaw_rad = sx * math.radians(6.0)
            su_c = sx * (width * 0.5 + shutter_w * 0.5 + 0.035)
            place_local(su_c, hinge_n, ym, shutter_w, 0.045, sh_h, 0.008, "oak", yaw_rad, hinge_u, hinge_n, vcol_rgb=(0.90, 0.88, 0.85))
            if "iron" in mats:
                for hz in (y0 + sh_h * 0.24, y0 + sh_h * 0.76):
                    place_local(su_c - sx * (shutter_w * 0.20), hinge_n + 0.025, hz, shutter_w * 0.52, 0.012, 0.028, 0.0, "iron", yaw_rad, hinge_u, hinge_n)

    if with_flower_box and "ivy" in mats and "blossom" in mats:
        box_w = width + 0.04
        box_n = min(0.04, max_out_n - 0.05)
        place_local(0.0, box_n, y0 - 0.20, box_w, 0.10, 0.16, 0.008, "oak")
        for k in range(3):
            lx = (k - 1) * (box_w * 0.30)
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lx + n_b * (box_n + 0.03) + u_b * (y0 - 0.09)
            card_n = (n_b * 0.7 + u_b * 0.7).normalized()
            ax_u = t_b
            ax_v = card_n.cross(ax_u).normalized()
            _add_foliage_card(bm, pos_b, ax_u, ax_v, card_n, 0.26, 0.22, 0.02, mats["ivy"], 0.15, 0.4, (0.78, 0.90, 0.68))
        for k in range(2):
            lx = (k - 0.5) * (box_w * 0.34)
            pos_b = kit.g2b(center_g.x, 0.0, center_g.z) + t_b * lx + n_b * (box_n + 0.03) + u_b * (y0 - 0.04)
            card_n = (n_b * 0.55 + u_b * 0.83).normalized()
            ax_u = t_b
            ax_v = card_n.cross(ax_u).normalized()
            _add_foliage_card(bm, pos_b, ax_u, ax_v, card_n, 0.22, 0.20, 0.02, mats["blossom"], 0.18, 0.45, (1.0, 0.88 + 0.06 * k, 0.92))


# ==============================================================================
# 1. ADVENTURER'S GUILD HALL (BROAD STEPPED MULTI-BAY BODY + SEPARATE CUTAWAY ROOF)
#    Envelope: hx=4.95, hz=3.25 (9.90m W x 6.50m D), Central Hall WALL_TOP=5.40m, Wings=4.05m (wingZ=2.95)
#    Broad 40.2deg transverse + 44.6deg cross-gable roof, forward octagonal cupola & gold spire (15.85m)
# ==============================================================================
def build_guild_hall_body() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = [
        "mat_plaster",          # 0
        "mat_stone_plinth",     # 1
        "mat_ashlar",           # 2
        "mat_oak_timber",       # 3
        "mat_brass",            # 4
        "mat_wrought_iron",     # 5
        "mat_window_glow",      # 6
        "mat_plaza_flagstone",  # 7
        "mat_ember_flame",      # 8
        "mat_fabric_cream",     # 9
        "mat_maro_banner",      # 10
        "mat_ivy",              # 11
        "mat_foliage_blossom",  # 12
        "mat_fabric_red",       # 13
        "mat_guild_runner_royal",  # 14
    ]
    mats = {
        "plaster": 0, "plinth": 1, "ashlar": 2, "oak": 3, "brass": 4,
        "iron": 5, "glow": 6, "floor": 7, "ember": 8, "cream": 9,
        "banner": 10, "ivy": 11, "blossom": 12, "red": 13, "runner": 14,
    }

    W_HALF = 4.95
    D_HALF = 3.25
    CEN_X = 3.00          # Central 2-story hall: x in [-3.00, +3.00], y=0..5.40m
    WING_Z = 2.95         # Flanking 2-story-reading side bays: |x| in [3.00, 4.95], z in [-2.95, +2.95], y=0..4.05m
    WALL_IN_X = 4.55
    WALL_OUT_Z = 3.25
    WALL_IN_Z = 2.85
    WING_IN_Z = 2.55
    PLINTH_H = 1.18
    WALL_TOP = 5.40
    WING_TOP = 4.05

    # Grand recessed arched entrance: 2.56m wide x 2.78m tall, behind projecting stone portico
    DOOR_HALF_W = 1.28
    DOOR_SPRING_Y = 1.50
    DOOR_ARCH_OUT = DOOR_HALF_W + 0.26  # 1.54

    # 1. Interior flagstone floor + royal sapphire-blue & gold woven central runner rug + portico flagstone apron
    _box_g(bm, -CEN_X - 0.04, CEN_X + 0.04, 0.00, 0.06, -WALL_IN_Z - 0.04, WALL_IN_Z + 0.14, bevel=0.0, mat_idx=mats["floor"], vcol_rgb=(0.98, 0.96, 0.92))
    for sx in (-1.0, 1.0):
        fx0, fx1 = (sx * CEN_X, sx * (WALL_IN_X + 0.04)) if sx > 0 else (sx * (WALL_IN_X + 0.04), sx * CEN_X)
        _box_g(bm, fx0, fx1, 0.00, 0.06, -WING_IN_Z - 0.04, WING_IN_Z + 0.04, bevel=0.0, mat_idx=mats["floor"], vcol_rgb=(0.98, 0.96, 0.92))
    _box_g(bm, -1.16, 1.16, 0.060, 0.068, -1.85, WALL_IN_Z + 0.05, bevel=0.0, mat_idx=mats["runner"], vcol_rgb=(0.98, 0.96, 0.94))
    for rx in (-1.04, 1.04):
        _box_g(bm, rx - 0.09, rx + 0.09, 0.062, 0.070, -1.83, WALL_IN_Z + 0.03, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.96, 0.80, 0.36))
    # Walkable threshold flagstone apron (z <= 3.95m -> world Z <= -13.75m, clears PlazaDisc_Main!)
    _box_g(bm, -1.45, 1.45, 0.00, 0.045, WALL_IN_Z, 3.95, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.97, 0.95, 0.92))

    # 2. Front Wall (+Z) of Central Hall (|x| <= 3.00, y=0..5.40m)
    for sx in (-1.0, 1.0):
        wx0, wx1 = (sx * DOOR_ARCH_OUT, sx * CEN_X) if sx > 0 else (sx * CEN_X, sx * DOOR_ARCH_OUT)
        _box_g(bm, wx0, wx1, 0.00, 1.08, WALL_IN_Z, WALL_OUT_Z, bevel=0.010, mat_idx=mats["plinth"], vcol_rgb=(0.96, 0.94, 0.91))
        _box_g(bm, wx0 - sx * 0.02, wx1 + sx * 0.02, 1.08, PLINTH_H, WALL_IN_Z, WALL_OUT_Z + 0.04, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))
        # Split around front windows at |x| in [1.88..2.60], y in [1.42..2.74]
        b0, b1 = (sx * DOOR_ARCH_OUT, sx * 1.88) if sx > 0 else (sx * 1.88, sx * DOOR_ARCH_OUT)
        win0, win1 = (sx * 1.88, sx * 2.60) if sx > 0 else (sx * 2.60, sx * 1.88)
        o0, o1 = (sx * 2.60, sx * CEN_X) if sx > 0 else (sx * CEN_X, sx * 2.60)
        _box_g(bm, b0, b1, PLINTH_H, WALL_TOP, WALL_IN_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))
        _box_g(bm, o0, o1, PLINTH_H, WALL_TOP, WALL_IN_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))
        _box_g(bm, win0, win1, PLINTH_H, 1.42, WALL_IN_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
        _box_g(bm, win0, win1, 2.74, WALL_TOP, WALL_IN_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))

    # Recessed stone voussoir arch behind portico (z = 2.85..3.35)
    arch_z0, arch_z1 = WALL_IN_Z, WALL_OUT_Z + 0.10
    for sx in (-1.0, 1.0):
        jx0, jx1 = (sx * DOOR_HALF_W, sx * DOOR_ARCH_OUT) if sx > 0 else (sx * DOOR_ARCH_OUT, sx * DOOR_HALF_W)
        _box_g(bm, jx0, jx1, 0.00, DOOR_SPRING_Y, arch_z0, arch_z1, bevel=0.012, mat_idx=mats["plinth"], vcol_rgb=(0.96, 0.94, 0.91))

    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    for k in range(13):
        a0 = math.pi * k / 13.0
        a1 = math.pi * (k + 1) / 13.0
        is_key = (k == 6)
        r_ext = DOOR_ARCH_OUT + (0.08 if is_key else 0.0)
        z_ext = arch_z1 + (0.03 if is_key else 0.0)
        pts_2d = [
            (DOOR_HALF_W * math.cos(a0), DOOR_SPRING_Y + DOOR_HALF_W * math.sin(a0)),
            (r_ext * math.cos(a0), DOOR_SPRING_Y + r_ext * math.sin(a0)),
            (r_ext * math.cos(a1), DOOR_SPRING_Y + r_ext * math.sin(a1)),
            (DOOR_HALF_W * math.cos(a1), DOOR_SPRING_Y + DOOR_HALF_W * math.sin(a1)),
        ]
        vt = 0.92 + 0.08 * _hash01(k, 17)
        kit.add_bm_prism_extrude(bm, pts_2d, arch_z0, z_ext, bevel=0.008, mat_idx=mats["ashlar"], rot_matrix=rot_xz, vcol_rgb=(vt, vt * 0.98, vt * 0.95))

    arch_top_y = DOOR_SPRING_Y + DOOR_ARCH_OUT
    _box_g(bm, -DOOR_ARCH_OUT, DOOR_ARCH_OUT, arch_top_y, WALL_TOP, WALL_IN_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
    r_sp = DOOR_ARCH_OUT - 0.02
    for sx in (-1.0, 1.0):
        pts_sp = [(sx * DOOR_ARCH_OUT, DOOR_SPRING_Y), (sx * DOOR_ARCH_OUT, arch_top_y), (0.0, arch_top_y)]
        for deg in (75.0, 60.0, 45.0, 30.0, 15.0):
            rad = math.radians(deg)
            pts_sp.append((sx * r_sp * math.cos(rad), DOOR_SPRING_Y + r_sp * math.sin(rad)))
        if sx < 0:
            pts_sp = list(reversed(pts_sp))
        kit.add_bm_prism_extrude(bm, pts_sp, WALL_IN_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=(0.98, 0.96, 0.93))

    # Wide Projecting Stone Portico Columns & Entablature (|x| <= 2.12m, z <= 3.94m -> clears |x|<=1.25 aisle & PlazaDisc!)
    for sx in (-1.0, 1.0):
        px = sx * 1.76
        pz = 3.68
        _box_g(bm, px - 0.25, px + 0.25, 0.00, 0.72, pz - 0.25, pz + 0.25, bevel=0.012, mat_idx=mats["plinth"], vcol_rgb=(0.96, 0.94, 0.91))
        kit.add_bm_lathe(bm, [(0.26, 0.72), (0.20, 0.80), (0.19, 3.40), (0.29, 3.56), (0.31, 3.68)], segments=8, phase_offset=math.radians(22.5), center_b=kit.g2b(px, 0.0, pz), mat_idx=mats["ashlar"], smooth=False)
    _box_g(bm, -2.12, 2.12, 3.68, 4.08, WALL_OUT_Z - 0.04, 3.94, bevel=0.014, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))
    _box_g(bm, -2.15, 2.15, 3.98, 4.12, WALL_OUT_Z - 0.04, 3.96, bevel=0.010, mat_idx=mats["ashlar"], vcol_rgb=(0.99, 0.97, 0.94))

    # 3. Back Wall (-Z) of Central Hall (|x| <= 3.00, y=0..5.40m) + Upper Clerestory Side Walls
    _box_g(bm, -CEN_X, CEN_X, 0.00, 1.08, -WALL_OUT_Z, -WALL_IN_Z, bevel=0.010, mat_idx=mats["plinth"], vcol_rgb=(0.95, 0.93, 0.90))
    _box_g(bm, -CEN_X - 0.02, CEN_X + 0.02, 1.08, PLINTH_H, -WALL_OUT_Z - 0.04, -WALL_IN_Z, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.97, 0.95, 0.92))
    _box_g(bm, -CEN_X, CEN_X, PLINTH_H, WALL_TOP, -WALL_OUT_Z, -WALL_IN_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
    for sx in (-1.0, 1.0):
        cx0, cx1 = (sx * 2.72, sx * CEN_X) if sx > 0 else (sx * CEN_X, sx * 2.72)
        _box_g(bm, cx0, cx1, WING_TOP - 0.10, WALL_TOP, -WALL_OUT_Z, WALL_OUT_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
        _box_g(bm, cx0 - sx * 0.04, cx1 + sx * 0.04, WALL_TOP - 0.22, WALL_TOP, -WALL_OUT_Z - 0.04, WALL_OUT_Z + 0.04, bevel=0.010, mat_idx=mats["oak"])

    # 4. 2-Story-Reading Flanking Side Bays (|x| in [3.00, 4.95], z in [-2.95, +2.95], y=0..4.05m)
    for sx in (-1.0, 1.0):
        wx0, wx1 = (sx * (CEN_X - 0.15), sx * W_HALF) if sx > 0 else (sx * W_HALF, sx * (CEN_X - 0.15))
        for sz in (-1.0, 1.0):
            wz0, wz1 = (sz * WING_IN_Z, sz * WING_Z) if sz > 0 else (sz * WING_Z, sz * WING_IN_Z)
            _box_g(bm, wx0, wx1, 0.00, 1.08, wz0, wz1, bevel=0.010, mat_idx=mats["plinth"], vcol_rgb=(0.96, 0.94, 0.91))
            _box_g(bm, wx0, wx1, 1.08, PLINTH_H, wz0 - (0.04 if sz < 0 else 0.0), wz1 + (0.04 if sz > 0 else 0.0), bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))
            if sz > 0:
                # Split around front wing window at |x| in [3.46..4.46], y in [1.42..2.74]
                a0, a1 = (sx * (CEN_X - 0.15), sx * 3.46) if sx > 0 else (sx * 3.46, sx * (CEN_X - 0.15))
                w0, w1 = (sx * 3.46, sx * 4.46) if sx > 0 else (sx * 4.46, sx * 3.46)
                b0, b1 = (sx * 4.46, sx * W_HALF) if sx > 0 else (sx * W_HALF, sx * 4.46)
                _box_g(bm, a0, a1, PLINTH_H, WING_TOP, wz0, wz1, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
                _box_g(bm, b0, b1, PLINTH_H, WING_TOP, wz0, wz1, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
                _box_g(bm, w0, w1, PLINTH_H, 1.42, wz0, wz1, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
                _box_g(bm, w0, w1, 2.74, WING_TOP, wz0, wz1, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
            else:
                _box_g(bm, wx0, wx1, PLINTH_H, WING_TOP, wz0, wz1, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.98, 0.96, 0.93))
            _box_g(bm, wx0, wx1, WING_TOP - 0.18, WING_TOP, wz0 - sz * 0.03, wz1 + sz * 0.03, bevel=0.010, mat_idx=mats["oak"])

        # Outer side wall (|x| in [4.55..4.95], z in [-2.95..+2.95], split around z in [-0.78..+0.78], y in [1.42..3.05])
        ox0, ox1 = (sx * WALL_IN_X, sx * W_HALF) if sx > 0 else (sx * W_HALF, sx * WALL_IN_X)
        _box_g(bm, ox0, ox1, 0.00, 1.08, -WING_Z, WING_Z, bevel=0.010, mat_idx=mats["plinth"], vcol_rgb=(0.96, 0.94, 0.91))
        _box_g(bm, ox0 - (0.04 if sx < 0 else 0.0), ox1 + (0.04 if sx > 0 else 0.0), 1.08, PLINTH_H, -WING_Z - 0.03, WING_Z + 0.03, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))
        _box_g(bm, ox0, ox1, PLINTH_H, WING_TOP, -WING_Z, -0.78, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
        _box_g(bm, ox0, ox1, PLINTH_H, WING_TOP, 0.78, WING_Z, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
        _box_g(bm, ox0, ox1, 3.05, WING_TOP, -0.78, 0.78, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
        _box_g(bm, ox0, ox1, PLINTH_H, 1.42, -0.78, 0.78, bevel=0.0, mat_idx=mats["plaster"], vcol_rgb=(0.97, 0.95, 0.92))
        _box_g(bm, ox0 - sx * 0.04, ox1 + sx * 0.04, WING_TOP - 0.18, WING_TOP, -WING_Z - 0.04, WING_Z + 0.04, bevel=0.010, mat_idx=mats["oak"])

    # 5. Clean Quoins on Plinth + Corner Oak Posts Starting Strictly at y = PLINTH_H (1.18m!) — ZERO vertical plinth stripes!
    for cx in (-CEN_X + 0.04, CEN_X - 0.04):
        for cz in (-WALL_OUT_Z + 0.04, WALL_OUT_Z - 0.04):
            _box_g(bm, cx - 0.13, cx + 0.13, PLINTH_H, WALL_TOP, cz - 0.13, cz + 0.13, bevel=0.012, mat_idx=mats["oak"])
            for qi in range(5):
                qy0 = 0.04 + qi * 0.21
                qw = 0.16 if qi % 2 == 0 else 0.19
                _box_g(bm, cx - qw, cx + qw, qy0, qy0 + 0.19, cz - qw, cz + qw, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))
    for cx in (-W_HALF + 0.05, W_HALF - 0.05):
        for cz in (-WING_Z + 0.05, WING_Z - 0.05):
            _box_g(bm, cx - 0.11, cx + 0.11, PLINTH_H, WING_TOP, cz - 0.11, cz + 0.11, bevel=0.010, mat_idx=mats["oak"])
            for qi in range(5):
                qy0 = 0.04 + qi * 0.21
                qw = 0.15 if qi % 2 == 0 else 0.18
                _box_g(bm, cx - qw, cx + qw, qy0, qy0 + 0.19, cz - qw, cz + qw, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))

    # Horizontal belt beams & half-timber framing (all >= PLINTH_H!)
    _box_g(bm, -CEN_X - 0.05, CEN_X + 0.05, 3.60, 3.80, WALL_OUT_Z - 0.04, WALL_OUT_Z + 0.07, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -CEN_X - 0.05, CEN_X + 0.05, 5.18, WALL_TOP, WALL_OUT_Z - 0.04, WALL_OUT_Z + 0.07, bevel=0.012, mat_idx=mats["oak"])
    _box_g(bm, -CEN_X - 0.05, CEN_X + 0.05, 3.60, 3.80, -WALL_OUT_Z - 0.07, -WALL_OUT_Z + 0.04, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, -CEN_X - 0.05, CEN_X + 0.05, 5.18, WALL_TOP, -WALL_OUT_Z - 0.07, -WALL_OUT_Z + 0.04, bevel=0.012, mat_idx=mats["oak"])
    for sx in (-1.0, 1.0):
        _box_g(bm, sx * 1.78 - 0.06, sx * 1.78 + 0.06, PLINTH_H, WALL_TOP, WALL_OUT_Z - 0.03, WALL_OUT_Z + 0.06, bevel=0.010, mat_idx=mats["oak"])
        _box_g(bm, sx * 2.86 - 0.06, sx * 2.86 + 0.06, PLINTH_H, WALL_TOP, WALL_OUT_Z - 0.03, WALL_OUT_Z + 0.06, bevel=0.010, mat_idx=mats["oak"])
        _beam_g(bm, Vector((sx * 1.80, 3.80, WALL_OUT_Z + 0.02)), Vector((sx * 2.82, 5.16, WALL_OUT_Z + 0.02)), 0.055, mats["oak"])
        _box_g(bm, sx * 3.36 - 0.055, sx * 3.36 + 0.055, PLINTH_H, WING_TOP, WING_Z - 0.03, WING_Z + 0.05, bevel=0.008, mat_idx=mats["oak"])
        _box_g(bm, sx * 4.56 - 0.055, sx * 4.56 + 0.055, PLINTH_H, WING_TOP, WING_Z - 0.03, WING_Z + 0.05, bevel=0.008, mat_idx=mats["oak"])
        for pz in (-1.75, -0.88, 0.88, 1.75):
            _box_g(bm, sx * W_HALF - 0.06, sx * W_HALF + 0.06, PLINTH_H, WING_TOP, pz - 0.06, pz + 0.06, bevel=0.010, mat_idx=mats["oak"])

    # Windows on Central Hall (+Z) & Side Bays (front + side, y0=1.42 above PLINTH_H)
    _add_window_assembly(bm, Vector((-2.24, 0.0, WALL_OUT_Z)), 0.70, 1.42, 2.72, Vector((0, 0, 1)), mats, True, True, 0.22, -0.24, max_out_n=0.08, seed=1)
    _add_window_assembly(bm, Vector((2.24, 0.0, WALL_OUT_Z)), 0.70, 1.42, 2.72, Vector((0, 0, 1)), mats, True, True, 0.22, -0.24, max_out_n=0.08, seed=2)
    _add_window_assembly(bm, Vector((-3.96, 0.0, WING_Z)), 0.96, 1.42, 2.72, Vector((0, 0, 1)), mats, True, True, 0.24, -0.22, max_out_n=0.08, seed=5)
    _add_window_assembly(bm, Vector((3.96, 0.0, WING_Z)), 0.96, 1.42, 2.72, Vector((0, 0, 1)), mats, True, True, 0.24, -0.22, max_out_n=0.08, seed=6)
    _add_window_assembly(bm, Vector((-W_HALF, 0.0, 0.0)), 1.50, 1.42, 3.00, Vector((-1, 0, 0)), mats, True, True, 0.34, -0.24, max_out_n=0.08, seed=3)
    _add_window_assembly(bm, Vector((W_HALF, 0.0, 0.0)), 1.50, 1.42, 3.00, Vector((1, 0, 0)), mats, True, True, 0.34, -0.24, max_out_n=0.08, seed=4)

    # Interior Warm Cream Linen Drapes & Backing Panels (eliminates sky-blue void in T09b!)
    for wx in (-2.24, 2.24):
        _box_g(bm, wx - 0.34, wx + 0.34, 1.42, 2.72, WALL_IN_Z + 0.02, WALL_IN_Z + 0.07, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.98, 0.92, 0.80))
        for dsx in (-1.0, 1.0):
            _box_g(bm, wx + dsx * 0.28 - 0.11, wx + dsx * 0.28 + 0.11, 1.38, 2.82, WALL_IN_Z - 0.05, WALL_IN_Z + 0.02, bevel=0.008, mat_idx=mats["cream"], vcol_rgb=(0.96, 0.88, 0.74))
        _box_g(bm, wx - 0.44, wx + 0.44, 2.74, 2.86, WALL_IN_Z - 0.06, WALL_IN_Z + 0.02, bevel=0.008, mat_idx=mats["oak"])
    for wx in (-3.96, 3.96):
        _box_g(bm, wx - 0.48, wx + 0.48, 1.42, 2.72, WING_IN_Z + 0.02, WING_IN_Z + 0.07, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.98, 0.92, 0.80))
        for dsx in (-1.0, 1.0):
            _box_g(bm, wx + dsx * 0.42 - 0.12, wx + dsx * 0.42 + 0.12, 1.38, 2.82, WING_IN_Z - 0.05, WING_IN_Z + 0.02, bevel=0.008, mat_idx=mats["cream"], vcol_rgb=(0.96, 0.88, 0.74))
        _box_g(bm, wx - 0.56, wx + 0.56, 2.74, 2.86, WING_IN_Z - 0.06, WING_IN_Z + 0.02, bevel=0.008, mat_idx=mats["oak"])
    for sx in (-1.0, 1.0):
        ix = sx * WALL_IN_X
        _box_g(bm, ix - sx * 0.07, ix - sx * 0.02, 1.42, 3.00, -0.74, 0.74, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.98, 0.92, 0.80))
        for dsz in (-1.0, 1.0):
            _box_g(bm, ix - sx * 0.08, ix, 1.38, 3.10, dsz * 0.66 - 0.14, dsz * 0.66 + 0.14, bevel=0.008, mat_idx=mats["cream"], vcol_rgb=(0.96, 0.88, 0.74))
        _box_g(bm, ix - sx * 0.08, ix + sx * 0.01, 3.00, 3.14, -0.84, 0.84, bevel=0.008, mat_idx=mats["oak"])

    # Twin Wrought-Iron Wall Lanterns flanking Portico (Guild Kite Shield moved to GuildHall_Roof pediment for clean T09b cutaway)
    for sx in (-1.0, 1.0):
        lx = sx * 1.58
        _box_g(bm, lx - 0.05, lx + 0.05, 2.38, 2.70, WALL_OUT_Z, WALL_OUT_Z + 0.05, bevel=0.0, mat_idx=mats["iron"])
        _box_g(bm, lx - 0.07, lx + 0.07, 2.40, 2.62, WALL_OUT_Z + 0.04, WALL_OUT_Z + 0.14, bevel=0.005, mat_idx=mats["glow"])
        _box_g(bm, lx - 0.09, lx + 0.09, 2.62, 2.72, WALL_OUT_Z + 0.03, WALL_OUT_Z + 0.15, bevel=0.006, mat_idx=mats["brass"])

    # 6. Double Carved Oak Doors Swung Inward 90° (clear of |x| <= 1.25m central aisle!)
    for sx in (-1.0, 1.0):
        dx0 = sx * 1.32
        _box_g(bm, dx0 - 0.035, dx0 + 0.035, 0.08, 2.15, 1.72, WALL_IN_Z, bevel=0.010, mat_idx=mats["oak"])
        _box_g(bm, dx0 - 0.045, dx0 + 0.045, 1.00, 1.14, 1.88, 2.02, bevel=0.004, mat_idx=mats["brass"])

    # 7. Cozy Furnished Guild Hall Interior (|x| <= 1.25, z in [-2.00, +3.40] 100% UNOBSTRUCTED)
    _box_g(bm, -CEN_X, CEN_X, 0.06, 1.18, -WALL_IN_Z, -WALL_IN_Z + 0.06, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -WALL_IN_X, -WALL_IN_X + 0.06, 0.06, 1.18, -WING_IN_Z, WING_IN_Z, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, WALL_IN_X - 0.06, WALL_IN_X, 0.06, 1.18, -WING_IN_Z, WING_IN_Z, bevel=0.0, mat_idx=mats["oak"])
    for px in (-2.95, 2.95):
        for pz in (-1.60, 0.85):
            _box_g(bm, px - 0.12, px + 0.12, 0.06, WALL_TOP - 0.15, pz - 0.12, pz + 0.12, bevel=0.012, mat_idx=mats["oak"])
            _box_g(bm, px - 0.16, px + 0.16, 0.06, 0.24, pz - 0.16, pz + 0.16, bevel=0.010, mat_idx=mats["ashlar"])

    # Grand Rear Stone Fireplace & Hearth (z in [-2.85, -2.20], iron fireback + 4-bar grate + crossed logs + tapered flames!)
    _box_g(bm, -1.18, 1.18, 0.06, 0.18, -WALL_IN_Z, -2.20, bevel=0.012, mat_idx=mats["ashlar"])
    _box_g(bm, -1.08, -0.58, 0.18, 1.44, -WALL_IN_Z, -2.30, bevel=0.012, mat_idx=mats["ashlar"])
    _box_g(bm, 0.58, 1.08, 0.18, 1.44, -WALL_IN_Z, -2.30, bevel=0.012, mat_idx=mats["ashlar"])
    _box_g(bm, -1.16, 1.16, 1.44, 1.66, -WALL_IN_Z, -2.24, bevel=0.014, mat_idx=mats["ashlar"])
    _box_g(bm, -1.24, 1.24, 1.66, 1.78, -WALL_IN_Z, -2.20, bevel=0.012, mat_idx=mats["oak"])
    _box_g(bm, -0.84, 0.84, 1.78, 3.05, -WALL_IN_Z, -2.38, bevel=0.012, mat_idx=mats["ashlar"])
    _box_g(bm, -0.64, 0.64, 3.05, WALL_TOP, -WALL_IN_Z, -2.48, bevel=0.012, mat_idx=mats["ashlar"])
    # Iron fireback + 4-bar grate
    _box_g(bm, -0.58, 0.58, 0.18, 1.28, -2.82, -2.74, bevel=0.008, mat_idx=mats["iron"])
    for gx in (-0.36, -0.12, 0.12, 0.36):
        _box_g(bm, gx - 0.02, gx + 0.02, 0.22, 0.34, -2.68, -2.36, bevel=0.004, mat_idx=mats["iron"])
    _box_g(bm, -0.46, 0.46, 0.26, 0.32, -2.40, -2.35, bevel=0.004, mat_idx=mats["iron"])
    # Crossed charred oak logs
    _box_g(bm, -0.34, 0.28, 0.28, 0.38, -2.62, -2.48, bevel=0.012, mat_idx=mats["oak"], rot_euler_b=(0.0, 0.0, 0.24), vcol_rgb=(0.45, 0.40, 0.36))
    _box_g(bm, -0.28, 0.34, 0.30, 0.40, -2.60, -2.46, bevel=0.012, mat_idx=mats["oak"], rot_euler_b=(0.0, 0.0, -0.26), vcol_rgb=(0.45, 0.40, 0.36))
    # Low glowing ember bed + 5 tapered vertical flame tongues (replaces 4 flat yellow ovals)
    _box_g(bm, -0.36, 0.36, 0.20, 0.27, -2.66, -2.42, bevel=0.014, mat_idx=mats["ember"], vcol_rgb=(0.92, 0.38, 0.14))
    for fx, fy0, fy1, fr in (
        (-0.22, 0.28, 0.62, 0.042),
        (-0.08, 0.30, 0.74, 0.052),
        (0.05, 0.30, 0.70, 0.048),
        (0.18, 0.28, 0.58, 0.038),
        (0.00, 0.32, 0.80, 0.045),
    ):
        kit.add_bm_lathe(
            bm, [(fr, fy0), (fr * 0.75, fy0 + (fy1 - fy0) * 0.38), (fr * 0.35, fy0 + (fy1 - fy0) * 0.72), (0.008, fy1)],
            segments=7, center_b=kit.g2b(fx, 0.0, -2.55), mat_idx=mats["ember"], vcol_rgb=(0.98, 0.66, 0.28),
        )
    _box_g(bm, -0.44, 0.44, 1.92, 2.86, -2.38, -2.33, bevel=0.004, mat_idx=mats["banner"])
    _box_g(bm, -0.16, 0.16, 2.26, 2.58, -2.33, -2.31, bevel=0.004, mat_idx=mats["brass"])

    # East Guild Reception Counter L-Wing (x in [1.45, 3.65], z in [-2.10, +0.65], strictly x > 1.25!)
    _box_g(bm, 1.48, 2.08, 0.06, 0.98, -2.02, 0.58, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, 1.42, 2.15, 0.98, 1.07, -2.10, 0.65, bevel=0.012, mat_idx=mats["oak"])
    _box_g(bm, 2.08, 3.60, 0.06, 0.98, -2.02, -1.42, bevel=0.010, mat_idx=mats["oak"])
    _box_g(bm, 2.02, 3.65, 0.98, 1.07, -2.10, -1.35, bevel=0.012, mat_idx=mats["oak"])
    # Brass lantern, open quest ledger w/ red bookmark, brass inkwell & East wall scroll/weapon rack
    _box_g(bm, 1.68, 1.88, 1.07, 1.12, 0.18, 0.38, bevel=0.006, mat_idx=mats["brass"])
    _box_g(bm, 1.71, 1.85, 1.12, 1.32, 0.21, 0.35, bevel=0.004, mat_idx=mats["glow"])
    _box_g(bm, 1.66, 1.90, 1.32, 1.38, 0.16, 0.40, bevel=0.006, mat_idx=mats["brass"])
    _box_g(bm, 1.56, 1.98, 1.07, 1.12, -0.88, -0.46, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.96, 0.92, 0.80))
    _box_g(bm, 1.74, 1.80, 1.12, 1.135, -0.88, -0.42, bevel=0.0, mat_idx=mats["red"])
    _box_g(bm, 1.62, 1.72, 1.07, 1.16, -0.34, -0.24, bevel=0.004, mat_idx=mats["brass"])
    # East wall oak scroll/weapon rack (x = 4.18..4.54, z in [-2.20, -0.60], y=1.25..2.85)
    _box_g(bm, WALL_IN_X - 0.34, WALL_IN_X, 1.25, 2.85, -2.20, -2.08, bevel=0.008, mat_idx=mats["oak"])
    _box_g(bm, WALL_IN_X - 0.34, WALL_IN_X, 1.25, 2.85, -0.72, -0.60, bevel=0.008, mat_idx=mats["oak"])
    for sy in (1.50, 2.05, 2.60):
        _box_g(bm, WALL_IN_X - 0.32, WALL_IN_X - 0.02, sy, sy + 0.08, -2.18, -0.62, bevel=0.006, mat_idx=mats["oak"])
        for sz_off in (-1.85, -1.45, -1.05):
            _box_g(bm, WALL_IN_X - 0.26, WALL_IN_X - 0.06, sy + 0.08, sy + 0.22, sz_off - 0.14, sz_off + 0.14, bevel=0.010, mat_idx=mats["cream"], vcol_rgb=(0.96, 0.90, 0.78))
            _box_g(bm, WALL_IN_X - 0.27, WALL_IN_X - 0.05, sy + 0.08, sy + 0.22, sz_off - 0.02, sz_off + 0.02, bevel=0.0, mat_idx=mats["brass"])

    # West Quest Table, Wooden Bench & Rich 6-Flyer Notice Board (x in [-4.55, -1.45], strictly x < -1.25!)
    _box_g(bm, -3.15, -1.62, 0.70, 0.78, -1.35, -0.30, bevel=0.012, mat_idx=mats["oak"])
    for lx in (-2.96, -1.80):
        _box_g(bm, lx - 0.05, lx + 0.05, 0.06, 0.70, -1.18, -0.45, bevel=0.0, mat_idx=mats["oak"])
    _box_g(bm, -2.85, -1.92, 0.78, 0.81, -1.12, -0.52, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=(0.98, 0.93, 0.78))
    _box_g(bm, -1.86, -1.72, 0.78, 0.94, -0.56, -0.42, bevel=0.004, mat_idx=mats["brass"])
    _box_g(bm, -3.00, -2.84, 0.78, 0.98, -1.24, -1.08, bevel=0.004, mat_idx=mats["glow"])
    # Wooden bench (matches Col_QuestBench: x=[-3.05, -1.75], z=[0.15, 0.52])
    _box_g(bm, -3.05, -1.75, 0.40, 0.47, 0.15, 0.52, bevel=0.010, mat_idx=mats["oak"])
    for lx in (-2.88, -1.92):
        _box_g(bm, lx - 0.04, lx + 0.04, 0.06, 0.40, 0.19, 0.48, bevel=0.0, mat_idx=mats["oak"])
    # Richer West Wall Quest Notice Board (6 pinned flyers + wax seals + guild crest header!)
    _box_g(bm, -WALL_IN_X, -WALL_IN_X + 0.09, 1.25, 2.65, -2.35, -0.75, bevel=0.012, mat_idx=mats["oak"])
    _box_g(bm, -WALL_IN_X + 0.06, -WALL_IN_X + 0.10, 1.35, 2.48, -2.25, -0.85, bevel=0.0, mat_idx=mats["oak"], vcol_rgb=(0.78, 0.68, 0.56))
    _box_g(bm, -WALL_IN_X + 0.08, -WALL_IN_X + 0.12, 2.46, 2.64, -1.85, -1.25, bevel=0.006, mat_idx=mats["banner"])
    _box_g(bm, -WALL_IN_X + 0.11, -WALL_IN_X + 0.13, 2.50, 2.60, -1.62, -1.48, bevel=0.003, mat_idx=mats["brass"])
    for fy0, fy1, fz0, fz1, fcol in (
        (2.00, 2.36, -2.16, -1.80, (0.98, 0.94, 0.80)),
        (2.02, 2.38, -1.70, -1.34, (0.94, 0.90, 0.76)),
        (1.98, 2.34, -1.24, -0.92, (0.97, 0.93, 0.79)),
        (1.48, 1.86, -2.14, -1.76, (0.96, 0.90, 0.74)),
        (1.50, 1.88, -1.68, -1.30, (0.98, 0.95, 0.82)),
        (1.46, 1.84, -1.22, -0.90, (0.93, 0.89, 0.73)),
    ):
        _box_g(bm, -WALL_IN_X + 0.095, -WALL_IN_X + 0.115, fy0, fy1, fz0, fz1, bevel=0.0, mat_idx=mats["cream"], vcol_rgb=fcol)
        _box_g(bm, -WALL_IN_X + 0.112, -WALL_IN_X + 0.128, fy1 - 0.07, fy1 - 0.02, 0.5 * (fz0 + fz1) - 0.025, 0.5 * (fz0 + fz1) + 0.025, bevel=0.0, mat_idx=mats["red"])

    # Wall Banners flanking interior rear
    for bx in (-2.25, 2.25):
        _box_g(bm, bx - 0.44, bx + 0.44, 2.85, 2.94, -WALL_IN_Z + 0.02, -WALL_IN_Z + 0.09, bevel=0.0, mat_idx=mats["oak"])
        _box_g(bm, bx - 0.38, bx + 0.38, 1.45, 2.85, -WALL_IN_Z + 0.02, -WALL_IN_Z + 0.06, bevel=0.0, mat_idx=mats["banner"])
        _box_g(bm, bx - 0.14, bx + 0.14, 2.00, 2.32, -WALL_IN_Z + 0.055, -WALL_IN_Z + 0.08, bevel=0.003, mat_idx=mats["brass"])

    kit.bake_cavity_and_band_ao(
        bm, cavity_strength=0.18,
        z_bands=[(5.00, 5.40, 0.72, "down"), (3.75, 4.05, 0.76, "down"), (1.02, 1.18, 0.88, "down")],
    )
    _bake_metal_sheen_vcol(bm, {mats["brass"], mats["iron"]})

    obj = kit.finalize_mesh_object(
        "GuildHallBody", bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0,
        preserve_uv_mats={mats["glow"], mats["ivy"], mats["blossom"]},
        ground_ao_height=0.14, ground_ao_z=0.0, ground_ao_min=0.84,
    )
    _clamp_emission_for_gltf(obj)
    kit.export_glb([obj], "maro_guild_hall_body.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_guild_hall_roof() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = [
        "mat_roof_civic_indigo",  # 0
        "mat_plaster",            # 1
        "mat_oak_timber",         # 2
        "mat_ashlar",             # 3
        "mat_brass",              # 4
        "mat_window_glow",        # 5
        "mat_maro_banner",        # 6
    ]
    mats = {"roof": 0, "plaster": 1, "oak": 2, "ashlar": 3, "brass": 4, "glow": 5, "banner": 6}

    CEN_X = 3.00
    D_HALF = 3.25
    WING_OUT_X = 5.04   # with eaves tile overhang -> <= 5.20m <= 5.25m (clears Stair_PlazaToMid!)
    WING_Z = 3.30       # flared eaves over WING_Z=2.95m
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")
    rot_yz = Matrix.Rotation(math.radians(90.0), 4, "Y")

    # 0. Interior Exposed Dark-Oak Hammer-Beam Trusses (y=4.80..5.35m)
    _box_g(bm, -0.14, 0.14, 4.90, 5.28, -2.75, 2.75, bevel=0.010, mat_idx=mats["oak"])
    for jz in (-1.90, -0.64, 0.64, 1.90):
        _box_g(bm, -2.80, 2.80, 4.94, 5.14, jz - 0.09, jz + 0.09, bevel=0.010, mat_idx=mats["oak"])
        for sx in (-1.0, 1.0):
            kit.add_bm_tube(
                bm,
                [kit.g2b(sx * 2.78, 4.65, jz), kit.g2b(sx * 2.25, 4.98, jz)],
                [0.06, 0.05], segments=5, mat_idx=mats["oak"], smooth=False,
            )

    # 1. Broad Transverse Main Roof (ridge along X! x in [-3.05, +3.05], z_eave=±3.60, 40.2° pitch!)
    x_left, x_right = -3.05, 3.05
    z_eave = 3.60
    eave_y = 5.36
    ridge_y = 8.40
    u_ridge_x_b = kit.g2b(1.0, 0.0, 0.0)
    ridge_x_orig = kit.g2b(0.0, ridge_y, 0.0)
    main_run = z_eave
    main_rise = ridge_y - eave_y
    main_ang = math.atan2(main_rise, main_run)   # ~40.2 deg!
    main_slen = math.hypot(main_run, main_rise)

    for sz in (-1.0, 1.0):
        v_m = kit.g2b(0.0, math.sin(main_ang), -sz * math.cos(main_ang))
        mc = Vector((0.0, 0.5 * (ridge_y + eave_y), sz * 0.5 * main_run))
        _add_slope_panel_with_uv(
            bm, mc, (x_right - x_left, main_slen + 0.08, 0.16),
            (sz * main_ang, 0.0, 0.0), ridge_x_orig, u_ridge_x_b, v_m, mat_idx=mats["roof"],
        )
        # Stepped tile courses
        m_tang = Vector((0.0, -math.sin(main_ang), sz * math.cos(main_ang)))
        m_nrm = Vector((0.0, math.cos(main_ang), sz * math.sin(main_ang)))
        for ci, s_off in enumerate((-1.40, -0.25, 0.95)):
            lc = mc + m_tang * s_off + m_nrm * 0.080
            _add_slope_panel_with_uv(
                bm, lc, (x_right - x_left - 0.06, 0.32, 0.024),
                (sz * main_ang, 0.0, 0.0), ridge_x_orig, u_ridge_x_b, v_m,
                mat_idx=mats["roof"], bevel=0.0, vcol_rgb=(0.94 - 0.02 * ci, 0.94 - 0.02 * ci, 0.96),
            )
        # 3D scalloped half-barrel eaves tiles along z = ±3.60
        t_base = mc + m_tang * (main_slen * 0.5 - 0.12) + m_nrm * 0.068
        n_mt = 18
        span_x = (x_right - x_left) - 0.24
        for tk in range(n_mt):
            tx = (x_left + 0.12) + (tk + 0.5) * (span_x / float(n_mt))
            _add_half_barrel_tile(
                bm, kit.g2b(tx, t_base.y, t_base.z), (sz * main_ang, 0.0, 0.0),
                radius=0.145, height=0.080, length=0.42, origin_b=ridge_x_orig,
                u_axis_b=u_ridge_x_b, v_axis_b=v_m, mat_idx=mats["roof"],
                vcol_rgb=(0.94 + 0.04 * ((tk % 3) - 1), 0.94, 0.98), extrude_along_y=True,
            )
        # Side verge bargeboards & oak eaves corbels
        for gx in (x_left + 0.06, x_right - 0.06):
            kit.add_bm_box_beveled(bm, kit.g2b(gx, mc.y - 0.04, mc.z), (0.14, main_slen + 0.06, 0.22), bevel=0.010, mat_idx=mats["oak"], rot_euler_b=(sz * main_ang, 0.0, 0.0))
        for bx in (-2.2, -0.75, 0.75, 2.2):
            kit.add_bm_tube(
                bm,
                [kit.g2b(bx, 5.02, sz * (D_HALF - 0.04)), kit.g2b(bx, 5.32, sz * (z_eave - 0.12))],
                [0.046, 0.034], segments=5, mat_idx=mats["oak"], smooth=False,
            )

    # Brass main ridge cresting along X
    _add_half_barrel_tile(
        bm, kit.g2b(0.0, ridge_y + 0.02, 0.0), (0.0, 0.0, math.radians(90.0)),
        radius=0.17, height=0.20, length=(x_right - x_left), origin_b=ridge_x_orig,
        u_axis_b=u_ridge_x_b, v_axis_b=kit.g2b(0.0, 0.0, 1.0), mat_idx=mats["brass"], extrude_along_y=True,
    )

    # 2. Prominent Front & Rear Cross-Gables (44.6° pitch! cg_hw=2.60, cg_peak_y=8.20, Rose Clerestory Window!)
    cg_hw = 2.60
    cg_eave_y = 5.36
    cg_peak_y = 8.20
    cg_run = 2.88
    cg_rise = cg_peak_y - cg_eave_y
    cg_ang = math.atan2(cg_rise, cg_run)  # 44.6 deg!
    cg_slen = math.hypot(cg_run, cg_rise)
    u_ridge_z_b = kit.g2b(0.0, 0.0, 1.0)
    cg_orig = kit.g2b(0.0, cg_peak_y, 0.0)
    cg_z_span = 3.58
    cg_gable_pts = [(-cg_hw, cg_eave_y), (cg_hw, cg_eave_y), (0.0, cg_peak_y - 0.14)]

    for gz0, gz1 in ((-cg_z_span, -cg_z_span + 0.18), (cg_z_span - 0.18, cg_z_span)):
        is_front = gz1 > 0
        kit.add_bm_prism_extrude(bm, cg_gable_pts, gz0, gz1, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=(0.99, 0.97, 0.94))
        g_out = gz1 + 0.02 if is_front else gz0 - 0.02
        _box_g(bm, -cg_hw, cg_hw, cg_eave_y - 0.02, cg_eave_y + 0.14, g_out - 0.05, g_out + 0.05, bevel=0.008, mat_idx=mats["oak"])
        _box_g(bm, -1.15, 1.15, 7.05, 7.18, g_out - 0.04, g_out + 0.04, bevel=0.006, mat_idx=mats["oak"])
        _box_g(bm, -0.06, 0.06, cg_eave_y, cg_peak_y - 0.22, g_out - 0.04, g_out + 0.04, bevel=0.006, mat_idx=mats["oak"])
        # Large Glowing Circular Rose Clerestory Window (r=1.02m, radial oak tracery & brass ring!)
        rose_y = 6.42
        rose_r = 1.02
        _add_disc_glazing_pane(bm, Vector((0.0, rose_y, g_out + (0.015 if is_front else -0.015))), rose_r - 0.08, 0.04, Vector((0, 0, 1 if is_front else -1)), mats["glow"], segments=20)
        _add_flat_band_ring(
            bm, rose_r + 0.05, rose_r - 0.10, 0.065, segments=20,
            center_b=kit.g2b(0.0, rose_y, g_out + (0.025 if is_front else -0.025)), mat_idx=mats["brass"],
            rot_matrix=rot_xz,
        )
        _add_flat_band_ring(
            bm, rose_r * 0.45, rose_r * 0.34, 0.045, segments=12,
            center_b=kit.g2b(0.0, rose_y, g_out + (0.032 if is_front else -0.032)), mat_idx=mats["oak"],
            rot_matrix=rot_xz,
        )
        for k in range(4):
            ang = k * math.pi / 4.0
            dx, dy = (rose_r - 0.10) * math.cos(ang), (rose_r - 0.10) * math.sin(ang)
            _beam_g(bm, Vector((-dx, rose_y - dy, g_out + (0.035 if is_front else -0.035))), Vector((dx, rose_y + dy, g_out + (0.035 if is_front else -0.035))), 0.030, mats["oak"])

    for sx in (-1.0, 1.0):
        v_cg = kit.g2b(-sx * math.cos(cg_ang), math.sin(cg_ang), 0.0)
        _add_slope_panel_with_uv(
            bm, Vector((sx * 0.5 * cg_run, 0.5 * (cg_peak_y + cg_eave_y), 0.0)),
            (cg_slen + 0.08, cg_z_span * 2.0, 0.15), (0.0, sx * cg_ang, 0.0),
            cg_orig, u_ridge_z_b, v_cg, mat_idx=mats["roof"],
        )
        for gz in (cg_z_span - 0.06, -cg_z_span + 0.06):
            kit.add_bm_box_beveled(bm, kit.g2b(sx * 0.5 * cg_run, 0.5 * (cg_peak_y + cg_eave_y) - 0.04, gz), (cg_slen + 0.04, 0.15, 0.24), bevel=0.010, mat_idx=mats["oak"], rot_euler_b=(0.0, sx * cg_ang, 0.0))
            kit.add_bm_box_beveled(bm, kit.g2b(sx * 0.5 * cg_run, 0.5 * (cg_peak_y + cg_eave_y) + 0.05, gz + (0.04 if gz > 0 else -0.04)), (cg_slen + 0.02, 0.06, 0.10), bevel=0.006, mat_idx=mats["brass"], rot_euler_b=(0.0, sx * cg_ang, 0.0))

    _add_half_barrel_tile(
        bm, kit.g2b(0.0, cg_peak_y + 0.02, 0.0), (0.0, 0.0, 0.0),
        radius=0.16, height=0.19, length=cg_z_span * 2.0, origin_b=cg_orig,
        u_axis_b=u_ridge_z_b, v_axis_b=kit.g2b(1.0, 0.0, 0.0), mat_idx=mats["brass"], extrude_along_y=True,
    )
    for fz in (cg_z_span - 0.14, -cg_z_span + 0.14):
        kit.add_bm_lathe(bm, [(0.12, cg_peak_y + 0.10), (0.06, cg_peak_y + 0.30), (0.11, cg_peak_y + 0.44), (0.02, cg_peak_y + 0.80)], segments=10, center_b=kit.g2b(0.0, 0.0, fz), mat_idx=mats["brass"])

    # 3. Projecting Portico Roof Pediment (z in [+3.05, +4.08], 31.5° classical civic pediment!)
    pw = 2.18
    p_z0, p_z1 = 3.05, 4.08
    p_eave_y = 4.08
    p_peak_y = 5.45
    p_gable = [(-pw + 0.06, p_eave_y), (pw - 0.06, p_eave_y), (0.0, p_peak_y - 0.08)]
    kit.add_bm_prism_extrude(bm, p_gable, p_z0, p_z1 - 0.12, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=(0.99, 0.97, 0.94))
    _box_g(bm, -pw, pw, p_eave_y - 0.04, p_eave_y + 0.08, p_z1 - 0.16, p_z1 - 0.04, bevel=0.008, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.93))
    p_run = pw + 0.12
    p_rise = p_peak_y - p_eave_y
    p_ang = math.atan2(p_rise, p_run)
    p_slen = math.hypot(p_run, p_rise)
    p_orig = kit.g2b(0.0, p_peak_y, p_z1)
    for sx in (-1.0, 1.0):
        v_p = kit.g2b(-sx * math.cos(p_ang), math.sin(p_ang), 0.0)
        _add_slope_panel_with_uv(
            bm, Vector((sx * 0.5 * p_run, 0.5 * (p_peak_y + p_eave_y), 0.5 * (p_z0 + p_z1))),
            (p_slen + 0.06, p_z1 - p_z0, 0.13), (0.0, sx * p_ang, 0.0),
            p_orig, u_ridge_z_b, v_p, mat_idx=mats["roof"],
        )
        kit.add_bm_box_beveled(bm, kit.g2b(sx * 0.5 * p_run, 0.5 * (p_peak_y + p_eave_y) - 0.03, p_z1 - 0.04), (p_slen + 0.04, 0.09, 0.14), bevel=0.008, mat_idx=mats["brass"], rot_euler_b=(0.0, sx * p_ang, 0.0))
    _add_half_barrel_tile(
        bm, kit.g2b(0.0, p_peak_y + 0.02, 0.5 * (p_z0 + p_z1)), (0.0, 0.0, 0.0),
        radius=0.13, height=0.14, length=(p_z1 - p_z0) + 0.06, origin_b=p_orig,
        u_axis_b=u_ridge_z_b, v_axis_b=kit.g2b(1.0, 0.0, 0.0), mat_idx=mats["brass"], extrude_along_y=True,
    )
    # Sculpted 3D Kite Shield Guild Crest on Portico Pediment (hides cleanly with roof cutaway in T09b!)
    shield_pts = [(-0.74, 5.05), (0.74, 5.05), (0.64, 4.35), (0.0, 3.82), (-0.64, 4.35)]
    kit.add_bm_prism_extrude(bm, shield_pts, 3.86, 3.96, bevel=0.018, mat_idx=mats["brass"], rot_matrix=rot_xz)
    shield_in = [(-0.62, 4.96), (0.62, 4.96), (0.53, 4.38), (0.0, 3.94), (-0.53, 4.38)]
    kit.add_bm_prism_extrude(bm, shield_in, 3.92, 3.99, bevel=0.008, mat_idx=mats["banner"], rot_matrix=rot_xz)
    kit.add_bm_lathe(
        bm, [(0.18, 4.20), (0.22, 4.24), (0.15, 4.40), (0.12, 4.58), (0.06, 4.68)],
        segments=12, center_b=kit.g2b(0.0, 0.0, 3.96), mat_idx=mats["brass"],
    )

    # 4. 2-Story-Reading Side-Bay Roofs + Front Wing Dormers (|x| in [2.65, 5.22], flared eaves at y=3.52m!)
    wing_run = WING_OUT_X - 2.65
    wing_rise = 5.65 - 3.66
    wing_ang = math.atan2(wing_rise, wing_run)
    wing_len = math.hypot(wing_run, wing_rise)
    wing_orig = kit.g2b(0.0, 5.65, 0.0)
    for sx in (-1.0, 1.0):
        v_w = kit.g2b(-sx * math.cos(wing_ang), math.sin(wing_ang), 0.0)
        wc = Vector((sx * 0.5 * (2.65 + WING_OUT_X), 0.5 * (5.65 + 3.66), 0.0))
        _add_slope_panel_with_uv(
            bm, wc, (wing_len + 0.08, WING_Z * 2.0, 0.14), (0.0, sx * wing_ang, 0.0),
            wing_orig, u_ridge_z_b, v_w, mat_idx=mats["roof"],
        )
        w_tang = Vector((sx * math.cos(wing_ang), -math.sin(wing_ang), 0.0))
        w_nrm = Vector((sx * math.sin(wing_ang), math.cos(wing_ang), 0.0))
        t_base = wc + w_tang * (wing_len * 0.5 - 0.10) + w_nrm * 0.062
        for tk in range(16):
            tz = -WING_Z + 0.22 + (tk + 0.5) * ((WING_Z * 2.0 - 0.44) / 16.0)
            _add_half_barrel_tile(
                bm, kit.g2b(t_base.x, t_base.y, tz), (0.0, sx * wing_ang, 0.0),
                radius=0.14, height=0.075, length=0.40, origin_b=wing_orig,
                u_axis_b=u_ridge_z_b, v_axis_b=v_w, mat_idx=mats["roof"], extrude_along_y=False,
            )
        for gz in (-WING_Z + 0.06, WING_Z - 0.06):
            kit.add_bm_box_beveled(bm, kit.g2b(wc.x, wc.y - 0.03, gz), (wing_len + 0.06, 0.13, 0.20), bevel=0.008, mat_idx=mats["oak"], rot_euler_b=(0.0, sx * wing_ang, 0.0))
        for bz in (-2.2, -0.7, 0.7, 2.2):
            kit.add_bm_tube(
                bm,
                [kit.g2b(sx * 4.78, 3.52, bz), kit.g2b(sx * (WING_OUT_X - 0.14), 3.68, bz)],
                [0.045, 0.036], segments=5, mat_idx=mats["oak"], smooth=False,
            )

        # Front Gabled 2nd-Story Wing Dormer (centered at x = ±3.96m, z = +2.75m, y = 4.05..6.55m, 44° pitch)
        dx_c = sx * 3.96
        dhw = 0.74
        dz0, dz1 = 0.70, 2.75
        dy_top, dy_peak = 5.45, 6.55
        _box_g(bm, dx_c - dhw, dx_c + dhw, 4.05, dy_top, dz0, dz1, bevel=0.010, mat_idx=mats["plaster"], vcol_rgb=(0.99, 0.97, 0.94))
        kit.add_bm_prism_extrude(bm, [(dx_c - dhw, dy_top - 0.02), (dx_c + dhw, dy_top - 0.02), (dx_c, dy_peak - 0.06)], dz0, dz1, bevel=0.0, mat_idx=mats["plaster"], rot_matrix=rot_xz, vcol_rgb=(0.99, 0.97, 0.94))
        _add_planar_glazing_pane(bm, kit.g2b(dx_c, 4.92, dz1 + 0.02), kit.g2b(1, 0, 0), kit.g2b(0, 1, 0), kit.g2b(0, 0, 1), 0.86, 0.96, 0.03, mats["glow"])
        _box_g(bm, dx_c - 0.50, dx_c + 0.50, 4.38, 4.46, dz1 - 0.02, dz1 + 0.07, bevel=0.008, mat_idx=mats["oak"])
        _box_g(bm, dx_c - 0.025, dx_c + 0.025, 4.44, 5.40, dz1 + 0.01, dz1 + 0.05, bevel=0.0, mat_idx=mats["oak"])
        _box_g(bm, dx_c - 0.45, dx_c + 0.45, 4.90, 4.96, dz1 + 0.01, dz1 + 0.05, bevel=0.0, mat_idx=mats["oak"])
        d_run = dhw + 0.24
        d_rise = dy_peak - (dy_top - 0.04)
        d_ang = math.atan2(d_rise, d_run)
        d_slen = math.hypot(d_run, d_rise)
        d_orig = kit.g2b(dx_c, dy_peak, dz1 + 0.20)
        for dsx in (-1.0, 1.0):
            v_d = kit.g2b(-dsx * math.cos(d_ang), math.sin(d_ang), 0.0)
            _add_slope_panel_with_uv(
                bm, Vector((dx_c + dsx * 0.5 * d_run, 0.5 * (dy_peak + dy_top - 0.04), 0.5 * (dz0 + dz1 + 0.20))),
                (d_slen + 0.06, (dz1 + 0.20) - dz0, 0.11), (0.0, dsx * d_ang, 0.0),
                d_orig, u_ridge_z_b, v_d, mat_idx=mats["roof"],
            )
            kit.add_bm_box_beveled(bm, kit.g2b(dx_c + dsx * 0.5 * d_run, 0.5 * (dy_peak + dy_top - 0.04) - 0.03, dz1 + 0.18), (d_slen + 0.04, 0.09, 0.16), bevel=0.006, mat_idx=mats["oak"], rot_euler_b=(0.0, dsx * d_ang, 0.0))
        _add_half_barrel_tile(
            bm, kit.g2b(dx_c, dy_peak + 0.02, 0.5 * (dz0 + dz1 + 0.22)), (0.0, 0.0, 0.0),
            radius=0.11, height=0.13, length=(dz1 + 0.24) - dz0, origin_b=d_orig,
            u_axis_b=u_ridge_z_b, v_axis_b=kit.g2b(1.0, 0.0, 0.0), mat_idx=mats["brass"], extrude_along_y=True,
        )

    # 5. Tall Stepped Stone Chimney (rear-west slope, x=-2.15, z=-1.75)
    ch_x, ch_z = -2.15, -1.75
    _box_g(bm, ch_x - 0.44, ch_x + 0.44, 5.20, 8.60, ch_z - 0.44, ch_z + 0.44, bevel=0.016, mat_idx=mats["ashlar"])
    _box_g(bm, ch_x - 0.38, ch_x + 0.38, 8.60, 10.65, ch_z - 0.38, ch_z + 0.38, bevel=0.016, mat_idx=mats["ashlar"])
    _box_g(bm, ch_x - 0.48, ch_x + 0.48, 10.65, 10.90, ch_z - 0.48, ch_z + 0.48, bevel=0.014, mat_idx=mats["brass"])

    # 6. Forward-Centered Monumental Octagonal Civic Cupola & Gold Filigree Spire (z=+0.40m, y=7.75..15.85m!)
    cup_z = 0.40
    cup_r = 1.48
    kit.add_bm_lathe(bm, [(cup_r + 0.20, 7.75), (cup_r + 0.20, 9.05), (cup_r, 9.15), (cup_r, 11.25), (cup_r + 0.18, 11.40)], segments=8, center_b=kit.g2b(0.0, 0.0, cup_z), mat_idx=mats["ashlar"], smooth=False)
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        px, pz = (cup_r - 0.02) * math.cos(ang), cup_z + (cup_r - 0.02) * math.sin(ang)
        _box_g(bm, px - 0.11, px + 0.11, 9.15, 11.30, pz - 0.11, pz + 0.11, bevel=0.008, mat_idx=mats["oak"])
    kit.add_bm_lathe(bm, [(cup_r - 0.14, 9.25), (cup_r - 0.14, 11.15)], segments=8, center_b=kit.g2b(0.0, 0.0, cup_z), mat_idx=mats["glow"], cap_bottom=False, cap_top=False, smooth=False)

    tmp_cup = bmesh.new()
    kit.add_bm_lathe(
        tmp_cup,
        [(1.88, 11.35), (1.42, 12.15), (0.78, 13.35), (0.30, 14.15), (0.12, 14.55)],
        segments=8, center_b=kit.g2b(0.0, 0.0, cup_z), mat_idx=0, smooth=False,
    )
    kit.apply_world_box_uv(tmp_cup, scale_m=1.6)
    kit.merge_tmp_bm(bm, tmp_cup, mat_idx=mats["roof"], preserve_uv=True)

    _add_flat_band_ring(bm, 1.82, 1.56, 0.075, segments=8, center_b=kit.g2b(0.0, 11.42, cup_z), mat_idx=mats["brass"])
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        kit.add_bm_tube(
            bm,
            [kit.g2b(1.86 * math.cos(ang), 11.40, cup_z + 1.86 * math.sin(ang)),
             kit.g2b(1.43 * math.cos(ang), 12.15, cup_z + 1.43 * math.sin(ang)),
             kit.g2b(0.79 * math.cos(ang), 13.35, cup_z + 0.79 * math.sin(ang)),
             kit.g2b(0.13 * math.cos(ang), 14.55, cup_z + 0.13 * math.sin(ang))],
            [0.042, 0.036, 0.030, 0.022], segments=4, mat_idx=mats["brass"], smooth=False,
        )
    kit.add_bm_lathe(
        bm,
        [(0.22, 14.52), (0.11, 14.78), (0.18, 15.00), (0.07, 15.32), (0.02, 15.85)],
        segments=10, center_b=kit.g2b(0.0, 0.0, cup_z), mat_idx=mats["brass"],
    )

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18, z_bands=[(3.52, 3.85, 0.72, "down"), (5.00, 5.40, 0.72, "down")])
    _bake_metal_sheen_vcol(bm, {mats["brass"]})

    obj = kit.finalize_mesh_object(
        "GuildHallRoof", bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0,
        preserve_uv_mats={mats["roof"], mats["glow"]},
    )
    _clamp_emission_for_gltf(obj)
    kit.export_glb([obj], "maro_guild_hall_roof.glb", expected_min_y=3.52, min_y_tol=0.14)


# ==============================================================================
# 2. GREAT BELL SANCTUARY ARCH MONUMENT (12.20m W x 6.00m D x 26.20m H)
#    Stepped corner buttresses, 3D recessed pier niches, twin turrets,
#    TRUE ARCHED upper belfry w/ gold tracery, hero sculpted bronze bell & tiered spire!
# ==============================================================================
def build_bell_sanctuary_arch() -> None:
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = [
        "mat_ashlar",             # 0
        "mat_stone_plinth",       # 1
        "mat_stone_coping",       # 2
        "mat_plaza_flagstone",    # 3
        "mat_oak_timber",         # 4
        "mat_wrought_iron",       # 5
        "mat_brass",              # 6
        "mat_roof_civic_indigo",  # 7
        "mat_bronze_bell",        # 8
        "mat_maro_banner",        # 9
        "mat_window_glow",        # 10
    ]
    mats = {
        "ashlar": 0, "plinth": 1, "coping": 2, "floor": 3, "oak": 4,
        "iron": 5, "brass": 6, "roof": 7, "bell": 8, "banner": 9, "glow": 10,
    }

    W_HALF = 6.10
    D_HALF = 3.00
    ARCH_HALF_W = 2.40   # 4.80m clear walkable portal
    ARCH_SPRING_Y = 4.30
    ARCH_APEX_Y = 6.70   # >= 6.50m clear!
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")

    # 1. Zero-lip ceremonial floor strip through portal (<= 0.02m)
    _box_g(bm, -ARCH_HALF_W - 0.12, ARCH_HALF_W + 0.12, 0.00, 0.018, -D_HALF, D_HALF, bevel=0.006, mat_idx=mats["floor"], vcol_rgb=(0.98, 0.96, 0.93))

    # 2. Twin Monumental Piers with Stepped Corner Buttresses & 3D Recessed Pointed Niches (y=0..8.60m)
    for sx in (-1.0, 1.0):
        px0, px1 = (sx * ARCH_HALF_W, sx * (W_HALF - 0.25)) if sx > 0 else (sx * (W_HALF - 0.25), sx * ARCH_HALF_W)
        # Multi-course chamfered stone plinth (y=0..1.55m) — deeper VCOL contrast for T02 distance legibility
        _box_g(bm, px0 - sx * 0.05, px1 + sx * 0.25, 0.00, 0.72, -D_HALF, D_HALF, bevel=0.020, mat_idx=mats["plinth"], vcol_rgb=(0.84, 0.81, 0.77))
        _box_g(bm, px0, px1 + sx * 0.16, 0.72, 1.40, -D_HALF + 0.08, D_HALF - 0.08, bevel=0.018, mat_idx=mats["plinth"], vcol_rgb=(0.85, 0.82, 0.78))
        _box_g(bm, px0 - sx * 0.04, px1 + sx * 0.20, 1.40, 1.60, -D_HALF + 0.02, D_HALF - 0.02, bevel=0.014, mat_idx=mats["coping"])

        # Recessed ashlar core shaft (y=1.60..8.10m) leaving space for 3D niches on front/rear!
        ix0, ix1 = (sx * (ARCH_HALF_W + 0.06), sx * (W_HALF - 0.35)) if sx > 0 else (sx * (W_HALF - 0.35), sx * (ARCH_HALF_W + 0.06))
        _box_g(bm, ix0, ix1, 1.60, 8.10, -D_HALF + 0.42, D_HALF - 0.42, bevel=0.016, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.92))

        # Flanking buttress piers framing the 3D recessed niche on front & back faces (|x| in [2.45..3.35] and [4.90..5.85])
        cx_niche = sx * 4.15
        for sz in (-1.0, 1.0):
            # Inner & outer buttress piers protruding to z = +-2.88m
            for bx0, bx1 in ((sx * (ARCH_HALF_W + 0.04), sx * 3.38), (sx * 4.92, sx * (W_HALF - 0.28))):
                a_x, b_x = min(bx0, bx1), max(bx0, bx1)
                _box_g(bm, a_x, b_x, 1.60, 8.10, sz * (D_HALF - 0.56), sz * (D_HALF - 0.12), bevel=0.016, mat_idx=mats["ashlar"], vcol_rgb=(0.95, 0.93, 0.90))
            # Stepped outer corner buttresses with sloped stone weatherings!
            out_x = sx * (W_HALF - 0.30)
            _box_g(bm, out_x - 0.34, out_x + 0.34, 1.60, 5.20, sz * (D_HALF - 0.50), sz * D_HALF, bevel=0.018, mat_idx=mats["plinth"], vcol_rgb=(0.94, 0.92, 0.89))
            _box_g(bm, out_x - 0.28, out_x + 0.28, 5.20, 5.42, sz * (D_HALF - 0.46), sz * (D_HALF - 0.04), bevel=0.014, mat_idx=mats["coping"])
            _box_g(bm, out_x - 0.24, out_x + 0.24, 5.42, 8.10, sz * (D_HALF - 0.46), sz * (D_HALF - 0.10), bevel=0.014, mat_idx=mats["ashlar"], vcol_rgb=(0.96, 0.94, 0.91))

            # 3D Recessed Pointed/Arched Stone Niche (NO flat sticker banner!)
            # Niche lintel & sill framing recessed back wall (|z|=2.58 vs pier face 2.88 -> 0.30m deep!)
            _box_g(bm, cx_niche - 0.82, cx_niche + 0.82, 1.60, 2.25, sz * (D_HALF - 0.48), sz * (D_HALF - 0.16), bevel=0.012, mat_idx=mats["coping"])
            _box_g(bm, cx_niche - 0.82, cx_niche + 0.82, 6.25, 8.10, sz * (D_HALF - 0.48), sz * (D_HALF - 0.16), bevel=0.012, mat_idx=mats["ashlar"])
            # Arched stone hood over the 3D niche (center y=5.55, r=0.78)
            for k in range(9):
                a0 = math.pi * k / 9.0
                a1 = math.pi * (k + 1) / 9.0
                pts_n = [
                    (cx_niche + 0.74 * math.cos(a0), 5.55 + 0.74 * math.sin(a0)),
                    (cx_niche + 0.94 * math.cos(a0), 5.55 + 0.94 * math.sin(a0)),
                    (cx_niche + 0.94 * math.cos(a1), 5.55 + 0.94 * math.sin(a1)),
                    (cx_niche + 0.74 * math.cos(a1), 5.55 + 0.74 * math.sin(a1)),
                ]
                nz0, nz1 = (sz * (D_HALF - 0.44), sz * (D_HALF - 0.08)) if sz > 0 else (sz * (D_HALF - 0.08), sz * (D_HALF - 0.44))
                kit.add_bm_prism_extrude(bm, pts_n, nz0, nz1, bevel=0.008, mat_idx=mats["coping"], rot_matrix=rot_xz)
            # Glowing stained-glass lancet & sculpted 3D brass bell medallion recessed inside the niche
            lz0, lz1 = (sz * (D_HALF - 0.42), sz * (D_HALF - 0.36)) if sz > 0 else (sz * (D_HALF - 0.36), sz * (D_HALF - 0.42))
            _box_g(bm, cx_niche - 0.32, cx_niche + 0.32, 2.50, 5.45, lz0, lz1, bevel=0.006, mat_idx=mats["glow"])
            _box_g(bm, cx_niche - 0.04, cx_niche + 0.04, 2.50, 5.45, lz0 + sz * 0.02, lz1 + sz * 0.04, bevel=0.0, mat_idx=mats["oak"])
            kit.add_bm_lathe(
                bm, [(0.24, 3.35), (0.28, 3.40), (0.19, 3.62), (0.15, 3.88), (0.07, 4.02)],
                segments=12, center_b=kit.g2b(cx_niche, 0.0, sz * (D_HALF - 0.28)), mat_idx=mats["brass"],
            )

    # 2-Order Molded Lower Portal Voussoir Ring & Keystone (y=4.30..7.70m, x in [-2.95..+2.95])
    for order, (r_in, r_out, z_pad) in enumerate(((ARCH_HALF_W, ARCH_HALF_W + 0.34, 0.04), (ARCH_HALF_W + 0.32, ARCH_HALF_W + 0.62, 0.12))):
        n_v = 17
        for k in range(n_v):
            a0 = math.pi * k / n_v
            a1 = math.pi * (k + 1) / n_v
            is_key = (k == 8)
            r_e = r_out + (0.16 if (is_key and order == 1) else 0.0)
            z_e = D_HALF - 0.08 + z_pad + (0.08 if is_key else 0.0)
            pts_2d = [
                (r_in * math.cos(a0), ARCH_SPRING_Y + r_in * math.sin(a0)),
                (r_e * math.cos(a0), ARCH_SPRING_Y + r_e * math.sin(a0)),
                (r_e * math.cos(a1), ARCH_SPRING_Y + r_e * math.sin(a1)),
                (r_in * math.cos(a1), ARCH_SPRING_Y + r_in * math.sin(a1)),
            ]
            vt = (0.84 + 0.08 * _hash01(k + order * 19, 51)) if order == 0 else (0.92 + 0.08 * _hash01(k + order * 19, 51))
            vcol_v = (vt, vt * 0.96, vt * 0.91) if order == 0 else (vt, vt * 0.99, vt * 0.96)
            kit.add_bm_prism_extrude(bm, pts_2d, -z_e, z_e, bevel=0.012, mat_idx=mats["coping"] if (is_key or order == 1) else mats["plinth"], rot_matrix=rot_xz, vcol_rgb=vcol_v)

    _box_g(bm, -ARCH_HALF_W - 0.15, ARCH_HALF_W + 0.15, ARCH_APEX_Y + 0.45, 8.10, -D_HALF + 0.12, D_HALF - 0.12, bevel=0.012, mat_idx=mats["ashlar"])
    for sx in (-1.0, 1.0):
        pts_sp = [(sx * (ARCH_HALF_W + 0.36), ARCH_SPRING_Y), (sx * (ARCH_HALF_W + 0.36), ARCH_APEX_Y + 0.50), (0.0, ARCH_APEX_Y + 0.50)]
        for deg in (75.0, 60.0, 45.0, 30.0, 15.0):
            rad = math.radians(deg)
            pts_sp.append((sx * (ARCH_HALF_W + 0.46) * math.cos(rad), ARCH_SPRING_Y + (ARCH_HALF_W + 0.46) * math.sin(rad)))
        if sx < 0:
            pts_sp = list(reversed(pts_sp))
        kit.add_bm_prism_extrude(bm, pts_sp, -D_HALF + 0.12, D_HALF - 0.12, bevel=0.0, mat_idx=mats["ashlar"], rot_matrix=rot_xz)

    # 3. Corbeled Grand Stone Gallery Cornice, Brass Frieze Molding & Balustrade (y=8.10..9.55m)
    for cx_cor in range(-5, 6):
        _box_g(bm, cx_cor * 1.02 - 0.18, cx_cor * 1.02 + 0.18, 8.02, 8.48, -D_HALF - 0.12, D_HALF + 0.12, bevel=0.012, mat_idx=mats["coping"])
    _box_g(bm, -W_HALF - 0.12, W_HALF + 0.12, 8.44, 8.56, -D_HALF - 0.16, D_HALF + 0.16, bevel=0.008, mat_idx=mats["brass"])
    _box_g(bm, -W_HALF - 0.08, W_HALF + 0.08, 8.48, 9.05, -D_HALF - 0.14, D_HALF + 0.14, bevel=0.020, mat_idx=mats["coping"], vcol_rgb=(0.98, 0.96, 0.92))
    _box_g(bm, -W_HALF + 0.10, W_HALF - 0.10, 9.05, 9.55, -D_HALF + 0.04, D_HALF - 0.04, bevel=0.014, mat_idx=mats["ashlar"])

    # 4. Twin Flanking Regal Stone Corner Turrets w/ Flared Royal-Sapphire Ogee Domes (|x|=4.78, x_max<=6.34m clears NW/NE houses!)
    for sx in (-1.0, 1.0):
        tx = sx * 4.78
        tmp_tshaft = bmesh.new()
        kit.add_bm_lathe(
            tmp_tshaft,
            [(1.36, 9.55), (1.28, 9.85), (1.22, 16.40), (1.38, 16.65), (1.40, 16.95)],
            segments=8, phase_offset=math.radians(22.5), center_b=kit.g2b(tx, 0.0, 0.0), mat_idx=0, smooth=False,
        )
        kit.apply_world_box_uv(tmp_tshaft, scale_m=2.0)
        kit.merge_tmp_bm(bm, tmp_tshaft, mat_idx=mats["ashlar"], preserve_uv=True)
        for sz in (-1.0, 1.0):
            _box_g(bm, tx - 0.26, tx + 0.26, 11.40, 14.65, sz * 1.20, sz * 1.25, bevel=0.0, mat_idx=mats["glow"])
        _add_flat_band_ring(bm, 1.34, 1.20, 0.06, segments=8, center_b=kit.g2b(tx, 14.80, 0.0), mat_idx=mats["brass"], rot_matrix=Matrix.Rotation(math.radians(22.5), 4, "Z"))
        _add_flat_band_ring(bm, 1.44, 1.24, 0.08, segments=8, center_b=kit.g2b(tx, 16.82, 0.0), mat_idx=mats["brass"], rot_matrix=Matrix.Rotation(math.radians(22.5), 4, "Z"))
        # Baroque flared royal-sapphire cupola dome (y=16.92..21.25m) + 8 gold dome ribs & finial (22.85m)
        tmp_tur = bmesh.new()
        kit.add_bm_lathe(
            tmp_tur,
            [(1.54, 16.92), (1.42, 17.55), (1.22, 18.65), (0.82, 19.95), (0.38, 20.85), (0.10, 21.30)],
            segments=8, phase_offset=math.radians(22.5), center_b=kit.g2b(tx, 0.0, 0.0), mat_idx=0, smooth=False,
        )
        kit.apply_world_box_uv(tmp_tur, scale_m=1.6)
        kit.merge_tmp_bm(bm, tmp_tur, mat_idx=mats["roof"], preserve_uv=True)
        for k in range(8):
            ang = (2.0 * math.pi * k) / 8.0 + math.radians(22.5)
            kit.add_bm_tube(
                bm,
                [kit.g2b(tx + 1.52 * math.cos(ang), 16.94, 1.52 * math.sin(ang)),
                 kit.g2b(tx + 1.24 * math.cos(ang), 18.65, 1.24 * math.sin(ang)),
                 kit.g2b(tx + 0.40 * math.cos(ang), 20.85, 0.40 * math.sin(ang)),
                 kit.g2b(tx + 0.11 * math.cos(ang), 21.30, 0.11 * math.sin(ang))],
                [0.042, 0.036, 0.028, 0.020], segments=4, mat_idx=mats["brass"], smooth=False,
            )
        kit.add_bm_lathe(bm, [(0.22, 21.25), (0.11, 21.70), (0.16, 22.05), (0.02, 22.85)], segments=8, center_b=kit.g2b(tx, 0.0, 0.0), mat_idx=mats["brass"])

    # 5. WIDE MONUMENTAL GOLDEN-CROWNED TRIUMPHAL BELFRY ARCH (y=9.55..19.70m, x in [-4.55..+4.55] — matches ref_05 & ref_10!)
    BELFRY_HALF_W = 2.68
    BELFRY_SPRING_Y = 14.55
    BELFRY_TOP_Y = 19.60
    for sx in (-1.0, 1.0):
        bx0, bx1 = (sx * BELFRY_HALF_W, sx * 4.55) if sx > 0 else (sx * 4.55, sx * BELFRY_HALF_W)
        _box_g(bm, bx0, bx1, 9.55, BELFRY_TOP_Y, -2.55, 2.55, bevel=0.020, mat_idx=mats["ashlar"], vcol_rgb=(0.98, 0.96, 0.92))
        _box_g(bm, bx0 - sx * 0.10, bx1 + sx * 0.10, BELFRY_SPRING_Y - 0.18, BELFRY_SPRING_Y + 0.16, -2.68, 2.68, bevel=0.014, mat_idx=mats["coping"])
        _box_g(bm, bx0 - sx * 0.12, bx1 + sx * 0.12, BELFRY_SPRING_Y + 0.12, BELFRY_SPRING_Y + 0.26, -2.72, 2.72, bevel=0.008, mat_idx=mats["brass"])

    # Twin-order monumental stone belfry archivolts + thick sculpted golden triumphal arch halo (apex=17.23m!)
    for order, (r_in, r_out, z_e) in enumerate(((BELFRY_HALF_W, BELFRY_HALF_W + 0.42, 2.58), (BELFRY_HALF_W + 0.40, BELFRY_HALF_W + 0.82, 2.70))):
        n_b = 17
        for k in range(n_b):
            a0 = math.pi * k / n_b
            a1 = math.pi * (k + 1) / n_b
            is_key = (k == 8)
            r_e = r_out + (0.22 if (is_key and order == 1) else 0.0)
            pts_b = [
                (r_in * math.cos(a0), BELFRY_SPRING_Y + r_in * math.sin(a0)),
                (r_e * math.cos(a0), BELFRY_SPRING_Y + r_e * math.sin(a0)),
                (r_e * math.cos(a1), BELFRY_SPRING_Y + r_e * math.sin(a1)),
                (r_in * math.cos(a1), BELFRY_SPRING_Y + r_in * math.sin(a1)),
            ]
            kit.add_bm_prism_extrude(bm, pts_b, -z_e, z_e, bevel=0.014, mat_idx=mats["coping"] if (is_key or order == 1) else mats["plinth"], rot_matrix=rot_xz)

    # Solid spandrel masonry framing the wide triumphal arch up to y=19.60m
    for sx in (-1.0, 1.0):
        pts_bsp = [(sx * (BELFRY_HALF_W + 0.44), BELFRY_SPRING_Y), (sx * (BELFRY_HALF_W + 0.44), BELFRY_TOP_Y), (0.0, BELFRY_TOP_Y)]
        for deg in (75.0, 60.0, 45.0, 30.0, 15.0):
            rad = math.radians(deg)
            pts_bsp.append((sx * (BELFRY_HALF_W + 0.48) * math.cos(rad), BELFRY_SPRING_Y + (BELFRY_HALF_W + 0.48) * math.sin(rad)))
        if sx < 0:
            pts_bsp = list(reversed(pts_bsp))
        kit.add_bm_prism_extrude(bm, pts_bsp, -2.52, 2.52, bevel=0.0, mat_idx=mats["ashlar"], rot_matrix=rot_xz)

    # Iconic Gleaming Golden Triumphal Arch Halo, Filigree Rosettes & Twin Royal Banners (ref_05/ref_10 signature!)
    for sz in (-1.0, 1.0):
        for k in range(15):
            a0 = math.pi * k / 15.0
            a1 = math.pi * (k + 1) / 15.0
            pts_f = [
                (2.48 * math.cos(a0), BELFRY_SPRING_Y + 2.48 * math.sin(a0)),
                (2.74 * math.cos(a0), BELFRY_SPRING_Y + 2.74 * math.sin(a0)),
                (2.74 * math.cos(a1), BELFRY_SPRING_Y + 2.74 * math.sin(a1)),
                (2.48 * math.cos(a1), BELFRY_SPRING_Y + 2.48 * math.sin(a1)),
            ]
            kit.add_bm_prism_extrude(bm, pts_f, sz * 2.56 - 0.10, sz * 2.56 + 0.10, bevel=0.008, mat_idx=mats["brass"], rot_matrix=rot_xz)
            pts_outer_g = [
                (3.44 * math.cos(a0), BELFRY_SPRING_Y + 3.44 * math.sin(a0)),
                (3.66 * math.cos(a0), BELFRY_SPRING_Y + 3.66 * math.sin(a0)),
                (3.66 * math.cos(a1), BELFRY_SPRING_Y + 3.66 * math.sin(a1)),
                (3.44 * math.cos(a1), BELFRY_SPRING_Y + 3.44 * math.sin(a1)),
            ]
            kit.add_bm_prism_extrude(bm, pts_outer_g, sz * 2.66 - 0.08, sz * 2.66 + 0.08, bevel=0.006, mat_idx=mats["brass"], rot_matrix=rot_xz)
        # Gleaming golden sunburst medallions in belfry spandrels + banners on front piers
        for sx in (-1.0, 1.0):
            _add_flat_band_ring(bm, 0.58, 0.36, 0.08, segments=12, center_b=kit.g2b(sx * 2.75, 18.05, sz * 2.60), mat_idx=mats["brass"], rot_matrix=rot_xz)
            if sz > 0:
                bx_c = sx * 3.62
                bz_f = 2.68
                _box_g(bm, bx_c - 0.68, bx_c + 0.68, 16.05, 16.18, bz_f - 0.07, bz_f + 0.07, bevel=0.008, mat_idx=mats["brass"])
                tmp_bn = bmesh.new()
                uv_bn = tmp_bn.loops.layers.uv.new("UVMap")
                col_bn = kit.ensure_vcol_layer(tmp_bn, name="Col", default=(0.98, 0.96, 0.92, 1.0))
                rows_bn = []
                for iy in range(7):
                    vf = iy / 6.0
                    by_p = 16.08 - vf * 4.55
                    bz_w = bz_f + 0.08 * math.sin(vf * math.pi * 1.5)
                    v_l = tmp_bn.verts.new(kit.g2b(bx_c - 0.58, by_p, bz_w))
                    v_r = tmp_bn.verts.new(kit.g2b(bx_c + 0.58, by_p, bz_w))
                    rows_bn.append((v_l, v_r, 1.0 - vf))
                for iy in range(6):
                    l0, r0, vv0 = rows_bn[iy]
                    l1, r1, vv1 = rows_bn[iy + 1]
                    fb = tmp_bn.faces.new([l1, r1, r0, l0])
                    fb.smooth = True
                    for lp, uv in zip(fb.loops, [(0.0, vv1), (1.0, vv1), (1.0, vv0), (0.0, vv0)]):
                        lp[uv_bn].uv = uv
                        lp[col_bn] = (0.98, 0.96, 0.92, 1.0)
                kit.merge_tmp_bm(bm, tmp_bn, mat_idx=mats["banner"], preserve_uv=True)

    # Grand Belfry Cornice & 4 Tall Corner Golden Obelisk Pinnacles (commanding ref_05/ref_10 silhouette!)
    _box_g(bm, -4.92, 4.92, 19.45, 20.15, -2.85, 2.85, bevel=0.022, mat_idx=mats["coping"], vcol_rgb=(0.98, 0.96, 0.92))
    _box_g(bm, -5.04, 5.04, 20.05, 20.30, -2.94, 2.94, bevel=0.010, mat_idx=mats["brass"])
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            px, pz = sx * 4.45, sz * 2.45
            _box_g(bm, px - 0.42, px + 0.42, 20.22, 23.60, pz - 0.42, pz + 0.42, bevel=0.014, mat_idx=mats["ashlar"])
            _box_g(bm, px - 0.48, px + 0.48, 23.50, 23.72, pz - 0.48, pz + 0.48, bevel=0.010, mat_idx=mats["brass"])
            kit.add_bm_lathe(bm, [(0.52, 23.70), (0.34, 24.90), (0.14, 26.20), (0.03, 27.30)], segments=4, phase_offset=math.radians(45.0), center_b=kit.g2b(px, 0.0, pz), mat_idx=mats["roof"])
            kit.add_bm_lathe(bm, [(0.16, 27.25), (0.08, 27.85), (0.02, 28.50)], segments=8, center_b=kit.g2b(px, 0.0, pz), mat_idx=mats["brass"])

    # 6. MASSIVE HERO GLEAMING GREAT GOLD-BRONZE BELL (r_lip=1.86m, h=4.25m, y=11.15..15.40m — unmistakable from T02!)
    bell_prof = [
        (1.48, 11.15),
        (1.86, 11.18),
        (1.88, 11.36),
        (1.62, 11.65),
        (1.32, 12.24),
        (1.14, 13.05),
        (1.06, 13.95),
        (1.00, 14.60),
        (0.84, 15.05),
        (0.50, 15.30),
        (0.28, 15.42),
    ]
    tmp_bell = bmesh.new()
    kit.add_bm_lathe(tmp_bell, bell_prof, segments=28, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=0, cap_bottom=True, cap_top=True, smooth=True)
    col_b = kit.ensure_vcol_layer(tmp_bell, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    for f in tmp_bell.faces:
        for loop in f.loops:
            z_b = loop.vert.co.z
            t_up = max(0.0, min(1.0, (z_b - 11.15) / 4.25))
            loop[col_b] = (1.0 - 0.12 * t_up, 0.97 - 0.06 * t_up, 0.88 + 0.04 * (1.0 - t_up), 1.0)
    kit.merge_tmp_bm(bm, tmp_bell, mat_idx=mats["bell"])

    _add_flat_band_ring(bm, 1.66, 1.50, 0.075, segments=28, center_b=kit.g2b(0.0, 11.72, 0.0), mat_idx=mats["brass"])
    _add_flat_band_ring(bm, 1.12, 0.98, 0.065, segments=28, center_b=kit.g2b(0.0, 14.48, 0.0), mat_idx=mats["brass"])
    kit.add_bm_tube(bm, [kit.g2b(0.0, 15.00, 0.0), kit.g2b(0.0, 11.00, 0.0)], [0.10, 0.08], segments=8, mat_idx=mats["iron"], smooth=True)
    kit.add_bm_lathe(bm, [(0.02, 10.72), (0.28, 10.96), (0.28, 11.14), (0.05, 11.30)], segments=12, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=mats["brass"])

    # Heavy Carved Oak Suspension Yoke & Straps seated cleanly into widened belfry piers (|x|=2.74m!)
    _box_g(bm, -2.76, 2.76, 15.72, 16.25, -0.44, 0.44, bevel=0.022, mat_idx=mats["oak"])
    _box_g(bm, -1.08, 1.08, 15.36, 15.78, -0.34, 0.34, bevel=0.016, mat_idx=mats["oak"])
    for sx in (-0.72, 0.0, 0.72):
        _box_g(bm, sx - 0.08, sx + 0.08, 15.32, 16.30, -0.47, 0.47, bevel=0.006, mat_idx=mats["iron"])
    for sx in (-2.62, 2.62):
        _box_g(bm, sx - 0.16, sx + 0.16, 15.78, 16.20, -0.32, 0.32, bevel=0.008, mat_idx=mats["brass"])

    # 7. COMMANDING REGAL BAROQUE-ANIME BELL-CAST SAPPHIRE CROWN ROOF & SKY-PIERCING GOLDEN SPIRE (37.2m total!)
    tmp_crown = bmesh.new()
    crown_tiers = [
        (5.68, 3.32, 20.15),   # wide sweeping bell-cast flared eaves
        (4.86, 2.78, 21.35),
        (3.85, 2.18, 23.65),
        (2.72, 1.56, 26.25),
        (1.62, 0.94, 28.45),
        (0.58, 0.38, 28.95),
    ]
    c_rings = []
    for rx_t, rz_t, y_t in crown_tiers:
        pts_r = [(-rx_t, -rz_t), (rx_t, -rz_t), (rx_t, rz_t), (-rx_t, rz_t)]
        c_rings.append([tmp_crown.verts.new(kit.g2b(px, y_t, pz)) for (px, pz) in pts_r])
    for ri in range(len(c_rings) - 1):
        ra, rb = c_rings[ri], c_rings[ri + 1]
        for k in range(4):
            kn = (k + 1) % 4
            tmp_crown.faces.new([ra[k], ra[kn], rb[kn], rb[k]])
    tmp_crown.faces.new(c_rings[-1])
    bmesh.ops.recalc_face_normals(tmp_crown, faces=tmp_crown.faces)
    for f in tmp_crown.faces:
        f.smooth = False
    kit.apply_world_box_uv(tmp_crown, scale_m=1.6)
    kit.merge_tmp_bm(bm, tmp_crown, mat_idx=mats["roof"], preserve_uv=True)

    # 4 Golden Hip-Ribs curving gracefully up the tall crown roof corners
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            rib_pts = [kit.g2b(sx * rx_t, y_t + 0.04, sz * rz_t) for (rx_t, rz_t, y_t) in crown_tiers[:-1]]
            kit.add_bm_tube(bm, rib_pts, [0.13, 0.11, 0.095, 0.085, 0.075], segments=4, mat_idx=mats["brass"], smooth=False)

    # Ornate Front & Rear Gilded Sunburst Rose Pediment Gable projecting proudly out of the sapphire roof (y=20.2..26.4m)
    for sz in (-1.0, 1.0):
        gz_f = sz * 2.98
        pts_ped = [(-3.05, 20.22), (3.05, 20.22), (0.0, 26.20)]
        kit.add_bm_prism_extrude(bm, pts_ped, gz_f - 0.18, gz_f + 0.18, bevel=0.014, mat_idx=mats["ashlar"], rot_matrix=rot_xz, vcol_rgb=(0.98, 0.96, 0.92))
        for sx in (-1.0, 1.0):
            kit.add_bm_tube(
                bm, [kit.g2b(sx * 3.12, 20.24, gz_f), kit.g2b(0.0, 26.32, gz_f)],
                [0.16, 0.14], segments=4, mat_idx=mats["brass"], smooth=False,
            )
        _add_flat_band_ring(bm, 1.24, 0.94, 0.11, segments=16, center_b=kit.g2b(0.0, 22.45, sz * 3.16), mat_idx=mats["brass"], rot_matrix=rot_xz)
        _box_g(bm, -0.82, 0.82, 21.62, 23.28, sz * 3.06 - 0.05, sz * 3.06 + 0.05, bevel=0.0, mat_idx=mats["glow"])
        kit.add_bm_lathe(bm, [(0.34, 26.15), (0.16, 27.05), (0.03, 28.25)], segments=8, center_b=kit.g2b(0.0, 0.0, gz_f), mat_idx=mats["brass"])

    # Regal Gold Roof Ridge Cresting + Tall Open Brass Celestial Cupola Lantern & Spire (peaking at 37.2m!)
    _box_g(bm, -1.78, 1.78, 28.45, 29.00, -1.00, 1.00, bevel=0.018, mat_idx=mats["brass"])
    kit.add_bm_lathe(bm, [(1.14, 28.95), (1.10, 31.45)], segments=8, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=mats["glow"], smooth=False)
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0 + math.radians(22.5)
        cx_p, cz_p = 1.30 * math.cos(ang), 1.30 * math.sin(ang)
        _box_g(bm, cx_p - 0.16, cx_p + 0.16, 28.96, 31.55, cz_p - 0.16, cz_p + 0.16, bevel=0.010, mat_idx=mats["brass"])
    tmp_cup = bmesh.new()
    kit.add_bm_lathe(
        tmp_cup,
        [(1.74, 31.50), (1.42, 32.15), (0.86, 33.15), (0.34, 33.95), (0.10, 34.35)],
        segments=8, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=0, smooth=False,
    )
    kit.apply_world_box_uv(tmp_cup, scale_m=1.6)
    kit.merge_tmp_bm(bm, tmp_cup, mat_idx=mats["roof"], preserve_uv=True)
    kit.add_bm_lathe(
        bm, [(0.28, 34.30), (0.16, 34.95), (0.26, 35.45), (0.11, 36.10), (0.02, 37.20)],
        segments=10, center_b=kit.g2b(0.0, 0.0, 0.0), mat_idx=mats["brass"],
    )
    _add_flat_band_ring(
        bm, 0.74, 0.56, 0.055, segments=18,
        center_b=kit.g2b(0.0, 35.65, 0.0), mat_idx=mats["brass"], rot_matrix=rot_xz,
    )

    kit.bake_cavity_and_band_ao(
        bm, cavity_strength=0.22,
        z_bands=[(8.10, 8.55, 0.72, "down"), (17.95, 18.45, 0.72, "down")],
    )
    _bake_metal_sheen_vcol(bm, {mats["brass"], mats["iron"]})

    obj = kit.finalize_mesh_object(
        "GreatBellSanctuaryArch", bm, mat_names,
        smooth_sharp_angle_deg=38.0, box_uv_scale=2.0,
        preserve_uv_mats={mats["roof"], mats["glow"], mats["banner"]},
        ground_ao_height=0.22, ground_ao_z=0.0, ground_ao_min=0.62,
    )
    _clamp_emission_for_gltf(obj)
    kit.export_glb([obj], "maro_bell_sanctuary_arch.glb", expected_min_y=0.0, min_y_tol=0.01)


# ==============================================================================
# 3. SANCTUARY COURTYARD APSE & BELL-SHRINE TERRACE (maro_sanctuary_courtyard.glb)
#    X in [-5.8, +5.8], Z in [-4.5, +4.5], min_y=0.000m, <= 1.00 MiB
# ==============================================================================
def build_sanctuary_courtyard() -> None:
    """Clean Blender Sanctuary Apse & Bell-Shrine Terrace (place at (0.0, 14.00, -59.5))."""
    kit.reset_scene()
    bm = bmesh.new()
    mat_names = [
        "mat_plaza_flagstone",  # 0
        "mat_ashlar",           # 1
        "mat_stone_coping",     # 2
        "mat_brass",            # 3
        "mat_ember_flame",      # 4
        "mat_stone_plinth",     # 5
    ]
    mats = {"floor": 0, "ashlar": 1, "coping": 2, "brass": 3, "flame": 4, "plinth": 5}
    rot_xz = Matrix.Rotation(math.radians(90.0), 4, "X")

    cz_apse = -0.32
    rx_terrace, rz_terrace = 5.45, 3.88
    rx_plinth, rz_plinth = 5.68, 4.04
    terrace_y = 1.62  # world Y = 15.62m when placed at Y = 14.00m

    def ellipse_pts(rx: float, rz: float, cz: float, n_seg: int = 24) -> list[tuple[float, float]]:
        return [
            (rx * math.cos(2.0 * math.pi * i / n_seg), cz + rz * math.sin(2.0 * math.pi * i / n_seg))
            for i in range(n_seg)
        ]

    # 1. Solid Foundation Plinth buried beneath TerrainMesh (local y = 0.000..1.54m)
    plinth_pts = ellipse_pts(rx_plinth, rz_plinth, cz_apse, n_seg=24)
    kit.add_bm_prism_extrude(bm, plinth_pts, 0.000, terrace_y - 0.08, bevel=0.02, mat_idx=mats["plinth"], vcol_rgb=(0.86, 0.83, 0.78))
    # Front rectangular sub-plinth under steps (local y = 0.000..0.68m, Z in [0.0..4.45])
    _box_g(bm, -3.55, 3.55, 0.000, 0.68, 0.00, 4.45, bevel=0.02, mat_idx=mats["plinth"], vcol_rgb=(0.86, 0.83, 0.78))

    # 2. Chamfered Flagstone Terrace Deck & Coping Rim (local y = 1.54..1.62m)
    deck_pts = ellipse_pts(rx_terrace, rz_terrace, cz_apse, n_seg=24)
    kit.add_bm_prism_extrude(bm, deck_pts, terrace_y - 0.08, terrace_y, bevel=0.012, mat_idx=mats["floor"], vcol_rgb=(0.98, 0.96, 0.92))
    # Rectangular flagstone apron connecting terrace cleanly to top of front stairs
    _box_g(bm, -3.45, 3.45, terrace_y - 0.12, terrace_y, 0.80, 2.75, bevel=0.012, mat_idx=mats["floor"], vcol_rgb=(0.98, 0.96, 0.92))

    # Coping rim stones around apse perimeter (excluding front stair opening)
    n_rim = 24
    for i in range(n_rim):
        a0 = 2.0 * math.pi * i / n_rim
        a1 = 2.0 * math.pi * (i + 1) / n_rim
        am = 0.5 * (a0 + a1)
        xm = 5.55 * math.cos(am)
        zm = cz_apse + 4.00 * math.sin(am)
        if zm > 1.75 and abs(xm) < 3.45:
            continue
        pts_c = [
            (5.32 * math.cos(a0), cz_apse + 3.82 * math.sin(a0)),
            (5.74 * math.cos(a0), cz_apse + 4.12 * math.sin(a0)),
            (5.74 * math.cos(a1), cz_apse + 4.12 * math.sin(a1)),
            (5.32 * math.cos(a1), cz_apse + 3.82 * math.sin(a1)),
        ]
        kit.add_bm_prism_extrude(bm, pts_c, terrace_y - 0.08, terrace_y + 0.06, bevel=0.012, mat_idx=mats["coping"], vcol_rgb=(0.96, 0.94, 0.90))

    # 3. Six Uniform Ceremonial Steps (Z_local = +2.65..+4.45m, y = 0.68 -> 1.62m) + Cheek Walls
    n_steps = 6
    z_front = 4.45
    z_back = 2.65
    step_d = (z_front - z_back) / n_steps
    for s_i in range(n_steps):
        sz1 = z_front - s_i * step_d
        sz0 = sz1 - step_d - 0.04
        top_y = 0.68 + (terrace_y - 0.68) * ((s_i + 1) / float(n_steps))
        _box_g(bm, -3.28, 3.28, 0.00, top_y, sz0, sz1, bevel=0.014, mat_idx=mats["floor"], vcol_rgb=(0.96 - 0.015 * s_i, 0.94, 0.90))
    for sx in (-1.0, 1.0):
        cx_w = sx * 3.44
        _box_g(bm, cx_w - 0.22, cx_w + 0.22, 0.00, terrace_y + 0.34, 2.20, 4.45, bevel=0.016, mat_idx=mats["ashlar"], vcol_rgb=(0.94, 0.92, 0.88))
        _box_g(bm, cx_w - 0.26, cx_w + 0.26, terrace_y + 0.34, terrace_y + 0.48, 2.16, 4.48, bevel=0.014, mat_idx=mats["coping"])
        kit.add_bm_lathe(
            bm, [(0.16, terrace_y + 0.48), (0.18, terrace_y + 0.56), (0.09, terrace_y + 0.72), (0.12, terrace_y + 0.82), (0.02, terrace_y + 0.94)],
            segments=10, center_b=kit.g2b(cx_w, 0.0, 4.22), mat_idx=mats["brass"],
        )

    # 4. Curved Ashlar Balustrade with Brass Finials around Rear Apse Arc
    # Angle sweeps from +34 deg around -90 deg (rear) to -214 deg
    n_piers = 11
    ang_start = math.radians(34.0)
    ang_end = math.radians(-214.0)
    pier_pts = []
    for pi in range(n_piers):
        t = pi / float(n_piers - 1)
        ang = ang_start + (ang_end - ang_start) * t
        px = 5.42 * math.cos(ang)
        pz = cz_apse + 3.88 * math.sin(ang)
        pier_pts.append((px, pz, ang))
        _box_g(bm, px - 0.24, px + 0.24, terrace_y, terrace_y + 1.02, pz - 0.24, pz + 0.24, bevel=0.014, mat_idx=mats["ashlar"], rot_euler_b=(0.0, 0.0, -ang), vcol_rgb=(0.96, 0.94, 0.90))
        _box_g(bm, px - 0.28, px + 0.28, terrace_y + 0.96, terrace_y + 1.08, pz - 0.28, pz + 0.28, bevel=0.012, mat_idx=mats["coping"], rot_euler_b=(0.0, 0.0, -ang))
        kit.add_bm_lathe(
            bm, [(0.13, terrace_y + 1.08), (0.15, terrace_y + 1.16), (0.08, terrace_y + 1.30), (0.10, terrace_y + 1.38), (0.02, terrace_y + 1.48)],
            segments=10, center_b=kit.g2b(px, 0.0, pz), mat_idx=mats["brass"],
        )

    for pi in range(n_piers - 1):
        x0, z0, _ = pier_pts[pi]
        x1, z1, _ = pier_pts[pi + 1]
        p0, p1 = Vector((x0, 0.0, z0)), Vector((x1, 0.0, z1))
        seg = p1 - p0
        yaw = math.atan2(-seg.z, seg.x)
        mid = 0.5 * (p0 + p1)
        span = seg.length
        # Lower stone plinth curb + top coping rail + 3 turned stone balusters
        tmp_r = bmesh.new()
        kit.add_bm_box_beveled(tmp_r, (0.0, 0.0, terrace_y + 0.11), (span, 0.30, 0.22), bevel=0.012, mat_idx=0, vcol_rgb=(0.93, 0.91, 0.87))
        kit.add_bm_box_beveled(tmp_r, (0.0, 0.0, terrace_y + 0.90), (span, 0.34, 0.16), bevel=0.014, mat_idx=0, vcol_rgb=(0.97, 0.95, 0.91))
        bmesh.ops.transform(tmp_r, matrix=Matrix.Rotation(yaw, 4, "Z"), verts=tmp_r.verts)
        bmesh.ops.translate(tmp_r, vec=kit.g2b(mid.x, 0.0, mid.z), verts=tmp_r.verts)
        kit.merge_tmp_bm(bm, tmp_r, mat_idx=mats["coping"])
        for bk in (-0.28, 0.0, 0.28):
            bp = mid + seg.normalized() * (bk * span)
            kit.add_bm_lathe(
                bm,
                [(0.10, terrace_y + 0.22), (0.07, terrace_y + 0.34), (0.11, terrace_y + 0.52), (0.065, terrace_y + 0.72), (0.095, terrace_y + 0.82)],
                segments=8, center_b=kit.g2b(bp.x, 0.0, bp.z), mat_idx=mats["ashlar"], smooth=True, vcol_rgb=(0.95, 0.93, 0.89),
            )

    # 5. Central Octagonal Sacred Bell-Shrine Pedestal & Glowing Brass Brazier/Sundial (0, terrace_y, -0.30)
    sx_c, sz_c = 0.0, -0.30
    # 2-step octagonal dais
    kit.add_bm_lathe(
        bm, [(1.92, terrace_y), (1.92, terrace_y + 0.18), (1.46, terrace_y + 0.18), (1.46, terrace_y + 0.36)],
        segments=8, phase_offset=math.radians(22.5), center_b=kit.g2b(sx_c, 0.0, sz_c), mat_idx=mats["coping"], smooth=False, vcol_rgb=(0.96, 0.94, 0.90),
    )
    # Carved limestone pedestal shaft & capital
    kit.add_bm_lathe(
        bm,
        [(0.96, terrace_y + 0.36), (0.82, terrace_y + 0.52), (0.76, terrace_y + 1.42), (0.98, terrace_y + 1.56), (1.02, terrace_y + 1.68)],
        segments=8, phase_offset=math.radians(22.5), center_b=kit.g2b(sx_c, 0.0, sz_c), mat_idx=mats["ashlar"], smooth=False, vcol_rgb=(0.97, 0.95, 0.91),
    )
    _add_flat_band_ring(bm, 0.88, 0.74, 0.045, segments=8, center_b=kit.g2b(sx_c, terrace_y + 1.48, sz_c), mat_idx=mats["brass"], rot_matrix=Matrix.Rotation(math.radians(22.5), 4, "Z"))
    # Ornate brass brazier bowl & dual interlocking celestial sundial rings + glowing ember flame
    kit.add_bm_lathe(
        bm,
        [(0.48, terrace_y + 1.68), (0.78, terrace_y + 1.88), (0.82, terrace_y + 2.02), (0.66, terrace_y + 2.02), (0.40, terrace_y + 1.82)],
        segments=16, center_b=kit.g2b(sx_c, 0.0, sz_c), mat_idx=mats["brass"], smooth=True,
    )
    kit.add_bm_ring_beveled(
        bm, 0.68, 0.60, 0.04, bevel=0.008, segments=24,
        center_b=kit.g2b(sx_c, terrace_y + 2.26, sz_c),
        rot_matrix=Euler((math.radians(62.0), math.radians(18.0), 0.0), "XYZ").to_matrix().to_4x4(),
        mat_idx=mats["brass"], smooth=True,
    )
    kit.add_bm_ring_beveled(
        bm, 0.58, 0.50, 0.035, bevel=0.008, segments=24,
        center_b=kit.g2b(sx_c, terrace_y + 2.26, sz_c),
        rot_matrix=Euler((math.radians(-58.0), math.radians(-24.0), math.radians(40.0)), "XYZ").to_matrix().to_4x4(),
        mat_idx=mats["brass"], smooth=True,
    )
    # Glowing sacred ember flame core (h ~ 2.40m above terrace)
    kit.add_bm_lathe(
        bm,
        [(0.02, terrace_y + 1.84), (0.28, terrace_y + 2.04), (0.22, terrace_y + 2.26), (0.09, terrace_y + 2.44), (0.01, terrace_y + 2.54)],
        segments=12, center_b=kit.g2b(sx_c, 0.0, sz_c), mat_idx=mats["flame"], smooth=True,
    )

    # 6. Flanking Stone Urn Braziers framing terrace entrance
    for sx in (-1.0, 1.0):
        ux, uz = sx * 3.92, 1.88
        kit.add_bm_lathe(
            bm,
            [(0.46, terrace_y), (0.36, terrace_y + 0.14), (0.26, terrace_y + 0.56), (0.44, terrace_y + 0.78), (0.48, terrace_y + 0.90), (0.36, terrace_y + 0.90), (0.22, terrace_y + 0.72)],
            segments=12, center_b=kit.g2b(ux, 0.0, uz), mat_idx=mats["coping"], smooth=True, vcol_rgb=(0.95, 0.93, 0.89),
        )
        _add_flat_band_ring(bm, 0.49, 0.42, 0.03, segments=12, center_b=kit.g2b(ux, terrace_y + 0.84, uz), mat_idx=mats["brass"])
        kit.add_bm_lathe(
            bm, [(0.02, terrace_y + 0.78), (0.18, terrace_y + 0.92), (0.10, terrace_y + 1.08), (0.01, terrace_y + 1.18)],
            segments=8, center_b=kit.g2b(ux, 0.0, uz), mat_idx=mats["flame"], smooth=True,
        )

    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.18, z_bands=[(0.0, 0.45, 0.76, "up"), (terrace_y, terrace_y + 0.24, 0.82, "up")])
    _bake_metal_sheen_vcol(bm, {mats["brass"]})

    obj = kit.finalize_mesh_object(
        "MaroSanctuaryCourtyard", bm, mat_names,
        smooth_sharp_angle_deg=40.0, box_uv_scale=1.8,
        ground_ao_height=0.22, ground_ao_z=0.0, ground_ao_min=0.68,
    )
    _clamp_emission_for_gltf(obj)
    out_path = kit.export_glb([obj], "maro_sanctuary_courtyard.glb", expected_min_y=0.0, min_y_tol=0.01)
    if out_path.stat().st_size > 1024 * 1024:
        raise RuntimeError(f"maro_sanctuary_courtyard.glb exceeds 1.00 MiB ({out_path.stat().st_size} bytes)")


def main() -> None:
    build_guild_hall_body()
    build_guild_hall_roof()
    build_bell_sanctuary_arch()
    build_sanctuary_courtyard()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
