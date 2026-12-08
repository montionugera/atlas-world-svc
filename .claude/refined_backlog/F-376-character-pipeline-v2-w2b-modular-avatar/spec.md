---
title: "Character pipeline v2 W2B: modular avatar runtime (ModularAvatarAssembler, 2-arg springs, wardrobe swap)"
id: F-376
status: refined
from_idea: I-463
---

# Character pipeline v2 W2B: modular avatar runtime (ModularAvatarAssembler, 2-arg springs, wardrobe swap)

Brief: `TASK-ATLASWORLD-CHAR-FEMALE-ELF-MODULAR-PILOT` (#271, Wave 2B `godot-runtime`), `OpenBot/Shared/plans/2026-12-08-female-elf-w2b-godot-runtime-brief.md`. Upstream spec: `OpenBot/Shared/reviews/atlas-world-svc/character-pipeline-v2-female-elf-pilot-spec.md` (Rev 2, Audy preflight `PASS 7d3c341a`, M2a/M2b/M2c/M3/L1 folded). Follows F-375 (W1 validator, `aea7428c`). Lane: `godot-client`, edits strictly inside `game-client/**`.

## Problem

The Godot client cannot swap outfits or hair at runtime. `CharacterCustomization.cs` only tints hair and drives 5 eye blendshapes. `WardrobeModal.cs` armor/hair/sets items have `AssetPath = null`, and weapons hang off a hardcoded floating mount (`Position (-0.48, 0.85, 0.35)`), not the hand. `WardrobeModal.tscn` hardcodes a static `player_knight.glb` child. `SecondarySpringPhysics` skips any `sec_*` bone whose parent is `< 0` and reads colliders, facing and root velocity from the same skeleton it drives, so a hair slot with its own `Skeleton3D` gets no body collision. There are no thigh colliders, so hems pass through legs.

## Why now

W1 (F-375) shipped the `outfitPart`/`hairPart` validator and intake. W2A authors the female-elf pilot GLBs (pull-only `game-client/studio-cache/`), and W2C (`ModularOutfitVerify.cs`, `VerticalSliceRoot.cs` hook, renders) needs this runtime to render proof.

## Sketch

- **New `game-client/src/World/ModularAvatarAssembler.cs`** over one avatar root:
  - `EquipOutfit(slot, PackedScene, hideBodyRegions)`: moves every skinned `MeshInstance3D` of the outfit under the master `Skeleton3D` (container `ModularSlot_<slot>`), duplicates its `Skin`, rebinds each bind by `BindName` (falling back to the outfit skeleton's bone name) to the master bone index, keeps inverse bind matrices. Fails closed (nothing attached) on an unknown bone or a rest-pose delta `> 1.0 mm` against the master.
  - `EquipAccessory(slot, PackedScene, attachBone)`: mounts the part under a `BoneAttachment3D` on `attachBone` (`Head` / `Spine02`) with the inverse of that bone's global rest, so a part authored in model space (W1 `hairPart`: X/Z-centred, free Y) sits where it was authored. The part keeps its own slot `Skeleton3D`; a 2-arg `SecondarySpringPhysics(slotSkeleton, masterSkeleton)` drives its `sec_*` chains.
  - Body-region masking: `BodyTorsoMesh`/`BodyArmsMesh`/`BodyLegsMesh`/`BodyHandsMesh`/`BodyFeetMesh` toggled by `node.Visible` (accepts W1 region names `torso`…`feet` or node names). A region stays hidden while any equipped slot hides it.
  - `Unequip(slot)` frees the slot's nodes and restores masks. Zero `AddBone`/master-skeleton mutation.
- **`SecondarySpringPhysics`**: keep the 1-arg ctor (same behaviour); add `(Skeleton3D slotSkeleton, Skeleton3D colliderSkeleton)`. Colliders, facing (`DetectRestFacingSignZ`) and root/foot velocity come from `colliderSkeleton`. Root `sec_*` bones are accepted only when the two skeletons differ. Add left/right thigh capsule colliders (`UpLeg`→`Leg`).
- **`EntityView.ApplyAnimeToonShading`**: treat both `FaceMesh` and `HeadMesh` nodes as face skin (eye/decal surfaces still classified first).
- **`WeaponSocket`**: catalog + scale factors for staff/bow/halberd (KayKit 1.8 m source → 0.90–1.20 m characters); one public `EquipByKey` for every weapon key.
- **`WardrobeModal.{cs,tscn}`**: drop the static `player_knight.glb` ext_resource/child; `_Ready` instances the preview avatar at runtime (pilot `res://studio-cache/char_elf_f_base.glb` when present, else `res://assets/characters/player_knight.glb`). Weapons go through `WeaponSocket` (hand socket); armor/hair pilot items with a scene path go through `ModularAvatarAssembler`; missing pull-only files are a logged no-op.
- **`game-client/assets/render-spec.json`**: `kindDefaultRender` gets `outfitPart` and `hairPart` → `model3d`.

Out of scope: `VerticalSliceRoot.cs` (W2C #274), `content/**` (incl. `asset-taxonomy.json`), `ModularOutfitVerify.cs` + renders (W2C), any GLB authoring (W2A), manifest-driven slot metadata in C#.

## Acceptance criteria

- [ ] `dotnet build game-client/GameClient.csproj` succeeds with 0 warnings-as-errors and 0 new warnings in touched files.
- [ ] `git diff --name-only release/1.39...HEAD` lists only `game-client/**` and backlog metadata; no change to `VerticalSliceRoot.cs`, `TerrainElevation.cs`, `PlaytestSandboxRoot.cs`, `HuntingZoneSceneLoader.cs`, `MapChunkStreamer.cs`, `content/**`.
- [ ] `git grep -l "res://studio-cache/" -- 'game-client/*.tscn' 'game-client/*.tres' 'game-client/*.import'` is empty (Guard W), and `WardrobeModal.tscn` no longer references `player_knight.glb`.
- [ ] `ModularAvatarAssembler.cs` contains no `AddBone` call; `SecondarySpringPhysics(Skeleton3D)` still exists and `AnimationController` is unchanged.
- [ ] A headless Godot probe (scratch, untracked) using one existing rigged GLB as both base and outfit shows: outfit meshes re-parented under the master skeleton with every bind resolved, the listed body regions hidden and restored on `Unequip`, A→B→A swap leaves 0 leaked `ModularSlot_*` nodes, and a 2-arg spring on a cloned slot skeleton reports `ActiveLinkCount > 0` with finite bone poses after stepping.
- [ ] `game-client/assets/render-spec.json` maps `outfitPart` and `hairPart` to `model3d`; `node scripts/check_asset_manifest.mjs` passes.
- [ ] `scripts/precheck.sh` (Gate 1, via `psrw ship --no-deploy`) passes.
