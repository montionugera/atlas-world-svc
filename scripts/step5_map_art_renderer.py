#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import continent_step0_3_pipeline as s03
import step5_gpt_painterly_pipeline as s5g
from compile_world_maps import refresh_studio_maps_index
from step5_qa_gate import Step01GateError, frame_px, km_to_px, require_step0_1_gate_pass, resolve_px_per_km

STEP4_CONTINENTS = [
    "continent-04-verdant",
    "continent-01-hearthbloom-basin",
    "continent-02-clockwork-steppe",
]
DEEP_SEA = (24, 68, 94)

Plate = tuple[int, int, int, int]


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Trebuchet MS Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def cluster_layout(s03_docs: list[dict[str, Any]]) -> tuple[list[Plate], tuple[int, int], list[float]]:
    """Plates (ox, oy, w, h) in px at their true L0 world_bbox_km offsets, the canvas size, and the cluster bbox km."""
    boxes = [d["world_bbox_km"] for d in s03_docs]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    ppk = resolve_px_per_km(s03_docs[0]["frame_km"])
    plates = [
        (km_to_px(b[0] - x0, ppk), km_to_px(b[1] - y0, ppk), *frame_px(d["frame_km"], ppk))
        for b, d in zip(boxes, s03_docs)
    ]
    return plates, (km_to_px(x1 - x0, ppk), km_to_px(y1 - y0, ppk)), [x0, y0, x1, y1]


def build_stitched_terrain(
    cids: list[str],
    s03_docs: list[dict[str, Any]],
    dems: list[list[list[float]]],
    plates: list[Plate],
    size: tuple[int, int],
    road_clear_mask: Image.Image,
) -> tuple[Image.Image, Image.Image, Image.Image]:
    """Deterministic landform plates pasted at their world offsets; returns canvas, land mask, water mask."""
    canvas = Image.new("RGB", size, DEEP_SEA)
    land_mask = Image.new("L", size, 0)
    water_mask = Image.new("L", size, 0)
    for cid, doc, dem, (ox, oy, pw, ph) in zip(cids, s03_docs, dems, plates):
        plate, land, water = s5g.render_plate_base(cid, doc, dem, road_clear_mask.crop((ox, oy, ox + pw, oy + ph)))
        canvas.paste(plate, (ox, oy))
        land_mask.paste(land, (ox, oy))
        water_mask.paste(water, (ox, oy))
    return canvas, land_mask, water_mask


def cluster_masks(s03_docs: list[dict[str, Any]], plates: list[Plate], size: tuple[int, int]) -> tuple[Image.Image, Image.Image]:
    land_mask = Image.new("L", size, 0)
    water_mask = Image.new("L", size, 0)
    for doc, (ox, oy, _, _) in zip(s03_docs, plates):
        land, water = s5g.plate_masks(doc)
        land_mask.paste(land, (ox, oy))
        water_mask.paste(water, (ox, oy))
    return land_mask, water_mask


def _seg_intersects_seg(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> bool:
    def ccw(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float:
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])

    if max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0]):
        return False
    if max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1]):
        return False
    d1, d2 = ccw(a, b, c), ccw(a, b, d)
    d3, d4 = ccw(c, d, a), ccw(c, d, b)
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))


def _seg_intersects_box(
    a: tuple[float, float],
    b: tuple[float, float],
    box: tuple[float, float, float, float],
) -> bool:
    x0, y0, x1, y1 = box
    if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
        return False
    if (x0 <= a[0] <= x1 and y0 <= a[1] <= y1) or (x0 <= b[0] <= x1 and y0 <= b[1] <= y1):
        return True
    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    return any(_seg_intersects_seg(a, b, e0, e1) for e0, e1 in edges)


