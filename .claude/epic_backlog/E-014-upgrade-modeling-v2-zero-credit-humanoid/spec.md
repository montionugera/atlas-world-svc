---
title: "Upgrade Modeling V2: Zero-Credit Humanoid & Creature 3D Pipeline + Godot QA Hardening"
id: E-014
status: epic
---

# Upgrade Modeling V2: Zero-Credit Humanoid & Creature 3D Pipeline + Godot QA Hardening

Productionize the completed **M1–M5 `$0`-Credit 3D Pipeline Research** into versioned authoring, rigging, 5-tier scaling, and cloud/local GPU tooling across `atlas-3d-plan` and `atlas-world-svc`, close every open Humanoid/Godot/QA caveat surfaced during the spike, and ship a verified pilot asset set into `game-client/assets/`.

## Research Baseline & Verified Provenance

The preceding M1–M5 research spike passed **`VICTORY CONFIRMED`** with **`$0` paid credits** (`0` Meshy credits, `0` OpenAI API credits, `0` AGY `image-generator` calls), `8` verified `.glb` prototypes (`15/15` creature `walk`/`run`/`attack`/`death` checks passing), and clean `atlas-world-svc` (`main`) working trees:

- **Comparative Report & Pointer Artifact:**
  - `/Users/pasitnusso/.gemini/antigravity-cli/brain/f5e7ad46-5671-4574-8de8-01f9267945e3/scratch/prototypes/FINAL_COMPARATIVE_REPORT_TH.md`
  - `/Users/pasitnusso/.gemini/antigravity-cli/brain/cd2d94b9-d9e4-48d7-a1aa-501d69c1ba5a/atlas_3d_pipeline_web_artifact.md` (pointer to the ephemeral local web explainer at `/tmp/ps-commu/atlas-3d-pipeline-guide`)
- **Verified Prototype Scripts (`/Users/pasitnusso/.gemini/antigravity-cli/brain/f5e7ad46-5671-4574-8de8-01f9267945e3/scratch/prototypes/`):**
  - `m1_humanoid/h1_vroid/build_h1.py`, `m1_humanoid/h2_unirig/build_h2.py`, `m1_humanoid/h3_local_proxy/build_h3.py`
  - `m2_creature_ik/scripts/run_pipeline_c1.py`, `m2_creature_ik/scripts/c1_stage1_skin.py`, `m2_creature_ik/scripts/c1_stage2_rig_anim.py`
  - `m3_creature_unirig/build_frost_wolf_c2.py`, `m3_creature_unirig/build_frost_wolf_c3_normal.py`, `m3_creature_unirig/build_rift_dragon_c2.py`, `m3_creature_unirig/pre_normalize.py`, `m3_creature_unirig/qa_runner.py`
  - `m4_colab_tools/atlas_world_cloud_fallback.ipynb`, `m4_colab_tools/blender_postprocess_colab.py`, `m4_colab_tools/COLAB_KAGGLE_PLATFORM_COMPARISON.md`, `m4_colab_tools/CHATGPT_TURNAROUND_AND_NOTEBOOKLM_SOP.md`, `m4_colab_tools/MONT_PC_ANYTOP_HUNYUAN_FEASIBILITY.md`

## Outcome

A production-ready, zero-credit 3D Humanoid (`H1` VRoid modular, `H2` UniRig fallback, `H3` pure-local proxy) and Creature (`C1` pure-CPU IK/FLOOR, `C2` UniRig+IK/FLOOR, `C3` Blender 5-tier downgrade) pipeline spanning `atlas-3d-plan` and `atlas-world-svc` (`release/1.37`) that:

