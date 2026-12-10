# Modular 3D Humanoid Character Pipeline & Recipe (`Meshy AI + VRoid + Mixamo`)

Canonical cross-session recipe for generating, rigging, assembling, and verifying modular 3D humanoid characters in `atlas-world-svc` with **swappable outfits, swappable hair, live anime face expressions, and zero sticky-feet / broken-head defects**.

Also indexed globally in `~/.claude/skills/game-character-3d/references/recipes.md` (§ *Modular 3D Humanoid Character & Swappable Outfit/Hair/Face Pipeline*).

---

## 0. v3 Contract — Whole-Body Outfit + Hair Socket + Face (Option 1, F-401, owner decision 2026-12-10)

**Formula B split-body neck-seam stitching is retired** (`#313/#317/#329/#331/#334`, `falsifier-findings.md#L155`): no `FaceMesh` neck cut, no headless outfit body, no neck-rim gate for whole-body skins. Sections 1–4 below describe the retired split-body route and stay only as history for `outfitPart`.

| Slot | Asset | Mount | Contract |
|---|---|---|---|
| Whole-body outfit | `elf_f_<slug>.glb`, kind `wholeBodyOutfit`, id `outfit:elf_f_<slug>` | skinned meshes rebind onto the 24-bone Master Skeleton (`char_elf_f_base.glb` hosts the clips) | ONE continuous head+neck+body+outfit mesh, capped bald scalp, manifest `hideBodyRegions: ["head","torso","arms","legs","hands","feet"]` |
| Hair | `hair_<race>_<style>.glb` (`hairPart`) | `BoneAttachment3D` on `Head` | wig must clear the scalp (below) |
| Accessories / weapons | `acc_*.glb`, `WeaponSocket` | `Head`, `Spine*`, `Weapon_R/L` | unchanged |

**`forge.config.json` `wholeBodyOutfit`:** `modular`, `wholeBody`, `cappedScalp`, `requireFaceMaterial`, `faceMaterialName: "Face"`, `standardFaceUvLayout`, `requireRestPose` (<= 1.0 mm / 0.01 rad per core joint vs `baseSkeleton`), `heightRange [1.10, 1.60]`, `maxTriangles 15000`, `maxBytes 3145728`, `maxExtraBones 12` (`sec_hem_*` / `sec_cape_*`), `maxTextureSize 1024`, `requiredStates []`, `requiredSlotFields ["slot","hideBodyRegions","baseSkeleton","cappedScalp","faceMaterial","rights"]`. `intake.mjs` checks `cappedScalp` (must be `true`) and `faceMaterial` (must equal `faceMaterialName`), and requires all six `hideBodyRegions`; `"head"` and both fields are refused on `outfitPart`.

**Face material + standard Face UV layout (`faceUvLayout`).** Every whole-body skin carries one opaque material named `Face` covering the front of the face, the eyes and the mouth, apart from its `*_SKIN` / `*_CLOTH` materials. Its UV is a front orthographic projection in a Head-anchored metric frame: `u = (x - frameXM[0]) / width`, `v = 1 - (y - (Head.y + frameYAboveAnchorM[0])) / height` (glTF UV, `v` down), so `u > 0.5` is the character's left (+X). Normalized boxes `[u0, v0, u1, v1]`: `leftEye`, `rightEye`, `browBand`. `validate.mjs` fails a missing, only, untextured or non-`OPAQUE` `Face`, any `Face` UV outside [0,1], any `Face` UV more than 0.01 off the front projection of its rest position (a flipped, mirrored or unprojected layout), and a `Face` UV set that misses either eye box. The base face albedo is eyebrow-free, and its iris is neutral grey luminance, so runtime tinting composites cleanly.

**Shared face textures on that UV** (studio-cache, pull-only): `iris_mask_standard.png` (`R` left iris, `G` right iris, `B` sclera + catchlight preserve) and `eyebrow_01_soft_arch.png`, `eyebrow_02_straight.png`, `eyebrow_03_confident.png` (white RGB, shape in alpha; `eyebrow_color` tints). Wave 1B `character_face.gdshader` uniforms: `iris_mask_texture`, `eye_color_left`, `eye_color_right` (equal unless heterochromia), `eyebrow_overlay_texture`, `eyebrow_color`, and a reserved `makeup_overlay_texture` slot (default transparent) for eye style, liner, blush and markings with no UV or material change.

