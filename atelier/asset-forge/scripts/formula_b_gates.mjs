// F-393 Formula B gates (<1 s): neck clearance, mesh integrity, budgets, bone grammar, rest parity over the
// studio-cache GLBs a recipe names. Pure checks are exported for node:test (CI has no private studio-cache).
//   node atelier/asset-forge/scripts/formula_b_gates.mjs [--recipe <json>] [--cache <dir>]
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SEC_MODULAR_RE =
  /^sec_(hair|hem|cloth|cape|sleeve|bag|beard|tail|ear|acc)_(l|r|c)(f|b)?([0-9])_([1-3])$/;

/** Open boundary loops after welding split (UV-seam) vertices: [{edges, minY, maxY}]. */
export function boundaryLoops(positions, indices, eps = 1e-5) {
  const key = (i) =>
    `${Math.round(positions[3 * i] / eps)},${Math.round(positions[3 * i + 1] / eps)},${Math.round(positions[3 * i + 2] / eps)}`;
  const weld = new Map();
  const id = new Int32Array(positions.length / 3);
  for (let i = 0; i < id.length; i++) {
    const k = key(i);
    if (!weld.has(k)) weld.set(k, i);
    id[i] = weld.get(k);
  }
  const uses = new Map();
  for (let t = 0; t < indices.length; t += 3) {
    for (let e = 0; e < 3; e++) {
      const a = id[indices[t + e]];
      const b = id[indices[t + ((e + 1) % 3)]];
      if (a === b) continue;
      const k = a < b ? `${a}_${b}` : `${b}_${a}`;
      uses.set(k, (uses.get(k) ?? 0) + 1);
    }
  }
  const adj = new Map();
  for (const [k, n] of uses) {
    if (n !== 1) continue;
    const [a, b] = k.split("_").map(Number);
    for (const [p, q] of [
      [a, b],
      [b, a],
    ]) {
      if (!adj.has(p)) adj.set(p, []);
      adj.get(p).push(q);
    }
  }
  const seen = new Set();
  const loops = [];
  for (const start of adj.keys()) {
    if (seen.has(start)) continue;
    let edges = 0;
    let minY = Infinity;
    let maxY = -Infinity;
    const stack = [start];
    seen.add(start);
    while (stack.length) {
      const v = stack.pop();
      const y = positions[3 * v + 1];
      minY = Math.min(minY, y);
      maxY = Math.max(maxY, y);
      for (const w of adj.get(v)) {
        edges++;
        if (!seen.has(w)) {
          seen.add(w);
          stack.push(w);
        }
      }
    }
    loops.push({ edges: edges / 2, minY, maxY });
  }
  return loops;
}

/** Highest outfit vertex in the neck column (glTF Y-up: horizontal = x, z). */
export function collarTop(positions, neck, radius) {
  let top = -Infinity;
  for (let i = 0; i < positions.length; i += 3) {
    const dx = positions[i] - neck[0];
    const dz = positions[i + 2] - neck[2];
    if (dx * dx + dz * dz < radius * radius)
      top = Math.max(top, positions[i + 1]);
  }
  return top;
}

/** HairBack vertices in front of (+Z) the bangs surface of their (x, y) cell. */
export function pokeCount(cap, bangs, cell = 0.005) {
  const front = new Map();
  const k = (p, i) =>
    `${Math.floor(p[i] / cell)},${Math.floor(p[i + 1] / cell)}`;
  for (let i = 0; i < bangs.length; i += 3) {
    const c = k(bangs, i);
    front.set(c, Math.max(front.get(c) ?? -Infinity, bangs[i + 2]));
  }
  let n = 0;
  for (let i = 0; i < cap.length; i += 3) {
    const f = front.get(k(cap, i));
    if (f !== undefined && cap[i + 2] >= f) n++;
  }
  return n;
}

/** Bangs must exist; a stripped HairBack (0 verts) passes only with real bangs to hide behind. */
export function hairGate(cap, bangs) {
  if (bangs.length === 0)
    return { ok: false, detail: "no HAIR_01 bangs found" };
  const n = pokeCount(cap, bangs);
  return {
    ok: n === 0,
    detail: `HairBack verts ${cap.length / 3}${cap.length ? "" : " (stripped)"}, poke ${n}, bangs verts ${bangs.length / 3}`,
  };
}

