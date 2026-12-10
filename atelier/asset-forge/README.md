# Asset Forge

Pipeline for turning a Blender kitbash into a validated, game-ready
character `.glb`: **AUTHOR** (Blender, interactive) → **BAKE** (headless
Blender export) → **VALIDATE** (Khronos + game rules) → **INTAKE**
(transactional manifest write) → **VERIFY** (existing rails: drift-gate,
Storybook, headless probes).

This README is the AUTHOR runbook plus the command reference for the rest
of the pipeline. See `docs/superpowers/specs/2026-07-15-asset-forge-design.md`
for the full design.

## Scale source of truth

Player heights come from one place: `content/studio/world_history_and_concept.json#character_scale_law`
(range 1.10-1.60 m, reference 1.40 m, per-race `race_heights_m`, boss floor 9.80 m).
Python builders import `REFERENCE_HEIGHT_M` / `get_race_height_m` from `scripts/lib/scale_anchor.py`;
`forge.config.json#playerScaleAnchor` and `kinds.mvpBoss` mirror the law, and
`tests/scale-ssot.test.mjs` plus `tests/test_validate_studio_hierarchy.py` (law / forge / `server-rs` races) fail on drift.

## Stage: AUTHOR (Blender, interactive — this is guidance, not a script)

1. **Import a donor.** Open Blender and import a rigged character glb from
   `art-source/seed/kenney-mini-characters/*.glb` (CC0). This is your
   kitbash base — it already carries the shared rig and the 32 Kenney
   animation clips.

2. **May change** (creative latitude):
   - Mesh geometry — sculpt, reshape, swap parts between donors.
   - Materials.
   - Textures — new colormap, or a per-mob texture.

3. **Must not change** (mechanically enforced by VALIDATE — see the
   troubleshooting table below):
   - Armature bone names and hierarchy.
   - Armature modifiers.
   - Animation clip names.

   The whole point of the kitbash strategy is that the 32 shared Kenney
   clips come free and already match the `AnimationController`'s default
   clip-map. Breaking rule 3 doesn't just look wrong in Blender — VALIDATE's
   `skeleton` and `clips` checks will fail the bake outright.

4. **Scale to target.** Donors are ~0.7u tall; the delivery spec (and
   VALIDATE's `height` rule) require **1.6–2.0u**. Scale the whole kitbash
   up (~2.4×) and apply transforms.

   > **Caution:** applying scale on an armature can distort animation
   > location F-curves. If it does, VALIDATE's `height`/`clips`/`skeleton`
   > checks will catch it on the next bake — that's the loop-back this
   > pipeline is built around, not a special case to code around.

   #### Working apply-scale procedure
   Verified during the first real authoring session (mob_aggressive_brute,
   donor character-male-b, factor 2.7218). Do NOT use object-level scale +
   `Ctrl+A → Apply Scale` — applying scale on the armature does not adjust
   pose-bone location F-curves, and parented meshes make the apply order
   ambiguous. Scale the DATA directly, all three pieces with the same
   factor `f = 1.8 / current_height`:

   1. **Bone rests** (edit mode): `eb.head *= f; eb.tail *= f` for every
      edit bone.
   2. **Mesh vertices** (object mode, both meshes): `v.co *= f`.
   3. **Animation location F-curves** (every action): for each fcurve whose
      `data_path` ends with `"location"`, multiply keyframe `co[1]`,
      `handle_left[1]`, `handle_right[1]` by `f` (the donor set has 126
      such curves; rotations/scales need no change).

   All object scales stay `(1,1,1)` throughout — nothing to apply. Verify
   with data-level measurements (`v.co.z` min/max), not `object.bound_box`,
   which caches stale values until the depsgraph re-evaluates.

5. **Save** to:

   ```
   art-source/bespoke/<asset_name>/source/<asset_name>.blend
   ```

   `<asset_name>` is `snake_case` (matches VALIDATE's `naming` rule once
   baked to `<asset_name>.glb`). This path is Git LFS (see `.gitattributes`).

## Stage: BAKE

Headless Blender export — deterministic, asserts Blender ≥ 4.5, exports
glTF 2.0 binary with transforms applied, textures embedded, animations
included, feet pivot preserved. Also stamps provenance
(`asset.extras.atlasForge`: Blender version + source `.blend` sha256).

```bash
bash atelier/asset-forge/bake.sh <src.blend> <out.glb>
```

`$BLENDER` overrides the Blender binary path (default:
`/Applications/Blender.app/Contents/MacOS/Blender`).

## Stage: VALIDATE

Two layers: the official Khronos `gltf-validator` (structural conformance),
plus this repo's game rules (height, pivot, clips, skeleton, budgets,
naming, license, provenance — see the troubleshooting table below).

