# F-245 Implementation Plan — Retire old town names in lore prose, world-graph nodes, frontend, and server-rs

## Steps

1. **Update 6 C01 Town Nodes (`name` + prose; preserve `id`, `map_id`, `portal_id`, `biome_palette`)**
   - `town-lantern-hollow.json` -> `Maro Bell`
   - `town-root-train-roundhouse.json` -> `Ondo Kiln`
   - `town-porcelain-loom-sanctuary.json` -> `Linde Glaze`
   - `town-draft-kiln-post.json` -> `Daro Post` (and `Daro Post Masons`)
   - `town-cinnamon-mill-haven.json` -> `Tava Fair`
   - `town-carillon-hearth-belfry.json` -> `Silme Echo`
2. **Update C01 Hunting/Dungeon Nodes, Districts, Continent, Systems, Map Layers & World History**
   - 19 C01 hunting/dungeon node files, 7 C01 district files, `continent-01-hearthbloom-basin.json`, `game-systems.json`, `map_feature_layers.json`, `world_history_and_concept.json` (preserve `"root-train"` transit terms and `zone-town-*` keys).
3. **Update Canon Retired Names & Regenerate Derived Artifacts**
   - Append the 8 retired town strings (excluding `"Root-Train"`) to `content/studio/canon/glossary.json:retired_names`.
   - Regenerate `content/studio/canon/canon-card.md` via `node scripts/canon_card.mjs`.
   - Regenerate `content/maps/_manifest.runtime.json` via `python3 scripts/compile_world_maps.py`.
4. **Update Non-`content/` Frontend JS, Probes, Atelier & `server-rs`**
   - `scripts/atlas_world_web/frontend/{02b_cartography_pipeline,03_engines_ol_and_3d,06_world_and_submap_atlas,07_studio_perspectives_views}.js`
   - `scripts/probes/atlas_ux_probe.py`
   - `atelier/atlas-world-panels/js/{lore-model,zone-bgm}.mjs` and `atelier/atlas-world-panels/tests/concept-arts.test.mjs`
   - `server-rs/src/content/races.rs` (`home_town_name`) and `server-rs/tests/it/mmo_engine_e2e_test.rs`
5. **Verify**
   - Run `validate_studio_hierarchy.py --check`, `compile_world_maps.py --check`, `check_canon_names.mjs`, `build_catalog_db.py` (+ SQLite check), Python unit tests, Atelier & Scripts Node tests, Rust fmt/clippy/test, and stale-name grep audit.
