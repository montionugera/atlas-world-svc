---
title: "Hearthbloom painted base map with data-driven symbol overlay on the continent record page"
id: F-240
status: refined
from_idea: I-325
---

# Hearthbloom painted base map with data-driven symbol overlay on the continent record page

## Problem

The Hearthbloom Basin continent page shows only a schematic box-and-line graph (F-237/F-238). The owner
approved a painted base map on 2026-11-20 (draft 5, "1. Pass") and wants the world to look "สวยงาม ดูน่าค้นหา",
but that picture lives outside the app and carries no names, dungeons or roles. Earlier drafts that painted
camps and dungeons into the image failed (crowded, wrong counts), so points of interest must come from data.

Owner rules that bind this feature:
- Structure pictures are a web component that reads studio data, never a one-off image (2026-11-19).
- Do not paint camps or dungeons into the map; painted BASE + web overlay from data.
- Every artifact is observable in a review surface (edit host before ship, release app after).

## Why now

Draft 5 and symbol sheet 2 were downloaded with the owner's OK on 2026-11-20:
`~/.local/state/atlas-lane/maps/hearthbloom-map-draft-5-full.png` (1672x941) and
`~/.local/state/atlas-lane/maps/hearthbloom-map-symbols-2-full.png` (1448x1086, 4x3 grid on a cream background).

## Sketch

### Data (new, one file)

`content/studio/maps/hearthbloom-basin-painted.json`:

