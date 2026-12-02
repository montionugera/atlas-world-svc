---
title: "World map pipeline to Game DB auto-sync manifest and fail-closed Gate 1"
id: F-312
status: refined
from_idea: I-397
---

# World map pipeline to Game DB auto-sync manifest and fail-closed Gate 1

Slice 1 of the brief `atlas-world-map-auto-sync-gate.md`. Slice 2 (Map-First UX redesign) is out of scope.

## Problem

The map pipelines (`content/studio/maps/{step0-3,step4,step5}/`) and the Game DB web (`scripts/atlas_world_web/`) drift silently:

1. `records.py:_world_atlas_cfg` hardcodes Hearthbloom to the legacy `hearthbloom-vector.json` (+ `hearthbloom-vector-underlay.webp`) and hand-lists 7 of 9 step0-3 continents, so both `continent-01-hearthbloom-basin` (step0-3) and `continent-03-shattered-halo` never reach the web.
2. `records.py:75,91,103` swallow corrupt/missing map JSON with `except (OSError, ValueError): pass` → HTTP 200 with stale/no data.
3. Nothing in the web reads `step4/*-step4.json` (Hearthbloom: 85 routes) or `step5/*-{step5,underlay}.png`.
4. `02c_records_search.js` prints fixed layer counts (`Districts (11)`, `Roads (18)`, `Transports (3)`, `Nodes (43)`) for every continent.

## Why now

Step 4 and Step 5 shipped in 1.35/1.36 but the Game DB still shows the v1 hand-authored Hearthbloom map; every new pipeline run widens the gap with no gate noticing.

## Design

### 1. Manifest `content/studio/maps/index.json` (producer: `scripts/compile_world_maps.py`)

Built by `build_studio_maps_index()` in `compile_world_maps.py` — no second compiler. Written on default compile, compared byte-for-byte on `--check`, and rebuilt on its own by `--studio-index` (cheap; used by the map pipelines).

```json
{
  "schema_version": "1.0.0",
  "generated_by": "scripts/compile_world_maps.py",
  "continents": {
    "continent-01-hearthbloom-basin": {
      "view_id": "hearthbloom",
      "step0_3": "content/studio/maps/step0-3/continent-01-hearthbloom-basin-step0-3.json",
      "step4_roads": "content/studio/maps/step4/continent-01-hearthbloom-basin-step4.json",
      "step4_seed": "content/studio/maps/step4/seeds/continent-01-hearthbloom-basin-route-specs.json",
      "step5_art": "content/studio/maps/step5/continent-01-hearthbloom-basin-step5.png",
      "step5_underlay": "content/studio/maps/step5/continent-01-hearthbloom-basin-underlay.png",
      "step5_blueprint": "content/studio/maps/step5/continent-01-hearthbloom-basin-layout-blueprint.png",
      "layer_counts": {"districts": 11, "routes": 85, "transports": 0, "nodes": 43}
    }
  },
  "shared": {"<repo-relative path>": "<role>"},
  "files": {"<repo-relative path>": "<sha256>"}
}
```

- Keys sorted, `indent=2`, trailing newline → deterministic.
- One entry per `step0-3/continent-*-step0-3.json` (9 today). Path fields are `null` only when that file does not exist for that continent.
- `view_id` comes from the surface realm view in `world-godscar-atlas.json` whose `continent_record` is `continent:<id>`; a step0-3 continent with no view is a build error.
- `layer_counts` = array lengths of the merged payload (step0-3 `districts`/`nodes`/`transports`; `routes` from step4 when present, else step0-3).
- `shared` lists every other file under `step0-3/`, `step4/`, `step5/` (pilot chain, seam underlays, three-continent canvas/sheet/preview/manifest) with a role, so nothing on disk is unreferenced.
- `files` = sha256 of every referenced file.

`--check` fails (exit 1) when: index missing or not byte-equal to a fresh build; any file under `step0-3/`, `step4/`, `step5/` (recursive) is not in `files`; any `*-vector.json` / `*-vector-underlay.*` exists under `content/studio/maps/`; a referenced file is missing or its sha256 differs.

