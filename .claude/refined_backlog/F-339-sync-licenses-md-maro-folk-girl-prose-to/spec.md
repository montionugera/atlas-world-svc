---
title: "Sync LICENSES.md maro_folk_girl prose to F-338 Asset Studio record"
id: F-339
status: refined
from_idea: I-425
---

# Sync LICENSES.md maro_folk_girl prose to F-338 Asset Studio record

## Problem

The `npc:maro_folk_girl` row in `art-source/LICENSES.md` still cites the superseded Asset Studio asset `01a1bc6e-5925-7f2d-a09d-10398f9abf67` (`reviewed:v1`, `sha256 44d527b7…`). The live manifest pins `01a245f2-49d1-771d-ae39-f445e841651d` (`sha256 ea2829d7…`).

## Why now

F-338 shipped on release/1.38 and updated only the manifest; the provenance ledger must match before promote.

## Sketch

Replace that one table row. Lane `integrator`. No code, manifest, runtime or gate change; no Asset Studio writes.

## Acceptance criteria

- [ ] The row cites asset `01a245f2-49d1-771d-ae39-f445e841651d`, `reviewed:v2`, VRoid FaceMesh player model, `sha256 ea2829d7…`, F-186/F-188/F-234/F-338.
- [ ] `git diff release/1.38..HEAD` for the feature commit touches only `art-source/LICENSES.md` (+1/-1).
- [ ] `validate_org.py check-diff --lane integrator --base release/1.38` reports 1 file in scope.
- [ ] `atelier/asset-forge/validate.mjs` manifest validation exits 0 with 0 FAIL.
- [ ] Gate 1 passes and the feature ships into release/1.38 with `--no-deploy`.
