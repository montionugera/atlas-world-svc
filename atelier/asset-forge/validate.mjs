#!/usr/bin/env node
// Validates a baked .glb (or every entry in a game-client manifest) against
// Khronos structural rules plus atlas-forge's game rules: height range,
// pivot placement, required animation clips, skeleton shape, triangle/
// texture budgets, filename convention, license-ledger presence, and
// provenance stamping.
//
// Usage:
//   node validate.mjs <glb> --kind <kind> [--tier seed|bespoke]
//                     [--anims '<json>'] [--license-ledger <path>]
//                     [--base-glb <glb|json>] [--hair-glb <glb>[,<glb>...]]
//                     [--config-dir <path>]
//   node validate.mjs --manifest <path> [--config-dir <path>]
//
// Prints `FAIL <rule>: <detail>` / `WARN <rule>: <detail>` lines and exits 1
// iff there are any failures.

import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import validator from "gltf-validator";
import {
  loadGlb,
  sceneHeight,
  skinnedBounds,
  countTriangles,
  listClipNames,
  jointNames,
  jointParents,
  maxTextureSize,
  readStamp,
} from "./lib/gltf.mjs";
import { detectCrushingTranslations } from "./lib/normalize-anim.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));

// Pivot tolerances (world units): feet must sit essentially on the ground
// plane, and the model must be centered on its X/Z footprint.
const PIVOT_Y_TOLERANCE = 0.02;
const PIVOT_XZ_TOLERANCE = 0.1;

const NAME_PATTERN = /^[a-z0-9_]+\.glb$/;

// Marker prepended to errors thrown by the external-resource loader when the
// referenced file simply doesn't exist on disk. Lets the structural-issue
// loop tell "resource missing" IO_ERRORs (demoted to warnings) apart from
// every other structural error (which stays a hard failure).
const RESOURCE_MISSING_MARKER = "ATLAS_FORGE_RESOURCE_MISSING:";

/**
 * Builds the gltf-validator externalResourceFunction for a glb at glbPath:
 * resolves relative URIs against the glb's own directory. A genuinely absent
 * file throws a marker-tagged error (recognized downstream and turned into a
 * warning); any other read error propagates as-is and stays a hard failure.
 * @param {string} glbPath
 */
function makeResourceLoader(glbPath) {
  const baseDir = path.dirname(path.resolve(glbPath));
  return async (uri) => {
    const resolved = path.resolve(baseDir, decodeURIComponent(uri));
    try {
      return new Uint8Array(readFileSync(resolved));
    } catch (err) {
      if (err.code === "ENOENT") {
        throw new Error(`${RESOURCE_MISSING_MARKER}${uri}`);
      }
      throw err;
    }
  };
}

/** Every anims key a kind accepts: requiredStates, then optionalStates. */
export function stateKeysForKind(kindConfig) {
  return [...kindConfig.requiredStates, ...(kindConfig.optionalStates ?? [])];
}

/**
 * Loads forge.config.json plus derived paths, relative to configDir (never
 * cwd) -- defaults to the directory this file lives in.
 * @param {string} [configDir]
 */
export function loadConfig(configDir) {
  const dir = configDir ?? HERE;
  const raw = JSON.parse(
    readFileSync(path.join(dir, "forge.config.json"), "utf8"),
  );
  // rigReference accepts a single path (legacy) or a list of paths -- the
  // model matches if its joint set exactly equals ANY reference in the list.
  const rigReferenceList =
    raw.rigReference == null
      ? []
      : Array.isArray(raw.rigReference)
        ? raw.rigReference
        : [raw.rigReference];
  return {
    ...raw,
    configDir: dir,
    repoRoot: path.resolve(dir, "../.."),
    rigReferencePaths: rigReferenceList.map((p) => path.join(dir, p)),
  };
}

function loadRigReference(rigReferencePath) {
  const data = JSON.parse(readFileSync(rigReferencePath, "utf8"));
  return { ...data, joints: [...data.joints].sort() };
}

/** Both inputs are sorted arrays -- true iff they contain the same names in order. */
function jointArraysEqual(a, b) {
  return a.length === b.length && a.every((name, i) => name === b[i]);
}

/** Size of the symmetric difference between two joint-name arrays (as sets). */
function jointSetDistance(a, b) {
  const setA = new Set(a);
  const setB = new Set(b);
  let distance = 0;
  for (const name of setA) if (!setB.has(name)) distance++;
  for (const name of setB) if (!setA.has(name)) distance++;
  return distance;
}

/**
 * Loads every rig reference that exists on disk (skipping missing ones with
 * a warning) and reports whether `joints` exactly matches any of them.
 * @param {string[]} rigReferencePaths
 * @param {string[]} joints
 * @returns {{references: {path: string, joints: string[]}[], matched: boolean}}
 */
function checkSkeleton(rigReferencePaths, joints, warnings) {
  const references = [];
  for (const refPath of rigReferencePaths) {
    if (!existsSync(refPath)) {
      warnings.push(`skeleton: reference ${refPath} missing`);
      continue;
    }
    references.push({ path: refPath, ...loadRigReference(refPath) });
  }
  const matched = references.some((ref) =>
    jointArraysEqual(joints, ref.joints),
  );
  return { references, matched };
}

// --- F-153 skeleton extension contract (allowExtras references) ----------
// Bone-name grammar for characters on a core skeleton plus extras.
const SEC_BONE_RE =
  /^sec_(hair|hem|cloth|cape|sleeve|bag|beard|tail|ear|acc)_(l|r|c)(f|b)?([0-9])_([1-4])$/;
export const PROP_BONE_RE = /^prop_(weapon|shield|hat|back|hip|fx)_(l|r|c)$/;
const EXTRA_BONE_CAP = 30;
// F-375 modular kinds (outfitPart/hairPart) follow the slot-contract SSoT:
// sec_* chains are 1..3 deep and skirt_* bones are banned. Legacy kinds keep
// SEC_BONE_RE (1..4) so shipped characters like npc:maro_folk_girl still pass.
const SEC_MODULAR_BONE_RE =
  /^sec_(hair|hem|cloth|cape|sleeve|bag|beard|tail|ear|acc)_(l|r|c)(f|b)?([0-9])_([1-3])$/;
const SKIRT_BONE_RE = /^skirt_/i;
export const REST_POSE_TOLERANCE_M = 0.001;
// Joint orientation parity: ~0.57 deg, about what 1 mm is across a 10 cm bone.
export const REST_POSE_ROTATION_TOLERANCE_RAD = 0.01;
// Float slack so a joint exactly 1.0 mm off is not failed by rounding.
const REST_POSE_EPSILON_M = 1e-6;
// Weight-sum tolerance by WEIGHTS accessor: float 1e-3; normalized
// UNSIGNED_BYTE/SHORT allow rounding of up to 4 components (2/max).
const FLOAT_WEIGHT_TOLERANCE = 1e-3;
const U8_WEIGHT_TOLERANCE = 2 / 255;
const U16_WEIGHT_TOLERANCE = 2 / 65535;

