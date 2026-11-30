---
title: "Town map visualizer shows Maro Bell v3 (server adapter from plan + baked)"
id: F-301
status: refined
from_idea: I-385
---

# Town map visualizer shows Maro Bell v3 (server adapter from plan + baked)

## Problem

The release app tab `?tab=town-visualizer` only understands Town Pipeline v2 JSON. Maro Bell's main line is v3 (F-296/F-299/F-300): `game-client/assets/data/towns/maro_bell_v3_{town,slice}.json` plus `.baked.json`. `town_maps.py` drops both v3 plans today because they lack `paving_zones`/`building_lots`, so the owner cannot review the v3 town in the review surface (owner rule: every artifact observable).

## Decision (owner said "เริ่มเลย", 2026-11-30)

Server-side adapter in `scripts/atlas_world_web/town_maps.py` maps v3 plan + baked into the v2-shaped keys the existing renderers already draw; the frontend changes are small. `town_v3.py` is not imported (the atlas-web image dockerignores `tools/**`). v2 stays listed and renders byte-identically; v2 data and `tools/town_pipeline_v2` are untouched.

## Design

Base: design A's server-side adapter. It reads the plan and the sibling .baked.json, does not import town_v3 or PIL, and reuses the existing v2 layer renderers. Four of design B's ideas are added because they are cheap: a staleness flag from the plan_sha check, the raw plan kept for the Raw JSON and Download buttons, a summary line in the inspector for each piece, and a test that actually runs in Gate 1.

