using System;
using System.Buffers.Binary;
using System.IO;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// ALHG v1 baked heightgrid shared with server-rs (<c>content/maps/&lt;zone&gt;.height.bin</c>).
    /// Parsing and sampling mirror <c>server-rs/src/content/map.rs</c> op for op so both sides agree within 0.001 m.
    /// </summary>
    public sealed class BakedHeightGrid
    {
        public const int HeaderBytes = 28;
        public const ushort SupportedVersion = 1;

        private readonly float[] _heights;

        public float X0 { get; }
        public float Z0 { get; }
        public float Cell { get; }
        public int Nx { get; }
        public int Nz { get; }

        public BakedHeightGrid(float x0, float z0, float cell, int nx, int nz, float[] heights)
        {
            if (!float.IsFinite(x0) || !float.IsFinite(z0))
                throw new InvalidDataException($"ALHG origin must be finite (x0={x0}, z0={z0})");
            if (!float.IsFinite(cell) || cell <= 0f)
                throw new InvalidDataException($"ALHG cell must be finite and > 0 (cell={cell})");
            if (nx < 2 || nz < 2)
                throw new InvalidDataException($"ALHG grid must be at least 2x2 (nx={nx}, nz={nz})");
            if (heights == null || heights.LongLength != (long)nx * nz)
                throw new InvalidDataException($"ALHG expects {(long)nx * nz} heights, got {heights?.LongLength ?? 0}");
            for (int i = 0; i < heights.Length; i++)
            {
                if (!float.IsFinite(heights[i]))
                    throw new InvalidDataException($"ALHG height[{i}] is not finite ({heights[i]})");
            }

            X0 = x0;
            Z0 = z0;
            Cell = cell;
            Nx = nx;
            Nz = nz;
            _heights = heights;
        }

        public float Height(int ix, int iz) => _heights[iz * Nx + ix];

        public static BakedHeightGrid Load(string absPath) => Parse(File.ReadAllBytes(absPath));

        public static BakedHeightGrid Parse(ReadOnlySpan<byte> bytes)
        {
            if (bytes.Length < HeaderBytes)
                throw new InvalidDataException($"ALHG truncated header ({bytes.Length} < {HeaderBytes} bytes)");
            if (bytes[0] != (byte)'A' || bytes[1] != (byte)'L' || bytes[2] != (byte)'H' || bytes[3] != (byte)'G')
                throw new InvalidDataException("ALHG bad magic (expected \"ALHG\")");
            ushort version = BinaryPrimitives.ReadUInt16LittleEndian(bytes.Slice(4, 2));
            if (version != SupportedVersion)
                throw new InvalidDataException($"ALHG unsupported version {version} (expected {SupportedVersion})");
            ushort flags = BinaryPrimitives.ReadUInt16LittleEndian(bytes.Slice(6, 2));
            if (flags != 0)
                throw new InvalidDataException($"ALHG unsupported flags {flags} (expected 0)");

            float x0 = BinaryPrimitives.ReadSingleLittleEndian(bytes.Slice(8, 4));
            float z0 = BinaryPrimitives.ReadSingleLittleEndian(bytes.Slice(12, 4));
            float cell = BinaryPrimitives.ReadSingleLittleEndian(bytes.Slice(16, 4));
            uint nx = BinaryPrimitives.ReadUInt32LittleEndian(bytes.Slice(20, 4));
            uint nz = BinaryPrimitives.ReadUInt32LittleEndian(bytes.Slice(24, 4));
            if (nx < 2 || nz < 2)
                throw new InvalidDataException($"ALHG grid must be at least 2x2 (nx={nx}, nz={nz})");

            long expected = HeaderBytes + 4L * nx * nz;
            if (bytes.Length != expected)
                throw new InvalidDataException($"ALHG byte length {bytes.Length} != expected {expected} for {nx}x{nz}");

            var heights = new float[(int)(nx * nz)];
            for (int i = 0; i < heights.Length; i++)
                heights[i] = BinaryPrimitives.ReadSingleLittleEndian(bytes.Slice(HeaderBytes + i * 4, 4));

            return new BakedHeightGrid(x0, z0, cell, (int)nx, (int)nz, heights);
        }

        public float Sample(float wx, float wz)
        {
            // Rust's saturating NaN cast also yields NaN here; C#'s (int)NaN would index out of range.
            if (float.IsNaN(wx) || float.IsNaN(wz))
                return float.NaN;
            float fx = Math.Clamp((wx - X0) / Cell, 0f, (float)(Nx - 1));
            float fz = Math.Clamp((wz - Z0) / Cell, 0f, (float)(Nz - 1));
            int ix = Math.Min((int)MathF.Floor(fx), Nx - 2);
            int iz = Math.Min((int)MathF.Floor(fz), Nz - 2);
            float u = fx - ix;
            float v = fz - iz;

            float h00 = _heights[iz * Nx + ix];
            float h10 = _heights[iz * Nx + ix + 1];
            float h01 = _heights[(iz + 1) * Nx + ix];
            float h11 = _heights[(iz + 1) * Nx + ix + 1];

            if (u + v <= 1f)
                return h00 + u * (h10 - h00) + v * (h01 - h00);
            return h11 + (1f - u) * (h01 - h11) + (1f - v) * (h10 - h11);
        }
    }
}
