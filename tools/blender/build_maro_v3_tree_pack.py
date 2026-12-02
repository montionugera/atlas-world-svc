"""Build all 5 Genshin-style Maro Bell v3 tree archetypes (Blender 4.5 LTS)."""

import math
import os
import sys
import traceback
import bpy
from mathutils import Vector

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLEAN_KIT_DIR = os.path.join(os.path.dirname(__file__), "maro_clean_kit")
sys.path.insert(0, CLEAN_KIT_DIR)

import _maro_kit_common as kit
import build_clean_foliage as fol

OUT_PATH = os.path.join(
    REPO_ROOT,
    "game-client",
    "assets",
    "models",
    "env",
    "maro-bell-v3",
    "kit",
    "maro_v3_tree_pack.glb",
)

OAK_STOPS = [
    (0.46, 0.64, 0.68),
    (0.58, 0.76, 0.60),
    (0.76, 0.88, 0.58),
    (0.92, 0.96, 0.62),
]

BIRCH_STOPS = [
    (0.62, 0.74, 0.46),
    (0.86, 0.92, 0.48),
    (0.99, 1.00, 0.50),
    (1.00, 1.00, 0.54),
]

CYPRESS_STOPS = [
    (0.46, 0.54, 0.64),
    (0.58, 0.72, 0.66),
    (0.80, 0.90, 0.70),
    (0.98, 1.00, 0.74),
]

APRICOT_STOPS = [
    (0.72, 0.46, 0.46),
    (0.88, 0.62, 0.48),
    (1.00, 0.84, 0.54),
    (1.00, 0.96, 0.68),
]

BLOSSOM_STOPS = [
    (0.62, 0.47, 0.61),
    (0.84, 0.58, 0.70),
    (0.96, 0.74, 0.82),
    (1.00, 0.96, 0.97),
]

BLOSSOM_CREAM_STOPS = [
    (0.65, 0.51, 0.63),
    (0.87, 0.67, 0.76),
    (0.97, 0.82, 0.86),
    (1.00, 0.98, 0.96),
]


