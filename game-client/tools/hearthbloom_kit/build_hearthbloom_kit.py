"""Builds the Hearthbloom Meadow biome-kit GLBs (F-383) in Blender, textureless.

    blender --background --factory-startup --python build_hearthbloom_kit.py -- <out_dir>

hearthbloom_shrub_cards.glb: Shrub_Meadow_A/B and Shrub_Lavender, domes of crossed leaf cards with radial normals.
UV2.x is height sway and UV2.y edge flutter, both 0 at the roots (maro_v3_foliage_tree.gdshader reads them).
hearthbloom_horizon_ridges.glb: three continuous ridge rings whose crest follows ridge_envelope.json, the silhouette
of the dome horizon they replace, plus periodic ridgeline noise.
"""

import json
import math
import random
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def matte(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat


def finish_mesh(name, verts, faces, normals, uv, uv2, colors, mat):
    me = bpy.data.meshes.new(name)
    # Authored in Godot axes (Y up); Blender is Z up and the glTF exporter converts back.
    me.from_pydata([(x, -z, y) for x, y, z in verts], [], faces)
    me.update()
    uv_main = me.uv_layers.new(name="UVMap")
    uv_wind = me.uv_layers.new(name="UV2")
    col = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uv_main.data[li].uv = uv[vi]
            uv_wind.data[li].uv = uv2[vi]
    for vi, c in enumerate(colors):
        col.data[vi].color = (*c, 1.0)
    if normals is not None:
        me.normals_split_custom_set_from_vertices([(x, -z, y) for x, y, z in normals])
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def norm(v):
    length = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / length for c in v)


def build_shrub(name, seed, mat, radius, height, cards, card_size, spire):
    """A dome of leaf cards: each card is a 3x3 grid bowed outward so the cluster reads round from every side."""
    rng = random.Random(seed)
    verts, faces, normals, uv, uv2, colors = [], [], [], [], [], []
    centre = (0.0, height * 0.42, 0.0)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(cards):
        # Fibonacci points on the upper ~70% of an ellipsoid, plus a few low skirt cards that hide the roots.
        t = (i + 0.5) / cards
        y_unit = 1.0 - t * 1.35
        ring = math.sqrt(max(0.0, 1.0 - min(y_unit, 1.0) ** 2))
        theta = i * golden + rng.uniform(-0.25, 0.25)
        shell = rng.uniform(0.70, 1.0)
        dx, dy, dz = math.cos(theta) * ring, y_unit, math.sin(theta) * ring
        px = dx * radius * shell
        pz = dz * radius * shell
        py = max(card_size * 0.30, centre[1] + dy * (height - centre[1]) * shell * (1.0 + spire * max(dy, 0.0)))
        out = norm((dx + rng.uniform(-0.3, 0.3), dy * 0.8 + 0.25 + rng.uniform(-0.2, 0.2), dz + rng.uniform(-0.3, 0.3)))
        up_hint = (0.0, 1.0, 0.0) if abs(out[1]) < 0.9 else (1.0, 0.0, 0.0)
        tx = norm((up_hint[1] * out[2] - up_hint[2] * out[1], up_hint[2] * out[0] - up_hint[0] * out[2], up_hint[0] * out[1] - up_hint[1] * out[0]))
        ty = (out[1] * tx[2] - out[2] * tx[1], out[2] * tx[0] - out[0] * tx[2], out[0] * tx[1] - out[1] * tx[0])
        spin = rng.uniform(0.0, math.tau)
        ax = tuple(math.cos(spin) * a + math.sin(spin) * b for a, b in zip(tx, ty))
        ay = tuple(-math.sin(spin) * a + math.cos(spin) * b for a, b in zip(tx, ty))
        size = card_size * rng.uniform(0.85, 1.15)
        base = len(verts)
        for gy in range(3):
            for gx in range(3):
                u, v = gx / 2.0, gy / 2.0
                su, sv = (u - 0.5) * size, (v - 0.5) * size
                bow = -0.16 * size * ((u - 0.5) ** 2 + (v - 0.5) ** 2) * 4.0
                p = tuple(c + ax_ * su + ay_ * sv + o * bow for c, ax_, ay_, o in zip((px, py, pz), ax, ay, out))
                p = (p[0], max(p[1], 0.0), p[2])
                verts.append(p)
                radial = norm((p[0] - centre[0], (p[1] - centre[1]) * 1.25 + 0.15, p[2] - centre[2]))
                normals.append(norm(tuple(r * 0.8 + o * 0.2 for r, o in zip(radial, out))))
                uv.append((u, 1.0 - v))
                h = max(0.0, min(1.0, p[1] / height))
                edge = max(abs(u - 0.5), abs(v - 0.5)) * 2.0
                root = min(1.0, p[1] / 0.18)
                uv2.append((0.35 * h * root, edge * (0.45 + 0.55 * h) * root))
                shade = 0.70 + 0.30 * min(1.0, max(0.0, (p[1] / height) * 0.8 + shell * 0.35 - 0.1))
                colors.append((shade, shade, shade))
        for gy in range(2):
            for gx in range(2):
                a = base + gy * 3 + gx
                faces.append((a, a + 1, a + 4, a + 3))
    return finish_mesh(name, verts, faces, normals, uv, uv2, colors, mat)


