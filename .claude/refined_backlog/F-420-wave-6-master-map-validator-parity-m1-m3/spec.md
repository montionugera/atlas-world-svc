---
title: "Wave 6 Master Map Validator Parity M1-M3 L1"
id: F-420
from_idea: I-509
status: refined
---

# I-509 — Wave 6 Master Map Validator Parity (`M1–M3`, `L1`)

## Problem
Alle §4 Result Audit (`566aafd0`) and Zoni's live Wave 5 draft cross-check identified 4 concrete false-fail parity gaps (`M1–M3`, `L1`) in `scripts/master_map/validate_master_map.py` that would falsely reject valid Continent 01 Wave 5/6 master maps before Pass 2 pins `validate_master_map.py` SHA-256 in `contracts/bundle-sha256.json`.

## Why now
Zoni is actively executing Wave 6A (`atlas-map-forge`) and Pass 2 (`bundle-sha256.json`) must pin the parity-clean validator SHA once rather than twice.

## Sketch
Single-lane `tooling-tests` patch in `scripts/master_map/validate_master_map.py` + `tests/test_validate_master_map.py` following Alle §4 Preflight (`Audy-Preflight: PASS f44201ad`) guardrails `G1–G4` (`/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-svc-w6-validator-parity.md`).

## Acceptance criteria
- [ ] **G3 / M1 (`MM-RD02`, `MM-RD04`):** `endpoint_pos` includes `portal_by_id` positions (`_is_point2(p.get("pos"))`); unknown ids and `>0.25m` portal offsets still fail closed; Wave 5 draft `MM-RD02` errors drop `6->0`.
- [ ] **G1 / M2 (`MM-L02`):** `exempt_river_segs` from `rv["river_through"]` for `rt["zone_id"] == zid` (`range(fi, ti)`) applies ONLY to `ekind in ("wall", "open")` in `MM-L02`; `MM-G05` and `shore` edges remain strict; Wave 5 draft `MM-L02` errors drop `1->0`.
- [ ] **G4 / M3 (`MM-G03`):** `kind == "instance"` gates at `math.hypot(dx, dy) <= EPS` are exempted from anchor-coincidence/bearing checks while still validating compass tag and keeping non-instance/displaced gates fail-closed; Wave 5 draft `MM-G03` errors drop `12->0`.
- [ ] **G2 / L1 (`MM-S01`):** Bidirectional `edge_contracts` check when `--topology` is given (`b.get("neighbour_continent") == topo_contracts.get(sec)`); Wave 5 draft `MM-S01` border errors drop `5->3`.
- [ ] `pytest tests/test_validate_master_map.py -q -p no:cacheprovider` and `./scripts/precheck.sh` (Gate 1) pass cleanly with `HOLD #428` intact (strictly 2 `tooling-tests` files).
