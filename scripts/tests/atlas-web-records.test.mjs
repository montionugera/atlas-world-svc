import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, statSync, symlinkSync, utimesSync, rmSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const tmp = mkdtempSync(path.join(os.tmpdir(), 'atlas-web-records-'));
const DB = path.join(tmp, 'catalog.sqlite');
test.after(() => rmSync(tmp, { recursive: true, force: true }));
const sha = (f) => createHash('sha256').update(readFileSync(f)).digest('hex');
const OLD = new Date('2000-01-01T00:00:00Z');

const freePort = () => new Promise((resolve) => {
  const s = net.createServer().listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => resolve(port)); });
});
// Same shape as startServer in atlas-web-read-only.test.mjs (with fast retry on ephemeral port race).
async function startServer(env = {}) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const port = await freePort();
    const child = spawn('python3', ['scripts/catalog_explorer_web.py', '--port', String(port)], {
      cwd: ROOT, env: { ...process.env, ATLAS_READ_ONLY: '', ATLAS_CATALOG_DB: DB, ...env }, stdio: 'ignore',
    });
    for (let i = 0; i < 200; i += 1) {
      if (child.exitCode !== null) break;
      try {
        if ((await fetch(`http://127.0.0.1:${port}/healthz`)).ok) return { url: `http://127.0.0.1:${port}`, stop: () => child.kill() };
      } catch { /* not up yet */ }
      await new Promise((r) => setTimeout(r, 100));
    }
    child.kill();
  }
  throw new Error('server did not start');
}
const get = async (srv, p) => { const res = await fetch(srv.url + p); return { status: res.status, body: await res.json() }; };

test.before(() => {
  const r = spawnSync('python3', ['scripts/build_catalog_db.py'], { cwd: ROOT, encoding: 'utf8', env: { ...process.env, ATLAS_CATALOG_DB: DB } });
  assert.equal(r.status, 0, r.stderr);
});

test('A6 + A10 + A8 (API): search ranks the continent first, hides the archive, records carry relations', async (t) => {
  const srv = await startServer();
  t.after(() => srv.stop());

  const hit = await get(srv, '/api/search?q=hearthbloom');
  assert.equal(hit.status, 200);
  assert.equal(hit.body.ok, true);
  assert.ok(hit.body.results.length > 0 && hit.body.results.length <= 20);
  assert.deepEqual([hit.body.results[0].kind, hit.body.results[0].id], ['continent', 'continent-01-hearthbloom-basin']);
  for (const k of ['kind', 'id', 'title', 'summary', 'concept', 'viewUrl']) assert.ok(k in hit.body.results[0], k);

  const short = await get(srv, '/api/search?q=h');
  assert.deepEqual([short.status, short.body.results], [200, []]);
  const odd = await get(srv, `/api/search?q=${encodeURIComponent('"(*: AND NOT')}`);
  assert.equal(odd.status, 200, 'punctuation in a query must not reach FTS syntax');

  const plain = await get(srv, '/api/search?q=millcross');
  assert.equal(plain.body.results.filter((r) => r.concept === 'legacy').length, 0);
  const archive = await get(srv, '/api/search?q=millcross&include_archive=1');
  assert.ok(archive.body.results.some((r) => r.concept === 'legacy'));

  const rec = await get(srv, '/api/record?kind=district&id=district-amber-root-hollows');
  assert.equal(rec.status, 200);
  assert.equal(rec.body.record.title, 'Amber-Root Hollows');
  const group = (label) => (rec.body.relations.find((g) => g.label === label) || { items: [] }).items;
  assert.deepEqual(group('Part of').map((i) => i.id), ['continent-01-hearthbloom-basin']);
  assert.ok(group('Contains').length > 0 && group('Contains').every((i) => i.kind === 'node' && i.title));
  assert.ok(rec.body.tags.includes('district'));

  const node = await get(srv, '/api/record?kind=node&id=dungeon-sap-heart-cistern');
  const labels = node.body.relations.map((g) => g.label);
  assert.ok(labels.includes('Map'));
  assert.ok(!labels.includes('Contains'), 'a node must not list its map twice');

  const none = await get(srv, '/api/record?kind=district&id=nope');
  assert.deepEqual([none.status, none.body], [404, { ok: false, error: 'No such record: district:nope' }]);
});