def periodic_noise(n, octaves, seed):
    rng = random.Random(seed)
    terms = [(k, rng.uniform(0, math.tau), amp) for k, amp in octaves]
    return [sum(amp * math.sin(k * math.tau * i / n + ph) for k, ph, amp in terms) for i in range(n)]


def smooth_circular(values, passes):
    n = len(values)
    for _ in range(passes):
        values = [(values[i - 1] + 2.0 * values[i] + values[(i + 1) % n]) * 0.25 for i in range(n)]
    return values


def build_ridge(name, ring, seed, mat, shade_base, shade_crest, depth, floor):
    tops = ring["top"]
    n = len(tops)
    known = sorted(t for t in tops if t is not None)
    median = known[len(known) // 2]
    crest = [t if t is not None else floor for t in tops]
    crest = smooth_circular(crest, 6)
    detail = periodic_noise(n, [(7, median * 0.10), (19, median * 0.06), (43, median * 0.035), (97, median * 0.015)], seed)
    crest = [max(floor, c + d * min(1.0, max(c - floor, 0.0) / max(median * 0.4, 1e-3))) for c, d in zip(crest, detail)]
    radius = ring["radius"]
    # Uneven foot so the ring does not meet the sea in one perfect circle.
    foot = periodic_noise(n, [(5, depth * 0.18), (17, depth * 0.08), (41, depth * 0.04)], seed + 1)
    rows = [(-depth * 0.5, -25.0), (-depth * 0.32, 0.35), (-depth * 0.12, 0.82), (0.0, 1.0), (depth * 0.2, 0.86), (depth * 0.5, 0.45)]
    verts, faces, normals, uv, uv2, colors = [], [], [], [], [], []
    a0 = ring["azimuth_start"]
    for i in range(n):
        a = a0 + math.tau * i / n
        ca, sa = math.cos(a), math.sin(a)
        for ri, (dr, frac) in enumerate(rows):
            y = -25.0 if ri == 0 else floor + (crest[i] - floor) * frac
            r = radius + dr + (foot[i] if ri < 2 else foot[i] * 0.5)
            verts.append((ca * r, y, sa * r))
            uv.append((i / n, ri / (len(rows) - 1)))
            uv2.append((0.0, 0.0))
            k = max(0.0, min(1.0, (y - floor) / max(crest[i] - floor, 1.0)))
            colors.append(tuple(b + (c - b) * k for b, c in zip(shade_base, shade_crest)))
    stride = len(rows)
    for i in range(n):
        j = (i + 1) % n
        for ri in range(stride - 1):
            # Wound so the inner (camera-facing) side is the front face.
            faces.append((i * stride + ri, i * stride + ri + 1, j * stride + ri + 1, j * stride + ri))
    a, b, c = (verts[k] for k in faces[0][:3])
    e1 = [q - p for p, q in zip(a, b)]
    e2 = [q - p for p, q in zip(a, c)]
    face_n = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
    if face_n[0] * a[0] + face_n[2] * a[2] > 0:
        faces = [tuple(reversed(f)) for f in faces]
    return finish_mesh(name, verts, faces, None, uv, uv2, colors, mat)


def export(path, objects):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_vertex_color="ACTIVE",
        export_all_vertex_colors=False,
        export_image_format="NONE",
        export_materials="EXPORT",
        export_extras=False,
        export_animations=False,
    )


def main():
    out_dir = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else HERE
    reset_scene()
    leaf = matte("hb_shrub_leaf", (0.42, 0.56, 0.22))
    bloom = matte("hb_shrub_bloom", (0.70, 0.60, 0.82))
    shrubs = [
        build_shrub("Shrub_Meadow_A", 11, leaf, radius=0.78, height=1.05, cards=34, card_size=0.62, spire=0.0),
        build_shrub("Shrub_Meadow_B", 23, leaf, radius=0.62, height=0.92, cards=26, card_size=0.56, spire=0.15),
        build_shrub("Shrub_Lavender", 37, bloom, radius=0.55, height=0.98, cards=28, card_size=0.46, spire=0.35),
    ]
    export(out_dir / "hearthbloom_shrub_cards.glb", shrubs)

    reset_scene()
    env = json.loads((HERE / "ridge_envelope.json").read_text())
    ridges = [
        build_ridge("Ridge_Near", env["near"], 5, matte("hb_ridge_near", (0.18, 0.36, 0.24)), (0.70, 0.74, 0.72), (1.0, 1.0, 1.0), depth=60.0, floor=-3.0),
        build_ridge("Ridge_Mid", env["mid"], 9, matte("hb_ridge_mid", (0.22, 0.40, 0.44)), (0.74, 0.78, 0.80), (1.0, 1.0, 1.0), depth=110.0, floor=2.0),
        build_ridge("Ridge_Far", env["far"], 13, matte("hb_ridge_far", (0.32, 0.48, 0.64)), (0.80, 0.84, 0.88), (1.0, 1.0, 1.0), depth=180.0, floor=6.0),
    ]
    export(out_dir / "hearthbloom_horizon_ridges.glb", ridges)


if __name__ == "__main__":
    main()
