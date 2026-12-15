#!/usr/bin/env bash
set -uo pipefail

# =============================================================================
# integration.sh — Gate 2: the whole-release integration check.
#
# Run by ps-release-workflow `promote` from the _release worktree, immediately
# before the release branch is proposed to main. Gate 1 (ship) checks one
# feature; this checks the assembled release.
#
# Worktree-aware and self-provisioning: a freshly created _release worktree has
# no node_modules, so this installs dependencies before testing rather than
# failing on a missing binary.
#
# NOTE: this repo is a pnpm workspace (client, contracts)
# and its packages use the `workspace:*` protocol — `npm install` fails
# here with EUNSUPPORTEDPROTOCOL. Use pnpm at the root. `scripts/` is NOT part
# of the workspace and carries its own npm lockfile.
#
# Usage:
#   ./scripts/integration.sh              # full gate
#   ./scripts/integration.sh --no-install # assume deps are already installed
#   ./scripts/integration.sh --consumer-only # only the sibling-forge contract check
#
# Exit code: 0 only if every section passes; 1 if any section fails.
# =============================================================================

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

MAIN_ROOT="$(git worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')"
echo "📂 Gate 2 working tree: $REPO_ROOT"
[ -n "$MAIN_ROOT" ] && [ "$REPO_ROOT" != "$MAIN_ROOT" ] && \
  echo "   ↳ linked worktree (primary checkout: $MAIN_ROOT)"

RUN_INSTALL=1
CONSUMER_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --no-install) RUN_INSTALL=0 ;;
    --consumer-only) CONSUMER_ONLY=1 ;;
    -h|--help)
      awk '/^# ===/{n++} n>=1{sub(/^# ?/,""); print} n>=2{exit}' "$0"
      exit 0 ;;
    *) echo "❌ unknown flag: $arg (see --help)"; exit 2 ;;
  esac
done

SECTION_NAMES=()
SECTION_RESULTS=()

run_section() {
  local name="$1"; shift
  echo ""
  echo "======================================================================"
  echo "▶ $name"
  echo "======================================================================"
  if "$@"; then
    SECTION_NAMES+=("$name"); SECTION_RESULTS+=("PASS")
    echo "✅ $name — PASS"
  else
    SECTION_NAMES+=("$name"); SECTION_RESULTS+=("FAIL")
    echo "❌ $name — FAIL"
  fi
}

# --- Sections ----------------------------------------------------------------

# Workspace deps + the content-gate package, which lives outside the workspace.
# contracts must be BUILT, not just installed: workspace packages import
# @atlas/contracts from its dist/, so tsc reports phantom TS2307s without it.
deps_install() {
  command -v pnpm >/dev/null 2>&1 || { echo "pnpm not found — install it (corepack enable)"; return 1; }
  (cd "$REPO_ROOT" && pnpm install --frozen-lockfile) || return 1
  (cd "$REPO_ROOT/scripts" && CI=true pnpm install --frozen-lockfile --ignore-workspace) || return 1
  (cd "$REPO_ROOT/contracts" && pnpm run build)
}

server_rs_build() {
  export PATH="$HOME/.cargo/bin:$PATH"
  (cd "$REPO_ROOT/server-rs" && cargo build --release)
}

server_rs_tests() {
  export PATH="$HOME/.cargo/bin:$PATH"
  (cd "$REPO_ROOT/server-rs" && cargo test --locked)
}

# The ship bar: escalates orphan/unreachable content warnings to failures.
content_gate()  { node "$REPO_ROOT/scripts/check_content.mjs" --require-complete; }

# docs/story/story-graph.md is generated; a drifted graph means someone edited
# content without regenerating it.
graph_drift()   { node "$REPO_ROOT/scripts/gen_story_graph.mjs" --check; }

# Every content/spine/nodes/*.json `derived` block, plus the two surviving
# mirrors (maps/atlas-frontier.md front-matter and the server's generated
# mapDimensions.ts), is emitted from the spine; drift means someone hand-edited
# an emitted file or changed the spine without re-emitting (F-041 G-EMIT-DRIFT).
spine_emit_drift() { node "$REPO_ROOT/scripts/check_spine_emit.mjs" --check; }

# Plan E / spec §9.4: the seven canon walking distances measured against the
# hand-placed Tier-1 pins, BEFORE the generator. Soft-skips until the pinned
# layer exists.
canon_legs() { node "$REPO_ROOT/scripts/check_canon_legs.mjs"; }

# Plan E / spec §9.3: the whole-world digest — what replaces the freeze once
# coordinates are generated.
world_digest() { node "$REPO_ROOT/scripts/check_world_digest.mjs" --check; }

