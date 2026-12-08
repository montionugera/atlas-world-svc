---
title: "E-014 Slice 3 pilot keys: studio-private pull-only LICENSES.md provenance rows"
id: F-334
status: refined
from_idea: I-420
---

# E-014 Slice 3 pilot keys: studio-private pull-only LICENSES.md provenance rows

## Problem

`atelier/asset-forge/validate.mjs --manifest` always applies the license-ledger rule
(`licenseLedgerHasEntry`). The 7 frozen E-014 Slice 3 pilot keys (`npc:vivi_h1`,
`mob:hobgoblin_h3`, `mob:frost_wolf_{mvp,raid,elite,normal,minion}`) have no row in
`art-source/LICENSES.md`, so Wave 1's pull-only manifest entries would fail the check.

## Why now

E-014 Slice 3 Wave 1 (Godot client lane) adds these keys to `game-client/assets/manifest.json`.
The integrator lane owns `art-source/LICENSES.md` and must land the rows first (Prep C).

## Sketch

Append 7 rows to `art-source/LICENSES.md` in the F-174/F-319 pull-only format:
`studio-cache/<name>.glb (pull-only, not in repo) | studio | <provenance> | studio-private | owner | 2026-12-05 | pull-only — `<key>`, bytes fetched by sha256 <full sha> (F-174, F-319, E-014)`.
SHA-256s are the frozen pilot bytes (verified with `shasum -a 256` against `/tmp/e014_slice3`).
Only `art-source/LICENSES.md` changes.

## Acceptance criteria

- [ ] `licenseLedgerHasEntry('art-source/LICENSES.md', key)` returns true for all 7 keys.
- [ ] Each row carries the full pinned SHA-256 of its GLB and `studio-private` licence.
- [ ] `git diff --name-only release/1.38..HEAD` (excluding psrw catalog bookkeeping) lists only `art-source/LICENSES.md`.
- [ ] `./scripts/precheck.sh --no-install` exits 0 with `PSRW_GATE_SLOTS` and `PRECHECK_FULL` unset.
