---
title: "World map Phase 2 prep: burn-down-safe tests/test_world_topology_gates.py via synthetic broken-Hearthbloom fixture"
id: F-328
status: refined
from_idea: I-414
---

# World map Phase 2 prep: burn-down-safe tests/test_world_topology_gates.py via synthetic broken-Hearthbloom fixture

Brief: `~/OpenBot/Shared/briefs/atlas-world-map-phase2-testfix-tooling-tests.md` (Audy §4 Preflight PASS WITH NOTES `8241e95d`). Lane `tooling-tests`; owned file: `tests/test_world_topology_gates.py` only.

## Problem

`tests/test_world_topology_gates.py` hard-codes Phase-1 live defects: `len(rows) == 45`, live Hearthbloom RED on WORLD-01..05 under `--no-waivers`, live Frostbound `sea_ship`, `row(led, ...)` lookups into the live ledger, `ok is False` on a live `--no-waivers` run. F-327 (Wave 2A, 45 -> 36 waivers) failed Gate 1 only on these tests; Wave 2C (36 -> 0) would break more.

## Why now

Every Phase 2 burn-down wave is blocked at Gate 1 until the tests stop depending on the live tree staying broken.

## Sketch

- `broken_hearthbloom_studio(tmp_path)`: `studio_with` plus file overrides that write a self-contained broken Hearthbloom step0-3 (fake south ocean, 4 `islands_km`, `glaze-delta-mid` draining S, no top-level lineage hashes), Hearthbloom `travel_links: []`, Verdant / Buried Maw links into Hearthbloom, Frostbound `sea_ship` to Hearthbloom.
- Synthetic ledger rows seeded from the script's pinned `BASELINE_CAPS` for anti-gaming tests, so they never read live rows.
- Live health tests stay strict: `0 <= len(rows) <= 45`, exact cap match per remaining row, no unwaived metric, live waived run `ok`.
- No change under `scripts/**` or `content/**`.

## Acceptance criteria

- [ ] `python3 -m pytest tests/test_world_topology_gates.py -v` passes on release/1.38 (45 waivers).
- [ ] The same test file passes against the F-327 tree (36 waivers).
- [ ] No test reads a live ledger row by key or asserts the live tree fails `--no-waivers`; every RED assertion (WORLD-01..05 codes, `glaze-delta-mid->S`, Verdant/Buried Maw inbound, Frostbound `sea_ship`, `main --no-waivers --region HB == 1`, step0-1 gate failures) runs on `broken_hearthbloom_studio(tmp_path)` with the original assertion strength.
- [ ] `validate_org.py check-diff --lane tooling-tests` passes with 1 file changed.
- [ ] `./scripts/precheck.sh --no-install` (no `PRECHECK_FULL`) exits 0.
