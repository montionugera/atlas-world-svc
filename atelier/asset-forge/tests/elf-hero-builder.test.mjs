// F-386: build_elf_modular_hero.py's Blender-free contract — license firewall, slot sidecar, rest-pose parity.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { checkSlotMeta } from "../intake.mjs";

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), "../scripts/build_elf_modular_hero.py");
const dir = mkdtempSync(join(tmpdir(), "elf-hero-"));

function glb(name, json) {
  const text = JSON.stringify(json);
  const body = Buffer.from(text.padEnd(Math.ceil(text.length / 4) * 4, " "));
  const head = Buffer.alloc(20);
  head.write("glTF", 0);
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(20 + body.length, 8);
  head.writeUInt32LE(body.length, 12);
  head.write("JSON", 16);
  const path = join(dir, name);
  writeFileSync(path, Buffer.concat([head, body]));
  return path;
}
const vrm0 = (meta) => ({ asset: { version: "2.0" }, extensions: { VRM: { meta } } });
const license = (path) => spawnSync("python3", [SCRIPT, "--check-license", path], { encoding: "utf8" });
const py = (code) =>
  spawnSync("python3", ["-c", `import sys; sys.path.insert(0, ${JSON.stringify(dirname(SCRIPT))})\n${code}`], {
    encoding: "utf8",
  });

test("a CC0 + commercial-Allow VRM 0.x donor is accepted", () => {
  const r = license(glb("cc0.vrm", vrm0({ licenseName: "CC0", commercialUssageName: "Allow" })));
  assert.equal(r.status, 0, r.stderr);
});

for (const [name, json] of [
  ["other.vrm", vrm0({ licenseName: "Other", commercialUssageName: "Allow" })],
  ["prohibited.vrm", vrm0({ licenseName: "Redistribution_Prohibited", commercialUssageName: "Disallow" })],
  ["cc0-no-commercial.vrm", vrm0({ licenseName: "CC0", commercialUssageName: "Disallow" })],
  ["vrm1.vrm", { asset: { version: "2.0" }, extensions: { VRMC_vrm: { meta: { licenseUrl: "x" } } } }],
  ["no-ext.vrm", { asset: { version: "2.0" } }],
]) {
  test(`donor ${name} is refused fail-closed (exit 2)`, () => {
    const r = license(glb(name, json));
    assert.equal(r.status, 2, r.stdout + r.stderr);
    assert.match(r.stderr, /LICENSE_REFUSED/);
  });
}

test("a file that is not a binary glTF is refused", () => {
  const path = join(dir, "junk.vrm");
  writeFileSync(path, "not a vrm");
  assert.equal(license(path).status, 2);
});

test("the slot sidecar passes intake checkSlotMeta for every slot", () => {
  const r = py("import json, build_elf_modular_hero as h; print(json.dumps(h.slots_doc(['A.vrm', 'B.vrm'])))");
  assert.equal(r.status, 0, r.stderr);
  const doc = JSON.parse(r.stdout);
  assert.equal(doc.base, "res://studio-cache/char_elf_f_base.glb");
  for (const [key, entry] of Object.entries(doc.slots)) {
    assert.deepEqual(checkSlotMeta(entry.kind, entry.slot), [], key);
    assert.match(entry.slot.rights, /CC0/);
  }
});

test("rest-pose parity: identical joints are 0 mm / 0 deg, a 2 mm shift and a 5 deg turn are measured", () => {
  const skel = (tx, rot) => ({
    asset: { version: "2.0" },
    nodes: [
      { name: "Hips", translation: [0, 0.5, 0], children: [1] },
      { name: "Head", translation: [tx, 0.4, 0], rotation: rot },
    ],
    skins: [{ joints: [0, 1] }],
  });
  const s = Math.sin((5 * Math.PI) / 360);
  const c = Math.cos((5 * Math.PI) / 360);
  const base = glb("base.glb", skel(0, [0, 0, 0, 1]));
  const same = glb("same.glb", skel(0, [0, 0, 0, 1]));
  const moved = glb("moved.glb", skel(0.002, [0, s, 0, c]));
  const r = py(`import json, build_elf_modular_hero as h
b = h.rest_pose(${JSON.stringify(base)})
print(json.dumps([h.rest_parity(h.rest_pose(${JSON.stringify(same)}), b)[:2], h.rest_parity(h.rest_pose(${JSON.stringify(moved)}), b)[:2]]))`);
  assert.equal(r.status, 0, r.stderr);
  const [[mm0, deg0], [mm1, deg1]] = JSON.parse(r.stdout);
  assert.ok(mm0 < 1e-9 && deg0 < 1e-4, `${mm0} ${deg0}`);
  assert.ok(Math.abs(mm1 - 2) < 1e-6, `${mm1}`);
  assert.ok(Math.abs(deg1 - 5) < 1e-3, `${deg1}`);
});
