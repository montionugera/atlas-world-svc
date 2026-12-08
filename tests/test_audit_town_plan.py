"""F-345: town-plan pre-build QA gate (scripts/audit_town_plan.py), EV-1B inbound waterway parity."""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "audit_town_plan.py"
HEARTHBLOOM_STEP4 = REPO / "content" / "studio" / "maps" / "step4" / "continent-01-hearthbloom-basin-step4.json"
LIVE_K = 100 / json.loads((REPO / "content" / "studio" / "world-topology.json").read_text(encoding="utf-8")).get("px_per_km", 100)

_spec = importlib.util.spec_from_file_location("audit_town_plan", SCRIPT)
atp = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = atp
_spec.loader.exec_module(atp)

TOWN = "town-test"
NOTE = "queued: add west creek to Step 4"


def base_plan() -> dict:
    """Unwalled 60 m square town; an in-town spring crosses two streets under two bridges."""
    return {
        "town_id": TOWN,
        "map_tier": "default",
        "center": [100.0, 100.0],
        "spawn": [100.0, 100.0],
        "elevation_model": {"mode": "linear_y", "top_h": 0.0},
        "buildable_polygon": [[70, 70], [130, 70], [130, 130], [70, 130]],
        "water": {
            "channels": [
                {"id": "spring", "open": True, "w": 2.0, "source": "in_town_spring",
                 "pts": [[110, 78], [110, 90], [110, 122]]},
            ]
        },
        "bridges": [
            {"id": "br-main", "box": [107, 97, 113, 103]},
            {"id": "br-south", "box": [107, 112, 113, 118]},
        ],
        "streets": [
            {"id": "main", "w": 4.0, "pts": [[75, 100], [125, 100]]},
            {"id": "south", "w": 4.0, "pts": [[100, 115], [125, 115]]},
        ],
        "pois": [{"id": "shrine", "box": [80, 104, 86, 110], "access": [83, 102]}],
        "stalls": [{"id": "stall-a", "box": [100, 104, 102, 106]}],
        "houses": [{"id": "h1", "poly": [[90, 88], [96, 88], [96, 94], [90, 94]],
                    "door": [93, 94], "ey": [0, -1]}],
        "trees": [{"xy": [80, 85]}],
    }


def west_creek(**extra) -> dict:
    """Open creek entering from the west perimeter (start outside, bearing ~291 deg)."""
    return {"id": "west-in", "open": True, "w": 2.0, "pts": [[60, 85], [90, 85]], **extra}


def step4(*hydrology: dict) -> dict:
    return {"nodes": [{"id": TOWN, "x_km": 5.0, "y_km": 5.0}], "hydrology": list(hydrology)}


WEST_S4 = {"id": "west-creek", "kind": "creek", "centerline_smooth_km": [[4.0, 5.0], [4.75, 5.0]]}
EAST_S4_NEAR = {"id": "east-creek", "kind": "creek", "centerline_smooth_km": [[5.05, 5.0], [6.0, 5.0]]}


def with_channel(plan: dict, ch: dict) -> dict:
    plan["water"]["channels"].append(ch)
    return plan


def ev1b(msgs: list[str]) -> list[str]:
    return [m for m in msgs if "EV-1B" in m]


def test_invariants_cell_and_clear_width():
    assert atp.CELL == 0.3
    assert math.ceil(atp.PERSON_R / atp.CELL) == 2
    assert 2 * atp.PERSON_R >= 1.2
    assert atp.MAX_GRADE == 0.10


@pytest.mark.parametrize("s4", [None, step4(WEST_S4)], ids=["no-step4", "synthetic-step4"])
def test_clean_unwalled_town_with_in_town_spring(s4):
    assert atp.audit(base_plan(), step4=s4) == ([], [])


def test_clean_walled_town():
    plan = base_plan()
    plan["wall"] = {"polygon": plan.pop("buildable_polygon"), "t": 2.4}
    assert atp.audit(plan) == ([], [])


def test_missing_perimeter_is_p1():
    plan = base_plan()
    del plan["buildable_polygon"]
    p1, _ = atp.audit(plan)
    assert p1 == ["missing both wall.polygon and buildable_polygon"]


def test_house_on_wall_band_is_p1():
    plan = base_plan()
    plan["wall"] = {"polygon": plan.pop("buildable_polygon"), "t": 2.4}
    plan["houses"].append({"id": "h-wall", "poly": [[71, 75], [76, 75], [76, 80], [71, 80]],
                           "door": [76, 77.5], "ey": [-1, 0]})
    p1, _ = atp.audit(plan)
    assert any("house on wall band: h-wall" in m for m in p1)


