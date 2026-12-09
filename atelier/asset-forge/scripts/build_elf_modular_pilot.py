"""F-379 character pipeline v2 W2A: female elf modular pilot GLBs.

Builds four GLBs from code only (no donor meshes, no paid generation) on the
meshy-humanoid 24-joint master rig:
  char_elf_f_base.glb               master skeleton + handslots, 5 clips, FaceMesh (5 eye morphs), 5 Body*Mesh regions
  hair_elf_long_wave.glb            own skeleton: Head + 4 sec_hair_* chains x 3 (mounted on Head at runtime)
  outfit_elf_hearthbloom_scout.glb  24 master joints, 0 clips
  outfit_elf_cala_knight.glb        24 master joints, 0 clips (capelet rigid on master joints: no sec_cape_*,
                                    because ModularAvatarAssembler.RebindSkin fails closed on non-master binds)

Every export rebuilds the armature from one joint table, so the master rest pose is identical across files.

  blender -b --factory-startup --python atelier/asset-forge/scripts/build_elf_modular_pilot.py -- \
      --out-dir game-client/studio-cache
"""

import argparse
import json
import math
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts", "lib"))
from scale_anchor import get_race_height_m  # noqa: E402

import bpy
from mathutils import Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT_TOP_WITH_HAIR_M = 1.20 / 1.05  # measured: at scale 1.05 the elf woman topped out at 1.20 m with hair
S = get_race_height_m("lunar") / UNIT_TOP_WITH_HAIR_M  # uniform build scale to the lunar race height
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
BUDGET = {
    "char_elf_f_base": (5500, 1_100_000),
    "hair_elf_long_wave": (3500, 600_000),
    "outfit_elf_hearthbloom_scout": (6000, 1_200_000),
    "outfit_elf_cala_knight": (6000, 1_200_000),
}
COMBINED_TRIS, COMBINED_BYTES = 15000, 2_936_012
SIDES = (("Left", 1), ("Right", -1))
ARM_DIR = {s: Vector((0.766 * s, 0, -0.643)) for _, s in SIDES}


def v(*c):
    return Vector(c) * S


# ---------------------------------------------------------------- skeleton

def joint_table():
    """Unscaled (head, tail) per master joint, Blender Z-up, character faces -Y, left = +X."""
    j = {
        "Hips": ((0, 0, 0.55), (0, 0, 0.60)),
        "Spine02": ((0, 0, 0.60), (0, 0, 0.665)),
        "Spine01": ((0, 0, 0.665), (0, 0, 0.725)),
        "Spine": ((0, 0, 0.725), (0, 0, 0.79)),
        "neck": ((0, 0, 0.79), (0, 0, 0.835)),
        "Head": ((0, 0, 0.835), (0, 0, 0.98)),
        "head_end": ((0, 0, 1.07), (0, 0, 1.10)),
        "headfront": ((0, -0.10, 0.94), (0, -0.13, 0.94)),
    }
    for side, s in SIDES:
        d = ARM_DIR[s]
        a0 = Vector((0.085 * s, 0, 0.765))
        a1, a2 = a0 + d * 0.155, a0 + d * 0.295
        j[side + "Shoulder"] = ((0.025 * s, 0, 0.77), tuple(a0))
        j[side + "Arm"] = (tuple(a0), tuple(a1))
        j[side + "ForeArm"] = (tuple(a1), tuple(a2))
        j[side + "Hand"] = (tuple(a2), tuple(a2 + d * 0.065))
        j[side + "UpLeg"] = ((0.065 * s, 0, 0.53), (0.065 * s, 0.005, 0.29))
        j[side + "Leg"] = ((0.065 * s, 0.005, 0.29), (0.065 * s, 0.015, 0.065))
        j[side + "Foot"] = ((0.065 * s, 0.015, 0.065), (0.065 * s, -0.055, 0.018))
        j[side + "ToeBase"] = ((0.065 * s, -0.055, 0.018), (0.065 * s, -0.10, 0.018))
    return j


def hand_tip(s):
    return Vector(joint_table()[("Left" if s > 0 else "Right") + "Hand"][1])


BASE_EXTRAS = {  # fixedExtras contract: handslot.r under prop_weapon_r under RightHand
    "prop_weapon_r": ("RightHand", hand_tip(-1), hand_tip(-1) + Vector((0, -0.04, 0))),
    "handslot.r": ("prop_weapon_r", hand_tip(-1), hand_tip(-1) + Vector((0, -0.03, 0))),
    "prop_shield_l": ("LeftHand", hand_tip(1), hand_tip(1) + Vector((0, -0.04, 0))),
    "handslot.l": ("prop_shield_l", hand_tip(1), hand_tip(1) + Vector((0, -0.03, 0))),
}


def hair_chain_points():
    pts = {}
    for s, side in ((1, "l"), (-1, "r")):
        pts[f"sec_hair_{side}b0"] = [(0.05 * s, 0.10, 0.92), (0.055 * s, 0.13, 0.80), (0.06 * s, 0.135, 0.68), (0.06 * s, 0.125, 0.57)]
        pts[f"sec_hair_{side}f0"] = [(0.10 * s, -0.035, 0.98), (0.108 * s, -0.04, 0.88), (0.085 * s, -0.08, 0.78), (0.075 * s, -0.095, 0.68)]
    return pts


def hair_extras():
    out = {}
    for chain, p in hair_chain_points().items():
        for k in (1, 2, 3):
            out[f"{chain}_{k}"] = ("Head" if k == 1 else f"{chain}_{k - 1}", Vector(p[k - 1]), Vector(p[k]))
    return out


def build_armature(master, joints, extras):
    """joints: master names to include (all, or just Head for hair); extras: name -> (parent, head, tail)."""
    table = joint_table()
    arm = bpy.data.armatures.new("Armature")
    obj = bpy.data.objects.new("Armature", arm)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    for name in joints:
        b = arm.edit_bones.new(name)
        b.head, b.tail = v(*table[name][0]), v(*table[name][1])
        b.roll = 0.0
    for name, (_, h, t) in extras.items():
        b = arm.edit_bones.new(name)
        b.head, b.tail = Vector(h) * S, Vector(t) * S
        b.roll = 0.0
    for name in joints:
        parent = master["parents"].get(name)
        if parent and parent in arm.edit_bones:
            arm.edit_bones[name].parent = arm.edit_bones[parent]
    for name, (parent, _, _) in extras.items():
        arm.edit_bones[name].parent = arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def bone_segments(arm_obj):
    return {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm_obj.data.bones}


