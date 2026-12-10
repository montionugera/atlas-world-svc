use bevy_ecs::prelude::*;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

pub const SPAWN_AREAS_JSON: &str = include_str!("../../../content/generated/spawn-areas.json");
pub const TOWN_MILLCROSS_JSON: &str = include_str!("../../../content/towns/town-millcross.json");
pub const FREJA_SOUTH_GATE_JSON: &str = include_str!("../../../content/maps/freja-south-gate.json");
pub const CLOVER_SOUTH_GATE_JSON: &str =
    include_str!("../../../content/maps/clover-south-gate.json");

// F-185 unit contract: 1 game unit = 1 m for every length, position and speed in this crate
// (`docs/unit-contract.md`). `coord_scale` is 1.0; map JSON in `content/maps` is metres
// F-185 Phase 2 (all committed maps carry `"unitContract": "metres-v1"`).

/// Maximum walkable terrain slope angle in degrees (35°).
/// Slopes steeper than 38° act as impassable cliff walls that slide movement along the contour tangent.
pub const MAX_WALKABLE_SLOPE_DEG: f32 = 35.0;

/// Every room the server runs. `ROOM_IDS[0]` is where unknown or missing ids land.
pub const ROOM_IDS: [&str; 6] = [
    "map-for-play",
    "map-for-test-projectile",
    "map-for-test-deflect",
    "map-for-test-terrain",
    "map-for-test-large",
    "clover-south-gate",
];

