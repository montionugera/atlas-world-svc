using System;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Reusable biome look bundle (<c>res://assets/biomes/&lt;biomeId&gt;/biome_&lt;biomeId&gt;.tres</c>): atmosphere, sun,
    /// terrain splat, grass carpet and foliage shading. Maps opt in with <c>"biomeId"</c>; no per-zone code.
    /// </summary>
    [GlobalClass]
    public partial class BiomeKit : Resource
    {
        [Export] public Godot.Environment? Environment { get; set; }
        [Export] public Vector3 SunRotationDegrees { get; set; } = new(-32f, 44f, 0f);
        [Export] public Color SunColor { get; set; } = Colors.White;
        [Export] public float SunEnergy { get; set; } = 1f;
        [Export] public float SunShadowOpacity { get; set; } = 0.78f;
        [Export] public float SunShadowBlur { get; set; } = 1.35f;
        [Export] public float SunShadowMaxDistance { get; set; } = 110f;

        [Export] public ShaderMaterial? TerrainMaterial { get; set; }
        [Export] public ShaderMaterial? GrassMaterial { get; set; }
        [Export] public ShaderMaterial? FoliageMaterial { get; set; }

        /// <summary>Exact asset id (<c>res://…glb</c> or <c>res://…glb#Node</c>) to its own foliage material; wins over the prefixes.</summary>
        [Export] public Godot.Collections.Dictionary<string, ShaderMaterial> FoliageMaterialsById { get; set; } = new();

        /// <summary>Ground dressing (clover, daisies, grass clumps) the loader scatters in patches over open meadow.</summary>
        [Export] public string[] ScatterAssetIds { get; set; } = Array.Empty<string>();

        [Export] public float ScatterPerSquareMetre { get; set; }

        /// <summary>Manifest id prefixes whose leaf surfaces take <see cref="FoliageMaterial"/>.</summary>
        [Export] public string[] FoliageManifestPrefixes { get; set; } = Array.Empty<string>();

        [Export] public float GrassTuftsPerSquareMetre { get; set; } = 1.2f;
        [Export] public float GrassCarpetHalfExtent { get; set; } = 72f;

        public const string BiomeRoot = "res://assets/biomes/";

        /// <summary><c>hearthbloom_meadow</c> and <c>biome_hearthbloom_meadow</c> both map to one path (no double prefix).</summary>
        public static string ResourcePathFor(string biomeId)
        {
            string id = biomeId.Trim();
            if (id.StartsWith("biome_", StringComparison.Ordinal))
                id = id["biome_".Length..];
            return $"{BiomeRoot}{id}/biome_{id}.tres";
        }

        /// <summary>The kit for <paramref name="biomeId"/>, or null (with a warning) when none is authored; ZoneShowcaseCapture fails on that.</summary>
        public static BiomeKit? Load(string biomeId)
        {
            string path = ResourcePathFor(biomeId);
            BiomeKit? kit = ResourceLoader.Exists(path) ? GD.Load<BiomeKit>(path) : null;
            if (kit == null)
                GD.PushWarning($"biomeId '{biomeId}' has no BiomeKit at {path}; zone loads without biome look-dev");
            return kit;
        }

        public ShaderMaterial? FoliageMaterialFor(string id)
        {
            if (FoliageMaterialsById.TryGetValue(id, out ShaderMaterial? exact) || FoliageMaterialsById.TryGetValue(id.Split('#')[0], out exact))
                return exact;
            return IsFoliage(id) ? FoliageMaterial : null;
        }

        public bool IsFoliage(string manifestId)
        {
            foreach (string prefix in FoliageManifestPrefixes)
            {
                if (manifestId.StartsWith(prefix, StringComparison.Ordinal))
                    return true;
            }
            return false;
        }
    }
}
