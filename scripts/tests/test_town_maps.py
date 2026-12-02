"""Deterministic unit tests for v3/v2 town map loading in atlas_world_web.town_maps."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from atlas_world_web.town_maps import list_town_maps, load_town_map  # noqa: E402


class TownMapsV3ProjectionTests(unittest.TestCase):
    def test_v3_town_projects_bridges_contours_and_paving_tiers(self) -> None:
        loaded = load_town_map("maro_bell_v3_town", repo_root=ROOT)
        self.assertIsNotNone(loaded)
        assert loaded is not None
        spec = loaded["spec"]

        bridges = spec.get("bridges") or []
        self.assertGreaterEqual(len(bridges), 2)
        bridge_ids = {b["id"] for b in bridges}
        self.assertIn("bridge_south_main", bridge_ids)
        self.assertIn("bridge_west_river", bridge_ids)
        for br in bridges:
            for key in ("x0", "z0", "x1", "z1", "width", "y", "y0", "y1"):
                self.assertIsInstance(br[key], (int, float), f"{br['id']} missing numeric {key}")
            self.assertTrue(str(br.get("label") or "").strip(), f"{br['id']} missing label")

        contours = spec.get("terrain_contours") or []
        self.assertGreater(len(contours), 0)
        self.assertTrue(any(c.get("level") == "base" for c in contours))
        for tc in contours:
            poly = tc.get("polygon") or []
            self.assertGreaterEqual(len(poly), 3, f"contour {tc.get('id')} has <3 vertices")
            self.assertTrue(tc.get("tone"), f"contour {tc.get('id')} missing tone")

        paving = spec.get("paving_zones") or []
        self.assertEqual(len(paving), 56)
        tiers = {z.get("elevation_tier") for z in paving if z.get("elevation_tier")}
        styles = {z.get("style") for z in paving if z.get("style")}
        self.assertGreaterEqual(len(tiers), 4, f"expected >=4 elevation tiers, got {tiers}")
        self.assertGreaterEqual(len(styles), 4, f"expected >=4 surface styles, got {styles}")
        for z in paving:
            self.assertIsNotNone(z.get("tier_index"), f"paving {z.get('id')} missing tier_index")

    def test_v3_slice_projects_bridge_and_contours(self) -> None:
        loaded = load_town_map("maro_bell_v3_slice", repo_root=ROOT)
        self.assertIsNotNone(loaded)
        assert loaded is not None
        spec = loaded["spec"]
        self.assertGreaterEqual(len(spec.get("bridges") or []), 1)
        self.assertGreater(len(spec.get("terrain_contours") or []), 0)

    def test_v2_town_remains_intact(self) -> None:
        loaded = load_town_map("maro_bell_v2", repo_root=ROOT)
        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertNotIn("plan", loaded)
        spec = loaded["spec"]
        self.assertEqual(len(spec.get("bridges") or []), 2)
        self.assertEqual(len(spec.get("terrain_contours") or []), 5)
        self.assertEqual(len(spec.get("paving_zones") or []), 6)
        self.assertGreater(len(spec.get("waterfalls") or []), 0)

    def test_list_town_maps_includes_bridge_counts(self) -> None:
        rows = {row["id"]: row for row in list_town_maps(repo_root=ROOT)}
        self.assertGreaterEqual(rows["maro_bell_v3_town"]["counts"]["bridges"], 2)
        self.assertEqual(rows["maro_bell_v2"]["counts"]["bridges"], 2)


if __name__ == "__main__":
    unittest.main()
