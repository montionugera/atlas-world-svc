# Town visual gate blocks on FAIL: stamp from check output, eye-level crops, ownership fix — research notes

Source: owner feedback note `agentic-vault/02_Projects/PROJ-atlas-world/Refs/Feedback/town fail-v1.md` (5 screenshots, 2026-12-04) on F-315 (Maro Bell v3 Plate 4 hero kit), an orchestrator analysis, and two independent falsifier runs (process, visual) on 2026-12-04. Both falsifiers returned HOLDS WITH CORRECTIONS. Their full report files were not written; this file is the only durable record.

## Owner's question

"The town looks fine overall but not great. Which role made the mistake, what process should change, what role should be added?"

## Finding

No role was missing and no gate was impossible to run. Every check that existed returned FAIL and the work went past each one.

Re-checked by the orchestrator against files:

- Hero-kit per-piece check ran 7 times on 2026-12-03 07:50 to 08:05, every round FAIL with 2 P1 (scores 6.5, 6.8, 7.2, 7.2, 7.6, 7.2, 7.2) in `/tmp/maro-v3-hero-raw/qa/hero_vision_qa*.json`. Kit committed 08:08 (`56989bae`), wired into the town 08:24 (`72c94d9a`).
- Town check: scene 6.2 FAIL, crops 6.3 FAIL, P1s open (`/tmp/maro-v3-town-renders/qa_v2/vqa_scene_v2.json`, `vqa_crops_v2.json`). F-315 spec acceptance is `>= 8.0`, `0 P0`, `0 P1`.
- `town_falsifier_gate.py --full-gate /tmp/maro-v3-town-renders --suite town` exits 1: stale stamp hash, scene verdict FAIL, score 6.00, 3 P1. The stamps on disk date from 2026-12-02 20:39, before the F-315 renders.
- `scripts/precheck.sh` calls no visual gate.
- `docs/studio/agent-org.json`: `tools/town_pipeline_v3/` has `game-engine-platform-lead` as primary owner with the art director only consulted; `game-client/assets/data/towns/` is not in the ownership matrix; `gates.town_3d.required_frames` lists only F01..F09 (proof-slice frames, the town uses T01..T12).
- `.agents/skills/atlas-studio-cos/SKILL.md` lines 40 and 43 already require the falsifier VETO loop and `--full-gate` exit 0.

Reported by the falsifiers, not re-checked:

- F-311 shipped and was promoted with FAIL stamps on disk (scene 6.0 / 3 P1, trees 5.2 / 6 P1).
- The stamp writer takes verdict, score and P1 count as command-line arguments (`town_falsifier_gate.py:243-249`), and the stamp hash covers the images, not the code they were rendered from.
- The gate arch in the owner's first two screenshots is `kit/maro_v3_gate_arch_bridge.glb`, hand-built by `tools/blender/build_maro_v3_gate_kit.py` in release 1.37 and kept unchanged by F-315: 5,096 triangles, one trim-atlas material, a 16-sided arch, wedge stones alternating 0.50 / 0.62 / 0.74 m deep, portcullis beam ends at x = 3.475 m against an opening 3.05 m wide at y = -0.68 and 1.77 m at y = -0.20.
- No in-scene eye-level Asset Zoo check ran for the hero kit; `maro_bell_asset_zoo.tscn` was last committed in release 1.35 and holds no hero pieces. The spec asked only for a 6-view flat-light turntable per piece.
- The spec sent H1 to H5b and the H7 trunk to Tripo and H6 to Meshy without naming the 2026-11-26 ban on AI meshes in hero areas. The owner approved the Tripo spend.
- A full-frame review misses the gate defects; only a 1:1 crop shows them.
- Pass marks differ across documents: 7.5, 8.0, 8.5.
- F-315 `plan.md` is still the empty template.
- Inferred only: the same session built the kit, ran the vision checks and wrote the handoff. No falsifier stamp or report exists for F-315, and the handoff's "falsifier" scores equal the raw check scores. The handoff offered playtest or ship and left the call to the owner, but omitted the FAIL verdict and the P1 list and reported "0 P0".

## Visual causes, ranked by the visual falsifier before it read the analysis

1. Thin town fabric on flat ground (layout, terrain).
2. Close-range finish at the player camera: faceted gate arch, oversized uniform paving and stone blocks, hard paving-to-grass line, flat lawn (geometry, material, ground join).
3. Plaza, stair and bell sanctuary line reads small (composition, set dressing).
4. Backdrop is green hills, not mountains, waterfalls and aqueduct.
5. Trees are saturated single-colour blobs.
6. Follow camera keeps the character at about 6% of the frame.
7. Lighting and post-processing cost little.

Ground joins, set dressing, foliage, backdrop, materials and the gate arch can be fixed without moving buildings.

## Proposals that survived falsification

1. The stamp takes its verdict from the check's output file and is bound to the current commit; handoff and ship read the stamp.
2. Before a visual feature starts, run the falsifier on the current state; the spec names the P1s it will close. Rated strongest.
3. Run the eye-level check the repo rule already requires, with 1:1 crops, and include older pieces kept in the scene.
4. Ownership: `3d-art-visual-director` becomes primary or co-primary owner of placement (`build_town_finish_kit.py`) and of composition and set dressing; add `game-client/assets/data/towns/` to the matrix; fix `required_frames`.
5. Builder, checker and handoff writer are different sessions.
6. One pass mark.

## Rejected

- A new Environment Composition Lead role. Both falsifiers: the existing reviewer already flagged the composition P1s, the failure was going past a FAIL, and one more veto can be passed the same way.
- Wiring the verdict into ship alone. The owner saw the problem at playtest, before any ship.
- Paint-over on greybox frames alone. It does nothing for craft and can approve a sparse layout.

## Owner decisions still open

- Allow one layout revision pass, or first fix everything that needs no building moved.
- Keep the Tripo exception to the AI-mesh ban for hero buildings.
- Whether F-311, promoted with FAIL stamps, stands as "accepted for now".

## Not checked by anyone

- Texture resolution and texel scale.
- Whether the runtime triangle stripping at `TownV3Finish.gd:4151` damages anything visible.
- Why fixing stopped after one of three allowed rounds.
