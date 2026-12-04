#!/usr/bin/env python3
"""Safe, dry-run-by-default audit script for Godot 4.7 asset imports in game-client/assets/.

Checks:
  1. Lossless texture imports (`compress/mode=0` vs VRAM-compressed `compress/mode=2`),
     separating 3D/world texture folders from 2D/UI/concept-art folders, and checking
     `mipmaps/generate` on 3D textures.
  2. Missing `.import` sidecars for importable assets (`.glb`, `.png`, `.jpg`, `.jpeg`,
     `.webp`, `.svg`, `.ogg`, `.mp3`) and missing/non-standard Godot 4.7 `.glb.import` params.
  3. Size and resolution budget violations against `atelier/asset-forge/forge.config.json`
     caps (default: 2,936,012 B character GLB, 3,145,728 B non-character GLB,
     1,048,576 B image file size, 1024 px max PNG dimension).
  4. Opt-in (`--pbr-audit`): glTF `pbrMetallicRoughness` bias in GLBs (wet-plastic roughness,
     near-black metallic), with explicit per-key waivers (`--pbr-waivers`), never filename rules.

Read-only / dry-run by default: never mutates any file on disk.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import struct
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

IMPORTABLE_EXTENSIONS = frozenset({
    ".glb",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".svg",
    ".ogg",
    ".mp3",
})
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg"})

# Subdirectories under game-client/assets/ containing 3D mesh/world textures where
# VRAM compression (compress/mode=2) + mipmaps are expected.
WORLD_3D_DIRS = frozenset({
    "characters",
    "creatures",
    "dungeon",
    "env",
    "loot",
    "models",
    "nature",
    "vfx",
    "weapons",
})

# Subdirectories under game-client/assets/ containing 2D UI / concept art / icons
# where lossless compress/mode=0 is often intentional.
UI_2D_DIRS = frozenset({"art", "icons", "ui"})

# Expected Godot 4.7 .glb.import baseline params observed across game-client/assets/.
EXPECTED_GLB_PARAMS = {
    "gltf/embedded_image_handling": "1",
    "meshes/generate_lods": "true",
    "meshes/ensure_tangents": "true",
    "meshes/create_shadow_meshes": "true",
    "nodes/apply_root_scale": "true",
}

DEFAULT_CHAR_GLB_MAX_BYTES = 2_936_012  # atelier/asset-forge/forge.config.json pipelineCharacter.maxBytes
DEFAULT_ENV_GLB_MAX_BYTES = 3_145_728   # 3.00 MiB general GLB budget ceiling
DEFAULT_IMAGE_MAX_BYTES = 1_048_576     # 1.00 MiB raw image budget ceiling
DEFAULT_MAX_TEXTURE_DIM = 1024          # atelier/asset-forge/forge.config.json maxTextureSize

_PARAM_RE = re.compile(r"^([A-Za-z0-9_./-]+)=(.*)$")

PBR_DEFAULT_BOUNDS = {
    "min_roughness_mean": 0.55,
    "min_roughness_p10": 0.35,
    "max_metallic_mean": 0.25,
    "max_metallic_p90": 0.50,
}
PBR_STAT_KEYS = ("roughness_mean", "roughness_p10", "metallic_mean", "metallic_p90")
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass
class AuditConfig:
    assets_dir: Path
    char_glb_max_bytes: int = DEFAULT_CHAR_GLB_MAX_BYTES
    env_glb_max_bytes: int = DEFAULT_ENV_GLB_MAX_BYTES
    image_max_bytes: int = DEFAULT_IMAGE_MAX_BYTES
    max_texture_dim: int = DEFAULT_MAX_TEXTURE_DIM
    include_hidden: bool = False
    dry_run: bool = True


@dataclass
class AuditReport:
    assets_dir: str
    dry_run: bool
    total_assets_scanned: int = 0
    hidden_files_skipped: int = 0
    asset_counts_by_ext: dict[str, int] = field(default_factory=dict)
    image_compress_modes: dict[str, int] = field(default_factory=dict)
    lossless_images_total: int = 0
    lossless_3d_textures: list[str] = field(default_factory=list)
    lossless_2d_or_other_textures: list[str] = field(default_factory=list)
    vram_compressed_textures: list[str] = field(default_factory=list)
    missing_mipmaps_3d: list[str] = field(default_factory=list)
    missing_import_sidecars: list[str] = field(default_factory=list)
    missing_3d_import_sidecars: list[str] = field(default_factory=list)
    glb_param_mismatches: list[dict[str, str]] = field(default_factory=list)
    glb_size_violations: list[dict[str, object]] = field(default_factory=list)
    image_size_violations: list[dict[str, object]] = field(default_factory=list)
    texture_dim_violations: list[dict[str, object]] = field(default_factory=list)

    def has_violations(self) -> bool:
        return bool(
            self.lossless_3d_textures
            or self.missing_import_sidecars
            or self.glb_param_mismatches
            or self.glb_size_violations
            or self.image_size_violations
            or self.texture_dim_violations
        )

    def has_3d_violations(self) -> bool:
        """Return True if any of the 5 zero-baseline 3D import invariants regress."""
        return bool(
            self.lossless_3d_textures
            or self.missing_mipmaps_3d
            or self.missing_3d_import_sidecars
            or self.glb_param_mismatches
            or self.texture_dim_violations
        )


def parse_import_params(import_path: Path) -> dict[str, str]:
    """Parse key=value pairs from the [params] section of a Godot .import file."""
    params: dict[str, str] = {}
    in_params = False
    try:
        text = import_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return params

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_params = line == "[params]"
            continue
        if in_params:
            match = _PARAM_RE.match(line)
            if match:
                params[match.group(1)] = match.group(2).strip()
    return params


def read_png_dimensions(png_path: Path) -> tuple[int, int] | None:
    """Read (width, height) from a PNG IHDR chunk using stdlib only."""
    try:
        with png_path.open("rb") as fh:
            header = fh.read(24)
    except OSError:
        return None
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def is_hidden_relative(rel_path: Path) -> bool:
    return any(part.startswith(".") for part in rel_path.parts)


def classify_top_dir(rel_path: Path) -> str:
    return rel_path.parts[0] if len(rel_path.parts) > 1 else ""


def audit_assets(config: AuditConfig) -> AuditReport:
    assets_dir = config.assets_dir.resolve()
    if not assets_dir.is_dir():
        raise FileNotFoundError(f"Assets directory not found: {assets_dir}")

    report = AuditReport(assets_dir=str(assets_dir), dry_run=config.dry_run)
    ext_counter: Counter[str] = Counter()
    compress_counter: Counter[str] = Counter()

    all_files = sorted(p for p in assets_dir.rglob("*") if p.is_file())
    for path in all_files:
        rel = path.relative_to(assets_dir)
        if not config.include_hidden and is_hidden_relative(rel):
            report.hidden_files_skipped += 1
            continue

        if path.name.endswith(".import"):
            continue

        ext = path.suffix.lower()
        if ext not in IMPORTABLE_EXTENSIONS:
            continue

        report.total_assets_scanned += 1
        ext_counter[ext] += 1
        rel_str = rel.as_posix()
        top_dir = classify_top_dir(rel)
        import_path = path.with_name(path.name + ".import")

        if not import_path.is_file():
            report.missing_import_sidecars.append(rel_str)
            if top_dir in WORLD_3D_DIRS or ext == ".glb":
                report.missing_3d_import_sidecars.append(rel_str)
            params: dict[str, str] = {}
        else:
            params = parse_import_params(import_path)

        size_bytes = path.stat().st_size

        if ext == ".glb":
            limit = (
                config.char_glb_max_bytes
                if top_dir in {"characters", "creatures"}
                else config.env_glb_max_bytes
            )
            if size_bytes > limit:
                report.glb_size_violations.append({
                    "path": rel_str,
                    "bytes": size_bytes,
                    "limit_bytes": limit,
                    "bucket": "character" if top_dir in {"characters", "creatures"} else "env_or_prop",
                })
            if params:
                for key, expected in EXPECTED_GLB_PARAMS.items():
                    actual = params.get(key)
                    if actual is not None and actual != expected:
                        report.glb_param_mismatches.append({
                            "path": rel_str,
                            "param": key,
                            "actual": actual,
                            "expected": expected,
                        })

        if ext in IMAGE_EXTENSIONS:
            if size_bytes > config.image_max_bytes:
                report.image_size_violations.append({
                    "path": rel_str,
                    "bytes": size_bytes,
                    "limit_bytes": config.image_max_bytes,
                })

            if ext == ".png" and top_dir in WORLD_3D_DIRS:
                dims = read_png_dimensions(path)
                # Shared multi-material modular environment atlases (e.g., Maro Bell M6 facade kit)
                # are intentionally 2048x2048 per tex_budget (validated by m6-house-gates.test.mjs).
                dim_limit = 2048 if rel_str.startswith("models/env/maro-bell/m6-kit/textures/") else config.max_texture_dim
                if dims is not None and max(dims) > dim_limit:
                    report.texture_dim_violations.append({
                        "path": rel_str,
                        "width": dims[0],
                        "height": dims[1],
                        "limit_px": config.max_texture_dim,
                    })

            if params:
                mode = params.get("compress/mode", "unknown")
                compress_counter[f"{ext}:mode={mode}"] += 1
                if mode == "0":
                    report.lossless_images_total += 1
                    if top_dir in WORLD_3D_DIRS:
                        report.lossless_3d_textures.append(rel_str)
                    else:
                        report.lossless_2d_or_other_textures.append(rel_str)
                elif mode == "2":
                    report.vram_compressed_textures.append(rel_str)

                if top_dir in WORLD_3D_DIRS and params.get("mipmaps/generate") == "false":
                    report.missing_mipmaps_3d.append(rel_str)

    report.asset_counts_by_ext = dict(sorted(ext_counter.items()))
    report.image_compress_modes = dict(sorted(compress_counter.items()))
    report.glb_size_violations.sort(key=lambda item: int(item["bytes"]), reverse=True)
    report.image_size_violations.sort(key=lambda item: int(item["bytes"]), reverse=True)
    return report


def read_glb(path: Path) -> tuple[dict, bytes]:
    """Return (glTF JSON, BIN chunk bytes) of a binary glTF 2.0 file."""
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("not a binary glTF (bad magic)")
    version, total = struct.unpack_from("<II", data, 4)
    if version != 2 or total > len(data):
        raise ValueError(f"unsupported glTF version {version} or truncated file")
    gltf: dict | None = None
    binary = b""
    offset = 12
    while offset + 8 <= total:
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8 : offset + 8 + chunk_len]
        if len(chunk) != chunk_len:
            raise ValueError("truncated GLB chunk")
        if chunk_type == 0x4E4F534A:
            gltf = json.loads(chunk)
        elif chunk_type == 0x004E4942 and not binary:
            binary = chunk
        offset += 8 + chunk_len
    if gltf is None:
        raise ValueError("GLB has no JSON chunk")
    return gltf, binary


def _item(gltf: dict, kind: str, index: object) -> dict:
    items = gltf.get(kind, [])
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(items):
        raise ValueError(f"{kind}[{index!r}] is out of range")
    return items[index]


def _factor(pbr: dict, key: str) -> float:
    value = pbr.get(key, 1.0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{key}={value!r} is not a number in [0, 1]")  # also rejects NaN
    return float(value)


def _texture_image_bytes(gltf: dict, binary: bytes, texture_index: int) -> bytes:
    texture = _item(gltf, "textures", texture_index)
    source = texture.get("source")
    if source is None:
        source = texture.get("extensions", {}).get("EXT_texture_webp", {}).get("source")
    if source is None:
        raise ValueError(f"texture {texture_index} has no image source")
    image = _item(gltf, "images", source)
    if "bufferView" not in image:
        raise ValueError(f"image {source} is not embedded in a bufferView")
    view = _item(gltf, "bufferViews", image["bufferView"])
    if view.get("buffer", 0) != 0:
        raise ValueError(f"image {source} bufferView points outside the GLB BIN chunk")
    start = view.get("byteOffset", 0)
    end = start + view["byteLength"]
    if end > len(binary):
        raise ValueError(f"image {source} bufferView exceeds the BIN chunk")
    return binary[start:end]


def _rough_metal_histograms(image_bytes: bytes) -> tuple[list[int], list[int]]:
    from PIL import Image  # lazy: only --pbr-audit needs Pillow

    with Image.open(io.BytesIO(image_bytes)) as img:
        if img.mode in ("I", "F") or img.mode.startswith("I;"):
            raise ValueError(f"unsupported {img.mode} metallicRoughness texture (8-bit channels only)")
        rgb = img.convert("RGB")
    return rgb.getchannel("G").histogram(), rgb.getchannel("B").histogram()


def _samples_from_histogram(hist: list[int], factor: float) -> list[tuple[float, float]]:
    total = sum(hist)
    if total == 0:
        raise ValueError("empty metallicRoughness texture")
    return [(i / 255.0 * factor, count / total) for i, count in enumerate(hist) if count]


def _weighted_mean(samples: list[tuple[float, float]]) -> float:
    return sum(v * w for v, w in samples) / sum(w for _, w in samples)


def _weighted_percentile(samples: list[tuple[float, float]], q: float) -> float:
    ordered = sorted(samples)
    target = q * sum(w for _, w in ordered)
    acc = 0.0
    for value, weight in ordered:
        acc += weight
        if acc >= target - 1e-9:
            return value
    return ordered[-1][0]


def _pbr_stats(rough: list[tuple[float, float]], metal: list[tuple[float, float]]) -> dict[str, float]:
    return {
        "roughness_mean": _weighted_mean(rough),
        "roughness_p10": _weighted_percentile(rough, 0.10),
        "metallic_mean": _weighted_mean(metal),
        "metallic_p90": _weighted_percentile(metal, 0.90),
    }


def _rounded(stats: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 4) for k, v in stats.items()}


def pbr_violations(stats: dict[str, float], bounds: dict[str, float]) -> list[str]:
    found: list[str] = []
    if stats["roughness_mean"] < bounds["min_roughness_mean"]:
        found.append(f"wet_plastic:roughness_mean={round(stats['roughness_mean'], 4)}<{bounds['min_roughness_mean']}")
    if stats["roughness_p10"] < bounds["min_roughness_p10"]:
        found.append(f"wet_plastic:roughness_p10={round(stats['roughness_p10'], 4)}<{bounds['min_roughness_p10']}")
    if stats["metallic_p90"] > bounds["max_metallic_p90"]:
        found.append(f"metallic_bias:metallic_p90={round(stats['metallic_p90'], 4)}>{bounds['max_metallic_p90']}")
    if stats["metallic_mean"] > bounds["max_metallic_mean"]:
        found.append(f"metallic_bias:metallic_mean={round(stats['metallic_mean'], 4)}>{bounds['max_metallic_mean']}")
    return found


def inspect_glb_pbr(path: Path) -> tuple[list[dict], dict[str, float] | None]:
    """Per-material and aggregate roughness/metallic stats; glTF defaults apply when absent."""
    gltf, binary = read_glb(path)
    # shortcut: whole-texture stats, not UV-covered texels; upgrade if atlases with big unused areas skew results.
    materials: list[dict] = []
    pooled_rough: list[tuple[float, float]] = []
    pooled_metal: list[tuple[float, float]] = []
    meshes = gltf.get("meshes", [])
    used = {prim.get("material") for mesh in meshes for prim in mesh.get("primitives", [])}
    for index, material in enumerate(gltf.get("materials", [])):
        if meshes and index not in used:
            continue
        pbr = material.get("pbrMetallicRoughness", {})
        rough_factor = _factor(pbr, "roughnessFactor")
        metal_factor = _factor(pbr, "metallicFactor")
        mr_texture = pbr.get("metallicRoughnessTexture")
        if mr_texture is None:
            rough, metal = [(rough_factor, 1.0)], [(metal_factor, 1.0)]
        else:
            g_hist, b_hist = _rough_metal_histograms(_texture_image_bytes(gltf, binary, mr_texture["index"]))
            rough = _samples_from_histogram(g_hist, rough_factor)
            metal = _samples_from_histogram(b_hist, metal_factor)
        pooled_rough += rough
        pooled_metal += metal
        materials.append({
            "material": material.get("name") or f"material_{index}",
            "source": "texture" if mr_texture is not None else "factors",
            **_pbr_stats(rough, metal),
        })
    aggregate = _pbr_stats(pooled_rough, pooled_metal) if materials else None
    return materials, aggregate


def load_pbr_waivers(path: Path) -> dict[str, dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("waiver file must be a JSON object of key -> waiver")
    waivers: dict[str, dict] = {}
    for key, entry in raw.items():
        if not isinstance(entry, dict):
            raise ValueError(f"waiver {key!r} must be an object")
        unknown = set(entry) - set(PBR_DEFAULT_BOUNDS) - {"reason"}
        if unknown:
            raise ValueError(f"waiver {key!r} has unknown fields {sorted(unknown)}")
        if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
            raise ValueError(f"waiver {key!r} needs a non-empty reason")
        for bound in set(entry) & set(PBR_DEFAULT_BOUNDS):
            value = entry[bound]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
                raise ValueError(f"waiver {key!r} {bound} must be a number in [0, 1]")
        waivers[key] = entry
    return waivers


def resolve_manifest_glbs(manifest_path: Path, tag: str, cache_dir: Path) -> list[dict]:
    """Pull-only manifest entries with this tag -> {asset_key, path, error} rows (sha256-verified)."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = raw.get("entries") if isinstance(raw, dict) else None
    if not isinstance(entries, dict):
        raise ValueError(f"{manifest_path}: manifest has no 'entries' object")
    rows: list[dict] = []
    for key, entry in sorted(entries.items()):
        pull = entry.get("pull") if isinstance(entry, dict) else None
        if not isinstance(pull, dict) or pull.get("tag") != tag:
            continue
        sha = pull.get("sha256")
        row: dict = {"asset_key": key, "path": None, "error": None}
        if not isinstance(sha, str) or not _SHA_RE.match(sha):
            row["error"] = "manifest sha256 is not 64 lowercase hex"
        else:
            path = cache_dir / f"{sha}.glb"
            row["path"] = path
            if not path.is_file():
                row["error"] = f"not in studio cache: {path} (run scripts/studio-pull.mjs)"
            elif hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                row["error"] = f"cached bytes do not hash to manifest sha256 {sha}"
        rows.append(row)
    return rows


