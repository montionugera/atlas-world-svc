---
title: "Town visual gate blocks on FAIL: stamp from check output, eye-level crops, ownership fix"
id: F-317
status: refined
from_idea: I-402
---

# Town visual gate blocks on FAIL: stamp from check output, eye-level crops, ownership fix

Owner request, word for word (2026-12-04): "คือตอนนี้เมืองก็สวยดีโดยรวม แต่ไม่ถึงกับดีมาก ... อยากใให้ลองวิเคราห์หน่อยว่า Role ไหนผิดพลาด ควรปรับ Process / เพิ่ม Role อะไร", then "เชคกับ Falsifier ก่อน", then chose "แก้ process ก่อน" (no new role).

The owner will confirm this three ways: opening a town for a playtest, by any script, shows the town's current visual verdict on screen before play (PASS, FAIL with the P1 list, STALE, or NO VERDICT); every check round leaves a note in her vault under `Refs/Feedback/building-<town>/check-<round>.md`; and `psrw ship` on a feature that changes the town stops with that same verdict when it is not PASS.

Evidence and falsifier findings: `~/.local/state/atlas-lane/reports/I-402-town-visual-gate-falsifier-findings-2026-12-04.md`.

## Problem

On F-311 and F-315 every visual check returned FAIL and the work went past each one.

Which role made the mistake: the `chief-of-staff` seat (the orchestrating session) is the primary one. It went past FAIL verdicts and past two rules of its own playbook (no playtest on FAIL, full gate must exit 0). `3d-art-visual-director` is second: no in-scene eye-level check ran, and the gate arch from release 1.37 was kept while the reviewer rated the gatehouse P1. No role was missing.

- The hero-kit per-piece check failed 7 rounds (2 P1 each); the kit was committed 3 minutes after the last FAIL.
- The town check stood at 6.2 with open P1s against a spec bar of 8.0 and 0 P1; the handoff listed "6/6 gates PASS" and offered playtest or ship.
- The stamp writer takes `--verdict`, `--score`, `--p1` as typed arguments. The check outputs do not say which images were judged, and one render folder holds 13 of them scored 4.5 to 6.5, so a kind one can be picked. Stamps and renders live in `/tmp`, where neither `psrw ship` nor a playtest reads them.
- `scripts/precheck.sh` calls no visual gate. `town_falsifier_gate.py` has no tests.
- The owner's screenshots show defects at the player camera (gate arch, ground joins) that the 12 wide town frames, rendered at 1280x720, do not show.
- The playtest itself ran from a throwaway script written outside the repo, so nothing in the repo stood between a FAIL and the owner's screen.
- `docs/studio/agent-org.json` gives placement of houses, trees and props to the engine lead and lists no owner for `game-client/assets/data/towns/`. No script reads that file; the org file Gate 1 reads is `.claude/team-org.json`, whose `visual-qa` falsifier points at the character check, not the town gate.

## Why now

F-315 is waiting on this: the next round of town visual work should run under a gate that cannot be passed by leaving a line out of a handoff.

## Goal

When a feature changes what a town looks like, the owner and `psrw ship` see the independent visual verdict for exactly that state of the town, and a FAIL stops ship unless the owner has accepted it for now.

## Non-goals

- Making the town look better. This gate makes a FAIL impossible to miss and keeps it out of a release; the gate arch, ground joins, set dressing and backdrop are F-315 or a follow-up, run under this gate.
- A new role. Both falsifiers rejected it.
- A door on per-piece turntable checks or on the Asset Zoo scene. The door is the in-scene town verdict with eye-level frames, which is the picture the player sees; per-piece checks stay the builder's own tool.
- Changing the M1 to M7 milestone pipeline or its 8.5 mark.
- A playtest launcher script, a web panel, and a claim of which P1s were closed between rounds.
- Defeating a session that edits the record file by hand to lie. The aim is to remove the typed-in verdict, the picked check and the silent omission.

## Users and jobs

- Owner, on a phone, about to playtest a town: wants to know before looking whether the checker passed it and what it flagged.
- Orchestrating agent finishing a town feature: needs one command that says whether it may hand over or ship.
- Independent falsifier: runs the judge command itself, and can add defects it sees; its verdict is the thing the gate reads.

## Success measure

A committed fixture built from F-315's real check outputs makes `check` exit 1 and print the 4 scene P1 titles. With no record, the town scene shows `NO VERDICT` and the precheck section fails with "no record". No feature that changes a town reaches `release/<v>` with a FAIL or stale verdict and no owner acceptance line.

