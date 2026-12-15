---
title: "Add S4 seed-denylist.sha256 check to scripts/promote-glb.mjs (#590)"
id: F-431
from_idea: I-520
status: refined
---

# I-520 — Add S4 `seed-denylist.sha256` check to `scripts/promote-glb.mjs` (#590)

## Problem
Per Spec v1.1 §4.2 S4 (`SPEC-ATLAS-VELOCITY-REDESIGN-2026-12-15.md` line 387), weekly blind seeded defects have their SHA-256 recorded in `/Users/pasitnusso/OpenBot/Agents/agent-8e260a41-83f4-40ff-bedd-b6565fb448da/seed-denylist.sha256`. Currently `scripts/promote-glb.mjs` does not check this denylist before upload/promotion, so a missed seeded defect could be promoted by hand.

## Why now
Final remaining item of `#590` (`TASK-MILO-VEL-CHARFORGE`). Both blockers (`#596` `TASK-PATTY-VEL-OWNER-BOARD` which created `seed-denylist.sha256`, and `#583` `TASK-GINA-W6C-MASTER-MAP-HARDENING`) are now `done`, and Owner gave explicit go-ahead.

## Rough shape
1. In `scripts/promote-glb.mjs`, before any upload or manifest write, check the artifact's SHA-256 against the denylist file (default `/Users/pasitnusso/OpenBot/Agents/agent-8e260a41-83f4-40ff-bedd-b6565fb448da/seed-denylist.sha256`, overridable via `ATLAS_SEED_DENYLIST` env var for tests).
2. Fail closed (non-zero exit, clear error message, zero upload / zero manifest edit) if:
   - The denylist file is missing or unreadable.
   - The artifact's lowercase SHA-256 appears in the denylist (ignoring blank lines and `#` comments, case-insensitive hex match).
3. An existing empty denylist file passes cleanly.
4. Add focused unit/CLI tests covering: empty denylist PASS, non-matching denylist PASS, matching SHA-256 FAIL (before upload), missing denylist file FAIL, and malformed/comment/whitespace lines.

## Acceptance criteria
- [ ] `scripts/promote-glb.mjs` refuses (non-zero exit, zero upload/manifest change) any artifact whose SHA-256 is listed in `seed-denylist.sha256`.
- [ ] Missing or unreadable `seed-denylist.sha256` fails closed with non-zero exit before upload.
- [ ] Existing empty `seed-denylist.sha256` (including the real private file at `/Users/pasitnusso/OpenBot/Agents/agent-8e260a41-83f4-40ff-bedd-b6565fb448da/seed-denylist.sha256`) passes cleanly.
- [ ] Automated tests cover all 4 cases (empty, non-match, match deny, missing file fail-closed) and pass alongside `scripts/precheck.sh`.
