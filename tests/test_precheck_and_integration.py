"""F-429 (#583): Gate 1 fail-closed routing + master-map wiring, Gate 2 sibling-forge consumer check."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PRECHECK = REPO_ROOT / "scripts" / "precheck.sh"
INTEGRATION = REPO_ROOT / "scripts" / "integration.sh"
OLD_SHA = "a" * 64

FAKE_SYNC = """#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
const { values } = parseArgs({ options: { source: { type: "string" }, ref: { type: "string" } } });
const show = (p) => execFileSync("git", ["-C", values.source, "show", `${values.ref}:${p}`]);
const bundle = JSON.parse(show("contracts/bundle-sha256.json"));
mkdirSync("contracts-lock/content/mapkit", { recursive: true });
writeFileSync("contracts-lock/content/mapkit/socket-types.json", show("content/mapkit/socket-types.json"));
writeFileSync("contracts.lock.json", JSON.stringify({ bundleSha256: bundle.bundleSha256 }));
"""

FAKE_PRECHECK = """#!/usr/bin/env bash
[ "$1" = "--no-install" ] || { echo "expected --no-install"; exit 9; }
printf '%s\\n' "$ATLAS_WORLD_SVC_ROOT" >> "$FAKE_SVC_ROOT_LOG"
grep -q '"broken": true' contracts-lock/content/mapkit/socket-types.json && { echo "consumer: socket-types contract broken"; exit 1; }
echo "consumer: contract ok"
"""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()


def _commit_all(cwd: Path, msg: str) -> None:
    _git(cwd, "add", "-A")
    _git(cwd, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", msg)


def _write(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)


def _bundle(sha: str) -> str:
    return json.dumps({"bundleSha256": sha, "files": {}})


def _make_forge(root: Path, lock_sha: str) -> Path:
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    _write(root / "contracts.lock.json", json.dumps({"bundleSha256": lock_sha}))
    _write(root / "scripts" / "sync-contracts.mjs", FAKE_SYNC)
    _write(root / "scripts" / "precheck.sh", FAKE_PRECHECK, 0o755)
    _commit_all(root, "forge")
    _publish(root)
    return root


def _publish(forge: Path) -> None:
    """Push to a bare origin so the gate's own `git fetch origin main` sees it."""
    bare = forge.parent / f"{forge.name}.origin.git"
    if not bare.exists():
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        _git(forge, "remote", "add", "origin", str(bare))
    _git(forge, "push", "-q", "origin", "main")


def _make_layout(tmp: Path, *, candidate_sha: str, broken: bool, forges: bool = True) -> tuple[Path, Path]:
    """repos/atlas-world-svc (primary) + its .claude/worktrees/_release candidate, forges as siblings."""
    repos = tmp / "repos"
    main = repos / "atlas-world-svc"
    main.mkdir(parents=True)
    _git(main, "init", "-q", "-b", "main")
    _write(main / "scripts" / "integration.sh", INTEGRATION.read_text(encoding="utf-8"), 0o755)
    _write(main / "contracts" / "bundle-sha256.json", _bundle(OLD_SHA))
    _write(main / "content" / "mapkit" / "socket-types.json", json.dumps({"broken": False}))
    _commit_all(main, "base")
    release = main / ".claude" / "worktrees" / "_release"
    _git(main, "worktree", "add", "-q", "-b", "release/9.9", str(release))
    # The committed changed-contract fixture: a new bundle hash, and optionally a contract the consumer rejects.
    _write(release / "contracts" / "bundle-sha256.json", _bundle(candidate_sha))
    _write(release / "content" / "mapkit" / "socket-types.json", json.dumps({"broken": broken}))
    _commit_all(release, "changed contract")
    if forges:
        _make_forge(repos / "atlas-map-forge", OLD_SHA)
        _make_forge(repos / "atlas-character-forge", candidate_sha)
    return repos, release


def _gate2(release: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "ATLAS_WORLD_SVC_ROOT"}
    env["FAKE_SVC_ROOT_LOG"] = str(release.parents[3] / "svc-root.log")
    return subprocess.run(
        ["bash", str(release / "scripts" / "integration.sh"), "--consumer-only"],
        cwd=release, capture_output=True, text=True, env=env, timeout=120, check=False,
    )


def test_gate2_from_release_depth_fails_on_broken_consumer_contract(tmp_path: Path) -> None:
    repos, release = _make_layout(tmp_path, candidate_sha="b" * 64, broken=True)
    r = _gate2(release)
    out = r.stdout + r.stderr
    assert r.returncode == 1, out
    assert "atlas-character-forge: origin/main contracts.lock.json bundleSha256 bbbbbbbb == svc bbbbbbbb" in out
    assert "atlas-map-forge: lock aaaaaaaa != svc bbbbbbbb" in out
    assert "consumer: socket-types contract broken" in out
    assert "❌ atlas-map-forge rejects this contract bundle" in out
    assert "contracts: consumer compatibility (map-forge + char-forge) — FAIL" in out
    logged = (repos / "svc-root.log").read_text(encoding="utf-8").split()
    assert [Path(p).resolve() for p in logged] == [release.resolve()]
    assert len(_git(repos / "atlas-map-forge", "worktree", "list").splitlines()) == 1, "temp worktree not cleaned"


