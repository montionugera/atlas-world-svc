#nullable enable
using System.Collections.Generic;
using Godot;

namespace AtlasWorld.Client.World
{
    public sealed class TownWalkRig
    {
        public const float MaxStepHeightM = 0.32f;
        public const float HeadHeightM = 1.15f;
        public const uint CameraObstructionMask = 2u;
        private const float CameraClearanceM = 0.2f;
        private const float CameraMinDistM = 0.25f;
        private const float CameraReturnPerS = 3.0f;
        private const float DefaultCamDistM = 8.4f;
        private const float MinPitchRad = -75f * Mathf.Pi / 180f;
        private const float MaxPitchRad = -4f * Mathf.Pi / 180f;
        private const float OrbitSettleGainPerS = 8f;
        private const float FadeSampleM = 0.2f;
        public const uint CameraFadeMask = 4u;
        public const string FadeGroup = "camera_fade";
        private const int FadeHitsPerRay = 8;
        private static readonly Vector3[] FadeAimOffsets = { new(0f, 0f, 0f), new(0f, -0.45f, 0f), new(0f, -1.0f, 0f) };
        private const float FadeSideM = 0.3f;

        public enum FadeModes { Off, Blockers, All, Proximity }

        private sealed class FadeState
        {
            public Node Parent = null!;
            public MeshInstance3D? Mesh;
            public Material? Shared;
            public StandardMaterial3D? Own;
            public List<(GeometryInstance3D Gi, GeometryInstance3D.ShadowCastingSetting OrigShadow)>? VisualTargets;
            public float Alpha = 1f;
        }

        private sealed class FadeBody
        {
            public ulong Id;
            public Aabb Box;
        }

        public CharacterBody3D Body { get; }
        public EntityView? View { get; private set; }
        public Camera3D? Cam { get; private set; }
        public float CamYaw;
        public float CamPitch = -0.30f;
        public float CamDist = DefaultCamDistM;
        public bool CameraPullIn = true;
        public FadeModes CameraFadeMode = FadeModes.Off;
        public TownComfort Comfort = TownComfort.Default;
        public bool OrbitCap = true;
        public bool DistanceSmoothing = true;
        private readonly Dictionary<ulong, FadeState> _fades = new();
        private readonly bool _cameraCollision;
        private float _camReach = -1f;
        private bool _dragging;
        private bool _orbitInit;
        private bool _snapNext = true;
        private float _yawTarget;
        private float _pitchUser;
        private float _zoomTarget;
        private float _yawVel;
        private float _pitchVel;
        private Vector3 _focus;
        private Vector3 _focusVel;
        private Vector3? _lastFeet;
        private float _cutT = -1f;
        private bool _cutSnapped;
        private float _cutAlpha;
        private ColorRect? _cutRect;
        private List<FadeBody>? _fadeBodies;
        private int _fadeGroupCount = -1;

        public TownWalkRig(Node parent, Vector3 position, uint collisionMask, float capsuleHeightM = 1.24f, bool cameraCollision = false)
        {
            _cameraCollision = cameraCollision;
            Body = new CharacterBody3D
            {
                Name = "PlayerD",
                CollisionLayer = 0,
                CollisionMask = collisionMask,
                Position = position,
                FloorMaxAngle = Mathf.DegToRad(52f),
                FloorSnapLength = 0.35f,
            };
            Body.AddChild(new CollisionShape3D { Shape = new CapsuleShape3D { Radius = 0.30f, Height = capsuleHeightM }, Position = new Vector3(0f, capsuleHeightM * 0.5f, 0f) });
            parent.AddChild(Body);
        }

        public void AttachView(EntityView view, float yawDeg)
        {
            View = view;
            Body.AddChild(view.Root);
            view.Root.Rotation = new Vector3(0f, Mathf.DegToRad(yawDeg), 0f);
        }

