---
title: "Retire old race + town names in lore prose and world-graph nodes"
id: F-245
status: refined
from_idea: I-264
---

# Retire old race + town names in lore prose and world-graph nodes

## Problem

The Hearthbloom Basin (`continent-01-hearthbloom-basin`) studio nodes, district prose, runtime map manifest, explorer frontend JS, atelier panels, and `server-rs` race profiles still display legacy working town names (`Lantern Hollow`, `Root-Train Roundhouse`, `Porcelain Loom Sanctuary`, `Draft-Kiln Post`, `Cinnamon-Mill Haven`, `Carillon Hearth Belfry`) instead of the locked canon town names in `content/studio/canon/glossary.json` (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`, `Daro Post`, `Tava Fair`, `Silme Echo`). As a result, `record_map.py` renders outdated town labels on both the Hearthbloom painted map and schematic views, `check_canon_names.mjs` does not guard against the retired town names, and `build/catalog.sqlite` search/records disagree with the canon glossary.

## Why now

`F-231` (`I-316`), `F-233` (`I-318`), `F-236` (`I-321`), `F-237` (`I-322`), `F-239` (`I-324`), and `F-243` (`I-328`) all explicitly deferred town-node renaming to `I-264`. Subsequent route/gate fixes (`Porcelain Cradle` ↔ `Kilnwatch` via `Lotus Kiln Rim`) and Step 5 final map specification require canonical town names on the live map and Game DB first.

## Goal

Update all 6 Hearthbloom Basin starter town display names and their stale prose, UI, runtime manifest, atelier, canon glossary (`retired_names` + `canon-card.md`), and `server-rs` references to the canonical names in `content/studio/canon/glossary.json` while keeping every `node.id`, `map_id`, `portal_id`, `zone-town-*` key, and `"root-train"` transit reference stable.

## Architecture

Follow `docs/superpowers/decisions/2026-11-07-own-vocabulary-glossary.md` §6 ("display names changing first, while stable ids such as `lantern-hollow` stay until a migration plan exists"). Update the 36 source JSONs under `content/studio/`, append the retired town names (excluding `"Root-Train"`, which names the banyan-root railway transit) to `content/studio/canon/glossary.json:retired_names` and regenerate `content/studio/canon/canon-card.md` via `node scripts/canon_card.mjs`, recompile `content/maps/_manifest.runtime.json` via `scripts/compile_world_maps.py`, update hardcoded town-name labels in `scripts/atlas_world_web/frontend/` JS, `scripts/probes/atlas_ux_probe.py`, `atelier/atlas-world-panels/`, and `server-rs/src/content/races.rs` + `server-rs/tests/it/mmo_engine_e2e_test.rs` (preserving `id` and `map_id`), and verify `build/catalog.sqlite` via `scripts/build_catalog_db.py`.

## Sketch

1. **Rename the 6 Hearthbloom town node `name` fields (keeping `id` and `map_id` unchanged):**
   - `town-lantern-hollow`: `Lantern Hollow` → `Maro Bell`
   - `town-root-train-roundhouse`: `Root-Train Roundhouse` → `Ondo Kiln`
   - `town-porcelain-loom-sanctuary`: `Porcelain Loom Sanctuary` → `Linde Glaze`
   - `town-draft-kiln-post`: `Draft-Kiln Post` → `Daro Post`
   - `town-cinnamon-mill-haven`: `Cinnamon-Mill Haven` → `Tava Fair`
   - `town-carillon-hearth-belfry`: `Carillon Hearth Belfry` → `Silme Echo`
2. **Update stale town-name strings in studio data and canon guard:** `content/studio/continents/continent-01-hearthbloom-basin.json`, `content/studio/districts/continent-01-hearthbloom-basin/*.json` (7 files), `content/studio/nodes/continent-01-hearthbloom-basin/**/*.json` (25 files), `content/studio/world_history_and_concept.json`, `content/studio/game-systems.json`, `content/studio/map_feature_layers.json`, append the 8 retired town strings (`"Lantern Hollow"`, `"Root-Train Roundhouse"`, `"Porcelain Loom Sanctuary"`, `"Draft-Kiln Post"`, `"Cinnamon-Mill Haven"`, `"Carillon Hearth Belfry"`, `"Porcelain Loom"`, `"Carillon Belfry"`) to `content/studio/canon/glossary.json:retired_names`, regenerate `content/studio/canon/canon-card.md` with `node scripts/canon_card.mjs`, and regenerate `content/maps/_manifest.runtime.json` with `python3 scripts/compile_world_maps.py`.
3. **Update stale town-name strings in web frontend JS, atelier, probe, and `server-rs`:** `scripts/atlas_world_web/frontend/{02b_cartography_pipeline,03_engines_ol_and_3d,06_world_and_submap_atlas,07_studio_perspectives_views}.js` (no `.html`/`.css` edits), `scripts/probes/atlas_ux_probe.py`, `atelier/atlas-world-panels/js/{lore-model,zone-bgm}.mjs`, `atelier/atlas-world-panels/tests/concept-arts.test.mjs`, `server-rs/src/content/races.rs` (`home_town_name`), and `server-rs/tests/it/mmo_engine_e2e_test.rs`.

## Out of scope

- Changing `node.id` (`town-lantern-hollow`, etc.), `map_id`, `portal_id`, `zone-town-*` keys, or `"root-train"` railway transit terminology (deferred per 2026-11-07 ADR §6).
- Modifying `.html` or `.css` files (map UI overlap fix is a separate feature).
- Editing `content/studio/t_shaped_world_atlas.json` (stays in `check_canon_names.mjs` `BASELINE`) or historical `docs/superpowers/` archive specs.
- Modifying `scripts/tests/fixtures/studio/sergeant-asset-record.json` or `pull-manifest.json`.

## Acceptance criteria

- [ ] All 6 C01 `town-*.json` nodes carry the exact canonical `name` from `glossary.json` (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`, `Daro Post`, `Tava Fair`, `Silme Echo`) while `id` and `map_id` remain unchanged.
- [ ] `content/studio/canon/glossary.json:retired_names` includes the 8 retired town strings (excluding `"Root-Train"`) and `content/studio/canon/canon-card.md` is regenerated via `node scripts/canon_card.mjs`.
- [ ] Zero unretired old town display names remain across `content/studio/nodes/continent-01-hearthbloom-basin/`, `content/studio/districts/continent-01-hearthbloom-basin/`, `content/studio/continents/continent-01-hearthbloom-basin.json`, `content/studio/world_history_and_concept.json`, `content/studio/game-systems.json`, `content/studio/map_feature_layers.json`, `content/maps/_manifest.runtime.json`, `scripts/atlas_world_web/frontend/`, `atelier/atlas-world-panels/`, and `server-rs/`.
- [ ] `python3 scripts/compile_world_maps.py --check`, `python3 scripts/validate_studio_hierarchy.py --check`, and `node scripts/check_canon_names.mjs` all exit 0.
- [ ] `python3 scripts/build_catalog_db.py` populates `build/catalog.sqlite` with all 6 canonical town names in `records` and `races_catalog` and zero old town names in `records` (`kind IN ('node', 'studio_map')`).
- [ ] Python unit tests (`tests/test_validate_studio_hierarchy.py`, `tests/test_record_map.py`, `tests/test_studio_web_perspectives.py`), Node tests (`atelier/atlas-world-panels/tests/*.test.mjs`, `scripts/tests/...`), and Rust gates (`cd server-rs && cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test`) all pass cleanly.
