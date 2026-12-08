---
title: "art-forge: sandbox env-graph test out dir + deterministic magick PNGs"
id: F-380
status: refined
from_idea: I-467
---

# art-forge: sandbox env-graph test out dir + deterministic magick PNGs

## Problem

`atelier/art-forge/tests/env-graph.test.mjs` sandboxes `ART_FORGE_RUNS_DIR` but not the out dir, so every Gate 1 run's dry-run `generateEnv({ brief: "A1-ART-02" })` rewrites `atelier/art-forge/out/control/{depth,segment}/A1-ART-02-*.png` in the worktree. ImageMagick also stamps fresh `tIME` and `tEXt date:*` chunks into every PNG, so the same render is never byte-identical. Together they keep shipped worktrees dirty and feed the recurring `psrw gc` / `host-disk-autofix` S5 block (brief TASK-PATTY-ART-FORGE-SANDBOX-PNG-DETERMINISM, team_tasks #276).

## Why now

11x recurring S5 block; root cause confirmed by the Audy falsifier audit.

## Sketch

- `loadForge` (`generate/charsheet.mjs`) reads `ART_FORGE_OUT_DIR` (non-empty, trimmed) and falls back to `<forgeDir>/out`.
- All four `magick` calls (`blockin.mjs` depth/segment/colour, `env.mjs` grained anchor) pass `-define png:exclude-chunk=date,time`.
- `env-graph.test.mjs` sets `ART_FORGE_OUT_DIR` to a tmp dir before `loadForge`, removes it at the end, and asserts the repo `out/` control PNGs were not created or changed.
- `blockin.test.mjs` adds a determinism regression test.

Scope: `atelier/art-forge/**` only, max 5 files.

## Acceptance criteria

- [ ] With `ART_FORGE_OUT_DIR` set, `loadForge().outDir` equals it; unset or blank falls back to `atelier/art-forge/out`.
- [ ] `node --test atelier/art-forge/tests/*.test.mjs` passes and leaves `atelier/art-forge/out/control/{depth,segment}/A1-ART-02-*.png` unchanged (existence, bytes and mtime), asserted inside `env-graph.test.mjs`.
- [ ] Rendering the same depth, segment and colour PNG twice yields identical SHA-256, and the PNGs contain no `tIME` chunk and no `date:` text.
- [ ] Diff touches only `atelier/art-forge/**` and backlog/catalog files.
