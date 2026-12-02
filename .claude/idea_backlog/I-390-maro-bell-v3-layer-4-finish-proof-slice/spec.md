---
title: "Maro Bell v3 Layer 4 Finish: Proof Slice visual skinning, lighting and camera fade"
id: I-390
status: idea
date: 2026-12-01
target_release: "1.37"
---

# Maro Bell v3 Layer 4 Finish — Proof Slice (`maro_bell_v3_slice`)

## 1. Goal & Scope

Deliver **Town Pipeline v3 Layer 4 (Finish)** on the proven **Maro Bell v3 Proof Slice** (`maro_bell_v3_slice.json` → `maro_bell_v3_slice.baked.json`: outer south gate → river & bridge → main south gate → avenue with planting beds & trees → plaza edge → stair → NW terrace, 7 buildings) using real sculpted 3D meshes, painterly PBR materials, golden alpine lighting, animated river water, and smooth proximity camera fade — **strictly driven by `.baked.json` with zero mutation of v3 collision, walkability, or greybox tests**.

Once this Proof Slice passes all automated 120 Hz physics/fade gates and independent unprimed GPT `vision_qa` (`>= 8.0/10`, 0 P1 defects), the exact same data-driven `TownV3Finish` system will scale to the full 55-building `maro_bell_v3_town` in a follow-up feature.

### In Scope
- New finish scene: `game-client/scenes/towns/maro_bell_v3_slice_finish.tscn` (sibling to `maro_bell_v3_slice_greybox.tscn`, which stays **100% untouched**).
- Data-driven visual skinning controller: `game-client/src/World/TownV3Finish.gd` + declarative style/kit config `game-client/assets/data/towns/maro_bell_v3_finish_kit.json`.
- Multi-mesh proximity fade support in `game-client/src/World/TownWalkRig.cs` (preserving the greybox `StandardMaterial3D` path identically while enabling smooth `GeometryInstance3D.Transparency` fading for sculpted GLB buildings, gatehouses, walls, and railings).
- Finish-scene automated verification script + multi-angle Metal render probe + unprimed GPT `vision_qa`.

### Out of Scope
- Modifying `maro_bell_v3_slice.json`, `maro_bell_v3_slice.baked.json`, `maro_bell_v3_slice_greybox.tscn`, or any Layer 1–3 bake rules (`town_v3.py`).
- Scaling to the 55-building `maro_bell_v3_town` (next feature after Proof Slice QA sign-off).
- Market stalls, interactive NPCs, quest wiring, or paid 3D generation credits (0 credits — 100% existing VRAM-compressed Maro Bell sculpted assets & shaders).

---

## 2. Core Architectural Invariants (Rule of Iron)

1. **Zero Collision Mutation:** `TownV3Finish.gd` runs after `TownV3Geometry.gd` builds all `StaticBody3D`, `CollisionShape3D`, `Area3D`, and `Marker3D` nodes from `maro_bell_v3_slice.baked.json`. It **never** alters any `CollisionShape3D`, `collision_layer`, `Area3D` recovery volume, or spawn/teleport `Marker3D`.
2. **Single Source of Truth:** Every visual mesh position, rotation, footprint size, and door orientation derives purely from `baked.json` + `plan.json` + `maro_bell_v3_finish_kit.json`. Zero hardcoded world coordinates in Godot scripts.
3. **Zero Walkway / Door Apron Intrusion:** Sculpted building GLBs fit strictly inside each mass's baked footprint `(w, h, d)` with front door (`local -Z`) aligned to the baked `door` edge normal (`dot(-Z, doorN) = +1.00`). Gate trim, banners, and lanterns stay outside the `8.2m` gate opening and above `lintel_clear_m = 4.5m`. Bed shrubs stay inset `>= 0.35m` inside `bed` polygons (`0` cobble spillover).
4. **Greybox Parity Untouched:** `maro_bell_v3_slice_greybox.tscn` and `./scripts/town-v3-slice-check.sh` remain 100% green and unchanged.

---

## 3. Visual Skinning Specification (0 Credits — Existing Verified Assets)

All assets below already exist on `release/1.37` and pass `audit_godot_imports.py --strict-3d` (`compress/mode=2`):

