using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// F-269 headless runtime probe for all 20 Batch-1 5-tier monster GLBs (Goblinoid, Wolf/Time Shard,
    /// Golem, Sporecap). Invoked by <see cref="PipelineCharVerify"/> under ATLAS_VERIFY_PIPELINE_CHAR=1.
    /// </summary>
    public static class Batch1MobVerify
    {
        public static readonly string[] AllKeys =
        {
            "mob:hobgoblin_mvp",
            "mob:hobgoblin_raid",
            "mob:goblin_elite",
            "mob:goblin_normal",
            "mob:goblin_minion",
            "mob:time_shard_wolf_mvp",
            "mob:time_shard_wolf_raid",
            "mob:frost_wolf_elite",
            "mob:frost_wolf_normal",
            "mob:frost_wolf_minion",
            "mob:crystal_golem_mvp",
            "mob:crystal_golem_raid",
            "mob:crystal_golem_elite",
            "mob:moss_stone_golem_normal",
            "mob:moss_stone_golem_minion",
            "mob:sporecap_mvp",
            "mob:sporecap_raid",
            "mob:sporecap_elite",
            "mob:sporecap_normal",
            "mob:sporecap_minion",
            // Batch-2 (F-283): F5 Rift Dragon, F6 River Croc, F7 Sky Hawk, F8 Stoneback Turtle
            "mob:rift_dragon_mvp",
            "mob:rift_dragon_raid",
            "mob:rift_dragon_elite",
            "mob:rift_dragon_normal",
            "mob:rift_dragon_minion",
            "mob:river_croc_mvp",
            "mob:river_croc_raid",
            "mob:river_croc_elite",
            "mob:river_croc_normal",
            "mob:river_croc_minion",
            "mob:sky_hawk_mvp",
            "mob:sky_hawk_raid",
            "mob:sky_hawk_elite",
            "mob:sky_hawk_normal",
            "mob:sky_hawk_minion",
            "mob:stoneback_turtle_mvp",
            "mob:stoneback_turtle_raid",
            "mob:stoneback_turtle_elite",
            "mob:stoneback_turtle_normal",
            "mob:stoneback_turtle_minion",
        };

        private static readonly HashSet<string> DualAttackKeys = new(StringComparer.Ordinal)
        {
            "mob:hobgoblin_mvp",
            "mob:goblin_elite",
            "mob:crystal_golem_mvp",
            "mob:crystal_golem_raid",
            "mob:crystal_golem_elite",
            "mob:rift_dragon_mvp",
            "mob:rift_dragon_raid",
            "mob:river_croc_mvp",
            "mob:river_croc_raid",
            "mob:sky_hawk_mvp",
            "mob:sky_hawk_raid",
            "mob:stoneback_turtle_mvp",
            "mob:stoneback_turtle_raid",
        };

        public static async Task Run(Node host, AssetRegistry reg, Func<string, bool, bool> report)
        {
            int verifiedCount = 0;
            foreach (string key in AllKeys)
            {
                PackedScene scene = reg.Resolve(key, out ResolveTier tier);
                string? kind = reg.ResolveKind(key);
                if (!report($"F-269 {key}: resolves bespoke creature (tier={tier}, kind={kind})",
                        tier == ResolveTier.Bespoke && kind == "creature"))
                    continue;

                if (scene.Instantiate() is not Node3D root)
                {
                    report($"F-269 {key}: instances Node3D", false);
                    continue;
                }
                host.AddChild(root);

                MeshInstance3D? mesh = FindFirst<MeshInstance3D>(root);
                Skeleton3D? skel = FindFirst<Skeleton3D>(root);
                AnimationPlayer? player = FindFirst<AnimationPlayer>(root);
                bool hasNodes = mesh != null && skel != null && player != null;
                if (!report($"F-269 {key}: has MeshInstance3D, Skeleton3D ({skel?.GetBoneCount() ?? 0} bones), AnimationPlayer", hasNodes))
                {
                    root.QueueFree();
                    continue;
                }

                AnimationPlayer animPlayer = player!;
                var anim = new AnimationController(root, reg.ResolveAnimOverrides(key), reg.ResolveAnimVariants(key));
                anim.Update(true, Vector3.Zero);
                bool idleOk = anim.CurrentState == "idle" && animPlayer.CurrentAnimation == "idle" && animPlayer.IsPlaying();

                anim.Update(true, new Vector3(0.5f, 0f, 0f));
                bool walkOk = anim.CurrentState == "walk" && animPlayer.CurrentAnimation == "walk" && animPlayer.IsPlaying();

                anim.Update(true, new Vector3(4.0f, 0f, 0f));
                bool runOk = anim.CurrentState == "run" && animPlayer.CurrentAnimation == "run" && animPlayer.IsPlaying();

                anim.Update(true, Vector3.Zero, isAttacking: true);
                bool atk1Ok = anim.CurrentState == "attack" && animPlayer.CurrentAnimation == "attack" && animPlayer.IsPlaying();
                anim.Update(true, Vector3.Zero, isAttacking: false);

                bool atk2Ok = true;
                if (DualAttackKeys.Contains(key))
                {
                    anim.Update(true, Vector3.Zero, isAttacking: true);
                    atk2Ok = anim.CurrentState == "attack" && animPlayer.CurrentAnimation == "attack_sweep" && animPlayer.IsPlaying();
                    anim.Update(true, Vector3.Zero, isAttacking: false);
                }

                anim.Update(false, Vector3.Zero);
                bool deathOk = anim.CurrentState == "death" && animPlayer.CurrentAnimation == "death";

                bool animOk = idleOk && walkOk && runOk && atk1Ok && atk2Ok && deathOk;
                report($"F-269/F-283 {key}: anim states ok (idle={idleOk} walk={walkOk} run={runOk} atk={atk1Ok} atk2={atk2Ok} death={deathOk})", animOk);

                root.QueueFree();

                // Verify EntityView preserves true 1m = 1u scale (1.0f) for bespoke creatures.
                var view = new EntityView(EntityKind.Mob, key);
                host.AddChild(view.Root);
                bool scaleOk = Mathf.IsEqualApprox(view.VisualScale, 1.0f) && view.Root.Scale.IsEqualApprox(Vector3.One);
                report($"F-269/F-283 {key}: EntityView keeps true 1.0f scale (visualScale={view.VisualScale:F2}, root={view.Root.Scale})", scaleOk);
                view.Root.QueueFree();

                if (animOk && scaleOk)
                    verifiedCount++;
            }

            report($"F-269/F-283 Batch-1+2 mob coverage: {verifiedCount}/{AllKeys.Length} creatures verified",
                verifiedCount == AllKeys.Length);
            await host.ToSignal(host.GetTree(), SceneTree.SignalName.ProcessFrame);
        }

        private static T? FindFirst<T>(Node node) where T : Node
        {
            if (node is T hit)
                return hit;
            foreach (Node child in node.GetChildren())
            {
                T? found = FindFirst<T>(child);
                if (found != null)
                    return found;
            }
            return null;
        }
    }
}
