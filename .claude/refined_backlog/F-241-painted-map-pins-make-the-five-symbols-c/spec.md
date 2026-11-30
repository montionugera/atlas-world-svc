---
title: "Painted map pins: make the five symbols clearly different (distinct icons and a coloured ring per type)"
id: F-241
status: refined
from_idea: I-326
---

# Painted map pins: make the five symbols clearly different

## Problem

Owner on the F-240 painted map, 2026-11-21: "The symbol so similar". At pin size (about 44 px) the three
dungeon icons are all grey stone arches (gated entrance, gated entrance with lantern, cave), the town and
hub icons are both a green mound with buildings, and every pin wears the same white dashed "proposed" ring,
so the ring adds sameness instead of meaning.

## Why now

The owner is reviewing pin placement on this page and cannot tell the pin types apart.

## Sketch

- Icons, recut from the same owner-approved symbol sheet 2 so the three dungeon types have different
  silhouettes: `story_dungeon` -> glowing rune circle (row 2, col 4); `optional_instance` -> gated entrance
  with lantern (row 2, col 2); `open_activity` -> flagged peak (row 3, col 1). `town` and `hub` keep their icons.
- Each type also gets its own ring colour and the ring carries the type, not only the icon (so the
  difference does not rest on colour alone, the icon shape differs too): hub = accent gold, story dungeon =
  danger red, optional instance = info/violet, open activity = success green, town = no ring. Existing
  joy-design tokens only.
- "Proposed" stays a dashed ring, "decided/applied" a solid ring, in the type's colour.
- Dungeon pins sit on a dark disc so the small icon reads on grass, forest and water.
- The legend shows each type with the same ring and icon as on the map.

## Out of scope

New art, boss sites, hunting grounds, pin positions.

## Acceptance criteria

- [ ] The three dungeon symbol files are the rune circle, the lantern gate and the flagged peak; each <= 25 KB; GEO-13 still passes.
- [ ] Phone (390x844) and desktop (1280x800) screenshots: the five pin types can be told apart at a glance, by shape and by ring colour; the legend matches the pins.
- [ ] Real-click check on a town pin and a dungeon pin still passes at both sizes; tap targets stay >= 44 px.
- [ ] `scripts/tests/atlas-web-record-map.test.mjs` and `./scripts/precheck.sh` pass; `design-brief.md` and `critique.md` are in the feature folder.
