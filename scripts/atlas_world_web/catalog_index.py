"""Index layer of the derived game DB (F-216 S1): one row per game record, the links between
records, tags, and a full-text table. Filled last, from the studio files and from tables the
builder has already written. Nothing here reads a table it does not name below."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from . import evidence, work_and_assets


class CatalogIndexError(Exception):
    """A studio file, a reference or a hand tag is wrong. The message is what the owner reads."""


SCHEMA = """
CREATE TABLE records (
  kind TEXT NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
  concept TEXT NOT NULL CHECK (concept IN ('studio', 'legacy')),
  source_file TEXT NOT NULL DEFAULT '', view_url TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (kind, id));
CREATE TABLE links (
  from_kind TEXT NOT NULL, from_id TEXT NOT NULL, relation TEXT NOT NULL,
  to_kind TEXT NOT NULL, to_id TEXT NOT NULL,
  PRIMARY KEY (from_kind, from_id, relation, to_kind, to_id));
CREATE INDEX links_to ON links (to_kind, to_id);
CREATE TABLE record_tags (kind TEXT NOT NULL, id TEXT NOT NULL, tag TEXT NOT NULL, PRIMARY KEY (kind, id, tag));
CREATE TABLE backlog_features (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, from_idea TEXT, status TEXT NOT NULL,
  release_version TEXT, in_active_release INTEGER NOT NULL DEFAULT 0, claimed_by TEXT,
  created_at TEXT, claimed_at TEXT, shipped_at TEXT, promoted_at TEXT, shipped_sha TEXT,
  raw_json TEXT NOT NULL);
CREATE TABLE asset_3d_provenance (
  id TEXT PRIMARY KEY, label TEXT NOT NULL, path TEXT NOT NULL, res_path TEXT NOT NULL,
  asset_url TEXT NOT NULL, category TEXT NOT NULL, bytes INTEGER NOT NULL,
  provenance_status TEXT NOT NULL, kind TEXT, source TEXT, license TEXT, tier TEXT,
  has_import INTEGER NOT NULL DEFAULT 0, bytes_ok INTEGER,
  manifest_entries_json TEXT NOT NULL, budget_json TEXT, raw_json TEXT NOT NULL);
