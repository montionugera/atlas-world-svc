#!/usr/bin/env node
// T1-02 (F-426): promote a GLB into Asset Studio and the manifest, or verify a promoted key is served.
import { createHash } from "node:crypto";
import { readFileSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { checkAnims, checkSlotMeta, defaultAnimsFor, intake } from "../atelier/asset-forge/intake.mjs";
import { repoRoot } from "../atelier/asset-forge/lib/manifest.mjs";
import { loadConfig } from "../atelier/asset-forge/validate.mjs";
import { checkEntryV2Fields, V2_FIELDS, VISIBILITY } from "./lib/entry-v2-fields.mjs";
import { isSha, STUDIO_CLIENT, studioUrl } from "./lib/studio-pull.mjs";
import { studioToken } from "./lib/studio-token.mjs";

import { NodeIO } from "../atelier/asset-forge/node_modules/@gltf-transform/core/dist/index.js";

const assetForgeRequire = createRequire(new URL("../atelier/asset-forge/package.json", import.meta.url));
const gltfValidator = assetForgeRequire("gltf-validator");

const DEST_NAME = /^[a-z0-9_]+\.glb$/;
const RIGHTS = ["owned", "licensed", "restricted", "reference"]; // least to most strict
export const STUDIO_KIND_BY_FORGE_KIND = Object.freeze({
  weapon: "prop",
  character: "creature",
  mvpBoss: "creature",
  pipelineCharacter: "creature",
  h1Vrm: "creature",
  humanoidMob: "creature",
  modularBase: "creature",
  outfitPart: "creature",
  hairPart: "creature",
  wholeBodyOutfit: "creature",
  animationLibrary: "creature",
});
const RESERVED_SLOT_KEYS = ["scene", "source", "license", "tier", "kind", "pull", "gen", "anims"];
// Mirrors SLOT_FIELDS in atelier/asset-forge/intake.mjs, which does not export it; the test pins the two.
export const SLOT_FIELDS = ["slot", "hideBodyRegions", "attachBone", "baseSkeleton", "cappedScalp", "faceMaterial", "rights", ...V2_FIELDS];
const VERIFY_ONLY_FLAGS = ["manifest", "inspector-url", "require-live-clickthrough"];
const PROMOTE_ONLY_FLAGS = [
  "key", "kind", "tag", "source-commit", "verdict", "rights",
  "licence", "author", "slot", "anims", "visibility", "dest-name", "dry-run", "playback-report",
];
// F-441: kinds whose promotion needs a passing Forge playback report (3 outfits x every clip of the clip contract).
export const PLAYBACK_KINDS = Object.freeze(["animationLibrary", "wholeBodyOutfit", "character"]);
export const PLAYBACK_SCHEMA = "atlas.forge-playback/v1";
export const CLICKTHROUGH_SCHEMA = "atlas.inspector-clickthrough/v1";
const ANIM_DIR = "game-client/assets/data/animations";
export const CONTRACT_PATHS = Object.freeze({
  retargetContract: `${ANIM_DIR}/humanoid_retarget_v1.contract.json`,
  clipContract: `${ANIM_DIR}/humanoid_f_v1.contract.json`,
  animatedPoseContract: `${ANIM_DIR}/humanoid_f_v1_animated_poses.contract.json`,
});
const PLAYBACK_OUTFITS = 3;
export const VIEWPORTS = Object.freeze({ phone: Object.freeze([390, 844]), desktop: Object.freeze([1280, 800]) });
const GLB_MAGIC = 0x46546c67;
const GLB_JSON_CHUNK = 0x4e4f534a;
const INSPECTOR_URL = "http://127.0.0.1:4177";
const FETCH_MS = 30000;
const UPLOAD_MS = 180000;

const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");
export const DEFAULT_SEED_DENYLIST = "/Users/pasitnusso/OpenBot/Agents/agent-8e260a41-83f4-40ff-bedd-b6565fb448da/seed-denylist.sha256";
const isText = (v) => typeof v === "string" && v.trim() !== "";
const isValidAssetId = (v) => isText(v) && v !== "." && v !== ".." && !/[/?#\\]/.test(v);
const fileSha = (root, rel, what) => {
  try {
    return sha256(readFileSync(path.join(root, rel)));
  } catch (err) {
    throw new Error(`${what}: cannot read ${rel} (${err.code ?? err.message})`);
  }
};
function readReport(file, what) {
  let report;
  try {
    report = JSON.parse(readFileSync(file, "utf8"));
  } catch (err) {
    throw new Error(`${what}: cannot read ${file} (${err.code ?? err.message})`);
  }
  if (!report || typeof report !== "object" || Array.isArray(report)) throw new Error(`${what}: ${file} is not a JSON object`);
  return report;
}

const readJson = (root, rel, what) => {
  try {
    return JSON.parse(readFileSync(path.join(root, rel), "utf8"));
  } catch (err) {
    throw new Error(`${what}: cannot read ${rel} (${err.code ?? err.message})`);
  }
};
const isNum = (v) => typeof v === "number" && Number.isFinite(v);

/**
 * F-441: per-tuple measured playback evidence, shared by the Forge playback report and the live clickthrough.
 * Every outfit x clip x viewport row (3 x 9 x {phone 390x844, desktop 1280x800}) needs the pose contract's sample
 * fractions, measured maxAngularErrDeg / maxPosErrM within its tolerances, and measured motion (nonZeroMotion, motionDeg > 0).
 * servedOutfitSha256 must name each outfit's manifest pull.sha256: the 3 outfits share one pose sequence, so poses alone
 * cannot tell which outfit bytes were on screen. An aggregate pass boolean is never enough.
 */
function checkPlaybackEvidence(report, { root, entries, fail, what }) {
  const clips = Object.keys(readJson(root, CONTRACT_PATHS.clipContract, what).clips ?? {});
  const poses = readJson(root, CONTRACT_PATHS.animatedPoseContract, what);
  const outfits = (poses.outfits ?? []).map((o) => o?.key);
  if (outfits.length !== PLAYBACK_OUTFITS || outfits.some((o) => !isText(o))) fail(`animatedPoseContract names ${outfits.length} outfits, not ${PLAYBACK_OUTFITS}`);
  const fractions = poses.sampleFractions;
  const { positionM, angleDeg } = poses.tolerances ?? {};
  if (!Array.isArray(fractions) || fractions.length === 0 || !(positionM > 0) || !(angleDeg > 0)) fail("animatedPoseContract has no sampleFractions or tolerances");
  for (const outfit of outfits) {
    const want = entries?.[outfit]?.pull?.sha256;
    if (!isSha(want)) fail(`manifest entries["${outfit}"].pull.sha256 is missing or not 64 lowercase hex`);
    const got = report.servedOutfitSha256?.[outfit];
    if (got !== want) fail(`servedOutfitSha256["${outfit}"] ${got} != manifest ${want}`);
  }
  const results = Array.isArray(report.results) ? report.results : fail("results is not an array");
  const seen = new Set();
  for (const r of results) {
    if (!r || typeof r !== "object" || Array.isArray(r)) fail("a result row is not an object");
    if (!outfits.includes(r.outfit)) fail(`unknown outfit '${r.outfit}' (want ${outfits.join(", ")})`);
    if (!clips.includes(r.clip)) fail(`unknown clip '${r.clip}'`);
    const size = Object.hasOwn(VIEWPORTS, r.viewport) ? VIEWPORTS[r.viewport] : fail(`unknown viewport '${r.viewport}' (want phone, desktop)`);
    const at = `${r.outfit} x ${r.clip} @ ${r.viewport}`;
    if (seen.has(at)) fail(`duplicate result ${at}`);
    seen.add(at);
    if (r.width !== size[0] || r.height !== size[1]) fail(`${at}: viewport ${r.width}x${r.height} != ${size.join("x")}`);
    if (!Array.isArray(r.sampleFractions) || r.sampleFractions.length !== fractions.length || r.sampleFractions.some((f, i) => f !== fractions[i])) {
      fail(`${at}: sampleFractions ${JSON.stringify(r.sampleFractions)} != ${JSON.stringify(fractions)}`);
    }
    if (!isNum(r.maxAngularErrDeg) || r.maxAngularErrDeg < 0 || r.maxAngularErrDeg > angleDeg) {
      fail(`${at}: maxAngularErrDeg ${JSON.stringify(r.maxAngularErrDeg)} is not a measured value <= ${angleDeg}`);
    }
    if (!isNum(r.maxPosErrM) || r.maxPosErrM < 0 || r.maxPosErrM > positionM) {
      fail(`${at}: maxPosErrM ${JSON.stringify(r.maxPosErrM)} is not a measured value <= ${positionM}`);
    }
    if (r.nonZeroMotion !== true || !isNum(r.motionDeg) || !(r.motionDeg > 0)) {
      fail(`${at}: no measured motion (nonZeroMotion=${r.nonZeroMotion}, motionDeg=${JSON.stringify(r.motionDeg)})`);
    }
    if (r.pass !== true) fail(`${at} did not pass`);
  }
  const need = outfits.flatMap((o) => clips.flatMap((c) => Object.keys(VIEWPORTS).map((v) => `${o} x ${c} @ ${v}`)));
  const missing = need.filter((t) => !seen.has(t));
  if (missing.length) fail(`${need.length - missing.length}/${need.length} outfit x clip x viewport results; missing ${missing[0]}`);
}

/** F-441: a Forge playback report passes only for this candidate, the 3 contracts on disk, and measured evidence on every tuple. */
export function checkPlaybackReport(report, { candidateSha, root }) {
  const fail = (m) => { throw new Error(`playback-report: ${m}`); };
  if (report.schema !== PLAYBACK_SCHEMA) fail(`schema '${report.schema}' != '${PLAYBACK_SCHEMA}'`);
  if (report.candidate?.sha256 !== candidateSha) fail(`candidate sha256 ${report.candidate?.sha256} != GLB ${candidateSha}`);
  for (const name of ["retargetContract", "clipContract", "animatedPoseContract"]) {
    const want = fileSha(root, CONTRACT_PATHS[name], "playback-report");
    if (report[name]?.sha256 !== want) fail(`${name} sha256 ${report[name]?.sha256} != ${CONTRACT_PATHS[name]} ${want} (stale report)`);
  }
  const entries = readJson(root, "game-client/assets/manifest.json", "playback-report").entries;
  checkPlaybackEvidence(report, { root, entries, fail, what: "playback-report" });
  if (report.all_pass !== true) fail("all_pass is not true");
}

/** F-441: /api/index must be healthy and serve both mounts from a clean, active release worktree. */
export function checkInspectorIndex(index) {
  const fail = (m) => { throw new Error(`verify-live: /api/index ${m}`); };
  if (index?.status?.degraded !== false) fail(`is degraded (status.degraded=${index?.status?.degraded}, warnings=${index?.warnings?.length ?? "?"})`);
  if (index.status.stale !== false) fail(`is stale (${index.status.lastError ?? "status.stale is not false"})`);
  for (const mount of ["forge", "world"]) {
    const src = index.sources?.[mount];
    if (src?.mounted !== true || src.mode !== "release" || src.dirty !== false || !isText(src.sha) || !isText(src.branch)) {
      fail(`${mount} source is not a clean active release (mounted=${src?.mounted}, mode=${src?.mode}, dirty=${src?.dirty}, sha=${src?.sha})`);
    }
  }
}

/** F-441: a post-pull live clickthrough passes only when pinned to exactly what the Inspector serves now. */
export function checkClickthroughReport(report, { index, key, servedSha, manifestSha, contractShas, root, entries }) {
  const fail = (m) => { throw new Error(`live-clickthrough: ${m}`); };
  if (report.schema !== CLICKTHROUGH_SCHEMA) fail(`schema '${report.schema}' != '${CLICKTHROUGH_SCHEMA}'`);
  if (report.all_pass !== true || report.clickthrough_verified !== true || !Array.isArray(report.failures) || report.failures.length !== 0) {
    fail(`report is not a pass (all_pass=${report.all_pass}, failures=${report.failures?.length ?? "missing"})`);
  }
  for (const mount of ["forge", "world"]) {
    const got = report.sources?.[mount], live = index.sources[mount];
    if (got?.sha !== live.sha || got?.branch !== live.branch) {
      fail(`${mount} revision ${got?.branch}@${got?.sha} != live ${live.branch}@${live.sha} (stale report)`);
    }
  }
  if (report.manifestSha256 !== manifestSha) fail(`manifestSha256 ${report.manifestSha256} != ${manifestSha}`);
  for (const [rel, want] of Object.entries(contractShas)) {
    if (report.contracts?.[rel] !== want) fail(`contract ${rel} sha256 ${report.contracts?.[rel]} != ${want}`);
  }
  if (report.live_glb_sha256s?.[key] !== servedSha) fail(`live_glb_sha256s["${key}"] ${report.live_glb_sha256s?.[key]} != served ${servedSha}`);
  checkPlaybackEvidence(report, { root, entries, fail, what: "live-clickthrough" });
}

/** S4: refuses a seed-hash artifact; fails closed on a missing, unreadable or malformed denylist (hashes only). */
export function assertNotSeedDenied(sha, denylistPath = DEFAULT_SEED_DENYLIST) {
  let text;
  try {
    text = readFileSync(denylistPath, "utf8");
  } catch (err) {
    throw new Error(`seed-denylist: cannot read ${denylistPath} (${err.code ?? err.message}); refusing to promote`);
  }
  if (/\r(?!\n)/.test(text)) throw new Error(`seed-denylist: ${denylistPath} contains a bare CR`);
  const denied = new Set();
  text.split(/\r?\n/).forEach((raw, i) => {
    const line = raw.trim();
    if (line === "" || line.startsWith("#")) return;
    if (!/^[0-9a-fA-F]{64}$/.test(line)) throw new Error(`seed-denylist: ${denylistPath}:${i + 1} is not a bare 64-hex sha256`);
    denied.add(line.toLowerCase());
  });
  if (denied.has(sha.toLowerCase())) throw new Error(`seed-denylist: sha256 ${sha} is a denied seed artifact`);
}

export async function assertValidGlb(bytes) {
  if (!Buffer.isBuffer(bytes) || bytes.length < 20) throw new Error("glb: file is too small to be a valid GLB");
  if (bytes.readUInt32LE(0) !== GLB_MAGIC) throw new Error("glb: invalid magic header (expected binary glTF)");
  if (bytes.readUInt32LE(4) !== 2) throw new Error(`glb: unsupported glTF version ${bytes.readUInt32LE(4)} (expected 2)`);
  if (bytes.readUInt32LE(8) !== bytes.length) throw new Error("glb: header length does not match file size");
  let offset = 12;
  let chunkIndex = 0;
  let doc;
  while (offset < bytes.length) {
    if (offset + 8 > bytes.length) throw new Error("glb: truncated chunk header");
    const chunkLen = bytes.readUInt32LE(offset);
    const chunkType = bytes.readUInt32LE(offset + 4);
    if (chunkLen % 4 !== 0 || offset + 8 + chunkLen > bytes.length) {
      throw new Error(`glb: chunk ${chunkIndex} has invalid or out-of-bounds length ${chunkLen}`);
    }
    if (chunkIndex === 0) {
      if (chunkType !== GLB_JSON_CHUNK || chunkLen === 0) throw new Error("glb: first chunk must be non-empty JSON");
      try {
        doc = JSON.parse(bytes.subarray(offset + 8, offset + 8 + chunkLen).toString("utf8"));
      } catch (err) {
        throw new Error(`glb: JSON chunk is not valid JSON (${err.message})`);
      }
      if (!doc || typeof doc !== "object" || Array.isArray(doc) || !doc.asset || typeof doc.asset !== "object") {
        throw new Error("glb: JSON chunk is missing glTF asset header");
      }
      if (typeof doc.asset.version !== "string" || !doc.asset.version.startsWith("2.")) {
        throw new Error(`glb: unsupported glTF asset.version '${doc.asset.version}' (expected 2.x)`);
      }
    }
    offset += 8 + chunkLen;
    chunkIndex += 1;
  }
  if (offset !== bytes.length) throw new Error("glb: trailing bytes after final chunk");
  const u8 = Uint8Array.from(bytes);
  let structuralReport;
  try {
    structuralReport = await gltfValidator.validateBytes(u8);
  } catch (err) {
    throw new Error(`glb: structural validation failed (${err.message})`);
  }
  const structuralErrors = (structuralReport?.issues?.messages ?? []).filter((m) => m.severity === 0);
  if (structuralErrors.length) {
    throw new Error(`glb: structural ${structuralErrors.map((m) => `${m.code} - ${m.message}`).join("; ")}`);
  }
  try {
    await new NodeIO().readBinary(u8);
  } catch (err) {
    throw new Error(`glb: failed to decode binary glTF (${err.message})`);
  }
  return doc;
}

export function deriveDestName(key, destName) {
  const name = destName ?? `${String(key).split(":").pop().toLowerCase().replace(/[^a-z0-9_]/g, "_")}.glb`;
  if (!DEST_NAME.test(name) || (destName === undefined && !/[a-z0-9]/.test(name.slice(0, -4)))) {
    throw new Error(`dest-name: "${name}" must be a bare name matching ${DEST_NAME} (pass --dest-name)`);
  }
  return name;
}

export function validateSlotJson(raw, { sourceCommit, visibility } = {}) {
  if (raw === undefined) return null;
  let slot;
  try {
    slot = JSON.parse(raw);
  } catch (err) {
    throw new Error(`slot: not valid JSON (${err.message})`);
  }
  if (slot === null || typeof slot !== "object" || Array.isArray(slot)) throw new Error("slot: must be a JSON object");
  for (const k of Object.keys(slot)) {
    if (RESERVED_SLOT_KEYS.includes(k)) throw new Error(`slot: '${k}' is a reserved manifest key`);
    if (!SLOT_FIELDS.includes(k)) throw new Error(`slot: unknown field '${k}' (allowed: ${SLOT_FIELDS.join(", ")})`);
  }
  for (const [k, cli] of Object.entries({ sourceCommit, visibility })) {
    if (cli !== undefined && slot[k] !== undefined && slot[k] !== cli) {
      throw new Error(`slot: '${k}' conflicts with the command line value`);
    }
  }
  return slot;
}

function checkRights(actual, requested, where) {
  const got = RIGHTS.indexOf(actual);
  if (got === -1 || got > RIGHTS.indexOf(requested)) {
    throw new Error(`rights: ${where} has '${actual}', weaker than requested '${requested}'`);
  }
}

/** Fails closed when intake() refetches the asset record and it no longer matches what was approved. */
export function createPinnedFetch(fetchImpl, { assetId, expectedSha, expectedTag, expectedRights }) {
  const recordPath = `/v1/library/assets/${encodeURIComponent(assetId)}`;
  return async (url, init = {}) => {
    const res = await fetchImpl(url, { ...init, redirect: "manual" });
    if (res.redirected || (res.status >= 300 && res.status < 400)) {
      throw new Error(`pin: unexpected redirect http ${res.status} for ${new URL(url).pathname}`);
    }
    if (!new URL(url).pathname.endsWith(recordPath) || !res.ok) return res;
    const body = await res.clone().json();
    const rec = body.asset ?? body;
    if (rec.id !== assetId) throw new Error(`pin: record id '${rec.id}' != '${assetId}'`);
    if (rec.sha256 !== expectedSha) throw new Error(`pin: record sha256 ${rec.sha256} != ${expectedSha}`);
    if (!Array.isArray(rec.tags) || !rec.tags.includes(expectedTag)) throw new Error(`pin: record lost tag ${expectedTag}`);
    if (rec.rights !== expectedRights) throw new Error(`pin: record rights '${rec.rights}' != '${expectedRights}'`);
    return res;
  };
}

async function callJson(fetchImpl, token, url, { method = "GET", body, headers = {}, timeout = FETCH_MS } = {}) {
  const res = await fetchImpl(url, {
    method,
    body,
    redirect: "manual",
    headers: { authorization: `Bearer ${token}`, ...headers },
    signal: AbortSignal.timeout(timeout),
  });
  if (res.redirected || (res.status >= 300 && res.status < 400)) {
    throw new Error(`studio: ${method} ${new URL(url).pathname} -> unexpected redirect http ${res.status}`);
  }
  if (!res.ok) throw new Error(`studio: ${method} ${new URL(url).pathname} -> http ${res.status}`);
  return res.json();
}

async function findBySha(fetchImpl, token, baseUrl, want) {
  const seen = new Set();
  let cursor = "";
  do {
    seen.add(cursor);
    const page = await callJson(fetchImpl, token,
      `${baseUrl}/v1/library/assets?limit=100&clientId=${STUDIO_CLIENT}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`);
    // A shapeless page must not read as "not found", which would upload a duplicate.
    if (!Array.isArray(page?.items)) throw new Error("studio: asset list has no items array");
    const hit = page.items.find((a) => a.sha256 === want);
    if (hit) return hit;
    cursor = page.nextCursor ?? "";
    if (cursor && seen.has(cursor)) throw new Error("studio: asset list cursor repeats");
  } while (cursor);
  return null;
}

/** Mirrors validate.mjs step 4: every required state, plus each optional state the map names, resolves to clips in the GLB. */
function assertClipsPresent(gltf, clipMap, kindConfig) {
  const clips = (gltf.animations ?? []).map((a) => a?.name).filter((n) => typeof n === "string" && n !== "");
  const optionalMapped = (kindConfig.optionalStates ?? []).filter((s) => clipMap[s] != null);
  for (const state of [...(kindConfig.requiredStates ?? []), ...optionalMapped]) {
    const mapped = clipMap[state];
    if (mapped == null || mapped === "" || (Array.isArray(mapped) && mapped.length === 0)) {
      throw new Error(`anims: required state '${state}' has no clip`);
    }
    for (const clip of Array.isArray(mapped) ? [...mapped] : [mapped]) {
      if (!clips.includes(clip)) throw new Error(`anims: '${state}' references missing GLB clip '${clip}'`);
    }
  }
}

/** Everything that can be refused from the arguments and the local file, before any network or disk write. */
async function prepare(opts, denylistPath, root) {
  const { glb, key, kind, tag, sourceCommit, verdict, rights, licence, author, visibility } = opts;
  if (!glb) throw new Error("a GLB path is required");
  const resolved = [path.resolve(glb)];
  try { resolved.push(realpathSync(glb)); } catch { /* the read below reports a missing file */ }
  if (!isText(verdict) && resolved.some((p) => p.includes(`${path.sep}Shared${path.sep}reviews${path.sep}`))) {
    throw new Error("refusing a GLB under Shared/reviews without --verdict");
  }
  for (const [flag, v] of Object.entries({ verdict, "source-commit": sourceCommit, key, kind, tag })) {
    if (!isText(v)) throw new Error(`--${flag} is required`);
  }
  if (!RIGHTS.includes(rights)) throw new Error(`--rights must be one of ${RIGHTS.join(", ")} (got '${rights}')`);
  if (rights !== "reference" && !isText(licence)) throw new Error(`--licence is required for rights '${rights}'`);
  if (rights === "licensed" && !isText(author)) throw new Error("--author is required for rights 'licensed'");
  if (visibility !== undefined && !VISIBILITY.includes(visibility)) {
    throw new Error(`--visibility must be one of ${VISIBILITY.join(", ")}`);
  }
  const destName = deriveDestName(key, opts.destName);
  const slot = validateSlotJson(opts.slot, { sourceCommit, visibility });
  let anims;
  if (opts.anims != null) {
    let parsed;
    try { parsed = typeof opts.anims === "string" ? JSON.parse(opts.anims) : opts.anims; } catch (err) {
      throw new Error(`--anims must be valid JSON (${err.message})`);
    }
    if (parsed !== null && (typeof parsed !== "object" || Array.isArray(parsed))) {
      throw new Error("--anims must be a JSON object");
    }
    anims = parsed ?? undefined;
  }
  const config = loadConfig();
  if (!Object.hasOwn(config.kinds, kind)) throw new Error(`--kind: unknown kind '${kind}'`);
  const kindConfig = config.kinds[kind];
  // Same default intake() applies, so prepare refuses exactly what intake would.
  const effectiveAnims = anims ?? defaultAnimsFor(kind, config);
  if (effectiveAnims != null) {
    if (kindConfig.modular) throw new Error(`anims: ${kind} carries no clips; anims must be null`);
    const animsFailure = checkAnims(effectiveAnims, kindConfig);
    if (animsFailure) throw new Error(animsFailure);
  }
  const failures = checkEntryV2Fields({ ...slot, sourceCommit });
  if (config.kinds[kind].modular) failures.push(...checkSlotMeta(kind, slot, config));
  if (failures.length) throw new Error(failures.join("; "));
  const bytes = readFileSync(glb);
  const gltf = await assertValidGlb(bytes);
  if (!kindConfig.modular) assertClipsPresent(gltf, effectiveAnims ?? kindConfig.defaultClipMap ?? config.defaultClipMap ?? {}, kindConfig);
  const expectedSha = sha256(bytes);
  assertNotSeedDenied(expectedSha, denylistPath);
  if (opts.playbackReport !== undefined) {
    checkPlaybackReport(readReport(opts.playbackReport, "playback-report"), { candidateSha: expectedSha, root });
  } else if (PLAYBACK_KINDS.includes(kind)) {
    throw new Error(`--playback-report is required to promote a ${kind} (Forge playback, ${PLAYBACK_OUTFITS} outfits x every clip)`);
  }
  return { bytes, expectedSha, destName, slot, anims };
}

export async function promoteGlb(opts, deps = {}) {
  const {
    fetchImpl = fetch, intakeFn = intake, tokenFn = studioToken, driftGate,
    baseUrl = studioUrl(), log = console.log,
  } = deps;
  const { glb, key, kind, tag, sourceCommit, verdict, rights, licence, author, visibility, dryRun = false } = opts;
  const root = deps.root ?? repoRoot();
  const { bytes, expectedSha, destName, slot, anims } = await prepare(opts, deps.seedDenylistPath, root);
  const token = tokenFn();
  if (!token) throw new Error("no Asset Studio token (STUDIO_TOKEN unset and the kubectl route failed)");

  let asset = await findBySha(fetchImpl, token, baseUrl, expectedSha);
  if (asset) {
    if (!isValidAssetId(asset.id)) throw new Error(`reuse: asset has invalid id '${asset.id}'`);
    if (!Array.isArray(asset.tags) || !asset.tags.includes(tag)) throw new Error(`asset ${asset.id} has this sha256 but not tag ${tag}`);
    checkRights(asset.rights, rights, `asset ${asset.id}`);
    log(`reuse: asset ${asset.id} sha256 ${expectedSha}`);
  }

  if (dryRun) {
    if (!asset) log(`upload (planned): ${path.basename(glb)} sha256 ${expectedSha} tag ${tag} rights ${rights}`);
    log(`verdict (planned): keep ${expectedSha}`);
    if (!asset) {
      log(`intake (planned): entries["${key}"] as ${destName}`);
      return { sha256: expectedSha, assetId: null };
    }
  } else {
    if (!asset) {
      const form = new FormData();
      form.append("file", new Blob([bytes]), path.basename(glb));
      const studioKind = STUDIO_KIND_BY_FORGE_KIND[kind] ?? kind;
      const fields = { name: key, kind: studioKind, tags: JSON.stringify([tag]), rights, licence, author, originNote: sourceCommit };
      for (const [k, v] of Object.entries(fields)) if (v !== undefined) form.append(k, v);
      const body = await callJson(fetchImpl, token, `${baseUrl}/v1/library/assets/upload?clientId=${STUDIO_CLIENT}`,
        { method: "POST", body: form, timeout: UPLOAD_MS });
      asset = body.asset ?? body;
      if (!isValidAssetId(asset.id)) throw new Error(`upload: response has invalid asset id '${asset.id}'`);
      if (asset.sha256 !== expectedSha) throw new Error(`upload: server sha256 ${asset.sha256} != ${expectedSha}`);
      if (!Array.isArray(asset.tags) || !asset.tags.includes(tag)) throw new Error(`upload: server dropped tag ${tag}`);
      checkRights(asset.rights, rights, `uploaded asset ${asset.id}`);
      log(`upload: asset ${asset.id} sha256 ${expectedSha}`);
    }
    const verdictBody = await callJson(fetchImpl, token, `${baseUrl}/v1/library/verdicts/${expectedSha}?clientId=${STUDIO_CLIENT}`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ value: "keep", note: verdict }),
    });
    const savedVerdict = verdictBody?.verdict ?? verdictBody;
    if (savedVerdict?.sha256 !== expectedSha || savedVerdict?.value !== "keep") {
      throw new Error(`verdict: unexpected response for ${expectedSha} (value='${savedVerdict?.value}', sha256='${savedVerdict?.sha256}')`);
    }
    log(`verdict: keep ${expectedSha}`);
  }

  const pinned = createPinnedFetch(fetchImpl, {
    assetId: asset.id, expectedSha, expectedTag: tag, expectedRights: asset.rights,
  });
  const result = await intakeFn(null, {
    key, kind, root, destName, slot, ...(anims !== undefined ? { anims } : {}), sourceCommit, visibility, dryRun, driftGate,
    studio: { assetId: asset.id, tag, token, baseUrl, fetchImpl: pinned },
  });
  for (const line of result.actions ?? []) log(line);
  if (!result.ok) throw new Error(`intake failed: ${(result.failures ?? []).join("; ")}`);

  if (!dryRun) {
    const cached = path.join(root, "game-client/studio-cache", `${expectedSha}.glb`);
    if (sha256(readFileSync(cached)) !== expectedSha) throw new Error(`cache: ${cached} does not hash to ${expectedSha}`);
  }
  return { sha256: expectedSha, assetId: asset.id };
}

