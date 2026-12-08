---
title: "Gate 1: >5 MB non-LFS binary guard + shared cargo target"
id: F-316
status: refined
from_idea: I-401
---

# Gate 1: >5 MB non-LFS binary guard + shared cargo target

## Problem

- Nothing stops a raw multi-MB binary from being committed outside Git LFS. `.git` is 11 GB (8.9 GiB packs); every raw blob lives in history forever and cannot be removed without a rewrite.
- Two raw blobs above 5 MB already ship on `release/1.38`: `content/studio/maps/step5/three-continents-step5.png` (6.64 MB) and `three-continents-step5-canvas.png` (6.60 MB).
- `scripts/epic-check.sh` hard-codes an absolute cargo target path; `scripts/precheck.sh` defaults each worktree to its own `server-rs/target`, which can grow to several GB per worktree.

## Why now

Platform review (`#platform` seq 594, PASS WITH REFINEMENTS): disk/binary hygiene guardrails, sparse-checkout dropped.

## Sketch

- `scripts/lint_file_size.py --binary-guard`: read every index entry's blob size (`git ls-files -s` + `git cat-file --batch-check`). An LFS pointer blob is ~130 bytes, so any blob above 5 MiB is a raw binary, whether or not `.gitattributes` says `filter=lfs`. Fail with path, size in MB and the fix (`git lfs track` / `git add --renormalize`, or Asset Studio `studio-cache`). A frozen legacy allowlist (path → byte ceiling) covers the two step5 PNGs; history is never rewritten.
- Gate 1 runs the guard always (never skipped by the changed-path selector).
- `scripts/lib/cargo-target-dir.sh`: one resolver for the cargo target. Order: `CARGO_TARGET_DIR`, then `ATLAS_CARGO_TARGET_DIR`, then `<primary checkout>/server-rs/target-agy`, shared by the main checkout and every worktree. `precheck.sh` and `epic-check.sh` both use it. Precheck holds an exclusive `flock` on the shared target around the dep-info scrub + cargo run so concurrent worktrees never scrub a live build.
- Godot: `game-client/.godot` stays per worktree (import cache, concurrent imports would race); `game-client/builds/` is manual iOS export output nothing in Gate 1 reads, documented as safe to delete.

## Acceptance criteria

- [ ] A tracked raw blob > 5 MiB fails `lint_file_size.py --binary-guard` with exit 1 and a message naming the path, size in MB and the LFS fix.
- [ ] A > 5 MiB working-tree file whose index blob is an LFS pointer passes.
- [ ] A ≤ 5 MiB file passes; an allowlisted legacy blob passes, and fails once it grows past its ceiling.
- [ ] The cargo-target resolver returns `<main>/server-rs/target-agy` from the main checkout and from a `.claude/worktrees/F-*` worktree; `CARGO_TARGET_DIR` / `ATLAS_CARGO_TARGET_DIR` override it.
- [ ] New tests run in < 2 s and are wired into Gate 1; full `scripts/precheck.sh` passes.