function weightSumTolerance(accessor) {
  if (!accessor.getNormalized()) return FLOAT_WEIGHT_TOLERANCE;
  const array = accessor.getArray();
  if (array instanceof Uint8Array) return U8_WEIGHT_TOLERANCE;
  if (array instanceof Uint16Array) return U16_WEIGHT_TOLERANCE;
  return FLOAT_WEIGHT_TOLERANCE;
}

/** The reference with the smallest symmetric joint difference (first wins ties). */
function closestReference(references, joints) {
  return references.reduce((best, ref) =>
    jointSetDistance(joints, ref.joints) < jointSetDistance(joints, best.joints)
      ? ref
      : best,
  );
}

/**
 * An allowExtras reference is engaged only when it is the closest reference
 * AND the joints contain its whole core or declare sec_/prop_ intent.
 */
function engagedExtrasReference(references, joints) {
  if (references.length === 0) return null;
  const closest = closestReference(references, joints);
  if (!closest.allowExtras) return null;
  const hasIntent = joints.some((n) => /^(sec_|prop_)/.test(n));
  return hasIntent || closest.joints.every((n) => joints.includes(n))
    ? closest
    : null;
}

/**
 * S1-S4 against an allowExtras reference. Returns [ruleId, detail] violations.
 * @returns {[string, string][]}
 */
function checkSkeletonExtras(ref, joints, parents) {
  const violations = [];
  const core = new Set(ref.joints);
  const jointSet = new Set(joints);
  const extras = joints.filter((n) => !core.has(n));

  // S1: core present, every core parent link unchanged.
  const missing = ref.joints.filter((n) => !jointSet.has(n));
  if (missing.length)
    violations.push([
      "skeleton-core",
      `missing core joints: ${missing.join(", ")}`,
    ]);
  for (const name of ref.joints) {
    const expected = ref.parents?.[name];
    if (!jointSet.has(name) || expected === undefined) continue;
    if (expected !== null && !jointSet.has(expected)) continue; // already reported as missing
    if ((parents[name] ?? null) !== expected) {
      violations.push([
        "skeleton-core",
        `${name} parent is ${parents[name] ?? "none"}, expected ${expected ?? "none"}`,
      ]);
    }
  }

  // S2 grammar + S3 topology, per extra joint.
  const secParents = new Set([...(ref.secParents ?? [])]);
  const sleeveParents = new Set([...secParents, ...(ref.sleeveParents ?? [])]);
  const propParents = new Set(ref.propParents ?? []);
  for (const name of extras) {
    const parent = parents[name] ?? null;
    if (Object.hasOwn(ref.fixedExtras ?? {}, name)) {
      const expected = ref.fixedExtras[name];
      if (parent !== expected) {
        violations.push([
          "skeleton-topology",
          `${name} parent is ${parent ?? "none"}, expected ${expected}`,
        ]);
      }
      continue;
    }
    const sec = SEC_BONE_RE.exec(name);
    if (sec) {
      const k = Number(sec[5]);
      if (k === 1) {
        const allowed = sec[1] === "sleeve" ? sleeveParents : secParents;
        if (!allowed.has(parent)) {
          violations.push([
            "skeleton-topology",
            `${name} parent ${parent ?? "none"} not in [${[...allowed].join(", ")}]`,
          ]);
        }
      } else {
        const expected = name.replace(/_[1-4]$/, `_${k - 1}`);
        if (parent !== expected) {
          violations.push([
            "skeleton-topology",
            `${name} parent is ${parent ?? "none"}, expected ${expected}`,
          ]);
        }
      }
    } else if (PROP_BONE_RE.test(name)) {
      if (!propParents.has(parent)) {
        violations.push([
          "skeleton-topology",
          `${name} parent ${parent ?? "none"} not in [${[...propParents].join(", ")}]`,
        ]);
      }
    } else {
      violations.push([
        "skeleton-grammar",
        `${name} matches neither sec_<kind>_<side><chain>_<1-4> nor prop_<kind>_<side>`,
      ]);
    }
  }

  // S4 cap.
  if (extras.length > EXTRA_BONE_CAP) {
    violations.push([
      "skeleton-cap",
      `${extras.length} extra bones > ${EXTRA_BONE_CAP} cap`,
    ]);
  }
  return violations;
}

/**
 * Weight sanity on skinned primitives only: no unweighted vertex,
 * |sum(w)-1| <= tolerance over WEIGHTS_0 (+ WEIGHTS_1 when JOINTS_1 exists,
 * which warns that >4 influences are not checked, or fails when
 * maxFourInfluences is set). Normalized UNSIGNED_BYTE/SHORT accessors are
 * decoded by getElement.
 * @returns {{violations: string[], warnings: string[]}}
 */
function checkSkinWeights(doc, { maxFourInfluences = false } = {}) {
  const violations = [];
  const warnings = [];
  const seen = new Set();
  const buf = [0, 0, 0, 0];
  for (const node of doc.getRoot().listNodes()) {
    const mesh = node.getMesh();
    if (!node.getSkin() || !mesh) continue;
    for (const prim of mesh.listPrimitives()) {
      if (seen.has(prim)) continue;
      seen.add(prim);
      const weights1 = prim.getAttribute("JOINTS_1")
        ? prim.getAttribute("WEIGHTS_1")
        : null;
      if (prim.getAttribute("JOINTS_1") && maxFourInfluences) {
        violations.push(
          `${mesh.getName()} has JOINTS_1 (>4 skin influences; modular parts allow at most 4)`,
        );
      } else if (prim.getAttribute("JOINTS_1")) {
        warnings.push(
          `skin-weights: ${mesh.getName()} has JOINTS_1 (>4 influences not checked)`,
        );
        if (!weights1)
          warnings.push(
            `skin-weights: ${mesh.getName()} has JOINTS_1 but no WEIGHTS_1`,
          );
      }
      const weights = prim.getAttribute("WEIGHTS_0");
      if (!weights) {
        violations.push(
          `${mesh.getName()}: skinned primitive has no WEIGHTS_0`,
        );
        continue;
      }
      // Rounding error adds up across both weight sets.
      const tolerance =
        weightSumTolerance(weights) +
        (weights1 ? weightSumTolerance(weights1) : 0);
      const buf1 = [0, 0, 0, 0];
      let zero = 0;
      let off = 0;
      for (let i = 0; i < weights.getCount(); i++) {
        weights.getElement(i, buf);
        let sum = buf[0] + buf[1] + buf[2] + buf[3];
        if (weights1) {
          weights1.getElement(i, buf1);
          sum += buf1[0] + buf1[1] + buf1[2] + buf1[3];
        }
        if (sum === 0) zero++;
        else if (!Number.isFinite(sum) || Math.abs(sum - 1) > tolerance) off++;
      }
      if (zero)
        violations.push(
          `${mesh.getName()}: ${zero} vertices have all-zero weights`,
        );
      if (off)
        violations.push(
          `${mesh.getName()}: ${off} vertices have weights not summing to 1`,
        );
    }
  }
  return { violations, warnings };
}

