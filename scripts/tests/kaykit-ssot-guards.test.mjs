import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { checkKaykitSsotGuards } from "../lib/kaykit-ssot-guards.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

function gameClient(files = {}) {
  const root = mkdtempSync(join(tmpdir(), "kaykit-guards-"));
  for (const [path, body] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), body);
  }
  return root;
}

function run({ manifest = {}, catalog = {}, files } = {}) {
  const failures = [];
  checkKaykitSsotGuards({
    sourcesEntries: [
      { label: "manifest", entries: manifest },
      { label: "catalog-manifest", entries: catalog },
    ],
    gameClient: gameClient(files),
    failures,
  });
  return failures;
}

const cs = (...names) => names.map((n) => `Load("res://studio-cache/${n}");`).join("\n");

test("K1: CC0 + bespoke fails in both manifests; other combinations pass", () => {
  const bad = { license: "CC0", tier: "bespoke" };
  const f = run({ manifest: { player: bad }, catalog: { "prop:x": bad } });
  assert.equal(f.length, 2, f.join("\n"));
  assert.match(f[0], /\(K1\) manifest entry "player"/);
  assert.match(f[1], /\(K1\) catalog-manifest entry "prop:x"/);
  assert.deepEqual(run({ manifest: { a: { license: "CC0", tier: "stock" }, b: { license: "owned", tier: "bespoke" } } }), []);
});

test("K2: assets/characters/ refs fail, face/ passes, traversal out of face/ fails", () => {
  const f = run({
    manifest: { a: { scene: "res://assets/characters/archer.glb" } },
    catalog: {
      b: { preview: "res://assets/characters/archer.png" },
      c: { scene: "res://assets/characters/face/../archer.glb" },
    },
  });
  assert.equal(f.length, 3, f.join("\n"));
  assert.deepEqual(run({ manifest: { a: { scene: "res://assets/characters/face/eyes.png" } } }), []);
});

test("K2: kaykit in scene, source or tags fails case-insensitively", () => {
  const f = run({
    manifest: { a: { scene: "res://assets/KayKit/a.glb" }, b: { source: "KAYKIT pack" } },
    catalog: { c: { tags: ["mob", "kaykit"] } },
  });
  assert.equal(f.length, 3, f.join("\n"));
});

test("K2: non-face files on disk fail; face/**, allowed animations/*.res*, and hidden files pass; missing dir tolerated", () => {
  const f = run({
    files: {
      "assets/characters/a.glb": "x",
      "assets/characters/a.glb.import": "x",
      "assets/characters/Textures/colormap.png": "x",
      "assets/characters/sub/face/b.png": "x",
      "assets/characters/animations/bad.glb": "x",
      "assets/characters/animations/kevin_f_basic_motions_2_6.res": "x",
      "assets/characters/animations/kevin_f_basic_motions_2_6.res.provenance.json": "x",
      "assets/characters/animations/kevin_f_basic_motions_2_6.res.sha256": "x",
      "assets/characters/face/eyes.png": "x",
      "assets/characters/.DS_Store": "x",
    },
  });
  assert.equal(f.length, 1, f.join("\n"));
  assert.match(f[0], /\(K2\) 5 file\(s\)/);
  assert.deepEqual(
    run({
      files: {
        "assets/characters/face/a/eyes.png": "x",
        "assets/characters/animations/kevin_f_basic_motions_2_6.res": "x",
        "assets/characters/animations/kevin_f_basic_motions_2_6.res.provenance.json": "x",
        "assets/characters/animations/kevin_f_basic_motions_2_6.res.sha256": "x",
        "assets/characters/.DS_Store": "x",
      },
    }),
    [],
  );
  assert.deepEqual(run(), []);
});

test("K3: a manifest scene and every allowlist category pass", () => {
  const files = {
    "src/World/PlaytestSandboxRoot.cs": cs(
      "vroid_sample.glb", "silme_seeress.glb", "maro_folk_girl_v2.glb",
      "mixamo_vroid_presets.glb", "mixamo_silme_presets.glb", "mixamo_maro_presets.glb",
    ),
    "src/UI/Widgets/WardrobeModal.cs": cs(
      "char_elf_f_base.glb", "elf_f_hearthbloom_scout.glb", "elf_f_silvercrest_vanguard.glb",
      "elf_f_glaze_singer.glb", "hair_elf_long_wave.glb", "hair_elf_glaze_bob.glb",
      "acc_elf_silvercrest_capelet.glb",
    ),
    "src/World/MaroBellVerify.cs": cs("env/m1/maro_bell_m1_masterplan.glb"),
    "src/World/ModularOutfitVerify.cs": 'var j = "{\\"scene\\":\\"res://studio-cache/f381_missing.glb\\"}";',
    "src/World/ZoneAssetAnchor.cs": '/// <c>res://studio-cache/</c>.glb\nvar d = "res://studio-cache/renders";',
    "scenes/town.tscn": 'path="res://studio-cache/abc123.glb"',
  };
  assert.deepEqual(run({ files, manifest: { "npc:a": { scene: "res://studio-cache/abc123.glb" } } }), []);
});

test("K3: unmapped .cs/.tscn refs fail, f381_missing fails outside its file, catalog scene does not map", () => {
  const f = run({
    catalog: { a: { scene: "res://studio-cache/catalog_only.glb" } },
    files: {
      "src/World/Other.cs": cs("f381_missing.glb", "catalog_only.glb", "new hero.glb", "mixamo_presets.glb"),
      "src/World/Interp.cs": '$"res://studio-cache/{sha}.glb"',
      "scenes/a/town.tscn": 'path="res://studio-cache/env/m1/other.glb"',
    },
  });
  assert.equal(f.length, 6, f.join("\n"));
  assert.ok(f.every((m) => m.startsWith("(K3)")));
});

test("the gate runs the guards against --game-client", () => {
  const root = gameClient({
    "manifest.json": JSON.stringify({ entries: { "fixture:cc0": { license: "CC0", tier: "bespoke" } } }),
    "src/World/A.cs": cs("unmapped.glb"),
  });
  const r = spawnSync(
    process.execPath,
    [join(ROOT, "scripts/check_asset_manifest.mjs"), "--manifest", join(root, "manifest.json"), "--game-client", root],
    { cwd: ROOT, encoding: "utf8", env: { ...process.env, ATLAS_SKIP_STUDIO: "1" } },
  );
  assert.equal(r.status, 1, r.stdout);
  assert.match(r.stdout, /FAIL.*\(K1\).*fixture:cc0/);
  assert.match(r.stdout, /FAIL.*\(K3\).*unmapped\.glb/);
});
