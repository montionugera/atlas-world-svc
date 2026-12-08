---
title: "Context diet: move 3D env M1-M7 rules out of CLAUDE.md"
id: F-318
status: refined
from_idea: I-403
---

# Context diet: move 3D env M1-M7 rules out of CLAUDE.md

## Problem

`CLAUDE.md` is 17,436 B; ~half is the 3D Environment M1-M7 / Studio CoS section (L83-123), loaded into every session even for Rust/TS work. It also carries obsolete model wording (`never fable`, x-high, Neon-only).

## Why now

Context Diet Wave 2 (brief `atlas-world-context-diet-wave2.md`, Fahsai #874 PASS WITH NOTES).

## Sketch

Move L83-123 into `.claude/rules/3d-env-town.md` with `paths:` frontmatter (`game-client/**`, `tools/**`, `atelier/**`, `content/studio/**`); leave a 2-3 line plain-text pointer table in `CLAUDE.md` (no `@` imports); update model wording to the 2026-12-04 Claude-First policy.

## Acceptance criteria

- [ ] `wc -c CLAUDE.md` <= 9000
- [ ] `grep -c "^@" CLAUDE.md` == 0
- [ ] `grep -i "never.*fable"` and `grep -i "x[h]igh"` return 0 matches on both `CLAUDE.md` and `.claude/rules/3d-env-town.md`
- [ ] `CLAUDE.md` contains the plain-text string `3d-env-town.md`
- [ ] Feature diff touches only `CLAUDE.md` and `.claude/rules/3d-env-town.md`
- [ ] `psrw ship --no-deploy` Gate 1 PASS
