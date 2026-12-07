#!/usr/bin/env python3
"""Reusable Step 5 GPT Painterly Underlay Pipeline (F-293 hybrid pattern for all 9 Surface Continents).

Takes any continent's exact 1:1 Step 0-3 layout guide (frame_km at 100 px/km, pre-text)
and its canonical Concept Art reference, then calls OpenAI `gpt-image-1` (/v1/images/edits)
with `input_fidelity=high` to produce a text-free, 90-degree top-down 1:1 painterly underlay
(`content/studio/maps/step5/<continent_id>-underlay.png`).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import sys
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import continent_step0_3_pipeline as s03
import map_landform_renderer as mlr
from compile_world_maps import refresh_studio_maps_index
from step5_qa_gate import Step01GateError, frame_px, require_step0_1_gate_pass, resolve_px_per_km

CONCEPT_ART_BY_CONTINENT: dict[str, Path] = {
    "continent-01-hearthbloom-basin": ROOT / "content/studio/maps/painted/hearthbloom-basin/base.webp",
    "continent-02-clockwork-steppe": ROOT / "content/studio/maps/painted/world-godscar/continent-clockwork.webp",
    "continent-03-shattered-halo": ROOT / "content/studio/maps/painted/world-godscar/surface.webp",
    "continent-04-verdant": ROOT / "content/studio/maps/painted/world-godscar/continent-verdant.webp",
    "continent-05-frostbound": ROOT / "content/studio/maps/painted/world-godscar/continent-frostbound.webp",
    "continent-06-embercaldera": ROOT / "content/studio/maps/painted/world-godscar/continent-cindervast.webp",
    "continent-07-stormtide": ROOT / "content/studio/maps/painted/world-godscar/continent-stormtide.webp",
    "continent-08-umbral": ROOT / "content/studio/maps/painted/world-godscar/continent-umbral.webp",
    "continent-09-astral": ROOT / "content/studio/maps/painted/world-godscar/continent-astral.webp",
}


AERIAL_SURFACE_HINTS: dict[str, str] = {
    "continent-04-verdant": (
        "Surface materials: dense emerald-green overhead treetop canopy textures across the central and northern interior, "
        "olive-gold wooded valley along the western edge, bright turquoise winding rivers and marshy green estuary channels along the southern coast, "
        "and smooth sunlit shoals around the offshore islets."
    ),
    "continent-01-hearthbloom-basin": (
        "Surface materials: lush deep-green overhead canopy foliage in the west, warm sunlit clover meadows across the center, "
        "soft muted-gold patchwork farm fields in the southeast, gentle terracotta-tinted volcanic rim slopes surrounding the turquoise northwest lake, "
        "and smooth pale limestone rolling highlands in the east."
    ),
    "continent-02-clockwork-steppe": (
        "Surface materials: warm golden-ochre dry steppe plateaus in the north and south, smooth deep violet-umber recessed river valleys "
        "with gentle top-down elevation shading along the rim edges, luminous turquoise streams winding through the valley floor, "
        "and sun-baked sandy coastal coves along the southern shore."
    ),
}


def build_painterly_prompt(cid: str, doc: dict[str, Any]) -> str:
    prof = s03.BIOME_PROFILES[cid]
    coast_side = prof["coast_side"]
    surface_hint = AERIAL_SURFACE_HINTS.get(
        cid,
        "Surface materials: sunlit watercolor and gouache overhead cartographic ground textures matching Image 1's exact biome palette.",
    )
    border_rule = (
        "CONTINUOUS LAND EDGES: Solid painted land extends seamlessly to the West, North, and East borders of the frame — "
        "only the South edge meets the ocean coastline and offshore islets, matching Image 1's exact shoreline pixel for pixel."
        if coast_side == "south"
        else "Preserve Image 1's exact landmass silhouette and coastline pixel for pixel."
    )
    return " ".join([
        "Transform Image 1 into a richly detailed, hand-painted vertical nadir aerial topographic map (true 90-degree straight-down satellite / overhead cartographic plan view).",
        "EXACT 1:1 GEOMETRY LOCK: Preserve every coastline curve, offshore islet, river channel, lake, coastal shoal, forest mass, meadow, and highland slope in its exact (x, y) pixel position across the full frame without cropping, shifting, rotating, or adding extra waterways.",
        "PURE OVERHEAD PERSPECTIVE: Every tree is painted strictly as a rounded overhead stippled canopy crown; every hill, basin, and valley is conveyed purely through smooth overhead topographic shading, subtle elevation contours, and soft directional light from top-left.",
        "ART STYLE: Refined hand-painted watercolor and gouache cartographic atlas texture with fine painterly brushwork, delicate coastal water ripples, bright turquoise shallows, and organic biome transitions.",
        surface_hint,
        border_rule,
        "PURE NATURAL LANDSCAPE ONLY: Paint exclusively natural terrain, foliage canopies, soil, rock, sand, and water. Keep the entire map completely clear of any structures, markings, labels, borders, or UI elements.",
    ])


def _encode_multipart(
    fields: list[tuple[str, str]],
    files: list[tuple[str, str, bytes, str]],
) -> tuple[bytes, str]:
    boundary = f"----AtlasStep5Boundary{uuid.uuid4().hex}"
    body = BytesIO()
    for name, value in fields:
        body.write(f"--{boundary}\r\n".encode())
        body.write(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.write(value.encode("utf-8"))
        body.write(b"\r\n")
    for field_name, filename, data, content_type in files:
        body.write(f"--{boundary}\r\n".encode())
        body.write(f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode())
        body.write(f"Content-Type: {content_type}\r\n\r\n".encode())
        body.write(data)
        body.write(b"\r\n")
    body.write(f"--{boundary}--\r\n".encode())
    return body.getvalue(), f"multipart/form-data; boundary={boundary}"


def call_gpt_image_edit(
    layout_png_bytes: bytes,
    concept_png_bytes: bytes | None,
    prompt: str,
    api_key: str,
    model: str = "gpt-image-1",
    size: str = "1536x1024",
    quality: str = "high",
    timeout_sec: int = 240,
) -> bytes:
    fields = [
        ("model", model),
        ("prompt", prompt),
        ("size", size),
        ("quality", quality),
        ("input_fidelity", "high"),
    ]
    files = [("image[]", "layout_blueprint.png", layout_png_bytes, "image/png")]
    if concept_png_bytes:
        files.append(("image[]", "concept_art_ref.png", concept_png_bytes, "image/png"))
    payload, content_type = _encode_multipart(fields, files)
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/edits",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenAI images/edits HTTP {exc.code}: {err_body[:600]}") from exc

    data = (raw.get("data") or [{}])[0]
    if "b64_json" in data:
        return base64.b64decode(data["b64_json"])
    if "url" in data:
        with urllib.request.urlopen(data["url"], timeout=120) as img_resp:
            return img_resp.read()
    raise RuntimeError(f"Unexpected OpenAI images/edits response keys: {list(raw.keys())}")


GPT_W = 1536
GPT_H = 1024


def _gpt_inner_box(size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Largest uniformly scaled box for a plate of `size` centred in the 1536x1024 GPT canvas."""
    w, h = size
    s = min(GPT_W / w, GPT_H / h)
    iw, ih = round(w * s), round(h * s)
    return (GPT_W - iw) // 2, (GPT_H - ih) // 2, iw, ih


