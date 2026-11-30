#!/usr/bin/env python3
"""Deterministic Godot 4.7 .tscn Scene Baker for Circular Maro Bell Town Pipeline v2.4.

Reads Single-Source-of-Truth:
  game-client/assets/data/towns/maro_bell_v2.json

Generates a REAL editable Godot 4.7 scene:
  game-client/scenes/towns/maro_bell_town_v2.tscn
"""

import json
import math
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
SPEC_PATH = WT / "game-client/assets/data/towns/maro_bell_v2.json"
OUT_TSCN = WT / "game-client/scenes/towns/maro_bell_town_v2.tscn"

FULL_DIR = "res://assets/models/env/maro-v2-full"
CLEAN_DIR = "res://assets/models/env/maro-clean"


def _tf3d(x: float, y: float, z: float, yaw_deg: float = 0.0, scale: float = 1.0) -> str:
    rad = math.radians(yaw_deg)
    c, s = math.cos(rad) * scale, math.sin(rad) * scale
    return (
        f"Transform3D({c:.6f}, 0, {s:.6f}, "
        f"0, {scale:.6f}, 0, "
        f"{-s:.6f}, 0, {c:.6f}, "
        f"{x:.4f}, {y:.4f}, {z:.4f})"
    )


def bake() -> None:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

    ext_paths: list[tuple[str, str, str]] = [
        ("Script", "res://src/World/MaroBellTownV2.cs", "1_ctrl"),
        ("Shader", "res://assets/shaders/maro_sky_clouds.gdshader", "2_sky"),
    ]
    path_to_id: dict[str, str] = {}

    def reg_glb(res_path: str) -> str:
        if res_path not in path_to_id:
            eid = f"{len(ext_paths) + 1}_glb"
            ext_paths.append(("PackedScene", res_path, eid))
            path_to_id[res_path] = eid
        return path_to_id[res_path]

    id_arch = reg_glb(f"{FULL_DIR}/maro_v2_city_arch.glb")
    id_land = reg_glb(f"{FULL_DIR}/maro_v2_city_landscape.glb")
    id_river = reg_glb(f"{FULL_DIR}/maro_v2_city_river.glb")
    id_fountain = reg_glb(f"{FULL_DIR}/{spec['hero_fountain']['prefab']}")
    id_planter = reg_glb(f"{FULL_DIR}/maro_v2_planter_calm.glb")
    id_boat = reg_glb(f"{CLEAN_DIR}/maro_sailboat_clean.glb")
    id_lily = reg_glb(f"{CLEAN_DIR}/maro_lilypad_cluster.glb")
    id_bush_e = reg_glb(f"{CLEAN_DIR}/bush_emerald_large.glb")
    id_bush_b = reg_glb(f"{CLEAN_DIR}/bush_blossom_small.glb")
    id_tree_e = reg_glb(f"{CLEAN_DIR}/tree_emerald_fluffy.glb")
    id_tree_b = reg_glb(f"{CLEAN_DIR}/tree_blossom_fluffy.glb")

    for lot in spec["building_lots"]:
        reg_glb(f"{FULL_DIR}/{lot['prefab']}")
    for st in spec["market_stalls"]:
        reg_glb(f"{FULL_DIR}/{st['prefab']}")

    load_steps = len(ext_paths) + 4
    lines: list[str] = [f'[gd_scene load_steps={load_steps} format=3 uid="uid://marobelltownv2"]\n']
    for rtype, rpath, eid in ext_paths:
        lines.append(f'[ext_resource type="{rtype}" path="{rpath}" id="{eid}"]')

    lines.append("""
[sub_resource type="ShaderMaterial" id="ShaderMaterial_sky"]
shader = ExtResource("2_sky")
shader_parameter/sky_top_color = Color(0.07, 0.34, 0.84, 1)
shader_parameter/sky_mid_color = Color(0.18, 0.56, 0.94, 1)
shader_parameter/horizon_color = Color(0.62, 0.86, 0.98, 1)
shader_parameter/ground_color = Color(0.28, 0.54, 0.82, 1)
shader_parameter/cloud_lit_color = Color(0.99, 0.98, 0.96, 1)
shader_parameter/cloud_shadow_color = Color(0.46, 0.65, 0.90, 1)
shader_parameter/sun_color = Color(1.0, 0.95, 0.82, 1)
shader_parameter/sun_size = 0.030
shader_parameter/sun_halo_strength = 0.36
shader_parameter/cloud_coverage = 0.28
shader_parameter/cloud_softness = 0.14
shader_parameter/cloud_speed = 0.006
shader_parameter/time_offset = 0.0

[sub_resource type="Sky" id="Sky_v2"]
sky_material = SubResource("ShaderMaterial_sky")

[sub_resource type="Environment" id="Environment_v2"]
background_mode = 2
sky = SubResource("Sky_v2")
ambient_light_source = 3
ambient_light_color = Color(0.28, 0.50, 0.90, 1)
ambient_light_sky_contribution = 0.78
ambient_light_energy = 0.16
tonemap_mode = 2
tonemap_exposure = 0.98
tonemap_white = 11.5
ssao_enabled = true
ssao_radius = 2.1
ssao_intensity = 2.65
ssao_power = 1.65
ssao_detail = 0.60
ssil_enabled = false
glow_enabled = true
glow_intensity = 0.28
glow_strength = 0.42
glow_bloom = 0.015
glow_hdr_threshold = 1.55
fog_enabled = true
fog_mode = 1
fog_light_color = Color(0.54, 0.78, 0.98, 1)
fog_sun_scatter = 0.35
fog_density = 0.065
fog_aerial_perspective = 0.32
fog_sky_affect = 0.01
fog_depth_begin = 165.0
fog_depth_end = 440.0
fog_depth_curve = 1.25
adjustment_enabled = true
adjustment_brightness = 1.00
adjustment_contrast = 1.08
adjustment_saturation = 1.02

[node name="MaroBellTownV2" type="Node3D"]
script = ExtResource("1_ctrl")

[node name="WorldEnvironment" type="WorldEnvironment" parent="."]
environment = SubResource("Environment_v2")

[node name="Sun" type="DirectionalLight3D" parent="."]
transform = Transform3D(0.544639, -0.431731, 0.719002, 0, 0.857167, 0.515038, -0.838671, -0.280509, 0.466847, 0, 65, 0)
light_color = Color(1, 0.94, 0.84, 1)
light_energy = 1.58
shadow_enabled = true
directional_shadow_mode = 1
directional_shadow_max_distance = 115.0

[node name="WorldGeometry" type="Node3D" parent="."]
""")

    lines.append(f'[node name="CityArchitecture" parent="WorldGeometry" instance=ExtResource("{id_arch}")]')
    lines.append(f'[node name="CityLandscape" parent="WorldGeometry" instance=ExtResource("{id_land}")]')
    lines.append(f'[node name="RiverWater" parent="WorldGeometry" instance=ExtResource("{id_river}")]')

    lines.append('\n[node name="Buildings" type="Node3D" parent="."]')
    seen_districts: set[str] = set()
    for lot in spec["building_lots"]:
        d_node = lot["district"]
        if d_node not in seen_districts:
            lines.append(f'[node name="{d_node}" type="Node3D" parent="Buildings"]')
            seen_districts.add(d_node)
        eid = path_to_id[f"{FULL_DIR}/{lot['prefab']}"]
        tf = _tf3d(lot["x"], lot["y"], lot["z"], lot["yaw_deg"], 1.0)
        lines.append(f'[node name="{lot["id"]}" parent="Buildings/{d_node}" instance=ExtResource("{eid}")]\ntransform = {tf}')

    f = spec["hero_fountain"]
    lines.append(f'\n[node name="{f["id"]}" parent="." instance=ExtResource("{id_fountain}")]\ntransform = {_tf3d(f["x"], f["y"], f["z"])}')

    lines.append('\n[node name="MarketStalls" type="Node3D" parent="."]')
    for st in spec["market_stalls"]:
        eid = path_to_id[f"{FULL_DIR}/{st['prefab']}"]
        lines.append(f'[node name="{st["id"]}" parent="MarketStalls" instance=ExtResource("{eid}")]\ntransform = {_tf3d(st["x"], st["y"], st["z"], st["yaw_deg"])}')

    lines.append('\n[node name="PottedPlanters" type="Node3D" parent="."]')
    for pl in spec["potted_planters"]:
        lines.append(f'[node name="{pl["id"]}" parent="PottedPlanters" instance=ExtResource("{id_planter}")]\ntransform = {_tf3d(pl["x"], pl["y"], pl["z"], pl["yaw_deg"])}')

    lines.append('\n[node name="GardenBushes" type="Node3D" parent="."]')
    for b in spec["garden_bushes"]:
        eid = id_bush_b if b["type"] == "blossom" else id_bush_e
        lines.append(f'[node name="{b["id"]}" parent="GardenBushes" instance=ExtResource("{eid}")]\ntransform = {_tf3d(b["x"], b["y"], b["z"], 0.0, b["scale"])}')

    lines.append('\n[node name="GardenTrees" type="Node3D" parent="."]')
    for tr in spec["garden_trees"]:
        eid = id_tree_b if tr["type"] == "blossom" else id_tree_e
        lines.append(f'[node name="{tr["id"]}" parent="GardenTrees" instance=ExtResource("{eid}")]\ntransform = {_tf3d(tr["x"], tr["y"], tr["z"], 0.0, tr["scale"])}')

    # Sailboats & Lilypads placed cleanly inside the sweeping South Harbor Basin & West River!
    lines.append('\n[node name="HarborAndVista" type="Node3D" parent="."]')
    boats = [
        ("Sailboat_Harbor_1", -4.0, -0.38, 83.0, 82.0, 1.0),
        ("Sailboat_Harbor_2", 24.0, -0.38, 85.0, 108.0, 0.95),
        ("Sailboat_Harbor_3", 68.0, -0.38, 78.0, 65.0, 1.05),
        ("Sailboat_WestRiver_4", -76.5, -0.38, 34.0, 15.0, 0.90),
    ]
    for bname, bx, by, bz, byaw, bs in boats:
        lines.append(f'[node name="{bname}" parent="HarborAndVista" instance=ExtResource("{id_boat}")]\ntransform = {_tf3d(bx, by, bz, byaw, bs)}')
    for li, (lx, lz) in enumerate([(-14.0, 76.0), (20.0, 75.5), (32.0, 88.0), (-64.0, 56.0)]):
        lines.append(f'[node name="Lilypads_{li}" parent="HarborAndVista" instance=ExtResource("{id_lily}")]\ntransform = {_tf3d(lx, 0.04, lz, li * 55.0, 1.1)}')

    OUT_TSCN.parent.mkdir(parents=True, exist_ok=True)
    OUT_TSCN.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[BAKED TSCN] {OUT_TSCN} ({OUT_TSCN.stat().st_size / 1024.0:.1f} KiB, ext_resources={len(ext_paths)}, lots={len(spec['building_lots'])})")


if __name__ == "__main__":
    bake()
