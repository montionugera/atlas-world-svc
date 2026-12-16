using System;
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
        static readonly Vector3 Away = new(0, 0, -1), Back = new(0, 0, 1);

        VerticalSliceRoot _v = null!;
        double _clock;
        float _defaultDistance, _defaultPitch, _defaultYaw;
        Vector3 _moveDir;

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

        async Task Attacks(string name, bool running = false)
        {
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
        }

        async Task RunAttack(string name, Vector3 dir)
        {
            Set("_basePlayerSpeed", RunMps);
            Vector3 from = _v.PlayerAvatar.Position;
            _moveDir = dir;
            await Wait(0.45);
            await Attacks(name, running: true);
            await Stop(from, name, RunMps * 3f);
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

        Task CloseUp(float facingYaw, float side) => Camera("close-up", 2.3f, 0.18f, facingYaw - side);
        Task Default() => Camera("default", _defaultDistance, _defaultPitch, _defaultYaw);

        async Task ClipA()
        {
            await WaitForHero(elf: true);
            Set("_animVelocityScale", 1f); // the game doubles speed for clip choice, which would turn a 1.5 m/s walk into Run
            await Idle(5);
            await Move("run", "run", RunMps, Away, 3);
            await Move("walk", "walk", WalkMps, Back, 3);
            await Attacks("attacks default");
            await CloseUp(_v.PlayerAvatar.Rotation.Y, 0.6f);
            await Attacks("attacks close-up");
            await Default();
            await RunAttack("attack while running default", Back);
            await CloseUp(Mathf.Atan2(Away.X, Away.Z), 0.9f);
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
            // "Adventurer Cut" has no model, so equipping it is how the bob comes off.
            foreach (var (category, card) in new[] { ("armor", "Silvercrest Vanguard"), ("armor", "Lunar Glaze Singer Robe"), ("hair", "Adventurer Cut"), ("hair", "Glaze Singer Bob"), ("armor", "Hearthbloom Explorer") })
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
