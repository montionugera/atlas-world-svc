#!/usr/bin/env bash
# Run one env-gated Godot C# probe on the pinned mono build and require its PASS line (F-174).
# PATH `godot` is the non-mono build: it prints "Can't load script" on C# and still exits 0,
# so neither an exit code nor the PATH binary proves anything. Every Godot call is bounded:
# probes by ATLAS_GODOT_TIMEOUT (default 180 s), the --import of a fresh worktree (~633 glbs) by
# ATLAS_GODOT_IMPORT_TIMEOUT (default 900 s). A call that never quits FAILS, it never hangs.
#   scripts/godot-verify.sh ATLAS_VERIFY_PIPELINE_CHAR '^\[PipelineCharVerify\] VERDICT PASS$'
set -uo pipefail
env_name="${1:?usage: godot-verify.sh <ENV_NAME> <PASS_REGEX>}"
pass_re="${2:?usage: godot-verify.sh <ENV_NAME> <PASS_REGEX>}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="${ATLAS_GODOT_PROJECT:-$REPO_ROOT/game-client}"
DEFAULT_GODOT="$HOME/Applications/godot-mono-4.7.2/Godot_mono.app/Contents/MacOS/Godot"
[ -x "/Users/pasitnusso/.local/bin/godot-bg" ] && DEFAULT_GODOT="/Users/pasitnusso/.local/bin/godot-bg"
GODOT="${ATLAS_GODOT_MONO:-$DEFAULT_GODOT}"
SECS="${ATLAS_GODOT_TIMEOUT:-180}"
IMPORT_SECS="${ATLAS_GODOT_IMPORT_TIMEOUT:-900}"
BUILD_SECS="${ATLAS_DOTNET_BUILD_TIMEOUT:-600}"

# bounded <secs> <cmd…>: coreutils timeout/gtimeout when present (both are on this Mac), else perl alarm.
# `-k 10` escalates to SIGKILL 10 s after SIGTERM, so a Godot that ignores SIGTERM cannot hang Gate 1.
# The perl fallback execs the command, so SIGALRM's default action kills it outright.
bounded() {
  local secs="$1"; shift
  local t; t=$(command -v timeout || command -v gtimeout || true)
  if [ -n "$t" ]; then "$t" -k 10 "$secs" "$@"; else perl -e 'alarm shift; exec @ARGV or die "exec: $!"' "$secs" "$@"; fi
}
timed_out() { [ "$1" -eq 124 ] || [ "$1" -eq 137 ] || [ "$1" -eq 142 ]; }   # 124 = timeout(1), 137 = SIGKILL after -k, 142 = SIGALRM (perl)

[ -x "$GODOT" ] || { echo "❌ mono Godot not found: $GODOT (set ATLAS_GODOT_MONO)"; exit 1; }
bounded "$SECS" "$GODOT" --version 2>/dev/null | grep -q '\.mono\.' || { echo "❌ $GODOT is not a mono build"; exit 1; }
bounded "$BUILD_SECS" dotnet build "$PROJECT/GameClient.csproj" -nologo -v q; rc=$?
if timed_out "$rc"; then echo "❌ dotnet build timed out after ${BUILD_SECS}s"; exit 1; fi
[ "$rc" -eq 0 ] || { echo "❌ dotnet build failed"; exit 1; }

# F-234: MaroBellVerify loads the gitignored studio-cache town GLB and checks it against the committed gate report;
# sync the committed GLB over a missing/stale copy so every checkout verifies the same bytes.
synced=0
TOWN_SRC="$PROJECT/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb"
TOWN_DST="$PROJECT/studio-cache/env/m1/maro_bell_m1_masterplan.glb"
if [ -f "$TOWN_SRC" ] && ! cmp -s "$TOWN_SRC" "$TOWN_DST"; then
  mkdir -p "$(dirname "$TOWN_DST")" && cp "$TOWN_SRC" "$TOWN_DST" && synced=1 \
    && echo "▶ synced committed town GLB into studio-cache"
fi

