# Continent 01 (Hearthbloom Basin): master-map inputs

The master-map compiler reads this folder and writes the compiled map, `content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json`, which must validate against `content/schemas/world-master-map.schema.json`. Edit the files here. Never hand-edit the compiled map.

| File | Holds |
|---|---|
| `size-classes.json` | `size_classes` (footprint across, metres) and `road_tiers` (width and max grade per tier) from master plan §4.3. The compiler copies `size_classes` verbatim into the compiled map. |
| `edit-ops.json` | The ordered list of edit-op patches applied after the seed import. Starts empty. |
| `f439-west-shore-edit-ops.json` | F-439 Maro Bell v3 west shore, applied after `wave6-edit-ops.json`: lake headland trim, `islands[1]` islet (`set_lake_islands`, pending in the atlas-map-forge compiler), kiln cellar pocket at the Forge, `gate-west-water` as a 12 m lake bridge. |

## Canonical JSON (MM-K01)

Every JSON file here, and the compiled map, is written as:

```python
json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
```

UTF-8 without BOM, LF line endings, one trailing newline. Recompiling from the same inputs must reproduce the compiled map byte for byte, so a file that is not in this form is a defect even if it parses.

The owner sign-off embedded in a locked map (`lock.owner_signoff.master_map_sha256`) hashes the canonical bytes of the map with `lock` set to `{"owner_signoff": null, "state": "review", "tag": null}`, so a sign-off can name the map it approved without hashing itself.

## Edit-op patches

- `ops` is append-only and applied in array order. Never reorder or rewrite an applied op; undo it with a new op.
- Every op targets features by their stable `id`. Coordinates are metres in the master-map frame (origin NW, `+x` east, `+y` south).
- Patches come from the Inspector's patch export or an authoring agent and land by reviewed PR.
- The compiler records the sha256 of each edit-op file's canonical bytes, in the order applied, in the compiled map's `lineage.edit_ops_sha256` (today one entry: this file).
- The op vocabulary is not frozen yet. It is defined with the compiler in Wave 2B, and `schema_version` (`1.0.0-world-master-map-ops`) is bumped when it is.
