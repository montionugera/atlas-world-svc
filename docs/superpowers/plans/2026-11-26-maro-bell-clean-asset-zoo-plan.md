# Maro Bell Clean Asset Zoo — Production Plan (Genshin / Blue Protocol Standard)

**Date:** 2026-11-26  
**Status:** Owner-Approved Direction (All 3 Decisions Locked)  
**Target Worktree:** `F-274` (`feat/F-274`)  
**Benchmark:** Genshin Impact (Mondstadt) / Blue Protocol (Asterleeds)

---

## 1. Locked-In Owner Decisions

1. **Visual Benchmark:** **Genshin Impact / Blue Protocol** — crisp clean architecture, fluffy normal-transferred foliage & soft grass matching terrain 1:1, real translucent animated shader water, vibrant yet grounded sunlit palette (zero plastic neon green, zero melted clay).
2. **Production Pipeline:** **100% Clean Blender Modular Kit + ComfyUI Seamless Stylized Textures (`$0` on `mont-pc` Dual RTX 3090)** in all hero areas.
   - **BANNED for Hero Buildings, Fountains, Trees, Bushes, Stairs, Bridges:** AI-3D meshes (Tripo/Meshy) — proven blobby at 1–2m player eye level, baked solid clay water, un-cuttable interiors, and floating/stretched terrain seams.
3. **Milestone 1 Gate:** **Asset Zoo First (`game-client/scenes/towns/maro_bell_asset_zoo.tscn`)** — inspect every single hero asset side-by-side with the `1.55m` player character at 1–2m distance and get explicit owner approval BEFORE assembling the `20×20m` Hero Courtyard `.tscn` or expanding to a full town.

---

## 2. Clean Asset Architecture & Technical Standards

| Asset Category | Geometry Source | Texture / Material Source | Key Anti-Defect Invariant |
|---|---|---|---|
| **Ground, Road & Curb** | Flat `Y=0.000m` mesh + beveled 3D limestone curb (`H=0.10m`) | ComfyUI seamless limestone flagstones + `stylized_ground` noise blend + `maro_v3_genshin_grass.gdshader` | **Zero square splat texels**; continuous world-space FBM blend; grass blades color-matched 1:1 to ground |
| **Trees & Bushes** | Blender 4.5 smooth gnarled trunk/roots (`Y=-0.15m`) + dark inner volume core + 24–32 cupped radial leaf cards | ComfyUI zero-halo RGBA clusters (`leaf_cluster_emerald`, `leaf_cluster_blossom`) + `maro_v3_foliage_tree.gdshader` | **Radial lobe-center sphere-transferred normals** + inner solid core = fluffy cloud shading, **zero paper-card X-crosses** |
| **Astrolabe Fountain** | Blender 4.5 octagonal beveled ashlar basin (`r=2.6m`, rim `H=0.68m`) + machined concentric brass rings | ComfyUI seamless ashlar stone + PBR brass + `maro_fountain_water.gdshader` + animated parabolic water-jet ribbons + splash foam rings | **Zero baked clay water**; waist-high human scale relative to `1.55m` player; geometrically sharp metal rings |
| **Hero Townhouse / Walk-In Hall** | Blender 4.5 clean architectural mesh (`8.5×7.0×8.2m`, real `0.35m` wall thickness, open `2.2×2.8m` door, recessed mullioned windows, timber framing, overhanging gable roof) | ComfyUI seamless ashlar, cream stucco plaster, oak timber, cobalt-indigo slate roof tiles (all with derived normal maps) | **Zero Boolean cutting**; true crisp walk-in interior + `SmartCameraOccluder` roof cutaway; sharp at 50cm |
| **Modular Stairs + Street Props** | Blender 4.5 flush modular stone stairs matched to `1.20m` stone terrace + wrought-iron brass lantern + bench + striped market stall | ComfyUI seamless stone/timber/fabric textures | **Zero floating steps, zero white skirt slabs**; walkable collision verified by runtime walk test |
| **Lighting & Shadows** | `DirectionalLight3D` (`4096px` shadow atlas, `MaxDistance=65m`, `Parallel4Splits`), soft sunlit sky | `Msaa2X`, grass/foliage `CastShadow=Off` or soft canopy caster, `gpu_med_ms <= 8ms` | **Crisp `<2cm` shadow texels**, smooth `60 FPS` interactive playtest |

---

## 3. Execution Phases & Quality Gates

