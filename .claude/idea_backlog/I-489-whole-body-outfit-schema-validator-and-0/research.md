# Whole-body outfit schema, validator and $0 capped-scalp pilot (Wave 1A #336) — research notes

- `char_elf_f_base.glb` (F-386, studio-cache): FaceMesh (9 primitives, 5 eye morphs, Body_00_SKIN scalp/neck up to
  y 1.371) + BodyTorso/Arms/Legs/Hands/Feet; 24 master joints + handslot extras; already bald (hair is a socket GLB).
- Formula B gates (`formula_b_gates.mjs`, neck rim) stay for `outfitPart`; `wholeBodyOutfit` has no neck cut.
- Wave 1B (Godot: `ModularAvatarAssembler.cs`, `WardrobeModal.cs`, `ModularOutfitVerify.cs`,
  `character_face.gdshader`) is a separate lane and out of scope here.
