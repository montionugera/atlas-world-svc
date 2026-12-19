using System;
using System.Collections.Generic;
using Godot;
using AtlasWorld.Client.Net;

namespace AtlasWorld.Client.World
{
    /// F-444: both roots against a recording sender. Run by <see cref="AnimationVerify"/>.
    internal static class PlaytestInputVerify
    {
        private static readonly Vector3 North = new(0f, 0f, -1f);

        private sealed class Wire
        {
            public readonly ServerRsConnection Connection = new();
            public readonly List<(float X, float Y, bool Attack)> Sent = new();
            public bool Accept = true;
            public int Attempts;
            public ulong NowMs = 1000;

            public Wire()
            {
                Connection.TestClockMs = () => NowMs;
                Connect();
            }

            public void Connect() => Connection.TestTransport = (x, y, attack) =>
            {
                Attempts++;
                if (Accept) Sent.Add((x, y, attack));
                return Accept;
            };

            public int Stops => Sent.FindAll(p => p is { X: 0f, Y: 0f, Attack: false }).Count;
            public bool EndsStopped => Sent.Count > 0 && Sent[^1] is { X: 0f, Y: 0f };
        }

        /// server-rs/src/net/ws.rs InputRateLimiter: 60 packets/s, burst 30.
        private static int Flicker(Wire wire, Action<bool> frame)
        {
            const int fps = 181, seconds = 120;
            double tokens = 30, lastRefillMs = 0;
            int dropped = 0;
            wire.NowMs += 1000;
            ulong start = wire.NowMs;
            wire.Connection.TestTransport = (x, y, attack) =>
            {
                double now = wire.NowMs - start;
                tokens = Math.Min(30, tokens + (now - lastRefillMs) * 0.060);
                lastRefillMs = now;
                wire.Attempts++;
                if (tokens < 1) { dropped++; return true; } // a server drop is invisible to the client
                tokens -= 1;
                wire.Sent.Add((x, y, attack));
                return true;
            };
            wire.Sent.Clear();
            wire.Attempts = 0;
            for (int i = 0; i < fps * seconds; i++)
            {
                wire.NowMs = start + (ulong)(i * 1000L / fps);
                frame(i % 2 == 0);
            }
            frame(false);
            wire.Connect();
            return dropped;
        }

        public static int Run(Node host, Func<string, bool, int> report)
        {
            // An escaped exception would leave the probe running until the timeout.
            try
            {
                return RunCases(host, report);
            }
            catch (Exception ex)
            {
                foreach (string line in ex.ToString().Split('\n'))
                    GD.Print($"[AnimationVerify]   TRACE {line}");
                return report("F-444 cases threw", false);
            }
        }

