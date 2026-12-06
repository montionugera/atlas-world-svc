# Contract-First 6-Stage Map Plan — `<continent-id>`

Copy this file per continent or wave. Every stage ends at a binary gate. A failing gate is fixed in its own stage; never hand-fix it in a later one. Up to the Stage 3 owner sign-off the spend is **$0**.

Pipeline commands and per-step checks: [`docs/map-pipeline-checklist.md`](../../../docs/map-pipeline-checklist.md).

---

## Stage 0 — World Lock & Town Tier / Density Budget

Source of truth: `content/studio/world-topology.json` (L0) and `content/studio/continents/<cid>.json`.

| Tier | 3D footprint | 2D icon radius (`r_2d`, 100 px/km; L0 dynamic frames like `1536×1229`) | Nearest sibling clearance |
|---|---|---|---|
| `capital` | 160–200 m | ≤ 60 px | ≥ 0.85 km |
| `major` | 90–120 m | ≤ 40 px | ≥ 0.55 km |
| `village` / `camp` | 40–70 m | ≤ 25 px | ≥ 0.55 km |

Fill in one row per town on the continent:

| town_id | name | map_tier | district_id | nearest sibling (km / px) |
|---|---|---|---|---|
| | | | | |

Gate: every town has a tier and its nearest sibling meets the tier clearance.

## Stage 1 — 3D↔2D Town Contract Card

`world-topology.json` `town_locks[]` is the only contract shared by the 3D town lane and the 2D continent map lane. Neither lane redefines it locally.

| Field | Meaning |
|---|---|
| `placement` | `lakeside_cliff`, `lakeside_peninsula`, `riverside`, `coastal`, `inland` |
| `map_tier` | `capital`, `major`, `village`, `camp` (Stage 0 table) |
| `water_wrap_dirs` | 8-way bearings where water must surround the town |
| `dry_dirs` | 8-way bearings that must stay dry land (disjoint from `water_wrap_dirs`) |
| `shore_dirs` | approach side(s) of the shore |
| gate dirs | derived from the 3D plan; Step 0–3 reports `terrain_safe_gate_dirs` |
| `town_3d_plan` | repo-relative path to the 3D town plan JSON |
| `status` | `pending_phase4` → `locked_phase4` once the 3D plan and bearings are bound |

Gate: the schema validates (`content/studio/schemas/world-topology.schema.json`), and the WORLD-06 lock checks pass.

## Stage 2 — Step 0–3 Generation + Blind Step 0–1 Falsifier

```bash
python3 scripts/continent_step0_3_pipeline.py --continent <cid>
python3 scripts/world_topology_gates.py --region <cid> --no-waivers                 # WORLD-01..06: 0 violations
python3 scripts/step5_qa_gate.py --check-step0-1 <cid> --qa-dir <review-dir>        # 3-panel compare + blind falsifier
```

Gate: 0 WORLD violations, `world_crop_iou >= 0.90`, and a blind falsifier verdict on the compare panel.

## Stage 3 — Step 4 Vector + Mandatory Early Parity Gate

```bash
python3 scripts/step4_road_pipeline.py --continent <cid>
python3 scripts/export_step4_vector_viewer.py --continent <cid> --out-html <review-dir>/step4-vector-viewer-<cid>.html
python3 scripts/step5_qa_gate.py --check-early-parity --continent <cid> --out-dir <review-dir>   # EV-1..3, exit 0
python3 scripts/compile_world_maps.py && python3 scripts/compile_world_maps.py --emit-spatial-bundle
python3 scripts/build_catalog_db.py
```

- EV-1: the Step 4 shoreline matches `water_wrap_dirs` / `dry_dirs` (or the bearings derived from the 3D plan).
- EV-2: gates and tier footprint fit the 2D icon budget.
- EV-3: no sibling node is buried inside a capital's clearance.
- Step 4 JSON: town not `in_water`, `lake_crossing_routes == []`, `unbridged_water_routes == []`, `max_grade_pct <= 25.0`.

Gate: EV-1..3 exit 0, the `_early_parity_<cid>.png` card is reviewed, and the **owner signs off in the infinite-zoom Step 4 SVG Vector Viewer**. No paid spend before this sign-off.

## Stage 4 — Step 5 Painterly Art + Automated Underlay Drift

- Paint in ChatGPT Web ($0), using a feathered local patch over the Stage 3 underlay.
- `python3 scripts/step5_qa_gate.py --check-underlay-drift --continent <cid> --underlay <painted.png>` (EV-4): drift ≤ 6 px with calibrated IoU.

Gate: EV-4 passes on the exact canvas that ships.

## Stage 5 — Independent Visual QA + Ship

- Independent Audy visual QA plus a blind falsifier, run fresh and unprimed against the canvas sha256.
- `verify-task-done-gate.py --check-visual-manifest`
- `python3 scripts/step5_qa_gate.py` exits 0, then `psrw ship`.

Gate: every check above passes on the same sha256. Only then do review links go out.