def test_gate2_passes_when_every_consumer_accepts_the_changed_contract(tmp_path: Path) -> None:
    repos, release = _make_layout(tmp_path, candidate_sha="c" * 64, broken=False)
    _write(repos / "atlas-character-forge" / "contracts.lock.json", json.dumps({"bundleSha256": OLD_SHA}))
    _commit_all(repos / "atlas-character-forge", "old lock")
    _publish(repos / "atlas-character-forge")
    r = _gate2(release)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert out.count("consumer: contract ok") == 2
    assert "contracts: consumer compatibility (map-forge + char-forge) — PASS" in out


def test_gate2_missing_forge_fails_and_never_reads_release_parent(tmp_path: Path) -> None:
    _, release = _make_layout(tmp_path, candidate_sha="b" * 64, broken=False, forges=False)
    # Decoys at $REPO_ROOT/.. (.claude/worktrees): resolving there would wrongly pass.
    _make_forge(release.parent / "atlas-map-forge", "b" * 64)
    _make_forge(release.parent / "atlas-character-forge", "b" * 64)
    r = _gate2(release)
    out = r.stdout + r.stderr
    assert r.returncode == 1, out
    assert re.search(r"❌ atlas-map-forge: no checkout at .*/repos/atlas-map-forge$", out, re.M), out
    assert re.search(r"❌ atlas-character-forge: no checkout at .*/repos/atlas-character-forge$", out, re.M), out


def test_integration_resolves_forges_from_primary_checkout_only() -> None:
    text = INTEGRATION.read_text(encoding="utf-8")
    assert 'siblings="$(dirname "$MAIN_ROOT")"' in text
    assert "$REPO_ROOT/.." not in text
    assert 'run_section "contracts: consumer compatibility (map-forge + char-forge)" consumer_compat' in text


def _sub_gates(paths: list[str]) -> dict[str, str]:
    r = subprocess.run(
        ["bash", str(PRECHECK), "--print-sub-gates"], input="\n".join(paths) + "\n",
        capture_output=True, text=True, env={**os.environ, "PRECHECK_FULL": "0"}, timeout=20, check=True,
    )
    return dict(line.split("=") for line in r.stdout.split())


@pytest.mark.parametrize(
    "paths, want",
    [
        (["foo/bar.xyz"], ("YES", "YES", "YES")),
        ([".gitignore"], ("YES", "YES", "YES")),
        (["docs/a.md", ".claude/x.json"], ("NO", "NO", "NO")),
        (["art-source/LICENSES.md"], ("YES", "NO", "NO")),
        (["game-client/studio-cache/a.md"], ("YES", "NO", "NO")),
    ],
)
def test_precheck_sub_gates_fail_closed(paths: list[str], want: tuple[str, str, str]) -> None:
    got = _sub_gates(paths)
    assert (got["manifest_hygiene_gate"], got["godot_char_env_probes"], got["town_v3_slice_gate"]) == want


def test_precheck_gitignore_is_not_docs_fastpath() -> None:
    r = subprocess.run(
        ["bash", str(PRECHECK), "--print-docs-fastpath-selector"], input=".gitignore\n",
        capture_output=True, text=True, timeout=20, check=True,
    )
    assert r.stdout.strip() == "FULL"


def test_precheck_emits_gate_skip_and_wires_master_map() -> None:
    text = PRECHECK.read_text(encoding="utf-8")
    assert 'echo "[gate-skip] $name ${SKIP_REASON:-no reason given}"' in text
    assert 'SKIP_REASON="explorer Chrome probes: no Chrome found locally (set CHROME_BIN)"' in text
    assert text.count('echo "[gate-skip]') == 1, "only run_section prints [gate-skip]"
    body = re.search(r"^studio_hierarchy\(\) \{.*?^\}", text, re.S | re.M)
    assert body, "studio_hierarchy not found"
    assert "scripts/master_map/validate_master_map.py" in body.group(0)
    assert "continent-01-hearthbloom-basin.master-map.json" in body.group(0)
    assert '--stage draft --repo-root "$REPO_ROOT" --topology' in body.group(0)


def test_gate2_reads_lock_from_origin_main_not_the_working_tree(tmp_path: Path) -> None:
    repos, release = _make_layout(tmp_path, candidate_sha="b" * 64, broken=True)
    # A locally synced, unpushed lock must not let the broken consumer through.
    _write(repos / "atlas-map-forge" / "contracts.lock.json", json.dumps({"bundleSha256": "b" * 64}))
    r = _gate2(release)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "❌ atlas-map-forge rejects this contract bundle" in r.stdout


def test_gate2_null_bundle_sha_fails(tmp_path: Path) -> None:
    repos, release = _make_layout(tmp_path, candidate_sha="b" * 64, broken=False)
    _write(repos / "atlas-character-forge" / "contracts.lock.json", json.dumps({"bundleSha256": None}))
    _commit_all(repos / "atlas-character-forge", "null lock")
    _publish(repos / "atlas-character-forge")
    r = _gate2(release)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "❌ atlas-character-forge: origin/main contracts.lock.json has no 64-hex bundleSha256" in r.stdout


def test_precheck_studio_cache_md_is_not_docs_fastpath() -> None:
    r = subprocess.run(
        ["bash", str(PRECHECK), "--print-docs-fastpath-selector"], input="game-client/studio-cache/notes.md\n",
        capture_output=True, text=True, timeout=20, check=True,
    )
    assert r.stdout.strip() == "FULL"
