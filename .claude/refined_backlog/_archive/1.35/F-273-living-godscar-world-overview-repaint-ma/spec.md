---
title: "Living Godscar World Overview repaint matching 7 continent plates + painted Open Map on Continent Detail records"
id: F-273
from_idea: I-357
status: refined
---

# Spec: Living Godscar World Overview Repaint + Painted Open Map on Continent Detail Records

## Acceptance criteria
- [ ] New `content/studio/maps/painted/world-godscar/surface.webp` painted via ChatGPT matching the exact silhouettes, coastlines, biomes, and landmarks of all 7 detailed continent plates (`Hearthbloom`, `Verdant`, `Umbral`, `Frostbound`, `Astral`, `Embercaldera`, `Stormtide`), verified by independent visual Checker (`chatgpt-qa --backend codex`).
- [ ] `content/studio/maps/world-godscar-atlas.json` World Overview marker & route coordinates aligned to the exact painted continent positions on the new `surface.webp`.
- [ ] `scripts/atlas_world_web/records.py` + `record_map.py` serve a focused interactive `world_atlas` Open Map on EVERY Continent Detail Record (`continent-04-verdant` .. `continent-13-pale-crossing-death-realm`) and Vertical Realm Floor District Record so clicking "Open Game DB Record →" displays the exact same painted map.
- [ ] Gate 1 passes and live `:8788` serves the updated World Overview and Continent Detail pages.