        public void MoveWithStepUp(Vector3 desiredHorizVel, float dt, bool allowJump)
        {
            Vector3 vel = Body.Velocity;
            vel.X = desiredHorizVel.X;
            vel.Z = desiredHorizVel.Z;
            bool wasOnFloor = Body.IsOnFloor();
            if (!wasOnFloor) vel.Y -= 20.0f * dt;
            else if (allowJump) vel.Y = 7.0f;

            Vector3 startPos = Body.GlobalPosition;
            Body.Velocity = vel;
            Body.MoveAndSlide();

            float wantDist = new Vector2(desiredHorizVel.X, desiredHorizVel.Z).Length() * dt;
            float movedDist = new Vector2(Body.GlobalPosition.X - startPos.X, Body.GlobalPosition.Z - startPos.Z).Length();
            if (wasOnFloor && !allowJump && wantDist > 0.01f && movedDist < wantDist * 0.45f)
            {
                Vector3 tryUp = new Vector3(0f, MaxStepHeightM, 0f);
                if (!Body.TestMove(Body.GlobalTransform, tryUp))
                {
                    Transform3D lifted = Body.GlobalTransform.Translated(tryUp);
                    Vector3 horizStep = new Vector3(desiredHorizVel.X * dt, 0f, desiredHorizVel.Z * dt);
                    if (!Body.TestMove(lifted, horizStep))
                    {
                        Transform3D forwardTf = lifted.Translated(horizStep);
                        var kCol = new KinematicCollision3D();
                        if (Body.TestMove(forwardTf, new Vector3(0f, -(MaxStepHeightM + 0.06f), 0f), kCol))
                            Body.GlobalPosition = forwardTf.Origin + kCol.GetTravel();
                    }
                }
            }
        }

        public void AddCameraAndHud(Node parent, string hudText)
        {
            Cam = new Camera3D { Name = "PlayCam", Current = true, Fov = 54f, Near = 0.15f, Far = 650f };
            parent.AddChild(Cam);
            var canvas = new CanvasLayer();
            parent.AddChild(canvas);
            if (_cameraCollision)
            {
                var cutLayer = new CanvasLayer { Layer = 100 };
                _cutRect = new ColorRect { Color = new Color(0f, 0f, 0f, 0f), MouseFilter = Control.MouseFilterEnum.Ignore };
                _cutRect.SetAnchorsPreset(Control.LayoutPreset.FullRect);
                cutLayer.AddChild(_cutRect);
                parent.AddChild(cutLayer);
            }
            var lbl = new Label { Text = hudText, Position = new Vector2(14, 12) };
            lbl.AddThemeColorOverride("font_color", Colors.White);
            lbl.AddThemeColorOverride("font_outline_color", Colors.Black);
            lbl.AddThemeConstantOverride("outline_size", 4);
            canvas.AddChild(lbl);
        }

        public bool HandleOrbitInput(InputEvent @event)
        {
            if (_cameraCollision) return HandleComfortOrbitInput(@event);
            if (@event is InputEventMouseButton mb)
            {
                if (mb.ButtonIndex == MouseButton.Left || mb.ButtonIndex == MouseButton.Right) _dragging = mb.Pressed;
                else if (mb.ButtonIndex == MouseButton.WheelUp && mb.Pressed) CamDist = Mathf.Clamp(CamDist - 1.0f, 2.5f, 36.0f);
                else if (mb.ButtonIndex == MouseButton.WheelDown && mb.Pressed) CamDist = Mathf.Clamp(CamDist + 1.0f, 2.5f, 36.0f);
                return true;
            }
            if (@event is InputEventMouseMotion mm && _dragging)
            {
                CamYaw -= mm.Relative.X * 0.0055f;
                CamPitch = Mathf.Clamp(CamPitch - mm.Relative.Y * 0.0045f, Mathf.DegToRad(-75f), Mathf.DegToRad(-4f));
                return true;
            }
            return false;
        }