export async function verifyLive(key, deps = {}) {
  const { fetchImpl = fetch, inspectorUrl = INSPECTOR_URL, log = console.log } = deps;
  const manifestPath = deps.manifest ?? path.join(deps.root ?? repoRoot(), "game-client/assets/manifest.json");
  const root = deps.root ?? path.resolve(path.dirname(manifestPath), "../..");
  const manifestBytes = readFileSync(manifestPath);
  const entries = JSON.parse(manifestBytes.toString("utf8")).entries;
  const want = entries?.[key]?.pull?.sha256;
  if (!isSha(want)) throw new Error(`verify-live: entries["${key}"].pull.sha256 is missing or not 64 lowercase hex`);
  const clickthrough = deps.clickthroughReport === undefined ? null : readReport(deps.clickthroughReport, "live-clickthrough");
  const base = inspectorUrl.replace(/\/$/, "");
  const get = async (url) => {
    const res = await fetchImpl(url, { redirect: "manual", signal: AbortSignal.timeout(FETCH_MS) });
    if (res.redirected || res.status !== 200) throw new Error(`verify-live: ${url} -> http ${res.status}`);
    return res;
  };
  const index = await (await get(`${base}/api/index`)).json();
  checkInspectorIndex(index);
  const url = `${base}/assets/world/game-client/studio-cache/${want}.glb`;
  const got = sha256(Buffer.from(await (await get(url)).arrayBuffer()));
  if (got !== want) throw new Error(`verify-live: served sha256 ${got} != manifest ${want}`);
  if (clickthrough) {
    const contractShas = Object.fromEntries(Object.values(CONTRACT_PATHS).map((rel) => [rel, fileSha(root, rel, "live-clickthrough")]));
    checkClickthroughReport(clickthrough, { index, key, servedSha: got, manifestSha: sha256(manifestBytes), contractShas, root, entries });
    log(`verify-live: clickthrough pinned to forge ${index.sources.forge.sha} + world ${index.sources.world.sha}`);
  }
  log(`verify-live: ${key} OK ${want} (index healthy, world ${index.sources.world.branch}@${index.sources.world.sha})`);
}

