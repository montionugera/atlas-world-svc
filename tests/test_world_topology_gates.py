"""F-326: fail-closed WORLD-01..06 gates, waiver anti-gaming, blind falsifier and entry-point locks."""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import compile_world_maps as cwm
import step5_gpt_painterly_pipeline as s5g
import step5_map_art_renderer as s5r
import step5_qa_gate as qa
import world_topology_gates as wtg

STUDIO = ROOT / "content" / "studio"
LEDGER = STUDIO / "maps" / "world-gate-waivers.json"
HB = "continent-01-hearthbloom-basin"
FROST = "continent-05-frostbound"
VERDANT = "continent-04-verdant"
MAW = "continent-11-buried-maw-underearth"
SURFACE = "content/studio/maps/painted/world-godscar/surface.webp"
MASK = "content/studio/maps/world-godscar-surface-mask.png"
TOPO = "content/studio/world-topology.json"
THREE = [VERDANT, HB, "continent-02-clockwork-steppe"]
TOWN_PLAN = "game-client/assets/data/towns/maro_bell_v3_town.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def codes(report: dict, region: str | None = None) -> set[str]:
    return {
        v["code"]
        for v in report["violations"]
        if region is None or v["region_id"] == region
    }


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# Real dirs, never symlinks: tests rewrite files inside them, which must never reach the live tree.
REAL_DIRS = ("maps", "maps/step0-3")


def _mirror(src: Path, dst: Path, cut: set[str], rel: str = "") -> None:
    """Symlink `src` into `dst`, recreating REAL_DIRS and every directory holding a `cut` path."""
    dst.mkdir(parents=True, exist_ok=True)
    for entry in src.iterdir():
        r = rel + entry.name
        if r in cut:
            continue
        if r in REAL_DIRS or any(c.startswith(r + "/") for c in cut):
            _mirror(entry, dst / entry.name, cut, r + "/")
        else:
            (dst / entry.name).symlink_to(entry)


def studio_with(
    tmp_path: Path,
    ledger=None,
    topology=None,
    drop_step03: str | None = None,
    files: dict[str, dict | None] | None = None,
) -> Path:
    """A studio dir that links every live file except the mutated ledger / topology, one dropped step0-3 map,
    and `files` (studio-relative path -> JSON doc to write; None drops the file)."""
    studio = tmp_path / "content" / "studio"
    docs = dict(files or {})
    for rel, mutate in (
        (f"maps/{LEDGER.name}", ledger),
        ("world-topology.json", topology),
    ):
        if mutate is not None:
            doc = copy.deepcopy(docs[rel]) if rel in docs else load(STUDIO / rel)
            mutate(doc)
            docs[rel] = doc
    if drop_step03:
        for p in (STUDIO / "maps" / "step0-3").iterdir():
            if p.name.startswith(drop_step03):
                docs[f"maps/step0-3/{p.name}"] = None
    _mirror(STUDIO, studio, set(docs))
    plan = tmp_path / TOWN_PLAN
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.symlink_to(ROOT / TOWN_PLAN)
    for rel, doc in docs.items():
        if doc is not None:
            (studio / rel).write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return studio


def broken_hearthbloom_step03() -> dict:
    """The Phase-1 Hearthbloom defects, drawn from scratch: open sea on the south 28% of a landlocked frame
    (false_sea_edge_pct 40.0), 4 islands, glaze-delta-mid draining into that fake south sea, no lineage hashes."""
    w, h, coast = 12.0, 10.0, 7.2
    return {
        "frame_km": {"width_km": w, "height_km": h, "origin": "NW", "units": "km"},
        "landmass_km": [[0, 0], [w, 0], [w, coast], [0, coast], [0, 0]],
        "islands_km": [
            [[x, 8.4], [x + 0.6, 8.4], [x + 0.3, 8.9], [x, 8.4]]
            for x in (1.0, 3.5, 8.0, 10.0)
        ],
        "delta_islands_km": [],
        "hydrology": [
            {
                "id": "glaze-delta-mid",
                "kind": "river",
                "centerline_smooth_km": [[6.0, 5.0], [6.0, 9.0]],
            }
        ],
    }


def broken_hearthbloom_files() -> dict[str, dict | None]:
    """Overrides that recreate broken Hearthbloom whatever the live tree holds: the step0-3 map above, no return
    travel_links from Hearthbloom to Verdant / Buried Maw / Frostbound, Frostbound sailing in by sea_ship."""

    def link_to_hb(cid: str, mode: str) -> dict:
        doc = load(STUDIO / "continents" / f"{cid}.json")
        doc["travel_links"] = [
            link
            for link in doc.get("travel_links") or []
            if link.get("target_continent_id") != HB
        ] + [{"target_continent_id": HB, "travel_mode": mode}]
        return doc

    hb = load(STUDIO / "continents" / f"{HB}.json")
    hb["travel_links"] = [
        link
        for link in hb.get("travel_links") or []
        if link.get("target_continent_id") not in (VERDANT, MAW, FROST)
    ]
    index = load(STUDIO / "maps" / "index.json")
    index["files"].pop(f"content/studio/maps/step0-3/{HB}-step0-3.json", None)
    return {
        f"maps/step0-3/{HB}-step0-3.json": broken_hearthbloom_step03(),
        f"maps/step4/{HB}-step4.json": None,
        "maps/index.json": index,
        f"continents/{HB}.json": hb,
        f"continents/{VERDANT}.json": link_to_hb(VERDANT, "ferry_river"),
        f"continents/{MAW}.json": link_to_hb(MAW, "chasm_descent"),
        f"continents/{FROST}.json": link_to_hb(FROST, "sea_ship"),
    }


def seeded_ledger(values: dict[str, float | int]) -> dict:
    """The live ledger header with one synthetic row per non-zero measured metric, capped at its measured value."""
    led = load(LEDGER)
    led["waivers"] = []
    for key, value in sorted(values.items()):
        if value == 0:
            continue
        region, gate, metric = key.split(":")
        led["waivers"].append(
            {
                "row_key": key,
                "region_id": region,
                "gate_id": gate,
                "metric_key": metric,
                "max_baseline_value": value,
                "defect_summary": f"synthetic broken-Hearthbloom fixture row for {key}",
                "target_phase": "phase2",
                "owner": "Gina",
            }
        )
    return led


