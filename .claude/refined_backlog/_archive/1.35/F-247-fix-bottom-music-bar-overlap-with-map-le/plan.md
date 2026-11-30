# Fix Bottom Music Bar Overlap with Map Legend — Implementation Plan

1. **Observatory Shell (`scripts/atlas_world_web/frontend/01_shell_and_styles.html`)**:
   - Add `<footer id="zoneBgmDock" class="zone-bgm-dock" aria-label="Zone background music"></footer>` inside `.main` after `#scrollStage`, and add `min-height: 0;` to `.scroll-stage`.
   - Add `.zone-bgm-dock` compact footer styling (`flex-shrink: 0; border-top: 1px solid var(--hub-chrome-border); background: var(--hub-topbar-bg); padding: 4px 12px;`) with `:empty { display: none; }` and responsive mobile/short-landscape rules.
   - Consolidate `.content-area` (`padding: 4px 12px 16px; gap: 4px;`, preserving `12px` inline padding for `atlas_phone_touch_audit.mjs` L3) and `#panelHost` (`8px 16px 16px` desktop, `4px 4px 16px` at `<=720px`) padding overrides, and remove the obsolete phone theater toolbar `bottom: 72px !important` lift.
2. **Audio Bar Mounting & Styles (`atelier/atlas-world-panels/js/zone-bgm.mjs`, `atelier/atlas-world-panels/css/panels.css`)**:
   - Mount `#zoneBgmContainer` into `document.getElementById("zoneBgmDock") || document.body`, adding `.zone-bgm-container--docked` when docked (preserving `zone-bgm.test.mjs` `document.body` fallback).
   - Add flat single-level `&.zone-bgm-container--docked` rules inside the single `.atlas-panel` wrapper in `panels.css` (`css-parse.test.mjs` compliant).
3. **Probe Regression & Design Gate (`scripts/probes/atlas_records_probe.mjs`, `design-brief.md`, `critique.md`)**:
   - Assert 0px overlap between `#zoneBgmContainer` and `.record-map__legend`, `.rm-hunting-toggle`, `.record-map__hint` at `1280x800` and `390x844` (top, legend-in-view, bottom) plus `.rm-hunting-toggle` `>=44x44` hit-testing and `aria-pressed` toggle.
   - Verify with unit tests, smoke tests, Chrome probes, downscaled screenshot inspection, `design-brief.md` + `critique.md`, and Gate 1 (`precheck.sh --no-install`).