/**
 * Modular-part bone rules: every joint outside the master rig is a
 * sec_<kind>_<side><chain>_<1-3> bone with an unbroken chain, skirt_* is
 * banned, and the extras count stays within maxExtraBones.
 * @returns {[string, string][]}
 */
function checkModularSkeleton(master, joints, parents, maxExtraBones) {
  const violations = [];
  const core = new Set(master.joints);
  const secParents = new Set(master.secParents ?? []);
  const sleeveParents = new Set([...secParents, ...(master.sleeveParents ?? [])]);
  const extras = joints.filter((n) => !core.has(n));
  for (const name of extras) {
    if (SKIRT_BONE_RE.test(name)) {
      violations.push([
        "skeleton-grammar",
        `${name}: skirt_* bones are banned on modular parts (use split/above-knee hems or canonical sec_*)`,
      ]);
      continue;
    }
    const sec = SEC_MODULAR_BONE_RE.exec(name);
    if (!sec) {
      violations.push([
        "skeleton-grammar",
        `${name} is not sec_<kind>_<side><chain>_<1-3> (modular sec_* depth is 1..3)`,
      ]);
      continue;
    }
    const k = Number(sec[5]);
    if (k === 1) {
      const allowed = sec[1] === "sleeve" ? sleeveParents : secParents;
      if (!allowed.has(parents[name])) {
        violations.push([
          "skeleton-topology",
          `${name} parent ${parents[name] ?? "none"} not in [${[...allowed].join(", ")}]`,
        ]);
      }
      continue;
    }
    const expected = name.replace(/_[1-3]$/, `_${k - 1}`);
    if (parents[name] !== expected) {
      violations.push([
        "skeleton-topology",
        `${name} parent is ${parents[name] ?? "none"}, expected ${expected}`,
      ]);
    }
  }
  if (extras.length > maxExtraBones) {
    violations.push([
      "skeleton-cap",
      `${extras.length} extra bones > ${maxExtraBones} cap`,
    ]);
  }
  return violations;
}

/** Unit-length columns of a column-major 4x4's upper 3x3 (scale removed). */
function rotationBasis(m) {
  const basis = [];
  for (const c of [0, 4, 8]) {
    const len = Math.hypot(m[c], m[c + 1], m[c + 2]) || 1;
    basis.push(m[c] / len, m[c + 1] / len, m[c + 2] / len);
  }
  return basis;
}

/** Angle (rad) between two rotation bases: acos((trace(Ra^T Rb) - 1) / 2). */
function basisAngle(a, b) {
  let trace = 0;
  for (let i = 0; i < 9; i++) trace += a[i] * b[i];
  return Math.acos(Math.min(1, Math.max(-1, (trace - 1) / 2)));
}

/** World-space rest position and rotation basis of every skin joint, plus the parent map. */
function restPoseFromDoc(doc) {
  const positions = new Map();
  const bases = new Map();
  for (const skin of doc.getRoot().listSkins()) {
    for (const joint of skin.listJoints()) {
      const m = joint.getWorldMatrix();
      positions.set(joint.getName(), [m[12], m[13], m[14]]);
      bases.set(joint.getName(), rotationBasis(m));
    }
  }
  return { positions, bases, parents: jointParents(doc) };
}

/**
 * Reads a rest-pose reference: a base .glb, or a JSON file
 * `{ "joints": { name: [x, y, z] }, "parents": { name: parent|null },
 *    "bases"?: { name: [9 numbers, unit rotation columns] } }`.
 * Every master joint needs a `bases` row, or the rest-pose rule fails.
 * @param {string} source
 * @returns {Promise<{positions: Map<string, number[]>, bases: Map<string, number[]>, parents: Record<string, string|null>}>}
 */
export async function readRestPose(source) {
  if (source.toLowerCase().endsWith(".json")) {
    const data = JSON.parse(readFileSync(source, "utf8"));
    return {
      positions: new Map(Object.entries(data.joints ?? {})),
      bases: new Map(Object.entries(data.bases ?? {})),
      parents: data.parents ?? {},
    };
  }
  return restPoseFromDoc(await loadGlb(source));
}

const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/**
 * Rest-pose parity of a part against its base skeleton: both must carry every
 * master joint; every shared joint must sit within REST_POSE_TOLERANCE_M and
 * REST_POSE_ROTATION_TOLERANCE_RAD (when the base has rotations), and so must
 * every shared bone's length. Returns detail strings for the "rest-pose" rule.
 */
function checkRestPose(part, base, masterJoints) {
  const limit = REST_POSE_TOLERANCE_M + REST_POSE_EPSILON_M;
  const details = [];
  for (const [label, pose] of [["base skeleton", base], ["part", part]]) {
    const missing = masterJoints.filter((n) => !pose.positions.has(n));
    if (missing.length) details.push(`${label} lacks master joint(s) ${missing.join(", ")}`);
  }
  const noRotation = masterJoints.filter((n) => !base.bases.has(n));
  if (noRotation.length) details.push(`base skeleton has no rotation for master joint(s) ${noRotation.join(", ")} (JSON needs "bases")`);
  if (details.length) return details;
  const shared = [...part.positions.keys()].filter((n) => base.positions.has(n));
  const mm = (m) => `${(m * 1000).toFixed(3)} mm`;
  const summarize = (label, offs) => {
    offs.sort((a, b) => b[1] - a[1]);
    return `${offs.length} ${label} off the base by > ${mm(REST_POSE_TOLERANCE_M)} ` +
      `(worst ${offs[0][0]} ${mm(offs[0][1])}; ${offs.slice(0, 5).map(([n]) => n).join(", ")})`;
  };
  const positionOffs = [];
  const lengthOffs = [];
  const rotationOffs = [];
  for (const name of shared) {
    const d = distance(part.positions.get(name), base.positions.get(name));
    if (!(d <= limit)) positionOffs.push([name, d]);
    if (base.bases.has(name)) {
      const angle = basisAngle(part.bases.get(name), base.bases.get(name));
      if (!(angle <= REST_POSE_ROTATION_TOLERANCE_RAD)) rotationOffs.push([name, angle]);
    }
    const parent = part.parents[name];
    if (parent && base.parents[name] === parent && base.positions.has(parent)) {
      const lenPart = distance(part.positions.get(name), part.positions.get(parent));
      const lenBase = distance(base.positions.get(name), base.positions.get(parent));
      const dl = Math.abs(lenPart - lenBase);
      if (!(dl <= limit)) lengthOffs.push([`${parent}->${name}`, dl]);
    }
  }
  if (positionOffs.length) details.push(summarize("joint position(s)", positionOffs));
  if (lengthOffs.length) details.push(summarize("bone length(s)", lengthOffs));
  if (rotationOffs.length) {
    rotationOffs.sort((a, b) => b[1] - a[1]);
    details.push(
      `${rotationOffs.length} joint rotation(s) off the base by > ${REST_POSE_ROTATION_TOLERANCE_RAD} rad ` +
        `(worst ${rotationOffs[0][0]} ${rotationOffs[0][1].toFixed(4)} rad)`,
    );
  }
  return details;
}

