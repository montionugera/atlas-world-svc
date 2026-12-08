---
title: "Clover South Gate Wave 2C-2 Slice 2: manifest pull-only entries for 4 Hearthbloom landmark GLBs"
id: F-365
status: refined
from_idea: I-452
---

# Clover South Gate Wave 2C-2 Slice 2: manifest pull-only entries for 4 Hearthbloom landmark GLBs

## Problem

F-364 recorded provenance for the 4 Hearthbloom landmark GLBs (Hunyuan3D-2.1, Asset Studio tag `wave2c2-hearthbloom-1208`), but `AssetRegistry.cs` reads only `res://assets/manifest.json`, which has no `env:hearthbloom-*` keys, so the map cannot reference them.

## Why now

Slice 3 (`content/maps/clover-south-gate.json`) needs the keys to resolve at bespoke tier. Brief: `wave2c2-landmarks-and-lookdev-brief.md` §4 Slice 2.

## Sketch

godot-client lane only. Add 4 entries in the exact `env:maro-gate-tower` pull shape (`scene: res://studio-cache/<sha256>.glb`, `render: model3d`, `kind: environment`, `license: studio-private`, `tier: bespoke`, `source`, `pull: {from: asset-studio, assetStudioAsset, tag, sha256}`) for `env:hearthbloom-{toll-arch,kiln-mill,aqueduct-triple,tovin-shrine}`.

## Acceptance criteria

- [ ] `game-client/assets/manifest.json` gains exactly the 4 `env:hearthbloom-*` entries in the `env:maro-gate-tower` shape, with Asset Studio IDs and SHA-256s from F-364's ledger rows.
- [ ] `node scripts/studio-pull.mjs` fetches all 4 and each file's SHA-256 matches its manifest `pull.sha256`.
- [ ] `node scripts/check_asset_manifest.mjs`, `node --test scripts/tests/pull-entry.test.mjs` and `audit_godot_imports.py --strict-3d` pass after a headless `godot-bg` import.
- [ ] The committed diff is only `game-client/assets/manifest.json` (`validate_org.py check-diff --lane godot-client` passes); nothing under `game-client/studio-cache/` is staged.
