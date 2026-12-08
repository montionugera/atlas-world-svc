# Maro Bell Hero Corner (F-357) — Slice 1 (Zoo Slice) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and gate Slice 1 (Asset Zoo slice, owner checkpoint 1) of the Maro Bell hero corner: concept inventory, frozen datum-checked hero plan, draw-call probe (<= 300), sheen targets, parametric Blender 4.5 hero kit with pre-export manifold/winding/2.8 MiB enforcement, Asset Zoo Hero exhibit group with `H01..H<n>` panels and `HERO_*` checks, manifest rows, and the edit-host review sheet.

**Architecture:** All hero corner geometry dimensions live in one checked-in JSON (`tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`) extracted from vault `maro-bell-plan-v3.json` and datum-verified against the accepted greybox. Five parametric Blender builders under `tools/blender/maro_clean_kit/` read that JSON, validate closed manifold geometry + outward winding + triangle tier + `<= 2,936,012` B (2.8 MiB) via `_maro_kit_common.py`, and export `hero_*.glb` into `game-client/assets/models/env/maro-clean/`. The Asset Zoo adds an isolated `Exhibits/Hero` group (`>= 120 m` from legacy exhibits) with `HERO_STAIRS_CHECK`, `HERO_ARCH_CHECK`, `HERO_GROUNDING_CHECK`, `H01..H<n>` panels, and a hero GPU benchmark, then publishes a hash-verified side-by-side sheet under `content/studio/hero-corner/zoo-sheet/`.

**Tech Stack:** Python 3.11+, Blender 4.5 LTS (`${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}` or `blender` on `PATH`), Godot 4.7 Mono C# (`.NET`, `MaroBellAssetZoo.cs`, GDScript probe), Node.js (`node --test`), `atlas-3d` MCP (`jev_qa`, `codex_qa`, `vision_qa`).

**Spec:** `.claude/refined_backlog/F-357-maro-bell-hero-corner-plaza-grand-stair/spec.md`

## Global Constraints

- **Scope:** Slice 1 (Zoo slice) ONLY. Slice 2 (scene builder, `verify_hero_corner.gd`, `verify_hero_walk.gd`, items A–D A/B, wiki page) gets its own plan after checkpoint 1.
- **Untouched files:** Do NOT edit old kit builders or legacy GLBs, `verify_finish_slice.gd`, slice greybox files, or F-315 / F-317 worktrees. Copy numbers out of EXP (`/Users/pasitnusso/workspace/repos/atlas-world-svc-exp-maro-structure/tools/town_pipeline_v3/exp_planv3/`); ship nothing from it.
- **Worktree:** Backlog plan edits live in `_release`; all implementation work runs in the claimed F-357 worktree (`psrw claim F-357`).
- **3D craft & AI-3D ban:** Deterministic Blender 4.5 LTS; ZERO AI-3D meshes in structural pieces, trees, or bushes. Small simple props (lanterns, benches, planters, urns, banners, finials) may use local TRELLIS.2 on `mont-pc` at zero cost, recorded in `catalog-manifest.json`, and must pass the 1–2 m eye-level zoo panel (rebuilt in Blender if soft/blobby). Zero paid generation credits.
- **Size & poly budgets:** Hero GLBs `<= 2,936,012` bytes (2.8 MiB); legacy GLBs keep 3.00 MiB. Committed PNGs under `content/studio/` stay `< 2 MB` (well under the 5 MB `raw_blob_guard`). Triangle tiers: Small `< 5K`, Medium `< 20K`, Large `< 40K`, XLarge `< 60K`. Textures `<= 1024 px`.
- **Godot execution:** Run Godot ONLY via `/Users/pasitnusso/.local/bin/godot-bg`. Never run `grade.py --help` (triggers paid grade).
- **Image/QA rules:** Convert concept plates `.webp` to PNG copies in vault refs before `codex_qa`/`vision_qa`. Main-session image `Read` cap is 6; inspect via subagent or `atlas-3d` MCP. Never show unaudited pictures to the owner.

---

### Task 1: Concept Inventory, Frozen Hero Plan, Datum Check, Draw-Call Probe & Sheen Targets

**Files:**
- Create: `tools/town_pipeline_v3/hero_corner/concept_inventory.md`
- Create: `tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`
- Create: `tools/town_pipeline_v3/hero_corner/lint_hero_plan.py`
- Create: `tools/town_pipeline_v3/hero_corner/probe_draw_calls.gd`
- Create: `tools/town_pipeline_v3/hero_corner/sheen_targets.md`
- Modify: `game-client/assets/materials/maro_clean/*.tres` (per-shader sheen params matching `sheen_targets.md`)
- Test: `tools/town_pipeline_v3/hero_corner/test_hero_plan.py`

**Interfaces:**
- Consumes: Vault `maro-bell-plan-v3.json` (`/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/assets/maro-bell-concept-pack/plan-2026-12-05/maro-bell-plan-v3.json`), vault `town-vs-concept-inventory.md`, EXP `world_plan.py` (reference datum verification only), plates `01`, `02`, `04` (`.webp` -> PNG copies in vault refs).
- Produces:
  - `hero_corner_plan.json`: `{ "schema_version": 1, "source_plan_sha256": str, "origin_world_xz": [200.0, 210.0], "datum": "y_plaza", "ground_rule": { "north_y_max": 100.0, "north_h": 6.0, "south_y_min": 174.0, "south_h": 0.0 }, "plaza": {...}, "fountain": {...}, "grand_stair": {...}, "bell_terrace": {...}, "side_stairs": [...], "bell_arch": {...}, "wings": [...], "terrace_tiers": [...], "pavilions": [...], "displaced": { "houses": [...], "trees": [...], "streets": [...] }, "rim_arcades": [...], "rim_fronts": [...], "street_pylons": [...], "cameras": {...}, "zoo_hero": { "offset_x": 160.0, "panels": [...] }, "changes": [] }`
  - `lint_hero_plan.py` CLI: `python3 tools/town_pipeline_v3/hero_corner/lint_hero_plan.py [--plan <path>]` (exits 0 on valid plan, non-zero naming every violation).
  - `sheen_targets.md`: markdown table `| Material | Resource Type / Shader | Surface Class | Plate 04 Target | Target Params (exact .tres keys) |`.

- [ ] **Step 1: Convert concept plates 01, 02, 04 from `.webp` to PNG copies in vault refs**

Run:
```bash
REFS="/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/assets/maro-bell-concept-pack"
for f in 01-master-aerial-v3-walkable 02-eyelevel-plaza-to-maro-bell 04-architecture-foliage-style-sheet; do
  sips -s format png "$REFS/$f.webp" --out "$REFS/$f.png"
done
ls -lh "$REFS"/*.png
```
Expected: 3 `.png` files created beside the `.webp` plates.

