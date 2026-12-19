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

            failures += RunSlice(host, report, anim);
            sandbox.QueueFree();
            wire.Connection.Free();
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
            Frames(2, 60, true);
            failures += report("slice: queued swing starts and is sent at 800 ms", !anim.HasPendingAttack && Attacks() == 2);

            // M2: rejected and disconnected sends.
            Settle();
            wire.Accept = false;
            Press(true);
            failures += report("slice: rejected send does not consume the moving cooldown", Press(true));
            wire.Accept = true;
            Frames(1, 60, true);
            failures += report("slice: rejected attack is delivered once on retry", Attacks() == 1);
            Settle();
            wire.Connection.TestTransport = null;
            failures += report("slice: disconnected swing does not consume the moving cooldown", Press(true) && Press(true));
            wire.Connect();
            Frames(2, 60, true);
            failures += report("slice: no stale attack after reconnect", Attacks() == 0);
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

            slice.Free();
            wire.Connection.Free();
            return failures;
        }
    }
}
