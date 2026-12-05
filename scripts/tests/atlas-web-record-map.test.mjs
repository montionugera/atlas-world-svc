import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { spawn, spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
const FRONT = path.join(ROOT, "scripts/atlas_world_web/frontend");
const recordsJs = readFileSync(
  path.join(FRONT, "02c_records_search.js"),
  "utf8",
);

// Load the record-page script with the one helper it needs from another slice; no DOM is touched at load.
const ctx = vm.createContext({
  escapeHtml: (s) =>
    String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;"),
});
vm.runInContext(
  `${recordsJs}\nthis.renderRecordMap = renderRecordMap; this.renderGameplay = renderGameplay; this.renderPaintedMap = renderPaintedMap; this.renderHeroPortrait = renderHeroPortrait;`,
  ctx,
);

const node = (id, x, y, over = {}) => ({
  id,
  label: id,
  kind: "town",
  level: [1, 5],
  x,
  y,
  record: `node:${id}`,
  ...over,
});

test("renderRecordMap escapes data and links nodes to their record", () => {
  const svg = ctx.renderRecordMap({
    nodes: [
      node("a", 0, 0, { label: '<img src=x onerror=alert(1)> "q"' }),
      node("b", 1, 0, { kind: "unbuilt", level: null }),
    ],
    edges: [{ a: "a", b: "b", state: "closed", danger: false, label: "" }],
  });
  assert.ok(svg.includes("<svg"));
  assert.ok(!svg.includes("<img"), "a label with < must not become markup");
  assert.ok(svg.includes("&lt;img"));
  assert.ok(
    svg.includes('data-record="node:a"') && svg.includes('tabindex="0"'),
  );
  assert.ok(svg.includes("Not built yet") && svg.includes("rm-edge--closed"));
});

test("a double quote in a data string cannot break out of an attribute; an unbroken long label stays inside its box", () => {
  const svg = ctx.renderRecordMap({
    nodes: [
      node("a", 0, 0, {
        record: 'node:a"b',
        label: "Supercalifragilisticexpialidocious",
      }),
    ],
    edges: [],
  });
  assert.ok(svg.includes('data-record="node:a&quot;b"'));
  assert.ok(!svg.includes('node:a"b'));
  assert.ok(
    !/<tspan[^>]*>Supercalifragilisticexpialidocious</.test(svg),
    "a long word is cut into lines",
  );
});

test("danger edges carry a text mark and the legend explains it; continent edges show priority", () => {
  const danger = ctx.renderRecordMap({
    nodes: [node("a", 0, 0), node("b", 1, 0, { kind: "outside" })],
    edges: [{ a: "a", b: "b", state: "open", danger: true, label: "" }],
  });
  assert.ok(
    danger.includes("rm-edge--danger") &&
      danger.includes(">!</text>") &&
      danger.includes("much higher level"),
  );
  const cont = ctx.renderRecordMap({
    nodes: [
      node("a", 10, 20, { kind: "district" }),
      node("b", 60, 70, { kind: "district" }),
    ],
    edges: [{ a: "a", b: "b", state: "closed", danger: false, label: "P1" }],
  });
  assert.ok(cont.includes(">P1</text>") && cont.includes("record-map--plane"));
  // F-238: routes are built or planned, doors are open or closed
  assert.ok(
    cont.includes("Route built, walkable now") &&
      cont.includes("Route planned, not built yet") &&
      cont.includes("P0 build first"),
  );
  assert.ok(!/>(Open|Closed)</.test(cont));
  assert.ok(
    danger.includes("Door open") &&
      danger.includes("Door closed") &&
      !danger.includes("Route built"),
  );
});

test("the record page draws the map when the payload has one", () => {
  assert.match(recordsJs, /body\.map \? renderRecordMap\(body\.map\)/);
});

const tmp = mkdtempSync(path.join(os.tmpdir(), "atlas-web-record-map-"));
const DB = path.join(tmp, "catalog.sqlite");
test.after(() => rmSync(tmp, { recursive: true, force: true }));
const freePort = () =>
  new Promise((resolve) => {
    const s = net.createServer().listen(0, () => {
      const { port } = s.address();
      s.close(() => resolve(port));
    });
  });

test("API: district and continent records carry a map from the studio files", async (t) => {
  const r = spawnSync("python3", ["scripts/build_catalog_db.py"], {
    cwd: ROOT,
    encoding: "utf8",
    env: { ...process.env, ATLAS_CATALOG_DB: DB },
  });
  assert.equal(r.status, 0, r.stderr);
  const port = await freePort();
  const child = spawn(
    "python3",
    ["scripts/catalog_explorer_web.py", "--port", String(port)],
    {
      cwd: ROOT,
      env: { ...process.env, ATLAS_READ_ONLY: "", ATLAS_CATALOG_DB: DB },
      stdio: "ignore",
    },
  );
  t.after(() => child.kill());
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; ; i += 1) {
    try {
      if ((await fetch(`${base}/healthz`)).ok) break;
    } catch {
      /* not up yet */
    }
    assert.ok(i < 600, "server did not start");
    await new Promise((res) => setTimeout(res, 100));
  }
  const get = async (k, id) =>
    await (await fetch(`${base}/api/record?kind=${k}&id=${id}`)).json();
  const d = (await get("district", "district-porcelain-cradle")).map;
  assert.equal(d.nodes.length, 6);
  assert.equal(d.edges.filter((e) => e.danger).length, 0);
  assert.equal(d.nodes.find((n) => n.label.startsWith("Celadon")).x, -1);
  const c = (await get("continent", "continent-01-hearthbloom-basin")).map;
  assert.equal(c.nodes.length, 11);
  assert.equal(c.edges.length, 18);
  assert.equal((await get("town", "nope")).map, undefined);
  // F-240: painted block on the real continent
  const p = c.painted;
  assert.equal(
    p.markers.filter((m) => m.record.startsWith("district:")).length,
    11,
  );
  const dungeons = p.markers.filter((m) => m.record.startsWith("node:dungeon-"));
  assert.equal(dungeons.length, 12);
  assert.equal(dungeons.filter((m) => m.symbol === "boss_site").length, 3);
  assert.ok(
    dungeons.every(
      (m) =>
        [
          "story_dungeon",
          "optional_instance",
          "open_activity",
          "boss_site",
        ].includes(m.symbol) && m.status === "applied",
    ),
  );
  const hunting = p.markers.filter((m) => m.symbol === "hunting_area");
  assert.equal(hunting.length, 12);
  for (const sym of [
    "town",
    "hub",
    "boss_site",
    "story_dungeon",
    "optional_instance",
    "open_activity",
    "hunting_area",
  ])
    assert.ok((await fetch(`${base}/${p.symbols[sym]}`)).ok, sym);
  assert.ok((await fetch(`${base}/${p.image}`)).ok);
  // a hand-placed dungeon_anchors entry wins over the default offset from its town
  const vat = p.markers.find((m) => m.record === "node:dungeon-nectar-glaze-vat");
  assert.deepEqual([vat.x, vat.y], [85.5, 68.5]);
  for (const a of p.markers)
    for (const b of p.markers) {
      if (a.record < b.record)
        assert.ok(
          Math.hypot(
            ((a.x - b.x) * p.width) / 100,
            ((a.y - b.y) * p.height) / 100,
          ) >=
            0.05 * p.width,
          `${a.record} / ${b.record} too close`,
        );
    }
});

