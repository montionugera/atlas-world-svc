---
title: "Align stale Neon-only model wording in 3 studio docs"
id: F-369
status: refined
from_idea: I-456
---

# Align stale Neon-only model wording in 3 studio docs

## Problem

AGENTS.md, .agents/skills/atlas-studio-cos/SKILL.md and .claude/agents/chief-of-staff.md still describe the pre-2026-12-04 Neon-only model routing. The canonical Claude-First policy is in .claude/rules/3d-env-town.md (lines 26-29, 55).

## Why now

The docs contradict the canonical rule and mislead agents routing 3D and CoS work.

## Sketch

Docs-only edit of exactly those 3 files (<= 80 lines changed); no code, tests or gates.

## Acceptance criteria

- [ ] The 3 files match the Claude-First policy (opus / fable medium+ / sonnet, AGY gemini-4-neon-high overflow only, Codex gpt-6.1-terra medium, no teamwork mode, no extra-high effort)
- [ ] git diff --name-only lists only those 3 files
- [ ] Gate 1 passes