/// The room a requested map id joins.
pub fn room_id_for(requested: &str) -> &'static str {
    ROOM_IDS
        .iter()
        .copied()
        .find(|id| *id == requested)
        .unwrap_or(ROOM_IDS[0])
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MapSpawnArea {
    pub id: String,
    pub x: f32,
    pub y: f32,
    pub width: f32,
    pub height: f32,
    #[serde(alias = "mobType")]
    pub mob_type: String,
    pub count: usize,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StaticObstacle {
    pub id: String,
    pub min_x: f32,
    pub min_y: f32,
    pub max_x: f32,
    pub max_y: f32,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct HeightTerrace {
    pub id: String,
    pub x: f32,
    pub z: f32,
    pub radius: f32,
    pub height: f32,
    #[serde(default = "default_terrace_falloff")]
    pub falloff: f32,
}

fn default_terrace_falloff() -> f32 {
    0.45
}

fn default_terrain_amplitude() -> f32 {
    1.0
}

#[derive(Resource, Debug, Clone, Default)]
pub struct StaticObstacles {
    pub obstacles: Vec<StaticObstacle>,
}

/// Ground types a map can be painted with. Each scales voluntary movement speed.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum TerrainType {
    Road,
    Grass,
    Forest,
    Sand,
    Ice,
    Mud,
}

impl TerrainType {
    pub const ALL: [TerrainType; 6] = [
        TerrainType::Road,
        TerrainType::Grass,
        TerrainType::Forest,
        TerrainType::Sand,
        TerrainType::Ice,
        TerrainType::Mud,
    ];

    /// Multiplier on voluntary movement speed (walking, chasing, wandering). Dash and
    /// knockback impulses are not scaled.
    pub fn speed_multiplier(self) -> f32 {
        match self {
            TerrainType::Road => 1.3,
            TerrainType::Grass => 1.0,
            TerrainType::Forest => 0.8,
            TerrainType::Sand => 0.7,
            TerrainType::Ice => 0.6,
            TerrainType::Mud => 0.5,
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct TerrainZone {
    pub terrain: TerrainType,
    pub min_x: f32,
    pub min_y: f32,
    pub max_x: f32,
    pub max_y: f32,
}

impl TerrainZone {
    fn rect(terrain: TerrainType, x: f32, y: f32, width: f32, height: f32) -> Self {
        Self {
            terrain,
            min_x: x,
            min_y: y,
            max_x: x + width,
            max_y: y + height,
        }
    }
}

/// Terrain zones of the room's map. Later zones paint over earlier ones (same as the
/// client's draw order); ground not covered by any zone is `Grass`.
#[derive(Resource, Debug, Clone, Default)]
pub struct TerrainZones {
    pub zones: Vec<TerrainZone>,
}

impl TerrainZones {
    pub fn terrain_at(&self, x: f32, y: f32) -> TerrainType {
        self.zones
            .iter()
            .rev()
            .find(|z| x >= z.min_x && x < z.max_x && y >= z.min_y && y < z.max_y)
            .map_or(TerrainType::Grass, |z| z.terrain)
    }

    pub fn speed_multiplier_at(&self, x: f32, y: f32) -> f32 {
        self.terrain_at(x, y).speed_multiplier()
    }
}

/// `ALHG` v1 baked heightgrid, the shared terrain SSoT; `game-client/src/World/BakedHeightGrid.cs`
/// reads the same bytes and samples with the same float math.
#[derive(Debug, Clone, PartialEq)]
pub struct BakedHeightGrid {
    pub x0: f32,
    pub z0: f32,
    pub cell: f32,
    pub nx: usize,
    pub nz: usize,
    heights: Vec<f32>,
}

const ALHG_HEADER_LEN: usize = 28;

impl BakedHeightGrid {
    /// Parses and validates an `ALHG` v1 buffer; any malformed input is an error, never a default.
    pub fn from_bytes(bytes: &[u8]) -> Result<Self, String> {
        if bytes.len() < ALHG_HEADER_LEN {
            return Err(format!("truncated header ({} bytes)", bytes.len()));
        }
        if &bytes[0..4] != b"ALHG" {
            return Err("bad magic (expected ALHG)".into());
        }
        let word = |o: usize| -> [u8; 4] { [bytes[o], bytes[o + 1], bytes[o + 2], bytes[o + 3]] };
        let version = u16::from_le_bytes([bytes[4], bytes[5]]);
        let flags = u16::from_le_bytes([bytes[6], bytes[7]]);
        if version != 1 {
            return Err(format!("unsupported version {version}"));
        }
        if flags != 0 {
            return Err(format!("unsupported flags {flags}"));
        }
        let (x0, z0, cell) = (
            f32::from_le_bytes(word(8)),
            f32::from_le_bytes(word(12)),
            f32::from_le_bytes(word(16)),
        );
        if !x0.is_finite() || !z0.is_finite() || !cell.is_finite() || cell <= 0.0 {
            return Err(format!("invalid origin/cell x0={x0} z0={z0} cell={cell}"));
        }
        let nx = u32::from_le_bytes(word(20)) as usize;
        let nz = u32::from_le_bytes(word(24)) as usize;
        if nx < 2 || nz < 2 {
            return Err(format!("grid must be at least 2x2, got {nx}x{nz}"));
        }
        let expected = nx
            .checked_mul(nz)
            .and_then(|n| n.checked_mul(4))
            .and_then(|n| n.checked_add(ALHG_HEADER_LEN))
            .ok_or_else(|| format!("grid {nx}x{nz} overflows"))?;
        if bytes.len() != expected {
            return Err(format!(
                "byte length {} != expected {expected} for {nx}x{nz}",
                bytes.len()
            ));
        }
        let heights: Vec<f32> = bytes[ALHG_HEADER_LEN..]
            .chunks_exact(4)
            .map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]]))
            .collect();
        if let Some(i) = heights.iter().position(|h| !h.is_finite()) {
            return Err(format!("non-finite height at index {i}"));
        }
        Ok(Self {
            x0,
            z0,
            cell,
            nx,
            nz,
            heights,
        })
    }

    /// Loads a repo-relative heightmap, trying `.`, `..` and the crate's parent (repo root) in turn.
    pub fn load(path: &str) -> Result<Self, String> {
        let candidates = [
            PathBuf::from(".").join(path),
            PathBuf::from("..").join(path),
            Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join(path),
        ];
        let found = candidates
            .iter()
            .find(|p| p.is_file())
            .ok_or_else(|| format!("heightmap '{path}' not found (tried {candidates:?})"))?;
        let bytes = std::fs::read(found).map_err(|e| format!("{}: {e}", found.display()))?;
        Self::from_bytes(&bytes).map_err(|e| format!("{}: {e}", found.display()))
    }

    /// Barycentric height on the grid's `u + v <= 1` triangle split, clamped to the grid edge.
    pub fn sample(&self, wx: f32, wz: f32) -> f32 {
        let fx = ((wx - self.x0) / self.cell).clamp(0.0, (self.nx - 1) as f32);
        let fz = ((wz - self.z0) / self.cell).clamp(0.0, (self.nz - 1) as f32);
        let ix = (fx.floor() as usize).min(self.nx - 2);
        let iz = (fz.floor() as usize).min(self.nz - 2);
        let u = fx - ix as f32;
        let v = fz - iz as f32;
        let row0 = iz * self.nx + ix;
        let row1 = row0 + self.nx;
        let (h00, h10, h01, h11) = (
            self.heights[row0],
            self.heights[row0 + 1],
            self.heights[row1],
            self.heights[row1 + 1],
        );
        if u + v <= 1.0 {
            h00 + u * (h10 - h00) + v * (h01 - h00)
        } else {
            h11 + (1.0 - u) * (h01 - h11) + (1.0 - v) * (h10 - h11)
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
pub enum Ascend {
    #[serde(rename = "+X")]
    PosX,
    #[serde(rename = "-X")]
    NegX,
    #[serde(rename = "+Z")]
    PosZ,
    #[serde(rename = "-Z")]
    NegZ,
}

#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct SurfaceRect {
    #[serde(rename = "minX")]
    pub min_x: f32,
    #[serde(rename = "minZ")]
    pub min_z: f32,
    #[serde(rename = "maxX")]
    pub max_x: f32,
    #[serde(rename = "maxZ")]
    pub max_z: f32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum SurfaceProfile {
    Flat,
    Steps,
}

/// Analytic bridge/stair/terrace floor in world metres; mirrored by the C# `SampleWalkableHeight`.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct WalkableSurface {
    pub id: String,
    pub kind: String,
    #[serde(rename = "placementId")]
    pub placement_id: String,
    pub rect: SurfaceRect,
    pub profile: SurfaceProfile,
    #[serde(default)]
    pub ascend: Option<Ascend>,
    #[serde(rename = "yLow")]
    pub y_low: f32,
    #[serde(rename = "yHigh")]
    pub y_high: f32,
    #[serde(default)]
    pub risers: i32,
}

impl WalkableSurface {
    fn validate(&self, map_id: &str) {
        let r = &self.rect;
        let id = &self.id;
        assert!(
            r.max_x > r.min_x && r.max_z > r.min_z,
            "map '{map_id}' walkable surface '{id}' has an inverted or empty rect"
        );
        assert!(
            matches!(self.kind.as_str(), "bridge" | "stair" | "terrace"),
            "map '{map_id}' walkable surface '{id}' has unknown kind '{}'",
            self.kind
        );
        match self.profile {
            SurfaceProfile::Steps => assert!(
                self.ascend.is_some() && self.risers >= 1,
                "map '{map_id}' walkable surface '{id}' is steps but ascend is null or risers < 1"
            ),
            SurfaceProfile::Flat => assert!(
                self.ascend.is_none(),
                "map '{map_id}' walkable surface '{id}' is flat but declares ascend"
            ),
        }
    }

    fn contains(&self, wx: f32, wz: f32) -> bool {
        let r = &self.rect;
        r.min_x <= wx && wx < r.max_x && r.min_z <= wz && wz < r.max_z
    }

    fn surface_y(&self, wx: f32, wz: f32) -> f32 {
        if self.profile == SurfaceProfile::Flat {
            return self.y_high;
        }
        let r = &self.rect;
        let t = match self.ascend.unwrap_or(Ascend::PosX) {
            Ascend::PosX => (wx - r.min_x) / (r.max_x - r.min_x),
            Ascend::NegX => (r.max_x - wx) / (r.max_x - r.min_x),
            Ascend::PosZ => (wz - r.min_z) / (r.max_z - r.min_z),
            Ascend::NegZ => (r.max_z - wz) / (r.max_z - r.min_z),
        };
        let step = ((t * self.risers as f32).floor() as i32).clamp(0, (self.risers - 1).max(0));
        self.y_low + (step + 1) as f32 * 0.20
    }
}

/// Authoritative 3D heightfield & steep-cliff collision solver shared between `server-rs` and `game-client`.
#[derive(Resource, Debug, Clone)]
pub struct TerrainHeightfield {
    pub arena_width: f32,
    pub arena_height: f32,
    pub coord_scale: f32,
    pub terrain_amplitude: f32,
    pub height_terraces: Vec<HeightTerrace>,
    pub max_walkable_slope_deg: f32,
    /// When set, the baked grid replaces the analytic hills and terraces entirely.
    pub height_grid: Option<BakedHeightGrid>,
    pub walkable_surfaces: Vec<WalkableSurface>,
}

impl Default for TerrainHeightfield {
    fn default() -> Self {
        Self {
            arena_width: 100.0,
            arena_height: 100.0,
            coord_scale: 1.0,
            terrain_amplitude: 0.0,
            height_terraces: Vec::new(),
            max_walkable_slope_deg: MAX_WALKABLE_SLOPE_DEG,
            height_grid: None,
            walkable_surfaces: Vec::new(),
        }
    }
}

impl TerrainHeightfield {
    pub fn from_map_config(cfg: &MapConfig) -> Self {
        Self {
            arena_width: cfg.width,
            arena_height: cfg.height,
            coord_scale: 1.0,
            terrain_amplitude: cfg.terrain_amplitude,
            height_terraces: cfg.height_terraces.clone(),
            max_walkable_slope_deg: MAX_WALKABLE_SLOPE_DEG,
            height_grid: cfg.height_grid.clone(),
            walkable_surfaces: cfg.walkable_surfaces.clone(),
        }
    }

    #[inline]
    pub fn server_to_world(&self, sx: f32, sy: f32) -> (f32, f32) {
        let cx = self.arena_width * 0.5;
        let cy = self.arena_height * 0.5;
        ((sx - cx) * self.coord_scale, (sy - cy) * self.coord_scale)
    }

    #[inline]
    pub fn world_to_server(&self, wx: f32, wz: f32) -> (f32, f32) {
        let cx = self.arena_width * 0.5;
        let cy = self.arena_height * 0.5;
        (cx + wx / self.coord_scale, cy + wz / self.coord_scale)
    }

    /// Evaluates the exact terrain height `Y` in 3D world meters at world coordinate `(wx, wz)`.
    /// Mirrors `game-client/src/World/TerrainElevation.cs::SampleHeight(wx, wz)` 1:1.
    pub fn sample_height_world(&self, wx: f32, wz: f32) -> f32 {
        if let Some(grid) = &self.height_grid {
            return grid.sample(wx, wz);
        }
        if self.terrain_amplitude <= 0.001 && self.height_terraces.is_empty() {
            return 0.0;
        }

        let dist_origin = (wx * wx + wz * wz).sqrt();
        let outer_mask = smooth_step(9.0, 22.0, dist_origin);

        let wave_a = (wx * 0.085 + 0.4).sin() * (wz * 0.075 - 0.3).cos() * 2.15;
        let wave_b = ((wx * 0.7 - wz * 0.7) * 0.14 + 1.1).sin() * 0.85;

        let north_ramp = smooth_step(-9.5, -20.0, wz);
        let north_plateau = north_ramp * 1.65 * smooth_step(28.0, 8.0, wx.abs());

        let road_carve = 1.0 - 0.55 * smooth_step(4.5, 1.8, wx.abs());

        let proc_y = (wave_a + wave_b) * outer_mask * road_carve + north_plateau;
        let mut total_y = proc_y * self.terrain_amplitude;

        for t in &self.height_terraces {
            let dx = wx - t.x;
            let dz = wz - t.z;
            let d = (dx * dx + dz * dz).sqrt();
            let outer_r = t.radius.max(1.0);
            if d >= outer_r {
                continue;
            }
            let inner_r = outer_r * (1.0 - t.falloff).clamp(0.08, 0.92);
            let weight = 1.0 - smooth_step(inner_r, outer_r, d);
            total_y += t.height * weight;
        }

        total_y
    }

    /// Terrain height with analytic walkable surfaces on top; the flag is true inside a surface rect.
    pub fn sample_walkable_height_world(&self, wx: f32, wz: f32) -> (f32, bool) {
        let terrain = self.sample_height_world(wx, wz);
        match self.walkable_surfaces.iter().find(|s| s.contains(wx, wz)) {
            Some(s) => (terrain.max(s.surface_y(wx, wz)), true),
            None => (terrain, false),
        }
    }

    /// Returns the local 3D surface normal `(nx, ny, nz)` at world coordinate `(wx, wz)`.
    pub fn sample_normal_world(&self, wx: f32, wz: f32) -> (f32, f32, f32) {
        const EPS: f32 = 0.25;
        let h_l = self.sample_height_world(wx - EPS, wz);
        let h_r = self.sample_height_world(wx + EPS, wz);
        let h_d = self.sample_height_world(wx, wz - EPS);
        let h_u = self.sample_height_world(wx, wz + EPS);
        let vx = h_l - h_r;
        let vy = 2.0 * EPS;
        let vz = h_d - h_u;
        let len = (vx * vx + vy * vy + vz * vz).sqrt().max(1e-6);
        (vx / len, vy / len, vz / len)
    }

    /// Returns the local terrain slope inclination angle in degrees (`0°` = flat, `90°` = vertical cliff).
    pub fn sample_slope_deg_world(&self, wx: f32, wz: f32) -> f32 {
        let (_, ny, _) = self.sample_normal_world(wx, wz);
        ny.clamp(-1.0, 1.0).acos().to_degrees()
    }

    /// Pushes an entity in server coordinates `(sx, sy)` out of any impassable sheer cliff wall (`slope > 35°`).
    pub fn resolve_against_cliffs(&self, sx: &mut f32, sy: &mut f32) -> bool {
        if self.height_grid.is_none()
            && self.height_terraces.is_empty()
            && self.terrain_amplitude <= 0.001
        {
            return false;
        }
        let (mut wx, mut wz) = self.server_to_world(*sx, *sy);
        if self.walkable_surfaces.iter().any(|s| s.contains(wx, wz)) {
            return false;
        }
        let slope = self.sample_slope_deg_world(wx, wz);
        if slope <= self.max_walkable_slope_deg {
            return false;
        }

        // Push downhill/outward along the height gradient until on walkable ground (<= 38°)
        const EPS: f32 = 0.25;
        let mut moved = false;
        for _ in 0..8 {
            let cur_slope = self.sample_slope_deg_world(wx, wz);
            if cur_slope <= self.max_walkable_slope_deg {
                break;
            }
            let gx =
                self.sample_height_world(wx + EPS, wz) - self.sample_height_world(wx - EPS, wz);
            let gz =
                self.sample_height_world(wx, wz + EPS) - self.sample_height_world(wx, wz - EPS);
            let glen = (gx * gx + gz * gz).sqrt();
            if glen <= 1e-4 {
                break;
            }
            // Step downhill away from the sheer cliff face
            wx -= (gx / glen) * 0.45;
            wz -= (gz / glen) * 0.45;
            moved = true;
        }

        if moved {
            let (nsx, nsy) = self.world_to_server(wx, wz);
            *sx = nsx;
            *sy = nsy;
        }
        moved
    }
}

fn smooth_step(edge0: f32, edge1: f32, x: f32) -> f32 {
    if (edge0 - edge1).abs() < 1e-6 {
        return if x >= edge1 { 1.0 } else { 0.0 };
    }
    let t = ((x - edge0) / (edge1 - edge0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct DungeonPortalConfig {
    pub portal_id: String,
    pub target_dungeon_template_id: String,
    pub target_mvp_boss_id: String,
    pub x: f32,
    pub y: f32,
    pub trigger_radius: f32,
    pub min_level: u32,
}

#[derive(Debug, Clone, PartialEq)]
pub struct MapConfig {
    pub map_id: String,
    pub width: f32,
    pub height: f32,
    pub terrain_amplitude: f32,
    pub height_terraces: Vec<HeightTerrace>,
    pub spawn_areas: Vec<MapSpawnArea>,
    pub static_obstacles: Vec<StaticObstacle>,
    pub terrain_zones: Vec<TerrainZone>,
    /// Where joining players appear; `None` means the arena centre.
    pub player_spawn: Option<(f32, f32)>,
    pub dungeon_portals: Vec<DungeonPortalConfig>,
    /// Baked `ALHG` terrain declared by the map's `heightmap` field.
    pub height_grid: Option<BakedHeightGrid>,
    pub map_kind: Option<String>,
    pub walkable_surfaces: Vec<WalkableSurface>,
}

#[derive(Deserialize)]
struct SpawnPoint {
    x: f32,
    y: f32,
}

#[derive(Deserialize)]
struct UnifiedMapDoc {
    #[serde(rename = "mapId", default)]
    map_id: String,
    #[serde(default = "default_map_dim")]
    width: f32,
    #[serde(default = "default_map_dim")]
    height: f32,
    #[serde(rename = "terrainAmplitude", default = "default_terrain_amplitude")]
    terrain_amplitude: f32,
    #[serde(rename = "heightTerraces", default)]
    height_terraces: Vec<HeightTerrace>,
    #[serde(rename = "spawnAreas", default)]
    spawn_areas: Vec<MapSpawnArea>,
    #[serde(rename = "staticObstacles", default)]
    static_obstacles: Vec<StaticObstacle>,
    /// Optional authored join point in server units; absent means the loader's map-centre default.
    #[serde(rename = "playerSpawn", default)]
    player_spawn: Option<SpawnPoint>,
    /// Optional repo-relative `ALHG` v1 path; a declared but unloadable file aborts the load.
    #[serde(default)]
    heightmap: Option<String>,
    #[serde(rename = "mapKind", default)]
    map_kind: Option<String>,
    #[serde(rename = "walkableSurfaces", default)]
    walkable_surfaces: Vec<WalkableSurface>,
}

fn default_map_dim() -> f32 {
    100.0
}

#[derive(Deserialize)]
struct SpawnAreaJsonEntry {
    id: String,
    #[serde(rename = "mobType")]
    mob_type: String,
    count: usize,
}

#[derive(Deserialize)]
struct SpawnAreasJsonDoc {
    areas: Vec<SpawnAreaJsonEntry>,
}

#[derive(Deserialize)]
struct TownFootprintJson {
    id: String,
    rect: Vec<f32>,
}

#[derive(Deserialize)]
struct TownPlanJson {
    footprints: Vec<TownFootprintJson>,
}

impl MapConfig {
    pub fn portals_for_map(map_id: &str) -> Vec<DungeonPortalConfig> {
        if let Ok(catalog) = crate::content::DungeonCatalog::new() {
            catalog
                .for_map(map_id)
                .iter()
                .map(|d| DungeonPortalConfig {
                    portal_id: format!("portal_{}", d.id),
                    target_dungeon_template_id: d.id.clone(),
                    target_mvp_boss_id: d.mvp_boss_id.clone(),
                    x: d.portal_x,
                    y: d.portal_y,
                    trigger_radius: d.portal_radius,
                    min_level: d.level_min,
                })
                .collect()
        } else {
            Vec::new()
        }
    }

    /// Hearthbloom meadow maps are plain grass (the no-zone default); every other map keeps
    /// map-for-play's Ice/Sand/Mud layout.
    fn terrain_zones_for_map(map_id: &str, has_map_kind: bool) -> Vec<TerrainZone> {
        if has_map_kind {
            return Vec::new();
        }
        match map_id {
            "clover-south-gate" => Vec::new(),
            _ => Self::default_play_terrain_zones(),
        }
    }

    fn default_play_terrain_zones() -> Vec<TerrainZone> {
        vec![
            TerrainZone::rect(TerrainType::Ice, 0.0, 0.0, 100.0, 25.0),
            TerrainZone::rect(TerrainType::Forest, 68.0, 24.0, 32.0, 52.0),
            TerrainZone::rect(TerrainType::Sand, 54.0, 39.0, 15.0, 22.0),
            TerrainZone::rect(TerrainType::Mud, 39.0, 59.0, 23.0, 17.0),
            TerrainZone::rect(TerrainType::Road, 48.5, 0.0, 3.0, 39.0),
            TerrainZone::rect(TerrainType::Road, 48.5, 61.0, 3.0, 39.0),
            TerrainZone::rect(TerrainType::Road, 0.0, 48.5, 39.0, 3.0),
            TerrainZone::rect(TerrainType::Road, 61.0, 48.5, 39.0, 3.0),
            TerrainZone::rect(TerrainType::Road, 39.0, 39.0, 22.0, 22.0),
            // Town Trade Road and its bridge, painted over the Ice.
            TerrainZone::rect(TerrainType::Road, 0.0, 17.2, 19.5, 1.6),
            TerrainZone::rect(TerrainType::Road, 18.8, 17.0, 3.0, 2.0),
        ]
    }

    /// Scale-testing map, 400 x 400: three big zones of each slow terrain, a road cross
    /// through the centre plaza (the player spawn) plus a ring road, four clusters of
    /// blocks beside the ring's corners, and a 4 x 4 grid of mob camps (12 mobs each).
    fn large_test_map(map_id: &str) -> Self {
        use TerrainType::*;
        const MOB_TYPES: [&str; 6] = [
            "mob-bramble-stalker",
            "mob-veil-spearling",
            "mob-chaff-crawler",
            "mob-bramble-warden",
            "mob-veil-cub",
            "mob-bramble-drake",
        ];
        let mut spawn_areas = Vec::new();
        let mut static_obstacles = Vec::new();
        for row in 0..4 {
            for col in 0..4 {
                let n = row * 4 + col;
                spawn_areas.push(MapSpawnArea {
                    id: format!("large_camp_{n}"),
                    x: 35.0 + 100.0 * col as f32,
                    y: 35.0 + 100.0 * row as f32,
                    width: 30.0,
                    height: 30.0,
                    mob_type: MOB_TYPES[n % MOB_TYPES.len()].to_string(),
                    count: 12,
                });
            }
        }
        for (c, (cx, cy)) in [
            (120.0, 120.0),
            (280.0, 120.0),
            (120.0, 280.0),
            (280.0, 280.0),
        ]
        .into_iter()
        .enumerate()
        {
            for (b, (dx, dy)) in [(0.0, 0.0), (9.0, 2.0), (3.0, 10.0), (13.0, 11.0)]
                .into_iter()
                .enumerate()
            {
                static_obstacles.push(StaticObstacle {
                    id: format!("large_block_{c}_{b}"),
                    min_x: cx + dx,
                    min_y: cy + dy,
                    max_x: cx + dx + 4.0,
                    max_y: cy + dy + 4.0,
                });
            }
        }
        Self {
            map_id: map_id.to_string(),
            width: 400.0,
            height: 400.0,
            terrain_amplitude: 0.0,
            height_terraces: Vec::new(),
            spawn_areas,
            static_obstacles,
            terrain_zones: vec![
                TerrainZone::rect(Ice, 0.0, 0.0, 140.0, 80.0),
                TerrainZone::rect(Ice, 260.0, 320.0, 140.0, 80.0),
                TerrainZone::rect(Ice, 150.0, 30.0, 90.0, 50.0),
                TerrainZone::rect(Forest, 270.0, 10.0, 120.0, 110.0),
                TerrainZone::rect(Forest, 10.0, 270.0, 110.0, 120.0),
                TerrainZone::rect(Forest, 140.0, 310.0, 90.0, 70.0),
                TerrainZone::rect(Sand, 10.0, 110.0, 80.0, 120.0),
                TerrainZone::rect(Sand, 310.0, 150.0, 80.0, 130.0),
                TerrainZone::rect(Sand, 220.0, 220.0, 60.0, 60.0),
                TerrainZone::rect(Mud, 120.0, 120.0, 60.0, 60.0),
                TerrainZone::rect(Mud, 220.0, 110.0, 70.0, 50.0),
                TerrainZone::rect(Mud, 110.0, 220.0, 70.0, 70.0),
                // Roads paint over everything: the cross, the ring, the plaza.
                TerrainZone::rect(Road, 197.0, 0.0, 6.0, 400.0),
                TerrainZone::rect(Road, 0.0, 197.0, 400.0, 6.0),
                TerrainZone::rect(Road, 100.0, 97.0, 200.0, 6.0),
                TerrainZone::rect(Road, 100.0, 297.0, 200.0, 6.0),
                TerrainZone::rect(Road, 97.0, 100.0, 6.0, 200.0),
                TerrainZone::rect(Road, 297.0, 100.0, 6.0, 200.0),
                TerrainZone::rect(Road, 185.0, 185.0, 30.0, 30.0),
            ],
            player_spawn: Some((200.0, 200.0)),
            dungeon_portals: Vec::new(),
            height_grid: None,
            map_kind: None,
            walkable_surfaces: Vec::new(),
        }
    }

    /// Loads a unified map document (created by the Mac Map Builder) from disk or embedded JSON.
    pub fn from_unified_json(map_id_fallback: &str, raw_json: &str) -> Option<Self> {
        let doc = match serde_json::from_str::<UnifiedMapDoc>(raw_json) {
            Ok(doc) => doc,
            Err(e) if raw_json.contains("\"heightmap\"") => {
                panic!("map '{map_id_fallback}' declares heightmap but its JSON is invalid: {e}")
            }
            Err(e)
                if ["walkableSurfaces", "scatterExclusions", "mapKind"]
                    .iter()
                    .any(|k| raw_json.contains(&format!("\"{k}\""))) =>
            {
                panic!(
                    "map '{map_id_fallback}' declares mapkit fields but its JSON is invalid: {e}"
                )
            }
            Err(_) => return None,
        };
        let validate_id = if doc.map_id.is_empty() {
            map_id_fallback
        } else {
            &doc.map_id
        };
        for surf in &doc.walkable_surfaces {
            surf.validate(validate_id);
        }
        let height_grid = doc
            .heightmap
            .as_deref()
            .map(str::trim)
            .filter(|p| !p.is_empty())
            .map(|p| {
                BakedHeightGrid::load(p).unwrap_or_else(|e| {
                    panic!("map '{map_id_fallback}' declares heightmap but it failed to load: {e}")
                })
            });
        if height_grid.is_none()
            && doc.spawn_areas.is_empty()
            && doc.static_obstacles.is_empty()
            && doc.walkable_surfaces.is_empty()
            && doc.map_kind.is_none()
        {
            return None;
        }
        let resolved_id = if doc.map_id.is_empty() {
            map_id_fallback
        } else {
            &doc.map_id
        };
        Some(Self {
            map_id: resolved_id.to_string(),
            width: doc.width,
            height: doc.height,
            terrain_amplitude: doc.terrain_amplitude,
            height_terraces: doc.height_terraces,
            spawn_areas: doc.spawn_areas,
            static_obstacles: doc.static_obstacles,
            terrain_zones: Self::terrain_zones_for_map(resolved_id, doc.map_kind.is_some()),
            player_spawn: doc.player_spawn.map(|p| (p.x, p.y)),
            dungeon_portals: Self::portals_for_map(resolved_id),
            height_grid,
            map_kind: doc.map_kind,
            walkable_surfaces: doc.walkable_surfaces,
        })
    }

    /// Loads or derives map configuration, dimensions, spawn areas, and static footprints.
    pub fn load(map_id: &str) -> Self {
        match map_id {
            "map-for-test-large" => Self::large_test_map(map_id),
            "map-for-test-deflect" => Self {
                map_id: map_id.to_string(),
                width: 10.0,
                height: 10.0,
                terrain_amplitude: 0.0,
                height_terraces: Vec::new(),
                spawn_areas: vec![MapSpawnArea {
                    id: "deflect_single_mob".to_string(),
                    x: 3.0,
                    y: 3.0,
                    width: 4.0,
                    height: 4.0,
                    mob_type: "mob-veil-spearling".to_string(),
                    count: 1,
                }],
                static_obstacles: Vec::new(),
                terrain_zones: Vec::new(),
                player_spawn: None,
                dungeon_portals: Vec::new(),
                height_grid: None,
                map_kind: None,
                walkable_surfaces: Vec::new(),
            },
            "map-for-test-projectile" => Self {
                map_id: map_id.to_string(),
                width: 100.0,
                height: 100.0,
                terrain_amplitude: 0.0,
                height_terraces: Vec::new(),
                spawn_areas: vec![MapSpawnArea {
                    id: "proj_spear_thrower_area".to_string(),
                    x: 40.0,
                    y: 40.0,
                    width: 20.0,
                    height: 20.0,
                    mob_type: "mob-veil-spearling".to_string(),
                    count: 6,
                }],
                static_obstacles: Vec::new(),
                terrain_zones: Vec::new(),
                player_spawn: None,
                dungeon_portals: Vec::new(),
                height_grid: None,
                map_kind: None,
                walkable_surfaces: Vec::new(),
            },
            // Hand-testing sandbox: every terrain type as a 150-wide strip (fastest to slowest,
            // west to east) so a run along +X from the west-edge spawn crosses them all. South
            // of the strips: two blocks to bump into and two slow melee mobs, out of aggro
            // range of the spawn, for knockback/AoE testing.
            "map-for-test-terrain" => Self {
                map_id: map_id.to_string(),
                width: 100.0,
                height: 100.0,
                terrain_amplitude: 0.0,
                height_terraces: Vec::new(),
                spawn_areas: vec![MapSpawnArea {
                    id: "terrain_sandbox_mobs".to_string(),
                    x: 45.0,
                    y: 88.0,
                    width: 10.0,
                    height: 6.0,
                    mob_type: "mob-chaff-crawler".to_string(),
                    count: 2,
                }],
                static_obstacles: vec![
                    StaticObstacle {
                        id: "terrain_sandbox_block_w".to_string(),
                        min_x: 30.0,
                        min_y: 76.0,
                        max_x: 34.0,
                        max_y: 80.0,
                    },
                    StaticObstacle {
                        id: "terrain_sandbox_block_e".to_string(),
                        min_x: 66.0,
                        min_y: 76.0,
                        max_x: 70.0,
                        max_y: 80.0,
                    },
                ],
                terrain_zones: TerrainType::ALL
                    .iter()
                    .enumerate()
                    .map(|(i, &terrain)| {
                        TerrainZone::rect(terrain, 5.0 + 15.0 * i as f32, 0.0, 15.0, 70.0)
                    })
                    .collect(),
                player_spawn: Some((2.5, 35.0)),
                dungeon_portals: Vec::new(),
                height_grid: None,
                map_kind: None,
                walkable_surfaces: Vec::new(),
            },
            "freja-south-gate" | "clover-south-gate" => {
                for candidate in [
                    format!("content/maps/{map_id}.json"),
                    format!("../content/maps/{map_id}.json"),
                ] {
                    if let Ok(raw) = std::fs::read_to_string(&candidate) {
                        if let Some(cfg) = Self::from_unified_json(map_id, &raw) {
                            return cfg;
                        }
                    }
                }
                let embedded = match map_id {
                    "clover-south-gate" => CLOVER_SOUTH_GATE_JSON,
                    _ => FREJA_SOUTH_GATE_JSON,
                };
                if let Some(cfg) = Self::from_unified_json(map_id, embedded) {
                    return cfg;
                }
                Self::load_legacy_default(map_id)
            }
            _ => {
                // Any custom map saved in content/maps/<map_id>.json is loaded automatically
                if let Some(cfg) =
                    crate::content::world_regions::load_generated_region_config(map_id)
                {
                    return cfg;
                }
                Self::load_legacy_default(map_id)
            }
        }
    }

    fn load_legacy_default(map_id: &str) -> Self {
        // Default frontier world map:
        // Load spawn areas from content/generated/spawn-areas.json with geometry from legacy mapConfig
        let mut spawn_areas = Vec::new();
        if let Ok(doc) = serde_json::from_str::<SpawnAreasJsonDoc>(SPAWN_AREAS_JSON) {
            for entry in doc.areas {
                let (x, y, width, height) = match entry.id.as_str() {
                    "boss_area" => (45.0, 45.0, 10.0, 10.0),
                    "center_courtyard" => (40.0, 40.0, 20.0, 20.0),
                    "east_dunes" => (55.0, 40.0, 15.0, 20.0),
                    "north_ice_fields" => (40.0, 25.0, 20.0, 15.0),
                    "south_mud_pit" => (40.0, 60.0, 20.0, 15.0),
                    "thornveil_route_stalkers" => (70.0, 30.0, 15.0, 20.0),
                    "thornveil_route_spearlings" => (70.0, 55.0, 15.0, 20.0),
                    "thornveil_interior" => (82.0, 42.0, 15.0, 15.0),
                    _ => (40.0, 40.0, 20.0, 20.0),
                };
                let resolved_mob_type = match entry.mob_type.as_str() {
                    "balanced" | "bramble_stalker" => "mob-bramble-stalker",
                    "aggressive" => "mob-bramble-stalker",
                    "defensive" => "mob-bramble-warden",
                    "spear_thrower" | "veil_spearling" => "mob-veil-spearling",
                    "bramble_drake" => "mob-bramble-drake",
                    "thorncrown_drake" => "mob-thorncrown-drake",
                    other => other,
                };
                spawn_areas.push(MapSpawnArea {
                    id: entry.id,
                    x,
                    y,
                    width,
                    height,
                    mob_type: resolved_mob_type.to_string(),
                    count: entry.count,
                });
            }
        }

        // Load town static obstacles from content/towns/town-millcross.json
        let mut static_obstacles = Vec::new();
        if let Ok(town) = serde_json::from_str::<TownPlanJson>(TOWN_MILLCROSS_JSON) {
            // shortcut: content/towns/town-millcross.json stays in its own 0.1 m design frame
            // (the atelier art tools read it too), so footprints are scaled here; drop the
            // `* 0.1` if the town plan itself is ever rescaled.
            let origin_x = 10.0;
            let origin_y = 10.0;
            for fp in town.footprints {
                if fp.rect.len() >= 4 {
                    let x0 = fp.rect[0] * 0.1 + origin_x;
                    let y0 = fp.rect[1] * 0.1 + origin_y;
                    let x1 = fp.rect[2] * 0.1 + origin_x;
                    let y1 = fp.rect[3] * 0.1 + origin_y;
                    static_obstacles.push(StaticObstacle {
                        id: fp.id,
                        min_x: x0.min(x1),
                        min_y: y0.min(y1),
                        max_x: x0.max(x1),
                        max_y: y0.max(y1),
                    });
                }
            }
        }

        Self {
            map_id: map_id.to_string(),
            width: 100.0,
            height: 100.0,
            terrain_amplitude: 0.0,
            height_terraces: Vec::new(),
            spawn_areas,
            static_obstacles,
            terrain_zones: Self::default_play_terrain_zones(),
            player_spawn: None,
            dungeon_portals: Self::portals_for_map(map_id),
            height_grid: None,
            map_kind: None,
            walkable_surfaces: Vec::new(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loads_unified_freja_south_gate_map_with_props_and_spawn_areas() {
        let cfg = MapConfig::load("freja-south-gate");
        assert_eq!(cfg.map_id, "freja-south-gate");
        assert_eq!(cfg.width, 100.0);
        assert_eq!(cfg.height, 100.0);
        assert_eq!(cfg.spawn_areas.len(), 8);
        assert_eq!(cfg.static_obstacles.len(), 12);
        assert_eq!(cfg.height_terraces.len(), 5);
        assert!(cfg
            .static_obstacles
            .iter()
            .any(|o| o.id == "sanctuary_pillar_w"));
    }

    #[test]
    fn loads_maro_bell_grey_box_map_with_authored_spawn() {
        let cfg = MapConfig::load("maro-bell");
        assert_eq!(cfg.map_id, "maro-bell");
        assert_eq!(cfg.width, 80.0);
        assert_eq!(cfg.height, 160.0);
        assert!(!cfg.static_obstacles.is_empty());
        assert!(cfg.static_obstacles.iter().any(|o| o.id == "cliff-west"));
        // Arrival gate at the south end, not the map centre.
        assert_eq!(cfg.player_spawn, Some((40.0, 151.0)));
    }

    #[test]
    fn clover_south_gate_is_a_live_room_with_dry_flat_obstacle_free_spawns() {
        assert_eq!(room_id_for("clover-south-gate"), "clover-south-gate");
        let cfg = MapConfig::load("clover-south-gate");
        assert_eq!(cfg.map_id, "clover-south-gate");
        assert_eq!((cfg.width, cfg.height), (140.0, 140.0));
        assert!(cfg.height_grid.is_some(), "clover heightgrid not loaded");
        assert!(cfg.terrain_zones.iter().all(|z| !matches!(
            z.terrain,
            TerrainType::Ice | TerrainType::Sand | TerrainType::Mud
        )));
        for mob in ["mob-warm-soot-puff", "mob-clover-dew-beetle"] {
            assert!(cfg.spawn_areas.iter().any(|a| a.mob_type == mob), "{mob}");
        }
        let hf = TerrainHeightfield::from_map_config(&cfg);
        for a in &cfg.spawn_areas {
            let (x1, y1) = (a.x + a.width, a.y + a.height);
            assert!(
                a.x >= 0.0 && a.y >= 0.0 && x1 <= 140.0 && y1 <= 140.0,
                "{}",
                a.id
            );
            for o in &cfg.static_obstacles {
                let clear = o.max_x <= a.x || o.min_x >= x1 || o.max_y <= a.y || o.min_y >= y1;
                assert!(clear, "spawn area {} overlaps obstacle {}", a.id, o.id);
            }
            for i in 0..=10 {
                for j in 0..=10 {
                    let sx = a.x + a.width * i as f32 / 10.0;
                    let sy = a.y + a.height * j as f32 / 10.0;
                    let (wx, wz) = hf.server_to_world(sx, sy);
                    assert!(
                        hf.sample_height_world(wx, wz) > -0.9,
                        "{} wet at {sx},{sy}",
                        a.id
                    );
                    let slope = hf.sample_slope_deg_world(wx, wz);
                    assert!(
                        slope <= MAX_WALKABLE_SLOPE_DEG,
                        "{} slope {slope} at {sx},{sy}",
                        a.id
                    );
                }
            }
        }
    }

    #[test]
    fn non_hearthbloom_maps_keep_the_play_terrain_zones() {
        let cfg = MapConfig::load("freja-south-gate");
        assert_eq!(cfg.terrain_zones, MapConfig::default_play_terrain_zones());
    }

    #[test]
    fn supports_3d_heightfield_and_blocks_steep_cliff_slopes() {
        let cfg = MapConfig::load("freja-south-gate");
        let hf = TerrainHeightfield::from_map_config(&cfg);

        // Central combat plaza (0,0) is flat (0m, 0 deg)
        assert!(hf.sample_height_world(0.0, 0.0).abs() < 0.05);
        assert!(hf.sample_slope_deg_world(0.0, 0.0) < 2.0);

        // Sanctuary north acropolis (0, -18) is elevated (> 3.0m) and its ramp at (0, -10.5) is walkable (<= 35 deg)
        assert!(hf.sample_height_world(0.0, -18.0) > 3.0);
        assert!(hf.sample_slope_deg_world(0.0, -10.5) <= MAX_WALKABLE_SLOPE_DEG);

        // Northwest sheer cliff mesa (-29, -22, r=9.5, falloff=0.16) has a sheer cliff wall around d=8.7m (> 50 deg)
        let cliff_rim_x = -29.0 + 8.7;
        let cliff_rim_z = -22.0;
        let rim_slope = hf.sample_slope_deg_world(cliff_rim_x, cliff_rim_z);
        assert!(
            rim_slope > MAX_WALKABLE_SLOPE_DEG,
            "Expected sheer cliff rim slope > 35 deg, got {rim_slope}"
        );

        let (mut sx, mut sy) = hf.world_to_server(cliff_rim_x, cliff_rim_z);
        let pushed = hf.resolve_against_cliffs(&mut sx, &mut sy);
        assert!(
            pushed,
            "Entity on sheer cliff wall should be pushed back to walkable ground"
        );
        let (resolved_wx, resolved_wz) = hf.server_to_world(sx, sy);
        assert!(hf.sample_slope_deg_world(resolved_wx, resolved_wz) <= MAX_WALKABLE_SLOPE_DEG);
    }

    fn alhg_bytes(x0: f32, z0: f32, cell: f32, nx: u32, nz: u32, heights: &[f32]) -> Vec<u8> {
        let mut b = b"ALHG".to_vec();
        b.extend_from_slice(&1u16.to_le_bytes());
        b.extend_from_slice(&0u16.to_le_bytes());
        for f in [x0, z0, cell] {
            b.extend_from_slice(&f.to_le_bytes());
        }
        b.extend_from_slice(&nx.to_le_bytes());
        b.extend_from_slice(&nz.to_le_bytes());
        for h in heights {
            b.extend_from_slice(&h.to_le_bytes());
        }
        b
    }

    fn quad() -> BakedHeightGrid {
        BakedHeightGrid::from_bytes(&alhg_bytes(-1.0, -1.0, 2.0, 2, 2, &[0.0, 1.0, 2.0, 10.0]))
            .expect("valid 2x2 grid")
    }

    #[test]
    fn alhg_round_trip_hits_every_vertex() {
        let heights: Vec<f32> = (0..12).map(|i| i as f32 * 0.5 - 2.0).collect();
        let g = BakedHeightGrid::from_bytes(&alhg_bytes(10.0, -5.0, 1.5, 4, 3, &heights))
            .expect("valid grid");
        assert_eq!((g.x0, g.z0, g.cell, g.nx, g.nz), (10.0, -5.0, 1.5, 4, 3));
        for iz in 0..3 {
            for ix in 0..4 {
                let y = g.sample(10.0 + ix as f32 * 1.5, -5.0 + iz as f32 * 1.5);
                assert_eq!(y, heights[iz * 4 + ix], "vertex ({ix},{iz})");
            }
        }
    }

    #[test]
    fn alhg_triangle_split_follows_u_plus_v() {
        let g = quad();
        // On the diagonal both triangles agree.
        assert_eq!(g.sample(0.0, 0.0), 1.5);
        assert_eq!(g.sample(-0.5, -0.5), 0.75);
        assert_eq!(g.sample(0.5, 0.5), 5.75);
        // Off-diagonal points just either side of the split use their own triangle.
        assert_eq!(g.sample(1.0, -1.0), 1.0);
        assert_eq!(g.sample(-1.0, 1.0), 2.0);
    }

    #[test]
    fn alhg_clamps_outside_points_to_the_edge() {
        let g = quad();
        assert_eq!(g.sample(-100.0, -100.0), 0.0);
        assert_eq!(g.sample(100.0, -100.0), 1.0);
        assert_eq!(g.sample(-100.0, 100.0), 2.0);
        assert_eq!(g.sample(100.0, 100.0), 10.0);
        assert_eq!(g.sample(1.0, 1.0), 10.0);
    }

    #[test]
    fn alhg_rejects_every_malformed_buffer() {
        let good = alhg_bytes(0.0, 0.0, 1.0, 2, 2, &[0.0; 4]);
        assert!(BakedHeightGrid::from_bytes(&good).is_ok());
        let mut cases: Vec<(&str, Vec<u8>)> = vec![
            ("empty", Vec::new()),
            ("truncated header", good[..20].to_vec()),
            ("truncated heights", good[..good.len() - 1].to_vec()),
            ("trailing bytes", [good.clone(), vec![0]].concat()),
            (
                "nan height",
                alhg_bytes(0.0, 0.0, 1.0, 2, 2, &[0.0, f32::NAN, 0.0, 0.0]),
            ),
            (
                "inf height",
                alhg_bytes(0.0, 0.0, 1.0, 2, 2, &[0.0, 0.0, f32::INFINITY, 0.0]),
            ),
            ("zero cell", alhg_bytes(0.0, 0.0, 0.0, 2, 2, &[0.0; 4])),
            (
                "nan origin",
                alhg_bytes(f32::NAN, 0.0, 1.0, 2, 2, &[0.0; 4]),
            ),
            ("1-wide grid", alhg_bytes(0.0, 0.0, 1.0, 1, 4, &[0.0; 4])),
        ];
        let mut bad_magic = good.clone();
        bad_magic[0] = b'X';
        cases.push(("bad magic", bad_magic));
        let mut bad_version = good.clone();
        bad_version[4] = 2;
        cases.push(("bad version", bad_version));
        let mut bad_flags = good.clone();
        bad_flags[6] = 1;
        cases.push(("bad flags", bad_flags));
        let mut huge = good.clone();
        huge[20..24].copy_from_slice(&u32::MAX.to_le_bytes());
        huge[24..28].copy_from_slice(&u32::MAX.to_le_bytes());
        cases.push(("huge dims", huge));
        for (name, bytes) in cases {
            assert!(
                BakedHeightGrid::from_bytes(&bytes).is_err(),
                "{name} must be rejected"
            );
        }
    }

    #[test]
    fn alhg_missing_file_is_an_error() {
        assert!(BakedHeightGrid::load("content/maps/does-not-exist.height.bin").is_err());
    }

    fn map_json_with_heightmap(path: &str) -> String {
        format!(
            r#"{{"mapId":"alhg-test","width":100.0,"height":100.0,"heightmap":"{path}",
            "spawnAreas":[{{"id":"a","x":1.0,"y":1.0,"width":2.0,"height":2.0,"mobType":"mob-chaff-crawler","count":1}}]}}"#
        )
    }

    #[test]
    #[should_panic(expected = "declares heightmap")]
    fn declared_heightmap_that_is_missing_fails_closed() {
        MapConfig::from_unified_json(
            "alhg-test",
            &map_json_with_heightmap("content/maps/missing.height.bin"),
        );
    }

    #[test]
    #[should_panic(expected = "declares heightmap")]
    fn declared_heightmap_that_is_corrupt_fails_closed() {
        MapConfig::from_unified_json(
            "alhg-test",
            &map_json_with_heightmap("server-rs/Cargo.toml"),
        );
    }

    const PARITY_FIXTURE: &str = "server-rs/tests/fixtures/alhg_v1_parity.height.bin";
    const PARITY_GOLDEN: &str = "server-rs/tests/fixtures/alhg_v1_parity.golden.csv";

    #[test]
    fn declared_heightmap_drives_the_heightfield() {
        let cfg =
            MapConfig::from_unified_json("alhg-test", &map_json_with_heightmap(PARITY_FIXTURE))
                .expect("map loads");
        let grid = cfg.height_grid.clone().expect("grid loaded");
        let hf = TerrainHeightfield::from_map_config(&cfg);
        for (wx, wz) in [(0.0, 0.0), (-13.3, 7.9), (39.0, -29.0), (500.0, 500.0)] {
            assert_eq!(hf.sample_height_world(wx, wz), grid.sample(wx, wz));
        }
    }

    #[test]
    fn declared_heightmap_keeps_a_map_with_no_spawns() {
        let json = format!(r#"{{"mapId":"alhg-bare","heightmap":"  {PARITY_FIXTURE} "}}"#);
        let cfg = MapConfig::from_unified_json("alhg-bare", &json).expect("scene-first map kept");
        assert!(cfg.height_grid.is_some());
    }

    #[test]
    #[should_panic(expected = "declares heightmap")]
    fn declared_heightmap_with_invalid_json_fails_closed() {
        MapConfig::from_unified_json("alhg-bad", r#"{"mapId":"x","heightmap":5}"#);
    }

    fn repo_path(rel: &str) -> PathBuf {
        Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join(rel)
    }

    /// 1,000 deterministic points: vertices, cell diagonals, edges, then LCG points beyond the bounds.
    fn parity_points(g: &BakedHeightGrid) -> Vec<(f32, f32)> {
        let mut pts = Vec::with_capacity(1000);
        for i in 0..g.nx.min(g.nz) {
            let (wx, wz) = (g.x0 + i as f32 * g.cell, g.z0 + i as f32 * g.cell);
            pts.push((wx, wz));
            pts.push((wx + 0.5 * g.cell, wz + 0.5 * g.cell));
            pts.push((wx + 0.25 * g.cell, wz + 0.75 * g.cell));
        }
        let (xmax, zmax) = (
            g.x0 + (g.nx - 1) as f32 * g.cell,
            g.z0 + (g.nz - 1) as f32 * g.cell,
        );
        pts.extend([
            (g.x0, g.z0),
            (xmax, g.z0),
            (g.x0, zmax),
            (xmax, zmax),
            (xmax, 0.0),
            (0.0, zmax),
        ]);
        let mut state: u64 = 0x5EED_A1B6;
        let mut next = || {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (state >> 40) as f32 / (1u64 << 24) as f32
        };
        while pts.len() < 1000 {
            let wx = g.x0 - 10.0 + next() * (xmax - g.x0 + 20.0);
            let wz = g.z0 - 10.0 + next() * (zmax - g.z0 + 20.0);
            pts.push((wx, wz));
        }
        pts
    }

    /// Regenerate with `ALHG_WRITE_GOLDEN=1`; `BakedHeightGridParity.cs` replays the same golden in C#.
    #[test]
    fn alhg_parity_fixture_matches_golden() {
        if std::env::var("ALHG_WRITE_GOLDEN").as_deref() == Ok("1") {
            let (nx, nz) = (33u32, 25u32);
            let heights: Vec<f32> = (0..nz)
                .flat_map(|iz| (0..nx).map(move |ix| (ix, iz)))
                .map(|(ix, iz)| {
                    (ix as f32 * 0.37).sin() * 3.0
                        + (iz as f32 * 0.21).cos() * 2.0
                        + ((ix * 7 + iz * 13) % 11) as f32 * 0.15
                })
                .collect();
            let bytes = alhg_bytes(-40.0, -30.0, 2.5, nx, nz, &heights);
            std::fs::write(repo_path(PARITY_FIXTURE), &bytes).expect("write fixture");
            let g = BakedHeightGrid::from_bytes(&bytes).expect("fixture valid");
            let mut csv = String::from("wx,wz,y\n");
            for (wx, wz) in parity_points(&g) {
                csv.push_str(&format!("{wx},{wz},{}\n", g.sample(wx, wz)));
            }
            std::fs::write(repo_path(PARITY_GOLDEN), csv).expect("write golden");
        }
        let g = BakedHeightGrid::load(PARITY_FIXTURE).expect("fixture loads");
        let golden = std::fs::read_to_string(repo_path(PARITY_GOLDEN)).expect("golden exists");
        let rows: Vec<(f32, f32, f32)> = golden
            .lines()
            .skip(1)
            .map(|l| {
                let v: Vec<f32> = l.split(',').map(|x| x.parse().expect("float")).collect();
                (v[0], v[1], v[2])
            })
            .collect();
        assert_eq!(rows.len(), 1000);
        assert_eq!(
            rows.iter().map(|r| (r.0, r.1)).collect::<Vec<_>>(),
            parity_points(&g),
            "golden points drifted from the generator"
        );
        for (wx, wz, y) in rows {
            assert_eq!(g.sample(wx, wz).to_bits(), y.to_bits(), "({wx},{wz})");
        }
    }

    #[test]
    fn supports_expanded_map_dimensions_in_unified_json() {
        let expanded_json = r#"{
            "mapId": "freja-expanded-2000",
            "width": 2000.0,
            "height": 2000.0,
            "spawnAreas": [
                { "id": "center_courtyard", "x": 900.0, "y": 900.0, "width": 200.0, "height": 200.0, "mobType": "mob-bramble-stalker", "count": 8 }
            ],
            "staticObstacles": [
                { "id": "pillar_center", "min_x": 994.0, "min_y": 994.0, "max_x": 1006.0, "max_y": 1006.0 }
            ]
        }"#;
        let cfg = MapConfig::from_unified_json("freja-expanded-2000", expanded_json)
            .expect("valid expanded map");
        assert_eq!(cfg.width, 2000.0);
        assert_eq!(cfg.height, 2000.0);
        assert_eq!(cfg.spawn_areas[0].x, 900.0);
    }

    const WALKABLE_MICRO: &str = "server-rs/tests/fixtures/walkable_v1_micro.json";
    const WALKABLE_GOLDEN: &str = "server-rs/tests/fixtures/walkable_v1_parity.golden.csv";

    fn walkable_micro_cfg() -> MapConfig {
        let raw = std::fs::read_to_string(repo_path(WALKABLE_MICRO)).expect("micro fixture");
        MapConfig::from_unified_json("walkable-v1-micro", &raw).expect("micro fixture loads")
    }

    fn walkable_points(cfg: &MapConfig) -> Vec<(f32, f32)> {
        let mut pts = Vec::new();
        for s in &cfg.walkable_surfaces {
            let r = s.rect;
            pts.extend([
                (r.min_x, r.min_z),
                (r.max_x, r.min_z),
                (r.min_x, r.max_z),
                (r.max_x, r.max_z),
                ((r.min_x + r.max_x) * 0.5, (r.min_z + r.max_z) * 0.5),
            ]);
            if s.profile == SurfaceProfile::Steps {
                let (mx, mz) = ((r.min_x + r.max_x) * 0.5, (r.min_z + r.max_z) * 0.5);
                for i in 0..=s.risers {
                    let t = i as f32 / s.risers as f32;
                    pts.push(match s.ascend {
                        Some(Ascend::PosX) => (r.min_x + t * (r.max_x - r.min_x), mz),
                        Some(Ascend::NegX) => (r.max_x - t * (r.max_x - r.min_x), mz),
                        Some(Ascend::PosZ) => (mx, r.min_z + t * (r.max_z - r.min_z)),
                        _ => (mx, r.max_z - t * (r.max_z - r.min_z)),
                    });
                }
            }
        }
        let (hx, hz) = (cfg.width * 0.5, cfg.height * 0.5);
        let mut state = 0x2545_F491u32;
        let mut next = move || {
            state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
            (state >> 8) as f32 / (1u32 << 24) as f32
        };
        while pts.len() < 1000 {
            let wx = -hx + next() * cfg.width;
            let wz = -hz + next() * cfg.height;
            pts.push((wx, wz));
        }
        pts.truncate(1000);
        pts
    }

    fn walkable_hf(cfg: &MapConfig) -> TerrainHeightfield {
        TerrainHeightfield::from_map_config(cfg)
    }

    /// Regenerate with `WALKABLE_WRITE_GOLDEN=1`; the C# `SampleWalkableHeight` replays the same golden.
    #[test]
    fn walkable_parity_fixture_matches_golden() {
        let cfg = walkable_micro_cfg();
        let hf = walkable_hf(&cfg);
        let pts = walkable_points(&cfg);
        if std::env::var("WALKABLE_WRITE_GOLDEN").as_deref() == Ok("1") {
            let mut csv = String::from("wx,wz,y,on_surface\n");
            for &(wx, wz) in &pts {
                let (y, on) = hf.sample_walkable_height_world(wx, wz);
                csv.push_str(&format!("{wx},{wz},{y},{}\n", on as u8));
            }
            std::fs::write(repo_path(WALKABLE_GOLDEN), csv).expect("write golden");
        }
        let golden = std::fs::read_to_string(repo_path(WALKABLE_GOLDEN)).expect("golden exists");
        let rows: Vec<(f32, f32, f32, bool)> = golden
            .lines()
            .skip(1)
            .map(|l| {
                let v: Vec<&str> = l.split(',').collect();
                (
                    v[0].parse().expect("wx"),
                    v[1].parse().expect("wz"),
                    v[2].parse().expect("y"),
                    v[3] == "1",
                )
            })
            .collect();
        assert_eq!(rows.len(), 1000);
        assert_eq!(
            rows.iter().map(|r| (r.0, r.1)).collect::<Vec<_>>(),
            pts,
            "golden points drifted from the generator"
        );
        for (wx, wz, y, on) in rows {
            let (gy, gon) = hf.sample_walkable_height_world(wx, wz);
            assert_eq!(gy.to_bits(), y.to_bits(), "({wx},{wz})");
            assert_eq!(gon, on, "({wx},{wz})");
        }
    }

    #[test]
    fn walkable_golden_exercises_step_formula_on_every_axis() {
        let cfg = walkable_micro_cfg();
        let hf = walkable_hf(&cfg);
        let golden = std::fs::read_to_string(repo_path(WALKABLE_GOLDEN)).expect("golden exists");
        let mut counts = std::collections::HashMap::new();
        for l in golden.lines().skip(1) {
            let v: Vec<&str> = l.split(',').collect();
            let (wx, wz): (f32, f32) = (v[0].parse().unwrap(), v[1].parse().unwrap());
            let y: f32 = v[2].parse().unwrap();
            for s in cfg
                .walkable_surfaces
                .iter()
                .filter(|s| s.profile == SurfaceProfile::Steps)
            {
                if !s.contains(wx, wz) {
                    continue;
                }
                let r = s.rect;
                let (span, along) = match s.ascend.unwrap() {
                    Ascend::PosX => (r.max_x - r.min_x, wx - r.min_x),
                    Ascend::NegX => (r.max_x - r.min_x, r.max_x - wx),
                    Ascend::PosZ => (r.max_z - r.min_z, wz - r.min_z),
                    Ascend::NegZ => (r.max_z - r.min_z, r.max_z - wz),
                };
                let step = ((along / span * s.risers as f32).floor() as i32).clamp(0, s.risers - 1);
                let expect = s.y_low + (step + 1) as f32 * 0.20;
                let terrain = hf.sample_height_world(wx, wz);
                assert_eq!(
                    y.to_bits(),
                    terrain.max(expect).to_bits(),
                    "{} ({wx},{wz})",
                    s.id
                );
                if expect > terrain {
                    *counts.entry(s.ascend.unwrap() as u8).or_insert(0) += 1;
                }
            }
        }
        for axis in [Ascend::PosX, Ascend::NegX, Ascend::PosZ, Ascend::NegZ] {
            let n = counts.get(&(axis as u8)).copied().unwrap_or(0);
            assert!(n >= 5, "{axis:?}: only {n} golden rows above terrain");
        }
    }

    #[test]
    fn walkable_surface_heights_follow_contract() {
        let hf = walkable_hf(&walkable_micro_cfg());
        let terrain = |x, z| hf.sample_height_world(x, z);
        let (y, on) = hf.sample_walkable_height_world(-10.0, -2.0);
        assert!(on);
        assert_eq!(y, terrain(-10.0, -2.0).max(2.0));
        let (_, on) = hf.sample_walkable_height_world(0.0, -2.0);
        assert!(!on, "max edge is exclusive");
        let (y, on) = hf.sample_walkable_height_world(5.0, -18.0);
        assert!(on);
        assert_eq!(y, terrain(5.0, -18.0).max(7.0 + 0.20));
    }

    #[test]
    fn walkable_bridge_is_not_pushed_but_riverbank_is() {
        let (nx, nz) = (41u32, 31u32);
        let heights: Vec<f32> = (0..nz)
            .flat_map(|_| (0..nx).map(|ix| if ix == 20 { 0.0 } else { 20.0 }))
            .collect();
        let grid =
            BakedHeightGrid::from_bytes(&alhg_bytes(-20.0, -15.0, 1.0, nx, nz, &heights)).unwrap();
        let mut cfg = walkable_micro_cfg();
        cfg.width = 40.0;
        cfg.height = 30.0;
        cfg.height_grid = Some(grid);
        cfg.walkable_surfaces = vec![WalkableSurface {
            id: "ws".into(),
            kind: "bridge".into(),
            placement_id: "pl".into(),
            rect: SurfaceRect {
                min_x: -0.75,
                min_z: -3.0,
                max_x: 0.75,
                max_z: 3.0,
            },
            profile: SurfaceProfile::Flat,
            ascend: None,
            y_low: 2.0,
            y_high: 2.0,
            risers: 0,
        }];
        let hf = TerrainHeightfield::from_map_config(&cfg);
        let (mut bx, mut by) = hf.world_to_server(-0.5, 0.0);
        assert!(hf.sample_slope_deg_world(-0.5, 0.0) > hf.max_walkable_slope_deg);
        assert!(
            !hf.resolve_against_cliffs(&mut bx, &mut by),
            "bridge midpoint pushed"
        );
        let (mut rx, mut ry) = hf.world_to_server(-0.9, 0.0);
        assert!(hf.sample_slope_deg_world(-0.9, 0.0) > hf.max_walkable_slope_deg);
        assert!(
            hf.resolve_against_cliffs(&mut rx, &mut ry),
            "riverbank not pushed"
        );
    }

    #[test]
    fn walkable_stair_side_entry_is_blocked_by_wall_obstacle() {
        let cfg = walkable_micro_cfg();
        let wall = cfg
            .static_obstacles
            .iter()
            .find(|o| o.id == "mk_pl_stair_pz_0")
            .expect("side wall");
        let bounds = crate::systems::ArenaBounds {
            width: cfg.width,
            height: cfg.height,
            margin: 0.0,
        };
        let r = crate::ecs::components::PLAYER_BODY_RADIUS;
        let (mut x, mut y) = (wall.min_x - 0.5, (wall.min_y + wall.max_y) * 0.5);
        crate::systems::live::resolve_against_statics(
            &bounds,
            &cfg.static_obstacles,
            &mut x,
            &mut y,
            r,
        );
        assert!(x <= wall.min_x - r, "player still overlaps the wall: x={x}");
    }

    #[test]
    fn mapkit_map_has_no_terrain_zones_and_existing_maps_are_unchanged() {
        assert!(walkable_micro_cfg().terrain_zones.is_empty());
        let mut checked = 0;
        for entry in std::fs::read_dir(repo_path("content/maps")).expect("content/maps") {
            let path = entry.expect("dir entry").path();
            let name = path.file_name().unwrap().to_string_lossy().to_string();
            if name.starts_with('_') || path.extension().and_then(|e| e.to_str()) != Some("json") {
                continue;
            }
            let id = path.file_stem().unwrap().to_string_lossy().to_string();
            let raw = std::fs::read_to_string(&path).expect("map json");
            let Some(cfg) = MapConfig::from_unified_json(&id, &raw) else {
                continue;
            };
            assert!(cfg.map_kind.is_none(), "{id}");
            assert!(cfg.walkable_surfaces.is_empty(), "{id}");
            let expected = if cfg.map_id == "clover-south-gate" {
                Vec::new()
            } else {
                MapConfig::default_play_terrain_zones()
            };
            assert_eq!(cfg.terrain_zones, expected, "{id}");
            checked += 1;
        }
        assert!(checked >= 5, "only {checked} content maps checked");
        let play = MapConfig::load("freja-south-gate");
        let hf = TerrainHeightfield::from_map_config(&play);
        assert_eq!(
            hf.sample_walkable_height_world(3.0, 4.0),
            (hf.sample_height_world(3.0, 4.0), false)
        );
    }

    fn surface_json(extra: &str) -> String {
        format!(
            r#"{{"mapId":"m","walkableSurfaces":[{{"id":"s1","kind":"stair","placementId":"p",{extra}"yLow":1,"yHigh":2}}]}}"#
        )
    }

    #[test]
    #[should_panic(expected = "declares mapkit fields")]
    fn walkable_surfaces_serde_error_fails_closed() {
        MapConfig::from_unified_json("m", r#"{"mapId":"m","walkableSurfaces":5}"#);
    }

    #[test]
    #[should_panic(expected = "'s1' has an inverted")]
    fn walkable_surface_inverted_rect_fails_closed() {
        let raw = surface_json(
            r#""rect":{"minX":2,"minZ":0,"maxX":1,"maxZ":1},"profile":"flat","ascend":null,"risers":0,"#,
        );
        MapConfig::from_unified_json("m", &raw);
    }

    #[test]
    #[should_panic(expected = "'s1' is steps")]
    fn walkable_steps_with_null_ascend_fails_closed() {
        let raw = surface_json(
            r#""rect":{"minX":0,"minZ":0,"maxX":1,"maxZ":1},"profile":"steps","ascend":null,"risers":3,"#,
        );
        MapConfig::from_unified_json("m", &raw);
    }

    #[test]
    #[should_panic(expected = "'s1' is steps")]
    fn walkable_steps_with_zero_risers_fails_closed() {
        let raw = surface_json(
            r#""rect":{"minX":0,"minZ":0,"maxX":1,"maxZ":1},"profile":"steps","ascend":"+X","risers":0,"#,
        );
        MapConfig::from_unified_json("m", &raw);
    }

    #[test]
    #[should_panic(expected = "unknown kind 'ladder'")]
    fn walkable_surface_unknown_kind_fails_closed() {
        let raw = surface_json(
            r#""rect":{"minX":0,"minZ":0,"maxX":1,"maxZ":1},"profile":"flat","ascend":null,"risers":0,"#,
        )
        .replace(r#""kind":"stair""#, r#""kind":"ladder""#);
        MapConfig::from_unified_json("m", &raw);
    }

    #[test]
    fn map_kind_only_unified_doc_is_not_an_empty_map() {
        let cfg = MapConfig::from_unified_json("m", r#"{"mapId":"m","mapKind":"hunting_zone"}"#)
            .expect("mapKind doc loads");
        assert!(cfg.terrain_zones.is_empty());
    }

    #[test]
    fn surfaces_only_unified_doc_is_not_an_empty_map() {
        let raw = r#"{"mapId":"m","walkableSurfaces":[{"id":"a","kind":"bridge","placementId":"p","rect":{"minX":0,"minZ":0,"maxX":1,"maxZ":1},"profile":"flat","ascend":null,"yLow":1,"yHigh":1,"risers":0}]}"#;
        assert!(MapConfig::from_unified_json("m", raw).is_some());
    }
}