CREATE TABLE evidence_files (path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, mtime_ns INTEGER NOT NULL);
CREATE VIRTUAL TABLE records_fts USING fts5(kind UNINDEXED, id UNINDEXED, concept UNINDEXED, title, summary, tags);
"""

# (kind, concept, "SELECT id, title, summary FROM <table the builder already filled>", view_url)
# view_url may use {id}. Tab ids are the item ids in NAV_GROUPS (02_state_and_composable_layers.js).
def _joined(*parts: str) -> str:
    """SQL: the non-empty parts joined with ' · ', no dangling separator (F-231 canon summaries)."""
    return "substr(" + " || ".join(f"coalesce(' · ' || nullif({p}, ''), '')" for p in parts) + ", 4)"


def _jx(key: str) -> str:
    return f"json_extract(raw_json, '$.{key}')"


_REGION_KIND = f"replace({_jx('kind')}, '_', ' ')"
_REGION_CHAPTER = f"'Chapter ' || {_jx('chapter')}"

# Canon records carry their content in the summary so search finds a tagline or a rule (F-231).
_CANON_SUMMARY = (
    "CASE kind "
    f"WHEN 'town' THEN {_joined(_jx('tagline'), _jx('role'), 'status')} "
    f"WHEN 'npc' THEN {_joined(_jx('role'), 'parent_id', 'status')} "
    f"WHEN 'world_rule' THEN {_joined(_jx('text'), 'status')} "
    f"WHEN 'region' THEN {_joined(_REGION_KIND, _REGION_CHAPTER, 'status')} "
    "ELSE kind END"
)
_RACE_SUMMARY = _joined(_jx("theme"), f"'Motive: ' || {_jx('hook.motive')}")

TABLE_KINDS = [
    ("map", "studio", "SELECT id, name, biome || ' · levels ' || level_min || '-' || level_max FROM maps", "/?tab=maps&focus={id}"),
    ("mob", "studio", "SELECT id, name, 'Level ' || level || ' · ' || element || ' · ' || race FROM mobs", "/?tab=mobs&mob={id}"),
    ("item", "studio", "SELECT id, name, kind FROM items", "/?tab=gear&focus={id}"),
    ("card", "studio", "SELECT id, name, 'Card · ' || slot FROM cards", "/?tab=gear&focus={id}"),
    ("job", "studio", "SELECT id, name, 'Tier ' || tier FROM jobs", "/?tab=jobs&focus={id}"),
    ("skill", "studio", "SELECT id, name, 'Max level ' || max_level FROM skills", "/?tab=jobs&focus={id}"),
    ("quest", "studio", "SELECT id, title, category FROM quest_board", "/?tab=quests&focus={id}"),
    ("race", "studio", f"SELECT id, name, coalesce({_RACE_SUMMARY}, 'Race') FROM canon_entries WHERE kind = 'race'", "/?tab=races"),
    ("canon", "studio", f"SELECT kind || ':' || id, name, {_CANON_SUMMARY} FROM canon_entries WHERE kind NOT IN ('race', 'retired_name')", "/?tab=lore"),
    ("canon", "legacy", "SELECT kind || ':' || id, name, 'Retired name' FROM canon_entries WHERE kind = 'retired_name'", "/?tab=lore"),
    ("decision", "studio", "SELECT id, id, text FROM canon_decisions", "/?tab=lore"),
    # an index item marked "concept": "legacy" is an old design: out of search unless "Include archive"
    ("concept_art", "studio", "SELECT id, title, caption FROM concept_art WHERE json_extract(raw_json, '$.concept') IS NOT 'legacy'", "/?tab=concept-arts&focus={id}"),
    ("concept_art", "legacy", "SELECT id, title, caption FROM concept_art WHERE json_extract(raw_json, '$.concept') IS 'legacy'", "/?tab=concept-arts&focus={id}"),
    ("bestiary", "legacy", "SELECT id, name, lore FROM world_bestiary", "/?tab=bestiary&focus={id}"),
    ("dungeon", "legacy", "SELECT id, title, lore_note FROM world_dungeons", "/?tab=dungeons&focus={id}"),
    ("legacy_continent", "legacy", "SELECT id, title, structural_idea FROM world_continents", "/?tab=world"),
    ("place", "legacy", "SELECT id, title, why_or_note FROM world_places", "/?tab=world"),
    ("zone", "legacy", "SELECT id, id, reason_to_go FROM world_zones", "/?tab=world"),
    ("spine_node", "legacy", "SELECT id, title, lore_reason FROM spine_nodes", "/?tab=world"),
    ("story", "legacy", "SELECT id, title, summary FROM story_nodes", "/?tab=story&focus={id}"),
]


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CatalogIndexError(f"cannot parse {path}: {exc}") from None


def _levels(pair) -> list[str]:
    return [f"levels-{pair[0]}-{pair[1]}"] if isinstance(pair, list) and len(pair) == 2 else []


def build_index(conn: sqlite3.Connection, root: Path, studio_dir: Path, manifest_path: Path, tags_path: Path,
                sources: dict | None = None) -> None:
    """sources: catalog kind -> one repo-relative file for every row, or {id: file} (F-314)."""
    conn.executescript(SCHEMA)
    rel = lambda p: Path(os.path.relpath(p, root)).as_posix()
    sources = sources or {}
    recs: list[tuple] = []   # (kind, id, title, summary, concept, source_file, view_url)
    tags: list[tuple] = []   # (kind, id, tag)
    refs: list[tuple] = []   # (from_kind, from_id, relation, to_kind, to_id)
    seen_connects: set[frozenset[str]] = set()

    def tag(kind: str, id_: str, *values) -> None:
        tags.extend((kind, id_, str(v)) for v in values if v)

    whc_path = studio_dir / "world_history_and_concept.json"
    whc_id = None
    if whc_path.exists():
        whc = _load(whc_path)
        whc_id = whc.get("id")
        if whc_id:
            recs.append(("world", whc_id, whc.get("name", whc_id), whc.get("core_rationale", ""), "studio", rel(whc_path), "/?tab=world"))
            tag("world", whc_id, whc.get("status"), "living-godscar-atlas")
    for p in sorted((studio_dir / "continents").rglob("*.json")):
        d = _load(p)
        links, legacy = d.get("district_links") or [], d.get("legacy_portals") or []  # F-233, F-235
        count = lambda items, key, order: ", ".join(f"{v} {sum(1 for x in items if x.get(key) == v)}" for v in order)
        extra = [f"Routes by priority: {count(links, 'priority', ('P0', 'P1', 'P2', 'built'))}." if links else "",
                 f"Legacy portals by ruling: {count(legacy, 'ruling', ('remove', 'becomes_transport', 'keep'))}." if legacy else ""]
        recs.append(("continent", d["id"], d["name"], " ".join(x for x in [d.get("core_rationale", ""), *extra] if x), "studio", rel(p), f"/?tab=world&continent={d['id']}"))
        tag("continent", d["id"], d.get("status"))
        if whc_id:
            refs.append(("continent", d["id"], "Part of", "world", whc_id))
        for l in links:
            refs.append(("district", l["a"], "Route to", "district", l["b"]))
        for l in d.get("transport_links") or []:
            refs.append(("district", l["a"], "Transport to", "district", l["b"]))
    for p in sorted((studio_dir / "districts").rglob("*.json")):
        d = _load(p)
        cid = d.get("parent_continent_id", "")
        geo = d.get("geography") or {}
        bands = geo.get("encounter_bands") or {}
        main = bands.get("main") or []
        start = bands.get("starter")
        band_text = " · ".join(x for x in (
            f"starter {'safe' if start == 'safe' else f'{start[0]}-{start[1]}'}" if start else "",
            f"main {main[0]}-{main[1]}" if len(main) == 2 else "") if x)
        summary = " ".join(x for x in (d.get("core_rationale", ""), geo.get("biome", ""), band_text) if x)
        recs.append(("district", d["id"], d["name"], summary, "studio", rel(p),
                     f"/?tab=world&continent={cid}&district={d['id']}"))
        tag("district", d["id"], d.get("status"), cid, *_levels(d.get("level_range")),
            geo.get("terrain_group"), (geo.get("climate") or {}).get("temperature"),
            f"main-{main[0]}-{main[1]}" if len(main) == 2 else "")
        refs.append(("district", d["id"], "Part of", "continent", cid))
        for e in d.get("portal_edges") or []:
            u, v = e["from_node_id"], e["to_node_id"]
            pair = frozenset((u, v))
            if pair not in seen_connects:
                seen_connects.add(pair)
                refs.append(("node", u, "Connects to", "node", v))
    for p in sorted((studio_dir / "nodes").rglob("*.json")):
        d = _load(p)
        cid, did = d.get("parent_continent_id", ""), d.get("parent_district_id", "")
        recs.append(("node", d["id"], d["name"], d.get("core_rationale", ""), "studio", rel(p),
                     f"/?tab=world&continent={cid}&district={did}&node={d['id']}"))
        tag("node", d["id"], d.get("status"), d.get("node_type"), cid, *_levels(d.get("level_range")))
        refs.append(("node", d["id"], "Part of", "district", did))
        if d.get("map_id"):
            refs.append(("node", d["id"], "Map", "studio_map", d["map_id"]))
        for pv in (d.get("portals") or {}).values():
            if not isinstance(pv, dict) or pv.get("gate_state") != "open":
                continue
            tgt = pv.get("target_node_id")
            if not tgt or tgt == d["id"]:
                continue
            pair = frozenset((d["id"], tgt))
            if pair not in seen_connects:
                seen_connects.add(pair)
                refs.append(("node", d["id"], "Connects to", "node", tgt))
    for m in _load(manifest_path).get("playableMaps", []):
        lv = m.get("levelRange") or []
        summary = m.get("nodeType", "") + (f" · levels {lv[0]}-{lv[1]}" if len(lv) == 2 else "")
        recs.append(("studio_map", m["mapId"], m["name"], summary, "studio", rel(manifest_path),
                     f"/?tab=studio&perspective=town-or-hunting-area&continent={m.get('continentId', '')}&district={m.get('districtId', '')}&node={m['nodeId']}"))
        tag("studio_map", m["mapId"], m.get("status"), m.get("nodeType"), m.get("continentId"), *_levels(lv))
        refs.append(("studio_map", m["mapId"], "Part of", "node", m["nodeId"]))
    for p in sorted((studio_dir / "maps").glob("*.png")):
        recs.append(("map_plate", p.stem, p.stem.replace("_", " "), "Map plate image", "studio", rel(p), f"/studio-maps/{p.name}"))

    # Backlog F-* features & active release discoverability
    features = work_and_assets.load_backlog_features(root)
    feature_rows = []
    for f in features:
        parts = [
            f["status"],
            f"release {f['releaseVersion']}" if f.get("releaseVersion") else "",
            f"idea {f['fromIdea']}" if f.get("fromIdea") else "",
            f"claimed by {f['claimedBy']}" if f.get("claimedBy") and f["status"] == "claimed" else "",
        ]
        summary = " · ".join(p for p in parts if p)
        recs.append(("feature", f["id"], f"{f['id']} — {f['title']}", summary, "studio",
                     ".claude/refined_backlog/_catalog.json", f"/?tab=docs&focus={f['id']}"))
        tag("feature", f["id"], f["status"],
            f"release-{f['releaseVersion']}" if f.get("releaseVersion") else "",
            f.get("fromIdea"), "active-release" if f.get("inActiveRelease") else "")
        feature_rows.append((
            f["id"], f["title"], f.get("fromIdea"), f["status"], f.get("releaseVersion"),
            1 if f.get("inActiveRelease") else 0, f.get("claimedBy"), f.get("createdAt"),
            f.get("claimedAt"), f.get("shippedAt"), f.get("promotedAt"), f.get("shippedSha"),
            json.dumps(f),
        ))
    if feature_rows:
        conn.executemany(
            "INSERT INTO backlog_features VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            feature_rows,
        )

    # 3D .glb asset provenance (on-disk files mapped to manifests + forge budgets)
    glb_assets, _missing_ext, _budgets = work_and_assets.load_glb_provenance(root)
    glb_rows = []
    for a in glb_assets:
        kb = max(1, round(a["bytes"] / 1024))
        parts = [
            a["category"],
            a["provenanceStatus"].replace("_", " "),
            "/".join(x for x in (a.get("source"), a.get("tier")) if x),
            a.get("kind") or "",
            f"{kb} KB",
        ]
        summary = " · ".join(p for p in parts if p)
        recs.append(("asset_3d", a["id"], a["label"], summary, "studio", a["path"], f"/?tab=assets&focus={a['id']}"))
        tag("asset_3d", a["id"], a["category"], a["provenanceStatus"], a.get("kind"),
            a.get("source"), a.get("tier"), a.get("license"),
            "has-import" if a["hasImport"] else "missing-import",
            "over-byte-budget" if a["bytesOk"] is False else "")
        glb_rows.append((
            a["id"], a["label"], a["path"], a["resPath"], a["assetUrl"], a["category"],
            a["bytes"], a["provenanceStatus"], a.get("kind"), a.get("source"),
            a.get("license"), a.get("tier"), 1 if a["hasImport"] else 0,
            None if a["bytesOk"] is None else (1 if a["bytesOk"] else 0),
            json.dumps(a["manifestEntries"]),
            json.dumps(a["budget"]) if a.get("budget") is not None else None,
            json.dumps(a),
        ))
    if glb_rows:
        conn.executemany(
            "INSERT INTO asset_3d_provenance VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            glb_rows,
        )

    for kind, concept, select, url in TABLE_KINDS:
        src = sources.get(kind)
        for id_, title, summary in conn.execute(select):
            file = src.get(str(id_), "") if isinstance(src, dict) else (src or "")
            recs.append((kind, str(id_), title or str(id_), summary or "", concept, file, url.format(id=id_)))
    for kind, id_ in conn.execute("SELECT 'map', id FROM maps"):
        tag(kind, id_, "unbound-to-studio-world")
    refs.extend(("mob", m, "Drops", "item", i) for m, i in conn.execute("SELECT mob_id, item_id FROM mob_drops"))

    # canon links (F-231): race -> home town, npc -> town, town -> studio node
    refs.extend(("race", r, "Home town", "canon", f"town:{t}") for r, t in conn.execute(
        "SELECT r.id, t.id FROM canon_entries r JOIN canon_entries t ON t.kind = 'town' AND json_extract(t.raw_json, '$.race') = r.id WHERE r.kind = 'race'"))
    refs.extend(("canon", f"npc:{n}", "Lives in", "canon", f"town:{t}") for n, t in conn.execute(
        "SELECT n.id, t.id FROM canon_entries n JOIN canon_entries t ON t.kind = 'town' AND t.name = n.parent_id WHERE n.kind = 'npc'"))
    refs.extend(("canon", f"town:{t}", "Studio node", "node", n) for t, n in conn.execute(
        "SELECT id, json_extract(raw_json, '$.studio_node_id') FROM canon_entries WHERE kind = 'town' AND json_extract(raw_json, '$.studio_node_id') IS NOT NULL"))

    # F-314: every record names the file it came from, and that file is hashed once here.
    bad_src = sorted({f"{r[0]}:{r[1]} -> {r[5]!r}" for r in recs
                      if not r[5] or r[5].startswith(("/", "build/")) or not (root / r[5]).is_file()})
    if bad_src:
        raise CatalogIndexError(f"{len(bad_src)} record(s) without a real source_file:\n" + "\n".join(bad_src[:20]))
    conn.executemany("INSERT INTO evidence_files VALUES (?, ?, ?, ?)",
                     [evidence.file_row(f, root) for f in sorted({r[5] for r in recs})])
    conn.executemany("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?)", recs)
    have = {(r[0], r[1]) for r in recs}
    for kind, id_, *_rest, concept, _src, _url in recs:
        tag(kind, id_, kind, concept)

    # Every reference in S1 joins two studio records, so one that does not resolve fails the build (R3f).
    bad = [r for r in refs if (r[0], r[1]) not in have or (r[3], r[4]) not in have]
    relations = sorted({r[2] for r in refs})
    print("[catalog_db] links: " + ", ".join(
        f"{name}={sum(1 for r in refs if r[2] == name)} (unresolved {sum(1 for r in bad if r[2] == name)})" for name in relations))
    if bad:
        raise CatalogIndexError("unresolved references:\n" + "\n".join(f"{r[0]}:{r[1]} -> {r[2]} -> {r[4]}" for r in bad))
    conn.executemany("INSERT OR IGNORE INTO links VALUES (?, ?, ?, ?, ?)", refs)

    if tags_path.exists():
        for key, values in _load(tags_path).items():
            kind, _, id_ = key.partition(":")
            if (kind, id_) not in have:
                raise CatalogIndexError(f"{tags_path}: no such record: {key}")
            tag(kind, id_, *values)
    conn.executemany("INSERT OR IGNORE INTO record_tags VALUES (?, ?, ?)", tags)
    conn.execute(
        "INSERT INTO records_fts (kind, id, concept, title, summary, tags) "
        "SELECT r.kind, r.id, r.concept, r.title, r.summary, "
        "COALESCE((SELECT group_concat(t.tag, ' ') FROM record_tags t WHERE t.kind = r.kind AND t.id = r.id), '') "
        "FROM records r")
