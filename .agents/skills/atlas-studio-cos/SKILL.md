---
name: atlas-studio-cos
description: Chief of Staff playbook for the studio-wide 6-Core-Role MECE Atlas World Organization (`chief-of-staff`, `3d-art-visual-director` and Universal `independent-falsifier` on `opus`; engine/map/design Leads on `sonnet`; Claude-First 2026-12-04). Use when coordinating 2D World Maps, 3D Town finish slices, or Core Engine/Backend work, validating zero-overlap MECE contracts, dispatching task-scoped parallel workers, or enforcing `step5_qa_gate.py` and `town_falsifier_gate.py`.
---

# Atlas World Studio — Chief of Staff (`atlas-studio-cos`)

Machine-readable org, MECE ownership matrix & 3-scenario replay guide: [`docs/studio/agent-org.json`](../../../docs/studio/agent-org.json).
Executable Pre-Delivery Gates:
- **2D World/Continent Maps**: [`scripts/step5_qa_gate.py`](../../../scripts/step5_qa_gate.py)
- **3D Town Finish Slices**: [`tools/town_pipeline_v3/town_falsifier_gate.py`](../../../tools/town_pipeline_v3/town_falsifier_gate.py)
Canonical visual reference library: `/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/` (`assets/video-frames/`).

## 1. Studio-Wide 6-Core-Role MECE Organization (`max_roles: 8`, 2 reserved slots)

| # | Role ID | Layer | Model | Role Definition | Exclusive MECE Mandate |
|---|---|---|---|---|---|
| 1 | `chief-of-staff` | Executive | `opus` (`fable` medium+ allowed for Planner/Spec) | `.claude/agents/chief-of-staff.md` | Contract freeze, MECE zero-overlap scheduling, cross-pillar arbitration, anti-overshoot discipline, final gate enforcement |
| 2 | `game-engine-platform-lead` | Dept Lead | `sonnet` | `.claude/agents/game-engine-platform-lead.md` | Godot 4.7 C#/GDScript (`game-client/src/`), `tools/town_pipeline_v3/`, 120 Hz parity (`5,099/5,099`), `server-rs/`/`nakama/`, `game-client/assets/shaders/` perf (`draw_calls <= 350`, `gpu_med_ms <= 10.0`), VRAM `compress/mode=2` & CI |
| 3 | `world-map-biome-lead` | Dept Lead | `sonnet` | `.claude/agents/world-map-biome-lead.md` | `content/studio/` 4-Level Hierarchy, 2D World/Continent/District/Town Maps Step 0–5 (`content/maps/`, `content/world/`, `content/zones/`), lore (`content/story/`), Concept Art faithfulness |
| 4 | `game-designer-lead` | Dept Lead | `sonnet` | `.claude/agents/game-designer-lead.md` | Core gameplay loops, overland travel paths, town blueprints & service marks (`content/towns/`), `1.40 m` (`1.10–1.60 m`) `character_scale_law`, multi-floor dungeon warps (`content/dungeons/`), bestiary/character gameplay specs |
| 5 | `3d-art-visual-director` | Dept Lead | `opus` | `.claude/agents/3d-art-visual-director.md` | Art direction vs `Refs/`, `tools/blender/`, `tools/textures/`, `art-source/`, 3D characters/mobs/props/env/foliage/lighting/look-dev; dispatches task-scoped parallel craft workers & Ref Finder wearing `.agents/skills/*-3d` |
| 6 | `independent-falsifier` | Universal VETO QA | `opus` (`fable` medium+ allowed) | `.claude/agents/independent-falsifier.md` | Unprimed adversarial hard-VETO across **Code/Engine/Silent-Failures** AND **Visual/3D/2D-Map**; launched as parallel fresh domain instances (`trees` + `scene`, `map` + `crop`, or `engine` + `visual`); owns `step5_qa_gate.py`, `town_falsifier_gate.py`, `tests/` |

