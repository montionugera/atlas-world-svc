<!-- graft:start -->
## Graft — repo context graph

This repo is indexed in `graft/`: small linked markdown nodes that explain each
system and carry exact file:line spans, kept in sync with the code through git.

For ANY task here — understanding how something works, finding where code lives,
or scoping a change — get context from the graph before grepping or opening
source files. Re-ask freely (it's cheap) and reuse literal identifiers you
already have (symbol, error string, file name) as the query. New to this repo?
Run `graft map` first — a token-budgeted orientation (dir clusters, hubs,
hotspots), no LLM, no key.

- Run `graft ask "<your question>" --source` → ranked nodes with the relevant
  code spans inlined (each hit's ≤8-line crux by default; `--full` for whole
  definitions when the crux isn't enough). Match the tool to the task shape:
  for understanding or editing, the top node IS the answer — cite its
  `covers:` file:line spans and edit straight from `--source`. For
  exhaustive tasks ("every occurrence / every caller of this pattern"), ranked
  results are top-N, not complete — run `graft grep "<literal>"` instead
  (exhaustive over indexed files, grouped by enclosing symbol), falling back
  to raw `grep -rn` only for unindexed files.
- `graft skeleton <file>` → every definition's signature + span, ~10× cheaper
  than reading the file; use it to skim an API surface.
- `graft callers <symbol>` gives precomputed, exact edges — who calls this.
  Add `--direction out` for what it calls, or `--depth N` to walk
  transitively for the full blast radius. For structural questions, skip
  ranking and use this directly.
- Or browse: `graft/INDEX.md` lists every node; follow the links.
- Monorepos and folders of multiple repos rank fairly across sub-projects —
  hits carry `[scope/]` labels naming which one they're from. Narrow with
  `graft ask "<task>" --in <scope>/` once you know where you're working.

If a returned span is truncated ("+N more lines"), open the file at that exact
range before finalizing. Only open source files when a node genuinely lacks a
needed detail, and then at the exact file:line the node points to — never
re-read whole files.

After big code changes, refresh the graph with `graft build` (deterministic,
no API key, $0).
<!-- graft:end -->

## Token budget — images and session cap

Audit 2026-09-01 (this repo's 15 largest sessions): peak context median
~425K tokens, max ~774K. The cause was NOT repo size or text files — **~86% of
all tool-result bytes were full-size image reads** (world-map PNGs under
`game-client/assets/art/maps/`, `art-source/`, plus Chrome screenshots).

- **Never Read a full-size PNG/screenshot in the main thread.** One world-map
  PNG ≈ 170K tokens — a single image can exceed the whole session budget.
  Instead: downscale then read the copy
  (`sips -Z 1024 <file>.png --out /tmp/<name>.png`), or dispatch a subagent to
  judge the art and return a text verdict. Screenshot-iteration: batch it in a
  subagent, not inline.
- **Cap sessions at ~50 steps or ~100K context.** Every step re-processes the
  whole context (a 1,161-step session here burned ~404M tokens). At a verified
  milestone, hand off to a fresh session instead of riding to compaction.

## Project-local 3D skills & work discovery

Single source of truth lives under `.agents/skills/` (symlinked into `.claude/skills/` and `.cursor/skills/` so AGY, Codex, Claude Code, and Cursor all auto-discover them):
- `godot-asset-integration` — Godot 4.7 import presets, VRAM `compress/mode=2`, and `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py`
- `env-architecture-3d`, `prop-weapon-3d`, `creature-monster-3d`, `vfx-shader-godot` — 3D authoring, 1m unit contract (`docs/unit-contract.md`), budgets, and `atlas-3d` MCP QA
- Observatory discoverability endpoints (`scripts/atlas_world_web/routes.py`): `GET /api/work-index` (`F-*` backlog/release status) and `GET /api/assets/provenance` (3D `.glb` provenance & budgets).

## World & Map Pipeline QA Gate (AGY — Retro 2026-11-29)

Before presenting ANY world/continent map output or claiming a Step (Step 0–5) complete in AGY:
1. **Code Invariants first:** Verify full step-level invariants in code — land borders adjacent to neighboring continents must be 100% continuous mainland (no rounded-corner ocean gaps), every river mouth connected and monotonic downhill, zero submerged towns, and full road hierarchy (highways + town roads + `D#`/`H#` feeder trails) before advancing to the next Step.
2. **AIOS Review Chain (`invoke_subagent`):** Run `aios-verifier` (`Model: "flash"`), parallel `aios-reviewer` + `aios-silent-failures` (`Model: "pro"`), remediate, and pass `aios-falsifier` (`Model: "pro"`) with **full parent-step acceptance criteria** (never scoped only to a sub-slice).
3. **Independent Visual Checker (`atlas-3d` MCP `vision_qa` / `codex_qa`):** Compare every rendered map visual side-by-side against the canonical `World Overview` before showing it to the user.
4. **No Hardcoded Cookie-Cutter Templates (Anti-Clone Gate):** Coastlines, offshore islands (`0..N`, power-law varied sizes/shapes), and lakes (`0..N`, DEM-basin/biome wetness driven) MUST be procedurally varied per continent — never fixed shared coordinates or forced 1-lake-per-continent ovals. POI placement must adapt to cover walkable territory (`>= 65%` grid coverage regardless of district count), and automated tests must fail on cross-continent coastline/island/lake clones or low spatial coverage.
5. **Step 0–3 Concept Art Faithfulness Gate (NEVER defer to Step 5):** Before advancing from Step 0–3 to Step 4–5, render a top-down Step 0–3 landform/macro-zone preview plate per continent and run `vision_qa` side-by-side against each continent's canonical Concept Art (`content/studio/maps/painted/...`). Do NOT advance to Step 4–5 until Step 0–3 captures the Concept Art's macro zoning, major landforms (mountain arcs, escarpment ridges, canyon gorges, crater basins, deltas), and iconic landmark footprints at `>= 7/10` with zero P1 structural-omission blockers.
6. **Hard Executable Pre-Delivery Gate (`scripts/step5_qa_gate.py`):** NEVER run `img-preview-link` or claim Step 5 done until `python3 scripts/step5_qa_gate.py` exits `0` — enforcing fresh per-continent `vision_qa >= 7.0` with **0 P1 defects**, a **1:1 zoomed-crop `vision_qa` check**, and a matching **AIOS Falsifier `PASS` stamp** for the exact `canvas_sha256`.

## Atlas Studio Chief of Staff (6-Role MECE Org) & Falsifier Gates

All studio work across 2D World Maps/Lore, Core Game Engine/Backend, Game Design, and 3D Art/Town Finish runs under the permanent **6-Core-Role Studio-Wide MECE Organization** (`max_roles: 8`, 2 reserved expansion slots) defined in `docs/studio/agent-org.json` and `.agents/skills/atlas-studio-cos/SKILL.md`:
- **Org, MECE Matrix & Models:** `chief-of-staff` (Claude-First, 2026-12-04: Claude Code `opus` (`Opus 5.5` minimum); `fable` (`Fable 5.2` medium+) allowed for Planner/Spec/Falsifier roles; `sonnet` for standard coding; AGY `gemini-4-neon-high` is overflow capacity only; Codex `gpt-6.1-terra` medium; no teamwork mode, no extra-high effort) validates zero-overlap contracts against `mece_ownership_matrix` and coordinates 4 Department Leads (`game-engine-platform-lead`, `world-map-biome-lead`, `game-designer-lead` on `sonnet`/`opus`; `3d-art-visual-director` on `opus` — who dispatches task-scoped parallel craft workers & Ref Finder wearing `.agents/skills/*-3d`) plus the universal unprimed `independent-falsifier` (launched in parallel domain instances such as `trees` + `scene`, `map` + `crop`, or `engine` + `visual`, all on `opus`, or `fable` medium+ for Falsifier roles).
- **2D Map Pre-Delivery Gate (`scripts/step5_qa_gate.py`):** NEVER call `img-preview-link` or claim Step 5 maps done until `python3 scripts/step5_qa_gate.py` exits `0` (per-continent `vision_qa >= 7.0`, `0 P1`, 1:1 zoomed-crop check, and matching AIOS Falsifier `PASS` stamp for the exact `canvas_sha256`).
- **3D Town Pre-Delivery Gate (`tools/town_pipeline_v3/town_falsifier_gate.py`):** Run `--color-check <render_dir>` on every render pass to block neon-chartreuse foliage, royal-cobalt cliff shadows, and crushed shadow voids before visual QA. NEVER present a finished 3D town slice or call `img-preview-link` until `audit_godot_imports.py --strict-3d` and `python3 tools/town_pipeline_v3/town_falsifier_gate.py --full-gate <render_dir>` exit `0` (verifying `--color-check` PASS plus fresh parallel `trees` and `scene` SHA256-matched stamps with `verdict == "PASS"`, `score >= 8.0`, `vision_qa_score >= 7.5`, and `p1_count == 0`).
- **3D Size-Tiered Triangle Budgets (Owner Standing Rule, 2026-12-03):** `Small < 5,000` (small props/bare trunks) · `Med < 20,000` (1F cottages/walls/bastions/cliffs/hero trees) · `Large < 40,000` (2F townhouses/market shops/guild halls) · `XLarge < 60,000` (monumental hero landmarks), with every exported `.glb <= 2.8 MiB` (`< 3 MiB` under `audit_godot_imports.py --strict-3d`) and external `1024px` VRAM-compressed (`compress/mode=2`) textures.
