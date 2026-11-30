#!/usr/bin/env python3
import copy
import json
import math
import os
import re
import time
import unittest
from pathlib import Path

import town_v3

ROOT = Path(__file__).resolve().parents[2]
PLAN_NAME = os.environ.get("TOWN_V3_PLAN", "maro_bell_v3_slice")
PLAN_PATH = ROOT / f"game-client/assets/data/towns/{PLAN_NAME}.json"
BAKED_PATH = ROOT / f"game-client/assets/data/towns/{PLAN_NAME}.baked.json"
FIXTURES = {
    "maro_bell_v3_slice": {
        "only_stair": "stair_craft_nw_entry", "walk_line_lot": "Lot_Guild_Guard_W", "into_walk_line": (-4.0, -1.8),
        "low_roof": "roof_microcase_lower_house", "bed": "bed_guild_courtyard", "bed_into_court_m": 45.0, "bed_under_house_m": 34.0,
        "pit_tree": "tree_avenue_guard", "bed_tree": "tree_guild_south", "to_centreline": (-4.2, -1.9), "off_bed": (5.0, 2.2),
        "sit_rim": "central_compass_plaza", "check_s": 1.0, "bridge": "bridge_south_main",
        "freeform": ("fx_street_south", "fx_street_north"), "walled_court": "fx_yard", "chord_walls": "fx_street_north",
        "joins": {"freeform": "n_fx_bend", "court": "n_fx_plaza_e", "straight": "n_fx_join"},
    },
    "maro_bell_v3_town": {
        "only_stair": "stair_dock_south", "walk_line_lot": "Lot_Guild_Hall_Hero", "into_walk_line": (4.0, 1.8),
        "low_roof": "Lot_Market_Bakery_In1", "bed": "bed_avenue_east_gate_road_right", "bed_into_court_m": 0.0, "bed_under_house_m": 32.0,
        "pit_tree": "tree_2", "bed_tree": "tree_1_a", "to_centreline": (-0.29, 4.19), "off_bed": (0.38, -5.39),
        "sit_rim": "central_compass_plaza_w", "check_s": 5.0, "bridge": "bridge_south_main",
        "walled_court": "terrace_landing_nw", "chord_walls": "central_compass_plaza_w",
    },
}
FIX = FIXTURES[PLAN_NAME]


def by_id(items, item_id):
    return next(i for i in items if i["id"] == item_id)


def untype_an_edge(p):
    by_id(p["courts"], "south_bridge_forecourt")["edges"][3] = None


def unknown_edge_type(p):
    by_id(p["roads"], "bridge_south_main")["sides"] = "fence"


def road_into_nothing(p):
    p["nodes"].append({"id": "n_dead_end", "x": -60.0, "z": 40.0, "level": "town_lower", "kind": "junction"})
    p["roads"].append({"id": "alley_to_nowhere", "from": "n_main_gate", "to": "n_dead_end", "width": 4.0, "kind": "road", "sides": "wall"})


def court_left_open_to_the_void(p):
    by_id(p["courts"], "terrace_landing_nw")["edges"][1] = "open"


def delete_the_stair(p):
    p["roads"] = [r for r in p["roads"] if r["id"] != FIX["only_stair"]]


def stair_downgraded_to_plain_road(p):
    by_id(p["roads"], "stair_craft_nw_entry")["kind"] = "road"


def narrow_the_avenue(p):
    by_id(p["roads"], "avenue_south_main_gate")["width"] = 3.0


def mass_in_the_walk_line(p):
    mass = by_id(p["masses"], FIX["walk_line_lot"])
    dx, dz = FIX["into_walk_line"]
    mass["footprint"] = [[x + dx, z + dz] for x, z in mass["footprint"]]


def lower_floor_under_the_terrace(p):
    terrace = by_id(p["courts"], "terrace_landing_nw")
    p["courts"].append({"id": "lower_sheet_under_terrace", "level": "town_lower", "polygon": terrace["polygon"], "edges": ["wall"] * 4})


def low_roof_beside_the_terrace(p):
    by_id(p["masses"], FIX["low_roof"])["height"] = 3.8


def shore_with_no_wading_floor(p):
    p["courts"] = [c for c in p["courts"] if c["id"] != "river_wade_north"]


def detach_city_wall_from_its_anchor(p):
    by_id(p["city_walls"], "Wall_South_Main_E")["anchor"] = [-15.53, 57.28]


def widen_bridge_past_the_gate_opening(p):
    by_id(p["roads"], "bridge_south_main")["width"] = 9.0


def lower_the_gate_lintel_to_head_height(p):
    by_id(p["gates"], "Gate_South_Main")["lintel_clear_m"] = 2.0


def door_on_the_back_wall(p):
    by_id(p["masses"], "Lot_Guild_Guard_W")["door"] = {"edge": 2}


def house_without_a_door(p):
    del by_id(p["masses"], "Lot_Guild_Tavern_In1")["door"]


def reopen_the_slot_between_bridge_and_wade(p):
    wade = by_id(p["courts"], "river_wade_north")
    wade["polygon"][0], wade["polygon"][1] = [-32.57, 83.56], [-27.67, 72.61]


def ground_edge_over_the_river_drop(p):
    by_id(p["courts"], "south_bridge_forecourt")["edges"][1] = "ground"


def bed_run_into_the_plaza_court(p):
    by_id(p["planting"]["beds"], FIX["bed"])["from_m"] = FIX["bed_into_court_m"]


def bed_under_a_house(p):
    by_id(p["planting"]["beds"], FIX["bed"])["from_m"] = FIX["bed_under_house_m"]


def tree_with_no_bed_or_pit(p):
    by_id(p["planting"]["trees"], FIX["pit_tree"])["in"] = "the_avenue"


def kerb_at_the_old_034(p):
    contract = p["scale_contract"]
    contract["height_ratios"]["bed_kerb"] = 0.34 / contract["player_reference_height_m"]


def kerb_over_a_tenth_of_the_player(p):
    p["scale_contract"]["height_ratios"]["bed_kerb"] = 0.12


def gate_wall_below_head_height(p):
    p["scale_contract"]["height_ratios"]["above_head_wall"] = 1.5


def rotate(points, deg, about):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    for q in points:
        dx, dz = q[0] - about[0], q[2] - about[1]
        q[0], q[2] = about[0] + dx * c - dz * s, about[1] + dx * s + dz * c


def solid(b, solid_id):
    return by_id(b["solids"], solid_id)


def shift_city_wall_off_its_anchor(b):
    for q in solid(b, "mass__Wall_South_Main_E")["top"]:
        q[0] += 1.0


def raise_terrain_over_the_bridge_deck(b):
    g = b["ground"]
    for j, row in enumerate(g["h"]):
        for i, h in enumerate(row):
            if h is not None and abs(g["x0"] + i * g["cell"] + 31.0) < 5 and abs(g["z0"] + j * g["cell"] - 69.0) < 5:
                row[i] = h + 1.5


def sink_ground_beside_the_forecourt(b):
    g = b["ground"]
    for j, row in enumerate(g["h"]):
        for i, h in enumerate(row):
            if h is not None and g["x0"] + i * g["cell"] < -44.0 and abs(g["z0"] + j * g["cell"] - 82.0) < 6:
                row[i] = h - 0.5


def tree_on_the_avenue_centreline(b):
    for q in solid(b, "tree__" + FIX["bed_tree"])["top"]:
        q[0], q[2] = q[0] + FIX["to_centreline"][0], q[2] + FIX["to_centreline"][1]


def tree_off_its_bed_onto_the_ground(b):
    for q in solid(b, "tree__" + FIX["bed_tree"])["top"]:
        q[0], q[2] = q[0] + FIX["off_bed"][0], q[2] + FIX["off_bed"][1]


def rotate_bed_off_the_road_tangent(b):
    top = solid(b, "bed__" + FIX["bed"])["top"]
    rotate(top, 20.0, town_v3.centroid([(q[0], q[2]) for q in top]))


def bridge_wider_than_the_gate_opening(b):
    for q in solid(b, "walk__bridge_south_main")["top"]:
        q[0], q[2] = q[0] + 0.913, q[2] + 0.409


def node_with_no_plan_id(b):
    solid(b, "tree__" + FIX["pit_tree"])["plan_id"] = "placed_by_hand"


def remove_the_barrier_above_a_bridge_parapet(b):
    gone = next(s for s in b["solids"] if s["kind"] == "barrier" and s["plan_id"] == "bridge_south_main")
    b["solids"].remove(gone)


def lower_a_barrier_into_jump_reach(b):
    barrier = next(s for s in b["solids"] if s["kind"] == "barrier" and s["plan_id"] == "terrace_landing_nw")
    for q in barrier["top"]:
        q[1] = barrier["bottom_y"] + 0.4


def invisible_barrier_standing_alone(b):
    wall = next(s for s in b["solids"] if s["kind"] == "wall" and s["plan_id"] == "bridge_south_main")
    b["solids"].remove(wall)


