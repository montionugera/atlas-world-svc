#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

try:
    import numpy as np
except ImportError:
    np = None

CANONICAL_FRAME_RE = re.compile(r"^(F0[1-9])_[A-Za-z].*\.jpe?g$", re.IGNORECASE)
TOWN_FRAME_RE = re.compile(r"^(T(?:0[1-9]|1[0-2]))_[A-Za-z].*\.jpe?g$", re.IGNORECASE)
DOWNSCALE_SUFFIX_RE = re.compile(r"_(?:r\d+_1024|eye_1024|closeup_1024|1024)\.jpe?g$", re.IGNORECASE)
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
REQUIRED_FRAME_IDS = tuple(f"F0{i}" for i in range(1, 10))
TOWN_REQUIRED_FRAME_IDS = tuple(f"T{i:02d}" for i in range(1, 13))

SUITE_SPECS: dict[str, tuple[re.Pattern[str], tuple[str, ...], str, str]] = {
    "slice": (CANONICAL_FRAME_RE, REQUIRED_FRAME_IDS, "canonical-F01-F09", "F01..F09"),
    "town": (TOWN_FRAME_RE, TOWN_REQUIRED_FRAME_IDS, "canonical-T01-T12", "T01..T12"),
}

NEON_HUE_LO = 68.0
NEON_HUE_HI = 118.0
NEON_S_MIN = 0.72
NEON_V_MIN = 0.78
NEON_MAX_PCT = 1.0

COBALT_HUE_LO = 214.0
COBALT_HUE_HI = 242.0
COBALT_S_MIN = 0.62
COBALT_V_LO = 0.42
COBALT_V_HI = 0.75
COBALT_Y_MIN_FRAC = 0.38
COBALT_MAX_PCT = 1.25

CRUSHED_V_MAX = 0.04
CRUSHED_Y_TOP_FRAC = 0.05
CRUSHED_Y_BOT_FRAC = 0.92
CRUSHED_MAX_PCT = 1.5

MIN_FALSIFIER_SCORE = 8.0
MIN_VISION_QA_SCORE = 7.5
MAX_P1_COUNT = 0
REQUIRED_DOMAINS = ("trees", "scene")


def discover_canonical_frames(render_dir: Path, suite: str = "slice") -> list[Path]:
    frame_re, required_ids, _, _ = SUITE_SPECS[suite]
    by_id: dict[str, Path] = {}
    for entry in sorted(render_dir.iterdir()):
        if not entry.is_file():
            continue
        if DOWNSCALE_SUFFIX_RE.search(entry.name):
            continue
        match = frame_re.match(entry.name)
        if match:
            fid = match.group(1).upper()
            by_id.setdefault(fid, entry)
    return [by_id[fid] for fid in required_ids if fid in by_id]


def discover_color_targets(target: Path, suite: str = "slice") -> tuple[list[Path], str]:
    if target.is_file():
        return [target], "single-file"
    if not target.is_dir():
        raise FileNotFoundError(f"Path not found: {target}")
    _, _, canonical_mode, _ = SUITE_SPECS[suite]
    canonical = discover_canonical_frames(target, suite=suite)
    return canonical, canonical_mode


