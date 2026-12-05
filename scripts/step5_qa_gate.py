#!/usr/bin/env python3
"""Executable Step 5 Map QA Gate (Enforcement Layer — prevents skipping Falsifier or shipping open P1s).

Blocks delivery (exit 1) unless ALL of the following hold for the current Step 5 build:
  1. Manifest exists and passes vector registration (routes, bridges, towns, max_drift <= 8m).
  2. Per-continent `vision_qa` verdicts bind the plate PNG's live SHA-256 (no mtime trust) with:
       - overall_score >= 7.0
       - 0 P1 defects (CONDITIONAL_PASS with any P1 is BLOCKED)
  3. 1:1 zoomed-crop `vision_qa` verdicts bind the same plate SHA-256.
  4. AIOS Falsifier stamp matches `canvas_sha256`, says PASS, binds surface.webp, the frozen
     surface mask and world-topology.json by SHA-256, and passes the strict blind-falsifier schema.
  5. The stitched plate order agrees with the world-topology 8-direction bearings (WORLD-03).

`--check-step0-1 <cid>` is the $0 pre-paint gate (F-326): WORLD-01..05 with no waivers for the
target continent, a deterministic 3-panel compare PNG, and a SHA-256 bound blind falsifier JSON
(`step0_1_falsifier_<cid>.json`). The Step 5 paint/render entry points call
`require_step0_1_gate_pass` before any paid or rendering call; there is no bypass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import world_topology_gates as wtg

DEFAULT_QA_DIR = ROOT / "content/studio/maps/qa-verdicts"
BANNED_QA_ROOTS = ("/tmp", "/private/tmp", "/var/tmp", "/private/var/tmp")
VERIFIER_ALLOWLIST = frozenset({"codex_qa", "vision_qa", "audy", "independent-falsifier"})
STRICT_TRUE = ("edge_parity_verified", "drainage_target_verified")
STRICT_FALSE = ("invented_ocean_detected",)
MIN_WORLD_CROP_IOU = 0.80
IOU_CLAIM_TOLERANCE = 0.01
PANEL_W, PANEL_H = 480, 400
MASK_RGBA = {0: (20, 70, 160, 150), 1: (0, 0, 0, 0), 2: (60, 200, 230, 170), 3: (110, 20, 20, 170)}


class Step01GateError(RuntimeError):
    def __init__(self, failures: list[str]):
        super().__init__("Step 0-1 gate failed:\n  - " + "\n  - ".join(failures))
        self.failures = failures


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def qa_dir_failures(qa_dir: Path) -> list[str]:
    resolved = str(qa_dir.resolve()).lower()  # macOS volumes are case-insensitive: /private/TMP is /private/tmp
    if any(resolved == r or resolved.startswith(r + "/") for r in BANNED_QA_ROOTS):
        return [f"--qa-dir {qa_dir} is under /tmp; verdicts must live in a deterministic repo or build-artifact directory"]
    return []


def _load_verdict(path: Path) -> dict[str, Any]:
    """Strict load: duplicate keys or NaN/Infinity raise, and a non-object verdict counts as empty."""
    data = wtg._load_json_strict(path)
    return data if isinstance(data, dict) else {}


def _score(data: dict[str, Any]) -> float:
    v = data.get("overall_score")
    return float(v) if _is_number(v) and math.isfinite(v) else 0.0


def _p1_defects(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Open P1s; a malformed defect entry counts as P1 so it blocks instead of crashing."""
    defects = data.get("defects") or []
    if not isinstance(defects, list):
        return [{"location": "defects", "issue": "defects is not a list"}]
    return [
        d if isinstance(d, dict) else {"location": "defects", "issue": f"malformed defect {d!r}"}
        for d in defects
        if not isinstance(d, dict) or str(d.get("severity") or d.get("priority") or "").upper() == "P1"
    ]


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_bound_references(data: dict[str, Any], required: dict[str, str], label: str, self_path: Path | None = None) -> list[str]:
    """`checked_references` = [{"path", "sha256"}]: every required path present once, with its live disk hash."""
    refs = data.get("checked_references")
    if not isinstance(refs, list) or not all(isinstance(r, dict) for r in refs):
        return [f"{label}: checked_references must be a list of {{path, sha256}} objects"]
    failures: list[str] = []
    by_path: dict[str, str] = {}
    paths_by_sha: dict[str, str] = {}
    for r in refs:
        path, sha = r.get("path"), r.get("sha256")
        if not isinstance(path, str) or not isinstance(sha, str) or len(sha) != 64:
            failures.append(f"{label}: malformed reference {r!r}")
            continue
        if self_path is not None and Path(path).name == self_path.name:
            failures.append(f"{label}: self-referential reference to {path}")
        if path in by_path:
            failures.append(f"{label}: duplicate reference path {path}")
        if sha in paths_by_sha and paths_by_sha[sha] != path:
            failures.append(f"{label}: sha256 {sha[:12]} reused for {paths_by_sha[sha]} and {path}")
        by_path[path] = sha
        paths_by_sha.setdefault(sha, path)
    for path, live in required.items():
        if path not in by_path:
            failures.append(f"{label}: missing SHA-256 reference for {path}")
        elif by_path[path] != live:
            failures.append(f"{label}: {path} sha256 {by_path[path][:12]} != live {live[:12]}")
    return failures


