---
title: "Gate 1: run godot PBR audit pytest fail-closed in godot_import_audit (F-322 follow-up)"
id: F-324
status: refined
from_idea: I-410
---

# Gate 1: run godot PBR audit pytest fail-closed in godot_import_audit (F-322 follow-up)

## Problem

F-322 added `tests/test_audit_godot_imports_pbr.py`, but `godot_import_audit()` in `scripts/precheck.sh` does not run it.

## Why now

Audy §4 note 2 on F-322 (team_tasks #104, TASK-ATLASWORLD-F322-PRECHECK-PBR-TEST).

## Sketch

Add the pytest step between the unit tests and the `--strict-3d` audit, fail-closed. Lane `tooling-tests`;
only `scripts/precheck.sh` and `scripts/tests/precheck-godot-import-audit.test.mjs`.
Brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-f322-precheck-pbr-test.md`.

## Acceptance criteria

- [ ] `godot_import_audit()` runs `test_audit_godot_imports.py`, the PBR pytest, then `audit_godot_imports.py --strict-3d`, in order, exit 0 when all pass.
- [ ] A failure in any step, or a missing PBR test file, exits non-zero and skips later steps.
- [ ] `--print-docs-fastpath-selector` returns `FULL` for the PBR test and the audit script.