```bash
node atelier/asset-forge/validate.mjs <out.glb> --kind character
```

Also runs over an entire manifest (this is what CI runs):

```bash
node atelier/asset-forge/validate.mjs --manifest game-client/assets/manifest.json
```

Prints `FAIL <rule>: <detail>` / `WARN <rule>: <detail>` lines and exits
non-zero iff there are failures. `bespoke`-tier entries fail hard on game
rules; `seed`-tier entries only warn (the known seed-scale bug is tracked
as an F-002 follow-up, not something CI should redden today).

Kind `pipelineCharacter` (F-174, Tripo + Mixamo characters pulled from Asset
Studio): height 0.90-1.60 (the scale law band `playerScaleAnchor.heightRangeM`
1.10-1.60, floored at `transitionalValidatorFloorM` 0.90 until the legacy 0.94-1.05 m
NPCs are rescaled), at most 15,000 triangles, at most 3,145,728 bytes
(`maxBytes`; legacy cap kept so `npc:maro_folk_girl` at 2,949,984 B passes), textures up to 1024. `requiredStates` are idle/walk/run/attack/death;
`optionalStates` (combat_idle, block, hit, ready_in, ready_out) are checked
only when `--anims` maps them, and any `--anims` value may be a list of clip
names (all must exist). The kind carries its own `rigReference`
(`rig-reference/mixamo-65.bones.json`); `fixedExtras` in a rig reference pins
an extra joint to one exact parent (`handslot.r` under `prop_weapon_r`).

```bash
node atelier/asset-forge/validate.mjs <glb> --kind pipelineCharacter --anims '<json>'
```

Modular kinds `outfitPart` and `hairPart` (F-375, character pipeline v2) are
swappable parts on the meshy-humanoid 24-bone master (`masterRig`). They need
no clips (`requiredStates: []`) and no height range. Their rules are scoped to
`"modular": true` kinds only, so legacy kinds keep today's behaviour:

| Rule | `outfitPart` | `hairPart` |
|---|---|---|
| `triangles` / `bytes` | 15,000 / 2,936,012 B (SSoT) | 3,500 / 629,145 B |
| `pivot` | X/Z centred and feet on the ground | X/Z centred only (`groundPivot: false`) |
| `skeleton` | exact meshy-humanoid core (`rigReference`) | no core reference (`rigReference: []`) |
| `skeleton-grammar` | every non-master joint is `sec_…_<1-3>`; `skirt_*` is banned | same |
| `skeleton-topology` | `sec_…_1` hangs off the master `secParents`; `sec_…_k` off `_(k-1)` | same |
| `skeleton-cap` | at most 30 extras | at most 12 (`maxExtraBones`) |
| `skin-weights` | always checked; `JOINTS_1` (>4 influences) FAILS | same |
| `rest-pose` | part and base both carry all 24 master joints; every shared joint position and bone length within 1.0 mm, rotation within 0.01 rad | not checked |

The rest-pose base comes from `--base-glb <glb|json>` (a JSON file is
`{"joints": {name: [x, y, z]}, "parents": {name: parent}, "bases": {name: [9 unit rotation-column numbers]}}`,
world metres; every master joint needs a `bases` row), or
in manifest mode from the entry's `baseSkeleton` (a manifest key or a path).
An `outfitPart` with no base fails closed, and modular kinds ignore `--tier seed`
(nothing is demoted to a warning). Inverse bind matrices are not compared yet.

```bash
node atelier/asset-forge/validate.mjs <glb> --kind outfitPart --base-glb <base.glb>
node atelier/asset-forge/validate.mjs <glb> --kind hairPart
```