- [ ] **Step 2: Write `concept_inventory.md` and run independent falsifier check against plates 01, 02, 04**

Create `tools/town_pipeline_v3/hero_corner/concept_inventory.md` seeded from vault `Refs/Feedback/building-maro-bell-v3/town-vs-concept-inventory.md` (including rows D5, F7, G3: stair/plaza planters and banners, "20+"), with columns: `Row ID | Type | Category (structural|prop|foliage|material) | Count | Size (m) | Colour / Material | Plate Ref | Status`.
Dispatch an unprimed `Model: "pro"` falsifier subagent (using `atlas-3d` `vision_qa` / `codex_qa` on the PNG plates) to verify every row against plates 01, 02, 04 before any piece is built; apply any missing/wrong row corrections.

- [ ] **Step 3: Write the pre-registered failing test `tools/town_pipeline_v3/hero_corner/test_hero_plan.py`**

```python test:tools/town_pipeline_v3/hero_corner/test_hero_plan.py
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLAN_PATH = Path("tools/town_pipeline_v3/hero_corner/hero_corner_plan.json")
LINTER_PATH = Path("tools/town_pipeline_v3/hero_corner/lint_hero_plan.py")


class TestHeroPlan(unittest.TestCase):
    def test_checked_in_plan_passes_linter(self) -> None:
        self.assertTrue(PLAN_PATH.exists(), f"Missing {PLAN_PATH}")
        res = subprocess.run(
            [sys.executable, str(LINTER_PATH), "--plan", str(PLAN_PATH)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)

    def test_stair_geometry_and_datum_invariants(self) -> None:
        plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
        st = plan["grand_stair"]
        total_run = st["flights"] * st["risers_per_flight"] * st["tread_m"] + st["landings"] * st["landing_len_m"] + st["head_landing_m"]
        total_rise = st["flights"] * st["risers_per_flight"] * st["riser_m"]
        pitch_deg = math.degrees(math.atan2(st["riser_m"], st["tread_m"]))
        self.assertAlmostEqual(total_run, 70.0, delta=0.02)
        self.assertAlmostEqual(total_rise, 12.0, delta=0.02)
        self.assertLessEqual(pitch_deg, 34.0)
        self.assertAlmostEqual(st["clear_width_m"] + 2 * st["cheek_width_m"], 20.4, delta=0.02)
        self.assertEqual(st["newel_count"], 20)

        arch = plan["bell_arch"]
        self.assertAlmostEqual(arch["main_block_top_y_plaza"], 46.5, delta=0.1)
        self.assertAlmostEqual(arch["turret_top_y_plaza"], 54.0, delta=0.1)
        self.assertAlmostEqual(arch["spire_top_y_plaza"], 65.0, delta=0.1)

        wing_wall_top = plan["wings"][0]["wall_top_y_plaza"]
        wing_ridge_top = plan["wings"][0]["ridge_top_y_plaza"]
        pav_top = plan["pavilions"][0]["top_y_plaza"]
        self.assertAlmostEqual(wing_wall_top, 28.0, delta=0.1)
        self.assertAlmostEqual(wing_ridge_top, 32.6, delta=0.1)
        self.assertLess(pav_top, wing_wall_top)
        self.assertLess(wing_wall_top, arch["main_block_top_y_plaza"])

    def test_linter_rejects_bad_displaced_list_and_buried_pad(self) -> None:
        plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
        plan["displaced"]["houses"] = ["h011"]
        plan["terrace_tiers"][0]["floor_y_plaza"] = 1.0
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump(plan, tf)
            bad_path = Path(tf.name)
        try:
            res = subprocess.run(
                [sys.executable, str(LINTER_PATH), "--plan", str(bad_path)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            combined = res.stdout + res.stderr
            self.assertIn("displaced", combined.lower())
            self.assertIn("ground", combined.lower())
        finally:
            bad_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
```

Verify-Cmd: python3 -m unittest tools/town_pipeline_v3/hero_corner/test_hero_plan.py

- [ ] **Step 4: Run test to verify it fails**

Run: `python3 -m unittest tools/town_pipeline_v3/hero_corner/test_hero_plan.py`
Expected: FAIL (`Missing tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`).

- [ ] **Step 5: Run datum check against EXP greybox, generate `hero_corner_plan.json`, and implement `lint_hero_plan.py`**

