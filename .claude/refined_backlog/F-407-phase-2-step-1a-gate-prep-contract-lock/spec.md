---
title: "Phase 2 step 1A gate prep: contract lock mismatch, stair riser cap 0.22, claudeignore hygiene"
id: F-407
from_idea: I-495
status: refined
---

# 3-Repo Split Phase 2 Step 1A — Gate Prep (`CONTRACT_LOCK_MISMATCH`, Riser Cap `0.22`, `.claudeignore` Hygiene)

- **Task Key:** `TASK-ATLASWORLD-3-REPO-SPLIT-P2S1A`
- **Owner:** Gina (`#game-world`)
- **Target Repo:** `/Users/pasitnusso/workspace/repos/atlas-world-svc` (`psrw`: `idea -> refine -> claim -> ship --no-deploy` off `release/1.43`, `PSRW_MAX_WIP=5`, omit `PSRW_GATE_SLOTS`)
- **Dispatch Mode:** `--mode wave-team` (`Claude Code Sonnet 5.5`, `--max-turns 45`, `Max-Iterations: 2`)
- **3D Generation Credit Cost:** **`$0` (0 external credits)** — pure QA gate, validation script, and repo hygiene prep (no content/asset edits; Step 1B will ship scale data + 12-file contract bundle against this locked gate).
- **User-Visible Deliverable:** API (synced — internal-only QA Gate & Org Hygiene Prep)
- **Upstream-Gate-Proof:** `098eee60` (`release/1.42` merged to `main` via PR #55, 2/2 CI green; Phase 1 complete: `montionugera/atlas-character-forge @ 526bf1f` + `montionugera/atlas-map-forge @ 4dcb39f`, `spec-atlas-3-repo-split.md` `Audy-Preflight: PASS 6503057a`, Owner R0/R1 Approval `2026-12-10T23:19+07:00`).
- **Code-Feasibility:** `scripts/validate_studio_hierarchy.py:348`, `scripts/validate_studio_hierarchy.py:634`, `scripts/check_asset_manifest.mjs:824`, `scripts/check_content.mjs:417`, `scripts/check_content.mjs:4266`, `scripts/precheck.sh:848`, `.claude/team-org.json:251`.
- **Riskiest-Assumption:** Raising `validate_studio_hierarchy.py:348-352` (`max_stair_riser_meters` cap `0.18 -> 0.22`) while keeping `:634` node grass cap `<= 0.35` untouched so existing studio nodes stay green, and ensuring `check_asset_manifest.mjs` / `check_content.mjs` skip ONLY when `contractsBundleSha256` is absent while failing closed (`CONTRACT_LOCK_MISMATCH`) whenever `contractsBundleSha256` is declared (even if the bundle manifest file is missing).
- **Audy-Preflight:** PASS 25594db6

## Pipeline Reconciliation
- `docs/map-pipeline-checklist.md`: **Keep** (untouched).
- `/Users/pasitnusso/OpenBot/Shared/briefs/spec-atlas-3-repo-split.md` §3.2 & §4 Phase 2 Step 1A: **Lock QA gates first** (zero `qa_builder_mixing`, zero touches to `tools/town_pipeline_v3/` or `maro-clean`, zero collision with active user `feat/F-357`).

---

## 1. Lane Ownership (Strictly MECE per `.claude/team-org.json`)

### Lane 1 — `tooling-tests`
- **Owned Files:**
  - `scripts/validate_studio_hierarchy.py`
  - `scripts/check_asset_manifest.mjs`
  - `scripts/check_content.mjs`
  - `scripts/precheck.sh`
  - `tests/test_validate_studio_hierarchy.py`
  - `tests/contract-lock-gates.test.mjs` (new Node test suite)
- **Requirements:**
  1. **`scripts/validate_studio_hierarchy.py` + `tests/test_validate_studio_hierarchy.py`:** Raise the `max_stair_riser_meters` cap at `:348-352` from `0.18` to `0.22` (matching `walkable-contract` `stairRiserM.max: 0.22`). Add regression tests proving `0.22` passes and `0.23` fails. Keep `:634` per-node grass cap `<= 0.35` unchanged (`10` existing studio nodes use `0.24..0.30`).
  2. **`scripts/check_asset_manifest.mjs`:** Add `--contracts-bundle <path>` CLI flag (matching existing `--manifest` / `--keys` test flags, defaulting to the contracts bundle manifest JSON specified in `spec-atlas-3-repo-split.md` §3.1). Skip ONLY when `contractsBundleSha256` is absent on the manifest and all entries; whenever `contractsBundleSha256` IS declared (top-level or per-entry), verify exact equality against `bundleSha256` from the contracts bundle JSON, or fail closed with `CONTRACT_LOCK_MISMATCH` (including when the bundle JSON file is missing).
  3. **`scripts/check_content.mjs`:** Inside `checkMapkit(opts)` (`:4266`), accept optional `contractsBundlePath` defaulting to `join(repoRoot, "contracts", "bundle-sha256.json")` where `repoRoot = resolve(opts.contentRoot, "..")` (matching `:4269` for `manifest.json`, never hardcoded `ROOT`, so synthetic temp fixtures remain 100% hermetic). Skip ONLY when `contractsBundleSha256` is absent on a baked map JSON; whenever `contractsBundleSha256` IS declared, verify exact equality against `bundleSha256` or fail closed with `CONTRACT_LOCK_MISMATCH` (including when the bundle JSON file is missing).
  4. **`scripts/precheck.sh`:** Wire `node --test tests/contract-*.test.mjs` into `GROUP_node` + `SERIAL_PLAN` so Gate 1 automatically executes both `tests/contract-lock-gates.test.mjs` (Step 1A) and `tests/contract-scale-consistency.test.mjs` (Step 1B, which will also enforce `generate_contracts_bundle.mjs --check`) on every future `psrw ship`.
  5. **`tests/contract-lock-gates.test.mjs`:** Hermetic Node tests covering:
     - `check_asset_manifest.mjs` PASS when `contractsBundleSha256` absent; PASS when matching `--contracts-bundle`; FAIL (`CONTRACT_LOCK_MISMATCH`) on SHA mismatch; FAIL (`CONTRACT_LOCK_MISMATCH`) when `contractsBundleSha256` is declared but `--contracts-bundle` file is missing.
     - `checkMapkit` PASS when `contractsBundleSha256` absent; PASS when matching bundle; FAIL (`CONTRACT_LOCK_MISMATCH`) on SHA mismatch; FAIL (`CONTRACT_LOCK_MISMATCH`) when declared but bundle file is missing.

### Integrator Hygiene (Root)
- **Owned Files:**
  - `.claude/team-org.json`
  - `.claudeignore`
- **Requirements:**
  1. Add `".claudeignore"` to `integrator.owns` and to all lanes' `forbidden` arrays in `.claude/team-org.json` (matching `.gitignore`).
  2. Copy `/Users/pasitnusso/OpenBot/Shared/platform/atlas-world-svc.claudeignore` to `.claudeignore` at repo root.
  3. Verify `validate_org.py check-diff --org .claude/team-org.json --lane integrator --files .claude/team-org.json .claudeignore` exits `0`.

---

## 2. Verification & Ship Gate

1. `python3 -m pytest tests/test_validate_studio_hierarchy.py -v` (`0` failures).
2. `node --test tests/contract-lock-gates.test.mjs` (`0` failures).
3. `node scripts/check_asset_manifest.mjs` (`0` failures), `node scripts/check_content.mjs --only=spine` (`0` failures), `node --test scripts/tests/world-gates.test.mjs` (all green).
4. `validate_org.py check-diff` passes cleanly for `tooling-tests` and `integrator` (zero touches to `content/`, `contracts/`, `game-client/`, or `tools/town_pipeline_v3/`).
5. Run full Gate 1 via `psrw ship --no-deploy` (GitHub Actions budget fallback: run all CI commands + `psrw` Gate 1 locally; never pause for GHA).
6. **STOP before `psrw promote`** — hand off to **Audy §4 Result Audit**, then immediately run **Step 1B** (scale reconciliation + 12-file contracts bundle manifest + `tests/contract-scale-consistency.test.mjs`).

## Acceptance criteria

- [ ] `max_stair_riser_meters` 0.22 passes and 0.23 fails; the per-node grass cap 0.35 is unchanged.
- [ ] `check_asset_manifest.mjs` and `checkMapkit` skip only when `contractsBundleSha256` is absent; a mismatch or a missing bundle file fails with `CONTRACT_LOCK_MISMATCH`.
- [ ] Gate 1 runs `node --test tests/contract-*.test.mjs`.
- [ ] `.claudeignore` exists at the root, owned by the integrator lane and forbidden to the others.