test("F-240: no painted file leaves the map as it was; two dungeons in one district get distinct places", () => {
  const code = `
import json, sys
sys.path.insert(0, "scripts")
from atlas_world_web import record_map
d = [{"id": "district-a", "name": "A", "geography": {"map_position": {"x": 10, "y": 10}}}]
role = lambda v: {"verdict": v, "status": "proposed"}
dg = [{"id": "dungeon-1", "parent_district_id": "district-a", "gameplay_role": role("story_dungeon")}, {"id": "dungeon-2", "parent_district_id": "district-a", "gameplay_role": role("open_activity")}]
cfg = {"width": 1600, "height": 900, "image": "i.webp", "anchors": {"district-a": {"x": 50, "y": 50}}, "symbols": {}}
print(json.dumps([record_map.continent_map(d, [], {}), record_map.continent_map(d, [], {}, None, dg), record_map.continent_map(d, [], {}, cfg, dg)]))`;
  const r = spawnSync("python3", ["-c", code], { cwd: ROOT, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  const [plain, nofile, painted] = JSON.parse(r.stdout);
  assert.deepEqual(plain, nofile);
  assert.equal(plain.painted, undefined);
  const [t, d1, d2] = painted.painted.markers;
  assert.equal(t.symbol, "town");
  assert.notDeepEqual([d1.x, d1.y], [d2.x, d2.y]);
  for (const m of [d1, d2])
    assert.ok(
      Math.hypot(((m.x - t.x) * 1600) / 100, ((m.y - t.y) * 900) / 100) >= 80,
      "a dungeon never covers its town",
    );
});

test("F-240: painted map draws one real button per marker, escapes labels, hides dungeon names until hover", () => {
  const html = ctx.renderPaintedMap({
    image: "a/b.webp",
    width: 1600,
    height: 900,
    symbols: { town: "t.webp", story_dungeon: "s.webp" },
    markers: [
      {
        record: "district:x",
        label: "<b>Town</b> \u00b7 Old",
        symbol: "town",
        x: 10,
        y: 20,
        level: [1, 5],
        status: "proposed",
      },
      {
        record: "node:d",
        label: 'Dun "geon"',
        symbol: "story_dungeon",
        x: 16,
        y: 20,
        level: [2, 3],
        status: "proposed",
      },
    ],
  });
  assert.equal((html.match(/<button /g) || []).length, 2);
  assert.ok(
    html.includes('data-record="district:x"') &&
      html.includes('data-record="node:d"') &&
      html.includes('onclick="openRecordFromEl(this)"'),
  );
  assert.ok(!html.includes("<b>Town") && !html.includes('"geon"'));
  assert.ok(
    html.includes("proposed") &&
      html.includes("Story dungeon") &&
      html.includes("rm-pin--dungeon") &&
      html.includes("rm-pin--proposed"),
  );
  assert.ok(html.includes('src="/a/b.webp"') && html.includes("still a proposal"));
  // F-241: the pin type reaches the class (ring colour) for every kind but the plain town, on the pin and in the legend
  assert.equal((html.match(/rm-pin--story_dungeon rm-pin--ring/g) || []).length, 2);
  assert.ok(!html.includes("rm-pin--town rm-pin--ring") && !html.includes("rm-pin--town rm-pin--town"));
});

test("F-239: a dungeon box shows its verdict and now -> proposed band; a continent district shows its party hub role", () => {
  const dungeon = ctx.renderRecordMap({
    nodes: [
      node("t", 0, 0),
      node("d", 1, 1, {
        kind: "dungeon",
        level: [14, 15],
        role: { verdict: "story_dungeon", chapter: "ch2", band: [28, 32] },
      }),
      node("o", 2, 1, {
        kind: "dungeon",
        level: [12, 15],
        role: { verdict: "optional_instance", chapter: null, band: [12, 15] },
      }),
    ],
    edges: [],
  });
  assert.ok(
    dungeon.includes("Story dungeon") &&
      dungeon.includes("Ch 2") &&
      dungeon.includes("Lv 14-15 \u2192"),
  );
  assert.ok(dungeon.includes("28-32 proposed"));
  assert.ok(
    dungeon.includes("Optional") &&
      dungeon.includes("Open activity: repeatable"),
    "legend explains the verdicts",
  );
  assert.ok(
    !dungeon.includes("12-15 proposed"),
    "an unchanged band is not called proposed",
  );
  const cont = ctx.renderRecordMap({
    nodes: [
      node("a", 10, 10, { kind: "district", hub: "find_party" }),
      node("b", 50, 60, { kind: "district", hub: null }),
    ],
    edges: [],
  });
  assert.ok(cont.includes("Find a party"));
});

test("F-239: the gameplay block escapes its text and names the four lines", () => {
  const html = ctx.renderGameplay({
    new_player: "<b>x</b>",
    veteran_return: "v",
    party_content: "p",
    cross_race_reason: "c",
    status: "proposed",
  });
  assert.ok(!html.includes("<b>x"));
  for (const k of [
    "New players",
    "Veterans return for",
    "Party content",
    "Why races meet here",
    "Gameplay (proposed)",
  ])
    assert.ok(html.includes(k), k);
});

test("F-254: Hearthbloom painted map carries 18 district + 3 transport routes and renders toggleable overlay", () => {
  const code = `
import json, sys
sys.path.insert(0, "scripts")
from atlas_world_web import records
m = records.build_map("continent", "continent-01-hearthbloom-basin")
print(json.dumps(m["painted"]["routes"]))`;
  const r = spawnSync("python3", ["-c", code], { cwd: ROOT, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  const routes = JSON.parse(r.stdout);
  const district = routes.filter((x) => x.kind === "district");
  const transport = routes.filter((x) => x.kind === "transport");
  assert.equal(district.length, 18);
  assert.equal(transport.length, 3);
  const html = ctx.renderPaintedMap({
    image: "a/b.webp",
    width: 1672,
    height: 941,
    symbols: { town: "t.svg" },
    markers: [{ record: "district:x", label: "Town", symbol: "town", x: 50, y: 50, level: [1, 5], status: "applied" }],
    routes: [
      { kind: "district", priority: "built", ax: 10, ay: 20, bx: 50, by: 60, label: "<script>bad</script>" },
      { kind: "transport", mode: "caravan", ax: 20, ay: 30, bx: 80, by: 40, label: "caravan" },
      { kind: "transport", mode: "duct_route", ax: 70, ay: 50, bx: 60, by: 20, label: "duct_route" },
      { kind: "district", priority: "P0", ax: NaN, ay: 10, bx: 20, by: 30, label: "bad-nan" },
      null,
    ],
  });
  assert.ok(html.includes('class="rm-routes"') && html.includes('data-routes="off"'));
  assert.ok(html.includes('class="rm-routes-toggle"') && html.includes("Routes: Off"));
  assert.ok(html.includes("rm-route--built") && html.includes("rm-route--caravan") && html.includes("rm-route--duct_route"));
  assert.ok(!html.includes("<script>bad") && !html.includes("bad-nan") && !html.includes("NaN"));
});

test("F-260: Living Godscar Atlas serves 5 realms (Surface 7 continents + 4 multi-floor realms) and Hero Landmark Portraits", () => {
  const code = `
import json, sys
sys.path.insert(0, "scripts")
from atlas_world_web import records
m = records.build_map("world", "world-history-cradle-of-embers")
cfg = records._world_atlas_cfg(records._studio_dir())
print(json.dumps({"map": m, "portraits": sorted((cfg or {}).get("hero_portraits", {}).keys())}))`;
  const r = spawnSync("python3", ["-c", code], { cwd: ROOT, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  const { map, portraits } = JSON.parse(r.stdout);
  assert.equal(map.kind, "world_atlas");
  assert.deepEqual(
    map.realms.map((x) => x.id),
    ["surface", "underwater", "underearth", "sky_tower", "death_realm"],
  );
  assert.equal(map.realms[0].views.length, 10);
  for (const vertical of map.realms.slice(1)) {
    assert.equal(vertical.views.length, 3, `${vertical.id} has 3 floors`);
  }
  assert.ok(portraits.includes("node:town-lantern-hollow"));
  assert.ok(portraits.includes("node:town-root-train-roundhouse"));
  assert.ok(portraits.includes("node:town-porcelain-loom-sanctuary"));

  const html = ctx.renderRecordMap(map);
  assert.ok(html.includes('id="worldAtlas"') && html.includes('data-wa-viewport'));
  assert.ok(html.includes("Surface (9 Regions)") && html.includes("Death Realm (D1–D3)"));
  assert.ok(html.includes('data-wa-zoom="in"') && html.includes('data-wa-toggle="routes"') && html.includes('data-wa-inspector'));
  const mJson = html.match(/<script type="application\/json" data-wa-data>([\s\S]*?)<\/script>/);
  assert.ok(mJson && !mJson[1].includes("&gt;") && !mJson[1].includes("&amp;"), "JSON script payload must use \\u003c/\\u003e/\\u0026 escaping, not HTML entities");
  const parsed = JSON.parse(mJson[1]);
  assert.equal(parsed.realms[0].views[0].markers.find((x) => x.target_view === "u1").sub, "Walk down -> Under-Earth U1");

  const hpHtml = ctx.renderHeroPortrait({
    image: "content/studio/maps/portraits/maro-bell.webp",
    title: 'Maro <Bell> "Spire"',
    caption: "Riverside starter town",
  });
  assert.ok(hpHtml.includes('class="hero-portrait"') && hpHtml.includes('loading="lazy"'));
  assert.ok(!hpHtml.includes("<Bell>") && hpHtml.includes("&lt;Bell&gt;"));

  // F-273: Continent & vertical-realm floor records serve the same painted Open Map pre-focused on their view
  const focusedOut = spawnSync("python3", [
    "-c",
    "import json; from scripts.atlas_world_web import records;"
    + "print(json.dumps({"
    + "'verdant': records.build_map('continent', 'continent-04-verdant'),"
    + "'underwater': records.build_map('continent', 'continent-10-abyssal-underwater'),"
    + "'a3': records.build_map('district', 'district-abyssal-a3-thalassor-lair')"
    + "}))",
  ], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 << 20 });
  assert.equal(focusedOut.status, 0, focusedOut.stderr);
  const focused = JSON.parse(focusedOut.stdout);
  assert.equal(focused.verdant.kind, "world_atlas");
  assert.equal(focused.verdant.default_realm, "surface");
  assert.equal(focused.verdant.realms[0].default_view, "verdant");
  assert.equal(focused.underwater.kind, "world_atlas");
  assert.equal(focused.underwater.default_realm, "underwater");
  assert.equal(focused.a3.kind, "world_atlas");
  assert.equal(focused.a3.default_realm, "underwater");
  assert.equal(focused.a3.realms.find((r) => r.id === "underwater").default_view, "a3");
  const hbView = focused.verdant.realms[0].views.find((v) => v.id === "hearthbloom");
  assert.ok(hbView && hbView.vector_map && hbView.vector_map.districts.length === 11, "F-295: hearthbloom forwards vector_map");
  const readJson = (rel) => JSON.parse(readFileSync(path.join(ROOT, rel), "utf8"));
  const step03ByView = Object.fromEntries(Object.values(readJson("content/studio/maps/index.json").continents).map((c) => [c.view_id, c.step0_3]));
  for (const vid of ["hearthbloom", "clockwork", "shattered-halo", "verdant", "frostbound", "embercaldera", "stormtide", "umbral", "astral"]) {
    const sv = focused.verdant.realms[0].views.find((v) => v.id === vid);
    assert.ok(step03ByView[vid], `F-297: ${vid} has a step0-3 file in index.json`);
    const expected = readJson(step03ByView[vid]).schema_version;
    assert.match(expected, /^3\.(0|1)\.0-step0-3(?:-l0)?$/, `F-297: ${vid} on-disk step0-3 schema_version`);
    assert.ok(sv && sv.vector_map && sv.vector_map.schema_version === expected, `F-297: ${vid} forwards step0-3 vector_map (${expected})`);
  }
});

const readRepoJson = (rel) => JSON.parse(readFileSync(path.join(ROOT, rel), "utf8"));
const worldMap = (env = {}) => spawnSync("python3", ["-c",
  "import json; from scripts.atlas_world_web import records; print(json.dumps(records.build_map('world', 'world-history-cradle-of-embers')))"],
  { cwd: ROOT, encoding: "utf8", maxBuffer: 64 << 20, env: { ...process.env, ...env } });

test("F-312: every studio map continent reaches the Game DB world view with step4 routes, step5 art and index counts", () => {
  const index = readRepoJson("content/studio/maps/index.json");
  const onDisk = readdirSync(path.join(ROOT, "content/studio/maps/step0-3"))
    .filter((f) => /^continent-.+-step0-3\.json$/.test(f)).map((f) => f.replace(/-step0-3\.json$/, "")).sort();
  assert.deepEqual(Object.keys(index.continents).sort(), onDisk, "index lists every step0-3 continent on disk");
  assert.ok(onDisk.includes("continent-01-hearthbloom-basin") && onDisk.includes("continent-03-shattered-halo"));

  const r = worldMap();
  assert.equal(r.status, 0, r.stderr);
  const surface = JSON.parse(r.stdout).realms.find((x) => x.id === "surface");
  const step5 = (cid, suffix) => {
    const rel = `content/studio/maps/step5/${cid}-${suffix}.png`;
    return existsSync(path.join(ROOT, rel)) ? rel : null;
  };
  for (const [cid, e] of Object.entries(index.continents)) {
    const v = surface.views.find((x) => x.id === e.view_id);
    assert.ok(v && v.vector_map, `${cid}: Game DB view ${e.view_id} carries a vector_map`);
    assert.equal(v.continent_record, `continent:${cid}`);
    const s03 = readRepoJson(`content/studio/maps/step0-3/${cid}-step0-3.json`);
    const s4Rel = `content/studio/maps/step4/${cid}-step4.json`;
    const s4 = existsSync(path.join(ROOT, s4Rel)) ? readRepoJson(s4Rel) : null;
    assert.equal(e.step4_roads, s4 ? s4Rel : null, `${cid}: step4 on disk is in the index`);
    const disk = {
      districts: s03.districts.length,
      routes: (s4 ? s4.routes : s03.routes || []).length,
      transports: (s03.transports || []).length,
      nodes: s03.nodes.length,
    };
    assert.deepEqual(e.layer_counts, disk, `${cid}: index layer_counts match disk`);
    for (const k of Object.keys(disk)) assert.equal((v.vector_map[k] || []).length, disk[k], `${cid}: payload ${k} matches disk`);
    if (s4) assert.deepEqual(v.vector_map.routes.map((x) => x.id), s4.routes.map((x) => x.id), `${cid}: payload routes are the step4 routes`);
    assert.equal(v.vector_map.underlay_image ?? null, step5(cid, "underlay"), `${cid}: step5 underlay forwarded`);
    assert.equal(v.vector_map.step5_image ?? null, step5(cid, "step5"), `${cid}: step5 art forwarded`);
  }
  const hb = surface.views.find((x) => x.id === "hearthbloom").vector_map;
  assert.ok(!JSON.stringify(hb).includes("hearthbloom-vector"), "no legacy hearthbloom-vector reference in payload");
});

test("F-312: a corrupt or missing manifest-declared map file fails loudly instead of serving a blank map", () => {
  const tmp = mkdtempSync(path.join(os.tmpdir(), "f312-studio-"));
  try {
    const studio = path.join(tmp, "content/studio");
    const maps = path.join(studio, "maps");
    mkdirSync(maps, { recursive: true });
    cpSync(path.join(ROOT, "content/studio/maps/world-godscar-atlas.json"), path.join(maps, "world-godscar-atlas.json"));
    const index = readRepoJson("content/studio/maps/index.json");
    for (const rel of Object.keys(index.files)) {
      mkdirSync(path.dirname(path.join(tmp, rel)), { recursive: true });
      (rel.endsWith(".json") ? cpSync : symlinkSync)(path.join(ROOT, rel), path.join(tmp, rel));
    }
    writeFileSync(path.join(maps, "index.json"), JSON.stringify(index));
    assert.equal(worldMap({ ATLAS_STUDIO_DIR: studio }).status, 0, "intact copy serves");

    const step4 = path.join(tmp, index.continents["continent-02-clockwork-steppe"].step4_roads);
    const step4Bytes = readFileSync(step4);
    writeFileSync(step4, "{not json");
    assert.notEqual(worldMap({ ATLAS_STUDIO_DIR: studio }).status, 0, "corrupt step4 must raise");
    writeFileSync(step4, step4Bytes);

    const underlay = path.join(tmp, index.continents["continent-01-hearthbloom-basin"].step5_underlay);
    rmSync(underlay);
    const noUnderlay = worldMap({ ATLAS_STUDIO_DIR: studio });
    assert.notEqual(noUnderlay.status, 0, "missing step5 underlay must raise");
    assert.match(noUnderlay.stderr, /underlay\.png/);
    symlinkSync(path.join(ROOT, index.continents["continent-01-hearthbloom-basin"].step5_underlay), underlay);
    assert.equal(worldMap({ ATLAS_STUDIO_DIR: studio }).status, 0, "restored copy serves again");

    writeFileSync(path.join(tmp, index.continents["continent-02-clockwork-steppe"].step0_3), "{not json");
    const corrupt = worldMap({ ATLAS_STUDIO_DIR: studio });
    assert.notEqual(corrupt.status, 0, "corrupt step0-3 must raise");
    assert.match(corrupt.stderr, /JSONDecodeError|Expecting/);

    rmSync(path.join(tmp, index.continents["continent-02-clockwork-steppe"].step0_3));
    const missing = worldMap({ ATLAS_STUDIO_DIR: studio });
    assert.notEqual(missing.status, 0, "missing step0-3 must raise");

    rmSync(path.join(maps, "index.json"));
    const noIndex = worldMap({ ATLAS_STUDIO_DIR: studio });
    assert.notEqual(noIndex.status, 0, "missing index.json must raise");
    assert.match(noIndex.stderr, /index\.json/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