/** Skinned mesh nodes of the primary scene graph (the body a whole-body outfit is made of). */
function skinnedMeshNodes(doc) {
  return doc.getRoot().listNodes().filter((n) => n.getSkin() && n.getMesh());
}

/**
 * World-space [x, y, z] of every vertex of a primitive at rest: a skinned mesh's vertices are already in bind
 * (rest) space and its node transform is ignored (glTF spec); any other mesh goes through its node's world matrix.
 */
function worldPositions(node, prim) {
  const m = node.getSkin() ? [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1] : node.getWorldMatrix();
  const acc = prim.getAttribute("POSITION");
  const out = [];
  const v = [0, 0, 0];
  for (let i = 0; i < acc.getCount(); i++) {
    acc.getElement(i, v);
    out.push([
      m[0] * v[0] + m[4] * v[1] + m[8] * v[2] + m[12],
      m[1] * v[0] + m[5] * v[1] + m[9] * v[2] + m[13],
      m[2] * v[0] + m[6] * v[1] + m[10] * v[2] + m[14],
    ]);
  }
  return out;
}

const inBox = (u, v, [u0, v0, u1, v1]) => u >= u0 && u <= u1 && v >= v0 && v <= v1;
const FACE_UV_SLACK = 1e-4;
// Max |UV - front projection| of a standard-layout Face vertex (1% of the frame, ~2 mm).
const FACE_UV_PROJECTION_TOLERANCE = 0.01;

/**
 * Whole-body Face contract: an opaque, textured material named faceName on a skinned primitive, apart from at
 * least one body/outfit material, with every TEXCOORD_0 in [0,1]. With a standard layout, every Face UV must equal
 * the front projection of its rest position in the Head-anchored faceUvLayout frame (so a flipped or mirrored
 * layout fails), and UVs must land in both eye boxes. Returns [rule, detail] pairs.
 */
function checkFaceMaterial(doc, faceName, layout, anchor) {
  const nodes = skinnedMeshNodes(doc);
  const prims = nodes.flatMap((n) => n.getMesh().listPrimitives());
  const face = nodes.flatMap((n) =>
    n.getMesh().listPrimitives().filter((p) => p.getMaterial()?.getName() === faceName).map((p) => [n, p]),
  );
  if (face.length === 0) return [["face-material", `no '${faceName}' material on a skinned mesh`]];
  const out = [];
  if (face.length === prims.length) {
    out.push(["face-material", `'${faceName}' is the only material (the face must be its own surface beside body/outfit)`]);
  }
  if (face.some(([, p]) => !p.getMaterial().getBaseColorTexture())) {
    out.push(["face-material", `'${faceName}' has no base colour texture`]);
  }
  if (face.some(([, p]) => p.getMaterial().getAlphaMode() !== "OPAQUE")) {
    out.push(["face-material", `'${faceName}' must be OPAQUE (overlays composite in the face shader)`]);
  }
  if (layout && !anchor) out.push(["face-uv", `no '${layout.anchorJoint}' joint to anchor the Face UV layout`]);
  const span = (r) => Array.isArray(r) && r.length === 2 && r[1] - r[0] > 0;
  if (layout && !(span(layout.frameXM) && span(layout.frameYAboveAnchorM))) {
    return [...out, ["face-uv", "faceUvLayout frame must have a positive width and height"]];
  }
  const boxes = layout ? ["leftEye", "rightEye"] : [];
  const hits = Object.fromEntries(boxes.map((b) => [b, 0]));
  let outside = 0;
  let total = 0;
  let offProjection = 0;
  let worstOff = 0;
  const t = [0, 0];
  for (const [node, prim] of face) {
    const uv = prim.getAttribute("TEXCOORD_0");
    if (!uv) {
      out.push(["face-uv", `'${faceName}' primitive has no TEXCOORD_0`]);
      continue;
    }
    const pos = worldPositions(node, prim);
    for (let i = 0; i < uv.getCount(); i++) {
      uv.getElement(i, t);
      total++;
      if (t.some((c) => !(c >= -FACE_UV_SLACK && c <= 1 + FACE_UV_SLACK))) outside++;
      for (const b of boxes) if (inBox(t[0], t[1], layout[b])) hits[b]++;
      if (layout && anchor) {
        const [x0, x1] = layout.frameXM;
        const [y0, y1] = layout.frameYAboveAnchorM.map((d) => anchor[1] + d);
        const off = Math.max(Math.abs(t[0] - (pos[i][0] - x0) / (x1 - x0)), Math.abs(t[1] - (1 - (pos[i][1] - y0) / (y1 - y0))));
        if (off > FACE_UV_PROJECTION_TOLERANCE) offProjection++;
        worstOff = Math.max(worstOff, off);
      }
    }
  }
  if (outside) out.push(["face-uv", `${outside}/${total} '${faceName}' UVs outside [0,1]`]);
  if (offProjection) {
    out.push([
      "face-uv",
      `${offProjection}/${total} '${faceName}' UVs off the standard front projection by > ${FACE_UV_PROJECTION_TOLERANCE} ` +
        `(worst ${worstOff.toFixed(3)}; flipped, mirrored or not projected)`,
    ]);
  }
  for (const b of boxes) {
    if (total && !hits[b]) out.push(["face-uv", `no '${faceName}' UV inside the standard ${b} box [${layout[b].join(", ")}]`]);
  }
  return out;
}

/** Ray (origin o, unit dir d) to triangle distance, or Infinity (Moller-Trumbore, both faces). */
function rayTriangle(o, d, a, b, c) {
  const e1 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  const e2 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
  const p = [d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0]];
  const det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2];
  if (Math.abs(det) < 1e-12) return Infinity;
  const s = [o[0] - a[0], o[1] - a[1], o[2] - a[2]];
  const u = (s[0] * p[0] + s[1] * p[1] + s[2] * p[2]) / det;
  if (u < 0 || u > 1) return Infinity;
  const q = [s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0]];
  const v = (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]) / det;
  if (v < 0 || u + v > 1) return Infinity;
  const dist = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / det;
  return dist > 0 ? dist : Infinity;
}

function meshTriangles(doc) {
  const tris = [];
  for (const node of doc.getRoot().listNodes()) {
    for (const prim of node.getMesh()?.listPrimitives() ?? []) {
      if (prim.getMode() !== 4) continue;
      const pos = worldPositions(node, prim);
      const idx = prim.getIndices();
      const n = idx ? idx.getCount() : pos.length;
      const at = (i) => pos[idx ? idx.getScalar(i) : i];
      for (let i = 0; i + 2 < n; i += 3) tris.push([at(i), at(i + 1), at(i + 2)]);
    }
  }
  return tris;
}

/**
 * Capped-scalp crown clearance: from the skull centre (mean of cfg.centreJoints), every skinned vertex at least
 * cfg.minElevationDeg above it casts a ray outward; the first hit on each fitted hair GLB must lie >= cfg.minM
 * beyond the vertex (radial clearance inside the inner wig shell). A ray that misses the hair is uncovered there.
 * @returns {Promise<[string, string][]>}
 */
