// F-441: the exported retarget + animated-pose contracts agree with AnimationController.cs and with themselves.
// The live Godot parity half is ATLAS_VERIFY_RETARGET_CONTRACT (RetargetContractVerify.cs) in godot_char_env_probes.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
const DIR = "game-client/assets/data/animations";
const RETARGET = `${DIR}/humanoid_retarget_v1.contract.json`;
const CLIPS = `${DIR}/humanoid_f_v1.contract.json`;
const POSES = `${DIR}/humanoid_f_v1_animated_poses.contract.json`;
const contract = JSON.parse(read(RETARGET));
const clipContract = JSON.parse(read(CLIPS));
const poses = JSON.parse(read(POSES));
const cs = read("game-client/src/World/AnimationController.cs");
const entry = JSON.parse(read("game-client/assets/manifest.json")).entries["anim:humanoid_f_v1"];

const csArray = (name) => {
  const m = cs.match(new RegExp(`${name} = \\{([^}]*)\\}`));
  assert.ok(m, `${name} not found in AnimationController.cs`);
  return [...m[1].matchAll(/"([^"]+)"/g)].map((x) => x[1]);
};
const csPairs = () => {
  const start = cs.indexOf("(string Source, string Master, int Child)[] Pairs =");
  const block = cs.slice(start, cs.indexOf("};", start));
  return [...block.matchAll(/\("(\w+)", "(\w+)", (-?\d+)\)/g)].map(([, source, master, child]) => ({ source, master, child: Number(child) }));
};

const qmul = ([ax, ay, az, aw], [bx, by, bz, bw]) => [
  aw * bx + ax * bw + ay * bz - az * by,
  aw * by - ax * bz + ay * bw + az * bx,
  aw * bz + ax * by - ay * bx + az * bw,
  aw * bw - ax * bx - ay * by - az * bz,
];
const qrot = (q, [x, y, z]) => qmul(qmul(q, [x, y, z, 0]), [-q[0], -q[1], -q[2], q[3]]).slice(0, 3);
const angleDeg = (a, b) => {
  const [x, y, z, w] = qmul(a, [-b[0], -b[1], -b[2], b[3]]);
  return (2 * Math.atan2(Math.hypot(x, y, z), Math.abs(w)) * 180) / Math.PI;
};
const close = (a, b, eps) => a.every((v, i) => Math.abs(v - b[i]) <= eps);

test("pairs, swing bones and prop slots equal KevinProfileRetargetModifier", () => {
  const pairs = csPairs();
  assert.equal(pairs.length, 22);
  assert.deepEqual(contract.pairs, pairs.map((p, index) => ({
    index, source: p.source, master: p.master, childIndex: p.child,
    leafParentIndex: pairs.findIndex((q) => q.child === index),
  })));
  assert.deepEqual(contract.swingBones, csArray("SwingBones"));
  assert.deepEqual(contract.swingBones, ["LeftUpperArm", "LeftLowerArm", "RightUpperArm", "RightLowerArm"]);
  assert.deepEqual(contract.propSlotBones, csArray("PropSlotBones"));
  assert.deepEqual(contract.propSlotBones, ["handslot.l", "handslot.r", "prop_weapon_r", "prop_shield_l"]);
  assert.match(cs, /Array\.IndexOf\(SwingBones, Pairs\[i\]\.Source\)/, "Bind must read the exported SwingBones list");
  assert.equal(contract.schemaVersion, 1);
  assert.equal(contract.id, "humanoid_retarget_v1");
  assert.equal(contract.rigProfile, "SkeletonProfileHumanoid");
  assert.ok(contract.bindFormula.includes("bind[i]"));
});

test("reference poses cover every source bone and its ancestors, and globals compose from locals", () => {
  const ref = contract.referencePoses;
  for (const { source } of contract.pairs) {
    for (let b = source; b !== null; b = ref[b]?.parent ?? null) assert.ok(ref[b], `${b} (ancestor of ${source}) missing`);
  }
  for (const [name, bone] of Object.entries(ref)) {
    assert.ok(Math.abs(Math.hypot(...bone.restQuat) - 1) < 1e-5, `${name} restQuat not unit`);
    const parent = bone.parent === null ? { globalRestPos: [0, 0, 0], globalRestQuat: [0, 0, 0, 1] } : ref[bone.parent];
    const pos = qrot(parent.globalRestQuat, bone.restPos).map((v, i) => v + parent.globalRestPos[i]);
    assert.ok(close(pos, bone.globalRestPos, 1e-5), `${name} globalRestPos does not compose`);
    assert.ok(angleDeg(qmul(parent.globalRestQuat, bone.restQuat), bone.globalRestQuat) < 1e-3, `${name} globalRestQuat does not compose`);
  }
  assert.equal(contract.hipsRestY, ref.Hips.globalRestPos[1]);
});

