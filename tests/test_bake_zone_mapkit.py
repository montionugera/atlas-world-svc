"""F-405: mapkit baker/linter (MK-G2..G5) and the oracle's walkableSurfaces support."""

from __future__ import annotations

import copy
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import bake_zone_mapkit as mk
import verify_hunting_zone_stage1 as s1

MAP_ID = "mk-test"


def module(mid, kind="tile", zone="meadow", **extra):
    base = {"id": mid, "moduleVersion": 1, "zoneType": zone, "biomeId": "hearthbloom_meadow",
            "groundId": "meadow_grass", "asset": None, "allowedRotations": [0, 90, 180, 270], "kind": kind,
            "collider": {"solid": False}, "walkableSurface": None,
            "exclusionAabb": {"min": [-2, 0, -2], "max": [2, 1, 2]}}
    if kind in ("tile", "transition", "setpiece"):
        base |= {"footprintCells": [1, 1], "heightMode": "free", "sockets": [], "spawnable": False, "scatter": False}
    return base | extra


def box(x, z, hx, hz):
    return {"shape": "box", "centerM": [x, 0.5, z], "halfExtentsM": [hx, 0.5, hz]}


def socket(sid, kind, side, cell):
    return {"id": sid, "type": kind, "side": side, "cell": cell, "levelOffset": 0, "widthM": 3.2}


def surface(kind, rect, **extra):
    return {"kind": kind, "rect": dict(zip(("minX", "minZ", "maxX", "maxZ"), rect)), "profile": "flat",
            "ascend": None, "levelLow": 0, "levelHigh": 0, "risers": 0} | extra


def modules():
    return [
        module("tile_water", zone="water"),
        module("tile_end", zone="road", sockets=[socket("s", "road", "S", [0, 0])]),
        module("tile_gate", kind="transition", zone="boundary_transition"),
        module("conn_bridge", kind="connector", zone="road", connectorType="bridge", footprintCells=[1, 3],
               sockets=[socket("n", "bridge_end", "N", [0, 0]), socket("s", "bridge_end", "S", [0, 2])],
               collider={"solid": True, "parts": [box(-2.025, 0, 0.225, 6), box(2.025, 0, 0.225, 6)]},
               walkableSurface=surface("bridge", (-1.8, -6, 1.8, 6)),
               bridge={"deckLevelOffset": 0, "deckWidthM": 3.6, "parapet": {"heightM": 1.0, "thickM": 0.45}}),
        module("conn_stair", kind="connector", zone="structure_pad", connectorType="stair", footprintCells=[1, 1],
               asset={"manifestId": "env:stair"},
               sockets=[socket("lo", "stair_low", "W", [0, 0]), socket("hi", "stair_high", "E", [0, 0]) | {"levelOffset": 1}],
               collider={"solid": True, "parts": [box(1.85, -1.925, 0.15, 0.225), box(1.85, 1.925, 0.15, 0.225)]},
               walkableSurface=surface("stair", (1.7, -1.7, 2.0, 1.7), profile="steps", ascend="+X",
                                       levelHigh=1, risers=1),
               stair={"riserM": 0.2, "risers": 1, "treadM": 0.3, "clearWidthM": 3.4}),
        module("tile_low", zone="road", sockets=[socket("s", "stair_high", "E", [0, 0])]),
        module("tile_high", zone="road", heightMode="flatten", flatten={"levelOffset": 1, "collarM": 2},
               sockets=[socket("s", "stair_low", "W", [0, 0]) | {"levelOffset": 1}]),
        module("prop_boulder", kind="prop", propClass="boulder", visualHeightM=0.8, footprintM=[1.6, 1.6],
               collider={"solid": True, "parts": [{"shape": "cylinder", "centerM": [0, 0.4, 0],
                                                   "radiusM": 0.8, "heightM": 0.8}]}),
    ]


def place(pid, mid, x, z, rotation=0, level=0):
    return {"id": pid, "moduleId": mid, "cell": [x, z], "rotation": rotation, "level": level}