def _build_canopy_pair(
    prefix: str,
    masses: list[dict],
    crown_center_b: Vector,
    crown_radius: float,
    max_height_m: float,
    min_z_clamp: float,
    seed: int,
    col_stops: list[tuple[float, float, float]],
    core_col: tuple[float, float, float] = (0.46, 0.64, 0.68),
    core_mat: str = "mat_canopy_core_emerald",
    leaf_mat: str = "mat_foliage_emerald",
    cream_shift_stops: list[tuple[float, float, float]] | None = None,
    interior_size_range: tuple[float, float] = (0.58, 0.72),
    outer_size_range: tuple[float, float] = (0.66, 0.88),
    sway_base_z: float = 1.6,
    core_scale: float = 0.16,
    max_horiz_radius: float | None = None,
    fallback_fork_core: Vector | None = None,
    local_shade_weight: float = 0.50,
    strict_horiz_clamp: bool = False,
    conifer_skirt: bool = False,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    for m in masses:
        m.setdefault("max_card_radial", m["radius"] * 1.02)
    core, cards = fol._build_canopy_for_masses(
        masses=masses,
        core_mat=core_mat,
        core_col=core_col,
        leaf_mat_list=[(leaf_mat, 0)],
        interior_size_range=interior_size_range,
        outer_size_range=outer_size_range,
        crown_center_b=crown_center_b,
        crown_radius=crown_radius,
        max_height_m=max_height_m,
        min_z_clamp=min_z_clamp,
        max_z_clamp=max_height_m,
        seed=seed,
        col_stops=col_stops,
        cream_shift_stops=cream_shift_stops,
        sway_base_z=sway_base_z,
        sway_cap=1.0,
        core_scale=core_scale,
        min_normal_z=-0.20,
        max_horiz_radius=max_horiz_radius,
        fallback_fork_core=fallback_fork_core,
        local_shade_weight=local_shade_weight,
        strict_horiz_clamp=strict_horiz_clamp,
        conifer_skirt=conifer_skirt,
    )
    core.name = prefix + "_Core"
    cards.name = prefix + "_LeafCards"
    return core, cards


def _build_oak_full() -> list[bpy.types.Object]:
    trunk_pts = [
        (Vector((0.00, 0.00, -0.25)), 0.54),
        (Vector((0.08, -0.04, 0.62)), 0.39),
        (Vector((0.20, -0.07, 1.72)), 0.29),
        (Vector((0.10, -0.02, 2.88)), 0.25),
        (Vector((-0.10, 0.06, 4.02)), 0.20),
        (Vector((-0.15, 0.08, 5.10)), 0.145),
        (Vector((0.02, 0.04, 6.08)), 0.092),
    ]
    boughs = [
        [
            (Vector((0.04, 0.00, 3.45)), 0.18),
            (Vector((0.70, -0.20, 3.94)), 0.132),
            (Vector((1.34, -0.40, 4.44)), 0.088),
            (Vector((1.78, -0.52, 4.78)), 0.050),
        ],
        [
            (Vector((-0.09, 0.05, 3.92)), 0.175),
            (Vector((-0.72, 0.22, 4.46)), 0.128),
            (Vector((-1.36, 0.42, 4.98)), 0.084),
            (Vector((-1.78, 0.54, 5.26)), 0.048),
        ],
        [
            (Vector((-0.12, 0.04, 4.34)), 0.155),
            (Vector((-0.34, -0.62, 4.76)), 0.112),
            (Vector((-0.56, -1.20, 5.10)), 0.072),
            (Vector((-0.68, -1.52, 5.26)), 0.044),
        ],
        [
            (Vector((-0.12, 0.07, 4.68)), 0.150),
            (Vector((0.32, 0.62, 5.18)), 0.108),
            (Vector((0.68, 1.16, 5.56)), 0.070),
            (Vector((0.88, 1.44, 5.76)), 0.042),
        ],
        [
            (Vector((-0.10, 0.05, 4.86)), 0.132),
            (Vector((0.44, -0.18, 5.52)), 0.092),
            (Vector((0.96, -0.38, 6.12)), 0.052),
        ],
        [
            (Vector((-0.14, 0.08, 5.26)), 0.126),
            (Vector((-0.50, 0.20, 5.92)), 0.086),
            (Vector((-0.78, 0.30, 6.46)), 0.048),
        ],
        [
            (Vector((0.02, 0.04, 6.08)), 0.092),
            (Vector((0.18, 0.10, 6.62)), 0.056),
            (Vector((0.26, 0.14, 6.92)), 0.036),
        ],
    ]
    twigs = [
        [(Vector((1.34, -0.40, 4.44)), 0.056), (Vector((1.66, -0.12, 4.94)), 0.026)],
        [(Vector((-1.36, 0.42, 4.98)), 0.054), (Vector((-1.66, 0.14, 5.42)), 0.024)],
        [(Vector((0.68, 1.16, 5.56)), 0.048), (Vector((0.94, 0.96, 6.02)), 0.022)],
        [(Vector((-0.50, 0.20, 5.92)), 0.048), (Vector((-0.84, -0.08, 6.40)), 0.022)],
    ]
    trunk = fol._build_tree_bark(trunk_pts, boughs, twigs, root_count=5, seed=17)
    trunk.name = "Emerald_Trunk"

    masses = [
        {
            "center": Vector((1.72, -0.48, 4.92)),
            "radius": 1.32,
            "z_squash": 0.52,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.40, -0.16, 0.08)), 0.74, 10, 1),
                (Vector((-0.26, 0.18, 0.14)), 0.70, 9, 2),
                (Vector((0.16, -0.32, 0.06)), 0.68, 9, 3),
                (Vector((0.20, 0.28, 0.14)), 0.66, 9, 4),
            ],
        },
        {
            "center": Vector((-1.72, 0.48, 5.38)),
            "radius": 1.34,
            "z_squash": 0.52,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.42, 0.18, 0.08)), 0.74, 10, 5),
                (Vector((0.26, -0.18, 0.14)), 0.70, 9, 6),
                (Vector((-0.18, -0.30, 0.08)), 0.68, 9, 7),
                (Vector((-0.16, 0.32, 0.14)), 0.66, 9, 8),
            ],
        },
        {
            "center": Vector((-0.66, -1.48, 5.36)),
            "radius": 1.24,
            "z_squash": 0.52,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.18, -0.32, 0.08)), 0.74, 10, 9),
                (Vector((0.28, -0.12, 0.12)), 0.70, 9, 10),
                (Vector((-0.26, 0.20, 0.12)), 0.68, 9, 11),
            ],
        },
        {
            "center": Vector((0.86, 1.42, 5.82)),
            "radius": 1.28,
            "z_squash": 0.53,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.26, 0.32, 0.08)), 0.74, 10, 12),
                (Vector((-0.30, 0.12, 0.12)), 0.70, 9, 13),
                (Vector((0.24, -0.22, 0.10)), 0.68, 9, 14),
            ],
        },
        {
            "center": Vector((0.96, -0.38, 6.24)),
            "radius": 1.26,
            "z_squash": 0.52,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.32, -0.18, 0.08)), 0.74, 10, 15),
                (Vector((-0.24, 0.18, 0.12)), 0.70, 9, 16),
                (Vector((0.12, 0.26, 0.10)), 0.68, 9, 17),
            ],
        },
        {
            "center": Vector((-0.78, 0.28, 6.56)),
            "radius": 1.32,
            "z_squash": 0.51,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.34, 0.18, 0.08)), 0.74, 10, 18),
                (Vector((0.26, -0.16, 0.12)), 0.70, 9, 19),
                (Vector((-0.14, -0.28, 0.08)), 0.68, 9, 20),
            ],
        },
        {
            "center": Vector((0.24, 0.14, 6.94)),
            "radius": 1.38,
            "z_squash": 0.49,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.36, 0.14, 0.08)), 0.74, 10, 21),
                (Vector((-0.34, -0.12, 0.10)), 0.72, 9, 22),
                (Vector((0.06, -0.32, 0.08)), 0.70, 9, 23),
                (Vector((-0.08, 0.30, 0.10)), 0.68, 9, 24),
            ],
        },
    ]
    core, cards = _build_canopy_pair(
        "Emerald",
        masses,
        Vector((0.04, 0.02, 5.75)),
        3.15,
        8.25,
        3.70,
        seed=107,
        col_stops=OAK_STOPS,
        core_col=(0.46, 0.64, 0.68),
        interior_size_range=(0.58, 0.72),
        outer_size_range=(0.66, 0.88),
        core_scale=0.16,
        max_horiz_radius=None,
        fallback_fork_core=Vector((-0.10, 0.06, 4.02)),
        local_shade_weight=0.52,
    )
    return [trunk, core, cards]