def pad_to_gpt_canvas(plate: Image.Image) -> Image.Image:
    """Uniformly scale any plate into 1536x1024 and edge-replicate the margins (aspect lock)."""
    x0, y0, iw, ih = _gpt_inner_box(plate.size)
    inner = plate.convert("RGB").resize((iw, ih), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (GPT_W, GPT_H))
    canvas.paste(inner, (x0, y0))
    right_w, bottom_h = GPT_W - x0 - iw, GPT_H - y0 - ih
    if x0:
        canvas.paste(inner.crop((0, 0, 1, ih)).resize((x0, ih), Image.Resampling.NEAREST), (0, y0))
    if right_w:
        canvas.paste(inner.crop((iw - 1, 0, iw, ih)).resize((right_w, ih), Image.Resampling.NEAREST), (x0 + iw, y0))
    if y0:
        canvas.paste(canvas.crop((0, y0, GPT_W, y0 + 1)).resize((GPT_W, y0), Image.Resampling.NEAREST), (0, 0))
    if bottom_h:
        canvas.paste(canvas.crop((0, y0 + ih - 1, GPT_W, y0 + ih)).resize((GPT_W, bottom_h), Image.Resampling.NEAREST), (0, y0 + ih))
    return canvas


def crop_from_gpt_canvas(gpt_img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Exact inverse of pad_to_gpt_canvas for a plate of `size`."""
    rgb = gpt_img.convert("RGB")
    if rgb.size != (GPT_W, GPT_H):
        rgb = rgb.resize((GPT_W, GPT_H), Image.Resampling.LANCZOS)
    x0, y0, iw, ih = _gpt_inner_box(size)
    return rgb.crop((x0, y0, x0 + iw, y0 + ih)).resize(size, Image.Resampling.LANCZOS)


@contextmanager
def _mlr_frame(doc: dict[str, Any]) -> Iterator[None]:
    """map_landform_renderer sizes its canvas from module globals; point them at this plate's frame_km."""
    # shortcut: biome_field still paints a fixed 12 x 10 km colour field that mlr stretches onto the plate, so biome
    # tints (not geometry, DEM shading or masks) drift on L0 frames; give biome_field a frame_km argument in Wave 2C.
    w_km, h_km = doc["frame_km"]["width_km"], doc["frame_km"]["height_km"]
    saved = (mlr.W_KM, mlr.H_KM, mlr.CONT_W, mlr.CONT_H, mlr.PX_PER_KM)
    saved_s03 = (s03.W_KM, s03.H_KM)
    mlr.W_KM, mlr.H_KM = w_km, h_km
    mlr.CONT_W, mlr.CONT_H = frame_px(doc["frame_km"])
    mlr.PX_PER_KM = resolve_px_per_km(doc["frame_km"])
    s03.set_frame(w_km, h_km)
    try:
        yield
    finally:
        mlr.W_KM, mlr.H_KM, mlr.CONT_W, mlr.CONT_H, mlr.PX_PER_KM = saved
        s03.set_frame(*saved_s03)


def fresh_step0_3(
    cid: str, s4_doc: dict[str, Any], step0_3_dir: Path, all_dists: dict[str, Any], all_nodes: dict[str, Any]
) -> tuple[dict[str, Any], list[list[float]]]:
    """In-memory Step 0-3 (doc, dem), refused unless it is byte-identical to the on-disk doc this Step 4 was built on."""
    s03_path = step0_3_dir / f"{cid}-step0-3.json"
    if not s03_path.is_file():
        raise ValueError(f"{s03_path} is missing: regenerate Step 0-3/4")
    raw = s03_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != s4_doc.get("step0_3_sha256"):
        raise ValueError(f"{cid} Step 4 was built on a different Step 0-3 than {s03_path}: regenerate Step 0-3/4")
    doc, dem, _, _ = s03.generate_continent(cid, all_dists, all_nodes)
    if raw.decode("utf-8") != s03.canonical_json(doc):
        raise ValueError(f"{s03_path} is stale against the current Step 0-3 generator: regenerate Step 0-3/4")
    return doc, dem


def _with_lake_islands(doc: dict[str, Any]) -> dict[str, Any]:
    # mlr carves delta islands out of the water mask and paints them as land, which is what lake islands need
    rings = [ring for h in doc["hydrology"] if h.get("kind") == "lake" for ring in (h.get("island_polygons_km") or [])]
    return {**doc, "delta_islands_km": [*(doc.get("delta_islands_km") or []), *rings]} if rings else doc


def plate_masks(doc: dict[str, Any]) -> tuple[Image.Image, Image.Image]:
    """Land and water masks of one plate at frame_px, lake islands as land."""
    with _mlr_frame(doc):
        land, water, _ = mlr.build_land_and_water_masks([_with_lake_islands(doc)])
    return land, water


def render_plate_base(
    cid: str,
    doc: dict[str, Any],
    dem: list[list[float]],
    road_clear_mask: Image.Image | None = None,
) -> tuple[Image.Image, Image.Image, Image.Image]:
    """Deterministic Step 0-3 landform plate at frame_px: terrain, water, lake islands, chasm rifts."""
    with _mlr_frame(doc):
        canvas, land, water = mlr.render_base_landform_canvas([cid], [_with_lake_islands(doc)], [dem], road_clear_mask=road_clear_mask)
    draw = ImageDraw.Draw(canvas, "RGBA")
    for ch in doc.get("chasm_masks") or []:
        pts = [(p[0] * mlr.PX_PER_KM, p[1] * mlr.PX_PER_KM) for p in ch["polygon_km"]]
        if len(pts) >= 3:
            draw.polygon(pts, fill=(58, 34, 30, 170), outline=(28, 16, 12, 230))
    return canvas, land, water


def render_step4_guided_blueprint(
    cid: str,
    doc: dict[str, Any],
    dem: list[list[float]],
    step4_dir: Path,
) -> Image.Image:
    """Render the frame_px 1:1 blueprint with Step 4 roads, bridges, and town footprints baked in (no text/UI pins)."""
    s4_path = step4_dir / f"{cid}-step4.json"
    s4_doc = json.loads(s4_path.read_text(encoding="utf-8")) if s4_path.exists() else None
    road_clear = Image.new("L", frame_px(doc["frame_km"]), 0)
    if s4_doc is not None:
        rm_draw = ImageDraw.Draw(road_clear)
        for r in s4_doc.get("routes") or []:
            pts = [(p[0] * mlr.PX_PER_KM, p[1] * mlr.PX_PER_KM) for p in r["waypoints_km"]]
            if len(pts) >= 2:
                rm_draw.line(pts, fill=255, width=20)
        for n in s4_doc.get("nodes") or []:
            nx, ny = n["x_km"] * mlr.PX_PER_KM, n["y_km"] * mlr.PX_PER_KM
            rad = 28 if n["kind"] == "town" else 14
            rm_draw.ellipse((nx - rad, ny - rad, nx + rad, ny + rad), fill=255)

    canvas, _, _ = render_plate_base(cid, doc, dem, road_clear_mask=road_clear if s4_doc else None)
    if s4_doc is None:
        return canvas

    draw = ImageDraw.Draw(canvas, "RGBA")
    # Bake ONLY Tier 1+2 main roads/highways (no D#/H# spiderweb clutter), bridges, and real Step 4 towns
    for tier in (1, 2):
        for r in s4_doc.get("routes") or []:
            is_ic = bool(r.get("is_inter_continent"))
            is_main = is_ic or r.get("is_pilot") or r.get("route_type") == "main_road"
            r_tier = 2 if is_ic else (1 if is_main else 0)
            if r_tier != tier:
                continue
            pts = [(p[0] * mlr.PX_PER_KM, p[1] * mlr.PX_PER_KM) for p in r["waypoints_km"]]
            if len(pts) < 2:
                continue
            if tier == 1:
                draw.line(pts, fill=(104, 76, 46, 220), width=8, joint="curve")
                draw.line(pts, fill=(232, 212, 168, 245), width=5, joint="curve")
            else:
                draw.line(pts, fill=(92, 62, 34, 240), width=11, joint="curve")
                draw.line(pts, fill=(246, 228, 182, 255), width=7, joint="curve")

    for r in s4_doc.get("routes") or []:
        wps = r["waypoints_km"]
        for br in r.get("bridge_crossings") or []:
            bx, by = float(br["x_km"]) * mlr.PX_PER_KM, float(br["y_km"]) * mlr.PX_PER_KM
            best_i = min(range(len(wps)), key=lambda i: abs(wps[i][0] - float(br["x_km"])) + abs(wps[i][1] - float(br["y_km"])))
            p0 = wps[max(0, best_i - 1)]
            p1 = wps[min(len(wps) - 1, best_i + 1)]
            ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            hl, hw = max(9.0, min(16.0, float(br.get("span_m", 80.0)) * 0.09)), 5.5
            ca, sa = math.cos(ang), math.sin(ang)
            corners = [(bx + dx * ca - dy * sa, by + dx * sa + dy * ca) for dx, dy in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw))]
            draw.polygon(corners, fill=(198, 152, 96, 255), outline=(84, 52, 24, 255))

    for n in s4_doc.get("nodes") or []:
        if n["kind"] == "town":
            nx, ny = n["x_km"] * mlr.PX_PER_KM, n["y_km"] * mlr.PX_PER_KM
            draw.ellipse((nx - 18, ny - 18, nx + 18, ny + 18), fill=(214, 196, 158, 235), outline=(112, 82, 48, 245), width=2)
            for dx, dy in ((-9, -8), (2, -9), (-8, 2), (2, 2), (-3, -3)):
                draw.rectangle((nx + dx, ny + dy, nx + dx + 6, ny + dy + 5), fill=(196, 86, 52, 250), outline=(88, 42, 24, 250), width=1)
    return canvas


