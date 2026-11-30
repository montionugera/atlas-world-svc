# F-290 Design Brief — 3-Menu Sidebar IA & Living Godscar Open Map Default

- **Goal:** Eliminate navigation clutter during the Map phase by consolidating the sidebar into 3 clean top-level entries (`Home`, `World`, `Archive`), making `World` open the Living Godscar Open Map directly, and keeping `.subview-bar` single-row horizontally scrollable so the 26 archived pills never wrap and push map toolbars off-screen on compact viewports (`812x375`).
- **Visual Direction:** Preserve the existing dark navy/gold Joymify Observatory theme and existing `.wa-*` map styles; only set `.subview-bar` to `flex-wrap: nowrap; overflow-x: auto;` with `flex: 0 0 auto;` on buttons.
