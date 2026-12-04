---
paths:
  - "game-client/**"
  - "tools/**"
  - "atelier/**"
  - "content/studio/**"
  - ".agents/**"
  - "docs/studio/**"
---

# 3D environment, town and studio-org rules (moved from `CLAUDE.md`, F-318)

## Project-local 3D skills & Godot import audit

3D asset work routes to the 5 project-local skills under `.agents/skills/`:
- `.agents/skills/godot-asset-integration/SKILL.md` — Godot 4.7 `.glb`/`.tscn` import presets, VRAM compression, unit contract, and verification gates
- `.agents/skills/env-architecture-3d/SKILL.md` — environment, terrain, spline, and modular architecture `.glb` assets
- `.agents/skills/prop-weapon-3d/SKILL.md` — weapons, shields, equipment, and props (`.glb`, socket/grip orientation)
- `.agents/skills/creature-monster-3d/SKILL.md` — non-humanoid creatures and monsters (body plans, rigging, clip synthesis, budgets)
- `.agents/skills/vfx-shader-godot/SKILL.md` — Godot 4.7 Forward+ `.gdshader` shaders, `GPUParticles3D`, and VFX meshes/textures

Audit `game-client/assets/` `.import` files, GLB byte budgets, and texture dimensions with `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py` (dry-run by default; `--strict` exits 1 on violations, `--json` emits JSON).

## 3D Environment Milestone Visual QA Pipeline (`M1–M7`, owner rule 2026-11-17)

- **3D Model & Visual Craft Model Mandate (Claude-First policy 2026-12-04, supersedes the 2026-11-22 Neon-only rule):** All 3D modeling, Blender, shader, lighting, layout, and visual-QA iteration work runs on Claude Code with **`Opus 5.5` minimum**.
  - `Fable 5.2` (medium effort or higher) is allowed for Planner, Spec and Falsifier roles.
  - AGY `gemini-4-neon-high` is overflow capacity only; `Hydrogen` is not used for this work.
  - No teamwork mode (`/teamwork` silently runs workers on `gemini-4-hydrogen-tiered-high` even when `Model="pro"` is passed) and no extra-high effort tier.
- **Godot GPU Screenshot & Probe Runner (owner rule 2026-11-17):** NEVER invoke `Godot_mono.app/Contents/MacOS/Godot` directly on Godot GPU screenshot/probe runs — **always use `/Users/pasitnusso/.local/bin/godot-bg`** instead (wraps `Godot_mono_bg.app` with `LSUIElement=true` + `--audio-driver Dummy` + `--windowed --position -10000,-10000` so Godot stays 100% muted, off-screen, and never steals macOS focus while preserving Metal 4.0 Forward+ GPU rendering). Persist `/Users/pasitnusso/.local/bin/godot-bg` in any handoff or render script, and use `--quit-after 60000` (not `9000`) when running full M1–M5 traversal + render passes.

For Maro Bell and 3D environment milestones (`M1..M7`), **do NOT use Browser ChatGPT / `chrome-devtools` MCP (`pageId: 29`)**, and **STOP writing ad-hoc Python heredoc scripts (`python3 - <<'PY'` with `struct`/`numpy`/`PIL`)** for `.glb` mesh/weight inspection, image cropping, Jev pre-gates, or Vision QA. Always use the registered **`atlas-3d` MCP server** (`call_mcp_tool(ServerName='atlas-3d', ...)`, or `/Users/pasitnusso/.local/bin/atlas-3d-mcp call <tool_name> '<json_args>'` in sessions opened before `mcp_config.json` reload; include `atlas-3d` MCP in any handoff):
- `glb_inspect` (`glb_path`, `mesh_filter`, `material_filter`, `bbox_filter`, `bone_filter`, `slice_axis`, `slice_bins`, `top_stretched_tris`, `sample_vertices`)
- `image_crop_inspect` (`image_path`, `crop_box_norm` / `crop_box_px`, `max_dim<=1024` -> `/tmp` PNG)
- `jev_qa` (`mode`: `env` | `char_calib` | `prop` | `ui_ground`)
- `vision_qa` / `codex_qa` (`images`, `rubric`: `env` | `char` | `raw`, `milestone`, `structured: true`)