        private bool HandleComfortOrbitInput(InputEvent @event)
        {
            EnsureOrbitInit();
            if (@event is InputEventMouseButton mb)
            {
                if (mb.ButtonIndex == MouseButton.Left || mb.ButtonIndex == MouseButton.Right) _dragging = mb.Pressed;
                else if (mb.ButtonIndex == MouseButton.WheelUp && mb.Pressed) _zoomTarget = Mathf.Clamp(_zoomTarget - Comfort.WheelStepM, 2.5f, 36.0f);
                else if (mb.ButtonIndex == MouseButton.WheelDown && mb.Pressed) _zoomTarget = Mathf.Clamp(_zoomTarget + Comfort.WheelStepM, 2.5f, 36.0f);
                return true;
            }
            if (@event is InputEventMouseMotion mm && _dragging)
            {
                float lead = OrbitCap ? Mathf.DegToRad(Comfort.MaxOrbitLeadDeg) : float.MaxValue;
                _yawTarget = Mathf.Clamp(_yawTarget - mm.Relative.X * Comfort.MouseYawRadPerPx, CamYaw - lead, CamYaw + lead);
                _pitchUser = Mathf.Clamp(_pitchUser - mm.Relative.Y * Comfort.MousePitchRadPerPx, MinPitchRad, MaxPitchRad);
                return true;
            }
            return false;
        }

        private void EnsureOrbitInit()
        {
            if (_orbitInit) return;
            _orbitInit = true;
            _yawTarget = CamYaw;
            _pitchUser = CamPitch;
            _zoomTarget = CamDist;
        }

        public void SnapOrbit(float yaw)
        {
            CamYaw = _yawTarget = yaw;
            _orbitInit = true;
            _pitchUser = CamPitch;
            _zoomTarget = CamDist;
            _yawVel = _pitchVel = 0f;
            _snapNext = true;
        }

        public (Vector3 Desired, bool Jump) ReadWalkInput(float dt)
        {
            Vector2 moveIn = Vector2.Zero;
            if (Godot.Input.IsKeyPressed(Key.W) || Godot.Input.IsKeyPressed(Key.Up)) moveIn.Y -= 1f;
            if (Godot.Input.IsKeyPressed(Key.S) || Godot.Input.IsKeyPressed(Key.Down)) moveIn.Y += 1f;
            if (Godot.Input.IsKeyPressed(Key.A) || Godot.Input.IsKeyPressed(Key.Left)) moveIn.X -= 1f;
            if (Godot.Input.IsKeyPressed(Key.D) || Godot.Input.IsKeyPressed(Key.Right)) moveIn.X += 1f;

            Vector3 forward = new Vector3(-Mathf.Sin(CamYaw), 0f, -Mathf.Cos(CamYaw)).Normalized();
            Vector3 right = new Vector3(Mathf.Cos(CamYaw), 0f, -Mathf.Sin(CamYaw)).Normalized();
            Vector3 dir = right * moveIn.X - forward * moveIn.Y;
            if (dir.LengthSquared() > 0.001f) dir = dir.Normalized();

            float speed = Godot.Input.IsKeyPressed(Key.Shift) ? 10.5f : 5.8f;
            Vector3 desired = new Vector3(
                Mathf.Lerp(Body.Velocity.X, dir.X * speed, Mathf.Clamp(dt * 12f, 0f, 1f)),
                0f,
                Mathf.Lerp(Body.Velocity.Z, dir.Z * speed, Mathf.Clamp(dt * 12f, 0f, 1f)));
            return (desired, Godot.Input.IsKeyPressed(Key.Space));
        }

        public Vector3 FollowAfterMove(float dt)
        {
            Vector3 horizVel = new Vector3(Body.Velocity.X, 0f, Body.Velocity.Z);
            if (View != null)
            {
                if (horizVel.LengthSquared() > 0.08f)
                {
                    float targetYaw = Mathf.Atan2(horizVel.X, horizVel.Z);
                    Vector3 r = View.Root.Rotation;
                    r.Y = Mathf.LerpAngle(r.Y, targetYaw, Mathf.Clamp(dt * 12f, 0f, 1f));
                    View.Root.Rotation = r;
                }
                View.UpdateAnimation(horizVel);
            }

            Vector3 focus = HeadAt(Body.GlobalPosition);
            if (Cam == null) return focus;
            if (_cameraCollision)
            {
                FollowComfort(dt);
                return focus;
            }
            Vector3 desiredCam = DesiredCamera(focus, CamYaw);
            Cam.GlobalPosition = Cam.GlobalPosition.Lerp(desiredCam, Mathf.Clamp(dt * 14f, 0f, 1f));
            Cam.LookAt(focus, Vector3.Up);
            return focus;
        }