def generate_underlay_for_continent(
    cid: str,
    out_dir: Path,
    api_key: str,
    all_dists: dict[str, Any],
    all_nodes: dict[str, Any],
    quality: str = "high",
    dry_run: bool = False,
    step4_dir: Path | None = None,
    step0_3_dir: Path | None = None,
    layout_order: list[str] | None = None,
) -> Path:
    require_step0_1_gate_pass(cid, layout_order=layout_order or [cid])
    concept_path = CONCEPT_ART_BY_CONTINENT.get(cid)
    if not concept_path or not concept_path.exists():
        raise FileNotFoundError(f"Missing Concept Art reference for {cid}: {concept_path}")

    step4_dir = step4_dir or (ROOT / "content/studio/maps/step4")
    s4_path = step4_dir / f"{cid}-step4.json"
    if not s4_path.is_file():
        raise FileNotFoundError(f"Missing Step 4 input: {s4_path}")
    s4_doc = json.loads(s4_path.read_text(encoding="utf-8"))
    doc, dem = fresh_step0_3(cid, s4_doc, step0_3_dir or step4_dir.parent / "step0-3", all_dists, all_nodes)
    layout_canvas = render_step4_guided_blueprint(cid, doc, dem, step4_dir)
    prompt = build_painterly_prompt(cid, doc)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{cid}-underlay.png"
    layout_path = out_dir / f"{cid}-layout-blueprint.png"
    layout_canvas.save(layout_path, format="PNG", optimize=True)

    if dry_run:
        print(f"[DRY-RUN] {cid}: layout={layout_path} ref={concept_path} prompt_len={len(prompt)}")
        return out_path

    padded_layout = pad_to_gpt_canvas(layout_canvas)
    buf_layout = BytesIO()
    padded_layout.save(buf_layout, format="PNG")

    ref_img = Image.open(concept_path).convert("RGB")
    ref_img.thumbnail((GPT_W, GPT_H), Image.Resampling.LANCZOS)
    buf_ref = BytesIO()
    ref_img.save(buf_ref, format="PNG")

    print(f"[GPT] Painting 1:1 aspect-locked underlay for {cid} ({quality})...", flush=True)
    raw_bytes = call_gpt_image_edit(
        buf_layout.getvalue(),
        buf_ref.getvalue(),
        prompt,
        api_key=api_key,
        quality=quality,
    )
    painted = crop_from_gpt_canvas(Image.open(BytesIO(raw_bytes)), layout_canvas.size)
    painted.save(out_path, format="PNG", optimize=True)
    print(f"[OK] Wrote {out_path} ({painted.size[0]}x{painted.size[1]})", flush=True)
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate 1:1 GPT painterly map underlays from Step 0-3 layout + Concept Art")
    parser.add_argument(
        "--continents",
        nargs="+",
        default=[
            "continent-04-verdant",
            "continent-01-hearthbloom-basin",
            "continent-02-clockwork-steppe",
        ],
    )
    parser.add_argument("--out-dir", type=Path, default=ROOT / "content/studio/maps/step5")
    parser.add_argument("--quality", choices=["low", "medium", "high"], default="high")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    try:
        require_step0_1_gate_pass(args.continents, layout_order=args.continents)
    except Step01GateError as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 1

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key and not args.dry_run:
        print("Error: OPENAI_API_KEY is not set", file=sys.stderr)
        return 2

    unknown = [c for c in args.continents if c not in s03.BIOME_PROFILES]
    if unknown:
        print(f"Unknown continent(s): {unknown}", file=sys.stderr)
        return 2

    dist_files = list((ROOT / "content/studio/districts").rglob("*.json"))
    node_files = list((ROOT / "content/studio/nodes").rglob("*.json"))
    all_dists = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in dist_files}
    all_nodes = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8")) for p in node_files}

    for cid in args.continents:
        generate_underlay_for_continent(
            cid,
            args.out_dir,
            api_key=api_key,
            all_dists=all_dists,
            all_nodes=all_nodes,
            quality=args.quality,
            dry_run=args.dry_run,
            layout_order=args.continents,
        )
    return refresh_studio_maps_index(args.out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
