---
title: "Maro Bell hero corner: plaza, grand stair and bell arch clean kit sized to plan v3"
id: I-428
status: idea
---

# Maro Bell hero corner: plaza, grand stair and bell arch clean kit sized to plan v3

## สรุปสั้น (สำหรับเจ้าของงาน)

- ทำ "มุมเอก" ของ Maro Bell ให้จบคุณภาพจริง: ลานกลาง + น้ำพุ, บันไดใหญ่, ซุ้มระฆังพร้อมปีก, ระเบียงและศาลาข้างบันได
- ใช้ขนาดตามโครงสร้างที่รับแล้ว (plan v3) ทุกชิ้นสร้างใหม่ใน Blender ไม่ยืดของเก่า
- ของประกอบชิ้นเล็กที่ไม่ซับซ้อน ทำบน mont-pc ได้ (ไม่มีค่าใช้จ่าย)
- วัสดุต้องแวววาวตามภาพต้นแบบ มีข้อตรวจเทียบกับแผ่น 04 โดยเฉพาะ
- เจ้าของงานเห็นงาน 2 ครั้ง: (1) ห้องโชว์ชิ้นงาน (Asset Zoo) (2) ฉากมุมเอกทั้งมุม ทุกครั้งผ่านการตรวจก่อนส่ง
- ไม่รวม: บ้านทั้งเมือง, ท่าเรือ, สะพานส่งน้ำฉากหลัง, F-315, F-317

## Problem

Maro Bell v3 "looks fine but not great". The owner accepted the reworked structure on 2026-12-06 ("รับโครงสร้างนี้ ไปทำมุมเอกต่อเลย") as a greybox only. Nothing at final quality exists at the accepted size:

- The clean kit (`tools/blender/maro_clean_kit/`) is a different scale. Built today: bell arch 12.45 m wide (`build_clean_civic_landmarks.py:1058-1063`, no arguments), grand stair 7.3 m wide with a hard-coded 0.36 m tread (`build_clean_skeleton.py:234,259`), fountain 5.2 m across (`build_clean_fountain.py:778`). Accepted: arch 32 m wide and 42 m tall, stair 18 m wide and 70 m long, fountain basin radius 12 m.
- The kit has no balustrade or parapet piece.
- The Asset Zoo (`game-client/scenes/towns/maro_bell_asset_zoo.tscn`) holds no grand stair, bell arch or paving pad, and has no owner sign-off record.
- No code turns the plan v3 json into a `.tscn` of instanced kit pieces. `town_v3.py bake` (`:2541`) takes another schema and emits baked json, not a scene.
- Four items were still "mismatch" at acceptance and were deferred to this work: wing height (M2), arch form (L1), plaza framed by fronts (C2), skyline stepping up to the arch (C3).

## Why now

It is the owner's stated next step, and it is the first place the "Clean Blender kit, Asset Zoo first" rule (repo `CLAUDE.md`, owner decision 2026-11-26) is applied to pieces of landmark size. F-315 (Tripo/Meshy hero kit) is the banned route for hero areas and F-317 is the visual gate feature; neither covers this.

## Goal

The owner looks at the hero corner beside concept plates 01, 02 and 04 and accepts it as final quality, after every project gate has passed.

## Non-goals

