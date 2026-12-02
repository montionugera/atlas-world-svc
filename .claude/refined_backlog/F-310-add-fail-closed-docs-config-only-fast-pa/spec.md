# F-310: Fail-Closed Docs/Config-Only Fast Path in Gate 1 (`scripts/precheck.sh`)

## Problem
On `F-308` (only `.claude/team-org.json`, `.gitignore`, and `CLAUDE.md` changed), Gate 1 (`scripts/precheck.sh`) burned ~704s because `PIPELINE_CHAR_PATHS` includes `\.gitignore$`, triggering full `pipeline_char_section()` (Godot Mono probes + 361s `town-v3-slice-check.sh`) plus all TS/Node/Py sections.

## Goal
Add a fail-closed Docs/Config-Only Fast Path (`<5s`) to `scripts/precheck.sh` that runs lightweight targeted validators when EVERY changed path is strictly docs/config, while failing closed to full Gate 1 on any ambiguity, mixed diff, `PRECHECK_FULL=1`, or `art-source/LICENSES.md` edit.

## Invariants & Requirements
1. **F-174 Invariant Preserved First:** `ATLAS_SKIP_STUDIO=1` MUST still fail loudly (exit 1) even on a docs-only diff — never turn into a fast-path PASS.
2. **Test Mode & Plan Printing Preserved:** `ATLAS_PRECHECK_TEST_MODE=1` (`TEST_MODE=1`) and `--print-plan` remain unaffected.
3. **Diagnostic Selectors:**
   - `--print-docs-fastpath-selector`: reads changed paths from stdin, prints `FASTPATH` or `FULL`.
   - `--print-docs-fastpath-decision`: uses real `changed_paths()`, never honors `PRECHECK_FULL`, prints `FASTPATH` or `FULL`.
4. **Fail-Closed Activation Criteria (ALL must hold, else run full Gate 1):**
   - `PRECHECK_FULL != 1`
   - `TEST_MODE != 1`
   - `changed_paths()` succeeds and returns at least 1 non-empty path
   - EVERY changed path matches `^(\.gitignore|\.claude/team-org\.json|.*\.md)$`
   - NO changed path matches `^art-source/LICENSES\.md$`
5. **Fast-Path Execution (`<5s`):**
   - Print a clear banner listing matched files and skipped heavy sections.
   - If `$REPO_ROOT/.claude/team-org.json` exists:
     - Validate JSON syntax via `python3 -m json.tool "$REPO_ROOT/.claude/team-org.json" >/dev/null`.
     - If `$HOME/.claude/skills/wave-team/scripts/validate_org.py` exists, run `python3 "$HOME/.claude/skills/wave-team/scripts/validate_org.py" validate --repo-root "$REPO_ROOT" "$REPO_ROOT/.claude/team-org.json"`. Otherwise log a clear note that `validate_org.py` is unavailable in this environment (while `json.tool` still validated syntax).
   - If `.gitignore` is among the changed paths:
     - Run `node --test "$REPO_ROOT/scripts/tests/studio-pull.test.mjs"` (`<1s`) to guard `game-client/studio-cache/` leak protection.
   - Print `[gate-timing] total ${SECONDS}s` and exit `0` on pass or `1` on any failure.

## Acceptance Criteria
- [ ] `--print-docs-fastpath-selector` returns `FASTPATH` for `.claude/team-org.json`, `.gitignore`, `CLAUDE.md`, `.claude/refined_backlog/F-308/spec.md` and `FULL` for `art-source/LICENSES.md`, mixed diffs, or empty stdin.
- [ ] `--print-docs-fastpath-decision` uses real `changed_paths()` and ignores `PRECHECK_FULL=1`.
- [ ] Simulated `F-308` diff (`.claude/team-org.json` + `.gitignore` + `CLAUDE.md`) runs `scripts/precheck.sh` in `<5s` and exits `0` with fast-path banner.
- [ ] `ATLAS_SKIP_STUDIO=1` with docs-only diff exits non-zero (never fast-path PASS).
- [ ] `PRECHECK_FULL=1` bypasses fast path.
- [ ] Broken JSON in `.claude/team-org.json` fails fast path (exit non-zero).
- [ ] `.gitignore` missing `game-client/studio-cache/` fails fast path via `studio-pull.test.mjs` (exit non-zero).
- [ ] `art-source/LICENSES.md` edit returns `FULL` and does not take fast path.
- [ ] New test suite `scripts/tests/precheck-docs-fastpath.test.mjs` is wired into `pipeline_char_section()` and `PIPELINE_CHAR_PATHS`, and all existing + new precheck/studio-pull tests pass.
