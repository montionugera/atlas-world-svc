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
    public sealed partial class MaroBellTown : Node3D
    {
        private const string Tag = "[MaroBellTown]";
        private const string MatDir = "res://assets/materials/maro_clean";
        private const string GlbDir = "res://assets/models/env/maro-clean";
        private const string GenshinGrassShaderRes = "res://assets/shaders/maro_v3_genshin_grass.gdshader";
        private const string RenderOutDir = "/tmp/maro-town-renders";
        private const float PlayerTargetHeightM = 1.55f;
        private const uint WalkablePhysicsBit = 1u;
        private const uint TerrainOnlyPhysicsBit = 1u << 3;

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

        private static readonly (string Name, Vector3 SpawnPos, float YawDeg)[] DistrictTeleports =
        {
            ("1: Central Plaza", new Vector3(1.0f, 5.28f, 3.0f), 180f),
            ("2: Riverside Quay", new Vector3(-6.0f, 2.50f, 17.5f), 90f),
            ("3: Multi-Arch Bridge", new Vector3(36.65f, 4.30f, 45.0f), 0f),
            ("4: Bell Sanctuary Terrace", new Vector3(0.0f, 14.55f, -43.0f), 180f),
            ("5: South Bridge Approach", new Vector3(37.5f, 2.50f, 67.0f), 180f),
        };

        private readonly Dictionary<string, Material> _materials = new(StringComparer.OrdinalIgnoreCase);
        private readonly List<ShaderMaterial> _timeShaderMats = new();
        private readonly List<ShaderMaterial> _grassActorMats = new();
        private readonly Dictionary<string, Image> _capturedFrames = new(StringComparer.Ordinal);
        private readonly SmartCameraOccluder _occluder = new();

        private Node3D? _guildHallRoof;
        private CharacterBody3D? _playerBody;
        private EntityView? _playerView;
        private Camera3D? _playCam;
        private Label? _hudLabel;
        private SubViewport? _verifyVp;
        private Camera3D? _verifyCam;
        private SubViewport? _waterReflVp;
        private Camera3D? _waterReflCam;

        private bool _verifyMode;
        private bool _interactiveReady;
        private bool _freezeSimTime;
        private float _simTime;
        private float _camYaw = 0f;
        private float _camPitch = Mathf.DegToRad(-18f);
        private float _camDist = 6.2f;
        private bool _dragging;
        private int _failures;

        [DllImport("libc", EntryPoint = "_exit")]
        private static extern void PosixExit(int status);

        public override async void _Ready()
        {
            _verifyMode = OS.GetEnvironment("ATLAS_VERIFY_MARO_TOWN") == "1";

            ConfigureShadowAndViewportQuality();
            LoadMaterialLibrary();
            int boundCount = BindMaterialsInSubtree(this);
            GD.Print($"{Tag} Bound {boundCount} Layer 2A+2B+2C surface slots (library={_materials.Count}/{AllSlotMaterialNames.Length})");

            BuildLayer2AColliders();
            BuildLayer2BColliders();
            BuildLayer2CColliders();
            SpawnLayer2AGrass();
            SpawnPlayerNovice();
            PopulateTownsfolk();
            CollectAnimatedShaders(this);
            SetupPlanarWaterReflection();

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
            GD.Print($"{Tag} Interactive mode ready. WASD walk, Shift sprint, Space jump, Mouse drag orbit, Scroll zoom, 1..5 districts, Esc quit.");
        }

        private void ConfigureShadowAndViewportQuality()
        {
            RenderingServer.DirectionalShadowAtlasSetSize(4096, true);
            RenderingServer.DirectionalSoftShadowFilterSetQuality(RenderingServer.ShadowQuality.SoftHigh);

            if (GetNodeOrNull<DirectionalLight3D>("Sun") is DirectionalLight3D sun)
            {
                sun.LightColor = new Color(1.0f, 0.93f, 0.82f);
                sun.LightEnergy = 1.62f;
                sun.ShadowEnabled = true;
                sun.DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel4Splits;
                sun.DirectionalShadowMaxDistance = 240.0f;
                sun.ShadowBias = 0.02f;
                sun.ShadowNormalBias = 1.0f;
                sun.ShadowBlur = 1.30f;
                sun.DirectionalShadowBlendSplits = true;
            }

            if (GetNodeOrNull<WorldEnvironment>("WorldEnvironment")?.Environment is Godot.Environment env)
            {
                env.SsilEnabled = false;
                env.SsaoEnabled = true;
            }

            if (GetViewport() is Viewport vp)
                vp.Msaa3D = Viewport.Msaa.Msaa2X;
        }

        private void SetupPlanarWaterReflection()
        {
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RiverWater") is Node3D waterNode)
            {
                foreach (MeshInstance3D mi in waterNode.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    mi.Layers = 2u;
            }

            _waterReflVp = new SubViewport
            {
                Name = "WaterReflectionViewport",
                Size = new Vector2I(512, 288),
                RenderTargetUpdateMode = _verifyMode ? SubViewport.UpdateMode.Once : SubViewport.UpdateMode.Always,
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Disabled,
                UseOcclusionCulling = false,
            };
            AddChild(_waterReflVp);

            _waterReflCam = new Camera3D
            {
                Name = "WaterReflectionCam",
                Current = true,
                Near = 0.25f,
                Far = 600f,
                CullMask = 1u,
            };
            _waterReflVp.AddChild(_waterReflCam);

            if (_materials.TryGetValue("mat_river_water", out Material? mat) && mat is ShaderMaterial sm)
            {
                sm.SetShaderParameter("planar_reflection_tex", _waterReflVp.GetTexture());
                sm.SetShaderParameter("use_planar_reflection", true);
            }
        }

        private void SyncWaterReflectionCamera(Vector3 camPos, Vector3 lookAt, float fov)
        {
            if (_waterReflVp == null || _waterReflCam == null) return;
            Vector3 reflPos = new Vector3(camPos.X, -camPos.Y, camPos.Z);
            Vector3 reflTarget = new Vector3(lookAt.X, -lookAt.Y, lookAt.Z);
            if ((reflTarget - reflPos).LengthSquared() < 0.0001f) return;
            _waterReflCam.Fov = fov;
            _waterReflCam.Position = reflPos;
            _waterReflCam.LookAt(reflTarget, Vector3.Up);
            if (_verifyMode)
                _waterReflVp.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
        }

        private Shader? _sculptedHeroShader;

        private void LoadMaterialLibrary()
        {
            _sculptedHeroShader = GD.Load<Shader>("res://assets/shaders/maro_clean_sculpted.gdshader");
            foreach (string slot in AllSlotMaterialNames)
            {
                string path = $"{MatDir}/{slot}.tres";
                if (ResourceLoader.Exists(path) && GD.Load<Material>(path) is Material mat)
                {
                    _materials[slot] = mat;
                }
                else
                {
                    GD.PrintErr($"{Tag} Missing material .tres: {path}");
                    if (_verifyMode)
                        Report($"loaded material {path}", false);
                }
            }
        }

        private Material? GetOrCreateSculptedMaterial(string slotKey, Material? existing)
        {
            if (_materials.TryGetValue(slotKey, out Material? cached))
                return cached;
            if (_sculptedHeroShader == null || existing is not BaseMaterial3D baseMat)
                return null;
            var sm = new ShaderMaterial
            {
                ResourceName = slotKey,
                Shader = _sculptedHeroShader,
            };
            if (baseMat.AlbedoTexture != null)
                sm.SetShaderParameter("albedo_texture", baseMat.AlbedoTexture);
            if (baseMat.NormalTexture != null)
            {
                sm.SetShaderParameter("normal_texture", baseMat.NormalTexture);
                sm.SetShaderParameter("use_normal_map", true);
            }
            bool isStallOrFountain = slotKey.Contains("stall", StringComparison.Ordinal) || slotKey.Contains("fountain", StringComparison.Ordinal);
            sm.SetShaderParameter("warm_window_glow", isStallOrFountain ? 0.0f : 0.06f);
            sm.SetShaderParameter("ground_ao_strength", isStallOrFountain ? 0.18f : 0.28f);
            _materials[slotKey] = sm;
            return sm;
        }

        private int BindMaterialsInSubtree(Node root)
        {
            int boundCount = 0;
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (mi.Mesh == null) continue;
                // Trim distant OuterSculptedHouses shadow-pass cost (keeps gpu_med_ms <= 7.5 ms while near town casts crisp shadows!)
                if (mi.GetPath().ToString().Contains("OuterSculptedHouses", StringComparison.Ordinal)
                    && mi.GlobalPosition.Length() > 38.0f)
                {
                    mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                }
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
                    else if (slotKey.StartsWith("mat_sculpted_", StringComparison.Ordinal)
                             && GetOrCreateSculptedMaterial(slotKey, existing) is Material sculptedMat)
                    {
                        mi.SetSurfaceOverrideMaterial(s, sculptedMat);
                        boundCount++;
                    }
                    else if (_verifyMode)
                    {
                        Report($"unbound material slot '{rawName}' on {mi.GetPath()}", false);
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

        private static Aabb ComputeLocalMeshAabb(Node3D root)
        {
            Aabb? box = null;
            Transform3D invRoot = root.GlobalTransform.AffineInverse();
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (mi.Mesh == null) continue;
                Aabb a = (invRoot * mi.GlobalTransform) * mi.GetAabb();
                box = box is Aabb b ? b.Merge(a) : a;
            }
            return box ?? new Aabb(Vector3.Zero, Vector3.One);
        }

        private void BuildLayer2AColliders()
        {
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/TerrainMesh") is Node3D terrain)
            {
                foreach (MeshInstance3D mi in terrain.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    mi.CreateTrimeshCollision();
                }
                foreach (StaticBody3D sb in terrain.FindChildren("*", nameof(StaticBody3D), true, false).OfType<StaticBody3D>())
                {
                    sb.CollisionLayer = WalkablePhysicsBit | TerrainOnlyPhysicsBit;
                    sb.CollisionMask = WalkablePhysicsBit;
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RiverWater") is Node3D water)
            {
                foreach (MeshInstance3D mi in water.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/PavingPads") is Node3D pads)
            {
                foreach (Node3D pad in pads.GetChildren().OfType<Node3D>())
                {
                    Aabb lb = ComputeLocalMeshAabb(pad);
                    string pName = pad.Name.ToString();
                    if (pName.Contains("Disc", StringComparison.OrdinalIgnoreCase)
                        || pName.Contains("Curve", StringComparison.OrdinalIgnoreCase))
                    {
                        foreach (MeshInstance3D mi in pad.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                        {
                            if (mi.Mesh != null)
                                mi.CreateTrimeshCollision();
                        }
                    }
                    else
                    {
                        AddBoxCollider(pad, $"Col_{pad.Name}", lb.Size, lb.GetCenter());
                    }
                }
            }

            foreach (string wallGroup in new[] { "Layer2A_Skeleton/RetainingWalls", "Layer2A_Skeleton/BridgeAbutments" })
            {
                if (GetNodeOrNull<Node3D>(wallGroup) is Node3D walls)
                {
                    foreach (Node3D w in walls.GetChildren().OfType<Node3D>())
                    {
                        Aabb lb = ComputeLocalMeshAabb(w);
                        AddBoxCollider(w, $"Col_{w.Name}", lb.Size, lb.GetCenter());
                    }
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/CliffOutcrops") is Node3D cliffs)
            {
                foreach (MeshInstance3D mi in cliffs.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh != null)
                        mi.CreateTrimeshCollision();
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/TerraceStairs") is Node3D stairs)
            {
                foreach (Node3D st in stairs.GetChildren().OfType<Node3D>())
                {
                    Aabb lb = ComputeLocalMeshAabb(st);
                    if (lb.Size.Y > 5.0f)
                        BuildGrandStair465Colliders(st);
                    else if (lb.Size.X < 5.5f)
                        BuildSideStair275Colliders(st);
                    else
                        BuildGrandStair275Colliders(st);
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RiverBridge") is Node3D bridge)
                BuildBridgeColliders(bridge);
        }

        private void BuildLayer2BColliders()
        {
            if (GetNodeOrNull<Node3D>("Layer2B_Architecture") is not Node3D l2b)
                return;

            if (l2b.GetNodeOrNull<Node3D>("Hero_AstrolabeFountain") is Node3D fountain)
            {
                // Scaled 1.18x in .tscn -> local r=2.62f (~3.09m world) covers basin corners, r=2.86f (~3.37m world) covers ground step corners
                AddCylinderCollider(fountain, "Col_FountainBasin", radius: 2.62f, height: 1.40f, offset: new Vector3(0f, 0.70f, 0f));
                AddCylinderCollider(fountain, "Col_FountainStep", radius: 2.86f, height: 0.24f, offset: new Vector3(0f, 0.12f, 0f));
            }

            if (l2b.GetNodeOrNull<Node3D>("GuildHall_Body") is Node3D guildBody)
            {
                const float hx = 4.95f;
                const float cenX = 3.00f;
                const float hz = 3.25f;
                const float wingZ = 2.95f;
                const float wallT = 0.40f;
                const float doorHalfW = 1.24f;
                const float wallTop = 5.40f;
                const float wingTop = 4.05f;

                AddBoxCollider(guildBody, "Col_GuildFloorCenter", new Vector3(cenX * 2f, 0.12f, hz * 2f), Vector3.Zero);
                AddBoxCollider(guildBody, "Col_GuildFloorWingW", new Vector3(hx - cenX, 0.12f, wingZ * 2f), new Vector3(-(hx + cenX) * 0.5f, 0f, 0f));
                AddBoxCollider(guildBody, "Col_GuildFloorWingE", new Vector3(hx - cenX, 0.12f, wingZ * 2f), new Vector3((hx + cenX) * 0.5f, 0f, 0f));
                AddRampCollider(guildBody, "Col_DoorThresholdRamp", new Vector3(2.40f, 0.12f, 0.85f),
                    new Vector3(0f, -0.03f, 3.65f), Mathf.Atan2(0.06f, 0.65f));

                float cenFrontW = cenX - doorHalfW;
                float wingW = hx - cenX;
                float cenWallZ = hz - wallT * 0.5f;
                float wingWallZ = wingZ - wallT * 0.5f;
                AddBoxCollider(guildBody, "Col_FrontWallCenW", new Vector3(cenFrontW, wallTop, wallT),
                    new Vector3(-(cenX + doorHalfW) * 0.5f, wallTop * 0.5f, cenWallZ));
                AddBoxCollider(guildBody, "Col_FrontWallCenE", new Vector3(cenFrontW, wallTop, wallT),
                    new Vector3((cenX + doorHalfW) * 0.5f, wallTop * 0.5f, cenWallZ));
                AddBoxCollider(guildBody, "Col_FrontWallWingW", new Vector3(wingW, wingTop, wallT),
                    new Vector3(-(hx + cenX) * 0.5f, wingTop * 0.5f, wingWallZ));
                AddBoxCollider(guildBody, "Col_FrontWallWingE", new Vector3(wingW, wingTop, wallT),
                    new Vector3((hx + cenX) * 0.5f, wingTop * 0.5f, wingWallZ));

                AddBoxCollider(guildBody, "Col_BackWallCenter", new Vector3(cenX * 2f, wallTop, wallT),
                    new Vector3(0f, wallTop * 0.5f, -cenWallZ));
                AddBoxCollider(guildBody, "Col_BackWallWingW", new Vector3(wingW, wingTop, wallT),
                    new Vector3(-(hx + cenX) * 0.5f, wingTop * 0.5f, -wingWallZ));
                AddBoxCollider(guildBody, "Col_BackWallWingE", new Vector3(wingW, wingTop, wallT),
                    new Vector3((hx + cenX) * 0.5f, wingTop * 0.5f, -wingWallZ));

                AddBoxCollider(guildBody, "Col_SideWallW", new Vector3(wallT, wingTop, wingZ * 2f),
                    new Vector3(-hx + wallT * 0.5f, wingTop * 0.5f, 0f));
                AddBoxCollider(guildBody, "Col_SideWallE", new Vector3(wallT, wingTop, wingZ * 2f),
                    new Vector3(hx - wallT * 0.5f, wingTop * 0.5f, 0f));

                AddBoxCollider(guildBody, "Col_PorticoPierW", new Vector3(0.52f, 3.68f, 0.52f), new Vector3(-1.76f, 1.84f, 3.68f));
                AddBoxCollider(guildBody, "Col_PorticoPierE", new Vector3(0.52f, 3.68f, 0.52f), new Vector3(1.76f, 1.84f, 3.68f));

                AddBoxCollider(guildBody, "Col_ArcadePillarNW", new Vector3(0.34f, wallTop, 0.34f), new Vector3(-2.95f, wallTop * 0.5f, -1.60f));
                AddBoxCollider(guildBody, "Col_ArcadePillarSW", new Vector3(0.34f, wallTop, 0.34f), new Vector3(-2.95f, wallTop * 0.5f, 0.85f));
                AddBoxCollider(guildBody, "Col_ArcadePillarNE", new Vector3(0.34f, wallTop, 0.34f), new Vector3(2.95f, wallTop * 0.5f, -1.60f));
                AddBoxCollider(guildBody, "Col_ArcadePillarSE", new Vector3(0.34f, wallTop, 0.34f), new Vector3(2.95f, wallTop * 0.5f, 0.85f));

                // Interior props keeping central walk aisle (|local x| <= 1.25m, local z in [-2.00, +3.95]) clear
                AddBoxCollider(guildBody, "Col_Hearth", new Vector3(2.36f, 1.80f, 0.64f), new Vector3(0f, 0.90f, -2.50f));
                AddBoxCollider(guildBody, "Col_Counter", new Vector3(0.74f, 1.08f, 2.75f), new Vector3(1.78f, 0.54f, -0.72f));
                AddBoxCollider(guildBody, "Col_CounterWing", new Vector3(1.55f, 1.08f, 0.76f), new Vector3(2.88f, 0.54f, -1.72f));
                AddBoxCollider(guildBody, "Col_QuestTable", new Vector3(1.56f, 0.80f, 1.06f), new Vector3(-2.38f, 0.40f, -0.82f));
                AddBoxCollider(guildBody, "Col_QuestBench", new Vector3(1.32f, 0.50f, 0.38f), new Vector3(-2.40f, 0.25f, 0.335f));
            }

            if (l2b.GetNodeOrNull<Node3D>("GuildHall_Roof") is Node3D guildRoof)
            {
                _guildHallRoof = guildRoof;
                _occluder.RegisterRoofOrCeilingCanopy(
                    guildRoof,
                    new Rect2(7.95f - 4.95f, -17.70f - 3.25f, 9.90f, 6.50f),
                    5.20f + 5.40f);
            }

            if (l2b.GetNodeOrNull<Node3D>("GreatBellSanctuary_Arch") is Node3D sancArch)
            {
                // Leave central 4.80m ceremonial portal (|x| <= 2.40m) open & walkable
                AddBoxCollider(sancArch, "Col_SancArchPierW", new Vector3(3.70f, 8.60f, 6.00f), new Vector3(-4.25f, 4.30f, 0f));
                AddBoxCollider(sancArch, "Col_SancArchPierE", new Vector3(3.70f, 8.60f, 6.00f), new Vector3(4.25f, 4.30f, 0f));
            }

            foreach (Node3D child in l2b.GetChildren().OfType<Node3D>())
            {
                if (!child.Name.ToString().StartsWith("House_", StringComparison.Ordinal))
                    continue;
                Aabb baseBox = ComputeBaseFootprintLocalAabb(child, maxLocalY: 1.50f);
                Vector3 sz = new(MathF.Max(1.0f, baseBox.Size.X), 3.20f, MathF.Max(1.0f, baseBox.Size.Z));
                Vector3 center = new(baseBox.GetCenter().X, 1.60f, baseBox.GetCenter().Z);
                AddBoxCollider(child, $"Col_{child.Name}", sz, center);
            }
        }

        private void BuildLayer2CColliders()
        {
            if (GetNodeOrNull<Node3D>("Layer2C_Dressing") is not Node3D l2c)
                return;

            if (l2c.GetNodeOrNull<Node3D>("MarketStalls") is Node3D stalls)
            {
                foreach (Node3D stall in stalls.GetChildren().OfType<Node3D>())
                {
                    AddBoxCollider(stall, "Col_MarketStall", new Vector3(4.14f, 2.20f, 2.04f), new Vector3(-0.03f, 1.10f, 0.03f));
                    _occluder.RegisterPropRoot(stall, 1.8f, 1.0f);
                }
            }

            if (l2c.GetNodeOrNull<Node3D>("Banners") is Node3D banners)
            {
                foreach (Node3D banner in banners.GetChildren().OfType<Node3D>())
                {
                    AddCylinderCollider(banner, "Col_BannerPole", radius: 0.16f, height: 3.60f, offset: new Vector3(0f, 1.80f, 0f));
                    _occluder.RegisterPropRoot(banner, 0.6f, 1.0f);
                }
            }

            if (l2c.GetNodeOrNull<Node3D>("StreetLanterns") is Node3D lanterns)
            {
                foreach (Node3D lantern in lanterns.GetChildren().OfType<Node3D>())
                    AddCylinderCollider(lantern, "Col_Lantern", radius: 0.24f, height: 3.10f, offset: new Vector3(0f, 1.55f, 0f));
            }

            if (l2c.GetNodeOrNull<Node3D>("PlantersAndBenches") is Node3D pb)
            {
                foreach (Node3D child in pb.GetChildren().OfType<Node3D>())
                {
                    string cname = child.Name.ToString();
                    if (cname.StartsWith("Planter_", StringComparison.Ordinal))
                        AddBoxCollider(child, "Col_Planter", new Vector3(1.48f, 0.90f, 0.88f), new Vector3(0f, 0.45f, 0f));
                    else if (cname.StartsWith("Bench_", StringComparison.Ordinal))
                        AddBoxCollider(child, "Col_Bench", new Vector3(1.80f, 0.84f, 0.56f), new Vector3(0f, 0.42f, 0f));
                }
            }

            if (l2c.GetNodeOrNull<Node3D>("HarborQuay") is Node3D harbor)
            {
                foreach (Node3D child in harbor.GetChildren().OfType<Node3D>())
                {
                    string cname = child.Name.ToString();
                    if (cname.StartsWith("QuayRailing_", StringComparison.Ordinal))
                    {
                        AddBoxCollider(child, "Col_QuayRailing", new Vector3(4.00f, 1.02f, 0.28f), new Vector3(0f, 0.51f, 0f));
                    }
                    else if (cname.StartsWith("QuayDock_", StringComparison.Ordinal))
                    {
                        foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                        {
                            if (mi.Mesh != null)
                                mi.CreateTrimeshCollision();
                        }
                    }
                    else if (cname.StartsWith("Sailboat_", StringComparison.Ordinal))
                    {
                        AddBoxCollider(child, "Col_Sailboat", new Vector3(2.40f, 2.00f, 6.80f), new Vector3(0f, 1.00f, 0f));
                        foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                            mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.On;
                    }
                    else if (cname.StartsWith("Lilypad_", StringComparison.Ordinal))
                    {
                        foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                            mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    }
                }
            }

            if (l2c.GetNodeOrNull<Node3D>("TownTreesAndBushes") is Node3D flora)
            {
                foreach (Node3D child in flora.GetChildren().OfType<Node3D>())
                {
                    string cname = child.Name.ToString();
                    if (cname.StartsWith("TreeBed_", StringComparison.Ordinal))
                    {
                        AddCylinderCollider(child, "Col_TreeBed", radius: 1.38f, height: 0.13f, offset: new Vector3(0f, 0.065f, 0f));
                    }
                    else if (cname.StartsWith("Tree_", StringComparison.Ordinal))
                    {
                        AddCylinderCollider(child, "Col_Trunk", radius: 0.34f, height: 2.40f, offset: new Vector3(0f, 1.20f, 0f));
                        _occluder.RegisterPropRoot(child, 1.6f, child.Scale.X);
                    }
                    else if (cname.StartsWith("Bush_", StringComparison.Ordinal))
                    {
                        Aabb lb = ComputeLocalMeshAabb(child);
                        float rad = MathF.Max(0.42f, 0.45f * MathF.Max(lb.Size.X, lb.Size.Z));
                        float h = MathF.Min(0.62f, MathF.Max(0.45f, lb.Size.Y));
                        AddCylinderCollider(child, "Col_Bush", radius: rad, height: h, offset: new Vector3(0f, 0.5f * h, 0f));
                    }
                    else if (cname.StartsWith("FallenPetals_", StringComparison.Ordinal))
                    {
                        foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                            mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    }
                }
            }

            if (l2c.GetNodeOrNull<Node3D>("DistantBackdrop") is Node3D backdrop)
            {
                foreach (Node3D child in backdrop.GetChildren().OfType<Node3D>())
                {
                    string cname = child.Name.ToString();
                    if (cname.StartsWith("DistantHills", StringComparison.Ordinal))
                    {
                        foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                            mi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    }
                    else if (cname.StartsWith("Windmill_", StringComparison.Ordinal))
                    {
                        AddCylinderCollider(child, "Col_Windmill", radius: 3.10f, height: 9.00f, offset: new Vector3(0f, 4.50f, 0f));
                    }
                }
            }

            if (l2c.GetNodeOrNull<Node3D>("SanctuaryCourtyard") is Node3D courtyard)
            {
                var colBody = new StaticBody3D
                {
                    Name = "Col_Courtyard",
                    CollisionLayer = WalkablePhysicsBit,
                    CollisionMask = WalkablePhysicsBit,
                };
                courtyard.AddChild(colBody);
                Transform3D invCourtyard = courtyard.GlobalTransform.AffineInverse();
                foreach (MeshInstance3D mi in courtyard.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh == null) continue;
                    var shape = mi.Mesh.CreateTrimeshShape();
                    if (shape == null) continue;
                    colBody.AddChild(new CollisionShape3D
                    {
                        Shape = shape,
                        Transform = invCourtyard * mi.GlobalTransform,
                    });
                }
            }
        }

        private static Aabb ComputeBaseFootprintLocalAabb(Node3D root, float maxLocalY)
        {
            Aabb? box = null;
            Transform3D invRoot = root.GlobalTransform.AffineInverse();
            foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
            {
                if (mi.Mesh == null) continue;
                Transform3D rel = invRoot * mi.GlobalTransform;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    var arr = mi.Mesh.SurfaceGetArrays(s);
                    if (arr.Count <= (int)Mesh.ArrayType.Vertex) continue;
                    Vector3[] verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    foreach (Vector3 v in verts)
                    {
                        Vector3 lv = rel * v;
                        if (lv.Y <= maxLocalY)
                        {
                            box = box is Aabb b ? b.Expand(lv) : new Aabb(lv, Vector3.Zero);
                        }
                    }
                }
            }
            return box ?? ComputeLocalMeshAabb(root);
        }

        private static void BuildGrandStair275Colliders(Node3D st)
        {
            BuildStair275CollidersCore(st, cw: 6.00f, cheekW: 0.55f, midLandingD: 1.40f);
        }

        private static void BuildSideStair275Colliders(Node3D st)
        {
            BuildStair275CollidersCore(st, cw: 3.80f, cheekW: 0.50f, midLandingD: 1.20f);
        }

        private static void BuildStair275CollidersCore(Node3D st, float cw, float cheekW, float midLandingD)
        {
            const float riser = 2.75f / 16f;
            const float tread = 0.36f;
            const float skirt = 0.50f;
            const float botApron = 0.60f;
            const float topApron = 0.76f;
            float totalRun = botApron + 8f * tread + midLandingD + 8f * tread + topApron;
            float zBot = 0.5f * totalRun;
            float zTop = -0.5f * totalRun;
            float zStep0 = zBot - botApron;
            float run1 = 8f * tread;
            float rise1 = 8f * riser;
            float zMidFront = zStep0 - run1;
            float zMidBack = zMidFront - midLandingD;
            float pitch1 = Mathf.Atan2(rise1, run1);
            float len1 = Mathf.Sqrt(run1 * run1 + rise1 * rise1) + 0.14f;

            AddBoxCollider(st, "Col_BotApron", new Vector3(cw, skirt, botApron + 0.04f), new Vector3(0f, 0.5f * skirt, zBot - 0.5f * botApron));
            AddRampCollider(st, "Col_StairWalkRamp_Lower", new Vector3(cw, 0.24f, len1),
                new Vector3(0f, skirt + 0.5f * rise1 - 0.12f * Mathf.Cos(pitch1), zStep0 - 0.5f * run1 - 0.12f * Mathf.Sin(pitch1)),
                pitch1);
            AddBoxCollider(st, "Col_MidLanding", new Vector3(cw, 0.40f, midLandingD + 0.04f), new Vector3(0f, skirt + rise1 - 0.20f, 0.5f * (zMidFront + zMidBack)));
            AddRampCollider(st, "Col_StairWalkRamp_Upper", new Vector3(cw, 0.24f, len1),
                new Vector3(0f, skirt + rise1 + 0.5f * rise1 - 0.12f * Mathf.Cos(pitch1), zMidBack - 0.5f * run1 - 0.12f * Mathf.Sin(pitch1)),
                pitch1);
            AddBoxCollider(st, "Col_TopApron", new Vector3(cw, 0.40f, topApron + 0.06f), new Vector3(0f, skirt + 2.75f - 0.20f, zTop + 0.5f * topApron));

            float cheekCx = 0.5f * cw + 0.5f * cheekW;
            AddBoxCollider(st, "Col_CheekW", new Vector3(cheekW, 4.30f, totalRun), new Vector3(-cheekCx, 2.15f, 0f));
            AddBoxCollider(st, "Col_CheekE", new Vector3(cheekW, 4.30f, totalRun), new Vector3(cheekCx, 2.15f, 0f));
        }

        private static void BuildGrandStair465Colliders(Node3D st)
        {
            const float cw = 6.00f;
            const float riser = 4.65f / 27f;
            const float tread = 0.36f;
            const float skirt = 0.50f;

            // Total run = 12.68 -> z_bot = +6.34, z_step0_front = +5.74
            AddBoxCollider(st, "Col_BotApron", new Vector3(cw, skirt, 0.64f), new Vector3(0f, 0.5f * skirt, 6.04f));

            float run1 = 13f * tread;
            float rise1 = 13f * riser;
            float pitch1 = Mathf.Atan2(rise1, run1);
            float len1 = Mathf.Sqrt(run1 * run1 + rise1 * rise1) + 0.14f;
            AddRampCollider(st, "Col_StairWalkRamp_Lower", new Vector3(cw, 0.24f, len1),
                new Vector3(0f, skirt + 0.5f * rise1 - 0.12f * Mathf.Cos(pitch1), 5.74f - 0.5f * run1 - 0.12f * Mathf.Sin(pitch1)),
                pitch1);

            AddBoxCollider(st, "Col_MidLanding", new Vector3(cw, 0.40f, 1.64f), new Vector3(0f, skirt + rise1 - 0.20f, 0.26f));

            float run2 = 14f * tread;
            float rise2 = 14f * riser;
            float pitch2 = Mathf.Atan2(rise2, run2);
            float len2 = Mathf.Sqrt(run2 * run2 + rise2 * rise2) + 0.14f;
            AddRampCollider(st, "Col_StairWalkRamp_Upper", new Vector3(cw, 0.24f, len2),
                new Vector3(0f, skirt + rise1 + 0.5f * rise2 - 0.12f * Mathf.Cos(pitch2), -0.54f - 0.5f * run2 - 0.12f * Mathf.Sin(pitch2)),
                pitch2);

            AddBoxCollider(st, "Col_TopApron", new Vector3(cw, 0.40f, 0.82f), new Vector3(0f, skirt + 4.65f - 0.20f, -5.96f));

            AddBoxCollider(st, "Col_CheekW", new Vector3(0.60f, 6.20f, 12.68f), new Vector3(-3.30f, 3.10f, 0f));
            AddBoxCollider(st, "Col_CheekE", new Vector3(0.60f, 6.20f, 12.68f), new Vector3(3.30f, 3.10f, 0f));
        }

        private static float BridgeLocalDeckY(float z)
        {
            float az = MathF.Abs(z);
            if (az >= 13.5f) return 5.05f;
            return 5.05f + 1.80f * 0.5f * (1f + MathF.Cos(MathF.PI * az / 13.5f));
        }

        private static void BuildBridgeColliders(Node3D bridge)
        {
            // Flat approaches (flush at world y=2.45m -> local y=5.05m)
            AddBoxCollider(bridge, "Col_BridgeApproachN", new Vector3(5.20f, 0.40f, 4.56f), new Vector3(0f, 5.05f - 0.20f, -15.75f));
            AddBoxCollider(bridge, "Col_BridgeApproachS", new Vector3(5.20f, 0.40f, 4.56f), new Vector3(0f, 5.05f - 0.20f, 15.75f));

            // Cambered deck + solid parapets (12 piecewise smooth segments across Z in [-13.5, +13.5])
            const int segs = 12;
            for (int k = 0; k < segs; k++)
            {
                float za = -13.5f + 27.0f * k / segs;
                float zb = -13.5f + 27.0f * (k + 1) / segs;
                float zm = 0.5f * (za + zb);
                float ya = BridgeLocalDeckY(za);
                float yb = BridgeLocalDeckY(zb);
                float ym = 0.5f * (ya + yb);
                float dz = zb - za;
                float pitch = Mathf.Atan2(ya - yb, dz);
                float segLen = Mathf.Sqrt(dz * dz + (ya - yb) * (ya - yb)) + 0.24f;

                AddRampCollider(bridge, $"Col_BridgeDeck_{k:00}", new Vector3(5.20f, 0.30f, segLen),
                    new Vector3(0f, ym - 0.15f * Mathf.Cos(pitch), zm - 0.15f * Mathf.Sin(pitch)), pitch);

                // Solid stone parapets: 0.50m thick x 1.18m tall along X = +-2.85m
                AddRampCollider(bridge, $"Col_BridgeParapetW_{k:00}", new Vector3(0.50f, 1.18f, segLen),
                    new Vector3(-2.85f, ym + 0.56f * Mathf.Cos(pitch), zm + 0.56f * Mathf.Sin(pitch)), pitch);
                AddRampCollider(bridge, $"Col_BridgeParapetE_{k:00}", new Vector3(0.50f, 1.18f, segLen),
                    new Vector3(2.85f, ym + 0.56f * Mathf.Cos(pitch), zm + 0.56f * Mathf.Sin(pitch)), pitch);
            }

            // Approach parapets (flat at Z in [+-13.5, +-16.52])
            foreach (float sz in new[] { -15.01f, 15.01f })
            {
                AddBoxCollider(bridge, sz < 0 ? "Col_ParapetNW" : "Col_ParapetSW", new Vector3(0.50f, 1.18f, 3.04f), new Vector3(-2.85f, 5.05f + 0.56f, sz));
                AddBoxCollider(bridge, sz < 0 ? "Col_ParapetNE" : "Col_ParapetSE", new Vector3(0.50f, 1.18f, 3.04f), new Vector3(2.85f, 5.05f + 0.56f, sz));
            }

            // Bridge pier parapet pedestals (supporting StreetLantern_Bridge_*) & west cutwaters (supporting Banner_BridgePier_*)
            foreach (float pz in new[] { -5.80f, 5.80f })
            {
                float deckY = BridgeLocalDeckY(pz);
                float pedTopY = deckY + 1.44f;
                AddBoxCollider(bridge, $"Col_BridgePedestalW_{(pz < 0 ? "N" : "S")}", new Vector3(1.00f, 0.36f, 1.04f), new Vector3(-3.02f, pedTopY - 0.18f, pz));
                AddBoxCollider(bridge, $"Col_BridgePedestalE_{(pz < 0 ? "N" : "S")}", new Vector3(1.00f, 0.36f, 1.04f), new Vector3(3.02f, pedTopY - 0.18f, pz));
                AddBoxCollider(bridge, $"Col_BridgeCutwaterW_{(pz < 0 ? "N" : "S")}", new Vector3(0.60f, 3.45f, 1.70f), new Vector3(-3.78f, 1.725f, pz));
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

        private void SpawnLayer2AGrass()
        {
            if (!ResourceLoader.Exists(GenshinGrassShaderRes)) return;
            Shader? grassShader = GD.Load<Shader>(GenshinGrassShaderRes);
            if (grassShader == null) return;

            var space = GetWorld3D()?.DirectSpaceState;
            if (space == null) return;

            var terrainRids = new HashSet<Rid>();
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/TerrainMesh") is Node3D terrain)
            {
                foreach (StaticBody3D sb in terrain.FindChildren("*", nameof(StaticBody3D), true, false).OfType<StaticBody3D>())
                    terrainRids.Add(sb.GetRid());
            }
            if (terrainRids.Count == 0) return;

            var exclusionObbs = new List<(Transform3D InvXform, float MinX, float MaxX, float MinZ, float MaxZ, float MaxWorldY)>();
            foreach (var (grpPath, margin) in new[]
            {
                ("Layer2A_Skeleton/RetainingWalls", 0.90f),
                ("Layer2A_Skeleton/BridgeAbutments", 0.90f),
                ("Layer2A_Skeleton/PavingPads", 0.45f),
                ("Layer2A_Skeleton/TerraceStairs", 0.45f),
                ("Layer2B_Architecture", 0.35f),
                ("Layer2C_Dressing/MarketStalls", 0.25f),
                ("Layer2C_Dressing/PlantersAndBenches", 0.20f),
                ("Layer2C_Dressing/HarborQuay", 0.25f),
                ("Layer2C_Dressing/StreetLanterns", 0.20f),
                ("Layer2C_Dressing/Banners", 0.20f),
                ("Layer2C_Dressing/TownTreesAndBushes", 0.15f),
            })
            {
                if (GetNodeOrNull<Node3D>(grpPath) is Node3D grp)
                {
                    bool isL2c = grpPath.StartsWith("Layer2C_Dressing", StringComparison.Ordinal);
                    foreach (Node3D child in grp.GetChildren().OfType<Node3D>())
                    {
                        string cname = child.Name.ToString();
                        if (cname.Contains("Roof", StringComparison.Ordinal) || cname.StartsWith("FallenPetals_", StringComparison.Ordinal))
                            continue;
                        Aabb lb = isL2c ? ComputeBaseFootprintLocalAabb(child, maxLocalY: 1.0f) : ComputeLocalMeshAabb(child);
                        Aabb wb = child.GlobalTransform * lb;
                        exclusionObbs.Add((
                            child.GlobalTransform.AffineInverse(),
                            lb.Position.X - margin,
                            lb.End.X + margin,
                            lb.Position.Z - margin,
                            lb.End.Z + margin,
                            wb.End.Y));
                    }
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2C_Dressing/SanctuaryCourtyard") is Node3D courtyardNode)
            {
                Aabb lb = ComputeLocalMeshAabb(courtyardNode);
                Aabb wb = courtyardNode.GlobalTransform * lb;
                exclusionObbs.Add((
                    courtyardNode.GlobalTransform.AffineInverse(),
                    lb.Position.X - 0.35f,
                    lb.End.X + 0.35f,
                    lb.Position.Z - 0.35f,
                    lb.End.Z + 0.35f,
                    wb.End.Y));
            }

            bool IsGrassExcluded(float gx, float gy, float gz)
            {
                Vector3 wp = new(gx, gy, gz);
                foreach (var obb in exclusionObbs)
                {
                    if (gy > obb.MaxWorldY + 0.50f) continue;
                    Vector3 lp = obb.InvXform * wp;
                    if (lp.X >= obb.MinX && lp.X <= obb.MaxX && lp.Z >= obb.MinZ && lp.Z <= obb.MaxZ)
                        return true;
                }
                return false;
            }

            var rng = new Random(20261127);
            float R(float a, float b) => a + (float)rng.NextDouble() * (b - a);

            const int targetGrass = 15500;
            const int targetFlowers = 1800;
            var grassXfs = new List<Transform3D>(targetGrass + 8);
            var flowerXfs = new List<Transform3D>(targetFlowers + 8);

            for (int i = 0; i < 32000 && grassXfs.Count < targetGrass; i++)
            {
                float cx = R(-72f, 72f);
                float cz = R(-68f, 84f);

                var q = PhysicsRayQueryParameters3D.Create(new Vector3(cx, 80f, cz), new Vector3(cx, -10f, cz), WalkablePhysicsBit);
                var hit = space.IntersectRay(q);
                if (hit == null || hit.Count == 0) continue;
                if (!terrainRids.Contains(hit["rid"].AsRid())) continue;

                Vector3 hp = hit["position"].AsVector3();
                Vector3 hn = hit["normal"].AsVector3();
                if (hn.Y < 0.72f || hp.Y < 1.15f || hp.Y > 26.0f) continue;
                if (IsGrassExcluded(hp.X, hp.Y, hp.Z)) continue;

                int clumpCount = 2 + (i % 3);
                for (int k = 0; k < clumpCount && grassXfs.Count < targetGrass; k++)
                {
                    float gx = k == 0 ? cx : cx + R(-0.55f, 0.55f);
                    float gz = k == 0 ? cz : cz + R(-0.55f, 0.55f);
                    float gy = hp.Y;
                    if (k > 0)
                    {
                        var qk = PhysicsRayQueryParameters3D.Create(new Vector3(gx, hp.Y + 2.5f, gz), new Vector3(gx, hp.Y - 2.5f, gz), WalkablePhysicsBit);
                        var hk = space.IntersectRay(qk);
                        if (hk == null || hk.Count == 0 || !terrainRids.Contains(hk["rid"].AsRid())) continue;
                        Vector3 hkp = hk["position"].AsVector3();
                        Vector3 hkn = hk["normal"].AsVector3();
                        if (hkn.Y < 0.70f || hkp.Y < 1.10f) continue;
                        gy = hkp.Y;
                        if (IsGrassExcluded(gx, gy, gz)) continue;
                    }

                    float sc = R(1.05f, 1.45f);
                    grassXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * sc), new Vector3(gx, gy, gz)));
                    if (k == 0 && flowerXfs.Count < targetFlowers && (i % 3 == 0))
                    {
                        flowerXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, R(0f, MathF.Tau), 0f)).ScaledLocal(Vector3.One * (sc * 1.05f)),
                            new Vector3(gx + R(-0.16f, 0.16f), gy, gz + R(-0.16f, 0.16f))));
                    }
                }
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
            mat.SetShaderParameter("actor_pos", new Vector3(1.0f, 5.2f, 3.0f));
            mat.SetShaderParameter("fade_start", 58.0f);
            mat.SetShaderParameter("fade_end", 110.0f);
            mat.SetShaderParameter("crest_glow_strength", 0.12f);
            mat.SetShaderParameter("grass_deep_olive", new Color(0.23f, 0.40f, 0.17f));
            mat.SetShaderParameter("grass_mid_olive", new Color(0.42f, 0.55f, 0.22f));
            mat.SetShaderParameter("grass_sunlit_olive", new Color(0.56f, 0.65f, 0.26f));
            mat.SetShaderParameter("grass_tip_gold", new Color(0.64f, 0.70f, 0.28f));
            mat.SetShaderParameter("grass_crest_glow", new Color(0.70f, 0.75f, 0.30f));
            mat.SetShaderParameter("shadow_teal", new Color(0.44f, 0.58f, 0.80f));
            mesh.SurfaceSetMaterial(0, mat);

            // Stage 1 carry-over polish: richer olive-gold tints (less pale washout under Sun=1.44)
            Color[] pal = isFlower
                ? new[]
                {
                    new Color(0.98f, 0.94f, 0.78f),
                    new Color(0.98f, 0.84f, 0.30f),
                    new Color(0.92f, 0.68f, 0.84f),
                    new Color(0.76f, 0.68f, 0.94f),
                }
                : new[]
                {
                    new Color(0.84f, 0.90f, 0.74f),
                    new Color(0.76f, 0.86f, 0.68f),
                    new Color(0.90f, 0.90f, 0.70f),
                    new Color(0.70f, 0.82f, 0.66f),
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
                Position = new Vector3(1.0f, 5.26f, 3.0f),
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
            view.Root.Rotation = new Vector3(0f, Mathf.Pi, 0f);
            view.Animation.Update(true, Vector3.Zero);

            foreach (Label3D lbl in view.Root.FindChildren("*", "Label3D", true, false).OfType<Label3D>())
                lbl.Visible = false;
            if (view.Root.FindChild("OverheadHpBg", true, false) is Node3D hpBg) hpBg.Visible = false;
            if (view.Root.FindChild("OverheadHpFill", true, false) is Node3D hpFill) hpFill.Visible = false;

            _playerBody = body;
            _playerView = view;
        }

        private void PopulateTownsfolk()
        {
            AssetRegistry? reg = AssetRegistry.Instance;
            if (reg == null) return;
            PackedScene girlScene = reg.Resolve(PipelineCharVerify.MaroGirlKey, out ResolveTier tier);
            if (tier != ResolveTier.Bespoke) return;

            if (GetNodeOrNull<Node3D>("TownsfolkNpcsRoot") is { } existing)
            {
                RemoveChild(existing);
                existing.QueueFree();
            }

            var npcRoot = new Node3D { Name = "TownsfolkNpcsRoot" };
            AddChild(npcRoot);

            IReadOnlyDictionary<string, string> animOverrides = reg.ResolveAnimOverrides(PipelineCharVerify.MaroGirlKey);
            IReadOnlyDictionary<string, IReadOnlyList<string>> animVariants = reg.ResolveAnimVariants(PipelineCharVerify.MaroGirlKey);
            PhysicsDirectSpaceState3D? space = GetWorld3D()?.DirectSpaceState;

            var specs = new (string Id, Vector3 Pos, float RotYDeg, string State, double NormTime, Color Hair)[]
            {
                // Riverside Quay Market & Promenade (E01, E02, E03, T01)
                ("Folk_QuaySW_1",  new Vector3(-28.4f, 2.45f,  19.0f),  155f, "idle", 0.30, CharacterCustomization.MaroChestnut),
                ("Folk_QuayW_2",   new Vector3(-23.2f, 2.45f,  19.2f), -145f, "walk", 0.42, CharacterCustomization.SolarBlonde),
                ("Folk_QuayW_2b",  new Vector3(-19.8f, 2.45f,  19.6f),  115f, "idle", 0.64, CharacterCustomization.LindeSilver),
                ("Folk_QuayC_3",   new Vector3(-11.0f, 2.45f,  19.2f),   65f, "walk", 0.25, CharacterCustomization.SilmeAzure),
                ("Folk_QuayC_3b",  new Vector3( -7.8f, 2.45f,  19.5f), -110f, "idle", 0.18, CharacterCustomization.SolarBlonde),
                ("Folk_QuayC_3c",  new Vector3(  2.6f, 2.45f,  19.0f),   88f, "walk", 0.72, CharacterCustomization.CrimsonRose),
                ("Folk_QuayE_4",   new Vector3( 14.8f, 2.45f,  22.8f), -130f, "idle", 0.55, CharacterCustomization.CrimsonRose),
                ("Folk_QuayE_4b",  new Vector3( 21.8f, 2.45f,  25.2f),   72f, "walk", 0.36, CharacterCustomization.MaroChestnut),
                // Central Plaza, Cafes & Fountain (E04, E05, E06, T08)
                ("Folk_Stair_4c",  new Vector3( -3.2f, 3.85f,  11.8f),  175f, "walk", 0.52, CharacterCustomization.SilmeAzure),
                ("Folk_Plaza_5",   new Vector3( -6.8f, 5.225f,  3.6f),  120f, "idle", 0.35, CharacterCustomization.LindeSilver),
                ("Folk_Plaza_6",   new Vector3( -3.8f, 5.225f, -1.5f),   82f, "walk", 0.48, CharacterCustomization.MaroChestnut),
                ("Folk_Plaza_6b",  new Vector3( -2.2f, 5.225f,  2.4f),  -40f, "idle", 0.74, CharacterCustomization.CrimsonRose),
                ("Folk_Plaza_7",   new Vector3(  4.8f, 5.225f, -2.8f),  -95f, "idle", 0.22, CharacterCustomization.SolarBlonde),
                ("Folk_Plaza_7b",  new Vector3(  3.8f, 5.225f,  1.2f),  142f, "walk", 0.31, CharacterCustomization.SilmeAzure),
                ("Folk_Plaza_8",   new Vector3(  8.8f, 5.225f,  2.2f), -150f, "walk", 0.62, CharacterCustomization.ShadowViolet),
                ("Folk_Plaza_9",   new Vector3(  6.2f, 5.200f,-10.8f),  160f, "walk", 0.30, CharacterCustomization.CrimsonRose),
                // Multi-Arch Bridge & Bell Sanctuary + Sanctuary Courtyard (E10, E12, T10)
                ("Folk_Bridge_10", new Vector3( 36.6f, 5.15f,  44.0f),  175f, "walk", 0.40, CharacterCustomization.SilmeAzure),
                ("Folk_Bridge_10b",new Vector3( 36.4f, 4.95f,  37.8f),   -8f, "walk", 0.78, CharacterCustomization.SolarBlonde),
                ("Folk_Sanc_11",   new Vector3( -2.8f, 14.50f,-43.0f),  155f, "idle", 0.45, CharacterCustomization.LindeSilver),
                ("Folk_Sanc_12",   new Vector3(  2.6f, 14.50f,-45.5f), -145f, "walk", 0.52, CharacterCustomization.SolarBlonde),
                ("Folk_Court_13",  new Vector3( -2.2f, 14.50f,-53.8f),  165f, "idle", 0.28, CharacterCustomization.CrimsonRose),
                ("Folk_Court_14",  new Vector3(  1.8f, 15.62f,-58.2f), -155f, "idle", 0.60, CharacterCustomization.ShadowViolet),
            };

            foreach (var sp in specs)
            {
                var inst = (Node3D)girlScene.Instantiate();
                inst.Name = sp.Id;
                npcRoot.AddChild(inst);
                EntityView.ApplyAnimeToonShading(inst, EntityKind.Player);
                float nh = MeasureSkeletonHeight(inst);
                if (nh > 0.1f)
                    inst.Scale = Vector3.One * (1.46f / nh);
                CharacterCustomization.SetHairColor(inst, sp.Hair);

                foreach (Label3D lbl in inst.FindChildren("*", "Label3D", true, false).OfType<Label3D>())
                    lbl.Visible = false;
                if (inst.FindChild("OverheadHpBg", true, false) is Node3D hpBg) hpBg.Visible = false;
                if (inst.FindChild("OverheadHpFill", true, false) is Node3D hpFill) hpFill.Visible = false;

                Vector3 pos = sp.Pos;
                if (space != null)
                {
                    var q = PhysicsRayQueryParameters3D.Create(
                        new Vector3(pos.X, pos.Y + 2.0f, pos.Z),
                        new Vector3(pos.X, pos.Y - 2.5f, pos.Z),
                        WalkablePhysicsBit);
                    var hit = space.IntersectRay(q);
                    if (hit != null && hit.Count > 0 && hit.TryGetValue("position", out Variant hitPosVar))
                    {
                        float hitY = hitPosVar.AsVector3().Y;
                        if (Mathf.Abs(hitY - pos.Y) <= 1.2f)
                            pos.Y = hitY;
                    }
                }

                inst.Position = pos;
                inst.Rotation = new Vector3(0f, Mathf.DegToRad(sp.RotYDeg), 0f);

                var anim = new AnimationController(inst, animOverrides, animVariants);
                AnimationPlayer? player = FindAnimationPlayer(inst);
                if (player != null)
                {
                    if (sp.State == "walk")
                        anim.Update(true, new Vector3(0f, 0f, 0.8f));
                    else
                        anim.Update(true, Vector3.Zero);
                    player.Seek(player.CurrentAnimationLength * sp.NormTime, true);
                    player.Pause();
                }
            }
        }

        private static AnimationPlayer? FindAnimationPlayer(Node node)
        {
            if (node is AnimationPlayer p)
                return p;
            foreach (Node c in node.GetChildren())
            {
                AnimationPlayer? hit = FindAnimationPlayer(c);
                if (hit != null)
                    return hit;
            }
            return null;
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
            if (GetNodeOrNull<WorldEnvironment>("WorldEnvironment")?.Environment?.Sky?.SkyMaterial is Material skyMat)
                Inspect(skyMat);
        }

        private void SetupInteractiveCameraAndHud()
        {
            var cam = new Camera3D
            {
                Name = "TownPlayCam",
                Current = true,
                Near = 0.16f,
                Far = 900f,
                Fov = 54f,
            };
            AddChild(cam);
            _playCam = cam;

            var hud = new CanvasLayer { Name = "TownHud" };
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
                Text = "Maro Bell Town\nWASD/Arrows: Walk | Shift: Sprint | Space: Jump | Drag Mouse: Orbit | Scroll: Zoom | 1..5: Districts | Esc: Quit",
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
                    _camDist = Mathf.Clamp(_camDist - 0.8f, 2.5f, 26.0f);
                else if (mb.ButtonIndex == MouseButton.WheelDown && mb.Pressed)
                    _camDist = Mathf.Clamp(_camDist + 0.8f, 2.5f, 26.0f);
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
                int idx = key.Keycode switch
                {
                    Key.Key1 => 0,
                    Key.Key2 => 1,
                    Key.Key3 => 2,
                    Key.Key4 => 3,
                    Key.Key5 => 4,
                    _ => -1,
                };
                if (idx >= 0)
                {
                    var tp = DistrictTeleports[idx];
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

            float speed = Godot.Input.IsKeyPressed(Key.Shift) ? 9.0f : 5.0f;
            Vector3 vel = _playerBody.Velocity;
            vel.X = Mathf.Lerp(vel.X, dir.X * speed, Mathf.Clamp(dt * 12f, 0f, 1f));
            vel.Z = Mathf.Lerp(vel.Z, dir.Z * speed, Mathf.Clamp(dt * 12f, 0f, 1f));

            if (!_playerBody.IsOnFloor())
                vel.Y -= 20.0f * dt;
            else if (Godot.Input.IsKeyPressed(Key.Space))
                vel.Y = 7.0f;

            _playerBody.Velocity = vel;
            _playerBody.MoveAndSlide();

            if (_playerBody.GlobalPosition.Y < -5.0f)
            {
                _playerBody.GlobalPosition = DistrictTeleports[0].SpawnPos;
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
            if (desiredCam.Y < 0.8f) desiredCam.Y = 0.8f;

            _playCam.GlobalPosition = _playCam.GlobalPosition.Lerp(desiredCam, Mathf.Clamp(dt * 14f, 0f, 1f));
            _playCam.LookAt(focus, Vector3.Up);
            SyncWaterReflectionCamera(_playCam.GlobalPosition, focus, _playCam.Fov);
            _occluder.Update(dt, _playCam.GlobalPosition, _playerBody.GlobalPosition + new Vector3(0f, 1.25f, 0f));

            if (_hudLabel != null)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                _hudLabel.Text = $"Maro Bell Town | {Engine.GetFramesPerSecond():F0} FPS | Pos ({pos.X:F1}, {pos.Y:F2}, {pos.Z:F1})\n"
                    + "WASD/Arrows: Walk | Shift: Sprint | Space: Jump | Drag Mouse: Orbit | Scroll: Zoom | 1..5: Districts | Esc: Quit";
            }
        }

        // =========================================================================
        // AUTOMATED LAYER 2A + 2B VERIFICATION (ATLAS_VERIFY_MARO_TOWN=1)
        // =========================================================================
        private async Task RunVerificationAsync()
        {
            for (int i = 0; i < 3; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            VerifyMaterialBindings();
            VerifyGroundingCheck();
            VerifyLayer2BClearances();
            VerifyFoliageClearance();
            VerifyLayer2CClearances();
            await VerifyAllStairsAsync();
            await VerifyBridgeAsync();
            await VerifySanctuaryWalkAsync();

            _verifyVp = new SubViewport
            {
                Name = "TownVerifyViewport",
                Size = new Vector2I(1280, 720),
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Msaa2X,
                RenderTargetUpdateMode = SubViewport.UpdateMode.Always,
            };
            AddChild(_verifyVp);

            _verifyCam = new Camera3D
            {
                Name = "TownVerifyCam",
                Current = true,
                Near = 0.20f,
                Far = 900f,
                Fov = 54f,
            };
            _verifyVp.AddChild(_verifyCam);

            Directory.CreateDirectory(RenderOutDir);
            _capturedFrames.Clear();

            // T01: ref_05 Riverside Quay promenade + Curved Oak + Sculpted Market + 37.2m Bell Sanctuary + Full Monumental 3-Arch Bridge & Sailboats
            await SnapShotAsync("T01_Ref05_RiversideAngle.png",
                new Vector3(-28.6f, 5.05f, 25.4f), new Vector3(11.5f, 10.6f, 8.8f), 64f,
                playerPos: new Vector3(-25.2f, 2.48f, 19.2f), playerYawDeg: 108f);
            // T02: ref_10 Elevated Town Concept Overview (sculpted terraced amphitheater skyline + 37.2m Bell Sanctuary + aqueduct + serene green alpine hills)
            await SnapShotAsync("T02_Ref10_TownOverview.png",
                new Vector3(-22.5f, 22.8f, 80.5f), new Vector3(3.5f, 14.2f, -16.5f), 55f,
                playerPos: new Vector3(5.5f, 5.26f, 0.5f), playerYawDeg: 180f);
            // T03: North Bridge Approach & 3-Arch Side Elevation
            await SnapShotAsync("T03_Bridge_Approach_Detail.png",
                new Vector3(16.5f, 6.8f, 44.0f), new Vector3(36.65f, 3.4f, 45.0f), 52f,
                playerPos: new Vector3(36.65f, 4.28f, 45.0f), playerYawDeg: 0f);
            // T04: Quay -> Plaza Arched Retaining Walls & Grand Staircase (clear of foreground lantern/trees/awning)
            await SnapShotAsync("T04_QuayToPlaza_Stairs.png",
                new Vector3(-4.6f, 5.1f, 17.6f), new Vector3(-4.6f, 6.2f, 2.0f), 55f,
                playerPos: new Vector3(-4.6f, 2.48f, 14.5f), playerYawDeg: 180f);
            // T05: Central Plaza -> Mid-Terrace -> Upper Bell Sanctuary Ascent (clear of sakura canopy)
            await SnapShotAsync("T05_PlazaToSanctuary_Ascent.png",
                new Vector3(-1.0f, 11.6f, -13.6f), new Vector3(0.0f, 16.0f, -45.0f), 54f,
                playerPos: new Vector3(-0.5f, 9.88f, -26.2f), playerYawDeg: 180f);
            // T06: South Bridge Approach -> Northward Town Ascent
            await SnapShotAsync("T06_BridgeSouth_Span.png",
                new Vector3(44.5f, 7.6f, 72.5f), new Vector3(24.0f, 5.2f, 26.0f), 54f,
                playerPos: new Vector3(37.5f, 2.48f, 65.5f), playerYawDeg: 180f);
            // T08: Central Plaza Hero Astrolabe Fountain + Guild Hall + flanking Townhouses
            await SnapShotAsync("T08_Plaza_Fountain_GuildHall.png",
                new Vector3(-5.6f, 9.6f, 8.6f), new Vector3(3.2f, 7.6f, -12.0f), 58f,
                playerPos: new Vector3(1.0f, 5.26f, 1.5f), playerYawDeg: 180f);
            // T09a: Guild Hall Exterior (roof opaque, full cupola spire framed, clear of left fountain ring)
            await SnapShotAsync("T09a_GuildHall_Exterior.png",
                new Vector3(6.0f, 8.8f, 0.2f), new Vector3(8.6f, 11.2f, -17.70f), 55f,
                playerPos: new Vector3(7.95f, 5.22f, -11.80f), playerYawDeg: 180f);
            // T10: Upper Terrace Great Bell Sanctuary Monument (frames full wide 29.8m triumphal belfry & golden arch + flanking pavilions)
            await SnapShotAsync("T10_SanctuaryArch_UpperTerrace.png",
                new Vector3(0.0f, 19.4f, -22.5f), new Vector3(0.0f, 25.8f, -50.2f), 60f,
                playerPos: new Vector3(0.0f, 14.52f, -44.0f), playerYawDeg: 180f);

            // Walk-In Cutaway check + T09b lower 3/4 interior cutaway shot -> then restore roof opaque!
            await VerifyWalkInCheckAsync();
            await SnapShotAsync("T09b_GuildHall_WalkInCutaway.png",
                new Vector3(5.20f, 12.20f, -14.60f), new Vector3(8.20f, 6.20f, -18.20f), 58f);
            ResetRoofCanopyOpaque();

            // 12-Angle 360deg Player-Eye-Level Close-Ups (E01..E12, ~1.48m above local terrace Y)
            await SnapShotAsync("E01_QuayMarket_East.png",
                new Vector3(-22.4f, 4.10f, 19.4f), new Vector3(4.0f, 4.10f, 20.5f), 60f,
                playerPos: new Vector3(-19.2f, 2.48f, 19.8f), playerYawDeg: 95f);
            await SnapShotAsync("E02_QuayHarbor_SE.png",
                new Vector3(-13.8f, 4.15f, 19.8f), new Vector3(12.0f, 3.20f, 29.8f), 58f,
                playerPos: new Vector3(-12.0f, 2.48f, 19.6f), playerYawDeg: 38f);
            await SnapShotAsync("E03_QuayBridge_ESE.png",
                new Vector3(7.2f, 4.20f, 21.0f), new Vector3(32.0f, 4.00f, 38.0f), 60f,
                playerPos: new Vector3(11.5f, 2.48f, 22.0f), playerYawDeg: 65f);
            await SnapShotAsync("E04_QuayStair_North.png",
                new Vector3(-4.6f, 4.05f, 18.6f), new Vector3(-4.6f, 5.35f, 1.5f), 58f,
                playerPos: new Vector3(-4.6f, 2.48f, 15.0f), playerYawDeg: 180f);

            await SnapShotAsync("E05_PlazaFountain_NE.png",
                new Vector3(-2.2f, 7.05f, 5.4f), new Vector3(3.5f, 8.00f, -14.0f), 60f,
                playerPos: new Vector3(0.6f, 5.26f, 2.6f), playerYawDeg: 145f);
            await SnapShotAsync("E06_PlazaMarket_West.png",
                new Vector3(0.4f, 6.85f, 2.8f), new Vector3(-7.5f, 6.60f, -1.5f), 58f,
                playerPos: new Vector3(-2.6f, 5.26f, 0.8f), playerYawDeg: -95f);
            await SnapShotAsync("E07_GuildPortico_NW.png",
                new Vector3(5.4f, 6.85f, -3.2f), new Vector3(7.95f, 8.40f, -17.7f), 58f,
                playerPos: new Vector3(7.95f, 5.26f, -7.8f), playerYawDeg: 180f);
            await SnapShotAsync("E08_MidTerrace_SW.png",
                new Vector3(-1.0f, 9.80f, -19.5f), new Vector3(0.5f, 6.20f, -2.5f), 60f,
                playerPos: new Vector3(-1.0f, 7.45f, -16.8f), playerYawDeg: -10f);

            await SnapShotAsync("E09_MidAscent_North.png",
                new Vector3(-0.4f, 12.10f, -24.2f), new Vector3(-0.2f, 20.20f, -50.2f), 58f,
                playerPos: new Vector3(0.0f, 9.88f, -26.6f), playerYawDeg: 180f);
            await SnapShotAsync("E10_SanctuaryPlaza_NW.png",
                new Vector3(2.2f, 16.40f, -40.5f), new Vector3(0.0f, 15.80f, -59.5f), 60f,
                playerPos: new Vector3(0.8f, 14.52f, -43.2f), playerYawDeg: -162f);
            await SnapShotAsync("E11_SanctuaryPortal_South.png",
                new Vector3(0.0f, 16.25f, -41.4f), new Vector3(0.0f, 9.00f, -10.0f), 62f,
                playerPos: new Vector3(-1.2f, 14.52f, -39.6f), playerYawDeg: 0f);
            await SnapShotAsync("E12_BridgeApproach_N.png",
                new Vector3(36.8f, 5.45f, 58.2f), new Vector3(10.0f, 6.80f, 12.0f), 58f,
                playerPos: new Vector3(36.8f, 3.60f, 55.2f), playerYawDeg: 180f);

            SaveSingle1024("T01_Ref05_RiversideAngle.png", "T01_Ref05_1024.jpg");
            SaveSingle1024("T02_Ref10_TownOverview.png", "T02_Ref10_1024.jpg");
            SaveCompositePlate2x2("town_l2c_hero_plate_1024.jpg",
                "T01_Ref05_RiversideAngle.png", "T02_Ref10_TownOverview.png",
                "T08_Plaza_Fountain_GuildHall.png", "T10_SanctuaryArch_UpperTerrace.png");
            SaveCompositePlate2x2("town_l2c_plate_a_1024.jpg",
                "T01_Ref05_RiversideAngle.png", "T02_Ref10_TownOverview.png",
                "T08_Plaza_Fountain_GuildHall.png", "T10_SanctuaryArch_UpperTerrace.png");
            SaveCompositePlate2x2("town_l2c_plate_b_1024.jpg",
                "T09a_GuildHall_Exterior.png", "T09b_GuildHall_WalkInCutaway.png",
                "T04_QuayToPlaza_Stairs.png", "T05_PlazaToSanctuary_Ascent.png");
            SaveCompositePlate2x2("town_l2c_eye_plate_a_1024.jpg",
                "E01_QuayMarket_East.png", "E02_QuayHarbor_SE.png",
                "E03_QuayBridge_ESE.png", "E04_QuayStair_North.png");
            SaveCompositePlate2x2("town_l2c_eye_plate_b_1024.jpg",
                "E05_PlazaFountain_NE.png", "E06_PlazaMarket_West.png",
                "E07_GuildPortico_NW.png", "E08_MidTerrace_SW.png");
            SaveCompositePlate2x2("town_l2c_eye_plate_c_1024.jpg",
                "E09_MidAscent_North.png", "E10_SanctuaryPlaza_NW.png",
                "E11_SanctuaryPortal_South.png", "E12_BridgeApproach_N.png");

            await VerifyRiverMotionStripAsync();
            await VerifyFountainMotionStripAsync();
            await RunGpuBenchmark12Async();

            foreach (string keyFile in new[]
            {
                "T01_Ref05_1024.jpg", "T02_Ref10_1024.jpg",
                "town_l2c_hero_plate_1024.jpg", "town_l2c_plate_a_1024.jpg", "town_l2c_plate_b_1024.jpg",
                "town_l2c_eye_plate_a_1024.jpg", "town_l2c_eye_plate_b_1024.jpg", "town_l2c_eye_plate_c_1024.jpg",
                "T07_RiverMotionStrip_1024.jpg", "T11_FountainMotionStrip_1024.jpg"
            })
            {
                string src = Path.Combine(RenderOutDir, keyFile);
                if (File.Exists(src))
                    File.Copy(src, Path.Combine("/tmp", keyFile), overwrite: true);
            }
        }

        private void VerifyMaterialBindings()
        {
            int missing = 0;
            int totalSurfaces = 0;
            foreach (string layerName in new[] { "Layer2A_Skeleton", "Layer2B_Architecture", "Layer2C_Dressing" })
            {
                if (GetNodeOrNull(layerName) is not Node root) continue;
                foreach (MeshInstance3D mi in root.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh == null) continue;
                    for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                    {
                        totalSurfaces++;
                        Material? bound = mi.GetSurfaceOverrideMaterial(s) ?? mi.Mesh.SurfaceGetMaterial(s);
                        string slot = NormalizeSlotName(bound?.ResourceName ?? "");
                        if (!_materials.ContainsKey(slot))
                        {
                            missing++;
                            GD.PrintErr($"{Tag} MATERIAL_BIND missing slot='{bound?.ResourceName}' on {mi.GetPath()}");
                        }
                    }
                }
            }
            int l2cCount = GetNodeOrNull("Layer2C_Dressing")?.GetChildCount() ?? 0;
            bool allBaseSlotsLoaded = AllSlotMaterialNames.All(slot => _materials.ContainsKey(slot));
            bool ok = allBaseSlotsLoaded && missing == 0 && totalSurfaces > 0 && l2cCount > 0;
            GD.Print($"{Tag} MATERIAL_BIND_CHECK slots={_materials.Count}/{AllSlotMaterialNames.Length} surfaces={totalSurfaces} missing={missing} l2c_groups={l2cCount} {(ok ? "PASS" : "FAIL")}");
            Report($"MATERIAL_BIND_CHECK ({_materials.Count}/{AllSlotMaterialNames.Length} slots, missing={missing}, l2c_groups={l2cCount})", ok);
        }

        private void VerifyGroundingCheck()
        {
            var space = GetWorld3D()?.DirectSpaceState;
            if (space == null)
            {
                Report("GROUNDING_CHECK DirectSpaceState missing", false);
                return;
            }

            var structures = new List<(string Group, Node3D Node)>();
            foreach (string groupPath in new[]
            {
                "Layer2A_Skeleton/PavingPads",
                "Layer2A_Skeleton/RetainingWalls",
                "Layer2A_Skeleton/TerraceStairs",
                "Layer2A_Skeleton/BridgeAbutments",
                "Layer2A_Skeleton/CliffOutcrops",
            })
            {
                if (GetNodeOrNull<Node3D>(groupPath) is Node3D container)
                {
                    string grpName = container.Name.ToString();
                    foreach (Node3D child in container.GetChildren().OfType<Node3D>())
                        structures.Add((grpName, child));
                }
            }
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RiverBridge") is Node3D brNode)
                structures.Add(("RiverBridge", brNode));

            if (GetNodeOrNull<Node3D>("Layer2B_Architecture") is Node3D l2b)
            {
                foreach (Node3D child in l2b.GetChildren().OfType<Node3D>())
                {
                    if (string.Equals(child.Name.ToString(), "GuildHall_Roof", StringComparison.Ordinal))
                        continue;
                    structures.Add(("Layer2B_Architecture", child));
                }
            }

            foreach (string l2cGroupPath in new[]
            {
                "Layer2C_Dressing/MarketStalls",
                "Layer2C_Dressing/Banners",
                "Layer2C_Dressing/StreetLanterns",
                "Layer2C_Dressing/PlantersAndBenches",
                "Layer2C_Dressing/HarborQuay",
                "Layer2C_Dressing/TownTreesAndBushes",
            })
            {
                if (GetNodeOrNull<Node3D>(l2cGroupPath) is Node3D container)
                {
                    string grpName = container.Name.ToString();
                    foreach (Node3D child in container.GetChildren().OfType<Node3D>())
                    {
                        string cn = child.Name.ToString();
                        if (cn.StartsWith("Sailboat_", StringComparison.Ordinal)
                            || cn.StartsWith("QuayDock_", StringComparison.Ordinal)
                            || cn.StartsWith("Lilypad_", StringComparison.Ordinal))
                            continue;
                        structures.Add((grpName, child));
                    }
                }
            }

            int checkedNodes = 0;
            int totalRays = 0;
            int floating = 0;
            int pokes = 0;
            float worstGap = 0f;
            float worstPoke = 0f;

            foreach (var (group, node) in structures)
            {
                var selfRids = new Godot.Collections.Array<Rid>();
                var selfRidSet = new HashSet<Rid>();
                foreach (CollisionObject3D co in node.FindChildren("*", nameof(CollisionObject3D), true, false).OfType<CollisionObject3D>())
                {
                    Rid r = co.GetRid();
                    selfRids.Add(r);
                    selfRidSet.Add(r);
                }

                string nStr = node.Name.ToString();
                if (nStr.StartsWith("QuayRailing_", StringComparison.Ordinal)
                    && GetNodeOrNull<Node3D>("Layer2C_Dressing/HarborQuay") is Node3D harborNode)
                {
                    foreach (Node3D sib in harborNode.GetChildren().OfType<Node3D>())
                    {
                        if (sib != node && sib.Name.ToString().StartsWith("QuayRailing_", StringComparison.Ordinal))
                        {
                            foreach (CollisionObject3D co in sib.FindChildren("*", nameof(CollisionObject3D), true, false).OfType<CollisionObject3D>())
                                selfRids.Add(co.GetRid());
                        }
                    }
                }
                bool isL2B = string.Equals(group, "Layer2B_Architecture", StringComparison.Ordinal);
                bool isHouse = isL2B && node.Name.ToString().StartsWith("House_", StringComparison.Ordinal);
                bool isCantileverPole = nStr.StartsWith("Tree_", StringComparison.Ordinal)
                    || nStr.StartsWith("Banner_", StringComparison.Ordinal)
                    || nStr.StartsWith("StreetLantern_", StringComparison.Ordinal);
                Aabb localAabb = isHouse
                    ? ComputeBaseFootprintLocalAabb(node, maxLocalY: 0.65f)
                    : (isCantileverPole ? ComputeBaseFootprintLocalAabb(node, maxLocalY: 0.45f) : ComputeLocalMeshAabb(node));
                float meshMinY = float.MaxValue;
                float meshMaxY = float.MinValue;
                foreach (MeshInstance3D mi in node.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                {
                    if (mi.Mesh == null) continue;
                    Aabb wb = mi.GlobalTransform * mi.GetAabb();
                    meshMinY = MathF.Min(meshMinY, wb.Position.Y);
                    meshMaxY = MathF.Max(meshMaxY, wb.End.Y);
                }
                if (meshMinY == float.MaxValue) continue;
                checkedNodes++;

                float minX = localAabb.Position.X;
                float maxX = localAabb.End.X;
                float minZ = localAabb.Position.Z;
                float maxZ = localAabb.End.Z;
                float cx = 0.5f * (minX + maxX);
                float cz = 0.5f * (minZ + maxZ);
                float hx = 0.5f * (maxX - minX);
                float hz = 0.5f * (maxZ - minZ);

                var sampleLocalXz = new List<Vector2>();
                bool isBridge = string.Equals(group, "RiverBridge", StringComparison.Ordinal);
                bool isPad = string.Equals(group, "PavingPads", StringComparison.Ordinal);
                bool isDisc = isPad && node.Name.ToString().Contains("Disc", StringComparison.OrdinalIgnoreCase);
                bool isCurve = isPad && node.Name.ToString().Contains("Curve", StringComparison.OrdinalIgnoreCase);
                bool isCliff = string.Equals(group, "CliffOutcrops", StringComparison.Ordinal);
                bool isFountain = isL2B && node.Name.ToString().Contains("Fountain", StringComparison.OrdinalIgnoreCase);

                if (isBridge)
                {
                    foreach (float lz in new[] { -15.5f, -5.8f, 5.8f, 15.5f })
                        foreach (float lx in new[] { -2.4f, 0f, 2.4f })
                            sampleLocalXz.Add(new Vector2(lx, lz));
                }
                else if (isDisc || isFountain)
                {
                    sampleLocalXz.Add(new Vector2(cx, cz));
                    sampleLocalXz.Add(new Vector2(cx - 0.90f * hx, cz));
                    sampleLocalXz.Add(new Vector2(cx + 0.90f * hx, cz));
                    sampleLocalXz.Add(new Vector2(cx, cz - 0.90f * hz));
                    sampleLocalXz.Add(new Vector2(cx, cz + 0.90f * hz));
                    sampleLocalXz.Add(new Vector2(cx - 0.64f * hx, cz - 0.64f * hz));
                    sampleLocalXz.Add(new Vector2(cx + 0.64f * hx, cz - 0.64f * hz));
                    sampleLocalXz.Add(new Vector2(cx - 0.64f * hx, cz + 0.64f * hz));
                    sampleLocalXz.Add(new Vector2(cx + 0.64f * hx, cz + 0.64f * hz));
                }
                else if (isCliff)
                {
                    float[] cliffFracs = { -0.90f, -0.60f, -0.30f, 0f, 0.30f, 0.60f, 0.90f };
                    foreach (float fx in cliffFracs)
                        foreach (float fz in cliffFracs)
                            sampleLocalXz.Add(new Vector2(cx + fx * hx, cz + fz * hz));
                }
                else
                {
                    float ix = MathF.Min(0.18f, hx * 0.25f);
                    float iz = MathF.Min(0.18f, hz * 0.25f);
                    sampleLocalXz.Add(new Vector2(cx, cz));
                    sampleLocalXz.Add(new Vector2(minX + ix, minZ + iz));
                    sampleLocalXz.Add(new Vector2(maxX - ix, minZ + iz));
                    sampleLocalXz.Add(new Vector2(minX + ix, maxZ - iz));
                    sampleLocalXz.Add(new Vector2(maxX - ix, maxZ - iz));
                    sampleLocalXz.Add(new Vector2(cx, minZ + iz));
                    sampleLocalXz.Add(new Vector2(cx, maxZ - iz));
                    sampleLocalXz.Add(new Vector2(minX + ix, cz));
                    sampleLocalXz.Add(new Vector2(maxX - ix, cz));
                }

                int validSelfHits = 0;
                for (int sIdx = 0; sIdx < sampleLocalXz.Count; sIdx++)
                {
                    Vector3 worldPt = node.GlobalTransform * new Vector3(sampleLocalXz[sIdx].X, 0f, sampleLocalXz[sIdx].Y);
                    if ((isCliff || isCurve) && selfRidSet.Count > 0)
                    {
                        var qSelf = PhysicsRayQueryParameters3D.Create(
                            new Vector3(worldPt.X, meshMaxY + 1.0f, worldPt.Z),
                            new Vector3(worldPt.X, meshMinY - 1.0f, worldPt.Z),
                            WalkablePhysicsBit);
                        totalRays++;
                        var hSelf = space.IntersectRay(qSelf);
                        if (hSelf == null || hSelf.Count == 0 || !selfRidSet.Contains(hSelf["rid"].AsRid()))
                            continue;
                        validSelfHits++;
                    }

                    var qSup = PhysicsRayQueryParameters3D.Create(
                        new Vector3(worldPt.X, meshMaxY + 2.0f, worldPt.Z),
                        new Vector3(worldPt.X, -30.0f, worldPt.Z),
                        WalkablePhysicsBit,
                        selfRids);
                    totalRays++;
                    var hSup = space.IntersectRay(qSup);
                    if (hSup == null || hSup.Count == 0)
                    {
                        floating++;
                        GD.PrintErr($"{Tag} GROUNDING miss support {node.Name} at ({worldPt.X:F2},{worldPt.Z:F2})");
                        continue;
                    }

                    float supportHitY = hSup["position"].AsVector3().Y;
                    float gap = meshMinY - supportHitY;
                    if (gap > worstGap) worstGap = gap;
                    if (gap > 0.015f)
                    {
                        floating++;
                        GD.PrintErr($"{Tag} GROUNDING floating {node.Name} at ({worldPt.X:F2},{worldPt.Z:F2}): minY={meshMinY:F3} supY={supportHitY:F3} gap={gap:F3}m");
                    }
                    bool isNonSkirtedSurfaceProp = group is "MarketStalls" or "PlantersAndBenches" or "StreetLanterns" or "Banners"
                        || nStr.StartsWith("QuayRailing_", StringComparison.Ordinal);
                    if (isNonSkirtedSurfaceProp && gap < -0.020f)
                    {
                        pokes++;
                        if (-gap > worstPoke) worstPoke = -gap;
                        GD.PrintErr($"{Tag} GROUNDING sunk {node.Name} at ({worldPt.X:F2},{worldPt.Z:F2}): minY={meshMinY:F3} supY={supportHitY:F3} sink={-gap:F3}m");
                    }

                    // Anti-burial & multi-point house base-poke check against TerrainMesh (TerrainOnlyPhysicsBit)
                    if (isHouse || sIdx == 0)
                    {
                        var qTerr = PhysicsRayQueryParameters3D.Create(
                            new Vector3(worldPt.X, meshMaxY + 10.0f, worldPt.Z),
                            new Vector3(worldPt.X, meshMinY - 10.0f, worldPt.Z),
                            TerrainOnlyPhysicsBit);
                        totalRays++;
                        var hTerr = space.IntersectRay(qTerr);
                        if (hTerr != null && hTerr.Count > 0)
                        {
                            float terrY = hTerr["position"].AsVector3().Y;
                            if (sIdx == 0 && meshMaxY <= terrY + 0.05f)
                            {
                                floating++;
                                GD.PrintErr($"{Tag} GROUNDING buried {node.Name}: maxY={meshMaxY:F3} <= terrY+0.05={terrY + 0.05f:F3}");
                            }
                            if (isHouse)
                            {
                                float housePoke = terrY - meshMinY;
                                if (housePoke > worstPoke) worstPoke = housePoke;
                                if (housePoke > 0.002f)
                                {
                                    pokes++;
                                    GD.PrintErr($"{Tag} GROUNDING house_poke {node.Name} at ({worldPt.X:F2},{worldPt.Z:F2}): terrY={terrY:F3} minY={meshMinY:F3} poke={housePoke:F4}m");
                                }
                            }
                        }
                    }
                }

                if (isCliff && validSelfHits < 8)
                {
                    floating++;
                    GD.PrintErr($"{Tag} GROUNDING cliff {node.Name} had only {validSelfHits}/49 skirt hits (< 8)");
                }
                if (isCurve && validSelfHits < 5)
                {
                    floating++;
                    GD.PrintErr($"{Tag} GROUNDING curve pad {node.Name} had only {validSelfHits}/9 hits (< 5)");
                }

                // Bridge N/S abutment deck-to-approach lip check via physics raycasts
                if (isBridge && selfRids.Count > 0)
                {
                    foreach (float sign in new[] { -1f, 1f })
                    {
                        Vector3 deckPt = node.GlobalTransform * new Vector3(0f, 0f, sign * 17.95f);
                        Vector3 appPt = node.GlobalTransform * new Vector3(0f, 0f, sign * 18.12f);
                        var qDeck = PhysicsRayQueryParameters3D.Create(
                            new Vector3(deckPt.X, meshMaxY + 2.0f, deckPt.Z),
                            new Vector3(deckPt.X, -10.0f, deckPt.Z),
                            WalkablePhysicsBit);
                        var qApp = PhysicsRayQueryParameters3D.Create(
                            new Vector3(appPt.X, meshMaxY + 2.0f, appPt.Z),
                            new Vector3(appPt.X, -10.0f, appPt.Z),
                            WalkablePhysicsBit,
                            selfRids);
                        totalRays += 2;
                        var hDeck = space.IntersectRay(qDeck);
                        var hApp = space.IntersectRay(qApp);
                        if (hApp == null || hApp.Count == 0 || hDeck == null || hDeck.Count == 0)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING bridge abutment miss at side={(sign < 0 ? "N" : "S")}");
                        }
                        else
                        {
                            float bridgeDeckY = hDeck["position"].AsVector3().Y;
                            float appY = hApp["position"].AsVector3().Y;
                            float lipGap = MathF.Abs(bridgeDeckY - appY);
                            if (lipGap > worstGap) worstGap = lipGap;
                            if (lipGap > 0.015f)
                            {
                                floating++;
                                GD.PrintErr($"{Tag} GROUNDING bridge abutment lip side={(sign < 0 ? "N" : "S")}: deck={bridgeDeckY:F3} app={appY:F3} diff={lipGap:F3}");
                            }
                        }
                    }
                }

                // Walkable PavingPad 7x7 terrain poke-through check (TerrainOnlyPhysicsBit)
                if (isPad)
                {
                    float[] gridFracs = { -0.99f, -0.66f, -0.33f, 0f, 0.33f, 0.66f, 0.99f };
                    int validCurvePokeHits = 0;
                    foreach (float fx in gridFracs)
                    {
                        foreach (float fz in gridFracs)
                        {
                            if (isDisc && MathF.Sqrt(fx * fx + fz * fz) > 0.98f) continue;
                            Vector3 wp = node.GlobalTransform * new Vector3(cx + fx * hx, 0f, cz + fz * hz);
                            if (isCurve && selfRidSet.Count > 0)
                            {
                                var qCurveSelf = PhysicsRayQueryParameters3D.Create(
                                    new Vector3(wp.X, meshMaxY + 1.0f, wp.Z),
                                    new Vector3(wp.X, meshMinY - 1.0f, wp.Z),
                                    WalkablePhysicsBit);
                                totalRays++;
                                var hCS = space.IntersectRay(qCurveSelf);
                                if (hCS == null || hCS.Count == 0 || !selfRidSet.Contains(hCS["rid"].AsRid()))
                                    continue;
                                validCurvePokeHits++;
                            }
                            var qPoke = PhysicsRayQueryParameters3D.Create(
                                new Vector3(wp.X, meshMaxY + 10.0f, wp.Z),
                                new Vector3(wp.X, meshMinY - 10.0f, wp.Z),
                                TerrainOnlyPhysicsBit);
                            totalRays++;
                            var hPoke = space.IntersectRay(qPoke);
                            if (hPoke != null && hPoke.Count > 0)
                            {
                                float terrY = hPoke["position"].AsVector3().Y;
                                float poke = terrY - meshMaxY;
                                if (poke > worstPoke) worstPoke = poke;
                                if (poke > 0.002f)
                                {
                                    pokes++;
                                    GD.PrintErr($"{Tag} GROUNDING poke {node.Name} at ({wp.X:F2},{wp.Z:F2}): terrY={terrY:F3} padTop={meshMaxY:F3} poke={poke:F4}m");
                                }
                            }
                        }
                    }
                    if (isCurve && validCurvePokeHits < 12)
                    {
                        floating++;
                        GD.PrintErr($"{Tag} GROUNDING curve pad {node.Name} poke scan had only {validCurvePokeHits}/49 self hits (< 12)");
                    }
                }
            }

            // Genuine retaining-wall front-face terrain bleed probe (dynamic lowerFloorY vs TerrainOnlyPhysicsBit at niche lz=+0.42f)
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RetainingWalls") is Node3D retWalls)
            {
                foreach (Node3D w in retWalls.GetChildren().OfType<Node3D>())
                {
                    string wn = w.Name.ToString();
                    if (!(wn.StartsWith("LowerWall_", StringComparison.Ordinal)
                        || wn.StartsWith("MidWall_", StringComparison.Ordinal)
                        || wn.StartsWith("SancWall_", StringComparison.Ordinal))
                        || wn.Contains("_Ret", StringComparison.Ordinal))
                        continue;

                    var wallRids = new Godot.Collections.Array<Rid>();
                    foreach (CollisionObject3D co in w.FindChildren("*", nameof(CollisionObject3D), true, false).OfType<CollisionObject3D>())
                        wallRids.Add(co.GetRid());

                    float wMaxY = (w.GlobalTransform * ComputeLocalMeshAabb(w)).End.Y;
                    foreach (float lx in new[] { -3.2f, -1.6f, 0f, 1.6f, 3.2f })
                    {
                        Vector3 refPt = w.GlobalTransform * new Vector3(lx, 0f, 1.50f);
                        Vector3 nichePt = w.GlobalTransform * new Vector3(lx, 0f, 0.42f);
                        var qLowerRef = PhysicsRayQueryParameters3D.Create(
                            new Vector3(refPt.X, wMaxY + 2.0f, refPt.Z),
                            new Vector3(refPt.X, -10.0f, refPt.Z),
                            WalkablePhysicsBit,
                            wallRids);
                        var qWallNiche = PhysicsRayQueryParameters3D.Create(
                            new Vector3(nichePt.X, wMaxY + 2.0f, nichePt.Z),
                            new Vector3(nichePt.X, -10.0f, nichePt.Z),
                            TerrainOnlyPhysicsBit);
                        totalRays += 2;
                        var hRef = space.IntersectRay(qLowerRef);
                        var hNiche = space.IntersectRay(qWallNiche);
                        if (hRef != null && hRef.Count > 0 && hNiche != null && hNiche.Count > 0)
                        {
                            float lowerFloorY = hRef["position"].AsVector3().Y;
                            float terrAtNicheY = hNiche["position"].AsVector3().Y;
                            float bleed = terrAtNicheY - lowerFloorY;
                            if (bleed > worstPoke) worstPoke = bleed;
                            if (bleed > 0.02f)
                            {
                                pokes++;
                                GD.PrintErr($"{Tag} GROUNDING wall_niche_bleed {wn} lx={lx:F1}: terrY={terrAtNicheY:F3} lowerFloorY={lowerFloorY:F3} bleed={bleed:F3}m");
                            }
                        }
                    }
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2B_Architecture/GuildHall_Body") is Node3D gBody
                && GetNodeOrNull<Node3D>("Layer2B_Architecture/GuildHall_Roof") is Node3D gRoof)
            {
                checkedNodes++;
                float bodyMinY = float.MaxValue;
                foreach (MeshInstance3D mi in gBody.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    if (mi.Mesh != null) bodyMinY = MathF.Min(bodyMinY, (mi.GlobalTransform * mi.GetAabb()).Position.Y);
                float roofMinY = float.MaxValue;
                foreach (MeshInstance3D mi in gRoof.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    if (mi.Mesh != null) roofMinY = MathF.Min(roofMinY, (mi.GlobalTransform * mi.GetAabb()).Position.Y);
                float dx = gRoof.GlobalPosition.X - gBody.GlobalPosition.X;
                float dz = gRoof.GlobalPosition.Z - gBody.GlobalPosition.Z;
                float distXz = MathF.Sqrt(dx * dx + dz * dz);
                float relMinY = roofMinY - bodyMinY;
                if (distXz > 0.01f || relMinY < 3.31f || relMinY > 3.90f)
                {
                    floating++;
                    GD.PrintErr($"{Tag} GROUNDING GuildHall_Roof misaligned: distXZ={distXz:F3}m relMinY={relMinY:F3}m (expected 3.31..3.90m)");
                }
            }

            // Dedicated checks for HarborQuay docks/boats/lilypads and DistantBackdrop windmills/hills
            int harborChecks = 0;
            if (GetNodeOrNull<Node3D>("Layer2C_Dressing/HarborQuay") is Node3D harbor)
            {
                foreach (Node3D child in harbor.GetChildren().OfType<Node3D>())
                {
                    string cn = child.Name.ToString();
                    Aabb lb = ComputeLocalMeshAabb(child);
                    Aabb wb = child.GlobalTransform * lb;
                    if (cn.StartsWith("QuayDock_", StringComparison.Ordinal))
                    {
                        harborChecks++;
                        checkedNodes++;
                        var selfRids = new Godot.Collections.Array<Rid>();
                        foreach (CollisionObject3D co in child.FindChildren("*", nameof(CollisionObject3D), true, false).OfType<CollisionObject3D>())
                            selfRids.Add(co.GetRid());
                        Vector3 outerPiling = child.GlobalTransform * new Vector3(0f, 0f, 2.90f);
                        var qBed = PhysicsRayQueryParameters3D.Create(
                            new Vector3(outerPiling.X, 4.0f, outerPiling.Z),
                            new Vector3(outerPiling.X, -10.0f, outerPiling.Z),
                            TerrainOnlyPhysicsBit, selfRids);
                        totalRays++;
                        var hBed = space.IntersectRay(qBed);
                        if (hBed == null || hBed.Count == 0)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING dock {cn} missed riverbed");
                        }
                        else
                        {
                            float bedY = hBed["position"].AsVector3().Y;
                            if (wb.Position.Y > bedY + 0.05f)
                            {
                                floating++;
                                GD.PrintErr($"{Tag} GROUNDING dock {cn} pilings floating: minY={wb.Position.Y:F3} bedY={bedY:F3}");
                            }
                        }
                    }
                    else if (cn.StartsWith("Sailboat_", StringComparison.Ordinal))
                    {
                        harborChecks++;
                        checkedNodes++;
                        if (MathF.Abs(wb.Position.Y - (-0.38f)) > 0.08f || wb.End.Y < 4.5f)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING sailboat {cn} bad waterline minY={wb.Position.Y:F3} maxY={wb.End.Y:F3}");
                        }
                    }
                    else if (cn.StartsWith("Lilypad_", StringComparison.Ordinal))
                    {
                        harborChecks++;
                        checkedNodes++;
                        if (MathF.Abs(wb.Position.Y - 0.01f) > 0.04f)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING lilypad {cn} bad water Y={wb.Position.Y:F3}");
                        }
                    }
                }
            }
            if (GetNodeOrNull<Node3D>("Layer2C_Dressing/DistantBackdrop") is Node3D backdrop)
            {
                bool hasHills = false;
                foreach (Node3D child in backdrop.GetChildren().OfType<Node3D>())
                {
                    string cn = child.Name.ToString();
                    if (cn.StartsWith("DistantHills", StringComparison.Ordinal))
                    {
                        hasHills = true;
                        checkedNodes++;
                        if (MathF.Abs(child.GlobalPosition.Y) > 0.05f)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING DistantHills Y={child.GlobalPosition.Y:F3} != 0");
                        }
                    }
                    else if (cn.StartsWith("Windmill_", StringComparison.Ordinal))
                    {
                        checkedNodes++;
                        Aabb wb = child.GlobalTransform * ComputeLocalMeshAabb(child);
                        var wmPts = new List<(float, float)> { (0f, 0f) };
                        for (int k = 0; k < 8; k++)
                        {
                            float ang = k * MathF.PI * 0.25f;
                            wmPts.Add((3.38f * MathF.Cos(ang), 3.38f * MathF.Sin(ang)));
                        }
                        foreach (var (lx, lz) in wmPts)
                        {
                            Vector3 wp = child.GlobalTransform * new Vector3(lx, 0f, lz);
                            var qTerr = PhysicsRayQueryParameters3D.Create(new Vector3(wp.X, wb.End.Y + 5f, wp.Z), new Vector3(wp.X, -10f, wp.Z), TerrainOnlyPhysicsBit);
                            totalRays++;
                            var hTerr = space.IntersectRay(qTerr);
                            if (hTerr == null || hTerr.Count == 0)
                            {
                                floating++;
                                GD.PrintErr($"{Tag} GROUNDING {cn} missed TerrainMesh at ({wp.X:F1},{wp.Z:F1})");
                            }
                            else
                            {
                                float ty = hTerr["position"].AsVector3().Y;
                                if (wb.Position.Y > ty + 0.02f)
                                {
                                    floating++;
                                    GD.PrintErr($"{Tag} GROUNDING {cn} skirt gap minY={wb.Position.Y:F3} terrY={ty:F3}");
                                }
                            }
                        }
                    }
                    else if (cn.StartsWith("Waterfall_", StringComparison.Ordinal))
                    {
                        checkedNodes++;
                        Aabb wb = child.GlobalTransform * ComputeLocalMeshAabb(child);
                        if (child.GlobalPosition.Y > -2.30f || wb.Position.Y > -2.20f || wb.End.Y < 15.0f)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING {cn} not buried/tall gorge: posY={child.GlobalPosition.Y:F3} minY={wb.Position.Y:F3} maxY={wb.End.Y:F3}");
                        }
                        var qWfTerr = PhysicsRayQueryParameters3D.Create(
                            new Vector3(child.GlobalPosition.X, wb.End.Y + 5f, child.GlobalPosition.Z),
                            new Vector3(child.GlobalPosition.X, -10f, child.GlobalPosition.Z),
                            TerrainOnlyPhysicsBit);
                        totalRays++;
                        var hWfTerr = space.IntersectRay(qWfTerr);
                        if (hWfTerr == null || hWfTerr.Count == 0 || wb.Position.Y > hWfTerr["position"].AsVector3().Y)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING {cn} not grounded on terrain/riverbed");
                        }
                    }
                }
                if (!hasHills)
                {
                    floating++;
                    GD.PrintErr($"{Tag} GROUNDING DistantHills missing");
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2C_Dressing/SanctuaryCourtyard") is Node3D courtyardNode)
            {
                checkedNodes++;
                Aabb wb = courtyardNode.GlobalTransform * ComputeLocalMeshAabb(courtyardNode);
                var courtRids = new Godot.Collections.Array<Rid>();
                foreach (CollisionObject3D co in courtyardNode.FindChildren("*", nameof(CollisionObject3D), true, false).OfType<CollisionObject3D>())
                    courtRids.Add(co.GetRid());
                foreach (var (cx, cz) in new[] { (0f, -59.5f), (-5f, -56f), (5f, -56f), (-5f, -63.5f), (5f, -63.5f) })
                {
                    var qTerr = PhysicsRayQueryParameters3D.Create(new Vector3(cx, wb.End.Y + 5f, cz), new Vector3(cx, -10f, cz), TerrainOnlyPhysicsBit);
                    totalRays++;
                    var hTerr = space.IntersectRay(qTerr);
                    if (hTerr == null || hTerr.Count == 0)
                    {
                        floating++;
                        GD.PrintErr($"{Tag} GROUNDING SanctuaryCourtyard missed TerrainMesh at ({cx:F1},{cz:F1})");
                    }
                    else
                    {
                        float ty = hTerr["position"].AsVector3().Y;
                        if (wb.Position.Y > ty + 0.01f || wb.End.Y <= ty + 0.05f)
                        {
                            floating++;
                            GD.PrintErr($"{Tag} GROUNDING SanctuaryCourtyard bad burial at ({cx:F1},{cz:F1}): minY={wb.Position.Y:F3} maxY={wb.End.Y:F3} terrY={ty:F3}");
                        }
                    }
                }
                var qPad = PhysicsRayQueryParameters3D.Create(new Vector3(0f, wb.End.Y + 2f, -55.05f), new Vector3(0f, -10f, -55.05f), WalkablePhysicsBit, courtRids);
                totalRays++;
                var hPad = space.IntersectRay(qPad);
                if (hPad == null || hPad.Count == 0 || MathF.Abs(hPad["position"].AsVector3().Y - 14.50f) > 0.015f)
                {
                    floating++;
                    GD.PrintErr($"{Tag} GROUNDING SanctuaryCourtyard front apron not seated on SanctuaryPad_Main (14.50m)");
                }
            }
            else
            {
                floating++;
                GD.PrintErr($"{Tag} GROUNDING SanctuaryCourtyard missing");
            }

            bool pass = floating == 0 && pokes == 0 && checkedNodes >= 100 && harborChecks >= 8;
            GD.Print($"{Tag} GROUNDING_CHECK total={checkedNodes} harbor={harborChecks} rays={totalRays} floating={floating} pokes={pokes} max_gap={worstGap:F3}m max_poke={worstPoke:F3}m {(pass ? "PASS" : "FAIL")}");
            Report($"GROUNDING_CHECK total={checkedNodes} rays={totalRays} floating={floating} pokes={pokes}", pass);
        }

        private void VerifyLayer2BClearances()
        {
            if (GetNodeOrNull<Node3D>("Layer2B_Architecture") is not Node3D l2b)
            {
                Report("CLEARANCE_CHECK Layer2B_Architecture missing", false);
                return;
            }

            static (float MinX, float MaxX, float MinZ, float MaxZ) WorldXz(Node3D node, Aabb localBox)
            {
                Aabb wb = node.GlobalTransform * localBox;
                return (wb.Position.X, wb.End.X, wb.Position.Z, wb.End.Z);
            }

            static float Overlap2D((float MinX, float MaxX, float MinZ, float MaxZ) a, (float MinX, float MaxX, float MinZ, float MaxZ) b)
            {
                float ox = MathF.Min(a.MaxX, b.MaxX) - MathF.Max(a.MinX, b.MinX);
                float oz = MathF.Min(a.MaxZ, b.MaxZ) - MathF.Max(a.MinZ, b.MinZ);
                return (ox > 0.01f && oz > 0.01f) ? MathF.Min(ox, oz) : 0f;
            }

            static float OverlapObb3D(Node3D nodeA, Aabb localA, Node3D nodeB, Aabb localB)
            {
                Aabb wa = nodeA.GlobalTransform * localA;
                Aabb wb = nodeB.GlobalTransform * localB;
                float oy = MathF.Min(wa.End.Y, wb.End.Y) - MathF.Max(wa.Position.Y, wb.Position.Y);
                if (oy <= 0.02f) return 0f;

                static Vector2[] GetCornersXz(Node3D n, Aabb lb)
                {
                    Vector3 c = lb.GetCenter();
                    Vector3 h = lb.Size * 0.5f;
                    Vector3[] pts =
                    {
                        n.GlobalTransform * new Vector3(c.X - h.X, c.Y, c.Z - h.Z),
                        n.GlobalTransform * new Vector3(c.X + h.X, c.Y, c.Z - h.Z),
                        n.GlobalTransform * new Vector3(c.X + h.X, c.Y, c.Z + h.Z),
                        n.GlobalTransform * new Vector3(c.X - h.X, c.Y, c.Z + h.Z),
                    };
                    return new[]
                    {
                        new Vector2(pts[0].X, pts[0].Z),
                        new Vector2(pts[1].X, pts[1].Z),
                        new Vector2(pts[2].X, pts[2].Z),
                        new Vector2(pts[3].X, pts[3].Z),
                    };
                }

                Vector2[] ca = GetCornersXz(nodeA, localA);
                Vector2[] cb = GetCornersXz(nodeB, localB);
                Vector2[] axes =
                {
                    (ca[1] - ca[0]).Normalized(),
                    (ca[3] - ca[0]).Normalized(),
                    (cb[1] - cb[0]).Normalized(),
                    (cb[3] - cb[0]).Normalized(),
                };
                float minPen = float.MaxValue;
                foreach (Vector2 ax in axes)
                {
                    if (ax.LengthSquared() < 1e-6f) continue;
                    float minA = float.MaxValue, maxA = float.MinValue;
                    float minB = float.MaxValue, maxB = float.MinValue;
                    for (int k = 0; k < 4; k++)
                    {
                        float pa = ca[k].Dot(ax);
                        float pb = cb[k].Dot(ax);
                        if (pa < minA) minA = pa;
                        if (pa > maxA) maxA = pa;
                        if (pb < minB) minB = pb;
                        if (pb > maxB) maxB = pb;
                    }
                    float pen = MathF.Min(maxA, maxB) - MathF.Max(minA, minB);
                    if (pen <= 0.01f) return 0f;
                    if (pen < minPen) minPen = pen;
                }
                return MathF.Min(minPen, oy);
            }

            var buildings = new List<(string Name, Node3D Node, Aabb BaseLocal, (float MinX, float MaxX, float MinZ, float MaxZ) BaseXz, (float MinX, float MaxX, float MinZ, float MaxZ) FullXz)>();
            foreach (Node3D child in l2b.GetChildren().OfType<Node3D>())
            {
                string cname = child.Name.ToString();
                if (string.Equals(cname, "GuildHall_Roof", StringComparison.Ordinal))
                    continue;
                Aabb baseLocal = ComputeBaseFootprintLocalAabb(child, 0.85f);
                var baseXz = WorldXz(child, baseLocal);
                var fullXz = WorldXz(child, ComputeLocalMeshAabb(child));
                if (string.Equals(cname, "GuildHall_Body", StringComparison.Ordinal)
                    && l2b.GetNodeOrNull<Node3D>("GuildHall_Roof") is Node3D roof)
                {
                    var roofXz = WorldXz(roof, ComputeLocalMeshAabb(roof));
                    fullXz = (
                        MathF.Min(fullXz.MinX, roofXz.MinX),
                        MathF.Max(fullXz.MaxX, roofXz.MaxX),
                        MathF.Min(fullXz.MinZ, roofXz.MinZ),
                        MathF.Max(fullXz.MaxZ, roofXz.MaxZ));
                    cname = "GuildHall";
                }
                buildings.Add((cname, child, baseLocal, baseXz, fullXz));
            }

            int overlaps = 0;
            for (int i = 0; i < buildings.Count; i++)
            {
                for (int j = i + 1; j < buildings.Count; j++)
                {
                    float ov = Overlap2D(buildings[i].FullXz, buildings[j].FullXz);
                    if (ov > 0.02f)
                    {
                        overlaps++;
                        GD.PrintErr($"{Tag} CLEARANCE_CHECK building_overlap {buildings[i].Name} vs {buildings[j].Name}: {ov:F3}m");
                    }
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/TerraceStairs") is Node3D stairs)
            {
                foreach (Node3D st in stairs.GetChildren().OfType<Node3D>())
                {
                    var stXz = WorldXz(st, ComputeLocalMeshAabb(st));
                    foreach (var b in buildings)
                    {
                        float ov = Overlap2D(b.FullXz, stXz);
                        if (ov > 0.02f)
                        {
                            overlaps++;
                            GD.PrintErr($"{Tag} CLEARANCE_CHECK stair_overlap {b.Name} vs {st.Name}: {ov:F3}m");
                        }
                    }
                }
            }

            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RetainingWalls") is Node3D walls)
            {
                foreach (Node3D w in walls.GetChildren().OfType<Node3D>())
                {
                    foreach (var b in buildings)
                    {
                        float minWy = (b.Node.GlobalTransform * b.BaseLocal).Position.Y;
                        Aabb? wSlice = null;
                        Transform3D invW = w.GlobalTransform.AffineInverse();
                        foreach (MeshInstance3D mi in w.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                        {
                            if (mi.Mesh == null) continue;
                            Transform3D rel = invW * mi.GlobalTransform;
                            for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                            {
                                var arr = mi.Mesh.SurfaceGetArrays(s);
                                if (arr.Count <= (int)Mesh.ArrayType.Vertex) continue;
                                foreach (Vector3 v in arr[(int)Mesh.ArrayType.Vertex].AsVector3Array())
                                {
                                    Vector3 wv = w.GlobalTransform * (rel * v);
                                    if (wv.Y >= minWy - 0.02f)
                                    {
                                        Vector3 lv = rel * v;
                                        wSlice = wSlice is Aabb wb ? wb.Expand(lv) : new Aabb(lv, Vector3.Zero);
                                    }
                                }
                            }
                        }
                        if (wSlice is not Aabb wLocal) continue;
                        float ov = OverlapObb3D(b.Node, b.BaseLocal, w, wLocal);
                        if (ov > 0.02f)
                        {
                            overlaps++;
                            GD.PrintErr($"{Tag} CLEARANCE_CHECK wall_overlap {b.Name} vs {w.Name}: {ov:F3}m");
                        }
                    }
                }
            }

            bool ok = overlaps == 0 && buildings.Count == 24;
            GD.Print($"{Tag} CLEARANCE_CHECK buildings={buildings.Count} overlaps={overlaps} {(ok ? "PASS" : "FAIL")}");
            Report($"CLEARANCE_CHECK buildings={buildings.Count}/24 overlaps={overlaps}", ok);
        }

        private void VerifyFoliageClearance()
        {
            if (GetNodeOrNull<Node3D>("Layer2C_Dressing/TownTreesAndBushes") is not Node3D flora)
            {
                Report("VerifyFoliageClearance TownTreesAndBushes missing", false);
                return;
            }

            float minTreeLeafRelY = float.MaxValue;
            float maxTrunkRad = 0f;
            int checkedTrees = 0;
            float maxBushRelY = 0f;
            float maxBushColH = 0f;
            int checkedBushes = 0;

            foreach (Node3D child in flora.GetChildren().OfType<Node3D>())
            {
                string cname = child.Name.ToString();
                if (cname.StartsWith("Tree_", StringComparison.Ordinal))
                {
                    checkedTrees++;
                    if (child.FindChild("LeafCards", true, false) is MeshInstance3D leafMi && leafMi.Mesh != null)
                    {
                        Aabb wb = leafMi.GlobalTransform * leafMi.GetAabb();
                        float relY = wb.Position.Y - child.GlobalPosition.Y;
                        if (relY < minTreeLeafRelY) minTreeLeafRelY = relY;
                        if (relY < 5.00f)
                            GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {cname}.LeafCards rel_min_y={relY:F3}m < 5.00m");
                    }
                    else
                    {
                        Report($"VerifyFoliageClearance missing LeafCards on {cname}", false);
                    }

                    if (child.FindChild("Col_Trunk", true, false) is StaticBody3D trunkCol
                        && trunkCol.GetChildren().OfType<CollisionShape3D>().FirstOrDefault()?.Shape is CylinderShape3D cyl)
                    {
                        float worldR = cyl.Radius * MathF.Max(child.Scale.X, child.Scale.Z);
                        if (worldR > maxTrunkRad) maxTrunkRad = worldR;
                        if (worldR > 0.95f)
                            GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {cname}.Col_Trunk radius={worldR:F3}m > 0.95m");
                    }
                    else
                    {
                        Report($"VerifyFoliageClearance missing Col_Trunk on {cname}", false);
                    }

                    // Scan actual mat_bark root-flare mesh vertices (local_y < 0.30m) against <= 0.95m
                    Transform3D invTree = child.GlobalTransform.AffineInverse();
                    foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    {
                        if (mi.Mesh == null) continue;
                        Transform3D relTree = invTree * mi.GlobalTransform;
                        for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                        {
                            Material? mat = mi.GetSurfaceOverrideMaterial(s) ?? mi.Mesh.SurfaceGetMaterial(s);
                            if (!string.Equals(NormalizeSlotName(mat?.ResourceName ?? ""), "mat_bark", StringComparison.Ordinal))
                                continue;
                            var arr = mi.Mesh.SurfaceGetArrays(s);
                            if (arr.Count <= (int)Mesh.ArrayType.Vertex) continue;
                            foreach (Vector3 v in arr[(int)Mesh.ArrayType.Vertex].AsVector3Array())
                            {
                                Vector3 localV = relTree * v;
                                if (localV.Y < 0.30f)
                                {
                                    float worldR = MathF.Sqrt(localV.X * localV.X * child.Scale.X * child.Scale.X
                                        + localV.Z * localV.Z * child.Scale.Z * child.Scale.Z);
                                    if (worldR > maxTrunkRad) maxTrunkRad = worldR;
                                    if (worldR > 0.95f)
                                        GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {cname}.mat_bark root-flare radius={worldR:F3}m > 0.95m");
                                }
                            }
                        }
                    }
                }
                else if (cname.StartsWith("Bush_", StringComparison.Ordinal))
                {
                    checkedBushes++;
                    foreach (MeshInstance3D mi in child.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    {
                        if (mi.Mesh == null) continue;
                        Aabb wb = mi.GlobalTransform * mi.GetAabb();
                        float relMaxY = wb.End.Y - child.GlobalPosition.Y;
                        if (relMaxY > maxBushRelY) maxBushRelY = relMaxY;
                        if (relMaxY > 0.65f)
                            GD.PrintErr($"{Tag} FOLIAGE_CLEARANCE {cname}.{mi.Name} rel_max_y={relMaxY:F3}m > 0.65m");
                    }
                    if (child.FindChild("Col_Bush", true, false) is StaticBody3D bushCol
                        && bushCol.GetChildren().OfType<CollisionShape3D>().FirstOrDefault()?.Shape is CylinderShape3D bcyl)
                    {
                        float worldH = bcyl.Height * child.Scale.Y;
                        if (worldH > maxBushColH) maxBushColH = worldH;
                    }
                }
            }

            bool pass = checkedTrees >= 20
                && checkedBushes >= 15
                && minTreeLeafRelY >= 5.00f
                && maxTrunkRad > 0f && maxTrunkRad <= 0.95f
                && maxBushRelY <= 0.65f
                && maxBushColH <= 0.65f;
            GD.Print($"{Tag} VerifyFoliageClearance trees={checkedTrees} leaf_min_y={minTreeLeafRelY:F3}m trunk_r={maxTrunkRad:F2}m bushes={checkedBushes} bush_max_y={maxBushRelY:F3}m col_bush_h={maxBushColH:F2}m {(pass ? "PASS" : "FAIL")}");
            Report($"VerifyFoliageClearance (trees={checkedTrees}, leaf_min_y={minTreeLeafRelY:F2}m >= 5.0m, trunk_r={maxTrunkRad:F2}m <= 0.95m, bushes={checkedBushes}, bush_max_y={maxBushRelY:F2}m <= 0.65m)", pass);
        }

        private void VerifyLayer2CClearances()
        {
            if (GetNodeOrNull<Node3D>("Layer2C_Dressing") is not Node3D l2c)
            {
                Report("L2C_CLEARANCE Layer2C_Dressing missing", false);
                return;
            }

            var props = new List<(string Name, Node3D Node, Aabb LocalFootprint, Aabb FullLocal)>();
            foreach (string grpName in new[] { "MarketStalls", "Banners", "StreetLanterns", "PlantersAndBenches", "HarborQuay", "TownTreesAndBushes" })
            {
                if (l2c.GetNodeOrNull<Node3D>(grpName) is not Node3D grp) continue;
                foreach (Node3D child in grp.GetChildren().OfType<Node3D>())
                {
                    string cn = child.Name.ToString();
                    if (cn.StartsWith("FallenPetals_", StringComparison.Ordinal)
                        || cn.StartsWith("Lilypad_", StringComparison.Ordinal))
                        continue;
                    Aabb fullLocal = ComputeLocalMeshAabb(child);
                    Aabb fp = (cn.StartsWith("Tree_", StringComparison.Ordinal)
                        || cn.StartsWith("Banner_", StringComparison.Ordinal)
                        || cn.StartsWith("StreetLantern_", StringComparison.Ordinal))
                        ? ComputeBaseFootprintLocalAabb(child, 0.85f)
                        : fullLocal;
                    props.Add((cn, child, fp, fullLocal));
                }
            }

            static Vector3[] SampleLocalBoxPoints(Node3D node, Aabb localBox)
            {
                Vector3 p = localBox.Position;
                Vector3 e = localBox.End;
                Vector3 c = localBox.GetCenter();
                Vector3[] lp =
                {
                    c,
                    new Vector3(p.X, p.Y, p.Z), new Vector3(e.X, p.Y, p.Z),
                    new Vector3(p.X, p.Y, e.Z), new Vector3(e.X, p.Y, e.Z),
                    new Vector3(p.X, e.Y, p.Z), new Vector3(e.X, e.Y, p.Z),
                    new Vector3(p.X, e.Y, e.Z), new Vector3(e.X, e.Y, e.Z),
                    new Vector3(c.X, p.Y, p.Z), new Vector3(c.X, p.Y, e.Z),
                    new Vector3(p.X, p.Y, c.Z), new Vector3(e.X, p.Y, c.Z),
                };
                var wp = new Vector3[lp.Length];
                for (int i = 0; i < lp.Length; i++)
                    wp[i] = node.GlobalTransform * lp[i];
                return wp;
            }

            static bool BoxOverlapXz(Aabb a, Aabb b)
            {
                float ox = MathF.Min(a.End.X, b.End.X) - MathF.Max(a.Position.X, b.Position.X);
                float oz = MathF.Min(a.End.Z, b.End.Z) - MathF.Max(a.Position.Z, b.Position.Z);
                float oy = MathF.Min(a.End.Y, b.End.Y) - MathF.Max(a.Position.Y, b.Position.Y);
                return ox > 0.02f && oz > 0.02f && oy > 0.02f;
            }

            static float ObbOverlap3D(Node3D nodeA, Aabb localA, Node3D nodeB, Aabb localB)
            {
                Aabb wa = nodeA.GlobalTransform * localA;
                Aabb wb = nodeB.GlobalTransform * localB;
                float oy = MathF.Min(wa.End.Y, wb.End.Y) - MathF.Max(wa.Position.Y, wb.Position.Y);
                if (oy <= 0.02f) return 0f;
                Vector2[] GetCorners(Node3D n, Aabb lb)
                {
                    Vector3 c = lb.GetCenter();
                    Vector3 h = lb.Size * 0.5f;
                    Vector3[] pts =
                    {
                        n.GlobalTransform * new Vector3(c.X - h.X, c.Y, c.Z - h.Z),
                        n.GlobalTransform * new Vector3(c.X + h.X, c.Y, c.Z - h.Z),
                        n.GlobalTransform * new Vector3(c.X + h.X, c.Y, c.Z + h.Z),
                        n.GlobalTransform * new Vector3(c.X - h.X, c.Y, c.Z + h.Z),
                    };
                    return new[] { new Vector2(pts[0].X, pts[0].Z), new Vector2(pts[1].X, pts[1].Z), new Vector2(pts[2].X, pts[2].Z), new Vector2(pts[3].X, pts[3].Z) };
                }
                Vector2[] ca = GetCorners(nodeA, localA);
                Vector2[] cb = GetCorners(nodeB, localB);
                Vector2[] axes = { (ca[1] - ca[0]).Normalized(), (ca[3] - ca[0]).Normalized(), (cb[1] - cb[0]).Normalized(), (cb[3] - cb[0]).Normalized() };
                float minPen = float.MaxValue;
                foreach (Vector2 ax in axes)
                {
                    if (ax.LengthSquared() < 1e-6f) continue;
                    float minA = float.MaxValue, maxA = float.MinValue, minB = float.MaxValue, maxB = float.MinValue;
                    for (int k = 0; k < 4; k++)
                    {
                        float pa = ca[k].Dot(ax); float pb = cb[k].Dot(ax);
                        if (pa < minA) minA = pa; if (pa > maxA) maxA = pa;
                        if (pb < minB) minB = pb; if (pb > maxB) maxB = pb;
                    }
                    float pen = MathF.Min(maxA, maxB) - MathF.Max(minA, minB);
                    if (pen <= 0.02f) return 0f;
                    if (pen < minPen) minPen = pen;
                }
                return MathF.Min(minPen, oy);
            }

            static bool PointInLocalCorridor(Node3D frame, Vector3 worldPt, float halfW, float zMin, float zMax, float yMin, float yMax)
            {
                Vector3 lp = frame.GlobalTransform.AffineInverse() * worldPt;
                return MathF.Abs(lp.X) <= halfW && lp.Z >= zMin && lp.Z <= zMax && lp.Y >= yMin && lp.Y <= yMax;
            }

            static bool AnyBoxPointInCorridor(Node3D frame, Node3D propNode, Aabb propLocal, float halfW, float zMin, float zMax, float yMin, float yMax)
            {
                foreach (Vector3 pt in SampleLocalBoxPoints(propNode, propLocal))
                {
                    if (PointInLocalCorridor(frame, pt, halfW, zMin, zMax, yMin, yMax))
                        return true;
                }
                return false;
            }

            int hits = 0;

            // 1. Check all 4 TerraceStairs corridors AND full solid stone cheek-wall AABBs
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/TerraceStairs") is Node3D stairs)
            {
                foreach (Node3D st in stairs.GetChildren().OfType<Node3D>())
                {
                    Aabb stLb = ComputeLocalMeshAabb(st);
                    float clearHalfW = st.Name.ToString().Contains("East", StringComparison.Ordinal) ? 1.90f : 3.00f;
                    float fullHalfW = MathF.Max(MathF.Abs(stLb.Position.X), MathF.Abs(stLb.End.X));
                    foreach (var p in props)
                    {
                        if (p.Name.StartsWith("QuayDock_", StringComparison.Ordinal)
                            || p.Name.StartsWith("Sailboat_", StringComparison.Ordinal))
                            continue;
                        bool hitCorridor = AnyBoxPointInCorridor(st, p.Node, p.LocalFootprint, clearHalfW + 0.10f, stLb.Position.Z, stLb.End.Z, stLb.Position.Y, stLb.End.Y + 2.2f);
                        bool hitCheekAabb = AnyBoxPointInCorridor(st, p.Node, p.LocalFootprint, fullHalfW, stLb.Position.Z, stLb.End.Z, stLb.Position.Y, stLb.End.Y + 2.2f)
                            || ObbOverlap3D(st, stLb, p.Node, p.LocalFootprint) > 0.02f;
                        if (hitCorridor || hitCheekAabb)
                        {
                            hits++;
                            GD.PrintErr($"{Tag} L2C_CLEARANCE stair_hit {p.Name} inside {st.Name} (corridor={hitCorridor}, cheekAabb={hitCheekAabb})");
                        }
                    }
                }
            }

            // 2. Check RiverBridge clear roadbed (local |x| <= 2.60, |z| <= 18.02)
            if (GetNodeOrNull<Node3D>("Layer2A_Skeleton/RiverBridge") is Node3D bridge)
            {
                foreach (var p in props)
                {
                    if (AnyBoxPointInCorridor(bridge, p.Node, p.LocalFootprint, 2.60f, -18.02f, 18.02f, 4.90f, 10.50f))
                    {
                        hits++;
                        GD.PrintErr($"{Tag} L2C_CLEARANCE bridge_road_hit {p.Name}");
                    }
                }
            }

            // 3. Check all 24 Layer2B buildings, tree-canopy vs building, & 0..6.80m forward doorway corridors
            if (GetNodeOrNull<Node3D>("Layer2B_Architecture") is Node3D l2b)
            {
                foreach (Node3D bldg in l2b.GetChildren().OfType<Node3D>())
                {
                    string bn = bldg.Name.ToString();
                    if (string.Equals(bn, "GuildHall_Roof", StringComparison.Ordinal)) continue;
                    Aabb bBase = ComputeBaseFootprintLocalAabb(bldg, 0.85f);
                    Aabb bFull = ComputeLocalMeshAabb(bldg);
                    Aabb bWorld = bldg.GlobalTransform * bBase;
                    bool isDoorBldg = bn.StartsWith("House_", StringComparison.Ordinal) || bn.StartsWith("GuildHall", StringComparison.Ordinal);

                    foreach (var p in props)
                    {
                        if (p.Name.StartsWith("QuayDock_", StringComparison.Ordinal)
                            || p.Name.StartsWith("Sailboat_", StringComparison.Ordinal))
                            continue;
                        Aabb pWorld = p.Node.GlobalTransform * p.LocalFootprint;
                        if (BoxOverlapXz(pWorld, bWorld))
                        {
                            hits++;
                            GD.PrintErr($"{Tag} L2C_CLEARANCE bldg_hit {p.Name} vs {bn}");
                        }
                        if (isDoorBldg)
                        {
                            float doorZStart = bBase.End.Z;
                            bool isRailing = p.Name.StartsWith("QuayRailing_", StringComparison.Ordinal);
                            float doorDepth = isRailing ? 3.20f : 6.80f;
                            if (AnyBoxPointInCorridor(bldg, p.Node, p.LocalFootprint, 1.05f, doorZStart, doorZStart + doorDepth, bBase.Position.Y, bBase.Position.Y + 2.8f))
                            {
                                hits++;
                                GD.PrintErr($"{Tag} L2C_CLEARANCE doorway_hit {p.Name} in front of {bn}");
                            }
                        }
                    }
                }
            }

            // 3b. Verify continuous QuayRailing coverage along seawall (Z >= 21.6m, zero dock gangway block, <= 4.2m gaps only at QuayDock_W/E)
            var railingSpans = new List<(string Name, float MinX, float MaxX)>();
            foreach (var p in props)
            {
                if (!p.Name.StartsWith("QuayRailing_", StringComparison.Ordinal)) continue;
                if (p.Node.GlobalPosition.Z < 21.6f)
                {
                    hits++;
                    GD.PrintErr($"{Tag} L2C_CLEARANCE railing_z_violation {p.Name} Z={p.Node.GlobalPosition.Z:F2} < 21.6");
                }
                Vector3 r0 = p.Node.GlobalTransform * new Vector3(-2.0f, 0f, 0f);
                Vector3 r1 = p.Node.GlobalTransform * new Vector3(2.0f, 0f, 0f);
                float minX = MathF.Min(r0.X, r1.X);
                float maxX = MathF.Max(r0.X, r1.X);
                if ((maxX > -18.40f && minX < -14.50f) || (maxX > 12.43f && minX < 16.19f))
                {
                    hits++;
                    GD.PrintErr($"{Tag} L2C_CLEARANCE railing_blocks_dock {p.Name} span=[{minX:F2},{maxX:F2}]");
                }
                railingSpans.Add((p.Name, minX, maxX));
            }
            railingSpans.Sort((a, b) => a.MinX.CompareTo(b.MinX));
            if (railingSpans.Count < 14)
            {
                hits++;
                GD.PrintErr($"{Tag} L2C_CLEARANCE insufficient QuayRailing segments ({railingSpans.Count} < 14)");
            }
            else
            {
                float coveredMaxX = railingSpans[0].MaxX;
                for (int ri = 1; ri < railingSpans.Count; ri++)
                {
                    float gap = railingSpans[ri].MinX - coveredMaxX;
                    if (gap > 0.05f)
                    {
                        bool isDockW = coveredMaxX >= -18.60f && railingSpans[ri].MinX <= -14.30f;
                        bool isDockE = coveredMaxX >= 12.20f && railingSpans[ri].MinX <= 16.40f;
                        if (gap > 4.20f || (!isDockW && !isDockE))
                        {
                            hits++;
                            GD.PrintErr($"{Tag} L2C_CLEARANCE unrailed_quay_gap [{coveredMaxX:F2},{railingSpans[ri].MinX:F2}] gap={gap:F2}m");
                        }
                    }
                    if (railingSpans[ri].MaxX > coveredMaxX) coveredMaxX = railingSpans[ri].MaxX;
                }
            }

            // 4. 0.87m sanctuary rear service alley (|X| in [6.22..7.09], Z in [-55.32..-47.04], Y >= 14.40)
            foreach (var p in props)
            {
                Aabb pw = p.Node.GlobalTransform * p.LocalFootprint;
                if (pw.End.Y >= 14.40f && pw.End.Z >= -55.32f && pw.Position.Z <= -47.04f)
                {
                    bool hitW = pw.End.X >= -7.09f && pw.Position.X <= -6.22f;
                    bool hitE = pw.End.X >= 6.22f && pw.Position.X <= 7.09f;
                    if (hitW || hitE)
                    {
                        hits++;
                        GD.PrintErr($"{Tag} L2C_CLEARANCE sanctuary_alley_hit {p.Name}");
                    }
                }
            }
            if (l2c.GetNodeOrNull<Node3D>("SanctuaryCourtyard") is Node3D scNode)
            {
                Aabb scW = scNode.GlobalTransform * ComputeLocalMeshAabb(scNode);
                if (scW.End.Z >= -55.32f && scW.Position.Z <= -47.04f && (scW.End.X >= 6.22f || scW.Position.X <= -6.22f))
                {
                    hits++;
                    GD.PrintErr($"{Tag} L2C_CLEARANCE SanctuaryCourtyard enters 0.87m rear alley");
                }
            }

            // 5. Layer2C-vs-Layer2C overlaps (excluding matching TreeBed<->Tree & adjacent QuayRailing<->QuayRailing) + Sailboat>=1.2m from Dock
            for (int i = 0; i < props.Count; i++)
            {
                for (int j = i + 1; j < props.Count; j++)
                {
                    var a = props[i];
                    var b = props[j];
                    if ((a.Name.StartsWith("TreeBed_", StringComparison.Ordinal) && b.Name == a.Name.Replace("TreeBed_", "Tree_", StringComparison.Ordinal))
                        || (b.Name.StartsWith("TreeBed_", StringComparison.Ordinal) && a.Name == b.Name.Replace("TreeBed_", "Tree_", StringComparison.Ordinal)))
                        continue;
                    if (a.Name.StartsWith("QuayRailing_", StringComparison.Ordinal) && b.Name.StartsWith("QuayRailing_", StringComparison.Ordinal))
                        continue;

                    if (ObbOverlap3D(a.Node, a.LocalFootprint, b.Node, b.LocalFootprint) > 0.02f)
                    {
                        hits++;
                        GD.PrintErr($"{Tag} L2C_CLEARANCE prop_overlap {a.Name} vs {b.Name}");
                    }
                }
            }

            // 6. Sailboat vs QuayDock minimum OBB/local-space XZ gap >= 1.20m
            if (l2c.GetNodeOrNull<Node3D>("HarborQuay") is Node3D harbor)
            {
                var docks = harbor.GetChildren().OfType<Node3D>().Where(n => n.Name.ToString().StartsWith("QuayDock_", StringComparison.Ordinal)).ToList();
                var boats = harbor.GetChildren().OfType<Node3D>().Where(n => n.Name.ToString().StartsWith("Sailboat_", StringComparison.Ordinal)).ToList();
                foreach (var d in docks)
                {
                    Aabb dl = ComputeLocalMeshAabb(d);
                    Transform3D invD = d.GlobalTransform.AffineInverse();
                    foreach (var s in boats)
                    {
                        float minGap = float.MaxValue;
                        foreach (MeshInstance3D mi in s.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                        {
                            if (mi.Mesh == null) continue;
                            Transform3D toDock = invD * mi.GlobalTransform;
                            for (int surf = 0; surf < mi.Mesh.GetSurfaceCount(); surf++)
                            {
                                var arr = mi.Mesh.SurfaceGetArrays(surf);
                                if (arr.Count <= (int)Mesh.ArrayType.Vertex) continue;
                                foreach (Vector3 v in arr[(int)Mesh.ArrayType.Vertex].AsVector3Array())
                                {
                                    Vector3 p = toDock * v;
                                    float dx = MathF.Max(0f, MathF.Max(dl.Position.X - p.X, p.X - dl.End.X));
                                    float dz = MathF.Max(0f, MathF.Max(dl.Position.Z - p.Z, p.Z - dl.End.Z));
                                    float g = MathF.Sqrt(dx * dx + dz * dz);
                                    if (g < minGap) minGap = g;
                                }
                            }
                        }
                        if (minGap < 1.20f)
                        {
                            hits++;
                            GD.PrintErr($"{Tag} L2C_CLEARANCE boat_dock_gap {s.Name} vs {d.Name} gap={minGap:F2}m < 1.20m");
                        }
                    }
                }
            }

            bool pass = hits == 0 && props.Count > 30;
            GD.Print($"{Tag} L2C_CLEARANCE_CHECK props={props.Count} hits={hits} {(pass ? "PASS" : "FAIL")}");
            Report($"L2C_CLEARANCE_CHECK props={props.Count} corridor_hits={hits}", pass);
        }

        private async Task VerifyWalkInCheckAsync()
        {
            if (_playerBody == null || _playerView == null || _guildHallRoof == null)
            {
                Report("WALKIN_CHECK prerequisites missing", false);
                return;
            }

            Vector3 extFocus = new(7.95f, 6.45f, -11.80f);
            Vector3 extCam = new(7.95f, 7.60f, -7.20f);
            for (int k = 0; k < 6; k++)
                _occluder.Update(0.5f, extCam, extFocus);
            float extAlpha = GetSubtreeMaxTransparency(_guildHallRoof);

            _playerBody.GlobalPosition = new Vector3(7.95f, 5.22f, -12.40f);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            for (int step = 0; step < 260; step++)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                if (pos.Z <= -17.40f) break;
                _playerBody.Velocity = new Vector3(0f, _playerBody.IsOnFloor() ? 0f : -12f, -4.6f);
                _playerBody.MoveAndSlide();
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            }

            Vector3 finalPos = _playerBody.GlobalPosition;
            _playerView.Root.Rotation = new Vector3(0f, Mathf.Pi, 0f);
            _playerView.UpdateAnimation(Vector3.Zero);
            bool insideWalkable = finalPos.Z <= -17.20f && finalPos.Y >= 5.22f && finalPos.Y <= 5.40f;

            Vector3 inCam = new(5.85f, 11.40f, -15.10f);
            for (int k = 0; k < 8; k++)
                _occluder.Update(0.5f, inCam, finalPos + new Vector3(0f, 1.25f, 0f));
            float inCut = GetSubtreeMaxTransparency(_guildHallRoof);
            bool cutawayOk = extAlpha <= 0.05f && inCut >= 0.75f;

            bool pass = insideWalkable && cutawayOk;
            GD.Print($"{Tag} WALKIN_CHECK pos=({finalPos.X:F2},{finalPos.Y:F2},{finalPos.Z:F2}) walkable={insideWalkable} extAlpha={extAlpha:F2} inCut={inCut:F2} {(pass ? "PASS" : "FAIL")}");
            Report($"WALKIN_CHECK GuildHall interior walkable & roof cutaway (cut={inCut:F2})", pass);
        }

        private void ResetRoofCanopyOpaque()
        {
            _occluder.Enabled = false;
            _occluder.Update(1.0f, new Vector3(0f, 20f, 30f), new Vector3(0f, 5f, 0f));
            _occluder.Enabled = true;
            if (_guildHallRoof != null)
            {
                foreach (GeometryInstance3D gi in _guildHallRoof.FindChildren("*", nameof(GeometryInstance3D), true, false).OfType<GeometryInstance3D>())
                {
                    gi.Visible = true;
                    gi.Transparency = 0f;
                }
            }
            if (_playerBody != null)
            {
                _playerBody.GlobalPosition = DistrictTeleports[0].SpawnPos;
                _playerBody.Velocity = Vector3.Zero;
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

        private async Task VerifySanctuaryWalkAsync()
        {
            if (_playerBody == null || _playerView == null)
            {
                Report("SANCTUARY_WALK_CHECK player missing", false);
                return;
            }

            _playerBody.GlobalPosition = new Vector3(0f, 14.52f, -44.0f);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            for (int step = 0; step < 240; step++)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                if (pos.Z <= -52.5f) break;
                _playerBody.Velocity = new Vector3(0f, _playerBody.IsOnFloor() ? 0f : -12f, -4.8f);
                _playerBody.MoveAndSlide();
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            }

            Vector3 endPos = _playerBody.GlobalPosition;
            bool pass = endPos.Z <= -52.2f && endPos.Y >= 14.48f && endPos.Y <= 14.62f;
            GD.Print($"{Tag} SANCTUARY_WALK_CHECK end=({endPos.X:F2},{endPos.Y:F2},{endPos.Z:F2}) {(pass ? "PASS" : "FAIL")}");
            Report($"SANCTUARY_WALK_CHECK arch traversal (z={endPos.Z:F2}m <= -52.2m)", pass);
        }

        private static float StairWalkLocalY(bool isGrand465, float midLandingD, float lz)
        {
            const float skirt = 0.50f;
            const float tread = 0.36f;
            const float botApron = 0.60f;
            const float topApron = 0.76f;
            int stepsLower = isGrand465 ? 13 : 8;
            int stepsUpper = isGrand465 ? 14 : 8;
            float riseTotal = isGrand465 ? 4.65f : 2.75f;
            float riser = riseTotal / (stepsLower + stepsUpper);
            float run1 = stepsLower * tread;
            float run2 = stepsUpper * tread;
            float rise1 = stepsLower * riser;
            float rise2 = stepsUpper * riser;
            float totalRun = botApron + run1 + midLandingD + run2 + topApron;
            float zStep0 = 0.5f * totalRun - botApron;
            float zMidFront = zStep0 - run1;
            float zMidBack = zMidFront - midLandingD;
            float zTopFront = zMidBack - run2;

            if (lz >= zStep0) return skirt;
            if (lz > zMidFront) return skirt + ((zStep0 - lz) / run1) * rise1;
            if (lz >= zMidBack) return skirt + rise1;
            if (lz > zTopFront) return skirt + rise1 + ((zMidBack - lz) / run2) * rise2;
            return skirt + riseTotal;
        }

        private async Task VerifyAllStairsAsync()
        {
            if (_playerBody == null)
            {
                Report("STAIRS_CHECK player missing", false);
                return;
            }

            var stairNodes = GetNodeOrNull<Node3D>("Layer2A_Skeleton/TerraceStairs")?.GetChildren().OfType<Node3D>().ToList();
            if (stairNodes == null || stairNodes.Count == 0)
            {
                Report("STAIRS_CHECK no stairs found", false);
                return;
            }

            var space = GetWorld3D()?.DirectSpaceState;
            if (space == null)
            {
                Report("STAIRS_CHECK space missing", false);
                return;
            }

            int passedFlights = 0;
            int totalCorridorHits = 0;
            int totalCorridorRays = 0;
            float[] scanFracs = { -0.48f, -0.44f, -0.40f, -0.20f, 0f, 0.20f, 0.40f, 0.44f, 0.48f };

            foreach (Node3D st in stairNodes)
            {
                Aabb lb = ComputeLocalMeshAabb(st);
                const float skirt = 0.50f;
                bool isGrand465 = lb.Size.Y > 5.0f;
                float rise = isGrand465 ? 4.65f : 2.75f;
                float clearW = isGrand465 ? 6.00f : (lb.Size.X < 5.5f ? 3.80f : 6.00f);
                float midLandingD = isGrand465 ? 1.60f : (lb.Size.X < 5.5f ? 1.20f : 1.40f);
                Vector3 climbDir = -st.GlobalBasis.Z;
                climbDir.Y = 0f;
                climbDir = climbDir.Normalized();
                Transform3D invSt = st.GlobalTransform.AffineInverse();

                var selfRids = new Godot.Collections.Array<Rid>();
                foreach (CollisionObject3D co in st.FindChildren("*", nameof(CollisionObject3D), true, false).OfType<CollisionObject3D>())
                    selfRids.Add(co.GetRid());

                int stairCorridorHits = 0;
                int stairCorridorRays = 0;
                const int zSamples = 18;
                float zMin = lb.Position.Z + 0.15f;
                float zMax = lb.End.Z - 0.15f;
                for (int zi = 0; zi < zSamples; zi++)
                {
                    float lz = Mathf.Lerp(zMin, zMax, zi / (float)(zSamples - 1));
                    float walkY = StairWalkLocalY(isGrand465, midLandingD, lz);
                    foreach (float fx in scanFracs)
                    {
                        float lx = fx * clearW;
                        Vector3 rayFrom = st.GlobalTransform * new Vector3(lx, walkY + 1.50f, lz);
                        Vector3 rayTo = st.GlobalTransform * new Vector3(lx, walkY + 0.075f, lz);
                        var q = PhysicsRayQueryParameters3D.Create(rayFrom, rayTo, WalkablePhysicsBit, selfRids);
                        q.HitFromInside = true;
                        stairCorridorRays++;
                        totalCorridorRays++;
                        var hit = space.IntersectRay(q);
                        if (hit != null && hit.Count > 0)
                        {
                            stairCorridorHits++;
                            totalCorridorHits++;
                            string colName = (hit["collider"].As<Node>()?.Name.ToString()) ?? "?";
                            Vector3 hitPos = hit["position"].AsVector3();
                            GD.PrintErr($"{Tag} STAIRS_CHECK corridor_hit {st.Name} lx={lx:F2} lz={lz:F2} col={colName} hitY={hitPos.Y:F3}");
                        }
                    }
                }

                int passedLanes = 0;
                float edgeLx = 0.5f * clearW - 0.28f;
                float[] lanes = { -edgeLx, 0f, edgeLx };
                foreach (float lx in lanes)
                {
                    Vector3 startWorld = st.GlobalTransform * new Vector3(lx, skirt + 0.04f, lb.End.Z + 1.0f);
                    Vector3 targetWorld = st.GlobalTransform * new Vector3(lx, skirt + rise, lb.Position.Z - 0.40f);

                    _playerBody.GlobalPosition = startWorld;
                    _playerBody.Velocity = Vector3.Zero;
                    await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

                    float maxLateralDrift = 0f;
                    for (int step = 0; step < 750; step++)
                    {
                        Vector3 pos = _playerBody.GlobalPosition;
                        float drift = MathF.Abs((invSt * pos).X - lx);
                        if (drift > maxLateralDrift) maxLateralDrift = drift;
                        float along = (pos - targetWorld).Dot(climbDir);
                        if (along >= 0f && pos.Y >= targetWorld.Y - 0.10f) break;
                        _playerBody.Velocity = new Vector3(climbDir.X * 5.2f, _playerBody.IsOnFloor() ? 0f : -12f, climbDir.Z * 5.2f);
                        _playerBody.MoveAndSlide();
                        await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                    }

                    Vector3 endPos = _playerBody.GlobalPosition;
                    float endDrift = MathF.Abs((invSt * endPos).X - lx);
                    if (endDrift > maxLateralDrift) maxLateralDrift = endDrift;
                    float finalAlong = (endPos - targetWorld).Dot(climbDir);
                    bool laneOk = finalAlong >= -0.35f
                        && MathF.Abs(endPos.Y - targetWorld.Y) <= 0.15f
                        && maxLateralDrift <= 0.08f
                        && _playerBody.IsOnFloor();
                    if (!laneOk)
                    {
                        string hitInfo = _playerBody.GetSlideCollisionCount() > 0
                            ? (_playerBody.GetSlideCollision(0).GetCollider() as Node)?.Name.ToString() ?? "?"
                            : "none";
                        GD.PrintErr($"{Tag} STAIRS_CHECK {st.Name} lane lx={lx:F2} FAIL end=({endPos.X:F2},{endPos.Y:F2},{endPos.Z:F2}) targetY={targetWorld.Y:F2} drift={maxLateralDrift:F3} onFloor={_playerBody.IsOnFloor()} col={hitInfo}");
                    }
                    else
                        passedLanes++;
                }

                bool ok = passedLanes == lanes.Length && stairCorridorHits == 0;
                GD.Print($"{Tag} STAIRS_CHECK {st.Name} lanes={passedLanes}/{lanes.Length} corridor_rays={stairCorridorRays} corridor_hits={stairCorridorHits} {(ok ? "PASS" : "FAIL")}");
                if (ok) passedFlights++;
            }

            bool allPass = passedFlights == stairNodes.Count && totalCorridorHits == 0;
            GD.Print($"{Tag} STAIRS_CHECK summary flights={passedFlights}/{stairNodes.Count} corridor_rays={totalCorridorRays} corridor_hits={totalCorridorHits} {(allPass ? "PASS" : "FAIL")}");
            Report($"STAIRS_CHECK ({passedFlights}/{stairNodes.Count} flights climbed cleanly, {totalCorridorHits} corridor hits)", allPass);
        }

        private async Task VerifyBridgeAsync()
        {
            if (_playerBody == null)
            {
                Report("BRIDGE_CHECK player missing", false);
                return;
            }

            var space = GetWorld3D()?.DirectSpaceState;
            // Drive North -> South across RiverBridge
            _playerBody.GlobalPosition = new Vector3(35.80f, 2.48f, 24.5f);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

            float maxY = float.MinValue;
            float northLipDelta = 99f;
            float southLipDelta = 99f;
            for (int step = 0; step < 1050; step++)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                if (pos.Y > maxY) maxY = pos.Y;
                if (MathF.Abs(pos.Z - 28.5f) < 0.35f) northLipDelta = MathF.Min(northLipDelta, MathF.Abs(pos.Y - 2.45f));
                if (MathF.Abs(pos.Z - 61.5f) < 0.35f) southLipDelta = MathF.Min(southLipDelta, MathF.Abs(pos.Y - 2.45f));
                if (pos.Z >= 65.5f) break;

                Vector3 target = new(37.50f, pos.Y, 66.5f);
                Vector3 dir = target - pos;
                dir.Y = 0f;
                dir = dir.Normalized();
                _playerBody.Velocity = new Vector3(dir.X * 6.5f, _playerBody.IsOnFloor() ? 0f : -12f, dir.Z * 6.5f);
                _playerBody.MoveAndSlide();
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            }
            Vector3 southEnd = _playerBody.GlobalPosition;

            // Drive South -> North back across RiverBridge
            _playerBody.GlobalPosition = new Vector3(37.50f, 2.48f, 65.5f);
            _playerBody.Velocity = Vector3.Zero;
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            for (int step = 0; step < 1050; step++)
            {
                Vector3 pos = _playerBody.GlobalPosition;
                if (pos.Z <= 24.5f) break;
                Vector3 target = new(35.80f, pos.Y, 23.5f);
                Vector3 dir = target - pos;
                dir.Y = 0f;
                dir = dir.Normalized();
                _playerBody.Velocity = new Vector3(dir.X * 6.5f, _playerBody.IsOnFloor() ? 0f : -12f, dir.Z * 6.5f);
                _playerBody.MoveAndSlide();
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            }
            Vector3 northEnd = _playerBody.GlobalPosition;

            // Parapet containment raycasts (>= 1.0m tall, >= 0.45m thick) across 5 deck stations
            int parapetHits = 0;
            bool thicknessOk = true;
            if (space != null)
            {
                float yawRad = Mathf.DegToRad(2.949f);
                Vector3 axisZ = new(Mathf.Sin(yawRad), 0f, Mathf.Cos(yawRad));
                Vector3 axisX = new(Mathf.Cos(yawRad), 0f, -Mathf.Sin(yawRad));
                Vector3 bridgeOriginXZ = new(36.65f, 0f, 45.00f);
                foreach (float lz in new[] { -12f, -6f, 0f, 6f, 12f })
                {
                    float deckWorldY = BridgeLocalDeckY(lz) - 2.60f;
                    Vector3 center = bridgeOriginXZ + axisZ * lz + new Vector3(0f, deckWorldY + 1.00f, 0f);
                    foreach (float dirSign in new[] { -1f, 1f })
                    {
                        var qIn = PhysicsRayQueryParameters3D.Create(center, center + axisX * (dirSign * 3.5f));
                        var hIn = space.IntersectRay(qIn);
                        var qOut = PhysicsRayQueryParameters3D.Create(center + axisX * (dirSign * 4.2f), center + axisX * (dirSign * 2.0f));
                        var hOut = space.IntersectRay(qOut);
                        if (hIn != null && hIn.Count > 0 && hOut != null && hOut.Count > 0)
                        {
                            parapetHits++;
                            float thick = hIn["position"].AsVector3().DistanceTo(hOut["position"].AsVector3());
                            if (thick < 0.45f) thicknessOk = false;
                        }
                        else
                        {
                            GD.PrintErr($"{Tag} BRIDGE_PARAPET miss lz={lz} dir={dirSign} center={center} hIn={hIn?.Count ?? 0} hOut={hOut?.Count ?? 0}");
                        }
                    }
                }
            }

            bool pass = southEnd.Z >= 64.5f && northEnd.Z <= 25.5f
                && maxY >= 4.15f
                && northLipDelta <= 0.04f && southLipDelta <= 0.04f
                && parapetHits == 10 && thicknessOk;
            GD.Print($"{Tag} BRIDGE_CHECK maxY={maxY:F2}m lipN={northLipDelta:F3}m lipS={southLipDelta:F3}m parapets={parapetHits}/10 thickOk={thicknessOk} {(pass ? "PASS" : "FAIL")}");
            Report($"BRIDGE_CHECK traverse & solid parapets (maxY={maxY:F2}m, parapets={parapetHits}/10)", pass);
        }

        private async Task VerifyRiverMotionStripAsync()
        {
            if (_verifyVp == null || _verifyCam == null) return;
            if (!_materials.TryGetValue("mat_river_water", out Material? matObj) || matObj is not ShaderMaterial riverMat)
            {
                Report("ValidateTimeDeltaStrip mat_river_water missing", false);
                return;
            }

            _verifyCam.Fov = 50f;
            _verifyCam.Position = new Vector3(8.0f, 6.5f, 32.0f);
            _verifyCam.LookAt(new Vector3(26.0f, 0.2f, 44.0f), Vector3.Up);

            float[] steps = { 0.0f, 0.45f, 0.90f };
            string[] stepLabels = { "t=0.00s", "+0.45s", "+0.90s" };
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
                        if ((sm.Shader?.Code ?? "").Contains("use_manual_time", StringComparison.Ordinal))
                        {
                            sm.SetShaderParameter("use_manual_time", true);
                            sm.SetShaderParameter("manual_time", t);
                        }
                    }

                    for (int p = 0; p < 12; p++)
                        await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                    for (int f = 0; f < 4; f++)
                        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);

                    stripImgs[idx] = _verifyVp.GetTexture().GetImage();
                    var snap = (ShaderMaterial)riverMat.Duplicate();
                    snap.SetShaderParameter("time_offset", t);
                    stripMats[idx] = snap;
                }
            }
            finally
            {
                _freezeSimTime = false;
                foreach (ShaderMaterial sm in _timeShaderMats)
                {
                    if ((sm.Shader?.Code ?? "").Contains("use_manual_time", StringComparison.Ordinal))
                        sm.SetShaderParameter("use_manual_time", false);
                }
            }

            var stripRes = EnvRenderPreGate.ValidateTimeDeltaStrip(stripMats, "time_offset", stripImgs);
            GD.Print($"{Tag} ValidateTimeDeltaStrip ParameterVaried={stripRes.ParameterVaried} PixelsVaried={stripRes.PixelsVaried} {(stripRes.Passed ? "PASS" : "FAIL")}");
            Report("ValidateTimeDeltaStrip RiverWater PASS", stripRes.Passed);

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
            Error jpgErr = strip1024.SaveJpg(Path.Combine(RenderOutDir, "T07_RiverMotionStrip_1024.jpg"), 0.92f);
            Report($"rendered T07_RiverMotionStrip_1024.jpg ({strip1024.GetWidth()}x{strip1024.GetHeight()})", jpgErr == Error.Ok);
        }

        private async Task VerifyFountainMotionStripAsync()
        {
            if (_verifyVp == null || _verifyCam == null) return;
            if (!_materials.TryGetValue("mat_water_basin", out Material? matObj) || matObj is not ShaderMaterial waterMat)
            {
                Report("ValidateTimeDeltaStrip mat_water_basin missing", false);
                return;
            }

            if (_playerBody != null)
            {
                _playerBody.GlobalPosition = new Vector3(1.0f, 5.26f, 2.8f);
                _playerBody.Velocity = Vector3.Zero;
            }
            _verifyCam.Fov = 44f;
            _verifyCam.Position = new Vector3(3.35f, 9.05f, 3.45f);
            _verifyCam.LookAt(new Vector3(1.00f, 6.60f, -4.00f), Vector3.Up);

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
                        if ((sm.Shader?.Code ?? "").Contains("use_manual_time", StringComparison.Ordinal))
                        {
                            sm.SetShaderParameter("use_manual_time", true);
                            sm.SetShaderParameter("manual_time", t);
                        }
                    }

                    for (int p = 0; p < 24; p++)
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
                    if ((sm.Shader?.Code ?? "").Contains("use_manual_time", StringComparison.Ordinal))
                        sm.SetShaderParameter("use_manual_time", false);
                }
            }

            var stripRes = EnvRenderPreGate.ValidateTimeDeltaStrip(stripMats, "time_offset", stripImgs);
            GD.Print($"{Tag} ValidateTimeDeltaStrip Fountain ParameterVaried={stripRes.ParameterVaried} PixelsVaried={stripRes.PixelsVaried} {(stripRes.Passed ? "PASS" : "FAIL")}");
            Report("ValidateTimeDeltaStrip FountainWater PASS", stripRes.Passed);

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
            Error jpgErr = strip1024.SaveJpg(Path.Combine(RenderOutDir, "T11_FountainMotionStrip_1024.jpg"), 0.92f);
            Report($"rendered T11_FountainMotionStrip_1024.jpg ({strip1024.GetWidth()}x{strip1024.GetHeight()})", jpgErr == Error.Ok);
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
            SyncWaterReflectionCamera(camPos, lookAt, fov);

            for (int i = 0; i < 4; i++)
                await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);

            Image img = _verifyVp.GetTexture().GetImage();
            string outPath = Path.Combine(RenderOutDir, fileName);
            Error err = img.GetWidth() > 0 ? img.SavePng(outPath) : Error.Failed;
            if (err == Error.Ok)
                _capturedFrames[fileName] = img;
            Report($"rendered {fileName} ({img.GetWidth()}x{img.GetHeight()})", err == Error.Ok);
        }

        private void SaveSingle1024(string key, string outJpg)
        {
            if (!_capturedFrames.TryGetValue(key, out Image? src))
            {
                Report($"save {outJpg} missing {key}", false);
                return;
            }
            Image img = (Image)src.Duplicate();
            if (img.GetFormat() != Image.Format.Rgb8)
                img.Convert(Image.Format.Rgb8);
            img.Resize(1024, 576, Image.Interpolation.Lanczos);
            StampCornerLabel(img, GetPanelLabel(key), scale: 2);
            Error err = img.SaveJpg(Path.Combine(RenderOutDir, outJpg), 0.92f);
            Report($"rendered {outJpg} ({img.GetWidth()}x{img.GetHeight()})", err == Error.Ok);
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
            Color fg = new(0.95f, 0.96f, 0.97f, 1.0f);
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
                string[] rows = GetGlyph5x7(char.ToUpperInvariant(ch));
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
            'T' => new[] { "#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.." },
            'A' => new[] { "..#..", ".#.#.", "#...#", "#####", "#...#", "#...#", "#...#" },
            'B' => new[] { "####.", "#...#", "#...#", "####.", "#...#", "#...#", "####." },
            'R' => new[] { "####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#" },
            'E' => new[] { "#####", "#....", "#....", "####.", "#....", "#....", "#####" },
            'F' => new[] { "#####", "#....", "#....", "####.", "#....", "#....", "#...." },
            'S' => new[] { ".####", "#....", "#....", ".###.", "....#", "....#", "####." },
            '=' => new[] { ".....", ".....", "#####", ".....", "#####", ".....", "....." },
            '+' => new[] { ".....", "..#..", "..#..", "#####", "..#..", "..#..", "....." },
            '.' => new[] { ".....", ".....", ".....", ".....", ".....", "..##.", "..##." },
            '-' => new[] { ".....", ".....", ".....", "#####", ".....", ".....", "....." },
            _ => new[] { ".....", ".....", ".....", ".....", ".....", ".....", "....." },
        };

        private async Task RunGpuBenchmark12Async()
        {
            if (_verifyVp == null || _verifyCam == null) return;
            DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;
            Rid vpRid = _verifyVp.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);

            _verifyCam.Fov = 50f;
            _verifyCam.Position = new Vector3(-28.0f, 32.0f, 78.0f);
            _verifyCam.LookAt(new Vector3(6.0f, 6.5f, -12.0f), Vector3.Up);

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
            if (gpuMedMs > 8.0f)
                GD.Print($"{Tag} PERF note: gpu_med_ms={gpuMedMs:F2}ms > 8.0ms target (ship ceiling <= 10.0ms)");
            Report($"GPU median frame time <= 10.0 ms ceiling (got {gpuMedMs:F2} ms)", gpuMedMs <= 10.0f);
        }

        private bool Report(string name, bool ok)
        {
            GD.Print($"{Tag}   {(ok ? "PASS" : "FAIL")}  {name}");
            if (!ok) _failures++;
            return ok;
        }
    }
}