def plan():
    placements = [place(f"water_{x}", "tile_water", x, 15) for x in (8, 9, 10, 11, 12)]
    placements += [place("bridge", "conn_bridge", 10, 14), place("end_n", "tile_end", 10, 13),
                   place("end_s", "tile_end", 10, 17, 180), place("stair", "conn_stair", 20, 20),
                   place("low", "tile_low", 19, 20), place("high", "tile_high", 21, 20),
                   place("rock", "prop_boulder", 4, 4)]
    placements += [place(f"gate_{x}", "tile_gate", x, 0) for x in (20, 21, 22)]
    return {"mapId": MAP_ID, "name": "Mapkit test", "seed": 7, "mapKind": "hunting_zone",
            "worldGrid": {"gridVersion": 1, "cellSizeM": 4, "chunkSizeM": 64, "levelStepM": 0.2, "heightSampleM": 1,
                          "cells": [32, 32], "originWorld": [-64, -64], "baseLevelY": 0},
            "biomeId": "hearthbloom_meadow", "baseGroundId": "meadow_grass", "waterLevel": -1, "groundPalettes": {},
            "terrain": {"source": "noise"}, "placements": placements, "routes": [],
            "spawnAreas": [{"id": "sa", "x": 10.0, "y": 100.0, "width": 8.0, "height": 8.0}],
            "playerSpawn": {"x": 30.0, "y": 30.0}, "boundarySocketIds": ["bs_n"]}


def boundary():
    return [{"id": "bs_n", "maps": [MAP_ID, "other"], "edge": {MAP_ID: "N", "other": "S"},
             "cellSpan": {MAP_ID: [20, 22], "other": [20, 22]}, "socketType": "road", "level": 0, "absY": 0,
             "pinnedHeights": [0] * 13, "transitionModuleId": "tile_gate"}]


def write(root: Path, rel: str, data) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path: Path):
    shutil.copytree(REPO / "content/schemas", tmp_path / "content/schemas")
    for name in ("walkable-contract.json", "socket-types.json"):
        write(tmp_path, f"content/mapkit/{name}", (REPO / "content/mapkit" / name).read_text())
    for m in modules():
        write(tmp_path, f"content/mapkit/modules/{m['id']}.json", m)
    write(tmp_path, "content/mapkit/boundary-sockets.json", boundary())
    write(tmp_path, f"content/mapkit/plans/{MAP_ID}.plan.json", plan())
    write(tmp_path, "game-client/assets/manifest.json", {"entries": {"env:stair": {}}})
    return tmp_path


def baked(repo: Path):
    kit = mk.load_kit(repo)
    doc, alhg, tscn = mk.bake(repo, repo / f"content/mapkit/plans/{MAP_ID}.plan.json", kit)
    return plan(), kit, doc, alhg, tscn


def codes(errors):
    return {e.split(":")[0] for e in errors}


def test_double_bake_is_byte_identical_and_checks_clean(repo):
    assert mk.run(repo, "bake") == []
    paths = mk.outputs(repo, MAP_ID)
    first = [p.read_bytes() for p in paths]
    assert mk.run(repo, "bake") == [] and [p.read_bytes() for p in paths] == first
    assert mk.run(repo, "check") == []
    assert mk.run(repo, "lint") == []
    assert len(first[1]) == 28 + 4 * 129 * 129
    assert 'ManifestId = "env:stair"' in first[2].decode()


