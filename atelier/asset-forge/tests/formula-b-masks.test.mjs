// F-394: build_formula_b_character.py painted-skin re-tint mask on synthetic texels.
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
from build_formula_b_character import skin_like_mask
ref = np.array((0.96, 0.80, 0.72), dtype=np.float32)
texels = {"peach_skin": (0.93, 0.78, 0.70), "face_skin": (0.95, 0.79, 0.71), "cream_coat": (0.95, 0.93, 0.87),
          "gold_trim": (0.80, 0.60, 0.25), "pale_gold": (0.85, 0.75, 0.50), "tan_leather": (0.78, 0.62, 0.45),
          "rose_gold": (0.88, 0.70, 0.60), "navy": (0.10, 0.14, 0.35), "slate": (0.55, 0.57, 0.60),
          "dark_skin": (0.30, 0.22, 0.18)}
skin = skin_like_mask(np.array(list(texels.values()), dtype=np.float32), ref)
print("RESULT " + json.dumps({"skin": dict(zip(texels, map(bool, skin)))}))
`;

test(
  "painted-skin mask takes peach skin only",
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
  },
);

// F-395: boot skinning, crown-coloured mannequin skin and the collar top, on synthetic geometry.
const PY_F395 = `
import sys, json
sys.path.insert(0, ${JSON.stringify(SCRIPTS)})
import numpy as np
from build_formula_b_character import foot_shares, crown_mask, collar_top
feet = {1: ((0.039, 0.026, 0.1155), (0.040, -0.067, 0.062)), -1: ((-0.039, 0.026, 0.1155), (-0.040, -0.067, 0.062))}
pts = {"heel_l": (0.039, 0.06, 0.02), "sole_l": (0.039, 0.0, 0.01), "ball_l": (0.040, -0.067, 0.02),
       "toe_mid_l": (0.040, -0.082, 0.02), "tip_l": (0.040, -0.12, 0.02), "heel_r": (-0.039, 0.06, 0.02),
       "tip_r": (-0.040, -0.12, 0.02), "ankle_l": (0.039, 0.026, 0.1155), "shin_l": (0.039, 0.026, 0.16),
       "hem_front_l": (0.04, -0.07, 0.104), "hem_side_l": (0.13, 0.02, 0.104), "hem_tail_l": (0.06, -0.03, 0.11),
       "midline": (0.0, -0.05, 0.02), "toe_far_l": (0.040, -0.115, 0.01),
       "instep_l": (0.040, -0.03, 0.095), "instep_high_l": (0.040, 0.0, 0.13)}
V = np.array(list(pts.values()))
tail = np.zeros(len(V)); tail[list(pts).index("hem_tail_l")] = 0.4; tail[list(pts).index("toe_far_l")] = 0.4
for k in ("hem_front_l", "hem_side_l"): tail[list(pts).index(k)] = 0.9
side, foot, toe = foot_shares(V, feet, tail)
ray = np.array([(0.040, y, 0.02) for y in np.linspace(0.06, -0.13, 40)])
_, rf, rt = foot_shares(ray, feet)
peach, grey = np.array((0.988, 0.898, 0.867)), np.array((0.835, 0.835, 0.835))
tex = np.array([(0.984, 0.89, 0.855), (0.988, 0.953, 0.937), (0.97, 0.95, 0.92), (0.20, 0.21, 0.42), (0.83, 0.83, 0.84)])
rng = np.random.default_rng(7)
def figure(collar_frac, skin, cloth):
    H = 1.9
    z = rng.uniform(0, H, 60000); a = rng.uniform(0, 2 * np.pi, len(z))
    f = z / H
    r = np.where(f < 0.80, 0.12, np.where(f < collar_frac, 0.06, np.where(f < 0.90, 0.04, 0.10)))
    V = np.stack([r * np.cos(a), r * np.sin(a), z], 1)
    rgb = np.where((f >= collar_frac)[:, None], skin, cloth).astype(np.float32)
    return V, rgb
res = {}
for name, skin in (("peach", peach), ("grey", grey)):
    V2, rgb = figure(0.873, skin, np.array((0.20, 0.21, 0.42)))
    res[name] = round((collar_top(V2, rgb)[0] - V2[:, 2].min()) / np.ptp(V2[:, 2]), 4)
