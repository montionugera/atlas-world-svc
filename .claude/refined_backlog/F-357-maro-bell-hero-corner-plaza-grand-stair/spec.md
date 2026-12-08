---
title: "Maro Bell hero corner: plaza, grand stair and bell arch clean kit sized to plan v3"
id: F-357
status: refined
from_idea: I-428
---

# Maro Bell hero corner: plaza, grand stair and bell arch clean kit sized to plan v3

## สรุปสั้น (สำหรับเจ้าของงาน)

- ทำ "มุมเอก" ของ Maro Bell ให้จบคุณภาพจริง: ลานกลาง + น้ำพุ, บันไดใหญ่, ซุ้มระฆังพร้อมปีก, ระเบียงขั้นบันไดและศาลาข้างบันได
- ใช้ขนาดตามโครงสร้างที่รับแล้ว (plan v3) ทุกชิ้นสร้างใหม่ใน Blender ไม่ยืดของเก่า
- ก่อนสร้าง: ทำรายการของในภาพต้นแบบทีละชนิด (กระถางดอกไม้ ธง โคม ต้นไม้ ราวหิน) แล้วตรวจงานเทียบรายการนั้นทีละแถว
- ของประกอบชิ้นเล็กที่ไม่ซับซ้อน ทำบน mont-pc ได้ (ไม่มีค่าใช้จ่าย)
- วัสดุต้องแวววาวตามภาพต้นแบบ มีข้อตรวจเงา/ด้านแยกต่อวัสดุ เทียบกับแผ่น 04
- เจ้าของงานเห็นงาน 2 ครั้ง: (1) ห้องโชว์ชิ้นงาน (Asset Zoo) (2) ฉากมุมเอกทั้งมุม ทุกครั้งผ่านการตรวจก่อนส่ง
- มีผลต่อโครงสร้างที่รับแล้ว 1 จุด: ระเบียงขั้นบันไดกับศาลาจะมาแทนบ้านที่ขนาบบันได (เหตุผลอยู่ในข้อ C)
- ไม่รวม: บ้านทั้งเมือง, ท่าเรือ, สะพานส่งน้ำฉากหลัง, F-315, F-317

## Problem

Maro Bell v3 "looks fine but not great". The owner accepted the reworked structure on 2026-12-06 ("รับโครงสร้างนี้ ไปทำมุมเอกต่อเลย") as a greybox only. Nothing at final quality exists at the accepted size:

- The clean kit (`tools/blender/maro_clean_kit/`) is a different scale. Built today: bell arch 12.45 m wide (`build_clean_civic_landmarks.py:1058-1063`, no arguments), grand stair 7.3 m wide with a hard-coded 0.36 m tread (`build_clean_skeleton.py:234,259`), fountain 5.2 m across (`build_clean_fountain.py:115`). Accepted: arch 32 m wide and 42 m tall, stair 18 m wide and 70 m long, fountain basin radius 12 m.
- The only balustrade in the kit is the 4 m harbour railing (`build_clean_harbor_and_vistas.py:141`); there is no stair cheek, newel or terrace parapet.
- The Asset Zoo (`game-client/scenes/towns/maro_bell_asset_zoo.tscn`) holds no grand stair, bell arch or paving pad. Its `STAIRS_CHECK` climbs only the old 1.20 m terrace stair (`MaroBellAssetZoo.cs:1203-1235`).
- No code turns the plan v3 json into a `.tscn` of instanced kit pieces. `town_v3.py bake` (`:2541`) takes another schema and emits baked json. Instanced maro-clean GLBs carry no collision and no materials on their own: all 70 `.glb.import` files have `_subresources={}`, materials are bound at run time by C# (`MaroBellTown.cs:15,237`), and the zoo's colliders are hand-typed (`MaroBellAssetZoo.cs:250-326`).
- The finish verifier `verify_finish_slice.gd` only works on the slice scene (fixed scene path `:4`, fixed counts 7/10/4 `:123`, slice cameras), and the visual gate `town_falsifier_gate.py` knows only the `slice` and `town` frame suites (`:28-31`).
- Four items were still open at acceptance and were deferred to this work: wing height (M2), arch form (L1), plaza framed by fronts (C2), skyline stepping up to the arch (C3).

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
- Fixing the three known gaps in the greybox plan self-check (`build_plan_v3.py`, vault tool, not shipped).
- Changing `verify_finish_slice.gd` or the old kit builders and their GLBs.

## Users and jobs

- **Owner (art director, often on a phone):** decide "final quality or not" from a few audited pictures beside the concept, with a tested link, in plain Thai.
- **Agents building the rest of the town:** reuse sized, gated kit pieces and one plan-to-scene path instead of hand-typed coordinates.
- **Player (later):** walk from the plaza up the stair and through the arch without snagging, falling off or seeing floating pieces.

## Success measure