| Baked Kind / Element | Visual Treatment | Source Asset / Material |
|---|---|---|
| `walk` (`14` solids) | World-space box-projected UVs + tangents + vertex AO | `mat_v2_market_cobble.tres` (roads/forecourt), `mat_plaza_flagstone.tres` (`central_compass_plaza`, `terrace_landing_nw`) |
| `stair` (`3` solids) | `bridge_south_main` → cobble bridge deck + non-collidable stone arch piers underneath; `stair_craft_nw_entry` → slate treads flush to ramp slope; `shore_ramp_west` → weathered ashlar landing | `mat_v2_market_cobble.tres`, `mat_v2_terrace_slate.tres`, `mat_ashlar.tres` |
| `wall` (`113`), `post` (`14`), `retaining` (`127`) | Box-projected UVs + ground-AO vertex color; retaining walls get river wetline near `y <= 0.72m`; posts get coping caps | `mat_stone_coping.tres` (`wall`/`post`), `mat_ashlar.tres` (`retaining`) |
| `ground` (solved grid) | Smooth vertex normals + slope/elevation RGBA splat (`A` wet shore `y <= 0.8m`, `B` alpine cliff slope `> 30°`, `G` olive-gold meadow) | `mat_v2_alpine_terrain.tres` (`maro_clean_terrain_splat.gdshader`) |
| `water_floor` (`2`) & `water` (`river_south_bend`) | Wet river pebbles/sand beneath animated turquoise-jade alpine river with shoreline foam | `mat_v2_alpine_terrain.tres` (`A`), `mat_river_water.tres` (`maro_clean_river_water.gdshader`) |
| `mass` — 7 Buildings | Hide flat grey box; mount matching sculpted townhouse GLB inside `StaticBody3D/finish_visual` aligned to baked `door` (`-Z` → `doorN`); hide dark-brown `door__*` placeholder slabs | Exact 1:1 footprint match: `maro_v2_house_1f_a.glb` (`Guard_W`, `roof_microcase`), `1f_b` (`Stable_E`), `2f_a` (`Armory_In2`), `2f_b` (`Tavern_In1`), `2f_c` (`Gate_MidE`, `Alchemy_In3`) |
| `mass` — 2 Gates & 4 City Walls | Ashlar stone masonry on baked solids + parametric crenellations/merlons, stone arch voussoir band under `lintel`, hipped royal-blue/slate turret roofs on `tower_l`/`tower_r`, flanking `maro_bell_banner_clean.glb` & warm `street_lantern_clean.glb` | `mat_ashlar.tres`, `mat_stone_coping.tres`, `mat_roof_maro_blue.tres`, `maro_bell_banner_clean.glb`, `street_lantern_clean.glb` |
| `bed` (`3`) & `tree` (`4`) | Stone-curbed soil beds (`mat_stone_coping.tres` curb + rich earth top); replace flat green `tree__*` cylinders with sculpted fluffy trees (`tree_emerald_fluffy.glb` / `tree_blossom_fluffy.glb`) centered on baked trunk colliders; populate `bed_guild_courtyard` interior (inset `>= 0.35m`) with `bush_emerald_large.glb` + `bush_blossom_small.glb` | `tree_emerald_fluffy.glb`, `tree_blossom_fluffy.glb`, `bush_emerald_large.glb`, `bush_blossom_small.glb` |
| `recovery` (`Area3D`) | Hide red debug `MeshInstance3D` in Finish mode; keep `Area3D` volume 100% live | — |
| Sky & Lighting | Golden alpine `ProceduralSkyMaterial`, warm directional sun (`shadow_enabled = true`, PCF soft shadows), subtle cool azure ambient fill, ACES Filmic tonemap, gentle SSAO | Godot 4.7 Forward+ `WorldEnvironment` + `DirectionalLight3D` |

---

## 4. Camera Fade Extension (`TownWalkRig.cs`)

`TownWalkRig.UpdateFade()` and `CollectProximity()` currently only inspect a direct child named `"mesh"` with `StandardMaterial3D` `MaterialOverride`. For Layer 4 Finish:
- Keep the existing `StandardMaterial3D` path **100% unchanged** when a `camera_fade` body has no `"finish_visual"` child (zero impact on greybox tests and mutants).
- When a `camera_fade` body has a `"finish_visual"` child (or uses a `ShaderMaterial` on `"mesh"`), collect all descendant `GeometryInstance3D` nodes under that body, compute the combined AABB from its baked `"mesh"` (or `CollisionShape3D`), and smoothly drive `GeometryInstance3D.Transparency = 1.0f - alpha` (`0.0` opaque → `0.8` at `FadeMinAlpha = 0.2f`). Restore `Transparency = 0.0f` when `alpha >= 1.0f`.

---

## Acceptance criteria

- [ ] **Layer 1–3 Non-Regression:** `./scripts/town-v3-slice-check.sh` exits `0` (all 21 data tests + 120 Hz greybox walk cases + 23 controller mutants + 320 wall property cases GREEN).
- [ ] **Finish 120 Hz Physics Parity:** `walk_cases_driver.gd` run against `res://scenes/towns/maro_bell_v3_slice_finish.tscn` exits `0` with `DRIVER_RESULT GREEN failures=0` across all 9 groups (`lanes`, `exits`, `roof_reach`, `under_tier`, `blocks`, `sightlines`, `camera`, `comfort`, `scale`).
- [ ] **Finish Camera Fade Proof:** Live Metal probe verifies sculpted buildings/gates between camera and player reach `Transparency >= 0.70` and leave the player silhouette unobstructed.
- [ ] **Performance & Asset Hygiene:** `gpu_med_ms <= 10.0ms`, `draw_calls <= 350` on Metal Forward+ (1280×720), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits `0`, and zero GDScript/C#/shader errors in Godot log.
- [ ] **Independent Visual QA Gate:** 6 multi-angle Metal renders (`F01_SliceAerial`, `F02_SouthGateApproach`, `F03_BridgeAndRiver`, `F04_AvenueWalkAndTrees`, `F05_PlazaAndStairToTerrace`, `F06_CameraFadeCheck`) reviewed by unprimed GPT `vision_qa` side-by-side against `maro_bell_ref10_aerial.jpg` → **`>= 8.0/10` overall**, **`0` P1 defects**.
- [ ] **Interactive Playtest Script:** Verified `chmod +x` + `bash -n` `.sh` launcher to walk `maro_bell_v3_slice_finish.tscn` in Godot Mono 4.7.2 (`WASD`, `Shift`, `Space`, orbit mouse, `1–6` teleports).
