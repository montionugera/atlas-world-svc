"""F-403 Wave 2 whole-body hero outfits: the mouthless scout head on the two owner Meshy hero bodies.

Run after `build_whole_body_pilot.py --only elf_f_hearthbloom_scout`. Per hero:
  - build_formula_b_character.py (formula_b_linde.json outfit entries, renamed) cuts the Meshy head at the collar,
    scales feet-to-collar under the base neck joint (scale_anchor height), COLLAPSE-decimates keeping the Meshy UVs,
    re-tints the skin to the face tone, ARMATURE_AUTO-binds onto the 24 master joints (+ sec_hem_* chains, rigid
    locks) and seats the neck stump flush inside the base face neck;
  - the scout's head (Face + Head_SKIN: sealed, inpainted mouth, capped scalp, 5 eye morphs, canonical Face UVs)
    is cut at that same face-neck rim and joined onto the hero body on the hero armature.
The three outfits merge into elf_f_whole_body.slots.json; each hero must pass validate.mjs --kind wholeBodyOutfit.
Meshy sources are private inputs: outputs go only to the gitignored studio-cache.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_whole_body_wave2.py -- \
      --cache-dir game-client/studio-cache [--glaze-src <glb>] [--vanguard-src <glb>] [--sheet <png>]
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
NECK_SEAT_MM = 3.0  # recipe budgets.neckSeamStepMm
NECK_R = 0.05  # the neck (stump and donor column) lies within this of the neck axis
NECK_RAY_M = 0.12  # reaches the stump from any head neck vertex
NECK_OUTSET = 0.0007  # head neck skin sits this far outside the stump (formula B hug_neck inset)
NECK_CUT_M = 0.008  # the head is cut this far above the stump top, under the donor trapezius flare
NECK_TUCK_M = 0.006  # the bridged neck strip reaches this far below the stump top
NECK_HOLD_M, NECK_FADE_M = 0.004, 0.03  # seat fully up to this far above the stump top, then taper out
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


def blender_main(argv):
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    ap = argparse.ArgumentParser(prog="build_whole_body_wave2.py")
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--glaze-src", default=HEROES["elf_f_glaze_singer"][1])
    ap.add_argument("--vanguard-src", default=HEROES["elf_f_silvercrest_vanguard"][1])
    ap.add_argument("--sheet", default=f"{REVIEWS}/whole-body-pilot/wave2-blender-turnaround.png")
    args = ap.parse_args(argv)
    cache = os.path.abspath(args.cache_dir)
    sources = {"elf_f_glaze_singer": os.path.abspath(args.glaze_src),
               "elf_f_silvercrest_vanguard": os.path.abspath(args.vanguard_src)}
    scout_glb = os.path.join(cache, SCOUT + ".glb")
    assert os.path.exists(scout_glb), f"{scout_glb} missing: run build_whole_body_pilot.py --only {SCOUT} first"
    config = read_json(os.path.join(FORGE, "forge.config.json"))
    scalp = config["scalpClearance"]
    face_name = config["kinds"]["wholeBodyOutfit"]["faceMaterialName"]
    work = os.path.join(cache, ".wave2_formula_b")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    recipe_path = os.path.join(work, "recipe.json")
    recipe = hero_recipe(read_json(os.path.join(FORGE, "recipes", "formula_b_linde.json")), sources,
                         {n: c for n, (_, _, c) in HEROES.items()})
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

    def bridge_neck(head, top):
        """Bridge the head down onto the hero neck stump: its open bottom edge (the clean neck cut, and higher at the
        back where the scout's collar covered the skin) is extruded straight down to NECK_TUCK_M under the stump
        top, one quad per edge, for seat_neck to lay onto the stump wall."""
        bm = bmesh.new()
        bm.from_mesh(head.data)
        open_edges = [e for e in bm.edges if e.is_boundary]
        old, todo = set(), [min((v for e in open_edges for v in e.verts), key=lambda v: v.co.z)]
        while todo:  # the whole open loop through the lowest open vertex: the neck edge
            v = todo.pop()
            if v not in old:
                old.add(v)
                todo += [e.other_vert(v) for e in v.link_edges if e.is_boundary]
        rim = [e for e in open_edges if all(v in old for v in e.verts)]
        geom = bmesh.ops.extrude_edge_only(bm, edges=rim)["geom"]
        new = [g for g in geom if isinstance(g, bmesh.types.BMVert)]
        uv = bm.loops.layers.uv.active
        for f in (g for g in geom if isinstance(g, bmesh.types.BMFace)):  # one inner skin texel per strip quad
            src = next(o for e in f.edges if e in rim for o in e.link_faces if o is not f)
            mean = sum((lp[uv].uv for lp in src.loops), Vector((0, 0))) / len(src.loops)
            for lp in f.loops:
                lp[uv].uv = mean
        layers = bm.verts.layers.shape.values()
        for v in new:
            v.co.z = min(v.co.z, top - NECK_TUCK_M)
            for lay in layers:
                v[lay] = v.co
        bm.to_mesh(head.data)
        bm.free()
        return len(new)

    def face_verts(head):
        """Vertices of the Face surface: its UVs are the front projection, so the neck work never moves them."""
        face = [m.name for m in head.data.materials].index(face_name)
        return {i for p in head.data.polygons if p.material_index == face for i in p.vertices}

    def seat_neck(head, outfit, axis, top):
        """Seat the bridged neck strip NECK_OUTSET outside the hero neck stump, radially from the neck axis, fading
        out above the stump top so the donor neck keeps its shape; every shape key gets the same offset. Returns the
        widest gap left between the head's open neck edge and the stump."""
        tree = BVHTree.FromPolygons([v.co for v in outfit.data.vertices], [p.vertices[:] for p in outfit.data.polygons])
        keys = head.data.shape_keys.key_blocks
        moved = missed = 0
        fixed = face_verts(head)
        for v in head.data.vertices:
            w = 1.0 - smoothstep(top + NECK_HOLD_M, top + NECK_FADE_M, v.co.z)
            d = Vector((v.co.x - axis.x, v.co.y - axis.y, 0))
            if w <= 0 or d.length < 1e-6 or v.index in fixed or (d.length > NECK_R and v.co.z > top):  # jaw stays
                continue
            hit = tree.ray_cast(Vector((axis.x, axis.y, min(v.co.z, top - 0.001))), d.normalized(), NECK_RAY_M)
            if hit[0] is None:
                missed += 1
                continue
            off = (hit[0] + d.normalized() * NECK_OUTSET - v.co) * w
            off.z = 0
            for kb in keys:
                kb.data[v.index].co += off
            v.co += off
            moved += 1
        assert not missed, f"{missed} neck vertices found no hero neck stump to seat on"
        bm = bmesh.new()
        bm.from_mesh(head.data)
        edge = {v.index for e in bm.edges if e.is_boundary for v in e.verts if v.co.z < top}
        bm.free()
        gaps = [tree.find_nearest(head.data.vertices[i].co)[3] for i in edge]
        assert gaps, "the head has no open neck edge"
        return {"moved_verts": moved, "edge_verts": len(gaps), "max_gap_mm": round(max(gaps) * 1000, 2)}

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
        axis = arm.data.bones["neck"].head_local
        top = max(v.co.z for v in outfit.data.vertices if math.hypot(v.co.x - axis.x, v.co.y - axis.y) < NECK_R)
        sec_rerooted = root_hem_chains(arm)
        hem_squeeze_mm = fit_footprint(outfit)
        keep_head(head, top + NECK_CUT_M)
        bridged = bridge_neck(head, top)
        seat = dict(seat_neck(head, outfit, axis, top), bridged_verts=bridged)
        assert seat["max_gap_mm"] <= NECK_SEAT_MM, f"{name}: head neck edge sits {seat} off the hero neck stump"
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
            "outfit_tris": fb[name]["tris"], "neck_seat": seat, "sec_rerooted_to_hips": sec_rerooted,
            "back_hem_squeeze_mm": hem_squeeze_mm, "neck_stump_top_z": round(top, 4),
            "rest_max_mm": round(mm, 4), "rest_max_deg": round(deg, 5), "scalp_clearance": clearance,
            "mouth_defect_px": len(bad), "morphs": keys, "sec_bones": fb[name]["sec_bones"],
            "materials": sorted(m.name for m in body.data.materials), "source": sources[name]}
    slots = merge_slots(os.path.join(cache, SLOTS), {f"outfit:{SCOUT}": outfit_slot(SCOUT, RIGHTS),
                                                     **{f"outfit:{n}": outfit_slot(n, HERO_RIGHTS) for n in HEROES}})
    slots_path = os.path.join(stage, SLOTS)
    Path(slots_path).write_text(json.dumps(slots, indent=2))
    self_check(stage, cache, slots_path, HEROES)
    for f in os.listdir(stage):
        os.replace(os.path.join(stage, f), os.path.join(cache, f))
    os.rmdir(stage)
    shutil.rmtree(work)
    report["sheet"] = render_sheet(args.sheet, cache, import_glb, reset, pixels, save_png, np, HEROES)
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
