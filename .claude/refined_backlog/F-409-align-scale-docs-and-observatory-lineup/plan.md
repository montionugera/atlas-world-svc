# F-409 Align scale docs and Observatory lineup to 1.40 m scale law — Plan

SSoT: `content/studio/world_history_and_concept.json#character_scale_law` (1.40 m ref, 1.10–1.60 m band).

1. Test first: `scripts/tests/scale-law-docs.test.mjs` (stale scan of the 11 docs, synthetic fixtures,
   vm-loaded `renderPlayerLineupSvg` with a 1.25 m anchor). Expect FAIL on current tree.
2. Observatory: `renderPlayerLineupSvg(proposal, scaleAnchor)`; caller passes the resolved anchor;
   Scale Law Visualizer heading/label read `character_scale_law`.
3. Rewrite scale lines in the 11 docs (integrator lane).
4. Wire the test into `scripts/precheck.sh` full plan + docs fast path.
5. `.claude/team-org.json`: integrator owns `.claude/agents/*.md`, `.agents/skills/*/SKILL.md`, `.cursor/rules/*.mdc`.
6. Verify: test, mutation check, `validate_org.py validate` + `check-diff`, Gate 1, then `psrw ship --no-deploy`.