@pytest.mark.parametrize("start", [[110, 70], [110, 72], [110, 65]], ids=["on-perimeter", "within-2.5m", "outside"])
def test_in_town_spring_touching_perimeter_is_invalid_source(start):
    plan = base_plan()
    plan["water"]["channels"][0]["pts"][0] = start
    p1, _ = atp.audit(plan, step4=step4(WEST_S4))
    assert any("EV-1B invalid source on spring (start)" in m for m in p1)


@pytest.mark.parametrize("s4", [None, step4(EAST_S4_NEAR)], ids=["no-step4", "creek-elsewhere"])
def test_unbacked_open_inbound_creek_is_p1(s4):
    p1, p2 = atp.audit(with_channel(base_plan(), west_creek()), step4=s4)
    assert any("EV-1B UNBACKED_INBOUND_WATERWAY (west-in start)" in m for m in p1)
    assert ev1b(p2) == []


def test_unbacked_reversed_closed_culvert_is_p1():
    culvert = {"id": "culvert", "open": False, "w": 1.5, "pts": [[90, 85], [60, 85]]}
    p1, _ = atp.audit(with_channel(base_plan(), culvert), step4=step4(EAST_S4_NEAR))
    hits = ev1b(p1)
    assert len(hits) == 1 and "UNBACKED_INBOUND_WATERWAY (culvert end)" in hits[0]


def test_lake_outlet_is_not_flagged():
    outlet = {"id": "outlet", "open": True, "w": 2.0, "pts": [[85, 120], [85, 135]]}
    no_lake = with_channel(base_plan(), copy.deepcopy(outlet))
    assert any("outlet end" in m for m in ev1b(atp.audit(no_lake)[0]))

    plan = with_channel(base_plan(), outlet)
    plan["water"]["lake"] = {"polygon": [[60, 131], [140, 131], [140, 150], [60, 150]]}
    p1, p2 = atp.audit(plan, step4=step4())
    assert ev1b(p1) == [] and ev1b(p2) == []


def test_wrong_step4_hydrology_id_is_p1():
    ch = west_creek(source="step4_hydrology", step4_hydrology_id="phantom-creek")
    p1, _ = atp.audit(with_channel(base_plan(), ch), step4=step4(WEST_S4))
    assert any("UNBACKED_INBOUND_WATERWAY (west-in start): declared step4_hydrology_id='phantom-creek'" in m for m in p1)


def test_missing_step4_hydrology_id_is_p1():
    p1, _ = atp.audit(with_channel(base_plan(), west_creek(source="step4_hydrology")), step4=step4(WEST_S4))
    assert any("EV-1B missing step4_hydrology_id on west-in" in m for m in p1)


@pytest.mark.parametrize("extra", [{}, {"source": "step4_hydrology", "step4_hydrology_id": "east-creek"}],
                         ids=["undeclared", "declared-opposite-id"])
def test_opposite_side_creek_within_80m_does_not_back_entry(extra):
    p1, _ = atp.audit(with_channel(base_plan(), west_creek(**extra)), step4=step4(EAST_S4_NEAR))
    assert any("UNBACKED_INBOUND_WATERWAY (west-in start)" in m for m in p1)


def test_matching_creek_beyond_350m_does_not_back_entry():
    far = {"id": "west-creek", "kind": "creek", "centerline_smooth_km": [[4.0, 5.0], [4.6, 5.0]]}
    ch = west_creek(source="step4_hydrology", step4_hydrology_id="west-creek")
    p1, _ = atp.audit(with_channel(base_plan(), ch), step4=step4(far))
    assert any("UNBACKED_INBOUND_WATERWAY" in m for m in p1)


def test_hydrology_request_when_step4_lacks_creek_is_p2():
    ch = west_creek(source="step4_hydrology_request", hydrology_request_note=NOTE)
    p1, p2 = atp.audit(with_channel(base_plan(), ch), step4=step4(EAST_S4_NEAR))
    assert p1 == []
    assert len(p2) == 1 and "EV-1B STEP4_HYDROLOGY_REQUEST (west-in start" in p2[0] and NOTE in p2[0]


def test_hydrology_request_without_note_is_p1():
    ch = west_creek(source="step4_hydrology_request")
    p1, _ = atp.audit(with_channel(base_plan(), ch), step4=step4(EAST_S4_NEAR))
    assert any("UNBACKED_INBOUND_WATERWAY" in m for m in p1)


def test_stale_hydrology_request_is_p2():
    ch = west_creek(source="step4_hydrology_request", hydrology_request_note=NOTE)
    p1, p2 = atp.audit(with_channel(base_plan(), ch), step4=step4(WEST_S4))
    assert p1 == []
    assert len(p2) == 1 and "EV-1B STALE_HYDROLOGY_REQUEST" in p2[0] and "west-creek" in p2[0]


