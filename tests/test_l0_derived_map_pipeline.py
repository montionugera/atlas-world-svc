"""F-329: Step 0-3 (9 surface continents) and Step 4 (01, 02, 04) derived from L0 pass WORLD-01..05 with no waivers.

Everything is generated into a tmp studio that links the live tree read-only; no file under content/ is written.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import compile_world_maps as cwm
import early_map_parity as emp
import step5_qa_gate as qa
import world_topology_gates as wtg
from master_map.validate_master_map import compute_master_map_sha256, load_strict_json

STUDIO = ROOT / "content" / "studio"
# Live L0 km scale (1.0 at 100 px/km, 0.4 at 250): live-content km / m expectations below were measured at 100 px/km.
K = wtg.DEFAULT_PX_PER_KM / wtg.resolve_px_per_km(STUDIO)


def k(v: float, nd: int = 4) -> float:
    return v if K == 1.0 else round(v * K, nd)
SURFACE = [
    "continent-01-hearthbloom-basin",
    "continent-02-clockwork-steppe",
    "continent-03-shattered-halo",
    "continent-04-verdant",
    "continent-05-frostbound",
    "continent-06-embercaldera",
    "continent-07-stormtide",
    "continent-08-umbral",
    "continent-09-astral",
]
STEP4 = ["continent-01-hearthbloom-basin", "continent-02-clockwork-steppe", "continent-04-verdant"]
HB = SURFACE[0]
GENERATED = {"step0-3", "step4", "index.json"}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def run(*args: str | Path, env: dict[str, str] | None = None) -> None:
    proc = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True, check=False, env=env)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]


def tmp_studio(base: Path) -> Path:
    """Live studio linked file by file, with fresh real step0-3/, step4/ and index.json under maps/."""
    studio = base / "content" / "studio"
    studio.mkdir(parents=True)
    for entry in STUDIO.iterdir():
        if entry.name != "maps":
            (studio / entry.name).symlink_to(entry)
    maps = studio / "maps"
    maps.mkdir()
    for entry in (STUDIO / "maps").iterdir():
        if entry.name not in GENERATED:
            (maps / entry.name).symlink_to(entry)
    (maps / "step0-3").mkdir()
    (maps / "step4").mkdir()
    (maps / "step4" / "seeds").symlink_to(STUDIO / "maps" / "step4" / "seeds")
    return studio


RESCALE = 2.5


def _km(v: float) -> float:
    return round(v / RESCALE, 4)


def _z(v: float | None) -> float | None:
    return None if v is None else round(v / RESCALE, 1)


def rescale_topology(topo: dict) -> dict:
    """The reviewed 1:2.5 L0: px_per_km 250; frames, bboxes, portal/anchor xy at 4 dp and z at 1 dp, all / 2.5."""
    t = json.loads(json.dumps(topo))
    t["px_per_km"] = 250
    for realm in t["realms"]:
        f = realm["world_frame_km"]
        f["width_km"], f["height_km"] = _km(f["width_km"]), _km(f["height_km"])
    for r in t["regions"]:
        r["world_bbox_km"] = [_km(v) for v in r["world_bbox_km"]]
    for p in t["border_portals"] + t["vertical_anchors"]:
        p["world_xy_km"] = [_km(v) for v in p["world_xy_km"]]
        p["world_z_m"] = _z(p["world_z_m"])
    for ws in t["watersheds"]:
        ws["inflow_z_m"], ws["outflow_z_m"] = _z(ws["inflow_z_m"]), _z(ws["outflow_z_m"])
    return t


def _replace_link(path: Path, text: str) -> None:
    path.unlink()
    path.write_text(text, encoding="utf-8")


def rescaled_studio(base: Path) -> Path:
    """tmp_studio with the 1:2.5 L0, its schema allowing px_per_km, and km-valued map inputs (creeks, seeds) / 2.5.
    A live L0 already past 100 px/km (F-350) is linked as is: rescaling it again would give 1:6.25."""
    studio = tmp_studio(base)
    topo = load(STUDIO / "world-topology.json")
    for lock in topo["town_locks"]:
        plan = base / lock["town_3d_plan"]
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.symlink_to(ROOT / lock["town_3d_plan"])
    if wtg.resolve_px_per_km(STUDIO) != wtg.DEFAULT_PX_PER_KM:
        return studio
    topo = rescale_topology(topo)
    _replace_link(studio / "world-topology.json", json.dumps(topo, indent=2, sort_keys=True) + "\n")
    (studio / "schemas").unlink()
    shutil.copytree(STUDIO / "schemas", studio / "schemas")
    schema_path = studio / "schemas" / "world-topology.schema.json"
    schema = load(schema_path)
    schema["properties"]["px_per_km"] = {"type": "integer"}
    schema_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    maps = studio / "maps"
    ledger = load(STUDIO / "maps" / "world-gate-waivers.json")
    ledger["baseline_inputs"]["world_topology_sha256"] = wtg.sha256_file(studio / "world-topology.json")
    _replace_link(maps / "world-gate-waivers.json", json.dumps(ledger, indent=2) + "\n")
    creeks = load(STUDIO / "maps" / "local-creeks.json")
    for specs in creeks["continents"].values():
        for spec in specs:
            spec["pts"] = [[_km(x), _km(y)] for x, y in spec["pts"]]
    _replace_link(maps / "local-creeks.json", json.dumps(creeks, indent=2) + "\n")
    (maps / "step4" / "seeds").unlink()
    (maps / "step4" / "seeds").mkdir()
    for seed_path in sorted((STUDIO / "maps" / "step4" / "seeds").glob("*.json")):
        seed = load(seed_path)
        for r in seed["routes"]:
            r["waypoints_km"] = [[_km(x), _km(y)] for x, y in r.get("waypoints_km") or []]
            if "length_km" in r:
                r["length_km"] = round(r["length_km"] / RESCALE, 2)
            if "elevation_profile_m" in r:
                r["elevation_profile_m"] = [_z(z) for z in r["elevation_profile_m"]]
            for b in r.get("bridge_crossings") or []:
                b["x_km"], b["y_km"] = _km(b["x_km"]), _km(b["y_km"])
                if "span_m" in b:
                    b["span_m"] = _z(b["span_m"])
        (maps / "step4" / "seeds" / seed_path.name).write_text(json.dumps(seed, indent=2) + "\n", encoding="utf-8")
    return studio


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> dict:
    live_before = {p: p.read_bytes() for p in (STUDIO / "maps").rglob("*") if p.is_file()}
    studio = tmp_studio(tmp_path_factory.mktemp("l0"))
    maps = studio / "maps"
    run("scripts/continent_step0_3_pipeline.py", "--all-surface", "--out-dir", maps / "step0-3")
    run("scripts/step4_road_pipeline.py", "--three-continents", "--step0-3-dir", maps / "step0-3", "--out-dir", maps / "step4")
    assert cwm.write_studio_maps_index(maps) == []
    rerun = tmp_path_factory.mktemp("l0-rerun")
    run("scripts/continent_step0_3_pipeline.py", "--all-surface", "--out-dir", rerun)
    live_after = {p: p.read_bytes() for p in (STUDIO / "maps").rglob("*") if p.is_file()}
    assert live_before == live_after, "the pipelines wrote into the live content tree"
    return {"studio": studio, "maps": maps, "rerun": rerun, "report": wtg.run_gates(studio, no_waivers=True)}


def test_world_01_to_05_have_zero_violations_without_waivers(world):
    bad = [wtg.format_violation(v) for v in world["report"]["violations"] if v["gate_id"] in ("WORLD-00", "WORLD-01", "WORLD-02", "WORLD-03", "WORLD-04", "WORLD-05")]
    assert bad == []


def test_parent_mask_iou_reaches_target_on_every_masked_surface_continent(world):
    values = world["report"]["values"]
    for cid in SURFACE:
        if cid == "continent-03-shattered-halo":
            continue
        deficit = [v for k, v in values.items() if k.startswith(f"{cid}:") and k.endswith(":parent_mask_iou_deficit")]
        assert deficit == [0], f"{cid}: IoU below {wtg.IOU_TARGET} by {deficit}"


def test_step03_is_byte_deterministic_and_canonical(world):
    for cid in SURFACE:
        a = (world["maps"] / "step0-3" / f"{cid}-step0-3.json").read_text(encoding="utf-8")
        assert a == (world["rerun"] / f"{cid}-step0-3.json").read_text(encoding="utf-8"), cid
        assert a == json.dumps(json.loads(a), indent=2, sort_keys=True) + "\n", cid


def test_lineage_keys_are_top_level_and_mirrored(world):
    for cid in SURFACE:
        doc = load(world["maps"] / "step0-3" / f"{cid}-step0-3.json")
        for key in ("world_overview_sha256", "topology_sha256", "surface_mask_sha256"):
            assert len(doc[key]) == 64 and doc["lineage"][key] == doc[key], (cid, key)
    for cid in STEP4:
        doc = load(world["maps"] / "step4" / f"{cid}-step4.json")
        s03 = world["maps"] / "step0-3" / f"{cid}-step0-3.json"
        assert doc["step0_3_sha256"] == wtg.hashlib.sha256(s03.read_bytes()).hexdigest()
        for key in ("world_overview_sha256", "topology_sha256", "step0_3_sha256"):
            assert doc["lineage"][key] == doc[key], (cid, key)


def test_frames_come_from_l0_world_bbox(world):
    topo = load(STUDIO / "world-topology.json")
    for r in topo["regions"]:
        if r["id"] not in SURFACE:
            continue
        x0, y0, x1, y1 = r["world_bbox_km"]
        frame = load(world["maps"] / "step0-3" / f"{r['id']}-step0-3.json")["frame_km"]
        assert (frame["width_km"], frame["height_km"]) == (round(x1 - x0, 4), round(y1 - y0, 4)), r["id"]


def test_hearthbloom_is_landlocked_with_its_great_central_lake(world):
    doc = load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")
    w, h = doc["frame_km"]["width_km"], doc["frame_km"]["height_km"]
    assert doc["islands_km"] == [] and doc["delta_islands_km"] == []
    assert sorted(map(tuple, doc["landmass_km"])) == sorted([(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]), "no southern ocean"
    lake = next(x for x in doc["hydrology"] if x["id"] == "hearthbloom-great-lake")
    assert lake["kind"] == "lake" and lake["name"] == "Great Central Lake" and lake["area_km2"] > 5.0 * K * K


def test_hearthbloom_inflow_crosses_the_nw_border_from_frostbound_into_the_nw_bay(world):
    hb = load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")
    fb = load(world["maps"] / "step0-3" / "continent-05-frostbound-step0-3.json")
    inflow = next(x for x in hb["hydrology"] if x["id"] == "hearthbloom-basin-inflow")
    outflow = next(x for x in fb["hydrology"] if x["kind"] == "river" and x["flows_to"] == HB)
    sx, sy = inflow["waypoints_km"][0]
    assert 4.5 * K <= sx <= 6.5 * K and sy <= 0.3 * K, inflow["waypoints_km"][0]
    hb_start = (hb["world_bbox_km"][0] + sx, hb["world_bbox_km"][1] + sy)
    ex, ey = outflow["waypoints_km"][-1]
    fb_end = (fb["world_bbox_km"][0] + ex, fb["world_bbox_km"][1] + ey)
    assert math.hypot(hb_start[0] - fb_end[0], hb_start[1] - fb_end[1]) * 1000.0 <= 100.0 * K, (hb_start, fb_end)
    lake = next(x for x in hb["hydrology"] if x["id"] == "hearthbloom-great-lake")
    mx, my = inflow["waypoints_km"][-1]
    assert inflow["flows_to"] == lake["id"] and mx < lake["center_km"][0] and my < lake["center_km"][1], (mx, my)


def test_great_lake_keeps_its_island_polygons(world):
    doc = load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")
    w, h = doc["frame_km"]["width_km"], doc["frame_km"]["height_km"]
    lake = next(x for x in doc["hydrology"] if x["id"] == "hearthbloom-great-lake")
    rings = lake["island_polygons_km"]
    assert lake["lake_islands"] >= 1 and len(rings) == lake["lake_islands"]
    for ring in rings:
        assert len(ring) >= 3 and all(0.0 <= x <= w and 0.0 <= y <= h for x, y in ring), ring
    outer = lake["outer_polygon_km"]
    assert len(outer) >= 3 and len(outer) < len(lake["polygon_km"])


def test_hearthbloom_step4_routes_stay_bridged_after_the_nw_river(world):
    v = load(world["maps"] / "step4" / f"{HB}-step4.json")["verification"]
    assert (v["unbridged_water_routes"], v["failed_routes"], v["broken_junctions"]) == ([], [], [])


def _seg_dist(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


DIR_DEG = {"E": 0.0, "NE": 45.0, "N": 90.0, "NW": 135.0, "W": 180.0, "SW": -135.0, "S": -90.0, "SE": -45.0}
MARO_PLACEMENTS = {"lakeside_cliff": ("E", "SE"), "lakeside_peninsula": ("NE", "E")}


def _in_sectors(bearing: float, dirs) -> bool:
    return any(abs((bearing - DIR_DEG[d] + 180.0) % 360.0 - 180.0) <= 22.5 for d in dirs)


def test_maro_bell_sits_on_the_east_shore_of_the_great_lake(world):
    doc = load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")
    town = next(n for n in doc["nodes"] if n["id"] == "town-lantern-hollow")
    lake = next(x for x in doc["hydrology"] if x["id"] == "hearthbloom-great-lake")["polygon_km"]
    p = (town["x_km"], town["y_km"])
    shore_m = 1000.0 * min(_seg_dist(p, a, b) for a, b in zip(lake, lake[1:] + lake[:1]))
    assert shore_m < 200.0 * K and town["placement"] in MARO_PLACEMENTS and town["lake_id"] == "hearthbloom-great-lake"
    cx = sum(q[0] for q in lake) / len(lake)
    cy = sum(q[1] for q in lake) / len(lake)
    bearing = math.degrees(math.atan2(-(p[1] - cy), p[0] - cx))
    if town["placement"] == "lakeside_cliff":
        assert _in_sectors(bearing, ("E", "SE")), f"Maro Bell bearing {bearing:.1f} deg is not E/SE of the lake"
    else:
        dirs = {*MARO_PLACEMENTS["lakeside_peninsula"], *town.get("shore_dirs", [])}
        assert _in_sectors(bearing, dirs), f"Maro Bell bearing {bearing:.1f} deg is not in {sorted(dirs)} of the lake"


def test_step4_routes_all_pass_and_border_portals_meet(world):
    portals = {}
    for cid in STEP4:
        doc = load(world["maps"] / "step4" / f"{cid}-step4.json")
        assert doc["verification"]["failed_routes"] == [], cid
        x0, y0 = doc["world_bbox_km"][:2]
        for r in doc["routes"]:
            if r.get("portal_id"):
                end = r["waypoints_km"][-1]
                portals.setdefault(r["portal_id"], []).append((x0 + end[0], y0 + end[1]))
    shared = {k: v for k, v in portals.items() if len(v) == 2}
    assert {"kettle-whistle-viaduct", "canopy-causeway-crossing"} <= set(shared)
    for pid, (a, b) in shared.items():
        assert math.hypot(a[0] - b[0], a[1] - b[1]) * 1000.0 <= 0.01, pid


def test_spatial_bundle_is_deterministic_and_schema_valid(world, tmp_path):
    studio = world["studio"]
    a, b = cwm.spatial_bundle_text(studio), cwm.spatial_bundle_text(studio)
    assert a == b
    out = tmp_path / "world-spatial-bundle.json"
    out.write_text(a, encoding="utf-8")
    node = shutil.which("node")
    assert node, "node is required to validate the bundle with Ajv"
    script = (
        "const [schema, doc] = process.argv.slice(1);"
        "import('./scripts/lib/story.mjs').then(({ compileSchema }) => {"
        "const errs = []; const v = compileSchema(schema, 'bundle', (m) => errs.push(m));"
        "if (!v) { console.error(errs.join('\\n')); process.exit(2); }"
        "const ok = v(JSON.parse(require('fs').readFileSync(doc, 'utf8')));"
        "if (!ok) console.error(JSON.stringify(v.errors.slice(0, 5)));"
        "process.exit(ok ? 0 : 1); });"
    )
    proc = subprocess.run(
        [node, "-e", script, str(ROOT / "content/schemas/world-spatial-bundle.schema.json"), str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    bundle = json.loads(a)
    tol = 0.01
    for region in bundle["regions"]:
        x0, y0, x1, y1 = region["world_bbox_km"]
        shapes = [
            *(("lake", g["id"], g["polygon_km"]) for g in region["lakes"]),
            *(("river", g["id"], g["polyline_km"]) for g in region["rivers"]),
            *(("chasm", g["id"], g["polygon_km"]) for g in region["chasm_masks"]),
            *(("route", g["id"], g["polyline_km"]) for g in region["routes"]),
        ]
        for kind, gid, pts in shapes:
            assert pts, (region["id"], kind, gid)
            for x, y in pts:
                assert x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol, f"{region['id']} {kind} {gid} vertex {[x, y]} outside world_bbox_km"
    hb = next(r for r in bundle["regions"] if r["id"] == HB)
    assert hb["routes"] and hb["lakes"] and hb["rivers"] and hb["chasm_masks"]
    maro = next(t for t in hb["towns"] if t["town_id"] == "town-lantern-hollow")
    assert maro["placement"] in MARO_PLACEMENTS
    # Step 4 output drops the POI binding, so read it from the seed routes the pipeline routed.
    seeds = load(STUDIO / "maps" / "step4" / "seeds" / f"{HB}-route-specs.json")["routes"]
    poi = {(sd["id"], i): sd.get(key) for sd in seeds for i, key in ((0, "from_poi_id"), (-1, "to_poi_id"))}
    s4 = load(world["maps"] / "step4" / f"{HB}-step4.json")
    maro_ends = [
        rt["polyline_km"][i]
        for rt, src in zip(hb["routes"], s4["routes"])
        for i in (0, -1)
        if poi.get((src["id"], i)) == "town-lantern-hollow"
    ]
    assert maro_ends, "no Step 4 route starts or ends at Maro Bell"
    for end in maro_ends:
        assert math.hypot(end[0] - maro["world_xy_km"][0], end[1] - maro["world_xy_km"][1]) <= tol, (end, maro["world_xy_km"])


def test_game_db_web_reads_the_l0_output(world):
    """F-312 consumers: the maps index validates and the Hearthbloom vector-map suite passes on the dynamic L0 frame."""
    assert cwm.check_studio_maps_index(world["maps"]) == []
    node = shutil.which("node")
    assert node, "node is required for the vector-map suite"
    proc = subprocess.run(
        [node, "--test", "scripts/tests/hearthbloom-vector-map.test.mjs"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "ATLAS_STUDIO_DIR": str(world["studio"])},
    )
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-2000:]


def _py(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True, check=False)


def test_step4_viewer_renders_hearthbloom_on_its_l0_frame(world, tmp_path):
    out_html, out_png = tmp_path / "hb.html", tmp_path / "hb.png"
    proc = _py("scripts/export_step4_vector_viewer.py", "--continent", HB, "--step0-3-dir", world["maps"] / "step0-3", "--step4-dir", world["maps"] / "step4", "--out-html", out_html, "--export-png", out_png)
    assert proc.returncode == 0, proc.stderr[-2000:]
    s03 = load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")
    s4 = load(world["maps"] / "step4" / f"{HB}-step4.json")
    w_m, h_m = round(s03["frame_km"]["width_km"] * 1000), round(s03["frame_km"]["height_km"] * 1000)
    page = out_html.read_text(encoding="utf-8")
    assert f'viewBox="0 0 {w_m} {h_m}"' in page and "36000" not in page
    assert len(s03["nodes"]) == 43 and len(s4["routes"]) >= 89
    assert all(n["id"] in page for n in s03["nodes"]) and all(r["id"] in page for r in s4["routes"])
    from PIL import Image

    with Image.open(out_png) as im:
        assert im.width == qa.frame_px(s03["frame_km"])[0] and im.height > qa.frame_px(s03["frame_km"])[1]
        assert len(set(im.crop((0, 0, im.width, 40)).getdata())) > 1, "title header bar is blank"


def test_step5_layout_blueprint_is_frame_sized_with_the_lock_stubbed(world, tmp_path):
    stub = "import sys; sys.path.insert(0, 'scripts'); import step5_map_art_renderer as r; r.require_step0_1_gate_pass = lambda *a, **k: None; sys.exit(r.main(sys.argv[1:]))"
    proc = subprocess.run([sys.executable, "-c", stub, "--layout-blueprint", "--continent", HB, "--step4-dir", world["maps"] / "step4", "--out-dir", tmp_path], cwd=ROOT, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr[-2000:]
    frame = load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")["frame_km"]
    from PIL import Image

    with Image.open(tmp_path / f"{HB}-layout-blueprint.png") as im:
        assert im.size == qa.frame_px(frame) == (1536, 1229)
    assert qa.check_blueprints_preflight(world["maps"] / "step0-3", tmp_path, [HB]) == []


def test_step5_freshness_flags_live_plates_and_passes_a_matching_manifest(world, tmp_path):
    maps = world["maps"]
    assert qa.check_step5_freshness(STUDIO / "maps" / "step5", maps / "step0-3", maps / "step4", world["studio"]) == []
    s4 = {cid: load(maps / "step4" / f"{cid}-step4.json") for cid in STEP4}
    manifest = {
        "continents": STEP4,
        "step0_3_sha256": {cid: wtg.sha256_file(maps / "step0-3" / f"{cid}-step0-3.json") for cid in STEP4},
        "step4_sha256": {cid: wtg.sha256_file(maps / "step4" / f"{cid}-step4.json") for cid in STEP4},
        "world_overview_sha256": s4[HB]["world_overview_sha256"],
        "topology_sha256": s4[HB]["topology_sha256"],
    }
    (tmp_path / "three-continents-step5-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert qa.check_step5_freshness(tmp_path, maps / "step0-3", maps / "step4", world["studio"]) == []
    manifest["step4_sha256"] = {cid: "0" * 64 for cid in STEP4}
    (tmp_path / "three-continents-step5-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    stale = qa.check_step5_freshness(tmp_path, maps / "step0-3", maps / "step4", world["studio"])
    assert {f["continent_id"] for f in stale} == set(STEP4) and all(f["code"] == "STEP5_STALE" for f in stale)


CREEK = "cinnamon-mill-creek"
TAVA = "town-cinnamon-mill-haven"
CREEK_SPEC = {
    "id": CREEK,
    "name": "Cinnamon Mill Creek",
    "widths": [14, 18, 22, 26],
    "pts": [[k(x), k(y)] for x, y in [[2.05, 4.35], [2.32, 4.72], [2.56, 5.10], [2.80, 5.42], [2.895, 5.590], [2.908, 5.680], [2.915, 5.760]]],
    "sink": "lake",
    "flows_to": "hearthbloom-great-lake",
}


@pytest.fixture(scope="module")
def creek_world(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Hearthbloom Step 0-3 and Step 4 built from a tmp studio whose maps/local-creeks.json adds Cinnamon Mill Creek."""
    studio = tmp_studio(tmp_path_factory.mktemp("creek"))
    maps = studio / "maps"
    (maps / "local-creeks.json").unlink(missing_ok=True)
    (maps / "local-creeks.json").write_text(json.dumps({"continents": {HB: [CREEK_SPEC]}}), encoding="utf-8")
    env = {**os.environ, "ATLAS_STUDIO_DIR": str(studio)}
    run("scripts/continent_step0_3_pipeline.py", "--continent", HB, "--out-dir", maps / "step0-3", env=env)
    run("scripts/step4_road_pipeline.py", "--continent", HB, "--step0-3-dir", maps / "step0-3", "--out-dir", maps / "step4", env=env)
    return {"s03": load(maps / "step0-3" / f"{HB}-step0-3.json"), "s4": load(maps / "step4" / f"{HB}-step4.json")}