        private void FollowComfort(float dt)
        {
            EnsureOrbitInit();
            Vector3 feet = Body.GlobalPosition;
            bool snap = _snapNext;
            _snapNext = false;
            if (!snap && _cutT < 0f && Comfort.CutS > 0f && _lastFeet is Vector3 last && last.DistanceTo(feet) > Comfort.CutJumpM)
            {
                _cutT = 0f;
                _cutSnapped = false;
            }
            _lastFeet = feet;
            if (_cutT >= 0f)
            {
                _cutT += dt;
                float half = Comfort.CutS * 0.5f;
                if (_cutT < half)
                {
                    SetCutAlpha(_cutT / half);
                    return;
                }
                if (!_cutSnapped)
                {
                    _cutSnapped = true;
                    snap = true;
                    SetCutAlpha(1f);
                }
                else if (_cutT >= Comfort.CutS)
                {
                    _cutT = -1f;
                    SetCutAlpha(0f);
                }
                else SetCutAlpha(1f - (_cutT - half) / half);
            }

            Vector3 head = HeadAt(feet);
            if (snap)
            {
                _focus = head;
                _focusVel = Vector3.Zero;
                _camReach = -1f;
                _yawVel = _pitchVel = 0f;
                CamYaw = _yawTarget;
                CamDist = _zoomTarget;
                CamPitch = _pitchUser;
                for (int i = 0; i < 3; i++) CamPitch = Mathf.Min(_pitchUser, PitchFloorRad(_focus));
            }
            else
            {
                float pitchTarget = Mathf.Min(_pitchUser, PitchFloorRad(_focus));
                if (OrbitCap)
                {
                    TrackAngle(ref CamYaw, ref _yawVel, _yawTarget, Mathf.DegToRad(Comfort.MaxYawDegPerS), Mathf.DegToRad(Comfort.YawAccelDegPerS2), dt);
                    TrackAngle(ref CamPitch, ref _pitchVel, pitchTarget, Mathf.DegToRad(Comfort.MaxPitchDegPerS), Mathf.DegToRad(Comfort.PitchAccelDegPerS2), dt);
                    if (CamPitch < MinPitchRad || CamPitch > MaxPitchRad)
                    {
                        CamPitch = Mathf.Clamp(CamPitch, MinPitchRad, MaxPitchRad);
                        _pitchVel = 0f;
                    }
                }
                else
                {
                    CamYaw = _yawTarget;
                    CamPitch = pitchTarget;
                }
                CamDist = DistanceSmoothing ? Mathf.MoveToward(CamDist, _zoomTarget, Comfort.ZoomRateMps * dt) : _zoomTarget;
                _focus = SmoothDamp(_focus, head, ref _focusVel, Comfort.FollowOmegaPerS, dt);
            }

            Vector3 offset = CameraTargetFrom(_focus, CamYaw) - _focus;
            float want = offset.Length();
            if (_camReach < 0f || !DistanceSmoothing) _camReach = want;
            else _camReach = Mathf.MoveToward(_camReach, want, (want < _camReach ? Comfort.PullInRateMps : Comfort.ReturnRateMps) * dt);
            Cam!.GlobalPosition = _focus + offset.Normalized() * _camReach;
            Cam.LookAt(_focus, Vector3.Up);
            UpdateFade(feet, dt, snap);
        }