1. Promotes all M1–M4 prototype builders and Colab T4 / `mont-pc` automation into versioned CLI entrypoints with deterministic regression tests (`atlas-3d-plan/tests/`), persistent OAuth tooling (`atlas-3d-plan/bin/colab-login`), and a **fail-closed `E-014` guard in `scripts/epic-check.sh`**.
2. Fixes all identified Godot 4.7 runtime bugs (`SecondarySpringPhysics.cs`, hair-only `EntityView.cs` cutout exclusion), QA toolchain gaps (`Probe.cs`, `quad_check.py`, `check_anim_physics.py`, `sign_mob_review.py`), Humanoid M1 loop/weapon/skirt gaps (`H1`/`H2`/`H3`), and `frost_wolf_c2` 101-sample interpolated attack strain (`<= 15.0%`).
3. Operationalizes NotebookLM (`15`-doc lore/spec pack) + ChatGPT (`gpt-image-1.5` via `bin/gpt-draw --backend auto` + `head_ratio.py compare --tol 0.12`) → geometric `UniRig` bone auto-mapper + starter extra `bodyPlan` donor animation fixtures (`arachnid`, `serpent`), and promotes `1` complete 5-tier Creature family (`frost_wolf`) + `1` equipped Humanoid pair (`H1` VRoid + `H3` Mob) cleanly into `atlas-world-svc/game-client/assets/`.

## Cross-Repo Boundary & Non-Negotiable Architecture Laws

### 1. Two-Repo Ownership Split & Git Hygiene
- **`atlas-3d-plan` (`/Users/pasitnusso/asset-studio-private/atlas-3d-plan`, outside `ps-release-workflow`):**
  Owns offline CLI authoring, rigging, animation, bone-mapping, and 5-tier downgrade tools (`bin/`, `tools/`), versioned unit/dry-run regression tests (`tests/`), Colab fallback notebook (`atlas_world_cloud_fallback.ipynb`) + Blender postprocessor (`blender_postprocess_colab.py`), persistent `bin/colab-login`, and offline QA/probe tooling (`tools/quad_check.py`, `tools/check_anim_physics.py`, `tools/sign_mob_review.py`, `logs/quad-ingame-probe/Probe.cs`).
  - **Dirty Tree & Commit Scoping Law:** `atlas-3d-plan` currently contains untracked tools and unrelated dirty `master` edits (`ratchet/baseline.json`, `tools/blender_maro_m6_houses.py`, `tools/m6_core.py`). Workers MUST stage only named Upgrade Modeling V2 paths explicitly — NEVER run blind `git add -A` or modify unrelated dirty files.
  - **Verification Boundary:** Because `ps-release-workflow`'s `lib/epic_gate.py` runs `scripts/epic-check.sh` inside a detached snapshot of `atlas-world-svc` without `atlas-3d-plan`, `atlas-3d-plan` changes are gated by explicit regression suites and recorded receipts in `atlas-3d-plan/tests/` prior to Slice promotion; `scripts/epic-check.sh` checks `atlas-world-svc` invariants + recorded pilot assets/tests on `release/1.37`.
- **`atlas-world-svc` (`/Users/pasitnusso/workspace/repos/atlas-world-svc`, governed by `ps-release-workflow` on `release/1.37`):**
  Owns Godot 4.7 runtime client fixes (`game-client/src/World/SecondarySpringPhysics.cs`, `game-client/src/World/EntityView.cs`), asset promotion & manifest contracts (`game-client/assets/`, `game-client/assets/manifest.json`, `atelier/asset-forge/forge.config.json`, `atelier/asset-forge/validate.mjs`, `atelier/rig-reference/`), skill contracts (`.agents/skills/creature-monster-3d/SKILL.md`, `.agents/skills/godot-asset-integration/SKILL.md`), and Gate 1 / Epic checks (`scripts/precheck.sh`, `scripts/epic-check.sh`, `.agents/skills/godot-asset-integration/scripts/audit_godot_imports.py`, `scripts/check_asset_manifest.mjs`, `scripts/studio-pull.mjs`).
  - **Gate 1 Worktree Cache Law:** `scripts/precheck.sh:527-552` enforces `studio_pull_required` and forbids `ATLAS_SKIP_STUDIO=1`; Slice 2/3 feature worktrees running `psrw ship` / `scripts/precheck.sh` MUST have Asset Studio reachable (or valid credentials / pre-populated `game-client/studio-cache/`).

