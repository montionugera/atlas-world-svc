---
title: "Game DB Wave 2: 10 Hero Landmark Portraits via ChatGPT + Codex QA for 6 New Continents & 4 Vertical Dungeons"
id: F-289
from_idea: I-373
status: refined
---

# I-373: Game DB Wave 2 — 10 Hero Landmark Portraits via ChatGPT + Codex QA

## Problem
`content/studio/maps/portraits/` currently has only 3 Hero Landmark Portraits (`maro-bell.webp`, `ondo-kiln.webp`, `linde-glaze.webp`) — all inside Hearthbloom Basin. None of the 6 new surface continents (`continent-04-verdant` .. `continent-09-astral`) or 4 vertical multi-floor dungeons (`continent-10-abyssal-underwater` .. `continent-13-pale-crossing-death-realm`) have a Hero Landmark Portrait on their Game DB Record Pages.

## Context
Owner approved Wave 2 (2026-11-27) to generate 10 widescreen (16:9, 1200×675 WebP) Hero Landmark Portraits via ChatGPT (`claude -p --chrome --model claude-sonnet-5-5 --dangerously-skip-permissions`, prompt starting with `from @claudia`) matching the warm painterly Genshin/Lineage 2/Ragnarok aesthetic of `maro-bell.webp` / `ondo-kiln.webp` / `linde-glaze.webp`, verified by independent Codex Vision QA (`~/.local/bin/chatgpt-qa --backend codex`).

## Proposed Approach
1. Generate 10 Hero Landmark Portraits (6 surface continents + 4 vertical dungeons) via ChatGPT (`from @claudia`) and download raw full-res PNGs to `~/.local/state/atlas-lane/portraits/`.
2. Run independent Codex Vision QA (`~/.local/bin/chatgpt-qa --backend codex`) comparing each portrait against style/composition/readability criteria (no text, no watermarks, crisp 16:9 architectural landmark vista, cohesive painterly style); regenerate any score < 8.0.
3. Convert approved PNGs to `1200×675` `.webp` under `content/studio/maps/portraits/` and wire all 10 into `content/studio/maps/world-godscar-atlas.json` under `hero_portraits` (mapped to each continent record and primary dungeon/landmark district record).
4. Rebuild `catalog.db`, verify `validate_studio_hierarchy.py`, `check_canon_names.mjs`, `atlas-web-record-map.test.mjs`, ship via `psrw ship --no-deploy`, and restart `:8788`.

## Acceptance criteria
- [ ] All 10 Hero Landmark Portraits (`verdant.webp`, `frostbound.webp`, `embercaldera.webp`, `stormtide.webp`, `umbral.webp`, `astral.webp`, `abyssal-underwater.webp`, `buried-maw-underearth.webp`, `astral-sky-tower.webp`, `pale-crossing-death-realm.webp`) exist under `content/studio/maps/portraits/` at `1200×675` WebP.
- [ ] Every portrait passes independent Codex Vision QA (`~/.local/bin/chatgpt-qa --backend codex`) with zero text/watermark defects and cohesive painterly style.
- [ ] `world-godscar-atlas.json` `hero_portraits` maps all 10 continents + key districts, and `/api/record` returns `heroPortrait` for each.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes cleanly and `:8788` serves all 10 portraits (`HTTP 200`).