/** Triangles (9 floats each) of indexed meshes with a vertex in the y range [lo, hi]. */
export function triSoup(meshes, lo, hi) {
  const out = [];
  for (const { pos, idx } of meshes)
    for (let t = 0; t < idx.length; t += 3) {
      const v = [0, 1, 2].map((k) => 3 * idx[t + k]);
      if (v.every((i) => pos[i + 1] < lo) || v.every((i) => pos[i + 1] > hi))
        continue;
      for (const i of v) out.push(pos[i], pos[i + 1], pos[i + 2]);
    }
  return Float32Array.from(out);
}

/** Outermost hit (m) of a horizontal ray from the neck axis at height y, angle a, within maxR; -1 on a miss. */
export function radialHit(tris, axis, y, a, maxR = 0.12) {
  const [dx, dz] = [Math.cos(a), Math.sin(a)];
  let best = -1;
  for (let i = 0; i < tris.length; i += 9) {
    const e1 = [
      tris[i + 3] - tris[i],
      tris[i + 4] - tris[i + 1],
      tris[i + 5] - tris[i + 2],
    ];
    const e2 = [
      tris[i + 6] - tris[i],
      tris[i + 7] - tris[i + 1],
      tris[i + 8] - tris[i + 2],
    ];
    const p = [-e2[1] * dz, dz * e2[0] - dx * e2[2], dx * e2[1]];
    const det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2];
    if (Math.abs(det) < 1e-12) continue;
    const s = [axis[0] - tris[i], y - tris[i + 1], axis[1] - tris[i + 2]];
    const u = (s[0] * p[0] + s[1] * p[1] + s[2] * p[2]) / det;
    if (u < 0 || u > 1) continue;
    const q = [
      s[1] * e1[2] - s[2] * e1[1],
      s[2] * e1[0] - s[0] * e1[2],
      s[0] * e1[1] - s[1] * e1[0],
    ];
    const v = (dx * q[0] + dz * q[2]) / det;
    if (v < 0 || u + v > 1) continue;
    const t = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / det;
    if (t > 0 && t <= maxR) best = Math.max(best, t);
  }
  return best;
}

/**
 * Face-neck / outfit seam (glTF Y-up, front +Z). rimY: lowest FaceMesh vertex in the neck column. stepMm: max
 * |face - outfit| radius just above the rim over 72 angles (a miss on either side is Infinity: a hole or a gap).
 * pokeMm: max outfit vertex radius past the face neck between the rim and the collar top. visibleNeckM: chin
 * underside (first height where the front face radius jumps 1.5 cm past the neck) minus the collar top.
 */
export function neckSeam(face, outfit, axis, collarTopY, column = 0.09) {
  let rimY = Infinity;
  for (const { pos } of face)
    for (let i = 0; i < pos.length; i += 3)
      if (Math.hypot(pos[i] - axis[0], pos[i + 2] - axis[1]) < column)
        rimY = Math.min(rimY, pos[i + 1]);
  const ft = triSoup(face, rimY - 0.01, rimY + 0.12);
  const ot = triSoup(outfit, rimY - 0.01, collarTopY + 0.01);
  const y0 = rimY + 0.002;
  let stepMm = 0;
  for (let k = 0; k < 72; k++) {
    const a = (k * Math.PI) / 36;
    const [rf, ro] = [
      radialHit(ft, axis, y0, a),
      radialHit(ot, axis, y0, a, column),
    ];
    stepMm = Math.max(
      stepMm,
      rf < 0 || ro < 0 ? Infinity : 1000 * Math.abs(rf - ro),
    );
  }
  let pokeMm = -Infinity;
  for (const { pos } of outfit)
    for (let i = 0; i < pos.length; i += 3) {
      const [x, y, z] = [pos[i] - axis[0], pos[i + 1], pos[i + 2] - axis[1]];
      const r = Math.hypot(x, z);
      if (y <= y0 || y > collarTopY || r > column || r < 1e-6) continue;
      const rf = radialHit(ft, axis, y, Math.atan2(z, x));
      pokeMm = Math.max(pokeMm, rf < 0 ? Infinity : 1000 * (r - rf));
    }
  const front = Math.PI / 2;
  const neckR = radialHit(ft, axis, rimY + 0.01, front);
  let jawY = NaN;
  for (let y = rimY + 0.01; y < rimY + 0.12; y += 0.001)
    if (radialHit(ft, axis, y, front) > neckR + 0.015) {
      jawY = y;
      break;
    }
  return { rimY, stepMm, pokeMm, jawY, visibleNeckM: jawY - collarTopY };
}