def compute_frames_sha256(frames: list[Path]) -> str:
    hasher = hashlib.sha256()
    for frame in frames:
        data = frame.read_bytes()
        hasher.update(frame.name.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(str(len(data)).encode("ascii"))
        hasher.update(b"\0")
        hasher.update(data)
    return hasher.hexdigest()


def analyze_frame_hsv(path: Path) -> dict[str, Any]:
    with Image.open(path) as raw:
        im = raw.convert("RGB")
        w0, h0 = im.size
        if w0 > 640:
            im = im.resize((640, max(1, int(round(h0 * 640 / w0)))), Image.Resampling.BILINEAR)
        w, h = im.size
        hsv_im = im.convert("HSV")
        y_sky = int(h * COBALT_Y_MIN_FRAC)
        y_top = int(h * CRUSHED_Y_TOP_FRAC)
        y_bot = max(y_top + 1, int(h * CRUSHED_Y_BOT_FRAC))

        h_neon_lo = int(round(NEON_HUE_LO * 255.0 / 360.0))
        h_neon_hi = int(round(NEON_HUE_HI * 255.0 / 360.0))
        s_neon_min = int(round(NEON_S_MIN * 255.0))
        v_neon_min = int(round(NEON_V_MIN * 255.0))

        h_cob_lo = int(round(COBALT_HUE_LO * 255.0 / 360.0))
        h_cob_hi = int(round(COBALT_HUE_HI * 255.0 / 360.0))
        s_cob_min = int(round(COBALT_S_MIN * 255.0))
        v_cob_lo = int(round(COBALT_V_LO * 255.0))
        v_cob_hi = int(round(COBALT_V_HI * 255.0))

        v_crush_max = int(round(CRUSHED_V_MAX * 255.0))

        if np is not None:
            arr = np.asarray(hsv_im, dtype=np.uint8)
            hh, ss, vv = arr[..., 0], arr[..., 1], arr[..., 2]
            neon_mask = (hh >= h_neon_lo) & (hh <= h_neon_hi) & (ss > s_neon_min) & (vv > v_neon_min)
            cob_h, cob_s, cob_v = hh[y_sky:, :], ss[y_sky:, :], vv[y_sky:, :]
            cob_mask = (
                (cob_h >= h_cob_lo)
                & (cob_h <= h_cob_hi)
                & (cob_s > s_cob_min)
                & (cob_v >= v_cob_lo)
                & (cob_v <= v_cob_hi)
            )
            crush_mask = vv[y_top:y_bot, :] < v_crush_max
            neon_pct = float(neon_mask.mean() * 100.0)
            cobalt_pct = float(cob_mask.mean() * 100.0)
            crushed_pct = float(crush_mask.mean() * 100.0)
        else:
            raw_bytes = hsv_im.tobytes()
            hs = raw_bytes[0::3]
            ss = raw_bytes[1::3]
            vs = raw_bytes[2::3]
            n_pix = w * h
            neon_cnt = 0
            cob_cnt = 0
            crush_cnt = 0
            sky_start = y_sky * w
            hud_start = y_top * w
            hud_end = y_bot * w

            for idx in range(n_pix):
                hv = hs[idx]
                sv = ss[idx]
                vv = vs[idx]
                if h_neon_lo <= hv <= h_neon_hi and sv > s_neon_min and vv > v_neon_min:
                    neon_cnt += 1
                if idx >= sky_start:
                    if h_cob_lo <= hv <= h_cob_hi and sv > s_cob_min and v_cob_lo <= vv <= v_cob_hi:
                        cob_cnt += 1
                if hud_start <= idx < hud_end and vv < v_crush_max:
                    crush_cnt += 1

            neon_pct = 100.0 * neon_cnt / max(1, n_pix)
            cobalt_pct = 100.0 * cob_cnt / max(1, (h - y_sky) * w)
            crushed_pct = 100.0 * crush_cnt / max(1, (y_bot - y_top) * w)

    failures: list[str] = []
    if neon_pct > NEON_MAX_PCT:
        failures.append(f"neon_foliage={neon_pct:.2f}%>{NEON_MAX_PCT:.2f}%")
    if cobalt_pct > COBALT_MAX_PCT:
        failures.append(f"cobalt_rock_shadow={cobalt_pct:.2f}%>{COBALT_MAX_PCT:.2f}%")
    if crushed_pct > CRUSHED_MAX_PCT:
        failures.append(f"crushed_black={crushed_pct:.2f}%>{CRUSHED_MAX_PCT:.2f}%")

    return {
        "file": path.name,
        "resolution": f"{w0}x{h0}",
        "neon_foliage_pct": round(neon_pct, 3),
        "cobalt_rock_shadow_pct": round(cobalt_pct, 3),
        "crushed_black_pct": round(crushed_pct, 3),
        "passed": len(failures) == 0,
        "failures": failures,
    }


def run_color_check(target: Path, suite: str = "slice") -> dict[str, Any]:
    frames, mode = discover_color_targets(target, suite=suite)
    _, required_ids, _, frame_range = SUITE_SPECS[suite]
    if mode != "single-file" and len(frames) != len(required_ids):
        found = [f.name for f in frames]
        return {
            "passed": False,
            "mode": mode,
            "target": str(target),
            "frame_count": len(frames),
            "failed_count": len(required_ids) - len(frames),
            "error": f"Expected {len(required_ids)} canonical {frame_range} frames, found {len(frames)}: {found}",
            "frames": [],
        }
    if not frames:
        return {
            "passed": False,
            "mode": mode,
            "target": str(target),
            "error": "No image files found",
            "frames": [],
        }
    results = [analyze_frame_hsv(frame) for frame in frames]
    failed = [r for r in results if not r["passed"]]
    return {
        "passed": len(failed) == 0,
        "mode": mode,
        "target": str(target),
        "frame_count": len(results),
        "failed_count": len(failed),
        "thresholds": {
            "neon_foliage_max_pct": NEON_MAX_PCT,
            "cobalt_rock_shadow_max_pct": COBALT_MAX_PCT,
            "crushed_black_max_pct": CRUSHED_MAX_PCT,
        },
        "frames": results,
    }


def write_stamp(args: argparse.Namespace) -> int:
    suite = getattr(args, "suite", "slice")
    _, required_ids, _, frame_range = SUITE_SPECS[suite]
    render_dir = Path(args.render_dir).resolve()
    frames = discover_canonical_frames(render_dir, suite=suite)
    if len(frames) != len(required_ids):
        found = [f.name for f in frames]
        print(
            f"[FAIL] Expected {len(required_ids)} canonical {frame_range} frames in {render_dir}, found {len(frames)}: {found}",
            file=sys.stderr,
        )
        return 1

    color_report = run_color_check(render_dir, suite=suite)
    frames_sha256 = compute_frames_sha256(frames)
    report_path = Path(args.report).resolve()
    if not report_path.is_file():
        print(f"[FAIL] Falsifier report file not found: {report_path}", file=sys.stderr)
        return 1

    stamp = {
        "schema_version": 1,
        "domain": args.domain,
        "verdict": args.verdict,
        "score": round(float(args.score), 3),
        "vision_qa_score": round(float(args.vision_qa_score), 3),
        "p1_count": int(args.p1),
        "report_path": str(report_path),
        "render_dir": str(render_dir),
        "frame_count": len(frames),
        "frames": [f.name for f in frames],
        "frames_sha256": frames_sha256,
        "color_check_passed": bool(color_report["passed"]),
        "written_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if suite != "slice":
        stamp["suite"] = suite

    out_path = Path(args.write_stamp)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")
    print(
        f"[STAMP] wrote {out_path} domain={stamp['domain']} verdict={stamp['verdict']} "
        f"score={stamp['score']:.2f} vision_qa={stamp['vision_qa_score']:.2f} "
        f"p1={stamp['p1_count']} sha256={frames_sha256[:16]}..."
    )
    return 0


def validate_stamp_file(
    stamp_path: Path,
    expected_domain: str,
    expected_sha256: str,
    expected_suite: str = "slice",
) -> tuple[bool, list[str], dict[str, Any] | None]:
    reasons: list[str] = []
    if not stamp_path.is_file():
        return False, [f"missing {expected_domain} stamp: {stamp_path}"], None
    try:
        data = json.loads(stamp_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, [f"unreadable {expected_domain} stamp {stamp_path}: {exc}"], None

    actual_suite = data.get("suite", "slice") if expected_suite == "slice" else data.get("suite")
    if actual_suite != expected_suite:
        reasons.append(f"{expected_domain} stamp suite mismatch: {data.get('suite')} (expected {expected_suite})")
    if data.get("domain") != expected_domain:
        reasons.append(f"{expected_domain} stamp domain mismatch: {data.get('domain')}")
    if data.get("frames_sha256") != expected_sha256:
        reasons.append(
            f"{expected_domain} stamp stale SHA256 (got {str(data.get('frames_sha256'))[:12]}, expected {expected_sha256[:12]})"
        )
    if data.get("verdict") != "PASS":
        reasons.append(f"{expected_domain} verdict={data.get('verdict')} (must be PASS)")
    score = float(data.get("score", -1.0))
    if score < MIN_FALSIFIER_SCORE:
        reasons.append(f"{expected_domain} score={score:.2f} < {MIN_FALSIFIER_SCORE:.2f}")
    vqa = float(data.get("vision_qa_score", -1.0))
    if vqa < MIN_VISION_QA_SCORE:
        reasons.append(f"{expected_domain} vision_qa_score={vqa:.2f} < {MIN_VISION_QA_SCORE:.2f}")
    p1 = int(data.get("p1_count", 999))
    if p1 > MAX_P1_COUNT:
        reasons.append(f"{expected_domain} p1_count={p1} > {MAX_P1_COUNT}")
    if data.get("color_check_passed") is not True:
        reasons.append(f"{expected_domain} color_check_passed={data.get('color_check_passed')!r} (must be True)")
    report_path = data.get("report_path")
    if not report_path or not Path(report_path).is_file():
        reasons.append(f"{expected_domain} report missing: {report_path}")

    return len(reasons) == 0, reasons, data


def run_full_gate(args: argparse.Namespace) -> int:
    suite = getattr(args, "suite", "slice")
    _, required_ids, _, frame_range = SUITE_SPECS[suite]
    render_dir = Path(args.full_gate).resolve()
    frames = discover_canonical_frames(render_dir, suite=suite)
    if len(frames) != len(required_ids):
        print(
            f"[FULL-GATE FAIL] Expected {len(required_ids)} canonical {frame_range} frames in {render_dir}, found {len(frames)}",
            file=sys.stderr,
        )
        return 1

    color_report = run_color_check(render_dir, suite=suite)
    current_sha = compute_frames_sha256(frames)
    stamp_paths = {
        "trees": Path(args.trees_stamp) if args.trees_stamp else render_dir / "falsifier_stamp_trees.json",
        "scene": Path(args.scene_stamp) if args.scene_stamp else render_dir / "falsifier_stamp_scene.json",
    }

    errors: list[str] = []
    if not color_report["passed"]:
        failed_names = [f["file"] for f in color_report["frames"] if not f["passed"]]
        errors.append(f"color-check FAILED on {len(failed_names)} frame(s): {', '.join(failed_names)}")

    stamps_summary: dict[str, Any] = {}
    for domain in REQUIRED_DOMAINS:
        ok, reasons, data = validate_stamp_file(stamp_paths[domain], domain, current_sha, expected_suite=suite)
        stamps_summary[domain] = {"passed": ok, "path": str(stamp_paths[domain]), "reasons": reasons, "stamp": data}
        errors.extend(reasons)

    overall_pass = len(errors) == 0
    payload = {
        "passed": overall_pass,
        "render_dir": str(render_dir),
        "frames_sha256": current_sha,
        "color_check": color_report,
        "stamps": stamps_summary,
        "errors": errors,
    }
    if suite != "slice":
        payload["suite"] = suite
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print_color_report(color_report)
        print(f"frames_sha256={current_sha}")
        for domain in REQUIRED_DOMAINS:
            st = stamps_summary[domain]
            tag = "PASS" if st["passed"] else "FAIL"
            print(f"stamp[{domain}]={tag} ({st['path']})")
            for reason in st["reasons"]:
                print(f"  - {reason}")
        print(f"[FULL-GATE {'PASS' if overall_pass else 'FAIL'}]")
    return 0 if overall_pass else 1


def print_color_report(report: dict[str, Any]) -> None:
    print(
        f"[COLOR-CHECK] mode={report['mode']} frames={report.get('frame_count', 0)} "
        f"target={report['target']}"
    )
    if "error" in report:
        print(f"  ERROR: {report['error']}")
        return
    for row in report["frames"]:
        status = "PASS" if row["passed"] else "FAIL"
        detail = f"  [{', '.join(row['failures'])}]" if row["failures"] else ""
        print(
            f"  {status:4s} {row['file']:44s} "
            f"neon={row['neon_foliage_pct']:5.2f}% "
            f"cobalt={row['cobalt_rock_shadow_pct']:5.2f}% "
            f"crush={row['crushed_black_pct']:5.2f}%{detail}"
        )
    verdict = "PASS" if report["passed"] else f"FAIL ({report['failed_count']} frame(s) exceeded limits)"
    print(f"[COLOR-CHECK VERDICT] {verdict}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Atlas World 3D Town Visual & Color Falsifier Pre-Delivery Gate"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--color-check", metavar="RENDER_DIR", help="Run fast deterministic HSV/luminance check")
    mode.add_argument("--write-stamp", metavar="STAMP_JSON", help="Write SHA256-bound falsifier stamp")
    mode.add_argument("--full-gate", metavar="RENDER_DIR", help="Enforce color-check + dual SHA256 stamps")

    parser.add_argument(
        "--suite",
        choices=("slice", "town"),
        default="slice",
        help="Canonical frame suite (slice: F01..F09, town: T01..T12)",
    )
    parser.add_argument("--render-dir", help="Render directory containing canonical frames for --write-stamp")
    parser.add_argument("--domain", choices=REQUIRED_DOMAINS, help="Falsifier domain for --write-stamp")
    parser.add_argument("--verdict", choices=("PASS", "FAIL"), help="Falsifier verdict for --write-stamp")
    parser.add_argument("--score", type=float, help="Falsifier visual score (0..10) for --write-stamp")
    parser.add_argument("--p1", type=int, help="Count of P1 visual/structural defects for --write-stamp")
    parser.add_argument("--vision-qa-score", type=float, help="atlas-3d:vision_qa score (0..10)")
    parser.add_argument("--report", help="Path to falsifier markdown report for --write-stamp")
    parser.add_argument("--trees-stamp", help="Optional override path for trees stamp in --full-gate")
    parser.add_argument("--scene-stamp", help="Optional override path for scene stamp in --full-gate")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.color_check:
        report = run_color_check(Path(args.color_check), suite=args.suite)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print_color_report(report)
        return 0 if report["passed"] else 1

    if args.write_stamp:
        required = ("render_dir", "domain", "verdict", "score", "p1", "vision_qa_score", "report")
        missing = [k for k in required if getattr(args, k) is None]
        if missing:
            parser.error(f"--write-stamp requires: {', '.join('--' + m.replace('_', '-') for m in missing)}")
        return write_stamp(args)

    return run_full_gate(args)


if __name__ == "__main__":
    raise SystemExit(main())
