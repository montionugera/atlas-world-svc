---
title: "Wave 6B Pass 2D: C01 topology portal sync (MM-G07) and deterministic Step 0-5 + spatial bundle regen"
id: F-425
from_idea: I-514
status: refined
---

# Wave 6B Pass 2D: C01 Topology Portal Sync (`MM-G07`) + 2-Checkpoint Step 0–5 & Spatial Bundle Regen (`atlas-world-svc`)

- **Task Key:** `TASK-GINA-W6B-PASS2D-TOPOLOGY-SYNC` (`#578`)
- **Target Repo & Base:** `/Users/pasitnusso/workspace/repos/atlas-world-svc` (`release/1.45` @ `6dca43bb`, post `F-424`)
- **Lane:** `content-docs` (single lane, strictly under `content/**` — zero `scripts/`, `tests/`, `contracts/`, `server-rs/`, or `game-client/` edits)
SSoT-Source: /Users/pasitnusso/OpenBot/Shared/plans/continent01-2d-greybox-master-plan.md
SSoT-SHA256: 36d06baccd2fe348183d00d51c232536c113ca8621de8379ce3bd1863e643e7c
- **User-Visible Deliverable:** `None (internal-only) (synced)` — aligns L0 `kettle-whistle-viaduct` portal coordinates `[10.752, 4.968] -> [11.52, 5.498]` (already allowlisted in `F-422` at SHA `7fe3ba57...`) and deterministically regenerates derived Step 0–5, studio index, and spatial bundle artifacts under `content/` via a strict 2-checkpoint flow with genuine Alle Step 0–1 re-attestation to close `MM-G07`; zero client/UI/3D/external-API work; `HOLD #428` strictly preserved.
- **Code-Feasibility:** `content/studio/world-topology.json:1-40` (`border_portals[0]` `kettle-whistle-viaduct`), `content/studio/maps/world-gate-waivers.json:1-8` (`baseline_inputs.world_topology_sha256`), `content/studio/maps/step0-3/continent-01-hearthbloom-basin-step0-3.json:1-15`, `content/studio/maps/step4/continent-01-hearthbloom-basin-step4.json:1-15`, `content/studio/maps/qa-verdicts/step0_1_falsifier_continent-01-hearthbloom-basin.json:1-25`, `content/studio/maps/step5/three-continents-step5-manifest.json:70-85`, `content/generated/world-spatial-bundle.json:3305-3320`.
- **Riskiest-Assumption:** `step5_map_art_renderer` unconditionally runs `require_step0_1_gate_pass()`, which validates `content/studio/maps/qa-verdicts/step0_1_falsifier_{c01,c02,c04}.json` against live `world-topology.json` and `step0-3/*.json` SHA-256s; therefore Step 5 cannot run until Alle independently verifies the 3 byte-identical Step 0–1 compare panels (`2814735f`, `28aaac6f`, `2bd214cc`) on disk after Checkpoint 1 and issues a genuine `verifier_message_id` authorizing the 3 `step0_1_falsifier_*.json` hash updates.

## Objective & Scope (Strictly `content-docs` Lane, 2-Checkpoint Execution)

Close `MM-G07` on `content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json` by moving `kettle-whistle-viaduct` on the C01/C02 border to `[11.52, 5.498]` in `content/studio/world-topology.json` and regenerating all deterministic downstream artifacts under `content/` in two strict checkpoints inside one `F-425` worktree (zero forged verdicts, zero gate bypass).

### Checkpoint 1 — Topology + Step 0–4 Regen (Pause for Alle Step 0–1 Re-Attestation)
1. **Update `content/studio/world-topology.json`:**
   - Mutate ONLY `border_portals[0]` (`id == "kettle-whistle-viaduct"`): change `world_xy_km` from `[10.752, 4.968]` to `[11.52, 5.498]`.
   - Serialize with `json.dumps(topo, indent=2, sort_keys=True) + "\n"`.
   - Verify exact SHA-256 == `7fe3ba57a0f1ffb6029195c70a8da655a3615cbcf6fa072c0a91424dd28a6db2`.
2. **Update `content/studio/maps/world-gate-waivers.json`:**
   - Update ONLY `baseline_inputs.world_topology_sha256` to `7fe3ba57a0f1ffb6029195c70a8da655a3615cbcf6fa072c0a91424dd28a6db2` (keep `waivers: []` empty and canonical JSON formatting).
