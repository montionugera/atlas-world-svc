"""F-343: early map parity EV-1..EV-4, WORLD-06 live locks, lakeside_peninsula solver, loader and compiler fixes."""

from __future__ import annotations

import copy
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import compile_world_maps as cwm
import early_map_parity as emp
import step5_qa_gate as qa
import world_topology_gates as wtg
from test_world_topology_gates import _mirror

STUDIO = ROOT / "content" / "studio"
HB = "continent-01-hearthbloom-basin"
VERDANT = "continent-04-verdant"
GATE = ROOT / "scripts" / "step5_qa_gate.py"
TOWN = "town-lantern-hollow"
PLAN = "game-client/assets/data/towns/maro_bell_v3_town.json"
# Live Hearthbloom km at 100 px/km, times the live L0 km scale (0.4 at 250 px/km).
K = wtg.DEFAULT_PX_PER_KM / wtg.resolve_px_per_km(STUDIO)


def k(v: float, nd: int = 3) -> float:
    return v if K == 1.0 else round(v * K, nd)


BROKEN_XY = (k(8.069), k(7.481))
PENINSULA_XY = (k(7.80), k(6.20))
LIVE_LOCK = json.loads((STUDIO / "world-topology.json").read_text(encoding="utf-8"))["town_locks"][0]
PENINSULA_LOCK = {
    **LIVE_LOCK,
    "placement": "lakeside_peninsula",
    "status": "locked_phase4",
    "map_tier": "capital",
    "water_wrap_dirs": ["SE", "S", "SW", "W"],
    "dry_dirs": ["N", "NE", "E"],
    "town_3d_plan": PLAN,
}


def live_step4(cid: str = HB) -> dict:
    return json.loads((STUDIO / "maps" / "step4" / f"{cid}-step4.json").read_text(encoding="utf-8"))


def broken_step4() -> dict:
    """Live Hearthbloom Step 4 with Maro Bell pinned to the pre-fix (8.069, 7.481) shore."""
    doc = live_step4()
    town = next(n for n in doc["nodes"] if n["id"] == TOWN)
    town["x_km"], town["y_km"] = BROKEN_XY
    return doc


@pytest.fixture
def out_dir():
    """Cards never go under /tmp (qa_dir_failures), so tests write under the gitignored build/."""
    d = ROOT / "build" / "test-early-parity"
    shutil.rmtree(d, ignore_errors=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def run_gate(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GATE), *args], cwd=ROOT, capture_output=True, text=True)


# ---------------------------------------------------------------- RED
def test_ev1_cli_blocks_the_unfixed_hearthbloom_shore(tmp_path: Path, out_dir: Path) -> None:
    s4 = tmp_path / "step4"
    s4.mkdir()
    (s4 / f"{HB}-step4.json").write_text(json.dumps(broken_step4()), encoding="utf-8")
    res = run_gate("--check-early-parity", "--continent", HB, "--step4-dir", str(s4), "--out-dir", str(out_dir))
    assert res.returncode == 1, res.stdout + res.stderr
    assert "Traceback" not in res.stderr
    for d in ("SE", "S", "SW"):
        assert f"EV-1: {d} must be water but Step 4 water_frac 0.00" in res.stderr
    assert (out_dir / f"_early_parity_{HB}.png").is_file()


def test_ev1_fails_closed_without_bearings_or_plan() -> None:
    lock = {k: v for k, v in LIVE_LOCK.items() if k not in {"water_wrap_dirs", "dry_dirs", "town_3d_plan"}}
    node = next(n for n in broken_step4()["nodes"] if n["id"] == TOWN)
    failures, _ = emp.check_town(broken_step4(), node, lock, None, "t")
    assert any("no water_wrap_dirs/dry_dirs and no 3D town plan" in f for f in failures)


def test_ev1_rejects_lock_bearings_that_contradict_the_3d_plan() -> None:
    doc = broken_step4()
    node = next(n for n in doc["nodes"] if n["id"] == TOWN)
    node["x_km"], node["y_km"] = PENINSULA_XY
    lock = {**PENINSULA_LOCK, "water_wrap_dirs": ["SE", "S", "SW", "W", "N"], "dry_dirs": ["NE", "E"]}
    failures, _ = emp.check_town(doc, node, lock, emp.load_town_plan(ROOT / PLAN), "t")
    assert any("lock water_wrap_dir N but 3D plan has 0.00 water" in f for f in failures)