/**
 * F-397 neck-wall normals: outfit vertices within `band` of the face rim height and `maxR` of the neck axis whose
 * normal points into the neck (n . radial_out < -tol). An inverted wall shades as a dark collar ring. Vertices within
 * `minR` of the axis are the neck cap inside the face neck, where radial has no direction.
 */
export function neckNormals(
  prims,
  axis,
  rimY,
  band = 0.025,
  maxR = 0.065,
  tol = 0.1,
  minR = 0.02,
) {
  let wall = 0;
  let inward = 0;
  let worst = 1;
  for (const { pos, nrm } of prims) {
    if (!nrm) return { wall, inward: Infinity, worst: NaN };
    for (let i = 0; i < pos.length; i += 3) {
      const [dx, dz] = [pos[i] - axis[0], pos[i + 2] - axis[1]];
      const r = Math.hypot(dx, dz);
      if (Math.abs(pos[i + 1] - rimY) > band || r >= maxR || r < minR) continue;
      wall++;
      const d = (nrm[i] * dx + nrm[i + 2] * dz) / r;
      worst = Math.min(worst, d);
      if (d < -tol) inward++;
    }
  }
  return { wall, inward, worst };
}

const triEdge = (pos, a, b, c) =>
  Math.max(
    ...[
      [a, b],
      [b, c],
      [c, a],
    ].map(([u, v]) =>
      Math.hypot(
        pos[u] - pos[v],
        pos[u + 1] - pos[v + 1],
        pos[u + 2] - pos[v + 2],
      ),
    ),
  );

/**
 * F-398 neck vertex budget: glTF vertices within `band` of the face rim height and `maxR` of the neck axis, over all
 * vertices. hug_neck over-refinement and sharp-edge glTF splits both inflate it (F-397: 21-38%), starving the body.
 */
export function neckVertRatio(prims, axis, rimY, band = 0.03, maxR = 0.07) {
  let [inBand, total] = [0, 0];
  for (const { pos } of prims)
    for (let i = 0; i < pos.length; i += 3) {
      total++;
      if (
        Math.abs(pos[i + 1] - rimY) <= band &&
        Math.hypot(pos[i] - axis[0], pos[i + 2] - axis[1]) < maxR
      )
        inBand++;
    }
  return { inBand, total, ratio: total ? inBand / total : NaN };
}

/** F-398 body sliver guard: triangles with an edge over `maxEdge`, the longest edge and its centre height. */
export function bodyEdges(prims, maxEdge = 0.08) {
  let [long, edgeMax, atY, tris] = [0, 0, NaN, 0];
  for (const { pos, idx } of prims)
    for (let t = 0; t < idx.length; t += 3) {
      const [a, b, c] = [idx[t] * 3, idx[t + 1] * 3, idx[t + 2] * 3];
      const e = triEdge(pos, a, b, c);
      tris++;
      if (e > maxEdge) long++;
      if (e > edgeMax)
        [edgeMax, atY] = [e, (pos[a + 1] + pos[b + 1] + pos[c + 1]) / 3];
    }
  return { long, edgeMax, atY, tris };
}

/** F-397 inner-chest box (glTF Y-up): |x| < CHEST.x, y in CHEST.y. */
export const CHEST = { x: 0.06, y: [0.88, 1.06] };
const inChest = (x, y) =>
  Math.abs(x) < CHEST.x && y >= CHEST.y[0] && y <= CHEST.y[1];

/**
 * F-397 inner-chest geometry and skinning. long: triangles centred in the chest box with an edge over `maxEdge`
 * (a QuadriFlow hole-fill chord folds the bust inward); bleed: chest vertices carrying more than `maxArm` of
 * LeftArm/RightArm (bone heat across the chest stretches the bust when the arm lifts in Attack).
 */
