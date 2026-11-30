# Index open cross-district node portals into catalog links Implementation Plan

## Goal
Index `gate_state == "open"` entries from `node.portals` (`content/studio/nodes/**/*.json`) into `build/catalog.sqlite` `links` (`"Connects to"`) in `scripts/atlas_world_web/catalog_index.py`, deduplicated per undirected node pair against `district.portal_edges`.

## Steps
1. **Update `scripts/atlas_world_web/catalog_index.py` (`build_index`)**:
   - Initialize `seen_connects: set[frozenset[str]] = set()`.
   - Seed `seen_connects` while iterating `district.portal_edges` (`from_node_id`, `to_node_id`) and emit `"Connects to"` once per undirected pair.
   - Inside the `nodes` loop, iterate `pv` over `(d.get("portals") or {}).values()`, skip non-dict or non-`open` portals and missing/self `target_node_id`, and emit `("node", d["id"], "Connects to", "node", tgt)` if `frozenset((d["id"], tgt))` is not in `seen_connects`.
2. **Add regression tests**:
   - `scripts/tests/catalog-records.test.mjs`: assert `n('Connects to', 'node', 'node') >= 128`, `unresolved 0`, presence of cross-district open edges (`hunting-area-lotus-kiln-rim` <-> `hunting-area-cinder-apron`, `town-draft-kiln-post` <-> `hunting-area-resin-arch-tunnel`), and absence of closed legacy edges (`town-porcelain-loom-sanctuary` <-> `hunting-area-resin-arch-tunnel`, `town-draft-kiln-post` <-> `hunting-area-celadon-causeway`).
   - `scripts/tests/atlas-web-records.test.mjs`: assert `GET /api/record?kind=node&id=hunting-area-lotus-kiln-rim` returns both `town-porcelain-loom-sanctuary` and `hunting-area-cinder-apron` under `Connects to` deduplicated, `town-draft-kiln-post` includes `hunting-area-resin-arch-tunnel` (not `hunting-area-celadon-causeway`), and `town-porcelain-loom-sanctuary` excludes `hunting-area-resin-arch-tunnel`.
3. **Verify**:
   - `python3 -m py_compile scripts/atlas_world_web/catalog_index.py`
   - `python3 -m unittest tests.test_record_map tests.test_validate_studio_hierarchy`
   - `cd scripts && node --test --test-concurrency=1 tests/catalog-records.test.mjs tests/atlas-web-records.test.mjs tests/atlas-web-record-map.test.mjs`
   - `node scripts/check_canon_names.mjs`
   - Commit cleanly on `feat/F-250` and run `ATLAS_MAX_WORKERS=1 ./scripts/precheck.sh --no-install` (held before `psrw ship` for Verification Wave).
