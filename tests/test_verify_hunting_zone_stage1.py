"""F-373: Stage-1 hunting-zone oracle. One passing zone, then one fail-closed case per check."""

from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import verify_hunting_zone_stage1 as s1

MAP_ID = "test-meadow-gate"
ANCHOR_SCRIPT = '[ext_resource type="Script" path="res://src/World/ZoneAssetAnchor.cs" id="1_anc"]'
IDENT = "1, 0, 0, 0, 1, 0, 0, 0, 1"


def alhg(nx=41, nz=41, x0=-20.0, z0=-20.0, cell=1.0, heights=None) -> bytes:
    h = heights if heights is not None else [0.0] * (nx * nz)
    return b"ALHG" + struct.pack("<HHfffII", 1, 0, x0, z0, cell, nx, nz) + struct.pack(f"<{nx * nz}f", *h)


def glb(lo, hi) -> bytes:
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
           "accessors": [{"componentType": 5126, "count": 2, "type": "VEC3", "min": lo, "max": hi}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    return b"glTF" + struct.pack("<II", 2, 20 + len(js)) + struct.pack("<I", len(js)) + b"JSON" + js


def anchor(name, parent, xyz, snap=True, offset=0.0, manifest_id="env:unknown"):
    x, y, z = xyz
    return (f'[node name="{name}" type="Marker3D" parent="{parent}"]\n'
            f"transform = Transform3D({IDENT}, {x}, {y}, {z})\n"
            f'script = ExtResource("1_anc")\nManifestId = "{manifest_id}"\n'
            f"SnapToTerrain = {'true' if snap else 'false'}\nTerrainOffsetY = {offset}\n\n")


def write(root: Path, rel: str, data) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data) if isinstance(data, bytes) else p.write_text(data, encoding="utf-8")
    return p


@pytest.fixture
def zone(tmp_path: Path):
    """A passing scene-first zone: flat 41x41 ALHG, zone .tscn instancing a prefab .tscn, v3 map."""
    for rel in (s1.PARITY_FIXTURE, s1.PARITY_GOLDEN):
        write(tmp_path, rel, (REPO / rel).read_bytes())
    for name in s1.LOADER_FILES:
        write(tmp_path, f"game-client/src/World/{name}", "namespace AtlasWorld.Client.World { }\n")
    write(tmp_path, "game-client/assets/manifest.json",
          json.dumps({"version": 1, "entries": {"env:tree": {"scene": "res://assets/tree.glb"}}}))
    write(tmp_path, "game-client/assets/tree.glb", glb([-1.0, 0.0, -1.0], [1.0, 4.0, 1.0]))
    write(tmp_path, "content/maps/test.height.bin", alhg())
    write(tmp_path, "game-client/scenes/prefab.tscn",
          f'[gd_scene load_steps=2 format=3]\n\n{ANCHOR_SCRIPT}\n\n[node name="Kit" type="Node3D"]\n\n'
          + anchor("Stone", ".", (0, 0, 0), snap=False))
    write(tmp_path, "game-client/scenes/zone.tscn",
          f'[gd_scene load_steps=3 format=3]\n\n{ANCHOR_SCRIPT}\n'
          '[ext_resource type="PackedScene" path="res://scenes/prefab.tscn" id="2_kit"]\n\n'
          '[node name="Zone" type="Node3D"]\n\n'
          + anchor("Rock", ".", (3, 9, -3), snap=True, offset=-0.2)
          + f'[node name="Kit" parent="." instance=ExtResource("2_kit")]\ntransform = Transform3D({IDENT}, 5, 0, -5)\n\n')
    doc = {"version": 3, "mapId": MAP_ID, "width": 40.0, "height": 40.0, "baseGroundId": "meadow",
           "playerSpawn": {"x": 20.0, "y": 20.0},
           "groundPalettes": {"meadow": {"maxSlopeDeg": 32.0}, "road": {"maxSlopeDeg": 38.0}},
           "routes": [{"id": "trail", "groundId": "road", "width": 4.0, "points": [[0.0, 0.0], [0.0, 15.0]]}],
           "staticObstacles": [{"id": "rock", "min_x": 30.0, "min_y": 30.0, "max_x": 32.0, "max_y": 32.0}],
           "visualScene": "res://scenes/zone.tscn", "heightmap": "content/maps/test.height.bin"}
    write(tmp_path, f"content/maps/{MAP_ID}.json", json.dumps(doc))
    write(tmp_path, "content/maps/plain-field.json", json.dumps({"mapId": "plain-field", "width": 10, "height": 10}))
    return tmp_path, doc


def set_map(root: Path, doc: dict) -> None:
    write(root, f"content/maps/{MAP_ID}.json", json.dumps(doc))