# A fresh worktree has no .godot/imported and a fresh pull has no .import sidecar. Import first,
# or the res:// loads fail and the probe reports a confusing "instances a Node3D" FAIL.
needs_import=$synced
[ -d "$PROJECT/.godot/imported" ] || needs_import=1
for g in "$PROJECT"/studio-cache/*.glb; do
  if [ -e "$g" ]; then
    if [ ! -e "$g.import" ]; then
      needs_import=1
    else
      scn=$(grep -m1 '^path="res://\.godot/imported/' "$g.import" 2>/dev/null | cut -d'"' -f2 | sed 's|^res://||')
      if [ -z "$scn" ] || [ ! -e "$PROJECT/$scn" ]; then needs_import=1; fi
      base="${g%.glb}"
      # Godot gltf/embedded_image_handling=1 extracts embedded textures to <sha>_*.jpg on first import.
      # If the .glb.import was cloned without those extracted textures or their .ctex files, force re-import.
      shopt -s nullglob
      extracted=("${base}"_*.jpg "${base}"_*.png)
      shopt -u nullglob
      # L116 L2: keep the import only of a well-formed GLB whose JSON chunk declares no "images" (it never has
      # extracted textures); anything unreadable or with images still forces the re-import.
      if [ "${#extracted[@]}" -eq 0 ] && perl -e '
          read(STDIN, $h, 20) == 20 && $h =~ /^glTF.{8}(.{4})JSON/s or exit 0;
          $n = unpack("V", $1); $n > 0 && $n < 67108864 && read(STDIN, $j, $n) == $n or exit 0;
          exit($j =~ /"images"/ ? 0 : 1)' < "$g"; then
        rm -f "$g.import"
        needs_import=1
      else
        for tex in ${extracted[@]+"${extracted[@]}"}; do
          if [ ! -e "$tex.import" ]; then
            needs_import=1
          else
            ctex=$(grep -m1 '^path="res://\.godot/imported/' "$tex.import" 2>/dev/null | cut -d'"' -f2 | sed 's|^res://||')
            if [ -z "$ctex" ] || [ ! -e "$PROJECT/$ctex" ]; then needs_import=1; fi
          fi
        done
      fi
    fi
  fi
done
for ogg in "$PROJECT"/assets/audio/*.ogg; do
  if [ -e "$ogg" ]; then
    if [ ! -e "$ogg.import" ]; then
      needs_import=1
    else
      str=$(grep -m1 '^path="res://\.godot/imported/' "$ogg.import" 2>/dev/null | cut -d'"' -f2 | sed 's|^res://||')
      if [ -z "$str" ] || [ ! -e "$PROJECT/$str" ] || [ "$ogg" -nt "$PROJECT/$str" ]; then needs_import=1; fi
    fi
  fi
done
# F-234 P2b.5: a texture-only fix round must not render the old imported maps.
for png in "$PROJECT"/assets/models/env/maro-bell/m6-kit/textures/*.png; do
  if [ -e "$png" ]; then
    if [ ! -e "$png.import" ]; then
      needs_import=1
    else
      ctex=$(grep -m1 '^path="res://\.godot/imported/' "$png.import" 2>/dev/null | cut -d'"' -f2 | sed 's|^res://||')
      if [ -z "$ctex" ] || [ ! -e "$PROJECT/$ctex" ] || [ "$png" -nt "$PROJECT/$ctex" ]; then needs_import=1; fi
    fi
  fi
done
# Check procedural environment / asset .glb files under assets/ for missing or stale imports / .scn files
if [ "$needs_import" = 0 ] && [ -d "$PROJECT/assets" ]; then
  while IFS= read -r -d '' g; do
    if [ ! -e "$g.import" ]; then
      needs_import=1
      break
    fi
    # importer="skip" (F-234 M6 kit GLBs: gates-only / loaded raw by GltfDocument): Godot never imports it, no .scn to check
    grep -q '^importer="skip"' "$g.import" && continue
    scn=$(grep -m1 '^path="res://\.godot/imported/' "$g.import" 2>/dev/null | cut -d'"' -f2 | sed 's|^res://||')
    if [ -z "$scn" ] || [ ! -e "$PROJECT/$scn" ] || [ "$g" -nt "$PROJECT/$scn" ]; then
      needs_import=1
      break
    fi
  done < <(find "$PROJECT/assets" -name '*.glb' -print0 2>/dev/null)
fi
if [ "$needs_import" = 1 ]; then
  echo "▶ godot --import (fresh worktree or new pull)"
  attempt=1
  max_attempts=3
  while [ "$attempt" -le "$max_attempts" ]; do
    imp=$(bounded "$IMPORT_SECS" "$GODOT" --headless --path "$PROJECT" --import 2>&1); rc=$?
    if timed_out "$rc"; then
      echo "❌ godot --import timed out after ${IMPORT_SECS}s (ATLAS_GODOT_IMPORT_TIMEOUT)"
      printf '%s\n' "$imp" | tail -n 40
      exit 1
    fi
    if [ "$rc" -eq 0 ]; then
      break
    fi
    echo "⚠️ godot --import exited $rc (attempt $attempt/$max_attempts), retrying..."
    attempt=$((attempt + 1))
    sleep 1
  done
  if [ "$rc" -ne 0 ]; then
    echo "❌ godot --import exited $rc after $max_attempts attempts (last 40 lines)"
    printf '%s\n' "$imp" | tail -n 40
    exit 1
  fi
fi

out=$(export "$env_name=1"; bounded "$SECS" "$GODOT" --headless --path "$PROJECT" 2>&1); rc=$?
printf '%s\n' "$out" | grep -E '^\[[A-Za-z]+(Verify|Probe)\]|ERROR|Unhandled'
timed_out "$rc" && { echo "❌ probe $env_name timed out after ${SECS}s (it never quit)"; exit 1; }
[ "$rc" -eq 0 ] || { echo "❌ probe $env_name exited $rc"; exit 1; }
grep -Eq "$pass_re" <<<"$out" || { echo "❌ probe $env_name printed no line matching $pass_re"; exit 1; }
echo "✅ probe $env_name passed"
