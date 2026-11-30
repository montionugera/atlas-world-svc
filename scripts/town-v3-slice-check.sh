#!/usr/bin/env bash
# F-296 layers 1-3: plan and bake contract + controller cases + mutation cases for the Maro Bell v3 proof slice.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT="${TOWN_V3_GODOT:-$HOME/.local/bin/godot-bg}"
TOOLS="$ROOT/tools/town_pipeline_v3"
export TOWN_V3_PLAN="${TOWN_V3_PLAN:-maro_bell_v3_slice}"
LABEL="${TOWN_V3_CHECK_LABEL:-town-v3-slice-check}"
PLAN="$ROOT/game-client/assets/data/towns/$TOWN_V3_PLAN.json"
BAKED="$ROOT/game-client/assets/data/towns/$TOWN_V3_PLAN.baked.json"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
failed=0

note() { printf '%-58s %s\n' "$1" "$2"; }
drive() { "$GODOT" --headless --path "$ROOT/game-client" -s "$TOOLS/walk_cases_driver.gd" -- "$@" 2>&1; }

if (cd "$TOOLS" && python3 -m unittest -q test_town_v3 >"$WORK/contract.log" 2>&1); then
  note "a. plan + bake contract, plan + bake mutations" "PASS ($(grep -E '^Ran ' "$WORK/contract.log"))"
else
  note "a. plan + bake contract, plan + bake mutations" FAIL; cat "$WORK/contract.log"; failed=1
fi

if python3 "$TOOLS/town_v3.py" bake "$PLAN" "$BAKED" --verify >"$WORK/bake.log" 2>&1; then
  note "a. committed bake matches plan" PASS
else
  note "a. committed bake matches plan" FAIL; cat "$WORK/bake.log"; failed=1
fi

if ! dotnet build "$ROOT/game-client/GameClient.csproj" -nologo -v q >"$WORK/build.log" 2>&1; then
  note "   game-client C# build" FAIL; tail -20 "$WORK/build.log"; exit 1
fi

drive --cases="$BAKED" >"$WORK/slice.log"; rc=$?
grep -E '^(GROUP|FAIL|DRIVER)' "$WORK/slice.log" | sed 's/^/     /'
if [ "$rc" -eq 0 ] && grep -q '^DRIVER_RESULT GREEN' "$WORK/slice.log" && ! grep -q 'NOT_RUN' "$WORK/slice.log"; then
  note "b. controller cases on $TOWN_V3_PLAN (120 Hz)" PASS
else
  note "b. controller cases on $TOWN_V3_PLAN (120 Hz)" "FAIL (rc=$rc)"; tail -15 "$WORK/slice.log"; failed=1
fi

if ! python3 "$TOOLS/controller_mutants.py" "$BAKED" "$WORK/mutants" >"$WORK/mutants.list" || [ ! -s "$WORK/mutants.list" ]; then
  note "d. controller mutants" "FAIL (none generated)"; failed=1
fi
while read -r mutant group; do
  drive --cases="$mutant" --only="$group" >"$WORK/mutant.log"; rc=$?
  name="$(basename "$mutant" .json)"
  if [ "$rc" -ne 0 ] && grep -q "^GROUP $group .* RED" "$WORK/mutant.log"; then
    note "d. mutant $name -> $group" "RED as required"
  else
    note "d. mutant $name -> $group" "FAIL (stayed green, rc=$rc)"; failed=1
  fi
done <"$WORK/mutants.list"

if [ "$failed" -eq 0 ]; then echo "$LABEL: PASS"; else echo "$LABEL: FAIL"; fi
exit "$failed"
