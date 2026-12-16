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
    /// 1. Walks west to x = OpeningLegEndX, then towards the nearest live mob (every mob aggros on proximity), pausing at each WaypointM until the server's slower
    ///    copy of the hero has caught up: it spawns 44 m away, and mobs strike the copy, not the client. From the last one it runs through the mob and stops just
    ///    past it, which leaves the copy pressed against the mob and in sword reach; then it targets the mob and stands still with no attack
    ///    until a hit lands on the standing hero (state "hit") with that mob in MeleeReachM; a mob that wanders off is followed. None within ATLAS_LIVE_HIT_TIMEOUT_SEC (default 60) after arriving quits 1.
    /// 2. Then answers that first hit on the next frame, always at the nearest mob and only inside MeleeReachM, so a press is a swing and never the game's
    ///    auto-approach run. Presses repeat every RetryPressSec until one lands (the hit itself shoves the server copy to the edge of its reach), then follow the server's 1 s attack cooldown, until the server says dead.
    ///    A first swing later than MaxAnswerSec, or a first damage number more than MaxNumberGapSec from the blade's contact, quits 1.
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
        const float MeleeReachM = 2.2f, ApproachStopM = 1f, ServerReachM = 3f, OpeningLegEndX = -20f, SyncedM = 0.9f;
        // The copy trails by up to SyncedM, so at both it waits outside the beetle's ~5.4 m strike range. PastMobM keeps the hero inside MeleeReachM; bodies keep the server copy 2.6 m or more away.
        static readonly float[] WaypointM = { 10f, 5.5f };
        const float PastMobM = 2f, CopyInReachM = 2.8f;
        int _waypoint;
        Vector3 _runDir;
        /// Every attack clip lands its blow 0.25 s after it starts (contactSec / speed in humanoid_f_v1.playback.json).
        const double VisualContactSec = 0.25, MaxAnswerSec = 0.1, MaxNumberGapSec = 0.3;
        const double RetryPressSec = 0.1, CooldownPressSec = 0.95;
        enum Phase { Approach, AwaitHit, Fight, Dead, Revived }

        Phase _phase = Phase.Approach;
        ulong _startMs;
        double _t, _press, _phaseAt, _deadAt = -1, _revAt = -1, _timeout, _hitTimeout;
        bool _wasAlive = true, _peacefulOff;
        readonly Dictionary<string, float> _mobHp = new();
        double _approachLogAt = -1, _awaitSince = -1, _standingHitAt = -1, _swingAt = -1;
        float _lastHp = float.PositiveInfinity;
        string _swing = "";
        bool _standingDrop, _answered, _closing;
        double _contactAt = -1;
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
            AnimationController? anim = (AnimationController?)typeof(VerticalSliceRoot).GetField("_playerAnimController", F)!.GetValue(v);
            TrackSwing(anim);
            TrackContacts(em, hero, (string)typeof(VerticalSliceRoot).GetField("_selectedServerTargetId", F)!.GetValue(v)!);
            bool hpDropped = em.OwnPlayerHealth < _lastHp;
            _lastHp = em.OwnPlayerHealth;
            switch (_phase)
            {
                case Phase.Approach:
                {
                    if (_awaitSince >= 0 && _t - _awaitSince > _hitTimeout)
                    {
                        Fail($"no standing hit within {_hitTimeout:F0} s");
                        return;
                    }
                    // Opening leg: west on open meadow, clear of the x 9..12 wall east of spawn, until inside the beetle basins'
                    // 30 m leash (client frame = server - (70,70)); a mob lured farther from home leashes and never hits.
                    if (hero.GlobalPosition.X > OpeningLegEndX)
                    {
                        Steer(v, Vector3.Left);
                        return;
                    }
                    EntityView? mob = NearestLiveMob(em, hero);
                    if (mob == null)
                    {
                        Stick(v, Vector2.Zero);
                        if (_t - _approachLogAt > 5)
                        {
                            _approachLogAt = _t;
                            GD.Print($"{Tag} t={_t:F3} approach: no live mob in view ({em.Count} entities) hero={hero.GlobalPosition}");
                        }
                        return;
                    }
                    Vector3 to = Flat(mob, hero);
                    if (_waypoint == WaypointM.Length)
                    {
                        bool past = to.Dot(_runDir) < 0;
                        if (to.Length() > MeleeReachM && past)
                            _runDir = to.Normalized();
                        if (to.Length() > MeleeReachM || (ServerDist(em, mob) > CopyInReachM && !(past && to.Length() >= PastMobM)))
                        {
                            Steer(v, _runDir);
                            return;
                        }
                    }
                    else if (to.Length() > WaypointM[_waypoint])
                    {
                        if (mob != _target)
                        {
                            _target = mob;
                            GD.Print($"{Tag} t={_t:F3} approach target {mob.RawMobType} wire={mob.WireId} at {to.Length():F1} m hero={hero.GlobalPosition}");
                        }
                        Steer(v, to.Normalized());
                        return;
                    }
                    Stick(v, Vector2.Zero);
                    if (_waypoint < WaypointM.Length)
                    {
                        Stick(v, Vector2.Zero);
                        Vector3 lag = em.OwnPlayerServerPosition - hero.GlobalPosition;
                        if (new Vector2(lag.X, lag.Z).Length() <= SyncedM)
                        {
                            GD.Print($"{Tag} t={_t:F3} server copy caught up {to.Length():F1} m from {mob.RawMobType}");
                            _waypoint++;
                            _runDir = to.Normalized();
                        }
                        return;
                    }
                    LockNearest(v);
                    GD.Print($"{Tag} t={_t:F3} in melee range of {mob.RawMobType} wire={mob.WireId} at {to.Length():F1} m, server copy at {ServerDist(em, mob):F1} m, standing still");
                    Enter(Phase.AwaitHit);
                    _standingDrop = false;
                    if (_awaitSince < 0)
                        _awaitSince = _t;
                    break;
                }
                case Phase.AwaitHit:
                {
                    Stick(v, Vector2.Zero);
                    if (_t - _awaitSince > _hitTimeout)
                    {
                        Fail($"no standing hit within {_hitTimeout:F0} s");
                        return;
                    }
                    EntityView? near = NearestLiveMob(em, hero);
                    float dist = near == null ? float.PositiveInfinity : Flat(near, hero).Length();
                    if (dist > MeleeReachM)
                    {
                        Enter(Phase.Approach);
                        return;
                    }
                    // The first damage taken with the stick released starts the clock; the answer is measured from it.
                    if (hpDropped && !_standingDrop)
                    {
                        _standingDrop = true;
                        _standingHitAt = _t;
                    }
                    if (_standingDrop && anim?.CurrentState == AnimationController.StateHit)
                    {
                        Event("standing_hit", $"state={anim.CurrentState} clip={anim.CurrentClip} hp={em.OwnPlayerHealth:F0} still={_t - _phaseAt:F3}s nearest={near!.WireId} dist={dist:F2}m server_dist={ServerDist(em, near):F2}m");
                        Enter(Phase.Fight);
                        _press = RetryPressSec;
                    }
                    break;
                }
                case Phase.Fight:
                    _press += delta;
                    EntityView? foe = NearestLiveMob(em, hero);
                    Vector3 toFoe = foe == null ? Vector3.Zero : Flat(foe, hero);
                    float foeDist = foe == null ? float.PositiveInfinity : toFoe.Length();
                    _closing = foe != null && foeDist > (_closing ? ApproachStopM : MeleeReachM);
                    if (_closing)
                        Steer(v, toFoe.Normalized());
                    else
                        Stick(v, Vector2.Zero);
                    if (foe == null || foeDist > MeleeReachM)
                        return;
                    // Nothing waits before the first blow lands; later presses wait out the cooldown and any shove past the server's reach.
                    bool ready = _contactAt < 0 || (ServerDist(em, foe) <= ServerReachM && _t - _contactAt >= CooldownPressSec);
                    if (_press >= RetryPressSec && ready)
                    {
                        _press = 0;
                        LockNearest(v);
                        Event("attack_press", $"state={anim?.CurrentState} clip={anim?.CurrentClip} upper={anim?.IsUpperBodyAttackActive} hp={em.OwnPlayerHealth:F0} dist={toFoe.Length():F2}m server_dist={ServerDist(em, foe):F2}m");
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

        static Vector3 Flat(EntityView mob, Node3D hero)
        {
            Vector3 to = mob.Root.GlobalPosition - hero.GlobalPosition;
            to.Y = 0;
            return to;
        }

        /// The server measures melee reach from its own copy of the hero, which every mob hit shoves back.
        static float ServerDist(EntityManager em, EntityView mob)
        {
            Vector3 to = mob.Root.GlobalPosition - em.OwnPlayerServerPosition;
            return new Vector2(to.X, to.Z).Length();
        }

        // The game keeps the target it locked at connect, which may be far away; a player would tap the mob in front.
        static void LockNearest(VerticalSliceRoot v) => typeof(VerticalSliceRoot).GetMethod("LockNearestServerMob", F)!.Invoke(v, null);

        // The stick is camera-relative.
        void Steer(VerticalSliceRoot v, Vector3 dir)
        {
            float yaw = (float)typeof(VerticalSliceRoot).GetField("_cameraYaw", F)!.GetValue(v)!;
            var camRight = new Vector3(Mathf.Cos(yaw), 0, -Mathf.Sin(yaw));
            var camForward = new Vector3(-Mathf.Sin(yaw), 0, -Mathf.Cos(yaw));
            Stick(v, new Vector2(dir.Dot(camRight), -dir.Dot(camForward)));
        }

        static EntityView? NearestLiveMob(EntityManager em, Node3D hero) =>
            em.Views.Values
                .Where(x => x.Kind == EntityKind.Mob && x.Alive && GodotObject.IsInstanceValid(x.Root))
                .OrderBy(x => x.Root.GlobalPosition.DistanceSquaredTo(hero.GlobalPosition))
                .FirstOrDefault();

        /// <summary>swing_start: a new attack clip is playing, with the delay from the standing hit on the first one.</summary>
        void TrackSwing(AnimationController? anim)
        {
            string swing = anim == null ? "" : anim.IsUpperBodyAttackActive ? anim.UpperBodyAttackClip : anim.CurrentState == AnimationController.StateAttack ? anim.CurrentClip : "";
            if (swing != "" && swing != _swing && _phase == Phase.Fight)
            {
                _swingAt = _t;
                bool first = !_answered;
                _answered = true;
                Event("swing_start", $"clip={swing} upper={anim!.IsUpperBodyAttackActive}" + (first ? $" after_standing_hit={_t - _standingHitAt:F3}s" : ""));
                if (first && _t - _standingHitAt > MaxAnswerSec)
                    Fail($"the standing hit was answered after {_t - _standingHitAt:F3} s (max {MaxAnswerSec})");
            }
            _swing = swing;
        }

        /// <summary>
        /// attack_contact: a mob's server HP drops while the hero fights, the frame the damage number appears. The server picks whom a swing hits,
        /// so with overlapping mobs it can be a neighbour of the locked target (locked=False).
        /// number_minus_visual is that frame minus the moment the blade visibly lands: swing start + VisualContactSec.
        /// </summary>
        void TrackContacts(EntityManager em, Node3D hero, string targetWireId)
        {
            foreach (var (id, view) in em.Views)
            {
                if (view.Kind != EntityKind.Mob)
                    continue;
                float hp = view.CurrentHealth;
                if (_phase == Phase.Fight && _mobHp.TryGetValue(id, out float before) && hp < before &&
                    GodotObject.IsInstanceValid(view.Root))
                {
                    bool first = _contactAt < 0;
                    _contactAt = _t;
                    double gap = _t - _swingAt - VisualContactSec;
                    Event("attack_contact", $"mob={id} locked={view.WireId.ToString() == targetWireId} type={view.RawMobType} hp={before:F0}->{hp:F0} dist={view.Root.GlobalPosition.DistanceTo(hero.GlobalPosition):F2}m swing={_swing} since_swing={_t - _swingAt:F3}s number_minus_visual={gap:F3}s");
                    if (first && Math.Abs(gap) > MaxNumberGapSec)
                        Fail($"the first damage number is {gap:F3} s from the blade contact (max {MaxNumberGapSec})");
                }
                _mobHp[id] = hp;
            }
        }
    }
}
