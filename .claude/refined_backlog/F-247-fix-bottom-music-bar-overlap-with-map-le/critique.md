# F-247 Critique & Visual Verification (2026-11-22 — Iteration 4)

**Method:**
- Captured real headless Chrome screenshots (downscaled with `sips -Z 1024`) covering `812x375` landscape phone (`2d_svg`, expanded legend, `3d_map3d` flat & theater), `1280x800` desktop (`2d_svg`), and `390x844` phone (`?r=continent:continent-01-hearthbloom-basin`):
  - `/tmp/f247-r4-812x375-2d_svg-1024.png`
  - `/tmp/f247-r4-812x375-2d_svg-legend-1024.png`
  - `/tmp/f247-r4-812x375-3d_map3d-1024.png`
  - `/tmp/f247-r4-812x375-3d_map3d-theater-1024.png`
  - `/tmp/f247-r4-studio-1280x800-1024.png`
  - `/tmp/f247-r4-record-390x844-1024.png`
- Inspected all 6 downscaled screenshots and verified via `atlas_records_probe.mjs` (`103/103` passed including hardened `M3 L6` across `812x375` `mobile:false` & `mobile:true` × `2d_svg`/`2d_ol`/`3d_map3d` + theater), `atlas_zoom_drift_check.mjs` (`VERDICT: PASS (0 failed)`), `atlas_phone_touch_audit.mjs` (`19/19` assertions passed), `atlas_ux_probe.py` (`V-1..V-16` passed), `lint_file_size.py`, `atlas-world-panels` (`298/298` passed including `zone-bgm.test.mjs` and `css-parse.test.mjs`), `atlas web` (`65/65` passed), and uncontested Gate 1 `ATLAS_MAX_WORKERS=1 ./scripts/precheck.sh --no-install` (`RESULT: GATE 1 PASS — feature is ship-clean`, `965s`).

## Visual & Probe Findings
- **Landscape Phone (`812x375`, `max-height: 480px`) `?tab=studio` Fix (Iterations 3 & 4)**:
  - **Root defects resolved**:
    - Restored `max-height: calc(100dvh - 250px)` on `#dedicatedWorldAtlasSvg` (`125px` tall at `812x375`, isolating `-335px` to `@media (min-width: 768px) and (min-height: 861px)`) and guarded static `.atlas-map-legend` under `@media (min-width: 768px) and (min-height: 481px)`.
    - Compacted landscape-short above-canvas chrome and `2d_ol`/`3d_map3d` canvas (`max(135px, calc(100dvh - 228px))`), removed the `max-height: 42px/48px` clamp on `.joy-context-filter-bar`/`.joy-lens-bar` that clipped `44px` coarse-pointer chips, and restored `.joy-lens-bar__tabs { flex: 0 0 auto; overflow-x: visible; }` + `.joy-lens-bar__tab { flex-shrink: 0; white-space: nowrap; }` so persona tabs are visible and clickable instead of crushed to `0px` by `.joy-lens-bar__trailing`.
    - Compacted `.joy-spatial-shell__hud-panel--zoom` into a 5×2 CSS Grid (`top: 6px; right: 6px; z-index: 205;`, `~52px` tall) with `⛶` spanning rows 1–2 (`44x44` preserved on coarse pointers) so all 9 controls fit above `#atlasOlToolbarPanel`/`#atlasMap3dToolbarPanel` and inside the `125px` SVG canvas, and shifted expanded `.atlas-map-legend` to `top: 62px !important; left: 8px !important; right: 8px !important;`.
    - Un-gated `#atlasOlToolbarPanel, #atlasMap3dToolbarPanel` (`bottom: 6px; left: 6px; right: 6px;`), telemetry pill hiding, and `#studioGoogleScaleBarWidget` (`max-width: calc(100% - 350px)`) from `:not([data-theater="true"])`, eliminating theater `H3` occlusion across `2d_svg`, `2d_ol`, and `3d_map3d`.
    - Bounded expanded `.joy-spatial-shell__hud--top-left` (`right: 238px;`, and `max-height: calc(100% - 103px)` on non-`2d_svg` non-theater) so it clears both the 5×2 right zoom stack and the wrapped OL/3D toolbars.
  - **Pixel verification**: In `/tmp/f247-r4-812x375-2d_svg-1024.png`, `/tmp/f247-r4-812x375-2d_svg-legend-1024.png`, `/tmp/f247-r4-812x375-3d_map3d-1024.png`, and `/tmp/f247-r4-812x375-3d_map3d-theater-1024.png`, persona lens tabs (`Gamer`, `Designer`, `Architect`, `Developer`), `.topbar`, `#subViewBar`, `.joy-context-filter-bar`, side-by-side `HUD`/`Legend`, `5 km` scalebar, 5×2 right zoom grid (`44x44` `⛶`), expanded legend, theater mode `H3` exit, and `#zoneBgmDock` all render with zero clipping and zero overlap (`103/103` `atlas_records_probe.mjs` pass).
- **Continent, District & Node Record Pages (`?r=continent:...`, `?r=district:...`, `?r=node:...`)**:
  - **Desktop (`1280x800`) & Phone (`390x844`)**: Verified `/tmp/f247-r4-record-390x844-1024.png` and `atlas_records_probe.mjs` (`103/103` passed) confirm `0px` intersection between `#zoneBgmContainer` and `#scrollStage` / `.record-map__legend` / `.rm-hunting-toggle` / `.record-map__hint` / bottom record sections across continent, district, and node records.
- **Desktop World Studio (`1280x800`, `1080x810`, `1024x768`, `1440x900`, `768x700`)**:
  - Verified `/tmp/f247-r4-studio-1280x800-1024.png` and `atlas_zoom_drift_check.mjs` (`VERDICT: PASS (0 failed)`) confirm `1280x800` (`L3` `[281, 659, 975, 86]`), `1080x810`, `1024x768`, and `1440x900` (`2d_svg` unclipped, `2d_ol`/`3d_map3d` `L3` `[293, 927, 1111, 57]` preserved) all remain disjoint from `#zoneBgmDock`, along with `768x700` `3d_map3d`.
- **Root Shell Viewport Scroll Lock (`body`/`html`/`.main`)**:
  - Locked `body` (`position: fixed; inset: 0; overflow: hidden; overflow: clip;`) and `.main` (`overflow: hidden; overflow: clip;`) so `scrollIntoView` calls inside `#scrollStage` (e.g., Lore panel chapter jump) scroll only `#scrollStage` instead of shifting `.sidebar`/`.topbar` by `49px` off-viewport (`A4` `lore` -> `races` race eliminated).
