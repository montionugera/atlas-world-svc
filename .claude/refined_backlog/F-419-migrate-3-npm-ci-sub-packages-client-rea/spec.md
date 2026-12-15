---
title: "Migrate 3 npm ci sub-packages (client/react-client, scripts, atelier/asset-forge) to pnpm"
id: F-419
from_idea: I-508
status: refined
---

# I-508: Migrate 3 `npm ci` sub-packages (`client/react-client`, `scripts`, `atelier/asset-forge`) to `pnpm`

## Problem
`atlas-world-svc` still invokes `npm ci` separately in 3 sub-packages (`client/react-client`, `scripts/`, `atelier/asset-forge/`) inside `scripts/precheck.sh`, `scripts/integration.sh`, `scripts/epic-check.sh`, and `.github/workflows/ci.yml`, duplicating tarballs across worktrees and violating the Owner-locked `pnpm` default (`JOYMIFY_POLICY.md` §2).

## Why now
Urgent Owner directive (2026-12-14) to lock `pnpm` Joymify-wide and eliminate `npm ci` leaks across all repos.

## Proposed approach
Generate per-package `pnpm-lock.yaml` (`--ignore-workspace`, preserving fast independent CI jobs and avoiding `react-scripts` hoisting clashes with root `contracts/`) for `client/react-client`, `scripts/`, and `atelier/asset-forge/`, remove their `package-lock.json` files, and update `scripts/precheck.sh`, `scripts/integration.sh`, `scripts/epic-check.sh`, `scripts/test_all.sh`, `scripts/tests/e2e/atlas-*.e2e.mjs`, and `.github/workflows/ci.yml` to use `pnpm install --frozen-lockfile --ignore-workspace`.

## Acceptance criteria
- [ ] `client/react-client`, `scripts`, and `atelier/asset-forge` each have a committed `pnpm-lock.yaml`, zero `package-lock.json`, and install cleanly from the shared `pnpm` store via `CI=true pnpm install --frozen-lockfile --ignore-workspace`.
- [ ] Zero `npm ci` references remain in `scripts/` and `.github/workflows/ci.yml`.
- [ ] `client/react-client`, `scripts`, and `atelier/asset-forge` test suites and full Gate 1 (`scripts/precheck.sh`) pass in the `F-419` worktree with `HOLD #428` intact.
