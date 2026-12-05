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
SURFACE = "content/studio/maps/painted/world-godscar/surface.webp"
MASK = "content/studio/maps/world-godscar-surface-mask.png"
TOPO = "content/studio/world-topology.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def codes(report: dict, region: str | None = None) -> set[str]:
    return {
        v["code"]
        for v in report["violations"]
        if region is None or v["region_id"] == region
    }


@pytest.fixture(scope="module")
def raw() -> dict:
    return wtg.run_gates(no_waivers=True)


@pytest.fixture(scope="module")
def waived() -> dict:
    return wtg.run_gates()


def studio_with(
    tmp_path: Path, ledger=None, topology=None, drop_step03: str | None = None
) -> Path:
    """A studio dir that links every live file except the mutated ledger / topology / one dropped step0-3 map."""
    studio = tmp_path / "content" / "studio"
    (studio / "maps" / "step0-3").mkdir(parents=True)
    for entry in STUDIO.iterdir():
        if entry.name not in ("maps", "world-topology.json"):
            (studio / entry.name).symlink_to(entry)
    for entry in (STUDIO / "maps").iterdir():
        if entry.name not in (LEDGER.name, "step0-3"):
            (studio / "maps" / entry.name).symlink_to(entry)
    for entry in (STUDIO / "maps" / "step0-3").iterdir():
        if drop_step03 is None or not entry.name.startswith(drop_step03):
            (studio / "maps" / "step0-3" / entry.name).symlink_to(entry)
    for name, src, mutate in (
        (f"maps/{LEDGER.name}", LEDGER, ledger),
        ("world-topology.json", STUDIO / "world-topology.json", topology),
    ):
        if mutate is None:
            (studio / name).symlink_to(src)
            continue
        doc = json.loads(src.read_text(encoding="utf-8"))
        mutate(doc)
        (studio / name).write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return studio


def studio_with_ledger(tmp_path: Path, mutate) -> Path:
    return studio_with(tmp_path, ledger=mutate)


def row(ledger: dict, key: str) -> dict:
    return next(r for r in ledger["waivers"] if r["row_key"] == key)


# ------------------------------------------------------------- live baseline
def test_ledger_rows_match_measured_values_exactly(waived: dict) -> None:
    rows = json.loads(LEDGER.read_text(encoding="utf-8"))["waivers"]
    assert len(rows) == 45
    for r in rows:
        assert waived["values"][r["row_key"]] == r["max_baseline_value"], r["row_key"]
    unwaived = {k for k, v in waived["values"].items() if v != 0} - {
        r["row_key"] for r in rows
    }
    assert unwaived == set()


def test_release_passes_strictly_through_per_row_waivers(waived: dict) -> None:
    assert waived["ok"], [wtg.format_violation(v) for v in waived["violations"]]


def test_live_hearthbloom_fails_world_01_to_05_without_waivers(raw: dict) -> None:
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


def test_hearthbloom_inbound_sea_ship_and_one_dimensional_strip_are_world_03_failures() -> (
    None
):
    world = wtg.World()
    inbound = wtg.inbound_link_violations(world, HB)
    assert any("sea_ship from continent-05-frostbound" in v["message"] for v in inbound)
    seams = wtg.check_layout_bearings(world, wtg.strip_layout(s5r.ORDERED_THREE))
    assert [(v["code"], v["region_id"]) for v in seams] == [("SEAM_BEARING", HB)]
    assert (
        "continent-04-verdant W" in seams[0]["message"]
        and "says SW" in seams[0]["message"]
    )


def test_cli_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert wtg.main([]) == 0
    assert wtg.main(["--no-waivers", "--region", HB]) == 1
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
def test_schema_validator_is_strict() -> None:
    schema = json.loads(
        (STUDIO / "schemas" / "world-gate-waivers.schema.json").read_text(
            encoding="utf-8"
        )
    )
    good = json.loads(LEDGER.read_text(encoding="utf-8"))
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


def test_step0_1_gate_binds_panel_and_step03_hashes(tmp_path: Path) -> None:
    data = good_falsifier()
    data["world_crop_iou"] = 0.95
    (tmp_path / f"step0_1_falsifier_{HB}.json").write_text(
        json.dumps(data), encoding="utf-8"
    )
    failures = qa.check_step0_1_gate(HB, tmp_path)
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
    text = "\n".join(qa.check_step5_gate(ROOT / "content/studio/maps/step5", tmp_path))
    assert (
        f"missing SHA-256 reference for {SURFACE}" in text
        and f"missing SHA-256 reference for {MASK}" in text
    )
    assert "edge_parity_verified must be JSON true" in text
    assert f"vision_qa_step5_{HB}.json: checked_references must be a list" in text
    assert "SEAM_BEARING" in text


# ------------------------------------------------------------- entry-point locks
class Spy:
    def __init__(self) -> None:
        self.call_count = 0

    def __call__(self, *a, **k):
        self.call_count += 1
        raise AssertionError("paid / render call reached past the Step 0-1 lock")


def test_painterly_lock_blocks_gpt_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    spy = Spy()
    monkeypatch.setattr(s5g, "call_gpt_image_edit", spy)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    with pytest.raises(qa.Step01GateError):
        s5g.generate_underlay_for_continent(HB, tmp_path, "sk-test-not-real", {}, {})
    assert s5g.main(["--continents", HB, "--out-dir", str(tmp_path)]) == 1
    assert spy.call_count == 0
    assert list(tmp_path.iterdir()) == []


def test_renderer_lock_blocks_rendering(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    spy = Spy()
    monkeypatch.setattr(s5r, "build_stitched_terrain", spy)
    monkeypatch.setattr(s5r, "_stitch_painted_underlays", spy)
    with pytest.raises(qa.Step01GateError, match="SEAM_BEARING"):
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
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs = []
    for _ in range(2):
        wtg.main(["--json", "--no-waivers"])
        runs.append(capsys.readouterr().out)
    assert runs[0] == runs[1] and json.loads(runs[0])["ok"] is False


# ------------------------------------------------------------- review round (F-326)
def test_stale_waiver_fails_when_metric_burns_down_to_zero() -> None:
    world = wtg.World()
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