3. **Regenerate Step 0–3 (`content/studio/maps/step0-3/`):**
   - Run the deterministic Step 0–3 pipeline (`--all-surface`) to refresh all 9 surface continents (`continent-01`..`continent-09`) with `topology_sha256 = 7fe3ba57...`.
   - Verify new Step 0–3 SHAs for C01, C02, C04 and confirm all 3 Step 0–1 compare panels remain byte-identical (`2814735f`, `28aaac6f`, `2bd214cc`).
4. **Regenerate Step 4 (`content/studio/maps/step4/`):**
   - Run the deterministic Step 4 road pipeline (`--three-continents`) to refresh `continent-01`, `continent-02`, and `continent-04` routes/manifests so `kettle-whistle-viaduct` endpoints meet at `[11.52, 5.498]` within `<= 0.01 m` and carry updated `topology_sha256` + `step0_3_sha256`.
5. **STOP Checkpoint 1 & Commit WIP on `feat/F-425`:**
   - Do **NOT** edit any `qa-verdicts/*.json` file yet and do **NOT** run Step 5 yet.
   - Commit Checkpoint 1 cleanly on `feat/F-425` and report the commit SHA + exact C01/C02/C04 Step 0–3 SHAs so Gina can request Alle's independent Step 0–1 re-attestation (`verifier_message_id`).

### Checkpoint 2 — Alle-Authorized Step 0–1 Verdict Sync + Step 5 Composite + Bundle Regen (Runs ONLY After Alle Re-Attestation)
6. **Apply ONLY Alle's Authorized `step0_1_falsifier_*.json` Updates Verbatim:**
   - Update ONLY the 3 Step 0–1 falsifier files (`content/studio/maps/qa-verdicts/step0_1_falsifier_{continent-01-hearthbloom-basin,continent-02-clockwork-steppe,continent-04-verdant}.json`) with the exact `verifier_message_id` and `checked_references` (`world-topology.json` `7fe3ba57...` + the 3 new Step 0–3 SHAs) issued by Alle after inspecting Checkpoint 1 on disk.
7. **Regenerate Step 5 Deterministic Composite (`content/studio/maps/step5/`):**
   - Run unmodified `step5_map_art_renderer` with `--underlay-dir content/studio/maps/step5` (re-compositing existing painterly underlays locally via PIL; passes real `require_step0_1_gate_pass()` with zero external API/GPT calls) so `three-continents-step5-manifest.json` carries updated `topology_sha256`, `step0_3_sha256`, and `step4_sha256`.
8. **Regenerate Studio Index & Spatial Bundle:**
   - Run `compile_world_maps` with `--studio-index` (refreshes `content/studio/maps/index.json`).
   - Run `compile_world_maps` with `--emit-spatial-bundle` (refreshes `content/generated/world-spatial-bundle.json`, updating `lineage.topology_sha256 = 7fe3ba57...` and `kettle-whistle-viaduct = [11.52, 5.498]`, while preserving C01 `master_map_sha256 = 15137f8e984a7cb8d9a16e761a1cd18296ae89b4a4a338d4ed7704f77dd3c25d`).
9. **Run Full Verification + Gate 1 and Commit Checkpoint 2 on `feat/F-425`.**