- `continent_id`, `image` (repo path of the base map), `width`, `height`.
- `anchors`: one entry per district id (the full `district-<slug>` ids in the continent's `district_ids`; the table below drops the `district-` prefix for width), `{x, y}` as a percentage of the image (0-100, origin top-left).
  The map is an oblique bird's-eye view, so anchors are measured on the image, not derived from
  `geography.map_position`. Starting values, read from the image at 768 px and to be tightened with
  crops during the build (target: marker foot within ~1.5 % of the painted settlement):

  | district | x | y | painted feature |
  |---|---|---|---|
  | cardamom-kiln-caldera | 38 | 10 | caldera pool |
  | terracotta-wind-chimes | 10 | 17 | red ridge, north-west |
  | kilnfire-terraces | 58 | 24 | hill town, upper centre |
  | porcelain-cradle | 33 | 29 | small settlement by the upper river |
  | amber-root-hollows | 85 | 34 | settlement on the east terraces |
  | cinnamon-bellows-bluff | 17 | 43 | rock outcrop in the west forest |
  | teacup-meadows | 49 | 47 | twin cliffs with pool, centre |
  | ash-bellows-trench | 76 | 54 | small settlement, east |
  | ginger-steam-terraces | 27 | 56 | riverside settlement, west |
  | saffron-kiln-orchards | 76 | 69 | orchard fields, south-east |
  | glaze-river-delta | 40 | 82 | delta town |

  The district-to-feature matching is the builder's reading of the image and is the main thing the
  owner reviews on the page.
- `symbols`: a map from a symbol key to an icon file. Keys: `town`, `hub`,
  `story_dungeon`, `optional_instance`, `open_activity`.
- `provenance`: `{generator: "ChatGPT image generation", generated: "2026-11-20", approved_by_owner: "2026-11-20", prompt_summary, style_references}`. No chat id or transcript (public repo).

### Art (derived once, committed next to the other studio map images)

- Base map: lossy WebP at the original 1672x941, target <= 450 KB.
- Five icons cut from the symbol sheet (row, column): cottages (1,1) -> `town`; castle (1,2) -> `hub`;
  gated entrance with lantern (2,2) -> `story_dungeon`; gated entrance (2,1) -> `optional_instance`;
  cave (2,3) -> `open_activity`.
  Cream background removed to transparency, 160 px WebP each.
- Unused for now: harbor, domed springs (no structured district field says which town is a port or a spa, so no guessing), rune circle, flagged peak, bell arch, kiln, bridge. Boss sites are not nodes in the data
  yet (step 4 is still a proposal), so the overlay does not draw them.
- Location: `content/studio/maps/painted/hearthbloom-basin/` (`content/studio` is already a static mount
  and `.webp` is already served, `scripts/atlas_world_web/static_mounts.py`). Not `content/concept-art/`:
  that folder has its own index, thumbnail and gallery gates, and this art is a map layer, not a gallery entry.
  The raw ChatGPT downloads are not committed.

### Server (`scripts/atlas_world_web/record_map.py`, `records.py`)

The continent record's `map` gains an optional `painted` block (`record.map.painted`) when a painted-map
file exists for the continent: `{image, width, height, markers[]}`. `records.build_map` finds the file by
scanning `content/studio/maps/*.json` for a matching `continent_id` and passes it in; `continent_map` stays pure. Each marker: `{record, label, symbol, x, y, level, hub, status}`.

- One district marker per anchor. Label = district name and town name (as today). Symbol: `hub` when
  `party_hub_role == "find_party"`, else `town`. `status` = the district's `geography.gameplay.status`.
- One dungeon marker per dungeon node that has `gameplay_role`. Symbol = `gameplay_role.verdict`.
  Position = its district anchor plus an offset of at least 5 % of the image width so it never covers the
  town marker; two dungeons in one district fan out. `status` = `gameplay_role.status` (not the node's own
  `status`, which is `canon`). Label = the dungeon name, shown on hover/focus and as the aria-label only;
  the level band shows in the same tooltip.
- Continents without a painted-map file return exactly what they return today.

### Web (`frontend/02c_records_search.js`, `frontend/01_shell_and_styles.html`)

- The continent page shows the painted map first, the existing schematic graph stays below it unchanged
  (it is the only view of route priorities).
- Image and markers share one positioned box, so markers stay on their features at any width. On a phone
  the box keeps a minimum width of 900 px and scrolls sideways INSIDE `.record-map__scroll`; the page itself
  must not widen (probe A8 in `scripts/probes/atlas_records_probe.mjs` fails otherwise).
- Every marker is a real link/button that opens its record (same `openRecordFromEl` path), keyboard
  focusable, with a visible focus ring and a tap target of at least 44x44 px.
- Labels sit on a dark pill so they read on grass, forest and water. Dungeon markers are smaller than
  town markers; proposed items are visibly marked as proposed (dashed ring + "proposed" in the label
  tooltip/aria-label).
- A short legend under the map names each symbol in use. Uses existing joy-design tokens; no new colours.
- If the image fails to load, the schematic graph below is still there; no blank state.

## Out of scope

- Boss sites, hunting-ground markers, weather or travel layers, zoom/pan, layer toggles.
- Applying the step-4 proposal (levels, verdicts stay `proposed`).
- Other continents; district-page painted maps.

## Acceptance criteria

- [ ] `content/studio/maps/hearthbloom-basin-painted.json` exists and a gate (GEO-13 in `_validate_geography`,
      `scripts/validate_studio_hierarchy.py`, next to GEO-11/GEO-12, which Gate 1 runs) fails if any district of
      continent-01 lacks an anchor, if an anchor is outside 0-100, or if a symbol key points at a missing file.
- [ ] `/api/record?kind=continent&id=continent-01-hearthbloom-basin` returns `record.map.painted` with 11
      district markers and one dungeon marker per dungeon that has `gameplay_role` (9 today), each with
      the verdict as its symbol; tests in `scripts/tests/atlas-web-record-map.test.mjs` (the only record-map tests Gate 1
      runs) cover a continent with no painted file (output unchanged) and two dungeons in one district
      (distinct positions). GEO-13 is proven red-then-green by hand and the output pasted in the ship notes.
- [ ] No two markers' centres are closer than 5 % of the image width (45 px at the 900 px minimum, so 44 px tap targets do not overlap); test on the real data.
- [ ] On the edit host, the continent page shows the painted map with all markers; clicking a town marker
      opens that district record and clicking a dungeon marker opens that dungeon record (checked by a
      real click in a browser, not by calling the function).
- [ ] Phone (390x844) and desktop (1280x800) screenshots: no label clipped by the box edge, no label
      covering another marker's icon, markers sit on their painted features.
- [ ] Base image <= 450 KB; each icon <= 25 KB; the read-only release app serves them too (path is inside the image build).
- [ ] `design-brief.md` and `critique.md` are in the feature folder; `./scripts/precheck.sh` passes.
- [ ] The feature has its wiki page (owner rule 2026-10-30) with a direct link to the continent page.

## Notes for the builder

- Python unit tests exist (`tests/test_record_map.py`, `tests/test_validate_studio_hierarchy.py`) but no gate runs
  them; add cases there too if cheap, but the gated proof is the mjs suite above.
- Independent spec audit 2026-11-20: 3 HIGH findings (test home, GEO rule home, tap-target vs spacing) folded in above.
- Not checked by anyone yet: symbol-sheet cell boundaries, whether WebP <= 450 KB holds at 1672 px, label lengths
  against the 900 px box.
