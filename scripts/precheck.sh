#!/usr/bin/env bash
set -uo pipefail

# =============================================================================
# precheck.sh — Gate 1: the per-feature check.
#
# Run by ps-release-workflow `ship`, TWICE: once from the feature worktree
# (verifying the code being shipped) and again from the _release worktree on the
# merged result. A failure on the second run rolls the merge back.
#
# Gate 1 checks ONE feature compiles and its unit tests pass. Gate 2
# (integration.sh) checks the assembled release, including the content gates and
# story-graph drift — deliberately NOT duplicated here, because Gate 1 runs on
# every ship and must stay fast.
#
# WHY `tsc --noEmit` IS A SEPARATE SECTION FROM THE JEST SUITE:
#   A green jest run does NOT prove the package compiles. `npm run build` is
#   tsc, which typechecks the whole project including src/tests/**; ts-jest
#   transpiles per file and CACHES, so a test file whose literals went stale
#   against a changed shared type is never re-checked. This bit for real on
#   2026-07-30 (F-019): jest reported 571 passed / 0 failed and the very next
#   docker build failed with three TS2741/TS2322 errors in a test file the suite
#   had just "passed". Never collapse these two sections into one.
#
# WHY contracts IS BUILT BEFORE ANYTHING ELSE:
#   contracts dist/ is built upfront, so workspace packages and tsc
#   never typecheck against stale or missing types.
#
# NOTE: this repo is a pnpm workspace (client, contracts)
# whose packages use the `workspace:*` protocol — `npm install` fails
# here with EUNSUPPORTEDPROTOCOL. Use pnpm at the root.
#
# Usage:
#   ./scripts/precheck.sh              # full gate
#   ./scripts/precheck.sh --no-install # assume deps are already installed
#   PRECHECK_FULL=1 ./scripts/precheck.sh  # never skip a section by change-detection
#
# SELECTIVE RUST: the server-rs section (cargo fmt/clippy/test, the slowest and
# most memory-hungry one) is SKIPPED when no changed path can affect it — see
# rust_relevant_change(). Changed paths use the shared gate base plus working
# tree and untracked files. An unavailable base, diff, or include scan runs
# the section to fail closed.
#
# PIPELINE CHARACTERS (F-174, split by F-320): three "pipeline char" sub-gates. Any
# path off the safe-list runs all three (PRECHECK_FULL=1 forces them; a SKIP in a full run FAILS the gate):
#   manifest_hygiene_gate  manifest clip gate, pull-only asset checks, asset-forge suite
#   godot_char_env_probes  the Godot probes on the pinned mono build
#   town_v3_slice_gate     town v3 bake --verify + town-v3-slice-check.sh
# --print-sub-gates (stdin paths) shows the routing. Asset Studio runs on this machine, so it never skips the
# studio: cold cache + unreachable studio, a refused token, or ATLAS_SKIP_STUDIO=1 all FAIL.
# Only ci.yml sets the skip, with a ::warning:: line. ATLAS_GODOT_MONO overrides the binary.
#
# Exit code: 0 only if every section passes; 1 if any section fails.
# =============================================================================