print("RESULT " + json.dumps({"pts": {k: [int(s), round(float(f), 3), round(float(t), 3)] for k, s, f, t in zip(pts, side, foot, toe)},
      "toe_ray": [round(float(x), 4) for x in rt], "foot_ray": [round(float(x), 4) for x in rf],
      "peach": [bool(x) for x in crown_mask(tex, peach)], "grey": [bool(x) for x in crown_mask(tex, grey)], "collar": res}))
`;

test(
  "F-395 boot weights: own side only, robe hem never on a foot, monotonic toe blend; crown skin mask; collar top",
  { skip: !hasBlender && "blender not on PATH" },
  () => {
    const r = spawnSync(
      "blender",
      ["-b", "--factory-startup", "--python-expr", PY_F395],
      { encoding: "utf8" },
    );
    const line = r.stdout.split("\n").find((l) => l.startsWith("RESULT "));
    assert.ok(line, r.stderr || r.stdout);
    const out = JSON.parse(line.slice(7));
    const p = out.pts;
    for (const k of [
      "heel_l",
      "sole_l",
      "ball_l",
      "toe_mid_l",
      "tip_l",
      "ankle_l",
    ])
      assert.equal(p[k][0], 1, `${k} is a left boot vertex`);
    for (const k of ["heel_r", "tip_r"])
      assert.equal(p[k][0], -1, `${k} is a right boot vertex`);
    assert.equal(
      p.toe_far_l[0],
      1,
      "a toe tip far from the ankle core stays boot even when hem separation marks it",
    );
    for (const k of ["hem_front_l", "hem_side_l", "hem_tail_l", "shin_l"])
      assert.equal(p[k][0], 0, `${k} never rides a foot`);
    assert.equal(
      p.midline[0],
      1,
      "x = 0 falls to the left hemisphere, never both",
    );
    assert.deepEqual(
      [p.heel_l[2], p.sole_l[2], p.ball_l[2]],
      [0, 0, 0],
      "heel, arch and ball stay on Foot",
    );
    assert.equal(p.tip_l[2], 1, "the toe tip is all ToeBase");
    assert.ok(
      p.toe_mid_l[2] > 0 && p.toe_mid_l[2] < 1,
      "the toe blend is gradual",
    );
    assert.equal(p.ankle_l[1], 1, "at the ankle joint the boot is all foot");
    assert.equal(
      p.instep_l[1],
      1,
      "the instep under the ankle joint is all foot (no Foot/Leg step over the ball)",
    );
    assert.ok(
      p.instep_high_l[1] > 0 && p.instep_high_l[1] < 1,
      "over the ankle the boot fades from foot to leg",
    );
    out.toe_ray
      .slice(1)
      .forEach((t, i) =>
        assert.ok(
          t >= out.toe_ray[i],
          `toe share never drops going forward (${i})`,
        ),
      );
    assert.ok(
      out.foot_ray.every((f) => f === 1),
      "the sole is fully on the foot",
    );
    // peach skin, white cloth, cream cloth, navy, grey: white sits ~0.09 from a peach crown and stays cloth
    assert.deepEqual(out.peach, [true, false, false, false, false]);
    assert.deepEqual(out.grey, [false, false, false, false, true]);
    for (const k of ["peach", "grey"])
      assert.ok(
        Math.abs(out.collar[k] - 0.873) < 0.004,
        `${k} mannequin: collar top ${out.collar[k]} at the cloth edge (0.873 H)`,
      );
  },
);

// F-397: inner-chest arm weight moves to the spine pair around the vertex height; shoulders keep their blend.
const PY_F397 = `
import sys, json
sys.path.insert(0, ${JSON.stringify(SCRIPTS)})
from build_formula_b_character import sanitize_torso_weights
spine = {"Spine": 0.80, "Spine01": 0.90, "Spine02": 1.00}
pts = {"bust": (0.03, -0.08, 0.95), "midline_high": (0.0, -0.05, 1.05), "side": (0.08, -0.05, 0.95),
       "shoulder": (0.10, 0.0, 1.0), "belly": (0.02, -0.07, 0.80), "no_arm": (0.01, -0.08, 0.95)}
