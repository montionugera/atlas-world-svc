---
title: "Clover South Gate S2A: Blender macro terrain sculpt and map routes (content-docs)"
id: F-378
status: refined
from_idea: I-465
---

# Clover South Gate S2A: Blender macro terrain sculpt and map routes (content-docs)

## Problem

`content/maps/clover-south-gate.height.bin` (ALHG v1, 201x201, cell 1.0 m, origin -100,-100) is nearly flat: the interior [-60,60] window spans only -0.82..+1.81 m (2.6 m relief). The canonical seed aerial (`OpenBot/Shared/reviews/hunting-zone-clover-south-gate/01-clover-south-gate-master-aerial.png`) shows a 3-tier valley: L1 toll ridge, L2 kiln-mill mound, L3 sunken dew basin under a stone bridge, L4 west bluff over a NW cove, L5a crescent wheat terraces. The map JSON still carries legacy `env:maro-bush-a/b/c` scatter refs (banned by `legacy_foliage_ban`) and routes that do not follow the new highway line.

## Why now

Wave S2 (task `TASK-ATLASWORLD-OPT1-W2-CLOVER-BIOMEKIT`, #260) structural rebuild, owner-directed 2026-12-08 23:56 ICT. S2B (godot-client) re-anchors the `.tscn` onto this terrain in the same feature worktree.

## Sketch

Headless Blender (`blender -b --python`) builds the 201x201 grid mesh from analytic landform fields (smoothstep-blended bluff, mound, figure-8 basin, 5 crescent tiers, toll ridge, irregular cove) and bakes vertex Z to ALHG v1 (x0=z0=-100, -Z=N, +X=E). Bake script lives with this feature's backlog folder. JSON: `waterLevel: -1.4`; S-curved 6 m `main_cobble_highway` (-12,+52) -> bridge (-5,+27) -> (+2,+2) -> toll pillars (0,-52) -> (0,-92); 3 m branches to L4 (-44,-22), L2 stairs (+24,-10), L5b (-56,+22); legacy bush refs removed; zones/obstacles moved to the new landforms. Lane: content-docs only (no `game-client/**`, no `scripts/**`).

## Acceptance criteria

- [ ] Baked ALHG v1 parses (201x201, cell 1.0, origin -100,-100) and interior [-60,60] relief >= 4.0 m (target 6.5-8.0 m)
- [ ] Landform heights hit the brief: L4 crest +4.5..+5.5, L3 bed -2.6 / rim ~+0.5, L2 plateau +4.4..+4.8, L5a tiers +0.5/+1.4/+2.3/+3.2/+4.2, L1 ridge +2.8..+3.2 falling N to ~+1.2, cove bed ~-4.0
- [ ] Route centrelines have grade <= 10% sampled every 1 m (ramp rule)
- [ ] `clover-south-gate.json` <= 25 KB, `waterLevel` -1.4, zero `env:maro-bush-a/b/c` refs
- [ ] `verify_hunting_zone_stage1.py` `route_smoothness` and `nav_connectivity` PASS (theta <= 35 deg on >10 m segments, <= 55 deg on >5 m)
- [ ] `cargo test --lib content::map` PASS and `node scripts/check_content.mjs` 0 fails
- [ ] `validate_org.py check-diff --lane content-docs` OK on the two content files
- [ ] Committed on `feat/F-378` without `psrw ship` (S2B adds the godot-client commit on the same worktree)