test('F-231 (API): the Ondo Kiln record shows its race, residents and studio node; summaries carry content and status', async (t) => {
  const srv = await startServer();
  t.after(() => srv.stop());
  const items = (rec, label) => (rec.body.relations.find((g) => g.label === label) || { items: [] }).items.map((i) => i.id).sort();

  const town = await get(srv, '/api/record?kind=canon&id=town:ondo_kiln');
  assert.equal(town.status, 200);
  assert.deepEqual(items(town, 'Home of'), ['ondo']);
  assert.deepEqual(items(town, 'Residents'), ['npc:Hald', 'npc:Mika', 'npc:Torren']);
  assert.deepEqual(items(town, 'Studio node'), ['town-root-train-roundhouse']);
  assert.match(town.body.record.summary, /^Town of craftspeople and kilns · .* · proposed$/);

  assert.deepEqual(items(await get(srv, '/api/record?kind=race&id=ondo'), 'Home town'), ['town:ondo_kiln']);
  assert.deepEqual(items(await get(srv, '/api/record?kind=canon&id=npc:Mika'), 'Lives in'), ['town:ondo_kiln']);
  assert.deepEqual(items(await get(srv, '/api/record?kind=node&id=town-root-train-roundhouse'), 'Canon town'), ['town:ondo_kiln']);

  // identity is canon for a locked traveller; only a brand-new cast member is proposed
  const sum = async (id) => (await get(srv, `/api/record?kind=canon&id=${id}`)).body.record.summary;
  assert.match(await sum('npc:Mika'), / · Ondo Kiln · canon$/);
  assert.match(await sum('npc:Torren'), / · Ondo Kiln · proposed$/);
  for (const r of (await get(srv, '/api/search?q=craftspeople')).body.results) assert.doesNotMatch(r.summary, /None|undefined/);
  assert.ok((await get(srv, '/api/search?q=craftspeople')).body.results.some((r) => r.id === 'town:ondo_kiln'), 'a tagline word finds the town');
});

test('A1: a DB older than the content is rebuilt before the edit host serves', async (t) => {
  utimesSync(DB, OLD, OLD);
  const t0 = Date.now();
  const srv = await startServer();
  t.after(() => srv.stop());
  assert.ok(statSync(DB).mtimeMs > t0 - 2000, 'the DB was not rebuilt');
  assert.doesNotMatch(await (await fetch(srv.url)).text(), /catalogStaleBanner/);
});

test('A2 (banner half): a failed rebuild keeps the old DB and says so on the page', async (t) => {
  utimesSync(DB, OLD, OLD);
  const before = sha(DB);
  const srv = await startServer({ ATLAS_CATALOG_BUILD_FAIL: '1' });
  t.after(() => srv.stop());
  assert.equal(sha(DB), before);
  const res = await fetch(srv.url);
  assert.equal(res.status, 200);
  const html = await res.text();
  assert.match(html, /id="catalogStaleBanner"/);
  assert.match(html, /Game DB is out of date: rebuild failed/);
  assert.match(html, /forced failure/);
  assert.equal((await get(srv, '/api/search?q=hearthbloom')).body.results.length > 0, true, 'the old DB must still serve search');
});

test('F-219 A5 (API): /api/record-counts equals the records table, current concept only', async (t) => {
  const srv = await startServer();
  t.after(() => srv.stop());
  const q = spawnSync('python3', ['-c',
    "import sqlite3,sys,json; print(json.dumps(dict(sqlite3.connect(sys.argv[1]).execute(\"select kind, count(*) from records where concept != 'legacy' group by kind\").fetchall())))",
    DB], { encoding: 'utf8' });
  assert.equal(q.status, 0, q.stderr);
  const want = JSON.parse(q.stdout);
  const got = await get(srv, '/api/record-counts');
  assert.equal(got.status, 200);
  assert.equal(got.body.ok, true);
  assert.deepEqual(Object.fromEntries(got.body.counts.map((c) => [c.kind, c.n])), want);
  for (const kind of ['continent', 'district', 'node']) assert.ok(want[kind] > 0, `${kind} has records`);
  const district = got.body.counts.find((c) => c.kind === 'district');
  assert.match(district.viewUrl, /[?&]tab=world(&|$)/, 'the sample link names the tab that holds the kind');
  const ns = got.body.counts.map((c) => c.n);
  assert.deepEqual(ns, [...ns].sort((a, b) => b - a), 'largest first');
});

