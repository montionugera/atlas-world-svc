#!/usr/bin/env python3
"""Lint rule enforcing modular file-size budgets for the Atlas World Studio Web Observatory.

Prevents `scripts/catalog_explorer_web.py` or any modular slice under
`scripts/atlas_world_web/` from growing back into a monolithic 30,000-line file.

Also guards git: no index blob above 5 MiB unless it is a frozen legacy entry.
An LFS pointer blob is ~130 bytes, so any bigger blob is a raw binary that
bypassed LFS, whatever .gitattributes says.

Usage:
  python3 scripts/lint_file_size.py
  python3 scripts/lint_file_size.py --binary-guard [--repo <path>] [--range <base>..HEAD]
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

# Maximum allowed lines per file in the Studio Web Observatory
MAX_ENTRY_PYTHON_LINES = 2500
MAX_MODULAR_SLICE_LINES = 5000

MAX_RAW_BLOB_BYTES = 5 * 1024 * 1024

# Committed raw before the guard existed (F-316), pinned by blob sha so a
# regenerated copy fails. History is never rewritten to drop them.
# Do not add entries: track new big files in LFS or Asset Studio studio-cache.
LEGACY_RAW_BLOBS: dict[str, str] = {
    "bfea3517dd9a4700b3db55e978a3d2cf599b29b6": "content/studio/maps/step5/three-continents-step5.png",
    "9ffba556ded815592ccbe15cea326e684e389fd7": "content/studio/maps/step5/three-continents-step5-canvas.png",
}

REQUIRED_FRONTEND_MODULES: tuple[str, ...] = (
    "01_shell_and_styles.html",
    "02_state_and_composable_layers.js",
    "03_engines_ol_and_3d.js",
    "04_studio_overlay_bars_a.js",
    "05_studio_overlay_bars_b.js",
    "06_world_and_submap_atlas.js",
    "07_studio_perspectives_views.js",
    "08_catalog_and_3d_modal_views.js",
)


def check_file_size_budgets(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Check all Studio Web files against modular line-count ceilings."""
    violations: list[str] = []
    checked_files: list[dict[str, Any]] = []

    # 1. Entry script budget (must stay modular, never re-inline 30k lines)
    entry_py = repo_root / "scripts" / "catalog_explorer_web.py"
    if not entry_py.is_file():
        violations.append("Missing entry script: scripts/catalog_explorer_web.py")
    else:
        line_count = len(entry_py.read_text(encoding="utf-8").splitlines())
        checked_files.append(
            {
                "file": "scripts/catalog_explorer_web.py",
                "lines": line_count,
                "max_lines": MAX_ENTRY_PYTHON_LINES,
                "ok": line_count <= MAX_ENTRY_PYTHON_LINES,
            }
        )
        if line_count > MAX_ENTRY_PYTHON_LINES:
            violations.append(
                f"scripts/catalog_explorer_web.py has {line_count} lines "
                f"(exceeds max budget of {MAX_ENTRY_PYTHON_LINES} lines; keep frontend code in scripts/atlas_world_web/frontend/)"
            )

    # 2. All Python & Frontend modules under scripts/atlas_world_web/
    web_pkg_dir = repo_root / "scripts" / "atlas_world_web"
    frontend_dir = web_pkg_dir / "frontend"
    for req_mod in REQUIRED_FRONTEND_MODULES:
        mod_path = frontend_dir / req_mod
        if not mod_path.is_file():
            violations.append(f"Missing required modular frontend file: scripts/atlas_world_web/frontend/{req_mod}")

    if web_pkg_dir.is_dir():
        for path in sorted(web_pkg_dir.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix not in {".py", ".js", ".html", ".css"}:
                continue
            rel = path.relative_to(repo_root).as_posix()
            line_count = len(path.read_text(encoding="utf-8").splitlines())
            checked_files.append(
                {
                    "file": rel,
                    "lines": line_count,
                    "max_lines": MAX_MODULAR_SLICE_LINES,
                    "ok": 0 < line_count <= MAX_MODULAR_SLICE_LINES,
                }
            )
            if line_count == 0:
                violations.append(f"{rel} is empty (0 lines)")
            elif line_count > MAX_MODULAR_SLICE_LINES:
                violations.append(
                    f"{rel} has {line_count} lines "
                    f"(exceeds max modular file budget of {MAX_MODULAR_SLICE_LINES} lines; split into smaller modules)"
                )

    return {
        "ok": len(violations) == 0,
        "max_entry_python_lines": MAX_ENTRY_PYTHON_LINES,
        "max_modular_slice_lines": MAX_MODULAR_SLICE_LINES,
        "checked_count": len(checked_files),
        "checked_files": checked_files,
        "violations": violations,
    }


def _git(repo_root: Path, *args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args], input=stdin, capture_output=True, check=True
    ).stdout


