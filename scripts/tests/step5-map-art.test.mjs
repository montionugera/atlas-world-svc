import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { execFileSync, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const ROOT = resolve(import.meta.dirname, '..', '..');
const RENDERER = resolve(ROOT, 'scripts/step5_map_art_renderer.py');
const STEP5_DIR = resolve(ROOT, 'content/studio/maps/step5');

function pngSize(filePath) {
  const buf = readFileSync(filePath);
  assert.equal(buf.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', `${filePath} must be PNG`);
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

test('Step 5 renderer refuses to render while the Step 0-1 world gate fails (F-326, no bypass)', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'step5-art-'));
  try {
    const res = spawnSync('python3', [RENDERER, '--out-dir', tmp, '--underlay-dir', STEP5_DIR], { cwd: ROOT, encoding: 'utf8' });
    assert.equal(res.status, 1, res.stderr);
    assert.match(res.stderr, /\[BLOCKED\]/);
    assert.match(res.stderr, /SEAM_BEARING/);
    assert.doesNotMatch(res.stderr, /Traceback/);
    assert.throws(() => readFileSync(resolve(tmp, 'three-continents-step5-manifest.json')));
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

// The render itself stays byte-deterministic; only this test stubs the Step 0-1 lock.
test('Step 5 renderer produces deterministic 1:1 vector-registered 90-degree map art across 3 continents', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'step5-art-'));
  try {
    const py = `
import sys
sys.path.insert(0, "scripts")
import step5_map_art_renderer as r
r.require_step0_1_gate_pass = lambda *a, **k: None
sys.exit(r.main(sys.argv[1:]))
`;
    execFileSync('python3', ['-c', py, '--out-dir', tmp, '--underlay-dir', STEP5_DIR], { cwd: ROOT });
    const gen = JSON.parse(readFileSync(resolve(tmp, 'three-continents-step5-manifest.json'), 'utf8'));
    const committed = JSON.parse(readFileSync(resolve(STEP5_DIR, 'three-continents-step5-manifest.json'), 'utf8'));
    assert.equal(gen.canvas_sha256, committed.canvas_sha256, '3600x1000 canvas PNG must be byte-deterministic');
    assert.equal(gen.stitched_sha256, committed.stitched_sha256, 'framed sheet PNG must be byte-deterministic');
    assert.equal(gen.preview_sha256, committed.preview_sha256, 'preview PNG must be byte-deterministic');
    assert.deepEqual(gen.plate_sha256, committed.plate_sha256, 'all 3 continent plate PNGs must be byte-deterministic');

    assert.deepEqual(pngSize(resolve(tmp, 'three-continents-step5-canvas.png')), [3600, 1000]);
    for (const cid of ['continent-04-verdant', 'continent-01-hearthbloom-basin', 'continent-02-clockwork-steppe']) {
      assert.deepEqual(pngSize(resolve(tmp, `${cid}-step5.png`)), [1200, 1000]);
    }
    const v = gen.verification;
    assert.equal(v.total_routes_rendered, v.expected_routes);
    assert.equal(v.total_bridges_rendered, v.expected_bridges);
    assert.equal(v.total_towns_verified, v.expected_towns);
    assert.equal(v.town_labels_dropped, 0, 'all town labels must be placed with 0 drops');
    assert.equal(v.landmark_labels_dropped, 0, 'all iconic landmark labels must be placed with 0 drops');
    assert.equal(v.landmark_labels_placed, v.expected_landmarks);
    assert.deepEqual(v.town_registration_failures, []);
    assert.ok(v.max_registration_drift_m <= 8.0, `registration drift ${v.max_registration_drift_m}m > 8m`);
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

im = Image.new("RGB", (1200, 1000), (20, 40, 60))
d = ImageDraw.Draw(im)
d.rectangle((595, 495, 605, 505), fill=(255, 255, 255))
padded = s5g.pad_to_gpt_canvas(im)
assert padded.size == (1536, 1024), padded.size
restored = s5g.crop_from_gpt_canvas(padded)
assert restored.size == (1200, 1000), restored.size
assert restored.getpixel((600, 500))[0] > 200, restored.getpixel((600, 500))
print("I4_OK")
`;
  const res = spawnSync('python3', ['-c', py], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(res.status, 0, res.stderr);
  assert.match(res.stdout, /I4_OK/);
});

test('Step 5 renderer exits cleanly with code 2 and no traceback when Step 4 directory is missing', () => {
  const py = `
import sys
sys.path.insert(0, "scripts")
import step5_map_art_renderer as r
r.require_step0_1_gate_pass = lambda *a, **k: None
sys.exit(r.main(sys.argv[1:]))
`;
  const res = spawnSync('python3', ['-c', py, '--step4-dir', '/tmp/nonexistent-step4-dir-xyz'], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(res.status, 2);
  assert.match(res.stderr, /ERROR:/);
  assert.doesNotMatch(res.stderr, /Traceback/);
});