1. Read arch/wing tops from EXP `world_plan.py` (`:1049-1074`) and confirm against the accepted greybox: main block `+46.5`, turret masonry tops `+54.0` (note: also record whether EXP's 9 m `bell-turret-spire` pyramids to `+63.0` are present in the accepted greybox), central spire apex `+65.0`, wing walls `+28.0`, wing ridge `+32.6` (each `± 0.1 m`; STOP and escalate to owner if any differs).
2. Write `tools/town_pipeline_v3/hero_corner/hero_corner_plan.json` with `source_plan_sha256` of vault `maro-bell-plan-v3.json`, all spec §2 table values, both west/east terrace tiers (`[166,123.5,189.8,150.5]` at `+4.8`, `[166,104,189.8,123.5]` at `+9.6`, mirrored about `x = 200`), both pavilions (`[172,108,180,116]` 9 m tall, top `+18.6`, mirrored), exact displaced list (`h011..h014`, `h017..h019`, trees `[14,21,22,23,24,26,27,35,45]`, `stair-walk-w/e` north of `y = 150.5`), rim arcade bays, 9 rim fronts, street-mouth pylon pairs, `C01..C08` cameras, and `zoo_hero` panel specs (`H01..H<n>`, `n = piece_types + 4`).
3. Implement `tools/town_pipeline_v3/hero_corner/lint_hero_plan.py` checking:
   - Required top-level keys & footprints present;
   - Stair sum `= 70.00 ± 0.02`, rise `= 12.00 ± 0.02`, pitch `<= 34°`, cheek width sum `= 20.40 ± 0.02`, 20 newels, landings 2 & 4 cheek openings `>= 3.0 m` level with `+4.8` and `+9.6`;
   - Ground rule `ground_y(y)`: `+6.0` for `y <= 100`, `0.0` for `y >= 174`, linear between; every pad/tier/terrace corner has `floor_y_plaza >= ground_y(corner_y)`;
   - Exact displaced house & tree lists match `["h011","h012","h013","h014","h017","h018","h019"]` and `[14,21,22,23,24,26,27,35,45]`, zero overlap with kept elements;
   - Skyline ordering: `pavilion_top < wing_wall_top < arch_main_block_top`.

- [ ] **Step 6: Run plan unit tests and linter**

Run: `python3 -m unittest tools/town_pipeline_v3/hero_corner/test_hero_plan.py`
Expected: PASS (3 tests).

- [ ] **Step 7: Write and run draw-call probe `tools/town_pipeline_v3/hero_corner/probe_draw_calls.gd` (A13)**

Create `tools/town_pipeline_v3/hero_corner/probe_draw_calls.gd` (`SceneTree` script using pure runtime `BoxMesh` + `MultiMeshInstance3D` so it needs no imported `.glb` assets) that reads `hero_corner_plan.json`, spawns placeholder boxes at the full hero corner instance count with `MultiMeshInstance3D` for repeated modules (balustrade, retaining wall, rim bay, newel, cheek, pylon, planter), renders 6 warmup + 12 measured frames in a `1280x720` `SubViewport`, prints `HERO_DRAW_CALL_PROBE draw_calls=<N> instances=<M> PASS|FAIL`, and exits non-zero if `draw_calls > 300`.
Run (passing an absolute script path):
```bash
/Users/pasitnusso/.local/bin/godot-bg --path game-client --script "$(pwd)/tools/town_pipeline_v3/hero_corner/probe_draw_calls.gd"
```
Expected: `HERO_DRAW_CALL_PROBE draw_calls=<=300 ... PASS` and exit 0. If `> 300`, STOP and revise module instancing plan before starting Task 2.

- [ ] **Step 8: Write `sheen_targets.md` and tune `game-client/assets/materials/maro_clean/*.tres`**

Inspect each hero material's actual `.tres` resource type and shader uniforms first (do not assume uniform names):
- `maro_clean_arch_painterly.gdshader` materials (`mat_roof_civic_indigo`, `mat_roof_maro_blue`, `mat_roof_terracotta`, `mat_roof_trim`, `mat_stone_coping`, `mat_brass`, `mat_wrought_iron`, `mat_ashlar`, `mat_plaster`, `mat_stone_plinth`, `mat_plaza_flagstone`, `mat_cobble`, `mat_oak_timber`, `mat_maro_banner`, `mat_fabric_*`): tune `roughness_base`, `specular_val`, `metallic_val` (where present), `edge_highlight_strength`.
- `StandardMaterial3D` (`mat_bronze_bell.tres`): tune `roughness`, `metallic`, `metallic_specular`.
- Distinct shaders (`mat_water_basin`, `mat_water_jet`, `mat_lantern_glass`, `mat_foliage_*`): record and tune their own actual `.tres` parameters.
Record every row with exact `.tres` keys and plate 04 glossy/matt class in `tools/town_pipeline_v3/hero_corner/sheen_targets.md`, and update the `.tres` files accordingly.

- [ ] **Step 9: Commit Task 1**

```bash
git add tools/town_pipeline_v3/hero_corner/ game-client/assets/materials/maro_clean/
git commit -m "feat(f-357): freeze hero corner plan, concept inventory, draw-call probe and sheen targets"
```

- [ ] **Step 10: Phase gate (Task 1)**

Verify `test_hero_plan.py` + `probe_draw_calls.gd` pass, run 1 consolidated `Model: "pro"` reviewer on Task 1 diff, remediate any findings, re-verify.

---

### Task 2: Pre-Export Mesh Validation, 2.8 MiB Cap & Parametric Hero Kit Builders

**Files:**
- Modify: `tools/blender/maro_clean_kit/_maro_kit_common.py:783-896` (add `validate_hero_mesh` and `export_hero_glb`; leave `finalize_mesh_object` and `export_glb` unchanged for legacy pieces)
- Modify: `.agents/skills/godot-asset-integration/scripts/audit_godot_imports.py:70-138,225-229,805` (enforce `2_936_012` B cap on `hero_*.glb` AND include `hero_glb_size_violations` in `has_3d_violations()` so `--strict-3d` fails on oversized hero GLBs while legacy env GLBs keep `3_145_728` B)
- Create: `tools/blender/maro_clean_kit/build_clean_hero_stair.py`
- Create: `tools/blender/maro_clean_kit/build_clean_hero_arch.py`
- Create: `tools/blender/maro_clean_kit/build_clean_hero_plaza.py`
- Create: `tools/blender/maro_clean_kit/build_clean_hero_terrace.py`
- Create: `tools/blender/maro_clean_kit/build_clean_hero_dressing.py`
- Create: `tools/blender/maro_clean_kit/check_hero_sizes.py`
- Create: `tools/blender/maro_clean_kit/test_hero_export_fixtures.py`
- Create: `tools/blender/maro_clean_kit/test_hero_export_gate.py`
- Create: `tools/blender/maro_clean_kit/test_hero_sizes.py`
- Create: `game-client/assets/models/env/maro-clean/hero_*.glb` (and Godot `.glb.import` sidecars)

**Interfaces:**
- Consumes: `tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`, `tools/town_pipeline_v3/hero_corner/concept_inventory.md`, `_maro_kit_common.py`, `build_clean_harbor_and_vistas.py:141` (`build_quay_railing`).
- Produces:
  - `_maro_kit_common.HERO_TRI_LIMITS = {"small": 5_000, "medium": 20_000, "large": 40_000, "xlarge": 60_000}`
  - `_maro_kit_common.HERO_MAX_BYTES = 2_936_012`
  - `_maro_kit_common.validate_hero_mesh(bm: bmesh.types.BMesh, tier: str, name: str) -> dict` (welds a temporary copy at `1e-4 m` before sharp-edge split; asserts `boundary_edges == 0`, `non_manifold_edges == 0`, outward consistent winding with `recalc_normals=False` on checked copy, and `tris <= HERO_TRI_LIMITS[tier]`; raises `RuntimeError` naming the check on failure).
  - `_maro_kit_common.export_hero_glb(objects: list[bpy.types.Object], filename: str, tier: str, pre_split_bms: list[bmesh.types.BMesh], expected_min_y: float = 0.0, min_y_tol: float = 0.02) -> Path` (validates every pre-split BMesh, exports to `.tmp` sibling, checks `<= 2_936_012` B, atomically renames to `OUT_DIR / filename` on pass or unlinks `.tmp` and raises `RuntimeError` on fail leaving no `hero_*.glb`).
  - `check_hero_sizes.py --plan tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`: checks every `hero_*.glb` bounding box against plan within `± 0.02 m` AND stair cheek top `>= 0.95 m` above nosing line; exits non-zero naming piece + dimension on mismatch.

- [ ] **Step 1: Write pre-registered failing tests `test_hero_export_gate.py` (A3) and `test_hero_sizes.py` (A1, A2, R1)**

```python test:tools/blender/maro_clean_kit/test_hero_export_gate.py
import os
import shutil
import subprocess
import unittest
from pathlib import Path

OUT_DIR = Path("game-client/assets/models/env/maro-clean")
FIXTURE_SCRIPT = Path("tools/blender/maro_clean_kit/test_hero_export_fixtures.py")
BLENDER = os.environ.get("BLENDER") or (
    "/Applications/Blender.app/Contents/MacOS/Blender"
    if Path("/Applications/Blender.app/Contents/MacOS/Blender").exists()
    else (shutil.which("blender") or "blender")
)


class TestHeroExportGate(unittest.TestCase):
    def _run_blender_fixture(self, case: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [BLENDER, "--background", "--factory-startup", "--python-exit-code", "1",
             "--python", str(FIXTURE_SCRIPT), "--", case],
            capture_output=True,
            text=True,
        )

    def test_bad_fixtures_fail_and_leave_no_glb(self) -> None:
        for case, expected_token in [
            ("hero_bad_flipped", "winding"),
            ("hero_bad_open_edge", "manifold"),
            ("hero_bad_oversize", "2.8"),
        ]:
            target = OUT_DIR / f"{case}.glb"
            target.unlink(missing_ok=True)
            res = self._run_blender_fixture(case)
            self.assertNotEqual(res.returncode, 0, msg=f"{case} unexpectedly passed")
            self.assertIn(expected_token, (res.stdout + res.stderr).lower(), msg=res.stderr)
            self.assertFalse(target.exists(), msg=f"{target} should not exist after failed export")

    def test_good_fixture_succeeds(self) -> None:
        target = OUT_DIR / "hero_good_fixture.glb"
        target.unlink(missing_ok=True)
        try:
            res = self._run_blender_fixture("hero_good_fixture")
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            self.assertTrue(target.exists())
            self.assertLessEqual(target.stat().st_size, 2_936_012)
        finally:
            target.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
```

Verify-Cmd: python3 -m unittest tools/blender/maro_clean_kit/test_hero_export_gate.py

```python test:tools/blender/maro_clean_kit/test_hero_sizes.py
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECKER = Path("tools/blender/maro_clean_kit/check_hero_sizes.py")
PLAN = Path("tools/town_pipeline_v3/hero_corner/hero_corner_plan.json")


class TestHeroSizes(unittest.TestCase):
    def test_all_hero_glbs_match_plan_within_2cm(self) -> None:
        res = subprocess.run(
            [sys.executable, str(CHECKER), "--plan", str(PLAN)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
        self.assertIn("HERO_SIZES_CHECK PASS", res.stdout)

    def test_drift_over_2cm_fails_and_names_piece_and_dimension(self) -> None:
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        plan["grand_stair"]["clear_width_m"] += 0.05
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump(plan, tf)
            drifted = Path(tf.name)
        try:
            res = subprocess.run(
                [sys.executable, str(CHECKER), "--plan", str(drifted)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            out = (res.stdout + res.stderr).lower()
            self.assertIn("hero_stair_flight", out)
            self.assertIn("width", out)
        finally:
            drifted.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
```

Verify-Cmd: python3 -m unittest tools/blender/maro_clean_kit/test_hero_sizes.py

- [ ] **Step 2: Run both tests to verify they fail**

Run: `python3 -m unittest tools/blender/maro_clean_kit/test_hero_export_gate.py tools/blender/maro_clean_kit/test_hero_sizes.py`
Expected: FAIL (`test_hero_export_fixtures.py` and `check_hero_sizes.py` not created yet).

- [ ] **Step 3: Implement `validate_hero_mesh` & `export_hero_glb`, fixtures, and `audit_godot_imports.py --strict-3d` 2.8 MiB enforcement**

1. In `tools/blender/maro_clean_kit/_maro_kit_common.py`, add `HERO_TRI_LIMITS`, `HERO_MAX_BYTES = 2_936_012`, `validate_hero_mesh(bm, tier, name)`, and `export_hero_glb(...)`.
   - `validate_hero_mesh` copies `bm`, welds vertices at `dist=1e-4`, fails naming `manifold` if any edge has `len(e.link_faces) != 2`, fails naming `winding` if signed volume / face orientation is inverted or inconsistent WITHOUT calling `recalc_face_normals`, and fails naming `triangles` if `tris > HERO_TRI_LIMITS[tier]`.
   - `export_hero_glb` validates every pre-split BMesh, writes to `OUT_DIR / f".{filename}.tmp"`, fails naming `2.8 MiB` and unlinks `.tmp` if `st_size > HERO_MAX_BYTES`, and `os.replace`s into `OUT_DIR / filename`.
2. Create `tools/blender/maro_clean_kit/test_hero_export_fixtures.py` implementing `hero_bad_flipped`, `hero_bad_open_edge` (built with `recalc_normals=False`), `hero_bad_oversize` (> 2.8 MiB), and `hero_good_fixture`.
3. Update `.agents/skills/godot-asset-integration/scripts/audit_godot_imports.py` (`:70-138, 225-229, 805`): check `hero_*.glb` against `2_936_012` B into `hero_glb_size_violations`, and include `hero_glb_size_violations` in `has_3d_violations()` so `--strict-3d` exits non-zero on oversized hero GLBs while legacy env GLBs keep `3_145_728` B.
4. Run `python3 -m unittest tools/blender/maro_clean_kit/test_hero_export_gate.py` -> Expected: PASS.

- [ ] **Step 4: Implement the 5 parametric Blender 4.5 hero kit builders and export all `hero_*.glb` pieces**

Each builder loads `tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`, uses `_maro_kit_common.py` frozen material slots, bevels/stone variation/AO, origin at ground `min_y = 0`, and exports via `export_hero_glb`:
1. `build_clean_hero_stair.py`: `hero_stair_flight.glb` (18.0 x 2.4 x 10.0, 16 risers x 0.15, tread 0.625), `hero_stair_landing.glb` (18.0 x 3.5), `hero_stair_head_forecourt.glb` (18 x 6 + 32 wide to arch face), `hero_stair_cheek_flight.glb` (top `>= 0.95 m` above nosing line), `hero_stair_cheek_landing.glb`, `hero_stair_cheek_landing_open.glb` (opening `>= 3.0 m` for landings 2 & 4), `hero_stair_newel.glb` (1.3 x 1.3).
2. `build_clean_hero_arch.py`: `hero_arch_pier.glb`, `hero_arch_body.glb` (15 x 32 pointed opening), `hero_arch_upper.glb` (main block 34.5 + 4 corner turrets to 42, plus turret spire pyramids matching Task 1 Step 5 datum record), `hero_arch_spire.glb` (34.5 to 53), `hero_arch_bell_yoke.glb` (bell radius 4.5), `hero_arch_wing.glb` (18 x 10, walls 16 + gable to 20.6 above terrace).
3. `build_clean_hero_plaza.py`: `hero_fountain_basin.glb` (radius 12, 3 tiers; water uses `maro_fountain_water.gdshader` surfaces, never baked), `hero_plaza_paving_sector.glb` (ring sector r=12..36 with curb trim), `hero_rim_arcade_bay.glb` (4 m one-storey red-roof bay), `hero_street_pylon_pair.glb` (2 pylons + low rail).
4. `build_clean_hero_terrace.py`: `hero_balustrade_4m.glb` (grown from `build_quay_railing`, 4 m module, 1.0 m height), `hero_terrace_retaining_wall.glb` (4 m module with `-0.50 m` skirt), `hero_terrace_tier_pad.glb`, `hero_side_pavilion.glb` (8 x 8 x 9 m open pavilion).
5. `build_clean_hero_dressing.py`: planters, flower beds, banners, lanterns, clean Blender trees & bushes per `concept_inventory.md` (with `maro_v3_foliage_tree.gdshader` for foliage; small simple props may optionally be pulled from `mont-pc` local TRELLIS.2 if passing 1–2 m eye-level zoo QA).

Run all 5 builders with `${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender} --background --factory-startup --python-exit-code 1 --python <builder> -- --plan tools/town_pipeline_v3/hero_corner/hero_corner_plan.json`, then import in Godot headless (`/Users/pasitnusso/.local/bin/godot-bg --path game-client --import`).

- [ ] **Step 5: Implement `check_hero_sizes.py` and verify sizes + strict 3D import audit**

Implement `tools/blender/maro_clean_kit/check_hero_sizes.py` reading GLB binary JSON chunks (`POSITION` accessor `min`/`max`) and checking every `hero_*.glb` against `hero_corner_plan.json` within `± 0.02 m` (including assembled stair run 70.00 / rise 12.00 / cheek width 20.40, stair cheek top `>= 0.95 m` above nosing line, and assembled arch 32 x 12 / opening 15 x 32 / tops +46.5, +54.0, +65.0 / wing front 68.00).
Run:
```bash
python3 -m unittest tools/blender/maro_clean_kit/test_hero_export_gate.py tools/blender/maro_clean_kit/test_hero_sizes.py
python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d
```
Expected: Both unit test suites PASS and `--strict-3d` exits 0.

- [ ] **Step 6: Commit Task 2**

```bash
git add tools/blender/maro_clean_kit/ .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py game-client/assets/models/env/maro-clean/hero_*.glb game-client/assets/models/env/maro-clean/hero_*.glb.import
git commit -m "feat(f-357): add hero pre-export 2.8 MiB gate and parametric Blender hero kit"
```

- [ ] **Step 7: Phase gate (Task 2)**

Verify `test_hero_export_gate.py`, `test_hero_sizes.py`, and `audit_godot_imports.py --strict-3d` pass; run `Model: "pro"` code review + `atlas-3d` `glb_inspect` spot-check on key hero GLBs; remediate and re-verify.

---

### Task 3: Asset Zoo Hero Exhibit Group, H Panels & `HERO_*` Checks

**Files:**
- Modify: `game-client/scenes/towns/maro_bell_asset_zoo.tscn` (add `Exhibits/Hero` group at `X >= +160 m`, `>= 120 m` from legacy exhibits; legacy nodes untouched)
- Modify: `game-client/src/World/MaroBellAssetZoo.cs:175-186,910-1006,1111-1236,1513-1563` (add Hero colliders, `H01..H<n>` panels, `HERO_GROUNDING_CHECK`, `HERO_STAIRS_CHECK`, `HERO_ARCH_CHECK`, hero GPU benchmark, and shadow distance boost to `120.0f` during Hero panel capture; legacy checks untouched)
- Create: `tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py`

**Interfaces:**
- Consumes: `game-client/assets/models/env/maro-clean/hero_*.glb`, `tools/town_pipeline_v3/hero_corner/hero_corner_plan.json` (`zoo_hero.offset_x`, `zoo_hero.panels`, expected base Ys).
- Produces:
  - Zoo stdout lines on `ATLAS_VERIFY_ASSET_ZOO=1`: `HERO_GROUNDING_CHECK total=<N> floating=0 ... PASS`, `HERO_STAIRS_CHECK ... PASS`, `HERO_ARCH_CHECK ... PASS`, `HERO_PERF gpu_med_ms=<val> ... PASS`, `VERDICT PASS`.
  - Rendered PNGs in `RenderOutDir` (`/tmp/maro-clean-zoo-renders`): legacy `Z01..Z12` unchanged + `H01..H<n>` (1–2 m eye-level per piece type, 2 assembly panels, 2 look-up panels at 20 m and 60 m from the 65 m arch).

- [ ] **Step 1: Write pre-registered failing test `tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py` (A4)**

```python test:tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

ZOO_TSCN = Path("game-client/scenes/towns/maro_bell_asset_zoo.tscn")
PLAN_PATH = Path("tools/town_pipeline_v3/hero_corner/hero_corner_plan.json")
RENDER_DIR = Path("/tmp/maro-clean-zoo-renders")
GODOT_BG = "/Users/pasitnusso/.local/bin/godot-bg"
LEGACY_Z_PANELS = [
    "Z01_Ground_Curb_Grass.png", "Z02_Tree_Emerald.png", "Z03_Tree_Blossom_Bushes.png",
    "Z04_Fountain_Water.png", "Z05_Fountain_Astrolabe.png", "Z06_Townhouse_Facade.png",
    "Z07_Townhouse_Door_Detail.png", "Z08_Townhouse_WalkIn.png", "Z09_Terrace_Stairs.png",
    "Z10_Market_Stall_Lantern.png", "Z11_Banner_Hydrangea.png", "Z12_Promenade_Overview.png",
]


def _strip_hero_nodes(tscn_text: str) -> str:
    blocks = re.split(r"(?m)(?=^\[node )", tscn_text)
    kept = []
    for blk in blocks:
        if blk.startswith("[node ") and (
            'name="Hero"' in blk.splitlines()[0] or 'parent="Exhibits/Hero' in blk.splitlines()[0]
        ):
            continue
        kept.append(blk)
    return "".join(kept)


class TestZooHeroGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        build = subprocess.run(["dotnet", "build", "game-client/GameClient.csproj"], capture_output=True, text=True)
        if build.returncode != 0:
            raise RuntimeError(f"dotnet build failed:\n{build.stdout}\n{build.stderr}")

    def _run_zoo(self, scene_res: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["ATLAS_VERIFY_ASSET_ZOO"] = "1"
        return subprocess.run(
            [GODOT_BG, "--path", "game-client", scene_res],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_zoo_passes_with_hero_group_and_emits_all_z_and_h_panels(self) -> None:
        plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
        res = self._run_zoo("res://scenes/towns/maro_bell_asset_zoo.tscn")
        out = res.stdout + res.stderr
        self.assertEqual(res.returncode, 0, msg=out[-2000:])
        for token in ("VERDICT PASS", "HERO_GROUNDING_CHECK", "floating=0", "HERO_STAIRS_CHECK PASS", "HERO_ARCH_CHECK PASS", "HERO_PERF gpu_med_ms="):
            self.assertIn(token, out)
        m = re.search(r"HERO_PERF gpu_med_ms=([0-9.]+)", out)
        self.assertIsNotNone(m)
        self.assertLessEqual(float(m.group(1)), 8.0)
        for zfile in LEGACY_Z_PANELS:
            self.assertTrue((RENDER_DIR / zfile).exists(), msg=f"Missing legacy {zfile}")
        for panel in plan["zoo_hero"]["panels"]:
            self.assertTrue((RENDER_DIR / panel["file"]).exists(), msg=f"Missing {panel['file']}")

    def test_zoo_fails_when_hero_group_removed(self) -> None:
        text = ZOO_TSCN.read_text(encoding="utf-8")
        self.assertIn('[node name="Hero"', text)
        tmp_scene = Path("game-client/scenes/towns/_tmp_zoo_no_hero.tscn")
        tmp_scene.write_text(_strip_hero_nodes(text), encoding="utf-8")
        try:
            res = self._run_zoo("res://scenes/towns/_tmp_zoo_no_hero.tscn")
            out = res.stdout + res.stderr
            self.assertTrue(res.returncode != 0 or "VERDICT FAIL" in out, msg="Zoo must fail without Hero group")
        finally:
            tmp_scene.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
```

Verify-Cmd: python3 -m unittest tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py`
Expected: FAIL (`[node name="Hero"` not yet in `maro_bell_asset_zoo.tscn`).

- [ ] **Step 3: Add `Exhibits/Hero` to `maro_bell_asset_zoo.tscn`**

Append a `[node name="Hero" type="Node3D" parent="Exhibits"]` subtree at `transform = Transform3D(..., 160, 0, 0)` (`>= 120 m` from legacy exhibits) containing:
- One instance of every `hero_*.glb` piece type laid out along the Hero promenade;
- One assembled stair exhibit (`HeroStairAssembly`: 1 flight + landing + cheeks + newels);
- One assembled arch exhibit (`HeroArchAssembly`: 2 piers + arch body + upper body + spire + bell/yoke + mirrored wings) with `15 x 32 m` clear walk-through opening;
- Grounding pad underneath `Exhibits/Hero` at `Y = 0`.
Keep all existing `Ground/*`, `Exhibits/Exhibit1..5`, and legacy camera coordinates completely unchanged.

- [ ] **Step 4: Implement `HERO_*` checks, `H01..H<n>` panels, and hero GPU benchmark in `MaroBellAssetZoo.cs`**

In `game-client/src/World/MaroBellAssetZoo.cs`:
1. In `BuildZooCollidersAndOcclusion()`: build Hero colliders (ramp collider for `HeroStairAssembly` flight from nosing to nosing + landing box, arch pier colliders leaving `15 m` central opening clear, ground pad box).
2. Add `VerifyHeroGroundingCheck()`: reads expected base Y per Hero exhibit from `hero_corner_plan.json` (fails immediately if `Exhibits/Hero` is missing), asserts `floating == 0`, prints `HERO_GROUNDING_CHECK total=<N> floating=0 ... PASS|FAIL`.
3. Add `VerifyHeroStairsCheckAsync()`: drives `_playerBody` from foot of `HeroStairAssembly` up the 16-riser flight onto the landing (rise 2.40 m), asserts end `Y` in `[2.35, 2.50]`, prints `HERO_STAIRS_CHECK ... PASS|FAIL`.
4. Add `VerifyHeroArchCheckAsync()`: drives `_playerBody` through the `15 x 32 m` opening of `HeroArchAssembly` from south to north without snagging, prints `HERO_ARCH_CHECK ... PASS|FAIL`.
5. Add `CaptureHeroPanelsAsync()`: temporarily raises the sun's `DirectionalShadowMaxDistance` from `65.0f` to `120.0f` (restored in `finally`) so the 60 m look-up shot on the 65 m arch is never shadow-clipped, and renders `H01..H<n>` from `hero_corner_plan.json` into `RenderOutDir` (`/tmp/maro-clean-zoo-renders`); fails if any panel is missing.
6. Add `RunHeroGpuBenchmarkAsync()`: measures 12 frames on the Hero overview camera, asserts `gpu_med_ms <= 8.0`, prints `HERO_PERF gpu_med_ms=... PASS|FAIL`.
7. Invoke these from `RunVerificationAsync()` AFTER legacy `Z01..Z12` and legacy GPU benchmark so legacy outputs are unchanged.

- [ ] **Step 5: Run `test_zoo_hero_gate.py`**

Run: `python3 -m unittest tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py`
Expected: `dotnet build` succeeds and both tests PASS.

- [ ] **Step 6: Commit Task 3**

```bash
git add game-client/scenes/towns/maro_bell_asset_zoo.tscn game-client/src/World/MaroBellAssetZoo.cs tools/town_pipeline_v3/hero_corner/test_zoo_hero_gate.py
git commit -m "feat(f-357): add Asset Zoo Hero exhibit group, H panels and HERO_* checks"
```

- [ ] **Step 7: Phase gate (Task 3)**

Verify `test_zoo_hero_gate.py` passes, run `Model: "pro"` code review on C# + `.tscn` diff, remediate and re-verify.

---

### Task 4: Manifest Rows, Review-Surface Zoo Sheet, Slice 1 QA Gates & Documentation

**Files:**
- Modify: `game-client/assets/catalog-manifest.json` (add curated `env:hero_*` rows for every `hero_*.glb` with `source`: `"blender"` or `"mont-pc-trellis2"`)
- Modify: `game-client/assets/.thumbs/` (baked thumbnails + `.thumbs/index.json` hashes for every new `env:hero_*` entry)
- Create: `tools/town_pipeline_v3/hero_corner/check_hero_manifest.py` (enforces R9/A10: manifest source present, tri tier, `<= 2.8 MiB`, structural/tree/bush ban on `mont-pc-trellis2`)
- Create: `tools/town_pipeline_v3/hero_corner/check_sheen_targets.py` (enforces R7/A8: validates `.tres` values against `sheen_targets.md` and checks recorded visual sheen audit has 0 mismatches)
- Create: `tools/town_pipeline_v3/hero_corner/build_review_sheet.py` (generates side-by-side HTML, `sheet-manifest.json`, and committed `hero-zoo-gate-stamp.json` under `content/studio/hero-corner/zoo-sheet/`, copying vault PNG plates compressed `< 2 MB` into `refs/`)
- Create: `scripts/tests/hero-corner-sheet.test.mjs`
- Create: `scripts/tests/precheck-hero-corner.test.mjs` (R11 selection test)
- Modify: `scripts/precheck.sh` (add Slice 1 `hero_corner_gate` in `PIPELINE_SUB_GATES` / `SERIAL_PLAN` / completeness table, non-fastpath for `hero_corner/*.md`)
- Modify: `scripts/tests/precheck-pipeline-char.test.mjs` (sync sub-gate list with `precheck.sh`)
- Modify: `tools/town_pipeline_v3/README.md` (document F-357 Slice 1 hero kit, plan lint, draw-call probe, zoo Hero group, and review sheet)

**Interfaces:**
- Consumes: `/tmp/maro-clean-zoo-renders/H*.png`, vault PNG plates `01`, `02`, `04`, `sheen_targets.md`, `concept_inventory.md`.
- Produces:
  - Committed sheet & stamp under `content/studio/hero-corner/zoo-sheet/` (`index.html`, `sheet-manifest.json`, `hero-zoo-gate-stamp.json`, `sheen_audit.json`, `renders/H*.png`, `refs/*.png` each `< 2 MB`).
  - Served URLs: local worktree observatory `http://127.0.0.1:<port>/content/studio/hero-corner/zoo-sheet/index.html` and edit host `https://atlas-edit.joymify.local.com/content/studio/hero-corner/zoo-sheet/index.html` (via `static_mounts.MOUNT_DIRS` `"content/studio"`).

- [ ] **Step 1: Write pre-registered failing tests `scripts/tests/hero-corner-sheet.test.mjs` (A9) and `scripts/tests/precheck-hero-corner.test.mjs` (R11)**

```javascript test:scripts/tests/hero-corner-sheet.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const SHEET_DIR = path.resolve("content/studio/hero-corner/zoo-sheet");
const SHEET_HTML = path.join(SHEET_DIR, "index.html");
const SHEET_META = path.join(SHEET_DIR, "sheet-manifest.json");
const STAMP_PATH = path.resolve(process.env.HERO_ZOO_STAMP || path.join(SHEET_DIR, "hero-zoo-gate-stamp.json"));
const SHEET_URL = process.env.HERO_SHEET_URL || "";

function sha256File(p) {
  return crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
}

test("hero zoo sheet contains every checked H panel paired with a PNG plate and matching gate stamp hashes", () => {
  assert.ok(fs.existsSync(SHEET_HTML), `Missing ${SHEET_HTML}`);
  assert.ok(fs.existsSync(SHEET_META), `Missing ${SHEET_META}`);
  assert.ok(fs.existsSync(STAMP_PATH), `Missing gate stamp ${STAMP_PATH}`);

  const html = fs.readFileSync(SHEET_HTML, "utf8");
  const meta = JSON.parse(fs.readFileSync(SHEET_META, "utf8"));
  const stamp = JSON.parse(fs.readFileSync(STAMP_PATH, "utf8"));

  assert.ok(Object.keys(stamp.render_hashes || {}).length > 0, "Gate stamp has no render_hashes");
  for (const [filename, expectedHash] of Object.entries(stamp.render_hashes)) {
    const row = (meta.rows || []).find((r) => r.render === filename);
    assert.ok(row, `Render ${filename} missing from sheet-manifest.json`);
    assert.ok(row.plate && row.plate.endsWith(".png"), `Render ${filename} missing paired PNG plate`);
    assert.ok(html.includes(filename), `Render ${filename} missing from index.html`);
    assert.ok(html.includes(row.plate), `Paired plate ${row.plate} missing from index.html`);
    const actualHash = sha256File(path.join(SHEET_DIR, "renders", filename));
    assert.equal(actualHash, expectedHash, `Hash mismatch for ${filename}`);
  }
});

test("hero zoo sheet URL returns HTTP 200 when HERO_SHEET_URL is set", async () => {
  if (!SHEET_URL) return;
  const res = await fetch(SHEET_URL);
  assert.equal(res.status, 200, `Expected 200 from ${SHEET_URL}, got ${res.status}`);
  const body = await res.text();
  assert.ok(body.includes("Maro Bell Hero Corner"), "Sheet title missing from served page");
});
```

Verify-Cmd: node --test scripts/tests/hero-corner-sheet.test.mjs

```javascript test:scripts/tests/precheck-hero-corner.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

test("hero_corner_gate is selected for hero kit, plan, zoo and material changes", () => {
  for (const p of [
    "tools/town_pipeline_v3/hero_corner/hero_corner_plan.json",
    "tools/blender/maro_clean_kit/build_clean_hero_stair.py",
    "game-client/scenes/towns/maro_bell_asset_zoo.tscn",
    "game-client/assets/materials/maro_clean/mat_roof_civic_indigo.tres",
  ]) {
    const out = execFileSync("bash", ["scripts/precheck.sh", "--print-hero-corner-selector"], {
      input: `${p}\n`,
      encoding: "utf8",
    }).trim();
    assert.equal(out, "RUN", `Expected hero_corner_gate RUN for ${p}, got ${out}`);
  }
});
```

Verify-Cmd: node --test scripts/tests/precheck-hero-corner.test.mjs

- [ ] **Step 2: Run both tests to verify they fail**

Run: `node --test scripts/tests/hero-corner-sheet.test.mjs scripts/tests/precheck-hero-corner.test.mjs`
Expected: FAIL (`Missing content/studio/hero-corner/zoo-sheet/index.html` and unknown flag `--print-hero-corner-selector`).

- [ ] **Step 3: Add `env:hero_*` manifest rows, bake thumbnails, and implement `check_hero_manifest.py` (R9, A10)**

1. Add one curated `env:hero_*` entry per `hero_*.glb` in `game-client/assets/catalog-manifest.json` (`"render": "model3d"`, `"kind": "environment"`, `"source": "blender"` or `"mont-pc-trellis2"`, `"license": "CC0"`, `"tier": "hero"`).
2. Bake thumbnails under `game-client/assets/.thumbs/` via `node scripts/bake_thumbnails.mjs` (using `/Applications/Blender.app/Contents/MacOS/Blender`).
3. Implement `tools/town_pipeline_v3/hero_corner/check_hero_manifest.py` enforcing R9/A10: every `hero_*.glb` has a `catalog-manifest.json` row naming its `source`, fits its triangle tier and `<= 2,936,012` B, and NO structural piece, tree, or bush uses `source == "mont-pc-trellis2"`.
4. Run:
```bash
node scripts/check_asset_manifest.mjs
python3 tools/town_pipeline_v3/hero_corner/check_hero_manifest.py
```
Expected: both exit 0.

- [ ] **Step 4: Run Slice 1 Visual, Instrument v2, Sheen & Independent Checker Gates on `/tmp/maro-clean-zoo-renders` (R6, R7, R10)**

1. Run `atlas-3d` `jev_qa` on `/tmp/maro-clean-zoo-renders/H*.png`.
2. Run `atlas-3d` `codex_qa` side-by-side against the vault PNG copies of plates `01`, `02`, `04` (`>= 8.5`), Instrument v2 grading (`grading-template.md`: `L1, L2, C1, C2, C3` = 0 mismatch, 3 runs per view majority; `M3` in 0.55–0.70), and `concept_inventory.md` row check (0 MISSING).
3. Implement `tools/town_pipeline_v3/hero_corner/check_sheen_targets.py`, record visual plate-04 verdict per material into `sheen_audit.json`, and run `python3 tools/town_pipeline_v3/hero_corner/check_sheen_targets.py` (0 mismatches — R7/A8).
4. Run an unprimed independent `Model: "pro"` checker on the exact same build (verifying hero GLB count in worktree matches).
5. If any check fails, fix the kit/material/zoo, re-run Tasks 2–3 verification, and re-gate before proceeding.

- [ ] **Step 5: Build the review sheet and run `hero-corner-sheet.test.mjs` against the served page (A9)**

Implement `tools/town_pipeline_v3/hero_corner/build_review_sheet.py` copying `/tmp/maro-clean-zoo-renders/H*.png` and vault PNG plates (downscaled/compressed `< 2 MB` each to stay under `raw_blob_guard`) into `content/studio/hero-corner/zoo-sheet/{renders,refs}/`, writing `hero-zoo-gate-stamp.json`, `sheet-manifest.json`, and `index.html`.
Run:
```bash
python3 tools/town_pipeline_v3/hero_corner/build_review_sheet.py \
  --renders /tmp/maro-clean-zoo-renders \
  --vault-refs "/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/assets/maro-bell-concept-pack" \
  --out content/studio/hero-corner/zoo-sheet
node --test scripts/tests/hero-corner-sheet.test.mjs
```
Start the local observatory server from the F-357 worktree and verify HTTP 200 with `HERO_SHEET_URL="http://127.0.0.1:<port>/content/studio/hero-corner/zoo-sheet/index.html" node --test scripts/tests/hero-corner-sheet.test.mjs` (and re-test `https://atlas-edit.joymify.local.com/content/studio/hero-corner/zoo-sheet/index.html` once published to the edit host).

- [ ] **Step 6: Wire Slice 1 `hero_corner_gate` in `scripts/precheck.sh` and update `tools/town_pipeline_v3/README.md`**

1. In `scripts/precheck.sh`, add `HERO_CORNER_PATHS`, `--print-hero-corner-selector`, and `hero_corner_gate` in `SERIAL_PLAN` / completeness table (updating `scripts/tests/precheck-pipeline-char.test.mjs` in sync and excluding `tools/town_pipeline_v3/hero_corner/*.md` from `docs_fastpath_paths_eligible()`), running `lint_hero_plan.py`, `check_hero_sizes.py`, `check_hero_manifest.py`, `check_sheen_targets.py`, `test_hero_plan.py`, and `hero-corner-sheet.test.mjs` (against the committed sheet + stamp).
2. Update `tools/town_pipeline_v3/README.md` with a concise "Hero Corner (F-357) — Slice 1 Zoo Kit" section documenting the plan file, linter, draw-call probe, kit builders, zoo Hero checks, and review sheet command.
3. Run:
```bash
node --test scripts/tests/precheck-hero-corner.test.mjs scripts/tests/precheck-pipeline-char.test.mjs scripts/tests/hero-corner-sheet.test.mjs
./scripts/precheck.sh
python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d
```
Expected: all exit 0.

- [ ] **Step 7: Commit Task 4 & Final Slice 1 Gate**

```bash
git add game-client/assets/catalog-manifest.json game-client/assets/.thumbs/ tools/town_pipeline_v3/hero_corner/ content/studio/hero-corner/ scripts/tests/hero-corner-sheet.test.mjs scripts/tests/precheck-hero-corner.test.mjs scripts/tests/precheck-pipeline-char.test.mjs scripts/precheck.sh tools/town_pipeline_v3/README.md
git commit -m "feat(f-357): add hero manifest rows, zoo review sheet, precheck gate and README docs"
```

Run final AIOS review chain (`aios-verifier` on `flash`, parallel `aios-reviewer` + `aios-silent-failures` on `pro`, remediate once, then `aios-falsifier` on `pro` against full Slice 1 criteria) before sending the tested edit-host sheet link to the owner for Checkpoint 1.

---

## Audit Trail

- **2026-12-07 `self-grill-audit` (independent `Model: "pro"` auditor):** Caught 3 CRITICAL, 6 HIGH, 2 MEDIUM findings — all applied above:
  - Fixed `RenderOutDir` mismatch (`/tmp/maro-asset-zoo-renders` -> `/tmp/maro-clean-zoo-renders`).
  - Wired `hero_glb_size_violations` into `audit_godot_imports.py`'s `has_3d_violations()` so `--strict-3d` enforces 2.8 MiB on `hero_*.glb`.
  - Fixed `precheck.sh` integration (`SERIAL_PLAN`, `precheck-pipeline-char.test.mjs`, committed gate stamp for clean worktree/CI determinism, non-fastpath for `hero_corner/*.md`, added R11 `precheck-hero-corner.test.mjs`).
  - Differentiated `.tres` resource/shader parameter keys per material in `sheen_targets.md` and added executable `check_sheen_targets.py` + `sheen_audit.json`.
  - Added `game-client/assets/.thumbs/` to `git add`, unified Blender path (`${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}`), and added `check_hero_manifest.py` for R9/A10.
  - Added Instrument v2 (`L1, L2, C1, C2, C3`, `M3`) to Task 4 Step 4 (R6).
  - Added `> 0.02 m` negative drift test to `test_hero_sizes.py` (R1) and stair cheek `>= 0.95 m` height check to `check_hero_sizes.py`.
  - Added `HERO_PERF gpu_med_ms <= 8.0`, `Z01..Z12` checks, `dotnet build`, clean `.tscn` node-block stripping, and `DirectionalShadowMaxDistance = 120.0f` during Hero capture in Task 3.
  - Noted EXP `bell-turret-spire` pyramids (`+63.0`) in Task 1 Step 5 datum check & Task 2 Step 4.
  - Fixed `probe_draw_calls.gd` to use an absolute script path with pure runtime `BoxMesh`/`MultiMeshInstance3D`, and `build_review_sheet.py` to copy `< 2 MB` PNG plates into `content/studio/hero-corner/zoo-sheet/refs/` with worktree + edit-host URL verification.
