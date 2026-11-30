# F-241 design brief: painted-map pins that can be told apart

Register: product (PRODUCT.md). One user, the owner, reviewing the starter continent on a Mac, an iPad or a phone.
Trigger: owner, 2026-11-21, on the F-240 map: "The symbol so similar".

## What is wrong (seen on the 1280 px screenshot)

- Three dungeon types share one silhouette: a grey stone arch on a green mound.
- Town and hub are both "buildings on a mound" at 44 px.
- All 20 pins wear the same white dashed ring ("proposed"), so the strongest shape on every pin is identical.

## Decisions

1. Type is carried twice, by icon silhouette AND by ring colour, never by colour alone.
   - town: cottages, no ring (11 of 20 pins; the quiet default).
   - hub: castle, accent ring (`--joy-accent-primary`).
   - story dungeon: glowing rune circle, `--joy-status-danger-fg` ring.
   - optional instance: lantern gate, `--joy-status-info-fg` ring.
   - open activity: flagged peak, `--joy-status-success-fg` ring.
   The status tokens are used here as a categorical palette, the only four distinct hues the Joy tokens offer.
2. Dungeon icons sit on a `--joy-surface-sunken` disc so a 34 px icon reads on grass, forest and water.
3. "Proposed" = dashed ring in the type's colour, "decided/applied" = solid. Towns carry no ring, so their
   proposed state lives in the tooltip/aria-label and in one legend sentence. This removes the uniform white ring.
4. Legend chips repeat the exact ring + icon of the map pin.
5. No new colour literals: the label pill and focus ring move to Joy tokens too.
6. Icons are recut from the owner-approved symbol sheet 2; no new art.

## Not doing

Pin positions, new art, boss or hunting pins, animation beyond the existing hover scale.
