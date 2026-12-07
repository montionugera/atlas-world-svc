#!/usr/bin/env bash
# Standalone Godot 4.7 Forward+ runtime perf gate (F-355): runs RuntimePerfVerify (F-353) on a real GPU
# and validates its JSON report. Exit code alone proves nothing: a fresh, well-typed report and the PASS line are required.
#   scripts/godot-perf-gate.sh            (ATLAS_PERF_* env vars tune budgets; see RuntimePerfVerify.cs)
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="${ATLAS_GODOT_PROJECT:-$REPO_ROOT/game-client}"
if [ -x "/Users/pasitnusso/.local/bin/godot-bg" ]; then DEFAULT_GODOT="/Users/pasitnusso/.local/bin/godot-bg"
elif [ -x "$HOME/Applications/Godot_mono_bg.app/Contents/MacOS/Godot" ]; then DEFAULT_GODOT="$HOME/Applications/Godot_mono_bg.app/Contents/MacOS/Godot"
else DEFAULT_GODOT="$HOME/Applications/godot-mono-4.7.2/Godot_mono.app/Contents/MacOS/Godot"; fi
GODOT="${ATLAS_GODOT_MONO:-$DEFAULT_GODOT}"
SECS="${ATLAS_GODOT_TIMEOUT:-120}"
IMPORT_SECS="${ATLAS_GODOT_IMPORT_TIMEOUT:-900}"
BUILD_SECS="${ATLAS_DOTNET_BUILD_TIMEOUT:-600}"

bounded() {
  local secs="$1"; shift
  local t; t=$(command -v timeout || command -v gtimeout || true)
  if [ -n "$t" ]; then "$t" -k 10 "$secs" "$@"; else perl -e 'alarm shift; exec @ARGV or die "exec: $!"' "$secs" "$@"; fi
}
timed_out() { [ "$1" -eq 124 ] || [ "$1" -eq 137 ] || [ "$1" -eq 142 ]; }

export ATLAS_PERF_REQUIRE_GPU="${ATLAS_PERF_REQUIRE_GPU:-1}"
export ATLAS_PERF_ALLOW_HEADLESS="${ATLAS_PERF_ALLOW_HEADLESS:-0}"
for v in ATLAS_PERF_REQUIRE_GPU ATLAS_PERF_ALLOW_HEADLESS; do
  case "${!v}" in 0|1) ;; *) echo "❌ $v='${!v}' must be 0 or 1"; exit 1;; esac
done
if [ "$ATLAS_PERF_REQUIRE_GPU" = 1 ] && [ "$ATLAS_PERF_ALLOW_HEADLESS" = 1 ]; then
  echo "❌ contradictory flags: ATLAS_PERF_REQUIRE_GPU=1 and ATLAS_PERF_ALLOW_HEADLESS=1 (headless has no GPU)"; exit 1
