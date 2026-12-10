# Clover South Gate Wave 4: live combat, mobs, ROOM_IDS, EntityKeys, Asset Studio wiring Implementation Plan

Source of truth: `~/OpenBot/Shared/briefs/atlas-clover-south-gate-w4.md` §2 (Audy-Preflight PASS `35b15fd0`). One worktree, slices in order, one commit per slice, `validate_org.py check-diff --lane <lane>` before each commit.

1. **contracts-web** — `contracts/content/mobs.json`: `warm_soot_puff`, `clover_dew_beetle`. Verify `cd contracts && npx tsc --noEmit && pnpm test`.
2. **content-docs** — `content/maps/clover-south-gate.json` spawnAreas (kiln_ash_terrace_puff, dew_basin_beetle, west_clover_meadow_beetle); `content/bestiary/bestiary.json` two entries. Verify `node scripts/check_content.mjs --only=spine && node scripts/check_world_digest.mjs --check`.
3. **server-rs** — `server-rs/src/content/map.rs` (ROOM_IDS, `terrain_zones_for_map`, load arm + embedded JSON), `server-rs/src/content/bestiary.rs` (118). Tests: room id, map load invariants, live sim combat/death/respawn. Verify `cargo check --all-targets --jobs 2 && cargo test --jobs 2`.
4. **godot-core** — `game-client/assets/manifest.json` two pull-only creature entries; `node scripts/studio-pull.mjs` sha256 match; anims read from the pulled GLBs.
5. **godot-char-battle** — `game-client/src/World/EntityKeys.cs` explicit mob keys + display names. Verify `dotnet build game-client/GameClient.csproj`.

Ship: Stage 1 Parity Guard + `precheck.sh` (Gate 1) + `psrw ship --no-deploy`; stop for Audy §4.