def _is_painted_water_rgb(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb[0], rgb[1], rgb[2]
    return b > 95 and b >= g - 14 and b > r + 24


def _nudge_clear_icon_pos(
    x: float,
    y: float,
    plate: Plate,
    avoid_pts: list[tuple[float, float, float]],
    major_road_px: Any,
    lm_px: Any,
    water_px: Any,
    full_w: int,
    full_h: int,
    max_shift: float = 44.0,
    road_clear_rad: int = 8,
    water_clear_rad: int = 5,
    base_px: Any = None,
) -> tuple[float, float]:
    ox, oy, pw, ph = plate
    min_x, max_x = ox + 18.0, ox + pw - 18.0
    min_y, max_y = oy + 58.0, oy + ph - 18.0

    def is_clear(px: float, py: float, w_rad: int, r_rad: int, d_scale: float = 1.0) -> bool:
        if px < min_x or px > max_x or py < min_y or py > max_y:
            return False
        ix, iy = int(round(px)), int(round(py))
        if lm_px[ix, iy] < 128 or water_px[ix, iy] >= 128:
            return False
        if base_px is not None and _is_painted_water_rgb(base_px[ix, iy]):
            return False
        if w_rad > 0:
            for dx in (-w_rad, 0, w_rad):
                for dy in (-w_rad, 0, w_rad):
                    wx = max(0, min(full_w - 1, ix + dx))
                    wy = max(0, min(full_h - 1, iy + dy))
                    if water_px[wx, wy] >= 128 or lm_px[wx, wy] < 128:
                        return False
                    if base_px is not None and _is_painted_water_rgb(base_px[wx, wy]):
                        return False
        if r_rad > 0:
            for dx in (-r_rad, 0, r_rad):
                for dy in (-r_rad, 0, r_rad):
                    rx = max(0, min(full_w - 1, ix + dx))
                    ry = max(0, min(full_h - 1, iy + dy))
                    if major_road_px[rx, ry] >= 128:
                        return False
        return all(math.hypot(px - ax, py - ay) >= min_d * d_scale for ax, ay, min_d in avoid_pts)

    if is_clear(x, y, water_clear_rad, road_clear_rad, 1.0):
        return (x, y)

    for w_rad, r_rad, d_scale in (
        (water_clear_rad, road_clear_rad, 1.0),
        (2, max(2, road_clear_rad // 2), 0.90),
        (0, 0, 0.80),
    ):
        for rad in (12.0, 18.0, 24.0, 30.0, 38.0, 46.0, 54.0):
            if rad > max_shift:
                break
            for k in range(16):
                ang = k * (math.pi / 8.0)
                cx = x + math.cos(ang) * rad
                cy = y + math.sin(ang) * rad
                if is_clear(cx, cy, w_rad, r_rad, d_scale):
                    return (cx, cy)
    return (x, y)


def _clamp_bridge_to_waterway(
    bx: float, by: float, cand_x: float, cand_y: float, banks_px: list[tuple[float, float]]
) -> tuple[float, float]:
    """The town-clearance push target, or the true crossing when the push would leave the bridge's own waterway banks."""
    if not banks_px or s03.point_in_poly(cand_x, cand_y, banks_px):
        return cand_x, cand_y
    return bx, by


def _draw_bridge_icon(
    draw: ImageDraw.ImageDraw,
    bx: float,
    by: float,
    ang: float,
    span_m: float,
    r_tier: int,
    underlay_mode: str,
    max_half_l: float = 10.5,
) -> None:
    ca, sa = math.cos(ang), math.sin(ang)

    def xform(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(bx + dx * ca - dy * sa, by + dx * sa + dy * ca) for dx, dy in pts]

    if r_tier == 0:
        if underlay_mode == "gpt-painted-underlay":
            return
        half_l, half_w = 5.5, 2.2
        deck = xform([(-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w)])
        draw.polygon(deck, fill=(176, 128, 76, 220), outline=(42, 26, 14, 230))
        return

    half_l = max(6.2, min(max_half_l, span_m * 0.075))
    half_w = 4.5 if r_tier >= 2 else 3.8
    rail_w = half_w + 1.3
    abut_w = half_w + 2.2

    deck = xform([(-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w)])
    shadow = [(x + 2.5, y + 2.5) for x, y in deck]
    draw.polygon(shadow, fill=(10, 20, 28, 175))

    outer = xform([(-half_l, -rail_w), (half_l, -rail_w), (half_l, rail_w), (-half_l, rail_w)])
    draw.polygon(outer, fill=(44, 28, 16, 255))
    draw.polygon(deck, fill=(198, 144, 84, 255))

    for side in (-1.0, 1.0):
        cap = xform([(side * (half_l - 1.4), -abut_w), (side * (half_l + 1.1), -abut_w), (side * (half_l + 1.1), abut_w), (side * (half_l - 1.4), abut_w)])
        draw.polygon(cap, fill=(64, 42, 24, 255), outline=(28, 18, 10, 255))

    steps = max(2, int(round(half_l / 3.2)))
    for k in range(-steps + 1, steps):
        px_off = (k / steps) * (half_l - 1.8)
        p_a, p_b = xform([(px_off, -half_w + 0.5), (px_off, half_w - 0.5)])
        draw.line([p_a, p_b], fill=(116, 78, 42, 200), width=1)


def _draw_iconic_landmark_emblem(
    draw: ImageDraw.ImageDraw,
    kind: str,
    lx: float,
    ly: float,
) -> None:
    draw.ellipse((lx - 13, ly - 13, lx + 13, ly + 13), fill=(20, 14, 8, 160))
    if kind in ("golden_tree", "colossal_banyan"):
        is_gold = kind == "golden_tree"
        outer_col = (242, 194, 62, 255) if is_gold else (54, 162, 86, 255)
        inner_col = (255, 236, 148, 255) if is_gold else (138, 218, 118, 255)
        rim_col = (74, 44, 12, 255) if is_gold else (246, 206, 86, 255)
        draw.ellipse((lx - 11.5, ly - 11.5, lx + 11.5, ly + 11.5), fill=(46, 30, 12, 235), outline=rim_col, width=2)
        for k in range(8):
            ang = k * (math.pi / 4.0)
            cx = lx + math.cos(ang) * 5.2
            cy = ly + math.sin(ang) * 5.2
            draw.ellipse((cx - 4.4, cy - 4.4, cx + 4.4, cy + 4.4), fill=outer_col, outline=(52, 34, 14, 220))
        draw.ellipse((lx - 5.2, ly - 5.2, lx + 5.2, ly + 5.2), fill=inner_col, outline=(74, 46, 14, 235))
        draw.ellipse((lx - 1.8, ly - 1.8, lx + 1.8, ly + 1.8), fill=(116, 74, 28, 255))
    elif kind == "sun_pyramid":
        for rad, fill in ((11.0, (206, 144, 46, 255)), (7.4, (244, 202, 82, 255)), (3.8, (255, 242, 184, 255))):
            draw.rectangle((lx - rad, ly - rad, lx + rad, ly + rad), fill=fill, outline=(62, 36, 12, 255), width=1)
    elif kind == "terraced_ruins":
        for rad, fill in ((10.5, (214, 180, 116, 255)), (6.6, (246, 218, 138, 255))):
            pts = [
                (lx + math.cos(k * math.pi / 4.0 + math.pi / 8.0) * rad, ly + math.sin(k * math.pi / 4.0 + math.pi / 8.0) * rad)
                for k in range(8)
            ]
            draw.polygon(pts, fill=fill, outline=(58, 36, 16, 255))
        draw.rectangle((lx - 2.6, ly - 2.6, lx + 2.6, ly + 2.6), fill=(92, 58, 24, 255))
    elif kind == "rock_outcrops":
        pts = [
            (lx + math.cos(k * math.pi / 3.0 - math.pi / 6.0) * (11.0 if k % 2 == 0 else 8.8), ly + math.sin(k * math.pi / 3.0 - math.pi / 6.0) * (11.0 if k % 2 == 0 else 8.8))
            for k in range(6)
        ]
        draw.polygon(pts, fill=(196, 186, 166, 255), outline=(48, 34, 20, 255))
        inner = [(lx + math.cos(k * math.pi / 3.0) * 5.2, ly + math.sin(k * math.pi / 3.0) * 5.2) for k in range(6)]
        draw.polygon(inner, fill=(246, 208, 92, 255), outline=(64, 42, 16, 255))
    elif kind == "harbor_docks":
        draw.ellipse((lx - 10.5, ly - 10.5, lx + 10.5, ly + 10.5), fill=(32, 76, 98, 255), outline=(246, 206, 86, 255), width=2)
        draw.rectangle((lx - 7.5, ly - 2.0, lx + 7.5, ly + 2.0), fill=(214, 168, 96, 255), outline=(56, 36, 14, 255))
        draw.rectangle((lx - 2.0, ly - 6.5, lx + 2.0, ly + 6.5), fill=(246, 206, 86, 255), outline=(56, 36, 14, 255))
    elif kind == "clockwork_ring":
        draw.ellipse((lx - 11.2, ly - 11.2, lx + 11.2, ly + 11.2), fill=(232, 184, 72, 255), outline=(58, 36, 14, 255), width=2)
        draw.ellipse((lx - 6.8, ly - 6.8, lx + 6.8, ly + 6.8), fill=(42, 28, 16, 255), outline=(248, 214, 110, 255), width=1)
        for ang in (0.0, math.pi / 2.0):
            draw.line(
                [(lx - math.cos(ang) * 9.5, ly - math.sin(ang) * 9.5), (lx + math.cos(ang) * 9.5, ly + math.sin(ang) * 9.5)],
                fill=(248, 214, 110, 255),
                width=2,
            )
        draw.ellipse((lx - 3.0, ly - 3.0, lx + 3.0, ly + 3.0), fill=(255, 232, 144, 255), outline=(58, 36, 14, 255))
    elif kind == "caldera_kiln":
        draw.ellipse((lx - 11.2, ly - 11.2, lx + 11.2, ly + 11.2), fill=(112, 54, 28, 255), outline=(248, 206, 92, 255), width=2)
        draw.ellipse((lx - 7.2, ly - 7.2, lx + 7.2, ly + 7.2), fill=(224, 118, 42, 255), outline=(62, 28, 12, 255), width=1)
        draw.ellipse((lx - 3.6, ly - 3.6, lx + 3.6, ly + 3.6), fill=(255, 224, 128, 255))
    elif kind == "clockwork_gear":
        gear_pts = []
        for k in range(16):
            rad = 11.5 if k % 2 == 0 else 7.8
            ang = k * (math.pi / 8.0)
            gear_pts.append((lx + math.cos(ang) * rad, ly + math.sin(ang) * rad))
        draw.polygon(gear_pts, fill=(238, 190, 74, 255), outline=(58, 36, 14, 255))
        draw.ellipse((lx - 4.0, ly - 4.0, lx + 4.0, ly + 4.0), fill=(46, 30, 16, 255), outline=(252, 224, 132, 255))
    else:
        star_pts = [
            (lx + math.cos(k * (math.pi / 4.0) - math.pi / 2.0) * (11.5 if k % 2 == 0 else 5.0),
             ly + math.sin(k * (math.pi / 4.0) - math.pi / 2.0) * (11.5 if k % 2 == 0 else 5.0))
            for k in range(8)
        ]
        draw.polygon(star_pts, fill=(246, 206, 86, 255), outline=(64, 38, 14, 255))


def _wrap_compact_label(label: str, max_chars: int = 19) -> str:
    """Two balanced lines, breaking at a space or after a hyphen (narrow plates need hyphenated names split)."""
    if len(label) <= max_chars:
        return label
    splits = [(label[:i], label[i + 1 :]) for i, c in enumerate(label) if c == " "]
    splits += [(label[: i + 1], label[i + 1 :]) for i, c in enumerate(label[:-1]) if c == "-"]
    if not splits:
        return label
    l1, l2 = min(splits, key=lambda sp: abs(len(sp[0]) - len(sp[1])) + max(len(sp[0]), len(sp[1])))
    return l1 + "\n" + l2


def _choose_label_placement(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    label: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    plate: Plate,
    placed_boxes: list[tuple[float, float, float, float]],
    placed_leaders: list[tuple[tuple[float, float], tuple[float, float]]],
    road_px: Any,
    water_px: Any,
    full_w: int,
    full_h: int,
    is_landmark: bool = False,
) -> dict[str, Any] | None:
    wrapped = _wrap_compact_label(label)
    tb0 = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=1, align="center")
    tw, th = tb0[2] - tb0[0], tb0[3] - tb0[1]
    pad_x, pad_y = 6.0, 3.0
    pw, ph = tw + 2.0 * pad_x, th + 2.0 * pad_y

    ox, oy, plate_w, plate_h = plate
    min_x, max_x = ox + 10.0, ox + plate_w - 10.0
    min_y, max_y = oy + 52.0, oy + plate_h - 12.0

    rings = [
        (15.0, 0.0, False),
        (28.0, 32.0, True),
        (46.0, 125.0, True),
        (68.0, 260.0, True),
        (92.0, 440.0, True),
    ]
    best: tuple[float, float, float, tuple[tuple[float, float], tuple[float, float]] | None] | None = None

    for gap, ring_cost, needs_leader in rings:
        diag = gap * 0.78
        cands = [
            (cx + gap, cy - ph * 0.5),
            (cx - gap - pw, cy - ph * 0.5),
            (cx - pw * 0.5, cy - gap - ph),
            (cx - pw * 0.5, cy + gap),
            (cx + diag, cy - diag - ph),
            (cx - diag - pw, cy - diag - ph),
            (cx + diag, cy + diag),
            (cx - diag - pw, cy + diag),
            (cx + gap, cy - ph - 4.0),
            (cx + gap, cy + 4.0),
            (cx - gap - pw, cy - ph - 4.0),
            (cx - gap - pw, cy + 4.0),
            (cx - pw * 0.25, cy - gap - ph),
            (cx - pw * 0.75, cy - gap - ph),
            (cx - pw * 0.25, cy + gap),
            (cx - pw * 0.75, cy + gap),
        ]
        # sliding positions along each side, tried last so they only win where the fixed ones are blocked
        for k in range(11):
            f = k / 10.0
            cands += [(cx + gap, cy - ph * f), (cx - gap - pw, cy - ph * f), (cx - pw * f, cy - gap - ph), (cx - pw * f, cy + gap)]
        for bx0, by0 in cands:
            bx1, by1 = bx0 + pw, by0 + ph
            if bx0 < min_x or bx1 > max_x or by0 < min_y or by1 > max_y:
                continue
            coll = (bx0 - 4.0, by0 - 3.0, bx1 + 4.0, by1 + 3.0)
            if any(not (coll[2] < ob[0] or coll[0] > ob[2] or coll[3] < ob[1] or coll[1] > ob[3]) for ob in placed_boxes):
                continue
            if any(_seg_intersects_box(la, lb, coll) for la, lb in placed_leaders):
                continue

            leader_seg: tuple[tuple[float, float], tuple[float, float]] | None = None
            leader_road_pen = 0.0
            if needs_leader:
                near_x = max(bx0, min(bx1, cx))
                near_y = max(by0, min(by1, cy))
                vx, vy = near_x - cx, near_y - cy
                dist = math.hypot(vx, vy)
                if dist > 14.0:
                    sx = cx + (vx / dist) * 12.5
                    sy = cy + (vy / dist) * 12.5
                    leader_seg = ((sx, sy), (near_x, near_y))
                    if any(_seg_intersects_seg(leader_seg[0], leader_seg[1], la, lb) for la, lb in placed_leaders):
                        continue
                    if any(
                        _seg_intersects_box(leader_seg[0], leader_seg[1], ob)
                        and not (ob[0] <= cx <= ob[2] and ob[1] <= cy <= ob[3])
                        for ob in placed_boxes
                    ):
                        continue
                    for frac in (0.35, 0.55, 0.75):
                        lx_s = max(0, min(full_w - 1, int(sx + (near_x - sx) * frac)))
                        ly_s = max(0, min(full_h - 1, int(sy + (near_y - sy) * frac)))
                        if road_px[lx_s, ly_s] >= 128:
                            leader_road_pen += 22.0
                        if water_px[lx_s, ly_s] >= 128:
                            leader_road_pen += 18.0

            road_hits = 0
            water_hits = 0
            for sy_i in (0.2, 0.5, 0.8):
                sy = max(0, min(full_h - 1, int(by0 + ph * sy_i)))
                for sx_i in range(6):
                    sx = max(0, min(full_w - 1, int(bx0 + pw * (sx_i + 0.5) / 6.0)))
                    if road_px[sx, sy] >= 128:
                        road_hits += 1
                    if water_px[sx, sy] >= 128:
                        water_hits += 1
            score = ring_cost + road_hits * 22.0 + water_hits * 4.5 + leader_road_pen
            if best is None or score < best[0]:
                best = (score, bx0, by0, leader_seg)
        if best is not None and best[0] < ring_cost + 12.0:
            break

    if best is None:
        return None

    _, bx0, by0, leader_seg = best
    bx1, by1 = bx0 + pw, by0 + ph
    placed_boxes.append((bx0 - 4.0, by0 - 3.0, bx1 + 4.0, by1 + 3.0))
    if leader_seg is not None:
        placed_leaders.append(leader_seg)
    return {
        "box": (bx0, by0, bx1, by1),
        "leader": leader_seg,
        "label": wrapped,
        "font": font,
        "tb0": tb0,
        "pad_x": pad_x,
        "pad_y": pad_y,
        "is_landmark": is_landmark,
    }


def _render_placed_labels(draw: ImageDraw.ImageDraw, items: list[dict[str, Any]]) -> None:
    for item in items:
        seg = item["leader"]
        if seg is not None:
            line_col = (252, 224, 128, 230) if item["is_landmark"] else (246, 234, 206, 225)
            draw.line([seg[0], seg[1]], fill=(14, 12, 10, 205), width=3)
            draw.line([seg[0], seg[1]], fill=line_col, width=1)
    for item in items:
        bx0, by0, bx1, by1 = item["box"]
        is_lm = item["is_landmark"]
        pill_fill = (24, 18, 10, 192) if is_lm else (15, 20, 28, 182)
        pill_outline = (244, 204, 96, 175) if is_lm else (222, 204, 166, 135)
        text_fill = (255, 228, 134, 255) if is_lm else (255, 250, 236, 255)
        draw.rounded_rectangle((bx0, by0, bx1, by1), radius=5, fill=pill_fill, outline=pill_outline, width=1)
        tb0 = item["tb0"]
        tx = bx0 + item["pad_x"] - tb0[0]
        ty = by0 + item["pad_y"] - tb0[1]
        draw.multiline_text((tx + 1, ty + 1), item["label"], font=item["font"], fill=(10, 8, 6, 215), spacing=1, align="center")
        draw.multiline_text((tx, ty), item["label"], font=item["font"], fill=text_fill, spacing=1, align="center")


def _stitch_painted_underlays(
    targets: list[str],
    underlay_dir: Path,
    plates: list[Plate],
    size: tuple[int, int],
) -> Image.Image | None:
    paths = [underlay_dir / f"{cid}-underlay.png" for cid in targets]
    if not all(p.exists() for p in paths):
        return None
    canvas = Image.new("RGB", size, DEEP_SEA)
    for p, (ox, oy, pw, ph) in zip(paths, plates):
        im = Image.open(p).convert("RGB")
        if im.size != (pw, ph):
            raise ValueError(f"{p} is {im.size[0]}x{im.size[1]}, plate frame_px is {pw}x{ph}: repaint the underlay (or --no-underlay)")
        canvas.paste(im, (ox, oy))
    src = canvas.copy().load()
    c_px = canvas.load()
    seam_half = 24
    for la in plates:
        for ra in plates:
            seam_x = la[0] + la[2]
            if ra[0] != seam_x:
                continue
            for y in range(max(la[1], ra[1]), min(la[1] + la[3], ra[1] + ra[3])):
                for dx in range(-seam_half, seam_half):
                    p_l = src[seam_x - 1 if dx >= 0 else seam_x + dx, y]
                    p_r = src[seam_x if dx < 0 else seam_x + dx, y]
                    t = 0.5 * (1.0 - math.cos(math.pi * (dx + seam_half) / (2.0 * seam_half)))
                    c_px[seam_x + dx, y] = tuple(int(p_l[k] * (1.0 - t) + p_r[k] * t) for k in range(3))
    return canvas


def step5_lineage(targets: list[str], docs: list[dict[str, Any]], s4_bytes: list[bytes]) -> dict[str, Any]:
    """C3 lineage: Step 0-3 / Step 4 shas per continent plus the shared World shas the Step 4 docs were built on."""
    lineage: dict[str, Any] = {
        "step0_3_sha256": {cid: d["step0_3_sha256"] for cid, d in zip(targets, docs)},
        "step4_sha256": {cid: hashlib.sha256(raw).hexdigest() for cid, raw in zip(targets, s4_bytes)},
    }
    for key in ("world_overview_sha256", "topology_sha256"):
        values = {d.get(key) for d in docs}
        if len(values) != 1 or None in values:
            raise ValueError(f"Step 4 docs disagree on {key} (rebuild Step 4 from one World): {sorted(map(str, values))}")
        lineage[key] = values.pop()
    return lineage


def _load_studio_db() -> tuple[dict[str, Any], dict[str, Any]]:
    dist_files = list((ROOT / "content/studio/districts").rglob("*.json"))
    node_files = list((ROOT / "content/studio/nodes").rglob("*.json"))
    if not dist_files or not node_files:
        raise FileNotFoundError("Missing studio districts or nodes JSON files under content/studio/")
    all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in dist_files}
    all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in node_files}
    return all_dists, all_nodes