test('F-233 (API): the Teacup Meadows record lists "Route to" districts, and a neighbour lists Teacup back', async (t) => {
  const srv = await startServer();
  t.after(() => srv.stop());
  const routes = async (id) => ((await get(srv, `/api/record?kind=district&id=${id}`)).body.relations.find((g) => g.label === 'Route to') || { items: [] }).items.map((i) => i.id).sort();
  assert.deepEqual(await routes('district-teacup-meadows'), ['district-amber-root-hollows', 'district-ash-bellows-trench', 'district-ginger-steam-terraces', 'district-kilnfire-terraces', 'district-porcelain-cradle']);
  assert.ok((await routes('district-porcelain-cradle')).includes('district-teacup-meadows'));
});

test('F-235 (API): Terracotta Wind-Chime Ridge lists "Transport to" Glaze-River Delta, and the Delta lists it back', async (t) => {
  const srv = await startServer();
  t.after(() => srv.stop());
  const transport = async (id) => ((await get(srv, `/api/record?kind=district&id=${id}`)).body.relations.find((g) => g.label === 'Transport to') || { items: [] }).items.map((i) => i.id);
  assert.ok((await transport('district-terracotta-wind-chimes')).includes('district-glaze-river-delta'));
  assert.ok((await transport('district-glaze-river-delta')).includes('district-terracotta-wind-chimes'));
});

test('F-250 (API): node records expose deduplicated open cross-district Connects to links and exclude closed legacy links', async (t) => {
  const srv = await startServer();
  t.after(() => srv.stop());
  const connects = async (id) => ((await get(srv, `/api/record?kind=node&id=${id}`)).body.relations.find((g) => g.label === 'Connects to') || { items: [] }).items.map((i) => i.id);

  const lotus = await connects('hunting-area-lotus-kiln-rim');
  assert.ok(lotus.includes('town-porcelain-loom-sanctuary'), `expected town-porcelain-loom-sanctuary in ${lotus}`);
  assert.ok(lotus.includes('hunting-area-cinder-apron'), `expected hunting-area-cinder-apron in ${lotus}`);
  assert.equal(new Set(lotus).size, lotus.length, `expected deduplicated Connects to items, got ${lotus}`);

  const daro = await connects('town-draft-kiln-post');
  assert.ok(daro.includes('hunting-area-resin-arch-tunnel'), `expected hunting-area-resin-arch-tunnel in ${daro}`);
  assert.ok(!daro.includes('hunting-area-celadon-causeway'), `unexpected closed legacy link in ${daro}`);

  const linde = await connects('town-porcelain-loom-sanctuary');
  assert.ok(!linde.includes('hunting-area-resin-arch-tunnel'), `unexpected closed legacy link in ${linde}`);
});

test('F-312 (API): broken map data answers 500 JSON on the world map and leaves other records serving', async (t) => {
  const studio = path.join(tmp, 'broken-maps/content/studio');
  mkdirSync(path.join(studio, 'maps'), { recursive: true });
  for (const d of readdirSync(path.join(ROOT, 'content/studio'))) {
    if (d !== 'maps') symlinkSync(path.join(ROOT, 'content/studio', d), path.join(studio, d));
  }
  copyFileSync(path.join(ROOT, 'content/studio/maps/world-godscar-atlas.json'), path.join(studio, 'maps/world-godscar-atlas.json'));
  writeFileSync(path.join(studio, 'maps/index.json'), '{broken');
  const srv = await startServer({ ATLAS_STUDIO_DIR: studio });
  t.after(() => srv.stop());
  const world = await get(srv, '/api/record?kind=world&id=world-history-cradle-of-embers');
  assert.equal(world.status, 500);
  assert.equal(world.body.ok, false);
  assert.match(world.body.error, /Record data is broken \(JSONDecodeError\)/);
  const mob = await get(srv, '/api/record?kind=mob&id=boar');
  assert.equal(mob.status, 200, 'a broken map index must not take down non-map records');
});
