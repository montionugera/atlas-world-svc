---
title: "Seamless 8-Continent Stitched World Canvas (4096x2304) + Clockwork Steppe plate + Genshin/L2 continuous Zoom-LOD"
id: F-276
from_idea: I-360
status: refined
---

# Spec: Seamless 8-Continent Stitched World Canvas (4096×2304) + Clockwork Steppe Plate + Genshin/L2 Continuous Zoom-LOD

## Acceptance criteria
- [ ] Dedicated painted plate `content/studio/maps/painted/world-godscar/continent-clockwork.webp` generated via ChatGPT and verified by independent Codex visual QA (zero text/UI/bells).
- [ ] Seamless `4096×2304` stitched World Canvas (`content/studio/maps/painted/world-godscar/surface.webp`) compositing all 8 real painted continent plates (`Hearthbloom`, `Clockwork Steppe`, `Verdant`, `Frostbound`, `Embercaldera`, `Stormtide`, `Umbral`, `Astral`) onto one continuous ocean canvas with feathered organic coastlines (zero rectangular seams).
- [ ] `world-godscar-atlas.json` + `record_map.py` + `02c_records_search.js` implement true Genshin / Lineage II continuous Zoom-LOD (`1.0x–4.8x`): macro continent badges at `<1.85x`, automatic detail pins/zones/routes projected pixel-accurately onto each continent's stitched bounds at `>=1.85x`, smooth pan/zoom camera fly-to when clicking any continent tab, and seamless panning across continent borders.
- [ ] Gate 1 passes 20/20 and live `:8788` serves the continuous 8-continent stitched Open World.
