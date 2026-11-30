using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace AtlasWorld.Client.World
{
    public sealed partial class MaroBellV2Verify
    {
        private const string KitDir = "res://assets/models/env/maro-bell-v2/kit/";
        private const string SculptedCelShaderRes = "res://assets/shaders/maro_v2_sculpted_cel.gdshader";

        private sealed record HousePlacement(
            float X,
            float Z,
            float YawDeg,
            string Kind,
            string RoofType,
            float Ws,
            float Ds
        );

        // Verified 0-road-overlap house layout from maro_v2_m8_masterplan.py (Clusters A..E)
        private static readonly HousePlacement[] TownHouseLayout =
        {
            // CLUSTER A: Contoured Quay Crescent Market Row
            new(-61.0f, 50.0f, 20f, "2s_tall", "blue", 1.08f, 1.04f),
            new(-52.8f, 56.2f, 16f, "2s_eave", "terra", 0.94f, 0.84f),
            new(-44.6f, 54.8f, 28f, "2s_turret", "slate", 1.06f, 1.08f),
            new(-37.2f, 50.2f, 36f, "2s_shop", "terra", 0.95f, 0.82f),
            new(-30.5f, 43.2f, 38f, "2s_tall", "blue", 1.06f, 0.98f),
            new(-23.2f, 36.2f, 24f, "1s_shop", "ochre", 1.02f, 0.88f),
            new(-55.0f, 44.5f, 22f, "2s_gable", "terra", 0.98f, 0.90f),
            new(-43.0f, 40.5f, 32f, "L_wing", "blue", 0.96f, 0.92f),

            // CLUSTER B: Tier 1W Guild & Harbor Boulevard Row (clear of Guild Hall V9 cutaway [-57.5..-34.5, -0.5..17.0]!)
            new(-97.5f, 22.5f, 105f, "2s_eave", "blue", 1.06f, 0.94f),
            new(-96.0f, 34.5f, 95f, "2s_gable", "terra", 1.04f, 0.92f),
            new(-72.0f, 12.8f, 14f, "1s_shop", "ochre", 1.00f, 0.88f),
            new(-30.7f, 9.8f, 8f, "1s_shop", "terra", 1.02f, 0.90f),
            new(-24.2f, 29.0f, 175f, "1s_shop", "blue", 1.04f, 0.90f),

            // CLUSTER C: Tier 1E Merchant Boulevard Row
            new(23.2f, 28.5f, 172f, "1s_shop", "terra", 1.04f, 0.90f),
            new(55.5f, 3.2f, -16f, "2s_hip", "blue", 1.02f, 0.88f),
            new(84.2f, 5.2f, 148f, "2s_gable", "terra", 1.02f, 0.90f),
            new(81.5f, 12.2f, -28f, "2s_eave", "slate", 1.04f, 0.92f),

            // CLUSTER D1: Central Astrolabe Plaza Flanks
            new(-18.0f, 5.5f, 90f, "1s_shop", "blue", 1.04f, 0.90f),
            new(-19.2f, -16.8f, 90f, "2s_turret", "blue", 1.02f, 0.88f),
            new(19.5f, 7.2f, -90f, "2s_shop", "terra", 1.04f, 0.90f),
            new(18.6f, -14.8f, -90f, "2s_eave", "blue", 1.02f, 0.90f),
            new(-29.5f, -17.5f, 175f, "2s_gable", "terra", 1.00f, 0.88f),
            new(26.2f, 7.2f, 185f, "2s_tall", "terra", 1.00f, 0.88f),

            // CLUSTER D2: Tier 2W Crafting Quarter
            new(-102.0f, -10.5f, -18f, "2s_gable", "terra", 1.06f, 0.92f),
            new(-89.8f, -14.2f, 14f, "2s_shop", "blue", 1.04f, 0.90f),
            new(-97.5f, -24.5f, 152f, "2s_tall", "terra", 1.04f, 0.92f),
            new(-93.0f, -35.0f, 148f, "L_wing", "ochre", 1.04f, 0.92f),
            new(-77.2f, 4.6f, 14f, "2s_shop", "blue", 1.04f, 0.90f),
            new(-61.5f, -0.8f, 16f, "2s_tall", "terra", 1.04f, 0.90f),
            new(-69.0f, 2.5f, 12f, "1s_shop", "slate", 1.04f, 0.90f),
            new(-74.0f, -16.5f, 168f, "2s_eave", "blue", 1.02f, 0.90f),
            new(-84.5f, -39.5f, 148f, "2s_shop", "blue", 1.02f, 0.90f),
            new(-75.0f, -49.5f, 154f, "2s_gable", "terra", 1.00f, 0.90f),
            new(-84.5f, -27.5f, 142f, "2s_hip", "slate", 1.00f, 0.90f),
            new(-70.5f, -38.0f, 145f, "2s_shop", "terra", 0.98f, 0.88f),
            new(-65.0f, -25.0f, 162f, "2s_shop", "blue", 0.98f, 0.88f),
            new(-40.5f, -22.0f, -18f, "1s_shop", "blue", 0.94f, 0.84f),
            new(-33.5f, -24.5f, 88f, "2s_eave", "terra", 0.94f, 0.84f),
            new(-49.5f, -39.5f, 174f, "2s_gable", "blue", 0.92f, 0.82f),

            // CLUSTER D3: Tier 2E Inn & Botanical Quarter
            new(48.5f, 4.5f, -14f, "2s_gable", "blue", 1.02f, 0.90f),
            new(89.0f, -9.0f, -22f, "2s_tall", "terra", 1.02f, 0.90f),
            new(89.5f, -1.5f, -26f, "2s_hip", "ochre", 1.04f, 0.92f),
            new(33.5f, -22.5f, -92f, "1s_shop", "blue", 0.94f, 0.84f),
            new(39.0f, -22.0f, 14f, "2s_tall", "terra", 0.98f, 0.88f),
            new(64.5f, -28.5f, -135f, "2s_tall", "slate", 0.98f, 0.88f),
            new(56.5f, -39.5f, -142f, "L_wing", "terra", 0.98f, 0.88f),
            new(39.0f, -46.5f, -150f, "2s_eave", "blue", 0.96f, 0.86f),
            new(35.5f, -40.5f, -88f, "2s_tall", "terra", 0.96f, 0.86f),

            // CLUSTER D4: Terrace-Hugging Hillside Cottages
            new(-30.5f, -41.5f, 172f, "1s_shop", "terra", 0.92f, 0.80f),
            new(-41.5f, -47.5f, 92f, "1s_shop", "blue", 0.92f, 0.80f),
            new(50.5f, -49.5f, -155f, "1s_shop", "terra", 0.92f, 0.82f),

            // CLUSTER E: Tier 3 Sanctuary Flanking Houses
            new(-61.5f, -54.0f, 152f, "L_wing", "blue", 1.00f, 0.90f),
            new(-49.0f, -60.5f, 158f, "2s_gable", "terra", 1.00f, 0.90f),
            new(-64.5f, -45.5f, 22f, "2s_hip", "ochre", 0.98f, 0.88f),
            new(60.0f, -54.0f, -152f, "2s_gable", "blue", 1.00f, 0.90f),
            new(73.0f, -44.0f, -145f, "2s_shop", "terra", 1.00f, 0.90f),
            new(79.5f, -33.5f, -138f, "2s_eave", "blue", 0.98f, 0.88f),
            new(-34.0f, -45.5f, 148f, "2s_gable", "slate", 0.94f, 0.84f),
            new(54.5f, -62.0f, -152f, "L_wing", "blue", 1.00f, 0.90f),
        };

        private readonly Dictionary<string, PackedScene> _kitScenes = new(StringComparer.Ordinal);
        private readonly List<(float MinX, float MaxX, float MinY, float MaxY, float MinZ, float MaxZ)> _sculptedObstacles = new();
        private Shader? _sculptedCelShader;

        private void PopulateSculptedArchitectureAndProps(Node3D masterplan)
        {
            _sculptedCelShader = ResourceLoader.Exists(SculptedCelShaderRes)
                ? GD.Load<Shader>(SculptedCelShaderRes)
                : null;
            Report($"loaded sculpted cel shader ({SculptedCelShaderRes})", _sculptedCelShader != null);

            Node3D sancNode = masterplan.FindChild("MV2_BellSanctuaryCrown", true, false) as Node3D ?? masterplan;
            Node3D civNode = masterplan.FindChild("MV2_CivicLandmarks", true, false) as Node3D ?? masterplan;
            Node3D terraNode = masterplan.FindChild("MV2_TownHouses_Terracotta", true, false) as Node3D ?? masterplan;
            Node3D blueNode = masterplan.FindChild("MV2_TownHouses_BlueSlate", true, false) as Node3D ?? masterplan;
            Node3D mktNode = masterplan.FindChild("MV2_MarketStallsAndProps", true, false) as Node3D ?? masterplan;

            var sculptedRoot = new Node3D { Name = "MV2_SculptedArchitectureRoot" };
            masterplan.AddChild(sculptedRoot);

            float GroundAt(float x, float z, float fallbackY = 24f) => RaycastGroundY(masterplan, x, z, fallbackY);

            float HouseGroundY(float x, float z, float fallbackY)
            {
                float c = GroundAt(x, z, fallbackY);
                float minY = c;
                foreach (var (dx, dz) in new (float, float)[] { (-2.4f, -2.4f), (2.4f, -2.4f), (-2.4f, 2.4f), (2.4f, 2.4f) })
                {
                    float s = GroundAt(x + dx, z + dz, c);
                    if (MathF.Abs(s - c) <= 3.2f)
                        minY = MathF.Min(minY, s);
                }
                return MathF.Max(minY - 0.12f, c - 1.45f);
            }

            // -----------------------------------------------------------------
            // 1. HERO SCULPTED LANDMARKS (Bell Sanctuary Crown, Plaza Fountain, Customhouse, Upper Inn)
            // -----------------------------------------------------------------
            // Hero Bell Sanctuary Crown: 15.6m sculpted Great Bell on stone belfry arch bridge + flanking Tovin Shrines
            SpawnKitNode(sancNode, "Hero_SculptedGreatBell", "maro_great_bell.glb",
                new Vector3(0.0f, 50.10f, -70.0f), 0.0f, 1.04f, minRoughness: 0.50f, spec: 0.32f, attachCol: true);
            RegisterObstacleBox(0f, -70f, 13.0f, 9.6f, 49.5f, 65.8f);

            // Flanking domed Tovin Shrines on Sanctuary wing podiums (Y=37.78m)
            SpawnKitNode(sancNode, "Hero_SanctuaryWing_W", "maro_tovin_shrine.glb",
                new Vector3(-15.3f, 37.78f, -66.0f), Mathf.DegToRad(14f), 1.60f, minRoughness: 0.68f, spec: 0.24f, attachCol: true);
            SpawnKitNode(sancNode, "Hero_SanctuaryWing_E", "maro_tovin_shrine.glb",
                new Vector3(15.3f, 37.78f, -66.0f), Mathf.DegToRad(-14f), 1.60f, minRoughness: 0.68f, spec: 0.24f, attachCol: true);
            RegisterObstacleBox(-15.3f, -66.0f, 10.6f, 11.2f, 36.0f, 48.5f);
            RegisterObstacleBox(15.3f, -66.0f, 10.6f, 11.2f, 36.0f, 48.5f);

            // Sanctuary Forecourt sculpted guard towers (clear of NPC at (5.8,-59.2) and stairs at ±8.5!)
            SpawnKitNode(sancNode, "Hero_SanctuaryTower_W", "maro_gate_tower.glb",
                new Vector3(-13.8f, 36.0f, -57.2f), 0f, 1.25f, minRoughness: 0.78f, spec: 0.16f, attachCol: true);
            SpawnKitNode(sancNode, "Hero_SanctuaryTower_E", "maro_gate_tower.glb",
                new Vector3(13.8f, 36.0f, -57.2f), 0f, 1.25f, minRoughness: 0.78f, spec: 0.16f, attachCol: true);

            // Hero Central Astrolabe Fountain (-2.5, 24.00, -4.5) scaled 1.38x (~7.2m tall, 6.8m wide)
            SpawnKitNode(civNode, "Hero_SculptedAstrolabeFountain", "maro_astrolabe_fountain.glb",
                new Vector3(-2.5f, 24.00f, -4.5f), Mathf.DegToRad(22.5f), 1.38f, minRoughness: 0.48f, spec: 0.34f, attachCol: true);
            RegisterObstacleBox(-2.5f, -4.5f, 7.2f, 7.6f, 24.0f, 31.5f);

            // Hero Harbor Customhouse Pavilion (36.5, 8.20, 29.5) on its sculpted stone plinth
            SpawnKitNode(civNode, "Hero_SculptedCustomhouse", "maro_tovin_shrine.glb",
                new Vector3(36.5f, 8.20f, 29.5f), FaceNegZToward(new Vector3(36.5f, 0f, 29.5f), new Vector3(10f, 0f, 52f)),
                1.65f, minRoughness: 0.68f, spec: 0.24f, attachCol: true);
            RegisterObstacleBox(36.5f, 29.5f, 11.0f, 11.6f, 4.4f, 19.2f);

            // Hero Upper Grand Inn & Tavern (48.0, 24.00, -30.5)
            SpawnKitNode(civNode, "Hero_SculptedUpperInn", "maro_hearth_inn_2f.glb",
                new Vector3(48.0f, 24.00f, -30.5f), Mathf.DegToRad(-6f) + MathF.PI, 1.22f, minRoughness: 0.78f, spec: 0.16f, attachCol: true);
            RegisterObstacleBox(48.0f, -30.5f, 11.6f, 10.4f, 24.0f, 35.5f);

            // -----------------------------------------------------------------
            // 2. SCULPTED TERRACED HILLSIDE TOWNHOUSES (flanking V2/V4 stairs!)
            // -----------------------------------------------------------------
            var terraceHouses = new (string Glb, float X, float Y, float Z, float YawRad, float Scale)[]
            {
                ("maro_townhouse_2f.glb", -21.5f, 27.00f, -23.8f, 1.50f + MathF.PI, 0.86f),
                ("maro_hearth_inn_2f.glb", 21.5f, 27.00f, -23.8f, -1.50f + MathF.PI, 0.82f),
                ("maro_hearth_inn_2f.glb", -23.0f, 30.00f, -34.8f, 1.54f + MathF.PI, 0.84f),
                ("maro_townhouse_2f.glb", 23.0f, 30.00f, -34.8f, -1.54f + MathF.PI, 0.86f),
                ("maro_townhouse_2f.glb", -21.5f, 33.00f, -47.0f, 1.38f + MathF.PI, 0.85f),
                ("maro_cottage_a.glb", 21.5f, 33.00f, -47.0f, -1.38f + MathF.PI, 1.08f),
            };
            var thXfs = new List<Transform3D>();
            var innXfs = new List<Transform3D>();
            var cotXfs = new List<Transform3D>();
            var shopXfs = new List<Transform3D>();
            var awningXfs = new List<Transform3D>();
            var plinthTerraXfs = new List<Transform3D>();
            var plinthBlueXfs = new List<Transform3D>();
            var plinthCivXfs = new List<Transform3D>();

            foreach (var th in terraceHouses)
            {
                var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, th.YawRad, 0f)).ScaledLocal(Vector3.One * th.Scale),
                    new Vector3(th.X, th.Y - 0.10f, th.Z));
                if (th.Glb == "maro_hearth_inn_2f.glb") innXfs.Add(xf);
                else if (th.Glb == "maro_cottage_a.glb") cotXfs.Add(xf);
                else thXfs.Add(xf);
                RegisterObstacleBox(th.X, th.Z, 7.6f, 7.6f, th.Y, th.Y + 9.0f);
            }

            // -----------------------------------------------------------------
            // 3. ALL TOWNHOUSES, SOUTH-BANK OUTPOST & FOOTHILL COTTAGES (MultiMesh!)
            // -----------------------------------------------------------------
            var thBlueXfs = new List<Transform3D>();
            var thTerraXfs = new List<Transform3D>();
            var cotBlueXfs = new List<Transform3D>();
            var shopBlueXfs = new List<Transform3D>();

            void AddTownBuilding(string kind, string roofType, float x, float z, float yawDeg, float ws, float fallbackY, bool isTerracottaBucket)
            {
                float gy = HouseGroundY(x, z, fallbackY);
                float yawRad = Mathf.DegToRad(yawDeg) + MathF.PI; // -Z forward matches +Z masterplan facing!
                bool useTerra = isTerracottaBucket || roofType is "terra" or "ochre";
                string chosen;
                float scale;

                if (useTerra)
                {
                    chosen = (kind is "1s_shop" or "2s_hip") ? "maro_hearth_inn_2f.glb" : "maro_hearth_inn_2f.glb";
                    scale = kind == "1s_shop" ? 0.68f * ws : (kind is "2s_tall" or "L_wing" ? 0.90f * ws : 0.80f * ws);
                    thTerraXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(Vector3.One * scale), new Vector3(x, gy, z)));
                    plinthTerraXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(new Vector3(7.4f * scale, 3.2f, 6.8f * scale)), new Vector3(x, gy - 1.48f, z)));
                }
                else if (kind is "1s_shop")
                {
                    chosen = "maro_shop_b.glb";
                    scale = 0.96f * ws;
                    shopBlueXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(Vector3.One * scale), new Vector3(x, gy, z)));
                    plinthBlueXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(new Vector3(6.1f * scale, 3.2f, 3.8f * scale)), new Vector3(x, gy - 1.48f, z)));
                }
                else if (kind is "2s_gable" or "2s_hip")
                {
                    chosen = "maro_cottage_a.glb";
                    scale = 1.06f * ws;
                    cotBlueXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(Vector3.One * scale), new Vector3(x, gy, z)));
                    plinthBlueXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(new Vector3(5.6f * scale, 3.2f, 5.6f * scale)), new Vector3(x, gy - 1.48f, z)));
                }
                else
                {
                    chosen = "maro_townhouse_2f.glb";
                    scale = kind is "2s_tall" or "L_wing" or "2s_turret" ? 0.94f * ws : 0.84f * ws;
                    thBlueXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(Vector3.One * scale), new Vector3(x, gy, z)));
                    plinthBlueXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(new Vector3(7.0f * scale, 3.2f, 6.6f * scale)), new Vector3(x, gy - 1.48f, z)));
                }

                // Add sculpted shop awning over shop fronts!
                if (kind is "1s_shop" or "2s_shop" && chosen is "maro_shop_b.glb" or "maro_cottage_a.glb")
                {
                    float fwdDist = chosen == "maro_shop_b.glb" ? 2.02f * scale : 2.95f * scale;
                    Vector3 fwd = new(-MathF.Sin(yawRad), 0f, -MathF.Cos(yawRad));
                    Vector3 awPos = new Vector3(x, gy + 2.55f * scale, z) + fwd * fwdDist;
                    awningXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yawRad, 0f)).ScaledLocal(Vector3.One * (1.15f * scale)), awPos));
                }

                RegisterObstacleBox(x, z, 7.6f * scale, 7.6f * scale, gy, gy + 10.0f);
            }

            for (int i = 0; i < TownHouseLayout.Length; i++)
            {
                var h = TownHouseLayout[i];
                float fbY = i < 6 ? 3.20f : (i < 17 ? 11.50f : 24.00f);
                AddTownBuilding(h.Kind, h.RoofType, h.X, h.Z, h.YawDeg, h.Ws, fbY, h.RoofType is "terra" or "ochre");
            }

            // South-Bank Outpost Cluster + Foothill Cottages (under MV2_CivicLandmarks)
            var civicOutpostHouses = new (float X, float Z, float YawDeg, string Glb, float Scale)[]
            {
                // South-Bank Outpost
                (74.5f, 82.0f, -30f, "maro_townhouse_2f.glb", 0.90f),
                (79.0f, 93.0f, 14f, "maro_hearth_inn_2f.glb", 0.80f),
                (68.5f, 114.5f, 30f, "maro_hearth_inn_2f.glb", 0.82f),
                (79.5f, 108.5f, -16f, "maro_cottage_a.glb", 1.05f),
                // Foothill Cottages
                (-142.0f, -12.0f, 20f, "maro_hearth_inn_2f.glb", 0.78f),
                (-134.0f, -26.0f, -14f, "maro_townhouse_2f.glb", 0.82f),
                (-112.0f, -18.0f, -18f, "maro_cottage_a.glb", 1.02f),
                (-104.0f, -56.0f, 32f, "maro_hearth_inn_2f.glb", 0.80f),
                (-92.0f, -70.0f, 22f, "maro_shop_b.glb", 1.04f),
                (-178.0f, -56.0f, 23f, "maro_hearth_inn_2f.glb", 0.80f),
                (-166.0f, -68.0f, -17f, "maro_cottage_a.glb", 1.04f),
                (122.0f, -42.0f, -26f, "maro_hearth_inn_2f.glb", 0.80f),
                (134.0f, -56.0f, 17f, "maro_townhouse_2f.glb", 0.82f),
                (94.0f, -42.0f, -39f, "maro_hearth_inn_2f.glb", 0.78f),
                (76.0f, -64.0f, -41f, "maro_cottage_a.glb", 1.04f),
                (50.0f, -82.0f, -24f, "maro_hearth_inn_2f.glb", 0.78f),
                (174.0f, -46.0f, -29f, "maro_cottage_a.glb", 1.02f),
                (184.0f, -58.0f, 17f, "maro_shop_b.glb", 1.02f),
                (-46.0f, -132.0f, 14f, "maro_hearth_inn_2f.glb", 0.82f),
                (-58.0f, -144.0f, -26f, "maro_townhouse_2f.glb", 0.84f),
                (52.0f, -132.0f, -20f, "maro_hearth_inn_2f.glb", 0.82f),
                (64.0f, -144.0f, 22f, "maro_cottage_a.glb", 1.04f),
                (-2.0f, -162.0f, 9f, "maro_hearth_inn_2f.glb", 0.82f),
                (-22.0f, -172.0f, -23f, "maro_cottage_a.glb", 1.02f),
                (38.0f, -174.0f, 26f, "maro_townhouse_2f.glb", 0.84f),
                (98.0f, 128.0f, 34f, "maro_cottage_a.glb", 1.04f),
            };
            foreach (var ch in civicOutpostHouses)
            {
                float gy = HouseGroundY(ch.X, ch.Z, 24f);
                float yr = Mathf.DegToRad(ch.YawDeg) + MathF.PI;
                var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, yr, 0f)).ScaledLocal(Vector3.One * ch.Scale), new Vector3(ch.X, gy, ch.Z));
                if (ch.Glb == "maro_hearth_inn_2f.glb") innXfs.Add(xf);
                else if (ch.Glb == "maro_townhouse_2f.glb") thXfs.Add(xf);
                else if (ch.Glb == "maro_shop_b.glb") shopXfs.Add(xf);
                else cotXfs.Add(xf);
                plinthCivXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yr, 0f)).ScaledLocal(new Vector3(6.6f * ch.Scale, 3.2f, 6.2f * ch.Scale)), new Vector3(ch.X, gy - 1.48f, ch.Z)));
                RegisterObstacleBox(ch.X, ch.Z, 7.0f * ch.Scale, 7.0f * ch.Scale, gy, gy + 10.0f);
            }

            // Mount sculpted Tripo 2nd-story half-timbered upper facade onto MV2_RoofCanopy_ForgeWorkshop (auto roof-cutaway in V7/walk-in!)
            if (masterplan.FindChild("MV2_RoofCanopy_ForgeWorkshop", true, false) is Node3D forgeCanopy)
            {
                SpawnKitNode(forgeCanopy, "Forge_SculptedUpperTownhouse", "maro_townhouse_2f.glb",
                    new Vector3(-43.2f, 27.92f, 1.8f), 0.06f - MathF.PI * 0.5f, 1.06f, minRoughness: 0.78f, spec: 0.16f, attachCol: false);
                SpawnKitNode(forgeCanopy, "Forge_SculptedUpperSideWing", "maro_cottage_a.glb",
                    new Vector3(-49.8f, 27.92f, 1.8f), 0.06f - MathF.PI * 0.5f, 1.12f, minRoughness: 0.80f, spec: 0.14f, attachCol: false);
            }

            // Frame the exterior wings of Guild Hall, Harbor Inn, and Forge Workshop cleanly without blocking walk-in doors or V9 cutaway!
            // Harbor Inn sculpted wing behind/east of walk-in HarborHearthInn
            float hiY = HouseGroundY(47.2f, 7.6f, 11.50f);
            innXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, MathF.PI - 0.10f, 0f)).ScaledLocal(Vector3.One * 0.88f), new Vector3(47.2f, hiY, 7.6f)));
            // Guild Hall sculpted western shop wing (safely outside [-57.5, -34.5] Guild Hall footprint!)
            float ghWingY = HouseGroundY(-64.5f, 1.5f, 11.50f);
            shopXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, MathF.PI + 0.10f, 0f)).ScaledLocal(Vector3.One * 1.02f), new Vector3(-64.5f, ghWingY, 1.5f)));
            // Kiln Yard north-flank sculpted artisan shop framing V7 cleanly (clear of East Smithy doorway!)
            float kilnShopY = HouseGroundY(-34.2f, -7.2f, 24.00f);
            shopXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, MathF.PI, 0f)).ScaledLocal(Vector3.One * 0.98f), new Vector3(-34.2f, kilnShopY, -7.2f)));
            // Outpost Watchtower (-105, -195) replaced with sculpted gate tower
            float wtY = GroundAt(-105.0f, -195.0f, 45f);
            var gateTowerXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, 0.35f, 0f)).ScaledLocal(Vector3.One * 2.2f), new Vector3(-105.0f, wtY - 0.5f, -195.0f)),
            };
            // Sculpted Outer Gatehouse Approach Towers (replacing boxy cylindrical pylons)
            foreach (var (gx, gz, pyG, gyaw) in new (float, float, float, float)[]
            {
                (-125.0f, -4.5f, 24.0f, 98.5f), (-125.0f, 11.5f, 24.0f, 98.5f),
                (111.0f, -31.5f, 24.0f, -79.5f), (111.0f, -17.0f, 24.0f, -79.5f),
                (17.0f, -88.0f, 35.80f, -2.1f), (32.0f, -86.0f, 35.80f, -2.1f),
            })
            {
                gateTowerXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(gyaw), 0f)).ScaledLocal(Vector3.One * 1.32f),
                    new Vector3(gx, pyG - 0.15f, gz)));
            }

            // Spawn batched house MultiMeshes under their canonical parent nodes!
            SpawnKitBatch(terraNode, "MM_Houses_TerraInn", "maro_hearth_inn_2f.glb", thTerraXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnKitBatch(blueNode, "MM_Houses_BlueTownhouse", "maro_townhouse_2f.glb", thBlueXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnKitBatch(blueNode, "MM_Houses_BlueCottage", "maro_cottage_a.glb", cotBlueXfs, minRoughness: 0.80f, spec: 0.14f);
            SpawnKitBatch(blueNode, "MM_Houses_BlueShop", "maro_shop_b.glb", shopBlueXfs, minRoughness: 0.80f, spec: 0.14f);

            SpawnKitBatch(civNode, "MM_Civic_Townhouse", "maro_townhouse_2f.glb", thXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnKitBatch(civNode, "MM_Civic_Inn", "maro_hearth_inn_2f.glb", innXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnKitBatch(civNode, "MM_Civic_Cottage", "maro_cottage_a.glb", cotXfs, minRoughness: 0.80f, spec: 0.14f);
            SpawnKitBatch(civNode, "MM_Civic_Shop", "maro_shop_b.glb", shopXfs, minRoughness: 0.80f, spec: 0.14f);
            SpawnKitBatch(civNode, "MM_Civic_GateTowers", "maro_gate_tower.glb", gateTowerXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnKitBatch(mktNode, "MM_ShopAwnings", "shop_awning.glb", awningXfs, minRoughness: 0.82f, spec: 0.12f);

            // Stone foundation plinths so hillside houses sit solidly grounded on steep slopes
            SpawnLimestonePlinthBatch(terraNode, "MM_HousePlinth_Terra", plinthTerraXfs);
            SpawnLimestonePlinthBatch(blueNode, "MM_HousePlinth_Blue", plinthBlueXfs);
            SpawnLimestonePlinthBatch(civNode, "MM_HousePlinth_Civ", plinthCivXfs);

            // -----------------------------------------------------------------
            // 4. SCULPTED STREET LANTERNS, PLAZA BENCHES, FLOWER POTS & WALK-IN INTERIOR PROPS
            // -----------------------------------------------------------------
            var lanternXfs = new List<Transform3D>();
            var benchXfs = new List<Transform3D>();
            var potXfs = new List<Transform3D>();
            var crateXfs = new List<Transform3D>();
            var jarXfs = new List<Transform3D>();
            var signXfs = new List<Transform3D>();

            var streetLanternPts = new (float X, float Y, float Z, float YawDeg)[]
            {
                (2.6f, 24.00f, -8.8f, 0f), (12.2f, 24.00f, -8.8f, 0f),
                (-9.5f, 24.00f, 2.5f, 25f), (9.5f, 24.00f, 2.5f, -25f),
                (-14.0f, 27.00f, -23.4f, 0f), (-7.0f, 27.00f, -23.4f, 0f),
                (-14.0f, 30.00f, -32.2f, 0f), (-7.0f, 30.00f, -32.2f, 0f),
                (6.8f, 30.00f, -37.4f, 0f), (14.2f, 30.00f, -37.4f, 0f),
                (6.8f, 33.00f, -45.0f, 0f), (14.2f, 33.00f, -45.0f, 0f),
                (-11.6f, 36.00f, -57.2f, 0f), (-4.4f, 36.00f, -57.2f, 0f),
                (4.4f, 36.00f, -57.2f, 0f), (11.6f, 36.00f, -57.2f, 0f),
                (-32.0f, 24.00f, -14.5f, 15f), (31.0f, 24.00f, -6.5f, -15f),
                (-50.0f, 24.00f, -8.5f, 10f), (52.0f, 24.00f, -12.5f, -10f),
                (8.2f, 4.80f, 41.2f, -20f), (1.8f, 4.10f, 34.5f, 10f),
                (-22.5f, 3.20f, 46.8f, 35f), (-37.5f, 3.20f, 62.5f, 28f), (-53.0f, 3.20f, 67.5f, 20f),
                (-43.8f, 11.50f, 17.5f, 6f), (-48.2f, 11.50f, 17.5f, 6f), // Guild porch lanterns
                (32.8f, 11.50f, 15.8f, -6f), (37.2f, 11.50f, 15.8f, -6f),   // Harbor Inn porch lanterns
            };
            int lightCount = 0;
            foreach (var (lx, ly, lz, lyaw) in streetLanternPts)
            {
                float gy = GroundAt(lx, lz, ly);
                if (MathF.Abs(gy - ly) > 1.8f) gy = ly;
                lanternXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, Mathf.DegToRad(lyaw), 0f)).ScaledLocal(Vector3.One * 1.06f), new Vector3(lx, gy, lz)));
                if (lightCount < 18)
                {
                    mktNode.AddChild(new OmniLight3D
                    {
                        Name = $"SculptedLanternLight_{lightCount}",
                        Position = new Vector3(lx, gy + 2.65f, lz),
                        LightColor = new Color(1.0f, 0.68f, 0.24f),
                        LightEnergy = 4.0f,
                        OmniRange = 11.5f,
                        OmniAttenuation = 1.32f,
                        ShadowEnabled = false,
                    });
                    lightCount++;
                }
            }

            // Plaza & Terrace sculpted benches + flower pots (clear of walkways & NPCs!)
            var fountainCenter = new Vector3(-2.5f, 24.00f, -4.5f);
            foreach (var (bx, by, bz, target) in new (float, float, float, Vector3)[]
            {
                (-10.8f, 24.0f, -3.2f, fountainCenter),
                (-10.8f, 24.0f, -6.4f, fountainCenter),
                (10.8f, 24.0f, -3.2f, fountainCenter),
                (10.8f, 24.0f, -6.4f, fountainCenter),
                (-2.5f, 24.0f, -10.8f, fountainCenter),
                (-9.5f, 30.0f, -38.8f, new Vector3(0f, 30.0f, -38.8f)),
                (9.5f, 30.0f, -38.8f, new Vector3(0f, 30.0f, -38.8f)),
                (-9.5f, 33.0f, -51.2f, new Vector3(0f, 33.0f, -51.2f)),
            })
            {
                float yaw = FaceNegZToward(new Vector3(bx, 0f, bz), target);
                benchXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yaw, 0f)).ScaledLocal(Vector3.One * 1.15f), new Vector3(bx, by, bz)));
                potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, yaw, 0f)).ScaledLocal(Vector3.One * 1.28f), new Vector3(bx + 1.05f, by, bz)));
            }

            // Quay & Plaza curated market crate/jar/flower-pot/sign clusters
            foreach (var (cx, cy, cz, cyaw) in new (float, float, float, float)[]
            {
                (-50.2f, 3.20f, 61.8f, 0.35f),
                (-45.5f, 3.20f, 60.0f, 0.45f),
                (-38.0f, 3.20f, 56.5f, 0.52f),
                (-31.8f, 3.20f, 50.8f, 0.58f),
                (-25.4f, 3.20f, 44.5f, 0.42f),
                (-12.2f, 24.00f, 0.8f, 1.50f),
                (12.2f, 24.00f, 0.8f, -1.50f),
                (-31.8f, 24.00f, -1.2f, 0.2f),  // Kiln yard
                (-25.8f, 24.00f, 2.6f, -0.4f),  // Kiln yard
                (-36.2f, 24.00f, 6.2f, 0.35f),  // Forge corner vignette framing V7
                (-10.5f, 24.00f, -9.5f, 0.45f), // Central Plaza NW vignette
                (10.5f, 24.00f, -9.5f, -0.45f), // Central Plaza NE vignette
            })
            {
                crateXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, cyaw, 0f)).ScaledLocal(Vector3.One * 1.10f), new Vector3(cx, cy, cz)));
                jarXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, cyaw + 0.4f, 0f)).ScaledLocal(Vector3.One * 1.15f), new Vector3(cx + 0.72f, cy, cz + 0.15f)));
                potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, cyaw - 0.3f, 0f)).ScaledLocal(Vector3.One * 1.25f), new Vector3(cx - 0.75f, cy, cz + 0.12f)));
                signXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, cyaw, 0f)).ScaledLocal(Vector3.One * 1.12f), new Vector3(cx - 1.35f, cy, cz - 0.25f)));
            }

            // Dress inside all 4 walk-in civic interiors with sculpted crate, oil_jar, flower_pot, bench!
            // 4a. Adventurer's Guild Hall (-46.0, 11.50, 8.2, yaw=0.10, floor=11.56m)
            var gC = new Vector3(-46.0f, 11.56f, 8.2f);
            const float gYaw = 0.10f;
            crateXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw + 0.2f, 0f)).ScaledLocal(Vector3.One * 1.05f), LocalToWorld(gC, gYaw, -7.2f, 0f, -4.6f)));
            crateXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw - 0.15f, 0f)).ScaledLocal(Vector3.One * 0.92f), LocalToWorld(gC, gYaw, -3.5f, 0f, -5.2f)));
            jarXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw, 0f)).ScaledLocal(Vector3.One * 1.12f), LocalToWorld(gC, gYaw, -6.4f, 0f, -4.8f)));
            jarXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw + 0.5f, 0f)).ScaledLocal(Vector3.One * 1.12f), LocalToWorld(gC, gYaw, 5.5f, 0f, -2.5f)));
            jarXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw - 0.3f, 0f)).ScaledLocal(Vector3.One * 1.04f), LocalToWorld(gC, gYaw, 2.5f, 0f, -5.2f)));
            potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw, 0f)).ScaledLocal(Vector3.One * 1.25f), LocalToWorld(gC, gYaw, -2.1f, 0f, 5.4f)));
            potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw, 0f)).ScaledLocal(Vector3.One * 1.25f), LocalToWorld(gC, gYaw, 2.1f, 0f, 5.4f)));
            potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw + 0.4f, 0f)).ScaledLocal(Vector3.One * 1.18f), LocalToWorld(gC, gYaw, -3.1f, 0f, -3.9f)));
            potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw - 0.4f, 0f)).ScaledLocal(Vector3.One * 1.18f), LocalToWorld(gC, gYaw, 3.1f, 0f, -3.9f)));
            benchXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw + MathF.PI, 0f)).ScaledLocal(Vector3.One * 1.10f), LocalToWorld(gC, gYaw, 6.2f, 0f, 4.6f)));
            benchXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw, 0f)).ScaledLocal(Vector3.One * 1.10f), LocalToWorld(gC, gYaw, -4.6f, 0f, 4.6f)));
            signXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, gYaw + MathF.PI, 0f)).ScaledLocal(Vector3.One * 1.10f), LocalToWorld(gC, gYaw, 3.6f, -0.04f, 9.2f)));

            // 4b. Harbor Hearth Inn (35.0, 11.50, 8.8, yaw=-0.10, floor=11.54m)
            var hC = new Vector3(35.0f, 11.54f, 8.8f);
            const float hYaw = -0.10f;
            crateXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, hYaw, 0f)).ScaledLocal(Vector3.One * 1.05f), LocalToWorld(hC, hYaw, -5.6f, 0f, -3.6f)));
            jarXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, hYaw + 0.4f, 0f)).ScaledLocal(Vector3.One * 1.10f), LocalToWorld(hC, hYaw, -4.8f, 0f, -3.8f)));
            potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, hYaw, 0f)).ScaledLocal(Vector3.One * 1.20f), LocalToWorld(hC, hYaw, 5.0f, 0f, -1.5f)));
            benchXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, hYaw + MathF.PI, 0f)).ScaledLocal(Vector3.One * 1.08f), LocalToWorld(hC, hYaw, 2.0f, 0f, 2.8f)));
            signXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, hYaw + MathF.PI, 0f)).ScaledLocal(Vector3.One * 1.10f), LocalToWorld(hC, hYaw, -3.2f, -0.04f, 8.6f)));

            // 4c. Craft Forge Workshop (-46.0, 24.00, 2.0, yaw=0.06, floor=24.04m)
            var fC = new Vector3(-46.0f, 24.04f, 2.0f);
            const float fYaw = 0.06f;
            crateXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, fYaw, 0f)).ScaledLocal(Vector3.One * 1.08f), LocalToWorld(fC, fYaw, -5.2f, 0f, 3.6f)));
            jarXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, fYaw + 0.3f, 0f)).ScaledLocal(Vector3.One * 1.12f), LocalToWorld(fC, fYaw, -4.4f, 0f, 3.8f)));
            benchXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, fYaw, 0f)).ScaledLocal(Vector3.One * 1.10f), LocalToWorld(fC, fYaw, 3.2f, 0f, -4.2f)));
            potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, fYaw, 0f)).ScaledLocal(Vector3.One * 1.20f), LocalToWorld(fC, fYaw, 6.4f, 0f, 4.2f)));

            // 4d. Bell Sanctuary Vault (0, 36.0, -70.0, floor=37.82m)
            potXfs.Add(new Transform3D(Basis.Identity.ScaledLocal(Vector3.One * 1.32f), new Vector3(-3.2f, 37.82f, -73.8f)));
            potXfs.Add(new Transform3D(Basis.Identity.ScaledLocal(Vector3.One * 1.32f), new Vector3(3.2f, 37.82f, -73.8f)));
            potXfs.Add(new Transform3D(Basis.Identity.ScaledLocal(Vector3.One * 1.26f), new Vector3(-2.8f, 37.82f, -64.8f)));
            potXfs.Add(new Transform3D(Basis.Identity.ScaledLocal(Vector3.One * 1.26f), new Vector3(2.8f, 37.82f, -64.8f)));

            SpawnKitBatch(mktNode, "MM_SculptedLanterns", "old_lantern.glb", lanternXfs, minRoughness: 0.72f, spec: 0.24f);
            SpawnKitBatch(mktNode, "MM_SculptedBenches", "bench.glb", benchXfs, minRoughness: 0.80f, spec: 0.14f);
            SpawnKitBatch(mktNode, "MM_SculptedFlowerPots", "flower_pot.glb", potXfs, minRoughness: 0.78f, spec: 0.16f);
            SpawnKitBatch(mktNode, "MM_SculptedCrates", "crate.glb", crateXfs, minRoughness: 0.84f, spec: 0.12f);
            SpawnKitBatch(mktNode, "MM_SculptedOilJars", "oil_jar.glb", jarXfs, minRoughness: 0.74f, spec: 0.20f);
            SpawnKitBatch(mktNode, "MM_SculptedSignBoards", "sign_board.glb", signXfs, minRoughness: 0.80f, spec: 0.14f);

            // -----------------------------------------------------------------
            // 5. SCULPTED CLIFF WALL FACES, ROCKS, ORCHARD TREES & MESHY BACKDROP
            // -----------------------------------------------------------------
            var cliffWallAXfs = new List<Transform3D>();
            var cliffWallBXfs = new List<Transform3D>();
            foreach (var (wx, wy, wz, wyaw, wsc, kind) in new (float, float, float, float, float, int)[]
            {
                (-54.0f, 3.2f, 28.0f, 0.1f, 0.88f, 0), (-42.0f, 3.2f, 28.5f, 0.05f, 0.88f, 1),
                (-30.0f, 3.2f, 27.5f, -0.05f, 0.88f, 0), (32.0f, 3.5f, 24.5f, -0.15f, 0.86f, 1),
                (44.0f, 3.5f, 23.0f, -0.18f, 0.86f, 0), (-79.5f, 2.5f, 24.0f, 0.5f, 1.05f, 1),
                (-64.0f, 2.5f, 26.0f, -0.4f, 1.05f, 0), (55.0f, 3.0f, 14.5f, 0.4f, 1.00f, 1),
                (71.5f, 3.0f, 15.0f, -0.4f, 1.00f, 0),
                (-38.0f, 17.5f, 10.5f, 0.35f, 0.92f, 0), (-34.5f, 19.5f, 8.8f, -0.25f, 0.85f, 1),
            })
            {
                var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, wyaw, 0f)).ScaledLocal(Vector3.One * wsc), new Vector3(wx, wy, wz));
                if (kind == 0) cliffWallAXfs.Add(xf);
                else cliffWallBXfs.Add(xf);
            }
            SpawnKitBatch(sculptedRoot, "MM_CliffWallA", "wall_face_a.glb", cliffWallAXfs, minRoughness: 0.88f, spec: 0.10f);
            SpawnKitBatch(sculptedRoot, "MM_CliffWallB", "wall_face_b.glb", cliffWallBXfs, minRoughness: 0.88f, spec: 0.10f);

            // Sculpted Tripo Rocks along cliff ledges & river shores
            var rockLgXfs = new List<Transform3D>();
            var rockMdXfs = new List<Transform3D>();
            var rng = new Random(8801);
            foreach (var (rx, rz, sc) in new (float, float, float)[]
            {
                (-62.0f, 24.5f, 1.55f), (-38.0f, 26.5f, 1.45f), (38.0f, 23.0f, 1.50f),
                (52.0f, 21.0f, 1.65f), (-78.5f, 35.0f, 1.80f), (-66.5f, 36.5f, 1.75f),
                (55.5f, 22.0f, 1.70f), (71.0f, 23.0f, 1.75f), (42.5f, 68.5f, 1.60f),
                (56.0f, 71.5f, 1.85f), (-52.0f, 89.0f, 1.75f), (-26.0f, 82.0f, 1.65f),
                (68.0f, 25.5f, 1.85f), (80.0f, 26.5f, 1.95f), (94.0f, 27.5f, 1.90f),
                (74.0f, 66.0f, 1.80f), (88.0f, 68.0f, 1.90f), (-36.5f, 23.2f, 1.75f),
            })
            {
                float gy = GroundAt(rx, rz, 2.0f);
                var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, (float)rng.NextDouble() * Mathf.Tau, 0f)).ScaledLocal(Vector3.One * sc), new Vector3(rx, gy - 0.18f, rz));
                if (sc >= 1.65f) rockLgXfs.Add(xf);
                else rockMdXfs.Add(xf);
            }
            SpawnKitBatch(sculptedRoot, "MM_SculptedRocksLarge", "rock_large.glb", rockLgXfs, minRoughness: 0.88f, spec: 0.10f);
            SpawnKitBatch(sculptedRoot, "MM_SculptedRocksMedium", "rock_medium.glb", rockMdXfs, minRoughness: 0.88f, spec: 0.10f);

            // Sculpted Orchard & Meshy Hero Trees framing town flanks & mountain cliffs (clear of sightlines!)
            var heroTreeXfs = new List<Transform3D>();
            foreach (var (tx, tz, sc) in new (float, float, float)[]
            {
                (-28.0f, -24.0f, 1.10f), (29.5f, -24.0f, 1.10f),
                (-30.5f, -52.0f, 1.18f), (31.5f, -52.0f, 1.18f),
                (-48.0f, 26.0f, 1.05f), (46.0f, 24.0f, 1.05f),
                (62.0f, 78.0f, 1.18f), (-68.0f, 92.0f, 1.22f),
            })
            {
                float gy = GroundAt(tx, tz, 18f);
                heroTreeXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, (float)rng.NextDouble() * Mathf.Tau, 0f)).ScaledLocal(Vector3.One * sc), new Vector3(tx, gy - 0.18f, tz)));
            }
            SpawnKitBatch(sculptedRoot, "MM_MeshyHeroTrees", "meshy_hero_tree.glb", heroTreeXfs, celPreset: "tree");

            var broadleafOrchardXfs = new List<Transform3D>();
            var apricotOrchardXfs = new List<Transform3D>();
            foreach (var (tx, tz, kind) in new (float, float, int)[]
            {
                (-16.5f, -24.5f, 0), (16.5f, -24.5f, 1),
                (-17.5f, -38.0f, 1), (17.5f, -38.0f, 0),
                (-16.5f, -52.0f, 0), (16.5f, -52.0f, 1),
                (-38.0f, 16.5f, 1), (26.5f, 16.5f, 0),
                (-38.8f, 9.5f, 0), (76.0f, 65.0f, 0), (88.0f, 67.5f, 1), (82.0f, 24.0f, 0),
                (56.0f, 88.0f, 1), (42.0f, 98.0f, 0),
            })
            {
                float gy = GroundAt(tx, tz, 24f);
                var xf = new Transform3D(Basis.FromEuler(new Vector3(0f, (float)rng.NextDouble() * Mathf.Tau, 0f)).ScaledLocal(Vector3.One * 0.96f), new Vector3(tx, gy - 0.12f, tz));
                if (kind == 0) broadleafOrchardXfs.Add(xf);
                else apricotOrchardXfs.Add(xf);
            }
            SpawnKitBatch(sculptedRoot, "MM_SculptedBroadleafOrchard", "broadleaf_tree_a.glb", broadleafOrchardXfs, isFoliage: true);
            SpawnKitBatch(sculptedRoot, "MM_SculptedApricotOrchard", "apricot_tree_a.glb", apricotOrchardXfs, isFoliage: true);

            // Plaza, Terrace & Planter sculpted flower pots (replacing boxy icospheres on stair landings & beds!)
            foreach (var (px, py, pz) in new (float, float, float)[]
            {
                (-11.4f, 24.0f, -10.5f), (-10.5f, 24.0f, 2.4f), (10.6f, 24.0f, 2.4f), (2.2f, 24.0f, -10.2f), (12.2f, 24.0f, -10.2f),
                (-2.5f, 30.68f, -41.5f), (-11.5f, 30.68f, -39.5f), (8.8f, 27.68f, -26.4f), (-13.6f, 33.68f, -51.1f), (0.0f, 33.68f, -51.1f),
                (9.2f, 26.18f, -15.4f), (-5.2f, 26.18f, -14.7f), (0.0f, 33.72f, -53.8f),
                (-6.6f, 36.88f, -58.4f), (6.6f, 36.88f, -58.4f),
            })
            {
                potXfs.Add(new Transform3D(Basis.FromEuler(new Vector3(0f, px * 0.3f, 0f)).ScaledLocal(Vector3.One * 1.45f), new Vector3(px, py, pz)));
            }

            // Distant Meshy Liyue Karst Cliffs framing the mountain backdrop (restrained earth-slate tone, zero neon cyan!)
            var cliffBackdropXfs = new List<Transform3D>
            {
                new(Basis.FromEuler(new Vector3(0f, 0.35f, 0f)).ScaledLocal(Vector3.One * 1.75f), new Vector3(-120.0f, 8.0f, -142.0f)),
                new(Basis.FromEuler(new Vector3(0f, -0.25f, 0f)).ScaledLocal(Vector3.One * 1.85f), new Vector3(0.0f, 10.0f, -162.0f)),
                new(Basis.FromEuler(new Vector3(0f, -0.65f, 0f)).ScaledLocal(Vector3.One * 1.75f), new Vector3(128.0f, 8.0f, -138.0f)),
                new(Basis.FromEuler(new Vector3(0f, 1.05f, 0f)).ScaledLocal(Vector3.One * 1.60f), new Vector3(-168.0f, 6.0f, -72.0f)),
                new(Basis.FromEuler(new Vector3(0f, -1.15f, 0f)).ScaledLocal(Vector3.One * 1.60f), new Vector3(178.0f, 8.0f, -68.0f)),
            };
            SpawnKitBatch(sculptedRoot, "MM_MeshyBackdropCliffs", "meshy_liyue_cliff.glb", cliffBackdropXfs, celPreset: "cliff");

            GD.Print($"{Tag}   INFO  Populated sculpted Tripo/Meshy architecture & props across all 9 zones " +
                     $"(houses={TownHouseLayout.Length + civicOutpostHouses.Length + terraceHouses.Length}, " +
                     $"lanterns={lanternXfs.Count}, benches={benchXfs.Count}, pots={potXfs.Count}, obstacles={_sculptedObstacles.Count})");
            Report("populated sculpted Tripo/Meshy kit architecture across Maro Bell v2", true);
        }

        private void RegisterObstacleBox(float cx, float cz, float w, float d, float minY, float maxY)
        {
            _sculptedObstacles.Add((cx - w * 0.5f, cx + w * 0.5f, minY, maxY, cz - d * 0.5f, cz + d * 0.5f));
        }

        private PackedScene? LoadKitScene(string fileName)
        {
            string resPath = KitDir + fileName;
            if (_kitScenes.TryGetValue(resPath, out PackedScene? cached))
                return cached;
            PackedScene? packed = ResourceLoader.Exists(resPath) ? GD.Load<PackedScene>(resPath) : null;
            if (packed != null)
                _kitScenes[resPath] = packed;
            else
                Report($"loaded sculpted kit GLB {fileName}", false);
            return packed;
        }

        private Node3D SpawnKitNode(
            Node3D parent,
            string name,
            string fileName,
            Vector3 pos,
            float yawRad,
            float scale,
            float minRoughness = 0.78f,
            float spec = 0.16f,
            bool attachCol = false)
        {
            PackedScene? packed = LoadKitScene(fileName);
            if (packed == null)
                return new Node3D { Name = name };
            var inst = packed.Instantiate<Node3D>();
            inst.Name = name;
            inst.Position = pos;
            inst.Rotation = new Vector3(0f, yawRad, 0f);
            inst.Scale = Vector3.One * scale;
            parent.AddChild(inst);
            TuneKitMaterials(inst, minRoughness, spec, isFoliage: false, celPreset: null);
            if (attachCol)
            {
                foreach (Node n in inst.FindChildren("*", nameof(MeshInstance3D), true, false))
                    if (n is MeshInstance3D mi && mi.Mesh != null)
                        mi.CreateTrimeshCollision();
            }
            return inst;
        }

        private void SpawnKitBatch(
            Node3D parent,
            string batchName,
            string fileName,
            List<Transform3D> xfs,
            float minRoughness = 0.78f,
            float spec = 0.16f,
            bool isFoliage = false,
            string? celPreset = null,
            bool castShadow = true)
        {
            if (xfs.Count == 0) return;
            PackedScene? packed = LoadKitScene(fileName);
            if (packed?.Instantiate() is not Node3D tempRoot) return;
            try
            {
                TuneKitMaterials(tempRoot, minRoughness, spec, isFoliage, celPreset);
                int idx = 0;
                void Walk(Node n, Transform3D pxf)
                {
                    Transform3D cxf = n is Node3D n3 ? pxf * n3.Transform : pxf;
                    if (n is MeshInstance3D mi && mi.Mesh != null)
                    {
                        var mc = (Mesh)mi.Mesh.Duplicate();
                        for (int s = 0; s < mc.GetSurfaceCount(); s++)
                        {
                            Material? m = mi.GetSurfaceOverrideMaterial(s) ?? mc.SurfaceGetMaterial(s);
                            if (m != null) mc.SurfaceSetMaterial(s, m);
                        }
                        var mm = new MultiMesh
                        {
                            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                            Mesh = mc,
                            InstanceCount = xfs.Count,
                        };
                        for (int i = 0; i < xfs.Count; i++)
                            mm.SetInstanceTransform(i, xfs[i] * cxf);
                        parent.AddChild(new MultiMeshInstance3D
                        {
                            Name = $"{batchName}_{idx++}_{xfs.Count}",
                            Multimesh = mm,
                            CastShadow = castShadow ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off,
                        });
                    }
                    foreach (Node ch in n.GetChildren()) Walk(ch, cxf);
                }
                if (tempRoot is MeshInstance3D rmi && rmi.Mesh != null) Walk(rmi, Transform3D.Identity);
                else foreach (Node ch in tempRoot.GetChildren()) Walk(ch, Transform3D.Identity);
            }
            finally
            {
                tempRoot.Free();
            }
        }

        private static void SpawnLimestonePlinthBatch(Node3D parent, string name, List<Transform3D> xfs)
        {
            if (xfs.Count == 0) return;
            var boxMesh = new BoxMesh { Size = Vector3.One };
            boxMesh.SurfaceSetMaterial(0, new StandardMaterial3D
            {
                AlbedoColor = new Color(0.74f, 0.68f, 0.58f),
                Roughness = 0.88f,
                MetallicSpecular = 0.12f,
            });
            var mm = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                Mesh = boxMesh,
                InstanceCount = xfs.Count,
            };
            for (int i = 0; i < xfs.Count; i++)
                mm.SetInstanceTransform(i, xfs[i]);
            parent.AddChild(new MultiMeshInstance3D { Name = name, Multimesh = mm });
        }

        private void TuneKitMaterials(Node3D root, float minRoughness, float spec, bool isFoliage, string? celPreset)
        {
            foreach (Node n in root.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is not MeshInstance3D mi || mi.Mesh == null) continue;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? orig = mi.GetActiveMaterial(s);
                    if (celPreset != null && _sculptedCelShader != null)
                    {
                        var sm = new ShaderMaterial { Shader = _sculptedCelShader };
                        if (orig is BaseMaterial3D bm)
                        {
                            if (bm.AlbedoTexture != null) sm.SetShaderParameter("albedo_texture", bm.AlbedoTexture);
                            if (bm.NormalTexture != null)
                            {
                                sm.SetShaderParameter("normal_texture", bm.NormalTexture);
                                sm.SetShaderParameter("use_normal_map", 1.0f);
                                sm.SetShaderParameter("normal_strength", 0.55f);
                            }
                        }
                        if (celPreset == "tree")
                        {
                            sm.SetShaderParameter("albedo_tint", new Color(0.62f, 0.72f, 0.58f));
                            sm.SetShaderParameter("albedo_saturation", 0.76f);
                            sm.SetShaderParameter("albedo_gamma", 1.28f);
                            sm.SetShaderParameter("harmonize_tree_mode", 1.0f);
                            sm.SetShaderParameter("shadow_tint", new Color(0.26f, 0.44f, 0.54f));
                            sm.SetShaderParameter("bounce_tint", new Color(0.22f, 0.38f, 0.30f));
                            sm.SetShaderParameter("rim_color", new Color(0.98f, 0.94f, 0.58f));
                            sm.SetShaderParameter("rim_strength", 0.06f);
                            sm.SetShaderParameter("bounce_lift", 0.01f);
                            sm.SetShaderParameter("wind_sway_mode", 1.0f);
                            sm.SetShaderParameter("height_sway_start", 2.4f);
                            sm.SetShaderParameter("height_sway_end", 8.0f);
                            sm.SetShaderParameter("cliff_mode", 0.0f);
                            sm.SetShaderParameter("aerial_strength", 0.20f);
                        }
                        else
                        {
                            sm.SetShaderParameter("albedo_tint", new Color(0.68f, 0.72f, 0.70f));
                            sm.SetShaderParameter("albedo_saturation", 0.72f);
                            sm.SetShaderParameter("albedo_gamma", 1.24f);
                            sm.SetShaderParameter("shadow_tint", new Color(0.36f, 0.46f, 0.58f));
                            sm.SetShaderParameter("bounce_tint", new Color(0.24f, 0.34f, 0.36f));
                            sm.SetShaderParameter("rim_strength", 0.04f);
                            sm.SetShaderParameter("bounce_lift", 0.01f);
                            sm.SetShaderParameter("cliff_mode", 0.45f);
                            sm.SetShaderParameter("aerial_strength", 0.32f);
                        }
                        mi.SetSurfaceOverrideMaterial(s, sm);
                    }
                    else if (orig is StandardMaterial3D std)
                    {
                        var copy = (StandardMaterial3D)std.Duplicate();
                        copy.Roughness = MathF.Max(copy.Roughness, isFoliage ? 0.76f : minRoughness);
                        copy.MetallicSpecular = isFoliage ? 0.12f : spec;
                        copy.TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmapsAnisotropic;
                        if (isFoliage && (copy.Transparency == BaseMaterial3D.TransparencyEnum.AlphaScissor ||
                            (std.ResourceName?.Contains("leaf", StringComparison.OrdinalIgnoreCase) ?? false) ||
                            (mi.Name.ToString().Contains("leaves", StringComparison.OrdinalIgnoreCase))))
                        {
                            copy.Transparency = BaseMaterial3D.TransparencyEnum.AlphaScissor;
                            copy.AlphaScissorThreshold = 0.45f;
                            copy.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
                            copy.BacklightEnabled = true;
                            copy.Backlight = new Color(0.38f, 0.50f, 0.24f);
                        }
                        mi.SetSurfaceOverrideMaterial(s, copy);
                    }
                }
            }
        }

        private static float FaceNegZToward(Vector3 from, Vector3 target) =>
            MathF.Atan2(-(target.X - from.X), -(target.Z - from.Z));
    }
}
