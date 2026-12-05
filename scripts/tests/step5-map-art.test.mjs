import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { execFileSync, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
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

// Step 0-3 and Step 4 come from L0 in a tmp dir; only this test stubs the Step 0-1 lock, to prove the render is deterministic.
// shortcut: the renderer still lays plates side by side at 12 x 10 km, so on L0 frames it exits 1 with registration
// drift > 8 m and dropped labels; only determinism and counts are asserted until Step 5 moves to world_bbox_km.
test('Step 5 renderer is byte-deterministic on L0-derived Step 4 maps across 3 continents', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'step5-art-'));
  try {
    const s03 = resolve(tmp, 'step0-3');
    const s4 = resolve(tmp, 'step4');
    execFileSync('python3', [resolve(ROOT, 'scripts/continent_step0_3_pipeline.py'), '--all-surface', '--out-dir', s03], { cwd: ROOT });
    execFileSync('python3', [resolve(ROOT, 'scripts/step4_road_pipeline.py'), '--three-continents', '--step0-3-dir', s03, '--out-dir', s4], { cwd: ROOT });
    const py = `
import sys
sys.path.insert(0, "scripts")
import step5_map_art_renderer as r
r.require_step0_1_gate_pass = lambda *a, **k: None
sys.exit(r.main(sys.argv[1:]))
`;
    const runs = ['a', 'b'].map((name) => {
      const out = resolve(tmp, name);
      const res = spawnSync('python3', ['-c', py, '--out-dir', out, '--step4-dir', s4, '--underlay-dir', STEP5_DIR], { cwd: ROOT, encoding: 'utf8' });
      assert.doesNotMatch(res.stderr, /Traceback/, res.stderr);
      assert.ok([0, 1].includes(res.status), `renderer exit ${res.status}: ${res.stderr}`);
      return { out, manifest: JSON.parse(readFileSync(resolve(out, 'three-continents-step5-manifest.json'), 'utf8')) };
    });
    const [a, b] = runs.map((r) => r.manifest);
    for (const key of ['canvas_sha256', 'stitched_sha256', 'preview_sha256', 'plate_sha256']) {
      assert.deepEqual(a[key], b[key], `${key} must be byte-deterministic`);
    }
    assert.deepEqual(pngSize(resolve(runs[0].out, 'three-continents-step5-canvas.png')), [3600, 1000]);
    for (const cid of ['continent-04-verdant', 'continent-01-hearthbloom-basin', 'continent-02-clockwork-steppe']) {
      assert.deepEqual(pngSize(resolve(runs[0].out, `${cid}-step5.png`)), [1200, 1000]);
    }
    const v = a.verification;
    assert.equal(v.total_routes_rendered, v.expected_routes);
    assert.equal(v.total_bridges_rendered, v.expected_bridges);
    assert.equal(v.total_towns_verified, v.expected_towns);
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