export function chestGuards(prims, joints, maxEdge = 0.065, maxArm = 0.1) {
  const arms = new Set(
    ["LeftArm", "RightArm"].map((n) => joints.indexOf(n)).filter((i) => i >= 0),
  );
  let [long, edgeMax, bleed, armMax, verts] = [0, 0, 0, 0, 0];
  for (const { pos, idx, jnt, wgt } of prims) {
    for (let t = 0; t < idx.length; t += 3) {
      const [a, b, c] = [idx[t] * 3, idx[t + 1] * 3, idx[t + 2] * 3];
      if (
        !inChest(
          (pos[a] + pos[b] + pos[c]) / 3,
          (pos[a + 1] + pos[b + 1] + pos[c + 1]) / 3,
        )
      )
        continue;
      const e = triEdge(pos, a, b, c);
      edgeMax = Math.max(edgeMax, e);
      if (e > maxEdge) long++;
    }
    for (let v = 0; v < pos.length / 3; v++) {
      if (!inChest(pos[3 * v], pos[3 * v + 1])) continue;
      verts++;
      if (!jnt || !wgt) {
        bleed = Infinity;
        continue;
      }
      let w = 0;
      for (let k = 0; k < 4; k++)
        if (arms.has(jnt[4 * v + k])) w += wgt[4 * v + k];
      armMax = Math.max(armMax, w);
      if (w > maxArm) bleed++;
    }
  }
  return { long, edgeMax, bleed, armMax, verts };
}

/** Joint world-matrix parity (column-major 4x4): max position mm and rotation degrees over shared joints. */
export function restParity(part, base) {
  let mm = 0;
  let deg = 0;
  const shared = Object.keys(part).filter((n) => n in base);
  for (const n of shared) {
    const [a, b] = [part[n], base[n]];
    mm = Math.max(
      mm,
      1000 * Math.hypot(a[12] - b[12], a[13] - b[13], a[14] - b[14]),
    );
    let tr = 0;
    for (const c of [0, 4, 8]) {
      const la = Math.hypot(a[c], a[c + 1], a[c + 2]);
      const lb = Math.hypot(b[c], b[c + 1], b[c + 2]);
      for (let r = 0; r < 3; r++) tr += (a[c + r] / la) * (b[c + r] / lb);
    }
    deg = Math.max(
      deg,
      (Math.acos(Math.max(-1, Math.min(1, (tr - 1) / 2))) * 180) / Math.PI,
    );
  }
  return { mm, deg, shared: shared.length };
}

/**
 * model: { base: {neckY, headY, kneeY, hipsY, faceTris, tris, bytes, joints},
 *          parts: {name: {role, tris, bytes, texPx, joints, parents, collarTop?, loops?, poke?}},
 *          looks: {name: [part names]} }
 * @returns {{gate: string, pass: boolean, detail: string}[]}
 */
