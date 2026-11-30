---
title: "Index open cross-district node portals into catalog links"
id: F-250
status: refined
from_idea: I-334
---

# Index open cross-district node portals into catalog links

## Problem

`scripts/atlas_world_web/catalog_index.py` currently builds `"Connects to"` edges in `build/catalog.sqlite` `links` exclusively from `district.portal_edges`. Because `scripts/validate_studio_hierarchy.py` restricts `district.portal_edges` to intra-district node pairs, all 32 cross-district `open` portal pairs defined in `content/studio/nodes/**/*.json` (`node.portals`) are omitted from `build/catalog.sqlite` `links`, `/api/record` `relations`, and `?r=node:*` record pages. Specifically:

- `?r=node:hunting-area-lotus-kiln-rim` (`Lotus Kiln Rim`) omits `hunting-area-cinder-apron` (`Cinder Apron Terraces`) under `Connects to`, breaking the indexed `Porcelain Cradle` ↔ `Kilnwatch` route via `Lotus Kiln Rim`.
- `?r=node:town-draft-kiln-post` (`Daro Post`) omits `hunting-area-resin-arch-tunnel` (`Resin-Arch Tunnel`) under `Connects to`.

## Why now

M5 verification (`teamwork_challenger_m5_2`) rejected the live `:8788` verification pass because cross-district `open` portals present in `content/studio/nodes/**/*.json` and district SVG maps (`record_map.py`) are missing from `build/catalog.sqlite` `links` and `?r=node:*` record pages.

## Goal

Index all `gate_state == "open"` `node.portals` entries from `content/studio/nodes/**/*.json` into `build/catalog.sqlite` `links` as `"Connects to"` edges (deduplicated per undirected node pair against `district.portal_edges`) so SQLite `links`, `/api/record`, and `?r=node:*` pages accurately reflect cross-district open connections.

## Architecture

1. In `scripts/atlas_world_web/catalog_index.py` (`build_index`):
   - Maintain `seen_connects: set[frozenset[str]] = set()`.
   - When iterating `district.portal_edges`, extract `(u, v) = (e["from_node_id"], e["to_node_id"])`, track `frozenset((u, v))` in `seen_connects`, and append `("node", u, "Connects to", "node", v)` once per undirected pair.
   - In the `nodes` loop, iterate `pv` over `(d.get("portals") or {}).values()`: skip entries where `not isinstance(pv, dict)` or `pv.get("gate_state") != "open"`, read `tgt = pv.get("target_node_id")`, skip if `not tgt or tgt == d["id"]`, check `pair = frozenset((d["id"], tgt))`, and if unseen, add `pair` to `seen_connects` and append `("node", d["id"], "Connects to", "node", tgt)`.
2. `scripts/atlas_world_web/records.py` already queries both `from_id` and `to_id` using `INVERSE["Connects to"] = "Connects to"` and deduplicates `(kind, id)` via `seen`, requiring no changes to `records.py` or frontend `.html`/`.css`/`.js` files.
3. Add regression tests in `scripts/tests/catalog-records.test.mjs` and `scripts/tests/atlas-web-records.test.mjs` covering cross-district `open` edges, absence of closed legacy links, total `Connects to` count, `unresolved 0`, and deduplicated `/api/record` responses.

## Out of scope

- Modifying `content/studio/**/*.json` world/node/district files.
- Modifying `.html`, `.css`, or `.js` UI files.
- Changing `records.py` query/deduplication logic or `record_map.py`.
- Touching `F-198` or `F-248` or promoting `release/1.35`.

## Acceptance criteria

- [ ] `scripts/atlas_world_web/catalog_index.py` indexes all `gate_state == "open"` `node.portals` edges deduplicated per undirected pair against `district.portal_edges`, producing `Connects to` count >= 128 and `unresolved 0` on `build_catalog_db.py`.
- [ ] `build/catalog.sqlite` `links` contains `"Connects to"` edges for `hunting-area-lotus-kiln-rim` <-> `hunting-area-cinder-apron` and `town-draft-kiln-post` <-> `hunting-area-resin-arch-tunnel`, while closed legacy links (`town-porcelain-loom-sanctuary` <-> `hunting-area-resin-arch-tunnel` and `town-draft-kiln-post` <-> `hunting-area-celadon-causeway`) remain absent.
- [ ] `GET /api/record?kind=node&id=hunting-area-lotus-kiln-rim` returns both `town-porcelain-loom-sanctuary` and `hunting-area-cinder-apron` under `Connects to` without duplicates; `GET /api/record?kind=node&id=town-draft-kiln-post` includes `hunting-area-resin-arch-tunnel` (and not `hunting-area-celadon-causeway`); `GET /api/record?kind=node&id=town-porcelain-loom-sanctuary` does not include `hunting-area-resin-arch-tunnel`.
- [ ] Regression tests in `scripts/tests/catalog-records.test.mjs` and `scripts/tests/atlas-web-records.test.mjs`, plus `python3 -m py_compile`, `python3 -m unittest tests.test_record_map tests.test_validate_studio_hierarchy`, `node scripts/check_canon_names.mjs`, and Gate 1 (`precheck.sh`) pass.