def fill_the_ground_back_in_under_the_structures(b):
    b["ground"]["holes"] = b["ground"]["holes"][1:]


def flat_topped_wall_on_the_stair_slope(b):
    wall = next(s for s in b["solids"] if s["kind"] == "wall" and s["plan_id"] == "stair_craft_nw_entry")
    high = max(q[1] for q in wall["top"])
    for q in wall["top"]:
        q[1] = high


def railing_skirt_hanging_below_the_terrace_rim(b):
    wall = next(s for s in b["solids"] if s["kind"] == "wall" and s["plan_id"] == "terrace_landing_nw")
    wall["bottom"] = [y - 0.5 for y in wall["bottom"]]


def railing_with_no_retaining_face_under_it(b):
    gone = next(s for s in b["solids"] if s["kind"] == "retaining" and s["plan_id"] == "bridge_south_main")
    b["solids"].remove(gone)


def readd_the_retaining_face_against_the_bridge_deck(b):
    face = next(s for s in b["solids"] if s["kind"] == "retaining" and s["plan_id"] == FIX["bridge"] and "faces" in s)
    del face["faces"]


def railing_drawn_twice(b):
    wall = next(s for s in b["solids"] if s["kind"] == "wall")
    b["solids"].append({**copy.deepcopy(wall), "id": wall["id"] + "__copy"})


def remove_a_ground_edge_barrier(b):
    gone = next(s for s in b["solids"] if s.get("of") == "ground")
    b["solids"].remove(gone)


def punch_a_hole_in_the_ground_inside_the_town(b):
    plan = json.loads(PLAN_PATH.read_text())
    modules = town_v3.gate_modules(plan)
    hull = town_v3.town_hull(town_v3.pieces_of(plan), modules, town_v3.all_masses(plan, modules))
    g = b["ground"]
    for j in range(1, g["nz"] - 1):
        for i in range(1, g["nx"] - 1):
            p = (g["x0"] + (i + 0.5) * g["cell"], g["z0"] + (j + 0.5) * g["cell"])
            if g["h"][j][i] is not None and town_v3.boundary_dist(p, hull) > 2 * g["cell"] and town_v3.inside(p, hull) and not town_v3.in_hole(g, p):
                g["h"][j][i] = None
                return


def _square_the_end(wall):
    top = wall["top"]
    a, b =(top[0][0], top[0][2]), (top[1][0], top[1][2])
    d = town_v3.unit(town_v3.sub(b, a))
    n = (d[1], -d[0]) if town_v3.cross(d, town_v3.sub((top[3][0], top[3][2]), a)) < 0 else (-d[1], d[0])
    for inner, outer in ((0, 3), (1, 2)):
        top[outer][0] = top[inner][0] + n[0] * town_v3.WALL_THICK_M
        top[outer][2] = top[inner][2] + n[1] * town_v3.WALL_THICK_M


def square_the_corner_of_the_walled_court(b):
    _square_the_end(next(s for s in b["solids"] if s["kind"] == "wall" and s["plan_id"] == FIX["walled_court"]))


def square_the_chords_round_the_bend(b):
    for s in b["solids"]:
        if s["kind"] == "wall" and s["plan_id"] == FIX["chord_walls"]:
            _square_the_end(s)


def leave_a_wall_stub_where_a_run_is_cut(b):
    top = next(s for s in b["solids"] if s["kind"] == "wall" and s["plan_id"] == FIX["walled_court"])["top"]
    scale = 0.1 / math.dist((top[1][0], top[1][2]), (top[0][0], top[0][2]))
    for inner, outer in ((1, 0), (2, 3)):
        for k in (0, 2):
            top[inner][k] = top[outer][k] + (top[inner][k] - top[outer][k]) * scale


def _court_wall(b):
    return next(s for s in b["solids"] if s["kind"] == "wall" and s["plan_id"] == FIX["walled_court"])


def collapse_the_outer_face_of_a_wall(b):
    top = _court_wall(b)["top"]
    top[3] = list(top[2])


def run_the_outer_face_of_a_wall_backwards(b):
    top = _court_wall(b)["top"]
    top[2], top[3] = top[3], top[2]


def remove_a_wall_with_its_retaining_face_and_barrier(b):
    wall = _court_wall(b)["id"]
    b["solids"] = [s for s in b["solids"] if wall not in (s["id"], s.get("of"))]


def open_a_2mm_gap_between_two_walls(b):
    top = _court_wall(b)["top"]
    d = town_v3.unit(town_v3.sub((top[1][0], top[1][2]), (top[0][0], top[0][2])))
    for q in top:
        q[0], q[2] = q[0] - 0.002 * d[0], q[2] - 0.002 * d[1]


def _step_post(b):
    kinds = {s["id"]: s["height_kind"] for s in b["solids"] if s["kind"] == "wall"}
    return next(s for s in b["solids"] if s["kind"] == "post" and len({kinds[j] for j in s["joins"]}) > 1)


def remove_a_newel_post(b):
    post = _step_post(b)["id"]
    b["solids"] = [s for s in b["solids"] if post not in (s["id"], s.get("of"))]


def lower_a_newel_post_below_the_step(b):
    for q in _step_post(b)["top"]:
        q[1] -= 0.1


def _slide_onto_the_deck(solid, wall, metres):
    top = wall["top"]
    inward = town_v3.unit(town_v3.sub((top[0][0], top[0][2]), (top[-1][0], top[-1][2])))
    for q in solid["top"]:
        q[0], q[2] = q[0] + metres * inward[0], q[2] + metres * inward[1]


def push_a_court_wall_onto_its_deck(b):
    wall = _court_wall(b)
    _slide_onto_the_deck(wall, copy.deepcopy(wall), 0.1)


def slide_a_newel_post_onto_the_deck(b):
    post = _step_post(b)
    walls = {s["id"]: s for s in b["solids"] if s["kind"] == "wall"}
    _slide_onto_the_deck(post, walls[post["joins"][0]], 0.3)


def flatten_a_mass_top_onto_a_line(b):
    top = next(s for s in b["solids"] if s["kind"] == "mass")["top"]
    for q in top:
        q[2] = top[0][2]


BAKE_MUTATIONS = [
    (collapse_the_outer_face_of_a_wall, "wall_stub"),
    (run_the_outer_face_of_a_wall_backwards, "wall_stub"),
    (remove_a_wall_with_its_retaining_face_and_barrier, "wall_run_uncovered"),
    (open_a_2mm_gap_between_two_walls, "wall_run_uncovered"),
    (remove_a_newel_post, "wall_step_unposted"),
    (lower_a_newel_post_below_the_step, "railing_above_adjacent_walk"),
    (push_a_court_wall_onto_its_deck, "wall_on_deck"),
    (slide_a_newel_post_onto_the_deck, "wall_on_deck"),
    (flatten_a_mass_top_onto_a_line, "solid_cap_open"),
    (square_the_corner_of_the_walled_court, "wall_joint_unmitred"),
    (square_the_chords_round_the_bend, "wall_joint_unmitred"),
    (leave_a_wall_stub_where_a_run_is_cut, "wall_run_uncovered"),
    (remove_a_ground_edge_barrier, "ground_edge_open"),
    (punch_a_hole_in_the_ground_inside_the_town, "ground_hole_inside_town"),
    (readd_the_retaining_face_against_the_bridge_deck, "coplanar_overlap"),
    (railing_drawn_twice, "coplanar_overlap"),
    (flat_topped_wall_on_the_stair_slope, "railing_above_adjacent_walk"),
    (railing_skirt_hanging_below_the_terrace_rim, "railing_above_adjacent_walk"),
    (railing_with_no_retaining_face_under_it, "railing_above_adjacent_walk"),
    (remove_the_barrier_above_a_bridge_parapet, "wall_top_standable"),
    (lower_a_barrier_into_jump_reach, "barrier_top_in_reach"),
    (invisible_barrier_standing_alone, "barrier_without_wall"),
    (fill_the_ground_back_in_under_the_structures, "ground_under_structure"),
    (shift_city_wall_off_its_anchor, "wall_off_anchor"),
    (bridge_wider_than_the_gate_opening, "bridge_outside_opening"),
    (raise_terrain_over_the_bridge_deck, "terrain_above_deck"),
    (sink_ground_beside_the_forecourt, "rim_band"),
    (tree_on_the_avenue_centreline, "planting_in_corridor"),
    (tree_off_its_bed_onto_the_ground, "tree_outside_bed"),
    (rotate_bed_off_the_road_tangent, "bed_off_tangent"),
    (node_with_no_plan_id, "untraced_node"),
]

