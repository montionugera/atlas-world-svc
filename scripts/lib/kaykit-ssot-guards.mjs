// #493 anti-KayKit / SSoT guards over manifest.json, catalog-manifest.json and the Godot project.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { basename, join, posix, relative } from "node:path";

const GUARDED_MANIFESTS = new Set(["manifest", "catalog-manifest"]);
const CHARACTERS_PREFIX = "assets/characters/";
const FACE_PREFIX = `${CHARACTERS_PREFIX}face/`;
const ALLOWED_ANIMATION_RESOURCE = /^assets\/characters\/animations\/[a-z0-9_]+\.res(?:\.provenance\.json|\.sha256)?$/;
// `<>` excluded so doc-comment prose like `res://studio-cache/</c>` is not a reference.
const CACHE_GLB = /res:\/\/studio-cache\/([^"'\\\r\n<>]+?\.glb)(?![A-Za-z0-9_])/gi;

const ALLOWED_CACHE_GLBS = new Set([
  // Legacy sandbox: PlaytestSandboxRoot.cs, PlaytestSandboxVerify.cs
  "vroid_sample.glb",
  "silme_seeress.glb",
  "maro_folk_girl_v2.glb",
  // HOLD #428 / F-004 Elf pilot: WardrobeModal.cs, ModularOutfitVerify.cs
  "char_elf_f_base.glb",
  "elf_f_hearthbloom_scout.glb",
  "elf_f_silvercrest_vanguard.glb",
  "elf_f_glaze_singer.glb",
  "hair_elf_long_wave.glb",
  "hair_elf_glaze_bob.glb",
  "acc_elf_silvercrest_capelet.glb",
  // Environment masterplan: MaroBellVerify.cs
  "env/m1/maro_bell_m1_masterplan.glb",
]);
const MIXAMO_PRESET_PACK = /^mixamo_[a-z0-9_]+_presets\.glb$/;
const FILE_SCOPED_CACHE_GLBS = new Map([["f381_missing.glb", "ModularOutfitVerify.cs"]]);

function strings(value, out = []) {
  if (typeof value === "string") out.push(value);
  else if (value && typeof value === "object") Object.values(value).forEach((v) => strings(v, out));
  return out;
}

function* walkFiles(dir) {
  if (!existsSync(dir)) return;
  for (const ent of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, ent.name);
    if (ent.isDirectory()) yield* walkFiles(path);
    else yield path;
  }
}

const isLockedCharacterRef = (value) => {
  if (!value.startsWith("res://")) return false;
  const path = posix.normalize(value.slice("res://".length));
  return path.startsWith(CHARACTERS_PREFIX) && !path.startsWith(FACE_PREFIX);
};

function checkEntries(sourcesEntries, failures) {
  for (const { label, entries } of sourcesEntries) {
    if (!GUARDED_MANIFESTS.has(label)) continue;
    for (const [id, entry] of Object.entries(entries)) {
      const where = `(K2) ${label} entry "${id}"`;
      if (entry?.license === "CC0" && entry.tier === "bespoke") {
        failures.push(`(K1) ${label} entry "${id}": license "CC0" cannot be tier "bespoke"`);
      }
      const locked = strings(entry).filter(isLockedCharacterRef);
      if (locked.length) {
        failures.push(`${where}: points into res://${CHARACTERS_PREFIX} outside face/ — ${locked.join(", ")}`);
      }
      if (strings([entry?.scene, entry?.source, entry?.tags]).some((s) => /kaykit/i.test(s))) {
        failures.push(`${where}: scene/source/tags mention KayKit`);
      }
    }
  }
}

function checkCharacterDir(gameClient, failures) {
  const banned = [...walkFiles(join(gameClient, CHARACTERS_PREFIX))]
    .filter((path) => !basename(path).startsWith("."))
    .map((path) => relative(gameClient, path))
    .filter((path) => !path.startsWith(FACE_PREFIX) && !ALLOWED_ANIMATION_RESOURCE.test(path))
    .sort();
  if (banned.length) {
    failures.push(
      `(K2) ${banned.length} file(s) on disk under ${CHARACTERS_PREFIX} outside face/ and animations/*.res*: ${banned.slice(0, 5).join(", ")}`,
    );
  }
}

const isAllowedCacheGlb = (rel, file) =>
  ALLOWED_CACHE_GLBS.has(rel) || MIXAMO_PRESET_PACK.test(rel) || FILE_SCOPED_CACHE_GLBS.get(rel) === basename(file);

function checkCacheRefs(gameClient, sourcesEntries, failures) {
  const manifest = sourcesEntries.find((s) => s.label === "manifest");
  const mapped = new Set(Object.values(manifest?.entries ?? {}).map((e) => e?.scene));
  for (const [dir, ext] of [["src", ".cs"], ["scenes", ".tscn"]]) {
    for (const file of walkFiles(join(gameClient, dir))) {
      if (!file.endsWith(ext)) continue;
      for (const [ref, rel] of readFileSync(file, "utf8").matchAll(CACHE_GLB)) {
        if (mapped.has(ref) || isAllowedCacheGlb(rel, file)) continue;
        failures.push(
          `(K3) ${relative(gameClient, file)}: ${ref} is not a manifest.json scene and not on the legacy/hold allowlist`,
        );
      }
    }
  }
}

export function checkKaykitSsotGuards({ sourcesEntries, gameClient, failures }) {
  checkEntries(sourcesEntries, failures);
  checkCharacterDir(gameClient, failures);
  checkCacheRefs(gameClient, sourcesEntries, failures);
}