### Phase 2A — ComfyUI Seamless Stylized PBR Texture Pack (`$0`, `mont-pc`)
- **Output:** `game-client/assets/textures/env/maro-clean/` (1024×1024 PNGs + derived normal maps; `.import` sidecars with `compress/mode=2`).
- **6 Seamless Borderless Material Tiles** (uniform edge-to-edge, ZERO corner bushes/flowers/vignettes, verified on a 2×2 tile wrap sheet):
  1. `cobble_flagstone_albedo.png` (+ `_normal.png`)
  2. `ashlar_limestone_albedo.png` (+ `_normal.png`)
  3. `cream_plaster_albedo.png` (+ `_normal.png`)
  4. `indigo_roof_slate_albedo.png` (+ `_normal.png`)
  5. `warm_oak_timber_albedo.png` (+ `_normal.png`)
  6. `stylized_bark_albedo.png` (+ `_normal.png`)
- **Reuse Verified Zero-Halo Foliage Sprites:** `maro_v3_leaf_cluster_emerald.png` and `maro_v3_leaf_cluster_blossom.png`.
- **Gate 2A:** Inspect `clean_textures_sheet_1024.jpg` (2×2 wrap proof for every tile) — reject & regenerate any tile with visible seams, corner blobs, or baked directional shadows.

### Phase 2B — Clean Blender 4.5 Modular Asset Forge (`tools/blender/maro_clean_kit/`)
- Deterministic Python scripts generating plain glTF 2.0 `.glb` assets (`<= 3 MiB` each, `min_y == 0`, clean UVs, vertex normals preserved):
  1. `build_clean_foliage.py` → `tree_emerald_fluffy.glb`, `tree_blossom_fluffy.glb`, `bush_emerald_large.glb`, `bush_blossom_small.glb` (smooth bark trunk + inner shaded core + cupped radial sphere-normal canopy cards).
  2. `build_clean_fountain.py` → `astrolabe_fountain_clean.glb` (octagonal beveled ashlar basin + brass spouts + machined concentric Astrolabe rings, **water excluded** so Godot mounts real animated shader water + parabolic jet streams!).
  3. `build_clean_townhouse.py` → `maro_townhouse_walkin_body.glb` + `maro_townhouse_walkin_roof.glb` (separate roof node for crisp `SmartCameraOccluder` cutaway + solid interior floor/walls/hearth/beams).
  4. `build_clean_props.py` → `curb_border_straight.glb`, `terrace_stairs_120cm.glb`, `street_lantern_clean.glb`, `plaza_bench_clean.glb`, `market_stall_clean.glb`.
- **Gate 2B:** Run `glb_inspect` on every GLB (verify triangle counts, grounded `min_y=0`, UV presence, sphere normals on foliage, file sizes).

### Phase 2C — Real `.tscn` Asset Zoo Assembly & 12-Angle 1–2m Close-Up Audit
- **Scene:** `game-client/scenes/towns/maro_bell_asset_zoo.tscn` (100% real Godot `.tscn`, directly editable in Godot Editor!).
- **Controller:** `game-client/src/World/MaroBellAssetZoo.cs` (player movement, camera orbit, teleport keys `1..5` to each exhibit, `ATLAS_VERIFY_ASSET_ZOO=1` automated capture + physics checks).
- **5 Clean Exhibits along a flat `Y=0` promenade (`x = -20, -10, 0, +12, +22`):**
  1. Ground + Flagstone Road + Beveled Curb + Genshin Grass Meadow
  2. Fluffy Emerald & Blossom Trees + Volumetric 3D Bushes
  3. Clean Astrolabe Fountain + Real Animated Water Shader + Flowing Jet Streams + Splash Foam
  4. Clean Walk-In Townhouse / Guild Hall + Auto Roof Cutaway
  5. Flush `1.2m` Stone Terrace + Modular Stairs + Street Lantern + Bench + Market Stall
- **Gate 2C (Hard Pre-Owner Verification):**
  - `dotnet build game-client/GameClient.csproj` (`0w/0e`)
  - `ATLAS_VERIFY_ASSET_ZOO=1 /Users/pasitnusso/.local/bin/godot-bg --path game-client res://scenes/towns/maro_bell_asset_zoo.tscn` → `VERDICT PASS`, `GROUNDING_CHECK floating=0`, `WALKIN_CHECK PASS`, `STAIRS_CHECK PASS`, `gpu_med_ms <= 8.0 ms`
  - `audit_godot_imports.py --strict-3d` (exit 0) & `ATLAS_SKIP_STUDIO=1 node scripts/check_asset_manifest.mjs` (exit 0)
  - Inspect **12-panel 1–2m close-up sheet (`asset_zoo_closeup_audit.jpg`)** with BOTH agent eyes AND unprimed `vision_qa(rubric="raw")`. Fix ANY defect before presenting!

### Phase 2D — Owner Live Playtest & Sign-Off
- Deliver verified `play_maro_bell_asset_zoo.sh` + preview links + direct Godot Editor `.tscn` path.
- **Stop & wait for explicit owner approval of every Asset Zoo exhibit** before starting Phase 3 (`20×20m` Hero Courtyard `.tscn`).