export function evaluate(model, budgets, coreJoints) {
  const out = [];
  const gate = (name, pass, detail) =>
    out.push({ gate: name, pass: Boolean(pass), detail });
  const { base, parts, looks } = model;
  const neckLimit =
    base.neckY + budgets.neckClearanceFrac * (base.headY - base.neckY);
  gate(
    "base-budget",
    base.tris <= budgets.baseTris && base.faceTris <= budgets.faceTris,
    `tris ${base.tris}/${budgets.baseTris}, FaceMesh ${base.faceTris}/${budgets.faceTris}`,
  );
  for (const [name, p] of Object.entries(parts)) {
    const sec = p.joints.filter((j) => j.startsWith("sec_"));
    const badSec = sec.filter(
      (j) => !SEC_MODULAR_RE.test(j) || j.startsWith("sec_coat_"),
    );
    gate(
      `${name}:bones`,
      badSec.length === 0,
      `sec ${sec.length} [${badSec.join(",") || "grammar ok"}]`,
    );
    const parity = restParity(
      Object.fromEntries(
        Object.entries(p.matrices).filter(([j]) => coreJoints.includes(j)),
      ),
      base.matrices,
    );
    gate(
      `${name}:rest-parity`,
      parity.shared > 0 &&
        parity.mm <= budgets.restPosMm &&
        parity.deg <= budgets.restRotDeg,
      `${parity.mm.toFixed(4)} mm / ${parity.deg.toFixed(4)} deg over ${parity.shared} joints`,
    );
    if (p.role === "outfit") {
      const core = coreJoints.filter((j) => p.joints.includes(j));
      const cap = p.withCapelet
        ? budgets.outfitTris
        : budgets.outfitTrisNoCapelet;
      gate(
        `${name}:budget`,
        p.tris <= cap &&
          p.bytes <= budgets.outfitBytes &&
          p.texPx <= budgets.texturePx &&
          sec.length <= budgets.partSecBones &&
          core.length === coreJoints.length,
        `tris ${p.tris}/${cap}, bytes ${p.bytes}/${budgets.outfitBytes}, tex ${p.texPx}px, sec ${sec.length}/${budgets.partSecBones}, core ${core.length}/${coreJoints.length}`,
      );
      gate(
        `${name}:neck`,
        Number.isFinite(p.collarTop) && p.collarTop < neckLimit,
        `collar top ${p.collarTop.toFixed(4)} < ${neckLimit.toFixed(4)} (neck ${base.neckY.toFixed(4)}, Head ${base.headY.toFixed(4)})`,
      );
      const sm = p.seam ?? { stepMm: NaN, pokeMm: NaN, visibleNeckM: NaN };
      gate(
        `${name}:neck-seam`,
        sm.stepMm <= budgets.neckSeamStepMm && sm.pokeMm <= budgets.neckPokeMm,
        `rim step ${sm.stepMm?.toFixed(2)}/${budgets.neckSeamStepMm} mm, poke ${sm.pokeMm?.toFixed(2)}/${budgets.neckPokeMm} mm (rim y ${sm.rimY?.toFixed(4)}), visible neck ${sm.visibleNeckM?.toFixed(4)} m`,
      );
      const nn = p.neckNormals ?? { wall: 0, inward: NaN, worst: NaN };
      gate(
        `${name}:neck-normals`,
        nn.wall > 0 && nn.inward === 0,
        `inward neck-wall verts ${nn.inward}/${nn.wall} (worst radial dot ${nn.worst?.toFixed(3)})`,
      );
      const cg = p.chest ?? {
        long: NaN,
        edgeMax: NaN,
        bleed: NaN,
        armMax: NaN,
        verts: 0,
      };
      gate(
        `${name}:chest-edge`,
        cg.verts > 0 && cg.long === 0,
        `inner-chest tris over ${budgets.chestMaxEdgeM} m: ${cg.long} (max edge ${cg.edgeMax?.toFixed(4)} m)`,
      );
      gate(
        `${name}:chest-arm-weight`,
        cg.verts > 0 && cg.bleed === 0,
        `inner-chest verts with arm weight > ${budgets.chestArmWeightMax}: ${cg.bleed}/${cg.verts} (max ${cg.armMax?.toFixed(3)})`,
      );
      const nv = p.neckVerts ?? { inBand: NaN, total: 0, ratio: NaN };
      gate(
        `${name}:neck-vert-ratio`,
        nv.total > 0 && nv.ratio <= budgets.neckVertRatioMax,
        `neck-band verts ${nv.inBand}/${nv.total} = ${(100 * nv.ratio).toFixed(1)}% (max ${100 * budgets.neckVertRatioMax}%)`,
      );
      const be = p.body ?? { long: NaN, edgeMax: NaN, atY: NaN, tris: 0 };
      gate(
        `${name}:body-max-edge`,
        be.tris > 0 && be.edgeMax <= budgets.bodyMaxEdgeM,
        `tris over ${budgets.bodyMaxEdgeM} m: ${be.long}/${be.tris} (max edge ${be.edgeMax?.toFixed(4)} m at y ${be.atY?.toFixed(3)})`,
      );
      const boots = p.loops.filter((l) => l.minY < base.kneeY).length;
      const bodice = p.loops.filter(
        (l) => l.minY >= base.kneeY && l.maxY < base.neckY - 0.03,
      ).length;
      gate(
        `${name}:integrity`,
        p.loops.length === 0, // F-398: the outfit is closed (neck cut capped), so a neck loop is a tear too
        `open loops boots ${boots}, bodice ${bodice}, other ${p.loops.length - boots - bodice}`,
      );
    } else if (p.role === "hair") {
      gate(
        `${name}:budget`,
        p.tris <= budgets.hairTris &&
          p.bytes <= budgets.hairBytes &&
          p.texPx <= budgets.texturePx &&
          sec.length <= budgets.partSecBones,
        `tris ${p.tris}/${budgets.hairTris}, bytes ${p.bytes}/${budgets.hairBytes}, tex ${p.texPx}px, sec ${sec.length}`,
      );
      gate(`${name}:hairback-poke`, p.poke.ok, p.poke.detail);
    } else if (p.role === "capelet") {
      gate(
        `${name}:budget`,
        p.tris <= budgets.capeletTris &&
          p.bytes <= budgets.capeletBytes &&
          sec.length <= budgets.capeletSecBones &&
          sec.every((j) => j.startsWith("sec_cape_")),
        `tris ${p.tris}/${budgets.capeletTris}, bytes ${p.bytes}/${budgets.capeletBytes}, sec ${sec.length}/${budgets.capeletSecBones}`,
      );
    }
  }
  for (const [look, names] of Object.entries(looks)) {
    const tris = base.faceTris + names.reduce((s, n) => s + parts[n].tris, 0);
    const links = names.reduce(
      (s, n) => s + parts[n].joints.filter((j) => j.startsWith("sec_")).length,
      0,
    );
    const [lo, hi] = budgets.springLinks;
    gate(
      `look:${look}`,
      tris <= budgets.combinedTris &&
        links <= budgets.springLinksCap &&
        links >= lo &&
        links <= hi,
      `active tris ${tris}/${budgets.combinedTris} (Face ${base.faceTris} + ${names.join(" + ")}), spring links ${links} (${lo}-${hi}, cap ${budgets.springLinksCap})`,
    );
  }
  return out;
}

