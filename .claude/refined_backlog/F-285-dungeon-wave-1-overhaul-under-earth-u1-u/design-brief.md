# F-285 UI Design Brief — Open Map Zoom/Back & Clickable Hunt Zone Polish

- Fix `.wa-stage` aspect-ratio containment inside `.wa-viewport` (`max-height: 74vh; max-width: calc(74vh * 1672 / 941); transition: none`) so 100% zoom shows the entire 16:9 map without top/bottom cutoff or wheel-zoom lag.
- Enable `pointer-events: auto` on `.wa-pin--zone` so all HUNT/ELITE zone pins open the Inspector Card and link to their Game DB records.
- Increase `.wa-zone` contrast (`stroke-width: 3`) for clearer readability over dark dungeon floors.
- Remove jarring `trySemanticZoom` teleportation; add an explicit in-map `← Back` history button + URL `wa_realm`/`wa_view` persistence.
