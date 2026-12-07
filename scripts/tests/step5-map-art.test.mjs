import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { execFileSync, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const STEP5_DIR = resolve(ROOT, 'content/studio/maps/step5');

function pngSize(filePath) {
  const buf = readFileSync(filePath);
  assert.equal(buf.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', `${filePath} must be PNG`);
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

const STUB_LOCK = `
import sys
sys.path.insert(0, "scripts")
import step5_map_art_renderer as r
r.require_step0_1_gate_pass = lambda *a, **k: None
sys.exit(r.main(sys.argv[1:]))
`;
const TARGETS = ['continent-04-verdant', 'continent-01-hearthbloom-basin', 'continent-02-clockwork-steppe'];
const sha256 = (p) => createHash('sha256').update(readFileSync(p)).digest('hex');
// frame_km px_per_km, else the L0 world-topology.json one, else 100 (step5_qa_gate.frame_px).
const L0_PX_PER_KM = JSON.parse(readFileSync(resolve(ROOT, 'content/studio/world-topology.json'), 'utf8')).px_per_km ?? 100;
const pxPerKm = (doc) => doc.frame_km.px_per_km ?? L0_PX_PER_KM;
const framePx = (doc) => [Math.round(doc.frame_km.width_km * pxPerKm(doc)), Math.round(doc.frame_km.height_km * pxPerKm(doc))];

// Live content now carries verdicts (F-342), so the lock reads an empty verdict dir: it must fail closed on unverified input.
const EMPTY_VERDICTS_LOCK = `
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
import step5_map_art_renderer as r
lock, qa_dir = r.require_step0_1_gate_pass, Path(sys.argv.pop(1))
r.require_step0_1_gate_pass = lambda *a, **k: lock(*a, qa_dir=qa_dir, **k)
sys.exit(r.main(sys.argv[1:]))
`;
test('Step 5 renderer refuses to render while the Step 0-1 world gate fails (F-326, no bypass)', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'step5-art-'));
  const noVerdicts = resolve(ROOT, 'build', `step5-noqa-${process.pid}-${Date.now()}`);
  mkdirSync(noVerdicts, { recursive: true });
  try {
    for (const extra of [[], ['--layout-blueprint', '--continent', 'continent-01-hearthbloom-basin']]) {
      const res = spawnSync('python3', ['-c', EMPTY_VERDICTS_LOCK, noVerdicts, '--out-dir', tmp, '--underlay-dir', STEP5_DIR, ...extra], { cwd: ROOT, encoding: 'utf8' });
      assert.equal(res.status, 1, res.stderr);
      assert.match(res.stderr, /\[BLOCKED\]/);
      assert.match(res.stderr, /missing blind falsifier/);
      assert.doesNotMatch(res.stderr, /Traceback/);
      assert.deepEqual(readdirSync(tmp), [], `nothing may be written when blocked (${extra.join(' ')})`);
    }
  } finally {
    rmSync(tmp, { recursive: true, force: true });
    rmSync(noVerdicts, { recursive: true, force: true });
  }
});

