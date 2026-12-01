#!/usr/bin/env python3
import ast
import math
import subprocess
import sys
import unittest
from pathlib import Path

import geom_oracle


class GeomOracleIsolation(unittest.TestCase):
    def test_imports_nothing_from_town_v3_and_stdlib_only(self):
        path = Path(geom_oracle.__file__)
        tree = ast.parse(path.read_text(), filename=str(path))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertNotIn("town_v3", imported)
        self.assertTrue(imported.issubset(sys.stdlib_module_names), f"non-stdlib imports: {imported - sys.stdlib_module_names}")

    def test_fresh_import_does_not_load_town_v3(self):
        code = (
            "import sys; "
            f"sys.path.insert(0, {str(Path(geom_oracle.__file__).parent)!r}); "
            "import geom_oracle; "
            "assert 'town_v3' not in sys.modules"
        )
        proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class GeomOraclePrimitives(unittest.TestCase):
    def test_area_and_signed_area_on_hand_computed_shapes(self):
        square = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
        self.assertAlmostEqual(geom_oracle.signed_area(square), 16.0, places=9)
        self.assertAlmostEqual(geom_oracle.signed_area(list(reversed(square))), -16.0, places=9)
        self.assertAlmostEqual(geom_oracle.area(list(reversed(square))), 16.0, places=9)
        l_shape = [(0.0, 0.0), (4.0, 0.0), (4.0, 1.0), (1.0, 1.0), (1.0, 4.0), (0.0, 4.0)]
        self.assertAlmostEqual(geom_oracle.area(l_shape), 7.0, places=9)
        far_quad = [(1000.0, 1000.0), (1000.001, 1000.0), (1000.001, 1000.001), (1000.0, 1000.001)]
        self.assertAlmostEqual(geom_oracle.area(far_quad), 1e-6, places=12)
        cx, cy = geom_oracle.centroid(far_quad)
        self.assertAlmostEqual(cx, 1000.0005, places=9)
        self.assertAlmostEqual(cy, 1000.0005, places=9)

    def test_triangulate_convex_concave_and_cw_polygons(self):
        l_shape = [(0.0, 0.0), (4.0, 0.0), (4.0, 1.0), (1.0, 1.0), (1.0, 4.0), (0.0, 4.0)]
        tris = geom_oracle.triangulate(l_shape)
        self.assertEqual(len(tris), 4)
        self.assertAlmostEqual(sum(geom_oracle.area(t) for t in tris), 7.0, places=9)
        u_shape = [(0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (4.0, 5.0), (4.0, 2.0), (2.0, 2.0), (2.0, 5.0), (0.0, 5.0)]
        u_tris = geom_oracle.triangulate(list(reversed(u_shape)))
        self.assertEqual(len(u_tris), 6)
        self.assertAlmostEqual(sum(geom_oracle.area(t) for t in u_tris), 24.0, places=9)
        for i in range(len(u_tris)):
            for j in range(i + 1, len(u_tris)):
                self.assertAlmostEqual(geom_oracle.overlap_area(u_tris[i], u_tris[j]), 0.0, places=9)

    def test_convex_clip_and_overlap_area(self):
        a = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
        b = [(2.0, 1.0), (6.0, 1.0), (6.0, 3.0), (2.0, 3.0)]
        clipped = geom_oracle.convex_clip(a, b)
        self.assertAlmostEqual(geom_oracle.area(clipped), 4.0, places=9)
        diag = [(-1.0, 0.0), (1.0, 0.0), (0.0, 1.0)]
        clipped_tri = geom_oracle.convex_clip(diag, a)
        self.assertAlmostEqual(geom_oracle.area(clipped_tri), 0.5, places=9)
        l_shape = [(0.0, 0.0), (4.0, 0.0), (4.0, 1.0), (1.0, 1.0), (1.0, 4.0), (0.0, 4.0)]
        notch_box = [(0.5, 0.5), (3.5, 0.5), (3.5, 3.5), (0.5, 3.5)]
        self.assertAlmostEqual(geom_oracle.overlap_area(l_shape, notch_box), 2.75, places=9)
        disjoint = [(10.0, 10.0), (12.0, 10.0), (12.0, 12.0), (10.0, 12.0)]
        self.assertAlmostEqual(geom_oracle.overlap_area(l_shape, disjoint), 0.0, places=9)

    def test_point_in_polygon_and_boundary_dist(self):
        u_shape = [(0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (4.0, 5.0), (4.0, 2.0), (2.0, 2.0), (2.0, 5.0), (0.0, 5.0)]
        self.assertTrue(geom_oracle.point_in_polygon((1.0, 1.0), u_shape))
        self.assertTrue(geom_oracle.point_in_polygon((0.0, 2.5), u_shape))
        self.assertFalse(geom_oracle.point_in_polygon((3.0, 3.5), u_shape))
        self.assertFalse(geom_oracle.point_in_polygon((-1.0, 1.0), u_shape))
        self.assertAlmostEqual(geom_oracle.boundary_dist((1.0, 1.0), u_shape), 1.0, places=9)
        self.assertAlmostEqual(geom_oracle.boundary_dist((3.0, 3.5), u_shape), 1.0, places=9)
        self.assertAlmostEqual(geom_oracle.seg_dist((3.0, 4.0), (0.0, 0.0), (6.0, 0.0)), 4.0, places=9)
        self.assertAlmostEqual(geom_oracle.seg_dist((8.0, 0.0), (0.0, 0.0), (6.0, 0.0)), 2.0, places=9)

    def test_intrusion_depth_catches_diagonal_corner_cut_and_ignores_thin_sliver(self):
        deck = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        diag_wall = [(-1.0, 0.0), (1.0, 0.0), (0.0, 1.0), (-1.0, 1.0)]
        self.assertAlmostEqual(geom_oracle.intrusion_depth(diag_wall, deck), 0.5, places=9)
        sliver = [(0.0, -0.4), (10.0, -0.4), (10.0, 0.0002), (0.0, 0.0002)]
        self.assertAlmostEqual(geom_oracle.intrusion_depth(sliver, deck), 0.0002, places=9)
        outside = [(0.0, -0.4), (10.0, -0.4), (10.0, 0.0), (0.0, 0.0)]
        self.assertAlmostEqual(geom_oracle.intrusion_depth(outside, deck), 0.0, places=9)

    def test_run_coverage_gap_exact_tolerance(self):
        def wall_box(x0, x1):
            poly = [(x0, 0.0), (x1, 0.0), (x1, 0.4), (x0, 0.4)]
            return (poly, lambda _p: (5.2, 5.78))

        self.assertAlmostEqual(
            geom_oracle.run_coverage_gap((0.0, 0.0), (10.0, 0.0), 5.2, 5.2, [wall_box(0.0, 5.0), wall_box(5.0, 10.0)]),
            0.0,
            places=9,
        )
        self.assertAlmostEqual(
            geom_oracle.run_coverage_gap((0.0, 0.0), (10.0, 0.0), 5.2, 5.2, [wall_box(0.0, 5.0), wall_box(5.001, 10.0)]),
            0.0,
            places=9,
        )
        gap = geom_oracle.run_coverage_gap((0.0, 0.0), (10.0, 0.0), 5.2, 5.2, [wall_box(0.0, 5.0), wall_box(5.002, 10.0)])
        self.assertAlmostEqual(gap, 0.001, places=6)
        wrong_y = ([(0.0, 0.0), (10.0, 0.0), (10.0, 0.4), (0.0, 0.4)], lambda _p: (2.0, 2.58))
        self.assertAlmostEqual(
            geom_oracle.run_coverage_gap((0.0, 0.0), (10.0, 0.0), 5.2, 5.2, [wrong_y]),
            10.0,
            places=9,
        )

    def test_strip_deviation_and_weld_helpers(self):
        chords = [{"a": (0.0, 0.0), "b": (4.0, 0.0)}]
        fps = [[(0.0, 0.0), (4.0, 0.0), (4.0, 0.4), (0.0, 0.75)]]
        self.assertAlmostEqual(geom_oracle.max_strip_deviation(chords, fps), 0.75, places=9)
        p1 = [{"id": "a", "poly": [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)], "axis": ((0.0, 0.0), (0.0, 0.0), 5.2, 5.2)}]
        p2 = [{"id": "a", "poly": [(0.0, 0.0), (1.0, 0.0005), (1.0, 1.0)], "axis": ((0.0, 0.0), (0.0, 0.0), 5.2, 5.2)}]
        self.assertAlmostEqual(geom_oracle.max_weld_drift(p1, p2), 0.0005, places=9)
        self.assertAlmostEqual(geom_oracle.min_edge_length(p1), 1.0, places=9)

    def test_triangulate_indices_raises_on_stalled_self_crossing_polygon(self):
        stalled = [(4.0, 2.0), (1.0, 1.0), (1.0, 4.0), (5.0, 0.0), (6.0, 2.0)]
        with self.assertRaises(ValueError):
            geom_oracle.triangulate_indices(stalled)

    def test_max_deck_intrusion_depth_respects_height_band(self):
        deck = {"id": "cA", "poly": [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)], "axis": ((0.0, 0.0), (0.0, 0.0), 5.2, 5.2)}
        wall_in = {"id": "w1", "edge": "cB:0", "footprint": [(1.0, -0.2), (3.0, -0.2), (3.0, 0.2), (1.0, 0.2)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_deck_intrusion_depth({"pieces": [deck], "walls": [wall_in], "posts": []}),
            0.2,
            places=6,
        )
        wall_below = {**wall_in, "ys": [4.0] * 4, "seen": [4.6] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_deck_intrusion_depth({"pieces": [deck], "walls": [wall_below], "posts": []}),
            0.0,
            places=9,
        )
        wall_above = {**wall_in, "ys": [5.35] * 4, "seen": [5.95] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_deck_intrusion_depth({"pieces": [deck], "walls": [wall_above], "posts": []}),
            0.0,
            places=9,
        )
        wall_border = {**wall_in, "ys": [5.3] * 4, "seen": [5.9] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_deck_intrusion_depth({"pieces": [deck], "walls": [wall_border], "posts": []}),
            0.2,
            places=6,
        )

    def test_max_same_court_wall_overlap_hand_computed(self):
        w0 = {"id": "w0", "edge": "cA:0", "footprint": [(0.0, 0.0), (4.0, 0.0), (4.0, 0.4), (0.0, 0.4)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        w1 = {"id": "w1", "edge": "cA:2", "footprint": [(1.0, 0.2), (3.0, 0.2), (3.0, 0.6), (1.0, 0.6)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        self.assertAlmostEqual(geom_oracle.max_same_court_wall_overlap({"walls": [w0, w1]}), 0.4, places=9)
        w_other_court = {**w1, "edge": "cB:2"}
        self.assertAlmostEqual(geom_oracle.max_same_court_wall_overlap({"walls": [w0, w_other_court]}), 0.0, places=9)
        w_other_band = {**w1, "ys": [6.5] * 4, "seen": [7.1] * 4}
        self.assertAlmostEqual(geom_oracle.max_same_court_wall_overlap({"walls": [w0, w_other_band]}), 0.0, places=9)

    def test_uncovered_wall_run_gap_hand_computed(self):
        piece = {"id": "cA", "poly": [(0.0, 0.0), (10.0, 0.0), (10.0, 4.0), (0.0, 4.0)], "axis": ((0.0, 0.0), (0.0, 0.0), 5.2, 5.2)}
        w_left = {"id": "wL", "edge": "cA:0", "footprint": [(0.0, -0.4), (4.0, -0.4), (4.0, 0.0), (0.0, 0.0)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        w_right = {"id": "wR", "edge": "cA:0", "footprint": [(6.0, -0.4), (10.0, -0.4), (10.0, 0.0), (6.0, 0.0)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        rec = {"piece": "cA", "edge": 0, "type": "wall", "backed_by": None, "a": (0.0, 0.0), "b": (10.0, 0.0), "ya": 5.2, "yb": 5.2}
        gap = geom_oracle.uncovered_wall_run_gap({"pieces": [piece], "walls": [w_left, w_right], "posts": [], "boundary": [rec]})
        self.assertAlmostEqual(gap, 2.0 - 2.0 * geom_oracle.WALL_COVER_TOL_M, places=6)
        rec_backed = {**rec, "backed_by": "mass_1"}
        self.assertAlmostEqual(geom_oracle.uncovered_wall_run_gap({"pieces": [piece], "walls": [], "posts": [], "boundary": [rec_backed]}), 0.0, places=9)
        w_full = {"id": "wF", "edge": "cA:0", "footprint": [(0.0, -0.4), (10.0, -0.4), (10.0, 0.0), (0.0, 0.0)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        self.assertAlmostEqual(geom_oracle.uncovered_wall_run_gap({"pieces": [piece], "walls": [w_full], "posts": [], "boundary": [rec]}), 0.0, places=9)

    def test_max_wall_band_void_depth_hand_computed(self):
        piece = {"id": "cA", "poly": [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)], "axis": ((0.0, 0.0), (0.0, 0.0), 5.2, 5.2)}
        rec = {"piece": "cA", "edge": 0, "type": "wall", "backed_by": None, "a": (0.0, 0.0), "b": (4.0, 0.0), "ya": 5.2, "yb": 5.2}
        full_wall = {"id": "w0", "edge": "cA:0", "footprint": [(0.0, 0.0), (4.0, 0.0), (4.0, -0.4), (0.0, -0.4)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_wall_band_void_depth({"pieces": [piece], "walls": [full_wall], "posts": [], "boundary": [rec]}),
            0.0,
            places=6,
        )
        notched = {
            "id": "w0",
            "edge": "cA:0",
            "footprint": [(0.0, 0.0), (4.0, 0.0), (4.0, -0.4), (2.2, -0.4), (2.2, -0.2), (1.8, -0.2), (1.8, -0.4), (0.0, -0.4)],
            "ys": [5.2] * 8,
            "seen": [5.8] * 8,
        }
        depth = geom_oracle.max_wall_band_void_depth({"pieces": [piece], "walls": [notched], "posts": [], "boundary": [rec]})
        self.assertAlmostEqual(depth, 0.2, places=6)
        deck_fill = {"id": "cB", "poly": [(1.8, -0.4), (2.2, -0.4), (2.2, -0.2), (1.8, -0.2)], "axis": ((1.8, -0.4), (1.8, -0.4), 5.2, 5.2)}
        self.assertAlmostEqual(
            geom_oracle.max_wall_band_void_depth({"pieces": [piece, deck_fill], "walls": [notched], "posts": [], "boundary": [rec]}),
            0.0,
            places=6,
        )
        deck_sliver = {"id": "cS", "poly": [(0.0, -0.4), (0.02, -0.4), (0.02, -0.39), (0.0, -0.39)], "axis": ((0.0, -0.4), (0.0, -0.4), 5.2, 5.2)}
        self.assertAlmostEqual(
            geom_oracle.max_wall_band_void_depth({"pieces": [piece, deck_sliver], "walls": [notched], "posts": [], "boundary": [rec]}),
            0.2,
            places=6,
        )
        deck_left_half = {"id": "cL", "poly": [(1.8, -0.4), (2.0, -0.4), (2.0, -0.2), (1.8, -0.2)], "axis": ((1.8, -0.4), (1.8, -0.4), 5.2, 5.2)}
        self.assertAlmostEqual(
            geom_oracle.max_wall_band_void_depth({"pieces": [piece, deck_left_half], "walls": [notched], "posts": [], "boundary": [rec]}),
            0.1,
            places=6,
        )
        deck_three_quarter = {"id": "cQ", "poly": [(1.9, -0.4), (2.2, -0.4), (2.2, -0.2), (1.9, -0.2)], "axis": ((1.9, -0.4), (1.9, -0.4), 5.2, 5.2)}
        self.assertAlmostEqual(
            geom_oracle.max_wall_band_void_depth({"pieces": [piece, deck_three_quarter], "walls": [notched], "posts": [], "boundary": [rec]}),
            0.05,
            places=6,
        )

    def test_max_diverging_joint_notch_depth_hand_computed(self):
        deck_a = {"id": "cA", "poly": [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)], "axis": ((0.0, 0.0), (0.0, 0.0), 5.2, 5.2)}
        wall_a = {"id": "wA", "edge": "cA:3", "footprint": [(0.0, 10.0), (0.0, 0.0), (-0.4, 0.0), (-0.4, 10.0)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        wall_b = {"id": "wB", "edge": "cB:1", "footprint": [(-10.0, 0.0), (0.0, 0.0), (0.0, -0.4), (-10.0, -0.4)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_diverging_joint_notch_depth({"pieces": [deck_a], "walls": [wall_a, wall_b], "posts": []}),
            0.2,
            places=6,
        )
        wedge_post = {"id": "p0", "edge": "cA:3", "footprint": [(0.0, 0.0), (0.4, 0.0), (0.0, -0.4)], "ys": [5.2] * 3, "seen": [5.8] * 3}
        self.assertAlmostEqual(
            geom_oracle.max_diverging_joint_notch_depth({"pieces": [deck_a], "walls": [wall_a, wall_b], "posts": [wedge_post]}),
            0.0,
            places=6,
        )
        wall_back = {"id": "wC", "edge": "cC:1", "footprint": [(0.0, -10.0), (0.0, 0.0), (0.4, 0.0), (0.4, -10.0)], "ys": [5.2] * 4, "seen": [5.8] * 4}
        self.assertAlmostEqual(
            geom_oracle.max_diverging_joint_notch_depth({"pieces": [deck_a], "walls": [wall_a, wall_back], "posts": []}),
            0.0,
            places=6,
        )


if __name__ == "__main__":
    unittest.main()