## Approach

Chosen: the gate owns the whole chain render, judge, record, and one committed record per town is read by two doors (ship, and the town scene itself at playtest).

1. **Town inputs.** `tools/town_pipeline_v3/visual_gate_inputs.json` names each town's scene. The gate computes the scene's input set as every `res://` path reachable from the scene file through text resources (`.tscn`, `.tres`, `.gd`, `.cs`, `.gdshader`, `.json`), plus `extra` globs from the config for paths built at run time. The set always includes `game-client/project.godot`, the `.import` file of every reached asset, and the town's verify script, which holds the camera positions. `inputs_tree` is the sha256 of `git ls-files -s` over that set.
2. **Render.** `town_falsifier_gate.py render --town <id>` refuses to start when an input path has uncommitted changes, runs the town's verify script through `godot-bg` with `ATLAS_TOWN_GATE_RENDER=1`, and writes `render_manifest.json` beside the frames: `inputs_tree` at render time and the sha256 of every required frame.
3. **Judge.** `town_falsifier_gate.py judge --town <id> --domain <scene|trees|eye>` requires the manifest's `inputs_tree` to equal the current one, sends that domain's frames and the town's concept references to `vision_qa` through the `atlas-3d-mcp` command line with the rubric and milestone named in the town's config, and appends the raw structured answer with the sha256 of every image sent to the committed run log `docs/studio/visual-verdicts/<town>.runs.jsonl`, keyed by `inputs_tree` and domain, whatever folder the frames were rendered into. It takes no verdict, score or defect count as input. `--add-defects <file>` lets the falsifier add defects of its own; added defects can lower a verdict and never raise it.
4. **Verdict rule.** Per domain: `p1_count` = defects of severity P0 or P1 in the first run-log entry for this `inputs_tree` plus added defects; `score` = that run's `overall_score`; PASS only when `p1_count` is 0 and `score` meets the pass mark. The judge's own verdict word is stored and not used: it scores against its own 8.5 target and can answer `CONDITIONAL_PASS`. Later runs on the same `inputs_tree` are logged and do not change the verdict. The record and the verdict block show every run since `previous` across all input states, for example "5 runs, 3 states, 4 FAIL", so a one-line commit made to buy a fresh first run is visible. A P1 title is the defect's `<location> — <issue>`, cut at 120 characters. The gate does not claim which P1s were closed, because the judge words the same defect differently from run to run.
5. **Committed record.** `town_falsifier_gate.py record --town <id> --feature <F-NNN>` writes `docs/studio/visual-verdicts/<town>.json`: the new entry (feature, `inputs_tree`, per-domain verdict, score, P1 titles, run summary, timestamp) and the previous entry kept as `previous`. An optional `owner_acceptance` entry holds an `inputs_tree`, the owner's exact words, the date and the message it came from.
6. **Check.** `town_falsifier_gate.py check --town <id>` exits 0 when the entry's `inputs_tree` equals the current one and every domain is PASS, or when an `owner_acceptance` entry matches the current `inputs_tree` (output carries `ACCEPTED FOR NOW` with her words and date). Otherwise it exits 1 with the verdict block: NO RECORD, STALE, DIRTY (an input path has uncommitted changes), TAMPERED (the run log at the gate base is not a prefix of the current run log), or FAIL with the P1 titles, with `previous`'s P1 titles listed beside them.
7. **Ship door.** New precheck section `town_visual_verdict`. Its selector pipes the changed paths to `town_falsifier_gate.py inputs-changed`; for each town it names, the section runs `check`. It keys on the town, so the post-merge run on `release/<v>` reads the same record.
8. **Playtest door.** In a debug build the town scene runs `check` for its town when it starts and shows the verdict block on screen until the first input, whatever script or editor launched it. `ATLAS_TOWN_GATE_RENDER=1` turns the overlay off, so it never lands in a judged frame. A FAIL is shown, it does not stop play (decision D2). A handoff that offers a playtest pastes the `check` output word for word. No launcher script is added: a rule naming one launcher would be skipped the way F-315's playtest skipped the repo.
9. **First record and what ships on acceptance.** The first Maro Bell v3 record is made on this feature's branch once the eye-level frames exist. The town is expected to FAIL it, and this feature changes town inputs itself (the overlay, the verify script), so I-402 ships on an owner acceptance entry, and so does F-315 unless its town passes. After that, `previous` is every feature's baseline, and a town visual spec lists the P1 titles from the current record that it will close.
10. **Eye-level frames.** `verify_finish_town.gd` adds player-camera frames `E01..E06` (south gate outside, south gate inside, plaza fountain, sanctuary stair base, a residential street, a ring-wall base), rendered at 1920x1080 while the wide frames stay 1280x720. They are judged as the third domain, `eye`, sent as tiles of at most 1024 px with no downscaling.
11. **Vault check note.** `record` also writes `<refs>/Feedback/building-<town slug>/check-<round>.md` (decision D1), where `<round>` is the next free number in that folder: verdict, score, run summary, each P1 with location, issue and fix text, the previous round's P1 titles, any acceptance entry, and embedded 1024 px copies of the six eye-level frames and of every frame named in a P1 location.
12. **Org and documents.** `.claude/team-org.json` gains a `town-visual` falsifier whose `gate_cmd` is the `check` command. `agent-org.json`: `3d-art-visual-director` becomes primary owner of `tools/town_pipeline_v3/build_town_finish_kit.py` (engine lead consulted) and its `owns` list gains composition and set dressing of the player-camera picture; `game-client/assets/data/towns/` gets `game-designer-lead` as primary with the art director consulted; `gates.town_3d.required_frames` is keyed by suite. Playbook and CLAUDE.md state the town pass mark once by pointing at the gate constants, and state that the session that builds does not run `judge`.