async function checkScalpClearance(doc, joints, hairGlbs, cfg) {
  if (!hairGlbs?.length) return [["scalp-clearance", "capped scalp needs fitted hair references (hairGlbs / --hair-glb)"]];
  if (!(cfg?.minM > 0) || !(cfg.minCoverage > 0 && cfg.minCoverage <= 1)) {
    return [["scalp-clearance", "scalpClearance config needs minM > 0 and minCoverage in (0, 1]"]];
  }
  const centres = cfg.centreJoints.map((j) => joints.get(j));
  if (centres.some((c) => !c)) return [["scalp-clearance", `missing skull centre joint(s) ${cfg.centreJoints.join(", ")}`]];
  const c = [0, 1, 2].map((k) => centres.reduce((sum, p) => sum + p[k], 0) / centres.length);
  const minSin = Math.sin((cfg.minElevationDeg * Math.PI) / 180);
  const crown = [];
  for (const node of skinnedMeshNodes(doc)) {
    for (const prim of node.getMesh().listPrimitives()) {
      for (const p of worldPositions(node, prim)) {
        const d = [p[0] - c[0], p[1] - c[1], p[2] - c[2]];
        const r = Math.hypot(...d);
        if (r > 1e-6 && d[1] / r >= minSin) crown.push({ p, r, dir: d.map((x) => x / r) });
      }
    }
  }
  if (!crown.length) return [["scalp-clearance", "no skin above the skull centre (no crown to fit hair on)"]];
  const out = [];
  const mm = (m) => `${(m * 1000).toFixed(1)} mm`;
  for (const hairPath of hairGlbs) {
    if (!existsSync(hairPath)) {
      out.push(["scalp-clearance", `hair reference ${hairPath} not found`]);
      continue;
    }
    const tris = meshTriangles(await loadGlb(hairPath));
    let worst = null;
    let under = 0;
    let hits = 0;
    for (const v of crown) {
      let hit = Infinity;
      for (const [a, b, t] of tris) hit = Math.min(hit, rayTriangle(c, v.dir, a, b, t));
      if (hit === Infinity) continue;
      hits++;
      const clearance = hit - v.r;
      if (clearance < cfg.minM) under++;
      if (!worst || clearance < worst.clearance) worst = { clearance, p: v.p };
    }
    if (hits < cfg.minCoverage * crown.length) {
      out.push([
        "scalp-clearance",
        `${path.basename(hairPath)} covers ${hits}/${crown.length} crown rays (< ${cfg.minCoverage * 100}%): ` +
          "not fitted on this rest pose (wrong space or offset?)",
      ]);
    }
    if (worst && worst.clearance < cfg.minM) {
      out.push([
        "scalp-clearance",
        `${path.basename(hairPath)}: ${under}/${crown.length} crown vertices within ${mm(cfg.minM)} of the inner wig shell ` +
          `(worst ${mm(worst.clearance)} at [${worst.p.map((x) => x.toFixed(3)).join(", ")}])`,
      ]);
    }
  }
  return out;
}

/** Scene paths of every hairPart entry: the wigs a capped scalp must clear (an unpulled wig fails as not found). */
// shortcut: every hairPart is fitted to every capped scalp (all wigs today are elf); scope by race once a second
// race ships wigs.
export function hairPartScenes(entries, repoRoot) {
  return Object.values(entries ?? {})
    .filter((e) => e?.kind === "hairPart" && typeof e.scene === "string" && e.scene !== "")
    .map((e) => resolveScenePath(e.scene, repoRoot));
}

/** Base socket contract: the required socket joints a base lacks. A declared name off prop_<kind>_<side> is a config error. */
function missingSockets(sockets, kind, joints) {
  const declared = [...(sockets.required ?? []), ...(sockets.optional ?? [])];
  const offGrammar = declared.filter((n) => !PROP_BONE_RE.test(n));
  if (offGrammar.length) {
    throw new Error(`validateGlb: kind "${kind}" declares socket(s) ${offGrammar.join(", ")} off prop_<kind>_<side>`);
  }
  return (sockets.required ?? []).filter((n) => !joints.includes(n));
}

function licenseLedgerHasEntry(ledgerPath, assetKey) {
  const text = readFileSync(ledgerPath, "utf8").toLowerCase();
  return text.includes(assetKey.toLowerCase());
}

/**
 * Texture-budget verdict for a document.
 * - 'empty': no textures at all -- nothing to check, pass silently.
 * - 'unreadable': textures exist but none expose a decodable size --
 *   never pass silently, never a hard fail; always a warning.
 * - 'ok': largest readable texture is within budgetPx.
 * - 'oversize': largest readable texture exceeds budgetPx.
 * @param {import('@gltf-transform/core').Document} doc
 * @param {number} budgetPx
 */
export function textureBudgetStatus(doc, budgetPx) {
  const textures = doc.getRoot().listTextures();
  if (textures.length === 0) return { status: "empty" };
  const largest = maxTextureSize(doc);
  const hasReadable = textures.some((t) => t.getSize());
  if (!hasReadable && largest === 0) return { status: "unreadable" };
  if (largest > budgetPx) return { status: "oversize", size: largest };
  return { status: "ok", size: largest };
}

/**
 * Validates a single baked .glb against Khronos structural rules and
 * atlas-forge's game rules for `kind`.
 * @param {string} glbPath
 * @param {{kind: string, tier?: "bespoke"|"seed", anims?: object|null, rigMode?: "h1-vrm"|"humanoid"|null, configDir?: string, licenseLedger?: string, licenseKey?: string, baseGlb?: string}} opts
 * @returns {Promise<{failures: string[], warnings: string[]}>}
 */
