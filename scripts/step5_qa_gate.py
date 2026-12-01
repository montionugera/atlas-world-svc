#!/usr/bin/env python3
"""Executable Step 5 Map QA Gate (Enforcement Layer — prevents skipping Falsifier or shipping open P1s).

Blocks delivery (exit 1) unless ALL of the following hold for the current Step 5 build:
  1. Manifest exists and passes vector registration (routes, bridges, towns, max_drift <= 8m).
  2. Fresh per-continent `vision_qa` verdicts exist (mtime >= plate PNG mtime) with:
       - overall_score >= 7.0
       - 0 P1 defects (CONDITIONAL_PASS with any P1 is BLOCKED)
  3. Fresh 1:1 zoomed-crop `vision_qa` verdict exists (catches oblique/ridge/town-offset artifacts).
  4. AIOS Falsifier stamp exists matching the current `canvas_sha256` with verdict == "PASS".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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
    failures: list[str] = []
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
        if expected_psha and disk_psha != expected_psha:
            failures.append(f"[{cid}] Manifest plate_sha256 mismatch vs disk ({expected_psha[:12]} != {disk_psha[:12]})")
        plate_mtime = plate_path.stat().st_mtime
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
            if vpath.stat().st_mtime + 1.0 < plate_mtime:
                failures.append(f"[{cid}] Stale vision_qa verdict ({vpath.name} older than {plate_path.name})")
            data = json.loads(vpath.read_text(encoding="utf-8"))
            score = float(data.get("overall_score", 0.0))
            p1s = [d for d in (data.get("defects") or []) if str(d.get("severity") or d.get("priority") or "").upper() == "P1"]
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
                if cpath.stat().st_mtime + 1.0 < plate_mtime:
                    failures.append(f"[{cid}] Stale 1:1 crop verdict ({cpath.name} older than {plate_path.name})")
                cdata = json.loads(cpath.read_text(encoding="utf-8"))
                cscore = float(cdata.get("overall_score", 0.0))
                cp1s = [d for d in (cdata.get("defects") or []) if str(d.get("severity") or d.get("priority") or "").upper() == "P1"]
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
    if len(cids) >= 2:
        canvas_mtime = canvas_path.stat().st_mtime if canvas_path.exists() else 0.0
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
                if spath.stat().st_mtime + 1.0 < canvas_mtime:
                    failures.append(f"[seam x={seam_x}] Stale seam crop verdict ({spath.name} older than stitched canvas)")
                sdata = json.loads(spath.read_text(encoding="utf-8"))
                sscore = float(sdata.get("overall_score", 0.0))
                sp1s = [d for d in (sdata.get("defects") or []) if str(d.get("severity") or d.get("priority") or "").upper() == "P1"]
                if sscore < min_score:
                    failures.append(f"[seam x={seam_x}] seam crop score {sscore} < {min_score} ({spath.name})")
                if sp1s:
                    sissues = "; ".join(f"{d.get('location')}: {d.get('issue', '')[:80]}" for d in sp1s)
                    failures.append(f"[seam x={seam_x}] seam crop has {len(sp1s)} open P1 defect(s): {sissues}")

    falsifier_path = qa_dir / "aios_falsifier_step5.json"
    if not falsifier_path.exists():
        failures.append(f"Missing AIOS Falsifier stamp: {falsifier_path}")
    else:
        fdata = json.loads(falsifier_path.read_text(encoding="utf-8"))
        if fdata.get("canvas_sha256") != canvas_sha:
            failures.append(f"Stale AIOS Falsifier stamp (sha {fdata.get('canvas_sha256', '')[:12]} != {canvas_sha[:12]})")
        if str(fdata.get("verdict", "")).upper() != "PASS":
            failures.append(f"AIOS Falsifier verdict is {fdata.get('verdict')} (must be PASS)")

    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hard Step 5 QA Gate (blocks delivery on open P1s, missing crops, or skipped Falsifier).")
    parser.add_argument("--step5-dir", type=Path, default=ROOT / "content/studio/maps/step5")
    parser.add_argument("--step0-3-dir", type=Path, default=ROOT / "content/studio/maps/step0-3")
    parser.add_argument("--qa-dir", type=Path, default=Path("/tmp"))
    parser.add_argument("--min-score", type=float, default=7.0)
    parser.add_argument("--check-blueprints", action="store_true", help="Pre-paint blueprint cleanliness gate before ChatGPT.")
    args = parser.parse_args(argv)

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