def test_step03_matches_the_live_committed_bytes_on_every_continent(world):
    for cid in SURFACE:
        assert (world["maps"] / "step0-3" / f"{cid}-step0-3.json").read_bytes() == (STUDIO / "maps" / "step0-3" / f"{cid}-step0-3.json").read_bytes(), cid


def test_local_creeks_loader_is_a_no_op_without_the_file_or_continent_key(tmp_path, monkeypatch):
    import continent_step0_3_pipeline as s03

    monkeypatch.setenv("ATLAS_STUDIO_DIR", str(tmp_path))
    assert s03.load_local_creeks(HB) == []
    (tmp_path / "maps").mkdir()
    (tmp_path / "maps" / "local-creeks.json").write_text(json.dumps({"continents": {"continent-04-verdant": [CREEK_SPEC]}}), encoding="utf-8")
    assert s03.load_local_creeks(HB) == []
    assert [c["id"] for c in s03.load_local_creeks("continent-04-verdant")] == [CREEK]


@pytest.mark.parametrize("bad", [{"widths": [14, 130]}, {"pts": [[2.0, 4.0]]}, {"sink": "portal"}, {"flows_to": None}])
def test_local_creeks_loader_rejects_malformed_entries(tmp_path, monkeypatch, bad):
    import continent_step0_3_pipeline as s03

    entry = {k: v for k, v in {**CREEK_SPEC, **bad}.items() if v is not None}
    (tmp_path / "maps").mkdir()
    (tmp_path / "maps" / "local-creeks.json").write_text(json.dumps({"continents": {HB: [entry]}}), encoding="utf-8")
    monkeypatch.setenv("ATLAS_STUDIO_DIR", str(tmp_path))
    with pytest.raises(ValueError):
        s03.load_local_creeks(HB)


