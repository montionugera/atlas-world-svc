using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Phase 2C Maro Bell Clean Asset Zoo — Godot-Editor-editable .tscn scene controller.
    /// Binds the reusable .tres material library in res://assets/materials/maro_clean/,
    /// spawns Genshin meadow grass + clean colliders + 1.55m female_novice player,
    /// supports interactive exploration (WASD/Arrows, Shift sprint, Space jump, mouse orbit,
    /// keys 1..5 exhibit teleport), and runs ATLAS_VERIFY_ASSET_ZOO=1 automated QA + 12 renders.
    /// </summary>
    public sealed partial class MaroBellAssetZoo : Node3D
    {
        private const string Tag = "[MaroBellAssetZoo]";
        private const string MatDir = "res://assets/materials/maro_clean";
        private const string GlbDir = "res://assets/models/env/maro-clean";
        private const string GenshinGrassShaderRes = "res://assets/shaders/maro_v3_genshin_grass.gdshader";
        private const string RenderOutDir = "/tmp/maro-clean-zoo-renders";
        private const float PlayerTargetHeightM = 1.55f;

        private static readonly string[] All16CleanGlbs =
        {
            "astrolabe_fountain_clean.glb",
            "bush_blossom_small.glb",
            "bush_emerald_large.glb",
            "curb_border_straight.glb",
            "hydrangea_planter_clean.glb",
            "market_stall_clean.glb",
            "maro_bell_banner_clean.glb",
            "maro_townhouse_terracotta_roof.glb",
            "maro_townhouse_walkin_body.glb",
            "maro_townhouse_walkin_roof.glb",
            "plaza_bench_clean.glb",
            "street_lantern_clean.glb",
            "terrace_stairs_120cm.glb",
            "tree_blossom_fluffy.glb",
            "tree_emerald_fluffy.glb",
            "tree_planter_bed_clean.glb",
        };

        private static readonly string[] AllSlotMaterialNames =
        {
            "mat_cobble",
            "mat_ashlar",
            "mat_plaster",
            "mat_roof_slate",
            "mat_roof_terracotta",
            "mat_oak_timber",
            "mat_bark",
            "mat_maro_banner",
            "mat_brass",
            "mat_wrought_iron",
            "mat_window_glow",
            "mat_fabric_red",
            "mat_fabric_blue",
            "mat_fabric_cream",
            "mat_hydrangea_purple",
            "mat_hydrangea_pink",
            "mat_water_basin",
            "mat_water_jet",
            "mat_foliage_emerald",
            "mat_foliage_blossom",
            "mat_canopy_core_emerald",
            "mat_canopy_core_blossom",
            "mat_stone_plinth",
            "mat_roof_trim",
            "mat_lantern_glass",
            "mat_ember_flame",
            "mat_fabric_striped",
            "mat_produce_atlas",
            "mat_ivy",
            "mat_terrain_splat",
            "mat_river_water",
            "mat_plaza_flagstone",
            "mat_stone_coping",
            "mat_roof_civic_indigo",
            "mat_bronze_bell",
            "mat_fabric_striped_blue",
            "mat_fabric_sail",
            "mat_cliff_rock",
            "mat_waterfall_cascade",
            "mat_guild_runner_royal",
            "mat_roof_maro_blue",
        };

        private readonly Dictionary<string, Material> _materials = new(StringComparer.OrdinalIgnoreCase);
        private readonly List<ShaderMaterial> _timeShaderMats = new();
        private readonly List<ShaderMaterial> _grassActorMats = new();
        private readonly Dictionary<string, Image> _capturedFrames = new(StringComparer.Ordinal);
        private readonly SmartCameraOccluder _occluder = new();

        private Node3D? _townhouseRoof;
        private CharacterBody3D? _playerBody;
        private EntityView? _playerView;
        private Camera3D? _playCam;
        private Label? _hudLabel;
        private SubViewport? _verifyVp;
        private Camera3D? _verifyCam;

        private bool _verifyMode;
        private bool _interactiveReady;
        private bool _freezeSimTime;
        private float _simTime;
        private float _camYaw = 0f;
        private float _camPitch = Mathf.DegToRad(-18f);
        private float _camDist = 5.4f;
        private bool _dragging;
        private int _failures;

        private static readonly (string Name, Vector3 SpawnPos, float YawDeg)[] ExhibitTeleports =
        {
            ("Exhibit 1: Ground, Curb & Meadow", new Vector3(-20.0f, 0.05f, 4.4f), 0f),
            ("Exhibit 2: Fluffy Trees & Bushes", new Vector3(-9.8f, 0.05f, 4.0f), 180f),
            ("Exhibit 3: Astrolabe Fountain Plaza", new Vector3(0.0f, 0.05f, 4.2f), 180f),
            ("Exhibit 4: Walk-In Townhouse", new Vector3(12.0f, 0.05f, 3.8f), 180f),
            ("Exhibit 5: 1.20m Terrace, Market & Lantern", new Vector3(24.0f, 0.05f, 3.2f), 180f),
        };

        [DllImport("libc", EntryPoint = "_exit")]
        private static extern void PosixExit(int status);

        public override async void _Ready()
        {
            _verifyMode = OS.GetEnvironment("ATLAS_VERIFY_ASSET_ZOO") == "1";

            ConfigureShadowAndViewportQuality();
            LoadMaterialLibrary();
            BindMaterialsInSubtree(this);
            BuildZooCollidersAndOcclusion();
            SpawnGenshinGrassBorder();
            SpawnPlayerNovice();
            CollectAnimatedShaders(this);

            if (_verifyMode)
            {
                try
                {
                    await RunVerificationAsync();
                }
                catch (Exception ex)
                {
                    Report($"unhandled exception ({ex.GetType().Name}: {ex.Message})\n{ex.StackTrace}", false);
                }

                int code = _failures == 0 ? 0 : 1;
                GD.Print(_failures == 0 ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL ({_failures} issue(s))");
                Console.Out.Flush();
                Console.Error.Flush();
                if (!OS.HasFeature("windows"))
                {
                    PosixExit(code);
                    return;
                }
                GetTree().Quit(code);
                return;
            }

            SetupInteractiveCameraAndHud();
            _interactiveReady = true;
            GD.Print($"{Tag} Interactive mode ready. WASD walk, Shift run, Space jump, Mouse drag orbit, Scroll zoom, 1..5 exhibits, Esc quit.");
        }

        private void ConfigureShadowAndViewportQuality()
        {
            RenderingServer.DirectionalShadowAtlasSetSize(4096, true);
            RenderingServer.DirectionalSoftShadowFilterSetQuality(RenderingServer.ShadowQuality.SoftHigh);

            if (GetNodeOrNull<DirectionalLight3D>("Sun") is DirectionalLight3D sun)
            {
                sun.LightColor = new Color(1.0f, 0.92f, 0.77f);
                sun.LightEnergy = 1.44f;
                sun.ShadowEnabled = true;
                sun.DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel4Splits;
                sun.DirectionalShadowMaxDistance = 65.0f;
                sun.ShadowBias = 0.025f;
                sun.ShadowNormalBias = 1.2f;
                sun.ShadowBlur = 1.4f;
                sun.DirectionalShadowBlendSplits = true;
            }

            if (GetNodeOrNull<WorldEnvironment>("WorldEnvironment")?.Environment is Godot.Environment env)
            {
                env.SsilEnabled = false;
                env.SsaoEnabled = true;
            }

            if (GetViewport() is Viewport vp)
            {
                vp.Msaa3D = Viewport.Msaa.Msaa2X;
            }
        }

        private void LoadMaterialLibrary()
        {
            foreach (string slot in AllSlotMaterialNames)
            {
                string path = $"{MatDir}/{slot}.tres";
                if (ResourceLoader.Exists(path) && GD.Load<Material>(path) is Material mat)
                {
                    _materials[slot] = mat;
                }
                else if (_verifyMode)
                {
                    Report($"loaded material {path}", false);
                }
            }
        }

        private int BindMaterialsInSubtree(Node root)
        {
            int boundCount = 0;
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (mi.Mesh == null) continue;
                int surfCount = mi.Mesh.GetSurfaceCount();
                for (int s = 0; s < surfCount; s++)
                {
                    Material? existing = mi.GetSurfaceOverrideMaterial(s) ?? mi.Mesh.SurfaceGetMaterial(s);
                    string rawName = existing?.ResourceName ?? "";
                    string slotKey = NormalizeSlotName(rawName);
                    if (_materials.TryGetValue(slotKey, out Material? targetMat))
                    {
                        mi.SetSurfaceOverrideMaterial(s, targetMat);
                        boundCount++;
                    }
                }
            }
            return boundCount;
        }

        private static string NormalizeSlotName(string rawName)
        {
            if (string.IsNullOrEmpty(rawName)) return "";
            int dot = rawName.IndexOf('.');
            return dot > 0 ? rawName[..dot] : rawName;
        }

        private void BuildZooCollidersAndOcclusion()
        {
            // Exhibit 1 & 3 & 4 Planters & Benches
            foreach (Node3D node in FindChildren("*Planter*", "", true, false).OfType<Node3D>())
            {
                AddBoxCollider(node, "Col_Planter", new Vector3(1.48f, 0.90f, 0.88f), new Vector3(0f, 0.45f, 0f));
            }
            foreach (Node3D node in FindChildren("*PlazaBench*", "", true, false).OfType<Node3D>())
            {
                AddBoxCollider(node, "Col_Bench", new Vector3(1.80f, 0.84f, 0.56f), new Vector3(0f, 0.42f, 0f));
            }

            // Exhibit 2 Trees, Tree Beds & Bushes (trunk cylinder & low bush core only — LeafCards stay non-blocking)
            foreach (Node3D bed in FindChildren("TreeBed_*", "", true, false).OfType<Node3D>())
            {
                AddCylinderCollider(bed, "Col_TreeBed", radius: 1.32f, height: 0.24f, offset: new Vector3(0f, 0.12f, 0f));
            }
            foreach (Node3D tree in FindChildren("Tree*Fluffy", "", true, false).OfType<Node3D>())
            {
                AddCylinderCollider(tree, "Col_Trunk", radius: 0.34f, height: 2.4f, offset: new Vector3(0f, 1.2f, 0f));
                _occluder.RegisterPropRoot(tree, 1.8f, 1.0f);
            }
            foreach (Node3D bush in FindChildren("Bush*", "", true, false).OfType<Node3D>())
            {
                float rad = bush.Name.ToString().Contains("Large", StringComparison.OrdinalIgnoreCase) ? 0.72f : 0.48f;
                AddCylinderCollider(bush, "Col_Bush", radius: rad, height: 0.62f, offset: new Vector3(0f, 0.31f, 0f));
            }

            // Exhibit 3 Astrolabe Fountain
            if (GetNodeOrNull<Node3D>("Exhibits/Exhibit3_Fountain/AstrolabeFountain") is Node3D fountain)
            {
                AddCylinderCollider(fountain, "Col_FountainBasin", radius: 2.68f, height: 1.05f, offset: new Vector3(0f, 0.525f, 0f));
                _occluder.RegisterPropRoot(fountain, 2.2f, 1.0f);
            }

            // Exhibit 4 Walk-In Townhouse Body (explicit perimeter walls + open 1.7m front doorway + y=0.06m interior floor) + Roof Cutaway
            if (GetNodeOrNull<Node3D>("Exhibits/Exhibit4_Townhouse/TownhouseBody") is Node3D houseBody)
            {
                // Interior raised flagstone floor (top at local y=0.06m, bounds x=[-4.2..4.2], z=[-3.35..3.35])
                AddBoxCollider(houseBody, "Col_HouseFloor", new Vector3(8.40f, 0.12f, 6.70f), new Vector3(0f, 0.00f, 0f));
                // Front wall left & right of open central arched doorway (door opening |x| <= 0.88m)
                AddBoxCollider(houseBody, "Col_FrontWallW", new Vector3(3.45f, 3.85f, 0.35f), new Vector3(-2.62f, 1.925f, 3.38f));
                AddBoxCollider(houseBody, "Col_FrontWallE", new Vector3(3.45f, 3.85f, 0.35f), new Vector3(2.62f, 1.925f, 3.38f));
                // Back, West, East perimeter walls
                AddBoxCollider(houseBody, "Col_BackWall", new Vector3(8.70f, 3.85f, 0.35f), new Vector3(0f, 1.925f, -3.35f));
                AddBoxCollider(houseBody, "Col_SideWallW", new Vector3(0.35f, 3.85f, 6.90f), new Vector3(-4.25f, 1.925f, 0f));
                AddBoxCollider(houseBody, "Col_SideWallE", new Vector3(0.35f, 3.85f, 6.90f), new Vector3(4.25f, 1.925f, 0f));
                // Gentle 6cm doorway threshold ramp so CharacterBody3D glides cleanly onto the y=0.06m interior cobble floor
                AddRampCollider(houseBody, "Col_DoorThresholdRamp", new Vector3(1.66f, 0.12f, 0.60f),
                    new Vector3(0f, -0.03f, 3.55f), pitchRad: Mathf.Atan2(0.06f, 0.50f));
            }
            if (GetNodeOrNull<Node3D>("Exhibits/Exhibit4_Townhouse/TownhouseRoof") is Node3D houseRoof)
            {
                _townhouseRoof = houseRoof;
                // Footprint matches TownhouseBody at (12, 0, -2.2): X [7.6..16.4], Z [-5.6..+1.2], ceilingDeckY=3.85m
                _occluder.RegisterRoofOrCeilingCanopy(houseRoof, new Rect2(7.6f, -5.6f, 8.8f, 6.8f), 3.85f);
            }

            // Banners
            foreach (Node3D banner in FindChildren("Banner_*", "", true, false).OfType<Node3D>())
            {
                AddCylinderCollider(banner, "Col_BannerPole", radius: 0.16f, height: 3.6f, offset: new Vector3(0f, 1.8f, 0f));
                _occluder.RegisterPropRoot(banner, 0.7f, 1.0f);
            }

            // Exhibit 5 Terrace Stairs (clean smooth ramp + deck + cheek walls), Market Stall, Street Lantern
            if (GetNodeOrNull<Node3D>("Exhibits/Exhibit5_Terrace/TerraceStairs") is Node3D stairs)
            {
                // Upper deck top at Y=1.20m (z = -2.26 .. +0.36, x = -3.18 .. +3.18) — ends cleanly behind ramp top!
                AddBoxCollider(stairs, "Col_TerraceDeck", new Vector3(6.36f, 1.20f, 2.62f), new Vector3(0f, 0.60f, -0.95f));
                // Left and right solid masonry wings beside the stair flight (z = +0.36 .. +2.35)
                AddBoxCollider(stairs, "Col_TerraceWingW", new Vector3(1.78f, 1.20f, 2.00f), new Vector3(-2.32f, 0.60f, 1.36f));
                AddBoxCollider(stairs, "Col_TerraceWingE", new Vector3(1.78f, 1.20f, 2.00f), new Vector3(2.32f, 0.60f, 1.36f));
                // Smooth walkable ramp spanning z=+2.38 (y=0.0) up to z=+0.34 (y=1.20): run=2.04m, rise=1.20m -> angle=30.5 deg
                float rampPitch = Mathf.Atan2(1.20f, 2.04f);
                float rampLen = Mathf.Sqrt(2.04f * 2.04f + 1.20f * 1.20f);
                AddRampCollider(stairs, "Col_StairWalkRamp", new Vector3(2.80f, 0.24f, rampLen),
                    new Vector3(0f, 0.60f - 0.12f * Mathf.Cos(rampPitch), 1.36f - 0.12f * Mathf.Sin(rampPitch)), rampPitch);
                // Side & back terrace parapet rails (y=1.20..1.86)
                AddBoxCollider(stairs, "Col_ParapetN", new Vector3(6.44f, 0.70f, 0.24f), new Vector3(0f, 1.55f, -2.26f));
                AddBoxCollider(stairs, "Col_ParapetW", new Vector3(0.24f, 0.70f, 4.66f), new Vector3(-3.14f, 1.55f, 0f));
                AddBoxCollider(stairs, "Col_ParapetE", new Vector3(0.24f, 0.70f, 4.66f), new Vector3(3.14f, 1.55f, 0f));
            }
            if (GetNodeOrNull<Node3D>("ValleyBackdrop") is Node3D backdrop)
            {
                foreach (GeometryInstance3D gi in backdrop.FindChildren("*", nameof(GeometryInstance3D), true, false).OfType<GeometryInstance3D>())
                    gi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }

            if (GetNodeOrNull<Node3D>("Exhibits/Exhibit5_Terrace") is Node3D exhibit5)
            {
                foreach (Node3D stall in exhibit5.FindChildren("MarketStall*", "", false, false).OfType<Node3D>())
                {
                    AddBoxCollider(stall, "Col_MarketStall", new Vector3(4.14f, 2.20f, 2.04f), new Vector3(-0.03f, 1.10f, 0.03f));
                    _occluder.RegisterPropRoot(stall, 1.8f, 1.0f);
                    if (stall.Name == "MarketStall_E")
                    {
                        foreach (MeshInstance3D mi in stall.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                            mi.SetInstanceShaderParameter("instance_stripe_tint", new Color(0.17f, 0.35f, 0.66f, 1.0f));
                    }
                }
                foreach (Node3D lantern in exhibit5.FindChildren("StreetLantern*", "", false, false).OfType<Node3D>())
                {
                    if (lantern is Light3D) continue;
                    AddCylinderCollider(lantern, "Col_Lantern", radius: 0.24f, height: 3.1f, offset: new Vector3(0f, 1.55f, 0f));
                }
            }
        }

        private static void AddBoxCollider(Node3D parent, string name, Vector3 size, Vector3 localPos)
        {
            var sb = new StaticBody3D { Name = name, Position = localPos };
            sb.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
            parent.AddChild(sb);
        }

        private static void AddRampCollider(Node3D parent, string name, Vector3 size, Vector3 localPos, float pitchRad)
        {
            var sb = new StaticBody3D
            {
                Name = name,
                Position = localPos,
                Rotation = new Vector3(pitchRad, 0f, 0f),
            };
            sb.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
            parent.AddChild(sb);
        }

        private static void AddCylinderCollider(Node3D parent, string name, float radius, float height, Vector3 offset)
        {
            var sb = new StaticBody3D { Name = name, Position = offset };
            sb.AddChild(new CollisionShape3D { Shape = new CylinderShape3D { Radius = radius, Height = height } });
            parent.AddChild(sb);
        }

        private void SpawnGenshinGrassBorder()
        {
            if (!ResourceLoader.Exists(GenshinGrassShaderRes))
                return;
            var grassShader = GD.Load<Shader>(GenshinGrassShaderRes);
            if (grassShader == null)
                return;

            var rng = new Random(20261126);
            float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);

            var grassXfs = new List<Transform3D>(4600);
            var flowerXfs = new List<Transform3D>(600);

            bool ClearOfStructures(float x, float z)
            {
                // Keep inner promenade clear (curb stones span z=-6.15..-5.85 and z=+6.85..+7.15, with alcoves at z=+7.42)
                if (x >= -27.95f && x <= 31.95f && z >= -5.90f && z <= 6.90f)
                    return false;
                if (((x >= -16.15f && x <= -7.85f) || (x >= 7.85f && x <= 16.15f)) && z >= 7.30f && z <= 7.54f)
                    return false;
                // Keep clear behind Townhouse (12, -2.2) & Terrace (24, -2.5) back walls
                if (x >= 7.0f && x <= 17.0f && z >= -6.6f && z <= -5.5f)
                    return false;
                if (x >= 20.5f && x <= 27.5f && z >= -6.6f && z <= -5.0f)
                    return false;
                return true;
            }

            // Dense grass hugging Exhibit 1..5 south curb (z=+7.04..+14.0) & north curb (z=-6.04..-14.5)
            for (int i = 0; i < 18000 && grassXfs.Count < 4800; i++)
            {
                float gx;
                float gz;
                int band = i % 10;
                if (band < 4)
                {
                    // Tight foreground border hugging South curb & breaking straight curb seam
                    gx = band < 2 ? R(-27.8f, -11.5f) : R(-11.5f, 32.5f);
                    float sEdge = ((gx >= -16.0f && gx <= -8.0f) || (gx >= 8.0f && gx <= 16.0f)) ? 7.50f : 7.04f;
                    gz = (i % 5 == 0) ? R(sEdge, sEdge + 0.40f) : R(sEdge + 0.06f, 13.8f);
                }
                else if (band < 8)
                {
                    // North meadow behind curbs
                    gx = R(-28.5f, 33.0f);
                    gz = (i % 5 == 0) ? R(-6.45f, -6.04f) : R(-14.5f, -6.10f);
                }
                else
                {
                    // Side meadow wings
                    gx = (i % 2 == 0) ? R(-36.5f, -28.05f) : R(32.05f, 40.5f);
                    gz = R(-12.0f, 13.0f);
                }

                if (!ClearOfStructures(gx, gz)) continue;
                float dCurb = 99f;
                if (gx >= -28.0f && gx <= 32.0f)
                {
                    float sCurbZ = ((gx >= -16.0f && gx <= -8.0f) || (gx >= 8.0f && gx <= 16.0f)) ? 7.42f : 7.0f;
                    float dS = gz >= sCurbZ ? (gz - sCurbZ) : 99f;
                    float dN = gz <= -6.0f ? (-6.0f - gz) : 99f;
                    dCurb = MathF.Min(dS, dN);
                }
                float yaw = R(0f, MathF.Tau);
                float sc = dCurb <= 0.60f
                    ? Mathf.Lerp(R(0.42f, 0.56f), R(0.54f, 0.68f), dCurb / 0.60f)
                    : R(0.86f, 1.24f);
                var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, yaw, 0f)).ScaledLocal(Vector3.One * sc), new Vector3(gx, 0f, gz));
                grassXfs.Add(xf);

                if (i % 8 == 0 && flowerXfs.Count < 580)
                {
                    float fx = gx + R(-0.22f, 0.22f);
                    float fz = gz + R(-0.22f, 0.22f);
                    if (ClearOfStructures(fx, fz))
                    {
                        float fCurb = 99f;
                        if (fx >= -28.0f && fx <= 32.0f)
                        {
                            float fsCurbZ = ((fx >= -16.0f && fx <= -8.0f) || (fx >= 8.0f && fx <= 16.0f)) ? 7.42f : 7.0f;
                            float fdS = fz >= fsCurbZ ? (fz - fsCurbZ) : 99f;
                            float fdN = fz <= -6.0f ? (-6.0f - fz) : 99f;
                            fCurb = MathF.Min(fdS, fdN);
                        }
                        float fsc = fCurb <= 0.60f ? R(0.48f, 0.70f) : R(0.92f, 1.26f);
                        flowerXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * fsc), new Vector3(fx, 0f, fz)));
                    }
                }
            }

            // Organic curb-creeping grass/moss clumps softening the 60m stone border (skipping doorway/stair openings)
            for (int k = 0; k < 720; k++)
            {
                float gx = R(-27.2f, 31.2f);
                if (gx > 7.6f && gx < 16.6f) continue;
                if (gx > 19.2f && gx < 28.8f) continue;
                if (gx > -21.8f && gx < -18.2f) continue;
                float clump = 0.5f + 0.5f * MathF.Sin(gx * 0.45f) * MathF.Cos(gx * 0.23f);
                if (clump <= 0.35f) continue;

                bool southSide = (k % 2 == 0);
                float gz;
                if (southSide)
                {
                    bool inAlcove = (gx >= -16.0f && gx <= -8.0f) || (gx >= 8.0f && gx <= 16.0f);
                    gz = inAlcove
                        ? ((k % 4 == 0) ? R(6.75f, 7.26f) : R(7.52f, 7.65f))
                        : ((k % 4 == 0) ? R(6.35f, 6.86f) : R(7.14f, 7.65f));
                }
                else
                {
                    gz = (k % 4 == 1) ? R(-5.86f, -5.35f) : R(-6.65f, -6.14f);
                }

                float sc = Mathf.Lerp(0.44f, 0.94f, (clump - 0.35f) / 0.65f) * R(0.86f, 1.08f);
                grassXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * sc), new Vector3(gx, 0f, gz)));
                if (k % 5 == 0)
                    flowerXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * (sc * 1.04f)), new Vector3(gx + R(-0.14f, 0.14f), 0f, gz + R(-0.08f, 0.08f))));
            }

            // Subtle stone-to-flagstone moss/grass tufts hugging tree planter beds & townhouse side plinths
            foreach (float bedX in new[] { -12.2f, -7.5f })
            {
                for (int k = 0; k < 28; k++)
                {
                    float ang = (MathF.Tau * k / 28f) + R(-0.12f, 0.12f);
                    float rad = R(1.34f, 1.52f);
                    float gx = bedX + MathF.Cos(ang) * rad;
                    float gz = -2.0f + MathF.Sin(ang) * rad;
                    float sc = R(0.42f, 0.66f);
                    grassXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * sc), new Vector3(gx, 0f, gz)));
                }
            }
            for (int k = 0; k < 36; k++)
            {
                float gx = (k % 2 == 0) ? R(7.45f, 7.72f) : R(16.28f, 16.55f);
                float gz = R(-5.4f, 1.0f);
                float sc = R(0.42f, 0.65f);
                grassXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * sc), new Vector3(gx, 0f, gz)));
            }

            var grassRoot = new Node3D { Name = "GenshinGrassMeadow" };
            AddChild(grassRoot);
            SpawnGrassMultiMesh(grassRoot, grassShader, grassXfs, isFlower: false);
            SpawnGrassMultiMesh(grassRoot, grassShader, flowerXfs, isFlower: true);
        }

        private static void SpawnGrassMultiMesh(Node3D parent, Shader grassShader, List<Transform3D> xfs, bool isFlower)
        {
            if (xfs.Count == 0) return;
            ArrayMesh mesh = BuildSlenderGrassTuftMesh(isFlower);
            var mat = new ShaderMaterial { Shader = grassShader };
            mat.SetShaderParameter("is_flower", isFlower);
            mat.SetShaderParameter("actor_pos", new Vector3(0f, 0f, 4.2f));
            mat.SetShaderParameter("fade_start", 42.0f);
            mat.SetShaderParameter("fade_end", 78.0f);
            // Synced to warm golden-olive Genshin meadow palette (ZERO neon green)
            mat.SetShaderParameter("grass_deep_olive", new Color(0.25f, 0.41f, 0.16f));
            mat.SetShaderParameter("grass_mid_olive", new Color(0.44f, 0.57f, 0.22f));
            mat.SetShaderParameter("grass_sunlit_olive", new Color(0.59f, 0.68f, 0.26f));
            mat.SetShaderParameter("grass_tip_gold", new Color(0.62f, 0.69f, 0.27f));
            mat.SetShaderParameter("grass_crest_glow", new Color(0.66f, 0.72f, 0.29f));
            mat.SetShaderParameter("shadow_teal", new Color(0.44f, 0.58f, 0.80f));
            mesh.SurfaceSetMaterial(0, mat);

            Color[] pal = isFlower
                ? new[]
                {
                    new Color(0.99f, 0.96f, 0.84f),
                    new Color(1.00f, 0.88f, 0.34f),
                    new Color(0.95f, 0.72f, 0.88f),
                    new Color(0.80f, 0.72f, 0.98f),
                }
                : new[]
                {
                    new Color(0.94f, 0.98f, 0.86f),
                    new Color(0.84f, 0.94f, 0.80f),
                    new Color(1.00f, 0.98f, 0.82f),
                    new Color(0.76f, 0.88f, 0.76f),
                };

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
                mm.SetInstanceColor(i, pal[i % pal.Length]);
            }
            parent.AddChild(new MultiMeshInstance3D
            {
                Name = isFlower ? $"MM_Wildflowers_{xfs.Count}" : $"MM_GenshinGrass_{xfs.Count}",
                Multimesh = mm,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });
        }

        private static ArrayMesh BuildSlenderGrassTuftMesh(bool isFlower)
        {
            var st = new SurfaceTool();
            st.Begin(Mesh.PrimitiveType.Triangles);
            var rng = new Random(isFlower ? 9901 : 4407);
            int bladeCount = isFlower ? 3 : 5;
            for (int b = 0; b < bladeCount; b++)
            {
                float ang = b * (MathF.Tau / bladeCount) + (float)(rng.NextDouble() - 0.5) * 0.65f;
                float rOff = isFlower ? 0.05f + (float)rng.NextDouble() * 0.12f : 0.04f + (float)rng.NextDouble() * 0.22f;
                float bx = MathF.Cos(ang) * rOff;
                float bz = MathF.Sin(ang) * rOff;
                float rx = -MathF.Sin(ang), rz = MathF.Cos(ang);
                float fx = MathF.Cos(ang), fz = MathF.Sin(ang);

                float h = isFlower ? 0.24f + (float)rng.NextDouble() * 0.10f : 0.18f + (float)rng.NextDouble() * 0.16f;
                float w0 = isFlower ? 0.030f : 0.044f;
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

        private void SpawnPlayerNovice()
        {
            var body = new CharacterBody3D
            {
                Name = "Player_FemaleNovice",
                FloorMaxAngle = Mathf.DegToRad(52f),
                FloorSnapLength = 0.35f,
                Position = new Vector3(0f, 0.02f, 4.2f),
            };
            body.AddChild(new CollisionShape3D
            {
                Shape = new CapsuleShape3D { Radius = 0.26f, Height = 1.48f },
                Position = new Vector3(0f, 0.74f, 0f),
            });
            AddChild(body);

            var view = new EntityView(EntityKind.Player, PipelineCharVerify.MaroGirlKey);
            view.Root.Name = "FemaleNoviceModel";
            body.AddChild(view.Root);

            float nh = MeasureSkeletonHeight(view.Root);
            if (nh > 0.1f)
                view.Root.Scale = Vector3.One * (PlayerTargetHeightM / nh);
            CharacterCustomization.SetHairColor(view.Root, CharacterCustomization.MaroChestnut);
            view.Root.Rotation = new Vector3(0f, Mathf.Pi, 0f); // Face -Z toward Astrolabe Fountain
            view.Animation.Update(true, Vector3.Zero);

            foreach (Label3D lbl in view.Root.FindChildren("*", "Label3D", true, false).OfType<Label3D>())
                lbl.Visible = false;
            if (view.Root.FindChild("OverheadHpBg", true, false) is Node3D hpBg) hpBg.Visible = false;
            if (view.Root.FindChild("OverheadHpFill", true, false) is Node3D hpFill) hpFill.Visible = false;

            _playerBody = body;
            _playerView = view;
        }

        private static float MeasureSkeletonHeight(Node root)
        {
            Aabb? box = null;
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                bool underSkel = false;
                for (Node? p = mi.GetParent(); p != null && p != root.GetParent(); p = p.GetParent())
                    if (p is Skeleton3D) { underSkel = true; break; }
                if (!underSkel) continue;
                Aabb a = mi.GlobalTransform * mi.GetAabb();
                box = box is Aabb b ? b.Merge(a) : a;
            }
            return box?.Size.Y ?? 0f;
        }

        private void CollectAnimatedShaders(Node root)
        {
            var seen = new HashSet<ulong>();
            void Inspect(Material? m)
            {
                if (m is not ShaderMaterial sm || sm.Shader == null) return;
                if (!seen.Add(sm.GetInstanceId())) return;
                string code = sm.Shader.Code ?? "";
                if (code.Contains("time_offset", StringComparison.Ordinal))
                    _timeShaderMats.Add(sm);
                if (code.Contains("actor_pos", StringComparison.Ordinal))
                    _grassActorMats.Add(sm);
            }

            foreach (Node n in root.FindChildren("*", nameof(GeometryInstance3D), true, false))
            {
                if (n is GeometryInstance3D gi) Inspect(gi.MaterialOverride);
                if (n is MeshInstance3D mi && mi.Mesh != null)
                {
                    for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                    {
                        Inspect(mi.GetSurfaceOverrideMaterial(s));
                        Inspect(mi.Mesh.SurfaceGetMaterial(s));
                    }
                }
                if (n is MultiMeshInstance3D mmi && mmi.Multimesh?.Mesh != null)
                {
                    for (int s = 0; s < mmi.Multimesh.Mesh.GetSurfaceCount(); s++)
                        Inspect(mmi.Multimesh.Mesh.SurfaceGetMaterial(s));
                }
            }
        }

        private void SetupInteractiveCameraAndHud()
        {
            var cam = new Camera3D
            {
                Name = "ZooPlayCam",
                Current = true,
                Near = 0.16f,
                Far = 600f,
                Fov = 54f,
            };
            AddChild(cam);
            _playCam = cam;

            var hud = new CanvasLayer { Name = "ZooHud" };
            AddChild(hud);
            var panel = new PanelContainer { Position = new Vector2(14, 14) };
            panel.AddThemeStyleboxOverride("panel", new StyleBoxFlat
            {
                BgColor = new Color(0.06f, 0.09f, 0.14f, 0.72f),
                CornerRadiusTopLeft = 8,
                CornerRadiusTopRight = 8,
                CornerRadiusBottomLeft = 8,
                CornerRadiusBottomRight = 8,
                ContentMarginLeft = 12,
                ContentMarginRight = 12,
                ContentMarginTop = 8,
                ContentMarginBottom = 8,
            });
            _hudLabel = new Label
            {
                Text = "Maro Bell Clean Asset Zoo\nWASD/Arrows: Walk | Shift: Sprint | Space: Jump | Mouse Drag: Orbit | Scroll: Zoom | 1..5: Exhibits | Esc: Quit",
            };
            _hudLabel.AddThemeFontSizeOverride("font_size", 14);
            _hudLabel.AddThemeColorOverride("font_color", new Color(0.95f, 0.97f, 1.0f));
            panel.AddChild(_hudLabel);
            hud.AddChild(panel);
        }

        public override void _Input(InputEvent @event)
        {
            if (!_interactiveReady || _playerBody == null) return;

            if (@event is InputEventMouseButton mb)
            {
                if (mb.ButtonIndex == MouseButton.Left || mb.ButtonIndex == MouseButton.Right)
                    _dragging = mb.Pressed;
                else if (mb.ButtonIndex == MouseButton.WheelUp && mb.Pressed)
                    _camDist = Mathf.Clamp(_camDist - 0.65f, 2.2f, 18.0f);
                else if (mb.ButtonIndex == MouseButton.WheelDown && mb.Pressed)
                    _camDist = Mathf.Clamp(_camDist + 0.65f, 2.2f, 18.0f);
            }
            else if (@event is InputEventMouseMotion mm && _dragging)
            {
                _camYaw -= mm.Relative.X * 0.0055f;
                _camPitch = Mathf.Clamp(_camPitch - mm.Relative.Y * 0.0045f, Mathf.DegToRad(-70f), Mathf.DegToRad(-4f));
            }
            else if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                if (key.Keycode == Key.Escape)
                {
                    GetTree().Quit(0);
                    return;
                }
                int exIdx = key.Keycode switch
                {
                    Key.Key1 => 0,
                    Key.Key2 => 1,
                    Key.Key3 => 2,
                    Key.Key4 => 3,
                    Key.Key5 => 4,
                    _ => -1,
                };
                if (exIdx >= 0)
                {
                    var tp = ExhibitTeleports[exIdx];
                    _playerBody.GlobalPosition = tp.SpawnPos;
                    _playerBody.Velocity = Vector3.Zero;
                    if (_playerView != null)
                        _playerView.Root.Rotation = new Vector3(0f, Mathf.DegToRad(tp.YawDeg), 0f);
                }
            }
        }

        public override void _PhysicsProcess(double delta)
        {
            float dt = (float)delta;
            if (!_freezeSimTime)
            {
                _simTime += dt;
                foreach (var sm in _timeShaderMats)
                    sm.SetShaderParameter("time_offset", _simTime);
            }
            if (_playerBody != null)
            {
                Vector3 p = _playerBody.GlobalPosition;
                foreach (var sm in _grassActorMats)
                    sm.SetShaderParameter("actor_pos", p);
            }

            if (!_interactiveReady || _playerBody == null || _playCam == null || _playerView == null)
                return;

            Vector2 moveIn = Vector2.Zero;
            if (Godot.Input.IsKeyPressed(Key.W) || Godot.Input.IsKeyPressed(Key.Up)) moveIn.Y -= 1f;
            if (Godot.Input.IsKeyPressed(Key.S) || Godot.Input.IsKeyPressed(Key.Down)) moveIn.Y += 1f;
            if (Godot.Input.IsKeyPressed(Key.A) || Godot.Input.IsKeyPressed(Key.Left)) moveIn.X -= 1f;
            if (Godot.Input.IsKeyPressed(Key.D) || Godot.Input.IsKeyPressed(Key.Right)) moveIn.X += 1f;

            Vector3 forward = new Vector3(-Mathf.Sin(_camYaw), 0f, -Mathf.Cos(_camYaw)).Normalized();
            Vector3 right = new Vector3(Mathf.Cos(_camYaw), 0f, -Mathf.Sin(_camYaw)).Normalized();
            Vector3 dir = right * moveIn.X - forward * moveIn.Y;
            if (dir.LengthSquared() > 0.001f) dir = dir.Normalized();

            float speed = Godot.Input.IsKeyPressed(Key.Shift) ? 8.2f : 4.6f;
            Vector3 vel = _playerBody.Velocity;
            vel.X = Mathf.Lerp(vel.X, dir.X * speed, Mathf.Clamp(dt * 12f, 0f, 1f));
            vel.Z = Mathf.Lerp(vel.Z, dir.Z * speed, Mathf.Clamp(dt * 12f, 0f, 1f));

            if (!_playerBody.IsOnFloor())
                vel.Y -= 20.0f * dt;
            else if (Godot.Input.IsKeyPressed(Key.Space))
                vel.Y = 6.8f;

            _playerBody.Velocity = vel;
            _playerBody.MoveAndSlide();

            if (_playerBody.GlobalPosition.Y < -3.0f)
            {
                _playerBody.GlobalPosition = new Vector3(0f, 0.25f, 4.2f);
                _playerBody.Velocity = Vector3.Zero;
            }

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
            Vector3 desiredCam = focus + new Vector3(
                Mathf.Sin(_camYaw) * cosP,
                -Mathf.Sin(_camPitch),
                Mathf.Cos(_camYaw) * cosP
            ) * _camDist;
            if (desiredCam.Y < 0.45f) desiredCam.Y = 0.45f;

            _playCam.GlobalPosition = _playCam.GlobalPosition.Lerp(desiredCam, Mathf.Clamp(dt * 14f, 0f, 1f));
            _playCam.LookAt(focus, Vector3.Up);
            _occluder.Update(dt, _playCam.GlobalPosition, focus);

            if (_hudLabel != null)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                string exName = GetNearestExhibitLabel(pos.X);
                string cutInfo = _occluder.CurrentlyFadedPropCount > 0 ? " | Roof Cutaway: OPEN" : "";
                _hudLabel.Text = $"{exName} | {Engine.GetFramesPerSecond():F0} FPS | Pos ({pos.X:F1}, {pos.Y:F2}, {pos.Z:F1}){cutInfo}\n"
                    + "WASD/Arrows: Walk | Shift: Sprint | Space: Jump | Drag Mouse: Orbit | Scroll: Zoom | 1..5: Exhibits | Esc: Quit";
            }
        }

        private static string GetNearestExhibitLabel(float x)
        {
            if (x < -15f) return ExhibitTeleports[0].Name;
            if (x < -5f) return ExhibitTeleports[1].Name;
            if (x < 6f) return ExhibitTeleports[2].Name;
            if (x < 18f) return ExhibitTeleports[3].Name;
            return ExhibitTeleports[4].Name;
        }

        // =========================================================================
        // AUTOMATED VERIFICATION + 12 CLOSE-UP PNG CAPTURES (ATLAS_VERIFY_ASSET_ZOO=1)
        // =========================================================================
        private async Task RunVerificationAsync()
        {
            for (int i = 0; i < 3; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            VerifyAll16GlbsMaterialBindings();
            VerifyGroundingCheck();
            VerifyFoliageClearance();

            _verifyVp = new SubViewport
            {
                Name = "ZooVerifyViewport",
                Size = new Vector2I(1280, 720),
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Msaa2X,
                RenderTargetUpdateMode = SubViewport.UpdateMode.Always,
            };
            AddChild(_verifyVp);

            _verifyCam = new Camera3D
            {
                Name = "ZooVerifyCam",
                Current = true,
                Near = 0.16f,
                Far = 600f,
                Fov = 50f,
            };
            _verifyVp.AddChild(_verifyCam);

            Directory.CreateDirectory(RenderOutDir);
            _capturedFrames.Clear();

            // Shots Z01..Z07 + blind re-check Z02b/Z06b before moving player into Walk-In & Stairs
            await SnapShotAsync("Z01_Ground_Curb_Grass.png", new Vector3(-17.4f, 1.45f, 9.2f), new Vector3(-20.2f, 0.40f, 5.8f), 52f,
                playerPos: new Vector3(-20.0f, 0.02f, 5.8f), playerYawDeg: 0f);
            await SnapShotAsync("Z02_Tree_Emerald.png", new Vector3(-7.6f, 3.35f, 8.2f), new Vector3(-12.0f, 5.15f, -2.0f), 58f);
            await SnapShotAsync("Z02b_Trees_Angle2.png", new Vector3(-1.2f, 4.10f, -13.8f), new Vector3(-9.9f, 4.75f, -2.0f), 60f);
            await SnapShotAsync("Z03_Tree_Blossom_Bushes.png", new Vector3(-3.6f, 2.85f, 7.6f), new Vector3(-7.6f, 4.65f, -1.8f), 58f);
            await SnapShotAsync("Z04_Fountain_Water.png", new Vector3(1.95f, 2.85f, 7.35f), new Vector3(0.0f, 2.38f, 0.0f), 56f);
            await SnapShotAsync("Z05_Fountain_Astrolabe.png", new Vector3(-1.35f, 2.20f, 7.25f), new Vector3(0.0f, 2.38f, 0.0f), 56f,
                playerPos: new Vector3(0.0f, 0.02f, 3.6f), playerYawDeg: 180f);
            await SnapShotAsync("Z06_Townhouse_Facade.png", new Vector3(12.2f, 3.05f, 11.4f), new Vector3(12.0f, 4.25f, -1.8f), 56f);
            await SnapShotAsync("Z06b_Townhouse_3Quarter.png", new Vector3(15.0f, 4.10f, 11.2f), new Vector3(10.1f, 4.40f, -2.0f), 56f);
            await SnapShotAsync("Z07_Townhouse_Door_Detail.png", new Vector3(12.3f, 1.45f, 3.6f), new Vector3(12.0f, 1.50f, 0.8f), 48f);

            // WALKIN_CHECK + Z08_Townhouse_WalkIn (captures roof cutaway open from overhead interior view!)
            await VerifyWalkInCheckAsync();
            Vector3 z08CamPos = new(10.25f, 3.55f, 0.35f);
            if (_playerBody != null)
            {
                Vector3 z08Focus = _playerBody.GlobalPosition + new Vector3(0f, 1.25f, 0f);
                for (int k = 0; k < 6; k++)
                    _occluder.Update(0.5f, z08CamPos, z08Focus);
            }
            await SnapShotAsync("Z08_Townhouse_WalkIn.png", z08CamPos, new Vector3(12.15f, 0.92f, -2.05f), 56f);
            ResetRoofCanopyOpaque();

            // STAIRS_CHECK + Z09_Terrace_Stairs (player standing atop 1.20m terrace, camera completely clear of MarketStall!)
            await VerifyStairsCheckAsync();
            await SnapShotAsync("Z09_Terrace_Stairs.png", new Vector3(25.2f, 2.05f, 2.1f), new Vector3(24.0f, 1.15f, -2.0f), 54f);

            // Remaining Z10..Z12 + Neutral Inspection Plate
            await SnapShotAsync("Z10_Market_Stall_Lantern.png", new Vector3(22.0f, 2.15f, 10.5f), new Vector3(23.9f, 1.45f, 2.2f), 58f);
            await SnapShotAsync("Z11_Banner_Hydrangea.png", new Vector3(9.2f, 1.75f, 5.8f), new Vector3(8.4f, 1.75f, 2.2f), 54f);
            await SnapShotAsync("Z12_Promenade_Overview.png", new Vector3(-15.5f, 5.2f, 15.8f), new Vector3(6.5f, 2.4f, -2.5f), 54f,
                playerPos: new Vector3(0.0f, 0.02f, 4.2f), playerYawDeg: 180f);

            Node3D? valleyBackdrop = GetNodeOrNull<Node3D>("ValleyBackdrop");
            try
            {
                if (valleyBackdrop != null) valleyBackdrop.Visible = false;
                await SnapShotAsync("Z12_Neutral_Inspection_Plate.png", new Vector3(2.0f, 10.6f, 25.5f), new Vector3(2.0f, 2.2f, -1.0f), 56f,
                    playerPos: new Vector3(0.0f, 0.02f, 4.2f), playerYawDeg: 180f);
            }
            finally
            {
                if (valleyBackdrop != null) valleyBackdrop.Visible = true;
            }

            await CaptureZ04bMotionStripAsync();

            SaveCompositePlate2x2("zoo_plate_a_1024.jpg",
                "Z02_Tree_Emerald.png", "Z03_Tree_Blossom_Bushes.png",
                "Z04_Fountain_Water.png", "Z05_Fountain_Astrolabe.png");
            SaveCompositePlate2x2("zoo_plate_b_1024.jpg",
                "Z06_Townhouse_Facade.png", "Z07_Townhouse_Door_Detail.png",
                "Z08_Townhouse_WalkIn.png", "Z10_Market_Stall_Lantern.png");
            SaveCompositePlate2x2("zoo_plate_c_1024.jpg",
                "Z01_Ground_Curb_Grass.png", "Z09_Terrace_Stairs.png",
                "Z11_Banner_Hydrangea.png", "Z12_Promenade_Overview.png");
            SaveCompositePlate2x2("zoo_blind_recheck_1024.jpg",
                "Z02b_Trees_Angle2.png", "Z06b_Townhouse_3Quarter.png",
                "Z12_Promenade_Overview.png", "Z04_Fountain_Water.png");

            await RunGpuBenchmark12Async();
        }

        private void VerifyAll16GlbsMaterialBindings()
        {
            int glbOk = 0;
            int missingSlots = 0;
            foreach (string glb in All16CleanGlbs)
            {
                string path = $"{GlbDir}/{glb}";
                if (!ResourceLoader.Exists(path) || GD.Load<PackedScene>(path)?.Instantiate() is not Node3D inst)
                {
                    Report($"load clean GLB {glb}", false);
                    continue;
                }
                bool allMatched = true;
                foreach (MeshInstance3D mi in inst.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh == null) continue;
                    for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                    {
                        string slot = NormalizeSlotName(mi.Mesh.SurfaceGetMaterial(s)?.ResourceName ?? "");
                        if (!_materials.ContainsKey(slot))
                        {
                            GD.PrintErr($"{Tag} Missing material .tres for slot '{slot}' in {glb}");
                            missingSlots++;
                            allMatched = false;
                        }
                    }
                }
                inst.Free();
                if (allMatched) glbOk++;
            }
            Report($"all 16 GLBs material slots bound (glbs={glbOk}/16, missingSlots={missingSlots})", glbOk == 16 && missingSlots == 0);
        }

        private void VerifyFoliageClearance()
        {
            float minTreeLeafY = float.MaxValue;
            float maxTrunkRad = 0f;
            int checkedTrees = 0;
            foreach (string treeName in new[] { "TreeEmeraldFluffy", "TreeBlossomFluffy" })
            {
                Node3D? tree = GetNodeOrNull<Node3D>($"Exhibits/Exhibit2_Flora/{treeName}");
                if (tree == null)
                {
                    Report($"VerifyFoliageClearance missing {treeName}", false);
                    continue;
                }
                checkedTrees++;
                if (tree.FindChild("LeafCards", true, false) is MeshInstance3D leafMi && leafMi.Mesh != null)
                {
                    Aabb wb = leafMi.GlobalTransform * leafMi.GetAabb();
                    if (wb.Position.Y < minTreeLeafY) minTreeLeafY = wb.Position.Y;
                    if (wb.Position.Y < 5.00f)
                        GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {treeName}.LeafCards min_y={wb.Position.Y:F3}m < 5.00m");
                }
                else
                {
                    Report($"VerifyFoliageClearance missing LeafCards on {treeName}", false);
                }

                if (tree.FindChild("Col_Trunk", true, false) is StaticBody3D trunkCol
                    && trunkCol.GetChildren().OfType<CollisionShape3D>().FirstOrDefault()?.Shape is CylinderShape3D cyl)
                {
                    if (cyl.Radius > maxTrunkRad) maxTrunkRad = cyl.Radius;
                    if (cyl.Radius > 0.95f)
                        GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {treeName}.Col_Trunk radius={cyl.Radius:F3}m > 0.95m");
                }
                else
                {
                    Report($"VerifyFoliageClearance missing Col_Trunk cylinder on {treeName}", false);
                }
            }

            float maxBushY = 0f;
            float maxBushColH = 0f;
            int checkedBushes = 0;
            foreach (Node3D bush in FindChildren("Bush*", "", true, false).OfType<Node3D>())
            {
                checkedBushes++;
                foreach (MeshInstance3D mi in bush.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh == null) continue;
                    Aabb wb = mi.GlobalTransform * mi.GetAabb();
                    if (wb.End.Y > maxBushY) maxBushY = wb.End.Y;
                    if (wb.End.Y > 0.65f)
                        GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {bush.Name}.{mi.Name} max_y={wb.End.Y:F3}m > 0.65m");
                }
                if (bush.FindChild("Col_Bush", true, false) is StaticBody3D bushCol
                    && bushCol.GetChildren().OfType<CollisionShape3D>().FirstOrDefault()?.Shape is CylinderShape3D bcyl)
                {
                    if (bcyl.Height > maxBushColH) maxBushColH = bcyl.Height;
                }
            }

            bool pass = checkedTrees == 2
                && checkedBushes > 0
                && minTreeLeafY >= 5.00f
                && maxTrunkRad > 0f && maxTrunkRad <= 0.95f
                && maxBushY <= 0.65f
                && maxBushColH <= 0.65f;
            GD.Print($"{Tag} VerifyFoliageClearance trees={checkedTrees} leaf_min_y={minTreeLeafY:F3}m trunk_r={maxTrunkRad:F2}m bushes={checkedBushes} bush_max_y={maxBushY:F3}m col_bush_h={maxBushColH:F2}m {(pass ? "PASS" : "FAIL")}");
            Report($"VerifyFoliageClearance PASS (leaf_min_y={minTreeLeafY:F2}m >= 5.0m, trunk_r={maxTrunkRad:F2}m <= 0.95m, bush_max_y={maxBushY:F2}m <= 0.65m)", pass);
        }

        private void VerifyGroundingCheck()
        {
            var checks = new List<(string Name, Node3D Node, float ExpectedY)>();
            void AddGroup(Node? container, float expectedY)
            {
                if (container == null) return;
                foreach (Node child in container.GetChildren())
                {
                    if (child is Node3D n && child is not Light3D && child is not GpuParticles3D)
                    {
                        // TownhouseRoof sits natively on TownhouseBody at y=3.75..8.35 local from root (0)
                        float exp = n.Name == "Banner_Terrace" ? 1.20f : expectedY;
                        checks.Add((n.Name.ToString(), n, exp));
                    }
                }
            }

            AddGroup(GetNodeOrNull("Ground/CurbsNorth"), 0f);
            AddGroup(GetNodeOrNull("Ground/CurbsSouth"), 0f);
            AddGroup(GetNodeOrNull("Exhibits/Exhibit1_Ground"), 0f);
            AddGroup(GetNodeOrNull("Exhibits/Exhibit2_Flora"), 0f);
            AddGroup(GetNodeOrNull("Exhibits/Exhibit3_Fountain"), 0f);
            AddGroup(GetNodeOrNull("Exhibits/Exhibit4_Townhouse"), 0f);
            AddGroup(GetNodeOrNull("Exhibits/Exhibit5_Terrace"), 0f);

            int floating = 0;
            float worstGap = 0f;
            foreach (var (name, node, expectedY) in checks)
            {
                float rootGap = MathF.Abs(node.GlobalPosition.Y - expectedY);
                float minWorldY = float.MaxValue;
                foreach (MeshInstance3D mi in node.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh == null) continue;
                    Aabb wb = mi.GlobalTransform * mi.GetAabb();
                    if (wb.Position.Y < minWorldY) minWorldY = wb.Position.Y;
                }
                // Roof rests atop walls at y=3.75; everything else rests cleanly at expectedY (with optional skirt <= 0)
                float baseGap = name == "TownhouseRoof" ? rootGap : MathF.Max(rootGap, minWorldY - expectedY);
                if (baseGap > worstGap) worstGap = baseGap;
                if (baseGap > 0.08f)
                {
                    floating++;
                    GD.PrintErr($"{Tag} GROUNDING floating {name}: rootY={node.GlobalPosition.Y:F3} minMeshY={minWorldY:F3} expected={expectedY:F2} gap={baseGap:F3}");
                }
            }

            bool pass = floating == 0 && checks.Count >= 40;
            GD.Print($"{Tag} GROUNDING_CHECK total={checks.Count} floating={floating} max_gap={worstGap:F3}m {(pass ? "PASS" : "FAIL")}");
            Report($"GROUNDING_CHECK total={checks.Count} floating={floating}", pass);
        }

        private async Task VerifyWalkInCheckAsync()
        {
            if (_playerBody == null || _playerView == null || _townhouseRoof == null)
            {
                Report("WALKIN_CHECK prerequisites missing", false);
                return;
            }

            // 1. Exterior camera keeps roof solid opaque
            Vector3 extFocus = new(12.0f, 1.25f, 3.0f);
            Vector3 extCam = new(12.0f, 2.2f, 6.8f);
            for (int k = 0; k < 6; k++)
                _occluder.Update(0.5f, extCam, extFocus);
            float extAlpha = GetSubtreeMaxTransparency(_townhouseRoof);

            // 2. Drive CharacterBody3D physically from outside front door (12, 0.04, 2.6) -> inside (12, 0.10, -1.8)
            _playerBody.GlobalPosition = new Vector3(12.0f, 0.04f, 2.6f);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            for (int step = 0; step < 240; step++)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                if (pos.Z <= -1.80f) break;
                _playerBody.Velocity = new Vector3(0f, _playerBody.IsOnFloor() ? 0f : -12f, -4.6f);
                _playerBody.MoveAndSlide();
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            }

            Vector3 finalPos = _playerBody.GlobalPosition;
            _playerView.Root.Rotation = new Vector3(0f, Mathf.Pi, 0f);
            _playerView.UpdateAnimation(Vector3.Zero);
            bool insideWalkable = finalPos.Z <= -1.65f && finalPos.Y >= 0.02f && finalPos.Y <= 0.20f;

            // 3. Interior camera triggers SmartCameraOccluder roof cutaway
            Vector3 inCam = new(12.0f, 3.85f, 1.6f);
            for (int k = 0; k < 8; k++)
                _occluder.Update(0.5f, inCam, finalPos + new Vector3(0f, 1.25f, 0f));
            float inCut = GetSubtreeMaxTransparency(_townhouseRoof);
            bool cutawayOk = extAlpha <= 0.05f && inCut >= 0.75f;

            bool pass = insideWalkable && cutawayOk;
            GD.Print($"{Tag} WALKIN_CHECK pos=({finalPos.X:F2},{finalPos.Y:F2},{finalPos.Z:F2}) walkable={insideWalkable} extAlpha={extAlpha:F2} inCut={inCut:F2} {(pass ? "PASS" : "FAIL")}");
            Report($"WALKIN_CHECK interior walkable & roof cutaway (cut={inCut:F2})", pass);
        }

        private async Task VerifyStairsCheckAsync()
        {
            if (_playerBody == null || _playerView == null)
            {
                Report("STAIRS_CHECK player missing", false);
                return;
            }

            _playerBody.GlobalPosition = new Vector3(24.0f, 0.04f, 1.6f);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            for (int step = 0; step < 150; step++)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                if (pos.Z <= -3.00f && pos.Y >= 1.15f) break;
                _playerBody.Velocity = new Vector3(0f, _playerBody.IsOnFloor() ? 0f : -12f, -4.4f);
                _playerBody.MoveAndSlide();
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            }

            Vector3 topPos = _playerBody.GlobalPosition;
            _playerView.Root.Rotation = new Vector3(0f, 0f, 0f);
            _playerView.UpdateAnimation(Vector3.Zero);
            bool pass = topPos.Y >= 1.15f && topPos.Y <= 1.32f && topPos.Z <= -2.2f;
            GD.Print($"{Tag} STAIRS_CHECK top_pos=({topPos.X:F2},{topPos.Y:F2},{topPos.Z:F2}) y={topPos.Y:F2}m {(pass ? "PASS" : "FAIL")}");
            Report($"STAIRS_CHECK climbed 1.20m terrace (y={topPos.Y:F2}m >= 1.15m)", pass);
        }

        private void ResetRoofCanopyOpaque()
        {
            _occluder.Enabled = false;
            _occluder.Update(1.0f, new Vector3(0, 10, 20), new Vector3(0, 1, 0));
            _occluder.Enabled = true;
            if (_townhouseRoof != null)
            {
                foreach (GeometryInstance3D gi in _townhouseRoof.FindChildren("*", nameof(GeometryInstance3D), true, false).OfType<GeometryInstance3D>())
                {
                    gi.Visible = true;
                    gi.Transparency = 0f;
                }
            }
        }

        private static float GetSubtreeMaxTransparency(Node3D root)
        {
            float maxT = 0f;
            foreach (GeometryInstance3D gi in root.FindChildren("*", nameof(GeometryInstance3D), true, false).OfType<GeometryInstance3D>())
            {
                float t = !gi.Visible ? 1.0f : gi.Transparency;
                if (t > maxT) maxT = t;
            }
            return maxT;
        }

        private async Task SnapShotAsync(string fileName, Vector3 camPos, Vector3 lookAt, float fov,
            Vector3? playerPos = null, float? playerYawDeg = null)
        {
            if (_verifyVp == null || _verifyCam == null) return;
            if (playerPos.HasValue && _playerBody != null)
            {
                _playerBody.GlobalPosition = playerPos.Value;
                _playerBody.Velocity = Vector3.Zero;
            }
            if (playerYawDeg.HasValue && _playerView != null)
            {
                _playerView.Root.Rotation = new Vector3(0f, Mathf.DegToRad(playerYawDeg.Value), 0f);
                _playerView.UpdateAnimation(Vector3.Zero);
            }

            _verifyCam.Fov = fov;
            _verifyCam.Position = camPos;
            _verifyCam.LookAt(lookAt, Vector3.Up);

            for (int i = 0; i < 4; i++)
                await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);

            Image img = _verifyVp.GetTexture().GetImage();
            string outPath = Path.Combine(RenderOutDir, fileName);
            Error err = img.GetWidth() > 0 ? img.SavePng(outPath) : Error.Failed;
            if (err == Error.Ok)
            {
                _capturedFrames[fileName] = img;
            }
            Report($"rendered {fileName} ({img.GetWidth()}x{img.GetHeight()})", err == Error.Ok);
        }

        private async Task CaptureZ04bMotionStripAsync()
        {
            if (_verifyVp == null || _verifyCam == null) return;
            if (!_materials.TryGetValue("mat_water_basin", out Material? matObj) || matObj is not ShaderMaterial waterMat)
            {
                Report("ValidateTimeDeltaStrip mat_water_basin missing", false);
                return;
            }

            if (_playerBody != null)
            {
                _playerBody.GlobalPosition = new Vector3(-20.0f, 0.02f, 5.8f);
                _playerBody.Velocity = Vector3.Zero;
            }
            _verifyCam.Fov = 44f;
            _verifyCam.Position = new Vector3(1.95f, 3.15f, 6.55f);
            _verifyCam.LookAt(new Vector3(0.0f, 1.08f, 0.0f), Vector3.Up);

            float[] steps = { 0.0f, 0.35f, 0.70f };
            string[] stepLabels = { "t=0.00s", "+0.35s", "+0.70s" };
            var stripImgs = new Image[steps.Length];
            var stripMats = new ShaderMaterial[steps.Length];

            _freezeSimTime = true;
            try
            {
                for (int idx = 0; idx < steps.Length; idx++)
                {
                    float t = steps[idx];
                    _simTime = t;
                    foreach (ShaderMaterial sm in _timeShaderMats)
                    {
                        sm.SetShaderParameter("time_offset", t);
                        if (ShaderHasParam(sm, "use_manual_time"))
                        {
                            sm.SetShaderParameter("use_manual_time", true);
                            sm.SetShaderParameter("manual_time", t);
                        }
                    }

                    for (int p = 0; p < 28; p++)
                        await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                    for (int f = 0; f < 4; f++)
                        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);

                    stripImgs[idx] = _verifyVp.GetTexture().GetImage();
                    var snap = (ShaderMaterial)waterMat.Duplicate();
                    snap.SetShaderParameter("time_offset", t);
                    stripMats[idx] = snap;
                }
            }
            finally
            {
                _freezeSimTime = false;
                foreach (ShaderMaterial sm in _timeShaderMats)
                {
                    if (ShaderHasParam(sm, "use_manual_time"))
                        sm.SetShaderParameter("use_manual_time", false);
                }
            }

            var stripRes = EnvRenderPreGate.ValidateTimeDeltaStrip(stripMats, "time_offset", stripImgs);
            if (!stripRes.Passed)
            {
                foreach (string errMsg in stripRes.Errors)
                    GD.PrintErr($"{Tag} ValidateTimeDeltaStrip error: {errMsg}");
            }
            GD.Print($"{Tag} ValidateTimeDeltaStrip ParameterVaried={stripRes.ParameterVaried} PixelsVaried={stripRes.PixelsVaried} {(stripRes.Passed ? "PASS" : "FAIL")}");
            Report("ValidateTimeDeltaStrip PASS", stripRes.Passed);

            int fw = stripImgs[0].GetWidth();
            int fh = stripImgs[0].GetHeight();
            Image fullStrip = Image.CreateEmpty(fw * 3, fh, false, Image.Format.Rgb8);
            for (int i = 0; i < 3; i++)
            {
                Image src = (Image)stripImgs[i].Duplicate();
                if (src.GetFormat() != Image.Format.Rgb8)
                    src.Convert(Image.Format.Rgb8);
                StampCornerLabel(src, stepLabels[i], scale: 4);
                fullStrip.BlitRect(src, new Rect2I(0, 0, fw, fh), new Vector2I(i * fw, 0));
            }
            Error fullErr = fullStrip.SavePng(Path.Combine(RenderOutDir, "Z04b_MotionStrip.png"));
            Report($"rendered Z04b_MotionStrip.png ({fullStrip.GetWidth()}x{fullStrip.GetHeight()})", fullErr == Error.Ok);

            const int tileW = 340;
            const int tileH = 255;
            Image strip1024 = Image.CreateEmpty(tileW * 3, tileH, false, Image.Format.Rgb8);
            for (int i = 0; i < 3; i++)
            {
                Image tile = stripImgs[i].GetRegion(new Rect2I(160, 0, 960, 720));
                if (tile.GetFormat() != Image.Format.Rgb8)
                    tile.Convert(Image.Format.Rgb8);
                tile.Resize(tileW, tileH, Image.Interpolation.Lanczos);
                StampCornerLabel(tile, stepLabels[i], scale: 2);
                strip1024.BlitRect(tile, new Rect2I(0, 0, tileW, tileH), new Vector2I(i * tileW, 0));
            }
            Error jpgErr = strip1024.SaveJpg(Path.Combine(RenderOutDir, "Z04b_MotionStrip_1024.jpg"), 0.92f);
            Report($"rendered Z04b_MotionStrip_1024.jpg ({strip1024.GetWidth()}x{strip1024.GetHeight()})", jpgErr == Error.Ok);
        }

        private void SaveCompositePlate2x2(string outFileName, string topLeft, string topRight, string botLeft, string botRight)
        {
            const int cellW = 512;
            const int cellH = 288;
            Image plate = Image.CreateEmpty(cellW * 2, cellH * 2, false, Image.Format.Rgb8);
            (string Key, int Ox, int Oy)[] cells =
            {
                (topLeft, 0, 0),
                (topRight, cellW, 0),
                (botLeft, 0, cellH),
                (botRight, cellW, cellH),
            };
            foreach (var (key, ox, oy) in cells)
            {
                if (!_capturedFrames.TryGetValue(key, out Image? src))
                {
                    Report($"composite {outFileName} missing {key}", false);
                    return;
                }
                Image tile = (Image)src.Duplicate();
                if (tile.GetFormat() != Image.Format.Rgb8)
                    tile.Convert(Image.Format.Rgb8);
                tile.Resize(cellW, cellH, Image.Interpolation.Lanczos);
                StampCornerLabel(tile, GetPanelLabel(key), scale: 2);
                plate.BlitRect(tile, new Rect2I(0, 0, cellW, cellH), new Vector2I(ox, oy));
            }
            Error err = plate.SaveJpg(Path.Combine(RenderOutDir, outFileName), 0.92f);
            Report($"rendered {outFileName} ({plate.GetWidth()}x{plate.GetHeight()})", err == Error.Ok);
        }

        private static bool ShaderHasParam(ShaderMaterial sm, string paramName)
        {
            string code = sm.Shader?.Code ?? "";
            return code.Contains(paramName, StringComparison.Ordinal);
        }

        private static string GetPanelLabel(string fileName)
        {
            int under = fileName.IndexOf('_');
            if (under > 0) return fileName[..under];
            return Path.GetFileNameWithoutExtension(fileName);
        }

        private static void StampCornerLabel(Image img, string text, int scale)
        {
            if (string.IsNullOrEmpty(text)) return;
            int w = img.GetWidth();
            int h = img.GetHeight();
            int padX = 4;
            int padY = 3;
            int textW = (text.Length * 6 - 1) * scale;
            int textH = 7 * scale;
            int boxX = 6;
            int boxY = 6;
            int boxW = textW + padX * 2;
            int boxH = textH + padY * 2;

            Color bg = new(0.05f, 0.08f, 0.13f, 1.0f);
            Color fg = new(0.97f, 0.98f, 1.00f, 1.0f);
            for (int y = boxY; y < Math.Min(h, boxY + boxH); y++)
            {
                for (int x = boxX; x < Math.Min(w, boxX + boxW); x++)
                {
                    Color cur = img.GetPixel(x, y);
                    img.SetPixel(x, y, cur.Lerp(bg, 0.78f));
                }
            }

            int cursorX = boxX + padX;
            int cursorY = boxY + padY;
            foreach (char ch in text)
            {
                string[] rows = GetGlyph5x7(ch);
                for (int r = 0; r < 7; r++)
                {
                    for (int c = 0; c < 5; c++)
                    {
                        if (rows[r][c] != '#') continue;
                        for (int sy = 0; sy < scale; sy++)
                        {
                            int py = cursorY + r * scale + sy;
                            if (py < 0 || py >= h) continue;
                            for (int sx = 0; sx < scale; sx++)
                            {
                                int px = cursorX + c * scale + sx;
                                if (px >= 0 && px < w)
                                    img.SetPixel(px, py, fg);
                            }
                        }
                    }
                }
                cursorX += 6 * scale;
            }
        }

        private static string[] GetGlyph5x7(char ch) => ch switch
        {
            '0' => new[] { ".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###." },
            '1' => new[] { "..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###." },
            '2' => new[] { ".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####" },
            '3' => new[] { "####.", "....#", "....#", ".###.", "....#", "....#", "####." },
            '4' => new[] { "#...#", "#...#", "#...#", "#####", "....#", "....#", "....#" },
            '5' => new[] { "#####", "#....", "####.", "....#", "....#", "#...#", ".###." },
            '6' => new[] { ".###.", "#....", "####.", "#...#", "#...#", "#...#", ".###." },
            '7' => new[] { "#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..." },
            '8' => new[] { ".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###." },
            '9' => new[] { ".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.." },
            'Z' => new[] { "#####", "....#", "...#.", "..#..", ".#...", "#....", "#####" },
            'b' => new[] { "#....", "#....", "####.", "#...#", "#...#", "#...#", "####." },
            's' => new[] { ".....", ".....", ".####", "#....", ".###.", "....#", "####." },
            't' => new[] { ".#...", ".#...", "#####", ".#...", ".#...", ".#...", "..##." },
            '.' => new[] { ".....", ".....", ".....", ".....", ".....", ".##..", ".##.." },
            '+' => new[] { ".....", "..#..", "..#..", "#####", "..#..", "..#..", "....." },
            '=' => new[] { ".....", ".....", "#####", ".....", "#####", ".....", "....." },
            _ => new[] { ".....", ".....", ".....", ".....", ".....", ".....", "....." },
        };

        private async Task RunGpuBenchmark12Async()
        {
            if (_verifyVp == null || _verifyCam == null) return;
            DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;
            Rid vpRid = _verifyVp.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);

            _verifyCam.Fov = 54f;
            _verifyCam.Position = new Vector3(2.0f, 12.5f, 23.0f);
            _verifyCam.LookAt(new Vector3(2.0f, 1.8f, -1.0f), Vector3.Up);

            for (int w = 0; w < 6; w++)
            {
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
            }

            const int samples = 12;
            var gpuSamples = new List<float>(samples);
            long draws = 0, prims = 0;
            for (int f = 0; f < samples; f++)
            {
                var sw = System.Diagnostics.Stopwatch.StartNew();
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
                sw.Stop();
                float vpGpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeGpu(vpRid);
                float vpCpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeCpu(vpRid);
                float setupCpu = (float)RenderingServer.GetFrameSetupTimeCpu();
                float gpuMs = vpGpu > 0.01f ? vpGpu : Math.Max(0.05f, (float)sw.Elapsed.TotalMilliseconds - (vpCpu + setupCpu));
                gpuSamples.Add(gpuMs);
                draws = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.DrawCallsInFrame);
                prims = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.PrimitivesInFrame);
            }
            gpuSamples.Sort();
            float gpuMedMs = gpuSamples[samples / 2];
            GD.Print($"{Tag} PERF gpu_med_ms={gpuMedMs:F2} draw_calls={draws} primitives={prims}");
            if (gpuMedMs > 8.0f && gpuMedMs <= 10.0f)
                GD.PrintErr($"{Tag} PERF WARN gpu_med_ms={gpuMedMs:F2}ms > 8.0ms target (within 10.0ms fail ceiling)");
            Report($"GPU median frame time <= 8.0 ms target / 10.0 ms ceiling (got {gpuMedMs:F2} ms)", gpuMedMs <= 8.0f);
        }

        private bool Report(string name, bool ok)
        {
            GD.Print($"{Tag}   {(ok ? "PASS" : "FAIL")}  {name}");
            if (!ok) _failures++;
            return ok;
        }
    }
}
