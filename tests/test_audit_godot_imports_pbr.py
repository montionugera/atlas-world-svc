"""F-322 Wave A2: opt-in glTF pbrMetallicRoughness audit in audit_godot_imports.py."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import struct
import sys
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/godot-asset-integration/scripts/audit_godot_imports.py"
_spec = importlib.util.spec_from_file_location("audit_godot_imports", SCRIPT)
audit = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = audit
_spec.loader.exec_module(audit)


def mr_png(rough: list[float], metal: list[float]) -> bytes:
    assert len(rough) == len(metal)
    img = Image.new("RGB", (len(rough), 1))
    img.putdata([(255, round(r * 255), round(m * 255)) for r, m in zip(rough, metal)])
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def write_glb(path: Path, materials: list[dict]) -> Path:
    """materials: {name, png?, roughnessFactor?, metallicFactor?}; real embedded PNG per textured material."""
    gltf: dict = {"asset": {"version": "2.0"}, "materials": [], "textures": [], "images": [], "bufferViews": [],
                  "buffers": []}
    blob = b""
    for mat in materials:
        pbr: dict = {k: mat[k] for k in ("roughnessFactor", "metallicFactor") if k in mat}
        if "png" in mat:
            gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(mat["png"])})
            gltf["images"].append({"bufferView": len(gltf["bufferViews"]) - 1, "mimeType": "image/png"})
            gltf["textures"].append({"source": len(gltf["images"]) - 1})
            pbr["metallicRoughnessTexture"] = {"index": len(gltf["textures"]) - 1}
            blob += mat["png"] + b"\0" * (-len(mat["png"]) % 4)
        gltf["materials"].append({"name": mat["name"], "pbrMetallicRoughness": pbr})
    gltf["buffers"].append({"byteLength": len(blob)})
    js = json.dumps(gltf).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + blob
    path.write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)
    return path


# 100 texels each: exact means/percentiles by construction.
WET_PLASTIC = mr_png([0.08] * 30 + [0.18] * 70, [0.0] * 100)          # mean 0.15, p10 0.08
CRYSTAL = mr_png([0.25] * 100, [0.10] * 20 + [0.92] * 80)             # rough 0.25, metal p90 0.92
MATTE = mr_png([0.70] * 50 + [0.90] * 50, [0.0] * 90 + [0.02] * 10)   # rough mean 0.80, metal p90 0.0


def run(capsys, tmp_path: Path, *argv: str) -> tuple[int, dict]:
    assets = tmp_path / "assets"
    assets.mkdir(exist_ok=True)
    rc = audit.main(["--assets-dir", str(assets), "--json", *argv])
    return rc, json.loads(capsys.readouterr().out)


def by_key(payload: dict) -> dict[str, dict]:
    return {row["asset_key"]: row for row in payload["pbr_audit"]["assets"]}


def test_wet_plastic_glb_is_red(tmp_path, capsys):
    glb = write_glb(tmp_path / "otter.glb", [{"name": "baked", "png": WET_PLASTIC}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--glb", str(glb))
    row = by_key(out)["otter"]
    assert rc == 1 and row["status"] == "fail"
    assert row["aggregate"]["roughness_mean"] == pytest.approx(0.15, abs=0.005)
    assert row["aggregate"]["roughness_p10"] == pytest.approx(0.08, abs=0.005)
    assert any("wet_plastic:roughness_mean" in v for v in row["violations"])
    assert any("wet_plastic:roughness_p10" in v for v in row["violations"])
    assert not any("metallic_bias" in v for v in row["violations"])
    assert all(v.startswith("baked:") for v in row["violations"])


def test_near_black_crystal_glb_is_red_on_metal_and_roughness(tmp_path, capsys):
    glb = write_glb(tmp_path / "facet.glb", [{"name": "crystal", "png": CRYSTAL}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--glb", str(glb))
    row = by_key(out)["facet"]
    assert rc == 1 and row["status"] == "fail"
    assert row["aggregate"]["metallic_p90"] == pytest.approx(0.92, abs=0.005)
    assert any("metallic_bias:metallic_p90" in v for v in row["violations"])
    assert any("metallic_bias:metallic_mean" in v for v in row["violations"])
    assert any("wet_plastic:roughness_mean" in v for v in row["violations"])


def test_matte_stone_glb_is_green(tmp_path, capsys):
    glb = write_glb(tmp_path / "stone.glb", [{"name": "stone", "png": MATTE}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--glb", str(glb))
    row = by_key(out)["stone"]
    assert rc == 0 and row["status"] == "pass" and row["violations"] == []
    assert row["aggregate"]["roughness_mean"] == pytest.approx(0.80, abs=0.005)
    assert row["aggregate"]["metallic_p90"] <= 0.02


def test_violations_without_strict_pbr_report_but_exit_zero(tmp_path, capsys):
    glb = write_glb(tmp_path / "otter.glb", [{"name": "baked", "png": WET_PLASTIC}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--glb", str(glb))
    assert rc == 0 and out["pbr_audit"]["fail"] == 1


def test_exact_key_waivers_flip_green_but_sibling_key_stays_red(tmp_path, capsys):
    metal = write_glb(tmp_path / "weathered_metal.glb", [{"name": "iron", "png": CRYSTAL}])
    glass = write_glb(tmp_path / "crystal_glass.glb", [{"name": "glass", "png": CRYSTAL}])
    sibling = write_glb(tmp_path / "crystal_glass_shard.glb", [{"name": "glass", "png": CRYSTAL}])
    waivers = tmp_path / "waivers.json"
    bounds = {"min_roughness_mean": 0.2, "min_roughness_p10": 0.2, "max_metallic_mean": 0.8,
              "max_metallic_p90": 0.95}
    waivers.write_text(json.dumps({
        "weathered_metal": {**bounds, "reason": "worn iron fittings are metal"},
        "crystal_glass": {**bounds, "reason": "polished crystal"},
    }))

    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--pbr-waivers", str(waivers),
                  "--glb", str(metal), "--glb", str(glass))
    rows = by_key(out)
    assert rc == 0
    assert rows["weathered_metal"]["status"] == "waived"
    assert rows["crystal_glass"]["waiver"]["reason"] == "polished crystal"

    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--pbr-waivers", str(waivers),
                  "--glb", str(glass), "--glb", str(sibling))
    rows = by_key(out)
    assert rc == 1
    assert rows["crystal_glass"]["status"] == "waived"
    assert rows["crystal_glass_shard"]["status"] == "fail" and rows["crystal_glass_shard"]["waiver"] is None


def test_waiver_that_is_too_loose_still_fails(tmp_path, capsys):
    glb = write_glb(tmp_path / "crystal_glass.glb", [{"name": "glass", "png": CRYSTAL}])
    waivers = tmp_path / "waivers.json"
    waivers.write_text(json.dumps({"crystal_glass": {"max_metallic_p90": 0.95, "reason": "metal only"}}))
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--pbr-waivers", str(waivers), "--glb", str(glb))
    row = by_key(out)["crystal_glass"]
    assert rc == 1 and row["status"] == "fail"
    assert not any("metallic_p90" in v for v in row["violations"])
    assert any("roughness_mean" in v for v in row["violations"])


@pytest.mark.parametrize("bad", [
    {"x": {"min_roughness_mean": 0.1}},
    {"x": {"min_roughness_mean": 0.1, "reason": ""}},
    {"x": {"min_roughness_mean": 2, "reason": "r"}},
    {"x": {"glob": "crystal_*", "reason": "r"}},
])
def test_invalid_waiver_file_exits_2(tmp_path, capsys, bad):
    glb = write_glb(tmp_path / "x.glb", [{"name": "m", "png": MATTE}])
    waivers = tmp_path / "waivers.json"
    waivers.write_text(json.dumps(bad))
    assets = tmp_path / "assets"
    assets.mkdir()
    rc = audit.main(["--assets-dir", str(assets), "--pbr-audit", "--pbr-waivers", str(waivers), "--glb", str(glb)])
    assert rc == 2


def test_catalog_manifest_tag_resolves_studio_cache_by_sha(tmp_path, capsys):
    cache = tmp_path / "cache"
    cache.mkdir()

    def cached(png: bytes) -> str:
        tmp = write_glb(tmp_path / "staging.glb", [{"name": "m", "png": png}])
        sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
        tmp.rename(cache / f"{sha}.glb")
        return sha

    matte_sha, wet_sha = cached(MATTE), cached(WET_PLASTIC)
    manifest = tmp_path / "catalog-manifest.json"
    manifest.write_text(json.dumps({"version": 1, "entries": {
        "env:stone_bench": {"pull": {"tag": "props-a", "sha256": matte_sha}},
        "env:otter": {"pull": {"tag": "props-b", "sha256": wet_sha}},
        "icon:hand": {"scene": "res://assets/icons/x.svg"},
    }}))
    common = ["--pbr-audit", "--strict-pbr", "--catalog-manifest", str(manifest), "--studio-cache", str(cache)]

    rc, out = run(capsys, tmp_path, *common, "--tag", "props-a")
    assert rc == 0 and list(by_key(out)) == ["env:stone_bench"]

    rc, out = run(capsys, tmp_path, *common, "--tag", "props-b")
    assert rc == 1 and by_key(out)["env:otter"]["status"] == "fail"

    waivers = tmp_path / "waivers.json"
    waivers.write_text(json.dumps({"env:otter": {"min_roughness_mean": 0.1, "min_roughness_p10": 0.05,
                                                  "reason": "wet river stone"}}))
    rc, out = run(capsys, tmp_path, *common, "--tag", "props-b", "--pbr-waivers", str(waivers))
    assert rc == 0 and by_key(out)["env:otter"]["status"] == "waived"


def test_catalog_manifest_missing_or_tampered_cache_is_red(tmp_path, capsys):
    cache = tmp_path / "cache"
    cache.mkdir()
    missing_sha = "0" * 64
    tampered_sha = "1" * 64
    write_glb(cache / f"{tampered_sha}.glb", [{"name": "m", "png": MATTE}])
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps({"entries": {
        "env:gone": {"pull": {"tag": "t", "sha256": missing_sha}},
        "env:tampered": {"pull": {"tag": "t", "sha256": tampered_sha}},
        "env:badsha": {"pull": {"tag": "t", "sha256": "../../etc/passwd"}},
    }}))
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--catalog-manifest", str(manifest),
                  "--tag", "t", "--studio-cache", str(cache))
    rows = by_key(out)
    assert rc == 1 and out["pbr_audit"]["error"] == 3
    assert "not in studio cache" in rows["env:gone"]["error"]
    assert "do not hash" in rows["env:tampered"]["error"]
    assert "64 lowercase hex" in rows["env:badsha"]["error"]


def test_scalar_factors_and_texture_factor_scaling(tmp_path, capsys):
    defaults = write_glb(tmp_path / "defaults.glb", [{"name": "untextured"}])
    scaled = write_glb(tmp_path / "scaled.glb", [{"name": "m", "png": MATTE, "roughnessFactor": 0.25}])
    matte_scalar = write_glb(tmp_path / "plain.glb", [{"name": "m", "roughnessFactor": 0.9, "metallicFactor": 0.0}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr",
                  "--glb", str(defaults), "--glb", str(scaled), "--glb", str(matte_scalar))
    rows = by_key(out)
    assert rc == 1
    assert rows["defaults"]["aggregate"]["metallic_mean"] == 1.0  # glTF default metallicFactor
    assert rows["defaults"]["status"] == "fail"
    assert rows["scaled"]["aggregate"]["roughness_mean"] == pytest.approx(0.20, abs=0.005)
    assert rows["scaled"]["status"] == "fail"
    assert rows["plain"]["status"] == "pass" and rows["plain"]["materials"][0]["source"] == "factors"


def test_corrupt_or_missing_glb_is_an_error_not_a_pass(tmp_path, capsys):
    junk = tmp_path / "junk.glb"
    junk.write_bytes(b"not a glb at all")
    bad_png = write_glb(tmp_path / "badpng.glb", [{"name": "m", "png": b"\x89PNG broken"}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr",
                  "--glb", str(junk), "--glb", str(bad_png), "--glb", str(tmp_path / "nope.glb"))
    rows = by_key(out)
    assert rc == 1 and out["pbr_audit"]["error"] == 3 and out["pbr_audit"]["pass"] == 0
    assert all(rows[k]["status"] == "error" for k in ("junk", "badpng", "nope"))


def test_studio_cache_alone_scans_every_glb(tmp_path, capsys):
    cache = tmp_path / "cache"
    cache.mkdir()
    write_glb(cache / "a.glb", [{"name": "m", "png": MATTE}])
    write_glb(cache / "b.glb", [{"name": "m", "png": WET_PLASTIC}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--studio-cache", str(cache))
    assert rc == 0 and sorted(by_key(out)) == ["a", "b"] and out["pbr_audit"]["fail"] == 1


def test_strict_3d_without_pbr_audit_ignores_pbr(tmp_path, capsys):
    assets = tmp_path / "assets"
    (assets / "models").mkdir(parents=True)
    glb = write_glb(assets / "models" / "otter.glb", [{"name": "baked", "png": WET_PLASTIC}])
    glb.with_name("otter.glb.import").write_text("[params]\n" + "".join(
        f"{k}={v}\n" for k, v in audit.EXPECTED_GLB_PARAMS.items()))

    rc = audit.main(["--assets-dir", str(assets), "--strict-3d", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and "pbr_audit" not in out

    rc = audit.main(["--assets-dir", str(assets), "--strict-3d", "--pbr-audit", "--strict-pbr", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 1 and by_key(out)["models/otter.glb"]["status"] == "fail"


@pytest.mark.parametrize("argv", [
    ["--strict-pbr"],
    ["--glb", "x.glb"],
    ["--pbr-audit", "--catalog-manifest", "m.json"],
    ["--pbr-audit", "--tag", "t"],
])
def test_pbr_flags_need_pbr_audit_and_manifest_needs_tag(tmp_path, argv):
    with pytest.raises(SystemExit) as exc:
        audit.main(["--assets-dir", str(tmp_path), *argv])
    assert exc.value.code == 2


def test_text_summary_names_failing_material_and_waiver(tmp_path, capsys):
    glb = write_glb(tmp_path / "crystal_glass.glb", [{"name": "glass", "png": CRYSTAL}])
    waivers = tmp_path / "w.json"
    waivers.write_text(json.dumps({"crystal_glass": {"max_metallic_p90": 0.95, "reason": "polished crystal"}}))
    assets = tmp_path / "assets"
    assets.mkdir()
    audit.main(["--assets-dir", str(assets), "--pbr-audit", "--pbr-waivers", str(waivers), "--glb", str(glb)])
    text = capsys.readouterr().out
    assert "5. PBR metallicRoughness Audit" in text
    assert "[FAIL] crystal_glass" in text and "waiver=crystal_glass (polished crystal)" in text
    assert "glass:wet_plastic:roughness_mean=0.251<0.55" in text


def test_selection_matching_nothing_is_red_not_a_fallback_scan(tmp_path, capsys):
    assets = tmp_path / "assets"
    (assets / "models").mkdir(parents=True)
    write_glb(assets / "models" / "legacy.glb", [{"name": "m", "png": MATTE}])
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps({"entries": {"env:a": {"pull": {"tag": "real", "sha256": "0" * 64}}}}))
    empty_cache = tmp_path / "cache"
    empty_cache.mkdir()
    for extra in (["--catalog-manifest", str(manifest), "--tag", "TYPO"], ["--studio-cache", str(empty_cache)]):
        rc = audit.main(["--assets-dir", str(assets), "--json", "--pbr-audit", "--strict-pbr", *extra])
        out = json.loads(capsys.readouterr().out)
        assert rc == 1 and out["pbr_audit"]["assets_scanned"] == 0


@pytest.mark.parametrize("bad", [[], {"entries": []}, {"no_entries": {}}])
def test_malformed_manifest_exits_2(tmp_path, capsys, bad):
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps(bad))
    rc = audit.main(["--assets-dir", str(tmp_path), "--pbr-audit", "--catalog-manifest", str(manifest), "--tag", "t"])
    assert rc == 2


def test_16bit_texture_is_an_error_not_clipped_to_matte(tmp_path, capsys):
    img = Image.new("I;16", (4, 4), 6553)  # roughness 0.1 in 16-bit
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    glb = write_glb(tmp_path / "deep.glb", [{"name": "m", "png": buf.getvalue()}])
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--glb", str(glb))
    row = by_key(out)["deep"]
    assert rc == 1 and row["status"] == "error" and "8-bit" in row["error"]


def test_materials_no_primitive_uses_are_not_scored(tmp_path, capsys):
    glb = write_glb(tmp_path / "prop.glb", [{"name": "stone", "png": MATTE}, {"name": "leftover", "png": WET_PLASTIC}])
    data = bytearray(glb.read_bytes())
    js_len = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + js_len])
    gltf["meshes"] = [{"primitives": [{"attributes": {}, "material": 0}]}]
    js = json.dumps(gltf).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + bytes(data[20 + js_len :])
    glb.write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--glb", str(glb))
    row = by_key(out)["prop"]
    assert rc == 0 and [m["material"] for m in row["materials"]] == ["stone"]


def test_threshold_compares_unrounded_values():
    stats = {"roughness_mean": 0.549996, "roughness_p10": 0.9, "metallic_mean": 0.0, "metallic_p90": 0.0}
    assert audit.pbr_violations(stats, audit.PBR_DEFAULT_BOUNDS) == ["wet_plastic:roughness_mean=0.55<0.55"]


def test_unused_waiver_keys_are_reported(tmp_path, capsys):
    glb = write_glb(tmp_path / "stone.glb", [{"name": "m", "png": MATTE}])
    waivers = tmp_path / "w.json"
    waivers.write_text(json.dumps({"renamed_asset": {"max_metallic_p90": 0.9, "reason": "old name"}}))
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--pbr-waivers", str(waivers), "--glb", str(glb))
    assert rc == 0 and out["pbr_audit"]["unused_waivers"] == ["renamed_asset"]


def test_nan_factor_and_negative_index_are_errors(tmp_path, capsys):
    nan = write_glb(tmp_path / "nan.glb", [{"name": "m", "png": MATTE, "roughnessFactor": float("nan")}])
    neg = write_glb(tmp_path / "neg.glb", [{"name": "m", "png": MATTE}])
    neg.write_bytes(neg.read_bytes().replace(b'"metallicRoughnessTexture": {"index": 0}',
                                             b'"metallicRoughnessTexture": {"index":-1}'))
    rc, out = run(capsys, tmp_path, "--pbr-audit", "--strict-pbr", "--glb", str(nan), "--glb", str(neg))
    rows = by_key(out)
    assert rc == 1
    assert "roughnessFactor" in rows["nan"]["error"]
    assert "out of range" in rows["neg"]["error"]
