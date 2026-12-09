using System;
using System.Globalization;
using System.IO;

namespace AtlasWorld.Client.World
{
    /// <summary>Replays the server-rs ALHG golden CSV (<c>wx,wz,y</c>) through <see cref="BakedHeightGrid.Sample"/>.</summary>
    public static class BakedHeightGridParity
    {
        public const string FixtureRelPath = "server-rs/tests/fixtures/alhg_v1_parity.height.bin";
        public const string GoldenRelPath = "server-rs/tests/fixtures/alhg_v1_parity.golden.csv";

        public static (int Points, float MaxAbsDiff) Run(string heightBinPath, string goldenCsvPath)
        {
            var grid = BakedHeightGrid.Load(heightBinPath);
            string[] lines = File.ReadAllLines(goldenCsvPath);
            if (lines.Length == 0 || lines[0].Trim() != "wx,wz,y")
                throw new InvalidDataException($"golden CSV header must be 'wx,wz,y': {goldenCsvPath}");

            int points = 0;
            float maxAbsDiff = 0f;
            for (int i = 1; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.Length == 0)
                    continue;
                string[] cols = line.Split(',');
                if (cols.Length != 3)
                    throw new InvalidDataException($"golden CSV line {i + 1} needs 3 columns: '{line}'");
                float wx = float.Parse(cols[0], NumberStyles.Float, CultureInfo.InvariantCulture);
                float wz = float.Parse(cols[1], NumberStyles.Float, CultureInfo.InvariantCulture);
                float y = float.Parse(cols[2], NumberStyles.Float, CultureInfo.InvariantCulture);
                float diff = MathF.Abs(grid.Sample(wx, wz) - y);
                if (!(diff <= maxAbsDiff))
                    maxAbsDiff = diff;
                points++;
            }
            return (points, maxAbsDiff);
        }
    }
}
