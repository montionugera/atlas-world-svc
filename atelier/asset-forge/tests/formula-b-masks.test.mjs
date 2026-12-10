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
texels = {"peach_skin": (0.93, 0.78, 0.70), "face_skin": (0.95, 0.78, 0.69), "cream_coat": (0.95, 0.93, 0.87),
          "gold_trim": (0.80, 0.60, 0.25), "navy": (0.10, 0.14, 0.35), "slate": (0.55, 0.57, 0.60), "dark_skin": (0.30, 0.22, 0.18)}
skin = skin_like_mask(np.array(list(texels.values()), dtype=np.float32))
px = 64
white = np.full((px * px, 3), 0.95, np.float32)
white[np.arange(px * px) % px < 8] = (0.10, 0.14, 0.35)
white[32 * px + 32] = (0.10, 0.14, 0.35)
navy = np.full((px * px, 3), (0.10, 0.14, 0.35), np.float32)
print("RESULT " + json.dumps({"skin": dict(zip(texels, map(bool, skin))),
      "speck": bool(bleed_mask(white, px)[32 * px + 32]), "band": int(bleed_mask(white, px)[np.arange(px * px) % px < 4].sum()),
      "navy_field": int(bleed_mask(navy, px).sum())}))
`;

test(
  "painted-skin mask takes peach skin only; bleed mask takes navy specks inside white only",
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
      navy: false,
      slate: false,
      dark_skin: false,
    });
    assert.equal(out.speck, true);
    assert.equal(out.band, 0);
    assert.equal(out.navy_field, 0);
  },
);
