---
title: "Playtest movement stream flag and moving melee cooldown gate (#717)"
id: F-444
status: refined
from_idea: I-533
---

# Playtest movement stream flag and moving melee cooldown gate (#717)

## Problem

Two F-440 follow-ups (`docs/superpowers/ideas.md:98-99`):
1. `PlaytestSandboxRoot` sends movement every frame without `stream: true`, so above 60 fps the server's 60 packets/s cap drops input.
2. An attack pressed while moving starts an upper-body swing even inside the server's 0.80 s cooldown (`ServerAttackCooldownSec`), showing more swings than hits.

## Why now

Owner brief `TASK-GINA-IMP-W51-GAME-WORLD-01-PLAYTEST-INPUT` (#717).

## Sketch

Pass `stream: true` on continuous movement input; gate moving melee swings on `ServerAttackCooldownSec` in `VerticalSliceRoot.cs` and `PlaytestSandboxRoot.cs`.

Out of scope: `PlaytestSandboxVerify.cs`, `scripts/run_playtest.sh`, `scripts/studio-pull.mjs`, `tools/town_pipeline_v3/`, `scripts/verify-post-promote-parity.mjs`, ship/promote.

## Acceptance criteria

- [ ] `PlaytestSandboxRoot.cs` passes `stream: true` on continuous movement `SendInput` calls.
- [ ] A moving melee swing is rejected inside `< 0.80s` and accepted at `>= 0.80s`; the standing combo chain is unchanged.
- [ ] Focused tests cover >60 fps stream throttling and the moving-swing gate.
- [ ] `dotnet build game-client/GameClient.csproj` has 0 errors and the relevant suites pass.
