---
title: "Clover South Gate Wave 2A: 140x140 v3 map document and studio node reconcile (content-docs)"
id: F-356
status: refined
from_idea: I-443
---

# Clover South Gate Wave 2A: 140x140 v3 map document and studio node reconcile (content-docs)

Task `TASK-ATLASWORLD-CLOVER-SOUTH-GATE-W2`, Wave 2A. Lane `content-docs` only
(`content/**`, `schemas/**`, `docs/**` per `.claude/team-org.json`). Source brief:
`/Users/pasitnusso/OpenBot/Shared/briefs/clover-south-gate-wave2a-content-docs.md`.
Numeric source: `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/clover-south-gate-plan.json`.

## Problem

`hunting-area-clover-south-gate` is a canon playable node with no map document:
`content/maps/clover-south-gate.json` does not exist, so the client falls back to the
Freja defaults and the server has nothing to load. The studio node record still
carries the pre-rescale `400 x 400 m` tile, a perimeter creek that the Step 4/5
hydrology does not contain (EV-1B), and legacy `res://assets/nature/*` asset paths.

## Why now

Wave 1 (2D plan + concept art) passed its independent visual audit and the owner
signed off. Wave 2B (`godot-client`: `water_basin` renderer + 5-camera verify probe)
needs this document to render against.

## Sketch

1. New `content/maps/clover-south-gate.json`: `UnifiedMapDocument` v3, `metres-v1`,
   `140 x 140`, six ground palettes on verified `env:maro-*` keys, the five plan
   routes, ground zones and height terraces for L2/L3/L4/L5, one `water_basin`
   structure for the L3 dew-basin, hand-placed props for L1-L5 and M1-M4,
   `spawnAreas: []`, non-empty `staticObstacles`, and a `worldSpineBinding`.
2. Reconcile the studio node record to the `1:2.5` scale and the interior basin.
3. Re-sync generated manifests with `scripts/compile_world_maps.py` (no script edits).

`staticObstacles` are written in the repo's server space (top-left origin,
`server = world + (70, 70)`), the convention `content/maps/maro-bell.json` and
`UnifiedMapDocument.AddWorldRectObstacle` already use. The brief quotes the L3 water
halves in world coordinates; they are the same boxes shifted by `+70`.

## Known conflicts with the brief (decided here, reported to the orchestrator)

Both come from `scripts/validate_studio_hierarchy.py`, which Gate 1 runs fail-closed
and which belongs to the `tooling-tests` lane, so this feature cannot change it.

- **Road widths.** INV-07 (`validate_studio_hierarchy.py:605-612`) requires
  `asset_kit_bindings.main_road_width_meters >= 12.0` and
  `footpath_width_meters >= 4.0`. The brief asks for `6.0` and `3.2`. The node keeps
  its current legal values; the true runtime widths live in the map document's
  `routes[]`. Lowering the clamp for the `1:2.5` scale is a `tooling-tests` follow-up.
- **`portals.West`.** INV-03 (`validate_studio_hierarchy.py:681-687`) requires the
  target's `East` portal to point back, and `hunting-area-kiln-east-orchard.East`
  already leads to `town-kilnwatch-bastion`. The node keeps `West: null`; the WSW
  trailhead is recorded in the node prose, in the map route exit and signpost prop,
  and it already exists as Step 4 road
  `loop-01-hunting-area-clover-south-gate--hunting-area-kiln-east-orchard`.

## Out of scope

`game-client/**` (`water_basin` renderer, verify probe), `server-rs/**` (`ROOM_IDS`,
embedded JSON, terrain zones), `contracts/**`, mobs and spawn areas (Wave 4), any
file touched by `feat/F-315` or `feat/F-317`, any script.

## Acceptance criteria

- [ ] `content/maps/clover-south-gate.json` exists: `version 3`, `unitContract metres-v1`, `mapId clover-south-gate`, `width 140`, `height 140`, `baseGroundId clover_meadow`, `chunkSizeWorld 24`, `activeChunkRadius 3`.
- [ ] Six ground palettes (`clover_meadow`, `golden_grain_terrace`, `kiln_ash_terrace`, `dew_basin_bank`, `cobble_road`, `gravel_loop`); both road palettes have `clearColliders: true`; grass rules cap at `0.28 m`, bush rules at `0.58 m`.
- [ ] `routes[]` holds exactly the five plan splines with the plan's widths and clear margins.
- [ ] `structures[]` holds `l3_dew_basin_water` exactly as the brief specifies.
- [ ] Props cover L1, L2, L3, L4, L5a, L5b and M1-M4 with the asset keys and counts the brief lists; the L1 piers leave `>= 6.0 m` of clear road; the L3 bridge prop is `blocksMovement: false`.
- [ ] Every `env:maro-*` key in the map exists in `game-client/assets/manifest.json` (0 missing).
- [ ] `spawnAreas` is `[]`; `staticObstacles.length >= 10`; no obstacle overlaps the bridge corridor world `x [-7.8, -4.2]`, `z [22.5, 29.5]`; no obstacle overlaps a route's paved width.
- [ ] Studio node: `dimensions_meters 140 x 140`, interior dew-basin `water_feature`, verified `env:maro-*` asset keys, `resident_spawns` byte-identical to before.
- [ ] `validate_org.py check-diff --org .claude/team-org.json --lane content-docs --base release/1.38` exits 0.
- [ ] `node scripts/check_content.mjs` exits 0.
- [ ] `node scripts/check_world_digest.mjs --check` exits 0.
- [ ] `./scripts/precheck.sh --no-install` passes.
- [ ] Committed on `feat/F-NNN`, not shipped.