        private static void TrackAngle(ref float current, ref float velocity, float target, float maxSpeed, float accel, float dt)
        {
            float error = target - current;
            float wanted = Mathf.Sign(error) * Mathf.Min(maxSpeed, Mathf.Min(Mathf.Sqrt(1.4f * accel * Mathf.Abs(error)), OrbitSettleGainPerS * Mathf.Abs(error)));
            velocity = Mathf.MoveToward(velocity, wanted, accel * dt);
            if (Mathf.Abs(error) < 1e-5f && Mathf.Abs(velocity) < accel * dt * 0.9f)
            {
                current = target;
                velocity = 0f;
                return;
            }
            current += velocity * dt;
        }

        private static Vector3 SmoothDamp(Vector3 current, Vector3 target, ref Vector3 velocity, float omega, float dt)
        {
            float x = omega * dt;
            float damp = 1f / (1f + x + 0.48f * x * x + 0.235f * x * x * x);
            Vector3 change = current - target;
            Vector3 temp = (velocity + omega * change) * dt;
            velocity = (velocity - omega * temp) * damp;
            return target + (change + temp) * damp;
        }

        private float PitchFloorRad(Vector3 focus)
        {
            float cosP = Mathf.Cos(CamPitch);
            Vector3 cam = focus + new Vector3(Mathf.Sin(CamYaw) * cosP, -Mathf.Sin(CamPitch), Mathf.Cos(CamYaw) * cosP) * CamDist;
            var query = PhysicsRayQueryParameters3D.Create(cam + Vector3.Up * 1.5f, cam + Vector3.Down * 8f, CameraObstructionMask);
            var hit = Body.GetWorld3D().DirectSpaceState.IntersectRay(query);
            if (hit.Count == 0) return MaxPitchRad;
            float needY = ((Vector3)hit["position"]).Y + Comfort.CameraGroundClearanceM;
            float s = Mathf.Clamp((needY - focus.Y) / CamDist, Mathf.Sin(-MaxPitchRad), Mathf.Sin(-MinPitchRad));
            return -Mathf.Asin(s);
        }

        private void SetCutAlpha(float alpha)
        {
            _cutAlpha = alpha;
            if (_cutRect != null) _cutRect.Color = new Color(0f, 0f, 0f, alpha);
        }

        public float CutAlpha() => _cutAlpha;
        public float CameraReach() => _camReach;
        public Vector3 CameraFocus() => _focus;
        public Vector2 CameraAngles() => new(CamYaw, CamPitch);

        public Godot.Collections.Dictionary<string, float> ComfortLimits()
        {
            var limits = new Godot.Collections.Dictionary<string, float>();
            foreach (var property in typeof(TownComfort).GetProperties())
                if (property.GetValue(Comfort) is float value) limits[property.Name] = value;
            return limits;
        }

        public static Vector3 HeadAt(Vector3 feet) => feet + new Vector3(0f, HeadHeightM, 0f);

        public void ResetCameraReach()
        {
            _camReach = -1f;
            _snapNext = true;
            _lastFeet = null;
            _cutT = -1f;
            SetCutAlpha(0f);
        }

        public Godot.Collections.Dictionary<string, float> FadingAlphas()
        {
            var alphas = new Godot.Collections.Dictionary<string, float>();
            foreach (var state in _fades.Values) alphas[state.Parent.Name] = state.Alpha;
            return alphas;
        }

        private static List<(GeometryInstance3D Gi, GeometryInstance3D.ShadowCastingSetting OrigShadow)> CollectVisualTargets(Node body)
        {
            var targets = new List<(GeometryInstance3D, GeometryInstance3D.ShadowCastingSetting)>();
            var finish = body.GetNodeOrNull<Node>("finish_visual");
            if (finish != null) CollectGeometryDescendants(finish, targets);
            var mesh = body.GetNodeOrNull<MeshInstance3D>("mesh");
            if (mesh != null && mesh.Visible) targets.Add((mesh, mesh.CastShadow));
            if (!IsTreeBody(body)) CollectMatchingShadowProxies(body, mesh, targets);
            return targets;
        }

