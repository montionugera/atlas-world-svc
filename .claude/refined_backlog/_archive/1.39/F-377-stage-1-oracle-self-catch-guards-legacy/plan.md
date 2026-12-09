# Stage-1 oracle self-catch guards: legacy_foliage_ban + route_smoothness (#275) Implementation Plan

Lane: tooling-tests only. Files: `scripts/verify_hunting_zone_stage1.py`, `tests/test_verify_hunting_zone_stage1.py`.

1. [x] `legacy_foliage_ban`: banned = 8 legacy keys + manifest scene paths; scan anchor ManifestIds (`#SubNode` stripped) and every walked file's ext_resource paths.
2. [x] `route_smoothness`: dedupe `< 1e-3 m`, fail `>35°` with longest adjacent segment `>10 m` or `>55°` with `>5 m`; non-finite points fail.
3. [x] L110: `res://...glb#SubNode` bounds from the GLB; biome `.tres` chain walked; off-grid `SnapToTerrain=false` backdrops counted; walk-through portal sightline rule.
4. [x] L109: off-grid nav targets fail (M1a); 0 anchors fails (M1b); nested `.tres` walk (M2a); `position = Vector3(...)` (M2b); non-dict GPU `zones` fails closed (M2c).
5. [x] Tests: 15 new cases, each proven to fail on the pre-change oracle; 43 existing stay green.

Verify: `python3 -m pytest -q tests/test_verify_hunting_zone_stage1.py`; `python3 scripts/verify_hunting_zone_stage1.py --all-scene-zones --skip-gpu-probe`; Gate 1 via `psrw ship --no-deploy`.
