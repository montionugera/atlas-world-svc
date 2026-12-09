# Character pipeline v2 W2A: female elf modular pilot GLBs (Blender exporter) Implementation Plan

Single-file tooling task (one coupled script, so inline instead of subagent-driven).

1. Write `atelier/asset-forge/scripts/build_elf_modular_pilot.py`: one joint table shared by every export, loft/ellipsoid/box/face-decal/cape-sheet primitives, distance-based skinning (at most 4 influences), FaceMesh eye morphs, 5 procedural clips, and an in-script budget assert (tris, bytes, combined equipped totals).
2. Run it: `/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python atelier/asset-forge/scripts/build_elf_modular_pilot.py -- --out-dir game-client/studio-cache`.
3. Stamp: `node atelier/asset-forge/stamp.mjs <glb> --blender 4.5.11 --blend-sha <sha256 of the script>` for each of the 4 files.
4. Validate: base `--kind pipelineCharacter --anims '{"idle":"idle","walk":"walk","run":"run","attack":"attack","death":"death"}'`, hair `--kind hairPart`, outfits `--kind outfitPart --base-glb game-client/studio-cache/char_elf_f_base.glb`; then `normalize-characters.mjs --dry` on all 4.
5. Independent visual check of Blender renders (front/side/back/3-4/run/attack for base and both outfits), one fix round, one scoped re-review; one code review of the script.
6. `psrw ship --no-deploy`.
