# F-396 plan — Clover South Gate walkable-zone contract + 8 playtest P1s (#326)

Brief (canonical): `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-clover-playtest-polish-326.md`.
Hard limits: `content/maps/clover-south-gate.height.bin` byte-identical; no `atelier/asset-forge/**`; no promote.

## Frozen contract (commit "contract freeze", stubs compile; lanes fill bodies, never change signatures)

| Symbol | File (owner lane) | Semantics |
|---|---|---|
| `HuntingZoneSceneLoader.WalkableSurfaceMetaKey = "walkable_surface"` | loader (L2a) | node meta; loader builds colliders on `WalkableSurfaceLayer`: MultiMeshInstance3D -> one BoxShape3D per instance; ZoneAssetAnchor / MeshInstance3D -> trimesh of its visual meshes |
| `ScatterExclusionMetaKey = "scatter_exclusion"` | loader (L2a) | node meta; footprint joins `Handle.ScatterExclusions` |
| `SolidPropLayer=1<<0`, `WalkableSurfaceLayer=1<<4`, `CameraBlockerLayer=1<<5`, `CameraCollisionMask` | loader (L2a) | anchor `ColliderShape` bodies stay on SolidPropLayer; foliage canopies get camera-only bodies on CameraBlockerLayer |
| `Handle.ScatterExclusions : List<Aabb>` (world) | loader (L2a) | walkable nodes + every non-foliage hydrated anchor footprint (+0.15 m) + `scatter_exclusion` nodes; filled before grass Build/Scatter |
| `BiomeGrassCarpet.MaxBladeHeightM=0.22`, `MaxBladeWidthM=0.05`, `Build(doc,kit,exclusions)`, `MeasureBlades(carpet)`, `IsExcluded(x,z,list)` | grass (L2a) | blades 0.10-0.18 m tall, 0.025-0.04 m wide incl. instance scale; `CarpetRouteMargin >= 0.25`; Scatter honors exclusions too |
| `TerrainElevation.MaxStepUpM=0.45`, `SampleWalkableHeight(x,z,doc,world,curY)`, `ResolveWalkableMove(...)` | terrain (L2a) | raycast down on WalkableSurfaceLayer from curY+MaxStepUpM (NaN: from high), result = max(terrain, hit); move = obstacle grid -> walkable bypasses steep-slope block -> else ResolveSteepSlopeMove |
| `UnifiedMapDocument.RebuildStaticObstacles` | map doc (L2a) | authored `staticObstacles[]` indexed into `_spatialObstacleGrid` (world = server - ServerCenter, / scale; slab ground-1 .. ground+5) |
| `SmartCameraOccluder.CameraProbeRadius=0.2`, `MinCameraDistance=0.35`, `RegisterZoneScene(root)`, `static ResolveCameraPullback(space,focus,desired,mask)` | occluder (L3) | sphere sweep focus->desired; skip MultiMesh batches for fading |
| `PlaytestSandboxRoot.ScaleReferenceHeightM=1.40`, `ApplyScaleReferenceHeight(m)`, `MeasureAvatarHeight()`, `PlaceAvatarForVerify(x,z,yaw)`, `SolveThirdPersonCamera(focus,yaw,pitch,dist)` | sandbox (L4) | live MainCamera uses SolveThirdPersonCamera; locomotion uses ResolveWalkableMove; zone scene registered with occluder |

## Lanes (team-org.json, one worktree, disjoint files)

1. **content-docs** — `docs/walkable-zone-contract.md`, `content/maps/clover-south-gate.json` (+9 `kit_shoreline_boulder_arc_*` obstacles).
2. **godot-world-audio** — L2a runtime: `BiomeGrassCarpet.cs`, `HuntingZoneSceneLoader.cs`, `TerrainElevation.cs`, `UnifiedMapDocument.cs`. L2b scene+gate: `clover-south-gate.tscn`, `kit_waystation_cluster.tscn`, `kit_shoreline_boulder_arc.tscn`, `ZoneShowcaseCapture.cs`, `CloverSouthGateVerify.cs`.
3. **godot-core** — `SmartCameraOccluder.cs`.
4. **godot-char-battle** — `PlaytestSandboxRoot.cs`.

## Integration (orchestrator)

Godot 4.7.2 `godot --path game-client res://scenes/verify/clover_south_gate_verify.tscn` (ATLAS_CLOVER_SHOT_DIR) -> 0 reasons; BakedHeightGridParity; contact sheet; jev_qa (<=2 rounds); validate_org check-diff; precheck; `psrw ship --no-deploy`.