Why the adapter is required. Dockerfile.atlas-web.dockerignore only re-includes scripts/**, game-client/assets/** and tools/mac-observatory/**. Importing tools/town_pipeline_v3/town_v3.py would therefore fail in the release image.

Backend, scripts/atlas_world_web/town_maps.py:
(1) Add `_v3_view(plan, path)`. It fires when `'masses' in plan`, and only v3 has that key. It returns `{**plan, <derived v2-shaped keys>}`.
(2) Call it in list_town_maps and load_town_map before the paving_zones/building_lots filter at :118 and :150, so the filter and COUNT_KEYS stay unchanged. The detail payload gains `plan` (the raw file) next to `spec` (the view).
(3) Change the sort key at :36 to `(0 if stem=='maro_bell_v3_town' else 1 if stem=='maro_bell_v2' else 2, stem)`.
(4) Leave TOWN_ID_RE alone, so the dotted .baked stems stay excluded. Update the docstring at line 1.

Derived keys. The plan supplies masses, gates, nodes, levels, water, roads and spawn. The baked file supplies the solids and the markers.
- paving_zones: one per baked walk or stair solid, as {id: plan_id, y: mean top y, style: 'terrace_slate' for stairs, polygon: [[x,z]], summary}. The plan_ids are unique and every one maps to a plan court, road or gate id (56 of 56). summary is built from the plan record, for example 'road n_outer_gate→n_bridge_south · w 7.4 · sides wall' or 'court · level town_lower'. The inspector already prints d.summary.
- stairs: one per plan road with kind stair or ramp (8, which equals the 8 stair solids), as {id, x/z_bot and x/z_top from nodes[from|to], y_bot and y_top from levels[node.level], width, steps only when kind is stair}. The existing stair glyph, the 'Stairs' stat chip and the inspector 'Span' row then work.
- building_lots: one per plan mass, as {id, district, y, x/z: footprint centroid, size [bbox w, height, bbox d], polygon: footprint}.
- districts: plan masses grouped by a truthy district (Plaza_AstrolabeFountain has none). Each is {id, name title-cased, center: mean footprint point (same as render_plan_image.py), radius: max distance from that point, elevation_m: mean y}. That gives 6 for the town and 0 for the slice.
- landmarks: one per plan gate, as {id, kind 'gate', label: id, x/z: nodes[gate.node], y: levels[level], yaw_deg: atan2 toward nodes[gate.approach]}.
- terrace_walls: one per baked wall or post solid, as {id, points: the ring with its first point appended, since the renderer uses an open polyline}.
- garden_beds: baked bed solids as {id, polygon}.
- garden_trees: baked tree solid centroids.
- player_spawn: the baked marker with id 'spawn'.
- elevations: plan.levels.
- bounds_m: min/max over the baked solid tops AND the plan water polygons. Water reaches x 108 and z 115.18, beyond the solids.
- stale_baked: baked.plan_sha != sha256(json.dumps(plan, sort_keys=True))[:16], the same formula as town_v3.py:1682. Both files match today.
- A missing or unreadable baked file gives the plan-only keys (lots, districts, landmarks, stairs, water) and baked_missing: true, so the town never vanishes silently.

Frontend, scripts/atlas_world_web/frontend/09_town_map_visualizer.js, about 30 lines:
(a) Default pick at :471 becomes 'maro_bell_v3_town', falling back to 'maro_bell_v2' and then towns[0].
(b) renderTownVizRiverAndDocks loops over [spec.river_polygon, ...(spec.water||[]).map(w=>w.polygon)].
(c) renderTownVizBuildingLots and renderTownVizGardens get a `polygon` branch that mirrors the paving polygon branch at :847. It draws a world-space <polygon> with data-tv-kind building_lot or garden_bed and a centroid label.
(d) Store detailBody.plan in TOWN_VIZ_STATE.specs[id]. The Raw JSON modal and Download use `entry.plan || entry.spec`, so the downloaded file equals the source file.
(e) Add a one-line warning banner when spec.stale_baked or spec.baked_missing is set ('baked geometry older than plan, run town_v3.py bake').
(f) Neutral loading text at :1281, and no '2.4' version fallback at :1325.

Not in scope: no new layers or toggles, no v3 level legend (the existing elevation bands already separate 1.2, 3.2, 5.2, 8.4 and 12.4), no barrier, retaining, ground grid, route or probes, and no v3 ref image (the ref panel already hides itself without ref_image).

### Data flow

1. `town_v3.py bake` writes maro_bell_v3_{town,slice}.json into the sibling .baked.json. Gate 1 already runs `bake --verify` on the town file.
2. GET /api/town-maps (routes.py:199, unchanged) runs list_town_maps. It globs towns/*.json, and _v3_view merges each plan with the derived v2-shaped keys from the plan and the baked file. The existing filter, COUNT_KEYS and _infer_bounds (which honours bounds_m) then work as they are. The order is v3_town, v2, v3_slice, maro_block1_spec (the last one only outside the release image).
3. GET /api/town-maps/<id> returns {ok, id, source_path, spec: view, plan: raw file}, about 50-70 KB, not the 1.36 MB baked file.
4. The browser caches {source_path, spec, plan}, and townVizComputeBaseBox reads spec.bounds_m.
5. The existing renderers draw the derived keys in metres, with x to the right and z down, using the new polygon branches for lots and beds.
6. Clicking a shape goes through data-tv-kind/id, townVizLookupFeature and the inspector, which shows id, y, district and summary.
7. The release app picks this up only after scripts/build-atlas-web-image.sh and a redeploy of deployment/atlas-world-web.

### Layers shown

- paving: 48 walk + 8 stair baked polygons, coloured by the existing elevation bands, inspector summary from the plan road/court/gate record
- river: 3 plan water polygons
- stairs: 8 plan stair/ramp roads as the existing arrow glyph (direction bot->top)
- lots: 55 plan mass footprints as polygons
- districts: 6 badges at mean mass footprint point (town only; names appear at zoom>=1.85 like v2)
- terrace walls: 103 wall + 23 post baked rings
- gardens: 5 bed polygons + 8 tree centroids
- landmarks: 4 gates at plan nodes
- spawn: baked spawn marker (-39.5, 88.5)
- grid / scale bar unchanged
- stale/missing-baked banner

### v2 handling

maro_bell_v2 stays listed (second) and is byte-identical in output. _v3_view fires only on the 'masses' key, which v2 lacks, and the new JS polygon branches fire only when a lot or bed carries `polygon`, which v2 never does. No edits to maro_bell_v2.json, tools/town_pipeline_v2, MaroBellTownV2.cs or content/maps. For v2 the Raw JSON and Download fall back to entry.spec, which is unchanged. ref_image, the scale-class legend and the 'central_compass_plaza' styling stay v2 paths. TOWN_ID_RE is unchanged, so .baked stems are never listed. maro_block1_spec stays as it is: listed locally, and already absent in the release image (tools/** is dockerignored, so this was true before the change).

## Files

- `scripts/atlas_world_web/town_maps.py`
- `scripts/atlas_world_web/frontend/09_town_map_visualizer.js`
- `scripts/tests/atlas-web-town-maps.test.mjs`

## Tests

- scripts/tests/atlas-web-town-maps.test.mjs. It matches the `tests/atlas-web-*.test.mjs` glob at precheck.sh:521, so it runs in Gate 1, and uses the spawnSync('python3', ['-c', ...]) pattern from atlas-web-record-map.test.mjs
- list: ids[0]==='maro_bell_v3_town'; the list includes maro_bell_v3_slice and maro_bell_v2; no id contains '.'
- v3_town counts: building_lots 55, paving_zones 56, stairs 8, districts 6, landmarks 4, garden_beds 5, garden_trees 8
- v3_town bounds_m encloses every baked solid top and every plan water point (x1 >= 108, z1 >= 115.18), and is not the -90..95 default
- detail: plan deep-equals the parsed source file; spec keeps nodes, roads, courts and masses; every derived polygon is an array of [number, number]; player_spawn is {x:-39.5, z:88.5}; stale_baked is false
- slice: districts 0, building_lots 7, landmarks 2, still listed
- stale and missing: copy the towns dir to a tmp repo_root and change one plan value, then expect stale_baked true; delete the .baked.json, then expect the town still listed with baked_missing true and building_lots 55
- v2 guard: load_town_map('maro_bell_v2').spec has no lot with polygon, no stale_baked key, counts building_lots 56 and paving_zones 6
- Falsifier, run once by hand: remove the _v3_view call, confirm the v3 asserts go red, then restore it

## Acceptance criteria

- [ ] `cd scripts && node --test tests/atlas-web-*.test.mjs tests/catalog-records.test.mjs` passes: the 69 existing tests plus the new file. panel-parity.test.mjs passes and ./scripts/fastcheck.sh is green
- [ ] `curl -s localhost:8788/api/town-maps | jq '.towns[].id'` prints maro_bell_v3_town first, includes maro_bell_v2, and prints no '.baked' id
- [ ] `curl -s localhost:8788/api/town-maps/maro_bell_v3_town | jq '.spec.building_lots|length, .spec.stale_baked, (.plan|has("paving_zones"))'` prints 55, false, false. `/api/town-maps/maro_bell_v3_town/ref` returns 404
- [ ] shoot.mjs on http://localhost:8788/?tab=town-visualizer at 390x844 and 1280x800 exits 0 with no layout-lint findings. Both PNGs are Read and show: v3_town selected, the whole town plus all 3 water polygons inside the frame, at least 4 distinct paving band colours, 55 building footprints, 8 stair arrows, 4 gate badges with correctly oriented pillars, and the spawn marker
- [ ] Clicking a paving piece shows the plan summary in the inspector (e.g. 'road n_outer_gate→n_bridge_south · w 7.4'). Clicking a mass shows its district and y. Clicking a gate shows y from levels
- [ ] Selecting maro_bell_v2 renders the same as a pre-change screenshot taken at the same size, with Raw JSON and Download unchanged
- [ ] Download on v3 saves content equal to game-client/assets/data/towns/maro_bell_v3_town.json, with no derived keys
- [ ] An independent reviewer compares the v3 desktop shot side by side with art:townplan-maro-bell-v3 (towns/maro-bell-v3-town-plan.png, from render_plan_image.py) and finds no missing districts, gates or water
- [ ] After the image rebuild and redeploy, `curl -sL http://atlas-world.joymify.local.com/api/town-maps` lists maro_bell_v3_town first, and the browser tab renders it

## Risks / to verify during build

- Gate yaw from atan2(approach - node) has an unverified sign against the v2 glyph's rotate(-yaw) at 09:1139. It needs a visual check of the 4 gates, and yaw 0 is the fallback if it looks wrong
- Stair glyphs are drawn node to node. If the plan nodes do not sit at the stair solid ends, the glyph overshoots the slate polygon. Check this in the zoomed shot
- The elevation legend text is v2 ('Mid Hillside (7.6m)' covers v3's 8.4 terrace, 'Citadel (10.8m)' covers 12.4). The colours are right and the labels are off by about 1 m. Left as is to keep v2 untouched
- The slice has a walk with plan_id 'central_compass_plaza', which triggers the v2 plaza styling and draws a compass circle at (0,0). Harmless if the slice plaza sits at the origin; not verified
- Every list call now parses both baked files (13 ms measured). Fine for now, and an mtime cache can come later if more towns are added
- town_maps.py and 09 were last touched by the maro-bell v2 lane (1d595e3c4). Confirm that lane is idle before editing
- The tab layout at 390x844 has never been screenshotted, so wrapping problems that already exist may surface and become part of this change's acceptance
- The release surface changes only after the image rebuild and redeploy (an R1 cluster rollout). Passing on :8788 alone does not prove the release app
- District names and lot labels are .tv-detail-label and stay hidden below zoom 1.85, as in v2. This design does not meet design B's 'district names readable at default zoom' goal

## Out of scope

New layers or toggles, v3 level legend text, barrier/retaining/ground grid/route/probes layers, a v3 ref image. The cluster redeploy is a separate R1 step reported, not assumed.

## Build outcome (2026-11-30)

- Tests: `node --test tests/atlas-web-*.test.mjs tests/catalog-records.test.mjs` = 84 pass (69 existing + 15 new); falsifier and mutations red; fastcheck green.
- API on the worktree host: list order v3_town, v2, v3_slice; v3_town 55 lots, 56 paving, 8 stairs, 6 districts, 4 gates, 20 wall/tower masses, 3 water; stale_baked false; /ref 404; plan equals source file.
- Screenshots: ~/.local/state/atlas-lane/f301-shots/final/town-v3-{1280x800,390x844}.png. Whole town and all water in frame; desktop layout lint 0.
- Not met as written: phone lint has 9 findings, all in the shared app header and the 13x13 layer checkboxes, identical on v2 before this change (filed in ideas.md). v2 features, glyphs and Raw JSON are unchanged, but the shared map viewport is now shorter (clamp to 100dvh - 290px) so the map stays above the music dock on every town.
- Not done here: atlas-world-web image rebuild + redeploy (R1, separate step).