### Explicit Out-of-Scope (HARD GUARD)
- **NO** edits to `content/studio/maps/qa-verdicts/aios_falsifier_step5.json` or `content/studio/maps/qa-verdicts/vision_qa_step5_*.json` (Step 5 visual re-attestation stays deferred under `HOLD #428`).
- **NO** self-authored or unapproved edits to `step0_1_falsifier_*.json` (Checkpoint 2 writes ONLY Alle's exact authorized payload + `verifier_message_id`).
- **NO** edits to `content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json` (must remain verbatim SHA `589f4141...` / canonical SHA `15137f8e...`).
- **NO** edits to `scripts/**`, `tests/**`, `contracts/**`, `server-rs/**`, `game-client/**`, or `content/schemas/**`.
- **HOLD #428 intact:** zero GLB/3D/Blender/Godot/external-API work; zero Step 5 visual promotion.

## Pipeline Reconciliation

Reconciled against `docs/map-pipeline-checklist.md`:

| Stage | Disposition | Notes |
|---|---|---|
| L0 World Topology (`world-topology.json`) | Upgrade | Move `kettle-whistle-viaduct` `[10.752, 4.968] -> [11.52, 5.498]` (SHA `7fe3ba57...`). |
| World Gate Waivers (`world-gate-waivers.json`) | Upgrade | Sync `baseline_inputs.world_topology_sha256` to `7fe3ba57...` (`waivers: []` unchanged). |
| Step 0–3 Continent Maps (9 surface continents) | Upgrade | Deterministic regen (`--all-surface`) in Checkpoint 1; C01/C02/C04 compare panels byte-identical. |
| Step 0–1 Falsifier Verdicts (`step0_1_falsifier_{c01,c02,c04}.json`) | Upgrade | Re-attested independently by Alle between Checkpoint 1 and Checkpoint 2 with genuine `verifier_message_id`. |
| Step 4 Continent Road Maps (C01, C02, C04) | Upgrade | Deterministic regen (`--three-continents`) in Checkpoint 1 so viaduct routes meet at `[11.52, 5.498]`. |
| Step 5 Deterministic Composite (`three-continents-step5-*`) | Upgrade | Local PIL re-composite over existing underlays in Checkpoint 2 after real `require_step0_1_gate_pass()`; `aios_falsifier_step5.json` & `vision_qa_step5_*.json` untouched. |
| Studio Index & Spatial Bundle (`maps/index.json`, `world-spatial-bundle.json`) | Upgrade | Deterministic regen in Checkpoint 2 preserving C01 `master_map_sha256` (`15137f8e...`). |
| C01 Master Map (`maps/master/continent-01-hearthbloom-basin.master-map.json`) | Keep | Untouched verbatim; `MM-G07` flips to PASS (`34 PASS, 4 SKIP, 1 FAIL [MM-K04], 0 WARN`). |
| 3D Client & External Art | Keep | Untouched (`HOLD #428`). |

## Mandatory Guardrails (Alle §4 Preflight — `Audy-Preflight: PASS 0c991cf1`)

- **G1 (Strict Checkpoint 1 Hard-Stop):** Checkpoint 1 MUST commit ONLY `world-topology.json` (`7fe3ba57...`), `world-gate-waivers.json`, Step 0–3 (`--all-surface`), and Step 4 (`--three-continents`), then HARD-STOP with ZERO `qa-verdicts/**` edits and ZERO Step 5 runs until Alle verifies disk truth and issues a genuine `verifier_message_id`.
- **G2 (Verbatim Alle-Authorized Checkpoint 2):** Checkpoint 2 writes ONLY Alle's exact authorized `step0_1_falsifier_{c01,c02,c04}.json` updates verbatim (zero edits to `aios_falsifier_step5.json`, `vision_qa_step5_*.json`, or `step0_1_compare_*.png`) and runs unmodified `step5_map_art_renderer` (no bypass or monkeypatch of `require_step0_1_gate_pass`).
- **G3 (Sync Layout Blueprints in Checkpoint 2):** In Checkpoint 2 Step 7, run BOTH the Step 5 map art renderer (`--underlay-dir content/studio/maps/step5`) AND its `--layout-blueprint` mode (pure local PIL) before `--studio-index` so `*-layout-blueprint.png` stays synced with `[11.52, 5.498]` and `maps/index.json`.
- **G4 (Strict `content-docs` Scope & `HOLD #428`):** Strictly `content/**` only (`validate_org.py check-diff --lane content-docs`), `continent-01-hearthbloom-basin.master-map.json` untouched (`589f4141...` / canonical `15137f8e...`), zero 3D/GLB/external-API/Step 5 visual promotion (`HOLD #428`).

## Verification Commands (All Must Pass After Checkpoint 2)

1. Confirm `shasum -a 256 content/studio/world-topology.json` == `7fe3ba57a0f1ffb6029195c70a8da655a3615cbcf6fa072c0a91424dd28a6db2` and `content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json` is unmodified.
2. Run `WORLD-01..06` topology gates + `compile_world_maps --check` -> 0 errors.
3. Run the master-map validator (`--stage draft` with live topology and `--repo-root .`) -> **34 PASS, 4 SKIP (`MM-S07, MM-S08, MM-R06, MM-L06`), 1 FAIL (`MM-K04`), 0 WARN** (`MM-G07` and `MM-K03` both **PASS**).
4. Run Python test suites (`test_world_topology_gates`, `test_l0_derived_map_pipeline`, `test_early_map_parity`, `test_validate_master_map`), spine content gate (`--only=spine`), world digest check (`--check`), and full Gate 1 -> all PASS.
5. Confirm `validate_org.py check-diff --lane content-docs` passes (strictly `content/**` files, `aios_falsifier_step5.json` & `vision_qa_step5_*.json` untouched, `dirty=0`).
