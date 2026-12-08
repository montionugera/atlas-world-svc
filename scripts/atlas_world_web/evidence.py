"""F-314: the one hard-evidence block every Game DB path carries.

status: verified = every file is on disk and every check passed; authored_unverified = the files are
on disk but no check could pass; missing = a declared file is gone. A check's verdict is computed
from hashes here (never a stored "PASS" string).
"""
from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
_HASHES: dict[str, tuple[int, int, str]] = {}
_COMMIT: list[str | None] = []


def is_repo_path(rel: str) -> bool:
    """Repo-relative POSIX, inside the repo, never the derived DB."""
    if not isinstance(rel, str) or not rel or "\\" in rel or rel.startswith("/"):
        return False
    parts = PurePosixPath(rel).parts
    return ".." not in parts and parts[0] != "build"


def sha256_file(path: Path) -> str | None:
    """Hash once per (mtime_ns, size), so a request re-stats instead of re-reading."""
    try:
        st = path.stat()
    except OSError:
        return None
    if not path.is_file():
        return None
    key = str(path)
    hit = _HASHES.get(key)
    if hit and hit[:2] == (st.st_mtime_ns, st.st_size):
        return hit[2]
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    _HASHES[key] = (st.st_mtime_ns, st.st_size, h.hexdigest())
    return h.hexdigest()


def file_row(rel: str, root: Path = ROOT) -> tuple[str, str, int, int] | None:
    """(path, sha256, size_bytes, mtime_ns) for the evidence_files table, or None when absent."""
    p = root / rel
    sha = sha256_file(p)
    if sha is None:
        return None
    st = p.stat()
    return rel, sha, st.st_size, st.st_mtime_ns


def commit_sha() -> str | None:
    if not _COMMIT:
        env = os.environ.get("ATLAS_BUILD_SHA") or os.environ.get("ATLAS_COMMIT")
        if env:
            _COMMIT.append(env[:9])
        else:
            try:
                out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                     capture_output=True, text=True, timeout=5)
                _COMMIT.append((out.stdout.strip() or None) if out.returncode == 0 else None)
            except (OSError, subprocess.SubprocessError):
                _COMMIT.append(None)
    return _COMMIT[0]


def block(canonical: str, artifacts, generator: str, checks, root: Path = ROOT) -> dict:
    """artifacts: (role, path); checks: (kind, ref, passed). A check passes only when its ref is on disk."""
    arts = [{"role": role, "path": p, "sha256": sha256_file(root / p) if is_repo_path(p) else None}
            for role, p in artifacts if p]
    refs = [{"kind": kind, "ref": ref,
             "verdict": "PASS" if passed and is_repo_path(ref) and (root / ref).exists() else "PENDING"}
            for kind, ref, passed in checks]
    sha = sha256_file(root / canonical) if is_repo_path(canonical) else None
    if sha is None or any(a["sha256"] is None for a in arts):
        status = "missing"
    elif refs and all(r["verdict"] == "PASS" for r in refs):
        status = "verified"
    else:
        status = "authored_unverified"
    return {"status": status, "canonical_path": canonical, "sha256": sha, "artifacts": arts,
            "generator": generator, "verification_refs": refs, "commit_sha": commit_sha()}


def registry_entry(rel: str, root: Path = ROOT) -> dict | None:
    sha = sha256_file(root / rel) if is_repo_path(rel) else None
    return {"sha256": sha, "size_bytes": (root / rel).stat().st_size} if sha else None


CATALOG_GATE = "scripts/build_catalog_db.py"


def record_block(source_file: str, indexed_sha: str | None, kind: str, root: Path = ROOT) -> dict:
    """A catalog row is verified when the file it was indexed from still has the hash recorded at build time."""
    role = "asset_3d" if kind == "asset_3d" else "studio_record"
    live = sha256_file(root / source_file) if is_repo_path(source_file) else None
    return block(source_file, [(role, source_file)], CATALOG_GATE,
                 [("gate", CATALOG_GATE, bool(indexed_sha) and live == indexed_sha)], root)