def _build_birch_slender() -> list[bpy.types.Object]:
    trunk_pts = [
        (Vector((0.00, 0.00, -0.25)), 0.34),
        (Vector((-0.07, 0.04, 0.75)), 0.25),
        (Vector((-0.16, 0.08, 2.05)), 0.19),
        (Vector((-0.06, 0.03, 3.45)), 0.155),
        (Vector((0.08, -0.04, 4.95)), 0.125),
        (Vector((0.12, -0.05, 6.45)), 0.094),
        (Vector((0.03, -0.01, 7.95)), 0.056),
        (Vector((0.02, 0.01, 8.95)), 0.030),
    ]
    boughs = [
        [
            (Vector((-0.02, 0.01, 3.72)), 0.105),
            (Vector((-0.34, 0.14, 4.28)), 0.074),
            (Vector((-0.68, 0.26, 4.86)), 0.044),
        ],
        [
            (Vector((0.06, -0.03, 4.38)), 0.100),
            (Vector((0.38, -0.16, 4.98)), 0.068),
            (Vector((0.72, -0.28, 5.60)), 0.040),
        ],
        [
            (Vector((0.10, -0.04, 5.06)), 0.090),
            (Vector((-0.16, -0.38, 5.72)), 0.060),
            (Vector((-0.34, -0.68, 6.28)), 0.036),
        ],
        [
            (Vector((0.11, -0.04, 5.72)), 0.084),
            (Vector((0.24, 0.38, 6.38)), 0.054),
            (Vector((0.40, 0.66, 6.96)), 0.032),
        ],
        [
            (Vector((0.08, -0.03, 6.44)), 0.074),
            (Vector((-0.28, 0.12, 7.08)), 0.048),
            (Vector((-0.56, 0.20, 7.62)), 0.028),
        ],
        [
            (Vector((0.05, -0.02, 7.08)), 0.064),
            (Vector((0.30, -0.12, 7.68)), 0.040),
            (Vector((0.50, -0.20, 8.20)), 0.024),
        ],
    ]
    twigs = [
        [(Vector((-0.34, 0.14, 4.28)), 0.040), (Vector((-0.62, -0.08, 4.82)), 0.018)],
        [(Vector((0.38, -0.16, 4.98)), 0.038), (Vector((0.64, 0.10, 5.52)), 0.018)],
        [(Vector((-0.28, 0.12, 7.08)), 0.032), (Vector((-0.40, -0.14, 7.72)), 0.016)],
    ]
    trunk = fol._build_tree_bark(trunk_pts, boughs, twigs, root_count=4, seed=203, root_reach_range=(0.46, 0.58))
    trunk.name = "BirchSlender_Trunk"

    masses = [
        {
            "center": Vector((-0.68, 0.24, 4.66)),
            "radius": 0.96,
            "z_squash": 0.66,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.22, 0.10, 0.10)), 0.70, 9, 1),
                (Vector((0.18, -0.10, 0.16)), 0.66, 8, 2),
                (Vector((-0.08, -0.18, 0.08)), 0.64, 8, 3),
            ],
        },
        {
            "center": Vector((0.70, -0.26, 5.34)),
            "radius": 1.04,
            "z_squash": 0.66,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.24, -0.12, 0.10)), 0.70, 9, 4),
                (Vector((-0.18, 0.12, 0.16)), 0.66, 8, 5),
                (Vector((0.10, 0.18, 0.10)), 0.64, 8, 6),
            ],
        },
        {
            "center": Vector((-0.34, -0.66, 5.96)),
            "radius": 1.02,
            "z_squash": 0.66,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.16, -0.22, 0.10)), 0.70, 9, 7),
                (Vector((0.18, 0.10, 0.16)), 0.66, 8, 8),
                (Vector((-0.16, 0.12, 0.10)), 0.64, 8, 9),
            ],
        },
        {
            "center": Vector((0.40, 0.64, 6.56)),
            "radius": 1.02,
            "z_squash": 0.66,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.18, 0.22, 0.12)), 0.70, 9, 10),
                (Vector((-0.18, -0.10, 0.16)), 0.66, 8, 11),
                (Vector((0.14, -0.16, 0.10)), 0.64, 8, 12),
            ],
        },
        {
            "center": Vector((-0.58, 0.20, 7.18)),
            "radius": 0.98,
            "z_squash": 0.68,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.20, 0.12, 0.12)), 0.70, 9, 13),
                (Vector((0.16, -0.10, 0.16)), 0.66, 8, 14),
                (Vector((-0.06, -0.16, 0.10)), 0.64, 8, 15),
            ],
        },
        {
            "center": Vector((0.52, -0.20, 7.78)),
            "radius": 0.94,
            "z_squash": 0.68,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.18, -0.10, 0.12)), 0.70, 9, 16),
                (Vector((-0.16, 0.10, 0.16)), 0.66, 8, 17),
                (Vector((0.06, 0.16, 0.12)), 0.64, 8, 18),
            ],
        },
        {
            "center": Vector((-0.18, 0.10, 8.34)),
            "radius": 0.90,
            "z_squash": 0.68,
            "interior_count": 8,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.16, 0.10, 0.10)), 0.66, 9, 19),
                (Vector((0.16, -0.10, 0.12)), 0.64, 8, 20),
                (Vector((0.00, 0.14, 0.16)), 0.60, 8, 21),
            ],
        },
        {
            "center": Vector((0.03, -0.01, 8.96)),
            "radius": 0.76,
            "z_squash": 0.74,
            "interior_count": 7,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.12, -0.06, 0.10)), 0.64, 8, 22),
                (Vector((-0.12, 0.06, 0.10)), 0.62, 8, 23),
                (Vector((0.01, 0.02, 0.36)), 0.50, 7, 24),
            ],
        },
    ]
    core, cards = _build_canopy_pair(
        "BirchSlender",
        masses,
        Vector((0.0, 0.0, 6.75)),
        2.65,
        9.95,
        3.85,
        seed=211,
        col_stops=BIRCH_STOPS,
        core_col=(0.74, 0.82, 0.46),
        interior_size_range=(0.54, 0.68),
        outer_size_range=(0.62, 0.80),
        core_scale=0.16,
        max_horiz_radius=1.64,
        fallback_fork_core=Vector((0.08, -0.04, 4.95)),
        local_shade_weight=0.46,
    )
    return [trunk, core, cards]


