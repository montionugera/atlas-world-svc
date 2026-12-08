---
title: "Promote audit_town_plan.py with EV-1B inbound waterway parity gate"
id: F-345
status: refined
from_idea: I-432
---

# Promote audit_town_plan.py with EV-1B inbound waterway parity gate

## Problem

The town-plan pre-build QA gate (`audit_town_plan.py`) lives only in the shared review folder
(`OpenBot/Shared/reviews/town-contract-pilot/`), so no checkout or CI can run it, and nothing tests it.
Its EV-1B check (inbound waterways must be backed by Step 4 hydrology) is what stops town plans
from inventing creeks that the world map does not have.

## Why now

Wave 1A of the town-contract pilot (`TASK-ATLASWORLD-EV1B-AUDIT-GATE`, Audy §4 preflight PASS)
needs the gate in-repo before the Cinnamon Mill Creek Step 4/5 content waves build on it.

## Sketch

Copy the hardened script (SHA-256 `fab3155705a8…`) to `scripts/audit_town_plan.py` unchanged in
behaviour, and add `tests/test_audit_town_plan.py` with self-contained synthetic fixtures plus the
repo's Hearthbloom Step 4 JSON. Lane `tooling-tests` only; no generator, content or doc edits.

## Acceptance criteria

- [ ] `scripts/audit_town_plan.py` exists, is executable, keeps `CELL = 0.3` and a 2-cell clear radius (>= 1.2 m)
- [ ] `--selftest` on the Tava Fair v2 plan + Hearthbloom Step 4 prints `OK (8/8 mutations caught)` with `P1=0 P2=1`, exit 0
- [ ] EV-1B flags unbacked open inbound creeks and reversed closed culverts as `P1 UNBACKED_INBOUND_WATERWAY`, skips lake outlets, rejects a wrong `step4_hydrology_id` or a > 45° bearing mismatch
- [ ] A satisfied `step4_hydrology_request` gives `P2 STALE_HYDROLOGY_REQUEST`; an unsatisfied one gives `P2 STEP4_HYDROLOGY_REQUEST`
- [ ] `python3 -m pytest tests/test_audit_town_plan.py` passes with no dependency on paths outside the repo
- [ ] `validate_org.py check-diff --lane tooling-tests` and `./scripts/precheck.sh --no-install` exit 0
