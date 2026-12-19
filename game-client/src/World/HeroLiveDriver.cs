using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Atlas.Protocol;
using AtlasWorld.Client.Net;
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
    /// 2. Then answers that first hit on the next frame, only inside MeleeReachM, so a press is a swing and never the game's auto-approach run.
    ///    It keeps the locked mob while that one lives in reach, then locks the nearest, and presses at the server's 0.8 s attack cooldown until the server says dead.
    ///    A first swing later than MaxAnswerSec quits 1. So does ANY melee damage that is not on the mob the swing was aimed at, lands more than
    ///    MaxNumberGapSec from the blade's contact, or falls more than MaxFaceErrDeg off the hero's facing; so does a swing that hits nothing or a hit without a swing.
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
        const float MeleeReachM = 2.2f, ApproachStopM = 1f, ServerReachM = 4f, OpeningLegEndX = -20f, SyncedM = 0.9f;
        // The copy trails by up to SyncedM, so at both it waits outside the beetle's ~5.4 m strike range. PastMobM keeps the hero inside MeleeReachM; bodies keep the server copy 2.6 m or more away.
        static readonly float[] WaypointM = { 10f, 5.5f };
        const float PastMobM = 2f, CopyInReachM = 2.8f;
        int _waypoint;
        Vector3 _runDir;
        /// Every attack clip lands its blow 0.25 s after it starts (contactSec / speed in humanoid_f_v1.playback.json).
        const double VisualContactSec = 0.25, ImpactFollowThroughSec = 0.32, MaxAnswerSec = 0.1, MaxNumberGapSec = 0.3;
        const float MaxFaceErrDeg = 35f;
        /// The server's 0.8 s attack cooldown (simulation.rs) plus one 50 ms tick, so no press arrives early.
        const double CooldownPressSec = 0.85;
        enum Phase { Approach, AwaitHit, Fight, Dead, Revived }

        Phase _phase = Phase.Approach;
        ulong _startMs;
        double _t, _press, _phaseAt, _deadAt = -1, _revAt = -1, _timeout, _hitTimeout;
        bool _wasAlive = true, _peacefulOff;
        readonly Dictionary<string, float> _mobHp = new();
        // One entry per hit event our hero landed, until the frame that looks at its target.
        readonly List<Hit> _hits = new();
        ServerRsConnection? _wired;
        double _approachLogAt = -1, _awaitSince = -1, _standingHitAt = -1, _swingAt = -1, _impactCheckAt = -1;
        float _lastHp = float.PositiveInfinity;
        string _swing = "", _swingTarget = "", _impactVictimId = "";
        Vector3 _impactVictimPos;
        bool _impactChecked = true;
        int _presses, _contacts, _deflected, _impactChecks, _impactIncomplete;
        float _meleeDrop;
        double _worstGap;
        float _worstFace;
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
            AnimationController? anim = (AnimationController?)typeof(VerticalSliceRoot).GetField("_playerAnimController", F)!.GetValue(v);
            if (_wired == null)
            {
                _wired = v.Connection;
                _wired.RawSnapshotReceived += OnSnapshot;
            }
            TrackSwing(anim);
            TrackContacts(em, hero);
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
                if (!_impactChecked)
                {
                    _impactIncomplete++;
                    _impactChecked = true;
                    Event("impact_face_check_incomplete", $"mob={_impactVictimId} reason=server_dead remaining={_impactCheckAt - _t:F3}s");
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
                        _press = CooldownPressSec;
                    }
                    break;
                }
                case Phase.Fight:
                    _press += delta;
                    if (!_impactChecked && _t >= _impactCheckAt)
                    {
                        _impactChecked = true;
                        _impactChecks++;
                        Vector3 toVictim = _impactVictimPos - hero.GlobalPosition;
                        toVictim.Y = 0;
                        float yaw = hero.GlobalRotation.Y;
                        float impactFaceErr = toVictim.LengthSquared() > 1e-4f
                            ? Mathf.RadToDeg(new Vector3(Mathf.Sin(yaw), 0, Mathf.Cos(yaw)).AngleTo(toVictim))
                            : 0f;
                        _worstFace = Math.Max(_worstFace, impactFaceErr);
                        Event("impact_face_check", $"mob={_impactVictimId} since_swing={_t - _swingAt:F3}s face_err_deg={impactFaceErr:F1}");
                        if (!(impactFaceErr <= MaxFaceErrDeg))
                        {
                            Fail($"at blade impact the hero faces {impactFaceErr:F1} deg away from {_impactVictimId} (max {MaxFaceErrDeg})");
                            return;
                        }
                    }
                    if (_swingAt >= 0 && _t - _swingAt < ImpactFollowThroughSec)
                    {
                        Stick(v, Vector2.Zero);
                        return;
                    }
                    EntityView? foe = LockedInReach(v, em, hero) ?? NearestLiveMob(em, hero);
                    Vector3 toFoe = foe == null ? Vector3.Zero : Flat(foe, hero);
                    float foeDist = foe == null ? float.PositiveInfinity : toFoe.Length();
                    _closing = foe != null && foeDist > (_closing ? ApproachStopM : MeleeReachM);
                    if (_closing)
                        Steer(v, toFoe.Normalized());
                    else
                        Stick(v, Vector2.Zero);
                    if (foe == null || foeDist > MeleeReachM)
                        return;
                    // Nothing holds back the first press; later ones wait out the cooldown and any shove past the server's reach.
                    bool ready = _contactAt < 0 || (ServerDist(em, foe) <= ServerReachM && _t - _contactAt >= CooldownPressSec);
                    if (_press >= CooldownPressSec && ready)
                    {
                        if (_presses > _contacts)
                        {
                            Fail($"swing {_presses} hit nothing");
                            return;
                        }
                        _presses++;
                        _press = 0;
                        if (foe.WireId.ToString() != SelectedId(v))
                            LockNearest(v);
                        _swingTarget = SelectedId(v);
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
                        if (_contacts == 0)
                        {
                            Fail("the hero never damaged a mob");
                            return;
                        }
                        if (_impactChecks < _contacts || _impactIncomplete > 0)
                        {
                            Fail($"incomplete impact_face_check: {_impactChecks}/{_contacts} completed ({_impactIncomplete} interrupted by death)");
                            return;
                        }
                        SetProcess(false);
                        GD.Print($"{Tag} t={_t:F3} done swings={_presses} contacts={_contacts} impact_checks={_impactChecks}/{_contacts} all_locked=True deflected_bolts={_deflected} worst_number_minus_visual={_worstGap:F3}s worst_face_err={_worstFace:F1}deg");
                        GetTree().Quit(0);
                    }
                    break;
                }
            }
        }

        void OnSnapshot(WorldSnapshot snapshot) => RecordHits(snapshot, _wired!.LocalWireId, _hits);

        public override void _ExitTree()
        {
            if (_wired != null)
                _wired.RawSnapshotReceived -= OnSnapshot;
        }

        public readonly record struct Hit(uint Target, HitKind Kind, float Amount);

        static void RecordHits(WorldSnapshot snapshot, uint me, List<Hit> hits)
        {
            for (int i = 0; i < snapshot.EventsLength; i++)
                if (snapshot.Events(i) is { Kind: GameEventKind.Hit } ev && ev.SourceId == me && ev.Amount > 0f)
                    hits.Add(new Hit(ev.TargetId, ev.HitKind, ev.Amount));
        }

        /// <summary>
        /// Takes the target's queued hits and says which were sword contacts and which parried bolts. A named hit_kind counts
        /// once each with its own amount; Projectile and Skill are neither. Only when no hit is named (an old server, or no
        /// event) is the frame's whole HP drop one hit, a bolt if under half the largest melee hit and not lethal.
        /// </summary>
        static List<(bool Bolt, float Damage)> TakeHits(List<Hit> queue, uint target, float drop, float hpAfter, float largestMelee)
        {
            List<Hit> mine = queue.FindAll(h => h.Target == target);
            queue.RemoveAll(h => h.Target == target);
            if (mine.TrueForAll(h => h.Kind == HitKind.Unknown))
                return drop > 0 ? new() { (hpAfter > 0 && drop < largestMelee / 2, drop) } : new();
            return mine.Where(h => h.Kind is HitKind.Melee or HitKind.DeflectedBolt)
                .Select(h => (h.Kind == HitKind.DeflectedBolt, h.Amount))
                .ToList();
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

        static string SelectedId(VerticalSliceRoot v) => (string)typeof(VerticalSliceRoot).GetField("_selectedServerTargetId", F)!.GetValue(v)!;

        static EntityView? LockedInReach(VerticalSliceRoot v, EntityManager em, Node3D hero) =>
            em.TryGetEntityView(SelectedId(v), out EntityView? x) && x is { Alive: true } && GodotObject.IsInstanceValid(x.Root) && Flat(x, hero).Length() <= MeleeReachM ? x : null;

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
        /// attack_contact: a mob's server HP drops while the hero fights, the frame the damage number appears. locked: it is the mob the swing was aimed at
        /// (a kill clears the game's own selection before this runs, so the aim is kept from the press).
        /// deflected_bolt: a swing also parries a mob's projectile back into a mob; <see cref="TakeHits"/> tells the two apart.
        /// number_minus_visual is that frame minus the moment the blade visibly lands: swing start + VisualContactSec.
        /// </summary>
        void TrackContacts(EntityManager em, Node3D hero)
        {
            foreach (var (id, view) in em.Views)
            {
                if (view.Kind != EntityKind.Mob)
                    continue;
                float hp = view.CurrentHealth;
                float before = _mobHp.GetValueOrDefault(id, hp);
                foreach ((bool bolt, float damage) in TakeHits(_hits, view.WireId, before - hp, hp, _meleeDrop))
                {
                    if (_phase != Phase.Fight || !GodotObject.IsInstanceValid(view.Root))
                        continue;
                    if (bolt)
                    {
                        _deflected++;
                        Event("deflected_bolt", $"mob={id} type={view.RawMobType} damage={damage:F0} hp={before:F0}->{hp:F0} dist={view.Root.GlobalPosition.DistanceTo(hero.GlobalPosition):F2}m");
                        continue;
                    }
                    _meleeDrop = Math.Max(_meleeDrop, damage);
                    _contactAt = _t;
                    _contacts++;
                    _impactVictimId = id;
                    _impactVictimPos = view.Root.GlobalPosition;
                    _impactCheckAt = _swingAt + VisualContactSec;
                    _impactChecked = false;
                    bool locked = view.WireId.ToString() == _swingTarget;
                    double gap = _t - _swingAt - VisualContactSec;
                    float yaw = hero.GlobalRotation.Y;
                    float faceErr = Mathf.RadToDeg(new Vector3(Mathf.Sin(yaw), 0, Mathf.Cos(yaw)).AngleTo(Flat(view, hero)));
                    if (Math.Abs(gap) > Math.Abs(_worstGap))
                        _worstGap = gap;
                    _worstFace = Math.Max(_worstFace, faceErr);
                    Event("attack_contact", $"mob={id} locked={locked} type={view.RawMobType} hp={before:F0}->{hp:F0} dist={view.Root.GlobalPosition.DistanceTo(hero.GlobalPosition):F2}m swing={_swing} since_swing={_t - _swingAt:F3}s number_minus_visual={gap:F3}s face_err_deg={faceErr:F1}");
                    if (_contacts > _presses)
                        Fail($"hit {_contacts} on {id} came without a swing");
                    else if (!locked)
                        Fail($"damage landed on {id}, not on the locked target {_swingTarget}");
                    else if (!(Math.Abs(gap) <= MaxNumberGapSec))
                        Fail($"a damage number is {gap:F3} s from the blade contact (max {MaxNumberGapSec})");
                    else if (!(faceErr <= MaxFaceErrDeg))
                        Fail($"the hero faces {faceErr:F1} deg away from the mob hit (max {MaxFaceErrDeg})");
                }
                _mobHp[id] = hp;
            }
        }
    }
}