        private static int RunCases(Node host, Func<string, bool, int> report)
        {
            var scene = ResourceLoader.Load<PackedScene>("res://scenes/PlaytestSandbox.tscn");
            if (scene?.Instantiate() is not PlaytestSandboxRoot sandbox)
                return report("F-444 PlaytestSandbox instances", false);
            host.AddChild(sandbox);
            AnimationController? anim = sandbox.AvatarAnimation;
            if (anim == null || !anim.IsCombatMapped)
                return report("F-444 sandbox avatar is combat-mapped", false);

            int failures = 0;
            var wire = new Wire();
            sandbox.UseTestConnection(wire.Connection);

            void Idle(float dt = 1f) => sandbox.StepMovement(Vector3.Zero, dt);
            void Walk(int frames, int fps)
            {
                for (int i = 0; i < frames; i++)
                {
                    wire.NowMs += (ulong)(1000 / fps);
                    sandbox.StepMovement(North, 1f / fps);
                }
            }
            bool Press()
            {
                int before = sandbox.AcceptedSwings;
                sandbox.TriggerSandboxAttack();
                return sandbox.AcceptedSwings > before;
            }
            void Settle()
            {
                anim.ClearUpperBodyAttack();
                anim.Update(isAlive: false, velocity: Vector3.Zero, isAttacking: false);
                anim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                Idle();
            }

            // H1: real frame sequences.
            foreach (int fps in new[] { 60, 120 })
            {
                int due = fps * 4 / 5;
                Settle();
                failures += report($"sandbox {fps} fps: standing swing accepted", Press());
                Walk(due - 1, fps);
                failures += report($"sandbox {fps} fps: moving press blocked at frame {due - 1}", !Press());
                Walk(1, fps);
                failures += report($"sandbox {fps} fps: moving press accepted at frame {due} (800 ms)", Press());
            }
            Settle();
            failures += report("sandbox: standing combo presses inside the cooldown are accepted", Press() && Press());

            // M1: A at 0.0 s, B queued at 0.4 s, walking from 0.5 s.
            Settle();
            Press();
            for (int i = 0; i < 24; i++) sandbox.StepMovement(Vector3.Zero, 1f / 60f);
            Press();
            failures += report("sandbox: second standing press is queued", anim.HasPendingAttack);
            for (int i = 0; i < 6; i++) sandbox.StepMovement(Vector3.Zero, 1f / 60f);
            Walk(17, 60);
            failures += report("sandbox: queued swing still waits at 783 ms", anim.HasPendingAttack);
            Walk(1, 60);
            failures += report("sandbox: queued swing starts at 800 ms", !anim.HasPendingAttack);
            Walk(47, 60);
            failures += report("sandbox: cooldown runs from the queued swing's start (blocked 783 ms later)", !Press());
            Walk(1, 60);
            failures += report("sandbox: accepted 800 ms after the queued swing started", Press());

            // H2: normal, throttled, failed and teleport stops.
            Settle();
            wire.Sent.Clear();
            wire.NowMs += 100;
            Walk(1, 60);
            Idle();
            Idle();
            failures += report($"sandbox: release sends exactly one stop ({wire.Stops})", wire.Stops == 1 && wire.EndsStopped);
            wire.Sent.Clear();
            wire.NowMs += 100;
            Walk(1, 60);
            sandbox.StepMovement(North, 0.001f);
            Idle();
            failures += report("sandbox: stop right after a throttled move is delivered", wire.Stops == 1 && wire.EndsStopped);
            wire.Sent.Clear();
            Walk(3, 60);
            wire.Accept = false;
            Idle();
            wire.Connection.FlushPendingStop();
            wire.Accept = true;
            wire.Connection.FlushPendingStop();
            wire.Connection.FlushPendingStop();
            failures += report("sandbox: rejected stop is retried until accepted, once", wire.Stops == 1 && wire.EndsStopped);
            foreach ((string key, Action teleport) in new (string, Action)[] {
                ("T", () => sandbox.TeleportToLandmark(0)), ("B", () => sandbox.TeleportToBatch1Arena(0)) })
            {
                wire.Sent.Clear();
                Walk(3, 60);
                teleport();
                failures += report($"sandbox: teleport {key} while moving sends an immediate stop", wire.Stops == 1 && wire.EndsStopped);
            }

            // M3: one second at 144 fps.
            int Rate(Action<int> frame)
            {
                wire.Sent.Clear();
                wire.Attempts = 0;
                wire.NowMs += 1000;
                ulong start = wire.NowMs;
                for (int i = 0; i < 144; i++)
                {
                    wire.NowMs = start + (ulong)(i * 1000 / 144);
                    frame(i);
                }
                return wire.Attempts;
            }
            int steady = Rate(_ => sandbox.StepMovement(North, 1f / 144f));
            failures += report($"sandbox: 144 fps steady move sends {steady} packets/s (25..31)", steady is >= 25 and <= 31);
            Idle();
            failures += report("sandbox: final stop delivered", wire.EndsStopped);
            int flicker = Rate(i => sandbox.StepMovement(i % 2 == 0 ? North : Vector3.Zero, 1f / 144f));
            failures += report($"sandbox: 144 fps move/stop flicker sends {flicker} packets/s (<= 60)", flicker <= 60);
            failures += report("sandbox: flicker ends stopped", wire.EndsStopped);
            Idle();
            int lost = Flicker(wire, move => sandbox.StepMovement(move ? North : Vector3.Zero, 1f / 181f));
            failures += report($"sandbox: 120 s of 181 fps flicker, {wire.Attempts / 120.0:F1} packets/s, {lost} dropped, ends stopped",
                lost == 0 && wire.Attempts is >= 120 * 50 and < 120 * 60 && wire.EndsStopped);

            failures += RunSlice(host, report, anim);
            sandbox.QueueFree();
            wire.Connection.Free();
            return failures;
        }

