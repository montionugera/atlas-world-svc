"""Thin reader of the canonical character scale law.

The single source of truth is `content/studio/world_history_and_concept.json#character_scale_law`.
Stdlib only, so Blender's bundled Python can import it too.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SSOT_PATH = REPO_ROOT / "content" / "studio" / "world_history_and_concept.json"

LAW: dict = json.loads(SSOT_PATH.read_text(encoding="utf-8"))["character_scale_law"]

HEIGHT_RANGE_M: tuple[float, float] = tuple(LAW["height_range_meters"])
HEIGHT_MIN_M, HEIGHT_MAX_M = HEIGHT_RANGE_M
REFERENCE_HEIGHT_M: float = LAW["reference_height_meters"]
BOSS_MIN_MULTIPLE: float = LAW["boss_scale_law"]["min_multiple_of_reference_height"]
BOSS_MIN_HEIGHT_M: float = LAW["boss_scale_law"]["min_height_meters"]
COUNTER_HEIGHT_RANGE_M: tuple[float, float] = tuple(
    LAW["environment_metrics"]["prop_counter_height_range_meters"]
)
RACE_HEIGHTS_M: dict[str, float] = dict(LAW["race_heights_m"])

_RACE_ALIASES = {
    "human_demi_human": "human",
    "demi_human": "human",
    "ogre_orc": "orc",
    "ogre": "orc",
    "elf": "lunar",
    "dark_elf": "dark_lunar",
}


def get_race_height_m(race: str) -> float:
    key = race.strip().lower().replace("-", "_")
    key = _RACE_ALIASES.get(key, key)
    if key not in RACE_HEIGHTS_M:
        raise KeyError(f"unknown race {race!r}; known: {sorted(RACE_HEIGHTS_M)}")
    return RACE_HEIGHTS_M[key]
