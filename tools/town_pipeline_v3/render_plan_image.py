import json
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH_PX = 1600
MARGIN_M = 8.0
PAPER, WATER, WALK, STAIR, LOT, LOT_EDGE, INK, GROUND, GREEN = (
    "#f3e7ce", "#a9c4d6", "#d9cfb8", "#b8a98a", "#5a554c", "#2b2823", "#1f1d19", "#76895f", "#47613a")


def luminance(colour):
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def render(plan_path, out_path):
    plan = json.loads(Path(plan_path).read_text())
    baked = json.loads(Path(plan_path).with_suffix(".baked.json").read_text())
    xs = [p[0] for s in baked["solids"] for p in s["top"]]
    zs = [p[2] for s in baked["solids"] for p in s["top"]]
    x0, z0 = min(xs) - MARGIN_M, min(zs) - MARGIN_M
    scale = WIDTH_PX / (max(xs) + MARGIN_M - x0)
    height_px = round((max(zs) + MARGIN_M - z0) * scale)
    img = Image.new("RGB", (WIDTH_PX, height_px), PAPER)
    draw = ImageDraw.Draw(img)
    big, small = ImageFont.load_default(34), ImageFont.load_default(20)

    def px(x, z):
        return ((x - x0) * scale, (z - z0) * scale)

    ground = baked["ground"]
    for iz, row in enumerate(ground["h"]):
        for ix, h in enumerate(row):
            if h is not None:
                gx, gz = ground["x0"] + ix * ground["cell"], ground["z0"] + iz * ground["cell"]
                draw.rectangle((*px(gx, gz), *px(gx + ground["cell"], gz + ground["cell"])), fill=GROUND)
    for water in plan["water"]:
        draw.polygon([px(*p) for p in water["polygon"]], fill=WATER)
    paving = [(STAIR if s["kind"] == "stair" else WALK, [px(q[0], q[2]) for q in s["top"]])
              for s in baked["solids"] if s["kind"] in ("walk", "stair")]
    for _, points in paving:
        draw.polygon(points, outline=LOT_EDGE, width=5)
    for colour, points in paving:
        draw.polygon(points, fill=colour)
    for s in baked["solids"]:
        if s["kind"] in ("bed", "tree"):
            draw.polygon([px(q[0], q[2]) for q in s["top"]], fill=GREEN)
        elif s["kind"] in ("wall", "post"):
            draw.polygon([px(q[0], q[2]) for q in s["top"]], fill=LOT_EDGE)
    centres = defaultdict(list)
    for s in baked["solids"]:
        if s["kind"] == "mass":
            draw.polygon([px(q[0], q[2]) for q in s["top"]], fill=LOT, outline=LOT_EDGE)
    for mass in plan["masses"]:
        if "district" in mass:
            centres[mass["district"]].extend(px(*p) for p in mass["footprint"])
    for district, points in centres.items():
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        draw.text((cx, cy), district.replace("_", " ").title(), fill=INK, font=big, anchor="mm", stroke_width=4, stroke_fill=PAPER)
    nodes = {n["id"]: n for n in plan["nodes"]}
    for gate in plan["gates"]:
        node = nodes[gate["node"]]
        x, y = px(node["x"], node["z"])
        draw.ellipse((x - 9, y - 9, x + 9, y + 9), fill=INK)
        draw.text((x + 14, y), gate["id"].replace("_", " "), fill=INK, font=small, anchor="lm", stroke_width=3, stroke_fill=PAPER)
    draw.text((20, 20), plan["name"], fill=INK, font=big)
    img.save(out_path)


if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2])
