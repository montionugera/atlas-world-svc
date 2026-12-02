// F-314: every Game DB path carries hard evidence that this test re-hashes from disk.
// World Map views + every vector route/district/node/transport, every Town Map, every catalog row
// (all kinds, no WHERE filter) and the Map Directory. EVIDENCE_ROOT + EVIDENCE_PAYLOAD re-run the
// same check against another tree (the mutation test below uses that to prove the gate fails loudly).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const ROOT = process.env.EVIDENCE_ROOT || REPO;
const SHA = /^[0-9a-f]{64}$/;
const STATUSES = new Set(['verified', 'authored_unverified', 'missing']);
const VECTOR_LAYERS = ['routes', 'districts', 'nodes', 'transports'];

const DUMP = String.raw`
import json, os, sqlite3, sys
sys.path.insert(0, "scripts")
from atlas_world_web import records, runtime, town_maps
world = records.record("world", "world-history-cradle-of-embers")
towns = town_maps.list_town_maps()
def _parses(p):
    try:
        json.loads(p.read_text(encoding="utf-8"))
        return True
    except (OSError, ValueError):
        return False
served = {t["id"] for t in towns}
def _is_plan(p):
    d = json.loads(p.read_text(encoding="utf-8"))
    return isinstance(d, dict) and any(k in d for k in ("masses", "paving_zones", "building_lots"))
unreadable = [i for i, p in town_maps._discover_town_files(town_maps.ROOT)
              if not _parses(p) or (i not in served and _is_plan(p))]
conn = sqlite3.connect(str(runtime.catalog_db_path()))
rows = conn.execute("SELECT kind, id, source_file FROM records ORDER BY kind, id").fetchall()
indexed = dict(conn.execute("SELECT path, sha256 FROM evidence_files"))
samples = {}
for kind, id_, _src in rows:
    if kind not in samples:
        samples[kind] = records.record(kind, id_)["evidence"]
print(json.dumps({
    "world": world["map"],
    "towns": towns, "unreadableTowns": unreadable,
    "townDetails": {t["id"]: town_maps.load_town_map(t["id"])["evidence"] for t in towns},
    "rows": rows, "indexed": indexed, "samples": samples,
    "index": records.evidence_index(),
}))
`;

