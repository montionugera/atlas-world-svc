# F-260 Implementation Plan — Living Godscar Atlas (4-Realm Multi-Floor + Hunter Zones / MVPs / Raid Bosses + Hero Portraits)

## Prerequisites (Before Claiming `F-260`)
1. WIP slot available (`< 3/3` active claims on `release/1.35`).
2. Owner visual sign-off on the multi-floor painted base plates (`Surface L0`, plus 3-floor sets `A1–A3`, `U1–U3`, `S1–S3` generated via ChatGPT and audited with `~/.local/bin/chatgpt-qa --backend codex`).
   - *Note:* The JSON schema and UI are 100% data-driven: any floor without its final dedicated plate yet can reference its realm's approved staged plate cleanly until swapped, with zero code changes needed when new floor plates land.

## Task 1 — Asset Staging & Multi-Floor World Atlas JSON (`content/studio/maps/`)
- Copy approved compressed WebP plates (`<= 600 KB` each) from `~/.local/state/atlas-lane/maps/f260-stage/` into `content/studio/maps/painted/world-godscar/` (`surface.webp`, `sky-*.webp`, `underground-*.webp`, `abyssal-*.webp`).
- Copy Hero Landmark Portraits (`<= 250 KB` each) into `content/studio/maps/portraits/` (`maro-bell.webp`, `ondo-kiln.webp`, `linde-glaze.webp`).
- Author `content/studio/maps/world-godscar-atlas.json`:
  - `realms`: ordered array `[surface, sky, underground, abyssal]`.
  - Each realm has `id`, `label`, `floors`: array of `{ id, label, depth_tag, image, width, height, markers, routes }`.
  - Marker `kind` values: `continent` (drills to `?r=continent:<id>`), `save_camp` (small expedition save point on every floor: bind/respawn, restock, repair, party rally), `hunter_zone` (with `level_band` & `mob_archetype`), `mvp` (Field / Regional MVP arena), `raid_boss` (Floor 3 Raid Boss Lair), `floor_passage` (physical Open-World stairs/ramp/bridge — switches map view to `{ target_realm, target_floor }`, NO teleport warps).
  - `hero_portraits`: map of `record_id -> { image, title, caption }` for `Maro Bell`, `Ondo Kiln`, `Linde Glaze`.

## Task 2 — Backend World Map & Hero Portrait Payload (`scripts/atlas_world_web/`)
- [`scripts/atlas_world_web/record_map.py`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/_release/scripts/atlas_world_web/record_map.py):
  - Add `world_map(cfg: dict) -> dict` returning normalized `kind: "world_atlas"`, `realms`, `default_realm: "surface"`, `symbols` (reusing minimalist translucent SVG pin grammar + distinct icons for `hunter_zone`, `mvp`, `raid_boss`, `floor_portal`).
- [`scripts/atlas_world_web/records.py`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/_release/scripts/atlas_world_web/records.py):
  - Load `content/studio/maps/world-godscar-atlas.json` when serving `?r=world:world-history-cradle-of-embers` and attach `map = world_map(cfg)`.
  - Attach `hero_portrait` payload to matching landmark/town records (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`).

## Task 3 — Frontend 2-Level Switcher, Overlay Toggles & Hero Portrait Card
- Create `design-brief.md` + `critique.md` inside `.claude/refined_backlog/F-260-living-godscar-atlas-expandable-3-contin/` (required gate for `01_shell_and_styles.html` edits).
- [`scripts/atlas_world_web/frontend/02c_records_search.js`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/_release/scripts/atlas_world_web/frontend/02c_records_search.js):
  - Render `world_atlas` inside `renderRecordMap`:
    - Primary `>= 44px` pill bar: `Surface` | `Sky` | `Underground` | `Abyssal`.
    - Secondary `>= 44px` floor bar (when `floors.length > 1`): `Floor 1` | `Floor 2` | `Floor 3`.
    - Overlay filter pills: `All` / `Hunter Zones` / `MVPs & Raid Boss` / `Portals`.
    - Clickable `floor_portal` markers switch realm/floor in-place; `continent` markers navigate to `?r=continent:<id>`.
  - Render lazy-loaded Hero Landmark Portrait card on records with `hero_portrait`.
- [`scripts/atlas_world_web/frontend/01_shell_and_styles.html`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/_release/scripts/atlas_world_web/frontend/01_shell_and_styles.html):
  - Add responsive styles for the 2-level vertical switcher, translucent uniform pins, and Hero Portrait card with guaranteed `0px` overlap against `#zoneBgmDock` on `1280×800` and `390×844`.

## Task 4 — Verification, Review & Ship
- Extend `tests/atlas-web-record-map.test.mjs` with multi-realm/multi-floor switching, `hunter_zone`/`mvp`/`raid_boss` marker rendering, `floor_portal` transitions, and `hero_portrait` card assertions.
- Run `validate_studio_hierarchy.py --check`, `node --test tests/atlas-web-record-map.test.mjs`, and `atlas_records_probe.mjs`.
- Independent Code Reviewer subagent check -> `ATLAS_MAX_WORKERS=1 psrw ship --no-deploy` -> restart `:8788` -> verify `HTTP 200` on `?r=world:world-history-cradle-of-embers`.
