#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RoadClassPolicy:
    name: str
    natural_fantasy_road: bool
    resample_step_m: float
    bend_window_m: float
    max_bend_deg: float
    zigzag_min_turn_deg: float
    zigzag_window_m: float
    zigzag_min_alternations: int
    max_straight_m: float | None
    straight_max_offset_m: float = 12.0
    straight_max_turn_deg: float = 6.0


DEFAULT_POLICIES: dict[str, RoadClassPolicy] = {
    "main_road": RoadClassPolicy(
        name="main_road",
        natural_fantasy_road=True,
        resample_step_m=20.0,
        bend_window_m=60.0,
        max_bend_deg=55.0,
        zigzag_min_turn_deg=14.0,
        zigzag_window_m=420.0,
        zigzag_min_alternations=2,
        max_straight_m=650.0,
        straight_max_offset_m=12.0,
        straight_max_turn_deg=6.0,
    ),
    "wilderness_trail": RoadClassPolicy(
        name="wilderness_trail",
        natural_fantasy_road=True,
        resample_step_m=15.0,
        bend_window_m=45.0,
        max_bend_deg=75.0,
        zigzag_min_turn_deg=20.0,
        zigzag_window_m=300.0,
        zigzag_min_alternations=2,
        max_straight_m=450.0,
        straight_max_offset_m=10.0,
        straight_max_turn_deg=7.0,
    ),
    "urban_street": RoadClassPolicy(
        name="urban_street",
        natural_fantasy_road=False,
        resample_step_m=10.0,
        bend_window_m=25.0,
        max_bend_deg=98.0,
        zigzag_min_turn_deg=25.0,
        zigzag_window_m=120.0,
        zigzag_min_alternations=3,
        max_straight_m=None,
    ),
    "flat_causeway": RoadClassPolicy(
        name="flat_causeway",
        natural_fantasy_road=False,
        resample_step_m=20.0,
        bend_window_m=60.0,
        max_bend_deg=45.0,
        zigzag_min_turn_deg=12.0,
        zigzag_window_m=450.0,
        zigzag_min_alternations=2,
        max_straight_m=None,
    ),
}


def scaled_policies(km_scale: float) -> dict[str, RoadClassPolicy]:
    """DEFAULT_POLICIES with every length (m) times km_scale = 100 / px_per_km: the same shape rules on a rescaled map."""
    if km_scale == 1.0:
        return DEFAULT_POLICIES
    keys = ("resample_step_m", "bend_window_m", "zigzag_window_m", "max_straight_m", "straight_max_offset_m")
    return {
        name: replace(pol, **{k: getattr(pol, k) * km_scale for k in keys if getattr(pol, k) is not None})
        for name, pol in DEFAULT_POLICIES.items()
    }


@dataclass
class TerrainException:
    kind: str
    start_m: float
    end_m: float
    terrain_evidence: str
    min_slope_pct: float | None = None

    def is_valid_for(self, check_code: str, seg_start_m: float, seg_end_m: float) -> bool:
        if not self.terrain_evidence or len(self.terrain_evidence.strip()) < 10:
            return False
        if (self.end_m - self.start_m) < 20.0:
            return False
        if self.kind == "justified_switchback":
            if check_code not in ("sharp_bend", "zigzag_cluster"):
                return False
            if self.min_slope_pct is None or self.min_slope_pct < 10.0:
                return False
            return self.start_m <= seg_start_m and self.end_m >= seg_end_m
        if self.kind in ("deliberate_flat_straight", "urban_straight"):
            if check_code != "overlong_straight":
                return False
            return self.start_m <= seg_start_m and self.end_m >= seg_end_m
        return False


@dataclass
class GuardrailFinding:
    code: str
    severity: str
    start_chainage_m: float
    end_chainage_m: float
    start_km: list[float]
    end_km: list[float]
    measured: dict[str, Any]
    threshold: dict[str, Any]
    message: str


@dataclass
class GuardrailReport:
    route_id: str
    road_class: str
    total_length_m: float
    resample_step_m: float
    resampled_count: int
    passed: bool
    findings: list[GuardrailFinding] = field(default_factory=list)
    applied_exceptions: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)


def _km_to_m(pts_km: list[list[float]]) -> list[tuple[float, float]]:
    return [(float(p[0]) * 1000.0, float(p[1]) * 1000.0) for p in pts_km]


def _m_to_km(pt: tuple[float, float]) -> list[float]:
    return [round(pt[0] / 1000.0, 4), round(pt[1] / 1000.0, 4)]


