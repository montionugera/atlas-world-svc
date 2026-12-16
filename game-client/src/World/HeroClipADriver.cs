using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.UI.Widgets;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// F-440 plan §8 Clip A: a real-time showcase for screen recording. ATLAS_HERO_CLIP_A_DRIVER=1 plays the elf hero,
    /// =rollback plays the old hero (needs ATLAS_PLAYER_KEY=player). Quits 0 after "done", 1 on any failed expectation,
    /// so a bad take is never silent. Needs a live local server.
    /// </summary>
    public partial class HeroClipADriver : Node
    {
        const string Tag = "[HeroClipADriver]";
        const string Env = "ATLAS_HERO_CLIP_A_DRIVER";
        const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        const float RunMps = 6.5f, WalkMps = 1.5f, AttackGap = 0.85f;
        // Frame-check in a 1280x720 frame: every sampled sword, hand and hem point stays CheckMarginPx inside the edges;
        // close-ups are solved for FitMarginPx so a swing a little wider than the measured one still passes.
        const float FrameW = 1280f, FrameH = 720f, CheckMarginPx = 16f, FitMarginPx = 40f, EnvelopePad = 0.1f;
        const float CloseUpPitch = 0.18f, MinCloseUp = 2.3f, MaxCloseUp = 5.5f;
        // Same focus height as VerticalSliceRoot.UpdateFollowCamera; the per-frame check below measures the real camera.
        const float FocusHeight = 1.25f;
        static readonly Vector3 Away = new(0, 0, -1), Back = new(0, 0, 1);

        VerticalSliceRoot _v = null!;
        double _clock;
        float _defaultDistance, _defaultPitch, _defaultYaw;
        Vector3 _moveDir;
        FrameCheck? _check;

        /// <summary>One attack variant: the worst on-screen margin of every point, and the swing envelope around the hero.</summary>
        sealed class FrameCheck
        {
            public required string Name;
            public required List<(string Part, Func<Vector3> At)> Points;
            public required Skeleton3D Master;
            public int Frames;
            public float MinMarginPx = float.MaxValue, R, YMin = float.MaxValue, YMax = float.MinValue;
            public string Worst = "";
        }

        public static bool Requested() => OS.GetEnvironment(Env) is "1" or "rollback";

        public override void _Ready()
        {
            ProcessPriority = -100000;
            _v = GetParent<VerticalSliceRoot>();
            Play();
        }

        public override void _Process(double delta)
        {
            _clock += delta;
            // Movement input is camera-relative, so the stick is re-aimed every frame to keep one world line while the camera orbits.
            if (_moveDir == Vector3.Zero)
                return;
            float yaw = Get<float>("_cameraYaw");
            var camRight = new Vector3(Mathf.Cos(yaw), 0, -Mathf.Sin(yaw));
            var camForward = new Vector3(-Mathf.Sin(yaw), 0, -Mathf.Cos(yaw));
            Set("_touchMoveIntent", new Vector2(_moveDir.Dot(camRight), -_moveDir.Dot(camForward)));
        }

        T Get<T>(string field) => (T)typeof(VerticalSliceRoot).GetField(field, F)!.GetValue(_v)!;
        void Set(string field, object value) => typeof(VerticalSliceRoot).GetField(field, F)!.SetValue(_v, value);
        AnimationController Anim => Get<AnimationController>("_playerAnimController");

        async void Play()
        {
            try
            {
                if (OS.GetEnvironment(Env) == "rollback") await Rollback();
                else await ClipA();
                Phase("done");
                GetTree().Quit(0);
            }
            catch (Exception e)
            {
                SetProcess(false);
                GD.Print($"{Tag} t={_clock:F2} FAIL {e.Message}");
                GetTree().Quit(1);
            }
        }

        async Task Wait(double seconds) => await ToSignal(GetTree().CreateTimer(seconds), SceneTreeTimer.SignalName.Timeout);

        void Phase(string name) => GD.Print($"{Tag} t={_clock:F2} phase={name} state={Anim.CurrentState} clip={Anim.CurrentClip}");

        static void Expect(bool ok, string what)
        {
            if (!ok) throw new InvalidOperationException(what);
        }

        async Task WaitForHero(bool elf)
        {
            for (int i = 0; i < 300 && !(_v.Connection.IsConnectedToHost && _v.Entities.HasOwnPlayerState); i++)
                await Wait(0.1);
            Expect(_v.Connection.IsConnectedToHost && _v.Entities.HasOwnPlayerState, "no local server connection after 30 s");
            Expect(elf == (_v.HeroReason == "ok"), $"wrong hero for this mode: HeroReason='{_v.HeroReason}'");
            _defaultDistance = Get<float>("_cameraDistance");
            _defaultPitch = Get<float>("_cameraPitch");
            _defaultYaw = Get<float>("_cameraYaw");
            await Wait(1);
        }

        async Task Idle(double seconds)
        {
            Phase("idle");
            await Wait(seconds);
        }

        async Task Move(string name, string state, float mps, Vector3 dir, double seconds)
        {
            Set("_basePlayerSpeed", mps);
            Vector3 from = _v.PlayerAvatar.Position;
            _moveDir = dir;
            await Wait(0.5);
            Phase(name);
            Expect(Anim.CurrentState == state, $"{name}: state is {Anim.CurrentState}, wanted {state}");
            await Wait(seconds - 0.5);
            await Stop(from, name, mps * (float)seconds);
        }

        async Task Stop(Vector3 from, string name, float wanted)
        {
            float travelled = new Vector2(_v.PlayerAvatar.Position.X - from.X, _v.PlayerAvatar.Position.Z - from.Z).Length();
            _moveDir = Vector3.Zero;
            Set("_touchMoveIntent", Vector2.Zero);
            await Wait(1.2);
            Phase($"stop after {name}, travelled {travelled:F1} m of {wanted:F1} m");
            Expect(travelled > wanted * 0.6f, $"{name}: blocked, travelled {travelled:F1} m of {wanted:F1} m");
            Expect(Anim.CurrentState is "idle" or "combat_idle", $"{name}: did not stop, state {Anim.CurrentState}");
        }

        async Task<FrameCheck?> Attacks(string name, bool running = false)
        {
            _check = _v.HeroReason == "ok" ? NewCheck(name) : null;
            if (_check != null)
                _check.Master.SkeletonUpdated += SampleCheck;
            for (int i = 1; i <= 3; i++)
            {
                // The root also counts its server-position catch-up as movement, which would swing over walking legs.
                if (!running)
                    Set("_wasMovingLastFrame", false);
                typeof(VerticalSliceRoot).GetMethod("ExecuteMeleeSwing", F)!.Invoke(_v, null);
                await Wait(0.2);
                string clip = Anim.IsUpperBodyAttackActive ? Anim.UpperBodyAttackClip : Anim.CurrentClip;
                Phase($"{name} #{i} attack={clip}");
                bool wanted = running ? Anim.CurrentState == "run" && Anim.IsUpperBodyAttackActive : Anim.CurrentState == "attack";
                Expect(wanted, $"{name} #{i}: state {Anim.CurrentState}, upper-body attack {Anim.IsUpperBodyAttackActive}");
                if (_v.HeroReason == "ok")
                    Expect(clip == $"Attack_1H_{i}", $"{name} #{i}: played {clip}");
                await Wait(AttackGap - 0.2);
            }
            if (_check == null)
                return null;
            // The last swing is still on screen after the gap: keep checking until it ends.
            for (int i = 0; i < 20 && (Anim.IsUpperBodyAttackActive || Anim.CurrentState == "attack"); i++)
                await Wait(0.1);
            FrameCheck k = _check;
            _check = null;
            k.Master.SkeletonUpdated -= SampleCheck;
            float distance = Get<float>("_cameraDistance");
            bool ok = k.Frames > 0 && k.MinMarginPx >= CheckMarginPx;
            GD.Print($"{Tag} frame-check variant=\"{name}\" distance={distance:F2} pitch={Get<float>("_cameraPitch"):F2} frames={k.Frames} " +
                     $"min_margin_px={k.MinMarginPx:F1} worst={k.Worst} envelope_r={k.R:F2} y={k.YMin:F2}..{k.YMax:F2} frame={FrameW}x{FrameH} " +
                     $"result={(ok ? "PASS" : "FAIL")}");
            Expect(ok, $"frame-check {name}: {k.Worst} {k.MinMarginPx:F1} px from the 1280x720 edge (need {CheckMarginPx})");
            return k;
        }

        /// <summary>The sword hand, every corner of the sword mesh, and the hem: sec_hem_* bones, feet and toes, and the bottom corners
        /// of the visible outfit mesh bounds.</summary>
        FrameCheck NewCheck(string name)
        {
            Node3D hero = _v.PlayerAvatar;
            var asm = hero.FindChild(ModularAvatarAssembler.NodeName, true, false) as ModularAvatarAssembler;
            Expect(asm != null, $"frame-check {name}: no {ModularAvatarAssembler.NodeName}");
            var points = new List<(string, Func<Vector3>)>();
            foreach (Skeleton3D sk in hero.FindChildren("*", "Skeleton3D", true, false).Cast<Skeleton3D>()
                         .Where(x => x.Name != KevinProfileRetargetModifier.SourceSkeletonName))
                for (int i = 0; i < sk.GetBoneCount(); i++)
                {
                    string bone = sk.GetBoneName(i).ToLowerInvariant();
                    int b = i;
                    if (bone.StartsWith("sec_hem_") || bone.Contains("foot") || bone.Contains("toe"))
                        points.Add(("hem", () => sk.GlobalTransform * sk.GetBoneGlobalPose(b).Origin));
                }
            Expect(points.Count > 0, $"frame-check {name}: no hem or foot bones");
            Node3D? outfit = asm!.GetSlotRoot("armor");
            Expect(outfit != null, $"frame-check {name}: no armor slot");
            foreach (MeshInstance3D m in HeroAssembly.Meshes(outfit!).Where(x => x.IsVisibleInTree()))
            {
                Aabb box = m.GetAabb();
                foreach (Vector3 corner in new[] { box.Position, box.Position + new Vector3(box.Size.X, 0, 0),
                             box.Position + new Vector3(0, 0, box.Size.Z), box.Position + new Vector3(box.Size.X, 0, box.Size.Z) })
                    points.Add(("hem", () => m.GlobalTransform * corner));
            }
            BoneAttachment3D? socket = hero.FindChildren("*", "BoneAttachment3D", true, false).Cast<BoneAttachment3D>()
                .FirstOrDefault(x => x.BoneName == HeroAssembly.WeaponBone);
            Expect(socket != null, $"frame-check {name}: no {HeroAssembly.WeaponBone} sword socket");
            points.Add(("hand", () => socket!.GlobalPosition));
            List<MeshInstance3D> sword = HeroAssembly.Meshes(socket!);
            Expect(sword.Count > 0, $"frame-check {name}: sword has no mesh");
            foreach (MeshInstance3D m in sword)
                for (int c = 0; c < 8; c++)
                {
                    Vector3 corner = m.GetAabb().GetEndpoint(c);
                    points.Add(("sword", () => m.GlobalTransform * corner));
                }
            return new FrameCheck { Name = name, Points = points, Master = asm.MasterSkeleton };
        }

        // GetBoneGlobalPose holds the retargeted pose only during skeleton_updated (see ModularAvatarAssembler), so points are read here.
        void SampleCheck()
        {
            if (_check != null)
                Sample(_check);
        }

        void Sample(FrameCheck k)
        {
            Camera3D? cam = GetViewport().GetCamera3D();
            if (cam == null)
                return;
            Vector3 o = _v.PlayerAvatar.GlobalPosition;
            foreach (var (part, at) in k.Points)
            {
                Vector3 p = at();
                float m = MarginPx(cam.GlobalTransform, cam, p);
                if (m < k.MinMarginPx)
                    (k.MinMarginPx, k.Worst) = (m, part);
                Vector3 d = p - o;
                k.R = Mathf.Max(k.R, new Vector2(d.X, d.Z).Length());
                k.YMin = Mathf.Min(k.YMin, d.Y);
                k.YMax = Mathf.Max(k.YMax, d.Y);
            }
            k.Frames++;
        }

        /// <summary>Distance of <paramref name="p"/> from the nearest edge of a 1280x720 frame seen through <paramref name="cam"/>'s lens
        /// from <paramref name="eye"/>; negative when outside, very negative when behind the lens. Independent of the window size.</summary>
        static float MarginPx(Transform3D eye, Camera3D cam, Vector3 p)
        {
            Vector3 c = eye.AffineInverse() * p;
            if (c.Z > -0.05f)
                return -1e6f;
            float t = Mathf.Tan(Mathf.DegToRad(cam.Fov) / 2f), aspect = FrameW / FrameH;
            bool keepWidth = cam.KeepAspect == Camera3D.KeepAspectEnum.Width;
            float tx = keepWidth ? t : t * aspect, ty = keepWidth ? t / aspect : t;
            float x = (c.X / -c.Z / tx + 1f) * FrameW / 2f, y = (1f - c.Y / -c.Z / ty) * FrameH / 2f;
            return Mathf.Min(Mathf.Min(x, FrameW - x), Mathf.Min(y, FrameH - y));
        }

        /// <summary>Nearest camera distance at which a cylinder around the hero holding the measured swing (padded) fits with FitMarginPx.</summary>
        float FitDistance(FrameCheck env, float yaw)
        {
            Camera3D cam = GetViewport().GetCamera3D()!;
            Vector3 o = _v.PlayerAvatar.GlobalPosition, focus = o + new Vector3(0, FocusHeight, 0);
            float r = env.R + EnvelopePad;
            for (float d = MinCloseUp; d <= MaxCloseUp; d += 0.05f)
            {
                float h = d * Mathf.Cos(CloseUpPitch);
                var eye = new Transform3D(Basis.Identity, focus + new Vector3(Mathf.Sin(yaw) * h, d * Mathf.Sin(CloseUpPitch), Mathf.Cos(yaw) * h))
                    .LookingAt(focus, Vector3.Up);
                bool fits = true;
                for (int i = 0; i < 24 && fits; i++)
                {
                    var ring = new Vector3(r * Mathf.Cos(i * Mathf.Tau / 24), 0, r * Mathf.Sin(i * Mathf.Tau / 24));
                    fits = MarginPx(eye, cam, o + ring + Vector3.Up * (env.YMin - EnvelopePad)) >= FitMarginPx &&
                           MarginPx(eye, cam, o + ring + Vector3.Up * (env.YMax + EnvelopePad)) >= FitMarginPx;
                }
                if (fits)
                {
                    GD.Print($"{Tag} frame-fit from \"{env.Name}\" envelope_r={env.R:F2} y={env.YMin:F2}..{env.YMax:F2} -> close-up distance={d:F2}");
                    return d;
                }
            }
            throw new InvalidOperationException($"frame-fit: no close-up up to {MaxCloseUp} m fits the \"{env.Name}\" swing");
        }

        async Task<FrameCheck?> RunAttack(string name, Vector3 dir)
        {
            Set("_basePlayerSpeed", RunMps);
            Vector3 from = _v.PlayerAvatar.Position;
            _moveDir = dir;
            await Wait(0.45);
            FrameCheck? k = await Attacks(name, running: true);
            await Stop(from, name, RunMps * 3f);
            return k;
        }

        /// <summary>Eased over 1.2 s: a cut or a fast zoom is unpleasant to watch.</summary>
        async Task Camera(string name, float distance, float pitch, float yaw)
        {
            float d0 = Get<float>("_cameraDistance"), p0 = Get<float>("_cameraPitch"), y0 = Get<float>("_cameraYaw");
            Tween t = CreateTween();
            t.TweenMethod(Callable.From<float>(k =>
            {
                Set("_cameraDistance", Mathf.Lerp(d0, distance, k));
                Set("_cameraPitch", Mathf.Lerp(p0, pitch, k));
                Set("_cameraYaw", Mathf.LerpAngle(y0, yaw, k));
            }), 0f, 1f, 1.2).SetTrans(Tween.TransitionType.Sine).SetEase(Tween.EaseType.InOut);
            await ToSignal(t, Tween.SignalName.Finished);
            Phase($"camera {name} distance={distance:F1}");
        }

        Task CloseUp(float facingYaw, float side, FrameCheck env) => Camera("close-up", FitDistance(env, facingYaw - side), CloseUpPitch, facingYaw - side);
        Task Default() => Camera("default", _defaultDistance, _defaultPitch, _defaultYaw);

        async Task ClipA()
        {
            await WaitForHero(elf: true);
            Set("_animVelocityScale", 1f); // the game doubles speed for clip choice, which would turn a 1.5 m/s walk into Run
            await Idle(5);
            await Move("run", "run", RunMps, Away, 3);
            await Move("walk", "walk", WalkMps, Back, 3);
            FrameCheck standing = (await Attacks("attacks default"))!;
            await CloseUp(_v.PlayerAvatar.Rotation.Y, 0.6f, standing);
            await Attacks("attacks close-up");
            await Default();
            FrameCheck running = (await RunAttack("attack while running default", Back))!;
            await CloseUp(Mathf.Atan2(Away.X, Away.Z), 0.9f, running);
            await RunAttack("attack while running close-up", Away);
            await Default();
            await Wardrobe();
        }

        async Task Wardrobe()
        {
            WardrobeModal m = _v.EquipmentWardrobeModal;
            m.Open();
            await Wait(2);
            void PreviewIdle(string when)
            {
                var p = m.PreviewAvatar.FindChild(KevinProfileRetargetModifier.SourcePlayerName, true, false) as AnimationPlayer;
                Expect(p != null && p.IsPlaying() && p.CurrentAnimation == "Idle", $"wardrobe preview is not playing Idle ({when})");
            }
            (int Hero, int Preview) Worn() => (HeroAssembly.Verts(_v.PlayerAvatar), HeroAssembly.Verts(m.PreviewAvatar));
            PreviewIdle("open");
            var start = Worn();
            Phase("wardrobe open, preview Idle");
            // Glaze Singer Bob is the only hair card with a model; any other hair card or taking it off shows a bald hero, so hair stays on.
            foreach (var (category, card) in new[] { ("armor", "Silvercrest Vanguard"), ("armor", "Lunar Glaze Singer Robe"), ("armor", "Hearthbloom Explorer") })
            {
                m.SelectCategory(category);
                await Wait(0.3);
                Button? b = m.ItemGrid.GetChildren().OfType<Button>().FirstOrDefault(x => !x.IsQueuedForDeletion() && x.Text.Contains(card));
                Expect(b != null, $"no wardrobe card '{card}'");
                var before = Worn();
                b!.EmitSignal(BaseButton.SignalName.Pressed);
                m.EquipBtn.EmitSignal(BaseButton.SignalName.Pressed);
                await Wait(1.5);
                // A part that is not pulled or is rejected only logs a warning, so read the meshes.
                var after = Worn();
                Expect(after.Hero != before.Hero && after.Preview != before.Preview, $"equip '{card}' changed nothing");
                PreviewIdle(card);
                Phase($"wardrobe equip {card}");
            }
            Expect(Worn() == start, $"not restored to the start look: {Worn()} vs {start}");
            m.Close();
            await Wait(2);
            Phase("wardrobe closed");
            Expect(HeroAssembly.Check(_v.PlayerAvatar) == "", $"hero not restored: {HeroAssembly.Check(_v.PlayerAvatar)}");
        }

        async Task Rollback()
        {
            Expect(OS.GetEnvironment("ATLAS_PLAYER_KEY") == "player", "rollback needs ATLAS_PLAYER_KEY=player");
            await WaitForHero(elf: false);
            await Idle(3);
            float mps = Get<float>("_basePlayerSpeed");
            await Move("run", "run", mps, Away, 2.8);
            await Attacks("attacks old hero");
        }
    }
}
