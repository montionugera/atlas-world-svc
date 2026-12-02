"""F-237: the `map` block of a district or continent record, computed from studio data.

Pure functions: dicts in, `{"nodes": [...], "edges": [...]}` out. The frontend only draws it.
District nodes sit on integer grid cells (x east, y south); continent nodes use their 0-100 map_position.
"""
from __future__ import annotations

from collections import deque

STEP = {"North": (0, -1), "South": (0, 1), "East": (1, 0), "West": (-1, 0)}
DIRECTIONS = ("North", "South", "East", "West", "Dungeon", "Exit")
KIND = {"town": "town", "hunting_area": "hunting", "dungeon": "dungeon"}
DANGER_GAP = 8


def _level(n: dict):
    lv = n.get("level_range")
    return list(lv) if isinstance(lv, list) and len(lv) == 2 else None


def _place(src, direction, taken):
    x, y = src
    if direction in STEP:
        dx, dy = STEP[direction]
        x, y = x + dx, y + dy
        while (x, y) in taken:  # step further the same way until a free cell
            x, y = x + dx, y + dy
        return x, y
    d = 1  # Dungeon / Exit: nearest free diagonal below the source
    while True:
        for cell in ((src[0] + d, src[1] + d), (src[0] - d, src[1] + d)):
            if cell not in taken:
                return cell
        d += 1


def district_map(nodes: dict, all_nodes: dict, district_names: dict) -> dict | None:
    """nodes: this district's nodes by id. all_nodes: every node by id, for portal targets elsewhere."""
    if not nodes:
        return None
    ids = sorted(nodes)
    start = next((i for i in ids if nodes[i].get("is_starter_town")), None) or \
        next((i for i in ids if nodes[i].get("node_type") == "town"), ids[0])
    pos = {start: (0, 0)}
    taken = {(0, 0)}
    edges: dict[frozenset, dict] = {}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        portals = nodes[cur].get("portals") or {}
        for direction in sorted(portals, key=lambda d: DIRECTIONS.index(d) if d in DIRECTIONS else len(DIRECTIONS)):
            p = portals[direction]
            tgt = (p or {}).get("target_node_id")
            if tgt not in all_nodes or tgt == cur:
                continue
            if tgt not in pos:
                pos[tgt] = _place(pos[cur], direction, taken)
                taken.add(pos[tgt])
                if tgt in nodes:
                    queue.append(tgt)
            e = edges.setdefault(frozenset((cur, tgt)), {"a": cur, "b": tgt, "open": True})
            e["open"] = e["open"] and p.get("gate_state") == "open"
    # shortcut: unreached nodes go in a row below and their own portals are not drawn; upgrade if a district needs it
    row = max(y for _, y in pos.values()) + 1
    for x, i in enumerate(i for i in ids if i not in pos):
        pos[i] = (x, row)
    out_nodes = []
    for i, (x, y) in sorted(pos.items(), key=lambda kv: (kv[1][1], kv[1][0], kv[0])):
        n = all_nodes[i]
        outside = i not in nodes
        label = n.get("name") or i
        if outside:
            label = f"{label} ({district_names.get(n.get('parent_district_id'), n.get('parent_district_id'))})"
            kind = "outside"
        else:
            kind = "unbuilt" if n.get("status") == "mystery" else KIND.get(n.get("node_type"), "hunting")
        out_node = {"id": i, "label": label, "kind": kind, "level": _level(n), "x": x, "y": y, "record": f"node:{i}"}
        role = n.get("gameplay_role")  # F-239: proposed step 4 data, drawn as the sub-label
        if role and not outside:
            out_node["role"] = {"verdict": role.get("verdict"), "chapter": role.get("chapter"), "band": role.get("proposed_level_band")}
        out_nodes.append(out_node)
    out_edges = []
    for e in sorted(edges.values(), key=lambda e: (e["a"], e["b"])):
        a, b = all_nodes[e["a"]], all_nodes[e["b"]]
        la, lb = _level(a), _level(b)
        crosses = (e["a"] in nodes) != (e["b"] in nodes)
        danger = bool(e["open"] and crosses and la and lb and abs(la[0] - lb[0]) >= DANGER_GAP)
        out_edges.append({"a": e["a"], "b": e["b"], "state": "open" if e["open"] else "closed", "danger": danger, "label": ""})
    return {"nodes": out_nodes, "edges": out_edges}


