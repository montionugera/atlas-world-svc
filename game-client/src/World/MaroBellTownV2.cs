#nullable enable
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using AtlasWorld.Client.Content;
using Godot;

namespace AtlasWorld.Client.World
{
    public sealed partial class MaroBellTownV2 : Node3D
    {
        private const string Tag = "[MaroBellV2]";
        private const string RenderOutDir = "/tmp/maro-v2-circular-renders";
        private const string MasterplanResPath = "res://assets/data/towns/maro_bell_v2.json";
        private const string CleanAssetDir = "res://assets/models/env/maro-clean";
        private const string CleanMatDir = "res://assets/materials/maro_clean";
        private const string V2MatDir = "res://assets/materials/maro_v2";

        private const uint PavingPhysicsBit = 1u << 0;
        private const uint GardenSoilPhysicsBit = 1u << 1;
        private const uint BuildingPhysicsBit = 1u << 2;
        private const uint AllWalkableMask = PavingPhysicsBit | GardenSoilPhysicsBit | BuildingPhysicsBit;
        private const float MaxStepHeightM = 0.32f;

        private sealed class SpecRoot
        {
            public SpawnSpec player_spawn { get; set; } = new();
            public List<PavingZoneSpec> paving_zones { get; set; } = new();
            public List<BridgeSpec> bridges { get; set; } = new();
            public List<WaterfallSpec> waterfalls { get; set; } = new();
            public List<StairSpec> stairs { get; set; } = new();
            public List<DockSpec> docks { get; set; } = new();
            public List<GardenBedSpec> garden_beds { get; set; } = new();
            public List<BuildingLotSpec> building_lots { get; set; } = new();
            public FountainSpec hero_fountain { get; set; } = new();
            public List<PlacementSpec> market_stalls { get; set; } = new();
            public List<PlacementSpec> potted_planters { get; set; } = new();
            public List<FoliageSpec> garden_bushes { get; set; } = new();
            public List<FoliageSpec> garden_trees { get; set; } = new();
            public List<AmbientTreeSpec> ambient_trees { get; set; } = new();
            public List<PlacementSpec> townsfolk { get; set; } = new();
            public List<float[]> river_polygon { get; set; } = new();
            public List<WaypointSpec> patrol_waypoints { get; set; } = new();
        }
        private sealed class SpawnSpec { public float x { get; set; } public float y { get; set; } public float z { get; set; } public float yaw_deg { get; set; } }
        private sealed class PavingZoneSpec { public string id { get; set; } = ""; public float x0 { get; set; } public float x1 { get; set; } public float z0 { get; set; } public float z1 { get; set; } public float y { get; set; } public List<float[]>? polygon { get; set; } }
        private sealed class BridgeSpec { public string id { get; set; } = ""; public float x0 { get; set; } public float z0 { get; set; } public float x1 { get; set; } public float z1 { get; set; } public float width { get; set; } = 7.5f; public float y { get; set; } public float? y0 { get; set; } public float? y1 { get; set; } }
        private sealed class WaterfallSpec { public string id { get; set; } = ""; public float x_top { get; set; } public float z_top { get; set; } public float y_top { get; set; } public float x_bot { get; set; } public float z_bot { get; set; } public float y_bot { get; set; } public float width { get; set; } = 9.5f; }
        private sealed class StairSpec { public string id { get; set; } = ""; public float width { get; set; } public float x_bot { get; set; } public float z_bot { get; set; } public float x_top { get; set; } public float z_top { get; set; } public float y_bot { get; set; } public float y_top { get; set; } public int steps { get; set; } }
        private sealed class DockSpec { public string id { get; set; } = ""; public float x0 { get; set; } public float x1 { get; set; } public float z0 { get; set; } public float z1 { get; set; } public float y { get; set; } }
        private sealed class GardenBedSpec { public string id { get; set; } = ""; public float x0 { get; set; } public float x1 { get; set; } public float z0 { get; set; } public float z1 { get; set; } public float y { get; set; } }
        private sealed class BuildingLotSpec { public string id { get; set; } = ""; public string prefab { get; set; } = ""; public string scale_class { get; set; } = "2F"; public float[] size { get; set; } = Array.Empty<float>(); public float x { get; set; } public float y { get; set; } public float z { get; set; } public float yaw_deg { get; set; } public float door_local_z { get; set; } }
        private sealed class FountainSpec { public string id { get; set; } = ""; public float x { get; set; } public float y { get; set; } public float z { get; set; } public List<float[]> spout_splash_points { get; set; } = new(); }
        private sealed class PlacementSpec { public string id { get; set; } = ""; public float x { get; set; } public float y { get; set; } public float z { get; set; } public float yaw_deg { get; set; } }
        private sealed class FoliageSpec { public string id { get; set; } = ""; public string bed { get; set; } = ""; public string type { get; set; } = "emerald"; public float x { get; set; } public float y { get; set; } public float z { get; set; } public float scale { get; set; } = 1.0f; }
        private sealed class AmbientTreeSpec { public float x { get; set; } public float z { get; set; } public float r { get; set; } = 3.2f; }
        private sealed class WaypointSpec { public string id { get; set; } = ""; public float x { get; set; } public float y { get; set; } public float z { get; set; } }

        private readonly Dictionary<string, Material> _materials = new(StringComparer.Ordinal);
        private readonly List<ShaderMaterial> _timeShaderMats = new();
        private readonly List<ShaderMaterial> _actorPushMats = new();
        private readonly List<GpuParticles3D> _fountainParticles = new();
        private readonly List<(string Label, bool Pass)> _checks = new();

        private SpecRoot _spec = new();
        private Shader? _sculptedShader;
        private CharacterBody3D? _playerBody;
        private EntityView? _playerView;
        private Camera3D? _playCam;
        private SubViewport? _waterReflVp;
        private Camera3D? _waterReflCam;
        private SubViewport? _verifyVp;
        private Camera3D? _verifyCam;

        private bool _verifyMode;
        private bool _interactiveReady;
        private bool _freezeSimTime;
        private float _simTime;
        private float _camYaw = 0.0f;
        private float _camPitch = -0.30f;
        private float _camDist = 8.4f;
        private bool _dragging;

        private static readonly (string Name, Vector3 Pos, float YawDeg)[] Teleports =
        {
            ("1: South Main Gate & Bridge", new Vector3(-22.5f, 5.25f, 50.5f), -156f),
            ("2: Central Astrolabe Plaza", new Vector3(-3.5f, 5.25f, 7.5f), -155f),
            ("3: West Market & River Bridge", new Vector3(-36.0f, 5.25f, 3.0f), -90f),
            ("4: Sakura Garden Park (SE)", new Vector3(20.0f, 5.25f, 24.0f), 45f),
            ("5: Crafting & East Hillside", new Vector3(-18.5f, 8.45f, -25.0f), 140f),
            ("6: Great Bell Sanctuary Citadel", new Vector3(15.5f, 12.45f, -38.5f), -158f),
        };

        public override async void _Ready()
        {
            _verifyMode = System.Environment.GetEnvironmentVariable("ATLAS_VERIFY_MARO_V2") == "1";
            LoadSpec();
            ConfigureLightingAndQuality();
            LoadMaterialLibrary();
            BindBakedSceneMaterialsAndLayers();
            AttachLiveWaterParticles();
            BuildOuterAlpineWoodlandsMultiMesh();
            BuildPhysicsColliders();
            SetupPlanarWaterReflection();
            CollectAnimatedShaders();
            SpawnPlayerD();
            SpawnTownsfolk();

            if (_verifyMode)
            {
                await RunAllSixProofGatesAsync();
                return;
            }

            SetupInteractiveCameraAndHud();
            _interactiveReady = true;
            GD.Print($"{Tag} Circular 6-District Maro Bell v2.4 ready! WASD walk, Shift sprint, Space jump, Drag orbit, 1-6 districts, Esc quit.");
        }

        private void LoadSpec()
        {
            string json = Godot.FileAccess.GetFileAsString(MasterplanResPath);
            _spec = JsonSerializer.Deserialize<SpecRoot>(json) ?? new SpecRoot();
        }