def check_blind_falsifier(data: Any, label: str) -> list[str]:
    if not isinstance(data, dict):
        return [f"{label}: must be a JSON object"]
    failures = []
    verifier = data.get("verifier")
    if not isinstance(verifier, str) or verifier not in VERIFIER_ALLOWLIST:
        failures.append(f"{label}: verifier {verifier!r} not in independent allowlist {sorted(VERIFIER_ALLOWLIST)}")
    if "tool" in data and data["tool"] not in VERIFIER_ALLOWLIST:
        failures.append(f"{label}: tool {data['tool']!r} not in independent allowlist")
    if data.get("verdict") != "PASS":
        failures.append(f"{label}: verdict must be the string PASS, got {data.get('verdict')!r}")
    defects = data.get("defects", [])
    if not isinstance(defects, list) or not all(isinstance(d, dict) for d in defects):
        failures.append(f"{label}: defects must be a list of objects")
    elif any(str(d.get("severity") or d.get("priority") or "").upper() == "P1" for d in defects):
        failures.append(f"{label}: open P1 defect(s) block the gate")
    for key in STRICT_TRUE:
        if data.get(key) is not True:
            failures.append(f"{label}: {key} must be JSON true, got {data.get(key)!r}")
    for key in STRICT_FALSE:
        if data.get(key) is not False:
            failures.append(f"{label}: {key} must be JSON false, got {data.get(key)!r}")
    return failures


def _world_refs(world: wtg.World) -> dict[str, str]:
    mask = world.resolve(world.realms["surface"]["reference_mask"]["path"])
    return {
        world.rel(p): world.sha(p)
        for p in (world.surface_overview(), mask, world.topology_path)
    }


