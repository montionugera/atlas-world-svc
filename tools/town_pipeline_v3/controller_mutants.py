#!/usr/bin/env python3
"""Write broken copies of a baked slice; each must turn one controller group red.

    controller_mutants.py <baked.json> <out_dir>   ->  prints "<file> <group>" per mutant
"""
import copy
import json
import sys
from pathlib import Path


def halve_mass_collider(b):
    lots = [l["id"].split("__by__")[1].rsplit("__", 1)[0] for l in b["tests"]["landings"] if "__by__Lot_" in l["id"]]
    micro = any(m["id"] == "roof_microcase_lower_house" for m in b["tests"]["masses"])
    target = "roof_microcase_lower_house" if micro else lots[0]
    mass = next(s for s in b["solids"] if s["id"] == "mass__" + target)
    base = next(m["y"] for m in b["tests"]["masses"] if m["id"] == target)
    for p in mass["top"]:
        p[1] = base + ((p[1] - base) / 2 if micro else 1.0)


def lower_stair_and_plaza_walls(b):
    for s in b["solids"]:
        if s["kind"] == "barrier" and s["plan_id"].startswith(("central_compass_plaza", "plaza_stair_approach", "stair_craft_nw_entry")):
            base = min(p[1] for p in s["top"]) if s["bottom_y"] is None else s["bottom_y"]
            for p in s["top"]:
                p[1] = base + 1.3


def remove_the_ground_edge_barriers(b):
    b["solids"] = [s for s in b["solids"] if s.get("of") != "ground"]


def camera_without_pull_in(b):
    b["tests"]["camera"]["pull_in"] = False


def camera_fade_off(b):
    b["tests"]["camera"]["fade"] = "off"


def camera_fades_everything(b):
    b["tests"]["camera"]["fade"] = "all"


def orbit_cap_removed(b):
    b["tests"]["comfort"]["orbit_cap"] = False


def distance_snap_restored(b):
    b["tests"]["comfort"]["distance_smooth"] = False


def fade_only_when_blocked(b):
    b["tests"]["comfort"]["fade"] = "blockers"


def remove_recovery_volume_where_the_edge_barrier_is_gone(b):
    remove_the_ground_edge_barriers(b)
    b["recovery"] = None


def remove_bridge_walls(b):
    b["solids"] = [s for s in b["solids"] if not (s["kind"] in ("wall", "post", "retaining", "barrier") and s["plan_id"] == "bridge_south_main")]


def delete_stair(b):
    b["solids"] = [s for s in b["solids"] if s["plan_id"] != "stair_craft_nw_entry"]


def floor_under_upper_tier(b):
    open_up = ("central_compass_plaza", "plaza_stair_approach", "stair_craft_nw_entry")
    b["solids"] = [s for s in b["solids"] if not (s["kind"] in ("wall", "post", "retaining", "barrier") and s["plan_id"].startswith(open_up))]
    terrace = next(s for s in b["solids"] if s["id"] == "walk__terrace_landing_nw")
    terrace["bottom_y"] = terrace["top"][0][1] - 0.4
    plaza_y = next(s for s in b["solids"] if s["id"].startswith("walk__central_compass_plaza"))["top"][0][1]
    xs = [p[0] for p in terrace["top"]]
    zs = [p[2] for p in terrace["top"]]
    lo_x, hi_x, lo_z, hi_z = min(xs) - 8, max(xs) + 8, min(zs) - 8, max(zs) + 8
    b["solids"].append({"id": "walk__mutant_floor_under_terrace", "plan_id": "mutant", "kind": "walk", "bottom_y": plaza_y - 0.5,
                        "top": [[lo_x, plaza_y, lo_z], [hi_x, plaza_y, lo_z], [hi_x, plaza_y, hi_z], [lo_x, plaza_y, hi_z]]})


def remove_ground(b):
    b["ground"] = None


def remove_city_wall_colliders(b):
    b["solids"] = [s for s in b["solids"] if "anchor" not in s]
    b["tests"]["blocks"] = [t for t in b["tests"]["blocks"] if t["id"].startswith("Wall_")]