const OPTIONS = {
  key: { type: "string" }, kind: { type: "string" }, tag: { type: "string" },
  "source-commit": { type: "string" }, verdict: { type: "string" }, rights: { type: "string" },
  licence: { type: "string" }, author: { type: "string" }, slot: { type: "string" },
  anims: { type: "string" },
  visibility: { type: "string" }, "dest-name": { type: "string" }, "dry-run": { type: "boolean" },
  "verify-live": { type: "string" }, manifest: { type: "string" }, "inspector-url": { type: "string" },
  "playback-report": { type: "string" }, "require-live-clickthrough": { type: "string" },
};

/** Returns the process exit code. */
export async function main(argv, deps = {}) {
  const env = deps.env ?? process.env;
  try {
    const { values: v, positionals } = parseArgs({ args: argv, options: OPTIONS, allowPositionals: true });
    if (v["verify-live"] !== undefined) {
      if (positionals.length) throw new Error("--verify-live takes no GLB path");
      for (const flag of PROMOTE_ONLY_FLAGS) {
        if (v[flag] !== undefined) throw new Error(`--${flag} cannot be used with --verify-live`);
      }
      await verifyLive(v["verify-live"], {
        ...deps,
        manifest: v.manifest,
        clickthroughReport: v["require-live-clickthrough"],
        inspectorUrl: v["inspector-url"] ?? env.ATLAS_INSPECTOR_URL ?? INSPECTOR_URL,
      });
    } else {
      for (const flag of VERIFY_ONLY_FLAGS) {
        if (v[flag] !== undefined) throw new Error(`--${flag} is only supported with --verify-live`);
      }
      if (positionals.length !== 1) {
        throw new Error("usage: promote-glb <glb> --key --kind --tag --source-commit --verdict --rights [--playback-report <json>] [...] | --verify-live <key> [--require-live-clickthrough <json>]");
      }
      await promoteGlb({
        ...v, glb: positionals[0], sourceCommit: v["source-commit"], destName: v["dest-name"], dryRun: v["dry-run"],
        playbackReport: v["playback-report"],
      }, deps);
    }
    return 0;
  } catch (err) {
    (deps.error ?? console.error)(`promote-glb: ${err.message}`);
    return 1;
  }
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = await main(process.argv.slice(2));
}