def verify(root: Path, **kw) -> dict:
    kw.setdefault("skip_gpu", True)
    return s1.run(root, all_scene_zones=True, skip_godot_run=True, **kw)


def failed(report: dict) -> set:
    out = {n for n, c in report["global"].items() if not c["ok"]}
    return out | {n for z in report["zones"].values() for n, c in z.items() if not c["ok"]}


def detail(report: dict, check: str) -> str:
    return report["zones"][MAP_ID][check]["detail"]


def test_passing_zone_runs_every_check(zone):
    root, _ = zone
    report = verify(root)
    assert report["ok"], json.dumps(report, indent=1)
    assert report["scene_zones"] == 1
    checks = report["zones"][MAP_ID]
    assert set(s1.CHECKS) <= set(report["global"]) | set(checks)
    assert "2 anchors grounded" in checks["anchor_grounding"]["detail"]
    assert "ray_targets_count=1" in checks["sightline_occlusion"]["detail"]
    assert "points=1000" in report["global"]["height_parity"]["detail"]


def test_cli_exit_codes_and_json_out(zone, tmp_path):
    root, doc = zone
    out = tmp_path / "r.json"
    assert s1.main(["--repo", str(root), "--all-scene-zones", "--skip-gpu-probe", "--skip-godot-run",
                    "--json-out", str(out)]) == 0
    assert json.loads(out.read_text())["ok"] is True
    set_map(root, {**doc, "heightmap": None})
    assert s1.main(["--repo", str(root), "--all-scene-zones", "--skip-gpu-probe", "--skip-godot-run"]) == 1


def test_map_mode_rejects_a_map_that_is_not_scene_first(zone):
    root, _ = zone
    report = s1.run(root, map_paths=[root / "content/maps/plain-field.json"], skip_gpu=True, skip_godot_run=True)
    assert failed(report) == {"scene_first"}


@pytest.mark.parametrize("missing", ["heightmap", "visualScene"])
def test_pair_integrity_fails_on_half_declared_map(zone, missing):
    root, doc = zone
    set_map(root, {k: v for k, v in doc.items() if k != missing})
    report = verify(root)
    assert "pair_integrity" in failed(report)
    assert MAP_ID in report["global"]["pair_integrity"]["detail"]


@pytest.mark.parametrize("data", [
    b"XLHG" + alhg()[4:],
    alhg(heights=[0.0] * 40 + [math.nan] + [0.0] * (41 * 41 - 41)),
    alhg()[:-4],
    alhg(cell=0.0),
    alhg(nx=1, heights=[0.0] * 41),
])
def test_alhg_valid_fails_closed_on_corrupt_grid(zone, data):
    root, _ = zone
    write(root, "content/maps/test.height.bin", data)
    report = verify(root)
    assert {"alhg_valid", "anchor_grounding", "nav_connectivity", "sightline_occlusion"} <= failed(report)


def test_sampler_matches_barycentric_split():
    g = s1.parse_alhg(alhg(nx=2, nz=2, x0=0.0, z0=0.0, cell=2.0, heights=[0.0, 2.0, 4.0, 10.0]))
    assert s1.sample(g, 0.5, 0.5) == pytest.approx(0.5 + 1.0)
    assert s1.sample(g, 1.5, 1.5) == pytest.approx(10.0 - 0.25 * 6.0 - 0.25 * 8.0)
    assert s1.sample(g, -5.0, 99.0) == pytest.approx(4.0)


def test_height_parity_fails_on_golden_drift(zone):
    root, _ = zone
    golden = root / s1.PARITY_GOLDEN
    lines = golden.read_text().splitlines()
    wx, wz, y = lines[1].split(",")
    lines[1] = f"{wx},{wz},{float(y) + 0.01}"
    golden.write_text("\n".join(lines) + "\n")
    assert "height_parity" in failed(verify(root))


def test_anchor_grounding_composes_nested_prefab_transform_floating(zone):
    root, _ = zone
    write(root, "game-client/scenes/prefab.tscn",
          f'{ANCHOR_SCRIPT}\n\n[node name="Kit" type="Node3D"]\n\n' + anchor("Stone", ".", (0, 0.1, 0), snap=False))
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text().replace(f"{IDENT}, 5, 0, -5", f"{IDENT}, 5, 0.1, -5"))
    report = verify(root)
    assert failed(report) == {"anchor_grounding"}
    assert "floating res://scenes/prefab.tscn:Stone dy=+0.20" in detail(report, "anchor_grounding")
    assert "+0.20" in detail(report, "anchor_grounding")


def test_anchor_grounding_fails_on_buried_anchor(zone):
    root, _ = zone
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text() + anchor("Sunk", ".", (-4, -1.2, 2), snap=False))
    report = verify(root)
    assert failed(report) == {"anchor_grounding"}
    assert "buried res://scenes/zone.tscn:Sunk dy=-1.20" in detail(report, "anchor_grounding")


