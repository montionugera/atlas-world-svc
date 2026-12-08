# F-349 plan

Brief: /Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-2d-rescale-1to2p5-wave1-tooling-tests.md (Rev 2).

1. step5_qa_gate.resolve_px_per_km + km_to_px/frame_px honour frame px_per_km.
2. world_topology_gates: ALLOWED_TOPOLOGY_SHA256S + scaled COAST/SAMPLE constants.
3. continent_step0_3_pipeline: scale from L0 px_per_km (STEP_M, km constants, vertical relief); frame px_per_km only when != 100.
4. step4_road_pipeline / export_step4_vector_viewer / road_shape_guardrail: per-frame STEP_M, scaled smoothing, dynamic scalebar.
5. early_map_parity + Step 5 renderers dynamic px_per_km.
6. Tests scale-agnostic; tmp_path 1:2.5 end-to-end proof.
7. Byte-identical regen check at 100 px/km; pytest + node suites + Gate 1; ship.
