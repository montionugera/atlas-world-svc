# F-310 Implementation Plan

1. **Add `docs_fastpath_paths_eligible()` and diagnostic CLI flags in `scripts/precheck.sh`:**
   - Define `docs_fastpath_paths_eligible()` right after `PIPELINE_CHAR_PATHS` / `--print-pipeline-char-selector`.
   - Wire `--print-docs-fastpath-selector` (stdin) and `--print-docs-fastpath-decision` (real `changed_paths()`, ignoring `PRECHECK_FULL`).
   - Add `precheck-docs-fastpath` to `PIPELINE_CHAR_PATHS` and to the `node --test` invocation inside `pipeline_char_section()`.
2. **Add `run_docs_fastpath()` and integrate into execution flow in `scripts/precheck.sh`:**
   - Invoke right after `PRINT_PLAN` exit and before `deps_install` / `contracts_build`, only when `TEST_MODE -eq 0`.
   - Enforce `ATLAS_SKIP_STUDIO=1` failure check BEFORE taking the fast path so F-174 invariant is preserved even on docs-only diffs.
   - Check `PRECHECK_FULL != 1`, `changed_paths()`, and `docs_fastpath_paths_eligible`.
   - On activation: print banner, validate `.claude/team-org.json` (`json.tool` + `validate_org.py` when present), run `studio-pull.test.mjs` when `.gitignore` changed, print summary + `[gate-timing] total ${SECONDS}s`, and exit `0` or `1`.
3. **Write `scripts/tests/precheck-docs-fastpath.test.mjs`:**
   - Unit tests for `--print-docs-fastpath-selector` and `--print-docs-fastpath-decision`.
   - Isolated git-repo fixture end-to-end tests for simulated `F-308` diff (`<5s`), `ATLAS_SKIP_STUDIO=1`, `PRECHECK_FULL=1`, broken `.claude/team-org.json`, `.gitignore` missing `game-client/studio-cache/`, and `art-source/LICENSES.md`.
4. **Verify & Review:**
   - Run `precheck-docs-fastpath.test.mjs`, `precheck-pipeline-char.test.mjs`, `precheck-parallel.test.mjs`, `studio-pull.test.mjs`.
   - Run independent code review via `invoke_subagent`, fix any findings, re-verify.
   - Commit and run `psrw ship --no-deploy` onto `release/1.37`.
