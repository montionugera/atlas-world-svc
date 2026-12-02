---
title: "Bootstrap wave-team org config"
id: F-308
from_idea: I-392
status: refined
---

# F-308: Bootstrap wave-team org config

## Problem
`atlas-world-svc` spans five distinct domains (Rust server, TypeScript contracts/web client, Godot 4.7 3D client, content/schemas/docs, and scripts/tools/atelier/tests) plus shared root entrypoints. Multi-domain waves need a machine-validated `.claude/team-org.json` defining MECE file ownership, integrator boundaries, and independent falsifier VETO gates.

## Scope
- Create `.claude/team-org.json` (`<= 120` lines, `version: 1`, `repo: "atlas-world-svc"`, `archetype: "game-3d"`, `bypass_threshold: {"max_lines": 250, "max_files": 3}`, `orchestrator: {"role": "chief_of_staff", "edits_code": false}`).
- Define 5 strictly disjoint MECE lanes (`server-rs`, `contracts-web`, `godot-client`, `content-docs`, `tooling-tests`), 1 `integrator`, 2 `falsifiers` (`code-falsifier`, `visual-qa`), and concise `known_traps`.
- Add `.claude/state/wave-ledger.json` to `.gitignore`.
- Add a concise 2-line `wave-team` pointer section to `CLAUDE.md` without duplicating role prose into `.claude/agents/*.md`.

## Acceptance criteria
- [ ] `.claude/team-org.json` exists, is `<= 120` lines, and passes `python3 ~/.claude/skills/wave-team/scripts/validate_org.py validate .claude/team-org.json` with exit code `0` and `0 overlaps`.
- [ ] `.gitignore` explicitly ignores `.claude/state/wave-ledger.json`.
- [ ] `CLAUDE.md` includes a concise 2-line `wave-team` pointer section.
- [ ] Lane `verify_cmd` entries are valid on a clean checkout and `./scripts/fastcheck.sh` + `psrw ship --no-deploy` (Gate 1) pass 100% into `release/1.37` without promoting or deploying.