MUTATIONS = [
    (detach_city_wall_from_its_anchor, "wall_unanchored"),
    (widen_bridge_past_the_gate_opening, "gate_opening_exceeded"),
    (lower_the_gate_lintel_to_head_height, "mass_on_walkway"),
    (door_on_the_back_wall, "door_not_on_road"),
    (house_without_a_door, "door_not_on_road"),
    (reopen_the_slot_between_bridge_and_wade, "narrow_gap"),
    (ground_edge_over_the_river_drop, "ground_edge_unsupported"),
    (bed_run_into_the_plaza_court, "planting_in_corridor"),
    (bed_under_a_house, "planting_in_corridor"),
    (tree_with_no_bed_or_pit, "planting_misplaced"),
    (kerb_at_the_old_034, "kerb_not_steppable"),
    (kerb_over_a_tenth_of_the_player, "scale_ratio_out_of_range"),
    (gate_wall_below_head_height, "scale_ratio_out_of_range"),
    (untype_an_edge, "edge_untyped"),
    (unknown_edge_type, "edge_untyped"),
    (road_into_nothing, "road_end_unterminated"),
    (road_into_nothing, "open_edge_uncovered"),
    (court_left_open_to_the_void, "open_edge_uncovered"),
    (delete_the_stair, "unreachable_piece"),
    (stair_downgraded_to_plain_road, "level_change_without_stair"),
    (narrow_the_avenue, "corridor_too_narrow"),
    (mass_in_the_walk_line, "corridor_too_narrow"),
    (mass_in_the_walk_line, "mass_on_walkway"),
    (lower_floor_under_the_terrace, "tier_overlap"),
    (low_roof_beside_the_terrace, "mass_top_in_reach"),
    (shore_with_no_wading_floor, "shore_without_exit"),
]


