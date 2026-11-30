# Design Critique — F-260 Living Godscar Atlas

## Pre-Ship Review Checklist
- [x] Primary Realm switcher (`Surface`, `Underwater`, `Under-Earth`, `Sky Tower`, `Death Realm`) and Secondary Floor/Continent pills meet `>= 44px` minimum tap target height on desktop & phone.
- [x] Continuous zoom (`0.8x` – `3.2x`) + drag-to-pan works smoothly via mouse wheel, drag, and `+`/`-`/`Reset` buttons, with semantic zoom-in from `Surface` to detailed Continent plates (`Hearthbloom`, `Verdant`, `Frostbound`, `Cindervast`) and zoom-out back to World Overview.
- [x] Gameplay overlay cleanly differentiates `Town` (gold), `Save Camp` (emerald), `Open Hunt` (sky), `Elite Hunt` (amber), `Field/Regional MVP` (violet), `Raid Boss` (crimson), and physical `Open-World Passage` (gold-white, zero teleport warps) with toggleable `Zones` and `Routes` controls.
- [x] Hero Landmark Portrait cards (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`) load lazily (`<= 240 KB` WebP) with `aspect-ratio: 16/9` to prevent CLS.
- [x] Zero overlap with `#zoneBgmDock` verified on `1280×800` desktop and `390×844` phone.
