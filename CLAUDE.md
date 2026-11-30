# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Real-time multiplayer game. **`server-rs/`** (Rust, `bevy_ecs` + `rapier2d`) is the authoritative simulation and WebSocket gateway; it also hosts the meta/persistence engine (`server-rs/src/meta/`) and the Agones fleet lifecycle (`server-rs/src/fleet/`). `contracts/` holds the shared TS types/content contracts, `client/react-client/` the web client, `game-client/` the Godot client. **The old Nakama TypeScript runtime (`nakama/`) and Colyseus server (`colyseus-server/`) are gone** — meta persistence and RPCs are handled natively by `server-rs/src/meta/`.

This is a **pnpm workspace** (`pnpm-workspace.yaml` → `client`, `contracts`) with no root scripts; `client/react-client/` has its own `package-lock.json` and needs a separate `npm ci`. Use pnpm at the root (`npm install` fails on `workspace:*`).

## Commands

**Mid-iteration fast check (<15s, run while coding):** `./scripts/fastcheck.sh` (`--jev` adds 350ms Jev review-lens triage). Run this during edits instead of full `precheck.sh`.

**Gate 1 (what `psrw ship` runs):** `./scripts/precheck.sh` (`--no-install` if deps exist). The server-rs section is skipped when no rust-relevant path changed; `PRECHECK_FULL=1` forces everything. `.release.json` enables `gate_cache` so the post-merge `_release` re-verification skips on a clean tree HIT.

```bash
# server-rs (from server-rs/)
cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test
# contracts (from contracts/)
pnpm run build ; pnpm test ; npx tsc --noEmit    # see each package.json
# web client (from client/react-client/)
npm start            # CRA dev server
CI=true npx react-scripts test --watchAll=false
```

Keep cargo light on a laptop: Gate 1 caps workers at `ATLAS_MAX_WORKERS` (default 2).

## Service endpoints (local)

- `ws://localhost:2567` — `server-rs` WebSocket gateway (`PORT` env, default 2567)
- `http://atlas-world.joymify.local.com` — read-only release app (cluster workload `deployment/atlas-world-web`)
- `http://atlas-edit.joymify.local.com` / `http://localhost:8788` — edit host (`python3 scripts/catalog_explorer_web.py --port 8788`)
  - Observatory API (`scripts/atlas_world_web/routes.py`): `GET /api/work-index` (`?status=&release=&q=&limit=`) for `F-*` backlog/release status; `GET /api/assets/provenance` (`?category=&status=&kind=&source=&tier=&q=&over_budget=1&limit=`) for 3D `.glb` manifest, source, and budget provenance.
- `http://localhost:3001` — React client

## Non-obvious invariants

- **1 game unit = 1 m (F-185).** Every server length, position and speed is metres; `coord_scale` is 1. Never fix a scale bug by editing `coord_scale` alone. Per-number rule: `docs/unit-contract.md`.
- **Server-authoritative, always.** Clients send input intents only (move vectors, discrete actions), never position/velocity. All HP/combat mutation is server-side.
- **Simulation takes time as an input.** Gate per-tick work on simulated time (`server-rs/src/core/clock.rs`, `SimClock`), not `Instant::now()` / `Date.now()` — real-time clocks lose determinism (F-028). The tick period lives in `server-rs/src/main.rs` (`sim_ticker`); trust the code over README targets.
- **Determinism is a pinned contract.** Node/Rust versions that run map tooling and byte gates are pinned (`.release.json` `nodeMajor`); do not "fix" them casually.
- **Do not read `docs/story/undertow/` (novel, ~350 KB) or `docs/archive/` unless the task needs them.**

## Tests

Rust: `server-rs/tests/` and inline unit tests (`cargo test`). TS: jest in `contracts/`; CRA tests in `client/react-client/`; `node --test` suites under `atelier/*/tests` and `scripts/tests` (use the glob `tests/*.test.mjs` on Node 24). Cover boundary cases for combat/timing changes and inject time instead of sleeping.

## Conventions

