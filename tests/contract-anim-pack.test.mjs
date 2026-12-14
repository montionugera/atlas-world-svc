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
