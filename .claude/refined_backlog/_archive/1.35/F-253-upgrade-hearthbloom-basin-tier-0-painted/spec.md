---
title: "Upgrade Hearthbloom Basin Tier 0 painted base map to Step 5 v3"
id: F-253
from_idea: I-349
status: refined
---

# Spec: Upgrade Hearthbloom Basin Tier 0 Painted Base Map to Step 5 v3 (`I-349`)

## Governing Spec
- `docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md` (Section 2: Tier 0 Hearthbloom Basin Final Painted Map).

## Goal
Replace the Draft 5 `content/studio/maps/painted/hearthbloom-basin/base.webp` (`1672x941`) with the owner-approved Step 5 v3 painted overland map (`~/.local/state/atlas-lane/maps/hearthbloom-step5-v3-full.png`, `1672x941`, generated via ChatGPT anchored 1:1 to Draft 5 + canonical art refs `08`, `10`, `15` and verified by independent Codex Vision QA + explicit owner approval on 2026-11-23).

## Scope & Constraints
- **File touched:** `content/studio/maps/painted/hearthbloom-basin/base.webp` (exported at `1672x941`, WebP quality `82`, `method=6`, `<= 600 KB`).
- **Coordinate lock:** Exact `1672x941` (`16:9`) dimensions matching `content/studio/maps/hearthbloom-basin-painted.json` so all 35 pins stay aligned with zero JSON drift.
- **Negative constraints:** Zero baked text, zero baked pins/icons, zero borders, zero snow/ice (`GEO-08`).
- **No other files changed** (pins, SVGs, CSS, `#zoneBgmDock` remain intact).

## Acceptance criteria
- [ ] `content/studio/maps/painted/hearthbloom-basin/base.webp` is updated from Step 5 v3 (`1672x941`, `<= 600 KB`, WebP quality `80–85`, `method=6`).
- [ ] `python3 scripts/validate_studio_hierarchy.py --check` and `node --test scripts/tests/atlas-web-record-map.test.mjs` exit `0`.
- [ ] `ATLAS_MAX_WORKERS=1 psrw ship --no-deploy` passes Gate 1 (`RESULT: GATE 1 PASS`).
- [ ] Live `:8788` serves HTTP 200 on `http://atlas-edit.joymify.local.com/?r=continent:continent-01-hearthbloom-basin` with the updated Step 5 v3 base map.
