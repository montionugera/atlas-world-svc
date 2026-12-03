# Maro Bell v3 — Concept-Art Overhaul Spec (Plate 4 Hero Kit, `I-400`)

> [!IMPORTANT]
> **Audit Status (`self-grill-audit`, `Model: "pro"`):** All **7 P0/P1 findings + P2 risks** caught during independent spec audit have been resolved in this revision before spending any generation credits.
> **Owner-Locked Direction:** Preserve the verified `maro_bell_v3_town` circular walkable topology & 120 Hz physics (`F-311`), and upgrade the town's visual kit to sculpted painterly 3D Hero Kit assets faithful to the approved **4-Plate Maro Bell v3 Production Concept Pack** (`content/concept-art/images/maro-bell-v3-*.webp`).

---

## 1. Live Generator Balance & Smart Hybrid Routing (Measured `2026-12-03`)

| Generator | Live Balance | Cost / Asset | Empirical Routing Rule (`GENERATORS.md`, 2026-11-15) | Planned Usage (`I-400`) |
|---|---|---|---|---|
| **Tripo `v3.1-20260211`** (`tools/env_tripo.py`) | **`6,630` cr (`$66.30`)** | `30` cr (`$0.30`) | **Primary for architecture, doorways, open arches, curtain walls, bastion towers, and branched tree trunks** (`orientation: align_image`, native `--face-limit`, preserves wall footprints & recesses). | **7 pieces = `210` cr (`$2.10`)** (max redo cap `2` = `60` cr → hard ceiling `270` cr / `$2.70`) |
| **Meshy Web** (`tools/meshy_web_bot.py` via Chrome, NEVER API key) | **`78` cr** (`0` monthly + `78` perm; `1,000` monthly resets `2026-12-05T17:24Z`) | **`35` cr** (single-image Standard + Private + **free in-browser `15K` Remesh** via real CDP pointer click, NEVER JS `.click()`) | **Primary for chunky organic/stone rocks** (keeps crisp crack lines & faceted planes on all sides). | **1 piece (`H6`) = `35` cr** (`--cap 40`, retains **`43` permanent credits** reserve; zero wait for Dec 5 reset) |

---

## 2. Size-Tiered 3D Triangle Budget & Plate 4 Hero Kit Contract

> [!IMPORTANT]
> **Owner Standing Rule (`2026-12-03`) — Size-Tiered 3D Triangle Budgets** (persisted in Vault `04-maro-bell-v3-production-concept-pack-ref.md` and to be committed into `.agents/skills/env-architecture-3d/SKILL.md` + `AGENTS.md` on the `F-NNN` branch):
> - **Small (`< 5,000` tris):** small props, furniture, fences, lamps, bare tree trunk base
> - **Med (`< 20,000` tris):** 1F cottages, curtain wall modules, corner bastion towers, faceted cliff outcrops, complete hero trees
> - **Large (`< 40,000` tris):** 2F townhouses, market shops, grand guild/inn halls
> - **XLarge (`< 60,000` tris):** monumental hero landmarks (Open-Arch Giant Golden Maro Bell Sanctuary)
> - **File-Size Guard (`audit_godot_imports.py --strict-3d`):** Every exported `.glb` MUST stay **`<= 2.8 MiB`** (`< 3 MiB` hard gate) with external `1024×1024` VRAM-compressed `.png` albedo (`compress/mode=2`, zero embedded images).

All outputs live in `game-client/assets/models/env/maro-bell-v3/hero/` (keeping `maro_v3_*.glb` untouched so `F-306` proof slice `maro_bell_v3_slice_finish.tscn` and distant `OuterHouseMM` keep 100% zero regression).

