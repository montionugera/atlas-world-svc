"""Phase 2D / Stage 1 Z02: Build 4 clean Genshin/Ghibli organic foliage GLBs (Blender 4.5 LTS).

Outputs into game-client/assets/models/env/maro-clean/:
  - tree_emerald_fluffy.glb   (~9.5m Mediterranean olive-emerald layered oak, min_leaf_y >= 5.02m, -0.08m root toes)
  - tree_blossom_fluffy.glb   (~8.9m asymmetric sweeping sakura blossom tree, min_leaf_y >= 5.02m, -0.08m root toes)
  - bush_emerald_large.glb    (<=0.64m tall x ~1.28m wide multi-cluster emerald bush, min_y=0.000m)
  - bush_blossom_small.glb    (<=0.54m tall x ~0.98m wide flowering bush w/ leaf skirt, min_y=0.000m)
"""

import math
import os
import sys
import traceback
import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _maro_kit_common as kit

# Zoo Sun in Godot (-38 deg X, +42 deg Y) -> light comes from (+0.527, +0.616, +0.585).
# Converted to Blender space (gx, -gz, gy): upper-front-right.
SUN_DIR_B = Vector((0.52, -0.58, 0.62)).normalized()


def _hash01(idx: int, seed: int) -> float:
    x = math.sin(idx * 12.9898 + seed * 78.233) * 43758.5453
    return x - math.floor(x)


def _lerp3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    tc = max(0.0, min(1.0, t))
    return (
        a[0] + (b[0] - a[0]) * tc,
        a[1] + (b[1] - a[1]) * tc,
        a[2] + (b[2] - a[2]) * tc,
    )


