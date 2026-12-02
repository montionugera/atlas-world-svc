---
title: "Game DB hard evidence refs on every path"
id: F-314
status: refined
from_idea: I-399
---

# Game DB hard evidence refs on every path

Brief: `~/OpenBot/Shared/briefs/atlas-world-gamedb-hard-evidence-refs.md` (Track 2). Builds on F-312 (maps index auto-sync) and F-313 (Map-First Atlas UX).

## Problem

The Game DB (`atlas-world.joymify.local.com`) shows records and maps with no proof of where they came from. 1,043 catalog rows across 18 kinds (bestiary, canon, card, concept_art, decision, dungeon, item, job, legacy_continent, map, mob, place, quest, race, skill, spine_node, story, zone) have an empty `source_file`. World Map views, vector routes/districts/nodes, the Town Map Visualizer and the Map Directory name no source file, hash or check. A reader cannot tell a verified record from a stale or invented one.

## Why now

F-312 made the map pipelines write a hashed index (`content/studio/maps/index.json`), so map hashes already exist to check against. The 1.37 promote review (Fahsai) also asked for the missing `shattered-halo` pin on `world-overview`.

## Sketch

- `scripts/atlas_world_web/evidence.py`: one helper. `sha256` cached by `(path, mtime_ns, size)`; `commit_sha` from `ATLAS_BUILD_SHA` / `ATLAS_COMMIT` / `git rev-parse --short HEAD`; `block()` builds the `evidence` dict and derives its status: `verified` = canonical file present and every verification ref resolves on disk with a derived verdict PASS; `authored_unverified` = file present, a check not passing; `missing` = file absent.
- Verdicts are derived, never constant strings: catalog records PASS when the hash in `evidence_files` (index time) equals the live hash; map views PASS when every artifact hash equals the hash `maps/index.json` declares (`files`); towns PASS when the baked file's `plan_sha` matches the plan.
- `catalog_index.py`: every indexer writes a repo-relative POSIX `source_file` (single-file tables a literal path, per-file tables a `source_file` column filled by `build_catalog_db.py`); new table `evidence_files(path PRIMARY KEY, sha256, size_bytes, mtime_ns)` filled once per build; the build fails on an empty, absolute, `build/` or missing source path.
- `/api/record` → `evidence`; world atlas payload → `evidenceRegistry` (keyed by path) + `evidence` on all 22 views + `evidenceRef {path, recordId, layer}` on every vector route/district/node/transport; `/api/town-maps[/<id>]` → `evidence`; new `/api/evidence-index` (registry + `kind:id → path` for every record) feeds the Map Directory badges.
- UI: one `renderEvidenceBlock` (pill + `<details>`), HUD `Ref` pill + `#waEvidencePopover`, inspector `<details>`, town sidebar + inspector `<details>`, record page `#recordEvidence` + jump chip, Map Directory badge. F-313 polish: LOD hints `(≥1.4×)`/`(≥2.4×)` and Hearthbloom drop-shadow clip. `shattered-halo` pin on `world-overview`.
- Gate: `scripts/tests/atlas-gamedb-evidence-coverage.test.mjs` (in `precheck.sh`) hashes every path with `crypto.createHash` and has a negative mutation test; `atlas_records_probe.mjs` checks the rendered drawers against the payload hash; `check_atlas_web_image.py` checks every record source exists in the image.

## Acceptance criteria

- [ ] `SELECT count(*) FROM records WHERE source_file = ''` is 0; every `source_file` is repo-relative POSIX, not under `build/`, and exists on disk.
- [ ] `/api/record?kind=world&id=world-history-cradle-of-embers` returns `evidence` on 22/22 views and an `evidenceRef` resolving in `evidenceRegistry` (64-hex sha256) on every vector route/district/node/transport across the 9 continents.
- [ ] `/api/town-maps` and `/api/town-maps/<id>` return `evidence` for 4/4 towns.
- [ ] `/api/record` returns `evidence` with status `verified` for 100% of rows across every kind; a row whose source hash no longer matches the index is not `verified`.
- [ ] `atlas-gamedb-evidence-coverage.test.mjs` passes on the repo and fails (non-zero) when one evidence file in a temp copy is edited.
- [ ] `world-overview` has a clickable `continent:continent-03-shattered-halo` marker; 9/9 surface continents have pins.
- [ ] Live probe on the deployed pod: World Map, Route Inspector, Town Map Visualizer and ≥3 record kinds (incl. `bestiary` or `dungeon`) render a sha prefix equal to the payload sha; F-313 geometry/overlap/a11y gates stay green.
- [ ] Desktop 1440×900 and phone 375×812 screenshots of the Evidence drawer (World Map, Route Inspector, Record Page) under `~/OpenBot/Shared/reviews/atlas-world-gamedb-evidence/`.

## Out of scope

`game-client/`, `atlas-3d-plan/`. Running the referenced tests at request time (verdicts come from hashes, not test runs).
