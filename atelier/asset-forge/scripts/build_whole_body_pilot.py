"""F-401 (#336 Wave 1A) $0 whole-body outfit pilots: one continuous capped-scalp rigged GLB per outfit.

Source: the audited char_elf_f_base.glb (F-386, built from the CC0 VRoid donor HairSample_Female.vrm, whose license
is re-checked fail-closed here). Per outfit:
  - FaceMesh + the five Body*Mesh regions join into ONE mesh and the skin seams weld (no neck cut);
  - every VRoid face sub-material (skin front, eye white/iris/highlight/extra, eyeline, eyelash, mouth) is flattened
    by an unlit front orthographic bake into ONE `Face` material on the canonical faceUvLayout (forge.config.json),
    brows excluded, so the base face is eyebrow-free; the brow, eyeline, eyelash and highlight cards are then dropped;
  - the crown is pulled in until it sits scalpClearance.targetM inside the inner shell of every fitted wig;
  - cloth is retinted per outfit; the 24 master joints stay at the base rest pose (handslot/prop extras dropped).
Shared outputs on the same canonical UV: iris_mask_standard.png (R left iris, G right iris, B sclera/catchlight)
and eyebrow_01..03 alpha overlays. Everything lands in the gitignored studio-cache; then every pilot must pass
`validate.mjs --kind wholeBodyOutfit` and the slot sidecar must pass checkSlotMeta, or the run fails.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_whole_body_pilot.py -- \
      --cache-dir game-client/studio-cache --sheet <png>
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
from build_elf_modular_hero import (
    ARM_DOWN_DEG,
    BODY_TOP_M,
    DONORS,
    EXPRESSIONS,
    VRM_TO_CANONICAL,
    LicenseError,
    check_license,
    expression_binds,
    smoothstep,
)

DONOR = "HairSample_Female.vrm"
BASE = "char_elf_f_base.glb"
HAIRS = ("hair_elf_long_wave.glb", "hair_elf_glaze_bob.glb")
REGIONS = ["head", "torso", "arms", "legs", "hands", "feet"]
SLOTS = "elf_f_whole_body.slots.json"
RIGHTS = f"CC0 (VRoid Studio sample {DONOR}, via {BASE}); F-401 build_whole_body_pilot.py"
# Outfit palettes: (Tops multiply tint, Shoes multiply tint) over the donor cloth luminance. The hero outfits
# (elf_f_glaze_singer, elf_f_silvercrest_vanguard) come from build_whole_body_wave2.py on top of this scout.
OUTFITS = {"elf_f_hearthbloom_scout": ((1.00, 0.66, 0.40), (0.62, 0.42, 0.28))}
RENAME = {"F00_002_02_Body_00_SKIN": "Body_SKIN", "F00_000_00_Face_00_SKIN": "Head_SKIN",
          "F00_002_01_Tops_01_CLOTH": "Outfit_CLOTH", "F00_002_01_Shoes_01_CLOTH": "Shoes_CLOTH"}
FACE_SKIN = "F00_000_00_Face_00_SKIN"
DROPPED_AFTER_BAKE = ("FaceBrow", "FaceEyeline", "FaceEyelash", "EyeHighlight", "EyeExtra", "FaceMouth")
NOT_BAKED = ("FaceBrow", "FaceMouth")
MOUTH_SLIT_VERTS = 32  # HairSample_Female.vrm: the open mouth slit loop on FACE_SKIN
MOUTH_ZONE_M = (0.02, 0.012)  # half width, half height around the slit: flattened, and its polygons all join Face
MOUTH_RING = 1.7  # the cheek/chin ring the flat mouth surface is fitted to, in MOUTH_ZONE_M ellipse units
MOUTH_UV = ((0.38, 0.62), (0.68, 0.85))  # canonical mouth patch on the Face layout: u, glTF v (rows top-down)
MOUTH_TOL = 0.05  # a mouth-patch texel this far off the patch's median skin colour is a lip line or gloss
FACE_FRONT_MIN = 0.3  # a face-skin polygon joins Face when its normal faces the camera at least this much
WELD_M = 1e-5  # the donor's Face/Body seam and UV-split vertices coincide exactly
REST_TOL_M = 0.001
BAKE_PX = 1024


def read_json(path):
    return json.loads(Path(path).read_text())


def merge_slots(path, entries):
    """The slot sidecar with `entries` replacing only their own keys: other builders' outfits survive a rebuild."""
    doc = read_json(path) if os.path.exists(path) else {}
    doc.update(entries)
    return doc


def outfit_slot(name, rights):
    return {"scene": f"res://studio-cache/{name}.glb", "kind": "wholeBodyOutfit", "slot": "outfit",
            "hideBodyRegions": REGIONS, "baseSkeleton": "char_elf_f_base", "cappedScalp": True,
            "faceMaterial": read_json(os.path.join(FORGE, "forge.config.json"))["kinds"]["wholeBodyOutfit"][
                "faceMaterialName"], "rights": rights}


def mouth_patch(rows):
    """The MOUTH_UV texels of an image given as rows top-down (lists or a numpy array)."""
    h, w = len(rows), len(rows[0])
    (u0, u1), (v0, v1) = MOUTH_UV
    return [row[int(u0 * w):math.ceil(u1 * w)] for row in rows[int(v0 * h):math.ceil(v1 * h)]]