def test_local_creek_reaches_step03_and_step4_as_a_downhill_connected_creek(creek_world):
    for doc in (creek_world["s03"], creek_world["s4"]):
        creek = next(h for h in doc["hydrology"] if h["id"] == CREEK)
        assert creek["kind"] == "creek" and creek["flows_to"] == "hearthbloom-great-lake"
    v = creek_world["s03"]["verification"]
    check = next(c for c in v["hydrology_checks"] if c["id"] == CREEK)
    assert check["sinuosity"] >= 1.03 and check["flows_downhill"] and check["mouth_connected"]
    assert v["all_rivers_downhill"] is True
    assert (v["disconnected_river_mouths"], v["submerged_towns"], v["towns_without_safe_gate"]) == ([], [], [])


def test_creek_scale_carving_spares_tava_fair_and_the_spice_kiln_cellar(world, creek_world):
    base = {n["id"]: n for n in load(world["maps"] / "step0-3" / f"{HB}-step0-3.json")["nodes"]}
    after = {n["id"]: n for n in creek_world["s03"]["nodes"]}
    assert (after[TAVA]["x_km"], after[TAVA]["y_km"]) == (k(3.0, 3), k(5.65, 3))
    assert abs(after[TAVA]["elev_m"] - base[TAVA]["elev_m"]) <= 0.5
    assert after["dungeon-spice-kiln-cellar"] == base["dungeon-spice-kiln-cellar"]