def test_anchor_grounding_rejects_snapped_offset_outside_skirt_range(zone):
    root, _ = zone
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text().replace("TerrainOffsetY = -0.2", "TerrainOffsetY = -0.5"))
    assert failed(verify(root)) == {"anchor_grounding"}


def test_check_w_fails_on_studio_cache_in_nested_prefab(zone):
    root, _ = zone
    prefab = root / "game-client/scenes/prefab.tscn"
    prefab.write_text('[ext_resource type="PackedScene" path="res://studio-cache/abc.glb" id="9_x"]\n'
                      + prefab.read_text())
    report = verify(root)
    assert failed(report) == {"check_w_clean"}
    assert "prefab.tscn" in detail(report, "check_w_clean")


def test_check_w_scans_referenced_tres(zone):
    root, _ = zone
    write(root, "game-client/biomes/kit.tres", '[ext_resource path="res://studio-cache/x.glb" id="1"]\n')
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text('[ext_resource type="Resource" path="res://biomes/kit.tres" id="3_kit"]\n'
                         + zone_tscn.read_text())
    assert "kit.tres" in detail(verify(root), "check_w_clean")


def test_missing_visual_scene_fails_closed(zone):
    root, doc = zone
    set_map(root, {**doc, "visualScene": "res://scenes/nope.tscn"})
    assert {"scene_parse", "anchor_grounding", "check_w_clean", "sightline_occlusion"} <= failed(verify(root))


def test_recentring_spawn_and_obstacles_but_not_routes(zone):
    _, doc = zone
    assert s1.spawn_world(doc) == (0.0, 0.0)
    assert s1.obstacle_boxes(doc) == [("rock", 10.0, 10.0, 12.0, 12.0)]


def test_nav_fails_when_wall_blocks_route(zone):
    root, doc = zone
    wall = {"id": "wall", "min_x": 0.0, "min_y": 27.0, "max_x": 40.0, "max_y": 28.0}
    set_map(root, {**doc, "staticObstacles": doc["staticObstacles"] + [wall]})
    report = verify(root)
    assert "nav_connectivity" in failed(report)
    assert "route:trail[1]" in detail(report, "nav_connectivity")


def test_nav_fails_when_slope_exceeds_palette(zone):
    root, _ = zone
    heights = [0.0] * (41 * 41)
    for i in range(41):
        heights[27 * 41 + i] = 5.0  # a 5 m step across the map at z=7
    write(root, "content/maps/test.height.bin", alhg(heights=heights))
    assert "nav_connectivity" in failed(verify(root))


def test_nav_fails_closed_on_zero_targets(zone):
    root, doc = zone
    set_map(root, {**doc, "routes": [{"id": "far", "points": [[500.0, 500.0]]}]})
    report = verify(root)
    assert "0 nav targets" in detail(report, "nav_connectivity")
    assert "ray_targets_count" not in detail(report, "nav_connectivity")


def test_nav_fails_when_spawn_inside_obstacle(zone):
    root, doc = zone
    set_map(root, {**doc, "staticObstacles": [{"id": "cage", "min_x": 19.0, "min_y": 19.0, "max_x": 21.0, "max_y": 21.0}]})
    assert "playerSpawn" in detail(verify(root), "nav_connectivity")


def test_nav_reaches_landmarks_and_exits(zone):
    root, doc = zone
    wall = {"id": "wall", "min_x": 0.0, "min_y": 0.0, "max_x": 40.0, "max_y": 2.0}
    set_map(root, {**doc, "staticObstacles": [wall], "exits": [{"id": "south", "x": 0.0, "z": -19.0}]})
    assert "exits:south" in detail(verify(root), "nav_connectivity")


def test_sightline_fails_when_foreground_foliage_anchor_blocks_eye(zone):
    root, _ = zone
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text() + anchor("Oak", ".", (0, 0, 5), manifest_id="env:tree"))
    report = verify(root)
    assert failed(report) == {"sightline_occlusion"}
    assert "route:trail by anchor:res://scenes/zone.tscn:Oak at 4.0 m" in detail(report, "sightline_occlusion")


def test_sightline_counts_static_obstacles(zone):
    root, doc = zone
    hedge = {"id": "hedge", "min_x": 18.0, "min_y": 26.0, "max_x": 22.0, "max_y": 27.0}
    set_map(root, {**doc, "staticObstacles": [hedge]})
    report = verify(root)
    assert "obstacle:hedge" in detail(report, "sightline_occlusion")


def test_sightline_ignores_far_and_low_occluders(zone):
    root, _ = zone
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text() + anchor("FarOak", ".", (0, 0, 14), manifest_id="env:tree")
                         + anchor("Grass", ".", (0, 0, 3)))
    assert verify(root)["ok"]


