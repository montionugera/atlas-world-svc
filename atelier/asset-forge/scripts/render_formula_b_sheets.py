"""F-393 review sheets: assembled base (Body*Mesh hidden) + hair + Formula B outfit (+ capelet), 4-view turnarounds.

  blender -b --factory-startup --python atelier/asset-forge/scripts/render_formula_b_sheets.py -- \
      --recipe atelier/asset-forge/recipes/formula_b_linde.json --cache game-client/studio-cache --out-dir DIR

Writes DIR/clay_turnaround_sheet.png (untextured clay: Glaze Singer 4 views + neck/chest/boots close-ups, Azure
Vanguard 4 views) and DIR/<look>_textured_sheet.png (concept reference + 4 textured views) per outfit.
"""

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
CONCEPT = os.path.join(REPO, "content", "concept-art", "images", "character-race-lunar-glaze-singer.webp")
VIEWS = (("front", 0), ("three_quarter", 45), ("side", 90), ("back", 180))
TILE = (420, 640)


def load_look(cache, base, parts):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in [base, *parts]:
        bpy.ops.import_scene.gltf(filepath=os.path.join(cache, name + ".glb"))
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("Body") and o.name.endswith("Mesh"):
            o.hide_render = True
        if o.type == "MESH" and o.name.startswith("Icosphere"):
            o.hide_render = True


def setup(clay):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = TILE
    sc.render.film_transparent = False
    if clay:
        sc.render.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading
        sh.light, sh.color_type, sh.single_color = "STUDIO", "SINGLE", (0.72, 0.70, 0.68)
        sh.show_cavity, sh.cavity_type = True, "BOTH"
        sh.background_type, sh.background_color = "VIEWPORT", (0.16, 0.17, 0.19)
    else:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
        w = bpy.data.worlds.new("w")
        sc.world = w
        w.use_nodes = True
        bg = w.node_tree.nodes["Background"]
        bg.inputs[0].default_value, bg.inputs[1].default_value = (0.80, 0.80, 0.84, 1), 0.9
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy = 2.5
        sun.rotation_euler = (math.radians(50), 0, math.radians(25))
        sc.collection.objects.link(sun)
        sc.view_settings.view_transform = "Standard"
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    sc.collection.objects.link(cam)
    sc.camera = cam
    return cam


def shoot(cam, yaw_deg, centre, scale, path):
    """Character faces -Y; yaw 0 is the front view, the camera orbits around Z."""
    a = math.radians(yaw_deg)
    d = Vector((math.sin(a), -math.cos(a), 0))
    cam.location = Vector(centre) + d * 6
    cam.rotation_euler = (math.radians(90), 0, a)
    cam.data.ortho_scale = scale
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def read(path, h=None):
    img = bpy.data.images.load(path)
    if h and img.size[1] != h:
        img.scale(int(img.size[0] * h / img.size[1]), h)
    a = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)


def save(rows, path):
    width = max(r.shape[1] for r in rows)
    rows = [np.concatenate([r, np.full((r.shape[0], width - r.shape[1], 4), 0.1, np.float32)], 1) for r in rows]
    sheet = np.concatenate(rows[::-1], 0)  # Blender images are bottom-up
    img = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels.foreach_set(sheet.ravel())
    img.filepath_raw, img.file_format = path, "PNG"
    img.save()
    print("FORMULA_B_SHEET", path, sheet.shape[1], sheet.shape[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipe", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    recipe = json.load(open(args.recipe))
    report = json.load(open(os.path.join(args.cache, recipe["report"])))
    tiles = os.path.join(args.out_dir, "tiles")
    os.makedirs(tiles, exist_ok=True)
    hair = next(iter(recipe["hair"]))
    neck_z = report["base"]["neck_z"]
    looks = {n: [hair, n] + ([o["capelet"]] if o.get("capelet") else []) for n, o in recipe["outfits"].items()
             if os.path.exists(os.path.join(args.cache, n + ".glb"))}
    print("FORMULA_B_LOOKS", list(looks))
    clay_rows = []
    for i, (name, parts) in enumerate(looks.items()):
        for clay in (True, False):
            load_look(args.cache, recipe["baseGlb"][:-4], parts)
            cam = setup(clay)
            tag = "clay" if clay else "tex"
            row = [read(shoot(cam, yaw, (0, 0, 0.70), 1.55, os.path.join(tiles, f"{name}_{tag}_{v}.png")))
                   for v, yaw in VIEWS]
            if clay and i == 0:
                for v, z, s, yaw in (("neck", neck_z + 0.02, 0.30, 20), ("chest", neck_z - 0.17, 0.42, 0),
                                     ("boots", 0.14, 0.36, 20)):
                    row.append(read(shoot(cam, yaw, (0, 0, z), s, os.path.join(tiles, f"{name}_clay_{v}.png"))))
            if clay:
                clay_rows.append(np.concatenate(row, 1))
            else:
                ref = read(CONCEPT, TILE[1])
                save([np.concatenate([ref, *row], 1)],
                     os.path.join(args.out_dir, recipe["outfits"][name].get("sheet", name) + "_textured_sheet.png"))
    save(clay_rows, os.path.join(args.out_dir, "clay_turnaround_sheet.png"))


main()
