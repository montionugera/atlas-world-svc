---
title: "Align scale docs and Observatory lineup to 1.40 m scale law"
id: F-409
status: refined
from_idea: I-498
---

# Align scale docs and Observatory lineup to 1.40 m scale law

Ticket: `IMP-2026-W50-game_world-01` (team_tasks #409, Gina/Audy #game-world agreement).
Brief: `~/OpenBot/Shared/briefs/w50-atlas-scale-docs-observatory-brief.md`.

## Problem

F-392 made `content/studio/world_history_and_concept.json#character_scale_law` the one scale
SSoT (`reference_height_meters = 1.4`, `height_range_meters = [1.1, 1.6]`). Eleven active
agent/skill/rule/README instructions still teach the retired law: `1.05 m` reference,
`0.90–1.20 m` / `90–120 cm` band, "chibi" / "Cute Toddler and Kid" player scale, and the
removed `chibiPlayer` forge kind. Agents that read them build to the wrong height.

The Observatory Review Gate lineup (`renderPlayerLineupSvg` in
`scripts/atlas_world_web/frontend/07_studio_perspectives_views.js`) hardcodes `1.4` for the
player line and boss ratio instead of reading `playerScaleAnchor.referenceHeightM`, and the
Scale Law Visualizer heading still says "90 to 120 Centimeter" with a "Kid" bar label.

Nothing in Gate 1 stops the stale numbers coming back, and a docs-only (`*.md`) change takes
Gate 1's docs fast path, which runs no node suite at all.

## Why now

#409 agreement; F-392 shipped the SSoT in 1.40 and the docs never followed.

## Sketch

1. Rewrite the scale lines of the 11 docs to cite `character_scale_law` (1.40 m reference,
   1.10–1.60 m band, race heights 1.15–1.58 m) and the real forge kinds
   (`pipelineCharacter` / `h1Vrm` `0.90–1.60` transitional floor, `wholeBodyOutfit`
   `1.10–1.60`). Docs: `.claude/agents/{asset-forge-director,town-canon-reviewer,technical-artist-pipeline-dcc}.md`,
   `.agents/skills/{world-studio-director,gr-iteration-loop,env-architecture-3d,godot-asset-integration,creature-monster-3d,prop-weapon-3d}/SKILL.md`
   (the brief's `.claude/agents/world-studio-director.md` does not exist; the file is the skill),
   `.cursor/rules/atlas-world-project.mdc`, `README.md`.
2. `renderPlayerLineupSvg(proposal, scaleAnchor)`: the caller passes the anchor it already
   resolves; player line, labels and boss ratio come from it. Visualizer heading and bar
   label read `character_scale_law`.
3. `scripts/tests/scale-law-docs.test.mjs`: stale-pattern scan of the 11 docs, synthetic
   fixtures proving each pattern fires, and a vm-loaded render of the lineup with a
   non-1.40 anchor. Wired into `scripts/precheck.sh` both in the full plan and in the docs
   fast path.
4. `.claude/team-org.json`: integrator owns `.claude/agents/*.md`, `.agents/skills/*/SKILL.md`,
   `.cursor/rules/*.mdc` so `validate_org.py check-diff` covers the touched docs.

Out of scope: `content/**` (incl. stale titles in `content/review-queue.json`, filed as a
follow-up), legacy NPCs, `maro_bell_v3`, `forge.config.json`, Godot/Blender scenes,
`tools/town_pipeline_v3/`, #350 files.

## Acceptance criteria

- [ ] `grep -nE '1\.05 ?m|0\.90 ?[-–] ?1\.20|\[0\.90, ?1\.20\]|90.{1,4}120 ?(cm|[Cc]enti)|[Cc]hibi|Toddler'` over the 11 docs returns zero hits.
- [ ] `node --test scripts/tests/scale-law-docs.test.mjs` passes: real docs clean, each stale pattern caught on a synthetic fixture, lineup SVG renders `1.25m` player label and `(8.00x Player)` ratio for `referenceHeightM: 1.25`, boss `10.0` m.
- [ ] Reintroducing `1.05 m` into one of the docs makes the test fail (mutation check run by hand).
- [ ] `scripts/precheck.sh` runs the test in the full plan and in the docs fast path; Gate 1 passes.
- [ ] `validate_org.py validate` passes and `check-diff` passes for the integrator and tooling-tests lanes.

## Acceptance evidence

Test output, Gate 1 summary, mutation-check output and `check-diff` output in the ship report.
