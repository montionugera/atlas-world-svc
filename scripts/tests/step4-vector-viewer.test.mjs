import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const py = (script, args) =>
  execFileSync("python3", [resolve(ROOT, "scripts", script), ...args], {
    cwd: ROOT,
    stdio: "pipe",
  });
const HB = "continent-01-hearthbloom-basin";
// L0 map resolution (world-topology.json px_per_km, 100 when absent): the viewer PNG is frame_km x px_per_km.
const PX_PER_KM = JSON.parse(readFileSync(resolve(ROOT, "content/studio/world-topology.json"), "utf8")).px_per_km ?? 100;
const HEADER_H = 72;

let TMP;
let S03;
let S4;
before(() => {
  TMP = mkdtempSync(join(tmpdir(), "step4-viewer-"));
  S03 = join(TMP, "step0-3");
  S4 = join(TMP, "step4");
  py("continent_step0_3_pipeline.py", ["--all-surface", "--out-dir", S03]);
  py("step4_road_pipeline.py", [
    "--three-continents",
    "--step0-3-dir",
    S03,
    "--out-dir",
    S4,
  ]);
});
after(() => rmSync(TMP, { recursive: true, force: true }));

const doc = (dir, cid, suffix) =>
  JSON.parse(readFileSync(join(dir, `${cid}-${suffix}.json`), "utf8"));
const viewer = (out, extra, s03 = S03) =>
  py("export_step4_vector_viewer.py", [
    "--step0-3-dir",
    s03,
    "--step4-dir",
    S4,
    ...extra,
    ...out,
  ]);
const pngSize = (buf) => ({ w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) });
const viewBox = (html) =>
  html
    .match(/<svg id="map" viewBox="([^"]+)"/)[1]
    .split(" ")
    .map(Number);

test("single continent: dynamic frame, every node and route, labeled PNG", () => {
  const html = join(TMP, "hb.html");
  const png = join(TMP, "hb.png");
  const png2 = join(TMP, "hb2.png");
  viewer(["--out-html", html, "--export-png", png], ["--continent", HB]);
  viewer(["--export-png", png2], ["--continent", HB]);

  const d03 = doc(S03, HB, "step0-3");
  const d4 = doc(S4, HB, "step4");
  const page = readFileSync(html, "utf8");

  assert.deepEqual(viewBox(page), [
    0,
    0,
    d03.frame_km.width_km * 1000,
    d03.frame_km.height_km * 1000,
  ]);
  assert.doesNotMatch(
    page,
    /36000x10000|0 0 36000 10000|12000 10000|36km|12\.0 ?x ?10/,
  );
  assert.equal(d03.nodes.length, 43);
  for (const n of d03.nodes)
    assert.ok(page.includes(`id="${n.id}"`), `missing node ${n.id}`);
  assert.ok(d4.routes.length >= 89);
  for (const r of d4.routes)
    assert.ok(page.includes(`id="${r.id}"`), `missing route ${r.id}`);
  assert.match(page, /Step 4 Vector Viewer/);
  assert.match(page, /43 nodes \| \d+ routes/);

  const a = readFileSync(png);
  const { w, h } = pngSize(a);
  assert.equal(w, Math.round(d03.frame_km.width_km * PX_PER_KM));
  assert.equal(h, Math.round(d03.frame_km.height_km * PX_PER_KM) + HEADER_H);
  assert.ok(a.equals(readFileSync(png2)), "PNG bytes differ between runs");
});

test("PNG header rows are not a uniform colour", () => {
  const out = join(TMP, "hdr.png");
  const probe = `
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
header = im.crop((0, 0, im.width, ${HEADER_H}))
print(len(set(header.getdata())))
`;
  viewer(["--export-png", out], ["--continent", HB]);
  const colours = Number(
    execFileSync("python3", ["-I", "-c", probe, out], {
      encoding: "utf8",
    }).trim(),
  );
  assert.ok(colours > 4, `header has only ${colours} colours`);
});