def mouth_defects(rows, tol=MOUTH_TOL):
    """Mouth-patch texels more than `tol` off the patch's median skin colour on any channel (a painted lip line or
    gloss highlight). [] = mouthless."""
    px = [tuple(float(c) for c in p[:3]) for row in mouth_patch(rows) for p in row]
    med = [sorted(ch)[len(ch) // 2] for ch in zip(*px)]
    return [p for p in px if max(abs(a - b) for a, b in zip(p, med)) > tol]


def inpaint_mouth(albedo, np, tol=MOUTH_TOL / 2, rounds=1500, margin=12):
    """Repaint the whole MOUTH_UV patch of a bottom-up RGBA array, in place, as a harmonic membrane of the clean skin
    in a `margin` px ring around it: lips, gloss and any tone step vanish and the patch luminance-matches the cheek
    and philtrum at every edge. Ring texels more than `tol` off the ring's skin median (the nose dot's tail) are no
    boundary and keep their paint. Returns the patch texels changed by more than tol."""
    rows = albedo[::-1]
    h, w = rows.shape[:2]
    (u0, u1), (v0, v1) = MOUTH_UV
    r0, r1, c0, c1 = int(v0 * h), math.ceil(v1 * h), int(u0 * w), math.ceil(u1 * w)
    win = rows[r0 - margin:r1 + margin, c0 - margin:c1 + margin, :3]
    patch = np.zeros(win.shape[:2], dtype=bool)
    patch[margin:-margin, margin:-margin] = True
    skin = np.median(win[~patch], axis=0)
    known = ~patch & (np.abs(win - skin).max(-1) <= tol)
    fill = win.copy()
    fill[~known] = skin
    for _ in range(rounds):
        p = np.pad(fill, ((1, 1), (1, 1), (0, 0)), mode="edge")
        fill[~known] = ((p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4)[~known]
    changed = int((np.abs(fill - win).max(-1)[patch] > tol).sum())
    win[patch] = fill[patch]
    return changed


# brow centrelines per style, in donor brow units (t: 0 inner end -> 1 tail; heights in stroke thicknesses, + = up):
# (arch height, peak t, inner end offset, tail offset, angular peak, head width, tail width)
BROW_STYLES = {
    "eyebrow_01_soft_arch.png": (1.0, 0.5, 0.0, 0.0, False, 1.2, 0.85),
    "eyebrow_02_straight.png": (0.0, 0.5, 0.0, -0.3, False, 1.0, 0.45),
    "eyebrow_03_confident.png": (3.0, 0.6, -1.5, -1.2, True, 1.35, 0.75),
}


def brow_centre_y(t, arch, peak, start, end, angular):
    """A brow centreline height at t: a smooth half-sine arch (soft) or two straight legs meeting at a sharp peak
    (angular), on a baseline running from `start` at the inner end to `end` at the tail."""
    base = start + (end - start) * t
    if angular:
        leg = t / peak if t <= peak else (1 - t) / (1 - peak)
        return base + (arch - start * (1 - peak) - end * peak) * leg
    return base + arch * math.sin(math.pi * (t / peak * 0.5 if t <= peak else 0.5 + (t - peak) / (1 - peak) * 0.5))


def brow_styles(a, np, samples=160):
    """The three brow overlays drawn as tapered strokes over the donor brow's extents (alpha `a`, bottom-up rows):
    01 a thick smooth round arch, 02 straight, 03 an angled arch with a sharp peak and heavy head, so 01 and 03
    read as different shapes at sheet scale. {png name: alpha array}."""
    ys, xs = np.nonzero(a > 0.3)
    assert len(xs), "donor brow render is empty"
    h, w = a.shape
    mid = w / 2
    thick = 0.25 * (ys.max() - ys.min())
    r0, r1 = max(0, int(ys.min() - 6 * thick)), min(h, int(ys.max() + 6 * thick))
    yy, xx = np.mgrid[r0:r1, 0:w]
    out = {}
    for name, (arch, peak, start, end, angular, head_w, tail_w) in BROW_STYLES.items():
        band = np.zeros((r1 - r0, w), dtype=np.float32)
        for side in (xs < mid, xs >= mid):
            sx, sy = xs[side], ys[side]
            inner, outer = (sx.max(), sx.min()) if sx.mean() < mid else (sx.min(), sx.max())
            base_y = float(np.median(sy))
            for t in np.linspace(0, 1, samples):
                px = inner + (outer - inner) * t
                py = base_y + thick * brow_centre_y(t, arch, peak, start, end, angular)
                rad = thick * (head_w + (tail_w - head_w) * t)
                band = np.maximum(band, np.clip(1.5 - np.hypot(xx - px, yy - py) / max(rad, 1), 0, 1))
        alpha = np.zeros_like(a)
        alpha[r0:r1] = band
        out[name] = alpha
    return out


def pad_outside(albedo, keep, np, rounds=64):
    """Texels no Face polygon covers (the render's black background past the jaw, the neck under the chin) bleed
    into the jaw edge through bilinear filtering and mips as brown patches: edge-extend the covered colours into
    them, `rounds` px deep, the rest the covered median. In place on an RGBA array; returns texels refilled."""
    fill, known = albedo[..., :3].copy(), keep.copy()
    for _ in range(rounds):
        p = np.pad(fill * known[..., None], ((1, 1), (1, 1), (0, 0)))
        k = np.pad(known, 1).astype(np.float32)
        s = p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
        n = k[:-2, 1:-1] + k[2:, 1:-1] + k[1:-1, :-2] + k[1:-1, 2:]
        grow = ~known & (n > 0)
        fill[grow] = s[grow] / n[grow][:, None]
        known |= grow
    fill[~known] = np.median(albedo[keep][:, :3], axis=0)
    albedo[..., :3] = fill
    return int((~keep).sum())


# ---- Blender helpers shared with build_whole_body_wave2.py -------------------------------------------
def reset():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(path):
    import bpy
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, bone_heuristic="BLENDER")
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.type == "MESH" and not o.vertex_groups:  # importer bone-shape icospheres
            bpy.data.objects.remove(o, do_unlink=True)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    arm.animation_data_clear()
    arm.data.pose_position = "REST"
    return arm, [o for o in new if o.type == "MESH"]


def joint(arm, name):
    return arm.matrix_world @ arm.data.bones[name].head_local


def image_of(mat):
    """The base-colour image of a material (the donor's MToon graph also carries normal/matcap images)."""
    nodes = [n for n in (mat.node_tree.nodes if mat.node_tree else ()) if n.type == "TEX_IMAGE" and n.image]
    linked = [n for n in nodes if any(lk.to_socket.name == "Base Color" for lk in n.outputs[0].links)]
    pick = linked or nodes
    return pick[0].image if pick else None


def pixels(img):
    import numpy as np
    return np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], 4)


def save_png(arr, path):
    import bpy
    import numpy as np
    img = bpy.data.images.new(os.path.basename(path), arr.shape[1], arr.shape[0], alpha=True)
    img.pixels[:] = np.clip(arr, 0, 1).ravel()
    img.filepath_raw, img.file_format = path, "PNG"
    img.save()
    bpy.data.images.remove(img)


