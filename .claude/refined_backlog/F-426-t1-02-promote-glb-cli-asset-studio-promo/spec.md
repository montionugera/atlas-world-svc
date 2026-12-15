---
title: "T1-02 promote-glb CLI: Asset Studio promote and verify-live"
id: F-426
status: refined
from_idea: I-515
---

# T1-02 promote-glb CLI: Asset Studio promote and verify-live

## Problem

Promoting a GLB into Asset Studio and the manifest is manual, so hash, tag and rights can drift.

## Why now

Task T1-02 (brief Rev 3, sha256 prefix e86f9237, preflight PASS) follows T1-01 (F-415).

## Sketch

`scripts/promote-glb.mjs` (CLI plus DI functions) and `scripts/tests/promote-glb.test.mjs`. No other files.

## Acceptance criteria

- [ ] An existing SHA skips upload, sets the keep verdict, runs pinned intake.
- [ ] A verdict 403, rights downgrade or record drift exits 1 with no manifest write.
- [ ] Bad rights, licence, slot or dest-name is rejected before any mutation.
- [ ] `--dry-run` sends no POST/PUT and writes nothing.
- [ ] `--verify-live` exits 0 only on HTTP 200 and exact SHA-256 match.
- [ ] A failing drift gate in the real `intake()` leaves the manifest byte-identical.