1. All steps in "End-to-end verification" exit 0 on the same build.
2. Instrument v2 (`grading-template.md`) on the hero corner: L1, L2, C1, C2, C3 have 0 mismatch; M3 inside its range; M2 inside its range or carried by a recorded owner decision.
3. Every row of the concept inventory is MATCH or PARTIAL with a recorded reason; none is MISSING.
4. The owner says the Asset Zoo and then the hero corner scene are accepted. "Accepted for now" is recorded as such and is not "satisfied".

The owner will confirm this by opening two links on the edit host (`atlas-edit.joymify.local.com`): the Asset Zoo hero sheet, and the hero corner sheet with each view beside its concept plate.

## Approach

### 1. Concept inventory first

`tools/town_pipeline_v3/hero_corner/concept_inventory.md`: one row per type seen in plates 01, 02 and 04 inside the corner (structures, balustrades, planters and beds, banners, lanterns, trees and bushes, paving, water, roof and trim colours), with count, size and colour. It starts from the vault file `Refs/Feedback/building-maro-bell-v3/town-vs-concept-inventory.md` (rows D5, F7, G3: planters and banners on the stair and plaza, "20+"). An independent falsifier checks it against the plates before any piece is built. Every later check reports MATCH / PARTIAL / MISSING / EXTRA per row.

### 2. One frozen hero plan file

`tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`, checked in. It is an extract of the vault file `maro-bell-plan-v3.json` (not in git) limited to the hero corner, plus the values that were accepted "as built" but never written back to that json. It records the sha256 of the vault file it was taken from.

Units: metres, x east, y south. **Every height carries its datum.** `y_plaza` is absolute (plaza = 0) and is what the scene uses. Landmark heights in plan v3 are above the bell terrace floor (`maro-bell-plan-v3.json:2199`; `structure-inventory.md` S03 "arch top above terrace"), so they are stored with both values.

| Element | Value | Absolute top (`y_plaza`) | Source |
|---|---|---|---|
| Plaza | circle, centre (200,210), radius 36 | 0 | plan v3 `:1820` |
| Fountain basin | centre (200,210), radius 12 | 0 | plan v3 `:1830` |
| Grand stair | box [191,104,209,174]: 18 clear, 70 long | 0 to +12 | plan v3 `:1840` |
| Stair profile | 80 risers of 0.15; 5 flights of 16 risers; 4 landings of 3.5; **tread 0.625; head landing 6.0** | landings at +2.4, +4.8, +7.2, +9.6 | as built, `world_plan.py:667-700` |
| Stair cheeks | 1.2 wide, **outside** the box: x 189.8-191 and 209-210.2; total width 20.4 | follow the flights | as built, `world_plan.py:685,693` |
| Newels | 1.3 x 1.3 on the cheeks: foot, both ends of each landing, head; 10 per side, 20 in all | | as built, `world_plan.py:687-695` |
| Forecourt | head landing to arch face, 32 wide | +12 | as built |
| Bell terrace | box [158,62,242,104], parapets 1.0 | +12 | plan v3 `:1857,1960` |
| Side stairs | boxes [153.5,80,158,100] and [242,80,246.5,100], 40 risers | +6 to +12 | plan v3 `:2420` |
| Bell arch | box [184,89,216,101]: 32 wide, 12 deep; opening 15 x 32 pointed; main block 34.5; four corner turrets to 42; spire from 34.5 to 53; bell radius 4.5 (heights above the terrace) | main block +46.5, turrets +54, spire +65 | plan v3 `:2165-2199`; as built `world_plan.py:1057-1070` |
| Wings | [166,91,184,101] and [216,91,234,101]: 18 x 10 each; walls 16 tall as built (above the terrace), gable roof above | walls +28, ridge +32.6 | plan v3 `:2165`; `world_plan.py:1073-1074`; height still open, item A |
| Ground | +6 where y <= 100, 0 where y >= 174, straight slope between | | plan v3 `:234` |

**Stair mismatch, settled:** the vault json says tread 0.70 m; the accepted model has 0.625 m because it adds a 6 m level head landing: (70 − 4 × 3.5 − 6) / 80 = 0.625. The owner accepted the model, so the hero plan carries 0.625 + head landing 6.0. Check: 5 × 16 × 0.625 + 4 × 3.5 + 6 = 70; 80 × 0.15 = 12. Pitch 13.5°, under the 34° law.

**Height datum, settled:** the vault json says both "heights above the plaza" (`:227`) and, for the arch, "heights above the terrace floor" (`:2199`). The terrace reading is the only one in which a 32 m opening fits a 42 m body, so it is used. Before the plan is frozen, the tops are read from the accepted greybox model and must equal main block +46.5, turret tops +54, spire apex +65, wing wall tops +28 and wing ridge +32.6, each within 0.1 m; if not, work stops and the difference goes to the owner.

Also recorded in the plan before slice 1 ends: footprints and absolute heights of both terrace tiers per side, both pavilions, every rim arcade bay, the nine rim fronts, each street-mouth pylon pair, and the cameras (one per plate view, plus eye-level views). A plan-lint test fails if any footprint is missing, if a pad's floor is below the ground rule at any corner, or if a new footprint overlaps an element that is kept. Changing a frozen footprint later needs a blind A/B record id in the plan's `changes[]`.

