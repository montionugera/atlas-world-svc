---
title: "Wave 6B Pass 1 MM-G02 Shared-Border vs Corridor Fan-In Contract"
id: F-421
from_idea: I-510
status: refined
---

# I-510 — Wave 6B Pass 1: `MM-G02` Shared-Border vs Corridor/Fan-In Contract

## Problem
After `F-420`, `validate_master_map.py` `MM-G02` still applies strict 1-to-1 shared-border reciprocity/heading/width/height checks to all 149 non-shared corridor/fan-in gates in Continent 01 Wave 6A (`continent-01-hearthbloom-basin.wave6.draft.json`, SHA-256 `589f4141...`), producing 258 false failures.

## Why now
Must lock `validate_master_map.py` (`tooling-tests`) BEFORE Wave 6B Pass 2 pins its SHA-256 in `contracts/bundle-sha256.json` and syncs `world-topology.json` / Game-DB.

## Sketch
Single-lane `tooling-tests` patch in `scripts/master_map/validate_master_map.py` + `tests/test_validate_master_map.py` per Alle-approved brief `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-svc-w6b-pass1-mm-g02.md` (`Audy-Preflight: PASS 724b127a`, guardrails `G1–G4`).

## Acceptance criteria
- [ ] **G1:** `_zones_share_edge` uses declared `edges` (`kind == "shared"` and `shared_with == target`) symmetrically with string/membership/non-self guards.
- [ ] **G2:** Corridor/fan-in gates validate attached `road_id`, gate-vs-road width within `0.10 + 1e-6`, and reciprocal corridor gate-to-gate width within `1e-4`.
- [ ] **G3 & G4:** `_is_num` fail-closed guards (no crashes on malformed types), self-pair & unknown `pair_kind` fail-closed, full breakdown counts in `MM-G02` details.
- [ ] `pytest tests/test_validate_master_map.py -q -p no:cacheprovider`, live Wave 6A.2 draft cross-check (`MM-G02 PASS`: `shared_border_gates=4`, `corridor_fanin_gates=149`), and `./scripts/precheck.sh` (Gate 1) pass cleanly with `HOLD #428` intact.