# F-240: where a district's dungeons sit around its town (above it, because the town's name label sits below), in percent of the image width (y is converted to height); at least 5 % so a dungeon never covers the town
DUNGEON_OFFSETS = ((6, -3.5), (-6, -3.5), (0, -8), (0, 8))  


def _painted(cfg: dict, districts: list, dungeons: list, town_names: dict, hunting: list = (),
             links: list = (), transports: list = ()) -> dict:
    ratio = cfg["width"] / cfg["height"]
    anchors = cfg.get("anchors") or {}
    sites = []
    for d in sorted(districts, key=lambda d: d["id"]):
        a = anchors.get(d["id"])
        if a is None:
            continue
        gp = (d.get("geography") or {}).get("gameplay") or {}
        town = town_names.get(d["id"])
        sites.append({"record": f"district:{d['id']}", "label": f"{d['name']} \u00b7 {town}" if town else d["name"],
                      "symbol": "hub" if gp.get("party_hub_role") == "find_party" else "town",
                      "x": a["x"], "y": a["y"], "level": _level(d), "hub": gp.get("party_hub_role"), "status": gp.get("status")})
    taken: dict[str, int] = {}
    for n in sorted(dungeons, key=lambda n: n["id"]):
        role, a = n.get("gameplay_role"), anchors.get(n.get("parent_district_id"))
        if not role or a is None:
            continue
        k = taken.get(n["parent_district_id"], 0)
        taken[n["parent_district_id"]] = k + 1
        dx, dy = DUNGEON_OFFSETS[k % len(DUNGEON_OFFSETS)]
        # dungeon_anchors: a hand-placed spot for a dungeon whose default offset lands on a neighbour's label
        o = (cfg.get("dungeon_anchors") or {}).get(n["id"]) or {"x": a["x"] + dx, "y": a["y"] + dy * ratio}
        sites.append({"record": f"node:{n['id']}", "label": n.get("name") or n["id"], "symbol": role.get("verdict"),
                      "x": round(o["x"], 2), "y": round(o["y"], 2), "level": _level(n), "hub": None,
                      "status": role.get("status")})
    h_anchors = cfg.get("hunting_anchors") or {}
    for n in sorted(hunting, key=lambda n: n["id"]):
        o = h_anchors.get(n["id"])
        if o is None:
            continue
        sites.append({"record": f"node:{n['id']}", "label": n.get("name") or n["id"], "symbol": "hunting_area",
                      "x": round(o["x"], 2), "y": round(o["y"], 2), "level": _level(n), "hub": None,
                      "status": "applied"})
    routes = []
    for l in links:
        aa, ab = anchors.get(l.get("a")), anchors.get(l.get("b"))
        if aa and ab and "x" in aa and "y" in aa and "x" in ab and "y" in ab:
            gw = l.get("gateway") if isinstance(l.get("gateway"), dict) else {}
            routes.append({"kind": "district", "priority": l.get("priority") or "P1",
                           "ax": aa["x"], "ay": aa["y"], "bx": ab["x"], "by": ab["y"],
                           "label": gw.get("name") or l.get("label") or l.get("name") or ""})
    for t in transports:
        aa, ab = anchors.get(t.get("a")), anchors.get(t.get("b"))
        if aa and ab and "x" in aa and "y" in aa and "x" in ab and "y" in ab:
            routes.append({"kind": "transport", "mode": t.get("mode") or "caravan",
                           "ax": aa["x"], "ay": aa["y"], "bx": ab["x"], "by": ab["y"],
                           "label": t.get("mode") or "transport"})
    return {"image": cfg["image"], "width": cfg["width"], "height": cfg["height"],
            "symbols": cfg.get("symbols") or {}, "markers": sites, "routes": routes}


