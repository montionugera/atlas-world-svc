---
title: "IMP-2026-W49-game_world-03 prop PBR audit gate + runtime calibrator"
id: F-322
status: refined
from_idea: I-408
---

# IMP-2026-W49-game_world-03 prop PBR audit gate + runtime calibrator

## Problem

Prop `.glb` materials reach `game-client/` without an automated PBR check: `audit_godot_imports.py` (`.agents/skills/godot-asset-integration/scripts/`) audits `.import` presets, GLB byte budgets and texture dimensions, but not prop material values, and nothing in the Godot runtime calibrates them. The wave-team org (`.claude/team-org.json`) also leaves `.agents/skills/godot-asset-integration/scripts/**` unowned, so no lane may edit the audit script or its test.

## Why now

TASK-GAME-IMP-W49-03-PROP-PBR-GATE (team_tasks #90). The work runs as three sequential waves in one claimed worktree: A1 `integrator` (org ownership), A2 `tooling-tests` (audit gate + tests), B `godot-client` (runtime calibrator).

## Sketch

- Wave A1: add `.agents/skills/godot-asset-integration/scripts/**` to the `tooling-tests` lane's `owns` in `.claude/team-org.json`.
- Wave A2: extend `audit_godot_imports.py` with a prop PBR audit and cover it in `test_audit_godot_imports.py`.
- Wave B: a `game-client/` runtime calibrator that applies the audited PBR rules to props.

## Acceptance criteria

- [ ] `.claude/team-org.json` lists `.agents/skills/godot-asset-integration/scripts/**` in the `tooling-tests` lane `owns`, and `validate_org.py validate --org .claude/team-org.json` reports 0 overlaps.
- [ ] `audit_godot_imports.py` flags a prop whose PBR material values break the audit rule, and `python3 -m pytest .agents/skills/godot-asset-integration/scripts -q` passes with a test for the pass and fail cases.
- [ ] The `game-client/` runtime calibrator applies the audited rule to props, verified by a Godot probe run through `godot-bg`.
- [ ] `./scripts/precheck.sh --no-install` passes on the feature branch.
