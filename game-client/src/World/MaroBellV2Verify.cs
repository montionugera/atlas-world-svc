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
    /// F-274 standalone Godot 4.7 Forward+ verifier for Maro Bell v2 M8 (res://scenes/verify/maro_bell_v2_verify.tscn).
    /// Instantiates maro_bell_v2_m8_masterplan.glb + maro_bell_v2_m8_kit.glb, populates painterly alpha-cutout
    /// leaf-card trees &amp; shrubs (with radial spherical normals), scatters 3,400+ curbside/foundation grass-blade,
    /// wildflower &amp; pebble breakup MultiMeshes plus sculpted cliff rock outcrops, verifies 5/5 exterior walkable
    /// routes + 4/4 seamless walk-in civic interiors with SmartCameraOccluder automatic roof cutaway, renders
    /// V1..V9 (including V9_WalkInInteriorCutaway.png), and benchmarks GPU frame time and draw calls.
    /// </summary>
    public sealed partial class MaroBellV2Verify : Node3D
    {
        private const string Tag = "[MaroBellV2Verify]";
        private const string MasterplanGlbPath = "res://assets/models/env/maro-bell-v2/maro_bell_v2_m8_masterplan.glb";
        private const string M8KitGlbPath = "res://assets/models/env/maro-bell-v2/maro_bell_v2_m8_kit.glb";
        private const string LeafCardTexRes = "res://assets/models/env/maro-bell-v2/textures/maro_v2_leaf_cards.png";
        private const string LeafCardShaderRes = "res://assets/shaders/maro_v2_leaf_card.gdshader";
        private const string StoneCobbleShaderRes = "res://assets/shaders/maro_v2_stone_cobble.gdshader";
        private const string WaterShaderRes = "res://assets/shaders/maro_v2_water.gdshader";
        private const string TownMasonryShaderRes = "res://assets/shaders/maro_v2_town_masonry.gdshader";
        private const string HillsFoliageShaderRes = "res://assets/shaders/maro_v2_hills_foliage.gdshader";

        private static readonly string[] RequiredNodes =
        {
            "MV2_ValleyTerrain",
            "MV2_RiverWater",
            "MV2_Waterfalls",
            "MV2_CliffWallsAndRamparts",
            "MV2_QuayAndDocks",
            "MV2_MultiArchBridge",
            "MV2_RoadsAndPlazas",
            "MV2_AqueductAndGates",
            "MV2_BellSanctuaryCrown",
            "MV2_CivicLandmarks",
            "MV2_TownHouses_Terracotta",
            "MV2_TownHouses_BlueSlate",
            "MV2_MarketStallsAndProps",
            "MV2_TreesAndFoliage",
        };

        private sealed record CameraShot(
            string Id,
            string FileName,
            Vector3 CamPos,
            Vector3 LookAt,
            float Fov,
            Aabb SightlineTarget
        );

        private static readonly CameraShot[] CanonicalShots =
        {
            new(
                "V1_QuayMarket",
                "V1_QuayMarket.png",
                new Vector3(-50.8f, 9.8f, 77.8f),
                new Vector3(-2.0f, 6.2f, 46.0f),
                64f,
                new Aabb(new Vector3(-2.5f, 56.0f, -63.5f), new Vector3(5.0f, 8.0f, 4.0f))
            ),
            new(
                "V2_PlazaFountain",
                "V2_PlazaFountain.png",
                new Vector3(11.2f, 29.2f, 2.0f),
                new Vector3(0.0f, 27.6f, -14.2f),
                62f,
                new Aabb(new Vector3(-3.0f, 52.0f, -63.5f), new Vector3(6.0f, 8.0f, 4.0f))
            ),
            new(
                "V3_BridgeWaterfalls",
                "V3_BridgeWaterfalls.png",
                new Vector3(-22.0f, 30.0f, 112.0f),
                new Vector3(26.0f, 8.5f, 60.0f),
                64f,
                new Aabb(new Vector3(24.0f, 8.0f, 56.0f), new Vector3(8.0f, 4.0f, 8.0f))
            ),
            new(
                "V4_BellSanctuaryApproach",
                "V4_BellSanctuaryApproach.png",
                new Vector3(-21.0f, 46.5f, -19.5f),
                new Vector3(0.5f, 40.2f, -52.5f),
                63f,
                new Aabb(new Vector3(-3.0f, 52.0f, -63.5f), new Vector3(6.0f, 10.0f, 4.0f))
            ),
            new(
                "V5_TownOverview",
                "V5_TownOverview.png",
                new Vector3(-42.0f, 68.0f, 134.0f),
                new Vector3(0.0f, 24.0f, -20.0f),
                56f,
                new Aabb(new Vector3(-12.0f, 36.0f, -50.0f), new Vector3(24.0f, 18.0f, 36.0f))
            ),
            new(
                "V6_TopDownPlan",
                "V6_TopDownPlan.png",
                new Vector3(-2.0f, 228.0f, 84.0f),
                new Vector3(-2.0f, 20.0f, 4.0f),
                58f,
                new Aabb(new Vector3(-8.0f, 24.0f, -12.0f), new Vector3(16.0f, 10.0f, 16.0f))
            ),
        };

        private sealed record WalkInLandmarkSpec(
            string Name,
            string CanopyNodeName,
            Rect2 FootprintRect,
            float CeilingDeckY,
            Vector3 ExtPos,
            Vector3 ThresholdPos,
            Vector3 InsidePos,
            Vector3 ExtCamPos,
            Vector3 InCamPos
        );

        private readonly SmartCameraOccluder _occluder = new() { OccludedTransparency = 0.95f };
        private readonly Dictionary<string, Node3D> _roofCanopies = new(StringComparer.Ordinal);
        private int _failures;

        [DllImport("libc", EntryPoint = "_exit")]
        private static extern void PosixExit(int status);

        public override async void _Ready()
        {
            try
            {
                await RunAsync();
            }
            catch (Exception ex)
            {
                Report($"no exception escaped MaroBellV2Verify ({ex.GetType().Name}: {ex.Message})", false);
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
            Node3D? masterplan = GetNodeOrNull<Node3D>("Masterplan");
            if (masterplan == null)
            {
                PackedScene? packed = GD.Load<PackedScene>(MasterplanGlbPath);
                Report($"loaded {MasterplanGlbPath}", packed != null);
                if (packed == null)
                    return;
                masterplan = packed.Instantiate<Node3D>();
                masterplan.Name = "Masterplan";
                AddChild(masterplan);
            }
            else
            {
                Report($"scene-instanced Masterplan loaded ({MasterplanGlbPath})", true);
            }

            ApplyM4ShaderMaterials(masterplan);

            foreach (string nodeName in RequiredNodes)
            {
                Node? found = masterplan.FindChild(nodeName, true, false);
                Report($"masterplan node present: {nodeName}", found is MeshInstance3D);
            }

            var vp = new SubViewport
            {
                Name = "VerifyViewport",
                Size = new Vector2I(1600, 900),
                OwnWorld3D = false,
                Msaa3D = Viewport.Msaa.Msaa4X,
                RenderTargetUpdateMode = SubViewport.UpdateMode.Always,
            };
            AddChild(vp);

            var cam = new Camera3D
            {
                Name = "VerifyCam",
                Current = true,
                Near = 0.2f,
                Far = 2800f,
                Projection = Camera3D.ProjectionType.Perspective,
                Fov = 54f,
            };
            vp.AddChild(cam);

            int colliders = AttachStaticColliders(masterplan);
            Report($"attached static trimesh colliders ({colliders} >= 10)", colliders >= 10);

            for (int i = 0; i < 3; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            PopulateSculptedArchitectureAndProps(masterplan);
            ApplyV7ForgeYardGapFix(masterplan);
            RegisterCivicRoofCanopies(masterplan);

            for (int i = 0; i < 2; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            VerifyPrototypeDBounds(masterplan);

            if (masterplan.FindChild("MV2_TreesAndFoliage", true, false) is Node3D legacyFoliage)
                legacyFoliage.Visible = false;

            PopulateM8MultiMeshFloraAndBreakup(masterplan);

            for (int i = 0; i < 2; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            VerifySightlines(masterplan);
            VerifyWalkabilityContinuity(masterplan);

            SpawnM7MaroFolkNpcs(masterplan);
            for (int i = 0; i < 2; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

            SpawnLanternLightsAndWaterfallMist(masterplan);
            SpawnM7BlossomPollenParticles(masterplan);

            string outDir = OS.GetEnvironment("ATLAS_RENDER_MARO_BELL_V2");
            if (string.IsNullOrEmpty(outDir))
                outDir = OS.GetEnvironment("MARO_V2_OUT_DIR");
            if (!string.IsNullOrEmpty(outDir))
            {
                Directory.CreateDirectory(outDir);
                foreach (CameraShot shot in CanonicalShots)
                {
                    cam.Fov = shot.Fov;
                    cam.Position = shot.CamPos;
                    cam.LookAt(shot.LookAt, Vector3.Up);
                    await SaveViewportPngAsync(vp, Path.Combine(outDir, shot.FileName));
                }

                var m8ExtraShots = new (string FileName, Vector3 Pos, Vector3 LookAt, float Fov)[]
                {
                    ("V7_KilnWorkshop.png", new Vector3(-19.5f, 27.6f, 5.8f), new Vector3(-34.0f, 25.6f, 0.2f), 56f),
                    ("V8_QuayCraftClose.png", new Vector3(-20.8f, 7.6f, 77.2f), new Vector3(-40.5f, 5.2f, 57.5f), 58f),
                };
                foreach (var ex in m8ExtraShots)
                {
                    cam.Fov = ex.Fov;
                    cam.Position = ex.Pos;
                    cam.LookAt(ex.LookAt, Vector3.Up);
                    await SaveViewportPngAsync(vp, Path.Combine(outDir, ex.FileName));
                }
            }

            // Automated Walk-In Civic Interiors & SmartCameraOccluder Cutaway Verification
            VerifyWalkInCivicInteriors(masterplan);

            // Render V9_WalkInInteriorCutaway.png with 1.30m Player D inside Adventurer's Guild Hall
            if (!string.IsNullOrEmpty(outDir))
            {
                await RenderWalkInInteriorCutawayAsync(masterplan, vp, cam, Path.Combine(outDir, "V9_WalkInInteriorCutaway.png"));
            }

            // Reset roofs opaque before overview GPU benchmark
            ResetCanopiesOpaque();
            await RunGpuBenchmarkAsync(vp, cam);
        }

        private void ApplyV7ForgeYardGapFix(Node3D masterplan)
        {
            var fixRoot = new Node3D { Name = "MV2_V7_ForgeGapFixRoot" };
            masterplan.AddChild(fixRoot);

            // 1. Cobble pad fill bridging Kiln Yard edge (Z~4.0) to SW terrace cliff (Z~9.2) across X=[-54.5, -27.5]
            Shader? stoneShader = ResourceLoader.Exists(StoneCobbleShaderRes) ? GD.Load<Shader>(StoneCobbleShaderRes) : null;
            Material cobbleMat = stoneShader != null
                ? new ShaderMaterial { Shader = stoneShader }
                : new StandardMaterial3D { AlbedoColor = new Color(0.56f, 0.52f, 0.45f), Roughness = 0.88f, MetallicSpecular = 0.12f };
            if (cobbleMat is ShaderMaterial csm)
            {
                csm.SetShaderParameter("surface_mode", 5);
                csm.SetShaderParameter("base_color", new Color(0.36f, 0.30f, 0.22f));
            }
            var apronMesh = new BoxMesh { Size = new Vector3(27.0f, 4.35f, 5.8f) };
            apronMesh.SurfaceSetMaterial(0, cobbleMat);
            fixRoot.AddChild(new MeshInstance3D
            {
                Name = "V7_SW_CobblePadFill",
                Mesh = apronMesh,
                Position = new Vector3(-41.0f, 21.78f, 6.3f), // Top flush at Y=23.955m, safely above V9 ceiling (15.85m)
            });

            // 2. Sculpted stone retaining skirt sealing the SW drop along Z=8.6..9.3 (base Y=18.8m, well above V9 cam 16.4m)
            var skirtAXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, 0.05f, 0f)).ScaledLocal(new Vector3(0.95f, 0.55f, 0.85f)), new Vector3(-32.5f, 18.8f, 8.8f)),
                new(Basis.FromEuler(new Vector3(0f, -0.04f, 0f)).ScaledLocal(new Vector3(0.95f, 0.55f, 0.85f)), new Vector3(-45.5f, 18.8f, 8.8f)),
            };
            var skirtBXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, -0.02f, 0f)).ScaledLocal(new Vector3(0.95f, 0.55f, 0.85f)), new Vector3(-39.0f, 18.8f, 8.8f)),
                new(Basis.FromEuler(new Vector3(0f, 0.08f, 0f)).ScaledLocal(new Vector3(0.95f, 0.55f, 0.85f)), new Vector3(-52.0f, 18.8f, 8.7f)),
            };
            SpawnKitBatch(fixRoot, "MM_V7_RetainingSkirtA", "wall_face_a.glb", skirtAXfs, minRoughness: 0.88f, spec: 0.10f);
            SpawnKitBatch(fixRoot, "MM_V7_RetainingSkirtB", "wall_face_b.glb", skirtBXfs, minRoughness: 0.88f, spec: 0.10f);

            // 3. Mossy rock_large & rock_medium clusters grounding the SW arch corner & cobble apron edge (Z>=5.6, clear of Forge walk-in!)
            var v7RockLg = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0.05f, 0.45f, -0.04f)).ScaledLocal(new Vector3(1.55f, 1.35f, 1.45f)), new Vector3(-31.2f, 23.15f, 7.6f)),
                new(Basis.FromEuler(new Vector3(-0.04f, 1.75f, 0.05f)).ScaledLocal(new Vector3(1.65f, 1.45f, 1.50f)), new Vector3(-36.4f, 23.10f, 7.5f)),
                new(Basis.FromEuler(new Vector3(0.03f, 2.85f, -0.05f)).ScaledLocal(new Vector3(1.75f, 1.55f, 1.60f)), new Vector3(-42.5f, 23.05f, 7.4f)),
                new(Basis.FromEuler(new Vector3(-0.05f, 4.10f, 0.04f)).ScaledLocal(new Vector3(1.80f, 1.60f, 1.65f)), new Vector3(-48.5f, 23.05f, 7.2f)),
            };
            var v7RockMd = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0.04f, 0.95f, 0.03f)).ScaledLocal(new Vector3(1.45f, 1.25f, 1.35f)), new Vector3(-28.8f, 23.35f, 6.8f)),
                new(Basis.FromEuler(new Vector3(-0.04f, 2.25f, -0.03f)).ScaledLocal(new Vector3(1.40f, 1.20f, 1.35f)), new Vector3(-33.8f, 23.35f, 6.4f)),
                new(Basis.FromEuler(new Vector3(0.03f, 3.60f, 0.04f)).ScaledLocal(new Vector3(1.45f, 1.25f, 1.40f)), new Vector3(-39.6f, 23.30f, 6.2f)),
                new(Basis.FromEuler(new Vector3(-0.03f, 5.10f, -0.04f)).ScaledLocal(new Vector3(1.50f, 1.30f, 1.45f)), new Vector3(-45.8f, 23.25f, 5.9f)),
                new(Basis.FromEuler(new Vector3(0.05f, 1.30f, -0.03f)).ScaledLocal(new Vector3(1.55f, 1.40f, 1.50f)), new Vector3(-51.6f, 23.20f, 6.2f)),
            };
            SpawnKitBatch(fixRoot, "MM_V7_FixRocksLarge", "rock_large.glb", v7RockLg, minRoughness: 0.88f, spec: 0.10f);
            SpawnKitBatch(fixRoot, "MM_V7_FixRocksMedium", "rock_medium.glb", v7RockMd, minRoughness: 0.88f, spec: 0.10f);
        }

        private void RegisterCivicRoofCanopies(Node3D masterplan)
        {
            var defs = new (string NodeName, Rect2 Rect, float DeckY)[]
            {
                ("MV2_RoofCanopy_GuildHall", new Rect2(-57.5f, -0.5f, 23.0f, 17.5f), 15.85f),
                ("MV2_RoofCanopy_HarborInn", new Rect2(25.5f, 2.5f, 19.0f, 13.5f), 15.45f),
                ("MV2_RoofCanopy_ForgeWorkshop", new Rect2(-55.0f, -5.0f, 18.5f, 14.2f), 27.90f),
                ("MV2_RoofCanopy_SanctuaryVault", new Rect2(-13.0f, -78.5f, 26.0f, 13.5f), 45.20f),
            };
            foreach (var (nm, rect, deckY) in defs)
            {
                if (masterplan.FindChild(nm, true, false) is Node3D canopy)
                {
                    _roofCanopies[nm] = canopy;
                    _occluder.RegisterRoofOrCeilingCanopy(canopy, rect, deckY);
                }
            }
            Report($"registered 4 separable civic roof canopies with SmartCameraOccluder (count={_roofCanopies.Count})",
                _roofCanopies.Count == 4 && _occluder.RegisteredPropCount >= 4);
        }

        private static float GetCanopyTransparency(Node3D canopyRoot)
        {
            float maxT = 0f;
            foreach (Node ch in canopyRoot.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (ch is MeshInstance3D mi)
                    maxT = MathF.Max(maxT, mi.Visible ? mi.Transparency : 1.0f);
            }
            if (canopyRoot is MeshInstance3D selfMi)
                maxT = MathF.Max(maxT, selfMi.Visible ? selfMi.Transparency : 1.0f);
            return maxT;
        }

        private void ResetCanopiesOpaque()
        {
            _occluder.Update(5.0f, new Vector3(0f, 80f, 180f), new Vector3(0f, 80f, 185f));
        }

        private static Vector3 LocalToWorld(Vector3 center, float yaw, float lx, float ly, float lz)
        {
            float cy = MathF.Cos(yaw), sy = MathF.Sin(yaw);
            return new Vector3(
                center.X + cy * lx + sy * lz,
                center.Y + ly,
                center.Z - sy * lx + cy * lz
            );
        }

        private WalkInLandmarkSpec[] GetWalkInSpecs()
        {
            var gC = new Vector3(-46.0f, 11.50f, 8.2f);
            float gY = 0.10f;
            var hC = new Vector3(35.0f, 11.50f, 8.8f);
            float hY = -0.10f;
            var fC = new Vector3(-46.0f, 24.00f, 2.0f);
            float fY = 0.06f;

            return new[]
            {
                new WalkInLandmarkSpec(
                    "AdventurersGuildHall",
                    "MV2_RoofCanopy_GuildHall",
                    new Rect2(-57.5f, -0.5f, 23.0f, 17.5f),
                    15.85f,
                    LocalToWorld(gC, gY, 0f, 0.02f, 12.2f),
                    LocalToWorld(gC, gY, 0f, 0.04f, 7.2f),
                    LocalToWorld(gC, gY, 0f, 0.04f, 1.5f),
                    LocalToWorld(gC, gY, 0f, 5.5f, 18.5f),
                    LocalToWorld(gC, gY, -6.5f, 11.5f, 12.5f)
                ),
                new WalkInLandmarkSpec(
                    "HarborHearthInn",
                    "MV2_RoofCanopy_HarborInn",
                    new Rect2(25.5f, 2.5f, 19.0f, 13.5f),
                    15.45f,
                    LocalToWorld(hC, hY, 0f, 0.02f, 11.0f),
                    LocalToWorld(hC, hY, 0f, 0.04f, 5.2f),
                    LocalToWorld(hC, hY, 0f, 0.04f, 0.5f),
                    LocalToWorld(hC, hY, 0f, 5.5f, 17.0f),
                    LocalToWorld(hC, hY, 6.0f, 10.5f, 11.5f)
                ),
                new WalkInLandmarkSpec(
                    "CraftForgeWorkshop",
                    "MV2_RoofCanopy_ForgeWorkshop",
                    new Rect2(-55.0f, -5.0f, 18.5f, 14.2f),
                    27.90f,
                    LocalToWorld(fC, fY, 12.2f, 0.02f, 1.8f),
                    LocalToWorld(fC, fY, 7.6f, 0.04f, 1.8f),
                    LocalToWorld(fC, fY, 1.2f, 0.04f, 1.8f),
                    LocalToWorld(fC, fY, 18.5f, 5.5f, 1.8f),
                    LocalToWorld(fC, fY, 11.5f, 10.5f, 9.0f)
                ),
                new WalkInLandmarkSpec(
                    "BellSanctuaryVault",
                    "MV2_RoofCanopy_SanctuaryVault",
                    new Rect2(-13.0f, -78.5f, 26.0f, 13.5f),
                    45.20f,
                    new Vector3(0.0f, 37.80f, -61.9f),
                    new Vector3(0.0f, 37.82f, -63.6f),
                    new Vector3(0.0f, 37.82f, -70.0f),
                    new Vector3(0.0f, 44.0f, -56.0f),
                    new Vector3(-7.0f, 49.5f, -58.0f)
                ),
            };
        }

        private void VerifyWalkInCivicInteriors(Node3D masterplan)
        {
            PhysicsDirectSpaceState3D? space = masterplan.GetWorld3D()?.DirectSpaceState;
            if (space == null) return;

            int walkOk = 0;
            int cutOk = 0;
            var specs = GetWalkInSpecs();

            foreach (var spec in specs)
            {
                if (!_roofCanopies.TryGetValue(spec.CanopyNodeName, out Node3D? canopy))
                {
                    Report($"walk-in {spec.Name} canopy node missing", false);
                    continue;
                }

                // 1. Outside check: canopy must remain opaque (<= 0.05)
                for (int k = 0; k < 6; k++)
                    _occluder.Update(0.5f, spec.ExtCamPos, spec.ExtPos + new Vector3(0f, 1.25f, 0f));
                float extTransp = GetCanopyTransparency(canopy);

                // 2. Walk 1.30m probe from ExtPos -> ThresholdPos -> InsidePos
                var pts = new[] { spec.ExtPos, spec.ThresholdPos, spec.InsidePos };
                bool blocked = false;
                float maxStep = 0f;
                float prevY = float.NaN;

                for (int sIdx = 0; sIdx < pts.Length - 1; sIdx++)
                {
                    Vector3 a = pts[sIdx], b = pts[sIdx + 1];
                    int steps = Math.Max(4, (int)MathF.Ceiling(a.DistanceTo(b) / 0.25f));
                    for (int s = 0; s <= steps; s++)
                    {
                        Vector3 p = a.Lerp(b, (float)s / steps);
                        float topScan = (float.IsNaN(prevY) ? p.Y : prevY) + 1.4f;
                        var qDown = PhysicsRayQueryParameters3D.Create(new Vector3(p.X, topScan, p.Z), new Vector3(p.X, p.Y - 3.0f, p.Z));
                        var hit = space.IntersectRay(qDown);
                        if (hit == null || hit.Count == 0)
                        {
                            GD.Print($"{Tag}   DBG   {spec.Name} NO_FLOOR at ({p.X:F2},{p.Z:F2})");
                            blocked = true;
                            break;
                        }
                        float hitY = hit["position"].AsVector3().Y;
                        if (!float.IsNaN(prevY))
                            maxStep = MathF.Max(maxStep, MathF.Abs(hitY - prevY));
                        if (s < steps)
                        {
                            Vector3 pNext = a.Lerp(b, (float)(s + 1) / steps);
                            var qHoriz = PhysicsRayQueryParameters3D.Create(
                                new Vector3(p.X, hitY + 0.65f, p.Z),
                                new Vector3(pNext.X, hitY + 0.65f, pNext.Z)
                            );
                            var hHit = space.IntersectRay(qHoriz);
                            if (hHit != null && hHit.Count > 0)
                            {
                                string own = (hHit.TryGetValue("collider", out Variant bc) && bc.AsGodotObject() is Node bn) ? (bn.GetParent()?.Name.ToString() ?? bn.Name.ToString()) : "?";
                                GD.Print($"{Tag}   DBG   {spec.Name} DOOR_BLOCK at {hHit["position"].AsVector3()} owner={own}");
                                blocked = true;
                                break;
                            }
                        }
                        prevY = hitY;
                    }
                    if (blocked) break;
                }

                bool isWalkable = !blocked && maxStep <= 0.14f;
                if (isWalkable) walkOk++;

                // 3. Inside cutaway check: canopy transparency must reach >= 0.70
                for (int k = 0; k < 6; k++)
                    _occluder.Update(0.5f, spec.InCamPos, spec.InsidePos + new Vector3(0f, 1.25f, 0f));
                float inTransp = GetCanopyTransparency(canopy);
                bool isCut = extTransp <= 0.05f && inTransp >= 0.70f;
                if (isCut) cutOk++;

                Report($"walk-in {spec.Name} (walkable={isWalkable}, maxStep={maxStep:F2}m, extAlpha={extTransp:F2}, inCut={inTransp:F2})",
                    isWalkable && isCut);
                ResetCanopiesOpaque();
            }

            bool allPass = walkOk == 4 && cutOk == 4;
            GD.Print($"{Tag} WALKIN_CHECK buildings=4 walkable={walkOk} cutaway={cutOk} {(allPass ? "PASS" : "FAIL")}");
            Report($"WALKIN_CHECK 4/4 civic interiors walkable & roof-cutaway", allPass);
        }

        private async Task RenderWalkInInteriorCutawayAsync(Node3D masterplan, SubViewport vp, Camera3D cam, string outPath)
        {
            var guildSpec = GetWalkInSpecs()[0];
            var gCenter = new Vector3(-46.0f, 11.50f, 8.2f);
            const float gYaw = 0.10f;
            Vector3 playerPos = LocalToWorld(gCenter, gYaw, 0.4f, 0.06f, 1.5f);

            // Spawn 1.30m Player D inside Adventurer's Guild Hall + Receptionist Clerk behind counter
            var interiorFolk = new (string Name, Vector3 Pos, float YawDeg, Color Hair)[]
            {
                ("PlayerD_WalkIn_GuildHall", playerPos, 158f, CharacterCustomization.MaroChestnut),
                ("NPC_GuildClerk_WalkIn", LocalToWorld(gCenter, gYaw, -0.3f, 0.06f, -4.85f), 6f, CharacterCustomization.LindeSilver),
            };
            foreach (var f in interiorFolk)
            {
                var iv = new EntityView(EntityKind.Npc, PipelineCharVerify.MaroGirlKey);
                iv.Root.Name = f.Name;
                masterplan.AddChild(iv.Root);
                float nh = MeasureSkeletonHeight(iv.Root);
                if (nh > 0.1f)
                    iv.Root.Scale = Vector3.One * (1.30f / nh);
                CharacterCustomization.SetHairColor(iv.Root, f.Hair);
                iv.Root.GlobalPosition = f.Pos;
                iv.Root.Rotation = new Vector3(0f, Mathf.DegToRad(f.YawDeg), 0f);
                iv.Animation.Update(true, Vector3.Zero);
                foreach (Label3D lbl in iv.Root.FindChildren("*", "Label3D", true, false).OfType<Label3D>())
                    lbl.Visible = false;
                if (iv.Root.FindChild("OverheadHpBg", true, false) is Node3D hpBg) hpBg.Visible = false;
                if (iv.Root.FindChild("OverheadHpFill", true, false) is Node3D hpFill) hpFill.Visible = false;
            }

            // 3rd-person isometric camera framed tightly inside Guild Hall (zero outer void or adjacent roof overlap!)
            cam.Fov = 58f;
            cam.Position = LocalToWorld(gCenter, gYaw, 3.0f, 4.9f, 4.2f);
            cam.LookAt(LocalToWorld(gCenter, gYaw, -0.3f, 0.85f, -3.2f), Vector3.Up);

            for (int k = 0; k < 8; k++)
                _occluder.Update(0.5f, cam.Position, playerPos + new Vector3(0f, 1.25f, 0f));

            if (_roofCanopies.TryGetValue(guildSpec.CanopyNodeName, out Node3D? canopy) && canopy != null)
            {
                float t = GetCanopyTransparency(canopy);
                Report($"V9 Guild Hall roof cutaway active (transparency={t:F2} >= 0.70)", t >= 0.70f);
            }

            await SaveViewportPngAsync(vp, outPath);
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

        private void VerifyPrototypeDBounds(Node3D masterplan)
        {
            var terrainAabb = ComputeWorldAabb(masterplan.FindChild("MV2_ValleyTerrain", true, false));
            var sanctuaryAabb = ComputeWorldAabb(masterplan.FindChild("MV2_BellSanctuaryCrown", true, false));
            var riverAabb = ComputeWorldAabb(masterplan.FindChild("MV2_RiverWater", true, false));
            var housesTerraAabb = ComputeWorldAabb(masterplan.FindChild("MV2_TownHouses_Terracotta", true, false));
            var housesBlueAabb = ComputeWorldAabb(masterplan.FindChild("MV2_TownHouses_BlueSlate", true, false));
            var plazaAabb = ComputeWorldAabb(masterplan.FindChild("MV2_RoadsAndPlazas", true, false));

            Report(
                $"valley + mountain basin span >= 800m x 800m (got {terrainAabb.Size.X:F1}x{terrainAabb.Size.Z:F1}m, maxY={terrainAabb.End.Y:F1}m)",
                terrainAabb.Size.X >= 800f && terrainAabb.Size.Z >= 800f
            );

            float sanctuaryHeight = sanctuaryAabb.Size.Y;
            Report(
                $"Bell Tower Sanctuary height in Prototype D [24..30 m] (base={sanctuaryAabb.Position.Y:F2}m, top={sanctuaryAabb.End.Y:F2}m, height={sanctuaryHeight:F2}m)",
                sanctuaryHeight >= 24.0f && sanctuaryHeight <= 30.0f && sanctuaryAabb.Position.Y >= 22.0f
            );

            Report(
                $"river non-circular South valley placement (minZ={riverAabb.Position.Z:F1}m > -5m, maxZ={riverAabb.End.Z:F1}m)",
                riverAabb.Position.Z > -5.0f && riverAabb.End.Z > 60.0f
            );

            Aabb townCore = housesTerraAabb.Merge(housesBlueAabb);
            Report(
                $"active town core houses bounded within ~260m x 260m (span {townCore.Size.X:F1}x{townCore.Size.Z:F1}m)",
                townCore.Size.X <= 265f && townCore.Size.Z <= 265f
            );

            Report(
                $"roads/plazas climb from Tier 0 quay (minY={plazaAabb.Position.Y:F2}m) to Tier 3 sanctuary (maxY={plazaAabb.End.Y:F2}m)",
                plazaAabb.Position.Y <= 3.0f && plazaAabb.End.Y >= 22.0f
            );
        }

        private void SpawnM7MaroFolkNpcs(Node3D masterplan)
        {
            AssetRegistry? reg = AssetRegistry.Instance;
            ResolveTier tier = ResolveTier.Capsule;
            reg?.Resolve(PipelineCharVerify.MaroGirlKey, out tier);
            Report($"maro_folk_girl resolves to Bespoke tier (got {tier})", tier == ResolveTier.Bespoke);
            if (tier != ResolveTier.Bespoke)
                return;

            IReadOnlyDictionary<string, string>? animOverrides = reg?.ResolveAnimOverrides(PipelineCharVerify.MaroGirlKey);
            IReadOnlyDictionary<string, IReadOnlyList<string>>? animVariants = reg?.ResolveAnimVariants(PipelineCharVerify.MaroGirlKey);

            var placements = new (string Label, float X, float Z, float YawDeg, float FallbackY, float MinY, float MaxY, string Pose, double NormT, Color Hair)[]
            {
                ("NPC_Quay_Adventurer", -45.8f, 67.2f, -135f, 3.20f, 2.8f, 3.6f, "idle", 0.25, CharacterCustomization.MaroChestnut),
                ("NPC_Quay_Merchant", -34.8f, 57.5f, 32f, 3.20f, 2.8f, 3.6f, "idle", 0.48, CharacterCustomization.SolarBlonde),
                ("NPC_Quay_Shopper", -47.2f, 65.8f, 55f, 3.20f, 2.8f, 3.6f, "walk", 0.36, CharacterCustomization.LindeSilver),
                ("NPC_Quay_DockWatch", -25.8f, 59.8f, -150f, 3.20f, 2.8f, 3.6f, "idle", 0.62, CharacterCustomization.CrimsonRose),
                ("NPC_Bridge_North", 19.2f, 42.8f, -118f, 5.20f, 4.4f, 6.2f, "walk", 0.42, CharacterCustomization.SilmeAzure),
                ("NPC_Bridge_South", 43.2f, 85.4f, 45f, 4.65f, 4.2f, 5.4f, "walk", 0.55, CharacterCustomization.ShadowViolet),
                ("NPC_Plaza_FountainE", 4.2f, -5.8f, -108f, 24.00f, 23.6f, 24.4f, "idle", 0.30, CharacterCustomization.MaroChestnut),
                ("NPC_Plaza_FountainS", -2.2f, 2.2f, 165f, 24.00f, 23.6f, 24.4f, "walk", 0.50, CharacterCustomization.LindeSilver),
                ("NPC_Forge_Artisan", -35.2f, 3.6f, -75f, 24.00f, 23.6f, 24.5f, "idle", 0.35, CharacterCustomization.CrimsonRose),
                ("NPC_Forge_Apprentice", -28.0f, 3.4f, 148f, 24.00f, 23.6f, 24.5f, "walk", 0.22, CharacterCustomization.SolarBlonde),
                ("NPC_Terrace_Visitor", -3.2f, -39.2f, 174f, 30.00f, 29.6f, 30.4f, "walk", 0.44, CharacterCustomization.SilmeAzure),
                ("NPC_Sanctuary_Pilgrim", 5.8f, -59.2f, 170f, 36.00f, 35.6f, 36.5f, "idle", 0.60, CharacterCustomization.ShadowViolet),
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

            bool heightChecked = false;
            int spawned = 0;
            foreach (var p in placements)
            {
                float groundY = RaycastGroundY(masterplan, p.X, p.Z, p.FallbackY);
                var view = new EntityView(EntityKind.Npc, PipelineCharVerify.MaroGirlKey);
                view.Root.Name = p.Label;
                masterplan.AddChild(view.Root);

                float nativeH = MeasureSkeletonHeight(view.Root);
                if (nativeH > 0.1f)
                    view.Root.Scale = Vector3.One * (1.30f / nativeH);
                CharacterCustomization.SetHairColor(view.Root, p.Hair);

                Report($"{p.Label} grounded on surface (Y={groundY:F2}m in [{p.MinY:F1}, {p.MaxY:F1}])",
                    groundY >= p.MinY && groundY <= p.MaxY);

                view.Root.GlobalPosition = new Vector3(p.X, groundY, p.Z);
                view.Root.Rotation = new Vector3(0f, Mathf.DegToRad(p.YawDeg), 0f);

                if (animOverrides != null && FindAnimPlayer(view.Root) is { } ap)
                {
                    var ctrl = new AnimationController(view.Root, animOverrides, animVariants);
                    ctrl.Update(true, p.Pose == "walk" ? new Vector3(0f, 0f, 0.8f) : Vector3.Zero);
                    ap.Seek(ap.CurrentAnimationLength * p.NormT, true);
                    ap.Pause();
                }
                else
                {
                    view.Animation.Update(true, p.Pose == "walk" ? new Vector3(0f, 0f, 0.8f) : Vector3.Zero);
                }

                foreach (Label3D lbl in view.Root.FindChildren("*", "Label3D", true, false).OfType<Label3D>())
                    lbl.Visible = false;
                if (view.Root.FindChild("OverheadHpBg", true, false) is Node3D hpBg)
                    hpBg.Visible = false;
                if (view.Root.FindChild("OverheadHpFill", true, false) is Node3D hpFill)
                    hpFill.Visible = false;

                if (!heightChecked)
                {
                    float scaledH = MeasureSkeletonHeight(view.Root);
                    Report($"maro_folk_girl normalized height == 1.30 m (native={nativeH:F3} m, scaled={scaledH:F3} m)",
                        scaledH >= 1.28f && scaledH <= 1.32f);
                    heightChecked = true;
                }
                spawned++;
            }
            Report($"M7 Maro Folk NPCs spawned & grounded (count={spawned} in [10, 14])", spawned >= 10 && spawned <= 14);
        }

        private void VerifyWalkabilityContinuity(Node3D masterplan)
        {
            PhysicsDirectSpaceState3D? space = masterplan.GetWorld3D()?.DirectSpaceState;
            if (space == null)
                return;

            var routes = new (string Name, Vector2[] Pts)[]
            {
                ("SouthForecourt->Bridge->NorthBridgehead", new[]
                {
                    new Vector2(48.00f, 86.00f), new Vector2(43.51f, 82.11f), new Vector2(37.89f, 77.24f),
                    new Vector2(32.30f, 72.34f), new Vector2(29.51f, 67.36f), new Vector2(30.17f, 61.45f),
                    new Vector2(31.78f, 54.21f), new Vector2(29.88f, 47.15f), new Vector2(25.89f, 42.79f),
                    new Vector2(20.73f, 39.88f), new Vector2(13.50f, 38.20f),
                }),
                ("NorthBridgehead->CurvedQuay", new[]
                {
                    new Vector2(13.50f, 38.20f), new Vector2(8.01f, 37.48f), new Vector2(2.49f, 37.21f),
                    new Vector2(-3.04f, 37.47f), new Vector2(-8.34f, 38.96f), new Vector2(-13.22f, 41.57f),
                    new Vector2(-17.66f, 44.86f), new Vector2(-21.57f, 48.77f), new Vector2(-24.91f, 53.18f),
                    new Vector2(-28.18f, 57.65f), new Vector2(-31.83f, 61.80f), new Vector2(-36.20f, 65.17f),
                    new Vector2(-41.14f, 67.66f), new Vector2(-46.32f, 69.62f), new Vector2(-51.68f, 70.96f),
                    new Vector2(-57.02f, 70.10f), new Vector2(-60.95f, 66.24f), new Vector2(-64.50f, 62.00f),
                }),
                ("NorthBridgehead->SouthGate->Tier1", new[]
                {
                    new Vector2(13.5f, 38.2f), new Vector2(9.2f, 34.0f), new Vector2(7.8f, 26.5f), new Vector2(6.2f, 20.5f), new Vector2(4.5f, 16.5f),
                }),
                ("Quay->Tier1_Stairs", new[]
                {
                    new Vector2(-14.0f, 39.5f), new Vector2(-14.0f, 16.5f),
                }),
                ("Plaza->Terrace1->StageB->Terrace2->StageC->Sanctuary", new[]
                {
                    new Vector2(7.5f, -8.2f), new Vector2(7.5f, -14.7f), new Vector2(-2.0f, -14.7f), new Vector2(-2.0f, -22.2f),
                    new Vector2(-10.5f, -22.2f), new Vector2(-10.5f, -34.8f), new Vector2(10.5f, -34.8f), new Vector2(10.5f, -46.8f),
                    new Vector2(-8.5f, -46.8f), new Vector2(-8.5f, -58.2f),
                }),
            };

            foreach (var (rName, pts) in routes)
            {
                float maxStepDelta = 0f;
                bool blocked = false;
                bool terrainPoke = false;
                float prevY = float.NaN;

                for (int i = 0; i < pts.Length - 1; i++)
                {
                    Vector2 a = pts[i], b = pts[i + 1];
                    int steps = Math.Max(2, (int)MathF.Ceiling(a.DistanceTo(b) / 0.25f));
                    for (int s = 0; s <= steps; s++)
                    {
                        Vector2 p = a.Lerp(b, (float)s / steps);
                        float topScan = float.IsNaN(prevY) ? (p.Y > 60f ? 8.5f : 42f) : prevY + 1.8f;
                        var qDown = PhysicsRayQueryParameters3D.Create(new Vector3(p.X, topScan, p.Y), new Vector3(p.X, -5f, p.Y));
                        var hit = space.IntersectRay(qDown);
                        if (hit == null || hit.Count == 0 || !hit.TryGetValue("position", out Variant posV))
                        {
                            GD.Print($"{Tag}   DBG   {rName} NO_GROUND at ({p.X:F2}, {p.Y:F2}) topScan={topScan:F2}");
                            blocked = true;
                            break;
                        }
                        float hitY = posV.AsVector3().Y;
                        string hitOwner = "";
                        if (hit.TryGetValue("collider", out Variant colV) && colV.AsGodotObject() is Node colNode)
                        {
                            hitOwner = colNode.GetParent()?.Name.ToString() ?? colNode.Name.ToString();
                            if (hitOwner.Contains("MV2_ValleyTerrain", StringComparison.Ordinal))
                            {
                                terrainPoke = true;
                                GD.Print($"{Tag}   DBG   {rName} TERRAIN_POKE at ({p.X:F2}, {hitY:F2}, {p.Y:F2})");
                            }
                        }
                        if (!float.IsNaN(prevY))
                        {
                            float delta = MathF.Abs(hitY - prevY);
                            if (delta > 0.28f)
                                GD.Print($"{Tag}   DBG   {rName} STEP_JUMP {delta:F2}m at ({p.X:F2}, {p.Y:F2}) prevY={prevY:F2} hitY={hitY:F2} owner={hitOwner}");
                            maxStepDelta = MathF.Max(maxStepDelta, delta);
                        }

                        if (s < steps)
                        {
                            Vector2 pNext = a.Lerp(b, (float)(s + 1) / steps);
                            Vector3 wStart = new Vector3(p.X, hitY + 0.55f, p.Y);
                            Vector3 wEnd = new Vector3(pNext.X, hitY + 0.55f, pNext.Y);
                            if (wStart.DistanceTo(wEnd) > 0.05f)
                            {
                                var qHoriz = PhysicsRayQueryParameters3D.Create(wStart, wEnd);
                                var hHit = space.IntersectRay(qHoriz);
                                if (hHit != null && hHit.Count > 0)
                                {
                                    string bOwn = (hHit.TryGetValue("collider", out Variant bc) && bc.AsGodotObject() is Node bn) ? (bn.GetParent()?.Name.ToString() ?? bn.Name.ToString()) : "?";
                                    Vector3 bp = hHit["position"].AsVector3();
                                    GD.Print($"{Tag}   DBG   {rName} HORIZ_BLOCK at ({bp.X:F2}, {bp.Y:F2}, {bp.Z:F2}) owner={bOwn}");
                                    blocked = true;
                                }
                            }
                        }
                        prevY = hitY;
                    }
                    if (blocked) break;
                }

                Report(
                    $"walkable route {rName} unobstructed & seam-smooth (maxStep={maxStepDelta:F2}m <= 0.28m, blocked={blocked}, terrainPoke={terrainPoke})",
                    !blocked && !terrainPoke && maxStepDelta <= 0.28f
                );
            }

            var bridgeSamples = new (Vector2 Center, Vector2 Right)[]
            {
                (new Vector2(24.67f, 41.95f), new Vector2(-0.543f, 0.840f)),
                (new Vector2(31.57f, 51.26f), new Vector2(-0.976f, 0.220f)),
                (new Vector2(29.51f, 67.36f), new Vector2(-0.999f, 0.045f)),
                (new Vector2(39.01f, 78.21f), new Vector2(-0.653f, 0.758f)),
            };
            bool allParapetsSolid = true;
            foreach (var (c, r) in bridgeSamples)
            {
                var qDeck = PhysicsRayQueryParameters3D.Create(new Vector3(c.X, 25f, c.Y), new Vector3(c.X, 0f, c.Y));
                var hDeck = space.IntersectRay(qDeck);
                if (hDeck == null || hDeck.Count == 0) { allParapetsSolid = false; break; }
                float deckY = hDeck["position"].AsVector3().Y;
                foreach (float side in new[] { -1f, 1f })
                {
                    Vector2 outEdge = c + r.Normalized() * (side * 6.8f);
                    var qWall = PhysicsRayQueryParameters3D.Create(
                        new Vector3(c.X, deckY + 1.02f, c.Y),
                        new Vector3(outEdge.X, deckY + 1.02f, outEdge.Y)
                    );
                    var hWall = space.IntersectRay(qWall);
                    if (hWall == null || hWall.Count == 0)
                    {
                        GD.Print($"{Tag}   DBG   PARAPET_MISS c=({c.X:F2},{c.Y:F2}) deckY={deckY:F2} side={side}");
                        allParapetsSolid = false;
                    }
                }
            }
            Report("bridge side parapets solid >= 1.0m on both edges across curved span", allParapetsSolid);
        }

        private void VerifySightlines(Node3D masterplan)
        {
            PhysicsDirectSpaceState3D? space = masterplan.GetWorld3D()?.DirectSpaceState;
            if (!Report("physics space available for EnvRenderPreGate sightline checks", space != null))
                return;

            foreach (CameraShot shot in CanonicalShots)
            {
                SightlineResult sl = EnvRenderPreGate.CheckCameraSightline(
                    space!,
                    shot.CamPos,
                    shot.SightlineTarget,
                    maxOcclusionRatio: 0.0f
                );
                Report(
                    $"sightline clear ({shot.Id}: blocked={sl.BlockedRayCount}/{sl.TotalRayCount}, occl={sl.OcclusionRatio:P0}, blocker={sl.BlockingColliderName ?? "none"})",
                    sl.Passed
                );
            }
        }

        private async Task RunGpuBenchmarkAsync(SubViewport vp, Camera3D cam)
        {
            DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
            Engine.MaxFps = 0;

            Rid vpRid = vp.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);

            CameraShot overview = CanonicalShots[4];
            cam.Fov = overview.Fov;
            cam.Position = overview.CamPos;
            cam.LookAt(overview.LookAt, Vector3.Up);

            for (int w = 0; w < 8; w++)
            {
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
            }

            const int samples = 30;
            var gpuSamples = new List<float>(samples);
            var wallSamples = new List<float>(samples);
            long draws = 0;
            long prims = 0;

            for (int f = 0; f < samples; f++)
            {
                var sw = System.Diagnostics.Stopwatch.StartNew();
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
                sw.Stop();

                float wallMs = (float)sw.Elapsed.TotalMilliseconds;
                float vpGpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeGpu(vpRid);
                float vpCpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeCpu(vpRid);
                float setupCpu = (float)RenderingServer.GetFrameSetupTimeCpu();
                float gpuMs = vpGpu > 0.01f ? vpGpu : Math.Max(0.05f, wallMs - (vpCpu + setupCpu));

                gpuSamples.Add(gpuMs);
                wallSamples.Add(wallMs);

                draws = RenderingServer.ViewportGetRenderInfo(
                    vpRid,
                    RenderingServer.ViewportRenderInfoType.Visible,
                    RenderingServer.ViewportRenderInfo.DrawCallsInFrame
                );
                prims = RenderingServer.ViewportGetRenderInfo(
                    vpRid,
                    RenderingServer.ViewportRenderInfoType.Visible,
                    RenderingServer.ViewportRenderInfo.PrimitivesInFrame
                );
                if (draws == 0)
                {
                    draws = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalDrawCallsInFrame);
                    prims = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalPrimitivesInFrame);
                }
            }

            gpuSamples.Sort();
            wallSamples.Sort();
            float gpuMedMs = gpuSamples[samples / 2];
            float wallMedMs = wallSamples[samples / 2];

            GD.Print($"{Tag} PERF gpu_med_ms={gpuMedMs:F2} wall_med_ms={wallMedMs:F2} draw_calls={draws} primitives={prims}");
            Report($"GPU median frame time <= 25.0 ms (got {gpuMedMs:F2} ms)", gpuMedMs <= 25.0f);
            Report($"Visible draw calls <= 2500 (got {draws})", draws > 0 && draws <= 2500);
        }

        private async Task SaveViewportPngAsync(SubViewport vp, string path)
        {
            for (int i = 0; i < 4; i++)
                await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            Image img = vp.GetTexture().GetImage();
            Error err = img.GetWidth() > 0 ? img.SavePng(path) : Error.Failed;
            Report($"rendered {path} ({img.GetWidth()}x{img.GetHeight()})", err == Error.Ok);
        }

        private static int AttachStaticColliders(Node root)
        {
            int count = 0;
            var stack = new Stack<Node>();
            stack.Push(root);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                foreach (Node c in n.GetChildren())
                    stack.Push(c);
                if (n is MeshInstance3D mi && mi.Mesh != null)
                {
                    string nm = mi.Name.ToString();
                    if (nm == "MV2_RiverWater" || nm == "MV2_Waterfalls" || nm == "MV2_TreesAndFoliage"
                        || nm.StartsWith("MV2_RoofCanopy_", StringComparison.Ordinal))
                        continue;
                    mi.CreateTrimeshCollision();
                    count++;
                }
            }
            return count;
        }

        private static float RaycastGroundY(Node3D masterplan, float x, float z, float fallbackY)
        {
            PhysicsDirectSpaceState3D? space = masterplan.GetWorld3D()?.DirectSpaceState;
            if (space == null)
                return fallbackY;
            var query = PhysicsRayQueryParameters3D.Create(new Vector3(x, 80f, z), new Vector3(x, -10f, z));
            var hit = space.IntersectRay(query);
            if (hit != null && hit.Count > 0 && hit.TryGetValue("position", out Variant posVar))
                return posVar.AsVector3().Y;
            return fallbackY;
        }

        private static Aabb ComputeWorldAabb(Node? node)
        {
            var result = new Aabb();
            bool hasAny = false;
            if (node == null)
                return result;

            var stack = new Stack<Node>();
            stack.Push(node);
            while (stack.Count > 0)
            {
                Node cur = stack.Pop();
                foreach (Node c in cur.GetChildren())
                    stack.Push(c);
                if (cur is MeshInstance3D mi && mi.Mesh != null)
                {
                    Aabb local = mi.GetAabb();
                    Transform3D xf = mi.GlobalTransform;
                    for (int corner = 0; corner < 8; corner++)
                    {
                        var pt = new Vector3(
                            (corner & 1) != 0 ? local.End.X : local.Position.X,
                            (corner & 2) != 0 ? local.End.Y : local.Position.Y,
                            (corner & 4) != 0 ? local.End.Z : local.Position.Z
                        );
                        Vector3 wpt = xf * pt;
                        if (!hasAny)
                        {
                            result = new Aabb(wpt, Vector3.Zero);
                            hasAny = true;
                        }
                        else
                        {
                            result = result.Expand(wpt);
                        }
                    }
                }
                else if (cur is MultiMeshInstance3D mmi && mmi.Multimesh?.Mesh != null)
                {
                    Aabb local = mmi.Multimesh.Mesh.GetAabb();
                    Transform3D nodeXf = mmi.GlobalTransform;
                    for (int idx = 0; idx < mmi.Multimesh.InstanceCount; idx++)
                    {
                        Transform3D ixf = nodeXf * mmi.Multimesh.GetInstanceTransform(idx);
                        for (int corner = 0; corner < 8; corner++)
                        {
                            var pt = new Vector3(
                                (corner & 1) != 0 ? local.End.X : local.Position.X,
                                (corner & 2) != 0 ? local.End.Y : local.Position.Y,
                                (corner & 4) != 0 ? local.End.Z : local.Position.Z
                            );
                            Vector3 wpt = ixf * pt;
                            if (!hasAny)
                            {
                                result = new Aabb(wpt, Vector3.Zero);
                                hasAny = true;
                            }
                            else
                            {
                                result = result.Expand(wpt);
                            }
                        }
                    }
                }
            }
            return result;
        }

        private void ApplyM4ShaderMaterials(Node3D masterplan)
        {
            Shader? stoneShader = ResourceLoader.Exists(StoneCobbleShaderRes) ? GD.Load<Shader>(StoneCobbleShaderRes) : null;
            Shader? waterShader = ResourceLoader.Exists(WaterShaderRes) ? GD.Load<Shader>(WaterShaderRes) : null;
            Shader? townShader = ResourceLoader.Exists(TownMasonryShaderRes) ? GD.Load<Shader>(TownMasonryShaderRes) : null;
            Shader? hillsShader = ResourceLoader.Exists(HillsFoliageShaderRes) ? GD.Load<Shader>(HillsFoliageShaderRes) : null;

            Report($"loaded M4/M8 shaders (stone={stoneShader != null}, water={waterShader != null}, town={townShader != null}, hills={hillsShader != null})",
                stoneShader != null && waterShader != null && townShader != null && hillsShader != null);

            var cache = new Dictionary<string, ShaderMaterial>(StringComparer.Ordinal);
            ShaderMaterial? GetOrCreateM4Material(string rname, StandardMaterial3D? std, string meshName)
            {
                bool isSanctuary = meshName == "MV2_BellSanctuaryCrown" && rname == "MV2_SlateBlueRoof";
                bool isHouseBlue = meshName == "MV2_TownHouses_BlueSlate" && rname == "MV2_SlateBlueRoof";
                string cacheKey = isSanctuary ? $"{rname}__Crown" : (isHouseBlue ? $"{rname}__House" : rname);
                if (cache.TryGetValue(cacheKey, out ShaderMaterial? cached))
                    return cached;

                Color baseCol = std?.AlbedoColor ?? Colors.White;
                ShaderMaterial? sm = null;

                if (hillsShader != null && rname is "MV2_ValleyTerrainVC" or "MV2_LeafGreen" or "MV2_LeafSunnyLime"
                    or "MV2_LeafAutumnGold" or "MV2_LeafCypress" or "MV2_BlossomPink" or "MV2_FlowerViolet")
                {
                    int mode = rname switch
                    {
                        "MV2_LeafGreen" => 1,
                        "MV2_LeafSunnyLime" => 2,
                        "MV2_LeafAutumnGold" => 3,
                        "MV2_LeafCypress" => 4,
                        "MV2_BlossomPink" => 5,
                        "MV2_FlowerViolet" => 6,
                        _ => 0,
                    };
                    sm = new ShaderMaterial { Shader = hillsShader, ResourceName = rname };
                    sm.SetShaderParameter("surface_mode", mode);
                }
                else if (waterShader != null && rname is "MV2_RiverTurquoise" or "MV2_RiverShallow" or "MV2_WaterfallCyan" or "MV2_WaterfallFoam")
                {
                    int mode = rname switch
                    {
                        "MV2_RiverShallow" => 1,
                        "MV2_WaterfallCyan" => 2,
                        "MV2_WaterfallFoam" => 3,
                        _ => 0,
                    };
                    sm = new ShaderMaterial { Shader = waterShader, ResourceName = rname };
                    sm.SetShaderParameter("water_mode", mode);
                }
                else if (stoneShader != null && rname is "MV2_WarmCliffStone" or "MV2_MossyCliffRock" or "MV2_CreamLimestone"
                    or "MV2_WarmStoneTrim" or "MV2_ShadedMasonry" or "MV2_SunlitCobble" or "MV2_CobbleVariation"
                    or "MV2_PlazaFlagstone" or "MV2_StairTreadWarm" or "MV2_StairRiserWarm" or "MV2_CountryDirtRoad")
                {
                    int mode = rname switch
                    {
                        "MV2_WarmCliffStone" => 0,
                        "MV2_MossyCliffRock" => 1,
                        "MV2_CreamLimestone" => 2,
                        "MV2_WarmStoneTrim" => 3,
                        "MV2_ShadedMasonry" => 4,
                        "MV2_SunlitCobble" or "MV2_CobbleVariation" => 5,
                        "MV2_PlazaFlagstone" => 6,
                        "MV2_StairTreadWarm" or "MV2_StairRiserWarm" => 7,
                        _ => 8,
                    };
                    sm = new ShaderMaterial { Shader = stoneShader, ResourceName = rname };
                    sm.SetShaderParameter("surface_mode", mode);
                    sm.SetShaderParameter("base_color", baseCol);
                }
                else if (townShader != null)
                {
                    int mode = rname switch
                    {
                        "MV2_CreamStucco" => 0,
                        "MV2_WarmPlaster" => 1,
                        "MV2_TerracottaRoof" => 2,
                        "MV2_SlateBlueRoof" => 3,
                        "MV2_CharcoalSlate" or "MV2_OchreSlateRoof" => 4,
                        "MV2_BannerRoyalBlue" => 5,
                        "MV2_WarmOakWood" or "MV2_DarkTimber" or "MV2_ArchedDoor" => 6,
                        "MV2_AwningCream" or "MV2_AwningCrimson" or "MV2_AwningBlue" => 7,
                        "MV2_GoldTrim" or "MV2_BronzeBell" => 8,
                        "MV2_WarmWindowGlow" or "MV2_ForgeEmbers" => 9,
                        "MV2_WindowGlass" => 10,
                        _ => 0,
                    };
                    sm = new ShaderMaterial { Shader = townShader, ResourceName = rname };
                    sm.SetShaderParameter("surface_mode", mode);
                    sm.SetShaderParameter("base_color", baseCol);
                    sm.SetShaderParameter("base_roughness", rname == "MV2_TerracottaRoof" ? MathF.Max(std?.Roughness ?? 0.74f, 0.74f) : (std?.Roughness ?? 0.72f));
                    sm.SetShaderParameter("base_metallic", std?.Metallic ?? 0.0f);
                    sm.SetShaderParameter("blue_slate_chroma", isSanctuary ? 1.24f : (isHouseBlue ? 0.60f : 1.00f));
                    sm.SetShaderParameter("is_forge_ember", rname == "MV2_ForgeEmbers");
                }

                if (sm != null)
                    cache[cacheKey] = sm;
                return sm;
            }

            int overridden = 0;
            var stack = new Stack<Node>();
            stack.Push(masterplan);
            while (stack.Count > 0)
            {
                Node cur = stack.Pop();
                foreach (Node ch in cur.GetChildren())
                    stack.Push(ch);
                if (cur is not MeshInstance3D mi || mi.Mesh is not ArrayMesh am)
                    continue;
                // Keep separable roof canopies as StandardMaterial3D so SmartCameraOccluder.Transparency works natively
                string miName = mi.Name.ToString();
                if (miName.StartsWith("MV2_RoofCanopy_", StringComparison.Ordinal))
                    continue;

                for (int s = 0; s < am.GetSurfaceCount(); s++)
                {
                    Material? mat = mi.GetSurfaceOverrideMaterial(s) ?? am.SurfaceGetMaterial(s);
                    string rname = mat?.ResourceName ?? "";
                    ShaderMaterial? m4Mat = GetOrCreateM4Material(rname, mat as StandardMaterial3D, miName);
                    if (m4Mat != null)
                    {
                        mi.SetSurfaceOverrideMaterial(s, m4Mat);
                        overridden++;
                    }
                    else if (mat is StandardMaterial3D std && !std.VertexColorUseAsAlbedo)
                    {
                        var copy = (StandardMaterial3D)std.Duplicate();
                        copy.VertexColorUseAsAlbedo = true;
                        copy.VertexColorIsSrgb = false;
                        mi.SetSurfaceOverrideMaterial(s, copy);
                    }
                }
            }
            GD.Print($"{Tag}   INFO  Applied M4/M8 ShaderMaterial overrides ({cache.Count} presets across {overridden} surfaces)");
        }

        private static void SpawnLanternLightsAndWaterfallMist(Node3D masterplan)
        {
            var lanternClusters = new List<Vector3>();
            foreach (Node n in masterplan.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is not MeshInstance3D mi || mi.Mesh is not ArrayMesh am) continue;
                Transform3D xf = mi.GlobalTransform;
                for (int s = 0; s < am.GetSurfaceCount(); s++)
                {
                    Material? mat = am.SurfaceGetMaterial(s);
                    string rname = mat?.ResourceName ?? "";
                    if (!rname.Contains("WarmWindowGlow", StringComparison.Ordinal)
                        && !rname.Contains("ForgeEmbers", StringComparison.Ordinal))
                        continue;
                    var arr = am.SurfaceGetArrays(s);
                    var verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    if (verts == null) continue;
                    foreach (Vector3 lv in verts)
                    {
                        Vector3 wv = xf * lv;
                        if (lanternClusters.All(c => c.DistanceSquaredTo(wv) > 120f))
                            lanternClusters.Add(wv);
                    }
                }
            }

            int lights = 0;
            // Warm interior lights inside all 4 walk-in civic landmarks + forge pavilion
            var interiorLights = new (string Name, Vector3 Pos, Color Col, float Energy, float Range)[]
            {
                ("ForgePavilionWarmLight", new Vector3(-28.6f, 26.2f, 0.4f), new Color(1.0f, 0.56f, 0.16f), 7.2f, 11.0f),
                ("GuildHallInteriorLightA", new Vector3(-46.0f, 14.5f, 8.2f), new Color(1.0f, 0.78f, 0.48f), 5.4f, 14.5f),
                ("GuildHallHearthLight", new Vector3(-38.4f, 12.4f, 4.7f), new Color(1.0f, 0.50f, 0.14f), 4.2f, 8.8f),
                ("HarborInnInteriorLight", new Vector3(35.0f, 14.2f, 8.8f), new Color(1.0f, 0.70f, 0.30f), 8.0f, 13.0f),
                ("ForgeWorkshopInteriorLight", new Vector3(-46.5f, 26.8f, 2.0f), new Color(1.0f, 0.54f, 0.16f), 8.2f, 13.0f),
                ("SanctuaryVaultInteriorLight", new Vector3(0.0f, 43.2f, -70.0f), new Color(1.0f, 0.80f, 0.42f), 8.6f, 15.0f),
            };
            foreach (var il in interiorLights)
            {
                masterplan.AddChild(new OmniLight3D
                {
                    Name = il.Name,
                    Position = il.Pos,
                    LightColor = il.Col,
                    LightEnergy = il.Energy,
                    OmniRange = il.Range,
                    OmniAttenuation = 1.18f,
                    ShadowEnabled = false,
                });
                lights++;
            }

            foreach (Vector3 pos in lanternClusters.Take(16))
            {
                masterplan.AddChild(new OmniLight3D
                {
                    Position = pos + new Vector3(0f, 0.45f, 0f),
                    LightColor = new Color(1.0f, 0.64f, 0.18f),
                    LightEnergy = 5.2f,
                    OmniRange = 12.0f,
                    OmniAttenuation = 1.35f,
                    ShadowEnabled = false,
                });
                lights++;
            }

            var dropImg = Image.CreateEmpty(32, 32, false, Image.Format.Rgba8);
            for (int py = 0; py < 32; py++)
            {
                for (int px = 0; px < 32; px++)
                {
                    float dx = (px - 15.5f) / 15.5f;
                    float dy = (py - 15.5f) / 15.5f;
                    float a = Mathf.Clamp(1.0f - (dx * dx + dy * dy), 0f, 1f);
                    dropImg.SetPixel(px, py, new Color(1f, 1f, 1f, a * a * 0.70f));
                }
            }
            var mistTex = ImageTexture.CreateFromImage(dropImg);
            var mistMat = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                DepthDrawMode = BaseMaterial3D.DepthDrawModeEnum.Disabled,
                AlbedoColor = new Color(0.95f, 0.99f, 1.0f, 0.52f),
                AlbedoTexture = mistTex,
                EmissionEnabled = true,
                Emission = new Color(0.90f, 0.98f, 1.0f),
                EmissionEnergyMultiplier = 0.28f,
                BillboardMode = BaseMaterial3D.BillboardModeEnum.Particles,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                VertexColorUseAsAlbedo = true,
            };

            var mistSites = new (string Name, Vector3 Pos, float Radius, float Speed, float Size, int Amount)[]
            {
                ("WestPlungeMist", new Vector3(-72.0f, 2.4f, 39.5f), 8.2f, 3.0f, 8.6f, 64),
                ("WestMidMist", new Vector3(-72.0f, 12.2f, 21.5f), 5.6f, 2.4f, 5.8f, 36),
                ("EastPlungeMist", new Vector3(63.0f, 2.3f, 26.0f), 7.8f, 2.8f, 8.2f, 60),
                ("EastMidMist", new Vector3(63.0f, 11.0f, 10.5f), 5.2f, 2.2f, 5.4f, 36),
                ("PlazaFountainSpray", new Vector3(-2.5f, 26.2f, -4.5f), 1.8f, 2.8f, 0.44f, 40),
            };

            foreach (var site in mistSites)
            {
                var procMat = new ParticleProcessMaterial
                {
                    EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Ring,
                    EmissionRingAxis = Vector3.Up,
                    EmissionRingHeight = 0.35f,
                    EmissionRingRadius = site.Radius,
                    EmissionRingInnerRadius = site.Radius * 0.25f,
                    Direction = Vector3.Up,
                    Spread = 42f,
                    InitialVelocityMin = site.Speed * 0.7f,
                    InitialVelocityMax = site.Speed * 1.3f,
                    Gravity = new Vector3(0f, -2.4f, 0f),
                    ScaleMin = 0.75f,
                    ScaleMax = 1.35f,
                    Color = new Color(0.92f, 0.99f, 1.0f, 0.44f),
                };
                masterplan.AddChild(new GpuParticles3D
                {
                    Name = site.Name,
                    Position = site.Pos,
                    Amount = site.Amount,
                    Lifetime = 1.6,
                    Preprocess = 1.8,
                    FixedFps = 30,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    VisibilityAabb = new Aabb(new Vector3(-9f, -3f, -9f), new Vector3(18f, 12f, 18f)),
                    ProcessMaterial = procMat,
                    DrawPass1 = new QuadMesh { Size = new Vector2(site.Size, site.Size), Material = mistMat },
                });
            }
            GD.Print($"{Tag}   INFO  Spawned {lights} warm lantern/interior OmniLight3Ds and {mistSites.Length} mist emitters");
        }

        private readonly record struct GroundTri(Vector3 A, Vector3 B, Vector3 C, float Ny, float MinX, float MaxX, float MinZ, float MaxZ);

        private void PopulateM8MultiMeshFloraAndBreakup(Node3D masterplan)
        {
            var floraRoot = new Node3D { Name = "MV2_M8_MultiMeshFloraRoot" };
            masterplan.AddChild(floraRoot);

            Shader? leafShader = ResourceLoader.Exists(LeafCardShaderRes) ? GD.Load<Shader>(LeafCardShaderRes) : null;
            Texture2D? leafTex = ResourceLoader.Exists(LeafCardTexRes) ? GD.Load<Texture2D>(LeafCardTexRes) : null;
            Shader? stoneShader = ResourceLoader.Exists(StoneCobbleShaderRes) ? GD.Load<Shader>(StoneCobbleShaderRes) : null;
            Node3D? m8KitRoot = ResourceLoader.Exists(M8KitGlbPath) ? GD.Load<PackedScene>(M8KitGlbPath)?.Instantiate() as Node3D : null;
            Report($"loaded M8 kit GLB & leaf-card shader/texture (kit={m8KitRoot != null}, shader={leafShader != null}, tex={leafTex != null})",
                m8KitRoot != null && leafShader != null && leafTex != null);

            const float GridMin = -640f;
            const float GridMax = 640f;
            const int GridN = 80;
            const float CellSize = (GridMax - GridMin) / GridN;
            var terrainGrid = new List<GroundTri>[GridN * GridN];
            for (int i = 0; i < terrainGrid.Length; i++) terrainGrid[i] = new List<GroundTri>(8);

            var obstacleTris = new List<(Vector3 A, Vector3 B, Vector3 C, float MinX, float MaxX, float MinY, float MaxY, float MinZ, float MaxZ)>();
            var deckTris = new List<(Vector3 A, Vector3 B, Vector3 C, float MinX, float MaxX, float MinZ, float MaxZ, float AvgY)>();
            var foundationSeeds = new List<(float X, float Y, float Z)>();

            var stack = new Stack<Node>();
            stack.Push(masterplan);
            while (stack.Count > 0)
            {
                Node cur = stack.Pop();
                foreach (Node ch in cur.GetChildren()) stack.Push(ch);
                if (cur is not MeshInstance3D mi || mi.Mesh is not ArrayMesh am) continue;
                string mName = mi.Name.ToString();
                if (mName == "MV2_TreesAndFoliage" || mName.StartsWith("MV2_RoofCanopy_", StringComparison.Ordinal)) continue;

                Transform3D xf = mi.GlobalTransform;
                bool isTerrain = mName == "MV2_ValleyTerrain";
                bool isWalkDeck = mName is "MV2_RoadsAndPlazas" or "MV2_QuayAndDocks" or "MV2_MultiArchBridge";
                bool isObstacle = mName is "MV2_TownHouses_Terracotta" or "MV2_TownHouses_BlueSlate" or "MV2_CivicLandmarks"
                    or "MV2_BellSanctuaryCrown" or "MV2_CliffWallsAndRamparts" or "MV2_AqueductAndGates" or "MV2_MarketStallsAndProps";

                for (int s = 0; s < am.GetSurfaceCount(); s++)
                {
                    var arr = am.SurfaceGetArrays(s);
                    var verts = arr[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var idxs = arr[(int)Mesh.ArrayType.Index].AsInt32Array();
                    if (verts == null || verts.Length == 0) continue;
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
                        float ny = MathF.Abs(n.Normalized().Y);
                        float minX = MathF.Min(a.X, MathF.Min(b.X, c.X));
                        float maxX = MathF.Max(a.X, MathF.Max(b.X, c.X));
                        float minZ = MathF.Min(a.Z, MathF.Min(b.Z, c.Z));
                        float maxZ = MathF.Max(a.Z, MathF.Max(b.Z, c.Z));

                        if (isTerrain && ny >= 0.45f && maxX >= GridMin && minX <= GridMax && maxZ >= GridMin && minZ <= GridMax)
                        {
                            var gt = new GroundTri(a, b, c, ny, minX, maxX, minZ, maxZ);
                            int cx0 = Math.Clamp((int)MathF.Floor((minX - GridMin) / CellSize), 0, GridN - 1);
                            int cx1 = Math.Clamp((int)MathF.Floor((maxX - GridMin) / CellSize), 0, GridN - 1);
                            int cz0 = Math.Clamp((int)MathF.Floor((minZ - GridMin) / CellSize), 0, GridN - 1);
                            int cz1 = Math.Clamp((int)MathF.Floor((maxZ - GridMin) / CellSize), 0, GridN - 1);
                            for (int gz = cz0; gz <= cz1; gz++)
                                for (int gx = cx0; gx <= cx1; gx++)
                                    terrainGrid[gz * GridN + gx].Add(gt);
                        }
                        else if (isWalkDeck && ny >= 0.65f)
                        {
                            deckTris.Add((a, b, c, minX, maxX, minZ, maxZ, (a.Y + b.Y + c.Y) / 3f));
                        }
                        else if (isObstacle)
                        {
                            float minY = MathF.Min(a.Y, MathF.Min(b.Y, c.Y));
                            float maxY = MathF.Max(a.Y, MathF.Max(b.Y, c.Y));
                            if (maxY >= 0.0f && minY <= 52.0f)
                            {
                                obstacleTris.Add((a, b, c, minX, maxX, minY, maxY, minZ, maxZ));
                                // Collect outer wall base edge seeds for foundation grass/pebble breakup
                                if (ny < 0.35f && minY >= 1.5f && maxY <= 38.0f && (k % 9 == 0)
                                    && MathF.Abs(a.X) < 125f && a.Z > -85f && a.Z < 110f)
                                {
                                    Vector3 wallN = new Vector3(n.X, 0f, n.Z);
                                    if (wallN.LengthSquared() > 1e-4f)
                                    {
                                        wallN = wallN.Normalized();
                                        Vector3 mid = (a + b + c) / 3f + wallN * 0.42f;
                                        foundationSeeds.Add((mid.X, minY, mid.Z));
                                    }
                                }
                            }
                        }
                    }
                }
            }

            static bool RayTriDown(float px, float pz, Vector3 a, Vector3 b, Vector3 c, out float outY)
            {
                outY = 0f;
                float v0x = c.X - a.X, v0z = c.Z - a.Z;
                float v1x = b.X - a.X, v1z = b.Z - a.Z;
                float v2x = px - a.X, v2z = pz - a.Z;
                float d00 = v0x * v0x + v0z * v0z;
                float d01 = v0x * v1x + v0z * v1z;
                float d02 = v0x * v2x + v0z * v2z;
                float d11 = v1x * v1x + v1z * v1z;
                float d12 = v1x * v2x + v1z * v2z;
                float denom = d00 * d11 - d01 * d01;
                if (MathF.Abs(denom) < 1e-5f) return false;
                float u = (d11 * d02 - d01 * d12) / denom;
                float v = (d00 * d12 - d01 * d02) / denom;
                if (u >= -1e-4f && v >= -1e-4f && (u + v) <= 1.0001f)
                {
                    outY = a.Y + u * (c.Y - a.Y) + v * (b.Y - a.Y);
                    return true;
                }
                return false;
            }

            bool SampleTerrain(float x, float z, out float outY, out float outNy)
            {
                outY = 0f;
                outNy = 0f;
                int cx = (int)MathF.Floor((x - GridMin) / CellSize);
                int cz = (int)MathF.Floor((z - GridMin) / CellSize);
                if (cx < 0 || cx >= GridN || cz < 0 || cz >= GridN) return false;
                var list = terrainGrid[cz * GridN + cx];
                bool found = false;
                for (int i = 0; i < list.Count; i++)
                {
                    var gt = list[i];
                    if (x < gt.MinX - 0.01f || x > gt.MaxX + 0.01f || z < gt.MinZ - 0.01f || z > gt.MaxZ + 0.01f) continue;
                    if (RayTriDown(x, z, gt.A, gt.B, gt.C, out float hy))
                    {
                        if (!found || hy > outY)
                        {
                            outY = hy;
                            outNy = gt.Ny;
                            found = true;
                        }
                    }
                }
                return found;
            }

            var riverPts = new (float X, float Z)[]
            {
                (-1800f, 180f), (-900f, 154f), (-420f, 138f), (-180f, 128f), (-95f, 114f), (-62f, 102f),
                (-38f, 88f), (-16f, 72f), (6f, 60f), (28f, 56f), (54f, 53f), (88f, 48f),
                (140f, 50f), (280f, 62f), (600f, 90f),
            };
            float RiverZAt(float x)
            {
                if (x <= riverPts[0].X) return riverPts[0].Z;
                if (x >= riverPts[^1].X) return riverPts[^1].Z;
                for (int i = 0; i < riverPts.Length - 1; i++)
                {
                    if (x >= riverPts[i].X && x <= riverPts[i + 1].X)
                    {
                        float t = (x - riverPts[i].X) / MathF.Max(1e-4f, riverPts[i + 1].X - riverPts[i].X);
                        return Mathf.Lerp(riverPts[i].Z, riverPts[i + 1].Z, t);
                    }
                }
                return riverPts[^1].Z;
            }

            var roadPolys = new (float X, float Z)[][]
            {
                new[] { (-64.5f, 62f), (-42.5f, 68.2f), (-19.5f, 46.5f), (13.5f, 38.2f), (28.5f, 45.2f), (31.8f, 52.6f), (29.8f, 69.2f), (48.0f, 86.0f), (72f, 107.6f), (115f, 152f), (175f, 208f), (255f, 270f) },
                new[] { (13.5f, 38.2f), (6.2f, 20.5f), (4.5f, 16.5f) },
                new[] { (-92f, -0.5f), (-84f, 12.5f), (-60f, 20.5f), (-36f, 22f), (-14f, 17.5f), (4.5f, 16.5f), (25f, 20f), (48f, 17.5f), (67f, 10.2f), (78.5f, -2.5f), (86.5f, -19.8f) },
                new[] { (-265f, -34f), (-205f, -8f), (-160f, 5.5f), (-126f, 4.5f), (-92f, -0.5f), (-68f, -7.5f), (-42f, -11.5f), (-12.5f, -5.0f) },
                new[] { (12.5f, -5.0f), (32f, -1.5f), (54f, -9f), (86.5f, -19.8f), (112f, -24.5f), (152f, -34f), (206f, -54f), (272f, -68f) },
                new[] { (-68f, -7.5f), (-54f, -23.5f), (-37f, -33.8f), (0f, -34.8f), (27.5f, -39.5f), (30.5f, -52.5f), (23.5f, -63f), (24.5f, -90f), (4f, -146f), (-26f, -258f) },
                new[] { (-64.5f, 62f), (-82.5f, 53f), (-90f, 36.5f), (-84f, 12.5f) },
                new[] { (-14f, 39.5f), (-14f, 16.5f) },
                new[] { (12.5f, 18.5f), (12.5f, 9f), (-3f, 9f), (-3f, 3f) },
                new[] { (7.5f, -8.2f), (7.5f, -14.7f), (-2f, -14.7f), (-2f, -22.2f), (-10.5f, -22.2f), (-10.5f, -34.8f), (10.5f, -34.8f), (10.5f, -46.8f), (-8.5f, -46.8f), (-8.5f, -58.2f) },
            };

            static float DistSeg2D(float px, float pz, float ax, float az, float bx, float bz)
            {
                float dx = bx - ax, dz = bz - az;
                float l2 = dx * dx + dz * dz;
                float u = l2 > 1e-5f ? MathF.Min(1f, MathF.Max(0f, ((px - ax) * dx + (pz - az) * dz) / l2)) : 0f;
                float cx = ax + dx * u - px, cz = az + dz * u - pz;
                return MathF.Sqrt(cx * cx + cz * cz);
            }

            bool ClearsRoadsAndWater(float x, float z, float roadClear, float riverPad)
            {
                if (MathF.Abs(z - RiverZAt(x)) < 22.0f + riverPad) return false;
                if (MathF.Abs(x + 72f) < 11f && z > 2f && z < 56f) return false;
                if (MathF.Abs(x - 63f) < 11f && z > -4f && z < 38f) return false;
                if (MathF.Abs(x) < 18f && z > -64f && z < 16f && roadClear > 2.5f) return false;
                foreach (var poly in roadPolys)
                {
                    for (int i = 0; i < poly.Length - 1; i++)
                        if (DistSeg2D(x, z, poly[i].X, poly[i].Z, poly[i + 1].X, poly[i + 1].Z) < roadClear)
                            return false;
                }
                return true;
            }

            bool ClearsPlazaStairs(float x, float z)
            {
                // Exclude Central Plaza -> Sanctuary stone stairs, balustrades & terrace retaining walls
                if (x >= -6.8f && x <= 11.4f && z >= -19.2f && z <= -7.2f) return false;
                if (x >= -14.8f && x <= 2.4f && z >= -27.5f && z <= -16.8f) return false;
                if (x >= -14.8f && x <= 14.8f && z >= -39.2f && z <= -24.0f) return false;
                if (x >= 6.0f && x <= 14.8f && z >= -46.2f && z <= -36.6f) return false;
                if (x >= -13.2f && x <= 13.2f && z >= -59.2f && z <= -49.0f) return false;
                return true;
            }

            bool ClearsWalkInInteriors(float x, float z)
            {
                // Never spawn grass/trees/rocks inside the 4 walk-in civic interior floors or doorways!
                if (x >= -57.5f && x <= -34.5f && z >= -0.5f && z <= 18.5f) return false;
                if (x >= 25.5f && x <= 44.5f && z >= 2.5f && z <= 17.5f) return false;
                if (x >= -55.0f && x <= -36.0f && z >= -5.0f && z <= 9.2f) return false;
                if (x >= -13.0f && x <= 13.0f && z >= -78.5f && z <= -60.5f) return false;
                return true;
            }

            bool ClearsObstacles(float x, float gy, float z, float pad, bool checkDecks)
            {
                if (!ClearsWalkInInteriors(x, z)) return false;
                float yLo = gy + 0.14f;
                float yHi = gy + 26.0f;
                for (int i = 0; i < obstacleTris.Count; i++)
                {
                    var t = obstacleTris[i];
                    if (t.MaxY < yLo || t.MinY > yHi) continue;
                    if (x >= t.MinX - pad && x <= t.MaxX + pad && z >= t.MinZ - pad && z <= t.MaxZ + pad)
                        return false;
                }
                for (int i = 0; i < _sculptedObstacles.Count; i++)
                {
                    var ob = _sculptedObstacles[i];
                    if (ob.MaxY < yLo || ob.MinY > yHi) continue;
                    if (x >= ob.MinX - pad && x <= ob.MaxX + pad && z >= ob.MinZ - pad && z <= ob.MaxZ + pad)
                        return false;
                }
                if (checkDecks)
                {
                    for (int i = 0; i < deckTris.Count; i++)
                    {
                        var dt = deckTris[i];
                        if (x >= dt.MinX - pad && x <= dt.MaxX + pad && z >= dt.MinZ - pad && z <= dt.MaxZ + pad)
                        {
                            if (MathF.Abs(dt.AvgY - gy) < 1.6f)
                                return false;
                        }
                    }
                }
                return true;
            }

            bool ClearsAllSightlines(Vector3 pos, float radius, float height)
            {
                Vector3 center = pos + new Vector3(0f, height * 0.55f, 0f);
                foreach (var shot in CanonicalShots)
                {
                    if (shot.Id == "V6_TopDownPlan") continue;
                    if (shot.CamPos.DistanceTo(pos) < 11.5f) return false;
                    if (shot.Id == "V5_TownOverview")
                    {
                        if (MathF.Abs(pos.X) < 18f && pos.Z > 45f && pos.Z < 130f) return false;
                        continue;
                    }
                    Vector3 tc = shot.SightlineTarget.GetCenter();
                    Vector3 ts = shot.SightlineTarget.Size * 0.45f;
                    var targets = new[]
                    {
                        tc,
                        tc + new Vector3(-ts.X, 0f, -ts.Z),
                        tc + new Vector3(ts.X, 0f, -ts.Z),
                        tc + new Vector3(-ts.X, ts.Y * 0.4f, ts.Z),
                        tc + new Vector3(ts.X, ts.Y * 0.4f, ts.Z),
                    };
                    foreach (Vector3 t in targets)
                    {
                        Vector3 d = t - shot.CamPos;
                        float l2 = d.LengthSquared();
                        if (l2 < 1e-4f) continue;
                        float u = MathF.Min(0.98f, MathF.Max(0.02f, (center - shot.CamPos).Dot(d) / l2));
                        Vector3 closest = shot.CamPos + d * u;
                        if (closest.DistanceTo(center) < radius + 1.2f)
                            return false;
                    }
                }
                if (pos.DistanceTo(new Vector3(-19.5f, 30.8f, 11.2f)) < 11f) return false;
                if (pos.DistanceTo(new Vector3(-20.8f, 7.6f, 77.2f)) < 11f) return false;
                return true;
            }

            var broadleafNearXfs = new List<Transform3D>();
            var broadleafFarXfs = new List<Transform3D>();
            var groveNearXfs = new List<Transform3D>();
            var groveFarXfs = new List<Transform3D>();
            var autumnNearXfs = new List<Transform3D>();
            var autumnFarXfs = new List<Transform3D>();
            var cypressNearXfs = new List<Transform3D>();
            var cypressFarXfs = new List<Transform3D>();
            var blossomNearXfs = new List<Transform3D>();
            var blossomFarXfs = new List<Transform3D>();
            var bushNearXfs = new List<Transform3D>();
            var lavenderXfs = new List<Transform3D>();
            var hydrangeaXfs = new List<Transform3D>();
            var grassTuftXfs = new List<Transform3D>();
            var wildflowerXfs = new List<Transform3D>();
            var pebbleXfs = new List<Transform3D>();
            var cliffRockXfs = new List<Transform3D>[5];
            for (int i = 0; i < 5; i++) cliffRockXfs[i] = new List<Transform3D>();
            var marketStallAXfs = new List<Transform3D>();
            var riverBoatXfs = new List<Transform3D>();
            var woodenDockXfs = new List<Transform3D>();
            var bannerPoleXfs = new List<Transform3D>();
            var hedgeRowXfs = new List<Transform3D>();

            var rng = new Random(20261125);
            float RandRange(float lo, float hi) => lo + (float)rng.NextDouble() * (hi - lo);

            bool ClearsV3RiverVista(float x, float z)
            {
                if (x >= 2f && x <= 38f && z >= 56f && z <= 92f) return false;
                return true;
            }

            bool TryPlaceTree(
                List<Transform3D> nearTarget,
                List<Transform3D> farTarget,
                float x, float z,
                float minScale, float maxScale,
                float canopyR, float canopyH,
                float roadClear, float obPad,
                bool checkSight = true)
            {
                if (!ClearsPlazaStairs(x, z)) return false;
                if (!ClearsV3RiverVista(x, z)) return false;
                if (!ClearsRoadsAndWater(x, z, roadClear, 4.0f)) return false;
                if (!SampleTerrain(x, z, out float gy, out float ny)) return false;
                if (gy < 1.1f || ny < 0.68f) return false;
                if (!ClearsObstacles(x, gy, z, obPad, checkDecks: true)) return false;
                float sc = RandRange(minScale, maxScale);
                var pos = new Vector3(x, gy - 0.25f, z);
                if (checkSight && !ClearsAllSightlines(pos, canopyR * sc, canopyH * sc)) return false;
                var basis = Basis.FromEuler(new Vector3(RandRange(-0.04f, 0.04f), RandRange(0f, Mathf.Tau), RandRange(-0.04f, 0.04f))).ScaledLocal(Vector3.One * sc);
                float r = MathF.Sqrt(x * x + z * z);
                if (r < 175f) nearTarget.Add(new Transform3D(basis, pos));
                else farTarget.Add(new Transform3D(basis, pos));
                return true;
            }

            bool TryPlaceShrub(List<Transform3D> target, float x, float z, float minScale, float maxScale, float roadClear, float forceY = float.NaN, bool skipDeckCheck = false)
            {
                if (!ClearsPlazaStairs(x, z)) return false;
                if (!ClearsRoadsAndWater(x, z, roadClear, 0.5f)) return false;
                float gy;
                if (!float.IsNaN(forceY))
                {
                    gy = forceY;
                }
                else
                {
                    if (!SampleTerrain(x, z, out gy, out float ny)) return false;
                    if (gy < 0.8f || ny < 0.52f) return false;
                }
                float obPad = !float.IsNaN(forceY) ? 0.85f : 0.30f;
                if (!ClearsObstacles(x, gy, z, obPad, checkDecks: !skipDeckCheck)) return false;
                float sc = RandRange(minScale, maxScale);
                var pos = new Vector3(x, gy - 0.06f, z);
                if (!ClearsAllSightlines(pos, 0.50f * sc, 0.65f * sc)) return false;
                var basis = Basis.FromEuler(new Vector3(0f, RandRange(0f, Mathf.Tau), 0f)).ScaledLocal(new Vector3(sc * RandRange(0.95f, 1.25f), sc * RandRange(0.88f, 1.14f), sc * RandRange(0.95f, 1.25f)));
                target.Add(new Transform3D(basis, pos));
                return true;
            }

            // 1. Hero Trees (replaced with M8 Alpha-Cutout Leaf Cards + Spherical Normals!)
            // R4: Repositioned & trimmed left framing so V1_QuayMarket opens clearly across stalls, quay & river bridge!
            TryPlaceTree(broadleafNearXfs, broadleafFarXfs, -55.4f, 66.2f, 0.94f, 0.98f, 1.2f, 5.5f, 1.8f, 0.8f, checkSight: true);
            TryPlaceTree(broadleafNearXfs, broadleafFarXfs, -63.5f, 71.0f, 1.06f, 1.12f, 1.4f, 6.0f, 1.8f, 0.8f, checkSight: true);
            TryPlaceTree(broadleafNearXfs, broadleafFarXfs, -61.5f, 45.0f, 1.02f, 1.08f, 1.6f, 6.0f, 2.0f, 0.9f, checkSight: true);

            var townBlossomCoords = new (float X, float Z)[]
            {
                (-17.8f, -9.8f), (17.2f, -9.8f), (-23.8f, -10.8f), (24.5f, -11.2f),
                (-19.5f, -24.0f), (21.0f, -23.5f), (-19.2f, -38.5f), (21.5f, -38.5f),
                (-28.5f, -55.0f), (27.8f, -55.0f), (-36.5f, 10.5f), (39.0f, -9.5f),
                (-59.5f, 44.5f), (52.0f, 11.5f), (-18.0f, 25.0f), (18.5f, 25.0f),
                (-38.0f, -30.0f), (44.0f, -38.0f), (-76.0f, -18.0f), (76.0f, -26.0f),
                (-26.0f, -64.0f), (26.0f, -64.0f), (-46.0f, 34.0f), (68.0f, 22.0f),
            };
            foreach (var (tx, tz) in townBlossomCoords)
                TryPlaceTree(blossomNearXfs, blossomFarXfs, tx, tz, 0.90f, 1.18f, 2.2f, 6.2f, 2.8f, 1.4f);

            var townBroadleafCoords = new (float X, float Z, bool Autumn)[]
            {
                (-66.0f, 42.0f, false), (-60.5f, 66.5f, true), (-33.5f, 15.5f, false),
                (-24.8f, -10.5f, true), (-45.5f, -27.5f, false), (47.5f, -31.5f, false),
                (49.5f, -12.0f, true), (41.5f, 5.5f, false), (-25.0f, 12.0f, false),
                (23.0f, 12.0f, true), (-31.5f, -65.0f, false), (31.5f, -63.0f, false),
                (67.5f, 74.0f, false), (74.0f, 88.0f, true), (22.0f, 92.0f, true),
                (-74.0f, 94.0f, false), (-88.0f, 88.0f, false), (-98.0f, 52.0f, true),
                (82.0f, 28.0f, false), (96.0f, 14.0f, true), (-106.0f, 18.0f, false),
                (-82.0f, -45.0f, false), (-58.0f, -66.0f, true), (70.0f, -54.0f, false),
                (-48.0f, 22.0f, false), (58.0f, -18.0f, true), (-92.0f, -12.0f, false),
                (90.0f, -36.0f, false), (-68.0f, -40.0f, true), (48.0f, 44.0f, false),
            };
            foreach (var (tx, tz, aut) in townBroadleafCoords)
                TryPlaceTree(aut ? autumnNearXfs : broadleafNearXfs, aut ? autumnFarXfs : broadleafFarXfs, tx, tz, 1.05f, 1.45f, 2.2f, 6.8f, 2.8f, 1.5f);

            var townCypressCoords = new (float X, float Z)[]
            {
                (-16.0f, -27.2f), (21.2f, -28.0f), (-17.5f, -39.2f), (20.8f, -39.2f),
                (-26.5f, -45.5f), (26.5f, -45.5f), (-36.5f, -64.5f), (34.0f, -64.0f),
                (-61.0f, -39.5f), (61.5f, -39.0f), (-86.0f, -24.0f), (78.0f, -24.0f),
                (-112.0f, -2.0f), (94.0f, -16.0f), (20.0f, -72.0f), (-20.0f, -72.0f),
                (-54.0f, -72.0f), (54.0f, -72.0f), (-42.0f, -54.0f), (42.0f, -54.0f),
            };
            foreach (var (tx, tz) in townCypressCoords)
                TryPlaceTree(cypressNearXfs, cypressFarXfs, tx, tz, 0.88f, 1.24f, 1.6f, 8.8f, 2.8f, 1.2f);

            // 2. Quay Market Dressing, Stalls, Banners & Riverboats
            var quayDense = new (float X, float Z, float Y)[]
            {
                (-64.50f, 62.00f, 3.20f), (-62.66f, 64.07f, 3.20f), (-60.95f, 66.24f, 3.20f), (-59.15f, 68.34f, 3.20f),
                (-57.02f, 70.10f, 3.20f), (-54.44f, 71.00f, 3.20f), (-51.68f, 70.96f, 3.20f), (-48.96f, 70.42f, 3.20f),
                (-46.32f, 69.62f, 3.20f), (-43.72f, 68.67f, 3.20f), (-41.14f, 67.66f, 3.20f), (-38.62f, 66.52f, 3.20f),
                (-36.20f, 65.17f, 3.20f), (-33.93f, 63.59f, 3.20f), (-31.83f, 61.80f, 3.20f), (-29.91f, 59.80f, 3.20f),
                (-28.18f, 57.65f, 3.20f), (-26.53f, 55.42f, 3.20f), (-24.91f, 53.18f, 3.20f), (-23.28f, 50.94f, 3.20f),
                (-21.57f, 48.77f, 3.20f), (-19.71f, 46.72f, 3.20f), (-17.66f, 44.86f, 3.20f), (-15.50f, 43.13f, 3.20f),
                (-13.22f, 41.57f, 3.20f), (-10.83f, 40.17f, 3.20f), (-8.34f, 38.96f, 3.20f), (-5.75f, 38.01f, 3.30f),
                (-3.04f, 37.47f, 3.63f), (-0.28f, 37.26f, 4.08f), (2.49f, 37.21f, 4.50f), (5.26f, 37.23f, 4.77f),
                (8.01f, 37.48f, 4.80f), (10.75f, 37.86f, 4.80f), (13.50f, 38.20f, 4.80f),
            };
            (float nx, float nz, float yaw) QuayNormal(int idx)
            {
                int i0 = Math.Clamp(idx, 0, quayDense.Length - 2);
                float dx = quayDense[i0 + 1].X - quayDense[i0].X;
                float dz = quayDense[i0 + 1].Z - quayDense[i0].Z;
                float ang = MathF.Atan2(dx, dz);
                float nxo = MathF.Cos(ang), nzo = -MathF.Sin(ang);
                if (nzo < 0f) { nxo = -nxo; nzo = -nzo; }
                return (nxo, nzo, MathF.Atan2(nxo, nzo));
            }
            for (int iq = 3; iq <= 29; iq++)
            {
                if ((iq >= 13 && iq <= 15) || (iq >= 19 && iq <= 21) || (iq >= 23 && iq <= 25)) continue;
                var q = quayDense[iq];
                var (nxo, nzo, qyaw) = QuayNormal(iq);
                float fx = q.X + nxo * 4.30f, fz = q.Z + nzo * 4.30f;
                TryPlaceShrub(hydrangeaXfs, fx, fz, 1.25f, 1.65f, 1.4f, forceY: q.Y, skipDeckCheck: true);
                TryPlaceShrub(lavenderXfs, fx - nxo * 0.50f, fz - nzo * 0.50f, 0.95f, 1.30f, 1.4f, forceY: q.Y, skipDeckCheck: true);
                if (iq % 2 == 0 && q.Y < 3.4f)
                    hedgeRowXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, qyaw, 0f)).ScaledLocal(new Vector3(0.85f, 0.85f, 0.85f)), new Vector3(q.X + nxo * 4.55f, q.Y, q.Z + nzo * 4.55f)));
            }
            var quayMMStalls = new (int Idx, float Offset, float YawFlip, float Scale, int Kind)[]
            {
                (4, 3.85f, 0f, 0.92f, 0),
                (6, -3.95f, MathF.PI, 0.96f, 2),
                (7, -3.95f, MathF.PI, 0.98f, 1),
                (8, 3.85f, 0f, 0.92f, 1),
                (11, -3.95f, MathF.PI, 0.96f, 0),
                (12, 3.85f, 0f, 0.92f, 2),
                (13, -3.95f, MathF.PI, 0.96f, 0),
                (17, 3.85f, 0f, 0.92f, 1),
                (18, -3.95f, MathF.PI, 0.94f, 2),
                (21, -3.85f, MathF.PI, 0.94f, 2),
                (26, 3.85f, 0f, 0.92f, 0),
                (27, -3.85f, MathF.PI, 0.94f, 1),
            };
            foreach (var (iq, off, yflip, sc, kind) in quayMMStalls)
            {
                var q = quayDense[iq];
                var (nxo, nzo, qyaw) = QuayNormal(iq);
                float sx = q.X + nxo * off, sz = q.Z + nzo * off;
                float groundY = RaycastGroundY(masterplan, sx, sz, q.Y);
                if (MathF.Abs(groundY - q.Y) <= 0.45f)
                {
                    var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, qyaw + yflip, 0f)).ScaledLocal(Vector3.One * sc), new Vector3(sx, groundY, sz));
                    marketStallAXfs.Add(xf);
                }
            }
            var extraQuayStalls = new (float X, float Z, float YawDeg, float Y, int Kind)[]
            {
                (-66.5f, 57.5f, 36f + 180f, 3.20f, 0),
                (57.2f, 86.2f, -132f + 180f, 4.65f, 1),
                (47.2f, 94.2f, 42f + 180f, 4.65f, 2),
                (-15.6f, -9.8f, -90f, 24.0f, 0),
                (-15.6f, -1.8f, -90f, 24.0f, 1),
                (15.6f, -9.8f, 90f, 24.0f, 2),
                (15.6f, -1.8f, 90f, 24.0f, 0),
            };
            foreach (var (sx, sz, syaw, sy, kind) in extraQuayStalls)
            {
                float groundY = RaycastGroundY(masterplan, sx, sz, sy);
                if (MathF.Abs(groundY - sy) <= 0.35f)
                {
                    var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(syaw), 0f)), new Vector3(sx, groundY, sz));
                    marketStallAXfs.Add(xf);
                }
            }
            var extraBanners = new (float X, float Z, float Y, float YawDeg)[]
            {
                (-59.5f, 60.5f, 3.20f, 32f), (-49.5f, 59.5f, 3.20f, 24f), (-31.2f, 49.0f, 3.20f, 34f), (-21.5f, 41.2f, 3.20f, 38f),
                (16.8f, 36.2f, 4.80f, -15f), (53.5f, 84.0f, 4.65f, -42f), (44.5f, 89.2f, 4.65f, -42f),
                (-11.5f, -11.8f, 24.0f, 18f), (12.0f, -11.8f, 24.0f, -18f),
                (-13.8f, -38.5f, 30.0f, 12f), (14.2f, -38.5f, 30.0f, -12f),
            };
            foreach (var (bx, bz, by, byaw) in extraBanners)
                bannerPoleXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(byaw), 0f)), new Vector3(bx, by, bz)));

            var extraBoats = new (float X, float Z, float YawDeg, float Scale)[]
            {
                (-54.5f, 84.5f, 58f, 1.26f), (-34.8f, 75.8f, 48f, 1.30f), (-14.6f, 62.6f, 42f, 1.18f),
                (44.0f, 62.0f, 78f, 1.18f), (68.0f, 56.0f, 66f, 1.12f),
            };
            foreach (var (bx, bz, byaw, sc) in extraBoats)
                riverBoatXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(byaw), 0f)).ScaledLocal(Vector3.One * sc), new Vector3(bx, 0.08f, bz)));
            woodenDockXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(28f), 0f)), new Vector3(-5.0f, 1.45f, 44.5f)));
            woodenDockXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(142f), 0f)), new Vector3(44.5f, 1.40f, 76.5f)));

            var terraceBedCoords = new (float X, float Z, float Y)[]
            {
                (-11.0f, -12.5f, 24.0f), (13.4f, -12.5f, 24.0f), (-11.5f, 3.5f, 24.0f), (11.5f, 3.5f, 24.0f),
                (2.4f, -10.2f, 24.0f), (4.0f, -11.4f, 24.0f), (13.6f, -10.2f, 24.0f), (13.2f, -11.4f, 24.0f),
                (-4.8f, -14.7f, 25.5f), (10.5f, -15.6f, 25.5f), (4.5f, -16.0f, 25.5f),
                (4.2f, -24.5f, 27.0f), (7.5f, -26.2f, 27.0f), (11.8f, -26.2f, 27.0f), (14.2f, -28.0f, 27.0f),
                (-2.5f, -41.5f, 30.0f), (-6.8f, -41.2f, 30.0f), (-11.5f, -39.5f, 30.0f), (-14.2f, -36.8f, 30.0f), (5.5f, -41.2f, 30.0f),
                (0.0f, -53.8f, 33.0f), (-4.5f, -53.5f, 33.0f), (-13.6f, -51.1f, 33.0f), (-2.2f, -51.1f, 33.0f), (2.2f, -51.1f, 33.0f), (4.5f, -53.5f, 33.0f),
                (-12.5f, -58.0f, 36.0f), (-6.6f, -58.4f, 36.0f), (6.6f, -58.4f, 36.0f), (12.5f, -58.0f, 36.0f),
                (9.2f, -15.4f, 25.5f), (-5.5f, -14.7f, 25.5f),
                (-15.5f, -20.0f, 27.0f), (15.5f, -20.0f, 27.0f), (-15.5f, -32.0f, 30.0f), (15.5f, -32.0f, 30.0f),
            };
            foreach (var (bx, bz, by) in terraceBedCoords)
            {
                TryPlaceShrub(hydrangeaXfs, bx, bz, 1.25f, 1.65f, 1.5f, forceY: by, skipDeckCheck: true);
                TryPlaceShrub(lavenderXfs, bx + 0.7f, bz - 0.45f, 1.05f, 1.45f, 1.5f, forceY: by, skipDeckCheck: true);
                TryPlaceShrub(wildflowerXfs, bx - 0.5f, bz + 0.35f, 1.00f, 1.35f, 1.5f, forceY: by, skipDeckCheck: true);
            }
            foreach (var (hx, hz, hy, hyaw) in new (float, float, float, float)[]
            {
                (3.0f, -9.8f, 24.0f, 0f), (12.0f, -9.8f, 24.0f, 0f),
                (8.8f, -26.4f, 27.0f, 0f), (-10.5f, -39.5f, 30.0f, 0f),
                (-13.6f, -51.1f, 33.0f, 0f), (0.0f, -51.1f, 33.0f, 0f),
            })
            {
                hedgeRowXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, hyaw, 0f)).ScaledLocal(new Vector3(0.85f, 0.78f, 0.78f)), new Vector3(hx, hy, hz)));
            }
            for (int w = 0; w < 65; w++)
            {
                float wx = -82f + w * 2.55f;
                float wz = 24f + MathF.Sin(w * 0.45f) * 3.5f;
                TryPlaceShrub((w % 3 == 0) ? hydrangeaXfs : ((w % 2 == 0) ? bushNearXfs : lavenderXfs), wx, wz, 0.90f, 1.55f, 2.4f);
                TryPlaceShrub(bushNearXfs, wx, -68f + (w % 5) * 4.0f, 1.05f, 1.75f, 2.4f);
            }

            // 3. Organic Woodland Groves Across Foothills & Outskirts (R3 lush multi-scale canopies breaking up bare slopes!)
            const int GroveCount = 216;
            for (int g = 0; g < GroveCount; g++)
            {
                float ang = (g / (float)GroveCount) * Mathf.Tau + RandRange(-0.14f, 0.14f);
                float rad = (g % 5) switch
                {
                    0 => RandRange(90f, 134f),
                    1 => RandRange(134f, 188f),
                    2 => RandRange(188f, 255f),
                    3 => RandRange(255f, 335f),
                    _ => RandRange(335f, 450f),
                };
                float gx = MathF.Cos(ang) * rad * 1.22f + RandRange(-14f, 14f);
                float gz = MathF.Sin(ang) * rad * 0.90f - 28f + RandRange(-12f, 12f);

                if ((g % 8 == 2 || g % 8 == 5) || (g % 6 == 0 && rad > 110f && rad < 260f))
                {
                    for (int w = 0; w < 9; w++)
                    {
                        float wx = gx + RandRange(-22f, 22f);
                        float wz = gz + RandRange(-22f, 22f);
                        TryPlaceShrub((w % 4 == 0) ? lavenderXfs : wildflowerXfs, wx, wz, 0.95f, 1.65f, 3.8f);
                    }
                    continue;
                }

                float distBoost = rad > 175f ? 1.52f : 1.16f;
                int style = g % 6;
                const int nTrees = 12;
                for (int t = 0; t < nTrees; t++)
                {
                    bool isEdgeSapling = t >= 8;
                    float spread = isEdgeSapling ? 19.5f : 10.5f;
                    float edgeScale = isEdgeSapling ? 0.68f : 1.0f;
                    float tx = gx + RandRange(-spread, spread);
                    float tz = gz + RandRange(-spread, spread);
                    if (style <= 1)
                    {
                        if (t < 4) TryPlaceTree(groveNearXfs, groveFarXfs, tx, tz, 1.00f * distBoost * edgeScale, 1.62f * distBoost * edgeScale, 3.0f, 8.2f, 5.2f, 1.9f);
                        else if (t < 9) TryPlaceTree(broadleafNearXfs, broadleafFarXfs, tx, tz, 0.96f * distBoost * edgeScale, 1.60f * distBoost * edgeScale, 2.6f, 7.8f, 5.2f, 1.7f);
                        else TryPlaceTree(cypressNearXfs, cypressFarXfs, tx, tz, 0.98f * distBoost * edgeScale, 1.50f * distBoost * edgeScale, 1.8f, 10.2f, 5.2f, 1.5f);
                    }
                    else if (style == 2)
                    {
                        if (t < 4) TryPlaceTree(autumnNearXfs, autumnFarXfs, tx, tz, 0.94f * distBoost * edgeScale, 1.48f * distBoost * edgeScale, 2.4f, 7.2f, 5.2f, 1.7f);
                        else TryPlaceTree(broadleafNearXfs, broadleafFarXfs, tx, tz, 0.94f * distBoost * edgeScale, 1.50f * distBoost * edgeScale, 2.4f, 7.4f, 5.2f, 1.7f);
                    }
                    else if (style == 3)
                    {
                        if (t < 4) TryPlaceTree(cypressNearXfs, cypressFarXfs, tx, tz, 1.05f * distBoost * edgeScale, 1.60f * distBoost * edgeScale, 1.8f, 10.6f, 5.2f, 1.5f);
                        else TryPlaceTree(groveNearXfs, groveFarXfs, tx, tz, 0.95f * distBoost * edgeScale, 1.52f * distBoost * edgeScale, 2.9f, 8.0f, 5.2f, 1.9f);
                    }
                    else
                    {
                        if (t < 4) TryPlaceTree(blossomNearXfs, blossomFarXfs, tx, tz, 0.95f * distBoost * edgeScale, 1.44f * distBoost * edgeScale, 2.5f, 7.2f, 5.2f, 1.7f);
                        else TryPlaceTree(broadleafNearXfs, broadleafFarXfs, tx, tz, 0.96f * distBoost * edgeScale, 1.48f * distBoost * edgeScale, 2.6f, 7.6f, 5.2f, 1.7f);
                    }
                }
                for (int u = 0; u < 6; u++)
                    TryPlaceShrub((u % 3 == 0) ? hydrangeaXfs : bushNearXfs, gx + RandRange(-13f, 13f), gz + RandRange(-13f, 13f), 0.95f, 1.60f, 3.8f);
            }

            // V3 Right-Headland & South Meadow Pastoral Groves
            var v3BankGroves = new (float X, float Z, float R, int Count)[]
            {
                (52f, 76f, 12f, 9), (64f, 72f, 13f, 10), (58f, 86f, 14f, 9), (76f, 74f, 14f, 9),
                (56f, 102f, 14f, 9), (74f, 88f, 16f, 10), (86f, 70f, 15f, 9), (98f, 88f, 16f, 9),
                (34f, 108f, 14f, 9), (18f, 102f, 13f, 8), (4f, 98f, 12f, 7), (-8f, 92f, 12f, 7),
                (-85f, 120f, 18f, 10), (-115f, 85f, 18f, 10), (125f, 78f, 18f, 10),
                (145f, -95f, 20f, 10), (-145f, -95f, 20f, 10), (0f, -155f, 22f, 11),
            };
            foreach (var (gx, gz, rad, cnt) in v3BankGroves)
            {
                for (int t = 0; t < cnt; t++)
                {
                    float tx = gx + RandRange(-rad, rad);
                    float tz = gz + RandRange(-rad, rad);
                    if (t % 4 == 0) TryPlaceTree(blossomNearXfs, blossomFarXfs, tx, tz, 0.80f, 1.25f, 2.2f, 6.4f, 4.5f, 1.6f);
                    else if (t % 3 == 0) TryPlaceTree(autumnNearXfs, autumnFarXfs, tx, tz, 0.85f, 1.38f, 2.4f, 6.8f, 4.5f, 1.6f);
                    else if (t % 5 == 0) TryPlaceTree(groveNearXfs, groveFarXfs, tx, tz, 0.90f, 1.45f, 2.6f, 7.6f, 4.5f, 1.6f);
                    else TryPlaceTree(broadleafNearXfs, broadleafFarXfs, tx, tz, 0.88f, 1.42f, 2.4f, 7.2f, 4.5f, 1.6f);
                }
                for (int w = 0; w < 20; w++)
                {
                    float wx = gx + RandRange(-rad * 1.3f, rad * 1.3f);
                    float wz = gz + RandRange(-rad * 1.3f, rad * 1.3f);
                    TryPlaceShrub((w % 4 == 0) ? lavenderXfs : ((w % 3 == 0) ? bushNearXfs : wildflowerXfs), wx, wz, 0.85f, 1.55f, 3.2f);
                }
            }

            // 4. M8 3,400+ Curbside, Foundation, Stair-Flank & Riverbank Grass-Blade / Wildflower / Pebble Breakup
            void TryPlaceGroundTuft(List<Transform3D> target, float x, float y, float z, float minS, float maxS, float roadClear, bool allowDeck = false)
            {
                if (!ClearsPlazaStairs(x, z)) return;
                if (!ClearsWalkInInteriors(x, z)) return;
                if (!ClearsRoadsAndWater(x, z, roadClear, 0.1f)) return;
                if (float.IsNaN(y))
                {
                    if (!SampleTerrain(x, z, out y, out float ny)) return;
                    if (y < 0.25f || ny < 0.42f) return;
                }
                if (!ClearsObstacles(x, y, z, 0.12f, checkDecks: !allowDeck)) return;
                float sc = RandRange(minS, maxS);
                var pos = new Vector3(x, y - 0.03f, z);
                if (!ClearsAllSightlines(pos, 0.35f * sc, 0.35f * sc)) return;
                var basis = Basis.FromEuler(new Vector3(RandRange(-0.08f, 0.08f), RandRange(0f, Mathf.Tau), RandRange(-0.08f, 0.08f))).ScaledLocal(Vector3.One * sc);
                target.Add(new Transform3D(basis, pos));
            }

            // 4a. Foundation-hugging grass tufts & mossy pebbles strictly on real ground terrain (never on chimneys/roofs/benches!)
            for (int i = 0; i < foundationSeeds.Count && grassTuftXfs.Count < 1100; i++)
            {
                var (fx, fy, fz) = foundationSeeds[i];
                for (int c = 0; c < 3; c++)
                {
                    float jx = fx + RandRange(-0.85f, 0.85f);
                    float jz = fz + RandRange(-0.85f, 0.85f);
                    if (!SampleTerrain(jx, jz, out float gy, out float gny)) continue;
                    if (gny < 0.55f || gy < 0.35f || MathF.Abs(gy - fy) > 1.05f) continue;
                    int roll = (i + c) % 5;
                    if (roll == 0)
                        TryPlaceGroundTuft(pebbleXfs, jx, gy, jz, 0.75f, 1.35f, 2.2f, allowDeck: false);
                    else if (roll == 1)
                        TryPlaceGroundTuft(wildflowerXfs, jx, gy, jz, 0.85f, 1.35f, 2.2f, allowDeck: false);
                    else
                        TryPlaceGroundTuft(grassTuftXfs, jx, gy, jz, 0.90f, 1.55f, 2.2f, allowDeck: false);
                }
            }

            // 4b. Curb-hugging grass blades, wildflowers & pebbles along street & quay borders
            foreach (var poly in roadPolys)
            {
                for (int i = 0; i < poly.Length - 1; i++)
                {
                    var a = poly[i];
                    var b = poly[i + 1];
                    float segLen = MathF.Sqrt((b.X - a.X) * (b.X - a.X) + (b.Z - a.Z) * (b.Z - a.Z));
                    if (segLen < 1f) continue;
                    float nx = -(b.Z - a.Z) / segLen;
                    float nz = (b.X - a.X) / segLen;
                    int steps = Math.Clamp((int)(segLen / 1.4f), 2, 16);
                    for (int s = 0; s < steps; s++)
                    {
                        float t = (s + 0.5f) / steps;
                        float cx = Mathf.Lerp(a.X, b.X, t);
                        float cz = Mathf.Lerp(a.Z, b.Z, t);
                        if (MathF.Abs(cx) > 160f || cz < -130f || cz > 140f) continue;
                        foreach (float side in new[] { -1f, 1f })
                        {
                            float off = side * RandRange(4.1f, 5.4f);
                            float gx = cx + nx * off + RandRange(-0.35f, 0.35f);
                            float gz = cz + nz * off + RandRange(-0.35f, 0.35f);
                            if (SampleTerrain(gx, gz, out float gy, out float ny) && gy > 0.35f && ny >= 0.45f)
                            {
                                int pick = (i + s) % 6;
                                if (pick == 0) TryPlaceGroundTuft(pebbleXfs, gx, gy, gz, 0.70f, 1.30f, 3.3f);
                                else if (pick == 1) TryPlaceGroundTuft(wildflowerXfs, gx, gy, gz, 0.85f, 1.35f, 3.3f);
                                else TryPlaceGroundTuft(grassTuftXfs, gx, gy, gz, 0.90f, 1.60f, 3.3f);
                            }
                        }
                    }
                }
            }

            // 4c. Quay curb tufts (safe outside walkway, hugging stone coping & planter borders)
            for (int iq = 1; iq < quayDense.Length - 2; iq++)
            {
                var q = quayDense[iq];
                var (nxo, nzo, _) = QuayNormal(iq);
                for (int r = 0; r < 3; r++)
                {
                    float gx = q.X + nxo * RandRange(4.05f, 4.65f) + RandRange(-0.4f, 0.4f);
                    float gz = q.Z + nzo * RandRange(4.05f, 4.65f) + RandRange(-0.4f, 0.4f);
                    TryPlaceGroundTuft((r == 0) ? pebbleXfs : grassTuftXfs, gx, q.Y, gz, 0.75f, 1.25f, 1.2f, allowDeck: true);
                }
            }

            // 4d. Riverbank, stair-flank & meadow scatter ensuring >= 3,500 real ground grass/wildflower/pebble instances
            for (int k = 0; k < 5800; k++)
            {
                float wx = RandRange(-195f, 195f);
                float wz = (k < 2600) ? RandRange(-155f, 28f) : RandRange(28f, 155f);
                if (k % 8 == 0)
                    TryPlaceGroundTuft(pebbleXfs, wx, float.NaN, wz, 0.85f, 1.55f, 3.2f);
                else if (k % 4 == 0)
                    TryPlaceGroundTuft(wildflowerXfs, wx, float.NaN, wz, 0.90f, 1.55f, 3.2f);
                else
                    TryPlaceGroundTuft(grassTuftXfs, wx, float.NaN, wz, 0.95f, 1.80f, 3.2f);
            }

            // 5. Sculpted Organic Cliff Rock Outcrops along cliff scarps, waterfalls & riverbanks
            void TryPlaceCliffRock(float x, float z, float minS, float maxS, float forceY = float.NaN)
            {
                if (!ClearsWalkInInteriors(x, z)) return;
                if (!ClearsRoadsAndWater(x, z, 3.8f, -15.0f)) return;
                float gy = forceY;
                if (float.IsNaN(gy))
                {
                    if (!SampleTerrain(x, z, out gy, out _)) return;
                }
                if (gy < -0.8f) return;
                float sc = RandRange(minS, maxS);
                var pos = new Vector3(x, gy - 0.50f * sc, z);
                if (!ClearsAllSightlines(pos, 1.8f * sc, 2.0f * sc)) return;
                var basis = Basis.FromEuler(new Vector3(RandRange(-0.18f, 0.18f), RandRange(0f, Mathf.Tau), RandRange(-0.18f, 0.18f)))
                    .ScaledLocal(new Vector3(sc * RandRange(0.95f, 1.30f), sc * RandRange(0.85f, 1.20f), sc * RandRange(0.95f, 1.30f)));
                int kindIdx = (int)(MathF.Abs(x * 13f + z * 7f)) % 5;
                cliffRockXfs[kindIdx].Add(new Transform3D(basis, pos));
            }

            var cliffZones = new (float X0, float Z0, float X1, float Z1, int Count, float SMin, float SMax)[]
            {
                (-98f, 14f, -66f, 26f, 34, 1.05f, 1.95f),   // West scarp & waterfall lip
                (-86f, 8f, -58f, 46f, 40, 1.00f, 1.95f),    // West waterfall gorge
                (-64f, 24f, -20f, 29f, 28, 0.95f, 1.65f),   // South quay scarp
                (26f, 23f, 54f, 28f, 26, 0.95f, 1.65f),     // Harbor East scarp
                (50f, -4f, 78f, 34f, 40, 1.05f, 2.00f),     // East waterfall gorge
                (70f, 10f, 98f, 22f, 26, 1.10f, 1.95f),     // SE cliff flank
                (-92f, 84f, -12f, 114f, 40, 1.05f, 1.95f),  // SW opposite riverbank
                (8f, 62f, 104f, 108f, 60, 1.05f, 2.15f),    // V3 South riverbank & headland crags
                (-125f, -48f, -72f, -14f, 26, 1.15f, 2.10f),// West valley bluff outcrops
                (76f, -48f, 128f, -10f, 26, 1.15f, 2.10f),  // East valley bluff outcrops
                (26f, 68f, 88f, 94f, 28, 0.55f, 1.35f),     // R4 V3 south riverbank & bridgehead rocks
                (-74f, 88f, -8f, 108f, 24, 0.55f, 1.30f),   // R4 SW opposite river shoreline rocks
            };
            foreach (var (x0, z0, x1, z1, cnt, smin, smax) in cliffZones)
            {
                for (int k = 0; k < cnt; k++)
                {
                    float rx = RandRange(x0, x1);
                    float rz = RandRange(z0, z1);
                    TryPlaceCliffRock(rx, rz, smin, smax);
                }
            }
            // R4 Quay seawall waterline boulder clusters (grounding stone footings along river edge in V8/V3)
            for (int iq = 2; iq < quayDense.Length - 6; iq += 2)
            {
                var q = quayDense[iq];
                var (nxo, nzo, _) = QuayNormal(iq);
                float bx = q.X + nxo * RandRange(5.15f, 6.20f) + RandRange(-0.5f, 0.5f);
                float bz = q.Z + nzo * RandRange(5.15f, 6.20f) + RandRange(-0.5f, 0.5f);
                float sc = RandRange(0.24f, 0.42f);
                var pos = new Vector3(bx, 0.38f, bz);
                if (!ClearsAllSightlines(pos, 1.0f, 1.0f)) continue;
                var basis = Basis.FromEuler(new Vector3(RandRange(-0.12f, 0.12f), RandRange(0f, Mathf.Tau), RandRange(-0.12f, 0.12f))).ScaledLocal(Vector3.One * sc);
                cliffRockXfs[(iq / 2) % 5].Add(new Transform3D(basis, pos));
            }

            // Build MultiMesh batches
            int totalBatches = 0;
            int totalInstances = 0;
            int grassPebbleTotal = 0;

            void SpawnKitMultiMesh(string batchName, string kitNodeName, List<Transform3D> xfs, Color[] palette, bool castShadow, int leafMode, int stoneMode, bool countAsGrassBreakup = false)
            {
                if (xfs.Count == 0 || m8KitRoot == null) return;
                if (m8KitRoot.FindChild(kitNodeName, true, false) is not MeshInstance3D srcMi || srcMi.Mesh == null)
                {
                    Report($"M8 kit mesh found: {kitNodeName}", false);
                    return;
                }

                var mc = (Mesh)srcMi.Mesh.Duplicate();
                bool hasTint = false;
                for (int s = 0; s < mc.GetSurfaceCount(); s++)
                {
                    Material? sm = srcMi.GetSurfaceOverrideMaterial(s) ?? mc.SurfaceGetMaterial(s);
                    string rname = sm?.ResourceName ?? "";
                    if (rname.StartsWith("M8_LeafCard_", StringComparison.Ordinal) && leafShader != null)
                    {
                        var shMat = new ShaderMaterial { Shader = leafShader, ResourceName = rname };
                        if (leafTex != null) shMat.SetShaderParameter("leaf_tex", leafTex);
                        shMat.SetShaderParameter("foliage_mode", leafMode);
                        shMat.SetShaderParameter("alpha_scissor", 0.42f);
                        mc.SurfaceSetMaterial(s, shMat);
                        hasTint = true;
                    }
                    else if (rname == "M8_PropVC")
                    {
                        mc.SurfaceSetMaterial(s, new StandardMaterial3D
                        {
                            ResourceName = rname,
                            VertexColorUseAsAlbedo = true,
                            Roughness = 0.72f,
                            MetallicSpecular = 0.24f,
                        });
                    }
                    else if (rname == "M8_PropGlow")
                    {
                        mc.SurfaceSetMaterial(s, new StandardMaterial3D
                        {
                            ResourceName = rname,
                            AlbedoColor = new Color(1.0f, 0.72f, 0.28f),
                            EmissionEnabled = true,
                            Emission = new Color(1.0f, 0.62f, 0.16f),
                            EmissionEnergyMultiplier = 1.45f,
                            Roughness = 0.25f,
                        });
                    }
                    else if (rname == "M8_TreeBark")
                    {
                        mc.SurfaceSetMaterial(s, new StandardMaterial3D
                        {
                            ResourceName = rname,
                            AlbedoColor = new Color(0.32f, 0.21f, 0.13f),
                            Roughness = 0.90f,
                            MetallicSpecular = 0.10f,
                        });
                    }
                    else if (rname is "M8_GrassBladeVC" or "M8_WildflowerVC")
                    {
                        mc.SurfaceSetMaterial(s, new StandardMaterial3D
                        {
                            ResourceName = rname,
                            VertexColorUseAsAlbedo = true,
                            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                            Roughness = 0.78f,
                            MetallicSpecular = 0.12f,
                            BacklightEnabled = true,
                            Backlight = new Color(0.34f, 0.48f, 0.22f),
                        });
                        hasTint = true;
                    }
                    else if (rname is "MV2_WarmCliffStone" or "MV2_MossyCliffRock" && stoneShader != null)
                    {
                        var shMat = new ShaderMaterial { Shader = stoneShader, ResourceName = rname };
                        shMat.SetShaderParameter("surface_mode", stoneMode >= 0 ? stoneMode : (rname == "MV2_MossyCliffRock" ? 1 : 0));
                        mc.SurfaceSetMaterial(s, shMat);
                    }
                }

                bool useCols = hasTint && palette.Length > 0;
                var mm = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = useCols,
                    Mesh = mc,
                    InstanceCount = xfs.Count,
                };
                for (int i = 0; i < xfs.Count; i++)
                {
                    mm.SetInstanceTransform(i, xfs[i]);
                    if (useCols)
                    {
                        uint h = unchecked((uint)(i + 1) * 2654435761u);
                        mm.SetInstanceColor(i, palette[(h >> 8) % (uint)palette.Length]);
                    }
                }
                floraRoot.AddChild(new MultiMeshInstance3D
                {
                    Name = $"MV2_MM_{batchName}_{xfs.Count}",
                    Multimesh = mm,
                    CastShadow = castShadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                });
                totalBatches++;
                totalInstances += xfs.Count;
                if (countAsGrassBreakup)
                    grassPebbleTotal += xfs.Count;
            }

            void SpawnGlbMultiMesh(string batchName, string resPath, List<Transform3D> xfs, Color[] palette, bool castShadow, bool isFoliage)
            {
                if (xfs.Count == 0) return;
                var subMeshes = ExtractFoliageSubMeshes(resPath, isFoliage);
                for (int s = 0; s < subMeshes.Count; s++)
                {
                    var (mesh, localXf, tintable) = subMeshes[s];
                    bool useCols = isFoliage && tintable && palette.Length > 0;
                    var mm = new MultiMesh
                    {
                        TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                        UseColors = useCols,
                        Mesh = mesh,
                        InstanceCount = xfs.Count,
                    };
                    for (int i = 0; i < xfs.Count; i++)
                    {
                        mm.SetInstanceTransform(i, xfs[i] * localXf);
                        if (useCols)
                        {
                            uint h = unchecked((uint)(i + 1) * 2654435761u ^ (uint)s);
                            mm.SetInstanceColor(i, palette[(h >> 8) % (uint)palette.Length]);
                        }
                    }
                    floraRoot.AddChild(new MultiMeshInstance3D
                    {
                        Name = $"MV2_MM_{batchName}_{s}_{xfs.Count}",
                        Multimesh = mm,
                        CastShadow = castShadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                    });
                    totalBatches++;
                }
                totalInstances += xfs.Count;
            }

            var greenPalette = new[]
            {
                new Color(0.96f, 1.06f, 0.88f),
                new Color(1.06f, 1.12f, 0.82f),
                new Color(0.88f, 1.02f, 0.90f),
                new Color(1.02f, 1.06f, 0.94f),
            };
            var autumnGoldPalette = new[]
            {
                new Color(1.08f, 1.02f, 0.84f),
                new Color(1.12f, 0.94f, 0.78f),
                new Color(1.04f, 1.04f, 0.88f),
            };
            var blossomPalette = new[]
            {
                new Color(1.04f, 0.96f, 0.98f),
                new Color(1.00f, 0.92f, 0.96f),
                new Color(1.08f, 0.98f, 1.00f),
            };
            var lavenderPalette = new[]
            {
                new Color(1.00f, 0.94f, 1.08f),
                new Color(1.06f, 0.96f, 1.04f),
                new Color(0.94f, 0.96f, 1.10f),
            };
            var grassPalette = new[]
            {
                new Color(0.92f, 1.06f, 0.86f),
                new Color(1.04f, 1.10f, 0.84f),
                new Color(0.86f, 1.00f, 0.88f),
                new Color(1.08f, 1.06f, 0.78f),
            };

            // M8 Painterly Alpha-Cutout Leaf-Card Trees & Shrubs (Spherical Normals!)
            SpawnKitMultiMesh("BroadleafNear", "M8_Tree_Broadleaf", broadleafNearXfs, greenPalette, true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("BroadleafFar", "M8_Tree_Broadleaf", broadleafFarXfs, greenPalette, false, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GroveNear", "M8_Tree_Grove", groveNearXfs, greenPalette, true, leafMode: 1, stoneMode: -1);
            SpawnKitMultiMesh("GroveFar", "M8_Tree_Grove", groveFarXfs, greenPalette, false, leafMode: 1, stoneMode: -1);
            SpawnKitMultiMesh("AutumnNear", "M8_Tree_Autumn", autumnNearXfs, autumnGoldPalette, true, leafMode: 2, stoneMode: -1);
            SpawnKitMultiMesh("AutumnFar", "M8_Tree_Autumn", autumnFarXfs, autumnGoldPalette, false, leafMode: 2, stoneMode: -1);
            SpawnKitMultiMesh("CypressNear", "M8_Tree_Cypress", cypressNearXfs, greenPalette, true, leafMode: 3, stoneMode: -1);
            SpawnKitMultiMesh("CypressFar", "M8_Tree_Cypress", cypressFarXfs, greenPalette, false, leafMode: 3, stoneMode: -1);
            SpawnKitMultiMesh("BlossomNear", "M8_Tree_Blossom", blossomNearXfs, blossomPalette, true, leafMode: 4, stoneMode: -1);
            SpawnKitMultiMesh("BlossomFar", "M8_Tree_Blossom", blossomFarXfs, blossomPalette, false, leafMode: 4, stoneMode: -1);
            SpawnKitMultiMesh("MeadowBush", "M8_Shrub_Leafy", bushNearXfs, greenPalette, false, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("LavenderBush", "M8_Shrub_Blossom", lavenderXfs, lavenderPalette, false, leafMode: 5, stoneMode: -1);

            // M8 Curbside & Foundation Grass-Blade Tufts, Wildflower Clumps & Mossy Pebbles (3,000+!)
            SpawnKitMultiMesh("GrassTufts", "M8_GrassTuft", grassTuftXfs, grassPalette, false, leafMode: 0, stoneMode: -1, countAsGrassBreakup: true);
            SpawnKitMultiMesh("Wildflowers", "M8_WildflowerClump", wildflowerXfs, grassPalette, false, leafMode: 0, stoneMode: -1, countAsGrassBreakup: true);
            SpawnKitMultiMesh("MossyPebbles", "M8_MossyPebbles", pebbleXfs, Array.Empty<Color>(), false, leafMode: 0, stoneMode: 1, countAsGrassBreakup: true);

            // M8 Sculpted Organic Cliff Rock Outcrops
            string[] rockNames = { "M8_CliffRock_A", "M8_CliffRock_B", "M8_CliffRock_C", "M8_CliffRock_D", "M8_CliffRock_E" };
            for (int r = 0; r < 5; r++)
                SpawnKitMultiMesh($"CliffRock_{r}", rockNames[r], cliffRockXfs[r], Array.Empty<Color>(), true, leafMode: 0, stoneMode: r % 2 == 0 ? 1 : 0);

            // R4 Guild Hall Cozy Dressing & Kiln Yard Craft Clutter (instanced from lightweight kit.glb!)
            var gC = new Vector3(-46.0f, 11.50f, 8.2f);
            const float gY = 0.10f;
            var shelfXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, -6.2f, 0.06f, -5.82f)),
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, 3.6f, 0.06f, -5.82f)),
                new(Basis.FromEuler(new Vector3(0f, gY + MathF.PI * 0.5f, 0f)), LocalToWorld(gC, gY, -9.40f, 0.06f, -0.8f)),
            };
            var questBoardXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY + 0.55f, 0f)), LocalToWorld(gC, gY, -6.4f, 0.06f, 3.0f)),
            };
            var rackXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, 6.2f, 1.85f, -6.06f)),
            };
            var sconceXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, -4.6f, 2.35f, -6.12f)),
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, 4.6f, 2.35f, -6.12f)),
                new(Basis.FromEuler(new Vector3(0f, gY + MathF.PI * 0.5f, 0f)), LocalToWorld(gC, gY, -9.70f, 2.35f, 2.4f)),
                new(Basis.FromEuler(new Vector3(0f, gY - MathF.PI * 0.5f, 0f)), LocalToWorld(gC, gY, 9.70f, 2.35f, 2.4f)),
            };
            var kilnClutterXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, 0.25f, 0f)), new Vector3(-25.8f, 24.06f, 2.6f)),
                new(Basis.FromEuler(new Vector3(0f, -1.35f, 0f)), new Vector3(-31.8f, 24.06f, -1.2f)),
                new(Basis.FromEuler(new Vector3(0f, 0.65f, 0f)), new Vector3(-56.2f, 11.56f, 15.2f)),
                new(Basis.FromEuler(new Vector3(0f, gY + 1.57f, 0f)).ScaledLocal(Vector3.One * 0.85f), LocalToWorld(gC, gY, 6.6f, 0.06f, -5.2f)),
            };
            var guildTableXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, -5.6f, 0.06f, -1.2f)),
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, -5.6f, 0.06f, -4.0f)),
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, 4.8f, 0.06f, 2.4f)),
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, 4.8f, 0.06f, -0.8f)),
            };
            var guildWallLiningXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), gC),
            };
            var guildMantelXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, gY, 0f)), LocalToWorld(gC, gY, 8.2f, 0.06f, -4.40f)),
            };
            SpawnKitMultiMesh("GuildBookshelves", "M8_GuildBookshelf", shelfXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GuildQuestBoards", "M8_QuestBoard", questBoardXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GuildWeaponRacks", "M8_GuildWeaponRack", rackXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GuildSconces", "M8_WallSconce", sconceXfs, Array.Empty<Color>(), false, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GuildTablesAndBenches", "M8_GuildTableAndBench", guildTableXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GuildWallLining", "M8_GuildWallLining", guildWallLiningXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("GuildMantelProps", "M8_GuildMantelProps", guildMantelXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);
            SpawnKitMultiMesh("KilnCraftClutter", "M8_KilnClutterPack", kilnClutterXfs, Array.Empty<Color>(), true, leafMode: 0, stoneMode: -1);

            // Existing M7 quay props & sculpted Tripo market stalls
            Node3D mktNode = masterplan.FindChild("MV2_MarketStallsAndProps", true, false) as Node3D ?? floraRoot;
            SpawnGlbMultiMesh("HedgeRow", "res://assets/models/env/maro-bell/props/hedge_row_a.glb", hedgeRowXfs, greenPalette, true, true);
            SpawnKitBatch(mktNode, "SculptedMarketStall", "maro_market_stall.glb", marketStallAXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnGlbMultiMesh("BannerPole", "res://assets/models/env/maro-bell/props/bell_banner_pole.glb", bannerPoleXfs, greenPalette, true, false);
            SpawnGlbMultiMesh("RiverBoat", "res://assets/models/env/maro-bell/props/m7_river_boat.glb", riverBoatXfs, greenPalette, true, false);
            SpawnGlbMultiMesh("WoodenDock", "res://assets/models/env/maro-bell/props/m7_wooden_dock.glb", woodenDockXfs, greenPalette, true, false);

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
                    new Color(0.64f, 0.44f, 0.96f),
                    new Color(0.46f, 0.62f, 0.96f),
                    new Color(0.94f, 0.54f, 0.78f),
                    new Color(0.76f, 0.52f, 0.96f),
                };
                for (int i = 0; i < hydrangeaXfs.Count; i++)
                {
                    mmH.SetInstanceTransform(i, hydrangeaXfs[i]);
                    mmH.SetInstanceColor(i, hydCols[i % hydCols.Length]);
                }
                floraRoot.AddChild(new MultiMeshInstance3D
                {
                    Name = $"MV2_MM_Hydrangea_{hydrangeaXfs.Count}",
                    Multimesh = mmH,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                });
                totalBatches++;
                totalInstances += hydrangeaXfs.Count;
            }

            m8KitRoot?.Free();

            int rockCount = cliffRockXfs.Sum(l => l.Count);
            Report($"M8 curbside/foundation grass+wildflower+pebble breakup >= 3000 (got {grassPebbleTotal} tufts, {rockCount} cliff rocks)",
                grassPebbleTotal >= 3000 && rockCount >= 40);
            Report($"M8 MultiMesh total flora, rocks & props populated ({totalInstances} instances across {totalBatches} batches)",
                totalInstances >= 5000 && totalBatches > 0);
        }

        private static List<(Mesh Mesh, Transform3D LocalXf, bool Tintable)> ExtractFoliageSubMeshes(string resPath, bool isFoliage)
        {
            var result = new List<(Mesh, Transform3D, bool)>();
            Node3D? root = ResourceLoader.Exists(resPath) ? GD.Load<PackedScene>(resPath)?.Instantiate() as Node3D : null;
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
                                copy.Roughness = 0.70f;
                                copy.MetallicSpecular = 0.14f;
                                copy.BacklightEnabled = true;
                                copy.Backlight = new Color(0.40f, 0.56f, 0.24f);
                                if (copy.AlbedoTexture != null)
                                {
                                    copy.Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor;
                                    copy.AlphaScissorThreshold = 0.45f;
                                    copy.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
                                    copy.TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmapsAnisotropic;
                                }
                                hasTint = true;
                            }
                            else if (hasVc)
                            {
                                copy.VertexColorUseAsAlbedo = true;
                                copy.Roughness = 0.74f;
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
            void AddCluster(Vector3 center, float rx, float ry, float rz, Color col)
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
                    st.SetColor(col); st.AddVertex(apex);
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
                    Backlight = new Color(0.38f, 0.36f, 0.44f),
                });
            }

            AddCluster(new Vector3(0f, 0.22f, 0f), 0.92f, 0.40f, 0.92f, new Color(0.24f, 0.56f, 0.24f));
            AddCluster(new Vector3(-0.32f, 0.44f, 0.18f), 0.44f, 0.42f, 0.44f, Colors.White);
            AddCluster(new Vector3(0.30f, 0.46f, -0.18f), 0.46f, 0.44f, 0.46f, Colors.White);
            AddCluster(new Vector3(0.02f, 0.58f, 0.12f), 0.50f, 0.45f, 0.48f, Colors.White);
            return mesh;
        }

        private static void SpawnM7BlossomPollenParticles(Node3D masterplan)
        {
            var petalImg = Image.CreateEmpty(24, 24, false, Image.Format.Rgba8);
            for (int py = 0; py < 24; py++)
                for (int px = 0; px < 24; px++)
                {
                    float dx = (px - 11.5f) / 11.5f;
                    float dy = (py - 11.5f) / 8.5f;
                    float a = Mathf.Clamp(1.0f - (dx * dx + dy * dy), 0f, 1f);
                    petalImg.SetPixel(px, py, new Color(1f, 0.95f, 0.90f, a));
                }
            var petalTex = ImageTexture.CreateFromImage(petalImg);
            var petalMat = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                DepthDrawMode = BaseMaterial3D.DepthDrawModeEnum.Disabled,
                AlbedoColor = new Color(1.0f, 0.86f, 0.72f, 0.88f),
                AlbedoTexture = petalTex,
                EmissionEnabled = true,
                Emission = new Color(1.0f, 0.84f, 0.62f),
                EmissionEnergyMultiplier = 0.34f,
                BillboardMode = BaseMaterial3D.BillboardModeEnum.Particles,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                VertexColorUseAsAlbedo = true,
            };
            var proc = new ParticleProcessMaterial
            {
                EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Box,
                EmissionBoxExtents = new Vector3(14f, 3.0f, 14f),
                Direction = new Vector3(0.65f, -0.25f, 0.40f),
                Spread = 34f,
                InitialVelocityMin = 0.8f,
                InitialVelocityMax = 1.6f,
                Gravity = new Vector3(0.10f, -0.35f, 0.08f),
                ScaleMin = 0.75f,
                ScaleMax = 1.45f,
                Color = new Color(1.0f, 0.88f, 0.76f, 0.88f),
            };
            var zones = new (string Name, Vector3 Pos)[]
            {
                ("MV2_M7_SunlitPollen_Quay", new Vector3(-36.0f, 6.2f, 56.0f)),
                ("MV2_M7_SunlitPollen_Plaza", new Vector3(-2.5f, 27.5f, -4.5f)),
                ("MV2_M7_SunlitPollen_Sanctuary", new Vector3(0.0f, 39.2f, -52.0f)),
            };
            foreach (var (nm, p) in zones)
            {
                masterplan.AddChild(new GpuParticles3D
                {
                    Name = nm,
                    Position = p,
                    Amount = 110,
                    Lifetime = 4.2,
                    Preprocess = 3.0,
                    FixedFps = 30,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    VisibilityAabb = new Aabb(new Vector3(-18f, -6f, -18f), new Vector3(36f, 14f, 36f)),
                    ProcessMaterial = proc,
                    DrawPass1 = new QuadMesh { Size = new Vector2(0.18f, 0.12f), Material = petalMat },
                });
            }
            GD.Print($"{Tag}   INFO  Spawned {zones.Length} sunlit blossom/pollen GpuParticles3Ds");
        }

        private bool Report(string name, bool ok)
        {
            GD.Print($"{Tag}   {(ok ? "PASS" : "FAIL")}  {name}");
            if (!ok)
                _failures++;
            return ok;
        }
    }
}