def _build_cypress_spire() -> list[bpy.types.Object]:
    trunk_pts = [
        (Vector((0.00, 0.00, -0.25)), 0.42),
        (Vector((0.03, -0.02, 0.70)), 0.30),
        (Vector((0.04, -0.02, 1.95)), 0.22),
        (Vector((0.03, 0.01, 3.60)), 0.170),
        (Vector((0.01, 0.02, 5.40)), 0.122),
        (Vector((-0.01, 0.01, 7.20)), 0.078),
        (Vector((0.00, 0.00, 8.85)), 0.042),
        (Vector((0.00, 0.00, 9.65)), 0.022),
    ]
    tier_specs = [
        (1.98, 2.16, 0.42, 0.94, 13, -0.46, 0.18, (9, 9, 9, 9, 9, 8)),
        (3.04, 1.94, 0.43, 0.90, 12, -0.42, 0.72, (9, 9, 9, 8, 8, 8)),
        (4.10, 1.70, 0.44, 0.86, 12, -0.38, 1.28, (9, 9, 8, 8, 8)),
        (5.14, 1.46, 0.44, 0.82, 11, -0.34, 1.90, (8, 8, 8, 8, 7)),
        (6.18, 1.22, 0.45, 0.78, 10, -0.28, 2.52, (8, 8, 7, 7, 7)),
        (7.16, 1.00, 0.46, 0.74, 10, -0.22, 0.42, (8, 7, 7, 7)),
        (8.08, 0.78, 0.54, 0.68, 10, -0.16, 1.28, (7, 7, 7, 6)),
    ]
    boughs = []
    masses = []
    for idx, (z_val, rad, z_sq, sz_sc, ic, droop_z, ang0, cnts) in enumerate(tier_specs):
        ox = 0.03 * (1 if idx % 2 == 0 else -1)
        oy = 0.02 * (1 if idx % 3 == 0 else -1)
        n_boughs = len(cnts)
        sub_tufts = []
        for bi, cnt in enumerate(cnts):
            ang = ang0 + (2.0 * math.pi * bi) / float(n_boughs) + 0.08 * (1 if (idx + bi) % 2 == 0 else -1)
            ca, sa = math.cos(ang), math.sin(ang)
            reach = rad * (0.48 + 0.07 * (bi % 2))
            dz = droop_z * (0.90 + 0.16 * (bi % 2))
            sub_tufts.append(
                (Vector((ca * reach, sa * reach, dz)), 0.58, cnt, idx * 6 + bi + 1)
            )
            if idx <= 5:
                b_r0 = max(0.034, 0.080 - idx * 0.009)
                b_len = rad * 0.50
                boughs.append([
                    (Vector((ox, oy, z_val - 0.12)), b_r0),
                    (Vector((ox + ca * b_len * 0.55, oy + sa * b_len * 0.55, z_val - 0.22)), b_r0 * 0.60),
                    (Vector((ox + ca * b_len, oy + sa * b_len, z_val + dz * 0.78)), b_r0 * 0.34),
                ])
        if idx == len(tier_specs) - 1:
            sub_tufts.append((Vector((0.0, 0.0, 0.58)), 0.54, 10, 98))
            sub_tufts.append((Vector((0.0, 0.0, 1.05)), 0.36, 7, 99))
        masses.append({
            "center": Vector((ox, oy, z_val)),
            "radius": rad,
            "z_squash": z_sq,
            "interior_count": ic,
            "emit_core": False,
            "size_scale": sz_sc,
            "max_card_radial": rad * 0.90,
            "max_horiz_radius": rad * 1.00,
            "sub_tufts": sub_tufts,
        })

    trunk = fol._build_tree_bark(trunk_pts, boughs, [], root_count=5, seed=303)
    trunk.name = "CypressSpire_Trunk"

    core, cards = _build_canopy_pair(
        "CypressSpire",
        masses,
        Vector((0.0, 0.0, 5.10)),
        3.15,
        10.20,
        1.15,
        seed=409,
        col_stops=CYPRESS_STOPS,
        core_col=(0.46, 0.54, 0.64),
        interior_size_range=(0.66, 0.82),
        outer_size_range=(0.74, 0.96),
        sway_base_z=1.20,
        core_scale=0.16,
        max_horiz_radius=None,
        fallback_fork_core=Vector((0.03, 0.01, 3.60)),
        local_shade_weight=0.82,
        strict_horiz_clamp=True,
        conifer_skirt=True,
    )
    return [trunk, core, cards]


