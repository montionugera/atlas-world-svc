# Design Brief — F-260 Living Godscar Atlas (Continuous Pan/Zoom Open World Map + Hero Portraits)

## Aesthetic Direction
- **Cartographic Observatory (Atlas World):** Warm sunlit painterly maps framed inside the existing dark Joymify Design Observatory shell (`--joy-surface-card`, `--joy-surface-sunken`, `#f5c451` gold accent) so the artwork pops without competing UI chrome.
- **Zero-Clutter Pin Grammar:** Reuse the owner-approved translucent uniform badges + soft dashed Hunt/Elite territory rings + subtle dashed Open-World route lines (no teleport warps).
- **2-Level Vertical & Semantic-Zoom Controls:** `>= 44px` pill tabs for Primary Realms (`Surface` | `Underwater` | `Under-Earth` | `Sky Tower` | `Death Realm`), Secondary Floor/Continent pills (`World` / `Hearthbloom` / `Verdant` / `Frostbound` / `Cindervast` or `Floor 1 / 2 / 3`), plus compact `+` / `−` / `Reset` zoom controls and `Zones` / `Routes` filter toggles.
- **Hero Landmark Portraits:** Clean framed 16:9 scenic key-art card (`lazy` loaded `<= 240 KB` WebP) rendered at the top of iconic landmark/town records (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`) with a short caption and zero layout shift.
- **Layout Invariant:** Strictly `0px` overlap with `#zoneBgmDock` on desktop (`1280×800`) and phone (`390×844`); touch-friendly drag-to-pan and wheel/button zoom.
