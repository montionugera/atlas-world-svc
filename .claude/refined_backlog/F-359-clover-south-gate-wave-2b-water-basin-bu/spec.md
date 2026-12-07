---
title: "Clover South Gate Wave 2B: water_basin builder, map cycle, 5-cam Forward+ verify probe"
id: F-359
status: refined
from_idea: I-446
---

# Clover South Gate Wave 2B: water_basin builder, map cycle, 5-cam Forward+ verify probe

Task `TASK-ATLASWORLD-CLOVER-SOUTH-GATE-W2`, Wave 2B. Lane `godot-client` only
(`game-client/**` per `.claude/team-org.json`). Source brief:
`/Users/pasitnusso/OpenBot/Shared/briefs/clover-south-gate-wave2b-godot-client.md`.
Depends on F-356 (`content/maps/clover-south-gate.json`, shipped to `release/1.38`).

## Problem

`content/maps/clover-south-gate.json` declares a `kind: "water_basin"` structure for
the L3 dew-basin, but `MapChunkStreamer.BuildStructure` has no branch for it, so the
basin renders as nothing (or a greybox). The playtest sandbox cannot cycle to the map,
and its debug dummies and surface test pads would pollute the hunting zone. No probe
renders the map on the real GPU, so nobody can review it.

## Why now

Wave 2A shipped the map document; Audy §4 preflight is GO and Wave 1 visual QA scored
9.0/10. Wave 4 (monsters/spawns) builds on a rendered, reviewed map.

## Sketch

1. `MapChunkStreamer.cs`: `water_basin` branch: low mossy terracotta-and-stone curb
   rim framing `Size.X x Size.Z`, recessed `-0.4 m` into the terrain, ground-hugging
   skirts, translucent turquoise water surface (roughness 0.12, alpha 0.82, subtle
   shimmer).
2. `PlaytestSandboxRoot.cs`: `[M]` cycle `maro-bell -> clover-south-gate ->
   freja-south-gate -> maro-bell`; suppress static dummies and `SurfaceTestPads` on
   `clover-south-gate`; spawn at L1 toll-arch `(0, y, -58)` facing `+Z`.
3. `CloverSouthGateVerify.cs` + `scenes/verify/clover_south_gate_verify.tscn`:
   `ATLAS_VERIFY_CLOVER_SOUTH_GATE=1` real-GPU probe (early-exit isolation like
   `RuntimePerfVerify.cs`), asserts 0 capsule fallbacks across `env:maro-*` props,
   captures 5 labeled 1280x720 PNGs, prints `[CloverSouthGateVerify] VERDICT PASS`.

## Acceptance criteria

- [ ] `water_basin` structures in `clover-south-gate.json` render a curb rim and a translucent turquoise water surface; probe reports `water_basin rendered = true`.
- [ ] `[M]` cycles maro-bell -> clover-south-gate -> freja-south-gate -> maro-bell; on clover-south-gate no static dummies or surface test pads spawn, and the player spawns at (0, y, -58) facing +Z.
- [ ] `ATLAS_VERIFY_CLOVER_SOUTH_GATE=1 godot-bg --path game-client` (no `--headless`) writes 5 labeled 1280x720 PNGs to `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave2-godot/`, prints prop counts, missing keys = 0, min/max ground delta and `[CloverSouthGateVerify] VERDICT PASS`, exits 0.
- [ ] Independent visual check of the 5 PNGs vs the master aerial + style sheet scores >= 7.5/10 with 0 P0/P1.
- [ ] `validate_org.py check-diff --lane godot-client --base release/1.38` and `./scripts/precheck.sh --no-install` pass; diff touches only `game-client/**`.
