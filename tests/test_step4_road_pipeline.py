"""F-437: optional via_km multi-leg A* routing in step4_road_pipeline.py."""

from __future__ import annotations

import dataclasses
import itertools
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import step4_road_pipeline as s4

CID = "continent-01-hearthbloom-basin"
STEP4_JSON = ROOT / "content/studio/maps/step4" / f"{CID}-step4.json"


@pytest.fixture
def astar_spy(monkeypatch):
    calls: list[tuple[list[float], list[float], list[float] | None]] = []

    def fake(dem, sea, lake, water, a, b, br=None):
        calls.append((list(a), list(b), br))
        mid = [round((a[0] + b[0]) / 2, 4), round((a[1] + b[1]) / 2, 4)]
        return [list(a), mid, list(b)]

    monkeypatch.setattr(s4, "astar_dem_leg", fake)
    return calls


@pytest.fixture
def frame_of():
    saved = (s4.s03.W_KM, s4.s03.H_KM)

    def use(cid):
        s4.s03.set_frame(*s4.s03.region_frame_km(cid))
        s4._sync_frame()

    yield use
    s4.s03.set_frame(*saved)
    s4._sync_frame()


def _route(**kw):
    return {"id": "r", **kw}


def test_missing_via_km_is_none():
    assert s4.parse_via_km(_route(), CID, "r") is None
    assert s4.parse_via_km(_route(via_km=None), CID, "r") is None


def test_parse_via_km_accepts_ints_and_floats():
    assert s4.parse_via_km(_route(via_km=[[1, 2.5], (0.0, 0.0)]), CID, "r", 10.0, 10.0) == [[1.0, 2.5], [0.0, 0.0]]


def test_frame_bounds_follow_synced_continent(frame_of):
    frame_of(CID)
    assert s4.parse_via_km(_route(via_km=[[3.343, 4.0042]]), CID, "r") == [[3.343, 4.0042]]
    frame_of("continent-02-clockwork-steppe")
    with pytest.raises(ValueError, match="outside"):
        s4.parse_via_km(_route(via_km=[[3.5, 2.0]]), "continent-02-clockwork-steppe", "r")


def test_huge_int_fails_closed_not_overflow():
    with pytest.raises(ValueError, match="finite"):
        s4.parse_via_km(_route(via_km=[[10**400, 1.0]]), CID, "r", 10.0, 10.0)


def test_flat_grid_multi_leg_has_no_consecutive_duplicates(frame_of):
    frame_of(CID)
    dem = [[0.0] * s4.NX for _ in range(s4.NY)]
    mask = [[False] * s4.NX for _ in range(s4.NY)]
    lake = [[0] * s4.NX for _ in range(s4.NY)]
    stops = [[0.1, 0.0], [0.5, 0.0], [0.9, 0.0]]
    wps = s4.route_multi_leg(dem, mask, lake, mask, stops, [])
    assert all(wps[i] != wps[i + 1] for i in range(len(wps) - 1))
    assert wps[0] == stops[0] and wps[-1] == stops[-1] and stops[1] in wps


@pytest.mark.parametrize(
    "bad",
    [
        "1,2",
        {"x": 1},
        [[1.0]],
        [[1.0, 2.0, 3.0]],
        [[]],
        [1.0, 2.0],
        [["1", 2.0]],
        [[True, 2.0]],
        [[1.0, False]],
        [[math.nan, 2.0]],
        [[1.0, math.inf]],
        [[-0.01, 2.0]],
        [[1.0, 10.01]],
        [[10.5, 1.0]],
    ],
)
def test_parse_via_km_fails_closed(bad):
    with pytest.raises(ValueError, match="via_km"):
        s4.parse_via_km(_route(via_km=bad), CID, "r", 10.0, 10.0)


@pytest.mark.parametrize("via", [[[3.0, 4.0]], [[3.0, 4.0], [6.0, 2.0]]])
def test_multi_leg_chains_through_every_stop_in_order(astar_spy, via):
    start, goal = [1.0, 1.0], [9.0, 9.0]
    stops = [start, *via, goal]
    wps = s4.route_multi_leg(None, None, None, None, stops, [])
    assert [(a, b) for a, b, _ in astar_spy] == list(itertools.pairwise(stops))
    assert wps[0] == start and wps[-1] == goal
    idx = [wps.index(s) for s in stops]
    assert idx == sorted(idx)
    assert all(wps[i] != wps[i + 1] for i in range(len(wps) - 1))
    assert len(wps) == 2 * len(stops) - 1


def test_empty_via_km_means_no_stops():
    assert s4.parse_via_km(_route(via_km=[]), CID, "r") == []


@pytest.mark.parametrize("via", [[1.001, 1.0], [8.999, 9.0]])
def test_same_cell_stop_is_rejected_not_dropped(astar_spy, via):
    with pytest.raises(ValueError, match="share one"):
        s4.route_multi_leg(None, None, None, None, [[1.0, 1.0], via, [9.0, 9.0]], [])
    assert astar_spy == []


def test_bridge_hint_goes_to_nearest_leg_only(astar_spy):
    stops = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0]]
    bridges = [{"id": "b1", "x_km": 4.1, "y_km": 2.0}, {"id": "b-far", "x_km": 4.6, "y_km": 2.2}]
    s4.route_multi_leg(None, None, None, None, stops, bridges)
    assert [br for _, _, br in astar_spy] == [None, [4.1, 2.0]]


def test_build_routes_via_km_and_skips_overlong_fallback(monkeypatch):
    """Integration: authored via_km reaches the output even when the guardrail flags overlong_straight."""
    seed = json.loads((s4.s03.STUDIO_DIR / "maps/step4/seeds" / f"{CID}-route-specs.json").read_text(encoding="utf-8"))
    base = next(r for r in seed["routes"] if r["id"] == "link-teacup-meadows--porcelain-cradle")
    via = [2.2, 1.8]
    spec = {k: v for k, v in base.items() if k != "waypoints_km"} | {"id": "test-via-km", "via_km": [via]}
    real_feeders = s4.build_feeder_and_border_routes
    monkeypatch.setattr(s4, "build_feeder_and_border_routes", lambda *a, **k: real_feeders(*a, **k) + [spec])

    real_eval = s4.rsg.evaluate_route
    straight = s4.rsg.GuardrailFinding("overlong_straight", "error", 0.0, 400.0, [2.4, 2.0], [2.016, 1.52], {}, {}, "forced")

    def forced_overlong(*a, **k):
        rep = real_eval(*a, **k)
        return dataclasses.replace(rep, passed=False, findings=[straight, *rep.findings])

    monkeypatch.setattr(s4.rsg, "evaluate_route", forced_overlong)
    doc, *_ = s4.build_continent_step4(CID, ["test-via-km"])
    (route,) = [r for r in doc["routes"] if r["id"] == "test-via-km"]
    assert via in route["waypoints_km"]


def test_no_via_km_step4_output_is_byte_identical(tmp_path):
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/step4_road_pipeline.py"), "--continent", CID, "--out-dir", str(tmp_path)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    assert (tmp_path / STEP4_JSON.name).read_bytes() == STEP4_JSON.read_bytes()
