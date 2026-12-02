---
title: "Fix visual-qa falsifier gate_cmd in team-org.json"
id: F-309
from_idea: I-393
status: refined
---

# F-309: Fix visual-qa falsifier gate_cmd in team-org.json

## Goal
Replace the `visual-qa` falsifier's schema-linter `gate_cmd` in `.claude/team-org.json` with the repo's real 3D/visual verification gate (`./scripts/godot-verify.sh ATLAS_VERIFY_PIPELINE_CHAR '^\[PipelineCharVerify\] VERDICT PASS$'`).

## Acceptance criteria
- [ ] `.claude/team-org.json` `visual-qa` falsifier uses `./scripts/godot-verify.sh ATLAS_VERIFY_PIPELINE_CHAR '^\[PipelineCharVerify\] VERDICT PASS$'`.
- [ ] `python3 ~/.claude/skills/wave-team/scripts/validate_org.py validate .claude/team-org.json` exits `0` (`<= 120` lines, `0 overlaps`).
- [ ] `psrw ship --no-deploy` (Gate 1) passes into `release/1.37` without promoting or deploying.