## Stage: INTAKE (transactional)

Runs VALIDATE first (any failure aborts with zero side effects), then
copies the glb into `game-client/assets/characters/` and writes the
manifest entry atomically, then runs the drift-gate
(`scripts/check_asset_manifest.mjs`). Any failure after validation rolls
back the manifest and removes the staged glb — re-running is always safe.
The drift-gate also checks clip names (F-174, guard V): every manifest `anims`
value must name a clip that exists in the entry's glb, and an entry that maps
`combat_idle` must map idle, walk, run, attack and death too.

```bash
node atelier/asset-forge/intake.mjs <out.glb> --key <manifest-key> --license "<license text>" [--dry-run]
```

- Add the license entry to `art-source/LICENSES.md` **before** running
  intake — VALIDATE's `license` rule checks the ledger, and intake calls
  VALIDATE first.
- `--dry-run` reports the actions that would be taken (validate, copy,
  manifest write, drift-gate) without touching the filesystem.
- On success, intake prints a reminder:

  > **Commit the Godot `.import` sidecar together with the glb** — otherwise
  > other machines re-import the asset with different settings.

  Godot writes a `<name>.glb.import` file the first time it imports the
  asset; that file is normal git (not LFS — see `.gitattributes`) and must
  land in the same commit as the glb.

### Studio mode (F-174, pull-only, nothing committed)

The repo is public, so an owner-generated Tripo + Mixamo character is never committed.
Intake records where it lives in Asset Studio and lets `studio-pull` fetch the bytes.

```bash
node atelier/asset-forge/intake.mjs --from-report <batches/NAME/report.json> --slug <slug> \
  --key <manifest-key> --kind pipelineCharacter --dest-name <file.glb> [--dry-run] [--anims '<json>']
node atelier/asset-forge/intake.mjs --studio-asset <id> --tag <tag> --key <k> --kind pipelineCharacter --dest-name <file.glb>
```

- The sha256 comes from the Asset Studio API record of the asset (never from `sheet.json`, never from
  hashing the local file). The tag must be one of the record's tags. Bytes land in the gitignored
  `game-client/studio-cache/<sha256>.glb`, verified against that sha256. Nothing is copied into
  `game-client/assets/`, and no `.import` reminder is printed (nothing is committed).
- The entry is pull-only: `pull{from, assetStudioAsset, tag, sha256}`, `scene res://studio-cache/<sha256>.glb`,
  `license: "studio-private"` (`--license` is not taken). Rollback restores the manifest and never
  deletes the cache file. Normalize runs in memory only; an asset that needs it is refused.
- `anims` defaults to `pipelineClipMap` in `forge.config.json` (clip names in `pipelineClips`), so a new
  pipeline character needs no hand-written JSON. Unknown state keys (a typo such as `combat_idel`)
  and empty clip lists are refused; allowed keys come from the kind's required + optional states.
- `--dest-name` is required: the cache file is named by sha256, but the naming and ledger rules need
  the shipped name (add its `art-source/LICENSES.md` row first, licence `studio-private`).
- `--dry-run` reads the record and checks the tag, never downloads the media, and writes nothing.
- Modular kinds (`outfitPart`, `hairPart`) are studio mode only (copy mode is refused), refuse any
  `--anims`, and need `--slot '<json>'` with `slot`, `hideBodyRegions` (distinct values from
  torso/arms/legs/hands/feet), `attachBone` (a master rig joint), `baseSkeleton`, `rights`; each kind's
  `requiredSlotFields` lists the mandatory ones (outfit: slot, hideBodyRegions, baseSkeleton, rights;
  hair: slot, attachBone, rights). The fields are written flat on the manifest entry, and an
  outfit's `baseSkeleton` feeds the rest-pose check. The drift-gate still needs the kind in
  `content/asset-taxonomy.json` before a real modular intake can land.