        /// FF-20261219-cf9e729b2edd: a delivered attack is always followed by a delivered release.
        private static int RunRelease(Func<string, bool, int> report, VerticalSliceRoot slice, Wire wire)
        {
            int failures = 0;
            slice.UseTestWorld();
            var forward = new Vector2(0f, -1f);

            void Frame(ulong atMs, Vector2 intent)
            {
                wire.NowMs = atMs;
                slice.SetMoveIntentForTest(intent);
                slice._Process(1.0 / 144.0);
            }
            ulong AttackWhileMoving()
            {
                wire.Connection.ForgetMovement();
                slice.DropUnsentAttack();
                for (int i = 0; i < 200; i++) Frame(wire.NowMs + 7, Vector2.Zero);
                wire.Sent.Clear();
                ulong t = wire.NowMs + 1000;
                Frame(t, forward);
                wire.NowMs = t + 7;
                slice.TriggerAttack();
                Frame(t + 7, forward);
                return t;
            }
            int Attacks() => wire.Sent.FindAll(p => p.Attack).Count;
            bool Released() => Attacks() == 1 && !wire.Sent[^1].Attack && !wire.Connection.AttackReleasePending;

            ulong start = AttackWhileMoving();
            failures += report("slice _Process: moving attack is delivered and its release is owed",
                wire.Sent.Count == 2 && Attacks() == 1 && wire.Connection.AttackReleasePending);
            Frame(start + 14, Vector2.Zero);
            failures += report("slice _Process: idle 7 ms later releases at once, one attack", Released());

            start = AttackWhileMoving();
            for (ulong ms = 14; ms <= 98; ms += 7) Frame(start + ms, forward);
            failures += report("slice _Process: continued movement releases, one attack", Released());

            start = AttackWhileMoving();
            wire.Accept = false;
            Frame(start + 100, forward);
            Frame(start + 107, Vector2.Zero);
            failures += report("slice _Process: rejected move and stop keep the release pending",
                wire.Connection.AttackReleasePending);
            wire.Accept = true;
            wire.Connection.FlushPendingStop();
            wire.Connection.FlushPendingStop();
            failures += report("slice _Process: rejected release is retried until accepted, once",
                Released() && wire.Sent.Count == 3);

            wire.Connection.ForgetMovement();
            slice.DropUnsentAttack();
            for (int i = 0; i < 200; i++) Frame(wire.NowMs + 7, Vector2.Zero);
            wire.Sent.Clear();
            slice.SetAvatarMovingForTest(false);
            slice.TriggerAttack();
            wire.Accept = false;
            for (int i = 0; i < 100; i++) Frame(wire.NowMs + 7, Vector2.Zero);
            wire.Accept = true;
            wire.Connection.FlushPendingStop();
            failures += report("slice _Process: standing release rejected at timer expiry is retried", Released());

            start = AttackWhileMoving();
            wire.Accept = false;
            Frame(start + 14, Vector2.Zero);
            wire.Accept = true;
            wire.Connection.ForgetMovement();
            slice.DropUnsentAttack();
            int sent = wire.Sent.Count;
            wire.Connection.FlushPendingStop();
            for (int i = 0; i < 100; i++) Frame(wire.NowMs + 7, Vector2.Zero);
            failures += report("slice _Process: disconnect clears the pending release",
                !wire.Connection.AttackReleasePending && wire.Sent.Count == sent);
            return failures;
        }

