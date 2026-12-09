---
title: "Clover South Gate S3: hero swap, aqueduct basin move, foliage parity and obstacle sync"
id: F-382
status: refined
from_idea: I-469
---

# Clover South Gate S3: hero swap, aqueduct basin move, foliage parity and obstacle sync

## Problem

After S2C (F-378) the `clover-south-gate` scene still shows clay massing for L1 twin toll pillars and L2 kiln-yard mill, `L3_AqueductTriple` sits on `main_cobble_highway` instead of over the sunken basin, `maro_v2_sculpted_cel.gdshader` classifies leaves as bark when `COLOR.rgb` is multiplied before `is_bark`, `tree_blossom_accent.tscn` uses the emerald mesh, and `content/maps/clover-south-gate.json` obstacles plus the studio node's legacy `env:maro-bush-a/b/c` tags are out of sync.

## Why now

Wave S3 (#279, TASK-ATLASWORLD-CLOVER-S3-LOOKDEV-QA). Owner approved S2 clay sign-off + S2.5 Tripo + S3 lookdev (2026-12-08). Briefs (Audy preflight PASS): `OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave-s3-pass-{a-godot-client,b-content-docs}-brief.md`.

## Sketch

Pass A (`game-client/**` only): manifest entries `env:hearthbloom-toll-pillar` / `env:hearthbloom-lattice-windmill` (pull-only, studio-cache); `ZoneAssetAnchor` `L1_TollPillar_W/E` at |X|>=5.30 with >=2 `Kit/skirt_*` each; `L2_LatticeWindmill` `Batch=false` + generic `SpinChildName`/`SpinRadPerSec`; `L3_AqueductTriple` at (-8.8, 20.0) yaw +35 scale 0.8, 3 falls into -1.4 m water; shader `is_bark` order fix; blossom accent mesh; batcher normal-map forwarding; lookdev dressing. Pass B (content only): obstacle boxes for pillars, aqueduct piers 1..4, L2 shed posts, tightened L4 fence/shrine; drop `env:maro-bush-*` from studio node.

## Acceptance criteria

- [ ] Pass A commit touches only `game-client/**`; `validate_org.py check-diff --lane godot-client` OK
- [ ] `dotnet build` 0 warnings / 0 errors
- [ ] Real Forward+ GPU `ZoneShowcaseCapture` renders all 5 `ShowcaseCameras/*` into `/tmp/clover-s3-renders/` with skirts >= 2, draw_calls <= 350, 0 floating/buried props
- [ ] `L1_TollPillar_W/E` use `ManifestId` at |X| >= 5.30 m; `L2_LatticeWindmill` `Batch=false` spins `WindmillRotor` via generic exports; zero hardcoded zone names/coords in C#
- [ ] Pass B commit touches only the two content files; `validate_org.py check-diff --lane content-docs` OK
- [ ] `check_content.mjs`, `check_world_digest.mjs --check`, `check_asset_manifest.mjs`, `cargo test --lib content::map`, `verify_hunting_zone_stage1.py --all-scene-zones --skip-gpu-probe`, `stage1_parity_guard.py` (0 defects) and `precheck.sh` pass
- [ ] Not shipped: branch handed to Gina + Audy for independent Stage 3 cold visual QA (>= 8.0/10)
