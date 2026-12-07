import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { appendFileSync, copyFileSync, cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const MAPS = join(ROOT, 'content/studio/maps');

function py(code, mapsDir) {
  const r = spawnSync('python3', ['-c', `import json, sys; from pathlib import Path; sys.path.insert(0, 'scripts')\n${code}`], {
    cwd: ROOT, encoding: 'utf8', env: { ...process.env, MAPS_DIR: mapsDir },
  });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}
const check = (maps) => py('from compile_world_maps import check_studio_maps_index as c\nprint(json.dumps(c(Path(__import__("os").environ["MAPS_DIR"]))))', maps);
const write = (maps) => py('from compile_world_maps import write_studio_maps_index as w\nprint(json.dumps(w(Path(__import__("os").environ["MAPS_DIR"]))))', maps);

function scratchMaps() {
  const tmp = mkdtempSync(join(tmpdir(), 'f312-index-'));
  const maps = join(tmp, 'content/studio/maps');
  for (const sub of ['step0-3', 'step4', 'step5', 'painted']) cpSync(join(MAPS, sub), join(maps, sub), { recursive: true });
  for (const f of ['world-godscar-atlas.json', 'index.json']) copyFileSync(join(MAPS, f), join(maps, f));
  return { tmp, maps };
}

test('F-312: the committed index matches disk and a scratch copy checks clean', () => {
  assert.deepEqual(check(MAPS), []);
  const { tmp, maps } = scratchMaps();
  try { assert.deepEqual(check(maps), []); } finally { rmSync(tmp, { recursive: true, force: true }); }
});

test('F-312: --check fails on an edited, missing, stale or shadowed index, and write refuses a broken build', () => {
  const { tmp, maps } = scratchMaps();
  const expectFail = (mutate, restore, pattern) => {
    mutate();
    const errors = check(maps);
    assert.ok(errors.some((e) => pattern.test(e)), `${pattern} not in ${JSON.stringify(errors)}`);
    restore();
    assert.deepEqual(check(maps), []);
  };
  try {
    const index = join(maps, 'index.json');
    const indexBytes = readFileSync(index);
    const staleIndex = indexBytes.toString().replace(/"routes":\s*(\d+)/, (m, n) => m.replace(n, String(Number(n) - 1)));
    assert.notEqual(staleIndex, indexBytes.toString(), 'stale-index mutation must change index.json');
    expectFail(() => writeFileSync(index, staleIndex), () => writeFileSync(index, indexBytes), /stale .*index\.json/);
    expectFail(() => rmSync(index), () => writeFileSync(index, indexBytes), /missing index\.json/);
    const stray = join(maps, 'step5/stray.png');
    expectFail(() => writeFileSync(stray, 'x'), () => rmSync(stray), /orphan map file.*step5\/stray\.png/);
    const dot = join(maps, 'step4/.hidden.json');
    expectFail(() => writeFileSync(dot, '{}'), () => rmSync(dot), /orphan map file.*\.hidden\.json/);
    const seed = join(maps, 'step4/seeds/continent-01-hearthbloom-basin-route-specs.json');
    const seedBytes = readFileSync(seed);
    expectFail(() => appendFileSync(seed, ' '), () => writeFileSync(seed, seedBytes), /sha256 mismatch: .*route-specs\.json/);
    const shadow = join(maps, 'foo-vector.json');
    expectFail(() => writeFileSync(shadow, '{}'), () => rmSync(shadow), /legacy shadow map file/);
    const halo = join(maps, 'step0-3/continent-03-shattered-halo-step0-3.json');
    const haloBytes = readFileSync(halo);
    expectFail(() => rmSync(halo), () => writeFileSync(halo, haloBytes), /shattered-halo.*no step0-3 map/);
    const underlay = join(maps, 'step5/continent-04-verdant-underlay.png');
    const underlayBytes = readFileSync(underlay);
    expectFail(() => rmSync(underlay), () => writeFileSync(underlay, underlayBytes), /continent-04-verdant needs both step5 art and step5 underlay/);

    writeFileSync(join(maps, 'step5/stray.png'), 'x');
    assert.ok(write(maps).length > 0, 'write reports the orphan');
    assert.deepEqual(readFileSync(index), indexBytes, 'a failed build leaves the index untouched');
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('F-312: a pipeline writing outside content/studio/maps leaves the repo index alone', () => {
  const before = readFileSync(join(MAPS, 'index.json'));
  const tmp = mkdtempSync(join(tmpdir(), 'f312-out-'));
  try {
    const rc = py(`from compile_world_maps import refresh_studio_maps_index as r\nprint(json.dumps(r(Path(${JSON.stringify(tmp)}))))`, MAPS);
    assert.equal(rc, 0);
    assert.deepEqual(readFileSync(join(MAPS, 'index.json')), before);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