def test_sightline_fails_closed_on_zero_ray_targets(zone):
    root, doc = zone
    set_map(root, {**doc, "routes": [], "exits": [{"id": "s", "x": 0.0, "z": 10.0}]})
    assert "ray_targets_count=0" in detail(verify(root), "sightline_occlusion")


@pytest.mark.parametrize("payload,ok,needle", [
    ({"draw_calls": 0}, False, "<= 0"),
    ({"draw_calls": -3}, False, "<= 0"),
    ({"draw_calls": 400}, False, "> 350"),
    ({"draw_calls": 351}, False, "> 350"),
    ({"draw_calls": True}, False, "integer"),
    ({"fps": 60}, False, "integer"),
    ({"draw_calls": 350}, True, "draw_calls=350"),
    ({"zones": {MAP_ID: {"draw_calls": 120}}}, True, "draw_calls=120"),
])
def test_gpu_draw_calls_bounds(zone, tmp_path, payload, ok, needle):
    root, _ = zone
    rp = tmp_path / "gpu.json"
    rp.write_text(json.dumps(payload))
    check = verify(root, gpu_report=rp, skip_gpu=False)["zones"][MAP_ID]["gpu_draw_calls"]
    assert check["ok"] is ok and needle in check["detail"]


def test_gpu_probe_required_unless_skipped(zone):
    root, _ = zone
    assert "no --gpu-report" in detail(verify(root, skip_gpu=False), "gpu_draw_calls")


def test_no_hardcoded_zones_fails_on_zone_id_literal(zone):
    root, _ = zone
    write(root, "game-client/src/World/HuntingZoneSceneLoader.cs", f'class L {{ bool X(string id) => id == "{MAP_ID}"; }}\n')
    report = verify(root)
    assert failed(report) == {"no_hardcoded_zones"}
    assert MAP_ID in report["global"]["no_hardcoded_zones"]["detail"]


def test_no_hardcoded_zones_fails_on_loader_over_450_loc(zone):
    root, _ = zone
    write(root, "game-client/src/World/HuntingZoneSceneLoader.cs", "//\n" * 451)
    assert "451 LOC" in verify(root)["global"]["no_hardcoded_zones"]["detail"]


def test_no_hardcoded_zones_fails_closed_when_file_missing(zone):
    root, _ = zone
    (root / "game-client/src/World/ZoneAssetAnchor.cs").unlink()
    assert "no_hardcoded_zones" in failed(verify(root))


def test_instance_cycle_fails_closed(zone):
    root, _ = zone
    prefab = root / "game-client/scenes/prefab.tscn"
    prefab.write_text('[ext_resource type="PackedScene" path="res://scenes/prefab.tscn" id="2_self"]\n'
                      + prefab.read_text() + '[node name="Again" parent="." instance=ExtResource("2_self")]\n')
    assert "instance cycle" in detail(verify(root), "scene_parse")


def test_real_loader_files_are_clean():
    ids = [p.stem for p in (REPO / "content/maps").glob("*.json") if not p.name.startswith("_")]
    s1.check_no_hardcoded_zones(REPO / "game-client/src/World", ids)


def test_glb_bounds_compose_node_trs(tmp_path):
    doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}],
           "nodes": [{"translation": [0, 2, 0], "scale": [2, 2, 2], "children": [1]}, {"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
           "accessors": [{"min": [-1, 0, -1], "max": [1, 1, 1]}]}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    p = write(tmp_path, "t.glb", b"glTF" + struct.pack("<III", 2, 20 + len(js), len(js)) + b"JSON" + js)
    assert s1.glb_local_aabb(p) == ((-2.0, 2.0, -2.0), (2.0, 4.0, 2.0))



# ---- #275 self-catch guards + L109/L110 folds ---------------------------------------------------

V3_TREE = "res://assets/models/env/maro-clean/tree_emerald_fluffy.glb"
RETIRED_TREE = "res://assets/models/env/maro-bell-v3/kit/maro_hero_tree_emerald.glb"
LEGACY_GLB = "res://studio-cache/legacy-broadleaf.glb"


def add_manifest(root: Path, **entries):
    path = root / "game-client/assets/manifest.json"
    doc = json.loads(path.read_text())
    doc["entries"].update({k: {"scene": v} for k, v in entries.items()})
    path.write_text(json.dumps(doc))


def append_zone(root: Path, text: str):
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text() + text)


