---
title: "Clover South Gate F-400 visual polish and MultiMesh winding guard (#L166)"
id: F-400
status: refined
from_idea: I-486
---

# Clover South Gate F-400 visual polish and MultiMesh winding guard (#L166)

Canonical brief (owner-approved, Audy preflight PASS 0e22d668):
`/Users/pasitnusso/OpenBot/Shared/briefs/atlas-clover-f400-visual-polish.md`. Lane `godot-world-audio`, $0.

## Problem

F-396 passed walkable-zone mechanics, but visual QA (`falsifier-findings.md#L166`) found 4 on-disk causes:
inside-out `MM_stair_cheeks` (negative basis determinants), a 5.00 m landing `MM_stair[8]` cutting
+64.9 cm into the uphill bank (plus small pokes on upper treads), three `maro_v2_stone_cobble.gdshader`
mode/uniform traps that turn terrace/stair/abutment stone dark cool grey, a jagged abutment road seam,
`shrub_meadow_cluster_03` on stair steps 0-3, and shot 15 / shot 04 avatar framing/occlusion.

## Why now

Closes #L166 so Clover South Gate can pass Umi Gate C; release/1.41 is open.

## Sketch

Scene + shader-uniform + capture-framing fixes in `clover-south-gate.tscn`,
`maro_v2_stone_cobble.gdshader` (backward-compatible `stair_riser_color` uniform) and
`ZoneShowcaseCapture.cs` (2 fail-closed guards). `clover-south-gate.height.bin`,
`HuntingZoneV3Lookdev.cs`, `MapChunkStreamer.cs` untouched.

## Acceptance criteria

- [ ] Every `MultiMeshInstance3D` instance basis determinant > 0; `multimesh_negative_det_count == 0` in `gpu_report.json` (fail-closed).
- [ ] Landing `MM_stair[8]` ~3.40 m wide; risers 0.18-0.22 m; exposed-tread `stair_terrain_poke_count == 0` in `gpu_report.json` (fail-closed).
- [ ] `shrub_meadow_cluster_03` no longer overlaps stair steps 0-3.
- [ ] `Mat_terrace_stone`, `Mat_stair_stone` (`stair_riser_color`), `Mat_abutment_paving` (surface_mode 6) use warm limestone uniforms; maro-bell default riser colour unchanged.
- [ ] Abutment approach lip sinks into bank grade; `bridge_deck_hit_ratio = 1.0`.
- [ ] Shot 15 frames the full 1.40 m avatar with `live_camera_line_of_sight == true`; shot 04 avatar sightline unoccluded.
- [ ] `dotnet build` 0 errors, `ATLAS_VERIFY_HEIGHTGRID` PASS, `check_content.mjs` 0 fail, `check_world_digest.mjs` matches; height.bin sha256 unchanged.
- [ ] 12-shot 1920x1080 Forward+ Metal capture at `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/f400-final/` + `f400-verify.png`.
- [ ] Gate 1 green; `psrw ship --no-deploy` into release/1.41.