**Capped scalp (`scalpClearance`).** From the skull centre (mean of `Head` and `head_end`), every skin vertex at least `minElevationDeg` (10°) above it casts a ray outward; the first hit on each fitted wig must lie `minM` (3 mm) beyond the vertex. `validate.mjs --hair-glb a.glb,b.glb` (manifest mode: every `hairPart` entry) fails anything closer, through the wig, a wig file that is missing, a wig hit by fewer than `minCoverage` (90%) of the crown rays (authored in the wrong space or offset), and a skin with no hair reference. Elf ears sit below the crown band and may pass through hair.

**VRoid to AI-3D, one runtime path.** `$0` pilots come from `scripts/build_whole_body_pilot.py` (Blender 4.5): fail-closed `check_license` on the CC0 donor `HairSample_Female.vrm` (`AvatarSample_A/B/C` declare `licenseName='Other'` and are refused), the F-386 normalize + A-pose (every donor joint asserted <= 1 mm from the base skeleton), weights folded onto the 24 master joints, the base's own armature (handslot/prop extras dropped), the donor's watertight Face+Body welded (0 open skin edges), every VRoid face sub-material (`Face_00_SKIN` front, `EyeWhite`, `EyeIris`, `EyeHighlight`, `EyeExtra_01`, `FaceEyeline`, `FaceEyelash`, `FaceMouth`; never `FaceBrow`) flattened by an unlit front-ortho bake into `Face`, the overlay cards then dropped, the crown pulled `targetM` (4 mm) inside both elf wigs, the cloth retinted per outfit, and the result self-checked by `validate.mjs` + `checkSlotMeta`. Future paid AI-3D skins run the same Blender post-step: split the facial region into `Face` on this UV layout with an eyebrow-free albedo, so `character_face.gdshader` needs no source-specific branch.

```bash
blender -b --factory-startup --python atelier/asset-forge/scripts/build_whole_body_pilot.py -- \
    --cache-dir <_release>/game-client/studio-cache --sheet <review-dir>/wave1a-turnaround-sheet.png
node atelier/asset-forge/validate.mjs <cache>/elf_f_hearthbloom_scout.glb --kind wholeBodyOutfit \
    --base-glb <cache>/char_elf_f_base.glb --hair-glb <cache>/hair_elf_long_wave.glb,<cache>/hair_elf_glaze_bob.glb
```

Shortcut: both `$0` pilots (`elf_f_hearthbloom_scout`, `elf_f_silvercrest_vanguard`) share the donor's own dress and boots in two palettes; a second donor or an AI-3D outfit needs a conform onto the master rest pose first.

---

## 1. Modular Slot Architecture (How Outfit, 360° Head, Hair, Ornaments, and Weapons Swap)

Because Image-to-3D generators (`Meshy AI`, `Tripo`) reconstruct a single outer shell from whatever is visible in the 2D image—and carving a VRoid `FaceMesh` into an AI 3D head tears the sideburns and leaves a side seam—**we join the AI 3D Body/Outfit and the Full 360° VRoid Head + Hair at the Neck Collar Socket (`collar_z ≈ 0.764m`)** via [`atelier/asset-forge/scripts/modular_vroid_head.py`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-188-interactive-playtest-sandbox-client-shar/atelier/asset-forge/scripts/modular_vroid_head.py):

