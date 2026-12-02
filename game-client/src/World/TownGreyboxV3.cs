#nullable enable
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace AtlasWorld.Client.World
{
    public sealed partial class TownGreyboxV3 : Node3D
    {
        private const string Tag = "[TownGreyboxV3]";
        private const uint WalkMask = 1u;
        private const float PlayerCapsuleHeightM = 0.94f;
        private const float GravityMps2 = 20.0f;
        private const float StallRecoverS = 0.3f;
        private const float MaxAirborneS = 1.4f;
        private const float VoidRecoverS = 0.25f;
        private const float RecoverInsetM = 1.0f;
        private const float TrailStepM = 0.25f;
        private const int TrailPoints = 12;

        [Export] public string Title { get; set; } = "Maro Bell v3 slice";

        private TownWalkRig _rig = null!;
        private Aabb? _recovery;
        private Vector3 _lastFloor;
        private Vector3 _spawn;
        private float _stalledS;
        private float _airborneS;
        private float _overVoidS;
        private readonly List<Vector3> _trail = new();
        private bool _recoveredSinceFloor;
        private List<Marker3D> _teleports = new();

        public override void _Ready()
        {
            Node3D geometry = GetNode<Node3D>("Geometry");
            Marker3D spawn = geometry.GetNode<Marker3D>("spawn");
            _rig = new TownWalkRig(this, spawn.GlobalPosition, WalkMask, PlayerCapsuleHeightM, cameraCollision: true);
            var view = new EntityView(EntityKind.Player, PipelineCharVerify.MaroGirlKey);
            foreach (Node label in view.Root.FindChildren("*", nameof(Label3D), true, false))
                ((Label3D)label).Visible = false;
            _rig.AttachView(view, spawn.RotationDegrees.Y);
            _rig.CameraFadeMode = TownWalkRig.FadeModes.Proximity;
            _rig.SnapOrbit(spawn.Rotation.Y + Mathf.Pi);
            _spawn = _lastFloor = spawn.GlobalPosition;

            if (geometry.GetNodeOrNull<Area3D>("recovery") is Area3D area
                && area.GetNodeOrNull<CollisionShape3D>("shape")?.Shape is BoxShape3D box)
                _recovery = new Aabb(area.GlobalPosition - box.Size * 0.5f, box.Size);
            _teleports = geometry.GetChildren().OfType<Marker3D>().Where(m => m.Name.ToString().StartsWith("teleport_")).ToList();

            string modeTag = GetNodeOrNull("Finish") != null ? "" : " GREY BOX";
            _rig.AddCameraAndHud(this, $"{Title}{modeTag} | WASD Move | Shift Sprint | Space Jump | Drag Orbit | Wheel Zoom | 1-{_teleports.Count} Teleport | Esc Quit");
            GD.Print($"{Tag} {Title} grey box ready: plan {geometry.GetMeta("plan_sha", "?")}, recovery={(_recovery.HasValue ? "on" : "MISSING")}, teleports={_teleports.Count}. WASD walk, Shift sprint, Space jump, Drag orbit, Esc quit.");
        }

        public bool CameraPullIn { get => _rig.CameraPullIn; set => _rig.CameraPullIn = value; }

        public string CameraFade
        {
            get => _rig.CameraFadeMode.ToString().ToLowerInvariant();
            set => _rig.CameraFadeMode = System.Enum.Parse<TownWalkRig.FadeModes>(value, true);
        }

        public Godot.Collections.Dictionary<string, float> FadingAlphas() => _rig.FadingAlphas();

        public bool ComfortOrbitCap { get => _rig.OrbitCap; set => _rig.OrbitCap = value; }

        public bool ComfortDistanceSmooth { get => _rig.DistanceSmoothing; set => _rig.DistanceSmoothing = value; }

        public Godot.Collections.Dictionary<string, float> ComfortLimits() => _rig.ComfortLimits();

        public void FeedInput(InputEvent @event) => _Input(@event);

        public void StepCamera(float dt) => _rig.FollowAfterMove(dt);

        public Vector2 CameraAngles() => _rig.CameraAngles();

        public float CameraReach() => _rig.CameraReach();

        public Vector3 CameraFocus() => _rig.CameraFocus();

        public float CutAlpha() => _rig.CutAlpha();

        public int TeleportCount() => _teleports.Count;

        public Vector3 CameraRequestedAt(Vector3 feet, float yaw) => _rig.CameraRequestedAt(feet, yaw);

        public Vector3 CameraPosition() => _rig.Cam!.GlobalPosition;

        public void SettleCamera(float yaw, int frames, float dt)
        {
            _rig.SnapOrbit(yaw);
            _rig.ResetCameraReach();
            for (int i = 0; i < frames; i++) _rig.FollowAfterMove(dt);
        }

        public Vector3 HeadAt(Vector3 feet) => TownWalkRig.HeadAt(feet);

        public Vector3 CameraTargetAt(Vector3 feet, float yaw) => _rig.CameraTarget(feet, yaw);

        public void MovePlayerWithStepUp(Vector3 desiredHorizVel, float dt, bool allowJump)
        {
            float yBefore = _rig.Body.GlobalPosition.Y;
            float askedDescent = -(_rig.Body.Velocity.Y - GravityMps2 * dt) * dt;
            _rig.MoveWithStepUp(desiredHorizVel, dt, allowJump);
            Vector3 p = _rig.Body.GlobalPosition;
            if (_rig.Body.IsOnFloor())
            {
                _stalledS = _airborneS = _overVoidS = 0f;
                if (!HasFloorBelow(p, 0.4f)) return;
                _lastFloor = p;
                _recoveredSinceFloor = false;
                if (_trail.Count > 0 && _trail[^1].DistanceTo(p) < TrailStepM) return;
                _trail.Add(p);
                if (_trail.Count > TrailPoints) _trail.RemoveAt(0);
                return;
            }
            if (_recovery is not Aabb volume) return;
            _airborneS += dt;
            _overVoidS = HasFloorBelow(p, p.Y - volume.End.Y) ? 0f : _overVoidS + dt;
            bool stalled = askedDescent > 0f && yBefore - p.Y < askedDescent * 0.5f;
            _stalledS = stalled ? _stalledS + dt : 0f;
            if (volume.HasPoint(p) || _stalledS > StallRecoverS || _airborneS > MaxAirborneS || _overVoidS > VoidRecoverS) Recover();
        }

        private void Recover()
        {
            int inset = _trail.FindLastIndex(q => q.DistanceTo(_lastFloor) >= RecoverInsetM);
            Vector3 stable = inset >= 0 ? _trail[inset] : _trail.Count > 0 ? _trail[0] : _lastFloor;
            _trail.RemoveRange(inset + 1, _trail.Count - inset - 1);
            if (_recoveredSinceFloor) _trail.Clear();
            _rig.Body.GlobalPosition = _lastFloor = _recoveredSinceFloor ? _spawn : stable;
            _rig.Body.Velocity = Vector3.Zero;
            _recoveredSinceFloor = true;
            _stalledS = _airborneS = _overVoidS = 0f;
        }

        private bool HasFloorBelow(Vector3 feet, float depth)
        {
            var query = PhysicsRayQueryParameters3D.Create(feet + Vector3.Up * 0.4f, feet + Vector3.Down * depth, WalkMask);
            return GetWorld3D().DirectSpaceState.IntersectRay(query).Count > 0;
        }

        public override void _Input(InputEvent @event)
        {
            if (_rig.HandleOrbitInput(@event)) return;
            if (@event is not InputEventKey { Pressed: true, Echo: false } key) return;
            if (key.Keycode == Key.Escape) { GetTree().Quit(0); return; }
            TeleportToMarker((int)key.Keycode - (int)Key.Key1);
        }

        public void TeleportToMarker(int idx)
        {
            if (idx < 0 || idx >= _teleports.Count) return;
            _rig.Body.GlobalPosition = _teleports[idx].GlobalPosition;
            _rig.Body.Velocity = Vector3.Zero;
            _lastFloor = _teleports[idx].GlobalPosition;
            _trail.Clear();
            _stalledS = _airborneS = _overVoidS = 0f;
        }

        public override void _PhysicsProcess(double delta)
        {
            float dt = (float)delta;
            var (desired, jump) = _rig.ReadWalkInput(dt);
            MovePlayerWithStepUp(desired, dt, jump);
            _rig.FollowAfterMove(dt);
        }
    }
}