def blender_main(argv):
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    ap = argparse.ArgumentParser(prog="build_whole_body_pilot.py")
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--donors", default=DONORS)
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--only", nargs="+", choices=sorted(OUTFITS), default=sorted(OUTFITS),
                    help="outfits to rebuild; every other outfit's GLB and slot entry is left untouched")
    args = ap.parse_args(argv)
    built = {n: OUTFITS[n] for n in args.only}
    cache = os.path.abspath(args.cache_dir)
    check_license(os.path.join(args.donors, DONOR))
    config = read_json(os.path.join(FORGE, "forge.config.json"))
    layout, scalp = config["faceUvLayout"], config["scalpClearance"]
    face_name = config["kinds"]["wholeBodyOutfit"]["faceMaterialName"]
    masters = set(read_json(os.path.join(FORGE, config["kinds"]["wholeBodyOutfit"]["masterRig"]))["joints"])
    engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}

    def packed_png(arr, path):
        """An image the exporter embeds byte-for-byte: written to disk, loaded, packed, file removed."""
        save_png(arr, path)
        img = bpy.data.images.load(path)
        img.pack()
        os.remove(path)
        return img

    # ---- donor body on the base armature ----------------------------------------------------------------
    # The decimated base has a Formula B neck cut and open skin; the donor's Face + Body are watertight and in
    # budget, so the pilot body comes straight from the donor, posed and scaled exactly as F-386 did, and binds to
    # the base's own armature. The donor joints are asserted to land on the base joints (<= REST_TOL_M).
    def base_armature():
        arm, meshes = import_glb(os.path.join(cache, BASE))
        for o in meshes:
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.orphans_purge(do_recursive=True)  # the base's VRoid material names must stay free for the donor
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        for b in [b for b in arm.data.edit_bones if b.name not in masters]:
            arm.data.edit_bones.remove(b)
        bpy.ops.object.mode_set(mode="OBJECT")
        return arm

    def apply_transforms(arm, meshes, mat):
        arm.matrix_world = mat @ arm.matrix_world
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for o in [arm, *meshes]:
            o.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    def normalize(arm, meshes):
        """F-386 normalize: face -Y, scale the hairless body top to BODY_TOP_M, hips centred, feet at z=0."""
        if joint(arm, "J_Bip_L_ToeBase").y > joint(arm, "J_Bip_L_Foot").y:
            apply_transforms(arm, meshes, Matrix.Rotation(math.pi, 4, "Z"))
        scale = BODY_TOP_M / max((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
        apply_transforms(arm, meshes, Matrix.Scale(scale, 4))
        zmin = min((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
        hips = joint(arm, "J_Bip_C_Hips")
        apply_transforms(arm, meshes, Matrix.Translation(Vector((-hips.x, -hips.y, -zmin))))
        return scale

    def a_pose(arm, meshes):
        """F-386 A-pose: upper arms down ARM_DOWN_DEG, baked into the body and made the rest pose."""
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="POSE")
        for side, sgn in (("L", 1), ("R", -1)):
            pb = arm.pose.bones[f"J_Bip_{side}_UpperArm"]
            d = (joint(arm, f"J_Bip_{side}_LowerArm") - joint(arm, f"J_Bip_{side}_UpperArm")).normalized()
            a = math.radians(ARM_DOWN_DEG)
            rot = d.rotation_difference(Vector((sgn * math.cos(a), d.y, -math.sin(a))).normalized()).to_matrix()
            m = pb.bone.matrix_local.to_3x3()
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = (m.inverted() @ rot @ m).to_quaternion()
        bpy.ops.object.mode_set(mode="OBJECT")
        for o in meshes:
            if o.data.shape_keys:  # the face: head weights only, untouched by the arm pose
                continue
            mod = next(m for m in o.modifiers if m.type == "ARMATURE")
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="POSE")
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.mode_set(mode="OBJECT")

    def morphs(face, doc, scale):
        """F-386 morph contract: closed neutral mouth baked into every key, the 5 eye/brow keys kept and faded out
        below the eyes, every other key removed."""
        binds = expression_binds(doc)
        kb = face.data.shape_keys.key_blocks
        fm = next(m for m in doc["meshes"] if m["name"].startswith("Face"))
        names = (fm.get("extras") or fm["primitives"][0]["extras"])["targetNames"]
        close = kb[f"target_{next(i for i, n in enumerate(names) if n.endswith('Fcl_MTH_Neutral'))}"]
        shut = [c.co - b.co for c, b in zip(close.data, kb[0].data)]
        for k in kb:
            if k is not close:
                for d, x in zip(shut, k.data):
                    x.co += d
        mats = face.data.materials
        eye_z = min(face.data.vertices[v].co.z for p in face.data.polygons
                    if "EyeWhite" in mats[p.material_index].name for v in p.vertices)
        cut0, cut1 = eye_z - 0.03 * scale / 0.675, eye_z - 0.012 * scale / 0.675
        basis = [v.co.copy() for v in kb[0].data]
        for new, i in binds.items():
            k = kb[f"target_{i}"]
            for j, b in enumerate(basis):
                k.data[j].co = b + (k.data[j].co - b) * smoothstep(cut0, cut1, b.z)
            k.name = new
        for k in list(kb)[1:]:
            if k.name not in EXPRESSIONS:
                face.shape_key_remove(k)

    def fold_weights(obj, arm):
        """Donor groups -> canonical joints (helpers summed into their nearest canonical ancestor), <= 4 influences."""
        def canonical(group):
            b = arm.data.bones.get(group)
            while b is not None and b.name not in VRM_TO_CANONICAL:
                b = b.parent
            return VRM_TO_CANONICAL[b.name] if b is not None else None
        names = {vg.index: canonical(vg.name) for vg in obj.vertex_groups}
        rows = []
        for v in obj.data.vertices:
            w = {}
            for g in v.groups:
                if names[g.group] and g.weight > 1e-5:
                    w[names[g.group]] = w.get(names[g.group], 0.0) + g.weight
            top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
            tot = sum(x for _, x in top)
            assert tot > 0, f"{obj.name} vertex {v.index} has no canonical weight"
            rows.append([(b, x / tot) for b, x in top if x / tot >= 0.01])
        obj.vertex_groups.clear()
        for i, row in enumerate(rows):
            tot = sum(x for _, x in row)
            for b, x in row:
                (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add([i], x / tot, "REPLACE")

    def elf_ears(face, head, scale):
        """F-386 elf ears: each native ear pulled up-back-out into one long swept point (basis and every key)."""
        keys = face.data.shape_keys.key_blocks
        moved = 0
        for v in face.data.vertices:
            c = v.co
            ax, zr, yr = abs(c.x) / scale, (c.z - head.z) / scale, (c.y - head.y) / scale
            t = smoothstep(0.088, 0.104, ax) * smoothstep(0.015, 0.085, zr) * smoothstep(-0.01, 0.01, yr)
            if t < 1e-3 or zr > 0.10:
                continue
            d = Vector(((1 if c.x > 0 else -1) * 0.050 * t, 0.075 * t, 0.042 * t ** 1.4)) * scale
            for k in keys:
                k.data[v.index].co += d
            c += d
            moved += 1
        assert moved > 20, f"elf ear morph found only {moved} ear vertices"

    def match_tone(body):
        """F-386: scale the face skin texture so its median skin tone equals the body skin texture's."""
        imgs = {k: image_of(next(m for m in body.data.materials if k in m.name)) for k in ("Body_00", "Face_00")}
        px = {k: pixels(i).reshape(-1, 4) for k, i in imgs.items()}
        med = {k: np.median(p[(p[:, 3] > 0.5) & (p[:, :3].sum(1) > 1.5), :3], axis=0) for k, p in px.items()}
        f = px["Face_00"]
        f[:, :3] = np.clip(f[:, :3] * (med["Body_00"] / med["Face_00"]), 0, 1)
        imgs["Face_00"].pixels[:] = f.ravel()
        imgs["Face_00"].update()

    def build_body(arm):
        doc = check_license(os.path.join(args.donors, DONOR))
        # M1 fix: build mat_factors from doc["materials"] (Audy H4 rule: read baseColorFactor directly, not via BSDF)
        mat_factors = {}
        for mat in doc.get("materials", []):
            pbr = mat.get("pbrMetallicRoughness", {})
            bcf = pbr.get("baseColorFactor")
            if bcf and mat.get("name"):
                mat_factors[mat["name"]] = bcf
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(args.donors, DONOR))
        new = [o for o in bpy.data.objects if o not in before]
        darm = next(o for o in new if o.type == "ARMATURE")
        keep = [o for o in new if o.type == "MESH" and o.name.split(".")[0] in ("Face", "Body")]
        for o in new:
            if o is not darm and o not in keep:
                bpy.data.objects.remove(o, do_unlink=True)
        face = next(o for o in keep if o.name.startswith("Face"))
        scale = normalize(darm, keep)
        a_pose(darm, keep)
        morphs(face, doc, scale)
        pos = {c: joint(darm, j) for j, c in VRM_TO_CANONICAL.items()}
        off = {c: (p - joint(arm, c)).length for c, p in pos.items()}
        worst = max(off, key=off.get)
        assert off[worst] <= REST_TOL_M, f"donor joint {worst} lands {off[worst] * 1000:.3f} mm off the base"
        for o in keep:
            fold_weights(o, darm)
        elf_ears(face, pos["Head"], scale)
        for o in keep:
            mw = o.matrix_world.copy()
            o.parent = arm
            o.matrix_world = mw
            for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
                o.modifiers.remove(m)
            o.modifiers.new("Armature", "ARMATURE").object = arm
        bpy.data.objects.remove(darm, do_unlink=True)
        bpy.ops.object.select_all(action="DESELECT")
        for o in keep:
            o.select_set(True)
        bpy.context.view_layer.objects.active = face
        bpy.ops.object.join()
        body = face
        body.name = body.data.name = "WholeBody"
        bm = bmesh.new()
        bm.from_mesh(body.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD_M)
        bm.to_mesh(body.data)
        bm.free()
        match_tone(body)
        return body, round(off[worst] * 1000, 4), mat_factors

    def open_skin_edges(body):
        skin = {i for i, m in enumerate(body.data.materials) if m.name.endswith("_SKIN")}
        bm = bmesh.new()
        bm.from_mesh(body.data)
        n = sum(1 for e in bm.edges if e.is_boundary and any(f.material_index in skin for f in e.link_faces))
        bm.free()
        return n

    def seal_mouth(body, head):
        """Close the donor's open mouth slit with skin triangles across its rim (no new vertices, so every morph
        is untouched); the inner FaceMouth surface is dropped after the bake, leaving the skin closed."""
        names = [m.name for m in body.data.materials]
        skin, skins = names.index(FACE_SKIN), {i for i, n in enumerate(names) if n.endswith("_SKIN")}
        bm = bmesh.new()
        bm.from_mesh(body.data)
        uv = bm.loops.layers.uv.active
        mw = body.matrix_world

        def at_mouth(v):
            c = mw @ v.co
            return abs(c.x) < 0.03 and -0.03 < c.z - head.z < 0.04 and c.y < head.y

        rim = [e for e in bm.edges if sum(f.material_index in skins for f in e.link_faces) == 1
               and any(f.material_index == skin for f in e.link_faces) and all(at_mouth(v) for v in e.verts)]
        ring = {v for e in rim for v in e.verts}
        assert len(ring) == MOUTH_SLIT_VERTS, f"mouth slit rim has {len(ring)} vertices, expected {MOUTH_SLIT_VERTS}"
        new = [g for g in bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=rim)["geom"]
               if isinstance(g, bmesh.types.BMFace)]
        assert new, "mouth slit fill produced no faces"
        for f in new:
            f.material_index, f.smooth = skin, True
            if (mw.to_3x3() @ f.normal).y > 0:
                f.normal_flip()
            for lp in f.loops:
                src = next(o for o in lp.vert.link_loops if o.face.material_index == skin and o.face not in new)
                lp[uv].uv = src[uv].uv
        centre = sum((mw @ v.co for v in ring), Vector()) / len(ring)
        bm.to_mesh(body.data)
        bm.free()
        return {"rim_verts": len(ring), "fill_tris": len(new), **flatten_mouth(body, centre), "centre": centre[:]}

    def flatten_mouth(body, centre):
        """The lips still bulge around the sealed slit and shade as lips: every vertex inside the MOUTH_ZONE_M
        ellipse (curled-in lips too) is laid onto a quadratic depth surface y = f(x, z) fitted to the cheek/chin
        ring around it, blended out over the zone's outer quarter; the same offset goes on every shape key."""
        me, mw = body.data, body.matrix_world
        inv = mw.to_3x3().inverted()
        world = [mw @ v.co for v in me.vertices]
        ell = [math.hypot((c.x - centre.x) / MOUTH_ZONE_M[0], (c.z - centre.z) / MOUTH_ZONE_M[1]) for c in world]
        ring = [c for c, d in zip(world, ell) if 1.0 <= d <= MOUTH_RING and c.y < centre.y + 0.004]
        terms = lambda x, z: [1.0, x, z, x * x, z * z, x * z]  # noqa: E731
        coef = np.linalg.lstsq(np.array([terms(c.x - centre.x, c.z - centre.z) for c in ring]),
                               np.array([c.y for c in ring]), rcond=None)[0]
        keys = me.shape_keys.key_blocks if me.shape_keys else []
        moved = 0
        for i, (c, d) in enumerate(zip(world, ell)):
            if d >= 1.0 or c.y > centre.y + 0.012:
                continue
            y = float(np.dot(coef, terms(c.x - centre.x, c.z - centre.z)))
            off = inv @ Vector((0, (y - c.y) * (1.0 - smoothstep(0.75, 1.0, d)), 0))
            me.vertices[i].co += off
            for kb in keys:
                kb.data[i].co += off
            moved += 1
        return {"flattened_verts": moved, "ring_verts": len(ring), "coef": [float(c) for c in coef]}

    def smooth_mouth_normals(body, centre, rounds=300):
        """The flattened zone kept its lip facets, and a fitted-surface normal still lit it a cel band brighter than
        the cheeks (a pale wedge under the nose): every vertex inside MOUTH_RING takes a harmonic fill of the real
        face normals around the zone (each the normalised mean of its neighbours', the ring held fixed), so the cel
        bands run on through the zone. Runs after the FaceMouth drop, so no later topology change re-derives these."""
        me, mw = body.data, body.matrix_world
        world = [mw @ v.co for v in me.vertices]
        zone = {i for i, c in enumerate(world) if c.y <= centre.y + 0.012 and math.hypot(
            (c.x - centre.x) / MOUTH_ZONE_M[0], (c.z - centre.z) / MOUTH_ZONE_M[1]) < MOUTH_RING}
        me.update()
        normals = [n.vector.copy() for n in me.corner_normals]
        vn = [Vector() for _ in me.vertices]
        for lp in me.loops:
            vn[lp.vertex_index] += normals[lp.index]
        vn = [n.normalized() for n in vn]
        nbrs = {i: [] for i in zone}
        for e in me.edges:
            a, b = e.vertices
            if a in zone:
                nbrs[a].append(b)
            if b in zone:
                nbrs[b].append(a)
        for _ in range(rounds):
            step = {i: sum((vn[j] for j in nbrs[i]), Vector()).normalized() for i in zone}
            for i, n in step.items():
                vn[i] = n
        done = 0
        for lp in me.loops:
            if lp.vertex_index in zone:
                normals[lp.index] = vn[lp.vertex_index]
                done += 1
        me.normals_split_custom_set(normals)
        return done

    # ---- unified Face material --------------------------------------------------------------------------------
    def frame(head_z):
        (x0, x1), (y0, y1) = layout["frameXM"], layout["frameYAboveAnchorM"]
        return x0, x1, head_z + y0, head_z + y1

    def face_polys(body, fr, mouth):
        """Face-skin polygons facing the camera, plus every one in the sealed mouth zone: the curled lips face
        up/down, and left on Head_SKIN they would show the donor texture's painted lips."""
        x0, x1, z0, z1 = fr
        mats = body.data.materials
        out = []
        for p in body.data.polygons:
            name = mats[p.material_index].name
            if name.endswith(("_EYE", "_FACE")):
                out.append(p.index)
            elif name == FACE_SKIN:
                co = [body.matrix_world @ body.data.vertices[v].co for v in p.vertices]
                n = (body.matrix_world.to_3x3() @ p.normal).normalized()
                at_mouth = all(abs(c.x - mouth.x) <= MOUTH_ZONE_M[0] and abs(c.z - mouth.z) <= MOUTH_ZONE_M[1]
                               and c.y < mouth.y + MOUTH_ZONE_M[1] for c in co)
                if (-n.y >= FACE_FRONT_MIN or at_mouth) and all(x0 <= c.x <= x1 and z0 <= c.z <= z1 for c in co):
                    out.append(p.index)
        return out

    def front_render(body, fr, shade, path, mat_factors=None):
        """Unlit front-orthographic render of the face frame; shade(material) -> (rgb, use_alpha, image) or None.
        mat_factors: {material_name: baseColorFactor} from glTF doc to multiply tex color (Audy H4 rule)."""
        x0, x1, z0, z1 = fr
        sc = bpy.context.scene
        originals = list(body.data.materials)
        for i, m in enumerate(originals):
            spec = shade(m)
            em = bpy.data.materials.new(f"bake_{i}")
            em.use_nodes = True
            nt = em.node_tree
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            if spec is None:
                nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], out.inputs[0])
            else:
                rgb, use_alpha, img = spec
                emit = nt.nodes.new("ShaderNodeEmission")
                tex = nt.nodes.new("ShaderNodeTexImage") if img else None
                if tex:
                    tex.image = img
                if rgb is None:
                    # M1 fix: read baseColorFactor from doc["materials"] by name, not Principled BSDF
                    factor = mat_factors.get(m.name) if mat_factors else None
                    if factor and tex:
                        # Multiply texture color by baseColorFactor via MixRGB
                        mul = nt.nodes.new("ShaderNodeMix")
                        mul.data_type = "RGBA"
                        mul.blend_type = "MULTIPLY"
                        mul.inputs[0].default_value = 1.0  # factor (fully mixed)
                        nt.links.new(tex.outputs["Color"], mul.inputs["A"])
                        mul.inputs["B"].default_value = (*factor[:3], 1.0)
                        nt.links.new(mul.outputs["Result"], emit.inputs["Color"])
                    else:
                        nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
                else:
                    emit.inputs["Color"].default_value = (*rgb, 1)
                mix = nt.nodes.new("ShaderNodeMixShader")
                nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
                nt.links.new(emit.outputs[0], mix.inputs[2])
                if use_alpha and tex:
                    nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
                else:
                    mix.inputs[0].default_value = 1.0
                nt.links.new(mix.outputs[0], out.inputs[0])
            if hasattr(em, "surface_render_method"):
                em.surface_render_method = "DITHERED"
            else:
                em.blend_method = "HASHED"
            body.data.materials[i] = em
        sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
        if hasattr(sc, "eevee"):
            sc.eevee.taa_render_samples = 64
        sc.view_settings.view_transform = "Standard"
        sc.render.film_transparent = True
        sc.render.dither_intensity = 0.0  # M2 fix: eliminate 1/255 dither noise on mask renders
        sc.render.resolution_x = sc.render.resolution_y = BAKE_PX
        sc.render.resolution_percentage = 100
        cam = bpy.data.objects.new("bake_cam", bpy.data.cameras.new("bake_cam"))
        sc.collection.objects.link(cam)
        cam.data.type, cam.data.ortho_scale = "ORTHO", max(x1 - x0, z1 - z0)
        cam.location, cam.rotation_euler = ((x0 + x1) / 2, -1.0, (z0 + z1) / 2), (math.pi / 2, 0, 0)
        sc.camera = cam
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        for i, m in enumerate(originals):
            body.data.materials[i] = m
        img = bpy.data.images.load(path)
        arr = pixels(img)
        bpy.data.images.remove(img)
        os.remove(path)
        return arr  # rows bottom-up (Blender pixel order)

    def alpha_mat(m):
        return not m.name.endswith("_SKIN") and m.name != "F00_000_00_EyeWhite_00_EYE"

    def bake_face(body, fr, tmp, mat_factors=None):
        albedo = front_render(body, fr, lambda m: None if any(k in m.name for k in NOT_BAKED)
                              else (None, alpha_mat(m), image_of(m)), tmp + ".albedo.png", mat_factors)
        solid = albedo[..., 3] > 0.99  # the silhouette's anti-aliased texels are darkened by the clear background
        albedo[..., 3] = 1.0

        def mask_shade(m):
            if any(k in m.name for k in NOT_BAKED):
                return None
            if "EyeIris" in m.name:
                return "iris"
            if "EyeWhite" in m.name or "EyeHighlight" in m.name:
                return ((0, 0, 1), alpha_mat(m), image_of(m))
            return ((0, 0, 0), alpha_mat(m), image_of(m))

        # iris is split by side: two renders keep the material table untouched (left = +X = image right half)
        cx = (fr[0] + fr[1]) / 2
        renders = {}
        for side, rgb in (("left", (1, 0, 0)), ("right", (0, 1, 0))):
            renders[side] = front_render(
                body, fr, lambda m, rgb=rgb: (rgb, True, image_of(m)) if mask_shade(m) == "iris" else mask_shade(m),
                tmp + f".{side}.png")
        cols = np.arange(BAKE_PX)
        right_half = (fr[0] + (cols + 0.5) / BAKE_PX * (fr[1] - fr[0])) > cx
        mask = np.where(right_half[None, :, None], renders["left"], renders["right"])
        # M2 fix: zero-clamp < 0.02 to eliminate 1/255 dither noise on iris_mask_standard.png
        mask[mask < 0.02] = 0.0
        mask[..., 3] = 1.0
        iris = np.maximum(mask[..., 0], mask[..., 1])[..., None]  # neutral grey iris: the shader tints it per eye
        lum = albedo[..., :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        albedo[..., :3] = albedo[..., :3] * (1 - iris) + lum[..., None] * iris
        inpainted = inpaint_mouth(albedo, np)
        bad = mouth_defects(albedo[::-1])
        assert not bad, f"mouth patch keeps {len(bad)} lip/gloss texels after the inpaint"
        report.setdefault("mouth_patch", {"uv": MOUTH_UV, "inpainted_px": inpainted, "defect_px": len(bad)})
        brow = front_render(body, fr, lambda m: ((1, 1, 1), True, image_of(m)) if "FaceBrow" in m.name else None,
                            tmp + ".brow.png")
        return albedo, mask, brow, solid

    def face_coverage(body, polys, fr, grow=2):
        """Bottom-up BAKE_PX mask of the texels the Face polygons' front projection covers, grown `grow` px."""
        x0, x1, z0, z1 = fr
        keep = np.zeros((BAKE_PX, BAKE_PX), dtype=bool)
        mw = body.matrix_world
        for pi in polys:
            p = body.data.polygons[pi]
            uv = [((c.x - x0) / (x1 - x0) * BAKE_PX, (c.z - z0) / (z1 - z0) * BAKE_PX)
                  for c in (mw @ body.data.vertices[v].co for v in p.vertices)]
            for a, b, c in ((uv[0], uv[k], uv[k + 1]) for k in range(1, len(uv) - 1)):
                (c0, c1), (r0, r1) = [(max(0, int(min(t) - 1)), min(BAKE_PX, int(max(t) + 2))) for t in zip(a, b, c)]
                if c0 >= c1 or r0 >= r1:
                    continue
                yy, xx = np.mgrid[r0:r1, c0:c1] + 0.5
                d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(d) < 1e-9:
                    continue
                l0 = ((b[1] - c[1]) * (xx - c[0]) + (c[0] - b[0]) * (yy - c[1])) / d
                l1 = ((c[1] - a[1]) * (xx - c[0]) + (a[0] - c[0]) * (yy - c[1])) / d
                keep[r0:r1, c0:c1] |= (l0 >= 0) & (l1 >= 0) & (l0 + l1 <= 1)
        for _ in range(grow):
            p = np.pad(keep, 1)
            keep = keep | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
        return keep

    def assign_face(body, polys, fr, albedo_img):
        x0, x1, z0, z1 = fr
        mat = bpy.data.materials.new(face_name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = albedo_img
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        body.data.materials.append(mat)
        idx = len(body.data.materials) - 1
        uv = body.data.uv_layers.active.data
        for pi in polys:
            p = body.data.polygons[pi]
            p.material_index = idx
            for li in p.loop_indices:
                c = body.matrix_world @ body.data.vertices[body.data.loops[li].vertex_index].co
                uv[li].uv = ((c.x - x0) / (x1 - x0), (c.z - z0) / (z1 - z0))

    def drop_material_polys(body, keys):
        bm = bmesh.new()
        bm.from_mesh(body.data)
        names = [m.name for m in body.data.materials]
        doomed = [f for f in bm.faces if any(k in names[f.material_index] for k in keys)]
        bmesh.ops.delete(bm, geom=doomed, context="FACES")
        bm.to_mesh(body.data)
        bm.free()
        remove_unused_slots(body)

    def remove_unused_slots(body):
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.material_slot_remove_unused()

    # ---- capped scalp -------------------------------------------------------------------------------------------
    def hair_bvhs(paths):
        out = []
        for p in paths:
            arm, meshes = import_glb(p)
            verts, polys = [], []
            for o in meshes:
                base = len(verts)
                verts += [o.matrix_world @ v.co for v in o.data.vertices]
                polys += [tuple(base + i for i in q.vertices) for q in o.data.polygons]
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.objects.remove(arm, do_unlink=True)
            out.append((os.path.basename(p), BVHTree.FromPolygons(verts, polys)))
        return out

    def cap_scalp(body, centre, bvhs):
        """Pull crown vertices toward the skull centre until each sits targetM inside every wig's first ray hit,
        then spread the push over neighbours (max-preserving) so the cap stays smooth; same offset on every key."""
        mw = body.matrix_world
        min_sin = math.sin(math.radians(scalp["minElevationDeg"]))
        n = len(body.data.vertices)
        need, dirs, movable = [0.0] * n, [None] * n, [False] * n
        for v in body.data.vertices:
            d = mw @ v.co - centre
            r = d.length
            if r < 1e-6 or d.z < 0 or abs((mw @ v.co).x) > 0.09:  # below the centre, or an elf ear
                continue
            dirs[v.index], movable[v.index] = d / r, True
            if d.z / r < min_sin:
                continue
            for _, bvh in bvhs:
                hit = bvh.ray_cast(centre, d / r)
                if hit[0] is not None:
                    need[v.index] = max(need[v.index], r - ((hit[0] - centre).length - scalp["targetM"]))
        nbrs = [[] for _ in range(n)]
        for e in body.data.edges:
            a, b = e.vertices
            nbrs[a].append(b)
            nbrs[b].append(a)
        push = list(need)
        for _ in range(12):
            push = [max(need[i], 0.85 * sum(push[j] for j in nbrs[i]) / len(nbrs[i])) if movable[i] and nbrs[i]
                    else push[i] for i in range(n)]
        moved = [(i, push[i]) for i in range(n) if push[i] > 0]
        inv = mw.to_3x3().inverted()
        keys = body.data.shape_keys.key_blocks if body.data.shape_keys else []
        for i, d in moved:
            off = inv @ (dirs[i] * -d)
            body.data.vertices[i].co += off
            for kb in keys:
                kb.data[i].co += off
        return {"moved_vertices": len(moved), "max_push_mm": round(max((d for _, d in moved), default=0) * 1000, 2)}

    # ---- cloth palette ------------------------------------------------------------------------------------------
    def retint(body, tops, shoes):
        for m in body.data.materials:
            tint = tops if m.name == "Outfit_CLOTH" else shoes if m.name == "Shoes_CLOTH" else None
            img = image_of(m) if tint else None
            if not img:
                continue
            px = pixels(img)
            lum = px[..., 0] * 0.299 + px[..., 1] * 0.587 + px[..., 2] * 0.114
            px[..., :3] = np.clip(lum[..., None] * np.array(tint) * 1.35, 0, 1)
            new = packed_png(px, os.path.join(cache, f".{m.name}_retint.png"))
            for nd in m.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image == img:
                    nd.image = new

    def flatten(body):
        """Every material becomes an opaque base-colour-only Principled (toon shading happens in Godot), <= 1024 px."""
        for m in body.data.materials:
            img = image_of(m)
            nt = m.node_tree
            nt.nodes.clear()
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = 0.9, 0.0
            nt.links.new(bsdf.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
            if img is not None:
                if max(img.size) > BAKE_PX:
                    w, h = img.size
                    img.scale(w * BAKE_PX // max(w, h), h * BAKE_PX // max(w, h))
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = img
                nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            m.blend_method = "OPAQUE"
            m.use_backface_culling = True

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

    # ---- brow overlays --------------------------------------------------------------------------------------------
    def eyebrows(brow, fr):
        a = brow[..., 3]
        return {name: np.dstack([np.ones_like(a)] * 3 + [alpha]) for name, alpha in brow_styles(a, np).items()}

    def box_centroid(mask_rows_bottom_up, ch):
        a = mask_rows_bottom_up[::-1, :, ch]  # top-down rows = glTF v
        ys, xs = np.nonzero(a > 0.5)
        return [round(float((xs.mean() + 0.5) / BAKE_PX), 4), round(float((ys.mean() + 0.5) / BAKE_PX), 4)]

    def in_box(uv, box):
        return box[0] <= uv[0] <= box[2] and box[1] <= uv[1] <= box[3]

    # ---- build ------------------------------------------------------------------------------------------------------
    report = {"donor": DONOR, "base": BASE, "hairs": list(HAIRS), "outfits": {}}
    tmp = os.path.join(cache, ".whole_body_tmp")
    stage = os.path.join(cache, ".whole_body_staged")  # published into the cache only after self_check passes
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    shared = None
    for name, (tops, shoes) in built.items():
        reset()
        arm = base_armature()
        head_z = joint(arm, layout["anchorJoint"]).z
        centre = sum((joint(arm, j) for j in scalp["centreJoints"]), Vector()) / len(scalp["centreJoints"])
        body, joint_off_mm, mat_factors = build_body(arm)
        mouth = seal_mouth(body, joint(arm, "Head"))
        fr = frame(head_z)
        cap = cap_scalp(body, centre, hair_bvhs([os.path.join(cache, h) for h in HAIRS]))
        albedo, mask, brow, solid = bake_face(body, fr, tmp, mat_factors)  # after the cap: bake and Face UVs see the final rest shape
        drop_material_polys(body, DROPPED_AFTER_BAKE)
        open_edges = open_skin_edges(body)
        assert open_edges == 0, f"{name}: {open_edges} open skin edges (the whole-body skin must be closed)"
        mouth_centre = Vector(mouth.pop("centre"))
        mouth.pop("coef")
        mouth["smoothed_loops"] = smooth_mouth_normals(body, mouth_centre)
        polys = face_polys(body, fr, mouth_centre)
        mouth["albedo_padded_px"] = pad_outside(albedo, face_coverage(body, polys, fr) & solid, np)
        albedo_img = packed_png(albedo, tmp + ".face.png")
        if shared is None:
            shared = {"iris_mask_standard.png": mask, **eyebrows(brow, fr)}
            cen = {"leftEye": box_centroid(mask, 0), "rightEye": box_centroid(mask, 1)}
            for box, uv in cen.items():
                assert in_box(uv, layout[box]), f"iris {box} centroid {uv} outside layout box {layout[box]}"
            report["iris_centroids_uv"] = cen
        assign_face(body, polys, fr, albedo_img)
        remove_unused_slots(body)
        assert not any(k in m.name for m in body.data.materials for k in DROPPED_AFTER_BAKE)
        for m in body.data.materials:
            m.name = RENAME.get(m.name, m.name)
        assert {m.name for m in body.data.materials} == {face_name, *RENAME.values()}, \
            f"unexpected materials {[m.name for m in body.data.materials]}"
        retint(body, tops, shoes)
        flatten(body)
        keys = sorted(k.name for k in body.data.shape_keys.key_blocks[1:]) if body.data.shape_keys else []
        assert keys == sorted(EXPRESSIONS), f"{name}: morphs {keys}"
        tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
        out = os.path.join(stage, name + ".glb")
        export(out, arm, body)
        subprocess.run(["node", os.path.join(FORGE, "stamp.mjs"), out, "--blender", bpy.app.version_string.split()[0],
                        "--blend-sha", hashlib.sha256(Path(__file__).read_bytes()).hexdigest()], check=True)
        report["outfits"][name] = {"tris": tris, "bytes": os.path.getsize(out), "face_polys": len(polys),
                                   "open_skin_edges": open_edges, "mouth_seal": mouth, "donor_joint_off_mm": joint_off_mm, "morphs": keys, "scalp_cap": cap,
                                   "materials": sorted(m.name for m in body.data.materials)}
    for fname, arr in shared.items():
        save_png(arr, os.path.join(stage, fname))
    slots = merge_slots(os.path.join(cache, SLOTS), {f"outfit:{n}": outfit_slot(n, RIGHTS) for n in built})
    slots_path = os.path.join(stage, SLOTS)
    Path(slots_path).write_text(json.dumps(slots, indent=2))
    self_check(stage, cache, slots_path, built)
    for f in os.listdir(stage):
        os.replace(os.path.join(stage, f), os.path.join(cache, f))
    os.rmdir(stage)
    report["sheet"] = render_sheet(args.sheet, cache, import_glb, reset, pixels, save_png, np, built)
    Path(cache, "whole_body_pilot_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


def render_sheet(sheet, cache, import_glb, reset, pixels, save_png, np, outfits=OUTFITS, neck=False):
    """4 views (front, 3/4, side, back) + face and crown close-ups per row (+ front, back and side neck close-ups with
    `neck`): each outfit bare (capped scalp), then with the long-wave wig."""
    import bpy
    rows = []
    for name in outfits:
        for hair in (None, HAIRS[0]):
            reset()
            sc = bpy.context.scene
            arm, _ = import_glb(os.path.join(cache, name + ".glb"))
            if hair:
                import_glb(os.path.join(cache, hair))
            engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
            sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
            sc.view_settings.view_transform = "Standard"
            sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
            sun.data.energy, sun.rotation_euler = 2.5, (math.radians(50), 0, math.radians(-30))
            sc.collection.objects.link(sun)
            sc.world = bpy.data.worlds.new("w")
            sc.world.color = (0.75, 0.75, 0.75)
            sc.render.resolution_x, sc.render.resolution_y = 384, 640
            cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
            sc.collection.objects.link(cam)
            sc.camera = cam
            cam.data.type, cam.data.ortho_scale = "ORTHO", 1.5
            tiles = []
            head = arm.matrix_world @ arm.data.bones["Head"].head_local
            nz = (arm.matrix_world @ arm.data.bones["neck"].head_local).z - 0.01
            for deg, z, scale in [(d, 0.70, 1.5) for d in (0, 35, 90, 180)] + [(0, head.z + 0.06, 0.30),
                                                                            (145, head.z + 0.08, 0.30)] + (
                    [(0, nz, 0.15), (180, nz, 0.15), (90, nz, 0.15)] if neck else []):
                a = math.radians(deg)
                cam.data.ortho_scale = scale
                cam.location = (3 * math.sin(a), -3 * math.cos(a), z)
                cam.rotation_euler = (math.pi / 2, 0, a)
                sc.render.filepath = sheet + ".tile.png"
                bpy.ops.render.render(write_still=True)
                im = bpy.data.images.load(sc.render.filepath)
                tiles.append(pixels(im))
                os.remove(sc.render.filepath)
            rows.append(np.concatenate(tiles, axis=1))
    os.makedirs(os.path.dirname(sheet), exist_ok=True)
    save_png(np.concatenate(rows[::-1], axis=0), sheet)  # Blender rows are bottom-up: first outfit on top
    return {"path": sheet, "rows": [f"{n} {'+ ' + HAIRS[0] if h else 'bare scalp'}" for n in outfits
                                    for h in (None, HAIRS[0])], "cols": ["front", "3/4", "side", "back", "face close-up", "crown 3/4-back close-up"]
            + (["front neck close-up", "back neck close-up", "side neck close-up"] if neck else [])}


def self_check(stage, cache, slots_path, outfits):
    """Every built outfit must pass the wholeBodyOutfit validator and every slot entry checkSlotMeta, or the run
    fails."""
    base, hairs = os.path.join(cache, BASE), ",".join(os.path.join(cache, h) for h in HAIRS)
    for name in outfits:
        r = subprocess.run(["node", os.path.join(FORGE, "validate.mjs"), os.path.join(stage, name + ".glb"),
                            "--kind", "wholeBodyOutfit", "--base-glb", base, "--hair-glb", hairs],
                           capture_output=True, text=True, check=False)
        print(r.stdout, end="")
        if r.returncode != 0:
            raise RuntimeError(f"{name}: validate.mjs failed (exit {r.returncode})")
    js = ("import {checkSlotMeta} from './intake.mjs'; import {readFileSync} from 'node:fs';"
          f"const s=JSON.parse(readFileSync({json.dumps(slots_path)},'utf8'));"
          "const bad=Object.entries(s).flatMap(([k,{scene,kind,...m}])=>checkSlotMeta(kind,m).map(f=>k+': '+f));"
          "if(bad.length){console.error(bad.join('\\n'));process.exit(1)}")
    r = subprocess.run(["node", "--input-type=module", "-e", js], cwd=FORGE, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"slot sidecar failed checkSlotMeta: {r.stderr}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        blender_main(argv)
    except LicenseError as err:
        print(f"LICENSE_REFUSED {err}", file=sys.stderr)
        sys.exit(2)
    except Exception:  # noqa: BLE001 -- blender -b --python exits 0 on an uncaught exception; a failed check must fail the run
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