async function readGlb(path) {
  const { NodeIO } = await import("@gltf-transform/core");
  const doc = await new NodeIO().read(path);
  const root = doc.getRoot();
  const prims = [];
  for (const node of root.listNodes()) {
    const mesh = node.getMesh();
    if (!mesh) continue;
    const m = node.getSkin() ? null : node.getWorldMatrix();
    for (const p of mesh.listPrimitives()) {
      let pos = Float32Array.from(p.getAttribute("POSITION").getArray());
      if (m) {
        const q = new Float32Array(pos.length);
        for (let i = 0; i < pos.length; i += 3) {
          for (let r = 0; r < 3; r++) {
            q[i + r] =
              m[r] * pos[i] +
              m[4 + r] * pos[i + 1] +
              m[8 + r] * pos[i + 2] +
              m[12 + r];
          }
        }
        pos = q;
      }
      const attr = (n) => {
        const a = p.getAttribute(n);
        if (!a) return null;
        const arr = a.getArray();
        if (!a.getNormalized()) return arr;
        const scale = arr instanceof Uint8Array ? 255 : 65535;
        return Float32Array.from(arr, (x) => x / scale);
      };
      prims.push({
        mesh: mesh.getName(),
        material: p.getMaterial()?.getName() ?? "",
        pos,
        idx: p.getIndices().getArray(),
        nrm: attr("NORMAL"),
        jnt: p.getAttribute("JOINTS_0")?.getArray() ?? null,
        wgt: attr("WEIGHTS_0"),
      });
    }
  }
  const skin = root.listSkins()[0];
  const joints = skin ? skin.listJoints() : [];
  const parents = Object.fromEntries(
    joints.map((j) => [j.getName(), j.getParentNode()?.getName() ?? null]),
  );
  return {
    bytes: readFileSync(path).length,
    prims,
    tris: prims.reduce((s, p) => s + p.idx.length / 3, 0),
    texPx: Math.max(
      0,
      ...root
        .listTextures()
        .map((t) => Math.max(...(t.getSize() ?? [Infinity, Infinity]))),
    ),
    joints: joints.map((j) => j.getName()),
    parents,
    matrices: Object.fromEntries(
      joints.map((j) => [j.getName(), j.getWorldMatrix()]),
    ),
  };
}

const concat = (arrs) => {
  const out = new Float32Array(arrs.reduce((s, a) => s + a.length, 0));
  let o = 0;
  for (const a of arrs) {
    out.set(a, o);
    o += a.length;
  }
  return out;
};

