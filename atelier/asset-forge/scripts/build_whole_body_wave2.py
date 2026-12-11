"""F-403 Wave 2 whole-body hero outfits: the mouthless scout head on the two owner Meshy hero bodies.

Run after `build_whole_body_pilot.py --only elf_f_hearthbloom_scout`. Per hero:
  - build_formula_b_character.py (formula_b_linde.json outfit entries, renamed) cuts the Meshy head at the collar,
    scales feet-to-collar under the base neck joint (scale_anchor height), COLLAPSE-decimates keeping the Meshy UVs,
    re-tints the skin to the face tone, ARMATURE_AUTO-binds onto the 24 master joints (+ sec_hem_* chains, rigid
    locks) and seats the neck stump flush inside the base face neck;
  - the scout's head (Face + Head_SKIN: sealed, inpainted mouth, capped scalp, 5 eye morphs, canonical Face UVs)
    is cut just above the face rim, the hero body just under it (dropping formula B's NECK_SKIN stump and fixing
    its smeared collar UVs), and the two neck rings are resampled to one count and bridged into one surface.
The three outfits merge into elf_f_whole_body.slots.json; each hero must pass validate.mjs --kind wholeBodyOutfit.
Meshy sources are private inputs: outputs go only to the gitignored studio-cache.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_whole_body_wave2.py -- \
      --cache-dir game-client/studio-cache [--glaze-src <glb>] [--vanguard-src <glb>] --sheet <png> \\
      [--formula-b-dir <dir>]
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
FORGE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from build_elf_modular_hero import EXPRESSIONS, rest_parity, rest_pose, smoothstep  # noqa: E402
from build_whole_body_pilot import (  # noqa: E402
    BASE, HAIRS, RIGHTS, SLOTS, image_of, import_glb, merge_slots, mouth_defects, outfit_slot, pixels, read_json,
    render_sheet, reset, save_png, self_check)

SCOUT = "elf_f_hearthbloom_scout"
REVIEWS = "/Users/pasitnusso/OpenBot/Shared/reviews/atlas-world-svc"
# hero slug -> (formula_b_linde.json outfit entry, default Meshy source, COLLAPSE target)
HEROES = {
    "elf_f_glaze_singer": ("outfit_elf_hearthbloom_scout",
                           f"{REVIEWS}/formula-b-pilot/gate0-glaze-singer-robe/meshy-glaze-singer-robe-v1.glb", 5000),
    "elf_f_silvercrest_vanguard": ("outfit_elf_silvercrest_vanguard",
                                   f"{REVIEWS}/wave3a-outfit-ref-plates/meshy-r1/"
                                   "Meshy_AI_Azure_Vanguard_20261209_texture.glb", 6500),
}
HERO_RIGHTS = ("owner-generated Meshy AI hero outfit (private input, never committed, not CC0) on the CC0 VRoid "
               f"head of {SCOUT}; F-403 build_whole_body_wave2.py")
HEAD_MATERIALS = ("Face", "Head_SKIN", "Body_SKIN")  # the donor neck runs on into Body_SKIN
NECK_BAND_R = 0.06  # the neck (stump, collar walls and donor column) lies within this of the neck axis
BODY_CUT_BELOW_RIM_M = 0.002  # formula B paints the stump NECK_SKIN from this far under the face rim up: cut here
NECK_BRIDGE_M = 0.042  # the head is cut this far above the body ring, in the donor neck column (its trapezius flares out under ~1.15 m)
BRIDGE_ROWS = 6  # quad rows up the bridge: an eased loft that bends with the neck joint inside it
UV_JUMP = 0.05  # a bridge face whose head ring texels spread wider than this straddles a UV seam
BRIDGE_LEAN = 0.6  # the bridge's widest radial step per unit of its height (~31 deg off vertical): no ledge
SMEAR_DENSITY = 0.4  # a collar face squeezed under this share of the median texel density is a smear sliver
STRIP_LO = 1012 / 1024  # build_formula_b_character.py STRIP_LO: atlas texels at or past this are its NECK_SKIN strip
PIVOT_XZ_M, PIVOT_MARGIN_M = 0.1, 0.003  # validate.mjs PIVOT_XZ_TOLERANCE
HEM_Y0_M = 0.12  # fit_footprint squeezes the hem only behind this (Blender +Y is the back)


def hero_recipe(recipe, sources, collapse):
    """formula_b_linde.json reduced to the two heroes under their whole-body names: no hair, capelet or alias."""
    out = dict(recipe, hair={}, slotsJson="formula_b.slots.json", report="formula_b_report.json",
               baseGlb=os.path.join("..", recipe["baseGlb"]), outfits={})
    for name, (entry, _, _) in HEROES.items():
        o = {k: v for k, v in recipe["outfits"][entry].items() if k not in ("aliases", "capelet")}
        out["outfits"][name] = dict(o, source=sources[name], collapseTris=collapse[name])
    return out


def ring_params(xy):
    """A closed 2D ring's vertex order (counter-clockwise seen from above, from its front-most, lowest-y, vertex) and
    each ordered vertex's arc-length fraction, ascending from 0."""
    n = len(xy)
    area = sum(xy[i - 1][0] * xy[i][1] - xy[i][0] * xy[i - 1][1] for i in range(n))
    order = list(range(n)) if area > 0 else list(range(n))[::-1]
    k = order.index(min(order, key=lambda i: xy[i][1]))
    order = order[k:] + order[:k]
    seg = [math.dist(xy[order[i]], xy[order[(i + 1) % n]]) for i in range(n)]
    fr = [0.0]
    for d in seg[:-1]:
        fr.append(fr[-1] + d / sum(seg))
    return order, fr


