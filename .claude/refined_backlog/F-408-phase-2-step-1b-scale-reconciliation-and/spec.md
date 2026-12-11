---
title: "Phase 2 step 1B: scale reconciliation and 12-file contract bundle (contracts v1.0.0)"
id: F-408
status: refined
from_idea: I-496
---

# Phase 2 step 1B: scale reconciliation and 12-file contract bundle (contracts v1.0.0)

Source of truth: TASK-ATLASWORLD-3-REPO-SPLIT-P2S1B brief (owner-approved 2026-12-10).

## Problem

`world_history_and_concept.json` says 0.15 m stair risers and 0.35 m grass; `walkable-contract.json` says 0.22 m for both.
The repos split from this one have no single hash to pin the shared contract files to.

## Why now

Phase 2 steps 2-4 (shadow parity in the character and map forges) need `contracts/v1.0.0`.

## Sketch

Reconcile the two scale values to 0.22 m, hash exactly 12 static contract files into `contracts/bundle-sha256.json`
(`manifest.json` excluded to avoid a hash cycle), and check freshness from `tests/contract-*.test.mjs`.

## Acceptance criteria

- [ ] `max_stair_riser_meters` and `max_grass_height_meters` are 0.22, matching `walkable-contract.json`, and the prose agrees.
- [ ] `mapkit-baked-map.schema.json` accepts an optional `contractsBundleSha256` (64 hex chars).
- [ ] `node scripts/generate_contracts_bundle.mjs --check` exits 0 on a fresh bundle and 1 on drift or a missing file.
- [ ] `tests/contract-scale-consistency.test.mjs` passes inside Gate 1.

## Acceptance evidence

- [ ] Output of the `--check` run, the two `node --test` suites, and Gate 1.