- The other 90+ houses, the harbour and its link (S5), the market gate, the waterfalls.
- The backdrop aqueduct arcade at final quality (accepted as greybox version 3; a later feature).
- Converting `town-lantern-hollow.json` (the owner's next step after this one).
- Shipping or changing F-315 or F-317.
- Walk-in civic interiors. No building in the hero corner is one of the 3-4 walk-in buildings.
- Gameplay, NPCs, service marks, audio.
- Fixing the three known gaps in the greybox tool `audit_plan.py` (throwaway tool, not shipped).

## Users and jobs

- **Owner (art director, often on a phone):** decide "final quality or not" from a few audited pictures beside the concept, with a tested link, in plain Thai.
- **Agents building the rest of the town:** reuse sized, gated kit pieces and one plan-to-scene path instead of hand-typed coordinates.
- **Player (later):** walk from the plaza up the stair and through the arch without snagging, falling off or seeing floating pieces.

## Success measure

1. All gates in "End-to-end verification" exit 0 on the same build.
2. Instrument v2 (`grading-template.md`) on the hero corner: L1, L2, C1, C2, C3 have 0 mismatch; M2 and M3 inside their ranges or carried by a recorded owner decision.
3. The owner says the Asset Zoo and then the hero corner scene are accepted. "Accepted for now" is recorded as such and is not "satisfied".

The owner will confirm this by opening two links on the edit host (`atlas-edit.joymify.local.com`): the Asset Zoo 12-panel sheet, and the hero corner sheet with each view beside its concept plate.

## Approach

### 1. One frozen hero plan file

`tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`, checked in. It is an extract of the vault file `maro-bell-plan-v3.json` (not in git) limited to the hero corner, plus the values that were accepted "as built" but never written back to that json. It records the sha256 of the vault file it was taken from. Units as in plan v3: metres, x east, y south, heights above the plaza.

Accepted values it carries:

| Element | Value | Source |
|---|---|---|
| Plaza | circle, centre (200,210), radius 36, height 0 | plan v3 `:1820` |
| Fountain basin | centre (200,210), radius 12 | plan v3 `:1830` |
| Grand stair | box [191,104,209,174]: 18 wide, 70 long, rise 0 to +12 | plan v3 `:1840` |
| Stair profile | 80 risers of 0.15; 5 flights of 16 risers; 4 landings of 3.5; **tread 0.625; head landing 6.0** | as built, `world_plan.py:667-700` |
| Stair cheeks and newels | cheek 1.2 wide; newel 1.3 x 1.3 at each landing | as built |
| Forecourt | from head landing to arch face, 32 wide | as built |
| Bell terrace | box [158,62,242,104], height +12, parapets 1.0 | plan v3 `:1857,1960` |
| Side stairs | boxes [153.5,80,158,100] and [242,80,246.5,100], 40 risers, +6 to +12 | plan v3 `:2420` |
| Bell arch | box [184,89,216,101]: 32 wide, 12 deep; opening 15 x 32 pointed; body 42; spire top 53; bell radius 4.5 | plan v3 `:2165` |
| Wings | [166,91,184,101] and [216,91,234,101]: 18 x 10 each; top 16 | plan v3 `:2165`, owner 2026-12-06 |
| Ground | +6 where y <= 100, 0 where y >= 174, straight slope between | plan v3 `:232` |

**Stair mismatch, settled:** the vault json says tread 0.70 m, the accepted model has 0.625 m because it adds a 6 m level head landing: (70 − 4 × 3.5 − 6) / 80 = 0.625. The owner accepted the model, so the hero plan carries 0.625 + head landing 6.0. Check: 5 × 16 × 0.625 + 4 × 3.5 + 6 = 70; 80 × 0.15 = 12. Pitch 13.5°, under the 34° law.

Scene coordinates: Godot X = x − 200, Z = y − 210, Y = height. The plaza centre is the scene origin.

### 2. New parametric kit pieces

New builders in `tools/blender/maro_clean_kit/`, each taking its sizes from the hero plan file. They reuse `_maro_kit_common.py` (`get_material`, `finalize_mesh_object`, `export_glb`), the frozen material slots, and the existing export rules (origin at ground, min-Y 0, size cap). Old builders and their GLBs stay untouched; other scenes use them.

| Piece | Module size | Instances |
|---|---|---|
| Stair flight | 18 wide, 16 risers, run 10.0, rise 2.4 | 5 |
| Stair landing | 18 x 3.5 | 4 |
| Head landing + forecourt | 18 x 6, then 32 wide to the arch face | 1 |
| Stair cheek with balustrade | per flight, 1.2 wide, top >= 0.95 above the nosing line | 10 |
| Newel post | 1.3 x 1.3 | 12 |
| Balustrade run | 4 m straight module + end post, height 1.0 | terrace, tiers, plaza rim |
| Bell arch | split for the size cap: 2 piers, arch body, upper body, spire, bell + yoke | 1 set |
| Wing | 18 x 10, layered (see item A) | 2 (mirrored) |
| Fountain | basin radius 12, 3 tiers, water as shader surfaces | 1 |
| Plaza paving | ring sectors radius 12-36 with curb trim | 8 sectors |
| Rim arcade front | 4 m bay, one storey, red roof | north rim + rim house fronts |
| Street-mouth pylon pair | 2 pylons + low chain or rail | per street mouth |
| Terrace retaining wall | 4 m module, 6 m tall, with −0.50 m foundation skirt | terrace front and sides |
| Terrace tier + side pavilion | see item C | 2 tiers and 1 pavilion per side |

Rules that apply to every piece (already owner law): 100 % deterministic Blender 4.5, no AI-3D mesh in any structural piece; outward normals and closed volumes; bevels, stone variation and wear ("not too perfect"); ComfyUI seamless textures at 1024 px, proven on 2 x 2 tile sheets; triangle tiers Small < 5K, Medium < 20K, Large < 40K, XLarge < 60K; every GLB <= 2.8 MiB; water is never baked into a GLB (`maro_fountain_water.gdshader` plus jet ribbons and foam).

**Simple props on mont-pc (owner, 2026-12-06):** "ใช้ mont-pc ทำ model ได้ถ้าอุปกรณ์ ไม่ซับซ้อนมาก มี POC ทำไว้หลายอันเลย". Small, simple props in the hero corner (lanterns, benches, planters, urns, banners, finials, the bell's ornament) may be made with the local TRELLIS.2 route on mont-pc (zero cost; measured 2026-10-31: 30k tris down to 8k and under 1 MB with no visible loss) and pass the same gates as every other piece. Structural pieces in the table above stay Blender-built, because the hero-area ban names buildings, fountains, stairs, trees and bushes. mont-pc Blender may also run kit builds in parallel (byte-identical GLBs measured 2026-11-22).

**Material sheen (owner, 2026-12-06):** "Material ให้แววาวตามแบบด้วยนะครับ". Each frozen material gets a sheen target read from plate 04 before any piece is built: which surfaces are glossy (glazed roof tile, polished stone trim, brass and the bell, wet fountain stone, water) and which are matt (ashlar wall, mortar, timber). Roughness, metallic and specular are set per material in the `.tres` files under `game-client/assets/materials/maro_clean/`, and the highlights must be visible under the zoo's sun at eye level. Checked as its own axis (see Requirements R7).

### 3. Asset Zoo first

Add a "Hero" exhibit group to `maro_bell_asset_zoo.tscn` with one of each piece plus one assembled stair flight + landing + cheeks and one assembled arch, beside the 1.55 m character that `MaroBellAssetZoo.cs:15,26` already spawns. Extend the zoo's panel list and checks to cover the new exhibits. Because the arch is 53 m tall, two of the 12 panels are eye-level views looking up at it from 20 m and 60 m; the other panels stay at 1-2 m from a piece.

### 4. Hero corner scene from the plan

`tools/town_pipeline_v3/hero_corner/build_hero_corner_scene.py` reads the hero plan and writes `game-client/scenes/towns/maro_bell_hero_corner.tscn`: a real `.tscn` of instanced GLBs with positions computed from the plan, openable in the Godot editor. The script is deterministic (same plan, same bytes) and has `--check`, which fails when the checked-in scene differs from what the plan produces. No C# coordinate arrays.

Ground: the script also emits the terrain patch for the corner from the plan's ground rule, pressed down 0.35-0.50 m under paving, stair, forecourt and terrace pads with a 2 m collar, so no dirt pokes through. Seams match within 0.01 m.

The CLAUDE.md wording "20 x 20 m Hero Courtyard" is read here as "the small slice between the zoo and the full town"; this corner is about 90 x 190 m because the accepted landmark is that size.

### 5. The four open items

**A. Wing height (M2). Recommendation: keep the 16 m top, make the wing layered.** The owner accepted the wings at 16 m on 2026-12-06, and dropping them to 9 m lost the eye-level A/B twice because the stair-side houses hid them. The plate reads about 0.27-0.29 (wing height / block width), which is a 9 m wing. Build the wing as a 9 m main body with a strong cornice, and a set-back upper tier and roof up to 16 m. That gives the plate's low shoulder line and its "layered wings" while keeping the accepted mass. Decide by blind A/B in both orders at the frozen eye camera: layered against plain 16 m. If layered does not win in at least one view with no view saying "previous", plain 16 m stays. M2 is reported both ways (cornice 9/32 = 0.28, top 16/32 = 0.50); the owner's acceptance of 16 m covers the top value.

**B. Arch form (L1). Recommendation: one broad monument, not a gate.** Main block 32 wide and 42 tall with the 15 x 32 pointed opening walked through north-south and the view behind kept clear (owner answer on record: see-through); spire to 53; bell radius 4.5 hung in the upper opening (M3 = 9 / 15 = 0.60, inside 0.55-0.70); the two layered wings read as part of one 68 m front. Ornament, banding and roof colour follow plate 04.

**C. Skyline stepping up to the arch (C3). Recommendation: terrace architecture, not houses.** Five house forms failed this item; the ledger's finding is that the plate's rise is "balustrade tiers and side pavilions between the stair and the wings". Each side of the stair gets two planted terrace tiers (at +4 and +8) with balustrades, and one open pavilion on the terrace front between stair and wing, top at about +22 (10 m above the terrace floor): lower than the 16 m wings, higher than the tiers. Exact footprints are set in the hero plan during the build and checked by the walkability and A/B rules.

**D. Plaza framed by fronts (C2). Recommendation: a continuous rim front.** 47 % of the rim is open by structure (stair foot 20 %, street mouths 27 %), so houses alone cannot close it. Use the one-storey red-roof rim arcade already in the accepted greybox along the built parts of the rim (north rim, loggia, the nine `plaza-rim` house fronts), and a pylon pair with a low rail at every street mouth so the ring reads as continuous at eye level. The stair foot stays open; it is the composition's axis. Only the rim fronts are built, not the houses behind them.

### 6. Slices

1. **Zoo slice:** hero plan file, kit pieces, sheen targets, zoo exhibits, zoo gates, review-surface listing. Owner checkpoint 1.
2. **Scene slice:** scene builder, hero corner scene, items A-D settled by A/B, full gates. Owner checkpoint 2.

## Requirements

- **R1.** When a kit builder runs, the system shall take every listed dimension from `hero_corner_plan.json`. If a built GLB's bounds differ from the plan by more than 0.02 m on any listed dimension, then the size check shall fail and name the piece and the dimension.
- **R2.** When a piece is exported, the system shall enforce its triangle tier, the 2.8 MiB cap, closed volumes and outward normals. If any fails, then the export shall exit non-zero and write no GLB.
- **R3.** When the zoo verification runs, the system shall render the 12 panels and report `GROUNDING_CHECK floating=0`, `STAIRS_CHECK PASS` and `gpu_med_ms <= 8.0` with the Hero exhibits present. If a Hero exhibit is missing from the scene, then the run shall fail rather than pass on the old exhibits alone.
- **R4.** When the scene builder runs, the system shall write a `.tscn` whose instances match the plan. If the checked-in scene differs from the plan's output, then `--check` shall exit 1 and list the differing nodes.
- **R5.** While the player walks the corner, the system shall give continuous collision: no lip over 0.01 m at any stair, landing, forecourt or paving seam; ramp pitch <= 34°; balustrades and parapets >= 0.95 m on every raised edge; no walk-through wall. If a walk case snags, falls or passes through, then the walk check shall fail and name the case.
- **R6.** When a render set is ready, the system shall run the side-by-side GPT check against plates 01, 02 and 04 (`atlas-3d` `codex_qa`, PNG copies of the plates) and instrument v2. If the score is under 8.5 or any of L1, L2, C1, C2, C3 is a mismatch, then nothing is shown to the owner and every named mismatch is fixed or put through a blind A/B.
- **R7.** When materials are checked, the system shall compare glossy and matt surfaces against plate 04, one row per material. If a material the plate shows as glossy has no visible highlight at eye level, or a matt one shines, then that row is a mismatch and blocks the checkpoint.
- **R8.** When an owner checkpoint is reached, the system shall list the zoo sheet or the hero corner sheet on the edit host and send a tested link (HTTP 200). If the artifact is not on a review surface, then the checkpoint is not reached.
- **R9.** Where a prop is made on mont-pc, the system shall record its source in the asset manifest and pass R2, R3 and R6 like any other piece. If the piece is in the structural table, then the mont-pc AI-3D route shall not be used for it.
- **R10.** When any picture is produced for the owner, the system shall first pass the independent checker and the visual gate on the same build she will see (hero GLB count per worktree checked first). If the checked build and the shown build differ, then the result is void.

## Acceptance

- **A1 (R1).** Given the hero plan, when the stair flight is built, then its bounds are 18.00 x 2.40 x 10.00 m ± 0.02, and five flights + four landings + head landing measure 70.00 m and rise 12.00 m.
- **A2 (R1).** Given the hero plan, when the arch set is assembled, then it is 32.00 wide, 12.00 deep, body top 42.00, spire top 53.00, opening 15.00 x 32.00, bell radius 4.50, all ± 0.02; with wings the front is 68.00.
- **A3 (R2).** Given a test piece with one flipped face or one open edge, when exported, then the export exits non-zero and no GLB is written.
- **A4 (R3).** Given the zoo with Hero exhibits, when run with `ATLAS_VERIFY_ASSET_ZOO=1` through `godot-bg`, then output has `VERDICT PASS`, `GROUNDING_CHECK floating=0`, `STAIRS_CHECK PASS`, `gpu_med_ms <= 8.0`, and 12 PNGs exist. Given the Hero group removed, the same run fails.
- **A5 (R4).** Given the checked-in scene, when one instance is moved by 0.5 m by hand, then `build_hero_corner_scene.py --check` exits 1 and names that node; run twice on the same plan, the output is byte-identical.
- **A6 (R5).** Given the hero corner scene, when the walk cases run (plaza centre to stair foot, up all five flights, through the arch, along each terrace edge, both side stairs, each tier), then all pass with 0 snags, 0 falls, 0 pass-throughs.
- **A7 (R6).** Given the final renders, when graded, then `codex_qa` >= 8.5 beside plates 01, 02 and 04; L1, L2, C1, C2, C3 have 0 mismatch (3 runs per view, majority); the measured rows pass or carry the item A decision.
- **A8 (R7).** Given the sheen table, when checked on zoo eye-level panels, then every material row is "match" or "close" and none is "mismatch".
- **A9 (R8).** Given checkpoint 1 or 2, when the link is fetched with curl, then it returns 200 and the page shows each view beside its plate.
- **A10 (R9).** Given a mont-pc prop, when the manifest check runs, then its row names the source and it is under its triangle tier and 2.8 MiB.
- **A11 (R10).** Given the gate stamps, when `town_falsifier_gate.py --full-gate` runs on the shown render directory, then it exits 0 with fresh SHA256 stamps (`verdict PASS`, score >= 8.0, vision_qa >= 7.5, p1_count 0).

## End-to-end verification

Run in order on one build; all exit 0:

1. Kit build + size check against the hero plan.
2. `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d`
3. Zoo: `ATLAS_VERIFY_ASSET_ZOO=1 /Users/pasitnusso/.local/bin/godot-bg --path game-client res://scenes/towns/maro_bell_asset_zoo.tscn`
4. `build_hero_corner_scene.py --check`
5. `verify_finish_slice.gd` on the hero corner scene (`draw_calls <= 350`, `fade_ok=true`, gpu within its limit)
6. `atlas-3d` `jev_qa` then `codex_qa` side by side (>= 8.5), instrument v2 items, sheen table
7. `python3 tools/town_pipeline_v3/town_falsifier_gate.py --full-gate <render_dir>`
8. `./scripts/precheck.sh`

## Interfaces and files

New:
- `tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`, `build_hero_corner_scene.py`, tests.
- `tools/blender/maro_clean_kit/build_clean_hero_stair.py`, `build_clean_hero_arch.py`, `build_clean_hero_plaza.py` (fountain, paving, rim fronts, pylons), `build_clean_hero_terrace.py` (walls, balustrade, tiers, pavilion), and a size-check script.
- GLBs under `game-client/assets/models/env/maro-clean/` with `hero_` names; `.import` sidecars.
- `game-client/scenes/towns/maro_bell_hero_corner.tscn`.
- PNG copies of plates 01, 02, 04 in the vault refs folder for the GPT check (the tool does not read `.webp`).

Changed:
- `game-client/scenes/towns/maro_bell_asset_zoo.tscn` and `game-client/src/World/MaroBellAssetZoo.cs`: Hero group, panels, checks.
- `tools/town_pipeline_v3/verify_finish_slice.gd`: take the scene path as an argument (today it loads `maro_bell_v3_slice_finish.tscn` only); default unchanged.
- `tools/town_pipeline_v3/town_falsifier_gate.py`: a `hero` suite beside `slice` and `town` (`:401`).
- `game-client/assets/materials/maro_clean/*.tres`: sheen values.
- Asset manifest rows for the new GLBs (today no `maro-clean` GLB has a manifest row) and the review-surface listing for the two sheets, with a test that fails when a sheet is not listed.
- `README.md` of the town pipeline.

Not touched: old kit builders and GLBs, slice greybox files (Zero Collision Mutation), F-315 and F-317 worktrees, the exp worktree (numbers are copied out of it, nothing ships from it).

## Alternatives considered

- **Do nothing / keep the greybox.** The owner accepted structure only; the corner is not final quality.
- **Scale the existing kit GLBs up 2.5-4x.** Smears textures, makes steps 0.9 m deep and ornament giant; fails the eye-level check by construction.
- **One GLB per landmark.** The arch alone breaks the 2.8 MiB and 60K caps, and five identical stair flights would be stored five times.
- **AI-3D (Tripo/Meshy) hero pieces, as F-315.** Banned for hero areas by owner decision 2026-11-26; costs credits.
- **Extend `town_v3.py bake` to emit the scene.** Its schema is the greybox solids model; bending it to instanced kit pieces touches the slice files that must stay unchanged. A separate small builder is less code and no risk to them.
- **Assemble the scene by hand in the editor.** Coordinates drift from the plan with no check; the plan-to-scene rule is the point of the structure fix ("แก้ยังไง ให้ยั่งยืน ไม่ผิดซ้ำซาก").

## Known limits

- The vault `maro-bell-plan-v3.json` still says "NOT yet accepted", lists tread 0.70 and the old aqueduct run. The hero plan file is the accepted record for this corner; the vault json is corrected when `town-lantern-hollow.json` goes through the workflow.
- `structure-inventory.md` row S04 says the opening is 12 x 24; the json and the accepted model say 15 x 32. The json value is used.
- The existing `maro_bell_sanctuary_arch.glb` measures 37.2 m tall against a coded apex of 6.70 m. Cause unknown; it is not used here.
- Old-scale 0-10 score differences under about 0.65-0.9 are noise; decisions use items and blind A/B.

## Decisions (owner, date)

- 2026-12-06: structure accepted as built; wings 16 m; aqueduct to the backdrop.
- 2026-12-06: mont-pc may make models for simple pieces; materials glossy as in the concept.
- 2026-12-05: concept art leads the town identity.
- 2026-12-04: no blue/red striped tent stalls; never show work that has not passed its check; reviewers run in parallel.
- 2026-11-26: clean Blender kit, real shaders, Asset Zoo first, side-by-side GPT check.

## Assumptions

- ASSUMED: tread 0.625 m with a 6 m head landing is the accepted stair (as built), not the json's 0.70 — reversible: Y
- ASSUMED: wings are layered (9 m cornice, set-back tier to 16 m), kept only if they win the blind A/B; else plain 16 m — reversible: Y
- ASSUMED: skyline step-up is two terrace tiers and one pavilion per side; pavilion top about +22 — reversible: Y
- ASSUMED: plaza ring is closed by rim arcade fronts and street-mouth pylons; houses behind the fronts are not built here — reversible: Y
- ASSUMED: "simple pieces on mont-pc" means small props via local TRELLIS.2 and parallel Blender builds; structural pieces stay Blender-only — reversible: Y
- ASSUMED: the hero corner scene (about 90 x 190 m) stands in for the "20 x 20 m Hero Courtyard" step — reversible: Y
- ASSUMED: the backdrop aqueduct is out of scope; the view through the arch shows sky and the existing valley backdrop — reversible: Y
- ASSUMED: the hero plan file lives in the repo while the full plan stays in the vault — reversible: Y
- ASSUMED: new builders are added beside the old ones; old kit pieces are not resized — reversible: Y

## Acceptance criteria

- [ ] Hero plan file checked in; stair sums to 70.00 m run and 12.00 m rise; size check passes for every piece (A1, A2).
- [ ] Every new GLB passes its triangle tier, 2.8 MiB, closed-volume and normal checks; a broken test piece is refused (A3).
- [ ] Asset Zoo run passes with the Hero group and fails without it; 12 panels rendered (A4).
- [ ] Sheen table against plate 04 has no mismatch (A8).
- [ ] Owner checkpoint 1: zoo sheet on the edit host, link 200, owner answer recorded (A9).
- [ ] Scene builder is deterministic and `--check` catches a moved node (A5).
- [ ] Walk cases: 0 snags, 0 falls, 0 pass-throughs (A6).
- [ ] `codex_qa` >= 8.5 beside plates 01, 02, 04; L1, L2, C1, C2, C3 with 0 mismatch; items A-D each closed by A/B or a recorded owner decision (A7).
- [ ] `--strict-3d`, `verify_finish_slice.gd`, `town_falsifier_gate.py --full-gate` and `precheck.sh` exit 0 on the shown build (A11).
- [ ] Owner checkpoint 2: hero corner sheet on the edit host, link 200, owner answer recorded.
