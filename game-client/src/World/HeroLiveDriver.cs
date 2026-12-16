using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// ATLAS_LIVE_DRIVE=1: test driver for a fight against a real local server (plan §5.4, §8 Clip B). It runs first every frame
    /// and owns its own timing from the server's alive flag; HeroStateLog only reads and never feeds it.
    /// Run without ATLAS_AUTO_COMBAT_ON_START: the driver turns Peaceful off itself so nothing auto-hunts.
    /// 1. Walks to ApproachStopM from the nearest live mob (detouring around obstacles, skipping a mob it cannot reach), then stands still with no attack until the hero plays a standing
    ///    Hit reaction (state "hit", stick released). None within ATLAS_LIVE_HIT_TIMEOUT_SEC (default 60) after arriving quits 1.
    /// 2. Then answers with an attack press every 0.3 s until the server says dead (dead presses are refused by the game).
    /// 3. After revival: 2 s still, 2 s stick forward, then quits 0 at revival + 5 s. No revival within
    ///    ATLAS_LIVE_TIMEOUT_SEC (default 240, never below 180) quits 1.
    /// Every event line carries t (seconds since driver start on the monotonic clock: the video-sync time), utc and client_mono_ms (client monotonic clock, not the server epoch),
    /// to pair with the server's [combat-ts] lines.
    /// </summary>
    public partial class HeroLiveDriver : Node
    {
        const string Tag = "[HeroLiveDriver]";
        const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        // Inside the 4.8 m radius VerticalSliceRoot.HasLiveHostileMobNearPlayer needs before it shows server damage as a Hit.
        const float ApproachStopM = 3.5f, StillBeforeHitSec = 0.5f;
        enum Phase { Approach, AwaitHit, Fight, Dead, Revived }

        Phase _phase = Phase.Approach;
        ulong _startMs;
        double _t, _press, _phaseAt, _deadAt = -1, _revAt = -1, _timeout, _hitTimeout;
        bool _wasAlive = true, _peacefulOff;
        readonly Dictionary<string, float> _mobHp = new();
        // Approach stuck escape: the zone has rocks and fences between spawn and the mobs; a blocked straight walk detours sideways.
        readonly HashSet<EntityView> _skipMobs = new();
        Vector3 _progressFrom;
        double _progressAt, _detourUntil = -1, _approachLogAt = -1;
        int _detours;
        EntityView? _target;

        public static bool Requested() => OS.GetEnvironment("ATLAS_LIVE_DRIVE") == "1";

        public override void _Ready()
        {
            ProcessPriority = -100000;
            _startMs = Time.GetTicksMsec();
            _timeout = double.TryParse(OS.GetEnvironment("ATLAS_LIVE_TIMEOUT_SEC"), out double s) && double.IsFinite(s) ? Math.Max(180, s) : 240;
            _hitTimeout = double.TryParse(OS.GetEnvironment("ATLAS_LIVE_HIT_TIMEOUT_SEC"), out double h) && double.IsFinite(h) && h > 0 ? h : 60;
            GD.Print($"{Tag} start, timeout {_timeout:F0} s, standing-hit timeout {_hitTimeout:F0} s, utc={Utc()} client_mono_ms={_startMs}");
        }

        static string Utc() => DateTime.UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", System.Globalization.CultureInfo.InvariantCulture);

        void Event(string name, string detail) =>
            GD.Print($"{Tag} event={name} t={_t:F3} utc={Utc()} client_mono_ms={Time.GetTicksMsec()} {detail}");

        public override void _Process(double delta)
        {
            _t = (Time.GetTicksMsec() - _startMs) / 1000.0;
            if (_t > _timeout)
                Fail($"timeout in {_phase} (dead at {_deadAt:F3}, revived at {_revAt:F3})");
            else if (GetParent() is not VerticalSliceRoot v)
                Fail("not under VerticalSliceRoot");
            else
            {
                try { Step(v, delta); }
                catch (Exception e) { Fail($"{e.GetType().Name}: {e.Message}"); }
            }
        }

        void Fail(string why)
        {
            SetProcess(false);
            GD.Print($"{Tag} t={_t:F3} FAIL {why}");
            GetTree().Quit(1);
        }

        void Enter(Phase p)
        {
            _phase = p;
            _phaseAt = _t;
            GD.Print($"{Tag} t={_t:F3} phase={p}");
        }

        void Stick(VerticalSliceRoot v, Vector2 intent) => typeof(VerticalSliceRoot).GetField("_touchMoveIntent", F)!.SetValue(v, intent);

        void Step(VerticalSliceRoot v, double delta)
        {
            EntityManager em = v.Entities;
            // Once server mobs exist, so the local placeholder monsters stay hidden.
            if (!_peacefulOff && (em.Count > 0 || _t > 3))
            {
                v.SetPeacefulMode(false);
                _peacefulOff = true;
                GD.Print($"{Tag} t={_t:F3} peaceful off, {em.Count} server entities");
            }
            if (!em.HasOwnPlayerState)
            {
                // A lost or reset connection is never a revival.
                if (_deadAt >= 0 && _revAt < 0)
                    Fail("own player state lost while dead");
                return;
            }
            Node3D hero = v.PlayerAvatar;
            bool alive = em.OwnPlayerAlive;
            if (!alive && _wasAlive && _deadAt < 0)
            {
                _deadAt = _t;
                Event("server_dead", $"phase={_phase} hp={em.OwnPlayerHealth:F0}");
                if (_phase is Phase.Approach or Phase.AwaitHit)
                {
                    Fail($"died in {_phase}, before a standing hit was answered");
                    return;
                }
                Stick(v, Vector2.Zero);
                Enter(Phase.Dead);
            }
            if (alive && !_wasAlive && _deadAt >= 0 && _revAt < 0)
            {
                _revAt = _t;
                Event("server_alive", $"delay={_revAt - _deadAt:F3}s hp={em.OwnPlayerHealth:F0}");
                Enter(Phase.Revived);
            }
            _wasAlive = alive;
            TrackContacts(em, hero, (string)typeof(VerticalSliceRoot).GetField("_selectedServerTargetId", F)!.GetValue(v)!);

            AnimationController? anim = (AnimationController?)typeof(VerticalSliceRoot).GetField("_playerAnimController", F)!.GetValue(v);
            switch (_phase)
            {
                case Phase.Approach:
                {
                    EntityView? mob = NearestLiveMob(em, hero, _skipMobs);
                    if (mob == null)
                    {
                        if (_skipMobs.Count > 0 && NearestLiveMob(em, hero, new HashSet<EntityView>()) != null)
                        {
                            Fail($"approach: every live mob is unreachable ({_skipMobs.Count} skipped after 4 detours each)");
                            return;
                        }
                        Stick(v, Vector2.Zero);
                        if (_t - _approachLogAt > 5)
                        {
                            _approachLogAt = _t;
                            GD.Print($"{Tag} t={_t:F3} approach: no live mob in view ({em.Count} entities) hero={hero.GlobalPosition}");
                        }
                        return;
                    }
                    Vector3 to = mob.Root.GlobalPosition - hero.GlobalPosition;
                    to.Y = 0;
                    if (to.Length() > ApproachStopM)
                    {
                        if (mob != _target)
                        {
                            _target = mob;
                            _detours = 0;
                            _progressFrom = hero.GlobalPosition;
                            _progressAt = _t;
                            GD.Print($"{Tag} t={_t:F3} approach target {mob.RawMobType} wire={mob.WireId} at {to.Length():F1} m hero={hero.GlobalPosition}");
                        }
                        Vector3 dir = to.Normalized();
                        // Detour: back off the obstacle for 0.6 s, then walk sideways for 1.2 s along the obstacle; the side flips after 2 detours.
                        if (_t < _detourUntil - 1.2)
                            dir = -dir;
                        else if (_t < _detourUntil)
                            dir = dir.Rotated(Vector3.Up, (_detours <= 2 ? 1 : -1) * Mathf.Pi / 2);
                        else if (_t - _progressAt >= 1.2)
                        {
                            if (hero.GlobalPosition.DistanceTo(_progressFrom) < 1f)
                            {
                                _detours++;
                                if (_detours > 4)
                                {
                                    GD.Print($"{Tag} t={_t:F3} approach: {mob.RawMobType} wire={mob.WireId} unreachable after 4 detours, skipping it");
                                    _skipMobs.Add(mob);
                                    _target = null;
                                    return;
                                }
                                _detourUntil = _t + 1.8;
                                GD.Print($"{Tag} t={_t:F3} approach: blocked at {hero.GlobalPosition}, detour {_detours} sideways");
                            }
                            _progressFrom = hero.GlobalPosition;
                            _progressAt = _t;
                        }
                        // The stick is camera-relative.
                        float yaw = (float)typeof(VerticalSliceRoot).GetField("_cameraYaw", F)!.GetValue(v)!;
                        var camRight = new Vector3(Mathf.Cos(yaw), 0, -Mathf.Sin(yaw));
                        var camForward = new Vector3(-Mathf.Sin(yaw), 0, -Mathf.Cos(yaw));
                        Stick(v, new Vector2(dir.Dot(camRight), -dir.Dot(camForward)));
                        return;
                    }
                    Stick(v, Vector2.Zero);
                    GD.Print($"{Tag} t={_t:F3} in aggro range of {mob.RawMobType} at {to.Length():F1} m, standing still");
                    Enter(Phase.AwaitHit);
                    break;
                }
                case Phase.AwaitHit:
                    Stick(v, Vector2.Zero);
                    if (_t - _phaseAt > _hitTimeout)
                    {
                        Fail($"no standing hit within {_hitTimeout:F0} s");
                        return;
                    }
                    // Released for StillBeforeHitSec, so the reaction is a standing one, not the tail of the walk in.
                    if (anim?.CurrentState == AnimationController.StateHit && _t - _phaseAt >= StillBeforeHitSec)
                    {
                        Event("standing_hit", $"state={anim.CurrentState} clip={anim.CurrentClip} hp={em.OwnPlayerHealth:F0} still={_t - _phaseAt:F3}s");
                        Enter(Phase.Fight);
                        _press = 0.3;
                    }
                    break;
                case Phase.Fight:
                    _press += delta;
                    if (_press >= 0.3)
                    {
                        _press = 0;
                        Event("attack_press", $"state={anim?.CurrentState} clip={anim?.CurrentClip} upper={anim?.IsUpperBodyAttackActive} hp={em.OwnPlayerHealth:F0}");
                        typeof(VerticalSliceRoot).GetMethod("TriggerAttack", F)!.Invoke(v, null);
                    }
                    break;
                case Phase.Revived:
                {
                    double s = _t - _revAt;
                    Stick(v, s > 2 && s < 4 ? new Vector2(0f, -1f) : Vector2.Zero);
                    if (s > 5)
                    {
                        SetProcess(false);
                        GD.Print($"{Tag} t={_t:F3} done");
                        GetTree().Quit(0);
                    }
                    break;
                }
            }
        }

        static EntityView? NearestLiveMob(EntityManager em, Node3D hero, HashSet<EntityView> skip) =>
            em.Views.Values
                .Where(x => x.Kind == EntityKind.Mob && x.Alive && GodotObject.IsInstanceValid(x.Root) && !skip.Contains(x))
                .OrderBy(x => x.Root.GlobalPosition.DistanceSquaredTo(hero.GlobalPosition))
                .FirstOrDefault();

        /// <summary>attack_contact: the hero's locked target's server HP drops while the hero fights, the frame the damage number appears.</summary>
        void TrackContacts(EntityManager em, Node3D hero, string targetWireId)
        {
            foreach (var (id, view) in em.Views)
            {
                if (view.Kind != EntityKind.Mob)
                    continue;
                float hp = view.CurrentHealth;
                if (_phase == Phase.Fight && view.WireId.ToString() == targetWireId && _mobHp.TryGetValue(id, out float before) && hp < before &&
                    GodotObject.IsInstanceValid(view.Root))
                    Event("attack_contact", $"mob={id} type={view.RawMobType} hp={before:F0}->{hp:F0} dist={view.Root.GlobalPosition.DistanceTo(hero.GlobalPosition):F2}m");
                _mobHp[id] = hp;
            }
        }
    }
}
