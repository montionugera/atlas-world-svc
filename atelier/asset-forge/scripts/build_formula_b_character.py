"""F-393 Formula B builder: private Meshy body+outfit GLBs + VRoid CC0 hair -> modular parts on the base master rig.

Recipe-driven (atelier/asset-forge/recipes/formula_b_linde.json). Height comes only from scale_anchor (via the built
base GLB, whose joints are read back, never retyped). Per outfit: cut the Meshy head at the collar, scale feet-to-collar
so the collar seats under the base `neck` joint, weld + neck cap + quadriflow remesh, Smart UV, Cycles CPU DIFFUSE colour bake to
one BaseColor, re-tint mannequin-grey skin texels to the FaceMesh tone, ARMATURE_AUTO onto the
24-joint master rest pose, coat-tails on sec_hem_* chains, rigid pauldron/knee locks. Hair: VRoid donor hair, HairBack
stripped, bangs protected through decimation, 4 sec_hair chains. Capelet: draped half-capelet on Spine + sec_cape_*.
F-394: Taubin relax of the remesh, neck stump seated by radial spoke cuts (seam step <= 3 mm) and never thinner than the
face neck, limbs re-tinted to the FaceMesh skin texels (painted Meshy skin too), navy bake bleed on white panels filled,
seated stump painted the FaceMesh neck-rim colour.
Raw Meshy GLBs are private inputs: outputs go only to the gitignored studio-cache.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_formula_b_character.py -- \
      --recipe atelier/asset-forge/recipes/formula_b_linde.json --sources-dir <dir with the Meshy GLBs> \
      --out-dir game-client/studio-cache [--only NAME ...] [--no-stamp]
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FORGE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(FORGE))
sys.path.insert(0, os.path.join(REPO, "scripts", "lib"))
sys.path.insert(0, HERE)
from scale_anchor import get_race_height_m  # noqa: E402
from build_elf_modular_hero import (  # noqa: E402
    DONORS, SLATE, LicenseError, check_license, leg_core_centres, rest_parity, rest_pose, smoothstep)

CORE = ("Hips", "Spine02", "Spine01", "Spine", "neck", "Head", "head_end", "headfront",
        *(f"{s}{b}" for s in ("Left", "Right")
          for b in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase")))
NO_DEFORM_OUTFIT = ("Head", "head_end", "headfront")  # the collar follows neck/Spine, never head turns
OUTFIT_RIGHTS = ("owner-generated Meshy AI Linde Folk outfit (private input, never committed); "
                 "Formula B remesh+bake by F-393 build_formula_b_character.py")
HAIR_RIGHTS = "CC0 (VRoid Studio sample model {donor}); F-393 build_formula_b_character.py"
CAPELET_RIGHTS = "atlas-original (procedural Blender, F-393 build_formula_b_character.py)"
HIDE_ALL = ["torso", "arms", "legs", "hands", "feet"]


def gl_to_blender(m):
    """World position of a glTF (Y-up, +Z forward) joint matrix in Blender space (Z-up, -Y forward)."""
    return (m[0][3], -m[2][3], m[1][3])


def base_joints(base_glb):
    """Master joint heads read back from the built base GLB, in Blender space."""
    pose = rest_pose(base_glb)
    missing = [n for n in CORE if n not in pose]
    assert not missing, f"{base_glb} lacks master joints {missing}"
    return {n: gl_to_blender(pose[n]) for n in CORE}


def joint_table(pos):
    """(head, tail) per master joint: the F-386 joint_table rule (tails at the child head, roll 0), so the rebuilt
    armature exports the base's exact rest matrices."""
    add = lambda a, d: tuple(x + y for x, y in zip(a, d))  # noqa: E731
    tail_of = {"Hips": "Spine02", "Spine02": "Spine01", "Spine01": "Spine", "Spine": "neck", "neck": "Head",
               "Head": "head_end"}
    t = {n: (pos[n], pos[c]) for n, c in tail_of.items()}
    t["head_end"] = (pos["head_end"], add(pos["head_end"], (0, 0, 0.03)))
    t["headfront"] = (pos["headfront"], add(pos["headfront"], (0, -0.03, 0)))
    for side in ("Left", "Right"):
        chain = [f"{side}Shoulder", f"{side}Arm", f"{side}ForeArm", f"{side}Hand"]
        for a, b in zip(chain, chain[1:]):
            t[a] = (pos[a], pos[b])
        d = [h - f for h, f in zip(pos[f"{side}Hand"], pos[f"{side}ForeArm"])]
        n = math.sqrt(sum(x * x for x in d))
        t[f"{side}Hand"] = (pos[f"{side}Hand"], add(pos[f"{side}Hand"], [x / n * 0.06 for x in d]))
        t[f"{side}UpLeg"] = (pos[f"{side}UpLeg"], pos[f"{side}Leg"])
        t[f"{side}Leg"] = (pos[f"{side}Leg"], pos[f"{side}Foot"])
        t[f"{side}Foot"] = (pos[f"{side}Foot"], pos[f"{side}ToeBase"])
        t[f"{side}ToeBase"] = (pos[f"{side}ToeBase"], add(pos[f"{side}ToeBase"], (0, -0.04, 0)))
    return t


def slate_mask(rgb):
    """Vectorised build_elf_modular_hero.is_slate over an (N, 3) array of sRGB texels."""
    import numpy as np
    lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    return ((rgb[:, 2] - rgb[:, 0] > SLATE["cool"]) & (lum > SLATE["lum"][0]) & (lum < SLATE["lum"][1])
            & (rgb.max(1) - rgb.min(1) < SLATE["chroma"]))


def skin_like_mask(rgb, ref, tol=0.1):
    """Meshy-painted bare skin over an (N, 3) array of sRGB texels: warm, lightly saturated, bright, and within `tol` of
    the reference skin's g/r and b/r ratios. The Meshy thighs and forearms are painted peach, not mannequin slate, so a
    slate-only re-tint leaves them off the FaceMesh tone; cream cloth (saturation < 0.12), gold trim and tan leather
    (b/r far below skin's) do not match. Rose gold reads as skin by colour alone, so callers mask to skin faces."""
    import numpy as np
    mx, mn = rgb.max(1), rgb.min(1)
    sat = (mx - mn) / np.maximum(mx, 1e-6)
    r = np.maximum(rgb[:, 0], 1e-6)
    near = (np.abs(rgb[:, 1] / r - ref[1] / ref[0]) < tol) & (np.abs(rgb[:, 2] / r - ref[2] / ref[0]) < tol)
    return (sat > 0.12) & (sat < 0.45) & (mx > 0.55) & near


def crown_mask(rgb, crown, dist=0.10, tol=0.04, dsat=0.035):
    """Mannequin skin of this Meshy source over an (N, 3) array of sRGB texels: within `dist` of the bald crown's median
    colour, on its hue (g/r, b/r within `tol`) and saturation (within `dsat`). Meshy paints the mannequin pale peach or
    neutral grey as often as slate; white cloth sits within 0.09 of a peach crown, so distance alone is not enough."""
    import numpy as np
    crown = np.asarray(crown, dtype=np.float32)
    mx, mn = rgb.max(1), rgb.min(1)
    sat = (mx - mn) / np.maximum(mx, 1e-6)
    c_sat = (crown.max() - crown.min()) / max(float(crown.max()), 1e-6)
    r = np.maximum(rgb[:, 0], 1e-6)
    hue = np.hypot(rgb[:, 1] / r - crown[1] / crown[0], rgb[:, 2] / r - crown[2] / crown[0])
    return (np.linalg.norm(rgb - crown, axis=1) < dist) & (hue < tol) & (np.abs(sat - c_sat) < dsat)


def collar_top(V, rgb):
    """Top of the garment around the neck of an A-posed Meshy figure (feet at its lowest z): scanning down from the
    narrowest bare-neck slice, the first slice of the neck column where cloth (not slate, not crown-coloured skin) is
    the majority. Returns (z, (cx, cy), crown rgb). A high percentile of non-slate vertices (F-393) read a peach or grey
    mannequin neck as cloth and sat the collar ~1 % of H too high, which sank the shoulders."""
    import numpy as np
    zmin, H = V[:, 2].min(), np.ptp(V[:, 2])
    crown = np.median(rgb[V[:, 2] > zmin + 0.97 * H], axis=0)
    band = (V[:, 2] > zmin + 0.80 * H) & (V[:, 2] < zmin + 0.95 * H)
    cx, cy = np.median(V[band & (np.abs(V[:, 0]) < 0.05 * H), :2], axis=0)
    neck = band & (V[:, 2] > zmin + 0.84 * H)
    r_neck = np.percentile(np.hypot(V[neck, 0] - cx, V[neck, 1] - cy), 30)
    zs = np.arange(zmin + 0.84 * H, zmin + 0.93 * H, 0.004 * H)
    width = [np.ptp(V[band & (np.abs(V[:, 2] - z) < 0.002 * H) & (np.abs(V[:, 0] - cx) < 0.06 * H), 0])
             if (band & (np.abs(V[:, 2] - z) < 0.002 * H)).any() else np.inf for z in zs]
    z_narrow = zs[int(np.argmin(width))]  # the bare neck; the collar sits below it, the jaw and face above
    col = band & (np.hypot(V[:, 0] - cx, V[:, 1] - cy) < 1.6 * r_neck)
    cloth = ~(slate_mask(rgb) | crown_mask(rgb, crown))
    assert (col & cloth & (V[:, 2] < z_narrow)).sum() > 50, "no collar cloth found in the neck column"
    step = 0.002 * H
    for z in np.arange(z_narrow, zmin + 0.80 * H, -step):
        sl = col & (np.abs(V[:, 2] - z) < step / 2)
        if sl.sum() >= 20 and cloth[sl].mean() >= 0.5:
            return float(z + step / 2), (float(cx), float(cy)), crown
    raise AssertionError("neck column never turns to cloth below the bare neck")


