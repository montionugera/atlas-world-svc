---
title: "Fix bottom music bar overlap with map legend"
id: F-247
status: refined
from_idea: I-331
---

# Fix bottom music bar overlap with map legend

## Problem

On the observatory record map page (`?r=continent:continent-01-hearthbloom-basin`), `atelier/atlas-world-panels/js/zone-bgm.mjs` mounts `#zoneBgmContainer` onto `document.body` as a `position: fixed; bottom: 12px; right: 12px; z-index: 9999` overlay (expanding to `bottom: 8px; left: 8px; right: 8px` on phones `<=480px`). This floating bar sits directly over `.record-map__legend`, `.rm-hunting-toggle`, and `.record-map__hint` inside `#scrollStage`, visually obscuring the legend and blocking pointer clicks on `.rm-hunting-toggle`. Meanwhile, mobile CSS overrides in `01_shell_and_styles.html` reduce `#panelHost` and `.content-area` bottom padding to `4px`, trapping bottom content behind the fixed bar even when scrolled to the bottom.

## Why now

The Hearthbloom Basin continent map (`?r=continent:continent-01-hearthbloom-basin`) is live on the edit host (`release/1.35`), and users cannot read the full map legend or click `.rm-hunting-toggle` reliably without the music bar overlapping it.

## Sketch

- Add a dedicated `<footer id="zoneBgmDock" class="zone-bgm-dock" aria-label="Zone background music"></footer>` flex-shrink:0 bar inside `.main` immediately after `#scrollStage` in `scripts/atlas_world_web/frontend/01_shell_and_styles.html`, and add `min-height: 0;` to `.scroll-stage` so `#scrollStage` and `#zoneBgmDock` occupy disjoint vertical bands.
- Consolidate `.content-area` and `#panelHost` padding overrides in `01_shell_and_styles.html` (preserving desktop `.content-area` `padding-inline: 12px` for `atlas_phone_touch_audit.mjs` L3 while giving comfortable `16px` bottom padding on desktop and mobile) and check/remove the obsolete phone theater toolbar `bottom: 72px !important` lift if theater mode cleanly covers the static docked bar.
- Update `atelier/atlas-world-panels/js/zone-bgm.mjs` to mount `#zoneBgmContainer` into `#zoneBgmDock` with `.zone-bgm-container--docked` when present, falling back to `document.body` when `#zoneBgmDock` is absent (preserving `zone-bgm.test.mjs`).
- Add single-level docked styles inside the single `.atlas-panel` wrapper in `atelier/atlas-world-panels/css/panels.css` (preserving `css-parse.test.mjs`).
- Extend `scripts/probes/atlas_records_probe.mjs` to assert 0px bounding-box intersection and `.rm-hunting-toggle` hit-target clickability at `1280x800` and `390x844`.

## Acceptance criteria

- [ ] On `?r=continent:continent-01-hearthbloom-basin` at desktop (`1280x800`) and phone (`390x844`), both at initial load (`scrollTop = 0`) and scrolled to the bottom of `#scrollStage`, `#zoneBgmContainer` `getBoundingClientRect()` has `0px` intersection with `.record-map__legend`, `.rm-hunting-toggle`, and visible `.record-map__hint`.
- [ ] On `?r=continent:continent-01-hearthbloom-basin` at `1280x800` and `390x844`, `.rm-hunting-toggle` has `>= 44x44px` hit box, `document.elementFromPoint` hits `.rm-hunting-toggle` when scrolled into view, and clicking it toggles `aria-pressed`.
- [ ] `.content-area` and `#panelHost` padding rules in `01_shell_and_styles.html` are consolidated without breaking desktop `padding-inline: 12px` (`atlas_phone_touch_audit.mjs` L3) or mobile/landscape toolbars (`B3`/`B4`), and `01_shell_and_styles.html` remains under 5,000 lines (`lint_file_size.py`).
- [ ] `atelier/atlas-world-panels/tests/*.test.mjs` (including `zone-bgm.test.mjs` and `css-parse.test.mjs`), `STORYBOOK_SMOKE_REQUIRED=1 node atelier/atlas-world-panels/tests/smoke/run.mjs`, `scripts/tests/atlas-web-*.test.mjs`, `atlas_ux_probe.py`, `atlas_records_probe.mjs`, `atlas_phone_touch_audit.mjs`, and `atlas_zoom_drift_check.mjs` all pass.
- [ ] Desktop (`1280x800`) and phone (`390x844`) screenshots of `?r=continent:continent-01-hearthbloom-basin` are visually inspected confirming zero overlap, clean hierarchy, and comfortable margins, and Gate 1 (`precheck.sh --no-install`) passes.