def _add_lobe_core(
    bm: bmesh.types.BMesh,
    col_layer,
    center_b: Vector,
    radius: float,
    z_squash: float,
    seed: int,
    vert_normals_out: list[Vector],
    core_col: tuple[float, float, float],
    core_scale: float = 0.15,
    min_z_clamp: float | None = None,
    max_z_clamp: float | None = None,
) -> None:
    """Tiny subdiv=1 deeply buried inner shadow anchor (<=20 tris/mass) with graded Col & radial normals."""
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=1, radius=radius * core_scale)
    bmesh.ops.scale(tmp, vec=(1.0, 0.92, z_squash), verts=tmp.verts)
    vert_cols: dict[bmesh.types.BMVert, tuple[float, float, float, float]] = {}
    for idx_v, v in enumerate(tmp.verts):
        d = v.co.normalized() if v.co.length_squared > 1e-8 else Vector((0.0, 0.0, 1.0))
        bump = 0.90 + 0.18 * _hash01(idx_v, seed + 5)
        v.co *= bump
        v.co += center_b
        if min_z_clamp is not None and v.co.z < min_z_clamp:
            v.co.z = min_z_clamp
        if max_z_clamp is not None and v.co.z > max_z_clamp:
            v.co.z = max_z_clamp

        sun_fac = max(0.0, min(1.0, 0.5 + 0.5 * (0.72 * d.dot(SUN_DIR_B) + 0.28 * d.z)))
        shade = 0.62 + 0.56 * sun_fac
        vert_cols[v] = (
            max(0.0, min(1.0, core_col[0] * shade)),
            max(0.0, min(1.0, core_col[1] * shade)),
            max(0.0, min(1.0, core_col[2] * shade)),
            1.0,
        )

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    vert_map = {}
    nv_cols: dict[bmesh.types.BMVert, tuple[float, float, float, float]] = {}
    for v in tmp.verts:
        nv = bm.verts.new(v.co)
        vert_map[v] = nv
        nv_cols[nv] = vert_cols[v]
        nrm = (v.co - center_b + Vector((0.0, 0.0, 0.18))).normalized()
        vert_normals_out.append(nrm)
    for f in tmp.faces:
        nf = bm.faces.new([vert_map[v] for v in f.verts])
        nf.smooth = True
        for loop in nf.loops:
            loop[col_layer] = nv_cols[loop.vert]
    tmp.free()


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
    mass_center_b: Vector,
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
) -> None:
    """Emit a single cupped 2x2 leaf card without flat-squashing vertices."""
    half_u = width * 0.5
    half_v = height * 0.5
    raw_positions = [[None] * 3 for _ in range(3)]
    min_pz = float("inf")
    max_pz = float("-inf")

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

    z_shift = 0.0
    if min_z_clamp is not None and min_pz < min_z_clamp:
        z_shift += min_z_clamp - min_pz
    if max_z_clamp is not None and max_pz + z_shift > max_z_clamp:
        z_shift -= (max_pz + z_shift) - max_z_clamp

    grid = [[None] * 3 for _ in range(3)]
    uv_u_vals = [1.0, 0.5, 0.0] if flip_u else [0.0, 0.5, 1.0]
    uv_v_vals = [0.0, 0.5, 1.0]

    for gy in range(3):
        for gx in range(3):
            pos = raw_positions[gy][gx] + Vector((0.0, 0.0, z_shift))
            if min_z_clamp is not None and pos.z < min_z_clamp:
                pos.z = min_z_clamp
            if max_z_clamp is not None and pos.z > max_z_clamp:
                pos.z = max_z_clamp
            v = bm.verts.new(pos)
            grid[gy][gx] = v

            # Blend whole-crown radial and local-mass radial normals for cohesive painterly lighting
            crown_n = (pos - crown_center_b).normalized() if (pos - crown_center_b).length > 1e-4 else Vector((0.0, 0.0, 1.0))
            mass_n = (pos - mass_center_b).normalized() if (pos - mass_center_b).length > 1e-4 else Vector((0.0, 0.0, 1.0))
            sphere_nrm = (crown_n * 0.55 + mass_n * 0.45 + Vector((0.0, 0.0, 0.34))).normalized()
            vert_normals_out.append(sphere_nrm)

    for qy in range(2):
        for qx in range(2):
            v00, v10, v11, v01 = grid[qy][qx], grid[qy][qx + 1], grid[qy + 1][qx + 1], grid[qy + 1][qx]
            f = bm.faces.new([v00, v10, v11, v01])
            f.material_index = mat_idx
            f.smooth = True

            for loop, (ix, iy) in zip(f.loops, [(qx, qy), (qx + 1, qy), (qx + 1, qy + 1), (qx, qy + 1)]):
                loop[uv0_layer].uv = (uv_u_vals[ix], uv_v_vals[iy])

                h_sway = max(0.0, min(sway_cap, (loop.vert.co.z - sway_base_z) / max(0.25, max_height_m - sway_base_z)))
                edge_dist = math.sqrt((ix - 1) ** 2 + (iy - 1) ** 2) / math.sqrt(2.0)
                loop[uv2_layer].uv = (h_sway, edge_dist)

                to_v = loop.vert.co - crown_center_b
                depth_t = max(0.0, min(1.0, to_v.length / max(0.4, crown_radius)))
                if is_interior:
                    depth_t *= 0.48
                v_dir = to_v.normalized() if to_v.length > 1e-4 else Vector((0.0, 0.0, 1.0))
                sun_t = max(0.0, min(1.0, 0.5 + 0.5 * v_dir.dot(SUN_DIR_B)))

                grade_t = max(0.0, min(1.0, 0.56 * depth_t + 0.44 * sun_t + cluster_bias))
                if len(col_stops) >= 3:
                    if grade_t < 0.52:
                        col_rgb = _lerp3(col_stops[0], col_stops[1], grade_t / 0.52)
                    else:
                        col_rgb = _lerp3(col_stops[1], col_stops[2], (grade_t - 0.52) / 0.48)
                else:
                    col_rgb = _lerp3(col_stops[0], col_stops[1], grade_t)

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
) -> None:
    """Populate a canopy mass with a denser dark interior layer + irregular asymmetric outer sub-tufts."""
    golden = math.pi * (3.0 - math.sqrt(5.0))

    # 1. Denser shaded interior leaf-card layer wrapping undersides around bough forks
    for i in range(interior_count):
        frac = (i + 0.5) / float(max(1, interior_count))
        cos_t = 0.88 - frac * 1.66  # ~28 deg .. 141 deg (wraps undersides deeply)
        sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
        phi = golden * i + seed * 0.87

        dir_unit = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
        shell_r = radius * (0.42 + 0.26 * _hash01(i, seed + 13))
        card_center = mass_center_b + Vector((dir_unit.x * shell_r, dir_unit.y * shell_r, dir_unit.z * shell_r * z_squash))

        up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_unit.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        tangent_u = dir_unit.cross(up_ref).normalized()
        tangent_v = tangent_u.cross(dir_unit).normalized()

        roll = (_hash01(i, seed + 23) - 0.5) * 2.1
        cr, sr = math.cos(roll), math.sin(roll)
        ax_u = (tangent_u * cr + tangent_v * sr).normalized()
        ax_v = (tangent_v * cr - tangent_u * sr).normalized()

        tilt_u = (_hash01(i, seed + 37) - 0.5) * 0.72
        tilt_v = (_hash01(i, seed + 41) - 0.5) * 0.72
        card_nrm = (dir_unit + ax_u * tilt_u + ax_v * tilt_v).normalized()
        ax_u = card_nrm.cross(ax_v).normalized()
        ax_v = ax_u.cross(card_nrm).normalized()

        base_sz = interior_size_range[0] + (interior_size_range[1] - interior_size_range[0]) * _hash01(i, seed + 53)
        aspect = 0.84 + 0.34 * _hash01(i, seed + 61)
        _emit_card_quad_grid(
            bm, uv0_layer, uv2_layer, col_layer,
            card_center, ax_u, ax_v, card_nrm,
            width=base_sz * aspect,
            height=base_sz / math.sqrt(aspect),
            cup_depth=base_sz * 0.13,
            mass_center_b=mass_center_b,
            crown_center_b=crown_center_b,
            crown_radius=crown_radius,
            max_height_m=max_height_m,
            min_z_clamp=min_z_clamp,
            max_z_clamp=max_z_clamp,
            mat_idx=mat_idx,
            vert_normals_out=vert_normals_out,
            col_stops=col_stops,
            cluster_bias=-0.16 + 0.06 * _hash01(i, seed + 71),
            is_interior=True,
            flip_u=(i % 2 == 1),
            sway_base_z=sway_base_z,
            sway_cap=sway_cap,
        )

    # 2. Sparser sunlit outer leaf-card clusters arranged into irregular asymmetric sub-tufts
    for t_idx, (tuft_offset, tuft_r_scale, tuft_cnt, cluster_idx) in enumerate(sub_tufts):
        tuft_center = mass_center_b + tuft_offset
        tuft_r = radius * tuft_r_scale
        use_cream = (cream_shift_stops is not None) and (cluster_idx % 4 == 1)
        stops = cream_shift_stops if use_cream else col_stops
        cluster_bias = ((cluster_idx % 5) - 2) * 0.035

        for i in range(tuft_cnt):
            frac = (i + 0.5) / float(max(1, tuft_cnt))
            cos_t = 0.97 - frac * 1.38  # ~14 deg .. 114 deg (soft drooping cloud rims wrapping undersides)
            sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
            phi = golden * i + (seed + t_idx * 37) * 1.21

            dir_unit = Vector((sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)).normalized()
            shell_r = tuft_r * (0.68 + 0.36 * _hash01(i, seed + t_idx * 47 + 9))
            card_center = tuft_center + Vector((dir_unit.x * shell_r, dir_unit.y * shell_r, dir_unit.z * shell_r * z_squash))

            up_ref = Vector((0.0, 0.0, 1.0)) if abs(dir_unit.z) < 0.92 else Vector((1.0, 0.0, 0.0))
            tangent_u = dir_unit.cross(up_ref).normalized()
            tangent_v = tangent_u.cross(dir_unit).normalized()

            roll = (_hash01(i, seed + t_idx * 19 + 17) - 0.5) * 2.4
            cr, sr = math.cos(roll), math.sin(roll)
            ax_u = (tangent_u * cr + tangent_v * sr).normalized()
            ax_v = (tangent_v * cr - tangent_u * sr).normalized()

            tilt_u = (_hash01(i, seed + t_idx * 29 + 31) - 0.5) * 0.66
            tilt_v = (_hash01(i, seed + t_idx * 29 + 43) - 0.5) * 0.66
            card_nrm = (dir_unit + ax_u * tilt_u + ax_v * tilt_v).normalized()
            ax_u = card_nrm.cross(ax_v).normalized()
            ax_v = ax_u.cross(card_nrm).normalized()

            base_sz = outer_size_range[0] + (outer_size_range[1] - outer_size_range[0]) * _hash01(i, seed + t_idx * 59 + 11)
            aspect = 0.80 + 0.40 * _hash01(i, seed + t_idx * 67 + 13)
            _emit_card_quad_grid(
                bm, uv0_layer, uv2_layer, col_layer,
                card_center, ax_u, ax_v, card_nrm,
                width=base_sz * aspect,
                height=base_sz / math.sqrt(aspect),
                cup_depth=base_sz * 0.12,
                mass_center_b=mass_center_b,
                crown_center_b=crown_center_b,
                crown_radius=crown_radius,
                max_height_m=max_height_m,
                min_z_clamp=min_z_clamp,
                max_z_clamp=max_z_clamp,
                mat_idx=mat_idx,
                vert_normals_out=vert_normals_out,
                col_stops=stops,
                cluster_bias=cluster_bias + 0.04 * (_hash01(i, seed + t_idx * 73) - 0.5),
                is_interior=False,
                flip_u=((i + t_idx) % 2 == 1),
                sway_base_z=sway_base_z,
                sway_cap=sway_cap,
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
    """Grade bark Col: gentle crevice AO at root valleys & fork crotches (>=0.78) + lifted limb shading (>=0.90)."""
    col_layer = kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    bm.normal_update()

    # Concavity pass on real welded bends
    kit.bake_cavity_and_band_ao(bm, cavity_strength=0.10)

    for f in bm.faces:
        for loop in f.loops:
            v = loop.vert
            p = v.co
            n = v.normal

            # Subtle sunward vs underside limb contrast without crushing shaded bark
            sun_fac = 0.5 + 0.5 * (n.dot(SUN_DIR_B) if n.length_squared > 1e-6 else 0.0)
            limb_tint = _lerp3((0.90, 0.91, 0.95), (1.06, 1.03, 0.98), sun_fac)

            # Root valley & fork crotch crevice darkening (>= 0.78)
            crotch_ao = 1.0
            for cp, rad, min_ao in crotch_points:
                dist = (p - cp).length
                if dist < rad:
                    t = dist / max(rad, 1e-4)
                    s = t * t * (3.0 - 2.0 * t)
                    ao = min_ao + (1.0 - min_ao) * s
                    if ao < crotch_ao:
                        crotch_ao = ao
            crotch_ao = max(0.78, crotch_ao)

            c = loop[col_layer]
            loop[col_layer] = (
                max(0.0, min(1.0, c[0] * limb_tint[0] * crotch_ao)),
                max(0.0, min(1.0, c[1] * limb_tint[1] * crotch_ao)),
                max(0.0, min(1.0, c[2] * limb_tint[2] * crotch_ao)),
                1.0,
            )


def _build_tree_bark(
    trunk_pts: list[tuple[Vector, float]],
    boughs: list[list[tuple[Vector, float]]],
    twigs: list[list[tuple[Vector, float]]],
    root_count: int,
    seed: int,
) -> bpy.types.Object:
    """Build curved tapered trunk, 5 flared buttress roots (r_xy <= 0.92m), 5 boughs, 7 fork twigs with world_flow UVs."""
    bm = bmesh.new()
    kit.ensure_vcol_layer(bm, name="Col", default=(1.0, 1.0, 1.0, 1.0))

    # Trunk with world-flow cylindrical bark UVs (zero box-UV seams)
    kit.add_bm_tube(
        bm,
        [p for p, _ in trunk_pts],
        [r for _, r in trunk_pts],
        segments=14,
        mat_idx=0,
        cap_start=True,
        cap_end=True,
        smooth=True,
        uv_mode="world_flow",
        v_scale_m=1.4,
        u_scale_m=0.8,
        vcol_rgb=(1.0, 1.0, 1.0),
    )

    crotch_points: list[tuple[Vector, float, float]] = []
    base_pt, base_r = trunk_pts[0]

    # 5 flared buttress roots contained cleanly inside r_xy <= 0.92m at z <= 0.25m
    for i in range(root_count):
        ang = (2.0 * math.pi * i) / root_count + 0.24 * (_hash01(i, seed + 3) - 0.5)
        ca, sa = math.cos(ang), math.sin(ang)
        tan_x, tan_y = -sa, ca
        curl = (_hash01(i, seed + 13) - 0.5) * 0.14
        # Reach kept <= 0.80m center + 0.08m tip radius = <= 0.88m <= 0.92m
        reach = 0.72 + 0.08 * _hash01(i, seed + 9)
        pts = [
            Vector((base_pt.x + ca * base_r * 0.40, base_pt.y + sa * base_r * 0.40, 0.74)),
            Vector((base_pt.x + ca * reach * 0.50 + tan_x * curl * 0.4, base_pt.y + sa * reach * 0.50 + tan_y * curl * 0.4, 0.26)),
            Vector((base_pt.x + ca * reach * 0.82 + tan_x * curl * 0.7, base_pt.y + sa * reach * 0.82 + tan_y * curl * 0.7, 0.03)),
            Vector((base_pt.x + ca * reach + tan_x * curl, base_pt.y + sa * reach + tan_y * curl, -0.06)),
        ]
        radii = [base_r * 0.48, base_r * 0.32, base_r * 0.19, 0.08]
        # Clamp radial distance defensively so outer surface <= 0.90m at soil/ground
        for k in range(len(pts)):
            r_xy = math.hypot(pts[k].x, pts[k].y)
            max_c = 0.89 - radii[k]
            if r_xy > max_c and r_xy > 1e-4:
                scale = max_c / r_xy
                pts[k].x *= scale
                pts[k].y *= scale

        kit.add_bm_tube(
            bm, pts, radii,
            segments=9, mat_idx=0, cap_start=True, cap_end=True, smooth=True,
            uv_mode="world_flow", v_scale_m=1.4, u_scale_m=0.8, vcol_rgb=(1.0, 1.0, 1.0),
        )
        # Root valley saddle crotch point between trunk flare and root ridge
        crotch_points.append((pts[1] + Vector((0.0, 0.0, 0.12)), 0.42, 0.78))

    # 5 tapered primary boughs
    for bough in boughs:
        kit.add_bm_tube(
            bm,
            [p for p, _ in bough],
            [r for _, r in bough],
            segments=10,
            mat_idx=0,
            cap_start=True,
            cap_end=True,
            smooth=True,
            uv_mode="world_flow",
            v_scale_m=1.4,
            u_scale_m=0.8,
            vcol_rgb=(1.0, 1.0, 1.0),
        )
        crotch_points.append((bough[0][0] + Vector((0.0, 0.0, 0.10)), 0.44, 0.80))

    # 5+ internal fork twigs
    for twig in twigs:
        kit.add_bm_tube(
            bm,
            [p for p, _ in twig],
            [r for _, r in twig],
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
        crotch_points.append((twig[0][0], 0.28, 0.84))

    for v in bm.verts:
        if v.co.z < -0.088:
            v.co.z = -0.088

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
        ground_ao_min=0.78,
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
    core_scale: float = 0.15,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    bm_core = bmesh.new()
    core_col_layer = kit.ensure_vcol_layer(bm_core, name="Col", default=(1.0, 1.0, 1.0, 1.0))
    core_normals: list[Vector] = []
    for idx, m in enumerate(masses):
        if not m.get("emit_core", False):
            continue
        _add_lobe_core(
            bm_core,
            core_col_layer,
            m["center"],
            m["radius"],
            m["z_squash"],
            seed + idx * 17,
            core_normals,
            core_col=core_col,
            core_scale=core_scale,
            min_z_clamp=min_z_clamp,
            max_z_clamp=max_z_clamp,
        )
    kit.apply_world_box_uv(bm_core, scale_m=2.0)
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


def _assert_tree_contract(
    label: str,
    trunk: bpy.types.Object,
    core: bpy.types.Object,
    cards: bpy.types.Object,
    boughs: list[list[tuple[Vector, float]]],
    twigs: list[list[tuple[Vector, float]]],
    masses: list[dict],
) -> None:
    for obj in (trunk, core, cards):
        _assert_vcol_active(obj)
        if _col_ptp(obj) <= 0.0:
            raise AssertionError(f"{label}: {obj.name} Col ptp == 0.0 (constant VCOL)!")

    leaf_verts = [cards.matrix_world @ v.co for v in cards.data.vertices]
    core_verts = [core.matrix_world @ v.co for v in core.data.vertices]
    leaf_min_x, leaf_max_x = min(v.x for v in leaf_verts), max(v.x for v in leaf_verts)
    leaf_min_y, leaf_max_y = min(v.y for v in leaf_verts), max(v.y for v in leaf_verts)
    leaf_min_z, leaf_max_z = min(v.z for v in leaf_verts), max(v.z for v in leaf_verts)
    core_min_z = min(v.z for v in core_verts)
    core_tris = sum(max(1, len(p.vertices) - 2) for p in core.data.polygons)
    core_ptp = _col_ptp(core)
    root_max_r_xy = max(
        math.hypot((trunk.matrix_world @ v.co).x, (trunk.matrix_world @ v.co).y)
        for v in trunk.data.vertices
        if (trunk.matrix_world @ v.co).z <= 0.50
    )
    trunk_waist_r_xy = max(
        math.hypot((trunk.matrix_world @ v.co).x, (trunk.matrix_world @ v.co).y)
        for v in trunk.data.vertices
        if 0.35 <= (trunk.matrix_world @ v.co).z <= 0.90
    )

    if leaf_min_z < 5.06:
        raise AssertionError(f"{label}: LeafCards min z_blender={leaf_min_z:.3f}m < 5.06m clearance!")
    if core_min_z < 5.50:
        raise AssertionError(f"{label}: CanopyCore min z_blender={core_min_z:.3f}m < 5.50m clearance!")
    for cv in core_verts:
        if not (leaf_min_x < cv.x < leaf_max_x and leaf_min_y < cv.y < leaf_max_y and leaf_min_z < cv.z < leaf_max_z):
            raise AssertionError(f"{label}: CanopyCore vert {cv} not strictly inside LeafCards AABB!")
    if core_tris > 160:
        raise AssertionError(f"{label}: CanopyCore tris={core_tris} exceeds 160 tri limit!")
    if core_ptp <= 0.15:
        raise AssertionError(f"{label}: CanopyCore Col ptp={core_ptp:.4f} <= 0.15!")
    if root_max_r_xy > 0.92:
        raise AssertionError(f"{label}: Buttress root max r_xy={root_max_r_xy:.3f}m > 0.92m planter limit!")
    if trunk_waist_r_xy > 0.52:
        raise AssertionError(f"{label}: Trunk base r_xy={trunk_waist_r_xy:.3f}m > 0.52m!")

    for bi, bough in enumerate(boughs):
        if len(bough) < 6:
            raise AssertionError(f"{label}: bough[{bi}] has {len(bough)} pts < 6!")
        if bough[-1][0].z < 5.50:
            raise AssertionError(f"{label}: bough[{bi}] tip z={bough[-1][0].z:.3f}m < 5.50m!")

    for ti, twig in enumerate(twigs):
        tip = twig[-1][0]
        if tip.z < 5.65:
            raise AssertionError(f"{label}: twig[{ti}] tip z={tip.z:.3f}m < 5.65m!")
        inside_any = any(
            (tip - m["center"]).length <= m["radius"] * 0.78
            for m in masses
        )
        if not inside_any:
            raise AssertionError(f"{label}: twig[{ti}] tip {tip} protrudes outside foliage masses!")

    print(
        f"[ASSERT OK] {label}: leaf_min_z={leaf_min_z:.3f}m, span_x={leaf_min_x:.2f}..{leaf_max_x:.2f}, "
        f"span_y={leaf_min_y:.2f}..{leaf_max_y:.2f}, span_z={leaf_min_z:.2f}..{leaf_max_z:.2f}, "
        f"core_min_z={core_min_z:.3f}m, core_tris={core_tris}, core_ptp={core_ptp:.4f}, root_max_r_xy={root_max_r_xy:.3f}m"
    )


def _assert_bush_contract(
    label: str,
    core: bpy.types.Object,
    cards: bpy.types.Object,
    max_allowed_z: float,
) -> None:
    for obj in (core, cards):
        _assert_vcol_active(obj)
        if _col_ptp(obj) <= 0.0:
            raise AssertionError(f"{label}: {obj.name} Col ptp == 0.0 (constant VCOL)!")

    core_ptp = _col_ptp(core)
    if core_ptp <= 0.15:
        raise AssertionError(f"{label}: CanopyCore Col ptp={core_ptp:.4f} <= 0.15!")

    zs = [(o.matrix_world @ v.co).z for o in (core, cards) for v in o.data.vertices]
    xs = [(o.matrix_world @ v.co).x for o in (core, cards) for v in o.data.vertices]
    ys = [(o.matrix_world @ v.co).y for o in (core, cards) for v in o.data.vertices]
    min_z, max_z = min(zs), max(zs)
    width_x = max(xs) - min(xs)
    width_y = max(ys) - min(ys)

    if abs(min_z) > 0.005:
        raise AssertionError(f"{label}: min_z={min_z:.4f}m != 0.0m!")
    if max_z > max_allowed_z or max_z > 0.65:
        raise AssertionError(f"{label}: max_z={max_z:.4f}m exceeds {max_allowed_z:.2f}m!")
    print(f"[ASSERT OK] {label}: z={min_z:.3f}..{max_z:.3f}m, core_ptp={core_ptp:.4f}, footprint={width_x:.2f}m x {width_y:.2f}m")


def build_tree_emerald() -> None:
    """Billowing asymmetric painterly oak (~10.0m, >=5.06m clearance, 9 interlocking masses)."""
    kit.reset_scene()
    trunk_pts = [
        (Vector((0.00, 0.00, -0.08)), 0.47),
        (Vector((0.04, -0.02, 0.22)), 0.40),
        (Vector((0.16, -0.08, 0.90)), 0.31),
        (Vector((0.12, -0.04, 1.85)), 0.27),
        (Vector((-0.04, 0.03, 2.85)), 0.24),
        (Vector((-0.10, 0.06, 3.85)), 0.21),
        (Vector((-0.10, 0.06, 4.75)), 0.18),
    ]
    boughs = [
        # Bough 0: Curved sweeping East-SE shelf (z=2.75m departure)
        [
            (Vector((0.020, 0.000, 2.75)), 0.210),
            (Vector((0.580, -0.100, 3.22)), 0.172),
            (Vector((1.180, -0.240, 3.85)), 0.132),
            (Vector((1.740, -0.380, 4.58)), 0.100),
            (Vector((2.120, -0.480, 5.28)), 0.080),
            (Vector((2.350, -0.550, 5.82)), 0.064),
        ],
        # Bough 1: Curved higher West-NW counter-shelf (z=3.85m departure)
        [
            (Vector((-0.100, 0.060, 3.85)), 0.210),
            (Vector((-0.620, 0.180, 4.30)), 0.174),
            (Vector((-1.220, 0.340, 4.92)), 0.134),
            (Vector((-1.760, 0.500, 5.62)), 0.102),
            (Vector((-2.100, 0.620, 6.22)), 0.080),
            (Vector((-2.320, 0.720, 6.62)), 0.066),
        ],
        # Bough 2: Curved South-SW forward limb (z=3.45m departure)
        [
            (Vector((-0.060, 0.040, 3.45)), 0.208),
            (Vector((-0.240, -0.400, 3.92)), 0.168),
            (Vector((-0.460, -0.920, 4.55)), 0.128),
            (Vector((-0.660, -1.360, 5.22)), 0.098),
            (Vector((-0.780, -1.660, 5.78)), 0.078),
            (Vector((-0.850, -1.820, 6.18)), 0.064),
        ],
        # Bough 3: Curved high NE back limb (z=4.45m departure)
        [
            (Vector((-0.100, 0.060, 4.45)), 0.205),
            (Vector((0.160, 0.420, 4.98)), 0.166),
            (Vector((0.440, 0.840, 5.66)), 0.128),
            (Vector((0.700, 1.220, 6.38)), 0.096),
            (Vector((0.880, 1.480, 6.98)), 0.078),
            (Vector((1.000, 1.640, 7.40)), 0.064),
        ],
        # Bough 4: Curved offset apex leader (z=4.75m departure)
        [
            (Vector((-0.100, 0.060, 4.75)), 0.195),
            (Vector((-0.180, 0.120, 5.48)), 0.160),
            (Vector((-0.260, 0.140, 6.26)), 0.130),
            (Vector((-0.320, 0.140, 7.05)), 0.102),
            (Vector((-0.360, 0.120, 7.78)), 0.082),
            (Vector((-0.400, 0.100, 8.38)), 0.066),
        ],
    ]
    twigs = [
        # Internal supporting twigs terminating strictly inside 0.78 * m["radius"] of m5, m0, m2, m4, m3
        [(Vector((-0.360, 0.120, 7.78)), 0.072), (Vector((-0.370, 0.110, 8.15)), 0.048), (Vector((-0.380, 0.100, 8.48)), 0.028)],
        [(Vector((1.740, -0.380, 4.58)), 0.070), (Vector((1.980, -0.440, 5.38)), 0.046), (Vector((2.180, -0.500, 6.08)), 0.028)],
        [(Vector((-1.760, 0.500, 5.62)), 0.072), (Vector((-1.980, 0.600, 6.20)), 0.048), (Vector((-2.160, 0.680, 6.72)), 0.028)],
        [(Vector((0.700, 1.220, 6.38)), 0.070), (Vector((0.840, 1.440, 6.98)), 0.046), (Vector((0.960, 1.600, 7.48)), 0.028)],
        [(Vector((-0.660, -1.360, 5.22)), 0.068), (Vector((-0.750, -1.580, 5.82)), 0.046), (Vector((-0.820, -1.760, 6.32)), 0.028)],
    ]
    trunk = _build_tree_bark(trunk_pts, boughs, twigs, root_count=5, seed=11)

    # 9 interlocking billowing painterly oak masses (z_squash = 0.64..0.75)
    masses = [
        # m_collar: Central lower fork bridge
        {
            "center": Vector((-0.05, -0.22, 6.32)),
            "radius": 1.62,
            "z_squash": 0.66,
            "interior_count": 16,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.28, -0.20, 0.16)), 0.84, 11, 24),
                (Vector((-0.34, 0.12, 0.20)), 0.78, 10, 25),
                (Vector((0.06, -0.38, -0.04)), 0.72, 9, 26),
            ],
        },
        # m0: Low East Shelf
        {
            "center": Vector((2.15, -0.50, 6.45)),
            "radius": 1.78,
            "z_squash": 0.66,
            "interior_count": 18,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.18, -0.08, 0.16)), 0.88, 13, 0),
                (Vector((0.52, -0.22, -0.02)), 0.74, 12, 1),
                (Vector((-0.40, 0.22, 0.08)), 0.70, 11, 2),
                (Vector((0.14, -0.44, 0.08)), 0.68, 11, 3),
            ],
        },
        # m1: Low East Outer Shoulder
        {
            "center": Vector((3.25, -0.78, 6.38)),
            "radius": 1.24,
            "z_squash": 0.64,
            "interior_count": 11,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.16, -0.06, 0.12)), 0.86, 10, 4),
                (Vector((0.40, -0.18, -0.02)), 0.72, 9, 5),
                (Vector((-0.24, 0.16, 0.06)), 0.68, 9, 6),
            ],
        },
        # m2: Mid-West Counter-Island
        {
            "center": Vector((-2.15, 0.68, 6.98)),
            "radius": 1.80,
            "z_squash": 0.70,
            "interior_count": 18,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.18, 0.08, 0.16)), 0.88, 13, 7),
                (Vector((-0.52, 0.22, -0.02)), 0.74, 12, 8),
                (Vector((0.40, -0.24, 0.08)), 0.70, 11, 9),
                (Vector((-0.20, -0.42, 0.08)), 0.68, 11, 10),
            ],
        },
        # m_west_tip: Mid-West Outer Shoulder
        {
            "center": Vector((-3.18, 0.92, 6.72)),
            "radius": 1.18,
            "z_squash": 0.64,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.16, 0.06, 0.12)), 0.84, 10, 27),
                (Vector((-0.38, 0.18, -0.02)), 0.72, 9, 28),
                (Vector((0.20, -0.14, 0.06)), 0.66, 8, 29),
            ],
        },
        # m3: South-SW Foreground Shelf
        {
            "center": Vector((-0.82, -1.78, 6.55)),
            "radius": 1.55,
            "z_squash": 0.66,
            "interior_count": 14,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.06, -0.14, 0.14)), 0.86, 12, 11),
                (Vector((-0.42, -0.32, -0.02)), 0.72, 11, 12),
                (Vector((0.40, -0.22, 0.06)), 0.68, 10, 13),
            ],
        },
        # m4: NE Back Shelf
        {
            "center": Vector((0.98, 1.62, 7.62)),
            "radius": 1.60,
            "z_squash": 0.70,
            "interior_count": 15,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.08, 0.16, 0.16)), 0.86, 12, 14),
                (Vector((0.42, 0.34, -0.02)), 0.72, 11, 15),
                (Vector((-0.38, 0.20, 0.06)), 0.68, 10, 16),
            ],
        },
        # m5: High Asymmetric Apex
        {
            "center": Vector((-0.38, 0.10, 8.48)),
            "radius": 1.94,
            "z_squash": 0.75,
            "interior_count": 20,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.22, 0.10, 0.20)), 0.90, 14, 17),
                (Vector((-0.50, -0.26, 0.02)), 0.74, 12, 18),
                (Vector((0.32, 0.40, 0.08)), 0.72, 11, 19),
                (Vector((0.28, -0.32, 0.16)), 0.70, 11, 20),
            ],
        },
        # m6: Upper Crest Shoulder
        {
            "center": Vector((0.82, -0.30, 8.85)),
            "radius": 1.38,
            "z_squash": 0.68,
            "interior_count": 12,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.14, -0.08, 0.14)), 0.86, 11, 21),
                (Vector((0.38, -0.18, 0.02)), 0.74, 10, 22),
                (Vector((-0.20, 0.18, 0.06)), 0.68, 9, 23),
            ],
        },
    ]

    oak_col_stops = [
        (0.36, 0.56, 0.46),  # cool shaded olive-teal underside
        (0.76, 0.92, 0.62),  # sunlit chartreuse-emerald midtone
        (1.00, 1.00, 0.78),  # warm golden-green sunward tips
    ]
    core, cards = _build_canopy_for_masses(
        masses=masses,
        core_mat="mat_canopy_core_emerald",
        core_col=(0.48, 0.72, 0.48),
        leaf_mat_list=[("mat_foliage_emerald", 0)],
        interior_size_range=(0.82, 1.16),
        outer_size_range=(1.02, 1.52),
        crown_center_b=Vector((0.02, 0.00, 7.25)),
        crown_radius=4.30,
        max_height_m=10.6,
        min_z_clamp=5.065,
        max_z_clamp=None,
        seed=101,
        col_stops=oak_col_stops,
        sway_base_z=1.5,
        sway_cap=1.0,
        core_scale=0.14,
    )

    _assert_tree_contract("tree_emerald_fluffy", trunk, core, cards, boughs, twigs, masses)
    kit.export_glb([trunk, core, cards], "tree_emerald_fluffy.glb", expected_min_y=-0.08, min_y_tol=0.025)