| Slot | Node / Material in GLB | Parent Bone / Driver | How to Swap / Customize |
|---|---|---|---|
| **Slot 1: AI 3D Body & Outfit** | `CharacterMesh` (`Material 0 = Body`, `z <= 0.764m`) | Full Humanoid Armature (`Hips`, `Spine*`, `Left/RightUpLeg`, `Left/RightArm`) | Generated by Tripo P1 / Meshy AI; 100% of the AI head above `collar_z` is removed so zero AI head polygons remain |
| **Slot 2: Full 360° VRoid Head + Neck + Elf Ears** | `FaceMesh` (`Face_00_SKIN`, `EyeIris`, `EyeHighlight`, `FaceBrow`, `FaceEyeline`) | `Head` + `Neck` bones + 5 BlendShapes (`eye_blink`, `eye_happy`, `eye_angry`, `eye_sorrow`, `eye_surprised`) | Welds `Victoria_Rubin.vrm` (CC0) `Face.baked` + `Body.baked[Neck + BackSkull]` into ONE watertight 360° head & neck sharing one skin texture; morphs native ears (`--ear-style elf\|human`); scales via `--head-scale` |
| **Slot 3: Modular Wavy Hair + Scalp Cap + Bun** | `HairMesh` (`VRoidHairStrandLuminance` procedural strand texture) | `Head` + `sec_hair_c1_1..4`, `sec_hair_l1_1..2`, `sec_hair_r1_1..2` (120Hz `SecondarySpringPhysics.cs`) | Swappable `.vrm` hair donor (`--vroid-hair`, default `Sendagaya_Shino.vrm` CC0) + `Body.baked[HairBack]` scalp cap + sinusoidal wave (`--hair-wave 1.0`) + `CharacterCustomization.ApplyHairColor()` (`[H]` key) |
| **Slot 4: 3D Crown Ornament & Hairpin** | `CrownOrnamentMesh` (`HairpinGold` metallic material) | `Head` bone (`1.0` rigid weight) | Separate 3D gold ring + tapered hairpin + dangling beads; named without `"hair"` so `CharacterCustomization.IsHairSurface` never tints it white |
| **Slot 5: Weapon Socket & Mixamo Presets** | `WeaponSocket` (`handslot.r`) + `mixamo_<id>_presets.glb` | `prop_weapon_r` -> `handslot.r` + Shared Humanoid Skeleton (`12` Idle + `9` Move clips) | `WeaponSocket.Equip()` (`[E]` key), `CycleIdlePreset()` (`[I]` key) & `CycleLocomotionPreset()` (`[K]` key) |

### Reusable CC0 Base Models Library (`/Users/pasitnusso/asset-studio-private/atlas-3d-plan/vroid_bases/`)
- `Victoria_Rubin.vrm` (CC0 Public Domain) — Default 360° head, neck, and 5-expression eye blendshape donor.
- `Sendagaya_Shino.vrm` (CC0 Public Domain) — Default symmetrical long flowing hair donor (`len = 0.57m`).
- `HairSample_Female.vrm`, `Sakurada_Fumiriya.vrm`, `Vita.vrm`, `Vivi.vrm` (all CC0 Public Domain) — Additional swappable `--vroid-hair` donors.

---

## 2. Stage 1 — 2D Turnaround Generation in ChatGPT (Mandatory Pre-Meshy Prompt)

Never feed a beauty-pose illustration (crossed legs, touching heels, floor shadows, long hair hiding the shoulders/back, or floor-length skirts bridging the ankles) directly into Meshy AI.

Copy-paste this exact prompt into ChatGPT alongside the concept reference sheet:

```text
Create a clean 3D-modeling orthographic turnaround sheet (Front view, Left Side view, Back view, side-by-side) of the character from the attached reference sheet, prepared for modular 3D game character generation:

1. MODULAR HEAD & HAIR (FOR SWAPPABLE HAIR/OUTFITS):
   - Keep pointed ears and facial structure, but make the hair a tight short crop / tucked skull-cap (or high ponytail clear of the back) with NO long hair covering the neck, shoulders, or back bodice so the entire collar, shoulders, and upper back are 100% visible for 3D reconstruction.
2. STRICT SYMMETRICAL A-POSE (NO STICKY FEET):
   - Arms straight out at 45 degrees from the torso, open relaxed hands, clear white space between sleeves and waist.
   - Legs straight and separated shoulder-width apart with at least 40px of pure white space between the left and right thighs, calves, ankles, and boots in both Front and Back views (NO crossed legs, NO touching heels).
   - Keep any back dress/coat hem above mid-calf or split with a clear center gap so NO cloth bridges between the lower legs or touches the boots.
3. STUDIO BACKGROUND:
   - Pure flat #FFFFFF white background, zero ground shadow, zero floor line, zero UI borders or text.
```

### Gate 1 — Automated 2D Pre-Flight Check
Before spending Meshy AI credits, run:
```bash
python3 atelier/asset-forge/scripts/run_humanoid_character_pipeline.py --front /path/to/front.png
```
- **Pass criteria:** `boot_ankle_separated_row_fraction >= 0.75` and `min_center_gap_px >= 6` across the bottom `2%..22%` height band. If boots or skirt hems touch across the center line, the pipeline aborts immediately before calling Meshy AI.

