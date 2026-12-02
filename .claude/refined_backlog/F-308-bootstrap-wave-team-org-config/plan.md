# F-308 Plan: Bootstrap wave-team org config

1. Create `.claude/team-org.json` in the `F-308` worktree with 5 disjoint MECE lanes, 1 integrator, 2 falsifiers, and `known_traps` (`<= 120` lines).
2. Add `.claude/state/wave-ledger.json` to `.gitignore`.
3. Add a concise 2-line `wave-team` pointer section to `CLAUDE.md`.
4. Verify with `python3 ~/.claude/skills/wave-team/scripts/validate_org.py validate .claude/team-org.json`, `wc -l .claude/team-org.json`, and `./scripts/fastcheck.sh`.
5. Commit changes on `feat/F-308` and ship into `release/1.37` via `psrw ship --no-deploy` (do not promote or deploy).
