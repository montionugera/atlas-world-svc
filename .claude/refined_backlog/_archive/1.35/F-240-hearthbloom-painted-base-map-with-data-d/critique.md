# F-240 critique

HONEST STATE: no screenshot was taken. Playwright could not launch (`browserType.launch: Executable doesn't
exist at ~/Library/Caches/ms-playwright/chromium_headless_shell-1248/...`, twice), so none of the visual checks
below has been seen on a real render, and the real-click check on a town and a dungeon pin has NOT been run.
Run `npx playwright install` and then the shoot.mjs command and click check before ship.

What is checked by test and data: 11 district pins and 9 dungeon pins; no two pin centres closer than 5 percent
of the width (closest pair 6.6 percent); pins are real buttons that call `openRecordFromEl`; labels are escaped;
base 444 KB, icons about 15 KB each, served by the static mount.

Weak or unverified:
- Anchors were read by eye from four crops, to about 1 to 2 percent; Terracotta Wind-Chimes (17,17) and
  Saffron Kiln Orchards (74,69) are judgment calls (the painted village under the arches; the orchard cottage).
  Cardamom Kiln Caldera has no painted settlement, so its pin sits on the crater pool.
- Name pills are 12 px; long names (Cinnamon-Bellows Bluff) are about 130 px wide and could touch a neighbour's
  icon. Dungeon icons sit above their town to avoid the label, which may land on the painting's mountains.
- Every pin has a dashed ring today (all data is proposed), which may read as noise.
- On a phone the 900 px box scrolls sideways; the opening position (centred) is untested.
- Pin hit area is 44 px minimum but the town and dungeon boxes can overlap by a pixel or two at 900 px.
- The pill colour and white ring are literal colours, not joy-design tokens.