def test_backed_step4_hydrology_creek_is_clean():
    ch = west_creek(source="step4_hydrology", step4_hydrology_id="west-creek")
    assert atp.audit(with_channel(base_plan(), ch), step4=step4(WEST_S4)) == ([], [])


def test_step4_matcher_samples_long_segments():
    long_seg = {"id": "long", "kind": "river", "centerline_smooth_km": [[3.0, 5.2], [7.0, 5.2]]}
    ok, dist, hid = atp._step4_has_inbound_waterway(step4(long_seg), TOWN, entry_bearing=180.0)
    assert ok and hid == "long" and 0.2 <= dist <= 0.35
    ok, _, _ = atp._step4_has_inbound_waterway(step4(long_seg), TOWN, entry_bearing=0.0)
    assert not ok


CINNAMON_TOWN = "town-cinnamon-mill-haven"
CINNAMON_CREEK = {
    "id": "cinnamon-mill-creek",
    "kind": "creek",
    # Live Hearthbloom km at 100 px/km, scaled to the live L0 (the Glaze River stays > max_dist_km at 1:2.5: 1.026 -> 0.410 km).
    "centerline_smooth_km": [[x * LIVE_K, y * LIVE_K] for x, y in [[2.742, 5.477], [2.785, 5.528], [2.843, 5.571], [2.897, 5.622], [2.92, 5.689], [2.915, 5.76]]],
}


@pytest.mark.skipif(not HEARTHBLOOM_STEP4.exists(), reason="Hearthbloom Step 4 JSON not in checkout")
class TestHearthbloomStep4:
    s4 = staticmethod(lambda: json.loads(HEARTHBLOOM_STEP4.read_text(encoding="utf-8")))

    def s4_without_creek(self) -> dict:
        doc = self.s4()
        doc["hydrology"] = [h for h in doc.get("hydrology") or [] if h.get("id") != CINNAMON_CREEK["id"]]
        return doc

    def s4_with_creek(self) -> dict:
        doc = self.s4_without_creek()
        doc["hydrology"].append(copy.deepcopy(CINNAMON_CREEK))
        return doc

    def plan(self, ch: dict) -> dict:
        plan = with_channel(base_plan(), ch)
        plan["town_id"] = CINNAMON_TOWN
        return plan

    def test_unbacked_creek_is_p1(self):
        p1, _ = atp.audit(self.plan(west_creek()), step4=self.s4_without_creek())
        assert any("UNBACKED_INBOUND_WATERWAY (west-in start)" in m for m in p1)

    def test_glaze_river_is_too_far_to_back_entry(self):
        ch = west_creek(source="step4_hydrology", step4_hydrology_id="glaze-river")
        p1, _ = atp.audit(self.plan(ch), step4=self.s4())
        assert any("declared step4_hydrology_id='glaze-river'" in m for m in p1)

    def test_request_is_p2(self):
        ch = west_creek(source="step4_hydrology_request", hydrology_request_note=NOTE)
        p1, p2 = atp.audit(self.plan(ch), step4=self.s4_without_creek())
        assert p1 == [] and len(p2) == 1 and "STEP4_HYDROLOGY_REQUEST" in p2[0]

    def test_selftest_cli_catches_all_mutations(self, tmp_path):
        plan_path = tmp_path / "plan.json"
        plan_path.write_text(json.dumps(base_plan()), encoding="utf-8")
        res = subprocess.run(
            [sys.executable, str(SCRIPT), str(plan_path), "--step4", str(HEARTHBLOOM_STEP4), "--selftest"],
            capture_output=True, text=True, timeout=300,
        )
        assert res.returncode == 0, res.stdout + res.stderr
        assert "OK (8/8 mutations caught" in res.stdout
        assert "audit_town_plan: P1=0 P2=0" in res.stdout

    def test_selftest_cli_with_live_nw_creek(self, tmp_path):
        s4 = self.s4_with_creek()
        assert atp._step4_has_inbound_waterway(s4, CINNAMON_TOWN, entry_bearing=315.0)[0]
        s4_path = tmp_path / "step4.json"
        s4_path.write_text(json.dumps(s4), encoding="utf-8")
        plan_path = tmp_path / "plan.json"
        plan_path.write_text(json.dumps({**base_plan(), "town_id": CINNAMON_TOWN}), encoding="utf-8")
        res = subprocess.run(
            [sys.executable, str(SCRIPT), str(plan_path), "--step4", str(s4_path), "--selftest"],
            capture_output=True, text=True, timeout=300,
        )
        assert res.returncode == 0, res.stdout + res.stderr
        assert "OK (8/8 mutations caught" in res.stdout
        assert "audit_town_plan: P1=0 P2=0" in res.stdout


