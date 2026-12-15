---
title: "Playtest ground checks against terrain height for avatar and 40 mobs with separated scale and HP assertions"
id: F-410
status: refined
from_idea: I-500
---

# Playtest ground checks against terrain height for avatar and 40 mobs with separated scale and HP assertions

## Problem
PlaytestSandboxVerify.cs:78-98,745-755 in game-client/src/World compares Y to zero and groups mob failures. See feature48.log for four failures including heights 2.244–2.256 m. The grouped failure does not isolate its cause.
## Why now
scripts/precheck.sh:700-704 requires a passing sandbox before the SDK migration. Correct the verifier on 4.7.2 first.
## Sketch
Use the active map, physics world and walkable surface at the avatar's XZ in world coordinates. For mobs check terrain spawn (game-client/src/World/Batch1SandboxArena.cs:166) separately from walkable surface. Use terrain as the spawn criterion for terrain-only mobs, including under an overlay. Require a valid map and physics world before sampling. Stop on unexplained discrepancies. Inspect the existing sampling pattern in game-client/src/World/PlaytestSandboxRoot.cs:271. Resolve stacked floors from known ground context independent of the measured Y. Reject unavailable, ambiguous, fallback-only or nonfinite samples. Preserve the existing foot check. Do not move actors, change assets, relax limits or edit runtime behavior. Limit godot-char-battle to PlaytestSandboxVerify.cs using the existing MapDocument property. Stop for review if reliable sampling needs additional scope.
## Acceptance criteria
- [ ] Capture pre-fix failures on signed 4.7.2 and report expected, actual and signed difference for spawn, walk, run and every mob. Absolute differences must be strictly below 20 mm for avatar and 50 mm for mobs.
- [ ] Require exactly 40 distinct expected mobs. Independently report ground, unity scale, animation and required nodes, HP label above mesh and valid fill bar separately, reporting both heights in the mesh frame. Missing nodes fail safely. Inspect real failures separately.
- [ ] Prove raised and flat surfaces pass, positive and negative boundary and over-limit errors fail, and invalid samples, missing mob, incorrect scale or HP placement fail independently. Run controls in isolated copies.
- [ ] Require all existing checks and a real sandbox PASS with 4.7.2 plus Gate 1. Keep the fix separate on release/1.45 before I-499. Revert only this verification change if invalid. No production promotion.

- [ ] Test stacked surfaces at identical XZ. Reject placement on the wrong layer. Distinguish a valid terrain-only mob from an avatar on an overlaid path. With a duplicate replacing one of 40 mobs or a freed first root, record failure before any unsafe combat access.

## Appendix — spec review
2026-12-12. Tech, QA and product. Four findings consolidated into three controls for terrain vs walkable, stacked surfaces and actor integrity. Facts 5/5. Falsifier required valid world context and separate HP diagnostics. No diagrams. Scoped review passed. No owner approval implied.