class SlicePlanContract(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN_PATH.read_text())

    def test_slice_plan_has_no_violation_and_checks_in_under_a_second(self):
        started = time.perf_counter()
        violations, _ = town_v3.check(self.plan)
        self.assertEqual(violations, [])
        self.assertLess(time.perf_counter() - started, FIX["check_s"])

    def test_every_boundary_edge_resolves_to_one_of_the_four_types(self):
        baked = town_v3.bake(self.plan)
        self.assertTrue(baked["boundary"])
        self.assertEqual({b["type"] for b in baked["boundary"]}, {"wall", "stair", "shore_with_exit", "drop_with_recovery", "ground"})

    def test_each_mutation_turns_its_rule_red_and_the_generator_refuses_it(self):
        for mutate, code in MUTATIONS:
            with self.subTest(mutation=mutate.__name__, rule=code):
                plan = copy.deepcopy(self.plan)
                mutate(plan)
                violations, _ = town_v3.check(plan)
                self.assertIn(code, {c for c, _ in violations})
                with self.assertRaises(ValueError):
                    town_v3.bake(plan)

    def test_committed_bake_matches_the_plan(self):
        self.assertEqual(BAKED_PATH.read_text(), town_v3.dumps(town_v3.bake(self.plan)))

    def test_no_wall_or_mass_top_is_within_jump_reach_of_a_walk_surface(self):
        reach_up = town_v3.JUMP_APEX_M + self.plan["scale_contract"]["max_step_up_m"]
        pieces = town_v3.pieces_of(self.plan)
        blockers = [s for s in town_v3.bake(self.plan)["solids"] if s["kind"] in ("barrier", "mass")]
        self.assertTrue(blockers)
        for solid in blockers:
            footprint = [(x, z) for x, _, z in solid["top"]]
            lowest_top = min(y for _, y, _ in solid["top"])
            for piece in pieces:
                if town_v3.poly_gap(footprint, piece["poly"]) < town_v3.ROOF_REACH_M:
                    with self.subTest(solid=solid["id"], piece=piece["id"]):
                        self.assertGreater(lowest_top, max(piece["axis"][2], piece["axis"][3]) + reach_up)

    def test_corridor_walls_are_human_scale_and_an_invisible_barrier_occupies_every_wall_top(self):
        baked = town_v3.bake(self.plan)
        walls = [s for s in baked["solids"] if s["kind"] in ("wall", "post")]
        barriers = {s["of"]: s for s in baked["solids"] if s["kind"] == "barrier" and s["of"] != "ground"}
        gates = {g["id"] for g in self.plan["gates"]}
        self.assertTrue(walls)
        self.assertEqual(len(barriers), len(walls))
        for wall in walls:
            with self.subTest(wall=wall["id"]):
                self.assertEqual(wall["height_kind"] == "above_head_wall", wall["plan_id"] in gates)
                barrier = barriers[wall["id"]]
                self.assertEqual(barrier["edge"], wall["edge"])
                self.assertEqual(barrier["plan_id"], wall["plan_id"])
                self.assertEqual([(x, z) for x, _, z in barrier["top"]], [(x, z) for x, _, z in wall["top"]])
                self.assertLessEqual(barrier["bottom_y"], min(y for _, y, _ in wall["top"]))

    def test_a_wall_is_drawn_from_its_deck_up_and_a_retaining_face_carries_it(self):
        baked = town_v3.bake(self.plan)
        walls = [s for s in baked["solids"] if s["kind"] == "wall"]
        faces = {s["of"]: s for s in baked["solids"] if s["kind"] == "retaining"}
        self.assertEqual(set(faces), {s["id"] for s in baked["solids"] if s["kind"] in ("wall", "post")})
        sloped = [w for w in walls if abs(w["top"][0][1] - w["top"][1][1]) > 1.0]
        self.assertGreaterEqual(len(sloped), 6)
        for wall in walls:
            with self.subTest(wall=wall["id"]):
                seen = self._metres(wall["height_kind"])
                for top, low, deck, face in zip(wall["top"], wall["bottom"], self._deck_ys(wall), faces[wall["id"]]["top"]):
                    self.assertAlmostEqual(top[1] - low, seen, delta=0.002)
                    self.assertAlmostEqual(low, deck, delta=0.002)
                    self.assertEqual(face, [top[0], low, top[2]])

    def test_a_sightline_ray_crosses_every_wall_lower_than_the_eye(self):
        baked = town_v3.bake(self.plan)
        sight = baked["tests"]["sightlines"]
        reference = self.plan["scale_contract"]["player_reference_height_m"]
        self.assertAlmostEqual(sight["eye_m"], town_v3.EYE_RATIO * reference, delta=0.002)
        self.assertEqual(sorted(sight["kinds"]), ["railing", "sit_rim"])
        low_walls = {s["id"] for s in baked["solids"] if s["kind"] == "wall" and s["height_kind"] in sight["kinds"]
                     and math.dist(s["top"][0], s["top"][1]) >= 2 * town_v3.SIGHT_END_CLEAR_M}
        self.assertGreaterEqual(len(low_walls), 35)
        self.assertEqual({r["id"].rsplit("@", 1)[0] for r in sight["rays"]}, low_walls)
        for piece in ("stair_craft_nw_entry", "shore_ramp_west", "bridge_south_main", "terrace_landing_nw"):
            self.assertGreaterEqual(sum(f"wall__{piece}__" in r["id"] for r in sight["rays"]), 4)

    def test_a_door_is_taller_than_wide_and_both_are_ratios_of_the_player(self):
        ratios = self.plan["scale_contract"]["height_ratios"]
        self.assertGreater(ratios["door"], 1.5 * ratios["door_width"])
        self.assertNotIn("DOOR_W_M", Path(town_v3.__file__).read_text())
        for reference in (self.plan["scale_contract"]["player_reference_height_m"], 1.25):
            self.plan["scale_contract"]["player_reference_height_m"] = reference
            doors = [d for d in town_v3.bake(self.plan)["decor"] if d["kind"] == "door"]
            self.assertTrue(doors)
            for door in doors:
                with self.subTest(reference=reference, door=door["id"]):
                    (ax, _, az), (bx, _, bz) = door["top"][0], door["top"][1]
                    self.assertAlmostEqual(math.hypot(bx - ax, bz - az), self._metres("door_width"), delta=0.002)
                    self.assertAlmostEqual(door["top"][0][1] - door["bottom_y"], self._metres("door"), delta=0.002)

    def _deck_ys(self, wall):
        piece = next(p for p in town_v3.pieces_of(self.plan) if p["id"] == wall["edge"].split(":")[0])
        return [town_v3.height(piece, (x, z)) for x, _, z in wall["top"]]

    def test_a_per_edge_override_sets_the_seen_height_of_that_wall_only(self):
        self.plan["parapets"]["by_edge"] = {"bridge_south_main:0": "sit_rim"}
        walls = [s for s in town_v3.bake(self.plan)["solids"] if s["kind"] == "wall" and s["plan_id"] == "bridge_south_main"]
        self.assertEqual(sorted({s["height_kind"] for s in walls}), ["railing", "sit_rim"])
        self.assertEqual(sorted({round(top[1] - base, 3) for s in walls for top, base in zip(s["top"], self._deck_ys(s))}),
                         sorted(self._metres(k) for k in ("railing", "sit_rim")))

    def _metres(self, kind):
        contract = self.plan["scale_contract"]
        return round(contract["height_ratios"][kind] * contract["player_reference_height_m"], 3)

    def test_every_seen_height_is_its_ratio_of_the_player_reference_height(self):
        for reference in (self.plan["scale_contract"]["player_reference_height_m"], 1.25):
            self.plan["scale_contract"]["player_reference_height_m"] = reference
            baked = town_v3.bake(self.plan)
            walls = [s for s in baked["solids"] if s["kind"] == "wall"]
            beds = [s for s in baked["solids"] if s["kind"] == "bed"]
            doors = [d for d in baked["decor"] if d["kind"] == "door"]
            pieces = {p["id"]: p for p in town_v3.pieces_of(self.plan)}
            self.assertTrue(walls and beds and doors)
            self.assertEqual(baked["scale"]["player_reference_height_m"], reference)
            self.assertEqual(baked["tests"]["scale"]["player_reference_height_m"], reference)
            for kind, ratio in self.plan["scale_contract"]["height_ratios"].items():
                self.assertAlmostEqual(baked["scale"]["heights_m"][kind], ratio * reference, delta=0.002)
            for wall in walls:
                with self.subTest(reference=reference, wall=wall["id"]):
                    for top, base in zip(wall["top"], self._deck_ys(wall)):
                        self.assertAlmostEqual(top[1] - base, self._metres(wall["height_kind"]), delta=0.002)
            for bed in beds:
                with self.subTest(reference=reference, bed=bed["id"]):
                    kerb = self._metres("bed_kerb") if bed["id"].startswith("bed__") else 0.0
                    self.assertAlmostEqual(bed["top"][0][1] - pieces[bed["road"]]["axis"][2], kerb, delta=0.002)
            for door in doors:
                with self.subTest(reference=reference, door=door["id"]):
                    self.assertAlmostEqual(door["top"][0][1] - door["bottom_y"], self._metres("door"), delta=0.002)
            kinds = {s["plan_id"]: s["height_kind"] for s in walls}
            self.assertEqual({kinds[k] for k in ("bridge_south_main", "stair_craft_nw_entry", "terrace_landing_nw")}, {"railing"})
            self.assertEqual(kinds[FIX["sit_rim"]], "sit_rim")

    def test_the_plan_holds_no_metre_literal_for_a_wall_kerb_or_door_height(self):
        def leaves(node):
            if isinstance(node, dict):
                for v in node.values():
                    yield from leaves(v)
            else:
                yield node
        self.assertTrue(all(isinstance(v, str) for v in leaves(self.plan["parapets"])), self.plan["parapets"])
        self.assertNotIn("kerb_height_m", self.plan["planting"])
        self.assertEqual(set(self.plan["scale_contract"]["height_ratios"]), {"railing", "sit_rim", "bed_kerb", "above_head_wall", "door", "door_width"})
        source = Path(town_v3.__file__).read_text()
        for retired in ("PARAPET_HEIGHT_M", "DOOR_H_M", "kerb_height_m"):
            self.assertNotIn(retired, source)

    def test_only_barriers_are_invisible_and_every_other_baked_kind_is_drawn(self):
        geometry = (ROOT / "game-client/src/World/TownV3Geometry.gd").read_text()
        drawn = set(re.findall(r'"(\w+)": Color', geometry.split("const SOLID_COLORS")[1].split("}")[0]))
        kinds = {s["kind"] for s in town_v3.bake(self.plan)["solids"]}
        self.assertEqual(town_v3.INVISIBLE_KINDS, ("barrier",))
        self.assertEqual(kinds - drawn, {"barrier"})
        self.assertIn("ground", drawn)

    def test_only_a_floating_mass_has_an_underside(self):
        baked = town_v3.bake(self.plan)
        floating = {f"mass__{m['id']}" for m in town_v3.all_masses(self.plan, town_v3.gate_modules(self.plan)) if m.get("floating")}
        self.assertTrue(floating)
        self.assertEqual({s["id"] for s in baked["solids"] if s.get("underside")}, floating)

    def test_no_ground_lies_under_paving_or_inside_a_mass(self):
        baked = town_v3.bake(self.plan)
        ground = baked["ground"]
        for court in (FIX["sit_rim"], "terrace_landing_nw", "south_bridge_forecourt"):
            poly = [tuple(q) for q in by_id(self.plan["courts"], court)["polygon"]]
            with self.subTest(court=court):
                self.assertIsNone(town_v3.ground_at(ground, town_v3.centroid(poly)))
        for mass in self.plan["masses"]:
            with self.subTest(mass=mass["id"]):
                self.assertIsNone(town_v3.ground_at(ground, town_v3.centroid(town_v3.mass_poly(mass))))
        self.assertGreaterEqual(len(baked["tests"]["sealed"]), 20)
        for walk in self.plan["ground_walks"]:
            for q in walk["pts"]:
                self.assertIsNotNone(town_v3.surface_at(town_v3.pieces_of(self.plan), ground, tuple(q)))

    def test_seen_equals_walkable_inputs(self):
        baked = town_v3.bake(self.plan)
        self.assertTrue(all(len(s["top"]) >= 3 and s["plan_id"] for s in baked["solids"]))
        self.assertLessEqual({m["id"] for m in self.plan["masses"]}, {s["plan_id"] for s in baked["solids"] if s["kind"] == "mass"})

    def test_baked_slice_passes_the_plan_to_bake_contract(self):
        self.assertEqual(town_v3.check_bake(self.plan, town_v3.bake(self.plan)), [])

    def test_each_bake_mutation_turns_its_plan_to_bake_rule_red(self):
        baked = json.loads(town_v3.dumps(town_v3.bake(self.plan)))
        for mutate, code in BAKE_MUTATIONS:
            with self.subTest(mutation=mutate.__name__, rule=code):
                broken = copy.deepcopy(baked)
                mutate(broken)
                self.assertIn(code, {c for c, _ in town_v3.check_bake(self.plan, broken)})

    def test_each_gate_is_one_module_and_walls_and_bridge_sit_on_its_anchors(self):
        baked = town_v3.bake(self.plan)
        for gate in self.plan["gates"]:
            parts = {s["id"] for s in baked["solids"] if s["plan_id"] == gate["id"] and s["kind"] not in ("wall", "post", "barrier", "retaining")}
            self.assertEqual(parts, {f"walk__{gate['id']}__passage"} | {f"mass__{gate['id']}__{p}" for p in ("tower_r", "tower_l", "lintel")})
            self.assertLessEqual({f"{gate['id']}:{a}" for a in ("abutment", "stub_r", "stub_l")}, set(baked["anchors"]))
            widest = max(r["width"] for r in self.plan["roads"] if gate["node"] in (r["from"], r["to"]))
            self.assertGreaterEqual(gate["opening_m"] + town_v3.EPS, widest + 2 * town_v3.WALL_THICK_M)
        walls = [s for s in baked["solids"] if "anchor" in s]
        self.assertEqual({s["plan_id"] for s in walls}, {w["id"] for w in self.plan["city_walls"]})

    def test_ground_meets_every_ground_rim_inside_the_band_and_covers_every_mass(self):
        baked = town_v3.bake(self.plan)
        ground = baked["ground"]
        rims = [b for b in baked["boundary"] if b["type"] == "ground"]
        self.assertGreaterEqual(len(rims), 8)
        self.assertTrue({"south_bridge_forecourt", "avenue_south_main_gate", "river_wade_west"} <= {b["piece"] for b in rims})
        for s in baked["solids"]:
            if s["kind"] == "mass":
                for x, _, z in s["top"]:
                    with self.subTest(mass=s["id"]):
                        self.assertTrue(any(h is not None for _, h in town_v3.ground_vertices(ground, (x, z, x, z), ground["cell"])))

    def test_no_tree_wall_or_mass_top_is_within_jump_reach_of_the_ground(self):
        reach_up = town_v3.JUMP_APEX_M + self.plan["scale_contract"]["max_step_up_m"]
        baked = town_v3.bake(self.plan)
        for s in baked["solids"]:
            if s["kind"] in ("barrier", "mass", "tree"):
                near = town_v3.ground_max_near(baked["ground"], [(x, z) for x, _, z in s["top"]], 4.0)
                with self.subTest(solid=s["id"]):
                    self.assertTrue(near is None or min(y for _, y, _ in s["top"]) > near + reach_up)


FREEFORM = FIX.get("freeform", ())


def freeform_road(p, index=0):
    return by_id(p["roads"], FREEFORM[index])


def freeform_on_a_ramp(p):
    freeform_road(p)["kind"] = "ramp"


def freeform_as_a_stair(p):
    freeform_road(p)["kind"] = "stair"


def freeform_ending_a_level_up(p):
    by_id(p["nodes"], freeform_road(p)["to"])["level"] = "terrace"