def resample_polyline_m(
    pts_m: list[tuple[float, float]], step_m: float
) -> tuple[list[tuple[float, float]], list[float]]:
    if len(pts_m) < 2:
        return list(pts_m), [0.0] * len(pts_m)
    cum = [0.0]
    for i in range(1, len(pts_m)):
        cum.append(cum[-1] + math.hypot(pts_m[i][0] - pts_m[i - 1][0], pts_m[i][1] - pts_m[i - 1][1]))
    total = cum[-1]
    if total <= 1e-6:
        return [pts_m[0]], [0.0]

    def sample_at(s: float) -> tuple[float, float]:
        if s <= 0.0:
            return pts_m[0]
        if s >= total:
            return pts_m[-1]
        lo, hi = 0, len(cum) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if cum[mid] <= s:
                lo = mid
            else:
                hi = mid
        seg = cum[lo + 1] - cum[lo]
        t = 0.0 if seg <= 1e-9 else (s - cum[lo]) / seg
        x = pts_m[lo][0] + t * (pts_m[lo + 1][0] - pts_m[lo][0])
        y = pts_m[lo][1] + t * (pts_m[lo + 1][1] - pts_m[lo][1])
        return (x, y)

    out_pts: list[tuple[float, float]] = []
    out_s: list[float] = []
    s = 0.0
    while s < total - 1e-6:
        out_pts.append(sample_at(s))
        out_s.append(s)
        s += step_m
    out_pts.append(pts_m[-1])
    out_s.append(total)
    return out_pts, out_s


def _signed_turn_deg(v1: tuple[float, float], v2: tuple[float, float]) -> float:
    l1 = math.hypot(v1[0], v1[1])
    l2 = math.hypot(v2[0], v2[1])
    if l1 <= 1e-9 or l2 <= 1e-9:
        return 0.0
    dot = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
    cross = (v1[0] * v2[1] - v1[1] * v2[0]) / (l1 * l2)
    return math.degrees(math.atan2(cross, dot))


def _windowed_turns(
    pts_m: list[tuple[float, float]], s_m: list[float], window_m: float
) -> list[float]:
    n = len(pts_m)
    turns = [0.0] * n
    if n < 3:
        return turns
    step_idx = max(1, round(window_m / max(1.0, s_m[1] - s_m[0])))
    for i in range(1, n - 1):
        w = min(step_idx, i, n - 1 - i)
        v_in = (pts_m[i][0] - pts_m[i - w][0], pts_m[i][1] - pts_m[i - w][1])
        v_out = (pts_m[i + w][0] - pts_m[i][0], pts_m[i + w][1] - pts_m[i][1])
        t_win = _signed_turn_deg(v_in, v_out)
        if w > 1:
            s_in = (pts_m[i][0] - pts_m[i - 1][0], pts_m[i][1] - pts_m[i - 1][1])
            s_out = (pts_m[i + 1][0] - pts_m[i][0], pts_m[i + 1][1] - pts_m[i][1])
            t_loc = _signed_turn_deg(s_in, s_out)
            turns[i] = t_loc if abs(t_loc) > abs(t_win) else t_win
        else:
            turns[i] = t_win
    return turns


def _max_chord_offset_m(pts_m: list[tuple[float, float]], a: int, b: int) -> float:
    ax, ay = pts_m[a]
    bx, by = pts_m[b]
    dx, dy = bx - ax, by - ay
    chord = math.hypot(dx, dy)
    if chord <= 1e-9:
        return 0.0
    worst = 0.0
    for k in range(a + 1, b):
        px, py = pts_m[k]
        d = abs((px - ax) * dy - (py - ay) * dx) / chord
        if d > worst:
            worst = d
    return worst


def _parse_exceptions(raw_exceptions: list[dict[str, Any]] | None) -> list[TerrainException]:
    out: list[TerrainException] = []
    for item in raw_exceptions or []:
        out.append(
            TerrainException(
                kind=str(item.get("kind", "")),
                start_m=float(item.get("start_m", 0.0)),
                end_m=float(item.get("end_m", 0.0)),
                terrain_evidence=str(item.get("terrain_evidence", "")),
                min_slope_pct=None if item.get("min_slope_pct") is None else float(item["min_slope_pct"]),
            )
        )
    return out


def _find_matching_exception(
    exceptions: list[TerrainException], code: str, start_m: float, end_m: float
) -> TerrainException | None:
    for exc in exceptions:
        if exc.is_valid_for(code, start_m, end_m):
            return exc
    return None