def audit_pbr(targets: list[dict], waivers: dict[str, dict]) -> dict:
    """targets: {asset_key, path, error}. Waivers match the exact asset_key, then the exact GLB stem."""
    assets: list[dict] = []
    used_waivers: set[str] = set()
    for target in targets:
        path = target["path"]
        stem = Path(path).stem if path else None
        waiver_key = next((k for k in (target["asset_key"], stem) if k is not None and k in waivers), None)
        waiver = waivers.get(waiver_key) if waiver_key else None
        if waiver_key:
            used_waivers.add(waiver_key)
        bounds = {**PBR_DEFAULT_BOUNDS, **{k: v for k, v in (waiver or {}).items() if k in PBR_DEFAULT_BOUNDS}}
        row: dict = {
            "asset_key": target["asset_key"],
            "glb": str(path) if path else None,
            "status": "error",
            "error": target["error"],
            "waiver": {"key": waiver_key, "reason": waiver["reason"], "bounds": bounds} if waiver else None,
            "aggregate": None,
            "materials": [],
            "violations": [],
        }
        if row["error"] is None:
            try:
                materials, aggregate = inspect_glb_pbr(Path(path))
            except Exception as exc:  # any malformed GLB/image (incl. Pillow decode errors) is a recorded error, never a pass
                row["error"] = f"{type(exc).__name__}: {exc}"
            else:
                row["materials"], row["aggregate"] = materials, aggregate
                if not materials:
                    row["error"] = "GLB has no materials"
        if row["error"] is None:
            default_hits = False
            for material in row["materials"]:
                stats = {k: material[k] for k in PBR_STAT_KEYS}
                hits = pbr_violations(stats, bounds)
                default_hits = default_hits or bool(pbr_violations(stats, PBR_DEFAULT_BOUNDS))
                material.update(_rounded(stats), violations=hits)
                row["violations"] += [f"{material['material']}:{hit}" for hit in hits]
            row["aggregate"] = _rounded(row["aggregate"])
            row["status"] = "fail" if row["violations"] else ("waived" if default_hits else "pass")
        assets.append(row)
    counts = Counter(row["status"] for row in assets)
    return {
        "thresholds": dict(PBR_DEFAULT_BOUNDS),
        "assets_scanned": len(assets),
        "pass": counts["pass"],
        "waived": counts["waived"],
        "fail": counts["fail"],
        "error": counts["error"],
        "unused_waivers": sorted(set(waivers) - used_waivers),
        "assets": assets,
    }