        private static int RunSlice(Node host, Func<string, bool, int> report, AnimationController anim)
        {
            int failures = 0;
            var wire = new Wire();
            var slice = new VerticalSliceRoot();
            slice.UseTestRig(wire.Connection, anim);

            void Frames(int count, int fps, bool moving)
            {
                for (int i = 0; i < count; i++)
                {
                    slice.StepAttackClock(1f / fps);
                    anim.Update(isAlive: true, velocity: moving ? North * 3f : Vector3.Zero, isAttacking: false);
                }
            }
            bool Press(bool moving)
            {
                slice.SetAvatarMovingForTest(moving);
                int before = slice.AcceptedSwings;
                slice.TriggerAttack();
                return slice.AcceptedSwings > before;
            }
            int Attacks() => wire.Sent.FindAll(p => p.Attack).Count;
            void Settle()
            {
                anim.Update(isAlive: false, velocity: Vector3.Zero, isAttacking: false);
                anim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                Frames(120, 60, false);
                wire.Sent.Clear();
            }

            foreach (int fps in new[] { 60, 120 })
            {
                int due = fps * 4 / 5;
                Settle();
                failures += report($"slice {fps} fps: standing swing accepted and sent", Press(false) && Attacks() == 1);
                Frames(due - 1, fps, true);
                failures += report($"slice {fps} fps: moving press blocked at frame {due - 1}", !Press(true));
                Frames(1, fps, true);
                failures += report($"slice {fps} fps: moving press accepted and sent at frame {due}", Press(true) && Attacks() == 2);
            }

            Settle();
            Press(false);
            Frames(24, 60, false);
            failures += report("slice: standing combo press is queued", Press(false) && anim.HasPendingAttack);
            Frames(6, 60, false);
            Frames(17, 60, true);
            failures += report("slice: queued swing still waits at 783 ms", anim.HasPendingAttack && Attacks() == 1);
            Frames(1, 60, true);
            bool startedAt48 = !anim.HasPendingAttack && anim.IsUpperBodyAttackActive;
            Frames(1, 60, true);
            failures += report("slice: queued swing starts at frame 48 (800 ms)", startedAt48);
            failures += report("slice: its packet is delivered by frame 49", Attacks() == 2);

            // M2: the swing cooldown holds offline and on a rejected send; delivery retries on its own.
            bool SecondTapBlocked()
            {
                if (!Press(true)) return false;
                for (int i = 0; i < 6; i++) anim.AdvanceUpperBody(1.0 / 60.0);
                Frames(6, 60, true);
                string clip = anim.UpperBodyAttackClip;
                double time = anim.UpperBodyAttackTime;
                bool blocked = !Press(true);
                // Tolerance: six summed frames land a hair under 0.1 s.
                return blocked && time >= 0.1 - 1e-6 && anim.UpperBodyAttackTime == time && anim.UpperBodyAttackClip == clip;
            }

            Settle();
            wire.Accept = false;
            failures += report("slice: rejected send, second moving tap at 100 ms is blocked, clip not reset", SecondTapBlocked());
            failures += report("slice: rejected send delivers nothing", wire.Sent.Count == 0);
            wire.Accept = true;
            Frames(1, 60, true);
            failures += report("slice: rejected attack is delivered once on retry", Attacks() == 1);

            Settle();
            wire.Connection.TestTransport = null;
            failures += report("slice: offline, second moving tap at 100 ms is blocked, clip not reset", SecondTapBlocked());
            failures += report("slice: offline sends nothing", wire.Sent.Count == 0);

            Settle();
            Press(false);
            Frames(24, 60, false);
            Press(false);
            wire.Connect();
            Frames(90, 60, true);
            failures += report("slice: offline standing combo leaks no attack after connect", Attacks() == 0);

            Settle();
            wire.Accept = false;
            Press(false);
            slice.DropUnsentAttack();
            wire.Accept = true;
            Frames(2, 60, false);
            failures += report("slice: disconnect drops the unsent attack", Attacks() == 0);

            // M3: same budget through the slice's movement path.
            foreach (bool flicker in new[] { false, true })
            {
                wire.Sent.Clear();
                wire.NowMs += 1000;
                ulong start = wire.NowMs;
                wire.Attempts = 0;
                for (int i = 0; i < 144; i++)
                {
                    wire.NowMs = start + (ulong)(i * 1000 / 144);
                    slice.SendMoveIntent(flicker && i % 2 == 1 ? Vector2.Zero : Vector2.Up);
                }
                int rate = wire.Attempts;
                slice.SendMoveIntent(Vector2.Zero);
                failures += report($"slice: 144 fps {(flicker ? "flicker" : "steady")} sends {rate} packets/s (<= 60), ends stopped",
                    rate is >= 25 and <= 60 && wire.EndsStopped);
            }

            int lost = Flicker(wire, move => slice.SendMoveIntent(move ? Vector2.Up : Vector2.Zero));
            failures += report($"slice: 120 s of 181 fps flicker, {wire.Attempts / 120.0:F1} packets/s, {lost} dropped, ends stopped",
                lost == 0 && wire.Attempts is >= 120 * 50 and < 120 * 60 && wire.EndsStopped);

            failures += RunRelease(report, slice, wire);

            slice.Free();
            wire.Connection.Free();
            return failures;
        }
    }
}
