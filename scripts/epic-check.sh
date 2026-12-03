#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PATH="$HOME/.nvm/versions/node/v22.22.1/bin:$HOME/.local/share/fnm/aliases/default/bin:/opt/homebrew/bin:/usr/local/bin:$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
# shellcheck source=scripts/lib/cargo-target-dir.sh
source "$ROOT_DIR/scripts/lib/cargo-target-dir.sh"
# Each cargo call holds the shared-target lock only while it runs.
cargo() ( atlas_cargo_prepare "$ROOT_DIR" && command cargo "$@" )

check_e011() {
  echo "[epic-check] Verifying E-011 (First 10 Minutes POC — The First Light of Maro Bell)"
  node --test scripts/tests/poc-*.test.mjs
  cargo test --manifest-path server-rs/Cargo.toml poc_maro_10m
  ./scripts/godot-verify.sh ATLAS_VERIFY_POC_MARO_10M '^\[PocMaro10mVerify\] VERDICT PASS$'
}

check_e014() {
  echo "[epic-check] Verifying E-014 (Upgrade Modeling V2: Zero-Credit Humanoid & Creature 3D Pipeline + Godot QA Hardening)"
  ( cd "$ROOT_DIR/atelier/asset-forge" && npm test )
  node "$ROOT_DIR/atelier/asset-forge/validate.mjs" --manifest "$ROOT_DIR/game-client/assets/manifest.json"
  python3 "$ROOT_DIR/.agents/skills/godot-asset-integration/scripts/audit_godot_imports.py" --strict-3d
  "$ROOT_DIR/scripts/godot-verify.sh" ATLAS_VERIFY_PIPELINE_CHAR '^\[PipelineCharVerify\] VERDICT PASS$'
  echo "[epic-check] FAIL (fail-closed): E-014 Slice 3 pilot asset promotion (5-tier frost_wolf + H1/H3 pair in game-client/assets/) has not shipped yet." >&2
  return 1
}

if [[ "${PSRW_EPIC_ID:-}" == "E-014" || "${1:-}" == "E-014" ]]; then
  check_e014
  exit $?
fi

if [[ "${PSRW_EPIC_ID:-}" == "E-011" || "${1:-}" == "E-011" ]]; then
  check_e011
  echo "[epic-check] PASS — E-011 First 10 Minutes POC assertions verified."
  exit 0
fi

# A missing or renamed module must fail, rather than silently run zero tests.
run_modules() {
  local module listing
  for module in "$@"; do
    listing="$(cargo test --manifest-path server-rs/Cargo.toml --test it -- "${module}::" --list)"
    if ! grep -q "^${module}::.*: test$" <<<"$listing"; then
      echo "[epic-check] No tests found for ${module}" >&2
      return 1
    fi
    cargo test --manifest-path server-rs/Cargo.toml --test it -- "${module}::"
  done
}

echo "[epic-check] Verifying E-004 (One Continuous Open World: AOI, Sleeping Regions, World State Store, Restart Persistence, Border Ghosts, Authority Handoff)"
run_modules \
  sleeping_regions_test \
  world_state_store_test \
  region_restart_persistence_test \
  border_ghosts_test \
  authority_handoff_test

echo "[epic-check] Verifying E-007 (Combat Depth: Wind-up & Facing, Parry Cost, Aimed Ranged, Lingering Zones, DoT Statuses, Healing, Boss Scaling, Mob Variety, Companions)"
run_modules \
  mob_windup_facing_test \
  parry_cost_test \
  aimed_ranged_attacks_test \
  lingering_area_skills_test \
  dot_status_test \
  healing_in_fight_test \
  boss_tier_scaling_test \
  mob_attack_variety_test \
  companion_spawn_follow_test \
  companion_combat_respawn_test

echo "[epic-check] Verifying E-005 (Reward and Progression Loop: Experience & Levels, Item Catalogue, Loot Drops, Idempotent Grants, Inventory & Equipment, Weapon Switch & Skill Loadout, Death & Fast Travel, Currency & Vendor, Quests at Runtime)"
run_modules \
  experience_and_levels_test \
  minimal_item_catalogue_test \
  loot_drops_and_pickup_test \
  idempotent_grants_test \
  inventory_and_equipment_test \
  weapon_switch_and_skill_loadout_test \
  death_bind_and_travel_test \
  currency_and_vendor_test \
  quests_at_runtime_test

echo "[epic-check] Verifying E-008 (Social Play: Nearby & World Chat + Rate Limiting, Friends List & Presence, Parties & Shared Kill Credit, Find & Join Friends in the World)"
run_modules \
  nearby_and_world_chat_test \
  friends_list_test \
  parties_test \
  find_and_join_friends_test

echo "[epic-check] Verifying E-010 & Autonomous Product Owner Studio Pipeline (World History and Concept -> Continent -> District -> Town or Hunting Area)"

python3 scripts/run_world_pipeline.py --fast --auto-tune

rm -rf tests/__pycache__
git checkout -- scripts/__pycache__/ 2>/dev/null || true

check_e011

echo "[epic-check] PASS — All E-004, E-005, E-007, E-008, E-010, E-011, and Product Owner Self-Evaluation assertions verified."
