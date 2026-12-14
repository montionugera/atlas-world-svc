# F-411 Godot 4.8 development migration

Use the adjacent reviewed spec and the three reviewed briefs under Shared/reviews/elf-motion-410/dev48-local/preflight. Audy 1dbaca9a with L220 allows execution independently of the F-410 merge. Wait for capacity and zero other active Atlas World lanes. Keep one claimed worktree, with one owner per step and one scoped commit per lane. Stop on any unexpected change, missing evidence or failure.

1. godot-core.md. Verify the real Maro Bell map and signed 4.8 Mono. Reproduce the current sandbox result using the matching pre-migration engine. Change only the two project files listed in godot-core.files. Restore then build per brief and compare imports on isolated copies.
2. tooling-tests.md. Before changing launchers, exercise negative cases from the spec. Implement selection and dependency updates only within tooling-tests.files. Run both Node suites and launcher checks including inherited and explicit overrides.
3. integrator.md. Update README.md only. Verify selection, separate rollback and Forge paths. Do not edit CI or other metadata.
4. For each commit run validate_org.py check-diff against its parent for the matching lane before any handoff. After integration run all five verification probes, Gate 1 and the separate performance gate on an idle machine. Record logs and request independent result audit before release integration. Never waive a failed check. If F-411 lands first, re-run F-410 Gate 1 against the 4.8 release base before its integration.

Preserve the signed 4.7.2 checkout option. No game publication, visual acceptance, bind, bake, shipping or promotion in this plan.

Require a clean checkout before each handoff. Stop if executable CI depends on an older engine. From fresh shells on separate copies, run scripts/run_playtest.sh --verify on both versions, including walking, running, attacking and relaunching. Record interactive validation only in a permitted session and separately from headless results.