def foot_shares(V, feet, tail_w=None, reach=0.055, above=0.025, toe_blend=0.03, heel=0.06, tip=0.08, sole=0.03,
                ball_at=0.72, hem_floor=0.07):
    """Boot skinning per vertex (Blender space, front -Y), as (side, foot, toe) arrays: side +1 left (x >= 0) / -1 right
    / 0 not boot; foot = share of the vertex on its own Foot/ToeBase (1 at and below the ankle joint, 0 at `above` over
    the highest ankle); toe = ToeBase share of that, rising monotonically from the ball (ToeBase joint) to `toe_blend`
    past it. A boot vertex is on its own side, within `reach` (XY) of its foot's heel-to-tip segment, under the ankle
    cap, and (with hem chains, above `hem_floor`) not part of the free cloth (tail_w <= 0.05): an ankle-length robe
    hem hangs at the boot tops and must never ride a foot. The foot share fades by height only, so the instep has no
    Foot/Leg weight step. Meshy figures stand wider than the rig (boots up to 10 cm outboard of the foot joints),
    so each foot segment is first moved onto its side's sole (vertices under `sole` m): the ball at `ball_at` of the
    sole's heel-to-toe length, across the foot on the sole's median. feet: {1: (foot_xyz, toe_xyz), -1: (...)}."""
    import numpy as np
    V = np.asarray(V, dtype=np.float64)
    zcap = max(f[2] for f, _ in feet.values()) + above
    side = np.zeros(len(V), dtype=np.int64)
    foot = np.zeros(len(V))
    toe = np.zeros(len(V))
    ramp = lambda e0, e1, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - e0) / (e1 - e0), 0.0, 1.0))  # noqa: E731
    for s, (f, t) in feet.items():
        f, t = np.asarray(f, dtype=np.float64), np.asarray(t, dtype=np.float64)
        d = (t - f)[:2]
        ball = float(np.linalg.norm(d))
        u = d / ball
        n = np.array([-u[1], u[0]])
        on = (V[:, 0] >= 0) == (s > 0)
        if tail_w is not None:  # under hem_floor no robe hangs: a toe tip far from the ankle core is still boot
            on &= (np.asarray(tail_w) <= 0.05) | (V[:, 2] < hem_floor)
        rel = V[:, :2] - f[:2]
        soles = rel[on & (V[:, 2] < sole)]
        if len(soles) >= 5:
            a = soles @ u
            rel -= (a.min() + ball_at * np.ptp(a) - ball) * u + float(np.median(soles @ n)) * n
        along = rel @ u
        perp = np.linalg.norm(rel - np.clip(along, -heel, ball + tip)[:, None] * u, axis=1)
        boot = on & (perp < reach) & (V[:, 2] < zcap)
        side[boot] = s
        foot[boot] = 1 - ramp(f[2], zcap, V[boot, 2])
        toe[boot] = ramp(ball, ball + toe_blend, along[boot])
    return side, foot, toe


def sanitize_torso_weights(V, R, spine, band=(0.88, 1.06), x_full=0.06, x_none=0.095, fade=0.02,
                           arms=("LeftArm", "RightArm")):
    """F-397: bone heat binds inner-chest vertices to LeftArm/RightArm (0% Spine), so the Attack arm raise stretched the
    bust. In the chest band (Blender z in `band`, fading out over `fade`) a vertex's arm weight moves to the spine bone
    pair around its height: all of it within `x_full` of the midline, none from `x_none` out (the shoulder keeps its
    blend). V: (n, 3) positions; R: rows [(bone, w)]; spine: {bone: joint z}. Returns {index: new row}, top 4,
    normalised."""
    import numpy as np
    ramp = lambda e0, e1, x: (lambda t: t * t * (3 - 2 * t))(min(max((x - e0) / (e1 - e0), 0.0), 1.0))  # noqa: E731
    names = sorted(spine, key=spine.get)
    zs = [spine[n] for n in names]
    out = {}
    for i, row in enumerate(R):
        arm = sum(w for b, w in row if b in arms)
        if arm <= 0:
            continue
        x, z = abs(float(V[i][0])), float(V[i][2])
        share = (1 - ramp(x_full, x_none, x)) * ramp(band[0] - fade, band[0], z) * (1 - ramp(band[1], band[1] + fade, z))
        if share <= 0:
            continue
        new = {b: (w * (1 - share) if b in arms else w) for b, w in row}
        k = int(np.clip(np.searchsorted(zs, z) - 1, 0, len(zs) - 2))
        t = float(np.clip((z - zs[k]) / (zs[k + 1] - zs[k]), 0.0, 1.0))
        for b, f in ((names[k], 1 - t), (names[k + 1], t)):
            new[b] = new.get(b, 0.0) + arm * share * f
        top = sorted(((b, w) for b, w in new.items() if w > 0), key=lambda kv: -kv[1])[:4]
        tot = sum(w for _, w in top)
        out[i] = [(b, w / tot) for b, w in top]
    return out


BLEED_WINDOW, BLEED_BRIGHT, BLEED_MAX_TEXELS = 63, 0.55, 1200
UNBAKED = (1.0, 0.0, 1.0)  # bake target fill: no Meshy texel is pure magenta


def box_sum(grid, h):
    """Sum over a (2h+1)-square window, clipped at the image border (no wrap); grid is (px, px[, C])."""
    import numpy as np
    px = grid.shape[0]
    c = np.pad(grid, ((1, 0), (1, 0)) + ((0, 0),) * (grid.ndim - 2)).cumsum(0).cumsum(1)
    i0 = np.clip(np.arange(px) - h, 0, px)
    i1 = np.clip(np.arange(px) + h + 1, 0, px)
    return c[i1][:, i1] - c[i0][:, i1] - c[i1][:, i0] + c[i0][:, i0]


