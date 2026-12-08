---
title: "World map Phase 2C: regenerate L0-derived Step 0-4 maps, spatial bundle, waivers 36 to 0"
id: F-330
status: refined
from_idea: I-416
---

# World map Phase 2C: regenerate L0-derived Step 0-4 maps, spatial bundle, waivers 36 to 0

Canonical approved brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-phase2c-content-docs.md` (Audy §4 Preflight PASS `02f6d4ba`). Lane: `content-docs` (content/** only; zero scripts/**, tests/** edits; `world-topology.json` and `world-godscar-surface-mask.png` stay byte-pinned). Budget $0 (no GPT/Meshy/Tripo).

## Problem

F-329 made the Step 0-3 / Step 4 generators L0-derived, but the live studio maps under `content/studio/maps/step0-3/` and `step4/` are still the legacy 12x10 km / 1D-seam output, held by 36 waivers in `world-gate-waivers.json`. No `content/generated/world-spatial-bundle.json` exists yet.

## Why now

Phase 2B shipped on release/1.38; Step 5 repaint and the Phase 3 OpenLayers cutover both need L0-true maps and a 0-waiver world first.

## Sketch

- Run the read-only F-329 pipelines: Step 0-3 `--all-surface` (01..09, writes the all-9 grid PNG), then Step 4 `--three-continents` (01, 02, 04).
- `compile_world_maps --studio-index`, `--emit-spatial-bundle`, `--check`.
- `world-gate-waivers.json` -> `"waivers": []`.
- Step 0-1 3-panel compare PNGs for 01/02/04 via `step5_qa_gate --check-step0-1`, copied to `OpenBot/Shared/reviews/` (never committed).

## Acceptance criteria

- [ ] `world_topology_gates.py --no-waivers` exits 0 with 0 violations across all 13 regions
- [ ] `world-gate-waivers.json` has 0 waivers
- [ ] `compile_world_maps --check` exits 0; `content/generated/world-spatial-bundle.json` emitted
- [ ] `validate_org.py check-diff --lane content-docs` passes (0 files outside content/**)
- [ ] `./scripts/precheck.sh --no-install` (no PRECHECK_FULL, no PSRW_GATE_SLOTS) exits 0
- [ ] 4 PNGs exist: `OpenBot/Shared/reviews/phase2c-step0-1-{all9-grid,hearthbloom,clockwork,verdant}.png`, SHA-256 reported
- [ ] Committed on feat/F-NNN; NOT shipped until Audy blind visual verification + §4 Result Audit
