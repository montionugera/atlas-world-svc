using System;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// One <see cref="MultiMeshInstance3D"/> of grass tufts over a biome zone, seated on the shared terrain height and
    /// kept off routes, water and steep rock so the blade roots match the splat ground 1:1.
    /// </summary>
    public static class BiomeGrassCarpet
    {
        private const int Seed = 7331;

        public const float MaxBladeHeightM = 0.22f;
        public const float MaxBladeWidthM = 0.05f;

        public static MultiMeshInstance3D? Build(UnifiedMapDocument doc, BiomeKit kit) =>
            Build(doc, kit, Array.Empty<Aabb>());

        /// <summary>Tallest blade (AABB height x largest instance scale) and widest blade root, in metres.</summary>
        public static (float MaxHeight, float MaxWidth) MeasureBlades(MultiMeshInstance3D carpet)
        {
            MultiMesh mm = carpet.Multimesh ?? throw new InvalidOperationException("grass carpet has no MultiMesh");
            Mesh mesh = mm.Mesh ?? throw new InvalidOperationException("grass carpet MultiMesh has no mesh");
            float maxUp = 0f, maxSide = 0f;
            for (int i = 0; i < mm.InstanceCount; i++)
            {
                Basis b = mm.GetInstanceTransform(i).Basis;
                maxUp = Mathf.Max(maxUp, b.Y.Length());
                maxSide = Mathf.Max(maxSide, Mathf.Max(b.X.Length(), b.Z.Length()));
            }

            // Blade width = longest level edge (root, bend or tip cross-bar) of any triangle; blades taper, so the root wins.
            float widest = 0f;
            Vector3[] faces = mesh.GetFaces();
            for (int t = 0; t + 2 < faces.Length; t += 3)
            {
                for (int e = 0; e < 3; e++)
                {
                    Vector3 a = faces[t + e], c = faces[t + (e + 1) % 3];
                    if (Mathf.Abs(a.Y - c.Y) < 1e-4f)
                        widest = Mathf.Max(widest, a.DistanceTo(c));
                }
            }
            return (mesh.GetAabb().Size.Y * maxUp, widest * maxSide);
        }

        /// <summary>True when the XZ point lies inside any exclusion footprint.</summary>
        public static bool IsExcluded(float x, float z, System.Collections.Generic.IReadOnlyList<Aabb> exclusions)
        {
            foreach (Aabb b in exclusions)
                if (x >= b.Position.X && x <= b.End.X && z >= b.Position.Z && z <= b.End.Z)
                    return true;
            return false;
        }

        public static MultiMeshInstance3D? Build(UnifiedMapDocument doc, BiomeKit kit, System.Collections.Generic.IReadOnlyList<Aabb> exclusions)
        {
            if (kit.GrassMaterial == null || kit.GrassTuftsPerSquareMetre <= 0f)
                return null;

            float spacing = 1f / Mathf.Sqrt(kit.GrassTuftsPerSquareMetre);
            float extent = kit.GrassCarpetHalfExtent;
            int side = Mathf.CeilToInt(extent * 2f / spacing);
            var rng = new Random(Seed);
            var transforms = new System.Collections.Generic.List<Transform3D>(side * side);

            for (int iz = 0; iz < side; iz++)
            {
                for (int ix = 0; ix < side; ix++)
                {
                    float x = -extent + (ix + (float)rng.NextDouble()) * spacing;
                    float z = -extent + (iz + (float)rng.NextDouble()) * spacing;
                    float yaw = (float)rng.NextDouble() * Mathf.Tau;
                    float scale = 0.88f + (float)rng.NextDouble() * 0.27f;
                    if (!IsGrassGround(doc, x, z, CarpetRouteMargin) || IsExcluded(x, z, exclusions))
                        continue;
                    scale *= Mathf.SmoothStep(CarpetRouteMargin, 1.1f, doc.SampleRouteEdgeDistance(x, z)) * 0.65f + 0.35f;
                    float y = TerrainElevation.SampleBaseTerrainHeight(x, z, doc) - 0.02f;
                    transforms.Add(new Transform3D(new Basis(Vector3.Up, yaw).Scaled(Vector3.One * scale), new Vector3(x, y, z)));
                }
            }

            var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = BuildTuftMesh() };
            mm.InstanceCount = transforms.Count;
            for (int i = 0; i < transforms.Count; i++)
                mm.SetInstanceTransform(i, transforms[i]);

            return new MultiMeshInstance3D
            {
                Name = "BiomeGrassCarpet",
                Multimesh = mm,
                MaterialOverride = kit.GrassMaterial,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            };
        }

        /// <summary>
        /// Scatters <see cref="BiomeKit.ScatterAssetIds"/> in low-frequency patches (so clover and daisies read as drifts,
        /// not an even sprinkle) over the same open ground as the grass carpet.
        /// </summary>
        public static void Scatter(UnifiedMapDocument doc, BiomeKit kit, ZoneAssetBatcher batcher,
            System.Collections.Generic.IReadOnlyList<Aabb>? exclusions = null)
        {
            if (kit.ScatterAssetIds.Length == 0 || kit.ScatterPerSquareMetre <= 0f)
                return;
            var scenes = new PackedScene[kit.ScatterAssetIds.Length];
            for (int i = 0; i < scenes.Length; i++)
                scenes[i] = HuntingZoneSceneLoader.ResolveScene(kit.ScatterAssetIds[i])
                    ?? throw new InvalidOperationException($"biome scatter asset '{kit.ScatterAssetIds[i]}' does not resolve");

            float spacing = 1f / Mathf.Sqrt(kit.ScatterPerSquareMetre);
            float extent = kit.GrassCarpetHalfExtent;
            int side = Mathf.CeilToInt(extent * 2f / spacing);
            var rng = new Random(Seed + 1);
            for (int iz = 0; iz < side; iz++)
            {
                for (int ix = 0; ix < side; ix++)
                {
                    float x = -extent + (ix + (float)rng.NextDouble()) * spacing;
                    float z = -extent + (iz + (float)rng.NextDouble()) * spacing;
                    float yaw = (float)rng.NextDouble() * Mathf.Tau;
                    float scale = 0.85f + (float)rng.NextDouble() * 0.5f;
                    int pick = rng.Next(scenes.Length);
                    float patch = 0.5f + 0.3f * Mathf.Sin(x * 0.13f + z * 0.07f) + 0.2f * Mathf.Sin(x * 0.05f - z * 0.17f + 2.3f);
                    if (patch < 0.5f || !IsGrassGround(doc, x, z, 0.6f) || (exclusions != null && IsExcluded(x, z, exclusions)))
                        continue;
                    float y = TerrainElevation.SampleBaseTerrainHeight(x, z, doc) - 0.03f;
                    batcher.AddTransform(kit.ScatterAssetIds[pick], scenes[pick],
                        new Transform3D(new Basis(Vector3.Up, yaw).Scaled(Vector3.One * scale), new Vector3(x, y, z)));
                }
            }
        }

        private const float CarpetRouteMargin = 0.25f;

        private static bool IsGrassGround(UnifiedMapDocument doc, float x, float z, float routeMargin)
        {
            if (doc.SampleRouteEdgeDistance(x, z) < routeMargin)
                return false;
            if (TerrainElevation.SampleBaseTerrainHeight(x, z, doc) < doc.WaterLevel + 0.02f)
                return false;
            return TerrainElevation.SampleSlopeDegrees(x, z, doc) < 30f;
        }

        private static ArrayMesh BuildTuftMesh()
        {
            var st = new SurfaceTool();
            st.Begin(Mesh.PrimitiveType.Triangles);
            var rng = new Random(Seed);
            // 9 slim blades x 3 tris (27 tris/tuft, under the old 28): bent quad to the knee, blunt triangle to the tip.
            // Root 0.032 m wide, 0.115-0.155 m tall; with instance scale <= 1.15 that stays inside 0.025-0.04 m x 0.10-0.18 m.
            const int blades = 9;
            for (int b = 0; b < blades; b++)
            {
                float ang = b * Mathf.Tau / blades + (float)(rng.NextDouble() - 0.5) * 0.7f;
                float off = 0.01f + (float)rng.NextDouble() * 0.1f;
                var dir = new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang));
                var side = new Vector3(-dir.Z, 0f, dir.X) * 0.016f;
                Vector3 root = dir * off;
                float h = 0.115f + (float)rng.NextDouble() * 0.04f;
                Vector3 mid = root + dir * 0.03f + Vector3.Up * h * 0.6f;
                Vector3 tip = root + dir * (0.055f + (float)rng.NextDouble() * 0.035f) + Vector3.Up * h;

                Emit(st, root - side, 0f, 0f);
                Emit(st, root + side, 1f, 0f);
                Emit(st, mid + side * 0.6f, 1f, 0.5f);
                Emit(st, root - side, 0f, 0f);
                Emit(st, mid + side * 0.6f, 1f, 0.5f);
                Emit(st, mid - side * 0.6f, 0f, 0.5f);
                Emit(st, mid - side * 0.6f, 0f, 0.5f);
                Emit(st, mid + side * 0.6f, 1f, 0.5f);
                Emit(st, tip, 0.5f, 1f);
            }
            return st.Commit();
        }

        private static void Emit(SurfaceTool st, Vector3 pos, float u, float v)
        {
            st.SetNormal(Vector3.Up);
            st.SetUV(new Vector2(u, v));
            st.AddVertex(pos);
        }
    }
}
