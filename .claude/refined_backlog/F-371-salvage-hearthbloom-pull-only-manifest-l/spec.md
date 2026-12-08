---
title: "Salvage Hearthbloom pull-only manifest, licenses, and generic Maro v3 shader uniforms"
id: F-371
status: refined
from_idea: I-458
---

# Salvage Hearthbloom pull-only manifest, licenses, and generic Maro v3 shader uniforms

## Problem

feat/F-367 (archived at tag archive/F-367-procedural-lookdev-2026-12-08) holds 4 clean files worth keeping after the Option 1 Biome-Kit pivot: 7 env:hearthbloom-* manifest entries, 2 default-preserving shader uniforms. art-source/LICENSES.md rows are stale (F-364 UUIDs) and env:hearthbloom-stone-bridge has no row.

## Why now

Wave 0 of Option 1; validate.mjs requires manifest/license 1:1 parity.

## Sketch

Commit 1 (godot-client): manifest.json 7 entries + 2 shaders from the archive tag. Commit 2 (integrator): LICENSES.md sync of all 7 rows. Nothing else from F-367.

## Acceptance criteria

- [ ] Only 4 files change: manifest.json, maro_v3_genshin_grass.gdshader, maro_v3_river.gdshader, art-source/LICENSES.md
- [ ] All 7 env:hearthbloom-* manifest entries match LICENSES.md rows 1:1 (UUID, tag, sha256)
- [ ] Shader uniform defaults preserve existing rendering
- [ ] check_asset_manifest, validate.mjs, check_content, audit_godot_imports --strict-3d and ./scripts/precheck.sh --no-install pass