export async function validateGlb(glbPath, opts = {}) {
  const {
    kind,
    tier = "bespoke",
    anims = null,
    rigMode: rigModeOpt = null,
    configDir,
    licenseLedger,
    licenseKey,
    baseGlb,
    hairGlbs,
  } = opts;
  const config = loadConfig(configDir);
  const kindConfig = Object.hasOwn(config.kinds, kind)
    ? config.kinds[kind]
    : null;
  if (!kindConfig) {
    throw new Error(`validateGlb: unknown kind "${kind}"`);
  }
  const rigMode = rigModeOpt ?? kindConfig.rigMode ?? null;
  if (![null, "h1-vrm", "humanoid"].includes(rigMode)) {
    throw new Error(`validateGlb: unknown rigMode "${rigMode}"`);
  }

  const failures = [];
  const warnings = [];
  // Modular parts have no seed tier: their contract is fail-closed.
  const demote = tier === "seed" && !kindConfig.modular;

  // Game-rule failures are demoted to warnings at seed tier; structural
  // (Khronos) errors and provenance are never routed through this.
  function report(rule, detail) {
    const message = `${rule}: ${detail}`;
    if (demote) warnings.push(message);
    else failures.push(message);
  }

  // 1. Khronos structural validation -- always a hard failure, never
  // demoted. External resources (e.g. a texture URI like
  // Textures/colormap.png sitting next to the glb) are resolved relative to
  // the glb's directory; a resource that's genuinely absent on disk is
  // reported as a warning, not a structural failure.
  const bytes = readFileSync(glbPath);
  const structuralReport = await validator.validateBytes(
    new Uint8Array(bytes),
    { uri: glbPath, externalResourceFunction: makeResourceLoader(glbPath) },
  );
  for (const issue of structuralReport.issues.messages) {
    if (issue.severity !== 0) continue;
    const markerIndex = issue.message.indexOf(RESOURCE_MISSING_MARKER);
    if (issue.code === "IO_ERROR" && markerIndex !== -1) {
      const uri = issue.message.slice(
        markerIndex + RESOURCE_MISSING_MARKER.length,
      );
      warnings.push(`resources: ${uri} unresolved`);
      continue;
    }
    failures.push(`structural: ${issue.code} - ${issue.message}`);
  }

  const doc = await loadGlb(glbPath);

  // 2. Height range (modular parts have none: rest-pose parity pins them).
  if (kindConfig.heightRange) {
    const height = sceneHeight(doc);
    const [minHeight, maxHeight] = kindConfig.heightRange;
    if (height < minHeight || height > maxHeight) {
      report(
        "height",
        `${height.toFixed(3)}u (expected ${minHeight}-${maxHeight}u)`,
      );
    }
  }

  // 3. Pivot: feet on the ground plane, centered on X/Z. Measured from
  // SKINNED meshes only -- bone-parented attachment meshes (a sword held out
  // in front) are unskinned and would drag the bbox center off-axis for
  // legitimate characters. Falls back to whole-scene bounds when nothing is
  // skinned (plain props). The height rule above stays whole-scene.
  // groundPivot: false (hairPart) skips only the feet-on-ground |minY| test;
  // pivot: false (weapon) skips it all, since grip_main, not the bbox, is the mount.
  const checkGround = kindConfig.groundPivot !== false;
  const pivotBounds = skinnedBounds(doc);
  const baseY = pivotBounds.min[1];
  const centerX = (pivotBounds.min[0] + pivotBounds.max[0]) / 2;
  const centerZ = (pivotBounds.min[2] + pivotBounds.max[2]) / 2;
  if (
    kindConfig.pivot !== false &&
    ((checkGround && Math.abs(baseY) > PIVOT_Y_TOLERANCE) ||
      Math.abs(centerX) > PIVOT_XZ_TOLERANCE ||
      Math.abs(centerZ) > PIVOT_XZ_TOLERANCE)
  ) {
    report(
      "pivot",
      `minY=${baseY.toFixed(3)}, center=(${centerX.toFixed(3)}, ${centerZ.toFixed(3)}) ` +
        `(expected |minY|<=${PIVOT_Y_TOLERANCE}, |x|<=${PIVOT_XZ_TOLERANCE}, |z|<=${PIVOT_XZ_TOLERANCE})`,
    );
  }

  // 4. Animation clips: every required state, plus every optional state the
  // map names. A value is one clip name or a list of variants (all must exist).
  const clipMap = anims ?? kindConfig.defaultClipMap ?? config.defaultClipMap;
  const clipNames = listClipNames(doc);
  const optionalMapped = (kindConfig.optionalStates ?? []).filter(
    (s) => clipMap[s] != null,
  );
  for (const state of [...kindConfig.requiredStates, ...optionalMapped]) {
    const mapped = clipMap[state];
    const names = Array.isArray(mapped) ? [...mapped] : [mapped];
    if (names.length === 0) {
      report("clips", `anims.${state} is empty`);
      continue;
    }
    for (const mappedName of names) {
      if (!mappedName || !clipNames.includes(mappedName)) {
        report(
          "clips",
          `state '${state}' -> expected clip '${mappedName}' not found (have: ${
            clipNames.join(", ") || "none"
          })`,
        );
      }
    }
  }

  // 5. Skeleton: joint set must exactly match ANY reference in the list.
  // For kinds with a shared reference list, a missing file is skipped with a
  // warning; a kind that declares its own rigReference must have it (below).
  const joints = jointNames(doc);
  const rigReferencePaths = Array.isArray(kindConfig.rigReference)
    ? kindConfig.rigReference.map((p) => path.join(config.configDir, p))
    : config.rigReferencePaths;
  // A kind that declares its own rigReference must have it: a missing or
  // empty file fails (never skips), or a broken checkout would pass everything.
  let rigReferenceBroken = false;
  if (Array.isArray(kindConfig.rigReference)) {
    for (const refPath of rigReferencePaths) {
      let ok = false;
      try {
        ok = existsSync(refPath) && loadRigReference(refPath).joints.length > 0;
      } catch {
        ok = false;
      }
      if (!ok) {
        rigReferenceBroken = true;
        report(
          "skeleton",
          `rig reference missing for kind ${kind} (${path.basename(refPath)} missing, empty or unreadable)`,
        );
      }
    }
  }
  const { references: rigReferences, matched: skeletonMatched } =
    rigReferenceBroken
      ? { references: [], matched: false }
      : checkSkeleton(rigReferencePaths, joints, warnings);
  const extrasRef = skeletonMatched
    ? null
    : engagedExtrasReference(rigReferences, joints);
  const requireSecHair = Boolean(kindConfig.requireSecHair || rigMode === "h1-vrm");
  if (requireSecHair) {
    const secHair = joints.filter((n) => /^sec_hair_/.test(n));
    if (secHair.length === 0) {
      report("skeleton-sec-hair", "H1 VRM mode requires at least one canonical sec_hair_* secondary chain");
    }
    const hasWeaponSocket = joints.includes("prop_weapon_r") || joints.includes("handslot.r");
    if (!hasWeaponSocket) {
      report("skeleton-socket", "H1 VRM mode requires prop_weapon_r or handslot.r weapon socket bone");
    }
  }
  if (rigMode === "humanoid" && !skeletonMatched) {
    const hasCoreHips = joints.some((n) => /(^|:)Hips$/.test(n));
    const hasCoreHead = joints.some((n) => /(^|:)Head$/.test(n));
    const hasCoreHands =
      joints.some((n) => /(^|:)LeftHand$/.test(n)) &&
      joints.some((n) => /(^|:)RightHand$/.test(n));
    const hasCoreFeet =
      joints.some((n) => /(^|:)LeftFoot$/.test(n)) &&
      joints.some((n) => /(^|:)RightFoot$/.test(n));
    if (hasCoreHips && hasCoreHead && hasCoreHands && hasCoreFeet) {
      const badSec = joints.filter((n) => n.startsWith("sec_") && !SEC_BONE_RE.test(n));
      if (badSec.length > 0) {
        report("skeleton-grammar", `invalid sec_* bones in humanoid rig mode: ${badSec.join(", ")}`);
      }
      if (!kindConfig.modular) {
        const weightCheck = checkSkinWeights(doc);
        for (const detail of weightCheck.violations) report("skin-weights", detail);
        warnings.push(...weightCheck.warnings);
      }
    } else {
      report("skeleton", "humanoid rig mode missing required core bones (Hips/Head/LeftHand/RightHand/LeftFoot/RightFoot)");
    }
  } else if (extrasRef) {
    if (!extrasRef.parents) {
      warnings.push(
        `skeleton-core: reference ${path.basename(extrasRef.path)} has no parents map, parent checks skipped`,
      );
    }
    for (const [rule, detail] of checkSkeletonExtras(
      extrasRef,
      joints,
      jointParents(doc),
    )) {
      report(rule, detail);
    }
    if (!kindConfig.modular && joints.some((n) => !extrasRef.joints.includes(n))) {
      const weightCheck = checkSkinWeights(doc);
      for (const detail of weightCheck.violations)
        report("skin-weights", detail);
      warnings.push(...weightCheck.warnings);
    }
  } else if (rigReferences.length > 0 && !skeletonMatched) {
    // Name the closest reference (smallest symmetric difference) in the
    // FAIL message, to point at the most likely intended rig.
    const closest = closestReference(rigReferences, joints);
    report(
      "skeleton",
      `joints [${joints.join(", ")}] != reference [${closest.joints.join(", ")}] ` +
        `(closest: ${path.basename(closest.path)})`,
    );
  }

  // 5a. Modular parts (outfitPart/hairPart): SSoT bone grammar, a hard
  // 4-influence cap with weights always checked, and rest-pose parity.
  if (kindConfig.modular) {
    let master = null;
    try {
      master = loadRigReference(path.join(config.configDir, kindConfig.masterRig));
    } catch (err) {
      report("skeleton", `master rig for kind ${kind} unreadable (${kindConfig.masterRig}: ${err.message})`);
    }
    if (master) {
      for (const [rule, detail] of checkModularSkeleton(
        master,
        joints,
        jointParents(doc),
        kindConfig.maxExtraBones ?? EXTRA_BONE_CAP,
      )) {
        report(rule, detail);
      }
    }
    const weightCheck = checkSkinWeights(doc, { maxFourInfluences: true });
    for (const detail of weightCheck.violations) report("skin-weights", detail);
    warnings.push(...weightCheck.warnings);
    if (kindConfig.requireRestPose) {
      if (!baseGlb) {
        report("rest-pose", `${kind} needs a base skeleton reference (--base-glb <glb|json>, or manifest baseSkeleton)`);
      } else if (!existsSync(baseGlb)) {
        report("rest-pose", `base skeleton ${baseGlb} not found`);
      } else if (master) {
        for (const detail of checkRestPose(restPoseFromDoc(doc), await readRestPose(baseGlb), master.joints)) {
          report("rest-pose", detail);
        }
      }
    }
  }

  // 5a2. Whole-body outfits (Option 1): one dedicated Face surface on the standard Face UV layout, and a capped
  // scalp that sits inside every fitted wig. There is no neck cut, so no neck-seam rule.
  const { positions: restJoints } = restPoseFromDoc(doc);
  if (kindConfig.requireFaceMaterial) {
    const layout = kindConfig.standardFaceUvLayout ? config.faceUvLayout : null;
    const anchor = layout ? restJoints.get(layout.anchorJoint) : undefined;
    for (const [rule, detail] of checkFaceMaterial(doc, kindConfig.faceMaterialName ?? "Face", layout, anchor)) {
      report(rule, detail);
    }
  }
  if (kindConfig.cappedScalp) {
    const positions = restJoints;
    for (const [rule, detail] of await checkScalpClearance(doc, positions, hairGlbs, config.scalpClearance)) {
      report(rule, detail);
    }
  }

  // 5a3. Declared contracts: base socket bones, alpha-card sidedness, the
  // weapon's single material and its mount empties. Fail-closed at every tier:
  // a seed asset missing a mount still cannot mount.
  const contract = (rule, detail) => failures.push(`${rule}: ${detail}`);
  if (kindConfig.sockets) {
    const missing = missingSockets(kindConfig.sockets, kind, joints);
    if (missing.length) contract("sockets", `missing required socket bone(s) ${missing.join(", ")}`);
  }
  const materials = doc.getRoot().listMaterials();
  if (kindConfig.doubleSidedAlphaCards) {
    const singleSided = materials
      .filter((m) => m.getAlphaMode() !== "OPAQUE" && !m.getDoubleSided())
      .map((m) => `'${m.getName()}' (${m.getAlphaMode()})`);
    if (singleSided.length) {
      contract(
        "material-contract",
        `alpha-card material(s) ${singleSided.join(", ")} must be doubleSided: true (single-sided cards draw outline hulls)`,
      );
    }
  }
  if (kindConfig.requiredMaterialName) {
    const names = materials.map((m) => `'${m.getName()}'`);
    if (names.length !== 1 || materials[0].getName() !== kindConfig.requiredMaterialName) {
      contract(
        "material-contract",
        `expected exactly one material '${kindConfig.requiredMaterialName}', found [${names.join(", ") || "none"}]`,
      );
    }
    const bare = doc.getRoot().listMeshes().filter((m) => m.listPrimitives().some((p) => !p.getMaterial()));
    if (bare.length) {
      contract("material-contract", `mesh(es) ${bare.map((m) => `'${m.getName()}'`).join(", ")} have a primitive with no material`);
    }
  }
  if (kindConfig.requiredEmpties) {
    const nodes = doc.getRoot().listNodes();
    const missing = kindConfig.requiredEmpties.filter((name) => !nodes.some((n) => n.getName() === name));
    if (missing.length) contract("empties", `missing required empt${missing.length > 1 ? "ies" : "y"} ${missing.join(", ")}`);
    const meshed = [...kindConfig.requiredEmpties, ...(kindConfig.optionalEmpties ?? [])].filter((name) =>
      nodes.some((n) => n.getName() === name && n.getMesh()),
    );
    if (meshed.length) contract("empties", `${meshed.join(", ")} must be empties (carry a mesh)`);
  }

  // 5b. Rigid-skeleton crush: an oversized rig whose clips carry a mismatched
  // skeleton's bone translations collapses on playback. Intake normalizes this
  // automatically, so it is a warning (auditable), not a hard fail.
  const crushBones = detectCrushingTranslations(doc);
  if (crushBones.length > 0) {
    warnings.push(
      `animation: crushing translation tracks on ${crushBones.length} bones ` +
        `(worst ${crushBones[0].bone} drift ${crushBones[0].drift.toFixed(2)}); ` +
        `intake will pin them to rest`,
    );
  }

  // 6. Triangle budget.
  const triangles = countTriangles(doc);
  if (triangles > kindConfig.maxTriangles) {
    report("triangles", `${triangles} > ${kindConfig.maxTriangles} budget`);
  }

  // 6b. Byte budget (kinds that declare one).
  if (kindConfig.maxBytes != null && bytes.length > kindConfig.maxBytes) {
    report("bytes", `${bytes.length} > ${kindConfig.maxBytes} budget`);
  }

  // 7. Texture budget. "Unreadable" (no decodable image data) is always a
  // warning -- never a silent pass, never a hard fail regardless of tier.
  const texStatus = textureBudgetStatus(doc, kindConfig.maxTextureSize);
  if (texStatus.status === "unreadable") {
    warnings.push("textures: no embedded image data readable");
  } else if (texStatus.status === "oversize") {
    report(
      "textures",
      `${texStatus.size}px > ${kindConfig.maxTextureSize}px budget`,
    );
  }

  const textureCount = doc.getRoot().listTextures().length;
  if (kindConfig.maxTextures != null && textureCount > kindConfig.maxTextures) {
    report("textures", `${textureCount} textures > ${kindConfig.maxTextures} budget`);
  }

  // 8. Filename convention.
  const basename = path.basename(glbPath);
  if (!NAME_PATTERN.test(basename)) {
    report("naming", `'${basename}' does not match ${NAME_PATTERN}`);
  }

  // 9. License ledger -- only enforced here when a ledger path is given.
  // Pull-only entries live at studio-cache/<sha256>.glb, so callers may pass
  // licenseKey (e.g. the manifest key) rather than matching the 64-hex hash.
  if (licenseLedger) {
    const assetKey = licenseKey ?? basename.replace(/\.glb$/i, "");
    if (!licenseLedgerHasEntry(licenseLedger, assetKey)) {
      report("license", `'${assetKey}' not found in ${licenseLedger}`);
    }
  }

  // 10. Provenance stamp -- warn-only, never a failure, regardless of tier.
  if (!readStamp(doc)) {
    warnings.push("provenance: no atlas-forge stamp found");
  }

  return { failures, warnings };
}

