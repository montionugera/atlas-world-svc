# Character pipeline v2 W2B: modular avatar runtime Implementation Plan

Goal: execute the W2B brief (`OpenBot/Shared/plans/2026-12-08-female-elf-w2b-godot-runtime-brief.md`) inside `game-client/**` only. Inner loop: `dotnet build game-client/GameClient.csproj` (~2 s). Gate 1 once via `psrw ship --no-deploy`.

1. `SecondarySpringPhysics.cs`: 2-arg ctor `(slotSkeleton, colliderSkeleton)`; 1-arg ctor delegates with the same skeleton. Colliders, facing and root/foot velocity read `_colliderSkeleton`; root `sec_*` bones allowed only when the skeletons differ; thigh capsules (`LeftUpLeg→LeftLeg`, `RightUpLeg→RightLeg`), capsule span 4 → 6.
2. New `ModularAvatarAssembler.cs`: `EquipOutfit` (Skin BindName rebind onto master, 1 mm rest parity, fail closed), `EquipAccessory` (BoneAttachment3D + slot skeleton + 2-arg springs), body-region `Visible` masks, `Unequip`, `Step(delta)` for accessory springs.
3. `EntityView.cs`: `FaceMesh`/`HeadMesh` node names count as face skin.
4. `WeaponSocket.cs`: staff/bow/halberd catalog + scale factors.
5. `WardrobeModal.{cs,tscn}`: remove static knight; runtime preview instance; weapons via `WeaponSocket`; pilot outfit/hair items via assembler.
6. `render-spec.json`: `kindDefaultRender.outfitPart|hairPart = model3d`.
7. Scratch headless probe (untracked) for the assembler + 2-arg springs; then reviewer, then `psrw ship --no-deploy`.