def freeform_into_the_main_gate(p):
    avenue = by_id(p["roads"], "avenue_south_main_gate")
    a, b = by_id(p["nodes"], avenue["from"]), by_id(p["nodes"], avenue["to"])
    mid = [(a["x"] + b["x"]) / 2 + 0.6, (a["z"] + b["z"]) / 2]
    avenue["centreline"] = [[a["x"], a["z"], avenue.pop("width")], mid + [6.6], [b["x"], b["z"], 6.6]]


def freeform_past_a_stub_inside_the_main_gate(p):
    avenue = by_id(p["roads"], "avenue_south_main_gate")
    for key in ("beds", "pits"):
        p["planting"][key] = [i for i in p["planting"][key] if i["road"] != avenue["id"]]
    kept = {i["id"] for key in ("beds", "pits") for i in p["planting"][key]}
    p["planting"]["trees"] = [t for t in p["planting"]["trees"] if t["in"] in kept]
    a, b = by_id(p["nodes"], avenue["from"]), by_id(p["nodes"], avenue["to"])
    d = town_v3.unit((b["x"] - a["x"], b["z"] - a["z"]))
    stub = {"id": "n_inside_the_gate", "x": a["x"] + d[0] * 0.1, "z": a["z"] + d[1] * 0.1, "level": a["level"], "kind": "junction"}
    p["nodes"].append(stub)
    w = avenue["width"]
    p["roads"].append({"id": "freeform_past_the_stub", "from": stub["id"], "to": avenue["to"], "kind": "road", "sides": avenue["sides"],
                       "centreline": [[stub["x"], stub["z"], w], [(stub["x"] + b["x"]) / 2, (stub["z"] + b["z"]) / 2, w], [b["x"], b["z"], w]]})
    avenue["to"] = stub["id"]


def freeform_with_a_repeated_end_point(p):
    pts = freeform_road(p)["centreline"]
    pts.append(list(pts[-1]))


def freeform_turning_straight_back(p):
    pts = freeform_road(p)["centreline"]
    pts[2:2] = [[30.0, -2.5, 5.6], list(pts[1])]


def freeform_looping_across_itself(p):
    freeform_road(p)["centreline"] = [[10.5, -2.0, 5.0], [16.0, -2.5, 5.6], [24.0, -3.0, 6.0], [32.0, -12.0, 6.0], [24.0, -22.0, 6.0],
                                      [14.0, -14.0, 6.0], [20.0, -2.0, 6.6], [25.0, 0.4, 7.0], [28.0, 3.0, 6.4]]


def freeform_ending_alone_at_a_door(p):
    nid = FIX["joins"]["straight"]
    by_id(p["nodes"], nid)["kind"] = "door"
    p["roads"] = [r for r in p["roads"] if "centreline" in r or nid not in (r["from"], r["to"])]


def freeform_with_a_tree_pit(p):
    p["planting"]["pits"].append({"id": "pit_on_the_curve", "road": FREEFORM[0], "side": "left", "from_m": 6.0})


def freeform_starting_off_its_node(p):
    freeform_road(p)["centreline"][0][0] += 0.5


def freeform_bent_tighter_than_its_width(p):
    pts = freeform_road(p)["centreline"]
    pts[2][1] -= 6.0


def freeform_join_turned(p):
    freeform_road(p, 1)["centreline"][1][1] += 0.4


def freeform_join_wider(p):
    freeform_road(p, 1)["centreline"][0][2] += 0.2


FREEFORM_MUTATIONS = [
    (freeform_on_a_ramp, "freeform_not_flat"),
    (freeform_as_a_stair, "freeform_not_flat"),
    (freeform_ending_a_level_up, "freeform_not_flat"),
    (freeform_into_the_main_gate, "freeform_into_gate"),
    (freeform_past_a_stub_inside_the_main_gate, "freeform_into_gate"),
    (freeform_with_a_repeated_end_point, "freeform_zero_span"),
    (freeform_turning_straight_back, "freeform_zero_span"),
    (freeform_looping_across_itself, "freeform_outline_crosses"),
    (freeform_ending_alone_at_a_door, "freeform_end_unterminated"),
    (freeform_with_a_tree_pit, "freeform_with_planting"),
    (freeform_starting_off_its_node, "freeform_off_node"),
    (freeform_bent_tighter_than_its_width, "freeform_too_bent"),
    (freeform_join_turned, "freeform_join_mismatch"),
    (freeform_join_wider, "freeform_join_mismatch"),
]


def collision_moved_past_the_drawn_edge(b):
    walk = solid(b, f"walk__{FREEFORM[0]}")
    a, c = walk["top"][3], walk["top"][4]
    walk["top"][3] = [a[0] + (c[2] - a[2]) * 0.1, a[1], a[2] - (c[0] - a[0]) * 0.1]


def mass_on_the_bend(piece, inner, near_m, half_m=2.0, depth_m=6.0):
    line = piece["line"]
    k = max(range(1, len(line) - 1), key=lambda i: abs(town_v3.cross(line[i - 1][3:], line[i + 1][3:])))
    turn = 1.0 if town_v3.cross(line[k - 1][3:], line[k + 1][3:]) > 0 else -1.0
    side = turn if inner else -turn

    def reach(step):
        i, run = k, 0.0
        while run < half_m:
            run += math.dist(line[i][:2], line[i + step][:2])
            i += step
        return i

    def edge(i, extra):
        x, z, w, tx, tz = line[i]
        return town_v3.add((x, z), (-tz * side, tx * side), w / 2 + extra)

    front = [edge(reach(-1), near_m), edge(reach(1), near_m)]
    out = (-line[k][4] * side, line[k][3] * side)
    corners = front + [town_v3.add(front[1], out, depth_m), town_v3.add(front[0], out, depth_m)]
    return {"id": "Lot_Test_Curve", "footprint": [list(q) for q in corners], "y": 5.2, "height": 9.0, "door": {"edge": 0}}


