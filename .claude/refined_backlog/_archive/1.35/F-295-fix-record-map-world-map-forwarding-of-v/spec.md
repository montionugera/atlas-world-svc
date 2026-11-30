---
title: "Fix record_map.world_map forwarding of vector_map so Hearthbloom Vector Map renders live on :8788"
id: F-295
from_idea: I-379
status: refined
---

# Fix record_map.world_map vector_map forwarding

## Problem
`record_map.world_map()` copied an explicit allowlist of view fields and dropped `vector_map`, preventing the Hearthbloom True-Metric Vector Map (`📐 Vector Map (km)`) from rendering on live `:8788`.

## Context
Caught during live Chrome 4-way visual proof verification for F-294 (`Maro Bell -> Kilnwatch Bastion` pilot route).

## Proposed Approach
Forward `"vector_map": v.get("vector_map")` in `scripts/atlas_world_web/record_map.py` and add an API assertion in `scripts/tests/atlas-web-record-map.test.mjs`.

## Acceptance criteria
- [ ] `records.build_map('world', 'world-history-cradle-of-embers')` includes `vector_map` on the `hearthbloom` view.
- [ ] Live `:8788` serves `hearthbloom.vector_map` and displays `[data-wa-vector-toggle]` + `[data-wa-vector-svg]` in Chrome.
- [ ] `atlas-web-record-map.test.mjs` and Gate 1 (`psrw ship --no-deploy`) PASS.
