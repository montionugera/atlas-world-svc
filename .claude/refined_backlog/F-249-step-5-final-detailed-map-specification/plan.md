# Step 5 Final Detailed Map Specification — Implementation Plan (`F-249`)

## Goal
Deliver the authoritative Step 5 Final Detailed Map Specification (`docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md`) grounded in verified `release/1.35` (`F-231`..`F-247`) data, covering Tiers 0–3, the 35-pin owner sign-off table, GPT balance gap resolutions, art direction, `#zoneBgmDock` (`F-247`) layout invariants, and Step 5 verification gates.

## Steps
1. **Verify `psrw` baseline & live `release/1.35` studio state:**
   - Capture `I-333`, author complete `spec.md` with testable `- [ ]` criteria, refine to `F-249`, explicitly run `psrw claim F-249`, and `psrw sync` `release/1.35` into `feat/F-249`.
   - Inspect `content/studio/{continents,districts,nodes,maps,canon}/`, `scripts/atlas_world_web/record_map.py`, `scripts/validate_studio_hierarchy.py`, `scripts/studio_world_governance.py`, `scripts/compile_world_maps.py`, and `scripts/probes/atlas_records_probe.mjs` to lock exact counts, coordinates, portal routes, and constraints.
2. **Author `docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md`:**
   - Document supersession delta vs `2026-10-25` and reconciliation vs `2026-10-20`, preserving stable `town-*` IDs/`map_id`s and using `F-245` canonical display names throughout.
   - Lock Section 1 preconditions (`11` districts, `43` C01 nodes, `18` `district_links`, `3` `transport_links`, `11` `legacy_portals`, `98` `playableMaps`, `226` `portalRoutingTable` entries, `35` painted markers, post-`F-246` `Lotus Kiln Rim` topology, `decisions.json`, 35-pin Owner Sign-Off Table, and GPT Balance Gap Resolution Plan + 5 non-story dungeon `level_range` sync contract).
   - Specify Tier 0 (Draft 5 -> 4K painterly upgrade, zero baked text/pins, 7 uniform `36x36px` SVG overlays, toggleable route/transport layers), Tier 1 (all 11 district tactical maps with `far_landmark` and `DANGER_GAP >= 8`), Tier 2 (`Maro Bell` M1–M6 + Prototype D `1.30m` reconciliation ADR, `Kilnwatch Bastion`, 5 race towns, 3 supporting towns), and Tier 3 (`9` dungeons + `3` `mystery` chapter boss sites).
   - Codify art direction (`03-15` references, banning the rejected ChatGPT atmosphere image), asset budgets, governance gates (`INV-01..07`, `GEO-01..13`, `GOV-01..10`, proposed `GEO-14..17`), post-`F-247` `#zoneBgmDock` compatibility, and Step 5 verification gates.
3. **Verify clean tree & run all Step 5 checks + Gate 1:**
   - Ensure zero stray `.html` sidecars (`rm -f docs/superpowers/specs/*.html .claude/refined_backlog/F-249-*/*.html`).
   - Run `node scripts/check_canon_names.mjs`.
   - Run `python3 scripts/validate_studio_hierarchy.py --check`.
   - Run `python3 scripts/compile_world_maps.py --check`.
   - Run `python3 scripts/studio_world_governance.py --check`.
   - Run `ATLAS_MAX_WORKERS=1 ./scripts/precheck.sh --no-install` and confirm `RESULT: GATE 1 PASS`.
   - Verify `git status --porcelain --untracked-files=all` and `--ignored=matching` show only intended `.md` files, then commit cleanly on `feat/F-249`.