/** Maps a manifest `scene` field to an absolute file path. */
function resolveScenePath(scene, repoRoot) {
  if (scene.startsWith("res://")) {
    return path.join(repoRoot, "game-client", scene.slice("res://".length));
  }
  return path.isAbsolute(scene) ? scene : path.join(repoRoot, scene);
}

/**
 * A slot entry's `baseSkeleton` as a file path: a manifest key resolves to
 * that entry's scene; anything else is a res://, repo-relative or absolute path.
 * @returns {string|undefined}
 */
export function resolveBaseSkeleton(baseSkeleton, entries, repoRoot) {
  if (!baseSkeleton) return undefined;
  const scene = Object.hasOwn(entries ?? {}, baseSkeleton)
    ? entries[baseSkeleton]?.scene
    : baseSkeleton;
  // A key whose entry has no scene yields a path that cannot exist: "not found", not a crash.
  if (typeof scene !== "string" || scene === "") return `${baseSkeleton} (manifest entry has no scene)`;
  return resolveScenePath(scene, repoRoot);
}

/**
 * Validates every entry in a game-client asset manifest. Per entry: unknown
 * `kind` (not in forge.config.json) is skipped with a warning; a missing
 * file is skipped silently (that drift is drift-gate's job, not the
 * validator's). The license-ledger rule is always applied here (unlike
 * validateGlb, where it's opt-in).
 * @param {string} manifestPath
 * @param {{configDir?: string}} opts
 * @returns {Promise<{failures: string[], warnings: string[]}>}
 */