def continent_map(districts: list, links: list, town_names: dict, painted: dict | None = None,
                  dungeons: list = (), hunting: list = (), transports: list = ()) -> dict | None:
    nodes = []
    for d in sorted(districts, key=lambda d: d["id"]):
        p = (d.get("geography") or {}).get("map_position")
        if not isinstance(p, dict) or "x" not in p or "y" not in p:
            continue
        town = town_names.get(d["id"])
        nodes.append({"id": d["id"], "label": f"{d['name']} · {town}" if town else d["name"], "kind": "district",
                      "level": _level(d), "x": p["x"], "y": p["y"], "record": f"district:{d['id']}",
                      "hub": ((d["geography"].get("gameplay") or {}).get("party_hub_role"))})
    if not nodes:
        return None
    have = {n["id"] for n in nodes}
    edges = [{"a": l["a"], "b": l["b"], "state": "open" if l.get("priority") == "built" else "closed",
              "danger": False, "label": l.get("priority") or ""}
             for l in links if l.get("a") in have and l.get("b") in have]
    out = {"nodes": nodes, "edges": edges}
    if painted:  # F-240: painted base map + markers; continents without a painted file return what they always did
        out["painted"] = _painted(painted, districts, list(dungeons), town_names, list(hunting), links, transports)
    return out


def world_map(cfg: dict) -> dict | None:
    """F-260: Living Godscar Atlas — continuous pan/zoom 7-continent + 4 vertical multi-floor realm payload."""
    if not isinstance(cfg, dict) or not cfg.get("realms"):
        return None
    realms = []
    for r in cfg.get("realms") or []:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        views = []
        for v in r.get("views") or []:
            if not isinstance(v, dict) or not v.get("id") or not (v.get("image") or v.get("vector_map")):
                continue
            views.append({
                "id": v["id"],
                "label": v.get("label") or v["id"],
                "subtitle": v.get("subtitle") or "",
                "image": v.get("image") or None,
                "width": int(v.get("width") or 1672),
                "height": int(v.get("height") or 941),
                "is_overview": bool(v.get("is_overview")),
                "parent_view": v.get("parent_view") or None,
                "continent_record": v.get("continent_record") or None,
                "routes": v.get("routes") or [],
                "zones": v.get("zones") or [],
                "markers": v.get("markers") or [],
                "vector_map": v.get("vector_map") or None,
                "evidence": v.get("evidence"),
            })
        if views:
            realms.append({
                "id": r["id"],
                "label": r.get("label") or r["id"],
                "default_view": r.get("default_view") or views[0]["id"],
                "views": views,
            })
    if not realms:
        return None
    return {
        "kind": "world_atlas",
        "title": cfg.get("title") or "Living Godscar Atlas",
        "default_realm": cfg.get("default_realm") or realms[0]["id"],
        "realms": realms,
        "evidenceRegistry": cfg.get("evidenceRegistry") or {},
    }


_VERTICAL_REALM_BY_CONTINENT = {
    "continent-10-abyssal-underwater": "underwater",
    "continent-11-buried-maw-underearth": "underearth",
    "continent-12-astral-sky-tower": "sky_tower",
    "continent-13-pale-crossing-death-realm": "death_realm",
}


def focused_world_map(cfg: dict, kind: str, id_: str) -> dict | None:
    """F-273: Return the Living Godscar Open Map pre-focused on a specific continent or vertical-realm floor."""
    base = world_map(cfg)
    if not base:
        return None
    target_key = f"{kind}:{id_}"
    # 1. Exact view match via continent_record (surface continents + vertical realm floor districts)
    for r in base["realms"]:
        for v in r["views"]:
            if v.get("continent_record") == target_key:
                base["default_realm"] = r["id"]
                r["default_view"] = v["id"]
                return base
    # 2. Vertical realm continent match -> open on that realm's Floor 1
    if kind == "continent" and id_ in _VERTICAL_REALM_BY_CONTINENT:
        want_realm = _VERTICAL_REALM_BY_CONTINENT[id_]
        for r in base["realms"]:
            if r["id"] == want_realm:
                base["default_realm"] = r["id"]
                return base
    return None