export async function runGates(recipePath, cacheDir) {
  if (!existsSync(recipePath))
    return [{ gate: "files", pass: false, detail: `missing ${recipePath}` }];
  const recipe = JSON.parse(readFileSync(recipePath, "utf8"));
  const wanted = [
    recipe.baseGlb,
    ...Object.keys(recipe.hair).map((n) => `${n}.glb`),
    ...Object.entries(recipe.outfits).flatMap(([n, o]) => [
      `${n}.glb`,
      ...(o.capelet ? [`${o.capelet}.glb`] : []),
    ]),
  ];
  const missing = wanted.filter((f) => !existsSync(join(cacheDir, f)));
  if (missing.length)
    return missing.map((f) => ({
      gate: "files",
      pass: false,
      detail: `missing ${join(cacheDir, f)}`,
    }));
  const master = JSON.parse(
    readFileSync(
      join(HERE, "..", "rig-reference", "meshy-humanoid.bones.json"),
      "utf8",
    ),
  );
  const b = await readGlb(join(cacheDir, recipe.baseGlb));
  const y = (n) => b.matrices[n][13];
  const base = {
    ...b,
    neckY: y("neck"),
    headY: y("Head"),
    kneeY: Math.max(y("LeftLeg"), y("RightLeg")),
    faceTris: b.prims
      .filter((p) => p.mesh === "FaceMesh")
      .reduce((s, p) => s + p.idx.length / 3, 0),
  };
  const neck = [b.matrices.neck[12], b.matrices.neck[13], b.matrices.neck[14]];
  const parts = {};
  const looks = {};
  const [hairName, hair] = Object.entries(recipe.hair)[0];
  for (const [name, h] of Object.entries(recipe.hair)) {
    const g = await readGlb(join(cacheDir, `${name}.glb`));
    const cap = concat(
      g.prims
        .filter((p) => h.stripMaterials.some((m) => p.material.includes(m)))
        .map((p) => p.pos),
    );
    const bangs = concat(
      g.prims.filter((p) => p.material.includes("HAIR_01")).map((p) => p.pos),
    );
    parts[name] = { ...g, role: "hair", poke: hairGate(cap, bangs) };
  }
  for (const [name, o] of Object.entries(recipe.outfits)) {
    const g = await readGlb(join(cacheDir, `${name}.glb`));
    const pos = concat(g.prims.map((p) => p.pos));
    const loops = g.prims.flatMap((p) => boundaryLoops(p.pos, p.idx));
    const seam = neckSeam(
      b.prims.filter((p) => p.mesh === "FaceMesh"),
      g.prims,
      [neck[0], neck[2]],
      collarTop(pos, neck, 0.07),
    );
    parts[name] = {
      ...g,
      role: "outfit",
      withCapelet: Boolean(o.capelet),
      collarTop: collarTop(pos, neck, 0.07),
      loops,
      seam,
      neckNormals: neckNormals(g.prims, [neck[0], neck[2]], seam.rimY),
      neckVerts: neckVertRatio(g.prims, [neck[0], neck[2]], seam.rimY),
      body: bodyEdges(g.prims, recipe.budgets.bodyMaxEdgeM),
      chest: chestGuards(
        g.prims,
        g.joints,
        recipe.budgets.chestMaxEdgeM,
        recipe.budgets.chestArmWeightMax,
      ),
    };
    looks[name] = [hairName, name];
    if (o.capelet) {
      parts[o.capelet] = {
        ...(await readGlb(join(cacheDir, `${o.capelet}.glb`))),
        role: "capelet",
      };
      looks[name].push(o.capelet);
    }
  }
  return evaluate({ base, parts, looks }, recipe.budgets, master.joints);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const arg = (flag, dflt) => {
    const i = process.argv.indexOf(flag);
    return i > 0 ? process.argv[i + 1] : dflt;
  };
  const t0 = performance.now();
  const results = await runGates(
    arg("--recipe", join(HERE, "..", "recipes", "formula_b_linde.json")),
    arg("--cache", join(HERE, "..", "..", "..", "game-client", "studio-cache")),
  );
  for (const r of results)
    console.log(
      `FORMULA_B_GATE ${r.pass ? "PASS" : "FAIL"} ${r.gate}: ${r.detail}`,
    );
  const failed = results.filter((r) => !r.pass).length;
  console.log(
    `FORMULA_B_GATES ${failed ? "FAIL" : "PASS"} ${results.length - failed}/${results.length} in ${((performance.now() - t0) / 1000).toFixed(2)} s`,
  );
  const reportPath = arg("--report", null);
  if (reportPath) {
    const report = existsSync(reportPath)
      ? JSON.parse(readFileSync(reportPath, "utf8"))
      : {};
    report.gates = {
      pass: !failed,
      results: results.map((r) => ({
        gate: r.gate,
        pass: r.pass,
        detail: r.detail,
      })),
    };
    writeFileSync(reportPath, JSON.stringify(report, null, 1));
  }
  process.exit(failed ? 1 : 0);
}
