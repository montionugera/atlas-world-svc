# Plan — I-397 World map pipeline → Game DB auto-sync

Goal (verbatim from brief): Eliminate silent drift between the World Map generation pipelines and the Game DB Web by establishing a single generated manifest (`content/studio/maps/index.json`), removing hardcoded continent maps / legacy shadow files / silent `except: pass` fallbacks, enforcing 4 fail-closed Gate 1 checks, and auto-refreshing local `atlas-world-web` cleanly on ship/promote.

Each task: test first, implement, run the named check.

1. **Seed move + legacy delete (producer side).** Copy `hearthbloom-vector.json#routes` to `step4/seeds/continent-01-hearthbloom-basin-route-specs.json`; point `step4_road_pipeline.py` at it; regenerate `--three-continents` into tmp and `cmp` against committed step4 JSON. Delete the two legacy files and `validate_vector_map.py`.
   Check: `cmp` ×3, `node --test scripts/tests/step4-road-pipeline.test.mjs`.
2. **Index builder.** `build_studio_maps_index()` / `check_studio_maps_index()` + `--studio-index` in `compile_world_maps.py`; generate `index.json`. Add Shattered Halo surface view to `world-godscar-atlas.json`.
   Check: `compile_world_maps.py --check` green, then each of the 4 mutations (spec AC1) red.
3. **Pipeline hooks.** Rebuild index at exit in the 3 pipelines when the out dir is canonical.
   Check: run each with tmp `--out-dir` → index unchanged; step5/step0-3 tests green.
4. **Consumer.** Rewrite `_world_atlas_cfg`; `record_map.world_map` keeps image-less vector views; frontend dynamic counts + vector-only view.
   Check: contract test in `atlas-web-record-map.test.mjs` (written first, red on old code), migrated `hearthbloom-vector-map.test.mjs`, `tests/test_studio_web_perspectives.py`.
5. **Gate wiring.** precheck lint + denylist + `EXPLORER_PROBE_PATHS`; probe vector parity checks; `deploy-local.sh --web-only`; CLAUDE.md contract.
   Check: lint red on injected `Roads (18)`; probe live on :8788 from the worktree.
6. **Review + ship.** One consolidated independent review (correctness + silent failures), one fix round; `psrw ship --no-deploy`; `deploy-local.sh --web-only`; live probe against `atlas-world.joymify.local.com`.