        private static void CollectMatchingShadowProxies(
            Node body,
            MeshInstance3D? bodyMesh,
            List<(GeometryInstance3D Gi, GeometryInstance3D.ShadowCastingSetting OrigShadow)> targets)
        {
            var shadowRoot = body.GetParent()?.GetParent()?.GetNodeOrNull<Node>("Finish/ShadowProxies");
            if (shadowRoot == null) return;
            int visualCount = targets.Count;
            Aabb? bodyBox = bodyMesh != null ? bodyMesh.GlobalTransform * bodyMesh.GetAabb() : null;
            foreach (Node child in shadowRoot.GetChildren())
            {
                if (child is not MeshInstance3D smi) continue;
                if (smi.CastShadow != GeometryInstance3D.ShadowCastingSetting.ShadowsOnly) continue;
                Vector3 proxyPos = smi.GlobalPosition;
                bool matched = false;
                for (int i = 0; i < visualCount; i++)
                {
                    if (targets[i].Gi.GlobalPosition.DistanceSquaredTo(proxyPos) < 0.04f)
                    {
                        matched = true;
                        break;
                    }
                }
                if (!matched && bodyBox is Aabb box)
                {
                    Vector3 center = (smi.GlobalTransform * smi.GetAabb()).GetCenter();
                    matched = center.X >= box.Position.X && center.X <= box.End.X
                        && center.Z >= box.Position.Z && center.Z <= box.End.Z
                        && Mathf.Abs(center.Y - box.GetCenter().Y) <= box.Size.Y + 6f;
                }
                if (matched) targets.Add((smi, smi.CastShadow));
            }
        }

        private static void CollectGeometryDescendants(Node node, List<(GeometryInstance3D, GeometryInstance3D.ShadowCastingSetting)> into)
        {
            if (node is GeometryInstance3D gi && gi.Visible) into.Add((gi, gi.CastShadow));
            foreach (Node child in node.GetChildren()) CollectGeometryDescendants(child, into);
        }

        private static bool IsTreeBody(Node parent)
        {
            if (parent.HasMeta("kind") && string.Equals(parent.GetMeta("kind").AsString(), "tree", System.StringComparison.Ordinal))
                return true;
            return parent.Name.ToString().StartsWith("tree__", System.StringComparison.Ordinal);
        }

