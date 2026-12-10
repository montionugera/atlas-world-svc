// F-394: build_formula_b_character.py texel masks (painted-skin re-tint, navy bake bleed) on synthetic texels.
// The masks need numpy, which only Blender's Python carries here; the test skips where Blender is absent (CI).
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPTS = join(dirname(fileURLToPath(import.meta.url)), "..", "scripts");
const hasBlender = spawnSync("blender", ["--version"]).status === 0;

const PY = `
import sys, json
sys.path.insert(0, ${JSON.stringify(SCRIPTS)})
import numpy as np
from build_formula_b_character import skin_like_mask, bleed_mask
ref = np.array((0.96, 0.80, 0.72), dtype=np.float32)
texels = {"peach_skin": (0.93, 0.78, 0.70), "face_skin": (0.95, 0.79, 0.71), "cream_coat": (0.95, 0.93, 0.87),
          "gold_trim": (0.80, 0.60, 0.25), "pale_gold": (0.85, 0.75, 0.50), "tan_leather": (0.78, 0.62, 0.45),
          "rose_gold": (0.88, 0.70, 0.60), "navy": (0.10, 0.14, 0.35), "slate": (0.55, 0.57, 0.60),
          "dark_skin": (0.30, 0.22, 0.18)}
skin = skin_like_mask(np.array(list(texels.values()), dtype=np.float32), ref)
px, navy = 128, (0.10, 0.14, 0.35)
g = np.full((px, px, 3), 0.95, np.float32)
g[:, :8] = navy                 # edge band
g[20:24, 30:110] = navy         # 4-texel stripe
g[40:50, 30:110] = navy         # 10-texel band
g[70:97, 30:110] = navy         # 27-texel band
g[105:117, 60:72] = navy        # 12x12 bake blotch
g[110, 100] = navy              # single speck
m = bleed_mask(g.reshape(-1, 3), px).reshape(px, px)
print("RESULT " + json.dumps({"skin": dict(zip(texels, map(bool, skin))),
      "designed": int(m[:, :8].sum() + m[20:24].sum() + m[40:50].sum() + m[70:97].sum()),
      "blotch": int(m[105:117, 60:72].sum()), "speck": bool(m[110, 100]),
      "navy_field": int(bleed_mask(np.tile(np.float32(navy), (px * px, 1)), px).sum())}))
`;

test(
  "painted-skin mask takes peach skin only; bleed mask takes compact navy blobs inside white, never designed bands",
  { skip: !hasBlender && "blender not on PATH" },
  () => {
    const r = spawnSync(
      "blender",
      ["-b", "--factory-startup", "--python-expr", PY],
      { encoding: "utf8" },
    );
    const line = r.stdout.split("\n").find((l) => l.startsWith("RESULT "));
    assert.ok(line, r.stderr || r.stdout);
    const out = JSON.parse(line.slice(7));
    assert.deepEqual(out.skin, {
      peach_skin: true,
      face_skin: true,
      cream_coat: false,
      gold_trim: false,
      pale_gold: false,
      tan_leather: false,
      rose_gold: true, // skin by colour alone; the builder re-tints skin-bone faces only
      navy: false,
      slate: false,
      dark_skin: false,
    });
    assert.equal(out.designed, 0, "designed navy bands and stripes are kept");
    assert.equal(out.blotch, 144, "a compact bake blotch is filled");
    assert.equal(out.speck, true);
    assert.equal(out.navy_field, 0);
  },
);