Execute the 3-layer deterministic headless pipeline in order:
1. **Godot Runtime Pre-Gate (`F-229`):** Run with `ATLAS_VERIFY_ENV_PREGATE=1` (`game-client/src/World/EnvRenderPreGate.cs`: `CheckCameraSightline`, `CheckDeprecatedMilestoneClutter`, `CheckStripDelta`) and `./scripts/godot-verify.sh` (`.glb` `.import` preflight).
2. **Jev System-1 Fast Pre-Gate (`~1.1s`):** `atlas-3d` MCP `jev_qa` (`mode: "env"`, `milestone: "<M1..M7>"`, `images: [...]`).
3. **Headless `codex_qa` Milestone Verdict (`>= 8.5 / 10` baseline, owner rule 2026-11-23, zero Chrome modals):** `atlas-3d` MCP `codex_qa` (`rubric: "env"`, `milestone: "<M1..M7>"`, `structured: true`, `images: [<concept_refs_and_views.png>]`).
   - **Mandatory Deep Feedback Probing & Annotated Defect Overlay (owner rule 2026-11-23):** Never passively accept a `< 8.5/10` score — interrogate GPT via `vision_qa(rubric="raw", structured=false)` for an itemized point-deduction table tagged `[CURRENT-MILESTONE-FIXABLE]` vs `[LATER-MILESTONE]`, add supplementary views (`V6_TopDownPlan` / closeups) whenever GPT says a route or junction is unclear, and request normalized `[panel, cx, cy, r]` defect coordinates to render a red-circle annotated overlay (`sheet_m{N}_annotated.jpg`) for 3D-lane iteration & owner visual review.
   - **Seamless Ground-Join & Zero-Poke-Through Law (owner rule 2026-11-23):** Every town/environment GLB must depress the base terrain mesh `-0.35..-0.50 m` underneath all paved roads, plazas, quays, bridgeheads, and terrace pads (with a smooth `~2.0 m` collar blend) so dirt/grass never pokes through or Z-fights; match exact seam elevation (`|ΔY| <= 0.01 m`) at every road/plaza/bridge/stair join; and frame paved borders with crisp stone/porcelain curb trims + `-0.50 m` foundation skirts.
   - **Real 3D Walkability & Collision Hygiene Law (owner rule 2026-11-23):** Enforce outward normals (`bmesh.ops.recalc_face_normals`) and closed solid wall/building/parapet volumes (preventing single-sided Trimesh walk-throughs), flush zero-lip bridgehead/stair transitions (`<= 34°` ramp pitch, no vertical snap lips), and continuous solid bridge parapets (`>= 1.0 m` tall, `>= 0.45 m` thick) / elevated terrace balustrades (`>= 0.95 m` tall) so players never snag, walk through walls, snap upward onto bridges, or fall off bridge/terrace edges.
   - **Seamless Walk-In Civic Interiors + Auto Roof Cutaway (owner decision 2026-11-25):** For every 3D town (Maro Bell v2, Linde Glaze, Ondo Kiln, future towns), keep ambient residential houses as closed exterior shells, and build **3–4 key civic/service buildings** (e.g. Adventurer's Guild Hall, Inn, Craft Forge / Kiln Workshop, Conservatory) as **seamless walk-in interiors** with real interior floors/walls/props and automatic roof cutaway when the player enters (no loading-screen door teleport).
    - **Genshin / Blue Protocol Clean Blender Modular Kit + ComfyUI Stylized Textures + Asset Zoo First (owner decision 2026-11-26 — supersedes Tripo-hero town assembly):** Visual benchmark for Maro Bell and Atlas World towns is **Genshin Impact (Mondstadt) / Blue Protocol (Asterleeds)**: crisp architectural geometry, soft normal-transferred fluffy foliage, ground-synced grass, and real animated shader water.
      1. **BANNED in Hero Areas (buildings, fountains, trees, bushes, stairs, bridges):** AI-3D meshes (Tripo/Meshy) — proven blobby clay at 1–2m eye level, baked solid clay water, un-cuttable interiors, and floating seams. Build hero structures/props/foliage as **100% clean deterministic Blender 4.5 modular kits (`tools/blender/maro_clean_kit/`)** with **ComfyUI (`mont-pc` Dual RTX 3090, `$0`) uniform borderless seamless stylized PBR textures + normal maps** (verified on 2×2 tile-wrap proof sheets with zero corner blobs/seams).
      2. **Real Shaders Only for Water & Foliage:** NEVER bake solid water into a GLB — always mount `maro_fountain_water.gdshader` + animated flowing jet ribbons/splash foam. Build trees & bushes with smooth beveled Blender trunks + dark inner volume core + cupped radial sphere-transferred-normal leaf clusters (`maro_v3_foliage_tree.gdshader`) so ZERO flat paper-card X-crosses or spiky AI triangles appear.
      3. **Asset Zoo Gate → Small `.tscn` Slice → Town Expansion:** Every new town kit MUST pass a **Real `.tscn` Asset Zoo (`game-client/scenes/towns/maro_bell_asset_zoo.tscn`)** inspected at 1–2m player eye level beside the `1.55m` character (12-panel close-up audit + `GROUNDING_CHECK floating=0` + `WALKIN_CHECK` + `gpu_med_ms <= 8ms` + live owner sign-off) BEFORE assembling a `20×20m` Hero Courtyard `.tscn` or full town. Never assemble towns via blind C# coordinate arrays (`SpawnKitNode`).
      4. **Mandatory Side-by-Side Concept-Art GPT Check Gate (owner rule 2026-11-26):** NEVER accept a texture pack, Blender 3D asset, Asset Zoo exhibit, or scene render without FIRST running **GPT visual check (`atlas-3d` MCP `codex_qa` / `vision_qa`) comparing our actual render SIDE-BY-SIDE against the canonical Concept Art (`images=[<concept_art>, <actual_render>]`)**. Geometry checks (`glb_inspect`) and self-review NEVER count as art approval — GPT must explicitly check silhouette, ornament detail, color harmony, material warmth, and Concept Art fidelity (`>= 8.5/10`) and we MUST fix every mismatch GPT finds before advancing or showing the owner.

## Atlas Studio Chief of Staff (6-Role MECE Org — AGY / Claude Code / Codex) & Falsifier Gates

- **Machine-Readable Org & MECE Ownership Matrix:** [`docs/studio/agent-org.json`](docs/studio/agent-org.json) (`6` core roles <= `8` cap: `chief-of-staff`, `game-engine-platform-lead`, `world-map-biome-lead`, `game-designer-lead`, `3d-art-visual-director`, and VETO-enabled `independent-falsifier`) + playbook [`.agents/skills/atlas-studio-cos/SKILL.md`](.agents/skills/atlas-studio-cos/SKILL.md) (symlinked into `.claude/skills/` and `.cursor/skills/`).
- **Tri-Harness Model Mapping:** Claude-First (2026-12-04). Claude Code: `opus` for CoS/Leads and all 3D craft, `fable` (medium+) allowed for Planner/Spec/Falsifier, `sonnet` for standard coding. AGY: `gemini-4-neon-high` for CoS/Leads/Falsifier, used as overflow via `dispatch-worker --agent agy`. Codex: `gpt-6.1-terra` medium for coding, AGY overflow for 3D craft. No teamwork mode, no extra-high effort.
- **Hard Pre-Delivery Gates:** 2D World/Continent Maps require `python3 scripts/step5_qa_gate.py` exit `0`; 3D Town Layer 4 Finish slices require `verify_finish_slice.gd` (`draw_calls <= 350`, `fade_ok=true`) + `audit_godot_imports.py --strict-3d` + `python3 tools/town_pipeline_v3/town_falsifier_gate.py --full-gate <render_dir>` exit `0` (`--color-check` PASS + fresh Dual Falsifier `trees` & `scene` SHA256 stamps with `verdict == "PASS"`, `score >= 8.0`, `vision_qa >= 7.5`, `p1_count == 0`). Canonical refs live in `/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/`.
