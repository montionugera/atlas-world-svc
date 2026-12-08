# Unit contract (F-185): 1 game unit = 1 metre

Every length, position, radius, range and speed in server-rs, content and the clients is in
metres. 3D assets already are (`docs/asset-delivery-spec.md`). `coord_scale` is 1.0.

Before F-185 the server worked in 0.1 m units (a 400 m map was 4000 wide). The change divides
every server length by 10; it is never done by only setting `coord_scale` to 1, which would
make every map, mob and hit area 10x bigger on screen.

## Per-number rule

| Kind | Rule |
| --- | --- |
| length, position, radius, range, margin, cell size, AOI band | old / 10 |
| speed, acceleration, impulse expressed as a speed | old / 10, through `core/speed.rs` `scaled_speed(<old value>)` (`SPEED_SCALE` 0.015 = F-184 pace 0.15 x unit 0.1) |
| projectile lifetime sized for a speed | `scaled_lifetime` divides by the pace factor only (range and speed both shrink with the unit) |
| time, cooldown, damage, HP, counts, ratios, angles, tick rate, decay rates (1/s) | unchanged |

Player run speed is `scaled_speed(10 * (20 + 0.2 * AGI + race bonus))` = 3.0 m/s at level 1,
0 AGI (the `10 *` is the old metres-to-units factor the player stat always carried).

## Phase-1 parity baseline (server-rs, recorded before and after)

| Outcome | Before (old units) | After (metres) |
| --- | --- | --- |
| player run speed | 30.3 u/s (3.03 m/s) | 3.03 u/s |
| mob "high" speed | 16.5 u/s | 1.65 u/s |
| bow projectile speed | 37.5 u/s | 3.75 u/s |
| dash speed, run:dash ratio | 450 : 202 | 6.75 u/s, same ratio |
| mob melee knockback (player, 12 dmg) | 18-36 u | 1.8-3.6 m |
| Maro Bell road walk | 45-65 s | 45-65 s (same, fixture rescaled in-test) |
| mob body / player body radius | 14 / 12 u | 1.4 / 1.2 m |
| AOI enter / exit | 600 / 640 u | 60 / 64 m |

## Content (Phase 2)

`scripts/rescale_units_to_metres.mjs` moved the server-unit fields of `content/maps/*.json`,
`_manifest.runtime.json` and the studio nodes to metres (marker `"unitContract": "metres-v1"`,
idempotent). Already-metre fields (routes, groundZones, heightTerraces, structures, props,
`chunkSizeWorld`, `safeZoneRadiusMeters`) were never in server units and are untouched.
`content/towns/town-millcross.json` stays in its own 0.1 m design frame (atelier tools read it);
server-rs and `compile_world_maps.py` multiply its footprints by 0.1.

## World & Town Scale Contract (Unified 1:2.5 Overworld / 1:1 Towns)

F-349 made the 2D map tooling read `px_per_km` from L0; F-350 set the live L0 to the 1:2.5 world.

- `1u = 1m` and `coord_scale = 1.0` everywhere. The rescale changed map content, never the unit.
- Source of truth: `content/studio/world-topology.json` `px_per_km = 250` (sha256 pin
  `TOPOLOGY_SHA256_RESCALED_250` in `scripts/world_topology_gates.py`). Without the key it is 100.
- Surface world frame `19.2 x 10.8 km` (~207 km²), down from `48.0 x 27.0 km`.
- Connected continents (`world_bbox_km` at 250 px/km → plate px):
  Hearthbloom `6.144 x 4.914 km` (~30.2 km², 1536x1229), Clockwork `3.072 x 4.158 km` (768x1040),
  Verdant `5.376 x 6.480 km` (1344x1620). Plate pixel sizes are unchanged, so the painted Step 5
  underlays are reused byte-for-byte.
- Step 0-3 DEM cell `STEP_M = 20 m` (was 50 m); Hearthbloom DEM stays 308x247 cells.
- Vertical relief (portal/anchor `world_z_m`, watershed inflow/outflow z, seed elevation profiles)
  is scaled 1:2.5 with the horizontal, so road grades stay within the 20% cap.
- Hearthbloom main roads between towns: median 1.25 km, ~7 min computed walk (range 0.97-2.33 km).
- 3D towns stay 1:1 (`game-client/assets/data/towns/*.json`, `1u = 1m`); only the overworld shrinks.
