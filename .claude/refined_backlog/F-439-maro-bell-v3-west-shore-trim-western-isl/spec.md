---
title: "Maro Bell v3 west-shore trim, western islet and west-water gate re-tag (C01 master map)"
id: F-439
status: refined
from_idea: I-528
---

# Maro Bell v3 west-shore trim, western islet and west-water gate re-tag (C01 master map)

Brief: `TASK-GINA-MARO-BELL-WEST-SHORE-147` (owner-approved Maro Bell v3 lake-aligned blueprint, 2026-12-16).

## Problem

The C01 master map still carries the Wave 4 west headland bump on `hearthbloom-great-lake`
(`[2934,2451] [2920,2480] [2934,2509]`) with `dungeon-kiln-cellar` sitting on it, and
`town-lantern-hollow:gate-west-water` is a 4 m stair paired to the cellar. The v3 blueprint wants open
water west of the town for a 40 m West Bridge, a special western islet, and the cellar entered from the
town core beside the Forge (~[3030, 2425], runtime portal `{212, 188}`).

## Why now

The v3 town build for release 1.47 reads the master map; the headland blocks the bridge water.

## Sketch

Append-only ops (README: never rewrite an applied op) in `edit-ops.json`, applied to the compiled map:

1. `set_lake_polygon`: headland bump -> single vertex `[2970, 2480]` (flush with the town west edge).
2. `set_lake_islands` (new compiler op, atlas-map-forge): `islands[1]` = 10-vertex islet centred `[2888, 2480]`.
3. `dungeon-kiln-cellar` becomes a ~60 x 35 m pocket carved into the town's NW cliff edge at the Forge;
   footprint shares an edge with the town (MM-S03 forbids overlap), anchor + instance at `[3030, 2425]`.
   A new shared-border gate pair (`town-lantern-hollow:gate-kiln-cellar` <-> `dungeon-kiln-cellar:gate-forge-stair`)
   replaces the retired `gate-cliff-stair`.
4. `town-lantern-hollow:gate-west-water`: kind `bridge`, `pair_kind: lake`, `pair: hearthbloom-great-lake`, `width_m: 12`.

## Acceptance criteria

- [ ] `validate_master_map.py --stage draft` on the C01 map reports 0 FAIL (same SKIPs as before).
- [ ] Lake/town overlap is 0.0 m²; lake polygon contains `[2970, 2480]` and none of the three headland vertices.
- [ ] `hearthbloom-great-lake.islands` has 2 entries; `islands[1]` equals the brief's 10 vertices; MM-L01 passes.
- [ ] `dungeon-kiln-cellar` anchor and instance gate at `[3030, 2425]`, footprint inside the old town outline, no overlap.
- [ ] `gate-west-water` pairs with `hearthbloom-great-lake` (`pair_kind: lake`, width 12 m); no gate references `gate-cliff-stair`.
- [ ] `compile_world_maps.py --check` passes (studio index carries the new master_map_sha256); Gate 1 exits 0.
