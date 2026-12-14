# anim_pack: `kevin_f_basic_motions_2_6.res`

Builds the female humanoid `AnimationLibrary` (`Idle`, `Walk`, `Run`).

- `build_res.gd`: the builder, byte-identical to `build.script_source` in
  `game-client/assets/characters/animations/kevin_f_basic_motions_2_6.res.provenance.json`. Do not reformat it.
- `anim_pack_humanoid_f.json`: clip table, expected SHAs and import contract. It documents the build;
  the script does not read it.
- Check: `node --test tests/contract-anim-pack.test.mjs` (runs in Gate 1).

## Inputs

Paths are relative to `OpenBot/Shared/reviews/elf-motion-410/`. The GLBs are never committed (public repo).

| File | Path | SHA-256 |
|---|---|---|
| Idle | `pilot-1b-r4-out/mixamo_f_idle_classic.glb` | `37d9ab50c250c1083a17a5a410b9850c9b53e899a0f73f95202ce86aa1bb8ee0` |
| Walk, Run | `pilot-1b-out/kevin_f_basic_motions_2_6.glb` | `307fda6a680c264f3a117e892174e467d7855ec58f541c817ea44d2d320e680d` |

As of 2026-12-14 the Walk/Run GLB is **not on disk**, so the full `.res` cannot be rebuilt until it is restored.

## Build

Godot `4.7.2.stable.official.ed1daf0bf`, in a throwaway project (never in `game-client/`):

```sh
D=/tmp/anim-pack-1; R=$HOME/OpenBot/Shared/reviews/elf-motion-410
mkdir -p $D/src $D/tools
printf 'config_version=5\n\n[application]\nconfig/name="elf-motion-410-r4-res-import"\n' > $D/project.godot
cp tools/anim_pack/build_res.gd $D/tools/
cp $R/pilot-1b-r4-out/mixamo_f_idle_classic.glb $R/pilot-1b-out/kevin_f_basic_motions_2_6.glb $D/src/
cp $R/pilot-1b-r4-out/godot-r4-evidence/mixamo_f_idle_classic.glb.import $D/src/
shasum -a 256 $D/src/*.glb   # must match the table
# add $D/src/kevin_f_basic_motions_2_6.glb.import (see Import contract)
godot --headless --path $D --import
godot --headless --path $D --import
godot --headless --path $D -s tools/build_res.gd -- mixamo_f_idle_classic
shasum -a 256 $D/assets/characters/animations/kevin_f_basic_motions_2_6.res
```

## Determinism

Build twice in two fresh directories. Both SHAs must equal
`3e8f557ebb0dc286c5a551f4c3c01d6ce19741cf93f2d9dc606f218bedeb78bc`.
Do not overwrite the committed `.res` to make them match.

## Import contract

Scene (glTF) importer, `SkeletonProfileHumanoid`, Overwrite Axis, `fix_silhouette` off, normalized position
tracks, remove unimportant positions and unmapped bones, default optimizer.

The per-bone `_subresources` blocks are in the provenance JSON: `import.idle_subresources` (Mixamo idle) and
`import.subresources` (Kevin). The original Kevin `.glb.import` was in a temporary project and is not on disk;
a `.import` rebuilt from `import.subresources` has not been verified to give the same bytes.

## Godot 4.7.2 `except_bone_transform` bug

With `retarget/remove_tracks/except_bone_transform` on, Godot 4.7.2 removes rotation tracks by a shifted
index (Idle kept 1/56 tracks, 135-162 out-of-bounds errors). Keep the flag **off**; `build_res.gd` drops every
track that is not a Position3D/Rotation3D/Scale3D bone track on `%GeneralSkeleton`.