def test_baked_output_passes_the_node_schema_gate(repo):
    assert mk.run(repo, "bake") == []
    gate = ["node", str(REPO / "scripts/check_content.mjs"), "--only=spine", "--content-root", str(repo / "content")]
    ok = subprocess.run(gate, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    write(repo, "content/mapkit/modules/dup.json", modules()[0])
    bad = subprocess.run(gate, capture_output=True, text=True)
    assert bad.returncode == 1 and 'duplicate id "tile_water"' in bad.stdout + bad.stderr


def test_one_byte_tamper_fails_check(repo):
    assert mk.run(repo, "bake") == []
    path = mk.outputs(repo, MAP_ID)[1]
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(bytes(data))
    assert any("MK-G5" in e and "height.bin" in e for e in mk.run(repo, "check"))


def test_orphan_baked_map_fails_check(repo):
    write(repo, "content/maps/orphan.json", {"bake": {}})
    assert any("orphan.json is baked but has no plan" in e for e in mk.run(repo, "check"))


def test_bake_refuses_to_overwrite_a_hand_made_map(repo):
    target = write(repo, f"content/maps/{MAP_ID}.json", {"mapId": MAP_ID})
    assert any("refusing to overwrite" in e for e in mk.run(repo, "bake"))
    assert json.loads(target.read_text()) == {"mapId": MAP_ID}


def test_riser_025_fails_g2(repo):
    p, kit, doc, alhg, _ = baked(repo)
    kit["modules"]["conn_stair"]["stair"]["riserM"] = 0.25
    assert any(e.startswith("MK-G2") and "riser 0.25" in e for e in mk.lint(p, kit, doc, alhg))


def test_non_solid_boulder_fails_g4(repo):
    p, kit, doc, alhg, _ = baked(repo)
    kit["modules"]["prop_boulder"]["collider"] = {"solid": False}
    assert any(e.startswith("MK-G4") and "prop_boulder" in e for e in mk.lint(p, kit, doc, alhg))


def drop_obstacle(doc, oid):
    left = [o for o in doc["staticObstacles"] if o["id"] != oid]
    assert len(left) == len(doc["staticObstacles"]) - 1
    return doc | {"staticObstacles": left}


def test_missing_stair_sidewall_fails_g4(repo):
    p, kit, doc, alhg, _ = baked(repo)
    grid = s1.parse_alhg(alhg)
    rect = mk.rect_of(next(w for w in doc["walkableSurfaces"] if w["kind"] == "stair"))
    heights = list(grid.h)
    # dig a drop just outside both long sides of the stair
    for z in (rect[1] - 0.3, rect[3] + 0.3):
        for x in range(int(rect[0]) - 1, int(rect[2]) + 2):
            heights[round(z - grid.z0) * grid.nx + round(x - grid.x0)] = -1.0
    dug = s1.Grid(grid.x0, grid.z0, grid.cell, grid.nx, grid.nz, tuple(heights))
    assert not [e for e in mk.lint_edges(p, kit, doc, dug) if "side N" in e]
    errors = mk.lint_edges(p, kit, drop_obstacle(doc, "mk_stair_0"), dug)
    assert any(e.startswith("MK-G4: surface 'ws_stair' side N") for e in errors)


def test_missing_water_obstacle_fails_g4(repo):
    p, kit, doc, alhg, _ = baked(repo)
    errors = mk.lint(p, kit, drop_obstacle(doc, "mk_water_0"), alhg)
    assert errors == ["MK-G4: water cell (8, 15) is not closed by obstacles"]


def test_one_pinned_height_mismatch_fails_g3(repo):
    p, kit, doc, alhg, _ = baked(repo)
    kit["boundary"]["bs_n"]["pinnedHeights"][5] = 0.001
    assert mk.lint(p, kit, doc, alhg) == ["MK-G3: boundary 'bs_n' ALHG edge row differs from pinnedHeights"]


def test_overlapping_surfaces_fail_g4(repo):
    p, kit, doc, alhg, _ = baked(repo)
    twin = copy.deepcopy(doc["walkableSurfaces"][0]) | {"id": "ws_twin"}
    doc = doc | {"walkableSurfaces": doc["walkableSurfaces"] + [twin]}
    assert any(e.startswith("MK-G4") and "overlap" in e for e in mk.lint(p, kit, doc, alhg))


def test_unpartnered_socket_fails_g3(repo):
    p, kit, doc, alhg, _ = baked(repo)
    p["placements"] = [pl for pl in p["placements"] if pl["id"] != "end_n"]
    assert any("bridge.n" in e and "partner" in e for e in mk.lint_sockets(p, kit, doc, s1.parse_alhg(alhg)))


def test_rotation_turns_sockets_ascend_and_scene_together(repo):
    turned = plan()
    for pl in turned["placements"]:
        if pl["id"] == "stair":
            pl["rotation"] = 90
        if pl["id"] == "low":
            pl |= {"cell": [20, 21], "rotation": 90}
        if pl["id"] == "high":
            pl |= {"cell": [20, 19], "rotation": 90}
    write(repo, f"content/mapkit/plans/{MAP_ID}.plan.json", turned)
    assert mk.run(repo, "bake") == []
    doc = json.loads(mk.outputs(repo, MAP_ID)[0].read_text())
    assert next(s for s in doc["walkableSurfaces"] if s["kind"] == "stair")["ascend"] == "-Z"
    # row-major basis of a +90 deg yaw
    assert "Transform3D(0, 0, 1, 0, 1, 0, -1, 0, 0, " in mk.outputs(repo, MAP_ID)[2].read_text()


def trench_grid():
    """Flat 41x41 grid with a 2 m deep trench across z in [-2, 2]."""
    heights = tuple(-2.0 if -2 <= j - 20 <= 2 else 0.0 for j in range(41) for _ in range(41))
    return s1.Grid(-20.0, -20.0, 1.0, 41, 41, heights)


def trench_doc(surfaces):
    return {"width": 40, "height": 40, "playerSpawn": {"x": 20, "y": 10}, "baseGroundId": "g",
            "walkableSurfaces": surfaces,
            "routes": [{"id": "r", "groundId": "x", "width": 2, "points": [[0, -8], [0, 8]]}]}


DECK = {"id": "ws", "rect": {"minX": -2, "minZ": -3, "maxX": 2, "maxZ": 3}, "profile": "flat",
        "ascend": None, "yLow": 0.0, "yHigh": 0.0, "risers": 0}


def test_nav_crosses_a_deck_that_the_heightfield_alone_does_not():
    with pytest.raises(s1.CheckFail, match="unreachable"):
        s1.check_nav(trench_grid(), trench_doc([]))
    assert s1.check_nav(trench_grid(), trench_doc([DECK])) == "2 targets reachable"


def test_anchor_on_a_deck_is_grounded_only_with_the_doc():
    anchors = [{"scene": "z", "node": "lamp", "props": {"SnapToTerrain": "false"},
                "xf": (s1.IDENTITY[0], (0.0, 0.0, 0.0))}]
    with pytest.raises(s1.CheckFail, match="floating"):
        s1.check_anchor_grounding(trench_grid(), anchors)
    assert s1.check_anchor_grounding(trench_grid(), anchors, trench_doc([DECK])).startswith("1 anchors")


def test_surface_y_matches_the_rust_golden():
    doc = json.loads((REPO / "server-rs/tests/fixtures/walkable_v1_micro.json").read_text())
    grid = s1.parse_alhg((REPO / doc["heightmap"]).read_bytes())
    rows = (REPO / "server-rs/tests/fixtures/walkable_v1_parity.golden.csv").read_text().split()[1:]
    worst = max(abs(s1.walk_y(grid, doc, float(wx), float(wz)) - float(y))
                for wx, wz, y, _ in (row.split(",") for row in rows))
    assert len(rows) >= 1000 and worst <= 0.001


def test_module_rules_apply_with_no_plan(repo):
    (repo / f"content/mapkit/plans/{MAP_ID}.plan.json").unlink()
    rock = next(m for m in modules() if m["id"] == "prop_boulder") | {"collider": {"solid": False}}
    write(repo, "content/mapkit/modules/prop_boulder.json", rock)
    assert any("prop_boulder" in e for e in mk.run(repo, "check"))


def test_socket_facing_off_the_map_without_a_seam_fails_g3(repo):
    p, kit, doc, alhg, _ = baked(repo)
    next(pl for pl in p["placements"] if pl["id"] == "bridge")["cell"] = [10, 0]
    assert any("bridge.n' faces off the map" in e for e in mk.lint_sockets(p, kit, doc, s1.parse_alhg(alhg)))


def test_diagonal_slope_over_35_degrees_fails_g2(repo):
    p, kit, doc, alhg, _ = baked(repo)
    grid = s1.parse_alhg(alhg)
    ramp = [0.69 * (i + j) for j in range(grid.nz) for i in range(grid.nx)]
    errors = mk.lint_grid(p, kit, doc, s1.Grid(grid.x0, grid.z0, grid.cell, grid.nx, grid.nz, tuple(ramp)))
    assert any("walkable slope" in e for e in errors)


def test_stair_top_that_misses_the_upper_ground_fails_g4(repo):
    p, kit, doc, alhg, _ = baked(repo)
    kit["modules"]["tile_high"]["flatten"]["levelOffset"] = 0
    write(repo, "content/mapkit/modules/tile_high.json", kit["modules"]["tile_high"])
    assert any(e.startswith(f"{MAP_ID}: MK-G4") and "ws_stair' side E" in e for e in mk.run(repo, "lint"))


def test_quoted_placement_id_cannot_reach_the_scene(repo):
    bad = plan()
    next(pl for pl in bad["placements"] if pl["id"] == "stair")["id"] = 'x"]\n[node name="evil'
    write(repo, f"content/mapkit/plans/{MAP_ID}.plan.json", bad)
    assert any("cannot be written" in e for e in mk.run(repo, "bake"))
    assert not mk.outputs(repo, MAP_ID)[2].exists()


def test_stair_with_null_surface_is_reported_not_crashed(repo):
    stair = next(m for m in modules() if m["id"] == "conn_stair") | {"walkableSurface": None}
    kit = mk.load_kit(repo)
    kit["modules"]["conn_stair"] = stair
    assert any("has no walkableSurface" in e for e in mk.lint_modules(kit))
