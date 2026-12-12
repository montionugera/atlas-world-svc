# F-410 sandbox ground verification on 4.7.2

Follow the adjacent approved spec and the Audy 1dbaca9a verification brief. Work only in the claimed feature checkout. Only game-client/src/World/PlaytestSandboxVerify.cs may change.

1. Pin the signed Godot 4.7.2 Mono executable per command. Verify version, map identity, expected actors and clean baseline. Capture scripts/run_playtest.sh --verify and reproduce all four failures before editing.
2. Exercise the acceptance controls in a disposable copy. Validate actor nodes before access. Keep world frames consistent. Sample independently of measured Y. Distinguish walkable avatar ground from terrain-only mob spawn. Keep all original component and foot checks.
3. Run the sandbox and all negative controls against the final change. Require explicit failures for bad inputs and PASS for the unmodified runtime. Record each delta. Stop on actual runtime defects, unsupported floor context or missing evidence.
4. Run ./scripts/precheck.sh --no-install, check the scoped diff and provide logs for independent review. Commit the single verified file only. Do not ship, promote, alter the SDK or touch another checkout. Retain rollback via a scoped revert.
