---
title: "Centralize playable character scale SSoT in asset-forge"
id: F-392
status: refined
from_idea: I-479
---

# Centralize playable character scale SSoT in asset-forge

## Problem

Deprecated heights (0.94, 1.10, 1.65, [1.6, 2.0]) and the legacy chibiPlayer kind are hardcoded across atelier/asset-forge (forge.config.json, five scripts, MODULAR_CHARACTER_PIPELINE.md). Owner decision 2026-10-31: playerScaleAnchor slim_adventurer 1.05 m, range [0.90, 1.20].

## Why now

Scale/height confusion keeps recurring; one source of truth prevents drift.

## Sketch

forge.config.json playerScaleAnchor is the SSoT; scripts/scale_anchor.py exports it; validate.mjs resolves player height ranges from it; a drift test guards it. Lane tooling-tests: atelier/asset-forge/** only.

## Acceptance criteria

- [ ] scale_anchor.py exports TARGET_HEIGHT_M=1.05, HEIGHT_MIN_M=0.90, HEIGHT_MAX_M=1.20, ARCHETYPE=slim_adventurer from forge.config.json
- [ ] No hardcoded default=0.94, "height_meters": 0.94 or BODY_TOP_M = 1.10 in asset-forge/scripts/*.py
- [ ] No playable character kind advertises [1.6, 2.0]
- [ ] tests/scale-ssot.test.mjs passes and asset-forge npm test is 100% green
- [ ] Docs reference playerScaleAnchor instead of 0.94m/1.65m