def test_legacy_foliage_ban_fails_on_pre_v3_manifest_tree_and_passes_on_maro_v3_kit(zone):
    root, _ = zone
    add_manifest(root, **{"env:maro-broadleaf-tree-a": LEGACY_GLB})
    write(root, "game-client/" + V3_TREE[len("res://"):], glb([-1.0, 0.0, -1.0], [1.0, 5.0, 1.0]))
    append_zone(root, anchor("Hero", ".", (-8, 0, -8), manifest_id=V3_TREE)
                + anchor("Bush", ".", (-9, 0, -8), manifest_id="res://assets/models/env/maro-clean/bush_emerald_large.glb")
                + anchor("Pine", ".", (-10, 0, -8), manifest_id="env:maro-cypress-pine-a"))
    assert verify(root)["ok"]

    append_zone(root, anchor("Old", ".", (-12, 0, -8), manifest_id="env:maro-bush-b")
                + anchor("Direct", ".", (-14, 0, -8), manifest_id=LEGACY_GLB + "#Leaf"))
    prefab = root / "game-client/scenes/prefab.tscn"
    prefab.write_text(f'[ext_resource type="PackedScene" path="{LEGACY_GLB}" id="9_old"]\n' + prefab.read_text())
    report = verify(root)
    assert "legacy_foliage_ban" in failed(report)
    msg = detail(report, "legacy_foliage_ban")
    assert "zone.tscn:Old ManifestId=env:maro-bush-b" in msg
    assert f"zone.tscn:Direct ManifestId={LEGACY_GLB}#Leaf" in msg
    assert f"prefab.tscn ext_resource {LEGACY_GLB}" in msg
    assert "maro-clean/{tree_emerald_fluffy,tree_blossom_fluffy,bush_emerald_large,bush_blossom_small}.glb" in msg


def test_retired_hero_tree_is_banned(zone):
    root, _ = zone
    append_zone(root, anchor("Back", ".", (-8, 0, -8), manifest_id=RETIRED_TREE))
    assert "retired ManifestId=" + RETIRED_TREE in detail(verify(root), "legacy_foliage_ban")


def route_check(points):
    return s1.check_route_smoothness({"routes": [{"id": "r", "points": points}]})


def test_route_smoothness_fails_on_sparse_angular_polygon_and_passes_on_subdivided_curve():
    with pytest.raises(s1.CheckFail, match=r"r\[1\] theta=90.0deg len_prev=40.0m len_next=40.0m"):
        route_check([[0, 0], [0, 40], [40, 40]])
    with pytest.raises(s1.CheckFail, match=r"theta=60.0deg"):
        route_check([[0, 0], [0, 6], [6 * math.sin(math.radians(60)), 6 + 6 * math.cos(math.radians(60))]])
    arc = [[30 * math.cos(math.radians(a)), 30 * math.sin(math.radians(a))] for a in range(0, 91, 10)]
    assert "8 interior vertices smooth" in route_check(arc)
    assert "1 interior vertices" in route_check([[0, 0], [0, 4], [4, 4]])  # short gate turnaround


def test_route_smoothness_collapses_duplicate_corner_vertex():
    with pytest.raises(s1.CheckFail, match=r"r\[1\] theta=90.0deg"):
        route_check([[0, 0], [0, 20], [0, 20], [20, 20]])
    with pytest.raises(s1.CheckFail, match="not finite"):
        route_check([[0, 0], [math.nan, 0], [1, 1]])


def test_malformed_route_or_manifest_entry_fails_closed_not_crash(zone):
    root, doc = zone
    set_map(root, {**doc, "routes": ["bad"]})
    assert "route_smoothness" in failed(verify(root))
    set_map(root, doc)
    write(root, "game-client/assets/manifest.json", json.dumps({"entries": {"env:maro-bush-a": "x"}}))
    assert "legacy_foliage_ban" in failed(verify(root))


def test_legacy_key_as_tres_string_fails(zone):
    root, doc = zone
    write(root, "game-client/assets/biomes/meadow/biome_meadow.tres",
          'ScatterAssetIds = PackedStringArray("env:maro-grass", "env:maro-bush-a")\n'
          'FoliageManifestPrefixes = PackedStringArray("env:maro-bush")\n')
    set_map(root, {**doc, "biomeId": "biome_meadow"})
    report = verify(root)
    assert failed(report) == {"legacy_foliage_ban"}
    assert detail(report, "legacy_foliage_ban").startswith("1 legacy")
    assert "biome_meadow.tres string env:maro-bush-a" in detail(report, "legacy_foliage_ban")


def test_route_smoothness_runs_in_verify_zone(zone):
    root, doc = zone
    route = {"id": "zig", "groundId": "road", "width": 4.0, "points": [[0.0, 0.0], [0.0, 15.0], [12.0, 15.0]]}
    set_map(root, {**doc, "routes": doc["routes"] + [route]})
    report = verify(root)
    assert failed(report) == {"route_smoothness"}
    assert "zig[1]" in detail(report, "route_smoothness")