// Step 0-3 and Step 4 come from L0 in a tmp dir; only these tests stub the Step 0-1 lock.
test('Step 5 renderer places L0 plates at world_bbox_km, deterministic, registered and fully labelled', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'step5-art-'));
  try {
    const s03 = resolve(tmp, 'step0-3');
    const s4 = resolve(tmp, 'step4');
    execFileSync('python3', [resolve(ROOT, 'scripts/continent_step0_3_pipeline.py'), '--all-surface', '--out-dir', s03], { cwd: ROOT });
    execFileSync('python3', [resolve(ROOT, 'scripts/step4_road_pipeline.py'), '--three-continents', '--step0-3-dir', s03, '--out-dir', s4], { cwd: ROOT });
    const runs = ['a', 'b'].map((name) => {
      const out = resolve(tmp, name);
      const res = spawnSync('python3', ['-c', STUB_LOCK, '--out-dir', out, '--step4-dir', s4, '--no-underlay'], { cwd: ROOT, encoding: 'utf8' });
      assert.doesNotMatch(res.stderr, /Traceback/, res.stderr);
      assert.equal(res.status, 0, `renderer exit ${res.status}: ${res.stdout}${res.stderr}`);
      return { out, manifest: JSON.parse(readFileSync(resolve(out, 'three-continents-step5-manifest.json'), 'utf8')) };
    });
    const [a, b] = runs.map((r) => r.manifest);
    for (const key of ['canvas_sha256', 'stitched_sha256', 'preview_sha256', 'plate_sha256']) {
      assert.deepEqual(a[key], b[key], `${key} must be byte-deterministic`);
    }
    const docs = Object.fromEntries(TARGETS.map((cid) => [cid, JSON.parse(readFileSync(resolve(s03, `${cid}-step0-3.json`), 'utf8'))]));
    for (const cid of TARGETS) {
      assert.deepEqual(pngSize(resolve(runs[0].out, `${cid}-step5.png`)), framePx(docs[cid]), `${cid} plate == frame_px`);
    }
    const boxes = TARGETS.map((cid) => docs[cid].world_bbox_km);
    const [x0, y0] = [Math.min(...boxes.map((bb) => bb[0])), Math.min(...boxes.map((bb) => bb[1]))];
    const [x1, y1] = [Math.max(...boxes.map((bb) => bb[2])), Math.max(...boxes.map((bb) => bb[3]))];
    const ppk = pxPerKm(docs[TARGETS[0]]);
    const canvas = [Math.round((x1 - x0) * ppk), Math.round((y1 - y0) * ppk)];
    assert.deepEqual(pngSize(resolve(runs[0].out, 'three-continents-step5-canvas.png')), canvas);
    assert.deepEqual(a.supercontinent_canvas_px, canvas);
    assert.ok(canvas[1] > Math.max(...TARGETS.map((cid) => framePx(docs[cid])[1])), 'plates must be offset in 2D, not a 1D strip');
    const v = a.verification;
    assert.ok(v.max_registration_drift_m <= 8.0, `drift ${v.max_registration_drift_m} m`);
    assert.deepEqual(v.town_registration_failures, []);
    assert.equal(v.town_labels_dropped, 0);
    assert.equal(v.landmark_labels_dropped, 0);
    assert.equal(v.total_routes_rendered, v.expected_routes);
    assert.equal(v.total_bridges_rendered, v.expected_bridges);
    assert.equal(v.total_towns_verified, v.expected_towns);
    for (const key of ['step0_3_sha256', 'step4_sha256', 'world_overview_sha256', 'topology_sha256']) {
      assert.ok(key in a, `lineage key ${key}`);
    }
    for (const cid of TARGETS) {
      assert.equal(a.step4_sha256[cid], sha256(resolve(s4, `${cid}-step4.json`)), `${cid} step4_sha256`);
      assert.equal(a.step0_3_sha256[cid], sha256(resolve(s03, `${cid}-step0-3.json`)), `${cid} step0_3_sha256`);
    }

    assert.equal(a.underlay_mode, 'deterministic-landform');
    assert.ok(!('underlay_sha256' in a), 'no underlay lineage without an underlay');

    const badUl = resolve(tmp, 'bad-underlays');
    mkdirSync(badUl);
    execFileSync('python3', ['-c', `from PIL import Image\nfor cid in ${JSON.stringify(TARGETS)}: Image.new("RGB", (1200, 1000)).save("${badUl}/" + cid + "-underlay.png")`]);
    const badOut = resolve(tmp, 'bad-out');
    const bad = spawnSync('python3', ['-c', STUB_LOCK, '--out-dir', badOut, '--step4-dir', s4, '--underlay-dir', badUl], { cwd: ROOT, encoding: 'utf8' });
    assert.equal(bad.status, 2, bad.stdout + bad.stderr);
    assert.match(bad.stderr, /ERROR:.*plate frame_px/);
    assert.doesNotMatch(bad.stderr, /Traceback/);
    assert.ok(!readdirSync(tmp).includes('bad-out') || !readdirSync(badOut).some((f) => f.endsWith('manifest.json')), 'no manifest for a refused underlay');

    const hb = 'continent-01-hearthbloom-basin';
    const bp = resolve(tmp, 'bp');
    const res = spawnSync('python3', ['-c', STUB_LOCK, '--layout-blueprint', '--continent', hb, '--out-dir', bp, '--step4-dir', s4], { cwd: ROOT, encoding: 'utf8' });
    assert.equal(res.status, 0, res.stderr);
    assert.deepEqual(readdirSync(bp), [`${hb}-layout-blueprint.png`], 'blueprint mode writes no manifest');
    assert.deepEqual(pngSize(resolve(bp, `${hb}-layout-blueprint.png`)), framePx(docs[hb]));
    assert.deepEqual(framePx(docs[hb]), [1536, 1229]);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('I4 9-Continent Blueprint Parity & 1:1 GPT Pad-Crop Aspect Lock', () => {
  const py = `
import sys
from PIL import Image, ImageDraw
sys.path.insert(0, "scripts")
import continent_step0_3_pipeline as s03
import map_landform_renderer as mlr
import step5_gpt_painterly_pipeline as s5g

for cid in s03.BIOME_PROFILES:
    pal = mlr.get_biome_palette(cid)
    assert "low" in pal and "high" in pal, cid

for size in ((1200, 1000), (1536, 1229), (768, 1040)):
    w, h = size
    im = Image.new("RGB", size, (20, 40, 60))
    ImageDraw.Draw(im).rectangle((w // 2 - 5, h // 2 - 5, w // 2 + 5, h // 2 + 5), fill=(255, 255, 255))
    padded = s5g.pad_to_gpt_canvas(im)
    assert padded.size == (1536, 1024), padded.size
    assert padded.getpixel((0, 0)) == (20, 40, 60) and padded.getpixel((1535, 1023)) == (20, 40, 60), "edge-replicated margins"
    restored = s5g.crop_from_gpt_canvas(padded, size)
    assert restored.size == size, restored.size
    assert restored.getpixel((w // 2, h // 2))[0] > 200, restored.getpixel((w // 2, h // 2))
print("I4_OK")
`;
  const res = spawnSync('python3', ['-c', py], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(res.status, 0, res.stderr);
  assert.match(res.stdout, /I4_OK/);
});

test('Step 5 renderer exits cleanly with code 2 and no traceback when Step 4 directory is missing', () => {
  const res = spawnSync('python3', ['-c', STUB_LOCK, '--step4-dir', '/tmp/nonexistent-step4-dir-xyz'], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(res.status, 2);
  assert.match(res.stderr, /ERROR:/);
  assert.doesNotMatch(res.stderr, /Traceback/);
});

// F-343 EV-1: the pre-paint gate blocks Maro Bell on the pre-fix (8.069, 7.481) shore and writes its diagnostic card.
test('Early parity gate blocks the unfixed Hearthbloom town lock before any paint (EV-1)', () => {
  const hb = 'continent-01-hearthbloom-basin';
  const tmp = mkdtempSync(join(tmpdir(), 'early-parity-'));
  const cards = resolve(ROOT, 'build', `early-parity-node-${process.pid}`);
  try {
    const doc = JSON.parse(readFileSync(resolve(ROOT, `content/studio/maps/step4/${hb}-step4.json`), 'utf8'));
    Object.assign(doc.nodes.find((n) => n.id === 'town-lantern-hollow'), { x_km: 8.069, y_km: 7.481 });
    mkdirSync(resolve(tmp, 'step4'));
    writeFileSync(resolve(tmp, 'step4', `${hb}-step4.json`), JSON.stringify(doc));
    const gate = resolve(ROOT, 'scripts/step5_qa_gate.py');
    const res = spawnSync('python3', [gate, '--check-early-parity', '--continent', hb, '--step4-dir', resolve(tmp, 'step4'), '--out-dir', cards], { cwd: ROOT, encoding: 'utf8' });
    assert.equal(res.status, 1, res.stdout + res.stderr);
    assert.match(res.stderr, /EV-1: S must be water but Step 4 water_frac 0\.00/);
    assert.doesNotMatch(res.stderr, /Traceback/);
    assert.deepEqual(readdirSync(cards), [`_early_parity_${hb}.png`]);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
    rmSync(cards, { recursive: true, force: true });
  }
});