function buildPayload() {
  const tmp = mkdtempSync(path.join(os.tmpdir(), 'f314-ev-'));
  const env = { ...process.env, ATLAS_CATALOG_DB: path.join(tmp, 'catalog.sqlite') };
  try {
    const b = spawnSync('python3', ['scripts/build_catalog_db.py'], { cwd: REPO, env, encoding: 'utf8' });
    assert.equal(b.status, 0, `build_catalog_db.py failed:\n${b.stderr}${b.stdout}`);
    const d = spawnSync('python3', ['-'], { cwd: REPO, env, input: DUMP, encoding: 'utf8', maxBuffer: 1 << 28 });
    assert.equal(d.status, 0, `payload dump failed:\n${d.stderr}`);
    return JSON.parse(d.stdout);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}

const hashes = new Map();
function sha256(rel) {
  if (!hashes.has(rel)) {
    const abs = path.join(ROOT, rel);
    hashes.set(rel, existsSync(abs) && statSync(abs).isFile() ? createHash('sha256').update(readFileSync(abs)).digest('hex') : null);
  }
  return hashes.get(rel);
}

const repoPath = (p) => typeof p === 'string' && p !== '' && !p.startsWith('/') && !p.includes('\\')
  && !p.split('/').includes('..') && !p.startsWith('build/');

// Every problem as one line naming the path, so a failure says what to fix.
function checkFile(where, rel, claimed, errs) {
  if (!repoPath(rel)) return errs.push(`${where}: not a repo-relative source path: ${JSON.stringify(rel)}`);
  const live = sha256(rel);
  if (live === null) return errs.push(`${where}: file missing on disk: ${rel}`);
  if (!SHA.test(String(claimed))) return errs.push(`${where}: no 64-hex sha256 for ${rel}`);
  if (claimed !== live) errs.push(`${where}: sha256 mismatch for ${rel} (payload ${String(claimed).slice(0, 12)}, disk ${live.slice(0, 12)})`);
}

function checkEvidence(where, ev, errs, { allowUnverified = false } = {}) {
  if (!ev || typeof ev !== 'object') return errs.push(`${where}: no evidence`);
  if (!STATUSES.has(ev.status)) errs.push(`${where}: unknown status ${ev.status}`);
  if (ev.status === 'missing') errs.push(`${where}: status missing`);
  if (ev.status === 'authored_unverified' && !allowUnverified) errs.push(`${where}: not verified`);
  checkFile(where, ev.canonical_path, ev.sha256, errs);
  for (const a of ev.artifacts || []) checkFile(`${where} artifact ${a.role}`, a.path, a.sha256, errs);
  const gen = String(ev.generator || '').split(' ')[0];
  if (!repoPath(gen) || !existsSync(path.join(REPO, gen))) errs.push(`${where}: generator is not a repo file: ${JSON.stringify(ev.generator)}`);
  const refs = ev.verification_refs || [];
  for (const r of refs) {
    if (!repoPath(r.ref) || !existsSync(path.join(ROOT, r.ref))) errs.push(`${where}: verification ref not on disk: ${JSON.stringify(r.ref)}`);
    if (!['PASS', 'PENDING'].includes(r.verdict)) errs.push(`${where}: verdict ${r.verdict}`);
  }
  if (ev.status === 'verified' && !(refs.length >= 1 && refs.every((r) => r.verdict === 'PASS'))) errs.push(`${where}: verified without a passing check`);
}

function coverage(p) {
  const errs = [];
  const n = { views: 0, vectorItems: 0, towns: 0, townsVerified: 0, records: 0, kinds: 0, directoryNodes: 0 };
  const reg = p.world.evidenceRegistry || {};
  for (const [rel, e] of Object.entries(reg)) checkFile(`evidenceRegistry`, rel, e.sha256, errs);
  for (const realm of p.world.realms) {
    for (const v of realm.views) {
      n.views += 1;
      checkEvidence(`view ${realm.id}/${v.id}`, v.evidence, errs);
      for (const layer of VECTOR_LAYERS) {
        for (const item of (v.vector_map || {})[layer] || []) {
          n.vectorItems += 1;
          const ref = item.evidenceRef;
          const where = `view ${v.id} ${layer} ${item.id}`;
          if (!ref || ref.layer !== layer || ref.recordId !== item.id) { errs.push(`${where}: bad evidenceRef ${JSON.stringify(ref)}`); continue; }
          if (!reg[ref.path]) { errs.push(`${where}: evidenceRef path not in evidenceRegistry: ${ref.path}`); continue; }
          checkFile(where, ref.path, reg[ref.path].sha256, errs);
        }
      }
    }
  }
  for (const t of p.towns) {
    n.towns += 1;
    for (const [label, ev] of [[`town ${t.id} (list)`, t.evidence], [`town ${t.id} (detail)`, p.townDetails[t.id]]]) {
      // only a town with no derivable check (no bake to compare) may stay unverified
      checkEvidence(label, ev, errs, { allowUnverified: !(ev?.verification_refs || []).length });
      const known = new Set([ev?.canonical_path, ...((ev?.artifacts || []).map((a) => a.path))]);
      for (const [layer, rel] of Object.entries(ev?.layers || {})) if (!known.has(rel)) errs.push(`${label}: layer ${layer} points outside its evidence: ${rel}`);
      if (!Object.keys(ev?.layers || {}).length) errs.push(`${label}: no layer evidence`);
    }
    if (t.evidence?.status === 'verified') n.townsVerified += 1;
  }
  for (const id of p.unreadableTowns) errs.push(`town ${id}: plan does not parse or build, so the visualizer silently drops it`);
  const kinds = new Set();
  for (const [kind, id, src] of p.rows) {
    n.records += 1;
    kinds.add(kind);
    const where = `record ${kind}:${id}`;
    const rec = p.index.records[`${kind}:${id}`];
    if (!rec) { errs.push(`${where}: absent from /api/evidence-index`); continue; }
    if (rec.path !== src) errs.push(`${where}: index path ${rec.path} != source_file ${src}`);
    if (rec.status !== 'verified') errs.push(`${where}: status ${rec.status}`);
    checkFile(where, src, p.indexed[src], errs);
  }
  n.kinds = kinds.size;
  if (Object.keys(p.index.records).length !== p.rows.length) errs.push(`evidence-index lists ${Object.keys(p.index.records).length} records, DB has ${p.rows.length}`);
  for (const kind of kinds) checkEvidence(`/api/record sample ${kind}`, p.samples[kind], errs);
  n.directoryNodes = p.rows.filter(([k]) => k === 'node').length;
  checkEvidence('Map Directory benchmark tiles', p.index.mapDirectoryBenchmark, errs, { allowUnverified: true });
  return { errs, n };
}

const payload = process.env.EVIDENCE_PAYLOAD ? JSON.parse(readFileSync(process.env.EVIDENCE_PAYLOAD, 'utf8')) : buildPayload();

test('F-314: every Game DB path carries verified hard evidence (100% coverage)', () => {
  const { errs, n } = coverage(payload);
  console.log(`[F-314 evidence] views ${n.views}, vector items ${n.vectorItems}, towns ${n.towns} (${n.townsVerified} verified), `
    + `records ${n.records} across ${n.kinds} kinds, map-directory nodes ${n.directoryNodes}, problems ${errs.length}`);
  assert.ok(n.views > 0 && n.vectorItems > 0 && n.towns > 0 && n.records > 0, `empty surface: ${JSON.stringify(n)}`);
  const files = [...new Set(errs.map((e) => (e.match(/ for (\S+) \(payload/) || [])[1]).filter(Boolean))];
  assert.deepEqual(errs.slice(0, 25), [], `${errs.length} evidence problem(s); mismatched files: ${files.join(', ')}`);
});

test('F-314: the gate fails loudly when one evidence file is edited or one hash is wrong', { skip: !!process.env.EVIDENCE_ROOT }, () => {
  const tmp = mkdtempSync(path.join(os.tmpdir(), 'f314-mut-'));
  try {
    const victim = payload.samples.bestiary?.canonical_path || payload.rows[0][2];
    const hb = payload.world.realms.flatMap((r) => r.views).find((v) => v.vector_map && v.evidence?.status === 'verified');
    assert.ok(hb, 'no verified vector view to mutate');
    const mapVictim = hb.evidence.canonical_path;
    const files = new Set([...hashes.keys(), ...Object.keys(payload.indexed)]);
    for (const m of JSON.stringify(payload).matchAll(/"ref":"([^"]+)"/g)) files.add(m[1]);
    for (const rel of files) {
      if (!existsSync(path.join(REPO, rel))) continue;
      mkdirSync(path.dirname(path.join(tmp, rel)), { recursive: true });
      linkSync(path.join(REPO, rel), path.join(tmp, rel));
    }
    const pj = path.join(tmp, 'payload.json');
    writeFileSync(pj, JSON.stringify(payload));
    const childEnv = { ...process.env };
    delete childEnv.NODE_TEST_CONTEXT;
    const run = (env) => spawnSync(process.execPath, ['--test', fileURLToPath(import.meta.url)], { env: { ...childEnv, ...env }, encoding: 'utf8' });
    const control = run({ EVIDENCE_ROOT: tmp, EVIDENCE_PAYLOAD: pj });
    assert.equal(control.status, 0, `the unedited temp tree must pass, so the edit is what fails it:\n${control.stdout.slice(-1500)}`);
    for (const rel of [victim, mapVictim]) {
      const body = readFileSync(path.join(REPO, rel), 'utf8');
      rmSync(path.join(tmp, rel));
      writeFileSync(path.join(tmp, rel), body + ' ');
    }
    const edited = run({ EVIDENCE_ROOT: tmp, EVIDENCE_PAYLOAD: pj });
    assert.notEqual(edited.status, 0, 'an edited evidence file must fail the gate');
    for (const rel of [victim, mapVictim]) assert.ok((edited.stdout + edited.stderr).includes(`mismatched files: `) && (edited.stdout + edited.stderr).includes(rel), `the failure must name ${rel}`);

    // the server's own verdicts must also drop on the edited tree, not only this test's re-hash
    const verdict = spawnSync('python3', ['-', tmp, victim, payload.indexed[victim], hb.id], { cwd: REPO, encoding: 'utf8', input: String.raw`
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from atlas_world_web import evidence, records
tmp, victim, indexed, view_id = sys.argv[1:5]
studio = Path(tmp) / "content" / "studio"
atlas = json.loads((studio / "maps" / "world-godscar-atlas.json").read_text())
index = json.loads((studio / "maps" / "index.json").read_text())
view = next(v for r in atlas["realms"] for v in r["views"] if v["id"] == view_id)
entry = next(e for e in index["continents"].values() if e["view_id"] == view_id)
print(json.dumps([evidence.record_block(victim, indexed, "bestiary", Path(tmp))["status"],
                  records._view_evidence(studio, view, entry, index["files"])["status"]]))
` });
    assert.equal(verdict.status, 0, verdict.stderr);
    assert.deepEqual(JSON.parse(verdict.stdout), ['authored_unverified', 'authored_unverified'], 'edited record and map files must not stay verified');

    const bad = structuredClone(payload);
    const first = Object.keys(bad.world.evidenceRegistry)[0];
    bad.world.evidenceRegistry[first].sha256 = '0'.repeat(64);
    writeFileSync(pj, JSON.stringify(bad));
    const wrong = run({ EVIDENCE_ROOT: REPO, EVIDENCE_PAYLOAD: pj });
    assert.notEqual(wrong.status, 0, 'a wrong registry hash must fail the gate');
    assert.match(wrong.stdout + wrong.stderr, /sha256 mismatch/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
