# Spec: Living Godscar Atlas — Vertical Slice #1 (`I-352`)

## Governing Spec
- `docs/superpowers/specs/2026-11-23-living-godscar-world-atlas-spec.md` (owner-approved Concept 1 — Living Godscar Atlas).

## Goal
Implement Vertical Slice #1 of the expandable **Living Godscar Atlas** on `?r=world:world-history-cradle-of-embers`:
1. Data-driven expandable World Atlas config (`content/studio/maps/world-godscar-atlas.json`) with `Surface / Sky` layer switcher (`Hearthbloom Basin` + `Clockwork Steppe` + `Root-Train Viaduct` + cloud-veiled expansion margins on `Surface`; `The Shattered Halo` on `Sky`).
2. Clicking any continent on the World Atlas navigates directly into `?r=continent:<id>`.
3. Wire Hero Landmark Portraits onto 3 iconic Hearthbloom landmarks (starting from approved `art-refs-gpt-env/` town/landmark concept plates) inside the record drawer so focal spots showcase dramatic key art alongside the navigable map.

## Acceptance criteria
- [ ] `content/studio/maps/world-godscar-atlas.json` defines `Surface` (`Hearthbloom Basin`, `The Clockwork Steppe`, `Kettle-Whistle Viaduct` threshold, cloud expansion margins) and `Sky` (`The Shattered Halo`, `Dimensional Rift` + `Airship` anchors).
- [ ] `?r=world:world-history-cradle-of-embers` renders the interactive World Atlas with `Surface / Sky` toggle (`>= 44px`), continent drill-down links, and `0px` overlap with `#zoneBgmDock` on desktop & phone.
- [ ] At least 3 iconic Hearthbloom landmarks display Hero Landmark Portraits in their record view without bloating initial map load.
- [ ] `ATLAS_MAX_WORKERS=1 psrw ship --no-deploy` passes Gate 1 (`RESULT: GATE 1 PASS`).
