---
title: "Clover South Gate Wave 2C-2 Slice 1: LICENSES.md provenance rows for 4 Hearthbloom landmark GLBs"
id: F-364
status: refined
from_idea: I-451
---

# Clover South Gate Wave 2C-2 Slice 1: LICENSES.md provenance rows for 4 Hearthbloom landmark GLBs

## Problem

Wave 2C-2 Phase A produced 4 bespoke Hearthbloom landmark GLBs on the local Hunyuan3D-2.1 worker ($0) and uploaded them to Asset Studio (HTTP 201, receipts in `OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave2c2-landmarks/upload-results.json`). `art-source/LICENSES.md:4` requires a provenance row at intake, before any manifest entry or map uses the asset. No row exists yet.

## Why now

Slice 2 (`game-client/assets/manifest.json` pull-only entries) and Slice 3 (`content/maps/clover-south-gate.json`) are blocked on intake-first provenance. Brief: `wave2c2-landmarks-and-lookdev-brief.md` §4 Slice 1.

## Sketch

Integrator lane only (`.claude/team-org.json` integrator owns `art-source/LICENSES.md`). Append 4 rows in the exact F-319 format (Hunyuan3D-2.1 studio-private pull-only rows):

| Key | Asset Studio ID | SHA-256 |
|---|---|---|
| `env:hearthbloom-toll-arch` | `01a253c9-8518-79cd-9283-b4bdeb17750f` | `334cb99f…3e1fde` |
| `env:hearthbloom-kiln-mill` | `01a253c9-853e-7e16-8af7-849d28092162` | `78dfd28f…51689e` |
| `env:hearthbloom-aqueduct-triple` | `01a253c9-856d-7eb5-aa78-9ef30dc31c0e` | `f41c724d…0dd234` |
| `env:hearthbloom-tovin-shrine` | `01a253c9-858e-705b-95a3-0c36b0cd14a5` | `94fc0eff…f662d9` |

Tag `wave2c2-hearthbloom-1208`; license note `(provider hunyuan3d-2.1, Hunyuan3D-2.1 Community License — EU/UK/KR territory tracked)`; full 64-hex SHA-256 in each row. No GLB bytes, no `studio-cache/` files, no manifest change.

## Acceptance criteria

- [ ] `art-source/LICENSES.md` gains exactly 4 rows, one per `env:hearthbloom-*` key, matching the F-319 row format, with the Hunyuan3D-2.1 Community License EU/UK/KR territory note, tag `wave2c2-hearthbloom-1208`, the exact Asset Studio IDs, and full 64-hex SHA-256s equal to `shasum -a 256` of the uploaded GLBs.
- [ ] The feature diff touches only `art-source/LICENSES.md` (`validate_org.py check-diff --lane integrator` passes) and shares no file with F-317 or F-357.
- [ ] No `studio-cache/` file or GLB is staged in git.