@unittest.skipUnless(FREEFORM, "plan has no free-form fixture street")
class FreeformRoad(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN_PATH.read_text())
        self.pieces = {p["id"]: p for p in town_v3.pieces_of(self.plan)}

    def test_each_freeform_road_bakes_one_walk_solid_with_no_overlap_and_no_joint_pad(self):
        baked = town_v3.bake(self.plan)
        nodes = {n["id"]: n for n in self.plan["nodes"]}
        courts = [p for p in self.pieces.values() if p["kind"] == "court"]
        for rid in FREEFORM:
            with self.subTest(road=rid):
                walks = [s for s in baked["solids"] if s["plan_id"] == rid and s["kind"] == "walk"]
                self.assertEqual(len(walks), 1)
                top = [(q[0], q[2]) for q in walks[0]["top"]]
                edges = list(town_v3.edges_of(top))
                crossings = [(i, k) for i in range(len(edges)) for k in range(i + 2, len(edges))
                             if (k + 1) % len(edges) != i and (hit := town_v3.seg_hit(*edges[i], *edges[k])) and all(1e-9 < h < 1 - 1e-9 for h in hit)]
                self.assertEqual(crossings, [])
                right, left = self.pieces[rid]["fine"]
                strip = [t for k in range(len(right) - 1) for t in ((right[k], right[k + 1], left[k + 1]), (right[k], left[k + 1], left[k]))]
                areas = [town_v3.signed_area2(t) / 2 for t in strip]
                self.assertTrue(all(a > 0 for a in areas) or all(a < 0 for a in areas))
                self.assertAlmostEqual(sum(abs(a) for a in areas), abs(town_v3.signed_area2(right + left[::-1])) / 2, places=6)
        for nid in (FIX["joins"]["freeform"], FIX["joins"]["straight"]):
            p = town_v3._node_xz(nodes[nid])
            self.assertFalse(any(town_v3.inside(p, c["poly"]) for c in courts), f"{nid} sits on a pad")

    def test_chord_tolerances_hold_and_loosening_either_is_refused(self):
        baked = town_v3.bake(self.plan)
        for rid in FREEFORM:
            piece = self.pieces[rid]
            true = list(town_v3.freeform_edges(town_v3.freeform_line(by_id(self.plan["roads"], rid)["centreline"], 400)).values())
            top = [(q[0], q[2]) for q in solid(baked, f"walk__{rid}")["top"]]
            sides = [[a, b] for k, (a, b) in enumerate(town_v3.edges_of(top)) if piece["edges"][k] != town_v3.OPEN]
            collide = max(min(town_v3.seg_dist(p, a, b) for a, b in sides) for c in true for p in c[::4])
            drawn = max(min(town_v3.seg_dist(p, a, b) for f in piece["fine"] for a, b in zip(f, f[1:])) for c in true for p in c[::4])
            print(f"\n{rid}: collision chord error {collide:.4f} m, drawn chord error {drawn:.4f} m", end="")
            self.assertLessEqual(collide, 0.05)
            self.assertLessEqual(drawn, 0.01)
        for name, loose in (("COLLIDE_CHORD_M", 0.15), ("DRAW_CHORD_M", 0.03)):
            with self.subTest(loosened=name):
                kept = getattr(town_v3, name)
                setattr(town_v3, name, loose)
                try:
                    with self.assertRaisesRegex(ValueError, "chord_error_exceeded"):
                        town_v3.bake(self.plan)
                finally:
                    setattr(town_v3, name, kept)

    def test_collision_moved_past_the_drawn_edge_is_refused(self):
        baked = json.loads(town_v3.dumps(town_v3.bake(self.plan)))
        collision_moved_past_the_drawn_edge(baked)
        self.assertIn("collision_past_drawn_edge", {c for c, _ in town_v3.check_bake(self.plan, baked)})

    def test_the_bake_contract_measures_the_baked_drawn_faces(self):
        baked = json.loads(town_v3.dumps(town_v3.bake(self.plan)))
        y = solid(baked, f"walk__{FREEFORM[0]}")["top"][0][1]
        for name, codes in (("every face deleted", {"chord_error_exceeded", "collision_past_drawn_edge"}),
                            ("two top faces deleted mid-road", {"chord_error_exceeded"})):
            with self.subTest(mutation=name):
                broken = copy.deepcopy(baked)
                walk = solid(broken, f"walk__{FREEFORM[0]}")
                if name == "every face deleted":
                    del walk["faces"]
                else:
                    tops = [k for k, f in enumerate(walk["faces"]) if f[1] == f[4] == f[7] == y]
                    mid = tops[len(tops) // 2 & ~1]
                    del walk["faces"][mid:mid + 2]
                self.assertLessEqual(codes, {c for c, _ in town_v3.check_bake(self.plan, broken)})

    def test_clear_lane_follows_the_centreline(self):
        for name, inner, near_m, red in (("outer edge, 2 m in", False, -2.0, True), ("flush to the inner edge", True, 0.03, False)):
            with self.subTest(mass=name):
                plan = copy.deepcopy(self.plan)
                plan["masses"].append(mass_on_the_bend(self.pieces[FREEFORM[0]], inner, near_m))
                codes = {c for c, _ in town_v3.check(plan)[0]}
                self.assertEqual("corridor_too_narrow" in codes, red, codes)
                if not red:
                    self.assertEqual(codes, set())

    def test_generated_lanes_stay_on_the_paving_for_their_whole_length(self):
        lanes = town_v3.bake(self.plan)["tests"]["lanes"]
        for rid in FREEFORM:
            poly = self.pieces[rid]["poly"]
            for lane in [l for l in lanes if l["id"].startswith(rid + "@")]:
                with self.subTest(lane=lane["id"]):
                    pts = [(q[0], q[2]) for q in lane["pts"]]
                    self.assertGreater(len(pts), 2)
                    off = [q for a, b in zip(pts, pts[1:]) for q in town_v3._samples(a, b, 0.25)
                           if not town_v3.inside(q, poly) and town_v3.boundary_dist(q, poly) > 0.002]
                    self.assertEqual(off, [])

    def test_the_three_join_cases_bake_with_every_end_covered(self):
        violations, derived = town_v3.check(self.plan)
        self.assertEqual(violations, [])
        ends = town_v3._road_ends(self.plan, list(self.pieces.values()))
        kinds = {case: sorted(free for _, free, _, _ in ends[nid]) for case, nid in FIX["joins"].items()}
        self.assertEqual(kinds["freeform"], [True, True])
        self.assertEqual(kinds["straight"], [False, True])
        self.assertIn(True, kinds["court"])
        self.assertTrue({FREEFORM[1], "central_compass_plaza"} <= derived["adjacency"][FREEFORM[0]])
        self.assertIn("fx_yard_lane", derived["adjacency"][FREEFORM[1]])

    def test_each_freeform_refusal_has_its_own_violation(self):
        for mutate, code in FREEFORM_MUTATIONS:
            with self.subTest(mutation=mutate.__name__, rule=code):
                plan = copy.deepcopy(self.plan)
                mutate(plan)
                self.assertIn(code, {c for c, _ in town_v3.check(plan)[0]})
                with self.assertRaises(ValueError):
                    town_v3.bake(plan)


def _rot(d, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (d[0] * c - d[1] * s, d[0] * s + d[1] * c)


def _path(*points):
    return [(points[k], points[k + 1]) for k in range(len(points) - 1)]


def _alcove(turn, back, flank=10.0):
    d, p1 = (-1.0, 0.0), (0.0, 0.0)
    p2 = town_v3.add(p1, d, back)
    return [(town_v3.add(p1, _rot(d, turn), -flank), p1), (p1, p2), (p2, town_v3.add(p2, _rot(d, -turn), flank))]


def _turning(start, heading, *legs):
    points, d = [start], heading
    for length, turn in legs:
        d = _rot(d, turn)
        points.append(town_v3.add(points[-1], d, length))
    return _path(*points)


def _court(*corners):
    if town_v3.signed_area2(corners) < 0:
        corners = corners[::-1]
    return [(corners[k], corners[(k + 1) % len(corners)]) for k in range(len(corners))]


PROBES = {
    "r1_short_run_into_concave_corner_0_40": _path((0.4, 0.0), (0.0, 0.0), (0.0, 10.0)),
    "r1_short_run_into_concave_corner_0_30": _path((0.3, 0.0), (0.0, 0.0), (0.0, 10.0)),
    "r1_short_run_into_concave_corner_0_26": _path((0.26, 0.0), (0.0, 0.0), (0.0, 10.0)),
    "r1_short_run_into_concave_corner_0_25": _path((0.25, 0.0), (0.0, 0.0), (0.0, 10.0)),
    "r1_narrow_alcove_60deg_0_30": _alcove(60, 0.3),
    "r1_narrow_alcove_90deg_0_60": _alcove(90, 0.6),
    "r1_narrow_alcove_45deg_0_26": _alcove(45, 0.26),
    "r1_alcove_90deg_0_80": _alcove(90, 0.8),
    "r1_nearly_parallel_offset_across_a_gap": [((-10.0, 0.0), (0.0, 0.0)), ((0.2, -0.05), town_v3.add((0.2, -0.05), _rot((1.0, 0.0), 0.5), 10.0))],
    "r1_acute_convex_corner": _path((-10.0, 0.0), (0.0, 0.0), town_v3.add((0.0, 0.0), _rot((1.0, 0.0), 180 - math.degrees(math.acos(0.89))), 10.0)),
    "r1_two_stubs_in_a_line": _path((-10.0, 0.0), (0.0, 0.0), (0.2, 0.0), (0.4, 0.0), (10.0, 0.0)),
    "r1_consecutive_stubs_spanning_0_65": _path((-10.0, 0.0), (0.0, 0.0), (0.22, 0.0), (0.44, 0.0), (0.65, 0.0), (10.0, 0.0)),
    "r1_stub_before_a_short_wall": _path((-10.0, 0.0), (0.0, 0.0), (0.0, -0.24), (0.0, -0.64)),
    "r1_stub_before_a_non_wall_edge": _path((-10.0, 0.0), (0.0, 0.0), (0.2, 0.0)),
    "r1_stub_bent_outward_before_a_non_wall_edge": _path((-10.0, 0.0), (0.0, 0.0), (0.2, -0.013)),
    "r1_small_chamfer": _path((-10.0, 0.0), (0.0, 0.0), (0.01, 0.01), (0.01, 10.0)),
    "r1_chamfer_0_21_m": _path((-10.0, 0.0), (0.0, 0.0), (0.15, 0.15), (0.15, 10.0)),
    "r1_aligned_gap": [((-10.0, 0.0), (0.0, 0.0)), ((0.1, 0.0), (10.0, 0.0))],
    "r1_hairpin": [((-10.0, 0.0), (0.0, 0.0)), ((0.0, 0.0), town_v3.add((0.0, 0.0), _rot((-1.0, 0.0), 10), 10.0))],
    "alcove_82_2cm_gap": _alcove(90, 0.82),
    "jog_0_41_m": _path((-10.0, 0.0), (0.0, 0.0), (0.0, -0.41), (10.0, -0.41)),
    "alcove_88_short_flanks_2m": _alcove(88, 0.3, 2.0),
    "single_ended_concave_120_ground": _turning((0.3, 0.0), (-1.0, 0.0), (0.3, 0), (10.0, -120)),
    "two_adjacent_short_concave_45deg": _turning((-10.0, 0.0), (1.0, 0.0), (10.0, 0), (0.3, -45), (0.3, -45), (10.0, -45)),
    "stub_bent_outward_15deg": _path((-10.0, 0.0), (0.0, 0.0), town_v3.add((0.0, 0.0), _rot((1.0, 0.0), -15), 0.2)),
    "r2_asymmetric_niche_0_6": _court((10.0, 10.0), (0.0, 10.0), (0.0, 0.0), (-0.6, 0.0), (-0.6, 2.0), (-10.0, 2.0), (-10.0, -8.0), (10.0, -8.0)),
    "r2_bevelled_chord_that_collapses": _court((10.0, 10.0), (0.0, 10.0), (0.0, 0.0), (-0.3, 0.0), (8.36, -5.0), (10.0, -5.0)),
    "r2_two_courts_touching_corner_to_corner": [((0.0, 8.0), (0.0, 0.0)), ((0.0, -8.0), (0.0, 0.0))],
    "r2_near_parallel_cap_after_a_stub": _path((0.3, 0.0), (0.0, 0.0), town_v3.add((0.0, 0.0), _rot((-1.0, 0.0), -89.9), 10.0)),
}
THREE_WAY_PROBES = {
    "r1_three_ends_at_one_point": [((-10.0, 0.0), (0.0, 0.0)), ((0.0, 0.0), (0.0, -10.0)), ((0.0, 0.0), (7.0, -7.0))],
    "three_way_tie_break_d2": [((-10.0, 0.0), (0.0, 0.0)), ((0.0, 0.0), (0.0, -10.0)), ((0.001, 0.0), (10.0, 0.0))],
    "three_way_tie_break_d3": [((-10.0, 0.0), (0.0, 0.0)), ((0.0, 0.0), (0.36, 0.0)), ((0.36, 0.0), (0.36, -10.0)), ((0.36, 0.0), (10.0, 0.0))],
}
HEIGHT_PROBES = {
    "r1_stair_wall_end_under_the_tier_above": ([((0.0, 0.0), (5.0, 0.0)), ((-0.1, -5.0), (-0.1, -0.05))], {0: (5.2, 8.4), 1: (8.4, 8.4)}, {}),
    "stair_2m_drop": ([((0.0, 0.0), (5.0, 0.0)), ((-2.0, 0.1), (1.0, 0.1))], {0: (5.2, 5.84), 1: (8.4, 8.4)}, {0: ("railing", 1.06), 1: ("above_head_wall", 2.0)}),
    "tall_wall_dropped_for_low_railing": ([((0.0, 0.0), (5.0, 0.0)), ((2.0, 0.0), (3.0, 0.0))], {}, {1: ("above_head_wall", 2.4)}),
    "railing_meets_sit_rim_at_a_corner": (_path((-10.0, 0.0), (0.0, 0.0), (0.0, 10.0)), {}, {1: ("sit_rim", 0.4)}),
    "stair_meets_flat_rim_at_a_convex_corner": (_path((-5.0, 0.0), (0.0, 0.0), (0.0, -10.0)), {0: (2.0, 5.2)}, {}),
    "r2_sit_rim_post_at_a_60deg_court_corner": (_court((-10.0, 10.0), (-10.0, 0.0), (0.0, 0.0), (-5.0, -8.66), (10.0, -8.66), (10.0, 10.0)), {}, {2: ("sit_rim", 0.4)}),
}


class WallBuilder(unittest.TestCase):
    """Synthetic decks lie left of each run; each wall stands right of it."""

    def build(self, runs, ys=None, kinds=None):
        walls, by_id = [], {}
        for k, (a, b) in enumerate(runs):
            ya, yb = (ys or {}).get(k, (5.2, 5.2))
            kind, seen = (kinds or {}).get(k, ("railing", 0.58))
            d = town_v3.unit(town_v3.sub(b, a))
            n = (d[1], -d[0])
            ft = [a, b, town_v3.add(b, n, town_v3.WALL_THICK_M), town_v3.add(a, n, town_v3.WALL_THICK_M)]
            by_id[f"deck{k}"] = {"axis": (a, b, ya, yb)}
            walls.append({"id": f"wall__deck{k}__0__{k}", "plan_id": f"deck{k}", "edge": f"deck{k}:0", "height_kind": kind, "normal": n,
                          "seen_m": seen, "unreachable": max(ya, yb) + 3.0, "footprint": ft, "ys": [ya, yb, yb, ya],
                          "seen": [y + seen for y in (ya, yb, yb, ya)], "tops": [max(ya, yb) + 3.0] * 4})
        out, posts, violations = town_v3.build_walls(walls, by_id)
        return walls, out, posts, [code for code, _ in violations]

    def assert_sound(self, raw, out, posts, on_decks=True):
        t = town_v3.WALL_THICK_M
        decks = []
        for k, w in enumerate(raw):
            a, b = w["footprint"][:2]
            d = town_v3.unit(town_v3.sub(b, a))
            ends = {e: [o for j, o in enumerate(raw) if j != k and math.dist(p, o["footprint"][1 - e]) < 1e-6] for e, p in ((0, a), (1, b))}
            deck = [a, b, town_v3.add(b, w["normal"], -1.0), town_v3.add(a, w["normal"], -1.0)]
            for e, others in ends.items():
                for o in others:
                    od = town_v3.unit(town_v3.sub(o["footprint"][1], o["footprint"][0]))
                    if (town_v3.cross(d, od) if e else town_v3.cross(od, d)) > 0 and len(deck) > 2:
                        deck = town_v3._halfplane(deck, *o["footprint"][:2], True)
            if on_decks and len(deck) > 2 and town_v3._area(deck) > 1e-6:
                decks.append((k, [(round(x, 4), round(z, 4)) for x, z in deck]))

        def same_band(j, k):
            lo = [min(raw[i]["ys"]) for i in (j, k)]
            return max(lo) < min(max(raw[i]["ys"]) + raw[i]["seen_m"] for i in (j, k))
        for k, (w, built) in enumerate(zip(raw, out)):
            q, (a, b) = built["footprint"], w["footprint"][:2]
            n = w["normal"]
            with self.subTest(wall=w["id"]):
                self.assertGreater(abs(town_v3.signed_area2(q)), 1e-6)
                self.assertEqual(len(town_v3._ear_clip(q)), len(q) - 2)
                self.assertFalse(town_v3.crosses_itself(q))
                along = [town_v3.dot(town_v3.sub(p, a), town_v3.unit(town_v3.sub(b, a))) for p in q]
                self.assertGreaterEqual(min((town_v3.dot(town_v3.sub(p, a), n) for p, s in zip(q, along) if 1e-3 < s < math.dist(a, b) - 1e-3), default=0.0),
                                        -2e-3, "inverted face")
                self.assertLessEqual(max(town_v3.seg_dist(p, a, b) for p in q), town_v3.WALL_MITRE_LIMIT * t + 2e-3, "spike")
                for j, other in enumerate(out):
                    if j != k and town_v3._tri_overlap(w["footprint"], raw[j]["footprint"]) < 1e-4:
                        self.assertLess(min(town_v3._tri_overlap(q, other["footprint"]), town_v3._tri_overlap(other["footprint"], q)), 1e-4, f"overlaps {other['id']}")
                for j, deck in decks:
                    if same_band(j, k):
                        self.assertLess(town_v3._tri_overlap(q, deck), 1e-4, "stands on a deck")
        for p in posts:
            for _, deck in decks:
                self.assertLess(town_v3._tri_overlap(p["footprint"], deck), 1e-4, f"{p['id']} stands on a deck")
        covers = town_v3.wall_covers(out + posts, [])
        for w in raw:
            a, b = w["footprint"][:2]
            for k, p in enumerate(_samples_every(a, b, 0.01)):
                y = w["ys"][0] + (w["ys"][1] - w["ys"][0]) * k / max(1, len(_samples_every(a, b, 0.01)) - 1)
                self.assertTrue(any(town_v3._on(p, poly) and span(p)[1] >= y + w["seen_m"] - 0.02 for _, poly, span in covers),
                                f"{w['id']} leaves a hole at {p}")

    def test_every_review_probe_bakes_sound_walls_with_no_violation(self):
        cases = {name: (runs, {}, {}) for name, runs in {**PROBES, **THREE_WAY_PROBES}.items()} | HEIGHT_PROBES
        for name, (runs, ys, kinds) in cases.items():
            with self.subTest(case=name):
                raw, out, posts, violations = self.build(runs, ys, kinds)
                self.assertEqual(violations, [])
                self.assertEqual(len(out), len(runs))
                self.assert_sound(raw, out, posts, on_decks=name not in THREE_WAY_PROBES)

    def test_a_stair_wall_end_does_not_join_the_tier_above(self):
        runs, ys, kinds = HEIGHT_PROBES["r1_stair_wall_end_under_the_tier_above"]
        raw, out, posts, _ = self.build(runs, ys, kinds)
        self.assertEqual(posts, [])
        for w, (a, b) in zip(out, runs):
            self.assertEqual({w["footprint"][0], w["footprint"][1]}, {a, b})

    def test_a_tall_wall_keeps_its_height_over_a_low_railing(self):
        for name in ("tall_wall_dropped_for_low_railing", "stair_2m_drop"):
            with self.subTest(case=name):
                raw, out, _, _ = self.build(*HEIGHT_PROBES[name])
                self.assertAlmostEqual(max(out[1]["seen"]) - max(out[1]["ys"]), raw[1]["seen_m"], places=6)

    def test_every_height_change_carries_a_newel_post_as_tall_as_the_taller_wall(self):
        for name in ("railing_meets_sit_rim_at_a_corner", "stair_meets_flat_rim_at_a_convex_corner"):
            with self.subTest(case=name):
                raw, out, posts, _ = self.build(*HEIGHT_PROBES[name])
                self.assertEqual(len(posts), 1)
                post = posts[0]
                inside = [y for w in out for q, y in zip(w["footprint"], w["seen"]) if town_v3._posted(q, post["footprint"])]
                self.assertAlmostEqual(post["seen"][0], max(inside), places=6)
                side = [math.dist(a, b) for a, b in town_v3.edges_of(post["footprint"])]
                self.assertGreaterEqual(min(side), town_v3.WALL_THICK_M - 1e-3)
                self.assertAlmostEqual(max(side), min(side), delta=1e-3)
                self.assertIn("wall_step_unposted", [c for c, _ in town_v3.wall_rule_violations(out, [])])
        _, _, posts, _ = self.build(_path((-10.0, 0.0), (0.0, 0.0), (0.0, 10.0)))
        self.assertEqual(posts, [])

    def test_a_keyhole_court_is_refused_until_split_events_are_built(self):
        keyhole = _court((10.0, 2.0), (0.2, 2.0), (0.3, 0.0), (-0.3, 0.0), (-0.2, 2.0), (-10.0, 2.0), (-10.0, -6.0), (10.0, -6.0))
        self.assertIn("wall_joint_unmitred", self.build(keyhole)[3])

    def test_a_near_parallel_cap_does_not_thin_the_long_wall(self):
        raw, out, _, _ = self.build(PROBES["r2_near_parallel_cap_after_a_stub"])
        a, b = raw[1]["footprint"][:2]
        d = town_v3.unit(town_v3.sub(b, a))
        outer = [town_v3.seg_dist(q, a, b) for q in out[1]["footprint"] if town_v3.dot(town_v3.sub(q, a), d) > 1.0]
        self.assertGreaterEqual(min(x for x in outer if x > 1e-3), town_v3.WALL_THICK_M - 1e-3)

    def test_a_wall_or_post_pushed_onto_a_same_band_deck_turns_red(self):
        deck = {"id": "deck", "poly": [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (2.0, 1.0), (0.0, 4.0)], "axis": ((0.0, 0.0), (4.0, 0.0), 5.2, 5.2)}
        for z0, red in ((-0.4, False), (-0.35, True), (4.5, False)):
            with self.subTest(z0=z0):
                wall = {"id": "w", "footprint": [(1.0, z0), (3.0, z0), (3.0, z0 + 0.4), (1.0, z0 + 0.4)], "ys": [5.2] * 4, "seen": [5.78] * 4}
                self.assertEqual(bool(town_v3.wall_deck_violations([wall], [deck])), red)
        high = {"id": "w", "footprint": [(1.0, 0.5), (3.0, 0.5), (3.0, 0.9), (1.0, 0.9)], "ys": [2.0] * 4, "seen": [2.58] * 4}
        self.assertEqual(town_v3.wall_deck_violations([high], [deck]), [])

    def test_removing_any_wall_from_its_run_turns_the_cover_rule_red(self):
        runs = PROBES["two_adjacent_short_concave_45deg"]
        raw, out, posts, _ = self.build(runs)
        labels = [(w["id"], w["edge"].split(":")[0], w["footprint"][0], w["footprint"][1], w["ys"][0], w["ys"][1]) for w in raw]
        for k in range(len(out)):
            with self.subTest(removed=out[k]["id"]):
                self.assertTrue(town_v3.wall_run_gaps(labels, town_v3.wall_covers(out[:k] + out[k + 1:] + posts, [])))

    def test_the_cover_rule_catches_a_2_mm_gap_and_passes_a_1_mm_one(self):
        def box(x0, x1):
            return {"id": f"w{x0}", "footprint": [(x0, 0.0), (x1, 0.0), (x1, 0.4), (x0, 0.4)], "ys": [5.2] * 4, "seen": [5.78] * 4}
        run = [("run", "deck", (0.0, 0.0), (10.0, 0.0), 5.2, 5.2)]
        for gap, red in ((0.002, True), (0.0015, True), (0.0011, True), (0.001, False), (0.0005, False)):
            with self.subTest(gap_m=gap):
                found = town_v3.wall_run_gaps(run, town_v3.wall_covers([box(0.0, 5.0), box(5.0 + gap, 10.0)], []))
                self.assertEqual(bool(found), red)


def _samples_every(a, b, step):
    count = max(1, math.ceil(math.dist(a, b) / step))
    return [town_v3.add(a, town_v3.sub(b, a), k / count) for k in range(count + 1)]


class PlanImage(unittest.TestCase):
    def test_paving_stairs_beds_and_lots_each_contrast_at_least_one_and_a_half_with_ground(self):
        import render_plan_image
        for name in ("WALK", "STAIR", "GREEN", "LOT"):
            with self.subTest(colour=name):
                ratio = render_plan_image.contrast(getattr(render_plan_image, name), render_plan_image.GROUND)
                print(f"\n{name} vs ground luminance contrast {ratio:.2f}", end="")
                self.assertGreaterEqual(ratio, 1.5)


def _flat(poly, y=5.2):
    return {"poly": [tuple(p) for p in poly], "axis": ((0.0, 0.0), (0.0, 0.0), y, y)}


def _near_misses(pieces):
    return [(a.get("id"), v) for a in pieces if "fine" not in a for v in a["poly"] for b in pieces
            if b is not a and abs(town_v3.height(b, v) - town_v3.height(a, v)) <= town_v3.HEIGHT_MATCH_M
            and 1e-6 < min([math.dist(v, q) for q in b["poly"]] + [town_v3.seg_dist(v, *e) for e in town_v3.edges_of(b["poly"])]) <= town_v3.CORNER_WELD_M]


class CornerWeld(unittest.TestCase):
    def test_a_corner_within_a_centimetre_joins_the_other_piece_corner_or_edge(self):
        court = _flat([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)])
        road = _flat([(10.004, 0.003), (20.0, 0.0), (20.0, 10.0), (10.0, 5.0009), (9.98, 8.0)])
        town_v3.weld_corners([court, road])
        self.assertEqual(road["poly"][0], (10.0, 0.0))
        self.assertLess(math.dist(road["poly"][3], (10.0, 5.0009)), 1e-9)
        self.assertEqual(road["poly"][4], (9.98, 8.0))
        self.assertEqual(court["poly"][1], (10.0, 0.0))
        early = _flat([(0.0, 0.0), (10.0016, 0.0), (0.0, 10.0)])
        late = _flat([(10.0, -5.0), (20.0, -5.0), (20.0, 5.0), (10.0, 5.0)])
        town_v3.weld_corners([early, late])
        self.assertEqual(_near_misses([early, late]), [])

    def test_a_weld_never_collapses_an_edge_in_either_order(self):
        for order in ((0, 1), (1, 0)):
            with self.subTest(order=order):
                pieces = [_flat([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]),
                          _flat([(10.0, 0.005), (10.005, 0.0), (20.0, 0.0), (20.0, 10.0), (10.0, 10.0)])]
                town_v3.weld_corners([pieces[k] for k in order])
                for piece in pieces:
                    self.assertGreater(min(math.dist(a, b) for a, b in town_v3.edges_of(piece["poly"])), 1e-6)
                    self.assertGreater(abs(town_v3.signed_area2(piece["poly"])), 1e-6)

    def test_a_corner_never_welds_to_a_piece_at_another_height(self):
        low, high = _flat([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)], 2.0), _flat([(10.004, 0.0), (20.0, 0.0), (20.0, 10.0)], 5.2)
        town_v3.weld_corners([low, high])
        self.assertEqual(high["poly"][0], (10.004, 0.0))

    def test_the_live_slice_and_town_have_no_seam_under_a_centimetre(self):
        for name in ("maro_bell_v3_slice", "maro_bell_v3_town"):
            with self.subTest(plan=name):
                plan = json.loads((Path(__file__).resolve().parents[2] / f"game-client/assets/data/towns/{name}.json").read_text())
                self.assertEqual(_near_misses(town_v3.pieces_of(plan)), [])

    def test_the_live_town_needs_the_weld(self):
        plan = json.loads((Path(__file__).resolve().parents[2] / "game-client/assets/data/towns/maro_bell_v3_town.json").read_text())
        weld = town_v3.weld_corners
        town_v3.weld_corners = lambda pieces: pieces
        try:
            violations, _ = town_v3.check(plan)
        finally:
            town_v3.weld_corners = weld
        self.assertIn("wall_run_uncovered", [code for code, _ in violations])


if __name__ == "__main__":
    unittest.main()
