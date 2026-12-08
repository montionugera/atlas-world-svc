---
title: "Split precheck pipeline_char into 3 orthogonal sub-gates (manifest hygiene, godot char/env, town v3)"
id: F-320
status: refined
from_idea: I-406
---

# Split precheck pipeline_char into 3 orthogonal sub-gates (manifest hygiene, godot char/env, town v3)

Source: team_tasks #88 (TASK-GAME-IMP-W49-05-PRECHECK-SPLIT) + folded #78 (TASK-ATLASWORLD-PRECHECK-SELECTOR-TEST);
RSI-2026-W49-gina-01 Rev 3, Audy-aligned 06451fea.

## Problem

`scripts/precheck.sh` gates `pipeline_char_section()` on one monolithic `PIPELINE_CHAR_PATHS` regex. Any matching
change runs the whole ~606 s section: a catalog/audio/character PR (F-319, #40–#48) pays the 361 s
`town-v3-slice-check.sh`, and a pure `town_pipeline_v3` change (release 1.36) pays 240 s of four Godot char/env probes.

## Why now

Concurrent Gate 1 runs push host swap to 96 % (falsifier-findings row 22). The offline eval
(eval_precheck_split.py) shows 0 false negatives and 3,890 s saved over 25 real release/1.38 commits.

## Sketch

Three sections, each with its own path selector and `--print-*-selector` flag; `--print-pipeline-char-selector`
stays as the union. ATLAS_SKIP_STUDIO=1 fail-closed, raw_blob_guard, F-310 docs fast path and PRECHECK_FULL=1 unchanged.

| Sub-gate | Runs |
| --- | --- |
| manifest_hygiene_gate | studio_pull_required, check_asset_manifest, manifest/precheck node tests, asset-forge npm test + validate |
| godot_char_env_probes | maro-bell / godot-verify / anim-clips node tests, 4 Godot Mono probes |
| town_v3_slice_gate | town_v3.py bake --verify, town-v3-slice-check.sh |

Audy Tier-1 contract: (1) manifest selector covers all of `game-client/assets/` except `data/towns/*[-_]v3*`;
(2) town-v3 selector accepts case-insensitive `[-_]v3`; (3) tests assert each sub-gate's YES and NO under PRECHECK_FULL=0.

## Acceptance criteria

- [ ] `--print-manifest-hygiene-selector`, `--print-godot-char-env-selector`, `--print-town-v3-selector` print RUN/SKIP; `--print-pipeline-char-selector` still prints RUN for every path it did before.
- [ ] Under PRECHECK_FULL=0: manifests, render-spec, art-groups, .thumbs/index, studio-pull, precheck-docs-fastpath test → manifest YES, town v3 NO.
- [ ] Town plan diffs (`_v3` and `-v3`, any case) → town v3 YES, godot char/env NO.
- [ ] New GLB under game-client/assets/ → manifest YES + godot YES, town v3 NO.
- [ ] v3 town inventory JSON vs non-v3 asset inventory JSON route to their intended sub-gates.
- [ ] New town-v3 gate script, manifest check script and precheck.sh route to their intended sub-gates.
- [ ] Mixed .gitignore + Rust → manifest YES, godot NO, town v3 NO.
- [ ] PRECHECK_FULL=1 runs all three sub-gates; ATLAS_SKIP_STUDIO=1 still fails closed.
- [ ] Only scripts/precheck.sh and scripts/tests/precheck-pipeline-char.test.mjs change; Gate 1 passes.
