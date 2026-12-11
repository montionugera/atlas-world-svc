using System;
using System.IO;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// <c>ATLAS_VERIFY_HEIGHTGRID=1</c> probe: ALHG v1 parity against the server-rs golden CSV, a
    /// <see cref="HuntingZoneSceneLoader"/> smoke run on an in-code scene over an in-memory grid, then the walkable-surface
    /// golden replay (<see cref="TerrainWalkableParity"/>). Returns an exit code.
    /// </summary>
    public static class HeightGridVerify
    {
        public const int ExpectedPoints = 1000;
        public const float MaxAllowedDiff = 0.001f;

        public static int Run(Node host)
        {
            bool parityOk = RunParity();
            bool loaderOk = RunLoaderSmoke(host);
            bool walkableOk = RunWalkableParity();
            bool validationOk = RunMapKitValidation();
            bool ok = parityOk && loaderOk && walkableOk && validationOk;
            GD.Print($"[HeightGridVerify] RESULT: {(ok ? "PASS" : "FAIL")}");
            return ok ? 0 : 1;
        }

        private static bool RunWalkableParity()
        {
            try
            {
                string repoRoot = UnifiedMapDocument.ResolveRepoRoot();
                var (points, maxDiff, flagMismatches) = TerrainWalkableParity.Run(
                    Path.Combine(repoRoot, TerrainWalkableParity.FixtureRelPath),
                    Path.Combine(repoRoot, TerrainWalkableParity.GoldenRelPath));
                GD.Print($"WALKABLE_PARITY points={points} max_abs_diff={maxDiff:R} flag_mismatches={flagMismatches}");
                return points == ExpectedPoints && maxDiff <= MaxAllowedDiff && flagMismatches == 0;
            }
            catch (Exception ex)
            {
                GD.PrintErr($"WALKABLE_PARITY error={ex.GetType().Name}: {ex.Message}");
                return false;
            }
        }

        /// <summary>C1: every malformed surface/exclusion must throw <see cref="MapKitValidationException"/>; a valid one must not.</summary>
        private static bool RunMapKitValidation()
        {
            static UnifiedMapWalkableSurface Stair(string ascend = "+X", int risers = 4) => new()
            {
                Id = "s", Kind = "stair", Profile = "steps", Ascend = ascend, Risers = risers,
                Rect = new UnifiedMapSurfaceRect { MinX = 0f, MinZ = 0f, MaxX = 2f, MaxZ = 2f },
            };
            static UnifiedMapDocument Doc(UnifiedMapWalkableSurface? s = null, UnifiedMapScatterExclusion? ex = null)
            {
                var d = new UnifiedMapDocument { MapId = "mapkit-validate" };
                if (s != null) d.WalkableSurfaces.Add(s);
                if (ex != null) d.ScatterExclusions.Add(ex);
                return d;
            }
            static bool Throws(UnifiedMapDocument d)
            {
                try { d.ValidateMapKit(); return false; }
                catch (MapKitValidationException) { return true; }
            }

            var flatWithAscend = Stair(); flatWithAscend.Profile = "flat";
            var badProfile = Stair(); badProfile.Profile = "ramp";
            var badKind = Stair(); badKind.Kind = "ladder";
            var zeroWidth = Stair(); zeroWidth.Rect.MaxX = zeroWidth.Rect.MinX;
            var nanDepth = Stair(); nanDepth.Rect.MaxZ = float.NaN;
            var flatOk = Stair(); flatOk.Profile = "flat"; flatOk.Ascend = null; flatOk.Risers = 0; flatOk.Kind = "bridge";
            var badEx = new UnifiedMapScatterExclusion { Id = "e", MinX = 1f, MinZ = 0f, MaxX = 1f, MaxZ = 1f };
            var okEx = new UnifiedMapScatterExclusion { Id = "e", MinX = 0f, MinZ = 0f, MaxX = 1f, MaxZ = 1f };

            UnifiedMapDocument[] bad =
            {
                Doc(flatWithAscend), Doc(badProfile), Doc(badKind), Doc(zeroWidth), Doc(nanDepth),
                Doc(Stair(ascend: "up")), Doc(Stair(ascend: null!)), Doc(Stair(risers: 0)), Doc(ex: badEx),
            };
            static bool JsonRejects(string json)
            {
                try { System.Text.Json.JsonSerializer.Deserialize<UnifiedMapDocument>(json); return false; }
                catch (System.Text.Json.JsonException) { return true; }
            }
            string[] badJson =
            {
                "{\"walkableSurfaces\":[{\"id\":\"a\",\"kind\":\"bridge\",\"placementId\":\"p\",\"profile\":\"flat\",\"yLow\":1,\"yHigh\":1,\"rect\":{\"minX\":-5,\"minZ\":-5}}]}",
                "{\"walkableSurfaces\":[{\"id\":\"a\",\"kind\":\"stair\",\"placementId\":\"p\",\"profile\":\"steps\",\"ascend\":\"+X\",\"risers\":4,\"rect\":{\"minX\":0,\"minZ\":0,\"maxX\":2,\"maxZ\":2}}]}",
                "{\"scatterExclusions\":[{\"id\":\"e\",\"placementId\":\"p\",\"minX\":-5,\"minZ\":-5}]}",
            };
            int jsonRejected = Array.FindAll(badJson, JsonRejects).Length;
            int rejected = Array.FindAll(bad, Throws).Length + jsonRejected;
            bool validPass = !Throws(Doc(Stair(), okEx)) && !Throws(Doc(flatOk)) && !Throws(Doc());
            bool ok = rejected == bad.Length + badJson.Length && validPass;
            GD.Print($"MAPKIT_VALIDATION ok={ok} rejected={rejected}/{bad.Length + badJson.Length} valid_pass={validPass}");
            return ok;
        }

        private static bool RunParity()
        {
            try
            {
                string repoRoot = UnifiedMapDocument.ResolveRepoRoot();
                var (points, maxDiff) = BakedHeightGridParity.Run(
                    Path.Combine(repoRoot, BakedHeightGridParity.FixtureRelPath),
                    Path.Combine(repoRoot, BakedHeightGridParity.GoldenRelPath));
                GD.Print($"HEIGHTGRID_PARITY points={points} max_abs_diff={maxDiff:R}");
                return points == ExpectedPoints && maxDiff <= MaxAllowedDiff;
            }
            catch (Exception ex)
            {
                GD.PrintErr($"HEIGHTGRID_PARITY error={ex.GetType().Name}: {ex.Message}");
                return false;
            }
        }

        private static bool RunLoaderSmoke(Node host)
        {
            HuntingZoneSceneLoader.Handle? handle = null;
            try
            {
                var grid = new BakedHeightGrid(-4f, -4f, 2f, 5, 5, new float[]
                {
                    0f, 0.5f, 1f, 1.5f, 2f,
                    0.2f, 0.7f, 1.2f, 1.7f, 2.2f,
                    0.4f, 0.9f, 1.4f, 1.9f, 2.4f,
                    0.6f, 1.1f, 1.6f, 2.1f, 2.6f,
                    0.8f, 1.3f, 1.8f, 2.3f, 2.8f,
                });
                var doc = new UnifiedMapDocument { MapId = "heightgrid-verify", BiomeId = "verify_biome", HeightGrid = grid };

                var authored = new Node3D { Name = "VerifyZone" };
                var anchor = new ZoneAssetAnchor
                {
                    Name = "Anchor",
                    ManifestId = "verify:unknown-manifest-id",
                    SnapToTerrain = true,
                    TerrainOffsetY = 0.25f,
                    ColliderShape = "box",
                    Position = new Vector3(1.3f, 99f, -0.7f),
                };
                authored.AddChild(anchor);
                anchor.Owner = authored;
                var scene = new PackedScene();
                Error packErr = scene.Pack(authored);
                authored.Free();
                if (packErr != Error.Ok)
                    throw new InvalidOperationException($"pack failed: {packErr}");

                handle = HuntingZoneSceneLoader.Load(doc, host, scene);
                var placed = handle.Root.GetNode<ZoneAssetAnchor>("Anchor");
                Vector3 gp = placed.GlobalPosition;
                float expectedY = TerrainElevation.SampleBaseTerrainHeight(gp.X, gp.Z, doc) + placed.TerrainOffsetY;
                bool hasProxy = placed.GetNodeOrNull("ZoneAssetProxy") != null;
                bool hasCollider = placed.GetNodeOrNull("ZoneAssetCollider") != null;
                bool biomeOk = handle.Root.GetMeta(HuntingZoneSceneLoader.BiomeMetaKey, "").AsString() == "verify_biome";
                bool snapOk = Mathf.Abs(gp.Y - expectedY) <= 1e-5f && Mathf.Abs(expectedY - (grid.Sample(1.3f, -0.7f) + 0.25f)) <= 1e-5f;
                bool countsOk = handle.ProxyCount == 1 && handle.HydratedCount == 0;
                bool calibOk = HuntingZoneSceneLoader.Calibrated(scene) != null;
                bool ok = hasProxy && hasCollider && biomeOk && snapOk && countsOk && calibOk;
                GD.Print($"ZONE_LOADER_SMOKE ok={ok} proxy={hasProxy} collider={hasCollider} biome={biomeOk} y={gp.Y:R} expected_y={expectedY:R} hydrated={handle.HydratedCount} proxies={handle.ProxyCount} calibrator={calibOk}");
                return ok;
            }
            catch (Exception ex)
            {
                GD.PrintErr($"ZONE_LOADER_SMOKE ok=False error={ex.GetType().Name}: {ex.Message}");
                return false;
            }
            finally
            {
                handle?.Dispose();
            }
        }
    }
}
