---
title: "Godot Forward+ runtime perf probe (RuntimePerfVerify, wave 1 godot-client lane)"
id: F-353
status: refined
from_idea: I-440
---

# Godot Forward+ runtime perf probe (RuntimePerfVerify, wave 1 godot-client lane)

Source brief: `~/OpenBot/Shared/briefs/atlas-world-godot-runtime-perf-gate-wave1.md`
(TASK-ATLASWORLD-GODOT-RUNTIME-PERF-GATE Wave 1; Audy §4 preflight PASS WITH NOTES, msg 846654fc).

## Problem

The Godot client has no runtime perf gate: nothing measures FPS, p95 frame time, draw calls,
VRAM or scene load time on the real Forward+ GPU path, so regressions in the Layer 4 Maro Bell
v3 slice ship unseen (game-world-report.md P0 #1).

## Why now

User-approved ROI wave #1 (2026-12-07). Wave 2 (runner + report gate + unit tests) builds on it.

## Sketch

- `game-client/src/World/RuntimePerfVerify.cs`: env-gated probe. Disables VSync, unlocks FPS,
  enables viewport render-time measurement, loads `ATLAS_PERF_SCENE`
  (default `res://scenes/towns/maro_bell_v3_slice_finish.tscn`), freezes scene cameras/process,
  orbits its own Camera3D over 4 viewpoints, samples warmup + N frames, aggregates sorted-array
  percentiles, writes JSON to `ATLAS_PERF_REPORT_PATH`
  (default `<repo>/.claude/state/runtime-perf-report.json`), prints METRICS + VERDICT, quits 0/1.
- `game-client/src/VerticalSliceRoot.cs`: `ATLAS_VERIFY_RUNTIME_PERF=1` check before catalog/entity
  init; disables the root, attaches the probe to the tree root, frees itself.
- Budgets (env-overridable): p95 16.6 ms, draw calls 600, load 3000 ms, VRAM 1536 MB.
  `ATLAS_PERF_REQUIRE_GPU=1` (default) fails on headless / zero draw calls / zero VRAM.
- Out of scope: project.godot, GameClient.csproj, Town* files (F-315/F-317), anything outside game-client/.

## Acceptance criteria

- [ ] `dotnet build game-client/GameClient.csproj` exits 0.
- [ ] godot-bg (no --headless) with `ATLAS_VERIFY_RUNTIME_PERF=1 ATLAS_PERF_REQUIRE_GPU=1` prints METRICS
      and a VERDICT line, writes a valid JSON report with gpu_active true, draw_calls_max > 0,
      vram_mb_max > 0; real numbers reported honestly, budgets not weakened.
- [ ] `ATLAS_PERF_MAX_DRAW_CALLS=1` exits non-zero with `VERDICT FAIL`.
- [ ] `ATLAS_PERF_SAMPLE_FRAMES=abc` and `=5` exit non-zero with `invalid_env`.
- [ ] `--headless` + `ATLAS_PERF_REQUIRE_GPU=1` exits non-zero (dummy renderer).
- [ ] `--headless` + `ATLAS_PERF_REQUIRE_GPU=0` reports `gpu_active: false`.
- [ ] Any exception in _Ready/_Process prints `VERDICT FAIL: exception` and exits 1.
- [ ] `validate_org.py check-diff --lane godot-client --base release/1.38` exits 0; Gate 1 precheck passes.
