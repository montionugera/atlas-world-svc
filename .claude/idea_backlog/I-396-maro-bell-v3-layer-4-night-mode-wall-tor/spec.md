# Spec Draft — Maro Bell v3 Layer 4: Night Mode, Wall Torches & Day/Night Bridge (`I-396`)

- **Status:** Captured Follow-Up Idea (split from `I-395` per Owner Decision D2, 2026-12-02)
- **Prerequisite:** `I-395` (Full Town 54 buildings with 2-surface house kit where Surface 1 isolates glass/lanterns).

## Scope
1. **C# Day/Night Bridge (`TownGreyboxV3.cs` + `DayNightCycleController.cs`):**
   - Bridge plain C# `DayNightCycleController` (`DayNightCycleController.cs:23`) into `TownGreyboxV3.cs` / finish scene driving `"Sun"` (not hardcoded `"DirectionalLight3D"`) and `ShaderMaterial` (`maro_sky_clouds.gdshader`, not `ProceduralSkyMaterial`), exposing a smooth `night_factor` (`0.0 -> 1.0`) to `TownV3Finish.gd`.
2. **Door Sconce & Street Lantern Material Wiring:**
   - Add `mat_lantern_glass` to `HouseBuilder.mat_names` (`build_maro_v3_house_kit.py:45–54, 762`) and `_house_material_map()` (`TownV3Finish.gd:2302`).
   - Wire `street_lantern_clean.glb` mat_maps (`TownV3Finish.gd:2535, 3717`) so lantern panes glow via `mat_lantern_glass.tres` (`is_lantern_pane=1.0`, `emission_cap=3.20`) independently from leaded window glass (`mat_window_glow.tres`).
3. **Wall Torches (`คบเพลิง`) & Forward+ Night Light Pools:**
   - Sculpt $0 wrought-iron `maro_v3_wall_torch.glb` + flickering flame `GPUParticles3D` mounted via Asset-Anchored Sockets on city gates, fortified walls, and guild/tavern entrances.
   - Spawn distance-culled shadowless Forward+ `OmniLight3D` warm amber pools (`#FFAE52`, range `7–11m`), toggled off (`0` overhead) during daytime.
4. **Night Mode Automated Verification Gate:**
   - Extend `town_falsifier_gate.py` (`L24, 211, 290`) with `--night-frames` support so `22:30` night renders are evaluated with night-appropriate exposure/glow criteria (instead of daylight `crushed_black <= 1.5%`) and verified by Dual Independent Falsifiers.