# ---------------------------------------------------------------- geometry

def frame(t, ref):
    u = ref.cross(t)
    if u.length < 1e-6:
        u = X.cross(t)
    u.normalize()
    return u, t.cross(u).normalized()


def loft(sections, seg, cap0=True, cap1=True, ref=Y, skip=None):
    """sections: [(center xyz, rx, ry)] unscaled; r == 0 makes an apex. skip(i, k, face_mid, angle) drops a quad;
    angle is in the section frame (u = ref x t), so its X sign flips when sections run downward."""
    cs = [Vector(c) * S for c, _, _ in sections]
    verts, faces, rings = [], [], []
    for i, (c, rx, ry) in enumerate(sections):
        t = (cs[min(i + 1, len(cs) - 1)] - cs[max(i - 1, 0)]).normalized()
        if rx == 0 and ry == 0:
            rings.append([len(verts)])
            verts.append(cs[i])
            continue
        u, w = frame(t, ref)
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg + math.pi / seg
            ring.append(len(verts))
            verts.append(cs[i] + u * (rx * S * math.cos(a)) + w * (ry * S * math.sin(a)))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(seg):
            k1 = (k + 1) % seg
            quad = {r0[k if len(r0) > 1 else 0], r0[k1 if len(r0) > 1 else 0], r1[k if len(r1) > 1 else 0], r1[k1 if len(r1) > 1 else 0]}
            mid = sum((verts[q] for q in quad), Vector()) / len(quad)
            if skip and skip(i, k, mid / S, 2 * math.pi * (k + 1) / seg):
                continue
            if len(r0) == 1:
                faces.append((r0[0], r1[k1], r1[k]))
            elif len(r1) == 1:
                faces.append((r0[k], r0[k1], r1[0]))
            else:
                faces.append((r0[k], r0[k1], r1[k1], r1[k]))
    if cap0 and len(rings[0]) > 1:
        faces.append(tuple(reversed(rings[0])))
    if cap1 and len(rings[-1]) > 1:
        faces.append(tuple(rings[-1]))
    return verts, faces


def ellipsoid(c, rx, ry, rz, seg=12, rings=8, skip=None):
    c = Vector(c)
    secs = []
    for j in range(rings + 1):
        p = math.pi * j / rings
        f = 0.0 if j in (0, rings) else math.sin(p)
        secs.append((tuple(c + Vector((0, 0, -rz * math.cos(p)))), rx * f, ry * f))
    return loft(secs, seg, ref=Y, skip=skip)


