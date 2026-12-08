---
title: "Wave 1 scale-aware map tooling: L0 px_per_km drives Step 0-5 + 1:2.5 tmp_path proof"
id: F-349
status: refined
from_idea: I-436
---

# Wave 1 scale-aware map tooling: L0 px_per_km drives Step 0-5 + 1:2.5 tmp_path proof

## Problem

The 2D map pipeline hardcodes `PX_PER_KM = 100`, `STEP_M = 50.0` and km/metre constants in
Step 0-5 scripts, gates and tests. The owner wants the overworld rescaled 1:2.5
(48.0 x 27.0 km -> 19.2 x 10.8 km) while keeping 3D towns 1:1 and the paid Step 5 painted underlays
pixel-identical. That needs one source of truth (`world-topology.json` `px_per_km`) and tooling that
scales horizontal AND vertical constants together.

## Why now

Brief `TASK-ATLASWORLD-SCALE-1TO2P5-WAVE1` (Audy Rev 2), lane `tooling-tests`. Wave 2
(`content-docs`) regenerates content and cannot start until the tooling is scale-aware.

## Sketch

- `step5_qa_gate.resolve_px_per_km()`; `km_to_px` / `frame_px` honour `frame_km.px_per_km`.
- `world_topology_gates`: `ALLOWED_TOPOLOGY_SHA256S = {100 px/km pin, reviewed 250 px/km pin}`;
  COAST/SAMPLE constants scale by `100 / px_per_km`.
- Step 0-3: `STEP_M = 50 * scale`, km constants and vertical relief scale by `scale`; `frame_km.px_per_km`
  emitted only when != 100 (byte no-op at 100).
- Step 4 syncs `STEP_M` per frame and scales smoothing constants; vector viewer scalebar dynamic.
- early_map_parity radii/sibling clearances scale; Step 5 renderers read dynamic px_per_km.
- Tests scale-agnostic + end-to-end 1:2.5 tmp_path proof for Hearthbloom, Clockwork, Verdant.
- Touches only `scripts/**`, `tests/**`, `tools/**`, `atelier/**`. Zero `content/**` / `docs/**` edits.

## Acceptance criteria

- [ ] At the live 100 px/km L0, regenerated Step 0-3 / Step 4 output is byte-identical to the committed content (Wave 1 no-op)
- [ ] `world_topology_gates` accepts exactly the 100 px/km and reviewed 250 px/km topology SHA-256 pins; any other tamper fails WORLD-00
- [ ] tmp_path 1:2.5 transform of the studio produces topology SHA-256 `7ba1a5f850da...`
- [ ] tmp_path proof: Hearthbloom 1536x1229 / DEM 308x247, Clockwork 768x1040, Verdant 1344x1620; frames 6.144x4.914, 3.072x4.158, 5.376x6.480 km
- [ ] tmp_path proof: WORLD-00..06 PASS, EV-1..4 PASS, no unbridged/failed routes, no broken junctions, no grade violations, road_shape_guardrail PASS
- [ ] `pytest tests -q`, the three node map suites, and Gate 1 `./scripts/precheck.sh --no-install` pass
