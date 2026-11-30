#!/usr/bin/env python3
"""Sync game-client/assets/data/towns/maro_bell_v2.json -> content/maps/maro-bell-v2.json (v3 metres-v1).

Keeps v2 map export synchronized with the Single-Source-of-Truth Town Pipeline v2 Masterplan JSON
without overwriting the frozen 80x160m v1 contract in content/maps/maro-bell.json.
"""

import json
import math
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
SRC_JSON = WT / "game-client/assets/data/towns/maro_bell_v2.json"
DST_MAP = WT / "content/maps/maro-bell-v2.json"


def sync() -> None:
    spec = json.loads(SRC_JSON.read_text(encoding="utf-8"))
    b = spec["bounds_m"]
    w = int(round(b["x1"] - b["x0"]))
    h = int(round(b["z1"] - b["z0"]))
    ox, oz = -b["x0"], -b["z0"]

    routes = []
    for rd in spec.get("roads", []):
        routes.append({
            "id": rd["id"],
            "groundId": "plaza_flagstone" if rd.get("kind") == "royal" else "market_cobble",
            "width": rd.get("width", 6.0),
            "clearMargin": 1,
            "points": rd.get("points", []),
        })

    height_terraces = []
    for pz in spec["paving_zones"]:
        if "polygon" in pz and pz["polygon"]:
            pts = pz["polygon"]
            cx = round(sum(p[0] for p in pts) / len(pts), 2)
            cz = round(sum(p[1] for p in pts) / len(pts), 2)
            rad = round(max(math.hypot(p[0] - cx, p[1] - cz) for p in pts), 2)
        else:
            cx = round(0.5 * (pz["x0"] + pz["x1"]), 2)
            cz = round(0.5 * (pz["z0"] + pz["z1"]), 2)
            rad = round(0.5 * math.hypot(pz["x1"] - pz["x0"], pz["z1"] - pz["z0"]), 2)
        height_terraces.append({
            "id": pz["id"],
            "x": cx,
            "z": cz,
            "radius": rad,
            "height": pz["y"],
            "falloff": 1.0,
        })

    structures = []
    for lot in spec["building_lots"]:
        structures.append({
            "id": lot["id"],
            "kind": lot["scale_class"].lower(),
            "district": lot["district"],
            "x": lot["x"],
            "y": lot["y"],
            "z": lot["z"],
            "rotY": lot["yaw_deg"],
            "radius": round(0.5 * max(lot["size"][0], lot["size"][2]), 2),
            "size": {"x": lot["size"][0], "y": lot["size"][1], "z": lot["size"][2]},
            "label": lot["id"].replace("Lot_", "").replace("_", " "),
            "assetPath": f"res://assets/models/env/maro-v2-full/{lot['prefab']}",
        })
    f = spec["hero_fountain"]
    structures.append({
        "id": f["id"],
        "kind": "fountain",
        "district": f["district"],
        "x": f["x"],
        "y": f["y"],
        "z": f["z"],
        "rotY": 0,
        "radius": 3.2,
        "size": {"x": f["size"][0], "y": f["size"][1], "z": f["size"][2]},
        "label": "Astrolabe Fountain (Live)",
        "assetPath": f"res://assets/models/env/maro-v2-full/{f['prefab']}",
    })
    for lm in spec["landmarks"]:
        structures.append({
            "id": lm["id"],
            "kind": lm["kind"],
            "x": lm["x"],
            "y": lm["y"],
            "z": lm["z"],
            "rotY": lm["yaw_deg"],
            "radius": 6.0,
            "label": lm["label"],
        })

    ps = spec["player_spawn"]
    doc = {
        "version": 3,
        "unitContract": "metres-v1",
        "mapId": "maro-bell-v2",
        "name": "Maro Bell v2",
        "sourceMasterplan": "game-client/assets/data/towns/maro_bell_v2.json",
        "seed": 2026,
        "width": w,
        "height": h,
        "baseGroundId": "meadow_grass",
        "chunkSizeWorld": 24,
        "activeChunkRadius": 5,
        "terrainAmplitude": 12,
        "proceduralClutterDensity": 0,
        "defaultTimeOfDayHours": 11,
        "autoAdvanceDayNight": False,
        "playerSpawn": {
            "x": round(ps["x"] + ox, 2),
            "y": round(ps["z"] + oz, 2),
            "worldX": ps["x"],
            "worldY": ps["y"],
            "worldZ": ps["z"],
        },
        "concept": {
            "biome": "alpine_riverside_town",
            "recommendedLevelRange": [1, 10],
            "skyPreset": "golden_alpine_meadow",
            "loreSummary": "Maro Bell — 6-district terraced riverside market town crowned by the Great Bell Sanctuary Citadel, synced directly from Town Pipeline v2 masterplan.",
        },
        "districts": spec["districts"],
        "groundPalettes": {
            "promenade_cobble": "mat_v2_market_cobble",
            "plaza_flagstone": "mat_plaza_flagstone",
            "market_cobble": "mat_v2_market_cobble",
            "park_stone": "mat_plaza_flagstone",
            "terrace_slate": "mat_v2_terrace_slate",
            "bridge_stone": "mat_ashlar",
        },
        "routes": routes,
        "groundZones": spec["garden_beds"],
        "heightTerraces": height_terraces,
        "structures": structures,
    }

    DST_MAP.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[SYNCED] {DST_MAP} ({DST_MAP.stat().st_size / 1024.0:.1f} KiB, structures={len(structures)}, districts={len(doc['districts'])})")


if __name__ == "__main__":
    sync()