def test_step4_bridges_the_creek_and_keeps_tava_fair_dry_to_the_west(creek_world):
    import early_map_parity as emp

    s4 = creek_world["s4"]
    assert s4["verification"]["unbridged_water_routes"] == []
    route = next(r for r in s4["routes"] if r["id"] == "link-ginger-steam-terraces--cinnamon-bellows-bluff")
    assert CREEK in [b.get("hydrology_id") for b in route.get("bridge_crossings") or []]
    fr = emp.sector_fracs(k(3.0, 3), k(5.65, 3), emp.Step4Water(s4).is_water, emp.probe_radii_km(s4["frame_km"]))
    assert fr["W"] < 0.25 and fr["NW"] < 0.25, fr


def test_town_plan_backed_by_the_step4_creek_audits_clean(creek_world):
    from test_audit_town_plan import atp, base_plan, west_creek, with_channel

    plan = with_channel(base_plan(), west_creek(source="step4_hydrology", step4_hydrology_id=CREEK))
    plan["town_id"] = TAVA
    assert atp.audit(plan, step4=creek_world["s4"]) == ([], [])


def test_bridge_clamp_keeps_a_near_town_bridge_on_its_waterway():
    import step5_map_art_renderer as r

    creek = [(95.0, 0.0), (105.0, 0.0), (105.0, 200.0), (95.0, 200.0)]
    town_x, bx, by = 92.0, 100.0, 100.0
    push = min(15.0, max(0.0, 29.0 - (bx - town_x)))
    assert push == 15.0
    assert r._clamp_bridge_to_waterway(bx, by, bx + push, by, creek) == (bx, by)
    river = [(80.0, 0.0), (130.0, 0.0), (130.0, 200.0), (80.0, 200.0)]
    assert r._clamp_bridge_to_waterway(bx, by, bx + push, by, river) == (bx + push, by)
    assert r._clamp_bridge_to_waterway(bx, by, bx + push, by, []) == (bx + push, by)


