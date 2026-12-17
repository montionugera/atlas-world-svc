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

# `humanoid_f_v1.glb` (9-clip library, F-440)

A GLB made only of bones and clips: `Idle`, `Walk`, `Run`, `CombatIdle`, `Attack_1H_1..3`, `Hit`, `Death`.
The `.res` above and `build_res.gd` are untouched.

- `anim_pack_humanoid_f_v1.json`: the pins (sources, SHAs, per-clip length, track count, loop). The builder reads it.
- `animlib.gd`: shared clip loader. `build_glb_v1.gd`: writes the GLB. `verify_glb_v1.gd`: re-reads the GLB and compares every clip with its source at 120 samples per second (pass: worst <= 0.05 deg and <= 0.1 mm).
- The scripts live here but run from a throwaway project that holds them as `res://tools/*.gd` (the builder preloads `res://tools/animlib.gd`).
- The approved table is stated as literal values in `tests/contract-anim-pack.test.mjs`. It must equal the pins, `humanoid_f_v1.contract.json` and the C# table, so editing the pins alone fails.

| Clip | Source | Length | Tracks | Loop |
|---|---|---|---|---|
| Idle | `mixamo_f_idle_classic.glb` `37d9ab50…8ee0` | 10.0 | 53 | yes |
| Walk, Run | `kevin_f_basic_motions_2_6.glb` `307fda6a…680d` | 0.8, 0.6 | 56 | yes |
| CombatIdle, Attack_1H_1/2/3, Hit, Death | `kevin_f_melee_2_1_1.glb` `026380c3…74c5` | 1.3333334, 1.1, 1.4, 1.3, 1.0, 1.5 | 57 | CombatIdle only |

## Build and verify (Godot 4.7.2 mono: `godot-bg`, never 4.8)

The vendor GLBs and their `.glb.import` files are never committed.

```sh
D=/tmp/anim-build-1; SRC=<dir holding the 3 GLBs and their .glb.import files>
mkdir -p $D/src $D/tools
printf 'config_version=5\n\n[application]\nconfig/name="anim-pack-v1-build"\n' > $D/project.godot
cp tools/anim_pack/{animlib,build_glb_v1,verify_glb_v1}.gd $D/tools/
cp tools/anim_pack/anim_pack_humanoid_f_v1.json $D/pins.json
cp $SRC/*.glb $SRC/*.glb.import $D/src/
godot-bg --headless --path $D --import; godot-bg --headless --path $D --import
godot-bg --headless --path $D -s tools/build_glb_v1.gd -- $D/pins.json $D/humanoid_f_v1.glb
godot-bg --headless --path $D -s tools/verify_glb_v1.gd -- $D/pins.json $D/humanoid_f_v1.glb
```

Build in two fresh folders. Both must hash to
`3c9a7f6ce030862b1810e0b6edd568ee566d437ee727b3092bbed41920c60f77` (285,952 bytes); the verifier must print `VERDICT PASS`.
Output of every run must have 0 lines matching `leaked|still in use`.
A Kevin Idle in place of the Mixamo Idle fails the builder (`FAIL clip-pin Idle`) and the verifier (`FAIL Idle`).

Delivery uses the positional form (there is no `--glb` option): see `scripts/tests/promote-glb-anim-cli.test.mjs`.
