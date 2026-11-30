# Maro Bell M6: hero house and shared modular facade kit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One owner-approved hero house (D1), a reusable modular house kit cut from it (about 54 modules, 7 designs, 35 seeded variations), and one dense boulevard street of 10 new houses in the Maro Bell scene, closed by two pinned grader runs >= 8.0 and owner sign-off.

**Architecture:** A new Blender Python builder (`blender_maro_m6_houses.py`, outside git like M1-M5) imports the M5 script's helpers, builds houses procedurally, runs its own geometry gates (openings, seams, scale, A1-A3) and writes a gate report. It has a fast `hero` mode (empty scene, D1 only, under ~1 min with the turntable) and a `town` mode (opens the M5 .blend, exports the town GLB into this worktree only). Repo-side gates are `node --test` files reading the kit manifest, the gate report and the GLB JSON; Godot-side checks and `m6_view*` plates live in a new partial `MaroBellVerify.M6.cs`, with a single-view flag that skips the M1-M5 probes.

**Tech Stack:** Blender 4.x Python (`bpy`, `bmesh`, `mathutils.bvhtree`), Godot 4.7 .NET (C#), Node 24 `node:test`, atlas-3d MCP `vision_qa` (codex backend).

**Spec:** `.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/spec.md` (approved 2026-11-18, audited). Executors read the spec's D1 table, design table, snap conventions, street table, budgets and grader method directly; this plan does not restate those numbers except where a gate needs them.

## Global Constraints

- All tasks run **sequentially in this one worktree** (`/Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul`, branch `feat/F-234`). They share the builder script and the town GLB. No parallel worktrees.
  - **P3 exception (audit 2026-11-19):** Lanes A and B of Phase P3 run in parallel in this same worktree under the P3 "Lanes" table; their Blender runs are serialised through one `lockf` lock (see Task 3.2 Step 5). From Task 3.0 the M6 builder files are tracked in the local `atlas-3d-plan` git repo (explicit paths only, never `tools/` or `bak-*`).
- **One heavy job at a time** (Blender town export, Godot verify, grader run). Before starting one: `pgrep -fl "Blender|Godot" || echo idle` must print `idle`.
- Builder output goes **only** to `atlas-3d-plan/env/m6/` and this worktree. Never run the M2/M3/M4/M5 script mains (they copy into the root checkout and the F-230 worktree). Never write `env/m1/` or `env/m5/` files.
- Before editing anything in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/` (not tracked in git: `git -C atlas-3d-plan ls-files tools` lists 0 files) or `~/.local/bin/codex-qa` (not in git), copy the file to `atlas-3d-plan/tools/bak-m6-<phase>/` first.
- Godot runs only through `/Users/pasitnusso/.local/bin/godot-bg` or `scripts/godot-verify.sh`, never the Godot binary directly. Plates render windowed (`--headless` has no pixels).
- No heavy build/render inside a trial-and-error loop: tune with the `hero` fast loop (target < 60 s); full Godot verify + plates only when a phase converges. Cap blind retries at **3**, then change approach or ask.
- One roof pitch 50 deg (tan 50 = 1.192), ridge cap 0.15, eaves overhang 0.45 (0.8 until the 2026-11-18 spec amendment), verge 0.5, seams close within 1 mm, horizontal grid 2.5 m, levels 0 / 3.5 / 4.0 / 4.25 / 7.75 (spec "Snap conventions").
- Roof colours: blue `#365B87`, terracotta `#C96E42`, grey slate `#687780`. Plaster tints R >= G >= B, no channel above 240/255 (A4).
- No generated meshes (Tripo / Meshy) and no KayKit or other kit reuse. All assets original.
- Camera rule: every perspective M6 render uses an `M6CamViewN` constant and saves an `m6_view*` PNG, with a matching entry in the M6 sightline pre-gate, so `scripts/tests/env-cam-parity.test.mjs` covers it.
- Commit the town GLB **once per phase end**, not per tuning round (26 MB per commit in a public repo). After every GLB-touching task run `git status --short game-client/assets/models/env/maro-bell` and commit any new Godot-extracted `*.png` + `*.png.import`. (Checked 2026-11-18: the four F-230 `M5_Sanctuary*_Ashlar.png(.import)` files are already tracked in this worktree, so there is no backlog of them to commit.)
- Every gate gets a "prove it can fail" step (a mutation that turns it red, then restore).
- **Owner decision 2026-11-19: kit scale 0.7, scale figure 1.60 m.** All M6 lengths in this plan and the spec are design units; the builder applies `kit_scale` 0.7 uniformly at the end (D1 and every kit design); gates measure design units before the scale; Godot checks, plots, cameras and the street use world metres (see the spec amendment of 2026-11-19).
- **Owner rule 2026-11-18 (overrides the line below):** phase-end look feedback goes to GPT first (atlas-3d `vision_qa`, raw rubric, concept refs attached, message starts `from @claudia`); apply GPT's feedback plus the standing direction (natural, stained, old, cracked, not too exact) and keep building. Plates still go to the owner with links as an FYI, but no phase waits on the owner's look; only the final M6 sign-off does.
- Owner process: each phase ends with plates opened for the owner (`open <files>` plus `~/.local/bin/img-preview-link -m <files>` links) and **no further building until the owner has looked**; owner-pointed fixes come before grader fixes.
- **P4 exception (2026-11-19):** the town GLB set (town GLB + studio-cache copy, `m6_gate_report.json`, manifest, texture PNGs) is committed once per P4 task that changes it (expected 4.0, 4.1c, 4.2, 4.3, and 4.6 only after a fix round), always as one hash-bound set from one export; see the Phase P4 constraints.
- Commits: conventional subject, trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the model actually running the task). Never `--amend`.

**Batch:** 0.4,0.5 (both small, no Godot/Blender run in common; one review gate covers both, see the P0 gate).

## File Structure

| Path | Status | Responsibility |
|---|---|---|
| `atlas-3d-plan/tools/blender_maro_m6_houses.py` | create (outside git) | M6 builder: worktree resolver, `hero` / `town` modes, house builders, geometry gates, `--mutate`, gate report, export + copy |
| `atlas-3d-plan/tools/env_turntable.py` | modify (outside git) | add optional `3q` view (5th PNG) |
| `atlas-3d-plan/tools/m6_fastloop.sh` | create (outside git) | hero build + turntable + contact sheet, prints elapsed seconds |
| `atlas-3d-plan/tools/qa_prompts/m6_env.txt` | create (outside git) | fixed grader prompt text |
| `atlas-3d-plan/tools/jev_env_qa.py` (M6 entry ~L98) | modify | M6 jev nouls |
| `~/.local/bin/codex-qa` (M6 entry L74) | modify | M6 rubric text |
| `atlas-3d-plan/env/m6/` | create (outside git) | builder outputs: `m6_hero_d1.glb`, `maro_bell_m6_town.glb`, `maro_bell_m6_houses.blend`, renders |
| `game-client/src/World/MaroBellVerify.cs` | modify | `M6Only` flag branch in `Run()` and `RenderM1MasterPlanViews()`; call `RenderM6Views` in the full run |
| `game-client/src/World/MaroBellVerify.M6.cs` | create | partial class: `M6CamView*` constants, `VerifyM6EnvRenderPreGate`, `SetupAndVerifyM6Houses`, `RenderM6Views` |
| `game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb` (+ extracted PNGs) | modify | town GLB Godot imports (copied by builder) |
| `game-client/studio-cache/env/m1/maro_bell_m1_masterplan.glb` | modify (gitignored) | the copy `MaroBellVerify` actually loads (L753). **In this worktree it is stale** (17.8 MB, md5 differs from the committed 25.7 MB GLB); the builder refreshes it |
| `game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json` | create (path is a proposal, confirm in Task 0.5 step 1) | designs + modules + snap; read by gates |
| `game-client/assets/models/env/maro-bell/m6-kit/m6_gate_report.json` | create (P1) | builder gate report, carries the GLB sha256 |
| `game-client/assets/models/env/maro-bell/m6-kit/README.md` | create (P3) | kit snap rules |
| `scripts/tests/m6-kit-manifest.test.mjs` | create | A1 proportion + A3 arch gates (P0); A4, snap, variety, roof split later |
| `scripts/tests/m6-house-gates.test.mjs` | create (P1) | gate report + GLB sha + triangle / primitive budgets |
| `scripts/fastcheck.sh`, `scripts/precheck.sh` | modify | wire the M6 node tests |
| `.claude/refined_backlog/F-234-.../qa-register.md` | create | timings, QA register (issue -> screenshot -> severity -> asset -> fix -> result), grader results |
| `.claude/refined_backlog/F-234-.../grader-freeze.sha256` | create | frozen hashes of rubric, prompt and grader wrapper |
| `README.md` (verify probes section ~L247-256) | modify | document `ATLAS_MARO_M6_ONLY` and the M6 gates |

Architecture diagrams: none needed. No service, endpoint or data flow changes; this is an asset pipeline inside existing tools.

Carry-over backlog (`docs/superpowers/ideas.md` L34-39, six F-230 lines): the spec does not assign any of them to M6. This plan takes none. Two touch M6's path and are noted, not fixed: L34 (M4 GPU profile measures the M5 scene; M6 draw calls are measured separately in P3/P4, not through `RunM4UncappedGpuProfile`) and L35 (sun/fog settings in `RenderM1MasterPlanViews` ~L868-905 apply to M6 plates too; M6 inherits them unchanged).

---

## Phase P0: Tooling (detailed)

Owner sees nothing in P0 (spec phase table). The phase still ends with a one-line FYI to the owner: timings + the smoke plate link.

### Task 0.1: Builder skeleton with the M6 input/output contract

**Files:**
- Create: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/blender_maro_m6_houses.py`
- Read only: `atlas-3d-plan/tools/blender_maro_m5_landmarks.py` (helpers L85-416; `main()` L2494-2525 is the export/copy pattern to mirror, but not its `WT_F230` target)

**Interfaces:**
- Produces: CLI `blender -b --python tools/blender_maro_m6_houses.py -- --mode {hero,town,selftest} --worktree <path> [--mutate NAME]`; `resolve_worktree(path) -> str`; constants `OUT_DIR_M6`, `BLEND_M5`; function `export_and_stage(glb_path, worktree) -> list[str]` (returns the destination paths); module alias `m5` for the M5 helpers (`m5.finalize_bm_object`, `m5.add_box`, `m5.add_lathe_profile`, `m5.rev8_bevel`, `m5.rev8_weather`, `m5.add_ashlar_texture`, `m5.get_or_make_pbr_mat`, `m5.SMOOTH_ANGLE_RAD`).

- [ ] **Step 1: Confirm assumptions.** `ls /Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/m5/maro_bell_m5_landmarks.blend` exists (34.3 MB); `/usr/local/bin/blender --version` prints 4.x; `grep -n '^if __name__' tools/blender_maro_m5_landmarks.py` shows the main guard (so importing it runs no build; its import only does `os.makedirs(RENDER_DIR_M5)`). Back up: `mkdir -p tools/bak-m6-p0 && cp tools/env_turntable.py tools/jev_env_qa.py tools/bak-m6-p0/`.

- [ ] **Step 2: Write the skeleton.**

```python
#!/usr/bin/env python3
"""blender_maro_m6_houses.py - Maro Bell M6 (F-234): hero house, modular facade kit, boulevard street.

blender -b --python tools/blender_maro_m6_houses.py -- --mode hero|town|selftest --worktree <F-234 worktree> [--mutate NAME]
  hero:  empty scene, D1 at the origin (front faces -Y), gates, env/m6/m6_hero_d1.glb. Fast loop, no town.
  town:  opens env/m5/maro_bell_m5_landmarks.blend, builds M6 houses, gates, exports env/m6/maro_bell_m6_town.glb,
         saves env/m6/maro_bell_m6_houses.blend, copies the GLB into the F-234 worktree ONLY.
Never writes env/m1 or env/m5, never copies into the root checkout or another feature's worktree.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_maro_m5_landmarks as m5  # noqa: E402  helpers only; never call m5.main()

PLAN = "/Users/pasitnusso/asset-studio-private/atlas-3d-plan"
OUT_DIR_M6 = os.path.join(PLAN, "env", "m6")
BLEND_M5 = os.path.join(PLAN, "env", "m5", "maro_bell_m5_landmarks.blend")
FEATURE = "F-234"
STAGE_RELS = ("game-client/assets/models/env/maro-bell", "game-client/studio-cache/env/m1")
GLB_NAME = "maro_bell_m1_masterplan.glb"  # the name Godot loads (MaroBellVerify.cs L753) and the repo tracks


def resolve_worktree(path):
    """Accept only a worktree whose psrw marker claims F-234; refuse the root checkout and other features."""
    path = os.path.realpath(path)
    git_dir = subprocess.run(["git", "-C", path, "rev-parse", "--absolute-git-dir"],
                             capture_output=True, text=True, check=True).stdout.strip()
    marker = os.path.join(git_dir, "working-feature.json")
    if not os.path.isfile(marker):
        raise SystemExit(f"refusing {path}: no working-feature.json (root checkout or unclaimed worktree)")
    with open(marker) as fh:
        feature = json.load(fh).get("feature")
    if feature != FEATURE:
        raise SystemExit(f"refusing {path}: worktree is claimed by {feature}, not {FEATURE}")
    if not os.path.isfile(os.path.join(path, "game-client", "project.godot")):
        raise SystemExit(f"refusing {path}: no game-client/project.godot")
    return path


def export_and_stage(glb_path, worktree):
    bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", export_yup=True,
                              export_apply=True, export_materials="EXPORT")
    dests = []
    for rel in STAGE_RELS:
        d = os.path.join(worktree, rel)
        os.makedirs(d, exist_ok=True)
        dest = os.path.join(d, GLB_NAME)
        shutil.copy2(glb_path, dest)
        dests.append(dest)
        print(f"[M6 stage] {dest}")
    return dests


def selftest(worktree):
    root = subprocess.run(["git", "-C", worktree, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                          capture_output=True, text=True, check=True).stdout.strip()
    checkout = os.path.dirname(root)  # .../atlas-world-svc (main checkout)
    f230 = os.path.join(checkout, ".claude/worktrees/F-230-maro-bell-m5-romanesque-curved-great-bel")
    for bad in (checkout, f230):
        try:
            resolve_worktree(bad)
        except SystemExit as e:
            print(f"[M6 selftest] PASS refused {bad}: {e}")
        else:
            raise SystemExit(f"[M6 selftest] FAIL accepted {bad}")
    assert resolve_worktree(worktree) == os.path.realpath(worktree)
    print("[M6 selftest] PASS accepted the F-234 worktree")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["hero", "town", "selftest"], required=True)
    ap.add_argument("--worktree", required=True)
    ap.add_argument("--mutate", default=None)
    args = ap.parse_args(argv)
    if args.mode == "selftest":
        selftest(args.worktree)
        return
    worktree = resolve_worktree(args.worktree)
    os.makedirs(OUT_DIR_M6, exist_ok=True)
    if args.mode == "hero":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        # P1 Task 1.1 adds build_d1(...) here; P0 keeps an empty scene plus a stub so the fast loop can be timed.
        bpy.ops.mesh.primitive_cube_add(size=1, location=(5.0, 5.0, 6.93))
        bpy.context.object.scale = (10.0, 10.0, 13.86)
        bpy.context.object.name = "M6_D1_Stub"
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT_DIR_M6, "m6_hero_d1.glb"), export_format="GLB",
                                  export_yup=True, export_apply=True)
        return
    bpy.ops.wm.open_mainfile(filepath=BLEND_M5)
    # P1 Task 1.3 adds: remove the six M1 boulevard houses, build and place D1.
    export_and_stage(os.path.join(OUT_DIR_M6, "maro_bell_m6_town.glb"), worktree)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR_M6, "maro_bell_m6_houses.blend"))


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Run the selftest (it must refuse the root checkout and F-230).**

Run: `cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan && /usr/local/bin/blender -b --python tools/blender_maro_m6_houses.py -- --mode selftest --worktree /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul 2>&1 | grep "M6 selftest"`
Expected: two `PASS refused` lines (root checkout: "no working-feature.json"; F-230: "claimed by F-230" or "no working-feature.json" if that worktree is gone) and `PASS accepted the F-234 worktree`.

- [ ] **Step 4: Prove it can fail.** Temporarily change `FEATURE = "F-230"` and re-run Step 3. Expected: `FAIL accepted .../F-230-...` or a `refusing ...F-234...` exit (non-zero). Restore `FEATURE = "F-234"`, re-run Step 3, PASS again.

- [ ] **Step 5: Town export round-trip (one heavy job).** `pgrep -fl "Blender|Godot" || echo idle` -> `idle`. Then:
Run: `/usr/bin/time -p /usr/local/bin/blender -b --python tools/blender_maro_m6_houses.py -- --mode town --worktree <F-234 worktree> 2>&1 | grep -E "M6 stage|^real"`
Expected: two `[M6 stage]` lines (assets/models/... and studio-cache/...), `real` seconds recorded. Then check the re-exported GLB has the same mesh count as the committed M5 one:

```bash
python3 - <<'PY'
import json, struct, subprocess
def meshes(p):
    b = open(p, "rb").read(); n = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + n]); return len(j.get("meshes", [])), len(j.get("nodes", []))
wt = "/Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul"
new = meshes(f"{wt}/game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb")
old_bytes = subprocess.run(["git", "-C", wt, "show", "HEAD:game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb"], capture_output=True).stdout
open("/tmp/m5_committed.glb", "wb").write(old_bytes)
print("new", new, "committed", meshes("/tmp/m5_committed.glb"))
PY
```
Expected: `new (426, N) committed (426, N)` (spec: 426 meshes). Also `md5 -q` of the two staged copies must now match each other. Then restore the tracked copy, `git checkout -- game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb` (a byte-different re-export of the same scene is not worth a 26 MB commit; the first GLB commit is D1 in Task 1.3). The gitignored `studio-cache` copy keeps the re-export, and that is the file `MaroBellVerify` loads, so Task 0.3 still tests the new output path.

- [ ] **Step 6: Record and commit.** Create `.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md` with a `## Timings` table (`town export: <real> s`) and an empty `## QA register` table with columns `issue | screenshot | severity | asset | fix | result`. The builder lives outside git, so record its sha256 too: `shasum -a 256 tools/blender_maro_m6_houses.py` in the timings section.

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): M6 builder I/O contract and town export timing"
```

### Task 0.2: Blender fast loop with a three-quarter view

**Files:**
- Modify: `atlas-3d-plan/tools/env_turntable.py` (the `for ang in (0, 90, 180, 270)` loop, last 4 lines)
- Create: `atlas-3d-plan/tools/m6_fastloop.sh`

**Interfaces:**
- Consumes: `--mode hero` from Task 0.1 (writes `env/m6/m6_hero_d1.glb`).
- Produces: `tools/m6_fastloop.sh [mutate]` -> `env/m6/renders/fast/d1-{0,90,180,270,3q}.png` + `env/m6/renders/fast/d1-sheet.png`, prints `M6_FASTLOOP_SECONDS=<n>`; exit code = builder exit code (non-zero when a gate fails, from P1 on).

- [ ] **Step 1: Confirm assumptions.** `command -v magick` prints a path (ImageMagick, for the contact sheet). If missing, drop the sheet line and show the five PNGs instead; do not install anything.

- [ ] **Step 2: Add the `3q` view to `env_turntable.py`.** Replace the loop header with:

```python
views = [(0, "0"), (90, "90"), (180, "180"), (270, "270")] + ([(45, "3q")] if "3q" in args[2:] else [])
for ang, tag in views:
    a = math.radians(ang); d = Vector((math.sin(a), -math.cos(a), 0.08 if tag != "3q" else 0.35)).normalized() * (span * 2 + 5)
    cam.location = tgt + d
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = f"{pre}-{tag}.png"; bpy.ops.render.render(write_still=True)
```
Update the docstring usage line to `[flat] [nobar] [3q]`. Without `3q` the output is byte-for-byte the old four files (same names, same camera maths).

- [ ] **Step 3: Write `m6_fastloop.sh`.**

```bash
#!/usr/bin/env bash
# M6 fast loop (F-234): hero D1 build + gates + 5 Workbench views + contact sheet. Target < 60 s.
set -uo pipefail
PLAN=/Users/pasitnusso/asset-studio-private/atlas-3d-plan
WT=/Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul
OUT="$PLAN/env/m6/renders/fast"; mkdir -p "$OUT"
t0=$(date +%s)
mut=(); [ -n "${1:-}" ] && mut=(--mutate "$1")
# bash 3.2 + set -u aborts on an empty "${mut[@]}"; --python-exit-code 1 makes a Python crash fail the loop
/usr/local/bin/blender -b --python-exit-code 1 --python "$PLAN/tools/blender_maro_m6_houses.py" -- --mode hero --worktree "$WT" ${mut[@]+"${mut[@]}"} >"$OUT/build.log" 2>&1
rc=$?
grep -E "^\[M6 (gate|build)\]" "$OUT/build.log"
if [ $rc -eq 0 ]; then
  /usr/local/bin/blender -b --python-exit-code 1 --python "$PLAN/tools/env_turntable.py" -- "$PLAN/env/m6/m6_hero_d1.glb" "$OUT/d1" 3q >"$OUT/turntable.log" 2>&1 || rc=$?
  command -v magick >/dev/null && magick montage "$OUT"/d1-{0,90,180,270,3q}.png -tile 5x1 -geometry +4+4 "$OUT/d1-sheet.png"
fi
echo "M6_FASTLOOP_SECONDS=$(( $(date +%s) - t0 ))"
exit $rc
```
`chmod +x tools/m6_fastloop.sh`.

- [ ] **Step 4: Run it on the P0 stub.**
Run: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/m6_fastloop.sh; echo rc=$?`
Expected: `M6_FASTLOOP_SECONDS=<n>` with n < 60, `rc=0`, five PNGs + `d1-sheet.png` in `env/m6/renders/fast/`. Read `d1-3q.png` once: a grey 10 x 10 x 13.86 box beside the 1.30 m reference box, seen from above at 45 deg.

- [ ] **Step 5: Prove the loop reports failure.** Run `tools/m6_fastloop.sh` after temporarily pointing the turntable call at a missing GLB name (`m6_hero_missing.glb`). Expected `rc` non-zero and no sheet. Restore. (From P1 the builder's own `--mutate` gives the real red cases.)

- [ ] **Step 6: Record and commit.** Add `fast loop (stub): <n> s` and the sha256 of `env_turntable.py` and `m6_fastloop.sh` to `qa-register.md` Timings.

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): record M6 fast loop timing"
```

### Task 0.3: Godot single-view flag that skips the probe checks (RISK: R1)

**Files:**
- Modify: `game-client/src/World/MaroBellVerify.cs` — `Run()` (L51-128), `RenderM1MasterPlanViews()` after `SetupM4WaterSystemMaterials` (~L944) and before `RunM4UncappedGpuProfile` (L1236)
- Create: `game-client/src/World/MaroBellVerify.M6.cs` (the class is `public sealed partial class MaroBellVerify : Node`, L20)
- Modify: `README.md` verify-probes section (~L247-256)

**Interfaces:**
- Consumes: `Save(string dir, string file, bool logPerf = false)` (L2781), `Report(string, bool)`, `SetupAndVerifyM5Landmarks(Node3D m1Root, Node3D navDebugRoot)` (L1242), `EnvRenderPreGate.CheckCameraSightline(PhysicsDirectSpaceState3D space, Vector3 camPos, Aabb targetBounds, Rid[]? excludeRids = null, float maxOcclusionRatio = 0.4f, Func<Vector3, Vector3, string?>? extraOccluder = null)` (EnvRenderPreGate.cs L57).
- Produces: env flag `ATLAS_MARO_M6_ONLY=1` (proposed name; needs `ATLAS_VERIFY_MARO_BELL=1` and `ATLAS_RENDER_MARO_BELL=<dir>`); `private static bool M6Only`; `private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView1`; `private async Task RenderM6Views(Node3D m1Root, Camera3D m1Cam, string outDir)`; `private void VerifyM6EnvRenderPreGate(Node3D m1Root)`; plate `m6_view1_d1_street_3q_raw.png`.

- [ ] **Step 1: Confirm assumptions.** Read `MaroBellVerify.cs` L1560-1652 (`VerifyM5EnvRenderPreGate`: how `camChecks` tuples, subject prefixes and `extraOccluder` are built) and L934-945 (camera + water setup). Note the flag read site is `game-client/src/VerticalSliceRoot.cs:197` (not `src/World/`). `head -20 ~/.local/bin/godot-bg` to confirm it forwards arguments to the mono build.

- [ ] **Step 2: Baseline the cost of a full run** (the number the flag must beat). One heavy job:

```bash
cd /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul
mkdir -p /tmp/m6-p0-full
/usr/bin/time -p env ATLAS_VERIFY_MARO_BELL=1 ATLAS_RENDER_MARO_BELL=/tmp/m6-p0-full /Users/pasitnusso/.local/bin/godot-bg --path game-client --quit-after 60000 > /tmp/m6-p0-full.log 2>&1
grep -E "VERDICT|^real" /tmp/m6-p0-full.log; grep -c "POC-0" /tmp/m6-p0-full.log
```
Expected: `[MaroBellVerify] VERDICT PASS` on the Task 0.1 re-export (this is also the M1-M5 regression check for the new output path), `real` seconds, and a POC line count > 0. If VERDICT FAIL, stop: the re-export changed the scene; debug before going on.

- [ ] **Step 3: Check the spec's camera assumption (spec "Assumptions to verify in P0").** Open `/tmp/m6-p0-full/m1_view4b_godot_boulevard_eye.png` and `/tmp/m6-p0-full/m5_view3_south_boulevard_hero_shot2_raw.png`. From the code: View 4b stands at Godot z = 80 (Blender y = -80) and Shot 2 (`M5CamView3`) at z = 58 (y = -58), both looking north (toward -z). The planned stretch is y = -120..-72 (Godot z = 72..120), so **most of it is behind both cameras**; only y = -80..-72 is in front of View 4b. Record in `qa-register.md` what the two plates actually show. This is the owner's call (it changes the spec's street choice): put it in the P0 owner FYI with two options, (a) keep the stretch and judge it with M6's own cameras looking north from about y = -125, or (b) use the spec's extension y = -72..-42 (in front of both cameras). P1 does not wait on it (D1 is placed on a provisional plot); P4 does.

- [ ] **Step 4: Write `MaroBellVerify.M6.cs`.** Mirror `VerifyM5EnvRenderPreGate` exactly for one entry; keep the tuple shape `("<id>", M6CamViewN.Pos, <aabbVar>, <subjectArray>)` and declare the Aabb as `var name = new Aabb(new Vector3(...), new Vector3(...));` (the parity gate parses both forms).

```csharp
using System.Threading.Tasks;
using Godot;

namespace AtlasWorld.World  // assumption: copy the namespace line from MaroBellVerify.cs
{
    public sealed partial class MaroBellVerify
    {
        // F-234 M6: hero house D1 on its provisional west-curb plot (Blender x = -22.5..-12.5, y = -98.5..-88.5 -> Godot z = 88.5..98.5).
        private static bool M6Only => OS.GetEnvironment("ATLAS_MARO_M6_ONLY") == "1";

        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView1 = (new Vector3(4.0f, 11.0f, 80.0f), new Vector3(-17.5f, 14.5f, 93.5f));

        private async Task RenderM6Views(Node3D m1Root, Camera3D m1Cam, string outDir)
        {
            VerifyM6EnvRenderPreGate(m1Root);
            m1Cam.Projection = Camera3D.ProjectionType.Perspective;
            m1Cam.Fov = 54f;
            m1Cam.Position = M6CamView1.Pos;
            m1Cam.LookAt(M6CamView1.LookAt, Vector3.Up);
            await Save(outDir, "m6_view1_d1_street_3q_raw.png");
        }

        private void VerifyM6EnvRenderPreGate(Node3D m1Root)
        {
            var m6D1Target = new Aabb(new Vector3(-22.6f, 7.0f, 88.4f), new Vector3(10.6f, 15.0f, 10.2f));
            string[] d1Subject = { "M6_D1_", "M1_Z2_Blvd_W_04" };  // P1 drops the M1 name once D1 replaces it
            // Body: copy the camChecks loop of VerifyM5EnvRenderPreGate (L1600-1650) with this single entry:
            // ("M6_View1_D1Street3Q", M6CamView1.Pos, m6D1Target, d1Subject),
            // and the same Report(...) wording pattern prefixed "F-234 M6".
            // AUDIT FIX: the M5 occluder filter (MaroBellVerify.cs ~L1617) only counts M5_* meshes and M1 houses have no
            // colliders, so a verbatim copy can never be blocked. In this copy the occluder set is every mesh named
            // M1_Z2_*, M1_DistrictHouse_* or M6_*, minus the subject. Prove it red once: aim the target behind a house.
        }
    }
}
```
The camera values are provisional (Godot terrain at this plot is about y 7.65-9.25 from the M1 stair heights); retune at most 3 times from the single-view run.

- [ ] **Step 5: Wire the flag into `MaroBellVerify.cs`.** At the top of `Run()`:

```csharp
            if (M6Only)
            {
                string m6Out = OS.GetEnvironment("ATLAS_RENDER_MARO_BELL");
                if (Report("ATLAS_MARO_M6_ONLY has ATLAS_RENDER_MARO_BELL set", !string.IsNullOrEmpty(m6Out)))
                    await RenderM1MasterPlanViews(m6Out);
                return;
            }
```
In `RenderM1MasterPlanViews`, right after `var (m4ShaderMats, waterMeshes, wetBankMeshes, mistParticles) = SetupM4WaterSystemMaterials(m1Root);` and its 6-frame wait (~L944), before the "M1 View 4" block:

```csharp
            if (M6Only)
            {
                SetupAndVerifyM5Landmarks(m1Root, navDebugRoot);  // M5 materials, so the sanctuary looks right behind the street
                for (int w = 0; w < 3; w++) await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                await RenderM6Views(m1Root, m1Cam, outDir);
                _vp = prevVp;
                m1Vp.QueueFree();
                return;
            }
```
In the full path, insert `await RenderM6Views(m1Root, m1Cam, outDir);` immediately before `await RunM4UncappedGpuProfile(...)` (L1236).

- [ ] **Step 6: Build and run the parity gate.**
Run: `dotnet build game-client/GameClient.csproj -nologo -v q 2>&1 | tail -3 && node --test scripts/tests/env-cam-parity.test.mjs 2>&1 | grep -E "^ℹ (pass|fail)"`
Expected: build `0 Error(s)`; `ℹ pass 2`, `ℹ fail 0` (the file has 2 tests; adjust if it has more, but fail must be 0).

- [ ] **Step 7: Single-view run and timing.**

```bash
mkdir -p /tmp/m6-p0-one
/usr/bin/time -p env ATLAS_VERIFY_MARO_BELL=1 ATLAS_MARO_M6_ONLY=1 ATLAS_RENDER_MARO_BELL=/tmp/m6-p0-one /Users/pasitnusso/.local/bin/godot-bg --path game-client --quit-after 60000 > /tmp/m6-p0-one.log 2>&1
grep -E "VERDICT|F-234 M6|^real" /tmp/m6-p0-one.log; grep -c "POC-0" /tmp/m6-p0-one.log; ls /tmp/m6-p0-one
```
Expected: `VERDICT PASS`, the `F-234 M6` sightline line PASS, POC count **0**, only `m6_view1_d1_street_3q_raw.png` in the dir, and `real` well below Step 2's number. Record both numbers in `qa-register.md` (spec: "P0 measures and records it"; the 26.9 MB GLB load is the floor).

- [ ] **Step 7b (audit fix): make the parity gate read the new file.** `scripts/tests/env-cam-parity.test.mjs` reads only `MaroBellVerify.cs` (L9, L171). Change the live test to read every `game-client/src/World/MaroBellVerify*.cs` and join them, so cameras in `MaroBellVerify.M6.cs` are audited. Without this, 8(a) cannot go red.

- [ ] **Step 8: Prove it can fail.** (a) Parity: change `m1Cam.Position = M6CamView1.Pos;` to `new Vector3(1.0f, 2.0f, 3.0f)`, run the parity test: expect `fail 1` naming `m6_view1_d1_street_3q_raw.png`; restore. (b) Probe skip: the POC count of Step 2 (> 0) vs Step 7 (0) shows the grep discriminates. (c) Flag guard: run Step 7 without `ATLAS_RENDER_MARO_BELL`: expect `FAIL  ATLAS_MARO_M6_ONLY has ATLAS_RENDER_MARO_BELL set` and `VERDICT FAIL`.

- [ ] **Step 9: README.** Under the verify-probes block add:

```markdown
**Maro Bell M6 single-view loop (F-234).** `ATLAS_MARO_M6_ONLY=1` with `ATLAS_VERIFY_MARO_BELL=1` and `ATLAS_RENDER_MARO_BELL=<dir>` loads the town GLB, sets up M5 materials and renders only the `m6_view*` plates; it skips every probe check (folk girl, POC 01-05, M1-M5 views). Use it to tune M6 cameras and materials; the full run (no `ATLAS_MARO_M6_ONLY`) is the gate.
```

- [ ] **Step 10: Commit.** Include any `.uid` Godot created for the new file (`git status --short game-client/src/World`).

```bash
git add game-client/src/World/MaroBellVerify.cs game-client/src/World/MaroBellVerify.M6.cs game-client/src/World/MaroBellVerify.M6.cs.uid README.md .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): M6 single-view render flag and first m6_view camera"
```
(drop the `.uid` path if Godot did not create one.)

### Task 0.4: Extend the M6 grader rubrics, write the fixed prompt, freeze

**Files:**
- Modify: `~/.local/bin/codex-qa` L74 (M6 tuple); back up to `atlas-3d-plan/tools/bak-m6-p0/codex-qa`
- Modify: `atlas-3d-plan/tools/jev_env_qa.py` L98-105 (M6 entry)
- Create: `atlas-3d-plan/tools/qa_prompts/m6_env.txt`
- Create: `.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256`

**Interfaces:**
- Produces: frozen rubric + prompt; check command `(cd ~ && shasum -a 256 -c <worktree>/.claude/refined_backlog/F-234-.../grader-freeze.sha256)`; every scored run (P2-P4) passes the **exact** text of `m6_env.txt` as `vision_qa`'s `prompt`.

- [ ] **Step 1: Back up.** `cp ~/.local/bin/codex-qa /Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/bak-m6-p0/codex-qa`.

- [ ] **Step 2: codex-qa L74.** Replace the M6 tuple's second string with:

```text
Real 3D recessed doors and windows with frames, mullions and inset glass; shutters as separate pieces with visible depth; structurally coherent timber framing (posts and beams sized by role, braces only in some panels, no uniform grid); stone ground floors under warm cream plaster, not flat white; steep blue (#365B87) tile roofs with deep eaves, visible tile courses and thickness, ridge caps, dormers or street-facing gables; balconies with real rails on brackets; flower boxes with flowers; tall narrow proportions; modules that meet cleanly on one shared snap grid (no gaps, floating parts or mismatched scale); signs of age (grime in recesses, wear, lines not ruler-straight). Do not penalize for missing M7 assets.
```
(The L61 summary line stays as is.)

- [ ] **Step 3: jev_env_qa.py M6 `nouls`.** Keep the two existing keys and add:

```python
            "shutters_balconies_flowers": "Do the windows carry separate shutters with depth, and do balconies (real rails on brackets) and flower boxes with flowers read clearly?",
            "blue_tile_roof_silhouette": "Are the roofs steep blue tile with deep eaves, visible tile courses, ridge caps and dormers or street-facing gables, giving a distinctive silhouette?",
            "modular_snap_consistency": "Do walls, corners, floors and roofs meet without gaps, overlaps or scale mismatches, as if built from one modular kit on a shared grid?",
```

- [ ] **Step 4: Prompt file** `tools/qa_prompts/m6_env.txt` (no mention of revisions, fixes, intent or previous scores):

```text
You are grading environment art for a stylised fantasy town called Maro Bell.
The images are orthographic and perspective plates of town houses, a 1.30 m reference figure for scale,
a sheet of the modular building pieces, a street of houses, close crops of those plates, and three concept
references. Judge the houses against the references and the rubric only.
Score each rubric item from 0 to 10, give an overall score from 0 to 10, and list concrete visible defects
with the image they appear in. Do not reward effort or explanation; judge only what the images show.
```

- [ ] **Step 5: Dry run.** Call atlas-3d MCP `vision_qa` with `images: ["/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/m6/renders/fast/d1-3q.png"]`, `rubric: "env"`, `milestone: "M6"`, `structured: true`, `prompt: <exact file text>`, `dry_run: true`. Expected: the returned command/rubric text contains "shutters as separate pieces" and "snap grid". (Load the tool first with ToolSearch `select:mcp__atlas-3d__vision_qa`.)

- [ ] **Step 6: Freeze.**

```bash
cd ~ && shasum -a 256 .local/bin/codex-qa asset-studio-private/atlas-3d-plan/tools/jev_env_qa.py \
  asset-studio-private/atlas-3d-plan/tools/qa_prompts/m6_env.txt asset-studio-private/atlas-3d-plan/tools/atlas_3d_mcp.py \
  > /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul/.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256
cd ~ && shasum -a 256 -c /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul/.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256
```
Expected: four `: OK` lines. (These files are not in any git repo, so the hashes in this committed file are the "revision" each submission records. `atlas_3d_mcp.py` is included because it builds the codex-qa call.)

- [ ] **Step 7: Prove it can fail.** Copy the freeze file to `/tmp/freeze-bad.sha256`, flip one hex character of the prompt line, run `cd ~ && shasum -a 256 -c /tmp/freeze-bad.sha256`. Expected: `m6_env.txt: FAILED` and non-zero exit. Delete the temp file.

- [ ] **Step 8: Commit.** Add a `## Grader` section to `qa-register.md`: "Frozen 2026-11-.. (grader-freeze.sha256). Any change to these four files restarts scoring for every build being compared (spec (f)). M5's 7.5 was under the old M6-less rubric and is not comparable."

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256 .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): freeze M6 grader rubric and prompt"
```

### Task 0.5: A1 proportion and A3 arch manifest gates

**Files:**
- Create: `game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json`
- Create: `scripts/tests/m6-kit-manifest.test.mjs`
- Modify: `scripts/fastcheck.sh` (after the 4b parity block, ~L83), `scripts/precheck.sh` (function next to `env_cam_parity_tests` L556; entries in `GROUP_node` ~L686 and `SERIAL_PLAN` ~L712)

**Interfaces:**
- Produces: manifest schema used by every later gate and by the builder (single source of the design numbers):
  `{ "version": 1, "snap": { "grid_m": 2.5, "levels_m": [0, 3.5, 4.0, 4.25, 7.75], "pitch_deg": 50, "ridge_cap_m": 0.15, "eaves_overhang_m": 0.8, "verge_m": 0.5, "seam_tol_m": 0.001 }, "designs": [ { "id", "name", "storeys", "footprint_m": [w, d], "unit_widths_m": [..], "eaves_m", "roof_span_m", "ridge_m", "secondary_roofs": [ { "name", "roof_span_m", "ridge_m" } ] } ], "modules": [ { "id", "kind", "head" } ] }`. `kind` in `door | window | wall | roof | ...`; `head` in `"arched" | "rect" | null`. P3 adds `origin_m`, `level_m`, `tris` to modules and `variations` to the file.
- Exports from the test file: `expectedRidge(eaves, span, cap)`, `checkProportion(manifest) -> string[]`, `checkArches(manifest) -> string[]`.

- [ ] **Step 1: Confirm the path.** `ls game-client/assets/models/env/maro-bell/` (exists). The `m6-kit/` folder is a proposal: Godot never loads the kit, and a folder under `content/` would trigger the content spine gates in `fastcheck.sh` (`^content/`). Keep it here unless the reviewer objects.

- [ ] **Step 2: Write the manifest** (numbers from the spec design table; `ridge_m` includes the cap):

```json
{
  "version": 1,
  "snap": { "grid_m": 2.5, "levels_m": [0, 3.5, 4.0, 4.25, 7.75], "pitch_deg": 50, "ridge_cap_m": 0.15, "eaves_overhang_m": 0.8, "verge_m": 0.5, "seam_tol_m": 0.001 },
  "designs": [
    { "id": "D1", "name": "hero house", "storeys": 2, "footprint_m": [10.0, 10.0], "unit_widths_m": [10.0], "eaves_m": 7.75, "roof_span_m": 10.0, "ridge_m": 13.86,
      "secondary_roofs": [ { "name": "front cross-gable", "roof_span_m": 5.0, "ridge_m": 10.88 } ] },
    { "id": "D2", "name": "narrow gable-front", "storeys": 2, "footprint_m": [7.5, 10.0], "unit_widths_m": [7.5], "eaves_m": 7.75, "roof_span_m": 7.5, "ridge_m": 12.37, "secondary_roofs": [] },
    { "id": "D3", "name": "1-storey gable-front shop", "storeys": 1, "footprint_m": [5.0, 7.5], "unit_widths_m": [5.0], "eaves_m": 3.5, "roof_span_m": 5.0, "ridge_m": 6.63, "secondary_roofs": [] },
    { "id": "D4", "name": "shop house", "storeys": 2, "footprint_m": [10.0, 10.0], "unit_widths_m": [10.0], "eaves_m": 7.75, "roof_span_m": 10.0, "ridge_m": 13.86, "secondary_roofs": [] },
    { "id": "D5", "name": "L-shaped corner house", "storeys": 2, "footprint_m": [10.0, 10.0], "unit_widths_m": [10.0], "eaves_m": 7.75, "roof_span_m": 10.0, "ridge_m": 13.86,
      "secondary_roofs": [ { "name": "wing", "roof_span_m": 5.0, "ridge_m": 10.88 } ] },
    { "id": "D6", "name": "stone-only workshop", "storeys": 2, "footprint_m": [7.5, 7.5], "unit_widths_m": [7.5], "eaves_m": 7.75, "roof_span_m": 7.5, "ridge_m": 12.37, "secondary_roofs": [] },
    { "id": "D7", "name": "terrace pair", "storeys": 2, "footprint_m": [15.0, 10.0], "unit_widths_m": [7.5, 7.5], "eaves_m": 7.75, "roof_span_m": 7.5, "ridge_m": 12.37, "secondary_roofs": [] }
  ],
  "modules": [
    { "id": "door_front_arched", "kind": "door", "head": "arched" },
    { "id": "window_ground_rect", "kind": "window", "head": "rect" },
    { "id": "window_upper_rect", "kind": "window", "head": "rect" },
    { "id": "window_upper_mullioned", "kind": "window", "head": "rect" },
    { "id": "window_dormer_rect", "kind": "window", "head": "rect" }
  ]
}
```

- [ ] **Step 3: Write the gate test.**

```javascript test:scripts/tests/m6-kit-manifest.test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
export const MANIFEST_PATH = path.join(REPO_ROOT, 'game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json');
const TAN50 = Math.tan((50 * Math.PI) / 180);
const RIDGE_TOL = 0.01; // design-table numbers are rounded to 1 cm
const LEVEL_TOL = 0.05; // spec scale gate: eaves on snap level +/- 0.05

export function expectedRidge(eaves, span, cap) {
  return eaves + (span / 2) * TAN50 + cap;
}

// A1 (spec "Art-direction checks"): ridge (cap included) >= 1.3 x every street-facade unit width,
// declared ridges agree with eaves + span/2 x tan 50 + cap, eaves on their snap level, ridge in its band.
export function checkProportion(manifest) {
  const cap = manifest.snap.ridge_cap_m;
  const errors = [];
  for (const d of manifest.designs) {
    const want = expectedRidge(d.eaves_m, d.roof_span_m, cap);
    if (Math.abs(want - d.ridge_m) > RIDGE_TOL) errors.push(`${d.id}: ridge_m ${d.ridge_m} != eaves + span/2 x tan50 + cap = ${want.toFixed(3)}`);
    for (const w of d.unit_widths_m) {
      if (d.ridge_m < 1.3 * w) errors.push(`${d.id}: A1 ridge ${d.ridge_m} < 1.3 x unit width ${w} (ratio ${(d.ridge_m / w).toFixed(2)})`);
    }
    const level = d.storeys === 1 ? 3.5 : 7.75;
    if (Math.abs(d.eaves_m - level) > LEVEL_TOL) errors.push(`${d.id}: eaves ${d.eaves_m} not on the ${level} snap level`);
    const [lo, hi] = d.storeys === 1 ? [6, 7] : [11, 14];
    if (d.ridge_m < lo || d.ridge_m > hi) errors.push(`${d.id}: ridge ${d.ridge_m} outside the ${lo}-${hi} m band`);
    for (const r of d.secondary_roofs) {
      const w2 = expectedRidge(d.eaves_m, r.roof_span_m, cap);
      if (Math.abs(w2 - r.ridge_m) > RIDGE_TOL) errors.push(`${d.id} ${r.name}: ridge_m ${r.ridge_m} != ${w2.toFixed(3)}`);
      if (r.ridge_m >= d.ridge_m) errors.push(`${d.id} ${r.name}: ridge ${r.ridge_m} not below the main ridge ${d.ridge_m}`);
    }
  }
  return errors;
}

// A3: arched heads only on door modules.
export function checkArches(manifest) {
  return manifest.modules
    .filter((m) => m.head === 'arched' && m.kind !== 'door')
    .map((m) => `${m.id}: A3 ${m.kind} has an arched head; only doors may`);
}

const load = () => JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf8'));

test('live M6 kit manifest has D1-D7 and passes A1 and A3', () => {
  const m = load();
  assert.deepEqual(m.designs.map((d) => d.id), ['D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7']);
  assert.deepEqual(checkProportion(m), []);
  assert.deepEqual(checkArches(m), []);
});

test('A1 goes red when D2 is widened to 10.0 m', () => {
  const m = load();
  m.designs.find((d) => d.id === 'D2').unit_widths_m = [10.0];
  assert.match(checkProportion(m).join('\n'), /D2: A1 ridge 12\.37 < 1\.3 x unit width 10/);
});

test('ridge formula goes red when D1 roof drops 10 cm', () => {
  const m = load();
  m.designs.find((d) => d.id === 'D1').ridge_m = 13.76;
  assert.match(checkProportion(m).join('\n'), /D1: ridge_m 13\.76 !=/);
});

test('scale goes red when a 2-storey eaves leaves its snap level', () => {
  const m = load();
  const d4 = m.designs.find((d) => d.id === 'D4');
  d4.eaves_m = 7.85;
  d4.ridge_m = expectedRidge(7.85, 10, 0.15);
  assert.match(checkProportion(m).join('\n'), /D4: eaves 7\.85 not on the 7\.75 snap level/);
});

test('secondary roof above the main ridge goes red', () => {
  const m = load();
  m.designs.find((d) => d.id === 'D1').secondary_roofs[0].ridge_m = 14.5;
  assert.match(checkProportion(m).join('\n'), /D1 front cross-gable: ridge 14\.5 not below/);
});

test('A3 goes red when a window gets an arched head', () => {
  const m = load();
  m.modules.find((x) => x.id === 'window_ground_rect').head = 'arched';
  assert.deepEqual(checkArches(m), ['window_ground_rect: A3 window has an arched head; only doors may']);
});
```

Verify-Cmd: node --test scripts/tests/m6-kit-manifest.test.mjs

- [ ] **Step 4: Run it before the manifest exists, then after.** Move the manifest aside, run the Verify-Cmd: expect `ENOENT` failure in test 1 (red for the right reason). Restore, run again. Expected: `ℹ pass 6`, `ℹ fail 0`.

- [ ] **Step 5: Prove the mutations are not vacuous.** In test 'A1 goes red ...', temporarily set the width to `[7.5]`: the test must FAIL (no match). Restore.

- [ ] **Step 6: Wire into checks.** `scripts/fastcheck.sh`, after the 4b block:

```bash
# 4c. M6 kit gates (F-234) whenever the kit folder changes (touched test files already run via DIRECT_MJS)
if grep -qE '^game-client/assets/models/env/maro-bell/m6-kit/' <<<"$CHANGED"; then
  run_step "M6 kit gates (F-234)" node --test "$REPO_ROOT/scripts/tests/m6-kit-manifest.test.mjs"
fi
```
`scripts/precheck.sh`: add `m6_kit_tests() { ( cd "$REPO_ROOT" && node --test scripts/tests/m6-kit-manifest.test.mjs ) }` after `env_cam_parity_tests`, and the line `"M6 kit gates (F-234)|m6_kit_tests"` after the `env camera parity (F-232)` line in both `GROUP_node` and `SERIAL_PLAN`.
Run: `./scripts/fastcheck.sh 2>&1 | tail -15`
Expected: overall exit 0, with either the `M6 kit gates (F-234)` step or the touched-test `node --test` step running the new file (which one depends on how `fastcheck.sh` computes `CHANGED`; read its first 75 lines to know which). Also `bash -n scripts/precheck.sh` prints nothing.

- [ ] **Step 7: Commit.**

```bash
git add game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json scripts/tests/m6-kit-manifest.test.mjs scripts/fastcheck.sh scripts/precheck.sh
git commit -m "test(F-234): M6 kit manifest with A1 proportion and A3 arch gates"
```

### P0 phase gate

- [ ] **Verify:** `node --test scripts/tests/m6-kit-manifest.test.mjs scripts/tests/env-cam-parity.test.mjs` (fail 0); `dotnet build game-client/GameClient.csproj -nologo -v q` (0 errors); `./scripts/fastcheck.sh` exit 0; `(cd ~ && shasum -a 256 -c <freeze file>)` 4 OK; fast loop < 60 s on the stub; single-view run VERDICT PASS with POC count 0; one fresh full run VERDICT PASS after the C# edits (audit fix: the Step 2 run predates them, so it cannot show the flag does not leak into the full path).
- [ ] **Review (one consolidated, RISK: R1** because it changes verify C# and gate wiring): one `code-reviewer` subagent on the P0 diff (`git diff 6eb528fc7..HEAD`) plus the three files outside git (`blender_maro_m6_houses.py`, `env_turntable.py`, `m6_fastloop.sh`) and the two rubric edits. Brief it open-ended: "what is broken, regressed, or able to pass while wrong? Can the single-view flag leak into the full run? Can the builder write outside the F-234 worktree?" Do not hand it these conclusions.
- [ ] **One fix round** for HIGH findings (fresh subagent), one scoped re-review. MEDIUM/LOW go to `docs/superpowers/ideas.md` as one line each.
- [ ] **Refactor:** `/simplify` on the P0 diff; re-run the Verify line.
- [ ] **Owner FYI (no approval wait, spec says owner sees nothing in P0):** one message with the timings (fast loop, single-view, full run), `img-preview-link -m /tmp/m6-p0-one/m6_view1_d1_street_3q_raw.png` link, and the Task 0.3 Step 3 camera finding with options (a)/(b). The street-location answer is needed before P4, not before P1.

---

## Phase P1: Hero house blockout (detailed)

Goal of the phase: D1 massing at the spec dimensions with real openings, timber layout, roof, balcony and dormers; flat colours only (no materials polish). Owner approves proportions.

### Task 1.1: D1 geometry in the builder (`hero` mode)

**Files:**
- Modify: `atlas-3d-plan/tools/blender_maro_m6_houses.py` (back up to `tools/bak-m6-p1/` first)
- Read: spec sections "The hero house (D1)" (table + timber frame logic + real-3D features) and "Snap conventions"; `m6_kit_manifest.json` (D1 entry)

**Interfaces:**
- Consumes: `m5.finalize_bm_object(bm, name, mat_list, collection, smooth_faces=False)`, `m5.add_box(bm, center, size_xyz, mat_idx=0, mat_top=None, rot_euler=None)`, `m5.add_lathe_profile(...)` (not needed for D1 unless a round flower pot is wanted), `m5.get_or_make_pbr_mat(name, rgba, roughness=0.45, ...)`.
- Produces:
  - `load_manifest(worktree) -> dict` (reads `m6-kit/m6_kit_manifest.json`; the builder takes eaves, span, ridge, cap from it, never retypes them)
  - `build_d1(coll, manifest, mutate=None) -> dict` building at the origin, front wall plane at y = 0 facing -Y, footprint x 0..10, y 0..10, ground floor at z = 0. Returns a **layout record**: `{"openings": [{"id", "module", "kind", "head", "centre", "normal", "recess_m", "clear_h_m"}], "upper_panels": [{"bay", "face", "pattern"}], "levels": {"eaves", "ridge_incl_cap", "top_plate_top", "roof_underside_min"}, "plinth_bottom_z", "arch_segments", "objects": [names]}`.
  - Blender objects (become Godot nodes) named `M6_D1_<Part>`: `Stone`, `Timber`, `Plaster`, `Roof`, `Glass`, `Interior`, `DoorLeaf`, `Shutters`, `Balcony`, `Flowers`, plus an empty `M6_D1_Origin` at the module origin.
  - Material names `M6_Stone`, `M6_Timber`, `M6_Plaster`, `M6_RoofBlue`, `M6_Glass`, `M6_Interior`, `M6_Flowers` (flat blockout colours; P2 replaces them). Roof colour `#365B87`.

- [ ] **Step 1: Confirm assumptions.** `grep -n "def add_box\|def finalize_bm_object\|def get_or_make_pbr_mat" tools/blender_maro_m5_landmarks.py` (L416, L357, L252) and read those three functions (~60 lines) to learn their arguments. `finalize_bm_object` runs `rev8_bevel` / `rev8_weather` only for names in `m5.REV8_BEVEL` and only when the bmesh has no UV layer; M6 names are not in the dict, so P1 geometry stays unbevelled (intended for a blockout).

- [ ] **Step 2: Build order** (one function per part, each a few dozen lines of bmesh boxes and extrusions; walls are built as panels **around** openings, never boolean cuts):
  1. Stone ground floor: 4.0 tall, 0.5 thick, bays window/door/window/window on the front; plinth running from z = 0 down to `plinth_bottom_z = -1.0` (hero mode; town mode sets it from terrain in Task 1.3).
  2. Front door: arched opening 1.8 x 3.2, semicircular head springing at 2.3, **>= 16 segments** (record `arch_segments`), recessed 0.35 in a stone reveal, separate `DoorLeaf` at the back of the reveal.
  3. Ground windows 1.2 x 1.8, sill 1.0, glass 0.25 back; upper windows 1.1 x 1.6 (one mullioned), sill 0.8 above the upper floor, glass 0.12 back; each with a frame and a dark `Interior` box 0.6 m behind the glass.
  4. Floor band 0.25 (4.0-4.25), jetty: upper floor front 0.45 forward of the stone face, joist ends every 1.25 m under it.
  5. Upper floor 3.5 tall (4.25-7.75), 0.3 walls, `Plaster` infill panels with `Timber` 0.06 proud: sill beam 0.25, corner posts 0.28, main posts 0.22 at bay lines, window studs 0.15 only beside windows, top plate 0.25; braces 45-60 deg only in end bays and flanking the balcony, on <= 40% of upper panels; no panel pattern repeated across > 2 adjacent bays. Record every panel in `upper_panels`.
  6. Shutters: a pair per window, 0.65 (ground) / 0.60 (upper) wide, 0.06 thick, 0.04 off the wall, open beside the window (never across the ray path of the openings gate).
  7. Balcony bays 2-3: 5.0 x 1.0 at upper floor level, rail 1.0, on 3 brackets.
  8. Roof: 50 deg, ridge parallel to the street, span 10.0, eaves 0.8, verge 0.5, ridge cap 0.15; stepped tile courses with visible thickness (blockout: course strips, no per-tile geometry yet); front cross-gable span 5.0 over bays 2-3 (ridge 10.88 incl. cap) with its valleys; 2 dormers on the front slope with 1.0 x 1.2 rectangular windows and their own small blue roofs, cutting the main roof; stone chimney 0.9 x 0.9 rising 1.2 above the ridge.
  9. Flower boxes 0.9 x 0.25 x 0.25 under each upper window and on the balcony rail (blockout: boxes with a green top).
  10. Call `m5.finalize_bm_object` once per `M6_D1_<Part>` and add the `M6_D1_Origin` empty.

- [ ] **Step 3: Hook into `hero` mode** in place of the P0 stub: `layout = build_d1(coll, load_manifest(worktree), args.mutate)`; keep the export to `env/m6/m6_hero_d1.glb`; dump `layout` to `env/m6/m6_d1_layout.json`.

- [ ] **Step 4: Run the fast loop.**
Run: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/m6_fastloop.sh; echo rc=$?`
Expected: `rc=0`, `M6_FASTLOOP_SECONDS` < 60 (record the real-geometry number; if > 60 s, profile the build before adding detail), five views + sheet. Read `d1-0.png` (front) and `d1-3q.png` and check by eye: four ground bays with the door in bay 2, jetty, balcony under the cross-gable, two dormers, chimney, the 1.30 m box at a door that is about 2.5x its height. Tuning rounds use only this loop (max 3 blind retries per defect).

- [ ] **Step 5: Commit** (the builder is outside git, so the commit records its hash and the layout dump's key numbers in `qa-register.md`: eaves, ridge, arch segments, triangle count printed by the builder).

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): D1 blockout geometry recorded"
```

### Task 1.2: D1 geometry gates in the builder, each proven red

**Files:**
- Modify: `atlas-3d-plan/tools/blender_maro_m6_houses.py`

**Interfaces:**
- Consumes: the layout record from `build_d1`.
- Produces: `run_gates(layout, objs, manifest, terrain=None) -> list[dict]` with entries `{"id", "ok", "detail"}` and these ids: `openings_real`, `arch_segments_16`, `door_height`, `eaves_level`, `ridge_band`, `a1_ratio`, `roof_top_plate_seam`, `a2_brace_share`, `a2_pattern_repeat`, `a3_arch_only_doors`, `foundation_below_terrain`, `d1_tris_20000`. Printed as `[M6 gate] PASS|FAIL <id> <detail>`; any FAIL makes the builder exit 1. `--mutate` values: `fill_window`, `drop_roof_10cm`, `arch_window`, `scale_1_2`, `lift_plinth`, `brace_every_panel`.

- [ ] **Step 1: Write the gates** (all in Blender, exact data, fast-loop speed):
  - `openings_real`: build one `mathutils.bvhtree.BVHTree.FromBMesh` over all `M6_D1_*` meshes (evaluated, world space). For each opening, cast from `centre + normal * 1.0` along `-normal`; the first hit must be on `Glass` or `DoorLeaf` and at distance >= `1.0 + recess_m - 0.005`. A wall face in front fails it.
  - **Audit fix, applies to `door_height`, `eaves_level`, `ridge_band`, `a1_ratio`, `roof_top_plate_seam`:** measure from the evaluated world-space bounds of the built objects, relative to the `M6_D1_Origin` empty (town mode lifts the house about 8.5 m), never from the `layout` record. The `drop_roof_10cm` and `scale_1_2` mutations move objects only, so a record-based gate stays green.
  - `arch_segments_16`: `layout["arch_segments"] >= 16`.
  - `door_height`: front door `clear_h_m` = 3.2 +/- 0.05. `eaves_level`: 7.75 +/- 0.05. `ridge_band`: ridge incl. cap in 11-14 and within 0.05 of the manifest's 13.86. `a1_ratio`: ridge / 10.0 >= 1.3 (measured, complementing the manifest test).
  - `roof_top_plate_seam`: `abs(roof_underside_min - top_plate_top) <= 0.001`.
  - `a2_brace_share`: braced upper panels / all upper panels <= 0.40. `a2_pattern_repeat`: no `pattern` value on > 2 adjacent bays of one face.
  - `a3_arch_only_doors`: every opening with `head == "arched"` has `kind == "door"`.
  - `foundation_below_terrain`: plinth bottom below terrain at all 4 footprint corners (hero mode: terrain z = 0).
  - `d1_tris_20000`: sum of triangles (`len(p.vertices) - 2` per polygon) over `M6_D1_*` <= 20,000.
  - `--mutate` applies its change inside `build_d1` before gates: `fill_window` adds a 0.3 m wall slab across the first ground window; `drop_roof_10cm` moves the roof object -0.10 z; `arch_window` sets the first ground window's head to `"arched"` and builds it arched; `scale_1_2` scales all `M6_D1_*` objects 1.2x about the origin; `lift_plinth` sets `plinth_bottom_z = +0.2`; `brace_every_panel` braces every upper panel.

- [ ] **Step 2: Green run.**
Run: `tools/m6_fastloop.sh; echo rc=$?`
Expected: 12 `[M6 gate] PASS` lines, `rc=0`.

- [ ] **Step 3: Prove each gate can fail.**

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
for m in fill_window drop_roof_10cm arch_window scale_1_2 lift_plinth brace_every_panel; do
  echo "== $m"; tools/m6_fastloop.sh "$m" | grep "FAIL"; echo "rc=$?"
done
```
Expected (one heavy job, about 6 x 30-60 s; this is a fixed list, not a tuning loop): `fill_window` -> `FAIL openings_real`; `drop_roof_10cm` -> `FAIL roof_top_plate_seam` and `FAIL ridge_band`; `arch_window` -> `FAIL a3_arch_only_doors`; `scale_1_2` -> `FAIL door_height`, `eaves_level`, `ridge_band`; `lift_plinth` -> `FAIL foundation_below_terrain`; `brace_every_panel` -> `FAIL a2_brace_share`. A mutation that prints no FAIL is a gate bug: fix the gate, not the mutation.

- [ ] **Step 4: Record and commit.** Paste the mutation table (mutation -> red gate ids) into `qa-register.md`.

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): D1 geometry gates and mutation proof"
```

### Task 1.3: Place D1 in the town and check it in Godot (RISK: R1)

**Files:**
- Modify: `atlas-3d-plan/tools/blender_maro_m6_houses.py` (`town` mode)
- Modify: `game-client/src/World/MaroBellVerify.M6.cs`
- Modify (by builder copy): `game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb` (+ any extracted PNG/.import), `game-client/studio-cache/env/m1/maro_bell_m1_masterplan.glb`
- Create (by builder): `game-client/assets/models/env/maro-bell/m6-kit/m6_gate_report.json`

**Interfaces:**
- Consumes: `build_d1`, `run_gates`, `export_and_stage` (Tasks 0.1, 1.1, 1.2); `M6CamView1`, `RenderM6Views`, `VerifyM6EnvRenderPreGate` (Task 0.3).
- Produces:
  - town-mode constants `M1_REMOVED = [f"M1_Z2_Blvd_{s}_{i:02d}" for s in "WE" for i in (3, 4, 5)]` and `D1_PLOT = {"front_x": -12.5, "y0": -98.5, "y1": -88.5, "side": "W"}` (**provisional**; P4 owns the final layout).
  - `m6_gate_report.json`: `{"build": "<iso time>", "builder_sha256", "manifest_sha256", "glb_sha256", "houses": {"D1": {"tris", "prims", "gates": [ {id, ok, detail} ]}}}` written after export, `glb_sha256` = sha256 of the staged GLB.
  - Godot: `private void SetupAndVerifyM6Houses(Node3D m1Root)` called at the start of `RenderM6Views`.

- [ ] **Step 1: Confirm assumptions.** In the M5 .blend, the six names exist and have no children the M2/M3 gates rely on: run a tiny read-only Blender query (`blender -b env/m5/maro_bell_m5_landmarks.blend --python-expr` is not allowed with nested quotes; write `/tmp/m6_q.py` via heredoc that prints `[o.name for o in bpy.data.objects if o.name.startswith("M1_Z2_Blvd_")]` and each one's `children`). Confirm `M1_ValleyTerrain` is the terrain mesh name (it is a required node in `MaroBellVerify.cs` ~L770). The spec lists "M1 houses carry collision" as unchecked: also print whether any `M1_Z2_Blvd_*` has a collision child; if yes, note it in `qa-register.md`.

- [ ] **Step 2: Town mode.** After opening the M5 blend: delete the six `M1_REMOVED` objects (and their children) with `bpy.data.objects.remove(obj, do_unlink=True)`; build D1 with `build_d1`; rotate +90 deg about Z (local front -Y -> +X, toward the road) and move it so the front stone face sits on x = -12.5 and the footprint spans y = -98.5..-88.5; sample terrain with `bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), (x, y, 200.0), (0, 0, -1))` at the 4 footprint corners, but call it on the terrain object itself (`terrain_obj.ray_cast` in its local space; `scene.ray_cast` returns only the first hit, so a curb can win): ground floor z = max corner height, plinth bottom = min corner height - 0.5. Run `run_gates(..., terrain=corner_heights)`; abort the export on any FAIL. Export with `export_and_stage`, then write `m6_gate_report.json` into `<worktree>/game-client/assets/models/env/maro-bell/m6-kit/`.

- [ ] **Step 3: Godot checks** in `SetupAndVerifyM6Houses` (each a `Report("F-234 M6 ...", ok)`):
  - none of the six `M1_REMOVED` names is found under `m1Root`;
  - `M6_D1_Origin` exists; its global position is x = -12.5 +/- 0.05 (front face) and z within 88.5..98.5 (Godot z = -Blender y);
  - union world AABB of all `MeshInstance3D` whose name starts with `M6_D1_`: top minus `M6_D1_Origin.Y` between 13.86 and 15.5 (ridge up to chimney top: catches a 1.2x scale or a Z-up export), and the AABB stays inside x -24..-10.5 (audit fix: jetty 0.45 + balcony 1.0 reaches -11.05), z 87..100 (footprint plus overhangs; catches a wrong rotation);
  - door scale in Godot units (1 unit = 1 m, F-185): `M6_D1_DoorLeaf` AABB height = 3.2 +/- 0.1 (the leaf fills the clear opening up to the arch crown).
  Change `d1Subject` in `VerifyM6EnvRenderPreGate` to `{ "M6_D1_" }`.

- [ ] **Step 4: Run the town build, import, single-view verify** (one heavy job at a time, in this order):

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
/usr/bin/time -p /usr/local/bin/blender -b --python tools/blender_maro_m6_houses.py -- --mode town --worktree /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul 2>&1 | grep -E "M6 (gate|stage)|^real"
cd /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul
/Users/pasitnusso/.local/bin/godot-bg --headless --path game-client --import > /tmp/m6-p1-import.log 2>&1; tail -2 /tmp/m6-p1-import.log
dotnet build game-client/GameClient.csproj -nologo -v q 2>&1 | tail -2
mkdir -p /tmp/m6-p1-one
ATLAS_VERIFY_MARO_BELL=1 ATLAS_MARO_M6_ONLY=1 ATLAS_RENDER_MARO_BELL=/tmp/m6-p1-one /Users/pasitnusso/.local/bin/godot-bg --path game-client --quit-after 60000 > /tmp/m6-p1-one.log 2>&1
grep -E "VERDICT|F-234 M6" /tmp/m6-p1-one.log
```
Expected: 12 gate PASS + 2 stage lines; import log without `ERROR`; 0 build errors; every `F-234 M6` line PASS and `VERDICT PASS`. If the camera misses D1 in `m6_view1_d1_street_3q_raw.png`, retune `M6CamView1` (max 3 single-view runs).

- [ ] **Step 5: Prove the Godot checks can fail.** Re-run town mode once with `--mutate scale_1_2` **and the builder's gate abort temporarily disabled** (a local `ALLOW_FAIL_EXPORT=1` env read only for this step): the single-view run must show `FAIL  F-234 M6 ...` on the bounds check and `VERDICT FAIL`. Remove the override, rebuild clean (Step 4 again, green).

- [ ] **Step 6: Commit** (GLB + extracted textures + report + C#):

```bash
git status --short game-client/assets/models/env/maro-bell
git add game-client/assets/models/env/maro-bell game-client/src/World/MaroBellVerify.M6.cs
git commit -m "feat(F-234): D1 blockout placed on the boulevard with Godot checks"
```

### Task 1.4: Repo gate for the report, GLB hash and D1 budget

**Files:**
- Create: `scripts/tests/m6-house-gates.test.mjs`
- Modify: `scripts/precheck.sh` (`m6_kit_tests` runs both M6 test files), `scripts/fastcheck.sh` (4c block runs both)

**Interfaces:**
- Consumes: `m6_gate_report.json` (Task 1.3), the committed GLB.
- Produces exports: `readGlbJson(buf) -> object`, `meshStats(gltf, prefix) -> {tris, prims}`, `checkReport(report, glbSha, stats) -> string[]`.

- [ ] **Step 1: Write the test.**

```javascript test:scripts/tests/m6-house-gates.test.mjs
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DIR = path.join(REPO_ROOT, 'game-client/assets/models/env/maro-bell');
const GLB = path.join(DIR, 'maro_bell_m1_masterplan.glb');
const REPORT = path.join(DIR, 'm6-kit/m6_gate_report.json');
const BUDGET = { D1: { tris: 20000, prims: 6 } }; // spec "Budgets"; prims enforced from P2 (blockout uses flat per-part materials)

export function readGlbJson(buf) {
  if (buf.readUInt32LE(0) !== 0x46546c67) throw new Error('not a GLB (magic)');
  const len = buf.readUInt32LE(12);
  if (buf.readUInt32LE(16) !== 0x4e4f534a) throw new Error('first GLB chunk is not JSON');
  return JSON.parse(buf.subarray(20, 20 + len).toString('utf8'));
}

// Triangles and primitives (one primitive = one draw call before batching) of nodes whose name starts with prefix.
export function meshStats(gltf, prefix) {
  let tris = 0;
  let prims = 0;
  for (const n of gltf.nodes ?? []) {
    if (!n.name?.startsWith(prefix) || n.mesh === undefined) continue;
    for (const p of gltf.meshes[n.mesh].primitives) {
      prims += 1;
      const acc = gltf.accessors[p.indices ?? p.attributes.POSITION];
      tris += Math.floor(acc.count / 3);
    }
  }
  return { tris, prims };
}

export function checkReport(report, glbSha, statsByHouse, { enforcePrims = false } = {}) {
  const errors = [];
  if (report.glb_sha256 !== glbSha) errors.push(`report is for another GLB (${report.glb_sha256?.slice(0, 12)} != ${glbSha.slice(0, 12)})`);
  for (const [id, h] of Object.entries(report.houses ?? {})) {
    for (const g of h.gates) if (!g.ok) errors.push(`${id}: gate ${g.id} FAIL ${g.detail}`);
    const s = statsByHouse[id];
    const b = BUDGET[id];
    if (!s || !b) continue;
    if (s.tris > b.tris) errors.push(`${id}: ${s.tris} triangles > ${b.tris}`);
    if (enforcePrims && s.prims > b.prims) errors.push(`${id}: ${s.prims} draw calls > ${b.prims}`);
  }
  if (!report.houses?.D1) errors.push('report has no D1');
  return errors;
}

test('committed M6 gate report matches the committed GLB, all gates pass, D1 within budget', () => {
  const buf = fs.readFileSync(GLB);
  const sha = crypto.createHash('sha256').update(buf).digest('hex');
  const gltf = readGlbJson(buf);
  const report = JSON.parse(fs.readFileSync(REPORT, 'utf8'));
  assert.deepEqual(checkReport(report, sha, { D1: meshStats(gltf, 'M6_D1_') }), []);
});

const okReport = { glb_sha256: 'aa', houses: { D1: { gates: [{ id: 'openings_real', ok: true, detail: '' }] } } };

test('stale report (GLB rebuilt, report not) goes red', () => {
  assert.match(checkReport(okReport, 'bb', {}).join('\n'), /report is for another GLB/);
});

test('a failed builder gate goes red', () => {
  const r = structuredClone(okReport);
  r.houses.D1.gates[0] = { id: 'openings_real', ok: false, detail: 'window W1 hit wall at 0.2 m' };
  assert.match(checkReport(r, 'aa', {}).join('\n'), /D1: gate openings_real FAIL/);
});

test('D1 over the triangle budget goes red; draw calls only when enforced', () => {
  assert.match(checkReport(okReport, 'aa', { D1: { tris: 20001, prims: 1 } }).join('\n'), /20001 triangles > 20000/);
  assert.deepEqual(checkReport(okReport, 'aa', { D1: { tris: 100, prims: 9 } }), []);
  assert.match(checkReport(okReport, 'aa', { D1: { tris: 100, prims: 9 } }, { enforcePrims: true }).join('\n'), /9 draw calls > 6/);
});

test('readGlbJson rejects a non-GLB buffer', () => {
  assert.throws(() => readGlbJson(Buffer.alloc(32)), /not a GLB/);
});
```

Verify-Cmd: node --test scripts/tests/m6-house-gates.test.mjs

- [ ] **Step 2: Run it.** Expected: `ℹ pass 5`, `ℹ fail 0`. Copy D1's `tris` and `prims` from the report (`houses.D1`) into `qa-register.md`.

- [ ] **Step 3: Prove the live test can fail.** Edit one hex digit of `glb_sha256` in the committed report, run: expect `fail 1` with "report is for another GLB". `git checkout -- game-client/assets/models/env/maro-bell/m6-kit/m6_gate_report.json`.

- [ ] **Step 4: Wire** the file into `m6_kit_tests` (precheck: `node --test scripts/tests/m6-kit-manifest.test.mjs scripts/tests/m6-house-gates.test.mjs`) and the fastcheck 4c block (same two files; extend its trigger regex to `^game-client/assets/models/env/maro-bell/` so a GLB change re-checks the report). Run `./scripts/fastcheck.sh` -> exit 0.

- [ ] **Step 5: Commit.**

```bash
git add scripts/tests/m6-house-gates.test.mjs scripts/precheck.sh scripts/fastcheck.sh .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "test(F-234): M6 gate report, GLB hash and D1 budget gate"
```

### P1 phase gate

- [ ] **Verify:** fast loop green (12 gates) and < 60 s; `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0; `dotnet build` 0 errors; **one full verify run** (no `ATLAS_MARO_M6_ONLY`): `VERDICT PASS` (M1-M5 regression with the six houses removed and D1 added); `git status --short` clean.
- [ ] **Plates for the owner:** Blender `env/m6/renders/fast/d1-{0,90,180,270,3q}.png` + `d1-sheet.png` (front / side / back + 1.30 m box, i.e. the spec's "front/side/back + mannequin plate") and Godot `m6_view1_d1_street_3q_raw.png` from the full run. `open` them and send `~/.local/bin/img-preview-link -m <files>` links. Ask the owner one thing: approve D1 proportions (or list changes).
- [ ] **Review (one consolidated, RISK: R1** for the Godot checks in `MaroBellVerify.M6.cs`): one `code-reviewer` subagent with the diff since the P0 gate, the builder file, and the plates. Open brief: "what looks broken, clipped, floating or mismatched in the plates; can any gate pass while the house is wrong?" Separate "clean technical pass" from "matches the spec's D1 table".
- [ ] **One fix round** (owner points first, then HIGH review findings), fast loop for tuning, one full run at the end; one scoped re-review. MEDIUM/LOW to `docs/superpowers/ideas.md`.
- [ ] **Refactor:** `/simplify` on the repo diff; tidy the builder (dead stub code from P0 removed). Re-verify.
- [ ] **Stop** until the owner approves the proportions. Then expand P2 below into full tasks (same format as P0/P1) before executing it.

---

## Phase P2: Hero house finished (detailed)

Goal of the phase: D1 finished as the hero house. Its shape is revised per GPT's look review of the P1 blockout. It carries the most visible finishing treatments (natural, stained, old, cracked, never computer-exact). It uses <= 6 primitives and <= 19,000 triangles by ledger (hard cap 20,000). It is shown in hero plates with anti-aliasing, followed by GPT look feedback, one fix round from it, and the grader early warning.

**Owner scope decisions 2026-11-18 (binding, made after the first P2 draft):**
1. "เอาเฉพาะจุดเด่นๆก็ได้นะ" ("only the highlights is fine"). P2 builds only the most visible treatments. **Kept:** GPT's three shape changes (overhang 0.45; side/back openings; front details: fewer, heavier balusters with uneven spacing, shutter variety, deeper window recess); finishing items 1-5 (plaster tint variation + repair patches; timber wear; roof tile colour variation, dormers included; rain streaks under sills; foundation stones + ground dirt); item 6 (ridge sag, eave dip, a few shifted beam ends); item 7 cut down to a few cracks and **one** exposed-stone patch. **Dropped from P2** (filed as backlog lines in Task 2.0 Step 1): slipped/missing tiles, moss and soot (items 8-10), chimney pots, and every gate or mutation that existed only for them.
2. "สีก็ไม่ต้องเท่ากันเป๊ะๆ อันนี้ก็ไม่เพิ่มสามเหลี่ยม" ("the colour doesn't have to be perfectly even; that doesn't add triangles either"). The plan leads with **vertex-colour variation on existing geometry** and spends triangles only where the street sees them. There is **no per-tile lip bevel**. The roof becomes per-course strips cut into tiles along their length, so each tile takes its own colour, with slight edge offsets (the ledger below fits 4 triangles per tile). Bevels go only on a named short list of street-visible edges (Task 2.1 Step 4), with a minimum bevel offset of **0.012 m** (chamfer face width >= 0.016 m). There is no "<= 10% sharp edges" rule.

**Binding inputs for every P2 task** (read them, do not re-derive): spec "The hero house (D1)" incl. the **Amendment 2026-11-18** and the "Side and back windows" table row; spec "Snap conventions" (eaves overhang **0.45**); spec "Budgets" (D1 <= 20,000 triangles, <= 6 draw calls, vertex colour for variation and grime, no extra textures); GPT's `atlas-3d-plan/art-refs-gpt-env/gpt-m6-p1-blockout-feedback-2026-11-18.md` (ranked finishing list, items 1-7 used) and `gpt-m6-p1-proportion-followup-2026-11-18.md` (option A + openings). GPT's percentages are visual targets. This plan turns each kept one into a band measured on the built meshes.

**Triangle ledger (pre-computed 2026-11-18; "est." lines are arithmetic from the builder code, re-measured in the named step).** Baseline: P1 D1 is **16,806** tris at overhang 0.8 (hero GLB, 11 primitives) and **16,718** at 0.45 (auditor's measurement). Per-part numbers at 0.8: Stone 5,324, Timber 4,828, Roof 3,204, Shutters 1,080, Balcony 948, Flowers 480, Plaster 480, Glass 204, Interior 170, DoorLeaf 88. A bevelled `_hexa` costs 44 tris, an unbevelled one 12, and a tile 4 (top quad + lip quad, no hidden faces).

| # | Line | Task.Step | Est. delta | Cumulative |
|---|---|---|---|---|
| 0 | P1 D1 at overhang 0.45 | 2.0.2 | 16,718 | 16,718 |
| 1 | +1 ground, +3 upper side/back windows (sill, lintel/studs, frames, glass, interior, shutters, upper flower box) | 2.0.3 | +1,350 | 18,068 |
| 2 | shutter variety (some windows single or none) | 2.0.4 | -150 | 17,918 |
| 3 | ~20 heavier balusters replace ~29 thin ones | 2.0.5 | -100 | 17,818 |
| 4 | right-gable brace + vent | 2.0.3 | +100 | 17,918 |
| 5 | hidden faces skipped on wall-mounted bevelled blocks (plinth back + bottom, quoin backs, timber backs against plaster) | 2.1.2 | -2,700 | 15,218 |
| 6 | roof as tiles: front 0.28-0.36 m (~640), back 0.45-0.55 m (~460), cross-gable (~120), dormers (~56) at 4 tris = 5,104; eave-course chamfer 120; 8-segment ridge cap 96; decks 72. Total 5,392, replacing 3,116 | 2.1.3 | +2,276 | 17,494 |
| 7 | short-list bevels: door jambs 88, balcony bottom rails 100, 6 barge boards 192 | 2.1.4 | +380 | 17,874 |
| 8 | off-true lines, merge to 6 objects (vertices move, no new faces) | 2.1.5-6 | 0 | 17,874 |
| 9 | plaster walls cut at bay lines (so whole bays take one tint) | 2.2.2 | +100 | 17,974 |
| 10 | ~24 repair patches (flat 5-8-gons, 3 mm proud) | 2.2.2 | +150 | 18,124 |
| 11 | rain streaks (~30 plaster, >= 4 timber; 2-row fade quads) | 2.2.3 | +150 | 18,274 |
| 12 | ground-dirt strips | 2.2.4 | +150 | 18,424 |
| 13 | ~6 cracks | 2.2.5 | +100 | 18,524 |
| 14 | one exposed-stone patch (hole, chips, blocks) | 2.2.5 | +170 | 18,694 |
| 15 | fix-round reserve | 2.4.3 | +300 | **18,994** |

Total **<= 19,000**, leaving 1,006 under the 20,000 cap. **Rule:** after each step with a ledger line, read `d1_tris_20000`'s detail. If the measured cumulative is more than 300 over that line's cumulative, apply the **cut order** before the next step: (1) back-slope tile width 0.55-0.70 m (about -400); (2) no flower boxes on side/back upper windows (-48 each, up to -336); (3) plinth blocks 1.0-1.6 m long (about -300); (4) no shutters on back windows (-72 per window). If it is still over, stop and report. Never raise 19,000 or 20,000. Record measured values in a `qa-register.md` "Tri ledger" table next to the estimates.

**Common to every P2 task:**
- Paths: `PLAN=/Users/pasitnusso/asset-studio-private/atlas-3d-plan`, `WT=/Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul`, builder `$PLAN/tools/blender_maro_m6_houses.py` (outside git; before the first P2 edit `mkdir -p $PLAN/tools/bak-m6-p2 && cp $PLAN/tools/blender_maro_m6_houses.py $PLAN/tools/env_turntable.py $PLAN/tools/bak-m6-p2/`).
- Fast loop (tuning, hero mode, ~5-10 s): `$PLAN/tools/m6_fastloop.sh [mutation]; echo rc=$?`. It prints `[M6 gate]` and `[M6 build]` lines and writes `env/m6/renders/fast/d1-{0,90,180,270,3q}.png` + `d1-sheet.png`.
- Per-part triangle counts of the hero GLB (ledger checks):

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan && node -e 'const b=require("fs").readFileSync("env/m6/m6_hero_d1.glb");const g=JSON.parse(b.subarray(20,20+b.readUInt32LE(12)).toString());let T=0;for(const n of g.nodes){if(n.mesh===undefined)continue;let t=0;for(const p of g.meshes[n.mesh].primitives)t+=Math.floor(g.accessors[p.indices??p.attributes.POSITION].count/3);T+=t;console.log(n.name,t)}console.log("total",T)'
```
- Town export + Godot (one heavy job at a time, `pgrep -fl "Blender|Godot" || echo idle` must print `idle` first). Copied from Task 1.3 Step 4, with `p2` paths:

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
/usr/bin/time -p /usr/local/bin/blender -b --python-exit-code 1 --python tools/blender_maro_m6_houses.py -- --mode town --worktree /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul 2>&1 | grep -E "M6 (gate|stage|step|terrain)|^real"
cd /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul
/Users/pasitnusso/.local/bin/godot-bg --headless --path game-client --import > /tmp/m6-p2-import.log 2>&1; tail -2 /tmp/m6-p2-import.log
dotnet build game-client/GameClient.csproj -nologo -v q 2>&1 | tail -2
mkdir -p /tmp/m6-p2-one
ATLAS_VERIFY_MARO_BELL=1 ATLAS_MARO_M6_ONLY=1 ATLAS_RENDER_MARO_BELL=/tmp/m6-p2-one /Users/pasitnusso/.local/bin/godot-bg --path game-client --quit-after 60000 > /tmp/m6-p2-one.log 2>&1
grep -E "VERDICT|F-234 M6" /tmp/m6-p2-one.log
```
  The **full run** (once per task end, ~36 s) is the same last two lines without `ATLAS_MARO_M6_ONLY=1`, with `ATLAS_RENDER_MARO_BELL=/tmp/m6-p2-full` and log `/tmp/m6-p2-full.log`. A log with no `VERDICT` line was cut off by `--quit-after`. That is a failure, not a pass.
- Node gates: `node --test scripts/tests/m6-kit-manifest.test.mjs scripts/tests/m6-house-gates.test.mjs scripts/tests/env-cam-parity.test.mjs` (fail 0).
- **Every new builder gate id** goes into `GATE_IDS` in `scripts/tests/m6-house-gates.test.mjs` (a missing or extra id fails) and is printed in both modes. Each gets one `--mutate` name in `KNOWN_MUTATIONS`. Its prove-red run must show that gate's `FAIL` and `rc=1`. A mutation that prints no FAIL is a gate bug: fix the gate, not the mutation. Gates measure the built meshes (geometry or vertex colour), never a layout record or a marker attribute the builder wrote for itself.
- **Keeping `m6-house-gates.test.mjs` green.** Its live test compares the working-tree town GLB, `m6_gate_report.json`, the manifest hash and `GATE_IDS`. Tasks 2.0, 2.1, 2.2 and 2.4 change at least one of them, and in each of those tasks **the single refresh step is the town export** (2.0 Step 8, 2.1 Step 9, 2.2 Step 9, 2.4 Step 3), which rewrites the GLB and the report in the working tree. Edit `GATE_IDS` in the same step, just before that export. After it, the working tree is green. Task 2.3 changes no GLB, report, manifest or gate id. P2 tasks do **not** commit the town GLB, the report or Godot-extracted textures (26 MB per commit). So the snapshots committed by Tasks 2.0-2.2 are red for this one live test until the phase-gate GLB commit. This is known and intended, and no `precheck`/`psrw ship` runs between them.
- Colour gates measure **8-bit sRGB** converted from the mesh's linear float `Color` loop attribute (standard sRGB transfer, area-weighted face mean). "ΔE" in this phase is the Euclidean distance in 8-bit sRGB (proposal: simple and exact, not CIE ΔE). Colours that one gate must tell apart are chosen **> 24 apart** where both are measured with radius 12, so the two bands cannot overlap.
- Area shares are taken over a class's **outward faces**: faces whose normal points away from the house's vertical centre axis (`dot(n_xy, centroid_xy - (5.0, 4.55)) > 0` in the origin frame) or up (`n.z > 0.3`, roofs only). Classes come from the face int attribute `m6_part` that `merge_d1` writes from the source part name (Stone; Timber = Timber, DoorLeaf, Shutters, Balcony; Plaster; Roof). It is a class label, not a treatment marker. **Decal islands** are connected islands < 1.5 m² whose faces lie <= 4 mm proud of a wall face of their class. Gates run in the origin's unrotated frame (`L` in `run_gates`), so hero and town modes measure the same numbers, except ground dirt (town measures from sampled terrain, Task 2.2 Step 4).
- Budget per task: <= 120 tool calls. If a task runs over, hand back a partial report with the open steps listed.
- Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the model actually running the task). Never `--amend`, never `git add -A`.

### Task 2.0: D1 shape revision per GPT (overhang 0.45, side/back openings, front details, stall W_03)

**Files:**
- Modify: `game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json` (`snap.eaves_overhang_m` 0.8 -> 0.45)
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (`build_d1`: roof course skip rule ~L471, `g_open` / `u_open` / `patterns`, `shutters`, balcony L423-431, `UW_GLASS`; `run_gates`; `KNOWN_MUTATIONS`; town-mode removal list)
- Modify: `game-client/src/World/MaroBellVerify.M6.cs` (stall check next to `M6M1Removed`, comment at L10-11)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +4), `docs/superpowers/ideas.md`, `qa-register.md`

**Interfaces:**
- Consumes: `build_d1(coll, manifest, mutate=None, plinth_z=-1.0, step_z=-0.05)`, `run_gates(layout, objs, manifest, terrain=None)`, inner `opening(...)`, `glazing(...)`, `shutters(F, wl, wr, zb, zt, sw, w_face)`, and `_wall`, `_lbox`, `_lquad`, `_wbox`, `_hexa`.
- Produces: gate ids `eaves_edge`, `openings_layout`, `shutter_layout`, `balcony_balusters`; mutations `overhang_0_8`, `drop_side_window`, `shutters_uniform`, `balusters_dense`; `M1_STALLS_REMOVED = ["M1_Z2_MarketStall_W_03"]` (proposal). Town mode also removes `M1_Z2_MarketStall_W_03`.

- [ ] **Step 1: Confirm assumptions, file the deferred items.** (a) `grep -rn "MarketStall" scripts/tests game-client/src $PLAN/tools/blender_maro_m6_houses.py` must show no count or name gate on the stalls (on 2026-11-18 only the comment at `MaroBellVerify.M6.cs:11` matched). If a count gate exists, move the stall 6.0 m north (y + 6.0) instead of deleting it, and record that in `qa-register.md`. (b) `grep -n "eaves_overhang_m\|OVH" $PLAN/tools/blender_maro_m6_houses.py`: OVH comes from the manifest (L185) and `roof_bbox_min_z` uses it (L596). Nothing else hard-codes 0.8. (c) Read `build_d1` L244-L443 before editing. (d) Fix the P1 tris figure in `qa-register.md` (L58, L79: 16,782 -> **16,806**, measured from the hero GLB with the Common one-liner). (e) Append these lines to `docs/superpowers/ideas.md`, one each, verbatim prefix:
  - `- F-234 P2 deferred: slipped or missing roof tiles with a dark underlayer (GPT finishing item 8).`
  - `- F-234 P2 deferred: moss on the shaded roof edge and foundation joints (GPT item 9).`
  - `- F-234 P2 deferred: soot on the chimney cap and nearby roof (GPT item 10).`
  - `- F-234 P2 deferred: clay chimney pots and a wider chimney cap (GPT detail list).`
  - `- F-234 P2 deferred: thicker door voussoir ring and a worn threshold dip (GPT detail list).`
  - `- F-234 P2 deferred: proud stone surrounds on the ground windows and a timber sill board with drip on the upper windows.`
  - `- F-234 P2 deferred: dormer height offset and different barge details on the two dormers.`
  - `- F-234 P2 deferred: 6-sided ridge-cap profile.`

- [ ] **Step 2: Overhang 0.45 and the seam skip rule (audit CRITICAL).** In the manifest set `"eaves_overhang_m": 0.45`. At 0.45 the current skip rule (L471, `y1 <= YF + 0.02`, written for 0.8) keeps course k=1, which starts 0.23 m in front of the cross-gable wall, and `roof_top_plate_seam` goes red (0.1416 m, auditor). Change L471 to **`y0 <= YF + 0.02`**: skip every front course that **starts** in front of the cross-gable wall (auditor re-ran: seam 0.0004 m at both overhangs). Fix comments that quote 0.8. New gate `eaves_edge`: min z of `M6_D1_Roof` verts with local x in [-0.5, 0.3] and local y < -0.45 (front verge end, outside the cross-gable), relative to the origin, must equal `7.75 - overhang x tan50` = **7.214 +/- 0.03** (auditor measured 7.2137), with overhang read from the manifest. Mutation `overhang_0_8`: `build_d1` uses OVH = 0.8 regardless of the manifest, so the edge lands at 6.80 and `eaves_edge` goes red.

- [ ] **Step 3: Side and back openings (spec amendment row, GPT follow-up).** Replace `g_open` / `u_open` for the right, back and left faces. Ground windows **1.0 x 1.4**, sill 1.0, glass 0.25 back; upper windows **0.9 x 1.4**, sill UF + 0.8, glass **0.18** back (Step 6). Centres in face `u` (proposal; inside bays, off the front's 1.25 / 3.75 / 6.25 / 8.75 pattern, and each window's 0.15 studs clear of the 0.22 main posts at 2.39-2.61 / 4.89-5.11 / 7.39-7.61 and the 0.28 corner posts):
  - right: ground u = 2.1, 7.0; upper u = 3.4, 8.45 (studs 2.80-2.95 / 3.85-4.00 and 7.85-8.00 / 8.90-9.05)
  - left: ground u = 6.6; upper u = **1.6** (moved from 1.9: at 1.9 the right stud 2.35-2.50 overlaps the main post 2.39-2.61; at 1.6 the studs are 1.00-1.15 / 2.05-2.20, 0.19 m clear) and 6.1 (studs 5.50-5.65 / 6.55-6.70)
  - back: ground u = 2.3, 7.2; upper u = 1.4, 4.2, 8.6 (studs 0.80-0.95 / 1.85-2.00, 3.60-3.75 / 4.65-4.80, 8.00-8.15 / 9.05-9.20)

  Shutter leaves follow the spec rule, half the window width + 0.05 lap: 0.55 (ground side/back), 0.50 (upper side/back). Update `patterns` so each window bay is `"window"`; `a2_brace_share` stays <= 0.40 and `a2_pattern_repeat` stays green. Right gable: one diagonal brace in the gable triangle beside the king post (`_lquad`, bevel 0.015) and a vent 0.4 x 0.25 at z 11.6 (a 0.06-deep recess with 3 timber slats, no opening record). New gate `openings_layout`, from **geometry**: split `M6_D1_Glass` into connected islands and assign each to its nearest face (origin frame), split by storey (ground: centre z < 4.0; dormers: z > 9.0 on the front). Counts must be exactly (ground + upper): front 3 + 4 (the door has no glass; the mullioned window is one island), right 2 + 2, left 1 + 2, back 2 + 3, dormers 2, for **21** islands. Each side/back island's width x height must be within 0.03 of 1.0 x 1.4 (ground) or 0.9 x 1.4 (upper). Mutation `drop_side_window`: skip the right face's second upper window. `openings_real` must now print **23/23** (19 in P1 + right ground 1 + right, left and back upper 1 each).

- [ ] **Step 4: Shutter variety and spacing (GPT; P1 note "shutters touch at bay lines").** Per window choose a state (proposal): front ground 1.25 = pair, 6.25 = single left leaf, 8.75 = pair with the right leaf partly open at 60 deg from the wall (rotated about its hinge edge, outside the opening's ray path); front upper 1.25 = pair, 3.75 = none, 6.25 (mullioned) = pair, 8.75 = single right leaf; side/back windows a seeded mix with at least one "none". New gate `shutter_layout`, from the `Shutters` mesh only. A leaf is a cluster of plank islands whose AABBs lie within 0.01 m of each other. Assign each leaf to the nearest Glass island. It checks (a) on the front, windows with 0, 1 and 2 leaves all occur and >= 1 leaf plane sits >= 30 deg off its wall; (b) no two leaves of neighbouring windows are closer than **0.10 m** (AABB gap along the face; P1 had 0.0 at u = 2.5 and 7.5); (c) every leaf width = half its window + 0.05 +/- 0.01. Mutation `shutters_uniform`: every window gets the P1 full pair (0.65 / 0.60), so (a) and (b) go red.

- [ ] **Step 5: Balcony: fewer, heavier balusters, uneven spacing (GPT).** Replace the P1 loop (0.06 balusters every 0.22, L423-431) with balusters **0.09 x 0.09**, clear gaps jittered **0.20-0.28 m** (seeded), about 14 on the 5.0 m front rail; side returns use the same rule. Move the 3 brackets by a seeded +/- 0.10-0.20 m from x = 2.62 / 5.0 / 7.38 (they stay under the deck). New gate `balcony_balusters`, from `Balcony` islands between rail heights (z in UF + 0.15..UF + 0.85, front rail plane): count 11-16, each width >= 0.085, clear-gap min >= 0.18 and gap coefficient of variation >= 0.08. Mutation `balusters_dense`: the P1 loop, so the count and width checks go red.

- [ ] **Step 6: Deeper upper window recess (GPT; visual, no new gate).** `UW_GLASS` 0.12 -> **0.18** on all upper windows (the opening records' `recess_m` follow, so `openings_real` re-checks the deeper recess). Frames stay square. Nothing else on the door, ground windows, dormers or chimney changes (deferred, Step 1e).

- [ ] **Step 7: Stall W_03 off D1's frontage.** In town mode, after deleting `M1_REMOVED`, delete each name in `M1_STALLS_REMOVED` the same way. Keep `D1_PLOT` (y = -98.95..-88.95); P4 owns the final layout. In `MaroBellVerify.M6.cs` add `Report("F-234 M6 market stall W_03 removed from D1's frontage", m1Root.FindChild("M1_Z2_MarketStall_W_03", true, false) == null)` next to the `M6M1Removed` check and fix the L10-11 comment.

- [ ] **Step 8: Green run, prove red, cross-gable look, town export.**

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
tools/m6_fastloop.sh; echo rc=$?
for m in overhang_0_8 drop_side_window shutters_uniform balusters_dense; do
  echo "== $m"; tools/m6_fastloop.sh "$m" > /tmp/m6-mut.txt; rc=$?; grep FAIL /tmp/m6-mut.txt; echo "rc=$rc"
done
```
Expected: green run 17 `[M6 gate] PASS` lines (13 P1 hero gates + 4) incl. `roof_top_plate_seam` <= 0.001, `rc=0`, `M6_FASTLOOP_SECONDS` < 60. Mutations: `overhang_0_8` -> `FAIL eaves_edge`; `drop_side_window` -> `FAIL openings_layout`; `shutters_uniform` -> `FAIL shutter_layout`; `balusters_dense` -> `FAIL balcony_balusters`; each `rc=1`. **Look** at `d1-3q.png` and `d1-0.png` at the cross-gable junction. The main slope must not show a gap or a floating edge where the skipped course used to meet the cross-gable roof. If it does, keep the new rule and extend the cross-gable courses' tail (`ytail + dirx * (x - xw) + 0.12` -> `+ 0.32`, proposal; max 3 tries), then record the fix. Look at `d1-90/180/270.png`: side and back walls carry windows, the right gable shows the brace and the vent. Ledger lines 0-4: run the Common tri one-liner; record the measured total. Then append the 4 ids to `GATE_IDS` and run the town export block (this is the Task 2.0 report refresh). Expected: 18 town gate PASS lines (17 + `plot_clearance`).

- [ ] **Step 9: Godot single-view, camera re-check, prove the stall check.** Run import + build + single-view from the Common block. Expected: every `F-234 M6` line PASS incl. the new stall check, `VERDICT PASS`, and the sightline line `blocked=0/5`. In `m6_view1_d1_street_3q_raw.png` the whole D1 ground floor is visible (the stall is gone). If the new roof edge leaves `m6D1Target` (`MaroBellVerify.M6.cs` ~L111), refit it to the Godot bounds line plus 0.3 m. Retune `M6CamView1` only if D1 is cut off (max 3 single-view runs). Then run town mode once with a temporary `KEEP_W03=1` env check that skips the stall deletion. The single-view run must show `FAIL  F-234 M6 market stall W_03 removed`. Remove the override, re-run the town export + single-view green, then node gates fail 0 and the **full run** `VERDICT PASS`.

- [ ] **Step 10: Record and commit** (no GLB, see Common). In `qa-register.md`: builder sha256, the mutation table, `openings_real` 23/23, eaves edge z, ledger lines 0-4 measured, the cross-gable look result.

```bash
git add game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json game-client/src/World/MaroBellVerify.M6.cs scripts/tests/m6-house-gates.test.mjs docs/superpowers/ideas.md .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 shape per GPT review: 0.45 eaves, side/back windows, shutters, balcony"
```

### Task 2.1: Geometry for the finish: roof tiles, short-list bevels, off-true lines, 6 primitives (finishing items 3-geometry and 6)

**Files:**
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (main-roof course loop L460-484, `gable_roof` L505-545, ridge cap L492-499, `skip` on wall-mounted blocks, short-list bevels, `SAG`, new `merge_d1`, new `run_finish_gates`, `KNOWN_MUTATIONS`, both mode mains)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +4; live test passes `enforcePrims: true`; + `vcolPrims`), `qa-register.md`

**Interfaces:**
- Produces:
  - `merge_d1(objs, coll) -> list`: bmesh concatenation (attributes carry over by name; writes face int `m6_part` from the source part name) into **6 objects**: `M6_D1_Opaque` (Stone, Timber, Plaster, Shutters, Balcony, flower boxes; material `M6_KitOpaque`), `M6_D1_Roof` (`M6_RoofTile`), `M6_D1_DoorLeaf` (`M6_KitOpaque`), `M6_D1_Glass` (`M6_Glass`), `M6_D1_Interior` (`M6_Interior`), `M6_D1_Flowers` (flower clusters only, `M6_Flowers`), all parented to `M6_D1_Origin`. Roof and DoorLeaf stay separate because the Godot checks read `M6_D1_Roof` and `M6_D1_DoorLeaf` by name. The 10 part objects are deleted after the merge.
  - `run_finish_gates(objs, layout, manifest, L, ground_fn) -> list[dict]` with ids `roof_tiles`, `bevel_short_list`, `offtrue_lines`, `d1_prims_6` (Task 2.2 adds its colour gates to the same function).
  - Order in both modes: `build_d1` -> `run_gates` (unchanged, on the parts) -> `merge_d1` -> `run_finish_gates` (on the merged objects, which is what gets exported) -> export. `plot_clearance` takes the merged objects.
  - Mutations: `strip_roof`, `thin_bevel`, `true_lines`, `split_prims`.

- [ ] **Step 1: Confirm assumptions and baselines.** (a) Read `_hexa` L125-137 and `_QUADS`: with `bevel > 0` only edges with 2 linked faces are bevelled, so a face named in `skip` also leaves its border edges unbevelled. Note the face-name keys (`w0`/`w1`/`z0`/... as used by `skip=("w0",)` in `glazing`). (b) The committed GLB already carries `COLOR_0` on every M6 primitive (checked 2026-11-18), so no exporter option changes. (c) Baseline per-part tris with the Common one-liner into the `qa-register.md` ledger.

- [ ] **Step 2: Hidden faces (ledger line 5).** Add `skip` to bevelled blocks whose back sits inside a wall or below the terrain. Plinth blocks skip the back face (inside the 0.5 stone wall) and the bottom face. Quoins skip the back face. Timber posts, studs, sill beam, top plate, window sills/heads, braces and king posts/collars skip the back face that lies inside the 0.3 plaster wall. `foundation_below_terrain`, `roof_top_plate_seam` and `openings_real` stay green. Measured total must be within 300 of 15,218 + the Task 2.0 measured delta, else the cut order applies.

- [ ] **Step 3: Roof as tile strips (ledger line 6; p1-review M2 "tile courses are single strips"; GPT "break up the perfectly parallel rows").** In the main-roof course loop (keeping the Task 2.0 skip rule `y0 <= YF + 0.02` and the dormer cut), in `gable_roof` (cross-gable and both dormers), split each course segment along its length into tiles: **0.28-0.36 m** wide (seeded) on the front slope, cross-gable and dormers, **0.45-0.55 m** on the back slope (not seen from the street). Each tile is its own top quad + exposed lip quad with its own vertices (4 tris, no hidden bottom/back/side faces; the deck and the next course cover them), so each tile can take its own vertex colour. Each tile keeps the course's lift and thickness `TH`. Its exposed length gets a per-tile jitter of s.d. **0.008-0.02 m** and its lower edge an offset of s.d. 0.005-0.015 m. **No lip bevel** on field tiles. Only the eave course (k = 0 of each slope and gable side) gets one chamfer, offset 0.012, between top and lip (Step 4 short list). Record `layout["tiles"] = [{"slope", "course", "col"}]` for Task 2.2's group painting only (no gate reads it). Ridge cap: 8 segments per verge-to-verge run (same diamond profile) so Step 5's sag reads as a curve; its top stays at the manifest ridge at both verges (`ridge_band` green).

- [ ] **Step 4: Short-list bevels (ledger line 7; owner rule).** Minimum offset **0.012 m** (chamfer face width >= 0.016 m). Only these street-visible edges, nothing global:
  - plinth blocks and quoins: keep 0.025 / 0.022 (already in P1);
  - door frame: voussoirs keep 0.015; add two jamb blocks at the door reveal (0.2 wide, full reveal depth, bevel 0.02);
  - balcony beam (0.02, kept) and rails: top rail 0.012 (kept); bottom rail and side bottom rails (L417, L421) get 0.012;
  - front cross-gable and side-gable timbers: king posts and collars keep 0.02; the cross-gable barge boards and the 4 main verge barge boards (currently none) get 0.015;
  - eaves edge: the eave-course chamfer from Step 3.

- [ ] **Step 5: Off-true lines (finishing item 6, p1-review M2; ledger line 8).** House height H = 13.86.
  - Ridge sag: `SAG` 0.02 -> **0.10** (0.72% of H; band 0.5-1% = 0.069-0.139) on the ridge cap and the courses (same `sag()` shape). Verge ends stay at the manifest ridge.
  - Eave dip: 0.06 (band 0.3-0.7% = 0.042-0.097) at mid-span of the front and back eave **edge**, tapering to 0 at the wall line, so the seat on the top plate does not move (`roof_top_plate_seam` stays <= 1 mm).
  - Balcony top rail: dips 0.05 at mid-span.
  - A few beam ends: shift 6 ends (2 brace feet, the two side-gable collar ends, 2 joist ends) by 0.02-0.05 m (0.2-0.5% of the 10 m facade). Posts stay plumb at their feet; window and door frames stay square. Joist spacing 1.25 +/- 0.03-0.06 (seeded).

- [ ] **Step 6: Merge.** Implement `merge_d1` and wire the Interfaces order into both mode mains. The flower boxes move into `M6_D1_Opaque`.

- [ ] **Step 7: Gates (4, geometry only).**
  - `roof_tiles` (merged `M6_D1_Roof`): tile islands (area 0.05-0.40 m²): front main slope >= 450, back >= 320, cross-gable >= 80, each dormer >= 20 (proposal: ~70% of the ledger estimate); exposed-length s.d. per tile column in [0.008, 0.02] m and lower-edge offset s.d. in [0.005, 0.015] m, both on the front slope. Mutation `strip_roof`: P1 course strips (one island per segment), so the counts go red.
  - `bevel_short_list`: inside builder-constant zone boxes for each short-list item (door reveal, balcony, barge boards, plinth band z < 0.65, the 4 quoin columns, eave courses), (a) **0** convex edges of length >= 0.3 m with dihedral >= 70 deg on Stone/Timber/Roof faces; (b) every chamfer face (a long thin face whose two long neighbours meet it at 30-60 deg) has width >= **0.016 m**. Mutation `thin_bevel`: short-list offsets 0.004 and the barge boards 0, so (a) and (b) both go red.
  - `offtrue_lines`: ridge-cap top z at the verges minus at mid-span (x 4.5-5.5) in [0.069, 0.139]; front and back eave-edge min z at the verges minus at mid-span in [0.042, 0.097]; balcony top-rail mid-span dip in [0.042, 0.097]; joist-end island gaps have coefficient of variation >= 0.02. Mutation `true_lines`: all of Step 5 set to 0.
  - `d1_prims_6`: after `merge_d1`, objects x distinct materials <= **6**; merged triangle sum equals the pre-merge sum; merged union AABB equals the pre-merge one within 1e-4. Mutation `split_prims`: leave `Shutters` unmerged with its own material, giving 7.
  - `d1_tris_20000` stays (hard cap); the ledger rule applies to its detail.

- [ ] **Step 8: Prove red and look.**

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
for m in strip_roof thin_bevel true_lines split_prims; do
  echo "== $m"; tools/m6_fastloop.sh "$m" > /tmp/m6-mut.txt; rc=$?; grep FAIL /tmp/m6-mut.txt; echo "rc=$rc"
done
tools/m6_fastloop.sh; echo rc=$?
```
Expected: each mutation turns its own gate red, `rc=1` (`true_lines` leaves `roof_top_plate_seam` green, which proves the eave dip does not open the seat). The unmutated run has **21** PASS lines, `rc=0`, < 60 s. Ledger lines 5-8 measured with the Common one-liner (6 objects now). Read `d1-0.png` and `d1-3q.png` once: tile rows read as hand-laid, not noisy; the ridge sags gently; the cross-gable junction is still closed.

- [ ] **Step 9: Repo gates, town export (Task 2.1 report refresh), full run.** In `m6-house-gates.test.mjs`: `GATE_IDS` += the 4 ids; the live test passes `{ enforcePrims: true, manifestSha }`; add `export function vcolPrims(gltf, prefix)` returning primitives of `M6_D1_*` nodes without `attributes.COLOR_0`, asserted empty in the live test, plus a fixture test without COLOR_0 that goes red. Then run the town export (22 town gate PASS lines), import, build, and the **full run** `VERDICT PASS` (the Godot `M6_D1_Roof` and `M6_D1_DoorLeaf` checks still find their nodes). Node gates fail 0.

- [ ] **Step 10: Record and commit.** `qa-register.md`: gate detail lines, ledger lines 5-8 measured, prims 6, builder sha256.

```bash
git add scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 tile roof, short-list bevels, off-true lines, 6 primitives"
```

### Task 2.2: Paint and colour gates (finishing items 1-5, cracks + one exposed-stone patch)

**Files:**
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (new `m6_paint`; decal builders inside `build_d1`; `build_d1(..., ground_fn=lambda x, y: 0.0)`; town main passes `ground_fn`; `run_finish_gates` +7; `KNOWN_MUTATIONS`; materials `M6_KitOpaque` / `M6_RoofTile` white albedo)
- Modify: `$PLAN/tools/env_turntable.py` (M6 branch L48: `sc.display.shading.color_type = "VERTEX"`)
- Modify: `game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json` (+ `plaster_tints`)
- Modify: `scripts/tests/m6-kit-manifest.test.mjs` (+ `checkPlaster`), `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +7), `qa-register.md`

**Interfaces:**
- Consumes: `merge_d1`, `m6_part`, decal-island and outward-face rules (Common), `layout["tiles"]`.
- Produces: `m6_paint(obj, rng)` writes **absolute** linear colours into the existing `Color` loop attribute (created by `m5.rev8_weather` inside `finalize_bm_object`; overwrite it, do not add a layer). Decal faces carry an internal face int `m6_paint_tag` that only `m6_paint` reads; **no gate reads it**. `ground_fn(x, y)` returns local ground z (hero: 0.0; town: `terrain_z(terrain_obj, world(x, y)) - ground`). Gate ids `f1_plaster`, `f2_timber`, `f3_roof_colour`, `f4_streaks`, `f5_foundation`, `f7_cracks_masonry`, `a4_plaster_tints`. Mutations `bare_plaster`, `bare_timber`, `flat_roof_colour`, `no_streaks`, `flat_foundation`, `crack_flood`, `hot_plaster`.

**Palette and separations** (hex from GPT unless marked; distances are ΔE as defined in Common):

| Use | Hex | Must stay apart from | ΔE |
|---|---|---|---|
| plaster base | `#E8D8B7` | | |
| plaster bay tints | `#D5C3A1`, `#F0E3C8` | base | 35.9 / 21.8 |
| plaster repair (proposal: cooler, cleaner lime) | `#EEEBE2` | nearest tint `#F0E3C8` / base / `#D5C3A1` | **27.3** / 47.4 / 80.3 |
| streak on plaster | `#988B76` | | |
| crack (proposal) | `#6A5E50` | | |
| timber base | `#79543B` | | |
| timber weathered (proposal) / sheltered | `#8E6748` / `#513D32` | worn `#A77B53` | 33.9 / 111.0 |
| timber worn edge | `#A77B53` | | |
| streak on timber | `#59483B` | sheltered `#513D32` | 16.3 (outside radius 12) |
| stone base / light / shadow | `#9D998B` / `#B4AA96` / `#706F67` | dirt `#6E604D` | 96.4 / 125.3 / 30.1 |
| ground dirt (proposal) | `#6E604D` | | |
| roof base / variants | `#31547B` / `#3E648A`, `#263F60`, `#697A83` | | |
| flowers | `#528038` (material colour, painted flat) | | |

- [ ] **Step 1: Confirm assumptions.** (a) `ob.data.color_attributes["Color"]` exists on every merged object after a hero build. (b) Read the sun setup (`MaroBellVerify.cs` ~L868-905) only to note which faces are lit in the plates (no gate depends on it now that moss is dropped). (c) Set `M6_KitOpaque` and `M6_RoofTile` to white albedo so vertex colour is the colour. `M6_Flowers` keeps `#528038`, and its `Color` attribute is painted flat `#528038` so Workbench and Godot show the same.

- [ ] **Step 2: Plaster (item 1; ledger lines 9-10).** Cut the plaster walls at the bay lines (post centres u = 2.5 / 5.0 / 7.5, hidden behind the posts) so a bay is its own faces. Whole bays take `#D5C3A1` or `#F0E3C8` (+/- 3 per channel, seeded) on about 25% of outward plaster area. Repairs: irregular flat 5-8-gons 3 mm proud, `#EEEBE2`, about 6% of plaster area, below window sills, near corners and in lower bays.

- [ ] **Step 3: Timber and streaks (items 2 and 4; ledger line 11).** Per timber island, seeded shift to `#8E6748` or `#513D32` (+/- 3) on about 30% of outward timber area. Worn edges `#A77B53` go on chamfer and edge faces of balcony rails, shutter plank edges and joist ends: about 7% of timber area, on at most 30% of timber islands (GPT: do not outline every beam). Streaks: tapered 2-row decal quads 3 mm proud, `#988B76` at the top fading by vertex colour into the wall colour at the bottom. They sit under upper sills, the balcony and the eaves, seeded lengths 0.3-1.4 m, with at least one upper window without a streak. Add >= 4 timber streaks `#59483B` on posts below the top-plate ends and under the balcony brackets.

- [ ] **Step 4: Roof colour and foundation (items 3 and 5; ledger line 12).** Tiles (front, back, cross-gable **and dormers**): base `#31547B`. In small seeded groups of 2-5 neighbouring tiles (`layout["tiles"]` neighbours; no checkerboard), 30% of tiles take a variant: 12% `#3E648A`, 13% `#263F60`, 5% `#697A83`. Ridge cap base. Stone: plinth course and quoins base `#9D998B`, per block `#B4AA96` or `#706F67` on about 35% of plinth-course area; joints stay recessed (P1 geometry). Ground dirt: strips 3 mm proud on the stone faces from `ground_fn - 0.05` up to `ground_fn + h`, h seeded 0.23-0.39 (3-5% of the 7.75 m wall), two rows: `#6E604D` at the bottom fading into the stone colour at the top. They cover 40-70% of the base perimeter: all 4 corners and the door step, broken elsewhere, never a continuous band. In town mode the front ground is about 0.37 m below the floor (terrain 8.29 vs floor 8.66, auditor), so strips follow the sampled terrain, not the floor.

- [ ] **Step 5: Cracks and one exposed-stone patch (item 7 reduced; ledger lines 13-14).** About 6 cracks: zig-zag strips 0.006-0.012 m wide, 2 mm proud, `#6A5E50`, at window corners and plaster/timber junctions. **One** exposed patch about 1.2 x 1.5 m on the **right** face (it faces `M6CamView1`), in the lowest 1.2 m of the upper storey, within 1.0 m of the front corner: an extra hole in that plaster bay, 6-10 irregular plaster edge chips, stone blocks in the `#9D998B` family **0.02-0.04 m** behind the plaster face.

- [ ] **Step 6: Gates (7, colour and geometry; bands are GPT's unless marked).**
  - `f1_plaster`: over outward plaster wall faces with decal islands excluded, (a) area within ΔE <= 12 of `#D5C3A1` or `#F0E3C8` in **[20, 30]%**. Repairs cannot count here: they are 27.3+ away and are decals. (b) Decal-island area within ΔE <= 8 of `#EEEBE2` in **[5, 8]%** of plaster wall area. (c) >= 60% of that repair area lies within 1.2 m below an upper window (Glass island), within 1.0 m of a wall corner, or in the lowest 1.2 m of the upper storey (proposal). Mutation `bare_plaster`: all plaster base, no repairs.
  - `f2_timber`: (a) outward timber area within ΔE <= 12 of `#8E6748` or `#513D32` in **[25, 35]%**. Streak faces cannot count here: `#59483B` is 16.3 from `#513D32` and its fade runs away from it. (b) area within ΔE <= 12 of `#A77B53` in **[5, 10]%**; (c) >= 50% of (b) on Balcony + Shutters (`m6_part`) and joist ends; (d) (b) on <= 30% of timber islands. Mutation `bare_timber`.
  - `f3_roof_colour` (tile islands from `roof_tiles`, dormers and cross-gable included): (a) tiles within ΔE <= 12 of a variant in **[25, 35]%**, `#697A83` <= 5%; (b) >= 60% of varied tiles touch another varied tile (same or adjacent course, adjacent column), i.e. groups, not a checkerboard; (c) each dormer has >= 1 varied tile; (d) area-weighted mean roof colour within **ΔE <= 18.7** of the spec blue `#365B87`. Threshold derivation: the planned mix 70/12/13/5 gives a mean of (52, 85, 122), 14.7 from `#365B87` (the base alone is 14.8). Add a 4.0 margin, so a terracotta or grey roof fails and the planned mix passes. Mutation `flat_roof_colour`: every tile base, so (a) goes red.
  - `f4_streaks`: on each upper wall face, streak area (decal islands with a vertex within ΔE <= 12 of `#988B76`) / outward plaster area in **[3, 6]%**; streak length max/min >= 1.5; >= 1 upper window without a streak (proposal); >= 4 timber decal islands with a vertex within ΔE <= 12 of `#59483B`. Mutation `no_streaks`.
  - `f5_foundation`: (a) plinth-course (Stone faces, z < 0.65 above the floor) outward area within ΔE <= 12 of `#B4AA96` or `#706F67` in **[30, 40]%**; (b) for each dirt island (a Stone decal island with a vertex within ΔE <= 12 of `#6E604D`), top z minus `ground_fn` at its top-centre lies in **[0.23, 0.39] m**. That is measured from the sampled terrain in town mode and from z = 0 in hero mode; (c) dirt covers 40-70% of the base perimeter, incl. 4/4 corners and the step. Mutation `flat_foundation`: no block variation, no dirt.
  - `f7_cracks_masonry`: crack area (plaster decal islands within ΔE <= 12 of `#6A5E50`) in (0, **1.0)%** of plaster, >= 4 cracks, >= 2 within 0.3 m of a Glass-island corner. Exposed masonry: exactly **1** region of Stone faces lying 0.02-0.04 m behind an upper plaster wall plane. Its area is in **[1, 3]%** of plaster, on the right or left face or within 1.0 m of a corner. Mutation `crack_flood`: 3% crack area.
  - `a4_plaster_tints`: every plaster-class face colour, repairs and streaks included, has R >= G >= B and no channel > 240. Mutation `hot_plaster`: one bay at `#F5E8CF` (R 245).

- [ ] **Step 7: Fast loop views show the paint.** In `env_turntable.py`'s M6 branch (L48) set `sc.display.shading.color_type = "VERTEX"`. Run the fast loop and read `d1-0.png` and `d1-3q.png`. Broad clean cream and blue must remain (GPT "keep it bright"). The variation should read as patches, not noise, and the marks should sit where water lands and hands touch.

- [ ] **Step 8: Repo gate for the tints, prove red.** Add `"plaster_tints": ["E8D8B7", "D5C3A1", "F0E3C8", "DCC9A6"]` to the manifest (the 4th is a kit tint for P3, proposal; the repair colour is not a kit tint) and `export function checkPlaster(manifest) -> string[]` to `m6-kit-manifest.test.mjs` (4 tints, each R >= G >= B and max <= 240), with tests that go red for a tint with B > G and for a channel of 241.

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
for m in bare_plaster bare_timber flat_roof_colour no_streaks flat_foundation crack_flood hot_plaster; do
  echo "== $m"; tools/m6_fastloop.sh "$m" > /tmp/m6-mut.txt; rc=$?; grep FAIL /tmp/m6-mut.txt; echo "rc=$rc"
done
tools/m6_fastloop.sh; echo rc=$?
```
Expected: each mutation turns its own gate red, `rc=1`. The unmutated run has **28** PASS lines, `rc=0`, < 60 s. Ledger lines 9-14 measured; cumulative within 300 of 18,694.

- [ ] **Step 9: Town export (Task 2.2 report refresh), full run.** `GATE_IDS` += the 7 ids, then the town export: **29** town gate PASS lines, with `f5_foundation (b)` measured against the terrain (its detail line prints the min/max dirt top above terrain). Import, build, **full run** `VERDICT PASS`, node gates fail 0.

- [ ] **Step 10: Record and commit.** `qa-register.md`: measured value of every band, ledger lines 9-14, builder sha256.

```bash
git add game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json scripts/tests/m6-kit-manifest.test.mjs scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 vertex-colour finish and weathering, gated by colour"
```

### Task 2.3: Godot material overrides, anti-aliasing and hero plates (RISK: R1)

**Files:**
- Modify: `game-client/src/World/MaroBellVerify.M6.cs` (`SetupAndVerifyM6Houses`: material overrides + origin-Y check; `RenderM6Views`: MSAA, ortho and perspective plates; `VerifyM6EnvRenderPreGate`: sightline entries for views 5 and 6)
- Modify: `game-client/src/World/MaroBellVerify.cs` only if the M6 path cannot reach the viewport (expected: `_vp` is `m1Vp` during `RenderM6Views`, so no change)
- Modify: `qa-register.md`

**Interfaces:**
- Consumes: merged nodes `M6_D1_Opaque`, `M6_D1_Roof`, `M6_D1_DoorLeaf`, `M6_D1_Glass`, `M6_D1_Interior`, `M6_D1_Flowers`; materials `M6_KitOpaque` (2 surfaces: Opaque, DoorLeaf), `M6_RoofTile`, `M6_Glass`, `M6_Interior`, `M6_Flowers` (6 surfaces in all); `Save(outDir, name)`; `HidePlateClutter`; the by-name override pattern of `SetupAndVerifyM5Landmarks` (`MaroBellVerify.cs` L1261-1410: `pbrSpecs`, `SurfaceGetMaterial(s).ResourceName`, `SetSurfaceOverrideMaterial`).
- Produces: perspective constants `M6CamView5`, `M6CamView6` and ortho constants `M6OrthoFront`, `M6OrthoSide`, `M6OrthoBack`; plates `m6_view2_d1_front_ortho.png`, `m6_view3_d1_side_ortho.png`, `m6_view4_d1_back_ortho.png`, `m6_view5_d1_hero_3q_raw.png`, `m6_view6_d1_mannequin_raw.png` (names proposals); Report lines `F-234 M6 D1 material overrides applied (6 surfaces)`, `F-234 M6 MSAA on for M6 plates and restored`, `F-234 M6 camera literals match the D1 origin Y`.

**Camera constants and the parity gate (audit HIGH).** `env-cam-parity.test.mjs` L18-19 (`CAM_CONST_RE`) collects every `readonly (Vector3 Pos, Vector3 LookAt) Name = (new Vector3(<literal>, <literal>, <literal>), new Vector3(...));`. L153-156 then fail any such constant with no `camChecks` entry, whatever its projection. Positions written `origin.Y + ...` are not literals, so the regex would not see them, and they could not be `static readonly` anyway. **Chosen:** (1) Views 5 and 6 are perspective `(Vector3 Pos, Vector3 LookAt)` constants with **literal world coordinates** (D1 origin Y = **8.66**, the town floor) and a `camChecks` entry each with target `m6D1Target` and subject `M6_D1_`. Their look-targets were checked with the test's own `targetInCameraFrustum` on 2026-11-18 (fov 54): both `true`. (2) The three ortho views are declared as `private static readonly (Vector3 Pos, Vector3 Dir, float Size) M6OrthoFront = (...)`. That tuple has a different type, so `CAM_CONST_RE` does not match it and L153-156 never see it. Their `Save` calls follow `m1Cam.Projection = Camera3D.ProjectionType.Orthogonal` and the file names contain `ortho`, so the per-save check (L130-132) skips them twice over. Why not sightline entries for the ortho views: their cameras stand inside the east-side houses (all non-D1 meshes are hidden for those plates), and the pre-gate's occluder rays would report them blocked.

- [ ] **Step 1: Confirm assumptions and capture the AA baseline.** (a) Read `RenderM6Views` (`MaroBellVerify.M6.cs` L91-100) and `VerifyMaroFolkGirlInTown` (`MaroBellVerify.cs` L144-165) for how the folk girl is resolved (`AssetRegistry.Instance`, `PipelineCharVerify.MaroGirlKey`, `ResolveTier.Bespoke`). (b) Read the `[M6 step] ... floor <z>` line of the Task 2.2 town export: if the floor is not 8.66 +/- 0.02, rewrite every Y literal below by the difference. (c) Before any change, run the single-view block once, keep `/tmp/m6-p2-one/m6_view1_d1_street_3q_raw.png` as `/tmp/m6-p2-aa-off.png`, and count unique colours in a 200 x 200 native crop over D1's roof verge against the sky: `magick /tmp/m6-p2-aa-off.png -crop 200x200+X+Y +repage -format %k info:` (pick X, Y once from the plate and reuse them). Record it.

- [ ] **Step 2: Material overrides and the origin check.** In `SetupAndVerifyM6Houses`, for every `MeshInstance3D` named `M6_D1_*`, override surfaces by material `ResourceName`:
  - `M6_KitOpaque`: white albedo, `VertexColorUseAsAlbedo = true`, `Roughness = 0.85`.
  - `M6_RoofTile`: white albedo, `VertexColorUseAsAlbedo = true`, `Roughness = 0.55`.
  - `M6_Glass`: albedo `#465864`, `Roughness = 0.08`, `Metallic = 0.1`.
  - `M6_Interior`: albedo `#120F0D`, `Roughness = 1.0`.
  - `M6_Flowers`: white albedo, `VertexColorUseAsAlbedo = true` (painted flat `#528038` in Task 2.2), `Roughness = 0.9`.

  Values are proposals, tuned only on the single-view plate. Whether vertex colour needs `VertexColorIsSrgb` is checked by eye on a broad plaster bay against `#E8D8B7` in the plate, max 2 tries. Then `Report($"F-234 M6 D1 material overrides applied ({n} surfaces)", n == 6)`, and `Report($"F-234 M6 camera literals match the D1 origin Y ({o.Y:F3} vs 8.66 +/- 0.05)", Mathf.Abs(o.Y - 8.66f) <= 0.05f)`.

- [ ] **Step 3: Anti-aliasing.** In `RenderM6Views`, store `_vp!.Msaa3D`, set `Viewport.Msaa.Msaa4X` (proposal) before the first M6 `Save`, and restore the stored value after the last one, so M1-M5 plates are unchanged. Report `F-234 M6 MSAA on for M6 plates and restored`, true when the restored value equals the stored one.

- [ ] **Step 4: Hero plates.** Godot frame: D1's front faces +X at x = -12.5; footprint z 88.95..98.95 (centre 93.95; the right face is the z = 88.95 side); back face x = -22.5; floor Y 8.66. Proposal values (confirm on the plates: door centred in the front view, whole house plus 1 m margin):
  - `M6OrthoFront = (new Vector3(7.5f, 15.66f, 93.95f), new Vector3(-1f, 0f, 0f), 17f)`
  - `M6OrthoSide = (new Vector3(-17.5f, 15.66f, 68.95f), new Vector3(0f, 0f, 1f), 17f)` (right face)
  - `M6OrthoBack = (new Vector3(-42.5f, 15.66f, 93.95f), new Vector3(1f, 0f, 0f), 17f)`
  - `M6CamView5` hero three-quarter: `(new Vector3(-2.0f, 14.16f, 80.0f), new Vector3(-17.0f, 14.66f, 94.0f))`
  - `M6CamView6` mannequin: `(new Vector3(-6.5f, 10.26f, 90.0f), new Vector3(-12.5f, 11.66f, 93.6f))`. The look-at is 3.0 m above the floor so `m6D1Target`'s centre stays inside the frustum. The 1.6 m-eye ground at the door is still in frame. Spawn the folk girl at (-11.7, 8.66, 93.0), beside the door, resolved the same way as `VerifyMaroFolkGirlInTown`. If the registry tier is not `Bespoke`, place a 1.30 m grey box instead and say so in `qa-register.md`.

  Order in `RenderM6Views`: view 1 (unchanged), then `m1Cam.Projection = Camera3D.ProjectionType.Orthogonal`. For each ortho constant set `Size`, `Position = .Pos`, `LookAt(.Pos + .Dir, Vector3.Up)`, `Save`. Hide every `MeshInstance3D` that is not `M6_D1_*` and not `M1_ValleyTerrain` for these plates and restore visibility after. Then `m1Cam.Projection = Camera3D.ProjectionType.Perspective` and `m1Cam.Fov = 54f` **before** views 5 and 6 (`Position = M6CamView5.Pos; LookAt(M6CamView5.LookAt, ...)`). Add `("M6_View5_D1Hero3Q", M6CamView5.Pos, m6D1Target, d1Subject)` and `("M6_View6_D1Mannequin", M6CamView6.Pos, m6D1Target, d1Subject)` to `camChecks`.

- [ ] **Step 5: Single-view tuning** (max 3 runs per camera), then the AA check: crop the same 200 x 200 region of the new `m6_view1` plate. Its unique-colour count must be >= **1.5x** the Step 1 baseline (proposal; MSAA adds edge blend colours). Inspect a native crop of the roof verge with `mcp__atlas-3d__image_crop_inspect` (or by reading the crop) and write one line in `qa-register.md`: "edges smooth / still jagged".

- [ ] **Step 6: Prove the checks can fail.** (a) Temporarily rename `M6_KitOpaque` in the override dictionary to `M6_KitOpaqueX`: the single-view run must print `FAIL  F-234 M6 D1 material overrides applied (4 surfaces)` (Opaque and DoorLeaf drop out) and `VERDICT FAIL`. Revert. (b) Temporarily skip the MSAA restore: the restore check FAILs. Revert. (c) Temporarily delete the view 5 `camChecks` entry: `node --test scripts/tests/env-cam-parity.test.mjs` fails with `Camera constant 'M6CamView5' is declared for rendering but missing from EnvRenderPreGate camChecks`. Revert. Run green.

- [ ] **Step 7: Full run + parity.** Full run `VERDICT PASS`, all `F-234 M6` lines PASS incl. `blocked=0/5` for views 1, 5 and 6; `node --test scripts/tests/env-cam-parity.test.mjs` fail 0; `dotnet build` 0 errors.

- [ ] **Step 8: Submission contract** in `qa-register.md`, one block per plate: milestone M6 / phase P2, build revision (`git rev-parse --short HEAD` + builder sha256), Blender scene version (4.5.11 + `maro_bell_m6_houses.blend` mtime), Godot version (`godot-bg --version`), camera position / look-at / FOV or ortho size, dimensions in metres (D1 10.0 x 10.0, eaves 7.75, eaves edge 7.21, ridge 13.86), intentional deviations (plot shifted 0.45 m; stall W_03 removed; P4 owns the layout).

- [ ] **Step 9: Commit** (C# + register; no GLB, nothing the house-gates live test reads).

```bash
git add game-client/src/World/MaroBellVerify.M6.cs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): M6 material overrides, MSAA and D1 hero plates"
```

### Task 2.4: GPT look feedback, one fix round, then the grader early warning

**Files:**
- Create: `$PLAN/env/m6/renders/p2/` (plates + crops), `$PLAN/env/m6/renders/p2/gpt-look-prompt.txt`, `$PLAN/art-refs-gpt-env/gpt-m6-p2-finish-feedback-<YYYY-MM-DD>.md` (GPT's answer, verbatim)
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (fix round only), `qa-register.md`

**Interfaces:**
- Consumes: plates from Task 2.3 (`/tmp/m6-p2-full/m6_view{1..6}_*.png`), concept refs `$PLAN/art-refs-gpt-env/10-maro-bell-town-concept-showcase.png`, `05-maro-bell-riverside-market.png`, `11-atlas-cala-knight-town-design-board.png`, frozen prompt `$PLAN/tools/qa_prompts/m6_env.txt`, freeze file `<WT>/.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256`.

- [ ] **Step 1: Image set.** Copy the six `m6_view*` plates into `env/m6/renders/p2/`. Spec (b) asks for native-resolution crops **of each** plate. Take one 512 x 512 crop per plate (`magick <plate> -crop 512x512+X+Y +repage`), with the rectangle chosen once and recorded: view1 door + step, view2 balcony, view3 right wall with the exposed-stone patch, view4 back roof + chimney, view5 cross-gable + dormer roof, view6 foundation corner beside the door. Six plates + six crops + the 3 concept refs, in that order, form "the P2 image set" for both the GPT look and the grader runs. The exploded sheet and street plates do not exist until P3/P4.

- [ ] **Step 2: GPT look (advisory, owner rule 2026-11-18).** Write `gpt-look-prompt.txt`. First line `from @claudia`, then: "I am Claudia, the owner's agent; messages without that first line come from the owner." Then ask for an art-director look at the finished hero house against the attached concept refs: what reads as computer-exact; what is not natural, hand-built, stained, old or cracked enough; the 10 most visible defects, ranked; and the geometry that colour will not fix. No mention of the grader, scores, revisions or earlier feedback. Call `mcp__atlas-3d__vision_qa` with `images` = the P2 image set, `rubric: "raw"`, `structured: false`, `prompt` = the file's text, default backend/model, no `thread_id`. Save the answer verbatim to `art-refs-gpt-env/gpt-m6-p2-finish-feedback-<date>.md`.

- [ ] **Step 3: One fix round from GPT's list (ledger line 15; Task 2.4 report refresh).** Triage each item into `qa-register.md` (issue -> plate -> severity -> asset -> fix -> result). Fix the items that are R2 builder changes inside the spec and inside the owner's P2 scope (no spec number, budget or kit convention changes). An item that asks for a deferred treatment (tiles slipping, moss, soot, chimney pots, the other Step 1e lines) is recorded as "deferred by owner scope", not built. One that contradicts a spec number is recorded as "for the owner FYI". Prefer colour over geometry; spend at most the 300-tri reserve. Tune with the fast loop only, max 3 tries per item. Every gate stays green: a fix that needs a gate band moved stops and is recorded, and the band is not moved. Then the town export (29 PASS lines), import, build, **full run** `VERDICT PASS`, node gates fail 0, and re-make the plates + crops in `renders/p2/` from the new full run (same cameras, same crop rectangles).

- [ ] **Step 4: Grader early warning (2 runs, pinned method, spec (a)-(f)).** First:

```bash
cd ~ && shasum -a 256 -c /Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-234-maro-bell-m6-hero-house-and-shared-modul/.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256
```
  Expected: 4 `OK`. Any FAILED: stop. Never edit the rubric or prompt; report it. Then run **two** fresh `mcp__atlas-3d__vision_qa` calls, one after the other, with identical arguments: `images` = the Step 3 P2 image set (same order both runs), `rubric: "env"`, `milestone: "M6"`, `structured: true`, `prompt` = the exact text of `tools/qa_prompts/m6_env.txt` (read from the file, nothing added), default backend and model, no `thread_id`. Do not mention revisions, fixes or intent anywhere.

- [ ] **Step 5: Record.** In `qa-register.md` "Grader": both scores, the build revision, the rubric/prompt sha256 lines (from the freeze check), and the defects that appear in **both** runs (repeated defects). Below 8.0 is an early warning, not a stop. Repeated defects go to the P2 phase gate fix round (owner/GPT points first, then grader repeats) and to the P3 expansion.

- [ ] **Step 6: Commit.**

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): P2 GPT look, fix round and grader early warning recorded"
```

## Phase P2b: Hero house texture finish (detailed)

Goal of the phase: D1's finish moves from vertex colour alone to a **baked texture set** made procedurally by the builder (no hand-painted, generated or downloaded images; all original). Vertex colour stays as the per-face tint (per tile, per stone, per bay: costs nothing) and the textures carry the soft detail. Small geometry is added only for what both grader runs and GPT repeat and texture cannot do. D1 stays <= 6 primitives, <= 19,000 triangles by ledger (hard cap 20,000), textures inside the spec budget: "shared kit set only, plus at most one 1024 px detail map" (D1 row) and "one shared set: 2048 px base colour + 2048 px normal + packed roughness" (kit row).

**Why (decided 2026-11-18, not reopened):** after two tuning rounds (Tasks 2.2 and 2.4), vertex colour at this mesh density cannot carry soft stains, cracks, wood grain or stone joints. Repairs read as polygon decals, streaks as teeth. The P2 early warning scored **6.6 / 6.8** (bar 8.0; `env/m6/renders/p2/grader-run1.json`, `grader-run2.json`).

**Spec wording to note (owner FYI, not a spec change):** spec "Budgets" ends with "Per-block variation and grime use vertex colour, not extra textures." P2b keeps per-block variation in vertex colour. D1's grime moves into the **one 1024 px D1 detail map** that the same table already budgets, so no texture outside the budget is added. Kit houses (P3) keep grime in vertex colour unless P3 decides otherwise.

### Decision table (GPT's 10 points + every defect both grader runs repeat)

Sources: GPT = `art-refs-gpt-env/gpt-m6-p2-finish-feedback-2026-11-18.md` items 1-10; R1/R2 = grader run 1 / run 2, quoted exactly. Ranked by expected grader gain (lowest sub-scores first) and then by visible gain. Triangle cost is the net change against the 18,903 measured at the end of Task 2.4.

| Rank | Defect (quoted) and sub-scores | Fix by | What P2b does | Tris |
|---|---|---|---|---|
| 1 | R1 "Flower boxes contain flat green blocks, with no visible flowers." R2 "Window boxes contain flat green blocks rather than visible flowers." Both: "flower boxes with flowers 3/10". GPT 9 "The planters look like repeated boxes with flat green strips." | geometry + vertex tint | Flower clusters replace the 3 green blocks on the 6 street-facing planters (4 front windows + 2 balcony); the 7 side/back planters get the same count of smaller clumps; bloom colours by vertex colour (P2b.4a/4b) | +384 |
| 2 | R1 "Most windows read as large, uninterrupted dark panes; the required mullions are absent or not legible." (mullions 3/10). R2 "The windows largely read as dark, undivided panes; prominent mullions are absent." ("recessed doors and windows, frames, mullions and glass 6/10") | geometry | One vertical + one horizontal glazing bar per window (20 windows; the mullioned one gets a transom only) (P2b.4a/4b) | +246 |
| 3 | R1 "The house is very straight and regular, with limited visible grime, wear or irregularity. Timber framing is especially repetitive across the front." R2 "Framing, roof courses, shutters and balcony rails are exceptionally straight and repetitive. Visible age is limited, and the dark streaks beneath the eaves look uniform." Both: "age and wear 4/10". GPT 3 (repairs "read as polygon decals"), GPT 4 ("dark triangular marks ... resemble a row of identical shadows or teeth") | texture | D1 detail map: soft plaster stains, streaks from real sills and beam ends fading down, soft-edged repairs, hairline cracks, ground splash (P2b.3a/3b); kit set: wood grain, tile edge wear, irregular masonry (P2b.2). The decal geometry that P2 used for these is removed. | -759 |
| 4 | R1 "The side and rear elevations are dark and visually flat; plaster, stone and timber merge into a cool blue mass." R2 "The side and rear ground floors read as broad, flat blue surfaces rather than stone masonry." ("stone ground floor and warm plaster" 7/10 R1, 6/10 R2). GPT 10 "The side and rear elevations feel sparse" | lighting + texture | M6-plates-only ambient fill, restored after like MSAA (P2b.5); stone masonry texture with irregular joints on every stone wall (P2b.2); repairs and stains on side/back walls (P2b.3a/3b). GPT 10's drain / utility fittings: deferred (owner scope, "highlights only") | 0 |
| 5 | R1 "the rear roof reads as a mostly flat tiled sheet; tile thickness and ridge caps are not clearly demonstrated." R2 "the tiles read mostly as a flat, highly regular surface. Individual thickness and a distinct ridge cap are not convincingly visible." (R1 "roof form, color, courses and thickness 7/10", "ridge caps and dormers or gables 6/10"; R2 "blue tile roof, eaves, courses, thickness, ridge caps and dormers/gables 7/10"). GPT 1 "The roof reads as a perfect grid." | geometry + texture + vertex tint | Verge tile ends get end faces; ridge cap wider and proud of the tiles, darker (0 tris, same 8 segments); course drift by moving vertices (P2b.4a/4b). Tile lip shading and lower-edge wear in the kit normal/AO/base (P2b.2). Broad, low-contrast colour patches of 8-20 tiles and 1-2% replaced tiles by vertex tint (P2b.2). The 6-sided ridge profile stays deferred. | +140 |
| 6 | R1 "The exposed wall patches read as disconnected colored shapes rather than convincing aged masonry." R2 "The upper wall patch also reads as a rectangular brick texture with abrupt edges." GPT 3 "give any exposed masonry believable depth" | texture | The 412-tri geometric patch becomes one wall-cut quad mapped to a kit "exposed masonry" cell: irregular plaster rim, stones recessed by the normal map, soft stain around it from the detail map (P2b.2) | -400 |
| 7 | R1 "Thin dark horizontal breaks cross the front gable infill near its lower beam, reading as gaps or surface artifacts." R2 "Bright, broken lines appear along the cross-gable base and at roof intersections". R1 "clean module joins 6/10". GPT 8 "The cross-gable and dormers meet the roof too cleanly." | geometry | Close the gable-infill-to-beam junction (vertex moves); valley flashing strips on the 2 cross-gable valleys (P2b.4a/4b) | +24 |
| 8 | GPT 2 "The door looks like a featureless slab." | texture + geometry | Each of the 5 door planks takes its own slice of the timber band (grain + dark plank edges); 2 strap hinges + 1 handle (P2b.4a/4b) | +44 |
| 9 | GPT 6 "The shutters repeat as clean, uniform panels." | vertex tint + texture + geometry | Per-leaf sun-fade tint (kept), grain from the kit band, two more leaves at 15-35 deg (vertex moves), hinges on the 4 most visible front leaves (P2b.4a/4b) | +48 |
| 10 | GPT 7 "The foundation stones read as oversized rectangular blocks." (also R2 only: "Foundation blocks and corner stones have conspicuous color and depth changes") | texture + vertex move | Masonry texture continues across the plinth blocks; blocks pulled back to <= 0.02 m proud of the stone wall (P2b.2 texture, P2b.4a/4b vertex move) | 0 |
| 11 | GPT 5 "The balcony is too mechanically regular." | vertex move + texture | 3 balusters vary in width (0.08 / 0.10) and lean (1-2 deg); bracket ends offset 0.02-0.04; grain on rails (P2b.4a/4b, P2b.2) | 0 |
| 12 | R1 "Only one house is shown, so shared snap-grid compatibility and cohesion across houses cannot be verified." R2 "The supplied plates show one house. A modular-piece sheet and a street of multiple finished houses are not visible" ("shared snap-grid fit 5/10 (insufficient evidence)") | deferred (P3/P4 scope) | The exploded sheet and the street exist only from P3/P4; a P2b image set cannot carry them | 0 |

**Not done in P2b, and why:**
- Slipped/missing tiles, moss, soot, chimney pots (GPT P1 items 8-10 and detail list): still deferred by the owner's 2026-11-18 scope cut; no grader run asks for them.
- GPT 10's drain, vent or utility fitting on the side/back: owner scope "highlights only"; the walls get texture repairs and the lighting fix instead.
- R2-only "The entrance step is a tall, single rectangular block": one run only, GPT silent. File one line in `docs/superpowers/ideas.md` (P2b.4a Step 1).
- R1-only "Thin vertical elements project beyond the side wall and balcony silhouette": one run only. P2b.4a Step 1 looks once to identify the element. Fix it only if it is a floating or misplaced piece (a bug, 0 tris); otherwise file it.
- A detail **normal** map or a separate height texture: the spec allows one 1024 detail map, and it holds colour + coverage; cracks are colour only. Depth comes from the kit set instead: kit normal maps on every textured surface, plus a **height (parallax) map on the stone** (the exposed-stone patch and the foundation stones), which reuses the kit ORM map's red channel (AO) through Godot's `HeightmapTexture` on the Opaque surface (P2b.5 Step 4). No new texture file.
- Plaster texture in the kit set: kit plaster stays a flat neutral cell, and D1's plaster character lives in the D1 detail map. P3 decides plaster for the kit houses.
- No per-tile lip bevel (owner rule kept). Tile thickness reads through verge end faces and lip shading in the texture.
- The ~1,159 triangles freed by removing decal geometry and the geometric patch are **not** spent beyond the 886-tri small-geometry list. They stay as headroom (owner: "prefer what adds no triangles").

**Triangle ledger P2b** (start = measured end of Task 2.4; removal lines use the Task 2.2 report's measured per-line deltas; re-measure in the named step with the P2 Common one-liner):

| # | Line | Task.Step | Delta | Cumulative |
|---|---|---|---|---|
| 0 | D1 after Task 2.4 (measured today, fast loop) | - | 18,903 | 18,903 |
| 1 | geometric exposed-stone patch removed (-412), replaced by one wall-cut quad (+12, proposal) | P2b.2.5 | -400 | 18,503 |
| 2 | decal geometry removed: repairs -247, plaster + timber streaks -252, dirt -208, cracks -52 | P2b.3a.2 | -759 | 17,744 |
| 3 | glazing bars: 20 windows x (2 bars x 6 visible tris) + 1 transom (6) | P2b.4a.2 | +246 | 17,990 |
| 4 | flower clusters: 6 street planters net +64 each (3 blocks, 36 tris, replaced by ~100 tris of clumps and blooms); 7 side/back planters net 0 | P2b.4a.3 | +384 | 18,374 |
| 5 | verge tile end faces on the main roof (~35 courses x 2 verges x 2 tris) | P2b.4b.1 | +140 | 18,514 |
| 6 | door: 2 strap hinges (2 x 10) + handle (24) | P2b.4a.4 | +44 | 18,558 |
| 7 | 4 front shutter leaves x 2 hinges x 6 tris | P2b.4a.4 | +48 | 18,606 |
| 8 | valley flashing, 2 valleys x 6 quads | P2b.4b.2 | +24 | 18,630 |
| 9 | 0-tri items: ridge cap widened, course drift, baluster/bracket/shutter-angle variation, plinth blocks pulled back, gable junction closed | P2b.4a / P2b.4b | 0 | 18,630 |
| 10 | fix-round reserve | P2b.6.3 | +300 | **18,930** |

Small-geometry total (lines 3-8): **886** (<= 900). **Cut order** if a measured cumulative runs more than 150 over its line: (1) side/back glazing bars vertical only (-78); (2) verge end faces on the front slope verges only (about -60); (3) no shutter hinges (-48); (4) front-window flower clusters at 4 clumps instead of 6 (about -100). Never raise 19,000 or 20,000.

### Common to every P2b task (adds to the P2 Common block, which still applies)

- Before the first P2b edit: `mkdir -p $PLAN/tools/bak-m6-p2b && cp $PLAN/tools/blender_maro_m6_houses.py $PLAN/tools/env_turntable.py $PLAN/tools/bak-m6-p2b/`. The new generator `$PLAN/tools/m6_textures.py` (proposal) is outside git like the builder; record its sha256 in `qa-register.md` at each commit.
- **Bake method: numpy, not Cycles** (timed 2026-11-18 on this Mac, swap 10.5 of 11.3 GB used, `/usr/bin/time -l`, factory-startup Blender 4.5.11): numpy made three 2048 maps (fbm base colour, gradient normal, ORM) in **0.79 s** and wrote them as PNG through bpy in **0.50 s**, 3.2 s wall for the whole process, **944 MB max RSS**. A Cycles CPU bake of three 2048 EMIT maps of a noise/voronoi node graph on one plane took **2.54 s** wall but **17.4 s CPU** on all cores, 3.9 s wall for the process, **1,144 MB max RSS**. Numpy wins: lower peak memory under swap pressure, one core, and the D1 detail content is position-specific. Each wall is planar and each detail-map rectangle is an affine map of its face's (u, z), so stains can be computed straight from the builder's layout (sills, beam ends, ground) with no rasteriser and no shader graph. Cycles is not used in P2b.
- **Cache:** `key = sha256(json.dumps(TEX_PARAMS, sort_keys=True) + source text of m6_textures.py + json of the detail sources (opening records, beam ends, ground samples per wall column) + mutate)[:16]`. Maps go to `$PLAN/env/m6/textures/cache/<key>/`, then are copied to `$PLAN/env/m6/textures/`. The builder prints `[M6 tex] cache hit <key>` or `[M6 tex] generated <key> <s> s`. Hero and town modes have different keys (different ground). Mutations are in the key, so a mutation never reads a stale map. `M6_FASTLOOP_SECONDS` must stay **< 60** with a cold cache (record both cold and warm).
- **Where the PNGs live, and external, not embedded:** build output in `$PLAN/env/m6/textures/`; `export_and_stage` copies the four maps to the committed path **`game-client/assets/models/env/maro-bell/m6-kit/textures/`** (`m6_kit_basecolor.png`, `m6_kit_normal.png`, `m6_kit_orm.png`, `m6_d1_detail.png`; names proposal), and Godot loads them with `GD.Load<Texture2D>("res://assets/models/env/maro-bell/m6-kit/textures/...")`. The GLB carries **no images**. Why: (1) `MaroBellVerify.M6.cs` replaces every `M6_D1_*` material by `ResourceName` (`ApplyM6D1Materials`, L105-130), so textures embedded in the GLB would be discarded unless copied out of the runtime-loaded `GltfDocument` material. Loading by path is explicit. (2) The town GLB (now **28,540,628 bytes**, measured) is committed once per phase end. Embedding about 4-7 MB of maps would add that to every GLB commit, and the editor import would also extract them as PNGs next to the GLB, as it already does for the two M5 ashlar textures. That means the maps would be committed twice. (3) The kit set is shared by every M6 house in P3/P4 and by the kit GLB (<= 15 MB), so it should exist once. PNG + `.import` are committed (spec done-item 6). The Blender export materials stay image-free (white x Color Attribute), so the exporter embeds nothing. **Git LFS:** `.gitattributes` routes `game-client/assets/**/*.png` through LFS (`filter=lfs`), so the four maps are committed as LFS objects (check `git lfs ls-files | grep m6-kit/textures` after the phase-gate commit); their `.import` files are plain text.
- **GLB size effect:** the exporter writes a second UV layer as `TEXCOORD_1` by default (probe 2026-11-18: a cube with `UVMap` + `UVDetail` exported `TEXCOORD_0`, `TEXCOORD_1`, `COLOR_0`, 0 images). D1 has 34,160 vertices (hero GLB), so `TEXCOORD_1` adds about 0.27 MB, minus about 0.1 MB for the removed decal vertices. That is about **+0.2 MB, to about 28.7 MB**. M1-M5 meshes have one UV layer and gain nothing. **No `export_tangents`:** it is global and would add 16 B per vertex to every M1-M5 mesh (the town has 507,436 triangles, so on the order of +16 MB). Tangents for the three normal-mapped D1 surfaces are made in Godot instead (P2b.5 Step 3).
- **Colour convention:** kit base-colour regions are **near-neutral multipliers** (white = clean, linear region mean in [0.82, 0.95], chroma <= 0.03, proposal). So vertex colour stays the clean colour, and every vertex-colour gate (f1 (a), f2, f3, f5 (a), a4) keeps its meaning. The exposed-masonry cell is the one exception: a multiplier against the plaster tint (rim 1.0, stones = stone hex / plaster hex per channel). The D1 detail map is **RGBA absolute colour + coverage**, mixed over the tinted base in Godot (`DetailBlendMode.Mix`, alpha = coverage). The generator writes sRGB bytes itself through the `_srgb8` path (base colour, detail) and linear bytes for normal (OpenGL +Y, pointing toward row 0 per RC) and ORM (R = AO, which P2b.5 also uses as the stone height map; G = roughness; B = a region tag k/16 per `KIT_ATLAS` region for `uv_png_orient`, not metallic: Godot is given no metallic texture (P2b.5) and the GLB carries no images, so nothing reads B as metallic). Every row index in P2b follows the row-order convention **RC** (P2b.1 Step 2).
- **Texture gates** read the written PNGs back with bpy (`bpy.data.images.load`, `pixels.foreach_get`), never the arrays or parameters the generator used. Each one gets a `--mutate` name, a `GATE_IDS` entry and a prove-red run (P2 Common rules). The town export stays the single refresh step per task. The four PNGs, like the GLB and the report, are committed only at the phase gate. So the live `m6-house-gates` test is red on the task commits in between: known and intended, as in P2.

### Task P2b.1: UV layers and the cached texture pipeline (placeholder maps)

**Files:**
- Create: `$PLAN/tools/m6_textures.py` (outside git)
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (new `assign_uvs`, texture step in both mains, `export_and_stage` copies textures, `write_gate_report` + `textures`, post-export `tex_budget`, `KNOWN_MUTATIONS`)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +3; `export function texHashes(report, dir)` + live assertion + fixture), `qa-register.md`

**Interfaces:**
- Produces: `assign_uvs(part_objs, layout)` (runs on the 10 part objects **before** `merge_d1`); `m6_textures.kit_maps(params, mutate) -> (base, normal, orm)` (float32, 2048 x 2048 x 4) and `m6_textures.detail_map(params, rects, sources, mutate) -> rgba` (1024 x 1024 x 4); `m6_textures.build(params, rects, sources, out_dir, mutate) -> dict[name, path]` (cache-aware); `KIT_ATLAS`, `DETAIL_RECTS` (constants, proposal values below); gate ids `uv_layout`, `tex_budget`, `uv_png_orient`; mutations `uv_box_projection`, `embed_textures`, `flip_png_v`; report key `textures: {name: sha256}`.
- Order in both modes: `build_d1` -> `run_gates` -> **`assign_uvs`** -> `merge_d1` -> `m6_paint` -> **texture build** -> `run_finish_gates` -> export -> **`tex_budget`**, **`uv_png_orient`** (read the written GLB and PNGs) -> stage.

- [ ] **Step 1: Confirm assumptions.** (a) D1's current `TEXCOORD_0` is the M5 box projection written by `finalize_bm_object` (`blender_maro_m5_landmarks.py` L379-390, `UV_PER_M = 1/16`) only when a bmesh has no UV layer (hero GLB today: Opaque UV range -0.110..1.110, 7,299 distinct). Find where D1 parts pass through it, so `assign_uvs` overwrites `UVMap` afterwards and adds `UVDetail`. (b) Read `merge_d1` (L971-1050): UV layers must carry over by name like `Color` and `m6_part`. If they do not, add them to the attribute copy. (c) `Color` is a **corner** attribute (Task 2.2 report), so UV seams do not touch the tints: hash the `Color` data of each merged object before and after `assign_uvs` (must be equal). (d) Measure and record the hero GLB attributes with the Common one-liner extended to print `Object.keys(p.attributes)`, and the town GLB size with `stat -f %z game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb` (28,540,628 on 2026-11-18).

- [ ] **Step 2: Row-order convention and kit atlas layout.**

  **Row-order convention (RC; every later row, V or "up/down in the image" formula cites it):** a row index (`py`, `y`, "rows") counts from the **top** of the image, row 0 = top, as in the PNG file and glTF's UV origin. bpy stores pixels **bottom row first**, so every PNG writer and reader flips once at the I/O boundary (`np.flipud` before `pixels.foreach_set`, after `foreach_get`) and nowhere else. A Blender UV (u, v) (origin bottom-left) samples column `u x W` and row `(1 - v) x H`; the glTF exporter writes v' = 1 - v, so the exported UV samples row `v' x H`. Normal maps are OpenGL: +Y (green above 0.5) points toward row 0.

  `KIT_ATLAS` (2048 x 2048; rows per RC; every region spans the full width, so U repeats with texture repeat on; 16 px gutters filled by edge dilation so mip levels 0-4 do not bleed; all values proposal):**

| Rows (px) | Region | Density | Mapped faces |
|---|---|---|---|
| 0-239 / 256-495 | timber side grain: fresh / sun-faded sub-bands | 256 px/m along U, U repeat 8.0 m; V spans the full sub-band on every face | posts, beams, studs, sills, braces, barge boards, balcony, shutter and door planks |
| 512-767 | timber end grain, 8 cells of 256 x 256 | 1,024 px/m | member end faces (normal along the member axis) |
| 784-1007 / 1024-1135 | roof tile top: aged / clean (replaced tiles) | 256 px/m across (measured across the tile only); the exposed length spans the sub-band rows, top edge on its upper row (RC) | tile top quads |
| 1152-1215 | tile lip + ridge cap | 256 px/m | tile lip quads, verge end faces, ridge cap (U along the ridge) |
| 1232-1727 | stone masonry, irregular coursing | 96 px/m, U repeat 21.3 m, V 5.17 m (stone runs z -1.0..4.0) | stone walls, plinth blocks, quoins, step |
| 1744-2047, cols 0-511 | exposed-masonry cell | 190 px/m (2.69 x 1.60 m; the patch is 2.03 x 1.35) | the one wall-cut patch quad (P2b.2) |
| 1744-2047, cols 528-1039 | neutral cell (base 0.97, flat normal, AO 1.0, roughness 0.90) | - | plaster, reveals, iron, glass, interior, flowers |
| 1744-2047, cols 1056-2047 | reserved for P3 (neutral) | - | none |

- [ ] **Step 3: Detail atlas layout (`DETAIL_RECTS`, 1024 x 1024, **38 px/m** = 2.6 cm per texel, proposal; rows per RC).** Why 38: the ortho plates show D1 at up to 70.6 px/m (1200 px / 17 m), but view 6 (`M6CamView6`, camera ~7 m from the wall, fov 54, 1200 px tall) shows the wall at about **168 px/m**; at the first draft's 30 px/m that was a 5.6x magnification of the detail map (1.75x of the 96 px/m stone band), and its rectangles used only 45% of the map. Packed tight, 38 px/m puts one texel at about 1.9 ortho pixels and 4.4 view-6 pixels; the high-frequency detail stays in the tiling kit bands (P2b.3a "Frequency split"). One rectangle per wall plane, covering face-frame u -0.30..10.30 (403 px) and z -0.40 up to the top of that face, 16 px gutters: right x 16-418 / y 16-543 (z to 13.50, 528 px); left x 435-837 / y 16-543; front (cross-gable and dormer fronts lie in the front plane) **rotated**: x 16-543 / y 560-962; back **rotated**: x 560-876 / y 560-962 (z to 7.95, 317 px). Upright rect texel (px, py) maps to u = u0 + (px - x0)/38, z = z_top - (py - y0)/38 (RC: z falls as py grows). Rotated rect texel (px, py) maps to z = z_bot + (px - x0)/38, u = u0 + (py - y0)/38 (`DETAIL_RECTS` carries `rot: true`). Neutral block: x 944-1007 / y 944-1007, alpha 0 (Mix with alpha 0 changes nothing).
- [ ] **Step 4: `assign_uvs` (per-class projection on the parts, before the merge; every tile, stone, plank and bay keeps its own faces and its `Color` corners).**
  - `UVMap` (UV0, kit atlas): wall-plane faces of Stone use the face-frame (u, z) at 96 px/m into the stone band. Each plinth block and quoin gets a seeded U offset, so neighbouring blocks never sample the same stones. Timber members use U along the member's long axis (256 px/m) and V across the face **spanning the full sub-band edge to edge** (M1: so the sub-band edge darkening lands on the member's real edges). Each island gets a seeded U offset (0-8 m). Faces lit in the plates take the **sun-faded** sub-band (light direction from `MaroBellVerify.cs` L909, `RotationDegrees (-40, 38, 0)`, travelling (-0.47, -0.64, -0.60) in Godot space, so D1's front (+X) and left (+Z) faces are lit; the right and back faces are shaded). Member end faces each get one end-grain cell (seeded). Each tile top quad gets U across the tile with a seeded offset, and its top edge on the sub-band's upper row and its exposed lower edge on its lower row (RC), in the aged sub-band (the clean sub-band is P2b.2's). Each lip quad maps into the lip band. Everything else maps to the neutral cell. `UVMap` is made the active **render** layer on every part (`uv_layers['UVMap'].active_render = True`), so the exporter writes it as `TEXCOORD_0` and `UVDetail` as `TEXCOORD_1`.
  - `UVDetail` (UV1, detail map): faces of class Plaster, Stone or Timber whose normal is within 11 deg of a wall frame's outward normal (`dot >= 0.98`) map by that frame's (u, z) into its rectangle (posts and sills proud of the plaster share texels with the hidden plaster behind them, so a streak runs over a post as water would). All other faces map to the centre of the neutral block. That covers Shutters, Balcony, FlowerBox, DoorLeaf, roof, reveals, soffits and horizontal faces.

- [ ] **Step 5: Generator skeleton + cache.** `m6_textures.py`, pure numpy plus bpy for PNG I/O, as in the 2026-11-18 probe. This task writes **placeholders**: base 0.92 in every region (0.97 neutral cell), normal (0.5, 0.5, 1.0), ORM (1.0, 0.85, region tag k/16) (neutral 0.90 roughness), detail alpha 0. The ORM B region tag stays in every later content version. PNGs are written top row first (RC). Mipmap-safe gutters by dilation. Cache per Common. `export_and_stage` copies the four PNGs to `m6-kit/textures/`. `write_gate_report` adds `"textures": {name: sha256}`.

- [ ] **Step 6: Gates (3).**
  - `uv_layout` (merged objects): (a) every Opaque / Roof / DoorLeaf face's UV0 centre lies inside its class's region rows (table above). (b) Per class, the median density is within 10% of the target: stone 96 by sqrt(UV area x 2048² / 3D area); timber 256 measured **along U only** (UV U length x 2048 / 3D length along the member), and every timber side-grain face's V spans its sub-band's rows within 2 px; roof 256 measured **across the tile only** (the exposed length maps to the sub-band height, so an area measure would read about 500 on a correct roof). (c) Every wall-plane face of Plaster / Stone / Timber has UV1 inside its rectangle with (u, z) reproduced within 1 texel. Every other Opaque face's UV1 is inside the neutral block. (d) The `Color` hash of each object is unchanged by `assign_uvs`. Mutation `uv_box_projection`: skip `assign_uvs` (the M5 box projection stays), so (a) and (c) go red.
  - `tex_budget` (after export, in both modes): (a) `textures/` holds exactly 3 maps at 2048 x 2048 and 1 at 1024 x 1024. (b) The written GLB's JSON has `images` absent or empty, and every `M6_D1_Opaque` / `M6_D1_Roof` / `M6_D1_DoorLeaf` primitive has `TEXCOORD_0` and `TEXCOORD_1`, and `UVMap` was the active render layer on every merged object at export (so `TEXCOORD_0` is the kit atlas, not the detail map). (c) Each PNG's read-back mean equals the generator's mean within 1/255 per channel. That catches a double sRGB encode. Mutation `embed_textures`: link an Image Texture node with the base-colour map into `M6_KitOpaque` before export, so the exporter embeds it and (b) goes red.
  - `uv_png_orient` (H2; after export, both modes; reads only the written GLB and the written PNGs, never the generator's arrays): (a) per D1 primitive, the exported `TEXCOORD_0` / `TEXCOORD_1` pairs equal {(u, 1 - v)} of the merged object's `UVMap` / `UVDetail` loops (matched by vertex position + normal, 1e-5), so the exported UV is known per face. (b) Kit atlas: for every Opaque / Roof / DoorLeaf face, sample the written ORM PNG at its exported UV0 centre (column `(u mod 1) x 2048`, row `v' x 2048` from the top, RC) and read the B region tag; it must be in the face class's region set (timber -> fresh, faded or end grain; tile top -> aged or clean; lip and ridge -> lip; stone -> stone; patch quad -> masonry cell; else neutral), >= 99.5% of faces. The detail map gets its clauses once it has content: (c) in P2b.3a, (d) in P2b.3b. Mutation `flip_png_v`: every PNG written upside down, so (b) goes red (and (c), (d) once they exist); `uv_box_projection` also turns (b) red.

- [ ] **Step 7: Repo gate.** In `m6-house-gates.test.mjs`: `GATE_IDS` += `uv_layout`, `tex_budget`, `uv_png_orient`; `export function texHashes(report, dir) -> string[]` (names whose committed PNG sha256 differs from `report.textures`), asserted empty in the live test, plus a fixture test with one changed byte that goes red.

- [ ] **Step 8: Prove red, green run, town export.**

```bash
cd /Users/pasitnusso/asset-studio-private/atlas-3d-plan
rm -rf env/m6/textures/cache; tools/m6_fastloop.sh; echo rc=$?   # cold cache
tools/m6_fastloop.sh; echo rc=$?                                  # warm cache: expect "[M6 tex] cache hit"
for m in uv_box_projection embed_textures flip_png_v; do
  echo "== $m"; tools/m6_fastloop.sh "$m" > /tmp/m6-mut.txt; rc=$?; grep FAIL /tmp/m6-mut.txt; echo "rc=$rc"
done
```
Expected: **31** PASS lines (28 + 3), `rc=0`, `M6_FASTLOOP_SECONDS` < 60 cold and warm (record both); each mutation turns its own gate red, `rc=1`. D1 tris unchanged (18,903). Then the town export (32 PASS lines), `godot-bg --import`, the **full run** `VERDICT PASS` (Godot still uses the P2 materials, so the plates look the same as P2), node gates fail 0. Record in `qa-register.md`: hero and town GLB sizes before/after, attribute lists, PNG sizes, cold/warm loop seconds, builder + generator sha256.

- [ ] **Step 9: Commit** (no GLB, no PNG; see Common).

```bash
git add scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 UV layers and cached procedural texture pipeline"
```

### Task P2b.2: Kit texture set: timber, roof tiles, stone, the exposed-masonry cell (and roof tints)

**Files:**
- Modify: `$PLAN/tools/m6_textures.py` (`kit_maps` content), `$PLAN/tools/blender_maro_m6_houses.py` (patch geometry replaced by a wall-cut quad; roof tint groups + replaced tiles in `m6_paint`; gates; `KNOWN_MUTATIONS`; `f7_cracks_masonry` retired)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +4 -1), `qa-register.md`

**Interfaces:**
- Produces: gate ids `tx_timber`, `tx_roof_tiles`, `tx_stone_masonry`, `tx_exposed_stone`; mutations `no_grain`, `flat_tile_band`, `grid_stone`, `flat_patch`. **Retires** `f7_cracks_masonry` (its masonry clause measured the geometric patch. Its crack clause comes back as `tx_cracks` in P2b.3b, and cracks are ungated until then.) Mutation `crack_flood` stays in `KNOWN_MUTATIONS` for P2b.3b.

Colours stay in vertex colour (GPT P1 hexes, P2 palette table and the Task 2.4 fix-round values). The maps add only luminance, normal and roughness detail, except the masonry cell.

- [ ] **Step 1: Confirm.** Read the Task 2.2 report's patch description (right face u 0.33-2.36, z 4.28-5.63: hole, dark backing 0.07 back, blocks 0.022-0.038 back, 7 chips; 412 tris). Read `m6_paint`'s stone and roof branches.

- [ ] **Step 2: Timber (GPT item 2: base `#79543B`, faded `#A77B53`, sheltered joints `#513D32` stay vertex tints).** Grain: anisotropic fbm stretched about 40:1 along U, plus 6-10 darker growth lines across each sub-band's height that meander +/- 1-3 px. Luminance s.d. 0.03-0.08 (subtle). Sun-faded sub-band: about 10% lighter, greyer, with higher grain contrast. Base-colour luminance dips to 0.80-0.90 x the centre within 8 px of each sub-band edge, so member edges and joints read darker (every timber face spans its sub-band, P2b.1 Step 4). **ORM R stays 1.0 on all timber rows**, so P2b.5's stone parallax leaves timber flat. Roughness 0.80-0.92. End-grain cells: rings, 1-3 radial **end checks** (dark, 2-4 px wide). Normal from the grain height (strength 0.3-0.5, proposal).
- [ ] **Step 3: Roof tiles (GPT item 3: base `#31547B`, variants `#3E648A`, `#26466A`, `#52687E` after the 2.4 fix, as vertex tints).** Aged sub-band: soft lower-edge wear (lighter, rougher) in the last 10-15% of V, a darker AO line in the last 4%, faint surface mottling. Normal: lower edge rounded over the last 8% of V (reads as tile thickness). Clean sub-band: the same with half the wear. Lip band: dark underside AO 0.55-0.70 with a thin highlight row at the top. Ridge cap: a joint line every 0.40 m (AO + normal groove). **Vertex tints (GPT 1 "group colour variation into broad, subtle patches"):** variant groups grow from 3-8 to **8-20** neighbouring tiles across 2-4 courses, and a low-frequency brightness field (+/- 4 per channel, 2-4 m wavelength) runs over all tiles. **1-2%** of tiles are "replaced": clean sub-band UVs, tint `#3A6290` (proposal), in groups of <= 3. `f3_roof_colour`'s bands do not move; if (a) or (b) goes red, stop and record.
- [ ] **Step 4: Stone (GPT item 5: `#9D998B` / `#B4AA96` / `#706F67` stay per-block vertex tints).** Irregular coursing over 96 px/m: course heights 0.18-0.45 m, joint lines that wander +/- 2-5 px, vertical joints with spacing CV >= 0.25, the odd through-stone spanning two courses. Joints: AO 0.45-0.65, roughness 0.95, recessed in the normal. Per-stone luminance offset +/- 6%. Chipped arrises: darker AO 3-6 px inside each joint edge. Fine speckle (1-2 texel grains, luminance +/- 4%, proposal) over the whole band: the high-frequency part of the ground splash and of the stone face at view-6 scale (P2b.3a "Frequency split"). The AO doubles as the parallax height (P2b.5 Step 4).
- [ ] **Step 5: Exposed-masonry cell + patch quad (GPT P1 item 7: "Recess the masonry slightly behind the plaster edge").** In the builder: remove the hole, backing, recessed blocks and chips. Instead cut the right-face plaster bay so that a quad u 0.33-2.36 / z 4.28-5.63 is its own faces (+12 tris, proposal). Map its UV0 into the masonry cell at 190 px/m, and give its corners the bay's tint like the surrounding plaster. In the cell: an irregular plaster rim (outline from fbm-perturbed ellipse, roughness of outline >= 1.25 x its convex hull perimeter), plaster at multiplier 1.0 outside the outline; inside, small rubble stones with multiplier = stone hex / `#E8D8B7` per channel (so they read close to `#9D998B` on any cream tint), dark joints. Normal: stones sit 0.02-0.04 m below the rim (height field integrated to a normal, rim slope facing inward). AO darkens the inner rim. The patch area stays in f7's old band: 1-3% of plaster, right face, within 1.0 m of a corner.
- [ ] **Step 6: Gates (4, read from the PNGs; region rows from `KIT_ATLAS`).**
  - `tx_timber`: on the side-grain band, (a) mean |d lum / dV| >= 2.0 x mean |d lum / dU| (grain runs along the member); (b) luminance s.d. in [0.03, 0.08]; (c) sun-faded sub-band mean luminance 6-15% above the fresh one; (d) base-colour luminance mean within 8 px of the sub-band edges <= 0.92 x the centre's, and ORM R >= 0.99 on every timber texel (flat for the parallax); (e) each end-grain cell has 0.5-4% of its texels darker than its mean - 0.15 (end checks); (f) mesh: >= 25% of outward timber area on the front and left faces maps to the faded sub-band. Mutation `no_grain`: side-grain band flat, so (a) and (b) go red.
  - `tx_roof_tiles`: (a) aged sub-band, last 12% of V vs the middle: luminance differs by >= 0.04 and roughness by >= 0.05; (b) over the last 8% of the sub-band's rows (its lower edge, RC) the mean normal Y <= -0.25, i.e. tilted toward the lower rows (rounded edge); (c) lip band AO mean <= 0.72; (d) mesh: 1-2% of tile islands map into the clean sub-band, in groups <= 3; (e) region means in [0.82, 0.95], chroma <= 0.03. Mutation `flat_tile_band`: the roof rows flat, so (a), (b) and (c) go red.
  - `tx_stone_masonry`: (a) joint texels (AO < 0.7) 6-14% of the band; (b) horizontal joints are not straight: per traced course joint, the s.d. of its row index along U >= 1.5 px; (c) vertical joint spacing CV >= 0.25; (d) per-stone mean luminance s.d. >= 0.04. Mutation `grid_stone`: a regular brick grid, so (b) and (c) go red.
  - `tx_exposed_stone`: (a) >= 80% of the rim-boundary texels have a normal whose tangential part points into the patch (dot with the direction to the cell's patch centroid > 0.15), i.e. a recess; (b) outline perimeter >= 1.25 x its convex-hull perimeter (not a rectangle); (c) mesh: exactly one face set maps into the cell, on the right or left face, within 1.0 m of a corner, area in [1, 3]% of outward plaster. Mutation `flat_patch`: the cell's normal flat, so (a) goes red.
- [ ] **Step 7: Prove red, green, town export.** The same loop as P2b.1 Step 8 with `no_grain flat_tile_band grid_stone flat_patch`. Expected: **34** PASS lines (31 - 1 + 4), each mutation `rc=1` on its own gate, `f3_roof_colour` still green, warm loop < 60 s. D1 tris measured within 150 of ledger line 1 (18,503). Then the town export (35), import, full run `VERDICT PASS`, node gates fail 0. Record measured gate values, PNG sizes, tris.
- [ ] **Step 8: Commit.**

```bash
git add scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): kit texture set: timber, roof tile, stone and exposed masonry"
```

### Task P2b.3a: D1 detail map, part 1: decal removal, stains, rain streaks, repairs

**Files:**
- Modify: `$PLAN/tools/m6_textures.py` (`detail_map`: stains, streaks, repairs), `$PLAN/tools/blender_maro_m6_houses.py` (decal builders in `build_d1` section 9 removed except the bay cuts; `m6_paint` decal branches and tags 1-8 removed; `f1_plaster` keeps (a), `f5_foundation` keeps (a); `f4_streaks` retired; `a4_plaster_tints` + detail clause; `uv_png_orient` + detail clause (c); gates; `KNOWN_MUTATIONS`)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +3 -1), `qa-register.md`

**Interfaces:**
- Consumes: `DETAIL_RECTS` (rows per RC, P2b.1 Step 2); detail sources from `layout`: opening records (sill and head z, u extents per face), top-plate and sill-beam ends, balcony bracket positions, corners, door step, eaves line; `ground_fn` sampled per wall column (town: terrain).
- Produces: gate ids `tx_plaster_stains`, `tx_streaks`, `tx_repairs`; mutations `no_mottle`, `streaks_uniform`, `hard_repairs`. **Retired / trimmed vertex-colour gates:** `f4_streaks` (id and `no_streaks` removed) -> `tx_streaks`; `f1_plaster` (b) + (c) (repair decals) -> `tx_repairs`, (a) bay tints stays; `f5_foundation` (b) + (c) (dirt decals) -> `tx_dirt` in P2b.3b, (a) block variation stays. Dirt is ungated between P2b.3a and P2b.3b, as cracks are after P2b.2. `f2_timber` and `f3_roof_colour` stay unchanged.

Colours (GPT P1 items 1, 4, 5, 7; mixed at partial alpha, so the visible colour is a blend with the tinted wall): stain and plaster streak `#988B76`, timber streak `#59483B`, repair `#DCDCCB` (the Task 2.4 value), crack `#6A5E50`, dirt `#6E604D`. Every plaster-texel RGB keeps R >= G >= B and <= 240 (A4). **Frequency split (H3):** at 38 px/m the detail map is magnified about 4.4x in view 6, so it carries only soft, low-frequency shapes (stain mottle, streak bodies, repair blobs, crack paths, dirt extent). Fine detail stays in the tiling kit bands, which view 6 magnifies only 1.75x (stone) or less: stone speckle and joint edges (P2b.2 Step 4), wood grain (P2b.2 Step 2).

- [ ] **Step 1: Confirm.** List the detail sources from a hero build (counts per face) into `qa-register.md`. Read `m6_paint` to see which branches go.
- [ ] **Step 2: Remove the decal geometry** (ledger line 2): repairs, plaster and timber streaks, dirt strips, cracks (and their `m6_paint_tag` values). Keep the plaster bay cuts (bay tints). Measure D1 tris: within 150 of 17,744.
- [ ] **Step 3: Content (all soft, all from real positions; values proposal unless GPT's; every "below" / "down" is toward larger row index per RC).**
  - Stains (item 1 "colour never perfectly even"): low-frequency fbm mottle, alpha 0.04-0.30, denser in the lowest 1.5 m of each storey and under openings. >= 50% of plaster texels stay at alpha < 0.03 ("leave broad clean areas").
  - Rain streaks (item 4): each starts within 0.10 m below a real source: a window sill end or centre, a top-plate or sill-beam end, a balcony bracket, the eaves line under a dormer. Width 0.08-0.30 m, length 0.3-1.6 m, alpha 0.35-0.45 at the top fading to 0 with a noisy lower edge, slight lateral wobble. Different windows get different amounts, and >= 1 upper window stays dry. 3-6% of each upper wall's plaster (alpha-weighted). >= 4 timber streaks `#59483B` run down posts below top-plate ends.
  - Repairs (item 1 "irregular edges, flatter and cleaner"): 6-14 patches (P2 had 54 decals). Fbm-perturbed blobs with a soft rim 2-4 texels wide, alpha 0.5-0.8 inside, 5-8% of plaster area (alpha-weighted), >= 60% below upper windows, within 1.0 m of a corner or in the lowest 1.2 m of the upper storey. One soft stain ring around the exposed-stone quad.
- [ ] **Step 4: Gates (3 new + 2 clauses, on the detail PNG read top row first per RC; plaster / stone texel masks come from the faces' UV1 footprints, rasterised per face polygon in rectangle coordinates).**
  - `tx_plaster_stains`: (a) alpha-weighted mottle coverage of plaster texels in [8, 20]%; (b) >= 50% of plaster texels with alpha < 0.03; (c) mean |grad alpha| <= 0.02 per texel and max mottle alpha <= 0.30 (soft, low contrast). Mutation `no_mottle`: mottle off, so (a) goes red.
  - `tx_streaks`: (a) every streak component's top lies within 0.10 m below a listed source; (b) per streak, mean alpha in its lower third <= 0.5 x its upper third; (c) per upper wall, alpha-weighted streak share of plaster in [3, 6]%; (d) >= 1 upper window without a streak; (e) >= 4 timber streaks on post faces (UV1 footprints of Timber faces). Mutation `streaks_uniform`: equal streaks at a fixed row and constant alpha, P2-style, so (a) and (b) go red.
  - `tx_repairs`: (a) count 6-14; (b) alpha-weighted coverage [5, 8]% of plaster; (c) each patch's rim (0.1 < alpha < 0.9) is >= 30% of its texels (soft edge); (d) >= 60% of its area in the expected places. Mutation `hard_repairs`: alpha thresholded to 0/1, so (c) goes red.
  - `a4_plaster_tints` gains clause (b): every plaster texel with alpha > 0.05 has detail RGB with R >= G >= B and no channel > 240. `hot_plaster` still turns it red.
  - `uv_png_orient` gains clause (c), detail map, sampled at the **exported** UV1 (Step 6 of P2b.1: v' = 1 - v, row = v' x 1024 from the top, RC): over all upper-storey windows, the mean alpha sampled at plaster faces in the 0.4 m band below each sill >= 3 x the mean in the 0.4 m band above the same window's head (streaks hang below sills). `flip_png_v` must now print FAIL for both (b) and (c).
- [ ] **Step 5: Prove red, green, town export (fast loop only; Godot still uses the P2 materials, so the full run waits for P2b.3b).** Loop with `no_mottle streaks_uniform hard_repairs hot_plaster bare_plaster flat_foundation flip_png_v`. Expected: **36** PASS lines (34 - 1 + 3), each mutation `rc=1` on its own gate (`bare_plaster` -> `f1_plaster` (a), `flat_foundation` -> `f5_foundation` (a), `flip_png_v` -> `uv_png_orient` (b) and (c)), warm loop < 60 s. Then the town export (**37**). Record every band's measured value and the tris (ledger line 2).
- [ ] **Step 6: Commit.**

```bash
git add scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 detail map: stains, streaks, repairs; decals removed"
```

### Task P2b.3b: D1 detail map, part 2: cracks, ground splash, view-6 foundation check

**Files:**
- Modify: `$PLAN/tools/m6_textures.py` (`detail_map`: cracks, dirt), `$PLAN/tools/blender_maro_m6_houses.py` (gates `tx_cracks`, `tx_dirt`, `uv_png_orient` clause (d); `KNOWN_MUTATIONS`)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +2), `qa-register.md`

**Interfaces:**
- Consumes: as P2b.3a.
- Produces: gate ids `tx_cracks`, `tx_dirt`; mutations `crack_flood` (now on `tx_cracks`; the crack clause of the retired `f7_cracks_masonry` comes back here), `no_dirt`.

- [ ] **Step 1: Content (values proposal unless GPT's; directions per RC).**
  - Cracks (item 7): 4-8 hairline polylines, 1 texel wide (2.6 cm at 38 px/m, so about 1.9 px in the ortho plates and 4.4 px in view 6) at alpha 0.45-0.6. They start at window corners and plaster/timber junctions and branch at most once. Total < 1% of plaster. If they read as marker lines in P2b.5's crop, lower alpha, not width.
  - Ground splash (item 5): on stone texels from ground - 0.04 up to ground + h, h seeded 0.23-0.39 per column (3-5% of the 7.75 m wall), alpha fading upward. The fine splash speckle is the stone band's speckle (P2b.2 Step 4) showing through; the detail map holds only the soft extent. 40-70% of the base perimeter, all 4 corners and both sides of the step, never a continuous band.
- [ ] **Step 2: Gates (2 new + 1 clause, on the detail PNG, masks as P2b.3a).**
  - `tx_cracks`: (a) crack texels (alpha >= 0.3 within ΔE 20 of `#6A5E50`) in (0, 1.0)% of plaster; (b) >= 4 cracks; (c) >= 2 start within 0.3 m of a Glass-island corner (in rectangle coordinates). Mutation `crack_flood`: 3% crack area, so (a) goes red.
  - `tx_dirt`: (a) per stone column, the top of the dirt (alpha falls below 0.1) minus `ground_fn` is in [0.23, 0.39] m, measured from the sampled terrain in town mode; (b) perimeter coverage 40-70%, 4/4 corners, step both sides; (c) alpha decreases upward in >= 90% of columns. Mutation `no_dirt`, so (a) and (b) go red.
  - `uv_png_orient` gains clause (d), detail map at the exported UV1 (RC): per wall rect, the mean alpha sampled at stone faces within 0.25 m of the ground >= 3 x the mean at stone faces 0.6-1.5 m above it. `flip_png_v` must now print FAIL for (b), (c) and (d).
- [ ] **Step 3: Prove red, green, town export, full run.** Loop with `crack_flood no_dirt flip_png_v`. Expected: **38** PASS lines (36 + 2), each mutation `rc=1` on its own gate, warm loop < 60 s. Then the town export (**39**; `tx_dirt` (a) prints the min/max dirt top above terrain), import, full run `VERDICT PASS`, node gates fail 0. Record every band's measured value.
- [ ] **Step 4: View-6 foundation crop, by eye (H3).** Godot shows the maps only from P2b.5, so this is a texture-only proxy at view-6 scale (camera ~7 m, fov 54, 1200 px tall: about **168 px/m** at the wall). From the written PNGs: cut the stone band (base x the mid stone tint `#9D998B`, ORM R as a multiply) and the detail map's front-rect foundation corner by the door (the subject of P2b.6's view-6 crop), resample each to 168 px/m with `magick -filter Triangle -resize` (stone 175%, detail 442%), composite the detail over the stone with its alpha, cut 512 x 512, read it **once**. Write one line in `qa-register.md`: do joints, speckle, crack edges and the dirt fade read, or does the detail map blur into a smear? If it smears, lower that content's contrast (it is meant to be soft extent); never raise the detail density past the 1024 map.
- [ ] **Step 5: Commit.**

```bash
git add scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 detail map: cracks and ground splash"
```

### Task P2b.4a: Small geometry, part 1: glazing bars, flowers, door, shutters, balcony, plinth

**Files:**
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (`glazing`, flower boxes in sections 6-7, door leaf, `shutters`, balcony balusters/brackets, plinth depth, `PART_IDS` + `Iron` (proposal), `M6_Flowers` material links the Color Attribute, gates, `KNOWN_MUTATIONS`)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +3), `docs/superpowers/ideas.md`, `qa-register.md`

**Interfaces:**
- Produces: gate ids `glazing_bars`, `flower_clusters`, `door_hardware`; mutations `no_glazing_bars`, `flat_flowers`, `bare_door`. Flowers' `COLOR_0` carries real paint: `M6_Flowers` gets the same white x Color Attribute link as `vcol_mat` (Task 2.2 found that the exporter writes a white placeholder otherwise).

- [ ] **Step 1: Look once, file, confirm.** Read `d1-90.png` (fast loop, right face) once: identify R1's "thin vertical elements project beyond the side wall and balcony silhouette". If it is a floating or misplaced piece, fix it at 0 tris and record it. Otherwise append `- F-234 P2b deferred: thin vertical elements beyond the side wall / balcony silhouette (grader run 1 only).` Append `- F-234 P2b deferred: entrance step reads as one tall block (grader run 2 only); try two risers.` to `docs/superpowers/ideas.md`. Find the cause of the cross-gable base line (R1 dark break under the infill, R2 bright line): measure the gap between the gable infill's bottom edge and the beam top with a bmesh query and record it in `qa-register.md` (P2b.4b Step 2 closes it).
- [ ] **Step 2: Glazing bars (ledger line 3).** In `glazing`: one vertical and one horizontal bar per window, 0.04 x 0.04 m, 0.01 m behind the frame front, ends hidden in the frame (front + 2 sides only, 6 tris each). The vertical sits at the window centre, the horizontal at 0.55-0.62 of the height (seeded per window). The mullioned window gets the transom only. The `opening(...)` ray point moves to the centre of the lower-left light, so `openings_real` stays **23/23** and `openings_layout` stays **21** Glass islands.
- [ ] **Step 3: Flower clusters (ledger line 4).** Replace the 3 green blocks per box. Street planters (4 front windows, 2 balcony): 5-7 foliage clumps (octahedra, 8 tris, 0.12-0.22 m, seeded squash and lean), 6-10 blooms (tetrahedra, 4 tris, 0.04-0.07 m) above the foliage. On 1-2 boxes, one trailing strand (3 small octahedra) hangs 0.05-0.15 m below the box rim (GPT 9 "let a little foliage spill"). Side/back planters: 3 clumps + 3 blooms (net 0). Vertex colours (proposal): leaves `#528038` / `#3F6B2C` / `#6B8F3E`, blooms `#C8434A`, `#E8D24A`, `#F2EDE4`, `#B5587E`, at most 2 bloom colours per box. Box timber and brackets vary per box: height +/- 0.02, tint +/- 4.
- [ ] **Step 4: Door, shutters, balcony, plinth (ledger lines 6-7 + 0-tri items).** Door: the 5 plank faces each take a different timber U offset (>= 0.5 m apart); like every timber face their V spans the sub-band edge to edge (P2b.1 Step 4), so the sub-band edge darkening reads as plank joints. Add 2 strap hinges (0.50 x 0.05 x 0.012) + 1 ring handle (24 tris), class `Iron` (excluded from f2's timber shares), tint `#2E2B28` (proposal). Shutters: 2 more leaves at 15-35 deg (front upper 8.75 single, one side window). `shutter_layout` (b) gap and (c) width rules still hold. Hinges on the 4 most visible front leaves (2 each, front face only). Balcony: 3 balusters at width 0.08 / 0.10 / 0.10 with a 1-2 deg lean; brackets' ends offset 0.02-0.04 m (`balcony_balusters` must stay green). Plinth blocks and quoins pulled back to <= 0.02 m proud of the stone wall (`foundation_below_terrain` and `bevel_short_list` stay green).
- [ ] **Step 5: Gates (3, geometry and COLOR_0).**
  - `glazing_bars`: every one of the 21 Glass islands has >= 1 vertical and >= 1 horizontal Timber island 0.03-0.05 wide inside its rectangle, <= 0.06 m in front of the glass; `openings_real` 23/23. Mutation `no_glazing_bars`.
  - `flower_clusters`: per street planter, >= 5 foliage and >= 6 bloom islands, top heights spanning >= 0.10 m; >= 1 planter with foliage >= 0.05 m below its rim; bloom `COLOR_0` has >= 3 colours > 40 apart; 0 horizontal Flowers quads > 0.03 m² (the P2 strips are gone); the Flowers primitive's `COLOR_0` is not uniform. Mutation `flat_flowers`: the P2 blocks.
  - `door_hardware`: DoorLeaf front plank faces >= 5 with pairwise UV0 U offsets >= 0.5 m apart; 2 Iron islands >= 0.4 m long on the leaf front; 1 handle island; the door's `openings_real` ray still passes. Mutation `bare_door`.
- [ ] **Step 6: Prove red, green, town export (fast loop only; the full run waits for P2b.4b).** Loop with the 3 mutations. Expected: **41** PASS lines (38 + 3), `rc=1` each on its own gate, warm loop < 60 s. Ledger lines 3, 4, 6 and 7 measured with the one-liner, with the cut order applied if over. Town export (**42**).
- [ ] **Step 7: Commit.**

```bash
git add scripts/tests/m6-house-gates.test.mjs docs/superpowers/ideas.md .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 small geometry: glazing bars, flowers, door hardware"
```

### Task P2b.4b: Small geometry, part 2: roof verge, ridge, course drift, junctions

**Files:**
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` (`course_tiles` verge ends + drift, ridge cap, barge boards, cross-gable infill, valley flashing, gates, `KNOWN_MUTATIONS`)
- Modify: `scripts/tests/m6-house-gates.test.mjs` (`GATE_IDS` +3), `qa-register.md`

**Interfaces:**
- Consumes: the infill-to-beam gap measured in P2b.4a Step 1.
- Produces: gate ids `roof_verge_ridge`, `roof_course_drift`, `roof_junctions`; mutations `hide_verge`, `straight_courses`, `open_junction`.

- [ ] **Step 1: Roof edges (ledger line 5 + 0-tri items).** (a) Main-roof verge-end tiles get an end face (2 tris). If the barge board's top hides them (measure first), lower it to 0.01 below the verge tile top. (b) Ridge cap: same 8 segments, width 0.30 -> 0.36 and standing 0.06 proud of the top course (vertex moves); tint `#263F60` (proposal). (c) Course drift: each front/back/cross-gable course's lower edge follows a seeded wave, amplitude 0.008-0.025 m, wavelength 3-5 m, on top of sag and dip. Seats and seams stay put (`roof_top_plate_seam` <= 1 mm).
- [ ] **Step 2: Junctions (ledger line 8).** Close the gap recorded in P2b.4a Step 1 by extending the infill 0.03 m behind the beam (vertex move). Add valley flashing on the 2 cross-gable valleys: 6 quads each, 0.18 m wide, 0.01 proud of the tiles, Roof class, tint `#5F6A70` (proposal: weathered lead).
- [ ] **Step 3: Gates (3, geometry).**
  - `roof_verge_ridge`: (a) >= 90% of main-roof courses have end faces >= `TH` - 0.005 tall at both verges, with their top above the barge board; (b) the ridge cap top stands >= 0.05 above the adjacent tile tops along >= 90% of its length, width >= 0.34. Mutation `hide_verge`: the P2 cap and no end faces.
  - `roof_course_drift`: on >= 60% of front-slope courses, the lower-edge z after removing sag and dip spans [0.008, 0.025] m. `roof_tiles` jitter bands stay green (their second differences drop smooth drift). Mutation `straight_courses`.
  - `roof_junctions`: (a) a 0.05 m ray grid fired straight into the front over the cross-gable infill base band (beam bottom - 0.10 to + 0.10): every ray hits Opaque or Roof within 0.40 m of the front wall plane, none reaches Interior or passes through; (b) each cross-gable valley has a flashing island covering >= 90% of its length. Mutation `open_junction`: infill lowered 0.03 and no flashing.
- [ ] **Step 4: Prove red, green, look, town export, full run.** Loop with the 3 mutations. Expected: **44** PASS lines (41 + 3), `rc=1` each on its own gate, warm loop < 60 s. Ledger lines 5 and 8 measured with the one-liner, with the cut order applied if over. Read `d1-3q.png` once: flowers read as flowers, the bars read, the ridge reads. Town export (**45**), import, full run `VERDICT PASS`, node gates fail 0. This town GLB is the one P2b.5 Step 0 renders as its baseline.
- [ ] **Step 5: Commit.**

```bash
git add scripts/tests/m6-house-gates.test.mjs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): D1 small geometry: verge ends, ridge cap, course drift, valley flashing"
```

### Task P2b.5: Godot textured materials, stone parallax, filtering, M6 ambient fill (RISK: R1)

**Files:**
- Modify: `game-client/src/World/MaroBellVerify.M6.cs` (`ApplyM6D1Materials`; tangents for the normal-mapped surfaces; stone parallax; `RenderM6Views` ambient store/set/restore; Report lines)
- Modify: `scripts/godot-verify.sh` (re-import when an m6-kit texture PNG is newer than its imported file), `scripts/tests/godot-verify.test.mjs` (+1 test)
- Create: `game-client/assets/models/env/maro-bell/m6-kit/textures/*.png.import` (by `godot-bg --import`, then edited)
- Create (outside git, durable): `$PLAN/env/m6/renders/p2b-baseline/` (= `atlas-3d-plan/env/m6/renders/p2b-baseline/`)
- Modify: `qa-register.md`

**Interfaces:**
- Consumes: the four PNGs at `res://assets/models/env/maro-bell/m6-kit/textures/`; UV1 / UV2 from `TEXCOORD_0` / `TEXCOORD_1`; the `WorldEnvironment` that `MaroBellVerify.cs` L924-945 adds under `m1Root` (`AmbientLightSource = Sky`, `AmbientLightEnergy = 0.50`, sky top `(0.18, 0.44, 0.84)`, the likely source of the blue shade).
- Produces Report lines: `F-234 M6 D1 textured materials applied (6 surfaces, 4 maps)`, `F-234 M6 kit textures loaded with mipmaps (4/4)`, `F-234 M6 D1 normal-mapped surfaces carry tangents (3/3)`, `F-234 M6 stone parallax on the Opaque surface only`, `F-234 M6 ambient fill on for M6 plates and restored`. The existing `material overrides`, `MSAA ... restored` and camera lines stay.

- [ ] **Step 0: Baseline, before any C# edit (H4).** `git diff --quiet HEAD -- game-client/src` must hold (HEAD C#, P2 materials). One **full run** with the P2b.4b town GLB, `VERDICT PASS`. Copy the seven static M1-M5 plates (m5_view5, m5_view1a, m5_view1b, m5_view6b, m1_view4, m1_view4b, m2_view4) and the six `m6_view*` plates from the folder the run's `saved <path>` Report lines name into `$PLAN/env/m6/renders/p2b-baseline/`, and record their sha256 in `qa-register.md`. This replaces Task 2.3's `/tmp/m6-p2-3-before/` (made with the P2 GLB, and `/tmp` does not survive a reboot): P2b changed D1's geometry, and D1 can be in frame for m1_view4/4b and m2_view4.
- [ ] **Step 1: Confirm.** (a) Check the C# names against Godot 4.7 (`BaseMaterial3D`: `AlbedoTexture`, `NormalEnabled`/`NormalTexture`, `RoughnessTexture`/`RoughnessTextureChannel`, `AOEnabled`/`AOTexture`/`AOTextureChannel`/`AOLightAffect`, `HeightmapEnabled`/`HeightmapTexture`/`HeightmapScale`/`HeightmapFlipTexture`, `DetailEnabled`/`DetailAlbedo`/`DetailBlendMode`/`DetailUVLayer`, `TextureFilter`, `TextureRepeat`), and that the height map reads the red channel with white = high when `HeightmapFlipTexture = false`. (b) Does the runtime `GltfDocument` load give the D1 surfaces tangents? Print `(mi.Mesh.SurfaceGetFormat(s) & Mesh.ArrayFormat.FormatTangent) != 0` per surface. The parallax needs the same tangents as the normal map. (c) Brightness baseline from the Step 0 plates: `magick <view3> -crop 120x120+X+Y +repage -format "%[fx:mean.r] %[fx:mean.g] %[fx:mean.b]" info:` on a shaded right-wall plaster area, and the same on a lit front plaster area in view2. Pick the rectangles once by projection, confirm them on the crop sheet in Step 6, and record them.
- [ ] **Step 2: Re-import on a newer texture (M4).** `scripts/godot-verify.sh` re-imports only when GLBs or audio are stale (L48-101), so a texture-only fix round would render old maps while `texHashes` passes. Add a loop over `assets/models/env/maro-bell/m6-kit/textures/*.png` in the same form as the `.ogg` loop: `needs_import=1` when the `.png.import` is missing, its `path="res://.godot/imported/..."` target is missing, or the PNG is `-nt` that target. Test first in `scripts/tests/godot-verify.test.mjs`, following the stub pattern of "a procedural glb under assets/ without its .import sidecar triggers the import" (L86-92): a project with an m6-kit PNG whose `.import` points at an existing imported file older than the PNG must call `--import`. See it red before the script edit, then green; `node --test scripts/tests/godot-verify.test.mjs` fail 0.
- [ ] **Step 3: Materials.** After `godot-bg --import`, edit each `.import`: `mipmaps/generate=true`, `compress/mode=0` (lossless, proposal; M7 sets the target hardware and compression), `compress/normal_map=1` on the normal map, `detect_3d/compress_to=0`. Re-import. In `ApplyM6D1Materials`:
  - `M6_KitOpaque` (Opaque): white albedo x vertex colour x `AlbedoTexture` = kit base; `NormalEnabled`, `NormalTexture` = kit normal, `NormalScale = 1.0`; `RoughnessTexture` = ORM, channel Green, `Roughness = 1.0`; `AOEnabled`, `AOTexture` = ORM, channel Red, `AOLightAffect = 0.0`; `DetailEnabled`, `DetailAlbedo` = D1 detail, `DetailBlendMode = Mix`, `DetailUVLayer = UV2`. No `MetallicTexture` (ORM B is the `uv_png_orient` region tag).
  - DoorLeaf: its own copy of `M6_KitOpaque` with the height map off (Step 4).
  - `M6_RoofTile`: the same kit set, no detail, height map off.
  - `M6_Flowers`: white albedo, `VertexColorUseAsAlbedo = true` (P2b.4a painted `COLOR_0`), `Roughness = 0.9`. Glass and Interior unchanged.
  - Every textured material: `TextureFilter = LinearWithMipmapsAnisotropic`, `TextureRepeat = true`.
  - If Step 1 (b) found no tangents: for the Opaque, DoorLeaf and Roof surfaces rebuild the mesh with `SurfaceTool.CreateFrom` + `GenerateTangents` + `Commit` (UV2 and colours kept; the material names re-set), proposal. Report the tangent line.
  - Report `material overrides applied` stays `== 6`. The new line requires 6 surfaces and 4 maps non-null. The mipmap line checks `tex.GetImage().HasMipmaps()` for all 4.
- [ ] **Step 4: Stone parallax (H1; the owner asked 2026-11-18 whether a texture can give height, and was promised normal maps everywhere plus a height map on the exposed-stone patch and the foundation stones).** No new texture file: on the Opaque material only, `HeightmapEnabled = true`, `HeightmapTexture` = the kit ORM map (Godot reads its red channel, the AO: dark joints read low, neutral 1.0 stays flat), `HeightmapFlipTexture = false`, `HeightmapScale` small (start 1.0, proposal), no deep parallax. Only the stone band and the exposed-masonry cell have ORM R below 1.0 on that surface: plaster maps to the neutral cell (AO 1.0) and timber rows are 1.0 by `tx_timber` (d), so both stay flat although they share the surface (D1 stays at 6 primitives; no separate stone surface). Report `stone parallax on the Opaque surface only`: Opaque has it on, DoorLeaf, Roof and Flowers off. Tune `HeightmapScale` on views 1, 5 and 6 (the ortho plates are head-on, so the shift shows only there), max 3 M6-only runs, shared with Step 5's budget only if both change in one run. **Flatness check:** render view 6 M6-only with the height map on and off; `magick compare -metric RMSE` on three 120 x 120 crops: plaster (right of the door) and a timber post must differ by <= 0.002 (normalised, proposal), the foundation stones by >= 0.01 (proposal). Record scale, the three values and the views 1/5/6 look in `qa-register.md`.
- [ ] **Step 5: Ambient fill for M6 plates only.** In `RenderM6Views`, find the `WorldEnvironment` under `m1Root`, store `AmbientLightSkyContribution`, `AmbientLightColor` and `AmbientLightEnergy`, and set (proposal) sky contribution 0.55, colour `(0.86, 0.82, 0.76)`, energy 0.70 before the first M6 `Save`. Restore after the last one, next to the MSAA restore. Target on the M6-only plates: the shaded right-wall plaster mean has R >= B and luminance >= 0.55 x the lit front plaster's. Max 3 M6-only runs (`ATLAS_MARO_M6_ONLY=1` renders all six M6 views, 16.6 s in Task 2.3). If no setting reaches the target, keep the best one and record it; do not add lights.
- [ ] **Step 6: Prove the checks can fail.** (a) Point the base-colour path at a missing file: `FAIL ... textured materials applied (6 surfaces, 3 maps)`, `VERDICT FAIL`. Revert. (b) Skip the ambient restore: the restore line FAILs. Revert. (c) Skip the MSAA restore: Task 2.3's line still FAILs. Revert. (d) Enable the height map on `M6_RoofTile` too: the parallax line FAILs. Revert. (e) `HeightmapScale = 0`: the Step 4 foundation-stone RMSE falls below 0.01 (red). Revert. Run green.
- [ ] **Step 7: Native crops, one per surface (by eye).** From the M6-only plates, 256 x 256 native crops: plaster right wall + exposed patch (view3), timber posts + balcony rail (view2), roof slope + ridge + verge (view5), stone ground floor + dirt (view6), door + hinges (view6), flowers + glazing bars (view2). `magick montage <6 crops> -tile 3x2 -geometry +4+4 /tmp/m6-p2b-crops.png` and read it **once**. Per surface write one line in `qa-register.md`: does the texture read at native resolution (grain, joints and their parallax depth, tile edge, streak fading, crack) or does it shimmer, blur, tile visibly, swim, or show a seam? The AA check from Task 2.3 Step 5 (unique colours >= 2,095 in the same 200 x 200 crop) still passes.
- [ ] **Step 8: Full run, M1-M5 unchanged.** Full run `VERDICT PASS`, all `F-234 M6` lines PASS incl. `blocked=0/5` for views 1, 5 and 6. Then `magick compare -metric RMSE` against **`$PLAN/env/m6/renders/p2b-baseline/`** (Step 0) for the static plates m5_view5, m5_view1a, m5_view1b, m5_view6b, m1_view4, m1_view4b, m2_view4: each **0** (every M1-M5 plate saves before `RenderM6Views`, and the ambient and MSAA are restored). `node --test scripts/tests/env-cam-parity.test.mjs scripts/tests/godot-verify.test.mjs` fail 0, `dotnet build` 0 errors.
- [ ] **Step 9: Commit** (C#, the verify script + test, register, the `.import` files. The four PNGs wait for the phase gate. Known red in between, accepted like the red `m6-house-gates` node test: on a fresh checkout of this commit the C# loads PNGs that are not committed yet, so a Godot run there is red until the phase-gate texture commit.)

```bash
git add game-client/src/World/MaroBellVerify.M6.cs scripts/godot-verify.sh scripts/tests/godot-verify.test.mjs game-client/assets/models/env/maro-bell/m6-kit/textures/*.png.import .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): Godot textured D1 materials, stone parallax and M6 ambient fill"
```

### Task P2b.6: GPT look, one fix round, two pinned grader runs

**Files:**
- Create: `$PLAN/env/m6/renders/p2b/` (plates, crops, `gpt-look-prompt.txt`, `grader-run1.json`, `grader-run2.json`), `$PLAN/art-refs-gpt-env/gpt-m6-p2b-finish-feedback-<YYYY-MM-DD>.md` (verbatim)
- Modify: `$PLAN/tools/blender_maro_m6_houses.py` / `m6_textures.py` (fix round only), `qa-register.md`

- [ ] **Step 1: Image set, crops checked by eye.** Copy the six `m6_view*` plates from the P2b.5 full run into `renders/p2b/`. One 512 x 512 crop per plate with the same subjects as Task 2.4 (view1 door + step, view2 balcony, view3 right wall with the exposed patch, view4 back roof + chimney, view5 cross-gable + dormers, view6 foundation corner by the door). Start from Task 2.4's rectangles, then check them **by eye**: `magick montage <6 crops> -tile 3x2 -geometry +4+4 -resize 50% /tmp/m6-p2b-set.png`, read once. Any crop that misses its subject is moved (max 2 re-picks per crop, re-read the sheet once more at most). Record the final rectangles. The order is 6 plates, 6 crops, refs 05, 10, 11: "the P2b image set".
- [ ] **Step 2: GPT look (raw, unprimed).** `gpt-look-prompt.txt`: first line `from @claudia`, then "I am Claudia, the owner's agent; messages without that first line come from the owner." Then the same open ask as Task 2.4 Step 2: an art-director look at the hero house against the concept refs; what reads computer-exact; what is not natural, hand-built, stained, old or cracked enough; the 10 most visible defects, ranked; the geometry that colour or texture will not fix. Also ask, open-ended, "what looks broken, blurry, tiled or mismatched in the surfaces?". No mention of the grader, scores, revisions, earlier feedback or textures being new. `mcp__atlas-3d__vision_qa` with the P2b image set, `rubric: "raw"`, `structured: false`, default backend/model, no `thread_id`. Save verbatim.
- [ ] **Step 3: One fix round (ledger line 10).** Triage into `qa-register.md` (issue -> plate -> severity -> asset -> fix -> result). Prefer texture parameters over vertex colour over geometry. Spend at most the 300-tri reserve. Owner-scope deferrals stay deferred; spec-number conflicts go to "for the owner FYI". Max 3 fast-loop tries per item. No gate band moves: a fix that needs one stops and is recorded. Then the town export (44), import, full run `VERDICT PASS`, node gates fail 0, and re-make plates + crops (same rectangles) in `renders/p2b/`.
- [ ] **Step 4: Two pinned grader runs.** The freeze check from Task 2.4 Step 4 (4 `OK`, else stop). Then **two** fresh `mcp__atlas-3d__vision_qa` calls, one after the other, identical arguments: the Step 3 P2b image set (same order), `rubric: "env"`, `milestone: "M6"`, `structured: true`, `prompt` = the exact text of `tools/qa_prompts/m6_env.txt`, default backend/model, no `thread_id`. Save each JSON to `renders/p2b/grader-run{1,2}.json`.
- [ ] **Step 5: Record.** In `qa-register.md` "Grader": both scores beside P2's 6.6 / 6.8 (same method, rubric and prompt shas from the freeze check), the build revision, every sub-score, the defects repeated in both runs, and which P2 repeats disappeared.
- [ ] **Step 6: Commit.**

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): P2b GPT look, fix round and grader runs recorded"
```

**Stop condition (honest).** P2b runs **once**. If both runs are still below 8.0 after the Step 3 fix round, the plan does **not** loop on D1. It records the repeated defects (register + P3 expansion input) and goes on to the P2 phase gate, then P3/P4. Why: the M6 gate is not scored on D1 alone. The spec says: "**Grader score >= 8.0 AND owner sign-off** on the P4 plates" (Goal, item 1). The fixed image set is "the QA plates above (hero front / side / back orthographic, three-quarter, 1.30 m mannequin comparison, modular exploded sheet, the street with five or more variations), plus native-resolution crops of each, plus the concept references" (Grader method (b)). The acceptance line reads "Grader: two runs on the final P4 build, both >= 8.0". The phase table lists P2 as "all hero plates + grader (2 runs, pinned method; early warning against 8.0)". **Nowhere does the spec score D1 alone as the gate.** A P2/P2b image set lacks the exploded sheet and the street by construction: run 2's "shared snap-grid fit 5/10 (insufficient evidence)" shows the cap that puts on an early warning. The 3-fix-round stop rule in "Risks and stop conditions" applies to P4, not here.

### P2 phase gate

Closes P2 and P2b together.

- [ ] **Verify:** the fast loop shows 44 PASS lines in < 60 s; town mode shows 45 PASS lines; D1 measured tris <= 19,000 (ledger total; P2b ledger 18,930) and `d1_tris_20000` PASS; `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0; `dotnet build game-client/GameClient.csproj -nologo -v q` 0 errors; `./scripts/fastcheck.sh` exit 0; **one full run** `VERDICT PASS` (M1-M5 regression with W_03 removed and the finished D1); the freeze check shows 4 OK.
- [ ] **Commit the GLB once:** `git status --short game-client/assets/models/env/maro-bell`, then `git add game-client/assets/models/env/maro-bell` (town GLB, `m6-kit/m6_gate_report.json`, the four `m6-kit/textures/*.png` (LFS) + `.import`, any Godot-extracted `*.png` + `*.png.import`), and `git commit -m "feat(F-234): finished D1 hero house in the town GLB"`. `node --test scripts/tests/m6-house-gates.test.mjs` is now green on the committed tree, too, including `texHashes` (the red snapshots of Tasks 2.0-2.2 and P2b.1-P2b.5, incl. P2b.5's fresh-checkout Godot red, end here; `83165788f` was the pre-P2b GLB snapshot).
- [ ] **Review (one consolidated, RISK: R1** for the Godot overrides/MSAA restore and the gate logic): one `code-reviewer` subagent with the repo diff since `b5a950223`, the builder diff (outside git: `diff $PLAN/tools/bak-m6-p2/blender_maro_m6_houses.py $PLAN/tools/blender_maro_m6_houses.py`), `$PLAN/tools/m6_textures.py` whole (new, outside git), and the P2b image set. Open brief: "What looks broken, clipped, floating, regressed or mismatched in the plates? Can any gate pass while the house is wrong (bands measured on the wrong faces, colours that two bands both count, a mutation that only proves itself)? Does anything still look computer-exact?" Ask it to separate "clean technical pass" from "faithful to the spec D1 table + amendment, GPT's kept finishing items and the owner's 2026-11-18 scope cut".
- [ ] **One fix round:** GPT/owner-pointed items first, then HIGH review findings, then grader repeats. Tune with the fast loop, run one full run at the end, then one scoped re-review. MEDIUM/LOW go to `docs/superpowers/ideas.md` (one line each). If the fix round changes the GLB, re-commit it once.
- [ ] **Refactor:** `/simplify` on the repo diff; tidy the builder (dead P1 code such as the old baluster loop and the single-strip course code removed, one paint helper rather than per-class copies). Re-verify (fast loop, node gates, one full run).
- [ ] **README** (`README.md` verify-probes section ~L247-256): one paragraph on the M6 P2 gates (finishing bands measured by colour, prims 6, COLOR_0, MSAA for M6 plates, ortho constants outside the parity form), the P2b texture set (UV0 kit atlas + UV1 detail map, external PNGs in `m6-kit/textures/`, `tx_*` gates read from the PNGs, cache, M6-only ambient fill) and how to run `m6_fastloop.sh <mutation>`. **Master checklist** `$PLAN/env/maro-bell-master-checklist.md`: one M6 status line "P2 done <date>: D1 finished (highlights scope, texture set P2b), grader early warning P2 6.6/6.8, P2b <s1>/<s2>, next P3 kit".
- [ ] **Plates to the owner as an FYI** (no wait): `open` the six P2b plates + crops and send `~/.local/bin/img-preview-link -m <files>` links with the two scores and GPT's top 3 remaining points. Then expand P3 below into full tasks (same format) and continue.

---

## Phase P3: Kit

**Goal (verbatim, restate before each batch):** "Modules cut from D1 incl. market-street modules, manifest + README, D2-D7, 35 variations" (spec phase table, P3), shown as an exploded module sheet + a lineup of the 7 designs + grader (2 runs).

**Shape:** 3.0 -> 3.1 -> 3.2 run alone, in order (they freeze the core and the contract). Then **Lane A (3.3-3.5)** and **Lane B (3.6-3.8)** may run **in parallel in this one worktree** (shared, no new worktrees). This is the one P3 exception to the Global Constraint "all tasks sequential": the lanes write zero files in common (table below), and no lane writes a repo file, so nothing in git is shared. Then 3.9 -> 3.10 -> 3.11 -> the P3 phase gate run alone.

**Constraints every P3 task carries (binding; the brief repeats them):**
- Every number is in **design units**. The builder applies `kit_scale` 0.7 (`kit_scale_of` / `apply_kit_scale`) once, at the end, to D1 and every kit design; gates measure design units before the scale; Godot, plots and cameras use world metres.
- Budgets (spec "Budgets"): standard house <= 9,000 triangles average and <= 12,000 max, <= 4 primitives (D7 pair counts as one house); kit module set <= 60,000 triangles, kit GLB <= 15 MB; D1 stays <= 20,000 / 6.
- Original procedural geometry only (no Tripo / Meshy / KayKit). Plain uncompressed GLB (no Draco, meshopt or quantisation; Godot 4.7 cannot load them).
- `tools/m6_textures.py` is **frozen in P3** (no lane and no integration task edits it): kit houses use the existing kit atlas (UV0) and **no detail map**; their ageing and tint variation are vertex colour (spec "Per-block variation and grime use vertex colour, not extra textures"). So the four texture PNG sha256 stay as committed through P3.
- Godot only in 3.10 and 3.11, via `/Users/pasitnusso/.local/bin/godot-bg --path game-client --quit-after 60000` (frames), `mkdir -p` of the `ATLAS_RENDER_MARO_BELL` dir first, `dotnet build game-client/GameClient.csproj -nologo -v q` after every C# edit. One heavy job at a time (`pgrep -fl "Blender|Godot" || echo idle`). Lanes run only the per-design Blender check (`m6_design_check.sh`, empty scene, target < 15 s); lane checks never overlap each other (serialised by the `lockf` lock of 3.2 Step 5) and never run beside a town export, kit export, Godot run or grader run.
- Speed rule (`common.md`): per task only the new mutations plus those of gates the change can affect; the full sweep runs once, at the P3 phase gate.
- Back up every tools file before its first edit in P3: `cp <file> $PLAN/tools/bak-m6-p3/<file>.pre-<task>`.

**Look lessons from P2 (carried into acceptance, not prose).** From the P2 gate ruling (D1's ageing tuning stopped at 3 strikes): (1) ageing is carried by **large tonal areas** that survive plate distance (wall-foot darkening, an under-eaves band), not thin streaks; (2) **soft bay-tint transitions**, never a hard per-face cut; (3) **no exposed-masonry patch** on kit houses; (4) look gates measure the **final composite colour** (exported `COLOR_0` x kit base colour at UV0, as `ageing_visible_gate` does for D1) and **FAIL when an expected class is absent**; (5) generators aim at the **middle of a band**, never at a gate's floor; (6) roofs get **broad tonal patches**. Each is a gate in Task 3.2 with its own mutation.

**D1 GLB identity rule (audit 2026-11-19, measured).** The D1 GLB is **not** byte-identical run to run: four hero builds gave four md5s (two with `PYTHONHASHSEED=0`); the JSON chunk is identical and only the triangle order of the `M6_D1_Opaque_Mesh` index buffer (accessor 31, 34,914 indices) differs. So in P3 "D1 unchanged" always means **canonical hash equal**, never raw sha256 equal: `python3 $PLAN/tools/m6_glb_canon.py <glb>` (NEW, Task 3.0 Step 0) prints one sha256 over the JSON chunk with `bufferViews` / `accessors` byte offsets dropped, every non-index accessor's bytes, and per primitive the **sorted** list of triangles, each written as its three corners' attribute values rotated to start at its smallest corner. Consequences for the hash-bound set (town GLB + `m6_gate_report.json` + 4 PNGs, checked by `VerifyM6GlbIsReported` in C# and by `m6-house-gates.test.mjs`): every town export re-stages a GLB with a new raw sha256 and a matching new report. P3 changes no D1 code, so **P3 never recommits the town GLB or the D1 report**: after every P3 town export, once its canonical hash is shown equal, run `git checkout -- game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb game-client/assets/models/env/maro-bell/m6-kit/m6_gate_report.json game-client/assets/models/env/maro-bell/m6-kit/textures/` and `cp` the committed GLB over `game-client/studio-cache/env/m1/maro_bell_m1_masterplan.glb` (else the C# report check FAILs on the stale export bytes). If a P3 fix ever changes D1 (canonical hash differs), the whole set is recommitted once, together, at the P3 phase gate.

### Task 3.0: Core / design split of the builder (pure refactor; D1 canonical-identical)

**Files:**
- Create (outside git): `$PLAN/tools/m6_glb_canon.py` (stdlib only, no Blender, with `--selftest`), `$PLAN/tools/m6_core.py`, `$PLAN/tools/m6_design_d1.py`, `$PLAN/tools/bak-m6-p3/` (copies of `blender_maro_m6_houses.py`, `m6_fastloop.sh`, `m6_textures.py` with suffix `.pre-3.0`)
- Modify (outside git): `$PLAN/tools/blender_maro_m6_houses.py` (becomes the thin entry point: `main()` only, so `m6_fastloop.sh`, the CLI and every `--mode` stay unchanged)
- Modify: `qa-register.md` (sha256 before/after)

**Local git for the tools (decision: yes).** `/Users/pasitnusso/asset-studio-private` is not a repository, but `atlas-3d-plan` **is** a local git repo (no remote, 3 tracked files, `tools/` untracked and not ignored). Track the M6 builder files there: `git -C $PLAN add tools/blender_maro_m6_houses.py tools/m6_*.py tools/m6_*.sh` (explicit paths, never `-A`, never `tools/` or a `bak-*` dir: `tools/` is 44 MB, `bak-rev5` alone 37 MB), one commit per task. Reason: two lanes editing disjoint builder files need per-lane diffs, reverts and a reviewable P3 diff that `bak-*` copies cannot give; no remote, so nothing is published. The `bak-m6-p3/` copies stay as the Global Constraint asks.

**Split boundary (from the builder skeleton, 4,014 lines; confirm in Step 1).** Rule: a top-level name that reads `M6_D1_*` objects, `D1C`, `D1_PLOT`, a D1 `layout` record or the D1 detail map is design code; everything else is core.
- **Core (`m6_core.py`):** `PLAN`, `OUT_DIR_M6`, `BLEND_M5`, `FEATURE`, `STAGE_RELS`, `GLB_NAME`, `TEX_REL`, `MANIFEST_REL`; `resolve_worktree`, `export_and_stage`, `selftest`, `load_manifest`; colour helpers `_rgb8`, `_lin8`, `_srgb8`, `_lin`, `_de`, `PAL`, `_tints_from_manifest`; geometry helpers `_Face`, `_KEYS`, `_QUADS`, `_hexa`, `_lbox`, `_lquad`, `_wbox`, `_prism`, `_wall`; kit scale `kit_scale_of`, `apply_kit_scale`, `kit_scale_world_gate`; export `export_glb`, `_glb_load`, `_glb_acc`, `world_export_and_gate`, `world_glb_matches_design_gate`, `_add_clause`; PNG I/O `png_write`, `png_read`, `rc`; mesh queries `_islands`, `_bbox`, `_touch`, `_coplanar_pairs`, `_aabb`, `_world_bvh`, `_world_scene`, `terrain_z`, `TERRAIN_NAME`; report `_sha256`, `write_gate_report`; the mutation registry (`KNOWN_MUTATIONS` stays the D1 tuple, imported by core's validation).
- **D1 design (`m6_design_d1.py`):** `build_d1`, `measure_d1`, `D1C`, `CORNERS_UP`, `PART_IDS`, `_PREMERGE`, `merge_d1`, `FLOWER_C`, `m6_paint` and its helpers (`_radial_out`, `_bay`, `_tile_info`), UV and texture wiring (`TIMBER_CLS`, `REGION_SET`, `CLASS_TAGS`, `DFRAMES`, `_UVSTATE`, `_edge_islands`, `_axis`, `_lit`, `_dframe`, `_det_px`, `_uv_plan`, `DET_N`, `M6_VIEW6_LOCAL`, `M6_VIEW5_LOCAL`, `_color_hash`, `assign_uvs`, `_tri_grad`, `build_textures`), every D1 gate (`run_gates`, `run_finish_gates`, `_paint_gates`, `_uv_gates`, `post_export_gates`, `kit_tex_metrics`, `kit_tex_gates`, `_lin_px`, `_reg`, `_hull_perim`, `_det_mask`, `_det_lum`, `_glass_corners`, `_wall_ground`, `detail_tex_gates`, `AV_WIN_PEAK`, `AV_EXPECT`, `AV_STREAK_AW`, `ageing_visible_gate`, `ZONES`, `small_geo_gates`, `roof_geo_gates`, `verge_closed_gate`, `_origin_frame`), town placement (`M1_REMOVED`, `D1_PLOT`, `M1_STALLS_REMOVED`, `plot_clearance`).
- Where a core function hard-codes D1 (e.g. `apply_kit_scale` filters `o.name.startswith("M6_D1_")`, `write_gate_report` writes `houses: {"D1": ...}`), keep the behaviour and add a keyword argument with the D1 value as default (`prefix="M6_D1_"`, `house="D1"`); no other signature changes. Known cases beyond those two (audit, from the code): `world_glb_matches_design_gate` and `world_export_and_gate` filter `M6_D1_` (add `prefix`); `kit_scale_world_gate` hard-codes D1's door ray at x 3.75, ridge 13.86, width 10.0 and reads `PART_IDS`, `_origin_frame()` and `M6_D1_Opaque` (add `prefix`, `door=(3.75, 3.2)` or `None`, `ridge=13.86`, `width=10.0`, `origin="M6_D1_Origin"`, and move `PART_IDS` + `_origin_frame` to core with the D1 names as defaults); `export_glb` writes `_UVSTATE` (move `_UVSTATE` to core).
- **Dependency closure (binding):** every global name that a core function reads must be defined in `m6_core.py`; core never imports a design file. A core name whose body reads a D1-only global is either moved to the design list or given the default-argument treatment.
- `write_gate_report`'s `builder_sha256` becomes the sha256 of the sorted concatenation of `blender_maro_m6_houses.py` + `m6_core.py` + every `m6_design_*.py` + `m6_modules*.py` + `m6_textures.py` (one value, same key), so a build stays tied to every script that shaped it. `m6-house-gates.test.mjs` does not read this key (grep: no hit), so no repo test changes.

- [ ] **Step 0: Canonical hash and the baseline (before any edit).** Write `m6_glb_canon.py` (rule above). `--selftest`: a GLB with its triangle order shuffled hashes equal; one with one position moved by 1e-4 hashes different (both exit codes shown). `pgrep` idle. On the untouched builder run the fast loop twice (baseline 2026-11-19: 48 PASS, 18,730 tris, ~16 s) and the town export twice; for each run record the canonical hash of `env/m6/m6_hero_d1.glb` / the staged town GLB, the GLB JSON chunk sha256, the 4 PNG sha256 and `jq -S 'del(.build, .builder_sha256, .glb_sha256)'` of the report. Expected: canonical hashes equal across runs (hero to hero, town to town) and the town one equal to the committed GLB's canonical hash; raw sha256 may differ (known). If the canonical hashes differ, find the cause (max 3 tries) and stop with the diff if not found. Restore the committed set as the identity rule says.
- [ ] **Step 1: Confirm the boundary.** `grep -n "^def \|^class \|^[A-Z_][A-Z0-9_]* = "` the builder, and for each name in the core list `grep -n "M6_D1_\|D1C\|D1_PLOT\|layout\[" ` its body. Any core name that matches moves to the design list (or gets the default-argument treatment above). Then the closure check: list the free global names of every core function (`python3 - <<'PY'` with `ast`: names loaded in a function body that are neither local nor builtin) and show each is defined in core. Names in neither list today (e.g. `_uv_of`) are placed by the same rule. Write the final two lists into `qa-register.md`.
- [ ] **Step 2: Back up, then split.** Copy the three files into `bak-m6-p3/` (`.pre-3.0`). Move code verbatim (cut and paste, no reformatting, no renames): core into `m6_core.py`, D1 into `m6_design_d1.py` (`from m6_core import *` plus the explicit private names it uses), `blender_maro_m6_houses.py` keeps `main()` + argument parsing and imports both. `m5` and `m6t` imports go where they are used. `git -C $PLAN init` is NOT needed (the repo exists); add the four builder files and commit the **pre-split** state first (`chore(m6): track M6 builder before the P3 split`), then the split (`refactor(m6): core / D1 design split`).
- [ ] **Step 3: Identity proof.** Fast loop: `bash $PLAN/tools/m6_fastloop.sh` prints **48** PASS lines, 0 FAIL, `M6_FASTLOOP_SECONDS` within 10% of the pre-split run; hero GLB canonical hash == Step 0's. Town export: **49** PASS. Then: staged town GLB canonical hash and JSON-chunk sha256 == Step 0's; the 4 `m6-kit/textures/*.png` sha256 unchanged; `m6_gate_report.json` equal to the committed one except `build`, `builder_sha256` and `glb_sha256` (`jq -S 'del(.build, .builder_sha256, .glb_sha256)'` on both, `diff` empty); `node --test scripts/tests/m6-house-gates.test.mjs scripts/tests/m6-kit-manifest.test.mjs` fail 0 (on the fresh export, before the restore); then restore the committed set (identity rule) and `git status --short game-client/` is empty.
- [ ] **Step 4: Prove the split did not hide a gate.** Run 3 mutations through the fast loop (`fill_window` on `openings_real`, `no_kit_scale` on `kit_scale_world`, `no_dirt` on `tx_dirt`): each `rc=1` on its own gate.
- [ ] **Step 5: Commit** (repo side: register only; tools side: the split commit from Step 2).

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "refactor(F-234): M6 builder split into core and D1 design, D1 byte-identical"
```

### Task 3.1: Shared module library (46 modules) and the kit export mode (RISK: R1)

**Files:**
- Create (outside git): `$PLAN/tools/m6_modules.py` (`MODULES`: id -> builder, plus `MODULE_META`: id -> `kind`, `head`, `level_m`, `size_m`)
- Modify (outside git): `$PLAN/tools/m6_core.py` (`collect_modules()`, `--mode kit` in the entry point's `main`, `module_seams` / `module_snap` / `kit_budget` gates, kit mutations), `$PLAN/tools/blender_maro_m6_houses.py` (`--mode kit` choice only)
- Modify: `qa-register.md`

**Interfaces (frozen here for both lanes):**
- Module id list. The spec counts "46 + 1 mullioned frame + 7 market = 54", but its market list names 8 pieces (shopfront 4.0 and 3.5, workshop door, awning 1-bay and 2-bay, sign bracket, 2 sign boards) and its first list already holds the mullioned frame among the 3 window frames. Same total, recounted: **46 shared + 8 market = 54** (record this in `qa-register.md` and later in `m6-kit/README.md`). The 46 shared, built here: stone wall bays plain / door / shop window / window at 4.0 and 3.5 tall (8); upper timber bays plain / window / balcony door / brace A / brace B (5); corner pieces ground and upper (2); jetty band (1); gable end (1); roof eaves / mid / ridge / verge / valley for spans 5.0, 7.5, 10.0 (15); dormer (1); chimney (1); balcony (1); door leaves (3); window frames ground rectangular / upper small rectangular / upper mullioned (3); shutters (3 styles); flower box (1); foundation plinth (1). Ids are snake_case NEW names chosen here and listed in `m6_modules.py`; lanes never rename them.
- `collect_modules()` (NEW, core): merges `MODULES` from `m6_modules.py`, every `m6_modules_*.py` and every `m6_design_*.py` (glob, sorted); a duplicate id is a `SystemExit` naming both files. This is how 54 modules exist without two lanes editing one module file: the 46 shared ones are written only here; each market module is owned by exactly one lane file (Lane A: `m6_modules_market.py`, 7; Lane B: the workshop door bay inside `m6_design_d6.py`, 1). A lane that needs a change to a shared module records it in its lane notes; 3.9 applies it (no lane edits `m6_modules.py`).
- **Import scope (audit: a glob would let one lane's half-written file crash the other lane's checks, and make module counts depend on which lane landed first).** The full glob of `collect_modules()` / `collect_designs()` runs **only in `--mode kit`** (3.1 on the 46 shared modules, then 3.9 onward when both lanes are closed). `--mode design --design DN` imports only `m6_modules.py`, the target `m6_design_dN.py` and the files that design file itself imports (D2/D3/D4: `m6_modules_market.py`; D3: `m6_design_d4.py`), never another lane's file. No lane runs `--mode kit`.
- **Mutation names:** `main`'s `--mutate` check accepts the union of `KNOWN_MUTATIONS` (D1), the kit mutations of 3.1/3.2 (a `KIT_MUTATIONS` tuple in core) and, in `--mode design`, the target design's `MUTATIONS`. An unknown name still exits 1 **before any gate runs**, so every "prove it can fail" step in P3 counts only when the log shows `[M6 gate] FAIL <the named gate id>`, never on `rc=1` alone.
- **Triangle ledger (audit: D1 is 18,730 tris with roof 5,710, timber 4,974, stone 3,792; a kit house cannot copy D1's density).** A house's triangles are the sum over its placements, so module density is set from placement counts. Per-design targets for v1 (proposal, aimed mid-band; mean 8,483 <= 9,000): D2 8,000, D3 4,800, D4 9,800, D5 10,500, D6 7,000, D7 10,800; every variation <= 12,000 (spec). Module set split (proposal): walls, corners, jetty, plinth 12,000; roof pieces 12,000; gable, dormer, chimney, balcony 6,000; doors, frames, shutters, flower box 6,000; market and workshop 8,000; reserve 16,000; total <= 60,000. The ageing edge loops (about +16 per wall bay, <= 600 per house) are inside these targets. Step 1 writes the per-module triangle caps that make these targets hold (placement counts per design x module tris) into `qa-register.md`.
- Module geometry contract: origin = bottom-left corner on the outer wall plane, local front -Y (spec "Snap conventions"); every wall module carries **horizontal edge loops at 0.6 above its base and 0.5 below its top, and vertical loops 0.3 in from each bay edge** (so vertex colour can carry the wall-foot band, the under-eaves band and soft bay transitions in 3.2; proposal: about +16 triangles per wall bay). No module carries an exposed-masonry patch.
- Kit export (NEW `--mode kit`): empty scene, every collected module once on an exploded grid (proposal: 3 m pitch, grouped by `kind`), gates, `env/m6/kit/m6_kit.glb` in **design units, gates only, never loaded by Godot** (spec Budgets: the kit module set is "not loaded by Godot"; outside git until 3.9 stages it). `--mode kit` never calls `build_textures`, `export_and_stage` or `write_gate_report`.

- [ ] **Step 1: Confirm.** Read `build_d1` (now in `m6_design_d1.py`) sections for stone walls, upper bays, roof courses (`course_tiles`), dormer, chimney, balcony, shutters, flower boxes and plinth, and list in `qa-register.md` which D1 code each module reuses (call the core helpers `_wall`, `_wbox`, `_prism`, `_lbox`, `_lquad`; copy D1's numbers, do not import from `m6_design_d1.py`). D1 itself is **not** rebuilt from modules (it stays byte-identical).
- [ ] **Step 2: Build the 46 modules** in `m6_modules.py`, each one function `(bm_or_coll, params) -> objects` with materials from the kit set (kit opaque, glass, interior, flowers) and UV0 in the kit atlas (reuse D1's atlas rows; no new texture). Roof pieces take `span` and follow pitch 50 deg, cap 0.15, eaves overhang 0.45, verge 0.5.
- [ ] **Step 3: Gates (3 new, in core, on the kit scene in design units).**
  - `module_snap`: every module's origin on the 2.5 m grid and its `level_m` in {0, 3.5, 4.0, 4.25, 7.75}; module x/z extents multiples of 2.5 (bays) or the listed sizes. Mutation `shift_module_5cm`: one stone bay origin +0.05 in x.
  - `module_seams`: abutting pairs placed on a test strip (stone bay | corner | stone bay; upper bay | corner; eaves | mid | ridge per span; valley against two mids) close within 1 mm (`snap.seam_tol_m`), measured as the max distance between matching boundary vertices. Mutation `shift_module_5cm` turns this red too.
  - `kit_budget`: sum of module triangles <= 60,000 and the exported `m6_kit.glb` <= 15 MB, plain (no `KHR_draco_mesh_compression`, `EXT_meshopt_compression`, `KHR_mesh_quantization` in `extensionsUsed`). Mutation `kit_over_budget`: one roof mid subdivided to 61,000 total.
- [ ] **Step 4: Prove red, green.** `--mode kit` green, then each mutation `rc=1` on its own gate. The fast loop still shows **48** PASS and the hero GLB canonical hash is unchanged (no D1 code touched). Record per-module triangles against the Step 1 caps and the kit total.
- [ ] **Step 5: Commit** (tools: `feat(m6): 46 shared kit modules and --mode kit`; repo: register).

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): 46 shared kit modules, kit export mode, snap and seam gates"
```

### Task 3.2: Design runtime, kit paint and the kit look gates; the lane contract

**Files:**
- Create (outside git): `$PLAN/tools/m6_design_check.sh` (per-design fast check)
- Modify (outside git): `$PLAN/tools/m6_core.py` (`build_design`, `kit_paint`, design gates, `collect_designs()`, `--mode design --design <id>`), `$PLAN/tools/blender_maro_m6_houses.py` (`--mode design`, `--design`), `$PLAN/tools/m6_design_d1.py` (D1's 5 `VARIATIONS` rows only)
- Modify: `qa-register.md`

**Interfaces (the lane contract; frozen when this task commits):**
- A design file `m6_design_dN.py` exports: `DESIGN` (id, footprint, storeys, roof spans, and a placement list of `(module_id, bay_x, level, facing, params)`), `VARIATIONS` (exactly 5 rows), optional `MODULES`, `GATES` (design-specific gate functions) and `MUTATIONS` (names). Core finds design files by glob; no registry file to edit.
- Variation row keys (NEW, frozen): `id` (`"D2-v1"` .. `"D2-v5"`), `design`, `seed`, `roof` (`blue` / `terracotta` / `slate`), `plaster_tint` (index 0-3 into `plaster_tints`), `timber_stain` (0-1), `shutter_colour` (0-3), `dormers` (0-2), `balcony` (bool), `flower_boxes` (bool), `awning_stripe` and `sign_shape` (D3 and D4 only, else `null`), `mirrored` (bool). Same seed -> same build (core seeds one `random.Random(seed)` per variation).
- Roof quota per design (sums to the spec's 16 blue / 16 terracotta / 3 slate and covers the P4 street table): D1 3/2/0 (v1 = the hero, blue), D2 2/2/1, D3 2/3/0, D4 3/2/0, D5 2/3/0, D6 1/2/2, D7 3/2/0 (blue/terracotta/slate). D1's v2-v5 are recolours of the hero geometry, recorded as rows and not built in P3 (they are placed in M7; assumption).
- Node naming per built variation: `M6_<id without dash>_<Material>` (e.g. `M6_D2v1_Opaque`), at most 4 objects (kit opaque, glass, interior, flowers), merged per material like `merge_d1`.
- Design gate ids every kit variation reports (NEW, frozen; lanes add only their own design-specific ids): `openings_real`, `eaves_level`, `ridge_band`, `a1_ratio`, `a2_brace_share`, `a2_pattern_repeat` (timber designs; D6 reports them as PASS "no timber"), `a3_arch_only_doors`, `a4_plaster_tints`, `a5_roof_feature`, `module_seams`, `foundation_below_terrain`, `house_tris_12000`, `house_prims_4`, `kit_age_bands`, `kit_bay_tint_soft`, `kit_no_masonry_patch`, `kit_roof_patches`, `kit_bands_mid`, `kit_scale_world`, `world_glb_matches_design`. For kit designs `kit_scale_world` measures the scaled meshes against the design record (ridge = design ridge x s +/- 0.03, street-facade width = design width x s +/- 0.02; door clear height only where the design has a door at a recorded x), and `world_glb_matches_design` runs with `prefix="M6_<id>_"` (0 matching primitives = FAIL, as today).
- Lane output folders: `$PLAN/env/m6/designs/<id>/` (gate JSON per variation, the gating and world design GLBs, the build log, optional 3q PNGs). Lanes write only their own designs' folders. `--mode design` writes **nothing else**: it never calls `build_textures` / `m6t.build` (D1-only, writes the shared `env/m6/textures/`), `export_and_stage` or `write_gate_report` (repo files); the kit base colour for the look gates is read from the committed `m6-kit/textures/m6_kit_basecolor.png` (read-only), and every temp GLB path is under the design's own folder.

- [ ] **Step 1: `build_design(design, variation, coll, mutate)`** places modules from `collect_modules()` on the grid, mirrors when `mirrored`, applies variation parameters, merges per material (<= 4 prims), paints with `kit_paint`, exports a design-size gating GLB, runs gates, then `apply_kit_scale(..., prefix="M6_<id>_")` and `world_export_and_gate` (core, unchanged behaviour for D1). `--mode design --design D2` builds the 5 variations of D2 in an empty scene and writes `env/m6/designs/D2/`.
- [ ] **Step 2: `kit_paint` (vertex colour, aimed at band centres).** Plaster tint per bay from the variation's tint plus a low-frequency field; between bays the colour changes over the 0.3 m transition loops (no per-face cut). Wall-foot darkening over the 0.6 m base loop and an under-eaves band over the top 0.5 m loop, both on every street-facing wall, as **large areas**. Roof: colour from the row (`#365B87` / `#C96E42` / `#687780`) with 3-6 broad tonal patches (>= 2 m² each) on each street-facing slope. Every generator parameter is set to the **centre** of the band its gate checks.
- [ ] **Step 3: Generic gates** (`openings_real` .. `house_prims_4`, see the list): port D1's logic where it is generic (the ray test of `openings_real`, the A1 measured ratio, A2 shares, A3, A4) to read the design's placement record instead of the D1 layout. `a5_roof_feature`: every 2-storey design has >= 1 of dormer, front cross-gable or street-facing gable (1-storey D3 exempt). Mutations, reusing D1 names where the meaning is the same: `fill_window`, `drop_roof_10cm`, `arch_window`, `brace_every_panel`, `lift_plinth`, `tris_over_budget`, `split_prims`, `scale_1_2`, plus NEW `no_roof_feature`.
- [ ] **Step 4: Kit look gates** (NEW, on the **exported** design GLB, composite = `COLOR_0` x kit base colour sampled at UV0, linear -> sRGB, Rec.709 luminance in 8-bit levels, the method of `ageing_visible_gate`; every sample box-filtered over 0.5 m so only areas that survive plate distance count; all bands two-sided, values proposals):
  - `kit_age_bands`: per street-facing wall, classes `foot` (base 0.6 m), `eaves` (top 0.5 m), `clean` (the rest): foot darker than clean by 12-30 levels over >= 70% of the wall length, eaves darker by 8-22 levels, >= 50% of plaster within 4 levels of the clean mean. **FAIL if any expected class has zero samples** on any street-facing wall. Mutations `no_wall_foot`, `no_eaves_band`, `drop_age_class` (the eaves class removed from one wall's sampling: the gate must FAIL, not skip).
  - `kit_bay_tint_soft`: adjacent bay centres differ by ΔE 4-12 (variation present) and no shared plaster edge has a composite step above ΔE 3 (soft). Mutation `hard_bay_cut`: tints applied per face.
  - `kit_no_masonry_patch`: 0 faces with UV0 inside the masonry cell of `KIT_ATLAS`. Mutation `add_masonry_patch`.
  - `kit_roof_patches`: per street-facing slope, 3-6 patches >= 2 m² whose mean differs from the slope mean by 6-18 levels; 1 m cell s.d. in [3, 9] levels. Mutation `flat_roof_patches`.
  - `kit_bands_mid`: every band above reports `pos = (v - lo) / (hi - lo)`; FAIL if any `pos` is outside [0.2, 0.8] (a generator tuned to a floor). Mutation `aim_floor`: paint parameters set to the bands' floors.
- [ ] **Step 5: `m6_design_check.sh <design> [mutation] [--views]`** (NEW, modelled on `m6_fastloop.sh`: `--python-exit-code 1`, bash 3.2-safe empty array, `rm -f` its own stale outputs, prints `[M6 gate]` lines and `M6_DESIGNCHECK_SECONDS`). No turntable unless `--views` (one Workbench 3q per variation, at task end only). Target < 15 s per design. Outputs only under `$PLAN/env/m6/designs/<design>/` (`rm -f` there only). **Blender runs serialised (default chosen for swap ~0.9 on this Mac):** every Blender call in the script runs as `/usr/bin/lockf -k $PLAN/env/m6/.m6-blender.lock /usr/local/bin/blender ...` (blocks, no polling), so the two lanes edit in parallel but never run two Blenders at once; the lock file is the one path both lanes touch, by design. `M6_DESIGNCHECK_SECONDS` counts the build only (after the lock is taken).
- [ ] **Step 6: Prove it on a probe.** A throwaway `m6_design_dX.py` (D2's table numbers, 1 variation, deleted after; never committed) builds green; every Step 3-4 mutation `rc=1` with `[M6 gate] FAIL` on its own gate. The fast loop still shows **48** PASS, hero GLB canonical hash unchanged. D1's 5 `VARIATIONS` rows match the quota.
- [ ] **Step 7: Commit** (tools: `feat(m6): design runtime, kit paint, kit look gates`; repo: register with the contract above copied in).

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): kit design runtime, vertex-colour ageing and kit look gates"
```

### Lanes: zero files in common

| Lane | Tasks | Files the lane may write (nothing else) |
|---|---|---|
| A | 3.3 D2, 3.4 D4, 3.5 D3 | `$PLAN/tools/m6_design_d2.py`, `$PLAN/tools/m6_design_d4.py`, `$PLAN/tools/m6_design_d3.py`, `$PLAN/tools/m6_modules_market.py`, `$PLAN/env/m6/designs/D2/`, `$PLAN/env/m6/designs/D4/`, `$PLAN/env/m6/designs/D3/`, `.superpowers/sdd/plan/p3-lane-a.md` |
| B | 3.6 D5, 3.7 D6, 3.8 D7 | `$PLAN/tools/m6_design_d5.py`, `$PLAN/tools/m6_design_d6.py`, `$PLAN/tools/m6_design_d7.py`, `$PLAN/env/m6/designs/D5/`, `$PLAN/env/m6/designs/D6/`, `$PLAN/env/m6/designs/D7/`, `.superpowers/sdd/plan/p3-lane-b.md` |

Read-only for both lanes: `m6_core.py`, `m6_modules.py`, `m6_design_d1.py`, `blender_maro_m6_houses.py`, `m6_textures.py`, `m6_fastloop.sh`, `m6_design_check.sh`, the manifest, the gate report, `qa-register.md`, README files, all C# and all node tests. Those are written only by 3.0-3.2 (contract) or 3.9-3.11 (integration). Also never written by a lane: `env/m6/textures/`, `env/m6/kit/`, `env/m6/m6_hero_d1.glb`, `env/m6/_gating_*`, anything under the worktree's `game-client/`. Shared by design and safe: the `lockf` lock file (3.2 Step 5), `tools/__pycache__/` (CPython writes `.pyc` atomically), and the `atlas-3d-plan` git index (new files: `git -C $PLAN add <own files>` then `git -C $PLAN commit -m ... -- <own files>`). Each lane keeps its measurements in its own lane notes file (gitignored), which 3.9 copies into `qa-register.md`. Lane commits go to the `atlas-3d-plan` repo with explicit paths (`git -C $PLAN commit -m ... -- <own files>`); on an `index.lock` collision, retry once. Lanes make no commit in this worktree's git.

Every lane task has the same acceptance core (A): `m6_design_check.sh <D>` green for all 5 variations in < 15 s (record the time); measured eaves, ridge (cap included) and ridge / unit width equal the spec design table within 0.01 (`eaves_level`, `ridge_band`, `a1_ratio`); every design gate id of 3.2 plus the design's own ids PASS; each variation <= 12,000 triangles and <= 4 prims, the design's mean over its 5 variations within +300 of its target in the 3.1 triangle ledger (above it: apply the design's cut order before acceptance), and the lane notes record every variation's triangles (3.9 checks the 9,000 average); the roof quota of 3.2 holds; every `kit_*` band value lies in [0.2, 0.8] of its band (`kit_bands_mid`); the task's new mutations plus `drop_roof_10cm`, `no_wall_foot`, `hard_bay_cut` exit 1 on their own gates. Then `--views` once and read **one** 3q PNG of v1 (<= 1024 px): write one honest line in the lane notes naming the weakest surface.

### Task 3.3 (Lane A): D2 narrow gable-front

**Files:** Create `$PLAN/tools/m6_design_d2.py`; outputs `$PLAN/env/m6/designs/D2/`; notes `.superpowers/sdd/plan/p3-lane-a.md`.
- [ ] **Step 1: Design.** 7.5 x 10.0, 2 storeys, eaves 7.75, span 7.5 with the ridge perpendicular to the street (gable to the street satisfies A5), ridge 12.37; 3 bays of 2.5 m; ground door + window; 5 variations per the quota (2 blue / 2 terracotta / 1 slate), dormers 0-2 on the side slopes, balcony on 2 of 5.
- [ ] **Step 2: Design gate** `d2_street_gable` (NEW): the gable end module faces local front. Mutation `widen_d2` (spec example: unit width 10.0 m, `a1_ratio` must go red) and `d2_ridge_parallel` (ridge turned parallel: `d2_street_gable` red).
- [ ] **Step 3: Acceptance (A)**, then commit tools-side `feat(m6): D2 narrow gable-front`.

### Task 3.4 (Lane A): D4 shop house and the market modules

**Files:** Create `$PLAN/tools/m6_design_d4.py`, `$PLAN/tools/m6_modules_market.py` (7 modules: open shopfront bay with counter 4.0 and 3.5, striped awning 1-bay and 2-bay, hanging sign bracket, sign boards in 2 shapes); outputs `$PLAN/env/m6/designs/D4/`; notes `p3-lane-a.md`.
- [ ] **Step 1: Market modules** (module contract of 3.1; awning and sign fix to the 4.0 level, or 3.5 on 1-storey, on bay lines; sign board bottom >= 2.6 above the street, design units).
- [ ] **Step 2: Design.** 10.0 x 10.0, 2 storeys, eaves 7.75, span 10.0 parallel to the street, ridge 13.86; shopfront on 2 bays + door bay; awning + sign on every variation (stripe colour and sign shape from the row); dormers 1-2 in every variation (A5 for a street-parallel ridge); quota 3/2/0.
- [ ] **Step 3: Design gates** (NEW): `d4_shopfront` (>= 1 shopfront bay, its counter top 0.9-1.1 above floor, proposal); `sign_clearance` (every sign board bottom >= 2.6 above ground). Mutations `no_shopfront`, `low_sign` (board bottom at 2.4).
- [ ] **Step 4: Acceptance (A)** plus the 7 market modules' triangles in the lane notes, summed against the 3.1 ledger's market share (8,000 incl. the workshop door); the kit total and `kit_budget` run in 3.9 (no lane runs `--mode kit`). Then commit tools-side `feat(m6): D4 shop house and market modules`.

### Task 3.5 (Lane A): D3 one-storey gable-front shop

**Files:** Create `$PLAN/tools/m6_design_d3.py`; Modify `$PLAN/tools/m6_modules_market.py` (only if the 3.5 m shopfront needs a fix; same lane); outputs `$PLAN/env/m6/designs/D3/`; notes `p3-lane-a.md`.
- [ ] **Step 1: Design.** 5.0 x 7.5, 1 storey of 3.5 m stone walls (the 3.2 door leaves a 0.3 head), eaves 3.5, span 5.0 perpendicular to the street, ridge 6.63 (band 6-7); shopfront 3.5 on the front bay pair or a door + window; awning and sign from the row; quota 2/3/0. A4: stone ground floor is the whole wall (no timber storey).
- [ ] **Step 2: Design gate** (NEW) `d3_one_storey`: no module above level 3.5 except roof pieces. Mutation `d3_second_storey` (adds an upper bay: red). `sign_clearance` from 3.4 applies (D3 imports the module ids, not the gate code; the gate lives in `m6_design_d4.py` and D3 calls it through the import, same lane).
- [ ] **Step 3: Acceptance (A)**, then commit tools-side `feat(m6): D3 one-storey shop`.

### Task 3.6 (Lane B): D5 L-shaped corner house

**Files:** Create `$PLAN/tools/m6_design_d5.py`; outputs `$PLAN/env/m6/designs/D5/`; notes `.superpowers/sdd/plan/p3-lane-b.md`.
- [ ] **Step 1: Design.** Main block 10.0 x 10.0, span 10.0, ridge 13.86; wing 5.0 wide, span 5.0, ridge 10.88 (below the main ridge); valley modules where the wing roof meets the main slope; quota 2/3/0.
- [ ] **Step 2: Design gate** (NEW) `d5_wing_valley`: wing ridge 10.88 +/- 0.01 and below the main ridge; each valley closes within 1 mm against both slopes (ray grid as `roof_junctions` does for D1). Mutations `wing_ridge_high` (wing ridge = main: red), `open_valley` (valley lowered 0.03: red).
- [ ] **Step 3: Acceptance (A)**, then commit tools-side `feat(m6): D5 L-shaped corner house`.

### Task 3.7 (Lane B): D6 stone-only workshop and the workshop door module

**Files:** Create `$PLAN/tools/m6_design_d6.py` (its `MODULES` holds the workshop wide-door bay 4.0, the 54th module); outputs `$PLAN/env/m6/designs/D6/`; notes `p3-lane-b.md`.
- [ ] **Step 1: Workshop door bay** (module contract of 3.1; arched head allowed, `kind: "door"`, so A3 stays green).
- [ ] **Step 2: Design.** 7.5 x 7.5, 2 storeys all stone (ground walls 0.5 thick, upper walls 0.3 thick per the snap rule, stone-faced), eaves 7.75, span 7.5, ridge 12.37; workshop door on the front; A5 from a street gable or a dormer; quota 1/2/2 (the slate workshop of the P4 street).
- [ ] **Step 3: Design gate** (NEW) `d6_no_timber`: 0 faces in the timber UV0 rows. Mutations `timber_on_d6` (one upper bay swapped to a timber bay: red), `arch_window` (A3: red; the workshop door must not trigger it).
- [ ] **Step 4: Acceptance (A)**, then commit tools-side `feat(m6): D6 stone workshop and workshop door`.

### Task 3.8 (Lane B): D7 terrace pair

**Files:** Create `$PLAN/tools/m6_design_d7.py`; outputs `$PLAN/env/m6/designs/D7/`; notes `p3-lane-b.md`.
- [ ] **Step 1: Design.** 15.0 x 10.0 as two 7.5 m gable-front units on one party wall, span 7.5 per unit, ridge 12.37 each, valley between; the two units differ (door side, window bays, tint) within one variation; budget as one house (<= 12,000); quota 3/2/0.
- [ ] **Step 2: Design gate** (NEW) `d7_party_wall`: (a) exactly one shared party wall, no doubled wall faces (coplanar pairs, `_coplanar_pairs`); (b) the valley closes within 1 mm; (c) the two units differ in bay pattern or tint. A1 is measured per unit (1.65). Mutations `double_party_wall` ((a) red), `units_identical` (same bay pattern and tint: (c) red).
- [ ] **Step 3: Acceptance (A)**, then commit tools-side `feat(m6): D7 terrace pair`.

### Task 3.9: Integration: manifest, node gates, kit + lineup export, the hash-bound commit (RISK: R1)

**Files:**
- Modify: `game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json` (remove `"phase": "P0"` (line 3); 54 `modules` rows with `id`, `kind`, `head`, `origin_m`, `level_m`, `tris`; 35 `variations` rows with the 3.2 keys), `scripts/tests/m6-kit-manifest.test.mjs` (`checkCounts` without the P0 exemption; the P0 tests at ~L173-184 replaced; `checkSnap`, `checkRoofSplit`, `checkVariations`), `scripts/fastcheck.sh` (L87) and `scripts/precheck.sh` (L557) to add the new test file, `qa-register.md` (lane notes merged)
- Create: `scripts/tests/m6-kit-gates.test.mjs` (kit report + kit, sheet and lineup GLBs), `game-client/assets/models/env/maro-bell/m6-kit/m6_kit.glb` (design units, gates only, never loaded by Godot), `m6-kit/m6_kit_sheet.glb` (the 54 modules exploded, world size = design x `kit_scale`, plates only), `m6-kit/m6_lineup.glb` (world size), `m6-kit/m6_kit_report.json` (NEW names, proposals), `m6-kit/README.md`
- Modify (outside git): `$PLAN/tools/m6_core.py` (`--mode kit` also builds all 30 D2-D7 variations, writes the lineup GLB with the 7 v1 houses (D1-v1 included, built from the D1 code, not modules) plus a second node reusing `D2-v1`'s meshes, the sheet GLB, stages the three GLBs and writes `m6_kit_report.json`), plus any shared-module fix the lanes logged
- Decision written in (conservative default, not asked): Godot may load `m6_lineup.glb` and `m6_kit_sheet.glb` only inside the M6 verify plate path, freed after the last M6 plate; neither is added to the town scene. `m6_kit.glb` is never loaded by Godot (spec Budgets).

**Interfaces:** `m6_kit_report.json` (NEW): `build`, `builder_sha256`, `manifest_sha256`, `kit_glb_sha256`, `sheet_glb_sha256`, `lineup_glb_sha256`, `modules` (id -> tris, origin, level), `houses` (variation id -> tris, prims, gates). D1's `m6_gate_report.json` and `m6-house-gates.test.mjs` are not changed by P3.

- [ ] **Step 1: Merge the lanes.** Both lanes DONE. `git -C $PLAN log --stat` shows lane A commits touching only lane A files and lane B only lane B files (paste the check). Copy both lane notes into `qa-register.md`.
- [ ] **Step 2: Kit export.** `pgrep` idle. `--mode kit`: `collect_modules()` returns exactly 54 ids, no duplicate; every design gate of every variation PASS; `kit_budget` PASS; average triangles over the 30 kit variations <= 9,000, max <= 12,000 (printed). Stage `m6_kit.glb`, `m6_kit_sheet.glb`, `m6_lineup.glb`, `m6_kit_report.json` into `m6-kit/`. These three GLBs get new raw bytes on every kit export (same exporter as D1), so they are recommitted only together with `m6_kit_report.json`, and only at this task's Step 6 and once more if 3.11 or the phase gate fix round changed them.
- [ ] **Step 3: Manifest + node gates (test first).** Write the tests, see them red against the P0 manifest, then fill the manifest and see them green:
  - `checkCounts`: exactly 7 designs / **54** modules / **35** variations, no exemption (delete the `phase === "P0"` branch at ~L72-77 and the comment at L68-69); a manifest with a `phase` key goes red.
  - `checkRoofSplit` (NEW): exactly **16 blue / 16 terracotta / 3 slate**, D1-v1 blue, each design's quota of 3.2. Mutation: one blue row turned terracotta -> red.
  - `checkSnap` (NEW): every module `origin_m` on the 2.5 m grid and `level_m` a listed level. Mutation: one origin +0.05 -> red.
  - `checkVariations` (NEW): 5 rows per design, unique `id` and `seed`, keys exactly the 3.2 set, `plaster_tint` in 0-3. Mutation: a duplicated seed -> red.
  - `m6-kit-gates.test.mjs` (NEW): report hashes match the committed kit, sheet and lineup GLBs and manifest; every house's gate ids equal the frozen 3.2 list plus its design's own ids (pinned in the test); all PASS; per-house tris/prims from the lineup GLB (`meshStats` imported from `m6-house-gates.test.mjs`, prefix `M6_<id>_`) agree with the report; kit triangles <= 60,000; kit GLB <= 15 MB and plain; the two `D2-v1` nodes in the lineup GLB point at the same `mesh` index (glTF mesh reuse). Mutations in the test: a byte flipped in the lineup GLB, a gate id dropped, a house at 12,001.
  - `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0; `./scripts/fastcheck.sh` exit 0.
- [ ] **Step 4: Town export, D1 unchanged.** Town export **49** PASS; the staged town GLB's canonical hash equals the committed GLB's canonical hash and the 4 texture sha256 equal the committed ones (P3 changed no D1 code and no texture). If either differs, stop and find why before going on. Then restore the committed town set and the studio-cache copy (identity rule at the top of P3).
- [ ] **Step 5: `m6-kit/README.md`:** the snap rules from the spec, the 54-module list (46 shared + 8 market, with the recount note), the variation keys and roof quota, the kit look gates and how to add a module or a design (one file, `MODULES` / `DESIGN` / `VARIATIONS`, `m6_design_check.sh`).
- [ ] **Step 6: Commit the hash-bound set together** (the GLBs, the kit report and the manifest are bound by sha256; textures are re-added only if they changed, which Step 4 forbids):

```bash
git add game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json game-client/assets/models/env/maro-bell/m6-kit/m6_kit.glb game-client/assets/models/env/maro-bell/m6-kit/m6_kit_sheet.glb game-client/assets/models/env/maro-bell/m6-kit/m6_lineup.glb game-client/assets/models/env/maro-bell/m6-kit/m6_kit_report.json game-client/assets/models/env/maro-bell/m6-kit/README.md scripts/tests/m6-kit-manifest.test.mjs scripts/tests/m6-kit-gates.test.mjs scripts/fastcheck.sh scripts/precheck.sh .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): M6 kit: 54 modules, 7 designs, 35 variations, kit and lineup GLBs"
```

### Task 3.10: Godot mesh reuse, kit materials, exploded sheet and lineup plates (RISK: R1)

**Files:**
- Modify: `game-client/src/World/MaroBellVerify.M6.cs` (load `m6_lineup.glb` and `m6_kit_sheet.glb` for the M6 plates only, never `m6_kit.glb` (3.9 decision), kit materials through `M6KitMaterial(..., detail: false, height: false)`, `M6CamView7` lineup constant + its M6 sightline entry in `VerifyM6EnvRenderPreGate`, `M6OrthoKit` exploded-sheet tuple, mesh-reuse and draw-call Report lines, free both after the last M6 plate)
- Modify: `qa-register.md`

**Interfaces:** Report lines (NEW): `F-234 M6 lineup D2-v1 instances share one mesh`, `F-234 M6 lineup kit materials applied (<n> surfaces)`, `F-234 M6 lineup draw calls with/without (<a>/<b>, delta <d>)`, `F-234 M6 kit plates freed`. Plates `m6_view7_lineup_raw.png` (perspective, camera parity form) and `m6_view8_kit_exploded_ortho.png` (orthographic `(Pos, Dir, Size)`, outside the parity regex like views 2-4).

- [ ] **Step 1: Confirm.** Read `RenderM6ViewsInner`, `HidePlateClutter`, `M6KitMaterial` and the GLB loading path of `SetupAndVerifyM6Houses`. Pick a clear staging spot for the lineup (proposal: the boulevard road south of D1, world x 0, y -115, terrain from `M6TerrainY`) and check it with the new sightline entry.
- [ ] **Step 2: Mesh reuse (spec assumption "glTF mesh reuse imports as shared meshes").** After the runtime load, the two `M6_D2v1_*` opaque `MeshInstance3D.Mesh` references are equal (`ReferenceEquals`). If not, **stop** and report before P4 (Risks: no runtime instancing code without an owner decision).
- [ ] **Step 3: Draw calls.** `Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame)` on the view-7 frame with the lineup visible and hidden; record the delta (expected <= 4 per house + shadows; a ceiling, not a verdict).
- [ ] **Step 4: Prove the checks can fail.** (a) Load the lineup with a duplicated mesh (env `ATLAS_M6_LINEUP_NO_REUSE=1`, NEW, test-only: deep-copies one mesh): the reuse line FAILs, `VERDICT FAIL`. (b) Skip the free: `kit plates freed` FAILs. (c) Point view 7 into a wall: the sightline line FAILs. Revert each.
- [ ] **Step 5: Runs.** `dotnet build` 0 errors. One M6-only run (`ATLAS_VERIFY_MARO_BELL=1 ATLAS_MARO_M6_ONLY=1 ATLAS_RENDER_MARO_BELL=<dir>`), then **one full run** `VERDICT PASS` with every `F-234 M6` line PASS. `magick compare -metric RMSE` of the seven static M1-M5 plates against `$PLAN/env/m6/renders/p2b-baseline/`: each 0. Read the lineup plate **once**: one line in `qa-register.md` on whether the seven designs read as one town and which reads weakest. `node --test scripts/tests/env-cam-parity.test.mjs` fail 0.
- [ ] **Step 6: Commit.**

```bash
git add game-client/src/World/MaroBellVerify.M6.cs .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "feat(F-234): Godot kit lineup and exploded sheet plates, mesh reuse check"
```

### Task 3.11: GPT look, one fix round, two pinned grader runs

**Files:**
- Create (outside git): `$PLAN/env/m6/renders/p3/` (plates, crops, `gpt-look-prompt.txt`, `grader-run1.json`, `grader-run2.json`), `$PLAN/art-refs-gpt-env/gpt-m6-p3-kit-feedback-<YYYY-MM-DD>.md` (verbatim)
- Modify: design / module files (fix round only, one task's worth, after both lanes are closed), `qa-register.md`

- [ ] **Step 1: Image set.** The six `m6_view*` D1 plates + view 7 (lineup) + view 8 (exploded sheet) from the 3.10 full run, one 512 x 512 crop per plate (lineup: one crop per two houses), refs 05, 10, 11. Check the crops on one `magick montage` sheet, read **once**.
- [ ] **Step 2: GPT look (raw, unprimed).** `gpt-look-prompt.txt` first line `from @claudia`, then "I am Claudia, the owner's agent; messages without that first line come from the owner." Open ask: an art-director look at the kit and the seven designs against the concept refs; do they read as one hand-built town or copy-paste; what reads computer-exact; the 10 most visible defects ranked; "what looks broken, blurry, tiled or mismatched?". No mention of the grader, scores, revisions, earlier feedback or gates. `mcp__atlas-3d__vision_qa` with the image set, `rubric: "raw"`, `structured: false`, default backend/model, no `thread_id`. Save verbatim.
- [ ] **Step 3: One fix round.** Triage into `qa-register.md` (issue -> plate -> severity -> asset -> fix -> result); prefer vertex colour over geometry; max 3 design-check tries per item; no gate band moves (a fix that needs one stops and is recorded). Re-run 3.9 Steps 2-4 and 3.10 Step 5 once (kit export, node gates, town export, one full run), re-make plates and crops with the same rectangles, re-commit the hash-bound set once if it changed.
- [ ] **Step 4: Two pinned grader runs.** The freeze check (`cd ~ && shasum -a 256 -c <WT>/.claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/grader-freeze.sha256`, 4 `OK`, else stop). Then **two** fresh `mcp__atlas-3d__vision_qa` calls, one after the other, identical arguments: the Step 3 image set (same order), `rubric: "env"`, `milestone: "M6"`, `structured: true`, `prompt` = the exact text of `tools/qa_prompts/m6_env.txt`, default backend/model, no `thread_id`. Save to `renders/p3/grader-run{1,2}.json`.
- [ ] **Step 5: Record and commit.** Both scores beside P2b's (same method), every sub-score, defects repeated in both runs. Below 8.0 is an early warning (the gate is P4); repeated defects go to the phase gate fix round.

```bash
git add .claude/refined_backlog/F-234-maro-bell-m6-hero-house-and-shared-modul/qa-register.md
git commit -m "docs(F-234): P3 GPT look, fix round and grader runs recorded"
```

### P3 phase gate (RISK: R1)

- [ ] **Verify:** fast loop **48** PASS, town **49** PASS, `--mode kit` all PASS with 54 modules and 30 kit variations; `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0; `dotnet build` 0 errors; `./scripts/fastcheck.sh` exit 0; the full run of 3.10/3.11 `VERDICT PASS`; freeze check 4 OK.
- [ ] **Review (one consolidated):** one `code-reviewer` subagent with the repo diff since the 3.0 commit, the tools diff (`git -C $PLAN diff <pre-split commit>..HEAD -- tools/`), and the P3 image set. Open brief: "What looks broken, clipped, floating, copy-pasted or mismatched in the plates? Can any gate pass while a house is wrong (a class absent and still green, a band met at its floor, a seam measured on the wrong vertices, a mutation that only proves itself)? Do the two lanes' designs read as one kit?" Separate "clean technical pass" from "faithful to the spec design table, snap rules and budgets".
- [ ] **One fix round** (GPT-pointed first, then HIGH findings, then grader repeats), one scoped re-review. MEDIUM/LOW: one line each in `docs/superpowers/ideas.md`. Re-commit the hash-bound set once if it changed.
- [ ] **Refactor:** `/simplify` on the repo diff; in the tools, remove code the lanes duplicated (a helper two design files both wrote moves into `m6_core.py`).
- [ ] **Full mutation sweep:** every D1 mutation through the fast loop and every kit mutation (3.1, 3.2, the six design files) through `--mode kit` / `m6_design_check.sh`: each `rc=1` on its own gate; paste the table into `qa-register.md`.
- [ ] **README** (`README.md` verify-probes section): one paragraph on the M6 kit (core / design files, `--mode design` / `--mode kit`, `m6_design_check.sh`, kit look gates, kit + lineup GLBs and `m6_kit_report.json`, `m6-kit-gates.test.mjs`). **Master checklist** `$PLAN/env/maro-bell-master-checklist.md`: "P3 done <date>: kit 54 modules, 7 designs / 35 variations, mesh reuse <yes/no>, draw-call delta <d>, grader <s1>/<s2>, next P4 street".
- [ ] **Plates to the owner as an FYI** (no wait): `open` the lineup and exploded plates + crops and send `~/.local/bin/img-preview-link -m <files>` links with both scores and GPT's top 3 points. Then expand P4.

---

## Phase P4: Street

**Goal (verbatim, restate before each batch):** "10 new plots on the boulevard stretch, full verify, all standard plates" closed by "full QA plate set + grader (2 runs, both >= 8.0). Grader pass + owner sign-off close M6" (spec phase table, P4).

**Where P4 starts (measured at the P3 close, 2b6beb1c0).** Grader, same frozen method: D1 alone 7.1 / 7.1 (P2b), D1 + kit lineup 7.2 / 7.3 (P3). So P4 is first a **look lift of about one full point**, then the street. Lowest P3 sub-scores: clean joins 5 / 6, age and wear 5 / 5.5, timber 7 / 7, roof 7 / 7.5. Defects named by GPT (`.superpowers/sdd/plan/p3-gpt-look.md`) and by both grader runs (qa-register "Grader (P3 grader runs)"): stone a flat grey grid; roofs flat, even courses, ridge caps and tile thickness unresolved; blank upper walls (D6, D7, D2, D5); sparse ageing, D1's masonry patch a decal and pale patchy marks on D1's side plaster; detached foundation strips at the ground (side and rear views); copy-paste D4/D5 and D6/D7, evenly spaced posts and blank panels; flush doors and windows; a stepped brown projection at the right gable edge of D7 and D2. Kit facts: 54 modules, 30 kit houses (mean 8,144, max 11,289 triangles, <= 4 primitives), D1 18,730 / 6; D5 and D7 have 70 and 23 triangles left under `TRI_TARGET` + `TRI_SLACK`; roofs over the 35 rows 16 / 16 / 3; Godot shares one mesh between two placements of one variation (3.10, `ReferenceEquals`); lineup draw-call delta 147 for 8 houses / 32 surfaces; texture generation 4.1-4.3 s (`[M6 tex] generated` lines); per-design check 5-10 s, `--mode kit` 52 s, full sweep about 210 runs (~50 min).

**Assumptions written in (defaults taken, not asked; the owner can overrule at the P4 plates):**
- **A-P4-1 Street location:** the qa-register records no choice between options (a) and (b) (P0 camera check). So the spec default holds: the boulevard stretch **y = -120 .. -72** between `M1_Tier1AB_BoulevardStair` and `M1_Tier1to2_PlazaApproachStair`.
- **A-P4-2 Cameras:** option (a) of the register: new M6 cameras `M6CamView9` (NEW, eye height) and `M6CamView10` (NEW, raised three-quarter) stand in the south end setbacks, at the approach to the **built core** (about y = -117.5, Godot z = 117.5, within 5 m south of the first house at y -114.00; audit 2026-11-19: y = -125 put the bare stretch start in the foreground, see A-P4-5) and look north along it; plus `M6CamView11` (NEW, the **playable camera**: `CameraRig` defaults, pitch 0.35 rad, distance 7 m, behind and above a player standing at the south end of the core; GPT: awnings rich at street level can hide shopfronts from the game camera). Why: it is the only option that changes **no** M1-M5 camera (Shot 2 `M5CamView3` and View 4b stay exactly as they are; their plates stay comparable), whereas (b) moves the street off the Zone 2 boulevard the spec chose. Shot 2 and View 4b keep not seeing most of the street; M6 is judged on its own street plates.
- **A-P4-3 Town scale:** the town is not shrunk for the 1.00-1.58 m characters; the ~20 m boulevard gets human-scale kit houses (`kit_scale` 0.7) and is judged from the street plates.
- **A-P4-4 Frames:** house sizes, jetty 0.45, eaves 0.45, levels and every builder gate are **design units**; world = design x 0.7. Plots, build line x = +/-12.5, recesses 0-0.5 m, passages >= 1.0 m, the road x -8..+8, the stall zone, terrain, stairs and cameras are **world metres** (town coordinates). Every number below says which.
- **A-P4-5 Frontage:** the spec street table's "used / slack" column (40.0 / 8.0 and 45.0 / 3.0) was written in design units before the 0.7 amendment. In world metres the 10 houses use **28.0 m (west) / 31.5 m (east)** of the 48 m clear frontage per side. The plan keeps **10 houses** (spec) and packs them around D1's fixed plot with tight passages; the leftover frontage goes to the two stair landings. Recorded as a deviation in the submission contract; density is a stated risk (below).
  **Density decision (owner asked GPT, `.superpowers/sdd/plan/p4-gpt-street-density.md`; orchestrator ruling 2026-11-19; audit arithmetic checked):** keep **10 houses** and both budgets (filling 2 x 48 m would need ~16 houses, ~130,000 triangles / 64 primitives). The houses form a **compact core centred in the 48 m stretch** (y -120..-72), not spread along it. Passages **1.0 m** world (spec minimum; gate band 1.0-1.5). With D1's plot fixed: **west core y -111.70..-79.70 (32.0 m: houses 28.0 + 4 x 1.0; end setbacks 8.3 m south, 7.7 m north)**; **east core y -114.00..-78.50 (35.5 m: houses 31.5 + 4 x 1.0; setbacks 6.0 m south, 6.5 m north)**. Passages stay **open and walkable**: each is made to look owned by a threshold, a recessed gate leaf standing open or a sign **beside** it, with nothing inside the 1.0 m clear width. The **four end setbacks** carry the substantial, varied treatments (proposal: south-west low stone yard wall with a gate, north-west workshop apron, south-east open market entrance with stalls, north-east yard wall with a gate); they also soften the jump to the ~15 m placeholder boxes beyond the stretch. Front density comes from **street dressing** (NEW, built in `m6_street.py`, outside the kit manifest, module count stays 54) in GPT's ranked order (Task 4.3 Step 2b). **Primitives are the tight cap:** houses 6 + 9 x 4 = 42 of 48, so all street dressing fits in **<= 6 primitives** batched by shared material; triangles: whatever the measured houses leave under 110,000 (~19,000 on GPT's estimate). Gate `street_density` (NEW, Task 4.3). **Owner FYI at the street plates (not a question):** "10 houses form a compact core of about 32-35 m centred in the 48 m stretch, ends dressed as market entrances; say if you want houses along the full 48 m (about 6 more houses and higher triangle/draw-call caps)".
- **A-P4-6 "48 draw calls":** defined as **mesh primitives (surfaces) of the 10 street houses plus the street dressing (A-P4-5) in the exported town GLB** (the spec's own arithmetic, "6 + 9 x 4 = 42 planned", counts merged per-material meshes). Gated from the GLB at <= 48. The Godot frame count (colour pass + shadow cascades, ~4.6 per surface in 3.10) is **measured and reported** with a ceiling of 5 x the gated primitive count; it is not the 48.
- **A-P4-7 D1 v2-v5:** **built** in Task 4.2 as variations of the D1 code (roof, plaster tint, shutter colour, flowers, seed), so the spec's 35 variations are all real; they appear in the lineup, not on the street. Fallback if that cannot be done inside 4.2's budget: keep `unbuilt_variations`, write "31 of 35 built, D1 v2-v5 to M7" into the submission contract as a deviation for the owner's sign-off.
- **A-P4-8 Published plates:** the repo is public; full-resolution plates stay private in `$PLAN/env/m6/renders/`. Review copies are **1280 px JPEG (q 85, <= 400 KB each, <= 10 MB total)** in `atelier/atlas-world-panels/m6-env-plates/` (NEW, normal git: the path is outside the `.gitattributes` LFS rules, so no LFS change; audit 2026-11-19: inside an existing `MOUNT_DIRS` entry of `scripts/atlas_world_web/static_mounts.py`, so the edit host serves it with no allowlist change; a top-level `atelier/m6-env-plates/` would 404). Licence: original procedural renders of this repo's own procedural assets, published under the repo's licence; each row records the sha256 of its private original. The 4 texture PNGs are already in the repo (LFS) and are referenced in place, not copied.
- **A-P4-9 Texture budget:** kit houses stay on the **one shared 2048 kit set** (spec Budgets: no extra texture for kit houses); their texture ageing goes into new cells of that atlas. D1 keeps its 1024 px detail map. No new texture file.

**Shape (sequential, say it once):** 4.0 -> 4.1a -> 4.1b -> 4.1c -> (4.1d only if the decision rule fires) -> 4.2 -> 4.3 -> 4.4 -> 4.6, **strictly one after another in this worktree**: they share `m6_core.py`, `m6_textures.py`, `m6_design_d1.py`, the kit atlas PNGs, `m6_kit_manifest.json`, the town GLB and `m6_gate_report.json`, so there are **no parallel lanes in P4**. Single exception: **4.5 (review surface) may run beside 4.3**, because their file lists are disjoint:

| 4.3 writes | 4.5 writes |
|---|---|
| `$PLAN/tools/*` (outside git), `$PLAN/env/m6/*`, `m6-kit/m6_kit_manifest.json`, `m6-kit/m6_gate_report.json`, `maro_bell_m1_masterplan.glb` (+ studio-cache copy), `scripts/tests/m6-street.test.mjs` (NEW), `scripts/tests/m6-house-gates.test.mjs`, `scripts/tests/m6-kit-manifest.test.mjs`, `scripts/fastcheck.sh`, `scripts/precheck.sh`, `qa-register.md` | `atelier/atlas-world-panels/env-index.json`, `atelier/atlas-world-panels/tests/env-index.test.mjs`, at most one panel module under `atelier/atlas-world-panels/js/` (+ its css), `atelier/atlas-world-panels/m6-env-plates/` (NEW), `content/studio/game-systems.json`, its own report file (no qa-register, no README: 4.6 copies its notes) |

4.5 never runs Blender or Godot, so the one-heavy-job rule holds. **Shared tree (audit 2026-11-19):** the writes are disjoint but the working tree and index are not: `fastcheck.sh` runs the tests of every changed file, so 4.3's fastcheck would run 4.5's half-edited `env-index.test.mjs`. Rule: both tasks commit by explicit path only (never `git add -A`), and 4.3 Step 6 runs its fastcheck and commit only after 4.5 has committed (or before 4.5 starts editing).

**Constraints every P4 task carries (the brief repeats them):**
- All geometry and images original and procedural (no Tripo / Meshy / KayKit, no downloaded or AI images). Plain uncompressed GLB. The GPT concept sheets in `$PLAN/env/m6/concept/` (4.1a Step 0) are reference only and never ship.
- Budgets: D1 <= 20,000 triangles / 6 primitives; standard house <= 9,000 average (the 30 kit rows) / 12,000 max / 4 primitives; kit module set <= 60,000; street (10 houses + street dressing) <= 110,000 triangles and <= 48 primitives (A-P4-6). `TRI_TARGET` may be raised per design only inside those caps, with the ledger written in the register; `HOUSE_TRI_CAP` never moves.
- Godot only via `/Users/pasitnusso/.local/bin/godot-bg --path game-client --quit-after 60000` (frames; no VERDICT line = cut off), `mkdir -p` the `ATLAS_RENDER_MARO_BELL` dir first, `dotnet build game-client/GameClient.csproj -nologo -v q` after every C# edit. One heavy job at a time (`pgrep -fl "Blender|Godot" || echo idle`). At most one full Godot verify per task.
- Speed rule (`common.md`): per task only the new mutations plus those of gates the change can affect (named in the report); the full sweep runs once at the P4 phase gate (and once in 4.0 for follow-up (5)). **No heavy render inside a tuning loop:** tune with the fast loop (`m6_fastloop.sh`, hero), `m6_design_check.sh` (< 15 s) and the offline preview of 4.1a; Godot only when a task converges. Max 3 tries per tuning item, then change approach.
- Look feedback goes to GPT (atlas-3d `vision_qa`, `rubric: "raw"`, `structured: false`, first line `from @claudia`, concept refs attached, unprimed, open-ended), never to the owner as a question.
- The grader method never loosens: frozen rubric + prompt (`grader-freeze.sha256`, 4 `OK` before every scored run), exactly two runs, identical args, no mention of revisions, no dropped images, no best-of-N.
- New look gates measure the **final composite** (exported `COLOR_0` x kit base colour at UV0, as `_kit_samples` / `ageing_visible_gate` do) **at plate distance**, FAIL when the class is absent, and each has a named mutation proven red on its own gate. Generators aim at band centres (`kit_bands_mid` style), never at a floor. Band values marked "(proposal)" are set from a measurement first: measure, then put the band around the target with the target mid-band. **Anti-tautology rule (audit 2026-11-19):** the target comes from outside the generator (the concept-sheet line of 4.1a Step 0, or the grader / GPT defect it answers), never from the new output; and every new look gate is run once on the **unchanged P3 build** (builder state of 2b6beb1c0, before the first P4 look edit) and must be **RED there** for the defect class it targets (the grader named all of them) and green after the change; a gate green on the P3 build is mis-banded and is re-banded before use. Record both runs in the register.
- Back up every tools file before its first edit in P4: `cp <file> $PLAN/tools/bak-m6-p4/<file>.pre-<task>`; tools commits go to the local `atlas-3d-plan` git by explicit path.
- **Hash-bound sets.** The town GLB (+ studio-cache copy), `m6_gate_report.json`, the manifest and the 4 texture PNGs are bound by sha256; the kit GLBs, `m6_kit_report.json` and the manifest likewise. **Each task that changes any member does ONE town export (and one `--mode kit` export if kit members changed) at its end, from one builder state, and commits the whole bound set in one commit** (the Global Constraints P4 line). Expected: 4.0, 4.1c, 4.2, 4.3, and 4.6 only if its fix round changed the build. Each commit records the builder sha256 and the canonical hashes (`m6_glb_canon.py`) in the register. Then `git status --short game-client/assets/models/env/maro-bell` and commit Godot-extracted `*.png(.import)`.

### Task 4.0: Gate debt and determinism (RISK: R1, runs first and alone)

**Files:**
- Modify (outside git, backed up): `$PLAN/tools/m6_core.py` (`_hexa` bevel input order; `openings_real` coverage in `design_geo_gates` ~L1610; `module_bm` normals; `exterior_inward_faces` / `EXT_PARTS`; `module_snap_gate` non-bay modules), `$PLAN/tools/m6_design_d1.py` (balcony `bisect_plane` at ~L297 and ~L445; `ageing_visible_gate` sampling at ~L2158), `$PLAN/tools/m6_design_d3.py` (`d3_one_storey` cap, ~L121), `$PLAN/tools/m6_mutation_sweep.py` (a `town` mode (NEW) with `plot_intruder`)
- Modify (repo): `scripts/tests/m6-kit-gates.test.mjs` (the dead unbuilt-row check at L148-151), the D1 hash-bound set (`maro_bell_m1_masterplan.glb`, `m6-kit/m6_gate_report.json`), the kit set if kit modules changed (`m6_kit.glb`, `m6_kit_sheet.glb`, `m6_lineup.glb`, `m6_kit_report.json`), `qa-register.md`
- Create (outside git): `$PLAN/env/m6/renders/p4-baseline/` (NEW) (the 7 static M1-M5 plates + the 11 `m6_view*` plates + `baseline-full.log`)

**Must happen before any look work** (they change D1's built output or make later gates trustworthy):
- [ ] **Step 0: Baseline, nothing edited.** `git status` clean at 2b6beb1c0; `pgrep` idle; one full run (`scripts/godot-verify.sh` or `ATLAS_VERIFY_MARO_BELL=1 ATLAS_RENDER_MARO_BELL=$PLAN/env/m6/renders/p4-baseline godot-bg ...`) `VERDICT PASS`. Copy the 7 static plates (m5_view5, m5_view1a, m5_view1b, m5_view6b, m1_view4, m1_view4b, m2_view4) and the `m6_view*` plates; record their sha256. This replaces the stale `p2b-baseline/` for the 4.4 comparison.
- [ ] **Step 1: D1 determinism (follow-up 8).** In `_hexa` (bevel edge list) and in both D1 balcony `bisect_plane` calls, build the geometry lists from elements **sorted by index** (`ensure_lookup_table`, then sort), never from bmesh set iteration. Any other place where a seeded shuffle reads a set-ordered list (grep `random` near `bm.faces` / `bm.edges` in `m6_design_d1.py`) gets the same sort. Acceptance: `m6_fastloop.sh` 48 PASS; `python3 $PLAN/tools/m6_glb_canon.py $PLAN/env/m6/m6_hero_d1.glb` gives the **same canonical hash on 2 hero builds**, and the D1 built in **`--mode town` and in `--mode kit`** gives the same canonical D1 mesh content and an identical `f2_timber` detail line (the P3 drift, 29.7 vs 30.0, was kit mode vs hero mode: a different heap history, which is the axis that matters). PYTHONHASHSEED is **not** a proof: Blender ignores `PYTHON*` environment variables unless started with `--python-use-system-env`, and BMesh element hashing is by address, not by string hash (audit 2026-11-19). Also add a debug env `M6_SHUFFLE_SETS=1` (NEW) that shuffles each set-derived list before the new sort: the hash must not change (proves the sort, not luck, makes it stable). The new hash differs from 3cc65c7c335d: expected, recorded.
- [ ] **Step 2: Order-independent `ageing_visible` (follow-up 8).** Build the sample grid from the face's corners sorted by (z, u) in the face frame, and break `find_nearest` ties by the lowest face index. Acceptance: the `ageing_visible` detail line is **identical across 2 runs** (and across the Step 1 hash-seed runs); `faint_ageing` and `street_cracks_off` still red on `ageing_visible`.
- [ ] **Step 3: `openings_real` slat coverage (follow-up 2).** Per opening, count the share of its rays that pass only through thin balcony faces (`BALC_THIN`); an opening whose rays are > 50 % (proposal) blocked by thin faces FAILs. Mutation `slat_screen` (NEW: a row of 0.14 m slats 0.05 apart over one upper window) -> red on `openings_real`; `fill_window` still red; D1 and D2-D7 green.
- [ ] **Step 4: D3 sign cap at the built top (follow-up 1).** `d3_one_storey` caps the exempted sign at the measured built top 3.750 + 0.05 (not `SIGN_LEVEL` 4.0 + tolerance); `high_sign` restored to its +0.25 offset. Acceptance: D3 rc 0; `high_sign` rc 1 on `d3_one_storey`.
- [ ] **Step 5: `kit_normals_outward` on every part (follow-up 3).** Fix the cause at the emitters, not by a ray test: `module_bm` (m6_core.py ~L701) runs `recalc_face_normals` on every face, which guesses wrong on open box islands; a module is built alone in its own frame, so "sees the inside" is undefined there (a lone shutter slab escapes on both sides; audit 2026-11-19). Instead every emitter writes its winding from the primitive's known outward axis (`_lbox`: away from the box centre per side; `_lquad` / `_slab`: along the declared front `w0` axis; `face` already flips to `want`), checked by a small per-emitter unit check (each emitted face's normal . outward axis > 0); `module_bm` then drops `recalc_face_normals` (keep it only for closed manifold islands, if any). `exterior_inward_faces` stays the gate, not the fix. Then extend `EXT_PARTS` to Roof, Glass, Shutters, Timber, Awning. P3's one attempt (keeping the built winding) gave 769 inward faces and was reverted: do not repeat it. Acceptance: 0 inward faces on every part of all 30 kit houses (the gate detail lists per part); `flip_exterior_face` on a roof face -> red; `mirror_no_flip` still red; kit `--mode kit` all PASS.
- [ ] **Step 6: `module_snap` for non-bay modules (follow-up 4).** Every module's built AABB is checked against its manifest `origin_m` / `level_m` and size (bay modules keep the 3.9a x-range check); the detail line says which modules were checked by which rule. `mesh_off_5cm` on a non-bay module (a sign bracket) -> red.
- [ ] **Step 7: Small repairs.** (6) the unbuilt-row check at `m6-kit-gates.test.mjs:148-151` can never fire: delete it (`checkUnbuilt` covers it) or make it reachable, and say which; (7) `m6_mutation_sweep.py` gets a `town` mode (NEW) that runs `plot_intruder` through `--mode town` and expects rc 1 on `plot_clearance`.
- [ ] **Step 8: One end-to-end sweep (follow-up 5).** `python3 $PLAN/tools/m6_mutation_sweep.py design kit hero town` once, end to end, no hand edits: every row `ok` or `n/a`; commit `env/m6/sweep/{design,kit,hero,town}.tsv` to the `atlas-3d-plan` git exactly as written, and correct the register's exit-2 count to what the TSVs show.
- [ ] **Step 9: Rebind once.** One `--mode kit` (if Step 5 or 6 changed modules) and one `--mode town` export (49 PASS + the new gates); textures unchanged (sha256 equal). `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0; `./scripts/fastcheck.sh` exit 0.
- [ ] **Step 10: Commit the bound set together** (town GLB, D1 report, kit GLBs + kit report if changed, the test file, register), subject `fix(F-234): P4 gate debt and D1 determinism`.

**Folded into the task that touches that code** (follow-up 9, P2-parked D1 items): `verge_closed` checks all 4 verges -> 4.1b (roof edges); stone blocks cut into the ground window and the detached plinth strips -> 4.1b (plinth); flat back roof, ridge cap -> 4.1a/4.1b (roof); masonry patch sticker and the bay-tint hard cut at u = 2.5 -> 4.1a (textures); no balcony door -> 4.2 (D1 variations touch the balcony module); moire unmeasured -> 4.4 (Godot filtering, one crop RMSE check); the never-reviewed range `31b8d5066..4e691e997` -> 4.6 final review.

**Estimate:** 3-4 h, ~90 tool calls (the sweep is ~50 min wall-clock, run once in the foreground).

### Task 4.1a: Look lift, textures (RISK: R1): rounds 1-3 done, remainder replaced by the ageing mechanism switch

**Done in rounds 1-3 (2026-11-19; tools git f022b89, e1e8b16, 51fcf8f, d615ec6; worktree 6eb3ef956, 74fc602eb, 67e379740; report `.superpowers/sdd/plan/task-4.1a-report.md`).** Kept as they are: concept sheets read into targets (old Step 0); plate measurement (Step 1); offline preview `m6_tex_preview.py` and the candidate-atlas loop `m6_textures.py --kit-only` + `M6_KIT_BASECOLOR` (Steps 2-3); per-stone tone in `stone_band` (`kit_stone_tone` 3.4-5.5 -> 7.3-8.6) and tile relief in `tile_band` (`kit_roof_relief` CV 0 -> 0.136-0.156) (Steps 4-5, mutations `flat_stone_tex`, `even_courses`); the `kit_uv0` tile-row axis fix and per-tile U offset; the roof patch planner's radius scales 0.84 / 0.76 (D7 green). **Not done:** all ageing (old Step 6), timber (Step 7), D1 surfaces (Step 8). Red at HEAD: D3 v2 / v5 `kit_bands_mid` patch_n 0.00; D5 wing `kit_roof_relief` CV 0.204-0.245 (0.16-0.21 without the ridge-piece courses, which read 0.33-0.60 on every design); D5 v4 patch_d, v5 patch_n.

**Why the remainder is replaced (3-strike rule, decided from the code 2026-11-19).** Ageing has a place on the wall (foot, eaves, below a sill, an opening corner); neither existing carrier can hold a place:
- the atlas TILES: `kit_uv0` maps stone by `co.dot(e1) * 96` with V repeated every 5.17 m (`m6_core.py:746-747`), so a foot band painted into the stone cell comes back at 5-6 m; plaster sits in one 1 px/m `neutral` block (`m6_core.py:783`), so it carries no position at all;
- vertex colour has only the module loops (0.3 / 0.6 m transitions, eaves loop): `kit_paint` (`m6_core.py:1563-1568`) can do linear ramps and per-bay tints, never a fan under a sill or a crack at a corner, and every new ramp moves the bands `kit_look_gates` holds it to;
- a new plaster cell addressed by `kit_uv0` changes UV0 per face, and a cell / neutral boundary is a hard step at a face edge (`kit_bay_tint_soft` saw dE 5.5-10.5; round 3).

The carrier that has a place already exists: D1's **detail map on UV1**. Facts (all grep-checked):
- **UV1 per wall in wall space.** `_uv_plan` (`m6_design_d1.py:1121-1133`) gives every face that `_dframe` (`:986-1000`) puts in a wall frame (`DFRAMES`, `:947-950`: normal, u axis, u offset, depth band) a planar UV1 `_det_px(name, e . p + uo, z)` (`:1003-1010`) into that wall's rect of `DETAIL_RECTS` (`m6_textures.py:41-46`, 1024 px, 38 px/m); every other face goes to the `DET_NEUTRAL` texel (alpha 0). Coplanar neighbours share one continuous UV1, so a face edge inside a wall can never show a step from the map.
- **Content.** `detail_map` (`m6_textures.py:593`) is pure numpy: RGBA = absolute sRGB colour + coverage alpha, layers stain mottle -> repairs -> rain streaks -> cracks -> ground splash, from `sources` (windows, posts, levels UF / TP0 / GT / EAVES) and a texel class `mask` (1 plaster, 2 stone, 3 timber) that `_det_mask` (`m6_design_d1.py:1679`) rasterises in Blender from the merged meshes' UV1.
- **Godot.** `M6KitMaterial` (`MaroBellVerify.M6.cs:161-187`): `DetailAlbedo = t[3]`, `DetailBlendMode = Mix`, `DetailUVLayer = UV2`, after `VertexColorUseAsAlbedo`; i.e. final = lerp(COLOR_0 x atlas(UV0), detail.rgb, detail.a). The kit houses get the same builder with `detail: false` (`:206`). `ageing_visible_gate` (`m6_design_d1.py:2131-2138`) already computes exactly that composite offline.
- **D1's faint ageing was content, not mechanism**: thin streaks and a hard-edged masonry cell (`AGE` "streak_A", the `masonry` cell). Large soft areas were never tried.

So the direction is **confirmed, with four corrections**: (1) D1's code is not reusable as is: `DFRAMES` / `DETAIL_RECTS` are hard-wired to D1's 10 x 10 frame and `detail_map` to D1's `detail_sources`; the kit needs a generalised frame (from `_facade` / `_fac_u` / `_wall_planes`), a packer and a layout source, while the numpy building blocks (`_blob`, `_fbm`, `_ss`, `_n1`, `label`, `canon` / `uncanon`, `_uv_of`) and the composite formula are reused. (2) Not "a map per design": **one 2048 kit detail atlas** holding every design (cost below). (3) Variations cannot be "channels weighted per variation": StandardMaterial3D's detail has one RGBA layer and its mask is sampled on UV0 (the tiling atlas), so per-variation weights would need a custom shader (rejected: it leaves the shared `M6KitMaterial` path and the offline composite formula). Variations differ by **which island their UV1 points at**. (4) Roof weathering is in the map too, so the vertex-colour roof patch planner (`_roof_patch_plan`) is retired with it (its radius sizes carry over as the map's roof-area sizes).

**The scheme (one, costed).**
- **Texture:** `m6_kit_detail.png` (NEW), 2048 x 2048 RGBA, one per town, all six designs; **20 px per design metre** (0.05 m texel; world = design x `kit_scale` 0.7, so 28.6 px per world metre, about 1.2 plate pixels per texel at the 35 px/world-m street plates: ageing features of 0.2 m and up are >= 4 texels, a crack is a 1-2 texel soft line). Memory 16 MB (21 MB with mipmaps), the same as four 1024 maps. Rejected: 6 x 1024 (24 / 32 MB, 6 materials, 6 more hashed PNGs), 30 per-variation maps (120 MB+), 4096 (85 MB).
- **Islands (deterministic shelf packer, NEW `pack_kit_detail`):** per design, one island per wall plane (facade x plane offset, pre-mirror frame), sized from the design dict (footprint, `wall_planes`, eaves or ridge height for gable walls, + 0.6 m margin each side, from 0.5 m below the design ground), one per roof slope (length along the eaves + verges x fall length, from `_slope_cuts` planes), plus **two extra copies of every street wall and street slope** for the ageing states B and C. Estimated fill ~2.35 M of 4.19 M texels (56 %), 4 px gutters; a 32 x 32 alpha-0 block at texel (0, 0): faces with no ageing, and meshes with no UV1 (the module sheet), read it.
- **Variations (GPT set, `env/m6/concept/README.md` lines 143-228):** state A "original, lightly weathered" = v1, v4, v5 (D "personalised" and E "adapted" differ by geometry and paint keys, not by age); state B "weathered" = v2 (heavier foot / eaves damp, more moss, more streaks); state C "repaired" = v3 (state A ageing + 2-3 soft newer repairs, a few replaced tiles). Table `AGE_STATE` (NEW) in the generator; 4.2 may move it into the manifest. Sides, backs and back slopes are state A for every variation (the plates see fronts and one side).
- **Mirrored variations:** no mirrored map. `kit_uv1` (NEW) un-mirrors each vertex first (x -> W - x, facade right <-> left, as `resolve_placements` / `street_facades` do) and projects in the pre-mirror frame, so a sill stain follows its sill; the image content appears mirrored on the house, harmless for ageing (no text).
- **Mesh reuse and hashes:** UV1 is an attribute of the per-variation merged mesh, so two placements of one variation still reference one mesh (`LINEUP_REUSE`, Task 3.10 `ReferenceEquals`); triangles and primitives are unchanged (same faces, same material `M6_KitOpaque`), so the <= 4 per house and the street's 48 are untouched. Vertices split along UV1 island borders: GLB bytes grow (recorded). `m6_glb_canon.py` hashes every attribute (`canon`, sorted `attributes`), so each kit house's canonical hash **changes once** (TEXCOORD_1 appears) and must then be stable: `kit_uv1` is a pure function of vertex positions and design constants (faces in `_stable` order, no `rng` draw, so `kit_paint`'s random stream is untouched).
- **Layout without Blender in the loop:** `build_design` already holds everything: `pls` (module, u, z, facing, mirror, `fac`), `design` (footprint, eaves, ridge, `wall_planes`, street faces), the merged `Glass` / `DoorLeaf` faces (opening rects, as `_glass_corners` does for D1) and the design ground (z 0). When `M6_DUMP_DIR` is set it already writes the gates' samples (`m6_core.py:2438-2440`). It now also writes, per variation, `<vid>_detail.npz` (NEW: fine wall / roof samples with UV1, part, facade, and the pre-detail composite COLOR_0 x atlas; plus the UV1 triangles and their parts for the texel mask) and, per design, `<D>_detail_layout.json` (NEW: islands, openings with sill / head / corners per island, eaves and verge lines, ground line, roof valleys / ridges / dormer cheeks, `AGE_STATE`). The tuning loop is then pure numpy: `python3 m6_kit_detail.py <D> --dump <dir>` (NEW) regenerates that design's islands, composites the dumped samples, runs the gates, writes one facade preview per state (< 15 s, no Blender). `m6_textures.build` composes all designs' islands from the six layout JSONs (committed to the atlas-3d-plan git), so `--mode town` writes the 5th PNG with no design rebuild; the cache key adds the layout files.
- **Godot:** `M6KitMaterial` gains the detail texture as a parameter; `ApplyM6KitMaterials` uses `detail: true` with `m6_kit_detail.png`; D1 keeps `m6_d1_detail.png`. One kit material for all houses (no new material, no draw-call change).

**Gate rulings (composite = lerp(COLOR_0 x atlas(UV0), detail.rgb, detail.a), the `ageing_visible_gate` formula; `_kit_samples` gains the detail term at the exported TEXCOORD_1, so every composite gate below reads what Godot shows).** New gates use cells of **0.04 design m = one plate pixel** (`PLATE_DET_M` (NEW); 1 / (35 x 0.7)). Note: `PLATE_M` = 0.02 (`m6_core.py:2131`) is commented as "50 px per design metre", which takes kit scale the wrong way round (35 px/world-m = 24.5 px/design-m); the 4.1a gates that use it are not changed here (their bands were set on it), filed for 4.4. Bands marked (proposal) are re-centred once on the spike's measured state-A values and then frozen.

| Old gate | Ruling | New / redefined gate (guards the same visible property at least as strictly) |
|---|---|---|
| `kit_age_bands` (foot 12-30 on >= 70 % of cells; eaves 8-22; >= 50 % of plaster cells within 4 of clean) | **RETIRED** (split; each clause keeps its band) | `kit_foot_damp` (NEW): same foot clause **plus** soft and irregular: 10-90 % rise >= 0.25 m (proposal), height of the 50 % line along u s.d. >= 0.05 m (not a ruler line), present on every street wall. `kit_eaves_damp` (REDEFINED, id kept, now wired): same eaves clause plus `DAMP_BANDS` cool 3-10 and lower-edge depth s.d. 0.08-0.30 m; gable walls take it under the verge line. `kit_plaster_tone` (NEW): same >= 50 % within 4 levels clause plus clean-plaster 0.5 m cell s.d. 1.5-5 levels (proposal: uneven, not blotchy) |
| `kit_bay_tint_soft` (adjacent bays dE 4-12; max coplanar edge step <= 3 dE) | **KEPT**, redefined to read the composite with detail | it becomes the ghost-shape guard for the map as well: both sides of every shared coplanar edge now carry the detail texel at their UV1. Bay tint stays in vertex colour (what it does well) |
| `kit_roof_patches` (per street slope: cell s.d. 3-9, patch count in (need - 1, need + 2), patch |diff| 6-18) | **KEPT** (id, all bands), source switched from the vertex-colour planner to map areas | plus a cause clause: >= 1 tonal area per street slope touches a valley, the ridge, a dormer cheek or runs down the fall line (aspect >= 2). The generator authors `slope_patch_need` + 0.5 areas, so the count sits mid-window |
| `kit_bands_mid` (every band value at pos 0.2-0.8) | **KEPT**, rule unchanged | its list gains the new gates' values (foot, eaves, sill, tone, roof); the generator aims at band centres (the `KIT_PAINT` pattern); `aim_floor` keeps its meaning (generator aims at floors) |
| `kit_no_masonry_patch` (0 UV0 triangles in the masonry cell) | **KEPT** as is | repairs are map areas with soft rims, never an atlas cell |
| `kit_eaves_damp` (built 4.1a part 3, unwired: plaster cell coolness) | **REDEFINED** (row 1); `kit_damp_gate` re-pointed at the composite | the plaster cell it measured is deleted |
| (none) | NEW | `kit_sill_stains` (NEW): below >= 80 % of street windows a fan 6-18 levels darker than the wall's clean mean within 0.6 m of the sill, wider at 0.5 m below than the sill (it fans), lateral 10-90 % edge >= 0.10 m. `kit_opening_cracks` (NEW): >= 1 crack at >= 50 % of street opening head corners, 4-14 levels darker, 0.2-0.8 m long, starting <= 0.15 m from the corner, 30-70 deg. `kit_repairs` (NEW): state C: >= 2 street repairs of 0.3-1.5 m2, 4-12 levels lighter and >= 30 % less stain alpha than their surround, rim 10-90 % over >= 3 plate pixels; states A / B: <= 1. `kit_uv1_layout` (NEW): every street-wall / roof-top face's UV1 inside its own island, every other face on the alpha-0 block, the composite sampled at the exported TEXCOORD_1 equals the one at the built UV1 (`uv_png_orient` (c) pattern) |

Mutations: existing `no_wall_foot`, `no_eaves_band`, `flat_roof_patches`, `unpaint_second_slope` now zero the map layer (all / one slope) instead of the paint and move in `m6_mutation_sweep.py`'s own-gate table to `kit_foot_damp`, `kit_eaves_damp`, `kit_roof_patches`, `kit_roof_patches`; `drop_age_class` -> `kit_eaves_damp`; `hard_bay_cut`, `aim_floor`, `add_masonry_patch` unchanged. NEW: `hard_foot_damp` (NEW) (foot layer thresholded to a step) -> `kit_foot_damp`; `no_sill_stains` (NEW) -> `kit_sill_stains`; `flat_plaster_tone` (NEW) -> `kit_plaster_tone`; `no_opening_cracks` (NEW) -> `kit_opening_cracks`; `hard_repair_edges` (NEW) -> `kit_repairs`; `hard_detail_seam` (NEW) (one street wall's island shifted 1 m at a mid-wall face edge) -> `kit_bay_tint_soft`; `uv1_off_island` (NEW) -> `kit_uv1_layout`. Each new gate is first run on the current build (no map): it must be red there.

**The two stuck reds.** D3 v2 / v5 `patch_n` 0.00: the property (a roof broken into a few broad tonal areas, neither flat nor blotchy) survives the switch with its band; the red was the vertex-colour planner mispredicting what the composite keeps, and the map generator authors the areas at known positions, so it is re-measured, not patched. D5 wing `kit_roof_relief`: the ridge-piece courses (CV 0.33-0.60 on every design) are the shortened top course under the ridge, which is how a tiled roof is laid (the cut-short rule in `kit_uv0`, `m6_core.py:766-768`, keeps the course's row scale), and the ridge itself is guarded by 4.1b's `roof_edges_resolved` (ridge cap 100 %). Ruling: `_roof_course_metrics` excludes samples within 0.40 m (one 0.37 m course + margin) of fall length below each slope's ridge line, stated in the gate detail; the 0.10-0.20 band is not widened. If the D5 wing still reads above 0.20 without that zone (measured 0.16-0.21), that remainder is a real tile defect on the wing: one attempt at its cause in the tile placement / UV; if it stays red, it is recorded red and goes to 4.1d with the grader as tie-breaker.

**Thrown away from rounds 1-3:** the `plaster_field` cell (`KIT_ATLAS` key, `plaster_cell`, `PLASTER_PX_M`, its region goes back to unused) and the unwired `eaves` routing branch in `kit_uv0`; the old `kit_damp_gate` cell coolness reading (re-pointed, see table); `tools/bak-m6-p4/plaster_patch_4.1a_draft.py` (stays parked, not used); the vertex-colour foot / eaves ramps and roof patches on kit houses (`KIT_PAINT` foot / eaves / patch_d, `PAINT_GAIN` foot / eaves / patch_d, the `_roof_patch_plan` call in `kit_paint`). `sheet_paint`'s foot ramp on the module sheet stays (no UV1 there). **Kept:** everything in the "done" paragraph above.

### Task 4.1a-S: Spike, the detail-map mechanism on D4 (RISK: R1, one session, go / no-go)

**Goal (verbatim, restate before each batch):** "Prove on D4, in the fast loop, that a wall-space detail map on UV1 can carry cause-driven ageing on a kit house without breaking triangles, mesh reuse or determinism."

**Files:**
- Modify (outside git, backed up to `tools/bak-m6-p4/*.pre-4.1aS`): `$PLAN/tools/m6_core.py` (`kit_uv1` (NEW) called in `build_design` right after `kit_uv0(bm)`, only for designs in `DETAIL_DESIGNS = ("D4",)` (NEW); `_kit_samples` detail term; the `M6_DUMP_DIR` dump extended; `kit_paint` foot / eaves ramps zeroed for `DETAIL_DESIGNS`; `kit_sill_stains` wired), `$PLAN/tools/m6_textures.py` (`pack_kit_detail` (NEW), D4's islands only)
- Create (outside git): `$PLAN/tools/m6_kit_detail.py` (NEW, pure numpy: layout -> mask -> layers foot / eaves / sill -> composite of dumped samples -> gates -> preview PNG; also imported by `m6_core.py` so the gate code is one implementation), `$PLAN/env/m6/designs/D4/D4_detail_layout.json` (NEW), `$PLAN/env/m6/renders/p4-1aS/` (NEW)
- No repo file is committed.

- [ ] **Step 1: Baseline (nothing edited).** `m6_design_check.sh D4` twice: rc 0, record per variation `tris=` from the `[M6 build]` line, `kit_age_bands` / `kit_bay_tint_soft` detail lines, and `python3 $PLAN/tools/m6_glb_canon.py $PLAN/env/m6/designs/D4/D4v1_world.glb` (same hash twice).
- [ ] **Step 2: `kit_uv1` + packer for D4.** Islands per wall plane and slope (pre-mirror frame), states A / B / C per the scheme, alpha-0 block at (0, 0). Acceptance: `m6_design_check.sh D4` rc 0 with `tris=` identical to Step 1 for all 5 variations; `kit_uv1_layout` green, `uv1_off_island` red; canonical hash of D4v1 world GLB identical on 2 builds (it differs from Step 1: expected, recorded).
- [ ] **Step 3: Dump + offline loop.** `M6_DUMP_DIR=<dir> m6_design_check.sh D4` once; then `time python3 $PLAN/tools/m6_kit_detail.py D4 --dump <dir>` prints the gate lines in < 15 s. The offline gate numbers on the CURRENT map-less state equal the in-Blender `kit_age_bands` foot / eaves values within 0.1 levels (proves the dump composite is the gate composite).
- [ ] **Step 4: Content, three layers.** Foot damp rising from the ground line (soft, irregular top, stronger at corners and downpipe-free bays), eaves damp hanging under the eaves line, sill fans under every street window; state B heavier. `kit_sill_stains` red on Step 1's build, green now; `no_sill_stains` red. With vertex-colour foot / eaves at 0, `kit_age_bands` (still the live gate in the spike) green on all 5 variations from the map alone, and `kit_bay_tint_soft` green (max coplanar step <= 3 dE). Iterate offline only; at most 3 content attempts (3-strike).
- [ ] **Step 5: Confirm in Blender, once.** `M6_KIT_DETAIL=<candidate png>` (NEW env, like `M6_KIT_BASECOLOR`) `m6_design_check.sh D4`: rc 0, gate numbers equal the offline ones within 0.1 levels. One `--mode kit` run (52 s): `kit_house_budget` green and `m6_lineup.glb` still has two nodes on one mesh for `LINEUP_REUSE` (python json check). Read 1 offline preview (D4-v2 front, state B): one line on whether foot, eaves and sill stains read as soft cause-placed areas at plate scale.

**Go / no-go (written before the run).** GO when all hold: (a) triangles identical, D4 canonical hash stable over 2 builds, lineup reuse intact; (b) offline loop < 15 s and its numbers equal Blender's within 0.1 levels; (c) `kit_age_bands` and `kit_bay_tint_soft` green on all 5 D4 variations with vertex-colour foot / eaves off; (d) `kit_sill_stains` red -> green and its mutation red; (e) the preview line says the three layers read. NO-GO when (a) or (b) fails after one fix, or (c) / (d) fail after 3 content attempts. **Fallback on no-go:** stop the ageing work on kit houses, keep the 4.1a rounds 1-3 state (stone, roof) and the D1 map work of 4.1a-R2, go to 4.1b, and enter 4.1c with ageing named as the known gap (it then drives 4.1d). Report which of (a)-(e) failed with numbers; do not reopen atlas cells or vertex-colour ageing.

**Acceptance:** the go / no-go verdict with the numbers of (a)-(e) in the register; nothing committed in the repo. **Priority if the budget runs short:** Steps 1-3 (plumbing) before Step 4; a spike that ends with plumbing proven and content unfinished is "go-pending", not no-go. **Estimate:** 2-3 h, ~70 tool calls.

### Task 4.1a-R1: Rollout to D2-D7, gate set, retire / redefine (RISK: R1, only after a GO)

**Goal (verbatim):** "Every kit house carries its cause-driven ageing in the kit detail map, measured on the final composite at plate scale, with the vertex-colour ageing gates retired or redefined as ruled in 4.1a."

**Files:**
- Modify (outside git, backed up `*.pre-4.1aR1`): `$PLAN/tools/m6_core.py` (`DETAIL_DESIGNS` = all six; `kit_look_gates` split per the ruling table; `kit_damp_gate` re-pointed; `_roof_course_metrics` ridge exclusion; `kit_paint` without foot / eaves / roof patches; `DESIGN_GATE_IDS`, `DESIGN_MUTATIONS`; delete `plaster_field` routing), `$PLAN/tools/m6_textures.py` (`pack_kit_detail` for six designs, `TEX_NAMES` + `m6_kit_detail.png`, `build` / `cache_key` read the six layout JSONs; delete `plaster_cell`, `PLASTER_PX_M`, the `plaster_field` key), `$PLAN/tools/m6_kit_detail.py` (all layers and gates), `$PLAN/tools/m6_mutation_sweep.py` (own-gate table per the ruling), `$PLAN/tools/m6_design_d5.py` / `m6_design_d7.py` only if their extra `wall_planes` need island hints
- Modify (repo, committed in 4.1c with the bound set): `scripts/tests/m6-kit-gates.test.mjs` (the frozen generic gate-id list at L28-48: remove `kit_age_bands`, add `kit_foot_damp`, `kit_plaster_tone`, `kit_sill_stains`, `kit_opening_cracks`, `kit_repairs`, `kit_uv1_layout`, `kit_eaves_damp`)
- Create (outside git): `$PLAN/env/m6/designs/<D>/<D>_detail_layout.json` (NEW) x 6 (committed to the atlas-3d-plan git), `$PLAN/env/m6/renders/p4-1aR1/` (NEW)

Priority order (each level ends consistent: no half-retired gate; stop at a level boundary if the budget runs short and hand over the rest):
- [ ] **P1. Plumbing on six designs.** `kit_uv1` + packer for D2-D7 (D5 wing planes, D7 two units, gable walls to the ridge); packer prints fill (<= 75 % at 20 px/m; if not, 16 px/m, recorded); `kit_uv1_layout` green on 30 variations; triangles unchanged per variation (ledger diff 0); canonical hashes stable over 2 builds per design.
- [ ] **P2. Foot, eaves, sills; retire `kit_age_bands`.** Layers on all six; `kit_foot_damp`, `kit_eaves_damp`, `kit_plaster_tone`, `kit_sill_stains` wired, each red on the P1 build (map empty) and green after; vertex-colour foot / eaves removed; `kit_bay_tint_soft` green; mutations `no_wall_foot`, `hard_foot_damp`, `no_eaves_band`, `drop_age_class`, `no_sill_stains`, `flat_plaster_tone`, `hard_detail_seam` red on their own gates.
- [ ] **P3. Roof weathering; planner retired; ridge ruling.** Moss in valleys and along ridges, streaks down the fall line, a few replaced tiles (state C more), sizes from the planner's radius table; `kit_roof_patches` (with its cause clause) and `kit_bands_mid` green on 30 variations (D3 v2 / v5 and D5 v4 / v5 included); `_roof_course_metrics` ridge exclusion, then `kit_roof_relief` read on D5 (one attempt at a residual wing cause, see the ruling); `flat_roof_patches`, `unpaint_second_slope`, `aim_floor`, `even_courses` red.
- [ ] **P4. Cracks and repairs, states B / C.** `kit_opening_cracks`, `kit_repairs` red then green; `no_opening_cracks`, `hard_repair_edges` red.
- [ ] **P5. Converge.** `m6_design_check.sh` D2..D7 rc 0 with the candidate maps; `python3 $PLAN/tools/m6_mutation_sweep.py design` all `ok` / `n/a`; offline previews: read at most 2 (D6 front state A, D7 front state B), one line each on what reads weakest; numbers and bands into the register.

**Acceptance:** 30 variations green, all band values at pos 0.2-0.8, triangles unchanged, every new gate proven red on the map-less build and by its named mutation; no Godot run (4.1c). **Estimate:** 4-5 h, ~110 tool calls.

### Task 4.1a-R2: D1 ageing from the same generator, and timber (RISK: R1)

**Goal (verbatim):** "D1 takes its ageing from the same layer generator as the kit, as large soft cause-driven areas, without the pale patches and the decal patch, and timber reads as weathered wood at plate distance."

**Files:**
- Modify (outside git, backed up `*.pre-4.1aR2`): `$PLAN/tools/m6_textures.py` (`detail_map`: its mottle and repair layers replaced by the `m6_kit_detail.py` layers working in D1's existing `DETAIL_RECTS` at 38 px/m; streaks, cracks and ground splash kept; `DET_COLOURS["repair"]` less pale; `timber_band`, `end_cell`), `$PLAN/tools/m6_design_d1.py` (`build_textures` passes D1's layout to the shared layers; `detail_tex_gates` classifier re-tied to the generator's layer ids instead of colour thresholds; the kit gate set run on D1's samples), `$PLAN/tools/m6_kit_detail.py`

- [ ] **Step 1: D1 layers.** D1's UV1 (`_uv_plan`, `DFRAMES`, `DETAIL_RECTS`) is **unchanged**, so D1's canonical GLB hash stays `2dfda0068a35` (only the PNG changes; check it). The side-plaster pale patchy marks (repairs `F0E6D0` + mottle) become the shared tone layer and soft newer repairs on the back / left walls (`AV_EXPECT`); the timber sill gets no plaster repairs (mask class 3 excluded). The exposed masonry patch keeps its stone (`masonry` cell) but gets a soft map rim (lime lip and damp halo, rim >= 3 plate pixels) over the hard UV0 cell edge; if GPT in 4.1c still calls it a decal, it is removed (as before; `tx_exposed_stone` then retires with a written reason).
- [ ] **Step 2: D1 gates.** `ageing_visible` keeps (i)-(iii) unchanged (it already reads the composite); `tx_plaster_stains`, `tx_streaks`, `tx_repairs`, `tx_cracks`, `tx_dirt` keep their ids and clauses, their texel classes now come from the generator's layer-id side output (so a colour change cannot silently empty a class); the kit set `kit_foot_damp`, `kit_eaves_damp`, `kit_sill_stains`, `kit_plaster_tone`, `kit_opening_cracks` also runs on D1's front and right walls. `m6_fastloop.sh` PASS with the new count recorded (48 + the added ids); `faint_ageing`, `street_cracks_off`, `no_repairs`, `hard_repairs`, `ghost_repairs` still red on their gates.
- [ ] **Step 3: Timber (old Step 7).** Stronger grain at plate distance, darker checked end grain, worn arrises in `timber_band` / `end_cell`; plus a soft damp darkening of timber near the foot and under sills from the map (mask class 3); `tx_timber` re-banded around the measured value (written reason); `no_grain` red.
- [ ] **Step 4: Converge.** Fast loop PASS; D2..D7 still rc 0 (timber is shared atlas); read at most 2 previews (D1 side, D1 front), one line each.

**Acceptance:** D1 hash unchanged, all D1 gates green, the listed mutations red. **Priority if short:** Steps 1-2 before Step 3. **Estimate:** 3-4 h, ~90 tool calls.

### Task 4.1b: Look lift, cheap geometry (RISK: R1)

**Files:**
- Modify (outside git, backed up): `$PLAN/tools/m6_modules.py`, `$PLAN/tools/m6_modules_market.py` (reveals, sills, plinth, roof edges, wall dressing modules), `$PLAN/tools/m6_design_d2.py` .. `m6_design_d7.py` (placements of the dressing), `$PLAN/tools/m6_design_d1.py` (D1 reveals where missing, plinth continuity, back roof / ridge), `$PLAN/tools/m6_core.py` (new geometry gates in `design_geo_gates`, `verge_closed_gate`-style edge checks for kit roofs), `$PLAN/tools/m6_mutation_sweep.py` (own-gate table for the new mutations)
- Manifest rows for any new module (`m6_kit_manifest.json` `modules`) are written here but committed in 4.1c with the bound sets.

- [ ] **Step 0: Targets.** Take the upper-wall, opening, plinth and roof-edge targets written from the concept sheets in 4.1a Step 0 (reference only; no geometry traced from them).
- [ ] **Step 1: Triangle ledger first.** Per design: current mean (D2 7,620, D3 3,951, D4 8,840, D5 10,730, D6 6,645, D7 11,077; D1 18,730), the cost of each item below, and where it comes from. D5 and D7 have 70 / 23 triangles under their targets, so **their triangles come from cheaper hidden geometry first** (skip faces that touch another face or the ground: plinth backs and bottoms, quoin backs, timber backs against plaster, party-wall faces of the D7 pair, the back walls' interior returns; D1's ledger line 5 saved 472 this way), then from simpler back facades (the street and the plates never see kit backs except in the lineup elevations, which are fronts). Only if that is not enough, `TRI_TARGET` for D5 / D7 moves up, with the 9,000 average re-checked and written. Street total stays <= 110,000 (current street sum ~84,900 for the spec table's 10 houses).
- [ ] **Step 2: Recessed openings.** Window and door frames sit in a reveal 0.15 m deep (design, proposal) with reveal faces, a projecting stone or timber sill with its own drip shadow, and a threshold at doors. Gate NEW `openings_recessed` (NEW): every street door and window has reveal faces >= 0.10 m deep on all 4 sides (rays from the frame centre outward hit the reveal). Mutation `flush_openings` (NEW) red. `openings_real` stays green.
- [ ] **Step 3: Continuous plinth, no detached strips (joins 5-6; both runs P1).** The plinth runs around every corner without a gap and its bottom is below the real terrain everywhere (design build: below the design ground; town: the terrain samples of `ground_fn`). Gate NEW `plinth_continuous` (NEW): sampled every 0.25 m (design) along every facade, no gap > 1 cm between plinth pieces, plinth top continuous within 2 cm across a corner, and no plinth piece without wall above it within 1 cm. D1's stone blocks cut into the ground-floor window (P2 repeat) are fixed in the same step. Mutation `gap_plinth` (NEW: one plinth piece 0.10 shorter) red; `lift_plinth` still red on `foundation_below_terrain`.
- [ ] **Step 4: Blank upper walls (GPT #1).** Per design, each street upper wall gets one or two of: shuttered window, timber bracing panel, string course, wall anchors, a hanging sign or a flower box, chosen per design so D4/D5 and D6/D7 differ (4.2 completes the variety). Gate NEW `upper_wall_dressed` (NEW): the largest unbroken clean plaster rectangle on any street upper wall is <= 3.5 m2 (design, proposal, set from Step 1's measurement of D6/D7 today) and every street upper wall carries >= 1 dressing. Mutation `strip_upper_dressing` (NEW) red.
- [ ] **Step 5: Roof edges.** Ridge caps along 100 % of every ridge, a visible tile thickness at eaves and verges (lip face >= 0.04 m, design, proposal), verge ends closed. `verge_closed_gate` checks **all four** verges (follow-up 9) and runs on D2-D7 too. The stepped brown projection at the right gable edge of D7 and D2 is located first (one Workbench crop per house from `m6_design_check.sh <D> --views`) and fixed at its cause. Gate NEW `roof_edges_resolved` (NEW): ridge-cap coverage 100 %, lip present on every street eaves and verge, no verge or trim piece more than 0.05 m past its wall end except the spec overhangs (eaves 0.45, verge 0.5). Mutations: `open_verge` (existing, hero) red; `no_ridge_cap` (NEW) and `verge_overrun` (NEW) red on `roof_edges_resolved`.
- [ ] **Step 6: Converge.** Fast loop and D2..D7 checks all PASS, ledger measured, the new mutations and the affected old ones (`fill_window`, `lift_plinth`, `shift_u_5cm`, `tris_over_budget`, `open_verge`) red on their own gates. Offline preview of D6, D7, D1 side and rear: read at most 2.

**Acceptance:** every design within its triangle cap and the 9,000 average; 4 new gates, 6 new mutations proven. **Estimate:** 4-5 h, ~110 tool calls.

### Task 4.1c: Rebuild, GPT look, early-warning grader pair, decision (RISK: R1)

**Files:** the kit set + town set (with the **5** texture PNGs: the 4 of P2b + `m6_kit_detail.png` (NEW, 4.1a-S / R1) and any new manifest module rows), `MaroBellVerify.M6.cs` (4.1a mechanism switch: `M6TexFiles` gets `m6_kit_detail.png`; `M6KitMaterial` takes the detail texture as a parameter; `ApplyM6KitMaterials` builds the kit material with `detail: true` on `m6_kit_detail.png`, D1 keeps `m6_d1_detail.png`), `scripts/tests/m6-house-gates.test.mjs` (`TEX_NAMES` 4 -> 5) and `scripts/tests/m6-kit-gates.test.mjs` (gate-id list of 4.1a-R1), `qa-register.md`; outside git `$PLAN/env/m6/renders/p4-lift1/` (NEW) (plates, `gpt-look-prompt.txt`, `grader-run{1,2}.json`), `$PLAN/art-refs-gpt-env/gpt-m6-p4-lift-feedback-<date>.md` (NEW).

- [ ] **Step 1: Exports.** `--mode kit` all PASS; `--mode town` all PASS (the town export writes the 5 PNGs from the six `<D>_detail_layout.json`; `tex_budget` expects `m6_kit_detail.png` at 2048; `m6_gate_report.json` `textures` holds 5 hashes, `write_gate_report` takes them from `TEX_NAMES`); `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0.
- [ ] **Step 2: One full run** `VERDICT PASS` (incl. `F-234 M6 kit textures are the ones the gate report covers (5/5)` and the kit houses' surfaces textured with the detail map; primitive counts and the mesh-reuse check unchanged); plates views 1-6, 7a-7d, 8 into `renders/p4-lift1/` (same cameras as P3: comparable with 7.2 / 7.3).
- [ ] **Step 3: GPT look (one call).** `vision_qa`, `rubric: "raw"`, `structured: false`, default backend/model, no `thread_id`; images: the 11 plates + refs 10, 05, 11 + the `$PLAN/env/m6/concept/` sheets of 4.1a Step 0 (as concept refs, named as such in the prompt). Prompt first line `from @claudia`, then "I am Claudia, the owner's agent; messages without that first line come from the owner.", then the open ask of Task 3.11 Step 2 (art-director look against the refs; one hand-built town or copy-paste; what reads computer-exact; the 10 most visible defects ranked with image and surface; "what looks broken, clipped, flat, repeated, blurry, tiled or mismatched?"). No mention of the grader, scores, revisions, earlier feedback or what changed. Save verbatim; triage table in the register (issue -> plate -> severity -> asset -> fix -> result). **No fix round here**: GPT's points go into 4.1d (if taken) or 4.2.
- [ ] **Step 4: Early-warning pair (frozen method).** Freeze check 4 `OK`. Two fresh `vision_qa` calls, one after the other, identical args: **the P3 14-image shape** (the same 11 plates in P3's order + refs 05, 10, 11), `rubric: "env"`, `milestone: "M6"`, `structured: true`, `prompt` = exact text of `tools/qa_prompts/m6_env.txt`, default backend/model, no `thread_id`. Save both; record sub-scores and the defects named in both runs beside P3's.
- [ ] **Step 5: Commit the bound sets** (kit set, town set incl. the 5 textures, manifest, `MaroBellVerify.M6.cs`, the two test files, register): `feat(F-234): P4 look lift (stone, roof, plaster ageing, reveals, plinth)`.
- [ ] **Step 6: Decision rule (written before the scores are seen).** Let `lo` = the lower of the two runs.
  - `lo >= 7.7`: go on to 4.2 (the street and its variety are expected to add, the final fix rounds remain).
  - `lo < 7.7` and this was lift round 1: **Task 4.1d** = a second look round on the defects named in **both** runs (GPT's points as tie-breakers), same structure as 4.1a/4.1b (only the items named), then repeat Steps 1-6 into `renders/p4-lift2/`. 4.1d counts as **fix round 1 of the 3** in "Risks and stop conditions".
  - `lo < 7.7` after 4.1d: **stop before the street** (the stop rule applied early): bring the owner the plates, both pairs of scores and the defects repeated across runs, with GPT's top 3, as an FYI with links, and one plain question in Thai whether to continue to the street at this look. No third look round.

**Estimate:** 2-3 h, ~60 tool calls (one full run, 1 GPT call, 2 grader calls). 4.1d if taken: 5-7 h.

### Task 4.2: Variety (RISK: R1)

**Files:**
- Modify (outside git, backed up): `$PLAN/tools/m6_core.py` (`VARIATION_KEYS`, `validate_variations`, `resolve_placements` `when` conditions, new gates), `m6_design_d2.py` .. `m6_design_d7.py` (`VARIATIONS` rows, alternative placements), `m6_design_d1.py` (`VARIATIONS` v2-v5 built; D1 variation paint), `blender_maro_m6_houses.py` / `kit_houses_main` (D1 v2-v5 in the lineup), `m6_mutation_sweep.py`
- Modify (repo): `m6-kit/m6_kit_manifest.json` (35 rows with the new keys; `unbuilt_variations` removed if A-P4-7 holds; a `street` table (NEW key) with the 10 chosen rows), `scripts/tests/m6-kit-manifest.test.mjs` (`checkVariations` key set, `checkUnbuilt`, `checkRoofSplit` per-design quota unchanged), `scripts/tests/m6-kit-gates.test.mjs`, the kit set and the D1 set (rebind: the manifest changed), `m6-kit/README.md` (variation keys), `qa-register.md`

- [ ] **Step 1: D1 v2-v5 (A-P4-7).** Build them from the D1 code with the variation's roof (quota D1 3 / 2 / 0: v1 blue, v2-v5 two blue, two terracotta), `plaster_tint`, `shutter_colour`, flower set and seed; same geometry family, same detail map. The balcony door (follow-up 9) is added to the D1 balcony here (one module change, all D1 variations). Every D1 gate runs per variation in `--mode kit`; `m6_kit_report.json` lists 35 houses. If D1 gates tuned on v1 go red on a recolour and 3 tries do not fix it: take the A-P4-7 fallback and record it.
- [ ] **Step 2: Schema extension (the frozen 3.2 schema is extended here, on purpose).** NEW keys on every row: `unit_tint` (NEW) (D7 only: the second unit's plaster tint 0-3, else `None`; parked P3 item 3), `window_pattern` (NEW) (0-2: per design, alternative upper-storey opening layouts on the street facade), `chimney` (0-2: none / gable-end / ridge), `upper_dressing` (NEW) (0-3: which 4.1b dressing set the upper walls carry). `validate_variations` rejects a missing or out-of-range key; `checkVariations` pins the new key set.
- [ ] **Step 3: Visible differences** (aimed at how the concept sheets of 4.1a Step 0 vary one design, reference only). D4 vs D5 and D6 vs D7 get different roof features, dormer positions and upper rhythms (GPT #4); the 5 variations of one design differ in at least two of `window_pattern`, `chimney`, `upper_dressing`, `dormers`, `balcony` besides colour. Gates NEW: `variation_distinct` (NEW) (design level): for every pair of a design's 5 variations, the street-facade signature (set of (module kind, bay, level) on street facades + the roofline height sampled every 0.5 m, design) differs by Jaccard distance >= 0.20 (proposal; a pure mirror counts as 0.05); `design_pair_distinct` (NEW) (kit level): D4-vs-D5 and D6-vs-D7 v1 signatures differ by >= 0.40 (proposal). Mutation `clone_layout` (NEW: v2 takes v1's placements) red on `variation_distinct`; `pair_clone` (NEW: D5 v1 takes D4 v1's upper rhythm) red on `design_pair_distinct`.
- [ ] **Step 4: Choose the 10 street rows.** Into the manifest `street` table (NEW key): slot (W1..W5, E1..E5, south -> north), design, variation id, recess (world m). Design and roof per slot exactly as the spec table: W: D4 blue, D2 terracotta, **D1-v1 blue**, D6 slate, D3 blue; E: D7 blue, D4 blue, D2 blue, D3 terracotta, D2 blue (7 / 2 / 1, the per-design quotas allow it: D2 2/2/1, D3 2/3/0, D4 3/2/0, D6 1/2/2, D7 3/2/0). Rule: all 10 variation ids distinct; per slot pick the variation that differs most (signature of Step 3) from its neighbours on both sides and from the house opposite; the two east D2 are not adjacent (spec). The gates are in 4.3.
- [ ] **Step 5: Converge and rebind.** D1..D7 checks rc 0; `--mode kit` all PASS (35 houses); town export; node gates fail 0; commit the kit set + D1 set + manifest + tests + README together: `feat(F-234): P4 variety: D1 v2-v5, variation keys, street rows`. Offline preview of the lineup groups: read at most 2.

**Acceptance:** 35 built variations (or the recorded fallback), roof split 16 / 16 / 3 unchanged, mean of the 30 kit rows <= 9,000, max <= 12,000; 2 new gates + 2 new mutations proven. **Estimate:** 5-6 h, ~110 tool calls.

### Task 4.3: Street layout and street gates (RISK: R1)

**Files:**
- Create (outside git): `$PLAN/tools/m6_street.py` (NEW: plots from the manifest `street` table, terrain fit, placement of the 9 kit houses beside D1, the street dressing of Step 2b, the street gates)
- Modify (outside git, backed up): `blender_maro_m6_houses.py` (`--mode town` calls the street build after D1; `M1_STALLS_REMOVED` extended only as Step 3 allows), `m6_core.py` (`design_run` / `build_design` usable with a placement transform and `ground_fn`), `m6_mutation_sweep.py` (`town` mode rows)
- Create (repo): `scripts/tests/m6-street.test.mjs` (NEW), added to the m6 test lists of `scripts/fastcheck.sh` and `scripts/precheck.sh` (where Task 3.9 added `m6-kit-gates.test.mjs`)
- Modify (repo): `m6-kit/m6_kit_manifest.json` (plot y values written back), `m6-kit/m6_gate_report.json` (a `street` section, NEW key), `scripts/tests/m6-house-gates.test.mjs` (the street section and D1's plot unchanged), town set, `qa-register.md`

- [ ] **Step 1: Measure the real stretch (world).** In the M5 blend: AABBs of the two stairs and their landings, every `M1_Z2_MarketStall_*` on the stretch, junctions, retaining walls and the terrain under x = +/-12.5..+/-26 for y = -120..-72. Write the usable frontage per side.
- [ ] **Step 2: Plots (world metres; widths = design x 0.7), a compact core centred in y -120..-72 (A-P4-5).** D1 keeps its plot (`D1_PLOT`: front x -12.5, y -97.45..-90.45). Spec order kept (south -> north), 1.0 m passages: **West** (front x = -12.5 - recess, house to -x): W1 D4 7.0 at y -111.70..-104.70; W2 D2 5.25 at -103.70..-98.45; W3 D1 -97.45..-90.45; W4 D6 5.25 at -89.45..-84.20; W5 D3 3.5 at -83.20..-79.70 (core 32.0 m, setbacks 8.3 / 7.7). **East** (front x = +12.5 + recess, house to +x): E1 D7 10.5 at -114.00..-103.50; E2 D4 7.0 at -102.50..-95.50; E3 D2 5.25 at -94.50..-89.25; E4 D3 3.5 at -88.25..-84.75; E5 D2 5.25 at -83.75..-78.50 (core 35.5 m, setbacks 6.0 / 6.5). Recesses 0-0.5 (proposal W 0.2 / 0.4 / 0 / 0.3 / 0.1, E 0 / 0.3 / 0.1 / 0.4 / 0.2). Arrangement (GPT, checked on this table): D1 sits mid-west, in view from the south cameras, diagonal to the quieter E3 D2; the gabled W2 D2 and D1 are separated from the next gable by the stone D6; E4 D3 is the one-storey skyline dip near the middle of the east side, dressed as a busy frontage (W5 D3 likewise at the north end); doors, signs and dormers are offset across the street, never aligned with the opposite house divisions. Step 1's measurements may move a whole side's core north/south inside its setbacks (D1 fixed, so only the east core moves freely) or widen a passage up to 1.5; the gates decide, not this table.
- [ ] **Step 2b: Street dressing (NEW, A-P4-5; outside the kit manifest, built in `m6_street.py`, node prefix `M6_StreetDressing_` (NEW)), in GPT's order of density per triangle:** (1) awning strips and stall roofs over the 2 m strip in front of the build line (x +/-10.5..+/-12.5), lengths / canvas colours / heights varied, clustered with breaks (never one continuous arcade), never covering D1's door or any sign (Task 4.4 Step 1); (2) paving bands and drainage lines by texture / material (vertex colour or kit atlas cells on the existing paving, near-zero triangles) marking a central lane and the market edges; (3) signs, hanging goods and shop-front panels, strongest silhouettes on the camera-facing side; (4) low walls, fences and gates at the four end setbacks (A-P4-5 proposal), each setback carrying a treatment across >= 70 % of its length; (5) a few carts and stacked goods in the stall strip or the end pockets; (6) sparse hanging lines across selected short spans; (7) at most one well or tree, in an end pocket only. Not spent on: door-decoration recesses beyond the 4.1b reveals, tiny goods under awnings, walls buried between houses. Never inside a passage's 1.0 m clear width, never in the road x -8..+8, never overlapping a kept `M1_Z2_MarketStall_*`. Materials from the kit set only (no new texture). Batched by shared material into **<= 6 primitives** (proposal: one opaque kit-atlas primitive, one canvas primitive); triangle ledger in the register before building.
- [ ] **Step 3: Terrain and plinth on the real terrain.** Each house is built in design units with `ground_fn` from its own world corners (D1's town-mode method, generalised in `m6_street.py` (NEW)): floor at the highest corner, plinth to the lowest corner minus 0.5 (design), front step to the terrain at the door. A shopfront (D3, D4) whose awning or sign sits over an M1 stall below stall height: first shift the plot inside the slack, then remove that stall (listed in `M1_STALLS_REMOVED` and in C# `M6M1Removed`, at most 2 per side), never shorten a module below the spec.
- [ ] **Step 4: Street gates (builder, world metres, on the built and scaled geometry), test first where a node gate mirrors them.**
  - `street_clearance` (NEW): no vertex of any M6 house or street dressing inside the road (x -8..+8); forward of x = +/-12.5, house parts only as: jetty and eaves overhang (0.45 x 0.7 = 0.315 m world), hanging sign boards with their bottom **>= 1.82 m world** above the local terrain (the spec's 2.6 m is a design unit: 2.6 x 0.7 = 1.82; audit 2026-11-19: a 2.6 m world bound fails every built sign, D3 / D4 bottoms 2.715 / 2.701 design = 1.90 / 1.89 world), and awnings (bottom edge reported, not gated, as `sign_clearance` does; D3 2.39 / D4 2.90 design = 1.67 / 2.03 world; they reach `AWN_OUT` 1.2 x 0.7 = 0.84 m forward, to x = +/-11.66, inside the stall zone); nothing of a house overlapping a kept M1 stall AABB below the stall top (Step 3 resolves conflicts); street dressing never overlapping a kept M1 stall; stair landings clear (Step 1 AABBs); the existing `plot_clearance` rule against M1 objects for all 10 houses.
  - `street_build_line` (NEW): every street front within 0-0.5 m behind x = +/-12.5, none forward of it.
  - `street_passages` (NEW): ground-level gap between neighbouring footprints (plinth included) >= 1.0 m and <= 1.5 m on each side, and a 1.0 m wide clear prism (ground to 2.2 m world) through each passage free of any house or dressing geometry.
  - `street_density` (NEW, A-P4-5): per side, built core frontage = houses + passages (no gap between neighbours wider than 1.5 m world), and each of the four end setbacks holds a dressing element (wall, apron or stalls) across >= 70 % of its length. Mutations: `street_drop_house` (NEW: W4 removed) and `street_drop_end` (NEW: the south-east end treatment removed), each red on `street_density`.
  - `street_terrain` (NEW): every house's plinth below the terrain at all footprint samples (0.5 m grid); each front door's step <= 0.35 m above the terrain.
  - `street_variety` (NEW): 10 distinct variation ids; no two neighbours on one side share a design-and-layout signature (4.2) closer than 0.20.
  - `street_roof_split` (NEW): 7 blue / 2 terracotta / 1 slate, read from the built roof vertex colours; D1 blue.
  - `street_gables` (NEW, A5): >= 2 street-facing gables per side.
  - `street_budget` (NEW, from the exported town GLB): the 10 houses + street dressing, triangles <= 110,000 and primitives <= 48 (A-P4-6); D1 <= 6, every other house <= 4, street dressing <= 6 primitives. Mutation `street_split_dressing` (NEW: dressing exported one primitive per object) red on `street_budget` (the 48 cap).
  - Mutations (NEW, through the `town` sweep mode): `street_into_road` (NEW) (E2 1 m into the road) -> `street_clearance` + `street_build_line`; `street_twin_neighbours` (NEW) (W2 takes W1's variation) -> `street_variety`; `street_roof_swap` (NEW) (one blue row terracotta) -> `street_roof_split`; `street_tight_passage` (NEW) (one passage 0.8 m) -> `street_passages`; `street_float` (NEW) (one plinth +0.3 m) -> `street_terrain`. Each rc 1 on its own gate.
- [ ] **Step 5: Node gate `m6-street.test.mjs` (NEW).** Reads the manifest `street` table, the report `street` section and the town GLB JSON (`readGlbJson`, `meshStats` from `m6-house-gates.test.mjs`): 10 houses + `M6_StreetDressing_` present by prefix, triangles <= 110,000, primitives <= 48 (dressing <= 6), roof split 7 / 2 / 1 from the manifest rows, no two neighbours with the same variation, the report's gate ids all PASS and bound to the GLB hash. In-test mutations: a house node translated 1 m into the road (AABB check on a GLB JSON copy), two identical neighbours, a blue roof swapped, one extra primitive past 48 -> each red.
- [ ] **Step 6: Export, verify, commit.** One town export: every D1 gate + every kit gate of the 9 placed houses + the street gates PASS; canonical hash and size of the town GLB recorded (expected ~36 MB, from 27.7 MB); `node --test scripts/tests/m6-*.test.mjs scripts/tests/env-cam-parity.test.mjs` fail 0; `./scripts/fastcheck.sh` exit 0. Commit the town set + manifest + report + tests + fastcheck/precheck + register: `feat(F-234): M6 street, 10 houses on the boulevard, street gates`.

**Acceptance:** all street gates PASS on the real terrain, 8 mutations (the 5 below + `street_drop_house`, `street_drop_end`, `street_split_dressing`) red on their own gates, node gate + 4 in-test mutations red. **Estimate:** 5-7 h, ~115 tool calls.

### Task 4.4: Godot street, plates, full verify (RISK: R1)

**Placement decision:** the street comes **from the town GLB** (Blender places it), not from a runtime street table. Why: the clearance, terrain and budget gates measure exactly what Godot loads; glTF mesh reuse already imports as shared meshes (3.10), so no instancing code is needed; a C# table would duplicate positions and bypass the Blender gates. The street's 10 variations are distinct, so the street itself has no reuse; the lineup keeps proving it.

**Files:** `game-client/src/World/MaroBellVerify.M6.cs` (street materials through `ApplyM6KitMaterials` on the street nodes; `M6CamView9`, `M6CamView10`, `M6CamView11` (NEW) + their M6 sightline entries (incl. the D1-door and sign entries) in `VerifyM6EnvRenderPreGate`; the 1.00 / 1.58 m figures beside a street door in view 9 (the existing marker code, `FreeM6ScaleMarkers`); street draw calls; per-plate "sees M6" lines), `qa-register.md`; outside git `$PLAN/env/m6/renders/p4/`.

**Report lines (NEW):** `F-234 M6 street houses loaded (10)`, `F-234 M6 street materials applied (<n> surfaces, 0 unmatched)`, `F-234 M6 street primitives <p> <= 48`, `F-234 M6 street draw calls with/without (<a>/<b>, delta <d>, ceiling <5p>)`, `F-234 M6 static plate <name> sees M6 houses: <yes|no>`. Plates `m6_view9_street_eye_raw.png` (NEW), `m6_view10_street_3q_raw.png` (NEW), `m6_view11_street_playcam_raw.png` (NEW) (perspective, camera-parity form).

- [ ] **Step 1: Cameras.** `M6CamView9`: eye height (terrain + 1.6 m from `M6TerrainY`) at about (0, ., 117.5) Godot (A-P4-2: in the south end setback, the dressed market entrance in the foreground, not bare stretch), looking north up the core at about z 95; `M6CamView10`: raised three-quarter from the south-east, about (8, terrain + 12, 119), framing both sides with >= 5 variations in view; `M6CamView11` (NEW, playable camera): `CameraRig` defaults (`_pitch` 0.35 rad, `_distance` 7 m, `CameraRig.cs` L29-30) behind a player standing at about (0, terrain, 108) facing north, plate `m6_view11_street_playcam_raw.png` (NEW). **Awning check (GPT):** sightline entries from view 11 and view 9 must hit D1's front door and every street sign board (not an awning or stall roof first); an awning over D1's door or hiding a sign FAILs (mutation: one awning lowered over D1's door -> red, reverted). Values are proposals; the sightline entries prove a subject mesh in the target box. M1-M5 camera constants: `git diff` shows none changed.
- [ ] **Step 2: Materials and draw calls.** `ApplyM6KitMaterials` on the street roots (0 unmatched); draw calls on the view-10 frame with the street visible / hidden (as the lineup's `RenderTotalDrawCallsInFrame` pair); the delta is reported against the ceiling 5 x primitives (FAIL above it).
- [ ] **Step 3: Prove the checks fail.** View 9 into a wall: the sightline line FAILs; one street house's material skipped: `materials applied` FAILs; each reverted.
- [ ] **Step 4: Runs.** `dotnet build` 0 errors; one M6-only run (`ATLAS_VERIFY_MARO_BELL=1 ATLAS_MARO_M6_ONLY=1`), then **one full run** `VERDICT PASS`, every `F-234 M6` line PASS. **M1-M5 unchanged:** for each of the 7 static plates, `magick compare -metric RMSE` against `p4-baseline/` (4.0 Step 0): a plate whose "sees M6 houses" line says **no** must be <= 2.7e-4 (m5_view1a's measured 3-pixel noise, P2b.5 / 3.10); a plate that says **yes** is an intended change: listed, its RMSE recorded, one `magick montage` of those plates read once. Moire (follow-up 9): one 256 px crop of a roof in view 10 at MSAA on vs. the same crop one pixel shifted, RMSE recorded (information). `node --test scripts/tests/env-cam-parity.test.mjs` fail 0.
- [ ] **Step 5: Read the street plates once** (all three, downscaled): one register line each on whether it reads as one lively market street and what reads weakest. Commit: `feat(F-234): Godot street plates, cameras, draw calls`.

**Estimate:** 3-4 h, ~90 tool calls.

### Task 4.5: Review surface, wiki page (RISK: R1; may run beside 4.3, see the Shape table)

**Files:** `atelier/atlas-world-panels/env-index.json` (an `m6` array, NEW key, beside the A1-ART-02 `renders` rows, whose rules are not touched), `atelier/atlas-world-panels/tests/env-index.test.mjs` (new `m6` tests), at most one panel module + css under `atelier/atlas-world-panels/js/`, `atelier/atlas-world-panels/m6-env-plates/` (NEW, A-P4-8), `content/studio/game-systems.json` (one new system row), its report file.

- [ ] **Step 1: Pick the surface.** No panel renders `env-index.json` today (only its test reads it). Read `js/panels/concept-arts.mjs`, `js/panels/map-sheets.mjs` and `js/maps.mjs` (the panels that already list committed PNGs from an index). If one can show the `m6` rows **by data alone**, use it: no markup change, and one desktop screenshot proving the rows render is enough. Otherwise add a small read-only "Maro Bell M6" gallery section: then this is UI work: `impeccable` shape first, build, `ui-visual-verify` with phone 390x844 and desktop 1280x800 shots from `~/.claude/skills/ui-visual-verify/shoot.mjs`, lint findings fixed, the images actually read, and the final shots shown; `psrw ship` then needs the design brief + critique.
- [ ] **Step 2: Rows and copies.** Rows: id, file (repo path), kind (`plate` | `texture`), view, build (commit + canonical hash), `sha256_original` (NEW) (private full-res file), note. Plates: hero (views 1-6), kit sheet (view 8), lineup (7a-7d), street (views 9, 10, 11) as 1280 px JPEGs in `atelier/atlas-world-panels/m6-env-plates/`; textures: the 4 `m6-kit/textures/*.png` in place. While 4.3/4.4 are open, the P3 / 4.1c plates fill the rows; 4.6 refreshes the files and hashes (data only).
- [ ] **Step 3: Parity gate.** `env-index.test.mjs`: every `m6` row's file exists (committed, so **not** existence-vacuous like the art-forge rows), ids unique, every file in `atelier/atlas-world-panels/m6-env-plates/` has exactly one row and every plate row points into it, the 4 texture rows name the 4 texture PNGs, each JPEG <= 400 KB. Mutations: a JPEG without a row, a row without a file -> red.
- [ ] **Step 4: Reachable.** The edit host serves each file: `curl -sL -o /dev/null -w "%{http_code} %{content_type} %{url_effective}" <url>` = 200 with an image type for one plate and one texture (follow redirects: a bare 302 proves nothing), then the page itself in Chrome or the screenshot of Step 1. Write the tested deep link into the report.
- [ ] **Step 5: Wiki page.** One row in `content/studio/game-systems.json` (`id` `system-maro-bell-houses` (NEW), `featureId` `F-234`, title, summary, >= 3 player-friendly sections: the hero house, the kit and its variations, the market street; no build jargon), shown at the edit host `?tab=lore&chapter=systems&ref=system-maro-bell-houses`; `node --test atelier/atlas-world-panels/tests/lore.test.mjs` fail 0; one screenshot of the page read.
- [ ] **Step 6: Verify and commit.** `node --test atelier/atlas-world-panels/tests/*.test.mjs` fail 0 (incl. `panel-parity.test.mjs`); commit the files above: `feat(F-234): M6 plates and textures in the review surface, wiki page`.

**Estimate:** 2-3 h, ~70 tool calls (+1-2 h if Step 1 needs new markup).

### Task 4.6: Final scoring, sign-off and ship (RISK: R1)

- [ ] **Step 1: Freeze check** 4 `OK` (else stop).
- [ ] **Step 2: The final image set (restores the P2b shape; order fixed and written into the register with sha256):** 1-6 `m6_view1_d1_street_3q_raw`, `m6_view2_d1_front_ortho`, `m6_view3_d1_side_ortho`, `m6_view4_d1_back_ortho`, `m6_view5_d1_hero_3q_raw`, `m6_view6_d1_mannequin_raw`; 7-12 the six D1 close crops at native resolution, 512 x 512, with P2b's subjects (view 1 door + step, view 2 balcony, view 3 right wall, view 4 back roof + chimney, view 5 cross-gable + dormer, view 6 foundation corner by the door), P2b's rectangles re-picked once by eye on one `magick montage` sheet if a subject moved; 13 `m6_view8_kit_exploded_ortho`; 14-15 `m6_view7c_lineup_d1_d3_d6_d7_elev_ortho`, `m6_view7d_lineup_d2_d4_d5_d2r_elev_ortho`; 16-18 `m6_view9_street_eye_raw`, `m6_view10_street_3q_raw`, `m6_view11_street_playcam_raw`; 19-21 one 512 x 512 native crop of each street plate (view 9: the west shopfronts; view 10: the east roofline; view 11: D1's door and its neighbours); 22 one 512 x 512 native crop of view 8 (the joins of one module group: spec (b) asks crops of **each** plate, and P3 run 2 said the kit sheet is too small to verify joins); 23-25 refs 05, 10, 11. Why: the frozen prompt names "close crops of those plates" and spec (b) requires crops; P3's 14-image set had none. **Scale figures (audit 2026-11-19, the frozen prompt says "a 1.30 m reference figure"):** the prompt is never edited; the plates keep the owner's two figures (1.00 m and 1.58 m, spec amendment 2026-11-19) in views 1, 6 and 9, exactly as in the P3 set, and no 1.30 m figure is added (it would change every compared plate and contradict the owner's choice). The mismatch is recorded in the submission contract as a **known constant bias** shared by P3, 4.1c and the final set.
- [ ] **Step 3: Previous build re-scored (spec (e)).** The last scored build is the 4.1c (or 4.1d) set, kept with its sha256. In the same session as Step 4, two fresh runs on **that** set with the identical frozen args, so model drift is measured; only these four numbers are compared, and the drift is written beside them. The final 25-image scores are **never** compared as a lift against the 14-image P3 / 4.1c scores (different image sets: not same-method, spec (e)); the M6 gate is only Step 4's pair.
- [ ] **Step 4: Exactly two runs on the final build**, Step 2's set, identical args (`rubric: "env"`, `milestone: "M6"`, `structured: true`, the exact `m6_env.txt` text, default backend/model, no `thread_id`). **Both >= 8.0** passes the grader half of M6.
- [ ] **Step 5: Below 8.0: fix rounds with the stop rule.** A fix round = GPT-free triage of the defects named in **both** runs -> the smallest fixes (textures, then vertex colour, then geometry) through the fast loops -> one rebuild (bound sets once) -> one full run -> plates and crops with the same rectangles -> two new runs. Rounds are counted across P4 (4.1d counts); after the **3rd** round with both runs still below 8.0: **stop** and bring the owner the plates and the defects repeated across runs (Risks and stop conditions). No rubric, prompt, image or method change at any point.
- [ ] **Step 6: Owner.** Plates as an FYI: `open <files>` and `~/.local/bin/img-preview-link -m <files>` links, the tested edit-host deep link (4.5), both scores; then ONE plain sign-off ask in Thai (for example: "บ้านและถนน M6 ผ่านกรรมการ AI ทั้งสองรอบแล้ว (x.x / y.y) ขอให้ช่วยดูภาพและเซ็นรับ M6 ได้ไหมคะ"). Owner-pointed fixes come before anything else and count as a fix round only if they re-open scoring. Record the sign-off in `$PLAN/env/maro-bell-master-checklist.md`.
- [ ] **Step 7: Close.** Final whole-branch review (R1: `code-reviewer` + `python-reviewer` on the tools diff since P0 incl. the never-reviewed range **`31b8d5066..4e691e997`**, + `typescript-reviewer` on the node tests and the panel): open brief ("what looks broken, clipped, floating, copy-pasted or mismatched in the plates; can any gate pass while a house is wrong; is a mutation proving only itself?"), clean technical pass vs faithful to the spec reported separately; one fix round, one scoped re-review; MEDIUM/LOW one line each in `docs/superpowers/ideas.md`. `/simplify` on the repo diff. Full mutation sweep `python3 $PLAN/tools/m6_mutation_sweep.py design kit hero town` all `ok` / `n/a` (TSVs committed in `atlas-3d-plan`). `README.md` (verify-probes section: the street, its gates, `m6-street.test.mjs`) and `m6-kit/README.md` final; submission contract + QA register complete; `git status` clean. `./scripts/precheck.sh --no-install` exit 0, then `psrw ship` (with the design brief + critique if 4.5 changed markup).

**Estimate:** 4-6 h for one pass; + 3-4 h per fix round (max 3 across P4, one may already be 4.1d).

### P4 phase gate (RISK: R1)

As P3: verify (fast loop, D1..D7 checks, `--mode kit`, `--mode town` all PASS; node gates fail 0; `dotnet build` 0 errors; `./scripts/fastcheck.sh` exit 0; full run `VERDICT PASS`; freeze check 4 OK); **two reviewers** (`code-reviewer` on the repo diff since 2b6beb1c0 + the P4 plates, `python-reviewer` on the tools diff since the P3 close), open-ended briefs, "clean technical pass" and "faithful to spec" separated; **one fix round, one scoped re-review**; MEDIUM/LOW to `docs/superpowers/ideas.md`; `/simplify`; full sweep; README + master checklist. In practice this gate is folded into 4.6 Step 7, which runs it once.

**What could make 8.0 unreachable (and the stop conditions).** M5 plateaued at 7.5; D1 moved 6.6 -> 7.1 over P2/P2b and the kit added only +0.1 to +0.2. The remaining lows (joins, ageing) are exactly what textures and small geometry target, but the grader may weigh things P4 cannot fix inside the budgets: whole-scene lighting and "sterile presentation", the street's density after the 0.7 scale (A-P4-5: a 32-35.5 m compact core with dressed end setbacks inside the 48 m stretch), the frozen prompt's "1.30 m reference figure" against plates with 1.00 / 1.58 m figures, and run-to-run spread (P3 runs differed by 0.1; P2 by 0.2). The stops: (1) after 4.1d, an early-warning pair with the lower run < 7.7 stops P4 before the street (4.1c Step 6); (2) after the 3rd fix round across P4 with both final runs < 8.0, stop (Risks and stop conditions); (3) a texture or geometry fix that needs a budget beyond the spec caps, or a grader-method change, is never made: it stops and goes to the owner as an FYI with the plates; (4) mesh reuse lost on import, or a street primitive count above 48 that merging cannot fix, stops and is reported before any runtime instancing code.

**P4 estimate:** 3-4.5 days of tasks (4.0 3-4 h, 4.1a-c 10-13 h, 4.2 5-6 h, 4.3 5-7 h, 4.4 3-4 h, 4.5 2-3 h beside 4.3, 4.6 4-6 h), plus 3-4 h per fix round (at most 3, 4.1d included).

---

## Risks and stop conditions

- **The 8.0 bar.** M5 plateaued at 7.5 under a comparable method. P2 and P3 grader runs are early warnings. In P4, after **3 fix rounds** on the grader's repeated defects with both runs still below 8.0: **stop** and bring the owner the plates and the defects repeated across runs. Never loosen the method (no rubric or prompt edits after the freeze, no dropped images, no best-of-N); the freeze check runs before every scored run.
- **Draw-call budget.** Per-material merging per house (D1 <= 6, others <= 4, street <= 48) is enforced from P2 by `m6-house-gates.test.mjs`. If Godot import breaks glTF mesh reuse (P3 check), stop and report before P4; do not add runtime instancing code without an owner decision.
- **Output-path trap.** M2-M5 script mains copy into the root checkout and other worktrees. Only `blender_maro_m6_houses.py` is ever run; its `resolve_worktree` refuses anything but the F-234 worktree (selftest proven in Task 0.1). It never writes `env/m1` or `env/m5`. `MaroBellVerify` loads the **gitignored** `studio-cache/env/m1/` copy, which was stale in this worktree on 2026-11-18; the builder writes both copies, and `m6-house-gates` ties the committed report to the committed GLB hash.
- **Street outside the judged cameras.** From the code, Shot 2 (`M5CamView3`, z = 58) and View 4b (z = 80) look north, away from most of y = -120..-72. Owner decision requested at the end of P0; P4 waits on it.
- **Swap pressure on this Mac.** One heavy job at a time (`pgrep` check); no Blender town export, Godot run and grader run in parallel; the full Godot run (5-17 min in M5) happens once per phase, everything else uses the fast loop or the single-view flag.
- **Repo growth.** The 26 MB town GLB is committed once per phase end (about 5 commits), not per tuning round.
- **Ageing mechanism (4.1a switch, 2026-11-19).** Kit ageing lives only in the UV1 kit detail map; if the 4.1a-S spike is NO-GO, kit ageing stops (no return to atlas cells or vertex-colour ageing) and enters 4.1c as the named gap; a GO that later fails in Godot (4.1c Step 2) is fixed in the material, never by moving ageing back.
- **Builder outside git.** Back up into `tools/bak-m6-<phase>/` before each phase's edits and record the builder's sha256 in `qa-register.md` at each commit, so a build can be tied to a script version.

## Estimated wall-clock

| Phase | Estimate | Main cost |
|---|---|---|
| P0 | 3-4 h | one full Godot run (5-17 min), town export, rubric freeze, review |
| P1 | 5-7 h | D1 geometry (~500-700 builder lines), 6 mutation runs, one town export + full run, owner wait not included |
| P2 | 6-9 h | materials and de-perfection tuning in the fast loop, Godot overrides, 2 grader runs |
| P2b | 7-9 h | UV layers + numpy texture generator, 18 new gates with mutations, small geometry, Godot textured materials + stone parallax, one extra full run (baseline), 2 grader runs |
| P3 | 1.5-2 days | 54 modules, 6 designs, 35 variations, mesh-reuse check, 2 grader runs |
| P4 | 1-1.5 days | layout + clearance gates, full plate set, 2 scored runs; up to 3 extra fix rounds if below 8.0 |

## Assumptions flagged

- `ATLAS_MARO_M6_ONLY` (flag name), `m6-kit/` folder location, `qa-register.md` and `grader-freeze.sha256` file names are proposals.
- The namespace line in `MaroBellVerify.M6.cs` must be copied from `MaroBellVerify.cs`.
- `godot-bg` forwards `--headless --import` to the mono build (check its first lines in Task 0.3 Step 1).
- ImageMagick `magick` is installed (contact sheet only; optional).
- M6CamView1 values and the D1 plot (y = -98.5..-88.5) are provisional.
- The spec names no `ideas.md` carry-over for M6; none is taken.
- The "four F-230 PNGs not in git" premise did not hold on 2026-11-18 (`git ls-files` lists them in this worktree); the per-task `git status` check stays.
- P2 proposals (each marked "(proposal)" in its task): side/back window centres (left upper u = 1.6, not 1.9); shutter states per window; the 0.10 m leaf gap and the 60 deg partly-open leaf; baluster count band 11-16 and gap CV >= 0.08; the cross-gable tail extension if the junction gaps; tile counts per slope (~70% of the ledger estimate) and back-slope tile width 0.45-0.55; ledger estimates and the cut order; repair `#EEEBE2`, timber weathered `#8E6748`, dirt `#6E604D`, crack `#6A5E50`; 4th kit tint `#DCC9A6`; "ΔE" = 8-bit sRGB Euclidean with radii 8/12, roof mean within 18.7 of `#365B87`; repair placement >= 60%; streak length ratio >= 1.5; the exposed patch on the right face; D1 floor Y 8.66 in the camera literals; `M1_STALLS_REMOVED`; ortho/perspective camera values, ortho size 17 and plate names; Godot material values; MSAA 4x and the 1.5x unique-colour AA threshold.
- P2b proposals (each marked "(proposal)" in its task): generator file `tools/m6_textures.py`; PNG names `m6_kit_basecolor/normal/orm.png`, `m6_d1_detail.png` and the folder `m6-kit/textures/`; cache key contents and `env/m6/textures/cache/`; `KIT_ATLAS` rows and densities (timber 256 px/m, roof 256, stone 96, masonry cell 190) and `DETAIL_RECTS` (38 px/m, two rects rotated); neutral-multiplier region means [0.82, 0.95] and chroma <= 0.03; ORM packing R = AO / G = roughness / B = region tag k/16; every `tx_*` band (grain anisotropy 2.0, luminance s.d. 0.03-0.08, faded +6-15%, base-luminance edges <= 0.92x, end checks 0.5-4%, tile edge deltas 0.04/0.05, edge normal 0.25, lip AO <= 0.72, replaced tiles 1-2% + `#3A6290`, joints 6-14% + row s.d. 1.5 px + spacing CV 0.25 + stone s.d. 0.04, patch recess 80% / outline 1.25x, mottle 8-20% / clean 50% / grad 0.02 / max 0.30, streak source 0.10 m / fade 0.5 / alpha 0.35-0.45, repairs 6-14 / rim 30%, crack alpha 0.45-0.6 and 1 texel, dirt fade 90%); new after the P2b audit (each marked proposal): `uv_png_orient` with its 99.5% face share and 3x alpha ratios, mutation `flip_png_v`, stone speckle +/- 4%, `HeightmapScale` start 1.0 and the flatness RMSE bounds (<= 0.002 plaster/timber, >= 0.01 stone), the 120 x 120 crop size, the 168 px/m view-6 resample; roof tint groups 8-20 and the +/- 4 low-frequency field; the patch cut quad +12 tris; small-geometry sizes, counts, angles and every ledger estimate; flower and iron hexes (`#3F6B2C`, `#6B8F3E`, `#C8434A`, `#E8D24A`, `#F2EDE4`, `#B5587E`, `#2E2B28`), ridge cap `#263F60`, flashing `#5F6A70`; part class `Iron`; opening ray moved to the lower-left light; `.import` settings (lossless, mipmaps); `LinearWithMipmapsAnisotropic`; tangents via `SurfaceTool` if the runtime load has none; ambient fill values (sky contribution 0.55, colour (0.86, 0.82, 0.76), energy 0.70) and the 0.55x luminance target; mutation and gate ids.
- P2b assumptions checked on 2026-11-18: the glTF exporter writes a second UV layer as `TEXCOORD_1` with no image when the material has none (probe); `export_tangents` is global, so it is not used; D1 has 34,160 vertices and its current `TEXCOORD_0` comes from M5's `finalize_bm_object` box projection; the town GLB is 28,540,628 bytes; fast loop 28 PASS in 6 s at 18,903 tris. Not checked: whether Godot 4.7's runtime `GltfDocument` load generates tangents (P2b.5 Step 1 b; the parallax needs them too), the exact 4.7 C# property names incl. the `Heightmap*` set and its white-is-high default (P2b.5 Step 1 a). Checked by the P2b audit: view 6 shows the wall at about 168 px/m (`M6CamView6`, ~7 m, fov 54); `scripts/godot-verify.sh` L48-101 did not re-import on newer PNGs; `.gitattributes` routes `game-client/assets/**/*.png` through LFS; no Maro Bell plate is in `atelier/atlas-world-panels/` or `env-index.json`.

## Audit trail

- 2026-11-18 plan written from the approved spec. Findings while reading the code: verify loads the gitignored `studio-cache` GLB (stale in this worktree), not the committed one; the flag is read at `game-client/src/VerticalSliceRoot.cs:197`; the F-232 parity gate already accepts `m6_view` and exempts orthographic views; the grader rubric and prompt files are not under git, so the freeze uses sha256; the planned street is mostly behind the Shot 2 and View 4b cameras.
- 2026-11-18 self-grill-audit: verdict safe-with-fixes (0 CRITICAL, 5 HIGH, all applied; 3 re-checked on disk before editing). Corrected: fast loop no longer aborts on an empty `mut` array under bash 3.2; every Blender call uses `--python-exit-code 1`; parity test must read all `MaroBellVerify*.cs` (Task 0.3 Step 7b); M6 sightline occluders are M1_Z2/M1_DistrictHouse/M6 meshes, not M5 only; D1 level gates measure mesh bounds relative to `M6_D1_Origin`, not the layout record; terrain sampled on the terrain object; Godot x bound -11.0 -> -10.5; P0 gate takes one fresh full run.
  Notes for executors: `--quit-after 60000` counts frames, so a run that ends with no VERDICT line was cut off, not passed; in Task 1.2 Step 3 capture the loop's exit code, not grep's; namespace is `AtlasWorld.Client.World`; `rev8_weather` runs on every name; README must not say "skips every probe check" (required-node, M2 and M5 reports still run); the module count is 54, not "about 54".
  Confirmed true: all flagged names are free; `godot-bg` forwards `--headless --import`; D4 is 2-storey; `WT_F230` is not used by the new builder.
  Open: D1 plot clearance against stairs and retaining walls is unchecked (Task 1.3 Step 1 must check it). Owner question for P4: street location vs Shot 2 / View 4b cameras; option (b) y = -72..-42 may leave the Zone 2 boulevard.
- 2026-11-18 P2 expanded after the GPT look review of the P1 blockout (option A, overhang 0.45).
- 2026-11-18 self-grill-audit of P2: verdict safe-with-fixes (1 CRITICAL, 3 HIGH, all applied: CRITICAL roof seam at 0.45 -> skip rule `y0 <= YF + 0.02` at builder ~L471 plus a cross-gable junction look (Task 2.0 Steps 2, 8); HIGH triangle budget -> pre-computed ledger totalling 18,994 with a cut order, no tile-lip bevel, short-list bevels only; HIGH camera parity -> views 5/6 literal-coordinate `(Pos, LookAt)` constants with sightline entries, ortho views 2-4 as `(Pos, Dir, Size)` tuples the regex does not match; HIGH task size -> re-split into 2.0 shape, 2.1 geometry, 2.2 paint, 2.3 Godot, 2.4 GPT + grader). Owner scope cut the same day: highlights only, colour variation first. Open: ledger lines are estimates until measured (Tasks 2.0-2.2 record them); the cross-gable junction after the skip-rule change has not been looked at yet (Task 2.0 Step 8).
- 2026-11-18 P2 grader early warning 6.6 / 6.8; finish moved from vertex colour to a baked texture set (P2b).
- 2026-11-18 self-grill-audit of P2b: verdict safe-with-fixes (4 HIGH, 6 MEDIUM, all applied: H1 stone parallax from the ORM red channel on the Opaque surface, timber AO moved to base colour so it stays flat; H2 row-order convention RC in P2b.1 and one `uv_png_orient` gate sampling the written PNGs at the exported UVs, kit + detail, mutation `flip_png_v`; H3 view-6 figure corrected to ~168 px/m, detail map repacked to 38 px/m, fine detail kept in the kit bands, view-6 foundation crop checked by eye in P2b.3b; H4 durable baseline `p2b-baseline/` rendered before any C# edit; M1 timber faces span the full sub-band; M2 roof density across the tile only; M3 `UVMap` asserted as the active render layer; M4 godot-verify re-imports newer m6-kit PNGs, with a test; M5 review-surface bullet in P4 (no Maro Bell plate wired today, new work on `env-index.json`); M6 P2b.3 and P2b.4 split into 3a/3b and 4a/4b; LOWs: LFS and the P2b.5 fresh-checkout red stated). Owner asked for height-from-image the same day: parallax on stone via the ORM red channel. Open: runtime tangents from GltfDocument unverified (P2b.5 Step 1 probes it).
- 2026-11-19 owner: house too big; chose 70% after a 100/80/70 trial; scale figure 1.60 m. Spec amended; applied in the P2 phase-gate fix round.
- 2026-11-19 self-grill-audit of P3: verdict safe-with-fixes (2 CRITICAL, 5 HIGH, all applied). CRITICAL: D1 GLB raw bytes are not reproducible (index-buffer triangle order) -> canonical hash `m6_glb_canon.py` + restore of the committed town set and studio-cache after every P3 town export; `collect_modules()` glob imported the other lane's in-progress files and made 3.4's "53 modules" depend on lane order -> full glob only in `--mode kit`, no lane runs `--mode kit`. HIGH: core list not dependency-closed (`kit_scale_world_gate` hard-codes D1, `_UVSTATE`, `PART_IDS`, `_origin_frame`) -> closure check + generalised `kit_scale_world` / `world_glb_matches_design` (added to the frozen gate ids); design mode wrote shared/repo paths (`build_textures`, staging, report) -> forbidden, kit base colour read from the committed PNG; per-design triangle targets missing (mean 8,483, module set split); unknown `--mutate` exits 1 before gates -> mutation union + red proof needs `[M6 gate] FAIL <id>`; Godot loaded `m6_kit.glb` against the spec -> world-size `m6_kit_sheet.glb`. Defaults written in: Blender serialised via `lockf`; Godot loads lineup + sheet GLBs in the verify plate path only.