### 2. Hardware, Storage & License Laws
- **`mont-pc` (`2x RTX 3090 24 GiB`, Tailscale SSH `mont@100.66.190.100`):**
  Always pin `CUDA_VISIBLE_DEVICES=1` (`23.60 GB` free vs GPU 0 shared with ComfyUI), use `spike_skin_noflash.yaml` to avoid fp16 `NAN_OUT`, and redirect `HF_HOME`, `UV_CACHE_DIR`, `PIP_CACHE_DIR`, `TEMP`, and `TMP` to **`F:\spikes\`** (`1,199.41 GB` free). **NEVER** write caches or temporary downloads to `C:\` (`10.37 GB` free).
- **Google Colab Free T4 (`15,360 MiB`, `sm_75`) & Cloud Fallbacks:**
  Colab Free T4 runs **`UniRig` only** after pre-decimating `< 20,000` triangles (`15,000` tris target) with all 4 T4 fixes (`MHA_SHIM`, `16-mixed`/`32-true`, `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1`, `/opt/unirig_venv` Python 3.11 + subprocess stage isolation) — **NEVER** run `TRELLIS.2-4B` on T4 or Kaggle `2x T4`. Route cloud `TRELLIS.2-4B` to **Colab Pro L4 (`24 GB`, `~$0.15–0.17/hr`)** and >90 min T4 batch runs to **Kaggle Free `2x T4` (`30 hr/wk`, `/kaggle/working/` `20 GB`)**. Local CLI automation uses `google-colab-cli==0.8.0` (`colab`, installed via `uv tool install --python /opt/homebrew/bin/python3.13 google-colab-cli` on Apple Silicon — not `pip3`) and requires owner Google OAuth once via persistent `atlas-3d-plan/bin/colab-login` (migrated from volatile `/tmp/colab-login.sh`).
- **Commercial License & Tooling Bans:**
  - **NEVER** integrate `AnyTop` (Truebones Zoo Non-Commercial license).
  - **NEVER** integrate `Hunyuan3D-2.1` (Tencent Community License EU/UK/KR + MAU restrictions; redundant with MIT `TRELLIS.2-4B`).
  - **NEVER** use AGY `image-generator` or `--backend api` for 2D turnarounds — always use `bin/gpt-draw --backend auto` (`codex` -> `browser`).
  - Keep `1 unit = 1 metre` (`docs/unit-contract.md`), `42°` Edge Split for faceted stone/crystal creatures, and exact-pose world-space IK/`FLOOR` animation constraints.

### 3. Model & QA Discipline
- **Model Routing Override:** All 3D modeling, Blender geometry/rigging, shader, and visual-look work MUST specify **`Model: "pro"` (Gemini 4 Neon)** directly in each slice's implementation/review instructions — overriding `psrw epic run`'s default `Model: "flash"` — and never `/teamwork` or `Hydrogen`.
- **Role-Split Math QA Contracts:**
  - **Creatures (`C1`/`C2`/`C3`):** `quad_check.py` `24/24` PASS + `check_anim_physics.py --strict-snap` (plus `--allow-airborne` for flyers) with `max_snap_deg == 0.0°` specifically on **`walk`, `run`, `attack`**, and `death_collapse_sanity == PASS` on **`death`** (`idle` and `death` are structurally excluded from `--strict-snap` cycle continuity/limb-flex checks by `check_anim_physics.py:173-175`).
  - **Humanoids (`H1` VRoid / `H2` / `H3`):** Gated by `atelier/asset-forge/validate.mjs` (`pipelineCharacter` / `chibiPlayer` or explicit `H1` VRM `sec_hair_*` + humanoid rig mode added in Slice 2) + `check_anim_physics.py --strict-snap` with `max_snap_deg == 0.0°` on **`walk`, `run`, `attack`**, and `death_collapse_sanity == PASS` on **`death`** (never run Creature-only `quad_check.py` `24/24` unchanged on Humanoids because `quad_check.py:841-848,891-894,1374-1378` requires `tail`, forbids `sec_*` bones, and applies strict sharp-edge rules).
- **Visual QA Gate:** Independent open-ended `bin/codex-qa` / `vision_qa` `>= 7.5/10` (`0 P0`, `0 P1`) + Godot import/manifest/thumbnail checks before any asset ships.

## Slices

Order matters: Slice 1 productionizes the CLI, installs the fail-closed `E-014` epic guard, and separates offline dry-run gates from Colab OAuth live verification; Slice 2 hardens the Godot runtime, QA gates, and Humanoid/M3 fidelity; Slice 3 proves scale readiness with the auto-mapper, SOP, and pilot asset promotion.

1. Upgrade Modeling V2 Slice 1: Productionize $0 H1-H3 & C1-C3 CLI pipeline, mont-pc/Colab T4 orchestration & fail-closed E-014 epic guard
2. Upgrade Modeling V2 Slice 2: Close Humanoid M1 gaps and harden Godot 4.7 SecondarySpringPhysics, EntityView, Probe & quad_check
3. Upgrade Modeling V2 Slice 3: Operationalize NotebookLM+ChatGPT SOP, bodyPlan auto-mapper & promote pilot 5-tier Creature + Humanoid pair

### Slice Details (for later slice spec authoring)
- **Slice 1 (`atlas-3d-plan` CLI + Compute Orchestration + `E-014` Fail-Closed Guard + Skill Alignment):**
  - Port verified M1–M4 prototype builders into parameterized production modules under `atlas-3d-plan/tools/` and `atlas-3d-plan/bin/` with deterministic unit & dry-run regression tests in `atlas-3d-plan/tests/` (strictly staging only scoped files).
  - Install `atlas_world_cloud_fallback.ipynb` + `blender_postprocess_colab.py` cleanly in `atlas-3d-plan`, migrate `/tmp/colab-login.sh` to persistent `atlas-3d-plan/bin/colab-login`, enforce `CUDA_VISIBLE_DEVICES=1` + `F:\spikes\` env guardrails on `mont-pc` wrappers, and run `google-colab-cli` (`0.8.0`) live smoke verification on Colab Free T4 once owner Google OAuth is active (separating offline deterministic CI checks from the OAuth-dependent live VM smoke check).
  - Update `atlas-world-svc/scripts/epic-check.sh` with a **fail-closed `E-014` branch** (exiting non-zero until Slice 3 pilot verification lands, preventing `psrw epic verify E-014` from falling through to `E-004..E-011`).
  - Document the updated `$0` CLI & material/import contract in `atlas-world-svc/.agents/skills/creature-monster-3d/SKILL.md` and `.agents/skills/godot-asset-integration/SKILL.md` (and sync alignment notes with personal skill `/Users/pasitnusso/.gemini/config/skills/game-character-3d/SKILL.md`).
- **Slice 2 (`atlas-world-svc` Runtime + `atlas-3d-plan` QA Hardening + M1/M3 Fidelity):**
  - Fix `atlas-world-svc/game-client/src/World/SecondarySpringPhysics.cs:871-934`: derive character back direction cleanly without hardcoding `-skelWorld.Basis.Z` so `-Z`-facing rigs (e.g., `h1_vroid.glb`) collide properly, and add a `Head` sphere collider in `BuildBodyColliders`.
  - Fix `atlas-world-svc/game-client/src/World/EntityView.cs:269-276`: narrow `isEyeOrFacialDecal` to keep translucent eye/brow/lash decals untouched while excluding alpha-cutout (`MASK`/`BLEND`) hair materials (such as `Hair_00_HAIR_*`) so stylized hair receives cel shadows (`DisableReceiveShadows = false`) and `outline.gdshader` `NextPass`. Document any updated material rules in `.agents/skills/godot-asset-integration/SKILL.md`.
  - Harden `atlas-3d-plan` QA tooling:
    - Calibrate `logs/quad-ingame-probe/Probe.cs:869` (`ShadowNormalBias = 0.05f` ~`5 cm` shadow shrink) so `y == 0` contact reads cleanly on ground.
    - Fix `tools/quad_check.py:590-619,1235-1258` (`_subsample_pts(1500)`) dense Chamfer false-positive on elongated low mobs (`river_croc`), surface `< 1.5% H` short-edge strain spikes (`quad_check.py:922-923`) as explicit diagnostics alongside main strain, add configurable `--strain-samples` (default `25`, supporting **`--strain-samples 101`**), add optional humanoid/`sec_*` rig mode (or separate `char_check` entrypoint), and fix the `quad_check.py:623` docstring (`23` -> `24` rows).
    - Expand `tools/check_anim_physics.py:77` foot-bone matching for quadruped bone patterns such as `rearLeg.*_04`.
    - Refactor `tools/sign_mob_review.py:120-144,158-171` to accept explicit `has_lineup` state so single-mob 2-row reviews omit the Row-3 5-tier lineup prompt instruction cleanly.
  - Close Humanoid M1 & M3 fidelity gaps: ease `H1`, `H2`, and `H3` `walk`/`run` loop start/end frames back to `idle[0]` so `walk`, `run`, and `attack` all pass `--strict-snap` with `max_snap_deg == 0.0°`; re-verify `H1`/`H2`/`H3` in Godot with weapons equipped (`PROBE_WEAPONS=1`) targeting `>= 7.5/10` (`0 P0/P1`); decouple `H1` bell-skirt sit/death deformation from rigid `Hips` lock; tune `frost_wolf_c2` so `quad_check.py --strain-samples 101` `attack` peak strain drops from `15.42%` to **`<= 15.0%`**.
- **Slice 3 (Scale SOP + Geometric Auto-Mapper + Pilot Asset Promotion):**
  - Operationalize the 15-doc NotebookLM pre-production pack (`.json -> .md` export SOP) + `bin/gpt-draw --backend auto` (4-image anti-drift + `head_ratio.py compare --tol 0.12` pixel-row check vs canonical ref sheet) -> `TRELLIS.2-4B` / `C1-C2-C3` workflow.
  - Build and test a geometric `UniRig` bone auto-mapper (eliminating per-template manual `bone_0..N` mapping across `biped`, `quadruped`, `winged/drake`, and starter extra `bodyPlan` fixtures) plus starter non-biped/non-quadruped donor clips targeting `arachnid` and `serpent` from the missing `9/13` `bodyPlan` set.
  - Resolve pilot promotion & manifest/license contracts cleanly in `atlas-world-svc`:
    - Extend `atelier/asset-forge/forge.config.json` & `validate.mjs` (plus `rig-reference/` if needed) to validate Creature 5-tier assets and `H1` modular VRM (`sec_hair_*`) cleanly without silent skips.
    - Pilot-promote `1` complete 5-tier Creature family (`frost_wolf` via `studio-private` `pull` manifest entries with valid `asset-keys.json` + non-colliding SHA-256 + `bake_thumbnails.mjs` / Guard `U`+`W`) AND `1` verified equipped Humanoid pair (`H1` VRoid `CC0` base normalized to `[0.90, 1.20]` m scale band + `H3` Mob via `pull` or verified `CC0`/`CC-BY` attribution in `art-source/LICENSES.md`), with extracted `.png` textures configured for VRAM compression (`compress/mode=2`) per `audit_godot_imports.py --strict-3d`.
    - Replace the fail-closed stub in `scripts/epic-check.sh` with the live `E-014` assertions and pass full Gate 1 (`scripts/precheck.sh`) + `psrw epic verify E-014`.

## Depends on

- Completed M1–M5 `VICTORY CONFIRMED` prototype baseline (`/Users/pasitnusso/.gemini/antigravity-cli/brain/f5e7ad46-5671-4574-8de8-01f9267945e3/scratch/prototypes/`).
- Human one-time Google OAuth login via `atlas-3d-plan/bin/colab-login` prior to Slice 1 live Colab Free T4 VM smoke execution.
- Shipped `release/1.36` baseline on `atlas-world-svc` `main` (`74ba81220`).

## Out of scope

- Bulk re-authoring or upgrading all `32` monster families (`160` variants) inside `E-014` (only `1` 5-tier Creature pilot family + `1` Humanoid pair promote in Slice 3; remaining families ship incrementally in post-V2 content waves).
- Any edits to town/environment builds (`Maro Bell` `E-012`, `Linde Glaze` `E-013`, `env/`), server combat logic (`server-rs/`), or `content/studio/` world lore JSON.
- Paid Meshy credit batch sweeps, `AnyTop`, or `Hunyuan3D-2.1`.
