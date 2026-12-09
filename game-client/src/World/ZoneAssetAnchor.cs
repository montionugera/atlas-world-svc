using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Scene-first zone placeholder: <see cref="HuntingZoneSceneLoader"/> hydrates it with the manifest asset
    /// <see cref="ManifestId"/> at load time, so authored <c>.tscn</c> files never reference <c>res://studio-cache/</c>.
    /// A committed kit GLB may be named directly as <c>res://…glb</c>, batched anchors also as <c>res://…glb#NodeName</c>.
    /// </summary>
    [GlobalClass]
    public partial class ZoneAssetAnchor : Marker3D
    {
        [Export] public string ManifestId { get; set; } = "";
        [Export] public float UniformScale { get; set; } = 1f;
        [Export] public bool SnapToTerrain { get; set; } = true;
        [Export] public float TerrainOffsetY { get; set; }
        [Export] public bool ApplyPbrCalibration { get; set; }

        /// <summary>True folds this copy into a shared MultiMesh (kit skirts, rocks, groves); hero landmarks stay false.</summary>
        [Export] public bool Batch { get; set; }

        /// <summary>Per-instance colour a batched copy multiplies into its material (foliage tint variation).</summary>
        [Export] public Color Tint { get; set; } = Colors.White;

        /// <summary>"" = no collider, "box" or "cylinder" sized from the hydrated visual AABB.</summary>
        [Export] public string ColliderShape { get; set; } = "";

        /// <summary>Child node of the hydrated visual that spins around its own local Z (windmill rotors); "" = none.</summary>
        [Export] public string SpinChildName { get; set; } = "";

        [Export] public float SpinRadPerSec { get; set; }
    }
}
