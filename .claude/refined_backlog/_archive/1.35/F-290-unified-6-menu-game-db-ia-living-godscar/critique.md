# F-290 Critique — Sidebar & Subview Bar Layout

- **Checked:** On `812x375` landscape mobile and `1280x800` desktop, `.subview-bar` with `flex-wrap: nowrap; overflow-x: auto;` stays strictly single-row (<= 56px), preventing the 26 archived pills from wrapping and clipping downstream map/3D toolbars (`B4`/`B7` probes).
- **Navigation:** `World` opens Living Godscar Open Map directly, `Open in World` on continent/district/node Record Pages routes cleanly to `/?tab=world`, and `switchTo` uses `history.pushState` + `popstate` sync so Browser Back stays inside the app.
