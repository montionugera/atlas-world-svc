# Visual Critique: F-271 Living Godscar Open Map

## Before Audit (`1280×800` & `390×844`)
- Captured before screenshots on `127.0.0.1:8788/?r=world:world-history-cradle-of-embers`.
- Confirmed critical defect: legacy L2Hub Aden Parchment atlas rendered inside `.record-page` due to `renderWorldAtlas` name collision in `08_catalog_and_3d_modal_views.js`.

## After Redesign Verification (`1280×800` & `390×844`)
- Verified `surface.webp`, `continent-verdant.webp`, and `abyssal-a1.webp` render at full width with crisp, color-coded pins and floating Inspector Card (`Enter Map →` + `Open Game DB Record →`).
- E2E verified `E2E_OK inspector_record=node:dungeon-mvp-anemone-sovereign opened_h1="Sunken Reef Ring — Anemone Sovereign" pageerrors=0`.
- Polish pass from visual inspection:
  1. Compacted `.wa-tab`/`.wa-filter-btn` horizontal padding (`11px`) so Realm tabs + Overlay toggles sit cleaner on desktop.
  2. On phone (`≤720px`), hid non-selected `.wa-pill` labels and `Reset` button text so painted map stays completely legible with crisp tap dots and docked Inspector Card below.
- Desktop layout lint: `0 findings`; `#worldAtlas` phone tap-target lint: `0 findings`.