def broken_hearthbloom_studio(tmp_path: Path, ledger=None) -> Path:
    """Broken Hearthbloom + Frostbound sea_ship, waived by a seeded ledger (`ledger` mutates it)."""
    files = broken_hearthbloom_files()
    measured = wtg.run_gates(
        studio_with(tmp_path / "measure", files=files), no_waivers=True
    )
    files[f"maps/{LEDGER.name}"] = seeded_ledger(measured["values"])
    return studio_with(tmp_path, ledger=ledger, files=files)


def studio_with_ledger(tmp_path: Path, mutate) -> Path:
    return broken_hearthbloom_studio(tmp_path, ledger=mutate)


@pytest.fixture(scope="module")
def broken(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return broken_hearthbloom_studio(tmp_path_factory.mktemp("broken"))


@pytest.fixture(scope="module")
def raw(broken: Path) -> dict:
    return wtg.run_gates(broken, no_waivers=True)


@pytest.fixture(scope="module")
def waived() -> dict:
    return wtg.run_gates()


def row(ledger: dict, key: str) -> dict:
    return next(r for r in ledger["waivers"] if r["row_key"] == key)


# ------------------------------------------------------------- live baseline
def test_ledger_rows_match_measured_values_exactly(waived: dict) -> None:
    rows = json.loads(LEDGER.read_text(encoding="utf-8"))["waivers"]
    assert 0 <= len(rows) <= 45
    for r in rows:
        assert waived["values"][r["row_key"]] == r["max_baseline_value"], r["row_key"]
    unwaived = {k for k, v in waived["values"].items() if v != 0} - {
        r["row_key"] for r in rows
    }
    assert unwaived == set()


def test_release_passes_strictly_through_per_row_waivers(waived: dict) -> None:
    assert waived["ok"], [wtg.format_violation(v) for v in waived["violations"]]


def test_broken_hearthbloom_passes_only_through_its_seeded_waivers(
    broken: Path,
) -> None:
    report = wtg.run_gates(broken)
    assert report["ok"], [wtg.format_violation(v) for v in report["violations"]]
    rows = load(broken / "maps" / LEDGER.name)["waivers"]
    assert {r["row_key"] for r in rows} >= {
        f"{HB}:WORLD-01:false_sea_edge_pct",
        f"{HB}:WORLD-01:forbidden_islands_count",
        f"{HB}:WORLD-02:parent_mask_iou_deficit",
        f"{HB}:WORLD-03:missing_bidirectional_links_count",
        f"{HB}:WORLD-04:watershed_drainage_errors",
        f"{HB}:WORLD-05:lineage_sha256_missing",
        f"{FROST}:WORLD-03:invalid_travel_mode_count",
    }
    assert report["values"][f"{HB}:WORLD-01:false_sea_edge_pct"] == 40.0
    assert report["values"][f"{HB}:WORLD-01:forbidden_islands_count"] == 4


def test_broken_hearthbloom_fails_world_01_to_05_without_waivers(raw: dict) -> None:
    assert not raw["ok"]
    hb = {(v["gate_id"], v["code"]) for v in raw["violations"] if v["region_id"] == HB}
    assert {
        ("WORLD-01", "false_sea_edge_pct"),
        ("WORLD-01", "forbidden_islands_count"),
        ("WORLD-02", "parent_mask_iou_deficit"),
        ("WORLD-03", "missing_bidirectional_links_count"),
        ("WORLD-04", "watershed_drainage_errors"),
        ("WORLD-05", "lineage_sha256_missing"),
    } <= hb
    msgs = " ".join(v["message"] for v in raw["violations"] if v["region_id"] == HB)
    assert (
        "continent-04-verdant" in msgs and "continent-11-buried-maw-underearth" in msgs
    )
    assert "glaze-delta-mid->S" in msgs
    frost = [
        v
        for v in raw["violations"]
        if v["region_id"] == FROST and v["code"] == "invalid_travel_mode_count"
    ]
    assert frost and "sea_ship to continent-01-hearthbloom-basin" in frost[0]["message"]


def test_hearthbloom_inbound_sea_ship_and_one_dimensional_strip_are_world_03_failures(
    broken: Path,
) -> None:
    world = wtg.World(broken)
    inbound = wtg.inbound_link_violations(world, HB)
    assert any("sea_ship from continent-05-frostbound" in v["message"] for v in inbound)
    seams = wtg.check_layout_bearings(world, wtg.strip_layout(THREE))
    assert [(v["code"], v["region_id"]) for v in seams] == [("SEAM_BEARING", HB)]
    assert (
        "continent-04-verdant W" in seams[0]["message"]
        and "says SW" in seams[0]["message"]
    )
    live = wtg.World()
    assert not [
        v
        for v in wtg.check_layout_bearings(live, qa.bbox_layout(live, THREE))
        if v["code"] == "SEAM_BEARING"
    ]


def test_cli_exit_codes(broken: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert wtg.main([]) == 0
    assert wtg.main(["--studio-dir", str(broken)]) == 0
    assert wtg.main(["--studio-dir", str(broken), "--no-waivers", "--region", HB]) == 1
    assert "parent_mask_iou_deficit" in capsys.readouterr().err


# ------------------------------------------------------------- WORLD-01 delta islands (synthetic)
def test_landlocked_region_rejects_islands_and_delta_islands() -> None:
    square = [[0, 0], [12, 0], [12, 10], [0, 10], [0, 0]]
    doc = {
        "frame_km": {"width_km": 12.0, "height_km": 10.0},
        "landmass_km": square,
        "islands_km": [],
        "delta_islands_km": [[[5.8, 9.6], [6.2, 9.6], [6.0, 9.9]]],
        "hydrology": [],
    }
    s = wtg.Step03(doc)
    landlocked = dict.fromkeys(wtg.DIRS, "land")
    assert wtg.forbidden_island_count(s.deltas, s, landlocked) == 1
    assert wtg.forbidden_island_count(s.deltas, s, dict(landlocked, S="ocean")) == 0
    assert wtg.false_sea_edge_pct(s, landlocked) == 0


def test_dir_bin_matches_metric_definition() -> None:
    assert [
        wtg.dir_bin(x, y, 12, 10)
        for x, y in [(12, 5), (6, 0), (0, 5), (6, 10), (11, 9.9)]
    ] == ["E", "N", "W", "S", "SE"]


# ------------------------------------------------------------- waiver anti-gaming
def test_valid_per_row_waivers_pass(tmp_path: Path) -> None:
    assert wtg.run_gates(studio_with(tmp_path))["ok"]


@pytest.mark.parametrize(
    "name, mutate, expect",
    [
        (
            "wildcard",
            lambda led: row(led, f"{HB}:WORLD-01:false_sea_edge_pct").update(
                region_id="*", row_key="*:WORLD-01:false_sea_edge_pct"
            ),
            "WAIVER_INVALID",
        ),
        (
            "unknown_region",
            lambda led: row(led, f"{HB}:WORLD-01:false_sea_edge_pct").update(
                region_id="continent-99-nowhere",
                row_key="continent-99-nowhere:WORLD-01:false_sea_edge_pct",
            ),
            "WAIVER_INVALID",
        ),
        (
            "wrong_gate",
            lambda led: row(led, f"{HB}:WORLD-01:false_sea_edge_pct").update(
                gate_id="WORLD-02", row_key=f"{HB}:WORLD-02:false_sea_edge_pct"
            ),
            "WAIVER_INVALID",
        ),
        (
            "duplicate",
            lambda led: led["waivers"].append(
                dict(
                    row(led, f"{HB}:WORLD-05:lineage_sha256_missing"),
                    defect_summary="same row again, reworded to dodge uniqueItems",
                )
            ),
            "WAIVER_INVALID",
        ),
        (
            "regression",
            lambda led: row(led, f"{HB}:WORLD-01:false_sea_edge_pct").update(
                max_baseline_value=39.9999
            ),
            "WAIVER_REGRESSION",
        ),
        (
            "new_row",
            lambda led: led["waivers"].append(
                {
                    "row_key": "continent-07-stormtide:WORLD-01:false_sea_edge_pct",
                    "region_id": "continent-07-stormtide",
                    "gate_id": "WORLD-01",
                    "metric_key": "false_sea_edge_pct",
                    "max_baseline_value": 5.0,
                    "defect_summary": "stormtide has no false sea at all",
                    "target_phase": "phase2",
                    "owner": "Gina",
                }
            ),
            "WAIVER_INVALID",
        ),
        (
            "inflated_cap",
            lambda led: row(led, f"{HB}:WORLD-01:false_sea_edge_pct").update(
                max_baseline_value=1e9
            ),
            "WAIVER_INVALID",
        ),
        (
            "removed_row",
            lambda led: led["waivers"].remove(
                row(led, f"{HB}:WORLD-04:watershed_drainage_errors")
            ),
            "watershed_drainage_errors",
        ),
        (
            "formula_edit",
            lambda led: led["metric_definitions"]["false_sea_edge_pct"].update(
                formula=led["metric_definitions"]["false_sea_edge_pct"]["formula"]
                + " (relaxed)"
            ),
            "METRIC_DEFINITIONS",
        ),
        (
            "float_count_cap",
            lambda led: row(led, f"{HB}:WORLD-05:lineage_sha256_missing").update(
                max_baseline_value=5.0
            ),
            "SCHEMA",
        ),
        (
            "bool_cap",
            lambda led: row(led, f"{HB}:WORLD-05:lineage_sha256_missing").update(
                max_baseline_value=True
            ),
            "SCHEMA",
        ),
        (
            "baseline_sha",
            lambda led: led["baseline_inputs"].update(world_topology_sha256="0" * 64),
            "SHA256_MISMATCH",
        ),
    ],
)
def test_waiver_ledger_gaming_fails(
    tmp_path: Path, name: str, mutate, expect: str
) -> None:
    report = wtg.run_gates(studio_with_ledger(tmp_path, mutate))
    assert not report["ok"], name
    assert expect in codes(report), (
        name,
        [wtg.format_violation(v) for v in report["violations"]],
    )


def test_duplicate_json_keys_are_rejected(tmp_path: Path) -> None:
    p = tmp_path / "dupe.json"
    p.write_text('{"verifier": "audy", "verifier": "self"}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON keys"):
        wtg._load_json_strict(p)


# ------------------------------------------------------------- strict schema validator
def test_schema_validator_is_strict(broken: Path) -> None:
    schema = json.loads(
        (STUDIO / "schemas" / "world-gate-waivers.schema.json").read_text(
            encoding="utf-8"
        )
    )
    assert wtg.validate_schema(load(LEDGER), schema) == []
    good = load(broken / "maps" / LEDGER.name)
    assert wtg.validate_schema(good, schema) == []
    bad = copy.deepcopy(good)
    bad["extra"] = 1
    bad["waivers"][0]["owner"] = "Bob"
    bad["waivers"][1]["max_baseline_value"] = "4"
    del bad["baseline_inputs"]["surface_mask_sha256"]
    errs = " | ".join(wtg.validate_schema(bad, schema))
    assert (
        "unexpected property 'extra'" in errs
        and "'Bob'" in errs
        and "expected type number" in errs
        and "surface_mask_sha256" in errs
    )
    with pytest.raises(ValueError, match="unsupported schema keyword"):
        wtg.validate_schema({}, {"patternProperties": {}})
    topo_schema = json.loads(
        (STUDIO / "schemas" / "world-topology.schema.json").read_text(encoding="utf-8")
    )
    topo = json.loads((STUDIO / "world-topology.json").read_text(encoding="utf-8"))
    assert wtg.validate_schema(topo, topo_schema) == []
    hb = next(r for r in topo["regions"] if r["id"] == HB)
    hb["sea_edges"] = ["S"]
    assert any("more than 0 items" in e for e in wtg.validate_schema(topo, topo_schema))


# ------------------------------------------------------------- blind falsifier (step5_qa_gate)
def good_falsifier() -> dict:
    return {
        "verifier": "independent-falsifier",
        "edge_parity_verified": True,
        "invented_ocean_detected": False,
        "drainage_target_verified": True,
        "world_crop_iou": 0.91,
        "verdict": "PASS",
        "defects": [],
        "checked_references": [
            {"path": p, "sha256": sha(ROOT / p)} for p in (SURFACE, MASK, TOPO)
        ],
    }


def test_good_falsifier_shape_passes() -> None:
    data = good_falsifier()
    required = {p: sha(ROOT / p) for p in (SURFACE, MASK, TOPO)}
    assert qa.check_blind_falsifier(data, "f.json") == []
    assert qa.check_bound_references(data, required, "f.json") == []


@pytest.mark.parametrize(
    "mutate, expect",
    [
        (
            lambda d: d.update(edge_parity_verified="true"),
            "edge_parity_verified must be JSON true",
        ),
        (
            lambda d: d.update(drainage_target_verified=1),
            "drainage_target_verified must be JSON true",
        ),
        (
            lambda d: d.update(invented_ocean_detected=0),
            "invented_ocean_detected must be JSON false",
        ),
        (lambda d: d.update(verifier="self"), "not in independent allowlist"),
        (lambda d: d.update(verifier=""), "not in independent allowlist"),
        (lambda d: d.update(verifier=None), "not in independent allowlist"),
        (
            lambda d: d.update(verifier="step5_gpt_painterly_pipeline"),
            "not in independent allowlist",
        ),
        (lambda d: d.update(tool="self"), "tool 'self'"),
    ],
)
def test_falsifier_type_and_verifier_gaming_fails(mutate, expect: str) -> None:
    data = good_falsifier()
    mutate(data)
    assert any(expect in f for f in qa.check_blind_falsifier(data, "f.json"))


@pytest.mark.parametrize(
    "mutate, expect",
    [
        (lambda refs: refs.pop(0), f"missing SHA-256 reference for {SURFACE}"),
        (lambda refs: refs.pop(1), f"missing SHA-256 reference for {MASK}"),
        (lambda refs: refs[1].update(sha256=refs[0]["sha256"]), "reused"),
        (lambda refs: refs.append(dict(refs[0])), "duplicate reference path"),
        (
            lambda refs: refs.append({"path": "f.json", "sha256": "a" * 64}),
            "self-referential",
        ),
        (lambda refs: refs[2].update(sha256="b" * 64), "!= live"),
    ],
)
def test_falsifier_reference_gaming_fails(mutate, expect: str) -> None:
    data = good_falsifier()
    mutate(data["checked_references"])
    required = {p: sha(ROOT / p) for p in (SURFACE, MASK, TOPO)}
    assert any(
        expect in f
        for f in qa.check_bound_references(
            data, required, "f.json", self_path=Path("f.json")
        )
    )


def test_step0_1_gate_binds_panel_and_step03_hashes(
    broken: Path, tmp_path: Path
) -> None:
    data = good_falsifier()
    data["world_crop_iou"] = 0.95
    (tmp_path / f"step0_1_falsifier_{HB}.json").write_text(
        json.dumps(data), encoding="utf-8"
    )
    failures = qa.check_step0_1_gate(HB, tmp_path, studio_dir=broken)
    text = "\n".join(failures)
    assert "parent_mask_iou_deficit" in text and "false_sea_edge_pct" in text
    assert "sea_ship from continent-05-frostbound" in text
    assert f"content/studio/maps/step0-3/{HB}-step0-3.json" in text
    assert f"step0_1_compare_{HB}.png" in text
    assert "world_crop_iou 0.95 disagrees with the measured parent-mask IoU" in text


def test_compare_panel_is_deterministic(tmp_path: Path) -> None:
    world = wtg.World()
    wtg.check_integrity(world)
    a = qa.render_step0_1_compare_panel(world, HB)
    assert a == qa.render_step0_1_compare_panel(world, HB)
    assert a[:8] == b"\x89PNG\r\n\x1a\n"


def test_tmp_qa_dir_is_rejected_and_not_the_default() -> None:
    assert not str(qa.DEFAULT_QA_DIR.resolve()).startswith(("/tmp", "/private/tmp"))
    assert qa.qa_dir_failures(Path("/tmp")) and qa.qa_dir_failures(
        Path("/tmp/verdicts")
    )
    assert any("/tmp" in f for f in qa.check_step0_1_gate(HB, Path("/tmp")))
    assert qa.main(["--qa-dir", "/tmp"]) == 1


def test_step5_gate_needs_world_bound_falsifier_and_sha_not_mtime(
    tmp_path: Path,
) -> None:
    stamp = {
        "verdict": "PASS",
        "verifier": "audy",
        "checked_references": [{"path": TOPO, "sha256": sha(ROOT / TOPO)}],
    }
    (tmp_path / "aios_falsifier_step5.json").write_text(
        json.dumps(stamp), encoding="utf-8"
    )
    (tmp_path / f"vision_qa_step5_{HB}.json").write_text(
        json.dumps({"overall_score": 9.5, "defects": []}), encoding="utf-8"
    )
    step5 = tmp_path / "step5"
    _mirror(STUDIO / "maps" / "step5", step5, {f"{VERDANT}-underlay.png"})
    from PIL import Image

    Image.new("RGB", (1200, 1000)).save(step5 / f"{VERDANT}-underlay.png")
    text = "\n".join(qa.check_step5_gate(step5, tmp_path))
    assert (
        f"missing SHA-256 reference for {SURFACE}" in text
        and f"missing SHA-256 reference for {MASK}" in text
    )
    assert "edge_parity_verified must be JSON true" in text
    assert f"vision_qa_step5_{HB}.json: checked_references must be a list" in text
    assert "SEAM_BEARING" not in text
    assert "Underlay size (1200, 1000) != (1344, 1620)" in text


# ------------------------------------------------------------- entry-point locks
class Spy:
    def __init__(self) -> None:
        self.call_count = 0

    def __call__(self, *a, **k):
        self.call_count += 1
        raise AssertionError("paid / render call reached past the Step 0-1 lock")


def test_painterly_lock_blocks_gpt_call(
    broken: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run_gates = wtg.run_gates
    monkeypatch.setattr(qa.wtg, "run_gates", lambda *a, **k: run_gates(broken, **k))
    spy = Spy()
    monkeypatch.setattr(s5g, "call_gpt_image_edit", spy)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    with pytest.raises(qa.Step01GateError):
        s5g.generate_underlay_for_continent(HB, tmp_path, "sk-test-not-real", {}, {})
    assert s5g.main(["--continents", HB, "--out-dir", str(tmp_path)]) == 1
    assert spy.call_count == 0
    assert list(tmp_path.iterdir()) == []


def test_renderer_lock_blocks_rendering(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    empty_qa = tmp_path_factory.mktemp("empty-qa")
    gate = qa.require_step0_1_gate_pass
    monkeypatch.setattr(s5r, "require_step0_1_gate_pass", lambda *a, **k: gate(*a, **{**k, "qa_dir": empty_qa}))
    spy = Spy()
    monkeypatch.setattr(s5r, "build_stitched_terrain", spy)
    monkeypatch.setattr(s5r, "_stitch_painted_underlays", spy)
    with pytest.raises(qa.Step01GateError, match="missing blind falsifier"):
        s5r.render_step5_three_continents(ROOT / "content/studio/maps/step4", tmp_path)
    assert s5r.main(["--out-dir", str(tmp_path)]) == 1
    assert spy.call_count == 0
    assert list(tmp_path.iterdir()) == []


def test_renderer_lock_blocks_rendering_on_broken_input(
    broken: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run_gates = wtg.run_gates
    monkeypatch.setattr(qa.wtg, "run_gates", lambda *a, **k: run_gates(broken, **k))
    spy = Spy()
    monkeypatch.setattr(s5r, "build_stitched_terrain", spy)
    monkeypatch.setattr(s5r, "_stitch_painted_underlays", spy)
    with pytest.raises(qa.Step01GateError, match="sea_ship from continent-05-frostbound"):
        s5r.render_step5_three_continents(ROOT / "content/studio/maps/step4", tmp_path)
    assert s5r.main(["--out-dir", str(tmp_path)]) == 1
    assert spy.call_count == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("module", [s5g, s5r])
@pytest.mark.parametrize("flag", ["--skip-gate", "--force", "--no-gate"])
def test_no_bypass_flags(module, flag: str) -> None:
    with pytest.raises(SystemExit) as exc:
        module.main([flag])
    assert exc.value.code == 2


def test_no_env_bypass_in_locked_sources() -> None:
    for name in (
        "step5_gpt_painterly_pipeline.py",
        "step5_map_art_renderer.py",
        "step5_qa_gate.py",
        "world_topology_gates.py",
    ):
        src = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert (
            "ATLAS_SKIP" not in src
            and "skip_gate" not in src
            and "skip-gate" not in src
        ), name


# ------------------------------------------------------------- determinism
def test_studio_index_and_gate_json_are_byte_deterministic() -> None:
    first, errs = cwm.build_studio_maps_index()
    second, _ = cwm.build_studio_maps_index()
    assert errs == []
    assert (
        cwm._index_text(first)
        == cwm._index_text(second)
        == (STUDIO / "maps" / "index.json").read_text(encoding="utf-8")
    )


def test_gate_json_report_is_byte_deterministic(
    broken: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for studio_args in ([], ["--studio-dir", str(broken)]):
        runs = []
        for _ in range(2):
            wtg.main([*studio_args, "--json", "--no-waivers"])
            runs.append(capsys.readouterr().out)
        assert runs[0] == runs[1]
    assert json.loads(runs[0])["ok"] is False


# ------------------------------------------------------------- review round (F-326)
def test_stale_waiver_fails_when_metric_burns_down_to_zero(broken: Path) -> None:
    world = wtg.World(broken)
    wtg.check_integrity(world)
    values, notes = wtg.measure(world)
    values[(HB, "false_sea_edge_pct")] = 0
    out = wtg.apply_waivers(world, values, notes, no_waivers=False)
    assert [(v["code"], v["region_id"]) for v in out] == [("STALE_WAIVER", HB)]


def test_topology_edit_breaks_the_frozen_pin(tmp_path: Path) -> None:
    def to_ocean(topo: dict) -> None:
        r = next(r for r in topo["regions"] if r["id"] == FROST)
        r["edge_types"]["S"] = "ocean"

    report = wtg.run_gates(studio_with(tmp_path, topology=to_ocean), no_waivers=True)
    assert {"SHA256_MISMATCH", "SEA_EDGES"} <= codes(report)


def test_missing_step03_map_fails(tmp_path: Path) -> None:
    report = wtg.run_gates(studio_with(tmp_path, drop_step03="continent-07-stormtide"))
    assert ("STEP03_MISSING", "continent-07-stormtide") in {
        (v["code"], v["region_id"]) for v in report["violations"]
    }


def test_malformed_topology_fails_cleanly(tmp_path: Path) -> None:
    report = wtg.run_gates(
        studio_with(tmp_path, topology=lambda t: t.pop("watersheds"))
    )
    assert not report["ok"] and "SCHEMA" in codes(report)


def test_falsifier_verdict_and_p1_defects_block() -> None:
    for mutate, expect in [
        (lambda d: d.update(verdict="FAIL"), "verdict must be the string PASS"),
        (lambda d: d.pop("verdict"), "verdict must be the string PASS"),
        (
            lambda d: d.update(defects=[{"severity": "P1", "issue": "fake ocean"}]),
            "open P1",
        ),
        (lambda d: d.update(defects="none"), "defects must be a list"),
    ]:
        data = good_falsifier()
        mutate(data)
        assert any(expect in f for f in qa.check_blind_falsifier(data, "f.json")), (
            expect
        )


def test_nan_and_infinity_are_rejected(tmp_path: Path) -> None:
    p = tmp_path / "nan.json"
    for literal in ("NaN", "Infinity", "-Infinity"):
        p.write_text(f'{{"world_crop_iou": {literal}}}', encoding="utf-8")
        with pytest.raises(ValueError, match="non-finite"):
            wtg._load_json_strict(p)


def test_tmp_ban_is_case_insensitive_and_covers_var_tmp() -> None:
    for d in ("/private/TMP/x", "/TMP", "/var/tmp/x", "/private/var/tmp"):
        assert qa.qa_dir_failures(Path(d)), d


def test_schema_pattern_const_and_unique_are_type_strict() -> None:
    assert wtg.validate_schema(
        "a" * 64 + "\n", {"type": "string", "pattern": "^[a]{64}$"}
    )
    assert wtg.validate_schema({"a": 1}, {"const": {"a": True}})
    assert wtg.validate_schema([1, 1.0], {"uniqueItems": True}) == []
    assert wtg.validate_schema([True, 1], {"uniqueItems": True}) == []
    assert wtg.validate_schema([2.0], {"items": {"enum": [2, 3]}})


def test_region_filter_keeps_load_crashes(tmp_path: Path) -> None:
    studio = studio_with(tmp_path)
    step03 = studio / "maps" / "step0-3"
    target = step03 / "continent-02-clockwork-steppe-step0-3.json"
    doc = json.loads(target.read_text(encoding="utf-8"))
    del doc["frame_km"]
    target.unlink()
    target.write_text(json.dumps(doc), encoding="utf-8")
    assert wtg.main(["--studio-dir", str(studio), "--region", HB]) == 1


def test_step0_1_gate_keeps_watershed_violations_of_other_regions(
    tmp_path: Path,
) -> None:
    report = wtg.run_gates(no_waivers=True)
    report["violations"].append(
        wtg._v("WORLD-04", FROST, "WATERSHED_DAG", "synthetic cycle")
    )
    assert any(
        "synthetic cycle" in f
        for f in qa.check_step0_1_gate(HB, tmp_path, report=report)
    )


def test_malformed_step5_defects_block_without_traceback() -> None:
    assert qa._p1_defects({"defects": ["P1"]}) and qa._p1_defects({"defects": "x"})
    assert qa._p1_defects({"defects": [{"severity": "P2"}]}) == []


# ------------------------------------------------------------- F-340 dynamic frame, freshness, banner
def _hb_step03_dir(tmp_path: Path, w: float = 15.36, h: float = 12.285) -> Path:
    d = tmp_path / "step0-3"
    d.mkdir(exist_ok=True)
    (d / f"{HB}-step0-3.json").write_text(
        json.dumps({"frame_km": {"width_km": w, "height_km": h, "px_per_km": 100}}), encoding="utf-8"
    )
    return d


def test_frame_px_scales_km_at_100_px_per_km() -> None:
    assert qa.frame_px({"width_km": 15.36, "height_km": 12.285}, 100) == (1536, 1229)
    assert qa.frame_px({"width_km": 15.36, "height_km": 12.285, "px_per_km": 100}, 250) == (1536, 1229)


def test_frame_px_keeps_plates_pixel_identical_at_250_px_per_km() -> None:
    assert qa.frame_px({"width_km": 6.144, "height_km": 4.914, "px_per_km": 250}) == (1536, 1229)
    assert qa.frame_px({"width_km": 3.072, "height_km": 4.158}, 250) == (768, 1040)
    assert qa.km_to_px(5.376, 250) == 1344 and qa.km_to_px(6.48, 250) == 1620


def test_resolve_px_per_km_reads_frame_then_topology_then_100(tmp_path: Path) -> None:
    assert wtg.resolve_px_per_km({"width_km": 1.0, "px_per_km": 250}) == 250
    assert wtg.resolve_px_per_km({"regions": []}) == 100
    assert wtg.resolve_px_per_km(tmp_path) == 100
    (tmp_path / "world-topology.json").write_text(json.dumps({"px_per_km": 250}), encoding="utf-8")
    assert wtg.resolve_px_per_km(tmp_path) == 250


def test_allowed_topology_pins_are_the_live_and_reviewed_rescaled_l0() -> None:
    assert wtg.ALLOWED_TOPOLOGY_SHA256S == {wtg.TOPOLOGY_SHA256, wtg.TOPOLOGY_SHA256_RESCALED_250, wtg.TOPOLOGY_SHA256_W6_RESCALED_250}


def _topology_pin_failures(tmp_path: Path, tamper) -> list[str]:
    from test_l0_derived_map_pipeline import rescale_topology

    schema = load(STUDIO / "schemas" / "world-topology.schema.json")
    schema["properties"]["px_per_km"] = {"type": "integer"}
    topo = load(STUDIO / "world-topology.json")
    if wtg.resolve_px_per_km(STUDIO) == wtg.DEFAULT_PX_PER_KM:
        topo = rescale_topology(topo)
    tamper(topo)
    studio = studio_with(tmp_path, files={"schemas/world-topology.schema.json": schema, "world-topology.json": topo})
    (studio / "world-topology.json").write_text(json.dumps(topo, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report = wtg.run_gates(studio, no_waivers=True)
    return [v["message"] for v in report["violations"] if v["code"] == "SHA256_MISMATCH" and v["message"].startswith("world-topology.json sha256")]


def test_reviewed_rescaled_topology_passes_the_pin(tmp_path: Path) -> None:
    assert _topology_pin_failures(tmp_path, lambda topo: None) == []


def test_tampered_rescaled_topology_breaks_the_pin(tmp_path: Path) -> None:
    def nudge(topo: dict) -> None:
        topo["border_portals"][0]["world_xy_km"][0] += 0.0001

    assert len(_topology_pin_failures(tmp_path, nudge)) == 1


def _move_viaduct_to_w6(topo: dict, dx: float = 0.0) -> None:
    (portal,) = [p for p in topo["border_portals"] if p["id"] == "kettle-whistle-viaduct"]
    portal["world_xy_km"] = [11.52 + dx, 5.498]


def test_wave6_viaduct_topology_passes_the_pin(tmp_path: Path) -> None:
    assert _topology_pin_failures(tmp_path, _move_viaduct_to_w6) == []


def test_nudged_wave6_viaduct_topology_breaks_the_pin(tmp_path: Path) -> None:
    assert len(_topology_pin_failures(tmp_path, lambda topo: _move_viaduct_to_w6(topo, 0.0001))) == 1


def test_blueprint_preflight_uses_the_step03_frame(tmp_path: Path) -> None:
    from PIL import Image

    s03 = _hb_step03_dir(tmp_path)
    s5 = tmp_path / "step5"
    s5.mkdir()
    bp = s5 / f"{HB}-layout-blueprint.png"
    Image.new("RGB", (1536, 1229)).save(bp)
    assert qa.check_blueprints_preflight(s03, s5, [HB]) == []
    Image.new("RGB", (1200, 1000)).save(bp)
    assert "(1200, 1000) != (1536, 1229)" in "\n".join(
        qa.check_blueprints_preflight(s03, s5, [HB])
    )
    assert any("Missing Step 0-3 doc" in f for f in qa.check_blueprints_preflight(s03, s5, [VERDANT]))


def _copy_live(tmp_path: Path) -> tuple[Path, Path, Path]:
    s03, s4, s5 = tmp_path / "s03", tmp_path / "s4", tmp_path / "s5"
    for d in (s03, s4, s5):
        d.mkdir()
    (s03 / f"{HB}-step0-3.json").write_bytes(
        (STUDIO / f"maps/step0-3/{HB}-step0-3.json").read_bytes()
    )
    (s4 / f"{HB}-step4.json").write_bytes(
        (STUDIO / f"maps/step4/{HB}-step4.json").read_bytes()
    )
    return s03, s4, s5


def test_step5_freshness_flags_live_manifest_and_passes_matching_lineage(
    tmp_path: Path,
) -> None:
    s03, s4, s5 = _copy_live(tmp_path)
    live_manifest = STUDIO / "maps/step5/three-continents-step5-manifest.json"
    (s5 / "three-continents-step5-manifest.json").write_bytes(live_manifest.read_bytes())
    stale = qa.check_step5_freshness(s5, s03, s4)
    assert stale and {f["code"] for f in stale} == {"STEP5_STALE"}
    assert {f["continent_id"] for f in stale} == set(
        json.loads(live_manifest.read_text())["continents"]
    )
    assert all(f["manifest"] == "three-continents-step5-manifest.json" and f["reason"] for f in stale)

    world = wtg.World()
    good = {
        "continents": [HB],
        "step0_3_sha256": {HB: sha(s03 / f"{HB}-step0-3.json")},
        "step4_sha256": {HB: sha(s4 / f"{HB}-step4.json")},
        "world_overview_sha256": world.sha(world.surface_overview()),
        "topology_sha256": world.sha(world.topology_path),
    }
    mpath = s5 / "three-continents-step5-manifest.json"
    mpath.write_text(json.dumps(good), encoding="utf-8")
    assert qa.check_step5_freshness(s5, s03, s4) == []
    (s5 / f"{HB}-underlay.png").write_bytes(b"painted-a")
    good["underlay_sha256"] = {HB: hashlib.sha256(b"painted-a").hexdigest()}
    mpath.write_text(json.dumps(good), encoding="utf-8")
    assert qa.check_step5_freshness(s5, s03, s4) == []
    (s5 / f"{HB}-underlay.png").write_bytes(b"repainted-b")
    assert [f["reason"] for f in qa.check_step5_freshness(s5, s03, s4)] == [f"underlay_sha256 for {HB} does not match {HB}-underlay.png on disk"]
    del good["underlay_sha256"]
    good["step4_sha256"][HB] = "0" * 64
    mpath.write_text(json.dumps(good), encoding="utf-8")
    assert [f["continent_id"] for f in qa.check_step5_freshness(s5, s03, s4)] == [HB]


def test_single_continent_render_refuses_the_indexed_content_dir() -> None:
    assert s5r.main(["--continent", HB]) == 2


def test_step5_freshness_cli_strict_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    s03, s4, s5 = _copy_live(tmp_path)
    (s5 / "x-manifest.json").write_text(json.dumps({"continents": [HB]}), encoding="utf-8")
    args = ["--check-step5-freshness", "--step5-dir", str(s5), "--step0-3-dir", str(s03), "--step4-dir", str(s4)]
    assert qa.main(args) == 0
    assert f"STEP5_STALE {HB} x-manifest.json" in capsys.readouterr().out
    assert qa.main([*args, "--strict"]) == 1
    (s5 / "x-manifest.json").unlink()
    assert qa.main([*args, "--strict"]) == 0
    assert "nothing stale" in capsys.readouterr().out


def test_compare_panel_has_header_banner() -> None:
    from io import BytesIO

    from PIL import Image

    world = wtg.World()
    wtg.check_integrity(world)
    with Image.open(BytesIO(qa.render_step0_1_compare_panel(world, HB))) as im:
        sheet = im.convert("RGB")
    assert sheet.size == (qa.PANEL_W * 3, qa.PANEL_H + qa.BANNER_H)
    for i in range(3):
        band = sheet.crop((i * qa.PANEL_W, 0, (i + 1) * qa.PANEL_W, qa.BANNER_H))
        assert len(set(band.getdata())) > 1


def test_bbox_layout_flags_a_region_moved_to_the_wrong_side() -> None:
    world = wtg.World()
    world.regions = copy.deepcopy(world.regions)
    vx0, vy0, vx1, vy1 = world.regions[VERDANT]["world_bbox_km"]
    w, h = vx1 - vx0, vy1 - vy0
    world.regions[HB]["world_bbox_km"] = [vx0 - 2 * w, vy0 + 2 * h, vx0 - w, vy0 + 3 * h]
    seams = wtg.check_layout_bearings(world, qa.bbox_layout(world, THREE))
    assert HB in {v["region_id"] for v in seams if v["code"] == "SEAM_BEARING"}


def test_step5_freshness_flags_unrecorded_continent_and_empty_continents(tmp_path: Path) -> None:
    s03, s4, s5 = _copy_live(tmp_path)
    world = wtg.World()
    lineage = {
        "step0_3_sha256": {},
        "step4_sha256": {},
        "world_overview_sha256": world.sha(world.surface_overview()),
        "topology_sha256": world.sha(world.topology_path),
    }
    mpath = s5 / "x-manifest.json"
    mpath.write_text(json.dumps({"continents": [HB], **lineage}), encoding="utf-8")
    stale = qa.check_step5_freshness(s5, s03, s4)
    assert [f["continent_id"] for f in stale] == [HB, HB]
    for empty in ({**lineage}, {"continents": [], **lineage}, []):
        mpath.write_text(json.dumps(empty), encoding="utf-8")
        assert [f["code"] for f in qa.check_step5_freshness(s5, s03, s4)] == ["STEP5_STALE"]


def test_step5_delivery_gate_blocks_on_stale_lineage(tmp_path: Path) -> None:
    s03, s4, s5 = _copy_live(tmp_path)
    (s5 / "three-continents-step5-manifest.json").write_text(
        json.dumps({"continents": [HB], "verification": {}}), encoding="utf-8"
    )
    qa_dir = tmp_path / "verdicts"
    qa_dir.mkdir()
    text = "\n".join(qa.check_step5_gate(s5, qa_dir, step0_3_dir=s03, step4_dir=s4))
    assert f"STEP5_STALE [{HB}]" in text


def test_step5_gate_derives_2d_seams_without_legacy_seam_underlays(tmp_path: Path) -> None:
    from PIL import Image

    world = wtg.World()
    pairs = qa.seam_pairs(world, THREE)
    assert [(p["a"], p["b"], p["box_px"]) for p in pairs] == [
        (VERDANT, HB, (1344, 513, 1344, 1229)),
        (HB, "continent-02-clockwork-steppe", (2880, 189, 2880, 1229)),
    ]
    s03 = _hb_step03_dir(tmp_path)
    (s03 / f"{VERDANT}-step0-3.json").write_text(
        json.dumps({"frame_km": {"width_km": 13.44, "height_km": 16.2}}), encoding="utf-8"
    )
    s5 = tmp_path / "s5"
    s5.mkdir()
    (s5 / "three-continents-step5-manifest.json").write_text(
        json.dumps({"continents": [VERDANT, HB], "underlay_mode": "gpt-painted-underlay", "verification": {}}),
        encoding="utf-8",
    )
    for cid, size in ((VERDANT, (1344, 1620)), (HB, (1536, 1229))):
        Image.new("RGB", size, (1, 2, 3) if cid == HB else (4, 5, 6)).save(s5 / f"{cid}-underlay.png")
    qa_dir = tmp_path / "verdicts"
    qa_dir.mkdir()
    text = "\n".join(qa.check_step5_gate(s5, qa_dir, step0_3_dir=s03, step4_dir=tmp_path))
    assert "seam-underlay" not in text and "seam x=" not in text
    assert f"[seam {VERDANT}--{HB} px=(1344, 513, 1344, 1229)] Missing 1:1 cross-continent seam crop" in text
    seam_crop = qa_dir / f"vision_qa_step5_crop_seam_{VERDANT}--{HB}_a.json"
    seam_crop.write_text(json.dumps({"overall_score": 9.0, "defects": [], "checked_references": []}), encoding="utf-8")
    text = "\n".join(qa.check_step5_gate(s5, qa_dir, step0_3_dir=s03, step4_dir=tmp_path))
    assert "Missing 1:1 cross-continent seam crop" not in text
    assert f"{seam_crop.name}: missing SHA-256 reference for three-continents-step5-canvas.png" in text


def test_fresh_step03_refuses_sha_mismatch_and_stale_regen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = {"frame_km": {"width_km": 1.0, "height_km": 1.0}}
    (tmp_path / f"{HB}-step0-3.json").write_text(
        s5g.s03.canonical_json(doc), encoding="utf-8"
    )
    good = {"step0_3_sha256": sha(tmp_path / f"{HB}-step0-3.json")}
    monkeypatch.setattr(s5g.s03, "generate_continent", lambda *a: (doc, [[0.0]], None, None))
    assert s5g.fresh_step0_3(HB, good, tmp_path, {}, {}) == (doc, [[0.0]])
    with pytest.raises(ValueError, match="regenerate Step 0-3/4"):
        s5g.fresh_step0_3(HB, {"step0_3_sha256": "0" * 64}, tmp_path, {}, {})
    with pytest.raises(ValueError, match="regenerate Step 0-3/4"):
        s5g.fresh_step0_3(HB, good, tmp_path / "missing", {}, {})
    monkeypatch.setattr(
        s5g.s03, "generate_continent", lambda *a: ({**doc, "extra": 1}, [[0.0]], None, None)
    )
    with pytest.raises(ValueError, match="stale against the current Step 0-3 generator"):
        s5g.fresh_step0_3(HB, good, tmp_path, {}, {})


def test_mlr_frame_restores_the_step03_frame() -> None:
    before = (s5g.s03.W_KM, s5g.s03.H_KM, s5g.mlr.CONT_W)
    with s5g._mlr_frame({"frame_km": {"width_km": 15.36, "height_km": 12.285, "px_per_km": 100}}):
        assert (s5g.s03.W_KM, s5g.mlr.CONT_W) == (15.36, 1536)
    assert (s5g.s03.W_KM, s5g.s03.H_KM, s5g.mlr.CONT_W) == before


def test_painterly_refuses_a_missing_step4_doc(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = {}
    monkeypatch.setattr(s5g, "require_step0_1_gate_pass", lambda *a, **k: seen.update(k))
    with pytest.raises(FileNotFoundError, match="Missing Step 4 input"):
        s5g.generate_underlay_for_continent(HB, tmp_path, "", {}, {}, dry_run=True, step4_dir=tmp_path, layout_order=THREE)
    assert seen == {"layout_order": THREE}
    assert list(tmp_path.iterdir()) == []


def test_scene_first_zone_spawns_bind_bestiary_mobs(tmp_path: Path) -> None:
    (tmp_path / "zone.json").write_text(json.dumps({"visualScene": "res://z.tscn", "heightmap": "z.bin",
                                                    "spawnAreas": [{"mobType": "mob-a"}, {"mobType": "mob-ghost"}]}))
    (tmp_path / "plain.json").write_text(json.dumps({"spawnAreas": [{"mobType": "mob-b"}]}))
    (tmp_path / "list.json").write_text("[]")
    assert cwm.scene_zone_mobs({"mob-a", "mob-b"}, tmp_path) == {"mob-a"}