## Requirements

- R1. When `judge` runs, the gate shall take its score and P1 count only from the `vision_qa` answer it received in that run and from `--add-defects`.
  - If the `vision_qa` call fails, or its answer has `ok` false or a non-zero `exit_code` (the command line exits 0 in that case), or lacks `overall_score`, `verdict` or `defects`, or a defect lacks `severity`, `location` or `issue`, then the gate shall exit 1 and log nothing as a run.
  - If `--add-defects` would remove or downgrade a defect, then the gate shall exit 2.
- R2. When `render` runs, the gate shall write `render_manifest.json` with `inputs_tree` and per-frame sha256.
  - If an input path has uncommitted or untracked changes, then `render` shall exit 1 naming the paths.
  - If the manifest's `inputs_tree` differs from the current one, or a frame's sha256 differs from the manifest, then `judge` shall exit 1.
- R3. When `record` runs with a `scene`, a `trees` and an `eye` entry in the run log for the current `inputs_tree`, the gate shall write the town's record and move the old entry to `previous`.
  - If any domain has no run-log entry for the current `inputs_tree`, then `record` shall exit 1.
- R4. When `check` runs, the gate shall exit 0 only for a current all-PASS entry or a current `owner_acceptance` entry.
  - If the record is absent, stale or FAIL, or an input path has uncommitted changes, or the run log at the gate base is not a prefix of the current run log, then the gate shall exit 1 and print the verdict block.
- R5. When a changed path is in a town's input set, `precheck.sh` shall run `town_visual_verdict` for that town; when none is, it shall show a visible SKIP.
  - If the selector itself fails, then the section shall run for every configured town.
- R6. When a debug build of a configured town scene starts without `ATLAS_TOWN_GATE_RENDER`, it shall run `check` and show the verdict block on screen before play.
  - If `check` cannot be run or does not answer within 5 seconds, then the scene shall show `NO VERDICT` with the reason and start play.
- R7. When the town suite's frames are discovered, the gate shall require `T01..T12` and `E01..E06`.
  - If any is missing, then `render` and `judge` shall exit 1 naming the missing ids.
- R8. When a `res://` path reachable from a configured town scene is missing from that town's computed input set, the input-set test shall fail.
- R9. The gate shall decide PASS from its own constants only (score 8.0, 0 P1), never from the judge's verdict word; town documents shall not restate a different number.
- R10. `gates.town_3d.required_frames` in `agent-org.json` shall be an object keyed by suite, `{"slice": [F01..F09], "town": [T01..T12, E01..E06]}`, equal to the frame ids in the gate's suite table; a test shall fail when they differ.
- R11. When an `owner_acceptance` entry is what makes a result pass, `check`, the precheck section, the on-screen block and the next check note shall print its words and date in full.
- R12. When `record` writes a town's record, the gate shall also write the check note described in Approach item 11 and shall never overwrite an existing note.
  - If the refs folder does not exist on this machine, then `record` shall still write the record, print a visible `NOTE SKIPPED` line with the path, and exit 0.
