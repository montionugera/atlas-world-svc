#!/usr/bin/env python3
"""One-off authoring aid: writes maro_bell_v3_town.json and its change log from the slice plan and the v2.4 plan.

    author_maro_town.py [--districts=a,b,...]

The written plan JSON is the source the pipeline reads; this script only records how it was drawn.
"""
import copy
import json
import math
import re
import sys
from pathlib import Path

import town_v3 as T

ROOT = Path(__file__).resolve().parents[2]
TOWNS = ROOT / "game-client/assets/data/towns"
SLICE = TOWNS / "maro_bell_v3_slice.json"
V2 = TOWNS / "maro_bell_v2.json"
OUT = TOWNS / "maro_bell_v3_town.json"
LOG = Path(__file__).resolve().parent / "MARO_BELL_V3_TOWN_CHANGES.md"

ALL_DISTRICTS = ["harbor_gates", "adventurers_guild", "central_plaza", "market_district", "garden_park",
                 "crafting_quarter", "hillside_residences", "sanctuary_citadel"]
LOT_CLEAR_M = 1.6
MASS_CLEAR_M = 1.0
WATER_CLEAR_M = 3.0
MAX_LOT_MOVE_M = 45.0
PAD_HALF_M = 3.2
STAIR_PAD_HALF_M = 3.5
RING_W = 5.4


def unit(a):
    return T.unit(a)


def along(p, d, k):
    return T.add(p, d, k)


def r2(p):
    return [round(p[0], 2), round(p[1], 2)]


