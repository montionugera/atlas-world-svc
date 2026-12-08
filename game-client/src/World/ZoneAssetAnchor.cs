using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Scene-first zone placeholder: <see cref="HuntingZoneSceneLoader"/> hydrates it with the manifest asset
    /// <see cref="ManifestId"/> at load time, so authored <c>.tscn</c> files never reference <c>res://studio-cache/</c>.
    /// </summary>
    [GlobalClass]
    public partial class ZoneAssetAnchor : Marker3D
    {
        [Export] public string ManifestId { get; set; } = "";
        [Export] public float UniformScale { get; set; } = 1f;
        [Export] public bool SnapToTerrain { get; set; } = true;
        [Export] public float TerrainOffsetY { get; set; }
        [Export] public bool ApplyPbrCalibration { get; set; }

        /// <summary>"" = no collider, "box" or "cylinder" sized from the hydrated visual AABB.</summary>
        [Export] public string ColliderShape { get; set; } = "";
    }
}