def render_step0_1_compare_panel(world: wtg.World, cid: str) -> bytes:
    """Deterministic PNG: world overview + frozen mask crop | Step 0-1 land/rivers/lakes | reference art."""
    region = world.regions[cid]
    s = world.step03[cid]
    frame = world.realms["surface"]["world_frame_km"]
    x0, y0, x1, y1 = region["world_bbox_km"]
    with Image.open(world.surface_overview()) as im:
        ov = im.convert("RGB")
    sx, sy = ov.width / frame["width_km"], ov.height / frame["height_km"]
    box = (round(x0 * sx), round(y0 * sy), round(x1 * sx), round(y1 * sy))
    overview_crop = ov.crop(box).resize((PANEL_W, PANEL_H), Image.Resampling.LANCZOS)
    mask = Image.frombytes("L", world.mask_size, world.mask).crop(box).resize((PANEL_W, PANEL_H), Image.Resampling.NEAREST)
    tint = Image.new("RGBA", (PANEL_W, PANEL_H))
    tint.putdata([MASK_RGBA.get(v, (255, 0, 255, 255)) for v in mask.getdata()])
    p1 = Image.alpha_composite(overview_crop.convert("RGBA"), tint).convert("RGB")

    p2 = Image.new("RGB", (PANEL_W, PANEL_H), (20, 70, 160))
    d = ImageDraw.Draw(p2)
    kx, ky = PANEL_W / s.w, PANEL_H / s.h

    def px(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(x * kx, y * ky) for x, y in pts]

    for ring in s.land_rings:
        if len(ring) >= 3:
            d.polygon(px(ring), fill=(150, 170, 100))
    for ring in s.lakes:
        if len(ring) >= 3:
            d.polygon(px(ring), fill=(60, 200, 230))
    for h in s.doc.get("hydrology") or []:
        line = h.get("centerline_smooth_km") or []
        if h.get("kind") in ("river", "creek") and len(line) >= 2:
            d.line(px([(float(p[0]), float(p[1])) for p in line]), fill=(40, 120, 255), width=2)

    views = {v["view_id"]: v["image"] for v in world.realms[region["realm_id"]]["overview_views"]}
    ref_path = views.get(region["atlas_view_id"])
    if ref_path:
        with Image.open(world.resolve(ref_path)) as im:
            p3 = im.convert("RGB").resize((PANEL_W, PANEL_H), Image.Resampling.LANCZOS)
    else:
        p3 = ov.crop(box).resize((PANEL_W, PANEL_H), Image.Resampling.LANCZOS)

    sheet = Image.new("RGB", (PANEL_W * 3, PANEL_H), (0, 0, 0))
    for i, panel in enumerate((p1, p2, p3)):
        sheet.paste(panel, (i * PANEL_W, 0))
    buf = BytesIO()
    sheet.save(buf, format="PNG")
    return buf.getvalue()


def check_step0_1_gate(
    cid: str,
    qa_dir: Path = DEFAULT_QA_DIR,
    studio_dir: Path | None = None,
    write_panel: bool = False,
    report: dict[str, Any] | None = None,
) -> list[str]:
    """WORLD-01..05 with no waivers for `cid` + compare panel + SHA-256 bound blind falsifier. $0, no network."""
    failures = qa_dir_failures(qa_dir)
    if failures:
        return failures
    report = report or wtg.run_gates(studio_dir or wtg.DEFAULT_STUDIO_DIR, no_waivers=True)
    world = report["world"]
    failures += [
        wtg.format_violation(v)
        for v in report["violations"]
        if (v["region_id"] in (None, cid) or v["code"] == "WATERSHED_DAG") and v["gate_id"] != "WORLD-06"
    ]
    if world.topology is None or cid not in world.regions:
        return failures + [f"[{cid}] not a world-topology region"]
    failures += [wtg.format_violation(v) for v in wtg.inbound_link_violations(world, cid)]
    if cid not in world.step03:
        return failures + [f"[{cid}] missing {world.rel(world.step03_path(cid))}"]
    if world.mask is None:
        return failures + [f"[{cid}] frozen surface mask unavailable"]

    panel_name = f"step0_1_compare_{cid}.png"
    fpath = qa_dir / f"step0_1_falsifier_{cid}.json"
    if not write_panel and not fpath.is_file():
        return failures + [f"[{cid}] missing blind falsifier {fpath} (render the compare panel with --check-step0-1 {cid})"]
    panel = render_step0_1_compare_panel(world, cid)
    panel_sha = hashlib.sha256(panel).hexdigest()
    if write_panel and not qa_dir_failures(qa_dir):
        qa_dir.mkdir(parents=True, exist_ok=True)
        (qa_dir / panel_name).write_bytes(panel)
    if not fpath.is_file():
        return failures + [f"[{cid}] missing blind falsifier {fpath} (compare panel {panel_name} sha256 {panel_sha})"]
    try:
        data = wtg._load_json_strict(fpath)
    except ValueError as exc:
        return failures + [f"[{cid}] {fpath.name}: {exc}"]
    failures += check_blind_falsifier(data, fpath.name)
    required = _world_refs(world)
    required[world.rel(world.step03_path(cid))] = world.sha(world.step03_path(cid))
    required[panel_name] = panel_sha
    if isinstance(data, dict):
        failures += check_bound_references(data, required, fpath.name, self_path=fpath)
        iou = data.get("world_crop_iou")
        if not _is_number(iou) or iou < MIN_WORLD_CROP_IOU:
            failures.append(f"{fpath.name}: world_crop_iou must be a number >= {MIN_WORLD_CROP_IOU}, got {iou!r}")
        elif world.regions[cid]["landform_class"] != "floating_sky":
            frame = world.realms["surface"]["world_frame_km"]
            measured = wtg.parent_mask_iou(world.step03[cid], world.regions[cid]["world_bbox_km"], world.mask, *world.mask_size, frame["width_km"], frame["height_km"])
            if abs(iou - measured) > IOU_CLAIM_TOLERANCE:
                failures.append(f"{fpath.name}: world_crop_iou {iou} disagrees with the measured parent-mask IoU")
    return failures