# ---------------------------------------------------------------- 1:2.5 end to end (Wave 1 proof, tmp_path only)
FRAMES_250 = {HB: (6.144, 4.914, (1536, 1229)), "continent-02-clockwork-steppe": (3.072, 4.158, (768, 1040)), "continent-04-verdant": (5.376, 6.48, (1344, 1620))}
STUB_LOCK = "import sys; sys.path.insert(0, 'scripts'); import step5_map_art_renderer as r; r.require_step0_1_gate_pass = lambda *a, **k: None; sys.exit(r.main(sys.argv[1:]))"
DEM_PROBE = """import sys, json; sys.path.insert(0, 'scripts'); import continent_step0_3_pipeline as s
from pathlib import Path
cid = sys.argv[1]; s.set_frame(*s.region_frame_km(cid)); prof = s.scale_profile(s.BIOME_PROFILES[cid]); surf = s.derive_surface(cid, prof)
dists = {json.loads(p.read_text())['id']: json.loads(p.read_text()) for p in (s.STUDIO_DIR / 'districts').rglob('*.json')}
dem, _ = s.build_dem(cid, prof, surf['labels'], s.town_lock_anchors(cid, surf, dists)); print(json.dumps([s.STEP_M, len(dem[0]), len(dem)]))"""


@pytest.fixture(scope="module")
def world250(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """The reviewed 1:2.5 L0 through Step 0-3, Step 4 and a $0 Step 5 re-composite of the live painted underlays, in tmp_path."""
    live_before = {p: p.read_bytes() for p in (STUDIO / "maps").rglob("*") if p.is_file()}
    studio = rescaled_studio(tmp_path_factory.mktemp("l0-250"))
    maps = studio / "maps"
    env = {**os.environ, "ATLAS_STUDIO_DIR": str(studio)}
    run("scripts/continent_step0_3_pipeline.py", "--all-surface", "--out-dir", maps / "step0-3", env=env)
    run("scripts/step4_road_pipeline.py", "--three-continents", "--step0-3-dir", maps / "step0-3", "--out-dir", maps / "step4", env=env)
    (maps / "step5").unlink()
    (maps / "step5").mkdir()
    for cid in STEP4:
        shutil.copyfile(STUDIO / "maps" / "step5" / f"{cid}-underlay.png", maps / "step5" / f"{cid}-underlay.png")
    run("-c", STUB_LOCK, "--step4-dir", maps / "step4", "--out-dir", maps / "step5", "--underlay-dir", maps / "step5", env=env)
    run("-c", STUB_LOCK, "--layout-blueprint", "--step4-dir", maps / "step4", "--out-dir", maps / "step5", env=env)
    assert cwm.write_studio_maps_index(maps) == []
    assert live_before == {p: p.read_bytes() for p in (STUDIO / "maps").rglob("*") if p.is_file()}, "the pipelines wrote into the live content tree"
    return {"studio": studio, "maps": maps, "env": env, "report": wtg.run_gates(studio, no_waivers=True)}


def _gate(world250: dict, *args: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "scripts/step5_qa_gate.py", *map(str, args)], cwd=ROOT, env=world250["env"], capture_output=True, text=True, check=False)


