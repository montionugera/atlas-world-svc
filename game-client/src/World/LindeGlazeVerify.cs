using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// F-268 / E-013 standalone Godot 4.7 Forward+ verifier for Linde Glaze M7 FINAL.
    /// Loads res://assets/models/env/linde-glaze/linde_glaze_m7_masterplan.glb, populates lush
    /// MultiMesh sakura/cypress/lavender/hydrangea flora &amp; porcelain lanterns across terraces and
    /// outer hillsides, adds drifting sakura-petal &amp; fountain-spray GpuParticles3D, spawns 12
    /// grounded 1.30 m Linde folk NPCs (maro_folk_girl), validates 6/6 unoccluded sightlines,
    /// walkable routes &amp; seam welds, GPU &lt;= 25 ms, draws &lt;= 2500, and renders V1..V6.
    /// </summary>
    public sealed partial class LindeGlazeVerify : Node3D
    {
        private const string Tag = "[LindeGlazeVerify]";
        private const string GlbResPath = "res://assets/models/env/linde-glaze/linde_glaze_m7_masterplan.glb";
        private const string PorcelainShaderRes = "res://assets/shaders/linde_porcelain_glaze.gdshader";
        private const string WaterGlassShaderRes = "res://assets/shaders/linde_water_glass.gdshader";
        private const string FoliageShaderRes = "res://assets/shaders/linde_spring_foliage.gdshader";
        private const string TerrainStoneShaderRes = "res://assets/shaders/linde_terrain_stone.gdshader";
        private const string SkyCloudsShaderRes = "res://assets/shaders/maro_sky_clouds.gdshader";
        private int _failures;
        private SubViewport? _vp;

        [DllImport("libc", EntryPoint = "_exit")]
        private static extern void PosixExit(int status);

        private sealed record CameraSpec(
            string FileName,
            string ViewId,
            Vector3 Pos,
            Vector3 LookAt,
            float Fov,
            Aabb TargetAabb,
            string[] SubjectPrefixes);

        public override async void _Ready()
        {
            try
            {
                await RunAsync();
            }
            catch (Exception ex)
            {
                Report($"no exception escaped verifier ({ex.GetType().Name}: {ex.Message})", false);
                GD.PrintErr(ex.StackTrace);
            }

            int exitCode = _failures == 0 ? 0 : 1;
            GD.Print(_failures == 0 ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL ({_failures} case(s))");
            Console.Out.Flush();
            Console.Error.Flush();
            if (!OS.HasFeature("windows"))
            {
                PosixExit(exitCode);
                return;
            }
            GetTree().Quit(exitCode);
        }

        private async Task RunAsync()
        {
            PackedScene? packed = ResourceLoader.Load<PackedScene>(GlbResPath);
            if (!Report($"imported GLB PackedScene loads ({GlbResPath})", packed != null))
                return;

            Node? rootNode = packed!.Instantiate();
            if (!Report("GLB instantiates Node3D root", rootNode is Node3D))
                return;
            var m1Root = (Node3D)rootNode!;

            // Verify required canonical zone & landmark meshes
            string[] requiredNodes =
            {
                "LG_Terrain_Terraces",
                "LG_DistantHills",
                "LG_Avenues_GardenWalks",
                "LG_LowerPlaza_Fountain",
                "LG_Wisteria_Gazebo",
                "LG_Market_Stalls",
                "LG_Foreground_Kiln",
                "LG_Colonnade_Promenade",
                "LG_Colonnade_EastWing",
                "LG_KilnQuarter",
                "LG_GuildHall_Civic",
                "LG_Conservatory_Dome",
                "LG_Conservatory_Turrets",
                "LG_Windmill_NW",
                "LG_Stairs_All",
                "LG_Garden_FlowerBeds",
                "LG_Trees_Cypress",
                "LG_Trees_Blossom",
                "LG_Perimeter_ColonnadeAndBalustrade",
                "LG_Portal_Gateways",
            };
            foreach (string req in requiredNodes)
                Report($"required landmark node present ({req})", m1Root.FindChild(req, true, false) is MeshInstance3D);

            int m6CraftNodes = m1Root.FindChildren("LG_M6_*", nameof(MeshInstance3D), true, false).Count;
            Report($"M6 instanced townhouse/pavilion/pergola craft nodes present (found={m6CraftNodes})", m6CraftNodes >= 25);

            // Verify NO outer fortress wall / circular moat
            var forbidden = m1Root.FindChildren("*", nameof(Node), true, false)
                .Where(n =>
                {
                    string nm = n.Name.ToString();
                    return nm.Contains("CurtainWall", StringComparison.OrdinalIgnoreCase)
                        || nm.Contains("Moat", StringComparison.OrdinalIgnoreCase)
                        || nm.Contains("Bastion", StringComparison.OrdinalIgnoreCase)
                        || nm.Contains("FortressWall", StringComparison.OrdinalIgnoreCase);
                }).ToList();
            Report($"no outer fortress wall or circular moat present (found={forbidden.Count})", forbidden.Count == 0);

            // Build SubViewport with luminous perpetual-spring Forward+ environment (MSAA 4x + Depth Fog + Bloom)
            var vp = new SubViewport
            {
                Size = new Vector2I(1600, 900),
                OwnWorld3D = true,
                World3D = new World3D(),
                Msaa3D = Viewport.Msaa.Msaa4X,
                RenderTargetUpdateMode = SubViewport.UpdateMode.Always,
            };
            AddChild(vp);
            vp.AddChild(m1Root);
            _vp = vp;

            var sun = new DirectionalLight3D
            {
                RotationDegrees = new Vector3(-23f, 58f, 0f),
                LightColor = new Color(1.0f, 0.90f, 0.74f),
                LightEnergy = 1.68f,
                LightAngularDistance = 1.8f,
                ShadowEnabled = true,
                DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel4Splits,
                DirectionalShadowMaxDistance = 580f,
                ShadowBias = 0.025f,
                ShadowNormalBias = 0.75f,
                ShadowBlur = 2.0f,
            };
            m1Root.AddChild(sun);

            var fillSun = new DirectionalLight3D
            {
                RotationDegrees = new Vector3(-45f, -130f, 0f),
                LightColor = new Color(0.58f, 0.78f, 1.0f),
                LightEnergy = 0.24f,
                ShadowEnabled = false,
            };
            m1Root.AddChild(fillSun);

            var skyMat = new ProceduralSkyMaterial
            {
                SkyTopColor = new Color(0.11f, 0.44f, 0.90f),
                SkyHorizonColor = new Color(0.78f, 0.92f, 1.0f),
                SkyCurve = 0.14f,
                SkyEnergyMultiplier = 1.15f,
                GroundBottomColor = new Color(0.26f, 0.46f, 0.28f),
                GroundHorizonColor = new Color(0.74f, 0.88f, 0.98f),
                SunAngleMax = 28f,
            };
            Material activeSkyMat = skyMat;
            if (ResourceLoader.Exists(SkyCloudsShaderRes) && GD.Load<Shader>(SkyCloudsShaderRes) is { } skyCloudsShader)
            {
                var cloudMat = new ShaderMaterial { Shader = skyCloudsShader };
                cloudMat.SetShaderParameter("sky_top_color", new Color(0.10f, 0.42f, 0.89f));
                cloudMat.SetShaderParameter("sky_mid_color", new Color(0.32f, 0.68f, 0.97f));
                cloudMat.SetShaderParameter("horizon_color", new Color(0.79f, 0.92f, 0.99f));
                cloudMat.SetShaderParameter("ground_color", new Color(0.38f, 0.56f, 0.48f));
                cloudMat.SetShaderParameter("cloud_lit_color", new Color(1.0f, 0.99f, 0.96f));
                cloudMat.SetShaderParameter("cloud_shadow_color", new Color(0.60f, 0.75f, 0.92f));
                cloudMat.SetShaderParameter("sun_color", new Color(1.0f, 0.95f, 0.82f));
                cloudMat.SetShaderParameter("cloud_coverage", 0.44f);
                cloudMat.SetShaderParameter("cloud_softness", 0.24f);
                cloudMat.SetShaderParameter("sun_halo_strength", 0.34f);
                activeSkyMat = cloudMat;
            }

            var env = new Godot.Environment
            {
                BackgroundMode = Godot.Environment.BGMode.Sky,
                Sky = new Sky { SkyMaterial = activeSkyMat },
                AmbientLightSource = Godot.Environment.AmbientSource.Sky,
                AmbientLightColor = new Color(0.62f, 0.78f, 0.99f),
                AmbientLightSkyContribution = 0.52f,
                AmbientLightEnergy = 0.44f,
                TonemapMode = Godot.Environment.ToneMapper.Aces,
                TonemapExposure = 0.96f,
                TonemapWhite = 5.4f,
                SsaoEnabled = true,
                SsaoRadius = 1.80f,
                SsaoIntensity = 2.35f,
                SsaoPower = 1.50f,
                GlowEnabled = true,
                GlowIntensity = 0.20f,
                GlowStrength = 0.65f,
                GlowBloom = 0.04f,
                GlowHdrThreshold = 1.14f,
                FogEnabled = true,
                FogMode = Godot.Environment.FogModeEnum.Depth,
                FogLightColor = new Color(0.68f, 0.86f, 1.00f),
                FogDepthBegin = 185f,
                FogDepthEnd = 740f,
                FogDepthCurve = 1.0f,
                FogDensity = 0.72f,
                FogAerialPerspective = 0.88f,
                FogSkyAffect = 0.04f,
                AdjustmentEnabled = true,
                AdjustmentBrightness = 1.00f,
                AdjustmentContrast = 1.11f,
                AdjustmentSaturation = 1.00f,
            };
            m1Root.AddChild(new WorldEnvironment { Environment = env });

            // Apply M4 custom Forward+ shaders (preserving GLB albedo textures & linear COLOR_0) + collect geometry
            ConfigureMaterialsAndCollectMeshes(
                m1Root,
                out var allMeshes,
                out var terrainVcTris,
                out var walkableTris,
                out var obstacleTris);

            // Spawn warm non-shadow-casting OmniLight3D accents at kiln hearths & porcelain lanterns
            SpawnHearthAndLanternLights(m1Root);

            // Prototype D bounds & height verification
            VerifyPrototypeDBounds(m1Root);

            // Wait one frame for transforms & physics space
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            // Hide coarse legacy M1/M3 geometric tree placeholders (replaced visually by M7 MultiMesh flora)
            foreach (string legacyTree in new[] { "LG_Trees_Cypress", "LG_Trees_Blossom" })
            {
                if (m1Root.FindChild(legacyTree, true, false) is Node3D lt)
                    lt.Visible = false;
            }

            // Spawn 12 grounded 1.30 m Linde folk NPCs (maro_folk_girl) across Lower Plaza, Bazaar, Colonnade, Kiln & Conservatory
            SpawnPlayerProxies(m1Root, allMeshes);

            var cam = new Camera3D { Current = true, Near = 0.2f, Far = 2800f };
            m1Root.AddChild(cam);

            // 6 Canonical Cameras (V1=Ref04 plaza, V2..V4=Ref06 panels, V5=Ref06 overview, V6=High oblique plan proving all 4 tiers & 3 portals)
            var cameras = new CameraSpec[]
            {
                new(
                    "V1_LowerPlazaFountain.png",
                    "V1_LowerPlazaFountain",
                    Pos: new Vector3(-4.2f, 11.8f, 87.8f),
                    LookAt: new Vector3(-1.2f, 4.4f, 14.0f),
                    Fov: 64f,
                    TargetAabb: new Aabb(new Vector3(-9f, 0.2f, 54f), new Vector3(18f, 8.0f, 20f)),
                    SubjectPrefixes: new[] { "LG_LowerPlaza_Fountain", "LG_Wisteria_Gazebo", "LG_Market_Stalls", "LG_Foreground_Kiln", "LG_Avenues_GardenWalks" }
                ),
                new(
                    "V2_ColonnadeGardenWalk.png",
                    "V2_ColonnadeGardenWalk",
                    Pos: new Vector3(57.50f, SampleWalkableY(allMeshes, 57.50f, 39.20f) + 2.45f, 39.20f),
                    LookAt: new Vector3(16.0f, 8.8f, 23.0f),
                    Fov: 68f,
                    TargetAabb: new Aabb(new Vector3(26f, 6.0f, 26f), new Vector3(20f, 5.5f, 14f)),
                    SubjectPrefixes: new[] { "LG_Colonnade_Promenade", "LG_Colonnade_EastWing", "LG_Avenues_GardenWalks", "LG_Garden_FlowerBeds", "LG_Trees_Cypress", "LG_Perimeter_ColonnadeAndBalustrade" }
                ),
                new(
                    "V3_KilnWorkshopQuarter.png",
                    "V3_KilnWorkshopQuarter",
                    Pos: new Vector3(-37.5f, 20.5f, 8.5f),
                    LookAt: new Vector3(-60.0f, 16.0f, -11.5f),
                    Fov: 69f,
                    TargetAabb: new Aabb(new Vector3(-70f, 13.5f, -20f), new Vector3(22f, 13.0f, 18f)),
                    SubjectPrefixes: new[] { "LG_KilnQuarter", "LG_Windmill_NW", "LG_Portal_Gateways", "LG_Avenues_GardenWalks" }
                ),
                new(
                    "V4_GuildHallAndConservatory.png",
                    "V4_GuildHallAndConservatory",
                    Pos: new Vector3(19.5f, 36.2f, 26.5f),
                    LookAt: new Vector3(18.5f, 19.6f, -27.5f),
                    Fov: 74f,
                    TargetAabb: new Aabb(new Vector3(-4f, 14.0f, -54f), new Vector3(48f, 32f, 44f)),
                    SubjectPrefixes: new[] { "LG_GuildHall_Civic", "LG_Conservatory_Dome", "LG_Conservatory_Turrets", "LG_Avenues_GardenWalks", "LG_Stairs_All" }
                ),
                new(
                    "V5_AmphitheaterOverview.png",
                    "V5_AmphitheaterOverview",
                    Pos: new Vector3(-2.0f, 44.0f, 184.0f),
                    LookAt: new Vector3(0.0f, 15.0f, -14.0f),
                    Fov: 52f,
                    TargetAabb: new Aabb(new Vector3(-90f, 0.0f, -68f), new Vector3(180f, 56f, 148f)),
                    SubjectPrefixes: new[] { "LG_LowerPlaza_Fountain", "LG_Wisteria_Gazebo", "LG_Conservatory_Dome", "LG_GuildHall_Civic", "LG_KilnQuarter", "LG_Colonnade_", "LG_Perimeter_", "LG_Portal_", "LG_Avenues_GardenWalks" }
                ),
                new(
                    "V6_TopDownPlan.png",
                    "V6_TopDownPlan",
                    Pos: new Vector3(0.0f, 234.0f, 10.0f),
                    LookAt: new Vector3(0.0f, 8.0f, -8.0f),
                    Fov: 58f,
                    TargetAabb: new Aabb(new Vector3(-90f, 0.0f, -68f), new Vector3(180f, 45f, 148f)),
                    SubjectPrefixes: new[] { "LG_Terrain_Terraces", "LG_Avenues_GardenWalks", "LG_LowerPlaza_Fountain", "LG_Conservatory_Dome", "LG_Perimeter_", "LG_Portal_" }
                ),
            };

            // Populate M7 MultiMesh sakura, cypress, hydrangea, lavender & porcelain lanterns (clearing routes, buildings & sightlines!)
            PopulateM7FloraAndLanterns(m1Root, allMeshes, obstacleTris, cameras);

            // Spawn drifting pink sakura petals & sparkling fountain spray mist VFX
            SpawnM7SakuraPetals(m1Root);

            // Sightline occlusion gate (6/6 must pass with 0% blocked rays)
            VerifySightlines(m1Root, allMeshes, cameras);

            // Automated walkable route & ground-seam continuity gate (blocked=False, terrainPoke=False, maxStep <= 0.30m)
            VerifyWalkableRoutesAndSeams(terrainVcTris, walkableTris, obstacleTris);

            // Measure GPU frame time & draw calls on V5 panoramic load (worst-case whole-town view)
            cam.Fov = cameras[4].Fov;
            cam.Position = cameras[4].Pos;
            cam.LookAt(cameras[4].LookAt, Vector3.Up);
            await MeasureGpuAndDrawCalls(vp);

            // Render all 6 canonical plates when ATLAS_RENDER_LINDE_GLAZE or LINDE_OUT_DIR is set
            string outDir = OS.GetEnvironment("ATLAS_RENDER_LINDE_GLAZE");
            if (string.IsNullOrEmpty(outDir))
                outDir = OS.GetEnvironment("LINDE_OUT_DIR");
            if (!string.IsNullOrEmpty(outDir))
            {
                System.IO.Directory.CreateDirectory(outDir);
                foreach (CameraSpec c in cameras)
                {
                    cam.Fov = c.Fov;
                    cam.Position = c.Pos;
                    cam.LookAt(c.LookAt, Vector3.Up);
                    await SaveView(outDir, c.FileName);
                }
            }
        }

        private readonly record struct Tri3(Vector3 A, Vector3 B, Vector3 C, float MinX, float MaxX, float MinY, float MaxY, float MinZ, float MaxZ)
        {
            public static Tri3 From(Vector3 a, Vector3 b, Vector3 c) => new(
                a, b, c,
                Mathf.Min(a.X, Mathf.Min(b.X, c.X)),
                Mathf.Max(a.X, Mathf.Max(b.X, c.X)),
                Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y)),
                Mathf.Max(a.Y, Mathf.Max(b.Y, c.Y)),
                Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z)),
                Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z)));
        }

        private void ConfigureMaterialsAndCollectMeshes(
            Node3D m1Root,
            out List<(string Name, Aabb Bounds, Vector3[] Tris)> meshes,
            out List<Tri3> terrainVcTris,
            out List<Tri3> walkableTris,
            out List<Tri3> obstacleTris)
        {
            Shader? porcelainShader = ResourceLoader.Exists(PorcelainShaderRes) ? GD.Load<Shader>(PorcelainShaderRes) : null;
            Shader? waterGlassShader = ResourceLoader.Exists(WaterGlassShaderRes) ? GD.Load<Shader>(WaterGlassShaderRes) : null;
            Shader? foliageShader = ResourceLoader.Exists(FoliageShaderRes) ? GD.Load<Shader>(FoliageShaderRes) : null;
            Shader? terrainStoneShader = ResourceLoader.Exists(TerrainStoneShaderRes) ? GD.Load<Shader>(TerrainStoneShaderRes) : null;

            Report($"M4 shader loads ({PorcelainShaderRes})", porcelainShader != null);
            Report($"M4 shader loads ({WaterGlassShaderRes})", waterGlassShader != null);
            Report($"M4 shader loads ({FoliageShaderRes})", foliageShader != null);
            Report($"M4 shader loads ({TerrainStoneShaderRes})", terrainStoneShader != null);

            Vector3 fountainCenter = new(0f, 0.8f, 62.5f);
            if (m1Root.FindChild("LG_LowerPlaza_Fountain", true, false) is MeshInstance3D fountainMi)
                fountainCenter = (fountainMi.GlobalTransform * fountainMi.GetAabb()).GetCenter();

            Vector3 domeCenter = new(0f, 40.7f, -64.4f);
            if (m1Root.FindChild("LG_Conservatory_Dome", true, false) is MeshInstance3D domeMi)
                domeCenter = (domeMi.GlobalTransform * domeMi.GetAabb()).GetCenter();

            var shaderMatCache = new Dictionary<string, ShaderMaterial>(StringComparer.Ordinal);
            Material BuildM4Material(string rname, StandardMaterial3D? std)
            {
                Texture2D? albTex = std?.AlbedoTexture;
                string cacheKey = $"{rname}|{albTex?.GetInstanceId() ?? 0}";
                if (shaderMatCache.TryGetValue(cacheKey, out ShaderMaterial? cached))
                    return cached;

                Color baseCol = std?.AlbedoColor ?? Colors.White;
                ShaderMaterial? sm = null;

                if (terrainStoneShader != null && (rname is "LG_Terrain_VC" or "LG_Stone_Cream" or "LG_Limestone_Terrace" or "LG_Stone_Riser"))
                {
                    sm = new ShaderMaterial { Shader = terrainStoneShader, ResourceName = rname };
                    int mode = rname == "LG_Terrain_VC" ? 0 : (rname == "LG_Stone_Cream" ? 1 : 2);
                    sm.SetShaderParameter("surface_mode", mode);
                    sm.SetShaderParameter("use_albedo_tex", albTex != null);
                    if (albTex != null) sm.SetShaderParameter("albedo_tex", albTex);
                    sm.SetShaderParameter("base_color", baseCol);
                }
                else if (waterGlassShader != null && (rname is "LG_Fountain_Water" or "LG_Water_Foam" or "LG_Conservatory_Glass"))
                {
                    sm = new ShaderMaterial { Shader = waterGlassShader, ResourceName = rname };
                    int mode = rname == "LG_Fountain_Water" ? 0 : (rname == "LG_Water_Foam" ? 1 : 2);
                    sm.SetShaderParameter("material_mode", mode);
                    sm.SetShaderParameter("fountain_center", fountainCenter);
                    sm.SetShaderParameter("dome_center", domeCenter);
                }
                else if (foliageShader != null && (rname is "LG_FlowerBeds_VC" or "LG_Sakura_Pink" or "LG_Wisteria_Purple" or "LG_Hydrangea_Blue" or "LG_Cypress_Green"))
                {
                    sm = new ShaderMaterial { Shader = foliageShader, ResourceName = rname };
                    int kind = rname switch
                    {
                        "LG_Sakura_Pink" => 1,
                        "LG_Wisteria_Purple" => 2,
                        "LG_Hydrangea_Blue" => 3,
                        "LG_Cypress_Green" => 4,
                        _ => 0,
                    };
                    sm.SetShaderParameter("foliage_kind", kind);
                }
                else if (porcelainShader != null)
                {
                    int mode = rname switch
                    {
                        "LG_Cobalt_Glaze" or "LG_Cobalt_Tile" => 1,
                        "LG_Delft_Tile" => 2,
                        "LG_Kiln_Brick" or "LG_Kiln_TrimBrick" => 3,
                        "LG_Antique_Gold" => 4,
                        "LG_Kiln_FireGlow" => 5,
                        "LG_Timber_Warm" or "LG_Door_DarkWood" or "LG_Awning_Cream" => 6,
                        "LG_Vault_Shadow" => 7,
                        "LG_Window_WarmGlow" => 8,
                        _ => 0,
                    };
                    sm = new ShaderMaterial { Shader = porcelainShader, ResourceName = rname };
                    sm.SetShaderParameter("surface_mode", mode);
                    sm.SetShaderParameter("use_albedo_tex", albTex != null);
                    if (albTex != null) sm.SetShaderParameter("albedo_tex", albTex);
                    sm.SetShaderParameter("base_color", baseCol);
                    sm.SetShaderParameter("base_roughness", std?.Roughness ?? 0.36f);
                    sm.SetShaderParameter("base_metallic", std?.Metallic ?? 0.0f);
                }

                if (sm != null)
                {
                    shaderMatCache[cacheKey] = sm;
                    return sm;
                }

                if (std != null)
                {
                    var fallback = (StandardMaterial3D)std.Duplicate();
                    fallback.VertexColorIsSrgb = false;
                    return fallback;
                }
                return new StandardMaterial3D();
            }

            meshes = new List<(string Name, Aabb Bounds, Vector3[] Tris)>();
            terrainVcTris = new List<Tri3>();
            walkableTris = new List<Tri3>();
            obstacleTris = new List<Tri3>();
            var stack = new Stack<Node>();
            stack.Push(m1Root);
            while (stack.Count > 0)
            {
                Node cur = stack.Pop();
                foreach (Node ch in cur.GetChildren()) stack.Push(ch);
                if (cur is not MeshInstance3D mi || mi.Mesh == null) continue;

                string mName = mi.Name.ToString();
                Transform3D xf = mi.GlobalTransform;
                Vector3[] faces = mi.Mesh.GetFaces();
                for (int i = 0; i < faces.Length; i++) faces[i] = xf * faces[i];
                meshes.Add((mName, xf * mi.GetAabb(), faces));

                bool isWalkMesh = mName is "LG_Avenues_GardenWalks" or "LG_Stairs_All" or "LG_Portal_Gateways"
                    or "LG_GuildHall_Civic" or "LG_Conservatory_Turrets";

                if (mi.Mesh is not ArrayMesh am) continue;
                for (int s = 0; s < am.GetSurfaceCount(); s++)
                {
                    Material? mat = mi.GetSurfaceOverrideMaterial(s) ?? am.SurfaceGetMaterial(s);
                    string rname = mat?.ResourceName ?? "";
                    if (mat is StandardMaterial3D std)
                    {
                        mi.SetSurfaceOverrideMaterial(s, BuildM4Material(rname, std));
                    }

                    if (mName == "LG_DistantHills") continue;
                    var arr = am.SurfaceGetArrays(s);
                    var verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var idxs = arr[(int)Mesh.ArrayType.Index].AsInt32Array();
                    if (verts == null || verts.Length == 0) continue;

                    bool isTerrainVc = mName == "LG_Terrain_Terraces" && rname.Contains("Terrain_VC", StringComparison.OrdinalIgnoreCase);
                    int count = (idxs != null && idxs.Length > 0) ? idxs.Length : verts.Length;
                    for (int k = 0; k + 2 < count; k += 3)
                    {
                        int i0 = (idxs != null && idxs.Length > 0) ? idxs[k] : k;
                        int i1 = (idxs != null && idxs.Length > 0) ? idxs[k + 1] : k + 1;
                        int i2 = (idxs != null && idxs.Length > 0) ? idxs[k + 2] : k + 2;
                        Vector3 a = xf * verts[i0];
                        Vector3 b = xf * verts[i1];
                        Vector3 c = xf * verts[i2];
                        Vector3 n = (b - a).Cross(c - a);
                        if (n.LengthSquared() < 1e-6f) continue;
                        var tri = Tri3.From(a, b, c);
                        float ny = Mathf.Abs(n.Normalized().Y);
                        if (isTerrainVc)
                        {
                            if (ny >= 0.55f) terrainVcTris.Add(tri);
                            continue;
                        }
                        if (isWalkMesh && ny >= 0.72f)
                        {
                            walkableTris.Add(tri);
                            continue;
                        }
                        obstacleTris.Add(tri);
                    }
                }
            }
            GD.Print($"{Tag}   INFO  Applied M4 ShaderMaterial overrides across {shaderMatCache.Count} unique surface presets");
        }

        private void SpawnHearthAndLanternLights(Node3D m1Root)
        {
            var clusters = new List<Vector3>();
            foreach (Node n in m1Root.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is not MeshInstance3D mi || mi.Mesh is not ArrayMesh am) continue;
                Transform3D xf = mi.GlobalTransform;
                for (int s = 0; s < am.GetSurfaceCount(); s++)
                {
                    Material? mat = am.SurfaceGetMaterial(s);
                    if (mat == null || !mat.ResourceName.Contains("FireGlow", StringComparison.OrdinalIgnoreCase))
                        continue;
                    var arr = am.SurfaceGetArrays(s);
                    var verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    if (verts == null || verts.Length == 0) continue;
                    foreach (Vector3 lv in verts)
                    {
                        Vector3 wv = xf * lv;
                        if (clusters.All(c => c.DistanceSquaredTo(wv) > 12.25f))
                            clusters.Add(wv);
                    }
                }
            }

            int spawned = 0;
            foreach (Vector3 pos in clusters.Take(22))
            {
                var light = new OmniLight3D
                {
                    Position = pos + new Vector3(0f, 0.55f, 0.55f),
                    LightColor = new Color(1.0f, 0.45f, 0.08f),
                    LightEnergy = 4.2f,
                    OmniRange = 8.5f,
                    OmniAttenuation = 1.35f,
                    ShadowEnabled = false,
                };
                m1Root.AddChild(light);
                spawned++;
            }

            // Spawn deterministic fountain spray particles so cascading water arcs read cleanly in V1
            if (m1Root.FindChild("LG_LowerPlaza_Fountain", true, false) is MeshInstance3D ftnMi)
            {
                Vector3 fc = (ftnMi.GlobalTransform * ftnMi.GetAabb()).GetCenter();
                var dropImg = Image.CreateEmpty(32, 32, false, Image.Format.Rgba8);
                for (int py = 0; py < 32; py++)
                    for (int px = 0; px < 32; px++)
                    {
                        float dx = (px - 15.5f) / 15.5f;
                        float dy = (py - 15.5f) / 15.5f;
                        float a = Mathf.Clamp(1.0f - (dx * dx + dy * dy), 0f, 1f);
                        dropImg.SetPixel(px, py, new Color(1f, 1f, 1f, a * a));
                    }
                var dropTex = ImageTexture.CreateFromImage(dropImg);
                var sprayMat = new StandardMaterial3D
                {
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    AlbedoColor = new Color(0.88f, 0.98f, 1.0f, 0.80f),
                    AlbedoTexture = dropTex,
                    EmissionEnabled = true,
                    Emission = new Color(0.75f, 0.95f, 1.0f),
                    EmissionEnergyMultiplier = 0.70f,
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Particles,
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    VertexColorUseAsAlbedo = true,
                };
                var procMat = new ParticleProcessMaterial
                {
                    EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Ring,
                    EmissionRingAxis = Vector3.Up,
                    EmissionRingHeight = 0.35f,
                    EmissionRingRadius = 2.05f,
                    EmissionRingInnerRadius = 0.35f,
                    Direction = Vector3.Up,
                    Spread = 38f,
                    InitialVelocityMin = 3.2f,
                    InitialVelocityMax = 5.6f,
                    Gravity = new Vector3(0f, -6.5f, 0f),
                    ScaleMin = 0.90f,
                    ScaleMax = 1.60f,
                    Color = new Color(0.94f, 0.99f, 1.0f, 0.90f),
                };
                var particles = new GpuParticles3D
                {
                    Name = "LG_FountainSprayParticles",
                    Position = new Vector3(fc.X, 2.05f, fc.Z),
                    Amount = 140,
                    Lifetime = 1.55,
                    Preprocess = 2.0,
                    FixedFps = 30,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    VisibilityAabb = new Aabb(new Vector3(-6f, -2f, -6f), new Vector3(12f, 9f, 12f)),
                    ProcessMaterial = procMat,
                    DrawPass1 = new QuadMesh { Size = new Vector2(0.42f, 0.42f), Material = sprayMat },
                };
                m1Root.AddChild(particles);
            }
            // Subtle warm interior lantern glow inside Wisteria Gazebo & Civic Guild Hall portico
            foreach (var lpos in new[] { new Vector3(-12.4f, 3.8f, 56.2f), new Vector3(44.0f, 17.5f, -3.5f) })
            {
                m1Root.AddChild(new OmniLight3D
                {
                    Position = lpos,
                    LightColor = new Color(1.0f, 0.78f, 0.42f),
                    LightEnergy = 5.5f,
                    OmniRange = 9.5f,
                    OmniAttenuation = 1.35f,
                    ShadowEnabled = false,
                });
            }
            GD.Print($"{Tag}   INFO  Spawned {spawned} warm hearth/lantern OmniLight3Ds");
        }

        private void VerifyPrototypeDBounds(Node3D m1Root)
        {
            Aabb GetNodeAabb(string name)
            {
                var mi = m1Root.FindChild(name, true, false) as MeshInstance3D;
                return mi == null ? new Aabb() : mi.GlobalTransform * mi.GetAabb();
            }

            Aabb terrainBox = GetNodeAabb("LG_Terrain_Terraces");
            Report($"valley basin terrain spans >= 400m x 400m ({terrainBox.Size.X:F1}m x {terrainBox.Size.Z:F1}m)",
                terrainBox.Size.X >= 395f && terrainBox.Size.Z >= 395f);

            Aabb hillsBox = GetNodeAabb("LG_DistantHills");
            Report($"GEO-08 distant hills surround basin r=880..1700m ({hillsBox.Size.X:F1}m x {hillsBox.Size.Z:F1}m)",
                hillsBox.Size.X >= 1400f && hillsBox.Size.Z >= 1400f);

            Aabb consBox = GetNodeAabb("LG_Conservatory_Dome");
            float consHeight = consBox.Size.Y;
            Report($"Crystal Conservatory Dome height in [25.0, 30.0] m cap (got {consHeight:F2} m)",
                consHeight >= 25.0f && consHeight <= 30.0f);

            Aabb guildBox = GetNodeAabb("LG_GuildHall_Civic");
            // Civic Guild Hall starts from forecourt stairs Y=8.8 up to spire Y=30.5 -> check drum+dome above podium
            Report($"Civic Guild Hall rises majestically >= 17m (bbox Y={guildBox.Size.Y:F2} m)",
                guildBox.Size.Y >= 17.0f && guildBox.Size.Y <= 25.0f);

            Aabb gazeboBox = GetNodeAabb("LG_Wisteria_Gazebo");
            Report($"Wisteria Garden Gazebo height in [7.5, 9.5] m (got {gazeboBox.Size.Y:F2} m)",
                gazeboBox.Size.Y >= 7.5f && gazeboBox.Size.Y <= 9.5f);

            Aabb kilnBox = GetNodeAabb("LG_KilnQuarter");
            Report($"Kiln Quarter domes/chimneys height in [14.0, 19.0] m (got {kilnBox.Size.Y:F2} m)",
                kilnBox.Size.Y >= 14.0f && kilnBox.Size.Y <= 19.0f);
        }

        private void SpawnPlayerProxies(Node3D m1Root, List<(string Name, Aabb Bounds, Vector3[] Tris)> allMeshes)
        {
            AssetRegistry? reg = AssetRegistry.Instance;
            ResolveTier tier = ResolveTier.Capsule;
            reg?.Resolve(PipelineCharVerify.MaroGirlKey, out tier);
            Report($"maro_folk_girl resolves to Bespoke 1.30m Player D proxy (tier={tier})", tier == ResolveTier.Bespoke);
            if (tier != ResolveTier.Bespoke)
                return;

            IReadOnlyDictionary<string, string>? animOverrides = reg?.ResolveAnimOverrides(PipelineCharVerify.MaroGirlKey);
            IReadOnlyDictionary<string, IReadOnlyList<string>>? animVariants = reg?.ResolveAnimVariants(PipelineCharVerify.MaroGirlKey);

            var stations = new (string Label, float X, float Z, float YawDeg, float MinY, float MaxY, string Pose, double NormT, Color Hair)[]
            {
                // Lower Plaza & Pottery Bazaar (V1)
                ("V1_LowerPlazaPlayer", -1.8f, 74.2f, 165f, -0.3f, 0.6f, "walk", 0.32, CharacterCustomization.MaroChestnut),
                ("V1_BazaarShopper_W", -8.8f, 70.2f, -55f, -0.3f, 0.6f, "idle", 0.45, CharacterCustomization.LindeSilver),
                ("V1_PlazaStroller_NE", 5.4f, 62.0f, -135f, -0.3f, 0.6f, "walk", 0.60, CharacterCustomization.CrimsonRose),
                // Colonnade Walk (V2) — foreground scale cue + midground strollers on Tier1 East Colonnade
                ("V2_ColonnadeForeground", 47.70f, 36.70f, 118f, 5.5f, 6.6f, "walk", 0.52, CharacterCustomization.SolarBlonde),
                ("V2_ColonnadePlayer", 38.00f, 33.80f, 130f, 5.5f, 6.6f, "walk", 0.40, CharacterCustomization.SilmeAzure),
                ("V2_ColonnadeArchWalker", 30.10f, 30.70f, -72f, 5.5f, 6.6f, "idle", 0.25, CharacterCustomization.ShadowViolet),
                // Kiln Quarter (V3) — active courtyard artisans
                ("V3_KilnPlayer", -51.5f, -2.5f, 140f, 12.6f, 13.6f, "idle", 0.30, CharacterCustomization.CrimsonRose),
                ("V3_KilnArtisan", -54.8f, -5.8f, -40f, 12.6f, 13.6f, "walk", 0.50, CharacterCustomization.MaroChestnut),
                ("V3_KilnPorter", -47.2f, 0.2f, 110f, 12.6f, 13.6f, "walk", 0.20, CharacterCustomization.LindeSilver),
                // Guild Hall & Conservatory Forecourt (V4)
                ("V4_GuildHallPlayer", 16.0f, -4.5f, 155f, 12.6f, 14.0f, "walk", 0.42, CharacterCustomization.LindeSilver),
                ("V4_GuildHallVisitor", 26.5f, 1.8f, 118f, 12.6f, 14.0f, "idle", 0.22, CharacterCustomization.SilmeAzure),
                ("V4_ConservatoryVisitor", 3.6f, -43.2f, 170f, 25.8f, 27.2f, "idle", 0.65, CharacterCustomization.ShadowViolet),
            };

            static AnimationPlayer? FindAnimPlayer(Node node)
            {
                if (node is AnimationPlayer ap) return ap;
                foreach (Node ch in node.GetChildren())
                {
                    if (FindAnimPlayer(ch) is { } hit) return hit;
                }
                return null;
            }

            PhysicsDirectSpaceState3D? space = m1Root.GetWorld3D()?.DirectSpaceState;
            bool heightChecked = false;
            int spawnedNpcs = 0;
            foreach (var st in stations)
            {
                var npc = new EntityView(EntityKind.Npc, PipelineCharVerify.MaroGirlKey);
                m1Root.AddChild(npc.Root);
                float nativeH = MeasureSkeletonHeight(npc.Root);
                if (nativeH > 0.1f)
                    npc.Root.Scale = Vector3.One * (1.30f / nativeH);
                CharacterCustomization.SetHairColor(npc.Root, st.Hair);

                float groundY = SampleWalkableY(allMeshes, st.X, st.Z);
                if (space != null)
                {
                    var rq = PhysicsRayQueryParameters3D.Create(new Vector3(st.X, groundY + 2.0f, st.Z), new Vector3(st.X, groundY - 2.0f, st.Z));
                    var hit = space.IntersectRay(rq);
                    if (hit.Count > 0 && hit.TryGetValue("position", out Variant hitPos))
                    {
                        float phyY = hitPos.AsVector3().Y;
                        if (Mathf.Abs(phyY - groundY) <= 0.6f)
                            groundY = phyY;
                    }
                }
                Report($"{st.Label} grounded on tier surface (Y={groundY:F2}m in [{st.MinY:F1}, {st.MaxY:F1}])",
                    groundY >= st.MinY && groundY <= st.MaxY);
                npc.Root.GlobalPosition = new Vector3(st.X, groundY, st.Z);
                npc.Root.Rotation = new Vector3(0f, Mathf.DegToRad(st.YawDeg), 0f);

                if (animOverrides != null && FindAnimPlayer(npc.Root) is { } ap)
                {
                    var ctrl = new AnimationController(npc.Root, animOverrides, animVariants);
                    ctrl.Update(true, st.Pose == "walk" ? new Vector3(0f, 0f, 0.8f) : Vector3.Zero);
                    ap.Seek(ap.CurrentAnimationLength * st.NormT, true);
                    ap.Pause();
                }
                else
                {
                    npc.Animation.Update(true, st.Pose == "walk" ? new Vector3(0f, 0f, 0.8f) : Vector3.Zero);
                }

                // Hide nameplates & overhead HP bars cleanly (MaroBellVerify.M6.cs:904 pattern)
                foreach (Label3D lbl in npc.Root.FindChildren("*", "Label3D", true, false).OfType<Label3D>())
                    lbl.Visible = false;
                if (npc.Root.GetNodeOrNull<Node3D>("OverheadHpBg") is { } hpBg) hpBg.Visible = false;
                if (npc.Root.GetNodeOrNull<Node3D>("OverheadHpFill") is { } hpFill) hpFill.Visible = false;

                if (!heightChecked)
                {
                    float h = MeasureSkeletonHeight(npc.Root);
                    Report($"maro_folk_girl normalized Prototype D height == 1.30 m (native={nativeH:F3} m, scaled={h:F3} m)", h >= 1.28f && h <= 1.32f);
                    heightChecked = true;
                }
                spawnedNpcs++;
            }
            Report($"M7 Linde folk NPCs spawned & grounded (count={spawnedNpcs} in [8, 12])", spawnedNpcs >= 8 && spawnedNpcs <= 12);
        }

        private void PopulateM7FloraAndLanterns(
            Node3D m1Root,
            List<(string Name, Aabb Bounds, Vector3[] Tris)> allMeshes,
            List<Tri3> obstacleTris,
            CameraSpec[] cameras)
        {
            var floraRoot = new Node3D { Name = "LG_M7_MultiMeshFloraRoot" };
            m1Root.AddChild(floraRoot);

            // Gather terrain, flowerbed & walkable deck triangle sets for exact terrace/hillside grounding
            var groundMeshes = new List<(string Name, Aabb Bounds, Vector3[] Tris)>();
            var flowerBedMeshes = new List<(string Name, Aabb Bounds, Vector3[] Tris)>();
            var buildingBoxes = new List<Aabb>();
            var walkableDeckMeshes = new List<(string Name, Aabb Bounds, Vector3[] Tris)>();
            foreach (var m in allMeshes)
            {
                if (m.Name is "LG_Terrain_Terraces" or "LG_DistantHills")
                    groundMeshes.Add(m);
                else if (m.Name == "LG_Garden_FlowerBeds")
                    flowerBedMeshes.Add(m);
                else if (m.Name is "LG_Avenues_GardenWalks" or "LG_Stairs_All" or "LG_Portal_Gateways")
                    walkableDeckMeshes.Add(m);
                else if (!m.Name.StartsWith("LG_Trees_", StringComparison.Ordinal)
                      && !m.Name.StartsWith("LG_M6_Flora_", StringComparison.Ordinal)
                      && m.Name != "LG_Perimeter_ColonnadeAndBalustrade"
                      && m.Name != "LG_Colonnade_Promenade"
                      && m.Name != "LG_Colonnade_EastWing")
                    buildingBoxes.Add(m.Bounds.Grow(0.4f));
            }

            static bool SampleFlowerBed(List<(string Name, Aabb Bounds, Vector3[] Tris)> beds, float x, float z, out float outY)
            {
                outY = 0f;
                bool found = false;
                foreach (var b in beds)
                {
                    if (x < b.Bounds.Position.X || x > b.Bounds.End.X || z < b.Bounds.Position.Z || z > b.Bounds.End.Z)
                        continue;
                    for (int i = 0; i + 2 < b.Tris.Length; i += 3)
                    {
                        if (RayHitsTriangleDown(x, z, b.Tris[i], b.Tris[i + 1], b.Tris[i + 2], out float hy))
                        {
                            if (!found || hy > outY)
                            {
                                outY = hy;
                                found = true;
                            }
                        }
                    }
                }
                return found;
            }

            static bool SampleGround(List<(string Name, Aabb Bounds, Vector3[] Tris)> grounds, float x, float z, out float outY, out float normalY)
            {
                outY = 0f;
                normalY = 1f;
                bool found = false;
                foreach (var g in grounds)
                {
                    if (g.Name == "LG_Terrain_Terraces" && (Mathf.Abs(x) > 205f || Mathf.Abs(z) > 205f))
                        continue;
                    if (g.Name == "LG_DistantHills" && Mathf.Abs(x) <= 202f && Mathf.Abs(z) <= 202f)
                        continue;
                    if (x < g.Bounds.Position.X - 0.5f || x > g.Bounds.End.X + 0.5f || z < g.Bounds.Position.Z - 0.5f || z > g.Bounds.End.Z + 0.5f)
                        continue;
                    for (int i = 0; i + 2 < g.Tris.Length; i += 3)
                    {
                        Vector3 a = g.Tris[i], b = g.Tris[i + 1], c = g.Tris[i + 2];
                        float minX = Mathf.Min(a.X, Mathf.Min(b.X, c.X));
                        float maxX = Mathf.Max(a.X, Mathf.Max(b.X, c.X));
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        if (x < minX - 0.01f || x > maxX + 0.01f || z < minZ - 0.01f || z > maxZ + 0.01f)
                            continue;
                        if (RayHitsTriangleDown(x, z, a, b, c, out float hy))
                        {
                            Vector3 n = (b - a).Cross(c - a).Normalized();
                            if (!found || hy > outY)
                            {
                                outY = hy;
                                normalY = Mathf.Abs(n.Y);
                                found = true;
                            }
                        }
                    }
                }
                return found;
            }

            static float DistSeg2D(float px, float pz, float ax, float az, float bx, float bz)
            {
                float dx = bx - ax, dz = bz - az;
                float l2 = dx * dx + dz * dz;
                float u = l2 > 1e-5f ? Mathf.Clamp(((px - ax) * dx + (pz - az) * dz) / l2, 0f, 1f) : 0f;
                float cx = ax + dx * u - px, cz = az + dz * u - pz;
                return Mathf.Sqrt(cx * cx + cz * cz);
            }

            var roadPolylines = new (float X, float Z)[][]
            {
                new[] { (-85f, 31f), (-108f, 36.8f), (-124f, 44.5f), (-156f, 58f), (-222f, 78f) },
                new[] { (85f, 31f), (108f, 36.8f), (124f, 44.5f), (156f, 58f), (222f, 78f) },
                new[] { (-76f, -54f), (-93f, -67.5f), (-108f, -79f), (-138f, -104f), (-172f, -138f) },
                new[] { (0f, 76f), (0f, 84f), (3.5f, 98f), (8f, 114f), (3.5f, 130f), (-2f, 170f) },
                new[] { (0f, 49.5f), (0f, 22.8f), (0f, 12.2f), (-11.5f, -5.8f), (-11.5f, -41.5f), (0f, -42.0f) },
                new[] { (0f, 26.8f), (44f, 36f), (63f, 36.8f), (85f, 31f) },
                new[] { (0f, 26.8f), (-44f, 36f), (-63f, 36.8f), (-85f, 31f) },
                new[] { (0f, -2.2f), (-50.5f, 1.5f), (-55f, -22.5f), (-60.5f, -35f), (-67.2f, -46.2f), (-76f, -54f) },
                new[] { (0f, -2.2f), (35.5f, 2.8f), (44f, -6f) },
            };

            bool ClearsRoadsAndPortals(float x, float z, float roadClearance)
            {
                if (Mathf.Sqrt(x * x + (z - 62.5f) * (z - 62.5f)) < 21.5f) return false;
                if (Mathf.Abs(x) < 16.5f && z > -46f && z < 84f && roadClearance > 3.5f) return false;
                if (Mathf.Sqrt((x + 85f) * (x + 85f) + (z - 31f) * (z - 31f)) < 14.0f) return false;
                if (Mathf.Sqrt((x - 85f) * (x - 85f) + (z - 31f) * (z - 31f)) < 14.0f) return false;
                if (Mathf.Sqrt((x + 76f) * (x + 76f) + (z + 54f) * (z + 54f)) < 14.0f) return false;
                foreach (var poly in roadPolylines)
                {
                    for (int i = 0; i < poly.Length - 1; i++)
                    {
                        if (DistSeg2D(x, z, poly[i].X, poly[i].Z, poly[i + 1].X, poly[i + 1].Z) < roadClearance)
                            return false;
                    }
                }
                return true;
            }

            // Exact structure check: trees avoid all buildings/walls; low bushes only avoid buildings and paved walks (never terrace curbs!)
            bool ClearsBuiltStructures(float x, float gy, float z, float pad, bool isLowBush = false)
            {
                if (isLowBush)
                {
                    var pt = new Vector3(x, gy + 0.85f, z);
                    foreach (var b in buildingBoxes)
                    {
                        if (b.HasPoint(pt)) return false;
                    }
                }
                else
                {
                    float yLo = gy + 0.25f;
                    float yHi = gy + 7.5f;
                    for (int i = 0; i < obstacleTris.Count; i++)
                    {
                        var t = obstacleTris[i];
                        if (t.MaxY < yLo || t.MinY > yHi) continue;
                        if (x >= t.MinX - pad && x <= t.MaxX + pad && z >= t.MinZ - pad && z <= t.MaxZ + pad)
                            return false;
                    }
                }
                // Reject any spot where paved avenue/stair deck sits directly overhead/at feet
                foreach (var dm in walkableDeckMeshes)
                {
                    if (x < dm.Bounds.Position.X - pad || x > dm.Bounds.End.X + pad || z < dm.Bounds.Position.Z - pad || z > dm.Bounds.End.Z + pad)
                        continue;
                    for (int i = 0; i + 2 < dm.Tris.Length; i += 3)
                    {
                        Vector3 a = dm.Tris[i], b = dm.Tris[i + 1], c = dm.Tris[i + 2];
                        float minX = Mathf.Min(a.X, Mathf.Min(b.X, c.X)) - pad;
                        float maxX = Mathf.Max(a.X, Mathf.Max(b.X, c.X)) + pad;
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z)) - pad;
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z)) + pad;
                        if (x >= minX && x <= maxX && z >= minZ && z <= maxZ)
                        {
                            float avgY = (a.Y + b.Y + c.Y) / 3f;
                            if (Mathf.Abs(avgY - gy) < 1.8f)
                                return false;
                        }
                    }
                }
                return true;
            }

            bool ClearsSightlines(Vector3 pos, float canopyRadius, float canopyHeight)
            {
                Vector3 center = pos + new Vector3(0f, canopyHeight * 0.55f, 0f);
                foreach (var cam in cameras)
                {
                    if (cam.Pos.DistanceTo(pos) < 15.0f) return false;
                    // V5/V6 are wide panoramic/bird's-eye cameras: only guard V5 foreground corridor, never block hillsides!
                    if (cam.ViewId is "V6_TopDownPlan") continue;
                    if (cam.ViewId is "V5_AmphitheaterOverview")
                    {
                        if (Mathf.Abs(pos.X) < 16f && pos.Z > 72f) return false;
                        continue;
                    }
                    Vector3 tc = cam.TargetAabb.GetCenter();
                    Vector3 ts = cam.TargetAabb.Size * 0.42f;
                    var targets = new[]
                    {
                        tc,
                        tc + new Vector3(-ts.X, 0f, -ts.Z),
                        tc + new Vector3(ts.X, 0f, -ts.Z),
                        tc + new Vector3(-ts.X, ts.Y * 0.45f, ts.Z),
                        tc + new Vector3(ts.X, ts.Y * 0.45f, ts.Z),
                    };
                    foreach (Vector3 t in targets)
                    {
                        Vector3 d = t - cam.Pos;
                        float l2 = d.LengthSquared();
                        if (l2 < 1e-4f) continue;
                        float u = Mathf.Clamp((center - cam.Pos).Dot(d) / l2, 0.02f, 0.98f);
                        Vector3 closest = cam.Pos + d * u;
                        if (closest.DistanceTo(center) < canopyRadius + 1.0f)
                            return false;
                    }
                }
                return true;
            }

            var sakuraXfs = new List<Transform3D>();
            var cypressXfs = new List<Transform3D>();
            var pineXfs = new List<Transform3D>();
            var apricotXfs = new List<Transform3D>();
            var broadleafXfs = new List<Transform3D>();
            var groveXfs = new List<Transform3D>();
            var lavenderXfs = new List<Transform3D>();
            var greenBushXfs = new List<Transform3D>();
            var hydrangeaXfs = new List<Transform3D>();
            var lanternXfs = new List<Transform3D>();
            var delftUrnXfs = new List<Transform3D>();
            var crateXfs = new List<Transform3D>();

            var rng = new Random(133707);
            float RandRange(float lo, float hi) => lo + (float)rng.NextDouble() * (hi - lo);

            bool TryPlaceTree(List<Transform3D> target, float x, float z, float minScale, float maxScale, float canopyR, float canopyH, float roadClear, bool allowInTown)
            {
                float r = Mathf.Sqrt(x * x + z * z);
                if (!allowInTown && r < 84f) return false;
                if (!ClearsRoadsAndPortals(x, z, roadClear)) return false;
                if (!SampleGround(groundMeshes, x, z, out float gy, out float ny)) return false;
                if (ny < 0.68f) return false;
                if (!ClearsBuiltStructures(x, gy, z, canopyR * 0.45f)) return false;
                float sc = RandRange(minScale, maxScale);
                var pos = new Vector3(x, gy - 0.24f, z);
                if (!ClearsSightlines(pos, canopyR * sc, canopyH * sc)) return false;
                var basis = Basis.FromEuler(new Vector3(RandRange(-0.04f, 0.04f), RandRange(0f, Mathf.Tau), RandRange(-0.04f, 0.04f))).ScaledLocal(Vector3.One * sc);
                target.Add(new Transform3D(basis, pos));
                return true;
            }

            bool TryPlaceBush(List<Transform3D> target, float x, float z, float minScale, float maxScale, float roadClear, bool allowCentralTerrace = false)
            {
                if (!allowCentralTerrace)
                {
                    if (!ClearsRoadsAndPortals(x, z, roadClear)) return false;
                }
                else
                {
                    for (int pIdx = 0; pIdx < roadPolylines.Length; pIdx++)
                    {
                        var poly = roadPolylines[pIdx];
                        for (int s = 0; s < poly.Length - 1; s++)
                        {
                            if (DistSeg2D(x, z, poly[s].X, poly[s].Z, poly[s + 1].X, poly[s + 1].Z) < roadClear)
                                return false;
                        }
                    }
                    if (Mathf.Sqrt(x * x + (z - 62.5f) * (z - 62.5f)) < 4.5f) return false;
                }
                float gy;
                if (SampleFlowerBed(flowerBedMeshes, x, z, out float bedY))
                {
                    gy = bedY;
                }
                else
                {
                    if (!SampleGround(groundMeshes, x, z, out gy, out float ny)) return false;
                    if (ny < 0.50f) return false;
                }
                if (!ClearsBuiltStructures(x, gy, z, 0.35f, isLowBush: true)) return false;
                float sc = RandRange(minScale, maxScale);
                var pos = new Vector3(x, gy - 0.12f, z);
                if (!ClearsSightlines(pos, 0.65f * sc, 0.85f * sc)) return false;
                var basis = Basis.FromEuler(new Vector3(0f, RandRange(0f, Mathf.Tau), 0f)).ScaledLocal(new Vector3(sc * RandRange(0.95f, 1.22f), sc * RandRange(0.85f, 1.15f), sc * RandRange(0.95f, 1.22f)));
                target.Add(new Transform3D(basis, pos));
                return true;
            }

            // 1. Interior Town Terrace Sakura Trees & Tall Cypress Spires (framing districts & upper terraces!)
            var townSakuraCoords = new (float X, float Z)[]
            {
                (-18.5f, 76.5f), (17.5f, 75.5f), // V1 foreground/corner framing sakura
                (-23.5f, 65.5f), (23.5f, 65.5f), (-35.0f, 59.0f), (35.0f, 59.0f),
                (-21.5f, 47.0f), (21.5f, 47.0f), (-41.0f, 42.5f), (41.0f, 42.5f),
                (-38.0f, 18.0f), (38.0f, 18.0f), (-74.0f, 15.0f), (74.0f, 15.0f),
                (-24.5f, -15.0f), (24.5f, -15.0f), (-29.5f, -29.0f), (29.5f, -29.0f),
                (-37.0f, -55.5f), (37.0f, -55.5f), (-52.0f, -49.0f), (52.0f, -49.0f),
                (-66.0f, -28.0f), (68.0f, -24.0f), (-84.0f, -34.0f), (84.0f, -28.0f),
                (-54.0f, 66.0f), (54.0f, 66.0f), (-66.0f, 54.0f), (66.0f, 54.0f),
                (-46.0f, 30.0f), (46.0f, 30.0f), (-32.0f, 3.0f), (32.0f, 3.0f),
                (-18.5f, -34.0f), (18.5f, -34.0f), (-28.0f, -64.0f), (28.0f, -64.0f),
            };
            foreach (var (tx, tz) in townSakuraCoords)
                TryPlaceTree(sakuraXfs, tx, tz, 0.72f, 0.98f, 2.7f, 6.4f, 3.5f, true);

            var townCypressCoords = new (float X, float Z)[]
            {
                (-19.5f, 43.0f), (19.5f, 43.0f), (-23.0f, 21.0f), (23.0f, 21.0f),
                (-25.0f, -21.0f), (25.0f, -21.0f), (-26.0f, -32.0f), (26.0f, -32.0f),
                (-26.5f, -54.0f), (26.5f, -54.0f), (-48.0f, -56.0f), (48.0f, -55.0f),
                (-62.0f, -42.0f), (62.0f, -42.0f), (62.0f, -4.0f), (-94.0f, 4.0f),
                (94.0f, 4.0f), (-88.0f, -22.0f), (88.0f, -22.0f), (-48.0f, 74.0f), (48.0f, 74.0f),
                (-64.0f, 62.0f), (64.0f, 62.0f), (-78.0f, 64.0f), (78.0f, 64.0f),
                (-33.5f, 52.0f), (33.5f, 52.0f), (-58.0f, 22.0f), (58.0f, 22.0f),
                (-17.0f, -58.0f), (17.0f, -58.0f), (-17.5f, 24.0f), (17.5f, 24.0f),
                (-16.5f, 8.0f), (16.5f, 8.0f),
            };
            foreach (var (tx, tz) in townCypressCoords)
                TryPlaceTree(cypressXfs, tx, tz, 0.64f, 0.94f, 1.7f, 9.0f, 3.5f, true);

            // 1b. Carpet ALL Central & Upper Terrace Garden Beds (V4 foreground & V1/V2 terraces!) with lush 3D MultiMesh flower clumps!
            for (int r = 0; r < 42; r++)
            {
                float zRow = -42.0f + r * 2.25f;
                foreach (float side in new[] { -1f, 1f })
                {
                    for (int c = 0; c < 11; c++)
                    {
                        float xCol = side * (3.2f + c * 2.1f + RandRange(-0.35f, 0.35f));
                        float zPos = zRow + RandRange(-0.55f, 0.55f);
                        var list = ((r + c) % 4 == 0) ? greenBushXfs : (((r + c) % 2 == 0) ? hydrangeaXfs : lavenderXfs);
                        TryPlaceBush(list, xCol, zPos, 0.54f, 0.96f, 2.35f, allowCentralTerrace: true);
                    }
                }
            }

            // 1c. Lower Plaza Intimate Flower Mass around Fountain, Wisteria Gazebo, Tea Pavilion & V2 Colonnade Bays
            for (int k = 0; k < 72; k++)
            {
                float a = (k / 72f) * Mathf.Tau;
                float fr = RandRange(4.8f, 12.2f);
                float fx = Mathf.Cos(a) * fr;
                float fz = 62.5f + Mathf.Sin(a) * fr;
                if (Mathf.Abs(fx) < 4.4f) continue;
                TryPlaceBush((k % 2 == 0) ? hydrangeaXfs : lavenderXfs, fx, fz, 0.54f, 0.88f, 2.2f, allowCentralTerrace: true);
            }
            var benchXfs = new List<Transform3D>();
            for (int k = 0; k < 56; k++)
            {
                // V2 sweeping colonnade inner & outer garden flower ribbons + Delft amphorae + benches!
                float deg = 44f + k * 0.88f;
                float radA = Mathf.DegToRad(deg);
                foreach (float rb in new[] { 35.4f, 45.6f })
                {
                    float cx = (rb / 0.55f) * Mathf.Cos(radA);
                    float cz = 68.0f - rb * Mathf.Sin(radA);
                    TryPlaceBush((k % 3 == 0) ? greenBushXfs : ((k % 2 == 0) ? hydrangeaXfs : lavenderXfs), cx, cz, 0.62f, 1.05f, 2.4f, allowCentralTerrace: true);
                    if (rb > 40f && k % 3 == 0 && SampleWalkableY(allMeshes, (44.0f / 0.55f) * Mathf.Cos(radA), 68.0f - 44.0f * Mathf.Sin(radA)) is float uy && uy > 4.5f)
                        delftUrnXfs.Add(new Transform3D(Basis.Identity, new Vector3((44.0f / 0.55f) * Mathf.Cos(radA), uy, 68.0f - 44.0f * Mathf.Sin(radA))));
                }
                if (k % 9 == 4 && SampleWalkableY(allMeshes, (43.8f / 0.55f) * Mathf.Cos(radA), 68.0f - 43.8f * Mathf.Sin(radA)) is float by && by > 4.5f)
                    benchXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, radA + Mathf.Pi * 0.5f, 0f)), new Vector3((43.8f / 0.55f) * Mathf.Cos(radA), by, 68.0f - 43.8f * Mathf.Sin(radA))));
            }
            // V3 Kiln Courtyard Artisan Crates, Benches, Flower Planters & Delft Pottery Clusters (clear of Tier2_Kiln_To_NorthPortal!)
            var kilnPropSpots = new (float X, float Z, int Kind)[]
            {
                (-56.8f, -1.2f, 0), (-55.4f, 1.8f, 1), (-45.2f, -3.5f, 0),
                (-46.8f, -6.2f, 1), (-53.0f, 3.8f, 0), (-59.5f, -4.5f, 1),
                (-46.5f, 3.2f, 2), (-58.2f, 2.5f, 2), (-44.5f, -0.8f, 0),
            };
            foreach (var (kx, kz, kind) in kilnPropSpots)
            {
                float ky = SampleWalkableY(allMeshes, kx, kz);
                if (ky >= 12.6f && ky <= 13.6f)
                {
                    var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, RandRange(0f, Mathf.Tau), 0f)), new Vector3(kx, ky, kz));
                    if (kind == 0) delftUrnXfs.Add(xf);
                    else if (kind == 1) crateXfs.Add(xf);
                    else benchXfs.Add(xf);
                }
            }
            for (int k = 0; k < 22; k++)
                TryPlaceBush((k % 2 == 0) ? hydrangeaXfs : lavenderXfs, -62f + k * 0.9f, 5.2f + (k % 2) * 1.1f, 0.58f, 0.88f, 2.4f, allowCentralTerrace: true);

            // 2. S-Curved Causeway Avenues (South, West, East, North) + Porcelain Lanterns
            for (int i = 0; i < 4; i++)
            {
                var pts = roadPolylines[i];
                for (int s = 0; s < pts.Length - 1; s++)
                {
                    Vector2 a = new(pts[s].X, pts[s].Z);
                    Vector2 b = new(pts[s + 1].X, pts[s + 1].Z);
                    Vector2 dir = (b - a).Normalized();
                    Vector2 perp = new(-dir.Y, dir.X);
                    float segLen = a.DistanceTo(b);
                    int steps = Mathf.Max(2, (int)(segLen / 10.5f));
                    for (int k = 0; k < steps; k++)
                    {
                        float t = (k + 0.5f) / steps;
                        Vector2 mid = a.Lerp(b, t);
                        foreach (float side in new[] { -1f, 1f })
                        {
                            Vector2 pTree = mid + perp * (side * RandRange(7.2f, 9.6f));
                            if ((k + (side > 0 ? 1 : 0)) % 3 == 0)
                                TryPlaceTree(cypressXfs, pTree.X, pTree.Y, 0.75f, 1.05f, 1.8f, 9.2f, 4.8f, true);
                            else
                                TryPlaceTree(sakuraXfs, pTree.X, pTree.Y, 0.78f, 1.05f, 2.8f, 6.8f, 4.8f, true);

                            Vector2 pBush = mid + perp * (side * RandRange(5.2f, 6.6f));
                            TryPlaceBush((k % 2 == 0) ? lavenderXfs : hydrangeaXfs, pBush.X, pBush.Y, 0.80f, 1.20f, 4.2f);

                            if (k % 2 == 0 && SampleGround(groundMeshes, mid.X + perp.X * side * 4.6f, mid.Y + perp.Y * side * 4.6f, out float ly, out float lny) && lny > 0.75f)
                            {
                                Vector3 lp = new(mid.X + perp.X * side * 4.6f, ly - 0.05f, mid.Y + perp.Y * side * 4.6f);
                                if (ClearsSightlines(lp, 0.5f, 2.6f) && lanternXfs.Count < 32)
                                    lanternXfs.Add(new Transform3D(Basis.Identity, lp));
                            }
                        }
                    }
                }
            }

            // 3. Lush Rolling Perpetual-Spring Outer Meadow Hillsides (Dense Perimeter Transition + Emerald/Cypress Groves + Sakura Pockets)
            int groveCenters = 160;
            for (int g = 0; g < groveCenters; g++)
            {
                float ang = (g / (float)groveCenters) * Mathf.Tau + RandRange(-0.10f, 0.10f);
                float rad = (g % 4 == 0) ? RandRange(84f, 114f) : ((g % 4 == 1) ? RandRange(114f, 152f) : ((g % 4 == 2) ? RandRange(152f, 200f) : RandRange(200f, 260f)));
                float gx = Mathf.Cos(ang) * rad * 1.15f;
                float gz = Mathf.Sin(ang) * rad * 0.94f - 8f;
                if (Mathf.Abs(gx) < 20f && gz > 125f) continue;

                // Keep natural sunlit meadow clearings on ~18% of outer sectors
                if (g % 6 == 5 && rad > 120f && rad < 185f) continue;

                int groveType = g % 5; // 0,1: emerald broadleaf+grove; 2: cypress spires; 3: sakura pocket; 4: mixed spring copse
                int nTrees = (rad < 175f) ? 8 : 6;
                for (int t = 0; t < nTrees; t++)
                {
                    float tx = gx + RandRange(-14.5f, 14.5f);
                    float tz = gz + RandRange(-14.5f, 14.5f);
                    if (groveType <= 1)
                    {
                        if (t < 2) TryPlaceTree(groveXfs, tx, tz, 0.95f, 1.45f, 3.4f, 8.4f, 5.0f, false);
                        else if (t < 6) TryPlaceTree(broadleafXfs, tx, tz, 1.05f, 1.65f, 3.0f, 8.4f, 5.0f, false);
                        else TryPlaceTree(cypressXfs, tx, tz, 0.95f, 1.50f, 2.0f, 11.2f, 5.0f, false);
                    }
                    else if (groveType == 2)
                    {
                        if (t < 4) TryPlaceTree((t % 2 == 0) ? cypressXfs : pineXfs, tx, tz, 0.95f, 1.55f, 2.0f, 11.4f, 5.0f, false);
                        else TryPlaceTree(broadleafXfs, tx, tz, 0.95f, 1.45f, 3.0f, 8.4f, 5.0f, false);
                    }
                    else if (groveType == 3)
                    {
                        if (t < 3) TryPlaceTree(sakuraXfs, tx, tz, 0.95f, 1.45f, 3.0f, 7.6f, 5.0f, false);
                        else if (t < 5) TryPlaceTree(apricotXfs, tx, tz, 0.90f, 1.35f, 2.8f, 7.6f, 5.0f, false);
                        else TryPlaceTree(broadleafXfs, tx, tz, 0.95f, 1.40f, 3.0f, 8.2f, 5.0f, false);
                    }
                    else
                    {
                        if (t % 3 == 0) TryPlaceTree(sakuraXfs, tx, tz, 0.92f, 1.38f, 3.0f, 7.4f, 5.0f, false);
                        else if (t % 3 == 1) TryPlaceTree(broadleafXfs, tx, tz, 1.00f, 1.55f, 3.0f, 8.2f, 5.0f, false);
                        else TryPlaceTree(cypressXfs, tx, tz, 0.95f, 1.45f, 2.0f, 11.0f, 5.0f, false);
                    }
                }

                for (int b = 0; b < 9; b++)
                {
                    float bx = gx + RandRange(-16f, 16f);
                    float bz = gz + RandRange(-16f, 16f);
                    var bList = (b % 3 == 0) ? lavenderXfs : ((b % 3 == 1) ? hydrangeaXfs : greenBushXfs);
                    TryPlaceBush(bList, bx, bz, 0.95f, 1.70f, 4.4f);
                }
            }

            // Extra visible hillside bands behind Conservatory & flanking East/West ridges (emerald/cypress dominant!)
            for (int k = 0; k < 140; k++)
            {
                float sx = (k % 2 == 0 ? -1f : 1f) * RandRange(34f, 198f);
                float sz = (k < 80) ? RandRange(-175f, 25f) : RandRange(30f, 160f);
                if (k % 4 == 0) TryPlaceTree(cypressXfs, sx, sz, 0.95f, 1.50f, 2.0f, 11.0f, 4.6f, false);
                else if (k % 4 <= 2) TryPlaceTree(broadleafXfs, sx, sz, 1.05f, 1.60f, 3.0f, 8.4f, 4.6f, false);
                else TryPlaceTree(sakuraXfs, sx, sz, 0.90f, 1.36f, 2.8f, 7.4f, 4.6f, false);
                TryPlaceBush((k % 2 == 0) ? lavenderXfs : greenBushXfs, sx + RandRange(-4f, 4f), sz + RandRange(-4f, 4f), 0.95f, 1.55f, 4.0f);
            }

            // 4. Outer Terrace Perimeter Hydrangea, Lavender & Rose Shrub Drifts (V1, V2, V4, V5)
            for (int i = 0; i < 200; i++)
            {
                float ang = (i / 200f) * Mathf.Pi * 1.45f - Mathf.Pi * 0.22f;
                float ring = (i % 5) switch { 0 => 24.5f, 1 => 34.5f, 2 => 48.0f, 3 => 62.5f, _ => 76.0f };
                float bx = (ring / 0.55f) * Mathf.Cos(ang) + RandRange(-2.4f, 2.4f);
                float bz = 68.0f - ring * Mathf.Sin(ang) + RandRange(-2.4f, 2.4f);
                var list = (i % 3 == 0) ? hydrangeaXfs : ((i % 3 == 1) ? lavenderXfs : greenBushXfs);
                TryPlaceBush(list, bx, bz, 0.65f, 1.12f, 3.0f, allowCentralTerrace: true);
            }

            int totalBatches = 0;
            int totalInstances = 0;

            void SpawnPropMultiMesh(string batchName, string? resPath, string? manifestKey, List<Transform3D> xfs, bool isFoliage, Color[]? palette, bool castShadow)
            {
                if (xfs.Count == 0) return;
                var subMeshes = ExtractPropSubMeshes(resPath, manifestKey, isFoliage, batchName.Contains("Sakura") || batchName.Contains("Apricot"));
                for (int s = 0; s < subMeshes.Count; s++)
                {
                    var (mesh, localXf, tintable) = subMeshes[s];
                    bool useColors = isFoliage && tintable && palette != null && palette.Length > 0;
                    var mm = new MultiMesh
                    {
                        TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                        UseColors = useColors,
                        Mesh = mesh,
                        InstanceCount = xfs.Count,
                    };
                    for (int i = 0; i < xfs.Count; i++)
                    {
                        mm.SetInstanceTransform(i, xfs[i] * localXf);
                        if (useColors)
                        {
                            uint h = unchecked((uint)(i + 1) * 2654435761u ^ (uint)s);
                            mm.SetInstanceColor(i, palette![(h >> 8) % (uint)palette.Length]);
                        }
                    }
                    floraRoot.AddChild(new MultiMeshInstance3D
                    {
                        Name = $"LG_M7_MM_{batchName}_{s}_{xfs.Count}",
                        Multimesh = mm,
                        CastShadow = castShadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                    });
                    totalBatches++;
                }
                totalInstances += xfs.Count;
            }

            var sakuraPalette = new[]
            {
                new Color(1.00f, 0.94f, 0.96f),
                new Color(0.98f, 0.88f, 0.93f),
                new Color(1.04f, 0.96f, 0.98f),
                new Color(0.96f, 0.86f, 0.92f),
            };
            var greenPalette = new[]
            {
                new Color(0.94f, 1.00f, 0.88f),
                new Color(1.02f, 1.00f, 0.86f),
                new Color(0.88f, 0.97f, 0.90f),
                new Color(0.96f, 1.02f, 0.90f),
            };
            var lavenderPalette = new[]
            {
                new Color(0.98f, 0.92f, 1.06f),
                new Color(1.04f, 0.94f, 1.02f),
                new Color(0.92f, 0.96f, 1.08f),
            };

            SpawnPropMultiMesh("SakuraPink", "res://assets/models/env/maro-bell/props/blossom_tree_pink.glb", null, sakuraXfs, true, sakuraPalette, true);
            SpawnPropMultiMesh("CypressSpire", "res://assets/models/env/maro-bell/props/cypress_conifer_full.glb", null, cypressXfs, true, greenPalette, true);
            SpawnPropMultiMesh("CypressPine", null, "env:maro-cypress-pine-a", pineXfs, true, greenPalette, true);
            SpawnPropMultiMesh("ApricotBlossom", "res://assets/models/env/maro-bell/props/apricot_tree_a.glb", null, apricotXfs, true, sakuraPalette, true);
            SpawnPropMultiMesh("BroadleafSpring", "res://assets/models/env/maro-bell/props/broadleaf_tree_a.glb", null, broadleafXfs, true, greenPalette, true);
            SpawnPropMultiMesh("BroadleafGrove", "res://assets/models/env/maro-bell/props/broadleaf_grove_a.glb", null, groveXfs, true, greenPalette, true);
            SpawnPropMultiMesh("LavenderBush", "res://assets/models/env/maro-bell/props/flower_bush_lavender.glb", null, lavenderXfs, true, lavenderPalette, false);
            SpawnPropMultiMesh("GreenShrub", "res://assets/models/env/maro-bell/props/bush_a.glb", null, greenBushXfs, true, greenPalette, false);
            SpawnPropMultiMesh("KilnCrate", null, "env:maro-crate", crateXfs, false, null, true);
            SpawnPropMultiMesh("GardenBench", null, "env:maro-bench", benchXfs, false, null, true);

            // Hydrangea & Rose MultiMesh (using StandardMaterial3D VertexColorUseAsAlbedo so MultiMesh UseColors renders vibrantly!)
            if (hydrangeaXfs.Count > 0)
            {
                ArrayMesh hydMesh = BuildHydrangeaBushMesh();
                var mmH = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = true,
                    Mesh = hydMesh,
                    InstanceCount = hydrangeaXfs.Count,
                };
                var hydCols = new[]
                {
                    new Color(0.42f, 0.66f, 0.96f),
                    new Color(0.96f, 0.56f, 0.78f),
                    new Color(0.66f, 0.48f, 0.94f),
                    new Color(0.98f, 0.92f, 0.82f),
                };
                for (int i = 0; i < hydrangeaXfs.Count; i++)
                {
                    mmH.SetInstanceTransform(i, hydrangeaXfs[i]);
                    mmH.SetInstanceColor(i, hydCols[i % hydCols.Length]);
                }
                floraRoot.AddChild(new MultiMeshInstance3D
                {
                    Name = $"LG_M7_MM_Hydrangea_{hydrangeaXfs.Count}",
                    Multimesh = mmH,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                });
                totalBatches++;
                totalInstances += hydrangeaXfs.Count;
            }

            if (delftUrnXfs.Count > 0)
            {
                ArrayMesh urnMesh = BuildDelftAmphoraMesh();
                var mmU = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = false,
                    Mesh = urnMesh,
                    InstanceCount = delftUrnXfs.Count,
                };
                for (int i = 0; i < delftUrnXfs.Count; i++)
                    mmU.SetInstanceTransform(i, delftUrnXfs[i]);
                floraRoot.AddChild(new MultiMeshInstance3D
                {
                    Name = $"LG_M7_MM_DelftUrns_{delftUrnXfs.Count}",
                    Multimesh = mmU,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
                });
                totalBatches++;
                totalInstances += delftUrnXfs.Count;
            }

            if (lanternXfs.Count > 0)
            {
                ArrayMesh lanternMesh = BuildPorcelainLanternMesh();
                var mmL = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = false,
                    Mesh = lanternMesh,
                    InstanceCount = lanternXfs.Count,
                };
                for (int i = 0; i < lanternXfs.Count; i++)
                    mmL.SetInstanceTransform(i, lanternXfs[i]);
                floraRoot.AddChild(new MultiMeshInstance3D
                {
                    Name = $"LG_M7_MM_Lanterns_{lanternXfs.Count}",
                    Multimesh = mmL,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
                });
                totalBatches++;
                totalInstances += lanternXfs.Count;
            }

            Report($"M7 MultiMesh flora & lanterns populated ({totalInstances} instances across {totalBatches} batches)",
                totalInstances >= 500 && totalBatches > 0);
        }

        private static List<(Mesh Mesh, Transform3D LocalXf, bool Tintable)> ExtractPropSubMeshes(
            string? resPath, string? manifestKey, bool isFoliage, bool isSakura)
        {
            var result = new List<(Mesh, Transform3D, bool)>();
            Node3D? root = null;

            if (!string.IsNullOrEmpty(manifestKey) && AssetRegistry.Instance is { } reg)
            {
                PackedScene? resolved = reg.Resolve(manifestKey, out ResolveTier tier);
                if (tier == ResolveTier.Bespoke && resolved != null)
                    root = resolved.Instantiate() as Node3D;
            }
            if (root == null && !string.IsNullOrEmpty(resPath) && ResourceLoader.Exists(resPath))
            {
                root = GD.Load<PackedScene>(resPath)?.Instantiate() as Node3D;
            }
            if (root == null && !string.IsNullOrEmpty(resPath))
            {
                string gp = ProjectSettings.GlobalizePath(resPath);
                if (System.IO.File.Exists(gp))
                {
                    var doc = new GltfDocument();
                    var st = new GltfState { BasePath = System.IO.Path.GetDirectoryName(gp) ?? "" };
                    if (doc.AppendFromFile(gp, st) == Error.Ok)
                        root = doc.GenerateScene(st) as Node3D;
                }
            }
            if (root == null) return result;

            try
            {
                void Walk(Node n, Transform3D pxf)
                {
                    Transform3D cxf = n is Node3D n3 ? pxf * n3.Transform : pxf;
                    if (n is MeshInstance3D mi && mi.Mesh != null)
                    {
                        var mc = (Mesh)mi.Mesh.Duplicate();
                        bool hasTint = false;
                        for (int s = 0; s < mc.GetSurfaceCount(); s++)
                        {
                            Material? sm = mi.GetSurfaceOverrideMaterial(s) ?? mc.SurfaceGetMaterial(s);
                            if (sm is not StandardMaterial3D std) continue;
                            bool hasVc = mc is ArrayMesh am && (am.SurfaceGetFormat(s) & Mesh.ArrayFormat.FormatColor) != 0;
                            string mname = std.ResourceName ?? "";
                            bool isBark = mname.Contains("trunk", StringComparison.OrdinalIgnoreCase)
                                       || mname.Contains("bark", StringComparison.OrdinalIgnoreCase);
                            var copy = (StandardMaterial3D)std.Duplicate();
                            if (isFoliage && !isBark)
                            {
                                copy.VertexColorUseAsAlbedo = true;
                                copy.Roughness = 0.78f;
                                copy.MetallicSpecular = 0.14f;
                                copy.BacklightEnabled = true;
                                copy.Backlight = isSakura ? new Color(0.48f, 0.30f, 0.36f) : new Color(0.28f, 0.44f, 0.20f);
                                if (copy.AlbedoTexture != null)
                                {
                                    copy.Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor;
                                    copy.AlphaScissorThreshold = 0.45f;
                                    copy.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
                                    copy.TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmapsAnisotropic;
                                }
                                hasTint = true;
                            }
                            else if (isFoliage && isBark)
                            {
                                if (hasVc) copy.VertexColorUseAsAlbedo = true;
                                else if (isSakura) copy.AlbedoColor = new Color(0.46f, 0.35f, 0.28f);
                                copy.Roughness = 0.90f;
                            }
                            mc.SurfaceSetMaterial(s, copy);
                        }
                        result.Add((mc, cxf, hasTint));
                    }
                    foreach (Node ch in n.GetChildren()) Walk(ch, cxf);
                }

                if (root is MeshInstance3D rmi && rmi.Mesh != null) Walk(rmi, Transform3D.Identity);
                else foreach (Node ch in root.GetChildren()) Walk(ch, Transform3D.Identity);
            }
            finally
            {
                root.Free();
            }
            return result;
        }

        private static ArrayMesh BuildHydrangeaBushMesh()
        {
            var mesh = new ArrayMesh();
            Shader? folShader = ResourceLoader.Exists(FoliageShaderRes) ? GD.Load<Shader>(FoliageShaderRes) : null;

            void AddCluster(Vector3 center, float rx, float ry, float rz, Color col, int folKind)
            {
                var st = new SurfaceTool();
                st.Begin(Mesh.PrimitiveType.Triangles);
                const int segs = 7;
                var ring0 = new Vector3[segs];
                var ring1 = new Vector3[segs];
                for (int i = 0; i < segs; i++)
                {
                    float a0 = i * Mathf.Tau / segs;
                    float a1 = a0 + Mathf.Pi / segs;
                    ring0[i] = center + new Vector3(rx * Mathf.Cos(a0), -ry * 0.15f, rz * Mathf.Sin(a0));
                    ring1[i] = center + new Vector3(rx * 0.68f * Mathf.Cos(a1), ry * 0.62f, rz * 0.68f * Mathf.Sin(a1));
                }
                Vector3 apex = center + new Vector3(0f, ry, 0f);
                Color cBot = col * 0.74f; cBot.A = 1f;
                Color cMid = col * 0.92f; cMid.A = 1f;
                for (int i = 0; i < segs; i++)
                {
                    int ni = (i + 1) % segs;
                    st.SetColor(cBot); st.AddVertex(ring0[ni]);
                    st.SetColor(cBot); st.AddVertex(ring0[i]);
                    st.SetColor(cMid); st.AddVertex(ring1[i]);

                    st.SetColor(cBot); st.AddVertex(ring0[ni]);
                    st.SetColor(cMid); st.AddVertex(ring1[i]);
                    st.SetColor(cMid); st.AddVertex(ring1[ni]);

                    st.SetColor(cMid); st.AddVertex(ring1[ni]);
                    st.SetColor(cMid); st.AddVertex(ring1[i]);
                    st.SetColor(col);  st.AddVertex(apex);
                }
                st.GenerateNormals();
                int surfIdx = mesh.GetSurfaceCount();
                st.Commit(mesh);
                mesh.SurfaceSetMaterial(surfIdx, new StandardMaterial3D
                {
                    VertexColorUseAsAlbedo = true,
                    Roughness = 0.74f,
                    MetallicSpecular = 0.14f,
                    BacklightEnabled = true,
                    Backlight = folKind == 4 ? new Color(0.24f, 0.42f, 0.18f) : new Color(0.42f, 0.38f, 0.48f),
                });
            }

            AddCluster(new Vector3(0f, 0.24f, 0f), 0.95f, 0.42f, 0.95f, new Color(0.24f, 0.56f, 0.25f), 4);
            AddCluster(new Vector3(-0.34f, 0.46f, 0.20f), 0.46f, 0.44f, 0.46f, Colors.White, 3);
            AddCluster(new Vector3(0.32f, 0.48f, -0.18f), 0.48f, 0.46f, 0.48f, Colors.White, 3);
            AddCluster(new Vector3(0.02f, 0.62f, 0.14f), 0.52f, 0.48f, 0.50f, Colors.White, 3);
            return mesh;
        }

        private static ArrayMesh BuildDelftAmphoraMesh()
        {
            var mesh = new ArrayMesh();
            Shader? porcShader = ResourceLoader.Exists(PorcelainShaderRes) ? GD.Load<Shader>(PorcelainShaderRes) : null;

            void AddBand(float y0, float y1, float r0, float r1, Color col, int mode)
            {
                var cyl = new CylinderMesh
                {
                    TopRadius = r1,
                    BottomRadius = r0,
                    Height = y1 - y0,
                    RadialSegments = 8,
                    Rings = 1,
                };
                var arr = cyl.GetMeshArrays();
                var verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                float cy = 0.5f * (y0 + y1);
                for (int i = 0; i < verts.Length; i++) verts[i].Y += cy;
                arr[(int)Mesh.ArrayType.Vertex] = verts;
                int si = mesh.GetSurfaceCount();
                mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arr);
                if (porcShader != null)
                {
                    var sm = new ShaderMaterial { Shader = porcShader };
                    sm.SetShaderParameter("surface_mode", mode);
                    sm.SetShaderParameter("base_color", col);
                    mesh.SurfaceSetMaterial(si, sm);
                }
            }

            AddBand(0.00f, 0.24f, 0.28f, 0.24f, new Color(0.94f, 0.92f, 0.87f), 0); // porcelain plinth
            AddBand(0.24f, 0.60f, 0.16f, 0.30f, new Color(0.18f, 0.38f, 0.68f), 1); // cobalt lower belly
            AddBand(0.60f, 0.92f, 0.30f, 0.13f, new Color(0.96f, 0.94f, 0.90f), 0); // ivory porcelain shoulder
            AddBand(0.92f, 1.08f, 0.13f, 0.18f, new Color(0.86f, 0.68f, 0.26f), 4); // gold-rimmed lip
            return mesh;
        }

        private static ArrayMesh BuildPorcelainLanternMesh()
        {
            var mesh = new ArrayMesh();
            Shader? porcShader = ResourceLoader.Exists(PorcelainShaderRes) ? GD.Load<Shader>(PorcelainShaderRes) : null;

            void AddBoxSurf(Vector3 center, Vector3 size, Color col, int mode)
            {
                var box = new BoxMesh { Size = size };
                var arr = box.GetMeshArrays();
                var verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                for (int i = 0; i < verts.Length; i++) verts[i] += center;
                arr[(int)Mesh.ArrayType.Vertex] = verts;
                int si = mesh.GetSurfaceCount();
                mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arr);
                if (porcShader != null)
                {
                    var sm = new ShaderMaterial { Shader = porcShader };
                    sm.SetShaderParameter("surface_mode", mode);
                    sm.SetShaderParameter("base_color", col);
                    mesh.SurfaceSetMaterial(si, sm);
                }
            }

            AddBoxSurf(new Vector3(0f, 0.16f, 0f), new Vector3(0.46f, 0.32f, 0.46f), new Color(0.86f, 0.82f, 0.74f), 0);
            AddBoxSurf(new Vector3(0f, 1.18f, 0f), new Vector3(0.24f, 1.78f, 0.24f), new Color(0.96f, 0.94f, 0.89f), 0);
            AddBoxSurf(new Vector3(0f, 2.22f, 0f), new Vector3(0.32f, 0.34f, 0.32f), new Color(1.0f, 0.72f, 0.25f), 5);
            AddBoxSurf(new Vector3(0f, 2.46f, 0f), new Vector3(0.48f, 0.18f, 0.48f), new Color(0.18f, 0.36f, 0.66f), 1);
            return mesh;
        }

        private void SpawnM7SakuraPetals(Node3D m1Root)
        {
            var petalImg = Image.CreateEmpty(24, 24, false, Image.Format.Rgba8);
            for (int py = 0; py < 24; py++)
                for (int px = 0; px < 24; px++)
                {
                    float dx = (px - 11.5f) / 11.5f;
                    float dy = (py - 11.5f) / 7.5f;
                    float a = Mathf.Clamp(1.0f - (dx * dx + dy * dy), 0f, 1f);
                    petalImg.SetPixel(px, py, new Color(1f, 0.92f, 0.96f, a));
                }
            var petalTex = ImageTexture.CreateFromImage(petalImg);
            var petalMat = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                AlbedoColor = new Color(1.0f, 0.72f, 0.85f, 0.96f),
                AlbedoTexture = petalTex,
                EmissionEnabled = true,
                Emission = new Color(1.0f, 0.72f, 0.86f),
                EmissionEnergyMultiplier = 0.42f,
                BillboardMode = BaseMaterial3D.BillboardModeEnum.Particles,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                VertexColorUseAsAlbedo = true,
            };
            var proc = new ParticleProcessMaterial
            {
                EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Box,
                EmissionBoxExtents = new Vector3(14f, 3.2f, 14f),
                Direction = new Vector3(0.70f, -0.30f, 0.42f),
                Spread = 32f,
                InitialVelocityMin = 0.9f,
                InitialVelocityMax = 1.9f,
                Gravity = new Vector3(0.12f, -0.45f, 0.08f),
                ScaleMin = 0.80f,
                ScaleMax = 1.65f,
                Color = new Color(1.0f, 0.80f, 0.90f, 0.94f),
            };
            var zones = new (string Name, Vector3 Pos)[]
            {
                ("LG_M7_SakuraPetals_Plaza", new Vector3(0f, 5.2f, 62f)),
                ("LG_M7_SakuraPetals_Colonnade", new Vector3(34f, 10.6f, 35f)),
                ("LG_M7_SakuraPetals_Terrace", new Vector3(22f, 20.5f, -24f)),
            };
            foreach (var (nm, p) in zones)
            {
                m1Root.AddChild(new GpuParticles3D
                {
                    Name = nm,
                    Position = p,
                    Amount = 160,
                    Lifetime = 4.2,
                    Preprocess = 3.0,
                    FixedFps = 30,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    VisibilityAabb = new Aabb(new Vector3(-18f, -6f, -18f), new Vector3(36f, 14f, 36f)),
                    ProcessMaterial = proc,
                    DrawPass1 = new QuadMesh { Size = new Vector2(0.22f, 0.14f), Material = petalMat },
                });
            }
            GD.Print($"{Tag}   INFO  Spawned {zones.Length} drifting pink sakura-petal GpuParticles3Ds");
        }

        private static float SampleWalkableY(List<(string Name, Aabb Bounds, Vector3[] Tris)> meshes, float x, float z)
        {
            float bestY = 0f;
            bool found = false;
            var p = new Vector3(x, 100f, z);
            var q = new Vector3(x, -20f, z);
            foreach (var m in meshes)
            {
                if (m.Name != "LG_Terrain_Terraces" && m.Name != "LG_Avenues_GardenWalks" && m.Name != "LG_Stairs_All" && m.Name != "LG_GuildHall_Civic" && m.Name != "LG_Portal_Gateways")
                    continue;
                if (x < m.Bounds.Position.X || x > m.Bounds.End.X || z < m.Bounds.Position.Z || z > m.Bounds.End.Z)
                    continue;
                for (int i = 0; i + 2 < m.Tris.Length; i += 3)
                {
                    if (RayHitsTriangleDown(x, z, m.Tris[i], m.Tris[i + 1], m.Tris[i + 2], out float hitY))
                    {
                        if (hitY <= 28.0f && (!found || hitY > bestY))
                        {
                            bestY = hitY;
                            found = true;
                        }
                    }
                }
            }
            return found ? bestY : 0f;
        }

        private static bool RayHitsTriangleDown(float px, float pz, Vector3 a, Vector3 b, Vector3 c, out float outY)
        {
            outY = 0f;
            Vector3 triNormal = (b - a).Cross(c - a);
            if (triNormal.LengthSquared() < 1e-5f) return false;
            if (Mathf.Abs(triNormal.Normalized().Y) < 0.72f) return false;
            float v0x = c.X - a.X, v0z = c.Z - a.Z;
            float v1x = b.X - a.X, v1z = b.Z - a.Z;
            float v2x = px - a.X, v2z = pz - a.Z;
            float d00 = v0x * v0x + v0z * v0z;
            float d01 = v0x * v1x + v0z * v1z;
            float d02 = v0x * v2x + v0z * v2z;
            float d11 = v1x * v1x + v1z * v1z;
            float d12 = v1x * v2x + v1z * v2z;
            float denom = d00 * d11 - d01 * d01;
            if (Mathf.Abs(denom) < 1e-4f) return false;
            float u = (d11 * d02 - d01 * d12) / denom;
            float v = (d00 * d12 - d01 * d02) / denom;
            if (u >= -1e-4f && v >= -1e-4f && (u + v) <= 1.0001f)
            {
                outY = a.Y + u * (c.Y - a.Y) + v * (b.Y - a.Y);
                return true;
            }
            return false;
        }

        private static float MeasureSkeletonHeight(Node root)
        {
            Aabb? box = null;
            foreach (Node n in root.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                var mi = (MeshInstance3D)n;
                bool underSkel = false;
                for (Node? p = mi.GetParent(); p != null && p != root.GetParent(); p = p.GetParent())
                    if (p is Skeleton3D) { underSkel = true; break; }
                if (!underSkel) continue;
                Aabb a = mi.GlobalTransform * mi.GetAabb();
                box = box is Aabb b ? b.Merge(a) : a;
            }
            return box?.Size.Y ?? 0f;
        }

        private void VerifySightlines(
            Node3D m1Root,
            List<(string Name, Aabb Bounds, Vector3[] Tris)> allMeshes,
            CameraSpec[] cameras)
        {
            PhysicsDirectSpaceState3D? space = m1Root.GetWorld3D()?.DirectSpaceState;
            if (!Report("World3D physics space active for EnvRenderPreGate sightlines", space != null))
                return;

            foreach (CameraSpec c in cameras)
            {
                Aabb clearTarget = c.TargetAabb.Grow(0.05f);
                string? MeshOccluder(Vector3 from, Vector3 to)
                {
                    foreach (var occ in allMeshes)
                    {
                        if (occ.Name == "LG_DistantHills") continue;
                        if (!occ.Bounds.IntersectsSegment(from, to)) continue;
                        bool isSubject = c.SubjectPrefixes.Any(pre => occ.Name.StartsWith(pre));
                        if (SegmentHitsTriangles(from, to, occ.Tris, clearTarget, isSubject ? 2.5f : float.MaxValue))
                            return occ.Name;
                    }
                    return null;
                }

                SightlineResult sl = EnvRenderPreGate.CheckCameraSightline(
                    space!, c.Pos, c.TargetAabb, maxOcclusionRatio: 0.0f, extraOccluder: MeshOccluder);
                Report($"sightline {c.ViewId} unoccluded ({sl.BlockedRayCount}/{sl.TotalRayCount} blocked, occl={sl.OcclusionRatio:P0}, blocker={sl.BlockingColliderName ?? "none"})",
                    sl.Passed);
            }
        }

        private static bool SegmentHitsTriangles(Vector3 from, Vector3 to, Vector3[] tris, Aabb clearZone, float maxDistFromCam = float.MaxValue)
        {
            Vector3 dir = to - from;
            float segLen = dir.Length();
            for (int i = 0; i + 2 < tris.Length; i += 3)
            {
                Vector3 a = tris[i], b = tris[i + 1], c = tris[i + 2];
                Vector3 e1 = b - a, e2 = c - a;
                Vector3 h = dir.Cross(e2);
                float det = e1.Dot(h);
                if (Mathf.Abs(det) < 1e-6f) continue;
                float inv = 1f / det;
                Vector3 s = from - a;
                float u = inv * s.Dot(h);
                if (u < 0f || u > 1f) continue;
                Vector3 q = s.Cross(e1);
                float v = inv * dir.Dot(q);
                if (v < 0f || u + v > 1f) continue;
                float t = inv * e2.Dot(q);
                if (t > 0.002f && t < 0.998f)
                {
                    if (t * segLen > maxDistFromCam) continue;
                    Vector3 hit = from + dir * t;
                    if (!clearZone.HasPoint(hit))
                        return true;
                }
            }
            return false;
        }

        private void VerifyWalkableRoutesAndSeams(
            List<Tri3> terrainVcTris,
            List<Tri3> walkableTris,
            List<Tri3> obstacleTris)
        {
            static bool TrySampleFloorNear(List<Tri3> tris, float x, float z, float expectedY, out float hitY)
            {
                hitY = 0f;
                float bestY = float.MinValue;
                bool found = false;
                for (int i = 0; i < tris.Count; i++)
                {
                    var t = tris[i];
                    if (x < t.MinX - 0.01f || x > t.MaxX + 0.01f || z < t.MinZ - 0.01f || z > t.MaxZ + 0.01f)
                        continue;
                    if (t.MaxY < expectedY - 0.90f || t.MinY > expectedY + 0.48f)
                        continue;
                    if (RayHitsTriangleDown(x, z, t.A, t.B, t.C, out float y))
                    {
                        if (y >= expectedY - 0.85f && y <= expectedY + 0.42f && y > bestY)
                        {
                            bestY = y;
                            hitY = y;
                            found = true;
                        }
                    }
                }
                return found;
            }

            static bool TrySampleMaxTerrain(List<Tri3> tris, float x, float z, float upperLimitY, out float maxY)
            {
                maxY = float.MinValue;
                bool found = false;
                for (int i = 0; i < tris.Count; i++)
                {
                    var t = tris[i];
                    if (x < t.MinX - 0.01f || x > t.MaxX + 0.01f || z < t.MinZ - 0.01f || z > t.MaxZ + 0.01f)
                        continue;
                    if (t.MinY > upperLimitY + 2.5f)
                        continue;
                    if (RayHitsTriangleDown(x, z, t.A, t.B, t.C, out float y))
                    {
                        if (y <= upperLimitY + 2.0f && (!found || y > maxY))
                        {
                            maxY = y;
                            found = true;
                        }
                    }
                }
                return found;
            }

            static bool IsCapsuleBlocked(List<Tri3> tris, float x, float z, float walkY)
            {
                const float r = 0.24f;
                float yLo = walkY + 0.42f;
                float yHi = walkY + 1.30f;
                float r2 = r * r;

                static float DistSqSeg2D(float px, float pz, float ax, float az, float bx, float bz)
                {
                    float dx = bx - ax, dz = bz - az;
                    float l2 = dx * dx + dz * dz;
                    float u = l2 > 1e-6f ? Mathf.Clamp(((px - ax) * dx + (pz - az) * dz) / l2, 0f, 1f) : 0f;
                    float cx = ax + dx * u - px, cz = az + dz * u - pz;
                    return cx * cx + cz * cz;
                }

                for (int i = 0; i < tris.Count; i++)
                {
                    var t = tris[i];
                    if (t.MaxY < yLo || t.MinY > yHi) continue;
                    if (x < t.MinX - r || x > t.MaxX + r || z < t.MinZ - r || z > t.MaxZ + r) continue;

                    // If triangle spans capsule horizontally at a mid-slice or comes within r in XZ
                    if (RayHitsTriangleDown(x, z, t.A, t.B, t.C, out float hitY) && hitY >= yLo && hitY <= yHi)
                        return true;
                    if (DistSqSeg2D(x, z, t.A.X, t.A.Z, t.B.X, t.B.Z) <= r2
                        || DistSqSeg2D(x, z, t.B.X, t.B.Z, t.C.X, t.C.Z) <= r2
                        || DistSqSeg2D(x, z, t.C.X, t.C.Z, t.A.X, t.A.Z) <= r2)
                    {
                        return true;
                    }
                }
                return false;
            }

            static (float X, float Z) Hp(float rb, float deg)
            {
                float a = Mathf.DegToRad(deg);
                return ((rb / 0.55f) * Mathf.Cos(a), 68.0f - rb * Mathf.Sin(a));
            }

            static float UpperArcZ(float rUp, float x)
            {
                float dx = x * 0.56f;
                return -64.5f + Mathf.Sqrt(Mathf.Max(0f, rUp * rUp - dx * dx));
            }

            var routes = new (string Name, float StartY, (float X, float Z)[] Waypoints)[]
            {
                (
                    "Plaza_To_Conservatory",
                    1.1f,
                    new (float, float)[]
                    {
                        (3.5f, 98.0f), (0.0f, 84.0f), (0.0f, 76.0f), (0.0f, 69.5f),
                        (-5.6f, 65.5f), (-5.8f, 62.5f), (-5.4f, 59.0f), (0.0f, 52.0f), (0.0f, 49.5f),
                        (0.0f, 43.2f), (0.0f, 40.4f), (-10.5f, 40.4f), (-10.5f, 36.8f), (-10.5f, 30.8f),
                        (-10.5f, 26.8f), (0.0f, 26.8f), (0.0f, 22.8f), (0.0f, 15.8f), (0.0f, 12.2f),
                        (-10.5f, 12.2f), (-10.5f, 9.2f), (-10.5f, 2.0f), (-11.5f, -2.2f),
                        (-11.5f, -5.8f), (-11.5f, -11.8f), (-11.5f, -14.6f), (-15.5f, UpperArcZ(50.0f, -15.5f)),
                        (-15.5f, -17.4f), (-15.5f, -23.0f), (-15.5f, -25.1f), (-11.5f, -24.5f),
                        (-11.5f, -26.8f), (-11.5f, -31.8f), (-11.5f, -33.8f), (-11.5f, -35.0f),
                        (-11.5f, -39.8f), (-11.5f, -41.5f), (0.0f, -41.5f), (0.0f, -42.0f),
                    }
                ),
                (
                    "Tier1_EastColonnade_To_EastPortal",
                    6.1f,
                    new[]
                    {
                        (0.0f, 26.8f), Hp(40.8f, 84f), Hp(40.8f, 78f), Hp(40.8f, 72f), Hp(40.8f, 66f),
                        Hp(40.8f, 60f), Hp(40.8f, 54f), Hp(40.8f, 48f),
                        (63.0f, 36.8f), (74.0f, 33.0f), (85.0f, 31.0f), (96.0f, 32.8f), (108.0f, 36.8f), (124.0f, 44.5f),
                    }
                ),
                (
                    "Tier1_WestColonnade_To_WestPortal",
                    6.1f,
                    new[]
                    {
                        (0.0f, 26.8f), Hp(40.8f, 96f), Hp(40.8f, 102f), Hp(40.8f, 108f), Hp(40.8f, 114f),
                        Hp(40.8f, 120f), Hp(40.8f, 126f), Hp(40.8f, 132f),
                        (-63.0f, 36.8f), (-74.0f, 33.0f), (-85.0f, 31.0f), (-96.0f, 32.8f), (-108.0f, 36.8f), (-124.0f, 44.5f),
                    }
                ),
                (
                    "Tier2_Kiln_To_NorthPortal",
                    13.1f,
                    new[]
                    {
                        (0.0f, -2.2f), Hp(70.0f, 96f), Hp(70.0f, 102f), Hp(70.0f, 108f), Hp(70.0f, 114f),
                        (-50.5f, 1.5f), (-50.5f, -5.5f), (-50.5f, -10.5f), (-52.5f, -15.5f), (-55.0f, -22.5f),
                        (-56.8f, -25.2f), (-58.5f, -28.0f), (-60.5f, -35.0f), (-62.0f, -37.2f),
                        (-63.5f, -39.5f), (-65.8f, -44.2f), (-66.5f, -45.2f), (-67.2f, -46.2f),
                        (-69.2f, -51.4f), (-69.8f, -53.6f), (-76.0f, -54.0f), (-83.0f, -59.5f), (-93.0f, -67.5f), (-108.0f, -79.0f),
                    }
                ),
                (
                    "Tier2_East_To_GuildHall",
                    13.1f,
                    new[]
                    {
                        (0.0f, -2.2f), Hp(70.0f, 84f), Hp(70.0f, 78f), (35.5f, 2.8f),
                        (40.1f, 1.7f), (41.7f, -2.8f),
                    }
                ),
            };

            int totalSamples = 0;
            int missingFloor = 0;
            int blockedCount = 0;
            int terrainPokeCount = 0;
            float globalMaxStep = 0f;

            foreach (var (rName, startY, wps) in routes)
            {
                float curY = startY;
                bool hasPrev = false;
                float prevY = startY;
                int rMissing = 0;
                int rBlocked = 0;
                int rPoke = 0;
                float rMaxStep = 0f;

                for (int i = 0; i < wps.Length - 1; i++)
                {
                    var (ax, az) = wps[i];
                    var (bx, bz) = wps[i + 1];
                    float len = MathF.Sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az));
                    int nSub = Mathf.Max(2, Mathf.CeilToInt(len / 0.30f));
                    int limit = (i == wps.Length - 2) ? nSub + 1 : nSub;
                    for (int s = 0; s < limit; s++)
                    {
                        float t = s / (float)nSub;
                        float x = ax + (bx - ax) * t;
                        float z = az + (bz - az) * t;
                        totalSamples++;
                        if (!TrySampleFloorNear(walkableTris, x, z, curY, out float wy))
                        {
                            rMissing++;
                            missingFloor++;
                            continue;
                        }
                        if (hasPrev)
                        {
                            float step = Mathf.Abs(wy - prevY);
                            rMaxStep = Mathf.Max(rMaxStep, step);
                            globalMaxStep = Mathf.Max(globalMaxStep, step);
                        }
                        curY = wy;
                        prevY = wy;
                        hasPrev = true;

                        if (TrySampleMaxTerrain(terrainVcTris, x, z, wy, out float ty) && ty > wy - 0.01f)
                        {
                            rPoke++;
                            terrainPokeCount++;
                        }
                        if (IsCapsuleBlocked(obstacleTris, x, z, wy))
                        {
                            rBlocked++;
                            blockedCount++;
                            if (rBlocked <= 8)
                                GD.Print($"{Tag}     [BLOCKED] {rName} seg{i} ({x:F2}, {z:F2}) walkY={wy:F2}");
                        }
                    }
                }
                Report($"walkable route {rName} pass (missing={rMissing}, blocked={rBlocked}, terrainPoke={rPoke}, maxStep={rMaxStep:F3}m)",
                    rMissing == 0 && rBlocked == 0 && rPoke == 0 && rMaxStep <= 0.30f);
            }

            // Explicit ground-seam |ΔY| <= 0.015 m check at continuous avenue-to-portal & landing welds
            var seamPairs = new (string Label, float ExpectedY, float Ax, float Az, float Bx, float Bz)[]
            {
                ("SouthEntry_to_Plaza", 0.10f, 0.0f, 76.2f, 0.0f, 75.5f),
                ("WestPortal_Threshold", 6.10f, -84.2f, 31.0f, -85.8f, 31.0f),
                ("EastPortal_Threshold", 6.10f, 84.2f, 31.0f, 85.8f, 31.0f),
                ("NorthPortal_Threshold", 26.60f, -75.2f, -53.3f, -76.8f, -54.7f),
                ("Kiln_Landing_16p5", 16.60f, -55.2f, -23.0f, -56.8f, -25.2f),
                ("Kiln_Landing_20p0", 20.10f, -60.5f, -35.2f, -62.0f, -37.2f),
                ("Kiln_Landing_23p25", 23.35f, -66.0f, -45.5f, -66.6f, -45.1f),
                ("Kiln_Top_to_T3", 26.60f, -69.2f, -51.8f, -69.2f, -52.4f),
                ("Conservatory_Forecourt", 26.60f, 0.0f, -41.5f, 0.0f, -42.8f),
            };
            float maxSeamDeltaY = 0f;
            int seamMisses = 0;
            foreach (var sp in seamPairs)
            {
                if (TrySampleFloorNear(walkableTris, sp.Ax, sp.Az, sp.ExpectedY, out float ya)
                    && TrySampleFloorNear(walkableTris, sp.Bx, sp.Bz, sp.ExpectedY, out float yb))
                {
                    maxSeamDeltaY = Mathf.Max(maxSeamDeltaY, Mathf.Abs(ya - yb));
                }
                else
                {
                    seamMisses++;
                }
            }
            Report($"seam welds |dY| <= 0.015m across {seamPairs.Length} avenue/portal/landing seams (maxSeamDeltaY={maxSeamDeltaY:F4}m, misses={seamMisses})",
                seamMisses == 0 && maxSeamDeltaY <= 0.015f);

            GD.Print(string.Format(
                CultureInfo.InvariantCulture,
                "{0} WALKABLE_CHECK routes={1} samples={2} blocked={3} terrainPoke={4} maxStep={5:F3}m maxSeamDeltaY={6:F4}m",
                Tag, routes.Length, totalSamples, blockedCount > 0, terrainPokeCount > 0, globalMaxStep, maxSeamDeltaY));
        }

        private async Task MeasureGpuAndDrawCalls(SubViewport vp)
        {
            DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;

            Rid vpRid = vp.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);

            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            for (int w = 0; w < 6; w++)
            {
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
            }

            var gpuSamples = new List<float>(20);
            long draws = 0;
            long prims = 0;
            for (int f = 0; f < 20; f++)
            {
                var sw = System.Diagnostics.Stopwatch.StartNew();
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
                sw.Stop();
                float vpGpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeGpu(vpRid);
                float vpCpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeCpu(vpRid);
                float gpuMs = vpGpu > 0.01f ? vpGpu : Math.Max(0.05f, (float)sw.Elapsed.TotalMilliseconds - vpCpu);
                gpuSamples.Add(gpuMs);
                draws = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.DrawCallsInFrame);
                prims = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.PrimitivesInFrame);
            }

            gpuSamples.Sort();
            float gpuMed = gpuSamples[gpuSamples.Count / 2];
            Report($"GPU median frame time <= 25.0 ms (got {gpuMed:F2} ms)", gpuMed <= 25.0f);
            Report($"visible draw calls <= 2500 (got {draws})", draws > 0 && draws <= 2500);
            GD.Print(string.Format(
                CultureInfo.InvariantCulture,
                "{0} METRICS gpu_med_ms={1:F2} draw_calls={2} primitives={3}",
                Tag, gpuMed, draws, prims));
        }

        private async Task SaveView(string dir, string fileName)
        {
            for (int f = 0; f < 3; f++)
                await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            Image img = _vp!.GetTexture().GetImage();
            string path = System.IO.Path.Combine(dir, fileName);
            Report($"saved render {fileName} ({img.GetWidth()}x{img.GetHeight()})", img.GetWidth() > 0 && img.SavePng(path) == Error.Ok);
        }

        private bool Report(string name, bool ok)
        {
            GD.Print($"{Tag}   {(ok ? "PASS" : "FAIL")}  {name}");
            if (!ok) _failures++;
            return ok;
        }
    }
}