---

## 3. Stage 2 — Meshy AI 3-Step Generation (`multi-image-to-3d` -> `remesh` -> `auto-rigging`)

Executed automatically by `atelier/asset-forge/scripts/run_humanoid_character_pipeline.py`:
1. **`POST /openapi/v1/multi-image-to-3d`**:
   - `ai_model: "meshy-5"`, `pose_mode: "t-pose"`, `topology: "quad"`, `target_polycount: 10000`, `should_remesh: true`, `should_texture: true`, `enable_pbr: false`.
2. **`POST /openapi/v1/remesh`**:
   - `topology: "triangle"`, `target_polycount: 5000`.
3. **`POST /openapi/v1/auto-rigging`**:
   - `height_meters: REFERENCE_HEIGHT_M` (`scripts/lib/scale_anchor.py`, read from `character_scale_law`; `forge.config.json#playerScaleAnchor.targetHeightM` mirrors it).

---

## 4. Stage 3 — Blender 4-Slot Modular Head & Hair Assembler (`modular_vroid_head.py`)

Implemented in [`atelier/asset-forge/scripts/modular_vroid_head.py`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-188-interactive-playtest-sandbox-client-shar/atelier/asset-forge/scripts/modular_vroid_head.py) and wired into [`atelier/asset-forge/scripts/build_silme_seeress.py`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-188-interactive-playtest-sandbox-client-shar/atelier/asset-forge/scripts/build_silme_seeress.py) and [`atelier/asset-forge/scripts/run_humanoid_character_pipeline.py`](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-188-interactive-playtest-sandbox-client-shar/atelier/asset-forge/scripts/run_humanoid_character_pipeline.py):

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --python atelier/asset-forge/scripts/build_silme_seeress.py -- \
  --head-scale 1.0 \
  --ear-style elf \
  --hair-wave 1.0 \
  --vroid-hair /Users/pasitnusso/asset-studio-private/atlas-3d-plan/vroid_bases/Sendagaya_Shino.vrm
```

1. **Why We Never Carve a Partial `FaceMesh` into an AI 3D Head (`2-Part Head` Defect):**
   - In all VRoid `.vrm` models, `Face.baked` is only the front half of the face (`y = -0.111..+0.038`), while the **back skull + vertical neck cylinder (`SKIN`) + `HairBack` scalp cap** live inside `Body.baked`.
   - `modular_vroid_head.py` extracts `Body.baked[Neck + BackSkull]` (`z >= 1.432, |x| <= 0.105`) and welds its 46 boundary vertices directly into `Face.baked` (`< 0.1mm` tolerance, outer `skin_mat_idx` perimeter only so `EyeIris` / `FaceEyeline` / `FaceBrow` decal sheets and normals are never disturbed), producing ONE unified 360° `FaceMesh` that plugs into the AI body's neck collar (`collar_z = 0.764m`).
2. **Single Pointed Elf Ear Morph (`--ear-style elf`):**
   - Morphs VRoid's native ears (`|x| > 0.068`, `y > -0.006`, `z in 1.500..1.585`) outward into a single sleek pointed ear (`smoothstep(-0.006, 0.008, co.y)`), strictly excluding the temple/zygomatic arch in front of the ear (`y < -0.006`) so a second spike never forms.
3. **Clean Procedural Hair Strand Texture & Separate `CrownOrnamentMesh`:**
   - Builds a dedicated `VRoidHairStrandLuminance` vertical strand texture so `CharacterCustomization.ApplyHairColor()` tints `HairMesh` cleanly without dark UV blotches.
   - Separates the 3D gold ring & hairpin into `CrownOrnamentMesh` (`HairpinGold` material) so `CharacterCustomization.IsHairSurface` (which matches node names containing `"hair"`) never overwrites the metallic gold ornament with silver-white hair dye.
4. **Prevent "Sticky Feet" & T-Pose Export Bug:**
   - Any polygon below `z < 0.26m` bridging across `|x| < 0.014m` between left/right legs is removed and lower-leg weights are strictly partitioned (`x >= 0` -> `Left*`, `x < 0` -> `Right*`).
   - Always set `arm.data.pose_position = "POSE"` before `bpy.ops.export_scene.gltf(...)` so `build_mixamo_preset_pack.py` computes identity delta rotations (`R_Delta = I`).