def _plan(path: Path, radius_m: float) -> None:
    nodes = [{"id": f"n{i}", "x": round(radius_m * math.sin(i * math.pi / 4), 3), "z": round(-radius_m * math.cos(i * math.pi / 4), 3)} for i in range(8)]
    path.write_text(json.dumps({"nodes": nodes, "water": [], "gates": []}), encoding="utf-8")


def _two_capitals(tmp_path: Path, radius_m: float, gap_km: float) -> list[str]:
    root = tmp_path / "repo"
    studio = root / "content" / "studio"
    studio.mkdir(parents=True)
    _plan(root / "plan.json", radius_m)
    locks = [
        {"town_id": t, "name": t, "region_id": "c", "district_id": "district-a", "status": "locked_phase4", "map_tier": "capital",
         "placement": "inland", "lake_id": "none", "shore_dirs": ["N"], "water_wrap_dirs": ["N"], "dry_dirs": ["S"], "town_3d_plan": "plan.json"}
        for t in ("town-a", "town-b")
    ]
    (studio / "world-topology.json").write_text(json.dumps({"town_locks": locks}), encoding="utf-8")
    doc = {
        "frame_km": {"width_km": 4.0, "height_km": 4.0, "px_per_km": 100},
        "landmass_km": [[0, 0], [4, 0], [4, 4], [0, 4]],
        "hydrology": [],
        "routes": [],
        "nodes": [
            {"id": "town-a", "kind": "town", "district_id": "district-a", "x_km": 1.0, "y_km": 2.0},
            {"id": "town-b", "kind": "town", "district_id": "district-a", "x_km": 1.0 + gap_km, "y_km": 2.0},
        ],
    }
    s4 = tmp_path / "step4"
    s4.mkdir()
    (s4 / "c-step4.json").write_text(json.dumps(doc), encoding="utf-8")
    out = ROOT / "build" / "test-early-parity"
    try:
        return [f for f in qa.check_early_parity_gate(["c"], s4, out, studio) if "EV-3" in f]
    finally:
        shutil.rmtree(out, ignore_errors=True)


def test_ev3_blocks_oversized_capitals_160px_apart(tmp_path: Path) -> None:
    failures = _two_capitals(tmp_path, 150.0, 1.60)
    text = "\n".join(failures)
    assert "town icons town-a / town-b overlap (160 px < 90 + 90 + 20 px)" in text
    assert "3D radius 150.0 m > 110 m budget for tier capital" in text
    assert "2D icon radius 90 px > 60 px budget for tier capital" in text


def test_ev3_passes_in_budget_capitals_160px_apart(tmp_path: Path) -> None:
    assert _two_capitals(tmp_path, 95.0, 1.60) == []


def _spacing_at(xy: tuple[float, float], siblings_km: dict[str, float] | None = None) -> str:
    doc = live_step4()
    town = next(n for n in doc["nodes"] if n["id"] == TOWN)
    town["x_km"], town["y_km"] = xy
    for n in doc["nodes"]:
        if n["id"] in (siblings_km or {}):
            n["x_km"], n["y_km"] = xy[0] + siblings_km[n["id"]], xy[1]
    failures, _ = emp.check_spacing(doc, {TOWN: PENINSULA_LOCK}, {TOWN: emp.load_town_plan(ROOT / PLAN)}, "t")
    return "\n".join(failures)


def test_ev3_flags_siblings_buried_in_the_capital_icon() -> None:
    buried = {"hunting-area-kiln-east-orchard": k(0.05), "hunting-area-clover-south-gate": k(0.57), "dungeon-boss-great-bell": k(0.69)}
    text = _spacing_at(PENINSULA_XY, buried)
    need = emp.sibling_clearance_km(PENINSULA_LOCK, live_step4()["frame_km"])
    for sib, d in buried.items():
        assert f"{sib} is {d:.3f} km from locked town {TOWN} (< {need} km sibling clearance)" in text
    assert "lake island" not in text, "r_2d 58 px + 10 px clears the island 69.9 px away"