Scene coordinates: Godot X = x − 200, Z = y − 210, Y = `y_plaza`. The plaza centre is the scene origin.

### 3. New parametric kit pieces

New builders in `tools/blender/maro_clean_kit/`, each taking its sizes from the hero plan file. They reuse `_maro_kit_common.py` (`get_material`, shape helpers, `finalize_mesh_object`, `export_glb`), the frozen material slots and the existing origin rule (origin at ground, min-Y 0). The balustrade grows out of the existing `build_quay_railing` (same 4 m module, 1.0 m posts) rather than a second design. Old builders and GLBs stay untouched.

| Piece | Module size | Instances |
|---|---|---|
| Stair flight | 18.0 clear, 16 risers, run 10.0, rise 2.4 | 5 |
| Stair landing | 18 x 3.5 | 4 |
| Head landing + forecourt | 18 x 6, then 32 wide to the arch face | 1 |
| Stair cheek with balustrade | per flight and per landing, 1.2 wide, top >= 0.95 above the nosing line; the cheeks of landings 2 and 4 have an opening at least 3 m wide, level with the tier floor | 20 |
| Newel post | 1.3 x 1.3 | 20 |
| Balustrade run | 4 m straight module + end post, height 1.0 | terrace, tiers, plaza rim |
| Bell arch | split for the size cap: 2 piers, arch body, upper body, spire, bell + yoke | 1 set |
| Wing | 18 x 10 (form: item A) | 2 (mirrored) |
| Fountain | basin radius 12, 3 tiers, water as shader surfaces | 1 |
| Plaza paving | ring sectors radius 12-36 with curb trim | 8 sectors |
| Rim arcade front | 4 m bay, one storey, red roof | north rim + rim house fronts |
| Street-mouth pylon pair | 2 pylons + low rail | per street mouth |
| Terrace retaining wall | 4 m module, with −0.50 m foundation skirt | terrace and tier fronts |
| Terrace tier + side pavilion | item C | 2 tiers and 1 pavilion per side |
| Dressing from the inventory | planters and beds, banners, lanterns, trees, bushes | counts from the inventory |

Rules for every piece (owner law already): deterministic Blender 4.5; no AI-3D mesh in any structural piece; closed volumes and outward normals; bevels, stone variation and wear ("not too perfect"); ComfyUI seamless textures at 1024 px, proven on 2 x 2 tile sheets; triangle tiers Small < 5K, Medium < 20K, Large < 40K, XLarge < 60K; water is never baked into a GLB (`maro_fountain_water.gdshader` plus jet ribbons and foam); trees and bushes are clean Blender foliage with `maro_v3_foliage_tree.gdshader`.

**Size cap:** hero GLBs are held to 2.8 MiB (core note, 2026-12-03: "every GLB <= 2.8 MiB"). No script enforces that today: the kit export and `audit_godot_imports.py:73` stop at 3.00 MiB, and the export writes the file before checking. This feature adds the enforcement for `hero_*` pieces (R2); old pieces keep 3.00.

**Draw calls:** the F-306 slice measured 343 draw calls with 7 buildings against the limit of 350, and this corner has 200+ module instances. Repeated modules (balustrade, retaining wall, rim bay, newel, cheek, pylon, planter) are written as one MultiMeshInstance3D per mesh. Slice 1 runs a probe scene with placeholder boxes at the full instance count; it must read <= 300 draw calls before the art pass starts. If it cannot, work stops and the module plan is revised before any art is built.

**Simple props on mont-pc (owner, 2026-12-06):** "ใช้ mont-pc ทำ model ได้ถ้าอุปกรณ์ ไม่ซับซ้อนมาก มี POC ทำไว้หลายอันเลย". Small, simple props in the corner (lanterns, benches, planters, urns, banners, finials) may be made with the local TRELLIS.2 route on mont-pc at zero cost. The measured result there (2026-10-31: 30k tris down to 8k, under 1 MB) was judged "no visible loss" only at 300 px, so each such prop must still pass the 1-2 m eye-level zoo panel and the side-by-side check like any other piece; one that reads as soft or blobby at that distance is rebuilt in Blender. Structural pieces, trees and bushes stay Blender-built, because the hero-area ban names buildings, fountains, stairs, trees and bushes. mont-pc Blender may also run kit builds in parallel (byte-identical GLBs measured 2026-11-22).

**Material sheen (owner, 2026-12-06):** "Material ให้แววาวตามแบบด้วยนะครับ". Before any piece is built, `tools/town_pipeline_v3/hero_corner/sheen_targets.md` lists each frozen material with what plate 04 shows: glossy (glazed roof tile, polished stone trim, brass and the bell, wet fountain stone, water) or matt (ashlar wall, mortar, timber), with the roughness, metallic and specular values chosen for its `.tres` under `game-client/assets/materials/maro_clean/`. Highlights must be visible under the zoo's sun at eye level. Checked as its own axis (R7).

### 4. Asset Zoo first

