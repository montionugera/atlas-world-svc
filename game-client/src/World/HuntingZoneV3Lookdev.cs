using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Maro Bell v3 Genshin Mondstadt lookdev module strictly scoped to <c>clover-south-gate</c>.
    /// Provides:
    /// - True merged-mesh AABB + <c>-minY</c> normalization for <c>maro-bell-v3/kit/*.glb</c> assets.
    /// - Canopy-only <c>maro_v3_foliage_tree.gdshader</c> application forwarding existing albedo textures.
    /// - Shared <c>maro_v3_terrain_splat.gdshader</c> and <c>maro_v3_river.gdshader</c> material factories.
    /// - GPU-instanced 3D Genshin grass carpet + wildflowers (<c>maro_v3_genshin_grass.gdshader</c>).
    /// - Stylized distant horizon mountain ring + NW Great Lake deep seabed &amp; island backdrop.
    /// - Visual-only L1 overhead Toll-Arch + flanking banners/lanterns and L4 NW Lake lookout quay.
    /// </summary>
    public static class HuntingZoneV3Lookdev
    {
        public const string CloverMapId = "clover-south-gate";
        public const float CloverLakeShoreX = -48f;
        public const float CloverLakeShoreZ = -24f;
        public const float CloverLakeY = -0.35f;

        public const string TerrainSplatShaderRes = "res://assets/shaders/maro_v3_terrain_splat.gdshader";
        public const string GenshinGrassShaderRes = "res://assets/shaders/maro_v3_genshin_grass.gdshader";
        public const string RiverWaterShaderRes = "res://assets/shaders/maro_v3_river.gdshader";
        public const string FoliageTreeShaderRes = "res://assets/shaders/maro_v3_foliage_tree.gdshader";
        public const string SkyCloudsShaderRes = "res://assets/shaders/maro_sky_clouds.gdshader";
        public const string StoneCobbleShaderRes = "res://assets/shaders/maro_v2_stone_cobble.gdshader";
        public const string WetBankShaderRes = "res://assets/shaders/maro_wet_bank.gdshader";

        private const string KitDir = "res://assets/models/env/maro-bell-v3/kit/";
        private const string CleanDir = "res://assets/models/env/maro-clean/";
        private const string V2KitDir = "res://assets/models/env/maro-bell-v2/kit/";
        private const string HeroTreeEmeraldRes = KitDir + "maro_hero_tree_emerald.glb";
        private const string HeroTreeBlossomRes = KitDir + "maro_hero_tree_blossom.glb";
        private const string HeroTreeMeshyRes = KitDir + "maro_hero_tree_meshy.glb";
        private const string VolumetricBushesRes = KitDir + "maro_v3_volumetric_bushes.glb";
        private const string GateTowerRes = KitDir + "maro_v3_gate_tower.glb";
        private const string GateArchBridgeRes = KitDir + "maro_v3_gate_arch_bridge.glb";
        private const string CurvedStoneBridgeRes = KitDir + "maro_curved_stone_bridge.glb";
        private const string HarborQuayDockRes = KitDir + "maro_harbor_quay_dock.glb";
        private const string BannerPoleRes = KitDir + "maro_v3_banner_pole.glb";
        private const string OldLanternRes = KitDir + "old_lantern.glb";
        private const string WindmillCleanRes = CleanDir + "maro_windmill_clean.glb";
        public const string RockLargeRes = V2KitDir + "rock_large.glb";
        public const string RockMediumRes = V2KitDir + "rock_medium.glb";

        private const string CleanMatDir = "res://assets/materials/maro_clean/";
        private const string HouseTrimAtlasMatRes = CleanMatDir + "mat_house_trim_atlas.tres";
        private const string WindowGlowMatRes = CleanMatDir + "mat_window_glow.tres";

        private static readonly Dictionary<string, PackedScene?> SceneCache = new();
        private static readonly Dictionary<string, Shader?> ShaderCache = new();
        private static readonly Dictionary<string, Material?> CleanMatCache = new();
        private static Material? _cachedHouseTrimAtlas;
        private static Material? _cachedWindowGlow;

        public sealed class CloverSceneHandles
        {
            public Node3D Root { get; init; } = null!;
            public ShaderMaterial? GrassMaterial { get; init; }
            public ShaderMaterial? FlowerMaterial { get; init; }
            public int GrassInstanceCount { get; init; }
            public int FlowerInstanceCount { get; init; }
            public int TotalGrassInstances => GrassInstanceCount + FlowerInstanceCount;
            public Vector3 CurrentActorPos { get; private set; } = new(9999f, 0f, 9999f);

            public void SetGrassActorPos(Vector3 pos)
            {
                CurrentActorPos = pos;
                GrassMaterial?.SetShaderParameter("actor_pos", pos);
                FlowerMaterial?.SetShaderParameter("actor_pos", pos);
            }
        }

        public static bool IsCloverSouthGate(UnifiedMapDocument? doc) =>
            doc != null && string.Equals(doc.MapId, CloverMapId, StringComparison.Ordinal);

        public static bool IsCloverSouthGate(string? mapId) =>
            string.Equals(mapId, CloverMapId, StringComparison.Ordinal);

        private static Shader? LoadShaderCached(string resPath)
        {
            if (ShaderCache.TryGetValue(resPath, out Shader? cached))
                return cached;
            Shader? loaded = ResourceLoader.Exists(resPath) ? GD.Load<Shader>(resPath) : null;
            ShaderCache[resPath] = loaded;
            return loaded;
        }

        private static PackedScene? LoadSceneCached(string resPath)
        {
            if (SceneCache.TryGetValue(resPath, out PackedScene? cached))
                return cached;
            PackedScene? loaded = ResourceLoader.Exists(resPath) ? GD.Load<PackedScene>(resPath) : null;
            SceneCache[resPath] = loaded;
            return loaded;
        }

        public static ShaderMaterial? CreateCloverTerrainSplatMaterial()
        {
            Shader? shd = LoadShaderCached(TerrainSplatShaderRes);
            if (shd == null)
                return null;
            var mat = new ShaderMaterial { Shader = shd };
            // Synced 1:1 with Genshin Mondstadt meadow palette in maro_v3_genshin_grass.gdshader
            mat.SetShaderParameter("grass_hollow_emerald", new Color(0.26f, 0.49f, 0.22f));
            mat.SetShaderParameter("grass_mid_olive", new Color(0.45f, 0.62f, 0.23f));
            mat.SetShaderParameter("grass_sunlit_olive", new Color(0.60f, 0.73f, 0.27f));
            mat.SetShaderParameter("shadow_teal", new Color(0.32f, 0.52f, 0.64f));
            mat.SetShaderParameter("cobble_cream", new Color(0.84f, 0.77f, 0.63f));
            mat.SetShaderParameter("cobble_ochre", new Color(0.73f, 0.63f, 0.48f));
            mat.SetShaderParameter("cobble_slate", new Color(0.62f, 0.59f, 0.53f));
            mat.SetShaderParameter("mortar_moss", new Color(0.46f, 0.48f, 0.34f));
            mat.SetShaderParameter("rock_warm", new Color(0.66f, 0.59f, 0.48f));
            mat.SetShaderParameter("rock_grey", new Color(0.46f, 0.52f, 0.56f));
            mat.SetShaderParameter("rock_crevice", new Color(0.30f, 0.36f, 0.44f));
            mat.SetShaderParameter("shore_sand", new Color(0.79f, 0.71f, 0.53f));
            mat.SetShaderParameter("shore_pebble_dark", new Color(0.34f, 0.33f, 0.30f));
            mat.SetShaderParameter("aerial_haze_color", new Color(0.56f, 0.75f, 0.96f));
            mat.SetShaderParameter("valley_mist_color", new Color(0.78f, 0.89f, 0.99f));
            mat.SetShaderParameter("normal_strength", 0.72f);
            mat.SetShaderParameter("splat_height_contrast", 0.36f);
            return mat;
        }

        public static ShaderMaterial? CreateCloverWaterMaterial(bool isBasin)
        {
            Shader? shd = LoadShaderCached(RiverWaterShaderRes);
            if (shd == null)
                return null;
            var mat = new ShaderMaterial { Shader = shd };
            // water_mode = 0 is horizontal depth-ramped river/lake/basin mode in maro_v3_river.gdshader
            // (water_mode = 1 is vertical waterfall ribbons which ignores depth_tex & foam_depth_m).
            mat.SetShaderParameter("water_mode", 0);
            if (isBasin)
            {
                mat.SetShaderParameter("shallow_turquoise", new Color(0.06f, 0.72f, 0.66f));
                mat.SetShaderParameter("mid_cerulean", new Color(0.02f, 0.42f, 0.72f));
                mat.SetShaderParameter("deep_sapphire", new Color(0.01f, 0.18f, 0.48f));
                mat.SetShaderParameter("foam_color", new Color(0.95f, 0.99f, 1.0f));
                mat.SetShaderParameter("sky_reflect_tint", new Color(0.20f, 0.56f, 0.88f));
                mat.SetShaderParameter("sun_glint_tint", new Color(1.0f, 0.94f, 0.74f));
                mat.SetShaderParameter("flow_speed", 0.28f);
                mat.SetShaderParameter("foam_depth_m", 0.14f);
                mat.SetShaderParameter("deep_depth_m", 1.60f);
                mat.SetShaderParameter("sparkle_strength", 0.68f);
            }
            else
            {
                mat.SetShaderParameter("shallow_turquoise", new Color(0.06f, 0.72f, 0.66f));
                mat.SetShaderParameter("mid_cerulean", new Color(0.02f, 0.44f, 0.78f));
                mat.SetShaderParameter("deep_sapphire", new Color(0.01f, 0.20f, 0.56f));
                mat.SetShaderParameter("foam_color", new Color(0.95f, 0.99f, 1.0f));
                mat.SetShaderParameter("sky_reflect_tint", new Color(0.20f, 0.58f, 0.90f));
                mat.SetShaderParameter("sun_glint_tint", new Color(1.0f, 0.94f, 0.74f));
                mat.SetShaderParameter("flow_speed", 0.48f);
                mat.SetShaderParameter("foam_depth_m", 0.24f);
                mat.SetShaderParameter("deep_depth_m", 2.10f);
                mat.SetShaderParameter("sparkle_strength", 0.72f);
            }
            return mat;
        }

        public static ShaderMaterial? CreateStoneCobbleMaterial(int surfaceMode, Color? baseColor = null)
        {
            Shader? shd = LoadShaderCached(StoneCobbleShaderRes);
            if (shd == null)
                return null;
            var mat = new ShaderMaterial { Shader = shd };
            mat.SetShaderParameter("surface_mode", surfaceMode);
            if (baseColor.HasValue)
                mat.SetShaderParameter("base_color", baseColor.Value);
            mat.SetShaderParameter("normal_strength", 0.55f);
            return mat;
        }

        public static ShaderMaterial? CreateWetBankMaterial()
        {
            Shader? shd = LoadShaderCached(WetBankShaderRes);
            if (shd == null)
                return null;
            return new ShaderMaterial { Shader = shd };
        }

        /// <summary>
        /// Computes the merged local-space AABB across all descendant <see cref="MeshInstance3D"/> nodes.
        /// Optionally ignores <c>*Skirt*</c> hill foundation collars when grounding meadow assets.
        /// </summary>
        public static Aabb ComputeMergedLocalAabb(Node3D root, bool excludeFoundationSkirt = false)
        {
            bool hasBounds = false;
            Aabb merged = new(Vector3.Zero, Vector3.Zero);

            void Walk(Node n, Transform3D xform)
            {
                Transform3D cur = n == root ? Transform3D.Identity : (n is Node3D n3 ? xform * n3.Transform : xform);
                if (n is MeshInstance3D mi && mi.Mesh != null)
                {
                    string nm = mi.Name.ToString();
                    bool isSkirt = nm.Contains("Skirt", StringComparison.OrdinalIgnoreCase);
                    if (excludeFoundationSkirt && isSkirt)
                    {
                        mi.Visible = false;
                        return;
                    }
                    Aabb localBox = mi.Mesh.GetAabb();
                    Aabb transformed = TransformAabb(cur, localBox);
                    if (!hasBounds)
                    {
                        merged = transformed;
                        hasBounds = true;
                    }
                    else
                    {
                        merged = merged.Merge(transformed);
                    }
                }
                foreach (Node ch in n.GetChildren())
                    Walk(ch, cur);
            }

            Walk(root, Transform3D.Identity);
            return hasBounds ? merged : new Aabb(Vector3.Zero, Vector3.One);
        }

        private static Aabb TransformAabb(Transform3D xf, Aabb box)
        {
            Vector3 p = box.Position;
            Vector3 s = box.Size;
            Vector3 c0 = xf * p;
            Aabb res = new(c0, Vector3.Zero);
            for (int ix = 0; ix <= 1; ix++)
                for (int iy = 0; iy <= 1; iy++)
                    for (int iz = 0; iz <= 1; iz++)
                        res = res.Expand(xf * new Vector3(p.X + s.X * ix, p.Y + s.Y * iy, p.Z + s.Z * iz));
            return res;
        }

        /// <summary>
        /// Normalizes any <c>maro-bell-v3/kit/*.glb</c> instance via its true merged mesh AABB and offsets its
        /// local origin by <c>-minY * scaleY</c> so its visual base rests flush on <c>y = 0</c> without raw prop.scale drift.
        /// </summary>
        public static Node3D NormalizeAndGroundKitInstance(
            Node3D rawInstance,
            Vector3 targetMeters,
            bool preserveUniformAspect = false,
            float sinkMeters = 0.02f,
            bool excludeFoundationSkirt = false)
        {
            Aabb aabb = ComputeMergedLocalAabb(rawInstance, excludeFoundationSkirt);
            Vector3 sz = aabb.Size;
            float sx = sz.X > 0.001f ? targetMeters.X / sz.X : 1f;
            float sy = sz.Y > 0.001f ? targetMeters.Y / sz.Y : 1f;
            float szScale = sz.Z > 0.001f ? targetMeters.Z / sz.Z : 1f;

            Vector3 scale = preserveUniformAspect
                ? new Vector3(sy, sy, sy)
                : new Vector3(sx, sy, szScale);

            float cx = aabb.Position.X + sz.X * 0.5f;
            float cz = aabb.Position.Z + sz.Z * 0.5f;
            float minY = aabb.Position.Y;

            var pivot = new Node3D { Name = "NormalizedKitPivot" };
            rawInstance.Scale = scale;
            rawInstance.Position = new Vector3(-cx * scale.X, -minY * scale.Y - sinkMeters, -cz * scale.Z);
            pivot.AddChild(rawInstance);
            return pivot;
        }

        private static bool IsTrunkOrStoneSurface(string meshName, string matName)
        {
            static bool HasKeyword(string s) =>
                s.Contains("trunk", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("bark", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("wood", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("stem", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("skirt", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("stone", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("plinth", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("rock", StringComparison.OrdinalIgnoreCase) ||
                s.Contains("core", StringComparison.OrdinalIgnoreCase);

            return HasKeyword(meshName) || HasKeyword(matName);
        }

        /// <summary>
        /// Applies <c>maro_v3_foliage_tree.gdshader</c> ONLY to leaf/canopy meshes (never trunks/bark/stone skirts),
        /// forwarding each canopy surface's existing <c>albedo_texture</c>.
        /// </summary>
        public static void ApplyFoliageTreeShader(
            Node3D root,
            Color tintColor,
            Color shadowTint,
            Color backlightColor,
            bool useAlphaScissor = false,
            float windStrength = 0.88f,
            float actorPushStrength = 0.0f)
        {
            Shader? foliageShader = LoadShaderCached(FoliageTreeShaderRes);
            if (foliageShader == null)
                return;

            foreach (MeshInstance3D mi in FindAllMeshes(root))
            {
                if (mi.Mesh == null || !mi.Visible)
                    continue;
                string meshName = mi.Name.ToString();
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? orig = mi.GetActiveMaterial(s);
                    string matName = orig?.ResourceName ?? "";
                    if (IsTrunkOrStoneSurface(meshName, matName))
                        continue;

                    var sm = new ShaderMaterial { Shader = foliageShader };
                    if (orig is BaseMaterial3D bm && bm.AlbedoTexture != null)
                        sm.SetShaderParameter("albedo_texture", bm.AlbedoTexture);

                    sm.SetShaderParameter("tint_color", tintColor);
                    sm.SetShaderParameter("shadow_tint", shadowTint);
                    sm.SetShaderParameter("bounce_tint", new Color(shadowTint.R * 0.82f, shadowTint.G * 0.88f, shadowTint.B * 0.72f));
                    sm.SetShaderParameter("backlight_color", backlightColor);
                    sm.SetShaderParameter("backlight_strength", 0.24f);
                    sm.SetShaderParameter("wrap_amount", 0.24f);
                    sm.SetShaderParameter("rim_strength", 0.16f);
                    sm.SetShaderParameter("bounce_lift", 0.12f);
                    sm.SetShaderParameter("use_alpha_scissor", useAlphaScissor ? 1.0f : 0.0f);
                    sm.SetShaderParameter("alpha_scissor", useAlphaScissor ? 0.34f : 0.0f);
                    sm.SetShaderParameter("albedo_gamma", 1.02f);
                    sm.SetShaderParameter("albedo_saturation", 0.88f);
                    sm.SetShaderParameter("aerial_haze_strength", 0.34f);
                    sm.SetShaderParameter("wind_strength", windStrength);
                    sm.SetShaderParameter("sway_speed", 1.20f);
                    sm.SetShaderParameter("flutter_speed", 3.2f);
                    sm.SetShaderParameter("actor_pos", new Vector3(9999f, 0f, 9999f));
                    sm.SetShaderParameter("actor_push_strength", actorPushStrength);

                    mi.SetSurfaceOverrideMaterial(s, sm);
                }
            }
        }

        public static void ApplyHouseTrimAtlasMaterials(Node3D root)
        {
            _cachedHouseTrimAtlas ??= ResourceLoader.Exists(HouseTrimAtlasMatRes)
                ? GD.Load<Material>(HouseTrimAtlasMatRes)
                : null;
            _cachedWindowGlow ??= ResourceLoader.Exists(WindowGlowMatRes)
                ? GD.Load<Material>(WindowGlowMatRes)
                : null;

            foreach (MeshInstance3D mi in FindAllMeshes(root))
            {
                if (mi.Mesh == null)
                    continue;
                // Keep gate masonry warm cream-limestone with zero jarring royal-blue plaster patches
                mi.SetInstanceShaderParameter("district_plaster_tint", new Color(0.96f, 0.90f, 0.78f));
                mi.SetInstanceShaderParameter("district_roof_tint", new Color(1.00f, 0.92f, 0.84f));
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? orig = mi.GetActiveMaterial(s);
                    string matName = orig?.ResourceName ?? "";
                    if (matName.Contains("house_trim_atlas", StringComparison.OrdinalIgnoreCase) && _cachedHouseTrimAtlas != null)
                        mi.SetSurfaceOverrideMaterial(s, _cachedHouseTrimAtlas);
                    else if (matName.Contains("window_glow", StringComparison.OrdinalIgnoreCase) && _cachedWindowGlow != null)
                        mi.SetSurfaceOverrideMaterial(s, _cachedWindowGlow);
                }
            }
        }

        private static void TuneMattePropMaterials(Node3D root, float minRoughness = 0.78f, float spec = 0.18f)
        {
            foreach (MeshInstance3D mi in FindAllMeshes(root))
            {
                if (mi.Mesh == null)
                    continue;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? orig = mi.GetActiveMaterial(s);
                    if (orig is StandardMaterial3D std)
                    {
                        var copy = (StandardMaterial3D)std.Duplicate();
                        copy.Roughness = Mathf.Max(copy.Roughness, minRoughness);
                        copy.MetallicSpecular = spec;
                        copy.TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmapsAnisotropic;
                        if ((copy.ResourceName ?? "").Contains("BannerCloth", StringComparison.OrdinalIgnoreCase))
                        {
                            copy.AlbedoColor = new Color(0.18f, 0.38f, 0.72f);
                            copy.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
                        }
                        mi.SetSurfaceOverrideMaterial(s, copy);
                    }
                }
            }
        }

        public static bool IsBatchedV3FloraProp(string assetPath) => assetPath is
            "env:maro-broadleaf-tree-a" or "env:maro-broadleaf-tree-b" or
            "env:maro-apricot-tree-a" or "env:maro-apricot-tree-b" or
            "env:maro-blossom-tree-pink" or
            "env:maro-cypress-pine-a" or "env:maro-cypress-pine-b" or
            "env:maro-bush-a" or "env:maro-bush-b" or "env:maro-bush-c" or
            "env:maro-flower-bush-lavender" or
            "env:maro-rock-large" or "env:maro-rock-medium" or "env:maro-rock-small";

        private static Material? LoadCleanMaterial(string matName)
        {
            if (CleanMatCache.TryGetValue(matName, out Material? cached))
                return cached;
            string path = CleanMatDir + matName + ".tres";
            Material? loaded = ResourceLoader.Exists(path) ? GD.Load<Material>(path) : null;
            CleanMatCache[matName] = loaded;
            return loaded;
        }

        public static void ApplyCleanKitMaterials(Node3D root)
        {
            foreach (MeshInstance3D mi in FindAllMeshes(root))
            {
                if (mi.Mesh == null) continue;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? orig = mi.GetActiveMaterial(s);
                    string matName = orig?.ResourceName ?? "";
                    if (string.IsNullOrEmpty(matName)) continue;
                    // Swap civic indigo roof on Hearth-Kiln Windmill to warm Mondstadt terracotta clay
                    string lookup = matName == "mat_roof_civic_indigo" ? "mat_roof_terracotta" : matName;
                    Material? cleanMat = LoadCleanMaterial(lookup);
                    if (cleanMat != null)
                        mi.SetSurfaceOverrideMaterial(s, cleanMat);
                }
            }
        }

        /// <summary>
        /// Replaces legacy placeholder landmark prop visuals on <c>clover-south-gate</c> with normalized,
        /// grounded <c>maro-bell-v3/kit/*.glb</c> &amp; <c>maro-clean/*.glb</c> meshes while preserving exact prop IDs.
        /// Trees &amp; bushes are GPU-batched via <see cref="BuildBatchedCloverFlora"/> to keep draw calls &lt;= 350.
        /// </summary>
        public static Node3D? TryCreateV3PropVisual(UnifiedMapProp prop)
        {
            string key = prop.AssetPath;

            // 1. L1 South Gate Piers -> normalized maro_v3_gate_tower.glb (slender 7.0m paired terracotta-roofed towers!)
            if (key == "env:maro-gate-tower")
            {
                PackedScene? scene = LoadSceneCached(GateTowerRes);
                if (scene?.Instantiate() is not Node3D raw)
                    return null;

                ApplyHouseTrimAtlasMaterials(raw);
                Node3D pivot = NormalizeAndGroundKitInstance(raw, new Vector3(2.45f, 7.0f, 2.55f),
                    preserveUniformAspect: false, sinkMeters: 0.14f, excludeFoundationSkirt: false);
                return WrapPropContainer(prop, pivot);
            }

            // 2. L2 Hearth-Kiln Windmill -> normalized maro_windmill_clean.glb with terracotta roof & full sails!
            if (key == "env:maro-windmill")
            {
                PackedScene? scene = LoadSceneCached(WindmillCleanRes);
                if (scene?.Instantiate() is not Node3D raw)
                    return null;

                ApplyCleanKitMaterials(raw);
                Node3D pivot = NormalizeAndGroundKitInstance(raw, new Vector3(7.2f, 11.8f, 6.2f),
                    preserveUniformAspect: true, sinkMeters: 0.12f, excludeFoundationSkirt: false);
                // Angle windmill sails SW toward Shot 03 camera (9, 8.2, 12) -> (22, 2.5, -5)
                pivot.Rotation = new Vector3(0f, Mathf.DegToRad(-38f), 0f);
                return WrapPropContainer(prop, pivot);
            }

            // 3. L3 Stone Arch Bridge -> uniformly normalized maro_curved_stone_bridge.glb with warm inset sandstone deck
            if (key == "env:maro-stone-arch-bridge")
            {
                PackedScene? scene = LoadSceneCached(CurvedStoneBridgeRes);
                if (scene?.Instantiate() is not Node3D raw)
                    return null;

                TuneMattePropMaterials(raw, minRoughness: 0.80f, spec: 0.16f);
                if (raw.FindChild("CleanBridgeCobbleDeck", true, false) is MeshInstance3D deckMi)
                {
                    // Warm sandstone deck matching the sculpted bridge, slightly inset in Z so no grey ends protrude!
                    deckMi.Scale = new Vector3(0.94f, 1.0f, 0.88f);
                    deckMi.MaterialOverride = new StandardMaterial3D
                    {
                        AlbedoColor = new Color(0.84f, 0.77f, 0.64f),
                        Roughness = 0.84f,
                        MetallicSpecular = 0.18f,
                    };
                }
                Node3D pivot = NormalizeAndGroundKitInstance(raw, new Vector3(3.45f, 3.05f, 10.9f),
                    preserveUniformAspect: true, sinkMeters: 0.44f, excludeFoundationSkirt: false);
                return WrapPropContainer(prop, pivot);
            }

            return null;
        }

        private static Node3D WrapPropContainer(UnifiedMapProp prop, Node3D normalizedPivot)
        {
            var container = new Node3D { Name = prop.Id };
            container.AddChild(normalizedPivot);
            return container;
        }

        private static void BuildBatchedCloverFlora(Node3D parent, UnifiedMapDocument doc)
        {
            var floraRoot = new Node3D { Name = "CloverBatchedV3Flora" };
            parent.AddChild(floraRoot);

            var emeraldItems = new List<(Transform3D Xf, Color Col)>();
            var meshyItems = new List<(Transform3D Xf, Color Col)>();
            var blossomItems = new List<(Transform3D Xf, Color Col)>();
            var bushBerryItems = new List<(Transform3D Xf, Color Col)>();
            var bushBlossomItems = new List<(Transform3D Xf, Color Col)>();
            var bushLavenderItems = new List<(Transform3D Xf, Color Col)>();
            var rockLargeItems = new List<Transform3D>();
            var rockMediumItems = new List<Transform3D>();

            // Extract normalized local offsets + merged AABBs for each prototype once
            var emeraldProto = LoadNormalizedPrototypeMesh(HeroTreeEmeraldRes, null, excludeSkirt: true);
            var meshyProto = LoadNormalizedPrototypeMesh(HeroTreeMeshyRes, null, excludeSkirt: true);
            var blossomProto = LoadNormalizedPrototypeMesh(HeroTreeBlossomRes, null, excludeSkirt: true);
            var berryProto = LoadNormalizedPrototypeMesh(VolumetricBushesRes, "MaroV3_VolBush_Berry", excludeSkirt: false);
            var bBlossomProto = LoadNormalizedPrototypeMesh(VolumetricBushesRes, "MaroV3_VolBush_Blossom", excludeSkirt: false);
            var bLavProto = LoadNormalizedPrototypeMesh(VolumetricBushesRes, "MaroV3_VolBush_Lavender", excludeSkirt: false);
            var rockLgProto = LoadNormalizedPrototypeMesh(RockLargeRes, null, excludeSkirt: false);
            var rockMdProto = LoadNormalizedPrototypeMesh(RockMediumRes, null, excludeSkirt: false);

            static Transform3D MakeNormalizedTransform(
                Aabb protoAabb,
                Vector3 worldPos,
                float yaw,
                Vector3 targetMeters,
                bool uniformAspect,
                float sinkMeters)
            {
                Vector3 sz = protoAabb.Size;
                float sx = sz.X > 0.001f ? targetMeters.X / sz.X : 1f;
                float sy = sz.Y > 0.001f ? targetMeters.Y / sz.Y : 1f;
                float szS = sz.Z > 0.001f ? targetMeters.Z / sz.Z : 1f;
                Vector3 sc = uniformAspect ? new Vector3(sy, sy, sy) : new Vector3(sx, sy, szS);
                float cx = protoAabb.Position.X + sz.X * 0.5f;
                float cz = protoAabb.Position.Z + sz.Z * 0.5f;
                float minY = protoAabb.Position.Y;

                var localOffset = new Transform3D(
                    Basis.Identity.Scaled(sc),
                    new Vector3(-cx * sc.X, -minY * sc.Y - sinkMeters, -cz * sc.Z));
                var worldXf = new Transform3D(Basis.FromEuler(new Vector3(0f, yaw, 0f)), worldPos);
                return worldXf * localOffset;
            }

            Color[] emeraldTints =
            {
                new(0.88f, 0.95f, 0.78f),
                new(0.95f, 0.96f, 0.72f),
                new(0.82f, 0.92f, 0.76f),
                new(0.92f, 0.94f, 0.70f),
            };
            // Keep per-instance tints near-neutral warm so bark on single-mesh sculpted trees stays rich natural brown!
            Color[] apricotTints =
            {
                new(1.00f, 0.94f, 0.80f),
                new(0.98f, 0.95f, 0.84f),
                new(1.00f, 0.91f, 0.78f),
            };
            Color[] blossomTints =
            {
                new(0.97f, 0.95f, 0.96f),
                new(0.99f, 0.94f, 0.92f),
            };

            foreach (var prop in doc.Props)
            {
                string key = prop.AssetPath;
                if (!IsBatchedV3FloraProp(key))
                    continue;

                float baseY = TerrainElevation.SampleBaseTerrainHeight(prop.X, prop.Z, doc);
                float groundY = Mathf.Abs(prop.Y) > 0.001f ? prop.Y : baseY;
                Vector3 pos = new(prop.X, groundY, prop.Z);

                uint h = StableHash(prop.Id);
                float u0 = (h & 0xFFFFu) / 65535f;
                float u1 = ((h >> 16) & 0xFFFFu) / 65535f;
                float yaw = prop.RotY + u1 * Mathf.Tau;

                if (key is "env:maro-broadleaf-tree-a" or "env:maro-broadleaf-tree-b")
                {
                    float targetH = Mathf.Clamp(Mathf.Lerp(7.2f, 10.2f, u0) * Mathf.Clamp(prop.Scale, 0.75f, 1.25f), 6.8f, 10.5f);
                    Color col = emeraldTints[h % (uint)emeraldTints.Length];
                    if ((h % 5u) < 2u && meshyProto.Mesh != null)
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, pos, yaw, new Vector3(targetH * 0.85f, targetH, targetH * 0.85f), true, 0.06f), col));
                    else if (emeraldProto.Mesh != null)
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, yaw, new Vector3(targetH * 0.85f, targetH, targetH * 0.85f), true, 0.06f), col));
                }
                else if (key is "env:maro-apricot-tree-a" or "env:maro-apricot-tree-b")
                {
                    // Route apricot trees to emerald/meshy oak meshes (natural brown bark!) tinted warm sunlit honey-olive
                    // so trunks stay authentic chestnut brown instead of bright salmon-orange!
                    bool isHeroWindBell = prop.Id == "l4_wind_bell_apricot";
                    float targetH = isHeroWindBell
                        ? 6.6f
                        : Mathf.Clamp(Mathf.Lerp(6.5f, 8.6f, u0) * Mathf.Clamp(prop.Scale + 0.12f, 0.85f, 1.12f), 6.5f, 9.0f);
                    Color[] warmOliveTints =
                    {
                        new(1.10f, 0.98f, 0.62f), // sunlit Cuihua golden-olive
                        new(1.06f, 0.94f, 0.58f), // warm orchard honey-gold
                        new(1.02f, 0.96f, 0.66f), // soft spring amber-green
                    };
                    Color col = warmOliveTints[h % (uint)warmOliveTints.Length];
                    if ((h % 3u) == 0u && meshyProto.Mesh != null)
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, pos, yaw, new Vector3(targetH * 0.85f, targetH, targetH * 0.85f), true, 0.06f), col));
                    else if (emeraldProto.Mesh != null)
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, yaw, new Vector3(targetH * 0.85f, targetH, targetH * 0.85f), true, 0.06f), col));
                }
                else if (key == "env:maro-blossom-tree-pink" && blossomProto.Mesh != null)
                {
                    bool isShrineBlossom = prop.Id == "l4_shrine_blossom";
                    float targetH = isShrineBlossom ? 6.4f : Mathf.Clamp(Mathf.Lerp(6.6f, 8.5f, u0), 6.4f, 8.8f);
                    Color col = new(0.90f, 0.88f, 0.90f);
                    blossomItems.Add((MakeNormalizedTransform(blossomProto.Aabb, pos, yaw, new Vector3(targetH * 0.86f, targetH, targetH * 0.86f), true, 0.06f), col));
                }
                else if (key is "env:maro-rock-large" or "env:maro-rock-medium" or "env:maro-rock-small")
                {
                    bool useLg = key == "env:maro-rock-large";
                    var rp = useLg ? rockLgProto : rockMdProto;
                    if (rp.Mesh != null)
                    {
                        float sBase = key == "env:maro-rock-large" ? 1.85f : (key == "env:maro-rock-medium" ? 1.15f : 0.62f);
                        float hRock = sBase * Mathf.Clamp(prop.Scale, 0.6f, 1.4f);
                        var xf = MakeNormalizedTransform(rp.Aabb, pos, yaw, new Vector3(hRock * 1.15f, hRock * 0.85f, hRock * 1.10f), false, hRock * 0.14f);
                        if (useLg) rockLargeItems.Add(xf);
                        else rockMediumItems.Add(xf);
                    }
                }
                else if (key is "env:maro-cypress-pine-a" or "env:maro-cypress-pine-b" && emeraldProto.Mesh != null)
                {
                    float targetH = Mathf.Clamp(Mathf.Lerp(8.2f, 10.5f, u0), 7.8f, 10.5f);
                    float targetW = targetH * Mathf.Lerp(0.46f, 0.56f, u1);
                    Color col = (h % 2u) == 0u ? new Color(0.56f, 0.82f, 0.68f) : new Color(0.64f, 0.86f, 0.64f);
                    emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.06f), col));
                }
                else if (key == "env:maro-flower-bush-lavender" && bLavProto.Mesh != null)
                {
                    float targetW = Mathf.Lerp(1.10f, 1.55f, u0);
                    float targetH = Mathf.Lerp(0.75f, 1.10f, u1);
                    bushLavenderItems.Add((MakeNormalizedTransform(bLavProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.14f), new Color(0.74f, 0.60f, 0.95f)));
                }
                else if (key is "env:maro-bush-a" or "env:maro-bush-b" or "env:maro-bush-c")
                {
                    float targetW = Mathf.Lerp(1.25f, 1.95f, u0);
                    float targetH = Mathf.Lerp(0.95f, 1.48f, u1);
                    bool useBlossom = key == "env:maro-bush-c" || (key == "env:maro-bush-b" && (h % 2u) == 0u);
                    if (useBlossom && bBlossomProto.Mesh != null)
                    {
                        Color col = key == "env:maro-bush-c" ? new Color(0.84f, 0.92f, 0.64f) : new Color(0.76f, 0.90f, 0.56f);
                        bushBlossomItems.Add((MakeNormalizedTransform(bBlossomProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.14f), col));
                    }
                    else if (berryProto.Mesh != null)
                    {
                        Color col = key == "env:maro-bush-b" ? new Color(0.76f, 0.90f, 0.56f) : new Color(0.62f, 0.86f, 0.48f);
                        bushBerryItems.Add((MakeNormalizedTransform(berryProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.14f), col));
                    }
                }
            }

            // Ground the 5 distant NW lake island trees onto the EXACT horizon island height (zero floating!)
            if (emeraldProto.Mesh != null && blossomProto.Mesh != null)
            {
                var islandTrees = new (float X, float Z, float H, bool Blossom)[]
                {
                    (-116f, -88f, 10.5f, false),
                    (-111f, -85f, 8.8f, false),
                    (-121f, -91f, 9.4f, false),
                    (-114f, -93f, 8.2f, true),
                    (-119f, -84f, 8.0f, false),
                };
                for (int i = 0; i < islandTrees.Length; i++)
                {
                    var t = islandTrees[i];
                    float islY = SampleNWIslandSurfaceY(t.X, t.Z);
                    if (t.Blossom)
                        blossomItems.Add((MakeNormalizedTransform(blossomProto.Aabb, new Vector3(t.X, islY, t.Z), i * 1.3f, new Vector3(t.H * 0.85f, t.H, t.H * 0.85f), true, 0.45f), new Color(0.98f, 0.94f, 0.94f)));
                    else
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, new Vector3(t.X, islY, t.Z), i * 1.3f, new Vector3(t.H * 0.85f, t.H, t.H * 0.85f), true, 0.45f), new Color(0.84f, 0.93f, 0.74f)));
                }
            }

            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverTreesEmerald", emeraldProto.Mesh, emeraldProto.AlbedoTex, emeraldItems,
                shadowTint: new Color(0.24f, 0.48f, 0.56f), backlightColor: new Color(0.96f, 0.94f, 0.58f), windStrength: 0.90f, actorPush: 0f, castShadow: true);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverTreesMeshy", meshyProto.Mesh, meshyProto.AlbedoTex, meshyItems,
                shadowTint: new Color(0.24f, 0.48f, 0.56f), backlightColor: new Color(0.96f, 0.94f, 0.58f), windStrength: 0.90f, actorPush: 0f, castShadow: true);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverTreesBlossom", blossomProto.Mesh, blossomProto.AlbedoTex, blossomItems,
                shadowTint: new Color(0.46f, 0.42f, 0.58f), backlightColor: new Color(0.98f, 0.92f, 0.88f), windStrength: 0.86f, actorPush: 0f, castShadow: true, saturation: 0.56f);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverBushesBerry", berryProto.Mesh, berryProto.AlbedoTex, bushBerryItems,
                shadowTint: new Color(0.22f, 0.46f, 0.50f), backlightColor: new Color(0.94f, 0.94f, 0.56f), windStrength: 0.45f, actorPush: 0.35f, castShadow: false);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverBushesBlossom", bBlossomProto.Mesh, bBlossomProto.AlbedoTex, bushBlossomItems,
                shadowTint: new Color(0.22f, 0.46f, 0.50f), backlightColor: new Color(0.94f, 0.94f, 0.56f), windStrength: 0.45f, actorPush: 0.35f, castShadow: false);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverBushesLavender", bLavProto.Mesh, bLavProto.AlbedoTex, bushLavenderItems,
                shadowTint: new Color(0.36f, 0.34f, 0.60f), backlightColor: new Color(0.94f, 0.84f, 1.0f), windStrength: 0.45f, actorPush: 0.35f, castShadow: false);

            static void SpawnBatchedRocks(Node3D target, string batchName, Mesh? mesh, List<Transform3D> xfs)
            {
                if (mesh == null || xfs.Count == 0) return;
                var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = mesh, InstanceCount = xfs.Count };
                for (int i = 0; i < xfs.Count; i++) mm.SetInstanceTransform(i, xfs[i]);
                target.AddChild(new MultiMeshInstance3D { Name = $"{batchName}_{xfs.Count}", Multimesh = mm, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            }
            SpawnBatchedRocks(floraRoot, "MM_CloverRocksLarge", rockLgProto.Mesh, rockLargeItems);
            SpawnBatchedRocks(floraRoot, "MM_CloverRocksMedium", rockMdProto.Mesh, rockMediumItems);
        }

        private static (Mesh? Mesh, Texture2D? AlbedoTex, Aabb Aabb) LoadNormalizedPrototypeMesh(
            string resPath,
            string? targetChildName,
            bool excludeSkirt)
        {
            PackedScene? packed = LoadSceneCached(resPath);
            if (packed?.Instantiate() is not Node3D root)
                return (null, null, new Aabb(Vector3.Zero, Vector3.One));

            try
            {
                MeshInstance3D? chosen = null;
                if (!string.IsNullOrEmpty(targetChildName))
                {
                    chosen = root.FindChild(targetChildName, true, false) as MeshInstance3D;
                }
                else
                {
                    foreach (MeshInstance3D mi in FindAllMeshes(root))
                    {
                        if (mi.Mesh == null) continue;
                        if (excludeSkirt && mi.Name.ToString().Contains("Skirt", StringComparison.OrdinalIgnoreCase))
                            continue;
                        chosen = mi;
                        break;
                    }
                }
                if (chosen?.Mesh == null)
                    return (null, null, new Aabb(Vector3.Zero, Vector3.One));

                Mesh dup = (Mesh)chosen.Mesh.Duplicate();
                Texture2D? tex = null;
                if (chosen.GetActiveMaterial(0) is BaseMaterial3D bm)
                    tex = bm.AlbedoTexture;
                return (dup, tex, dup.GetAabb());
            }
            finally
            {
                root.Free();
            }
        }

        private static void SpawnBatchedFoliageMultiMesh(
            Node3D parent,
            string name,
            Mesh? protoMesh,
            Texture2D? albedoTex,
            List<(Transform3D Xf, Color Col)> items,
            Color shadowTint,
            Color backlightColor,
            float windStrength,
            float actorPush,
            bool castShadow,
            float saturation = 0.88f)
        {
            if (protoMesh == null || items.Count == 0)
                return;

            Shader? foliageShader = LoadShaderCached(FoliageTreeShaderRes);
            if (foliageShader != null)
            {
                var sm = new ShaderMaterial { Shader = foliageShader };
                if (albedoTex != null)
                    sm.SetShaderParameter("albedo_texture", albedoTex);
                sm.SetShaderParameter("tint_color", Colors.White);
                sm.SetShaderParameter("shadow_tint", shadowTint);
                sm.SetShaderParameter("bounce_tint", new Color(shadowTint.R * 0.82f, shadowTint.G * 0.88f, shadowTint.B * 0.72f));
                sm.SetShaderParameter("backlight_color", backlightColor);
                sm.SetShaderParameter("backlight_strength", 0.24f);
                sm.SetShaderParameter("wrap_amount", 0.24f);
                sm.SetShaderParameter("rim_strength", 0.16f);
                sm.SetShaderParameter("bounce_lift", 0.12f);
                sm.SetShaderParameter("use_alpha_scissor", 0.0f);
                sm.SetShaderParameter("alpha_scissor", 0.0f);
                sm.SetShaderParameter("albedo_gamma", 1.02f);
                sm.SetShaderParameter("albedo_saturation", saturation);
                sm.SetShaderParameter("aerial_haze_strength", 0.34f);
                sm.SetShaderParameter("wind_strength", windStrength);
                sm.SetShaderParameter("sway_speed", 1.20f);
                sm.SetShaderParameter("flutter_speed", 3.2f);
                sm.SetShaderParameter("actor_pos", new Vector3(9999f, 0f, 9999f));
                sm.SetShaderParameter("actor_push_strength", actorPush);

                for (int s = 0; s < protoMesh.GetSurfaceCount(); s++)
                {
                    Material? orig = protoMesh.SurfaceGetMaterial(s);
                    if (orig != null && IsTrunkOrStoneSurface("", orig.ResourceName ?? ""))
                        continue;
                    protoMesh.SurfaceSetMaterial(s, sm);
                }
            }

            var mm = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseColors = true,
                Mesh = protoMesh,
                InstanceCount = items.Count,
            };
            for (int i = 0; i < items.Count; i++)
            {
                mm.SetInstanceTransform(i, items[i].Xf);
                mm.SetInstanceColor(i, items[i].Col);
            }

            parent.AddChild(new MultiMeshInstance3D
            {
                Name = $"{name}_{items.Count}",
                Multimesh = mm,
                CastShadow = castShadow
                    ? GeometryInstance3D.ShadowCastingSetting.On
                    : GeometryInstance3D.ShadowCastingSetting.Off,
            });
        }

        /// <summary>
        /// Spawns all Clover South Gate V3 scene-level layers under a single disposable root:
        /// 1. 16,000+ curved 3D Genshin grass tufts + 1,800 wildflowers (<c>maro_v3_genshin_grass.gdshader</c>)
        /// 2. Distant alpine horizon mountain ring + NW Great Lake deep seabed &amp; island backdrop
        /// 3. Visual-only L1 overhead Toll-Arch + flanking banners/lanterns &amp; L4 NW Lake lookout quay dock
        /// </summary>
        public static CloverSceneHandles BuildCloverSceneEnhancements(UnifiedMapDocument doc)
        {
            var root = new Node3D { Name = "CloverV3LookdevRoot" };

            var (grassMat, flowerMat, grassCount, flowerCount) = BuildCloverGrassCarpet(root, doc);
            BuildBatchedCloverFlora(root, doc);
            BuildHorizonBackdropRing(root, doc);
            BuildCloverHeroLandmarks(root, doc);

            var handles = new CloverSceneHandles
            {
                Root = root,
                GrassMaterial = grassMat,
                FlowerMaterial = flowerMat,
                GrassInstanceCount = grassCount,
                FlowerInstanceCount = flowerCount,
            };
            handles.SetGrassActorPos(new Vector3(9999f, 0f, 9999f));
            return handles;
        }

        private static (ShaderMaterial? GrassMat, ShaderMaterial? FlowerMat, int GrassCount, int FlowerCount)
            BuildCloverGrassCarpet(Node3D parent, UnifiedMapDocument doc)
        {
            Shader? grassShader = LoadShaderCached(GenshinGrassShaderRes);
            if (grassShader == null)
                return (null, null, 0, 0);

            var grassRoot = new Node3D { Name = "CloverGenshinGrassCarpet" };
            parent.AddChild(grassRoot);

            // Precompute prop exclusion circles (margin >= 0.35m)
            var propExclusions = new List<(float X, float Z, float R2)>(doc.Props.Count);
            foreach (var p in doc.Props)
            {
                if (!p.BlocksMovement && !p.AssetPath.Contains("bridge") && !p.AssetPath.Contains("stair") && !p.AssetPath.Contains("wall"))
                    continue;
                float r = Mathf.Max(0.45f, p.ColliderHalfExtent) + 0.38f;
                propExclusions.Add((p.X, p.Z, r * r));
            }

            bool IsExcluded(float wx, float wz, out string groundId)
            {
                groundId = "clover_meadow";
                if (wx <= CloverLakeShoreX + 2.0f && wz <= CloverLakeShoreZ + 2.0f)
                {
                    float ty = TerrainElevation.SampleBaseTerrainHeight(wx, wz, doc);
                    if (ty < CloverLakeY + 0.25f)
                        return true;
                }

                // Exclude water_basin footprints with margin
                foreach (var s in doc.Structures)
                {
                    if (s.Kind != "water_basin")
                        continue;
                    Vector3 loc = new Basis(Vector3.Up, -s.RotY) * new Vector3(wx - s.X, 0f, wz - s.Z);
                    if (Mathf.Abs(loc.X) <= s.Size.X * 0.5f + 0.85f && Mathf.Abs(loc.Z) <= s.Size.Z * 0.5f + 0.85f)
                        return true;
                }

                // Exclude routes with organic feathered margin
                float routeDist = doc.SampleMinRouteDistance(wx, wz, out float halfW, out _, out _);
                float edgeJitter = 0.22f * Mathf.Sin(wx * 0.55f + wz * 0.43f);
                if (routeDist < halfW + 0.32f + edgeJitter)
                    return true;

                // Exclude kiln workyard inner cobblestone apron around (22, -6)
                if (Mathf.Abs(wx - 22f) < 6.8f && Mathf.Abs(wz + 6f) < 6.2f)
                    return true;

                // Exclude solid prop footprints (margin >= 0.35m)
                for (int i = 0; i < propExclusions.Count; i++)
                {
                    var ex = propExclusions[i];
                    float dx = wx - ex.X;
                    float dz = wz - ex.Z;
                    if (dx * dx + dz * dz < ex.R2)
                        return true;
                }

                groundId = doc.ResolveGroundIdAt(wx, wz, out _, out _);
                if (groundId is "cobble_road" or "gravel_loop")
                    return true;

                return false;
            }

            var rng = new Random(20261208);
            float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);

            const int targetGrass = 22500;
            const int targetFlowers = 3200;
            var grassXfs = new List<Transform3D>(targetGrass + 16);
            var grassCols = new List<Color>(targetGrass + 16);
            var flowerXfs = new List<Transform3D>(targetFlowers + 16);
            var flowerCols = new List<Color>(targetFlowers + 16);

            Color[] meadowPal =
            {
                new(0.76f, 0.86f, 0.68f),
                new(0.72f, 0.84f, 0.65f),
                new(0.82f, 0.88f, 0.66f),
                new(0.70f, 0.82f, 0.64f),
            };
            Color[] grainPal =
            {
                new(1.18f, 0.96f, 0.34f),
                new(1.14f, 0.88f, 0.30f),
                new(1.08f, 0.92f, 0.36f),
            };
            Color[] flowerPal =
            {
                new(0.99f, 0.96f, 0.82f), // clover white-cream
                new(0.99f, 0.84f, 0.28f), // buttercup gold
                new(0.94f, 0.68f, 0.82f), // warm meadow pink
                new(0.74f, 0.64f, 0.96f), // dew-basin lavender
            };

            // 1. Even organic meadow carpet across the ENTIRE 136x136m playable map first (15,000 tufts, ZERO rectangular seams!)
            // 2. Dense golden wheat-field enrichment across SE golden_grain_terrace (3,000 tufts!)
            // 3. Soft circular foreground enrichment around camera vistas (Shots 02/03/04/05) up to 22,500!
            void ScatterCircle(float centerX, float centerZ, float maxRadius, int budgetCount, int maxAttempts, bool fullSquare)
            {
                int startCount = grassXfs.Count;
                for (int i = 0; i < maxAttempts && grassXfs.Count < targetGrass && (grassXfs.Count - startCount) < budgetCount; i++)
                {
                    float cx, cz;
                    if (fullSquare)
                    {
                        cx = R(-68f, 68f);
                        cz = R(-68f, 68f);
                    }
                    else
                    {
                        float ang = R(0f, Mathf.Tau);
                        float rad = Mathf.Sqrt((float)rng.NextDouble()) * maxRadius;
                        cx = Mathf.Clamp(centerX + Mathf.Cos(ang) * rad, -68f, 68f);
                        cz = Mathf.Clamp(centerZ + Mathf.Sin(ang) * rad, -68f, 68f);
                    }

                    if (IsExcluded(cx, cz, out string gid))
                        continue;

                    Vector3 nrm = TerrainElevation.SampleNormal(cx, cz, doc);
                    if (nrm.Y < 0.72f)
                        continue;

                    bool isGrain = gid == "golden_grain_terrace";
                    int clumpCount = isGrain ? 3 + (i % 3) : 2 + (i % 3);
                    for (int k = 0; k < clumpCount && grassXfs.Count < targetGrass; k++)
                    {
                        float gx = k == 0 ? cx : Mathf.Clamp(cx + R(-0.68f, 0.68f), -68f, 68f);
                        float gz = k == 0 ? cz : Mathf.Clamp(cz + R(-0.68f, 0.68f), -68f, 68f);
                        if (k > 0 && IsExcluded(gx, gz, out _))
                            continue;

                        float gy = TerrainElevation.SampleBaseTerrainHeight(gx, gz, doc);
                        float sc = isGrain ? R(1.32f, 1.72f) : R(0.90f, 1.26f);
                        var basis = Basis.FromEuler(new Vector3(R(-0.07f, 0.07f), R(0f, Mathf.Tau), R(-0.07f, 0.07f)))
                            .ScaledLocal(Vector3.One * sc);
                        grassXfs.Add(new Transform3D(basis, new Vector3(gx, gy - 0.02f, gz)));
                        grassCols.Add(isGrain ? grainPal[grassXfs.Count % grainPal.Length] : meadowPal[grassXfs.Count % meadowPal.Length]);

                        if (k == 0 && flowerXfs.Count < targetFlowers && (i % 5 == 0))
                        {
                            float fx = Mathf.Clamp(gx + R(-0.24f, 0.24f), -68f, 68f);
                            float fz = Mathf.Clamp(gz + R(-0.24f, 0.24f), -68f, 68f);
                            float fy = TerrainElevation.SampleBaseTerrainHeight(fx, fz, doc);
                            float fsc = sc * R(1.06f, 1.24f);
                            var fBasis = Basis.FromEuler(new Vector3(0f, R(0f, Mathf.Tau), 0f)).ScaledLocal(Vector3.One * fsc);
                            flowerXfs.Add(new Transform3D(fBasis, new Vector3(fx, fy - 0.02f, fz)));

                            bool nearBasin = gid == "dew_basin_bank";
                            Color fCol = nearBasin && (flowerXfs.Count % 2 == 0)
                                ? flowerPal[3]
                                : flowerPal[flowerXfs.Count % flowerPal.Length];
                            flowerCols.Add(fCol);
                        }
                    }
                }
            }

            ScatterCircle(0f, 0f, 0f, 14800, 30000, fullSquare: true);
            ScatterCircle(40f, 26f, 26f, 2800, 6000, fullSquare: false);    // SE Golden grain terraces (Shot 01!)
            ScatterCircle(0f, -58f, 18f, 1200, 3200, fullSquare: false);    // Shot 02 L1 Arrival foreground
            ScatterCircle(18f, 2f, 18f, 1100, 2800, fullSquare: false);     // Shot 03 L2 Kiln Mill foreground
            ScatterCircle(-6f, 26f, 22f, 1500, 3800, fullSquare: false);    // Shot 04 L3 Dew Basin banks
            ScatterCircle(-42f, -20f, 16f, 1100, 3200, fullSquare: false);  // Shot 05 L4 Overlook foreground

            ShaderMaterial grassMat = SpawnGrassMultiMesh(grassRoot, grassShader, grassXfs, grassCols, isFlower: false);
            ShaderMaterial flowerMat = SpawnGrassMultiMesh(grassRoot, grassShader, flowerXfs, flowerCols, isFlower: true);
            return (grassMat, flowerMat, grassXfs.Count, flowerXfs.Count);
        }

        private static ShaderMaterial SpawnGrassMultiMesh(
            Node3D parent,
            Shader grassShader,
            List<Transform3D> xfs,
            List<Color> cols,
            bool isFlower)
        {
            ArrayMesh mesh = BuildCurvedGrassTuftMesh(isFlower);
            var mat = new ShaderMaterial { Shader = grassShader };
            mat.SetShaderParameter("is_flower", isFlower);
            mat.SetShaderParameter("actor_pos", new Vector3(9999f, 0f, 9999f));
            mat.SetShaderParameter("fade_start", 56.0f);
            mat.SetShaderParameter("fade_end", 112.0f);
            mat.SetShaderParameter("crest_glow_strength", isFlower ? 0.14f : 0.22f);
            mat.SetShaderParameter("wind_strength", isFlower ? 1.15f : 1.02f);
            mat.SetShaderParameter("wind_speed", isFlower ? 1.40f : 1.65f);
            // Calibrated 1:1 luminance match to maro_v3_terrain_splat.gdshader (compensating for grass shader's 1.26x sun multiplier!)
            mat.SetShaderParameter("grass_deep_olive", new Color(0.22f, 0.40f, 0.17f));
            mat.SetShaderParameter("grass_mid_olive", new Color(0.35f, 0.52f, 0.20f));
            mat.SetShaderParameter("grass_sunlit_olive", new Color(0.47f, 0.60f, 0.23f));
            mat.SetShaderParameter("grass_tip_gold", new Color(0.55f, 0.66f, 0.28f));
            mat.SetShaderParameter("grass_crest_glow", new Color(0.62f, 0.70f, 0.32f));
            mat.SetShaderParameter("shadow_teal", new Color(0.36f, 0.54f, 0.64f));
            mesh.SurfaceSetMaterial(0, mat);

            var mm = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseColors = true,
                Mesh = mesh,
                InstanceCount = xfs.Count,
            };
            for (int i = 0; i < xfs.Count; i++)
            {
                mm.SetInstanceTransform(i, xfs[i]);
                mm.SetInstanceColor(i, cols[i]);
            }

            parent.AddChild(new MultiMeshInstance3D
            {
                Name = isFlower ? $"MM_CloverWildflowers_{xfs.Count}" : $"MM_CloverGenshinGrass_{xfs.Count}",
                Multimesh = mm,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });
            return mat;
        }

        private static ArrayMesh BuildCurvedGrassTuftMesh(bool isFlower)
        {
            var st = new SurfaceTool();
            st.Begin(Mesh.PrimitiveType.Triangles);
            var rng = new Random(isFlower ? 9907 : 4411);
            int bladeCount = isFlower ? 3 : 7;
            for (int b = 0; b < bladeCount; b++)
            {
                float ang = b * (Mathf.Tau / bladeCount) + (float)(rng.NextDouble() - 0.5) * 0.65f;
                float rOff = isFlower ? 0.05f + (float)rng.NextDouble() * 0.12f : 0.04f + (float)rng.NextDouble() * 0.26f;
                float bx = Mathf.Cos(ang) * rOff;
                float bz = Mathf.Sin(ang) * rOff;
                float rx = -Mathf.Sin(ang), rz = Mathf.Cos(ang);
                float fx = Mathf.Cos(ang), fz = Mathf.Sin(ang);

                float h = isFlower ? 0.27f + (float)rng.NextDouble() * 0.11f : 0.19f + (float)rng.NextDouble() * 0.15f;
                float w0 = isFlower ? 0.028f : 0.030f;
                float lean = isFlower ? 0.08f : 0.09f + (float)rng.NextDouble() * 0.10f;

                var rings = new (float t, float wFrac, float curve)[]
                {
                    (0.00f, 1.00f, 0.00f),
                    (0.50f, 0.58f, 0.36f),
                    (1.00f, 0.00f, 1.00f),
                };
                for (int s = 0; s < 2; s++)
                {
                    var rA = rings[s];
                    var rB = rings[s + 1];
                    float yA = h * rA.t, yB = h * rB.t;
                    float wA = w0 * rA.wFrac, wB = w0 * rB.wFrac;
                    float lA = lean * rA.curve, lB = lean * rB.curve;

                    Vector3 aL = new(bx + fx * lA - rx * wA, yA, bz + fz * lA - rz * wA);
                    Vector3 aR = new(bx + fx * lA + rx * wA, yA, bz + fz * lA + rz * wA);
                    Vector3 bL = new(bx + fx * lB - rx * wB, yB, bz + fz * lB - rz * wB);
                    Vector3 bR = new(bx + fx * lB + rx * wB, yB, bz + fz * lB + rz * wB);

                    if (s == 0)
                    {
                        EmitGrassVert(st, aL, 0f, rA.t);
                        EmitGrassVert(st, aR, 1f, rA.t);
                        EmitGrassVert(st, bR, 1f, rB.t);
                        EmitGrassVert(st, aL, 0f, rA.t);
                        EmitGrassVert(st, bR, 1f, rB.t);
                        EmitGrassVert(st, bL, 0f, rB.t);
                    }
                    else
                    {
                        Vector3 tip = new(bx + fx * lB, yB, bz + fz * lB);
                        EmitGrassVert(st, aL, 0f, rA.t);
                        EmitGrassVert(st, aR, 1f, rA.t);
                        EmitGrassVert(st, tip, 0.5f, 1.0f);
                    }
                }
            }
            return st.Commit();
        }

        private static void EmitGrassVert(SurfaceTool st, Vector3 pos, float u, float v)
        {
            st.SetNormal(Vector3.Up);
            st.SetUV(new Vector2(u, v));
            st.AddVertex(pos);
        }

        private static float SampleNWIslandSurfaceY(float wx, float wz)
        {
            float distIsland = new Vector2(wx + 116f, wz + 88f).Length();
            if (distIsland >= 24f)
                return -3.2f;
            float islMask = 1.0f - Mathf.SmoothStep(4f, 24f, distIsland);
            return -2.2f + islMask * 8.2f * (0.82f + 0.18f * Mathf.Sin(wx * 0.18f + wz * 0.15f));
        }

        /// <summary>
        /// Builds a continuous rolling Mondstadt horizon mountain &amp; foothill backdrop ring (<c>r ~ 98–285m</c>),
        /// dipping cleanly across the NW Great Lake bay (with a lush lake island &amp; organic enclosing far shoreline peaks)
        /// so eye-level cameras (<c>02</c>, <c>03</c>, <c>04</c>, <c>05</c>) never stare into an empty void or hard lake edge.
        /// </summary>
        private static void BuildHorizonBackdropRing(Node3D parent, UnifiedMapDocument doc)
        {
            ShaderMaterial? splatMat = CreateCloverTerrainSplatMaterial();
            if (splatMat == null)
                return;

            var backdrop = new Node3D { Name = "CloverHorizonBackdropRing" };
            parent.AddChild(backdrop);

            const int segsA = 96;
            const int ringsR = 10;
            float[] radii = { 96f, 108f, 122f, 138f, 156f, 178f, 202f, 228f, 256f, 285f };

            int vCount = (segsA + 1) * ringsR;
            var verts = new Vector3[vCount];
            var norms = new Vector3[vCount];
            var uvs = new Vector2[vCount];
            var cols = new Color[vCount];

            for (int ir = 0; ir < ringsR; ir++)
            {
                float r = radii[ir];
                float tR = ir / (float)(ringsR - 1);
                for (int ia = 0; ia <= segsA; ia++)
                {
                    float ang = (ia / (float)segsA) * Mathf.Tau;
                    float wx = Mathf.Cos(ang) * r;
                    float wz = Mathf.Sin(ang) * r;

                    // Organic curved NW Great Lake bay (wobble hides straight outer GreatLakeWater edges!)
                    float lakeDir = Mathf.Atan2(wz, wx);
                    float dLake = Mathf.Abs(Mathf.AngleDifference(lakeDir, -2.356f));
                    float shoreWobble = 0.08f * Mathf.Sin(r * 0.045f + ang * 3f);
                    float lakeBayMask = 1.0f - Mathf.SmoothStep(0.26f + shoreWobble, 0.66f + shoreWobble, dLake);

                    // Multi-octave angular alpine ridge silhouette (avoids smooth uniform sine humps)
                    float r1 = 1.0f - Mathf.Abs(Mathf.Sin(ang * 4.5f + 0.6f));
                    float r2 = 1.0f - Mathf.Abs(Mathf.Cos(ang * 9.5f - 1.1f));
                    float r3 = 0.5f + 0.5f * Mathf.Sin(ang * 17f + r * 0.03f);
                    float hillWave = 0.28f + 0.52f * r1 * r1 + 0.34f * r2 + 0.16f * r3;
                    float ridgeProfile = Mathf.Pow(tR, 1.45f);

                    float targetH;
                    if (ir == 0)
                    {
                        targetH = TerrainElevation.SampleBaseTerrainHeight(
                            Mathf.Clamp(wx, -98f, 98f), Mathf.Clamp(wz, -98f, 98f), doc) - 0.85f;
                    }
                    else
                    {
                        float landH = Mathf.Lerp(1.8f, 52.0f, ridgeProfile) * Mathf.Clamp(hillWave, 0.20f, 1.35f);
                        // Far NW shoreline rises cleanly by r = 138..205m (strictly enclosing the NW Great Lake bay!)
                        float farShoreT = Mathf.SmoothStep(136f + shoreWobble * 85f, 202f, r);
                        float lakeSectorH = Mathf.Lerp(-3.2f, 40.0f * Mathf.Clamp(hillWave, 0.25f, 1.35f), farShoreT);
                        targetH = Mathf.Lerp(landH, lakeSectorH, lakeBayMask);
                    }

                    // Gentle scenic green lake island in NW cove around (-116, -88)
                    targetH = Mathf.Max(targetH, SampleNWIslandSurfaceY(wx, wz));

                    int idx = ir * (segsA + 1) + ia;
                    verts[idx] = new Vector3(wx, targetH, wz);
                    uvs[idx] = new Vector2(ia / (float)segsA, tR);

                    // Vertex RGBA splat: lush olive-emerald foothills (G) -> rocky upper peaks (B) -> sandy shoreline near water (A)
                    float rockW = Mathf.SmoothStep(14f, 32f, targetH);
                    float shoreW = targetH < 1.2f ? (1.0f - Mathf.SmoothStep(-1.0f, 1.4f, targetH)) * 0.85f : 0f;
                    float grassW = Mathf.Max(0.10f, 1.0f - rockW * 0.72f - shoreW * 0.65f);
                    float sum = grassW + rockW + shoreW;
                    cols[idx] = new Color(0f, grassW / sum, rockW / sum, shoreW / sum);
                }
            }

            // Compute smooth normals across ring grid
            for (int ir = 0; ir < ringsR; ir++)
            {
                int ir0 = Math.Max(0, ir - 1);
                int ir1 = Math.Min(ringsR - 1, ir + 1);
                for (int ia = 0; ia <= segsA; ia++)
                {
                    int ia0 = (ia - 1 + segsA) % segsA;
                    int ia1 = (ia + 1) % segsA;
                    Vector3 dR = verts[ir1 * (segsA + 1) + ia] - verts[ir0 * (segsA + 1) + ia];
                    Vector3 dA = verts[ir * (segsA + 1) + ia1] - verts[ir * (segsA + 1) + ia0];
                    Vector3 n = dA.Cross(dR).Normalized();
                    if (n.Y < 0f) n = -n;
                    norms[ir * (segsA + 1) + ia] = n.LengthSquared() > 0.001f ? n : Vector3.Up;
                }
            }

            var indices = new int[segsA * (ringsR - 1) * 6];
            int k = 0;
            for (int ir = 0; ir < ringsR - 1; ir++)
            {
                for (int ia = 0; ia < segsA; ia++)
                {
                    int v00 = ir * (segsA + 1) + ia;
                    int v10 = v00 + 1;
                    int v01 = v00 + (segsA + 1);
                    int v11 = v01 + 1;
                    // Winding facing upward (+Y)
                    indices[k++] = v00;
                    indices[k++] = v01;
                    indices[k++] = v10;
                    indices[k++] = v10;
                    indices[k++] = v01;
                    indices[k++] = v11;
                }
            }

            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = verts;
            arrays[(int)Mesh.ArrayType.Normal] = norms;
            arrays[(int)Mesh.ArrayType.TexUV] = uvs;
            arrays[(int)Mesh.ArrayType.Color] = cols;
            arrays[(int)Mesh.ArrayType.Index] = indices;

            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);

            backdrop.AddChild(new MeshInstance3D
            {
                Name = "HorizonMountainRingMesh",
                Mesh = mesh,
                MaterialOverride = splatMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });

            // Deep submerged lakebed floor under the outer NW Great Lake sheet so depth_tex reads real water depth out to horizon!
            var seabedMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.06f, 0.22f, 0.28f),
                Roughness = 0.92f,
            };
            backdrop.AddChild(new MeshInstance3D
            {
                Name = "GreatLakeDeepSeabed",
                Mesh = new PlaneMesh { Size = new Vector2(190f, 210f) },
                MaterialOverride = seabedMat,
                Position = new Vector3(-145f, -3.2f, -130f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });
        }

        /// <summary>
        /// Spawns visual-only hero landmarks OUTSIDE chunk prop IDs so <c>CloverSouthGateVerify</c>
        /// prop counts and ground-delta checks remain 100% intact:
        /// - L1 overhead Toll-Arch (<c>maro_v3_gate_arch_bridge.glb</c>) + flanking banners &amp; lanterns
        /// - L4 NW Lake lookout quay (<c>maro_harbor_quay_dock.glb</c>) + shoreline boulders
        /// - Lush trees crowning the distant NW lake island
        /// </summary>
        private static void BuildCloverHeroLandmarks(Node3D parent, UnifiedMapDocument doc)
        {
            var landmarks = new Node3D { Name = "CloverV3HeroLandmarks" };
            parent.AddChild(landmarks);

            // 1. L1 Overhead Gate Arch bridging between l1_gate_pier_w (-5.2, -56) and l1_gate_pier_e (+5.2, -56)
            float gateY = TerrainElevation.SampleBaseTerrainHeight(0f, -56f, doc);
            if (LoadSceneCached(GateArchBridgeRes)?.Instantiate() is Node3D rawArch)
            {
                ApplyHouseTrimAtlasMaterials(rawArch);
                // Sleek 3.8m arch seated at gateY + 2.70m -> clear soffit >= 4.50m, roofline ~6.5m (sits BELOW the 7.0m paired terracotta towers so Shot 02 frames full towers + sky!)
                Node3D archPivot = NormalizeAndGroundKitInstance(rawArch, new Vector3(10.4f, 3.8f, 2.4f),
                    preserveUniformAspect: false, sinkMeters: 0.0f, excludeFoundationSkirt: false);
                var archNode = new Node3D
                {
                    Name = "L1_OverheadGateArch",
                    Position = new Vector3(0f, gateY + 2.70f, -56f),
                };
                archNode.AddChild(archPivot);
                landmarks.AddChild(archNode);

                // Slim support cores tucked strictly inside the 2.45x2.55m flanking l1_gate_pier_w/e towers
                // (100% hidden inside the stone towers up close in Shot 02; supports arch from 82m away in Shot 04!)
                var plinthMat = new StandardMaterial3D { AlbedoColor = new Color(0.84f, 0.79f, 0.69f), Roughness = 0.84f };
                var plinthMesh = new BoxMesh { Size = new Vector3(1.35f, 4.2f, 1.35f), Material = plinthMat };
                var mmPlinth = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = plinthMesh, InstanceCount = 2 };
                mmPlinth.SetInstanceTransform(0, new Transform3D(Basis.Identity, new Vector3(-5.2f, gateY + 2.0f, -56f)));
                mmPlinth.SetInstanceTransform(1, new Transform3D(Basis.Identity, new Vector3(5.2f, gateY + 2.0f, -56f)));
                landmarks.AddChild(new MultiMeshInstance3D
                {
                    Name = "L1_GateArchSupportPlinths",
                    Multimesh = mmPlinth,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }

            // 1c. L3 Dew Basin Sparkling Waterfall Ribbons & Plunge Foam (maro_v3_river.gdshader water_mode=1 & 2)
            Shader? wfShader = LoadShaderCached(RiverWaterShaderRes);
            if (wfShader != null)
            {
                float basinY = TerrainElevation.SampleBaseTerrainHeight(-6f, 26f, doc) + 0.06f;
                var wfRibbonMat = new ShaderMaterial { Shader = wfShader };
                wfRibbonMat.SetShaderParameter("water_mode", 1);
                wfRibbonMat.SetShaderParameter("shallow_turquoise", new Color(0.18f, 0.84f, 0.78f));
                wfRibbonMat.SetShaderParameter("deep_sapphire", new Color(0.06f, 0.42f, 0.78f));
                wfRibbonMat.SetShaderParameter("foam_color", new Color(0.96f, 0.99f, 1.0f));
                wfRibbonMat.SetShaderParameter("flow_speed", 1.15f);

                var wfFoamMat = new ShaderMaterial { Shader = wfShader };
                wfFoamMat.SetShaderParameter("water_mode", 2);
                wfFoamMat.SetShaderParameter("shallow_turquoise", new Color(0.24f, 0.88f, 0.82f));
                wfFoamMat.SetShaderParameter("foam_color", new Color(0.96f, 0.99f, 1.0f));

                var ribbonXfs = new List<Transform3D>();
                var foamXfs = new List<Transform3D>();
                foreach (float rx in new[] { -9.4f, -2.5f })
                {
                    ribbonXfs.Add(new Transform3D(Basis.Identity, new Vector3(rx, basinY + 0.72f, 22.75f)));
                    foamXfs.Add(new Transform3D(Basis.Identity, new Vector3(rx, basinY + 0.025f, 22.95f)));
                }
                var mmRibbon = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    Mesh = new QuadMesh { Size = new Vector2(0.62f, 1.50f), Material = wfRibbonMat },
                    InstanceCount = ribbonXfs.Count,
                };
                var mmFoam = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    Mesh = new CylinderMesh { TopRadius = 0.65f, BottomRadius = 0.78f, Height = 0.04f, RadialSegments = 14, Material = wfFoamMat },
                    InstanceCount = foamXfs.Count,
                };
                for (int i = 0; i < ribbonXfs.Count; i++)
                {
                    mmRibbon.SetInstanceTransform(i, ribbonXfs[i]);
                    mmFoam.SetInstanceTransform(i, foamXfs[i]);
                }
                landmarks.AddChild(new MultiMeshInstance3D { Name = "MM_L3_BasinWaterfalls", Multimesh = mmRibbon, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
                landmarks.AddChild(new MultiMeshInstance3D { Name = "MM_L3_BasinPlungeFoam", Multimesh = mmFoam, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            }

            // Flanking L1 banners & warm street lanterns framing Shot 02
            var l1Banners = new (string Name, float X, float Z, float Yaw)[]
            {
                ("L1_GateBanner_W", -7.4f, -59.0f, 0.25f),
                ("L1_GateBanner_E", 7.4f, -59.0f, -0.25f),
            };
            foreach (var b in l1Banners)
            {
                if (LoadSceneCached(BannerPoleRes)?.Instantiate() is Node3D rawBanner)
                {
                    TuneMattePropMaterials(rawBanner, minRoughness: 0.78f, spec: 0.16f);
                    Node3D piv = NormalizeAndGroundKitInstance(rawBanner, new Vector3(0.95f, 4.4f, 0.35f),
                        preserveUniformAspect: true, sinkMeters: 0.12f, excludeFoundationSkirt: false);
                    float by = TerrainElevation.SampleBaseTerrainHeight(b.X, b.Z, doc);
                    var holder = new Node3D { Name = b.Name, Position = new Vector3(b.X, by, b.Z), Rotation = new Vector3(0f, b.Yaw, 0f) };
                    holder.AddChild(piv);
                    landmarks.AddChild(holder);
                }
            }

            var l1Lanterns = new (string Name, float X, float Z)[]
            {
                ("L1_GateLantern_W", -3.9f, -59.2f),
                ("L1_GateLantern_E", 3.9f, -59.2f),
            };
            foreach (var l in l1Lanterns)
            {
                if (LoadSceneCached(OldLanternRes)?.Instantiate() is Node3D rawLantern)
                {
                    TuneMattePropMaterials(rawLantern, minRoughness: 0.72f, spec: 0.24f);
                    Node3D piv = NormalizeAndGroundKitInstance(rawLantern, new Vector3(0.70f, 2.75f, 0.70f),
                        preserveUniformAspect: true, sinkMeters: 0.08f, excludeFoundationSkirt: true);
                    float ly = TerrainElevation.SampleBaseTerrainHeight(l.X, l.Z, doc);
                    var holder = new Node3D { Name = l.Name, Position = new Vector3(l.X, ly, l.Z) };
                    holder.AddChild(piv);
                    landmarks.AddChild(holder);
                }
            }

            // 2. L4 NW Lake Lookout Quay Pier (visual-only landmark framing Shot 05)
            // Seated on the cove shoreline just NW of the overlook railing without blocking Tovin Shrine (-47.75, -23.6)
            if (LoadSceneCached(HarborQuayDockRes)?.Instantiate() is Node3D rawDock)
            {
                TuneMattePropMaterials(rawDock, minRoughness: 0.80f, spec: 0.16f);
                Node3D dockPivot = NormalizeAndGroundKitInstance(rawDock, new Vector3(6.5f, 2.4f, 5.5f),
                    preserveUniformAspect: false, sinkMeters: 0.35f, excludeFoundationSkirt: false);
                var dockNode = new Node3D
                {
                    Name = "L4_NW_LakeLookoutPier",
                    Position = new Vector3(-56.8f, CloverLakeY - 0.15f, -31.8f),
                    Rotation = new Vector3(0f, Mathf.DegToRad(-42f), 0f),
                };
                dockNode.AddChild(dockPivot);
                landmarks.AddChild(dockNode);
            }

            // 3. Sculpted Genshin shoreline rocks (batched into 1 MultiMesh draw call using real rock_large.glb!)
            var rockProto = LoadNormalizedPrototypeMesh(RockLargeRes, null, excludeSkirt: false);
            if (rockProto.Mesh != null)
            {
                var rng = new Random(7741);
                var boulderSpecs = new (float X, float Z, float Sx, float Sy, float Sz)[]
                {
                    (-48.6f, -35.5f, 2.0f, 1.05f, 2.2f),
                    (-48.2f, -41.0f, 2.4f, 1.15f, 2.6f),
                    (-48.0f, -47.2f, 2.5f, 1.25f, 2.8f),
                    (-48.4f, -54.0f, 2.6f, 1.20f, 3.0f),
                    (-48.6f, -61.5f, 2.8f, 1.35f, 3.2f),
                    (-53.5f, -24.4f, 1.8f, 0.85f, 1.7f),
                    (-59.5f, -24.2f, 2.2f, 1.00f, 2.0f),
                    (-65.5f, -24.4f, 2.4f, 1.05f, 2.2f),
                };
                var mm = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    Mesh = rockProto.Mesh,
                    InstanceCount = boulderSpecs.Length,
                };
                for (int i = 0; i < boulderSpecs.Length; i++)
                {
                    var b = boulderSpecs[i];
                    float ty = TerrainElevation.SampleBaseTerrainHeight(b.X, b.Z, doc);
                    float baseY = Mathf.Min(ty, CloverLakeY) - 0.35f;
                    var basis = Basis.FromEuler(new Vector3((float)(rng.NextDouble() - 0.5) * 0.16f, (float)rng.NextDouble() * Mathf.Tau, (float)(rng.NextDouble() - 0.5) * 0.16f))
                        .ScaledLocal(new Vector3(b.Sx, b.Sy, b.Sz));
                    mm.SetInstanceTransform(i, new Transform3D(basis, new Vector3(b.X, baseY, b.Z)));
                }
                landmarks.AddChild(new MultiMeshInstance3D
                {
                    Name = "MM_NW_ShorelineBoulders",
                    Multimesh = mm,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }
        }

        public static Mesh? LoadSculptedRockPrototype(bool large)
        {
            var proto = LoadNormalizedPrototypeMesh(large ? RockLargeRes : RockMediumRes, null, excludeSkirt: false);
            return proto.Mesh;
        }

        private static IEnumerable<MeshInstance3D> FindAllMeshes(Node root)
        {
            var stack = new Stack<Node>();
            stack.Push(root);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                if (n is MeshInstance3D mi)
                    yield return mi;
                foreach (Node ch in n.GetChildren())
                    stack.Push(ch);
            }
        }

        private static uint StableHash(string s)
        {
            uint h = 2166136261u;
            for (int i = 0; i < s.Length; i++)
            {
                h ^= s[i];
                h *= 16777619u;
            }
            h ^= h >> 13;
            h *= 0x5bd1e995u;
            h ^= h >> 15;
            return h;
        }
    }
}