def _build_apricot_golden() -> list[bpy.types.Object]:
    trunk_pts = [
        (Vector((0.00, 0.00, -0.25)), 0.50),
        (Vector((0.12, 0.06, 0.64)), 0.35),
        (Vector((0.26, 0.10, 1.74)), 0.26),
        (Vector((0.20, 0.05, 2.90)), 0.22),
        (Vector((0.14, -0.04, 4.06)), 0.172),
        (Vector((0.04, -0.08, 5.14)), 0.122),
        (Vector((-0.06, -0.02, 6.08)), 0.082),
    ]
    boughs = [
        [
            (Vector((0.18, 0.01, 3.52)), 0.172),
            (Vector((0.76, 0.24, 3.98)), 0.126),
            (Vector((1.36, 0.42, 4.44)), 0.084),
            (Vector((1.76, 0.52, 4.78)), 0.048),
        ],
        [
            (Vector((0.14, -0.04, 4.06)), 0.162),
            (Vector((-0.58, -0.24, 4.56)), 0.118),
            (Vector((-1.24, -0.46, 5.02)), 0.078),
            (Vector((-1.68, -0.56, 5.32)), 0.046),
        ],
        [
            (Vector((0.10, -0.06, 4.54)), 0.142),
            (Vector((0.18, -0.70, 4.98)), 0.098),
            (Vector((0.28, -1.36, 5.34)), 0.058),
        ],
        [
            (Vector((0.05, -0.07, 4.94)), 0.134),
            (Vector((-0.30, 0.64, 5.46)), 0.092),
            (Vector((-0.62, 1.30, 5.86)), 0.052),
        ],
        [
            (Vector((0.08, -0.06, 5.06)), 0.124),
            (Vector((0.52, -0.24, 5.70)), 0.084),
            (Vector((0.96, -0.40, 6.22)), 0.046),
        ],
        [
            (Vector((0.00, -0.06, 5.42)), 0.116),
            (Vector((-0.40, 0.20, 6.06)), 0.078),
            (Vector((-0.74, 0.36, 6.56)), 0.044),
        ],
        [
            (Vector((-0.06, -0.02, 6.08)), 0.082),
            (Vector((0.14, 0.08, 6.68)), 0.050),
        ],
    ]
    twigs = [
        [(Vector((1.36, 0.42, 4.44)), 0.052), (Vector((1.68, 0.14, 4.94)), 0.024)],
        [(Vector((-1.24, -0.46, 5.02)), 0.048), (Vector((-1.54, -0.16, 5.52)), 0.022)],
        [(Vector((-0.62, 1.30, 5.86)), 0.042), (Vector((-0.34, 1.08, 6.30)), 0.020)],
    ]
    trunk = fol._build_tree_bark(trunk_pts, boughs, twigs, root_count=5, seed=507)
    trunk.name = "ApricotGolden_Trunk"

    masses = [
        {
            "center": Vector((1.70, 0.50, 4.92)),
            "radius": 1.32,
            "z_squash": 0.52,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.40, 0.16, 0.08)), 0.74, 10, 31),
                (Vector((-0.26, -0.16, 0.14)), 0.70, 9, 32),
                (Vector((0.18, -0.30, 0.06)), 0.68, 9, 33),
                (Vector((0.14, 0.28, 0.14)), 0.66, 9, 34),
            ],
        },
        {
            "center": Vector((-1.64, -0.52, 5.40)),
            "radius": 1.30,
            "z_squash": 0.52,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.40, -0.18, 0.08)), 0.74, 10, 35),
                (Vector((0.26, 0.16, 0.14)), 0.70, 9, 36),
                (Vector((-0.18, 0.28, 0.08)), 0.68, 9, 37),
            ],
        },
        {
            "center": Vector((0.28, -1.40, 5.44)),
            "radius": 1.24,
            "z_squash": 0.52,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.16, -0.32, 0.08)), 0.74, 10, 38),
                (Vector((-0.26, -0.10, 0.12)), 0.70, 9, 39),
                (Vector((0.24, 0.20, 0.12)), 0.68, 9, 40),
            ],
        },
        {
            "center": Vector((-0.62, 1.34, 5.94)),
            "radius": 1.26,
            "z_squash": 0.53,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.22, 0.32, 0.08)), 0.74, 10, 41),
                (Vector((0.28, 0.12, 0.12)), 0.70, 9, 42),
                (Vector((-0.24, -0.20, 0.08)), 0.68, 9, 43),
            ],
        },
        {
            "center": Vector((0.94, -0.38, 6.26)),
            "radius": 1.24,
            "z_squash": 0.52,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.28, -0.18, 0.08)), 0.74, 10, 44),
                (Vector((-0.24, 0.18, 0.12)), 0.70, 9, 45),
                (Vector((0.10, 0.26, 0.08)), 0.66, 9, 46),
            ],
        },
        {
            "center": Vector((-0.72, 0.34, 6.60)),
            "radius": 1.28,
            "z_squash": 0.51,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.32, 0.18, 0.08)), 0.74, 10, 47),
                (Vector((0.24, -0.14, 0.12)), 0.70, 9, 48),
                (Vector((-0.12, -0.26, 0.08)), 0.68, 9, 49),
            ],
        },
        {
            "center": Vector((0.20, 0.10, 6.88)),
            "radius": 1.34,
            "z_squash": 0.49,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.36, 0.14, 0.08)), 0.74, 10, 50),
                (Vector((-0.34, -0.14, 0.10)), 0.72, 9, 51),
                (Vector((0.08, 0.28, 0.10)), 0.68, 9, 52),
                (Vector((-0.10, -0.28, 0.08)), 0.68, 9, 53),
            ],
        },
    ]
    core, cards = _build_canopy_pair(
        "ApricotGolden",
        masses,
        Vector((0.08, 0.02, 5.72)),
        3.15,
        8.15,
        3.65,
        seed=613,
        col_stops=APRICOT_STOPS,
        core_col=(0.72, 0.46, 0.46),
        interior_size_range=(0.58, 0.72),
        outer_size_range=(0.66, 0.88),
        core_scale=0.16,
        max_horiz_radius=None,
        fallback_fork_core=Vector((0.14, -0.04, 4.06)),
        local_shade_weight=0.52,
    )
    return [trunk, core, cards]