A "Hero" exhibit group is added to `maro_bell_asset_zoo.tscn`, at least 120 m from the old exhibits so the old Z panels and the old GPU benchmark frame do not change. It holds one of each piece, one assembled stair flight + landing + cheeks + newels, and one assembled arch, beside the 1.55 m character that `MaroBellAssetZoo.cs:15,26` already spawns.

`MaroBellAssetZoo.cs` gains, without touching the old checks:
- a hero panel set `H01..H<n>` (n = piece types + 4, fixed in the hero plan; about 20): one 1-2 m eye-level panel per piece type, two assembly panels, and two look-up panels at 20 m and 60 m from the 65 m arch;
- `HERO_STAIRS_CHECK`: walks the assembled flight and landing from foot to top (rise 2.40, end height 2.35-2.50);
- `HERO_ARCH_CHECK`: walks through the arch opening;
- `HERO_GROUNDING_CHECK`: reads each hero exhibit's expected base height from the plan;
- a hero GPU benchmark camera.

### 5. Hero corner scene from the plan

`tools/town_pipeline_v3/hero_corner/build_hero_corner_scene.py` reads the hero plan and writes `game-client/scenes/towns/maro_bell_hero_corner.tscn`, a real `.tscn` openable in the Godot editor. For every piece it writes:
- the instance (or MultiMesh entry) at the position computed from the plan;
- its materials, as overrides pointing at `res://assets/materials/maro_clean/<slot>.tres`;
- its collision from the plan: boxes for walls, pads and balustrades (>= 0.95 m), and one ramp per stair flight from nosing to nosing (the zoo's existing ramp pattern; no stepped trimesh);
- the terrain patch from the ground rule, pressed down 0.35-0.50 m under paving, stair, forecourt and pads with a 2 m collar; seams within 0.01 m;
- the cameras listed in the plan and a player spawn;
- `walk_cases.json` for the walk check (one lane per walk case, one edge probe per raised edge).

The script is deterministic (same plan, same bytes) and has `--check`, which fails when the checked-in scene differs from what the plan produces. No C# coordinate arrays.

A new verifier, `tools/town_pipeline_v3/verify_hero_corner.gd`, renders `C01..C08` from the plan's cameras to `/tmp/maro-hero-corner-renders/`, measures `draw_calls <= 350` and `gpu_med_ms <= 10.0`, and fails if any hero instance has no collider or any surface has no `.tres`. `fade_ok` applies only if the scene has fade bodies; the corner has none (no building stands between camera and player on the walk cases; if the A/B work adds one, the fade check is added with it). A walk driver, `verify_hero_walk.gd`, runs every case in `walk_cases.json` with a character body and prints `WALK_CASE <name> PASS|FAIL`.

The CLAUDE.md wording "20 x 20 m Hero Courtyard" is read here as "the small slice between the zoo and the full town"; this corner is about 90 x 190 m because the accepted landmark is that size.

### 6. The four open items

**C. Skyline stepping up to the arch (C3). Recommendation: terrace architecture, not houses. Built first, because item A depends on it.** Five house forms failed this item; the ledger's finding (`loop-ledger.md:1060`) is that the plate's rise is "balustrade tiers and side pavilions between the stair and the wings". Each side of the stair gets two planted tiers level with stair landings, so they are entered from the landing with no lip:

| Piece (west; east mirrored about x = 200) | Footprint | Floor (`y_plaza`) |
|---|---|---|
| Lower tier | [166, 123.5, 189.8, 150.5] | +4.8 (landing 2, y 147-150.5) |
| Upper tier | [166, 104, 189.8, 123.5] | +9.6 (landing 4, y 120-123.5) |
| Pavilion, open, on the upper tier | [172, 108, 180, 116], 9 m tall | top +18.6 |

Ground under them is at most +4.1 and +5.7, so both floors sit above ground. The pavilion top (+18.6) is above the tiers, below the wing wall top (+28; below the +21 cornice too if the layered form wins) and below the arch main block (+46.5): the skyline steps up. **This changes the accepted greybox.** Inside the two boxes the plan today has houses h011-h014 and h017-h019 (some only partly inside), trees 14, 21, 22, 23, 24, 26, 27, 35 and 45, and the stair-walk-w/e streets north of y 150.5. Those are removed. The street stubs south of y 150.5 stay and end at a short stair up into the lower tier, so the doors of h010, h015 and h016 keep their street. The plan-lint overlap test must agree with this list exactly; any other overlap stops the work. The list is named at the approval gate.

**A. Wing height (M2). Recommendation: settle by A/B after the tiers exist; the layered wing is the form I expect to win, and plain 16 m as built stays unless something beats it.** The wings are 16 m as built; their height was left open at acceptance (`loop-ledger.md:1247`). The plate reads 0.27-0.29 (wing height / block width), a 9 m wing. Lowering to 9 m lost the eye-level A/B twice, the second time "even with the wing faces 100 % clear of houses and trees" (`loop-ledger.md:868`), and the ledger suspects the grader reads terrace architecture as wings. So the comparison is only meaningful once item C is built. Then three forms are compared blind, in both orders, at the frozen eye camera: plain 16 m; layered (9 m body with a strong cornice, set-back upper tier and roof to 16 m); plain 9 m. The form that wins is kept; with no winner, plain 16 m (as built) stays. M2 is reported for the form kept (cornice 9/32 = 0.28; top 16/32 = 0.50); if the kept form's M2 is outside 0.21-0.33, that goes to the owner as a decision at checkpoint 2.

**B. Arch form (L1). Recommendation: one broad monument, not a gate.** Main block 32 wide and 34.5 tall with four corner turrets to 42, as in the accepted greybox, with the 15 x 32 pointed opening as a north-south walk-through passage (plan v3 `:2199`, part of the accepted structure); the view through it kept clear (agent's reading; the owner asked and has not ruled); spire to 53; bell radius 4.5 hung in the upper opening (M3 = 9 / 15 = 0.60, inside 0.55-0.70); the two wings read as part of one 68 m front. Ornament, banding and roof colour follow plate 04.

**D. Plaza framed by fronts (C2). Recommendation: a continuous rim front.** 47 % of the rim is open by structure (stair foot 20 %, street mouths 27 %, `loop-ledger.md:1061`), so houses alone cannot close it. Use the one-storey red-roof rim arcade already in the accepted greybox along the built parts of the rim (north rim, loggia, the nine `plaza-rim` house fronts), and a pylon pair with a low rail at every street mouth so the ring reads as continuous at eye level. The stair foot stays open; it is the composition's axis. Only the rim fronts are built, not the houses behind them.

### 7. Slices

1. **Zoo slice:** concept inventory, hero plan frozen (datum check, plan-lint), draw-call probe, sheen targets, kit pieces, zoo Hero group and checks, review-surface listing. Owner checkpoint 1.
2. **Scene slice:** scene builder, verifier and walk driver, hero corner scene, item C then items A, B, D settled, full gates, wiki page. Owner checkpoint 2.

## Requirements

- **R1.** When a kit builder runs, the system shall take every listed dimension from `hero_corner_plan.json`. If a built GLB's bounds differ from the plan by more than 0.02 m on any listed dimension, then the size check shall fail and name the piece and the dimension.
- **R2.** When a hero piece is exported, the system shall validate it before the glTF export, on a copy welded at 1e-4 m and taken before the sharp-edge split: edges with one face or more than two = 0; winding consistent with no automatic recalculation on the checked copy; triangle count inside the piece's tier. The export shall go to a temp file renamed into place only when its size is <= 2,936,012 bytes (2.8 MiB). If any check fails, then the exit code is non-zero, stderr names the check, and no `hero_*.glb` is left in the output directory.
- **R3.** When the zoo verification runs, the system shall render `Z01..Z12` as before plus `H01..H<n>`, and report `HERO_GROUNDING_CHECK floating=0`, `HERO_STAIRS_CHECK PASS`, `HERO_ARCH_CHECK PASS` and hero `gpu_med_ms <= 8.0`. The old `STAIRS_CHECK` does not count as proof for the hero stair. If a Hero exhibit or an H panel is missing, then the run shall fail.
- **R4.** When the scene builder runs, the system shall write the `.tscn` with instances, materials, collision, terrain, cameras and walk cases from the plan. If the checked-in scene differs from the plan's output, then `--check` shall exit 1 and list the differing nodes. If any hero instance has no collider or any surface has no `.tres` material, then `verify_hero_corner.gd` shall fail and name it.
- **R5.** While the player walks the corner, the system shall give continuous collision: no lip over 0.01 m at any stair, landing, tier, forecourt or paving seam; ramp pitch <= 34°; balustrades and parapets >= 0.95 m on every raised edge; no walk-through wall. If a walk case snags, falls or passes through, then `verify_hero_walk.gd` shall exit non-zero and name the case.
- **R6.** When a render set is ready, the system shall run the side-by-side GPT check against plates 01, 02 and 04 (`atlas-3d` `codex_qa`, PNG copies of the plates), instrument v2, and the concept inventory rows. If the score is under 8.5, any of L1, L2, C1, C2, C3 is a mismatch, or any inventory row is MISSING, then nothing is shown to the owner and each is fixed or, for a form choice, put through a blind A/B.
- **R7.** When materials are checked, the system shall compare each row of `sheen_targets.md` against plate 04 on the eye-level panels. If a material the plate shows as glossy has no visible highlight, or a matt one shines, then that row is a mismatch and blocks the checkpoint.
- **R8.** When an owner checkpoint is reached, the system shall list the sheet on the edit host with every checked render beside its plate, and send a tested link. If a render from the checked directory is missing from the sheet, or the sheet's render hashes differ from the gate stamp, then the checkpoint is not reached.
- **R9.** Where a prop is made on mont-pc, the system shall record its source in the asset manifest and pass R2, R3 and R6 like any other piece. If the piece is structural, a tree or a bush, then the mont-pc AI-3D route shall not be used for it.
- **R10.** When any picture is produced for the owner, the system shall first pass the independent checker and the visual gate on the same build she will see (hero GLB count per worktree checked first). If the checked build and the shown build differ, then the result is void.
- **R11.** When a path under the hero corner tools, the clean kit, the hero scene, the zoo scene or script, or the maro-clean models and materials changes, Gate 1 (`scripts/precheck.sh`) shall run a `hero_corner_gate`: plan-lint, size check, `build_hero_corner_scene.py --check` and the hero tests. If the gate is not selected for such a change, then its selection test shall fail.

## Acceptance

- **A1 (R1).** Given the hero plan, when the stair is built, then a flight is 18.00 x 2.40 x 10.00 m ± 0.02; five flights + four landings + head landing measure 70.00 m and rise 12.00 m; width over the cheeks is 20.40 ± 0.02; there are 20 newels.
- **A2 (R1).** Given the hero plan, when the arch set is assembled on the terrace, then it is 32.00 wide and 12.00 deep, opening 15.00 x 32.00, bell radius 4.50, main block top 34.50, turret tops 42.00 and spire top 53.00 above the terrace floor (+46.50, +54.00 and +65.00 absolute), all ± 0.02; with wings the front is 68.00. A test checks pavilion top < wing wall top < arch main block top.
- **A3 (R2).** Given fixtures `hero_bad_flipped`, `hero_bad_open_edge` (built with `recalc_normals=False`) and a 2.9 MiB fixture, when exported, then each exits non-zero, stderr names the check, and no `hero_bad_*.glb` exists in the output directory. Given a good piece, the same export succeeds.
- **A4 (R3).** Given the zoo with the Hero group, when run with `ATLAS_VERIFY_ASSET_ZOO=1` through `godot-bg`, then output has `VERDICT PASS`, the three `HERO_*` checks pass, hero `gpu_med_ms <= 8.0`, and all Z and H panel files exist. Given the Hero group removed, the same run fails.
- **A5 (R4).** Given the checked-in scene, when one instance is moved by 0.5 m by hand, then `--check` exits 1 and names that node; run twice on the same plan, the output is byte-identical. Given one collider or one material override deleted, `verify_hero_corner.gd` fails and names the node.
- **A6 (R5).** Given the hero corner scene, when `verify_hero_walk.gd` runs the cases (plaza centre to stair foot, up all five flights, through the arch, along each terrace edge, both side stairs, onto each tier through its landing opening, from each street stub up into the lower tier, around each pavilion), then every case prints PASS with 0 snags, 0 falls, 0 pass-throughs and the largest seam lip is <= 0.010 m.
- **A7 (R6).** Given the final renders, when graded, then `codex_qa` >= 8.5 beside plates 01, 02 and 04; L1, L2, C1, C2, C3 have 0 mismatch (3 runs per view, majority); M3 passes; M2 passes or carries the item A record; no inventory row is MISSING.
- **A8 (R7).** Given `sheen_targets.md`, when checked on the eye-level panels, then every row is "match" or "close" and none is "mismatch".
- **A9 (R8).** Given checkpoint 1 or 2, when `node --test scripts/tests/hero-corner-sheet.test.mjs` runs, then the sheet URL returns 200, every PNG in the checked render directory appears in the served page paired with its plate, and the render hashes equal those in the gate stamp.
- **A10 (R9).** Given a mont-pc prop, when the manifest check runs, then its row names the source, and the prop is inside its triangle tier and 2.8 MiB.
- **A11 (R10).** Given the gate stamps, when `town_falsifier_gate.py --suite hero --full-gate /tmp/maro-hero-corner-renders` runs, then it exits 0 with fresh SHA256 stamps for `scene` and `trees` (`verdict PASS`, score >= 8.0, vision_qa >= 7.5, p1_count 0).
- **A12 (R11).** Given a change to only `maro_bell_hero_corner.tscn`, when Gate 1 selects its sections, then `hero_corner_gate` is selected.
- **A13.** Given the placeholder probe scene at the full instance count, when measured, then draw calls are <= 300.

## End-to-end verification

Run in order on one build; all exit 0:

1. `python3 tools/town_pipeline_v3/hero_corner/lint_hero_plan.py` then the kit build, then `python3 tools/blender/maro_clean_kit/check_hero_sizes.py --plan tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`
2. `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d`
3. Zoo: `ATLAS_VERIFY_ASSET_ZOO=1 /Users/pasitnusso/.local/bin/godot-bg --path game-client res://scenes/towns/maro_bell_asset_zoo.tscn`
4. `python3 tools/town_pipeline_v3/hero_corner/build_hero_corner_scene.py --check`
5. `verify_hero_corner.gd` through `godot-bg` (renders C01..C08; `draw_calls <= 350`, `gpu_med_ms <= 10.0`, colliders and materials present)
6. `verify_hero_walk.gd` through `godot-bg` (every `WALK_CASE` PASS)
7. `atlas-3d` `jev_qa`, then `codex_qa` side by side (>= 8.5), instrument v2 items, inventory rows, sheen rows
8. `python3 tools/town_pipeline_v3/town_falsifier_gate.py --suite hero --full-gate /tmp/maro-hero-corner-renders`
9. `node --test scripts/tests/hero-corner-sheet.test.mjs`
10. `./scripts/precheck.sh`

## Interfaces and files

New:
- `tools/town_pipeline_v3/hero_corner/`: `concept_inventory.md`, `sheen_targets.md`, `hero_corner_plan.json`, `lint_hero_plan.py`, `build_hero_corner_scene.py`, `walk_cases.json` (generated), tests.
- `tools/town_pipeline_v3/verify_hero_corner.gd`, `verify_hero_walk.gd`.
- `tools/blender/maro_clean_kit/build_clean_hero_stair.py`, `build_clean_hero_arch.py`, `build_clean_hero_plaza.py` (fountain, paving, rim fronts, pylons), `build_clean_hero_terrace.py` (walls, balustrade, tiers, pavilion), `build_clean_hero_dressing.py`, `check_hero_sizes.py`, bad-mesh fixtures.
- GLBs under `game-client/assets/models/env/maro-clean/` with `hero_` names; `.import` sidecars.
- `game-client/scenes/towns/maro_bell_hero_corner.tscn`.
- `scripts/tests/hero-corner-sheet.test.mjs`.
- PNG copies of plates 01, 02, 04 in the vault refs folder for the GPT check.
- Atlas DB wiki page for the hero corner.

Changed:
- `tools/blender/maro_clean_kit/_maro_kit_common.py`: `validate_hero_mesh()` and the temp-file export path, used only by `hero_*` pieces; old behaviour unchanged for old pieces.
- `game-client/scenes/towns/maro_bell_asset_zoo.tscn` and `game-client/src/World/MaroBellAssetZoo.cs`: Hero group, H panels, `HERO_*` checks.
- `tools/town_pipeline_v3/town_falsifier_gate.py`: `SUITE_SPECS['hero']` with frame ids `C01..C08` (`:28-31`; `C` so scene frames are never confused with the zoo's `H` panels); required domains stay `scene` and `trees` (trees = the corner's trees, bushes and planters).
- `scripts/precheck.sh`: `hero_corner_gate` and its path filter (today `TOWN_V3_PATHS` at `:198` matches only `tools/town_pipeline_v3/`, not the kit, the zoo, the hero scene or the maro_clean models and materials).
- `game-client/assets/materials/maro_clean/*.tres`: sheen values.
- Asset manifest rows for the new GLBs (today no `maro-clean` GLB has a manifest row) and the review-surface listing for the two sheets.
- `README.md` of the town pipeline.

Not touched: old kit builders and GLBs, `verify_finish_slice.gd`, slice greybox files (Zero Collision Mutation), F-315 and F-317 worktrees, the exp worktree (numbers are copied out of it, nothing ships from it).

## Alternatives considered

- **Do nothing / keep the greybox.** The owner accepted structure only; the corner is not final quality.
- **Scale the existing kit GLBs up 2.5-4x.** Smears textures, makes steps 0.9 m deep and ornament giant; fails the eye-level check by construction.
- **One GLB per landmark.** The arch alone breaks the size and triangle caps, and five identical stair flights would be stored five times.
- **AI-3D (Tripo/Meshy) hero pieces, as F-315.** Banned for hero areas by owner decision 2026-11-26; costs credits.
- **Extend `town_v3.py bake` or `verify_finish_slice.gd`.** Both are built around the greybox solids model and the slice's fixed counts and cameras; bending them risks the slice files that must stay unchanged. Separate small tools are less code and no risk to them.
- **Bind materials and collision in C# at run time, as the zoo does.** That is the "blind C# coordinate arrays" pattern the owner rule bans for towns, and it hides the result from the editor and from `--check`.
- **Assemble the scene by hand in the editor.** Coordinates drift from the plan with no check; the plan-to-scene rule is the point of the structure fix ("แก้ยังไง ให้ยั่งยืน ไม่ผิดซ้ำซาก").

## Known limits

- The vault `maro-bell-plan-v3.json` still says "NOT yet accepted", lists tread 0.70, the old aqueduct run, and two height datums. The hero plan file is the accepted record for this corner; the vault json is corrected when `town-lantern-hollow.json` goes through the workflow.
- `structure-inventory.md` row S04 says the opening is 12 x 24; the json and the accepted model say 15 x 32. The json value is used.
- Old-scale 0-10 score differences under about 0.65-0.9 are noise; decisions use items and blind A/B.
- Whether Godot merges repeated instances on its own was not measured; the spec assumes it does not and uses MultiMesh.

## Decisions (owner, date)

- 2026-12-07: spec approved as recommended ("อนุมัติตามที่เสนอ"), including tiers and pavilions replacing the stair-flank houses and the wing-height A/B.
- 2026-12-06: structure accepted as built; wing height (M2), arch form (L1), plaza fronts (C2) and skyline (C3) left open for the hero corner; aqueduct to the backdrop.
- 2026-12-06: mont-pc may make models for simple pieces; materials glossy as in the concept.
- 2026-12-05: concept art leads the town identity.
- 2026-12-04: no blue/red striped tent stalls; never show work that has not passed its check; reviewers run in parallel; type-by-type concept inventory before building.
- 2026-12-03: triangle tiers; every GLB <= 2.8 MiB; 1024 px textures.
- 2026-11-26: clean Blender kit, real shaders, Asset Zoo first, side-by-side GPT check.

## Assumptions

- ASSUMED: tread 0.625 m with a 6 m head landing is the accepted stair (as built), not the json's 0.70 — reversible: Y
- ASSUMED: arch and wing heights are above the terrace floor (+12), checked against the greybox model before the plan is frozen — reversible: Y
- ASSUMED: terrace tiers and pavilions replace houses h011-h014 and h017-h019, nine trees and the stair-walk streets north of y 150.5 — reversible: Y — changes the accepted greybox; named at the gate
- ASSUMED: wing form is chosen by a three-way blind A/B after the tiers exist; plain 16 m stays if nothing wins — reversible: Y
- ASSUMED: the view through the arch opening is kept clear (sky and the existing valley backdrop; the backdrop aqueduct is out of scope) — reversible: Y
- ASSUMED: plaza ring is closed by rim arcade fronts and street-mouth pylons; houses behind the fronts are not built here — reversible: Y
- ASSUMED: "simple pieces on mont-pc" means small props via local TRELLIS.2 and parallel Blender builds; structural pieces, trees and bushes stay Blender-only — reversible: Y
- ASSUMED: the hero corner scene (about 90 x 190 m) stands in for the "20 x 20 m Hero Courtyard" step — reversible: Y
- ASSUMED: hero pieces are held to 2.8 MiB (core note) while old pieces keep the scripts' 3.00 MiB — reversible: Y
- ASSUMED: the hero plan file lives in the repo while the full plan stays in the vault — reversible: Y
- ASSUMED: a new verifier and walk driver are written for the corner; the slice verifier is left alone — reversible: Y — raised by tech, qa

## Acceptance criteria

- [ ] Concept inventory written and checked against the plates by an independent falsifier before any piece is built.
- [ ] Hero plan frozen: datum check against the greybox passes, plan-lint passes, stair sums to 70.00 m run and 12.00 m rise (A1, A2).
- [ ] Draw-call probe at the full instance count reads <= 300 (A13).
- [ ] Every hero GLB passes the pre-export checks and the 2.8 MiB cap; the three bad fixtures are refused (A3).
- [ ] Asset Zoo run passes with the Hero group (`HERO_STAIRS_CHECK`, `HERO_ARCH_CHECK`, `HERO_GROUNDING_CHECK`, all H panels) and fails without it (A4).
- [ ] Sheen rows against plate 04 have no mismatch (A8).
- [ ] Owner checkpoint 1: zoo hero sheet on the edit host, sheet test passes, owner answer recorded (A9).
- [ ] Scene builder is deterministic; `--check` catches a moved node; the verifier catches a missing collider or material (A5).
- [ ] Walk cases all PASS: 0 snags, 0 falls, 0 pass-throughs, lip <= 0.010 m (A6).
- [ ] `codex_qa` >= 8.5 beside plates 01, 02, 04; L1, L2, C1, C2, C3 with 0 mismatch; no inventory row MISSING; items A-D each closed by A/B or a recorded owner decision (A7).
- [ ] `--strict-3d`, `verify_hero_corner.gd`, `town_falsifier_gate.py --suite hero --full-gate` and `precheck.sh` (with `hero_corner_gate` selected) exit 0 on the shown build (A11, A12).
- [ ] Atlas DB wiki page for the hero corner visible on the edit host.
- [ ] Owner checkpoint 2: hero corner sheet on the edit host, sheet test passes, owner answer recorded.

## Appendix — spec review

- 2026-12-06 spec-review: lenses tech, qa, product (ux skipped: no screens). Findings 20 raw → 16 merged (4 dup; citations checked by the falsifier on substance, not grepped one by one). Heavy audit: facts 61/72 true, 11 corrected; falsifier on 14 claims: 10 hold, 4 partly, 0 disproved, plus 5 extra false spec claims, all corrected.
  Applied: explicit height datum (arch/wings above the +12 terrace); wings no longer called owner-accepted, item A re-ordered after item C; tier and pavilion footprints set and tied to stair landings; cheeks outside the box, 20 newels; scene builder writes collision and materials; new `verify_hero_corner.gd` and `verify_hero_walk.gd` instead of the slice verifier; hero panel set and `HERO_*` checks in the zoo; pre-export validation and enforced 2.8 MiB; `hero` gate suite with frame ids; `hero_corner_gate` in Gate 1; MultiMesh and an early draw-call probe; concept inventory and dressing pieces; wiki page; sheet test; minor citation fixes. Asked at gate: 1. Assumed: 11.
  Scoped re-audit: 10 open, all with evidence and fix text. Because they were corrections of fact (lower tier did not reach landing 2; arch main block is 34.5 with turrets to 42; wing ridge +32.6; exact list of houses and trees displaced; landing openings; panel count; scene frame ids C01..C08; precheck path wording), they were applied directly and have NOT been re-checked by an independent reviewer.