def remove_tree_trunks(b):
    b["solids"] = [s for s in b["solids"] if s["kind"] != "tree"]
    b["tests"]["blocks"] = [t for t in b["tests"]["blocks"] if t["id"].startswith("tree__")]


def remove_barrier_above_one_bridge_parapet(b):
    gone = next(s for s in b["solids"] if s["kind"] == "barrier" and s["plan_id"] == "bridge_south_main")
    b["solids"].remove(gone)


def hidden_floor_under_the_plaza(b):
    plaza = next(s for s in b["solids"] if s["id"].startswith("walk__central_compass_plaza"))
    b["solids"].append({"id": "walk__mutant_hidden_floor", "plan_id": "mutant", "kind": "walk", "bottom_y": plaza["bottom_y"] - 0.5,
                        "top": [[x, plaza["bottom_y"], z] for x, _, z in plaza["top"]]})


def ground_left_under_paving_and_masses(b):
    b["ground"]["holes"] = []


def player_reference_back_at_125(b):
    b["tests"]["scale"]["player_reference_height_m"] = 1.25


def flat_topped_railing_on_the_stair_slope(b):
    for s in b["solids"]:
        if s["kind"] in ("wall", "post") and s["plan_id"] in ("stair_craft_nw_entry", "shore_ramp_west"):
            high = max(p[1] for p in s["top"])
            for p in s["top"]:
                p[1] = high


def freeform_street(b):
    return next((s["plan_id"] for s in b["solids"] if s.get("shape") == "freeform"), None)


def remove_barriers_on_the_freeform_street(b):
    street = freeform_street(b)
    b["solids"] = [s for s in b["solids"] if not (s["kind"] == "barrier" and s["plan_id"] == street)]
    return street is not None


def freeform_lane_pushed_off_the_paving(b):
    street = freeform_street(b)
    for lane in b["tests"]["lanes"]:
        if lane["id"] == f"{street}@left":
            pts = lane["pts"]
            for k, p in enumerate([list(q) for q in pts]):
                a, c = (pts[k], pts[k + 1]) if k + 1 < len(pts) else (pts[k - 1], pts[k])
                dx, dz = c[0] - a[0], c[2] - a[2]
                n = (dx * dx + dz * dz) ** 0.5
                pts[k] = [p[0] - dz / n * 3.0, p[1], p[2] + dx / n * 3.0]
    return street is not None


MUTANTS = [
    (flat_topped_railing_on_the_stair_slope, "sightlines"),
    (remove_barrier_above_one_bridge_parapet, "exits"),
    (hidden_floor_under_the_plaza, "under_tier"),
    (ground_left_under_paving_and_masses, "under_tier"),
    (halve_mass_collider, "roof_reach"),
    (lower_stair_and_plaza_walls, "roof_reach"),
    (camera_without_pull_in, "camera"),
    (camera_fade_off, "camera"),
    (camera_fades_everything, "camera"),
    (orbit_cap_removed, "comfort"),
    (distance_snap_restored, "comfort"),
    (fade_only_when_blocked, "comfort"),
    (remove_recovery_volume_where_the_edge_barrier_is_gone, "exits"),
    (remove_the_ground_edge_barriers, "exits"),
    (remove_bridge_walls, "exits"),
    (delete_stair, "lanes"),
    (floor_under_upper_tier, "under_tier"),
    (remove_ground, "lanes"),
    (remove_city_wall_colliders, "blocks"),
    (remove_tree_trunks, "blocks"),
    (player_reference_back_at_125, "scale"),
    (remove_barriers_on_the_freeform_street, "exits"),
    (freeform_lane_pushed_off_the_paving, "lanes"),
]


def main(argv):
    baked = json.loads(Path(argv[1]).read_text())
    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for mutate, group in MUTANTS:
        b = copy.deepcopy(baked)
        if mutate(b) is False:
            continue
        path = out / f"{mutate.__name__}.json"
        path.write_text(json.dumps(b))
        print(path, group)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