def test_250_topology_is_the_reviewed_pin_with_frames_plates_and_dem(world250):
    assert wtg.sha256_file(world250["studio"] / "world-topology.json") in {wtg.TOPOLOGY_SHA256_RESCALED_250, wtg.TOPOLOGY_SHA256_W6_RESCALED_250}
    for cid, (w, h, px) in FRAMES_250.items():
        frame = load(world250["maps"] / "step0-3" / f"{cid}-step0-3.json")["frame_km"]
        assert (frame["width_km"], frame["height_km"], frame["px_per_km"]) == (w, h, 250)
        assert qa.frame_px(frame) == px
        from PIL import Image

        with Image.open(world250["maps"] / "step5" / f"{cid}-layout-blueprint.png") as im:
            assert im.size == px
    proc = subprocess.run([sys.executable, "-c", DEM_PROBE, HB], cwd=ROOT, env=world250["env"], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert json.loads(proc.stdout) == [20.0, 308, 247]


def test_250_world_00_to_06_have_zero_violations_without_waivers(world250):
    assert [wtg.format_violation(v) for v in world250["report"]["violations"]] == []


def test_250_step4_routes_are_bridged_graded_and_guardrail_clean(world250):
    for cid in STEP4:
        v = load(world250["maps"] / "step4" / f"{cid}-step4.json")["verification"]
        assert v["failed_routes"] == [] and v["unbridged_water_routes"] == [] and v["broken_junctions"] == [], (cid, v)
        assert v["lake_crossing_routes"] == [] and v["sea_crossing_routes"] == [], cid
        assert v["guardrail_passed_count"] == v["routes_count"] > 0, cid
        assert v["max_grade_pct"] <= 20.0, (cid, v["max_grade_pct"])


def test_250_early_parity_ev1_to_ev4_pass(world250):
    maps = world250["maps"]
    out = ROOT / "build" / "pytest-ev-250"
    try:
        assert qa.check_early_parity_gate(sorted(set(STEP4) | qa.lock_regions(world250["studio"])), maps / "step4", out, world250["studio"]) == []
    finally:
        shutil.rmtree(out, ignore_errors=True)
    for cid in STEP4:
        failures, res = emp.check_underlay_drift(cid, load(maps / "step4" / f"{cid}-step4.json"), maps / "step5" / f"{cid}-underlay.png")
        assert failures == [], (cid, res)


def test_250_blueprints_and_step5_freshness_gates_pass(world250):
    maps = world250["maps"]
    out = ROOT / "build" / "pytest-bp-250"
    try:
        proc = _gate(world250, "--check-blueprints", "--step0-3-dir", maps / "step0-3", "--step5-dir", maps / "step5", "--step4-dir", maps / "step4", "--out-dir", out)
    finally:
        shutil.rmtree(out, ignore_errors=True)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    proc = _gate(world250, "--check-step5-freshness", "--strict", "--step0-3-dir", maps / "step0-3", "--step5-dir", maps / "step5", "--step4-dir", maps / "step4")
    assert proc.returncode == 0 and '"step5_stale": 0' in proc.stdout, proc.stdout[-2000:] + proc.stderr[-2000:]
    manifest = load(maps / "step5" / "three-continents-step5-manifest.json")
    assert manifest["px_per_km"] == 250 and manifest["topology_sha256"] in {wtg.TOPOLOGY_SHA256_RESCALED_250, wtg.TOPOLOGY_SHA256_W6_RESCALED_250}
    assert manifest["topology_sha256"] == wtg.sha256_file(world250["studio"] / "world-topology.json")


def test_250_vector_viewer_png_is_frame_sized(world250, tmp_path):
    maps = world250["maps"]
    out_png = tmp_path / "hb.png"
    proc = _py("scripts/export_step4_vector_viewer.py", "--continent", HB, "--step0-3-dir", maps / "step0-3", "--step4-dir", maps / "step4", "--out-html", tmp_path / "hb.html", "--export-png", out_png)
    assert proc.returncode == 0, proc.stderr[-2000:]
    from PIL import Image

    with Image.open(out_png) as im:
        assert im.width == 1536 and im.height > 1229


# ---------------------------------------------------------------------------
# F-424: master_map_sha256 emission in spatial bundle
# ---------------------------------------------------------------------------


def _studio_with_real_master(base: Path) -> Path:
    """G3: tmp_studio but maps/master is a real directory (not a symlink to live content),
    and step0-3/step4 link the live outputs so build_spatial_bundle succeeds."""
    studio = tmp_studio(base)
    maps = studio / "maps"
    master_link = maps / "master"
    if master_link.is_symlink():
        target = master_link.resolve()
        master_link.unlink()
        shutil.copytree(target, master_link)
    for sub in ("step0-3", "step4"):
        d = maps / sub
        if d.is_dir() and not d.is_symlink():
            shutil.rmtree(d)
        elif d.is_symlink():
            d.unlink()
        d.symlink_to(STUDIO / "maps" / sub)
    return studio


def test_master_map_sha256_emitted_and_deterministic(tmp_path):
    studio = _studio_with_real_master(tmp_path)
    mm_path = studio / "maps" / "master" / f"{HB}.master-map.json"
    assert mm_path.is_file()
    bundle = cwm.build_spatial_bundle(studio)
    hb = next(r for r in bundle["regions"] if r["id"] == HB)
    assert "master_map_sha256" in hb
    mm_obj, _ = load_strict_json(mm_path)
    assert hb["master_map_sha256"] == compute_master_map_sha256(mm_obj)
    for lock_state in ("draft", "review", "locked"):
        mm_obj["lock"] = {"state": lock_state, "owner_signoff": None, "tag": None}
        mm_path.write_text(json.dumps(mm_obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        b2 = cwm.build_spatial_bundle(studio)
        hb2 = next(r for r in b2["regions"] if r["id"] == HB)
        assert hb2["master_map_sha256"] == hb["master_map_sha256"], f"sha changed with lock={lock_state}"


def test_master_map_sha256_absent_when_no_file(tmp_path):
    studio = _studio_with_real_master(tmp_path)
    mm_path = studio / "maps" / "master" / f"{HB}.master-map.json"
    mm_path.unlink()
    bundle = cwm.build_spatial_bundle(studio)
    hb = next(r for r in bundle["regions"] if r["id"] == HB)
    assert "master_map_sha256" not in hb


def test_master_map_malformed_json_fails_closed(tmp_path):
    studio = _studio_with_real_master(tmp_path)
    mm_path = studio / "maps" / "master" / f"{HB}.master-map.json"
    mm_path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        cwm.build_spatial_bundle(studio)


def test_master_map_non_dict_root_fails_closed(tmp_path):
    studio = _studio_with_real_master(tmp_path)
    mm_path = studio / "maps" / "master" / f"{HB}.master-map.json"
    for payload in ("[]", '"text"'):
        mm_path.write_text(payload, encoding="utf-8")
        with pytest.raises(ValueError, match="root must be a JSON object"):
            cwm.build_spatial_bundle(studio)


def test_master_map_nan_fails_closed(tmp_path):
    studio = _studio_with_real_master(tmp_path)
    mm_path = studio / "maps" / "master" / f"{HB}.master-map.json"
    mm_obj, _ = load_strict_json(mm_path)
    mm_obj["_nan_test"] = float("nan")
    mm_path.write_bytes(json.dumps(mm_obj, allow_nan=True).encode())
    with pytest.raises(ValueError):
        cwm.build_spatial_bundle(studio)


def test_master_map_sha256_passes_ajv(tmp_path):
    studio = _studio_with_real_master(tmp_path)
    text = cwm.spatial_bundle_text(studio)
    out = tmp_path / "bundle.json"
    out.write_text(text, encoding="utf-8")
    node = shutil.which("node")
    assert node
    script = (
        "const [schema, doc] = process.argv.slice(1);"
        "import('./scripts/lib/story.mjs').then(({ compileSchema }) => {"
        "const errs = []; const v = compileSchema(schema, 'bundle', (m) => errs.push(m));"
        "if (!v) { console.error(errs.join('\\n')); process.exit(2); }"
        "const ok = v(JSON.parse(require('fs').readFileSync(doc, 'utf8')));"
        "if (!ok) console.error(JSON.stringify(v.errors.slice(0, 5)));"
        "process.exit(ok ? 0 : 1); });"
    )
    proc = subprocess.run(
        [node, "-e", script, str(ROOT / "content/schemas/world-spatial-bundle.schema.json"), str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
