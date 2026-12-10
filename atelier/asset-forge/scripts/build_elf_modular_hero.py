"""F-386 hero female elf modular builder: $0 VRoid CC0 donors -> modular GLBs on the meshy-humanoid master rig.

Supersedes the procedural F-379 pilot geometry (build_elf_modular_pilot.py keeps the shared clip table and export).
  char_elf_f_base.glb      HairSample_Female.vrm face + body: pointed elf ears, 5 eye morphs, 5 Body*Mesh regions,
                           24 master joints + handslots, A-pose rest, 5 clips
  hair_elf_long_wave.glb   Sendagaya_Shino.vrm long hair, silver-lavender retint, native donor bangs kept
                           by a protected decimation, 2.2x cupped temple blossom + ribbon ornament (F-390),
                           Head + 4 sec_hair chains x 3
  outfit_elf_hearthbloom_scout.glb     --outfit-scout-glb: conformed private Linde Folk Glaze-Singer robe (F-390 slot id
                                       kept); hides torso + feet only, bare thighs and forearms show the base
  outfit_elf_silvercrest_vanguard.glb  --outfit-vanguard-glb: conformed private I23D outfit, rigid pauldrons/knees
  acc_elf_silvercrest_capelet.glb      procedural draped half-capelet, Spine + 2 sec_cape chains x 3
  elf_f_pilot.slots.json   slot sidecar for ModularAvatarAssembler / intake.mjs checkSlotMeta

Every donor passes a license firewall first (VRM 0.x, licenseName CC0, commercialUssageName Allow); anything else
exits 2 before Blender touches it. Outfit GLBs are private owner inputs: outputs go only to the gitignored cache.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_elf_modular_hero.py -- \
      --out-dir game-client/studio-cache [--outfit-scout-glb G --outfit-vanguard-glb G] [--preview-dir DIR]
      [--sync-release-cache]
  python3 atelier/asset-forge/scripts/build_elf_modular_hero.py --check-license <vrm>   # no Blender needed
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts", "lib"))
from scale_anchor import get_race_height_m  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FORGE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(FORGE))
DONORS = os.path.expanduser("~/asset-studio-private/atlas-3d-plan/vroid_bases")
BASE_DONOR, HAIR_DONOR = "HairSample_Female.vrm", "Sendagaya_Shino.vrm"
HAIR_ALLOWANCE_M = 0.03
BODY_TOP_M = get_race_height_m("lunar") - HAIR_ALLOWANCE_M  # head top without hair
ARM_DOWN_DEG = 40.0  # A-pose rest, same arm angle as the F-379 pilot clip table
BUDGET = {"char_elf_f_base": (5500, 1_100_000), "hair_elf_long_wave": (3500, 600_000),
          "outfit_elf_hearthbloom_scout": (6000, 2_900_000), "outfit_elf_silvercrest_vanguard": (6000, 2_900_000),
          "acc_elf_silvercrest_capelet": (1000, 600_000)}
LEGACY_ALIAS = {"outfit_elf_cala_knight": "outfit_elf_silvercrest_vanguard"}  # Wave 3B ModularOutfitVerify path
FACE_TRIS, BODY_TRIS = 2200, 2450  # F-393: base total <= 4,700 (body is a hidden fallback under Formula B outfits)
NECK_RIM_BELOW_M, NECK_COLUMN_M = 0.02, 0.13  # FaceMesh neck: skin above this plane within the column (no arm)
NECK_TAPER_ABOVE_M = 0.01  # the neck column radius is taken here (above the donor trapezius flare)
MAX_TEX = 1024
EXPRESSIONS = {"eye_blink": ("Blink", 12), "eye_happy": ("Joy", 2), "eye_angry": ("Angry", 0),
               "eye_surprised": ("Surprised", 4), "eye_sorrow": ("Sorrow", 3)}
REGIONS = {"BodyTorsoMesh": ("Hips", "Spine02", "Spine01", "Spine", "LeftShoulder", "RightShoulder"),
           "BodyArmsMesh": ("LeftArm", "LeftForeArm", "RightArm", "RightForeArm"),
           "BodyHandsMesh": ("LeftHand", "RightHand"),
           "BodyLegsMesh": ("LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg"),
           "BodyFeetMesh": ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")}
HEAD_BONES = ("Head", "neck")
BONE_REGION = {b: r for r, bones in REGIONS.items() for b in bones}
CLOTH_REGION = {"Tops": "BodyTorsoMesh", "Shoes": "BodyFeetMesh"}
VRM_TO_CANONICAL = {
    "J_Bip_C_Hips": "Hips", "J_Bip_C_Spine": "Spine02", "J_Bip_C_Chest": "Spine01", "J_Bip_C_UpperChest": "Spine",
    "J_Bip_C_Neck": "neck", "J_Bip_C_Head": "Head",
    **{f"J_Bip_{s}_{v}": f"{side}{c}" for s, side in (("L", "Left"), ("R", "Right")) for v, c in (
        ("Shoulder", "Shoulder"), ("UpperArm", "Arm"), ("LowerArm", "ForeArm"), ("Hand", "Hand"),
        ("UpperLeg", "UpLeg"), ("LowerLeg", "Leg"), ("Foot", "Foot"), ("ToeBase", "ToeBase"))},
}
RIGHTS = "CC0 (VRoid Studio sample models {donors}); F-386 build_elf_modular_hero.py"
OUTFIT_RIGHTS = ("owner-generated Meshy AI Round-1 outfit (private input, never committed); "
                 "conformed by F-389 build_elf_modular_hero.py")
CAPELET_RIGHTS = "atlas-original (procedural Blender, F-389 build_elf_modular_hero.py)"
OUTFITS = {"outfit_elf_hearthbloom_scout": ("torso", "feet"),
           "outfit_elf_silvercrest_vanguard": ("torso", "arms", "legs", "feet")}
RELIEF_MAX_M = 0.04  # pose-aware relief above this is a visible bulge, not clearance
BLOSSOM_SCALE = 2.2  # the temple blossom reads at full-body sheet scale (F-390 #5)
# cool-slate mannequin crust RGB~(153,157,173): cool, mid-grey, low chroma; never the warm ivory or the navy cloth
SLATE = {"cool": 6 / 255, "lum": (0.45, 0.72), "chroma": 40 / 255, "reach_m": 0.045}
# F-390 spatial trims of the A-posed I23D mannequin, as fractions of its height H: collar plane (z), cuff plane (u along
# the shoulder->fingertip axis), bare thigh band (z, boot cuff to shorts hem); vanguard sleeves run wrist_overlap metres
# past the base wrist. Measured on the Meshy Round-1 inputs (Linde Folk Glaze-Singer, Azure Vanguard).
TRIMS = {"outfit_elf_hearthbloom_scout": {"collar": 0.868, "cuff": 0.165, "thigh": (0.24, 0.50)},
         "outfit_elf_silvercrest_vanguard": {"collar": 0.878, "wrist_overlap": 0.022}}


def leg_core_centres(slices, seed, r_core, iters=3):
    """Leg centre (x, y) per z slice, bottom-up: each slice keeps only points within r_core of the running centre,
    so flared coat tails beside or behind the leg never drag the UpLeg/Leg axis outward (F-390 #L141 H3b)."""
    out, c = [], seed
    for pts in slices:
        for _ in range(iters):
            near = [p for p in pts if math.hypot(p[0] - c[0], p[1] - c[1]) < r_core]
            if not near:
                break
            c = (sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near))
        out.append(c)
    return out


def is_slate(rgb):
    """The A-posed mannequin's cool-slate skin, by texel colour (applied only beside shown skin, see SLATE)."""
    r, g, b = rgb
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return b - r > SLATE["cool"] and SLATE["lum"][0] < lum < SLATE["lum"][1] and max(rgb) - min(rgb) < SLATE["chroma"]


def region_of(material, bone):
    """Body region of a base face: a garment by its material (M1 collar, M2 shoe cuff), skin by its dominant joint."""
    for key, region in CLOTH_REGION.items():
        if key in material:
            return region
    if bone not in BONE_REGION:
        raise ValueError(f"{material} face dominated by {bone} has no body region (only SKIN joins FaceMesh)")
    return BONE_REGION[bone]


def is_head_skin(material, bone):
    """FaceMesh (never hidden) takes only Head/neck skin; a cloth collar stays hideable (falsifier M1)."""
    return bone in HEAD_BONES and "SKIN" in material


class LicenseError(Exception):
    pass


def vrm_json(path):
    with open(path, "rb") as fh:
        head = fh.read(20)
        if len(head) < 20 or head[:4] != b"glTF" or head[16:20] != b"JSON":
            raise LicenseError(f"{os.path.basename(path)}: not a binary glTF/VRM")
        return json.loads(fh.read(struct.unpack("<I", head[12:16])[0]))


def check_license(path):
    """Fail closed unless the donor is a VRM 0.x model declaring CC0 with commercial use allowed."""
    doc = vrm_json(path)
    ext = doc.get("extensions", {})
    name = os.path.basename(path)
    if "VRMC_vrm" in ext:
        raise LicenseError(f"{name}: VRM 1.0 donors are not accepted (license fields differ)")
    meta = ext.get("VRM", {}).get("meta")
    if not isinstance(meta, dict):
        raise LicenseError(f"{name}: no VRM extension meta, license unknown")
    lic, com = meta.get("licenseName"), meta.get("commercialUssageName")
    if lic != "CC0" or com != "Allow":
        raise LicenseError(f"{name}: licenseName={lic!r} commercialUssageName={com!r}, need CC0/Allow")
    return doc


def expression_binds(doc):
    """VRM blendShapeMaster group -> Face morph index, asserted against the Rev 3 contract."""
    groups = {g["name"]: g for g in doc["extensions"]["VRM"]["blendShapeMaster"]["blendShapeGroups"]}
    face_mesh = next(i for i, m in enumerate(doc["meshes"]) if m["name"].startswith("Face"))
    out = {}
    for key, (group, expected) in EXPRESSIONS.items():
        binds = [b for b in groups[group]["binds"] if b["mesh"] == face_mesh]
        if [b["index"] for b in binds] != [expected]:
            raise ValueError(f"{group} binds {binds} != Face morph {expected} (Rev 3 expression contract)")
        out[key] = expected
    return out


def _mat(node):
    """Column-major glTF node matrix as row lists (TRS or matrix)."""
    if "matrix" in node:
        m = node["matrix"]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    sx, sy, sz = node.get("scale", [1, 1, 1])
    tx, ty, tz = node.get("translation", [0, 0, 0])
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[r[i][0] * sx, r[i][1] * sy, r[i][2] * sz, (tx, ty, tz)[i]] for i in range(3)] + [[0, 0, 0, 1]]


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def rest_pose(path):
    """World 4x4 rest matrix of every skin joint of a GLB, by name (pure Python, no Blender)."""
    doc = vrm_json(path)
    nodes = doc["nodes"]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    world = {}

    def w(i):
        if i not in world:
            world[i] = _mat(nodes[i]) if i not in parent else _mul(w(parent[i]), _mat(nodes[i]))
        return world[i]

    return {nodes[j]["name"]: w(j) for skin in doc.get("skins", []) for j in skin["joints"]}


def rest_parity(part, base):
    """(max position delta mm, max rotation delta deg) over joints shared by two rest poses."""
    pos_mm = rot_deg = 0.0
    shared = sorted(set(part) & set(base))
    assert shared, "no shared joints"
    for n in shared:
        a, b = part[n], base[n]
        pos_mm = max(pos_mm, 1000 * math.dist([a[i][3] for i in range(3)], [b[i][3] for i in range(3)]))
        cols = []
        for m in (a, b):
            cols.append([[m[r][c] / math.hypot(m[0][c], m[1][c], m[2][c]) for r in range(3)] for c in range(3)])
        tr = sum(cols[0][c][r] * cols[1][c][r] for c in range(3) for r in range(3))
        rot_deg = max(rot_deg, math.degrees(math.acos(max(-1.0, min(1.0, (tr - 1) / 2)))))
    return pos_mm, rot_deg, shared


def slots_doc(donors, outfits=False):
    rights = RIGHTS.format(donors=", ".join(donors))
    scene = "res://studio-cache/{}.glb".format
    slots = {"hair_elf_long_wave": {"kind": "hairPart", "scene": scene("hair_elf_long_wave"),
                                    "slot": {"slot": "hair", "attachBone": "Head", "rights": rights}}}
    doc = {"base": scene("char_elf_f_base"), "slots": slots}
    if outfits:
        for name, hide in OUTFITS.items():
            slots[name] = {"kind": "outfitPart", "scene": scene(name),
                           "slot": {"slot": "armor", "hideBodyRegions": list(hide),
                                    "baseSkeleton": "char_elf_f_base.glb", "rights": OUTFIT_RIGHTS}}
        slots["acc_elf_silvercrest_capelet"] = {"kind": "hairPart", "scene": scene("acc_elf_silvercrest_capelet"),
                                                "slot": {"slot": "cape", "attachBone": "Spine",
                                                         "rights": CAPELET_RIGHTS}}
        doc["aliases"] = dict(LEGACY_ALIAS)
    return doc


# ---------------------------------------------------------------- Blender

