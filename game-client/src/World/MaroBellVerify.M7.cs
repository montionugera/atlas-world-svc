using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using AtlasWorld.Client.Content;
using Godot;

namespace AtlasWorld.Client.World
{
    public sealed partial class MaroBellVerify
    {
        // F-248 M7: 5 Concept Art comparison cameras (Shots 1..5).
        // Literal Vector3 floats are required so scripts/tests/env-cam-parity.test.mjs can verify frustum & sightline parity.
        // Shot 1: Riverside Market Quay & 3-Arch Stone Bridge (low sunlit lakeside promenade connecting market quay, boats, open 3-arch bridge vaults & rising Bell Sanctuary).
        private static readonly (Vector3 Pos, Vector3 LookAt) M7CamView1 = (new Vector3(-49.0f, 6.2f, 240.0f), new Vector3(-5.0f, 12.2f, 178.0f));
        // Shot 2: Main Market Boulevard (hero foreground character scale framing colorful stocked market stalls, sunlit avenue, Astrolabe & clear Bell Sanctuary vista).
        private static readonly (Vector3 Pos, Vector3 LookAt) M7CamView2 = (new Vector3(1.6f, 10.6f, 85.5f), new Vector3(0.0f, 19.2f, -55.0f));
        // Shot 3: Central Plaza & Golden Astrolabe Fountain (SE bench/planter/lantern foreground framing Astrolabe, blossom trees & Bell Sanctuary).
        private static readonly (Vector3 Pos, Vector3 LookAt) M7CamView3 = (new Vector3(17.5f, 17.2f, 22.0f), new Vector3(-2.0f, 22.0f, -25.0f));
        // Shot 4: Great Bell Sanctuary Arch & Grand Staircase (hero foreground adventurer framing colorful market stalls, blossoms, dressed landings & grand stairs up to Golden Bell).
        private static readonly (Vector3 Pos, Vector3 LookAt) M7CamView4 = (new Vector3(-4.5f, 18.2f, -21.5f), new Vector3(0.0f, 37.5f, -106.0f));
        // Shot 5: Bird's-Eye 9-Zone Town Overview (high S/SW 3/4 aerial framing full 9-zone dense town, BOTH twin waterfalls, river moat, aqueduct & hazy forested peaks).
        private static readonly (Vector3 Pos, Vector3 LookAt) M7CamView5 = (new Vector3(-28.0f, 194.0f, 480.0f), new Vector3(4.0f, 16.0f, 36.0f));

        private const string M7PavingShaderRes = "res://assets/shaders/maro_cobble_paving.gdshader";
        private const string M7TerrainShaderRes = "res://assets/shaders/maro_terrain_triplanar.gdshader";
        private const string M7SkyShaderRes = "res://assets/shaders/maro_sky_clouds.gdshader";
        private const string M7GroundMeadowTexRes = "res://assets/models/env/maro-bell/textures/m7_ground_meadow.png";
        private const string M7RoadCobbleTexRes = "res://assets/models/env/maro-bell/textures/m7_road_cobble.png";
        private const string M7PlazaFlagstoneTexRes = "res://assets/models/env/maro-bell/textures/m7_plaza_flagstone.png";
        private const string M7LayoutResPath = "res://assets/models/env/maro-bell/m7_foliage_waterfront_layout.json";

        private static readonly string[] M7ViewFiles =
        {
            "m7_view1_riverside_bridge.png",
            "m7_view2_market_boulevard.png",
            "m7_view3_central_plaza.png",
            "m7_view4_bell_sanctuary.png",
            "m7_view5_birds_eye_town.png",
        };

        private sealed class M7LayoutStats
        {
            public bool LayoutPresent { get; set; }
            public int AssetKeysLoaded { get; set; }
            public int MissingAssets { get; set; }
            public int MultiMeshBatches { get; set; }
            public int TotalInstances { get; set; }
            public Node3D? Root { get; set; }
        }

        private async Task RenderM7Views(Node3D m1Root, Camera3D m1Cam, string outDir)
        {
            if (M6Only)
                return;

            Godot.Environment? env = m1Root.GetChildren().OfType<WorldEnvironment>().FirstOrDefault()?.Environment;
            Sky? sky = env?.Sky;
            Material? originalSkyMaterial = sky?.SkyMaterial;
            ProceduralSkyMaterial? skyMat = originalSkyMaterial as ProceduralSkyMaterial;
            DirectionalLight3D? sun = m1Root.GetChildren().OfType<DirectionalLight3D>().FirstOrDefault();
            OmniLight3D? astrolabeFill = m1Root.FindChild("M5_AstrolabeCoreFillLight", true, false) as OmniLight3D;
            float astrolabeFillEnergyBefore = astrolabeFill?.LightEnergy ?? 0.0f;

            // Capture full pre-M7 state for guaranteed restoration in finally before RunM4UncappedGpuProfile.
            Viewport.Msaa msaaBefore = _vp!.Msaa3D;
            var camBefore = (m1Cam.Transform, m1Cam.Projection, m1Cam.Fov, m1Cam.Size, m1Cam.Near, m1Cam.Far);
            var sunBefore = sun != null
                ? (
                    sun.Transform,
                    sun.LightColor,
                    sun.LightEnergy,
                    sun.LightAngularDistance,
                    sun.ShadowBias,
                    sun.ShadowNormalBias,
                    sun.ShadowBlur,
                    sun.DirectionalShadowMode,
                    sun.DirectionalShadowMaxDistance
                )
                : default;
            var skyBefore = skyMat != null
                ? (skyMat.SkyTopColor, skyMat.SkyHorizonColor, skyMat.GroundHorizonColor)
                : default;
            var envBefore = env != null
                ? (
                    env.AmbientLightSource,
                    env.AmbientLightSkyContribution,
                    env.AmbientLightColor,
                    env.AmbientLightEnergy,
                    env.TonemapMode,
                    env.TonemapExposure,
                    env.TonemapWhite,
                    env.SsaoEnabled,
                    env.SsaoRadius,
                    env.SsaoIntensity,
                    env.SsaoPower,
                    env.SsaoLightAffect,
                    env.FogEnabled,
                    env.FogMode,
                    env.FogDepthBegin,
                    env.FogDepthEnd,
                    env.FogDepthCurve,
                    env.FogLightColor,
                    env.FogDensity,
                    env.FogAerialPerspective,
                    env.FogSkyAffect,
                    env.AdjustmentEnabled,
                    env.AdjustmentBrightness,
                    env.AdjustmentContrast,
                    env.AdjustmentSaturation,
                    env.GlowEnabled,
                    env.GlowIntensity,
                    env.GlowStrength,
                    env.GlowBloom,
                    env.GlowHdrThreshold
                )
                : default;
            string beforeState = M7SceneState(m1Root, env, sun);

            var hiddenForM7 = new List<Node3D>();
            var hiddenForV5 = new List<(Node3D Node, bool PrevVisible)>();
            var disabledColliders = new List<(CollisionShape3D Shape, bool PrevDisabled)>();
            var savedTransforms = new List<(Node3D Node, Transform3D Prev)>();
            var savedMatOverrides = new List<(MeshInstance3D Mi, Material? Prev)>();
            var savedSurfOverrides = new List<(MeshInstance3D Mi, int Surface, Material? Prev)>();
            M7LayoutStats? layoutStats = null;
            Node3D? npcRoot = null;

            try
            {
                // 1. Hide M1 tree/whitebox placeholders, detached keep/aqueduct & CW12/CW01 quay walls (and disable their colliders).
                HideM7LegacyClutter(m1Root, hiddenForM7, disabledColliders);

                // 1b. Lower oversized M3 South Gate bastions/portal vertically in M7 so the rivergate reads as a storybook market pavilion instead of a 22m fortress drum.
                SoftenM7SouthGateBastions(m1Root, savedTransforms);

                // 2. Apply M6 kit materials to any M7_* district/infill/courtyard/civic houses present in the masterplan GLB.
                ApplyM7HouseMaterials(m1Root, savedSurfOverrides);

                // 3. Upgrade paving & ground materials (preserving all existing walkable StaticBody3D colliders).
                ApplyM7PavingMaterials(m1Root, savedMatOverrides, savedSurfOverrides);

                // 4. Upgrade terrain, curtain/quay/retaining walls, bridge, gates, bastions & M1/M7 civic landmarks.
                ApplyM7TerrainAndWallMaterials(m1Root, savedMatOverrides, savedSurfOverrides);

                // 4b. Tone down saturated neon-yellow gold (M1_GoldAccent / M5_GoldOrnament / M5_SanctuaryTrimGold / M5_BellBronzeGold) to warm antique gold.
                ApplyM7AntiqueGoldOverrides(m1Root, savedSurfOverrides);

                // 4c. Apply M7-scoped muted teal/deep river water override on M4_RiverSurface_Main, cascade ribbon shader on M4_Waterfall_*_Cascade & soft misty fountain ribbons (restored in finally).
                ApplyM7RiverWaterOverride(m1Root, savedMatOverrides);
                ApplyM7WaterfallCascadeOverride(m1Root, savedMatOverrides);
                ApplyM7FountainRibbonOverride(m1Root, savedMatOverrides);

                // 5. Load foliage, market wares & waterfront MultiMesh batches from layout JSON (if present).
                layoutStats = PopulateM7FoliageAndWaterfront(m1Root);

                // 5b. Spawn pedestrian scale maro_folk_girl NPCs in social clusters across V1..V4 (freed in finally).
                npcRoot = PopulateM7PedestrianNpcs(m1Root);

                // 6. Tune ACES tonemap, warm late-afternoon golden-hour raking side light, cool azure shadow fill, layered aerial haze & restrained painterly saturation.
                _vp.Msaa3D = Viewport.Msaa.Msaa4X;
                if (sun != null)
                {
                    sun.RotationDegrees = new Vector3(-20.0f, 68.0f, 0.0f);
                    sun.LightColor = new Color(1.0f, 0.84f, 0.60f);
                    sun.LightEnergy = 2.28f;
                    sun.LightAngularDistance = 2.2f;
                    sun.ShadowBias = 0.02f;
                    sun.ShadowNormalBias = 0.45f;
                    sun.ShadowBlur = 2.4f;
                    sun.DirectionalShadowMode = DirectionalLight3D.ShadowMode.Parallel4Splits;
                    sun.DirectionalShadowMaxDistance = 680.0f;
                }
                if (astrolabeFill != null)
                {
                    astrolabeFill.LightEnergy = 0.50f;
                }
                Shader? skyShader = ResourceLoader.Exists(M7SkyShaderRes) ? GD.Load<Shader>(M7SkyShaderRes) : null;
                if (sky != null && skyShader != null)
                {
                    sky.SkyMaterial = new ShaderMaterial { Shader = skyShader };
                }
                else if (skyMat != null)
                {
                    skyMat.SkyTopColor = new Color(0.14f, 0.44f, 0.88f);
                    skyMat.SkyHorizonColor = new Color(0.76f, 0.88f, 0.98f);
                    skyMat.GroundHorizonColor = new Color(0.68f, 0.78f, 0.88f);
                }
                if (env != null)
                {
                    env.AmbientLightSource = Godot.Environment.AmbientSource.Sky;
                    env.AmbientLightSkyContribution = 0.62f;
                    env.AmbientLightColor = new Color(0.48f, 0.70f, 0.96f);
                    env.AmbientLightEnergy = 0.54f;
                    env.TonemapMode = Godot.Environment.ToneMapper.Aces;
                    env.TonemapExposure = 0.99f;
                    env.TonemapWhite = 5.6f;
                    env.SsaoEnabled = true;
                    env.SsaoRadius = 1.85f;
                    env.SsaoIntensity = 2.60f;
                    env.SsaoPower = 1.75f;
                    env.SsaoLightAffect = 0.24f;
                    env.FogEnabled = true;
                    env.FogMode = Godot.Environment.FogModeEnum.Depth;
                    env.FogDepthBegin = 115.0f;
                    env.FogDepthEnd = 740.0f;
                    env.FogDepthCurve = 1.05f;
                    env.FogDensity = 0.72f;
                    env.FogLightColor = new Color(0.68f, 0.83f, 0.97f);
                    env.FogAerialPerspective = 0.82f;
                    env.FogSkyAffect = 0.05f;
                    env.AdjustmentEnabled = true;
                    env.AdjustmentBrightness = 1.01f;
                    env.AdjustmentContrast = 1.06f;
                    env.AdjustmentSaturation = 0.89f;
                    env.GlowEnabled = true;
                    env.GlowIntensity = 0.20f;
                    env.GlowStrength = 0.66f;
                    env.GlowBloom = 0.06f;
                    env.GlowHdrThreshold = 1.15f;
                }

                for (int w = 0; w < 2; w++)
                    await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
                for (int w = 0; w < 3; w++)
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

                // 7. Run M7 EnvRenderPreGate (5-shot sightlines + deprecated placeholder checks).
                VerifyM7EnvRenderPreGate(m1Root);

                // 8. Capture all 5 Concept Art comparison plates (1600x1200 4:3).
                m1Cam.Projection = Camera3D.ProjectionType.Perspective;
                m1Cam.Near = 0.2f;
                m1Cam.Far = 1850.0f;

                m1Cam.Fov = 57.0f;
                m1Cam.Position = M7CamView1.Pos;
                m1Cam.LookAt(M7CamView1.LookAt, Vector3.Up);
                await Save(outDir, "m7_view1_riverside_bridge.png");

                m1Cam.Fov = 49.0f;
                m1Cam.Position = M7CamView2.Pos;
                m1Cam.LookAt(M7CamView2.LookAt, Vector3.Up);
                await Save(outDir, "m7_view2_market_boulevard.png");

                m1Cam.Fov = 53.0f;
                m1Cam.Position = M7CamView3.Pos;
                m1Cam.LookAt(M7CamView3.LookAt, Vector3.Up);
                await Save(outDir, "m7_view3_central_plaza.png");

                m1Cam.Fov = 56.0f;
                m1Cam.Position = M7CamView4.Pos;
                m1Cam.LookAt(M7CamView4.LookAt, Vector3.Up);
                await Save(outDir, "m7_view4_bell_sanctuary.png");

                // Hide distant 1.3m characters (girlSouth, girlNorth, plaza/stair girls & M7 pedestrian NPCs) during V5 so they do not speck at 440 m.
                HideCharactersForV5(m1Root, npcRoot, hiddenForV5);

                // Per-view V5 unified depth fog so the 410-580 m town/waterfall/aqueduct remain crisp while distant foothills & alpine peaks layer smoothly into azure haze.
                if (env != null)
                {
                    env.FogDepthBegin = 445.0f;
                    env.FogDepthEnd = 1180.0f;
                    env.FogDepthCurve = 1.08f;
                    env.FogDensity = 0.60f;
                    env.FogAerialPerspective = 0.80f;
                }

                m1Cam.Fov = 41.0f;
                m1Cam.Position = M7CamView5.Pos;
                m1Cam.LookAt(M7CamView5.LookAt, Vector3.Up);
                await Save(outDir, "m7_view5_birds_eye_town.png");

                // 9. Measure GPU frame time & draw-call budget under full M7 scene load (at Shot 5 overview).
                await VerifyM7PerformanceBudget();

                if (env != null)
                {
                    env.FogDepthBegin = 115.0f;
                    env.FogDepthEnd = 740.0f;
                    env.FogDepthCurve = 1.05f;
                    env.FogDensity = 0.72f;
                    env.FogAerialPerspective = 0.82f;
                }

                RestoreCharactersAfterV5(hiddenForV5);
            }
            finally
            {
                RestoreCharactersAfterV5(hiddenForV5);

                if (npcRoot != null && GodotObject.IsInstanceValid(npcRoot))
                {
                    npcRoot.GetParent()?.RemoveChild(npcRoot);
                    npcRoot.QueueFree();
                }

                if (layoutStats?.Root != null && GodotObject.IsInstanceValid(layoutStats.Root))
                {
                    layoutStats.Root.GetParent()?.RemoveChild(layoutStats.Root);
                    layoutStats.Root.QueueFree();
                }

                for (int i = savedSurfOverrides.Count - 1; i >= 0; i--)
                {
                    var (mi, surf, prev) = savedSurfOverrides[i];
                    if (GodotObject.IsInstanceValid(mi))
                        mi.SetSurfaceOverrideMaterial(surf, prev);
                }
                for (int i = savedMatOverrides.Count - 1; i >= 0; i--)
                {
                    var (mi, prev) = savedMatOverrides[i];
                    if (GodotObject.IsInstanceValid(mi))
                        mi.MaterialOverride = prev;
                }

                for (int i = savedTransforms.Count - 1; i >= 0; i--)
                {
                    var (node, prevXf) = savedTransforms[i];
                    if (GodotObject.IsInstanceValid(node))
                        node.Transform = prevXf;
                }

                foreach (var (shape, prevDisabled) in disabledColliders)
                {
                    if (GodotObject.IsInstanceValid(shape))
                        shape.Disabled = prevDisabled;
                }

                foreach (Node3D hidden in hiddenForM7)
                {
                    if (GodotObject.IsInstanceValid(hidden))
                        hidden.Visible = true;
                }

                _vp.Msaa3D = msaaBefore;
                (m1Cam.Transform, m1Cam.Projection, m1Cam.Fov, m1Cam.Size, m1Cam.Near, m1Cam.Far) = camBefore;

                if (sun != null)
                {
                    sun.Transform = sunBefore.Transform;
                    sun.LightColor = sunBefore.LightColor;
                    sun.LightEnergy = sunBefore.LightEnergy;
                    sun.LightAngularDistance = sunBefore.LightAngularDistance;
                    sun.ShadowBias = sunBefore.ShadowBias;
                    sun.ShadowNormalBias = sunBefore.ShadowNormalBias;
                    sun.ShadowBlur = sunBefore.ShadowBlur;
                    sun.DirectionalShadowMode = sunBefore.DirectionalShadowMode;
                    sun.DirectionalShadowMaxDistance = sunBefore.DirectionalShadowMaxDistance;
                }
                if (astrolabeFill != null && GodotObject.IsInstanceValid(astrolabeFill))
                    astrolabeFill.LightEnergy = astrolabeFillEnergyBefore;

                if (sky != null)
                    sky.SkyMaterial = originalSkyMaterial;

                if (skyMat != null)
                {
                    skyMat.SkyTopColor = skyBefore.SkyTopColor;
                    skyMat.SkyHorizonColor = skyBefore.SkyHorizonColor;
                    skyMat.GroundHorizonColor = skyBefore.GroundHorizonColor;
                }

                if (env != null)
                {
                    env.AmbientLightSource = envBefore.AmbientLightSource;
                    env.AmbientLightSkyContribution = envBefore.AmbientLightSkyContribution;
                    env.AmbientLightColor = envBefore.AmbientLightColor;
                    env.AmbientLightEnergy = envBefore.AmbientLightEnergy;
                    env.TonemapMode = envBefore.TonemapMode;
                    env.TonemapExposure = envBefore.TonemapExposure;
                    env.TonemapWhite = envBefore.TonemapWhite;
                    env.SsaoEnabled = envBefore.SsaoEnabled;
                    env.SsaoRadius = envBefore.SsaoRadius;
                    env.SsaoIntensity = envBefore.SsaoIntensity;
                    env.SsaoPower = envBefore.SsaoPower;
                    env.SsaoLightAffect = envBefore.SsaoLightAffect;
                    env.FogEnabled = envBefore.FogEnabled;
                    env.FogMode = envBefore.FogMode;
                    env.FogDepthBegin = envBefore.FogDepthBegin;
                    env.FogDepthEnd = envBefore.FogDepthEnd;
                    env.FogDepthCurve = envBefore.FogDepthCurve;
                    env.FogLightColor = envBefore.FogLightColor;
                    env.FogDensity = envBefore.FogDensity;
                    env.FogAerialPerspective = envBefore.FogAerialPerspective;
                    env.FogSkyAffect = envBefore.FogSkyAffect;
                    env.AdjustmentEnabled = envBefore.AdjustmentEnabled;
                    env.AdjustmentBrightness = envBefore.AdjustmentBrightness;
                    env.AdjustmentContrast = envBefore.AdjustmentContrast;
                    env.AdjustmentSaturation = envBefore.AdjustmentSaturation;
                    env.GlowEnabled = envBefore.GlowEnabled;
                    env.GlowIntensity = envBefore.GlowIntensity;
                    env.GlowStrength = envBefore.GlowStrength;
                    env.GlowBloom = envBefore.GlowBloom;
                    env.GlowHdrThreshold = envBefore.GlowHdrThreshold;
                }
            }

            string afterState = M7SceneState(m1Root, env, sun);
            Report($"F-248 M7 atmosphere, camera & visibility state restored (before={beforeState}; after={afterState})",
                afterState == beforeState);
        }