def build_tree_blossom() -> None:
    """Airy sweeping layered sakura (~9.8m, >=5.06m clearance, 8 layered masses)."""
    kit.reset_scene()
    trunk_pts = [
        (Vector((0.00, 0.00, -0.08)), 0.44),
        (Vector((-0.10, 0.02, 0.22)), 0.37),
        (Vector((-0.22, 0.04, 0.92)), 0.27),
        (Vector((-0.48, 0.07, 1.45)), 0.25),
        (Vector((0.05, 0.03, 2.25)), 0.23),
        (Vector((0.68, -0.02, 3.05)), 0.21),
        (Vector((1.15, -0.04, 3.85)), 0.18),
    ]
    boughs = [
        # Bough 0: Low far-east cascade (z=2.60m departure)
        [
            (Vector((0.350, -0.010, 2.60)), 0.210),
            (Vector((0.950, 0.060, 3.35)), 0.168),
            (Vector((1.580, 0.120, 4.10)), 0.128),
            (Vector((2.120, 0.180, 4.78)), 0.096),
            (Vector((2.520, 0.220, 5.26)), 0.076),
            (Vector((2.780, 0.220, 5.58)), 0.062),
        ],
        # Bough 1: West counter-limb (z=3.30m departure)
        [
            (Vector((0.850, 0.000, 3.30)), 0.205),
            (Vector((0.280, 0.140, 3.96)), 0.164),
            (Vector((-0.320, 0.280, 4.62)), 0.126),
            (Vector((-0.880, 0.400, 5.24)), 0.094),
            (Vector((-1.340, 0.480, 5.76)), 0.075),
            (Vector((-1.650, 0.520, 6.15)), 0.062),
        ],
        # Bough 2: SE drooping limb (z=3.70m departure)
        [
            (Vector((1.050, -0.040, 3.70)), 0.198),
            (Vector((1.180, -0.420, 4.30)), 0.158),
            (Vector((1.300, -0.840, 4.88)), 0.122),
            (Vector((1.420, -1.220, 5.38)), 0.092),
            (Vector((1.500, -1.480, 5.76)), 0.074),
            (Vector((1.550, -1.650, 6.05)), 0.062),
        ],
        # Bough 3: NW back limb (z=4.20m departure from upper leader)
        [
            (Vector((1.120, -0.050, 4.20)), 0.182),
            (Vector((0.780, 0.340, 4.88)), 0.148),
            (Vector((0.420, 0.720, 5.58)), 0.118),
            (Vector((0.080, 1.020, 6.24)), 0.090),
            (Vector((-0.180, 1.220, 6.84)), 0.072),
            (Vector((-0.350, 1.350, 7.35)), 0.060),
        ],
        # Bough 4: Sweeping upper leader (continues trunk from z=3.85m)
        [
            (Vector((1.150, -0.040, 3.85)), 0.180),
            (Vector((1.060, -0.080, 4.75)), 0.150),
            (Vector((0.960, -0.120, 5.65)), 0.124),
            (Vector((0.880, -0.160, 6.55)), 0.100),
            (Vector((0.840, -0.190, 7.42)), 0.080),
            (Vector((0.820, -0.220, 8.25)), 0.064),
        ],
    ]
    twigs = [
        # Internal supporting twigs terminating strictly inside 0.78 * m["radius"] of m0, m2, m4, m5, m6
        [(Vector((2.120, 0.180, 4.78)), 0.068), (Vector((2.360, 0.180, 5.32)), 0.046), (Vector((2.560, 0.160, 5.74)), 0.028)],
        [(Vector((-0.880, 0.400, 5.24)), 0.068), (Vector((-1.240, 0.450, 5.86)), 0.046), (Vector((-1.540, 0.480, 6.36)), 0.028)],
        [(Vector((0.080, 1.020, 6.24)), 0.066), (Vector((-0.080, 1.160, 6.92)), 0.044), (Vector((-0.220, 1.260, 7.46)), 0.028)],
        [(Vector((0.880, -0.160, 6.55)), 0.068), (Vector((1.060, -0.020, 6.94)), 0.046), (Vector((1.200, 0.080, 7.26)), 0.028)],
        [(Vector((0.840, -0.190, 7.42)), 0.070), (Vector((0.800, -0.210, 8.05)), 0.046), (Vector((0.760, -0.220, 8.56)), 0.028)],
    ]
    trunk = _build_tree_bark(trunk_pts, boughs, twigs, root_count=5, seed=23)

    # 8 sweeping horizontal-tiered sakura cloud masses (z_squash = 0.56..0.64)
    masses = [
        # m_fork: Central trunk-transition fork bridge
        {
            "center": Vector((0.58, -0.04, 6.20)),
            "radius": 1.46,
            "z_squash": 0.58,
            "interior_count": 13,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.42, -0.18, 0.14)), 0.84, 10, 25),  # cream cluster
                (Vector((0.46, 0.22, 0.08)), 0.76, 9, 26),
                (Vector((-0.18, -0.44, -0.04)), 0.70, 9, 27),
            ],
        },
        # m0: Far-East Shelf
        {
            "center": Vector((2.58, 0.16, 5.95)),
            "radius": 1.66,
            "z_squash": 0.56,
            "interior_count": 15,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.40, 0.10, 0.12)), 0.86, 12, 0),
                (Vector((0.64, 0.22, -0.04)), 0.74, 11, 1),     # cream cluster
                (Vector((-0.48, -0.26, 0.06)), 0.68, 10, 2),
            ],
        },
        # m1: East Drooping Cascade Tip
        {
            "center": Vector((3.48, -0.12, 5.82)),
            "radius": 1.22,
            "z_squash": 0.56,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.38, -0.12, 0.08)), 0.84, 10, 3),
                (Vector((0.56, -0.20, -0.06)), 0.70, 9, 5),    # cream cluster
                (Vector((-0.38, 0.22, 0.04)), 0.66, 8, 4),
            ],
        },
        # m2: West Counter-Cloud
        {
            "center": Vector((-1.58, 0.46, 6.48)),
            "radius": 1.64,
            "z_squash": 0.58,
            "interior_count": 15,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.42, 0.12, 0.14)), 0.86, 12, 6),
                (Vector((-0.64, 0.24, -0.02)), 0.74, 11, 9),   # cream cluster
                (Vector((0.46, -0.24, 0.06)), 0.68, 10, 8),
            ],
        },
        # m3: SE Mid Tier
        {
            "center": Vector((1.42, -1.50, 6.38)),
            "radius": 1.44,
            "z_squash": 0.58,
            "interior_count": 13,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.24, -0.36, 0.12)), 0.84, 11, 7),
                (Vector((0.54, -0.38, -0.02)), 0.72, 10, 10),
                (Vector((-0.44, 0.24, 0.06)), 0.66, 9, 13),    # cream cluster
            ],
        },
        # m4: NW Back Tier
        {
            "center": Vector((-0.24, 1.24, 7.55)),
            "radius": 1.48,
            "z_squash": 0.60,
            "interior_count": 14,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.24, 0.36, 0.14)), 0.86, 11, 12),
                (Vector((-0.56, 0.38, -0.02)), 0.72, 10, 14),
                (Vector((0.46, 0.20, 0.06)), 0.68, 9, 17),     # cream cluster
            ],
        },
        # m5: Mid-East Bridge
        {
            "center": Vector((1.20, 0.08, 7.28)),
            "radius": 1.48,
            "z_squash": 0.60,
            "interior_count": 14,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.40, -0.14, 0.14)), 0.86, 11, 15),
                (Vector((0.58, -0.26, 0.00)), 0.72, 10, 16),
                (Vector((-0.42, 0.24, 0.08)), 0.68, 9, 18),
            ],
        },
        # m6: High Leaning Apex
        {
            "center": Vector((0.74, -0.20, 8.58)),
            "radius": 1.76,
            "z_squash": 0.64,
            "interior_count": 17,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.38, 0.18, 0.16)), 0.88, 13, 21),   # cream cluster
                (Vector((0.62, -0.28, 0.20)), 0.78, 12, 22),
                (Vector((0.26, 0.44, 0.04)), 0.70, 11, 23),
                (Vector((0.58, -0.40, -0.08)), 0.70, 11, 24),
            ],
        },
    ]

    sakura_pink_stops = [
        (0.68, 0.56, 0.70),  # cool lavender-rose shaded underside
        (0.95, 0.82, 0.86),  # soft pastel sakura midtone
        (1.00, 0.96, 0.95),  # creamy sunlit blossom crest
    ]
    sakura_cream_stops = [
        (0.72, 0.60, 0.72),  # cool shaded blush underside
        (0.99, 0.88, 0.88),  # warm petal blush
        (1.00, 0.97, 0.92),  # airy cream blossom cluster
    ]
    core, cards = _build_canopy_for_masses(
        masses=masses,
        core_mat="mat_canopy_core_blossom",
        core_col=(0.92, 0.72, 0.80),
        leaf_mat_list=[("mat_foliage_blossom", 0)],
        interior_size_range=(0.80, 1.12),
        outer_size_range=(1.02, 1.48),
        crown_center_b=Vector((0.85, -0.05, 6.95)),
        crown_radius=4.10,
        max_height_m=9.8,
        min_z_clamp=5.065,
        max_z_clamp=None,
        seed=202,
        col_stops=sakura_pink_stops,
        cream_shift_stops=sakura_cream_stops,
        sway_base_z=1.5,
        sway_cap=1.0,
        core_scale=0.14,
    )

    _assert_tree_contract("tree_blossom_fluffy", trunk, core, cards, boughs, twigs, masses)
    kit.export_glb([trunk, core, cards], "tree_blossom_fluffy.glb", expected_min_y=-0.08, min_y_tol=0.025)


