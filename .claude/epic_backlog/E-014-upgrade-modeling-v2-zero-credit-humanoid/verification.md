---
title: "Upgrade Modeling V2: Zero-Credit Humanoid & Creature 3D Pipeline + Godot QA Hardening"
id: E-014
---

# How we will know E-014 works

Prose for humans. `scripts/epic-check.sh` enforces the `atlas-world-svc` repository assertions (failing closed on `E-014` from Slice 1 until Slice 3 completes); `atlas-3d-plan/tests/` regression suites and visual QA receipts verify the offline CLI and Blender/GPU tooling.

## Assertions

1. **Slice 1 — Production CLI, Compute Guardrails, `E-014` Guard & Skill Contract:**
   - Scoped CLI entrypoints for `H1`–`H3` and `C1`–`C3` under `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/{bin,tools}/` pass deterministic unit and offline dry-run regression tests under `atlas-3d-plan/tests/` at `$0` paid credits (`0` Meshy/OpenAI-API/AGY image credits), with zero dirty cross-contamination from unrelated files on `atlas-3d-plan` `master`.
   - `mont-pc` wrappers fail fast unless `CUDA_VISIBLE_DEVICES=1` and `HF_HOME`/`UV_CACHE_DIR`/`PIP_CACHE_DIR`/`TEMP`/`TMP` point under `F:\spikes\` (never `C:\`), and contain zero integration with `AnyTop` or `Hunyuan3D-2.1`.
   - Persistent `atlas-3d-plan/bin/colab-login` replaces `/tmp/colab-login.sh`; once Google OAuth is active, `google-colab-cli` (`0.8.0`) executes `atlas_world_cloud_fallback.ipynb` + `blender_postprocess_colab.py` live on a Colab Free T4 VM and outputs a `< 20,000`-triangle `.glb` passing `quad_check.py` `24/24` (live OAuth VM check tracked separately from offline CI dry-run gates).
   - `atlas-world-svc/scripts/epic-check.sh` includes an explicit `E-014` branch (fail-closed until Slice 3 ships), and `.agents/skills/creature-monster-3d/SKILL.md` + `.agents/skills/godot-asset-integration/SKILL.md` document the production CLI and shader/import contracts accurately.

2. **Slice 2 — Godot Runtime Fixes, QA Toolchain Hardening & Humanoid/M3 Fidelity:**
   - `game-client/src/World/SecondarySpringPhysics.cs` handles both `+Z` and `-Z` facing rigs (`GetCharacterBackDirectionWorld` non-hardcoded) with an active `Head` collider verified against `h1_vroid.glb`.
   - `game-client/src/World/EntityView.cs` excludes hair alpha-cutout (`MASK`/`BLEND`) materials (`Hair_00_HAIR_*`) from `isEyeOrFacialDecal` without breaking opaque/decal eye shading, confirming hair receives cel shadows and `outline.gdshader` passes in Godot 4.7 Forward+.
   - `atlas-3d-plan` QA hardening passes automated tests:
     - `logs/quad-ingame-probe/Probe.cs` ground-shadow contact matches `y == 0` without a `~5 cm` bias gap.
     - `tools/quad_check.py` dense Chamfer eliminates the `_subsample_pts(1500)` false-positive on elongated low mobs (`river_croc` passes `24/24` with `--raw-ref`), exposes `< 1.5% H` short-edge seam diagnostics explicitly, supports `--strain-samples 101`, provides explicit humanoid/`sec_*` validation (or dedicated `char_check` mode), and updates its `24`-row docstring.
     - `tools/check_anim_physics.py` tracks non-standard quadruped foot bone patterns (`rearLeg.*_04`).
     - `tools/sign_mob_review.py` omits Row-3 5-tier instructions when `has_lineup=False` (2-row single-mob mode).
   - `H1`, `H2`, and `H3` pass `check_anim_physics.py --strict-snap` with `max_snap_deg == 0.0°` on **`walk`, `run`, `attack`** and `death_collapse_sanity == PASS` on **`death`**; `H1` bell skirt passes sit/death deformation checks without rigid `Hips` lock; `H1`/`H2`/`H3` score **`>= 7.5/10` (`0 P0, 0 P1`)** in `bin/codex-qa` / `vision_qa` with weapons equipped (`PROBE_WEAPONS=1`); and `frost_wolf_c2` passes `quad_check.py --strain-samples 101` with `attack` peak strain **`<= 15.0%`**.

3. **Slice 3 — Scale SOP, Auto-Mapper & Pilot Asset Promotion Gate:**
   - End-to-end pre-production (`NotebookLM` `.md` brief -> `bin/gpt-draw --backend auto` 3-view checked by `head_ratio.py compare --tol 0.12` against canonical ref rows) -> geometric `UniRig` bone auto-mapper (passing across `biped`, `quadruped`, `winged/drake`, plus `arachnid` and `serpent` pilot fixtures without manual `bone_0..N` lookup tables) -> `C1`/`C2`/`C3` 5-tier downgrade passes automated regression tests.
   - `atelier/asset-forge/forge.config.json` & `validate.mjs` validate both Creature 5-tier entries and Humanoid (`H1` modular VRM + `H3`) entries cleanly (no silent skips).
   - Pilot set (`1` full 5-tier `frost_wolf` Creature family + `1` equipped Humanoid pair `H1` & `H3`) is promoted cleanly into `atlas-world-svc/game-client/assets/` / `game-client/assets/manifest.json` with valid license/provenance (`art-source/LICENSES.md` or verified `studio-private` `pull` + `asset-keys.json` + non-colliding SHA-256 + `bake_thumbnails.mjs` stamps) and passes all gates with Asset Studio reachable / `game-client/studio-cache/` primed:
     - `node scripts/studio-pull.mjs` (`0` errors)
     - `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` (`0` errors, VRAM `compress/mode=2` on extracted textures)
     - `node scripts/check_asset_manifest.mjs` (`0` failures)
     - `node atelier/asset-forge/validate.mjs --manifest game-client/assets/manifest.json` (`0` FAIL)
     - Independent `bin/codex-qa` / `vision_qa` (`>= 7.5/10`, `0 P0`, `0 P1`)
     - `./scripts/precheck.sh` (Gate 1) and `psrw epic verify E-014` (`scripts/epic-check.sh` `E-014` branch PASS).