Pipelines `continent_step0_3_pipeline.py`, `step4_road_pipeline.py`, `step5_map_art_renderer.py` call the index rebuild at exit when they wrote into the canonical `content/studio/maps/*` dir (a `--out-dir` elsewhere, e.g. tests' tmp dirs, does not touch the repo index).

### 2. Legacy removal

- Delete `content/studio/maps/hearthbloom-vector.json` and `hearthbloom-vector-underlay.webp`.
- `step4_road_pipeline.py` reads the 18 Hearthbloom route specs from the legacy file today. Move that `routes` array unchanged to `content/studio/maps/step4/seeds/continent-01-hearthbloom-basin-route-specs.json`; proof = regenerating step4 for the three continents into a tmp dir is byte-identical to the committed step4 JSON.
- Delete `scripts/validate_vector_map.py` (validates only the deleted file; no caller in precheck/tests). Migrate `scripts/tests/hearthbloom-vector-map.test.mjs` to render the index-resolved Hearthbloom payload and assert counts equal the index `layer_counts`.

### 3. Manifest-only consumer

`records.py:_world_atlas_cfg` reads only `world-godscar-atlas.json` + `maps/index.json`. For each index continent it finds the view by `view_id` and sets `view["vector_map"]` = step0-3 doc with `routes` replaced by step4 routes (when present), `underlay_image` = step5 underlay, `step5_image` = step5 art, `layer_counts` = index counts. No hardcoded continent table, no Hearthbloom branch, no `except: pass`: a missing/corrupt atlas, index, or declared file raises (HTTP 500, visible), and a `view_id` not present in the atlas raises.

Painted-mode images stay as they are: their pins/zones are % coordinates on that art, and step5 art is a different (km) projection. The step5 art travels in the payload (`step5_image`) for Slice 2.

Shattered Halo gets a surface view in `world-godscar-atlas.json` (`id: "shattered-halo"`, `continent_record`, no painted `image` — none is authored). `record_map.world_map` keeps a view that has a `vector_map` but no `image`; the frontend opens such a view in vector mode and hides the Painted/Vector toggle. Surface realm label becomes "Surface (9 Regions)".

### 4. Frontend counts

`02c_records_search.js` layer bar labels come from `v.vector_map` array lengths (`districts`, `routes`, `transports`, `nodes`). No other UX change.

### 5. Gate 1 (all fail-closed)

1. `compile_world_maps.py --check` (above) — runs whenever Gate 1 runs the map section; `content/studio/maps/` changes route into it.
2. `scripts/tests/atlas-web-record-map.test.mjs` contract test: for every continent in `index.json` and every `step0-3` file on disk, `build_map("world", …)` has the view with a `vector_map`; step4 routes and step5 underlay present when on disk; payload array lengths equal `layer_counts` and the on-disk files.
3. `precheck.sh` static lint: fail on `(Districts|Roads|Transports|Nodes)\s*\(\d+\)` in `scripts/atlas_world_web/frontend/*.js`; fail on `hearthbloom-vector` anywhere in `scripts/atlas_world_web/`; `content/studio/maps/` added to `EXPLORER_PROBE_PATHS`.
4. `scripts/probes/atlas_records_probe.mjs`: on Hearthbloom and Clockwork Steppe in vector mode, `[data-wa-vlayer]` counts equal the live JSON array lengths, the SVG has >0 district/route/node elements, and the underlay `<image>` href is the step5 underlay (HTTP 200, decodes with `naturalWidth > 0`, never `hearthbloom-vector-underlay.webp`).

### 6. Ops + docs

- `scripts/deploy-local.sh --web-only` = `--skip-server`, except it exits 2 off `release/<v>` (where the web image is never built) instead of deploying nothing.
- `CLAUDE.md`: 3-invariant Producer-Consumer Contract for maps.

## Out of scope

Map-First UX layout (Slice 2); new painted art for Shattered Halo; step4/step5 for the 6 continents that lack them; runtime sha256 verification per request (Gate 1 owns hashes).

## Acceptance criteria

- [ ] `content/studio/maps/index.json` exists, lists all 9 step0-3 continents with view ids, and `python3 scripts/compile_world_maps.py --check` exits 0; it exits 1 when (a) index is edited, (b) an unreferenced file is dropped into `step5/`, (c) a referenced file's bytes change, (d) a `*-vector.json` is added.
- [ ] Each of the 3 map pipelines refreshes `index.json` when writing to its canonical dir and leaves it untouched with a non-canonical `--out-dir`.
- [ ] `hearthbloom-vector.json`, `hearthbloom-vector-underlay.webp`, `validate_vector_map.py` are gone; step4 regeneration of the 3 continents is byte-identical from the seed file.
- [ ] `records.py` contains no continent table, no `hearthbloom-vector`, no `except (OSError, ValueError)` in the atlas path; a corrupt declared file raises.
- [ ] `build_map("world", …)` surface realm has 10 views; Hearthbloom's `vector_map` has 85 routes, the step5 underlay and step5 art; Shattered Halo has a `vector_map`.
- [ ] Frontend layer labels are computed; precheck lint fails on a reintroduced `Roads (18)`.
- [ ] `atlas-web-record-map.test.mjs`, `hearthbloom-vector-map.test.mjs`, `step4-road-pipeline.test.mjs`, `continent-step0-3-pipeline.test.mjs`, `step5-map-art.test.mjs`, `tests/test_studio_web_perspectives.py` pass.
- [ ] `atlas_records_probe.mjs` passes live, including the new vector-map parity checks.
- [ ] Gate 1 passes via `psrw ship --no-deploy`; `./scripts/deploy-local.sh --web-only` rolls out `deployment/atlas-world-web` and `atlas-world.joymify.local.com` serves Hearthbloom with 85 routes and the step5 underlay.

## Review ledger (one fix round)

Fixed: World-tab silent fallback (now `role="alert"` + `/api/record` 500 JSON); index build errors for a view without step0-3 and for step5 art/underlay mismatch; failed builds never overwrite the index; pipelines refresh only on a verified run; `step5_gpt_painterly_pipeline.py` refreshes the index; dotfiles are no longer exempt from the orphan scan; hero portraits read only the atlas (map errors stay on map pages); index paths resolve under the studio dir in use; step4/step5 raise cases tested; `studio-maps-index.test.mjs` automates the `--check` mutations; button tests/probe compare against `index.json` `layer_counts`; Shattered Halo probed live; `verify-atlas-web.sh` checks the served world map against HEAD's index; `explorer_probes` reports SKIP (rc 77) instead of PASS when skipped.

Declined: orphan scan of `maps/` top level, `painted/`, `portraits/` (outside this slice's step0-3/4/5 scope; filed in `docs/superpowers/ideas.md`); `--underlay-dir` refresh in `step5_map_art_renderer.py` (that dir is read-only input, nothing is written there).