def _clamp_bush_grounded(objs: list[bpy.types.Object]) -> None:
    min_z = min((o.matrix_world @ v.co).z for o in objs for v in o.data.vertices)
    if abs(min_z) > 1e-4:
        for o in objs:
            for v in o.data.vertices:
                v.co.z -= min_z


def build_bush_emerald_large() -> None:
    """Low organic asymmetric emerald shrub (max_y <= 0.62m, width ~1.35m, min_y=0.0)."""
    kit.reset_scene()
    masses = [
        {
            "center": Vector((-0.05, 0.04, 0.28)),
            "radius": 0.41,
            "z_squash": 0.60,
            "interior_count": 12,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.02, 0.02, 0.06)), 0.88, 9, 0),
                (Vector((-0.12, -0.09, -0.02)), 0.72, 6, 1),
            ],
        },
        {
            "center": Vector((-0.31, -0.06, 0.22)),
            "radius": 0.31,
            "z_squash": 0.56,
            "interior_count": 10,
            "emit_core": True,
            "sub_tufts": [
                (Vector((-0.06, 0.02, 0.04)), 0.86, 8, 2),
                (Vector((0.04, -0.08, -0.02)), 0.68, 5, 3),
            ],
        },
        {
            "center": Vector((0.28, -0.09, 0.19)),
            "radius": 0.28,
            "z_squash": 0.54,
            "interior_count": 9,
            "emit_core": True,
            "sub_tufts": [
                (Vector((0.06, -0.03, 0.04)), 0.86, 8, 4),
                (Vector((-0.04, 0.06, -0.02)), 0.68, 5, 5),
            ],
        },
        {
            "center": Vector((0.14, 0.16, 0.24)),
            "radius": 0.29,
            "z_squash": 0.58,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.04, 0.04, 0.03)), 0.84, 7, 6),
            ],
        },
    ]
    oak_col_stops = [
        (0.50, 0.70, 0.48),
        (0.76, 0.92, 0.62),
        (1.00, 1.00, 0.78),
    ]
    core, cards = _build_canopy_for_masses(
        masses=masses,
        core_mat="mat_canopy_core_emerald",
        core_col=(0.48, 0.72, 0.48),
        leaf_mat_list=[("mat_foliage_emerald", 0)],
        interior_size_range=(0.24, 0.34),
        outer_size_range=(0.28, 0.42),
        crown_center_b=Vector((-0.02, 0.01, 0.24)),
        crown_radius=0.68,
        max_height_m=0.62,
        min_z_clamp=0.01,
        max_z_clamp=0.62,
        seed=303,
        col_stops=oak_col_stops,
        sway_base_z=0.08,
        sway_cap=0.42,
        core_scale=0.14,
    )
    _clamp_bush_grounded([core, cards])
    _assert_bush_contract("bush_emerald_large", core, cards, max_allowed_z=0.62)
    kit.export_glb([core, cards], "bush_emerald_large.glb", expected_min_y=0.0, min_y_tol=0.01)