def test_res_glb_subnode_anchor_uses_glb_bounds_not_proxy(zone):
    root, _ = zone
    write(root, "game-client/" + V3_TREE[len("res://"):], glb([-1.0, 0.0, -1.0], [1.0, 5.0, 1.0]))
    assert s1.anchor_local_aabb(root, {}, V3_TREE + "#Sub") == (((-1.0, 0.0, -1.0), (1.0, 5.0, 1.0)), "glb")
    append_zone(root, anchor("Hero", ".", (0, 0, 5), manifest_id=V3_TREE + "#Sub"))
    assert "anchor:res://scenes/zone.tscn:Hero" in detail(verify(root), "sightline_occlusion")


def test_biome_tres_chain_is_check_w_scanned(zone):
    root, doc = zone
    write(root, "game-client/assets/biomes/meadow/biome_meadow.tres",
          '[ext_resource type="Material" path="res://assets/biomes/meadow/mat.tres" id="1"]\n')
    write(root, "game-client/assets/biomes/meadow/mat.tres", "[resource]\n")
    set_map(root, {**doc, "biomeId": "meadow"})
    assert verify(root)["ok"]
    write(root, "game-client/assets/biomes/meadow/mat.tres", '[ext_resource path="res://studio-cache/t.png" id="1"]\n')
    report = verify(root)
    assert failed(report) == {"check_w_clean"}
    assert "mat.tres" in detail(report, "check_w_clean")


def test_off_grid_unsnapped_backdrop_is_skipped_but_in_grid_stays_strict(zone):
    root, _ = zone
    append_zone(root, anchor("Backdrop", ".", (400, 30, 0), snap=False))
    report = verify(root)
    assert report["ok"]
    assert "distant_backdrops=1" in detail(report, "anchor_grounding")
    append_zone(root, anchor("FarSnapped", ".", (400, 0, 0), offset=-0.9))
    assert "FarSnapped" in detail(verify(root), "anchor_grounding")
    write(root, "game-client/scenes/zone.tscn", f'{ANCHOR_SCRIPT}\n\n[node name="Zone" type="Node3D"]\n\n'
          + anchor("Backdrop", ".", (400, 30, 0), snap=False))
    assert "0 in-grid anchors" in detail(verify(root), "anchor_grounding")


def test_walk_through_portal_is_exempt_but_retaining_wall_arch_occludes(zone):
    root, _ = zone
    add_manifest(root, **{"env:hearthbloom-toll-arch": "res://assets/tree.glb",
                          "env:maro-retaining-wall-arch": "res://assets/tree.glb"})
    append_zone(root, anchor("Arch", ".", (0, 0, 5), manifest_id="env:hearthbloom-toll-arch"))
    report = verify(root)
    assert report["ok"] and "portals=1" in detail(report, "sightline_occlusion")
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text(zone_tscn.read_text().replace("env:hearthbloom-toll-arch", "env:maro-retaining-wall-arch"))
    assert "zone.tscn:Arch" in detail(verify(root), "sightline_occlusion")
    zone_tscn.write_text(zone_tscn.read_text().replace('TerrainOffsetY = 0.0\n\n', 'TerrainOffsetY = 0.0\nWalkThrough = true\n\n'))
    assert "zone.tscn:Arch" in detail(verify(root), "sightline_occlusion")
    for mid, portal in [("env:maro-gate-tower", False), ("res://k/portal-kit/tower.glb#Pillar", False),
                        ("res://k/stone_archway.glb#A", True), ("env:north-gate", True), ("env:wall-gate", False), ("res://k/wall-kit/gate.glb", False)]:
        assert s1.is_walk_through(mid) is portal, mid


def test_nav_fails_on_off_grid_target(zone):  # L109 M1a
    root, doc = zone
    set_map(root, {**doc, "landmarks": [{"id": "lost", "x": 900.0, "z": 0.0}]})
    report = verify(root)
    assert "nav_connectivity" in failed(report)
    assert "off the heightgrid: landmarks:lost" in detail(report, "nav_connectivity")


def test_anchor_grounding_fails_on_empty_scene(zone):  # L109 M1b
    root, _ = zone
    write(root, "game-client/scenes/zone.tscn", '[gd_scene format=3]\n\n[node name="Zone" type="Node3D"]\n')
    assert "0 ZoneAssetAnchor" in detail(verify(root), "anchor_grounding")


def test_check_w_follows_nested_tres_chain(zone):  # L109 M2a
    root, _ = zone
    write(root, "game-client/biomes/kit.tres", '[ext_resource path="res://biomes/inner.tres" id="1"]\n')
    write(root, "game-client/biomes/inner.tres", '[ext_resource path="res://studio-cache/x.glb" id="1"]\n')
    zone_tscn = root / "game-client/scenes/zone.tscn"
    zone_tscn.write_text('[ext_resource type="Resource" path="res://biomes/kit.tres" id="3_kit"]\n' + zone_tscn.read_text())
    assert "inner.tres" in detail(verify(root), "check_w_clean")


