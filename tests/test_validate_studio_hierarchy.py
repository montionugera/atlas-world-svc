"""Unit tests for scripts/validate_studio_hierarchy.py across all 4 levels and INV-01..INV-07."""

from __future__ import annotations

from contextlib import contextmanager
import copy
import json
from pathlib import Path
import shutil
import tempfile
from typing import Callable, Iterator
import unittest

from scripts.validate_studio_hierarchy import (
    DEFAULT_STUDIO_DIR,
    build_runtime_manifest,
    validate_studio_directory,
)


class ValidateStudioHierarchyTests(unittest.TestCase):
    temp_dir: Path
    studio_dir: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = Path(tempfile.mkdtemp(prefix="studio_hierarchy_test_"))
        cls.studio_dir = cls.temp_dir / "studio"
        shutil.copytree(DEFAULT_STUDIO_DIR, cls.studio_dir)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    @contextmanager
    def _mutated_files(self, mutations: dict[str, Callable[[dict], None]]) -> Iterator[Path]:
        originals: dict[Path, str] = {}
        try:
            for rel_path, mutator in mutations.items():
                target = self.studio_dir / rel_path
                raw = target.read_text(encoding="utf-8")
                originals[target] = raw
                data = copy.deepcopy(json.loads(raw))
                mutator(data)
                target.write_text(json.dumps(data, indent=2), encoding="utf-8")
            yield self.studio_dir
        finally:
            for target, raw in originals.items():
                target.write_text(raw, encoding="utf-8")

    def test_repository_studio_directory_passes(self) -> None:
        errors = validate_studio_directory(DEFAULT_STUDIO_DIR)
        self.assertEqual(errors, [])

    def test_rejects_missing_core_rationale(self) -> None:
        with self._mutated_files(
            {
                "continents/continent-03-shattered-halo.json": lambda d: d.__setitem__(
                    "core_rationale", "Too short"
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("core_rationale" in err for err in errors),
                f"Expected core_rationale error, got: {errors}",
            )

    def test_rejects_mystery_node_without_mystery_hook(self) -> None:
        with self._mutated_files(
            {
                "districts/continent-01-hearthbloom-basin/district-cardamom-kiln-caldera.json": lambda d: d.pop(
                    "mystery_hook", None
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("mystery_hook" in err for err in errors),
                f"Expected mystery_hook error, got: {errors}",
            )

    def test_rejects_canon_continent_with_unchecked_quality_checklist(self) -> None:
        with self._mutated_files(
            {
                "continents/continent-01-hearthbloom-basin.json": lambda d: d[
                    "quality_checklist"
                ]["fantasy_and_wonder"].__setitem__("verified", False)
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("quality_checklist.fantasy_and_wonder.verified" in err for err in errors),
                f"Expected checklist verification error, got: {errors}",
            )

    def test_rejects_canon_child_under_draft_parent(self) -> None:
        with self._mutated_files(
            {"world_history_and_concept.json": lambda d: d.__setitem__("status", "draft")}
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("cannot be 'canon' because parent World History" in err for err in errors),
                f"Expected parent status violation, got: {errors}",
            )

    def test_rejects_character_scale_law_violation(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"][
                    "environment_metrics"
                ].__setitem__("max_grass_height_meters", 0.85)
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("max_grass_height_meters" in err for err in errors),
                f"Expected grass height scale violation, got: {errors}",
            )

    def test_stair_riser_cap_is_0_22(self) -> None:
        for riser, rejected in ((0.22, False), (0.23, True)):
            with self._mutated_files(
                {
                    "world_history_and_concept.json": lambda d: d["character_scale_law"][
                        "environment_metrics"
                    ].__setitem__("max_stair_riser_meters", riser)
                }
            ) as studio_dir:
                errors = validate_studio_directory(studio_dir)
                self.assertEqual(
                    any("max_stair_riser_meters" in err for err in errors),
                    rejected,
                    f"riser {riser}: {errors}",
                )

    def test_rejects_chibi_head_to_body_ratio(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"].__setitem__(
                    "head_to_body_ratio", "1:2.3 toddler"
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("head_to_body_ratio" in err for err in errors),
                f"Expected head ratio violation, got: {errors}",
            )

    def test_rejects_boss_under_seven_times_player_height(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"][
                    "boss_scale_law"
                ].__setitem__("min_height_meters", 2.4)
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("boss_scale_law" in err for err in errors),
                f"Expected boss scale violation, got: {errors}",
            )

    def test_rejects_boss_law_without_raid_boss_tier(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"][
                    "boss_scale_law"
                ].__setitem__("applies_to_tiers", [])
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("applies_to_tiers" in err for err in errors),
                f"Expected boss tier violation, got: {errors}",
            )

    def test_approve_path_never_writes_a_boss_below_the_law(self) -> None:
        from scripts.validate_studio_hierarchy import boss_height_and_scale

        self.assertEqual(boss_height_and_scale({"heightM": 2.1, "visualScale": 1.22}), (9.8, 5.7))
        self.assertEqual(boss_height_and_scale({}), (9.8, 5.7))
        self.assertEqual(boss_height_and_scale({"heightM": 9.0, "visualScale": 5.0}), (9.8, 5.7))
        self.assertEqual(boss_height_and_scale({"heightM": 11.0, "visualScale": 5.0}), (11.0, 5.0))
        self.assertEqual(boss_height_and_scale({"heightM": 99}), (40.0, 23.26))

    def test_validate_studio_hierarchy_rejects_boss_height_out_of_clamp(self) -> None:
        from scripts.validate_studio_hierarchy import validate_studio_directory
        import tempfile, shutil

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            shutil.copytree(DEFAULT_STUDIO_DIR, tmp_path / "studio")
            whc_file = tmp_path / "studio" / "world_history_and_concept.json"
            whc_data = json.loads(whc_file.read_text())
            whc_data["character_scale_law"]["boss_scale_law"]["min_height_meters"] = 45.0
            whc_file.write_text(json.dumps(whc_data, indent=2))

            errors = validate_studio_directory(tmp_path / "studio")
            self.assertTrue(any("boss_scale_law.min_height_meters must be within [9.8, 40.0]" in e for e in errors), f"Expected clamp error, got {errors}")

    def test_validate_studio_hierarchy_rejects_pilot_map_road_out_of_clamp(self) -> None:
        from scripts.validate_studio_hierarchy import _validate_map_scale_clamps

        # Violate prontera_south_highway width (< 3.5m or > 12.0m)
        bad_map = {
            "routes": [{"id": "prontera_south_highway", "width": 14.5}],
            "structures": []
        }
        errors = []
        _validate_map_scale_clamps(bad_map, "content/maps/freja-south-gate.json", errors)
        self.assertTrue(any("prontera_south_highway" in e and "[3.5, 12.0]" in e for e in errors), f"Expected road clamp error, got {errors}")

    def test_validate_studio_hierarchy_rejects_pilot_map_structure_out_of_clamp(self) -> None:
        from scripts.validate_studio_hierarchy import _validate_map_scale_clamps

        # Violate freja_west_watchtower_01 radius (< 2.5m or > 7.0m)
        bad_map = {
            "routes": [],
            "structures": [{"id": "freja_west_watchtower_01", "x": 0.0, "z": 0.0, "radius": 9.0, "upperFloorHeight": 3.0}]
        }
        errors = []
        _validate_map_scale_clamps(bad_map, "content/maps/freja-south-gate.json", errors)
        self.assertTrue(any("freja_west_watchtower_01.radius" in e and "[2.5, 7.0]" in e for e in errors), f"Expected structure clamp error, got {errors}")

    def test_rejects_race_height_outside_law_band(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"][
                    "race_heights_m"
                ].__setitem__("dwarf", 0.94)
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("race_heights_m.dwarf" in err for err in errors),
                f"Expected race height violation, got: {errors}",
            )

    def test_rejects_node_band_that_drifts_from_law(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"].__setitem__(
                    "height_range_meters", [1.0, 1.6]
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("player_scale_band_meters must equal" in err for err in errors),
                f"Expected node band drift violation, got: {errors}",
            )

    def test_scale_law_pins_owner_decision_2026_12_09(self) -> None:
        repo = Path(__file__).resolve().parents[1]
        law = json.loads((repo / "content/studio/world_history_and_concept.json").read_text())[
            "character_scale_law"
        ]
        self.assertEqual(law["height_range_meters"], [1.1, 1.6])
        self.assertEqual(law["reference_height_meters"], 1.4)
        self.assertEqual(
            law["race_heights_m"],
            {"dwarf": 1.15, "furral": 1.2, "human": 1.4, "lunar": 1.4, "dark_lunar": 1.4, "orc": 1.58},
        )
        self.assertEqual(law["boss_scale_law"]["min_multiple_of_reference_height"], 7.0)
        self.assertEqual(law["boss_scale_law"]["min_height_meters"], 9.8)
        self.assertEqual(law["environment_metrics"]["prop_counter_height_range_meters"], [0.75, 0.95])
        self.assertTrue(law["head_to_body_ratio"].startswith("1:6 "))

    def test_rejects_node_band_when_law_band_missing(self) -> None:
        def drop_band(d: dict) -> None:
            del d["character_scale_law"]["height_range_meters"]

        with self._mutated_files({"world_history_and_concept.json": drop_band}) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("player_scale_band_meters must equal" in err for err in errors),
                f"Expected node band violation, got: {errors}",
            )

    def test_rejects_shop_counter_outside_law_range(self) -> None:
        with self._mutated_files(
            {
                "world_history_and_concept.json": lambda d: d["character_scale_law"][
                    "environment_metrics"
                ].__setitem__("prop_counter_height_range_meters", [0.75, 0.80])
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("shop_counter_height_meters" in err for err in errors),
                f"Expected counter range violation, got: {errors}",
            )

    def test_scale_anchor_reads_the_law(self) -> None:
        import sys

        repo = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(repo / "scripts" / "lib"))
        import scale_anchor

        law = json.loads((repo / "content/studio/world_history_and_concept.json").read_text())[
            "character_scale_law"
        ]
        self.assertEqual(list(scale_anchor.HEIGHT_RANGE_M), law["height_range_meters"])
        self.assertEqual(scale_anchor.REFERENCE_HEIGHT_M, law["reference_height_meters"])
        self.assertEqual(scale_anchor.BOSS_MIN_HEIGHT_M, law["boss_scale_law"]["min_height_meters"])
        self.assertEqual(
            list(scale_anchor.COUNTER_HEIGHT_RANGE_M),
            law["environment_metrics"]["prop_counter_height_range_meters"],
        )
        self.assertEqual(scale_anchor.get_race_height_m("ogre_orc"), law["race_heights_m"]["orc"])
        with self.assertRaises(KeyError):
            scale_anchor.get_race_height_m("giant")

    def test_three_way_scale_parity_law_forge_server(self) -> None:
        import re

        repo = Path(__file__).resolve().parents[1]
        law = json.loads((repo / "content/studio/world_history_and_concept.json").read_text())[
            "character_scale_law"
        ]
        forge = json.loads((repo / "atelier/asset-forge/forge.config.json").read_text())
        anchor = forge["playerScaleAnchor"]
        self.assertEqual(anchor["heightRangeM"], law["height_range_meters"])
        self.assertEqual(anchor["targetHeightM"], law["reference_height_meters"])
        self.assertEqual(forge["kinds"]["mvpBoss"]["heightRange"][0], law["boss_scale_law"]["min_height_meters"])
        self.assertAlmostEqual(
            law["boss_scale_law"]["min_height_meters"],
            law["boss_scale_law"]["min_multiple_of_reference_height"] * law["reference_height_meters"],
            places=6,
        )

        races_rs = (repo / "server-rs/src/content/races.rs").read_text()
        server = {
            variant: float(h)
            for variant, h in re.findall(
                r"Self::(\w+) => RaceProfile \{.*?hitbox_height_m: ([0-9.]+)", races_rs, re.S
            )
        }
        variant_for = {
            "human": "HumanDemiHuman",
            "dwarf": "Dwarf",
            "orc": "OgreOrc",
            "furral": "Furral",
            "lunar": "Lunar",
            "dark_lunar": "DarkLunar",
        }
        self.assertEqual(set(variant_for), set(law["race_heights_m"]))
        self.assertEqual(len(server), 6, server)
        for race, height in law["race_heights_m"].items():
            self.assertAlmostEqual(server[variant_for[race]], height, places=4, msg=race)

    def test_asset_forge_boss_band_matches_scale_law(self) -> None:
        repo = Path(__file__).resolve().parents[1]
        law = json.loads((repo / "content/studio/world_history_and_concept.json").read_text())[
            "character_scale_law"
        ]
        forge = json.loads((repo / "atelier/asset-forge/forge.config.json").read_text())
        self.assertEqual(
            forge["kinds"]["mvpBoss"]["heightRange"][0],
            law["boss_scale_law"]["min_height_meters"],
        )

    def test_rejects_forbidden_legacy_boilerplate_terms(self) -> None:
        with self._mutated_files(
            {
                "continents/continent-02-clockwork-steppe.json": lambda d: d.__setitem__(
                    "core_rationale", d["core_rationale"] + " Reference to legacy undertow storyline."
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("undertow" in err for err in errors),
                f"Expected forbidden legacy term error, got: {errors}",
            )

    def test_inv02_rejects_duplicate_surface_grid_coordinates(self) -> None:
        with self._mutated_files(
            {
                "districts/continent-01-hearthbloom-basin/district-teacup-meadows.json": lambda d: d[
                    "grid_nodes"
                ][1].__setitem__("grid_coordinates", [1, 1])
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("INV-02 violation" in err for err in errors),
                f"Expected INV-02 violation, got: {errors}",
            )

    def test_inv03_rejects_asymmetric_node_portal(self) -> None:
        with self._mutated_files(
            {
                "nodes/continent-01-hearthbloom-basin/district-teacup-meadows/hunting-area-clover-south-gate.json": lambda d: d[
                    "portals"
                ].__setitem__(
                    "North", None
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("INV-03 violation" in err for err in errors),
                f"Expected INV-03 violation, got: {errors}",
            )

    def test_inv04_rejects_unreachable_canon_node(self) -> None:
        with self._mutated_files(
            {
                "nodes/continent-01-hearthbloom-basin/district-teacup-meadows/town-lantern-hollow.json": lambda d: d[
                    "portals"
                ].__setitem__(
                    "East", None
                ),
                # F-236: Kilnwatch now also reaches the orchard through Celadon; cut every door into the orchard.
                "nodes/continent-01-hearthbloom-basin/district-teacup-meadows/hunting-area-kiln-east-orchard.json": lambda d: d[
                    "portals"
                ].update({"West": None, "East": None}),
                "nodes/continent-01-hearthbloom-basin/district-kilnfire-terraces/town-kilnwatch-bastion.json": lambda d: d[
                    "portals"
                ].__setitem__("West", None),
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("INV-04 violation" in err for err in errors),
                f"Expected INV-04 violation, got: {errors}",
            )

    def test_inv06_rejects_out_of_district_monster_family(self) -> None:
        with self._mutated_files(
            {
                "nodes/continent-01-hearthbloom-basin/district-teacup-meadows/hunting-area-clover-south-gate.json": lambda d: d[
                    "resident_spawns"
                ][
                    0
                ].__setitem__(
                    "family", "undead_demon"
                )
            }
        ) as studio_dir:
            errors = validate_studio_directory(studio_dir)
            self.assertTrue(
                any("INV-06 violation" in err for err in errors),
                f"Expected INV-06 violation, got: {errors}",
            )

    # ---- F-233 GEO-01..GEO-07 -------------------------------------------------

    C01 = "continents/continent-01-hearthbloom-basin.json"
    D01 = "districts/continent-01-hearthbloom-basin/{}.json"

    def _assert_only_geo(self, mutations: dict[str, Callable[[dict], None]], rule: str) -> None:
        with self._mutated_files(mutations) as studio_dir:
            errors = validate_studio_directory(studio_dir)
        geo = [e for e in errors if "GEO-" in e]
        self.assertTrue(geo, f"Expected {rule} error, got: {errors}")
        self.assertTrue(all(f"{rule} violation" in e for e in geo), f"Expected only {rule}: {geo}")

    def _links(self, fn: Callable[[list], None]) -> Callable[[dict], None]:
        return lambda d: fn(d["district_links"])

    def _link(self, links: list, lid: str) -> dict:
        return next(link for link in links if link["id"] == lid)

    def test_geo01_rejects_district_without_geography(self) -> None:
        self._assert_only_geo(
            {self.D01.format("district-saffron-kiln-orchards"): lambda d: d.pop("geography")}, "GEO-01"
        )

    def test_geo02_rejects_duplicate_pair(self) -> None:
        def dup(links: list) -> None:
            twin = copy.deepcopy(links[0])
            twin["id"] = "link-twin"
            twin["a"], twin["b"] = twin["b"], twin["a"]
            links.append(twin)

        self._assert_only_geo({self.C01: self._links(dup)}, "GEO-02")

    def test_geo02_rejects_disconnected_graph(self) -> None:
        def cut(links: list) -> None:
            links[:] = [l for l in links if "district-glaze-river-delta" not in (l["a"], l["b"])]

        self._assert_only_geo({self.C01: self._links(cut)}, "GEO-02")

    def test_geo03_rejects_walk_minutes_out_of_range(self) -> None:
        def slow(links: list) -> None:
            links[0]["walk_minutes"] = 40

        self._assert_only_geo({self.C01: self._links(slow)}, "GEO-03")

    def test_geo04_rejects_big_climb_on_plain_road(self) -> None:
        def flat(links: list) -> None:
            self._link(links, "link-teacup-meadows--kilnfire-terraces")["gateway"]["type"] = "road"

        self._assert_only_geo({self.C01: self._links(flat)}, "GEO-04")

    def test_geo05_rejects_two_step_temperature_jump(self) -> None:
        def hot(d: dict) -> None:
            d["geography"]["climate"]["temperature"] = "warm"

        self._assert_only_geo({self.D01.format("district-kilnfire-terraces"): hot}, "GEO-05")

    def test_geo06_rejects_wrong_terrain_group_for_home_town(self) -> None:
        def wrong(d: dict) -> None:
            d["geography"]["terrain_group"] = "Old Wilds"

        self._assert_only_geo({self.D01.format("district-teacup-meadows"): wrong}, "GEO-06")

    def test_geo07_rejects_linked_districts_with_same_weather_names(self) -> None:
        def same(d: dict) -> None:
            d["geography"]["weather"] = [
                {"name": "Ember-pollen drift", "when": "afternoon", "feel": "x"},
                {"name": "Clover rain", "when": "after rain", "feel": "y"},
                {"name": "Cinnamon morning", "when": "dawn", "feel": "z"},
            ]

        self._assert_only_geo({self.D01.format("district-ginger-steam-terraces"): same}, "GEO-07")

    def test_geo08_rejects_frost_words_on_a_perpetual_spring_continent(self) -> None:
        def frosty(d: dict) -> None:
            d["geography"]["weather"][0]["feel"] = "White frost coats the stones."

        self._assert_only_geo({self.D01.format("district-kilnfire-terraces"): frosty}, "GEO-08")

    # ---- F-235 GEO-09 / GEO-10 -------------------------------------------------

    def test_geo09_rejects_unlisted_cross_district_portal(self) -> None:
        self._assert_only_geo({self.C01: lambda d: d["legacy_portals"].pop(0)}, "GEO-09")

    def test_geo09_rejects_legacy_portal_that_no_longer_exists(self) -> None:
        def stale(d: dict) -> None:
            d["legacy_portals"].append(
                {"from_node_id": "town-kilnwatch-bastion", "to_node_id": "town-lantern-hollow",
                 "district_pair": ["district-kilnfire-terraces", "district-teacup-meadows"],
                 "ruling": "remove", "reason": "fixture"}
            )

        self._assert_only_geo({self.C01: stale}, "GEO-09")

    def test_geo09_transport_link_does_not_whitelist_a_map_edge_portal(self) -> None:
        def unlist(d: dict) -> None:
            d["legacy_portals"] = [e for e in d["legacy_portals"] if e["ruling"] != "becomes_transport"]
            assert d["transport_links"]  # the pairs stay declared as transport

        self._assert_only_geo({self.C01: unlist}, "GEO-09")

    def test_geo10_rejects_link_without_priority(self) -> None:
        self._assert_only_geo({self.C01: self._links(lambda ls: ls[0].pop("priority"))}, "GEO-10")

    def test_geo10_rejects_district_without_main_band(self) -> None:
        self._assert_only_geo(
            {self.D01.format("district-ash-bellows-trench"): lambda d: d["geography"]["encounter_bands"].pop("main")},
            "GEO-10",
        )

    def test_geo10_rejects_home_district_without_starter_band(self) -> None:
        def no_starter(d: dict) -> None:
            d["geography"]["encounter_bands"]["starter"] = "safe"

        self._assert_only_geo({self.D01.format("district-teacup-meadows"): no_starter}, "GEO-10")

    # ---- F-236 GEO-11 ----------------------------------------------------------

    N01 = "nodes/continent-01-hearthbloom-basin/{}.json"

    def test_geo11_rejects_built_link_missing_a_portal_direction(self) -> None:
        # link-teacup-meadows--kilnfire-terraces is "built"; drop the Kilnwatch -> orchard half.
        def drop_west(d: dict) -> None:
            d["portals"]["West"] = None

        self._assert_only_geo(
            {self.N01.format("district-kilnfire-terraces/town-kilnwatch-bastion"): drop_west}, "GEO-11"
        )

    def test_geo11_rejects_built_link_with_gated_portal(self) -> None:
        def gate(d: dict) -> None:
            d["portals"]["West"]["gate_state"] = "fog_of_lore"

        self._assert_only_geo(
            {self.N01.format("district-kilnfire-terraces/town-kilnwatch-bastion"): gate}, "GEO-11"
        )

    # ---- F-239 GEO-12 ----------------------------------------------------------

    def _role(self, fn: Callable[[dict], None], node: str = "district-teacup-meadows/dungeon-kiln-cellar"):
        return {self.N01.format(node): lambda d: fn(d["gameplay_role"])}

    def _gp(self, fn: Callable[[dict], None], district: str = "district-teacup-meadows"):
        return {self.D01.format(district): lambda d: fn(d["geography"]["gameplay"])}

    def test_geo12_rejects_dungeon_without_gameplay_role(self) -> None:
        self._assert_only_geo(
            {self.N01.format("district-teacup-meadows/dungeon-kiln-cellar"): lambda d: d.pop("gameplay_role")}, "GEO-12"
        )

    def test_geo12_rejects_unknown_verdict(self) -> None:
        self._assert_only_geo(self._role(lambda r: r.update(verdict="raid")), "GEO-12")

    def test_geo12_rejects_bad_level_band(self) -> None:
        self._assert_only_geo(self._role(lambda r: r.update(proposed_level_band=[15, 13])), "GEO-12")
        self._assert_only_geo(self._role(lambda r: r.update(proposed_level_band=[13])), "GEO-12")

    def test_geo12_rejects_unknown_status(self) -> None:
        self._assert_only_geo(self._role(lambda r: r.update(status="maybe")), "GEO-12")

    def test_geo12_story_dungeon_needs_chapter_and_boss_note(self) -> None:
        self._assert_only_geo(self._role(lambda r: r.update(chapter=None)), "GEO-12")
        self._assert_only_geo(self._role(lambda r: r.update(boss_site_note="")), "GEO-12")

    def test_geo12_other_verdicts_need_null_chapter(self) -> None:
        self._assert_only_geo(
            self._role(lambda r: r.update(chapter="ch1"), "district-porcelain-cradle/dungeon-medallion-heart-vault"), "GEO-12"
        )

    def test_geo12_rejects_district_without_gameplay(self) -> None:
        self._assert_only_geo(
            {self.D01.format("district-teacup-meadows"): lambda d: d["geography"].pop("gameplay")}, "GEO-12"
        )

    def test_geo12_rejects_empty_gameplay_text(self) -> None:
        self._assert_only_geo(self._gp(lambda g: g.update(new_player="")), "GEO-12")

    def test_geo12_rejects_bad_party_hub_role(self) -> None:
        self._assert_only_geo(self._gp(lambda g: g.update(party_hub_role="lobby")), "GEO-12")

    def test_geo12_requires_exactly_one_find_party(self) -> None:
        self._assert_only_geo(self._gp(lambda g: g.update(party_hub_role="find_party")), "GEO-12")
        self._assert_only_geo(self._gp(lambda g: g.update(party_hub_role=None), "district-kilnfire-terraces"), "GEO-12")

    def test_build_runtime_manifest_excludes_mystery_and_includes_fog_of_lore(self) -> None:
        manifest = build_runtime_manifest(DEFAULT_STUDIO_DIR)
        self.assertEqual(manifest["defaultStarterMapId"], "lantern-hollow")
        self.assertIn("lantern-hollow", manifest["starterSpawns"])
        playable_ids = [m["mapId"] for m in manifest["playableMaps"]]
        self.assertEqual(
            playable_ids,
            [
                "ash-valve-vault-b1",
                "ceramic-resonator-crypt-b1",
                "chronometer-foundry-b1",
                "comet-core-geode-b1",
                "counterweight-shaft-b1",
                "ember-bellows-chamber-b1",
                "epicyclic-pinion-vault-b1",
                "faraday-dynamo-vault-b1",
                "invar-balance-vault-b1",
                "inverted-belfry-b1",
                "kiln-cellar-b1",
                "kinetic-ballast-vault-b1",
                "medallion-heart-vault-b1",
                "mercury-expansion-sump-b1",
                "mercury-reservoir-b1",
                "nectar-glaze-vat-b1",
                "pendulum-sanctum-b1",
                "pendulum-shaft-b1",
                "sap-heart-cistern-b1",
                "shadow-refraction-crypt-b1",
                "spice-kiln-cellar-b1",
                "stalactite-carillon-nave-b1",
                "star-heart-nave-b1",
                "starlight-orrery-nave-b1",
                "submerged-orrery-keel-b1",
                "sunken-potter-hold-b1",
                "sunken-syzygy-dome-b1",
                "teapot-steam-cistern-b1",
                "twilight-coral-crypt-b1",
                "vesper-cradle-b1",
                "worm-drive-gearbox-b1",
                "apricot-aqueduct-terrace",
                "armillary-ring-causeway",
                "astrolabe-rift",
                "aurora-tether",
                "bimetallic-expansion-span",
                "brass-spur-ridge",
                "caldera-rim",
                "celadon-causeway",
                "centrifugal-gantry-span",
                "chime-pipe-colonnade",
                "cinder-apron",
                "cinnamon-bark-viaduct",
                "clover-south-gate",
                "cobalt-sandbar-ford",
                "comet-tether-span",
                "firebrick-duct",
                "flue-causeway",
                "ginger-aqueduct-bridge",
                "kelp-spiral-reef",
                "kiln-east-orchard",
                "leyden-causeway",
                "lotus-kiln-rim",
                "metronome-bridge",
                "orrery-bridge",
                "penumbra-refraction-causeway",
                "planetary-carrier-span",
                "radiator-manifold-span",
                "resin-arch-tunnel",
                "resonance-tether-causeway",
                "silver-tide-causeway",
                "siphon-sluice",
                "spiral-wormway-ramp",
                "stalactite-plunge",
                "tether-causeway",
                "violet-spectrum-span",
                "aphelion-buoy-haven",
                "aurora-bell-sanctuary",
                "bellows-hearth",
                "bimetallic-chronometer-hub",
                "carillon-hearth-belfry",
                "celestial-astrolabe-sanctuary",
                "cinnamon-mill-haven",
                "crown-beacon-citadel",
                "draft-kiln-post",
                "escapement-anvil",
                "flywheel-governor-hub",
                "ginger-bathhouse-haven",
                "glaze-barge-quay",
                "helical-torque-hub",
                "inductor-switchyard",
                "kilnwatch-bastion",
                "lantern-hollow",
                "libration-balance-haven",
                "mercury-bellows-hub",
                "metronome-pivot-citadel",
                "patina-lock",
                "penumbra-prism-haven",
                "perigee-diving-station",
                "pinion-terminus",
                "porcelain-loom-sanctuary",
                "prism-zenith",
                "root-train-roundhouse",
                "saffron-press-village",
                "starfall-haven",
                "torque-balance-citadel",
                "umbrage-focal-sanctum",
                "undertide-sanctuary",
            ],
        )
        fog_portal = manifest["portalRoutingTable"]["portal-lantern-hollow-west-fog"]
        self.assertEqual(fog_portal["gateState"], "fog_of_lore")
        self.assertIsNone(fog_portal["targetMapId"])
        self.assertTrue(len(fog_portal["lockMessage"]) > 15)


if __name__ == "__main__":
    unittest.main()