arm = [("LeftArm", 0.7), ("Spine02", 0.3)]
R = [arm, [("RightArm", 0.5), ("neck", 0.5)], arm, arm, arm, [("Spine01", 1.0)]]
out = sanitize_torso_weights(list(pts.values()), R, spine)
print("RESULT " + json.dumps({k: (dict(out[i]) if i in out else None) for i, k in enumerate(pts)}))
`;

test(
  "F-397 torso weights: inner-chest arm weight goes to Spine bones, rows sum to 1, shoulders untouched",
  { skip: !hasBlender && "blender not on PATH" },
  () => {
    const r = spawnSync(
      "blender",
      ["-b", "--factory-startup", "--python-expr", PY_F397],
      { encoding: "utf8" },
    );
    const line = r.stdout.split("\n").find((l) => l.startsWith("RESULT "));
    assert.ok(line, r.stderr || r.stdout);
    const out = JSON.parse(line.slice(7));
    const sum = (row) => Object.values(row).reduce((s, w) => s + w, 0);
    assert.equal(out.bust.LeftArm, undefined, "no arm weight left on the bust");
    assert.ok(
      Math.abs(out.bust.Spine01 - 0.35) < 1e-9,
      JSON.stringify(out.bust),
    );
    assert.ok(
      Math.abs(out.bust.Spine02 - 0.65) < 1e-9,
      JSON.stringify(out.bust),
    );
    assert.equal(out.midline_high.RightArm, undefined);
    assert.ok(out.midline_high.Spine02 > 0.49 && out.midline_high.neck === 0.5);
    assert.ok(
      out.side.LeftArm > 0 && out.side.LeftArm < 0.7,
      "between the midline and the shoulder the arm share fades",
    );
    assert.equal(out.shoulder, null, "a shoulder vertex keeps its arm weight");
    assert.equal(out.belly, null, "under the chest band nothing changes");
    assert.equal(out.no_arm, null, "a row without arm weight is untouched");
    for (const k of ["bust", "midline_high", "side"])
      assert.ok(Math.abs(sum(out[k]) - 1) < 1e-9, `${k} sums to 1`);
  },
);

// F-398: the Vanguard rear hip hem blends LeftUpLeg/RightUpLeg across x = 0 with a midline Hips share.
const PY_F398 = `
import sys, json
sys.path.insert(0, ${JSON.stringify(SCRIPTS)})
from build_formula_b_character import blend_rear_midline
pts = {"mid": (0.0, 0.08, 0.65), "left_in": (0.03, 0.08, 0.65), "edge": (0.045, 0.08, 0.65),
       "front": (0.0, -0.08, 0.65), "high": (0.0, 0.08, 0.85), "no_leg": (0.0, 0.08, 0.65)}
R = [[("RightUpLeg", 1.0)], [("LeftUpLeg", 1.0)], [("LeftUpLeg", 1.0)], [("RightUpLeg", 1.0)],
     [("RightUpLeg", 1.0)], [("Hips", 1.0)]]
out = blend_rear_midline(list(pts.values()), R)
print("RESULT " + json.dumps({k: (dict(out[i]) if i in out else None) for i, k in enumerate(pts)}))
`;

test(
  "F-398 rear midline: x = 0 splits UpLeg evenly with Hips 0.5, fades to none at |x| = 0.045, front untouched",
  { skip: !hasBlender && "blender not on PATH" },
  () => {
    const r = spawnSync(
      "blender",
      ["-b", "--factory-startup", "--python-expr", PY_F398],
      { encoding: "utf8" },
    );
    const line = r.stdout.split("\n").find((l) => l.startsWith("RESULT "));
    assert.ok(line, r.stderr || r.stdout);
    const out = JSON.parse(line.slice(7));
    const near = (a, b) => Math.abs(a - b) < 1e-9;
    assert.ok(near(out.mid.Hips, 0.5), JSON.stringify(out.mid));
    assert.ok(near(out.mid.LeftUpLeg, 0.25) && near(out.mid.RightUpLeg, 0.25));
    assert.ok(
      out.left_in.LeftUpLeg > out.left_in.RightUpLeg &&
        out.left_in.Hips > 0 &&
        out.left_in.Hips < 0.5,
      JSON.stringify(out.left_in),
    );
    for (const k of ["edge", "front", "high", "no_leg"])
      assert.equal(out[k], null, `${k} untouched`);
    for (const k of ["mid", "left_in"])
      assert.ok(
        near(
          Object.values(out[k]).reduce((s, w) => s + w, 0),
          1,
        ),
        `${k} sums to 1`,
      );
  },
);