test("default run spans the cluster world_bbox_km of 01/02/04", () => {
  const html = join(TMP, "all.html");
  viewer(["--out-html", html], []);
  const cids = [
    "continent-01-hearthbloom-basin",
    "continent-02-clockwork-steppe",
    "continent-04-verdant",
  ];
  const boxes = cids.map((c) => doc(S4, c, "step4").world_bbox_km);
  const x0 = Math.min(...boxes.map((b) => b[0]));
  const y0 = Math.min(...boxes.map((b) => b[1]));
  const x1 = Math.max(...boxes.map((b) => b[2]));
  const y1 = Math.max(...boxes.map((b) => b[3]));
  const [vx, vy, vw, vh] = viewBox(readFileSync(html, "utf8"));
  assert.equal(vx, 0);
  assert.equal(vy, 0);
  assert.ok(Math.abs(vw - (x1 - x0) * 1000) < 0.2);
  assert.ok(Math.abs(vh - (y1 - y0) * 1000) < 0.2);
  const page = readFileSync(html, "utf8");
  for (const c of cids)
    for (const n of doc(S03, c, "step0-3").nodes)
      assert.ok(page.includes(`id="${n.id}"`), `missing ${n.id}`);
});

const labels = (page) =>
  [...page.matchAll(/<text [^>]*data-box="([^"]+)"[^>]*>([^<]*)<\/text>/g)].map(
    (m) => ({ box: m[1].split(",").map(Number), s: m[2] }),
  );
const key = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
const lakePolys = (page, id) =>
  [
    ...page.matchAll(
      /<polygon data-ref="lake:([^:"]+):(\w+)" points="([^"]+)"([^/]*)\/>/g,
    ),
  ]
    .filter((m) => m[1] === id)
    .map((m) => ({
      part: m[2],
      n: m[3].split(" ").length,
      stroked: /stroke=/.test(m[4]),
    }));

test("labels: no duplicate Cardamom Kiln Caldera, no overlapping boxes", () => {
  const html = join(TMP, "labels.html");
  viewer(["--out-html", html], ["--continent", HB]);
  const ls = labels(readFileSync(html, "utf8"));
  assert.ok(ls.length >= 15, `only ${ls.length} labels`);
  assert.equal(ls.filter((l) => key(l.s) === "cardamomkilncaldera").length, 1);
  for (let i = 0; i < ls.length; i++)
    for (let j = i + 1; j < ls.length; j++) {
      const [a, b] = [ls[i].box, ls[j].box];
      const hit = a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
      assert.ok(!hit, `"${ls[i].s}" overlaps "${ls[j].s}"`);
    }
});

test("lakes with islands: only outer_polygon_km is stroked, never the keyhole polygon_km", () => {
  const html = join(TMP, "lakes.html");
  viewer(["--out-html", html], ["--continent", HB]);
  const page = readFileSync(html, "utf8");
  const lakes = doc(S03, HB, "step0-3").hydrology.filter(
    (h) => h.kind === "lake" && (h.island_polygons_km || []).length,
  );
  assert.ok(lakes.length >= 1);
  for (const lk of lakes) {
    const ps = lakePolys(page, lk.id);
    assert.deepEqual(
      ps.filter((p) => p.part === "polygon"),
      [],
    );
    const outer = ps.filter((p) => p.part === "outer");
    assert.equal(outer.length, 1);
    assert.ok(outer[0].stroked);
    assert.equal(outer[0].n, lk.outer_polygon_km.length);
    assert.equal(
      ps.filter((p) => p.part === "island" && p.stroked).length,
      lk.island_polygons_km.length,
    );
  }
});

test("legacy JSON without outer_polygon_km: keyhole polygon_km is filled but not stroked", () => {
  const legacy = join(TMP, "legacy-step0-3");
  cpSync(S03, legacy, { recursive: true });
  const d = doc(legacy, HB, "step0-3");
  for (const h of d.hydrology) delete h.outer_polygon_km;
  writeFileSync(join(legacy, `${HB}-step0-3.json`), JSON.stringify(d));
  const html = join(TMP, "legacy.html");
  viewer(["--out-html", html], ["--continent", HB], legacy);
  const page = readFileSync(html, "utf8");
  for (const lk of d.hydrology.filter(
    (h) => h.kind === "lake" && (h.island_polygons_km || []).length,
  )) {
    const ps = lakePolys(page, lk.id);
    const keyhole = ps.filter((p) => p.part === "polygon");
    assert.equal(keyhole.length, 1);
    assert.ok(!keyhole[0].stroked);
    assert.equal(
      ps.filter((p) => p.part === "island" && p.stroked).length,
      lk.island_polygons_km.length,
    );
  }
});
