---
title: "Atlas World Godot 4.8 Mono development migration and isolated 4.7.2 fallback"
id: F-411
status: refined
from_idea: I-499
---

# Atlas World Godot 4.8 Mono development migration and isolated 4.7.2 fallback

## Problem
The 4.8 development copy must not silently select 4.7.2 or change the engine used by Forge. scripts/godot-verify.sh:13-31 and scripts/godot-perf-gate.sh:8-36 need exact series checks. scripts/run_playtest.sh:6-22 can hide import failures.
## Why now
Audy addendum L220 allows I-499 independently of the F-410 merge. Start only with a free slot and no other active Atlas World lane. If I-499 lands first, rerun F-410 Gate 1 on the 4.8 release base before F-410 lands. Real Maro Bell passed 75/75 on both engines. The four prior failures were reproduced by omitting the map. The limited local comparisons do not prove crash resolution or release readiness.
## Sketch
After independent preflight and approval, use one claimed worktree with serial commits. Validate each lane against its own parent. No global environment defaults or modification of shared godot-bg. Stop on unrelated changes. Roll back on an isolated pre-migration checkout using 4.7.2 and .NET 8 with separate caches. The local godot-mono Forge route covers only ~/workspace/repos/atlas-character-forge and its children. For external interactive Forge previews set GODOT_BIN to the absolute 4.7.2 launcher path. Capture independently uses godot-bg, which must stay on 4.7.2.
## Acceptance criteria
- [ ] godot-core first. In game-client/GameClient.csproj update SDK to 4.8.0, target net10.0 and correct the comment. Preserve package pins. Set project.godot features to 4.8. Run dotnet restore before dotnet build --no-restore.
- [ ] tooling-tests second. Cover verify, perf, run_playtest, run_mac, run_mac_map_builder, town-v3-slice-check and normalize_hero_kit. Pin signed 4.8 Mono for interactive use and godot-bg-4.8 for automated GPU on Mac. Explicit overrides must retain version validation and automated nofocus. Reject failed or missing versions, wrong series, non-Mono, timeout and import errors before continuing. No timestamp masking. In scripts/system-deps.json keep both dependencies optional and correct install, verify and usage for SDK 10 and 4.8 Mono.
- [ ] Update MONO fixtures to 4.8 and test rejection of 4.7.2 in both scripts/tests/godot-verify.test.mjs and scripts/tests/godot-perf-gate.test.mjs. Run both explicitly. Test every launcher including override paths.
- [ ] integrator last, README.md only. Document version, selection, verification and rollback. Defer descriptive references in .cursor/rules/*.mdc, .agents/skills/*/SKILL.md, .claude/team-org.json and ci.yml:315. Stop if executable CI depends on a stale version.
- [ ] After all commits run five probes from scripts/precheck.sh:700-704, Gate 1 and separate perf gate on a healthy idle host. Require success. Compare separate fresh imports with strict-3d and identical inputs. Allow only four default additions documented in sidecars.txt. Commit no import changes. Investigate any loss or altered measurements. Keep production, visual baseline, bind and bake on hold.

- [ ] Test unset and inherited overrides, 4.8 non-Mono, 4.7.2 Mono, valid output with nonzero exit and timeout. Require zero downstream calls on rejection. Automated GPU must reject ATLAS_GODOT_NOFOCUS=0 before launch.
- [ ] Run scripts/run_playtest.sh --verify on both isolated versions from a fresh shell, including walk, run, attack and relaunch. Record build, import and crash outcomes separately. Interactive foreground validation requires a permitted session and remains separate from headless results.

## Appendix — spec review
2026-12-12. Tech, QA and product. Six findings retained, no duplicates. Facts 11/12 on first read. Corrected the Forge capture route, split non-Mono and version failures, added default and exit checks, SDK installation checks, automatic focus protection and relaunch coverage. Falsifier found no further blocker. No diagrams. Scoped review passed. No owner approval implied.