def blender_main(argv):
    import bpy
    import bmesh
    from mathutils import Matrix, Vector

    sys.path.insert(0, HERE)
    import build_elf_modular_pilot as pilot

    def import_donor(path):
        doc = check_license(path)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        arm = next(o for o in new if o.type == "ARMATURE")
        for o in new:
            if o.type not in ("ARMATURE", "MESH") or (o.type == "MESH" and not o.vertex_groups):
                bpy.data.objects.remove(o, do_unlink=True)
        meshes = {o.name.split(".")[0]: o for o in bpy.data.objects if o.type == "MESH" and o.parent == arm}
        return doc, arm, meshes

    def world_head(arm, name):
        return arm.matrix_world @ arm.data.bones[name].head_local

    def apply_transforms(arm, meshes, mat):
        arm.matrix_world = mat @ arm.matrix_world
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for o in [arm, *meshes]:
            o.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    def normalize(arm, meshes, scale=None, head_to=None):
        """Face -Y, scale to BODY_TOP_M (or a given scale), ground at z=0; or pin the Head joint to head_to."""
        turn = Matrix.Identity(4)
        if world_head(arm, "J_Bip_L_ToeBase").y > world_head(arm, "J_Bip_L_Foot").y:
            turn = Matrix.Rotation(math.pi, 4, "Z")
        apply_transforms(arm, meshes, turn)
        if scale is None:
            top = max((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
            scale = BODY_TOP_M / top
        apply_transforms(arm, meshes, Matrix.Scale(scale, 4))
        if head_to is None:
            zmin = min((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
            hips = world_head(arm, "J_Bip_C_Hips")
            shift = Vector((-hips.x, -hips.y, -zmin))
        else:
            shift = head_to - world_head(arm, "J_Bip_C_Head")
        apply_transforms(arm, meshes, Matrix.Translation(shift))
        return scale

    def canonical_of(arm, group):
        """Nearest canonical ancestor of a donor bone (helpers, fingers, J_Adj/J_Sec fold into it)."""
        b = arm.data.bones.get(group)
        while b is not None and b.name not in VRM_TO_CANONICAL:
            b = b.parent
        return VRM_TO_CANONICAL[b.name] if b is not None else None

    def fold_weights(obj, arm):
        """Rename donor groups to canonical joints, summing helpers into their ancestor; <= 4 influences."""
        names = {vg.index: vg.name for vg in obj.vertex_groups}
        rows = []
        for v in obj.data.vertices:
            w = {}
            for g in v.groups:
                tgt = canonical_of(arm, names[g.group])
                if tgt and g.weight > 1e-5:
                    w[tgt] = w.get(tgt, 0.0) + g.weight
            top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
            tot = sum(x for _, x in top)
            rows.append([(b, x / tot) for b, x in top if x / tot >= 0.01] if tot > 0 else [])
        obj.vertex_groups.clear()
        for i, row in enumerate(rows):
            assert row, f"{obj.name} vertex {i} lost every weight"
            tot = sum(x for _, x in row)
            for b, x in row:
                (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add([i], x / tot, "REPLACE")

    def a_pose(arm, meshes):
        """Lower both upper arms to ARM_DOWN_DEG, bake into the meshes, make it the rest pose."""
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="POSE")
        for side, s in (("L", 1), ("R", -1)):
            pb = arm.pose.bones[f"J_Bip_{side}_UpperArm"]
            d = (world_head(arm, f"J_Bip_{side}_LowerArm") - world_head(arm, f"J_Bip_{side}_UpperArm")).normalized()
            a = math.radians(ARM_DOWN_DEG)
            target = Vector((s * math.cos(a), d.y, -math.sin(a))).normalized()
            rot = d.rotation_difference(target).to_matrix()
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
            o.modifiers.new("Armature", "ARMATURE").object = arm
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="POSE")
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.mode_set(mode="OBJECT")

    def joint_positions(arm, head_mesh):
        pos = {c: world_head(arm, j).copy() for j, c in VRM_TO_CANONICAL.items()}
        vs = [head_mesh.matrix_world @ v.co for v in head_mesh.data.vertices]
        top = max(v.z for v in vs)
        front = min(v.y for v in vs)
        pos["head_end"] = Vector((0, pos["Head"].y, top))
        pos["headfront"] = Vector((0, front, pos["Head"].z + 0.55 * (top - pos["Head"].z)))
        return pos

    def joint_table(pos):
        """(head, tail) per master joint + base extras, derived from donor joint positions."""
        tail_of = {"Hips": "Spine02", "Spine02": "Spine01", "Spine01": "Spine", "Spine": "neck", "neck": "Head",
                   "Head": "head_end"}
        t = {n: (pos[n], pos[tail_of[n]]) for n in tail_of}
        t["head_end"] = (pos["head_end"], pos["head_end"] + Vector((0, 0, 0.03)))
        t["headfront"] = (pos["headfront"], pos["headfront"] + Vector((0, -0.03, 0)))
        for side in ("Left", "Right"):
            chain = [f"{side}Shoulder", f"{side}Arm", f"{side}ForeArm", f"{side}Hand"]
            for a, b in zip(chain, chain[1:]):
                t[a] = (pos[a], pos[b])
            d = (pos[f"{side}Hand"] - pos[f"{side}ForeArm"]).normalized()
            t[f"{side}Hand"] = (pos[f"{side}Hand"], pos[f"{side}Hand"] + d * 0.06)
            t[f"{side}UpLeg"] = (pos[f"{side}UpLeg"], pos[f"{side}Leg"])
            t[f"{side}Leg"] = (pos[f"{side}Leg"], pos[f"{side}Foot"])
            t[f"{side}Foot"] = (pos[f"{side}Foot"], pos[f"{side}ToeBase"])
            t[f"{side}ToeBase"] = (pos[f"{side}ToeBase"], pos[f"{side}ToeBase"] + Vector((0, -0.04, 0)))
        return t

    def base_extras(table):
        out = {}
        for side, prop, slot in (("Right", "prop_weapon_r", "handslot.r"), ("Left", "prop_shield_l", "handslot.l")):
            tip = table[f"{side}Hand"][1]
            out[prop] = (f"{side}Hand", tip, tip + Vector((0, -0.04, 0)))
            out[slot] = (prop, tip, tip + Vector((0, -0.03, 0)))
        return out

    def build_armature(master, table, joints, extras):
        arm = bpy.data.armatures.new("Armature")
        obj = bpy.data.objects.new("Armature", arm)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="EDIT")
        for name in joints:
            b = arm.edit_bones.new(name)
            b.head, b.tail, b.roll = table[name][0], table[name][1], 0.0
        for name, (_, h, t) in extras.items():
            b = arm.edit_bones.new(name)
            b.head, b.tail, b.roll = h, t, 0.0
        for name in joints:
            parent = master["parents"].get(name)
            if parent and parent in arm.edit_bones:
                arm.edit_bones[name].parent = arm.edit_bones[parent]
        for name, (parent, _, _) in extras.items():
            arm.edit_bones[name].parent = arm.edit_bones[parent]
        bpy.ops.object.mode_set(mode="OBJECT")
        return obj

    def rebind(objs, arm):
        for o in objs:
            mw = o.matrix_world.copy()
            o.parent = arm
            o.matrix_world = mw
            for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
                o.modifiers.remove(m)
            o.modifiers.new("Armature", "ARMATURE").object = arm

    def faces_by_material(obj, pred):
        return [p.index for p in obj.data.polygons if pred(obj.data.materials[p.material_index].name)]

    def delete_faces(obj, idx):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        idx = set(idx)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index in idx], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

    def split_faces(obj, idx, name):
        """Move faces idx of obj into a new object (same modifiers / groups); returns it."""
        dup = obj.copy()
        dup.data = obj.data.copy()
        dup.name = dup.data.name = name
        bpy.context.scene.collection.objects.link(dup)
        keep = set(idx)
        delete_faces(dup, [p.index for p in dup.data.polygons if p.index not in keep])
        delete_faces(obj, keep)
        return dup

    def dominant_bone(obj, poly):
        names = {vg.index: vg.name for vg in obj.vertex_groups}
        acc = {}
        for vi in poly.vertices:
            for g in obj.data.vertices[vi].groups:
                acc[names[g.group]] = acc.get(names[g.group], 0.0) + g.weight
        return max(acc, key=acc.get)

    def limit4(objs):
        """Collapse decimation averages weights; re-cap at 4 influences and renormalise."""
        for o in objs:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.vertex_group_clean(group_select_mode="ALL", limit=0.01)
            bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
            bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)

    def tris(objs):
        return sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)

    def decimate(obj, target, protect_vg=None):
        have = tris([obj])
        if have <= target:
            return
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type, mod.use_collapse_triangulate, mod.use_symmetry = "COLLAPSE", True, True
        if protect_vg:  # inverted group: its edges carry the collapse cost, the rest decimates first
            mod.vertex_group, mod.invert_vertex_group, mod.vertex_group_factor = protect_vg, True, 1000.0
        bpy.context.view_layer.objects.active = obj
        for _ in range(10):  # a protected floor makes the ratio converge slowly (Audy L2)
            mod.ratio = min(1.0, mod.ratio * target / max(1, tris_eval(obj)))
            if tris_eval(obj) <= target:
                break
        bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        assert tris([obj]) <= target, f"{obj.name}: {tris([obj])} > {target} after decimation"

    def tris_eval(obj):
        dg = bpy.context.evaluated_depsgraph_get()
        me = obj.evaluated_get(dg).to_mesh()
        n = sum(len(p.vertices) - 2 for p in me.polygons)
        obj.evaluated_get(dg).to_mesh_clear()
        return n

    def torso_below_rim(bone):
        return "Spine" if bone in HEAD_BONES else bone  # neck skin under the rim plane stays with the torso

    def neck_cloth_to_skin(body, polys):
        """The donor top's neck straps have no skin under them: above the rim they become skin (nearest skin UV) and
        join the FaceMesh, where taper_neck draws them onto the neck column, so the neck is a closed tube when
        Formula B outfits hide the torso."""
        from mathutils.kdtree import KDTree
        me = body.data
        skin = next(i for i, m in enumerate(me.materials) if "Body_00" in m.name and "SKIN" in m.name)
        uv = me.uv_layers.active.data
        loops = [li for p in me.polygons if p.material_index == skin for li in p.loop_indices]
        kd = KDTree(len(loops))
        for i, li in enumerate(loops):
            kd.insert(me.vertices[me.loops[li].vertex_index].co, i)
        kd.balance()
        for p in polys:
            p.material_index = skin
            for li in p.loop_indices:
                uv[li].uv = uv[loops[kd.find(me.vertices[me.loops[li].vertex_index].co)[1]]].uv
        me.update()
        return len(polys)

    def taper_neck(body, rim_z, neck, vids, flare=0.002):
        """The donor trapezius flares the neck below the neck joint to ~9 cm at the sides; a FaceMesh seated on a
        foreign body must be a neck column, so from the rim up to NECK_TAPER_ABOVE_M over the neck joint every
        head-skin vertex (vids) keeps at most the column radius at that top (per direction) plus `flare`. The torso's top edge shares
        the rim vertices, so the fallback body stays sealed."""
        from mathutils.bvhtree import BVHTree
        me = body.data
        tree = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [p.vertices[:] for p in me.polygons])
        z_top = neck.z + NECK_TAPER_ABOVE_M
        keys = me.shape_keys.key_blocks if me.shape_keys else []
        moved = 0
        for v in (me.vertices[i] for i in vids):
            dx, dy = v.co.x - neck.x, v.co.y - neck.y
            r = math.hypot(dx, dy)
            if r < 1e-6 or not rim_z - 1e-4 <= v.co.z < z_top:
                continue
            o = Vector((neck.x, neck.y, z_top))
            hit = tree.ray_cast(o, Vector((dx / r, dy / r, 0)), 0.08)[0]
            cap = (hit - o).length + flare if hit is not None else r
            if r <= cap:
                continue
            d = Vector((dx, dy, 0)) * (cap / r - 1)
            v.co += d
            for k in keys:
                k.data[v.index].co += d
            moved += 1
        me.update()
        print(f"NECK_TAPER moved {moved} verts, rim z {rim_z:.4f}, top z {z_top:.4f}")
        return moved

    def snap_rim(obj, rim_z, neck, reach=0.004):
        """Collapse can lift a few open-rim vertices a few mm off the rim plane (a notch); put them back on it."""
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        ids = [v.index for v in bm.verts if v.is_boundary and rim_z < v.co.z < rim_z + reach
               and math.hypot(v.co.x - neck.x, v.co.y - neck.y) < NECK_COLUMN_M]
        bm.free()
        keys = obj.data.shape_keys.key_blocks if obj.data.shape_keys else []
        for i in ids:
            dz = rim_z - obj.data.vertices[i].co.z
            obj.data.vertices[i].co.z += dz
            for k in keys:
                k.data[i].co.z += dz
        obj.data.update()
        print(f"NECK_RIM snapped {len(ids)} verts")

    def cut_neck_rim(body, neck):
        """Insert a horizontal loop through the neck column: FaceMesh ends on it, a round planar rim instead of the
        jagged dominant-joint staircase. Returns (rim_z, neck centre xy)."""
        rim_z = neck.z - NECK_RIM_BELOW_M
        bm = bmesh.new()
        bm.from_mesh(body.data)
        col = [f for f in bm.faces if math.hypot(f.calc_center_median().x - neck.x,
                                                 f.calc_center_median().y - neck.y) < NECK_COLUMN_M + 0.02]
        geom = list({e for f in col for e in f.edges}) + list({v for f in col for v in f.verts}) + col
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, rim_z), plane_no=(0, 0, 1))
        bm.to_mesh(body.data)
        bm.free()
        body.data.update()
        return rim_z, (neck.x, neck.y)

    def decimate_with_keys(obj, target, keep_pred, keep_poly=None):
        """Edit-mode collapse on the faces keep_pred rejects and keep_poly does not pin (shape keys survive
        edit-mode decimation)."""
        have = tris([obj])
        if have <= target:
            return
        pinned = lambda: set(faces_by_material(obj, keep_pred)) | (
            {p.index for p in obj.data.polygons if keep_poly(p)} if keep_poly else set())
        fixed = pinned()
        free = sum(len(p.vertices) - 2 for p in obj.data.polygons if p.index not in fixed)
        ratio = max(0.05, 1 - (have - target) / max(1, free))
        bpy.context.view_layer.objects.active = obj
        for _ in range(4):
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="DESELECT")
            bpy.ops.object.mode_set(mode="OBJECT")
            fixed = pinned()
            for p in obj.data.polygons:
                p.select = p.index not in fixed
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.decimate(ratio=ratio, use_symmetry=True, symmetry_axis="X")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.mesh.quads_convert_to_tris()
            bpy.ops.object.mode_set(mode="OBJECT")
            if tris([obj]) <= target:
                return
            ratio = 0.9
        raise AssertionError(f"{obj.name}: {tris([obj])} > {target} after keyed decimation")

    # ---- materials and textures

    def flat_material(mat, blend):
        """Base-colour-only Principled material (toon shading happens in Godot); <= MAX_TEX images."""
        nt = mat.node_tree
        img = None
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image and any(l.to_socket.name == "Base Color" for l in n.outputs[0].links):
                img = n.image
        if img is None:
            img = next((n.image for n in nt.nodes if n.type == "TEX_IMAGE" and n.image
                        and not n.image.name.endswith(("_nml", "_out", "_spe")) and "Matcap" not in n.image.name
                        and "Shader_None" not in n.image.name), None)
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = 0.9, 0.0
        nt.links.new(bsdf.outputs[0], out.inputs[0])
        if img is not None:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            if blend == "BLEND":
                nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
            elif blend == "MASK":  # the glTF importer's cutoff graph, 1 - (alpha < 0.5): exports as alphaMode MASK
                lt, inv = nt.nodes.new("ShaderNodeMath"), nt.nodes.new("ShaderNodeMath")
                lt.operation, lt.inputs[1].default_value = "LESS_THAN", 0.5
                inv.operation, inv.inputs[0].default_value = "SUBTRACT", 1.0
                nt.links.new(tex.outputs["Alpha"], lt.inputs[0])
                nt.links.new(lt.outputs[0], inv.inputs[1])
                nt.links.new(inv.outputs[0], bsdf.inputs["Alpha"])
        mat.blend_method = {"BLEND": "BLEND", "MASK": "CLIP"}.get(blend, "OPAQUE")
        mat.use_backface_culling = True
        return img

    def alpha_modes(doc):
        """Donor glTF alphaMode per material; skin and cloth go opaque (no cutouts needed, cheaper in Godot)."""
        return {m["name"]: "OPAQUE" if m["name"].endswith(("_SKIN", "_CLOTH")) else m.get("alphaMode", "OPAQUE")
                for m in doc["materials"]}

    def prepare_images(objs, modes, max_px=MAX_TEX, opaque_px=None):
        alpha = {}
        for o in objs:
            for mat in o.data.materials:
                blend = modes[mat.name.split(".")[0]]
                img = flat_material(mat, blend)
                if img is not None:
                    alpha[img.name] = alpha.get(img.name, False) or blend != "OPAQUE"
        for name, has_alpha in alpha.items():
            img = bpy.data.images[name]
            cap = max_px if has_alpha or opaque_px is None else opaque_px
            w, h = img.size
            if max(w, h) > cap:
                img.scale(int(w * cap / max(w, h)), int(h * cap / max(w, h)))
            if not has_alpha:  # the exporter keeps a packed PNG as PNG; a JPEG-backed image exports as JPEG
                jpg = os.path.join(bpy.app.tempdir, bpy.path.clean_name(name) + ".jpg")
                img.file_format = "JPEG"
                bpy.context.scene.render.image_settings.quality = 85
                img.save(filepath=jpg, quality=85)
                img.user_remap(bpy.data.images.load(jpg))
        return alpha

    # ---- builds

    def build_base(master, out_dir):
        pilot.reset_scene()
        doc, arm, meshes = import_donor(os.path.join(args.donors, BASE_DONOR))
        binds = expression_binds(doc)
        face, body = meshes["Face"], meshes["Body"]
        bpy.data.objects.remove(meshes["Hair001"], do_unlink=True)
        scale = normalize(arm, [face, body])
        a_pose(arm, [face, body])

        # face: keep the 5 contract morphs (eyes/brows only), drop mouth cavity + extras
        kb = face.data.shape_keys.key_blocks
        keep = {f"target_{i}": k for k, i in binds.items()}
        fm = next(m for m in doc["meshes"] if m["name"].startswith("Face"))
        names = (fm.get("extras") or fm["primitives"][0]["extras"])["targetNames"]
        close = kb[f"target_{next(i for i, n in enumerate(names) if n.endswith('Fcl_MTH_Neutral'))}"]
        shut = [c.co - b.co for c, b in zip(close.data, kb[0].data)]  # bake the closed neutral mouth into every key
        for k in kb:
            if k is not close:
                for d, x in zip(shut, k.data):
                    x.co += d
        white = faces_by_material(face, lambda n: "EyeWhite" in n)
        eye_z = min(face.data.vertices[vi].co.z for pi in white for vi in face.data.polygons[pi].vertices)
        cut0, cut1 = eye_z - 0.03 * scale / 0.675, eye_z - 0.012 * scale / 0.675
        basis = [v.co.copy() for v in kb[0].data]
        for kname, new in keep.items():
            k = kb[kname]
            for i, b in enumerate(basis):
                t = smoothstep(cut0, cut1, b.z)
                k.data[i].co = b + (k.data[i].co - b) * t
            k.name = new
        for k in list(kb)[1:]:
            if k.name not in EXPRESSIONS:
                face.shape_key_remove(k)
        delete_faces(face, faces_by_material(face, lambda n: "EyeExtra" in n))
        retint(face, (0.16, 0.10, 0.30), (0.86, 0.76, 0.98), lambda n: "EyeIris" in n)  # Linde Folk violet eyes

        # canonical skeleton from the A-posed donor joints
        pos = joint_positions(arm, face)
        table = joint_table(pos)
        for o in (face, body):
            fold_weights(o, arm)
        elf_ears(face, pos, scale)
        new = build_armature(master, table, master["joints"], base_extras(table))
        rebind([face, body], new)
        bpy.data.objects.remove(arm, do_unlink=True)

        # regions: head/neck skin joins the face (never hidden by outfits), the rest splits by dominant joint
        skin_holes(body, pos)
        hips_z = pos["Hips"].z
        bodice = {"Spine02", "Spine01", "Spine", "neck"}  # shoulder caps were puff-sleeve flaps
        delete_faces(body, [p.index for p in body.data.polygons
                            if "Tops" in body.data.materials[p.material_index].name
                            and not (dominant_bone(body, p) in bodice
                                     or (dominant_bone(body, p) == "Hips" and p.center.z >= hips_z))])
        mat_of = lambda p: body.data.materials[p.material_index].name
        rim_z, (nx, ny) = cut_neck_rim(body, pos["neck"])
        in_neck = lambda p: (p.center.z > rim_z and math.hypot(p.center.x - nx, p.center.y - ny) < NECK_COLUMN_M
                             and BONE_REGION.get(dominant_bone(body, p)) not in ("BodyArmsMesh", "BodyHandsMesh"))
        straps = {p.index for p in body.data.polygons if "Tops" in mat_of(p) and p.center.z > rim_z}
        neck_cloth_to_skin(body, [body.data.polygons[i] for i in straps])
        head_idx = [p.index for p in body.data.polygons if "SKIN" in mat_of(p) and p.center.z > rim_z
                    and (p.index in straps or in_neck(p) or is_head_skin(mat_of(p), dominant_bone(body, p)))]
        taper_neck(body, rim_z, pos["neck"], {v for i in head_idx for v in body.data.polygons[i].vertices})
        head_skin = split_faces(body, head_idx, "HeadSkin")
        snap = normal_snapshot(body)
        decimate(body, BODY_TRIS)
        transfer_normals(body, snap)
        regions = []
        for r in list(REGIONS)[:-1]:
            regions.append(split_faces(body, [p.index for p in body.data.polygons
                                              if region_of(mat_of(p), torso_below_rim(dominant_bone(body, p))) == r], r))
        body.name = body.data.name = list(REGIONS)[-1]
        regions.append(body)
        bpy.ops.object.select_all(action="DESELECT")
        head_skin.select_set(True)
        face.select_set(True)
        bpy.context.view_layer.objects.active = face
        bpy.ops.object.join()
        face.name = face.data.name = "FaceMesh"
        snap = normal_snapshot(face)
        decimate_with_keys(face, FACE_TRIS, lambda n: "SKIN" not in n and "FaceMouth" not in n,
                           keep_poly=lambda p: any(abs(face.data.vertices[v].co.z - rim_z) < 1e-4 for v in p.vertices))
        snap_rim(face, rim_z, pos["neck"])
        transfer_normals(face, {m: v for m, v in snap.items() if "SKIN" in m or "FaceMouth" in m})
        objs = [face, *regions]
        leaks = {(o.name, k): n for o in objs for k, region in CLOTH_REGION.items() if o.name != region
                 for n in [sum(len(p.vertices) - 2 for p in o.data.polygons
                               if k in o.data.materials[p.material_index].name)] if n}
        assert not leaks, f"cloth outside its region (falsifier M1/M2): {leaks}"
        match_tone(face, body_skin="Body_00", face_skin="Face_00")
        prepare_images(objs, alpha_modes(doc), max_px=1024, opaque_px=512)
        limit4(objs)
        pilot.check_influences(objs)
        pilot.build_clips(new)  # F-379 clip table: world-axis keys, A-pose arms
        return finish("char_elf_f_base", new, objs, out_dir, animations=True), table

    def skin_holes(body, pos):
        """Torso skin must be closed under the dress: welded skin may only open at the neck (face seam)."""
        bm = bmesh.new()
        bm.from_mesh(body.data)
        skin = {i for i, m in enumerate(body.data.materials) if "SKIN" in m.name}
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index not in skin], context="FACES")
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        neck_z = pos["neck"].z
        holes = [e for e in bm.edges if e.is_boundary and min(v.co.z for v in e.verts) < neck_z]
        lo = [round(min(v.co.z for v in e.verts), 2) for e in holes]
        bm.free()
        print(f"SKIN_BOUNDARY below neck: {len(holes)} edges z={sorted(set(lo))[:12]}")
        assert not holes, f"torso skin has {len(holes)} open edges below the neck (concealed strip)"

    def elf_ears(face, pos, scale):
        """Pull each native ear (Face mesh, Head+0.02..0.09 donor-m, |x| > skull) up-back-out into one elf point."""
        head = pos["Head"]
        keys = face.data.shape_keys.key_blocks if face.data.shape_keys else []
        moved = 0
        for v in face.data.vertices:
            c = v.co
            ax, zr, yr = abs(c.x) / scale, (c.z - head.z) / scale, (c.y - head.y) / scale
            t = smoothstep(0.088, 0.104, ax) * smoothstep(0.015, 0.085, zr) * smoothstep(-0.01, 0.01, yr)
            if t < 1e-3 or zr > 0.10:
                continue
            s = 1 if c.x > 0 else -1
            d = Vector((s * 0.050 * t, 0.075 * t, 0.042 * t ** 1.4)) * scale  # long, swept back (Linde Folk sheet)
            for k in keys:
                k.data[v.index].co += d
            c += d
            moved += 1
        assert moved > 20, f"elf ear morph found only {moved} ear vertices"
        face.data.update()

    def normal_snapshot(obj):
        """Per-material BVH of obj's corner normals, taken before decimation."""
        from mathutils.bvhtree import BVHTree
        me = obj.data
        me.calc_loop_triangles()
        cn = [Vector(c.vector) for c in me.corner_normals]
        verts = [v.co.copy() for v in me.vertices]
        out = {}
        for t in me.loop_triangles:
            out.setdefault(me.materials[t.material_index].name, []).append((t.vertices[:], t.loops[:]))
        return {m: (BVHTree.FromPolygons(verts, [a for a, _ in ts]), ts, verts, cn) for m, ts in out.items()}

    def transfer_normals(obj, snap):
        """Smooth normals of the pre-decimation surface onto the decimated one (removes collapse creases)."""
        from mathutils.geometry import barycentric_transform
        me = obj.data
        out = [Vector(c.vector) for c in me.corner_normals]
        for poly in me.polygons:
            poly.use_smooth = True
            src = snap.get(me.materials[poly.material_index].name)
            if src is None:
                continue
            tree, ts, verts, cn = src
            for li in poly.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                loc, _, i, _ = tree.find_nearest(co)
                (a, b, c), (la, lb, lc) = ts[i]
                w = barycentric_transform(loc, verts[a], verts[b], verts[c],
                                          Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
                out[li] = (cn[la] * w.x + cn[lb] * w.y + cn[lc] * w.z).normalized()
        me.normals_split_custom_set(out)

    def finish(name, arm, objs, out_dir, animations):
        max_tris, max_bytes = BUDGET[name]
        n = tris(objs)
        assert n <= max_tris, f"{name}: {n} tris > {max_tris}"
        tmp = os.path.join(out_dir, name + ".staged.glb")  # published by blender_main only after every check
        export(tmp, arm, objs, animations)
        size = os.path.getsize(tmp)
        assert size <= max_bytes, f"{name}: {size} B > {max_bytes} (left at {tmp})"
        return {"tris": n, "bytes": size, "bones": len(arm.data.bones),
                "meshes": {o.name: tris([o]) for o in objs}}

    def export(path, arm, objs, animations):
        bpy.ops.object.select_all(action="DESELECT")
        for o in [arm, *objs]:
            o.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
            export_skins=True, export_influence_nb=4, export_all_influences=False, export_def_bones=False,
            export_morph=True, export_morph_normal=False, export_animations=animations,
            export_animation_mode="ACTIONS", export_force_sampling=True, export_extras=False,
            export_image_format="AUTO", export_jpeg_quality=85, export_materials="EXPORT",
        )

    def build_hair(master, table, out_dir):
        pilot.reset_scene()
        donor_path = os.path.join(args.donors, BASE_DONOR)
        _, ref_arm, ref_meshes = import_donor(donor_path)
        scale = normalize(ref_arm, list(ref_meshes.values()))
        for o in [ref_arm, *ref_meshes.values()]:
            bpy.data.objects.remove(o, do_unlink=True)
        hair_doc, arm, meshes = import_donor(os.path.join(args.donors, HAIR_DONOR))
        normalize(arm, list(meshes.values()), scale=scale, head_to=table["Head"][0])
        hair, body = meshes["Hair001"], meshes["Body"]
        cap = split_faces(body, faces_by_material(body, lambda n: "HairBack" in n), "HairCap")
        for o in meshes.values():
            if o is not hair:
                bpy.data.objects.remove(o, do_unlink=True)
        bpy.ops.object.select_all(action="DESELECT")
        cap.select_set(True)
        hair.select_set(True)
        bpy.context.view_layer.objects.active = hair
        bpy.ops.object.join()
        hair.name = hair.data.name = "HairMesh"
        hair.shape_key_clear()
        delete_faces(hair, faces_by_material(hair, lambda n: "HAIR_02" in n))  # Shino's X hairpin
        snap = normal_snapshot(hair)
        head = table["Head"][0]
        bangs = hair.vertex_groups.new(name="VG_PROTECT_BANGS")  # native donor bangs stay crisp; length hair decimates
        bangs.add(list({v for p in hair.data.polygons if p.center.y < head.y - 0.03 and p.center.z > head.z + 0.035
                        for v in p.vertices}), 1.0, "REPLACE")
        ornament = blossom(hair, head, -1.0 if table["LeftArm"][0].x > 0 else 1.0)
        vg = hair.vertex_groups["VG_PROTECT_BANGS"].index
        in_bangs = lambda: {tuple(round(x, 5) for x in v.co) for v in hair.data.vertices
                            if any(g.group == vg and g.weight > 0.5 for g in v.groups)}
        kept = in_bangs()
        decimate(hair, BUDGET["hair_elf_long_wave"][0] - 20 - tris([ornament]), protect_vg=bangs.name)
        assert in_bangs() == kept, f"decimation moved native bangs: {len(kept - in_bangs())} of {len(kept)} verts"
        transfer_normals(hair, snap)
        bpy.ops.object.select_all(action="DESELECT")
        for o in (ornament, hair):
            o.select_set(True)
        bpy.context.view_layer.objects.active = hair
        bpy.ops.object.join()
        chains = hair_chains(hair, table)
        extras = {}
        for chain, pts in chains.items():
            for k in (1, 2, 3):
                extras[f"{chain}_{k}"] = ("Head" if k == 1 else f"{chain}_{k - 1}", pts[k - 1], pts[k])
        new = build_armature(master, table, ["Head"], extras)
        segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in new.data.bones}
        head_z = table["Head"][0].z
        ear_z = head_z + 0.02

        def hair_weights(co):
            if co.z >= ear_z:
                return [("Head", 1.0)]
            side = "l" if co.x >= 0 else "r"
            part = "f" if co.y < table["Head"][0].y - 0.02 else "b"
            bones = [f"sec_hair_{side}{part}0_{k}" for k in (1, 2, 3)]
            raw = {b: 1.0 / (pilot.seg_dist(co, *segs[b]) + 0.01) ** 3 for b in bones}
            tot = sum(raw.values())
            head_w = smoothstep(ear_z - 0.08, ear_z, co.z)
            raw = {b: (1 - head_w) * x / tot for b, x in raw.items()}
            raw["Head"] = head_w
            top = sorted(((b, x) for b, x in raw.items() if x > 0.03), key=lambda kv: -kv[1])[:4]
            t = sum(x for _, x in top)
            return [(b, x / t) for b, x in top]

        hair.vertex_groups.clear()
        for v in hair.data.vertices:
            for b, w in hair_weights(v.co):
                (hair.vertex_groups.get(b) or hair.vertex_groups.new(name=b)).add([v.index], w, "REPLACE")
        rebind([hair], new)
        bpy.data.objects.remove(arm, do_unlink=True)
        retint(hair, (0.56, 0.52, 0.68), (0.90, 0.88, 0.96), lambda n: "Ornament" not in n)  # silver-lavender
        for img in bpy.data.images:
            if "HairBack" in img.name and max(img.size) > 512:  # soft scalp-cap gradient; 512 px keeps the byte cap
                img.scale(512, 512)
        prepare_images([hair], {**alpha_modes(hair_doc), "HairOrnament": "OPAQUE"})
        for m in hair.data.materials:
            if m.name.startswith("HairOrnament"):
                m.use_backface_culling = False  # petals show from both sides
        limit4([hair])
        pilot.check_influences([hair])
        return {**finish("hair_elf_long_wave", new, [hair], out_dir, animations=False), "bang_verts_kept": len(kept)}

    def image_material(name, img):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        mat.node_tree.links.new(tex.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
        return mat

    def blossom(hair, head, side):
        """White five-petal blossom with a royal-blue ribbon bow and two tails on her right temple above the ear (Linde
        Folk sheet), BLOSSOM_SCALE x the F-390 r1 size so it reads in full-body views; flat swatches, 42 tris."""
        import numpy as np
        k = BLOSSOM_SCALE
        H = np.array([tuple(v.co) for v in hair.data.vertices])
        hd = np.array(tuple(head))
        band = H[(np.abs(H[:, 2] - hd[2] - 0.08) < 0.012) & (H[:, 1] - hd[1] > -0.045) & (H[:, 1] - hd[1] < 0.0)
                 & (H[:, 0] * side > 0)]
        assert len(band), "no hair surface at the temple for the blossom"
        c = band[np.argmax(band[:, 0] * side)] + np.array([side * 0.008, -0.004, 0])
        nrm = np.array([side, -0.55, 0.2])
        nrm /= np.linalg.norm(nrm)
        e1 = np.cross(nrm, [0, 0, 1.0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(nrm, e1)
        verts, faces, tex = [], [], []

        def poly(pts, t):
            faces.append(list(range(len(verts), len(verts) + len(pts))))
            verts.extend(pts)
            tex.extend([t] * len(pts))
        L = 0.02 * k
        for i in range(5):
            a = 2 * math.pi * i / 5 + 0.3
            d, q = math.cos(a) * e1 + math.sin(a) * e2, -math.sin(a) * e1 + math.cos(a) * e2
            lift = lambda f: nrm * 0.004 * k * f
            base, tip, rib = c + d * 0.003 * k, c + d * L + lift(1.0), c + d * 0.55 * L + lift(0.3)
            # two panels either side of a low mid-rib with raised edges: a cupped bowl, not a flat card (Audy L1)
            side_l, side_r = c + d * 0.6 * L + q * 0.32 * L + lift(0.8), c + d * 0.6 * L - q * 0.32 * L + lift(0.8)
            for tri in ((base, side_l, rib), (side_l, tip, rib), (base, rib, side_r), (rib, tip, side_r)):
                poly(list(tri), 0)  # explicit triangles: a quad would split base-tip and flatten the cup
        poly([c + nrm * 0.0025 * k + 0.005 * k * (math.cos(a) * e1 + math.sin(a) * e2)
              for a in np.linspace(0, 2 * math.pi, 6, endpoint=False)], 1)
        knot = c - e2 * 0.016 * k - nrm * 0.002 * k
        for s2 in (-1, 1):
            poly([knot, knot + (e1 * s2 * 0.014 + e2 * 0.006) * k, knot + (e1 * s2 * 0.016 - e2 * 0.004) * k], 2)
            top = knot + e1 * s2 * 0.003 * k
            for i in range(4):
                p0 = top + (np.array([0, 0.002 * i, -0.016 * i]) + e1 * s2 * 0.003 * i) * k
                p1 = top + (np.array([0, 0.002 * (i + 1), -0.016 * (i + 1)]) + e1 * s2 * 0.003 * (i + 1)) * k
                w0, w1 = 0.0045 * k * (1 - 0.15 * i), 0.0045 * k * (1 - 0.15 * (i + 1))
                poly([p0 - e1 * w0, p0 + e1 * w0, p1 + e1 * w1, p1 - e1 * w1], 3 if i == 3 else 2)
        me = bpy.data.meshes.new("HairOrnament")
        me.from_pydata([tuple(v) for v in verts], [], faces)
        uv = me.uv_layers.new(name="UVMap")
        for loop in me.loops:
            uv.data[loop.index].uv = ((tex[loop.vertex_index] + 0.5) / 4, 0.5)
        me.update()
        obj = bpy.data.objects.new("HairOrnament", me)
        bpy.context.scene.collection.objects.link(obj)
        img = bpy.data.images.new("HairOrnament", 32, 8)  # 8 px swatches survive the JPEG chroma subsampling
        sw = [(0.97, 0.96, 0.93), (0.95, 0.80, 0.35), (0.10, 0.20, 0.65), (0.08, 0.15, 0.50)]
        img.pixels[:] = [c for _ in range(8) for x in range(32) for c in (*sw[x // 8], 1.0)]
        me.materials.append(image_material("HairOrnament", img))
        return obj

    def hair_chains(hair, table):
        """4 chains (left/right x front/back), 4 points each, following the hair mass below the ears."""
        head = table["Head"][0]
        out = {}
        for s, side in ((1, "l"), (-1, "r")):
            for part in ("f", "b"):
                for cut in (0.02, 0.03, 0.04, 0.05, 0.06):  # short front locks at larger race heights: climb to ear level
                    pick = [v.co for v in hair.data.vertices if v.co.x * s > 0.01 and v.co.z < head.z + cut
                            and ((v.co.y < head.y - 0.02) if part == "f" else (v.co.y >= head.y - 0.02))]
                    if len(pick) > 30:
                        break
                assert len(pick) > 30, f"hair chain {side}{part}: only {len(pick)} vertices"
                zlo = min(c.z for c in pick)
                pts = []
                for k in range(4):
                    z = head.z + 0.02 - k * (head.z + 0.02 - zlo) * 0.95 / 3
                    band = [c for c in pick if abs(c.z - z) < 0.04] or pick
                    pts.append(sum(band, Vector()) / len(band))
                pts[0] = Vector((s * 0.05, head.y + (0.06 if part == "b" else -0.02), head.z + 0.05))
                out[f"sec_hair_{side}{part}0"] = pts
        return out

    # ---- outfits (F-389): conform a private I23D mannequin outfit onto the base skeleton

    MAP_BONES = ("Hips", "Spine02", "Spine01", "Spine", "neck", "Head",
                 *(f"{s}{b}" for s in ("Left", "Right")
                   for b in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase")))
    GROUP = {b: "arm" if b.endswith(("Arm", "Hand")) else "leg" if b.endswith(("Leg", "Foot", "ToeBase")) else "torso"
             for b in MAP_BONES}

    def np_verts(obj):
        import numpy as np
        a = np.empty(len(obj.data.vertices) * 3, dtype=np.float64)
        obj.data.vertices.foreach_get("co", a)
        return a.reshape(-1, 3)

    def seg_dists(P, segs, names):
        import numpy as np
        H = np.array([segs[n][0] for n in names])
        D = np.array([segs[n][1] for n in names]) - H
        t = np.clip(np.einsum("nbk,bk->nb", P[:, None, :] - H[None], D) / (D * D).sum(1)[None], 0, 1)
        return np.linalg.norm(P[:, None, :] - (H[None] + t[..., None] * D[None]), axis=2), t

    def map_weights(P, segs, s_left, scale):
        """Inverse-distance blend over the bone segments, a limb never reaching across the midline."""
        import numpy as np
        d, _ = seg_dists(P, segs, MAP_BONES)
        w = 1.0 / (d + 0.01 * scale) ** 4
        for j, n in enumerate(MAP_BONES):
            if n.startswith(("Left", "Right")):
                s = s_left if n.startswith("Left") else -s_left
                w[P[:, 0] * s < -0.02 * scale, j] = 0.0
        return w / w.sum(1, keepdims=True)

    def finite(name, a):
        import numpy as np
        assert np.all(np.isfinite(a)), f"{name}: non-finite values (an empty selection upstream)"
        return a

    def radius(P, segs, bones):
        """Median distance to the axis of the mid 40 % of bones (the vertices each bone owns)."""
        import numpy as np
        d, t = seg_dists(P, segs, MAP_BONES)
        own = d.argmin(1)
        idx = [MAP_BONES.index(b) for b in bones]
        pick = np.isin(own, idx) & (t[np.arange(len(P)), own] > 0.3) & (t[np.arange(len(P)), own] < 0.7)
        assert pick.any(), f"no vertices own the mid span of {bones}"
        return float(np.median(d[np.arange(len(P)), own][pick]))

    def base_segments(table, base_P, s_left):
        """Base bone segments: the skeleton table, with real hand and toe tips from the base skin."""
        import numpy as np
        segs = {n: (np.array(table[n][0]), np.array(table[n][1])) for n in MAP_BONES}
        segs["Head"] = (np.array(table["Head"][0]), np.array(table["head_end"][0]))
        for side, s in (("Left", s_left), ("Right", -s_left)):
            h, t = segs[f"{side}Hand"]
            d = (t - h) / np.linalg.norm(t - h)
            near = base_P[(np.linalg.norm(base_P - h, axis=1) < 0.12) & ((base_P - h) @ d > 0)]
            segs[f"{side}Hand"] = (h, h + d * float(((near - h) @ d).max()))
            b = segs[f"{side}ToeBase"][0]
            foot = base_P[(base_P[:, 2] < b[2] + 0.03) & (base_P[:, 0] * s > 0)]
            segs[f"{side}ToeBase"] = (b, np.array([b[0], foot[:, 1].min(), b[2]]))
        return segs

    def mannequin_segments(V, bsegs, s_left):
        """Joint estimate of an A-posed I23D mannequin: measured arm/leg axes, adult proportions for the rest."""
        import numpy as np
        H = V[:, 2].max()

        def line(P, up):
            c = P.mean(0)
            d = np.linalg.svd(P - c)[2][0]
            return c, d if d @ up > 0 else -d
        segs = {}
        hip_z = 0.50 * H
        for side, s in (("Left", s_left), ("Right", -s_left)):
            zs = np.linspace(0.10 * H, 0.36 * H, 9)
            slices = [V[(np.abs(V[:, 2] - z) < 0.008 * H) & (V[:, 0] * s > 0.01 * H), :2] for z in zs]
            seed = tuple(np.median(slices[0], 0))
            core = leg_core_centres([[tuple(p) for p in sl] for sl in slices], seed, 0.05 * H)
            pts = [np.array([x, y, z]) for (x, y), z in zip(core, zs)]
            c, d = line(np.array(pts), np.array([0, 0, 1.0]))
            at = lambda z, c=c, d=d: c + d * (z - c[2]) / d[2]
            hip, knee, ankle = at(hip_z), at(0.285 * H), at(0.045 * H)
            foot = V[(V[:, 2] < 0.06 * H) & (V[:, 0] * s > 0)]
            toe = foot[foot[:, 1].argmin()]
            ball = np.array([ankle[0] + 0.6 * (toe[0] - ankle[0]), ankle[1] + 0.6 * (toe[1] - ankle[1]), 0.015 * H])
            segs[f"{side}UpLeg"], segs[f"{side}Leg"] = (hip, knee), (knee, ankle)
            segs[f"{side}Foot"], segs[f"{side}ToeBase"] = (ankle, ball), (ball, np.array([toe[0], toe[1], 0.015 * H]))
            arm = V[(V[:, 0] * s > 0.17 * H) & (V[:, 2] > 0.40 * H)]
            c, d = line(arm, np.array([s, 0, 0.0]))
            for _ in range(3):  # coat tails flaring past 0.17 H are no arm: refit on points near the axis
                off = arm - c
                arm = arm[np.linalg.norm(off - (off @ d)[:, None] * d, axis=1) < 0.06 * H]
                c, d = line(arm, np.array([s, 0, 0.0]))
            sh = c + d * ((s * 0.095 * H - c[0]) / d[0])
            tip = c + d * float(((arm - c) @ d).max())
            wrist = tip - d * 0.108 * H
            elbow = sh + 0.56 * (wrist - sh)
            segs[f"{side}Arm"], segs[f"{side}ForeArm"], segs[f"{side}Hand"] = (sh, elbow), (elbow, wrist), (wrist, tip)
        mirror = np.array([-1.0, 1, 1])
        for b in ("UpLeg", "Leg", "Foot", "ToeBase"):  # legs mirror; arms keep their own axes (I23D arms can droop
            # unevenly: a mirrored arm moved the vanguard's right sleeve 4 cm off its wrist, #L139)
            lt, rt = segs[f"Left{b}"], segs[f"Right{b}"]
            avg = [(a + c * mirror) / 2 for a, c in zip(lt, rt)]
            segs[f"Left{b}"], segs[f"Right{b}"] = tuple(avg), tuple(a * mirror for a in avg)
        zs = np.linspace(0.78 * H, 0.94 * H, 33)
        width = [np.abs(V[(np.abs(V[:, 2] - z) < 0.004 * H) & (np.abs(V[:, 0]) < 0.12 * H), 0]).max(initial=0.12 * H)
                 for z in zs]
        neck_z = zs[int(np.argmin(width))] - 0.02 * H
        head_z = neck_z + 0.045 * H
        b_hip = (bsegs["LeftUpLeg"][0][2] + bsegs["RightUpLeg"][0][2]) / 2
        b_neck = bsegs["neck"][0][2]

        def torso_pt(bpt, x=0.0):
            z = hip_z + (bpt[2] - b_hip) / (b_neck - b_hip) * (neck_z - hip_z)
            y = V[(np.abs(V[:, 2] - z) < 0.01 * H) & (np.abs(V[:, 0]) < 0.08 * H), 1].mean()
            return finite("torso joint", np.array([x, y, z]))
        chain = [torso_pt(bsegs[n][0]) for n in ("Hips", "Spine02", "Spine01", "Spine")]
        neck = np.array([0, chain[-1][1], neck_z])
        head = np.array([0, neck[1], head_z])
        for n, a, b in zip(("Hips", "Spine02", "Spine01", "Spine"), chain, chain[1:] + [neck]):
            segs[n] = (a, b)
        segs["neck"], segs["Head"] = (neck, head), (head, np.array([0, head[1], H]))
        for side in ("Left", "Right"):
            sh = segs[f"{side}Arm"][0]
            bh, bt = bsegs[f"{side}Shoulder"]
            segs[f"{side}Shoulder"] = (torso_pt(bh, sh[0] * bh[0] / bt[0]), sh)
        return segs

    def conform(P, w, osegs, bsegs, k):
        """Per bone: along-axis rescale to the base bone length, cross-section by k, minimal rotation; blended."""
        import numpy as np
        out = np.zeros_like(P)
        for j, n in enumerate(MAP_BONES):
            ho, to = osegs[n]
            hb, tb = bsegs[n]
            ao, ab = to - ho, tb - hb
            lo_, lb = np.linalg.norm(ao), np.linalg.norm(ab)
            ao, ab = ao / lo_, ab / lb
            v, c = np.cross(ao, ab), float(ao @ ab)
            vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
            R = np.eye(3) + vx + vx @ vx / (1 + c)
            off = P - ho
            al = off @ ao
            perp = off - al[:, None] * ao
            out += w[:, j:j + 1] * (hb + (al * lb / lo_)[:, None] * ab + (perp @ (k[GROUP[n]] * np.eye(3) if np.ndim(k[GROUP[n]]) == 0 else k[GROUP[n]]).T) @ R.T)
        return out

    def import_outfit(path):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new if o.type == "MESH"]
        for o in new:
            if o.type != "MESH":
                bpy.data.objects.remove(o, do_unlink=True)
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        obj = meshes[0]
        obj.parent = None
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        return obj

    def face_centers(obj):
        import numpy as np
        c = np.empty(len(obj.data.polygons) * 3, dtype=np.float64)
        obj.data.polygons.foreach_get("center", c)
        return c.reshape(-1, 3)

    def face_normals(obj):
        import numpy as np
        c = np.empty(len(obj.data.polygons) * 3, dtype=np.float64)
        obj.data.polygons.foreach_get("normal", c)
        return c.reshape(-1, 3)

    def drop_islands(obj, min_faces):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        seen, drop = set(), []
        for f in bm.faces:
            if f in seen:
                continue
            comp, stack = [], [f]
            seen.add(f)
            while stack:
                g = stack.pop()
                comp.append(g)
                for e in g.edges:
                    for h in e.link_faces:
                        if h not in seen:
                            seen.add(h)
                            stack.append(h)
            if len(comp) < min_faces:
                drop += comp
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        return len(drop)

    def set_weights(obj, vids, row):
        for g in obj.vertex_groups:
            g.remove(list(vids))
        for b, x in row:
            (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add(list(vids), x, "REPLACE")

    def import_base(path):
        """The staged base GLB as plain rest-pose meshes in build space, by region name."""
        bpy.ops.import_scene.gltf(filepath=path)
        out = {}
        for o in list(bpy.data.objects):
            if o.type == "MESH" and o.vertex_groups:  # skips the importer's bone-shape Icosphere
                for m in list(o.modifiers):
                    o.modifiers.remove(m)
                mw = o.matrix_world.copy()
                o.parent = None
                o.matrix_world = mw
                out[o.name.split(".")[0]] = o
        for o in list(bpy.data.objects):
            if o not in out.values():
                bpy.data.objects.remove(o, do_unlink=True)
        return out

    def joined_copy(objs, name):
        copies = []
        for o in objs:
            c = o.copy()
            c.data = o.data.copy()
            bpy.context.scene.collection.objects.link(c)
            copies.append(c)
        bpy.ops.object.select_all(action="DESELECT")
        for c in copies:
            c.select_set(True)
        bpy.context.view_layer.objects.active = copies[0]
        if len(copies) > 1:
            bpy.ops.object.join()
        copies[0].name = name
        return copies[0]

    def slate_crust(obj, base, hidden):
        """F-390 #3: faces of the A-posed mannequin's cool-slate skin (is_slate at the face's UV centre) within
        SLATE reach_m of base skin. Over shown skin only they go (the base skin shows through); near a hidden region
        they are repainted the base skin tone, which leaves no see-through hole."""
        import numpy as np
        from mathutils.bvhtree import BVHTree
        base_img = {i: next((n.image for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image
                             and any(l.to_socket.name == "Base Color" for l in n.outputs[0].links)), None)
                    for i, m in enumerate(obj.data.materials)}
        pix = {img.name: np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], 4)
               for img in {i for i in base_img.values() if i}}
        uv = obj.data.uv_layers.active.data
        trees = {r: BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()) for r, o in base.items()}
        drop, paint, far = [], [], 0
        for p in obj.data.polygons:
            img = base_img.get(p.material_index)
            if img is None:
                continue
            px = pix[img.name]
            c = sum((uv[li].uv for li in p.loop_indices), Vector((0, 0))) / p.loop_total
            if not is_slate(px[int(np.clip(c.y, 0, 0.9999) * px.shape[0]), int((c.x % 1) * px.shape[1]), :3].tolist()):
                continue
            d = {r for r, t in trees.items() if t.find_nearest(p.center, SLATE["reach_m"])[0] is not None}
            if d:  # deleting near a hidden region would open a see-through hole
                (paint if d & hidden else drop).append(p.index)
            else:
                far += 1
        if paint:
            skin = next(i for i in bpy.data.images if "Body_00" in i.name and not i.name.endswith(("_nml", "_out")))
            sp = np.array(skin.pixels[:], dtype=np.float32).reshape(-1, 4)
            tone = np.median(sp[(sp[:, 3] > 0.5) & (sp[:, :3].sum(1) > 1.5), :3], axis=0)
            for fi in paint:  # fill each face's UV triangle(s), 1 px dilated
                px = pix[base_img[obj.data.polygons[fi].material_index].name]
                Hh, W = px.shape[:2]
                tri = np.array([tuple(uv[li].uv) for li in obj.data.polygons[fi].loop_indices]) * [W, Hh]
                lo, hi = np.floor(tri.min(0)).astype(int) - 1, np.ceil(tri.max(0)).astype(int) + 1
                ys, xs = np.mgrid[max(lo[1], 0):min(hi[1], Hh - 1) + 1, max(lo[0], 0):min(hi[0], W - 1) + 1]
                q = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
                inside = np.zeros(len(q), bool)
                for t in range(1, len(tri) - 1):
                    a_, b_, c_ = tri[0], tri[t], tri[t + 1]
                    m = np.array([b_ - a_, c_ - a_]).T
                    if abs(np.linalg.det(m)) < 1e-9:
                        continue
                    l = np.linalg.solve(m, (q - a_).T).T
                    inside |= (l[:, 0] >= -0.05) & (l[:, 1] >= -0.05) & (l.sum(1) <= 1.05)
                px[ys.ravel()[inside], xs.ravel()[inside], :3] = tone
            for img in {base_img[obj.data.polygons[fi].material_index] for fi in paint}:
                img.pixels[:] = pix[img.name].ravel()
                img.update()
        delete_faces(obj, drop)
        return {"deleted": len(drop), "repainted": len(paint), "beyond_reach": far}

    def skin_lock(obj, base, regions):
        """Cloth faces over shown skin at rest (inside 3 cm) give their vertices that skin's own weights, inverse
        square by distance, so cloth and the skin under it bend about the same joints (F-390 #2)."""
        from mathutils.bvhtree import BVHTree
        me = obj.data
        bvh = BVHTree.FromPolygons([v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
        acc = {}
        for r in regions:
            o = base[r]
            names = {g.index: g.name for g in o.vertex_groups}
            for v in o.data.vertices:
                p = o.matrix_world @ v.co
                loc, nor, fi, _ = bvh.find_nearest(p, 0.03)
                if loc is None or (p - loc).dot(nor) >= 0:
                    continue
                for k in me.polygons[fi].vertices:
                    w = 1.0 / ((me.vertices[k].co - p).length + 0.01) ** 2
                    a = acc.setdefault(k, {})
                    for g in v.groups:
                        a[names[g.group]] = a.get(names[g.group], 0.0) + w * g.weight
        for k, a in acc.items():
            top = sorted(a.items(), key=lambda kv: -kv[1])[:4]
            t = sum(x for _, x in top)
            if t > 0:
                set_weights(obj, [k], [(b, x / t) for b, x in top])
        return len(acc)

    def relief(obj, base_glb, regions, rounds=6):
        """Pose-aware clearance (#L141): a cloth face that covered skin leaves in any base clip moves out along its
        normal by the overshoot + 3 mm, with every face round it (a skin vertex on a shared edge may be tracked on any of
        them once export reorders vertices), until no clip pokes. Returns the push stats."""
        import numpy as np
        arm, skins, acts, new = import_rig(base_glb, regions)
        mod = obj.modifiers.new("relief", "ARMATURE")
        mod.object = arm
        me = obj.data
        polys = sum(len(p.vertices) > 3 for p in me.polygons)
        bm = bmesh.new()  # scan the triangles export writes, not non-planar quads (Audy M1: 1 run poke after export)
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.to_mesh(me)
        bm.free()
        ring = {}
        for e in me.edges:
            a, b = e.vertices
            ring.setdefault(a, set()).add(b)
            ring.setdefault(b, set()).add(a)
        moved = np.zeros(len(me.vertices))
        for r in range(rounds + 1):
            counts, need = poke_scan(arm, skins, obj, acts)
            if not need or r == rounds:
                break
            push = {}
            for fi, d in need.items():
                p = me.polygons[fi]
                for k in p.vertices:
                    for j in (k, *ring.get(k, ())):
                        cand = p.normal * (d + 0.003)
                        if cand.length > push.get(j, Vector()).length:
                            push[j] = cand
            for j, v in push.items():
                me.vertices[j].co += v
                moved[j] += v.length
            me.update()
        obj.modifiers.remove(mod)
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        for a in acts:
            bpy.data.actions.remove(a)
        assert not need, f"relief left pokes after {rounds} rounds: {counts}"
        hit = moved[moved > 0]
        top = me.vertices[int(moved.argmax())].co
        assert moved.max(initial=0) <= RELIEF_MAX_M, (f"relief pushed {moved.max() * 1000:.1f} mm at "
                                                      f"{tuple(round(x, 3) for x in top)}: a bulge, fix the cloth there")
        return {"triangulated_polys": polys, "verts": int(len(hit)), "max_mm": round(float(hit.max(initial=0)) * 1000, 1),
                "median_mm": round(float(np.median(hit)) * 1000, 1) if len(hit) else 0.0,
                "max_at": [round(x, 3) for x in top] if len(hit) else []}

    def build_outfit(name, src, master, table, base_glb, out_dir):
        import numpy as np
        from mathutils.bvhtree import BVHTree
        scout = "scout" in name
        pilot.reset_scene()
        base = import_base(base_glb)
        s_left = 1.0 if table["LeftArm"][0].x > 0 else -1.0
        skin = joined_copy(list(base.values()), "BaseSkin")
        bP = np.array([tuple(skin.matrix_world @ v.co) for v in skin.data.vertices])
        bsegs = base_segments(table, bP, s_left)

        obj = import_outfit(src)
        obj.name = obj.data.name = "OutfitMesh"
        decimate(obj, 60000)
        V = np_verts(obj)
        foot_z = V[:, 2].min()
        tall = V[:, 2].max() - foot_z
        waist = V[np.abs(V[:, 2] - (foot_z + 0.62 * tall)) < 0.01 * tall]
        assert len(waist), f"{name}: no waist slab on the input mesh"
        shift = np.array([waist[:, 0].mean(), waist[:, 1].mean(), foot_z])
        V -= shift
        obj.data.vertices.foreach_set("co", V.ravel())
        obj.data.update()
        H = V[:, 2].max()
        osegs = mannequin_segments(V, bsegs, s_left)
        w = map_weights(V, osegs, s_left, H)
        def extent(Q, z, axis):
            q = Q[(np.abs(Q[:, 2] - z) < 0.015 * Q[:, 2].max()) & (np.abs(Q[:, 0]) < 0.06 * Q[:, 2].max())]
            return float(np.percentile(np.abs(q[:, axis] - np.median(q[:, axis])), 90))
        torso_b = np_verts(base["BodyTorsoMesh"])
        zb, zo = bsegs["Spine01"][0][2], osegs["Spine01"][0][2]
        k = {"torso": radius(bP, bsegs, ("Spine02", "Spine01")) / radius(V, osegs, ("Spine02", "Spine01"))}
        depth = float(np.clip(extent(torso_b, zb, 1) / extent(V, zo, 1) / k["torso"], 0.7, 1.0))
        k["torso"] = np.diag([1.0, depth, 1.0]) * k["torso"]  # the chibi chest is shallower than the adult bodice
        for g, bones in (("arm", ("LeftForeArm", "RightForeArm")), ("leg", ("LeftLeg", "RightLeg"))):
            kt = float(k["torso"][0, 0])
            k[g] = float(np.clip(radius(bP, bsegs, bones) / radius(V, osegs, bones), kt if g == "arm" else 0.8 * kt,
                                 1.25 * kt))  # arm floor at torso scale keeps pauldrons standing off the sleeve

        # spatial trims of the mannequin (F-390 #L139/#L141: no colour test): head, neck above the collar plane,
        # forearms/hands past one cuff or wrist plane shared by both mirrored arms, bare thigh skin between hem and boot
        trim = TRIMS[name]
        C = face_centers(obj)
        cut = np.array(MAP_BONES)[map_weights(C, osegs, s_left, H).argmax(1)] == "Head"
        cut |= (np.hypot(C[:, 0], C[:, 1] - osegs["neck"][0][1]) < 0.06 * H) & (C[:, 2] > trim["collar"] * H)
        planes = {}
        for side, s in (("Left", s_left), ("Right", -s_left)):
            sh, (wr, tip) = osegs[f"{side}Arm"][0], osegs[f"{side}Hand"]
            d = (tip - sh) / np.linalg.norm(tip - sh)
            off = C - sh
            u = off @ d
            perp = np.linalg.norm(off - u[:, None] * d, axis=1)
            on_arm = (C[:, 0] * s > 0.08 * H) & (perp < 0.08 * H)
            if "cuff" in trim:
                planes[side] = trim["cuff"] * H
            else:  # the sleeve runs wrist_overlap metres past the base wrist (the conform scales the hand by lb/lo)
                lo_, lb = np.linalg.norm(tip - wr), np.linalg.norm(bsegs[f"{side}Hand"][1] - bsegs[f"{side}Hand"][0])
                uw = float((wr - sh) @ d)
                planes[side] = uw + trim["wrist_overlap"] * lo_ / lb
                r_w = float(np.percentile(perp[on_arm & (u > uw - 0.02 * H) & (u < uw)], 90))
                cut |= on_arm & (u > uw) & (perp > r_w)  # past the wrist only the cuff tube stays: no thumb root
            cut |= on_arm & (u > planes[side])
        if "thigh" in trim:
            z0, z1 = trim["thigh"][0] * H, trim["thigh"][1] * H
            dl, _ = seg_dists(C, osegs, ("LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg"))
            dl = dl.min(1)
            mid = (C[:, 2] > z0 + 0.05 * H) & (C[:, 2] < z1 - 0.03 * H) & (dl < 0.06 * H)
            fit = np.polyfit(C[mid, 2], dl[mid], 1)  # bare thigh radius; boot cuff and shorts stand off it
            # margin by height: tight at the boot cuff, wide on the oval bare thigh, tight again at the shorts hem
            margin = np.where(C[:, 2] < 0.29 * H, 0.005, np.where(C[:, 2] < 0.455 * H, 0.012, 0.007)) * H
            cut |= (C[:, 2] > z0) & (C[:, 2] < z1) & (dl < np.polyval(fit, C[:, 2]) + margin)
        delete_faces(obj, np.flatnonzero(cut).tolist())
        dropped = drop_islands(obj, 40)

        # conform into base space, then open the hems
        V = np_verts(obj)
        P = finite(f"{name} conform", conform(V, map_weights(V, osegs, s_left, H), osegs, bsegs, k))
        knee_b = (bsegs["LeftLeg"][0][2] + bsegs["RightLeg"][0][2]) / 2
        sole = float(P[:, 2].min())  # the chibi ankle sits higher: soles land off the floor; ease them down below the knee
        P[:, 2] -= sole * np.clip((knee_b - P[:, 2]) / (knee_b - sole), 0, 1)
        obj.data.vertices.foreach_set("co", P.ravel())
        obj.data.update()
        collar_top = bsegs["Head"][0][2] - 0.012  # nothing of the outfit rises into the hair or jaw
        delete_faces(obj, np.flatnonzero(face_centers(obj)[:, 2] > collar_top).tolist())
        hip_z = (bsegs["LeftUpLeg"][0][2] + bsegs["RightUpLeg"][0][2]) / 2
        knee_z = (bsegs["LeftLeg"][0][2] + bsegs["RightLeg"][0][2]) / 2
        ankle_z = (bsegs["LeftFoot"][0][2] + bsegs["RightFoot"][0][2]) / 2
        r_thigh = radius(bP, bsegs, ("LeftUpLeg", "RightUpLeg"))

        def leg_dist(Q):
            return seg_dists(Q, bsegs, ("LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg"))[0].min(1)
        C = face_centers(obj)
        N = face_normals(obj)
        band = (C[:, 2] < hip_z) & (C[:, 2] > knee_z)
        under = band & (N[:, 2] < -0.6) & (leg_dist(C) > 1.1 * r_thigh)
        delete_faces(obj, np.flatnonzero(under).tolist())
        P = np_verts(obj)
        skirt_v = (P[:, 2] < hip_z) & (P[:, 2] > ankle_z + 0.03) & (leg_dist(P) > 1.35 * r_thigh)
        hem_z = float(P[skirt_v, 2].min()) if skirt_v.any() else knee_z

        snap = normal_snapshot(obj)
        decimate(obj, BUDGET[name][0] - 40)
        transfer_normals(obj, snap)
        hidden = {f"Body{r.capitalize()}Mesh" for r in OUTFITS[name]}
        crust = {}
        if scout:
            bm = bmesh.new()  # < 2 mm slivers have noise normals: a poke tracked on one flips sides (#L141)
            bm.from_mesh(obj.data)
            bmesh.ops.dissolve_degenerate(bm, dist=0.002, edges=bm.edges)
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
            crust = slate_crust(obj, base, hidden)

        # shown base skin keeps clear of the cloth over it (#L141 H3c): OUTSIDE moves only vertices inside the skin or
        # nearer than the offset, so boots and coat tails keep their shape
        for region, offset in (("FaceMesh", 0.004), ("BodyHandsMesh", 0.004), ("BodyArmsMesh", 0.006),
                               ("BodyLegsMesh", 0.008)):
            if region in hidden:
                continue
            tgt = joined_copy([base[region]], "ShownSkin")
            bvh = BVHTree.FromObject(tgt, bpy.context.evaluated_depsgraph_get())
            near = [v.index for v in obj.data.vertices if (bvh.find_nearest(v.co, 0.04)[0] is not None)]
            if not near:
                continue
            grp = obj.vertex_groups.new(name="_wrap")
            grp.add(near, 1.0, "REPLACE")
            sw = obj.modifiers.new("wrap", "SHRINKWRAP")
            sw.target, sw.wrap_method, sw.wrap_mode, sw.offset, sw.vertex_group = (
                tgt, "NEAREST_SURFACEPOINT", "OUTSIDE", offset, "_wrap")
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier="wrap")
            obj.vertex_groups.remove(obj.vertex_groups["_wrap"])
            bpy.data.objects.remove(tgt, do_unlink=True)

        # skin weights: nearest base skin, then skirt / rigid-armour overrides
        dt = obj.modifiers.new("dt", "DATA_TRANSFER")
        dt.object, dt.use_vert_data, dt.data_types_verts, dt.vert_mapping = (
            skin, True, {"VGROUP_WEIGHTS"}, "POLYINTERP_NEAREST")
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.datalayout_transfer(modifier="dt")
        bpy.ops.object.modifier_apply(modifier="dt")
        fold = {"head_end": "Head", "headfront": "Head", "prop_weapon_r": "RightHand", "prop_shield_l": "LeftHand",
                "handslot.r": "RightHand", "handslot.l": "LeftHand"}
        for g in list(obj.vertex_groups):
            if g.name in fold:
                obj.vertex_groups.remove(g)
        # cloth over shown limb skin rides exactly that skin's weights, so neither moves through the other (#L141 H3c)
        near_skin = np.full(len(obj.data.vertices), np.inf)
        P = np_verts(obj)
        owner = np.array(MAP_BONES)[seg_dists(P, bsegs, MAP_BONES)[0].argmin(1)]  # A-posed elbows sit by the waist
        for region in ("BodyLegsMesh", "BodyArmsMesh"):
            if region in hidden:
                continue
            bvh = BVHTree.FromObject(base[region], bpy.context.evaluated_depsgraph_get())
            dist = np.array([bvh.find_nearest(v.co, 0.05)[3] or np.inf for v in obj.data.vertices])
            limb = np.isin(owner, [b for b in MAP_BONES if BONE_REGION.get(b) in (region, region.replace("Arms", "Hands"))])
            idx = np.flatnonzero((dist < 0.05) & limb).tolist()
            near_skin = np.minimum(near_skin, dist)
            if not idx:
                continue
            for g in list(obj.vertex_groups):
                g.remove(idx)
            grp = obj.vertex_groups.new(name="_near")
            grp.add(idx, 1.0, "REPLACE")
            dt = obj.modifiers.new("dt", "DATA_TRANSFER")
            dt.object, dt.use_vert_data, dt.data_types_verts, dt.vert_mapping, dt.vertex_group = (
                base[region], True, {"VGROUP_WEIGHTS"}, "POLYINTERP_NEAREST", "_near")
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.datalayout_transfer(modifier="dt")
            bpy.ops.object.modifier_apply(modifier="dt")
            obj.vertex_groups.remove(obj.vertex_groups["_near"])
        P = np_verts(obj)
        sk = [int(i) for i in np.flatnonzero((P[:, 2] < hip_z) & (P[:, 2] > hem_z - 0.005)
                                             & (leg_dist(P) > 1.35 * r_thigh))]
        gname = {g.index: g.name for g in obj.vertex_groups}
        for i in sk:  # coat tails swing between hips and thighs; near the skin they fade back to its weights
            f = 0.65 * smoothstep(hip_z, hem_z, P[i, 2])
            sl = smoothstep(-0.03, 0.03, P[i, 0] * s_left)
            a = smoothstep(0.02, 0.045, near_skin[i])
            row = {gname[g.group]: (1 - a) * g.weight for g in obj.data.vertices[i].groups}
            for b, x in (("Hips", 1 - f), ("LeftUpLeg", f * sl), ("RightUpLeg", f * (1 - sl))):
                row[b] = row.get(b, 0.0) + a * x
            set_weights(obj, [i], [(b, x) for b, x in row.items() if x > 0.01])
        n_rigid = 0
        if not scout:  # pauldrons stand off the upper arm, poleyns sit on the knee front: both ride one bone rigidly
            C = face_centers(obj)
            r_arm = radius(bP, bsegs, ("LeftArm", "RightArm"))
            r_knee = radius(bP, bsegs, ("LeftLeg", "RightLeg"))
            for side in ("Left", "Right"):
                sh, kn = bsegs[f"{side}Arm"][0], bsegs[f"{side}Leg"][0]
                d_arm = seg_dists(C, bsegs, (f"{side}Arm",))[0][:, 0]
                pauldron = (np.linalg.norm(C - sh, axis=1) < 0.075) & (C[:, 2] > sh[2] - 0.02) & (d_arm > r_arm + 0.008)
                poleyn = ((np.linalg.norm(C - kn, axis=1) < 0.05) & (np.abs(C[:, 2] - kn[2]) < 0.035)
                          & (C[:, 1] < kn[1] - 0.5 * r_knee))
                for hit, bone in ((pauldron, f"{side}Arm"), (poleyn, f"{side}Leg")):
                    vids = {v for i in np.flatnonzero(hit) for v in obj.data.polygons[i].vertices}
                    set_weights(obj, vids, [(bone, 1.0)])
                    n_rigid += len(vids)
        from mathutils.kdtree import KDTree
        bare = {v.index for v in obj.data.vertices if not any(g.weight > 1e-4 for g in v.groups)}
        assert len(bare) < len(obj.data.vertices), f"{name}: the weight transfer reached no vertex"
        kd = KDTree(len(obj.data.vertices) - len(bare))
        for v in obj.data.vertices:
            if v.index not in bare:
                kd.insert(v.co, v.index)
        kd.balance()
        gname = {g.index: g.name for g in obj.vertex_groups}
        for i in bare:  # a transfer miss (no weighted source face in reach) copies its nearest weighted neighbour
            j = kd.find(obj.data.vertices[i].co)[1]
            set_weights(obj, [i], [(gname[g.group], g.weight) for g in obj.data.vertices[j].groups if g.weight > 1e-4])
        shown = [r for r in ("BodyLegsMesh", "BodyArmsMesh") if r not in hidden]
        locked, relieved = 0, {}
        if shown:  # the vanguard hides both: its weights and shape stay as they are
            locked = skin_lock(obj, base, shown)
            limit4([obj])
            relieved = relief(obj, base_glb, shown)
            transfer_normals(obj, snap)  # triangulating drops the custom split normals
        P = np_verts(obj)
        x_sym = float(abs(abs(P[:, 0].min()) - abs(P[:, 0].max())))
        assert x_sym <= 0.01, (f"{name}: L/R extent differs by {x_sym * 1000:.1f} mm (#L139 asymmetric trim): "
                               f"{P[P[:, 0].argmin()].round(3)} vs {P[P[:, 0].argmax()].round(3)}")
        wrists = {}
        if "wrist_overlap" in trim:
            hands = np.array([tuple(base["BodyHandsMesh"].matrix_world @ v.co)
                              for v in base["BodyHandsMesh"].data.vertices])
            for side, s in (("Left", s_left), ("Right", -s_left)):
                wr, tip = bsegs[f"{side}Hand"]
                d = (tip - wr) / np.linalg.norm(tip - wr)
                off = P - wr
                u = off @ d
                sleeve = (P[:, 0] * s > 0) & (np.abs(u) < 0.08) & (np.linalg.norm(off - u[:, None] * d, axis=1) < 0.035)
                wrists[side] = round(float(u[sleeve].max() - ((hands[hands[:, 0] * s > 0] - wr) @ d).min()), 4)
                assert wrists[side] >= 0.015, f"{name}: {side} sleeve overlaps the hand by {wrists[side] * 1000:.1f} mm"
        new = build_armature(master, table, master["joints"], {})
        rebind([obj], new)
        for o in [o for o in bpy.data.objects if o.type == "MESH" and o is not obj]:
            bpy.data.objects.remove(o, do_unlink=True)
        prepare_images([obj], {m.name.split(".")[0]: "OPAQUE" for m in obj.data.materials})
        for m in obj.data.materials:
            m.use_backface_culling = False  # skirt and coat-tail insides show through the hem and slits
        limit4([obj])
        pilot.check_influences([obj])
        rep = finish(name, new, [obj], out_dir, animations=False)
        with open(src, "rb") as fh:
            src_sha = hashlib.sha256(fh.read()).hexdigest()
        rep.update({"source_sha256": src_sha,
                    "k": {g: np.round(np.diag(x) if np.ndim(x) else x, 3).tolist() for g, x in k.items()},
                    "trim_islands": dropped,
                    "len_ratio": {n: round(float(np.linalg.norm(bsegs[n][1] - bsegs[n][0])
                                                 / np.linalg.norm(osegs[n][1] - osegs[n][0])), 3) for n in MAP_BONES},
                    "skirt_verts": int(len(sk)), "rigid_armour_verts": n_rigid, "hem_z": round(hem_z, 3),
                    "x_sym_m": round(x_sym, 4), "wrist_overlap_m": wrists, "slate_faces": crust,
                    "skin_locked_verts": locked, "relief": relieved,
                    "cut_planes_u": {k: round(v / H, 4) for k, v in planes.items()}})
        return rep, (P, [tuple(p.vertices) for p in obj.data.polygons])

    def build_capelet(master, table, vanguard, out_dir):
        """Draped asymmetric half-capelet (F-390 #L139, was a stiff 133-vert slab): navy, silver hem and edges; hugs the
        left shoulder blade and back 7 mm off the vanguard, 25 cm long at the left back, 8 cm at its open ends."""
        import numpy as np
        from mathutils.bvhtree import BVHTree
        pilot.reset_scene()
        vanguard_P, vf = vanguard
        bvh = BVHTree.FromPolygons([tuple(p) for p in vanguard_P], vf)
        s_left = 1.0 if table["LeftArm"][0].x > 0 else -1.0
        spine, neck = table["Spine"][0], table["neck"][0]
        ax = np.array([spine.x, spine.y])
        rel = vanguard_P[:, :2] - ax
        vrad = np.hypot(rel[:, 0], rel[:, 1])
        long_phi = s_left * math.radians(155)
        cols = s_left * np.linspace(math.radians(110), math.radians(235), 23)  # left shoulder blade round the back:
        # from 60 deg the front columns ray-hit the A-posed arm and stood off it as a pale chest slab (F-390 #4)
        top = min(neck.z, float(np.percentile(vanguard_P[vrad < 0.08, 2], 99.5))) - 0.004  # on the collar, not above
        t = np.linspace(0, 1, len(cols))
        taper = np.array([smoothstep(0, 0.4, x) * smoothstep(1, 0.6, x) for x in t])  # short open ends clear the arms
        drop = 0.08 + 0.17 * (0.5 + 0.5 * np.cos(cols - long_phi)) ** 2 * taper
        head = (0.0, 0.008, 0.018, 0.03, 0.045)  # dense rows over the shoulder slope, then even rows to the hem

        def depth(j):
            return list(head) + list(np.linspace(0.065, drop[j], 7))
        nr = len(head) + 7

        def surface(a, z):
            """Outermost vanguard surface within 16 cm of the spine axis at heading a, height z (ray cast inward)."""
            out = Vector((math.sin(a), -math.cos(a), 0))
            hit = bvh.ray_cast(Vector((ax[0], ax[1], z)) + out * 0.3, -out, 0.3)[0]
            return None if hit is None else math.hypot(hit.x - ax[0], hit.y - ax[1])
        R = np.zeros((nr, len(cols)))
        S = np.zeros_like(R)
        for j, a in enumerate(cols):
            for i, dz in enumerate(depth(j)):
                sr = surface(a, top - dz)
                S[i, j] = (sr if sr is not None else (S[i - 1, j] if i else 0.05)) + 0.007
                R[i, j] = S[i, j] if i < len(head) else max(S[i, j], R[i - 1, j] - 0.004)  # yoke hugs; drape hangs
        for _ in range(3):  # soften folds across the columns, never into the armour
            R[len(head):, 1:-1] = np.maximum(S[len(head):, 1:-1], 0.25 * R[len(head):, :-2] + 0.5 * R[len(head):, 1:-1]
                                             + 0.25 * R[len(head):, 2:])
        grid = [[(ax[0] + R[i, j] * math.sin(a), ax[1] - R[i, j] * math.cos(a), top - depth(j)[i])
                 for j, a in enumerate(cols)] for i in range(nr)]
        rings = [i / (nr - 1) for i in range(nr)]
        nc = len(cols)
        verts = [p for row in grid for p in row]
        faces = [[i * nc + j, i * nc + j + 1, (i + 1) * nc + j + 1, (i + 1) * nc + j]
                 for i in range(nr - 1) for j in range(nc - 1)]
        me = bpy.data.meshes.new("CapeletMesh")
        me.from_pydata(verts, [], faces)
        uv = me.uv_layers.new(name="UVMap")
        for loop in me.loops:
            i, j = divmod(loop.vertex_index, nc)
            uv.data[loop.index].uv = (j / (nc - 1), 1 - rings[i])
        for poly in me.polygons:
            poly.use_smooth = True
        me.update()
        gap = np.array([bvh.find_nearest(Vector(p))[3] for row in grid[:len(head)] for p in row])
        obj = bpy.data.objects.new("CapeletMesh", me)
        bpy.context.scene.collection.objects.link(obj)
        img = bpy.data.images.new("Capelet", 32, 64)
        vv = np.linspace(0, 1, 64)[:, None] * np.ones((1, 32))
        uu = np.ones((64, 1)) * np.linspace(0, 1, 32)[None, :]
        navy = np.array([0.07, 0.11, 0.27]) * (0.85 + 0.25 * vv[..., None])
        silver = np.array([0.80, 0.82, 0.86])
        trim = ((vv < 0.04) | (vv > 0.95) | (uu < 0.03) | (uu > 0.97))[..., None]
        rgbimg = np.where(trim, silver, navy)
        img.pixels[:] = np.dstack([rgbimg, np.ones_like(vv)]).astype(np.float32).ravel()
        mat = image_material("Capelet", img)
        me.materials.append(mat)
        extras = {}
        for side, s in (("l", s_left), ("r", -s_left)):
            j = int(np.argmin(np.abs(np.angle(np.exp(1j * (cols - s * math.radians(150)))))))
            pts = [Vector(grid[i][j]) for i in (2, 5, 8, nr - 1)]
            for kk in (1, 2, 3):
                extras[f"sec_cape_{side}b0_{kk}"] = ("Spine" if kk == 1 else f"sec_cape_{side}b0_{kk - 1}",
                                                    pts[kk - 1], pts[kk])
        new = build_armature(master, table, ["Spine"], extras)
        segs = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in new.data.bones if b.name != "Spine"}
        for v in me.vertices:
            i, j = divmod(v.index, nc)
            share = 1 - smoothstep(0.03, 0.16, depth(j)[i])  # the shoulder yoke rides Spine, the drape swings
            sl = smoothstep(-0.04, 0.04, v.co.x * s_left)
            row = [("Spine", share)]
            for side, frac in (("l", sl), ("r", 1 - sl)):
                bones = [f"sec_cape_{side}b0_{kk}" for kk in (1, 2, 3)]
                raw = {b: 1.0 / (pilot.seg_dist(v.co, *segs[b]) + 0.01) ** 3 for b in bones}
                tot = sum(raw.values())
                row += [(b, (1 - share) * frac * x / tot) for b, x in raw.items()]
            top4 = sorted((r for r in row if r[1] > 0.02), key=lambda kv: -kv[1])[:4]
            t = sum(x for _, x in top4)
            for b, x in top4:
                (obj.vertex_groups.get(b) or obj.vertex_groups.new(name=b)).add([v.index], x / t, "REPLACE")
        rebind([obj], new)
        prepare_images([obj], {"Capelet": "OPAQUE"})
        mat.use_backface_culling = False
        limit4([obj])
        pilot.check_influences([obj])
        rep = finish("acc_elf_silvercrest_capelet", new, [obj], out_dir, animations=False)
        rep.update({"drop_m": round(float(drop.max()), 3), "yoke_gap_max_m": round(float(gap.max()), 4),
                    "sec_cape_bones": len(extras)})
        assert 350 <= rep["tris"] <= 600 and 0.22 <= rep["drop_m"] <= 0.28 and len(extras) <= 6, rep
        assert rep["yoke_gap_max_m"] <= 0.015, (f"capelet floats {rep['yoke_gap_max_m'] * 1000:.1f} mm off the shoulder"
                                                f" at {np.array(verts[int(gap.argmax())]).round(3)}, top {top:.3f}")
        return rep

    def poke_scan(arm, skins, cloth, acts):
        """Skin vertices covered at rest (inside the cloth, <= 3 cm) that leave the cloth face over them by > 1 mm in 6
        frames of each clip (#L141): per-clip counts, and per cloth face the largest overshoot (m)."""
        def sample():
            dg = bpy.context.evaluated_depsgraph_get()
            pts = []
            for o in skins:
                e = o.evaluated_get(dg)
                me = e.to_mesh()
                pts += [o.matrix_world @ v.co for v in me.vertices]
                e.to_mesh_clear()
            e = cloth.evaluated_get(dg)
            me = e.to_mesh()
            V = [cloth.matrix_world @ v.co for v in me.vertices]
            F = [tuple(p.vertices) for p in me.polygons]
            e.to_mesh_clear()
            return BVHTree.FromPolygons(V, F), V, F, pts

        def rest():
            arm.animation_data.action = None
            for pb in arm.pose.bones:
                pb.matrix_basis.identity()
            bpy.context.scene.frame_set(0)
        from mathutils.bvhtree import BVHTree
        arm.animation_data_create()
        rest()
        bvh, V, F, pts = sample()
        covered = {}  # skin vertex -> the cloth faces over it at rest; tracking them ignores hem-edge exposure
        for i, p in enumerate(pts):
            loc, nor, fi, dist = bvh.find_nearest(p, 0.03)
            if loc is None:
                continue
            # every face tied for nearest (a shared edge or vertex): export reorders faces and the BVH may pick any (M1)
            ties = [f for lc, nr, f, _ in bvh.find_nearest_range(p, dist + 1e-6) if (p - lc).dot(nr) < 0]
            if ties:
                covered[i] = ties
        out, need = {}, {}
        for act in acts:
            arm.animation_data.action = act
            if getattr(act, "slots", None):
                arm.animation_data.action_slot = act.slots[0]
            f0, f1 = (int(x) for x in act.frame_range)
            pokes = set()
            for f in sorted({round(f0 + (f1 - f0) * t / 5) for t in range(6)}):
                bpy.context.scene.frame_set(f)
                bvh, V, F, pts = sample()
                for i, faces in covered.items():
                    for fi in faces:
                        vs = [V[k] for k in F[fi]]
                        n = (vs[1] - vs[0]).cross(vs[2] - vs[0]).normalized()
                        off = pts[i] - sum(vs, Vector()) / len(vs)
                        if off.dot(n) > 0.001 and (off - n * off.dot(n)).length < 0.02:
                            pokes.add(i)
                            need[fi] = max(need.get(fi, 0.0), off.dot(n))
            out[act.name] = len(pokes)
        rest()
        out["_covered"] = len(covered)
        return out, need

    def import_rig(base_glb, regions):
        """The base GLB's armature, its clips (NLA stripped) and the named skin meshes, added to the scene."""
        objs0, acts0 = set(bpy.data.objects), set(bpy.data.actions)
        bpy.ops.import_scene.gltf(filepath=base_glb)
        new = [o for o in bpy.data.objects if o not in objs0]
        arm = next(o for o in new if o.type == "ARMATURE")
        skins = [o for o in new if o.type == "MESH" and o.name.split(".")[0] in regions]
        assert len(skins) == len(regions), f"{regions} not all in {base_glb}"
        if arm.animation_data:
            for t in list(arm.animation_data.nla_tracks):
                arm.animation_data.nla_tracks.remove(t)
        acts = [a for a in bpy.data.actions if a not in acts0]
        assert acts, "base GLB carries no clips"
        return arm, skins, acts, new

    def clip_poke(base_glb, outfit_glb, regions):
        """Shown base skin the outfit covers at rest must stay under it in every base clip (#L141 zero poke-through);
        the outfit mesh rides the base armature, the rest poses being identical."""
        pilot.reset_scene()
        arm, skins, acts, _ = import_rig(base_glb, regions)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=outfit_glb)
        cloth = next(o for o in bpy.data.objects if o not in before and o.type == "MESH" and o.vertex_groups)
        for m in cloth.modifiers:
            if m.type == "ARMATURE":
                m.object = arm
        return poke_scan(arm, skins, cloth, acts)[0]

    def match_tone(face, body_skin, face_skin):
        """Scale the face skin texture so its median skin tone equals the body texture's (no pale mask face)."""
        import numpy as np
        imgs = {n: next(i for i in bpy.data.images if i.name.startswith("F00_") and n in i.name
                        and not i.name.endswith(("_nml", "_out"))) for n in (body_skin, face_skin)}
        px = {n: np.array(i.pixels[:], dtype=np.float32).reshape(-1, 4) for n, i in imgs.items()}
        med = {n: np.median(p[(p[:, 3] > 0.5) & (p[:, :3].sum(1) > 1.5), :3], axis=0) for n, p in px.items()}
        f = px[face_skin]
        f[:, :3] = np.clip(f[:, :3] * (med[body_skin] / med[face_skin]), 0, 1)
        imgs[face_skin].pixels[:] = f.ravel()
        imgs[face_skin].update()

    def retint(obj, lo, hi, image_pred=lambda name: True):
        """Luminance-preserving retint of obj's textures onto a lo..hi colour ramp."""
        import numpy as np
        lo, hi = np.array(lo), np.array(hi)
        done = set()
        for mat in obj.data.materials:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and n.image.name not in done and image_pred(n.image.name):
                    img = n.image
                    done.add(img.name)
                    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)
                    lum = px[:, :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
                    lum = (lum - lum.min()) / max(1e-6, lum.max() - lum.min())
                    px[:, :3] = lo + (hi - lo) * lum[:, None] ** 0.8
                    img.pixels[:] = px.ravel()
                    img.update()

    def preview(looks, out_png):
        """Per look [(glbs, hidden mesh names)]: 4 angles (front, 3/4, side, back) and 4 close-ups (face + fringe,
        collar 3/4, left wrist, boots), beside the canonical Linde Folk sheets and the outfit plates."""
        import numpy as np
        tiles = []
        for paths, hidden in looks:
            pilot.reset_scene()
            for p in paths:
                bpy.ops.import_scene.gltf(filepath=p)
            for o in list(bpy.data.objects):
                if o.type == "ARMATURE" and o.animation_data:
                    o.animation_data.action = None
                if o.type == "MESH" and o.name.split(".")[0] in hidden:
                    bpy.data.objects.remove(o, do_unlink=True)
            sc = bpy.context.scene
            sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
                e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
            sc.view_settings.view_transform = "Standard"
            sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
            sun.data.energy, sun.rotation_euler = 2.5, (math.radians(50), 0, math.radians(-30))
            sc.collection.objects.link(sun)
            sc.render.resolution_x, sc.render.resolution_y = 384, 640
            sc.world = bpy.data.worlds.new("w")
            sc.world.color = (0.75, 0.75, 0.75)
            cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
            sc.collection.objects.link(cam)
            sc.camera = cam
            cam.data.type, cam.data.ortho_scale = "ORTHO", 1.3
            rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and "LeftHand" in o.data.bones)
            at = lambda b: rig.matrix_world @ rig.data.bones[b].head_local
            hand, knee, head = at("LeftHand"), at("LeftLeg"), at("Head")
            shots = [(deg, (0, 0, 0.58), 1.3) for deg in (0, 35, 90, 180)] + [
                (0, (0, 0, head.z + 0.06), 0.34), (35, (0, 0, at("neck").z - 0.02), 0.40),
                (0, (hand.x, 0, hand.z), 0.30), (20, (0, 0, knee.z - 0.06), 0.50)]
            for deg, (cx, cy, cz), scale in shots:
                a = math.radians(deg)
                cam.data.ortho_scale = scale
                cam.location = (cx + 3 * math.sin(a), cy - 3 * math.cos(a), cz)
                cam.rotation_euler = (math.pi / 2, 0, a)
                sc.render.filepath = out_png + f".{len(tiles)}.png"
                bpy.ops.render.render(write_still=True)
                im = bpy.data.images.load(sc.render.filepath)
                tiles.append(np.array(im.pixels[:], dtype=np.float32).reshape(640, 384, 4))
                os.remove(sc.render.filepath)
        refs = []
        for ref in ("content/concept-art/images/character-race-lunar-glaze-singer.webp",
                    "content/concept-art/images/character-race-lineup-six-races.webp", *args.ref_plates):
            im = bpy.data.images.load(ref if os.path.isabs(ref) else os.path.join(REPO, ref))
            im.scale(int(im.size[0] * 640 / im.size[1]), 640)
            refs.append(np.array(im.pixels[:], dtype=np.float32).reshape(640, im.size[0], 4))
        sheet = np.concatenate([*refs, *tiles], axis=1)
        out = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=True)
        out.pixels[:] = sheet.ravel()
        out.filepath_raw, out.file_format = out_png, "PNG"
        out.save()

    ap = argparse.ArgumentParser(prog="build_elf_modular_hero.py")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--donors", default=DONORS)
    ap.add_argument("--master", default=os.path.join(FORGE, "rig-reference", "meshy-humanoid.bones.json"))
    ap.add_argument("--outfit-scout-glb", help="private Hearthbloom Scout I23D GLB (never committed)")
    ap.add_argument("--outfit-vanguard-glb", help="private Silvercrest Vanguard I23D GLB (never committed)")
    ap.add_argument("--ref-plates", nargs="*", default=[], help="outfit ref plates shown on the preview sheet")
    ap.add_argument("--preview-dir")
    ap.add_argument("--no-stamp", action="store_true")
    ap.add_argument("--sync-release-cache", action="store_true")
    args = ap.parse_args(argv)
    assert bpy.app.version[:2] >= (4, 5), f"needs Blender 4.5 LTS, got {bpy.app.version_string}"
    outfits = bool(args.outfit_scout_glb or args.outfit_vanguard_glb)
    assert not outfits or (args.outfit_scout_glb and args.outfit_vanguard_glb), "pass both outfit GLBs or neither"
    with open(args.master) as fh:
        master = json.load(fh)
    os.makedirs(args.out_dir, exist_ok=True)
    report = {}
    report["char_elf_f_base"], table = build_base(master, args.out_dir)
    report["hair_elf_long_wave"] = build_hair(master, table, args.out_dir)
    names = ["char_elf_f_base", "hair_elf_long_wave"]
    staged = {n: os.path.join(args.out_dir, n + ".staged.glb") for n in BUDGET}
    if outfits:
        scout, vanguard = list(OUTFITS)
        report[scout], _ = build_outfit(scout, args.outfit_scout_glb, master, table, staged[names[0]], args.out_dir)
        report[vanguard], vp = build_outfit(vanguard, args.outfit_vanguard_glb, master, table, staged[names[0]],
                                            args.out_dir)
        report["acc_elf_silvercrest_capelet"] = build_capelet(master, table, vp, args.out_dir)
        names += [scout, vanguard, "acc_elf_silvercrest_capelet"]
    base_rest = rest_pose(staged["char_elf_f_base"])
    for n in names[1:]:
        mm, deg, shared = rest_parity(rest_pose(staged[n]), base_rest)
        assert mm <= 1.0 and deg <= 0.1, f"{n} rest pose off the base: {mm:.3f} mm / {deg:.4f} deg on {shared}"
        report[n]["rest_parity"] = {"max_pos_mm": round(mm, 4), "max_rot_deg": round(deg, 5), "joints": len(shared)}
    if outfits:
        for n, regions in ((scout, ("BodyLegsMesh", "BodyArmsMesh")), (vanguard, ("BodyHandsMesh",))):
            report[n]["clip_poke"] = clip_poke(staged["char_elf_f_base"], staged[n], regions)
    face = report["char_elf_f_base"]["meshes"]["FaceMesh"]
    body = report["char_elf_f_base"]["tris"] - face
    assert face <= FACE_TRIS and body <= BODY_TRIS, f"base split face {face} / body {body} over budget"
    if not args.no_stamp:
        sha = hashlib.sha256(open(__file__, "rb").read()).hexdigest()
        for n in names:
            subprocess.run(["node", os.path.join(FORGE, "stamp.mjs"), staged[n], "--blender",
                            bpy.app.version_string.split()[0], "--blend-sha", sha], check=True)
    glbs = {n: os.path.join(args.out_dir, n + ".glb") for n in names}
    for n in names:
        os.replace(staged[n], glbs[n])
    published = list(glbs.values())
    if outfits:
        for alias, src in LEGACY_ALIAS.items():
            published.append(os.path.join(args.out_dir, alias + ".glb"))
            shutil.copy2(glbs[src], published[-1])
    with open(os.path.join(args.out_dir, "elf_f_pilot.slots.json"), "w") as fh:
        json.dump(slots_doc([BASE_DONOR, HAIR_DONOR], outfits=outfits), fh, indent=2)
    if args.preview_dir:
        os.makedirs(args.preview_dir, exist_ok=True)
        bh = [glbs["char_elf_f_base"], glbs["hair_elf_long_wave"]]
        hide = {k: {f"Body{r.capitalize()}Mesh" for r in v} for k, v in OUTFITS.items()}
        looks = [(bh, set())] if not outfits else [
            (bh + [glbs[scout]], hide[scout]),
            (bh + [glbs[vanguard], glbs["acc_elf_silvercrest_capelet"]], hide[vanguard])]
        preview(looks, os.path.join(args.preview_dir, "elf_hero_sheet.png"))
    with open(os.path.join(args.out_dir, "elf_hero_report.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    if args.sync_release_cache:
        dst = os.path.join(os.path.dirname(REPO), "_release", "game-client", "studio-cache")
        assert os.path.isdir(dst), f"no _release studio-cache at {dst}"
        for f in [*published, *(os.path.join(args.out_dir, n) for n in ("elf_f_pilot.slots.json", "elf_hero_report.json"))]:
            shutil.copy2(f, dst)
        report["synced_to"] = os.path.realpath(dst)
    print("ELF_HERO_REPORT " + json.dumps(report))


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def main():
    if "--check-license" in sys.argv:
        i = sys.argv.index("--check-license") + 1
        path = sys.argv[i] if i < len(sys.argv) else ""
        try:
            check_license(path)
        except (LicenseError, OSError, ValueError) as err:
            print(f"LICENSE_REFUSED {err}", file=sys.stderr)
            sys.exit(2)
        print(f"LICENSE_OK {os.path.basename(path)}")
        return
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