def test_ev3_flags_a_capital_icon_on_the_lake_island() -> None:
    assert f"{TOWN} icon r=58 px is 16 px from a lake island (< r + 10 px)" in _spacing_at((k(7.40), k(6.60)))


def _paint_underlay(doc: dict, size: tuple[int, int], shift_px: int, path: Path) -> None:
    rows = emp.water_mask_rows(doc, size)
    im = Image.new("RGB", size, (150, 170, 100))
    px = im.load()
    for y, row in enumerate(rows):
        x = 0
        while row:
            if row & 1 and 0 <= x + shift_px < size[0]:
                px[x + shift_px, y] = (40, 140, 200)
            row >>= 1
            x += 1
    im.save(path)


def test_ev4_cli_blocks_a_30px_shifted_underlay_and_passes_the_aligned_one(tmp_path: Path) -> None:
    doc = live_step4()
    size = qa.frame_px(doc["frame_km"])
    for shift, code in ((30, 1), (0, 0)):
        ul = tmp_path / f"shift{shift}.png"
        _paint_underlay(doc, size, shift, ul)
        res = run_gate("--check-underlay-drift", "--underlay", str(ul), "--continent", HB)
        assert res.returncode == code, res.stdout + res.stderr
        got = json.loads(res.stdout.splitlines()[0])
        if shift:
            assert (got["dx"], got["dy"]) == (30, 0) and "shifted (30, 0) px" in res.stderr
        else:
            assert got["drift_px"] == 0.0 and got["iou_at_zero"] == 1.0


@pytest.mark.parametrize("cid", [HB, VERDANT, "continent-02-clockwork-steppe"])
def test_ev4_locked_underlays_align_with_step4(cid: str) -> None:
    ul = STUDIO / "maps" / "step5" / f"{cid}-underlay.png"
    doc = live_step4(cid)
    if not ul.is_file():
        pytest.skip(f"no {ul.name}")
    with Image.open(ul) as im:
        if im.size != qa.frame_px(doc["frame_km"]):
            pytest.skip(f"{ul.name} {im.size} predates the frame_px underlays (legacy, STEP5_STALE)")
    failures, res = emp.check_underlay_drift(cid, doc, ul)
    assert failures == [], res


def test_ev4_correlation_finds_a_known_shift() -> None:
    w = 64
    ref = [((1 << 20) - 1) << 10 if 10 <= y < 30 else 0 for y in range(48)]
    got = [0, 0, 0] + [((r << 5) & ((1 << w) - 1)) for r in ref[:-3]]
    res = emp.underlay_drift(ref, got, w)
    assert (res["dx"], res["dy"], res["best_iou"]) == (5, 3, 1.0)
    assert res["iou_at_zero"] < 1.0


# ---------------------------------------------------------------- GREEN: peninsula end to end
@pytest.fixture(scope="module")
def peninsula(tmp_path_factory: pytest.TempPathFactory) -> dict:
    import continent_step0_3_pipeline as s03
    import step4_road_pipeline as s4p

    l0 = s03.load_l0()
    saved = copy.deepcopy(l0["topology"]["town_locks"])
    l0["topology"]["town_locks"] = [PENINSULA_LOCK]
    out = tmp_path_factory.mktemp("peninsula")
    try:
        assert s03.main(["--continent", HB, "--out-dir", str(out / "s03")]) in (0, None)
        assert s4p.main(["--continent", HB, "--step0-3-dir", str(out / "s03"), "--out-dir", str(out / "s4")]) in (0, None)
    finally:
        l0["topology"]["town_locks"] = saved
    return {
        "s03": json.loads((out / "s03" / f"{HB}-step0-3.json").read_text(encoding="utf-8")),
        "s4": json.loads((out / "s4" / f"{HB}-step4.json").read_text(encoding="utf-8")),
    }


def test_peninsula_solver_puts_maro_bell_on_the_ne_headland(peninsula: dict) -> None:
    town = next(n for n in peninsula["s4"]["nodes"] if n["id"] == TOWN)
    assert (town["x_km"], town["y_km"]) == PENINSULA_XY
    keys = ("placement", "map_tier", "water_wrap_dirs", "dry_dirs", "town_3d_plan")
    assert {k: town[k] for k in keys} == {k: PENINSULA_LOCK[k] for k in keys}
    siblings = [n for n in peninsula["s4"]["nodes"] if n["district_id"] == LIVE_LOCK["district_id"] and n["kind"] != "town"]
    need = emp.sibling_clearance_km(PENINSULA_LOCK, peninsula["s4"]["frame_km"])
    assert siblings and all(math.hypot(n["x_km"] - PENINSULA_XY[0], n["y_km"] - PENINSULA_XY[1]) >= need for n in siblings)


