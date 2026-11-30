#nullable enable
namespace AtlasWorld.Client.World
{
    public sealed record TownComfort
    {
        public static readonly TownComfort Default = new();

        public float MouseYawRadPerPx { get; init; } = 0.0035f;
        public float MousePitchRadPerPx { get; init; } = 0.0028f;
        public float MaxYawDegPerS { get; init; } = 120f;
        public float MaxPitchDegPerS { get; init; } = 60f;
        public float YawAccelDegPerS2 { get; init; } = 480f;
        public float PitchAccelDegPerS2 { get; init; } = 240f;
        public float MaxOrbitLeadDeg { get; init; } = 40f;
        public float FollowOmegaPerS { get; init; } = 14f;
        public float WheelStepM { get; init; } = 0.5f;
        public float ZoomRateMps { get; init; } = 3f;
        public float PullInRateMps { get; init; } = 5f;
        public float ReturnRateMps { get; init; } = 3f;
        public float CameraGroundClearanceM { get; init; } = 0.5f;
        public float FadeMarginM { get; init; } = 2.5f;
        public float FadeCoreM { get; init; } = 0.3f;
        public float FadeMinAlpha { get; init; } = 0.2f;
        public float FadeRatePerS { get; init; } = 2.5f;
        public float CutS { get; init; } = 0.2f;
        public float CutJumpM { get; init; } = 3f;
    }
}