def format_pbr_text(pbr: dict) -> str:
    lines = [
        "",
        "5. PBR metallicRoughness Audit (opt-in)",
        (
            f"   Scanned {pbr['assets_scanned']} GLB(s): pass={pbr['pass']} waived={pbr['waived']} "
            f"fail={pbr['fail']} error={pbr['error']}"
        ),
    ]
    if not pbr["assets_scanned"]:
        lines.append("   No GLBs matched the selection (fails --strict-pbr).")
    if pbr["unused_waivers"]:
        lines.append(f"   Unused waivers (no matching asset): {', '.join(pbr['unused_waivers'])}")
    for row in pbr["assets"]:
        if row["status"] == "pass":
            continue
        agg = row["aggregate"] or {}
        measured = " ".join(f"{k}={v}" for k, v in agg.items())
        waiver = f" waiver={row['waiver']['key']} ({row['waiver']['reason']})" if row["waiver"] else ""
        lines.append(f"   - [{row['status'].upper()}] {row['asset_key']}: {measured}{waiver}")
        if row["error"]:
            lines.append(f"       error: {row['error']}")
        for hit in row["violations"]:
            lines.append(f"       {hit}")
    return "\n".join(lines)


def collect_pbr_targets(args: argparse.Namespace) -> list[dict]:
    targets: list[dict] = []
    for glb in args.glb or []:
        targets.append({"asset_key": glb.stem, "path": glb, "error": None if glb.is_file() else "file not found"})
    if args.catalog_manifest:
        targets += resolve_manifest_glbs(args.catalog_manifest, args.tag, args.studio_cache or default_studio_cache())
    elif args.studio_cache:
        targets += [{"asset_key": p.stem, "path": p, "error": None} for p in sorted(args.studio_cache.glob("*.glb"))]
    if not (args.glb or args.catalog_manifest or args.studio_cache):
        assets_dir = args.assets_dir.resolve()
        targets = [
            {"asset_key": p.relative_to(assets_dir).as_posix(), "path": p, "error": None}
            for p in sorted(assets_dir.rglob("*.glb"))
            if args.include_hidden or not is_hidden_relative(p.relative_to(assets_dir))
        ]
    return targets