# One base for every selective gate. Errors must cause callers to run the gate.
gate_base() {
  local base="${PSRW_GATE_BASE:-}" branch subject previous rel
  if [ -z "$base" ]; then
    branch=$(git symbolic-ref --quiet --short HEAD) || return 1
    subject=$(git log -1 --format=%s HEAD) || return 1
    if [[ "$branch" == release/* ]] && [[ "$subject" =~ ^merge\ feat/.*\ into\ release/ ]]; then
      previous=$(git log --first-parent --format='%H %s' HEAD^1 -- 2>/dev/null | awk '$2 == "merge" && $3 ~ /^feat\// && $4 == "into" && $5 ~ /^release\// { print $1; exit }') || return 1
      if [ -n "$previous" ]; then base="$previous"; else base=$(git merge-base HEAD origin/main) || return 1; fi
    else
      rel=""
      if [ -f .release.json ]; then
        rel=$(node -e 'const r=require("./.release.json"); if (r.in_progress && r.version) console.log("release/" + r.version)' 2>/dev/null) || return 1
      fi
      if [ -n "$rel" ] && git rev-parse -q --verify "$rel^{commit}" >/dev/null; then
        base=$(git merge-base HEAD "$rel") || return 1
      else
        base=$(git merge-base HEAD origin/main) || return 1
      fi
    fi
  fi
  git rev-parse -q --verify "$base^{commit}"
}

changed_paths() {
  local base head changed
  base=$(gate_base) || return 1
  head=$(git rev-parse --verify HEAD) || return 1
  [ "$base" != "$head" ] || return 1
  changed=$( { git -c core.quotePath=false diff --name-only --no-renames "$base" -- &&
    git -c core.quotePath=false ls-files --others --exclude-standard; } ) || return 1
  [ -n "$changed" ] || return 1
  printf '%s\n' "$changed"
}

# Resolve all literal Rust includes dynamically. Non-literal or malformed macros
# cannot be classified safely, so a failed scan makes the Rust gate run.
rust_embedded_paths() {
  python3 - "$REPO_ROOT" <<'PYSCAN'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1]).resolve()
crate = root / 'server-rs'
try:
    paths = set()
    # every .rs in the crate (src, tests, benches, examples, build.rs), never build output
    sources = [p for p in crate.rglob('*.rs') if not p.relative_to(crate).parts[0].startswith('target')]
    if not sources:
        raise ValueError('no Rust sources')
    macro = re.compile(r'\binclude_(?:str|bytes)!\s*([({\[])')
    literal = re.compile(r'\s*"([^"\\\n]+)"\s*,?\s*([)}\]])')
    closing = {'(': ')', '{': '}', '[': ']'}
    for source in sources:
        text = source.read_text(encoding='utf-8')
        for match in macro.finditer(text):
            arg = literal.match(text, match.end())
            if not arg or arg.group(2) != closing[match.group(1)]:
                raise ValueError('non-literal include')
            path = (source.parent / arg.group(1)).resolve().relative_to(root)
            paths.add(path.as_posix())
    if not paths:
        raise ValueError('no includes')
    print('\n'.join(sorted(paths)))
except (OSError, UnicodeError, ValueError):
    sys.exit(1)
PYSCAN
}

# server-rs also READS content at runtime (e.g. format!("../content/maps/{id}.json"),
# resolved from the server-rs/ cwd). Every `content/` token in a crate source is reduced
# to the directory prefix before its first placeholder; a dynamic base (`{root}/content/`)
# cannot be reduced, so the scan fails and the Rust gate runs.
rust_runtime_prefixes() {
  python3 - "$REPO_ROOT" <<'PYSCAN'
import pathlib, posixpath, re, sys
root = pathlib.Path(sys.argv[1]).resolve()
crate = root / 'server-rs'
try:
    sources = [p for p in crate.rglob('*.rs') if not p.relative_to(crate).parts[0].startswith('target')]
    if not sources:
        raise ValueError('no Rust sources')
    token = re.compile(r'[^\s"\'`(){},;<>|]*content/[^\s"\'`(){},;<>|]*')
    prefixes = set()
    for source in sources:
        text = source.read_text(encoding='utf-8')
        for m in token.finditer(text):
            if m.start() > 0 and text[m.start() - 1] == '}':
                raise ValueError('dynamic base before content/')
            tok = m.group(0).rstrip('.:')
            if '$' in tok or '%' in tok:
                raise ValueError('placeholder in token')
            # a path is relative to the server-rs cwd (runtime) or to the source file (include_*)
            found = False
            for base in (crate, source.parent):
                rel = posixpath.normpath(posixpath.join(base.relative_to(root).as_posix(), tok))
                if rel == '..' or rel.startswith('../'):
                    continue
                prefixes.add(rel + ('/' if tok.endswith('/') else ''))
                found = True
            if not found:
                raise ValueError('prefix escapes the repo')
    print('\n'.join(sorted(prefixes)))
except (OSError, UnicodeError, ValueError):
    sys.exit(1)
PYSCAN
}

rust_paths_relevant() {
  local paths="$1" embedded prefixes path prefix
  embedded=$(rust_embedded_paths) || return 0
  prefixes=$(rust_runtime_prefixes) || return 0
  while IFS= read -r path; do
    case "$path" in server-rs/*|.dockerignore|scripts/precheck.sh|scripts/tests/server-rs-docker-context.test.mjs) return 0 ;; esac
    if printf '%s\n' "$embedded" | grep -Fx -- "$path" >/dev/null; then return 0; fi
    while IFS= read -r prefix; do
      [ -n "$prefix" ] || continue
      case "$path" in "$prefix"*) return 0 ;; esac
    done <<< "$prefixes"
  done <<< "$paths"
  return 1
}

# Local Node must be >= the CI pin (.release.json nodeMajor); newer only warns.
# PRECHECK_NODE_MAJOR overrides `node -v` so tests can drive both paths.
check_node_pin() {
  local root="${1:-.}" pin have
  pin=$(node -e 'console.log(require(process.argv[1]).nodeMajor)' "$root/.release.json" 2>/dev/null) || pin=""
  [[ "$pin" =~ ^[0-9]+$ ]] || { echo "⚠️  node pin: no nodeMajor in $root/.release.json, skipping Node check"; return 0; }
  have="${PRECHECK_NODE_MAJOR:-$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null)}"
  [[ "$have" =~ ^[0-9]+$ ]] || { echo "❌ node pin: cannot read local Node version (is node on PATH?)"; return 1; }
  if [ "$have" -lt "$pin" ]; then
    echo "❌ Node $have is older than the CI pin $pin (.release.json nodeMajor). Switch to Node >= $pin (e.g. 'nvm use $pin' or 'fnm use $pin') and rerun."
    return 1
  fi
  [ "$have" -gt "$pin" ] && echo "⚠️  Node $have is newer than the CI pin $pin (.release.json nodeMajor); byte gates are pinned to $pin, so a CI-only failure is possible."
  return 0
}

# Soft reminder only: always returns 0.
promote_reminder() {
  local root="${1:-.}" count
  count=$(node -e '
    const fs = require("fs"), root = process.argv[1];
    const rel = JSON.parse(fs.readFileSync(root + "/.release.json", "utf8"));
    const cat = JSON.parse(fs.readFileSync(root + "/.claude/refined_backlog/_catalog.json", "utf8"));
    if (!rel.in_progress || !rel.version) process.exit(0);
    console.log(cat.filter(f => f.status === "shipped" && f.release_version === rel.version).length + " " + rel.version);
  ' "$root" 2>/dev/null) || return 0
  [ -n "$count" ] || return 0
  if [ "${count%% *}" -ge 8 ]; then
    echo "💡 release/${count#* } has ${count%% *} shipped features (>= 8): consider 'psrw promote' before the backlog grows further. (non-blocking)"
  fi
  return 0
}

# Small diagnostic interfaces also exercise the real selector in tests.
if [ "${1:-}" = "--check-node-pin" ]; then check_node_pin "${2:-.}"; exit $?; fi
if [ "${1:-}" = "--promote-reminder" ]; then promote_reminder "${2:-.}"; exit $?; fi
if [ "${1:-}" = "--print-gate-base" ]; then gate_base; exit $?; fi
if [ "${1:-}" = "--print-changed-paths" ]; then changed_paths; exit $?; fi
if [ "${1:-}" = "--print-rust-decision" ]; then
  # End-to-end selector (changed paths -> Rust relevance), never honouring PRECHECK_FULL.
  REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  cd "$REPO_ROOT" || exit 1
  if paths="$(changed_paths)" && ! rust_paths_relevant "$paths"; then echo SKIP; else echo RUN; fi
  exit 0
fi
if [ "${1:-}" = "--print-rust-selector" ]; then
  REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  paths=$(cat) || exit 1
  if rust_paths_relevant "$paths"; then echo RUN; else echo SKIP; fi
  exit 0
fi

# F-174 / F-320: the pipeline-character work runs as three sub-gates.
# F-429: fail-closed routing. A sub-gate skips only when EVERY changed path is on the safe-list
# (*.md, docs/*, .claude/*); any other path, known or not, runs all three.
SUB_GATE_SAFE_PATHS='^(.*\.md|docs/.*|\.claude/.*)$'
PIPELINE_SUB_GATES="manifest_hygiene_gate godot_char_env_probes town_v3_slice_gate"

# sub_gate_selected <sub-gate> <paths>: path routing only (PRECHECK_FULL is the caller's job).
# No `grep -v | grep -q` pipes: under pipefail an early grep -q exit can SIGPIPE the filter and read as SKIP.
sub_gate_selected() {
  case "$1" in
    manifest_hygiene_gate)
      # Never skipped: check (W) studio-cache leak scan and the LICENSES policy, whatever the extension.
      grep -qiE '^game-client/studio-cache/|^art-source/licenses\.md$' <<<"$2" && return 0 ;;
    godot_char_env_probes|town_v3_slice_gate) ;;
    *) echo "❌ unknown sub-gate: $1" >&2; return 2 ;;
  esac
  grep -qvE "^$|$SUB_GATE_SAFE_PATHS" <<<"$2"
}
case "${1:-}" in
  --print-manifest-hygiene-selector|--print-godot-char-env-selector|--print-town-v3-selector|--print-pipeline-char-selector)
    paths=$(cat) || exit 1
    case "$1" in
      --print-manifest-hygiene-selector) gates=manifest_hygiene_gate ;;
      --print-godot-char-env-selector) gates=godot_char_env_probes ;;
      --print-town-v3-selector) gates=town_v3_slice_gate ;;
      *) gates=$PIPELINE_SUB_GATES ;;
    esac
    for g in $gates; do if sub_gate_selected "$g" "$paths"; then echo RUN; exit 0; fi; done
    echo SKIP; exit 0 ;;
  --print-sub-gates)
    # Routing as Gate 1 applies it, PRECHECK_FULL included: one "<sub-gate>=YES|NO" line each.
    paths=$(cat) || exit 1
    for g in $PIPELINE_SUB_GATES; do
      if [ "${PRECHECK_FULL:-0}" = "1" ] || sub_gate_selected "$g" "$paths"; then echo "$g=YES"; else echo "$g=NO"; fi
    done
    exit 0 ;;
esac

# F-310: fail-closed docs/config-only fast path selector.
# Eligible only when at least one path is present, EVERY path is .claude/team-org.json
# or a pure repo *.md (excluding .md files read by Gate 1: art-source/LICENSES.md,
# content/**, game-client/studio-cache/** (check W), combat-lab spec, and any server-rs Rust include). F-429: .gitignore takes
# full Gate 1, where manifest hygiene runs the studio-cache guard (studio-pull.test.mjs).
docs_fastpath_paths_eligible() {
  local paths="$1" path lower count=0
  local allow_re='^(\.claude/team-org\.json|.*\.md)$'
  [ -n "$paths" ] || return 1
  while IFS= read -r path || [ -n "$path" ]; do
    [ -n "$path" ] || continue
    count=$((count + 1))
    case "$path" in
      ./*|content/*) return 1 ;;
    esac
    lower=$(printf '%s' "$path" | tr '[:upper:]' '[:lower:]')
    case "$lower" in
      game-client/studio-cache/*|\
      art-source/licenses.md|\
      docs/superpowers/decisions/2026-10-18-e004-world-model-decision.md|\
      docs/superpowers/specs/2026-07-30-combat-stat-model-design.md)
        return 1 ;;
    esac
    if [[ ! "$path" =~ $allow_re ]]; then
      return 1
    fi
  done <<< "$paths"
  [ "$count" -gt 0 ] || return 1
  if [ -n "${REPO_ROOT:-}" ] && [ -d "$REPO_ROOT/server-rs" ]; then
    if rust_paths_relevant "$paths"; then
      return 1
    fi
  fi
  return 0
}
if [ "${1:-}" = "--print-docs-fastpath-decision" ]; then
  REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  cd "$REPO_ROOT" || exit 1
  if paths="$(changed_paths)" && docs_fastpath_paths_eligible "$paths"; then echo FASTPATH; else echo FULL; fi
  exit 0
fi
if [ "${1:-}" = "--print-docs-fastpath-selector" ]; then
  REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  paths=$(cat) || exit 1
  if docs_fastpath_paths_eligible "$paths"; then echo FASTPATH; else echo FULL; fi
  exit 0
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Cap worker concurrency across Jest, Cargo, Node test runners, and pnpm to
# prevent OOM freezes on developer laptops when Gate 1 runs.
export ATLAS_MAX_WORKERS="${ATLAS_MAX_WORKERS:-2}"
export ATLAS_CARGO_JOBS="${ATLAS_CARGO_JOBS:-$ATLAS_MAX_WORKERS}"
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-$ATLAS_CARGO_JOBS}"
export RAYON_NUM_THREADS="${RAYON_NUM_THREADS:-$ATLAS_MAX_WORKERS}"
export NODE_OPTIONS="${NODE_OPTIONS:---max-old-space-size=2048}"

MAIN_ROOT="$(git worktree list --porcelain 2>/dev/null | awk 'NR==1{print $2}')"
check_node_pin "$REPO_ROOT" || exit 1
echo "📂 Gate 1 working tree: $REPO_ROOT (max workers: $ATLAS_MAX_WORKERS)"
promote_reminder "$REPO_ROOT"
[ -n "$MAIN_ROOT" ] && [ "$REPO_ROOT" != "$MAIN_ROOT" ] && \
  echo "   ↳ linked worktree (primary checkout: $MAIN_ROOT)"

RUN_INSTALL=1
PRINT_PLAN=0
for arg in "$@"; do
  case "$arg" in
    --print-plan) PRINT_PLAN=1 ;;
    --no-install) RUN_INSTALL=0 ;;
    -h|--help)
      awk '/^# ===/{n++} n>=1{sub(/^# ?/,""); print} n>=2{exit}' "$0"
      exit 0 ;;
    *) echo "❌ unknown flag: $arg (see --help)"; exit 2 ;;
  esac
done

SECTION_NAMES=()
SECTION_RESULTS=()
GROUP_NAME=""
GROUP_RES=""      # set inside a parallel group: file receiving "RESULT<TAB>name" lines
SKIP_REASON=""

# stop_walk <pid>: SIGSTOP the pid BEFORE listing its children, then recurse, printing every
# pid it froze. A frozen process cannot fork, so nothing spawned mid-walk escapes the list
# (a plain snapshot-then-TERM missed children forked between the two; I-251/F-171).
stop_walk() { local c; kill -STOP "$1" 2>/dev/null || return 0; echo "$1"; for c in $(pgrep -P "$1" 2>/dev/null); do stop_walk "$c"; done; }
# pgid_of <pid>: the pid's process group id (empty when the pid is gone).
pgid_of() { ps -o pgid= -p "$1" 2>/dev/null | tr -d ' '; }
# kill_tree <pid>...: freeze each whole tree, TERM it, CONT it (so the TERM is delivered and
# nothing is left stopped), then KILL what is left. A pid that leads its own process group
# (each group runner starts under `set -m`) is also frozen and killed AS A GROUP, which
# catches children re-parented away from the tree when a mid-tree process exits (F-173).
# Never group-signals the caller's own process group. Always returns 0.
kill_tree() {
  local all="" leaders="" p own
  own=$(pgid_of $$)
  for p in "$@"; do
    [ -n "$p" ] || continue
    if [ "$(pgid_of "$p")" = "$p" ] && [ "$p" != "$own" ]; then
      kill -STOP -- "-$p" 2>/dev/null && leaders="$leaders -$p"
    fi
    all="$all $(stop_walk "$p")"
  done
  [ -n "${all// /}${leaders// /}" ] || return 0
  # shellcheck disable=SC2086
  { kill -TERM -- $leaders $all; kill -CONT -- $leaders $all; } 2>/dev/null; sleep 1; kill -9 -- $leaders $all 2>/dev/null
  return 0
}

# A section function returns 77 to ask for a visible SKIP (reason in SKIP_REASON).
SKIP_RC=77
run_section() {
  local name="$1"; shift
  local start=$SECONDS result rc icon
  echo ""
  echo "----------------------------------------------------------------------"
  echo "▶ $name"
  echo "----------------------------------------------------------------------"
  SKIP_REASON=""
  [ -n "$GROUP_RES" ] && echo "[group $GROUP_NAME] ▶ $name" >&3
  "$@"; rc=$?
  if [ "$rc" -eq 0 ]; then
    result=PASS; echo "✅ $name — PASS"
  elif [ "$rc" -eq "$SKIP_RC" ]; then
    result=SKIP; echo "⏭  $name — SKIP ($SKIP_REASON)"
    echo "[gate-skip] $name ${SKIP_REASON:-no reason given}"
  else
    result=FAIL; echo "❌ $name — FAIL"
  fi
  if [ -n "$GROUP_RES" ]; then
    printf '%s\t%s\n' "$result" "$name" >> "$GROUP_RES"
    case "$result" in PASS) icon="✅" ;; SKIP) icon="⏭ " ;; *) icon="❌" ;; esac
    echo "[group $GROUP_NAME] $icon $name $((SECONDS - start))s" >&3
  else SECTION_NAMES+=("$name"); SECTION_RESULTS+=("$result"); fi
  echo "[gate-timing] $name $((SECONDS - start))s"
}

# 0 = run rust_gates; 1 = safe to skip. Echoes the reason.
rust_relevant_change() {
  if [ "${PRECHECK_FULL:-0}" = "1" ]; then echo "PRECHECK_FULL=1"; return 0; fi
  local paths
  if ! paths="$(changed_paths)"; then echo "diff unavailable — running to be safe"; return 0; fi
  if rust_paths_relevant "$paths"; then echo "Rust input changed or include scan unavailable"; return 0; fi
  echo "no rust-relevant path changed"; return 1
}

# --- Sections ----------------------------------------------------------------

# A fresh feature worktree has no node_modules at all.
#
# client/react-client needs a SEPARATE npm install. pnpm-workspace.yaml lists
# 'client', but there is no client/package.json — the real app sits one level
# down at client/react-client/ with its own pnpm-lock.yaml, and appears
# nowhere in the root pnpm-lock.yaml. So the root pnpm install does not touch it
# and `react-scripts` is simply absent. Same situation as scripts/, which
# integration.sh installs the same way (--ignore-workspace reuses the global
# pnpm store without walking up to the root pnpm-workspace.yaml).
deps_install() {
  command -v pnpm >/dev/null 2>&1 || { echo "pnpm not found — run: corepack enable"; return 1; }
  if [ ! -d "$REPO_ROOT/node_modules/.pnpm" ]; then
    (cd "$REPO_ROOT" && CI=true pnpm install --frozen-lockfile --network-concurrency "$ATLAS_MAX_WORKERS" --child-concurrency "$ATLAS_MAX_WORKERS") || return 1
  fi
  if [ -f "$REPO_ROOT/client/react-client/package.json" ] && [ ! -x "$REPO_ROOT/client/react-client/node_modules/.bin/react-scripts" ]; then
    (cd "$REPO_ROOT/client/react-client" && CI=true pnpm install --frozen-lockfile --ignore-workspace --network-concurrency "$ATLAS_MAX_WORKERS" --child-concurrency "$ATLAS_MAX_WORKERS") || return 1
  fi
  if [ -f "$REPO_ROOT/scripts/package.json" ] && [ ! -d "$REPO_ROOT/scripts/node_modules/js-yaml" ]; then
    (cd "$REPO_ROOT/scripts" && CI=true pnpm install --frozen-lockfile --ignore-workspace --network-concurrency "$ATLAS_MAX_WORKERS" --child-concurrency "$ATLAS_MAX_WORKERS") || return 1
  fi
}

# Must run before any typecheck; see the header note.
contracts_build() { (cd "$REPO_ROOT/contracts" && pnpm run build); }
contracts_tests() { (cd "$REPO_ROOT/contracts" && pnpm exec jest --maxWorkers="$ATLAS_MAX_WORKERS"); }


# Rust server-rs quality gate (fmt, clippy, unit tests)
rust_gates() {
  if [ ! -d "$REPO_ROOT/server-rs" ]; then
    SKIP_REASON="no server-rs on this branch"
    return "$SKIP_RC"
  fi
  export PATH="$HOME/.cargo/bin:$PATH"
  # One target for the primary checkout and every worktree (F-316); see
  # scripts/lib/cargo-target-dir.sh for the lock and the dep-info scrub.
  # shellcheck source=scripts/lib/cargo-target-dir.sh
  source "$REPO_ROOT/scripts/lib/cargo-target-dir.sh"
  (
    atlas_cargo_prepare "$REPO_ROOT" || exit 1
    echo "🦀 Checking Rust server-rs formatting, lints, and tests (target: $CARGO_TARGET_DIR, jobs: $ATLAS_CARGO_JOBS)..."
    # cargo test, not nextest: measured on F-170 (research.md) nextest was no
    # faster here (12.3 s vs 11.0 s at 2 jobs), and one runner keeps Gate 1 the
    # same on every machine.
    cd "$REPO_ROOT/server-rs" && cargo fmt --check && cargo clippy --jobs "$ATLAS_CARGO_JOBS" --all-targets -- -D warnings &&
      cargo test --jobs "$ATLAS_CARGO_JOBS" -- --test-threads="$ATLAS_CARGO_JOBS"
  ) || return
  (cd "$REPO_ROOT" && node --test scripts/tests/server-rs-docker-context.test.mjs)
}

# Selective wrapper: SKIP (rc 77) when no changed path can reach server-rs.
rust_section() {
  local reason
  if reason="$(rust_relevant_change)"; then
    echo "🦀 server-rs gate: $reason"
    rust_gates
  else
    SKIP_REASON="$reason; PRECHECK_FULL=1 to force"
    return "$SKIP_RC"
  fi
}


# The react-client suite. This used to run only via scripts/test_all.sh, which
# nothing called — so it gated nothing. CI=true makes react-scripts run once and
# exit instead of dropping into interactive watch (which would hang the gate).
# Skipped cleanly on branches without the client, same as combat_lab.
client_tests() {
  if [ ! -f "$REPO_ROOT/client/react-client/package.json" ]; then
    SKIP_REASON="no client/react-client on this branch"
    return "$SKIP_RC"
  fi
  # Distinguish "deps missing" from "tests failed" — react-scripts absent shows
  # up as a bare `command not found`, which reads like a broken suite.
  if [ ! -x "$REPO_ROOT/client/react-client/node_modules/.bin/react-scripts" ]; then
    echo "react-scripts not installed under client/react-client/node_modules"
    echo "  run:  (cd client/react-client && pnpm install --frozen-lockfile --ignore-workspace)   — or drop --no-install"
    return 1
  fi
  (cd "$REPO_ROOT/client/react-client" && CI=true pnpm exec react-scripts test --maxWorkers="$ATLAS_MAX_WORKERS")
}

# The combat balance model gates itself (G1-G12) and fails on spec staleness.
# Skipped cleanly on branches predating the combat lab rather than failing them.
combat_lab() {
  if [ ! -f "$REPO_ROOT/atelier/combat-lab/verify.mjs" ]; then
    SKIP_REASON="no atelier/combat-lab on this branch"
    return "$SKIP_RC"
  fi
  node "$REPO_ROOT/atelier/combat-lab/verify.mjs"
}

# F-041: the tier-spine structural gates (cycles, orphans, depth skips) are
# the cheapest content failures to run and the most expensive to find late —
# without this they'd surface only at Gate 2 or CI. --only=spine keeps Gate 1
# out of the full content sweep (~1 s).
content_spine() { node "$REPO_ROOT/scripts/check_content.mjs" --only=spine; }

# Plan E / spec §9.3: the whole-world digest — what replaces the freeze once
# coordinates are generated. Already gated in Gate 2 and CI; belongs here too
# (~0.19 s) because a stale digest is a repo-wide invariant, not a per-feature
# one, and Gate 1 is the check that runs on EVERY ship. commit f07dbe2 edited
# content/spine/nodes/n-atlas.json without re-baselining the digest, and that
# failing gate passed five consecutive review gates before being caught at
# final-green — none of them ran repo-wide invariants.
world_digest() { node "$REPO_ROOT/scripts/check_world_digest.mjs" --check; }

# F-002: World-First L0-L4 Map Compiler invariant (44 playable maps across all
# 13 continents, 40 surveyed zones, 10 story regions, and 118 bestiary creatures).
world_map_compiler() {
  python3 "$REPO_ROOT/scripts/compile_world_maps.py" --check
}

# Studio hierarchy, 5-pillar completeness, and scale clamps (INV-01..07), plus the
# WORLD-01..06 topology gates and their fail-closed proof suite (F-326, <5s).
studio_hierarchy() {
  python3 "$REPO_ROOT/scripts/validate_studio_hierarchy.py" --check || return 1
  python3 -m pytest "$REPO_ROOT/tests/test_world_topology_gates.py" -q -p no:cacheprovider || return 1
  # F-392: character scale SSoT pinned + law / forge.config.json / races.rs parity (~2s).
  python3 -m pytest "$REPO_ROOT/tests/test_validate_studio_hierarchy.py" -q -p no:cacheprovider \
    -k "scale or parity or race or boss or band" || return 1
  # F-329: L0-derived Step 0-3 + Step 4 regenerated in a tmp studio pass WORLD-01..05 with no waivers (~60s).
  python3 -m pytest "$REPO_ROOT/tests/test_l0_derived_map_pipeline.py" -q -p no:cacheprovider || return 1
  # F-343: early map parity EV-1..4, WORLD-06 live locks, peninsula solver (~25s).
  python3 -m pytest "$REPO_ROOT/tests/test_early_map_parity.py" -q -p no:cacheprovider || return 1
  # F-345: town-plan pre-build QA gate, EV-1B inbound waterway parity + --selftest (~7s).
  python3 -m pytest "$REPO_ROOT/tests/test_audit_town_plan.py" -q -p no:cacheprovider || return 1
  # F-418: Master Map Validator (MM-*, pure stdlib Draft 2020-12 + non-convex geometry + Alle L1/L2/L3).
  python3 -m pytest "$REPO_ROOT/tests/test_validate_master_map.py" -q -p no:cacheprovider || return 1
  # F-429: gate fail-closed routing + Gate 2 consumer check (hermetic fake forges, ~3s).
  python3 -m pytest "$REPO_ROOT/tests/test_precheck_and_integration.py" -q -p no:cacheprovider || return 1
  # F-429: the live C01 master map passes every hard MM-* rule (MM-K04 legacy hits only via tracked
  # waivers). MM-L07 SKIPs here (every C01 zone has plan: null); the D01 override replay covers it.
  python3 "$REPO_ROOT/scripts/master_map/validate_master_map.py" \
    --master-map "$REPO_ROOT/content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json" \
    --stage draft --repo-root "$REPO_ROOT" --topology "$REPO_ROOT/content/studio/world-topology.json" || return 1
}

# Godot 4.7 3D import invariants (--strict-3d): locks in the 5 zero-baseline
# 3D import checks (3D VRAM compress/mode=2, 3D mipmaps, 3D/.glb .import
# sidecars, GLB import params, 3D PNG <= maxTextureSize) plus audit unit tests,
# including the prop PBR suite (F-322).
# F-373: Stage-1 hunting-zone oracle (pair integrity, ALHG, anchors, Check W, nav, sightline, zone-ID lint).
# --skip-godot-run: the godot group owns game-client/.godot and runs ATLAS_VERIFY_HEIGHTGRID itself.
hunting_zone_stage1() {
  python3 -m pytest "$REPO_ROOT/tests/test_verify_hunting_zone_stage1.py" -q -p no:cacheprovider || return 1
  python3 "$REPO_ROOT/scripts/verify_hunting_zone_stage1.py" --all-scene-zones --skip-gpu-probe --skip-godot-run
}

# F-405: MK-G2..G5 over every committed mapkit plan (0 plans passes); MK-G1 runs in content_spine.
mapkit_gate() {
  python3 -m pytest "$REPO_ROOT/tests/test_bake_zone_mapkit.py" -q -p no:cacheprovider || return 1
  node "$REPO_ROOT/content/mapkit/fixtures/ajv-smoke.mjs" || return 1
  python3 "$REPO_ROOT/scripts/bake_zone_mapkit.py" --check
}

godot_import_audit() {
  python3 "$REPO_ROOT/.agents/skills/godot-asset-integration/scripts/test_audit_godot_imports.py" || return 1
  python3 -m pytest "$REPO_ROOT/tests/test_audit_godot_imports_pbr.py" -q || return 1
  python3 "$REPO_ROOT/.agents/skills/godot-asset-integration/scripts/audit_godot_imports.py" --strict-3d
}

# scripts/system-deps.json is the declared source of truth for system-level
# (non-npm) binaries this repo shells out to (magick, rsvg-convert, ...).
# Check-only here (no --install) — Gate 1 runs on a developer's own machine,
# which CI's apt-get/shim approach has no business touching. A missing
# REQUIRED binary (currently: magick, needed by art_forge_tests below) fails
# with the install command for the developer's OS; an absent OPTIONAL one
# (rsvg-convert) is reported but never fails the gate, matching the tests'
# own self-skip behavior.
system_deps_check() { node "$REPO_ROOT/scripts/check-system-deps.mjs"; }
raw_blob_guard() {
  local base revs=HEAD
  if base=$(cd "$REPO_ROOT" && gate_base); then revs="$base..HEAD"; else echo "no gate base — scanning all of HEAD's history"; fi
  python3 "$REPO_ROOT/scripts/lint_file_size.py" --binary-guard --repo "$REPO_ROOT" --range "$revs"
}
disk_hygiene_tests() { ( cd "$REPO_ROOT" && node --test scripts/tests/disk-hygiene.test.mjs ) }

art_forge_tests() {
  # F-053: the suite must leave the committed run ledgers byte-identical —
  # tests once appended 18 entries to runs/A1-ART-02.json.
  local before after
  before=$(cat "$REPO_ROOT"/atelier/art-forge/runs/*.json | shasum)
  ( cd "$REPO_ROOT/atelier/art-forge" && node --test --test-concurrency="$ATLAS_MAX_WORKERS" tests/*.test.mjs ) || return 1
  after=$(cat "$REPO_ROOT"/atelier/art-forge/runs/*.json | shasum)
  [ "$before" = "$after" ] || { echo "art-forge tests modified atelier/art-forge/runs/*.json"; return 1; }
}

# The Chrome smoke was measured at 78-86s of a Gate 1 run in one environment
# (5-6s in another), and CI runs it as its own step
# (ci.yml "storybook smoke"), so Gate 1 runs it only when the change can reach
# it. The prefixes are what the smoke's local server was MEASURED serving (882
# distinct paths) plus its own code; run.mjs imports only node: builtins, so no
# package/lock file is an input. Fails closed: no base, HEAD == base (the
# post-merge run in _release), an empty diff, or any git error -> run it.
# Diff is base vs the WORKING TREE plus untracked files, so uncommitted edits
# count. Gitignored generated inputs (e.g. the asset thumbs) are invisible to
# git diff, so a change only to those skips here; CI still covers it.
# ATLAS_FORCE_STORYBOOK_SMOKE=1 always runs it.
STORYBOOK_SMOKE_PATHS='^(atelier/atlas-world-panels/|atelier/art-forge/|atelier/mapforge/|atelier/map-builder/|content/|game-client/assets/|scripts/lib/|scripts/catalog_explorer_web\.py$|scripts/atlas_world_web/|tools/mac-observatory/vendor/|scripts/precheck\.sh$)'
storybook_smoke_skip_reason() {
  [ "${PRECHECK_FULL:-0}" = "1" ] && return 1
  [ "${ATLAS_FORCE_STORYBOOK_SMOKE:-0}" = "1" ] && return 1
  local changed
  changed=$(changed_paths) || return 1
  grep -qE "$STORYBOOK_SMOKE_PATHS" <<<"$changed" && return 1
  echo "storybook Forge smoke: no change under its inputs since gate base (CI still runs it; ATLAS_FORCE_STORYBOOK_SMOKE=1 forces)"
}

storybook_tests() {
  # F-038: taxonomy resolution, thumb-index join, verdict store. Pure modules,
  # so they run here with no browser and no Blender.
  ( cd "$REPO_ROOT" && node --test --test-concurrency="$ATLAS_MAX_WORKERS" atelier/atlas-world-panels/tests/*.test.mjs )
}

# F-053: the headless Forge smoke (skips loudly, exit 0, with no Chrome). F-429: its own section,
# so a path-skip reads SKIP with one [gate-skip] line instead of hiding inside the module-test PASS.
storybook_smoke() {
  local skip
  if skip=$(cd "$REPO_ROOT" && storybook_smoke_skip_reason); then SKIP_REASON="$skip"; return "$SKIP_RC"; fi
  # run.mjs exits 0 without Chrome unless told the smoke is required, and skips 4/9 scenarios when SMOKE_BASE is set.
  if [ "${PRECHECK_FULL:-0}" = "1" ]; then
    ( unset SMOKE_BASE; export STORYBOOK_SMOKE_REQUIRED=1; cd "$REPO_ROOT" && node atelier/atlas-world-panels/tests/smoke/run.mjs )
  else
    ( cd "$REPO_ROOT" && node atelier/atlas-world-panels/tests/smoke/run.mjs )
  fi
}

# F-312: the Game DB map reads content/studio/maps/index.json only. Fail on hand-typed layer
# counts or any trace of the retired v1 Hearthbloom file; grep errors (rc 2) fail too.
studio_maps_contract() {
  local hits rc
  hits=$(grep -nE '(Districts|Roads|Transports|Nodes)[[:space:]]*\([0-9]+\)' "$REPO_ROOT"/scripts/atlas_world_web/frontend/*.js); rc=$?
  [ "$rc" -eq 1 ] || { echo "❌ hardcoded vector layer counts (rc=$rc):"; echo "$hits"; return 1; }
  hits=$(grep -rn 'hearthbloom-vector' "$REPO_ROOT/scripts/atlas_world_web/"); rc=$?
  [ "$rc" -eq 1 ] || { echo "❌ legacy hearthbloom-vector reference in scripts/atlas_world_web/ (rc=$rc):"; echo "$hits"; return 1; }
  echo "layer-count lint + hearthbloom-vector denylist ok"
  ( cd "$REPO_ROOT" && node --test scripts/tests/hearthbloom-vector-map.test.mjs scripts/tests/studio-maps-index.test.mjs )
}

# F-409: active agent/skill/rule/README docs follow character_scale_law and the Observatory
# lineup reads scaleAnchor. Also runs on the docs fast path, where scale drift would land.
scale_law_docs() { ( cd "$REPO_ROOT" && env -u NODE_TEST_CONTEXT node --test scripts/tests/scale-law-docs.test.mjs ); }

atlas_web_tests() {
  # I-246: read-only guard, hidden controls, image contents, routing, the verify script.
  ( cd "$REPO_ROOT/scripts" && node --test --test-concurrency="$ATLAS_MAX_WORKERS" tests/atlas-web-*.test.mjs tests/catalog-records.test.mjs ) || return 1
  # F-314: every Game DB path (views, vector items, towns, all catalog rows, map directory) re-hashed; fails closed.
  ( cd "$REPO_ROOT" && env -u NODE_TEST_CONTEXT node --test scripts/tests/atlas-gamedb-evidence-coverage.test.mjs )
}

# F-174 pull-only assets: fill game-client/studio-cache/ from Asset Studio (sha256-verified).
# Asset Studio runs on this machine, so Gate 1 never skips: a cold cache with the studio
# unreachable FAILS, a refused token (studio auth failed) FAILS, a sha mismatch FAILS.
studio_pull_required() {
  node "$REPO_ROOT/scripts/studio-pull.mjs"; local rc=$?
  [ "$rc" -eq 0 ] && return 0
  [ "$rc" -eq 2 ] && echo "❌ Asset Studio unreachable and the cache is cold. Start Asset Studio or set STUDIO_TOKEN; Gate 1 never skips pull-only checks."
  return 1
}

# pipeline_sub_gate_guard <sub-gate>: 0 = run, $SKIP_RC = skip, 1 = fail.
# Binding (F-174 rev 3): only ci.yml may skip the studio, and it says so with ::warning::.
# Checked before the path gate, so a stray export can never ride along on any run.
pipeline_sub_gate_guard() {
  if [ "${ATLAS_SKIP_STUDIO:-}" = "1" ]; then
    echo "❌ studio skip not allowed in Gate 1 (unset ATLAS_SKIP_STUDIO; Asset Studio runs on this machine)"
    return 1
  fi
  [ "${PRECHECK_FULL:-0}" = "1" ] && return 0
  local changed
  if changed=$(changed_paths) && ! sub_gate_selected "$1" "$changed"; then
    SKIP_REASON="no $1 path changed; PRECHECK_FULL=1 to force"
    return "$SKIP_RC"
  fi
  return 0
}

asset_forge_deps() {
  ( cd "$REPO_ROOT/atelier/asset-forge" && { [ -d node_modules ] || CI=true pnpm install --frozen-lockfile --ignore-workspace --network-concurrency "$ATLAS_MAX_WORKERS" --child-concurrency "$ATLAS_MAX_WORKERS"; } )
}

# #613: the promote-glb suites and the #709 parity guard suite, on every run (they import atelier/asset-forge). Plain `node`, not `node --test`:
# --test counts an empty or early-exiting file as one passing test, plain node then prints no totals and fails here.
promote_glb_tests() {
  local suite tap out rc total pass fail skipped cancelled todo
  asset_forge_deps || return 1
  for suite in promote-glb promote-glb-denylist verify-post-promote-parity; do
    tap=$(mktemp "${TMPDIR:-/tmp}/promote-glb-tap.XXXXXX") || return 1
    out=$(cd "$REPO_ROOT" && env -u NODE_TEST_CONTEXT node --test-reporter=tap "--test-reporter-destination=$tap" "scripts/tests/$suite.test.mjs" 2>&1); rc=$?
    total=""; pass=""; fail=""; skipped=""; cancelled=""; todo=""
    if [ -s "$tap" ]; then
      total=$(sed -n 's/^# tests \([0-9][0-9]*\)$/\1/p' "$tap" | tail -n 1)
      pass=$(sed -n 's/^# pass \([0-9][0-9]*\)$/\1/p' "$tap" | tail -n 1)
      fail=$(sed -n 's/^# fail \([0-9][0-9]*\)$/\1/p' "$tap" | tail -n 1)
      skipped=$(sed -n 's/^# skipped \([0-9][0-9]*\)$/\1/p' "$tap" | tail -n 1)
      cancelled=$(sed -n 's/^# cancelled \([0-9][0-9]*\)$/\1/p' "$tap" | tail -n 1)
      todo=$(sed -n 's/^# todo \([0-9][0-9]*\)$/\1/p' "$tap" | tail -n 1)
    fi
    rm -f "$tap"
    if [ "$rc" -ne 0 ] || [ -z "$total" ] || [ -z "$pass" ] || [ "$pass" = 0 ] || [ "$pass" != "$total" ] \
      || [ "${fail:-1}" != 0 ] || [ "${skipped:-1}" != 0 ] || [ "${cancelled:-1}" != 0 ] || [ "${todo:-1}" != 0 ]; then
      printf '%s\n' "$out"; echo "❌ $suite: exit $rc, ${pass:-no} of ${total:-no} tests passed (fail=${fail:-?} skip=${skipped:-?} cancel=${cancelled:-?} todo=${todo:-?})"; return 1
    fi
    echo "$suite: $pass tests passed"
  done
}

# F-174 / F-320: manifest clip gate (V), the pull-only rules, and the asset-forge suite. No Godot.
manifest_hygiene_gate() {
  pipeline_sub_gate_guard manifest_hygiene_gate || return
  studio_pull_required || return 1
  node "$REPO_ROOT/scripts/check_asset_manifest.mjs" || return 1
  ( cd "$REPO_ROOT" && node --test scripts/tests/anim-clips.test.mjs \
      scripts/tests/precheck-pipeline-char.test.mjs scripts/tests/precheck-docs-fastpath.test.mjs scripts/tests/precheck-full-mode.test.mjs \
      scripts/tests/studio-pull.test.mjs scripts/tests/pull-entry.test.mjs \
      scripts/tests/bake-thumbnails-pull.test.mjs scripts/tests/manifest-v2-fields.test.mjs \
      scripts/tests/retarget-contract.test.mjs ) || return 1
  asset_forge_deps && ( cd "$REPO_ROOT/atelier/asset-forge" && pnpm test ) || return 1
  node "$REPO_ROOT/atelier/asset-forge/validate.mjs" --manifest "$REPO_ROOT/game-client/assets/manifest.json"
}

# F-174 / F-320: the Godot char/env probes on the pinned mono build. Requires each VERDICT/RESULT
# line; an exit code alone is never accepted (PATH godot exits 0 on C# failure). Fails closed if
# the mono build is absent. Pulls first: the probes load studio-cache assets.
godot_char_env_probes() {
  pipeline_sub_gate_guard godot_char_env_probes || return
  studio_pull_required || return 1
  ( cd "$REPO_ROOT" && node --test scripts/tests/anim-clips.test.mjs scripts/tests/godot-verify.test.mjs \
      scripts/tests/maro-bell.test.mjs ) || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_ANIM '^\[AnimationVerify\] RESULT: PASS' || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_MANIFEST '^\[ManifestVerify\] RESULT: PASS' || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_RETARGET_CONTRACT '^\[RetargetContractVerify\] VERDICT PASS$' || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_MARO_BELL '^\[MaroBellVerify\] VERDICT PASS$' || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_PIPELINE_CHAR '^\[PipelineCharVerify\] VERDICT PASS$' || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_HEIGHTGRID '^\[HeightGridVerify\] RESULT: PASS$' || return 1
  "$REPO_ROOT/scripts/godot-verify.sh" ATLAS_VERIFY_PLAYTEST_SANDBOX '^\[PlaytestSandboxVerify\] VERDICT PASS$'
}

# F-320: town v3 bake verification + the headless slice check.
town_v3_slice_gate() {
  pipeline_sub_gate_guard town_v3_slice_gate || return
  local town="$REPO_ROOT/game-client/assets/data/towns/maro_bell_v3_town"
  python3 "$REPO_ROOT/tools/town_pipeline_v3/town_v3.py" bake "$town.json" "$town.baked.json" --verify || return 1
  "$REPO_ROOT/scripts/town-v3-slice-check.sh"
}

map_builder_tests() { ( cd "$REPO_ROOT" && node --test --test-concurrency="$ATLAS_MAX_WORKERS" atelier/map-builder/tests/*.test.mjs ) }
env_cam_parity_tests() { ( cd "$REPO_ROOT" && node --test scripts/tests/env-cam-parity.test.mjs ) }
contract_gate_tests() { ( cd "$REPO_ROOT" && node --test tests/contract-*.test.mjs ) }
m6_kit_tests() { ( cd "$REPO_ROOT" && node --test scripts/tests/m6-kit-manifest.test.mjs scripts/tests/m6-house-gates.test.mjs scripts/tests/m6-kit-gates.test.mjs scripts/tests/m6-street.test.mjs ) }

# F-156: atlas explorer probes (scripts/probes/). atlas_ux_probe.py is pure Python (no server, no browser);
# atlas_zoom_drift_check.mjs and atlas_phone_touch_audit.mjs drive headless Chrome against a throwaway
# catalog_explorer_web.py server on a free port. Runs only when the change can reach the explorer
# (fails closed to RUN when the diff cannot be computed); ATLAS_FORCE_EXPLORER_PROBES=1 always runs them.
# The two Chrome probes SKIP loudly (exit 0) when Chrome is absent (CI runners without it; set CHROME_BIN or
# install Chrome to enable) - the Python probe and tests/test_studio_web_perspectives.py still run.
EXPLORER_PROBE_PATHS='^(scripts/build_catalog_db\.py|scripts/catalog_explorer_web\.py|scripts/atlas_world_web/|atelier/atlas-world-panels/|scripts/studio_|scripts/probes/atlas_|tests/test_studio_web_perspectives\.py|content/studio/maps/|scripts/precheck\.sh$)'
explorer_probes_skip_reason() {
  [ "${PRECHECK_FULL:-0}" = "1" ] && return 1
  [ "${ATLAS_FORCE_EXPLORER_PROBES:-0}" = "1" ] && return 1
  local changed
  changed=$(changed_paths) || return 1
  grep -qE "$EXPLORER_PROBE_PATHS" <<<"$changed" && return 1
  echo "explorer probes SKIPPED: no change under their inputs since gate base (ATLAS_FORCE_EXPLORER_PROBES=1 forces)"
}

explorer_probes() {
  local skip
  if skip=$(cd "$REPO_ROOT" && explorer_probes_skip_reason); then echo "$skip"; SKIP_REASON="$skip"; return "$SKIP_RC"; fi
  python3 "$REPO_ROOT/scripts/lint_file_size.py" >/dev/null || { echo "lint_file_size.py FAILED"; return 1; }
  echo "lint_file_size.py ok"
  python3 "$REPO_ROOT/scripts/probes/atlas_ux_probe.py" >/dev/null || { echo "atlas_ux_probe.py FAILED"; return 1; }
  echo "atlas_ux_probe.py ok"
  local chrome="${CHROME_BIN:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}" c
  if [ ! -x "$chrome" ]; then
    chrome=""
    for c in google-chrome google-chrome-stable chromium chromium-browser; do
      command -v "$c" >/dev/null 2>&1 && { chrome="$(command -v "$c")"; break; }
    done
  fi
  if [ -z "$chrome" ]; then
    # fail closed in CI: a skipped probe there would hide B1-B7 regressions
    if [ -n "${CI:-}" ]; then echo "explorer Chrome probes FAILED: no Chrome found in CI (set CHROME_BIN)"; return 1; fi
    SKIP_REASON="explorer Chrome probes: no Chrome found locally (set CHROME_BIN)"
    return "$SKIP_RC"
  fi
  export CHROME_BIN="$chrome"
  export ATLAS_PROBE_TABS="${ATLAS_PROBE_TABS:-4}"
  # Each probe runs in the background with its OWN log file and its OWN watchdog
  # (not `timeout(1)`: that moves node into its own process group and the Chrome
  # probe stalls). Both hit the same server; each launches its own Chrome with a
  # free debugging port and a private profile, so they cannot collide.
  # start_probe <script> <url> <outfile> <rcfile>
  start_probe() {
    (
      node "$1" --url "$2" > "$3" 2>&1 &
      local p=$! w prc
      ( sleep "${ATLAS_PROBE_TIMEOUT:-1200}"; kill_tree "$p" 2>/dev/null ) &
      w=$!
      wait "$p"; prc=$?
      pkill -P "$w" 2>/dev/null; kill "$w" 2>/dev/null; wait "$w" 2>/dev/null
      echo "$prc" > "$4"
    ) &
  }
  local port log pid rc=0
  port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])') || return 1
  log=$(mktemp)
  ATLAS_BUNDLE_CACHE=1 python3 "$REPO_ROOT/scripts/catalog_explorer_web.py" --port "$port" >"$log" 2>&1 &
  pid=$!
  local zp="" tp="" rp="" wp=""
  trap 'kill_tree "$zp" "$tp" "$rp" "$wp" "$pid"; rm -f "$log" "$log".*; exit 143' INT TERM
  trap 'kill "$pid" 2>/dev/null; rm -f "$log"' RETURN
  local up=0 i
  for i in $(seq 1 40); do
    curl -fs "http://127.0.0.1:$port/" >/dev/null 2>&1 && { up=1; break; }
    sleep 0.5
  done
  if [ "$up" -ne 1 ]; then echo "explorer server did not start on :$port"; tail -5 "$log"; kill "$pid" 2>/dev/null; return 1; fi
  local zoom_out="$log.zoom" zoom_rc="$log.zoom.rc" touch_out="$log.touch" touch_rc="$log.touch.rc" rec_out="$log.rec" rec_rc="$log.rec.rc" wux_out="$log.wux" wux_rc="$log.wux.rc"
  # Run the fast (~20s) World Map UX probe first so peak concurrent Chrome instances stays at 3.
  start_probe "$REPO_ROOT/scripts/probes/atlas_world_map_ux_probe.mjs" "http://127.0.0.1:$port/" "$wux_out" "$wux_rc"; wp=$!
  wait "$wp"
  start_probe "$REPO_ROOT/scripts/probes/atlas_zoom_drift_check.mjs" "http://127.0.0.1:$port/" "$zoom_out" "$zoom_rc"; zp=$!
  [ "${GATE_PARALLEL:-1}" = "0" ] && wait "$zp"
  start_probe "$REPO_ROOT/scripts/probes/atlas_phone_touch_audit.mjs" "http://127.0.0.1:$port/" "$touch_out" "$touch_rc"; tp=$!
  [ "${GATE_PARALLEL:-1}" = "0" ] && wait "$tp"
  start_probe "$REPO_ROOT/scripts/probes/atlas_records_probe.mjs" "http://127.0.0.1:$port/" "$rec_out" "$rec_rc"; rp=$!
  wait "$zp" "$tp" "$rp"
  echo "--- atlas_zoom_drift_check.mjs"; grep -E "^FAIL" "$zoom_out" || true; tail -9 "$zoom_out"
  echo "--- atlas_phone_touch_audit.mjs"; grep -E "^FAIL" "$touch_out" || true; tail -9 "$touch_out"
  echo "--- atlas_records_probe.mjs"; grep -E "^FAIL" "$rec_out" || true; tail -9 "$rec_out"
  echo "--- atlas_world_map_ux_probe.mjs"; grep -E "^FAIL" "$wux_out" || true; tail -9 "$wux_out"
  # a missing rc file (probe subshell died) is a failure, never a pass
  [ "$(cat "$zoom_rc" 2>/dev/null)" = "0" ] || rc=1
  [ "$(cat "$touch_rc" 2>/dev/null)" = "0" ] || rc=1
  [ "$(cat "$rec_rc" 2>/dev/null)" = "0" ] || rc=1
  [ "$(cat "$wux_rc" 2>/dev/null)" = "0" ] || rc=1
  rm -f "$zoom_out" "$zoom_rc" "$touch_out" "$touch_rc" "$rec_out" "$rec_rc" "$wux_out" "$wux_rc"
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  rm -f "$log"
  trap - RETURN INT TERM
  return "$rc"
}

# --- Execute -----------------------------------------------------------------
#
# Sections are "name|function" entries. deps_install and contracts_build run
# serially BEFORE the groups (contracts dist/ is built).
#
# PARALLEL GROUPS (GATE_PARALLEL=0 runs every entry in the old serial order).
# Independence audit (F-170): suites that can touch a repo path another
# concurrently running group reads must share a group. Findings:
#   - cargo test (rust_gates) WRITES contracts/src/protocol/fixtures/snapshot_test.bin
#     (server-rs/tests/it/protocol_roundtrip.rs), which contracts jest
#     (protocol-roundtrip.test.ts) READS -> contracts jest sits in the rust group,
#     AFTER server-rs, so it reads a finished fixture.
#   - atlas-web-read-only.test.mjs renames build/catalog.sqlite aside, and the
#     panels smoke, the explorer server and the probes (all via
#     scripts/catalog_explorer_web.py) build/open that same file ->
#     atlas web, panels (+smoke) and explorer probes are ONE group (explorer).
#   - the panels concept-arts test creates and deletes
#     atelier/atlas-world-panels/tests/.tmp-gate-test, inside the tree the
#     explorer serves -> same explorer group.
#   - art-forge hashes atelier/art-forge/runs/*.json before/after; its tests write
#     only under os.tmpdir() (ART_FORGE_RUNS_DIR, intake fixtures); nothing else
#     writes those ledgers -> node group.
#   - map-builder tests build a fake repo under os.tmpdir(); combat-lab, spine,
#     world digest (--check) and both Python checks (--check) only read the repo.
#   - client / contracts jest + tsc write only their own caches
#     (node_modules/.cache, ts-jest cache); contracts/dist is built before the groups.
#   - the godot group (pipeline char) writes only game-client/.godot and game-client/.godot/mono
#     build output, and the gitignored game-client/studio-cache; no other group reads them.
#   - ports: the panels smoke and the explorer server bind a free port, and the two
#     probes use private Chrome profiles + free debugging ports.
# Group order is fixed; each group's log prints whole in this order.
GROUP_ORDER="ts rust node explorer py godot"
GROUP_ts=(
  "client: react-client suite|client_tests"
)
GROUP_rust=(
  "server-rs: cargo clippy & test|rust_section"
  "contracts: jest suite|contracts_tests"
)
GROUP_node=(
  "system deps: binary check (scripts/system-deps.json)|system_deps_check"
  "disk hygiene: raw-blob guard + cargo target tests (F-316)|disk_hygiene_tests"
  "art-forge: node --test suite|art_forge_tests"
  "map-builder: node --test suite|map_builder_tests"
  "env camera parity (F-232)|env_cam_parity_tests"
  "M6 kit gates (F-234)|m6_kit_tests"
  "contract lock gates (tests/contract-*)|contract_gate_tests"
  "combat-lab: model gates|combat_lab"
  "content: spine gates (--only=spine)|content_spine"
  "world digest (G-WORLD-DIGEST)|world_digest"
)
GROUP_explorer=(
  "atlas-world-panels: node --test suite|storybook_tests"
  "atlas-world-panels: Forge smoke (F-053)|storybook_smoke"
  "atlas web: node --test suite|atlas_web_tests"
  "scale law docs + Observatory lineup (F-409)|scale_law_docs"
  "studio maps: layer-count lint + legacy denylist (F-312)|studio_maps_contract"
  "atlas explorer: UX + touch probes (F-156)|explorer_probes"
)
GROUP_py=(
  "world-first map compiler (L0-L4 44 maps)|world_map_compiler"
  "studio hierarchy, scale clamps + WORLD-01..06 gates|studio_hierarchy"
  "godot 3D imports: --strict-3d audit + unit tests|godot_import_audit"
  "hunting zone Stage-1 oracle (F-373)|hunting_zone_stage1"
  "mapkit baker, linter + schema smoke (F-405)|mapkit_gate"
)
GROUP_godot=(
  "pipeline char: manifest hygiene + asset-forge (F-174/F-320)|manifest_hygiene_gate"
  "promote-glb: upload + denylist suites (F-431)|promote_glb_tests"
  "pipeline char: Godot char/env probes (F-174/F-320)|godot_char_env_probes"
  "pipeline char: town v3 bake + slice check (F-320)|town_v3_slice_gate"
)
# The exact old serial order (every entry of every group, once).
SERIAL_PLAN=(
  "contracts: jest suite|contracts_tests"
  "server-rs: cargo clippy & test|rust_section"
  "client: react-client suite|client_tests"
  "system deps: binary check (scripts/system-deps.json)|system_deps_check"
  "disk hygiene: raw-blob guard + cargo target tests (F-316)|disk_hygiene_tests"
  "art-forge: node --test suite|art_forge_tests"
  "atlas-world-panels: node --test suite|storybook_tests"
  "atlas-world-panels: Forge smoke (F-053)|storybook_smoke"
  "map-builder: node --test suite|map_builder_tests"
  "env camera parity (F-232)|env_cam_parity_tests"
  "M6 kit gates (F-234)|m6_kit_tests"
  "contract lock gates (tests/contract-*)|contract_gate_tests"
  "atlas web: node --test suite|atlas_web_tests"
  "scale law docs + Observatory lineup (F-409)|scale_law_docs"
  "studio maps: layer-count lint + legacy denylist (F-312)|studio_maps_contract"
  "atlas explorer: UX + touch probes (F-156)|explorer_probes"
  "combat-lab: model gates|combat_lab"
  "content: spine gates (--only=spine)|content_spine"
  "world digest (G-WORLD-DIGEST)|world_digest"
  "world-first map compiler (L0-L4 44 maps)|world_map_compiler"
  "studio hierarchy, scale clamps + WORLD-01..06 gates|studio_hierarchy"
  "godot 3D imports: --strict-3d audit + unit tests|godot_import_audit"
  "hunting zone Stage-1 oracle (F-373)|hunting_zone_stage1"
  "mapkit baker, linter + schema smoke (F-405)|mapkit_gate"
  "pipeline char: manifest hygiene + asset-forge (F-174/F-320)|manifest_hygiene_gate"
  "promote-glb: upload + denylist suites (F-431)|promote_glb_tests"
  "pipeline char: Godot char/env probes (F-174/F-320)|godot_char_env_probes"
  "pipeline char: town v3 bake + slice check (F-320)|town_v3_slice_gate"
)
# Test seam (scripts/tests/precheck-parallel.test.mjs): with ATLAS_PRECHECK_TEST_MODE=1 the
# plan, groups and section functions come from ATLAS_PRECHECK_TEST_PLAN and the heavy
# pre-sections (install, contracts build) are skipped. Never set outside tests.
TEST_MODE=0
if [ "${ATLAS_PRECHECK_TEST_MODE:-0}" = "1" ] && [ -f "${ATLAS_PRECHECK_TEST_PLAN:-}" ]; then
  TEST_MODE=1
  # shellcheck disable=SC1090
  . "$ATLAS_PRECHECK_TEST_PLAN"
fi
group_entries() { eval "printf '%s\\n' \"\${GROUP_$1[@]}\""; }

if [ "$PRINT_PLAN" -eq 1 ]; then
  for e in "${SERIAL_PLAN[@]}"; do printf 'serial\t%s\n' "$e"; done
  for g in $GROUP_ORDER; do group_entries "$g" | while IFS= read -r e; do printf '%s\t%s\n' "$g" "$e"; done; done
  exit $((TEST_MODE ? 3 : 0)) # test mode never exits 0 (psrw reads exit codes)
fi

run_entry() { run_section "${1%%|*}" "${1#*|}"; }

run_group() { # run_group <name>: runs in a background subshell; log + results go to files
  local g="$1" e start=$SECONDS
  GROUP_NAME="$g"
  GROUP_RES="$GROUP_DIR/$g.res"; : > "$GROUP_RES"
  while IFS= read -r e; do run_entry "$e"; done < <(group_entries "$g")
  echo "[gate-timing] group $g $((SECONDS - start))s"
}

# run_groups_parallel [group...]: run the groups (default $GROUP_ORDER) as background
# subshells, each leading its own process group, and collect their results fail-closed.
# The serial plan runs through here too, as the single group "serial" (F-173), so it gets
# the same INT/TERM cleanup.
run_groups_parallel() {
  local order="${*:-$GROUP_ORDER}"
  GROUP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/atlas-gate1.XXXXXX") || { echo "❌ cannot create a temp dir for the parallel groups (TMPDIR=${TMPDIR:-unset})"; return 1; }
  local g pids="" pid line res name found tab
  tab=$(printf '\t')
  trap 'kill_tree $pids; rm -rf "$GROUP_DIR"; exit 130' INT TERM
  # Job control: each group subshell leads its own process group (see kill_tree). The gate's
  # INT/TERM trap is what reaches them; psrw runs the gate with a plain subprocess.run (no
  # timeout, no group kill), so a SIGKILL sent to the gate's own process group would NOT reach
  # the groups — kill the gate with TERM/INT, never `kill -9 -- -<gate pgid>`.
  # A lone "serial" group streams its output live instead of to a log file (F-173 review).
  local live=0
  [ "$order" = "serial" ] && live=1
  set -m
  for g in $order; do
    if [ "$live" -eq 1 ]; then
      ( run_group "$g" ) 3>/dev/null 2>&1 < /dev/null &
    else
      ( run_group "$g" ) 3>&1 > "$GROUP_DIR/$g.log" 2>&1 < /dev/null &
    fi
    pids="$pids $!"
    echo "🚦 group $g started (pid $!)"
  done
  set +m
  # Wait for every pid; the per-group results files, not exit codes, decide.
  for pid in $pids; do wait "$pid"; done
  trap - INT TERM
  for g in $order; do
    echo ""
    echo "######################################################################"
    echo "# GROUP: $g"
    echo "######################################################################"
    [ "$live" -eq 1 ] || cat "$GROUP_DIR/$g.log"
    # Fail closed: every expected section needs a recorded result; a group whose
    # subshell died leaves FAIL entries instead of silently dropping sections.
    while IFS= read -r line; do
      name="${line%%|*}"; found=""
      while IFS="$tab" read -r res rname; do
        if [ "$rname" = "$name" ]; then found="$res"; break; fi
      done < "$GROUP_DIR/$g.res"
      if [ -z "$found" ]; then found=FAIL; echo "❌ $name — no result recorded (group $g aborted)"; fi
      SECTION_NAMES+=("$name"); SECTION_RESULTS+=("$found")
    done < <(group_entries "$g")
  done
  rm -rf "$GROUP_DIR"
}

# Available memory in GB (free + inactive + speculative on macOS, MemAvailable on Linux).
# Prints "unknown" when it cannot be read. ATLAS_PARALLEL_FREE_GB_OVERRIDE fakes it (tests).
available_gb() {
  if [ -n "${ATLAS_PARALLEL_FREE_GB_OVERRIDE:-}" ]; then echo "$ATLAS_PARALLEL_FREE_GB_OVERRIDE"; return 0; fi
  local gb=""
  if [ -r /proc/meminfo ]; then
    gb=$(awk '/^MemAvailable:/{printf "%.1f", $2/1048576}' /proc/meminfo 2>/dev/null)
  elif command -v vm_stat >/dev/null 2>&1; then
    gb=$(vm_stat 2>/dev/null | awk '/page size of/{ps=$8} /^Pages free/{f=$3} /^Pages inactive/{i=$3} /^Pages speculative/{s=$3} END{if(ps>0 && f!="" && i!="" && s!="") printf "%.1f", (f+i+s)*ps/1073741824}')
  fi
  echo "${gb:-unknown}"
}
# 0 = enough memory to run the groups in parallel. Unknown or low -> 1 (serial is the safe mode).
parallel_memory_ok() {
  # Default floor 3 GB = 1.5 x the 2.0 GB drop in available memory measured during a full
  # parallel Gate 1 on the 36 GB dev Mac (F-171 research.md; swap did not grow). The old 6 GB
  # guess kept every real run serial (readings 4.1-5.2 GB).
  local have min="${ATLAS_PARALLEL_MIN_FREE_GB:-3}"
  have=$(available_gb)
  case "$have" in
    ''|*[!0-9.]*) echo "🐢 available memory unknown — running serially (safe mode)"; return 1 ;;
  esac
  if awk -v h="$have" -v m="$min" 'BEGIN{exit !(h+0 >= m+0)}'; then return 0; fi
  echo "🐢 only ${have} GB memory available (< ATLAS_PARALLEL_MIN_FREE_GB=${min}) — running serially"
  return 1
}

docs_fastpath_team_org() {
  if [ ! -f "$REPO_ROOT/.claude/team-org.json" ]; then
    echo "❌ .claude/team-org.json was removed — restore it or run PRECHECK_FULL=1"
    return 1
  fi
  python3 -m json.tool "$REPO_ROOT/.claude/team-org.json" >/dev/null || return 1
  local validator="$HOME/.claude/skills/wave-team/scripts/validate_org.py"
  if [ -f "$validator" ]; then
    python3 "$validator" validate --repo-root "$REPO_ROOT" "$REPO_ROOT/.claude/team-org.json" || return 1
  else
    echo "ℹ️  validate_org.py unavailable at $validator — JSON syntax validated via python3 -m json.tool"
  fi
}

run_docs_fastpath() {
  local paths="$1" p fp_exit=0 i
  echo ""
  echo "======================================================================"
  echo " ⚡ GATE 1 DOCS/CONFIG-ONLY FAST PATH"
  echo "======================================================================"
  echo "Matched changed paths (all eligible):"
  while IFS= read -r p; do
    [ -n "$p" ] && printf '  - %s\n' "$p"
  done <<< "$paths"
  echo "Skipped heavy sections: deps install, contracts, server-rs, react-client, node/explorer/py suites, Godot pipeline char"
  echo "Override with PRECHECK_FULL=1 to force full Gate 1."

  if [ -f "$REPO_ROOT/.claude/team-org.json" ] || printf '%s\n' "$paths" | grep -Fxq -- ".claude/team-org.json"; then
    run_section "fastpath: .claude/team-org.json validation" docs_fastpath_team_org
  fi
  if printf '%s\n' "$paths" | grep -Eq -- '^(\.claude/agents/|\.claude/rules/|\.agents/skills/|README\.md$)'; then
    run_section "fastpath: scale law docs (F-409)" scale_law_docs
  fi

  echo ""
  echo "======================================================================"
  echo " GATE 1 SUMMARY (DOCS/CONFIG-ONLY FAST PATH)"
  echo "======================================================================"
  for i in "${!SECTION_NAMES[@]}"; do
    printf ' %-4s  %s\n' "${SECTION_RESULTS[$i]}" "${SECTION_NAMES[$i]}"
    [ "${SECTION_RESULTS[$i]}" = "FAIL" ] && fp_exit=1
  done
  echo "======================================================================"
  echo "[gate-timing] total ${SECONDS}s"
  if [ "$fp_exit" -eq 0 ]; then
    echo "RESULT: GATE 1 PASS — docs/config-only fast path"
  else
    echo "RESULT: GATE 1 FAILURES ABOVE ☝ — do not ship"
  fi
  return "$fp_exit"
}

if [ "$TEST_MODE" -eq 0 ]; then
  if [ "${ATLAS_SKIP_STUDIO:-}" = "1" ]; then
    echo "❌ studio skip not allowed in Gate 1 (unset ATLAS_SKIP_STUDIO; Asset Studio runs on this machine)"
    echo "RESULT: GATE 1 FAILURES ABOVE ☝ — do not ship"
    exit 1
  fi
  # Before the fast path: a 6 MB .md is docs-only yet still a raw blob forever.
  run_section "git: no non-LFS blob above 5 MB (F-316)" raw_blob_guard
  if [ "${PRECHECK_FULL:-0}" != "1" ] && FASTPATH_PATHS="$(changed_paths)" && docs_fastpath_paths_eligible "$FASTPATH_PATHS"; then
    run_docs_fastpath "$FASTPATH_PATHS"
    exit $?
  fi
  [ "$RUN_INSTALL" -eq 1 ] && run_section "deps: pnpm workspace install" deps_install
  run_section "contracts: tsc build" contracts_build
fi
if [ "${GATE_PARALLEL:-1}" = "0" ] || ! parallel_memory_ok; then
  # shellcheck disable=SC2034 # read via group_entries' eval
  GROUP_serial=("${SERIAL_PLAN[@]}")
  run_groups_parallel serial || { echo "RESULT: GATE 1 FAILURES ABOVE ☝ — serial runner could not start; do not ship"; exit 1; }
else
  run_groups_parallel || { echo "RESULT: GATE 1 FAILURES ABOVE ☝ — parallel runner could not start; do not ship"; exit 1; }
fi

# Completeness guard: every serial-plan section must have exactly one result.
for e in "${SERIAL_PLAN[@]}"; do
  name="${e%%|*}"; n=0
  for i in "${!SECTION_NAMES[@]}"; do [ "${SECTION_NAMES[$i]}" = "$name" ] && n=$((n + 1)); done
  if [ "$n" -ne 1 ]; then
    echo "❌ completeness: '$name' has $n recorded results (expected 1)"
    SECTION_NAMES+=("completeness: $name"); SECTION_RESULTS+=("FAIL")
  fi
done

# --- Summary -----------------------------------------------------------------
echo ""
echo "======================================================================"
echo " GATE 1 SUMMARY"
echo "======================================================================"
EXIT=0
for i in "${!SECTION_NAMES[@]}"; do
  printf ' %-4s  %s\n' "${SECTION_RESULTS[$i]}" "${SECTION_NAMES[$i]}"
  [ "${SECTION_RESULTS[$i]}" = "FAIL" ] && EXIT=1
  if [ "${SECTION_RESULTS[$i]}" = "SKIP" ] && [ "${PRECHECK_FULL:-0}" = "1" ]; then
    echo "❌ PRECHECK_FULL=1 but '${SECTION_NAMES[$i]}' was skipped"; EXIT=1
  fi
done
echo "======================================================================"
echo "[gate-timing] total ${SECONDS}s"
if [ "$TEST_MODE" -eq 1 ]; then
  # Test seam: psrw decides Gate 1 by exit code only, so a leaked ATLAS_PRECHECK_TEST_MODE must
  # never exit 0 or print the real PASS line. A passing stub run exits 3.
  if [ "$EXIT" -eq 0 ]; then echo "RESULT: TEST MODE PASS — not a Gate 1 result"; exit 3; fi
  echo "RESULT: TEST MODE FAILURES — not a Gate 1 result"; exit 1
fi
if [ "$EXIT" -eq 0 ]; then
  echo "RESULT: GATE 1 PASS — feature is ship-clean"
else
  echo "RESULT: GATE 1 FAILURES ABOVE ☝ — do not ship"
fi
exit "$EXIT"
