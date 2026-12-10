using System;
using System.Collections.Generic;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Unified Single-Source-of-Truth 3D Terrain Altitude, CPU Heightfield Mesh Builder,
    /// Steep Cliff Slope Evaluator &amp; Multi-Floor Structure Resolver (Watchtowers &amp; Caves).
    ///
    /// Architectural Guarantee (Zero Floating / Zero Sinking):
    /// 1. <see cref="BuildTerrainMesh"/> generates the 3D <see cref="ArrayMesh"/> directly from
    ///    <see cref="SampleAnalyticalTerrainHeight"/> on a deterministic grid of step <see cref="ActiveMeshCellSize"/>.
    /// 2. <see cref="SampleBaseTerrainHeight"/> evaluates the exact barycentric triangle interpolation
    ///    on that same grid cell (Triangle 1: u+v &lt;= 1, Triangle 2: u+v &gt; 1), so at every (X, Z) point
    ///    in the world, the CPU height of PlayerAvatar, Mobs, Props, and GPU MultiMesh instances matches
    ///    the rendered GPU floor triangle to within 0.0001m.
    /// 3. <c>stylized_grass_floor.gdshader</c> performs zero duplicate vertex displacement — it shades
    ///    the exact vertices and normals baked by <see cref="BuildTerrainMesh"/>.
    /// </summary>
    public static class TerrainElevation
    {
        /// <summary>
        /// Maximum walkable slope angle in degrees before a terrain incline is treated as an impassable cliff wall.
        /// Gentle grassy hills (&lt;= 35°) are walkable; grey rock cliff walls (&gt; 35°) block both player and mobs.
        /// </summary>
        public const float MaxWalkableSlopeDeg = 35.0f;

        /// <summary>
        /// Maximum vertical step-up height (in meters) an entity can climb in a single horizontal step
        /// without a connecting ramp/staircase. Prevents teleporting straight up a 3.2m watchtower wall.
        /// </summary>
        public const float MaxStepUpHeight = 0.65f;

        /// <summary>
        /// Global amplitude multiplier (0.0 = flat 2D plane, 1.0 = default rolling hills, up to 2.5 = dramatic mountain ridges).
        /// </summary>
        public static float GlobalAmplitude { get; set; } = 1.0f;

        /// <summary>
        /// Grid cell size (in meters) shared between <see cref="BuildTerrainMesh"/> and <see cref="SampleBaseTerrainHeight"/>
        /// so CPU height queries interpolate the exact same triangles rendered by the GPU.
        /// </summary>
        public static float ActiveMeshCellSize { get; private set; } = 1.0f;

        /// <summary>
        /// Uploads Stage 2 declarative <see cref="UnifiedMapRouteSpline"/> segments and <see cref="UnifiedMapGroundZone"/>
        /// radii to <c>stylized_grass_floor.gdshader</c> so authored routes and forest borders shade automatically.
        /// </summary>
        public static void SyncFloorShaderUniforms(Material? material, UnifiedMapDocument? doc)
        {
            if (material is not ShaderMaterial shaderMat || doc == null)
                return;

            // Clover South Gate mounts maro_v3_terrain_splat.gdshader driven by baked RGBA vertex splats.
            if (!doc.IsSceneFirst && HuntingZoneV3Lookdev.IsCloverSouthGate(doc))
                return;

            var segArray = new Godot.Collections.Array<Vector4>();
            var widthList = new List<float>();
            int segCount = 0;

            if (doc.Routes != null)
            {
                for (int r = 0; r < doc.Routes.Count && segCount < 16; r++)
                {
                    var route = doc.Routes[r];
                    if (route.Points == null || route.Points.Count < 2)
                        continue;

                    float halfW = Mathf.Max(1.2f, route.Width * 0.5f);
                    for (int i = 0; i < route.Points.Count - 1 && segCount < 16; i++)
                    {
                        var p0 = route.Points[i];
                        var p1 = route.Points[i + 1];
                        if (p0 == null || p1 == null || p0.Length < 2 || p1.Length < 2)
                            continue;

                        segArray.Add(new Vector4(p0[0], p0[1], p1[0], p1[1]));
                        widthList.Add(halfW);
                        segCount++;
                    }
                }
            }

            while (segArray.Count < 16)
            {
                segArray.Add(Vector4.Zero);
                widthList.Add(2.4f);
            }

            shaderMat.SetShaderParameter("route_segment_count", segCount);
            shaderMat.SetShaderParameter("route_segments", segArray);
            shaderMat.SetShaderParameter("route_half_widths", widthList.ToArray());

            float forestInnerRadius = 22.0f;
            if (doc.GroundZones != null)
            {
                foreach (var z in doc.GroundZones)
                {
                    if (z.Shape == "annulus" && z.InnerRadius > 1.0f)
                    {
                        forestInnerRadius = z.InnerRadius;
                        break;
                    }
                    if (z.Shape == "circle" && z.GroundId == "meadow_grass" && z.Radius > 1.0f)
                    {
                        forestInnerRadius = z.Radius;
                    }
                }
            }
            shaderMat.SetShaderParameter("forest_inner_radius", forestInnerRadius);
        }

        /// <summary>
        /// Returns true if a sculpted <see cref="UnifiedMapHeightTerrace"/> has a cliff wall steeper than
        /// <see cref="MaxWalkableSlopeDeg"/> (such as <c>northwest_sheer_cliff_mesa</c>), meaning entities
        /// at ground level must be blocked at its base perimeter rather than walking up its rock wall.
        /// </summary>
        public static bool IsSheerCliffTerrace(UnifiedMapHeightTerrace t)
        {
            float r = Mathf.Max(0.5f, t.Radius);
            float falloff = Mathf.Clamp(t.Falloff, 0.05f, 0.90f);
            float rampWidth = r * falloff;
            float peakSlopeRatio = (1.5f * Mathf.Abs(t.Height)) / Mathf.Max(0.25f, rampWidth);
            return peakSlopeRatio > 0.72f; // > ~35.7 degrees
        }

        /// <summary>
        /// Returns true when both base terrain amplitude and all authored height terraces are flat (~0m),
        /// enabling O(1) fast-paths for height, normal, and slope queries (e.g., on maro-bell where
        /// flat_marker has Height = 0).
        /// </summary>
        public static bool IsFlatTerrain(UnifiedMapDocument? doc)
        {
            if (doc?.HeightGrid != null)
                return false;
            float amp = doc?.TerrainAmplitude ?? GlobalAmplitude;
            if (amp > 0.001f)
                return false;
            if (doc == null || doc.HeightTerraces.Count == 0)
                return true;
            for (int i = 0; i < doc.HeightTerraces.Count; i++)
            {
                if (Mathf.Abs(doc.HeightTerraces[i].Height) > 0.001f)
                    return false;
            }
            return true;
        }

        /// <summary>
        /// Evaluates the exact rendered triangle height Y of the outdoor ground mesh at world position (wx, wz)
        /// using barycentric interpolation on the <see cref="ActiveMeshCellSize"/> grid.
        /// </summary>
        public static float SampleBaseTerrainHeight(float wx, float wz, UnifiedMapDocument? doc = null)
        {
            if (doc?.HeightGrid is { } grid)
                return grid.Sample(wx, wz);
            if (IsFlatTerrain(doc))
                return 0f;

            float step = Mathf.Max(0.5f, ActiveMeshCellSize);
            float gx = wx / step;
            float gz = wz / step;
            float ix = Mathf.Floor(gx);
            float iz = Mathf.Floor(gz);
            float u = gx - ix;
            float v = gz - iz;

            float x0 = ix * step;
            float x1 = x0 + step;
            float z0 = iz * step;
            float z1 = z0 + step;

            float y10 = SampleAnalyticalTerrainHeight(x1, z0, doc);
            float y01 = SampleAnalyticalTerrainHeight(x0, z1, doc);

            if (u + v <= 1.0f)
            {
                float y00 = SampleAnalyticalTerrainHeight(x0, z0, doc);
                return y00 + u * (y10 - y00) + v * (y01 - y00);
            }
            else
            {
                float y11 = SampleAnalyticalTerrainHeight(x1, z1, doc);
                return y11 + (1.0f - u) * (y01 - y11) + (1.0f - v) * (y10 - y11);
            }
        }

        /// <summary>
        /// Evaluates the continuous analytical terrain height at a grid vertex (wx, wz), including
        /// harmonic rolling hills, Stage 2 route spline cross-slope leveling, sculpted Map Builder
        /// <see cref="UnifiedMapHeightTerrace"/> plateaus, and automatic footprint leveling under 3D structures.
        /// </summary>
        public static float SampleAnalyticalTerrainHeight(float wx, float wz, UnifiedMapDocument? doc = null)
        {
            if (doc?.HeightGrid is { } grid)
                return grid.Sample(wx, wz);
            if (IsFlatTerrain(doc))
                return 0f;

            float amp = doc?.TerrainAmplitude ?? GlobalAmplitude;
            float totalY = SampleRawUnflattenedHeight(wx, wz, amp, doc);

            // Flatten base ground under Watchtower & Crystal Cave footprints so stairs and portals sit cleanly on level ground
            if (doc != null && doc.Structures.Count > 0)
            {
                for (int i = 0; i < doc.Structures.Count; i++)
                {
                    var s = doc.Structures[i];
                    if (s.Kind != "crystal_cave" && s.Kind != "watchtower")
                        continue;
                    float dx = wx - s.X;
                    float dz = wz - s.Z;
                    float flatRadius = s.Radius + 3.8f;
                    float distSq = dx * dx + dz * dz;
                    if (distSq < flatRadius * flatRadius)
                    {
                        float dist = Mathf.Sqrt(distSq);
                        float centerH = SampleRawUnflattenedHeight(s.X, s.Z, amp, doc);
                        float blend = SmoothStep(s.Radius + 0.5f, flatRadius, dist);
                        totalY = Mathf.Lerp(centerH, totalY, blend);
                    }
                }

                for (int i = 0; i < doc.Structures.Count; i++)
                {
                    var s = doc.Structures[i];
                    if (s.Kind != "water_basin")
                        continue;
                    float margin = Mathf.Max(1f, ActiveMeshCellSize) * (s.RotY == 0f ? 1f : 1.42f);
                    float reach = (s.Size.X + s.Size.Z) * 0.5f + margin + BasinSkirtWidth;
                    if (Mathf.Abs(wx - s.X) > reach || Mathf.Abs(wz - s.Z) > reach)
                        continue;
                    Vector3 local = new Basis(Vector3.Up, -s.RotY) * new Vector3(wx - s.X, 0f, wz - s.Z);
                    // Flat margin of one mesh cell keeps every triangle touching the footprint level for SampleBaseTerrainHeight.
                    float ex = Mathf.Max(0f, Mathf.Abs(local.X) - s.Size.X * 0.5f - margin);
                    float ez = Mathf.Max(0f, Mathf.Abs(local.Z) - s.Size.Z * 0.5f - margin);
                    float edgeDist = Mathf.Sqrt(ex * ex + ez * ez);
                    if (edgeDist < BasinSkirtWidth)
                    {
                        float centerH = SampleRawUnflattenedHeight(s.X, s.Z, amp, doc);
                        totalY = Mathf.Lerp(centerH, totalY, SmoothStep(0f, BasinSkirtWidth, edgeDist));
                    }
                }
            }

            if (doc is { IsSceneFirst: false } && HuntingZoneV3Lookdev.IsCloverSouthGate(doc) && wx < -54.5f && wz < -32.5f)
            {
                float mx = SmoothStep(-54.5f, -63.0f, wx);
                float mz = SmoothStep(-32.5f, -41.0f, wz);
                float bayMask = mx * mz;
                if (bayMask > 0.0001f)
                    totalY = Mathf.Lerp(totalY, Mathf.Min(totalY, -2.35f), bayMask);
            }

            return totalY;
        }

        private const float BasinSkirtWidth = 2.0f;

        private static float SampleRawUnflattenedHeight(float wx, float wz, float amp, UnifiedMapDocument? doc)
        {
            // Keep central spawn plaza near (0, 0) gently flattened so combat & spawning feel grounded
            float distFromSpawn = Mathf.Sqrt(wx * wx + wz * wz);
            float spawnFlatMask = SmoothStep(5.5f, 15.0f, distFromSpawn);

            // Stage 2 Route Spline Flattening: evaluate distance to authored polyline routes in doc.Routes
            // (with automatic fallback to N-S highway |wx| < 2.2m if no routes are defined)
            float roadDist = Mathf.Abs(wx);
            float roadHalfW = 2.2f;
            float roadFeatherEnd = 6.2f;
            if (doc != null && doc.Routes != null && doc.Routes.Count > 0)
            {
                float d = doc.SampleMinRouteDistance(wx, wz, out float matchedHalfW, out float matchedClearMargin, out _);
                if (d < float.MaxValue * 0.5f)
                {
                    roadDist = d;
                    roadHalfW = matchedHalfW;
                    roadFeatherEnd = matchedHalfW + Mathf.Max(2.5f, matchedClearMargin * 1.5f);
                }
            }
            float roadFlatMask = SmoothStep(roadHalfW, roadFeatherEnd, roadDist);

            // Layered harmonic rolling hills
            float wave1 = Mathf.Sin(wx * 0.075f) * Mathf.Cos(wz * 0.075f) * 1.35f;
            float wave2 = Mathf.Sin((wx * 0.14f) + (wz * 0.11f)) * 0.55f;
            float ridge = Mathf.Cos(wz * 0.045f - 0.8f) * 0.85f;
            float totalY = (wave1 + wave2 + ridge) * spawnFlatMask * Mathf.Lerp(0.30f, 1.0f, roadFlatMask) * amp;

            if (doc != null && doc.HeightTerraces.Count > 0)
            {
                for (int i = 0; i < doc.HeightTerraces.Count; i++)
                {
                    var t = doc.HeightTerraces[i];
                    float dx = wx - t.X;
                    float dz = wz - t.Z;
                    float dist = Mathf.Sqrt(dx * dx + dz * dz);
                    if (dist < t.Radius)
                    {
                        float norm = dist / Mathf.Max(0.5f, t.Radius);
                        float innerFlat = Mathf.Clamp(1.0f - t.Falloff, 0.15f, 0.85f);
                        float weight = 1.0f - SmoothStep(innerFlat, 1.0f, norm);
                        totalY += t.Height * weight;
                    }
                }
            }

            return totalY;
        }

        /// <summary>
        /// Builds the Single-Source-of-Truth 3D <see cref="ArrayMesh"/> for the map floor directly from
        /// <see cref="SampleAnalyticalTerrainHeight"/> using the exact same triangle topology sampled by
        /// <see cref="SampleBaseTerrainHeight"/>.
        /// </summary>
        public static ArrayMesh BuildTerrainMesh(float widthMeters, float depthMeters, UnifiedMapDocument? doc = null)
        {
            if (doc?.HeightGrid is { } grid)
                return BuildHeightGridMesh(grid, doc);

            float maxSpan = Mathf.Max(widthMeters, depthMeters);
            float step = maxSpan <= 220f ? 1.0f : Mathf.Round(maxSpan / 200f);
            ActiveMeshCellSize = step;

            int halfCellsX = Mathf.Max(10, Mathf.CeilToInt((widthMeters * 0.5f) / step));
            int halfCellsZ = Mathf.Max(10, Mathf.CeilToInt((depthMeters * 0.5f) / step));
            int cellsX = halfCellsX * 2;
            int cellsZ = halfCellsZ * 2;
            int vertsX = cellsX + 1;
            int vertsZ = cellsZ + 1;

            int vertexCount = vertsX * vertsZ;
            var vertices = new Vector3[vertexCount];
            var normals = new Vector3[vertexCount];
            var uvs = new Vector2[vertexCount];
            bool bakeCloverSplat = doc is { IsSceneFirst: false } && HuntingZoneV3Lookdev.IsCloverSouthGate(doc);
            Color[]? splatColors = bakeCloverSplat ? new Color[vertexCount] : null;

            // 1. Sample vertex elevations on the exact integer*step grid centered at (0, 0)
            for (int iz = 0; iz < vertsZ; iz++)
            {
                float wz = (iz - halfCellsZ) * step;
                float v = (float)iz / cellsZ;
                int rowOffset = iz * vertsX;
                for (int ix = 0; ix < vertsX; ix++)
                {
                    float wx = (ix - halfCellsX) * step;
                    float u = (float)ix / cellsX;
                    float wy = SampleAnalyticalTerrainHeight(wx, wz, doc);
                    vertices[rowOffset + ix] = new Vector3(wx, wy, wz);
                    uvs[rowOffset + ix] = new Vector2(u, v);
                }
            }

            // 2. Compute smooth central-difference normals from the sampled grid elevations
            float twoStep = 2.0f * step;
            for (int iz = 0; iz < vertsZ; iz++)
            {
                int izD = Math.Max(0, iz - 1);
                int izU = Math.Min(vertsZ - 1, iz + 1);
                int rowOffset = iz * vertsX;
                int rowD = izD * vertsX;
                int rowU = izU * vertsX;

                for (int ix = 0; ix < vertsX; ix++)
                {
                    int ixL = Math.Max(0, ix - 1);
                    int ixR = Math.Min(vertsX - 1, ix + 1);

                    float hL = vertices[rowOffset + ixL].Y;
                    float hR = vertices[rowOffset + ixR].Y;
                    float hD = vertices[rowD + ix].Y;
                    float hU = vertices[rowU + ix].Y;

                    Vector3 n = new Vector3(hL - hR, twoStep, hD - hU).Normalized();
                    normals[rowOffset + ix] = n;

                    if (splatColors != null)
                    {
                        Vector3 vp = vertices[rowOffset + ix];
                        splatColors[rowOffset + ix] = EvaluateCloverTerrainSplat(vp.X, vp.Y, vp.Z, n, doc!);
                    }
                }
            }

            // 3. Emit clockwise front-facing triangles matching SampleBaseTerrainHeight's (u + v <= 1) split:
            //    Triangle 1: V00 -> V10 -> V01
            //    Triangle 2: V10 -> V11 -> V01
            var indices = new List<int>(cellsX * cellsZ * 6);
            for (int iz = 0; iz < cellsZ; iz++)
            {
                int row0 = iz * vertsX;
                int row1 = (iz + 1) * vertsX;
                float cellCenterZ = (iz - halfCellsZ + 0.5f) * step;
                for (int ix = 0; ix < cellsX; ix++)
                {
                    if (bakeCloverSplat)
                    {
                        float cellCenterX = (ix - halfCellsX + 0.5f) * step;
                        if (IsInsideCloverBasinCutout(cellCenterX, cellCenterZ, doc!))
                            continue;
                    }

                    int v00 = row0 + ix;
                    int v10 = row0 + ix + 1;
                    int v01 = row1 + ix;
                    int v11 = row1 + ix + 1;

                    // Triangle 1 (u + v <= 1)
                    indices.Add(v00);
                    indices.Add(v10);
                    indices.Add(v01);

                    // Triangle 2 (u + v > 1)
                    indices.Add(v10);
                    indices.Add(v11);
                    indices.Add(v01);
                }
            }

            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = vertices;
            arrays[(int)Mesh.ArrayType.Normal] = normals;
            arrays[(int)Mesh.ArrayType.TexUV] = uvs;
            if (splatColors != null)
                arrays[(int)Mesh.ArrayType.Color] = splatColors;
            arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();

            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            return mesh;
        }

        /// <summary>Exactly <c>nx*nz</c> vertices on the baked grid, same (u + v &lt;= 1) split as <see cref="BakedHeightGrid.Sample"/>.</summary>
        private static ArrayMesh BuildHeightGridMesh(BakedHeightGrid grid, UnifiedMapDocument doc)
        {
            ActiveMeshCellSize = grid.Cell;
            int nx = grid.Nx;
            int nz = grid.Nz;
            var vertices = new Vector3[nx * nz];
            var normals = new Vector3[nx * nz];
            var uvs = new Vector2[nx * nz];

            for (int iz = 0; iz < nz; iz++)
            {
                for (int ix = 0; ix < nx; ix++)
                {
                    vertices[iz * nx + ix] = new Vector3(grid.X0 + ix * grid.Cell, grid.Height(ix, iz), grid.Z0 + iz * grid.Cell);
                    uvs[iz * nx + ix] = new Vector2((float)ix / (nx - 1), (float)iz / (nz - 1));
                }
            }

            for (int iz = 0; iz < nz; iz++)
            {
                int izD = Math.Max(0, iz - 1);
                int izU = Math.Min(nz - 1, iz + 1);
                for (int ix = 0; ix < nx; ix++)
                {
                    int ixL = Math.Max(0, ix - 1);
                    int ixR = Math.Min(nx - 1, ix + 1);
                    float dx = (ixR - ixL) * grid.Cell;
                    float dz = (izU - izD) * grid.Cell;
                    float slopeX = (grid.Height(ixR, iz) - grid.Height(ixL, iz)) / dx;
                    float slopeZ = (grid.Height(ix, izU) - grid.Height(ix, izD)) / dz;
                    normals[iz * nx + ix] = new Vector3(-slopeX, 1f, -slopeZ).Normalized();
                }
            }

            var splat = new Color[nx * nz];
            for (int i = 0; i < splat.Length; i++)
                splat[i] = EvaluateGridSplat(vertices[i], normals[i], doc);

            var indices = new int[(nx - 1) * (nz - 1) * 6];
            int k = 0;
            for (int iz = 0; iz < nz - 1; iz++)
            {
                for (int ix = 0; ix < nx - 1; ix++)
                {
                    int v00 = iz * nx + ix;
                    int v10 = v00 + 1;
                    int v01 = v00 + nx;
                    int v11 = v01 + 1;
                    indices[k++] = v00;
                    indices[k++] = v10;
                    indices[k++] = v01;
                    indices[k++] = v10;
                    indices[k++] = v11;
                    indices[k++] = v01;
                }
            }

            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = vertices;
            arrays[(int)Mesh.ArrayType.Normal] = normals;
            arrays[(int)Mesh.ArrayType.TexUV] = uvs;
            arrays[(int)Mesh.ArrayType.Color] = splat;
            arrays[(int)Mesh.ArrayType.Index] = indices;

            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            return mesh;
        }

        private static bool IsInsideCloverBasinCutout(float wx, float wz, UnifiedMapDocument doc)
        {
            for (int i = 0; i < doc.Structures.Count; i++)
            {
                var s = doc.Structures[i];
                if (s.Kind != "water_basin")
                    continue;
                Vector3 local = new Basis(Vector3.Up, -s.RotY) * new Vector3(wx - s.X, 0f, wz - s.Z);
                if (Mathf.Abs(local.X) < s.Size.X * 0.5f - 0.15f && Mathf.Abs(local.Z) < s.Size.Z * 0.5f - 0.15f)
                    return true;
            }
            return false;
        }

        /// <summary>
        /// Generic COLOR_0 splat for baked grids (maro_v3_terrain_splat contract): R = route trail, G = meadow,
        /// B = steep rock, A = shoreline, normalised to sum 1. Driven only by the map's routes, ground zones and slope.
        /// </summary>
        internal static Color EvaluateGridSplat(Vector3 p, Vector3 normal, UnifiedMapDocument doc)
        {
            float jitter = 0.42f * Mathf.Sin(p.X * 0.37f + p.Z * 0.29f) + 0.26f * Mathf.Cos(p.X * 0.71f - p.Z * 0.53f);

            // Low-frequency wander (wavelengths 20-70 m) so verges meander like a painted trail instead of tracking the polyline.
            float wander = 0.45f * Mathf.Sin(p.X * 0.09f + p.Z * 0.06f) + 0.30f * Mathf.Sin(p.X * 0.17f - p.Z * 0.11f + 1.3f)
                + 0.15f * Mathf.Sin(p.X * 0.29f + p.Z * 0.23f + 2.1f);
            float edge = doc.SampleRouteEdgeDistance(p.X, p.Z);
            float r = edge == float.MaxValue ? 0f : 1f - SmoothStep(-1.5f, 1.9f, edge + wander * 0.7f);

            float b = SmoothStep(0.80f, 0.62f, normal.Y);

            float a = SmoothStep(doc.WaterLevel + 0.10f, doc.WaterLevel - 0.25f, p.Y + jitter * 0.08f);
            foreach (var z in doc.GroundZones)
            {
                if (!IsShoreGround(z.GroundId))
                    continue;
                float d = z.Shape == "rect"
                    ? Mathf.Max(Mathf.Abs(p.X - z.X) - z.Width * 0.5f, Mathf.Abs(p.Z - z.Z) - z.Height * 0.5f)
                    : new Vector2(p.X - z.X, p.Z - z.Z).Length() - z.Radius;
                a = Mathf.Max(a, 0.55f * (1f - SmoothStep(-z.Feather, z.Feather, d + jitter)));
            }

            r *= 1f - b;
            a *= 1f - Mathf.Max(r, b);
            float g = Mathf.Max(0f, 1f - r - b - a);
            float sum = r + g + b + a;
            return new Color(r / sum, g / sum, b / sum, a / sum);
        }

        private static bool IsShoreGround(string groundId) =>
            groundId.Contains("shore", StringComparison.Ordinal) || groundId.Contains("bank", StringComparison.Ordinal) ||
            groundId.Contains("sand", StringComparison.Ordinal);

        private static Color EvaluateCloverTerrainSplat(float wx, float wy, float wz, Vector3 normal, UnifiedMapDocument doc)
        {
            // Organic multi-frequency jitter for feathered path/bank transitions (zero boxy grid seams)
            float jitter =
                0.42f * Mathf.Sin(wx * 0.37f + wz * 0.29f) +
                0.26f * Mathf.Cos(wx * 0.71f - wz * 0.53f) +
                0.14f * Mathf.Sin(wx * 1.23f + wz * 1.11f);

            // Channel R: Warm sunlit cobblestone highway & softer feathered gravel loop trails
            float r = 0f;
            float roadVergeSand = 0f;
            float routeDist = doc.SampleMinRouteDistance(wx, wz, out float halfW, out _, out string matchedGroundId);
            float effHalfW = matchedGroundId == "cobble_road" ? halfW * 0.88f : halfW * 0.64f;
            if (routeDist < effHalfW + 2.6f)
            {
                float isCobble = matchedGroundId == "cobble_road" ? 0.98f : 0.92f;
                float edge = routeDist + jitter * 0.58f;
                float roadMask = 1.0f - SmoothStep(effHalfW - 0.30f, effHalfW + 1.15f, edge);
                r = Mathf.Max(r, roadMask * isCobble);
                float verge = SmoothStep(effHalfW - 0.25f, effHalfW + 0.55f, edge) *
                              (1.0f - SmoothStep(effHalfW + 0.55f, effHalfW + 1.85f, edge));
                roadVergeSand = Mathf.Max(roadVergeSand, verge * 0.42f);
            }

            // L2 kiln ash workyard around (22, -6) gets warm stone/packed earth blend
            float kilnDx = Mathf.Abs(wx - 22f);
            float kilnDz = Mathf.Abs(wz + 6f);
            if (kilnDx < 10.5f && kilnDz < 9.5f)
            {
                float kx = 1.0f - SmoothStep(6.0f, 10.2f, kilnDx + jitter * 0.6f);
                float kz = 1.0f - SmoothStep(5.2f, 9.2f, kilnDz + jitter * 0.6f);
                r = Mathf.Max(r, kx * kz * 0.72f);
            }

            // Channel B: Stratified sandstone / mossy hillside rock outcrop on steep slopes (> 20 deg)
            float slopeDeg = Mathf.RadToDeg(Mathf.Acos(Mathf.Clamp(normal.Y, -1.0f, 1.0f)));
            float b = SmoothStep(17.5f, 30.0f, slopeDeg + jitter * 1.8f) * 0.90f;

            // Channel A: Wet riverbank pebbles & golden sand shore around water_basin, NW lake, & road verges
            float a = roadVergeSand;
            for (int i = 0; i < doc.Structures.Count; i++)
            {
                var s = doc.Structures[i];
                if (s.Kind != "water_basin")
                    continue;
                Vector3 loc = new Basis(Vector3.Up, -s.RotY) * new Vector3(wx - s.X, 0f, wz - s.Z);
                float ex = Mathf.Max(0f, Mathf.Abs(loc.X) - s.Size.X * 0.5f);
                float ez = Mathf.Max(0f, Mathf.Abs(loc.Z) - s.Size.Z * 0.5f);
                float rimDist = Mathf.Sqrt(ex * ex + ez * ez);
                if (rimDist < 3.4f)
                {
                    float bankMask = 1.0f - SmoothStep(0.35f, 2.95f, rimDist + jitter * 0.35f);
                    a = Mathf.Max(a, bankMask * 0.86f);
                }
            }

            // NW Great Lake shoreline (x <= -32, z <= -10 near water elevation CloverLakeY = -0.35m)
            if (wx <= -32f && wz <= -10f)
            {
                float zoneMask = SmoothStep(-32f, -44f, wx) * SmoothStep(-10f, -20f, wz);
                float shoreMask = 1.0f - SmoothStep(HuntingZoneV3Lookdev.CloverLakeY - 0.10f,
                    HuntingZoneV3Lookdev.CloverLakeY + 1.25f, wy + jitter * 0.22f);
                a = Mathf.Max(a, zoneMask * shoreMask * 0.95f);
            }

            // Channel G: Lush Genshin olive-gold meadow grass (dominant default)
            float g = Mathf.Max(0.06f, 1.0f - Mathf.Clamp(r * 0.92f + b * 0.80f + a * 0.85f, 0f, 0.94f));

            float sum = Mathf.Max(0.0001f, r + g + b + a);
            return new Color(r / sum, g / sum, b / sum, a / sum);
        }

        /// <summary>
        /// Evaluates the walkable floor altitude Y at (wx, wz).
        /// When <paramref name="currentEntityY"/> is provided (not <c>NaN</c>), resolves multi-floor 3D structures
        /// (Watchtower 1st floor vs. East Stair Ramp vs. 2nd-floor Battlement Deck, or Underground Crystal Cave Floor vs. Mountain Roof)
        /// safely so entities never teleport across floors.
        /// </summary>
        public static float SampleHeight(float wx, float wz, UnifiedMapDocument? doc = null, float currentEntityY = float.NaN)
        {
            float baseGroundY = SampleBaseTerrainHeight(wx, wz, doc);
            if (doc == null || doc.Structures.Count == 0)
                return baseGroundY;

            float bestFloorY = baseGroundY;

            for (int i = 0; i < doc.Structures.Count; i++)
            {
                var s = doc.Structures[i];
                if (s.Kind != "crystal_cave" && s.Kind != "watchtower")
                    continue;

                float r = Mathf.Max(2.5f, s.Radius);
                if (Mathf.Abs(wx - s.X) > r + 4.0f || Mathf.Abs(wz - s.Z) > r + 2.0f)
                    continue;

                float structBaseY = SampleBaseTerrainHeight(s.X, s.Z, doc);

                if (s.Kind == "crystal_cave")
                {
                    // Crystal Cave footprint: [s.X - r .. s.X + r], [s.Z - r .. s.Z + r + 1.8m entrance apron]
                    float dx = Mathf.Abs(wx - s.X);
                    float dz = wz - s.Z;
                    if (dx <= r - 0.35f && dz >= -r + 0.35f && dz <= r + 1.8f)
                    {
                        // Inside the cave tunnel: gently recessed flat crystal cavern floor at structBaseY - 0.15m
                        float caveFloorY = structBaseY - 0.15f;
                        float caveRoofY = structBaseY + s.CeilingHeight;

                        // If entity is at ground level (or entering through the portal), keep them on the flat cave floor
                        // instead of pushing them up onto any hill/mound above the cave!
                        if (float.IsNaN(currentEntityY) || currentEntityY < caveRoofY - 0.8f)
                        {
                            bestFloorY = caveFloorY;
                        }
                    }
                }
                else if (s.Kind == "watchtower") // "watchtower" (2-Story Stone Watchtower with Wide East Exterior Stair Ramp)
                {
                    float deckH = Mathf.Max(2.2f, s.UpperFloorHeight);
                    float upperDeckY = structBaseY + deckH;
                    float midFloorThresholdY = structBaseY + deckH * 0.42f;

                    // 1. Check Exterior East Stair Ramp (matches visual steps in MapChunkStreamer.SpawnStructureVolumeIntoChunk!):
                    //    Footprint X in [s.X + r - 0.25m (top at 2F edge) .. s.X + r + 3.25m (bottom on meadow ground)]
                    //    Footprint Z in [s.Z - 1.55m .. s.Z + 1.55m] (wide 3.1m stair corridor centered on s.Z)
                    float rampTopX = s.X + r - 0.25f;
                    float rampBottomX = s.X + r + 3.25f;
                    float rampSpan = rampBottomX - rampTopX;
                    const int stepCount = 18;
                    const float runnerThickness = 0.012f;
                    const float clearance = 0.002f;
                    const float bevelRatio = 0.35f;

                    bool inStairCorridor = wx >= rampTopX - 0.35f && wx <= rampBottomX + 0.45f && Mathf.Abs(wz - s.Z) <= 1.55f;
                    if (inStairCorridor)
                    {
                        float rampY;
                        if (wx >= rampBottomX + 0.45f)
                        {
                            rampY = structBaseY;
                        }
                        else if (wx > rampBottomX)
                        {
                            // Ground approach leading up to step 0
                            float enterT = (rampBottomX + 0.45f - wx) / 0.45f;
                            float enterBlend = enterT * enterT * (3f - 2f * enterT);
                            float step0Top = structBaseY + deckH * (0.5f / stepCount) + runnerThickness + clearance;
                            rampY = Mathf.Lerp(structBaseY, step0Top, enterBlend);
                        }
                        else if (wx <= rampTopX)
                        {
                            // 2nd-floor deck surface connection
                            rampY = upperDeckY;
                        }
                        else
                        {
                            // Exact stepped + smooth-beveled stair height across [rampTopX .. rampBottomX]
                            float t = (rampBottomX - wx) / rampSpan; // 0.0 at East bottom to 1.0 at West top
                            float u = t * stepCount; // 0.0 to 18.0
                            int stepIdx = Mathf.Clamp((int)Mathf.Floor(u), 0, stepCount - 1);
                            float frac = u - stepIdx; // [0.0 .. 1.0) along current step tread

                            float stepH = deckH * ((stepIdx + 0.5f) / stepCount);
                            float curTreadY = structBaseY + stepH + runnerThickness + clearance;

                            float nextTreadY;
                            if (stepIdx < stepCount - 1)
                            {
                                float nextStepH = deckH * ((stepIdx + 1.5f) / stepCount);
                                nextTreadY = structBaseY + nextStepH + runnerThickness + clearance;
                            }
                            else
                            {
                                nextTreadY = upperDeckY;
                            }

                            if (frac < 1.0f - bevelRatio)
                            {
                                rampY = curTreadY;
                            }
                            else
                            {
                                float b = (frac - (1.0f - bevelRatio)) / bevelRatio;
                                float blend = b * b * (3f - 2f * b); // Smooth cubic ease across riser boundary
                                rampY = Mathf.Lerp(curTreadY, nextTreadY, blend);
                            }
                        }

                        bestFloorY = Mathf.Max(bestFloorY, rampY);
                    }

                    // 2. Check Watchtower Interior / 2nd-Floor Battlement Deck:
                    //    Full deck footprint X in [s.X - r*1.06 .. s.X + r*1.06], Z in [s.X - r*1.06 .. s.Z + r*1.06]
                    if (Mathf.Abs(wx - s.X) <= r * 1.06f && Mathf.Abs(wz - s.Z) <= r * 1.06f)
                    {
                        bool onStairs = inStairCorridor && wx >= rampTopX;
                        if (!onStairs && !float.IsNaN(currentEntityY) && currentEntityY >= midFloorThresholdY)
                        {
                            // Entity is on the 2nd floor (or stepping off the East stair ramp onto the 2nd floor)
                            bestFloorY = Mathf.Max(bestFloorY, upperDeckY);
                        }
                        else if (!float.IsNaN(currentEntityY) && wx < rampTopX - 0.25f)
                        {
                            // Entity is walking inside the 1st-floor ground chamber under the 2nd-floor deck!
                            bestFloorY = structBaseY + 0.14f;
                        }
                    }
                }
            }

            return bestFloorY;
        }

        /// <summary>
        /// Returns true if (wx, wz, entityY) is currently inside a Cave Tunnel or on a Watchtower Stair Ramp
        /// where outer hill cliff-slope blocking should be bypassed so the player can walk smoothly inside.
        /// </summary>
        public static bool IsInsideWalkableStructureCorridor(float wx, float wz, UnifiedMapDocument? doc, float entityY = float.NaN)
        {
            if (doc == null || doc.Structures.Count == 0)
                return false;

            for (int i = 0; i < doc.Structures.Count; i++)
            {
                var s = doc.Structures[i];
                float r = Mathf.Max(2.5f, s.Radius);
                if (s.Kind == "crystal_cave")
                {
                    if (Mathf.Abs(wx - s.X) <= r - 0.35f && wz >= s.Z - r + 0.35f && wz <= s.Z + r + 1.8f)
                        return true;
                }
                else if (s.Kind == "watchtower")
                {
                    // Inside watchtower footprint or on its exterior East stair ramp [s.X - r .. s.X + r + 3.6m]
                    if (wx >= s.X - r - 0.5f && wx <= s.X + r + 3.8f && Mathf.Abs(wz - s.Z) <= r + 1.0f)
                        return true;
                }
            }
            return false;
        }

        /// <summary>
        /// Finite-difference surface normal for aligning ground rings, slope lighting, and cliff detection.
        /// </summary>
        public static Vector3 SampleNormal(float wx, float wz, UnifiedMapDocument? doc = null)
        {
            if (IsFlatTerrain(doc))
                return Vector3.Up;

            const float eps = 0.25f;
            float hL = SampleBaseTerrainHeight(wx - eps, wz, doc);
            float hR = SampleBaseTerrainHeight(wx + eps, wz, doc);
            float hD = SampleBaseTerrainHeight(wx, wz - eps, doc);
            float hU = SampleBaseTerrainHeight(wx, wz + eps, doc);
            return new Vector3(hL - hR, 2.0f * eps, hD - hU).Normalized();
        }

        /// <summary>
        /// Returns the local terrain inclination angle in degrees (0° = flat horizontal, 90° = vertical wall),
        /// taking the maximum of the exact rendered triangle face slope and the finite-difference normal slope
        /// so entities are blocked at the bottom edge of any steep cliff triangle.
        /// </summary>
        public static float SampleSlopeDegrees(float wx, float wz, UnifiedMapDocument? doc = null)
        {
            if (IsFlatTerrain(doc))
                return 0f;

            if (IsInsideWalkableStructureCorridor(wx, wz, doc))
                return 12.0f;

            Vector3 normal = SampleNormal(wx, wz, doc);
            float normalSlopeDeg = Mathf.RadToDeg(Mathf.Acos(Mathf.Clamp(normal.Y, -1.0f, 1.0f)));

            BakedHeightGrid? grid = doc?.HeightGrid;
            float step = grid?.Cell ?? Mathf.Max(0.5f, ActiveMeshCellSize);
            float ox = grid?.X0 ?? 0f;
            float oz = grid?.Z0 ?? 0f;
            float gx = (wx - ox) / step;
            float gz = (wz - oz) / step;
            float ix = Mathf.Floor(gx);
            float iz = Mathf.Floor(gz);
            float u = gx - ix;
            float v = gz - iz;
            float x0 = ox + ix * step;
            float x1 = x0 + step;
            float z0 = oz + iz * step;
            float z1 = z0 + step;

            float y10 = SampleAnalyticalTerrainHeight(x1, z0, doc);
            float y01 = SampleAnalyticalTerrainHeight(x0, z1, doc);
            float dydx, dydz;
            if (u + v <= 1.0f)
            {
                float y00 = SampleAnalyticalTerrainHeight(x0, z0, doc);
                dydx = (y10 - y00) / step;
                dydz = (y01 - y00) / step;
            }
            else
            {
                float y11 = SampleAnalyticalTerrainHeight(x1, z1, doc);
                dydx = (y11 - y01) / step;
                dydz = (y11 - y10) / step;
            }

            float triSlopeDeg = Mathf.RadToDeg(Mathf.Atan(Mathf.Sqrt(dydx * dydx + dydz * dydz)));
            return Mathf.Max(normalSlopeDeg, triSlopeDeg);
        }

        /// <summary>
        /// Returns true if an entity can walk onto (wx, wz) without hitting a sheer cliff wall (&gt; 35°).
        /// </summary>
        public static bool IsWalkableSlope(float wx, float wz, UnifiedMapDocument? doc = null)
        {
            if (IsFlatTerrain(doc))
                return true;

            if (doc != null && doc.HeightTerraces.Count > 0 && !IsInsideWalkableStructureCorridor(wx, wz, doc))
            {
                for (int i = 0; i < doc.HeightTerraces.Count; i++)
                {
                    var t = doc.HeightTerraces[i];
                    if (!IsSheerCliffTerrace(t))
                        continue;

                    float dx = wx - t.X;
                    float dz = wz - t.Z;
                    if (dx * dx + dz * dz < (t.Radius + 0.35f) * (t.Radius + 0.35f))
                        return false;
                }
            }
            return SampleSlopeDegrees(wx, wz, doc) <= MaxWalkableSlopeDeg;
        }

        /// <summary>
        /// Pushes any 2D server entity position (mob/bot) out of sheer cliff mesas so server entities
        /// never appear halfway up an impassable rock cliff wall.
        /// </summary>
        public static Vector2 ClampToWalkableTerrain(float wx, float wz, UnifiedMapDocument? doc)
        {
            if (IsFlatTerrain(doc))
                return new Vector2(wx, wz);

            if (doc == null || doc.HeightTerraces.Count == 0)
                return new Vector2(wx, wz);

            float rx = wx;
            float rz = wz;
            for (int i = 0; i < doc.HeightTerraces.Count; i++)
            {
                var t = doc.HeightTerraces[i];
                if (!IsSheerCliffTerrace(t))
                    continue;

                float dx = rx - t.X;
                float dz = rz - t.Z;
                float distSq = dx * dx + dz * dz;
                float minRadius = t.Radius + 0.45f;
                if (distSq < minRadius * minRadius)
                {
                    float dist = Mathf.Sqrt(distSq);
                    if (dist > 0.001f)
                    {
                        rx = t.X + (dx / dist) * minRadius;
                        rz = t.Z + (dz / dist) * minRadius;
                    }
                    else
                    {
                        rx = t.X + minRadius;
                    }
                }
            }
            return new Vector2(rx, rz);
        }

        /// <summary>Highest step a walker climbs onto a walkable surface in one move (stair riser cap 0.24 m plus margin).</summary>
        public const float MaxStepUpM = 0.45f;

        /// <summary>
        /// Ground height for a walker: the top <see cref="HuntingZoneSceneLoader.WalkableSurfaceLayer"/> collider under (x, z)
        /// reachable from <paramref name="currentY"/> (within <see cref="MaxStepUpM"/>), else <see cref="SampleHeight"/>.
        /// NaN <paramref name="currentY"/> takes the highest walkable surface. Null <paramref name="world"/> means terrain only.
        /// </summary>
        public static float SampleWalkableHeight(float x, float z, UnifiedMapDocument? doc, World3D? world, float currentY = float.NaN)
        {
            float terrain = SampleHeight(x, z, doc, currentY);
            if (doc != null && doc.WalkableSurfaces.Count > 0)
                return TryAnalyticWalkableSurface(x, z, doc, out float surfaceY) ? MathF.Max(terrain, surfaceY) : terrain;
            return WalkableSurfaceHit(x, z, terrain, world, currentY) is { } hit ? Mathf.Max(terrain, hit) : terrain;
        }

        /// <summary>
        /// Baked analytic floor at (x, z): the first <see cref="UnifiedMapDocument.WalkableSurfaces"/> rect holding the point
        /// (half-open), flat at <c>yHigh</c> or stepped by 0.20 m risers. Same f32 expression order as server-rs
        /// <c>WalkableSurface::surface_y</c>; the golden replay in <see cref="TerrainWalkableParity"/> pins it.
        /// </summary>
        public static bool TryAnalyticWalkableSurface(float x, float z, UnifiedMapDocument? doc, out float surfaceY)
        {
            surfaceY = 0f;
            if (doc == null)
                return false;
            foreach (var s in doc.WalkableSurfaces)
            {
                var r = s.Rect;
                if (!(r.MinX <= x && x < r.MaxX && r.MinZ <= z && z < r.MaxZ))
                    continue;
                if (s.Profile == "flat")
                {
                    surfaceY = s.YHigh;
                    return true;
                }
                if (s.Profile != "steps")
                    throw new InvalidOperationException($"walkableSurface '{s.Id}' has unvalidated profile '{s.Profile}'");
                float t = s.Ascend switch
                {
                    "+X" => (x - r.MinX) / (r.MaxX - r.MinX),
                    "-X" => (r.MaxX - x) / (r.MaxX - r.MinX),
                    "+Z" => (z - r.MinZ) / (r.MaxZ - r.MinZ),
                    "-Z" => (r.MaxZ - z) / (r.MaxZ - r.MinZ),
                    _ => throw new InvalidOperationException($"walkableSurface '{s.Id}' has unvalidated ascend '{s.Ascend}'"),
                };
                int step = Math.Clamp((int)MathF.Floor(t * (float)s.Risers), 0, Math.Max(s.Risers - 1, 0));
                surfaceY = s.YLow + (float)(step + 1) * 0.20f;
                return true;
            }
            return false;
        }

        /// <summary>Top of the highest <see cref="HuntingZoneSceneLoader.WalkableSurfaceLayer"/> collider at (x, z) a walker at <paramref name="currentY"/> can step onto.</summary>
        private static float? WalkableSurfaceHit(float x, float z, float terrainY, World3D? world, float currentY)
        {
            if (world?.DirectSpaceState is not { } space)
                return null;
            float fromY = float.IsNaN(currentY) ? terrainY + 100f : currentY + MaxStepUpM;
            var query = PhysicsRayQueryParameters3D.Create(new Vector3(x, fromY, z), new Vector3(x, Mathf.Min(fromY, terrainY) - 1f, z),
                HuntingZoneSceneLoader.WalkableSurfaceLayer);
            Godot.Collections.Dictionary hit = space.IntersectRay(query);
            return hit.Count == 0 ? null : hit["position"].AsVector3().Y;
        }

        /// <summary>
        /// One locomotion step: obstacle grid collision, then walkable-surface grounding (which bypasses the terrain
        /// steep-slope block where a bridge deck or stair carries the walker), else <see cref="ResolveSteepSlopeMove"/>.
        /// </summary>
        public static Vector2 ResolveWalkableMove(float curX, float curZ, float nextX, float nextZ, UnifiedMapDocument? doc,
            World3D? world, float curY, out float groundY)
        {
            Vector2 next = doc?.ResolveObstacleCollision(curX, curZ, nextX, nextZ, 0.26f, curY) ?? new Vector2(nextX, nextZ);
            float terrain = SampleHeight(next.X, next.Y, doc, curY);
            bool analytic = doc != null && doc.WalkableSurfaces.Count > 0;
            if (analytic && TryAnalyticWalkableSurface(next.X, next.Y, doc, out float surfaceY))
            {
                groundY = MathF.Max(terrain, surfaceY);
                return next;
            }
            // A surface buried under terrain (bank rising over an abutment) must not unlock the slope and cliff guards.
            if (!analytic && WalkableSurfaceHit(next.X, next.Y, terrain, world, curY) is { } deck && deck >= terrain - 0.05f)
            {
                groundY = Mathf.Max(terrain, deck);
                return next;
            }
            Vector2 r = ResolveSteepSlopeMove(curX, curZ, nextX, nextZ, doc, out _, out _, curY);
            groundY = SampleWalkableHeight(r.X, r.Y, doc, world, curY);
            return r;
        }

        /// <summary>
        /// Evaluates a horizontal movement step from (curX, curZ) to (nextX, nextZ) with multi-floor height awareness:
        /// 1. Resolves O(1) Height-Aware Spatial Hash Grid solid prop &amp; cave/tower wall collisions.
        /// 2. Enforces circular cliff-base barrier around sheer cliff mesas so entities slide smoothly around the base
        ///    and never climb onto grey cliff rock faces.
        /// 3. If the destination hits any outdoor steep cliff wall (&gt; 35°), projects the movement vector onto the 2D cliff
        ///    contour tangent without allowing upward creep.
        /// </summary>
        public static Vector2 ResolveSteepSlopeMove(
            float curX,
            float curZ,
            float nextX,
            float nextZ,
            UnifiedMapDocument? doc,
            out bool blockedByCliff,
            out float slopeDeg,
            float currentEntityY = float.NaN)
        {
            if (doc != null)
            {
                Vector2 afterObs = doc.ResolveObstacleCollision(curX, curZ, nextX, nextZ, 0.26f, currentEntityY);
                nextX = afterObs.X;
                nextZ = afterObs.Y;
            }

            blockedByCliff = false;
            if (IsFlatTerrain(doc))
            {
                slopeDeg = 0f;
                return new Vector2(nextX, nextZ);
            }

            // Enforce circular perimeter barrier at the foot of any sheer cliff mesa (e.g. northwest_sheer_cliff_mesa)
            if (doc != null && doc.HeightTerraces.Count > 0 && !IsInsideWalkableStructureCorridor(nextX, nextZ, doc, currentEntityY))
            {
                for (int i = 0; i < doc.HeightTerraces.Count; i++)
                {
                    var t = doc.HeightTerraces[i];
                    if (!IsSheerCliffTerrace(t))
                        continue;

                    float dx = nextX - t.X;
                    float dz = nextZ - t.Z;
                    float distSq = dx * dx + dz * dz;
                    float cliffFootRadius = t.Radius + 0.35f;
                    if (distSq < cliffFootRadius * cliffFootRadius)
                    {
                        blockedByCliff = true;
                        float dist = Mathf.Sqrt(distSq);
                        if (dist > 0.001f)
                        {
                            nextX = t.X + (dx / dist) * cliffFootRadius;
                            nextZ = t.Z + (dz / dist) * cliffFootRadius;
                        }
                        else
                        {
                            nextX = curX;
                            nextZ = curZ;
                        }
                    }
                }
            }

            slopeDeg = SampleSlopeDegrees(nextX, nextZ, doc);

            if (slopeDeg <= MaxWalkableSlopeDeg)
            {
                return new Vector2(nextX, nextZ);
            }

            float curY = SampleBaseTerrainHeight(curX, curZ, doc);
            float nextY = SampleBaseTerrainHeight(nextX, nextZ, doc);
            float curSlope = SampleSlopeDegrees(curX, curZ, doc);

            // If already on a steep slope, only allow stepping downhill to exit the cliff
            if (curSlope > MaxWalkableSlopeDeg && nextY < curY - 0.005f)
            {
                return new Vector2(nextX, nextZ);
            }

            blockedByCliff = true;

            const float eps = 0.25f;
            float gx = SampleBaseTerrainHeight(nextX + eps, nextZ, doc) - SampleBaseTerrainHeight(nextX - eps, nextZ, doc);
            float gz = SampleBaseTerrainHeight(nextX, nextZ + eps, doc) - SampleBaseTerrainHeight(nextX, nextZ - eps, doc);
            float gradLen = Mathf.Sqrt(gx * gx + gz * gz);

            if (gradLen > 1e-4f)
            {
                float tx = -gz / gradLen;
                float tz = gx / gradLen;
                float moveX = nextX - curX;
                float moveZ = nextZ - curZ;
                float dot = moveX * tx + moveZ * tz;
                float slideX = curX + tx * dot * 0.75f;
                float slideZ = curZ + tz * dot * 0.75f;

                if (SampleSlopeDegrees(slideX, slideZ, doc) <= MaxWalkableSlopeDeg &&
                    SampleBaseTerrainHeight(slideX, slideZ, doc) <= curY + 0.04f)
                {
                    return new Vector2(slideX, slideZ);
                }
            }

            return new Vector2(curX, curZ);
        }

        private static float SmoothStep(float edge0, float edge1, float x)
        {
            if (Mathf.IsEqualApprox(edge0, edge1))
                return x >= edge1 ? 1f : 0f;
            float t = Mathf.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
            return t * t * (3.0f - 2.0f * t);
        }
    }
}
