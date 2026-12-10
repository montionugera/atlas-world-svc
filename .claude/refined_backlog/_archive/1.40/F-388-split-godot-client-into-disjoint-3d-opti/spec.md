---
title: "Split godot-client into disjoint 3D Option B lanes (godot-core, godot-world-audio, godot-char-battle)"
id: F-388
from_idea: I-475
status: refined
---

# I-475: Split `godot-client` into Disjoint 3D Option B Lanes

## Context
User approved Option B for `atlas-world-svc/.claude/team-org.json`: Gina stays Single Release Owner, while `godot-client` (`game-client/**`) splits into 3 zero-overlap lanes so Environment/Audio and Character/Mobs/Battle can execute concurrently without serializing on one `godot-client` lane.

Audy §4 Preflight Audit (`channel-result-3d60d244-b7d9-450c-b7d1-604b20f01af9-revision-0`) issued **GO (PASS WITH NOTES)**, folding in:
- `game-client/assets/vfx/**` wholesale into `godot-char-battle` (since `assets/vfx/zones/` holds combat AOE spell discs).
- `dotnet build game-client/GameClient.csproj --no-restore &&` prepended to `godot-world-audio` and `godot-char-battle` `verify_cmd`.
- Named `godot-world-audio` (not `godot-env-audio`) to avoid `preflight-dispatch-gate.py:92` `LANE_LAYER_PATTERNS["mesh"]` substring trap (`env`).

## Scope (`integrator` Lane Only)
- `.claude/team-org.json` only (1 file).

## Acceptance Criteria
- [ ] `.claude/team-org.json` replaces `godot-client` with 3 disjoint lanes (`godot-core`, `godot-world-audio`, `godot-char-battle`) -> 7 lanes total (`<= 8` `MAX_LANES`).
- [ ] `python3 ~/.claude/skills/wave-team/scripts/validate_org.py validate --repo-root . .claude/team-org.json` exits `0` with `0 overlaps` and zero newly orphaned tracked `game-client/` files (`5,058 / 5,058` covered).
- [ ] `validate_org.py check-diff --org .claude/team-org.json --lane integrator --files .claude/team-org.json` returns `OK`, and cross-lane negative `check-diff` tests fail closed (`RC=2`).
- [ ] `./scripts/precheck.sh --no-install` (Gate 1) passes and `psrw ship --no-deploy` merges cleanly into `release/1.40`.
