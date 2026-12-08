#!/usr/bin/env python3
"""Step 4 vector viewer: true 2D L0 `world_bbox_km` layout, HTML (toggleable SVG) + deterministic PIL PNG.

Scene coordinates are metres in world space relative to the min corner of the cluster bbox (contract C2).
Both outputs draw the same primitive list, so the PNG is a faithful no-browser export of the HTML layers.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import continent_step0_3_pipeline as s03
from step5_qa_gate import resolve_px_per_km

HEADER_H = 72
LAND, SEA, WATER_FILL, WATER_DEEP = "#6e8b6a", "#143747", "#2aa6c0", "#1f8aa6"
STEP4_SUFFIX = "-step4.json"
STEP03_SUFFIX = "-step0-3.json"
SHORE = "#8ef0fa"
HALO_PX = 2
LABEL_RANK = {"nodes": 0, "landmarks": 1, "districts": 2}
LABEL_DIRS = [(1, 0), (0, -1), (0, 1), (-1, 0), (1, -1), (-1, -1), (1, 1), (-1, 1)]
LABEL_PAD_PX = 4.0
DUP_LABEL_M = 1500.0
_FONTS: dict = {}

LAYERS = [
    ("land", "Landmass", True),
    ("biomes", "Biome zones", True),
    ("relief", "Chasms/ridges/craters", True),
    ("contours", "Contours 50 m", True),
    ("water", "Rivers & lakes", True),
    ("flow", "Flow chevrons", True),
    ("loops", "Field loops", False),
    ("t3", "Tier 3 trails", True),
    ("t2", "Tier 2 main roads", True),
    ("t1", "Tier 1 highways", True),
    ("bridges", "Bridges", True),
    ("portals", "Border portals", True),
    ("frames", "Continent frames", True),
    ("landmarks", "Iconic landmarks", True),
    ("districts", "District labels", True),
    ("nodes", "Towns / hunting / dungeons", True),
]
ROUTE_STYLE = {"t1": ("#fff2c6", 3.2), "t2": ("#f2d694", 2.4), "t3": ("#d9bf8c", 1.6), "loops": ("#bfa67a", 1.2)}
LEGEND = [
    ("dot", "#c44530", "Town"),
    ("tri", "#38b864", "Hunting area"),
    ("dia", "#9b59d0", "Dungeon"),
    ("dot", "#e8b84b", "Iconic landmark"),
    ("sq", "#a85d2b", "Bridge"),
    ("ring", "#ff9f43", "Border portal"),
    ("line", "#fff2c6", "Tier 1 highway"),
    ("line", "#f2d694", "Tier 2 main road"),
    ("line", "#d9bf8c", "Tier 3 trail"),
    ("sq", WATER_DEEP, "River / lake"),
    ("sq", "#9a5a7a", "Chasm / rift"),
    ("line", "#4a3018", "Contour (50 m)"),
]


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def discover(step03_dir: Path, step4_dir: Path) -> list[str]:
    ids03 = {p.name[: -len(STEP03_SUFFIX)] for p in step03_dir.glob(f"*{STEP03_SUFFIX}")}
    ids4 = {p.name[: -len(STEP4_SUFFIX)] for p in step4_dir.glob(f"*{STEP4_SUFFIX}")}
    for cid in sorted(ids03 ^ ids4):
        print(f"skip {cid}: only one of Step 0-3 / Step 4 present", file=sys.stderr)
    return sorted(ids03 & ids4)


def contour_segments(dem: list[list[float]], sea: list[list[bool]], w_km: float, h_km: float) -> list[tuple[int, list[tuple[float, float, float, float]]]]:
    ny, nx = len(dem), len(dem[0])
    dx, dy = w_km / (nx - 1), h_km / (ny - 1)
    top = max(max(row) for row in dem)
    out = []
    lv = 50.0
    while lv <= top:
        segs = []
        for iy in range(0, ny - 1, 2):
            iy2 = min(ny - 1, iy + 2)
            for ix in range(0, nx - 1, 2):
                ix2 = min(nx - 1, ix + 2)
                if sea[iy][ix] and sea[iy][ix2] and sea[iy2][ix] and sea[iy2][ix2]:
                    continue
                v00, v10, v11, v01 = dem[iy][ix], dem[iy][ix2], dem[iy2][ix2], dem[iy2][ix]
                if len({v00 >= lv, v10 >= lv, v11 >= lv, v01 >= lv}) == 1:
                    continue
                x0, x1, y0, y1 = ix * dx, ix2 * dx, iy * dy, iy2 * dy

                def t(a: float, b: float) -> float:
                    return 0.5 if abs(b - a) < 1e-9 else max(0.0, min(1.0, (lv - a) / (b - a)))

                pts = []
                if (v00 >= lv) != (v10 >= lv):
                    pts.append((x0 + (x1 - x0) * t(v00, v10), y0))
                if (v10 >= lv) != (v11 >= lv):
                    pts.append((x1, y0 + (y1 - y0) * t(v10, v11)))
                if (v11 >= lv) != (v01 >= lv):
                    pts.append((x0 + (x1 - x0) * t(v01, v11), y1))
                if (v01 >= lv) != (v00 >= lv):
                    pts.append((x0, y0 + (y1 - y0) * t(v00, v01)))
                for i in range(0, len(pts) - 1, 2):
                    segs.append((*pts[i], *pts[i + 1]))
        if segs:
            out.append((int(lv), segs))
        lv += 50.0
    return out


def _ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 40) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _rgb_hex(rgb: list[int]) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


def font(size: float):
    from PIL import ImageFont

    s = max(8, round(size))
    return _FONTS.setdefault(s, ImageFont.load_default(size=s))


def _overlaps(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] + LABEL_PAD_PX and b[0] < a[2] + LABEL_PAD_PX and a[1] < b[3] + LABEL_PAD_PX and b[1] < a[3] + LABEL_PAD_PX


def _label_key(s: str) -> str:
    return "".join(ch for ch in s.casefold() if ch.isalnum())


def place_labels(prims: list[dict], w_m: float, h_m: float, px_per_m: float) -> dict:
    """Greedy bbox placement in PNG pixel space (towns, then landmarks, then districts); the SVG reuses the result."""
    W, H = w_m * px_per_m, h_m * px_per_m
    stats = {"placed": 0, "suppressed_duplicates": 0, "dropped_districts": 0, "forced_overlaps": 0}
    kept: list[dict] = []
    boxes: list[tuple] = []
    for p in sorted((q for q in prims if q["t"] == "text"), key=lambda q: LABEL_RANK[q["layer"]]):
        district = p["layer"] == "districts"
        if district and any(
            q["layer"] != "districts" and _label_key(q["s"]) == _label_key(p["s"]) and math.dist((q["x"], q["y"]), (p["x"], p["y"])) <= DUP_LABEL_M for q in kept
        ):
            p["drop"] = True
            stats["suppressed_duplicates"] += 1
            continue
        l, t, r, b = font(p["size"]).getbbox(p["s"], anchor="mm", stroke_width=HALO_PX)
        x, y, g = p["x"] * px_per_m, p["y"] * px_per_m, p["gap"]
        options = []
        for ux, uy in ([(0, 0)] if district else []) + LABEL_DIRS:
            cx, cy = x + ux * (g + (r - l) / 2), y + uy * (g + (b - t) / 2)
            options.append((cx + l, cy + t, cx + r, cy + b))
        inside = [o for o in options if o[0] >= 0 and o[1] >= 0 and o[2] <= W and o[3] <= H] or options
        box = next((o for o in inside if not any(_overlaps(o, q) for q in boxes)), None)
        if box is None:
            if district:
                p["drop"] = True
                stats["dropped_districts"] += 1
                continue
            box = inside[0]
            stats["forced_overlaps"] += 1
        boxes.append(box)
        kept.append(p)
        p["cx"], p["cy"] = (box[0] - l) / px_per_m, (box[1] - t) / px_per_m
        p["box"] = [v / px_per_m for v in box]
        stats["placed"] += 1
    prims[:] = [q for q in prims if not q.get("drop")]
    return stats


def build_scene(step03_dir: Path, step4_dir: Path, cids: list[str]) -> dict:
    docs = {cid: (_read(step03_dir / f"{cid}{STEP03_SUFFIX}"), _read(step4_dir / f"{cid}{STEP4_SUFFIX}")) for cid in cids}
    boxes = {cid: d4["world_bbox_km"] for cid, (_, d4) in docs.items()}
    X0, Y0 = min(b[0] for b in boxes.values()), min(b[1] for b in boxes.values())
    X1, Y1 = max(b[2] for b in boxes.values()), max(b[3] for b in boxes.values())
    dists_db = {j["id"]: j for j in (_read(p) for p in (ROOT / "content/studio/districts").rglob("*.json"))}
    nodes_db = {j["id"]: j for j in (_read(p) for p in (ROOT / "content/studio/nodes").rglob("*.json"))}

    prims: list[dict] = []
    counts = {"nodes": 0, "routes": 0}
    names: list[str] = []
    frames: dict[str, dict] = {}

    for cid in cids:
        d03, d4 = docs[cid]
        fr = d03["frame_km"]
        ppk = resolve_px_per_km(fr)
        ox, oy = (boxes[cid][0] - X0) * 1000.0, (boxes[cid][1] - Y0) * 1000.0
        frames[cid] = {"w_km": fr["width_km"], "h_km": fr["height_km"], "ox_m": ox, "oy_m": oy}

        def W(pt, ox=ox, oy=oy):
            return (ox + pt[0] * 1000.0, oy + pt[1] * 1000.0)

        def poly(layer, pts, fill, alpha=1.0, stroke=None, sw=0.0, ref=None):
            prims.append({"t": "poly", "layer": layer, "pts": [W(p) for p in pts], "fill": fill, "alpha": alpha, "stroke": stroke, "sw": sw, "ref": ref})

        def line(layer, pts, color, sw, alpha=1.0, dash=False, oid=None, tip=None):
            prims.append({"t": "line", "layer": layer, "pts": [W(p) for p in pts], "color": color, "sw": sw, "alpha": alpha, "dash": dash, "id": oid, "tip": tip})

        def mark(layer, shape, pt, color, r, oid=None, tip=None):
            x, y = W(pt)
            prims.append({"t": "mark", "layer": layer, "shape": shape, "x": x, "y": y, "color": color, "r": r, "id": oid, "tip": tip})

        def text(layer, pt, s, size, color, gap, italic=False):
            x, y = W(pt)
            prims.append({"t": "text", "layer": layer, "x": x, "y": y, "gap": gap, "s": s, "size": size, "color": color, "italic": italic})

        names.append(str(d4.get("title") or cid).split(" — ")[0])
        poly("land", d03.get("landmass_km") or [], LAND)
        for isl in d03.get("islands_km") or []:
            if isl:
                poly("land", isl, LAND)
        for z in d03.get("macro_zones") or []:
            poly("biomes", z["poly_km"], _rgb_hex(z["ground_rgb"]), 0.78)
        for m in d03.get("chasm_masks") or []:
            poly("relief", m["polygon_km"], "#9a5a7a", 0.55)
        for r in d03.get("escarpment_ridges") or []:
            line("relief", r["pts"], _rgb_hex(r.get("color_rgb") or [150, 140, 130]), max(2.0, r.get("width_km", 40.0 / ppk) * ppk * 0.5), 0.55)
        for r in d03.get("ridges") or []:
            poly("relief", _ellipse(r["x_km"], r["y_km"], r["rx_km"], r["ry_km"]), "#8a7458", 0.30)
        for c in d03.get("crater_basins") or []:
            rx, ry, rim = c["inner_rx_km"], c["inner_ry_km"], c["rim_width_km"]
            poly("relief", _ellipse(*c["center_km"], rx + rim, ry + rim), _rgb_hex(c.get("color_rgb") or [210, 118, 68]), 0.35, "#8a4220", 1.2)
            poly("relief", _ellipse(*c["center_km"], rx, ry), "#4a3a30", 0.3)

        dem_doc = s03.generate_continent(cid, dists_db, nodes_db)
        for level, segs in contour_segments(dem_doc[1], dem_doc[2], fr["width_km"], fr["height_km"]):
            for s in segs:
                line("contours", [(s[0], s[1]), (s[2], s[3])], "#4a3018", 1.0 if level % 100 else 1.6, 0.32 if level % 100 else 0.5)

        for h in d03.get("hydrology") or []:
            if h.get("kind") == "lake":
                islands = h.get("island_polygons_km") or []
                ref = f"lake:{h.get('id')}"
                if h.get("outer_polygon_km"):
                    poly("water", h["outer_polygon_km"], WATER_FILL, 1.0, SHORE, 1.4, f"{ref}:outer")
                elif islands:
                    poly("water", h.get("polygon_km") or [], WATER_FILL, ref=f"{ref}:polygon")
                else:
                    poly("water", h.get("polygon_km") or [], WATER_FILL, 1.0, SHORE, 1.4, f"{ref}:polygon")
                for isl in islands:
                    poly("water", isl, LAND, 1.0, SHORE, 1.2, f"{ref}:island")
            elif h.get("banks_polygon_km"):
                poly("water", h["banks_polygon_km"], WATER_DEEP, 1.0, "#7de0f0", 1.0)
        for h in d03.get("hydrology") or []:
            cl = h.get("centerline_smooth_km") or []
            if h.get("kind") in ("river", "creek") and len(cl) >= 2:
                acc, last = 0.0, 0
                for i in range(1, len(cl)):
                    acc += math.dist(cl[i], cl[i - 1])
                    if acc >= 0.8:
                        a, b = cl[last], cl[i]
                        mark("flow", "chev", cl[i], "#d9f8ff", 4.5)
                        prims[-1]["ang"] = math.atan2(b[1] - a[1], b[0] - a[0])
                        acc, last = 0.0, i

        seen_bridges = set()
        for r in d4.get("routes") or []:
            counts["routes"] += 1
            tier = "loops" if r.get("is_loop_trail") else "t1" if (r.get("route_type") == "highway" or r.get("is_inter_continent")) else "t2" if r.get("route_type") == "main_road" else "t3"
            color, sw = ROUTE_STYLE[tier]
            wp = r.get("waypoints_km") or []
            tip = f"{r['id']} | {r.get('route_type')} | {r.get('length_km')} km"
            if len(wp) >= 2:
                line(tier, wp, "#2b2117", sw + 1.6, 0.8, oid=None)
                line(tier, wp, color, sw, 1.0, dash=tier == "loops", oid=r["id"], tip=tip)
            for b in r.get("bridge_crossings") or []:
                if b["id"] not in seen_bridges:
                    seen_bridges.add(b["id"])
                    mark("bridges", "sq", (b["x_km"], b["y_km"]), "#a85d2b", 4.0, b["id"], f"{b['id']} | {b.get('span_m')} m")
            if r.get("portal_id") and wp:
                edge = min((wp[0], wp[-1]), key=lambda p: min(p[0], fr["width_km"] - p[0], p[1], fr["height_km"] - p[1]))
                mark("portals", "ring", edge, "#ff9f43", 6.0, r["portal_id"] + "@" + cid, f"portal {r['portal_id']}")

        for lm in d03.get("iconic_landmarks") or []:
            mark("landmarks", "dot", (lm["x_km"], lm["y_km"]), "#e8b84b", 4.5, lm["id"], lm.get("name"))
            text("landmarks", (lm["x_km"], lm["y_km"]), lm.get("name", lm["id"]), 10, "#ffe9a8", 7)
        for d in d03.get("districts") or []:
            if d.get("center_km"):
                text("districts", d["center_km"], d["name"], 11, "#f4ecd6", 2, True)
        for n in d4.get("nodes") or d03.get("nodes") or []:
            counts["nodes"] += 1
            shape = {"town": "dot", "dungeon": "dia"}.get(n.get("kind"), "tri")
            color = {"town": "#c44530", "dungeon": "#9b59d0"}.get(n.get("kind"), "#38b864")
            mark("nodes", shape, (n["x_km"], n["y_km"]), color, 6.0 if shape == "dot" else 5.5, n["id"], f"{n.get('name')} ({n.get('kind')}) {n['id']}")
            if n.get("kind") == "town":
                text("nodes", (n["x_km"], n["y_km"]), n.get("name", n["id"]), 13, "#fff8e7", 9)
        poly("frames", [(0, 0), (fr["width_km"], 0), (fr["width_km"], fr["height_km"]), (0, fr["height_km"])], None, 1.0, "#ff6b6b", 1.6)

    total_w, total_h = (X1 - X0) * 1000.0, (Y1 - Y0) * 1000.0
    label_stats = place_labels(prims, total_w, total_h, ppk / 1000.0)
    frame_label = " + ".join(f"{f['w_km']:g}x{f['h_km']:g} km" for f in frames.values())
    return {
        "cids": cids,
        "w_m": total_w,
        "h_m": total_h,
        "px_per_km": ppk,
        "title": " + ".join(names),
        "subtitle": f"Step 4 Vector Viewer | frame {frame_label} | {counts['nodes']} nodes | {counts['routes']} routes",
        "prims": prims,
        "labels": label_stats,
    }


def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _mark_svg(p: dict, k: float) -> str:
    x, y, r, c = p["x"], p["y"], p["r"] * k, p["color"]
    shape = p["shape"]
    if shape == "dot":
        body = f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="{c}" stroke="#fff5d6" stroke-width="{_n(2 * k)}"/>'
    elif shape == "ring":
        body = f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="none" stroke="{c}" stroke-width="{_n(2.4 * k)}"/>'
    elif shape == "sq":
        body = f'<rect x="{_n(x - r)}" y="{_n(y - r)}" width="{_n(2 * r)}" height="{_n(2 * r)}" fill="{c}" stroke="#fff2c6" stroke-width="{_n(k)}"/>'
    elif shape == "dia":
        pts = f"{_n(x)},{_n(y - r)} {_n(x + r)},{_n(y)} {_n(x)},{_n(y + r)} {_n(x - r)},{_n(y)}"
        body = f'<polygon points="{pts}" fill="{c}" stroke="#fff" stroke-width="{_n(k)}"/>'
    elif shape == "chev":
        a, d = p["ang"], r
        tip = (x + d * math.cos(a), y + d * math.sin(a))
        l1 = (x + d * math.cos(a + 2.5), y + d * math.sin(a + 2.5))
        l2 = (x + d * math.cos(a - 2.5), y + d * math.sin(a - 2.5))
        body = f'<polyline points="{_n(l1[0])},{_n(l1[1])} {_n(tip[0])},{_n(tip[1])} {_n(l2[0])},{_n(l2[1])}" fill="none" stroke="{c}" stroke-width="{_n(1.6 * k)}"/>'
    else:
        pts = f"{_n(x)},{_n(y - r)} {_n(x + r)},{_n(y + r * 0.8)} {_n(x - r)},{_n(y + r * 0.8)}"
        body = f'<polygon points="{pts}" fill="{c}" stroke="#102818" stroke-width="{_n(k)}"/>'
    if p.get("id"):
        return f'<g id="{html.escape(p["id"])}" data-id="{html.escape(p["id"])}"><title>{html.escape(p.get("tip") or p["id"])}</title>{body}</g>'
    return body


def _svg_layer(prims: list[dict], k: float) -> str:
    out = []
    for p in prims:
        if p["t"] == "poly":
            fill = f'fill="{p["fill"]}" fill-opacity="{p["alpha"]}"' if p["fill"] else 'fill="none"'
            stroke = f' stroke="{p["stroke"]}" stroke-width="{_n(p["sw"] * k)}"' if p["stroke"] else ""
            ref = f' data-ref="{html.escape(p["ref"])}"' if p.get("ref") else ""
            out.append(f'<polygon{ref} points="{" ".join(f"{_n(x)},{_n(y)}" for x, y in p["pts"])}" {fill}{stroke}/>')
        elif p["t"] == "line":
            attrs = f'stroke="{p["color"]}" stroke-opacity="{p["alpha"]}" stroke-width="{_n(p["sw"] * k)}" fill="none" stroke-linecap="round" stroke-linejoin="round"'
            if p["dash"]:
                attrs += f' stroke-dasharray="{_n(5 * k)},{_n(4 * k)}"'
            ident = f' id="{html.escape(p["id"])}" data-id="{html.escape(p["id"])}"' if p.get("id") else ""
            tip = f"<title>{html.escape(p['tip'])}</title>" if p.get("tip") else ""
            out.append(f'<polyline{ident} points="{" ".join(f"{_n(x)},{_n(y)}" for x, y in p["pts"])}" {attrs}>{tip}</polyline>')
        elif p["t"] == "mark":
            out.append(_mark_svg(p, k))
        else:
            style = ' font-style="italic"' if p["italic"] else ""
            out.append(
                f'<text x="{_n(p["cx"])}" y="{_n(p["cy"])}" data-box="{",".join(_n(v) for v in p["box"])}" font-size="{_n(p["size"] * k)}" text-anchor="middle" dominant-baseline="central"{style} fill="{p["color"]}" '
                f'stroke="#1a1410" stroke-width="{_n(2.4 * k)}" paint-order="stroke" font-family="Georgia,serif">{html.escape(p["s"])}</text>'
            )
    return "\n".join(out)


def _legend_html() -> str:
    rows = []
    for shape, color, label in LEGEND:
        sw = {
            "line": f'<i style="display:inline-block;width:22px;border-top:3px solid {color}"></i>',
            "dot": f'<i style="display:inline-block;width:11px;height:11px;border-radius:50%;background:{color}"></i>',
            "ring": f'<i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:2px solid {color}"></i>',
            "dia": f'<i style="display:inline-block;width:9px;height:9px;transform:rotate(45deg);background:{color}"></i>',
            "tri": f'<i style="display:inline-block;border-left:6px solid transparent;border-right:6px solid transparent;border-bottom:10px solid {color}"></i>',
        }.get(shape, f'<i style="display:inline-block;width:11px;height:11px;background:{color}"></i>')
        rows.append(f'<div class="row">{sw}<span>{html.escape(label)}</span></div>')
    return "".join(rows)


def render_html(scene: dict) -> str:
    k = 1000.0 / scene["px_per_km"]
    groups = []
    toggles = []
    for lid, label, on in LAYERS:
        hidden = "" if on else ' style="display:none"'
        body = _svg_layer([p for p in scene["prims"] if p["layer"] == lid], k)
        groups.append(f'<g id="layer-{lid}"{hidden}>\n{body}\n</g>')
        toggles.append(f'<label><input type="checkbox"{" checked" if on else ""} onchange="document.getElementById(\'layer-{lid}\').style.display=this.checked?\'\':\'none\'">{html.escape(label)}</label>')
    w, h = _n(scene["w_m"]), _n(scene["h_m"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(scene["title"])} - Step 4 Vector Viewer</title>
<style>
html,body{{margin:0;height:100%;background:#0d2230;color:#eef3f7;font:12px -apple-system,Segoe UI,sans-serif;overflow:hidden}}
#head{{position:fixed;top:0;left:0;right:0;height:{HEADER_H}px;background:#101c28;border-bottom:2px solid #f0c674;padding:8px 14px;box-sizing:border-box;z-index:5}}
#head h1{{margin:0;font-size:20px;color:#f0c674}} #head div{{opacity:.85;margin-top:3px}}
#tog{{position:fixed;top:{HEADER_H + 6}px;left:8px;z-index:5;background:rgba(14,24,34,.92);padding:6px 9px;border-radius:8px;display:flex;flex-direction:column;gap:2px}}
#legend{{position:fixed;bottom:8px;right:8px;z-index:5;background:rgba(14,24,34,.92);padding:6px 10px;border-radius:8px}}
#legend .row{{display:flex;align-items:center;gap:7px;margin:2px 0}}
#scale{{position:fixed;bottom:8px;left:8px;z-index:5;background:rgba(14,24,34,.92);padding:5px 10px;border-radius:8px}}
#scalebar{{height:6px;border:2px solid #fff2c6;border-top:none;margin-bottom:2px}}
svg{{position:fixed;top:{HEADER_H}px;left:0;width:100vw;height:calc(100vh - {HEADER_H}px);background:{SEA};cursor:grab}}
</style></head><body>
<div id="head"><h1>{html.escape(scene["title"])} - Step 4 Vector Viewer</h1><div>{html.escape(scene["subtitle"])}</div></div>
<div id="tog">{"".join(toggles)}</div>
<div id="legend">{_legend_html()}</div>
<div id="scale"><div id="scalebar"></div><span id="scalelabel"></span></div>
<svg id="map" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet" data-w-m="{w}" data-h-m="{h}">
<rect x="0" y="0" width="{w}" height="{h}" fill="{SEA}"/>
{chr(10).join(groups)}
</svg>
<script>
const svg=document.getElementById("map");
let vb=svg.viewBox.baseVal;
const full={{x:0,y:0,w:{w},h:{h}}};
function scale(){{const r=svg.getBoundingClientRect();const upp=Math.max(vb.width/r.width,vb.height/r.height);
 const steps=[50,100,200,500,1000,2000,5000,10000];let m=steps[steps.length-1];for(const s of steps){{if(s/upp>=90){{m=s;break}}}}
 document.getElementById("scalebar").style.width=(m/upp)+"px";document.getElementById("scalelabel").textContent=m>=1000?(m/1000)+" km":m+" m"}}
svg.addEventListener("wheel",e=>{{e.preventDefault();const f=e.deltaY>0?1.18:1/1.18;const r=svg.getBoundingClientRect();
 const px=vb.x+(e.clientX-r.left)/r.width*vb.width,py=vb.y+(e.clientY-r.top)/r.height*vb.height;
 const nw=Math.min(full.w*4,Math.max(20,vb.width*f)),nh=nw*vb.height/vb.width;
 svg.setAttribute("viewBox",[px-(px-vb.x)*nw/vb.width,py-(py-vb.y)*nh/vb.height,nw,nh].join(" "));vb=svg.viewBox.baseVal;scale()}},{{passive:false}});
let drag=null;svg.addEventListener("mousedown",e=>{{drag={{x:e.clientX,y:e.clientY,vx:vb.x,vy:vb.y}}}});
window.addEventListener("mouseup",()=>drag=null);
window.addEventListener("mousemove",e=>{{if(!drag)return;const r=svg.getBoundingClientRect();const upp=Math.max(vb.width/r.width,vb.height/r.height);
 svg.setAttribute("viewBox",[drag.vx-(e.clientX-drag.x)*upp,drag.vy-(e.clientY-drag.y)*upp,vb.width,vb.height].join(" "));vb=svg.viewBox.baseVal}});
window.addEventListener("resize",scale);scale();
</script></body></html>
"""