        private void UpdateFade(Vector3 feet, float dt, bool snap)
        {
            var goals = new Dictionary<ulong, float>();
            var sightWeights = new Dictionary<ulong, float>();
            var directBlocking = new HashSet<ulong>();
            if (CameraFadeMode == FadeModes.All)
                foreach (Node node in Body.GetTree().GetNodesInGroup(FadeGroup))
                {
                    ulong nid = node.GetInstanceId();
                    goals[nid] = Comfort.FadeMinAlpha;
                    sightWeights[nid] = 1f;
                }
            else if (CameraFadeMode == FadeModes.Blockers)
            {
                var blocking = new HashSet<ulong>();
                CollectBlockers(feet, blocking, directBlocking);
                foreach (ulong id in blocking)
                {
                    goals[id] = Comfort.FadeMinAlpha;
                    sightWeights[id] = 1f;
                }
            }
            else if (CameraFadeMode == FadeModes.Proximity)
            {
                var blocking = new HashSet<ulong>();
                CollectBlockers(feet, blocking, directBlocking);
                CollectProximity(feet, goals, sightWeights, blocking);
            }

            foreach (ulong id in goals.Keys)
            {
                if (_fades.ContainsKey(id)) continue;
                var parent = GodotObject.InstanceFromId(id) as Node;
                if (parent == null) continue;
                var finish = parent.GetNodeOrNull<Node>("finish_visual");
                var mesh = parent.GetNodeOrNull<MeshInstance3D>("mesh");
                if (finish == null && mesh?.MaterialOverride is StandardMaterial3D shared)
                {
                    var own = (StandardMaterial3D)shared.Duplicate();
                    own.Transparency = BaseMaterial3D.TransparencyEnum.Alpha;
                    own.DepthDrawMode = BaseMaterial3D.DepthDrawModeEnum.Always;
                    own.CullMode = BaseMaterial3D.CullModeEnum.Back;
                    _fades[id] = new FadeState { Parent = parent, Mesh = mesh, Shared = shared, Own = own };
                }
                else
                {
                    var targets = CollectVisualTargets(parent);
                    if (targets.Count > 0)
                        _fades[id] = new FadeState { Parent = parent, VisualTargets = targets };
                }
            }

            var done = new List<ulong>();
            foreach (var (id, state) in _fades)
            {
                float goal = goals.TryGetValue(id, out float g) ? g : 1f;
                state.Alpha = snap ? goal : Mathf.MoveToward(state.Alpha, goal, dt * Comfort.FadeRatePerS);
                if (state.VisualTargets != null)
                {
                    bool isTree = IsTreeBody(state.Parent);
                    float baseFade = state.Alpha >= 0.999f
                        ? 0f
                        : Mathf.Clamp((1f - state.Alpha) / Mathf.Max(1f - Comfort.FadeMinAlpha, 0.01f), 0f, 1f);
                    float sightWeight = sightWeights.TryGetValue(id, out float sw) ? sw : 0f;
                    if (isTree && CameraFadeMode != FadeModes.All && !directBlocking.Contains(id))
                        sightWeight = 0f;
                    float fadeAmount = baseFade * sightWeight;
                    Vector3 playerHead = HeadAt(feet);
                    bool dropShadow = !isTree && fadeAmount >= 0.35f;
                    foreach (var (gi, origShadow) in state.VisualTargets)
                    {
                        if (!GodotObject.IsInstanceValid(gi)) continue;
                        if (origShadow == GeometryInstance3D.ShadowCastingSetting.ShadowsOnly)
                        {
                            gi.Visible = !dropShadow;
                            gi.CastShadow = dropShadow
                                ? GeometryInstance3D.ShadowCastingSetting.Off
                                : origShadow;
                        }
                        else
                        {
                            gi.Transparency = 0f;
                            gi.SetInstanceShaderParameter("fade_amount", fadeAmount);
                            gi.SetInstanceShaderParameter("fade_player_pos", playerHead);
                            gi.Visible = true;
                            gi.CastShadow = dropShadow
                                ? GeometryInstance3D.ShadowCastingSetting.Off
                                : origShadow;
                        }
                    }
                    if (state.Alpha >= 1f) done.Add(id);
                    continue;
                }
                if (state.Alpha >= 1f)
                {
                    state.Mesh!.MaterialOverride = state.Shared;
                    done.Add(id);
                    continue;
                }
                state.Own!.AlbedoColor = new Color(state.Own.AlbedoColor, state.Alpha);
                state.Mesh!.MaterialOverride = state.Own;
            }
            foreach (ulong id in done) _fades.Remove(id);
        }

        private void CollectProximity(Vector3 feet, Dictionary<ulong, float> into, Dictionary<ulong, float> sightWeights, HashSet<ulong> blocking)
        {
            var nodes = Body.GetTree().GetNodesInGroup(FadeGroup);
            if (_fadeBodies == null || _fadeGroupCount != nodes.Count)
            {
                _fadeGroupCount = nodes.Count;
                _fadeBodies = new List<FadeBody>();
                foreach (Node node in nodes)
                {
                    var mesh = node.GetNodeOrNull<MeshInstance3D>("mesh");
                    if (mesh == null) continue;
                    bool hasFinish = node.GetNodeOrNull<Node>("finish_visual") != null;
                    if (!hasFinish && mesh.MaterialOverride == null) continue;
                    _fadeBodies.Add(new FadeBody { Id = node.GetInstanceId(), Box = mesh.GlobalTransform * mesh.GetAabb() });
                }
            }
            Vector3 cam = Cam!.GlobalPosition;
            Vector3 head = HeadAt(feet);
            Vector3 low = cam.Min(feet).Min(head);
            var corridor = new Aabb(low, cam.Max(feet).Max(head) - low);
            float margin = Comfort.FadeMarginM;
            foreach (FadeBody body in _fadeBodies)
            {
                if (!body.Box.Grow(margin).Intersects(corridor)) continue;
                float d = Mathf.Min(DistanceToSegment(body.Box, cam, head), DistanceToSegment(body.Box, cam, feet));
                float t = Mathf.Clamp((d - Comfort.FadeCoreM) / (margin - Comfort.FadeCoreM), 0f, 1f);
                float alpha = Mathf.Lerp(Comfort.FadeMinAlpha, 1f, t * t * (3f - 2f * t));
                if (alpha < 1f)
                {
                    into[body.Id] = alpha;
                    sightWeights[body.Id] = blocking.Contains(body.Id) ? 1f : 0f;
                }
            }
        }