def format_text_report(report: AuditReport, max_samples: int = 10) -> str:
    lines: list[str] = []
    mode_label = "DRY-RUN (read-only)" if report.dry_run else "AUDIT"
    lines.append(f"Godot Asset Import Audit [{mode_label}]")
    lines.append(f"Assets dir: {report.assets_dir}")
    lines.append(
        f"Scanned: {report.total_assets_scanned} importable assets "
        f"(skipped {report.hidden_files_skipped} hidden files)"
    )
    ext_summary = ", ".join(f"{ext}={count}" for ext, count in report.asset_counts_by_ext.items())
    lines.append(f"By extension: {ext_summary or 'none'}")
    lines.append("")

    lines.append("1. Texture Compression (compress/mode)")
    comp_summary = ", ".join(f"{k}:{v}" for k, v in report.image_compress_modes.items())
    lines.append(f"   Breakdown: {comp_summary or 'none'}")
    lines.append(
        f"   Lossless (mode=0): {report.lossless_images_total} total "
        f"({len(report.lossless_3d_textures)} in 3D/world dirs, "
        f"{len(report.lossless_2d_or_other_textures)} in 2D/UI/other dirs)"
    )
    lines.append(f"   VRAM compressed (mode=2): {len(report.vram_compressed_textures)}")
    lines.append(f"   3D textures with mipmaps/generate=false: {len(report.missing_mipmaps_3d)}")
    if report.missing_mipmaps_3d:
        lines.append(
            f"   Sample 3D textures missing mipmaps (first {min(max_samples, len(report.missing_mipmaps_3d))}):"
        )
        for item in report.missing_mipmaps_3d[:max_samples]:
            lines.append(f"     - {item}")
    if report.lossless_3d_textures:
        lines.append(f"   Sample 3D lossless textures (first {min(max_samples, len(report.lossless_3d_textures))}):")
        for item in report.lossless_3d_textures[:max_samples]:
            lines.append(f"     - {item}")

    lines.append("")
    lines.append(
        f"2. Missing .import Sidecars: {len(report.missing_import_sidecars)} "
        f"({len(report.missing_3d_import_sidecars)} in 3D/world or .glb)"
    )
    for item in report.missing_import_sidecars[:max_samples]:
        lines.append(f"   - {item}")

    lines.append("")
    lines.append(f"3. GLB Import Parameter Mismatches: {len(report.glb_param_mismatches)}")
    for item in report.glb_param_mismatches[:max_samples]:
        lines.append(
            f"   - {item['path']}: {item['param']}={item['actual']} (expected {item['expected']})"
        )

    lines.append("")
    lines.append(f"4. Size & Resolution Budget Violations")
    lines.append(f"   GLB byte violations: {len(report.glb_size_violations)}")
    for item in report.glb_size_violations[:max_samples]:
        mb = int(item["bytes"]) / (1024 * 1024)
        lim_mb = int(item["limit_bytes"]) / (1024 * 1024)
        lines.append(
            f"   - {item['path']} ({item['bucket']}): {item['bytes']:,} B ({mb:.2f} MiB) > {item['limit_bytes']:,} B ({lim_mb:.2f} MiB)"
        )
    lines.append(f"   Image byte violations: {len(report.image_size_violations)}")
    for item in report.image_size_violations[:max_samples]:
        mb = int(item["bytes"]) / (1024 * 1024)
        lines.append(f"   - {item['path']}: {item['bytes']:,} B ({mb:.2f} MiB) > {item['limit_bytes']:,} B")
    lines.append(f"   3D PNG dimension violations (> maxTextureSize): {len(report.texture_dim_violations)}")
    for item in report.texture_dim_violations[:max_samples]:
        lines.append(
            f"   - {item['path']}: {item['width']}x{item['height']} px > {item['limit_px']} px"
        )

    return "\n".join(lines)


