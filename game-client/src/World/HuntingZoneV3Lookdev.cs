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
            // Synced 1:1 with Genshin Mondstadt warm golden-afternoon meadow palette; warm sandy mortar softens cobble joints
            mat.SetShaderParameter("grass_hollow_emerald", new Color(0.25f, 0.43f, 0.24f));
            mat.SetShaderParameter("grass_mid_olive", new Color(0.45f, 0.57f, 0.27f));
            mat.SetShaderParameter("grass_sunlit_olive", new Color(0.60f, 0.68f, 0.34f));
            mat.SetShaderParameter("shadow_teal", new Color(0.36f, 0.52f, 0.64f));
            mat.SetShaderParameter("cobble_cream", new Color(0.84f, 0.78f, 0.66f));
            mat.SetShaderParameter("cobble_ochre", new Color(0.76f, 0.69f, 0.57f));
            mat.SetShaderParameter("cobble_slate", new Color(0.70f, 0.66f, 0.58f));
            mat.SetShaderParameter("mortar_moss", new Color(0.67f, 0.61f, 0.50f));
            mat.SetShaderParameter("rock_warm", new Color(0.66f, 0.59f, 0.48f));
            mat.SetShaderParameter("rock_grey", new Color(0.46f, 0.52f, 0.56f));
            mat.SetShaderParameter("rock_crevice", new Color(0.30f, 0.36f, 0.44f));
            mat.SetShaderParameter("shore_sand", new Color(0.80f, 0.73f, 0.56f));
            mat.SetShaderParameter("shore_pebble_dark", new Color(0.36f, 0.35f, 0.31f));
            mat.SetShaderParameter("aerial_haze_color", new Color(0.56f, 0.75f, 0.96f));
            mat.SetShaderParameter("valley_mist_color", new Color(0.78f, 0.89f, 0.99f));
            mat.SetShaderParameter("normal_strength", 0.30f);
            mat.SetShaderParameter("splat_height_contrast", 0.34f);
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
                mat.SetShaderParameter("shallow_turquoise", new Color(0.08f, 0.78f, 0.62f));
                mat.SetShaderParameter("mid_cerulean", new Color(0.04f, 0.50f, 0.68f));
                mat.SetShaderParameter("deep_sapphire", new Color(0.01f, 0.18f, 0.38f));
                mat.SetShaderParameter("foam_color", new Color(0.95f, 0.99f, 1.0f));
                mat.SetShaderParameter("sky_reflect_tint", new Color(0.18f, 0.52f, 0.78f));
                mat.SetShaderParameter("sun_glint_tint", new Color(1.0f, 0.94f, 0.74f));
                mat.SetShaderParameter("flow_speed", 0.28f);
                mat.SetShaderParameter("foam_depth_m", 0.18f);
                mat.SetShaderParameter("deep_depth_m", 1.35f);
                mat.SetShaderParameter("sparkle_strength", 0.82f);
            }
            else
            {
                mat.SetShaderParameter("shallow_turquoise", new Color(0.06f, 0.74f, 0.66f));
                mat.SetShaderParameter("mid_cerulean", new Color(0.02f, 0.44f, 0.78f));
                mat.SetShaderParameter("deep_sapphire", new Color(0.01f, 0.18f, 0.52f));
                mat.SetShaderParameter("foam_color", new Color(0.95f, 0.99f, 1.0f));
                mat.SetShaderParameter("sky_reflect_tint", new Color(0.20f, 0.58f, 0.90f));
                mat.SetShaderParameter("sun_glint_tint", new Color(1.0f, 0.94f, 0.74f));
                mat.SetShaderParameter("flow_speed", 0.48f);
                mat.SetShaderParameter("foam_depth_m", 0.22f);
                mat.SetShaderParameter("deep_depth_m", 2.00f);
                mat.SetShaderParameter("sparkle_strength", 0.78f);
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
            // Warm sun-baked Mondstadt honey-cream limestone (eliminates cool blue-grey stone cast in Shots 02/03/04!)
            mat.SetShaderParameter("limestone_light", new Color(0.94f, 0.86f, 0.72f));
            mat.SetShaderParameter("limestone_warm", new Color(0.84f, 0.74f, 0.58f));
            mat.SetShaderParameter("limestone_cool", new Color(0.72f, 0.66f, 0.56f));
            mat.SetShaderParameter("mortar_soft", new Color(0.56f, 0.50f, 0.41f));
            mat.SetShaderParameter("normal_strength", 0.48f);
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
                    if (!mi.Visible)
                        return;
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

        public static void WarmWeatheredStoneMaterials(Node3D root)
        {
            Color warmTint = new(0.91f, 0.85f, 0.73f);
            foreach (MeshInstance3D mi in FindAllMeshes(root))
            {
                if (mi.Mesh == null) continue;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? orig = mi.GetActiveMaterial(s);
                    if (orig is StandardMaterial3D std)
                    {
                        var copy = (StandardMaterial3D)std.Duplicate();
                        copy.AlbedoColor = new Color(
                            copy.AlbedoColor.R * warmTint.R,
                            copy.AlbedoColor.G * warmTint.G,
                            copy.AlbedoColor.B * warmTint.B,
                            copy.AlbedoColor.A);
                        copy.Roughness = Mathf.Max(copy.Roughness, 0.86f);
                        copy.MetallicSpecular = Mathf.Min(copy.MetallicSpecular, 0.14f);
                        mi.SetSurfaceOverrideMaterial(s, copy);
                    }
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

            // 1. L1 South Gate Piers -> normalized maro_v3_gate_tower.glb (slender warm cream-limestone paired towers)
            if (key == "env:maro-gate-tower")
            {
                PackedScene? scene = LoadSceneCached(GateTowerRes);
                if (scene?.Instantiate() is not Node3D raw)
                    return null;

                ApplyHouseTrimAtlasMaterials(raw);
                Node3D pivot = NormalizeAndGroundKitInstance(raw, new Vector3(2.30f, 6.75f, 2.35f),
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

            // 3. L3 Stone Arch Bridge -> sculpted maro_curved_stone_bridge.glb with CleanBridgeCobbleDeck hidden (zero Z-fighting!)
            if (key == "env:maro-stone-arch-bridge")
            {
                PackedScene? scene = LoadSceneCached(CurvedStoneBridgeRes);
                if (scene?.Instantiate() is not Node3D raw)
                    return null;

                TuneMattePropMaterials(raw, minRoughness: 0.82f, spec: 0.14f);
                if (raw.FindChild("CleanBridgeCobbleDeck", true, false) is MeshInstance3D deckMi)
                    deckMi.Visible = false;

                Node3D pivot = NormalizeAndGroundKitInstance(raw, new Vector3(3.35f, 2.75f, 10.6f),
                    preserveUniformAspect: false, sinkMeters: 0.24f, excludeFoundationSkirt: false);
                pivot.Rotation = new Vector3(0f, Mathf.DegToRad(-1.3f), 0f);
                return WrapPropContainer(prop, pivot);
            }

            // 4. L3 Aqueduct Arches -> warm weathered Mondstadt limestone semicircular arch arcade (replaces blocky white boxes!)
            if (key == "env:maro-aqueduct-arch")
            {
                Node3D archUnit = BuildCloverAqueductArchUnit(prop.Id, spanWidth: 5.55f, archHeight: 4.75f, depth: 1.50f, ruinedEnd: prop.Id == "l3_aqueduct_arch_w1");
                return WrapPropContainer(prop, archUnit);
            }

            return null;
        }

        private static StandardMaterial3D MakeWarmStoneMat(Color col, float rough = 0.88f, float spec = 0.12f) => new()
        {
            AlbedoColor = col,
            Roughness = rough,
            MetallicSpecular = spec,
        };

        private static Node3D BuildCloverAqueductArchUnit(string id, float spanWidth, float archHeight, float depth, bool ruinedEnd)
        {
            var root = new Node3D { Name = $"V3Aqueduct_{id}" };
            Material warmStone = (Material?)CreateStoneCobbleMaterial(2, new Color(0.86f, 0.79f, 0.65f))
                ?? MakeWarmStoneMat(new Color(0.84f, 0.77f, 0.63f), 0.86f);
            Material agedStone = (Material?)CreateStoneCobbleMaterial(3, new Color(0.76f, 0.69f, 0.56f))
                ?? MakeWarmStoneMat(new Color(0.73f, 0.66f, 0.54f), 0.90f);
            var tealGlaze = MakeWarmStoneMat(new Color(0.30f, 0.62f, 0.58f), 0.44f, 0.30f);
            var mossMat = MakeWarmStoneMat(new Color(0.36f, 0.52f, 0.24f), 0.92f, 0.05f);

            var stWarm = new SurfaceTool(); stWarm.Begin(Mesh.PrimitiveType.Triangles);
            var stAged = new SurfaceTool(); stAged.Begin(Mesh.PrimitiveType.Triangles);
            var stTeal = new SurfaceTool(); stTeal.Begin(Mesh.PrimitiveType.Triangles);
            var stMoss = new SurfaceTool(); stMoss.Begin(Mesh.PrimitiveType.Triangles);

            float halfW = spanWidth * 0.5f;
            float pierW = 1.02f;
            float pierH = archHeight * 0.50f;
            float pierCenterX = halfW - pierW * 0.5f;

            foreach (float sx in new[] { -1f, 1f })
            {
                float px = sx * pierCenterX;
                AddBox(stAged, new Vector3(px, 0.24f, 0f), new Vector3(pierW + 0.34f, 0.62f, depth + 0.32f));
                AddBox(stWarm, new Vector3(px, pierH * 0.5f + 0.22f, 0f), new Vector3(pierW, pierH, depth));
                AddBox(stAged, new Vector3(px, pierH + 0.28f, 0f), new Vector3(pierW + 0.26f, 0.26f, depth + 0.24f));
                AddBox(stTeal, new Vector3(px, pierH * 0.58f, depth * 0.5f + 0.02f), new Vector3(0.30f, 0.30f, 0.05f));
                AddBox(stTeal, new Vector3(px, pierH * 0.58f, -depth * 0.5f - 0.02f), new Vector3(0.30f, 0.30f, 0.05f));
            }

            // Smooth extruded semicircular stone arch + solid spandrel wall (zero gaps or jagged steps!)
            float innerR = Mathf.Max(1.05f, pierCenterX - pierW * 0.5f);
            float outerR = innerR + 0.52f;
            float archCenterY = pierH + 0.26f;
            float channelBaseY = archCenterY + outerR + 0.14f;
            const int archSegs = 16;

            AddExtrudedArchSpandrel(stWarm, archCenterY, innerR, channelBaseY, halfW, depth * 0.94f, archSegs);
            AddExtrudedArchRing(stAged, archCenterY, innerR - 0.02f, outerR, depth + 0.10f, archSegs);
            AddExtrudedArchRing(stTeal, archCenterY, innerR - 0.03f, innerR + 0.14f, depth + 0.16f, archSegs);
            // Carved keystone crown block
            AddBox(stAged, new Vector3(0f, archCenterY + (innerR + outerR) * 0.5f + 0.04f, 0f), new Vector3(0.46f, 0.64f, depth + 0.22f));

            float troughW = ruinedEnd ? spanWidth * 0.88f : spanWidth + 0.08f;
            float troughX = ruinedEnd ? 0.20f : 0f;
            AddBox(stAged, new Vector3(troughX, channelBaseY + 0.12f, 0f), new Vector3(troughW, 0.24f, depth + 0.22f));
            AddBox(stWarm, new Vector3(troughX, channelBaseY + 0.40f, depth * 0.42f), new Vector3(troughW, 0.36f, 0.26f));
            AddBox(stWarm, new Vector3(troughX, channelBaseY + 0.40f, -depth * 0.42f), new Vector3(troughW, 0.36f, 0.26f));

            AddBox(stMoss, new Vector3(-halfW * 0.48f, channelBaseY + 0.60f, depth * 0.36f), new Vector3(1.15f, 0.10f, 0.34f));
            AddBox(stMoss, new Vector3(halfW * 0.42f, channelBaseY + 0.60f, -depth * 0.34f), new Vector3(0.95f, 0.10f, 0.32f));
            AddBox(stMoss, new Vector3(0.10f, channelBaseY + 0.61f, depth * 0.38f), new Vector3(0.78f, 0.09f, 0.30f));
            AddBox(stMoss, new Vector3(-pierCenterX, 0.54f, depth * 0.52f), new Vector3(0.78f, 0.14f, 0.26f));
            AddBox(stMoss, new Vector3(pierCenterX, 0.54f, depth * 0.52f), new Vector3(0.72f, 0.12f, 0.24f));

            static void CommitPart(Node3D parent, string nm, SurfaceTool st, Material mat, bool castShadow)
            {
                st.GenerateNormals();
                ArrayMesh mesh = st.Commit();
                parent.AddChild(new MeshInstance3D
                {
                    Name = nm,
                    Mesh = mesh,
                    MaterialOverride = mat,
                    CastShadow = castShadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }

            CommitPart(root, "AqueductWarmStone", stWarm, warmStone, true);
            CommitPart(root, "AqueductAgedStone", stAged, agedStone, true);
            CommitPart(root, "AqueductTealTrim", stTeal, tealGlaze, false);
            CommitPart(root, "AqueductMossCaps", stMoss, mossMat, false);

            ShaderMaterial? waterMat = CreateCloverWaterMaterial(isBasin: true);
            if (waterMat != null)
            {
                root.AddChild(new MeshInstance3D
                {
                    Name = "AqueductTopWater",
                    Mesh = new PlaneMesh { Size = new Vector2(troughW - 0.12f, depth * 0.54f) },
                    MaterialOverride = waterMat,
                    Position = new Vector3(troughX, channelBaseY + 0.44f, 0f),
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }
            return root;
        }

        private static void EmitQuadOutward(SurfaceTool st, Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector2 uvScale)
        {
            // Expects a->b->c->d CCW when viewed from outside; emits Godot CW front-facing triangles.
            st.SetUV(new Vector2(0f, 0f)); st.AddVertex(a);
            st.SetUV(new Vector2(uvScale.X, uvScale.Y)); st.AddVertex(c);
            st.SetUV(new Vector2(uvScale.X, 0f)); st.AddVertex(b);
            st.SetUV(new Vector2(0f, 0f)); st.AddVertex(a);
            st.SetUV(new Vector2(0f, uvScale.Y)); st.AddVertex(d);
            st.SetUV(new Vector2(uvScale.X, uvScale.Y)); st.AddVertex(c);
        }

        private static void AddExtrudedArchRing(SurfaceTool st, float centerY, float innerR, float outerR, float depth, int segs)
        {
            float hz = depth * 0.5f;
            for (int i = 0; i < segs; i++)
            {
                float a0 = Mathf.Pi * (i / (float)segs);
                float a1 = Mathf.Pi * ((i + 1) / (float)segs);
                float xI0 = -Mathf.Cos(a0) * innerR, yI0 = centerY + Mathf.Sin(a0) * innerR;
                float xI1 = -Mathf.Cos(a1) * innerR, yI1 = centerY + Mathf.Sin(a1) * innerR;
                float xO0 = -Mathf.Cos(a0) * outerR, yO0 = centerY + Mathf.Sin(a0) * outerR;
                float xO1 = -Mathf.Cos(a1) * outerR, yO1 = centerY + Mathf.Sin(a1) * outerR;

                Vector3 i0F = new(xI0, yI0,  hz), i1F = new(xI1, yI1,  hz);
                Vector3 o0F = new(xO0, yO0,  hz), o1F = new(xO1, yO1,  hz);
                Vector3 i0B = new(xI0, yI0, -hz), i1B = new(xI1, yI1, -hz);
                Vector3 o0B = new(xO0, yO0, -hz), o1B = new(xO1, yO1, -hz);

                // Front (+Z), Back (-Z), Inner soffit (pointing inward toward arch center), Outer extrados (pointing outward)
                EmitQuadOutward(st, i0F, i1F, o1F, o0F, Vector2.One);
                EmitQuadOutward(st, i1B, i0B, o0B, o1B, Vector2.One);
                EmitQuadOutward(st, i0B, i1B, i1F, i0F, Vector2.One);
                EmitQuadOutward(st, o1B, o0B, o0F, o1F, Vector2.One);
            }
        }

        private static void AddExtrudedArchSpandrel(SurfaceTool st, float centerY, float innerR, float topY, float halfW, float depth, int segs)
        {
            float hz = depth * 0.5f;
            for (int i = 0; i < segs; i++)
            {
                float a0 = Mathf.Pi * (i / (float)segs);
                float a1 = Mathf.Pi * ((i + 1) / (float)segs);
                float x0 = -Mathf.Cos(a0) * innerR, y0 = centerY + Mathf.Sin(a0) * innerR;
                float x1 = -Mathf.Cos(a1) * innerR, y1 = centerY + Mathf.Sin(a1) * innerR;
                EmitQuadOutward(st, new Vector3(x0, y0, hz), new Vector3(x1, y1, hz), new Vector3(x1, topY, hz), new Vector3(x0, topY, hz), Vector2.One);
                EmitQuadOutward(st, new Vector3(x1, y1, -hz), new Vector3(x0, y0, -hz), new Vector3(x0, topY, -hz), new Vector3(x1, topY, -hz), Vector2.One);
                EmitQuadOutward(st, new Vector3(x0, y0, -hz), new Vector3(x1, y1, -hz), new Vector3(x1, y1, hz), new Vector3(x0, y0, hz), Vector2.One);
            }
            // Side vertical haunches connecting innerR out to halfW
            float hWall = topY - centerY;
            if (hWall > 0.05f && halfW > innerR + 0.02f)
            {
                float sideW = halfW - innerR;
                AddBox(st, new Vector3(-innerR - sideW * 0.5f, centerY + hWall * 0.5f, 0f), new Vector3(sideW, hWall, depth));
                AddBox(st, new Vector3( innerR + sideW * 0.5f, centerY + hWall * 0.5f, 0f), new Vector3(sideW, hWall, depth));
            }
        }

        private static void AddBox(SurfaceTool st, Vector3 center, Vector3 size) =>
            AddOrientedBox(st, center, Basis.Identity, size);

        private static void AddOrientedBox(SurfaceTool st, Vector3 center, Basis rot, Vector3 size)
        {
            Vector3 h = size * 0.5f;
            Vector3 P(float x, float y, float z) => center + rot * new Vector3(x * h.X, y * h.Y, z * h.Z);
            Vector2 uvXY = new(Mathf.Max(0.25f, size.X * 0.5f), Mathf.Max(0.25f, size.Y * 0.5f));
            Vector2 uvZY = new(Mathf.Max(0.25f, size.Z * 0.5f), Mathf.Max(0.25f, size.Y * 0.5f));
            Vector2 uvXZ = new(Mathf.Max(0.25f, size.X * 0.5f), Mathf.Max(0.25f, size.Z * 0.5f));
            // Outward CW winding for Godot cull_back
            EmitQuadOutward(st, P(-1, -1,  1), P( 1, -1,  1), P( 1,  1,  1), P(-1,  1,  1), uvXY);
            EmitQuadOutward(st, P( 1, -1, -1), P(-1, -1, -1), P(-1,  1, -1), P( 1,  1, -1), uvXY);
            EmitQuadOutward(st, P( 1, -1,  1), P( 1, -1, -1), P( 1,  1, -1), P( 1,  1,  1), uvZY);
            EmitQuadOutward(st, P(-1, -1, -1), P(-1, -1,  1), P(-1,  1,  1), P(-1,  1, -1), uvZY);
            EmitQuadOutward(st, P(-1,  1,  1), P( 1,  1,  1), P( 1,  1, -1), P(-1,  1, -1), uvXZ);
            EmitQuadOutward(st, P(-1, -1, -1), P( 1, -1, -1), P( 1, -1,  1), P(-1, -1,  1), uvXZ);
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

            // Restrained Genshin Mondstadt sage/emerald/warm-olive canopy tints (zero harsh neon-lime highlights)
            Color[] emeraldTints =
            {
                new(0.76f, 0.84f, 0.68f),
                new(0.82f, 0.84f, 0.64f),
                new(0.72f, 0.82f, 0.68f),
                new(0.80f, 0.82f, 0.62f),
            };

            void AddRootUndergrowth(Vector3 treePos, uint seedHash, bool alwaysAdd)
            {
                if (!alwaysAdd && (seedHash % 3u) != 0u)
                    return;
                float a0 = ((seedHash >> 4) & 0xFFu) / 255f * Mathf.Tau;
                if (rockMdProto.Mesh != null)
                {
                    float rDist = 0.72f + ((seedHash >> 12) & 0xFu) / 15f * 0.45f;
                    float rx = treePos.X + Mathf.Cos(a0) * rDist;
                    float rz = treePos.Z + Mathf.Sin(a0) * rDist;
                    float ry = TerrainElevation.SampleBaseTerrainHeight(rx, rz, doc);
                    float rH = 0.55f + ((seedHash >> 16) & 0xFu) / 15f * 0.42f;
                    rockMediumItems.Add(MakeNormalizedTransform(rockMdProto.Aabb, new Vector3(rx, ry, rz), a0 + 0.8f,
                        new Vector3(rH * 1.25f, rH * 0.72f, rH * 1.15f), false, rH * 0.20f));
                }
                if (berryProto.Mesh != null)
                {
                    float a1 = a0 + 2.15f;
                    float bDist = 0.88f + ((seedHash >> 8) & 0xFu) / 15f * 0.52f;
                    float bx = treePos.X + Mathf.Cos(a1) * bDist;
                    float bz = treePos.Z + Mathf.Sin(a1) * bDist;
                    float by = TerrainElevation.SampleBaseTerrainHeight(bx, bz, doc);
                    bushBerryItems.Add((MakeNormalizedTransform(berryProto.Aabb, new Vector3(bx, by, bz), a1,
                        new Vector3(1.25f, 0.92f, 1.25f), false, 0.16f), new Color(0.62f, 0.78f, 0.48f)));
                }
            }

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
                float rootSink = Mathf.Lerp(0.42f, 0.54f, u0);
                bool nearCameraHero = prop.Id.StartsWith("l4_", StringComparison.Ordinal) ||
                                      prop.Id.StartsWith("windbreak_nw_", StringComparison.Ordinal) ||
                                      prop.Id.StartsWith("l1_", StringComparison.Ordinal) ||
                                      prop.Id.StartsWith("l2_", StringComparison.Ordinal) ||
                                      prop.Id.StartsWith("l3_", StringComparison.Ordinal);

                if (key is "env:maro-broadleaf-tree-a" or "env:maro-broadleaf-tree-b")
                {
                    float targetH = Mathf.Clamp(Mathf.Lerp(6.6f, 10.6f, u0) * Mathf.Clamp(prop.Scale, 0.78f, 1.30f), 6.2f, 11.0f);
                    float widthRatio = Mathf.Lerp(0.80f, 1.06f, u1);
                    Color col = emeraldTints[h % (uint)emeraldTints.Length];
                    if ((h % 5u) < 2u && meshyProto.Mesh != null)
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, pos, yaw, new Vector3(targetH * widthRatio, targetH, targetH * widthRatio), false, rootSink), col));
                    else if (emeraldProto.Mesh != null)
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, yaw, new Vector3(targetH * widthRatio, targetH, targetH * widthRatio), false, rootSink), col));
                    AddRootUndergrowth(pos, h, nearCameraHero);
                }
                else if (key is "env:maro-apricot-tree-a" or "env:maro-apricot-tree-b")
                {
                    bool isHeroWindBell = prop.Id == "l4_wind_bell_apricot";
                    float targetH = isHeroWindBell
                        ? 6.6f
                        : Mathf.Clamp(Mathf.Lerp(6.2f, 9.2f, u0) * Mathf.Clamp(prop.Scale + 0.08f, 0.80f, 1.24f), 6.0f, 9.5f);
                    Color[] warmOliveTints =
                    {
                        new(0.92f, 0.84f, 0.56f),
                        new(0.88f, 0.82f, 0.54f),
                        new(0.86f, 0.84f, 0.60f),
                    };
                    Color col = warmOliveTints[h % (uint)warmOliveTints.Length];
                    if ((h % 3u) == 0u && meshyProto.Mesh != null)
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, pos, yaw, new Vector3(targetH * 0.90f, targetH, targetH * 0.90f), true, rootSink), col));
                    else if (emeraldProto.Mesh != null)
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, yaw, new Vector3(targetH * 0.90f, targetH, targetH * 0.90f), true, rootSink), col));
                    AddRootUndergrowth(pos, h, nearCameraHero);
                }
                else if (key == "env:maro-blossom-tree-pink" && blossomProto.Mesh != null)
                {
                    bool isShrineBlossom = prop.Id == "l4_shrine_blossom";
                    float targetH = isShrineBlossom ? 6.1f : Mathf.Clamp(Mathf.Lerp(6.0f, 8.2f, u0), 5.8f, 8.4f);
                    float sink = isShrineBlossom ? 0.58f : rootSink;
                    Color col = new(0.92f, 0.80f, 0.78f);
                    blossomItems.Add((MakeNormalizedTransform(blossomProto.Aabb, pos, yaw, new Vector3(targetH * 0.84f, targetH, targetH * 0.84f), true, sink), col));
                    AddRootUndergrowth(pos, h, true);
                }
                else if (key is "env:maro-rock-large" or "env:maro-rock-medium" or "env:maro-rock-small")
                {
                    bool useLg = key == "env:maro-rock-large";
                    var rp = useLg ? rockLgProto : rockMdProto;
                    if (rp.Mesh != null)
                    {
                        float sBase = key == "env:maro-rock-large" ? 1.85f : (key == "env:maro-rock-medium" ? 1.15f : 0.62f);
                        float hRock = sBase * Mathf.Clamp(prop.Scale, 0.6f, 1.4f);
                        var xf = MakeNormalizedTransform(rp.Aabb, pos, yaw, new Vector3(hRock * 1.15f, hRock * 0.85f, hRock * 1.10f), false, hRock * 0.16f);
                        if (useLg) rockLargeItems.Add(xf);
                        else rockMediumItems.Add(xf);
                    }
                }
                else if (key is "env:maro-cypress-pine-a" or "env:maro-cypress-pine-b")
                {
                    // Break up identical pine clones (especially the 3-tree row on Shot 05 right shore!)
                    if (prop.Id == "windbreak_nw_tree_03" && blossomProto.Mesh != null)
                    {
                        blossomItems.Add((MakeNormalizedTransform(blossomProto.Aabb, pos, 1.45f, new Vector3(6.6f, 7.2f, 6.6f), true, 0.52f), new Color(0.90f, 0.82f, 0.78f)));
                        AddRootUndergrowth(pos, h, true);
                    }
                    else if (prop.Id == "windbreak_nw_tree_06" && meshyProto.Mesh != null)
                    {
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, pos, 2.85f, new Vector3(6.0f, 6.2f, 6.0f), true, 0.50f), new Color(0.86f, 0.82f, 0.56f)));
                        AddRootUndergrowth(pos, h, true);
                    }
                    else if (prop.Id == "windbreak_nw_tree_01" && emeraldProto.Mesh != null)
                    {
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, 4.10f, new Vector3(7.6f, 9.8f, 7.4f), false, 0.52f), new Color(0.68f, 0.78f, 0.64f)));
                        AddRootUndergrowth(pos, h, true);
                    }
                    else if ((h % 3u) == 0u && meshyProto.Mesh != null)
                    {
                        float targetH = Mathf.Clamp(Mathf.Lerp(6.8f, 9.6f, u0), 6.5f, 10.0f);
                        float targetW = targetH * Mathf.Lerp(0.72f, 0.94f, u1);
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, rootSink), new Color(0.84f, 0.82f, 0.58f)));
                        AddRootUndergrowth(pos, h, nearCameraHero);
                    }
                    else if (emeraldProto.Mesh != null)
                    {
                        float targetH = Mathf.Clamp(Mathf.Lerp(7.2f, 10.6f, u0), 6.8f, 10.8f);
                        float targetW = targetH * Mathf.Lerp(0.56f, 0.86f, u1);
                        Color col = (h % 2u) == 0u ? new Color(0.58f, 0.76f, 0.62f) : new Color(0.68f, 0.80f, 0.60f);
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, rootSink), col));
                        AddRootUndergrowth(pos, h, nearCameraHero);
                    }
                }
                else if (key == "env:maro-flower-bush-lavender" && bLavProto.Mesh != null)
                {
                    float targetW = Mathf.Lerp(1.10f, 1.55f, u0);
                    float targetH = Mathf.Lerp(0.75f, 1.10f, u1);
                    bushLavenderItems.Add((MakeNormalizedTransform(bLavProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.16f), new Color(0.72f, 0.58f, 0.88f)));
                }
                else if (key is "env:maro-bush-a" or "env:maro-bush-b" or "env:maro-bush-c")
                {
                    float targetW = Mathf.Lerp(1.25f, 1.95f, u0);
                    float targetH = Mathf.Lerp(0.95f, 1.48f, u1);
                    bool useBlossom = key == "env:maro-bush-c" || (key == "env:maro-bush-b" && (h % 2u) == 0u);
                    if (useBlossom && bBlossomProto.Mesh != null)
                    {
                        Color col = key == "env:maro-bush-c" ? new Color(0.76f, 0.82f, 0.56f) : new Color(0.70f, 0.80f, 0.52f);
                        bushBlossomItems.Add((MakeNormalizedTransform(bBlossomProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.16f), col));
                    }
                    else if (berryProto.Mesh != null)
                    {
                        Color col = key == "env:maro-bush-b" ? new Color(0.70f, 0.80f, 0.52f) : new Color(0.58f, 0.76f, 0.46f);
                        bushBerryItems.Add((MakeNormalizedTransform(berryProto.Aabb, pos, yaw, new Vector3(targetW, targetH, targetW), false, 0.16f), col));
                    }
                }
            }

            // Enrich empty meadow loops (east_kiln_loop, south_basin_bridge_loop, L3/L4 borders) with natural bushes & mossy field rocks (+0 draw calls!)
            var meadowPocketClusters = new (float X, float Z, float Scale, bool IsRock, int BushKind)[]
            {
                (14.5f, 8.0f, 1.35f, true, 0), (15.8f, 8.8f, 1.65f, false, 0), (13.4f, 7.2f, 1.30f, false, 2),
                (21.5f, 11.5f, 1.40f, true, 0), (22.8f, 10.6f, 1.75f, false, 1), (20.4f, 12.6f, 1.35f, false, 0),
                (9.2f, 13.5f, 1.25f, true, 0), (10.4f, 14.2f, 1.50f, false, 2), (8.2f, 12.4f, 1.40f, false, 0),
                (25.2f, 6.2f, 1.30f, true, 0), (26.3f, 5.4f, 1.55f, false, 1), (18.0f, 17.8f, 1.60f, false, 0),
                (10.8f, -15.5f, 1.30f, true, 0), (11.8f, -14.6f, 1.65f, false, 1), (6.5f, -18.5f, 1.50f, false, 0),
                (-17.5f, 20.0f, 1.45f, true, 0), (-16.2f, 20.9f, 1.70f, false, 0), (-18.6f, 19.2f, 1.35f, false, 2),
                (-23.5f, 25.0f, 1.50f, true, 0), (-22.0f, 26.2f, 1.75f, false, 1), (-24.6f, 24.0f, 1.40f, false, 0),
                (-12.8f, 16.5f, 1.25f, true, 0), (-11.6f, 17.4f, 1.50f, false, 2), (-14.2f, 15.8f, 1.45f, false, 0),
                (4.6f, 29.5f, 1.30f, true, 0), (5.8f, 28.8f, 1.50f, false, 2), (1.8f, 30.8f, 1.25f, false, 1),
                (-13.5f, 28.2f, 1.40f, true, 0), (-14.8f, 27.6f, 1.55f, false, 0), (-2.2f, 33.2f, 1.20f, false, 2),
                (-10.5f, -52.5f, 1.35f, true, 0), (-9.2f, -53.2f, 1.60f, false, 1), (10.5f, -52.5f, 1.35f, true, 0),
                (9.2f, -53.2f, 1.60f, false, 0), (-16.0f, -34.0f, 1.45f, true, 0), (-14.8f, -33.0f, 1.70f, false, 0),
                (-31.5f, -15.0f, 1.35f, true, 0), (-30.4f, -14.2f, 1.55f, false, 2), (-46.5f, -16.8f, 1.20f, true, 0),
                (38.0f, 18.0f, 1.65f, true, 0), (39.5f, 18.8f, 1.70f, false, 1), (45.0f, 29.0f, 1.55f, true, 0),
                (46.2f, 28.0f, 1.65f, false, 0), (34.0f, 28.5f, 1.45f, true, 0), (35.2f, 27.8f, 1.50f, false, 2),
                (0.3f, 26.9f, 1.25f, false, 0), (4.9f, 27.0f, 1.35f, false, 2), (10.0f, 26.8f, 1.30f, false, 1),
                (-13.2f, 26.9f, 1.35f, false, 0), (-17.8f, 26.8f, 1.30f, false, 2),
            };
            for (int i = 0; i < meadowPocketClusters.Length; i++)
            {
                var c = meadowPocketClusters[i];
                float cy = TerrainElevation.SampleBaseTerrainHeight(c.X, c.Z, doc);
                float cyaw = (i * 1.37f) % Mathf.Tau;
                if (c.IsRock)
                {
                    if (rockMdProto.Mesh != null)
                        rockMediumItems.Add(MakeNormalizedTransform(rockMdProto.Aabb, new Vector3(c.X, cy, c.Z), cyaw,
                            new Vector3(c.Scale * 1.15f, c.Scale * 0.72f, c.Scale * 1.05f), false, c.Scale * 0.18f));
                }
                else if (c.BushKind == 2 && bLavProto.Mesh != null)
                {
                    bushLavenderItems.Add((MakeNormalizedTransform(bLavProto.Aabb, new Vector3(c.X, cy, c.Z), cyaw,
                        new Vector3(c.Scale, c.Scale * 0.72f, c.Scale), false, 0.16f), new Color(0.72f, 0.58f, 0.88f)));
                }
                else if (c.BushKind == 1 && bBlossomProto.Mesh != null)
                {
                    bushBlossomItems.Add((MakeNormalizedTransform(bBlossomProto.Aabb, new Vector3(c.X, cy, c.Z), cyaw,
                        new Vector3(c.Scale, c.Scale * 0.78f, c.Scale), false, 0.16f), new Color(0.76f, 0.82f, 0.56f)));
                }
                else if (berryProto.Mesh != null)
                {
                    bushBerryItems.Add((MakeNormalizedTransform(berryProto.Aabb, new Vector3(c.X, cy, c.Z), cyaw,
                        new Vector3(c.Scale, c.Scale * 0.78f, c.Scale), false, 0.16f), new Color(0.60f, 0.78f, 0.48f)));
                }
            }

            // Ground the 5 NW lake island trees + bushes strictly onto the dedicated NWLakeIslandMesh (ZERO floating!)
            if (emeraldProto.Mesh != null && blossomProto.Mesh != null)
            {
                var islandTrees = new (float Dx, float Dz, float H, int Species)[]
                {
                    ( 0.0f,  0.0f, 9.2f, 0),
                    ( 4.2f,  2.5f, 7.6f, 1),
                    (-4.6f, -2.4f, 8.4f, 0),
                    ( 2.2f, -4.0f, 7.2f, 2),
                    (-3.2f,  3.8f, 6.8f, 1),
                };
                for (int i = 0; i < islandTrees.Length; i++)
                {
                    var t = islandTrees[i];
                    float tx = NWIslandCenterX + t.Dx;
                    float tz = NWIslandCenterZ + t.Dz;
                    float islY = SampleDedicatedIslandY(tx, tz);
                    float yaw = i * 1.45f;
                    if (t.Species == 2)
                        blossomItems.Add((MakeNormalizedTransform(blossomProto.Aabb, new Vector3(tx, islY, tz), yaw, new Vector3(t.H * 0.86f, t.H, t.H * 0.86f), true, 0.62f), new Color(0.90f, 0.84f, 0.86f)));
                    else if (t.Species == 1 && meshyProto.Mesh != null)
                        meshyItems.Add((MakeNormalizedTransform(meshyProto.Aabb, new Vector3(tx, islY, tz), yaw, new Vector3(t.H * 0.86f, t.H, t.H * 0.86f), true, 0.62f), new Color(0.84f, 0.84f, 0.60f)));
                    else
                        emeraldItems.Add((MakeNormalizedTransform(emeraldProto.Aabb, new Vector3(tx, islY, tz), yaw, new Vector3(t.H * 0.86f, t.H, t.H * 0.86f), true, 0.62f), new Color(0.74f, 0.82f, 0.66f)));

                    if (berryProto.Mesh != null)
                    {
                        float bx = tx + Mathf.Cos(yaw + 0.7f) * 2.2f;
                        float bz = tz + Mathf.Sin(yaw + 0.7f) * 2.2f;
                        float by = SampleDedicatedIslandY(bx, bz);
                        bushBerryItems.Add((MakeNormalizedTransform(berryProto.Aabb, new Vector3(bx, by, bz), yaw, new Vector3(2.2f, 1.5f, 2.2f), false, 0.25f), new Color(0.60f, 0.78f, 0.48f)));
                    }
                }
            }

            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverTreesEmerald", emeraldProto.Mesh, emeraldProto.AlbedoTex, emeraldItems,
                shadowTint: new Color(0.24f, 0.44f, 0.52f), backlightColor: new Color(0.86f, 0.84f, 0.56f), windStrength: 0.85f, actorPush: 0f, castShadow: true, saturation: 0.66f);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverTreesMeshy", meshyProto.Mesh, meshyProto.AlbedoTex, meshyItems,
                shadowTint: new Color(0.24f, 0.44f, 0.52f), backlightColor: new Color(0.86f, 0.84f, 0.56f), windStrength: 0.85f, actorPush: 0f, castShadow: true, saturation: 0.66f);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverTreesBlossom", blossomProto.Mesh, blossomProto.AlbedoTex, blossomItems,
                shadowTint: new Color(0.46f, 0.42f, 0.54f), backlightColor: new Color(0.94f, 0.86f, 0.80f), windStrength: 0.82f, actorPush: 0f, castShadow: true, saturation: 0.46f);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverBushesBerry", berryProto.Mesh, berryProto.AlbedoTex, bushBerryItems,
                shadowTint: new Color(0.22f, 0.44f, 0.48f), backlightColor: new Color(0.84f, 0.84f, 0.54f), windStrength: 0.45f, actorPush: 0.35f, castShadow: false, saturation: 0.68f);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverBushesBlossom", bBlossomProto.Mesh, bBlossomProto.AlbedoTex, bushBlossomItems,
                shadowTint: new Color(0.22f, 0.44f, 0.48f), backlightColor: new Color(0.84f, 0.84f, 0.54f), windStrength: 0.45f, actorPush: 0.35f, castShadow: false, saturation: 0.68f);
            SpawnBatchedFoliageMultiMesh(floraRoot, "MM_CloverBushesLavender", bLavProto.Mesh, bLavProto.AlbedoTex, bushLavenderItems,
                shadowTint: new Color(0.36f, 0.34f, 0.58f), backlightColor: new Color(0.88f, 0.80f, 0.94f), windStrength: 0.45f, actorPush: 0.35f, castShadow: false, saturation: 0.72f);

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
                sm.SetShaderParameter("backlight_strength", 0.11f);
                sm.SetShaderParameter("wrap_amount", 0.22f);
                sm.SetShaderParameter("rim_strength", 0.06f);
                sm.SetShaderParameter("bounce_lift", 0.09f);
                sm.SetShaderParameter("use_alpha_scissor", 0.0f);
                sm.SetShaderParameter("alpha_scissor", 0.0f);
                sm.SetShaderParameter("albedo_gamma", 1.12f);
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

            // Precompute TRUE visual prop exclusion circles (cap unscaled colliderHalfExtent so 12.5m aqueducts never cut giant bald circles!)
            var propExclusions = new List<(float X, float Z, float R2)>(doc.Props.Count + 8);
            foreach (var p in doc.Props)
            {
                if (!p.BlocksMovement && !p.AssetPath.Contains("bridge") && !p.AssetPath.Contains("stair") && !p.AssetPath.Contains("wall"))
                    continue;
                if (IsBatchedV3FloraProp(p.AssetPath) ||
                    p.AssetPath.Contains("fence") ||
                    p.AssetPath.Contains("lantern") ||
                    p.AssetPath.Contains("ivy") ||
                    p.AssetPath.Contains("sign") ||
                    p.AssetPath.Contains("planter"))
                    continue;

                if (p.AssetPath == "env:maro-aqueduct-arch")
                {
                    // Only exclude the two actual 1.05m stone piers at x +/- 2.22m so lush meadow & clover grow under and right beside the arches!
                    propExclusions.Add((p.X - 2.22f, p.Z, 1.05f * 1.05f));
                    propExclusions.Add((p.X + 2.22f, p.Z, 1.05f * 1.05f));
                    continue;
                }
                if (p.AssetPath == "env:maro-stone-arch-bridge")
                    continue;

                float r = p.AssetPath switch
                {
                    "env:maro-tovin-shrine" => 2.15f,
                    "env:maro-windmill" => 3.55f,
                    "env:maro-gate-tower" => 1.45f,
                    "env:maro-retaining-wall-arch" => 1.05f,
                    _ => Mathf.Clamp(p.ColliderHalfExtent * Mathf.Clamp(p.Scale, 0.3f, 1.2f), 0.35f, 1.55f) + 0.10f,
                };
                propExclusions.Add((p.X, p.Z, r * r));
            }

            bool IsExcluded(float wx, float wz, out string groundId)
            {
                groundId = "clover_meadow";
                if (wx <= CloverLakeShoreX + 1.5f && wz <= CloverLakeShoreZ + 1.5f)
                {
                    float ty = TerrainElevation.SampleBaseTerrainHeight(wx, wz, doc);
                    if (ty < CloverLakeY + 0.16f)
                        return true;
                }

                // Exclude water_basin water interior with tight margin so lush grass & flowers hug the mossy shoreline rocks
                foreach (var s in doc.Structures)
                {
                    if (s.Kind != "water_basin")
                        continue;
                    Vector3 loc = new Basis(Vector3.Up, -s.RotY) * new Vector3(wx - s.X, 0f, wz - s.Z);
                    if (Mathf.Abs(loc.X) <= s.Size.X * 0.5f + 0.20f && Mathf.Abs(loc.Z) <= s.Size.Z * 0.5f + 0.20f)
                        return true;
                }

                // Exclude road surfaces cleanly while feathering grass tufts along outer verges (zero blades jabbing through cobbles!)
                float routeDist = doc.SampleMinRouteDistance(wx, wz, out float halfW, out _, out string matchedGround);
                float effHalfW = matchedGround == "cobble_road" ? halfW * 0.90f : halfW * 0.68f;
                float edgeJitter = 0.24f * Mathf.Sin(wx * 0.62f + wz * 0.49f);
                if (routeDist < effHalfW + 0.12f + edgeJitter)
                    return true;

                // Exclude inner kiln cobble plaza & barrel workyard right around windmill + kiln oven (clean paved workyard in Shot 03!)
                if (Mathf.Abs(wx - 21.0f) < 6.4f && Mathf.Abs(wz + 4.5f) < 5.4f)
                    return true;
                if (Mathf.Abs(wx - 15.6f) < 2.8f && Mathf.Abs(wz + 9.4f) < 2.8f)
                    return true;

                // Exclude solid structure prop footprints
                for (int i = 0; i < propExclusions.Count; i++)
                {
                    var ex = propExclusions[i];
                    float dx = wx - ex.X;
                    float dz = wz - ex.Z;
                    if (dx * dx + dz * dz < ex.R2)
                        return true;
                }

                groundId = doc.ResolveGroundIdAt(wx, wz, out _, out _);
                return false;
            }

            var rng = new Random(20261208);
            float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);

            const int targetGrass = 46000;
            const int targetFlowers = 6000;
            var grassXfs = new List<Transform3D>(targetGrass + 16);
            var grassCols = new List<Color>(targetGrass + 16);
            var flowerXfs = new List<Transform3D>(targetFlowers + 16);
            var flowerCols = new List<Color>(targetFlowers + 16);

            Color[] meadowPal =
            {
                new(0.74f, 0.84f, 0.64f),
                new(0.70f, 0.82f, 0.62f),
                new(0.80f, 0.86f, 0.62f),
                new(0.68f, 0.80f, 0.60f),
            };
            Color[] grainPal =
            {
                new(1.16f, 0.94f, 0.34f),
                new(1.12f, 0.86f, 0.30f),
                new(1.06f, 0.90f, 0.36f),
            };
            Color[] flowerPal =
            {
                new(0.99f, 0.96f, 0.82f), // clover white-cream
                new(0.99f, 0.84f, 0.28f), // buttercup gold
                new(0.94f, 0.68f, 0.80f), // warm meadow pink
                new(0.74f, 0.64f, 0.94f), // dew-basin lavender
            };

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
                    if (nrm.Y < 0.70f)
                        continue;

                    bool isGrain = gid == "golden_grain_terrace" || (cx > 31f && cz > 10f);
                    int clumpCount = isGrain ? 4 + (i % 3) : 3 + (i % 3);
                    for (int k = 0; k < clumpCount && grassXfs.Count < targetGrass; k++)
                    {
                        float gx = k == 0 ? cx : Mathf.Clamp(cx + R(-0.62f, 0.62f), -68f, 68f);
                        float gz = k == 0 ? cz : Mathf.Clamp(cz + R(-0.62f, 0.62f), -68f, 68f);
                        if (k > 0 && IsExcluded(gx, gz, out _))
                            continue;

                        float gy = TerrainElevation.SampleBaseTerrainHeight(gx, gz, doc);
                        float sc = isGrain ? R(1.18f, 1.56f) : R(0.72f, 1.06f);
                        var basis = Basis.FromEuler(new Vector3(R(-0.07f, 0.07f), R(0f, Mathf.Tau), R(-0.07f, 0.07f)))
                            .ScaledLocal(Vector3.One * sc);
                        grassXfs.Add(new Transform3D(basis, new Vector3(gx, gy - 0.025f, gz)));
                        grassCols.Add(isGrain ? grainPal[grassXfs.Count % grainPal.Length] : meadowPal[grassXfs.Count % meadowPal.Length]);

                        if (k == 0 && flowerXfs.Count < targetFlowers && (i % 4 == 0))
                        {
                            float fx = Mathf.Clamp(gx + R(-0.24f, 0.24f), -68f, 68f);
                            float fz = Mathf.Clamp(gz + R(-0.24f, 0.24f), -68f, 68f);
                            float fy = TerrainElevation.SampleBaseTerrainHeight(fx, fz, doc);
                            float fsc = sc * R(0.95f, 1.18f);
                            var fBasis = Basis.FromEuler(new Vector3(0f, R(0f, Mathf.Tau), 0f)).ScaledLocal(Vector3.One * fsc);
                            flowerXfs.Add(new Transform3D(fBasis, new Vector3(fx, fy - 0.02f, fz)));

                            bool nearBasin = gid == "dew_basin_bank" || (Mathf.Abs(fx + 6f) < 12f && Mathf.Abs(fz - 26f) < 10f);
                            Color fCol = nearBasin && (flowerXfs.Count % 2 == 0)
                                ? flowerPal[3]
                                : flowerPal[flowerXfs.Count % flowerPal.Length];
                            flowerCols.Add(fCol);
                        }
                    }
                }
            }

            ScatterCircle(0f, 0f, 0f, 22500, 46000, fullSquare: true);
            ScatterCircle(42f, 24f, 26f, 5200, 11000, fullSquare: false);   // SE Golden grain terraces (Shot 01!)
            ScatterCircle(18f, 6f, 20f, 4500, 9500, fullSquare: false);     // East Kiln Loop & Shot 03 foreground
            ScatterCircle(-3f, 28f, 19f, 5000, 11000, fullSquare: false);   // Shot 04 L3 Dew Basin foreground & banks
            ScatterCircle(-44f, -21f, 16f, 3800, 9000, fullSquare: false);  // Shot 05 L4 Overlook & Tovin Shrine foreground
            ScatterCircle(0f, -58f, 18f, 2800, 7000, fullSquare: false);    // Shot 02 L1 Arrival road verges
            ScatterCircle(-19f, 22f, 16f, 2200, 6000, fullSquare: false);   // South Basin Loop interior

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
            mat.SetShaderParameter("fade_start", 68.0f);
            mat.SetShaderParameter("fade_end", 132.0f);
            mat.SetShaderParameter("crest_glow_strength", isFlower ? 0.14f : 0.18f);
            mat.SetShaderParameter("wind_strength", isFlower ? 1.10f : 0.96f);
            mat.SetShaderParameter("wind_speed", isFlower ? 1.40f : 1.60f);
            // Calibrated 1:1 luminance match to maro_v3_terrain_splat.gdshader (restrained Mondstadt sage-olive)
            mat.SetShaderParameter("grass_deep_olive", new Color(0.20f, 0.37f, 0.17f));
            mat.SetShaderParameter("grass_mid_olive", new Color(0.34f, 0.49f, 0.21f));
            mat.SetShaderParameter("grass_sunlit_olive", new Color(0.46f, 0.58f, 0.25f));
            mat.SetShaderParameter("grass_tip_gold", new Color(0.56f, 0.65f, 0.30f));
            mat.SetShaderParameter("grass_crest_glow", new Color(0.62f, 0.70f, 0.34f));
            mat.SetShaderParameter("shadow_teal", new Color(0.34f, 0.52f, 0.62f));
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
            int bladeCount = isFlower ? 4 : 9;
            for (int b = 0; b < bladeCount; b++)
            {
                float ang = b * (Mathf.Tau / bladeCount) + (float)(rng.NextDouble() - 0.5) * 0.55f;
                float rOff = isFlower ? 0.05f + (float)rng.NextDouble() * 0.14f : 0.04f + (float)rng.NextDouble() * 0.30f;
                float bx = Mathf.Cos(ang) * rOff;
                float bz = Mathf.Sin(ang) * rOff;
                float rx = -Mathf.Sin(ang), rz = Mathf.Cos(ang);
                float fx = Mathf.Cos(ang), fz = Mathf.Sin(ang);

                float h = isFlower ? 0.22f + (float)rng.NextDouble() * 0.10f : 0.16f + (float)rng.NextDouble() * 0.14f;
                float w0 = isFlower ? 0.025f : 0.025f;
                float lean = isFlower ? 0.07f : 0.09f + (float)rng.NextDouble() * 0.10f;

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

        private const float NWIslandCenterX = -98f;
        private const float NWIslandCenterZ = -76f;
        private const float NWIslandRadius = 17.5f;

        private static float SampleDedicatedIslandY(float wx, float wz)
        {
            float dx = wx - NWIslandCenterX;
            float dz = wz - NWIslandCenterZ;
            float ang = Mathf.Atan2(dz, dx);
            float organicR = NWIslandRadius * (0.86f + 0.14f * Mathf.Sin(ang * 3f + 0.6f) + 0.08f * Mathf.Cos(ang * 5f - 0.4f));
            float t = Mathf.Clamp(Mathf.Sqrt(dx * dx + dz * dz) / organicR, 0f, 1.2f);
            float mound = 1.0f - Mathf.SmoothStep(0.08f, 1.0f, t);
            float crest = 0.22f * Mathf.Sin(dx * 0.22f + dz * 0.19f);
            // Smoothly rises from deep seabed (-2.6m) through lake surface (-0.35m) to solid mossy crown (+2.15m)
            return -2.60f + mound * (4.75f + crest);
        }

        private static void BuildNWGreatLakeIsland(Node3D parent, ShaderMaterial splatMat)
        {
            const int segsA = 32;
            const int ringsR = 12;
            int vCount = 1 + segsA * ringsR;
            var verts = new Vector3[vCount];
            var norms = new Vector3[vCount];
            var uvs = new Vector2[vCount];
            var cols = new Color[vCount];

            verts[0] = new Vector3(NWIslandCenterX, SampleDedicatedIslandY(NWIslandCenterX, NWIslandCenterZ), NWIslandCenterZ);
            norms[0] = Vector3.Up;
            uvs[0] = new Vector2(0.5f, 0.5f);
            cols[0] = new Color(0f, 0.92f, 0.08f, 0f);

            for (int ir = 0; ir < ringsR; ir++)
            {
                float frac = (ir + 1) / (float)ringsR;
                for (int ia = 0; ia < segsA; ia++)
                {
                    float ang = (ia / (float)segsA) * Mathf.Tau;
                    float rad = frac * NWIslandRadius * 1.15f;
                    float wx = NWIslandCenterX + Mathf.Cos(ang) * rad;
                    float wz = NWIslandCenterZ + Mathf.Sin(ang) * rad;
                    float wy = SampleDedicatedIslandY(wx, wz);

                    int idx = 1 + ir * segsA + ia;
                    verts[idx] = new Vector3(wx, wy, wz);
                    uvs[idx] = new Vector2(0.5f + Mathf.Cos(ang) * frac * 0.5f, 0.5f + Mathf.Sin(ang) * frac * 0.5f);

                    // Sandy/pebble shore collar -> mossy rock bank -> lush emerald island top
                    float shoreW = 1.0f - Mathf.SmoothStep(CloverLakeY - 0.1f, CloverLakeY + 0.95f, wy);
                    float rockW = Mathf.SmoothStep(CloverLakeY + 0.1f, CloverLakeY + 0.7f, wy) * (1.0f - Mathf.SmoothStep(CloverLakeY + 0.8f, CloverLakeY + 1.55f, wy)) * 0.65f;
                    float grassW = Mathf.Max(0.08f, 1.0f - shoreW * 0.85f - rockW * 0.55f);
                    float sum = grassW + rockW + shoreW;
                    cols[idx] = new Color(0f, grassW / sum, rockW / sum, shoreW / sum);

                    float hx = SampleDedicatedIslandY(wx + 0.5f, wz) - SampleDedicatedIslandY(wx - 0.5f, wz);
                    float hz = SampleDedicatedIslandY(wx, wz + 0.5f) - SampleDedicatedIslandY(wx, wz - 0.5f);
                    norms[idx] = new Vector3(-hx, 1.0f, -hz).Normalized();
                }
            }

            var indices = new List<int>(segsA * 3 + segsA * (ringsR - 1) * 6);
            for (int ia = 0; ia < segsA; ia++)
            {
                int iNext = (ia + 1) % segsA;
                indices.Add(0);
                indices.Add(1 + iNext);
                indices.Add(1 + ia);
            }
            for (int ir = 0; ir < ringsR - 1; ir++)
            {
                for (int ia = 0; ia < segsA; ia++)
                {
                    int iNext = (ia + 1) % segsA;
                    int v00 = 1 + ir * segsA + ia;
                    int v10 = 1 + ir * segsA + iNext;
                    int v01 = 1 + (ir + 1) * segsA + ia;
                    int v11 = 1 + (ir + 1) * segsA + iNext;
                    indices.Add(v00); indices.Add(v10); indices.Add(v01);
                    indices.Add(v10); indices.Add(v11); indices.Add(v01);
                }
            }

            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = verts;
            arrays[(int)Mesh.ArrayType.Normal] = norms;
            arrays[(int)Mesh.ArrayType.TexUV] = uvs;
            arrays[(int)Mesh.ArrayType.Color] = cols;
            arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);

            parent.AddChild(new MeshInstance3D
            {
                Name = "NWLakeIslandMesh",
                Mesh = mesh,
                MaterialOverride = splatMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });

            // Rocky shoreline collar ringing the island right along lake level (visible in Shots 01 & 05!)
            var rockProto = LoadNormalizedPrototypeMesh(RockLargeRes, null, excludeSkirt: false);
            if (rockProto.Mesh != null)
            {
                const int collarCount = 16;
                var mm = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    Mesh = rockProto.Mesh,
                    InstanceCount = collarCount,
                };
                for (int i = 0; i < collarCount; i++)
                {
                    float ang = (i / (float)collarCount) * Mathf.Tau + 0.18f;
                    float rad = NWIslandRadius * (0.68f + 0.14f * Mathf.Sin(ang * 3f + 0.6f));
                    float rx = NWIslandCenterX + Mathf.Cos(ang) * rad;
                    float rz = NWIslandCenterZ + Mathf.Sin(ang) * rad;
                    float ry = Mathf.Min(SampleDedicatedIslandY(rx, rz), CloverLakeY + 0.15f) - 0.35f;
                    float sx = 2.2f + (i % 3) * 0.55f;
                    float sy = 1.05f + (i % 2) * 0.42f;
                    float sz = 2.0f + ((i + 1) % 3) * 0.50f;
                    var basis = Basis.FromEuler(new Vector3(0.06f, ang * 2.1f, -0.05f)).ScaledLocal(new Vector3(sx, sy, sz));
                    mm.SetInstanceTransform(i, new Transform3D(basis, new Vector3(rx, ry, rz)));
                }
                parent.AddChild(new MultiMeshInstance3D
                {
                    Name = "MM_NWLakeIslandShoreRocks",
                    Multimesh = mm,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }
        }

        /// <summary>
        /// Builds a continuous rolling Mondstadt horizon mountain &amp; foothill backdrop ring (<c>r ~ 96–285m</c>),
        /// dipping cleanly across the NW Great Lake bay so eye-level &amp; aerial cameras see ONE cohesive lake
        /// enclosing the dedicated sculpted NW island and distant coastal vista.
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
            float[] radii = { 94f, 108f, 122f, 138f, 156f, 178f, 202f, 228f, 256f, 285f };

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

                    // Organic curved NW Great Lake bay (wide open turquoise cove enclosing NWLakeIslandMesh!)
                    float lakeDir = Mathf.Atan2(wz, wx);
                    float dLake = Mathf.Abs(Mathf.AngleDifference(lakeDir, -2.356f));
                    float shoreWobble = 0.08f * Mathf.Sin(r * 0.045f + ang * 3f);
                    float lakeBayMask = 1.0f - Mathf.SmoothStep(0.32f + shoreWobble, 0.72f + shoreWobble, dLake);

                    // Multi-octave angular alpine ridge silhouette (avoids smooth uniform sine humps)
                    float r1 = 1.0f - Mathf.Abs(Mathf.Sin(ang * 4.5f + 0.6f));
                    float r2 = 1.0f - Mathf.Abs(Mathf.Cos(ang * 9.5f - 1.1f));
                    float r3 = 0.5f + 0.5f * Mathf.Sin(ang * 17f + r * 0.03f);
                    float hillWave = 0.28f + 0.52f * r1 * r1 + 0.34f * r2 + 0.16f * r3;
                    float ridgeProfile = Mathf.Pow(tR, 1.45f);

                    float targetH;
                    if (ir == 0)
                    {
                        float edgeH = TerrainElevation.SampleBaseTerrainHeight(
                            Mathf.Clamp(wx, -98f, 98f), Mathf.Clamp(wz, -98f, 98f), doc) - 0.85f;
                        targetH = Mathf.Lerp(edgeH, -2.8f, lakeBayMask);
                    }
                    else
                    {
                        float landH = Mathf.Lerp(1.6f, 52.0f, ridgeProfile) * Mathf.Clamp(hillWave, 0.20f, 1.35f);
                        // Far NW shoreline rises cleanly beyond r = 152..215m (never cuts the open cove in two!)
                        float farShoreT = Mathf.SmoothStep(152f + shoreWobble * 85f, 215f, r);
                        float lakeSectorH = Mathf.Lerp(-3.2f, 40.0f * Mathf.Clamp(hillWave, 0.25f, 1.35f), farShoreT);
                        targetH = Mathf.Lerp(landH, lakeSectorH, lakeBayMask);
                    }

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

            BuildNWGreatLakeIsland(backdrop, splatMat);
        }

        /// <summary>
        /// Spawns visual-only hero landmarks OUTSIDE chunk prop IDs so <c>CloverSouthGateVerify</c>
        /// prop counts and ground-delta checks remain 100% intact:
        /// - L1 Graceful semicircular warm-limestone Toll-Arch + hanging wrought-iron lanterns &amp; banners
        /// - L2 Domed terracotta Hearth-Kiln oven + rustic timber lean-to workshop canopy + ceramic pots
        /// - L3 North Dew Basin curved aqueduct feeder arches + sparkling waterfall cascades
        /// - Pastoral meadow stone field walls &amp; timber fences framing the rolling loops
        /// - L4 NW Lake lookout quay + shoreline boulders
        /// </summary>
        private static void BuildCloverHeroLandmarks(Node3D parent, UnifiedMapDocument doc)
        {
            var landmarks = new Node3D { Name = "CloverV3HeroLandmarks" };
            parent.AddChild(landmarks);

            // 1. L1 Graceful Semicircular Limestone Toll-Arch spanning between l1_gate_pier_w (-5.2, -56) and l1_gate_pier_e (+5.2, -56)
            // (Replaces heavy fortified gate_arch_bridge.glb — ZERO floating black iron portcullis bar & lighter Mondstadt welcome silhouette!)
            BuildL1GracefulTollArch(landmarks, doc);

            // 1b. L2 Old Hearth-Kiln Mill Precinct: terracotta domed kiln oven + rustic timber lean-to workshop + firewood & pottery
            BuildL2KilnMillPrecinct(landmarks, doc);

            // 1c. L3 Dew Basin North Feeder Arches + Sparkling Waterfall Ribbons & Plunge Foam (maro_v3_river.gdshader water_mode=1 & 2)
            BuildL3BasinFeederArchesAndWaterfalls(landmarks, doc);

            // 1d. Pastoral meadow stone field walls & timber rail fences adding layered landscape structure in Shot 01
            BuildMeadowFieldDetails(landmarks, doc);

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

        private static void BuildL1GracefulTollArch(Node3D landmarks, UnifiedMapDocument doc)
        {
            float gateY = TerrainElevation.SampleBaseTerrainHeight(0f, -56f, doc);
            var archNode = new Node3D { Name = "L1_OverheadGateArch", Position = new Vector3(0f, gateY, -56f) };
            landmarks.AddChild(archNode);

            Material warmStone = (Material?)CreateStoneCobbleMaterial(2, new Color(0.86f, 0.79f, 0.65f))
                ?? MakeWarmStoneMat(new Color(0.86f, 0.79f, 0.65f), 0.86f);
            Material trimStone = (Material?)CreateStoneCobbleMaterial(3, new Color(0.78f, 0.71f, 0.58f))
                ?? MakeWarmStoneMat(new Color(0.76f, 0.69f, 0.56f), 0.88f);
            Material terraTile = LoadCleanMaterial("mat_roof_terracotta")
                ?? MakeWarmStoneMat(new Color(0.74f, 0.36f, 0.24f), 0.78f);
            var cloverGold = MakeWarmStoneMat(new Color(0.38f, 0.62f, 0.32f), 0.58f, 0.20f);
            var ironMat = MakeWarmStoneMat(new Color(0.18f, 0.19f, 0.22f), 0.55f, 0.45f);
            var lanternGlow = new StandardMaterial3D
            {
                AlbedoColor = new Color(1.0f, 0.88f, 0.48f),
                EmissionEnabled = true,
                Emission = new Color(1.0f, 0.80f, 0.34f),
                EmissionEnergyMultiplier = 2.4f,
                Roughness = 0.25f,
            };

            var stStone = new SurfaceTool(); stStone.Begin(Mesh.PrimitiveType.Triangles);
            var stTrim = new SurfaceTool(); stTrim.Begin(Mesh.PrimitiveType.Triangles);
            var stTerra = new SurfaceTool(); stTerra.Begin(Mesh.PrimitiveType.Triangles);
            var stClover = new SurfaceTool(); stClover.Begin(Mesh.PrimitiveType.Triangles);
            var stIron = new SurfaceTool(); stIron.Begin(Mesh.PrimitiveType.Triangles);
            var stGlow = new SurfaceTool(); stGlow.Begin(Mesh.PrimitiveType.Triangles);

            // Compact, continuous warm Mondstadt limestone arch bridging between the paired towers (zero dark segments or floating bar!)
            const int segs = 18;
            float innerR = 4.25f;
            float outerR = 5.05f;
            float centerY = 1.15f; // spring at x=+-4.25, y ~ 3.50m; crown soffit at y=5.40m, outer crest at 6.20m
            float depth = 1.24f;
            float hz = depth * 0.5f;
            float aStart = Mathf.DegToRad(34f);
            float aEnd = Mathf.Pi - aStart;

            for (int i = 0; i < segs; i++)
            {
                float a0 = Mathf.Lerp(aStart, aEnd, i / (float)segs);
                float a1 = Mathf.Lerp(aStart, aEnd, (i + 1) / (float)segs);
                float xI0 = -Mathf.Cos(a0) * innerR, yI0 = centerY + Mathf.Sin(a0) * innerR;
                float xI1 = -Mathf.Cos(a1) * innerR, yI1 = centerY + Mathf.Sin(a1) * innerR;
                float xO0 = -Mathf.Cos(a0) * outerR, yO0 = centerY + Mathf.Sin(a0) * outerR;
                float xO1 = -Mathf.Cos(a1) * outerR, yO1 = centerY + Mathf.Sin(a1) * outerR;

                Vector3 i0F = new(xI0, yI0,  hz), i1F = new(xI1, yI1,  hz);
                Vector3 o0F = new(xO0, yO0,  hz), o1F = new(xO1, yO1,  hz);
                Vector3 i0B = new(xI0, yI0, -hz), i1B = new(xI1, yI1, -hz);
                Vector3 o0B = new(xO0, yO0, -hz), o1B = new(xO1, yO1, -hz);

                EmitQuadOutward(stStone, i0F, i1F, o1F, o0F, Vector2.One);
                EmitQuadOutward(stStone, i1B, i0B, o0B, o1B, Vector2.One);
                EmitQuadOutward(stTrim,  i0B, i1B, i1F, i0F, Vector2.One);
                EmitQuadOutward(stTrim,  o1B, o0B, o0F, o1F, Vector2.One);

                // Subtle warm stone coping molding crowning the arch extrados
                float rCap0 = outerR, rCap1 = outerR + 0.22f;
                float capHz = hz + 0.14f;
                Vector3 c0F = new(-Mathf.Cos(a0) * rCap0, centerY + Mathf.Sin(a0) * rCap0, capHz);
                Vector3 c1F = new(-Mathf.Cos(a1) * rCap0, centerY + Mathf.Sin(a1) * rCap0, capHz);
                Vector3 c0T = new(-Mathf.Cos(a0) * rCap1, centerY + Mathf.Sin(a0) * rCap1, capHz);
                Vector3 c1T = new(-Mathf.Cos(a1) * rCap1, centerY + Mathf.Sin(a1) * rCap1, capHz);
                Vector3 c0B = new(c0F.X, c0F.Y, -capHz), c1B = new(c1F.X, c1F.Y, -capHz);
                Vector3 c0TB = new(c0T.X, c0T.Y, -capHz), c1TB = new(c1T.X, c1T.Y, -capHz);
                EmitQuadOutward(stTerra, c0F, c1F, c1T, c0T, new Vector2(0.5f, 0.35f));
                EmitQuadOutward(stTerra, c1B, c0B, c0TB, c1TB, new Vector2(0.5f, 0.35f));
                EmitQuadOutward(stTerra, c1TB, c0TB, c0T, c1T, new Vector2(0.5f, 0.5f));
            }

            // Carved clover keystone crest medallion at arch crown (echoes Concept Art 02)
            float crownY = centerY + (innerR + outerR) * 0.5f + 0.08f;
            AddBox(stTrim, new Vector3(0f, crownY, 0f), new Vector3(1.12f, 1.06f, depth + 0.28f));
            foreach (var off in new[] { new Vector2(0f, 0.16f), new Vector2(0f, -0.16f), new Vector2(-0.16f, 0f), new Vector2(0.16f, 0f) })
            {
                AddBox(stClover, new Vector3(off.X, crownY + off.Y, depth * 0.5f + 0.16f), new Vector3(0.20f, 0.20f, 0.05f));
                AddBox(stClover, new Vector3(off.X, crownY + off.Y, -depth * 0.5f - 0.16f), new Vector3(0.20f, 0.20f, 0.05f));
            }

            // Two graceful curved wrought-iron hanging lantern brackets mounted cleanly to the inner pier walls
            foreach (float sx in new[] { -1f, 1f })
            {
                float wallX = sx * 4.05f;
                float armX = sx * 3.38f;
                AddBox(stIron, new Vector3(wallX - sx * 0.34f, 3.92f, 0f), new Vector3(0.76f, 0.08f, 0.08f));
                AddOrientedBox(stIron, new Vector3(wallX - sx * 0.22f, 3.68f, 0f),
                    Basis.FromEuler(new Vector3(0f, 0f, sx * 0.65f)), new Vector3(0.62f, 0.07f, 0.07f));
                AddBox(stIron, new Vector3(armX, 3.66f, 0f), new Vector3(0.06f, 0.46f, 0.06f));
                AddBox(stIron, new Vector3(armX, 3.42f, 0f), new Vector3(0.40f, 0.10f, 0.40f));
                AddBox(stGlow, new Vector3(armX, 3.16f, 0f), new Vector3(0.28f, 0.42f, 0.28f));
                AddBox(stIron, new Vector3(armX, 2.90f, 0f), new Vector3(0.34f, 0.08f, 0.34f));
            }

            // Slim inner support cores tucked invisibly inside the flanking towers (supports arch from 82m away in Shot 04!)
            AddBox(stTrim, new Vector3(-5.2f, 2.0f, 0f), new Vector3(1.25f, 4.0f, 1.25f));
            AddBox(stTrim, new Vector3(5.2f, 2.0f, 0f), new Vector3(1.25f, 4.0f, 1.25f));

            static void Commit(Node3D parent, string nm, SurfaceTool st, Material mat, bool shadow)
            {
                st.GenerateNormals();
                parent.AddChild(new MeshInstance3D
                {
                    Name = nm,
                    Mesh = st.Commit(),
                    MaterialOverride = mat,
                    CastShadow = shadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }

            Commit(archNode, "L1_TollArchStone", stStone, warmStone, true);
            Commit(archNode, "L1_TollArchTrim", stTrim, trimStone, true);
            Commit(archNode, "L1_TollArchRoofTiles", stTerra, terraTile, true);
            Commit(archNode, "L1_TollArchCloverCrest", stClover, cloverGold, false);
            Commit(archNode, "L1_TollArchLanternIron", stIron, ironMat, false);
            Commit(archNode, "L1_TollArchLanternGlow", stGlow, lanternGlow, false);
        }

        private static void BuildL2KilnMillPrecinct(Node3D landmarks, UnifiedMapDocument doc)
        {
            var precinct = new Node3D { Name = "L2_HearthKilnPrecinct" };
            landmarks.AddChild(precinct);

            Material brickTerra = LoadCleanMaterial("mat_roof_terracotta")
                ?? MakeWarmStoneMat(new Color(0.76f, 0.38f, 0.24f), 0.84f);
            Material warmStone = (Material?)CreateStoneCobbleMaterial(2, new Color(0.84f, 0.77f, 0.63f))
                ?? MakeWarmStoneMat(new Color(0.82f, 0.75f, 0.61f), 0.88f);
            Material oakTimber = LoadCleanMaterial("mat_oak_timber")
                ?? MakeWarmStoneMat(new Color(0.46f, 0.31f, 0.19f), 0.86f);
            var ceramicTeal = MakeWarmStoneMat(new Color(0.32f, 0.64f, 0.60f), 0.38f, 0.38f);
            var emberGlow = new StandardMaterial3D
            {
                AlbedoColor = new Color(1.0f, 0.56f, 0.14f),
                EmissionEnabled = true,
                Emission = new Color(1.0f, 0.46f, 0.08f),
                EmissionEnergyMultiplier = 3.0f,
                Roughness = 0.4f,
            };

            var stBrick = new SurfaceTool(); stBrick.Begin(Mesh.PrimitiveType.Triangles);
            var stStone = new SurfaceTool(); stStone.Begin(Mesh.PrimitiveType.Triangles);
            var stWood = new SurfaceTool(); stWood.Begin(Mesh.PrimitiveType.Triangles);
            var stTeal = new SurfaceTool(); stTeal.Begin(Mesh.PrimitiveType.Triangles);
            var stEmber = new SurfaceTool(); stEmber.Begin(Mesh.PrimitiveType.Triangles);

            // 1. Domed Terracotta Brick Hearth-Kiln Oven at (15.6, -9.4) facing SW toward Shot 03 camera (9, 7, 12)
            float kilnX = 15.6f, kilnZ = -9.4f;
            float kilnY = TerrainElevation.SampleBaseTerrainHeight(kilnX, kilnZ, doc);
            Vector3 kBase = new(kilnX, kilnY, kilnZ);
            var kilnRot = Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(-38f), 0f));

            // Stepped ashlar limestone base + horizontal masonry band rings
            AddCylinderPrism(stStone, kBase + new Vector3(0f, -0.10f, 0f), 2.48f, 2.38f, 0.76f, 16);
            var domeRings = new (float Y0, float R0, float R1, float H)[]
            {
                (0.62f, 2.24f, 2.16f, 0.62f),
                (1.24f, 2.16f, 1.88f, 0.62f),
                (1.86f, 1.88f, 1.40f, 0.58f),
                (2.44f, 1.40f, 0.84f, 0.48f),
                (2.92f, 0.84f, 0.48f, 0.34f),
            };
            foreach (var dr in domeRings)
                AddCylinderPrism(stBrick, kBase + new Vector3(0f, dr.Y0, 0f), dr.R0, dr.R1, dr.H, 16);
            // Stone masonry belt course around dome waist for authentic brick-and-stone craft
            AddCylinderPrism(stStone, kBase + new Vector3(0f, 1.18f, 0f), 2.22f, 2.20f, 0.14f, 16);

            // Square stone-capped chimney flue rising from back crown of kiln dome
            AddOrientedBox(stStone, kBase + kilnRot * new Vector3(0f, 3.60f, -0.25f), kilnRot, new Vector3(0.88f, 1.15f, 0.88f));
            AddOrientedBox(stBrick, kBase + kilnRot * new Vector3(0f, 4.22f, -0.25f), kilnRot, new Vector3(1.10f, 0.22f, 1.10f));

            // Arched stone firebox mouth facing SW toward Shot 03 camera with glowing ember hearth inside
            AddOrientedBox(stStone, kBase + kilnRot * new Vector3(-0.78f, 0.92f, 2.02f), kilnRot, new Vector3(0.40f, 1.35f, 0.78f));
            AddOrientedBox(stStone, kBase + kilnRot * new Vector3( 0.78f, 0.92f, 2.02f), kilnRot, new Vector3(0.40f, 1.35f, 0.78f));
            AddOrientedBox(stStone, kBase + kilnRot * new Vector3( 0.0f,  1.66f, 2.02f), kilnRot, new Vector3(2.00f, 0.38f, 0.84f));
            AddOrientedBox(stStone, kBase + kilnRot * new Vector3( 0.0f,  0.34f, 2.18f), kilnRot, new Vector3(2.14f, 0.26f, 1.00f));
            // Glowing ember hearth interior (sits cleanly recessed in the firebox mouth!)
            AddOrientedBox(stEmber, kBase + kilnRot * new Vector3( 0.0f,  0.86f, 1.94f), kilnRot, new Vector3(1.14f, 0.90f, 0.34f));

            // Firewood rack & logs right next to the kiln oven
            Vector3 logSpot = kBase + kilnRot * new Vector3(2.65f, 0f, 0.95f);
            AddOrientedBox(stWood, logSpot + new Vector3(0f, 0.68f, 0f), kilnRot, new Vector3(1.38f, 0.12f, 0.90f));
            AddOrientedBox(stWood, logSpot + kilnRot * new Vector3(-0.62f, 0.35f, 0f), kilnRot, new Vector3(0.14f, 0.72f, 0.80f));
            AddOrientedBox(stWood, logSpot + kilnRot * new Vector3( 0.62f, 0.35f, 0f), kilnRot, new Vector3(0.14f, 0.72f, 0.80f));
            for (int r = 0; r < 3; r++)
                for (int c = 0; c < 4; c++)
                    AddOrientedBox(stWood, logSpot + kilnRot * new Vector3(-0.36f + c * 0.24f, 0.14f + r * 0.16f, 0f), kilnRot, new Vector3(0.18f, 0.14f, 0.72f));

            // 2. Rustic Timber Lean-To Workshop Shelter on east side of windmill terrace at (26.6, -7.6)
            float shX = 26.6f, shZ = -7.6f;
            float shY = TerrainElevation.SampleBaseTerrainHeight(shX, shZ, doc);
            Vector3 sBase = new(shX, shY, shZ);
            var shRot = Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(-24f), 0f));

            AddOrientedBox(stWood, sBase + shRot * new Vector3(-1.55f, 1.32f, -1.05f), shRot, new Vector3(0.20f, 2.75f, 0.20f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3( 1.55f, 1.32f, -1.05f), shRot, new Vector3(0.20f, 2.75f, 0.20f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3(-1.55f, 1.05f,  1.05f), shRot, new Vector3(0.20f, 2.20f, 0.20f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3( 1.55f, 1.05f,  1.05f), shRot, new Vector3(0.20f, 2.20f, 0.20f));
            var roofTilt = shRot * Basis.FromEuler(new Vector3(Mathf.DegToRad(16f), 0f, 0f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3(0f, 2.38f, 0f), roofTilt, new Vector3(3.65f, 0.14f, 2.75f));
            AddOrientedBox(stBrick, sBase + shRot * new Vector3(0f, 2.54f, 0f), roofTilt, new Vector3(3.80f, 0.20f, 2.92f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3(-0.35f, 0.82f, -0.35f), shRot, new Vector3(1.95f, 0.12f, 0.78f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3(-1.15f, 0.40f, -0.35f), shRot, new Vector3(0.14f, 0.80f, 0.68f));
            AddOrientedBox(stWood, sBase + shRot * new Vector3( 0.45f, 0.40f, -0.35f), shRot, new Vector3(0.14f, 0.80f, 0.68f));

            var jars = new (Vector3 Pos, float R, float H, bool Teal)[]
            {
                (kBase + kilnRot * new Vector3(-1.85f, 0f, 1.65f), 0.34f, 0.72f, true),
                (kBase + kilnRot * new Vector3(-2.35f, 0f, 1.25f), 0.28f, 0.56f, false),
                (kBase + kilnRot * new Vector3( 1.65f, 0f, 1.85f), 0.32f, 0.66f, false),
                (sBase + shRot * new Vector3( 1.15f, 0f, 0.45f), 0.36f, 0.78f, true),
                (sBase + shRot * new Vector3( 0.72f, 0f, 0.88f), 0.28f, 0.58f, false),
                (sBase + shRot * new Vector3(-0.40f, 0.88f, -0.35f), 0.22f, 0.46f, true),
            };
            foreach (var j in jars)
            {
                SurfaceTool stJ = j.Teal ? stTeal : stBrick;
                AddCylinderPrism(stJ, j.Pos, j.R * 0.72f, j.R, j.H * 0.55f, 10);
                AddCylinderPrism(stJ, j.Pos + new Vector3(0f, j.H * 0.55f, 0f), j.R, j.R * 0.55f, j.H * 0.35f, 10);
                AddCylinderPrism(stJ, j.Pos + new Vector3(0f, j.H * 0.90f, 0f), j.R * 0.62f, j.R * 0.68f, j.H * 0.12f, 10);
            }

            static void Commit(Node3D parent, string nm, SurfaceTool st, Material mat, bool shadow)
            {
                st.GenerateNormals();
                parent.AddChild(new MeshInstance3D
                {
                    Name = nm,
                    Mesh = st.Commit(),
                    MaterialOverride = mat,
                    CastShadow = shadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                });
            }

            Commit(precinct, "L2_KilnBrickAndRoof", stBrick, brickTerra, true);
            Commit(precinct, "L2_KilnStoneBase", stStone, warmStone, true);
            Commit(precinct, "L2_KilnTimberWorkshop", stWood, oakTimber, true);
            Commit(precinct, "L2_KilnCeramicJars", stTeal, ceramicTeal, false);
            Commit(precinct, "L2_KilnEmberHearth", stEmber, emberGlow, false);
        }

        private static void AddCylinderPrism(SurfaceTool st, Vector3 baseCenter, float rBot, float rTop, float height, int segs)
        {
            Vector3 topCenter = baseCenter + new Vector3(0f, height, 0f);
            float circum = Mathf.Tau * Mathf.Max(rBot, rTop);
            float uRepeats = Mathf.Max(1f, circum * 0.45f);
            float vH = Mathf.Max(0.25f, height * 0.75f);
            for (int i = 0; i < segs; i++)
            {
                float u0 = (i / (float)segs) * uRepeats;
                float u1 = ((i + 1) / (float)segs) * uRepeats;
                float a0 = (i / (float)segs) * Mathf.Tau;
                float a1 = ((i + 1) / (float)segs) * Mathf.Tau;
                Vector3 b0 = baseCenter + new Vector3(Mathf.Cos(a0) * rBot, 0f, Mathf.Sin(a0) * rBot);
                Vector3 b1 = baseCenter + new Vector3(Mathf.Cos(a1) * rBot, 0f, Mathf.Sin(a1) * rBot);
                Vector3 t0 = topCenter + new Vector3(Mathf.Cos(a0) * rTop, 0f, Mathf.Sin(a0) * rTop);
                Vector3 t1 = topCenter + new Vector3(Mathf.Cos(a1) * rTop, 0f, Mathf.Sin(a1) * rTop);
                st.SetUV(new Vector2(u0, 0f)); st.AddVertex(b0);
                st.SetUV(new Vector2(u1, 0f)); st.AddVertex(b1);
                st.SetUV(new Vector2(u1, vH)); st.AddVertex(t1);
                st.SetUV(new Vector2(u0, 0f)); st.AddVertex(b0);
                st.SetUV(new Vector2(u1, vH)); st.AddVertex(t1);
                st.SetUV(new Vector2(u0, vH)); st.AddVertex(t0);
                st.SetUV(new Vector2(0.5f, 0.5f)); st.AddVertex(topCenter);
                st.SetUV(new Vector2(0.5f + Mathf.Cos(a0) * 0.5f, 0.5f + Mathf.Sin(a0) * 0.5f)); st.AddVertex(t0);
                st.SetUV(new Vector2(0.5f + Mathf.Cos(a1) * 0.5f, 0.5f + Mathf.Sin(a1) * 0.5f)); st.AddVertex(t1);
            }
        }

        private static void BuildL3BasinFeederArchesAndWaterfalls(Node3D landmarks, UnifiedMapDocument doc)
        {
            float basinGroundY = TerrainElevation.SampleBaseTerrainHeight(-6f, 26f, doc);
            float basinWaterY = basinGroundY + 0.06f;

            // Two warm curved limestone aqueduct cascade arches flanking the north rim of Dew Basin (without blocking x=-6 bridge!)
            foreach (var fa in new (string Id, float X)[] { ("feeder_w", -9.5f), ("feeder_e", -2.5f) })
            {
                float fy = TerrainElevation.SampleBaseTerrainHeight(fa.X, 21.8f, doc);
                Node3D arch = BuildCloverAqueductArchUnit(fa.Id, spanWidth: 3.35f, archHeight: 3.15f, depth: 1.05f, ruinedEnd: false);
                arch.Position = new Vector3(fa.X, fy - 0.10f, 21.85f);
                landmarks.AddChild(arch);
            }

            // Grounded warm-stone bridgehead abutment ramps seamlessly seating both ends of maro_curved_stone_bridge into the cobble paths
            Material abutmentMat = (Material?)CreateStoneCobbleMaterial(3, new Color(0.80f, 0.73f, 0.60f))
                ?? MakeWarmStoneMat(new Color(0.80f, 0.73f, 0.60f), 0.86f);
            var stAbut = new SurfaceTool();
            stAbut.Begin(Mesh.PrimitiveType.Triangles);
            foreach (float bz in new[] { 20.65f, 31.35f })
            {
                float by = TerrainElevation.SampleBaseTerrainHeight(-6f, bz, doc);
                AddBox(stAbut, new Vector3(-6.0f, by + 0.10f, bz), new Vector3(3.25f, 0.42f, 1.35f));
                AddBox(stAbut, new Vector3(-6.0f, by + 0.02f, bz + (bz > 26f ? 0.85f : -0.85f)), new Vector3(3.45f, 0.22f, 0.85f));
            }
            stAbut.GenerateNormals();
            landmarks.AddChild(new MeshInstance3D
            {
                Name = "L3_BridgeheadAbutments",
                Mesh = stAbut.Commit(),
                MaterialOverride = abutmentMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });

            Shader? wfShader = LoadShaderCached(RiverWaterShaderRes);
            if (wfShader == null)
                return;

            var wfRibbonMat = new ShaderMaterial { Shader = wfShader };
            wfRibbonMat.SetShaderParameter("water_mode", 1);
            wfRibbonMat.SetShaderParameter("shallow_turquoise", new Color(0.18f, 0.84f, 0.78f));
            wfRibbonMat.SetShaderParameter("deep_sapphire", new Color(0.06f, 0.42f, 0.78f));
            wfRibbonMat.SetShaderParameter("foam_color", new Color(0.96f, 0.99f, 1.0f));
            wfRibbonMat.SetShaderParameter("flow_speed", 1.20f);

            var wfFoamMat = new ShaderMaterial { Shader = wfShader };
            wfFoamMat.SetShaderParameter("water_mode", 2);
            wfFoamMat.SetShaderParameter("shallow_turquoise", new Color(0.24f, 0.88f, 0.82f));
            wfFoamMat.SetShaderParameter("foam_color", new Color(0.96f, 0.99f, 1.0f));

            var ribbonXfs = new List<Transform3D>();
            var foamXfs = new List<Transform3D>();
            foreach (float rx in new[] { -9.5f, -2.5f })
            {
                ribbonXfs.Add(new Transform3D(Basis.Identity, new Vector3(rx, basinWaterY + 1.18f, 22.65f)));
                foamXfs.Add(new Transform3D(Basis.Identity, new Vector3(rx, basinWaterY + 0.03f, 22.88f)));
            }
            var mmRibbon = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                Mesh = new QuadMesh { Size = new Vector2(0.76f, 2.45f), Material = wfRibbonMat },
                InstanceCount = ribbonXfs.Count,
            };
            var mmFoam = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                Mesh = new CylinderMesh { TopRadius = 0.92f, BottomRadius = 1.08f, Height = 0.05f, RadialSegments = 16, Material = wfFoamMat },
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

        private static void BuildMeadowFieldDetails(Node3D landmarks, UnifiedMapDocument doc)
        {
            // Pastoral rustic timber pasture rail fences tucked cleanly along SE golden grain terrace contours (1 draw call, zero floating stone bars!)
            Material woodFenceMat = LoadCleanMaterial("mat_oak_timber")
                ?? MakeWarmStoneMat(new Color(0.52f, 0.37f, 0.23f), 0.88f);

            var fenceXfs = new List<Transform3D>();
            var fenceSpecs = new (float X0, float Z0, float X1, float Z1)[]
            {
                (34.0f, 14.5f, 47.0f, 13.5f),
                (35.0f, 24.0f, 48.0f, 23.0f),
                ( 9.5f, 14.5f, 21.5f, 17.0f),
                (-24.5f, 22.0f, -15.5f, 28.5f),
            };
            foreach (var f in fenceSpecs)
            {
                Vector2 a = new(f.X0, f.Z0);
                Vector2 b = new(f.X1, f.Z1);
                float totalLen = a.DistanceTo(b);
                int bays = Mathf.Max(2, Mathf.RoundToInt(totalLen / 2.2f));
                float yaw = -Mathf.Atan2(b.Y - a.Y, b.X - a.X);
                var bayRot = Basis.FromEuler(new Vector3(0f, yaw, 0f));
                for (int i = 0; i <= bays; i++)
                {
                    Vector2 p = a.Lerp(b, i / (float)bays);
                    float gy = TerrainElevation.SampleBaseTerrainHeight(p.X, p.Y, doc);
                    fenceXfs.Add(new Transform3D(bayRot.ScaledLocal(new Vector3(0.14f, 0.94f, 0.14f)), new Vector3(p.X, gy + 0.40f, p.Y)));
                    if (i < bays)
                    {
                        Vector2 pm = a.Lerp(b, (i + 0.5f) / bays);
                        float gym = TerrainElevation.SampleBaseTerrainHeight(pm.X, pm.Y, doc);
                        float segL = totalLen / bays;
                        fenceXfs.Add(new Transform3D(bayRot.ScaledLocal(new Vector3(segL, 0.08f, 0.08f)), new Vector3(pm.X, gym + 0.70f, pm.Y)));
                        fenceXfs.Add(new Transform3D(bayRot.ScaledLocal(new Vector3(segL, 0.08f, 0.08f)), new Vector3(pm.X, gym + 0.36f, pm.Y)));
                    }
                }
            }

            if (fenceXfs.Count > 0)
            {
                var mm = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    Mesh = new BoxMesh { Size = Vector3.One, Material = woodFenceMat },
                    InstanceCount = fenceXfs.Count,
                };
                for (int i = 0; i < fenceXfs.Count; i++) mm.SetInstanceTransform(i, fenceXfs[i]);
                landmarks.AddChild(new MultiMeshInstance3D { Name = "MM_MeadowRailFences", Multimesh = mm, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            }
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