# Plan D: G-SLOT-STABLE. content/world/resolved/*.json is committed (D5) and
# is the ONLY file renderers read; a silent rebinding changes what is drawn
# with no reviewable diff anywhere else.
resolved_drift() { node "$REPO_ROOT/scripts/check_resolved.mjs" --check; }

# Plan D: how much of the prose's n-ary claim surface the relation layer
# models. ALWAYS exits 0 — a floor that fails the build would be gamed by
# writing thin relations; the manifest's coverageFloorPct miss prints LOW so
# the debt is visible on every run instead.
relation_coverage() { node "$REPO_ROOT/scripts/report_relation_coverage.mjs"; }

content_tests() { (cd "$REPO_ROOT/scripts" && npm test); }

explorer_smoke() { (cd "$REPO_ROOT" && node --test atelier/story-explorer/tests/*.test.mjs); }

art_forge_tests() { (cd "$REPO_ROOT" && node --test atelier/art-forge/tests/*.test.mjs); }

# Plan A: G-RENDER-LOCK replaces both `render-map.mjs --check` (which was
# never a byte comparison — it only ran the problems[] self-check) and
# check_map_render.mjs. One gate, one committed hash per artifact, with a
# unified diff printed on mismatch.
render_lock() { node "$REPO_ROOT/scripts/check_render_lock.mjs" --check; }

# Task 2 fix round 1 (F-051 completion plan): G-GEOMETRY-LOCK was committed
# with NOTHING checking it — `scripts/tests/geometry-exact.test.mjs` only
# READS content/spine/geometry-lock.json (fast, trusts it); nothing ever
# recomputed gridIntersectionArea against the committed lock to prove it is
# still true. That gap made a gridIntersectionArea regression invisible (the
# 5 live TIMED pairs all clip to 0, so the kernel's correctness on real
# nonzero geometry was never re-exercised), let in-tolerance drift accumulate
# forever under the 0.01 km² deviation floor, and made a post-redraw --write
# self-certifying. --check RECOMPUTES every one of the 138 real sibling
# pairs from scratch every run — same ~536 s single-threaded cost as the
# original --write bake (see task-2-report.md); there is no nodesHash
# short-circuit, because a short-circuit is exactly the "trust the lock
# without checking it" gap this section exists to close. That cost is why
# this lives in Gate 2 (once per release, not once per commit) and gets its
# own CI step with its own generous timeout — never inside the fast
# per-commit content-gate step.
geometry_lock() { node "$REPO_ROOT/scripts/check_geometry_lock.mjs" --check; }

# F-042 + world-fill Plan C: mapforge's own unit + parity suite (basin-sheet,
# atlas-sheet, raster, render-sheet) AND G-REPRO's three idempotence properties
# (atelier/mapforge/tests/repro.test.mjs) plus the promotion suite
# (tests/promote.test.mjs). No separate section: this glob already matches both
# files, and a duplicate section would pay G-REPRO's generations twice for a
# cosmetic row. The world gates (G-SEALAND, G-TRUNK-AREA, G-POI, G-ORDER,
# G-WORLD-BUDGET) land inside checkSpine(), which the content_gate section
# above already runs. The byte-parity member of this suite is gone — Plan A
# Task 12 deleted parity.test.mjs and moved that comparison to the render_lock
# section above. Glob form, not a directory arg — `node --test <directory>`
# fails on newer Node (ledger ruling, Task 1).
mapforge_tests() { node --test "$REPO_ROOT"/atelier/mapforge/tests/*.test.mjs; }

# F-052 Task 17: a REAL draft → publish → undo with the real tools, run in a
# THROWAWAY git worktree of this checkout (never this tree, never a shared dev
# server). Proves the publish only touches the snapshot set and the undo is
# byte-for-byte (clean tree afterwards), with G-RENDER-LOCK + G-EMIT-DRIFT green
# on both sides. Needs scripts/node_modules (deps_install above) and rsvg-convert.
map_builder_e2e() { REPO_ROOT="$REPO_ROOT" bash "$REPO_ROOT/atelier/map-builder/tests/e2e/publish-undo.sh"; }

# F-429: every sibling forge must accept this candidate's contract bundle. Forges are
# siblings of the PRIMARY checkout (never the parent of REPO_ROOT, which is .claude/worktrees from
# _release). A lock on the forge's freshly fetched origin/main that already carries our
# bundleSha256 passes; otherwise origin/main is synced to this HEAD in a throwaway
# worktree and the forge's own precheck must pass.
BUNDLE_SHA_PY='import json,re,sys; v=json.load(sys.stdin).get("bundleSha256"); sys.exit(1) if not isinstance(v,str) or not re.fullmatch("[0-9a-f]{64}",v) else print(v)'
forge_consumer_check() {
  local forge="$1" name svc_sha lock_sha tmp rc
  name="$(basename "$forge")"
  [ -d "$forge/.git" ] || [ -f "$forge/.git" ] || { echo "❌ $name: no checkout at $forge"; return 1; }
  svc_sha="$(python3 -c "$BUNDLE_SHA_PY" < "$REPO_ROOT/contracts/bundle-sha256.json")" \
    || { echo "❌ svc contracts/bundle-sha256.json has no 64-hex bundleSha256"; return 1; }
  git -C "$forge" fetch -q origin main || { echo "❌ $name: git fetch origin main failed"; return 1; }
  lock_sha="$(git -C "$forge" show origin/main:contracts.lock.json | python3 -c "$BUNDLE_SHA_PY")" \
    || { echo "❌ $name: origin/main contracts.lock.json has no 64-hex bundleSha256"; return 1; }
  if [ "$svc_sha" = "$lock_sha" ]; then
    echo "$name: origin/main contracts.lock.json bundleSha256 ${lock_sha:0:8} == svc ${svc_sha:0:8}"
    return 0
  fi
  echo "$name: lock ${lock_sha:0:8} != svc ${svc_sha:0:8}; checking origin/main against this HEAD"
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/gate2-$name.XXXXXX")"
  (
    trap 'git -C "$forge" worktree remove --force "$tmp" >/dev/null 2>&1; rm -rf "$tmp"' EXIT
    git -C "$forge" worktree add --detach "$tmp" origin/main >/dev/null || exit 1
    [ -d "$forge/node_modules" ] && ln -s "$forge/node_modules" "$tmp/node_modules"
    cd "$tmp" || exit 1
    ATLAS_WORLD_SVC_ROOT="$REPO_ROOT" node scripts/sync-contracts.mjs --source "$REPO_ROOT" --ref HEAD || exit 1
    ATLAS_WORLD_SVC_ROOT="$REPO_ROOT" ./scripts/precheck.sh --no-install
  ); rc=$?
  [ "$rc" -eq 0 ] || echo "❌ $name rejects this contract bundle (exit $rc)"
  return "$rc"
}

consumer_compat() {
  local siblings rc=0
  [ -n "$MAIN_ROOT" ] || { echo "❌ primary checkout unknown (git worktree list failed)"; return 1; }
  siblings="$(dirname "$MAIN_ROOT")"
  forge_consumer_check "$siblings/atlas-map-forge" || rc=1
  forge_consumer_check "$siblings/atlas-character-forge" || rc=1
  return "$rc"
}

# --- Execute -----------------------------------------------------------------
if [ "$CONSUMER_ONLY" -eq 1 ]; then
  run_section "contracts: consumer compatibility (map-forge + char-forge)" consumer_compat
  [ "${SECTION_RESULTS[0]}" = "PASS" ] && exit 0 || exit 1
fi
[ "$RUN_INSTALL" -eq 1 ] && run_section "deps: pnpm workspace + content-gate + contracts build" deps_install
run_section "server-rs: cargo build --release" server_rs_build
run_section "server-rs: cargo test --locked"  server_rs_tests
run_section "content: gate (--require-complete)" content_gate
run_section "content: story-graph drift"   graph_drift
run_section "content: canon-leg pre-flight"  canon_legs
run_section "content: world digest"          world_digest
run_section "content: spine emit drift (G-EMIT-DRIFT)" spine_emit_drift
run_section "content: resolved join (G-SLOT-STABLE)" resolved_drift
run_section "content: relation coverage (report)" relation_coverage
run_section "content: render lock (G-RENDER-LOCK)" render_lock
run_section "content: geometry lock (G-GEOMETRY-LOCK)" geometry_lock
run_section "content: mapforge test suite (incl. G-REPRO)" mapforge_tests
run_section "content: gate test suite"     content_tests
run_section "content: story-explorer smoke" explorer_smoke
run_section "art-forge: intake tests" art_forge_tests
run_section "map-builder: draft → publish → undo end-to-end" map_builder_e2e
run_section "contracts: consumer compatibility (map-forge + char-forge)" consumer_compat

# --- Summary -----------------------------------------------------------------
echo ""
echo "======================================================================"
echo " GATE 2 SUMMARY"
echo "======================================================================"
EXIT=0
for i in "${!SECTION_NAMES[@]}"; do
  printf ' %-4s  %s\n' "${SECTION_RESULTS[$i]}" "${SECTION_NAMES[$i]}"
  [ "${SECTION_RESULTS[$i]}" = "FAIL" ] && EXIT=1
done
echo "======================================================================"
if [ "$EXIT" -eq 0 ]; then
  echo "RESULT: GATE 2 PASS — release is integration-clean"
else
  echo "RESULT: GATE 2 FAILURES ABOVE ☝ — do not promote"
fi
exit "$EXIT"
