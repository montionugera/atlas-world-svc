# F-314 critique — Hard Evidence UI

`/impeccable critique` run on 2026-12-03 against the five evidence surfaces:
- the World Map HUD pill and `#waEvidencePopover`
- the route/node inspector `<details>`
- the Town Map Visualizer panel
- the record page's `#recordEvidence` and its jump chip
- the Map Directory badges

It used two independent assessments:

- **A. Design review.** A fresh reviewer read the source and looked at six probe screenshots (desktop 1440×900, phone 375×812).
- **B. Deterministic detector.** `detect.mjs` ran on `01`, `02c`, `08` and `09`.

The browser overlay injection was skipped. The machine's swap was at 0.85, and `atlas_records_probe.mjs` already measures overlap, overflow, focus and target size in headless Chrome.

## Design health (Assessment A, before fixes)

| # | Heuristic | Score | Key issue |
|---|-----------|-------|-----------|
| 1 | Visibility of system status | 3 | status everywhere; no "verified when" |
| 2 | Match system / real world | 2 | raw role ids (`step4_roads`, `studio_record`) |
| 3 | User control and freedom | 3 | Esc returns focus; phone popover had no visible close |
| 4 | Consistency and standards | 2 | "Ref" / "Evidence" / "Hard Evidence"; three unlabelled hashes on one screen |
| 5 | Error prevention | 3 | read-only surface |
| 6 | Recognition over recall | 2 | meaning of shortened paths and hashes only in `title` |
| 7 | Flexibility and efficiency | 2 | only the path can be copied |
| 8 | Aesthetic and minimalist | 2 | Status and SHA rows repeat the pill |
| 9 | Error recovery | 3 | plain-word unavailable / copy-failed / no-check states |
| 10 | Help and documentation | 2 | nothing says what "Verified" promises |
| **Total** | | **24/40** | Acceptable: clean technical pass, partial personality fit |

## Anti-patterns verdict

- **Assessment A:** not AI slop (a plain token-based `<dl>`). The risk runs the other way: it reads like a database admin console, which `PRODUCT.md` lists as an anti-reference.
- **Assessment B:** 3 warnings, none added by F-314:
  - `dark-glow` at `01_shell_and_styles.html:1800`
  - `side-tab` at `08_catalog_and_3d_modal_views.js:2342` and `:2686`
  - The F-314 diff adds no `box-shadow` and no side borders, so these are deferred (see below).
- **Agreement:** the review's colour-literal concern matched `PRODUCT.md` principle 2. The first build used raw hex for the status colours, and that was fixed before this run's screenshots.

## What works

- One renderer (`renderEvidencePill` / `renderEvidenceBody` in `02c`) feeds all five surfaces.
- Status is carried by icon, word and colour together; the icons are `aria-hidden`.
- Empty, loading, unavailable and copy states are written in plain words, and the copy result is announced through `aria-live`.

## Priority issues and what was done

| Sev | Issue | Fix applied |
|-----|-------|-------------|
| P1 | Phone popover clipped past the right edge: `.wa-ev-popover{width:340px}` beat the mobile `left/right:8px` rule | `width: min(340px, calc(100% - 16px))`. The probe's drawer check now fails on `rect.right > innerWidth` or `rect.left < 0`, which is the check that missed this. |
| P1 | Record-page evidence rows ran together on phone: the `.record-gameplay` mobile grid set `gap: 0` and the dd margin was zeroed | `.ev-section.record-gameplay .ev-dl` keeps the two-column grid with an 8×14 px gap |
| P1 | Three unlabelled hashes on one screen | The HUD pill reads "Map"; the inspector pill sits inside its route card; the record jump chip's accessible name carries its status and sha |
| P2 | Raw role ids shown to the reader | `EV_ROLE` maps roles to "Record", "Painted map", "Base map", "Roads", …; the raw id stays in `title` |
| P2 | The "SHA-256" row showed only 8 characters | The row shows the full 64-character hash, wrapped. The probe compares the full hash. |
| P2 | Canonical path was both middle-ellipsised and `break-all` wrapped | The full path is shown, wrapped |
| A11y | Focus did not enter the dialog on open | The popover has `tabindex=-1` and receives focus on open; Esc still returns focus to the pill |
| A11y | The jump chip only scrolled, and its label hid the status | It focuses `#recordEvidence` (`tabindex=-1`); its label is "Jump to hard evidence: Verified, sha …" |
| Motion | The jump scroll ignored reduced motion | `behavior` is `auto` under `prefers-reduced-motion: reduce` |

## Persona red flags (Assessment A)

- **Owner on a phone from a deep link.** The clipped popover and the hover-only hash meaning were both fixed. The 44 px Copy button is still the loudest element in the panel: accepted, because it is the target-size floor.
- **Keyboard power user.** Focus now moves into the dialog. There is still no "copy full sha" button (deferred).
- **Screen reader.** The dialog now takes focus, the jump lands on the section, and role chips read as words.

## Deferred (not in F-314 scope)

- The three pre-existing detector warnings above. They are in code F-314 did not touch.
- A "Copy hash" button and a "verified at commit X" line. The second needs a decision on what "Verified" promises across commits; today it means the file still matches its indexed hash.
- On phone the popover (like the existing Layers popover, same geometry) can extend under the fixed music bar; it scrolls inside itself. Fix both together by capping the shared mobile popover height above `#zoneBgmDock`.
- Canonical paths now break after each `/` (`<wbr>`), not mid-word (from the post-fix visual check).
- The Status row duplicates the pill in the inspector `<details>`. It was kept, because the record page and popover need it.

## Questions to consider

1. Does the owner act on an 8-character hash at a glance, or should the glance be status-only with the hash one tap deeper?
2. Should a PASS recorded on an older commit still read "Verified"?

Not re-scored after the fixes. After the fixes, an independent visual check of the two phone screenshots and the probe (popover in viewport, full sha, focus, ≥44 px) are the evidence.
