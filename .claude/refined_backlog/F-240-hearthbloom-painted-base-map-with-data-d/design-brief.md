# F-240 design brief: painted map with data-driven pins

Register: product (PRODUCT.md: a working atlas, dense, calm, exact; decoration last). Written after the first
code pass, so the shape below records what was built and why; the critique checks it against screenshots.

## Job
The owner opens the continent page (often on an iPad or phone from a deep link), sees the approved painted map,
spots towns and dungeons at a glance, and taps one to open its record. The painted picture carries the mood; the
pins carry the data. The schematic graph stays below because it is the only view of route priorities.

## Shape
- One positioned box holds the image and the pins. Pin positions are percent of the image, read from the
  per-town anchor table (measured on the oblique image), so pins stay on their features at any width.
- Town pins: cottages icon (castle for the party hub), name on a dark pill below, always visible.
- Dungeon pins: smaller, no standing label (nine labels would bury the painting). The name, verdict, level and
  "proposed" show on hover and keyboard focus and are the aria-label. Dungeons sit 6 percent of the width from
  their town, above it, so they never cover the town or its label.
- Proposed data: a dashed ring on every pin that is not applied/decided, and the word in the tooltip.
- Legend under the map lists only the symbols in use plus the dashed ring.
- Phone: the box keeps 900 px minimum and scrolls inside `.record-map__scroll` (opens centred on the middle);
  the page never widens. A "Swipe sideways" hint shows at 900 px and below.

## Tokens and colour
Existing joy-design tokens for focus ring, text and borders. The one non-token colour is the near-black label
pill and white pin ring: they sit on top of a painting (grass, forest, water), so no theme token can promise
contrast there.

## States
Image fails to load: the painted figure hides itself, the schematic below remains. No painted file: nothing
changes. Hover, focus-visible (3 px ring), touch (44 px minimum target).

## Risks to check in screenshots
Label pills overlapping a neighbouring icon; dungeon icons landing on another town's label; pins off their
painted settlements; clipped label at the box edge; page-level horizontal scroll on phone.