def test_cli_exits_1_on_p1(tmp_path):
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(with_channel(base_plan(), west_creek())), encoding="utf-8")
    res = subprocess.run([sys.executable, str(SCRIPT), str(plan_path)], capture_output=True, text=True, timeout=120)
    assert res.returncode == 1
    assert "P1: EV-1B UNBACKED_INBOUND_WATERWAY" in res.stdout


@pytest.mark.parametrize("bridge", ["br-main", "br-south"])
def test_bridge_deletion_is_p1(bridge):
    plan = base_plan()
    plan["bridges"] = [b for b in plan["bridges"] if b["id"] != bridge]
    p1, _ = atp.audit(plan)
    assert any("unbridged street/water crossing" in m for m in p1)


def test_narrow_bridge_is_p1():
    plan = base_plan()
    plan["bridges"][0] = {"id": "br-main", "box": [107, 98.5, 113, 101.5]}
    p1, _ = atp.audit(plan)
    assert any("bridge narrower than street on main" in m for m in p1)


@pytest.mark.parametrize(
    "key,item,expect",
    [
        ("houses", {"id": "h-br", "poly": [[111, 101], [113, 101], [113, 103], [111, 103]],
                    "door": [112, 103], "ey": [0, -1]}, "overlap house/bridge h-br on br-main"),
        ("trees", {"xy": [108, 100]}, "overlap tree/bridge tree-1 on br-main"),
        ("stalls", {"id": "stall-br", "box": [111.5, 101, 112.5, 102.5]}, "overlap stall/bridge stall-br on br-main"),
    ],
    ids=["house", "tree", "stall"],
)
def test_object_on_bridge_is_p1(key, item, expect):
    plan = base_plan()
    plan[key].append(item)
    p1, _ = atp.audit(plan)
    assert any(expect in m for m in p1)


@pytest.mark.parametrize(
    "key,item,expect",
    [
        ("pois", {"id": "tower", "box": [125, 125, 129, 129]}, "EV-3 radius breach: landmark tower"),
        ("stalls", {"id": "stall-far", "box": [125, 125, 129, 129]}, "EV-3 radius breach: stall stall-far"),
    ],
    ids=["landmark", "stall"],
)
def test_ev3_corner_breach_inside_boundary_is_p1(key, item, expect):
    plan = base_plan()
    plan[key].append(item)
    p1, _ = atp.audit(plan)
    assert any(expect in m for m in p1)


@pytest.mark.parametrize("rise,bad", [(1.0, False), (1.2, True)], ids=["10pct-ok", "12pct-p1"])
def test_street_grade_limit(rise, bad):
    plan = base_plan()
    plan["streets"].append({"id": "lane", "w": 3.0, "pts": [[100, 98, 0.0], [100, 88, rise]]})
    p1, _ = atp.audit(plan)
    assert any("street lane grade" in m for m in p1) is bad


def test_wet_spawn_is_p1():
    plan = base_plan()
    plan["spawn"] = [110, 84]
    p1, _ = atp.audit(plan)
    assert any("spawn cell blocked/wet" in m for m in p1)


@pytest.mark.parametrize("x,blocked", [(96.2, True), (97.5, False)], ids=["0.2m-from-wall", "1.5m-from-wall"])
def test_spawn_needs_person_clearance(x, blocked):
    plan = base_plan()
    plan["spawn"] = [x, 91]
    p1, _ = atp.audit(plan)
    assert any("spawn cell blocked" in m for m in p1) is blocked


@pytest.mark.parametrize(
    "argv,expect",
    [
        (["--step4"], "--step4 needs a <step4.json> path"),
        (["--step4", "--selftest"], "--step4 needs a <step4.json> path"),
        (["--setftest"], "unknown flag --setftest"),
    ],
    ids=["step4-last", "step4-then-flag", "typo-flag"],
)
def test_cli_rejects_bad_flags(tmp_path, argv, expect):
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(base_plan()), encoding="utf-8")
    res = subprocess.run([sys.executable, str(SCRIPT), str(plan_path), *argv], capture_output=True, text=True, timeout=60)
    assert res.returncode == 2
    assert expect in res.stderr and "Usage: audit_town_plan.py" in res.stderr
    assert "audit_town_plan: P1=" not in res.stdout


def test_cli_rejects_second_positional_path(tmp_path):
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(base_plan()), encoding="utf-8")
    extra = tmp_path / "extra.json"
    extra.write_text(json.dumps(step4(WEST_S4)), encoding="utf-8")
    res = subprocess.run([sys.executable, str(SCRIPT), str(plan_path), str(extra)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 2
    assert "expected one <plan.json>, got 2 paths" in res.stderr and "Usage: audit_town_plan.py" in res.stderr
    assert "audit_town_plan: P1=" not in res.stdout