- The last line is `intake: done in N.N s · credits spent S / est E (batch NAME total) · gen G s`
  (wall time plus the batch's Tripo credits), or `· credits n/a (no batch report)`.

### Hero female elf modular set (F-386, F-389, F-390)

`scripts/build_elf_modular_hero.py` builds the hero elf from CC0 VRoid donors (license firewall, exit 2 on anything
else) and, with both outfit flags, conforms the owner's private Meshy Round-1 outfit GLBs onto the base skeleton:

```bash
blender -b --factory-startup --python atelier/asset-forge/scripts/build_elf_modular_hero.py -- \
    --out-dir game-client/studio-cache \
    --outfit-scout-glb <private>/Meshy_AI_Linde_Folk_Glaze_Singer_*.glb \
    --outfit-vanguard-glb <private>/Meshy_AI_Azure_Vanguard_*.glb \
    [--ref-plates <plate.png> ...] [--preview-dir DIR] [--sync-release-cache]
```

Outputs (gitignored cache only; never commit them): `char_elf_f_base` (violet eyes), `hair_elf_long_wave`
(silver-lavender, native donor bangs kept by a protected decimation, 2.2x cupped temple blossom + ribbon), `outfit_elf_hearthbloom_scout` (the Linde Folk
Glaze-Singer robe under the kept slot id; hides `torso, feet`, so bare thighs and forearms show the base),
`outfit_elf_silvercrest_vanguard` (plus the `outfit_elf_cala_knight` path alias for Wave 3B; hides `torso, arms,
legs, feet`), `acc_elf_silvercrest_capelet` (draped half-capelet, hairPart, `Spine` + 6 `sec_cape_*`),
`elf_f_pilot.slots.json`, and `elf_hero_report.json` (L/R symmetry, vanguard wrist overlap, per-clip poke-through,
slate faces deleted/repainted, skin-locked verts, relief push on the triangulated robe, bang verts kept;
`tests/elf-hero-builder.test.mjs` checks it when present). The mannequin is trimmed spatially, never by colour
(`TRIMS`: collar plane, mirrored cuff/wrist planes, the bare-thigh band between boot cuff and shorts hem); the only
colour test (`is_slate`) removes leftover cool-slate mannequin faces within 4.5 cm of base skin (deleted over shown
skin, repainted skin tone over hidden torso). Robe faces over shown skin take that skin's weights (`skin_lock`) and a
pose-aware `relief` pass pushes out any face a base clip pokes through, until all 5 clips report 0. The
contact sheet pins the canonical Linde Folk sheets (`content/concept-art/images/character-race-*.webp`). Base cloth is routed by material: the `Tops`
collar goes to `BodyTorsoMesh`, `Shoes` cuffs to `BodyFeetMesh`, so `FaceMesh` and `BodyLegsMesh` carry none.

### Formula B Linde Folk pilot (F-393, F-394)

`scripts/build_formula_b_character.py` remeshes the owner's private Meshy Linde Folk GLBs onto the base master rig
(recipe `recipes/formula_b_linde.json`; outputs only to the gitignored `game-client/studio-cache`), and
`scripts/formula_b_gates.mjs` checks the built cache (neck clearance, neck seam step <= 3 mm / poke <= 0.5 mm, any
open loop, budgets, bone grammar, rest parity; F-398: neck-band glTF vertices <= 12% of the outfit, no outfit triangle
edge over 0.08 m). The builder splits outfit edges over 0.075 m after the collapse, keeps the outfit closed through the
neck seat, and gives double-wall lining vertices the weights of the outer shell they face:

```bash
blender -b --factory-startup --python atelier/asset-forge/scripts/build_elf_modular_hero.py -- --out-dir game-client/studio-cache
blender -b --factory-startup --python atelier/asset-forge/scripts/build_formula_b_character.py -- \
    --recipe atelier/asset-forge/recipes/formula_b_linde.json --sources-dir <dir with the Meshy GLBs> \
    --out-dir game-client/studio-cache
node atelier/asset-forge/scripts/formula_b_gates.mjs --report game-client/studio-cache/formula_b_report.json
blender -b --factory-startup --python atelier/asset-forge/scripts/render_formula_b_sheets.py -- \
    --recipe atelier/asset-forge/recipes/formula_b_linde.json --cache game-client/studio-cache --out-dir <review dir>
```

The hair slot `hair_elf_glaze_bob` is built from the CC0 `Sendagaya_Shino.vrm` donor (long hair, `HAIR_02` clip
primitives stripped, <= 3,500 tris). `formula_b_report.json` records per outfit the relax shift, neck hug (ring faces
added), shoulder-line gap to the base body, boot skinning (boot vertices per side, hem vertices stripped of foot
weight), skin re-tint (slate, crown-coloured and painted-skin texels, FaceMesh skin RGB), bake-bleed texels filled, and
the neck-stump paint.
Godot renders come from a windowed (not `--headless`) Mono run with `ATLAS_VERIFY_MODULAR_OUTFIT=1
ATLAS_RENDER_MODULAR_OUTFIT=<dir>` (`~/.local/bin/godot-bg --path game-client --rendering-method forward_plus`).

## Command block (end-to-end)

```bash
# 1. Author in Blender (see AUTHOR above), save to art-source/bespoke/<name>/source/<name>.blend

# 2. Bake
bash atelier/asset-forge/bake.sh art-source/bespoke/<name>/source/<name>.blend /tmp/<name>.glb

# 3. Validate
node atelier/asset-forge/validate.mjs /tmp/<name>.glb --kind character

# 4. Add a row to art-source/LICENSES.md BEFORE intake

# 5. Intake (dry-run first if unsure)
node atelier/asset-forge/intake.mjs /tmp/<name>.glb --key mob:aggressive --license "CC0 (Kenney Mini Characters, kitbashed)" --dry-run
node atelier/asset-forge/intake.mjs /tmp/<name>.glb --key mob:aggressive --license "CC0 (Kenney Mini Characters, kitbashed)"

# 6. Commit the glb + its .glb.import sidecar together, plus the LICENSES.md and manifest.json changes
```

Pipeline character from Asset Studio (the sergeant), pull-only:

```bash
node atelier/asset-forge/intake.mjs \
  --from-report ~/asset-studio-private/atlas-3d-plan/batches/p5-existing/report.json \
  --slug npc-lantern-hollow-watch-sergeant \
  --key npc:lantern_hollow_watch_sergeant --kind pipelineCharacter \
  --dest-name lantern_hollow_watch_sergeant.glb
```

## Troubleshooting (by VALIDATE rule name)

| Rule | What it checks | Typical cause | Fix |
|---|---|---|---|
| `structural` | Khronos glTF-Validator errors | Broken export (bad UVs, invalid accessor, etc.) | Re-export from Blender; check for Blender console errors during BAKE |
| `height` | Bounding-box Y ∈ configured range (character: 1.6–2.0u) | Scale not applied, or applied to the wrong object | Re-check step 4 of AUTHOR — apply scale on the whole kitbash, not just the mesh |
| `pivot` | Feet on ground plane (`\|minY\| ≤ 0.02u`), X/Z centered (`≤ 0.1u`) | Origin not at world origin, or object offset after kitbash edits | Move object origin to feet-center before baking; re-center in Blender |
| `clips` | Every required state (idle/walk/run/attack/death) maps to an existing clip name | Clip renamed or deleted during editing | Never rename clips (AUTHOR rule 3); check `forge.config.json`'s `defaultClipMap` if using a non-standard mapping |
| `skeleton` | Bone-name set matches one `rigReference` file exactly (see Skeleton contract) | Bones added/removed/renamed, or armature modifier changed | Never touch armature bone names/hierarchy (AUTHOR rule 3); diff against the reference joints file |
| `skeleton-core` / `-grammar` / `-topology` / `-cap`, `skin-weights` | Extra bones on `kaykit-core` (see Skeleton contract) | Core joint missing or re-parented, bad extra-bone name, wrong parent, too many extras, bad weights | Fix the bone named in the detail line |
| `triangles` | ≤ per-kind budget (character: 10 000) | Sculpt/kitbash added too much geometry | Decimate or simplify mesh; budgets live in `forge.config.json` |
| `textures` | ≤ per-kind max texture size (character: 1024×1024) | New texture exported oversized | Downscale texture before baking |
| `resources` (warning) | External resource (e.g. a texture URI) resolves on disk | Texture file missing next to the glb | Only relevant for non-embedded exports; BAKE embeds textures by default |
| `naming` | Filename is `snake_case`, no spaces, `.glb` | `<asset_name>` used spaces/CamelCase | Rename the `.blend` and re-bake to match `^[a-z0-9_]+\.glb$` |
| `license` | Asset key has a row in `art-source/LICENSES.md` | Ledger entry not added before intake | Add the row (see command block step 4), then re-run |
| `provenance` (warning) | `asset.extras.atlasForge` stamp present | Glb was hand-exported instead of baked via `bake.sh` | Not a hard failure — but prefer `bake.sh` so provenance is traceable |

## Skeleton contract

`forge.config.json` `rigReference` lists the accepted skeletons:
`kenney-mini`, `kaykit-adventurer` (41 joints, with IK/control helpers) and
`kaykit-core` (the same rig minus its 18 `IK-*` / `*IK.*` / `control-*`
helpers, 23 joints). Each `*.bones.json` holds `joints` and their `parents`
(nearest ancestor that is a skin joint, `null` at the top); regenerate with
`node extract-bones.mjs <glb> [--allow-extras]`.

A glb whose joints match any reference exactly passes, as before.
`kaykit-core` sets `allowExtras: true`: a glb is checked against it instead
when it is the closest reference (smallest joint-set difference) and the glb
holds its core joints or carries any `sec_*` / `prop_*` joint. A reference
without a `parents` map skips the parent checks with a `skeleton-core` warning:

| Rule | Check |
|---|---|
| `skeleton-core` | Every core joint present, with the reference parent |
| `skeleton-grammar` | Each extra matches `sec_<part>_<l\|r\|c>[f\|b]<chain 0-9>_<1-4>` (part: hair, hem, cloth, cape, sleeve, bag, beard, tail, ear, acc) or `prop_<weapon\|shield\|hat\|back\|fx>_<l\|r\|c>` |
| `skeleton-topology` | `sec_…_1` hangs off `secParents` (`sleeve` also `sleeveParents`); `sec_…_k` hangs off `_(k-1)` of the same chain; `prop_*` hangs off `propParents` |
| `skeleton-cap` | At most 30 extras |
| `skin-weights` | Skinned primitives: ≤ 4 influences (`JOINTS_1` warns; fails on modular kinds), no all-zero vertex, weights (`WEIGHTS_0` + `WEIGHTS_1`) sum to 1 ± 1e-3 (normalized u8 ± 2/255, u16 ± 2/65535 per weight set; a non-finite weight fails; `JOINTS_1` without `WEIGHTS_1` warns) |

Anything else keeps the single `skeleton` FAIL naming the closest reference.
Adding `kaykit-core` also turns six bare 23-joint rigs in the game-client
manifest (`mob:aggressive`, `mob:balanced`, `mob:defensive`,
`mob:double_attacker`, `mob:hybrid`, `npc`) from a `skeleton` warning into an
exact match.
`normalize-anim` ignores `sec_*` / `prop_*` tracks when it decides whether a rig
is crushed. `intake.mjs --kind <kind>` (default `character`) picks the
`forge.config.json` kind.

## Layout

```
atelier/asset-forge/
  package.json          # own Node context: @gltf-transform/*, Khronos validator
  forge.config.json     # per-kind budgets, default clip map
  bake.sh / bake_export.py   # headless Blender export + stamping
  validate.mjs          # structural + game rules
  intake.mjs            # transactional intake
  rig-reference/*.bones.json   # accepted skeletons (see Skeleton contract)
  lib/                  # shared glb/manifest helpers
  tests/                # jest + fixture glbs
```

This package's dependencies are isolated from the `colyseus-server`/`client`
pnpm workspace — a third Node context in the repo, by design.

> **Godot extracted textures are runtime dependencies.** Godot's glb import
> EXTRACTS embedded textures to `<asset>_<name>.png` next to the glb, and the
> imported scene depends on them at runtime (the dependency lives in the binary
> `.scn`, invisible to grep). Commit them together with the glb and `.import`
> sidecar — deleting them as "orphans" breaks the asset in-game while the
> storybook (which reads the raw glb) keeps looking fine.
