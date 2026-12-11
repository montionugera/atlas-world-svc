using System;
using System.Globalization;
using System.IO;
using System.Text.Json;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Replays the server-rs walkable golden CSV (<c>wx,wz,y,on_surface</c>) through
    /// <see cref="TerrainElevation.SampleWalkableHeight"/> and <see cref="TerrainElevation.TryAnalyticWalkableSurface"/>.
    /// </summary>
    public static class TerrainWalkableParity
    {
        public const string FixtureRelPath = "server-rs/tests/fixtures/walkable_v1_micro.json";
        public const string GoldenRelPath = "server-rs/tests/fixtures/walkable_v1_parity.golden.csv";

        public static (int Points, float MaxAbsDiff, int FlagMismatches) Run(string mapJsonPath, string goldenCsvPath)
        {
            var doc = JsonSerializer.Deserialize<UnifiedMapDocument>(File.ReadAllText(mapJsonPath))
                ?? throw new InvalidDataException($"map fixture deserialized to null: {mapJsonPath}");
            doc.ValidateMapKit();
            doc.LoadDeclaredHeightGrid();
            if (doc.HeightGrid == null || doc.WalkableSurfaces.Count == 0)
                throw new InvalidDataException($"map fixture needs a heightmap and walkableSurfaces: {mapJsonPath}");

            string[] lines = File.ReadAllLines(goldenCsvPath);
            if (lines.Length == 0 || lines[0].Trim() != "wx,wz,y,on_surface")
                throw new InvalidDataException($"golden CSV header must be 'wx,wz,y,on_surface': {goldenCsvPath}");

            int points = 0;
            int flagMismatches = 0;
            float maxAbsDiff = 0f;
            for (int i = 1; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.Length == 0)
                    continue;
                string[] cols = line.Split(',');
                if (cols.Length != 4)
                    throw new InvalidDataException($"golden CSV line {i + 1} needs 4 columns: '{line}'");
                float wx = float.Parse(cols[0], NumberStyles.Float, CultureInfo.InvariantCulture);
                float wz = float.Parse(cols[1], NumberStyles.Float, CultureInfo.InvariantCulture);
                float y = float.Parse(cols[2], NumberStyles.Float, CultureInfo.InvariantCulture);
                bool onSurface = cols[3] switch
                {
                    "1" => true,
                    "0" => false,
                    _ => throw new InvalidDataException($"golden CSV line {i + 1} on_surface must be 1 or 0: '{line}'"),
                };
                float diff = MathF.Abs(TerrainElevation.SampleWalkableHeight(wx, wz, doc, null) - y);
                if (!(diff <= maxAbsDiff))
                    maxAbsDiff = diff;
                if (TerrainElevation.TryAnalyticWalkableSurface(wx, wz, doc, out _) != onSurface)
                    flagMismatches++;
                points++;
            }
            return (points, maxAbsDiff, flagMismatches);
        }
    }
}
