---
title: "Gate speedup A-C: cache probe bundles, trap Chrome SIGTERM orphans, and reuse viewports in explorer probes"
id: F-255
from_idea: I-351
status: refined
---

# Spec: Gate Speedup A–C — Probe Bundle Cache, Chrome SIGTERM Cleanup, and Viewport Reuse (`I-351`)

## Goal
Cut `precheck.sh` explorer UX + touch probe time from ~769s (~13 min) down to <= 300s (~5 min or better) without weakening a single assertion, and prevent headless Chrome orphan leaks on interrupt/timeout.

## Scope
1. **Fix A — `scripts/catalog_explorer_web.py` + `scripts/precheck.sh`:** When `ATLAS_BUNDLE_CACHE=1` (set only on `precheck.sh`'s throwaway probe server; live `:8788` stays uncached), memoize pre-encoded UTF-8 JSON bytes for `/api/bundle` and `/api/studio/perspectives` behind a `threading.Lock`.
2. **Fix B — `scripts/probes/atlas_zoom_drift_check.mjs`:**
   - Replace blind `await sleep(900)` in the F-158/F-247 legend/dock matrix by hoisting `mode` (`2d_svg`, `2d_ol`, `3d_map3d`) to the outer loop so `3d_map3d` Three.js scene is built ONCE instead of 5 times, and using a fast layout-settle poll.
   - Replace `await sleep(900)` at the OL ruler double-click check with a bounded poll (`ATLAS_OL_RULER_POINTS.length >= 2`) + `300ms` settle.
3. **Fix C — `scripts/probes/atlas_audit_lib.mjs`:** Trap `SIGINT`, `SIGTERM`, and `SIGHUP` to invoke `cleanup()` (`kill(-chrome.pid, 'SIGKILL')` + remove temp profile) before exiting so watchdog/interrupt kills never leak detached Chrome trees.
4. **Viewport Reuse — `scripts/probes/atlas_phone_touch_audit.mjs`:** Reuse a single tab across viewport widths in `B1` (`320/375/390/430`), `L3` (`1280x800` + `1440x900` per engine), and `L5` (`375x812` + `390x844`) via `Emulation.setDeviceMetricsOverride` + `settle`, keeping every assertion identical.

## Acceptance criteria
- [ ] All 19/19 assertions in `atlas_phone_touch_audit.mjs`, 103/103 in `atlas_records_probe.mjs`, and 0-fail verdict in `atlas_zoom_drift_check.mjs` pass.
- [ ] `atlas_audit_lib.mjs` traps `SIGINT`/`SIGTERM`/`SIGHUP` and cleans up its detached Chrome process group.
- [ ] `ATLAS_FORCE_EXPLORER_PROBES=1` Gate 1 (`ATLAS_MAX_WORKERS=1 psrw ship --no-deploy`) passes with measurable wall-clock speedup over the 769s baseline.
