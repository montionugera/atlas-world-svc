---
title: "Sky Tower S1-S3 Continuous Climbable Physical Tower Repaint"
id: F-277
from_idea: I-361
status: refined
---

# I-361: Sky Tower S1–S3 Continuous Climbable Physical Tower Repaint

## Goal
Repaint the three Astral Sky Tower open-map plates (`sky-s1.webp`, `sky-s2.webp`, `sky-s3.webp`) as a **continuous, physically climbable colossal tower** rooted on Astral's eastern rim (zero warps, looking down at the clouds and world below), replacing the disconnected floating-island art.

## Design Requirements (Owner-Approved 2026-11-25)
1. **Zero Warps / Physical Continuity:** Every transition (Astral rim → S1 → S2 → S3) and every wing/MVP arena is connected by visible physical stone spiral staircases, outer ramparts, or arched sky-bridges.
2. **Progressive Vertical Altitude Looking Down:**
   - **Floor S1 (Cloud-Break Base, Lv 30–37):** Lower tower buttresses rooted in Astral's crystal-crater cliffs, breaking through golden cumulus clouds; spiral outer ramparts wrapping from Starfall Anchorage Camp (East) → Emerald Meadow Terraces (SE) → Autumn-Gold Ruin Ramparts (S) → Basalt Crystal Quarries (SW) → Spiral Sky-Stairs to S2 (W), plus a cantilevered northern sky-bridge to Gale-Chime Warden.
   - **Floor S2 (Mid-Spire Ring, Lv 38–45):** Massive concentric mid-tower ring high above the cloud sea, looking down through the central wind-well at Floor S1 below; South arrival stairs & Cloud-Spire Save Camp, West Inverted Waterfall Gardens, East Astrolabe Cloister Ring, Central Astrolabe Seraph arena linked by physical bridges, and North Celestial Stair-Bridge ascending to S3.
   - **Floor S3 (Zenith Crown, Lv 46–55+):** Stratospheric tower apex where azure sky meets deep indigo starlight, looking down past sheer buttresses at S2 and the cloud sea far below; South arrival stairs & Raid Staging Save Camp, West Alabaster Sentinel Wing, East Sacred Tree Terrace Wing, and North Astrolabe Crown Raid Arena.
3. **Art Style & Technical Spec:**
   - Generated via ChatGPT (`claude --chrome`, prompt starting with `from @claudia`), NEVER AGY `image-generator`.
   - High top-down cartographic perspective (~75–80° overhead) matching `surface.webp` (`godscar-topdown-master-v2-full.png`) painterly style (RO warmth + L2 monumental scale + Genshin clarity).
   - Zero baked text, UI, pins, or borders; 16:9 (`1672×941`) WebP outputs under `content/studio/maps/painted/world-godscar/sky-s{1,2,3}.webp`.
   - Pass independent visual QA via `~/.local/bin/chatgpt-qa --backend codex` (`>= 8.0/10` on each plate).

## Acceptance Criteria
- [ ] All 3 raw full-res PNGs saved under `~/.local/state/atlas-lane/maps/godscar-sky-tower-s{1,2,3}-v1-full.png`.
- [ ] All 3 plates pass independent Codex visual QA (`chatgpt-qa --backend codex`) verifying physical climbable continuity, progressive altitude, zero warps, and zero baked text.
- [ ] Optimized 16:9 WebP plates installed at `content/studio/maps/painted/world-godscar/sky-s{1,2,3}.webp`.
- [ ] `content/studio/maps/world-godscar-atlas.json` and `content/studio/continents/continent-12-astral-sky-tower.json` + S1–S3 district descriptions updated to reflect the continuous climbable physical tower (zero canon name violations, all pins aligned to painted landmarks).
- [ ] `catalog.db` rebuilt, `:8788` verified live (`HTTP 200`), and `psrw ship --no-deploy` Gate 1 passes.