fi
REPORT="${ATLAS_PERF_REPORT_PATH:-$REPO_ROOT/.claude/state/runtime-perf-report.json}"
case "$REPORT" in /*) ;; *) REPORT="$REPO_ROOT/$REPORT";; esac
export ATLAS_PERF_REPORT_PATH="$REPORT"

[ -x "$GODOT" ] || { echo "❌ mono Godot not found: $GODOT (set ATLAS_GODOT_MONO)"; exit 1; }
bounded "$SECS" "$GODOT" --version 2>/dev/null | grep -q '\.mono\.' || { echo "❌ $GODOT is not a mono build"; exit 1; }
if [ "${ATLAS_PERF_SKIP_BUILD:-0}" != 1 ]; then
  bounded "$BUILD_SECS" dotnet build "$PROJECT/GameClient.csproj" -nologo -v q; rc=$?
  if timed_out "$rc"; then echo "❌ dotnet build timed out after ${BUILD_SECS}s"; exit 1; fi
  [ "$rc" -eq 0 ] || { echo "❌ dotnet build failed"; exit 1; }
fi
# Ported from godot-verify.sh: a partial/stale .godot/imported must re-import, or the probe measures a degraded scene and goes falsely green.
needs_import=0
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
      if [ "${#extracted[@]}" -eq 0 ]; then
        rm -f "$g.import"
        needs_import=1
      else
        for tex in "${extracted[@]}"; do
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
  attempt=1; rc=1
  while [ "$attempt" -le 3 ]; do
    imp=$(bounded "$IMPORT_SECS" "$GODOT" --headless --path "$PROJECT" --import 2>&1); rc=$?
    if timed_out "$rc"; then echo "❌ godot --import timed out after ${IMPORT_SECS}s (ATLAS_GODOT_IMPORT_TIMEOUT)"; printf '%s\n' "$imp" | tail -n 40; exit 1; fi
    [ "$rc" -eq 0 ] && break
    attempt=$((attempt + 1)); sleep 1
  done
  [ "$rc" -eq 0 ] || { echo "❌ godot --import exited $rc after 3 attempts"; printf '%s\n' "$imp" | tail -n 40; exit 1; }
fi

rm -f "$REPORT"
headless=()
[ "$ATLAS_PERF_ALLOW_HEADLESS" = 1 ] && headless=(--headless)
out=$(export ATLAS_VERIFY_RUNTIME_PERF=1; bounded "$SECS" "$GODOT" ${headless[@]+"${headless[@]}"} --path "$PROJECT" 2>&1); rc=$?
{ printf '%s\n' "$out" | grep -E '^\[RuntimePerfVerify\]|ERROR|Unhandled'; } || true
timed_out "$rc" && { echo "❌ runtime perf probe timed out after ${SECS}s (it never quit)"; exit 1; }
pass_line=0
printf '%s\n' "$out" | grep -Eq '^\[RuntimePerfVerify\] VERDICT PASS$' && pass_line=1

PERF_RC="$rc" PERF_PASS_LINE="$pass_line" PERF_REPORT="$REPORT" node - <<'JS'
const fs = require("fs");
const rc = Number(process.env.PERF_RC), passLine = process.env.PERF_PASS_LINE === "1";
const requireGpu = process.env.ATLAS_PERF_REQUIRE_GPU === "1", path = process.env.PERF_REPORT;
const fail = (m) => { console.log("❌ " + m); process.exit(1); };
let r;
try { r = JSON.parse(fs.readFileSync(path, "utf8")); } catch (e) { fail(`no fresh parseable report at ${path} (${e.code || e.message})`); }
if (r === null || typeof r !== "object") fail("report is not a JSON object");
const f = (k, d = 2) => (typeof r[k] === "number" && Number.isFinite(r[k]) ? r[k].toFixed(d) : "n/a");
console.log(`▶ perf scene=${r.scene_path} driver/method=${r.rendering_driver}/${r.rendering_method} window=${r.window_size} load_ms=${f("load_time_ms", 1)} ` +
  `p50/p95/p99_ms=${f("frame_time_p50_ms")}/${f("frame_time_p95_ms")}/${f("frame_time_p99_ms")} forced_draw_p50/max_ms=${f("forced_draw_p50_ms")}/${f("forced_draw_max_ms")} ` +
  `gpu_p95_ms=${f("gpu_time_p95_ms")} cpu_p95_ms=${f("cpu_time_p95_ms")} fps_avg=${f("fps_avg", 1)} draw_calls_max=${f("draw_calls_max", 0)} ` +
  `vram_mb_max=${f("vram_mb_max", 1)} total_ms=${f("total_probe_ms", 0)} verdict=${r.verdict}`);
if (r.verdict !== "PASS") {
  const reasons = Array.isArray(r.reasons) ? r.reasons : [];
  console.log("reasons: " + (reasons.join("; ") || "(none)"));
  if (reasons.some((s) => String(s).startsWith("frame_time_p95_ms=")) && r.os === "macOS" && Number.isFinite(r.forced_draw_max_ms) && r.forced_draw_max_ms <= 12.0)
    console.log(`⚠️ diagnostic: wall-clock p95=${f("frame_time_p95_ms")}ms but forced_draw_max=${f("forced_draw_max_ms")}ms: suspected macOS WindowServer display-pacing contention, not render cost (gate NOT waived)`);
  fail(`perf gate verdict ${r.verdict}`);
}
const errs = [];
const num = (k) => { if (typeof r[k] !== "number" || !Number.isFinite(r[k])) errs.push(`${k} is not a finite number`); };
["load_time_ms", "frame_time_p50_ms", "frame_time_p95_ms", "frame_time_p99_ms", "fps_avg", "draw_calls_max", "vram_mb_max", "total_probe_ms", "cpu_time_p95_ms"].forEach(num);
if (r.gpu_time_p95_ms !== null || r.gpu_timing_available !== false) num("gpu_time_p95_ms");
if (r.display_server !== "headless") { num("forced_draw_p50_ms"); num("forced_draw_max_ms"); }
else for (const k of ["forced_draw_p50_ms", "forced_draw_max_ms"]) if (r[k] !== null) num(k);
["verdict", "scene_path", "display_server", "rendering_method"].forEach((k) => { if (typeof r[k] !== "string") errs.push(`${k} is not a string`); });
if (typeof r.gpu_active !== "boolean") errs.push("gpu_active is not a boolean");
if (!Array.isArray(r.reasons)) errs.push("reasons is not an array"); else if (r.reasons.length) errs.push("PASS verdict with non-empty reasons");
if (requireGpu) {
  if (r.gpu_active !== true) errs.push("gpu_active is not true");
  if (r.display_server === "headless") errs.push("display_server is headless");
  if (r.rendering_method !== "forward_plus") errs.push(`rendering_method=${r.rendering_method}, need forward_plus`);
  if (!(r.draw_calls_max > 0)) errs.push("draw_calls_max not > 0");
  if (!(r.vram_mb_max > 0)) errs.push("vram_mb_max not > 0");
}
if (rc !== 0) errs.push(`godot exited ${rc}`);
if (!passLine) errs.push("no '[RuntimePerfVerify] VERDICT PASS' line");
if (errs.length) fail("report rejected: " + errs.join("; "));
console.log("✅ runtime perf gate passed");
JS