- TypeScript strict mode; no unjustified `any`. Prettier + ESLint must pass.
- Trunk-based: short-lived `feature/`, `fix/`, `docs/` branches off `main`; **squash-merge only**; conventional commit subjects (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`), kept short.
- This repo is opted into **ps-release-workflow** (`.release.json` present) — backlog/feature work routes through `/ps-release-workflow:*` skills and `.claude/idea_backlog/` + `.claude/refined_backlog/`.
- **Every produced artifact (maps, sheets, renders, reports) must be observable in a review surface** — a review surface now means the edit host (`:8788`, `atlas-edit.joymify.local.com`) before shipping and the release app (`atlas-world.joymify.local.com`) after (the asset storybook's panels live there now; the nginx storybook pod and its `atlas-storybook` hostname are retired, the hostname permanently redirects to `/?tab=assets`); wiring new artifact types into it is part of the producing feature's acceptance criteria (owner rule, 2026-08-15). The maps parity gate (`atelier/atlas-world-panels/tests/maps-index.test.mjs`) enforces this for mapforge sheets, and `tests/panel-parity.test.mjs` fails if a storybook tab has no atlas-world panel.

## Further docs

`docs/` holds the authoritative specs — notably `docs/event-flow.spec.md`, `docs/game-server.spec.md`, `docs/companion.spec.md`. `.cursor/rules/*.mdc` contain the full coding-standard set summarized above.

## Agent skills

### Issue tracker

Issues tracked as GitHub issues (`montionugera/atlas-world-svc`), via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context (`CONTEXT.md` + `docs/adr/` at repo root). Repo is a monorepo — switch this line to multi-context (`CONTEXT-MAP.md`) if you split docs per package. See `docs/agents/domain.md`.

### Project-local 3D skills & Godot import audit

3D asset work routes to the 5 project-local skills under `.agents/skills/`:
- `.agents/skills/godot-asset-integration/SKILL.md` — Godot 4.7 `.glb`/`.tscn` import presets, VRAM compression, unit contract, and verification gates
- `.agents/skills/env-architecture-3d/SKILL.md` — environment, terrain, spline, and modular architecture `.glb` assets
- `.agents/skills/prop-weapon-3d/SKILL.md` — weapons, shields, equipment, and props (`.glb`, socket/grip orientation)
- `.agents/skills/creature-monster-3d/SKILL.md` — non-humanoid creatures and monsters (body plans, rigging, clip synthesis, budgets)
- `.agents/skills/vfx-shader-godot/SKILL.md` — Godot 4.7 Forward+ `.gdshader` shaders, `GPUParticles3D`, and VFX meshes/textures

Audit `game-client/assets/` `.import` files, GLB byte budgets, and texture dimensions with `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py` (dry-run by default; `--strict` exits 1 on violations, `--json` emits JSON).

### 3D Environment Milestone Visual QA Pipeline (`M1–M7`, owner rule 2026-11-17)

- **3D Model & Visual Craft Model Mandate (owner rule 2026-11-22):** All 3D modeling, Blender, shader, lighting, layout, and visual-QA iteration work MUST run on **Gemini 4 Neon** directly (never `Hydrogen`, and never `/teamwork` which silently runs workers on `gemini-4-hydrogen-tiered-high` even when `Model="pro"` is passed).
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
   - **Mandatory Deep Feedback Probing & Annotated Defect Overlay (owner rule 2026-11-23):** Never passively accept a `< 8.5/10` score — interrogate GPT via `vision_qa(rubric="raw", structured=false)` for an itemized point-deduction table tagged `[CURRENT-MILESTONE-FIXABLE]` vs `[LATER-MILESTONE]`, add supplementary views (`V6_TopDownPlan` / closeups) whenever GPT says a route or junction is unclear, and request normalized `[panel, cx, cy, r]` defect coordinates to render a red-circle annotated overlay (`sheet_m{N}_annotated.jpg`) for Neon iteration & owner visual review.
   - **Seamless Ground-Join & Zero-Poke-Through Law (owner rule 2026-11-23):** Every town/environment GLB must depress the base terrain mesh `-0.35..-0.50 m` underneath all paved roads, plazas, quays, bridgeheads, and terrace pads (with a smooth `~2.0 m` collar blend) so dirt/grass never pokes through or Z-fights; match exact seam elevation (`|ΔY| <= 0.01 m`) at every road/plaza/bridge/stair join; and frame paved borders with crisp stone/porcelain curb trims + `-0.50 m` foundation skirts.
   - **Real 3D Walkability & Collision Hygiene Law (owner rule 2026-11-23):** Enforce outward normals (`bmesh.ops.recalc_face_normals`) and closed solid wall/building/parapet volumes (preventing single-sided Trimesh walk-throughs), flush zero-lip bridgehead/stair transitions (`<= 34°` ramp pitch, no vertical snap lips), and continuous solid bridge parapets (`>= 1.0 m` tall, `>= 0.45 m` thick) / elevated terrace balustrades (`>= 0.95 m` tall) so players never snag, walk through walls, snap upward onto bridges, or fall off bridge/terrace edges.
   - **Seamless Walk-In Civic Interiors + Auto Roof Cutaway (owner decision 2026-11-25):** For every 3D town (Maro Bell v2, Linde Glaze, Ondo Kiln, future towns), keep ambient residential houses as closed exterior shells, and build **3–4 key civic/service buildings** (e.g. Adventurer's Guild Hall, Inn, Craft Forge / Kiln Workshop, Conservatory) as **seamless walk-in interiors** with real interior floors/walls/props and automatic roof cutaway when the player enters (no loading-screen door teleport).
    - **Genshin / Blue Protocol Clean Blender Modular Kit + ComfyUI Stylized Textures + Asset Zoo First (owner decision 2026-11-26 — supersedes Tripo-hero town assembly):** Visual benchmark for Maro Bell and Atlas World towns is **Genshin Impact (Mondstadt) / Blue Protocol (Asterleeds)**: crisp architectural geometry, soft normal-transferred fluffy foliage, ground-synced grass, and real animated shader water.
      1. **BANNED in Hero Areas (buildings, fountains, trees, bushes, stairs, bridges):** AI-3D meshes (Tripo/Meshy) — proven blobby clay at 1–2m eye level, baked solid clay water, un-cuttable interiors, and floating seams. Build hero structures/props/foliage as **100% clean deterministic Blender 4.5 modular kits (`tools/blender/maro_clean_kit/`)** with **ComfyUI (`mont-pc` Dual RTX 3090, `$0`) uniform borderless seamless stylized PBR textures + normal maps** (verified on 2×2 tile-wrap proof sheets with zero corner blobs/seams).
      2. **Real Shaders Only for Water & Foliage:** NEVER bake solid water into a GLB — always mount `maro_fountain_water.gdshader` + animated flowing jet ribbons/splash foam. Build trees & bushes with smooth beveled Blender trunks + dark inner volume core + cupped radial sphere-transferred-normal leaf clusters (`maro_v3_foliage_tree.gdshader`) so ZERO flat paper-card X-crosses or spiky AI triangles appear.
      3. **Asset Zoo Gate → Small `.tscn` Slice → Town Expansion:** Every new town kit MUST pass a **Real `.tscn` Asset Zoo (`game-client/scenes/towns/maro_bell_asset_zoo.tscn`)** inspected at 1–2m player eye level beside the `1.55m` character (12-panel close-up audit + `GROUNDING_CHECK floating=0` + `WALKIN_CHECK` + `gpu_med_ms <= 8ms` + live owner sign-off) BEFORE assembling a `20×20m` Hero Courtyard `.tscn` or full town. Never assemble towns via blind C# coordinate arrays (`SpawnKitNode`).
      4. **Mandatory Side-by-Side Concept-Art GPT Check Gate (owner rule 2026-11-26):** NEVER accept a texture pack, Blender 3D asset, Asset Zoo exhibit, or scene render without FIRST running **GPT visual check (`atlas-3d` MCP `codex_qa` / `vision_qa`) comparing our actual render SIDE-BY-SIDE against the canonical Concept Art (`images=[<concept_art>, <actual_render>]`)**. Geometry checks (`glb_inspect`) and self-review NEVER count as art approval — GPT must explicitly check silhouette, ornament detail, color harmony, material warmth, and Concept Art fidelity (`>= 8.5/10`) and we MUST fix every mismatch GPT finds before advancing or showing the owner.
