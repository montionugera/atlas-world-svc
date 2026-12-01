#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from road_shape_guardrail import DEFAULT_POLICIES, evaluate_route


def subdivide_polyline(pts_km: list[list[float]], factor: int, uneven: bool = False) -> list[list[float]]:
    if factor <= 1:
        return [list(p) for p in pts_km]
    out: list[list[float]] = []
    for i in range(len(pts_km) - 1):
        ax, ay = pts_km[i]
        bx, by = pts_km[i + 1]
        for k in range(factor):
            t = k / factor
            if uneven and k > 0:
                t = min(0.99, max(0.01, t ** 1.35))
            out.append([ax + t * (bx - ax), ay + t * (by - ay)])
    out.append(list(pts_km[-1]))
    return out


def make_zigzag_km() -> list[list[float]]:
    pts = [[0.0, 0.0], [0.20, 0.0]]
    x, y = 0.20, 0.0
    for step_idx in range(5):
        x += 0.085
        y = 0.055 if step_idx % 2 == 0 else -0.055
        pts.append([round(x, 4), round(y, 4)])
    pts.append([round(x + 0.20, 4), 0.0])
    return pts


def make_sharp_bend_km(angle_deg: float = 82.0) -> list[list[float]]:
    rad = math.radians(angle_deg)
    return [
        [0.0, 0.0],
        [0.35, 0.0],
        [round(0.35 + 0.35 * math.cos(rad), 4), round(0.35 * math.sin(rad), 4)],
    ]


def make_natural_s_curve_km() -> list[list[float]]:
    return [[round(i * 0.05, 4), round(0.14 * math.sin(i * 0.05 * math.pi / 0.70), 4)] for i in range(29)]


def make_switchback_km() -> list[list[float]]:
    return [[0.0, 0.0], [0.22, 0.0], [0.32, 0.08], [0.24, 0.18], [0.36, 0.26], [0.28, 0.36], [0.52, 0.42]]


def make_overlong_straight_km(length_km: float = 0.90) -> list[list[float]]:
    return [[0.0, 0.0], [length_km * 0.5, 0.002], [length_km, 0.0]]


class RoadShapeGuardrailTests(unittest.TestCase):
    def test_negative_actual_zigzag(self) -> None:
        rep = evaluate_route("fx-zigzag", make_zigzag_km(), road_class="main_road")
        self.assertFalse(rep.passed)
        self.assertIn("zigzag_cluster", [f.code for f in rep.findings])

    def test_negative_sharp_bend_and_road_class_thresholds(self) -> None:
        pts_65 = make_sharp_bend_km(65.0)
        self.assertFalse(evaluate_route("fx-bend-65-main", pts_65, road_class="main_road").passed)
        self.assertTrue(evaluate_route("fx-bend-65-trail", pts_65, road_class="wilderness_trail").passed)

    def test_negative_overlong_straight_on_natural_road(self) -> None:
        rep = evaluate_route("fx-straight-900", make_overlong_straight_km(0.90), road_class="main_road")
        self.assertFalse(rep.passed)
        self.assertEqual([f.code for f in rep.findings], ["overlong_straight"])

    def test_positive_natural_curve(self) -> None:
        self.assertTrue(evaluate_route("fx-natural-s", make_natural_s_curve_km(), road_class="main_road").passed)

    def test_positive_intentional_straight_by_class_and_exception(self) -> None:
        pts = make_overlong_straight_km(0.95)
        self.assertTrue(evaluate_route("fx-urban-950", pts, road_class="urban_street").passed)
        self.assertTrue(evaluate_route("fx-causeway-950", pts, road_class="flat_causeway").passed)
        rep_exc = evaluate_route(
            "fx-flat-exc",
            pts,
            road_class="main_road",
            exceptions=[{"kind": "deliberate_flat_straight", "start_m": 0.0, "end_m": 960.0, "terrain_evidence": "Flat floodplain"}],
        )
        self.assertTrue(rep_exc.passed)

    def test_positive_justified_switchback_and_rejected_invalid_exception(self) -> None:
        pts = make_switchback_km()
        self.assertFalse(evaluate_route("fx-sw-no-exc", pts, road_class="main_road").passed)
        rep_valid = evaluate_route(
            "fx-sw-valid",
            pts,
            road_class="main_road",
            exceptions=[{"kind": "justified_switchback", "start_m": 150.0, "end_m": 820.0, "min_slope_pct": 16.5, "terrain_evidence": "Escarpment climb"}],
        )
        self.assertTrue(rep_valid.passed)
        rep_flat_fake = evaluate_route(
            "fx-sw-flat-fake",
            pts,
            road_class="main_road",
            exceptions=[{"kind": "justified_switchback", "start_m": 150.0, "end_m": 820.0, "min_slope_pct": 2.0, "terrain_evidence": "Flat meadow"}],
        )
        self.assertFalse(rep_flat_fake.passed)

    def test_resampling_invariance_across_vertex_densities(self) -> None:
        for name, pts, rclass in [
            ("zigzag", make_zigzag_km(), "main_road"),
            ("sharp_bend", make_sharp_bend_km(82.0), "main_road"),
            ("overlong_straight", make_overlong_straight_km(0.90), "main_road"),
            ("natural_curve", make_natural_s_curve_km(), "main_road"),
        ]:
            base = evaluate_route(f"{name}-1x", pts, road_class=rclass)
            for factor, uneven in ((5, False), (20, True)):
                dense = evaluate_route(f"{name}-{factor}x", subdivide_polyline(pts, factor, uneven=uneven), road_class=rclass)
                self.assertEqual(dense.passed, base.passed, f"{name} {factor}x")
                self.assertEqual([f.code for f in dense.findings], [f.code for f in base.findings])
                self.assertAlmostEqual(dense.metrics["max_windowed_turn_deg"], base.metrics["max_windowed_turn_deg"], delta=1.5)
                self.assertAlmostEqual(dense.metrics["longest_straight_m"], base.metrics["longest_straight_m"], delta=DEFAULT_POLICIES[rclass].resample_step_m)

    def test_mixed_justified_exception_plus_undocumented_defect(self) -> None:
        pts = [[0.0, 0.0], [0.80, 0.0], [0.95, 0.04], [1.05, 0.25], [0.85, 0.35]]
        rep = evaluate_route(
            "fx-mixed",
            pts,
            road_class="main_road",
            exceptions=[{"kind": "deliberate_flat_straight", "start_m": 0.0, "end_m": 820.0, "terrain_evidence": "Surveyed flat causeway"}],
        )
        self.assertFalse(rep.passed)
        self.assertEqual([f.code for f in rep.findings], ["sharp_bend"])

    def test_rejects_short_exception_slack_and_catches_short_route_hairpin(self) -> None:
        pts_bend = make_sharp_bend_km(82.0)
        rep_slack = evaluate_route(
            "fx-1m-exc",
            pts_bend,
            road_class="main_road",
            exceptions=[{"kind": "justified_switchback", "start_m": 350.0, "end_m": 351.0, "min_slope_pct": 18.0, "terrain_evidence": "Too narrow span"}],
        )
        self.assertFalse(rep_slack.passed)
        short_hairpin = [[0.0, 0.0], [0.05, 0.0], [0.002, 0.01]]
        rep_short = evaluate_route("fx-short-hairpin", short_hairpin, road_class="main_road")
        self.assertFalse(rep_short.passed)
        self.assertIn("sharp_bend", [f.code for f in rep_short.findings])


if __name__ == "__main__":
    unittest.main(verbosity=2)