def ring_cuts(src, dst, eps=1e-4):
    """For each edge of a ring whose vertices sit at arc fractions `src` (ascending from 0), the fractions along that
    edge where a vertex of the other ring (`dst`) falls, skipping any within `eps` of a src vertex. Cutting both rings
    so gives each a vertex at every fraction of the other: equal counts that pair one to one, in order."""
    return [[(d - a) / (b - a) for d in dst if a + eps < d < b - eps] for a, b in zip(src, list(src[1:]) + [1.0])]


def blender_main(argv):
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector, geometry
    from mathutils.bvhtree import BVHTree

    ap = argparse.ArgumentParser(prog="build_whole_body_wave2.py")
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--glaze-src", default=HEROES["elf_f_glaze_singer"][1])
    ap.add_argument("--vanguard-src", default=HEROES["elf_f_silvercrest_vanguard"][1])
    ap.add_argument("--formula-b-dir", help="reuse this earlier formula B output dir (kept) instead of rebuilding")
    ap.add_argument("--sheet", required=True)
    args = ap.parse_args(argv)
    cache = os.path.abspath(args.cache_dir)
    sources = {"elf_f_glaze_singer": os.path.abspath(args.glaze_src),
               "elf_f_silvercrest_vanguard": os.path.abspath(args.vanguard_src)}
    for name, src in sources.items():
        assert os.path.isfile(src), f"{name} Meshy source {src} missing: pass it with --glaze-src / --vanguard-src"
    scout_glb = os.path.join(cache, SCOUT + ".glb")
    assert os.path.exists(scout_glb), f"{scout_glb} missing: run build_whole_body_pilot.py --only {SCOUT} first"
    config = read_json(os.path.join(FORGE, "forge.config.json"))
    scalp = config["scalpClearance"]
    face_name = config["kinds"]["wholeBodyOutfit"]["faceMaterialName"]
    work = os.path.abspath(args.formula_b_dir) if args.formula_b_dir else os.path.join(cache, ".wave2_formula_b")
    recipe = hero_recipe(read_json(os.path.join(FORGE, "recipes", "formula_b_linde.json")), sources,
                         {n: c for n, (_, _, c) in HEROES.items()})
    if not args.formula_b_dir:
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        recipe_path = os.path.join(work, "recipe.json")
        Path(recipe_path).write_text(json.dumps(recipe, indent=2))
        subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python",
                        os.path.join(HERE, "build_formula_b_character.py"), "--", "--recipe", recipe_path,
                        "--sources-dir", work, "--out-dir", work, "--no-stamp"], check=True)
    fb = read_json(os.path.join(work, recipe["report"]))

    def keep_head(body, z_cut):
        """Only the scout's head and neck skin above z_cut, where the donor neck is still a clean column (below it
        the trapezius flares out past the hero collar); the plane cut interpolates every shape key."""
        names = [m.name for m in body.data.materials]
        bm = bmesh.new()
        bm.from_mesh(body.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if names[f.material_index] not in HEAD_MATERIALS],
                         context="FACES")
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                               plane_co=(0, 0, z_cut), plane_no=(0, 0, 1), clear_inner=True)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(body.data)
        bm.free()
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.material_slot_remove_unused()

    def root_hem_chains(arm):
        """validate.mjs roots sec_* chains on the spine/hips/shoulders: formula B's front tails ride the thigh."""
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.data.edit_bones
        moved = [b.name for b in eb if b.name.startswith("sec_") and b.parent and b.parent.name.endswith("UpLeg")]
        for n in moved:
            eb[n].use_connect, eb[n].parent = False, eb["Hips"]
        bpy.ops.object.mode_set(mode="OBJECT")
        return moved

    def fit_footprint(outfit):
        """A trailing back hem may drag the skinned bbox centre past the validator's pivot tolerance: squeeze only
        the hem behind HEM_Y0_M back until the centre sits PIVOT_MARGIN_M inside it."""
        ys = [v.co.y for v in outfit.data.vertices]
        back = PIVOT_XZ_M - PIVOT_MARGIN_M - (max(ys) + min(ys)) / 2
        if back >= 0:
            return 0.0
        k = (max(ys) + 2 * back - HEM_Y0_M) / (max(ys) - HEM_Y0_M)
        for v in outfit.data.vertices:
            if v.co.y > HEM_Y0_M:
                v.co.y = HEM_Y0_M + (v.co.y - HEM_Y0_M) * k
        return round(-2 * back * 1000, 2)

    def ring_of(edges):
        """The boundary edges as one ordered closed vertex ring, or None when they are an open arc or branch."""
        nxt = {}
        for e in edges:
            a, b = e.verts
            nxt.setdefault(a, []).append(b)
            nxt.setdefault(b, []).append(a)
        if any(len(n) != 2 for n in nxt.values()):
            return None
        ring = [edges[0].verts[0], edges[0].verts[1]]
        while len(ring) < len(nxt):
            ring.append(next(n for n in nxt[ring[-1]] if n is not ring[-2]))
        return ring if ring[0] in nxt[ring[-1]] else None

    def boundary_loops(bm, keep):
        """Connected boundary-edge components whose every vertex passes keep(v)."""
        todo = dict.fromkeys(e for e in bm.edges if e.is_boundary and all(keep(v) for v in e.verts))
        out = []
        while todo:
            comp, stack = [], [todo.popitem()[0]]
            while stack:
                e = stack.pop()
                comp.append(e)
                for v in e.verts:
                    for o in v.link_edges:
                        if o in todo:
                            del todo[o]
                            stack.append(o)
            out.append(comp)
        return out

    def fix_smear(bm, cloth, axis, z_lo):
        """Collar faces the formula B neck seat squeezed to a sliver of UV space smear one Meshy texel into a
        white/gold streak, and the NECK_SKIN stump faces left under the cut show its lighter skin: each such face in
        the neck band is UV re-projected onto the nearest well-mapped collar triangle (every corner clamped onto it),
        so it carries that fabric's own texels as a continuous gradient instead of one flat texel blotch."""
        uv = bm.loops.layers.uv.active

        def density(f):
            """Texels per metre along the face's most squeezed direction (the smaller singular value of its first
            triangle's 3D -> UV map): a sliver in UV space streaks even when its area looks fine."""
            (p0, p1, p2), (u0, u1, u2) = ([lp.vert.co for lp in f.loops[:3]], [lp[uv].uv for lp in f.loops[:3]])
            e1, e2 = p1 - p0, p2 - p0
            x1 = e1.length
            if x1 < 1e-9 or e1.cross(e2).length < 1e-12:
                return None
            x2, y2 = e2.dot(e1) / x1, e1.cross(e2).length / x1
            a, b = u1 - u0, u2 - u0
            j = ((a.x / x1, (b.x - a.x * x2 / x1) / y2), (a.y / x1, (b.y - a.y * x2 / x1) / y2))
            fro = sum(c * c for r in j for c in r)
            det = abs(j[0][0] * j[1][1] - j[0][1] * j[1][0])
            return math.sqrt(max(0.0, (fro - math.sqrt(max(0.0, fro * fro - 4 * det * det))) / 2))

        def strip(f):
            return all(lp[uv].uv.x >= STRIP_LO or lp[uv].uv.y >= STRIP_LO for lp in f.loops)
        cl = [f for f in bm.faces if f.material_index == cloth]
        dens = {f: density(f) for f in cl}
        known = sorted(d for f, d in dens.items() if d and not strip(f))
        med = known[len(known) // 2]
        in_band = lambda c: c.z > z_lo and math.hypot(c.x - axis.x, c.y - axis.y) < NECK_BAND_R  # noqa: E731
        bad = dict.fromkeys(f for f in cl if in_band(f.calc_center_median()) and (strip(f) or dens[f] is None
                                                                                or dens[f] < SMEAR_DENSITY * med))
        found, stump = len(bad), sum(map(strip, bad))
        clean = lambda f: not strip(f) and dens[f] and dens[f] >= SMEAR_DENSITY * med  # noqa: E731
        good = [f for f in cl if f not in bad and clean(f) and math.hypot(*(f.calc_center_median() - axis).xy)
                < 2 * NECK_BAND_R and f.calc_center_median().z > z_lo - 0.03]
        tris = [(t, f) for f in good for t in ([f.loops[0], f.loops[i], f.loops[i + 1]] for i in range(1, len(f.loops) - 1))]
        tree = BVHTree.FromPolygons([lp.vert.co for t, _ in tris for lp in t], [(3 * i, 3 * i + 1, 3 * i + 2)
                                                                                for i in range(len(tris))])
        reached = 0
        for f in bad:  # re-project: every corner clamps onto the one clean triangle nearest the face (a single island)
            hit = tree.find_nearest(f.calc_center_median())
            if hit[2] is None:
                continue
            t = tris[hit[2]][0]
            co, tuv = [lp.vert.co for lp in t], [lp[uv].uv.to_3d() for lp in t]
            for lp in f.loops:
                p = geometry.closest_point_on_tri(lp.vert.co, *co)
                lp[uv].uv = geometry.barycentric_transform(p, *co, *tuv).xy
            reached += 1
        squeezed = sum(1 for f in bad if (d := density(f)) is not None and d < SMEAR_DENSITY * med)
        return {"smear_faces": found - stump, "stump_faces_reprojected": stump, "smear_unreached": found - reached,
                "reprojected_still_squeezed": squeezed, "uv_density_median": round(med, 4)}

    def bridge_neck(body, head_mats, cloth, axis, z_b, z_h):
        """A real topological join: the hero body is cut at the clean horizontal ring z_b (under formula B's lighter
        NECK_SKIN stump), the head was cut at z_h; the outermost full body ring and the head's neck ring are resampled
        to the same arc-length fractions (ring_cuts) and joined by BRIDGE_ROWS quad rows. The bridge is head skin: each
        column carries its head ring vertex's texel and head-side normal straight down, so it continues the neck above
        with no tone or light step; its vertices interpolate both sides' weights and shape keys."""
        bm = bmesh.new()
        bm.from_mesh(body.data)
        rad = lambda co: math.hypot(co.x - axis.x, co.y - axis.y)  # noqa: E731
        band = [v for v in bm.verts if rad(v.co) < NECK_BAND_R and z_b - 0.05 < v.co.z < z_h + 0.03]
        bmesh.ops.remove_doubles(bm, verts=band, dist=1e-6)  # glTF splits every UV seam: weld them into one surface
        near = [f for f in bm.faces if f.material_index == cloth and any(rad(v.co) < NECK_BAND_R and v.co.z > z_b - 0.01
                                                                          for v in f.verts)]
        edges = list(dict.fromkeys(e for f in near for e in f.edges))  # ordered: set order follows memory addresses
        bmesh.ops.bisect_plane(bm, geom=near + edges + list(dict.fromkeys(v for e in edges for v in e.verts)), dist=1e-5,
                               plane_co=(0, 0, z_b), plane_no=(0, 0, 1))
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == cloth and rad(f.calc_center_median())
                                   < NECK_BAND_R and f.calc_center_median().z > z_b], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        smear = fix_smear(bm, cloth, axis, z_b - 0.045)
        at_b = lambda v: abs(v.co.z - z_b) < 1e-4 and rad(v.co) < NECK_BAND_R  # noqa: E731
        body_loops = [r for r in map(ring_of, boundary_loops(bm, at_b)) if r]
        sweep = lambda r: abs(sum(math.remainder(math.atan2(b.co.y - axis.y, b.co.x - axis.x)  # noqa: E731
                                                 - math.atan2(a.co.y - axis.y, a.co.x - axis.x), math.tau)
                                  for a, b in zip(r, r[1:] + r[:1])))
        full = [r for r in body_loops if sweep(r) > math.pi]  # winds once round the neck axis
        assert full, f"no body ring round the neck at z {z_b:.4f}: {[len(r) for r in body_loops]} closed rings"
        outer = max(full, key=lambda r: sum(rad(v.co) for v in r) / len(r))
        heads = [ring_of(c) for c in boundary_loops(bm, lambda v: v.co.z < z_h + 1e-4 and rad(v.co) < NECK_BAND_R and any(
            f.material_index in head_mats for f in v.link_faces))]
        assert len(heads) == 1 and heads[0], f"head neck has {len(heads)} open boundaries, not one ring at z {z_h:.4f}"
        rings = []
        for r in (outer, heads[0]):
            order, fr = ring_params([v.co.xy[:] for v in r])
            rings.append(([r[i] for i in order], fr))
        dw = bm.verts.layers.deform.active
        resampled = []
        for (ring, fr), (_, other) in zip(rings, rings[::-1]):
            out = []
            for i, ts in enumerate(ring_cuts(fr, other)):
                cur, end, done = ring[i], ring[(i + 1) % len(ring)], 0.0
                out.append(cur)
                for t in ts:
                    cur = bmesh.utils.edge_split(bm.edges.get((cur, end)), cur, (t - done) / (1 - done))[1]
                    out.append(cur)
                    done = t
            resampled.append(out)
        outer, head = resampled
        assert len(outer) == len(head), f"resampled rings differ: {len(outer)} vs {len(head)}"
        assert all(v[dw] for v in outer + head), "a resampled ring vertex lost its skin weights"
        n = len(head)
        uv = bm.loops.layers.uv.active
        skin = next(f for v in head for f in v.link_faces).material_index
        own = {v: next((lp for lp in v.link_loops if lp.face.material_index == skin), None) for v in head}
        assert all(own.values()), f"{sum(lp is None for lp in own.values())} head ring vertices touch no {skin} skin face"
        texel = {v: lp[uv].uv.copy() for v, lp in own.items()}
        cx, cy = (sum(v.co[k] for v in head) / n for k in (0, 1))
        steps = [abs(math.hypot(a.co.x - cx, a.co.y - cy) - math.hypot(b.co.x - cx, b.co.y - cy))
                 for a, b in zip(outer, head)]
        quads = [bm.faces.new((outer[i], outer[(i + 1) % n], head[(i + 1) % n], head[i])) for i in range(n)]
        shapes = bm.verts.layers.shape.values()
        cols = []
        for h, b in zip(head, outer):  # each rung split into BRIDGE_ROWS, eased off both rings: no crease at either
            col, cur, done = [h], h, 0.0
            for k in range(1, BRIDGE_ROWS):
                t = k / BRIDGE_ROWS
                cur = bmesh.utils.edge_split(bm.edges.get((cur, b)), cur, (t - done) / (1 - done))[1]
                done = t
                move = (h.co.xy.lerp(b.co.xy, smoothstep(0.0, 1.0, t)) - cur.co.xy).to_3d()
                assert all((cur[lay] - cur.co).length < 1e-4 for lay in shapes), "a bridge vertex lost its shape keys"
                cur.co += move
                for lay in shapes:
                    cur[lay] += move
                col.append(cur)
            cols.append(col + [b])
        for i in range(n):
            for k in range(1, BRIDGE_ROWS):
                bmesh.ops.connect_verts(bm, verts=[cols[i][k], cols[(i + 1) % n][k]])
        top_of = {v: c[0] for c in cols for v in c}
        bridge = [f for f in dict.fromkeys(f for c in cols for v in c for f in v.link_faces)
                  if all(v in top_of for v in f.verts)]
        assert len(bridge) == n * BRIDGE_ROWS, f"bridge has {len(bridge)} faces, expected {n * BRIDGE_ROWS}"
        column = 0
        for f in bridge:  # each column carries its head ring texel straight down: the neck's own skin, no flat blotch
            f.material_index, f.smooth = skin, True
            got = [texel[top_of[lp.vert]] for lp in f.loops]
            if max((a - b).length for a in got for b in got) > UV_JUMP:  # the ring crosses a UV seam here
                got = [texel[top_of[f.loops[0].vert]]] * len(f.loops)
                column += 1
            for lp, u in zip(f.loops, got):
                lp[uv].uv = u
        bmesh.ops.recalc_face_normals(bm, faces=bridge)
        bm.normal_update()
        bridged = set(bridge)
        head_n = {h: sum((f.normal for f in h.link_faces if f not in bridged and f.material_index in head_mats),
                         Vector()).normalized() for h in head}
        bm.verts.index_update()
        bm.faces.index_update()
        seam = {v.index: head_n[top_of[v]] for v in top_of}  # the bridge shades as the neck column right above it
        outer_ix, bridge_ix = {v.index for v in outer}, {f.index for f in bridge}
        bm.to_mesh(body.data)
        bm.free()
        me = body.data
        me.update()
        normals = [n.vector.copy() for n in me.corner_normals]
        for p in me.polygons:  # the collar keeps its own corners on the shared bottom ring
            if p.index in bridge_ix or not set(p.vertices) & outer_ix:
                for li in p.loop_indices:
                    if me.loops[li].vertex_index in seam:
                        normals[li] = seam[me.loops[li].vertex_index]
        me.normals_split_custom_set(normals)
        return {"ring_verts": n, "body_rings_at_cut": len(body_loops), "bridge_faces": len(bridge),
                "bridge_faces_flat_uv": column,
                "max_radial_step_mm": round(max(steps) * 1000, 2), "bridge_height_mm": round((z_h - z_b) * 1000, 1),
                "seam_normal_verts": len(seam), **smear}

    def scalp_clearance_mm(body, arm):
        """validate.mjs rule: every crown vertex vs the first inward ray hit on each fitted wig, the worst one."""
        centre = sum((arm.matrix_world @ arm.data.bones[j].head_local for j in scalp["centreJoints"]),
                     Vector()) / len(scalp["centreJoints"])
        min_sin = math.sin(math.radians(scalp["minElevationDeg"]))
        crown = [(d.normalized(), d.length) for d in (body.matrix_world @ v.co - centre for v in body.data.vertices)
                 if d.length > 1e-6 and d.z / d.length >= min_sin]
        out = {}
        for h in HAIRS:
            harm, meshes = import_glb(os.path.join(cache, h))
            verts, polys = [], []
            for o in meshes:
                base = len(verts)
                verts += [o.matrix_world @ v.co for v in o.data.vertices]
                polys += [tuple(base + i for i in q.vertices) for q in o.data.polygons]
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.objects.remove(harm, do_unlink=True)
            bvh = BVHTree.FromPolygons(verts, polys)
            gaps = [(hit[0] - centre).length - r for d, r in crown if (hit := bvh.ray_cast(centre, d))[0] is not None]
            out[h] = {"min_mm": round(min(gaps) * 1000, 2), "coverage": round(len(gaps) / len(crown), 3)}
        return out

    def export(path, arm, body):
        bpy.ops.object.select_all(action="DESELECT")
        arm.select_set(True)
        body.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
            export_skins=True, export_influence_nb=4, export_all_influences=False, export_def_bones=False,
            export_morph=True, export_morph_normal=False, export_animations=False, export_extras=False,
            export_image_format="JPEG", export_jpeg_quality=85, export_materials="EXPORT")

    stage = os.path.join(cache, ".whole_body_wave2_staged")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    report = {"scout": SCOUT, "heroes": {}}
    for name in HEROES:
        reset()
        scout_arm, (head,) = import_glb(scout_glb)
        arm, (outfit,) = import_glb(os.path.join(work, name + ".glb"))
        assert head.matrix_world == outfit.matrix_world == Matrix.Identity(4), "imported meshes must sit at identity"
        axis = arm.data.bones["neck"].head_local.copy()  # a live view: root_hem_chains rebuilds the bones
        z_b = fb[name]["neck_hug"]["face_rim_z"] - BODY_CUT_BELOW_RIM_M
        sec_rerooted = root_hem_chains(arm)
        hem_squeeze_mm = fit_footprint(outfit)
        keep_head(head, z_b + NECK_BRIDGE_M)
        mw = head.matrix_world.copy()
        head.parent = arm
        head.matrix_world = mw
        next(m for m in head.modifiers if m.type == "ARMATURE").object = arm
        bpy.data.objects.remove(scout_arm, do_unlink=True)
        bpy.data.materials.remove(bpy.data.materials["Outfit_CLOTH"])  # the scout's, unused once keep_head ran
        outfit.data.materials[0].name = "Outfit_CLOTH"
        bpy.ops.object.select_all(action="DESELECT")
        for o in (head, outfit):
            o.select_set(True)
        bpy.context.view_layer.objects.active = head
        bpy.ops.object.join()
        body = head
        body.name = body.data.name = "WholeBody"
        names = [m.name for m in body.data.materials]
        seam = bridge_neck(body, {names.index(n) for n in HEAD_MATERIALS if n in names}, names.index("Outfit_CLOTH"),
                           axis, z_b, z_b + NECK_BRIDGE_M)
        assert seam["max_radial_step_mm"] <= BRIDGE_LEAN * seam["bridge_height_mm"], f"{name}: neck bridge leans {seam}"
        assert not seam["smear_unreached"], f"{name}: neck band left {seam}"
        face = next(m for m in body.data.materials if m.name == face_name)
        bad = mouth_defects(pixels(image_of(face))[::-1])
        assert not bad, f"{name}: Face mouth patch has {len(bad)} lip/gloss texels"
        keys = sorted(k.name for k in body.data.shape_keys.key_blocks[1:])
        assert keys == sorted(EXPRESSIONS), f"{name}: morphs {keys}"
        clearance = scalp_clearance_mm(body, arm)
        out = os.path.join(stage, name + ".glb")
        export(out, arm, body)
        subprocess.run(["node", os.path.join(FORGE, "stamp.mjs"), out, "--blender", bpy.app.version_string.split()[0],
                        "--blend-sha", hashlib.sha256(Path(__file__).read_bytes()).hexdigest()], check=True)
        base_rest = rest_pose(os.path.join(cache, BASE))
        mm, deg, _ = rest_parity({k: v for k, v in rest_pose(out).items() if k in base_rest}, base_rest)
        report["heroes"][name] = {
            "tris": sum(len(p.vertices) - 2 for p in body.data.polygons), "bytes": os.path.getsize(out),
            "outfit_tris": fb[name]["tris"], "neck_bridge": seam, "sec_rerooted_to_hips": sec_rerooted,
            "back_hem_squeeze_mm": hem_squeeze_mm, "body_cut_z": round(z_b, 4),
            "rest_max_mm": round(mm, 4), "rest_max_deg": round(deg, 5), "scalp_clearance": clearance,
            "mouth_defect_px": len(bad), "morphs": keys, "sec_bones": fb[name]["sec_bones"],
            "materials": sorted(m.name for m in body.data.materials), "source": sources[name]}
    slots = merge_slots(os.path.join(cache, SLOTS), {f"outfit:{SCOUT}": outfit_slot(SCOUT, RIGHTS),
                                                     **{f"outfit:{n}": outfit_slot(n, HERO_RIGHTS) for n in HEROES}})
    slots_path = os.path.join(stage, SLOTS)
    Path(slots_path).write_text(json.dumps(slots, indent=2))
    self_check(stage, cache, slots_path, HEROES)
    hair_link = os.path.join(stage, HAIRS[0])  # the sheet renders the staged heroes, so a render failure publishes nothing
    os.symlink(os.path.join(cache, HAIRS[0]), hair_link)
    try:
        report["sheet"] = render_sheet(args.sheet, stage, import_glb, reset, pixels, save_png, np, HEROES, neck=True)
    finally:
        os.remove(hair_link)
    for f in os.listdir(stage):
        os.replace(os.path.join(stage, f), os.path.join(cache, f))
    os.rmdir(stage)
    if not args.formula_b_dir:
        shutil.rmtree(work)
    Path(cache, "whole_body_wave2_report.json").write_text(json.dumps(report, indent=2))
    print("WHOLE_BODY_WAVE2_REPORT " + json.dumps(report, indent=2))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        blender_main(argv)
    except Exception:  # noqa: BLE001 -- blender -b --python exits 0 on an uncaught exception; a failed check must fail the run
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