        public static float DistanceToSegment(Aabb box, Vector3 a, Vector3 b)
        {
            float length = a.DistanceTo(b);
            int samples = Mathf.CeilToInt(length / FadeSampleM) + 1;
            float best = float.MaxValue;
            for (int i = 0; i <= samples; i++)
            {
                Vector3 p = a.Lerp(b, (float)i / samples);
                best = Mathf.Min(best, (p - p.Clamp(box.Position, box.End)).Length());
                if (best <= 0f) break;
            }
            return best;
        }

        private void CollectBlockers(Vector3 feet, HashSet<ulong> into, HashSet<ulong> directInto)
        {
            Vector3 camPos = Cam!.GlobalPosition;
            Vector3 side = Cam.GlobalTransform.Basis.X * FadeSideM;
            Vector3 head = HeadAt(feet);
            var space = Body.GetWorld3D().DirectSpaceState;
            foreach (Vector3 offset in FadeAimOffsets)
                CastFadeRay(space, camPos, head + offset, into, directInto);
            CastFadeRay(space, camPos, head + side, into, null);
            CastFadeRay(space, camPos, head - side, into, null);
        }

        private static void CastFadeRay(PhysicsDirectSpaceState3D space, Vector3 from, Vector3 to, HashSet<ulong> into, HashSet<ulong>? directInto)
        {
            var query = PhysicsRayQueryParameters3D.Create(from, to, CameraFadeMask);
            query.HitFromInside = true;
            var passed = new Godot.Collections.Array<Rid>();
            for (int i = 0; i < FadeHitsPerRay; i++)
            {
                query.Exclude = passed;
                var hit = space.IntersectRay(query);
                if (hit.Count == 0) break;
                ulong cid = ((GodotObject)hit["collider"]).GetInstanceId();
                into.Add(cid);
                directInto?.Add(cid);
                passed.Add((Rid)hit["rid"]);
            }
        }

        public Vector3 CameraRequestedAt(Vector3 feet, float yaw) => DesiredCamera(HeadAt(feet), yaw);

        private Vector3 DesiredCamera(Vector3 focus, float yaw)
        {
            float cosP = Mathf.Cos(CamPitch);
            Vector3 desiredCam = focus + new Vector3(Mathf.Sin(yaw) * cosP, -Mathf.Sin(CamPitch), Mathf.Cos(yaw) * cosP) * CamDist;
            if (desiredCam.Y < 0.8f) desiredCam.Y = 0.8f;
            return desiredCam;
        }

        public Vector3 CameraTarget(Vector3 feet, float yaw) => CameraTargetFrom(HeadAt(feet), yaw);

        private Vector3 CameraTargetFrom(Vector3 focus, float yaw)
        {
            Vector3 desired = DesiredCamera(focus, yaw);
            if (!_cameraCollision || !CameraPullIn) return desired;
            Vector3 motion = desired - focus;
            float length = motion.Length();
            var query = new PhysicsShapeQueryParameters3D
            {
                Shape = new SphereShape3D { Radius = CameraClearanceM },
                Transform = new Transform3D(Basis.Identity, focus),
                Motion = motion,
                CollisionMask = CameraObstructionMask,
            };
            float safe = Body.GetWorld3D().DirectSpaceState.CastMotion(query)[0];
            return focus + motion / length * Mathf.Max(length * safe, Mathf.Min(CameraMinDistM, length));
        }
    }
}