def test_position_vector3_is_parsed_without_transform(zone):  # L109 M2b
    root, _ = zone
    append_zone(root, '[node name="Hover" type="Marker3D" parent="."]\nposition = Vector3(4, 0.5, 4)\n'
                      'script = ExtResource("1_anc")\nManifestId = "env:unknown"\nSnapToTerrain = false\n\n')
    assert "floating res://scenes/zone.tscn:Hover dy=+0.50" in detail(verify(root), "anchor_grounding")
    assert s1.parse_transform("Vector3(1, 2, 3)") == (s1.IDENTITY[0], (1.0, 2.0, 3.0))
    with pytest.raises(s1.CheckFail):
        s1.parse_transform("Vector3(1, nan, 3)")


def test_gpu_report_missing_zone_entry_fails_closed(zone, tmp_path):
    root, _ = zone
    rp = tmp_path / "gpu.json"
    rp.write_text(json.dumps({"draw_calls": 10, "zones": {"other": {"draw_calls": 10}}}))
    assert "no integer draw_calls" in detail(verify(root, gpu_report=rp, skip_gpu=False), "gpu_draw_calls")


@pytest.mark.parametrize("zones", [None, [], "x"])
def test_gpu_report_non_dict_zones_fails_closed(zone, tmp_path, zones):  # L109 M2c
    root, _ = zone
    rp = tmp_path / "gpu.json"
    rp.write_text(json.dumps({"zones": zones}))
    assert "is not an object" in detail(verify(root, gpu_report=rp, skip_gpu=False), "gpu_draw_calls")


# ---- F-387 parity guard ---------------------------------------------------------------------------

def test_new_checks_pass_on_the_fixture_zone(zone):
    report = verify(zone[0])
    assert report["ok"]
    for name in ("water_feature_grounding", "landmark_road_clearance"):
        assert report["zones"][MAP_ID][name]["ok"]
    for name in ("foliage_shader_parity", "studio_node_legacy_foliage"):
        assert report["global"][name]["ok"]