def _index_blobs(repo_root: Path) -> list[tuple[str, str]]:
    blobs = []
    for record in _git(repo_root, "ls-files", "-s", "-z").split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        mode, sha, _stage = meta.split()
        if mode != b"160000":
            blobs.append((sha.decode(), path.decode("utf-8", "surrogateescape")))
    return blobs


def _range_objects(repo_root: Path, revs: str) -> list[tuple[str, str]]:
    """Every object in revs (e.g. base..HEAD), so a big blob added then removed still counts."""
    objects = []
    for line in _git(repo_root, "rev-list", "--objects", revs).decode("utf-8", "surrogateescape").splitlines():
        sha, _, path = line.partition(" ")
        objects.append((sha, path))
    return objects


def check_raw_blobs(repo_root: Path = REPO_ROOT, revs: str | None = None) -> list[str]:
    """Return one violation per blob above MAX_RAW_BLOB_BYTES in the index or in revs."""
    entries = dict(_index_blobs(repo_root))
    if revs:
        for sha, path in _range_objects(repo_root, revs):
            entries.setdefault(sha, path)
    if not entries:
        return []
    shas = list(entries)
    info = _git(
        repo_root,
        "cat-file",
        "--batch-check=%(objecttype) %(objectsize)",
        stdin="".join(f"{sha}\n" for sha in shas).encode(),
    )
    violations = []
    for sha, line in zip(shas, info.decode().splitlines(), strict=True):
        kind, size_text = line.split()
        size = int(size_text)
        if kind != "blob" or size <= MAX_RAW_BLOB_BYTES or sha in LEGACY_RAW_BLOBS:
            continue
        path = entries[sha]
        lfs = _git(repo_root, "check-attr", "filter", "--", path).decode().strip().endswith(": lfs")
        fix = (
            "it matches filter=lfs in .gitattributes but was committed raw: run `git lfs install`, then `git add --renormalize -- <path>`"
            if lfs
            else "track it with `git lfs track '<pattern>'` (commit .gitattributes, then `git add --renormalize -- <path>`), or keep it out of git in Asset Studio (game-client/studio-cache)"
        )
        violations.append(
            f"{path} ({sha[:10]}) is a {size / 1048576:.2f} MB raw blob (limit {MAX_RAW_BLOB_BYTES // 1048576} MB non-LFS): {fix}; "
            "a later commit that removes it is not enough: drop it from this branch's history before shipping"
        )
    return violations


def binary_guard_main(argv: list[str]) -> int:
    repo_root = Path(argv[argv.index("--repo") + 1]) if "--repo" in argv else REPO_ROOT
    revs = argv[argv.index("--range") + 1] if "--range" in argv else None
    violations = check_raw_blobs(repo_root, revs)
    for v in violations:
        print(f"❌ RAW BINARY BLOB: {v}", file=sys.stderr)
    if violations:
        return 1
    scope = f"index + {revs}" if revs else "index only"
    print(
        f"✅ Binary guard passed ({scope}; no non-LFS blob above {MAX_RAW_BLOB_BYTES // 1048576} MB; "
        f"{len(LEGACY_RAW_BLOBS)} frozen legacy blobs)."
    )
    return 0


def main() -> int:
    if "--binary-guard" in sys.argv:
        return binary_guard_main(sys.argv)
    report = check_file_size_budgets()
    print(json.dumps(report, indent=2))
    if not report["ok"]:
        for v in report["violations"]:
            print(f"❌ FILE SIZE LINT VIOLATION: {v}", file=sys.stderr)
        return 1
    print(
        f"✅ File-size lint passed ({report['checked_count']} modular files checked; "
        f"entry <= {MAX_ENTRY_PYTHON_LINES} lines, slices <= {MAX_MODULAR_SLICE_LINES} lines)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
