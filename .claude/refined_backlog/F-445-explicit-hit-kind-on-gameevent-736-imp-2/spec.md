---
title: "Explicit hit_kind on GameEvent (#736 IMP-2026-W51-game_world-02)"
id: F-445
from_idea: I-534
status: refined
---

# Explicit hit_kind on GameEvent (#736, IMP-2026-W51-game_world-02)

Source brief: OpenBot/Shared/briefs/atlas-hit-kind-736.md (owner-approved requirements).

## Problem
HeroLiveDriver tells a melee hit from a deflected bolt by damage size, so equal damage is misread.

## Design
- Schema: `enum HitKind : ubyte { Unknown=0, Melee=1, DeflectedBolt=2, Projectile=3, Skill=4 }`, appended last on `GameEvent`.
- Server: a parried projectile's hits (and the parry record) are DeflectedBolt; mob melee swings (short projectiles, marker `MeleeSwing`) and sword hits are Melee; other bolts Projectile; skill zones Skill; Kill is Unknown.
- Client: HeroLiveDriver reads hit_kind first; Unknown keeps the damage-size heuristic.

## Acceptance criteria
- [ ] Old payloads without hit_kind decode to Unknown.
- [ ] All generated bindings (Rust, C#, contracts TS, react-client TS) regenerated.
- [ ] Rust tests: equal-damage Melee and DeflectedBolt are told apart.
- [ ] HeroM1aVerify: equal-damage Melee vs DeflectedBolt, and legacy Unknown.
- [ ] cargo test/clippy, dotnet build, contracts build/test, HeroM1a verify pass.