def write_layout_blueprints(targets: list[str], step4_dir: Path, out_dir: Path, step0_3_dir: Path | None = None) -> list[Path]:
    """Text-free Step 0-4 layout blueprint per continent at exactly frame_px (the GPT paint input)."""
    require_step0_1_gate_pass(targets, layout_order=targets)
    all_dists, all_nodes = _load_studio_db()
    written = []
    for cid in targets:
        s4_path = step4_dir / f"{cid}-step4.json"
        if not s4_path.exists():
            raise FileNotFoundError(f"Missing Step 4 input: {s4_path}")
        s4_doc = json.loads(s4_path.read_text(encoding="utf-8"))
        doc, dem = s5g.fresh_step0_3(cid, s4_doc, step0_3_dir or step4_dir.parent / "step0-3", all_dists, all_nodes)
        bp = s5g.render_step4_guided_blueprint(cid, doc, dem, step4_dir)
        if bp.size != frame_px(doc["frame_km"]):
            raise ValueError(f"{cid} blueprint {bp.size} != frame_px {frame_px(doc['frame_km'])}")
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{cid}-layout-blueprint.png"
        bp.save(path, format="PNG", optimize=True)
        written.append(path)
    return written


def render_step5_three_continents(
    step4_dir: Path,
    out_dir: Path,
    cids: list[str] | None = None,
    underlay_dir: Path | None = None,
    use_underlay: bool = True,
    step0_3_dir: Path | None = None,
) -> dict[str, Any]:
    targets = cids or STEP4_CONTINENTS
    require_step0_1_gate_pass(targets, layout_order=targets)
    all_dists, all_nodes = _load_studio_db()

    docs: list[dict[str, Any]] = []
    s4_bytes: list[bytes] = []
    s03_docs: list[dict[str, Any]] = []
    dems: list[list[list[float]]] = []
    for cid in targets:
        s4_path = step4_dir / f"{cid}-step4.json"
        if not s4_path.exists():
            raise FileNotFoundError(f"Missing Step 4 input: {s4_path}")
        raw = s4_path.read_bytes()
        s4_bytes.append(raw)
        docs.append(json.loads(raw))
        s03_doc, dem = s5g.fresh_step0_3(cid, docs[-1], step0_3_dir or step4_dir.parent / "step0-3", all_dists, all_nodes)
        if docs[-1].get("world_bbox_km") != s03_doc["world_bbox_km"]:
            raise ValueError(f"{cid}: Step 4 world_bbox_km {docs[-1].get('world_bbox_km')} != Step 0-3 {s03_doc['world_bbox_km']} (rebuild Step 4)")
        s03_docs.append(s03_doc)
        dems.append(dem)
    lineage = step5_lineage(targets, docs, s4_bytes)
    plates, (full_w, full_h), cluster_bbox_km = cluster_layout(s03_docs)
    ppk = resolve_px_per_km(s03_docs[0]["frame_km"])
    stem = targets[0] if len(targets) == 1 else "three-continents"

    # 1. Exact vector land mask & road-clearing mask (1:1 pixel registration)
    road_clear_mask = Image.new("L", (full_w, full_h), 0)
    rm_draw = ImageDraw.Draw(road_clear_mask)

    def to_px(ci: int, pt: list[float]) -> tuple[float, float]:
        return (plates[ci][0] + pt[0] * ppk, plates[ci][1] + pt[1] * ppk)

    for ci, doc in enumerate(docs):
        for r in doc["routes"]:
            pts = [to_px(ci, p) for p in r["waypoints_km"]]
            rm_draw.line(pts, fill=255, width=16)
        for n in doc["nodes"]:
            nx, ny = to_px(ci, [n["x_km"], n["y_km"]])
            rad = 24 if n["kind"] == "town" else 14
            rm_draw.ellipse((nx - rad, ny - rad, nx + rad, ny + rad), fill=255)

    # 2. F-293 Hybrid Underlay (GPT 1:1 painted underlay if present, else deterministic landform renderer)
    ul_dir = underlay_dir or out_dir
    painted_canvas = _stitch_painted_underlays(targets, ul_dir, plates, (full_w, full_h)) if use_underlay else None
    if painted_canvas is not None:
        canvas = painted_canvas
        land_mask, water_mask = cluster_masks(s03_docs, plates, (full_w, full_h))
        underlay_mode = "gpt-painted-underlay"
        underlay_lineage = {"underlay_sha256": {cid: hashlib.sha256((ul_dir / f"{cid}-underlay.png").read_bytes()).hexdigest() for cid in targets}}
    else:
        underlay_lineage = {}
        canvas, land_mask, water_mask = build_stitched_terrain(targets, s03_docs, dems, plates, (full_w, full_h), road_clear_mask)
        underlay_mode = "deterministic-landform"

    lm_px = land_mask.load()
    draw = ImageDraw.Draw(canvas, "RGBA")

    water_px = water_mask.load()
    base_underlay_img = canvas.copy()
    base_underlay_px = base_underlay_img.load()

    # Reveal narrow Step 0-3 creek water beneath registered main-road bridges where painted forest canopy hid the stream
    if underlay_mode == "gpt-painted-underlay":
        c_px = canvas.load()
        for ci, doc in enumerate(docs):
            for r in doc["routes"]:
                is_ic = bool(r.get("is_inter_continent"))
                is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
                if not is_main:
                    continue
                for br in r.get("bridge_crossings") or []:
                    bx, by = to_px(ci, [float(br["x_km"]), float(br["y_km"])])
                    ix, iy = max(0, min(full_w - 1, int(round(bx)))), max(0, min(full_h - 1, int(round(by))))
                    blue_hits = sum(
                        1
                        for dx in range(-6, 7, 3)
                        for dy in range(-6, 7, 3)
                        if _is_painted_water_rgb(base_underlay_px[max(0, min(full_w - 1, ix + dx)), max(0, min(full_h - 1, iy + dy))])
                    )
                    if blue_hits >= 5:
                        continue
                    rad = 52
                    for yy in range(max(0, iy - rad), min(full_h, iy + rad + 1)):
                        for xx in range(max(0, ix - rad), min(full_w, ix + rad + 1)):
                            in_core = water_px[xx, yy] >= 128
                            near_bank = not in_core and any(
                                water_px[max(0, min(full_w - 1, xx + bdx)), max(0, min(full_h - 1, yy + bdy))] >= 128
                                for bdx, bdy in ((-2, 0), (2, 0), (0, -2), (0, 2))
                            )
                            if not in_core and not near_bank:
                                continue
                            dist = math.hypot(xx - bx, yy - by)
                            if dist > rad:
                                continue
                            fade = max(0.0, min(1.0, 1.0 - max(0.0, dist - 26.0) / (rad - 26.0)))
                            alpha = (0.90 if in_core else 0.52) * fade
                            target_rgb = (54, 166, 178) if in_core else (34, 112, 124)
                            orig = c_px[xx, yy]
                            c_px[xx, yy] = (
                                int(orig[0] * (1.0 - alpha) + target_rgb[0] * alpha),
                                int(orig[1] * (1.0 - alpha) + target_rgb[1] * alpha),
                                int(orig[2] * (1.0 - alpha) + target_rgb[2] * alpha),
                            )

    # 5. Terrain-integrated 3-tier 90-degree top-down roads (main roads + inter-continent highways on painted map)
    routes_drawn = 0
    for tier in (0, 1, 2):
        for ci, doc in enumerate(docs):
            for r in doc["routes"]:
                is_ic = bool(r.get("is_inter_continent"))
                is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
                r_tier = 2 if is_ic else (1 if is_main else 0)
                if r_tier != tier:
                    continue
                pts = [to_px(ci, p) for p in r["waypoints_km"]]
                if len(pts) < 2:
                    continue
                routes_drawn += 1
                if tier == 0:
                    if underlay_mode != "gpt-painted-underlay":
                        draw.line(pts, fill=(72, 56, 38, 105), width=2, joint="curve")
                        draw.line(pts, fill=(214, 194, 154, 135), width=1, joint="curve")
                elif tier == 1:
                    draw.line(pts, fill=(58, 38, 22, 210), width=5, joint="curve")
                    draw.line(pts, fill=(224, 204, 166, 235), width=2, joint="curve")
                else:
                    draw.line(pts, fill=(48, 28, 12, 235), width=8, joint="curve")
                    draw.line(pts, fill=(252, 236, 188, 250), width=5, joint="curve")
                    draw.line(pts, fill=(255, 250, 232, 225), width=2, joint="curve")

    major_road_mask = Image.new("L", (full_w, full_h), 0)
    mrm_draw = ImageDraw.Draw(major_road_mask)
    for ci, doc in enumerate(docs):
        for r in doc["routes"]:
            is_ic = bool(r.get("is_inter_continent"))
            is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
            if is_main:
                pts = [to_px(ci, p) for p in r["waypoints_km"]]
                if len(pts) >= 2:
                    mrm_draw.line(pts, fill=255, width=14 if is_ic else 10)
    major_road_px = major_road_mask.load()
    water_px = water_mask.load()

    # 6. Top-down timber/stone bridges over rivers (priority-ordered, town-cleared, spatially deduplicated)
    bridge_pixel_checks: list[dict[str, Any]] = []
    bridge_queue: list[tuple[int, int, float, float, float, float, str, list[tuple[float, float]]]] = []
    town_pts: list[tuple[float, float]] = [
        to_px(ci, [n["x_km"], n["y_km"]])
        for ci, doc in enumerate(docs)
        for n in doc["nodes"]
        if n["kind"] == "town"
    ]
    for ci, doc in enumerate(docs):
        banks_by_id = {h["id"]: h["banks_polygon_km"] for h in doc.get("hydrology") or [] if h.get("banks_polygon_km")}
        for r in doc["routes"]:
            is_ic = bool(r.get("is_inter_continent"))
            is_main = is_ic or r.get("is_pilot") or r["route_type"] == "main_road"
            r_tier = 2 if is_ic else (1 if is_main else 0)
            wps = r["waypoints_km"]
            for br in r.get("bridge_crossings") or []:
                bx, by = to_px(ci, [float(br["x_km"]), float(br["y_km"])])
                best_i = min(range(len(wps)), key=lambda i: math.hypot(wps[i][0] - float(br["x_km"]), wps[i][1] - float(br["y_km"])))
                p0 = wps[max(0, best_i - 1)]
                p1 = wps[min(len(wps) - 1, best_i + 1)]
                ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                banks_px = [to_px(ci, p) for p in banks_by_id.get(br.get("hydrology_id"), [])]
                bridge_queue.append((-r_tier, ci, bx, by, ang, float(br.get("span_m", 80.0)), br["id"], banks_px))
                bridge_pixel_checks.append({"id": br["id"], "px": [round(bx, 1), round(by, 1)]})

    drawn_bridge_pts: list[tuple[float, float]] = []
    drawn_bridges_by_ci: list[list[tuple[float, float]]] = [[] for _ in docs]
    for neg_tier, ci_b, bx, by, ang, span_m, _bid, banks_px in sorted(bridge_queue, key=lambda item: (item[0], item[6])):
        r_tier = -neg_tier
        if r_tier == 0:
            if underlay_mode == "gpt-painted-underlay":
                continue
            if any(math.hypot(bx - ox, by - oy) < 14.0 for ox, oy in drawn_bridge_pts):
                continue
        else:
            if any(math.hypot(bx - ox, by - oy) < 12.0 for ox, oy in drawn_bridge_pts):
                continue

        dbx, dby = bx, by
        max_hl = 9.0
        if r_tier >= 1 and town_pts:
            ntx, nty = min(town_pts, key=lambda tp: math.hypot(tp[0] - bx, tp[1] - by))
            tdist = math.hypot(ntx - bx, nty - by)
            if tdist < 32.0 and tdist > 0.5:
                ca, sa = math.cos(ang), math.sin(ang)
                dot = (bx - ntx) * ca + (by - nty) * sa
                sign = 1.0 if dot >= 0.0 else -1.0
                push = min(15.0, max(0.0, 29.0 - tdist))
                dbx, dby = _clamp_bridge_to_waterway(bx, by, bx + sign * ca * push, by + sign * sa * push, banks_px)
                new_tdist = math.hypot(ntx - dbx, nty - dby)
                max_hl = max(5.2, min(max_hl, new_tdist - 19.0))

        _draw_bridge_icon(draw, dbx, dby, ang, span_m, r_tier, underlay_mode, max_half_l=max_hl)
        drawn_bridge_pts.append((dbx, dby))
        drawn_bridges_by_ci[ci_b].append((dbx, dby))

    # 7. 90-degree top-down landmarks (Town keeps, Iconic Landmarks, Dungeons, Hunting camps) + pill labels
    fonts_town = (load_font(18), load_font(15))
    fonts_landmark = (load_font(15), load_font(12))
    font_region = load_font(26)
    font_title = load_font(26)
    font_meta = load_font(21)

    town_reg_failures: list[str] = []
    towns_drawn = 0
    town_labels_placed = 0
    town_labels_dropped = 0
    expected_landmarks = 0
    landmark_labels_placed = 0
    landmark_labels_dropped = 0
    max_drift_m = 0.0
    for ci, doc in enumerate(docs):
        placed_boxes: list[tuple[float, float, float, float]] = []
        placed_leaders: list[tuple[tuple[float, float], tuple[float, float]]] = []
        avoid_pts: list[tuple[float, float, float]] = []

        for bx, by in drawn_bridges_by_ci[ci]:
            placed_boxes.append((bx - 12.0, by - 12.0, bx + 12.0, by + 12.0))
            avoid_pts.append((bx, by, 36.0))

        towns = [n for n in doc["nodes"] if n["kind"] == "town"]
        town_coords: dict[str, tuple[float, float]] = {}
        for t in towns:
            nx, ny = to_px(ci, [t["x_km"], t["y_km"]])
            town_coords[t["id"]] = (nx, ny)
            ix, iy = max(0, min(full_w - 1, int(round(nx)))), max(0, min(full_h - 1, int(round(ny))))
            towns_drawn += 1
            rt_x = (ix - plates[ci][0]) / ppk
            rt_y = (iy - plates[ci][1]) / ppk
            max_drift_m = max(max_drift_m, math.hypot(rt_x - t["x_km"], rt_y - t["y_km"]) * 1000.0)
            on_land = any(
                lm_px[max(0, min(full_w - 1, ix + dx)), max(0, min(full_h - 1, iy + dy))] >= 128
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
            )
            if not on_land:
                town_reg_failures.append(t["id"])
            draw.ellipse((nx - 12.2, ny - 12.2, nx + 12.2, ny + 12.2), fill=(24, 18, 12, 155))
            draw.ellipse((nx - 10.4, ny - 10.4, nx + 10.4, ny + 10.4), fill=(242, 226, 192, 255), outline=(88, 52, 24, 255), width=2)
            for dx, dy in ((-4.3, -3.7), (1.3, -4.1), (-3.7, 1.3), (1.3, 0.9)):
                draw.rectangle((nx + dx, ny + dy, nx + dx + 3.8, ny + dy + 3.5), fill=(198, 82, 48, 255))
            placed_boxes.append((nx - 13.5, ny - 13.5, nx + 13.5, ny + 13.5))
            avoid_pts.append((nx, ny, 26.0))

        visible_landmarks = [
            lm for lm in (s03_docs[ci].get("iconic_landmarks") or [])
            if lm.get("kind") != "waterfall_cascade"
        ]
        landmark_coords: list[tuple[dict[str, Any], float, float]] = []
        for lm in visible_landmarks:
            raw_lx, raw_ly = to_px(ci, [float(lm["x_km"]), float(lm["y_km"])])
            if lm.get("kind") == "caldera_kiln":
                lx, ly = raw_lx, raw_ly
            else:
                lx, ly = _nudge_clear_icon_pos(
                    raw_lx, raw_ly, plates[ci], avoid_pts, major_road_px, lm_px, water_px, full_w, full_h, max_shift=44.0, road_clear_rad=12, water_clear_rad=9, base_px=base_underlay_px
                )
            _draw_iconic_landmark_emblem(draw, str(lm.get("kind", "")), lx, ly)
            placed_boxes.append((lx - 14.0, ly - 14.0, lx + 14.0, ly + 14.0))
            avoid_pts.append((lx, ly, 24.0))
            landmark_coords.append((lm, lx, ly))

        for n in doc["nodes"]:
            if n["kind"] not in ("dungeon", "hunting_area"):
                continue
            raw_x, raw_y = to_px(ci, [n["x_km"], n["y_km"]])
            nx, ny = _nudge_clear_icon_pos(
                raw_x, raw_y, plates[ci], avoid_pts, major_road_px, lm_px, water_px, full_w, full_h, max_shift=54.0, road_clear_rad=8, water_clear_rad=6, base_px=base_underlay_px
            )
            if n["kind"] == "dungeon":
                pts = [(nx, ny - 7.5), (nx + 7.5, ny), (nx, ny + 7.5), (nx - 7.5, ny)]
                draw.polygon(pts, fill=(142, 78, 204, 248), outline=(24, 14, 38, 255))
                placed_boxes.append((nx - 9.0, ny - 9.0, nx + 9.0, ny + 9.0))
                avoid_pts.append((nx, ny, 16.0))
            else:
                pts = [(nx, ny - 6.0), (nx + 5.6, ny + 4.4), (nx - 5.6, ny + 4.4)]
                draw.polygon(pts, fill=(44, 172, 108, 235), outline=(14, 38, 24, 255))
                placed_boxes.append((nx - 7.5, ny - 7.5, nx + 7.5, ny + 7.5))
                avoid_pts.append((nx, ny, 14.0))

        def crowd_density(t: dict[str, Any]) -> tuple[int, str]:
            tx, ty = town_coords[t["id"]]
            neighbors = sum(
                1 for other in towns
                if other["id"] != t["id"] and math.hypot(town_coords[other["id"]][0] - tx, town_coords[other["id"]][1] - ty) < 220.0
            )
            return (-neighbors, t["id"])

        def place_label(x: float, y: float, name: str, fonts: tuple[Any, ...], is_landmark: bool) -> dict[str, Any] | None:
            # a smaller font is the fallback where narrow L0 plates leave no room at full size
            for font in fonts:
                choice = _choose_label_placement(
                    draw, x, y, name, font, plates[ci], placed_boxes, placed_leaders, major_road_px, water_px, full_w, full_h, is_landmark=is_landmark
                )
                if choice is not None:
                    return choice
            return None

        label_draw_queue: list[dict[str, Any]] = []
        for t in sorted(towns, key=crowd_density):
            nx, ny = town_coords[t["id"]]
            choice = place_label(nx, ny, t["name"], fonts_town, False)
            if choice is not None:
                label_draw_queue.append(choice)
                town_labels_placed += 1
            else:
                town_labels_dropped += 1

        for lm, lx, ly in landmark_coords:
            l_name = str(lm.get("name", ""))
            if not l_name:
                continue
            expected_landmarks += 1
            choice = place_label(lx, ly, l_name, fonts_landmark, True)
            if choice is not None:
                label_draw_queue.append(choice)
                landmark_labels_placed += 1
            else:
                landmark_labels_dropped += 1

        _render_placed_labels(draw, label_draw_queue)

    out_dir.mkdir(parents=True, exist_ok=True)

    def fmt_path(p: Path) -> str:
        try:
            return str(p.relative_to(ROOT))
        except ValueError:
            return str(p.name)

    plate_paths: dict[str, str] = {}
    plate_sha256: dict[str, str] = {}
    for cid, (ox, oy, pw, ph) in zip(targets, plates):
        crop = canvas.crop((ox, oy, ox + pw, oy + ph))
        p_out = out_dir / f"{cid}-step5.png"
        crop.save(p_out, format="PNG", optimize=True)
        plate_paths[cid] = fmt_path(p_out)
        plate_sha256[cid] = hashlib.sha256(p_out.read_bytes()).hexdigest()

    canvas_path = out_dir / f"{stem}-step5-canvas.png"
    canvas.save(canvas_path, format="PNG", optimize=True)

    # Framed presentation sheet: title bar + world-registered map + legend/scale bar (min width fits the legend)
    top_h, bot_h, pad = 64, 64, 24
    sheet = Image.new("RGB", (max(full_w + 2 * pad, 2200), full_h + top_h + bot_h), (16, 22, 34))
    sheet.paste(canvas, (pad, top_h))
    sdraw = ImageDraw.Draw(sheet, "RGBA")
    sdraw.rectangle((pad - 2, top_h - 2, pad + full_w + 2, top_h + full_h + 2), outline=(148, 128, 92, 220), width=3)

    sdraw.text(
        (pad, 18),
        f"ATLAS WORLD — STEP 5 CANONICAL 90° TOP-DOWN MAP ART (1:1 VECTOR + DEM REGISTERED · {routes_drawn} ROUTES · {len(bridge_pixel_checks)} BRIDGES)",
        font=font_title,
        fill=(248, 242, 226, 255),
    )
    for s03_doc, (ox, oy, pw, _) in zip(s03_docs, plates):
        rname = s03_doc["title"].split(" — ")[0].upper()
        rx, ry = pad + ox + pw // 2, top_h + oy
        tb = sdraw.textbbox((0, 0), rname, font=font_region)
        tw = tb[2] - tb[0]
        sdraw.rectangle((rx - tw // 2 - 14, ry + 12, rx + tw // 2 + 14, ry + 44), fill=(16, 22, 34, 175), outline=(214, 192, 146, 180))
        sdraw.text((rx - tw // 2, ry + 16), rname, font=font_region, fill=(248, 238, 212, 255))

    # Metric scale bar, two segments of the longest 2 / 1 / 0.5 km that fits 250 px (0-2-4 km at 100 px/km, 0-1-2 km at 250)
    seg_km = next(km for km in (2, 1, 0.5, 0.25) if km * ppk <= 250 or km == 0.25)
    seg = round(seg_km * ppk)
    by_bar = top_h + full_h + 22
    sdraw.rectangle((pad, by_bar, pad + seg, by_bar + 10), fill=(246, 232, 196, 255), outline=(80, 66, 46, 255))
    sdraw.rectangle((pad + seg, by_bar, pad + 2 * seg, by_bar + 10), fill=(92, 76, 54, 255), outline=(246, 232, 196, 255))
    sdraw.text((pad, by_bar + 14), "0 km", font=font_meta, fill=(228, 222, 208, 255))
    sdraw.text((pad + seg - 10, by_bar + 14), f"{seg_km:g} km", font=font_meta, fill=(228, 222, 208, 255))
    sdraw.text((pad + 2 * seg - 18, by_bar + 14), f"{2 * seg_km:g} km (1 unit = 1m)", font=font_meta, fill=(228, 222, 208, 255))

    lx_cur = pad + 640
    ly_mid = by_bar + 12

    def _draw_legend_text(x_start: int, text: str, fill: tuple[int, int, int, int] = (238, 240, 245, 255)) -> int:
        tb = sdraw.textbbox((0, 0), text, font=font_meta)
        sdraw.text((x_start, ly_mid - (tb[3] - tb[1]) // 2 - tb[1]), text, font=font_meta, fill=fill)
        return x_start + (tb[2] - tb[0]) + 42

    sdraw.line([(lx_cur, ly_mid), (lx_cur + 36, ly_mid)], fill=(48, 28, 12, 255), width=8)
    sdraw.line([(lx_cur, ly_mid), (lx_cur + 36, ly_mid)], fill=(252, 236, 188, 255), width=5)
    sdraw.line([(lx_cur, ly_mid), (lx_cur + 36, ly_mid)], fill=(255, 250, 232, 255), width=2)
    lx_cur = _draw_legend_text(lx_cur + 46, "Inter-Continent Highway")

    sdraw.line([(lx_cur, ly_mid), (lx_cur + 30, ly_mid)], fill=(58, 38, 22, 255), width=5)
    sdraw.line([(lx_cur, ly_mid), (lx_cur + 30, ly_mid)], fill=(224, 204, 166, 255), width=2)
    lx_cur = _draw_legend_text(lx_cur + 40, "Main Road")

    _draw_bridge_icon(sdraw, lx_cur + 12, ly_mid, 0.0, 90.0, 1, underlay_mode, max_half_l=8.5)
    lx_cur = _draw_legend_text(lx_cur + 32, "Bridge")

    sdraw.ellipse((lx_cur, ly_mid - 10, lx_cur + 20, ly_mid + 10), fill=(242, 226, 192, 255), outline=(88, 52, 24, 255), width=2)
    sdraw.rectangle((lx_cur + 6, ly_mid - 4, lx_cur + 14, ly_mid + 4), fill=(198, 82, 48, 255))
    lx_cur = _draw_legend_text(lx_cur + 30, "Town / Settlement")

    _draw_iconic_landmark_emblem(sdraw, "sun_pyramid", lx_cur + 11, ly_mid)
    lx_cur = _draw_legend_text(lx_cur + 32, "Iconic Landmark", fill=(255, 230, 146, 255))

    sdraw.polygon([(lx_cur + 9, ly_mid - 9), (lx_cur + 18, ly_mid), (lx_cur + 9, ly_mid + 9), (lx_cur, ly_mid)], fill=(142, 78, 204, 255), outline=(24, 14, 38, 255))
    lx_cur = _draw_legend_text(lx_cur + 28, "Dungeon")

    sdraw.polygon([(lx_cur + 9, ly_mid - 8), (lx_cur + 17, ly_mid + 7), (lx_cur + 1, ly_mid + 7)], fill=(44, 172, 108, 255), outline=(14, 38, 24, 255))
    _draw_legend_text(lx_cur + 27, "Hunting Area")

    sheet_path = out_dir / (f"{stem}-step5-sheet.png" if stem in targets else f"{stem}-step5.png")
    sheet.save(sheet_path, format="PNG", optimize=True)

    # Also save a crisp 1920px preview copy for vision_qa & web preview
    preview_path = out_dir / f"{stem}-step5-preview.png"
    prev_h = int(round(sheet.height * (1920.0 / sheet.width)))
    sheet.resize((1920, prev_h), Image.Resampling.LANCZOS).save(preview_path, format="PNG", optimize=True)

    expected_routes = sum(len(d["routes"]) for d in docs)
    expected_bridges = sum(len(r.get("bridge_crossings") or []) for d in docs for r in d["routes"])
    expected_towns = sum(1 for d in docs for n in d["nodes"] if n["kind"] == "town")

    manifest = {
        "schema_version": "5.0.0-step5-map-art",
        "underlay_mode": underlay_mode,
        "continents": targets,
        "px_per_km": ppk,
        "continent_plate_px": {cid: [pw, ph] for cid, (_, _, pw, ph) in zip(targets, plates)},
        "plate_offsets_px": {cid: [ox, oy] for cid, (ox, oy, _, _) in zip(targets, plates)},
        "cluster_bbox_km": cluster_bbox_km,
        "supercontinent_canvas_px": [full_w, full_h],
        "framed_sheet_px": [sheet.width, sheet.height],
        "plates": plate_paths,
        "plate_sha256": plate_sha256,
        "stitched_canvas": fmt_path(canvas_path),
        "canvas_sha256": hashlib.sha256(canvas_path.read_bytes()).hexdigest(),
        "stitched_sheet": fmt_path(sheet_path),
        "stitched_sha256": hashlib.sha256(sheet_path.read_bytes()).hexdigest(),
        "preview_png": fmt_path(preview_path),
        "preview_sha256": hashlib.sha256(preview_path.read_bytes()).hexdigest(),
        **lineage,
        **underlay_lineage,
        "verification": {
            "expected_routes": expected_routes,
            "total_routes_rendered": routes_drawn,
            "expected_bridges": expected_bridges,
            "total_bridges_rendered": len(bridge_pixel_checks),
            "unique_bridges_drawn": len(drawn_bridge_pts),
            "expected_towns": expected_towns,
            "total_towns_verified": towns_drawn,
            "town_labels_placed": town_labels_placed,
            "town_labels_dropped": town_labels_dropped,
            "expected_landmarks": expected_landmarks,
            "landmark_labels_placed": landmark_labels_placed,
            "landmark_labels_dropped": landmark_labels_dropped,
            "town_registration_failures": town_reg_failures,
            "max_registration_drift_m": round(max_drift_m, 2),
        },
    }
    manifest_path = out_dir / f"{stem}-step5-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Step 5 Deterministic 90-Degree Top-Down Map Art Renderer.")
    parser.add_argument("--step4-dir", type=Path, default=ROOT / "content/studio/maps/step4")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "content/studio/maps/step5")
    parser.add_argument("--underlay-dir", type=Path, default=None)
    parser.add_argument("--step0-3-dir", type=Path, default=None, help="on-disk Step 0-3 docs the Step 4 docs were built on (default: <step4-dir>/../step0-3)")
    parser.add_argument("--no-underlay", action="store_true")
    parser.add_argument("--continent", default=None, help="render one continent (e.g. continent-01-hearthbloom-basin)")
    parser.add_argument("--layout-blueprint", action="store_true", help="write <cid>-layout-blueprint.png at frame_px per target")
    args = parser.parse_args(argv)

    if args.continent and args.continent not in s03.BIOME_PROFILES:
        print(f"ERROR: unknown continent {args.continent}", file=sys.stderr)
        return 2
    targets = [args.continent] if args.continent else STEP4_CONTINENTS
    if args.continent and not args.layout_blueprint and args.out_dir.resolve() == (ROOT / "content/studio/maps/step5").resolve():
        print("ERROR: single-continent Step 5 renders are review-only (the studio maps index has no entries for them); pass --out-dir outside content/", file=sys.stderr)
        return 2

    try:
        require_step0_1_gate_pass(targets, layout_order=targets)
    except Step01GateError as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 1

    try:
        if args.layout_blueprint:
            for path in write_layout_blueprints(targets, args.step4_dir, args.out_dir, args.step0_3_dir):
                with Image.open(path) as im:
                    print(f"[OK] {path} {im.size[0]}x{im.size[1]}")
            return refresh_studio_maps_index(args.out_dir)
        manifest = render_step5_three_continents(
            args.step4_dir,
            args.out_dir,
            cids=targets,
            underlay_dir=args.underlay_dir,
            use_underlay=not args.no_underlay,
            step0_3_dir=args.step0_3_dir,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    v = manifest["verification"]
    ok = (
        not v["town_registration_failures"]
        and v["total_routes_rendered"] == v["expected_routes"]
        and v["total_bridges_rendered"] == v["expected_bridges"]
        and v["total_towns_verified"] == v["expected_towns"]
        and v["town_labels_dropped"] == 0
        and v["landmark_labels_dropped"] == 0
        and v["max_registration_drift_m"] <= 8.0
    )
    print(
        f"[{'PASS' if ok else 'FAIL'}] Step 5 90-deg Map Art: canvas={manifest['supercontinent_canvas_px']} "
        f"routes={v['total_routes_rendered']}/{v['expected_routes']} bridges={v['total_bridges_rendered']}/{v['expected_bridges']} "
        f"(drawn={v['unique_bridges_drawn']}) towns={v['total_towns_verified']}/{v['expected_towns']} "
        f"labels=towns:{v['town_labels_placed']}/{v['expected_towns']},landmarks:{v['landmark_labels_placed']}/{v['expected_landmarks']} "
        f"max_drift={v['max_registration_drift_m']}m reg_fail={v['town_registration_failures']} canvas_sha256={manifest['canvas_sha256'][:12]}"
    )
    return refresh_studio_maps_index(args.out_dir) if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
