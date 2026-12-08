---
title: "Restore npc:maro_folk_girl manifest sha256 to reviewed 44d527b7 (1.35 regression)"
id: F-338
status: refined
from_idea: I-424
---

# Restore npc:maro_folk_girl manifest sha256 to reviewed 44d527b7 (1.35 regression)

## Problem

`game-client/assets/manifest.json` pins `npc:maro_folk_girl` to the stale `ea2829d7…` bytes. Release 1.34 (`cf212009`, PR #49) moved it to `44d527b739a0a3ebf81b9da31473092e7e67939227dc79d1776927c6703aaf2c`; release 1.35 (`faf495bd`) reverted only the manifest entry, leaving `art-source/LICENSES.md:719` and Asset Studio asset `01a1bc6e-5925-7f2d-a09d-10398f9abf67` (tag `reviewed:v1`, never modified since 2026-11-08) on `44d527b7…`. Warm caches hid it; a cold-cache `psrw epic verify E-014` fails.

## Why now

E-014 epic verification fails on a cold cache until the manifest matches Asset Studio.

## Sketch

Change exactly two lines in `game-client/assets/manifest.json` (`scene` and `pull.sha256` of `npc:maro_folk_girl`) back to the 1.34 values. Asset Studio is read-only for this fix; no other file changes.

## Acceptance criteria

- [ ] `npc:maro_folk_girl.scene` is `res://studio-cache/44d527b739a0a3ebf81b9da31473092e7e67939227dc79d1776927c6703aaf2c.glb` and `pull.sha256` is `44d527b739a0a3ebf81b9da31473092e7e67939227dc79d1776927c6703aaf2c`; the diff is those 2 lines only.
- [ ] Cold-cache `studio-pull.mjs` pulls and hashes `44d527b7…` with 0 errors.
- [ ] `check_asset_manifest.mjs` reports 0 failures; `validate.mjs --manifest game-client/assets/manifest.json` reports 0 FAIL.
- [ ] `scripts/epic-check.sh E-014` exits 0 with VERDICT PASS.
- [ ] `validate_org.py check-diff --org .claude/team-org.json --lane godot-client --base release/1.38` reports 1 file within scope.
- [ ] Gate 1 `./scripts/precheck.sh --no-install` exits 0.
