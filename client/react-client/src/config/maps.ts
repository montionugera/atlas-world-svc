import generatedWorldMaps from "../data/generatedWorldMaps.json";

/**
 * Rooms the server-rs gateway accepts via `?map=` (server-rs/src/net/ws.rs) with the
 * world sizes from `MapConfig::load` (server-rs/src/content/map.rs) and the compiled
 * Wealdmarch world regions (`server-rs/src/content/world_regions.rs`).
 */
export interface MapDef {
  id: string;
  label: string;
  width: number;
  height: number;
  /** World units across the camera; omitted = the client default. */
  viewportSize?: number;
  /** "frontier" draws the Millcross world art; "plain" draws only terrain zones and blocks. */
  art: "frontier" | "plain";
}

export const MAPS: readonly MapDef[] = [
  {
    id: "map-for-play",
    label: "Play",
    width: 100,
    height: 100,
    art: "frontier",
  },
  {
    id: "map-for-test-terrain",
    label: "Terrain test",
    width: 100,
    height: 100,
    art: "plain",
  },
  {
    id: "map-for-test-projectile",
    label: "Projectile test",
    width: 100,
    height: 100,
    art: "plain",
  },
  {
    id: "map-for-test-deflect",
    label: "Deflect test",
    width: 10,
    height: 10,
    viewportSize: 10,
    art: "plain",
  },
  {
    id: "map-for-test-large",
    label: "Large test",
    width: 400,
    height: 400,
    art: "plain",
  },
  {
    id: "clover-south-gate",
    label: "Clover South Gate",
    width: 140,
    height: 140,
    art: "plain",
  },
];

/** Generated-world regions derived from `content/maps/*.json` via `generatedWorldMaps.json`. */
export const GENERATED_REGION_MAPS: readonly MapDef[] = Object.values(
  generatedWorldMaps.regions,
).map((region) => ({
  id: region.id,
  label: region.name,
  width: region.width,
  height: region.height,
  art: "plain" as const,
}));

export const ALL_MAPS: readonly MapDef[] = [...MAPS, ...GENERATED_REGION_MAPS];

export const DEFAULT_MAP_ID = MAPS[0].id;

export function mapDef(mapId: string): MapDef {
  return ALL_MAPS.find((m) => m.id === mapId) ?? MAPS[0];
}

/** Room named by the page's `?map=` query, or the default room. */
export function mapIdFromSearch(search: string): string {
  const requested = new URLSearchParams(search).get("map");
  return ALL_MAPS.some((m) => m.id === requested)
    ? (requested as string)
    : DEFAULT_MAP_ID;
}