| ID | Hero Asset (`hero/*.glb`) | Generator | Size Tier & Target Tris (`<= 2.8 MiB`) | Canonical Size `[W, H, D]` (m) | Exact Town Wiring (Zero-Squish & Blast-Radius Safe) |
|---|---|---|---|---|---|
| **H1** | `hero_maro_bell_sanctuary.glb` | Tripo `v3.1` + Blender open-arch & spun-gold bell pass | **XLarge (`< 60K`)** — `40k–50k` | `[15.6, 26.0, 15.0]` | `Lot_Sanctuary_Cathedral` (`1` lot, `id: "sanctuary_cathedral"`). **Hard invariant:** open central arch with sky visible behind suspended giant golden bell! |
| **H2** | `hero_house_cottage_1f.glb` | Tripo `v3.1` | **Med (`< 20K`)** — `12k–16k` | `[6.8, 7.6, 5.6]` | Maps to existing catalog IDs `house_1f_a` + `house_1f_b` (`23` lots; preserves `id.begins_with("house_1f")` shadow rule at `TownV3Finish.gd:3629`). |
| **H3** | `hero_house_market_2f.glb` (+ `$0` terracotta-roof albedo variant `hero_house_townhouse_2f_terra.glb` via Blender/PIL RGB grade) | Tripo `v3.1` | **Large (`< 40K`)** — `22k–30k` | `[7.6, 11.2, 6.2]` | Slate-roof `H3` maps to `house_2f_a`/`house_2f_c` (`23` lots); terracotta variant maps to narrow `house_2f_b` (`6` lots, `[8.2, 11.6, 6.6]`, keeping `sy ≈ 0.98–1.06` — **prevents `H4` 3.3m roof-hitbox squish!**). |
| **H4** | `hero_house_guild_2f.glb` | Tripo `v3.1` | **Large (`< 40K`)** — `26k–35k` | `[12.2, 14.5, 13.2]` | Strictly mapped to wide hero lot `Lot_Guild_Hall_Hero` (`12.3×13.5 m`, `id: "guild_hall_hero"`). |
| **H5a** | `hero_curtain_wall.glb` | Tripo `v3.1` + Blender X-end planarize/cap at `x = ±5.000 m` | **Med (`< 20K`)** — `10k–14k` | **`[10.0, 7.5, 2.4]`** (exact match to `/ 10.0` span math!) | Replaces `maro_v3_curtain_wall.glb` on baked wing walls (`Wall_*`) + `17` `scenic_curtain_walls` ring spans (MultiMesh). Identical `(y,z)` end profiles pass `env_gate.py:290-294`. |
| **H5b** | `hero_bastion_tower.glb` | Tripo `v3.1` | **Med (`< 20K`)** — `12k–16k` | `[6.8, 13.5, 6.8]` | Replaces `maro_v3_gate_tower.glb` on all 8 `Gate_*` towers (parameterized `gate_kit.tower_size`, zero hardcoded `5×12×6` divisors!) + **every corner/endpoint vertex of `scenic_curtain_walls`** via 1 `MultiMeshInstance3D`. Existing `maro_v3_gate_arch_bridge.glb` lintels stay open-passage and color-matched to limestone. |
| **H6** | `hero_cliff_rock_faceted.glb` | **Meshy Web** (`35` cr, Standard+Private + free `15K` Remesh) | **Med (`< 20K`)** — `12k–16k` | `[14.0, 12.0, 10.0]` | **EXCLUSIVELY** replaces major `cliffs` & `waterfall_cliffs` (`~30–40` instances via `1` `MultiMeshInstance3D`). **NEVER** replaces `_cliff_mesh_a/b` on `FoundRocks` or `ShorelineMaskRocksMM` (prevents miniature grassy cliffs in riverbeds & keeps scene tris bounded!). |
| **H7** | `hero_tree_broadleaf.glb` | **Tripo `v3.1`** (gnarled trunk `~4k` Small) + **Blender** (dense volumetric layered leaf-card crown `~5k–6k`) | **Med (`< 20K`)** — `<= 10k` total | `[6.8, 9.2, 6.8]` (**lowest leaf `>= 5.0 m`** per `env-architecture-3d/SKILL.md:30,59`!) | **EXCLUSIVELY** replaces the `8` baked inner trees + `55–70` clearance-verified `inner_grove_pts` via **`1` shared trunk MM + `3` palette canopy MMs (Emerald / Golden / Sakura) = `4` draw calls total**. **NEVER** replaces the `~1,600` outer `woodland_belts` trees (protects GPU budget!). |

---

## 3. Deterministic Blender Normalization & Godot Import Contract

Script `tools/town_pipeline_v3/normalize_hero_kit.py`:
1. **Axis & Origin:** `+Y` up, **front door / facade strictly facing `-Z`** (verified per piece on 6-view flat-light turntable), `min_y = 0.0 ± 0.01 m`, ground footprint centered at `(0, 0) ± 0.02 m`, transforms applied (`scale = 1,1,1`).
2. **Cleanup & Tileability:** Strip AI base plates under `y = 0.02 m`; for **H1**, guarantee open central arch sky pass-through + crisp suspended golden bell; for **H5a**, planarize & weld-match both end planes at `x = ±5.000 m` on the `0.5 m` grid.
3. **Strict Godot 4.7 Import Contract (`audit_godot_imports.py --strict-3d`):**
   - Extract albedo to external `1024×1024` `.png` (`compress/mode=2` VRAM + mipmaps); **0 embedded GLB images**; **0 colliders**; **0 forbidden glTF extensions** (`KHR_mesh_quantization`, `EXT_meshopt_compression`, Draco, WebP); **GLB size `<= 2.8 MiB`**.
   - Ensure all 5 required `.glb.import` parameters checked by `audit_godot_imports.py:60-66` are written cleanly via Godot import and audited green.
   - Write `<piece>.env.json` sidecar + generation ledger per piece.