def require_step0_1_gate_pass(cids: str | list[str], qa_dir: Path = DEFAULT_QA_DIR, layout_order: list[str] | None = None) -> None:
    """Entry-point lock for paid paint and Step 5 render calls. Raises Step01GateError; no bypass."""
    report = wtg.run_gates(no_waivers=True)
    failures: list[str] = []
    for cid in [cids] if isinstance(cids, str) else cids:
        failures += check_step0_1_gate(cid, qa_dir, report=report)
    if layout_order and report["world"].topology is not None:
        failures += [wtg.format_violation(v) for v in wtg.check_layout_bearings(report["world"], wtg.strip_layout(layout_order))]
    if failures:
        raise Step01GateError(list(dict.fromkeys(failures)))


def check_blueprints_preflight(step0_3_dir: Path, step5_dir: Path, cids: list[str]) -> list[str]:
    failures: list[str] = []
    for cid in cids:
        bp = step5_dir / f"{cid}-layout-blueprint.png"
        if not bp.exists():
            failures.append(f"[{cid}] Missing layout blueprint: {bp}")
        else:
            with Image.open(bp) as im:
                if im.size != (1200, 1000):
                    failures.append(f"[{cid}] Blueprint size {im.size} != (1200, 1000)")
        doc_path = step0_3_dir / f"{cid}-step0-3.json"
        if doc_path.exists():
            doc = json.loads(doc_path.read_text(encoding="utf-8"))
            fake_towns = [
                lm.get("id")
                for lm in (doc.get("iconic_landmarks") or [])
                if lm.get("kind") in ("settlement_cluster", "hilltop_citadel")
            ]
            if fake_towns:
                failures.append(f"[{cid}] Fake settlement landmarks conflict with DB towns: {fake_towns}")
            boxy_zones = [
                z.get("id")
                for z in (doc.get("macro_zones") or []) + (doc.get("plateau_terraces") or [])
                if len(z.get("poly_km") or []) < 12
            ]
            if boxy_zones:
                failures.append(f"[{cid}] Boxy <12-vertex macro_zones/plateau_terraces found: {boxy_zones}")
    return failures


