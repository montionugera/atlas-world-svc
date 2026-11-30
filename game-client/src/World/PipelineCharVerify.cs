using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// F-174 env-gated probe (ATLAS_VERIFY_PIPELINE_CHAR=1), run by VerticalSliceRoot (the main scene; GameRoot never runs).
    /// Unlike the synchronous probes it is a Node, because bone attachments only follow the
    /// skeleton after a process frame. Prints PASS/FAIL lines and exactly one
    /// "[PipelineCharVerify] VERDICT PASS" (exit 0) or "VERDICT FAIL (n)" (exit 1).
    /// Run it with scripts/godot-verify.sh (pinned mono build); PATH godot exits 0 on C# failure.
    /// </summary>
    public sealed partial class PipelineCharVerify : Node
    {
        public const string Key = "npc:lantern_hollow_watch_sergeant";
        public const string MaroGirlKey = "npc:maro_folk_girl";
        public const string MobKey = "mob:aggressive";
        private const string Tag = "[PipelineCharVerify]";
        private int _failures;

        public override async void _Ready()
        {
            GD.Print($"{Tag} BEGIN");
            try
            {
                await RunAll();
            }
            catch (Exception ex)
            {
                Report($"no exception escaped the probe ({ex.GetType().Name}: {ex.Message})", false);
            }
            bool pass = _failures == 0;
            GD.Print(pass ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL ({_failures} case(s))");
            GetTree().Quit(pass ? 0 : 1);
        }

        private async Task RunAll()
        {
            AssetRegistry? reg = AssetRegistry.Instance;
            if (!Report("AssetRegistry autoload ready", reg != null))
                return;
            CheckManifest(reg!);
            await CheckStates(reg!); CheckReadyTransitions(reg!); CheckMobBlend(reg!); CheckFallbackOrder();
            await CheckWeaponSwap(reg!);
            CheckEntityViewWiring();
            await CheckMaroFolkGirl(reg!);
            await Batch1MobVerify.Run(this, reg!, Report);
            await NextFrames(1);
        }

        private void CheckManifest(AssetRegistry reg)
        {
            reg.Resolve(Key, out ResolveTier tier);
            Report($"{Key} resolves to the bespoke glb (tier={tier})", tier == ResolveTier.Bespoke);
            IReadOnlyDictionary<string, string> anims = reg.ResolveAnimOverrides(Key);
            IReadOnlyDictionary<string, IReadOnlyList<string>> variants = reg.ResolveAnimVariants(Key);
            Report("anims maps combat_idle → combat_idle", anims.GetValueOrDefault("combat_idle") == "combat_idle");
            Report("attack variants are [attack, attack_2, attack_3]",
                variants.TryGetValue("attack", out IReadOnlyList<string>? a) && string.Join(",", a) == "attack,attack_2,attack_3");
            Report("anims[attack] keeps the first variant for legacy callers", anims.GetValueOrDefault("attack") == "attack");

            AssetManifest parsed = AssetManifest.Parse(
                "{\"version\":2,\"entries\":{\"x\":{\"scene\":\"res://a.glb\",\"anims\":{\"attack\":[\"a\",3,\"b\"],\"hit\":[],\"idle\":\"i\"}}}}");
            parsed.TryGet("x", out AssetEntry e);
            Report("a list drops non-string elements", e.AnimVariants.TryGetValue("attack", out IReadOnlyList<string>? pa) && string.Join(",", pa) == "a,b");
            Report("an empty list maps nothing", !e.Anims.ContainsKey("hit") && !e.AnimVariants.ContainsKey("hit"));
            Report("a string value is a one-item variant list", e.AnimVariants.TryGetValue("idle", out IReadOnlyList<string>? pi) && pi.Count == 1 && pi[0] == "i");
        }

        private sealed class Spawned
        {
            public Node3D Root = null!;
            public AnimationController Anim = null!;
            public AnimationPlayer Player = null!;
        }

        private Spawned? Spawn(AssetRegistry reg, string key, IReadOnlyDictionary<string, string>? anims = null)
        {
            if (reg.Resolve(key, out _).Instantiate() is not Node3D root)
            {
                Report($"{key} instances a Node3D", false);
                return null;
            }
            AddChild(root);
            var anim = new AnimationController(root, anims ?? reg.ResolveAnimOverrides(key), reg.ResolveAnimVariants(key));
            AnimationPlayer? player = FindFirst<AnimationPlayer>(root);
            if (!Report($"{key} has an AnimationPlayer", player != null))
                return null;
            return new Spawned { Root = root, Anim = anim, Player = player! };
        }

        private bool Expect(Spawned s, string label, string state, string clip) =>
            Report($"{label}: state={s.Anim.CurrentState} clip={s.Player.CurrentAnimation} (want {state}/{clip})",
                s.Anim.CurrentState == state && s.Player.CurrentAnimation == clip && s.Player.IsPlaying());

        /// <summary>Run the current non-looping clip past its end, as frames would.</summary>
        private static void FinishOneShot(AnimationPlayer p) =>
            p.Advance(p.CurrentAnimationLength - p.CurrentAnimationPosition + 0.05);

        private async Task CheckStates(AssetRegistry reg)
        {
            Spawned? s = Spawn(reg, Key);
            if (s == null)
                return;
            Report("sergeant is combat-mapped", s.Anim.IsCombatMapped);

            var loops = new (string clip, Animation.LoopModeEnum mode)[]
            {
                ("idle", Animation.LoopModeEnum.Linear), ("walk", Animation.LoopModeEnum.Linear),
                ("run", Animation.LoopModeEnum.Linear), ("combat_idle", Animation.LoopModeEnum.Linear),
                ("block", Animation.LoopModeEnum.Linear), ("attack", Animation.LoopModeEnum.None),
                ("attack_2", Animation.LoopModeEnum.None), ("attack_3", Animation.LoopModeEnum.None),
                ("hit", Animation.LoopModeEnum.None), ("death", Animation.LoopModeEnum.None),
            };
            foreach ((string clip, Animation.LoopModeEnum mode) in loops)
                Report($"loop mode {clip} = {mode}", s.Player.HasAnimation(clip) && s.Player.GetAnimation(clip).LoopMode == mode);

            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "still", "idle", "idle");
            s.Anim.Update(true, new Vector3(0.5f, 0f, 0f));
            Expect(s, "slow", "walk", "walk");
            s.Anim.Update(true, new Vector3(12f, 0f, 0f));
            Expect(s, "fast", "run", "run");

            s.Anim.InCombat = true;
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "InCombat", "combat_idle", "combat_idle");
            s.Anim.Block(true);
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "Block(true)", "block", "block");
            s.Anim.Block(false);
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "Block(false)", "combat_idle", "combat_idle");

            foreach (string want in new[] { "attack", "attack_2", "attack_3", "attack" })
            {
                s.Anim.Attack();
                s.Anim.Update(true, Vector3.Zero);
                Expect(s, $"Attack() rotates to {want}", "attack", want);
                Report($"attack blend 0.15 s for the combat-mapped sergeant (got {s.Anim.LastBlendSec})",
                    Math.Abs(s.Anim.LastBlendSec - 0.15) < 1e-9);
                s.Anim.Update(true, Vector3.Zero);
                Expect(s, "attack still playing (no restart)", "attack", want);
                FinishOneShot(s.Player);
                s.Anim.Update(true, Vector3.Zero);
                Expect(s, "attack ended in combat", "combat_idle", "combat_idle");
            }

            s.Anim.Hit();
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "Hit()", "hit", "hit");
            FinishOneShot(s.Player);
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "hit ended in combat", "combat_idle", "combat_idle");

            // Spec sequence: idle → combat_idle → attack → combat_idle → idle
            var seq = new List<string>();
            s.Anim.InCombat = false; s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            s.Anim.InCombat = true; s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            s.Anim.Attack(); s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            FinishOneShot(s.Player); s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            s.Anim.InCombat = false; s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            Report($"sequence {string.Join("→", seq)}", string.Join("→", seq) == "idle→combat_idle→attack→combat_idle→idle");

            s.Anim.Hit();
            s.Anim.Update(true, Vector3.Zero);
            FinishOneShot(s.Player);
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "hit out of combat returns to idle", "idle", "idle");

            s.Anim.Update(false, Vector3.Zero);
            Expect(s, "dead", "death", "death");
            Skeleton3D? skel = FindFirst<Skeleton3D>(s.Root);
            int hips = skel?.FindBone("mixamorig_Hips") ?? -1;
            Report("mixamorig_Hips bone found", hips >= 0);
            FinishOneShot(s.Player);
            Transform3D held1 = skel!.GetBonePose(hips);
            s.Player.Advance(0.5);
            s.Anim.Update(false, Vector3.Zero);
            Transform3D held2 = skel.GetBonePose(hips);
            Report("death holds its last frame (no restart, hips pose unchanged)",
                s.Anim.CurrentState == "death" && s.Player.AssignedAnimation == "death" && !s.Player.IsPlaying() && held1.IsEqualApprox(held2));

            s.Root.QueueFree();
            await NextFrames(1);
        }

        private void CheckReadyTransitions(AssetRegistry reg)
        {
            // The sergeant maps no ready_in/ready_out; map them to a real clip to prove the path.
            var anims = new Dictionary<string, string>(reg.ResolveAnimOverrides(Key))
            {
                ["ready_in"] = "idle_look",
                ["ready_out"] = "idle_look",
            };
            Spawned? s = Spawn(reg, Key, anims);
            if (s == null)
                return;
            var seq = new List<string>();
            s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            s.Anim.InCombat = true; s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            FinishOneShot(s.Player); s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            s.Anim.InCombat = false; s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            FinishOneShot(s.Player); s.Anim.Update(true, Vector3.Zero); seq.Add(s.Anim.CurrentState);
            Report($"mapped ready_in/ready_out: {string.Join("→", seq)}",
                string.Join("→", seq) == "idle→ready_in→combat_idle→ready_out→idle");
            s.Root.QueueFree();
        }

        private void CheckMobBlend(AssetRegistry reg)
        {
            Spawned? m = Spawn(reg, MobKey);
            if (m == null)
                return;
            Report("existing mob is not combat-mapped", !m.Anim.IsCombatMapped);
            m.Anim.Update(true, Vector3.Zero, isAttacking: true);
            Report($"existing mob attack blend stays 0.05 s (got {m.Anim.LastBlendSec})", Math.Abs(m.Anim.LastBlendSec - 0.05) < 1e-9);
            m.Root.QueueFree();
        }

        /// <summary>
        /// The fallback list prefers the pipeline name over the Kenney name: run before sprint,
        /// death before die. Built in code (no glb), so only the order is under test.
        /// </summary>
        private void CheckFallbackOrder()
        {
            var fast = new Vector3(12f, 0f, 0f);
            FallbackCase("run beats sprint", new[] { "idle", "sprint", "run" }, alive: true, fast, want: "run");
            FallbackCase("sprint when run is absent", new[] { "idle", "sprint" }, alive: true, fast, want: "sprint");
            FallbackCase("death beats die", new[] { "idle", "die", "death" }, alive: false, Vector3.Zero, want: "death");
            FallbackCase("die when death is absent", new[] { "idle", "die" }, alive: false, Vector3.Zero, want: "die");
        }

        private void FallbackCase(string label, string[] clips, bool alive, Vector3 velocity, string want)
        {
            var root = new Node3D { Name = "FallbackModel" };
            var player = new AnimationPlayer { Name = "AnimationPlayer" };
            var lib = new AnimationLibrary();
            foreach (string c in clips)
                lib.AddAnimation(c, new Animation { Length = 1f });
            player.AddAnimationLibrary("", lib);
            root.AddChild(player);
            AddChild(root);
            var anim = new AnimationController(root);
            anim.Update(alive, velocity);
            Report($"fallback {label}: [{string.Join(",", clips)}] → {anim.CurrentClip} (want {want})", anim.CurrentClip == want);
            root.QueueFree();
        }

        private async Task CheckWeaponSwap(AssetRegistry reg)
        {
            Spawned? s = Spawn(reg, Key);
            if (s == null)
                return;
            Report("baked held_shaft_r exists before Equip", s.Root.FindChild("held_shaft_r", true, false) != null);
            PackedScene? axe = ResourceLoader.Load<PackedScene>("res://assets/weapons/axe.glb");
            if (!Report("axe.glb loads", axe != null))
                return;

            var socket = new WeaponSocket(s.Root);
            Node3D? equipped = socket.Equip(axe!);
            Report("no held_shaft_r remains after Equip", s.Root.FindChild("held_shaft_r", true, false) == null);
            Report($"one axe node under the hand BoneAttachment3D (bone={socket.Attachment?.BoneName})",
                equipped != null && socket.Attachment != null && socket.Attachment.GetChildCount() == 1 && socket.Attachment.GetChild(0) == equipped);

            Skeleton3D? skel = FindFirst<Skeleton3D>(s.Root);
            int hand = skel?.FindBone("mixamorig_RightHand") ?? -1;
            if (!Report("mixamorig_RightHand bone found", hand >= 0) || equipped == null)
                return;

            double len = s.Player.GetAnimation("attack").Length;
            (Vector3 p1, Vector3 o1) = await SampleAxe(s, skel!, hand, equipped, len * 0.2);
            (Vector3 p2, Vector3 o2) = await SampleAxe(s, skel!, hand, equipped, len * 0.6);
            float moved = p1.DistanceTo(p2);
            float drift = o1.DistanceTo(o2);
            Report($"axe moved {moved * 100f:F1} cm across two attack frames (> 1 cm)", moved > 0.01f);
            Report($"axe offset to mixamorig_RightHand drifted {drift * 1000f:F2} mm (<= 1 mm)", drift <= 0.001f);

            socket.Unequip();
            Report("Unequip leaves 0 children", socket.Attachment!.GetChildCount() == 0 && socket.Equipped == null);
            s.Root.QueueFree();

            // No socket on the model: Equip creates one on prop_weapon_r.
            Spawned? bare = Spawn(reg, Key);
            if (bare == null)
                return;
            foreach (Node n in bare.Root.FindChildren("*", nameof(BoneAttachment3D), true, false))
            {
                n.GetParent().RemoveChild(n);
                n.QueueFree();
            }
            var created = new WeaponSocket(bare.Root);
            created.Equip(axe!);
            Report($"missing socket is created on prop_weapon_r (got {created.Attachment?.BoneName})",
                created.Attachment != null && created.Attachment.BoneName == "prop_weapon_r");
            bare.Root.QueueFree();
            await NextFrames(1);
        }

        private async Task<(Vector3 pos, Vector3 handLocal)> SampleAxe(Spawned s, Skeleton3D skel, int hand, Node3D axe, double t)
        {
            s.Player.Play("attack");
            s.Player.Seek(t, true);
            s.Player.Pause();
            await NextFrames(2); // BoneAttachment3D follows the skeleton on process
            Transform3D handXf = skel.GlobalTransform * skel.GetBoneGlobalPose(hand);
            Vector3 pos = axe.GlobalPosition;
            return (pos, handXf.AffineInverse() * pos);
        }

        private void CheckEntityViewWiring()
        {
            // EntityManager sets isAttacking = (target_id != 0). For a combat-mapped entry that is InCombat.
            var view = new EntityView(EntityKind.Npc, Key);
            AddChild(view.Root);
            // EntityView.cs:208 scales every NPC 0.68 (tuned for 1.6-2.0 u bodies); a 1.05 u
            // pipeline character must render at true size, not 0.71 m.
            float h = WorldHeight(view.Root);
            Report($"pipeline character world height {h:F3} m (want 1.05 m ±5%)", Mathf.Abs(h - 1.05f) <= 0.0525f);
            Report("legacy NPC factor unchanged (0.68)", Math.Abs(EntityView.ResolveChibiScaleFactor(EntityKind.Npc, "npc") - 0.68f) < 1e-6);
            view.ApplyLifeState(isAlive: true, currentHealth: 100f, maxHealth: 100f, isAttacking: true);
            view.UpdateAnimation(Vector3.Zero);
            Report($"target_id → InCombat → combat_idle (state={view.Animation.CurrentState})",
                view.Animation.InCombat && view.Animation.CurrentState == "combat_idle");
            view.NotifyHit();
            view.UpdateAnimation(Vector3.Zero);
            Report($"GameEvent.Hit → hit (state={view.Animation.CurrentState})", view.Animation.CurrentState == "hit");
            view.ApplyLifeState(true, 90f, 100f, isAttacking: false);
            FinishOneShot(FindFirst<AnimationPlayer>(view.Root)!);
            view.UpdateAnimation(Vector3.Zero);
            Report($"no target → idle (state={view.Animation.CurrentState})", !view.Animation.InCombat && view.Animation.CurrentState == "idle");
            view.Root.QueueFree();

            // Legacy entries keep today's meaning: target_id → attack clip.
            var mob = new EntityView(EntityKind.Mob, MobKey);
            AddChild(mob.Root);
            mob.ApplyLifeState(true, 100f, 100f, isAttacking: true);
            mob.UpdateAnimation(Vector3.Zero);
            mob.NotifyHit(); // must be a no-op for a non-combat-mapped entry
            mob.UpdateAnimation(Vector3.Zero);
            Report($"legacy mob: target_id still → attack, Hit is a no-op (state={mob.Animation.CurrentState})",
                mob.Animation.CurrentState == "attack" && !mob.Animation.InCombat);
            mob.Root.QueueFree();
        }

        private async Task CheckMaroFolkGirl(AssetRegistry reg)
        {
            reg.Resolve(MaroGirlKey, out ResolveTier tier);
            if (!Report($"{MaroGirlKey} resolves to bespoke Meshy glb (tier={tier})", tier == ResolveTier.Bespoke))
                return;

            var view = new EntityView(EntityKind.Npc, MaroGirlKey);
            AddChild(view.Root);
            float h = WorldHeight(view.Root);
            Report($"maro_folk_girl world height {h:F3} m (want 0.94 m ±5%)", Mathf.Abs(h - 0.94f) <= 0.047f);

            // Runtime hair color customization: tint Hair surface across presets without mutating Body surface.
            Color? initialBody = CharacterCustomization.GetBodyColor(view.Root);
            Report("maro_folk_girl has a Body surface color", initialBody.HasValue);
            foreach ((string presetName, Color presetColor) in CharacterCustomization.HairColorPresets)
            {
                int updated = CharacterCustomization.SetHairColor(view.Root, presetColor);
                Color? hairNow = CharacterCustomization.GetHairColor(view.Root);
                Color? bodyNow = CharacterCustomization.GetBodyColor(view.Root);
                bool ok = updated >= 1 && hairNow.HasValue && hairNow.Value.IsEqualApprox(presetColor)
                    && initialBody.HasValue && bodyNow.HasValue && bodyNow.Value.IsEqualApprox(initialBody.Value);
                Report($"hair tint '{presetName}' updates Hair surface ({updated}) and preserves Body surface", ok);
            }
            view.Root.QueueFree();

            Spawned? s = Spawn(reg, MaroGirlKey);
            if (s == null)
                return;

            // Locomotion at F-184 pace (0.8 m/s walk, 3.0 m/s run)
            s.Anim.Update(true, Vector3.Zero);
            Expect(s, "maro_folk_girl idle", "idle", "idle");
            s.Anim.Update(true, new Vector3(0.8f, 0f, 0f));
            Expect(s, "maro_folk_girl walk (0.8 m/s)", "walk", "walk");
            s.Anim.Update(true, new Vector3(3.0f, 0f, 0f));
            Expect(s, "maro_folk_girl run (3.0 m/s)", "run", "run");

            // Upper-body attack while running at 3.0 m/s: base player stays on "run" while upper-body plays "attack"
            Skeleton3D? skel = FindFirst<AnimationPlayer>(s.Root) != null ? FindFirst<Skeleton3D>(s.Root) : null;
            int rightArm = skel?.FindBone("RightArm") ?? -1;
            int rightHand = skel?.FindBone("RightHand") ?? -1;
            int leftUpLeg = skel?.FindBone("LeftUpLeg") ?? -1;
            Report("Meshy humanoid bones RightArm, RightHand, LeftUpLeg found",
                rightArm >= 0 && rightHand >= 0 && leftUpLeg >= 0);

            s.Player.Play("run");
            s.Player.Seek(0.25, true);
            Quaternion pureRunArm = skel!.GetBonePoseRotation(rightArm);
            Quaternion legPoseA = skel.GetBonePoseRotation(leftUpLeg);

            s.Anim.Attack();
            s.Anim.Update(true, new Vector3(3.0f, 0f, 0f));
            Report("moving Attack() keeps base state=run and activates upper-body attack layer",
                s.Anim.CurrentState == "run" && s.Player.CurrentAnimation == "run" &&
                s.Anim.IsUpperBodyAttackActive && s.Anim.UpperBodyAttackClip == "attack" &&
                Math.Abs(s.Anim.LastBlendSec - 0.10) < 1e-6);

            s.Player.Seek(0.25, true);
            s.Anim.SeekUpperBody(s.Anim.UpperBodyAttackLength * 0.45);
            Quaternion layeredArm = skel.GetBonePoseRotation(rightArm);
            Quaternion legPoseAWithUpperAttack = skel.GetBonePoseRotation(leftUpLeg);

            s.Player.Seek(0.55, true);
            s.Anim.SeekUpperBody(s.Anim.UpperBodyAttackLength * 0.65);
            Quaternion legPoseBWithUpperAttack = skel.GetBonePoseRotation(leftUpLeg);

            Report("lower-body LeftUpLeg preserves exact run pose during upper-body attack",
                legPoseA.IsEqualApprox(legPoseAWithUpperAttack) && !legPoseAWithUpperAttack.IsEqualApprox(legPoseBWithUpperAttack));
            Report("upper-body RightArm swings into attack pose while running",
                !pureRunArm.IsEqualApprox(layeredArm));

            // Advance past end of upper-body attack -> layer clears automatically while run continues
            s.Anim.AdvanceUpperBody(s.Anim.UpperBodyAttackLength + 0.1);
            Report("upper-body attack layer clears after clip length while run continues",
                !s.Anim.IsUpperBodyAttackActive && s.Anim.CurrentState == "run");

            // Foot-grounding & stationary foot-sway regression check:
            // 1. Across locomotion & combat clips, lowest ankle bone (LeftFoot/RightFoot) must stay grounded (minDeltaY >= -2.5 cm).
            // 2. On stationary idle clips (idle, combat_idle, block), horizontal (X, Z) ankle drift must stay <= 1.5 cm
            //    (guards against missing 1.0x pelvis X/Y counterbalance causing a 6.8 cm pendulum leg swing).
            int leftFoot = skel.FindBone("LeftFoot");
            int rightFoot = skel.FindBone("RightFoot");
            if (Report("Meshy humanoid LeftFoot and RightFoot bones found", leftFoot >= 0 && rightFoot >= 0))
            {
                float restFootY = Mathf.Min(skel.GetBoneGlobalRest(leftFoot).Origin.Y, skel.GetBoneGlobalRest(rightFoot).Origin.Y);
                foreach (string clipName in new[] { "idle", "walk", "run", "combat_idle", "block", "attack", "attack_2", "attack_3" })
                {
                    if (!s.Player.HasAnimation(clipName))
                        continue;
                    s.Player.Play(clipName);
                    double cLen = s.Player.GetAnimation(clipName).Length;
                    float minDeltaY = float.MaxValue;
                    Vector2 lMinXZ = new(float.MaxValue, float.MaxValue);
                    Vector2 lMaxXZ = new(float.MinValue, float.MinValue);
                    Vector2 rMinXZ = new(float.MaxValue, float.MaxValue);
                    Vector2 rMaxXZ = new(float.MinValue, float.MinValue);
                    foreach (double norm in new[] { 0.0, 0.2, 0.4, 0.6, 0.8 })
                    {
                        s.Player.Seek(cLen * norm, true);
                        Vector3 lPos = (skel.GlobalTransform * skel.GetBoneGlobalPose(leftFoot)).Origin;
                        Vector3 rPos = (skel.GlobalTransform * skel.GetBoneGlobalPose(rightFoot)).Origin;
                        minDeltaY = Mathf.Min(minDeltaY, Mathf.Min(lPos.Y, rPos.Y) - restFootY);
                        Vector2 lxz = new(lPos.X, lPos.Z);
                        Vector2 rxz = new(rPos.X, rPos.Z);
                        lMinXZ = lMinXZ.Min(lxz);
                        lMaxXZ = lMaxXZ.Max(lxz);
                        rMinXZ = rMinXZ.Min(rxz);
                        rMaxXZ = rMaxXZ.Max(rxz);
                    }
                    Report($"maro_folk_girl '{clipName}' feet stay grounded (min ankle delta {minDeltaY * 100f:+0.1;-0.1;0.0} cm >= -2.5 cm)",
                        minDeltaY >= -0.025f && minDeltaY <= 0.12f);

                    if (clipName == "idle" || clipName == "combat_idle" || clipName == "block")
                    {
                        float maxLateralSwayCm = Mathf.Max(lMaxXZ.X - lMinXZ.X, rMaxXZ.X - rMinXZ.X) * 100f;
                        float maxHorizDriftCm = Mathf.Max(lMinXZ.DistanceTo(lMaxXZ), rMinXZ.DistanceTo(rMaxXZ)) * 100f;
                        Report($"maro_folk_girl stationary '{clipName}' ankle lateral sway is planted (lateralX={maxLateralSwayCm:F2} cm <= 1.50 cm, totalXZ={maxHorizDriftCm:F2} cm <= 2.60 cm)",
                            maxLateralSwayCm <= 1.50f && maxHorizDriftCm <= 2.60f);
                    }
                }
            }

            // Crisp VRoid FaceMesh & 512x512 Eye Iris Texture Gate (guards against reverting to blurred baked-face GLB)
            MeshInstance3D? maroFace = s.Root.FindChild("FaceMesh", recursive: true, owned: false) as MeshInstance3D;
            bool hasIris512 = false;
            int maroFaceSurfaces = maroFace?.Mesh?.GetSurfaceCount() ?? 0;
            if (maroFace?.Mesh != null)
            {
                for (int si = 0; si < maroFaceSurfaces; si++)
                {
                    Material? mat = maroFace.GetSurfaceOverrideMaterial(si) ?? maroFace.Mesh.SurfaceGetMaterial(si);
                    if (mat is StandardMaterial3D sm && (sm.ResourceName ?? "").Contains("EyeIris", StringComparison.OrdinalIgnoreCase))
                    {
                        Vector2I texSz = sm.AlbedoTexture != null ? new Vector2I(sm.AlbedoTexture.GetWidth(), sm.AlbedoTexture.GetHeight()) : Vector2I.Zero;
                        hasIris512 = texSz.X >= 512 && texSz.Y >= 512;
                    }
                }
            }
            Report($"maro_folk_girl has dedicated VRoid FaceMesh ({maroFaceSurfaces} surfaces >= 8) with crisp >=512px EyeIris texture ({hasIris512})",
                maroFace != null && maroFaceSurfaces >= 8 && hasIris512);

            // Runtime sword look swap across multiple 1H sword variants on handslot_r
            var socket = new WeaponSocket(s.Root);
            foreach (string swordKey in WeaponSocket.SwordVariantKeys)
            {
                Node3D? weaponNode = socket.EquipByKey(swordKey);
                Report($"maro_folk_girl equips sword variant '{swordKey}' on {socket.Attachment?.BoneName}",
                    weaponNode != null && socket.Attachment != null && socket.Attachment.GetChildCount() == 1);
            }

            Node3D? finalSword = socket.EquipByKey("sword");
            double atkLen = s.Player.GetAnimation("attack").Length;
            (Vector3 sp1, Vector3 so1) = await SampleAxe(s, skel, rightHand, finalSword!, atkLen * 0.2);
            (Vector3 sp2, Vector3 so2) = await SampleAxe(s, skel, rightHand, finalSword!, atkLen * 0.6);
            float swordMoved = sp1.DistanceTo(sp2);
            float swordDrift = so1.DistanceTo(so2);
            Report($"maro_folk_girl sword moved {swordMoved * 100f:F1} cm across attack frames (> 1 cm)", swordMoved > 0.01f);
            Report($"maro_folk_girl sword offset to RightHand drifted {swordDrift * 1000f:F2} mm (<= 1 mm)", swordDrift <= 0.001f);

            s.Root.QueueFree();
            await NextFrames(1);
        }

        private static bool IsUnderSkeleton(Node n, Node root)
        {
            for (Node? p = n.GetParent(); p != null && p != root.GetParent(); p = p.GetParent())
                if (p is Skeleton3D)
                    return true;
            return false;
        }

        /// <summary>World-space height of every character mesh (under a Skeleton3D) beneath <paramref name="root"/> (rest-pose AABBs).</summary>
        private static float WorldHeight(Node root)
        {
            Aabb? box = null;
            foreach (Node n in root.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                var mi = (MeshInstance3D)n;
                if (!IsUnderSkeleton(mi, root))
                    continue; // skip the DropShadow disc and the overhead HP bar quads: not the character
                Aabb a = mi.GlobalTransform * mi.GetAabb();
                box = box is Aabb b ? b.Merge(a) : a;
            }
            return box?.Size.Y ?? 0f;
        }

        private async Task NextFrames(int n)
        {
            for (int i = 0; i < n; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        }

        private bool Report(string name, bool ok)
        {
            GD.Print($"{Tag}   {(ok ? "PASS" : "FAIL")}  {name}");
            if (!ok)
                _failures++;
            return ok;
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