def test_peninsula_keeps_the_frozen_water_mask(peninsula: dict) -> None:
    live = json.loads((STUDIO / "maps" / "step0-3" / f"{HB}-step0-3.json").read_text(encoding="utf-8"))
    lakes = lambda d: [h for h in d["hydrology"] if h["kind"] == "lake"]  # noqa: E731
    keep = ("outer_polygon_km", "island_polygons_km", "polygon_km", "area_km2")
    assert [{k: h[k] for k in keep} for h in lakes(peninsula["s03"])] == [{k: h[k] for k in keep} for h in lakes(live)]
    for key in ("landmass_km", "islands_km", "frame_km"):
        assert peninsula["s03"][key] == live[key]
    world = wtg.run_gates()["world"]
    frame = world.realms["surface"]["world_frame_km"]
    iou = lambda d: wtg.parent_mask_iou(wtg.Step03(d), world.regions[HB]["world_bbox_km"], world.mask, *world.mask_size, frame["width_km"], frame["height_km"])  # noqa: E731
    assert iou(peninsula["s03"]) == iou(live)


def test_peninsula_passes_ev1_ev2_ev3(peninsula: dict, out_dir: Path) -> None:
    failures, details = emp.check_early_parity(HB, peninsula["s4"], [PENINSULA_LOCK])
    assert failures == []
    gates = {g["id"]: g for g in details["towns"][TOWN]["gates"]}
    assert not gates["Gate_East_Highway"]["water"] and gates["Gate_East_Highway"]["routes"]
    assert all(gates[g]["water"] for g in ("Gate_South_Main", "Gate_West_Bridge"))
    assert peninsula["s4"]["verification"]["lake_crossing_routes"] == []
    card = emp.render_card(HB, peninsula["s4"], details, failures)
    assert card[:8] == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------- WORLD-06 live
def _world(lock: dict, step4: dict | None) -> SimpleNamespace:
    return SimpleNamespace(
        topology={"watersheds": [{"central_lakes": [LIVE_LOCK["lake_id"]]}], "town_locks": [lock]},
        studio=STUDIO,
        root=ROOT,
        step4={HB: step4} if step4 else {},
        rel=lambda p: p.relative_to(STUDIO.parents[1]).as_posix(),
    )


def _world06(lock: dict, step4: dict | None = None) -> list[str]:
    return [v["message"] for v in wtg.check_town_locks(_world(lock, step4))]


def test_world06_passes_live_pending_lock() -> None:
    assert [v for v in wtg.run_gates()["violations"] if v["gate_id"] == "WORLD-06"] == []
    assert _world06(LIVE_LOCK) == []


@pytest.mark.parametrize(
    ("patch", "needle"),
    [
        ({"status": "locked"}, "is not one of ['pending_phase4', 'locked_phase4']"),
        ({"dry_dirs": []}, "dry_dirs [] must be a non-empty subset"),
        ({"water_wrap_dirs": ["NNE"]}, "water_wrap_dirs ['NNE'] must be a non-empty subset"),
        ({"dry_dirs": ["N", "S"]}, "water_wrap_dirs and dry_dirs share ['S']"),
        ({"town_3d_plan": None}, "locked_phase4 needs town_3d_plan"),
        ({"town_3d_plan": "game-client/assets/data/towns/missing.json"}, "unreadable 3D town plan"),
        ({"town_3d_plan": "game-client/assets/data/towns/maro_bell_v2.json"}, "nodes must be a non-empty list"),
    ],
)
def test_world06_rejects_malformed_locked_phase4(patch: dict, needle: str) -> None:
    lock = {**PENINSULA_LOCK, **patch}
    assert any(needle in m for m in _world06(lock)), _world06(lock)


def test_world06_runs_ev1_on_locked_phase4(peninsula: dict) -> None:
    assert _world06(PENINSULA_LOCK, peninsula["s4"]) == []
    red = _world06(PENINSULA_LOCK, broken_step4())
    assert red and all("EV-1" in m for m in red)
    assert any("S must be water" in m for m in red)