def _build_blossom_sweeping() -> list[bpy.types.Object]:
    trunk_pts = [
        (Vector((0.00, 0.00, -0.25)), 0.50),
        (Vector((-0.14, -0.05, 0.72)), 0.35),
        (Vector((-0.32, -0.11, 1.82)), 0.25),
        (Vector((-0.20, -0.05, 2.96)), 0.21),
        (Vector((0.12, 0.05, 4.08)), 0.162),
        (Vector((0.30, 0.12, 5.18)), 0.112),
        (Vector((0.16, 0.06, 6.18)), 0.068),
    ]
    boughs = [
        [
            (Vector((-0.10, -0.02, 3.48)), 0.175),
            (Vector((0.64, 0.18, 3.88)), 0.128),
            (Vector((1.40, 0.38, 4.24)), 0.086),
            (Vector((2.04, 0.54, 4.48)), 0.048),
        ],
        [
            (Vector((0.02, 0.02, 3.98)), 0.162),
            (Vector((-0.70, -0.22, 4.38)), 0.114),
            (Vector((-1.42, -0.42, 4.78)), 0.074),
            (Vector((-1.96, -0.54, 5.00)), 0.044),
        ],
        [
            (Vector((0.16, 0.06, 4.56)), 0.140),
            (Vector((0.08, -0.70, 4.96)), 0.094),
            (Vector((-0.06, -1.42, 5.30)), 0.054),
        ],
        [
            (Vector((0.26, 0.10, 5.06)), 0.122),
            (Vector((0.58, 0.70, 5.52)), 0.080),
            (Vector((0.96, 1.32, 5.86)), 0.046),
        ],
        [
            (Vector((0.24, 0.09, 5.26)), 0.112),
            (Vector((-0.42, 0.26, 5.78)), 0.074),
            (Vector((-1.02, 0.42, 6.16)), 0.042),
        ],
        [
            (Vector((0.16, 0.06, 6.18)), 0.068),
            (Vector((0.48, 0.14, 6.58)), 0.042),
        ],
    ]
    twigs = [
        [(Vector((1.40, 0.38, 4.24)), 0.052), (Vector((1.82, 0.08, 4.60)), 0.024)],
        [(Vector((-1.42, -0.42, 4.78)), 0.048), (Vector((-1.80, -0.10, 5.14)), 0.022)],
        [(Vector((0.64, 0.18, 3.88)), 0.046), (Vector((1.00, -0.42, 4.28)), 0.022)],
        [(Vector((-0.70, -0.22, 4.38)), 0.044), (Vector((-1.04, 0.34, 4.86)), 0.020)],
    ]
    trunk = fol._build_tree_bark(trunk_pts, boughs, twigs, root_count=5, seed=709)
    trunk.name = "Blossom_Trunk"

    masses = [
        {
            "center": Vector((1.88, 0.46, 4.58)),
            "radius": 1.34,
            "z_squash": 0.42,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.44, 0.14, 0.06)), 0.72, 10, 41),
                (Vector((-0.30, -0.16, 0.10)), 0.68, 9, 42),
                (Vector((0.16, -0.32, 0.04)), 0.66, 9, 43),
            ],
        },
        {
            "center": Vector((-1.84, -0.46, 5.10)),
            "radius": 1.36,
            "z_squash": 0.42,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.44, -0.14, 0.06)), 0.72, 10, 46),
                (Vector((0.30, 0.16, 0.10)), 0.68, 9, 47),
                (Vector((-0.14, 0.30, 0.06)), 0.66, 9, 48),
            ],
        },
        {
            "center": Vector((0.88, -0.54, 4.50)),
            "radius": 1.00,
            "z_squash": 0.41,
            "interior_count": 8,
            "emit_core": False,
            "size_scale": 0.88,
            "sub_tufts": [
                (Vector((0.26, -0.16, 0.06)), 0.70, 9, 64),
                (Vector((-0.20, 0.12, 0.08)), 0.66, 8, 65),
            ],
        },
        {
            "center": Vector((-0.08, -1.44, 5.42)),
            "radius": 1.28,
            "z_squash": 0.42,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.14, -0.36, 0.06)), 0.72, 10, 49),
                (Vector((-0.30, 0.12, 0.10)), 0.68, 9, 50),
                (Vector((0.26, 0.14, 0.08)), 0.66, 9, 60),
            ],
        },
        {
            "center": Vector((0.94, 1.28, 5.94)),
            "radius": 1.30,
            "z_squash": 0.43,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.34, 0.32, 0.06)), 0.72, 10, 51),
                (Vector((-0.30, -0.12, 0.10)), 0.68, 9, 52),
                (Vector((0.24, -0.20, 0.08)), 0.66, 9, 61),
            ],
        },
        {
            "center": Vector((-0.98, 0.40, 6.22)),
            "radius": 1.28,
            "z_squash": 0.42,
            "interior_count": 9,
            "emit_core": False,
            "sub_tufts": [
                (Vector((-0.38, 0.16, 0.06)), 0.72, 10, 73),
                (Vector((0.30, -0.14, 0.10)), 0.68, 9, 74),
                (Vector((-0.12, 0.28, 0.08)), 0.66, 9, 75),
            ],
        },
        {
            "center": Vector((0.42, 0.12, 6.72)),
            "radius": 1.38,
            "z_squash": 0.42,
            "interior_count": 10,
            "emit_core": False,
            "sub_tufts": [
                (Vector((0.44, 0.14, 0.06)), 0.74, 10, 57),
                (Vector((-0.44, -0.16, 0.08)), 0.70, 9, 58),
                (Vector((0.08, 0.30, 0.10)), 0.68, 9, 59),
            ],
        },
    ]
    core, cards = _build_canopy_pair(
        "Blossom",
        masses,
        Vector((0.10, 0.02, 5.56)),
        3.20,
        8.05,
        3.55,
        seed=811,
        col_stops=BLOSSOM_STOPS,
        core_col=(0.62, 0.47, 0.61),
        core_mat="mat_canopy_core_blossom",
        leaf_mat="mat_foliage_blossom",
        cream_shift_stops=BLOSSOM_CREAM_STOPS,
        interior_size_range=(0.56, 0.72),
        outer_size_range=(0.64, 0.86),
        core_scale=0.16,
        max_horiz_radius=None,
        fallback_fork_core=Vector((0.12, 0.05, 4.08)),
        local_shade_weight=0.58,
    )
    return [trunk, core, cards]


def main() -> None:
    kit.reset_scene()
    objs = []
    objs.extend(_build_oak_full())
    objs.extend(_build_blossom_sweeping())
    objs.extend(_build_birch_slender())
    objs.extend(_build_cypress_spire())
    objs.extend(_build_apricot_golden())

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=OUT_PATH,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_tangents=True,
        export_texcoords=True,
        export_attributes=True,
        export_vertex_color="ACTIVE",
        export_materials="EXPORT",
        export_image_format="NONE",
    )
    print(
        f"[TreePackV3] Exported 5 Genshin tree archetypes (15 meshes) -> "
        f"{OUT_PATH} ({os.path.getsize(OUT_PATH) / 1024:.1f} KB)"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