def check_step5_gate(
    step5_dir: Path,
    qa_dir: Path,
    min_score: float = 7.0,
) -> list[str]:
    failures: list[str] = qa_dir_failures(qa_dir)
    if failures:
        return failures
    world_report = wtg.run_gates()
    world = world_report["world"]
    failures += [wtg.format_violation(v) for v in world_report["violations"]]
    manifest_path = step5_dir / "three-continents-step5-manifest.json"
    if not manifest_path.exists():
        return [f"Missing manifest: {manifest_path}"]

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    v = manifest.get("verification") or {}
    if v.get("total_routes_rendered") != v.get("expected_routes"):
        failures.append(f"Route count mismatch: {v.get('total_routes_rendered')}/{v.get('expected_routes')}")
    if v.get("total_bridges_rendered") != v.get("expected_bridges"):
        failures.append(f"Bridge count mismatch: {v.get('total_bridges_rendered')}/{v.get('expected_bridges')}")
    if v.get("town_registration_failures"):
        failures.append(f"Town registration failures: {v['town_registration_failures']}")
    if int(v.get("town_labels_dropped", 0)) > 0:
        failures.append(f"Dropped town labels: {v['town_labels_dropped']}")
    if int(v.get("landmark_labels_dropped", 0)) > 0:
        failures.append(f"Dropped iconic landmark labels: {v['landmark_labels_dropped']}")
    if float(v.get("max_registration_drift_m", 999.0)) > 8.0:
        failures.append(f"Registration drift {v.get('max_registration_drift_m')}m > 8.0m")

    cids = manifest.get("continents") or []
    plate_shas = manifest.get("plate_sha256") or {}
    underlay_hashes: dict[str, str] = {}
    for cid in cids:
        plate_path = step5_dir / f"{cid}-step5.png"
        if not plate_path.exists():
            failures.append(f"Missing plate PNG: {plate_path}")
            continue
        expected_psha = plate_shas.get(cid, "")
        disk_psha = _sha256_file(plate_path)
        if disk_psha != expected_psha:
            failures.append(f"[{cid}] Manifest plate_sha256 mismatch vs disk ({expected_psha[:12]} != {disk_psha[:12]})")
        plate_rel, plate_sha = plate_path.name, disk_psha
        short = cid.split("-")[2] if len(cid.split("-")) >= 3 else cid

        underlay_path = step5_dir / f"{cid}-underlay.png"
        if manifest.get("underlay_mode") == "gpt-painted-underlay":
            if not underlay_path.exists():
                failures.append(f"[{cid}] Missing GPT underlay: {underlay_path}")
            else:
                with Image.open(underlay_path) as uim:
                    if uim.size != (1200, 1000):
                        failures.append(f"[{cid}] Underlay size {uim.size} != (1200, 1000)")
                usha = _sha256_file(underlay_path)
                if usha in underlay_hashes:
                    failures.append(f"[{cid}] Duplicate underlay image (same SHA256 as {underlay_hashes[usha]})")
                underlay_hashes[usha] = cid

        verdict_candidates = [
            qa_dir / f"vision_qa_step5_{cid}.json",
            qa_dir / f"vision_qa_step5_s4guided_{short}.json",
            qa_dir / f"vision_qa_step5_gpt_{short}.json",
        ]
        vpath = next((p for p in verdict_candidates if p.exists()), None)
        if vpath is None:
            failures.append(f"[{cid}] Missing vision_qa verdict JSON in {qa_dir}")
        else:
            data = _load_verdict(vpath)
            failures += [f"[{cid}] {f}" for f in check_bound_references(data, {plate_rel: plate_sha}, vpath.name, self_path=vpath)]
            score = _score(data)
            p1s = _p1_defects(data)
            if score < min_score:
                failures.append(f"[{cid}] vision_qa score {score} < {min_score} ({vpath.name})")
            if p1s:
                issues = "; ".join(f"{d.get('location')}: {d.get('issue', '')[:80]}" for d in p1s)
                failures.append(f"[{cid}] {len(p1s)} open P1 defect(s) BLOCK delivery: {issues}")

        crop_matches = sorted(qa_dir.glob(f"vision_qa_step5_crop_{short}*.json"))
        if not crop_matches:
            failures.append(f"[{cid}] Missing 1:1 zoomed-crop vision_qa check (vision_qa_step5_crop_{short}*.json)")
        else:
            for cpath in crop_matches:
                cdata = _load_verdict(cpath)
                failures += [f"[{cid}] {f}" for f in check_bound_references(cdata, {plate_rel: plate_sha}, cpath.name, self_path=cpath)]
                cscore = _score(cdata)
                cp1s = _p1_defects(cdata)
                if cscore < min_score:
                    failures.append(f"[{cid}] 1:1 crop score {cscore} < {min_score} ({cpath.name})")
                if cp1s:
                    cissues = "; ".join(f"{d.get('location')}: {d.get('issue', '')[:80]}" for d in cp1s)
                    failures.append(f"[{cid}] 1:1 crop has {len(cp1s)} open P1 defect(s): {cissues}")

    canvas_sha = manifest.get("canvas_sha256", "")
    canvas_path = step5_dir / "three-continents-step5-canvas.png"
    if not canvas_path.exists():
        failures.append(f"Missing stitched canvas PNG: {canvas_path}")
    else:
        disk_sha = _sha256_file(canvas_path)
        if disk_sha != canvas_sha:
            failures.append(f"Manifest canvas_sha256 mismatch vs disk ({canvas_sha[:12]} != {disk_sha[:12]})")
    for sha_key, fname in (("stitched_sha256", "three-continents-step5.png"), ("preview_sha256", "three-continents-step5-preview.png")):
        expected_sha = manifest.get(sha_key, "")
        fpath = step5_dir / fname
        if expected_sha and fpath.exists():
            actual_sha = _sha256_file(fpath)
            if actual_sha != expected_sha:
                failures.append(f"Manifest {sha_key} mismatch vs disk ({expected_sha[:12]} != {actual_sha[:12]})")
    # Mandatory Seam-Bridge Underlay Integrity + 1:1 Cross-Continent Seam Crops (catches vertical stitch seams!)
    canvas_disk_sha = _sha256_file(canvas_path) if canvas_path.exists() else ""
    if len(cids) >= 2:
        for seam_idx in range(1, len(cids)):
            left_cid, right_cid = cids[seam_idx - 1], cids[seam_idx]
            if manifest.get("underlay_mode") == "gpt-painted-underlay":
                seam_ul = step5_dir / f"{left_cid}--{right_cid}-seam-underlay.png"
                if not seam_ul.exists():
                    failures.append(f"[seam {left_cid}--{right_cid}] Missing seam-bridge underlay: {seam_ul}")
                else:
                    with Image.open(seam_ul) as sim:
                        if sim.size != (1200, 1000):
                            failures.append(f"[seam {left_cid}--{right_cid}] Seam underlay size {sim.size} != (1200, 1000)")
                    ssha = _sha256_file(seam_ul)
                    if ssha in underlay_hashes:
                        failures.append(f"[seam {left_cid}--{right_cid}] Duplicate seam underlay (same SHA256 as {underlay_hashes[ssha]})")
                    underlay_hashes[ssha] = f"{left_cid}--{right_cid}-seam"
            seam_x = seam_idx * 1200
            seam_matches = sorted(qa_dir.glob(f"vision_qa_step5_crop_seam_{seam_x}*.json"))
            if not seam_matches:
                failures.append(f"[seam x={seam_x}] Missing 1:1 cross-continent seam crop vision_qa (vision_qa_step5_crop_seam_{seam_x}*.json)")
                continue
            for spath in seam_matches:
                sdata = _load_verdict(spath)
                failures += [f"[seam x={seam_x}] {f}" for f in check_bound_references(sdata, {canvas_path.name: canvas_disk_sha}, spath.name, self_path=spath)]
                sscore = _score(sdata)
                sp1s = _p1_defects(sdata)
                if sscore < min_score:
                    failures.append(f"[seam x={seam_x}] seam crop score {sscore} < {min_score} ({spath.name})")
                if sp1s:
                    sissues = "; ".join(f"{d.get('location')}: {d.get('issue', '')[:80]}" for d in sp1s)
                    failures.append(f"[seam x={seam_x}] seam crop has {len(sp1s)} open P1 defect(s): {sissues}")

    falsifier_path = qa_dir / "aios_falsifier_step5.json"
    if not falsifier_path.exists():
        failures.append(f"Missing AIOS Falsifier stamp: {falsifier_path}")
    else:
        fdata = _load_verdict(falsifier_path)
        if fdata.get("canvas_sha256") != canvas_sha:
            failures.append(f"Stale AIOS Falsifier stamp (sha {str(fdata.get('canvas_sha256'))[:12]} != {canvas_sha[:12]})")
        if fdata.get("verdict") != "PASS":
            failures.append(f"AIOS Falsifier verdict is {fdata.get('verdict')!r} (must be the string PASS)")
        failures += check_blind_falsifier(fdata, falsifier_path.name)
        if world.topology is not None:
            failures += check_bound_references(fdata, _world_refs(world), falsifier_path.name, self_path=falsifier_path)

    if world.topology is not None:
        failures += [wtg.format_violation(v) for v in wtg.check_layout_bearings(world, wtg.strip_layout(cids))]
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hard Step 5 QA Gate (blocks delivery on open P1s, missing crops, or skipped Falsifier).")
    parser.add_argument("--step5-dir", type=Path, default=ROOT / "content/studio/maps/step5")
    parser.add_argument("--step0-3-dir", type=Path, default=ROOT / "content/studio/maps/step0-3")
    parser.add_argument("--qa-dir", type=Path, default=DEFAULT_QA_DIR, help="verdict directory (never under /tmp)")
    parser.add_argument("--min-score", type=float, default=7.0)
    parser.add_argument("--check-blueprints", action="store_true", help="Pre-paint blueprint cleanliness gate before ChatGPT.")
    parser.add_argument("--check-step0-1", metavar="CID", help="$0 Step 0-1 gate: WORLD-01..05 (no waivers) + compare panel + blind falsifier.")
    args = parser.parse_args(argv)

    if args.check_step0_1:
        failures = check_step0_1_gate(args.check_step0_1, args.qa_dir, write_panel=True)
        if failures:
            print(f"[BLOCKED] Step 0-1 gate failed for {args.check_step0_1} ({len(failures)} blocker(s)):", file=sys.stderr)
            for f in failures:
                print(f"  - {f}", file=sys.stderr)
            return 1
        print(f"[PASS] Step 0-1 gate: {args.check_step0_1} passes WORLD-01..05 with no waivers and a SHA-256 bound blind falsifier.")
        return 0

    if args.check_blueprints:
        cids = ["continent-04-verdant", "continent-01-hearthbloom-basin", "continent-02-clockwork-steppe"]
        failures = check_blueprints_preflight(args.step0_3_dir, args.step5_dir, cids)
        if failures:
            print(f"[BLOCKED] Blueprint preflight failed ({len(failures)} blocker(s)):", file=sys.stderr)
            for f in failures:
                print(f"  - {f}", file=sys.stderr)
            return 1
        print("[PASS] Blueprint preflight: all 3 clean 1200x1000 blueprints ready for ChatGPT.")
        return 0

    failures = check_step5_gate(args.step5_dir, args.qa_dir, min_score=args.min_score)
    if failures:
        print(f"[BLOCKED] Step 5 QA Gate failed ({len(failures)} blocker(s)):", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1
    print("[PASS] Step 5 QA Gate: unique underlays, 0 P1 defects, fresh full + per-continent 1:1 crops >= 7.0, and matching AIOS Falsifier PASS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