def build_bush_blossom_small() -> None:
    """Low asymmetric flowering sakura shrub with emerald leaf skirt (max_y <= 0.52m, width ~1.02m, min_y=0.0)."""
    kit.reset_scene()
    sakura_pink_stops = [
        (0.84, 0.62, 0.72),
        (0.98, 0.80, 0.86),
        (1.00, 0.94, 0.94),
    ]
    sakura_cream_stops = [
        (0.86, 0.66, 0.74),
        (0.99, 0.88, 0.88),
        (1.00, 0.97, 0.92),
    ]
    emerald_skirt_stops = [
        (0.50, 0.70, 0.48),
        (0.74, 0.88, 0.60),
        (0.96, 0.98, 0.76),
    ]
    masses = [
        {
            "center": Vector((-0.14, 0.05, 0.24)),
            "radius": 0.29,
            "z_squash": 0.58,
            "interior_count": 9,
            "emit_core": True,
            "mat_idx": 0,
            "sub_tufts": [
                (Vector((-0.03, 0.02, 0.05)), 0.88, 8, 0),
                (Vector((0.05, -0.06, -0.01)), 0.70, 5, 1),  # cream shift
            ],
        },
        {
            "center": Vector((0.18, -0.05, 0.19)),
            "radius": 0.25,
            "z_squash": 0.56,
            "interior_count": 8,
            "emit_core": True,
            "mat_idx": 0,
            "sub_tufts": [
                (Vector((0.04, -0.03, 0.04)), 0.86, 7, 2),
                (Vector((-0.04, 0.05, -0.01)), 0.68, 5, 3),
            ],
        },
        {
            "center": Vector((0.03, 0.13, 0.21)),
            "radius": 0.23,
            "z_squash": 0.58,
            "interior_count": 6,
            "emit_core": False,
            "mat_idx": 0,
            "sub_tufts": [
                (Vector((0.02, 0.04, 0.03)), 0.84, 6, 5),  # cream shift
            ],
        },
        {
            "center": Vector((0.02, -0.02, 0.13)),
            "radius": 0.36,
            "z_squash": 0.50,
            "interior_count": 7,
            "emit_core": False,
            "mat_idx": 1,
            "col_stops": emerald_skirt_stops,
            "sub_tufts": [
                (Vector((-0.04, -0.03, -0.02)), 0.90, 6, 4),
                (Vector((0.06, 0.03, -0.02)), 0.84, 5, 6),
            ],
        },
    ]
    core, cards = _build_canopy_for_masses(
        masses=masses,
        core_mat="mat_canopy_core_blossom",
        core_col=(0.92, 0.72, 0.80),
        leaf_mat_list=[("mat_foliage_blossom", 0), ("mat_foliage_emerald", 1)],
        interior_size_range=(0.20, 0.29),
        outer_size_range=(0.23, 0.35),
        crown_center_b=Vector((0.01, 0.01, 0.20)),
        crown_radius=0.52,
        max_height_m=0.52,
        min_z_clamp=0.01,
        max_z_clamp=0.52,
        seed=404,
        col_stops=sakura_pink_stops,
        cream_shift_stops=sakura_cream_stops,
        sway_base_z=0.06,
        sway_cap=0.38,
        core_scale=0.14,
    )
    _clamp_bush_grounded([core, cards])
    _assert_bush_contract("bush_blossom_small", core, cards, max_allowed_z=0.52)
    kit.export_glb([core, cards], "bush_blossom_small.glb", expected_min_y=0.0, min_y_tol=0.01)


def main() -> None:
    build_tree_emerald()
    build_tree_blossom()
    build_bush_emerald_large()
    build_bush_blossom_small()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