4. **Per-Piece Checker Gate BEFORE Scene Integration:** `atlas-3d:glb_inspect` + 6-view flat-light turntable compared side-by-side against its Plate 4 crop via `atlas-3d:vision_qa` (`>= 7.5/10`, `0 P0/P1`).

---

## 4. Godot Engine Integration (`maro_v3_house_fade.gdshader`, `TownV3Finish.gd`, `TownV3TownBackdrop.gd`)

- **Shader Parity (`maro_v3_house_fade.gdshader`) — Zero Uniform Clash:**
  - Keep `fade_amount : instance_index(0)` (smooth ~25% translucent ghost + `TownWalkRig.cs` `CastShadow = Off` at `0.35f`) and `fade_player_pos : instance_index(1)`.
  - Match `maro_v3_house_trim_atlas.gdshader`'s exact instance uniform signatures:
    - `instance uniform vec4 district_plaster_tint : instance_index(2) = vec4(1.0);` (modulates albedo subtly via `mix(vec3(1.0), district_plaster_tint.rgb, 0.32)`)
    - `instance uniform vec4 district_roof_tint : instance_index(3) = vec4(1.0);`
  - Add `uniform float albedo_saturation : hint_range(0.0, 1.5) = 0.88;` so `--color-check` stays `12/12 PASS` (`neon=0.00%`, `cobalt <= 0.5%`, `crush=0.00%`).
- **Hero Material Cache (`TownV3Finish.gd::_apply_house_materials`):** When `_is_town` skins a textured Hero GLB (`sm is BaseMaterial3D` with `sm.albedo_texture != null`), bind a cached `ShaderMaterial` (`maro_v3_house_fade.gdshader`) keyed by texture RID in `_house_mat_cache` (`54` buildings × `1` surf = `54` DC, saving `54` DC over `F-311`!).
- **Inner-Tree Clearance (`build_town_finish_kit.py`):** Place `55–70` inner-town trees (`inner_grove_pts`) with **`min_walk_dist >= 2.2 m`**, **`min_mass_dist >= 2.2 m`**, **`>= 2.6 m` from urban props**, **`ground_y >= 0.80 m`**, and **`H7` lowest leaf `>= 5.0 m`** (keeping `walk_cases_driver.gd` `sightlines` + `camera` + `lanes` + `exits` 100% GREEN).
- **Blast-Radius Guards:** `maro_bell_v3_slice_finish.tscn`, `maro_bell_v3_town_greybox.tscn`, `maro_bell_v3_town.baked.json`, `OuterHouseMM`, `woodland_belts`, `FoundRocks`, `ShorelineMaskRocksMM`, and `maro_bell_v2*` remain untouched.

---

## 5. Multi-Agent Waves (`wave-team`, `Model: "pro"`) & Acceptance Gates

1. **Wave 1 (Asset Gen + Normalize + Per-Piece QA):** Clean Plate 4 crops → generate `H1–H5b, H7-trunk` (Tripo `v3.1`, `210` cr) + `H6` (Meshy Web, `35` cr, fixing CDP remesh click first) → `normalize_hero_kit.py` → `glb_inspect` + 6-view turntable `vision_qa` (`>= 7.5/10`).
2. **Wave 2 (Parallel MECE Lanes):** `godot-client` (`maro_v3_house_fade.gdshader`, `TownV3Finish.gd`, `TownV3TownBackdrop.gd`) + `tooling-tests` (`build_town_finish_kit.py` → `maro_bell_v3_town_finish_kit.json`, plus persisting tiered tri budget into `.agents/skills/env-architecture-3d/SKILL.md` & `AGENTS.md`).
3. **Wave 3 (Verify + 1:1 Self-Crop + Dual Independent Falsifiers):**
   - `audit_godot_imports.py --strict-3d` (EXIT 0) · `dotnet build` (`0` err/warn)
   - `walk_cases_driver.gd` (120 Hz): **`DRIVER_RESULT GREEN failures=0`** (all 9 groups)
   - `verify_finish_slice.gd`: **`VERDICT PASS`** (zero `F-306` regression)
   - `verify_finish_town.gd`: **`VERDICT PASS`** (`draw_calls <= 350`, `frame_med_ms <= 16.7`, `fade_ok=true`, `prop_colliders=46/46`)
   - `town_falsifier_gate.py --color-check`: **`12/12 PASS`**
   - Builder 1:1 self-crop check + Dual Independent Falsifiers (`Model: "pro"`): Visual Concept-Match vs Plates 1–4 (`>= 8.0/10`, `0 P0`, `0 P1`) + Engine/Silent-Failure Falsifier (`PASS`).
4. **Wave 4:** Surgical remediation (3-strike cap) → playable `.sh` script for owner → `psrw ship --no-deploy` to `release/1.37`.
