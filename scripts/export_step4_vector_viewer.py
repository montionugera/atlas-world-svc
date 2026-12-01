#!/usr/bin/env python3
"""Generate an infinite-zoom, data-driven Step 4 Topographic SVG Vector Viewer (1 unit = 1m).

Data-driven from `content/biomes.json`, `content/studio/districts/*.json`, Step 0-3 DEM/hydrology,
and Step 4 road/bridge graphs:
- Smooth 2D domain-warped continuous biome + DEM hillshade field clipped inside exact vector landmass
- Zero hard-coded continent color gradients or vertical border seams
- Stitched 36km x 10km DEM elevation contours (50m intervals) unbroken across borders
- 2-pass seamless rivers/lakes, real-meter zoomable roads, 67 bridges, screen-scaled markers
- Dynamic Biome Color Legend from `content/biomes.json` + live hover Elevation & Biome HUD
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import biome_field as bf
import continent_step0_3_pipeline as s03

DEFAULT_CONNECTED_LAYOUT = [
    ("continent-04-verdant", 0.0, 0.0),
    ("continent-01-hearthbloom-basin", 12.0, 0.0),
    ("continent-02-clockwork-steppe", 24.0, 0.0),
]


def extract_stitched_contours(
    dems: list[list[list[float]]],
    sea_masks: list[list[list[bool]]],
    levels: tuple[float, ...] = (50.0, 100.0, 150.0, 200.0, 250.0, 300.0, 350.0, 400.0),
) -> tuple[list[dict], list[list[int]]]:
    ny = len(dems[0])
    stitched_dem: list[list[float]] = []
    stitched_sea: list[list[bool]] = []
    for iy in range(ny):
        row_z = list(dems[0][iy])
        row_s = list(sea_masks[0][iy])
        for ci in range(1, len(dems)):
            row_z[-1] = 0.5 * (row_z[-1] + dems[ci][iy][0])
            row_z.extend(dems[ci][iy][1:])
            row_s.extend(sea_masks[ci][iy][1:])
        stitched_dem.append(row_z)
        stitched_sea.append(row_s)

    nx_all = len(stitched_dem[0])
    dx = (s03.W_KM * len(dems)) / (nx_all - 1)
    dy = s03.H_KM / (ny - 1)
    contours: list[dict] = []

    def interp(v0: float, v1: float, lv: float) -> float:
        dv = v1 - v0
        return 0.5 if abs(dv) < 1e-9 else max(0.0, min(1.0, (lv - v0) / dv))

    for lv in levels:
        segs: list[list[float]] = []
        for iy in range(0, ny - 1, 2):
            iy2 = min(ny - 1, iy + 2)
            y0, y1 = iy * dy, iy2 * dy
            for ix in range(0, nx_all - 1, 2):
                ix2 = min(nx_all - 1, ix + 2)
                if stitched_sea[iy][ix] and stitched_sea[iy][ix2] and stitched_sea[iy2][ix] and stitched_sea[iy2][ix2]:
                    continue
                v00 = stitched_dem[iy][ix]
                v10 = stitched_dem[iy][ix2]
                v11 = stitched_dem[iy2][ix2]
                v01 = stitched_dem[iy2][ix]
                c = (
                    (1 if v00 >= lv else 0)
                    | (2 if v10 >= lv else 0)
                    | (4 if v11 >= lv else 0)
                    | (8 if v01 >= lv else 0)
                )
                if c == 0 or c == 15:
                    continue
                x0, x1 = ix * dx, ix2 * dx
                pts: list[tuple[float, float]] = []
                if (v00 >= lv) != (v10 >= lv):
                    t = interp(v00, v10, lv)
                    pts.append((x0 + (x1 - x0) * t, y0))
                if (v10 >= lv) != (v11 >= lv):
                    t = interp(v10, v11, lv)
                    pts.append((x1, y0 + (y1 - y0) * t))
                if (v11 >= lv) != (v01 >= lv):
                    t = interp(v01, v11, lv)
                    pts.append((x0 + (x1 - x0) * t, y1))
                if (v01 >= lv) != (v00 >= lv):
                    t = interp(v00, v01, lv)
                    pts.append((x0, y0 + (y1 - y0) * t))
                if len(pts) >= 2:
                    segs.append([round(pts[0][0], 3), round(pts[0][1], 3), round(pts[1][0], 3), round(pts[1][1], 3)])
                if len(pts) == 4:
                    segs.append([round(pts[2][0], 3), round(pts[2][1], 3), round(pts[3][0], 3), round(pts[3][1], 3)])
        if segs:
            contours.append({"level_m": int(lv), "segs": segs})

    # Coarse 0.5km elevation grid for live cursor HUD
    elev_grid: list[list[int]] = []
    for r in range(20):
        gy = (r + 0.5) * 0.5
        iy = min(ny - 1, int(round(gy / dy)))
        row_e = []
        for col in range(len(dems) * 24):
            gx = (col + 0.5) * 0.5
            ix = min(nx_all - 1, int(round(gx / dx)))
            row_e.append(0 if stitched_sea[iy][ix] else int(round(stitched_dem[iy][ix])))
        elev_grid.append(row_e)

    return contours, elev_grid


def build_viewer_html(step0_3_dir: Path, step4_dir: Path) -> str:
    catalog = bf.load_biome_catalog()
    dists_db = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/districts").rglob("*.json")}
    nodes_db = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/nodes").rglob("*.json")}
    conts_db = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "content/studio/continents").rglob("*.json")}

    s03_docs, dems_all, seas_all = [], [], []
    continents_payload = []

    for cid, x_off, _ in DEFAULT_CONNECTED_LAYOUT:
        d03 = json.loads((step0_3_dir / f"{cid}-step0-3.json").read_text(encoding="utf-8"))
        d4 = json.loads((step4_dir / f"{cid}-step4.json").read_text(encoding="utf-8"))
        _, dem, sea_mask, _ = s03.generate_continent(cid, dists_db, nodes_db)
        s03_docs.append(d03)
        dems_all.append(dem)
        seas_all.append(sea_mask)

        hydro = d03.get("hydrology") or []
        rivers = [
            {
                "id": h["id"],
                "name": h.get("name"),
                "kind": h.get("kind"),
                "is_tributary": bool(h.get("confluence_into")),
                "banks_km": h.get("banks_polygon_km") or [],
                "center_km": h.get("centerline_smooth_km") or [],
            }
            for h in hydro if h.get("kind") in ("river", "creek")
        ]
        lakes = [
            {"id": h["id"], "name": h.get("name"), "poly_km": h.get("polygon_km") or []}
            for h in hydro if h.get("kind") == "lake"
        ]
        nodes = [
            {"id": n["id"], "name": n.get("name"), "kind": n.get("kind"), "x": n["x_km"], "y": n["y_km"], "elev_m": n.get("elev_m"), "district_id": n.get("district_id")}
            for n in (d4.get("nodes") or d03.get("nodes") or [])
        ]
        c_def = (catalog.get("continent_defaults") or {}).get(cid) or {}
        c_obj = {
            "id": cid,
            "label": (conts_db.get(cid) or {}).get("name", cid),
            "x_off": x_off,
            "sea_hex": c_def.get("sea_hex", "#1d556a"),
            "landmass_km": d03.get("landmass_km") or [],
            "islands_km": d03.get("islands_km") or [],
            "canyon_gorges": d03.get("canyon_gorges") or [],
            "crater_basins": d03.get("crater_basins") or [],
            "iconic_landmarks": d03.get("iconic_landmarks") or [],
            "rivers": rivers,
            "lakes": lakes,
            "nodes": nodes,
            "districts": d03.get("districts") or [],
            "routes": [
                {
                    "id": r["id"],
                    "route_type": r.get("route_type"),
                    "is_loop_trail": bool(r.get("is_loop_trail")),
                    "is_inter_continent": bool(r.get("is_inter_continent")),
                    "length_km": r.get("length_km"),
                    "max_grade_pct": r.get("max_grade_pct"),
                    "walk_min": r.get("computed_walk_minutes"),
                    "passed": bool(r.get("guardrail_passed")),
                    "waypoints_km": r.get("waypoints_km") or [],
                    "bridges": r.get("bridge_crossings") or [],
                }
                for r in (d4.get("routes") or [])
            ],
        }
        assert len(c_obj["landmass_km"]) > 10
        assert len(c_obj["rivers"]) > 0
        assert len(c_obj["nodes"]) > 10
        continents_payload.append(c_obj)

    biome_img, dom_biome_grid, present_biome_ids = bf.render_continuous_biome_field(
        DEFAULT_CONNECTED_LAYOUT,
        s03_docs,
        dems_all,
        dists_db,
        catalog=catalog,
        px_per_km=24,
        sigma_km=2.35,
    )
    buf = BytesIO()
    biome_img.save(buf, format="PNG", optimize=True)
    biome_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    stitched_contours, elev_grid = extract_stitched_contours(dems_all, seas_all)

    legend_biomes = []
    for bid in present_biome_ids:
        b = catalog["biomes"][bid]
        r, g, bl = b["map_rgb"]
        legend_biomes.append({
            "id": bid,
            "label_th": b["label_th"],
            "label_en": b["label_en"],
            "ground_palette_id": b["ground_palette_id"],
            "hex": f"#{r:02x}{g:02x}{bl:02x}",
        })

    payload = {
        "total_w_m": len(DEFAULT_CONNECTED_LAYOUT) * 12000,
        "total_h_m": 10000,
        "biome_field_data_uri": f"data:image/png;base64,{biome_b64}",
        "biome_grid": dom_biome_grid,
        "elev_grid": elev_grid,
        "biomes_catalog": {b["id"]: b for b in legend_biomes},
        "legend_biomes": legend_biomes,
        "continents": continents_payload,
        "stitched_contours": stitched_contours,
    }

    template = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Atlas World — Step 4 Data-Driven Infinite-Zoom Vector Map (1u = 1m)</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 100%; height: 100%; overflow: hidden; background: #0d2230; color: #eef3f7; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  #toolbar {
    position: fixed; top: 10px; left: 10px; z-index: 20;
    background: rgba(14, 24, 34, 0.93); border: 1px solid rgba(255,255,255,0.16);
    border-radius: 10px; padding: 8px 11px; display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: center;
    backdrop-filter: blur(8px); max-width: calc(100vw - 20px); font-size: 12px;
  }
  .btn { background: #22384a; color: #eef3f7; border: 1px solid rgba(255,255,255,0.2); border-radius: 6px; padding: 3px 8px; cursor: pointer; font-size: 12px; }
  .btn:hover { background: #31526d; }
  label.tog { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; }
  #hud {
    position: fixed; bottom: 10px; left: 10px; z-index: 20;
    background: rgba(14, 24, 34, 0.92); border: 1px solid rgba(255,255,255,0.16);
    border-radius: 8px; padding: 7px 12px; font-size: 12px; font-family: ui-monospace, SFMono-Regular, monospace;
    max-width: calc(100vw - 320px);
  }
  #scalebar {
    position: fixed; bottom: 48px; left: 10px; z-index: 20;
    background: rgba(14, 24, 34, 0.88); border: 1px solid rgba(255,255,255,0.16);
    border-radius: 6px; padding: 5px 10px; font-size: 11px; font-family: ui-monospace, SFMono-Regular, monospace;
    display: flex; align-items: center; gap: 8px;
  }
  #scalebar-line { height: 6px; border: 1.5px solid #fff2c6; border-top: none; background: rgba(255,242,198,0.22); }
  .dist-badge { font-family: ui-monospace, SFMono-Regular, monospace; font-weight: 700; fill: #fff6d6; paint-order: stroke; stroke: #1a1410; stroke-linejoin: round; pointer-events: none; }
  #legend {
    position: fixed; bottom: 10px; right: 10px; z-index: 20;
    background: rgba(14, 24, 34, 0.94); border: 1px solid rgba(255,255,255,0.16);
    border-radius: 10px; padding: 9px 12px; font-size: 11.5px; line-height: 1.4;
    backdrop-filter: blur(8px); width: 285px; max-height: calc(100vh - 85px); overflow-y: auto;
  }
  #legend h4 { font-size: 12px; margin-bottom: 5px; color: #f0c674; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .leg-sec { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.04em; color: #9ec0d6; margin: 7px 0 3px; border-top: 1px solid rgba(255,255,255,0.1); padding-top: 5px; }
  .leg-row { display: flex; align-items: center; gap: 7px; margin: 2.5px 0; }
  .sw-line { width: 22px; height: 0; display: inline-block; flex-shrink: 0; }
  .sw-dot { width: 11px; height: 11px; border-radius: 50%; display: inline-block; flex-shrink: 0; margin: 0 5px; }
  .sw-sq { width: 12px; height: 12px; border-radius: 2px; display: inline-block; flex-shrink: 0; margin: 0 5px; }
  .sw-dia { width: 9px; height: 9px; transform: rotate(45deg); display: inline-block; flex-shrink: 0; margin: 0 6px; }
  .sw-tri { width: 0; height: 0; border-left: 5.5px solid transparent; border-right: 5.5px solid transparent; border-bottom: 10px solid #38b864; display: inline-block; flex-shrink: 0; margin: 0 5px; }
  #tooltip {
    position: fixed; pointer-events: none; z-index: 30; display: none;
    background: rgba(12, 18, 26, 0.96); border: 1px solid #f0c674; color: #fff;
    border-radius: 6px; padding: 6px 10px; font-size: 12px; max-width: 340px; line-height: 1.4;
  }
  svg { width: 100vw; height: 100vh; display: block; cursor: grab; background: #143747; }
  svg.dragging { cursor: grabbing; }
  .route { fill: none; stroke-linecap: round; stroke-linejoin: round; cursor: pointer; }
  .route:hover { stroke: #ffea00 !important; }
  .contour-line { fill: none; vector-effect: non-scaling-stroke; pointer-events: none; }
  .town-label { font-family: Georgia, serif; font-weight: 700; fill: #fff8e7; paint-order: stroke; stroke: #1a1410; stroke-linejoin: round; pointer-events: none; }
  .dist-label { font-family: Georgia, serif; font-style: italic; font-weight: 600; fill: rgba(255,250,235,0.78); paint-order: stroke; stroke: rgba(15,20,24,0.82); pointer-events: none; }
</style>
</head>
<body>
<div id="toolbar">
  <strong>Step 4 Data-Driven Vector (36km × 10km)</strong>
  <button class="btn" onclick="jumpTo(0,0,36000,10000)">All 3</button>
  <button class="btn" onclick="jumpTo(0,0,12000,10000)">Verdant</button>
  <button class="btn" onclick="jumpTo(12000,0,12000,10000)">Hearthbloom</button>
  <button class="btn" onclick="jumpTo(24000,0,12000,10000)">Clockwork</button>
  <button class="btn" onclick="zoomStep(0.65)">+</button>
  <button class="btn" onclick="zoomStep(1.5)">−</button>
  <span style="opacity:.4">|</span>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-biome-field', this.checked)">2D Biomes</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-contours', this.checked)">Contours (50m)</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-relief', this.checked)">Canyons/Craters</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-water', this.checked)">Water</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-landmarks', this.checked)">Landmarks</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-t1', this.checked)">Tier 1 Highway</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-t2', this.checked)">Tier 2 Main</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-sec', this.checked)">Secondary (D#/H#)</label>
  <label class="tog"><input type="checkbox" onchange="toggleLayer('layer-loop', this.checked)">Field Loops</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-bridges', this.checked)">Bridges</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-nodes', this.checked)">Towns/D#/H#</label>
  <label class="tog"><input type="checkbox" onchange="toggleLayer('layer-districts', this.checked)">Districts</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-distances', this.checked)">Distances (km)</label>
  <label class="tog"><input type="checkbox" checked onchange="toggleLayer('layer-seams', this.checked)">Seams</label>
</div>
<div id="scalebar"><div id="scalebar-line" style="width:100px"></div><span id="scalebar-label">1 km</span></div>
<div id="hud">Zoom: <span id="zoomVal">1.0x</span> | Pos: <span id="posVal">0.00, 0.00 km</span> | Elev: <span id="elevVal">-</span> | Biome: <span id="biomeVal">-</span></div>
<div id="legend">
  <h4>สัญลักษณ์ & สีไบโอม (content/biomes.json) <button class="btn" style="padding:1px 6px;font-size:11px" onclick="const b=document.getElementById('legend-body');b.style.display=b.style.display==='none'?'block':'none'">ซ่อน</button></h4>
  <div id="legend-body">
    <div id="legend-biomes-list"></div>
    <div class="leg-sec">โครงสร้างแผนที่ (Vector Layers)</div>
    <div class="leg-row"><span class="sw-dot" style="background:#c44530;border:2px solid #fff5d6"></span>เมืองจริงใน DB (Town — 31 แห่ง)</div>
    <div class="leg-row"><span class="sw-tri"></span>พื้นที่ล่ามอน (Hunting Area / H#)</div>
    <div class="leg-row"><span class="sw-dia" style="background:#9b59d0;border:1.5px solid #fff"></span>ดันเจี้ยน (Dungeon / D#)</div>
    <div class="leg-row"><span class="sw-dot" style="background:#e8b84b;border:1.5px solid #3a2410"></span>แลนด์มาร์กตาม Lore (Landmark)</div>
    <div class="leg-row"><span class="sw-sq" style="background:#a85d2b;border:1.5px solid #fff2c6"></span>สะพานข้ามแม่น้ำ (67 แห่ง)</div>
    <div class="leg-row"><span class="sw-line" style="border-top:3.5px solid #fff2c6"></span>Tier 1: ทางหลวงข้ามทวีป (18m, 8 เส้น)</div>
    <div class="leg-row"><span class="sw-line" style="border-top:2.5px solid #f2d694"></span>Tier 2: ถนนหลักเชื่อมเมือง (11m, 32 เส้น)</div>
    <div class="leg-row"><span class="sw-line" style="border-top:1.8px solid #d9bf8c"></span>Secondary: เส้นทางรองเข้าดัน/ล่ามอน (7m, 104 เส้น)</div>
    <div class="leg-row"><span class="sw-line" style="border-top:1.5px dashed #bfa67a"></span>Field Loops: ทางเดินลูปสำรวจ H#/D# (5m, 78 เส้น)</div>
    <div class="leg-row"><span class="sw-line" style="border-top:1.5px solid rgba(56,36,18,0.6)"></span>เส้นชั้นความสูง DEM (ทุก 50m)</div>
    <div class="leg-row"><span class="sw-line" style="border-top:2px dashed #ff6b6b"></span>รอยต่อทวีป (12 / 24 km)</div>
    <div class="leg-row"><span class="sw-sq" style="background:#248ca8;border:1px solid #7de0f0"></span>แม่น้ำ / ทะเลสาบ (2-pass seamless)</div>
  </div>
</div>
<div id="tooltip"></div>
<svg id="map" viewBox="0 0 36000 10000" preserveAspectRatio="xMidYMid meet">
  <g id="layer-land"></g>
  <g id="layer-biome-field"></g>
  <g id="layer-relief"></g>
  <g id="layer-contours"></g>
  <g id="layer-water"></g>
  <g id="layer-landmarks"></g>
  <g id="layer-loop" style="display:none"></g>
  <g id="layer-sec"></g>
  <g id="layer-t2"></g>
  <g id="layer-t1"></g>
  <g id="layer-bridges"></g>
  <g id="layer-distances"></g>
  <g id="layer-seams"></g>
  <g id="layer-districts" style="display:none"></g>
  <g id="layer-nodes"></g>
</svg>
<script>
const DATA = __DATA__;
const NS = "http://www.w3.org/2000/svg";
const svg = document.getElementById("map");
const tip = document.getElementById("tooltip");

// Render dynamic biome legend directly from content/biomes.json
const bioLegEl = document.getElementById("legend-biomes-list");
bioLegEl.innerHTML = '<div class="leg-sec" style="border-top:none;margin-top:0;padding-top:0">สีไบโอมจริง (DB + DEM 2D Field)</div>' +
  DATA.legend_biomes.map(b =>
    `<div class="leg-row" title="Godot ground_palette: ${b.ground_palette_id}"><span class="sw-sq" style="background:${b.hex};border:1px solid rgba(255,255,255,0.35)"></span><span>${b.label_th} <span style="opacity:.65">(${b.label_en})</span></span></div>`
  ).join("");

function el(tag, attrs, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}
function ptsStr(pts, xOff) {
  return pts.map(p => `${((p[0] + xOff) * 1000).toFixed(1)},${(p[1] * 1000).toFixed(1)}`).join(" ");
}
function bindTip(node, html) {
  node.addEventListener("mousemove", e => {
    tip.style.display = "block";
    tip.innerHTML = html;
    tip.style.left = Math.min(window.innerWidth - 350, e.clientX + 14) + "px";
    tip.style.top = Math.min(window.innerHeight - 120, e.clientY + 14) + "px";
  });
  node.addEventListener("mouseleave", () => { tip.style.display = "none"; });
}

const gLand = document.getElementById("layer-land");
const gBiome = document.getElementById("layer-biome-field");
const gRelief = document.getElementById("layer-relief");
const gContours = document.getElementById("layer-contours");
const gWater = document.getElementById("layer-water");
const gLandmarks = document.getElementById("layer-landmarks");
const gLoop = document.getElementById("layer-loop");
const gSec = document.getElementById("layer-sec");
const gT2 = document.getElementById("layer-t2");
const gT1 = document.getElementById("layer-t1");
const gBridges = document.getElementById("layer-bridges");
const gDistances = document.getElementById("layer-distances");
const gSeams = document.getElementById("layer-seams");
const gDistricts = document.getElementById("layer-districts");
const gNodes = document.getElementById("layer-nodes");

const screenScaled = [];
const worldRoads = [];

// Unified Supercontinent <defs> with userSpaceOnUse sea gradient + exact vector landmass clipPath
const defsAll = el("defs", {}, svg);
const seaGrad = el("linearGradient", { id: "supercontinent-sea", gradientUnits: "userSpaceOnUse", x1: "0", y1: "0", x2: String(DATA.total_w_m), y2: "0" }, defsAll);
for (let i = 0; i < DATA.continents.length; i++) {
  const pct = (i / Math.max(1, DATA.continents.length - 1) * 100).toFixed(1) + "%";
  el("stop", { offset: pct, "stop-color": DATA.continents[i].sea_hex }, seaGrad);
}
const superClip = el("clipPath", { id: "clip-supercontinent" }, defsAll);
for (const c of DATA.continents) {
  el("polygon", { points: ptsStr(c.landmass_km, c.x_off) }, superClip);
  for (const poly of c.islands_km) {
    if (poly.length) el("polygon", { points: ptsStr(poly, c.x_off) }, superClip);
  }
}

// Pass 1: Continuous ocean + coastal beach halo behind ALL landmasses + islands
el("rect", { x: 0, y: 0, width: DATA.total_w_m, height: DATA.total_h_m, fill: "url(#supercontinent-sea)" }, gLand);
for (const c of DATA.continents) {
  el("polygon", { points: ptsStr(c.landmass_km, c.x_off), fill: "none", stroke: "#dfd0a4", "stroke-width": 52, "stroke-linejoin": "round" }, gLand);
  for (const poly of c.islands_km) {
    if (poly.length) el("polygon", { points: ptsStr(poly, c.x_off), fill: "none", stroke: "#dfd0a4", "stroke-width": 32, "stroke-linejoin": "round" }, gLand);
  }
}
// Neutral fallback land base underneath biome field (in case 2D Biomes layer is toggled off)
for (const c of DATA.continents) {
  el("polygon", { points: ptsStr(c.landmass_km, c.x_off), fill: "#6e8b6a", stroke: "none" }, gLand);
  for (const poly of c.islands_km) {
    if (poly.length) el("polygon", { points: ptsStr(poly, c.x_off), fill: "#6e8b6a", stroke: "none" }, gLand);
  }
}

// Continuous 2D Domain-Warped Biome + Hillshade Field clipped cleanly to exact vector landmass!
el("image", {
  href: DATA.biome_field_data_uri,
  x: 0,
  y: 0,
  width: DATA.total_w_m,
  height: DATA.total_h_m,
  preserveAspectRatio: "none",
  "clip-path": "url(#clip-supercontinent)",
}, gBiome);

const rSuper = el("g", { "clip-path": "url(#clip-supercontinent)" }, gRelief);
const cSuper = el("g", { "clip-path": "url(#clip-supercontinent)" }, gContours);

// Stitched 36km x 10km DEM elevation contours (unbroken across 12km & 24km seams!)
for (const cl of (DATA.stitched_contours || [])) {
  const isMajor = cl.level_m % 100 === 0;
  const dStr = cl.segs.map(s => `M${(s[0]*1000).toFixed(0)},${(s[1]*1000).toFixed(0)}L${(s[2]*1000).toFixed(0)},${(s[3]*1000).toFixed(0)}`).join("");
  el("path", {
    d: dStr,
    class: "contour-line",
    stroke: isMajor ? "rgba(50, 32, 16, 0.46)" : "rgba(68, 44, 24, 0.22)",
    "stroke-width": isMajor ? 1.2 : 0.7,
  }, cSuper);
}

for (const c of DATA.continents) {
  for (const cb of c.crater_basins) {
    const cx = (cb.center_km[0] + c.x_off) * 1000, cy = cb.center_km[1] * 1000;
    const outer = el("ellipse", { cx, cy, rx: (cb.inner_rx_km + cb.rim_width_km) * 1000, ry: (cb.inner_ry_km + cb.rim_width_km) * 1000, fill: "rgba(210,118,68,0.26)", stroke: "rgba(138,66,32,0.52)", "stroke-width": 26 }, rSuper);
    bindTip(outer, `<strong>Crater Rim:</strong> ${cb.id} (+${cb.rim_amp_m}m)`);
  }
  for (const cg of c.canyon_gorges) {
    if (!cg.pts?.length) continue;
    const rim = el("polyline", { points: ptsStr(cg.pts, c.x_off), fill: "none", stroke: "rgba(92,62,82,0.42)", "stroke-width": (cg.half_width_km || 0.45) * 1850, "stroke-linecap": "round", "stroke-linejoin": "round" }, rSuper);
    el("polyline", { points: ptsStr(cg.pts, c.x_off), fill: "none", stroke: "rgba(118,90,82,0.44)", "stroke-width": (cg.half_width_km || 0.45) * 1050, "stroke-linecap": "round", "stroke-linejoin": "round" }, rSuper);
    bindTip(rim, `<strong>Canyon Gorge:</strong> ${cg.id} (-${cg.depth_m}m)`);
  }

  // 2-Pass Seamless Hydrology
  for (const rv of c.rivers) {
    if (rv.banks_km.length) el("polygon", { points: ptsStr(rv.banks_km, c.x_off), fill: "#7de0f0", stroke: "#7de0f0", "stroke-width": 26, "stroke-linejoin": "round" }, gWater);
  }
  for (const lk of c.lakes) {
    if (lk.poly_km.length) el("polygon", { points: ptsStr(lk.poly_km, c.x_off), fill: "#8ef0fa", stroke: "#8ef0fa", "stroke-width": 32, "stroke-linejoin": "round" }, gWater);
  }
  for (const rv of c.rivers) {
    if (rv.banks_km.length) {
      const p = el("polygon", { points: ptsStr(rv.banks_km, c.x_off), fill: "#248ca8", stroke: "none" }, gWater);
      bindTip(p, `<strong>${rv.kind}:</strong> ${rv.name || rv.id}`);
    }
    if (!rv.is_tributary && rv.center_km.length >= 2) {
      const m = rv.center_km[rv.center_km.length - 1];
      const prev = rv.center_km[rv.center_km.length - 2];
      const dx = m[0] - prev[0], dy = m[1] - prev[1];
      const d = Math.hypot(dx, dy) || 1;
      el("circle", { cx: (m[0] + (dx / d) * 0.04 + c.x_off) * 1000, cy: (m[1] + (dy / d) * 0.04) * 1000, r: 95, fill: "#248ca8", stroke: "none" }, gWater);
    }
  }
  for (const lk of c.lakes) {
    if (lk.poly_km.length) {
      const p = el("polygon", { points: ptsStr(lk.poly_km, c.x_off), fill: "#1f9bb5", stroke: "none" }, gWater);
      bindTip(p, `<strong>Lake:</strong> ${lk.name || lk.id}`);
    }
  }

  for (const lm of c.iconic_landmarks) {
    const lx = (lm.x_km + c.x_off) * 1000, ly = lm.y_km * 1000;
    const g = el("g", { transform: `translate(${lx},${ly})` }, gLandmarks);
    const dot = el("circle", { cx: 0, cy: 0, r: 5.5, fill: "#e8b84b", stroke: "#3a2410", "stroke-width": 1.6 }, g);
    bindTip(dot, `<strong>Landmark:</strong> ${lm.name}<br>Kind: ${lm.kind}`);
    screenScaled.push({ el: g, x: lx, y: ly });
  }

  for (const r of c.routes) {
    if (!r.waypoints_km.length) continue;
    const pts = ptsStr(r.waypoints_km, c.x_off);
    const isT1 = r.route_type === "highway" || r.is_inter_continent;
    const isLoop = Boolean(r.is_loop_trail || r.route_type === "loop_trail");
    const isSec = !isT1 && !isLoop && (r.route_type === "wilderness_trail" || r.route_type === "trail");
    const parent = isT1 ? gT1 : (isLoop ? gLoop : (isSec ? gSec : gT2));
    const color = isT1 ? "#fff2c6" : (isLoop ? "#bfa67a" : (isSec ? "#d9bf8c" : "#f2d694"));
    const realW = isT1 ? 18 : (isLoop ? 5 : (isSec ? 7 : 11));
    const minPx = isT1 ? 2.6 : (isLoop ? 1.0 : (isSec ? 1.3 : 1.8));
    const casing = el("polyline", { points: pts, class: "route", stroke: "#2b2117", "stroke-opacity": isLoop ? 0.45 : (isSec ? 0.65 : 0.85) }, parent);
    const line = el("polyline", { points: pts, class: "route", stroke: color }, parent);
    worldRoads.push({ casing, line, realW, minPx, isT0: isLoop });
    const info = `<strong>${r.id}</strong><br>Type: ${r.route_type} | Length: ${r.length_km} km<br>Max grade: ${r.max_grade_pct}% | Walk: ${r.walk_min} min<br>Bridges: ${r.bridges.length} | Passed: ${r.passed}`;
    bindTip(line, info); bindTip(casing, info);

    if ((isT1 || (!isLoop && !isSec)) && r.length_km >= 0.4) {
      const mid = r.waypoints_km[Math.floor(r.waypoints_km.length / 2)];
      const mx = (mid[0] + c.x_off) * 1000, my = mid[1] * 1000;
      const dg = el("g", { transform: `translate(${mx},${my})` }, gDistances);
      const dt = el("text", { x: 0, y: -5, "font-size": 9.5, "stroke-width": 2.4, "text-anchor": "middle", class: "dist-badge" }, dg);
      dt.textContent = `${Number(r.length_km).toFixed(1)}km`;
      screenScaled.push({ el: dg, x: mx, y: my });
    }

    for (const b of r.bridges) {
      const bx = ((b.x_km ?? b.pos_km?.[0] ?? 0) + c.x_off) * 1000;
      const by = (b.y_km ?? b.pos_km?.[1] ?? 0) * 1000;
      const g = el("g", { transform: `translate(${bx},${by})` }, gBridges);
      const mk = el("rect", { x: -4.5, y: -4.5, width: 9, height: 9, rx: 1.5, fill: "#a85d2b", stroke: "#fff2c6", "stroke-width": 1.4 }, g);
      bindTip(mk, `<strong>Bridge</strong> (${b.river_id || "crossing"})<br>Route: ${r.id}`);
      screenScaled.push({ el: g, x: bx, y: by });
    }
  }

  for (const d of c.districts) {
    if (!d.center_km) continue;
    const dx = (d.center_km[0] + c.x_off) * 1000, dy = (d.center_km[1] - 0.28) * 1000;
    const g = el("g", { transform: `translate(${dx},${dy})` }, gDistricts);
    const t = el("text", { x: 0, y: 0, "font-size": 11, "stroke-width": 2.4, "text-anchor": "middle", class: "dist-label" }, g);
    t.textContent = d.name;
    screenScaled.push({ el: g, x: dx, y: dy });
  }

  for (const n of c.nodes) {
    const nx = (n.x + c.x_off) * 1000, ny = n.y * 1000;
    const info = `<strong>${n.name}</strong> (${n.kind})<br>ID: ${n.id}<br>Local: (${n.x.toFixed(2)}, ${n.y.toFixed(2)} km) | Elev: ${n.elev_m}m`;
    const g = el("g", { transform: `translate(${nx},${ny})` }, gNodes);
    if (n.kind === "town") {
      const dot = el("circle", { cx: 0, cy: 0, r: 6.2, fill: "#c44530", stroke: "#fff5d6", "stroke-width": 2.0 }, g);
      bindTip(dot, info);
      const txt = el("text", { x: 9, y: 4, "font-size": 12, "stroke-width": 3.0, class: "town-label" }, g);
      txt.textContent = n.name;
    } else if (n.kind === "dungeon") {
      const dia = el("polygon", { points: "0,-5.5 5.5,0 0,5.5 -5.5,0", fill: "#9b59d0", stroke: "#ffffff", "stroke-width": 1.4 }, g);
      bindTip(dia, info);
    } else {
      const tri = el("polygon", { points: "0,-5.2 5.0,4.2 -5.0,4.2", fill: "#38b864", stroke: "#102818", "stroke-width": 1.3 }, g);
      bindTip(tri, info);
    }
    screenScaled.push({ el: g, x: nx, y: ny });
  }
}

for (const sx of [12000, 24000]) {
  el("line", { x1: sx, y1: 0, x2: sx, y2: 10000, stroke: "#ff6b6b", "stroke-width": 2, "stroke-dasharray": "8,6", "vector-effect": "non-scaling-stroke" }, gSeams);
}

let vb = { x: 0, y: 0, w: DATA.total_w_m, h: DATA.total_h_m };
function applyVB() {
  svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
  const zoom = DATA.total_w_m / vb.w;
  document.getElementById("zoomVal").textContent = `${zoom.toFixed(1)}x`;
  const rect = svg.getBoundingClientRect();
  const unitsPerPx = Math.max(vb.w / Math.max(1, rect.width), vb.h / Math.max(1, rect.height));
  // Dynamic metric scale bar (auto-picks clean 50m..5km step for ~110px bar)
  const stepsM = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];
  const targetM = unitsPerPx * 110;
  let chosenM = stepsM[stepsM.length - 1];
  for (const sm of stepsM) { if (sm >= targetM * 0.65) { chosenM = sm; break; } }
  document.getElementById("scalebar-line").style.width = Math.max(35, Math.round(chosenM / unitsPerPx)) + "px";
  document.getElementById("scalebar-label").textContent = chosenM >= 1000 ? `${(chosenM/1000).toFixed(chosenM % 1000 ? 1 : 0)} km` : `${chosenM} m`;
  const s = unitsPerPx * (zoom > 2.5 ? 0.92 : 1.0);
  for (const item of screenScaled) {
    item.el.setAttribute("transform", `translate(${item.x},${item.y}) scale(${s.toFixed(4)})`);
  }
  for (const rd of worldRoads) {
    const w = Math.max(rd.realW, rd.minPx * unitsPerPx);
    rd.line.setAttribute("stroke-width", w.toFixed(2));
    rd.casing.setAttribute("stroke-width", (w + Math.max(4, 1.5 * unitsPerPx)).toFixed(2));
    if (rd.isT0) {
      const dashLen = Math.max(24, 4 * unitsPerPx).toFixed(1);
      const gapLen = Math.max(18, 3 * unitsPerPx).toFixed(1);
      rd.line.setAttribute("stroke-dasharray", `${dashLen},${gapLen}`);
    }
  }
}
function zoomStep(factor) {
  const cx = vb.x + vb.w / 2, cy = vb.y + vb.h / 2;
  const nw = Math.max(5, Math.min(DATA.total_w_m * 2, vb.w * factor));
  const nh = nw * (vb.h / vb.w);
  vb = { x: cx - nw / 2, y: cy - nh / 2, w: nw, h: nh };
  applyVB();
}
function jumpTo(x, y, w, h) { vb = { x, y, w, h }; applyVB(); }
function toggleLayer(id, on) { document.getElementById(id).style.display = on ? "" : "none"; }

function clientToSvg(cx, cy) {
  const pt = svg.createSVGPoint();
  pt.x = cx; pt.y = cy;
  return pt.matrixTransform(svg.getScreenCTM().inverse());
}

svg.addEventListener("wheel", e => {
  e.preventDefault();
  const factor = e.deltaY > 0 ? 1.18 : 1 / 1.18;
  const p = clientToSvg(e.clientX, e.clientY);
  const nw = Math.max(5, Math.min(DATA.total_w_m * 2, vb.w * factor));
  const nh = nw * (vb.h / vb.w);
  vb.x = p.x - (p.x - vb.x) * (nw / vb.w);
  vb.y = p.y - (p.y - vb.y) * (nh / vb.h);
  vb.w = nw; vb.h = nh;
  applyVB();
}, { passive: false });

let drag = null;
svg.addEventListener("mousedown", e => { drag = { x: e.clientX, y: e.clientY, vb: { ...vb } }; svg.classList.add("dragging"); });
window.addEventListener("mousemove", e => {
  const p = clientToSvg(e.clientX, e.clientY);
  const gxKm = p.x / 1000, gyKm = p.y / 1000;
  document.getElementById("posVal").textContent = `${gxKm.toFixed(2)}, ${gyKm.toFixed(2)} km`;
  const gc = Math.floor(gxKm / 0.5), gr = Math.floor(gyKm / 0.5);
  if (gr >= 0 && gr < DATA.elev_grid.length && gc >= 0 && gc < DATA.elev_grid[0].length) {
    const z = DATA.elev_grid[gr][gc];
    document.getElementById("elevVal").textContent = z > 0 ? `${z}m` : "Sea";
    const bid = DATA.biome_grid[gr][gc];
    const binfo = DATA.biomes_catalog[bid];
    document.getElementById("biomeVal").textContent = z > 0 && binfo ? `${binfo.label_th} (${bid} -> ${binfo.ground_palette_id})` : "Ocean";
  }
  if (!drag) return;
  const rect = svg.getBoundingClientRect();
  const scale = Math.max(drag.vb.w / rect.width, drag.vb.h / rect.height);
  vb.x = drag.vb.x - (e.clientX - drag.x) * scale;
  vb.y = drag.vb.y - (e.clientY - drag.y) * scale;
  applyVB();
});
window.addEventListener("mouseup", () => { drag = null; svg.classList.remove("dragging"); });
window.addEventListener("resize", applyVB);
applyVB();
</script>
</body>
</html>
"""
    return template.replace("__DATA__", json.dumps(payload))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export data-driven infinite-zoom Step 4 Topographic SVG Viewer.")
    parser.add_argument("--step0-3-dir", type=Path, default=ROOT / "content/studio/maps/step0-3")
    parser.add_argument("--step4-dir", type=Path, default=ROOT / "content/studio/maps/step4")
    parser.add_argument("--out", type=Path, default=Path("/tmp/step4-vector-viewer.html"))
    parser.add_argument("--stage-preview", action="store_true", help="Also copy to ~/.cache/img-preview/step4-vector-viewer.html")
    args = parser.parse_args(argv)

    html = build_viewer_html(args.step0_3_dir, args.step4_dir)
    args.out.write_text(html, encoding="utf-8")
    print(f"[PASS] Exported data-driven Step 4 Topographic Viewer: {args.out} ({args.out.stat().st_size} bytes)")
    if args.stage_preview:
        dest = Path.home() / ".cache/img-preview/step4-vector-viewer.html"
        dest.write_text(html, encoding="utf-8")
        print("[PASS] Staged at https://pasits-macbook-pro.taild6b5fe.ts.net:8444/step4-vector-viewer.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
