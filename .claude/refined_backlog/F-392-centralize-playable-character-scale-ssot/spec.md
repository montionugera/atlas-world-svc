---
title: "Centralize playable character scale SSoT in asset-forge"
id: F-392
status: refined
from_idea: I-479
---

# Centralize playable character scale SSoT in asset-forge

## Problem

Deprecated heights (0.94, 1.05, 1.10, 1.65, [0.90, 1.20], [1.6, 2.0]) and the legacy chibiPlayer kind are hardcoded across the studio validator, map compiler, Observatory web, atelier/asset-forge (forge.config.json, six builder scripts, docs) and server-rs race hitboxes.

## Decision (owner GO 2026-12-09, supersedes 2026-10-31)

Scale law upgraded to 1.10-1.60 m, reference 1.40 m, per-race heights dwarf 1.15, furral 1.20, human 1.40, lunar 1.40, dark_lunar 1.40, orc 1.58; boss floor 7 x 1.40 = 9.80 m; counters 0.75-0.95 m. Brief: `TASK-ATLASWORLD-SCALE-SSOT-STEP1`.

## Sketch

ONE SSoT: `content/studio/world_history_and_concept.json#character_scale_law`. `scripts/lib/scale_anchor.py` is a thin stdlib reader; Python validators, map compiler and builders import it. forge.config.json `playerScaleAnchor` / `kinds.mvpBoss` and server-rs `races.rs` mirror it, guarded by parity tests. Step 1 keeps a transitional validator floor of 0.90 m on pipelineCharacter/h1Vrm so the three shipped legacy NPCs stay green; Step 2 (separate feature) rescales them and touches game-client/** and tools/town_pipeline_v3/**, which Step 1 never edits.

## Acceptance criteria

- [ ] character_scale_law carries range [1.10, 1.60], reference 1.40, race_heights_m, boss min 9.80, counters [0.75, 0.95]
- [ ] scale_anchor.py exports HEIGHT_RANGE_M, HEIGHT_MIN_M, HEIGHT_MAX_M, REFERENCE_HEIGHT_M, BOSS_MIN_HEIGHT_M, COUNTER_HEIGHT_RANGE_M, RACE_HEIGHTS_M, get_race_height_m with no height literals
- [ ] 98 non-mystery nodes, 13 ground palettes, biome catalog and 44 compiled maps carry [1.1, 1.6] / 0.85 m counters
- [ ] No hardcoded default=0.94, "height_meters": 0.94 or BODY_TOP_M = 1.10 in asset-forge/scripts/*.py; chibiPlayer kind removed
- [ ] Three-way parity test: law == forge.config.json == races.rs hitbox_height_m
- [ ] validate_studio_hierarchy.py, compile_world_maps.py --check, asset-forge npm test, cargo test --lib content:: and precheck.sh all pass