# ---------------------------------------------------------------- preflight, loader, compiler
def test_blueprint_preflight_runs_early_parity_only_when_asked(tmp_path: Path, out_dir: Path) -> None:
    s03 = tmp_path / "step0-3"
    s03.mkdir()
    frame = live_step4()["frame_km"]
    (s03 / f"{HB}-step0-3.json").write_text(json.dumps({"frame_km": frame}), encoding="utf-8")
    s5 = tmp_path / "step5"
    s5.mkdir()
    Image.new("RGB", qa.frame_px(frame)).save(s5 / f"{HB}-layout-blueprint.png")
    s4 = tmp_path / "step4"
    s4.mkdir()
    (s4 / f"{HB}-step4.json").write_text(json.dumps(broken_step4()), encoding="utf-8")
    assert qa.check_blueprints_preflight(s03, s5, [HB]) == []
    failures = qa.check_blueprints_preflight(s03, s5, [HB], check_early_parity=True, step4_dir=s4, out_dir=out_dir)
    assert any("EV-1" in f for f in failures)
    assert (out_dir / f"_early_parity_{HB}.png").is_file()


def _mirror_studio(tmp_path: Path, files: dict[str, dict]) -> Path:
    studio = tmp_path / "content" / "studio"
    _mirror(STUDIO, studio, set(files))
    for rel, doc in files.items():
        (studio / rel).parent.mkdir(parents=True, exist_ok=True)
        (studio / rel).write_text(json.dumps(doc), encoding="utf-8")
    return studio


def test_records_skips_maps_json_without_numeric_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from atlas_world_web import records

    verdict = {"continent_id": VERDANT, "overall_score": 8.1, "width": True, "height": "1229"}
    studio = _mirror_studio(tmp_path, {"maps/qa-verdicts/vision_qa_step5_verdant.json": verdict})
    monkeypatch.setenv("ATLAS_STUDIO_DIR", str(studio))
    cmap = records.build_map("continent", VERDANT)
    assert cmap is None or "painted" not in cmap
    assert records._is_painted_cfg({"width": 1672, "height": 941.0})
    assert not records._is_painted_cfg(verdict) and not records._is_painted_cfg({"width": 1}) and not records._is_painted_cfg([])


def test_compiler_keeps_v2_town_lock_keys(tmp_path: Path) -> None:
    rel = f"maps/step0-3/{HB}-step0-3.json"
    doc = json.loads((STUDIO / rel).read_text(encoding="utf-8"))
    town = next(n for n in doc["nodes"] if n["id"] == TOWN)
    v2 = {k: PENINSULA_LOCK[k] for k in ("map_tier", "water_wrap_dirs", "dry_dirs", "town_3d_plan")}
    town.update(v2)
    bundle = cwm.build_spatial_bundle(_mirror_studio(tmp_path, {rel: doc}))
    got = next(t for r in bundle["regions"] for t in r.get("towns") or [] if t["town_id"] == TOWN)
    assert {k: got.get(k) for k in v2} == v2
    assert got["lock_status"] == LIVE_LOCK["status"]


# ---------------------------------------------------------------- review fixes
def test_every_town_lock_region_is_checked_by_default() -> None:
    assert qa.lock_regions() == {lk["region_id"] for lk in json.loads((STUDIO / "world-topology.json").read_text(encoding="utf-8"))["town_locks"]}
    assert HB in qa.lock_regions()


def test_plan_discovery_matches_the_whole_town_slug() -> None:
    assert emp.discover_town_plan({"name": "Maro Bell"}) == ROOT / PLAN
    assert emp.discover_town_plan({"name": "Maro"}) is None


def test_ev4_rejects_an_underlay_that_is_not_frame_sized(tmp_path: Path) -> None:
    doc = live_step4()
    ul = tmp_path / "legacy.png"
    _paint_underlay(doc, (1200, 1000), 0, ul)
    failures, res = emp.check_underlay_drift(HB, doc, ul)
    assert any("!= Step 4 frame (1536, 1229) px (stale underlay)" in f for f in failures)
    assert res["drift_px"] == 0.0, "per-axis scaling keeps a resized but aligned underlay at zero drift"
