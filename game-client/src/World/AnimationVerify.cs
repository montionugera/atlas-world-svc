using System.Collections.Generic;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Headless self-check for <see cref="AnimationController"/>. There is no xunit/nunit
    /// harness in this client, so verification follows the project's env-gated probe
    /// pattern: <c>GameRoot</c> runs this when <c>ATLAS_VERIFY_ANIM=1</c>, it exercises the
    /// controller against a real seed glTF (loaded through the committed manifest, so the
    /// clip names are the ACTUAL ones on the model, not a fixture), prints per-case
    /// <c>PASS</c>/<c>FAIL</c> lines and a verdict, and returns a process exit code
    /// (0 = all pass, 1 = any fail).
    ///
    /// Covers: idle/walk/sprint speed thresholds, dead → die, attacking → attack-melee-right,
    /// priority ordering (dead beats attacking beats speed), and that a missing/overridden
    /// clip name never throws.
    /// </summary>
    public static class AnimationVerify
    {
        public static int Run(Node host)
        {
            GD.Print("[AnimationVerify] BEGIN");
            int failures = 0;

            AssetRegistry? reg = AssetRegistry.Instance;
            if (reg == null)
            {
                GD.PrintErr("[AnimationVerify]   FAIL  AssetRegistry autoload not ready");
                GD.PrintErr("[AnimationVerify] RESULT: FAIL (registry unavailable)");
                return 1;
            }

            PackedScene scene = reg.Resolve(EntityKeys.Player, out ResolveTier tier);
            failures += Report($"player resolves to a real glTF tier (tier={tier})", tier != ResolveTier.Capsule);

            if (scene.Instantiate() is not Node3D modelRoot)
            {
                GD.PrintErr("[AnimationVerify]   FAIL  player scene did not instance a Node3D");
                GD.PrintErr("[AnimationVerify] RESULT: FAIL (bad instance)");
                return 1;
            }
            host.AddChild(modelRoot);

            var overrides = reg.ResolveAnimOverrides(EntityKeys.Player);
            string Clip(string state, string fallback) =>
                overrides.TryGetValue(state, out string? mapped) && mapped != null ? mapped : fallback;
            var anim = new AnimationController(modelRoot, overrides);
            failures += Report("AnimationController found a real AnimationPlayer", anim.HasPlayer);

            // still → idle (looped)
            anim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
            failures += ReportClip(modelRoot, "still → idle", Clip("idle", "idle"));

            // moving, below sprint threshold → walk
            anim.Update(isAlive: true, velocity: new Vector3(0.5f, 0f, 0f), isAttacking: false);
            failures += ReportClip(modelRoot, "moving (slow) → walk", Clip("walk", "walk"));

            // moving, above sprint threshold → sprint
            anim.Update(isAlive: true, velocity: new Vector3(12f, 0f, 0f), isAttacking: false);
            failures += ReportClip(modelRoot, "moving (fast) → sprint", Clip("run", "sprint"));

            // F-184: the player's real run speed (client formula, 0 AGI = 3 m/s (1 unit = 1 m, F-185))
            // must pick the run clip, not idle or walk.
            double runMps = AtlasWorld.Client.UI.MetaFormulas.Derived(1, 1, 0, 1, 1, 1, null).maxMoveSpeed;
            failures += Report($"client run speed mirrors server: {runMps} m/s == 3 m/s (1 unit = 1 m, F-185)", System.Math.Abs(runMps - 3.0) < 1e-6);
            anim.Update(isAlive: true, velocity: new Vector3((float)runMps, 0f, 0f), isAttacking: false);
            failures += ReportClip(modelRoot, "player run speed 3 m/s → sprint (run), not idle/walk", Clip("run", "sprint"));

            // attacking beats speed (combat-mapped avatars use Attack() + upper-body overlay while moving)
            if (anim.IsCombatMapped)
            {
                anim.Attack();
                anim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: true);
                failures += ReportClip(modelRoot, "attacking (standing, combat-mapped) → attack", Clip("attack", "attack-melee-right"));
                anim.Update(isAlive: true, velocity: new Vector3(12f, 0f, 0f), isAttacking: true);
                failures += Report($"attacking (while moving, combat-mapped) → upper-body attack (IsUpperBodyAttackActive={anim.IsUpperBodyAttackActive})", anim.IsUpperBodyAttackActive);
            }
            else
            {
                anim.Update(isAlive: true, velocity: new Vector3(12f, 0f, 0f), isAttacking: true);
                failures += ReportClip(modelRoot, "attacking (while moving) → attack", Clip("attack", "attack-melee-right"));
            }

            // F-444: moving swings obey the server's 0.8 s cooldown; standing presses are never blocked.
            failures += Report("moving press at 0.79 s is blocked", AnimationController.IsMovingSwingBlocked(true, 0.79f));
            failures += Report("moving press at 0.80 s is accepted", !AnimationController.IsMovingSwingBlocked(true, 0.80f));
            failures += Report("standing press inside the cooldown still queues the chain", !AnimationController.IsMovingSwingBlocked(false, 0.1f));
            if (anim.IsCombatMapped)
            {
                var run = new Vector3(12f, 0f, 0f);
                anim.ClearUpperBodyAttack();
                anim.HoldMovingSwing = true;
                anim.Attack();
                anim.Update(isAlive: true, velocity: run, isAttacking: true);
                failures += Report("queued press waits when the hero moves inside the cooldown",
                    anim.HasPendingAttack && !anim.IsUpperBodyAttackActive);
                anim.HoldMovingSwing = false;
                anim.Update(isAlive: true, velocity: run, isAttacking: true);
                failures += Report("queued press swings once the cooldown is over",
                    !anim.HasPendingAttack && anim.IsUpperBodyAttackActive);
            }

            // F-444: per-frame movement at 144 fps must stay under the server's 60 packets/s.
            ulong lastMs = 0;
            int sent = 0;
            for (int frame = 0; frame < 144; frame++)
                if (AtlasWorld.Client.Net.ServerRsConnection.TryTakeStreamSlot(1000 + (ulong)(frame * 1000 / 144), ref lastMs))
                    sent++;
            failures += Report($"1 s of 144 fps movement sends {sent} packets (25..31)", sent is >= 25 and <= 31);

            // dead beats attacking and speed
            anim.Update(isAlive: false, velocity: new Vector3(12f, 0f, 0f), isAttacking: true);
            failures += ReportClip(modelRoot, "dead (while attacking+moving) → death", Clip("death", "die"));

            // Edge-triggered: repeating the SAME dead state does not restart the one-shot —
            // CurrentAnimation stays "die" (this also proves the no-op path doesn't throw).
            anim.Update(isAlive: false, velocity: Vector3.Zero, isAttacking: false);
            failures += ReportClip(modelRoot, "dead again (edge-trigger no-op) → still death", Clip("death", "die"));

            modelRoot.QueueFree();

            // A clip override that names a nonexistent animation must never throw — it warns
            // once and leaves that frame's animation state untouched.
            {
                var overrideMap = new Dictionary<string, string> { ["idle"] = "definitely_not_a_real_clip" };
                if (scene.Instantiate() is not Node3D brokenModel)
                {
                    failures += Report("missing-clip fixture instantiated", false);
                }
                else
                {
                    host.AddChild(brokenModel);
                    var brokenAnim = new AnimationController(brokenModel, overrideMap);
                    bool threw = false;
                    try
                    {
                        brokenAnim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                    }
                    catch
                    {
                        threw = true;
                    }
                    failures += Report("missing/overridden clip never throws", !threw);
                    brokenModel.QueueFree();
                }
            }

            if (failures == 0)
                GD.Print("[AnimationVerify] RESULT: PASS (all cases)");
            else
                GD.PrintErr($"[AnimationVerify] RESULT: FAIL ({failures} case(s))");

            return failures == 0 ? 0 : 1;
        }

        private static int ReportClip(Node3D modelRoot, string label, string expectedClip)
        {
            AnimationPlayer? player = FindPlayer(modelRoot);
            bool ok = player != null && player.IsPlaying() && player.CurrentAnimation == expectedClip;
            string got = player?.CurrentAnimation ?? "<no player>";
            return Report($"{label} (CurrentAnimation={got}, IsPlaying={player?.IsPlaying()})", ok);
        }

        private static AnimationPlayer? FindPlayer(Node node)
        {
            if (node is AnimationPlayer player)
                return player;
            foreach (Node child in node.GetChildren())
            {
                AnimationPlayer? found = FindPlayer(child);
                if (found != null)
                    return found;
            }
            return null;
        }

        private static int Report(string name, bool ok)
        {
            GD.Print($"[AnimationVerify]   {(ok ? "PASS" : "FAIL")}  {name}");
            return ok ? 0 : 1;
        }
    }
}