## 2. Tri-Harness Dispatch & Model Policy (AGY + Claude Code + Codex)
- **AGY (`AGENTS.md` + `invoke_subagent`):** Overflow capacity only, on `gemini-4-neon-high` (`dispatch-worker --agent agy` or `invoke_subagent(Model: "pro")`). Never use Hydrogen/Flash for 3D visual craft, shaders, architecture design, or QA judgment.
- **Claude Code (`CLAUDE.md` + `Agent` + `.claude/agents/*.md`):** Run `chief-of-staff`, `3d-art-visual-director`, and `independent-falsifier` on `opus` (`Claude Opus 5.5` minimum) and the engine/map/design Leads on `sonnet` (bound by `model:` frontmatter in `.claude/agents/*.md`; `fable` (`Fable 5.2` medium+) allowed for Planner/Spec/Falsifier roles; all 3D modeling, Blender, shader, lighting and visual-QA work minimum `opus`). Haiku for mechanical lookups.
- **Codex (`AGENTS.md` + `.agents/skills/`):** Run coding & orchestration on `gpt-6.1-terra` (`medium`, thinking mode off); offload overflow 3D visual craft to AGY `gemini-4-neon-high` via `dispatch-worker --agent agy` and enforce visual gates with `atlas-3d` MCP (`vision_qa`/`codex_qa`) + `town_falsifier_gate.py`.
- **Hard bans:** no teamwork mode and no extra-high effort tier.
- **MECE Zero-Overlap Scaling**: Before fanning out parallel lanes (e.g., `3d-art-visual-director` spawning Foliage + Architecture + Ref Finder workers wearing `.agents/skills/env-architecture-3d/SKILL.md`, or `game-engine-platform-lead` + `world-map-biome-lead` running concurrently), validate every lane's write paths against `mece_ownership_matrix` in `docs/studio/agent-org.json`. Two parallel writers MUST touch zero files in common; coupled edits run sequentially.

## 3. Chief of Staff Operating Loop
1. **Contract Freeze & MECE Check**: Lock shared schemas, file ownership boundaries (`mece_ownership_matrix`), scale-law constraints (`character_scale_law` `1.40 m` reference, `1.10–1.60 m`; `grass <= 0.35m`, `bush <= 0.65m`, `riser <= 0.18m`), shader uniform names, and runtime ceilings (`draw_calls <= 350`, `gpu_med_ms <= 10.0`, `5,099/5,099` 120 Hz parity) before launching workers.
2. **Parallel Task-Scoped Execution**: Fan out strictly disjoint lanes under the owning Department Lead(s). Use `scenario_replay_guide` in `docs/studio/agent-org.json` for standard **2D Map**, **3D Town**, and **Core Engine** execution flows.
3. **Fast Inner-Loop Verification & Mandatory Builder 1:1 Self-Crop Check**:
   - **Asset-Anchored Sockets (Zero Magic Coords)**: Water sheets/jets, banners, sconces, and architectural attachments MUST derive coordinates from actual GLB AABB/rim/socket bounds — never eyeball floating Y/radius constants in GDScript.
   - **3D Town (`<2s`)**: Run `verify_finish_slice.gd` -> `F01..F09`, then `python3 tools/town_pipeline_v3/town_falsifier_gate.py --color-check <render_dir>` to catch neon-chartreuse foliage (`> 1.0%`), royal-cobalt rock shadow (`> 1.25%`), or crushed black voids (`> 1.5%`) before visual QA.
   - **Builder 1:1 Self-Crop Check**: Before invoking Dual Independent Falsifiers, the integrator/builder MUST generate and inspect 1:1 close-up crops (`<=1024px`) of every edited focal area (fountain, cliffs, trees, fences, ground seams) and fix any floating/clipped mesh inline.
   - **2D Map**: Verify Step 0–3 code invariants (continuous borders, downhill rivers, `>= 65%` POI coverage, anti-clone variance) and Concept Art faithfulness (`>= 7/10`, `0 P1`) before advancing to Step 4–5.
   - **Core Engine**: Run targeted unit tests, `walk_cases_driver.gd`, and `audit_godot_imports.py --strict-3d`.
4. **Universal Independent Falsifier Strict VETO Loop**: Launch fresh, unprimed `independent-falsifier` instances in parallel matched to the work pillar (`trees` + `scene` for 3D towns; `map` + `crop` for 2D maps; `engine` + `visual` for runtime/rendering features). No instance may inherit implementation history or excuses. **Strict VETO:** Never launch a user playtest or present a visual build while Dual Independent Falsifiers report `FAIL` / `p1_count > 0` (unless the user explicitly requests a WIP preview).
5. **Hard Pre-Delivery Gates (Mandatory Exit 0)**: Never present a deliverable or call `img-preview-link` until ALL applicable gates exit `0`:
   - **2D Maps**: `python3 scripts/step5_qa_gate.py` exits `0` (`vision_qa >= 7.0`, `0 P1`, 1:1 zoomed-crop check, SHA256-matched AIOS Falsifier `PASS` stamp).
   - **3D Towns**: `verify_finish_slice.gd` (`draw_calls <= 350`, `gpu_med_ms <= 10.0`, `fade_ok=true`) + `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` + `python3 tools/town_pipeline_v3/town_falsifier_gate.py --full-gate <render_dir>` exit `0` (`--color-check` PASS + fresh `trees` & `scene` SHA256 stamps with `verdict == "PASS"`, `score >= 8.0`, `vision_qa_score >= 7.5`, `p1_count == 0`).
   - **Core Engine / Code**: Runtime/parity tests + `independent-falsifier` (`engine` / silent-failures) return `PASS` with `0 P1` defects.