def bleed_mask(rgb, px, window=BLEED_WINDOW, bright=BLEED_BRIGHT, max_texels=BLEED_MAX_TEXELS):
    """Navy bake bleed on white panels: connected regions of dark navy texels that are compact (filling >= 35 % of a
    bounding box whose short side is >= 40 % of its long side, <= max_texels) and mostly inside a white window. Regions
    are taken whole, so designed navy stripes, piping and bands stay (long and thin) even where the window is white."""
    import numpy as np
    lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    navy = ((rgb[:, 2] - rgb[:, 0] > 0.06) & (lum < 0.4)).reshape(px, px)
    light = (lum > 0.7).reshape(px, px).astype(np.float32)
    h = window // 2
    area = box_sum(np.ones((px, px), np.float32), h)
    cand = navy & (box_sum(light, h) / area > bright)
    keep = np.zeros_like(cand)
    seen = np.zeros_like(cand)
    for y0, x0 in zip(*np.nonzero(cand)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        comp, stack = [], [(y0, x0)]
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < px and 0 <= xx < px and navy[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        ys, xs = np.array(comp).T
        bh, bw = np.ptp(ys) + 1, np.ptp(xs) + 1
        if (len(comp) <= max_texels and min(bh, bw) >= 0.4 * max(bh, bw) and len(comp) >= 0.35 * bh * bw
                and cand[ys, xs].mean() > 0.5):
            keep[ys, xs] = True
    return keep.ravel()


def update_slots(path, recipe):
    """elf_f_pilot.slots.json: Formula B outfits hide all 5 body regions; the recipe hair joins the slots."""
    doc = json.load(open(path)) if os.path.exists(path) else {"base": "res://studio-cache/char_elf_f_base.glb",
                                                               "slots": {}}
    scene = "res://studio-cache/{}.glb".format
    for name, o in recipe["outfits"].items():
        doc["slots"][name] = {"kind": "outfitPart", "scene": scene(name),
                              "slot": {"slot": "armor", "hideBodyRegions": list(HIDE_ALL),
                                       "baseSkeleton": recipe["baseGlb"], "rights": OUTFIT_RIGHTS}}
        for alias in o.get("aliases", []):
            doc.setdefault("aliases", {})[alias] = name
        if o.get("capelet"):
            doc["slots"][o["capelet"]] = {"kind": "hairPart", "scene": scene(o["capelet"]),
                                          "slot": {"slot": "cape", "attachBone": "Spine", "rights": CAPELET_RIGHTS}}
    for name, h in recipe["hair"].items():
        doc["slots"][name] = {"kind": "hairPart", "scene": scene(name),
                              "slot": {"slot": "hair", "attachBone": "Head",
                                       "rights": HAIR_RIGHTS.format(donor=h["donor"])}}
    with open(path, "w") as fh:
        json.dump(doc, fh, indent=2)
    return doc


# ---------------------------------------------------------------- Blender

def blender_main(argv):
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    ap = argparse.ArgumentParser(prog="build_formula_b_character.py")
    ap.add_argument("--recipe", required=True)
    ap.add_argument("--sources-dir", required=True, help="dir holding the private Meshy GLBs named in the recipe")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--donors", default=DONORS)
    ap.add_argument("--master", default=os.path.join(FORGE, "rig-reference", "meshy-humanoid.bones.json"))
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--no-stamp", action="store_true")
    args = ap.parse_args(argv)
    assert bpy.app.version[:2] >= (4, 5), f"needs Blender 4.5 LTS, got {bpy.app.version_string}"
    recipe = json.load(open(args.recipe))
    B = recipe["budgets"]
    master = json.load(open(args.master))
    out = os.path.realpath(args.out_dir)
    cache = os.path.realpath(os.path.join(REPO, "game-client", "studio-cache"))
    if out.startswith(os.path.realpath(REPO) + os.sep) and not (out + os.sep).startswith(cache + os.sep):
        sys.exit(f"--out-dir {args.out_dir} is a tracked repo path; Meshy-derived outputs go only to {cache}")
    base_glb = os.path.join(args.out_dir, recipe["baseGlb"])
    pos = base_joints(base_glb)
    table = {n: (Vector(h), Vector(t)) for n, (h, t) in joint_table(pos).items()}
    height = get_race_height_m(recipe["race"])
    top = pos["head_end"][2]
    assert height * 0.9 < top < height, f"base head top {top:.3f} m does not fit {recipe['race']} {height} m"
    neck_z, head_z = table["neck"][0].z, table["Head"][0].z

    def reset():
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def tris(objs):
        return sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)

    def verts(obj):
        a = np.empty(len(obj.data.vertices) * 3, dtype=np.float64)
        obj.data.vertices.foreach_get("co", a)
        return a.reshape(-1, 3)

    def activate(obj, *others):
        bpy.ops.object.select_all(action="DESELECT")
        for o in (obj, *others):
            o.select_set(True)
        bpy.context.view_layer.objects.active = obj

    def armature(joints, extras):
        arm = bpy.data.armatures.new("Armature")
        obj = bpy.data.objects.new("Armature", arm)
        bpy.context.scene.collection.objects.link(obj)
        activate(obj)
        bpy.ops.object.mode_set(mode="EDIT")
        for name in joints:
            b = arm.edit_bones.new(name)
            b.head, b.tail, b.roll = table[name][0], table[name][1], 0.0
        for name, (_, h, t) in extras.items():
            b = arm.edit_bones.new(name)
            if (t - h).length < 0.01:  # a collapsed chain band; Blender drops zero-length bones
                t = h + Vector((0, 0, -0.02))
            b.head, b.tail, b.roll = h, t, 0.0
        for name in joints:
            parent = master["parents"].get(name)
            if parent and parent in arm.edit_bones:
                arm.edit_bones[name].parent = arm.edit_bones[parent]
        for name, (parent, _, _) in extras.items():
            arm.edit_bones[name].parent = arm.edit_bones[parent]
        bpy.ops.object.mode_set(mode="OBJECT")
        return obj

    def bind(objs, arm):
        for o in objs:
            o.parent = arm
            o.matrix_parent_inverse = Matrix.Identity(4)
            for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
                o.modifiers.remove(m)
            o.modifiers.new("Armature", "ARMATURE").object = arm

    def limit4(obj):
        activate(obj)
        bpy.ops.object.vertex_group_clean(group_select_mode="ALL", limit=0.01)
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        bad = [v.index for v in obj.data.vertices if not 1 <= sum(1 for g in v.groups if g.weight > 0) <= 4]
        assert not bad, f"{obj.name}: {len(bad)} vertices outside 1..4 influences"

    def set_row(obj, vid, row):
        for g in obj.vertex_groups:
            g.remove([vid])
        for b, w in row:
            if w > 0:
                (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add([vid], w, "REPLACE")

    def rows(obj):
        names = {g.index: g.name for g in obj.vertex_groups}
        return [[(names[g.group], g.weight) for g in v.groups if g.weight > 0] for v in obj.data.vertices]

    def seg_dist(p, a, b):
        ab = b - a
        t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
        return (a + ab * t - p).length

    def chain_weights(co, bones, segs):
        raw = {b: 1.0 / (seg_dist(co, *segs[b]) + 0.01) ** 3 for b in bones}
        tot = sum(raw.values())
        return {b: x / tot for b, x in raw.items()}

    def export(path, arm, objs):
        activate(arm, *objs)
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
            export_skins=True, export_influence_nb=4, export_all_influences=False, export_def_bones=False,
            export_morph=False, export_animations=False, export_extras=False,
            export_image_format="AUTO", export_jpeg_quality=88, export_materials="EXPORT")
        return os.path.getsize(path)

    def image_material(name, img, blend="OPAQUE"):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = 0.9, 0.0
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if blend == "MASK":  # 1 - (alpha < 0.5): the glTF exporter writes alphaMode MASK
            lt, inv = nt.nodes.new("ShaderNodeMath"), nt.nodes.new("ShaderNodeMath")
            lt.operation, lt.inputs[1].default_value = "LESS_THAN", 0.5
            inv.operation, inv.inputs[0].default_value = "SUBTRACT", 1.0
            nt.links.new(tex.outputs["Alpha"], lt.inputs[0])
            nt.links.new(lt.outputs[0], inv.inputs[1])
            nt.links.new(inv.outputs[0], bsdf.inputs["Alpha"])
        elif blend == "BLEND":
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        nt.nodes.active = tex
        return mat

    def as_jpeg(img):
        """Opaque textures ship as JPEG (the exporter keeps a JPEG-backed image as JPEG)."""
        jpg = os.path.join(bpy.app.tempdir, bpy.path.clean_name(img.name) + ".jpg")
        bpy.context.scene.render.image_settings.quality = 88
        img.file_format = "JPEG"
        img.save(filepath=jpg, quality=88)
        new = bpy.data.images.load(jpg)
        img.user_remap(new)
        return new

    def glb_image(glb, needle):
        """An embedded image of a GLB, by name substring, loaded into Blender (no scene import)."""
        import struct
        data = open(glb, "rb").read()
        jlen = struct.unpack("<I", data[12:16])[0]
        doc = json.loads(data[20:20 + jlen])
        bin_off = 20 + jlen + 8
        img = next(i for i in doc["images"] if needle in i.get("name", ""))
        bv = doc["bufferViews"][img["bufferView"]]
        ext = ".png" if img["mimeType"] == "image/png" else ".jpg"
        path = os.path.join(bpy.app.tempdir, "fb_" + bpy.path.clean_name(img["name"]) + ext)
        with open(path, "wb") as fh:
            start = bin_off + bv.get("byteOffset", 0)
            fh.write(data[start:start + bv["byteLength"]])
        return bpy.data.images.load(path)

    def pixels(img):
        a = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
        img.pixels.foreach_get(a)
        return a.reshape(-1, 4)

    def face_skin_tones():
        """(face, neck) skin colours: medians over the texels the FaceMesh covers (area-weighted) — Face_00 under the
        front of the face, Body_00 under the neck within 3 cm of its open rim. The Face_00 atlas is mostly warm padding
        and neck shade, so its whole-image median (F-393) painted the limbs peach against a pale face."""
        reset()
        bpy.ops.import_scene.gltf(filepath=base_glb)
        face = next(ob for ob in bpy.data.objects if ob.type == "MESH" and ob.name.startswith("FaceMesh"))
        me = face.data
        neck = table["neck"][0]
        zs = {p.index: (face.matrix_world @ p.center).z for p in me.polygons}
        rim = min(zs.values())

        def tone(key, keep):
            slot = next(i for i, m in enumerate(me.materials) if key in m.name)
            img = base_color_image_of(me.materials[slot])
            assert img.size[0] == img.size[1], f"{key} is {tuple(img.size)}, expected square"
            faces = {p.index for p in me.polygons if p.material_index == slot and keep(zs[p.index])}
            assert len(faces) > 10, f"FaceMesh {key}: {len(faces)} polygons"
            c = pixels(img)[raster_mask(face, faces, img.size[0]).ravel(), :3]
            c = c[c.sum(1) > 1.0]
            assert len(c) > 100, f"FaceMesh {key}: {len(c)} bright skin texels"
            return np.median(c, axis=0)
        return tone("Face_00", lambda z: z > neck.z + 0.04), tone("Body_00", lambda z: z < rim + 0.03)

    # ---- outfits

    def import_mesh(path):
        reset()
        bpy.ops.import_scene.gltf(filepath=path)
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        assert len(meshes) == 1, f"{path}: expected one Meshy mesh, got {[o.name for o in meshes]}"
        obj = meshes[0]
        obj.data.transform(obj.matrix_world)
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        for o in list(bpy.data.objects):
            if o is not obj:
                bpy.data.objects.remove(o, do_unlink=True)
        return obj

    def base_color_image_of(mat):
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        node = bsdf.inputs["Base Color"].links[0].from_node
        while node.type != "TEX_IMAGE":
            node = node.inputs[0].links[0].from_node
        return node.image

    def base_color_image(obj):
        return base_color_image_of(obj.data.materials[0])

    def vertex_colors(obj, img):
        """sRGB base colour at each vertex's first loop UV."""
        me = obj.data
        uv = np.empty(len(me.loops) * 2, dtype=np.float32)
        me.uv_layers.active.data.foreach_get("uv", uv)
        vi = np.empty(len(me.loops), dtype=np.int64)
        me.loops.foreach_get("vertex_index", vi)
        vuv = np.zeros((len(me.vertices), 2), dtype=np.float32)
        vuv[vi] = uv.reshape(-1, 2)
        w, h = img.size
        px = pixels(img)
        x = np.clip((vuv[:, 0] % 1.0 * w).astype(int), 0, w - 1)
        y = np.clip((vuv[:, 1] % 1.0 * h).astype(int), 0, h - 1)
        return px[y * w + x, :3]

    def place(obj, rgb):
        V = verts(obj)
        zmin = V[:, 2].min()
        ctop, (cx, cy), crown = collar_top(V, rgb)
        target = neck_z - recipe["collarBelowNeckM"]
        s = (target - 0) / (ctop - zmin)
        nx, ny = table["neck"][0].x, table["neck"][0].y
        obj.data.transform(Matrix.Translation((nx, ny, target)) @ Matrix.Scale(s, 4)
                           @ Matrix.Translation((-cx, -cy, -ctop)))
        return {"meshy_height": round(float(np.ptp(V[:, 2])), 4), "collar_frac": round((ctop - zmin) / np.ptp(V[:, 2]), 4),
                "scale": round(s, 5), "collar_z": round(target, 4),
                "crown_rgb": [round(float(x), 4) for x in crown]}

    def outfit_shoulder_line(V, xs, below):
        return float(np.mean([V[(np.abs(V[:, 0] - sg * x) < 0.005) & (V[:, 2] > 0.9) & (V[:, 2] < below), 2].max()
                              for x in xs for sg in (1, -1)]))

    def lift_shoulders(obj, base_line, collar_z, max_lift, reach=0.22):
        """Meshy mannequins have a longer neck than the VRoid base: with the collar seated under the neck joint the
        outfit shoulder line sits centimetres under the base body's, which reads as a giraffe neck. Lift the upper
        torso by the gap (capped at `max_lift`): full at the outfit shoulder line, fading to 0 `reach` below it and to 0
        at the collar top (the neck band between is compressed; the collar stays seated)."""
        V = verts(obj)
        z_sh = outfit_shoulder_line(V, base_line, collar_z - 0.02)
        lift = float(np.clip(np.mean(list(base_line.values())) - z_sh, 0.0, min(max_lift, (collar_z - z_sh) / 1.6)))
        ss = lambda e0, e1, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - e0) / (e1 - e0), 0.0, 1.0))  # noqa: E731
        z = V[:, 2]
        w = np.where(z <= z_sh, ss(z_sh - reach, z_sh, z), 1.0 - ss(z_sh, collar_z, z))
        V[:, 2] = z + lift * w
        obj.data.vertices.foreach_set("co", V.ravel())
        obj.data.update()
        return {"outfit_line_z": round(z_sh, 4), "lift_mm": round(lift * 1000, 1)}

    def shoulder_gap(low, base_line):
        """Base body shoulder-line height minus the outfit's at the same |x| (mm, per side): how far the shoulders sank."""
        V = verts(low)
        out = {}
        for x, bz in base_line.items():
            for sgn in (1, -1):
                sl = (np.abs(V[:, 0] - sgn * x) < 0.005) & (V[:, 2] > 0.9) & (V[:, 2] < neck_z)
                out[f"{'L' if sgn > 0 else 'R'}{x:.2f}"] = round((bz - float(V[sl, 2].max())) * 1000, 1) if sl.any() else None
        return out

    def cut_above(obj, z):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, z),
                               plane_no=(0, 0, 1), clear_outer=True)
        bm.to_mesh(obj.data)
        bm.free()

    def close_surface(bm):
        """Meshy textured GLBs import split along UV seams only; welding gives back the closed surface, and capping the
        neck cut keeps it closed (QuadriFlow needs a manifold input)."""
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
        loops = boundary_loops(bm)
        bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        return loops

    def boundary_loops(bm):
        edges, n = {e for e in bm.edges if e.is_boundary}, 0
        while edges:
            n += 1
            stack = [edges.pop()]
            while stack:
                for v in stack.pop().verts:
                    for e in v.link_edges:
                        if e in edges:
                            edges.remove(e)
                            stack.append(e)
        return n

    def island_sets(bm):
        seen, out = set(), []
        for v0 in bm.verts:
            if v0 in seen:
                continue
            seen.add(v0)
            comp, stack = [v0], [v0]
            while stack:
                v = stack.pop()
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w not in seen:
                        seen.add(w)
                        comp.append(w)
                        stack.append(w)
            out.append(comp)
        return out

    def islands(bm):
        return len(island_sets(bm))

    def mend(bm, crumb=0.01, max_hole=24):
        """QuadriFlow on thin split cloth (an ankle-length robe's panels) can leave a crumb island or a few small holes
        on an otherwise whole surface: crumbs (< `crumb` of the vertices) go, holes of <= `max_hole` edges are filled.
        Returns (crumb verts removed, holes filled); anything bigger stays open and fails the caller's check."""
        comps = island_sets(bm)
        big = max(len(c) for c in comps)
        crumbs = [v for c in comps if len(c) < crumb * big for v in c]
        if crumbs:
            bmesh.ops.delete(bm, geom=crumbs, context="VERTS")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        filled = bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=max_hole)["faces"]
        bmesh.ops.triangulate(bm, faces=[f for f in filled if len(f.verts) > 4])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        return len(crumbs), len(filled)

    def open_edges(bm):
        return sum(1 for e in bm.edges if not e.is_manifold)

    def remesh(src, quads, input_tris):
        """Weld + cap the cut, collapse to a size QuadriFlow solves in bounded memory (it is retopologised afterwards,
        so the asset itself is never collapse-decimated), then QuadriFlow. Returns the remesh and the proxy that
        the normals transfer from."""
        proxy = src.copy()
        proxy.data = src.data.copy()
        proxy.name = proxy.data.name = "RemeshProxy"
        bpy.context.scene.collection.objects.link(proxy)
        proxy.data.materials.clear()
        bm = bmesh.new()
        bm.from_mesh(proxy.data)
        cut_loops = close_surface(bm)
        welded = (len(bm.faces), open_edges(bm))
        bm.to_mesh(proxy.data)
        bm.free()
        assert welded[1] == 0, f"{welded[1]} open edges after weld + cap"
        dec = proxy.modifiers.new("Proxy", "DECIMATE")
        dec.ratio = min(1.0, input_tris / welded[0])
        activate(proxy)
        bpy.ops.object.modifier_apply(modifier=dec.name)
        bm = bmesh.new()
        bm.from_mesh(proxy.data)
        if open_edges(bm):  # collapse can pinch a thin shell; re-close it
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.is_manifold], context="VERTS")
            close_surface(bm)
        proxy_open = open_edges(bm)
        bm.to_mesh(proxy.data)
        bm.free()
        assert proxy_open == 0, f"{proxy_open} open edges on the QuadriFlow input"
        tried, best = [], None
        for seed in (7, 3, 11, 19, 23):  # QuadriFlow can tear a thin wrist into a loose island; another seed does not
            low = proxy.copy()
            low.data = proxy.data.copy()
            low.name = low.data.name = "OutfitMesh"
            bpy.context.scene.collection.objects.link(low)
            activate(low)
            bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=quads, use_mesh_symmetry=False,
                                             use_preserve_sharp=False, use_preserve_boundary=False,
                                             preserve_attributes=False, smooth_normals=False, seed=seed)
            bm = bmesh.new()
            bm.from_mesh(low.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            raw = (islands(bm), open_edges(bm))
            crumbs, holes = mend(bm) if raw != (1, 0) else (0, 0)
            low_open, parts = open_edges(bm), islands(bm)
            chest = [max(e.calc_length() for e in f.edges) for f in bm.faces
                     if abs(f.calc_center_median().x) < 0.06 and 0.88 <= f.calc_center_median().z <= 1.06]
            bm.to_mesh(low.data)
            bm.free()
            t = {"seed": seed, "raw_islands": raw[0], "raw_open_edges": raw[1], "crumb_verts": crumbs,
                 "holes_filled": holes, "islands": parts, "open_edges": low_open, "tris": tris([low]),
                 "chest_max_edge_m": round(max(chest, default=0.0), 4)}
            tried.append(t)
            # F-397: a filled hole is a chord across the cloth (seed 7 folded the bust on 9.4 cm ones); the first clean
            # seed wins, else the fewest holes, then the shortest chest edge
            ok = parts == 1 and low_open == 0 and len(low.data.polygons) < len(proxy.data.polygons)
            key = (holes, t["chest_max_edge_m"])
            if ok and (best is None or key < best[0]):
                if best:
                    bpy.data.objects.remove(best[1], do_unlink=True)
                best = (key, low, seed)
            else:
                bpy.data.objects.remove(low, do_unlink=True)
            if best and best[0][0] == 0:
                break
        if best is None:
            raise RuntimeError(f"QuadriFlow gave no single closed surface: {tried}")
        _, low, chosen = best
        for p in low.data.polygons:
            p.use_smooth = True
        return low, proxy, {"route": "weld+cap+collapse+quadriflow", "neck_cut_loops": cut_loops,
                            "welded_tris": welded[0], "quadriflow_input_tris": len(proxy.data.polygons),
                            "quadriflow_tries": tried, "seed": chosen}

    def bake(src, low, name, px, cage=0.03):
        """F-397: rays start `cage` outside the remesh. At 12 mm a bust that QuadriFlow laid between the Meshy bodice
        and the mannequin torso under it started inside the gap and baked the torso grey onto the bodice."""
        for mat in src.data.materials:  # DIFFUSE colour is base*(1-metallic): bake the plain albedo
            bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            for sock in ("Metallic", "Transmission Weight"):
                for link in list(bsdf.inputs[sock].links):
                    mat.node_tree.links.remove(link)
                bsdf.inputs[sock].default_value = 0.0
        activate(low)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004)
        bpy.ops.object.mode_set(mode="OBJECT")
        img = bpy.data.images.new(name + "_BaseColor", px, px, alpha=False)
        img.generated_color = (*UNBAKED, 1.0)
        low.data.materials.append(image_material(name, img))
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        sc.cycles.device = "CPU"
        sc.cycles.samples = 1
        activate(low, src)
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                            cage_extrusion=cage, max_ray_distance=cage + 0.028, margin=6, target="IMAGE_TEXTURES")
        return img

    def fill_unbaked(low, img, rounds=48, k=3):
        """Texels no bake ray reached keep the sentinel colour (QuadriFlow caps over sleeve and keyhole openings have
        no Meshy surface within reach, and baked black): they take the mean of their baked neighbours, growing in k
        texels per round. Returns sentinel texels inside the UV islands before and after."""
        px = img.size[0]
        P = pixels(img)
        bad = np.abs(P[:, :3] - np.array(UNBAKED, dtype=np.float32)).max(1) < 0.02
        inside = raster_mask(low, {p.index for p in low.data.polygons}, px).ravel()
        found = int((bad & inside).sum())
        for _ in range(rounds):
            if not bad.any():
                break
            good = (~bad).astype(np.float32)
            acc = box_sum((good[:, None] * P[:, :3]).reshape(px, px, 3), k)
            cnt = box_sum(good.reshape(px, px), k)
            ok = bad & (cnt.ravel() > 0)
            P[ok, :3] = (acc / np.maximum(cnt, 1)[..., None]).reshape(-1, 3)[ok]
            bad &= ~ok
        img.pixels.foreach_set(P.ravel())
        img.update()
        return {"unbaked_texels": found, "unbaked_left": int((bad & inside).sum())}

    def transfer_normals(src, low):
        """DATA_TRANSFER custom normals (nearest face, interpolated) from a source of bounded size. On thin closed
        cloth the nearest source face can be the inner shell; those loops keep their own polygon normal. Returns how
        many loops were corrected."""
        mod = low.modifiers.new("Normals", "DATA_TRANSFER")
        mod.object, mod.use_loop_data = src, True
        mod.data_types_loops = {"CUSTOM_NORMAL"}
        mod.loop_mapping = "POLYINTERP_NEAREST"
        for p in low.data.polygons:
            p.use_smooth = True
        activate(low)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        me = low.data
        normals = [me.corner_normals[li].vector.copy() for li in range(len(me.loops))]
        flipped = 0
        for p in me.polygons:
            for li in p.loop_indices:
                if normals[li].dot(p.normal) < 0.2:
                    normals[li] = p.normal.copy()
                    flipped += 1
        me.normals_split_custom_set(normals)
        return flipped

    def raster_mask(low, faces, px):
        """Texel mask of the given low-poly polygons in UV space (barycentric fill, 2 px grown)."""
        me = low.data
        me.calc_loop_triangles()
        uv = me.uv_layers.active.data
        mask = np.zeros((px, px), dtype=bool)
        for t in me.loop_triangles:
            if t.polygon_index not in faces:
                continue
            P = np.array([uv[li].uv[:] for li in t.loops]) * px
            if not np.isfinite(P).all():
                continue
            x0, y0 = np.floor(P.min(0)).astype(int) - 2
            x1, y1 = np.ceil(P.max(0)).astype(int) + 2
            xs, ys = np.meshgrid(np.arange(max(0, x0), min(px, x1)), np.arange(max(0, y0), min(px, y1)))
            q = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
            a, b, c = P
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-12:
                continue
            l1 = ((b[1] - c[1]) * (q[:, 0] - c[0]) + (c[0] - b[0]) * (q[:, 1] - c[1])) / d
            l2 = ((c[1] - a[1]) * (q[:, 0] - c[0]) + (a[0] - c[0]) * (q[:, 1] - c[1])) / d
            g = 2.0 / max(1.0, abs(d) ** 0.5)  # ~2 px of barycentric slack
            inside = (l1 > -g) & (l2 > -g) & (1 - l1 - l2 > -g)
            mask[q[inside, 1].astype(int), q[inside, 0].astype(int)] = True
        return mask

    def retint_skin(low, img, skin_bones, ctop, crown):
        """Mannequin texels on skin faces (nearest base bone in skin_bones, or the collar cap) take the FaceMesh tone,
        keeping their shading: slate grey, this source's crown skin colour (peach or neutral grey), and Meshy-painted
        skin near the FaceMesh hue."""
        segs = {b: table[b] for b in CORE if b not in ("head_end", "headfront")}
        faces = set()
        for p in low.data.polygons:
            c = p.center
            near = min(segs, key=lambda b: seg_dist(c, *segs[b]))
            if near in skin_bones or c.z > ctop - 0.03 and math.hypot(c.x - table["neck"][0].x,
                                                                       c.y - table["neck"][0].y) < 0.06:
                faces.add(p.index)
        px = img.size[0]
        mask = raster_mask(low, faces, px).ravel()
        P = pixels(img)
        luma = np.array([0.299, 0.587, 0.114], dtype=np.float32)
        manikin = slate_mask(P[:, :3]) | crown_mask(P[:, :3], crown)
        slate, painted = mask & manikin, mask & skin_like_mask(P[:, :3], SKIN) & ~manikin
        before = np.median(P[painted, :3], axis=0) if painted.any() else SKIN
        for hit in (slate, painted):
            if hit.any():
                lum = P[hit, :3] @ luma
                P[hit, :3] = np.clip(SKIN[None, :] * (lum / np.median(lum))[:, None], 0, 1)
        img.pixels.foreach_set(P.ravel())
        img.update()
        return {"skin_faces": len(faces), "retinted_texels": int(slate.sum()), "painted_skin_texels": int(painted.sum()),
                "slate_left": int((mask & slate_mask(P[:, :3])).sum()),
                "crown_left": int((mask & crown_mask(P[:, :3], crown)).sum()),
                "painted_skin_shift": round(float(np.abs(before - SKIN).max()), 4),
                "skin_rgb": [round(float(x), 4) for x in SKIN]}

    def paint_neck_stump(low, img, profile, below=0.002, seated=0.002, inset=0.0007):
        """The stump seated inside the face neck (from `below` under the face rim up, within `seated` of the seat
        radius) was moved off the Meshy surface, so its bake is shards of collar, trim and skin: it takes the FaceMesh
        neck-rim colour. F-395: only the seated wall; a radius test alone also painted the re-centred collar front and
        the lifted shoulders flat skin."""
        cx, cy, tree, rim_z = profile

        def on_wall(c):
            r = math.hypot(c.x - cx, c.y - cy)
            if c.z <= rim_z - below or r < 1e-6 or r > 0.06:
                return False
            o = Vector((cx, cy, max(c.z, rim_z + 0.001)))
            hit = tree.ray_cast(o, Vector(((c.x - cx) / r, (c.y - cy) / r, 0)), 0.12)[0]
            return hit is not None and abs((hit - o).length - inset - r) < seated
        faces = {p.index for p in low.data.polygons if on_wall(p.center)}
        mask = raster_mask(low, faces, img.size[0]).ravel()
        P = pixels(img)
        P[mask, :3] = NECK_SKIN
        img.pixels.foreach_set(P.ravel())
        img.update()
        return {"faces": len(faces), "texels": int(mask.sum()), "rgb": [round(float(x), 4) for x in NECK_SKIN]}

    def clean_bleed(img, rounds=12, k=5):
        """Navy bake bleed blobs on white panels take the mean colour of the white texels around them, growing in from
        the blob rim k texels per round."""
        px = img.size[0]
        P = pixels(img)
        bad = bleed_mask(P[:, :3], px)
        found = int(bad.sum())
        lum = P[:, :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        light = (lum > 0.7) & ~bad
        for _ in range(rounds):
            if not bad.any():
                break
            acc = box_sum((light[:, None] * P[:, :3]).reshape(px, px, 3), k)
            cnt = box_sum(light.reshape(px, px).astype(np.float32), k)
            ok = bad & (cnt.ravel() > 0)
            P[ok, :3] = (acc / np.maximum(cnt, 1)[..., None]).reshape(-1, 3)[ok]
            light |= ok
            bad &= ~ok
        img.pixels.foreach_set(P.ravel())
        img.update()
        return {"bleed_texels": found, "bleed_left": int(bad.sum())}

    def hem_chains(low, ctop):
        """4 coat-tail chains (left/right x front/back): vertices below the belt and clear of the leg cores."""
        V = verts(low)
        z_belt = table["Spine02"][0].z
        z_crotch = min(table["LeftLeg"][0].z + 0.6 * (table["LeftUpLeg"][0].z - table["LeftLeg"][0].z), z_belt)
        out, weights = {}, np.zeros(len(V))
        zs = np.arange(0.06, z_crotch, 0.02)
        for s, side in ((1, "l"), (-1, "r")):
            sv = V[V[:, 0] * s > 0.0]
            foot = sv[(sv[:, 2] > 0.02) & (sv[:, 2] < 0.07)]  # F-395: [0.06, 0.12] caught the ankle-length robe hem
            seed = (float(np.median(foot[:, 0])), float(np.median(foot[:, 1])))
            slices = [sv[np.abs(sv[:, 2] - z) < 0.01][:, :2] for z in zs]
            cores = np.array(leg_core_centres([[tuple(p) for p in sl] for sl in slices], seed, 0.06))
            idx = np.clip(np.searchsorted(zs, V[:, 2]), 0, len(zs) - 1)
            d = np.hypot(V[:, 0] - cores[idx, 0], V[:, 1] - cores[idx, 1])
            on = V[:, 0] * s > 0
            sep = np.array([smoothstep(0.07, 0.10, x) for x in d])
            fade = np.array([smoothstep(z_belt, z_belt - 0.15, z) for z in V[:, 2]])
            weights = np.where(on, sep * fade, weights)
            for part in ("f", "b"):
                front = V[:, 1] < cores[idx, 1]
                pick = V[on & (weights > 0.6) & (front if part == "f" else ~front)]
                if len(pick) < 30:
                    continue
                zhi, zlo = pick[:, 2].max(), pick[:, 2].min()
                pts = []
                for k in range(4):
                    z = zhi - k * (zhi - zlo) * 0.95 / 3
                    band = pick[np.abs(pick[:, 2] - z) < 0.03]
                    pts.append(Vector(band.mean(0) if len(band) else pick.mean(0)))
                out[f"sec_hem_{side}{part}0"] = pts
        return out, weights

    def sanitize_feet(low, tail_w):
        """Heeled-boot skinning: boot vertices (foot_shares) ride only their own Foot/ToeBase (monotonic toe blend
        forward of the ball) and own-side leg bones; every other vertex loses Foot/ToeBase weight. Bone heat spread the
        toe tips over both feet and the ankle-length hem over the feet, which spiked the boots in Run."""
        feet = {s: (tuple(table[f"{n}Foot"][0]), tuple(table[f"{n}ToeBase"][0])) for s, n in ((1, "Left"), (-1, "Right"))}
        side, foot, toe = foot_shares(verts(low), feet, tail_w)
        if tail_w is not None:
            tail_w[side != 0] = 0.0  # boot vertices never join a hem chain (toe tips rode sec_hem_*f0_3)
        R = rows(low)
        stats = {"boot_l": int((side > 0).sum()), "boot_r": int((side < 0).sum()), "stripped": 0}
        for v in low.data.vertices:
            i, s = v.index, int(side[v.index])
            row = {b: w for b, w in R[i] if not b.endswith(("Foot", "ToeBase"))}
            if s == 0:
                if len(row) == len(R[i]):
                    continue
                stats["stripped"] += 1
                near = "LeftLeg" if v.co.x >= 0 else "RightLeg"
                set_row(low, i, list(row.items()) or [(near, 1.0)])
                continue
            n, other = ("Left", "Right") if s > 0 else ("Right", "Left")
            row = {b: w for b, w in row.items() if not b.startswith(other)}
            tot = sum(row.values())
            rest = 1.0 - foot[i]
            row = {b: w / tot * rest for b, w in row.items()} if tot > 0 else ({f"{n}Leg": rest} if rest > 0 else {})
            row[f"{n}Foot"] = row.get(f"{n}Foot", 0.0) + foot[i] * (1 - toe[i])
            row[f"{n}ToeBase"] = foot[i] * toe[i]
            set_row(low, i, sorted(row.items(), key=lambda kv: -kv[1])[:4])
        return stats

    def rigid_lock(low, rigid):
        locked = 0
        for r in rigid:
            c = table[r["at"]][0]
            for v in low.data.vertices:
                if (v.co - c).length < r["radiusM"] and v.co.z > c.z + r["minAboveM"]:
                    set_row(low, v.index, [(r["bone"], 1.0)])
                    locked += 1
        return locked

    def base_neck_profile():
        """Base FaceMesh neck as a BVH (sampled per angle and height), its axis centre and its open rim height."""
        reset()
        bpy.ops.import_scene.gltf(filepath=base_glb)
        face = next(ob for ob in bpy.data.objects if ob.type == "MESH" and ob.name.startswith("FaceMesh"))
        V = np.array([(face.matrix_world @ v.co)[:] for v in face.data.vertices])
        nk = table["neck"][0]
        band = V[(V[:, 2] > nk.z - 0.02) & (V[:, 2] < nk.z + 0.01)]
        band = band[np.hypot(band[:, 0] - nk.x, band[:, 1] - nk.y) < 0.08]
        cx, cy = np.median(band[:, 0]), np.median(band[:, 1])
        rim_z = float(V[np.hypot(V[:, 0] - cx, V[:, 1] - cy) < 0.07, 2].min())
        tree = BVHTree.FromPolygons([Vector(v) for v in V], [p.vertices[:] for p in face.data.polygons])
        return float(cx), float(cy), tree, rim_z

    def hug_neck(low, ctop, profile, inset=0.0007, blend=0.03, hold=0.012, deep=0.075, snap=0.0015, smooth=3,
                 refine=4, max_sag=0.0004, over=0.004, lining_gap=0.002, guard=0.03, guard_r=0.075):
        """Seat the Meshy neck stump flush under the VRoid FaceMesh neck: every wall vertex from the face rim up sits
        `inset` inside the face neck (per angle and height, in or out), held at the rim radius `hold` below the rim
        and blending back to the Meshy shape by `blend`, so no ledge, gap or overhang shows at the seam. Neck-cap
        interior vertices (at the collar top, under a quarter of the target radius) stay put. Down to `deep` below the
        rim no vertex stays thinner than the face neck (the scaled Meshy neck is narrower: ledge + throat fin).
        F-395: the wall is cut by three horizontal rings (`over` above the rim, the rim, `hold` under it; vertices
        within `snap` of a ring count as on it, so no needle faces) and only that band is subdivided once; ring edges
        whose chord still sags over
        `max_sag` inside the face neck are split again (up to `refine` rounds), so the ring is denser only where the
        face neck bends, without the F-394 radial spoke slivers. A local Taubin pass evens the band, then it is seated
        again."""
        cx, cy, tree, rim_z = profile
        radius = lambda co: math.hypot(co.x - cx, co.y - cy)
        band = lambda co: co.z > rim_z - deep and radius(co) < 0.09
        wall = lambda co: co.z > rim_z - blend and radius(co) < 0.055
        ring = lambda co: rim_z - hold - snap <= co.z <= rim_z + over + snap and radius(co) < 0.055

        def face_r(c):
            """Seated radius at c's angle (face neck minus inset, read at the rim for points under it), or None."""
            dx, dy = c.x - cx, c.y - cy
            r = math.hypot(dx, dy)
            if r < 1e-6:
                return None
            o = Vector((cx, cy, max(c.z, rim_z + 0.001)))
            hit = tree.ray_cast(o, Vector((dx / r, dy / r, 0)), 0.12)[0]
            return None if hit is None else (hit - o).length - inset

        def lining(v):
            """F-397: the stand collar's inner lining (vertex normal into the neck) seats `lining_gap` behind the
            outer wall; laid on it, the two coincident walls z-fought into the dark collar sawtooth."""
            return v.normal.x * (v.co.x - cx) + v.normal.y * (v.co.y - cy) < 0

        def seat(bm, only=band):
            """Called on ring vertices while refining (their weight is 1, so repeats are idempotent) and once on the
            whole band at the end: the blend below the ring must not compound."""
            moved = 0
            bm.normal_update()
            for v in bm.verts:
                c = v.co
                dx, dy = c.x - cx, c.y - cy
                r = math.hypot(dx, dy)
                if r < 1e-6 or not band(c) or not only(c):
                    continue
                target = face_r(c)
                if target is None:
                    continue
                if c.z > ctop - 0.003 and r < 0.25 * target:
                    continue
                if lining(v):
                    target -= lining_gap
                w = smoothstep(rim_z - blend, rim_z - hold, c.z)
                if r < target:
                    w = max(w, smoothstep(rim_z - deep, rim_z - deep + 0.02, c.z))
                k = (r + w * (target - r)) / r
                c.x, c.y = cx + dx * k, cy + dy * k
                moved += 1
            return moved

        bm = bmesh.new()
        bm.from_mesh(low.data)
        before = len(bm.faces)
        for z in (rim_z + over, rim_z, rim_z - hold):
            faces = [f for f in bm.faces if any(wall(v.co) for v in f.verts)]
            edges = list({e for f in faces for e in f.edges})
            bmesh.ops.bisect_plane(bm, geom=faces + edges + list({v for e in edges for v in e.verts}), dist=snap,
                                   plane_co=(cx, cy, z), plane_no=(0, 0, 1))
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if all(ring(v.co) for v in e.verts)], cuts=1,
                                  use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        in_ring = lambda co: ring(co) and co.z > rim_z - hold - snap  # noqa: E731
        seat(bm, in_ring)
        refined = 0
        for _ in range(refine):  # the face neck is not round: split ring edges whose chord sags inside it
            sag = []
            bm.normal_update()
            for e in bm.edges:
                if not all(ring(v.co) and v.co.z > rim_z - hold - snap for v in e.verts) or all(map(lining, e.verts)):
                    continue
                m = (e.verts[0].co + e.verts[1].co) / 2
                t = face_r(m)
                if t is not None and t - math.hypot(m.x - cx, m.y - cy) > max_sag:
                    sag.append(e)
            if not sag:
                break
            refined += len(sag)
            bmesh.ops.subdivide_edges(bm, edges=sag, cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
            seat(bm, in_ring)
        lam_mu = (0.5, -0.53)
        moving = [v for v in bm.verts if ring(v.co) and not (v.co.z > ctop - 0.003)]
        for _ in range(smooth):
            for f in lam_mu:
                new = [v.co + f * (sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) - v.co)
                       for v in moving]
                for v, c in zip(moving, new):
                    v.co = c
        moved = seat(bm)
        added = len(bm.faces) - before
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])  # F-397: seating can fold a wall face over
        bm.to_mesh(low.data)
        bm.free()
        me = low.data
        for p in me.polygons:
            p.use_smooth = True
        me.update()
        normals = [n.vector.copy() for n in me.corner_normals]
        shaded = 0
        for p in me.polygons:  # the seated wall shades like the face neck tube, not its thin facets
            c = p.center  # F-397: lining faces laid on the wall too, else their inward normals ring the collar dark
            if c.z <= rim_z - hold - snap or not 1e-6 < radius(c) < 0.055:
                continue
            for li in p.loop_indices:
                q = me.vertices[me.loops[li].vertex_index].co
                rq = radius(q)
                if rq > 1e-6:
                    normals[li] = Vector(((q.x - cx) / rq, (q.y - cy) / rq, 0.0))
                    shaded += 1
        mirrored = 0
        for li, lp in enumerate(me.loops):  # through the Gate-1 band no wall normal points into the neck
            q = me.vertices[lp.vertex_index].co
            rq = radius(q)
            if abs(q.z - rim_z) > guard or not 1e-6 < rq < guard_r:  # Gate 1 band (0.025 m, r 0.065) + axis offset
                continue
            out = Vector(((q.x - cx) / rq, (q.y - cy) / rq, 0.0))
            d = normals[li].dot(out)
            if d < 0.2:  # margin: Gate 1 measures from the neck joint, a few mm off this face-neck axis
                normals[li] = (normals[li] + (0.2 - d) * out).normalized()
                mirrored += 1
        me.normals_split_custom_set(normals)
        me.update()
        return {"moved_verts": moved, "radial_normal_loops": shaded, "mirrored_normal_loops": mirrored, "ring_cuts": 3, "sag_edges_split": refined, "ring_faces_added": added,
                "spoke_faces_added": 0}

    def recentre_neck(obj, profile, below=0.012, above=0.01, deep=0.075, hold=0.012, r_full=0.05, r_none=0.10):
        """Shift the placed outfit's neck band onto the FaceMesh neck axis. The placement axis is the median of a wide
        head-and-chest band, which a bust or a forward chin pulls 1-2.5 cm in front of the real neck, so the stump sat
        behind the face neck and the seat tore its front open. Centre: least-squares circle through the outfit surface
        from `below` under the face rim to `above` over it; the shift is full from `hold` under the rim up and within
        `r_full` of the axis, and fades out by `deep` under the rim and by `r_none` out (the shoulders and the arm
        joints at ~9 cm stay on the rig). Returns the shift (mm)."""
        cx, cy, _, rim_z = profile
        V = verts(obj)
        m = (V[:, 2] > rim_z - below) & (V[:, 2] < rim_z + above) & (np.hypot(V[:, 0] - cx, V[:, 1] - cy) < 0.08)
        P = V[m, :2]
        assert len(P) > 200, f"neck recentre: {len(P)} vertices at the face rim"
        a = np.linalg.lstsq(np.c_[P, np.ones(len(P))], (P ** 2).sum(1), rcond=None)[0]
        d = np.array([cx, cy]) - a[:2] / 2
        assert np.hypot(*d) < 0.04, f"neck recentre: {d} m is no neck offset"
        t = np.clip((V[:, 2] - (rim_z - deep)) / (deep - hold), 0.0, 1.0)
        q = np.clip((r_none - np.hypot(V[:, 0] - cx, V[:, 1] - cy)) / (r_none - r_full), 0.0, 1.0)
        V[:, :2] += (t * t * (3 - 2 * t) * q * q * (3 - 2 * q))[:, None] * d
        obj.data.vertices.foreach_set("co", V.ravel())
        obj.data.update()
        return [round(float(x) * 1000, 2) for x in d]

    def relax(low, rounds=4, lam=0.5, mu=-0.53, max_shift=0.004, clamp_below=math.inf):
        """Taubin lambda/mu smoothing (shrink-free): QuadriFlow leaves teeth on thin hems and ridges on the chest that
        the bake cannot hide. Under `clamp_below` a vertex moves at most `max_shift` (F-397: a 37 mm pull sank the bust
        behind the Meshy outer shell and the bake hit the hollow inner wall); the neck band over it is re-seated by
        hug_neck and keeps the full smoothing. Returns the mean and max vertex shift (mm), clamped zone apart."""
        me = low.data
        V = verts(low)
        E = np.empty(len(me.edges) * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", E)
        E = E.reshape(-1, 2)
        deg = np.bincount(E.ravel(), minlength=len(V)).astype(np.float64)[:, None]
        P = V.copy()
        for _ in range(rounds):
            for f in (lam, mu):
                acc = np.zeros_like(P)
                np.add.at(acc, E[:, 0], P[E[:, 1]])
                np.add.at(acc, E[:, 1], P[E[:, 0]])
                P = P + f * (acc / np.maximum(deg, 1) - P)
        D = P - V
        n = np.linalg.norm(D, axis=1, keepdims=True)
        lo = V[:, 2] < clamp_below
        P[lo] = V[lo] + D[lo] * np.minimum(1.0, max_shift / np.maximum(n[lo], 1e-12))
        me.vertices.foreach_set("co", P.ravel())
        me.update()
        d = np.linalg.norm(P - V, axis=1)
        return {"mean_shift_mm": round(float(d.mean()) * 1000, 3), "max_shift_mm": round(float(d.max()) * 1000, 3),
                "max_shift_clamped_mm": round(float(d[lo].max()) * 1000, 3) if lo.any() else 0.0}

    def sink_inner_chest(low, depth=0.006, reach=0.03, half_w=0.08, z_lo=0.86, z_hi=1.08):
        """F-397: the Meshy robe is a shell over the mannequin torso, and QuadriFlow keeps both layers; at the bust they
        touch, so the torso layer (baked mannequin grey) poked through the ivory bodice. A front-facing chest vertex
        whose forward ray meets the back of another layer within `reach` is hidden torso: it sinks `depth` back.
        Returns vertices sunk."""
        me = low.data
        me.update()
        tree = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [p.vertices[:] for p in me.polygons])
        moves = []
        for v in me.vertices:
            c, n = v.co, v.normal
            if abs(c.x) >= half_w or not z_lo <= c.z <= z_hi or n.y > -0.3:
                continue
            hit, hn, _, _ = tree.ray_cast(c + n * 0.0005, n, reach)
            if hit is not None and hn.dot(n) < -0.3:
                moves.append((v, c - n * depth))
        for v, c in moves:
            v.co = c
        me.update()
        return {v.index for v, _ in moves}

    def wrap_chest_outward(low, src, sunk, start=0.04, reach=0.03, lift=0.0005, half_w=0.09, z_lo=0.86, z_hi=1.08):
        """F-397: a front-facing chest vertex left between the Meshy bodice and the mannequin torso baked the torso grey.
        Cast from `start` in front of it back along the normal onto the placed Meshy surface: the first hit is the outer
        bodice; a vertex behind it within `reach` moves out onto it (`lift` proud), never inward. Sunk torso vertices
        stay. Returns vertices moved and the max move (mm)."""
        tree = BVHTree.FromPolygons([v.co.copy() for v in src.data.vertices], [p.vertices[:] for p in src.data.polygons])
        me = low.data
        me.update()
        moved, far = 0, 0.0
        for v in me.vertices:
            c, n = v.co.copy(), v.normal.copy()
            if v.index in sunk or abs(c.x) >= half_w or not z_lo <= c.z <= z_hi or n.y > -0.3:
                continue
            hit = tree.ray_cast(c + n * start, -n, start + reach)[0]
            if hit is None:
                continue
            ahead = (hit - c).dot(n)
            if 0 < ahead < reach:
                v.co = hit + n * lift
                moved, far = moved + 1, max(far, ahead)
        me.update()
        return {"verts": moved, "max_move_mm": round(far * 1000, 2)}

    def split_chest_edges(low, max_edge=0.06, rounds=4, margin=0.02):
        """F-397: triangulate the inner chest (Gate 1's |x| < 0.06, z 0.88-1.06, plus `margin`: an exported border quad
        can split into a triangle centred inside) and split edges over `max_edge` there, so no coarse QuadriFlow quad
        (its diagonal) or hole-fill chord folds across the bust. Returns edges split."""
        bm = bmesh.new()
        bm.from_mesh(low.data)
        box = lambda c: abs(c.x) < 0.06 + margin and 0.88 - margin <= c.z <= 1.06 + margin  # noqa: E731
        split = 0
        for _ in range(rounds):
            faces = [f for f in bm.faces if box(f.calc_center_median())]
            bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY", ngon_method="BEAUTY")
            long = list({e for f in bm.faces if box(f.calc_center_median()) for e in f.edges
                         if e.calc_length() > max_edge})
            if not long:
                break
            split += len(long)
            bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        bm.to_mesh(low.data)
        bm.free()
        for p in low.data.polygons:
            p.use_smooth = True
        return split

    SKIN, NECK_SKIN = face_skin_tones()

    def base_shoulder_line(xs=(0.06, 0.08, 0.10)):
        """Top of the base body (torso + arms) at each |x|, averaged over both sides: the shoulder line the outfit's
        must meet (a sunk outfit shoulder line reads as a long neck)."""
        reset()
        bpy.ops.import_scene.gltf(filepath=base_glb)
        V = np.concatenate([np.array([(ob.matrix_world @ v.co)[:] for v in ob.data.vertices])
                            for ob in bpy.data.objects if ob.type == "MESH" and ob.name.split(".")[0]
                            in ("BodyTorsoMesh", "BodyArmsMesh")])
        return {x: float(np.mean([V[(np.abs(V[:, 0] - s * x) < 0.005) & (V[:, 2] > 0.9), 2].max() for s in (1, -1)]))
                for x in xs}

    SHOULDERS = base_shoulder_line()

    def build_outfit(name, o):
        neck_profile = base_neck_profile()
        src_path = os.path.join(args.sources_dir, o["source"])
        sha = hashlib.sha256(open(src_path, "rb").read()).hexdigest()
        src = import_mesh(src_path)
        src_img = base_color_image(src)
        rep = place(src, vertex_colors(src, src_img))
        ctop = rep["collar_z"]
        rep["neck_recentre_mm"] = recentre_neck(src, neck_profile)
        rep["shoulder_lift"] = lift_shoulders(src, SHOULDERS, ctop, recipe.get("shoulderLiftMaxM", 0.0))
        cut_above(src, ctop + 0.0005)
        low, proxy, rep["remesh"] = remesh(src, o["quadFaces"], recipe["remeshInputTris"])
        rep["relax"] = relax(low, clamp_below=neck_profile[3] - 0.04)
        sunk = sink_inner_chest(low)
        rep["inner_chest_sunk"] = len(sunk)
        rep["chest_wrap"] = wrap_chest_outward(low, src, sunk)
        rep["chest_edges_split"] = split_chest_edges(low)  # before hug_neck: its custom neck normals are written last
        rep["neck_hug"] = {"face_rim_z": round(neck_profile[3], 4), **hug_neck(low, ctop, neck_profile)}
        rep["shoulder_gap_mm"] = shoulder_gap(low, SHOULDERS)
        img = bake(src, low, name, recipe["bakePx"])
        rep["unbaked"] = fill_unbaked(low, img)
        rep["tint"] = retint_skin(low, img, set(o["skinBones"]), ctop, rep["crown_rgb"])
        rep["bleed"] = clean_bleed(img)
        rep["neck_paint"] = paint_neck_stump(low, img, neck_profile)
        bpy.data.objects.remove(proxy, do_unlink=True)  # its crumpled Meshy normals tore the clay; the relaxed remesh shades itself
        as_jpeg(img)
        chains, tail_w = hem_chains(low, ctop) if o.get("hemChains") else ({}, None)
        extras = {}
        for chain, pts in chains.items():  # front tails ride the thigh (Walk/Run swing it through the skirt)
            root = ("LeftUpLeg" if chain[8] == "l" else "RightUpLeg") if chain[9] == "f" else "Hips"
            for k in (1, 2, 3):
                extras[f"{chain}_{k}"] = (root if k == 1 else f"{chain}_{k - 1}", pts[k - 1], pts[k])
        arm = armature(CORE, extras)
        for b in arm.data.bones:
            b.use_deform = b.name not in NO_DEFORM_OUTFIT and not b.name.startswith("sec_")
        activate(arm, low)
        bpy.context.view_layer.objects.active = arm
        for ob in (arm, low):  # bone heat loses precision at metre scale (half the verts unsolved): solve at 10x
            ob.scale = (10, 10, 10)
        bpy.context.view_layer.update()
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        for ob in (arm, low):
            ob.scale = (1, 1, 1)
        low.matrix_parent_inverse = Matrix.Identity(4)
        bpy.context.view_layer.update()
        unweighted = [v.index for v in low.data.vertices if not any(g.weight > 0 for g in v.groups)]
        segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}
        deform = [b.name for b in arm.data.bones if b.use_deform]
        for vid in unweighted:  # bone heat leaves islands it cannot solve; nearest deform bone takes them
            co = low.data.vertices[vid].co
            set_row(low, vid, [(min(deform, key=lambda b: seg_dist(co, *segs[b])), 1.0)])
        torso = sanitize_torso_weights(verts(low), rows(low), {b: table[b][0].z for b in ("Spine", "Spine01", "Spine02")})
        for vid, row in torso.items():
            set_row(low, vid, row)
        rep["torso_weights_fixed"] = len(torso)
        rep["rigid_locked_verts"] = rigid_lock(low, o.get("rigid", []))
        rep["feet"] = sanitize_feet(low, tail_w)
        if chains:
            R = rows(low)
            for v in low.data.vertices:
                t = float(tail_w[v.index])
                if t <= 0.02:
                    continue
                s = "l" if v.co.x >= 0 else "r"
                mine = [c for c in chains if c[8] == s]
                if not mine:
                    continue
                fb = {c: 1.0 / len(mine) for c in mine}
                if len(mine) == 2:
                    core_y = sum(chains[c][0].y for c in mine) / 2
                    back = smoothstep(core_y - 0.03, core_y + 0.03, v.co.y)
                    fb = {c: (back if c[9] == "b" else 1 - back) for c in mine}
                row = {b: w * (1 - t) for b, w in R[v.index]}
                up = "LeftUpLeg" if s == "l" else "RightUpLeg"
                follow = sum(x for c, x in fb.items() if c[9] == "f") * smoothstep(
                    table[up][0].z, table[up][0].z - 0.10, v.co.z)
                hips = row.pop("Hips", 0.0)
                row.update({"Hips": hips * (1 - follow), up: row.get(up, 0.0) + hips * follow})
                for c, share in fb.items():
                    for b, w in chain_weights(v.co, [f"{c}_{k}" for k in (1, 2, 3)], segs).items():
                        row[b] = row.get(b, 0) + t * share * w
                set_row(low, v.index, sorted(row.items(), key=lambda kv: -kv[1])[:4])
            for b in arm.data.bones:
                if b.name.startswith("sec_"):
                    b.use_deform = True
        for b in arm.data.bones:
            b.use_deform = True
        limit4(low)
        n = tris([low])
        cap = B["outfitTris"] if o.get("capelet") else B["outfitTrisNoCapelet"]
        assert n <= cap, f"{name}: {n} tris > {cap} (lower quadFaces)"
        staged = os.path.join(args.out_dir, name + ".staged.glb")
        size = export(staged, arm, [low])
        assert size <= B["outfitBytes"], f"{name}: {size} B > {B['outfitBytes']}"
        P, F = verts(low), [list(p.vertices) for p in low.data.polygons]
        rep.update({"tris": n, "bytes": size, "texture_px": list(img.size), "unweighted_fixed": len(unweighted), "source_sha256": sha,
                    "sec_bones": sorted(extras), "bones": len(arm.data.bones)})
        return rep, (P, F)

    # ---- capelet (F-389 drape, re-fitted to the Formula B vanguard at the scale_anchor height)

    def build_capelet(name, vanguard):
        reset()
        vanguard_P, vf = vanguard
        bvh = BVHTree.FromPolygons([tuple(p) for p in vanguard_P], vf)
        s_left = 1.0 if table["LeftArm"][0].x > 0 else -1.0
        spine, neck = table["Spine"][0], table["neck"][0]
        ax = np.array([spine.x, spine.y])
        rel = vanguard_P[:, :2] - ax
        vrad = np.hypot(rel[:, 0], rel[:, 1])
        long_phi = s_left * math.radians(155)
        cols = s_left * np.linspace(math.radians(110), math.radians(235), 23)
        top = min(neck.z, float(np.percentile(vanguard_P[vrad < 0.08, 2], 99.5))) - 0.004
        t = np.linspace(0, 1, len(cols))
        taper = np.array([smoothstep(0, 0.4, x) * smoothstep(1, 0.6, x) for x in t])
        drop = 0.08 + 0.17 * (0.5 + 0.5 * np.cos(cols - long_phi)) ** 2 * taper
        head = (0.0, 0.008, 0.018, 0.03, 0.045)

        def depth(j):
            return list(head) + list(np.linspace(0.065, drop[j], 7))
        nr = len(head) + 7

        def surface(a, z):
            out = Vector((math.sin(a), -math.cos(a), 0))
            hit = bvh.ray_cast(Vector((ax[0], ax[1], z)) + out * 0.3, -out, 0.3)[0]
            return None if hit is None else math.hypot(hit.x - ax[0], hit.y - ax[1])
        R = np.zeros((nr, len(cols)))
        S = np.zeros_like(R)
        for j, a in enumerate(cols):
            for i, dz in enumerate(depth(j)):
                sr = surface(a, top - dz)
                S[i, j] = (sr if sr is not None else (S[i - 1, j] if i else 0.05)) + 0.007
                R[i, j] = S[i, j] if i < len(head) else max(S[i, j], R[i - 1, j] - 0.004)
        for _ in range(3):
            R[len(head):, 1:-1] = np.maximum(S[len(head):, 1:-1], 0.25 * R[len(head):, :-2] + 0.5 * R[len(head):, 1:-1]
                                             + 0.25 * R[len(head):, 2:])
        grid = [[(ax[0] + R[i, j] * math.sin(a), ax[1] - R[i, j] * math.cos(a), top - depth(j)[i])
                 for j, a in enumerate(cols)] for i in range(nr)]
        nc = len(cols)
        me = bpy.data.meshes.new("CapeletMesh")
        me.from_pydata([p for row in grid for p in row], [],
                       [[i * nc + j, i * nc + j + 1, (i + 1) * nc + j + 1, (i + 1) * nc + j]
                        for i in range(nr - 1) for j in range(nc - 1)])
        uv = me.uv_layers.new(name="UVMap")
        for loop in me.loops:
            i, j = divmod(loop.vertex_index, nc)
            uv.data[loop.index].uv = (j / (nc - 1), 1 - i / (nr - 1))
        for poly in me.polygons:
            poly.use_smooth = True
        gap = np.array([bvh.find_nearest(Vector(p))[3] for row in grid[:len(head)] for p in row])
        obj = bpy.data.objects.new("CapeletMesh", me)
        bpy.context.scene.collection.objects.link(obj)
        img = bpy.data.images.new("Capelet", 32, 64)
        vv = np.linspace(0, 1, 64)[:, None] * np.ones((1, 32))
        uu = np.ones((64, 1)) * np.linspace(0, 1, 32)[None, :]
        navy = np.array([0.07, 0.11, 0.27]) * (0.85 + 0.25 * vv[..., None])
        trim = ((vv < 0.04) | (vv > 0.95) | (uu < 0.03) | (uu > 0.97))[..., None]
        rgb = np.where(trim, np.array([0.80, 0.82, 0.86]), navy)
        img.pixels.foreach_set(np.dstack([rgb, np.ones_like(vv)]).astype(np.float32).ravel())
        mat = image_material("Capelet", img)
        mat.use_backface_culling = False
        me.materials.append(mat)
        as_jpeg(img)
        extras = {}
        for side, s in (("l", s_left), ("r", -s_left)):
            j = int(np.argmin(np.abs(np.angle(np.exp(1j * (cols - s * math.radians(150)))))))
            pts = [Vector(grid[i][j]) for i in (2, 5, 8, nr - 1)]
            for kk in (1, 2, 3):
                extras[f"sec_cape_{side}b0_{kk}"] = ("Spine" if kk == 1 else f"sec_cape_{side}b0_{kk - 1}",
                                                    pts[kk - 1], pts[kk])
        arm = armature(["Spine"], extras)
        segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}
        for v in me.vertices:
            i, j = divmod(v.index, nc)
            share = 1 - smoothstep(0.03, 0.16, depth(j)[i])
            sl = smoothstep(-0.04, 0.04, v.co.x * s_left)
            row = [("Spine", share)]
            for side, frac in (("l", sl), ("r", 1 - sl)):
                row += [(b, (1 - share) * frac * w) for b, w in
                        chain_weights(v.co, [f"sec_cape_{side}b0_{kk}" for kk in (1, 2, 3)], segs).items()]
            top4 = sorted((r for r in row if r[1] > 0.02), key=lambda kv: -kv[1])[:4]
            tot = sum(x for _, x in top4)
            set_row(obj, v.index, [(b, x / tot) for b, x in top4])
        bind([obj], arm)
        limit4(obj)
        n = tris([obj])
        assert n <= B["capeletTris"] and len(extras) <= B["capeletSecBones"], (n, len(extras))
        staged = os.path.join(args.out_dir, name + ".staged.glb")
        size = export(staged, arm, [obj])
        assert size <= B["capeletBytes"], f"{name}: {size} B"
        return {"tris": n, "bytes": size, "texture_px": [32, 64], "sec_bones": sorted(extras),
                "drop_m": round(float(drop.max()), 3), "yoke_gap_max_m": round(float(gap.max()), 4)}

    # ---- hair

    def build_hair(name, h):
        reset()
        path = os.path.join(args.donors, h["donor"])
        doc = check_license(path)
        bpy.ops.import_scene.gltf(filepath=path)
        arm0 = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == arm0]
        hair = next(o for o in meshes if o.name.split(".")[0] == h["mesh"])
        wb = lambda n: arm0.matrix_world @ arm0.data.bones[n].head_local  # noqa: E731
        turn = Matrix.Rotation(math.pi, 4, "Z") if wb("J_Bip_L_ToeBase").y > wb("J_Bip_L_Foot").y else Matrix()
        for o in meshes:
            if o is not hair:
                bpy.data.objects.remove(o, do_unlink=True)
        hair.shape_key_clear()
        hair.data.transform(hair.matrix_world)
        hair.parent, hair.matrix_world = None, Matrix.Identity(4)
        donor_head = turn @ wb("J_Bip_C_Head")
        donor_feet = 0.0  # VRoid exports stand on the ground plane
        s = (table["Head"][0].z - donor_feet) / (donor_head.z - donor_feet)
        hair.data.transform(Matrix.Translation(table["Head"][0]) @ Matrix.Scale(s, 4)
                            @ Matrix.Translation(-donor_head) @ turn)
        bpy.data.objects.remove(arm0, do_unlink=True)
        me = hair.data
        strip = [i for i, m in enumerate(me.materials) if any(k in m.name for k in h["stripMaterials"])]
        if strip:
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in strip], context="FACES")
            bm.to_mesh(me)
            bm.free()
        head = table["Head"][0]
        bangs = hair.vertex_groups.new(name="VG_PROTECT_BANGS")
        kept = list({v for p in me.polygons if p.center.y < head.y - 0.03 and p.center.z > head.z + 0.035
                     for v in p.vertices})
        bangs.add(kept, 1.0, "REPLACE")
        hi = hair.copy()
        hi.data = me.copy()
        bpy.context.scene.collection.objects.link(hi)
        src_tris = tris([hair])
        if src_tris > 2 * B["hairTris"]:  # VRoid strands are quad strips: collapse floors at ~1 strip each, so
            un = hair.modifiers.new("Unsubdiv", "DECIMATE")  # halve the strip resolution first
            un.decimate_type, un.iterations = "UNSUBDIV", 1
            activate(hair)
            bpy.ops.object.modifier_apply(modifier=un.name)
        if tris([hair]) > B["hairTris"]:
            mod = hair.modifiers.new("Decimate", "DECIMATE")
            mod.decimate_type, mod.use_collapse_triangulate = "COLLAPSE", True
            mod.vertex_group, mod.invert_vertex_group, mod.vertex_group_factor = "VG_PROTECT_BANGS", True, 1000.0
            target = B["hairTris"] - 20
            dg = bpy.context.evaluated_depsgraph_get
            for i in range(24):
                ev = hair.evaluated_get(dg())
                have = sum(len(p.vertices) - 2 for p in ev.data.polygons)
                if have <= target:
                    break
                if i == 12:  # the protected bangs set a floor above budget: let them thin a little
                    mod.vertex_group_factor = 4.0
                if i == 18:  # a long donor's bangs alone can floor above budget: decimate them like the rest
                    mod.vertex_group_factor = 1.0
                mod.ratio = min(1.0, mod.ratio * target / have)
            activate(hair)
            bpy.ops.object.modifier_apply(modifier=mod.name)
        assert tris([hair]) <= B["hairTris"], f"{name}: {tris([hair])} tris"
        transfer_normals(hi, hair)
        bpy.data.objects.remove(hi, do_unlink=True)
        chains = {}
        for sgn, side in ((1, "l"), (-1, "r")):
            for part in ("f", "b"):
                pick = [v.co for v in me.vertices if v.co.x * sgn > 0.01 and v.co.z < head.z + 0.02
                        and ((v.co.y < head.y - 0.02) if part == "f" else (v.co.y >= head.y - 0.02))]
                assert len(pick) >= 12, f"hair chain {side}{part}: only {len(pick)} vertices"  # a decimated long donor keeps few front-lock verts
                zlo = min(c.z for c in pick)
                pts = []
                for k in range(4):
                    z = head.z + 0.02 - k * (head.z + 0.02 - zlo) * 0.95 / 3
                    band = [c for c in pick if abs(c.z - z) < 0.04] or pick
                    pts.append(sum(band, Vector()) / len(band))
                pts[0] = Vector((sgn * 0.05, head.y + (0.06 if part == "b" else -0.02), head.z + 0.05))
                chains[f"sec_hair_{side}{part}0"] = pts
        extras = {f"{c}_{k}": ("Head" if k == 1 else f"{c}_{k - 1}", p[k - 1], p[k])
                  for c, p in chains.items() for k in (1, 2, 3)}
        arm = armature(["Head"], extras)
        segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}
        ear_z = head.z + 0.02
        hair.vertex_groups.clear()
        for v in me.vertices:
            co = v.co
            if co.z >= ear_z:
                set_row(hair, v.index, [("Head", 1.0)])
                continue
            side = "l" if co.x >= 0 else "r"
            part = "f" if co.y < head.y - 0.02 else "b"
            head_w = smoothstep(ear_z - 0.08, ear_z, co.z)
            row = [(b, (1 - head_w) * w) for b, w in
                   chain_weights(co, [f"sec_hair_{side}{part}0_{k}" for k in (1, 2, 3)], segs).items()]
            row = sorted([r for r in row + [("Head", head_w)] if r[1] > 0.03], key=lambda kv: -kv[1])[:4]
            tot = sum(x for _, x in row)
            set_row(hair, v.index, [(b, x / tot) for b, x in row])
        bind([hair], arm)
        limit4(hair)
        lo, hi_c = np.array(h["retint"][0]), np.array(h["retint"][1])
        modes = {m["name"]: m.get("alphaMode", "OPAQUE") for m in doc["materials"]}
        done = {}
        for i, mat in enumerate(me.materials):
            img = next((n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image
                        and not n.image.name.endswith(("_nml", "_out", "_spe")) and "Matcap" not in n.image.name
                        and "Shader_None" not in n.image.name), None)
            assert img is not None, f"{mat.name}: no base colour image"
            if img.name not in done:
                if max(img.size) > B["texturePx"]:
                    img.scale(B["texturePx"], B["texturePx"])
                P = pixels(img)
                lum = P[:, :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
                lum = (lum - lum.min()) / max(1e-6, np.ptp(lum))
                P[:, :3] = lo + (hi_c - lo) * lum[:, None] ** 0.8
                img.pixels.foreach_set(P.ravel())
                img.update()
                done[img.name] = img
            new = image_material(mat.name, img, modes.get(mat.name.split(".")[0], "OPAQUE"))
            new.use_backface_culling = False
            me.materials[i] = new
        staged = os.path.join(args.out_dir, name + ".staged.glb")
        size = export(staged, arm, [hair])
        while size > B["hairBytes"]:
            for img in done.values():
                img.scale(img.size[0] // 2, img.size[1] // 2)
            size = export(staged, arm, [hair])
        return {"tris": tris([hair]), "source_tris": src_tris, "bytes": size, 
                "texture_px": sorted({tuple(i.size) for i in done.values()}), "sec_bones": sorted(extras),
                "stripped_materials": len(strip), "bang_verts_protected": len(kept)}

    # ---- run

    os.makedirs(args.out_dir, exist_ok=True)
    report_path = os.path.join(args.out_dir, recipe["report"])
    report = {}
    want = lambda n: args.only is None or n in args.only  # noqa: E731
    staged = []
    for name, o in recipe["outfits"].items():
        if not want(name) and not (o.get("capelet") and want(o["capelet"])):
            continue
        rep, geo = build_outfit(name, o)
        report[name] = rep
        staged.append(name)
        if o.get("capelet"):
            report[o["capelet"]] = build_capelet(o["capelet"], geo)
            staged.append(o["capelet"])
    for name, h in recipe["hair"].items():
        if want(name):
            report[name] = build_hair(name, h)
            staged.append(name)
    base_rest = rest_pose(base_glb)
    for n in staged:
        p = os.path.join(args.out_dir, n + ".staged.glb")
        mm, deg, shared = rest_parity({k: v for k, v in rest_pose(p).items() if k in CORE}, base_rest)
        assert mm <= B["restPosMm"] and deg <= B["restRotDeg"], f"{n} rest off the base: {mm:.3f} mm / {deg:.4f} deg"
        report[n]["rest_parity"] = {"max_pos_mm": round(mm, 4), "max_rot_deg": round(deg, 5), "joints": len(shared)}
    if not args.no_stamp:
        sha = hashlib.sha256(open(__file__, "rb").read()).hexdigest()
        for n in staged:
            subprocess.run(["node", os.path.join(FORGE, "stamp.mjs"), os.path.join(args.out_dir, n + ".staged.glb"),
                            "--blender", bpy.app.version_string.split()[0], "--blend-sha", sha], check=True)
    for n in staged:
        os.replace(os.path.join(args.out_dir, n + ".staged.glb"), os.path.join(args.out_dir, n + ".glb"))
    for name, o in recipe["outfits"].items():
        if name in staged:
            for alias in o.get("aliases", []):
                shutil.copy2(os.path.join(args.out_dir, name + ".glb"), os.path.join(args.out_dir, alias + ".glb"))
    update_slots(os.path.join(args.out_dir, recipe["slotsJson"]), recipe)
    report["base"] = {"neck_z": round(neck_z, 4), "Head_z": round(head_z, 4), "head_end_z": round(top, 4),
                      "race_height_m": height,
                      "neck_threshold_z": round(neck_z + B["neckClearanceFrac"] * (head_z - neck_z), 4)}
    merged = json.load(open(report_path)) if os.path.exists(report_path) else {}  # --only runs add to the report
    merged.pop("gates", None)  # F-397: stale; formula_b_gates.mjs --report writes the live run
    merged.update(report)
    with open(report_path, "w") as fh:
        json.dump(merged, fh, indent=1)
    print("FORMULA_B_REPORT " + json.dumps({n: {k: report[n].get(k) for k in ("tris", "bytes")} for n in staged}))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        blender_main(argv)
    except LicenseError as err:
        print(f"LICENSE_REFUSED {err}", file=sys.stderr)
        sys.exit(2)
    except Exception:  # blender -b --python exits 0 on an uncaught exception; a failed check must fail the run
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
