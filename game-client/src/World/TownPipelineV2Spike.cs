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
    public sealed partial class TownPipelineV2Spike : Node3D
    {
        private const string Tag = "[TownV2Spike]";
        private const string RenderOutDir = "/tmp/town-v2-spike-renders";
        private const string SpikeAssetDir = "res://assets/models/env/maro-v2-spike";
        private const string CleanAssetDir = "res://assets/models/env/maro-clean";
        private const string CleanMatDir = "res://assets/materials/maro_clean";
        private const string V2MatDir = "res://assets/materials/maro_v2";

        private const uint PavingPhysicsBit = 1u << 0;      // Bit 1: Paved roads, plaza, stairs, dock
        private const uint GardenSoilPhysicsBit = 1u << 1;  // Bit 2: Framed soil/grass garden beds (Zone B)
        private const uint BuildingPhysicsBit = 1u << 2;    // Bit 3: Buildings, walls, props
        private const uint AllWalkableMask = PavingPhysicsBit | GardenSoilPhysicsBit | BuildingPhysicsBit;
        private const float MaxStepHeightM = 0.32f;

        private sealed class SpecRoot
        {
            public List<PavingZoneSpec> paving_zones { get; set; } = new();
            public List<StairSpec> stairs { get; set; } = new();
            public List<GardenBedSpec> garden_beds { get; set; } = new();
            public List<BuildingLotSpec> building_lots { get; set; } = new();
            public FountainSpec hero_fountain { get; set; } = new();
            public List<PlacementSpec> market_stalls { get; set; } = new();
            public List<PlacementSpec> potted_planters { get; set; } = new();
            public List<FoliageSpec> garden_bushes { get; set; } = new();
            public List<FoliageSpec> garden_trees { get; set; } = new();
            public List<WaypointSpec> patrol_waypoints { get; set; } = new();
        }
        private sealed class PavingZoneSpec { public string id { get; set; } = ""; public float x0 { get; set; } public float x1 { get; set; } public float z0 { get; set; } public float z1 { get; set; } public float y { get; set; } }
        private sealed class StairSpec { public string id { get; set; } = ""; public float cx { get; set; } public float width { get; set; } public float z_bot { get; set; } public float z_top { get; set; } public float y_bot { get; set; } public float y_top { get; set; } public int steps { get; set; } }
        private sealed class GardenBedSpec { public string id { get; set; } = ""; public float x0 { get; set; } public float x1 { get; set; } public float z0 { get; set; } public float z1 { get; set; } public float y { get; set; } }
        private sealed class BuildingLotSpec { public string id { get; set; } = ""; public string prefab { get; set; } = ""; public string scale_class { get; set; } = "2F"; public float[] size { get; set; } = Array.Empty<float>(); public float x { get; set; } public float y { get; set; } public float z { get; set; } public float yaw_deg { get; set; } public float door_local_z { get; set; } public string front_road { get; set; } = ""; }
        private sealed class FountainSpec { public string id { get; set; } = ""; public string prefab { get; set; } = ""; public float x { get; set; } public float y { get; set; } public float z { get; set; } public float[] size { get; set; } = Array.Empty<float>(); public List<float[]> spout_splash_points { get; set; } = new(); }
        private sealed class PlacementSpec { public string id { get; set; } = ""; public string prefab { get; set; } = ""; public float x { get; set; } public float y { get; set; } public float z { get; set; } public float yaw_deg { get; set; } }
        private sealed class FoliageSpec { public string id { get; set; } = ""; public string bed { get; set; } = ""; public string type { get; set; } = "emerald"; public float x { get; set; } public float y { get; set; } public float z { get; set; } public float scale { get; set; } = 1.0f; }
        private sealed class WaypointSpec { public string id { get; set; } = ""; public float x { get; set; } public float y { get; set; } public float z { get; set; } }

        private readonly Dictionary<string, Material> _materials = new(StringComparer.Ordinal);
        private readonly List<ShaderMaterial> _timeShaderMats = new();
        private readonly List<ShaderMaterial> _actorPushMats = new();
        private readonly List<GpuParticles3D> _fountainParticles = new();
        private readonly List<Node3D> _buildingNodes = new();
        private readonly List<Node3D> _bushNodes = new();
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
        private float _camPitch = -0.32f;
        private float _camDist = 7.8f;
        private bool _dragging;

        private static readonly (string Name, Vector3 Pos, float YawDeg)[] Teleports =
        {
            ("1: Waterfront Promenade", new Vector3(-16.0f, 2.45f, 20.0f), 105f),
            ("2: Plaza & Live Fountain", new Vector3(0.0f, 4.85f, 1.5f), 180f),
            ("3: Harbor Dock", new Vector3(-2.0f, 1.20f, 29.0f), 180f),
            ("4: Great Bell Sanctuary Terrace", new Vector3(0.0f, 10.70f, -35.5f), 0f),
        };

        public override async void _Ready()
        {
            _verifyMode = System.Environment.GetEnvironmentVariable("ATLAS_VERIFY_TOWN_V2") == "1";
            LoadSpec();
            ConfigureLightingAndQuality();
            LoadMaterialLibrary();
            BuildSceneFromSpec();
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
            GD.Print($"{Tag} Interactive 1-Block Proof Spike ready! WASD walk, Shift sprint, Space jump, Mouse drag orbit, Scroll zoom, 1..4 spots, Esc quit.");
        }

        private void LoadSpec()
        {
            string abs = Path.GetFullPath(Path.Combine(ProjectSettings.GlobalizePath("res://"), "..", "tools", "town_pipeline_v2", "maro_block1_spec.json"));
            string json = File.ReadAllText(abs);
            _spec = JsonSerializer.Deserialize<SpecRoot>(json) ?? new SpecRoot();
        }

        private void ConfigureLightingAndQuality()
        {
            RenderingServer.DirectionalShadowAtlasSetSize(2048, true);
            RenderingServer.DirectionalSoftShadowFilterSetQuality(RenderingServer.ShadowQuality.SoftMedium);
            if (GetNodeOrNull<DirectionalLight3D>("Sun") is DirectionalLight3D sun)
            {
                sun.LightColor = new Color(1.0f, 0.94f, 0.84f);
                sun.LightEnergy = 1.55f;
                sun.ShadowEnabled = true;
                sun.DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel2Splits;
                sun.DirectionalShadowMaxDistance = 88.0f;
                sun.ShadowBias = 0.02f;
                sun.ShadowNormalBias = 0.85f;
                sun.ShadowBlur = 1.2f;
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
                "mat_terrain_splat", "mat_cliff_rock", "mat_lantern_glass", "mat_fabric_cream",
                "mat_fabric_sail", "mat_river_water", "mat_water_basin", "mat_water_jet",
                "mat_bark", "mat_canopy_core_emerald", "mat_canopy_core_blossom",
                "mat_hydrangea_purple", "mat_hydrangea_pink", "mat_ember_flame",
                "mat_roof_civic_indigo", "mat_roof_maro_blue", "mat_roof_terracotta",
                "mat_bell_bronze", "mat_window_glow", "mat_plaster", "mat_roof_trim",
            };
            foreach (string s in cleanSlots)
            {
                string p = $"{CleanMatDir}/{s}.tres";
                if (ResourceLoader.Exists(p) && GD.Load<Material>(p) is Material m)
                    _materials[s] = m;
            }
            string[] v2Slots =
            {
                "mat_v2_foliage_tree", "mat_v2_foliage_bush", "mat_v2_foliage_potted",
                "mat_v2_blossom_tree", "mat_v2_blossom_bush",
                "mat_v2_hydrangea_purple", "mat_v2_hydrangea_pink",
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
                sm.SetShaderParameter("albedo_saturation", 0.90f);
                sm.SetShaderParameter("albedo_gamma", 1.03f);
                _materials[key] = sm;
                return sm;
            }
            return null;
        }

        private void BindSubtree(Node root, string foliageClass = "tree", bool disableShadow = false)
        {
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (mi.Mesh == null) continue;
                if (disableShadow) mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? ex = mi.GetSurfaceOverrideMaterial(s) ?? mi.Mesh.SurfaceGetMaterial(s);
                    string rname = ex?.ResourceName ?? "";
                    if (ResolveMaterial(rname, ex, foliageClass) is Material bound)
                        mi.SetSurfaceOverrideMaterial(s, bound);
                }
            }
        }

        private Node3D SpawnGlb(Node parent, string name, string resPath, Vector3 pos, float yawDeg = 0f, Vector3? scale = null, string foliageClass = "tree", bool disableShadow = false)
        {
            var ps = GD.Load<PackedScene>(resPath);
            var inst = ps.Instantiate<Node3D>();
            inst.Name = name;
            inst.Position = pos;
            inst.RotationDegrees = new Vector3(0f, yawDeg, 0f);
            if (scale.HasValue) inst.Scale = scale.Value;
            parent.AddChild(inst);
            BindSubtree(inst, foliageClass, disableShadow);
            return inst;
        }

        private void BuildSceneFromSpec()
        {
            var worldRoot = new Node3D { Name = "V2World" };
            AddChild(worldRoot);

            // 1. Merged Urban Block Skeleton + Isolated RiverWater
            SpawnGlb(worldRoot, "BlockSkeleton", $"{SpikeAssetDir}/maro_v2_block1_skeleton.glb", Vector3.Zero);
            Node3D river = SpawnGlb(worldRoot, "RiverWater", $"{SpikeAssetDir}/maro_v2_block1_river.glb", Vector3.Zero, disableShadow: true);
            foreach (MeshInstance3D mi in river.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                mi.Layers = 2u;

            // 2. Road-Locked Full-Scale Sculpted Buildings (true ref_10 proportions!)
            var bldgRoot = new Node3D { Name = "Buildings" };
            worldRoot.AddChild(bldgRoot);
            foreach (var lot in _spec.building_lots)
            {
                Node3D b = SpawnGlb(bldgRoot, lot.id, $"{SpikeAssetDir}/{lot.prefab}", new Vector3(lot.x, lot.y, lot.z), lot.yaw_deg);
                _buildingNodes.Add(b);
            }

            // 3. Live Animated Plaza Astrolabe Fountain + 4 GPUParticles3D Water Splash/Mist Emitters!
            var f = _spec.hero_fountain;
            Node3D fNode = SpawnGlb(worldRoot, f.id, $"{SpikeAssetDir}/{f.prefab}", new Vector3(f.x, f.y, f.z));
            AddFountainSplashParticles(fNode, f);

            // 4. Sculpted Market Stalls + Calm Potted Hydrangea Planters (<= 3mm sway!)
            var propRoot = new Node3D { Name = "StreetDressing" };
            worldRoot.AddChild(propRoot);
            foreach (var st in _spec.market_stalls)
                SpawnGlb(propRoot, st.id, $"{SpikeAssetDir}/{st.prefab}", new Vector3(st.x, st.y, st.z), st.yaw_deg);
            foreach (var pl in _spec.potted_planters)
            {
                Node3D pn = SpawnGlb(propRoot, pl.id, $"{SpikeAssetDir}/maro_v2_planter_calm.glb", new Vector3(pl.x, pl.y, pl.z), pl.yaw_deg, foliageClass: "potted");
                SetSubtreeVisualLayer(pn, 4u);
            }

            // 5. Zone-B Garden Bushes & Trees (STRICTLY inside framed soil/grass garden beds!)
            var folRoot = new Node3D { Name = "GardenFoliage" };
            worldRoot.AddChild(folRoot);
            foreach (var b in _spec.garden_bushes)
            {
                string glb = b.type == "blossom" ? $"{CleanAssetDir}/bush_blossom_small.glb" : $"{CleanAssetDir}/bush_emerald_large.glb";
                Node3D bn = SpawnGlb(folRoot, b.id, glb, new Vector3(b.x, b.y, b.z), scale: Vector3.One * b.scale, foliageClass: "bush");
                SetSubtreeVisualLayer(bn, 4u);
                _bushNodes.Add(bn);
            }
            foreach (var tr in _spec.garden_trees)
            {
                string glb = tr.type == "blossom" ? $"{CleanAssetDir}/tree_blossom_fluffy.glb" : $"{CleanAssetDir}/tree_emerald_fluffy.glb";
                SpawnGlb(folRoot, tr.id, glb, new Vector3(tr.x, tr.y, tr.z), scale: Vector3.One * tr.scale, foliageClass: "tree");
            }

            // 6. Living Harbor & Iconic Maro Bell Vista Landmarks framing the Block (layered hillside city feel!)
            var vistaRoot = new Node3D { Name = "HarborAndVista" };
            worldRoot.AddChild(vistaRoot);
            SpawnGlb(vistaRoot, "HarborSailboat_W", $"{CleanAssetDir}/maro_sailboat_clean.glb", new Vector3(-9.5f, -0.38f, 33.5f), yawDeg: 78f);
            SpawnGlb(vistaRoot, "HarborSailboat_E", $"{CleanAssetDir}/maro_sailboat_clean.glb", new Vector3(14.5f, -0.38f, 36.0f), yawDeg: 102f);
            SpawnGlb(vistaRoot, "MonumentalBridge_E", $"{CleanAssetDir}/maro_bridge_three_arch.glb", new Vector3(34.0f, -2.55f, 43.0f), yawDeg: 5f, disableShadow: true);
            SpawnGlb(vistaRoot, "GreatBellSanctuary_N", $"{CleanAssetDir}/maro_bell_sanctuary_arch.glb", new Vector3(0.0f, 10.62f, -46.0f), yawDeg: 0f, disableShadow: true);
            // Layered Upper Sanctuary Terrace town houses + mid-slope cottages (authentic ref_10 climbing hillside city!)
            SpawnGlb(vistaRoot, "UpperTerraceHouse_W1", $"{SpikeAssetDir}/maro_v2_house_2f_a.glb", new Vector3(-13.5f, 10.62f, -42.5f), yawDeg: 8f, disableShadow: true);
            SpawnGlb(vistaRoot, "UpperTerraceHouse_W2", $"{SpikeAssetDir}/maro_v2_house_1f_b.glb", new Vector3(-23.5f, 10.62f, -40.5f), yawDeg: 18f, disableShadow: true);
            SpawnGlb(vistaRoot, "UpperTerraceHouse_E1", $"{SpikeAssetDir}/maro_v2_house_2f_c.glb", new Vector3(13.5f, 10.62f, -42.5f), yawDeg: -8f, disableShadow: true);
            SpawnGlb(vistaRoot, "UpperTerraceHouse_E2", $"{SpikeAssetDir}/maro_v2_house_1f_a.glb", new Vector3(23.5f, 10.62f, -40.5f), yawDeg: -18f, disableShadow: true);
            // Clustered emerald hillside woodland groves + understory shrubs (NO isolated lollipop trees on bare grass!)
            (string Id, string Glb, Vector3 Pos, float Scale)[] hillTrees =
            {
                ("HillTree_NW1", "tree_emerald_fluffy.glb", new Vector3(-31.0f, 10.60f, -36.5f), 1.35f),
                ("HillTree_NW2", "tree_emerald_fluffy.glb", new Vector3(-28.5f, 10.60f, -45.5f), 1.50f),
                ("HillTree_NE1", "tree_emerald_fluffy.glb", new Vector3(31.5f, 10.60f, -36.0f), 1.40f),
                ("HillTree_NE2", "tree_emerald_fluffy.glb", new Vector3(29.0f, 10.60f, -46.0f), 1.55f),
                ("HillTree_SlopeW", "tree_emerald_fluffy.glb", new Vector3(-20.0f, 6.20f, -26.5f), 1.25f),
                ("HillTree_SlopeE", "tree_emerald_fluffy.glb", new Vector3(20.5f, 6.20f, -26.5f), 1.25f),
                ("HillTree_FarW1", "tree_emerald_fluffy.glb", new Vector3(-33.5f, 5.20f, -6.5f), 1.40f),
                ("HillTree_FarW2", "tree_emerald_fluffy.glb", new Vector3(-37.0f, 5.60f, -14.5f), 1.55f),
                ("HillTree_FarE1", "tree_emerald_fluffy.glb", new Vector3(34.5f, 5.10f, -5.5f), 1.38f),
                ("HillTree_FarE2", "tree_emerald_fluffy.glb", new Vector3(38.0f, 5.60f, -14.0f), 1.55f),
                ("HillTree_RidgeW1", "tree_emerald_fluffy.glb", new Vector3(-42.0f, 8.80f, -52.0f), 1.85f),
                ("HillTree_RidgeE1", "tree_emerald_fluffy.glb", new Vector3(44.0f, 8.80f, -50.0f), 1.85f),
                // Lush framed Sanctuary Staircase terraced planters + hillside understory shrubs
                ("TerraceShrub_W1", "bush_emerald_large.glb", new Vector3(-7.4f, 7.68f, -23.5f), 1.25f),
                ("TerraceShrub_W2", "bush_blossom_small.glb", new Vector3(-6.0f, 7.68f, -25.2f), 1.05f),
                ("TerraceShrub_E1", "bush_emerald_large.glb", new Vector3(7.4f, 7.68f, -23.5f), 1.25f),
                ("TerraceShrub_E2", "bush_blossom_small.glb", new Vector3(6.0f, 7.68f, -25.2f), 1.05f),
                ("HillUnderstory_W1", "bush_emerald_large.glb", new Vector3(-31.5f, 5.20f, -5.5f), 1.30f),
                ("HillUnderstory_E1", "bush_emerald_large.glb", new Vector3(32.8f, 5.10f, -4.8f), 1.30f),
                ("HillUnderstory_NW", "bush_emerald_large.glb", new Vector3(-20.0f, 6.20f, -25.5f), 1.25f),
                ("HillUnderstory_NE", "bush_emerald_large.glb", new Vector3(20.5f, 6.20f, -25.5f), 1.25f),
            };
            foreach (var ht in hillTrees)
            {
                string fc = ht.Glb.StartsWith("bush_", StringComparison.Ordinal) ? "bush" : "tree";
                Node3D tn = SpawnGlb(vistaRoot, ht.Id, $"{CleanAssetDir}/{ht.Glb}", ht.Pos, scale: Vector3.One * ht.Scale, foliageClass: fc, disableShadow: true);
                SetSubtreeVisualLayer(tn, 4u);
            }
        }

        private static void SetSubtreeVisualLayer(Node root, uint layerMask)
        {
            foreach (VisualInstance3D vi in root.FindChildren("*", nameof(VisualInstance3D), true, false).OfType<VisualInstance3D>())
                vi.Layers = layerMask;
        }

        private void AddFountainSplashParticles(Node3D fountainNode, FountainSpec spec)
        {
            // Soft circular radial water droplet texture (ZERO white squares!)
            const int sz = 32;
            var dropImg = Image.CreateEmpty(sz, sz, false, Image.Format.Rgba8);
            for (int y = 0; y < sz; y++)
            {
                for (int x = 0; x < sz; x++)
                {
                    float dx = (x + 0.5f) / sz * 2f - 1f;
                    float dy = (y + 0.5f) / sz * 2f - 1f;
                    float r = MathF.Sqrt(dx * dx + dy * dy);
                    float a = Mathf.Clamp(1f - Mathf.SmoothStep(0.18f, 0.96f, r), 0f, 1f);
                    dropImg.SetPixel(x, y, new Color(0.92f, 0.98f, 1.0f, a * a * 0.85f));
                }
            }
            var dropTex = ImageTexture.CreateFromImage(dropImg);

            var quadMesh = new QuadMesh { Size = new Vector2(0.24f, 0.24f) };
            var pMat = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                AlbedoTexture = dropTex,
                AlbedoColor = new Color(0.90f, 0.97f, 1.0f, 0.85f),
                NoDepthTest = false,
            };
            quadMesh.Material = pMat;

            for (int i = 0; i < spec.spout_splash_points.Count; i++)
            {
                float[] pt = spec.spout_splash_points[i];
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
                    DrawPass1 = quadMesh,
                    Layers = 4u,
                };
                fountainNode.AddChild(gpu);
                _fountainParticles.Add(gpu);
            }
        }

        private void AddBoxBody(Node parent, string name, Vector3 size, Vector3 pos, uint layerBit, float pitchRad = 0f, float yawDeg = 0f)
        {
            var sb = new StaticBody3D { Name = name, CollisionLayer = layerBit, CollisionMask = 0, Position = pos };
            sb.Rotation = new Vector3(pitchRad, Mathf.DegToRad(yawDeg), 0f);
            var cs = new CollisionShape3D { Shape = new BoxShape3D { Size = size } };
            sb.AddChild(cs);
            parent.AddChild(sb);
        }

        private void BuildPhysicsColliders()
        {
            var colRoot = new Node3D { Name = "V2Colliders" };
            AddChild(colRoot);

            // 1. Flush Paved Zones (PavingPhysicsBit) — exact continuous flat top surfaces, ZERO seams!
            foreach (var pz in _spec.paving_zones)
            {
                float w = pz.x1 - pz.x0;
                float d = pz.z1 - pz.z0;
                AddBoxBody(colRoot, $"ColPav_{pz.id}", new Vector3(w, 0.50f, d), new Vector3(0.5f * (pz.x0 + pz.x1), pz.y - 0.25f, 0.5f * (pz.z0 + pz.z1)), PavingPhysicsBit);
            }
            // Timber Harbor Dock flush collider (y = 1.15m)
            AddBoxBody(colRoot, "ColPav_Dock", new Vector3(6.0f, 0.30f, 6.4f), new Vector3(-2.0f, 1.00f, 30.4f), PavingPhysicsBit);

            // 2. Smooth Continuous Ramp Colliders for all 3 Stairs (ZERO stair-tread snags!)
            foreach (var st in _spec.stairs)
            {
                float dz = st.z_top - st.z_bot;
                float dy = st.y_top - st.y_bot;
                float run = MathF.Abs(dz);
                float slopeLen = MathF.Sqrt(run * run + dy * dy) + 0.24f;
                // Plane normal tilted along Z
                float pitch = MathF.Atan2(dy, -dz);
                Vector3 mid = new Vector3(st.cx, 0.5f * (st.y_bot + st.y_top) - 0.14f, 0.5f * (st.z_bot + st.z_top));
                AddBoxBody(colRoot, $"ColStair_{st.id}", new Vector3(st.width, 0.28f, slopeLen), mid, PavingPhysicsBit, pitchRad: pitch);
            }

            // 3. Framed Soil Garden Beds (GardenSoilPhysicsBit — verified by Gate S1!)
            foreach (var bed in _spec.garden_beds)
            {
                float w = bed.x1 - bed.x0;
                float d = bed.z1 - bed.z0;
                float topY = bed.id.Contains("flank") ? bed.y : bed.y + 0.34f;
                AddBoxBody(colRoot, $"ColSoil_{bed.id}", new Vector3(w, 0.40f, d), new Vector3(0.5f * (bed.x0 + bed.x1), topY - 0.20f, 0.5f * (bed.z0 + bed.z1)), GardenSoilPhysicsBit);
            }

            // 4. Retaining walls, quay railing & building solid colliders (BuildingPhysicsBit)
            AddBoxBody(colRoot, "ColWall_RetW", new Vector3(20.3f, 2.5f, 0.9f), new Vector3(-14.05f, 3.65f, 5.8f), BuildingPhysicsBit);
            AddBoxBody(colRoot, "ColWall_RetE", new Vector3(17.2f, 2.5f, 0.9f), new Vector3(12.5f, 3.65f, 5.8f), BuildingPhysicsBit);
            AddBoxBody(colRoot, "ColRail_QuayW", new Vector3(25.0f, 1.2f, 0.4f), new Vector3(-16.7f, 3.0f, 24.1f), BuildingPhysicsBit);
            AddBoxBody(colRoot, "ColRail_QuayE", new Vector3(27.4f, 1.2f, 0.4f), new Vector3(13.9f, 3.0f, 24.1f), BuildingPhysicsBit);

            foreach (var lot in _spec.building_lots)
                AddBoxBody(colRoot, $"ColBldg_{lot.id}", new Vector3(lot.size[0] * 0.94f, lot.size[1] * 0.6f, lot.size[2] * 0.92f), new Vector3(lot.x, lot.y + lot.size[1] * 0.3f, lot.z), BuildingPhysicsBit, yawDeg: lot.yaw_deg);

            var f = _spec.hero_fountain;
            var fBody = new StaticBody3D { Name = "ColFountain", CollisionLayer = BuildingPhysicsBit, CollisionMask = 0, Position = new Vector3(f.x, f.y + 0.85f, f.z) };
            fBody.AddChild(new CollisionShape3D { Shape = new CylinderShape3D { Radius = 3.15f, Height = 1.70f } });
            colRoot.AddChild(fBody);

            foreach (var st in _spec.market_stalls)
                AddBoxBody(colRoot, $"ColStall_{st.id}", new Vector3(4.5f, 2.8f, 2.4f), new Vector3(st.x, st.y + 1.4f, st.z), BuildingPhysicsBit, yawDeg: st.yaw_deg);
        }

        private void SetupPlanarWaterReflection()
        {
            _waterReflVp = new SubViewport
            {
                Name = "V2WaterReflectionVp",
                Size = new Vector2I(512, 288),
                RenderTargetUpdateMode = _verifyMode ? SubViewport.UpdateMode.Once : SubViewport.UpdateMode.Always,
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Disabled,
            };
            AddChild(_waterReflVp);
            _waterReflCam = new Camera3D { Name = "V2WaterReflectionCam", Current = true, Near = 0.25f, Far = 500f, CullMask = 1u };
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

        private void SpawnPlayerD()
        {
            _playerBody = new CharacterBody3D
            {
                Name = "PlayerD",
                CollisionLayer = 0,
                CollisionMask = AllWalkableMask,
                Position = new Vector3(-16.0f, 2.45f, 20.0f),
                FloorMaxAngle = Mathf.DegToRad(50f),
                FloorSnapLength = 0.35f,
            };
            _playerBody.AddChild(new CollisionShape3D
            {
                Shape = new CapsuleShape3D { Radius = 0.30f, Height = 1.24f },
                Position = new Vector3(0f, 0.62f, 0f),
            });
            AddChild(_playerBody);

            _playerView = new EntityView(EntityKind.Player, PipelineCharVerify.MaroGirlKey);
            HideOverheadLabels(_playerView.Root);
            _playerBody.AddChild(_playerView.Root);
            _playerView.Root.Rotation = new Vector3(0f, Mathf.DegToRad(105f), 0f);
        }

        private static void HideOverheadLabels(Node root)
        {
            foreach (Label3D l in root.FindChildren("*", nameof(Label3D), true, false).OfType<Label3D>())
                l.Visible = false;
        }

        private void SpawnTownsfolk()
        {
            var npcRoot = new Node3D { Name = "Townsfolk" };
            AddChild(npcRoot);
            (Vector3 Pos, float Yaw)[] spots =
            {
                (new Vector3(-18.5f, 2.40f, 18.4f), 25f),
                (new Vector3(-10.0f, 2.40f, 18.6f), -35f),
                (new Vector3(11.0f, 2.40f, 18.5f), 150f),
                (new Vector3(-3.8f, 4.80f, -1.8f), 60f),
                (new Vector3(4.2f, 4.80f, -3.4f), -125f),
                (new Vector3(-8.2f, 4.80f, -8.5f), 40f),
            };
            for (int i = 0; i < spots.Length; i++)
            {
                var ev = new EntityView(EntityKind.Player, PipelineCharVerify.MaroGirlKey);
                HideOverheadLabels(ev.Root);
                SetSubtreeVisualLayer(ev.Root, 4u);
                ev.Root.Name = $"Townsfolk_{i}";
                ev.Root.Position = spots[i].Pos;
                ev.Root.Rotation = new Vector3(0f, Mathf.DegToRad(spots[i].Yaw), 0f);
                npcRoot.AddChild(ev.Root);
            }
        }

        // Reusable Auto Step-Up (<= 0.32m) mover — eliminates ALL curb/step snags!
        private void MovePlayerWithStepUp(Vector3 desiredHorizVel, float dt, bool allowJump)
        {
            if (_playerBody == null) return;
            Vector3 vel = _playerBody.Velocity;
            vel.X = desiredHorizVel.X;
            vel.Z = desiredHorizVel.Z;
            bool wasOnFloor = _playerBody.IsOnFloor();
            if (!wasOnFloor)
                vel.Y -= 20.0f * dt;
            else if (allowJump)
                vel.Y = 7.0f;

            Vector3 startPos = _playerBody.GlobalPosition;
            _playerBody.Velocity = vel;
            _playerBody.MoveAndSlide();

            // If grounded and blocked horizontally by a low curb/step <= MaxStepHeightM, cleanly step up!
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
                        {
                            _playerBody.GlobalPosition = forwardTf.Origin + kCol.GetTravel();
                        }
                    }
                }
            }
        }

        private void SetupInteractiveCameraAndHud()
        {
            _playCam = new Camera3D { Name = "PlayCam", Current = true, Fov = 54f, Near = 0.15f, Far = 500f };
            AddChild(_playCam);
            var canvas = new CanvasLayer();
            AddChild(canvas);
            var lbl = new Label
            {
                Text = "Town Pipeline v2 — 1-Block Proof Spike | WASD Move | Shift Sprint | Space Jump | Drag Orbit | 1-4 Teleports | Esc Quit",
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
                else if (mb.ButtonIndex == MouseButton.WheelUp && mb.Pressed) _camDist = Mathf.Clamp(_camDist - 0.8f, 2.5f, 24.0f);
                else if (mb.ButtonIndex == MouseButton.WheelDown && mb.Pressed) _camDist = Mathf.Clamp(_camDist + 0.8f, 2.5f, 24.0f);
            }
            else if (@event is InputEventMouseMotion mm && _dragging)
            {
                _camYaw -= mm.Relative.X * 0.0055f;
                _camPitch = Mathf.Clamp(_camPitch - mm.Relative.Y * 0.0045f, Mathf.DegToRad(-70f), Mathf.DegToRad(-4f));
            }
            else if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                if (key.Keycode == Key.Escape) { GetTree().Quit(0); return; }
                int idx = key.Keycode switch { Key.Key1 => 0, Key.Key2 => 1, Key.Key3 => 2, Key.Key4 => 3, _ => -1 };
                if (idx >= 0)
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

            float speed = Godot.Input.IsKeyPressed(Key.Shift) ? 9.0f : 5.2f;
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

        // =========================================================================
        // 6 AUTOMATED DETERMINISTIC PROOF GATES (M1, S1, V1, U1, P1, Q1)
        // =========================================================================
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
            _verifyCam = new Camera3D { Name = "V2VerifyCam", Current = true, Near = 0.15f, Far = 500f, Fov = 54f };
            _verifyVp.AddChild(_verifyCam);

            // Gate S1: Zero Bushes on Flagstone Paving
            VerifyGateS1SurfaceMask();
            // Gate U1: Road-First Lots & Scale Law (NO gingerbread, NO cliff-facing doors!)
            VerifyGateU1UrbanLotsAndScale();
            // Gate P1: 18-Waypoint Automated Free-Walk & Auto Step-Up Bot (ZERO snags!)
            await VerifyGateP1FreeWalkBotAsync();
            // Gate M1: Potted Plant & Bush Wind-Bound Motion Check (ZERO hurricane!)
            (Image pot0, Image pot1, Image pot2) = await VerifyGateM1WindBoundAsync();
            // Gate V1: Live Fountain Water Jets + Basin Ripples + GPUParticles3D Check
            Image fountainStrip = await VerifyGateV1LiveFountainAsync();
            SaveCombinedMotionProofStrip(fountainStrip, pot0, pot1, pot2);

            // Gate Q1: Render Visual Showcase Plates + REAL 12-Frame GPU Perf Benchmark (unobstructed hero compositions!)
            await SnapAndSaveAsync("V2_S01_PromenadeHero_1024.jpg", new Vector3(-22.2f, 4.7f, 22.8f), new Vector3(12.0f, 7.0f, 12.0f), 58f, new Vector3(-15.5f, 2.40f, 19.6f), 95f);
            await SnapAndSaveAsync("V2_S02_PlazaFountain_1024.jpg", new Vector3(-6.4f, 7.2f, 4.4f), new Vector3(0.4f, 7.4f, -14.0f), 56f, new Vector3(-2.5f, 4.80f, -0.5f), 145f);
            await SnapAndSaveAsync("V2_S03_Overview_1024.jpg", new Vector3(-26.0f, 23.0f, 45.0f), new Vector3(0.5f, 7.0f, -8.0f), 54f, new Vector3(0.0f, 4.80f, 0.5f), 180f);
            await SnapAndSaveAsync("V2_S04_FountainCloseUp_1024.jpg", new Vector3(-4.8f, 7.0f, -0.4f), new Vector3(0.0f, 6.2f, -5.2f), 46f, new Vector3(-2.8f, 4.80f, -2.5f), 135f);
            await SnapAndSaveAsync("V2_S05_DoorwayScale_1024.jpg", new Vector3(-11.4f, 4.1f, 19.2f), new Vector3(-14.6f, 4.9f, 10.6f), 50f, new Vector3(-14.6f, 2.40f, 15.6f), 180f);

            await VerifyGateQ1PerfAsync();

            int failed = _checks.Count(c => !c.Pass);
            GD.Print($"{Tag} VERDICT {(failed == 0 ? "PASS" : $"FAIL ({failed} issue(s))")}");
            GetTree().Quit(failed == 0 ? 0 : 1);
        }

        private void VerifyGateS1SurfaceMask()
        {
            var space = GetWorld3D().DirectSpaceState;
            int onPaving = 0, onSoil = 0;
            foreach (var b in _spec.garden_bushes)
            {
                var qPav = PhysicsRayQueryParameters3D.Create(new Vector3(b.x, b.y + 1.5f, b.z), new Vector3(b.x, b.y - 1.5f, b.z), PavingPhysicsBit);
                var qSoil = PhysicsRayQueryParameters3D.Create(new Vector3(b.x, b.y + 1.5f, b.z), new Vector3(b.x, b.y - 1.5f, b.z), GardenSoilPhysicsBit);
                var hPav = space.IntersectRay(qPav);
                var hSoil = space.IntersectRay(qSoil);
                if (hSoil != null && hSoil.Count > 0) onSoil++;
                // Fail if paving is at or above soil surface (bush sitting on tile!)
                if (hPav != null && hPav.Count > 0)
                {
                    float py = hPav["position"].AsVector3().Y;
                    float sy = (hSoil != null && hSoil.Count > 0) ? hSoil["position"].AsVector3().Y : -99f;
                    if (py >= sy - 0.05f)
                    {
                        onPaving++;
                        GD.PrintErr($"{Tag} GATE_S1 bush_on_paving {b.id} at ({b.x},{b.z}) pavY={py:F2} soilY={sy:F2}");
                    }
                }
            }
            bool ok = onPaving == 0 && onSoil == _spec.garden_bushes.Count;
            Report($"GATE_S1 SURFACE_MASK_CHECK bushes={_spec.garden_bushes.Count} on_soil={onSoil} on_paving={onPaving}", ok);
        }

        private void VerifyGateU1UrbanLotsAndScale()
        {
            var space = GetWorld3D().DirectSpaceState;
            int scaleOk = 0, apronOk = 0;
            foreach (var lot in _spec.building_lots)
            {
                float h = lot.size[1];
                bool sOk = lot.scale_class == "1F" ? (h >= 7.2f && h <= 8.8f) : (h >= 10.4f && h <= 12.8f);
                if (sOk) scaleOk++;
                else GD.PrintErr($"{Tag} GATE_U1 scale_fail {lot.id} class={lot.scale_class} h={h:F2}m");

                // 3x3 raycast grid covering 3.5m x 3.5m directly in front of the door (+Z local rotated by yaw)
                float rad = Mathf.DegToRad(lot.yaw_deg);
                Vector3 fwd = new Vector3(Mathf.Sin(rad), 0f, Mathf.Cos(rad));
                Vector3 right = new Vector3(Mathf.Cos(rad), 0f, -Mathf.Sin(rad));
                bool allFlatPaved = true;
                for (int fi = 0; fi < 3; fi++)
                {
                    float distF = lot.door_local_z + 0.6f + fi * 1.45f; // 0.6m .. 3.5m clear apron
                    for (int ri = -1; ri <= 1; ri++)
                    {
                        Vector3 p = new Vector3(lot.x, lot.y, lot.z) + fwd * distF + right * (ri * 1.55f);
                        var q = PhysicsRayQueryParameters3D.Create(p + Vector3.Up * 2.0f, p + Vector3.Down * 2.0f, PavingPhysicsBit);
                        var hit = space.IntersectRay(q);
                        if (hit == null || hit.Count == 0 || MathF.Abs(hit["position"].AsVector3().Y - lot.y) > 0.08f)
                        {
                            allFlatPaved = false;
                            GD.PrintErr($"{Tag} GATE_U1 missing_door_apron {lot.id} at ({p.X:F2},{p.Z:F2})");
                        }
                    }
                }
                if (allFlatPaved) apronOk++;
            }
            bool ok = scaleOk == _spec.building_lots.Count && apronOk == _spec.building_lots.Count;
            Report($"GATE_U1 URBAN_LOT_AND_SCALE_CHECK lots={_spec.building_lots.Count} scale_ok={scaleOk} door_apron_ok={apronOk}", ok);
        }

        private async Task VerifyGateP1FreeWalkBotAsync()
        {
            if (_playerBody == null) { Report("GATE_P1 player missing", false); return; }
            int reached = 0, snags = 0, falls = 0;
            var wps = _spec.patrol_waypoints;
            _playerBody.GlobalPosition = new Vector3(wps[0].x, wps[0].y + 0.05f, wps[0].z);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            for (int i = 1; i < wps.Count; i++)
            {
                Vector3 target = new Vector3(wps[i].x, wps[i].y, wps[i].z);
                bool hitWp = false;
                int stuckTicks = 0;
                for (int tick = 0; tick < 380; tick++)
                {
                    Vector3 cur = _playerBody.GlobalPosition;
                    Vector2 deltaXZ = new Vector2(target.X - cur.X, target.Z - cur.Z);
                    if (deltaXZ.Length() < 0.75f && MathF.Abs(cur.Y - target.Y) < 0.55f)
                    {
                        hitWp = true;
                        break;
                    }
                    Vector2 dir = deltaXZ.Normalized();
                    Vector3 prev = cur;
                    MovePlayerWithStepUp(new Vector3(dir.X * 6.5f, 0f, dir.Y * 6.5f), 1f / 60f, false);
                    await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                    if (_playerBody.GlobalPosition.Y < -1.0f) { falls++; break; }
                    if ((_playerBody.GlobalPosition - prev).Length() < 0.015f) stuckTicks++;
                    else stuckTicks = 0;
                    if (stuckTicks > 25) { snags++; GD.PrintErr($"{Tag} GATE_P1 snag heading to {wps[i].id} at {_playerBody.GlobalPosition}"); break; }
                }
                if (hitWp) reached++;
                else GD.PrintErr($"{Tag} GATE_P1 missed {wps[i].id} ended at {_playerBody.GlobalPosition}");
            }
            bool ok = reached == wps.Count - 1 && snags == 0 && falls == 0;
            Report($"GATE_P1 FREEWALK_STEPUP_BOT_CHECK segments={reached}/{wps.Count - 1} snags={snags} falls={falls}", ok);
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
            int w = Math.Min(a.GetWidth(), b.GetWidth());
            int h = Math.Min(a.GetHeight(), b.GetHeight());
            int changed = 0, total = 0;
            for (int y = 0; y < h; y += 2)
            {
                for (int x = 0; x < w; x += 2)
                {
                    Color ca = a.GetPixel(x, y);
                    Color cb = b.GetPixel(x, y);
                    float d = MathF.Abs(ca.R - cb.R) + MathF.Abs(ca.G - cb.G) + MathF.Abs(ca.B - cb.B);
                    if (d > thresh) changed++;
                    total++;
                }
            }
            return total > 0 ? (100f * changed / total) : 0f;
        }

        private async Task<(Image, Image, Image)> VerifyGateM1WindBoundAsync()
        {
            float potMax = (_materials["mat_v2_foliage_potted"] as ShaderMaterial)?.GetShaderParameter("max_disp_m").AsSingle() ?? 1f;
            float bushMax = (_materials["mat_v2_foliage_bush"] as ShaderMaterial)?.GetShaderParameter("max_disp_m").AsSingle() ?? 1f;
            // Frame Planter_Plaza_1 looking downward onto planter + static plaza flagstones (ZERO moving fountain/NPC in background!)
            Vector3 pPos = new Vector3(-5.6f, 6.28f, 2.75f);
            Vector3 pLook = new Vector3(-5.6f, 5.20f, 4.40f);
            Image f0 = await CaptureCameraImageAsync(pPos, pLook, 34f, manualTime: 0.0f);
            Image f1 = await CaptureCameraImageAsync(pPos, pLook, 34f, manualTime: 0.35f);
            Image f2 = await CaptureCameraImageAsync(pPos, pLook, 34f, manualTime: 0.70f);
            float d01 = ComputeChangedPixelPercent(f0, f1, 0.04f);
            float d12 = ComputeChangedPixelPercent(f1, f2, 0.04f);
            float deltaPct = MathF.Max(d01, d12);
            bool ok = potMax <= 0.005f && bushMax <= 0.020f && deltaPct <= 3.0f;
            Report($"GATE_M1 WIND_BOUND_CHECK potted_max={potMax:F3}m bush_max={bushMax:F3}m potted_delta={deltaPct:F2}% (<=3.0%)", ok);
            return (f0, f1, f2);
        }

        private async Task<Image> VerifyGateV1LiveFountainAsync()
        {
            Vector3 cPos = new Vector3(-4.2f, 7.2f, -1.0f);
            Vector3 cLook = new Vector3(0.0f, 6.45f, -5.2f);
            Image f0 = await CaptureCameraImageAsync(cPos, cLook, 42f, manualTime: 0.0f);
            Image f1 = await CaptureCameraImageAsync(cPos, cLook, 42f, manualTime: 0.30f);
            Image f2 = await CaptureCameraImageAsync(cPos, cLook, 42f, manualTime: 0.60f);
            float d01 = ComputeChangedPixelPercent(f0, f1, 0.03f);
            float d12 = ComputeChangedPixelPercent(f1, f2, 0.03f);
            int emitCount = _fountainParticles.Count(p => p.Emitting && p.Amount > 0);
            bool ok = emitCount == 4 && MathF.Max(d01, d12) >= 2.0f;
            Report($"GATE_V1 FOUNTAIN_LIVE_CHECK particles={emitCount}/4 jet_delta01={d01:F2}% jet_delta12={d12:F2}% (>=2.0%)", ok);

            // Build side-by-side 3-frame fountain motion proof strip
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
            outImg.SaveJpg(Path.Combine(RenderOutDir, "V2_S06_MotionProofStrip_1024.jpg"), 0.90f);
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
            // Canonical 12-frame ForceDraw+ForceSync GPU benchmark (identical method to MaroBellTown.RunGpuBenchmark12Async!)
            DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;
            if (_verifyVp == null || _verifyCam == null) { Report("GATE_Q1 verify viewport missing", false); return; }
            _verifyVp.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
            if (_waterReflVp != null) _waterReflVp.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
            Vector3 bPos = new Vector3(-25.5f, 4.9f, 23.8f);
            Vector3 bLook = new Vector3(12.0f, 7.6f, 12.0f);
            _verifyCam.Fov = 58f;
            _verifyCam.GlobalPosition = bPos;
            _verifyCam.LookAt(bLook, Vector3.Up);
            SyncWaterReflectionCamera(bPos, bLook, 58f);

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
            bool ok = med > 0.01f && med <= 7.5f && dc <= 350;
            Report($"GATE_Q1 PERF_CHECK gpu_med_ms={med:F2}ms (<=7.5ms) draw_calls={dc} (<=350) primitives={prim}", ok);
        }
    }
}
