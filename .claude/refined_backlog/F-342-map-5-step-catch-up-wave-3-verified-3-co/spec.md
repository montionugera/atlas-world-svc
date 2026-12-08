---
title: "map 5-step catch-up wave 3: verified 3-continent step5 art, Maro Bell v3"
id: F-342
status: refined
from_idea: I-429
---

# map 5-step catch-up wave 3: verified 3-continent step5 art, Maro Bell v3

Canonical brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-5step-paint-content-docs.md` (lane `content-docs`; owns `content/**`, `docs/**`, plus `.gitattributes` for the LFS rule; zero edits under `server-rs/**`, `contracts/**`, `client/**`, `game-client/**`, `scripts/**`).

## Problem

After F-341 regenerated Step 0-4 content, the three committed Dec 3 Step 5 plates (Hearthbloom, Verdant, Clockwork Steppe) are `STEP5_STALE`, and Hearthbloom's plate predates the Maro Bell v3 citadel.

## Why now

The three ChatGPT Web painterly underlays ($0 API) and every Step 0-1 / Step 5 QA verdict are done and on disk; only the commit and ship remain.

## Sketch

- Copy the 3 verified underlays into `content/studio/maps/step5/` and the 12 verdict JSONs into `content/studio/maps/qa-verdicts/`; drop the 2 legacy 1D seam-strip underlays.
- Re-render layout blueprints and deterministic plates/canvas/manifest with `step5_map_art_renderer.py`; refresh `index.json`.
- Track the two >5 MiB stitched PNGs with Git LFS in `.gitattributes`.

## Acceptance criteria

- [ ] Rendered plate SHAs match the verified ones (hearthbloom `f9d99ca7…`, verdant `1fe2355a…`, clockwork `e33e613b…`, canvas `4c353153…`).
- [ ] `step5_qa_gate.py --check-step5-freshness --strict` reports `step5_stale: 0`; `step5_qa_gate.py` and `--check-blueprints` exit 0.
- [ ] `world_topology_gates.py --no-waivers` reports 0 violations; topology and step5 pytest suites pass.
- [ ] `hearthbloom-vector-map` and `atlas-gamedb-evidence-coverage` node tests pass.
- [ ] `lint_file_size.py --binary-guard` passes with the two stitched PNGs committed as LFS pointers.
- [ ] Gate 1 passes and `psrw ship --no-deploy` merges into `release/1.38`.
