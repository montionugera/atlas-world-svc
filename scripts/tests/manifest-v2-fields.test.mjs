// F-415 guard (X): additive manifest v2 entry fields are validated when present and never required.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { thumbFilename, sourceHash } from "../lib/thumbkey.mjs";
import { checkEntryV2Fields } from "../lib/entry-v2-fields.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const GATE = join(ROOT, "scripts/check_asset_manifest.mjs");
const PNG_1X1 = Buffer.from(
  "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000a49444154789c6360000002000100" +
    "05fe02fea7b3a4e50000000049454e44ae426082",
  "hex",
);
const SRC_RES = "res://assets/thing.png";

const VALID = {
  sourceCommit: "0123abcd",
  visibility: "internal_rig",
  race: "lunar",
  sockets: ["prop_weapon_r"],
  customization: { tintable: true, irisMask: false },
  weaponClass: "sword",
  grip: "one_hand",
};

// A minimal gate tree with one catalog entry (fresh thumbnail) carrying `extra`.
function fixture(extra) {
  const dir = mkdtempSync(join(tmpdir(), "v2gate-"));
  mkdirSync(join(dir, "assets", ".thumbs"), { recursive: true });
  mkdirSync(join(dir, "art", "concept"), { recursive: true });
  const src = join(dir, "assets", "thing.png");
  writeFileSync(src, PNG_1X1);
  writeFileSync(join(dir, "assets", ".thumbs", thumbFilename(SRC_RES)), PNG_1X1);
  const thumbs = { [SRC_RES]: { thumb: thumbFilename(SRC_RES), bytes: PNG_1X1.length, w: 1, h: 1, srcHash: sourceHash(src) } };
  const write = (name, obj) => writeFileSync(join(dir, name), JSON.stringify(obj));
  writeFileSync(join(dir, "assets", ".thumbs", "index.json"), JSON.stringify({ version: 1, entries: thumbs }));
  write("catalog.json", { version: 1, entries: { "prop:thing": { kind: "prop", scene: SRC_RES, license: "CC0", source: "test", ...extra } } });
  write("taxonomy.json", { version: 1, sections: [{ id: "prop", label: "Props", order: 10, kinds: ["prop"] }] });
  write("art-groups.json", { version: 1, groups: [{ id: "cast", label: "Cast" }] });
  write("art-manifest.json", { version: 1, entries: {} });
  write("keys.json", { version: 1, keys: [] });
  write("render-spec.json", {
    version: 1,
    renderers: { image: { pathField: "scene", sceneLoadable: false, require: [] } },
    kindDefaultRender: {},
    extRender: { ".png": "image" },
    codegenReservedNamespaces: [],
  });
  for (const n of ["manifest", "audio", "music"]) write(`${n}.json`, { version: 1, entries: {} });
  return dir;
}

function runGate(dir) {
  const f = (n) => join(dir, n);
  const args = [GATE, "--keys", f("keys.json"), "--render-spec", f("render-spec.json"), "--manifest", f("manifest.json"),
    "--audio-manifest", f("audio.json"), "--catalog-manifest", f("catalog.json"), "--music-manifest", f("music.json"),
    "--art-manifest", f("art-manifest.json"), "--art-groups", f("art-groups.json"), "--art-root", f("art"),
    "--game-client", dir, "--taxonomy", f("taxonomy.json")];
  try {
    return { code: 0, out: execFileSync("node", args, { encoding: "utf8" }) };
  } catch (e) {
    return { code: e.status, out: `${e.stdout ?? ""}${e.stderr ?? ""}` };
  }
}

test("gate: a legacy entry with none of the v2 fields passes", () => {
  const r = runGate(fixture({}));
  assert.equal(r.code, 0, r.out);
});

test("gate: an entry with every valid v2 field passes (grip as string and as object)", () => {
  assert.equal(runGate(fixture(VALID)).code, 0);
  const r = runGate(fixture({ ...VALID, visibility: "deprecated", grip: { bone: "prop_weapon_r" } }));
  assert.equal(r.code, 0, r.out);
});

for (const [label, bad, pattern] of [
  ["invalid visibility", { visibility: "hidden" }, /'visibility' must be one of public, internal_rig, deprecated/],
  ["sockets as a string", { sockets: "prop_weapon_r" }, /'sockets' must be an array of non-empty strings/],
  ["sockets with an empty name", { sockets: ["prop_weapon_r", ""] }, /'sockets' must be an array/],
  ["customization with a non-boolean", { customization: { tintable: "yes" } }, /'customization' must be an object of boolean flags/],
  ["customization as an array", { customization: [true] }, /'customization' must be an object/],
  ["empty sourceCommit", { sourceCommit: "" }, /'sourceCommit' must be a non-empty string/],
  ["race as a number", { race: 3 }, /'race' must be a non-empty string/],
  ["empty weaponClass", { weaponClass: " " }, /'weaponClass' must be a non-empty string/],
  ["grip as a number", { grip: 1 }, /'grip' must be a non-empty string or an object/],
]) {
  test(`gate: ${label} fails naming the entry`, () => {
    const r = runGate(fixture({ ...VALID, ...bad }));
    assert.equal(r.code, 1, r.out);
    assert.match(r.out, /entry "prop:thing"/);
    assert.match(r.out, pattern);
  });
}

test("every entry in the committed game-client manifest passes the v2 field check (legacy stays valid)", () => {
  const { entries } = JSON.parse(readFileSync(join(ROOT, "game-client/assets/manifest.json"), "utf8"));
  const bad = Object.entries(entries).flatMap(([id, e]) => checkEntryV2Fields(e).map((f) => `${id}: ${f}`));
  assert.deepEqual(bad, []);
});