        private string M7SceneState(Node3D m1Root, Godot.Environment? env, DirectionalLight3D? sun)
        {
            int visible = 0;
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is GeometryInstance3D gi && gi.Visible) visible++;
            }
            string sunRot = sun != null
                ? string.Create(CultureInfo.InvariantCulture, $"({sun.RotationDegrees.X:F2}, {sun.RotationDegrees.Y:F2}, {sun.RotationDegrees.Z:F2})")
                : "none";
            string skyTop = (env?.Sky?.SkyMaterial as ProceduralSkyMaterial)?.SkyTopColor.ToHtml() ?? "none";
            return $"msaa={_vp!.Msaa3D}, sun={sunRot}/{sun?.LightEnergy:F2}/{sun?.DirectionalShadowMode}, sky={skyTop}, "
                 + $"tm={env?.TonemapMode}/{env?.TonemapExposure:F2}/{env?.TonemapWhite:F2}, "
                 + $"amb={env?.AmbientLightSkyContribution:F2}/{env?.AmbientLightColor.ToHtml()}/{env?.AmbientLightEnergy:F2}, "
                 + $"fog={env?.FogMode}/{env?.FogDepthBegin:F1}..{env?.FogDepthEnd:F1}/{env?.FogDensity:F5}/{env?.FogAerialPerspective:F2}, "
                 + $"ssao={env?.SsaoIntensity:F2}/{env?.SsaoPower:F2}/{env?.SsaoLightAffect:F2}, visible={visible}";
        }

        private static bool IsM7HiddenLegacyName(string nm) =>
            nm.Contains("ScaleRef", StringComparison.Ordinal)
            || nm.StartsWith("M1_ValleyTree", StringComparison.Ordinal)
            || nm.StartsWith("M1_PlazaTreeTrunk_", StringComparison.Ordinal)
            || nm.StartsWith("M1_PlazaBlossomCrown_", StringComparison.Ordinal)
            || nm.StartsWith("M1_DistantKeep_", StringComparison.Ordinal)
            || nm.StartsWith("M7_DistantKeep_", StringComparison.Ordinal)
            || nm.StartsWith("M1_HighAqueduct_", StringComparison.Ordinal)
            || nm.StartsWith("M1_AqueductPier_", StringComparison.Ordinal)
            || nm == "M1_Zone5_AdventurersGuild_Hall_24m"
            || nm == "M1_Zone5_GuildSpire"
            || nm == "M1_Zone6_InnTavern_Main_14m"
            || nm == "M1_Zone7_ShrineRotunda_15m"
            || nm == "M1_Zone7_ShrineDome"
            || nm.StartsWith("M1_Windmill_", StringComparison.Ordinal)
            || nm == "M7_HillWindmill_NE"
            || nm == "CW12_SouthWest_QuayWall"
            || nm == "CW01_SouthEast_QuayWall"
            || nm == "M3_SouthGate_ArchPortal"
            || nm == "M3_Bastion_B01"
            || nm == "M3_Bastion_B02"
            || nm == "M3_BastionRoof_B01"
            || nm == "M3_BastionRoof_B02"
            || nm == "QW04_SouthBank_EastQuay"
            || nm == "QW03_SouthBank_WestQuay"
            || nm == "M4_WetBankBand_South"
            || nm == "M2_Route03_MountSwitchback_T1Ato1B_West"
            || nm == "M2_Route04_MountSwitchback_T1Bto2A_East";

        private static void HideM7LegacyClutter(
            Node3D m1Root,
            List<Node3D> hidden,
            List<(CollisionShape3D Shape, bool PrevDisabled)> disabledColliders)
        {
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not Node3D n3) continue;
                string nm = n3.Name.ToString();
                if (!IsM7HiddenLegacyName(nm)) continue;

                if (n3.Visible)
                {
                    n3.Visible = false;
                    hidden.Add(n3);
                }

                if (nm == "CW12_SouthWest_QuayWall"
                    || nm == "CW01_SouthEast_QuayWall"
                    || nm == "QW03_SouthBank_WestQuay")
                {
                    var colStack = new Stack<Node>();
                    colStack.Push(n3);
                    while (colStack.Count > 0)
                    {
                        Node colNode = colStack.Pop();
                        foreach (Node c in colNode.GetChildren()) colStack.Push(c);
                        if (colNode is CollisionShape3D cs && !cs.Disabled)
                        {
                            disabledColliders.Add((cs, cs.Disabled));
                            cs.Disabled = true;
                        }
                    }
                }
            }
        }

        private static void SoftenM7SouthGateBastions(
            Node3D m1Root,
            List<(Node3D Node, Transform3D Prev)> savedTransforms)
        {
            const float gateHeightScale = 0.62f;
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not Node3D n3) continue;
                string nm = n3.Name.ToString();
                if (nm == "M3_Bastion_B01"
                    || nm == "M3_Bastion_B02"
                    || nm == "M3_SouthGate_ArchPortal")
                {
                    savedTransforms.Add((n3, n3.Transform));
                    n3.Scale = new Vector3(n3.Scale.X, n3.Scale.Y * gateHeightScale, n3.Scale.Z);
                }
                else if (nm == "M3_BastionRoof_B01" || nm == "M3_BastionRoof_B02")
                {
                    savedTransforms.Add((n3, n3.Transform));
                    // Lowered drum top sits at 17.05 * 0.62 = 10.57m; roof local half-height is 2.6 * 0.62 = 1.61m -> center Y = 12.18m.
                    n3.Position = new Vector3(n3.Position.X, 12.18f, n3.Position.Z);
                    n3.Scale = new Vector3(n3.Scale.X, n3.Scale.Y * gateHeightScale, n3.Scale.Z);
                }
            }
        }

        private static Texture2D? FindM5AshlarTexture(Node3D m1Root)
        {
            var ashlarSearch = new Stack<Node>();
            ashlarSearch.Push(m1Root);
            while (ashlarSearch.Count > 0)
            {
                Node cur = ashlarSearch.Pop();
                foreach (Node c in cur.GetChildren()) ashlarSearch.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null) continue;
                if (!mi.Name.ToString().StartsWith("M5_BellSanctuary_", StringComparison.Ordinal)) continue;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    if ((mi.GetSurfaceOverrideMaterial(s) ?? mi.Mesh.SurfaceGetMaterial(s)) is BaseMaterial3D bm
                        && bm.AlbedoTexture != null
                        && (mi.Mesh.SurfaceGetMaterial(s)?.ResourceName ?? "") == "M5_SanctuaryLimestone")
                    {
                        return bm.AlbedoTexture;
                    }
                }
            }
            return null;
        }

        private static bool IsM7LandscapeOrCivicNode(string nm) =>
            nm == "M7_MountainCrags"
            || nm == "M7_AlpineHorizonRange"
            || nm == "M7_ValleyAqueduct"
            || nm == "M7_SanctuaryGardenTerraces"
            || nm == "M7_BlvdStairGardenTerraces"
            || nm.StartsWith("M7_DistantKeep_", StringComparison.Ordinal)
            || nm.StartsWith("M7_HillWindmill_", StringComparison.Ordinal)
            || nm.StartsWith("M7_WaterfallLedges_", StringComparison.Ordinal)
            || nm.StartsWith("M7_SanctuaryStairSpandrel_", StringComparison.Ordinal)
            || nm.StartsWith("M7_Route06_Embankment", StringComparison.Ordinal);

        private static Shader? _m7HouseKitShader;
        private static Shader? _m7WeatheredStoneShader;

        private static ShaderMaterial CreateM7WeatheredStoneMaterial(
            Texture2D? tex,
            Color baseTint,
            float uvScale,
            float roughness,
            bool doubleSided = false)
        {
            _m7WeatheredStoneShader ??= new Shader
            {
                Code = @"shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;
uniform sampler2D stone_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool use_tex = true;
uniform vec3 base_tint : source_color = vec3(0.79, 0.72, 0.62);
uniform vec3 warm_patina : source_color = vec3(0.70, 0.58, 0.44);
uniform vec3 moss_tint : source_color = vec3(0.32, 0.42, 0.25);
uniform float uv_scale = 0.065;
uniform float base_roughness = 0.82;
varying vec3 v_world_pos;
varying vec3 v_world_normal;
float hash21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
	           mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm2(vec2 p) {
	return vnoise(p) * 0.65 + vnoise(p * 2.13 + vec2(11.7, 23.4)) * 0.35;
}
void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}
void fragment() {
	vec3 w = pow(abs(v_world_normal), vec3(4.0));
	w /= max(dot(w, vec3(1.0)), 0.0001);
	vec3 tex_col = vec3(0.86);
	if (use_tex) {
		vec3 cx = texture(stone_tex, v_world_pos.zy * uv_scale).rgb;
		vec3 cy = texture(stone_tex, v_world_pos.xz * uv_scale).rgb;
		vec3 cz = texture(stone_tex, v_world_pos.xy * uv_scale).rgb;
		tex_col = cx * w.x + cy * w.y + cz * w.z;
	}
	float macro = fbm2(v_world_pos.xz * 0.055 + vec2(v_world_pos.y * 0.04, -v_world_pos.y * 0.03));
	float micro = vnoise(v_world_pos.xz * 0.42 + vec2(v_world_pos.y * 0.55));
	vec3 stone = tex_col * mix(base_tint * 0.90, mix(base_tint * 1.08, warm_patina, 0.35), smoothstep(0.24, 0.78, macro));
	stone *= mix(0.92, 1.07, micro);
	// Soft mossy water-edge patina near river level (y < 1.2m) & subtle sunlit top lightening
	float water_moss = (1.0 - smoothstep(-2.4, 1.4, v_world_pos.y + (macro - 0.5) * 1.1)) * smoothstep(0.32, 0.72, macro);
	stone = mix(stone, stone * moss_tint * 1.45, water_moss * 0.48);
	ALBEDO = stone;
	ROUGHNESS = clamp(base_roughness + (macro - 0.5) * 0.10, 0.55, 0.96);
	METALLIC = 0.02;
	SPECULAR = 0.25;
}"
            };
            var sm = new ShaderMaterial { Shader = _m7WeatheredStoneShader };
            sm.SetShaderParameter("use_tex", tex != null);
            if (tex != null) sm.SetShaderParameter("stone_tex", tex);
            sm.SetShaderParameter("base_tint", baseTint);
            sm.SetShaderParameter("uv_scale", uvScale);
            sm.SetShaderParameter("base_roughness", roughness);
            return sm;
        }

        // Hue-selective M7 house kit shader: samples m6_kit_basecolor.png (sRGB via source_color) + linear COLOR.rgb
        // with world-space painterly roof/plaster weathering variation + ORM/Normal/UV2 detail parity while leaving M6_* houses untouched.
        private static ShaderMaterial M7HouseKitMaterial(Texture2D?[] t, bool detail)
        {
            _m7HouseKitShader ??= new Shader
            {
                Code = @"shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;
uniform sampler2D texture_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D texture_normal : hint_roughness_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D texture_orm : hint_roughness_g, filter_linear_mipmap, repeat_enable;
uniform sampler2D texture_detail_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform bool use_detail = true;
varying vec3 v_world_pos;
float hash21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
	           mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x), f.y);
}
void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}
void fragment() {
	vec3 base_tex = texture(texture_albedo, UV).rgb;
	vec3 vc = COLOR.rgb;
	float block_h = hash21(floor(v_world_pos.xz / 11.0));
	float weather = vnoise(v_world_pos.xz * 0.16 + vec2(v_world_pos.y * 0.22));
	vec3 tinted_vc;
	// Smooth district cohesion mask: civic/sanctuary core favors painterly slate-blue, outer residential districts harmonize in warm sun-baked terracotta
	float civic_core = (1.0 - smoothstep(32.0, 74.0, abs(v_world_pos.x))) * (1.0 - smoothstep(35.0, 95.0, v_world_pos.z));
	float outer_res = smoothstep(56.0, 118.0, abs(v_world_pos.x)) + smoothstep(68.0, 132.0, v_world_pos.z) * 0.65;
	outer_res = clamp(outer_res, 0.0, 1.0);
	if (vc.b > vc.r * 1.45 && vc.b > 0.14) {
		// Painterly desaturated Mediterranean slate-blue roofs (soften electric cobalt; gently warm isolated outer blue tiles)
		vec3 slate_blue = mix(vec3(0.24, 0.36, 0.50), vec3(0.32, 0.44, 0.56), block_h);
		vec3 muted_terra = mix(vec3(0.56, 0.32, 0.22), vec3(0.62, 0.38, 0.25), block_h);
		float lum = dot(vc, vec3(0.25, 0.35, 0.40));
		vec3 base_blue = mix(vc * vec3(0.86, 0.94, 0.90), slate_blue * (0.75 + lum * 1.15), 0.55);
		tinted_vc = mix(base_blue, muted_terra * (0.85 + lum * 0.65), outer_res * 0.52 * (1.0 - civic_core)) * mix(0.92, 1.07, weather);
	} else if (vc.r > vc.b * 2.0 && vc.r > 0.28) {
		// Sun-baked storybook terracotta/apricot roofs (desaturate loud crimson into warm painterly clay)
		vec3 clay_target = mix(vec3(0.58, 0.32, 0.20), vec3(0.68, 0.40, 0.25), block_h);
		tinted_vc = mix(vc * vec3(0.92, 0.98, 0.92), clay_target, 0.52) * mix(0.92, 1.07, weather);
	} else if (abs(vc.r - vc.b) < 0.07 && vc.b < 0.25 && vc.b > 0.10 && vc.r < 0.23) {
		tinted_vc = vc * mix(1.02, 1.15, weather);
	} else {
		// Warm sunlit cream/ochre/sandstone plaster with painterly weathering patina
		vec3 plaster_var = mix(vec3(0.92, 0.87, 0.79), vec3(1.00, 0.96, 0.89), block_h * 0.55 + weather * 0.45);
		tinted_vc = vc * plaster_var;
	}
	vec3 albedo = base_tex * tinted_vc;
	if (use_detail) {
		vec4 detail_tex = texture(texture_detail_albedo, UV2);
		albedo = mix(albedo, detail_tex.rgb, detail_tex.a);
	}
	ALBEDO = albedo;
	vec4 orm_tex = texture(texture_orm, UV);
	ROUGHNESS = clamp(orm_tex.g + (weather - 0.5) * 0.08, 0.35, 0.96);
	SPECULAR = 0.46;
	METALLIC = 0.0;
	NORMAL_MAP = texture(texture_normal, UV).rgb;
	NORMAL_MAP_DEPTH = 1.0;
	AO = orm_tex.r;
	AO_LIGHT_AFFECT = 0.34;
}"
            };
            var sm = new ShaderMaterial { Shader = _m7HouseKitShader };
            if (t[0] is Texture2D alb) sm.SetShaderParameter("texture_albedo", alb);
            if (t[1] is Texture2D nrm) sm.SetShaderParameter("texture_normal", nrm);
            if (t[2] is Texture2D orm) sm.SetShaderParameter("texture_orm", orm);
            bool enableDetail = detail && t[4] != null;
            sm.SetShaderParameter("use_detail", enableDetail);
            if (t[4] is Texture2D det) sm.SetShaderParameter("texture_detail_albedo", det);
            return sm;
        }

        private void ApplyM7HouseMaterials(
            Node3D m1Root,
            List<(MeshInstance3D Mi, int Surface, Material? Prev)> savedSurfOverrides)
        {
            var tex = M6TexFiles.Select(f => ResourceLoader.Exists(M6TexDir + f) ? GD.Load<Texture2D>(M6TexDir + f) : null).ToArray();
            var kitMat = M7HouseKitMaterial(tex, detail: true);
            var kitNoDetMat = M7HouseKitMaterial(tex, detail: false);
            var plainSpecs = M6PlainMaterials();
            var plinthMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.58f, 0.52f, 0.44f),
                VertexColorUseAsAlbedo = true,
                Roughness = 0.85f,
                Metallic = 0.02f,
            };
            var houseWallStoneMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.74f, 0.68f, 0.59f),
                Roughness = 0.84f,
                Metallic = 0.02f,
            };

            void SetSurf(MeshInstance3D mi, int s, Material mat)
            {
                savedSurfOverrides.Add((mi, s, mi.GetSurfaceOverrideMaterial(s)));
                mi.SetSurfaceOverrideMaterial(s, mat);
            }

            int m7Meshes = 0;
            int applied = 0;
            int unmatched = 0;

            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null) continue;
                string nm = mi.Name.ToString();
                if (!nm.StartsWith("M7_", StringComparison.Ordinal)
                    || nm.StartsWith("M7_Quay", StringComparison.Ordinal)
                    || nm.StartsWith("M7_DistrictCourtyards", StringComparison.Ordinal)
                    || IsM7LandscapeOrCivicNode(nm))
                {
                    continue;
                }
                m7Meshes++;

                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? m = mi.Mesh.SurfaceGetMaterial(s);
                    string matName = m?.ResourceName ?? "";
                    if (matName == "M6_KitOpaque" || matName == "M6_RoofTile")
                    {
                        bool hasUv2 = mi.Mesh is ArrayMesh am && (am.SurfaceGetFormat(s) & Mesh.ArrayFormat.FormatTexUV2) != 0;
                        Material target = hasUv2 ? kitMat : kitNoDetMat;
                        if (tex[0] == null || tex[1] == null || tex[2] == null)
                        {
                            unmatched++;
                            continue;
                        }
                        SetSurf(mi, s, target);
                        applied++;
                    }
                    else if (plainSpecs.TryGetValue(matName, out var plainMat))
                    {
                        SetSurf(mi, s, plainMat);
                        applied++;
                    }
                    else if (matName.Contains("Plinth", StringComparison.OrdinalIgnoreCase)
                          || matName.Contains("Foundation", StringComparison.OrdinalIgnoreCase)
                          || matName == "M1_StoneTrim"
                          || matName == "M5_SanctuaryPlinthStone")
                    {
                        SetSurf(mi, s, plinthMat);
                        applied++;
                    }
                    else if (matName == "M1_CreamLimestone" || matName == "M1_WarmPlaster")
                    {
                        SetSurf(mi, s, houseWallStoneMat);
                        applied++;
                    }
                    else if (m is BaseMaterial3D bm && bm.AlbedoTexture != null)
                    {
                        applied++;
                    }
                    else if (m != null)
                    {
                        unmatched++;
                    }
                    else
                    {
                        unmatched++;
                    }
                }
            }

            if (m7Meshes == 0)
            {
                GD.Print($"{Tag}   NOTE  F-248 M7 house nodes not present yet in GLB (Wave 1 scaffold)");
            }
            else
            {
                Report($"F-248 M7 house kit materials applied ({m7Meshes} meshes, {applied} surfaces, {unmatched} unmatched)",
                    applied > 0 && unmatched == 0);
            }
        }

        private void ApplyM7PavingMaterials(
            Node3D m1Root,
            List<(MeshInstance3D Mi, Material? Prev)> savedMatOverrides,
            List<(MeshInstance3D Mi, int Surface, Material? Prev)> savedSurfOverrides)
        {
            Shader? pavingShader = ResourceLoader.Exists(M7PavingShaderRes) ? GD.Load<Shader>(M7PavingShaderRes) : null;
            Texture2D? cobbleTex = ResourceLoader.Exists(M7RoadCobbleTexRes) ? GD.Load<Texture2D>(M7RoadCobbleTexRes) : null;
            Texture2D? flagstoneTex = ResourceLoader.Exists(M7PlazaFlagstoneTexRes) ? GD.Load<Texture2D>(M7PlazaFlagstoneTexRes) : null;
            Texture2D? wallStoneTex = FindM5AshlarTexture(m1Root) ?? flagstoneTex ?? cobbleTex;

            var uniformNames = new HashSet<string>(StringComparer.Ordinal);
            if (pavingShader != null)
            {
                foreach (Variant u in pavingShader.GetShaderUniformList())
                {
                    if (u.VariantType == Variant.Type.Dictionary && u.AsGodotDictionary().TryGetValue("name", out Variant n))
                        uniformNames.Add(n.AsString());
                }
            }

            int missingShaderParams = 0;
            if (pavingShader != null)
            {
                foreach (string requiredUniform in new[] { "surface_mode", "use_albedo_tex", "albedo_tex" })
                {
                    if (!uniformNames.Contains(requiredUniform))
                    {
                        missingShaderParams++;
                        GD.Print($"{Tag}   WARN  F-248 M7 paving shader missing uniform: {requiredUniform}");
                    }
                }
            }

            Material CreatePavingMaterial(int surfaceMode, Texture2D? tex)
            {
                if (pavingShader != null)
                {
                    var sm = new ShaderMaterial { Shader = pavingShader };
                    if (uniformNames.Contains("surface_mode"))
                        sm.SetShaderParameter("surface_mode", surfaceMode);
                    if (uniformNames.Contains("use_albedo_tex"))
                        sm.SetShaderParameter("use_albedo_tex", tex != null);
                    if (tex != null && uniformNames.Contains("albedo_tex"))
                        sm.SetShaderParameter("albedo_tex", tex);
                    return sm;
                }

                // Fallback StandardMaterial3D when maro_cobble_paving.gdshader is unavailable.
                bool isFlagstoneFallback = surfaceMode != 0;
                var fallback = new StandardMaterial3D
                {
                    AlbedoColor = isFlagstoneFallback ? new Color(0.84f, 0.79f, 0.70f) : new Color(0.68f, 0.64f, 0.59f),
                    AlbedoTexture = tex,
                    Roughness = isFlagstoneFallback ? 0.76f : 0.84f,
                    Metallic = 0.02f,
                    Uv1Triplanar = tex != null,
                    Uv1WorldTriplanar = tex != null,
                    Uv1Scale = new Vector3(0.25f, 0.25f, 0.25f),
                };
                return fallback;
            }

            Material cobbleMat = CreatePavingMaterial(surfaceMode: 0, cobbleTex);
            Material flagstoneMat = CreatePavingMaterial(surfaceMode: 1, flagstoneTex ?? cobbleTex);
            Material stairMat = CreatePavingMaterial(surfaceMode: 2, flagstoneTex ?? cobbleTex);
            Material terraceMat = CreatePavingMaterial(surfaceMode: 3, flagstoneTex ?? cobbleTex);
            var stairLimestoneTrim = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.60f, 0.54f, 0.46f),
                AlbedoTexture = flagstoneTex ?? cobbleTex,
                Roughness = 0.78f,
                Metallic = 0.02f,
                Uv1Triplanar = (flagstoneTex ?? cobbleTex) != null,
                Uv1WorldTriplanar = (flagstoneTex ?? cobbleTex) != null,
                Uv1Scale = new Vector3(0.08f, 0.08f, 0.08f),
            };
            var routeStoneTrimMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.58f, 0.53f, 0.46f),
                AlbedoTexture = wallStoneTex,
                Roughness = 0.80f,
                Metallic = 0.02f,
                Uv1Triplanar = wallStoneTex != null,
                Uv1WorldTriplanar = wallStoneTex != null,
                Uv1Scale = new Vector3(0.08f, 0.08f, 0.08f),
            };
            Material quayLimestoneMat = CreateM7WeatheredStoneMaterial(wallStoneTex, new Color(0.80f, 0.72f, 0.61f), 0.0625f, 0.80f, doubleSided: true);
            Material quayStoneTrimMat = CreateM7WeatheredStoneMaterial(wallStoneTex, new Color(0.64f, 0.57f, 0.48f), 0.08f, 0.80f, doubleSided: true);
            var goldTrim = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.84f, 0.64f, 0.24f),
                Metallic = 0.82f,
                Roughness = 0.28f,
            };

            void SetSurf(MeshInstance3D mi, int s, Material mat)
            {
                savedSurfOverrides.Add((mi, s, mi.GetSurfaceOverrideMaterial(s)));
                mi.SetSurfaceOverrideMaterial(s, mat);
            }

            int applied = 0;
            int unmatched = 0;

            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null) continue;

                string nodeName = mi.Name.ToString();
                bool isStair01or02 = nodeName.StartsWith("M2_Stair01", StringComparison.Ordinal)
                                  || nodeName.StartsWith("M2_Stair02", StringComparison.Ordinal);
                bool isPlazaDisk = nodeName.StartsWith("M1_Zone1_CentralCircularPlaza", StringComparison.Ordinal);
                bool isBridge = nodeName == "M1_Zone9_ThreeArchBridge";
                bool isRouteOrJunction = nodeName.StartsWith("M2_Route", StringComparison.Ordinal)
                                      || nodeName.StartsWith("M3_Route00", StringComparison.Ordinal)
                                      || nodeName.StartsWith("M2_Junction", StringComparison.Ordinal);
                bool isTerrace = nodeName == "M1_Zone7_ShrineBastionTerrace";
                bool isQuayStair = nodeName.StartsWith("M7_QuayStairs", StringComparison.Ordinal);
                bool isQuayDeck = nodeName == "M7_QuayTerrace_W" || nodeName == "M7_QuayPromenade_Deck";
                bool isDistrictCourtyard = nodeName.StartsWith("M7_DistrictCourtyards", StringComparison.Ordinal);

                // Clear flat M5 MaterialOverride on M2_Stair01/02, CentralCircularPlaza, M7_Quay* & M7_DistrictCourtyards while preserving M2_Stair03 Sanctuary stone.
                if ((isStair01or02 || isPlazaDisk || isBridge || isRouteOrJunction || isTerrace || isQuayStair || isQuayDeck || isDistrictCourtyard) && mi.MaterialOverride != null)
                {
                    savedMatOverrides.Add((mi, mi.MaterialOverride));
                    mi.MaterialOverride = null;
                }

                int surfCount = mi.Mesh.GetSurfaceCount();
                for (int s = 0; s < surfCount; s++)
                {
                    Material? surfMat = mi.Mesh.SurfaceGetMaterial(s);
                    string matName = surfMat?.ResourceName ?? "";

                    if (isStair01or02 || isQuayStair)
                    {
                        bool isBalustrade = nodeName.Contains("Balustrade", StringComparison.OrdinalIgnoreCase);
                        if (matName == "M1_GoldAccent")
                            SetSurf(mi, s, goldTrim);
                        else if (matName == "M1_CreamLimestone" && isStair01or02 && !isBalustrade)
                            SetSurf(mi, s, stairMat);
                        else if (matName == "M1_CreamLimestone")
                            SetSurf(mi, s, isQuayStair ? quayLimestoneMat : stairLimestoneTrim);
                        else if (matName == "M1_StoneTrim")
                            SetSurf(mi, s, isQuayStair ? quayStoneTrimMat : stairLimestoneTrim);
                        else if (!string.IsNullOrEmpty(matName))
                            SetSurf(mi, s, stairMat);
                        else
                        {
                            unmatched++;
                            continue;
                        }
                        applied++;
                    }
                    else if (isQuayDeck)
                    {
                        if (matName == "M1_RoadCobble")
                            SetSurf(mi, s, cobbleMat);
                        else if (matName == "M1_PlazaFlagstone")
                            SetSurf(mi, s, flagstoneMat);
                        else if (matName == "M1_CreamLimestone")
                            SetSurf(mi, s, quayLimestoneMat);
                        else if (matName == "M1_StoneTrim")
                            SetSurf(mi, s, quayStoneTrimMat);
                        else
                        {
                            unmatched++;
                            continue;
                        }
                        applied++;
                    }
                    else if (isPlazaDisk)
                    {
                        // InnerRing (r=22m) carries GLB material M1_GoldAccent; override the entire 44m floor with flagstoneMat.
                        SetSurf(mi, s, flagstoneMat);
                        applied++;
                    }
                    else if (isTerrace)
                    {
                        if (!string.IsNullOrEmpty(matName))
                        {
                            SetSurf(mi, s, terraceMat);
                            applied++;
                        }
                        else
                        {
                            unmatched++;
                        }
                    }
                    else if (matName == "M1_RoadCobble")
                    {
                        SetSurf(mi, s, cobbleMat);
                        applied++;
                    }
                    else if (matName == "M1_PlazaFlagstone")
                    {
                        bool isCobbleJunction = nodeName == "M2_Junction_J01"
                                             || nodeName == "M2_Junction_J02"
                                             || nodeName == "M2_Junction_J03"
                                             || nodeName == "M2_Junction_J04";
                        SetSurf(mi, s, isCobbleJunction ? cobbleMat : flagstoneMat);
                        applied++;
                    }
                    else if ((isRouteOrJunction || isDistrictCourtyard) && matName == "M1_StoneTrim")
                    {
                        SetSurf(mi, s, routeStoneTrimMat);
                        applied++;
                    }
                    else if (isRouteOrJunction || isDistrictCourtyard)
                    {
                        unmatched++;
                    }
                }
            }

            bool shaderAndTexReady = pavingShader != null && cobbleTex != null && flagstoneTex != null && missingShaderParams == 0;
            GD.Print($"{Tag}   NOTE  F-248 M7 paving upgrade: shader={(pavingShader != null ? "maro_cobble_paving.gdshader" : "fallback StandardMaterial3D")}, "
                   + $"cobbleTex={(cobbleTex != null ? "loaded" : "none")}, flagstoneTex={(flagstoneTex != null ? "loaded" : "none")}, "
                   + $"surfaces={applied}, missingShaderParams={missingShaderParams}");
            Report($"F-248 M7 paving & ground materials applied ({applied} surfaces, {unmatched} unmatched, {missingShaderParams} missing shader params)",
                applied > 0 && unmatched == 0 && shaderAndTexReady);
        }

        private void ApplyM7TerrainAndWallMaterials(
            Node3D m1Root,
            List<(MeshInstance3D Mi, Material? Prev)> savedMatOverrides,
            List<(MeshInstance3D Mi, int Surface, Material? Prev)> savedSurfOverrides)
        {
            Texture2D? meadowTex = ResourceLoader.Exists(M7GroundMeadowTexRes) ? GD.Load<Texture2D>(M7GroundMeadowTexRes) : null;
            Texture2D? flagstoneTex = ResourceLoader.Exists(M7PlazaFlagstoneTexRes) ? GD.Load<Texture2D>(M7PlazaFlagstoneTexRes) : null;
            Shader? terrainShader = ResourceLoader.Exists(M7TerrainShaderRes) ? GD.Load<Shader>(M7TerrainShaderRes) : null;

            ShaderMaterial? terrainShaderMat = null;
            if (terrainShader != null)
            {
                var terrainUniforms = new HashSet<string>(StringComparer.Ordinal);
                foreach (Variant u in terrainShader.GetShaderUniformList())
                {
                    if (u.VariantType == Variant.Type.Dictionary && u.AsGodotDictionary().TryGetValue("name", out Variant n))
                        terrainUniforms.Add(n.AsString());
                }
                terrainShaderMat = new ShaderMaterial { Shader = terrainShader };
                if (meadowTex != null && terrainUniforms.Contains("meadow_tex"))
                    terrainShaderMat.SetShaderParameter("meadow_tex", meadowTex);
                if (flagstoneTex != null && terrainUniforms.Contains("rock_tex"))
                    terrainShaderMat.SetShaderParameter("rock_tex", flagstoneTex);
            }

            // Extract M5's neutral 1024x1024 ashlar masonry texture from the Sanctuary mesh when present.
            Texture2D? ashlarTex = FindM5AshlarTexture(m1Root);
            Texture2D? wallStoneTex = ashlarTex ?? flagstoneTex;

            var meadowMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.86f, 0.92f, 0.72f),
                AlbedoTexture = meadowTex,
                Roughness = 0.92f,
                Metallic = 0.0f,
                Uv1Triplanar = meadowTex != null,
                Uv1WorldTriplanar = meadowTex != null,
                Uv1Scale = new Vector3(0.06f, 0.06f, 0.06f),
            };
            var cliffMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.56f, 0.54f, 0.50f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.88f,
                Metallic = 0.02f,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.045f, 0.045f, 0.045f),
            };
            var mountainMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.44f, 0.48f, 0.52f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.90f,
                Metallic = 0.02f,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.025f, 0.025f, 0.025f),
            };
            Material ashlarWallMat = CreateM7WeatheredStoneMaterial(wallStoneTex, new Color(0.80f, 0.73f, 0.62f), 0.0625f, 0.82f);
            Material stoneTrimMat = CreateM7WeatheredStoneMaterial(wallStoneTex, new Color(0.64f, 0.57f, 0.48f), 0.08f, 0.80f);
            Material civicPlasterMat = CreateM7WeatheredStoneMaterial(wallStoneTex, new Color(0.82f, 0.75f, 0.64f), 0.08f, 0.84f);
            var royalBlueRoofMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.14f, 0.25f, 0.44f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.62f,
                Metallic = 0.06f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.14f, 0.14f, 0.14f),
            };
            var slateRoofMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.24f, 0.36f, 0.54f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.55f,
                Metallic = 0.08f,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.14f, 0.14f, 0.14f),
            };
            var terracottaRoofMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.76f, 0.42f, 0.28f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.62f,
                Metallic = 0.04f,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.14f, 0.14f, 0.14f),
            };
            var windmillVaneMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.64f, 0.50f, 0.34f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.78f,
                Metallic = 0.02f,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.12f, 0.12f, 0.12f),
            };
            var civicTimberMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.26f, 0.17f, 0.11f),
                Roughness = 0.78f,
                Metallic = 0.02f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            };
            var wetCliffRockMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.46f, 0.49f, 0.46f),
                AlbedoTexture = flagstoneTex,
                Roughness = 0.56f,
                Metallic = 0.02f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                Uv1Triplanar = flagstoneTex != null,
                Uv1WorldTriplanar = flagstoneTex != null,
                Uv1Scale = new Vector3(0.05f, 0.05f, 0.05f),
            };
            var waterfallFoamMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.80f, 0.88f, 0.92f, 0.82f),
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                Roughness = 0.45f,
                Metallic = 0.0f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            };
            var civicDoorMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.32f, 0.20f, 0.12f),
                Roughness = 0.70f,
                Metallic = 0.02f,
            };
            var goldTrim = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.84f, 0.64f, 0.24f),
                Metallic = 0.82f,
                Roughness = 0.28f,
            };
            var weatheredKeystoneMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.82f, 0.75f, 0.63f),
                AlbedoTexture = wallStoneTex,
                Roughness = 0.80f,
                Metallic = 0.02f,
                Uv1Triplanar = wallStoneTex != null,
                Uv1WorldTriplanar = wallStoneTex != null,
                Uv1Scale = new Vector3(0.08f, 0.08f, 0.08f),
            };
            // Harmonized weathered sandstone center runner matching M2_Stair03 limestone instead of a flat contrasting strip.
            Material stairRunnerWarmMat = CreateM7WeatheredStoneMaterial(wallStoneTex, new Color(0.76f, 0.70f, 0.60f), 0.08f, 0.80f);

            void SetSurf(MeshInstance3D mi, int s, Material mat)
            {
                savedSurfOverrides.Add((mi, s, mi.GetSurfaceOverrideMaterial(s)));
                mi.SetSurfaceOverrideMaterial(s, mat);
            }

            int terrainSurfs = 0;
            int wallSurfs = 0;
            int civicSurfs = 0;
            int civicNodesFound = 0;
            int unmatched = 0;

            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null) continue;

                string nm = mi.Name.ToString();
                if (nm == "M5_SanctuaryGrandStairs_Balustrades")
                {
                    for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                    {
                        if ((mi.Mesh.SurfaceGetMaterial(s)?.ResourceName ?? "") == "M5_SanctuaryRoofBlue")
                            SetSurf(mi, s, stairRunnerWarmMat);
                    }
                    continue;
                }
                bool isM7LandscapeOrCivic = IsM7LandscapeOrCivicNode(nm);
                if (nm.StartsWith("M5_", StringComparison.Ordinal)
                    || nm.StartsWith("M6_", StringComparison.Ordinal)
                    || (nm.StartsWith("M7_", StringComparison.Ordinal) && !isM7LandscapeOrCivic)
                    || nm.StartsWith("M1_Sanctuary_", StringComparison.Ordinal)
                    || nm == "M2_Stair03_GrandSanctuary_3Flight")
                {
                    continue;
                }

                bool isValleyTerrain = nm == "M1_ValleyTerrain" || nm == "M7_AlpineHorizonRange";
                bool isTerrain = isValleyTerrain
                              || (nm.StartsWith("M4_Waterfall_", StringComparison.Ordinal) && nm.EndsWith("_CliffRocks", StringComparison.Ordinal))
                              || nm == "M7_MountainCrags"
                              || nm.StartsWith("M7_WaterfallLedges_", StringComparison.Ordinal);

                bool isWallOrBridge = nm.StartsWith("CW", StringComparison.Ordinal)
                                   || nm.StartsWith("QW", StringComparison.Ordinal)
                                   || nm.StartsWith("RW01", StringComparison.Ordinal)
                                   || nm.StartsWith("RW02", StringComparison.Ordinal)
                                   || nm.StartsWith("RW03", StringComparison.Ordinal)
                                   || nm.StartsWith("RW04", StringComparison.Ordinal)
                                   || nm.StartsWith("RW05", StringComparison.Ordinal)
                                   || nm.StartsWith("RW06", StringComparison.Ordinal)
                                   || nm.StartsWith("RW07", StringComparison.Ordinal)
                                   || nm.StartsWith("RW08", StringComparison.Ordinal)
                                   || nm.StartsWith("RW09", StringComparison.Ordinal)
                                   || nm.StartsWith("RW10", StringComparison.Ordinal)
                                   || nm == "M1_Zone9_ThreeArchBridge"
                                   || nm == "M3_SouthGate_ArchPortal"
                                   || nm == "M3_NorthGate_ArchPortal"
                                   || nm.StartsWith("M3_Bastion_", StringComparison.Ordinal)
                                   || nm.StartsWith("M3_BastionRoof_", StringComparison.Ordinal)
                                   || nm.StartsWith("M1_HighAqueduct_", StringComparison.Ordinal)
                                   || nm.StartsWith("M1_AqueductPier_", StringComparison.Ordinal)
                                   || nm == "M7_ValleyAqueduct"
                                   || nm == "M7_SanctuaryGardenTerraces"
                                   || nm == "M7_BlvdStairGardenTerraces"
                                   || nm.StartsWith("M7_SanctuaryStairSpandrel_", StringComparison.Ordinal)
                                   || nm.StartsWith("M7_Route06_Embankment", StringComparison.Ordinal);

                bool isCivicLandmark = nm == "M1_Zone5_AdventurersGuild_Hall_24m"
                                    || nm == "M1_Zone5_GuildSpire"
                                    || nm == "M1_Zone6_InnTavern_Main_14m"
                                    || nm == "M1_Zone7_ShrineRotunda_15m"
                                    || nm == "M1_Zone7_ShrineDome"
                                    || nm.StartsWith("M1_Windmill_", StringComparison.Ordinal)
                                    || nm.StartsWith("M1_DistantKeep_", StringComparison.Ordinal)
                                    || nm.StartsWith("M7_DistantKeep_", StringComparison.Ordinal)
                                    || nm.StartsWith("M7_HillWindmill_", StringComparison.Ordinal);

                if (isCivicLandmark)
                    civicNodesFound++;

                if (!isTerrain && !isWallOrBridge && !isCivicLandmark)
                    continue;

                if (mi.MaterialOverride != null)
                {
                    savedMatOverrides.Add((mi, mi.MaterialOverride));
                    mi.MaterialOverride = null;
                }

                int surfCount = mi.Mesh.GetSurfaceCount();
                for (int s = 0; s < surfCount; s++)
                {
                    Material? surfMat = mi.Mesh.SurfaceGetMaterial(s);
                    string matName = surfMat?.ResourceName ?? "";
                    if (matName.StartsWith("M5_", StringComparison.Ordinal) && matName != "M5_SanctuaryRoofTile_Blue")
                        continue;

                    if (isTerrain)
                    {
                        if (isValleyTerrain && terrainShaderMat != null)
                        {
                            SetSurf(mi, s, terrainShaderMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M1_OuterValleyMeadow" || matName.StartsWith("M1_Terrace_Tier", StringComparison.Ordinal))
                        {
                            SetSurf(mi, s, meadowMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M1_CliffLimestone")
                        {
                            SetSurf(mi, s, cliffMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M1_MountainRock")
                        {
                            SetSurf(mi, s, mountainMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M1_StoneTrim")
                        {
                            SetSurf(mi, s, stoneTrimMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M1_CreamLimestone")
                        {
                            SetSurf(mi, s, ashlarWallMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M4_WetCliffRock")
                        {
                            SetSurf(mi, s, wetCliffRockMat);
                            terrainSurfs++;
                        }
                        else if (matName == "M1_WaterfallFoam")
                        {
                            SetSurf(mi, s, waterfallFoamMat);
                            terrainSurfs++;
                        }
                        else if (isM7LandscapeOrCivic)
                        {
                            unmatched++;
                        }
                    }
                    else if (isWallOrBridge)
                    {
                        if (matName == "M1_RoadCobble" || matName == "M1_PlazaFlagstone")
                            continue;
                        if (matName == "M1_CreamLimestone")
                        {
                            SetSurf(mi, s, ashlarWallMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_StoneTrim")
                        {
                            SetSurf(mi, s, stoneTrimMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_RoyalBlueRoof")
                        {
                            SetSurf(mi, s, royalBlueRoofMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_SlateBlueRoof" || matName == "M5_SanctuaryRoofTile_Blue")
                        {
                            bool isSouthGateRoof = nm == "M3_BastionRoof_B01" || nm == "M3_BastionRoof_B02";
                            SetSurf(mi, s, isSouthGateRoof ? royalBlueRoofMat : slateRoofMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_TerracottaRoof")
                        {
                            SetSurf(mi, s, terracottaRoofMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_CliffLimestone")
                        {
                            SetSurf(mi, s, cliffMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_MountainRock")
                        {
                            SetSurf(mi, s, mountainMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_OuterValleyMeadow")
                        {
                            SetSurf(mi, s, meadowMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_GoldAccent")
                        {
                            bool isBridgeOrGate = nm == "M1_Zone9_ThreeArchBridge" || nm == "M3_SouthGate_ArchPortal";
                            SetSurf(mi, s, isBridgeOrGate ? weatheredKeystoneMat : goldTrim);
                            wallSurfs++;
                        }
                        else if (isM7LandscapeOrCivic)
                        {
                            unmatched++;
                        }
                    }
                    else if (isCivicLandmark)
                    {
                        if (matName == "M1_CreamLimestone" || matName == "M1_WarmPlaster")
                        {
                            SetSurf(mi, s, nm.Contains("Vane", StringComparison.Ordinal) ? windmillVaneMat : civicPlasterMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_StoneTrim")
                        {
                            SetSurf(mi, s, stoneTrimMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_RoyalBlueRoof")
                        {
                            SetSurf(mi, s, royalBlueRoofMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_SlateBlueRoof" || matName == "M5_SanctuaryRoofTile_Blue")
                        {
                            SetSurf(mi, s, slateRoofMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_TerracottaRoof")
                        {
                            SetSurf(mi, s, terracottaRoofMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_TimberFrame")
                        {
                            SetSurf(mi, s, civicTimberMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_ArchedDoor")
                        {
                            SetSurf(mi, s, civicDoorMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_OuterValleyMeadow")
                        {
                            SetSurf(mi, s, meadowMat);
                            wallSurfs++;
                        }
                        else if (matName == "M1_GoldAccent")
                        {
                            SetSurf(mi, s, goldTrim);
                            civicSurfs++;
                        }
                        else if (matName == "M1_CliffLimestone")
                        {
                            SetSurf(mi, s, cliffMat);
                            civicSurfs++;
                        }
                        else if (matName == "M1_MountainRock")
                        {
                            SetSurf(mi, s, mountainMat);
                            civicSurfs++;
                        }
                        else if (isM7LandscapeOrCivic)
                        {
                            unmatched++;
                        }
                    }
                }
            }

            Report($"F-248 M7 terrain, wall & civic landmark materials applied ({terrainSurfs} terrain, {wallSurfs} wall/bridge/gate, {civicSurfs} civic surfaces, {unmatched} unmatched; shader={(terrainShaderMat != null ? "triplanar" : "fallback")}, ashlar={(ashlarTex != null ? "M5" : "flagstone")})",
                meadowTex != null && flagstoneTex != null && terrainSurfs > 0 && wallSurfs > 0 && unmatched == 0 && (civicNodesFound == 0 || civicSurfs > 0));
        }

        private static void ApplyM7AntiqueGoldOverrides(
            Node3D m1Root,
            List<(MeshInstance3D Mi, int Surface, Material? Prev)> savedSurfOverrides)
        {
            var heroGoldMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.69f, 0.54f, 0.27f),
                Metallic = 0.62f,
                Roughness = 0.42f,
            };
            var subtleBrassMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.56f, 0.45f, 0.27f),
                Metallic = 0.46f,
                Roughness = 0.52f,
            };
            var lanternWarmAmberMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.88f, 0.54f, 0.16f),
                EmissionEnabled = true,
                Emission = new Color(0.88f, 0.50f, 0.14f),
                EmissionEnergyMultiplier = 0.55f,
                Roughness = 0.22f,
            };

            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null || !mi.Visible) continue;
                string nm = mi.Name.ToString();
                if (nm.StartsWith("M6_", StringComparison.Ordinal)) continue;

                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    string matName = mi.Mesh.SurfaceGetMaterial(s)?.ResourceName ?? "";
                    if (matName == "M5_LanternWarmGlow")
                    {
                        savedSurfOverrides.Add((mi, s, mi.GetSurfaceOverrideMaterial(s)));
                        mi.SetSurfaceOverrideMaterial(s, lanternWarmAmberMat);
                        continue;
                    }
                    bool isHeroGold = matName == "M5_BellBronzeGold" || matName == "M5_GoldOrnament";
                    bool isSecondaryTrim = matName == "M5_SanctuaryTrimGold"
                                        || (matName == "M1_GoldAccent"
                                            && !nm.StartsWith("M1_Zone1_CentralCircularPlaza", StringComparison.Ordinal)
                                            && nm != "M1_Zone9_ThreeArchBridge"
                                            && nm != "M3_SouthGate_ArchPortal");
                    if (!isHeroGold && !isSecondaryTrim) continue;

                    savedSurfOverrides.Add((mi, s, mi.GetSurfaceOverrideMaterial(s)));
                    mi.SetSurfaceOverrideMaterial(s, isHeroGold ? heroGoldMat : subtleBrassMat);
                }
            }
        }

        private static void ApplyM7RiverWaterOverride(
            Node3D m1Root,
            List<(MeshInstance3D Mi, Material? Prev)> savedMatOverrides)
        {
            if (m1Root.FindChild("M4_RiverSurface_Main", true, false) is not MeshInstance3D riverMi)
                return;

            ShaderMaterial? baseMat = riverMi.MaterialOverride as ShaderMaterial
                                   ?? riverMi.Mesh?.SurfaceGetMaterial(0) as ShaderMaterial;
            ShaderMaterial? m7RiverMat = baseMat != null
                ? (ShaderMaterial)baseMat.Duplicate()
                : (ResourceLoader.Exists("res://assets/shaders/maro_river_water.gdshader")
                    ? new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/maro_river_water.gdshader") }
                    : null);
            if (m7RiverMat == null)
                return;

            m7RiverMat.SetShaderParameter("shallow_color", new Color(0.18f, 0.60f, 0.69f, 1.0f));
            m7RiverMat.SetShaderParameter("deep_color", new Color(0.07f, 0.34f, 0.52f, 1.0f));

            savedMatOverrides.Add((riverMi, riverMi.MaterialOverride));
            riverMi.MaterialOverride = m7RiverMat;
        }

        private static void ApplyM7WaterfallCascadeOverride(
            Node3D m1Root,
            List<(MeshInstance3D Mi, Material? Prev)> savedMatOverrides)
        {
            const string waterfallShaderRes = "res://assets/shaders/maro_waterfall_ribbon.gdshader";
            ShaderMaterial? primaryMat = (m1Root.FindChild("M4_Waterfall_East_Primary", true, false) as MeshInstance3D)?.MaterialOverride as ShaderMaterial;
            Shader? fallShader = primaryMat?.Shader
                ?? (ResourceLoader.Exists(waterfallShaderRes) ? GD.Load<Shader>(waterfallShaderRes) : null);

            Material? cascadeMat = null;
            if (primaryMat != null)
            {
                cascadeMat = (ShaderMaterial)primaryMat.Duplicate();
            }
            else if (fallShader != null)
            {
                var sm = new ShaderMaterial { Shader = fallShader };
                sm.SetShaderParameter("water_tint", new Color(0.14f, 0.62f, 0.78f, 1.0f));
                sm.SetShaderParameter("whitewater_tint", new Color(0.90f, 0.97f, 1.0f, 1.0f));
                sm.SetShaderParameter("fall_speed", 0.95f);
                cascadeMat = sm;
            }
            else
            {
                cascadeMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.80f, 0.88f, 0.92f, 0.82f),
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    Roughness = 0.45f,
                    Metallic = 0.0f,
                    CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                };
            }

            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi) continue;
                string nm = mi.Name.ToString();
                if (!nm.StartsWith("M4_Waterfall_", StringComparison.Ordinal) || !nm.EndsWith("_Cascade", StringComparison.Ordinal))
                    continue;

                savedMatOverrides.Add((mi, mi.MaterialOverride));
                mi.MaterialOverride = cascadeMat;
            }
        }

        private static void ApplyM7FountainRibbonOverride(
            Node3D m1Root,
            List<(MeshInstance3D Mi, Material? Prev)> savedMatOverrides)
        {
            if (m1Root.FindChild("M4_Fountain_SpilloverRibbons", true, false) is not MeshInstance3D ribbonMi)
                return;

            const string waterfallShaderRes = "res://assets/shaders/maro_waterfall_ribbon.gdshader";
            ShaderMaterial? baseMat = ribbonMi.MaterialOverride as ShaderMaterial
                ?? (m1Root.FindChild("M4_Waterfall_East_Primary", true, false) as MeshInstance3D)?.MaterialOverride as ShaderMaterial;
            Shader? fallShader = baseMat?.Shader
                ?? (ResourceLoader.Exists(waterfallShaderRes) ? GD.Load<Shader>(waterfallShaderRes) : null);

            Material ribbonMat;
            if (baseMat != null)
            {
                var sm = (ShaderMaterial)baseMat.Duplicate();
                sm.SetShaderParameter("edge_softness", 0.30f);
                sm.SetShaderParameter("opacity", 0.70f);
                ribbonMat = sm;
            }
            else if (fallShader != null)
            {
                var sm = new ShaderMaterial { Shader = fallShader };
                sm.SetShaderParameter("water_tint", new Color(0.14f, 0.62f, 0.78f, 1.0f));
                sm.SetShaderParameter("whitewater_tint", new Color(0.90f, 0.97f, 1.0f, 1.0f));
                sm.SetShaderParameter("fall_speed", 0.95f);
                sm.SetShaderParameter("edge_softness", 0.30f);
                sm.SetShaderParameter("opacity", 0.70f);
                ribbonMat = sm;
            }
            else
            {
                ribbonMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.84f, 0.92f, 0.96f, 0.70f),
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    Roughness = 0.45f,
                    Metallic = 0.0f,
                    CullMode = BaseMaterial3D.CullModeEnum.Disabled,
                };
            }

            savedMatOverrides.Add((ribbonMi, ribbonMi.MaterialOverride));
            ribbonMi.MaterialOverride = ribbonMat;
        }

        private static bool IsM7ExistingGirlNode(Node3D n3)
        {
            string nm = n3.Name.ToString();
            if (nm.StartsWith("M1_", StringComparison.Ordinal)
                || nm.StartsWith("M2_", StringComparison.Ordinal)
                || nm.StartsWith("M3_", StringComparison.Ordinal)
                || nm.StartsWith("M4_", StringComparison.Ordinal)
                || nm.StartsWith("M5_", StringComparison.Ordinal)
                || nm.StartsWith("M6_", StringComparison.Ordinal)
                || nm.StartsWith("M7_", StringComparison.Ordinal)
                || nm.StartsWith("CW", StringComparison.Ordinal)
                || nm.StartsWith("QW", StringComparison.Ordinal)
                || nm.StartsWith("RW", StringComparison.Ordinal))
            {
                return false;
            }
            return n3.Position.DistanceSquaredTo(new Vector3(1.8f, 4.25f, 148.0f)) < 1.0f
                || n3.Position.DistanceSquaredTo(new Vector3(-2.4f, 32.15f, -74.0f)) < 1.0f
                || nm.Contains("Girl", StringComparison.OrdinalIgnoreCase)
                || n3.FindChild("AnimationPlayer", true, false) != null;
        }

        private static void HideCharactersForV5(
            Node3D m1Root,
            Node3D? npcRoot,
            List<(Node3D Node, bool PrevVisible)> hiddenForV5)
        {
            if (npcRoot != null && GodotObject.IsInstanceValid(npcRoot) && npcRoot.Visible)
            {
                hiddenForV5.Add((npcRoot, npcRoot.Visible));
                npcRoot.Visible = false;
            }
            foreach (Node child in m1Root.GetChildren())
            {
                if (child is Node3D n3 && n3 != npcRoot && IsM7ExistingGirlNode(n3) && n3.Visible)
                {
                    hiddenForV5.Add((n3, n3.Visible));
                    n3.Visible = false;
                }
            }
        }

        private static void RestoreCharactersAfterV5(List<(Node3D Node, bool PrevVisible)> hiddenForV5)
        {
            for (int i = hiddenForV5.Count - 1; i >= 0; i--)
            {
                var (node, prevVisible) = hiddenForV5[i];
                if (GodotObject.IsInstanceValid(node))
                    node.Visible = prevVisible;
            }
            hiddenForV5.Clear();
        }

        private Node3D? PopulateM7PedestrianNpcs(Node3D m1Root)
        {
            AssetRegistry? reg = AssetRegistry.Instance;
            if (reg == null)
                return null;
            PackedScene girlScene = reg.Resolve(PipelineCharVerify.MaroGirlKey, out ResolveTier tier);
            if (tier != ResolveTier.Bespoke)
                return null;

            if (m1Root.GetNodeOrNull<Node3D>("M7_PedestrianNpcsRoot") is { } existing)
            {
                m1Root.RemoveChild(existing);
                existing.QueueFree();
            }

            var npcRoot = new Node3D { Name = "M7_PedestrianNpcsRoot" };
            m1Root.AddChild(npcRoot);

            IReadOnlyDictionary<string, string> animOverrides = reg.ResolveAnimOverrides(PipelineCharVerify.MaroGirlKey);
            IReadOnlyDictionary<string, IReadOnlyList<string>> animVariants = reg.ResolveAnimVariants(PipelineCharVerify.MaroGirlKey);
            PhysicsDirectSpaceState3D? space = m1Root.GetWorld3D()?.DirectSpaceState;

            var specs = new (Vector3 Pos, float RotYDeg, string State, double NormTime, Color Hair)[]
            {
                // V1: Foreground SW riverside market promenade (Z = 249..256)
                (new Vector3(-52.5f, 0.20f, 255.2f),  48.0f, "idle", 0.30, CharacterCustomization.MaroChestnut),
                (new Vector3(-48.8f, 0.25f, 253.8f),  72.0f, "walk", 0.45, CharacterCustomization.SolarBlonde),
                (new Vector3(-43.6f, 0.35f, 252.6f), -110.0f, "idle", 0.60, CharacterCustomization.CrimsonRose),
                (new Vector3(-37.8f, 0.65f, 253.4f),  35.0f, "walk", 0.20, CharacterCustomization.SilmeAzure),
                // V1: M7_QuayTerrace_W / QW03 north riverside market promenade cluster
                (new Vector3(-39.8f, 3.36f, 197.2f),  25.0f, "idle", 0.35, CharacterCustomization.MaroChestnut),
                (new Vector3(-38.5f, 3.34f, 197.7f), -140.0f, "walk", 0.25, CharacterCustomization.SolarBlonde),
                (new Vector3(-50.5f, 3.55f, 191.5f),  15.0f, "idle", 0.20, CharacterCustomization.CrimsonRose),
                (new Vector3(-48.6f, 3.52f, 192.2f), -135.0f, "walk", 0.55, CharacterCustomization.SilmeAzure),
                (new Vector3(-40.6f, 3.45f, 192.4f),  165.0f, "idle", 0.40, CharacterCustomization.ShadowViolet),
                (new Vector3(-35.2f, 3.40f, 191.8f),  -70.0f, "walk", 0.30, CharacterCustomization.LindeSilver),
                // V2: Hero foreground character & lively market shoppers (zero edge crops — all Z <= 79.5m!)
                (new Vector3(-0.4f, 8.95f, 78.6f),  172.0f, "walk", 0.38, CharacterCustomization.MaroChestnut),
                (new Vector3(-2.3f, 8.98f, 77.2f), -110.0f, "idle", 0.45, CharacterCustomization.LindeSilver),
                (new Vector3( 2.4f, 9.02f, 75.5f),  148.0f, "walk", 0.55, CharacterCustomization.CrimsonRose),
                (new Vector3(-3.0f, 9.20f, 65.4f),   85.0f, "idle", 0.25, CharacterCustomization.SolarBlonde),
                (new Vector3( 2.8f, 9.15f, 70.2f), -105.0f, "walk", 0.65, CharacterCustomization.MaroChestnut),
                (new Vector3(-2.8f, 9.18f, 73.6f),   65.0f, "walk", 0.35, CharacterCustomization.SilmeAzure),
                (new Vector3( 2.2f, 9.08f, 72.4f), -150.0f, "idle", 0.50, CharacterCustomization.ShadowViolet),
                (new Vector3(-1.1f, 9.12f, 71.8f),  165.0f, "walk", 0.15, CharacterCustomization.SolarBlonde),
                (new Vector3( 0.8f, 9.20f, 67.2f),  -20.0f, "walk", 0.60, CharacterCustomization.LindeSilver),
                (new Vector3(-2.1f, 9.28f, 58.5f),  115.0f, "idle", 0.30, CharacterCustomization.CrimsonRose),
                (new Vector3( 1.9f, 9.30f, 56.2f), -135.0f, "walk", 0.75, CharacterCustomization.SilmeAzure),
                (new Vector3( 1.0f, 9.10f, 76.4f),  162.0f, "walk", 0.28, CharacterCustomization.SolarBlonde),
                (new Vector3(-1.8f, 9.24f, 62.0f),  175.0f, "walk", 0.52, CharacterCustomization.ShadowViolet),
                // V3: Foreground plaza pavement & astrolabe gathering (all safely centered away from left/right edges)
                (new Vector3( 5.6f, 15.20f,  8.8f), -75.0f, "idle", 0.30, CharacterCustomization.SilmeAzure),
                (new Vector3( 6.8f, 15.20f,  9.6f), 160.0f, "walk", 0.40, CharacterCustomization.MaroChestnut),
                (new Vector3( 3.2f, 15.20f,  9.2f), -145.0f, "walk", 0.22, CharacterCustomization.SolarBlonde),
                (new Vector3( 2.0f, 15.20f,  7.4f),   45.0f, "idle", 0.55, CharacterCustomization.CrimsonRose),
                (new Vector3( 9.2f, 15.20f,  4.5f), -110.0f, "walk", 0.65, CharacterCustomization.LindeSilver),
                (new Vector3(10.2f, 15.20f, 11.4f), -130.0f, "idle", 0.35, CharacterCustomization.CrimsonRose),
                (new Vector3( 8.9f, 15.20f, 12.2f),   55.0f, "walk", 0.48, CharacterCustomization.SolarBlonde),
                (new Vector3( 5.2f, 15.20f, 11.8f), -165.0f, "walk", 0.20, CharacterCustomization.ShadowViolet),
                // V4: Hero foreground adventurer & stair visitors (all Z <= -33.8m so zero waist/bottom-edge crops!)
                (new Vector3(-2.1f, 15.20f, -34.2f),  168.0f, "idle", 0.42, CharacterCustomization.MaroChestnut),
                (new Vector3(-0.5f, 15.20f, -35.0f), -155.0f, "walk", 0.24, CharacterCustomization.SolarBlonde),
                (new Vector3( 1.9f, 15.20f, -35.4f),  175.0f, "walk", 0.60, CharacterCustomization.CrimsonRose),
                (new Vector3(-3.6f, 15.20f, -36.2f),  140.0f, "idle", 0.50, CharacterCustomization.SilmeAzure),
                (new Vector3( 3.8f, 15.20f, -36.5f), -140.0f, "idle", 0.30, CharacterCustomization.LindeSilver),
                (new Vector3(-2.4f, 15.20f, -37.6f),  155.0f, "walk", 0.50, CharacterCustomization.SolarBlonde),
                (new Vector3(-1.2f, 15.20f, -37.2f), -145.0f, "walk", 0.20, CharacterCustomization.ShadowViolet),
                (new Vector3( 2.8f, 20.65f, -49.5f),  165.0f, "walk", 0.35, CharacterCustomization.LindeSilver),
                (new Vector3(-3.1f, 20.65f, -49.0f),  145.0f, "idle", 0.55, CharacterCustomization.CrimsonRose),
                (new Vector3(-3.4f, 26.35f, -63.5f), -135.0f, "idle", 0.45, CharacterCustomization.CrimsonRose),
                (new Vector3(-2.4f, 26.35f, -64.2f),  150.0f, "idle", 0.25, CharacterCustomization.SilmeAzure),
                (new Vector3( 3.2f, 26.35f, -63.8f), -150.0f, "walk", 0.62, CharacterCustomization.SolarBlonde),
                (new Vector3( 2.1f, 32.15f, -75.5f),  172.0f, "idle", 0.30, CharacterCustomization.LindeSilver),
            };

            foreach (var sp in specs)
            {
                var inst = (Node3D)girlScene.Instantiate();
                npcRoot.AddChild(inst);
                EntityView.ApplyAnimeToonShading(inst, EntityKind.Player);
                CharacterCustomization.SetHairColor(inst, sp.Hair);

                Vector3 pos = sp.Pos;
                if (space != null)
                {
                    var q = PhysicsRayQueryParameters3D.Create(
                        new Vector3(pos.X, pos.Y + 2.0f, pos.Z),
                        new Vector3(pos.X, pos.Y - 2.5f, pos.Z));
                    var hit = space.IntersectRay(q);
                    if (hit.Count > 0 && hit.TryGetValue("position", out Variant hitPosVar))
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

            return npcRoot;
        }

        private static bool IsM7FoliageAsset(string assetKey) =>
            assetKey.StartsWith("broadleaf_", StringComparison.Ordinal)
            || assetKey.StartsWith("cypress_", StringComparison.Ordinal)
            || assetKey.StartsWith("apricot_", StringComparison.Ordinal)
            || assetKey.StartsWith("blossom_", StringComparison.Ordinal)
            || assetKey == "bush_a"
            || assetKey == "flower_bush_lavender"
            || assetKey == "hedge_row_a";

        private static readonly Color[] M7GreenFoliageColors =
        {
            new(1.04f, 1.02f, 0.88f), // warm sunlit spring olive
            new(0.95f, 1.00f, 0.90f), // soft meadow green
            new(0.98f, 1.03f, 0.92f), // sunlit storybook foliage
            new(0.90f, 0.96f, 0.96f), // soft alpine pine
        };

        private static readonly Color[] M7BlossomFoliageColors =
        {
            new(0.98f, 0.93f, 0.90f), // soft watercolor apricot-blush
            new(0.99f, 0.95f, 0.91f), // warm cream-petal
            new(0.94f, 0.90f, 0.90f), // muted dusty rose
        };

        private M7LayoutStats PopulateM7FoliageAndWaterfront(Node3D m1Root)
        {
            var stats = new M7LayoutStats();
            if (!FileAccess.FileExists(M7LayoutResPath))
            {
                GD.Print($"{Tag}   NOTE  F-248 M7 foliage/waterfront layout JSON not present yet ({M7LayoutResPath}); skipping MultiMesh spawn");
                return stats;
            }

            stats.LayoutPresent = true;
            using FileAccess? fa = FileAccess.Open(M7LayoutResPath, FileAccess.ModeFlags.Read);
            if (fa == null)
            {
                Report($"F-248 M7 layout JSON readable ({M7LayoutResPath})", false);
                return stats;
            }

            string jsonText = fa.GetAsText();
            using JsonDocument doc = JsonDocument.Parse(jsonText);
            JsonElement root = doc.RootElement;

            var assetPaths = new Dictionary<string, (string? ResPath, string? ManifestKey)>(StringComparer.Ordinal);
            if (root.TryGetProperty("assets", out JsonElement assetsEl) && assetsEl.ValueKind == JsonValueKind.Object)
            {
                foreach (JsonProperty prop in assetsEl.EnumerateObject())
                {
                    if (prop.Value.ValueKind != JsonValueKind.Object) continue;
                    string? rp = prop.Value.TryGetProperty("res_path", out JsonElement rpEl) && rpEl.ValueKind == JsonValueKind.String
                        ? rpEl.GetString()
                        : null;
                    string? mk = prop.Value.TryGetProperty("manifest_key", out JsonElement mkEl) && mkEl.ValueKind == JsonValueKind.String
                        ? mkEl.GetString()
                        : null;
                    if (!string.IsNullOrEmpty(rp) || !string.IsNullOrEmpty(mk))
                        assetPaths[prop.Name] = (rp, mk);
                }
            }

            var groupedTransforms = new Dictionary<string, List<Transform3D>>(StringComparer.Ordinal);
            if (root.TryGetProperty("instances", out JsonElement instEl) && instEl.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in instEl.EnumerateArray())
                {
                    if (!item.TryGetProperty("asset", out JsonElement akEl) || akEl.ValueKind != JsonValueKind.String)
                        continue;
                    string? assetKey = akEl.GetString();
                    if (string.IsNullOrEmpty(assetKey) || !assetPaths.ContainsKey(assetKey))
                    {
                        stats.MissingAssets++;
                        continue;
                    }

                    if (!item.TryGetProperty("pos", out JsonElement posEl) || posEl.ValueKind != JsonValueKind.Array || posEl.GetArrayLength() < 3)
                        continue;

                    float px = posEl[0].GetSingle();
                    float py = posEl[1].GetSingle();
                    float pz = posEl[2].GetSingle();

                    float rotYDeg = 0.0f;
                    if (item.TryGetProperty("rot_y_deg", out JsonElement rotEl) && rotEl.ValueKind == JsonValueKind.Number)
                        rotYDeg = rotEl.GetSingle();
                    else if (item.TryGetProperty("rot_y", out JsonElement rotRadEl) && rotRadEl.ValueKind == JsonValueKind.Number)
                        rotYDeg = Mathf.RadToDeg(rotRadEl.GetSingle());

                    Vector3 scaleVec = Vector3.One;
                    if (item.TryGetProperty("scale", out JsonElement scEl))
                    {
                        if (scEl.ValueKind == JsonValueKind.Number)
                        {
                            float s = scEl.GetSingle();
                            scaleVec = new Vector3(s, s, s);
                        }
                        else if (scEl.ValueKind == JsonValueKind.Array && scEl.GetArrayLength() >= 3)
                        {
                            scaleVec = new Vector3(scEl[0].GetSingle(), scEl[1].GetSingle(), scEl[2].GetSingle());
                        }
                    }

                    Basis basis = Basis.FromEuler(new Vector3(0.0f, Mathf.DegToRad(rotYDeg), 0.0f)).ScaledLocal(scaleVec);
                    var xf = new Transform3D(basis, new Vector3(px, py, pz));

                    if (!groupedTransforms.TryGetValue(assetKey, out var list))
                    {
                        list = new List<Transform3D>();
                        groupedTransforms[assetKey] = list;
                    }
                    list.Add(xf);
                }
            }

            if (m1Root.GetNodeOrNull<Node3D>("M7_FoliageWaterfrontRoot") is { } existingRoot)
            {
                m1Root.RemoveChild(existingRoot);
                existingRoot.QueueFree();
            }

            var container = new Node3D { Name = "M7_FoliageWaterfrontRoot" };
            m1Root.AddChild(container);
            stats.Root = container;

            foreach (var (assetKey, assetRef) in assetPaths)
            {
                bool isFoliageAsset = IsM7FoliageAsset(assetKey);
                List<(Mesh Mesh, Transform3D LocalXf, bool HasFoliageTint)> subMeshes = ExtractM7AssetSubMeshes(assetRef.ResPath, assetRef.ManifestKey, isFoliageAsset, assetKey);
                if (subMeshes.Count == 0)
                {
                    stats.MissingAssets++;
                    GD.Print($"{Tag}   WARN  F-248 M7 asset failed to resolve meshes: {assetKey} ({assetRef.ManifestKey ?? assetRef.ResPath})");
                    continue;
                }

                stats.AssetKeysLoaded++;
                if (!groupedTransforms.TryGetValue(assetKey, out var transforms) || transforms.Count == 0)
                    continue;

                uint keyHash = 2166136261u;
                foreach (char ch in assetKey)
                {
                    keyHash ^= ch;
                    keyHash *= 16777619u;
                }
                Color[]? palette = isFoliageAsset
                    ? (assetKey.StartsWith("blossom_", StringComparison.Ordinal) ? M7BlossomFoliageColors : M7GreenFoliageColors)
                    : null;

                for (int mIdx = 0; mIdx < subMeshes.Count; mIdx++)
                {
                    var (mesh, localXf, hasFoliageTint) = subMeshes[mIdx];
                    bool useColors = isFoliageAsset && hasFoliageTint && palette != null;
                    var multiMesh = new MultiMesh
                    {
                        TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                        UseColors = useColors,
                        Mesh = mesh,
                        InstanceCount = transforms.Count,
                    };

                    for (int i = 0; i < transforms.Count; i++)
                    {
                        multiMesh.SetInstanceTransform(i, transforms[i] * localXf);
                        if (useColors && palette != null)
                        {
                            uint h = unchecked((uint)(i + 1) * 2654435761u ^ keyHash);
                            h ^= h >> 16;
                            multiMesh.SetInstanceColor(i, palette[h % (uint)palette.Length]);
                        }
                    }

                    var mmi = new MultiMeshInstance3D
                    {
                        Name = $"M7_MM_{assetKey}_{mIdx}_{transforms.Count}",
                        Multimesh = multiMesh,
                        CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
                    };
                    container.AddChild(mmi);
                    stats.MultiMeshBatches++;
                }
                stats.TotalInstances += transforms.Count;
            }

            Report($"F-248 M7 MultiMesh foliage/market/waterfront loaded ({stats.AssetKeysLoaded}/{assetPaths.Count} assets, {stats.MultiMeshBatches} batches, {stats.TotalInstances} instances, {stats.MissingAssets} missing)",
                stats.MissingAssets == 0 && assetPaths.Count > 0 && stats.AssetKeysLoaded == assetPaths.Count && stats.MultiMeshBatches > 0 && stats.TotalInstances > 0);
            return stats;
        }

        private static List<(Mesh Mesh, Transform3D LocalXf, bool HasFoliageTint)> ExtractM7AssetSubMeshes(string? resPath, string? manifestKey, bool isFoliageAsset, string assetKey)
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
                PackedScene? packed = GD.Load<PackedScene>(resPath);
                root = packed?.Instantiate() as Node3D;
            }

            if (root == null && !string.IsNullOrEmpty(resPath))
            {
                string globalPath = ProjectSettings.GlobalizePath(resPath);
                var doc = new GltfDocument();
                var state = new GltfState();
                if (System.IO.File.Exists(globalPath))
                {
                    state.BasePath = System.IO.Path.GetDirectoryName(globalPath) ?? "";
                    if (doc.AppendFromFile(globalPath, state) == Error.Ok)
                        root = doc.GenerateScene(state) as Node3D;
                }
                else if (FileAccess.FileExists(resPath))
                {
                    if (doc.AppendFromFile(resPath, state) == Error.Ok)
                        root = doc.GenerateScene(state) as Node3D;
                }
            }

            if (root == null)
                return result;

            try
            {
                void Walk(Node node, Transform3D parentXf)
                {
                    Transform3D curXf = node is Node3D n3 ? parentXf * n3.Transform : parentXf;
                    if (node is MeshInstance3D mi && mi.Mesh != null)
                    {
                        Mesh meshCopy = (Mesh)mi.Mesh.Duplicate();
                        int surfCount = meshCopy.GetSurfaceCount();
                        bool subMeshHasFoliageTint = false;
                        for (int s = 0; s < surfCount; s++)
                        {
                            if (mi.MaterialOverride != null)
                            {
                                meshCopy.SurfaceSetMaterial(s, mi.MaterialOverride);
                            }
                            else
                            {
                                Material? over = mi.GetSurfaceOverrideMaterial(s);
                                if (over != null)
                                    meshCopy.SurfaceSetMaterial(s, over);
                            }
                            Material? surfMat = meshCopy.SurfaceGetMaterial(s);
                            if (surfMat == null)
                            {
                                GD.Print($"{Tag}   WARN  F-248 M7 prop surface {s} has null material: {resPath}");
                                continue;
                            }

                            bool hasVertexColor = meshCopy is ArrayMesh am && (am.SurfaceGetFormat(s) & Mesh.ArrayFormat.FormatColor) != 0;
                            string surfMatName = surfMat.ResourceName ?? "";
                            bool isTrunkMat = surfMatName.Contains("trunk", StringComparison.OrdinalIgnoreCase)
                                           || surfMatName.Contains("bark", StringComparison.OrdinalIgnoreCase);

                            if (isFoliageAsset && !isTrunkMat && surfMat is StandardMaterial3D foliageStdMat)
                            {
                                var matCopy = (StandardMaterial3D)foliageStdMat.Duplicate();
                                if (!hasVertexColor || !matCopy.VertexColorUseAsAlbedo)
                                    matCopy.VertexColorUseAsAlbedo = true;
                                matCopy.Roughness = 0.80f;
                                matCopy.MetallicSpecular = 0.12f;
                                matCopy.BacklightEnabled = true;
                                matCopy.Backlight = assetKey.StartsWith("blossom_", StringComparison.Ordinal)
                                    ? new Color(0.46f, 0.30f, 0.36f)
                                    : new Color(0.30f, 0.44f, 0.20f);
                                if (matCopy.AlbedoTexture != null)
                                {
                                    matCopy.Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor;
                                    matCopy.AlphaScissorThreshold = 0.45f;
                                    matCopy.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
                                    matCopy.TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmapsAnisotropic;
                                }
                                meshCopy.SurfaceSetMaterial(s, matCopy);
                                subMeshHasFoliageTint = true;
                            }
                            else if (isFoliageAsset && isTrunkMat && surfMat is StandardMaterial3D trunkStdMat)
                            {
                                var matCopy = (StandardMaterial3D)trunkStdMat.Duplicate();
                                if (hasVertexColor)
                                    matCopy.VertexColorUseAsAlbedo = true;
                                else if (assetKey == "blossom_tree_pink")
                                    matCopy.AlbedoColor = new Color(0.46f, 0.36f, 0.30f);
                                matCopy.Roughness = 0.90f;
                                meshCopy.SurfaceSetMaterial(s, matCopy);
                            }
                            else if (hasVertexColor
                                     && surfMat is StandardMaterial3D stdMat
                                     && stdMat.AlbedoTexture == null
                                     && !stdMat.VertexColorUseAsAlbedo)
                            {
                                var matCopy = (StandardMaterial3D)stdMat.Duplicate();
                                matCopy.VertexColorUseAsAlbedo = true;
                                meshCopy.SurfaceSetMaterial(s, matCopy);
                            }
                        }
                        result.Add((meshCopy, curXf, subMeshHasFoliageTint));
                    }
                    foreach (Node ch in node.GetChildren())
                        Walk(ch, curXf);
                }

                // Ignore root node's own transform (MultiMesh supplies world transform); walk children from identity.
                if (root is MeshInstance3D rootMi && rootMi.Mesh != null)
                {
                    Walk(rootMi, Transform3D.Identity);
                }
                else
                {
                    foreach (Node ch in root.GetChildren())
                        Walk(ch, Transform3D.Identity);
                }
            }
            finally
            {
                root.Free();
            }

            return result;
        }

        private void VerifyM7EnvRenderPreGate(Node3D m1Root)
        {
            PhysicsDirectSpaceState3D? space = m1Root.GetWorld3D()?.DirectSpaceState;
            if (space == null)
            {
                Report("F-248 M7 EnvRenderPreGate camera sightline gates ran (no physics space)", false);
                return;
            }

            // Confirm deprecated M1 placeholders are absent or hidden in M7 plates.
            int visibleDeprecated = 0;
            var depStack = new Stack<Node>();
            depStack.Push(m1Root);
            while (depStack.Count > 0)
            {
                Node cur = depStack.Pop();
                foreach (Node ch in cur.GetChildren()) depStack.Push(ch);
                if (cur is not Node3D n3 || !n3.IsVisibleInTree()) continue;
                string nm = n3.Name.ToString();
                if (IsM7HiddenLegacyName(nm))
                {
                    visibleDeprecated++;
                }
            }
            Report($"F-248 M7 legacy placeholders & quay walls hidden ({visibleDeprecated} visible)", visibleDeprecated == 0);

            // Literal Aabb declarations for scripts/tests/env-cam-parity.test.mjs verification.
            var m7View1Target = new Aabb(new Vector3(-12.0f, 0.0f, 198.0f), new Vector3(24.0f, 16.0f, 42.0f));
            var m7View2Target = new Aabb(new Vector3(-16.0f, 8.5f, 66.0f), new Vector3(32.0f, 11.0f, 32.0f));
            var m7View3Target = new Aabb(new Vector3(-3.8f, 18.2f, -3.8f), new Vector3(7.6f, 8.2f, 7.6f));
            var m7View4Target = new Aabb(new Vector3(-12.0f, 46.0f, -111.0f), new Vector3(24.0f, 36.0f, 10.0f));
            var m7View5Target = new Aabb(new Vector3(-40.0f, 12.0f, -90.0f), new Vector3(80.0f, 50.0f, 120.0f));

            string[] view1Subject = { "M1_Zone9_ThreeArchBridge", "M3_SouthGate_ArchPortal", "M3_Bastion_B01", "M3_Bastion_B02" };
            string[] view2Subject = { "M6_W", "M6_E", "M6_D1", "M6_StreetDressing", "M2_Route02", "M5_" };
            string[] view3Subject = { "M5_Astrolabe_", "M4_Fountain_" };
            string[] view4Subject = { "M1_Sanctuary_RomanesqueArch", "M5_BellSanctuary_", "M5_GreatBell_", "M5_SanctuaryGrandStairs_", "M2_Stair03_GrandSanctuary_3Flight" };
            string[] view5Subject = { "M5_", "M1_Zone1_", "M1_Sanctuary_", "M7_", "M6_" };

            var camChecks = new (string ViewId, Vector3 CamPos, Aabb TargetAabb, string[] Subject)[]
            {
                ("M7_View1_RiversideBridge", M7CamView1.Pos, m7View1Target, view1Subject),
                ("M7_View2_MarketBoulevard", M7CamView2.Pos, m7View2Target, view2Subject),
                ("M7_View3_CentralPlaza", M7CamView3.Pos, m7View3Target, view3Subject),
                ("M7_View4_BellSanctuary", M7CamView4.Pos, m7View4Target, view4Subject),
                ("M7_View5_BirdsEyeTown", M7CamView5.Pos, m7View5Target, view5Subject),
            };

            // Collect architectural mesh triangles (buildings/walls/gates) not already covered by terrain/road colliders.
            var occluders = new List<(string Name, Aabb Bounds, Vector3[] Tris)>();
            var occStack = new Stack<Node>();
            occStack.Push(m1Root);
            while (occStack.Count > 0)
            {
                Node cur = occStack.Pop();
                foreach (Node ch in cur.GetChildren()) occStack.Push(ch);
                if (cur is not MeshInstance3D mi || mi.Mesh == null || !mi.IsVisibleInTree()) continue;
                string n = mi.Name.ToString();
                if (!(n.StartsWith("M1_Z2_", StringComparison.Ordinal)
                      || n.StartsWith("M1_DistrictHouse_", StringComparison.Ordinal)
                      || n.StartsWith("M6_", StringComparison.Ordinal)
                      || n.StartsWith("M7_", StringComparison.Ordinal)
                      || n.StartsWith("M5_", StringComparison.Ordinal)
                      || n.StartsWith("M1_Sanctuary_", StringComparison.Ordinal)
                      || n.StartsWith("M1_Zone9_ThreeArchBridge", StringComparison.Ordinal)
                      || n.StartsWith("M3_", StringComparison.Ordinal)))
                {
                    continue;
                }
                Vector3[] faces = mi.Mesh.GetFaces();
                if (faces.Length == 0) continue;
                Transform3D xf = mi.GlobalTransform;
                for (int i = 0; i < faces.Length; i++) faces[i] = xf * faces[i];
                occluders.Add((n, xf * mi.GetAabb(), faces));
            }

            foreach (var chk in camChecks)
            {
                Aabb grownTarget = chk.TargetAabb.Grow(0.05f);
                string? MeshOccluder(Vector3 from, Vector3 to)
                {
                    foreach (var occ in occluders)
                    {
                        if (chk.Subject.Any(pre => occ.Name.StartsWith(pre, StringComparison.Ordinal))) continue;
                        if (!occ.Bounds.IntersectsSegment(from, to)) continue;
                        if (SegmentHitsTriangles(from, to, occ.Tris, grownTarget)) return occ.Name;
                    }
                    return null;
                }

                var sl = EnvRenderPreGate.CheckCameraSightline(space, chk.CamPos, chk.TargetAabb, maxOcclusionRatio: 0.4f, extraOccluder: MeshOccluder);
                Report($"F-248 M7 EnvRenderPreGate sightline unoccluded ({chk.ViewId}: blocked={sl.BlockedRayCount}/{sl.TotalRayCount}, occl={sl.OcclusionRatio:P0}, blocker={sl.BlockingColliderName ?? "none"})",
                    sl.Passed);
            }
        }

        private async Task VerifyM7PerformanceBudget()
        {
            Rid vpRid = _vp!.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(vpRid, true);

            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            for (int w = 0; w < 4; w++)
            {
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
            }

            const int sampleFrames = 12;
            var gpuSamples = new List<float>(sampleFrames);
            long draws = 0;
            long prims = 0;

            for (int f = 0; f < sampleFrames; f++)
            {
                var sw = System.Diagnostics.Stopwatch.StartNew();
                RenderingServer.ForceDraw(false, 1.0 / 120.0);
                RenderingServer.ForceSync();
                sw.Stop();

                float vpGpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeGpu(vpRid);
                float vpCpu = (float)RenderingServer.ViewportGetMeasuredRenderTimeCpu(vpRid);
                float setupCpu = (float)RenderingServer.GetFrameSetupTimeCpu();
                float wallMs = (float)sw.Elapsed.TotalMilliseconds;
                float gpuMs = vpGpu > 0.01f ? vpGpu : Math.Max(0.05f, wallMs - (vpCpu + setupCpu));
                gpuSamples.Add(gpuMs);

                draws = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.DrawCallsInFrame);
                prims = RenderingServer.ViewportGetRenderInfo(vpRid, RenderingServer.ViewportRenderInfoType.Visible, RenderingServer.ViewportRenderInfo.PrimitivesInFrame);
                if (draws == 0)
                {
                    draws = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalDrawCallsInFrame);
                    prims = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalPrimitivesInFrame);
                }
            }

            gpuSamples.Sort();
            float gpuMed = gpuSamples[gpuSamples.Count / 2];

            GD.Print($"{Tag} M7_PERF gpu_med_ms={gpuMed:F2} draw_calls={draws} primitives={prims}");
            Report($"F-248 M7 GPU frame time <= 25.0ms (measured {gpuMed:F2}ms)", gpuMed <= 25.0f);
            Report($"F-248 M7 draw calls within budget (draws={draws}, prims={prims})", draws > 0 && draws <= 2500);
        }
    }
}
