# F-354 Plan

Lane: `tooling-tests` (`tests/test_l0_derived_map_pipeline.py` only; Audy §4 Preflight PASS WITH NOTES).

1. Replace `ROOT / ".claude" / "state" / "pytest-ev-250"` with `ROOT / "build" / "pytest-ev-250"` in `tests/test_l0_derived_map_pipeline.py`.
2. Replace `ROOT / ".claude" / "state" / "pytest-bp-250"` with `ROOT / "build" / "pytest-bp-250"` in `tests/test_l0_derived_map_pipeline.py`.
3. Verify `python3 -m pytest tests/test_l0_derived_map_pipeline.py -q` passes and creates no `.claude/state/` directory.
4. Verify `validate_org.py check-diff` passes for `tooling-tests`, commit, and `psrw ship --no-deploy`.