def evaluate_route(
    route_id: str,
    waypoints_km: list[list[float]],
    road_class: str = "main_road",
    policies: dict[str, RoadClassPolicy] | None = None,
    exceptions: list[dict[str, Any]] | None = None,
) -> GuardrailReport:
    pol_map = policies or DEFAULT_POLICIES
    if road_class not in pol_map:
        raise ValueError(f"Unknown road_class '{road_class}'; valid: {sorted(pol_map)}")
    policy = pol_map[road_class]
    parsed_exc = _parse_exceptions(exceptions)

    pts_m, s_m = resample_polyline_m(_km_to_m(waypoints_km), policy.resample_step_m)
    total_m = s_m[-1] if s_m else 0.0
    turns = _windowed_turns(pts_m, s_m, policy.bend_window_m)

    findings: list[GuardrailFinding] = []
    applied_exc: list[dict[str, Any]] = []

    i = 0
    n = len(pts_m)
    while i < n:
        if abs(turns[i]) > policy.max_bend_deg:
            j = i
            peak_idx = i
            while j + 1 < n and abs(turns[j + 1]) > policy.max_bend_deg:
                j += 1
                if abs(turns[j]) > abs(turns[peak_idx]):
                    peak_idx = j
            exc = _find_matching_exception(parsed_exc, "sharp_bend", s_m[i], s_m[j])
            if exc:
                applied_exc.append(
                    {
                        "suppressed": "sharp_bend",
                        "chainage_m": [round(s_m[i], 1), round(s_m[j], 1)],
                        "exception": asdict(exc),
                    }
                )
            else:
                findings.append(
                    GuardrailFinding(
                        code="sharp_bend",
                        severity="FAIL",
                        start_chainage_m=round(s_m[i], 1),
                        end_chainage_m=round(s_m[j], 1),
                        start_km=_m_to_km(pts_m[peak_idx]),
                        end_km=_m_to_km(pts_m[peak_idx]),
                        measured={
                            "peak_turn_deg": round(turns[peak_idx], 1),
                            "peak_chainage_m": round(s_m[peak_idx], 1),
                            "window_m": policy.bend_window_m,
                        },
                        threshold={"max_bend_deg": policy.max_bend_deg},
                        message=(
                            f"Sharp bend {abs(turns[peak_idx]):.1f}deg > {policy.max_bend_deg:.1f}deg "
                            f"at ch {s_m[peak_idx]:.1f}m"
                        ),
                    )
                )
            i = j + 1
        else:
            i += 1

    lobes: list[tuple[int, float, int, float]] = []
    k = 0
    while k < n:
        if abs(turns[k]) >= policy.zigzag_min_turn_deg:
            sign = 1 if turns[k] > 0 else -1
            peak_idx = k
            while k + 1 < n and (turns[k + 1] * sign) >= policy.zigzag_min_turn_deg:
                k += 1
                if abs(turns[k]) > abs(turns[peak_idx]):
                    peak_idx = k
            if lobes and lobes[-1][2] == sign:
                if abs(turns[peak_idx]) > lobes[-1][3]:
                    lobes[-1] = (peak_idx, s_m[peak_idx], sign, abs(turns[peak_idx]))
            else:
                lobes.append((peak_idx, s_m[peak_idx], sign, abs(turns[peak_idx])))
        k += 1

    emitted_zz_end = -1.0
    for idx in range(len(lobes)):
        if lobes[idx][1] < emitted_zz_end:
            continue
        end_idx = idx
        while end_idx + 1 < len(lobes) and (lobes[end_idx + 1][1] - lobes[idx][1]) <= policy.zigzag_window_m:
            end_idx += 1
        alternations = end_idx - idx
        if alternations >= policy.zigzag_min_alternations:
            while end_idx + 1 < len(lobes) and (lobes[end_idx + 1][1] - lobes[end_idx][1]) <= (
                policy.zigzag_window_m / max(1, policy.zigzag_min_alternations)
            ):
                end_idx += 1
            alternations = end_idx - idx
            s0, s1 = lobes[idx][1], lobes[end_idx][1]
            p0, p1 = pts_m[lobes[idx][0]], pts_m[lobes[end_idx][0]]
            exc = _find_matching_exception(parsed_exc, "zigzag_cluster", s0, s1)
            if exc:
                applied_exc.append(
                    {
                        "suppressed": "zigzag_cluster",
                        "chainage_m": [round(s0, 1), round(s1, 1)],
                        "exception": asdict(exc),
                    }
                )
            else:
                findings.append(
                    GuardrailFinding(
                        code="zigzag_cluster",
                        severity="FAIL",
                        start_chainage_m=round(s0, 1),
                        end_chainage_m=round(s1, 1),
                        start_km=_m_to_km(p0),
                        end_km=_m_to_km(p1),
                        measured={
                            "alternations": alternations,
                            "bends_in_cluster": alternations + 1,
                            "span_m": round(s1 - s0, 1),
                            "peak_turns_deg": [round(lobes[t][2] * lobes[t][3], 1) for t in range(idx, end_idx + 1)],
                        },
                        threshold={
                            "zigzag_min_alternations": policy.zigzag_min_alternations,
                            "zigzag_window_m": policy.zigzag_window_m,
                            "zigzag_min_turn_deg": policy.zigzag_min_turn_deg,
                        },
                        message=(
                            f"Alternating L/R zigzag ({alternations} alternations over {s1 - s0:.1f}m) "
                            f"at ch {s0:.1f}-{s1:.1f}m"
                        ),
                    )
                )
            emitted_zz_end = s1

    longest_straight_m = 0.0
    if policy.natural_fantasy_road and policy.max_straight_m is not None and n >= 3:
        a = 0
        while a < n - 2:
            b = a + 2
            best_b = a
            while b < n:
                offset = _max_chord_offset_m(pts_m, a, b)
                inner_turn = max((abs(turns[t]) for t in range(a + 1, b)), default=0.0)
                if offset <= policy.straight_max_offset_m and inner_turn <= policy.straight_max_turn_deg:
                    best_b = b
                    b += 1
                else:
                    break
            run_len = s_m[best_b] - s_m[a]
            if run_len > longest_straight_m:
                longest_straight_m = run_len
            if run_len > policy.max_straight_m:
                s0, s1 = s_m[a], s_m[best_b]
                offset = _max_chord_offset_m(pts_m, a, best_b)
                exc = _find_matching_exception(parsed_exc, "overlong_straight", s0, s1)
                if exc:
                    applied_exc.append(
                        {
                            "suppressed": "overlong_straight",
                            "chainage_m": [round(s0, 1), round(s1, 1)],
                            "exception": asdict(exc),
                        }
                    )
                else:
                    findings.append(
                        GuardrailFinding(
                            code="overlong_straight",
                            severity="FAIL",
                            start_chainage_m=round(s0, 1),
                            end_chainage_m=round(s1, 1),
                            start_km=_m_to_km(pts_m[a]),
                            end_km=_m_to_km(pts_m[best_b]),
                            measured={
                                "length_m": round(run_len, 1),
                                "max_chord_offset_m": round(offset, 2),
                            },
                            threshold={
                                "max_straight_m": policy.max_straight_m,
                                "straight_max_offset_m": policy.straight_max_offset_m,
                            },
                            message=(
                                f"Overlong nearly-straight stretch {run_len:.1f}m > {policy.max_straight_m:.1f}m "
                                f"(max chord offset {offset:.2f}m) at ch {s0:.1f}-{s1:.1f}m"
                            ),
                        )
                    )
                a = best_b
            else:
                a += 1

    max_abs_turn = max((abs(t) for t in turns), default=0.0)
    return GuardrailReport(
        route_id=route_id,
        road_class=road_class,
        total_length_m=round(total_m, 1),
        resample_step_m=policy.resample_step_m,
        resampled_count=n,
        passed=len(findings) == 0,
        findings=findings,
        applied_exceptions=applied_exc,
        metrics={
            "max_windowed_turn_deg": round(max_abs_turn, 1),
            "turn_lobes_detected": len(lobes),
            "longest_straight_m": round(longest_straight_m, 1),
        },
    )


