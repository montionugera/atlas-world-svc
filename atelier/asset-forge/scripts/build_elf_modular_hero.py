"""F-386 hero female elf modular builder: $0 VRoid CC0 donors -> modular GLBs on the meshy-humanoid master rig.

Supersedes the procedural F-379 pilot geometry (build_elf_modular_pilot.py keeps the shared clip table and export).
  char_elf_f_base.glb      HairSample_Female.vrm face + body: pointed elf ears, 5 eye morphs, 5 Body*Mesh regions,
                           24 master joints + handslots, A-pose rest, 5 clips
  hair_elf_long_wave.glb   Sendagaya_Shino.vrm long hair, platinum retint, Head + 4 sec_hair chains x 3
  elf_f_pilot.slots.json   slot sidecar for ModularAvatarAssembler / intake.mjs checkSlotMeta

Every donor passes a license firewall first (VRM 0.x, licenseName CC0, commercialUssageName Allow); anything else
exits 2 before Blender touches it. Outfits are not built here: Wave 3A-1 halted them for Wave 3A-2 ref plates.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_elf_modular_hero.py -- \
      --out-dir game-client/studio-cache [--preview-dir DIR] [--sync-release-cache]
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

HERE = os.path.dirname(os.path.abspath(__file__))
FORGE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(FORGE))
DONORS = os.path.expanduser("~/asset-studio-private/atlas-3d-plan/vroid_bases")
BASE_DONOR, HAIR_DONOR = "HairSample_Female.vrm", "Sendagaya_Shino.vrm"
BODY_TOP_M = 1.10  # head top without hair; hair adds ~3 cm (pipelineCharacter heightRange 0.90-1.20)
ARM_DOWN_DEG = 40.0  # A-pose rest, same arm angle as the F-379 pilot clip table
BUDGET = {"char_elf_f_base": (5500, 1_100_000), "hair_elf_long_wave": (3500, 600_000)}
FACE_TRIS, BODY_TRIS = 2200, 3300
MAX_TEX = 1024
EXPRESSIONS = {"eye_blink": ("Blink", 12), "eye_happy": ("Joy", 2), "eye_angry": ("Angry", 0),
               "eye_surprised": ("Surprised", 4), "eye_sorrow": ("Sorrow", 3)}
REGIONS = {"BodyTorsoMesh": ("Hips", "Spine02", "Spine01", "Spine", "LeftShoulder", "RightShoulder"),
           "BodyArmsMesh": ("LeftArm", "LeftForeArm", "RightArm", "RightForeArm"),
           "BodyHandsMesh": ("LeftHand", "RightHand"),
           "BodyLegsMesh": ("LeftUpLeg", "LeftLeg", "RightUpLeg", "RightLeg"),
           "BodyFeetMesh": ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase")}
HEAD_BONES = ("Head", "neck")
VRM_TO_CANONICAL = {
    "J_Bip_C_Hips": "Hips", "J_Bip_C_Spine": "Spine02", "J_Bip_C_Chest": "Spine01", "J_Bip_C_UpperChest": "Spine",
    "J_Bip_C_Neck": "neck", "J_Bip_C_Head": "Head",
    **{f"J_Bip_{s}_{v}": f"{side}{c}" for s, side in (("L", "Left"), ("R", "Right")) for v, c in (
        ("Shoulder", "Shoulder"), ("UpperArm", "Arm"), ("LowerArm", "ForeArm"), ("Hand", "Hand"),
        ("UpperLeg", "UpLeg"), ("LowerLeg", "Leg"), ("Foot", "Foot"), ("ToeBase", "ToeBase"))},
}
RIGHTS = "CC0 (VRoid Studio sample models {donors}); F-386 build_elf_modular_hero.py"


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


def slots_doc(donors):
    rights = RIGHTS.format(donors=", ".join(donors))
    return {"base": "res://studio-cache/char_elf_f_base.glb", "slots": {
        "hair_elf_long_wave": {"kind": "hairPart", "scene": "res://studio-cache/hair_elf_long_wave.glb",
                               "slot": {"slot": "hair", "attachBone": "Head", "rights": rights}}}}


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

    def decimate(obj, target):
        have = tris([obj])
        if have <= target:
            return
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type, mod.use_collapse_triangulate, mod.use_symmetry = "COLLAPSE", True, True
        bpy.context.view_layer.objects.active = obj
        for _ in range(6):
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

    def decimate_with_keys(obj, target, keep_pred):
        """Edit-mode collapse on the faces keep_pred rejects (shape keys survive edit-mode decimation)."""
        have = tris([obj])
        if have <= target:
            return
        fixed = set(faces_by_material(obj, keep_pred))
        free = sum(len(p.vertices) - 2 for p in obj.data.polygons if p.index not in fixed)
        ratio = max(0.05, 1 - (have - target) / max(1, free))
        bpy.context.view_layer.objects.active = obj
        for _ in range(4):
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="DESELECT")
            bpy.ops.object.mode_set(mode="OBJECT")
            fixed = set(faces_by_material(obj, keep_pred))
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
        retint(face, (0.02, 0.16, 0.08), (0.62, 0.92, 0.66), lambda n: "EyeIris" in n)  # concept green eyes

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
        head_idx = [p.index for p in body.data.polygons if dominant_bone(body, p) in HEAD_BONES]
        head_skin = split_faces(body, head_idx, "HeadSkin")
        snap = normal_snapshot(body)
        decimate(body, BODY_TRIS)
        transfer_normals(body, snap)
        regions = []
        owner = {b: r for r, bones in REGIONS.items() for b in bones}
        buckets = {r: [] for r in REGIONS}
        for p in body.data.polygons:
            buckets[owner[dominant_bone(body, p)]].append(p.index)
        for r in list(REGIONS)[:-1]:
            regions.append(split_faces(body, buckets[r], r))
            buckets = {k: [] for k in REGIONS}
            for p in body.data.polygons:
                buckets[owner[dominant_bone(body, p)]].append(p.index)
        body.name = body.data.name = list(REGIONS)[-1]
        regions.append(body)
        bpy.ops.object.select_all(action="DESELECT")
        head_skin.select_set(True)
        face.select_set(True)
        bpy.context.view_layer.objects.active = face
        bpy.ops.object.join()
        face.name = face.data.name = "FaceMesh"
        snap = normal_snapshot(face)
        decimate_with_keys(face, FACE_TRIS, lambda n: "SKIN" not in n and "FaceMouth" not in n)
        transfer_normals(face, {m: v for m, v in snap.items() if "SKIN" in m or "FaceMouth" in m})
        objs = [face, *regions]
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
            d = Vector((s * 0.050 * t, 0.075 * t, 0.042 * t ** 1.4)) * scale  # long, swept back (race-elf.png)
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
        bangs = split_faces(hair, [p.index for p in hair.data.polygons
                                   if p.center.y < head.y - 0.03 and p.center.z > head.z + 0.035], "Bangs")
        budget = BUDGET["hair_elf_long_wave"][0] - 20
        decimate(bangs, min(tris([bangs]), int(budget * 0.32)))  # the fringe frames the face: keep its card tips
        decimate(hair, budget - tris([bangs]))
        bpy.ops.object.select_all(action="DESELECT")
        bangs.select_set(True)
        hair.select_set(True)
        bpy.context.view_layer.objects.active = hair
        bpy.ops.object.join()
        transfer_normals(hair, snap)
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
        retint(hair, (0.66, 0.60, 0.48), (0.97, 0.94, 0.83))  # race-elf.png pale gold, warm-grey shadow
        for img in bpy.data.images:
            if "HairBack" in img.name and max(img.size) > 512:  # soft scalp-cap gradient; 512 px keeps the byte cap
                img.scale(512, 512)
        prepare_images([hair], alpha_modes(hair_doc))
        limit4([hair])
        pilot.check_influences([hair])
        return finish("hair_elf_long_wave", new, [hair], out_dir, animations=False)

    def hair_chains(hair, table):
        """4 chains (left/right x front/back), 4 points each, following the hair mass below the ears."""
        head = table["Head"][0]
        out = {}
        for s, side in ((1, "l"), (-1, "r")):
            for part in ("f", "b"):
                pick = [v.co for v in hair.data.vertices if v.co.x * s > 0.01 and v.co.z < head.z + 0.02
                        and ((v.co.y < head.y - 0.02) if part == "f" else (v.co.y >= head.y - 0.02))]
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

    def preview(paths, out_png):
        """4-angle workbench sheet (front, 3/4, side, back) of the assembled GLBs beside the concept plates."""
        import numpy as np
        pilot.reset_scene()
        for p in paths:
            bpy.ops.import_scene.gltf(filepath=p)
        for o in bpy.data.objects:
            if o.type == "ARMATURE" and o.animation_data:
                o.animation_data.action = None
        sc = bpy.context.scene
        sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
            e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
        sc.view_settings.view_transform = "Standard"
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy, sun.rotation_euler = 2.5, (math.radians(50), 0, math.radians(-30))
        sc.collection.objects.link(sun)
        sc.render.resolution_x, sc.render.resolution_y = 384, 640
        sc.render.film_transparent = False
        sc.world = bpy.data.worlds.new("w")
        sc.world.color = (0.75, 0.75, 0.75)
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        sc.collection.objects.link(cam)
        sc.camera = cam
        cam.data.type, cam.data.ortho_scale = "ORTHO", 1.3
        tiles = []
        head_z = BODY_TOP_M * 0.89
        views = [(0, 0.58, 1.3), (35, 0.58, 1.3), (90, 0.58, 1.3), (180, 0.58, 1.3), (0, head_z, 0.36), (70, head_z, 0.36)]
        for i, (deg, z, ortho) in enumerate(views):
            a = math.radians(deg)
            cam.location = (3 * math.sin(a), -3 * math.cos(a), z)
            cam.rotation_euler = (math.pi / 2, 0, a)
            cam.data.ortho_scale = ortho
            sc.render.filepath = out_png + f".{i}.png"
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(sc.render.filepath)
            tiles.append(np.array(im.pixels[:], dtype=np.float32).reshape(640, 384, 4))
        refs = []
        for ref in ("game-client/assets/art/concept/race-elf.png", "game-client/assets/art/classes/elf-swordsman.png"):
            im = bpy.data.images.load(os.path.join(REPO, ref))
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
    ap.add_argument("--preview-dir")
    ap.add_argument("--no-stamp", action="store_true")
    ap.add_argument("--sync-release-cache", action="store_true")
    args = ap.parse_args(argv)
    assert bpy.app.version[:2] >= (4, 5), f"needs Blender 4.5 LTS, got {bpy.app.version_string}"
    with open(args.master) as fh:
        master = json.load(fh)
    os.makedirs(args.out_dir, exist_ok=True)
    report = {}
    report["char_elf_f_base"], table = build_base(master, args.out_dir)
    report["hair_elf_long_wave"] = build_hair(master, table, args.out_dir)
    staged = {n: os.path.join(args.out_dir, n + ".staged.glb") for n in BUDGET}
    base_rest = rest_pose(staged["char_elf_f_base"])
    mm, deg, shared = rest_parity(rest_pose(staged["hair_elf_long_wave"]), base_rest)
    assert mm <= 1.0 and deg <= 0.1, f"hair rest pose off the base: {mm:.3f} mm / {deg:.4f} deg on {shared}"
    report["hair_elf_long_wave"]["rest_parity"] = {"max_pos_mm": round(mm, 4), "max_rot_deg": round(deg, 5),
                                                   "joints": shared}
    face = report["char_elf_f_base"]["meshes"]["FaceMesh"]
    body = report["char_elf_f_base"]["tris"] - face
    assert face <= FACE_TRIS and body <= BODY_TRIS, f"base split face {face} / body {body} over budget"
    if not args.no_stamp:
        sha = hashlib.sha256(open(__file__, "rb").read()).hexdigest()
        for g in staged.values():
            subprocess.run(["node", os.path.join(FORGE, "stamp.mjs"), g, "--blender", bpy.app.version_string.split()[0],
                            "--blend-sha", sha], check=True)
    glbs = [os.path.join(args.out_dir, n + ".glb") for n in BUDGET]
    for n, g in zip(BUDGET, glbs):
        os.replace(staged[n], g)
    with open(os.path.join(args.out_dir, "elf_f_pilot.slots.json"), "w") as fh:
        json.dump(slots_doc([BASE_DONOR, HAIR_DONOR]), fh, indent=2)
    if args.preview_dir:
        os.makedirs(args.preview_dir, exist_ok=True)
        preview(glbs, os.path.join(args.preview_dir, "elf_hero_sheet.png"))
    if args.sync_release_cache:
        dst = os.path.join(os.path.dirname(REPO), "_release", "game-client", "studio-cache")
        assert os.path.isdir(dst), f"no _release studio-cache at {dst}"
        for f in [*glbs, os.path.join(args.out_dir, "elf_f_pilot.slots.json")]:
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