def box(c, sx, sy, sz):
    c = Vector(c) * S
    h = Vector((sx, sy, sz)) * (S / 2)
    verts = [c + Vector((h.x * a, h.y * b, h.z * e)) for a in (-1, 1) for b in (-1, 1) for e in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return verts, faces


HEAD_C, HEAD_R = Vector((0, 0, 0.955)), Vector((0.105, 0.098, 0.112))


def face_decal(cx, cz, rx, rz, offset, seg=12):
    """Disk lying on the front of the head ellipsoid, pushed out by offset (unscaled)."""
    def on_head(x, z):
        q = 1 - (x / HEAD_R.x) ** 2 - ((z - HEAD_C.z) / HEAD_R.z) ** 2
        return Vector((x, -HEAD_R.y * math.sqrt(max(q, 0.02)) - offset, z)) * S
    verts = [on_head(cx, cz)] + [on_head(cx + rx * math.cos(a), cz + rz * math.sin(a))
                                 for a in (2 * math.pi * k / seg for k in range(seg))]
    return verts, [(0, 1 + k, 1 + (k + 1) % seg) for k in range(seg)]


# ---------------------------------------------------------------- mesh assembly + skinning

class Part:
    def __init__(self, name):
        self.name, self.v, self.f, self.fm, self.mats, self.spans, self.decal_faces = name, [], [], [], [], [], []

    def add(self, geo, mat, bones, tag=None, decal=False):
        verts, faces = geo
        o = len(self.v)
        self.decal_faces += range(len(self.f), len(self.f) + len(faces)) if decal else []
        self.v += verts
        self.f += [tuple(i + o for i in f) for f in faces]
        if mat not in self.mats:
            self.mats.append(mat)
        self.fm += [self.mats.index(mat)] * len(faces)
        self.spans.append((o, len(self.v), bones, tag))
        return o, len(self.v)


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (a + ab * t - p).length


def weights_for(p, bones, segs):
    if callable(bones):
        w = bones(p / S)
    else:
        raw = sorted(((1.0 / (seg_dist(p, *segs[b]) + 0.004) ** 4, b) for b in bones), reverse=True)[:3]
        w = {b: x for x, b in raw}
    total = sum(w.values())
    w = {b: x / total for b, x in w.items() if x / total >= 0.04}
    total = sum(w.values())
    out = sorted(((x / total, b) for b, x in w.items()), reverse=True)[:4]
    assert out, f"vertex {tuple(p)} got no weights"
    return out


def make_object(part, arm_obj, materials, shape_keys=None):
    me = bpy.data.meshes.new(part.name)
    me.from_pydata([tuple(p) for p in part.v], [], part.f)
    for m in part.mats:
        me.materials.append(materials[m])
    for poly, mi in zip(me.polygons, part.fm):
        poly.material_index = mi
        poly.use_smooth = True
    me.validate()
    obj = bpy.data.objects.new(part.name, me)
    bpy.context.scene.collection.objects.link(obj)
    _recalc_normals(obj, set(part.decal_faces))
    obj.parent = arm_obj
    obj.modifiers.new("Armature", "ARMATURE").object = arm_obj
    segs = bone_segments(arm_obj)
    groups = {}
    for start, end, bones, _ in part.spans:
        for i in range(start, end):
            for w, b in weights_for(me.vertices[i].co, bones, segs):
                if b not in groups:
                    groups[b] = obj.vertex_groups.new(name=b)
                groups[b].add([i], w, "REPLACE")
    if shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
        for name, fn in shape_keys:
            key = obj.shape_key_add(name=name, from_mix=False)
            for start, end, _, tag in part.spans:
                if tag:
                    for i in range(start, end):
                        key.data[i].co = fn(tag, key.data[i].co / S) * S
    return obj


def _recalc_normals(obj, keep):
    """Recalc closed shells; decal faces keep their authored winding and must face the front (-Y)."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.index not in keep])
    bm.to_mesh(obj.data)
    bm.free()
    for i in keep:
        assert obj.data.polygons[i].normal.y < 0, f"{obj.name} decal face {i} faces backwards"



PALETTE = {  # name: (hex, metallic, roughness, double_sided)
    "skin": ("f3d9c8", 0, 0.75, False),
    "base_bodysuit": ("e6dac3", 0, 0.85, False),
    "base_slipper": ("8a6a4a", 0, 0.8, False),
    "eye_white": ("fbfbf7", 0, 0.5, False),
    "eye_iris": ("3e9a62", 0, 0.4, False),
    "eye_pupil": ("1c3a2a", 0, 0.4, False),
    "eye_highlight": ("ffffff", 0, 0.3, False),
    "brow": ("a89a70", 0, 0.8, False),
    "hair": ("dcd2ad", 0, 0.6, True),
    "tunic_emerald": ("1f6b4a", 0, 0.8, True),
    "cream_linen": ("efe3c6", 0, 0.85, True),
    "leather_brown": ("6b4529", 0, 0.7, True),
    "leather_dark": ("3e2a1c", 0, 0.7, False),
    "shorts_umber": ("5a3f2b", 0, 0.85, True),
    "brass_gold": ("c9a54a", 0.8, 0.35, False),
    "navy_slate": ("34425a", 0, 0.75, True),
    "trouser_navy": ("2a3446", 0, 0.8, True),
    "steel_slate": ("8d98a6", 0.75, 0.35, True),
    "ivory_cape": ("efe6cf", 0, 0.8, True),
}


def make_materials():
    out = {}
    for name, (hx, metal, rough, double) in PALETTE.items():
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes["Principled BSDF"]
        rgb = [int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        bsdf.inputs["Base Color"].default_value = [c ** 2.2 for c in rgb] + [1.0]
        bsdf.inputs["Metallic"].default_value = metal
        bsdf.inputs["Roughness"].default_value = rough
        m.use_backface_culling = not double
        out[name] = m
    return out


def L(s, name):
    return ("Left" if s > 0 else "Right") + name


# ---------------------------------------------------------------- base body

def leg_sections(s, grow=0.0, top=0.53, bottom=0.07):
    rows = [(0.56, -0.002, 0.046, 0.048), (0.53, 0.000, 0.050, 0.051), (0.42, 0.003, 0.044, 0.046), (0.30, 0.005, 0.034, 0.036),
            (0.22, 0.008, 0.033, 0.034), (0.09, 0.013, 0.024, 0.025), (0.07, 0.015, 0.023, 0.024)]
    out, prev = [], None
    for z, y, rx, ry in rows:
        if prev and prev[0] > top > z:
            f = (prev[0] - top) / (prev[0] - z)
            out.append(((0.066 * s, prev[1] + (y - prev[1]) * f, top), prev[2] + (rx - prev[2]) * f + grow, prev[3] + (ry - prev[3]) * f + grow))
        if bottom <= z <= top:
            out.append(((0.066 * s, y, z), rx + grow, ry + grow))
        if prev and prev[0] > bottom > z:
            f = (prev[0] - bottom) / (prev[0] - z)
            out.append(((0.066 * s, prev[1] + (y - prev[1]) * f, bottom), prev[2] + (rx - prev[2]) * f + grow, prev[3] + (ry - prev[3]) * f + grow))
        prev = (z, y, rx, ry)
    return out


def foot_sections(s, grow=0.0, length=1.0):
    x = 0.066 * s
    rows = [(0.05, 0.020, 0.022), (0.035, 0.027, 0.033), (0.0, 0.030, 0.035), (-0.05, 0.030, 0.027), (-0.09 * length, 0.025, 0.019)]
    secs = [((x, y, ry + grow), rx + grow, ry + grow) for y, rx, ry in rows]
    secs.append(((x, -0.11 * length - grow, 0.017 + grow), 0, 0))
    return secs


def arm_sections(s, grow=0.0, start=-0.02, end=0.295):
    a0, d = Vector(joint_table()[L(s, "Arm")][0]), ARM_DIR[s]
    rows = [(-0.02, 0.031), (0.07, 0.029), (0.155, 0.025), (0.23, 0.023), (0.295, 0.019)]
    return [(tuple(a0 + d * t), r + grow, r + grow) for t, r in rows if start - 1e-9 <= t <= end + 1e-9]


TORSO_BONES = ["Hips", "Spine02", "Spine01", "Spine", "neck", "LeftShoulder", "RightShoulder", "LeftUpLeg", "RightUpLeg"]


def torso_rows(grow):
    rows = [(0.45, 0.0, 0.0), (0.468, 0.062, 0.05), (0.50, 0.086, 0.066), (0.53, 0.089, 0.066), (0.58, 0.083, 0.062), (0.63, 0.068, 0.054),
            (0.69, 0.078, 0.060), (0.73, 0.082, 0.062), (0.765, 0.075, 0.055), (0.79, 0.045, 0.042)]
    return [((0, 0, z), rx + grow, ry + grow) for z, rx, ry in rows]


def build_base(arm_obj, mats):
    objs = []
    torso = Part("BodyTorsoMesh")
    torso.add(loft(torso_rows(0.0), 14), "base_bodysuit", TORSO_BONES)
    arms, hands, legs, feet = Part("BodyArmsMesh"), Part("BodyHandsMesh"), Part("BodyLegsMesh"), Part("BodyFeetMesh")
    for _, s in SIDES:
        arms.add(loft(arm_sections(s), 10), "skin", [L(s, "Shoulder"), L(s, "Arm"), L(s, "ForeArm")])
        a2, d = Vector(joint_table()[L(s, "Hand")][0]), ARM_DIR[s]
        hands.add(loft([(tuple(a2 - d * 0.012), 0.017, 0.019), (tuple(a2 + d * 0.02), 0.021, 0.027),
                        (tuple(a2 + d * 0.05), 0.02, 0.026), (tuple(a2 + d * 0.072), 0.014, 0.018), (tuple(a2 + d * 0.085), 0, 0)], 10), "skin", [L(s, "Hand")])
        tb = a2 + d * 0.02
        hands.add(loft([(tuple(tb), 0.011, 0.011), (tuple(tb + d * 0.015 + Vector((0, -0.026, 0))), 0.009, 0.009),
                        (tuple(tb + d * 0.022 + Vector((0, -0.038, 0))), 0, 0)], 6), "skin", [L(s, "Hand")])
        legs.add(loft(leg_sections(s, top=0.56), 12), "skin", ["Hips", L(s, "UpLeg"), L(s, "Leg"), L(s, "Foot")])
        feet.add(loft(foot_sections(s), 10, ref=Z), "base_slipper", [L(s, "Foot"), L(s, "ToeBase")])
    face = build_face()
    for part in (torso, arms, legs, hands, feet):
        objs.append(make_object(part, arm_obj, mats))
    objs.append(make_object(face, arm_obj, mats, shape_keys=EYE_MORPHS))
    return objs


EYE_C = {s: (0.043 * s, 0.935) for _, s in SIDES}
EYE_RX, EYE_RZ = 0.022, 0.027


def build_face():
    face = Part("FaceMesh")
    face.add(ellipsoid(tuple(HEAD_C), *HEAD_R, seg=16, rings=10), "skin", ["Head"])
    face.add(loft([((0, 0.005, 0.775), 0.032, 0.030), ((0, 0.005, 0.86), 0.030, 0.028)], 10), "skin", ["Spine", "neck", "Head"])
    for _, s in SIDES:
        face.add(loft([((0.088 * s, 0.015, 0.93), 0.018, 0.008), ((0.145 * s, 0.05, 0.955), 0.013, 0.006),
                       ((0.19 * s, 0.085, 0.99), 0, 0)], 6), "skin", ["Head"])
        cx, cz = EYE_C[s]
        tag = ("eye", s)
        face.add(face_decal(cx, cz, EYE_RX, EYE_RZ, 0.0015), "eye_white", ["Head"], tag, decal=True)
        face.add(face_decal(cx + 0.002 * s, cz - 0.002, 0.015, 0.020, 0.0028), "eye_iris", ["Head"], tag, decal=True)
        face.add(face_decal(cx + 0.002 * s, cz - 0.003, 0.007, 0.010, 0.0036), "eye_pupil", ["Head"], tag, decal=True)
        face.add(face_decal(cx - 0.004 * s, cz + 0.007, 0.004, 0.005, 0.0044, seg=6), "eye_highlight", ["Head"], tag, decal=True)
        face.add(face_decal(cx, cz + 0.040, 0.020, 0.0035, 0.0015, seg=8), "brow", ["Head"], ("brow", s), decal=True)
    return face


def _inner(tag, p):
    """0 at the inner (nose-side) end of an eye/brow, 1 at the outer end."""
    s = tag[1]
    cx, _ = EYE_C[s]
    return max(0.0, min(1.0, ((p.x - cx) * s + EYE_RX) / (2 * EYE_RX)))


def _morph(name):
    def fn(tag, p):
        kind, s = tag
        cx, cz = EYE_C[s]
        q, t = p.copy(), _inner(tag, p)
        if kind == "eye":
            if name == "eye_blink":
                q.z = (cz - 0.006) + (p.z - (cz - 0.006)) * 0.08
            elif name == "eye_happy":
                q.z = cz + 0.002 + (p.z - cz) * 0.12 + 0.010 * (1 - ((p.x - cx) / EYE_RX) ** 2)
            elif name == "eye_angry" and p.z > cz:
                q.z = cz + (p.z - cz) * 0.55 - 0.004 * (1 - t)
            elif name == "eye_sorrow" and p.z > cz:
                q.z = p.z - 0.008 * t * (p.z - cz) / EYE_RZ
            elif name == "eye_surprised":
                q.x, q.z = cx + (p.x - cx) * 1.15, cz + (p.z - cz) * 1.2
        else:
            q.z += {"eye_blink": -0.002, "eye_happy": 0.004, "eye_angry": -0.008 * (1 - t) + 0.002 * t,
                    "eye_sorrow": 0.008 * (1 - t) - 0.002 * t, "eye_surprised": 0.008}[name]
        return q
    return fn


EYE_MORPHS = [(n, _morph(n)) for n in ("eye_blink", "eye_happy", "eye_angry", "eye_sorrow", "eye_surprised")]


# ---------------------------------------------------------------- hair

def build_hair(arm_obj, mats):
    hair = Part("HairMesh")
    c = HEAD_C + Vector((0, 0.006, 0.004))

    def cap_skip(i, k, mid, a):
        h = (mid.z - c.z) / (HEAD_R.z + 0.012)
        return not (h > 0.35 or (math.sin(a) > -0.25 and h > -0.55) or (math.sin(a) > -0.6 and h > -0.15))
    hair.add(ellipsoid(tuple(c), HEAD_R.x + 0.011, HEAD_R.y + 0.012, HEAD_R.z + 0.012, seg=18, rings=10, skip=cap_skip), "hair", ["Head"])
    for x, tip, w, flick in ((-0.075, 0.968, 0.024, -0.012), (-0.045, 0.938, 0.019, -0.004), (-0.014, 0.952, 0.023, 0.006),
                             (0.016, 0.93, 0.018, -0.006), (0.046, 0.946, 0.024, 0.004), (0.076, 0.965, 0.02, 0.012)):
        hair.add(loft([((x * 0.6, -0.04, 1.075), w + 0.002, 0.006), ((x, -0.112, 1.01), w, 0.006),
                       ((x * 1.05 + flick / 2, -0.118, (1.01 + tip) / 2), w * 0.75, 0.005), ((x * 1.08 + flick, -0.115, tip), 0, 0)], 6), "hair", ["Head"])
    hair.add(loft([((0.0, -0.02, 1.07), 0.006, 0.004), ((0.01, -0.03, 1.115), 0.005, 0.003), ((0.03, -0.045, 1.13), 0, 0)], 5), "hair", ["Head"])
    back = ["Head"] + [f"sec_hair_{sd}b0_{k}" for sd in "lr" for k in (1, 2, 3)]
    ys = [(0.95, 0.095), (0.90, 0.112), (0.84, 0.126), (0.78, 0.132), (0.72, 0.135), (0.66, 0.133), (0.60, 0.128)]
    for n, x0 in enumerate((-0.09, -0.06, -0.03, 0.0, 0.03, 0.06, 0.09)):
        secs = [((x0 * (0.8 + 0.4 * (0.95 - z)) + 0.012 * math.sin(z * 26 + n), y + 0.004 * (n % 2), z), 0.032, 0.008) for z, y in ys]
        secs.append(((x0 + 0.01 * math.sin(14.2 + n), 0.12, 0.56 - 0.01 * (n % 3)), 0, 0))
        hair.add(loft(secs, 6), "hair", back)
    for _, s in SIDES:
        sd = "l" if s > 0 else "r"
        pts = hair_chain_points()[f"sec_hair_{sd}f0"]
        secs = [((p[0] + 0.006 * s * math.sin(p[2] * 30), p[1], p[2]), 0.018 if i else 0.022, 0.007) for i, p in enumerate(pts)]
        secs.append(((pts[-1][0], pts[-1][1], pts[-1][2] - 0.02), 0, 0))
        hair.add(loft(secs, 6), "hair", ["Head"] + [f"sec_hair_{sd}f0_{k}" for k in (1, 2, 3)])
    return [make_object(hair, arm_obj, mats)]


# ---------------------------------------------------------------- outfits

def skirt_weights(top, hem):
    def fn(p):
        t = max(0.0, min(1.0, (top - p.z) / (top - hem)))
        share, left = 0.65 * t, max(0.0, min(1.0, 0.5 + p.x / 0.2))
        return {"Hips": 1 - share + 1e-6, "LeftUpLeg": share * left + 1e-6, "RightUpLeg": share * (1 - left) + 1e-6}
    return fn


def ring(z0, z1, r0, r1, seg=16, y=0.0, skip=None):
    return loft([((0, y, z0), *r0), ((0, y, z1), *r1)], seg, cap0=False, cap1=False, skip=skip)


def build_scout(arm_obj, mats):
    o = Part("Outfit_HearthbloomScout")
    tunic = [(0.55, 0.094, 0.072), (0.60, 0.088, 0.068), (0.635, 0.078, 0.062), (0.69, 0.088, 0.068),
             (0.735, 0.092, 0.070), (0.77, 0.085, 0.064), (0.795, 0.052, 0.047), (0.812, 0.041, 0.039)]
    o.add(loft([((0, 0, z), rx, ry) for z, rx, ry in tunic], 16, cap0=False, cap1=False), "tunic_emerald", TORSO_BONES)
    o.add(ring(0.785, 0.83, (0.047, 0.044), (0.038, 0.036), 14), "cream_linen", ["Spine", "neck"])
    o.add(loft([((0, -0.071, 0.66), 0.011, 0.002), ((0, -0.073, 0.71), 0.012, 0.002), ((0, -0.073, 0.76), 0.011, 0.002)], 4), "cream_linen", ["Spine02", "Spine01", "Spine"])
    for z in (0.675, 0.70, 0.725, 0.75):
        o.add(box((0, -0.076, z), 0.026, 0.004, 0.004), "leather_brown", ["Spine01", "Spine"])

    def slit(i, k, mid, a):
        return i >= 1 and abs(math.sin(a)) > 0.94
    skirt = [(0.575, 0.098, 0.076), (0.52, 0.112, 0.09), (0.46, 0.13, 0.108), (0.40, 0.145, 0.122)]
    o.add(loft([((0, 0, z), rx, ry) for z, rx, ry in skirt], 20, cap0=False, cap1=False, skip=slit), "tunic_emerald", skirt_weights(0.575, 0.40))
    o.add(loft([((0, 0, 0.415), 0.141, 0.119), ((0, 0, 0.398), 0.147, 0.124)], 20, cap0=False, cap1=False,
               skip=lambda i, k, m, a: abs(math.sin(a)) > 0.94), "cream_linen", skirt_weights(0.575, 0.40))
    o.add(ring(0.555, 0.597, (0.106, 0.085), (0.102, 0.082)), "leather_brown", ["Hips", "Spine02"])
    o.add(box((0, -0.088, 0.576), 0.026, 0.006, 0.028), "brass_gold", ["Hips"])
    o.add(box((-0.118, 0.012, 0.515), 0.034, 0.07, 0.065), "leather_brown", ["Hips"])
    o.add(box((-0.137, 0.012, 0.52), 0.004, 0.012, 0.014), "brass_gold", ["Hips"])
    o.add(box((-0.121, 0.012, 0.545), 0.038, 0.073, 0.016), "leather_dark", ["Hips"])
    o.add(ring(0.47, 0.555, (0.082, 0.066), (0.093, 0.072), 14), "shorts_umber", ["Hips", "LeftUpLeg", "RightUpLeg"])
    for _, s in SIDES:
        leg = ["Hips", L(s, "UpLeg"), L(s, "Leg"), L(s, "Foot")]
        o.add(loft(leg_sections(s, 0.009, 0.535, 0.43), 12, cap0=False, cap1=False), "shorts_umber", leg)
        o.add(loft(leg_sections(s, 0.001, 0.44, 0.20), 12, cap0=False, cap1=False), "skin", leg)
        o.add(loft(leg_sections(s, 0.012, 0.255, 0.07), 12, cap0=False, cap1=True), "leather_brown", leg)
        o.add(loft(leg_sections(s, 0.017, 0.27, 0.235), 12, cap0=False, cap1=False), "cream_linen", leg)
        o.add(loft(foot_sections(s, 0.007, 1.04), 10, ref=Z), "leather_brown", [L(s, "Foot"), L(s, "ToeBase")])
        o.add(loft([((0.066 * s, -0.036, z), 0.01, 0.003) for z in (0.23, 0.16, 0.10)], 4), "cream_linen", [L(s, "Leg")])
        o.add(loft(arm_sections(s, 0.013, -0.03, 0.07), 12), "tunic_emerald", [L(s, "Shoulder"), L(s, "Arm")])
        a0, d = Vector(joint_table()[L(s, "Arm")][0]), ARM_DIR[s]
        o.add(loft([(tuple(a0 + d * 0.06), 0.046, 0.046), (tuple(a0 + d * 0.078), 0.045, 0.045)], 12, cap0=False, cap1=False), "cream_linen", [L(s, "Arm")])
    return [make_object(o, arm_obj, mats)]


BRIG = [(0.53, 0.097, 0.077), (0.58, 0.090, 0.071), (0.635, 0.080, 0.064), (0.69, 0.090, 0.070),
        (0.735, 0.095, 0.073), (0.77, 0.088, 0.067), (0.795, 0.055, 0.05), (0.812, 0.043, 0.041)]


def brig_ry(z):
    for (z0, _, y0), (z1, _, y1) in zip(BRIG, BRIG[1:]):
        if z0 <= z <= z1:
            return y0 + (y1 - y0) * (z - z0) / (z1 - z0)
    return BRIG[0][2]


CAPE_R = [(0.815, 0.072, 0.064), (0.79, 0.11, 0.08), (0.74, 0.122, 0.083), (0.68, 0.128, 0.086), (0.60, 0.132, 0.09), (0.44, 0.136, 0.095)]


def cape_radius(z):
    rows = CAPE_R
    if z >= rows[0][0]:
        return rows[0][1:]
    for (z0, x0, y0), (z1, x1, y1) in zip(rows, rows[1:]):
        if z1 <= z <= z0:
            f = (z0 - z) / (z0 - z1)
            return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
    return rows[-1][1:]


def cape_sheet(hem, grow, cols=14, rows=6, top=lambda x: 0.815):
    """Back cape panel (sin(angle) >= 0.45) whose rows run from top(x) down to a sloped hem(x)."""
    a0, a1 = math.asin(0.45), math.pi - math.asin(0.45)
    verts, faces = [], []
    for c in range(cols + 1):
        a = a1 + (a0 - a1) * c / cols  # right (-X) to left (+X)
        x_hint = math.cos(a) * 0.13
        zt, zb = top(x_hint), hem(x_hint)
        for r in range(rows + 1):
            z = zt + (zb - zt) * r / rows
            rx, ry = cape_radius(z)
            verts.append(Vector((math.cos(a) * (rx + grow), 0.008 + math.sin(a) * (ry + grow), z)) * S)
    for c in range(cols):
        for r in range(rows):
            i = c * (rows + 1) + r
            faces.append((i, i + 1, i + rows + 2, i + rows + 1))
    return verts, faces


def build_knight(arm_obj, mats):
    o = Part("Outfit_CalaKnight")
    brig = BRIG
    o.add(loft([((0, 0, z), rx, ry) for z, rx, ry in brig], 16, cap0=False, cap1=False), "navy_slate", TORSO_BONES)
    o.add(ring(0.522, 0.545, (0.1, 0.08), (0.099, 0.079)), "brass_gold", ["Hips", "Spine02"])
    o.add(ring(0.78, 0.835, (0.05, 0.047), (0.04, 0.038), 14), "ivory_cape", ["Spine", "neck"])
    o.add(ring(0.828, 0.838, (0.041, 0.039), (0.040, 0.038), 14), "brass_gold", ["neck"])
    o.add(loft([((0, -0.073, 0.56), 0.008, 0.002), ((0, -0.072, 0.69), 0.009, 0.002), ((0, -0.075, 0.77), 0.008, 0.002)], 4), "brass_gold", ["Spine02", "Spine01", "Spine"])
    for x, z in [(sx * xx, zz) for sx in (1, -1) for xx in (0.025, 0.05) for zz in (0.585, 0.63, 0.68, 0.725)]:
        o.add(box((x, -brig_ry(z) * 0.96 - 0.002, z), 0.007, 0.006, 0.007), "brass_gold", ["Spine02", "Spine01", "Spine"])
    o.add(ring(0.545, 0.578, (0.104, 0.083), (0.100, 0.080)), "leather_dark", ["Hips", "Spine02"])
    o.add(box((0, -0.085, 0.561), 0.024, 0.006, 0.026), "brass_gold", ["Hips"])
    for s in (1, -1):
        o.add(loft([((0.052 * s, -0.074, 0.55), 0.034, 0.007), ((0.058 * s, -0.076, 0.50), 0.036, 0.007), ((0.062 * s, -0.078, 0.455), 0.034, 0.007)], 8),
              "steel_slate", skirt_weights(0.55, 0.40))
    o.add(ring(0.47, 0.54, (0.083, 0.067), (0.096, 0.076), 14), "trouser_navy", ["Hips", "LeftUpLeg", "RightUpLeg"])

    cape_bones = ["Hips", "Spine02", "Spine", "Spine01", "neck", "LeftShoulder", "RightShoulder"]
    o.add(cape_sheet(lambda x: 0.56 - 0.11 * x / 0.13, 0.0), "ivory_cape", cape_bones)
    o.add(cape_sheet(lambda x: 0.56 - 0.11 * x / 0.13 - 0.012, 0.003, rows=1, top=lambda x: 0.56 - 0.11 * x / 0.13 + 0.004),
          "brass_gold", cape_bones)
    o.add(box((0.062, -0.058, 0.79), 0.018, 0.008, 0.018), "brass_gold", ["Spine", "LeftShoulder"])
    for _, s in SIDES:
        leg = ["Hips", L(s, "UpLeg"), L(s, "Leg"), L(s, "Foot")]
        o.add(loft(leg_sections(s, 0.01, 0.535, 0.12), 12, cap0=False, cap1=False), "trouser_navy", leg)
        o.add(loft(leg_sections(s, 0.013, 0.17, 0.07), 12, cap0=False, cap1=True), "leather_dark", leg)
        o.add(loft(foot_sections(s, 0.008, 1.04), 10, ref=Z), "leather_dark", [L(s, "Foot"), L(s, "ToeBase")])
        o.add(loft(leg_sections(s, 0.019, 0.27, 0.10), 12, cap0=False, cap1=False),
              "steel_slate", leg)
        o.add(ellipsoid((0.066 * s, -0.03, 0.295), 0.03, 0.02, 0.03, seg=10, rings=6), "steel_slate", [L(s, "UpLeg"), L(s, "Leg")])
        o.add(loft(arm_sections(s, 0.008, -0.03, 0.295), 12, cap0=False, cap1=False), "navy_slate", [L(s, "Shoulder"), L(s, "Arm"), L(s, "ForeArm")])
        o.add(loft(arm_sections(s, 0.013, 0.17, 0.285), 12, cap0=False, cap1=False), "steel_slate", [L(s, "ForeArm")])
        a0, d = Vector(joint_table()[L(s, "Arm")][0]), ARM_DIR[s]
        o.add(loft([(tuple(a0 + d * 0.28), 0.034, 0.034), (tuple(a0 + d * 0.29), 0.033, 0.033)], 12, cap0=False, cap1=False), "brass_gold", [L(s, "ForeArm")])
        pc = a0 + Vector((0.012 * s, 0, 0.012))
        o.add(ellipsoid(tuple(pc), 0.052, 0.045, 0.045, seg=14, rings=8, skip=lambda i, k, m, a, z=pc.z: m.z < z - 0.012), "steel_slate", [L(s, "Shoulder"), L(s, "Arm")])
        o.add(ellipsoid(tuple(pc + Vector((0.012 * s, 0, -0.022))), 0.05, 0.046, 0.034, seg=14, rings=6,
                        skip=lambda i, k, m, a, z=pc.z: m.z < z - 0.04), "brass_gold", [L(s, "Shoulder"), L(s, "Arm")])
    return [make_object(o, arm_obj, mats)]


# ---------------------------------------------------------------- clips

def clip_keys():
    """clip -> (frame_end, {frame: {bone: [(world_axis, deg)], '_hips_loc': (x, y, z)}})."""
    def walkish(n, leg, knee, arm, bob, lean=0.0, fore=0.0):
        q, h = n // 4, n // 2
        def pose(sgn, passing_bent):
            p = {"LeftUpLeg": [(X, -leg * sgn)], "RightUpLeg": [(X, leg * sgn)],
                 "LeftLeg": [(X, 5)], "RightLeg": [(X, 5)],
                 "LeftArm": [(X, arm * sgn)], "RightArm": [(X, -arm * sgn)],
                 "LeftForeArm": [(X, -fore)], "RightForeArm": [(X, -fore)],
                 "Spine01": [(X, lean), (Z, 4 * sgn)], "_hips_loc": (0, 0, -bob)}
            if passing_bent:
                p["LeftUpLeg"] = [(X, 0)]
                p["RightUpLeg"] = [(X, 0)]
                p[passing_bent] = [(X, knee)]
                p["_hips_loc"] = (0, 0, 0)
            return p
        return n, {0: pose(1, None), q: pose(0, "RightLeg"), h: pose(-1, None), h + q: pose(0, "LeftLeg"), n: pose(1, None)}

    idle = (60, {0: {"Spine01": [(X, 0)], "Head": [(X, 0)], "LeftArm": [(Y, 0)], "RightArm": [(Y, 0)], "_hips_loc": (0, 0, 0)},
                 30: {"Spine01": [(X, 2)], "Head": [(X, -2)], "LeftArm": [(Y, 2)], "RightArm": [(Y, -2)], "_hips_loc": (0, 0, -0.004)},
                 60: {"Spine01": [(X, 0)], "Head": [(X, 0)], "LeftArm": [(Y, 0)], "RightArm": [(Y, 0)], "_hips_loc": (0, 0, 0)}})
    attack = (24, {0: {"RightArm": [(X, 0)], "RightForeArm": [(X, 0)], "LeftArm": [(X, 0)], "Spine01": [(Z, 0)], "_hips_loc": (0, 0, 0)},
                   8: {"RightArm": [(X, -110), (Y, 20)], "RightForeArm": [(X, -40)], "LeftArm": [(X, -30)], "Spine01": [(Z, 20)], "_hips_loc": (0, 0, -0.01)},
                   14: {"RightArm": [(X, -35), (Y, -15)], "RightForeArm": [(X, -10)], "LeftArm": [(X, 15)], "Spine01": [(Z, -25)], "_hips_loc": (0, -0.02, -0.02)},
                   24: {"RightArm": [(X, 0)], "RightForeArm": [(X, 0)], "LeftArm": [(X, 0)], "Spine01": [(Z, 0)], "_hips_loc": (0, 0, 0)}})
    death = (36, {0: {"Hips": [(X, 0)], "Spine": [(X, 0)], "LeftUpLeg": [(X, 0)], "RightUpLeg": [(X, 0)], "LeftLeg": [(X, 0)], "RightLeg": [(X, 0)], "_hips_loc": (0, 0, 0)},
                  12: {"Hips": [(X, 0)], "Spine": [(X, 20)], "LeftUpLeg": [(X, -40)], "RightUpLeg": [(X, -40)], "LeftLeg": [(X, 60)], "RightLeg": [(X, 60)], "_hips_loc": (0, 0, -0.18)},
                  24: {"Hips": [(X, -60)], "Spine": [(X, 0)], "LeftUpLeg": [(X, -20)], "RightUpLeg": [(X, -20)], "LeftLeg": [(X, 30)], "RightLeg": [(X, 30)], "_hips_loc": (0, 0.12, -0.38)},
                  36: {"Hips": [(X, -85)], "Spine": [(X, -5)], "LeftUpLeg": [(X, 0)], "RightUpLeg": [(X, 0)], "LeftLeg": [(X, 5)], "RightLeg": [(X, 5)], "_hips_loc": (0, 0.16, -0.50)}})
    return {"idle": idle, "walk": walkish(30, 25, 35, 20, 0.01), "run": walkish(20, 45, 70, 40, 0.025, lean=10, fore=60),
            "attack": attack, "death": death}


def build_clips(arm_obj):
    arm_obj.animation_data_create()
    bones = arm_obj.data.bones
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for name, (_, frames) in clip_keys().items():
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        arm_obj.animation_data.action = act
        keyed = sorted({b for f in frames.values() for b in f if b != "_hips_loc"})
        for fr, pose in sorted(frames.items()):
            for b in keyed:
                pb = arm_obj.pose.bones[b]
                inv = bones[b].matrix_local.to_3x3().inverted()
                q = Quaternion()
                for axis, deg in pose.get(b, []):
                    q = Quaternion((inv @ axis).normalized(), math.radians(deg)) @ q
                pb.rotation_quaternion = q
                pb.keyframe_insert("rotation_quaternion", frame=fr)
            hips = arm_obj.pose.bones["Hips"]
            hips.location = bones["Hips"].matrix_local.to_3x3().inverted() @ (Vector(pose.get("_hips_loc", (0, 0, 0))) * S)
            hips.keyframe_insert("location", frame=fr)
        for pb in arm_obj.pose.bones:
            pb.rotation_quaternion, pb.location = Quaternion(), Vector()
    arm_obj.animation_data.action = None


# ---------------------------------------------------------------- export + checks

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30


def triangles(objs):
    return sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)


def export(path, arm_obj, objs, animations):
    bpy.ops.object.select_all(action="DESELECT")
    for o in [arm_obj, *objs]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_skins=True, export_influence_nb=4, export_all_influences=False, export_def_bones=False,
        export_morph=True, export_morph_normal=True, export_animations=animations,
        export_animation_mode="ACTIONS", export_force_sampling=True, export_extras=False,
        export_image_format="NONE", export_materials="EXPORT",
    )


def check_influences(objs):
    for o in objs:
        for vtx in o.data.vertices:
            n = sum(1 for g in vtx.groups if g.weight > 0)
            assert 1 <= n <= 4, f"{o.name} vertex {vtx.index} has {n} influences"


def build_one(name, master, out_dir):
    reset_scene()
    mats = make_materials()
    if name == "char_elf_f_base":
        arm = build_armature(master, master["joints"], BASE_EXTRAS)
        objs = build_base(arm, mats)
        build_clips(arm)
    elif name == "hair_elf_long_wave":
        arm = build_armature(master, ["Head"], hair_extras())
        objs = build_hair(arm, mats)
    else:
        arm = build_armature(master, master["joints"], {})
        objs = (build_scout if name.endswith("scout") else build_knight)(arm, mats)
    check_influences(objs)
    tris = triangles(objs)
    max_tris, max_bytes = BUDGET[name]
    assert tris <= max_tris, f"{name}: {tris} tris > {max_tris}"
    path = os.path.join(out_dir, name + ".glb")
    tmp = os.path.join(out_dir, name + ".tmp.glb")
    export(tmp, arm, objs, animations=name == "char_elf_f_base")
    size = os.path.getsize(tmp)
    if size > max_bytes:
        os.remove(tmp)
        raise AssertionError(f"{name}: {size} B > {max_bytes}")
    os.replace(tmp, path)
    return {"tris": tris, "bytes": size, "bones": len(arm.data.bones)}


SLOTS = {
    "outfit_elf_hearthbloom_scout": ("outfitPart", {"slot": "armor", "hideBodyRegions": ["torso", "legs", "feet"],
                                     "baseSkeleton": "char_elf_f_base.glb"}),
    "outfit_elf_cala_knight": ("outfitPart", {"slot": "armor", "hideBodyRegions": ["torso", "arms", "legs", "feet"],
                               "baseSkeleton": "char_elf_f_base.glb"}),
    "hair_elf_long_wave": ("hairPart", {"slot": "hair", "attachBone": "Head"}),
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(prog="build_elf_modular_pilot.py")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--master", default=os.path.join(HERE, "..", "rig-reference", "meshy-humanoid.bones.json"))
    args = ap.parse_args(argv)
    assert bpy.app.version[:2] >= (4, 5), f"needs Blender 4.5 LTS, got {bpy.app.version_string}"
    with open(args.master) as fh:
        master = json.load(fh)
    assert sorted(joint_table()) == sorted(master["joints"]), "joint table drifted from the master rig"
    os.makedirs(args.out_dir, exist_ok=True)
    report = {name: build_one(name, master, args.out_dir) for name in BUDGET}
    base, hair = report["char_elf_f_base"], report["hair_elf_long_wave"]
    for outfit in ("outfit_elf_hearthbloom_scout", "outfit_elf_cala_knight"):
        tris = base["tris"] + hair["tris"] + report[outfit]["tris"]
        size = base["bytes"] + hair["bytes"] + report[outfit]["bytes"]
        assert tris <= COMBINED_TRIS and size <= COMBINED_BYTES, f"equipped {outfit}: {tris} tris / {size} B over budget"
        report[outfit]["equipped"] = {"tris": tris, "bytes": size}
    slots = {k: {"kind": kind, "scene": f"res://studio-cache/{k}.glb", "slot": {**meta, "rights": "atlas-original (procedural, F-379)"}}
             for k, (kind, meta) in SLOTS.items()}
    with open(os.path.join(args.out_dir, "elf_f_pilot.slots.json"), "w") as fh:
        json.dump({"base": "res://studio-cache/char_elf_f_base.glb", "slots": slots}, fh, indent=2)
    print("ELF_PILOT_REPORT " + json.dumps(report))


if __name__ == "__main__":
    main()