def test_water_feature_over_dry_ground_fails_and_plunge_pairing_passes(zone):
    root, doc = zone
    doc["waterLevel"] = -1.0
    set_map(root, doc)
    write(root, "content/maps/test.height.bin", alhg(heights=[0.0] * 1681))
    append_zone(root, anchor("Cliff_Waterfall_A", ".", (0, 0, 8)))
    assert "Cliff_Waterfall_A at (0.0,8.0)" in detail(verify(root), "water_feature_grounding")
    wet = alhg(heights=[-3.0 if (i // 41) * 1.0 - 20 > 10 else 0.0 for i in range(1681)])
    write(root, "content/maps/test.height.bin", wet)
    append_zone(root, anchor("Cliff_Plunge_A", ".", (0, 0, 12)))
    assert "water_feature_grounding" not in failed(verify(root))


def test_water_names_exclude_fallen_and_check_instanced_scene_names(zone):
    assert not s1.is_water_feature_name("Fallen_Log") and not s1.is_water_feature_name("Rockfall_A")
    assert s1.is_water_feature_name("Cliff_Fall_A")
    root, doc = zone
    doc["waterLevel"] = -1.0
    set_map(root, doc)
    append_zone(root, f'[node name="Waterfall_Kit" parent="." instance=ExtResource("2_kit")]\n'
                      f"transform = Transform3D({IDENT}, 0, 0, 8)\n\n")
    assert "Waterfall_Kit" in detail(verify(root), "water_feature_grounding")


def test_landmark_on_road_fails_and_road_spanner_names_are_exempt(zone):
    root, _ = zone
    append_zone(root, anchor("L2_Statue", ".", (0, 0, 5), manifest_id="env:tree"))
    assert "L2_Statue intrudes" in detail(verify(root), "landmark_road_clearance")
    append_zone(root, anchor("L2_Gate", ".", (0, 0, 9), manifest_id="env:tree"))
    assert "L2_Gate" not in detail(verify(root), "landmark_road_clearance")
    assert s1.is_road_spanner("L2_SouthGate", "") and s1.is_road_spanner("L1_Bridge_a", "")
    assert not s1.is_road_spanner("L3_PlazaFountain", "") and not s1.is_road_spanner("L3_Designer", "")
    append_zone(root, anchor("L3_Far", ".", (15, 0, 5), manifest_id="env:tree"))
    assert "L3_Far" not in detail(verify(root), "landmark_road_clearance")


def test_obb_hull_distance_is_exact_for_rotated_footprints():
    diamond = s1.hull2([(0, 1), (1, 0), (0, -1), (-1, 0)])
    assert s1.hull_seg_dist(diamond, (3, -5), (3, 5)) == pytest.approx(2.0)
    assert s1.hull_seg_dist(diamond, (0.5, -5), (0.5, 5)) == 0.0
    assert s1.hull_seg_dist(diamond, (1, 1), (2, 2)) == pytest.approx(math.sqrt(2) / 2)


BIOME = ('[ext_resource type="Material" path="res://assets/biomes/b/mat_tree.tres" id="1_m"]\n[resource]\n'
         'FoliageMaterialsById = {\n"res://assets/m/maro_hero_tree_x.glb": ExtResource("1_m")\n}\n')
CEL = ('[ext_resource type="Shader" path="res://assets/shaders/maro_v2_sculpted_cel.gdshader" id="1_s"]\n[resource]\n'
       'shader = ExtResource("1_s")\nshader_parameter/harmonize_tree_mode = {mode}\n')
BATCHER = 'class ZoneAssetBatcher { Material FoliageFor() { mat.SetShaderParameter("normal_texture", t); } }'


def foliage_fixture(root: Path, mode: str, batcher: str = BATCHER):
    write(root, "game-client/assets/biomes/b/biome_b.tres", BIOME)
    write(root, "game-client/assets/biomes/b/mat_tree.tres", CEL.format(mode=mode))
    write(root, "game-client/assets/m/maro_hero_tree_x.glb", glb([0, 0, 0], [1, 1, 1]))
    write(root, "game-client/src/World/ZoneAssetBatcher.cs", batcher)


def test_foliage_harmonize_mode_is_parsed_as_float_above_half(tmp_path):
    foliage_fixture(tmp_path, "1.0")
    assert "1 sculpted trees checked" in s1.check_foliage_shader_parity(tmp_path)
    foliage_fixture(tmp_path, "0.50")
    with pytest.raises(s1.CheckFail, match="harmonize_tree_mode=0.50"):
        s1.check_foliage_shader_parity(tmp_path)
    foliage_fixture(tmp_path, "1")
    s1.check_foliage_shader_parity(tmp_path)
    foliage_fixture(tmp_path, "0.0")
    with pytest.raises(s1.CheckFail):
        s1.check_foliage_shader_parity(tmp_path)


def test_foliage_clean_biome_with_zero_sculpted_trees_keeps_batcher_data_driven_ok(tmp_path):
    write(tmp_path, "game-client/assets/biomes/b/biome_b.tres", "[resource]\nFoliageMaterialsById = {}\n")
    write(tmp_path, "game-client/src/World/ZoneAssetBatcher.cs", BATCHER)
    assert "1 biome files, 0 sculpted" in s1.check_foliage_shader_parity(tmp_path)
    write(tmp_path, "game-client/src/World/ZoneAssetBatcher.cs", "class ZoneAssetBatcher { void FoliageFor() { } }")
    with pytest.raises(s1.CheckFail, match="FoliageFor neither routes"):
        s1.check_foliage_shader_parity(tmp_path)


def test_foliage_non_batched_hydration_needs_biome_hook(tmp_path):
    body = "void H() { var visual = packed.Instantiate(); batcher.Add(visual); %s }"
    write(tmp_path, "game-client/src/World/HuntingZoneSceneLoader.cs", "class L " + "{ " + body % "// _biome.Apply(visual);" + " }")
    with pytest.raises(s1.CheckFail, match="skips the biome"):
        s1.check_foliage_shader_parity(tmp_path)
    write(tmp_path, "game-client/src/World/HuntingZoneSceneLoader.cs", "class L " + "{ " + body % "_biome.ApplyFoliage(visual);" + " }")
    s1.check_foliage_shader_parity(tmp_path)


def test_foliage_parity_is_clean_on_a_tree_with_no_game_client(tmp_path):
    assert "0 biome files" in s1.check_foliage_shader_parity(tmp_path)
    assert "0 studio" in s1.check_studio_node_legacy_foliage(tmp_path)


def test_studio_node_legacy_foliage_fails_on_legacy_and_retired_keys(tmp_path):
    write(tmp_path, "content/studio/nodes/c/hunting-area-ok.json", '{"props": ["env:maro-clean"]}')
    s1.check_studio_node_legacy_foliage(tmp_path)
    write(tmp_path, "content/studio/nodes/c/hunting-area-old.json", '{"props": ["env:maro-bush-a"]}')
    write(tmp_path, "content/studio/nodes/c/hunting-area-ret.json", '{"glb": "maro_hero_tree_meshy.glb"}')
    with pytest.raises(s1.CheckFail, match=r"hunting-area-old.json env:maro-bush-a.*hunting-area-ret.json retired"):
        s1.check_studio_node_legacy_foliage(tmp_path)