def _hex(c: str, a: float = 1.0) -> tuple[int, int, int, int]:
    return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16), round(a * 255))


def scalebar_km(map_w_px: int, px_per_km: int) -> float:
    """Longest of 2 / 1 / 0.5 km whose bar fits 250 px (125 px on maps under 500 px): 2 km at 100 px/km, 1 km at 250."""
    limit = 250 if map_w_px >= 500 else 125
    return next((km for km in (2, 1, 0.5, 0.25) if km * px_per_km <= limit), 0.25)


def render_png(scene: dict, path: Path) -> tuple[int, int]:
    from PIL import Image, ImageDraw

    ppk = scene["px_per_km"]
    px_per_m = ppk / 1000.0
    mw, mh = (int(round(scene[k]) * ppk / 1000 + 0.5) for k in ("w_m", "h_m"))
    img = Image.new("RGB", (mw, mh + HEADER_H), _hex(SEA)[:3])
    d = ImageDraw.Draw(img, "RGBA")
    def P(pt):
        return (pt[0] * px_per_m, pt[1] * px_per_m + HEADER_H)

    def halo(xy, s, size, color, anchor="lm"):
        d.text(xy, s, font=font(size), fill=_hex(color), anchor=anchor, stroke_width=HALO_PX, stroke_fill=(26, 20, 16, 255))

    on = {lid for lid, _, default in LAYERS if default}
    for lid, _, _ in LAYERS:
        if lid not in on:
            continue
        for p in (q for q in scene["prims"] if q["layer"] == lid):
            if p["t"] == "poly":
                pts = [P(q) for q in p["pts"]]
                if len(pts) >= 3:
                    d.polygon(pts, fill=_hex(p["fill"], p["alpha"]) if p["fill"] else None, outline=_hex(p["stroke"]) if p["stroke"] else None)
                    if p["stroke"] and p["sw"] > 1.5:
                        d.line(pts + [pts[0]], fill=_hex(p["stroke"]), width=round(p["sw"]), joint="curve")
            elif p["t"] == "line":
                pts = [P(q) for q in p["pts"]]
                d.line(pts, fill=_hex(p["color"], p["alpha"]), width=max(1, round(p["sw"])), joint="curve")
            elif p["t"] == "mark":
                x, y = P((p["x"], p["y"]))
                r, c = p["r"], _hex(p["color"])
                if p["shape"] == "dot":
                    d.ellipse((x - r, y - r, x + r, y + r), fill=c, outline=(255, 245, 214, 255), width=2)
                elif p["shape"] == "ring":
                    d.ellipse((x - r, y - r, x + r, y + r), outline=c, width=3)
                elif p["shape"] == "sq":
                    d.rectangle((x - r, y - r, x + r, y + r), fill=c, outline=(255, 242, 198, 255))
                elif p["shape"] == "dia":
                    d.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill=c, outline=(255, 255, 255, 255))
                elif p["shape"] == "chev":
                    a = p["ang"]
                    pts = [(x + r * math.cos(a + 2.5), y + r * math.sin(a + 2.5)), (x + r * math.cos(a), y + r * math.sin(a)), (x + r * math.cos(a - 2.5), y + r * math.sin(a - 2.5))]
                    d.line(pts, fill=c, width=2)
                else:
                    d.polygon([(x, y - r), (x + r, y + r * 0.8), (x - r, y + r * 0.8)], fill=c, outline=(16, 40, 24, 255))
            else:
                halo(P((p["cx"], p["cy"])), p["s"], p["size"], p["color"], "mm")

    d.rectangle((0, 0, mw, HEADER_H), fill=(16, 28, 40, 255))
    d.line((0, HEADER_H - 2, mw, HEADER_H - 2), fill=(240, 198, 116, 255), width=3)
    d.text((14, 8), f"{scene['title']} - Step 4 Vector Viewer", font=font(26), fill=(240, 198, 116, 255))
    d.text((14, 44), scene["subtitle"], font=font(16), fill=(224, 232, 238, 255))

    lh, lw = 20, 190
    ly0 = HEADER_H + mh - len(LEGEND) * lh - 18
    lx0 = mw - lw - 10
    d.rectangle((lx0 - 8, ly0 - 8, mw - 4, HEADER_H + mh - 4), fill=(14, 24, 34, 225), outline=(255, 255, 255, 60))
    for i, (shape, color, label) in enumerate(LEGEND):
        cy = ly0 + i * lh + 8
        c = _hex(color)
        if shape == "line":
            d.line((lx0, cy, lx0 + 22, cy), fill=c, width=3)
        elif shape == "dot":
            d.ellipse((lx0 + 6, cy - 5, lx0 + 17, cy + 6), fill=c)
        elif shape == "ring":
            d.ellipse((lx0 + 6, cy - 5, lx0 + 17, cy + 6), outline=c, width=2)
        elif shape == "dia":
            d.polygon([(lx0 + 11, cy - 6), (lx0 + 17, cy), (lx0 + 11, cy + 6), (lx0 + 5, cy)], fill=c)
        elif shape == "tri":
            d.polygon([(lx0 + 11, cy - 6), (lx0 + 17, cy + 5), (lx0 + 5, cy + 5)], fill=c)
        else:
            d.rectangle((lx0 + 5, cy - 5, lx0 + 17, cy + 6), fill=c)
        d.text((lx0 + 30, cy), label, font=font(13), fill=(238, 243, 247, 255), anchor="lm")

    bar_km = scalebar_km(mw, ppk)
    bar_px = bar_km * ppk
    bx, by = 14, HEADER_H + mh - 22
    d.rectangle((bx - 8, by - 20, bx + bar_px + 50, by + 14), fill=(14, 24, 34, 225))
    d.line((bx, by, bx + bar_px, by), fill=(255, 242, 198, 255), width=3)
    d.line((bx, by - 5, bx, by + 5), fill=(255, 242, 198, 255), width=2)
    d.line((bx + bar_px, by - 5, bx + bar_px, by + 5), fill=(255, 242, 198, 255), width=2)
    d.text((bx, by - 10), f"{bar_km:g} km", font=font(13), fill=(255, 242, 198, 255), anchor="lm")

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")
    return img.size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export the Step 4 vector viewer at true 2D world_bbox_km offsets.")
    parser.add_argument("--step0-3-dir", type=Path, default=ROOT / "content/studio/maps/step0-3")
    parser.add_argument("--step4-dir", type=Path, default=ROOT / "content/studio/maps/step4")
    parser.add_argument("--continent", action="append", default=None, metavar="CID", help="repeatable; default = every continent with step0-3 and step4 files")
    parser.add_argument("--out-html", "--out", dest="out_html", type=Path, default=None)
    parser.add_argument("--export-png", type=Path, default=None)
    parser.add_argument("--stage-preview", action="store_true", help="Also copy the HTML to ~/.cache/img-preview/step4-vector-viewer.html")
    args = parser.parse_args(argv)

    cids = args.continent or discover(args.step0_3_dir, args.step4_dir)
    if not cids:
        print("[FAIL] no continent has both step0-3 and step4 files", file=sys.stderr)
        return 2
    scene = build_scene(args.step0_3_dir, args.step4_dir, cids)
    print("[INFO] labels " + " ".join(f"{k}={v}" for k, v in scene["labels"].items()))
    out_html = args.out_html or (None if args.export_png else Path("/tmp/step4-vector-viewer.html"))
    if out_html:
        out_html.parent.mkdir(parents=True, exist_ok=True)
        page = render_html(scene)
        out_html.write_text(page, encoding="utf-8")
        print(f"[PASS] html {out_html} ({len(page)} bytes) viewBox 0 0 {_n(scene['w_m'])} {_n(scene['h_m'])}")
        if args.stage_preview:
            dest = Path.home() / ".cache/img-preview/step4-vector-viewer.html"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(page, encoding="utf-8")
    if args.export_png:
        size = render_png(scene, args.export_png)
        print(f"[PASS] png {args.export_png} {size[0]}x{size[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
