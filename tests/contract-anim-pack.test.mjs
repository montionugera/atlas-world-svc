import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url));
const sha256 = (data) => createHash("sha256").update(data).digest("hex");

const RES = "game-client/assets/characters/animations/kevin_f_basic_motions_2_6.res";
const LOCKED = "3e8f557ebb0dc286c5a551f4c3c01d6ce19741cf93f2d9dc606f218bedeb78bc";
const pack = JSON.parse(read("tools/anim_pack/anim_pack_humanoid_f.json"));
const provenance = JSON.parse(read(`${RES}.provenance.json`));

test("anim pack res SHA matches the lock, sidecar, provenance and bytes on disk", () => {
  assert.equal(pack.res_sha256, LOCKED);
  assert.equal(read(`${RES}.sha256`).toString().split(/\s+/)[0], LOCKED);
  assert.equal(provenance.res_sha256, LOCKED);
  assert.equal(sha256(read(RES)), LOCKED);
});

test("anim pack clip table matches provenance", () => {
  const inputs = {
    "mixamo_f_idle_classic.glb": provenance.source.idle,
    "kevin_f_basic_motions_2_6.glb": provenance.source,
  };
  assert.deepEqual(pack.clips.map((c) => c.name), Object.keys(provenance.clips));
  for (const clip of pack.clips) {
    const { source, length_s, loop_mode, tracks } = clip;
    assert.deepEqual({ source, length_s, loop_mode, tracks }, {
      length_s: provenance.clips[clip.name].length_s,
      loop_mode: provenance.clips[clip.name].loop_mode,
      tracks: provenance.clips[clip.name].tracks,
      source: provenance.clips[clip.name].source,
    });
    assert.equal(clip.source_path, inputs[source].glb);
    assert.equal(clip.glb_sha256, inputs[source].glb_sha256);
  }
  assert.equal(pack.godot_version, provenance.godot_version);
  assert.equal(pack.bone_map_profile, provenance.import.bone_map_profile);
});

test("build_res.gd is byte-identical to the script recorded in provenance", () => {
  const script = read("tools/anim_pack/build_res.gd");
  assert.equal(script.toString(), provenance.build.script_source);
  assert.equal(sha256(script), provenance.build.script_sha256);
});

const SOURCES = {
  mixamo_idle: "37d9ab50c250c1083a17a5a410b9850c9b53e899a0f73f95202ce86aa1bb8ee0",
  kevin_basic: "307fda6a680c264f3a117e892174e467d7855ec58f541c817ea44d2d320e680d",
  kevin_melee: "026380c3665866b396f80f14e65f6927bcaa9608adb63055cae276f815e274c5",
};
const APPROVED = {
  Idle: { source: "mixamo_idle", lengthSec: 10.0, tracks: 53, loop: true },
  Walk: { source: "kevin_basic", lengthSec: 0.8, tracks: 56, loop: true },
  Run: { source: "kevin_basic", lengthSec: 0.6, tracks: 56, loop: true },
  CombatIdle: { source: "kevin_melee", lengthSec: 1.3333334, tracks: 57, loop: true },
  Attack_1H_1: { source: "kevin_melee", lengthSec: 1.1, tracks: 57, loop: false },
  Attack_1H_2: { source: "kevin_melee", lengthSec: 1.4, tracks: 57, loop: false },
  Attack_1H_3: { source: "kevin_melee", lengthSec: 1.3, tracks: 57, loop: false },
  Hit: { source: "kevin_melee", lengthSec: 1.0, tracks: 57, loop: false },
  Death: { source: "kevin_melee", lengthSec: 1.5, tracks: 57, loop: false },
};
const V1_PINS = "tools/anim_pack/anim_pack_humanoid_f_v1.json";
const V1_CONTRACT = "game-client/assets/characters/animations/humanoid_f_v1.contract.json";
const V1_CS = "game-client/src/World/HumanoidAnimPack.cs";

const withoutSource = (clips) =>
  Object.fromEntries(Object.entries(clips).map(([n, { source, ...rest }]) => [n, rest]));

// Returns the list of differences between a pins document and the approved table (empty = identical).
function pinsDiff(pins, approved = APPROVED) {
  const out = [];
  for (const [name, want] of Object.entries(approved)) {
    const got = pins.clips?.[name];
    if (!got) { out.push(`${name}: missing`); continue; }
    for (const field of ["source", "lengthSec", "tracks", "loop"]) {
      if (got[field] !== want[field]) out.push(`${name}.${field}: ${got[field]} != ${want[field]}`);
    }
  }
  for (const name of Object.keys(pins.clips ?? {})) if (!(name in approved)) out.push(`${name}: not approved`);
  for (const [s, sha] of Object.entries(SOURCES)) if (pins.sources?.[s]?.sha256 !== sha) out.push(`sources.${s}.sha256`);
  return out;
}

test("v1 pins equal the approved clip table and source SHAs", () => {
  assert.deepEqual(pinsDiff(JSON.parse(read(V1_PINS))), []);
});

test("editing the pins alone is rejected (swapped Idle or edited Idle tracks)", () => {
  const pins = JSON.parse(read(V1_PINS));
  const swapped = structuredClone(pins);
  Object.assign(swapped.clips.Idle, { source: "kevin_basic", lengthSec: 2.7, tracks: 56 });
  assert.ok(pinsDiff(swapped).some((d) => d.startsWith("Idle.source")));
  const tracks = structuredClone(pins);
  tracks.clips.Idle.tracks = 56;
  assert.deepEqual(pinsDiff(tracks), ["Idle.tracks: 56 != 53"]);
  const sha = structuredClone(pins);
  sha.sources.mixamo_idle.sha256 = SOURCES.kevin_basic;
  assert.deepEqual(pinsDiff(sha), ["sources.mixamo_idle.sha256"]);
});

test("frozen contract.json equals the approved table exactly", () => {
  assert.deepEqual(JSON.parse(read(V1_CONTRACT)), { clips: withoutSource(APPROVED) });
});

test("HumanoidAnimPack.cs Table equals the approved table", () => {
  const src = read(V1_CS).toString();
  const block = src.slice(src.indexOf("Table = new"), src.indexOf("};", src.indexOf("Table = new")));
  assert.equal((block.match(/\["/g) ?? []).length, Object.keys(APPROVED).length, "every Table row must use the literal new(len, tracks, loop) form");
  const rows = [...block.matchAll(/\["(\w+)"\]\s*=\s*new\(\s*([\d.]+)\s*,\s*(\d+)\s*,\s*(true|false)\s*\)/g)];
  const table = Object.fromEntries(rows.map(([, n, len, tr, loop]) => [n, { lengthSec: Number(len), tracks: Number(tr), loop: loop === "true" }]));
  assert.deepEqual(table, withoutSource(APPROVED));
});

test("v1 builder and verifier carry no debug switches", () => {
  for (const f of ["animlib", "build_glb_v1", "verify_glb_v1"]) {
    assert.doesNotMatch(read(`tools/anim_pack/${f}.gd`).toString(), /get_environment/);
  }
});