export async function validateManifest(manifestPath, opts = {}) {
  const { configDir } = opts;
  const config = loadConfig(configDir);
  const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  const licenseLedger = path.join(config.repoRoot, "art-source/LICENSES.md");

  const failures = [];
  const warnings = [];

  for (const [key, entry] of Object.entries(manifest.entries ?? {})) {
    if (!Object.hasOwn(config.kinds, entry.kind)) {
      warnings.push(
        `manifest: entry '${key}' has unknown kind '${entry.kind}', skipping`,
      );
      continue;
    }

    const scenePath = resolveScenePath(entry.scene, config.repoRoot);
    if (!existsSync(scenePath)) {
      // Missing file is drift-gate's job to catch, not the validator's.
      continue;
    }

    const result = await validateGlb(scenePath, {
      kind: entry.kind,
      tier: entry.tier ?? "bespoke",
      anims: entry.anims ?? null,
      rigMode: entry.rigMode ?? config.kinds[entry.kind]?.rigMode ?? null,
      configDir: config.configDir,
      licenseLedger,
      licenseKey: entry.pull ? key : undefined,
      baseGlb: resolveBaseSkeleton(entry.baseSkeleton, manifest.entries, config.repoRoot),
      hairGlbs: config.kinds[entry.kind].cappedScalp ? hairPartScenes(manifest.entries, config.repoRoot) : undefined,
    });
    for (const failure of result.failures) failures.push(`${key}: ${failure}`);
    for (const warning of result.warnings) warnings.push(`${key}: ${warning}`);
  }

  return { failures, warnings };
}

function parseArgs(argv) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg.startsWith("--")) {
      const key = arg.slice(2);
      const value = argv[i + 1];
      if (value === undefined || value.startsWith("--")) {
        throw new Error(`missing value for --${key}`);
      }
      flags[key] = value;
      i++;
    } else {
      positional.push(arg);
    }
  }
  return { positional, flags };
}

function printUsageAndExit() {
  console.error(
    "usage: node validate.mjs <glb> --kind <kind> [--tier seed|bespoke] [--rig-mode h1-vrm|humanoid] [--anims '<json>'] [--license-ledger <path>] [--base-glb <glb|json>] [--hair-glb <glb>[,<glb>...]] [--config-dir <path>]\n" +
      "       node validate.mjs --manifest <path> [--config-dir <path>]",
  );
  process.exit(1);
}

async function main() {
  const { positional, flags } = parseArgs(process.argv.slice(2));
  const configDir = flags["config-dir"]
    ? path.resolve(flags["config-dir"])
    : undefined;

  let result;
  if (flags.manifest) {
    result = await validateManifest(path.resolve(flags.manifest), {
      configDir,
    });
  } else {
    const [glbPath] = positional;
    if (!glbPath || !flags.kind) printUsageAndExit();
    result = await validateGlb(path.resolve(glbPath), {
      kind: flags.kind,
      tier: flags.tier ?? "bespoke",
      rigMode: flags["rig-mode"] ?? null,
      anims: flags.anims ? JSON.parse(flags.anims) : null,
      configDir,
      licenseLedger: flags["license-ledger"]
        ? path.resolve(flags["license-ledger"])
        : undefined,
      baseGlb: flags["base-glb"] ? path.resolve(flags["base-glb"]) : undefined,
      hairGlbs: flags["hair-glb"] ? flags["hair-glb"].split(",").map((p) => path.resolve(p)) : undefined,
    });
  }

  for (const failure of result.failures) console.log(`FAIL ${failure}`);
  for (const warning of result.warnings) console.log(`WARN ${warning}`);

  process.exit(result.failures.length > 0 ? 1 : 0);
}

// Only run the CLI when this file is executed directly -- not when
// validateGlb/validateManifest are imported as a module by tests.
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  main().catch((err) => {
    console.error(`validate.mjs: ERROR: ${err.message}`);
    process.exit(1);
  });
}