def render_marked_map(
    doc: dict[str, Any],
    route: dict[str, Any],
    report: GuardrailReport,
    out_svg: Path,
    out_png: Path | None = None,
) -> None:
    pts_km = route["waypoints_km"]
    xs = [p[0] for p in pts_km]
    ys = [p[1] for p in pts_km]
    x0, x1 = min(xs) - 0.9, max(xs) + 0.9
    y0, y1 = min(ys) - 0.6, max(ys) + 0.6
    w, h = 960, 760
    pad_top, pad_bot = 68, 86
    pw, ph = w - 40, h - pad_top - pad_bot
    scale = min(pw / max(0.1, x1 - x0), ph / max(0.1, y1 - y0))
    ox = 20 + (pw - (x1 - x0) * scale) * 0.5
    oy = pad_top + (ph - (y1 - y0) * scale) * 0.5

    def px(x: float) -> float:
        return ox + (x - x0) * scale

    def py(y: float) -> float:
        return oy + (y - y0) * scale

    def pts_s(pts: list[list[float]]) -> str:
        return " ".join(f"{px(p[0]):.1f},{py(p[1]):.1f}" for p in pts)

    pts_m, s_m = resample_polyline_m(_km_to_m(pts_km), report.resample_step_m)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#0b1120"/>',
        f'<defs><clipPath id="mapclip"><rect x="20" y="{pad_top}" width="{pw}" height="{ph}"/></clipPath></defs>',
        f'<rect x="20" y="{pad_top}" width="{pw}" height="{ph}" fill="#dce2bd" stroke="#334155" stroke-width="2"/>',
        '<g clip-path="url(#mapclip)">',
    ]
    for c in doc.get("elevation_contours") or []:
        if c.get("band", 0) >= 1:
            parts.append(
                f'<polygon points="{pts_s(c["polygon_km"])}" fill="{c.get("color", "#c9d49d")}" '
                f'fill-opacity="0.55" stroke="#6b5336" stroke-width="1.2"/>'
            )
    for hy in doc.get("hydrology") or []:
        if hy.get("banks_polygon_km"):
            parts.append(
                f'<polygon points="{pts_s(hy["banks_polygon_km"])}" fill="#3b91ad" fill-opacity="0.85" '
                f'stroke="#1d5b70" stroke-width="1.3"/>'
            )
        elif hy.get("waypoints_km"):
            parts.append(
                f'<polyline points="{pts_s(hy["waypoints_km"])}" fill="none" stroke="#2e839e" stroke-width="4"/>'
            )

    parts.append(
        f'<polyline points="{pts_s(pts_km)}" fill="none" stroke="#fff7ed" stroke-width="9" stroke-linecap="round"/>'
    )
    parts.append(
        f'<polyline points="{pts_s(pts_km)}" fill="none" stroke="#15803d" stroke-width="4.2" stroke-linecap="round"/>'
    )

    for idx, f in enumerate(report.findings):
        seg_pts = [
            _m_to_km(pts_m[k])
            for k in range(len(s_m))
            if f.start_chainage_m - 1.0 <= s_m[k] <= f.end_chainage_m + 1.0
        ]
        if len(seg_pts) >= 2:
            parts.append(
                f'<polyline points="{pts_s(seg_pts)}" fill="none" stroke="#dc2626" stroke-width="7.5" '
                f'stroke-opacity="0.92" stroke-linecap="round"/>'
            )
        sx0, sy0 = px(f.start_km[0]), py(f.start_km[1])
        sx1, sy1 = px(f.end_km[0]), py(f.end_km[1])
        mx, my = (sx0 + sx1) * 0.5, (sy0 + sy1) * 0.5
        parts.append(f'<circle cx="{sx0:.1f}" cy="{sy0:.1f}" r="6" fill="#dc2626" stroke="#fff" stroke-width="2"/>')
        parts.append(f'<circle cx="{sx1:.1f}" cy="{sy1:.1f}" r="6" fill="#dc2626" stroke="#fff" stroke-width="2"/>')
        parts.append(
            f'<rect x="{mx + 14:.1f}" y="{my - 28:.1f}" width="265" height="44" rx="6" '
            f'fill="#7f1d1d" fill-opacity="0.94" stroke="#fca5a5" stroke-width="1.5"/>'
        )
        parts.append(
            f'<text x="{mx + 24:.1f}" y="{my - 10:.1f}" font-family="sans-serif" font-size="12" '
            f'font-weight="700" fill="#fef2f2">FAIL #{idx+1}: {f.code}</text>'
        )
        parts.append(
            f'<text x="{mx + 24:.1f}" y="{my + 8:.1f}" font-family="monospace" font-size="11" fill="#fecaca">'
            f'ch {f.start_chainage_m:.0f}m-{f.end_chainage_m:.0f}m ({f.end_chainage_m - f.start_chainage_m:.0f}m)</text>'
        )

    for br in route.get("bridge_crossings") or []:
        bx, by = px(br["x_km"]), py(br["y_km"])
        parts.append(
            f'<rect x="{bx - 8:.1f}" y="{by - 6:.1f}" width="16" height="12" rx="2" '
            f'fill="#fef3c7" stroke="#7c2d12" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{bx + 12:.1f}" y="{by + 4:.1f}" font-family="sans-serif" font-size="11" '
            f'font-weight="700" fill="#451a03" stroke="#fff" stroke-width="3" paint-order="stroke">'
            f'{br["id"]} (fixed)</text>'
        )

    for idx, pt in enumerate(pts_km):
        cx, cy = px(pt[0]), py(pt[1])
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" fill="#1e293b" stroke="#fff" stroke-width="1.2"/>')
        parts.append(
            f'<text x="{cx - 10:.1f}" y="{cy + 4:.1f}" text-anchor="end" font-family="monospace" font-size="10" '
            f'fill="#0f172a" stroke="#fff" stroke-width="2.6" paint-order="stroke">WP{idx}</text>'
        )

    for n in doc.get("nodes") or []:
        if n.get("id") in (route.get("from_poi_id"), route.get("to_poi_id")):
            nx, ny = px(n["x_km"]), py(n["y_km"])
            parts.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="7" fill="#f59e0b" stroke="#0f172a" stroke-width="2"/>')
            parts.append(
                f'<text x="{nx:.1f}" y="{ny - 12:.1f}" text-anchor="middle" font-family="sans-serif" '
                f'font-size="13" font-weight="700" fill="#0f172a" stroke="#fff" stroke-width="3.5" paint-order="stroke">'
                f'{n["name"]}</text>'
            )

    parts.append("</g>")
    status_col = "#22c55e" if report.passed else "#ef4444"
    status_txt = "PASS" if report.passed else f"FAIL ({len(report.findings)} finding)"
    parts.append(
        f'<text x="20" y="30" font-family="sans-serif" font-size="18" font-weight="700" fill="#f8fafc">'
        f'Road Shape Guardrail Markup — {route["id"]}</text>'
    )
    parts.append(
        f'<text x="20" y="52" font-family="monospace" font-size="12.5" fill="{status_col}">'
        f'Status: {status_txt} | class={report.road_class} | len={report.total_length_m:.1f}m | '
        f'step={report.resample_step_m:.0f}m | max_turn={report.metrics["max_windowed_turn_deg"]}deg | '
        f'longest_straight={report.metrics["longest_straight_m"]}m</text>'
    )
    parts.append(
        f'<text x="20" y="{h - 52}" font-family="sans-serif" font-size="12" fill="#cbd5e1">'
        f'Green = passing road segments | Red = guardrail failure span | Yellow box = fixed bridge crossing | '
        f'WP0..WP{len(pts_km)-1} = candidate waypoints</text>'
    )
    parts.append(
        f'<text x="20" y="{h - 28}" font-family="monospace" font-size="11.5" fill="#94a3b8">'
        f'Endpoints &amp; bridge geometry locked. No cosmetic wiggles added; continuous DEM/heightmap missing for E2 slope.</text>'
    )
    parts.append("</svg>")
    out_svg.write_text("\n".join(parts) + "\n", encoding="utf-8")
    if out_png is not None:
        subprocess.run(["rsvg-convert", "-w", str(w), str(out_svg), "-o", str(out_png)], check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic metre-resampled Road Shape Guardrail.")
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--route-id", default="link-teacup-meadows--kilnfire-terraces")
    parser.add_argument("--road-class", default=None)
    parser.add_argument("--out-json", type=Path, default=None)
    parser.add_argument("--out-svg", type=Path, default=None)
    parser.add_argument("--out-png", type=Path, default=None)
    args = parser.parse_args(argv)

    doc = json.loads(args.candidate.read_text(encoding="utf-8"))
    route = next((r for r in doc.get("routes") or [] if r.get("id") == args.route_id), None)
    if route is None:
        print(f"ERROR: route '{args.route_id}' not found in {args.candidate}", file=sys.stderr)
        return 2

    rclass = args.road_class or route.get("route_type") or "main_road"
    ppk = int((doc.get("frame_km") or {}).get("px_per_km", 100))
    report = evaluate_route(
        route_id=route["id"],
        waypoints_km=route["waypoints_km"],
        road_class=rclass,
        policies=scaled_policies(100 / ppk),
        exceptions=route.get("shape_exceptions"),
    )

    payload = asdict(report)
    if args.out_json:
        args.out_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if args.out_svg:
        render_marked_map(doc, route, report, args.out_svg, args.out_png)

    print(json.dumps(payload, indent=2))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
