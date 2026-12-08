# F-314 design brief — Hard Evidence UI

Shaped from the owner's coding brief (`OpenBot/Shared/briefs/atlas-world-gamedb-hard-evidence-refs.md`)
and `PRODUCT.md`. The coding brief names every surface and acceptance check, so it is the confirmed
input; no separate discovery round was run.

## 1. Feature summary

Every Game DB path (world map views and their routes, districts, nodes and transports; town maps;
catalog records; map directory cards) shows where its data comes from: the file on disk, its sha256,
the generator, the commit, and whether a derived check passed. It is for the owner checking that what
the tool shows is the current studio world, often on a phone from an agent's deep link.

## 2. Primary user action

Glance and trust: see "Verified" plus a short hash next to the thing being looked at, and open the
full reference (path, full sha, artifacts, checks) only when something looks off.

## 3. Design direction

- Restrained. Neutral surfaces from the existing shell; colour only for the three statuses, using
  the Joy status tokens (`--joy-status-success|warning|danger-fg/-bg`). No new colour literals.
- Scene: the owner at a desk, or on a phone in the evening, checking an agent's claim against the
  real files before accepting it. Calm, exact, dense.
- Anchors: GitHub's commit-status check row, a git blame gutter, Linear's issue metadata sidebar.
  Names and numbers first, decoration last.

## 4. Scope

Production fidelity, all five surfaces, desktop 1440 and phone 375, keyboard and screen reader.
Ships in 1.38 behind no flag.

## 5. Layout strategy

- Two levels everywhere: a compact pill (status mark + 8-char sha) that stays in view, and an
  expandable body (definition list) that is hidden until asked for.
- World map: the pill sits in the existing top-right HUD row before Layers; its body is a popover
  that shares the Layers popover's geometry and closes the other overlays.
- Inspector and town visualizer: a collapsed `<details>` at the bottom of the existing card, so the
  route or building facts keep first place.
- Record page: a "Hard Evidence" section after the content, with a jump chip in the eyebrow row.
- Map directory: one small badge per card, next to the existing canon/benchmark pill.

## 6. Key states

| State | What shows |
|---|---|
| Verified | ✓ green pill, "Verified · <sha8>"; verification rows say PASS |
| Unverified (`authored_unverified`) | amber ⚠ pill; the check row says PENDING, so the owner sees what was not proven |
| Missing | rose pill; the path still shows, the sha says "no hash" |
| Loading (map directory) | neutral "…" badge with an aria-label |
| Index unavailable | neutral "Evidence unavailable" badge with "reload to retry" |
| Long paths | middle-ellipsis in the pill/path row, full path in `title` and the Copy button |

## 7. Interaction model

- Pill: button, `aria-controls` the popover; Enter/Space opens; Esc closes and returns focus;
  outside tap closes; opening it closes Layers, menus, legend and inspector.
- `<details>`: native toggle, focus-visible ring on the summary.
- Copy: copies the full canonical path; an `aria-live` note says "Copied" or "Copy failed".
- Jump chip: anchor to `#recordEvidence`, smooth scroll (instant under reduced motion).

## 8. Content requirements

Labels: Status, Canonical, SHA-256, Layer, Generator, Commit, Artifacts, Verification.
Status words: "Verified", "Unverified", "Missing". Role chips use the role names the
payload carries (`studio_record`, `painted_art`, `step0_3`, ...). No table names or step numbers
in prose.

## 9. Recommended references

`harden.md` (states), `adapt.md` (phone), `audit.md` (focus and targets).

## 10. Open questions

None blocking. Decided: unverified towns and benchmark tiles show amber rather than hiding the badge.