        private void ConfigureLightingAndQuality()
        {
            RenderingServer.DirectionalShadowAtlasSetSize(1536, true);
            RenderingServer.DirectionalSoftShadowFilterSetQuality(RenderingServer.ShadowQuality.SoftLow);
            if (GetNodeOrNull<DirectionalLight3D>("Sun") is DirectionalLight3D sun)
            {
                sun.LightColor = new Color(1.0f, 0.94f, 0.84f);
                sun.LightEnergy = 1.58f;
                sun.ShadowEnabled = true;
                sun.DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel2Splits;
                sun.DirectionalShadowMaxDistance = 84.0f;
                sun.ShadowBias = 0.02f;
                sun.ShadowNormalBias = 0.85f;
                sun.ShadowBlur = 1.15f;
            }
            if (GetViewport() is Viewport vp)
                vp.Msaa3D = Viewport.Msaa.Msaa2X;
        }

        private void LoadMaterialLibrary()
        {
            _sculptedShader = GD.Load<Shader>("res://assets/shaders/maro_clean_sculpted.gdshader");
            string[] cleanSlots =
            {
                "mat_plaza_flagstone", "mat_ashlar", "mat_stone_plinth", "mat_stone_coping",
                "mat_oak_timber", "mat_wrought_iron", "mat_brass", "mat_maro_banner",
                "mat_terrain_splat", "mat_cliff_rock", "mat_waterfall_cascade",
                "mat_lantern_glass", "mat_fabric_cream", "mat_fabric_sail",
                "mat_river_water", "mat_water_basin", "mat_water_jet",
                "mat_bark", "mat_canopy_core_emerald", "mat_canopy_core_blossom",
                "mat_roof_civic_indigo", "mat_roof_maro_blue", "mat_roof_terracotta",
                "mat_bronze_bell", "mat_bell_bronze", "mat_window_glow", "mat_plaster", "mat_roof_trim",
            };
            foreach (string s in cleanSlots)
            {
                string p = $"{CleanMatDir}/{s}.tres";
                if (ResourceLoader.Exists(p) && GD.Load<Material>(p) is Material m)
                    _materials[s] = m;
            }
            if (!_materials.ContainsKey("mat_bronze_bell") && _materials.TryGetValue("mat_bell_bronze", out Material? mb))
                _materials["mat_bronze_bell"] = mb;

            string[] v2Slots =
            {
                "mat_v2_foliage_tree", "mat_v2_foliage_bush", "mat_v2_foliage_potted",
                "mat_v2_blossom_tree", "mat_v2_blossom_bush",
                "mat_v2_hydrangea_purple", "mat_v2_hydrangea_pink",
                "mat_v2_market_cobble", "mat_v2_terrace_slate", "mat_v2_alpine_terrain",
            };
            foreach (string s in v2Slots)
            {
                string p = $"{V2MatDir}/{s}.tres";
                if (ResourceLoader.Exists(p) && GD.Load<Material>(p) is Material m)
                    _materials[s] = m;
            }
        }

        private Material? ResolveMaterial(string rawName, Material? existing, string foliageClass)
        {
            int dot = rawName.IndexOf('.');
            string key = dot > 0 ? rawName[..dot] : rawName;

            if (key == "mat_foliage_emerald")
                key = foliageClass switch { "potted" => "mat_v2_foliage_potted", "bush" => "mat_v2_foliage_bush", _ => "mat_v2_foliage_tree" };
            else if (key == "mat_foliage_blossom")
                key = foliageClass == "bush" ? "mat_v2_blossom_bush" : "mat_v2_blossom_tree";
            else if (key == "mat_hydrangea_purple")
                key = "mat_v2_hydrangea_purple";
            else if (key == "mat_hydrangea_pink")
                key = "mat_v2_hydrangea_pink";

            if (_materials.TryGetValue(key, out Material? mat))
                return mat;

            if (key.StartsWith("mat_sculpted_", StringComparison.Ordinal) && _sculptedShader != null && existing is BaseMaterial3D bm)
            {
                var sm = new ShaderMaterial { ResourceName = key, Shader = _sculptedShader };
                if (bm.AlbedoTexture != null) sm.SetShaderParameter("albedo_texture", bm.AlbedoTexture);
                if (bm.NormalTexture != null) { sm.SetShaderParameter("normal_texture", bm.NormalTexture); sm.SetShaderParameter("use_normal_map", true); }
                sm.SetShaderParameter("warm_window_glow", 0.04f);
                sm.SetShaderParameter("albedo_saturation", 0.92f);
                sm.SetShaderParameter("albedo_gamma", 1.02f);
                _materials[key] = sm;
                return sm;
            }
            return null;
        }