def square(c, d, half):
    n = (-d[1], d[0])
    return [r2(along(along(c, d, sd * half), n, sn * half)) for sd, sn in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def rect(start, d, length, half):
    n = (-d[1], d[0])
    e = along(start, d, length)
    return [r2(along(start, n, -half)), r2(along(e, n, -half)), r2(along(e, n, half)), r2(along(start, n, half))]


class Town:
    def __init__(self, districts):
        self.districts = districts
        self.plan = json.loads(SLICE.read_text())
        self.v2 = json.loads(V2.read_text())
        self.log = []
        self.lot_rows = []
        self.frontage_roads = {}
        self.frontage_courts = {}
        self.plant_roads = []
        self.removed_lots = {}

    def has(self, district):
        return district in self.districts

    def node(self, nid, p, level, kind="junction"):
        self.plan["nodes"].append({"id": nid, "x": round(p[0], 2), "z": round(p[1], 2), "level": level, "kind": kind})
        return (round(p[0], 2), round(p[1], 2))

    def road(self, rid, a, b, width, kind="road", sides="ground", frontage=None, plant=False):
        self.plan["roads"].append({"id": rid, "from": a, "to": b, "width": width, "kind": kind, "sides": sides})
        if frontage:
            self.frontage_roads[rid] = frontage
        if plant:
            self.plant_roads.append(rid)

    def court(self, cid, level, polygon, edge="ground", frontage=None, **extra):
        self.plan["courts"].append({"id": cid, "level": level, "polygon": [r2(p) for p in polygon], "edges": [edge] * len(polygon), **extra})
        if frontage:
            self.frontage_courts[cid] = frontage

    def xz(self, nid):
        n = next(n for n in self.plan["nodes"] if n["id"] == nid)
        return (n["x"], n["z"])

    def base(self):
        p = self.plan
        p["name"] = "Maro Bell v3 town (F-296 layers 1-3 grey box)"
        p["version"] = "3.0-town"
        p["source"] = "walk skeleton of the v3 slice extended over maro_bell_v2.json v2.4; lots re-seated by tools/town_pipeline_v3/author_maro_town.py, see MARO_BELL_V3_TOWN_CHANGES.md"
        p["scene"] = "res://scenes/towns/maro_bell_v3_town_greybox.tscn"
        p["levels"].update({"dock": 1.2, "citadel": 12.4})
        p["roads"] = [r for r in p["roads"] if r["id"] != "plaza_crossing"]
        p["courts"] = [c for c in p["courts"] if c["id"] != "microcase_house_yard"]
        p["masses"] = []
        p["planting"] = {"beds": [], "pits": [], "trees": []}
        p["probes"] = [pr for pr in p["probes"] if pr["id"] != "sprint_off_the_ground_island_holding_forward"]
        p["ground_walks"] = []
        p["teleports"] = ["n_outer_gate", "n_main_gate", "n_plaza_south"]
        self.frontage_roads["avenue_south_main_gate"] = "adventurers_guild"
        self.frontage_courts["terrace_landing_nw"] = "crafting_quarter"
        self.plant_roads.append("avenue_south_main_gate")
        self.log += [
            "- road `plaza_crossing` removed: it existed to carry the slice route across the plaza; the plaza court carries it and the road would run through the fountain.",
            "- court `microcase_house_yard` and mass `roof_microcase_lower_house` removed: slice-only micro-cases, not v2.4 lots.",
            "- probe `sprint_off_the_ground_island_holding_forward` removed: the slice's ground island east of the avenue is continuous town ground here.",
            "- slice lots are re-seated with every other lot: three of the five stood in the inner ring's path at radius 30.7 m.",
        ]

    def plaza(self):
        p = self.plan
        plaza = next(c for c in p["courts"] if c["id"] == "central_compass_plaza")
        poly = [tuple(q) for q in plaza["polygon"]]
        u = unit((16.86 - 4.31, -41.72 + 10.66))
        lat = (-u[1], u[0])
        foot = along((0.0, 0.0), u, 12.6)
        poly[7], poly[8] = r2(along(foot, lat, 3.2)), r2(along(foot, lat, -3.2))
        if poly[7][0] > poly[8][0]:
            poly[7], poly[8] = poly[8], poly[7]
        rf = 2.8
        k = rf * math.sqrt(0.5)
        north, south = (0.0, -rf), (0.0, rf)
        west = [north, (-k, -k), (-rf, 0.0), (-k, k), south]
        east = [south, (k, k), (rf, 0.0), (k, -k), north]
        p["courts"].remove(plaza)
        self.court("central_compass_plaza_w", "town_lower", poly[18:] + poly[:7] + west, edge="wall")
        self.court("central_compass_plaza_e", "town_lower", poly[6:19] + east, edge="wall")
        p["parapets"]["by_piece"] = {"central_compass_plaza_w": "sit_rim", "central_compass_plaza_e": "sit_rim"}
        p["masses"].append({"id": "Plaza_AstrolabeFountain", "structure": True, "y": 5.2, "height": 5.4,
                            "footprint": [r2(q) for q in west[:-1] + east[:-1]], "source": "v2.4 hero_fountain as a plain collider mass"})
        self.log += [
            "- court `central_compass_plaza` split into `central_compass_plaza_w` and `_e` along x = 0 with a notch for the fountain: a mass may not stand on a walkable piece, and a court is one simple polygon.",
            "- plaza rim cut flat at the royal stair foot (vertices 7 and 8), as the slice did at the north-west stair.",
            "- fountain `Plaza_AstrolabeFountain`: octagon collider, radius 2.8 m, marked `structure` because it has no door.",
        ]
        return u

    def rivers(self):
        r = [tuple(q) for q in self.v2["river_polygon"]]
        i = {q: k for k, q in enumerate(r)}
        east = [(4.21, 74.12)] + r[i[(108.0, 46.0)]:i[(9.26, 70.48)] + 1][::-1] + r[i[(0.82, 97.14)]:i[(108.0, 66.0)] + 1][::-1] + [(-6.0, 96.0)]
        west = [(-52.37, 48.76)] + r[i[(-57.92, 47.46)]:] + r[:i[(-74.26, 59.46)] + 1] + [(-59.12, 63.82)]
        self.plan["water"] += [{"id": "river_east_reach", "y": 0.0, "polygon": [r2(q) for q in east]},
                               {"id": "river_west_reach", "y": 0.0, "polygon": [r2(q) for q in west]}]
        self.log.append("- water `river_east_reach` and `river_west_reach` added from the v2.4 river polygon; the slice's `river_south_bend` is kept as drawn.")

    def lower_town(self, u_royal):
        dW = unit((-64.25 + 11.46, 5.62 - 1.0))
        dE = unit((64.84 - 11.47, 4.53 - 0.8))
        dSE = unit((38.63 - 7.71, 46.03 - 9.19))
        market, park, guild, res = (self.has(d) for d in ("market_district", "garden_park", "adventurers_guild", "hillside_residences"))
        if market:
            self.node("n_plaza_av_west", (-11.46, 1.0), "town_lower")
            self.node("n_gate_west", (-64.25, 5.62), "town_lower", "gate")
            bank = self.node("n_west_bank", along((-64.25, 5.62), dW, 25.85), "town_lower")
            self.node("n_ring_w", (-30.88, 2.7), "town_lower")
            self.road("avenue_west_market_bridge", "n_plaza_av_west", "n_gate_west", 5.8, frontage="market_district", plant=True)
            self.road("bridge_west_river", "n_west_bank", "n_gate_west", 6.6, sides="wall")
            self.court("west_bank_landing", "town_lower", rect(along(bank, dW, -1.0), dW, 10.0, 5.0))
            self.plan["gates"].append({"id": "Gate_West_Bridge", "node": "n_gate_west", "approach": "n_west_bank", "opening_m": 8.2, "depth_m": 6.0,
                                       "tower_width_m": 5.0, "tower_height_m": 12.0, "lintel_clear_m": 4.5, "far_edge": "wall"})
            self.plan["city_walls"] += [{"id": f"Wall_West_{s}", "anchor": f"Gate_West_Bridge:{a}", "length_m": 12.0, "height_m": 7.0, "thick_m": 1.6}
                                        for s, a in (("S", "stub_l"), ("N", "stub_r"))]
            self.plan["teleports"].append("n_ring_w")
            self.log += [
                "- road `avenue_west_market_bridge` now ends on `Gate_West_Bridge`; the bridge is its own road `bridge_west_river` on the gate's abutment.",
                "- court `west_bank_landing` added: the west bridge ended in nothing in v2.4; it now lands on a far bank with open ground.",
            ]
        if guild and market:
            sw = self.node("n_ring_sw_bend", (30.7 * math.cos(math.radians(145)), 30.7 * math.sin(math.radians(145))), "town_lower")
            self.node("n_ring_s", (-12.61, 28.32), "town_lower")
            self.road("ring_inner_s_sw", "n_ring_s", "n_ring_sw_bend", RING_W, frontage="adventurers_guild")
            self.road("ring_inner_sw_w", "n_ring_sw_bend", "n_ring_w", RING_W, frontage="market_district")
            self.court("ring_bend_sw", "town_lower", square(sw, unit((-sw[1], sw[0])), PAD_HALF_M))
            out = unit(sw)
            end = self.node("n_market_court", along(sw, out, 18.0), "town_lower")
            self.road("market_lane", "n_ring_sw_bend", "n_market_court", 4.8, frontage="market_district", plant=True)
            self.court("market_court", "town_lower", square(along(end, out, 3.0), out, 5.0), frontage="market_district")
            self.log.append("- road `market_lane` and court `market_court` added from the ring's south-west bend: the outer market and guild lots faced the removed rampart walk.")
        if park:
            self.node("n_plaza_av_east", (11.47, 0.8), "town_lower")
            self.node("n_gate_east", (64.84, 4.53), "town_lower", "gate")
            self.node("n_ring_e", (30.92, 2.16), "town_lower")
            self.road("avenue_east_gate_road", "n_plaza_av_east", "n_gate_east", 5.8, frontage="garden_park", plant=True)
            self.plan["gates"].append({"id": "Gate_East_Highway", "node": "n_gate_east", "approach": "n_plaza_av_east", "opening_m": 8.2, "depth_m": 6.0,
                                       "tower_width_m": 5.0, "tower_height_m": 12.0, "lintel_clear_m": 4.5, "far_edge": "wall"})
            self.plan["city_walls"] += [{"id": f"Wall_East_{s}", "anchor": f"Gate_East_Highway:{a}", "length_m": 12.0, "height_m": 7.0, "thick_m": 1.6}
                                        for s, a in (("S", "stub_l"), ("N", "stub_r"))]
            self.node("n_plaza_av_se", (7.71, 9.19), "town_lower")
            end = self.node("n_se_overlook", (38.63, 46.03), "town_lower")
            self.node("n_ring_se", (19.93, 23.75), "town_lower")
            self.road("avenue_se_sakura_park", "n_plaza_av_se", "n_se_overlook", 4.8, frontage="garden_park", plant=True)
            self.court("se_cliff_overlook", "town_lower", square(end, dSE, 5.0), frontage="garden_park")
            self.road("ring_inner_e_se", "n_ring_e", "n_ring_se", RING_W, frontage="garden_park")
            sm = self.node("n_ring_s_bend", (30.7 * math.cos(math.radians(82)), 30.7 * math.sin(math.radians(82))), "town_lower")
            self.road("ring_inner_se_s", "n_ring_se", "n_ring_s_bend", RING_W, frontage="garden_park")
            self.court("ring_bend_s", "town_lower", square(sm, unit((-sm[1], sm[0])), PAD_HALF_M))
            if guild:
                if not market:
                    self.node("n_ring_s", (-12.61, 28.32), "town_lower")
                self.road("ring_inner_s_bend_s", "n_ring_s_bend", "n_ring_s", RING_W, frontage="adventurers_guild")
            dD = unit((10.5 - sm[0], 70.5 - sm[1]))
            self.node("n_dock_stair_head", along(sm, dD, 32.2), "town_lower", "stair_end")
            foot = self.node("n_dock_stair_foot", along(sm, dD, 40.2), "dock", "stair_end")
            self.road("south_dock_lane", "n_ring_s_bend", "n_dock_stair_head", 4.8, frontage="garden_park", plant=True)
            self.road("stair_dock_south", "n_dock_stair_head", "n_dock_stair_foot", 4.8, kind="stair", sides="wall")
            self.court("dock_south_harbor", "dock", rect(foot, dD, 7.0, 4.5), edge="wall")
            self.plan["teleports"] += ["n_ring_se", "n_dock_stair_foot"]
            self.log += [
                "- road `avenue_east_gate_road` now ends on `Gate_East_Highway`, closed on its far side like the outer south gate.",
                "- road `avenue_se_sakura_park` ended at nothing in v2.4; it now ends in court `se_cliff_overlook`. The v2.4 `stair_se_cliff_overlook` below it is dropped: it led down outside the town to nothing.",
                "- road `south_dock_lane` and stair `stair_dock_south` added from the ring's south bend: the dock was unreachable in v2.4. `dock_south_harbor` keeps its v2.4 place and 1.2 m level, turned onto the lane's axis.",
            ]
        return dW, dE

    def terraces(self, u, dW, dE):
        craft, res, citadel = (self.has(d) for d in ("crafting_quarter", "hillside_residences", "sanctuary_citadel"))
        market, park = self.has("market_district"), self.has("garden_park")
        dNW = unit((-31.74 + 7.05, -43.69 + 9.71))
        if craft:
            end = self.node("n_craft_yard", (-31.74, -43.69), "terrace")
            self.node("n_ring_nw", (-18.22, -25.08), "terrace")
            self.road("avenue_nw_crafting", "n_stair_head", "n_craft_yard", 4.8, frontage="crafting_quarter", plant=True)
            self.court("craft_yard", "terrace", square(along(end, dNW, 3.0), dNW, 5.5), frontage="crafting_quarter")
            self.plan["teleports"].append("n_ring_nw")
            self.log.append("- road `avenue_nw_crafting` ended at nothing in v2.4; it now starts at the head of `stair_craft_nw_entry` and ends in court `craft_yard`.")
            if market:
                nW = (dW[1], -dW[0])
                nW = nW if nW[1] < 0 else (-nW[0], -nW[1])
                ring_w = self.xz("n_ring_w")
                self.node("n_stair_w_foot", along(ring_w, nW, 2.9), "town_lower", "stair_end")
                head = self.node("n_stair_w_head", along(ring_w, nW, 9.9), "terrace", "stair_end")
                pad = self.node("n_ring_w_landing", along(head, nW, STAIR_PAD_HALF_M), "terrace")
                self.road("stair_ring_w_approach", "n_ring_w", "n_stair_w_foot", 5.2, sides="wall")
                self.road("stair_ring_w_to_craft", "n_stair_w_foot", "n_stair_w_head", 5.2, kind="stair", sides="wall")
                self.court("ring_landing_w", "terrace", square(pad, nW, STAIR_PAD_HALF_M))
                self.road("ring_inner_w_nw", "n_ring_w_landing", "n_ring_nw", RING_W, frontage="crafting_quarter")
                dC = unit((-42.0 - pad[0], -27.0 - pad[1]))
                end = self.node("n_craft_court", (-42.0, -27.0), "terrace")
                self.road("craft_lane", "n_ring_w_landing", "n_craft_court", 4.8, frontage="crafting_quarter", plant=True)
                self.court("craft_court", "terrace", square(along(end, dC, 3.0), dC, 5.0), frontage="crafting_quarter")
                self.log.append("- road `craft_lane` and court `craft_court` added from `ring_landing_w`: the outer crafting lots faced the removed rampart walk.")
                self.log.append("- stair `stair_ring_w_to_craft` moved to leave the west avenue square at the ring crossing and land on court `ring_landing_w`; the inner ring's north half now runs on the 8.4 m terrace (v2.4 drew the whole ring at 5.2 m through the terraces).")
        if citadel:
            self.node("n_plaza_av_north", along((0, 0), u, 9.6), "town_lower")
            self.node("n_royal_foot_1", along((0, 0), u, 12.6), "town_lower", "stair_end")
            self.node("n_royal_head_1", along((0, 0), u, 18.8), "terrace", "stair_end")
            self.node("n_royal_foot_2", along((0, 0), u, 35.0), "terrace", "stair_end")
            head2 = self.node("n_royal_head_2", along((0, 0), u, 42.6), "citadel", "stair_end")
            self.node("n_ring_n", (11.61, -28.74), "terrace")
            self.road("royal_plaza_approach", "n_plaza_av_north", "n_royal_foot_1", 6.4, sides="wall")
            self.road("stair_sanctuary_royal_1", "n_royal_foot_1", "n_royal_head_1", 6.4, kind="stair", sides="wall")
            self.road("avenue_royal_sanctuary", "n_royal_head_1", "n_royal_foot_2", 6.4, frontage="sanctuary_citadel", plant=True)
            self.road("stair_sanctuary_royal_2", "n_royal_foot_2", "n_royal_head_2", 6.4, kind="stair", sides="wall")
            self.court("sanctuary_court", "citadel", rect(head2, u, 9.0, 16.0), edge="wall", frontage="sanctuary_citadel")
            self.plan["teleports"].append("n_royal_head_2")
            self.log.append("- road `avenue_royal_sanctuary` drawn at 5.2 m through two terraces in v2.4; it is now the 8.4 m run between `stair_sanctuary_royal_1` and `stair_sanctuary_royal_2`, and the upper stair starts past the ring crossing. It ends in court `sanctuary_court` at 12.4 m.")
            if craft:
                n1 = self.node("n_ring_n_bend", (30.7 * math.cos(math.radians(263)), 30.7 * math.sin(math.radians(263))), "terrace")
                self.road("ring_inner_nw_n_bend", "n_ring_nw", "n_ring_n_bend", RING_W, frontage="crafting_quarter")
                self.road("ring_inner_n_bend_n", "n_ring_n_bend", "n_ring_n", RING_W, frontage="crafting_quarter")
                self.court("ring_bend_n", "terrace", square(n1, unit((-n1[1], n1[0])), PAD_HALF_M))
        if res and park:
            nE = (dE[1], -dE[0])
            nE = nE if nE[1] < 0 else (-nE[0], -nE[1])
            ring_e = self.xz("n_ring_e")
            self.node("n_stair_e_foot", along(ring_e, nE, 2.9), "town_lower", "stair_end")
            head = self.node("n_stair_e_head", along(ring_e, nE, 9.9), "terrace", "stair_end")
            pad = self.node("n_ring_e_landing", along(head, nE, STAIR_PAD_HALF_M), "terrace")
            self.road("stair_ring_e_approach", "n_ring_e", "n_stair_e_foot", 5.2, sides="wall")
            self.road("stair_ring_e_to_res", "n_stair_e_foot", "n_stair_e_head", 5.2, kind="stair", sides="wall")
            self.court("ring_landing_e", "terrace", square(pad, nE, STAIR_PAD_HALF_M))
            dL = unit((55.0 - pad[0], -25.0 - pad[1]))
            end = self.node("n_residence_court", (55.0, -25.0), "terrace")
            self.road("residence_lane", "n_ring_e_landing", "n_residence_court", 4.8, frontage="hillside_residences", plant=True)
            self.court("residence_court", "terrace", square(along(end, dL, 3.0), dL, 5.0), frontage="hillside_residences")
            self.plan["teleports"].append("n_ring_e_landing")
            self.log += [
                "- stair `stair_ring_e_to_res` moved to leave the east avenue square at the ring crossing and land on court `ring_landing_e`.",
                "- road `residence_lane` and court `residence_court` added: the hillside residences had no road in v2.4 (their doors faced the rampart walk).",
                "- stair `stair_residence_ne_entry` removed: its landing would overlap the royal avenue's terrace run; the residences are reached by the ring from either side.",
            ]
            if citadel:
                ne = self.node("n_ring_ne_bend", (30.7 * math.cos(math.radians(320)), 30.7 * math.sin(math.radians(320))), "terrace")
                self.road("ring_inner_n_ne", "n_ring_n", "n_ring_ne_bend", RING_W, frontage="hillside_residences")
                self.road("ring_inner_ne_e", "n_ring_ne_bend", "n_ring_e_landing", RING_W, frontage="hillside_residences")
                self.court("ring_bend_ne", "terrace", square(ne, unit((-ne[1], ne[0])), PAD_HALF_M))
        self.log += [
            "- road `ring_inner_avenue` is drawn as straight `ring_inner_*` roads between avenue crossings, with a square court at each bend that is not on an avenue (`ring_bend_*`), so every road end meets paving.",
            "- road `ring_rampart_walk` removed: 3.4 m wide (under the 3.5 m minimum) and it crossed levels four times with no stair. Its lots are re-seated on the avenues, the inner ring and the new courts.",
            "- city walls: only the straight stubs on each gate's anchors are drawn. The v2.4 wall arcs and 12 wall towers are not in this plan: a v3 wall starts on a gate stub anchor and is straight.",
        ]

    def frontages(self):
        pieces = {p["id"]: p for p in T.pieces_of(self.plan)}
        levels = {v: k for k, v in self.plan["levels"].items()}
        out = []
        for pid, district in list(self.frontage_roads.items()) + list(self.frontage_courts.items()):
            piece = pieces[pid]
            poly = piece["poly"]
            sign = 1.0 if T.signed_area2(poly) > 0 else -1.0
            for index, (a, b) in enumerate(T.edges_of(poly)):
                if "width" in piece and index in (1, 3):
                    continue
                d = T.sub(b, a)
                length = math.hypot(*d)
                e = (d[0] / length, d[1] / length)
                out.append({"piece": pid, "a": a, "e": e, "n": (e[1] * sign, -e[0] * sign), "len": length, "y": piece["axis"][2], "district": district})
        return out, pieces

    def obstacles(self, pieces):
        modules = T.gate_modules(self.plan)
        masses = [(m["id"], T.mass_poly(m)) for m in T.all_masses(self.plan, modules)]
        waters = [[tuple(q) for q in w["polygon"]] for w in self.plan["water"]]
        return masses, waters

    def free(self, footprint, host, pieces, masses, waters, extra=()):
        box = T.bbox(footprint)
        for pid, piece in pieces.items():
            if pid == host or T.boxes_gap(box, T.bbox(piece["poly"])) > LOT_CLEAR_M:
                continue
            if T.polys_overlap(footprint, piece["poly"]) or T.poly_gap(footprint, piece["poly"]) < LOT_CLEAR_M:
                return False
        if host and T.polys_overlap(footprint, pieces[host]["poly"]):
            return False
        for _, poly in list(masses) + list(extra):
            if T.boxes_gap(box, T.bbox(poly)) > MASS_CLEAR_M:
                continue
            if T.polys_overlap(footprint, poly) or T.poly_gap(footprint, poly) < MASS_CLEAR_M:
                return False
        for poly in waters:
            if T.boxes_gap(box, T.bbox(poly)) > WATER_CLEAR_M:
                continue
            if T.polys_overlap(footprint, poly) or T.poly_gap(footprint, poly) < WATER_CLEAR_M:
                return False
        return True

    def seat_lots(self):
        fronts, pieces = self.frontages()
        masses, waters = self.obstacles(pieces)
        lots = [l for l in self.v2["building_lots"] if l["district"] in self.districts]
        lots.sort(key=lambda l: -l["size"][0] * l["size"][2])
        for lot in lots:
            w, h, depth = lot["size"]
            want = (lot["x"], lot["z"])
            options = []
            for f in fronts:
                if abs(f["y"] - lot["y"]) > 0.01 or f["len"] < w:
                    continue
                steps = int((f["len"] - w) / 0.5)
                for k in range(steps + 1):
                    p0 = along(f["a"], f["e"], k * 0.5)
                    p1 = along(p0, f["e"], w)
                    fp = [p0, p1, along(p1, f["n"], depth), along(p0, f["n"], depth)]
                    moved = math.hypot(*T.sub(T.centroid(fp), want))
                    if moved <= MAX_LOT_MOVE_M:
                        options.append((moved + (0.0 if f["district"] == lot["district"] else 12.0), moved, f["piece"], fp))
            options.sort(key=lambda o: o[0])
            seat = next((o for o in options if self.free(o[3], o[2], pieces, masses, waters)), None)
            if not seat:
                why = "no dry frontage at the 3.2 m forecourt level" if lot["y"] == 3.2 else f"no free frontage at its level within {MAX_LOT_MOVE_M:.0f} m"
                self.lot_rows.append((lot["id"], lot["district"], "removed", why))
                continue
            _, moved, host, fp = seat
            fp = [[round(x, 3), round(z, 3)] for x, z in fp]
            self.plan["masses"].append({"id": lot["id"], "footprint": fp, "y": lot["y"], "height": h, "district": lot["district"],
                                        "source": f"v2.4 lot, re-seated flush to {host}", "door": {"edge": 0}})
            masses.append((lot["id"], [tuple(q) for q in fp]))
            self.lot_rows.append((lot["id"], lot["district"], "kept" if moved <= 3.0 else "moved", f"{moved:.1f} m, door on `{host}`"))

    def settle(self):
        for round_no in range(20):
            violations, _ = T.check(self.plan)
            changed = False
            if not violations:
                try:
                    T.bake(self.plan)
                except ValueError as refused:
                    violations = [tuple(line.strip().split(": ", 1)) for line in str(refused).splitlines()[1:]]
            for code, msg in violations:
                if code in ("ground_edge_unsupported", "rim_band"):
                    pid, index = re.search(r"(\S+) edge (\d+) ", msg).groups()
                    index = int(index)
                    road = next((r for r in self.plan["roads"] if r["id"] == pid), None)
                    if road:
                        sides = road["sides"] if isinstance(road["sides"], list) else [road["sides"], road["sides"]]
                        sides[0 if index == 0 else 1] = "wall"
                        road["sides"] = sides
                    else:
                        next(c for c in self.plan["courts"] if c["id"] == pid)["edges"][index] = "wall"
                    changed = True
                elif code == "mass_top_in_reach":
                    mid, top, at = re.match(r"mass (\S+) top ([\d.]+) is within step or jump of .* at ([\d.-]+)", msg).groups()
                    mass = next((m for m in self.plan["masses"] if m["id"] == mid), None)
                    if mass:
                        need = round(float(at) + 2.0 - mass["y"], 1)
                        if need > mass["height"]:
                            self.raised[mid] = (self.raised.get(mid, (mass["height"],))[0], need)
                            mass["height"] = need
                            changed = True
            rest = [(c, m) for c, m in violations if c not in ("ground_edge_unsupported", "rim_band", "mass_top_in_reach")]
            print(f"settle round {round_no}: {len(violations)} violation(s), {len(rest)} not settled by typing or height", flush=True)
            if not changed:
                return violations
        return violations

    def plant(self):
        _, pieces = self.frontages()
        masses, waters = self.obstacles(pieces)
        placed = []
        spec = self.plan["planting"]
        roads = {r["id"]: r for r in self.plan["roads"]}
        for rid in self.plant_roads:
            piece, road = pieces[rid], roads[rid]
            sides = road["sides"] if isinstance(road["sides"], list) else [road["sides"], road["sides"]]
            a, b = piece["axis"][0], piece["axis"][1]
            u = unit(T.sub(b, a))
            length = math.hypot(*T.sub(b, a))
            for side_index, side in enumerate(("right", "left")):
                if sides[side_index] != "ground":
                    continue
                v = piece["lateral"] if side == "left" else (-piece["lateral"][0], -piece["lateral"][1])
                at, bed_done = 3.0, False
                while at < length - 3.0:
                    want_bed = not bed_done and len(spec["beds"]) < 6
                    if not want_bed and len(spec["pits"]) >= 14:
                        break
                    run, depth = (6.0, 2.6) if want_bed else (T.PIT_M, T.PIT_M)
                    s = along(along(a, u, at), v, road["width"] / 2)
                    e = along(s, u, run)
                    fp = [s, e, along(e, v, depth), along(s, v, depth)]
                    if at + run < length - 3.0 and self.free(fp, rid, pieces, masses, waters, placed):
                        k = len(spec["beds"]) + len(spec["pits"]) + 1
                        if want_bed:
                            bid = f"bed_{rid}_{side}"
                            spec["beds"].append({"id": bid, "road": rid, "side": side, "from_m": round(at, 1), "length_m": run, "depth_m": depth})
                            spec["trees"] += [{"id": f"tree_{k}_a", "in": bid, "at": [0.2, 0.5]}, {"id": f"tree_{k}_b", "in": bid, "at": [0.8, 0.5]}]
                            bed_done = True
                        else:
                            pid = f"pit_{rid}_{side}_{int(at)}"
                            spec["pits"].append({"id": pid, "road": rid, "side": side, "from_m": round(at, 1)})
                            spec["trees"].append({"id": f"tree_{k}", "in": pid})
                        placed.append((rid, fp))
                        at += run + 13.0
                    else:
                        at += 1.0

    def walks(self):
        slice_plan = json.loads(SLICE.read_text())
        _, pieces = self.frontages()
        masses, _ = self.obstacles(pieces)
        beds, trees = T.planting_of(self.plan, list(pieces.values()))
        blockers = [poly for mid, poly in masses if mid.startswith("Lot_")] + [item["poly"] for item in beds + trees]
        for walk in slice_plan["ground_walks"]:
            pts = [tuple(q) for q in walk["pts"]]
            clear = all(T.seg_dist(c, a, b) > 1.0 for a, b in zip(pts, pts[1:]) for poly in blockers if poly for c in poly) and \
                not any(hit and 0.0 <= hit[0] <= 1.0 and 0.0 <= hit[1] <= 1.0 for a, b in zip(pts, pts[1:]) for poly in blockers if poly
                        for hit in (T.seg_hit(a, b, c, d) for c, d in T.edges_of(poly)))
            if clear:
                self.plan["ground_walks"].append(walk)
            else:
                self.log.append(f"- ground walk `{walk['id']}` removed: a re-seated lot, bed or tree stands within 1.0 m of its line.")

    def write(self, violations):
        OUT.write_text(json.dumps(self.plan, indent=1) + "\n")
        rows = sorted(self.lot_rows)
        count = {k: sum(1 for r in rows if r[2] == k) for k in ("kept", "moved", "removed")}
        spec = self.plan["planting"]
        text = ["# Maro Bell v3 town plan: what changed from v2.4", "",
                f"Plan: `game-client/assets/data/towns/maro_bell_v3_town.json`. Written by `tools/town_pipeline_v3/author_maro_town.py`. Districts drawn: {', '.join(self.districts)}.", "",
                f"Counts: {len(self.plan['roads'])} roads ({sum(1 for r in self.plan['roads'] if r['kind'] == 'stair')} stairs, {sum(1 for r in self.plan['roads'] if r['kind'] == 'ramp')} ramps), "
                f"{len(self.plan['courts'])} courts, {len(self.plan['gates'])} gates, {len(self.plan['masses']) - 1} lots "
                f"({count['kept']} within 3 m of their v2.4 place, {count['moved']} moved, {count['removed']} removed), "
                f"{len(spec['beds'])} beds, {len(spec['pits'])} tree pits, {len(spec['trees'])} trees. No stalls.", "",
                "## Roads, courts, stairs, water", ""] + self.log + ["",
                "## Lots", "", "Every lot is seated flush on a road side or court edge at its own level, door on that edge, at the free place nearest its v2.4 centre "
                f"({LOT_CLEAR_M} m clear of other paving, {MASS_CLEAR_M} m of other masses, {WATER_CLEAR_M} m of water).", "",
                "| Lot | District | Result | Detail |", "|---|---|---|---|"] + [f"| `{a}` | {b} | {c} | {d} |" for a, b, c, d in rows]
        if self.raised:
            text += ["", "## Heights raised", "", "A roof within 8 m of a higher walk must be out of jump reach of it.", ""] + \
                [f"- `{mid}`: {old} m to {new} m" for mid, (old, new) in sorted(self.raised.items())]
        LOG.write_text("\n".join(text) + "\n")
        print(f"wrote {OUT.name}: {len(self.plan['roads'])} roads, {len(self.plan['courts'])} courts, lots {count}, "
              f"beds {len(spec['beds'])}, pits {len(spec['pits'])}, trees {len(spec['trees'])}, violations {len(violations)}")
        for code, msg in violations[:40]:
            print(f"  {code}: {msg}")

    def build(self):
        self.raised = {}
        self.base()
        u = self.plaza()
        self.rivers()
        dW, dE = self.lower_town(u)
        self.terraces(u, dW, dE)
        self.seat_lots()
        self.settle()
        self.plant()
        self.walks()
        violations = self.settle()
        self.write(violations)
        return 1 if violations else 0


def main(argv):
    districts = next((a.split("=", 1)[1].split(",") for a in argv[1:] if a.startswith("--districts=")), ALL_DISTRICTS)
    return Town([d for d in ALL_DISTRICTS if d in districts]).build()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