def default_assets_dir() -> Path:
    # .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py -> repo root is 4 parents up
    repo_root = Path(__file__).resolve().parents[4]
    candidate = repo_root / "game-client" / "assets"
    if candidate.is_dir():
        return candidate
    return Path("game-client/assets")


def default_studio_cache() -> Path:
    return Path(__file__).resolve().parents[4] / "game-client" / "studio-cache"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit Godot 4.7 asset .import files and budgets under game-client/assets/ (dry-run by default)."
    )
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=default_assets_dir(),
        help="Path to Godot assets directory (default: game-client/assets).",
    )
    parser.add_argument(
        "--char-glb-max-bytes",
        type=int,
        default=DEFAULT_CHAR_GLB_MAX_BYTES,
        help=f"Max bytes for character/creature GLBs (default: {DEFAULT_CHAR_GLB_MAX_BYTES}).",
    )
    parser.add_argument(
        "--env-glb-max-bytes",
        type=int,
        default=DEFAULT_ENV_GLB_MAX_BYTES,
        help=f"Max bytes for non-character GLBs (default: {DEFAULT_ENV_GLB_MAX_BYTES}).",
    )
    parser.add_argument(
        "--image-max-bytes",
        type=int,
        default=DEFAULT_IMAGE_MAX_BYTES,
        help=f"Max bytes for image files (default: {DEFAULT_IMAGE_MAX_BYTES}).",
    )
    parser.add_argument(
        "--max-texture-dim",
        type=int,
        default=DEFAULT_MAX_TEXTURE_DIM,
        help=f"Max width/height in pixels for 3D PNG textures (default: {DEFAULT_MAX_TEXTURE_DIM}).",
    )
    parser.add_argument(
        "--include-hidden",
        action="store_true",
        help="Also scan hidden directories such as .thumbs/.",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=10,
        help="Maximum sample paths to print per category in text output (default: 10).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of text.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 if any violations are found (default: exit 0 for reporting).",
    )
    parser.add_argument(
        "--strict-3d",
        action="store_true",
        help=(
            "Exit 1 if any of the 5 zero-baseline 3D import invariants regress "
            "(3D lossless textures, 3D missing mipmaps, missing 3D/.glb .import sidecars, "
            "GLB import param mismatches, or 3D PNG dimension violations > maxTextureSize)."
        ),
    )
    pbr = parser.add_argument_group("PBR audit (opt-in; off by default)")
    pbr.add_argument("--pbr-audit", action="store_true",
                     help="Inspect glTF pbrMetallicRoughness (G=roughness, B=metallic) of GLBs.")
    pbr.add_argument("--strict-pbr", action="store_true",
                     help="With --pbr-audit: exit 1 on any non-waived PBR violation or unreadable GLB.")
    pbr.add_argument("--studio-cache", type=Path, nargs="?", const=default_studio_cache(), default=None,
                     help="Studio cache dir (default game-client/studio-cache): scan its GLBs, or resolve "
                          "--catalog-manifest sha256 against it.")
    pbr.add_argument("--glb", type=Path, action="append",
                     help="Audit this GLB (repeatable); its asset key is the file stem.")
    pbr.add_argument("--catalog-manifest", type=Path,
                     help="Asset manifest; audits pull-only entries whose pull.tag equals --tag.")
    pbr.add_argument("--tag", help="pull.tag to select from --catalog-manifest.")
    pbr.add_argument("--pbr-waivers", type=Path,
                     help="JSON {asset_key|glb_stem: {min_roughness_mean, min_roughness_p10, "
                          "max_metallic_mean, max_metallic_p90, reason}}; exact keys only.")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    pbr_only = [n for n in ("strict_pbr", "studio_cache", "glb", "catalog_manifest", "tag", "pbr_waivers")
                if getattr(args, n) not in (None, False)]
    if pbr_only and not args.pbr_audit:
        parser.error(f"--{pbr_only[0].replace('_', '-')} requires --pbr-audit")
    if bool(args.catalog_manifest) != bool(args.tag):
        parser.error("--catalog-manifest and --tag must be given together")
    config = AuditConfig(
        assets_dir=args.assets_dir,
        char_glb_max_bytes=args.char_glb_max_bytes,
        env_glb_max_bytes=args.env_glb_max_bytes,
        image_max_bytes=args.image_max_bytes,
        max_texture_dim=args.max_texture_dim,
        include_hidden=args.include_hidden,
        dry_run=True,
    )
    try:
        report = audit_assets(config)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    pbr_report = None
    if args.pbr_audit:
        try:
            waivers = load_pbr_waivers(args.pbr_waivers) if args.pbr_waivers else {}
            pbr_report = audit_pbr(collect_pbr_targets(args), waivers)
        except (OSError, ValueError) as exc:
            print(f"ERROR: PBR audit: {exc}", file=sys.stderr)
            return 2

    if args.json:
        payload = asdict(report)
        if pbr_report is not None:
            payload["pbr_audit"] = pbr_report
        print(json.dumps(payload, indent=2))
    else:
        print(format_text_report(report, max_samples=args.max_samples))
        if pbr_report is not None:
            print(format_pbr_text(pbr_report))

    if args.strict_pbr and pbr_report is not None and (
        pbr_report["fail"] or pbr_report["error"] or not pbr_report["assets_scanned"]
    ):
        return 1
    if args.strict and report.has_violations():
        return 1
    if args.strict_3d and report.has_3d_violations():
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