        private void BindSubtree(Node? root, string foliageClass = "tree", bool disableShadow = false, uint? visualLayer = null)
        {
            if (root == null) return;
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (mi.Mesh == null) continue;
                if (disableShadow) mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                if (visualLayer.HasValue) mi.Layers = visualLayer.Value;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? ex = mi.GetSurfaceOverrideMaterial(s) ?? mi.Mesh.SurfaceGetMaterial(s);
                    string rname = ex?.ResourceName ?? "";
                    if (ResolveMaterial(rname, ex, foliageClass) is Material bound)
                        mi.SetSurfaceOverrideMaterial(s, bound);
                }
            }
        }

        private void BindBakedSceneMaterialsAndLayers()
        {
            BindSubtree(GetNodeOrNull("WorldGeometry/CityArchitecture"), "tree");
            BindSubtree(GetNodeOrNull("WorldGeometry/CityLandscape"), "tree", disableShadow: true);
            BindSubtree(GetNodeOrNull("WorldGeometry/RiverWater"), "tree", disableShadow: true, visualLayer: 2u);
            // Keep hero shadows on Sanctuary, Guild & Garden Park; budget shadows & reflection layer on outer districts for <= 350 draw calls!
            BindSubtree(GetNodeOrNull("Buildings"), "tree", disableShadow: true, visualLayer: 4u);
            BindSubtree(GetNodeOrNull("Buildings/sanctuary_citadel"), "tree", disableShadow: false, visualLayer: 1u);
            BindSubtree(GetNodeOrNull("Buildings/adventurers_guild"), "tree", disableShadow: false, visualLayer: 1u);
            BindSubtree(GetNodeOrNull("Buildings/garden_park"), "tree", disableShadow: false, visualLayer: 4u);
            BindSubtree(GetNodeOrNull("Buildings/harbor_gates"), "tree", disableShadow: false, visualLayer: 1u);
            BindSubtree(GetNodeOrNull(_spec.hero_fountain.id), "tree");
            BindSubtree(GetNodeOrNull("MarketStalls"), "tree", disableShadow: true, visualLayer: 4u);
            BindSubtree(GetNodeOrNull("PottedPlanters"), "potted", disableShadow: true, visualLayer: 4u);
            BindSubtree(GetNodeOrNull("GardenBushes"), "bush", disableShadow: true, visualLayer: 4u);
            BindSubtree(GetNodeOrNull("GardenTrees"), "tree", disableShadow: true, visualLayer: 1u);
            BindSubtree(GetNodeOrNull("HarborAndVista"), "tree", disableShadow: true, visualLayer: 1u);
        }

        private static ImageTexture CreateSoftDropletTexture()
        {
            const int sz = 32;
            var img = Image.CreateEmpty(sz, sz, false, Image.Format.Rgba8);
            for (int y = 0; y < sz; y++)
            {
                for (int x = 0; x < sz; x++)
                {
                    float dx = (x + 0.5f) / sz * 2f - 1f;
                    float dy = (y + 0.5f) / sz * 2f - 1f;
                    float r = MathF.Sqrt(dx * dx + dy * dy);
                    float a = Mathf.Clamp(1f - Mathf.SmoothStep(0.18f, 0.96f, r), 0f, 1f);
                    img.SetPixel(x, y, new Color(0.92f, 0.98f, 1.0f, a * a * 0.85f));
                }
            }
            return ImageTexture.CreateFromImage(img);
        }

        private void AttachLiveWaterParticles()
        {
            ImageTexture dropTex = CreateSoftDropletTexture();
            var quadF = new QuadMesh { Size = new Vector2(0.24f, 0.24f) };
            quadF.Material = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                AlbedoTexture = dropTex,
                AlbedoColor = new Color(0.90f, 0.97f, 1.0f, 0.86f),
            };

            Node? fNode = GetNodeOrNull(_spec.hero_fountain.id);
            if (fNode != null)
            {
                for (int i = 0; i < _spec.hero_fountain.spout_splash_points.Count; i++)
                {
                    float[] pt = _spec.hero_fountain.spout_splash_points[i];
                    var proc = new ParticleProcessMaterial
                    {
                        EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Sphere,
                        EmissionSphereRadius = 0.16f,
                        Direction = new Vector3(0f, 1f, 0f),
                        Spread = 42f,
                        InitialVelocityMin = 1.0f,
                        InitialVelocityMax = 2.1f,
                        Gravity = new Vector3(0f, -6.5f, 0f),
                        ScaleMin = 0.55f,
                        ScaleMax = 1.25f,
                    };
                    var gpu = new GpuParticles3D
                    {
                        Name = $"SplashParticles_{i}",
                        Position = new Vector3(pt[0], pt[1], pt[2]),
                        Amount = 22,
                        Lifetime = 0.65,
                        Emitting = true,
                        ProcessMaterial = proc,
                        DrawPass1 = quadF,
                        Layers = 4u,
                    };
                    fNode.AddChild(gpu);
                    _fountainParticles.Add(gpu);
                }
            }

            var quadWf = new QuadMesh { Size = new Vector2(3.6f, 3.6f) };
            quadWf.Material = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                AlbedoTexture = dropTex,
                AlbedoColor = new Color(0.88f, 0.96f, 1.0f, 0.44f),
            };
            for (int i = 0; i < _spec.waterfalls.Count; i++)
            {
                var wf = _spec.waterfalls[i];
                var wfProc = new ParticleProcessMaterial
                {
                    EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Box,
                    EmissionBoxExtents = new Vector3(3.4f, 0.5f, 2.2f),
                    Direction = new Vector3(0f, 1f, 0f),
                    Spread = 55f,
                    InitialVelocityMin = 1.4f,
                    InitialVelocityMax = 3.2f,
                    Gravity = new Vector3(0f, -1.8f, 0f),
                    ScaleMin = 0.8f,
                    ScaleMax = 1.8f,
                };
                AddChild(new GpuParticles3D
                {
                    Name = $"WaterfallMist_{i}",
                    Position = new Vector3(wf.x_bot, wf.y_bot + 0.6f, wf.z_bot),
                    Amount = 20,
                    Lifetime = 1.6,
                    Emitting = true,
                    ProcessMaterial = wfProc,
                    DrawPass1 = quadWf,
                    Layers = 4u,
                });
            }
        }

        private bool PointInRiver(float gx, float gz)
        {
            var poly = _spec.river_polygon;
            if (poly.Count < 3) return false;
            bool inside = false;
            int j = poly.Count - 1;
            for (int i = 0; i < poly.Count; i++)
            {
                float xi = poly[i][0], zi = poly[i][1];
                float xj = poly[j][0], zj = poly[j][1];
                if (((zi > gz) != (zj > gz)) && (gx < (xj - xi) * (gz - zi) / ((zj - zi) + 1e-6f) + xi))
                    inside = !inside;
                j = i;
            }
            return inside;
        }

        private float SampleCircularHillY(float gx, float gz)
        {
            if (gx < -82f && gz >= -48f && gz <= 62f)
            {
                float dw = MathF.Max(0f, -86f - gx);
                return 5.10f + 0.14f * dw + 1.8f * MathF.Sin(gz * 0.04f) * MathF.Min(1f, dw / 18f);
            }
            if (gz > 74f && gx < 120f)
            {
                float df = MathF.Sqrt((gx + 44f) * (gx + 44f) + (gz - 86f) * (gz - 86f));
                if (df < 24f) return 3.10f + 0.08f * MathF.Max(0f, df - 14f);
                float dzs = MathF.Max(0f, gz - 92f);
                return 2.4f + 0.16f * dzs + 2.6f * MathF.Sin(gx * 0.028f) * MathF.Min(1f, dzs / 20f);
            }
            float r = MathF.Sqrt(gx * gx + gz * gz);
            float distOut = MathF.Max(0f, r - 64f);
            float northRise = MathF.Max(0f, -56f - gz);
            float farMtn = MathF.Max(0f, (MathF.Sqrt((gx * 0.72f) * (gx * 0.72f) + MathF.Max(0f, -88f - gz) * MathF.Max(0f, -88f - gz)) - 34f) / 115f);
            float gy = 5.4f + 0.15f * MathF.Min(distOut, 70f) + 0.11f * MathF.Max(0f, distOut - 70f) + 0.12f * northRise;
            if (gx < -52f && gz < -46f) gy = MathF.Max(gy, 17.8f + 0.14f * MathF.Max(0f, -52f - gz));
            gy += 36.0f * MathF.Pow(farMtn, 1.35f) * (0.62f + 0.38f * MathF.Sin(gx * 0.024f + 0.6f) * MathF.Cos(gz * 0.018f));
            gy += 3.0f * MathF.Sin(gx * 0.036f + 0.5f) * MathF.Cos(gz * 0.032f) * MathF.Min(1f, distOut / 26f);
            return gy;
        }

        private void SpawnMultiMeshFromGlb(Node parent, string label, string glbPath, List<Transform3D> xforms, string foliageClass)
        {
            if (xforms.Count == 0 || !ResourceLoader.Exists(glbPath)) return;
            var ps = GD.Load<PackedScene>(glbPath);
            var tmp = ps.Instantiate<Node3D>();
            var group = new Node3D { Name = label };
            parent.AddChild(group);

            int idx = 0;
            foreach (MeshInstance3D srcMi in tmp.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (srcMi.Mesh == null) continue;
                Mesh meshCopy = (Mesh)srcMi.Mesh.Duplicate();
                for (int s = 0; s < meshCopy.GetSurfaceCount(); s++)
                {
                    Material? ex = meshCopy.SurfaceGetMaterial(s);
                    if (ResolveMaterial(ex?.ResourceName ?? "", ex, foliageClass) is Material bound)
                        meshCopy.SurfaceSetMaterial(s, bound);
                }
                var mm = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    Mesh = meshCopy,
                    InstanceCount = xforms.Count,
                };
                Transform3D localTf = srcMi.Transform;
                for (int i = 0; i < xforms.Count; i++)
                    mm.SetInstanceTransform(i, xforms[i] * localTf);

                group.AddChild(new MultiMeshInstance3D
                {
                    Name = $"{label}_Part{idx++}",
                    Multimesh = mm,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    Layers = 4u,
                });
            }
            tmp.QueueFree();
        }

        private void BuildOuterAlpineWoodlandsMultiMesh()
        {
            var root = new Node3D { Name = "OuterAlpineWoodlands" };
            AddChild(root);

            var rng = new Random(202611);
            var emeraldTrees = new List<Transform3D>();
            var blossomTrees = new List<Transform3D>();
            var woodlandShrubs = new List<Transform3D>();

            foreach (var at in _spec.ambient_trees)
            {
                if (PointInRiver(at.x, at.z)) continue;
                float y = SampleCircularHillY(at.x, at.z);
                float sc = Math.Clamp(at.r * 0.48f, 1.3f, 2.0f);
                float yaw = (float)(rng.NextDouble() * Math.PI * 2.0);
                var tf = new Transform3D(Basis.FromEuler(new Vector3(0f, yaw, 0f)).Scaled(Vector3.One * sc), new Vector3(at.x, y - 0.35f, at.z));
                if (rng.NextDouble() < 0.22) blossomTrees.Add(tf); else emeraldTrees.Add(tf);
                float ox = (float)(rng.NextDouble() * 3.0 - 1.5);
                float oz = (float)(rng.NextDouble() * 3.0 - 1.5);
                if (!PointInRiver(at.x + ox, at.z + oz))
                    woodlandShrubs.Add(new Transform3D(Basis.Identity.Scaled(Vector3.One * (sc * 0.9f)), new Vector3(at.x + ox, SampleCircularHillY(at.x + ox, at.z + oz) - 0.18f, at.z + oz)));
            }

            // Dense continuous hillside groves carpeting the green alpine valley around Maro Bell (0 extra draw calls!)
            for (int i = 0; i < 230; i++)
            {
                float ang = (float)(rng.NextDouble() * Math.PI * 2.0);
                float rad = 71f + (float)(rng.NextDouble() * 92.0);
                float gx = rad * MathF.Cos(ang);
                float gz = rad * MathF.Sin(ang);
                if (gz > 118f || gz < -158f || MathF.Abs(gx) > 158f) continue;
                if (PointInRiver(gx, gz)) continue;
                if (MathF.Sqrt((gx + 44f) * (gx + 44f) + (gz - 86f) * (gz - 86f)) < 22f) continue;
                if (MathF.Sqrt((gx + 62f) * (gx + 62f) + (gz - 118f) * (gz - 118f)) < 36f) continue;
                if (MathF.Sqrt((gx + 92f) * (gx + 92f) + (gz - 34f) * (gz - 34f)) < 25f) continue;
                if (MathF.Sqrt((gx - 68f) * (gx - 68f) + (gz - 102f) * (gz - 102f)) < 26f) continue;
                if (gx > 42f && gx < 68f && gz > 38f && gz < 66f) continue;
                if (MathF.Sqrt((gx - 42f) * (gx - 42f) + (gz - 65f) * (gz - 65f)) < 18f) continue;
                if (MathF.Sqrt((gx - 12f) * (gx - 12f) + (gz - 72f) * (gz - 72f)) < 14f) continue;
                if (MathF.Abs(gz - 6.8f) < 9f && gx < -60f) continue;
                if (MathF.Abs(gz - 6.0f) < 9f && gx > 60f) continue;
                if (gx < -66f && gx > -86f && gz < -30f && gz > -64f) continue;
                float y = SampleCircularHillY(gx, gz);
                if (y < 1.2f) continue;
                float sc = 1.35f + (float)(rng.NextDouble() * 1.15);
                float yaw = (float)(rng.NextDouble() * Math.PI * 2.0);
                var tf = new Transform3D(Basis.FromEuler(new Vector3(0f, yaw, 0f)).Scaled(Vector3.One * sc), new Vector3(gx, y - 0.45f, gz));
                if (rng.NextDouble() < 0.14) blossomTrees.Add(tf); else emeraldTrees.Add(tf);
                if (i % 2 == 0)
                    woodlandShrubs.Add(new Transform3D(Basis.Identity.Scaled(Vector3.One * (sc * 0.88f)), new Vector3(gx + 1.5f, SampleCircularHillY(gx + 1.5f, gz + 1.1f) - 0.18f, gz + 1.1f)));
            }

            SpawnMultiMeshFromGlb(root, "MM_EmeraldTrees", $"{CleanAssetDir}/tree_emerald_fluffy.glb", emeraldTrees, "tree");
            SpawnMultiMeshFromGlb(root, "MM_BlossomTrees", $"{CleanAssetDir}/tree_blossom_fluffy.glb", blossomTrees, "tree");
            SpawnMultiMeshFromGlb(root, "MM_HillShrubs", $"{CleanAssetDir}/bush_emerald_large.glb", woodlandShrubs, "bush");
        }

        private void AddBoxBody(Node parent, string name, Vector3 size, Vector3 pos, uint layerBit, Basis? basis = null)
        {
            var sb = new StaticBody3D { Name = name, CollisionLayer = layerBit, CollisionMask = 0 };
            sb.Transform = new Transform3D(basis ?? Basis.Identity, pos);
            sb.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
            parent.AddChild(sb);
        }

        private void AddPolygonSlabCollider(Node parent, string name, List<float[]> poly, float yTop, uint layerBit)
        {
            var pts2 = new Vector2[poly.Count];
            for (int i = 0; i < poly.Count; i++)
                pts2[i] = new Vector2(poly[i][0], poly[i][1]);

            int[] idx = Geometry2D.TriangulatePolygon(pts2);
            if (idx.Length < 3) return;

            var faces = new Vector3[idx.Length];
            for (int t = 0; t < idx.Length; t += 3)
            {
                Vector3 a = new Vector3(pts2[idx[t]].X, yTop, pts2[idx[t]].Y);
                Vector3 b = new Vector3(pts2[idx[t + 1]].X, yTop, pts2[idx[t + 1]].Y);
                Vector3 c = new Vector3(pts2[idx[t + 2]].X, yTop, pts2[idx[t + 2]].Y);
                Vector3 n = (b - a).Cross(c - a);
                if (n.Y > 0f)
                {
                    faces[t] = a; faces[t + 1] = c; faces[t + 2] = b;
                }
                else
                {
                    faces[t] = a; faces[t + 1] = b; faces[t + 2] = c;
                }
            }

            var shape = new ConcavePolygonShape3D { Data = faces, BackfaceCollision = true };
            var sb = new StaticBody3D { Name = name, CollisionLayer = layerBit, CollisionMask = 0 };
            sb.AddChild(new CollisionShape3D { Shape = shape });
            parent.AddChild(sb);
        }

        private void AddRampCollider(Node parent, string name, float x0, float y0, float z0, float x1, float y1, float z1, float width, uint layerBit)
        {
            Vector3 p0 = new Vector3(x0, y0, z0);
            Vector3 p1 = new Vector3(x1, y1, z1);
            Vector3 delta = p1 - p0;
            float slopeLen = delta.Length() + 0.50f;
            Vector3 fwd = delta.Normalized();
            Vector3 right = Vector3.Up.Cross(fwd);
            if (right.LengthSquared() < 1e-5f) right = Vector3.Right;
            right = right.Normalized();
            Vector3 up = fwd.Cross(right).Normalized();
            Basis basis = new Basis(right, up, fwd);
            Vector3 mid = 0.5f * (p0 + p1) - up * 0.14f;
            AddBoxBody(parent, name, new Vector3(width, 0.28f, slopeLen), mid, layerBit, basis);
        }

        private void BuildPhysicsColliders()
        {
            var colRoot = new Node3D { Name = "V2Colliders" };
            AddChild(colRoot);

            foreach (var pz in _spec.paving_zones)
            {
                if (pz.polygon != null && pz.polygon.Count >= 3)
                    AddPolygonSlabCollider(colRoot, $"ColPav_{pz.id}", pz.polygon, pz.y, PavingPhysicsBit);
                else
                    AddBoxBody(colRoot, $"ColPav_{pz.id}", new Vector3(pz.x1 - pz.x0, 0.50f, pz.z1 - pz.z0), new Vector3(0.5f * (pz.x0 + pz.x1), pz.y - 0.25f, 0.5f * (pz.z0 + pz.z1)), PavingPhysicsBit);
            }

            foreach (var br in _spec.bridges)
                AddRampCollider(colRoot, $"ColBridge_{br.id}", br.x0, br.y0 ?? br.y, br.z0, br.x1, br.y1 ?? br.y, br.z1, br.width, PavingPhysicsBit);

            foreach (var dk in _spec.docks)
                AddBoxBody(colRoot, $"ColDock_{dk.id}", new Vector3(dk.x1 - dk.x0, 0.30f, dk.z1 - dk.z0), new Vector3(0.5f * (dk.x0 + dk.x1), dk.y - 0.15f, 0.5f * (dk.z0 + dk.z1)), PavingPhysicsBit);

            foreach (var st in _spec.stairs)
                AddRampCollider(colRoot, $"ColStair_{st.id}", st.x_bot, st.y_bot, st.z_bot, st.x_top, st.y_top, st.z_top, st.width, PavingPhysicsBit);

            foreach (var bed in _spec.garden_beds)
                AddBoxBody(colRoot, $"ColSoil_{bed.id}", new Vector3(bed.x1 - bed.x0, 0.40f, bed.z1 - bed.z0), new Vector3(0.5f * (bed.x0 + bed.x1), bed.y + 0.14f, 0.5f * (bed.z0 + bed.z1)), GardenSoilPhysicsBit);

            foreach (var lot in _spec.building_lots)
                AddBoxBody(colRoot, $"ColBldg_{lot.id}", new Vector3(lot.size[0] * 0.90f, lot.size[1] * 0.5f, lot.size[2] * 0.88f), new Vector3(lot.x, lot.y + lot.size[1] * 0.25f, lot.z), BuildingPhysicsBit, Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(lot.yaw_deg), 0f)));

            var f = _spec.hero_fountain;
            var fBody = new StaticBody3D { Name = "ColFountain", CollisionLayer = BuildingPhysicsBit, CollisionMask = 0, Position = new Vector3(f.x, f.y + 0.85f, f.z) };
            fBody.AddChild(new CollisionShape3D { Shape = new CylinderShape3D { Radius = 2.85f, Height = 1.70f } });
            colRoot.AddChild(fBody);

            foreach (var st in _spec.market_stalls)
                AddBoxBody(colRoot, $"ColStall_{st.id}", new Vector3(3.6f, 2.8f, 2.2f), new Vector3(st.x, st.y + 1.4f, st.z), BuildingPhysicsBit, Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(st.yaw_deg), 0f)));
        }

        private void SetupPlanarWaterReflection()
        {
            _waterReflVp = new SubViewport
            {
                Name = "V2WaterReflectionVp",
                Size = new Vector2I(384, 216),
                RenderTargetUpdateMode = _verifyMode ? SubViewport.UpdateMode.Once : SubViewport.UpdateMode.Always,
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Disabled,
            };
            AddChild(_waterReflVp);
            _waterReflCam = new Camera3D { Name = "V2WaterReflectionCam", Current = true, Near = 0.25f, Far = 520f, CullMask = 1u };
            _waterReflVp.AddChild(_waterReflCam);
            if (_materials.TryGetValue("mat_river_water", out Material? m) && m is ShaderMaterial sm)
            {
                sm.SetShaderParameter("planar_reflection_tex", _waterReflVp.GetTexture());
                sm.SetShaderParameter("use_planar_reflection", true);
            }
        }

        private void SyncWaterReflectionCamera(Vector3 camPos, Vector3 lookAt, float fov)
        {
            if (_waterReflVp == null || _waterReflCam == null) return;
            Vector3 rp = new Vector3(camPos.X, -camPos.Y, camPos.Z);
            Vector3 rt = new Vector3(lookAt.X, -lookAt.Y, lookAt.Z);
            if ((rt - rp).LengthSquared() < 0.0001f) return;
            _waterReflCam.Fov = fov;
            _waterReflCam.Position = rp;
            _waterReflCam.LookAt(rt, Vector3.Up);
            if (_verifyMode) _waterReflVp.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
        }

        private void CollectAnimatedShaders()
        {
            foreach (var kv in _materials)
            {
                if (kv.Value is not ShaderMaterial sm) continue;
                string code = sm.Shader?.Code ?? "";
                if (code.Contains("uniform float time_offset", StringComparison.Ordinal))
                    _timeShaderMats.Add(sm);
                if (code.Contains("uniform vec3 actor_pos", StringComparison.Ordinal))
                    _actorPushMats.Add(sm);
            }
        }

        private static void HideOverheadLabels(Node root)
        {
            foreach (Label3D l in root.FindChildren("*", nameof(Label3D), true, false).OfType<Label3D>())
                l.Visible = false;
        }

        private static void SetSubtreeVisualLayer(Node root, uint layerMask)
        {
            foreach (VisualInstance3D vi in root.FindChildren("*", nameof(VisualInstance3D), true, false).OfType<VisualInstance3D>())
                vi.Layers = layerMask;
        }

        private void SpawnPlayerD()
        {
            var sp = _spec.player_spawn;
            _playerBody = new CharacterBody3D
            {
                Name = "PlayerD",
                CollisionLayer = 0,
                CollisionMask = AllWalkableMask,
                Position = new Vector3(sp.x, sp.y, sp.z),
                FloorMaxAngle = Mathf.DegToRad(52f),
                FloorSnapLength = 0.35f,
            };
            _playerBody.AddChild(new CollisionShape3D { Shape = new CapsuleShape3D { Radius = 0.30f, Height = 1.24f }, Position = new Vector3(0f, 0.62f, 0f) });
            AddChild(_playerBody);

            _playerView = new EntityView(EntityKind.Player, PipelineCharVerify.MaroGirlKey);
            HideOverheadLabels(_playerView.Root);
            _playerBody.AddChild(_playerView.Root);
            _playerView.Root.Rotation = new Vector3(0f, Mathf.DegToRad(sp.yaw_deg), 0f);
        }

        private void SpawnTownsfolk()
        {
            var npcRoot = new Node3D { Name = "Townsfolk" };
            AddChild(npcRoot);
            for (int i = 0; i < _spec.townsfolk.Count; i++)
            {
                var npc = _spec.townsfolk[i];
                var ev = new EntityView(EntityKind.Player, PipelineCharVerify.MaroGirlKey);
                HideOverheadLabels(ev.Root);
                SetSubtreeVisualLayer(ev.Root, 4u);
                ev.Root.Name = string.IsNullOrEmpty(npc.id) ? $"Townsfolk_{i}" : npc.id;
                ev.Root.Position = new Vector3(npc.x, npc.y, npc.z);
                ev.Root.Rotation = new Vector3(0f, Mathf.DegToRad(npc.yaw_deg), 0f);
                npcRoot.AddChild(ev.Root);
            }
        }

        private void MovePlayerWithStepUp(Vector3 desiredHorizVel, float dt, bool allowJump)
        {
            if (_playerBody == null) return;
            Vector3 vel = _playerBody.Velocity;
            vel.X = desiredHorizVel.X;
            vel.Z = desiredHorizVel.Z;
            bool wasOnFloor = _playerBody.IsOnFloor();
            if (!wasOnFloor) vel.Y -= 20.0f * dt;
            else if (allowJump) vel.Y = 7.0f;

            Vector3 startPos = _playerBody.GlobalPosition;
            _playerBody.Velocity = vel;
            _playerBody.MoveAndSlide();

            float wantDist = new Vector2(desiredHorizVel.X, desiredHorizVel.Z).Length() * dt;
            float movedDist = new Vector2(_playerBody.GlobalPosition.X - startPos.X, _playerBody.GlobalPosition.Z - startPos.Z).Length();
            if (wasOnFloor && !allowJump && wantDist > 0.01f && movedDist < wantDist * 0.45f)
            {
                Vector3 tryUp = new Vector3(0f, MaxStepHeightM, 0f);
                if (!_playerBody.TestMove(_playerBody.GlobalTransform, tryUp))
                {
                    Transform3D lifted = _playerBody.GlobalTransform.Translated(tryUp);
                    Vector3 horizStep = new Vector3(desiredHorizVel.X * dt, 0f, desiredHorizVel.Z * dt);
                    if (!_playerBody.TestMove(lifted, horizStep))
                    {
                        Transform3D forwardTf = lifted.Translated(horizStep);
                        var kCol = new KinematicCollision3D();
                        if (_playerBody.TestMove(forwardTf, new Vector3(0f, -(MaxStepHeightM + 0.06f), 0f), kCol))
                            _playerBody.GlobalPosition = forwardTf.Origin + kCol.GetTravel();
                    }
                }
            }
        }

        private void SetupInteractiveCameraAndHud()
        {
            _playCam = new Camera3D { Name = "PlayCam", Current = true, Fov = 54f, Near = 0.15f, Far = 650f };
            AddChild(_playCam);
            var canvas = new CanvasLayer();
            AddChild(canvas);
            var lbl = new Label
            {
                Text = "Maro Bell Circular 6-District Town (v2.4) | WASD Move | Shift Sprint | Space Jump | Drag Orbit | 1-6 Districts | Esc Quit",
                Position = new Vector2(14, 12),
            };
            lbl.AddThemeColorOverride("font_color", Colors.White);
            lbl.AddThemeColorOverride("font_outline_color", Colors.Black);
            lbl.AddThemeConstantOverride("outline_size", 4);
            canvas.AddChild(lbl);
        }

        public override void _Input(InputEvent @event)
        {
            if (!_interactiveReady || _playerBody == null) return;
            if (@event is InputEventMouseButton mb)
            {
                if (mb.ButtonIndex == MouseButton.Left || mb.ButtonIndex == MouseButton.Right) _dragging = mb.Pressed;
                else if (mb.ButtonIndex == MouseButton.WheelUp && mb.Pressed) _camDist = Mathf.Clamp(_camDist - 1.0f, 2.5f, 36.0f);
                else if (mb.ButtonIndex == MouseButton.WheelDown && mb.Pressed) _camDist = Mathf.Clamp(_camDist + 1.0f, 2.5f, 36.0f);
            }
            else if (@event is InputEventMouseMotion mm && _dragging)
            {
                _camYaw -= mm.Relative.X * 0.0055f;
                _camPitch = Mathf.Clamp(_camPitch - mm.Relative.Y * 0.0045f, Mathf.DegToRad(-75f), Mathf.DegToRad(-4f));
            }
            else if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                if (key.Keycode == Key.Escape) { GetTree().Quit(0); return; }
                int idx = key.Keycode switch { Key.Key1 => 0, Key.Key2 => 1, Key.Key3 => 2, Key.Key4 => 3, Key.Key5 => 4, Key.Key6 => 5, _ => -1 };
                if (idx >= 0 && idx < Teleports.Length)
                {
                    var tp = Teleports[idx];
                    _playerBody.GlobalPosition = tp.Pos;
                    _playerBody.Velocity = Vector3.Zero;
                    if (_playerView != null) _playerView.Root.Rotation = new Vector3(0f, Mathf.DegToRad(tp.YawDeg), 0f);
                }
            }
        }

        public override void _PhysicsProcess(double delta)
        {
            float dt = (float)delta;
            if (!_freezeSimTime)
            {
                _simTime += dt;
                foreach (var sm in _timeShaderMats) sm.SetShaderParameter("time_offset", _simTime);
            }
            if (_playerBody != null)
            {
                Vector3 p = _playerBody.GlobalPosition;
                foreach (var sm in _actorPushMats) sm.SetShaderParameter("actor_pos", p);
            }
            if (!_interactiveReady || _playerBody == null || _playCam == null || _playerView == null) return;

            Vector2 moveIn = Vector2.Zero;
            if (Godot.Input.IsKeyPressed(Key.W) || Godot.Input.IsKeyPressed(Key.Up)) moveIn.Y -= 1f;
            if (Godot.Input.IsKeyPressed(Key.S) || Godot.Input.IsKeyPressed(Key.Down)) moveIn.Y += 1f;
            if (Godot.Input.IsKeyPressed(Key.A) || Godot.Input.IsKeyPressed(Key.Left)) moveIn.X -= 1f;
            if (Godot.Input.IsKeyPressed(Key.D) || Godot.Input.IsKeyPressed(Key.Right)) moveIn.X += 1f;

            Vector3 forward = new Vector3(-Mathf.Sin(_camYaw), 0f, -Mathf.Cos(_camYaw)).Normalized();
            Vector3 right = new Vector3(Mathf.Cos(_camYaw), 0f, -Mathf.Sin(_camYaw)).Normalized();
            Vector3 dir = right * moveIn.X - forward * moveIn.Y;
            if (dir.LengthSquared() > 0.001f) dir = dir.Normalized();

            float speed = Godot.Input.IsKeyPressed(Key.Shift) ? 10.5f : 5.8f;
            Vector3 desired = new Vector3(
                Mathf.Lerp(_playerBody.Velocity.X, dir.X * speed, Mathf.Clamp(dt * 12f, 0f, 1f)),
                0f,
                Mathf.Lerp(_playerBody.Velocity.Z, dir.Z * speed, Mathf.Clamp(dt * 12f, 0f, 1f)));
            MovePlayerWithStepUp(desired, dt, Godot.Input.IsKeyPressed(Key.Space));

            Vector3 horizVel = new Vector3(_playerBody.Velocity.X, 0f, _playerBody.Velocity.Z);
            if (horizVel.LengthSquared() > 0.08f)
            {
                float targetYaw = Mathf.Atan2(horizVel.X, horizVel.Z);
                Vector3 r = _playerView.Root.Rotation;
                r.Y = Mathf.LerpAngle(r.Y, targetYaw, Mathf.Clamp(dt * 12f, 0f, 1f));
                _playerView.Root.Rotation = r;
            }
            _playerView.UpdateAnimation(horizVel);

            Vector3 focus = _playerBody.GlobalPosition + new Vector3(0f, 1.15f, 0f);
            float cosP = Mathf.Cos(_camPitch);
            Vector3 desiredCam = focus + new Vector3(Mathf.Sin(_camYaw) * cosP, -Mathf.Sin(_camPitch), Mathf.Cos(_camYaw) * cosP) * _camDist;
            if (desiredCam.Y < 0.8f) desiredCam.Y = 0.8f;
            _playCam.GlobalPosition = _playCam.GlobalPosition.Lerp(desiredCam, Mathf.Clamp(dt * 14f, 0f, 1f));
            _playCam.LookAt(focus, Vector3.Up);
            SyncWaterReflectionCamera(_playCam.GlobalPosition, focus, _playCam.Fov);
        }

        private void Report(string label, bool pass)
        {
            _checks.Add((label, pass));
            GD.Print($"{Tag} {(pass ? "PASS" : "FAIL")}  {label}");
        }

        private async Task RunAllSixProofGatesAsync()
        {
            Directory.CreateDirectory(RenderOutDir);
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            _verifyVp = new SubViewport
            {
                Name = "V2VerifyVp",
                Size = new Vector2I(1024, 576),
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Msaa2X,
                RenderTargetUpdateMode = SubViewport.UpdateMode.Always,
            };
            AddChild(_verifyVp);
            _verifyCam = new Camera3D { Name = "V2VerifyCam", Current = true, Near = 0.15f, Far = 680f, Fov = 54f };
            _verifyVp.AddChild(_verifyCam);

            VerifyGateS1SurfaceMask();
            VerifyGateU1UrbanLotsAndScale();
            await VerifyGateP1FreeWalkBotAsync();
            (Image pot0, Image pot1, Image pot2) = await VerifyGateM1WindBoundAsync();
            Image fountainStrip = await VerifyGateV1LiveFountainAsync();
            SaveCombinedMotionProofStrip(fountainStrip, pot0, pot1, pot2);

            // 6 Canonical Circular Maro Bell Showcase Plates directly matching ref_10!
            await SnapAndSaveAsync("F01_Ref10_AerialMatch_1024.jpg", new Vector3(-22.0f, 96.0f, 132.0f), new Vector3(0.0f, 5.0f, 2.0f), 50f, new Vector3(-3.5f, 5.20f, 7.5f), -155f);
            await SnapAndSaveAsync("F02_SouthBridgeAndHarbor_1024.jpg", new Vector3(-62.0f, 27.0f, 118.0f), new Vector3(-2.0f, 10.0f, 8.0f), 54f, new Vector3(-31.0f, 4.20f, 69.5f), -156f);
            await SnapAndSaveAsync("F03_PlazaToSanctuaryAxis_1024.jpg", new Vector3(-8.5f, 8.2f, 16.5f), new Vector3(14.0f, 15.0f, -40.0f), 56f, new Vector3(-3.0f, 5.20f, 7.5f), -158f);
            await SnapAndSaveAsync("F04_WestMarketAndBridge_1024.jpg", new Vector3(-92.0f, 16.0f, 34.0f), new Vector3(-42.0f, 8.0f, -2.0f), 54f, new Vector3(-48.0f, 5.20f, 4.2f), -90f);
            await SnapAndSaveAsync("F05_SakuraParkAndSEFalls_1024.jpg", new Vector3(68.0f, 22.0f, 102.0f), new Vector3(26.0f, 8.0f, 34.0f), 54f, new Vector3(20.0f, 5.20f, 24.0f), 45f);
            await SnapAndSaveAsync("F06_FountainLiveHero_1024.jpg", new Vector3(-5.8f, 7.8f, 5.8f), new Vector3(0.0f, 7.0f, 0.0f), 50f, new Vector3(-2.6f, 5.20f, 3.0f), 135f);
            await SnapAndSaveAsync("F08_SouthGateBridgeDeck_1024.jpg", new Vector3(-22.0f, 10.5f, 51.5f), new Vector3(-34.0f, 3.4f, 79.0f), 56f, new Vector3(-28.0f, 4.70f, 62.8f), 24f);
            await SnapAndSaveAsync("F09_SouthAveStreetWalk_1024.jpg", new Vector3(-21.5f, 9.6f, 47.0f), new Vector3(-11.0f, 5.6f, 22.0f), 54f, new Vector3(-19.5f, 5.20f, 42.5f), -156f);

            await VerifyGateQ1PerfAsync();

            int failed = _checks.Count(c => !c.Pass);
            GD.Print($"{Tag} VERDICT {(failed == 0 ? "PASS" : $"FAIL ({failed} issue(s))")}");
            GetTree().Quit(failed == 0 ? 0 : 1);
        }

        private void VerifyGateS1SurfaceMask()
        {
            var space = GetWorld3D().DirectSpaceState;
            int onPaving = 0, onSoil = 0;
            var allFlora = _spec.garden_bushes.Concat(_spec.garden_trees).ToList();
            foreach (var b in allFlora)
            {
                var hPav = space.IntersectRay(PhysicsRayQueryParameters3D.Create(new Vector3(b.x, b.y + 1.5f, b.z), new Vector3(b.x, b.y - 1.5f, b.z), PavingPhysicsBit));
                var hSoil = space.IntersectRay(PhysicsRayQueryParameters3D.Create(new Vector3(b.x, b.y + 1.5f, b.z), new Vector3(b.x, b.y - 1.5f, b.z), GardenSoilPhysicsBit));
                if (hSoil != null && hSoil.Count > 0) onSoil++;
                if (hPav != null && hPav.Count > 0)
                {
                    float py = hPav["position"].AsVector3().Y;
                    float sy = (hSoil != null && hSoil.Count > 0) ? hSoil["position"].AsVector3().Y : -99f;
                    if (py >= sy - 0.05f) { onPaving++; GD.PrintErr($"{Tag} GATE_S1 flora_on_paving {b.id}"); }
                }
            }
            Report($"GATE_S1 SURFACE_MASK_CHECK bushes={_spec.garden_bushes.Count} trees={_spec.garden_trees.Count} on_soil={onSoil}/{allFlora.Count} on_paving={onPaving}", onPaving == 0 && onSoil == allFlora.Count);
        }

        private void VerifyGateU1UrbanLotsAndScale()
        {
            var space = GetWorld3D().DirectSpaceState;
            int scaleOk = 0, apronOk = 0;
            foreach (var lot in _spec.building_lots)
            {
                float h = lot.size[1];
                bool sOk = lot.scale_class switch
                {
                    "1F" => h >= 7.2f && h <= 8.8f,
                    "2F" => h >= 10.4f && h <= 12.8f,
                    "Civic" => h >= 13.5f && h <= 18.0f,
                    "Landmark" => h >= 22.0f && h <= 34.0f,
                    _ => false,
                };
                if (sOk) scaleOk++; else GD.PrintErr($"{Tag} GATE_U1 scale_fail {lot.id} class={lot.scale_class} h={h:F2}m");

                float rad = Mathf.DegToRad(lot.yaw_deg);
                Vector3 fwd = new Vector3(Mathf.Sin(rad), 0f, Mathf.Cos(rad));
                Vector3 right = new Vector3(Mathf.Cos(rad), 0f, -Mathf.Sin(rad));
                bool allFlat = true;
                for (int fi = 0; fi < 3; fi++)
                {
                    float distF = lot.door_local_z + 0.6f + fi * 1.45f;
                    for (int ri = -1; ri <= 1; ri++)
                    {
                        Vector3 p = new Vector3(lot.x, lot.y, lot.z) + fwd * distF + right * (ri * 1.55f);
                        var hit = space.IntersectRay(PhysicsRayQueryParameters3D.Create(p + Vector3.Up * 2.0f, p + Vector3.Down * 2.0f, PavingPhysicsBit));
                        if (hit == null || hit.Count == 0 || MathF.Abs(hit["position"].AsVector3().Y - lot.y) > 0.12f)
                        {
                            allFlat = false;
                            GD.PrintErr($"{Tag} GATE_U1 missing_door_apron {lot.id} at ({p.X:F2},{p.Z:F2})");
                        }
                    }
                }
                if (allFlat) apronOk++;
            }
            Report($"GATE_U1 URBAN_LOT_AND_SCALE_CHECK lots={_spec.building_lots.Count} scale_ok={scaleOk} door_apron_ok={apronOk}", scaleOk == _spec.building_lots.Count && apronOk == _spec.building_lots.Count);
        }

        private async Task VerifyGateP1FreeWalkBotAsync()
        {
            if (_playerBody == null) { Report("GATE_P1 player missing", false); return; }
            int reached = 0, snags = 0, falls = 0;
            var wps = _spec.patrol_waypoints;
            _playerBody.GlobalPosition = new Vector3(wps[0].x, wps[0].y + 0.08f, wps[0].z);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            for (int i = 1; i < wps.Count; i++)
            {
                Vector3 target = new Vector3(wps[i].x, wps[i].y, wps[i].z);
                bool hitWp = false;
                int stuckTicks = 0;
                for (int tick = 0; tick < 820; tick++)
                {
                    Vector3 cur = _playerBody.GlobalPosition;
                    Vector2 deltaXZ = new Vector2(target.X - cur.X, target.Z - cur.Z);
                    if (deltaXZ.Length() < 0.95f && MathF.Abs(cur.Y - target.Y) < 0.70f) { hitWp = true; break; }
                    Vector2 dir = deltaXZ.Normalized();
                    Vector3 prev = cur;
                    MovePlayerWithStepUp(new Vector3(dir.X * 7.4f, 0f, dir.Y * 7.4f), 1f / 60f, false);
                    await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                    if (_playerBody.GlobalPosition.Y < -1.0f) { falls++; GD.PrintErr($"{Tag} GATE_P1 fell heading to {wps[i].id}"); break; }
                    if ((_playerBody.GlobalPosition - prev).Length() < 0.015f) stuckTicks++; else stuckTicks = 0;
                    if (stuckTicks > 25) { snags++; GD.PrintErr($"{Tag} GATE_P1 snag heading to {wps[i].id} at {_playerBody.GlobalPosition}"); break; }
                }
                if (hitWp) reached++;
                else GD.PrintErr($"{Tag} GATE_P1 missed {wps[i].id} ended at {_playerBody.GlobalPosition}");
            }
            Report($"GATE_P1 FREEWALK_STEPUP_BOT_CHECK segments={reached}/{wps.Count - 1} snags={snags} falls={falls}", reached == wps.Count - 1 && snags == 0 && falls == 0);
        }

        private async Task<Image> CaptureCameraImageAsync(Vector3 pos, Vector3 lookAt, float fov, float? manualTime = null)
        {
            if (manualTime.HasValue)
            {
                _freezeSimTime = true;
                foreach (var sm in _timeShaderMats)
                {
                    sm.SetShaderParameter("use_manual_time", true);
                    sm.SetShaderParameter("manual_time", manualTime.Value);
                    sm.SetShaderParameter("time_offset", manualTime.Value);
                }
            }
            _verifyCam!.Fov = fov;
            _verifyCam.GlobalPosition = pos;
            _verifyCam.LookAt(lookAt, Vector3.Up);
            SyncWaterReflectionCamera(pos, lookAt, fov);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            Image img = _verifyVp!.GetTexture().GetImage();
            if (manualTime.HasValue)
            {
                _freezeSimTime = false;
                foreach (var sm in _timeShaderMats) sm.SetShaderParameter("use_manual_time", false);
            }
            return img;
        }

        private static float ComputeChangedPixelPercent(Image a, Image b, float thresh = 0.035f)
        {
            int w = Math.Min(a.GetWidth(), b.GetWidth()), h = Math.Min(a.GetHeight(), b.GetHeight());
            int changed = 0, total = 0;
            for (int y = 0; y < h; y += 2)
                for (int x = 0; x < w; x += 2)
                {
                    Color ca = a.GetPixel(x, y), cb = b.GetPixel(x, y);
                    if (MathF.Abs(ca.R - cb.R) + MathF.Abs(ca.G - cb.G) + MathF.Abs(ca.B - cb.B) > thresh) changed++;
                    total++;
                }
            return total > 0 ? (100f * changed / total) : 0f;
        }

        private async Task<(Image, Image, Image)> VerifyGateM1WindBoundAsync()
        {
            float potMax = (_materials["mat_v2_foliage_potted"] as ShaderMaterial)?.GetShaderParameter("max_disp_m").AsSingle() ?? 1f;
            float hydMax = (_materials["mat_v2_hydrangea_purple"] as ShaderMaterial)?.GetShaderParameter("max_disp_m").AsSingle() ?? 1f;
            float bushMax = (_materials["mat_v2_foliage_bush"] as ShaderMaterial)?.GetShaderParameter("max_disp_m").AsSingle() ?? 1f;
            var pl = _spec.potted_planters.Count > 0 ? _spec.potted_planters[0] : new PlacementSpec { x = 0f, y = 5.2f, z = 8.2f };
            Vector3 pLook = new Vector3(pl.x, pl.y + 0.45f, pl.z);
            Vector3 pPos = pLook + new Vector3(0f, 1.15f, 1.75f);
            Image f0 = await CaptureCameraImageAsync(pPos, pLook, 34f, manualTime: 0.0f);
            Image f1 = await CaptureCameraImageAsync(pPos, pLook, 34f, manualTime: 0.35f);
            Image f2 = await CaptureCameraImageAsync(pPos, pLook, 34f, manualTime: 0.70f);
            float deltaPct = MathF.Max(ComputeChangedPixelPercent(f0, f1, 0.04f), ComputeChangedPixelPercent(f1, f2, 0.04f));
            bool ok = potMax <= 0.005f && hydMax <= 0.005f && bushMax <= 0.020f && deltaPct <= 3.0f;
            Report($"GATE_M1 WIND_BOUND_CHECK potted_max={potMax:F3}m hyd_max={hydMax:F3}m bush_max={bushMax:F3}m potted_delta={deltaPct:F2}% (<=3.0%)", ok);
            return (f0, f1, f2);
        }

        private async Task<Image> VerifyGateV1LiveFountainAsync()
        {
            Vector3 cPos = new Vector3(-4.2f, 7.6f, 4.2f);
            Vector3 cLook = new Vector3(0.0f, 6.85f, 0.0f);
            Image f0 = await CaptureCameraImageAsync(cPos, cLook, 42f, manualTime: 0.0f);
            Image f1 = await CaptureCameraImageAsync(cPos, cLook, 42f, manualTime: 0.55f);
            Image f2 = await CaptureCameraImageAsync(cPos, cLook, 42f, manualTime: 1.10f);
            float d01 = ComputeChangedPixelPercent(f0, f1, 0.03f);
            float d12 = ComputeChangedPixelPercent(f1, f2, 0.03f);
            int emitCount = _fountainParticles.Count(p => p.Emitting && p.Amount > 0);
            bool ok = emitCount == 4 && MathF.Max(d01, d12) >= 2.0f;
            Report($"GATE_V1 FOUNTAIN_LIVE_CHECK particles={emitCount}/4 jet_delta01={d01:F2}% jet_delta12={d12:F2}% (>=2.0%)", ok);

            Image strip = Image.CreateEmpty(960, 270, false, Image.Format.Rgb8);
            Image[] frames = { f0, f1, f2 };
            for (int i = 0; i < 3; i++)
            {
                Image r = (Image)frames[i].Duplicate();
                r.Convert(Image.Format.Rgb8);
                r.Resize(320, 270, Image.Interpolation.Bilinear);
                strip.BlitRect(r, new Rect2I(0, 0, 320, 270), new Vector2I(i * 320, 0));
            }
            return strip;
        }

        private static void SaveCombinedMotionProofStrip(Image fountainStrip, Image pot0, Image pot1, Image pot2)
        {
            Image p0 = (Image)pot0.Duplicate(); p0.Convert(Image.Format.Rgb8); p0.Resize(320, 270, Image.Interpolation.Bilinear);
            Image p1 = (Image)pot1.Duplicate(); p1.Convert(Image.Format.Rgb8); p1.Resize(320, 270, Image.Interpolation.Bilinear);
            Image p2 = (Image)pot2.Duplicate(); p2.Convert(Image.Format.Rgb8); p2.Resize(320, 270, Image.Interpolation.Bilinear);
            Image outImg = Image.CreateEmpty(960, 540, false, Image.Format.Rgb8);
            outImg.BlitRect(fountainStrip, new Rect2I(0, 0, 960, 270), new Vector2I(0, 0));
            outImg.BlitRect(p0, new Rect2I(0, 0, 320, 270), new Vector2I(0, 270));
            outImg.BlitRect(p1, new Rect2I(0, 0, 320, 270), new Vector2I(320, 270));
            outImg.BlitRect(p2, new Rect2I(0, 0, 320, 270), new Vector2I(640, 270));
            outImg.SaveJpg(Path.Combine(RenderOutDir, "F07_MotionProofStrip_1024.jpg"), 0.90f);
        }

        private async Task SnapAndSaveAsync(string fileName, Vector3 camPos, Vector3 lookAt, float fov, Vector3 playerPos, float playerYaw)
        {
            if (_playerBody != null) _playerBody.GlobalPosition = playerPos;
            if (_playerView != null) _playerView.Root.Rotation = new Vector3(0f, Mathf.DegToRad(playerYaw), 0f);
            Image img = await CaptureCameraImageAsync(camPos, lookAt, fov);
            img.Convert(Image.Format.Rgb8);
            img.SaveJpg(Path.Combine(RenderOutDir, fileName), 0.91f);
            GD.Print($"{Tag}   SAVED {fileName}");
        }

        private async Task VerifyGateQ1PerfAsync()
        {
            DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;
            if (_verifyVp == null || _verifyCam == null) { Report("GATE_Q1 verify viewport missing", false); return; }
            _verifyVp.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
            if (_waterReflVp != null) _waterReflVp.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
            Vector3 bPos = new Vector3(-56.0f, 22.0f, 108.0f);
            Vector3 bLook = new Vector3(-4.0f, 10.0f, 10.0f);
            _verifyCam.Fov = 54f;
            _verifyCam.GlobalPosition = bPos;
            _verifyCam.LookAt(bLook, Vector3.Up);
            SyncWaterReflectionCamera(bPos, bLook, 54f);

            Rid vpRid = _verifyVp.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);
            for (int w = 0; w < 6; w++)
            {
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
            }
            const int samples = 12;
            var gpuMs = new List<float>(samples);
            long dc = 0, prim = 0;
            for (int f = 0; f < samples; f++)
            {
                var sw = System.Diagnostics.Stopwatch.StartNew();
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
                sw.Stop();
                float vpGpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeGpu(vpRid);
                float vpCpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeCpu(vpRid);
                float setupCpu = (float)RenderingServer.GetFrameSetupTimeCpu();
                float g = vpGpu > 0.01f ? vpGpu : MathF.Max(0.05f, (float)sw.Elapsed.TotalMilliseconds - (vpCpu + setupCpu));
                gpuMs.Add(g);
                dc = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.DrawCallsInFrame);
                prim = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.PrimitivesInFrame);
            }
            gpuMs.Sort();
            float med = gpuMs[samples / 2];
            bool ok = med > 0.01f && med <= 10.0f && dc <= 350;
            Report($"GATE_Q1 PERF_CHECK gpu_med_ms={med:F2}ms (<=10.0ms) draw_calls={dc} (<=350) primitives={prim}", ok);
        }
    }
}
