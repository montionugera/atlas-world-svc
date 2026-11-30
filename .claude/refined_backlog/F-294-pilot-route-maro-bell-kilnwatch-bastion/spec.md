---
title: "Pilot Route: Maro Bell -> Kilnwatch Bastion (Terrain-Following Path, POI Entrances, Bridge Crossing, Automated Validator & 4-Way Zoom Proof)"
id: F-294
from_idea: I-378
status: refined
---

# I-378: Pilot Route — Maro Bell → Kilnwatch Bastion (True-Metric Alignment, Entrance Snap Validator & 4-Way Zoom Proof)

## Problem
Before expanding true-metric vector cartography across the rest of the world map, Pasit requested a single verified pilot route (**Maro Bell → Kilnwatch Bastion**) proving that road geometry, POI entrances, intentional river crossing, and terrain contours share one metric coordinate frame (`12×10 km`, `1u = 1m`) and stay aligned across zoom (`+` button vs wheel/gesture) with Painted Underlay ON and OFF.

## Context
Owner feedback (2026-11-27):
- Keep approved anchor positions (`Maro Bell` `[6.0, 5.0]`, `Kilnwatch Bastion` `[6.6, 2.8]`).
- Road must hug the valley pass / gentle slope (`E1 → E2 → E3`), cross `Amber-Root Seep Creek` at an intentional stone bridge (`[6.25, 4.88]`), and snap cleanly into real POI entrances (`Maro Bell North Gate` & `Kilnwatch South Gatehouse`).
- Add automated validation confirming the road connects to real POI entrances and intentional water crossings.
- Provide 4-way visual proof (before/after zoom × Painted Underlay ON/OFF), separate `+` button vs wheel/gesture zoom verification, and honest Godot walk-clip check (or status).
- Wait for Pasit's explicit approval on this pilot route before rolling the pattern out to other routes.

## Acceptance criteria
- [ ] `link-teacup-meadows--kilnfire-terraces` in `content/studio/maps/hearthbloom-vector.json` uses a 7-waypoint terrain-hugging path from `Maro Bell North Gate` (`[6.06, 4.92]`) across `Amber-Creek Stone Bridge` (`[6.25, 4.88]`) along the `E1→E2→E3` pass to `Kilnwatch South Gatehouse` (`[6.62, 2.89]`), matching `walk_minutes: 15` within ±10%.
- [ ] `scripts/validate_vector_map.py` automatically verifies POI entrance snap (`<= 0.01 km`), intentional bridge crossing on both road & creek (`<= 0.02 km`), and walkable elevation progression.
- [ ] Vector SVG renders crisp POI entrance gates and the stone bridge icon on the exact shared `km` coordinates.
- [ ] Live browser proof on `:8788` captures 4 screenshots (100% & 300–400% zoom × Underlay ON & OFF) AND verifies `+` button zoom separately from wheel/gesture zoom with zero misalignment.
- [ ] All unit tests (`validate_vector_map.py`, `hearthbloom-vector-map.test.mjs`, `atlas-web-record-map.test.mjs`) and Gate 1 (`psrw ship --no-deploy`) PASS.