- R13. When a `game-client/scenes/towns/*_finish.tscn` scene is neither configured in `visual_gate_inputs.json` nor listed there as exempt with a reason, the config test shall fail.

## Acceptance

Judge calls are replaced by a recorded answer in tests (`ATLAS_TOWN_JUDGE_FIXTURE=<file>`), and the refs folder by a temporary one (`ATLAS_VAULT_REFS`); nothing in Gate 1 calls a paid or networked judge or writes into the owner's vault.

- A1 (R1). Given the recorded answer `fixtures/f315_scene.json` (F-315's `vqa_scene_v2.json`: 6.2, 4 P1), when `judge --domain scene` runs, then the logged run and the verdict say FAIL, 6.2, 4 P1, and the 4 printed titles equal the 4 P1 `location — issue` strings read from the fixture in the same test.
- A2 (R9). Given an answer with verdict word PASS, 8.4 and one P1 defect, then FAIL. Given verdict word FAIL, 8.2 and no P1, then PASS. Given `CONDITIONAL_PASS`, 7.9 and no P1, then FAIL.
- A2b (R1). Given an answer with `ok` false while the command exits 0, then the gate exits 1 and the run log is unchanged.
- A3 (R1). Given a passing answer and `--add-defects` with one P1, then FAIL; given a failing answer and an add-defects file that omits its defects, then still FAIL.
- A4 (R2). Given an edited, uncommitted file in the input set, when `render` runs, then exit 1 naming that file.
- A5 (R2). Given a manifest written before a commit that changes an input, when `judge` runs, then exit 1 with "stale render".
- A6 (R4). Given a PASS entry and then a commit that changes an input path, when `check` runs, then exit 1 with `STALE`.
- A7 (R4, R11). Given a FAIL entry and an `owner_acceptance` entry for the current `inputs_tree`, then exit 0 and the output contains `ACCEPTED FOR NOW`, her words and the date; after one more input-path commit, exit 1.
- A8 (R1, verdict rule). Given a FAIL run and then a PASS run on the same `inputs_tree`, from the same or a different render folder, then the verdict is FAIL and the block shows "2 runs, 1 state, 1 FAIL".
- A8b (verdict rule). Given a FAIL run on one state, a commit to an input, and a PASS run on the new state, then the verdict is PASS and the block shows "2 runs, 2 states, 1 FAIL".
- A8c (R4). Given a run log with one line removed compared with the gate base, then `check` exits 1 with `TAMPERED`.
- A9 (R5). `precheck.sh --print-town-visual-selector` prints `RUN maro_bell_v3_town` for `game-client/src/World/TownV3Finish.gd`, for `game-client/assets/shaders/maro_sky_clouds.gdshader` and for `game-client/project.godot`, and `SKIP` for `docs/README.md`.
- A10 (R7). Given a render folder with T01..T12 only, then `judge` exits 1 naming E01..E06.
- A11 (R6). A headless debug run of the town scene with a FAIL record logs overlay text containing FAIL and the P1 titles; with `ATLAS_TOWN_GATE_RENDER=1` it logs no overlay; with the gate script renamed away it logs `NO VERDICT`.
- A12 (R8). The input set computed for `maro_bell_v3_town_finish.tscn` contains `TownGreyboxV3.cs`, `maro_sky_clouds.gdshader`, every `.tres` under `assets/materials/maro_clean/` that `TownV3Finish.gd` loads, `project.godot`, `verify_finish_town.gd` and the `.import` file of one hero GLB.
- A13 (R10). Removing `E06` from `town` in a copy of `agent-org.json` makes the test fail.
- A14 (R12). Given a temporary refs folder and two `record` calls on different `inputs_tree` values, then `Feedback/building-maro-bell-v3/check-1.md` and `check-2.md` exist; `check-2.md` holds the verdict, score and P1 titles equal to the committed record and lists round 1's P1 titles under a "previous round" heading. A third call with `check-3.md` already present writes `check-4.md`.
- A15 (R12). Given a refs folder path that does not exist, then `record` exits 0, the record file is written and the output contains `NOTE SKIPPED`.
- A16 (R13). Adding an empty `x_finish.tscn` under `game-client/scenes/towns/` in a scratch tree makes the config test fail until it is configured or exempted.

End-to-end verification, scripted in `scripts/tests/town_visual_gate_e2e.sh` with a temporary refs folder: after `render`, `judge` (three domains) and `record` on Maro Bell v3, (a) `town_falsifier_gate.py check --town maro_bell_v3_town` prints a verdict, score and P1 titles equal to the values read from the committed `docs/studio/visual-verdicts/maro_bell_v3_town.json` in the same script, and exits 0 only if that record is PASS or accepted; (b) a headless debug run of the town scene logs the same block; (c) `PRECHECK_FULL=1 ./scripts/precheck.sh --no-install` runs `town_visual_verdict` with the same exit code as (a); (d) after a scratch commit that changes a town input, (a) to (c) print `STALE` and (a) and (c) exit 1.

## Interfaces and files

- `tools/town_pipeline_v3/town_falsifier_gate.py` (input set, render, judge, record, check, frame set, note writer; the typed `--verdict/--score/--vision-qa-score/--p1` arguments and `--write-stamp` are removed), new `tools/town_pipeline_v3/test_town_falsifier_gate.py` and `fixtures/`, new `tools/town_pipeline_v3/visual_gate_inputs.json`
- `tools/town_pipeline_v3/verify_finish_town.gd` (E frames), `game-client/src/World/TownV3Finish.gd` or the scene's HUD script (verdict overlay)
- `scripts/precheck.sh` (section and selector; `PRECHECK_FULL=1` forces the section), new `scripts/tests/town_visual_gate_e2e.sh`, `scripts/town-v3-slice-check.sh` (runs the new unit tests beside `test_town_v3`, so Gate 1 runs them)
- `docs/studio/visual-verdicts/<town>.json` and `<town>.runs.jsonl` (new), check notes under the vault's `Refs/Feedback/building-<town slug>/` (outside the repo), `.claude/team-org.json`, `docs/studio/agent-org.json`, `.agents/skills/atlas-studio-cos/SKILL.md`, `.claude/agents/3d-art-visual-director.md`, `.claude/agents/independent-falsifier.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`

Slices: S1 input set, judge, record, check, tests, precheck section. S2 render manifest, eye-level frames, in-scene verdict overlay, first Maro Bell v3 record. S3 vault check note. S4 org files and documents.

## Alternatives considered

- Do nothing. The playbook already forbids playtest on FAIL and requires the full gate; both were passed over twice.
- Keep stamps in `/tmp` and have precheck run `--full-gate` there. Lost on reboot, invisible to another session, and needs a Godot render inside Gate 1.
- Let the stamp writer read check-output files handed to it. The files do not say which images were judged, so the kindest of several can be handed in.
- One record per feature. Precheck has no feature identity on the post-merge release run; a record per town needs none and gives every feature its baseline for free.
- A repo playtest launcher that prints the verdict. F-315's playtest ran from a script outside the repo; a launcher is one more thing to skip. The scene shows the verdict itself.
- A new Environment Composition Lead role. Rejected by both falsifiers: the reviewer already flagged the composition P1s.
- Bind the record to the commit hash. Any commit, including the one that adds the record, would make it stale.

## Known limits

- Acceptance can become routine. All 11 judge results on disk for this town are FAIL (4.5 to 6.5), and any edit to a town input, a collision fix included, makes the record stale. R11 keeps every acceptance in front of the owner; nothing stops one being written.
- "The session that builds does not run `judge`" is a written rule only.
- A record costs one Godot render and three judge calls, each up to 600 seconds on the ChatGPT quota. Whether one call handles about 40 images was not measured.
- Why fixing stopped after one of three allowed rounds on F-315 is not known, and nothing here addresses it.

## Decisions (owner, 2026-12-04, at the approval round)

- D1, where the verdict is shown: "ใส่ ใน Note /building-{town}/check-{round}" under `agentic-vault/02_Projects/PROJ-atlas-world/Refs/Feedback`. Every check round becomes a note in her vault, beside her own feedback notes. No web panel is built in this feature.
- D2, FAIL at playtest: show the verdict on screen and launch.
- D3, acceptance entry: the agent she said it to writes her exact words with the message reference; every door prints them in full.
- D4, how check notes are written (second approval round): plain markdown files written straight into `Refs/Feedback/`, with 1024 px images. The vault's rule 5 (`vault-engine commit` only) is not applied to this folder.
- Spec approved as recommended by the owner on 2026-12-04, after the independent falsifier pass she asked for.

## Assumptions

- ASSUMED: the record lives at `docs/studio/visual-verdicts/<town>.json` — reversible: Y
- ASSUMED: town pass mark is score 8.0 and 0 P1 for every domain; the separate 7.5 `vision_qa_score` field is dropped — reversible: Y
- ASSUMED: the first judge run per `inputs_tree` decides; a judge fluke is handled by owner acceptance or by changing the town, not by re-running — reversible: Y
- ASSUMED: the judge is called with rubric `env` and `structured: true`; the milestone value is taken in the plan from the calls that produced F-315's check outputs — reversible: Y
- ASSUMED: six eye-level frames at the spots listed, 1920x1080; exact positions are set in the plan — reversible: Y
- ASSUMED: the overlay runs `check` through `OS.execute` in debug builds only and is absent from exported builds — reversible: Y
- ASSUMED: the proof slice suite (F01..F09) keeps `--color-check` and gets the same render, judge, record, check commands as a second configured town — reversible: Y
- ASSUMED: "the session that builds does not run `judge`" stays a written rule; the record does not try to prove who ran it — reversible: Y
- ASSUMED: owner acceptance is written by the agent she said it to; nothing authenticates it (decision D3) — reversible: Y — raised by qa, product
- ASSUMED: the refs folder comes from `canonical_refs_dir` in `docs/studio/agent-org.json` (today `agentic-vault/02_Projects/PROJ-atlas-world/Refs`), overridable by `ATLAS_VAULT_REFS` — reversible: Y
- ASSUMED: images for a check note are copied into the same `building-<town slug>` folder and embedded with Obsidian syntax (decision D4 covers the direct write) — reversible: Y
- ASSUMED: `<town slug>` for `maro_bell_v3_town` is `maro-bell-v3`, set per town in `visual_gate_inputs.json`; a round is one `record` call — reversible: Y
- ASSUMED: the vault note is the review surface for this artifact, by the owner's D1 answer; the 2026-08-15 rule about the edit host is not applied to it — reversible: Y
- ASSUMED: paths built at run time by string concatenation are covered by `extra` globs in the config, not by the reachability scan — reversible: Y

## Acceptance criteria

- [ ] A1 to A16 pass as unit tests or scripted checks that `scripts/town-v3-slice-check.sh` runs
- [ ] The end-to-end verification above behaves as written
- [ ] A Maro Bell v3 record made by the gate on this feature's branch is committed, with its `check-1.md` note in the vault Feedback folder
- [ ] `.claude/team-org.json` passes `validate_org.py` with the `town-visual` falsifier; `agent-org.json` ownership rows, playbook, CLAUDE.md and agent files match the Approach, item 12
- [ ] README documents the record, the two doors, the check note and the acceptance entry

## Appendix — spec review

- 2026-12-04 spec-review: lenses tech, qa, product, run one at a time (machine swap 0.89). Findings 13 raw → 12 merged (1 dropped: contradicts disk — `ATLAS_GODOT_MONO` is at `scripts/precheck.sh:49`; dup 1: acceptance entry raised by qa and product).
  Applied: success measure rebuilt on a committed fixture; the gate calls the judge itself and logs every run to a committed run log; first run per `inputs_tree` decides; input set computed from the scene's `res://` reachability; record keyed by town, previous entry as baseline; `.claude/team-org.json` falsifier and Gate 1 test wiring; P1 title defined; end-to-end script; `required_frames` keyed by suite; DIRTY state; on-screen verdict block; acceptance printed in full; failing roles named in Problem. Answered from disk: 0. Asked at gate: 3 (D1, D2, D3), all answered by the owner on 2026-12-04.
- 2026-12-04 independent-falsifier on the spec, at the owner's request: APPROVE WITH CHANGES, 8 changes, all applied. Playtest door moved from a launcher script into the town scene; PASS decided by score and P1 count only, not the judge's verdict word; `ok` and `exit_code` checked on the judge answer; closed/opened P1 matching dropped; runs shown across all input states plus a TAMPERED check on the run log; the spec states that I-402 and F-315 ship on owner acceptance; input set gains `project.godot`, `.import` files and the verify script, plus a test that no finish scene is left unconfigured; eye-level frames at 1920x1080 as a third domain; vault notes never overwrite, tests use a temporary refs folder, and the vault write rule goes to the owner. Remaining bypasses are listed under Known limits.
