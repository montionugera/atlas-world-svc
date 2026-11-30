---
title: "Gate 1: cross-project quality gates (fix needs a test), warn mode"
id: F-298
status: refined
from_idea: I-382
---

# Gate 1: cross-project quality gates (fix needs a test), warn mode

## Problem

A `fix:` commit can ship with no new or changed test, so the same bug can come back unseen.
joy-companion piloted three central gates (F-203 there); the owner ordered them applied to every project (2026-11-29).

## Sketch

- Copy the four central scripts byte for byte into `scripts/quality-gates/`.
- `scripts/precheck.sh` runs the self-test (blocking) and `qg-bugfix-needs-test.sh` in warn mode against
  `git merge-base HEAD release/<version>`, with `--exempt-file scripts/quality-gates/fix-exempt.txt`, as pre-sections
  that run in every scope (before the selective groups).
- Not wired here: the message-type gate and the log scan (see the report's type-gate candidate line).

## Acceptance criteria

- [ ] A1: `scripts/quality-gates/{qg-bugfix-needs-test,qg-contract-coverage,qg-log-scan,test-quality-gates}.sh` are byte-identical to `~/.claude/scripts/quality-gates/` (`cmp`).
- [ ] A2: `scripts/quality-gates/test-quality-gates.sh` ends with `155 passed, 0 failed` and Gate 1 fails if it fails.
- [ ] A3: Gate 1 runs `qg-bugfix-needs-test.sh` with `QG_MODE=warn`; a `fix:` commit with no test file prints `WARN (1)` and Gate 1 still passes.
- [ ] A4: The same commit with `QG_MODE=block` makes the gate script exit 1 (shown once by hand, not wired).
- [ ] A5: `README.md` names the gate, its warn mode and the exempt file.