test("manifest anim:humanoid_f_v1 exposes rig profile, contracts and all 9 clips, keeping the old anims", () => {
  assert.equal(entry.visibility, "internal_rig");
  assert.equal(entry.rigProfile, "SkeletonProfileHumanoid");
  assert.deepEqual(entry.compatibleSkeletons, ["char_elf_f_base"]);
  assert.equal(entry.retargetContract, RETARGET);
  assert.equal(entry.clipContract, CLIPS);
  assert.equal(entry.animatedPoseContract, POSES);
  for (const p of [entry.retargetContract, entry.clipContract, entry.animatedPoseContract]) {
    assert.ok(existsSync(new URL(`../../${p}`, import.meta.url)), p);
  }
  assert.deepEqual(entry.clips, Object.keys(clipContract.clips));
  assert.deepEqual(entry.attacks, ["Attack_1H_1", "Attack_1H_2", "Attack_1H_3"]);
  assert.deepEqual(entry.anims, {
    idle: "Idle", walk: "Walk", run: "Run", combat_idle: "CombatIdle", attack: "Attack_1H_1", hit: "Hit", death: "Death",
  });
});

const OUTFITS = ["outfit:elf_f_glaze_singer", "outfit:elf_f_silvercrest_vanguard", "outfit:elf_f_hearthbloom_scout"];
const FRACTIONS = [0.05, 0.25, 0.45, 0.65, 0.85, 0.95];
const sampleOf = (doc, outfit, clip, fraction) =>
  doc.samples.find((s) => s.outfit === outfit && s.clip === clip && s.fraction === fraction);

/** Differences between a candidate pose set and the fixture, at the fixture's own tolerances (empty = match). */
function poseDiff(fixture, candidate) {
  const { positionM, angleDeg: tolDeg } = fixture.tolerances;
  const out = [];
  for (const ref of fixture.samples) {
    const got = sampleOf(candidate, ref.outfit, ref.clip, ref.fraction);
    if (!got) { out.push(`${ref.outfit} ${ref.clip}@${ref.fraction}: missing`); continue; }
    ref.pose.forEach((r, i) => {
      const g = got.pose[i];
      if (Math.hypot(r[0] - g[0], r[1] - g[1], r[2] - g[2]) > positionM
        || angleDeg(r.slice(3, 7), g.slice(3, 7)) > tolDeg || angleDeg(r.slice(7, 11), g.slice(7, 11)) > tolDeg) {
        out.push(`${ref.outfit} ${ref.clip}@${ref.fraction} ${fixture.bones[i]}`);
      }
    });
  }
  return out;
}

test("animated pose fixture: 3 outfits x 9 clips x 6 fractions over the 22 mapped master bones", () => {
  const clips = Object.keys(clipContract.clips);
  assert.equal(poses.schemaVersion, 1);
  assert.equal(poses.retargetContract, RETARGET);
  assert.equal(poses.clipContract, CLIPS);
  assert.deepEqual(poses.outfits.map((o) => o.key), OUTFITS);
  assert.deepEqual(poses.bones, contract.pairs.map((p) => p.master));
  assert.deepEqual(poses.sampleFractions, FRACTIONS);
  for (const j of ["Hips", "Head", "LeftHand", "RightHand", "LeftFoot", "RightFoot"]) assert.ok(poses.bones.includes(j), j);
  assert.equal(poses.coordinateSpace.handedness, "right-handed");
  assert.equal(poses.coordinateSpace.up, "+Y");
  assert.equal(poses.coordinateSpace.quaternionOrder, "xyzw");
  assert.equal(poses.tolerances.positionM, 0.002);
  assert.equal(poses.tolerances.angleDeg, 1);
  assert.equal(poses.poseLayout.length, 11);
  assert.equal(poses.samples.length, OUTFITS.length * clips.length * FRACTIONS.length);
  assert.equal(poses.sampleCount, poses.samples.length);
  for (const outfit of OUTFITS) for (const clip of clips) for (const f of FRACTIONS) {
    const s = sampleOf(poses, outfit, clip, f);
    assert.ok(s, `${outfit} ${clip}@${f}`);
    assert.ok(Math.abs(s.timeSec - clipContract.clips[clip].lengthSec * f) < 1e-5, `${clip}@${f} timeSec`);
    assert.equal(s.pose.length, 22);
    for (const row of s.pose) {
      assert.equal(row.length, 11);
      assert.ok(row.every(Number.isFinite));
      assert.ok(Math.abs(Math.hypot(...row.slice(3, 7)) - 1) < 1e-4 && Math.abs(Math.hypot(...row.slice(7, 11)) - 1) < 1e-4);
    }
  }
  assert.deepEqual(poseDiff(poses, poses), []);
});

test("the fixture catches Walk substituted for Attack_1H_2 (and every other clip swap)", () => {
  const swapped = structuredClone(poses);
  for (const s of swapped.samples) {
    if (s.clip === "Attack_1H_2") s.pose = sampleOf(poses, s.outfit, "Walk", s.fraction).pose;
  }
  const diff = poseDiff(poses, swapped);
  assert.ok(diff.length > 0 && diff.every((d) => d.includes("Attack_1H_2")), "Walk-for-Attack_1H_2 must fail on Attack_1H_2 only");
  const clips = Object.keys(clipContract.clips);
  for (const a of clips) for (const b of clips) {
    if (a >= b) continue;
    const worst = Math.max(...FRACTIONS.flatMap((f) => {
      const x = sampleOf(poses, OUTFITS[0], a, f).pose, y = sampleOf(poses, OUTFITS[0], b, f).pose;
      return x.map((r, i) => angleDeg(r.slice(3, 7), y[i].slice(3, 7)));
    }));
    assert.ok(worst > poses.tolerances.angleDeg, `${a} vs ${b} indistinguishable (${worst.toFixed(3)} deg)`);
  }
});
