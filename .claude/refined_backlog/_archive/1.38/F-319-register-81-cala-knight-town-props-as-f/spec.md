---
title: "Register 81 Cala Knight town props as F-174 studio-private pull-only catalog entries"
id: F-319
status: refined
from_idea: I-405
---

# Register 81 Cala Knight town props as F-174 studio-private pull-only catalog entries

Brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-props-28-import.md` (task TASK-ATLASWORLD-PROPS-28-IMPORT).

## Problem

81 Cala Knight town props (Hunyuan3D-2.1, `$0` credits) are published to the private Asset Studio
(`clientId atlas-world`, tag `cala-knight-props-1204`) but the game client cannot resolve them: no
catalog entry points at them, `scripts/studio-pull.mjs` only reads `game-client/assets/manifest.json`
by default, and `art-source/LICENSES.md` has no provenance rows. The repo is PUBLIC and the
Hunyuan3D-2.1 Community License forbids committing the binaries, so they must be pull-only (F-174 Path A).

## Why now

The props passed per-asset SHA-256 and vision checks and are ready for town assembly; town work is blocked
until they resolve into `game-client/studio-cache/<sha256>.glb` on a plain pull.

## Sketch

- Wave A1 (integrator): own `art-source/LICENSES.md` in `.claude/team-org.json`.
- tooling-tests: `studio-pull.mjs` reads `manifest.json` + `catalog-manifest.json` when `--manifest` is absent; `--manifest <path>` keeps single-file behaviour.
- godot-client: 81 `env:<id>` entries in `game-client/assets/catalog-manifest.json` (`license studio-private`, `pull.from asset-studio`, sha256, non-blank label).
- integrator: 81 pull-only rows in `art-source/LICENSES.md`.

## Acceptance criteria

- [ ] `.claude/team-org.json` integrator owns `art-source/LICENSES.md`; `validate_org.py validate` and `check-diff --lane integrator` exit 0.
- [ ] `node scripts/studio-pull.mjs` with no `--manifest` pulls entries from both manifests; `--manifest <path>` reads only that file; covered by `scripts/tests/studio-pull.test.mjs`.
- [ ] `game-client/assets/catalog-manifest.json` has exactly 81 new `env:<id>` entries, zero key collisions with `manifest.json`, each with sha256 matching the Asset Studio pull manifest and a non-blank label.
- [ ] All 81 resolve into gitignored `game-client/studio-cache/`; zero tracked files and zero `.glb` bytes committed.
- [ ] `audit_godot_imports.py --strict-3d` reports 0 FAIL.
- [ ] `art-source/LICENSES.md` has 81 pull-only rows with Asset Studio uuid, tag, provider, license and sha256.
- [ ] Godot 4.7 Forward+ spot-check contact sheet saved under `/Users/pasitnusso/OpenBot/Shared/reviews/atlas-props-81-import/` and passed by an independent visual check.
- [ ] Full Gate 1 (`scripts/precheck.sh`, `ATLAS_SKIP_STUDIO` unset) passes; shipped with `psrw ship --no-deploy`.
