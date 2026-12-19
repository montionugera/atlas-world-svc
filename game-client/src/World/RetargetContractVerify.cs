using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using AtlasWorld.Client.UI.Widgets;
using Godot;

namespace AtlasWorld.Client.World
{
    /// F-441: humanoid_retarget_v1.contract.json is exported from KevinProfileRetargetModifier and the live
    /// SkeletonProfileHumanoid, never typed by hand, and humanoid_f_v1_animated_poses.contract.json from the modifier
    /// driving the real elf base in each promoted outfit. ATLAS_EXPORT_RETARGET_CONTRACT=1 rewrites both;
    /// ATLAS_VERIFY_RETARGET_CONTRACT=1 fails when the rest contract differs by one byte or any sampled pose leaves tolerance.
    public sealed partial class RetargetContractVerify : Node
    {
        const string Tag = "[RetargetContractVerify]";
        public const string ContractPath = "res://assets/data/animations/humanoid_retarget_v1.contract.json";
        public const string AnimatedPosePath = "res://assets/data/animations/humanoid_f_v1_animated_poses.contract.json";
        const float PositionToleranceM = 0.002f;
        const float AngleToleranceDeg = 1.0f;
        static readonly float[] Fractions = { 0.05f, 0.25f, 0.45f, 0.65f, 0.85f, 0.95f };
        static readonly (string Key, string WardrobeId)[] Outfits =
        {
            ("outfit:elf_f_glaze_singer", "arm_elf_glaze_singer"),
            ("outfit:elf_f_silvercrest_vanguard", "arm_elf_silvercrest_vanguard"),
            ("outfit:elf_f_hearthbloom_scout", "arm_elf_hearthbloom_scout"),
        };
        static readonly string[] KeyJoints = { "Hips", "Head", "LeftHand", "RightHand", "LeftFoot", "RightFoot" };

        public bool Write;

        public static bool Requested() =>
            OS.GetEnvironment("ATLAS_VERIFY_RETARGET_CONTRACT") == "1" || OS.GetEnvironment("ATLAS_EXPORT_RETARGET_CONTRACT") == "1";

        public override async void _Ready()
        {
            Write = OS.GetEnvironment("ATLAS_EXPORT_RETARGET_CONTRACT") == "1";
            int rc;
            try { rc = Run(Write) | await RunAnimated(Write); }
            catch (Exception e) { GD.PrintErr($"{Tag} {e.GetType().Name}: {e.Message}"); rc = 1; }
            GD.Print(rc == 0 ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL");
            GetTree().Quit(rc);
        }
        const string BindFormula =
            "srcToMasterRot = rotation of the source skeleton in master space; "
            + "swing[i] = arc(normalize(tgtGlobalRest[child].origin - tgtGlobalRest[i].origin), normalize(srcToMasterRot * (srcGlobalRest[child].origin - srcGlobalRest[i].origin))) for swingBones, swing[leafParentIndex] for leaves (childIndex = -1), identity otherwise; "
            + "bind[i] = normalize(inverse(srcToMasterRot * srcGlobalRestQuat[i]) * swing[i] * tgtGlobalRestQuat[i]); "
            + "per frame: want = srcToMasterRot * srcGlobalPoseQuat[i] * bind[i], local = normalize(inverse(parentGlobalQuat) * want); "
            + "Hips position = tgtGlobalRest[Hips].origin + srcToMaster * (srcGlobalPose[Hips].origin - srcGlobalRest[Hips].origin) * (tgtHipsY / (hipsRestY in master space)); "
            + "propSlotBones keep their rest rotation; every other unmapped master bone keeps its own pose.";

        static string F(float v) => v.ToString("R", CultureInfo.InvariantCulture);
        static string V(Vector3 v) => $"[{F(v.X)}, {F(v.Y)}, {F(v.Z)}]";
        static string Q(Quaternion q) => $"[{F(q.X)}, {F(q.Y)}, {F(q.Z)}, {F(q.W)}]";
        static string S(string s) => "\"" + s + "\"";

        public static string Build()
        {
            var profile = new SkeletonProfileHumanoid();
            var skel = new Skeleton3D();
            try
            {
                for (int i = 0; i < profile.BoneSize; i++)
                    skel.AddBone(profile.GetBoneName(i));
                for (int i = 0; i < profile.BoneSize; i++)
                {
                    StringName parent = profile.GetBoneParent(i);
                    if (!string.IsNullOrEmpty(parent))
                        skel.SetBoneParent(i, skel.FindBone(parent));
                    skel.SetBoneRest(i, profile.GetReferencePose(i));
                }

                var pairs = KevinProfileRetargetModifier.ContractPairs;
                var needed = new SortedSet<int>();
                foreach (var p in pairs)
                {
                    int b = skel.FindBone(p.Source);
                    if (b < 0)
                        throw new InvalidOperationException($"SkeletonProfileHumanoid has no bone {p.Source}");
                    for (; b >= 0; b = skel.GetBoneParent(b))
                        needed.Add(b);
                }

                var sb = new StringBuilder();
                sb.Append("{\n");
                sb.Append("  \"schemaVersion\": 1,\n");
                sb.Append("  \"id\": \"humanoid_retarget_v1\",\n");
                sb.Append("  \"rigProfile\": \"SkeletonProfileHumanoid\",\n");
                sb.Append("  \"sourceCodeRef\": \"game-client/src/World/AnimationController.cs:915-1105\",\n");
                sb.Append($"  \"generator\": \"game-client/src/World/RetargetContractVerify.cs (ATLAS_EXPORT_RETARGET_CONTRACT=1, Godot {Engine.GetVersionInfo()["string"]})\",\n");
                sb.Append($"  \"hipsRestY\": {F(skel.GetBoneGlobalRest(skel.FindBone("Hips")).Origin.Y)},\n");
                sb.Append("  \"pairs\": [\n");
                for (int i = 0; i < pairs.Count; i++)
                {
                    sb.Append($"    {{ \"index\": {i}, \"source\": {S(pairs[i].Source)}, \"master\": {S(pairs[i].Master)}, ");
                    sb.Append($"\"childIndex\": {pairs[i].Child}, \"leafParentIndex\": {KevinProfileRetargetModifier.ContractLeafParents[i]} }}");
                    sb.Append(i + 1 < pairs.Count ? ",\n" : "\n");
                }
                sb.Append("  ],\n");
                sb.Append($"  \"swingBones\": [{string.Join(", ", KevinProfileRetargetModifier.ContractSwingBones.Select(S))}],\n");
                sb.Append($"  \"propSlotBones\": [{string.Join(", ", KevinProfileRetargetModifier.ContractPropSlotBones.Select(S))}],\n");
                sb.Append($"  \"bindFormula\": {S(BindFormula)},\n");
                sb.Append("  \"referencePoses\": {\n");
                int n = 0;
                foreach (int b in needed)
                {
                    Transform3D local = skel.GetBoneRest(b), global = skel.GetBoneGlobalRest(b);
                    int parent = skel.GetBoneParent(b);
                    sb.Append($"    {S(skel.GetBoneName(b))}: {{ \"profileIndex\": {b}, \"parent\": {(parent < 0 ? "null" : S(skel.GetBoneName(parent)))}, ");
                    sb.Append($"\"restPos\": {V(local.Origin)}, \"restQuat\": {Q(local.Basis.GetRotationQuaternion())}, ");
                    sb.Append($"\"globalRestPos\": {V(global.Origin)}, \"globalRestQuat\": {Q(global.Basis.GetRotationQuaternion())} }}");
                    sb.Append(++n < needed.Count ? ",\n" : "\n");
                }
                sb.Append("  }\n}\n");
                return sb.ToString();
            }
            finally
            {
                skel.Free();
            }
        }

        public static int Run(bool write)
        {
            string path = ProjectSettings.GlobalizePath(ContractPath);
            string want;
            try { want = Build(); }
            catch (Exception e) { GD.PrintErr($"{Tag} export failed: {e.Message}"); return 1; }
            if (write)
            {
                System.IO.File.WriteAllText(path, want);
                GD.Print($"{Tag} wrote {ContractPath} ({want.Length} bytes)");
            }
            string got;
            try { got = System.IO.File.ReadAllText(path); }
            catch (Exception e) { GD.PrintErr($"{Tag} cannot read {ContractPath}: {e.Message}"); return 1; }
            if (got != want)
            {
                string[] a = got.Split('\n'), b = want.Split('\n');
                int line = Enumerable.Range(0, Math.Min(a.Length, b.Length)).FirstOrDefault(i => a[i] != b[i], Math.Min(a.Length, b.Length));
                GD.PrintErr($"{Tag} line {line + 1}: file  {(line < a.Length ? a[line] : "<eof>")}");
                GD.PrintErr($"{Tag} line {line + 1}: live  {(line < b.Length ? b[line] : "<eof>")}");
                GD.PrintErr($"{Tag} rest contract differs from the live export; rerun with ATLAS_EXPORT_RETARGET_CONTRACT=1");
                return 1;
            }
            GD.Print($"{Tag} ok   rest contract: {KevinProfileRetargetModifier.ContractPairs.Count} pairs, live SkeletonProfileHumanoid reference poses match");
            return 0;
        }

        // One sample: per mapped master bone, skeleton-space global position + rotation and parent-relative rotation.
        sealed record Sample(string Outfit, string Clip, float Fraction, double TimeSec, float[][] Pose);

        async Task<int> RunAnimated(bool write)
        {
            var clips = new List<(string Name, double Len)>();
            using (JsonDocument c = JsonDocument.Parse(FileAccess.GetFileAsString(HumanoidAnimPack.ContractPath)))
                foreach (JsonProperty p in c.RootElement.GetProperty("clips").EnumerateObject())
                    clips.Add((p.Name, p.Value.GetProperty("lengthSec").GetDouble()));
            string[] bones = KevinProfileRetargetModifier.ContractPairs.Select(p => p.Master).ToArray();
            var live = new List<Sample>();
            int lagged = 0;
            Transform3D skelInModel = Transform3D.Identity;
            foreach ((string key, string wardrobeId) in Outfits)
            {
                PackedScene? baseScene = WardrobeModal.ResolveBaseScene(out string source);
                if (baseScene == null || source == WardrobeModal.FallbackBaseScenePath)
                    throw new InvalidOperationException($"modular elf base is not pulled (source={source})");
                var avatar = new Node3D { Name = "RetargetAvatar" };
                AddChild(avatar);
                Node3D model = baseScene.Instantiate<Node3D>();
                avatar.AddChild(model);
                Skeleton3D master = model.FindChildren("*", nameof(Skeleton3D), true, false).OfType<Skeleton3D>().First();
                foreach (AnimationPlayer p in model.FindChildren("*", nameof(AnimationPlayer), true, false).OfType<AnimationPlayer>())
                    p.Stop();
                WardrobeModal.AttachEquipmentToAvatar(avatar, wardrobeId);
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                if (ModularAvatarAssembler.For(avatar)?.GetSlotRoot("armor") == null)
                    throw new InvalidOperationException($"{key} ({wardrobeId}) did not mount on the armor slot");
                if (!KevinProfileRetargetModifier.ShouldDrive(model, master))
                    throw new InvalidOperationException($"{key}: KevinProfileRetargetModifier refuses this skeleton");
                AnimationPlayer player = KevinProfileRetargetModifier.Attach(model, master);
                Skeleton3D sourceSkel = model.GetNode<Skeleton3D>(KevinProfileRetargetModifier.SourceSkeletonName);
                master.ModifierCallbackModeProcess = Skeleton3D.ModifierCallbackModeProcessEnum.Manual;
                player.CallbackModeProcess = AnimationMixer.AnimationCallbackModeProcess.Manual;
                skelInModel = Transform3D.Identity;
                for (Node? n = master; n != null && n != model; n = n.GetParent())
                    if (n is Node3D n3)
                        skelInModel = n3.Transform * skelInModel;
                int[] idx = bones.Select(b => master.FindBone(b)).ToArray();
                float[][]? captured = null;
                void Capture() => captured = idx.Select(b =>
                {
                    Transform3D g = master.GetBoneGlobalPose(b);
                    Quaternion gq = g.Basis.GetRotationQuaternion(), lq = master.GetBonePoseRotation(b);
                    return new[] { g.Origin.X, g.Origin.Y, g.Origin.Z, gq.X, gq.Y, gq.Z, gq.W, lq.X, lq.Y, lq.Z, lq.W };
                }).ToArray();
                master.SkeletonUpdated += Capture;
                foreach ((string clip, double len) in clips)
                {
                    if (!player.HasAnimation(clip) || Math.Abs(player.GetAnimation(clip).Length - len) > 1e-4)
                        throw new InvalidOperationException($"{key}: clip {clip} missing or not {len}s in the driven library");
                    async Task<float[][]> At(float f)
                    {
                        captured = null;
                        sourceSkel.ResetBonePoses();
                        player.Play(clip);
                        player.Seek(Math.Round(len * f, 6), true);
                        master.Advance(0);
                        for (int i = 0; captured == null && i < 3; i++)
                            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                        return captured ?? throw new InvalidOperationException($"{key} {clip}@{f}: skeleton_updated never fired");
                    }
                    int first = live.Count;
                    foreach (float f in Fractions)
                        live.Add(new Sample(key, clip, f, Math.Round(len * f, 6), await At(f)));
                    // Re-sampled in reverse: a capture that lagged one sample behind would now carry a different neighbour.
                    foreach (float f in Fractions.Reverse())
                    {
                        float[][] again = await At(f), fwd = live[first + Array.IndexOf(Fractions, f)].Pose;
                        if (Enumerable.Range(0, fwd.Length).Any(i => Off(fwd[i], again[i])))
                        {
                            lagged++;
                            GD.PrintErr($"{Tag} FAIL {key} {clip}@{f}: reverse-order resample differs (stale or lagged capture)");
                        }
                    }
                }
                master.SkeletonUpdated -= Capture;
                avatar.QueueFree();
            }

            GD.Print($"{Tag} {(lagged == 0 ? "ok  " : "FAIL")} {live.Count} samples re-read in reverse order match (no stale or lagged capture)");
            int historyBad = await VerifyHistoryIndependence(clips, bones);
            int bad = lagged + historyBad + Distinguish(live, clips.Select(c => c.Name).ToArray());
            string path = ProjectSettings.GlobalizePath(AnimatedPosePath);
            string text = Serialize(live, bones, clips.Count, skelInModel);
            if (write)
            {
                System.IO.File.WriteAllText(path, text);
                GD.Print($"{Tag} wrote {AnimatedPosePath} ({live.Count} samples)");
            }
            return bad + Compare(path, live, bones, text[..text.IndexOf(SamplesKey, StringComparison.Ordinal)]);
        }

        // FF-20261219-2867860648f9: omitted optional channels (UpperChest) must stay at profile rest regardless of prior clip history.
        async Task<int> VerifyHistoryIndependence(List<(string Name, double Len)> clips, string[] bones)
        {
            double walkLen = clips.First(c => c.Name == "Walk").Len;
            double idleLen = clips.First(c => c.Name == "Idle").Len;
            PackedScene? baseScene = WardrobeModal.ResolveBaseScene(out string source);
            if (baseScene == null || source == WardrobeModal.FallbackBaseScenePath)
                throw new InvalidOperationException($"modular elf base is not pulled (source={source})");
            var avatar = new Node3D { Name = "RetargetHistoryAvatar" };
            AddChild(avatar);
            int bad = 0;
            try
            {
                Node3D model = baseScene.Instantiate<Node3D>();
                avatar.AddChild(model);
                Skeleton3D master = model.FindChildren("*", nameof(Skeleton3D), true, false).OfType<Skeleton3D>().First();
                foreach (AnimationPlayer p in model.FindChildren("*", nameof(AnimationPlayer), true, false).OfType<AnimationPlayer>())
                    p.Stop();
                WardrobeModal.AttachEquipmentToAvatar(avatar, Outfits[0].WardrobeId);
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                AnimationPlayer player = KevinProfileRetargetModifier.Attach(model, master);
                Skeleton3D sourceSkel = model.GetNode<Skeleton3D>(KevinProfileRetargetModifier.SourceSkeletonName);
                master.ModifierCallbackModeProcess = Skeleton3D.ModifierCallbackModeProcessEnum.Manual;
                player.CallbackModeProcess = AnimationMixer.AnimationCallbackModeProcess.Manual;
                int[] idx = bones.Select(b => master.FindBone(b)).ToArray();
                int upperChest = sourceSkel.FindBone("UpperChest");
                Quaternion upperChestRest = sourceSkel.GetBoneRest(upperChest).Basis.GetRotationQuaternion();
                float[] restQ = { upperChestRest.X, upperChestRest.Y, upperChestRest.Z, upperChestRest.W };

                float[][]? captured = null;
                void Capture() => captured = idx.Select(b =>
                {
                    Transform3D g = master.GetBoneGlobalPose(b);
                    Quaternion gq = g.Basis.GetRotationQuaternion(), lq = master.GetBonePoseRotation(b);
                    return new[] { g.Origin.X, g.Origin.Y, g.Origin.Z, gq.X, gq.Y, gq.Z, gq.W, lq.X, lq.Y, lq.Z, lq.W };
                }).ToArray();
                master.SkeletonUpdated += Capture;
                try
                {
                    async Task<float[][]> SampleNoReset(string clip, double t)
                    {
                        captured = null;
                        player.Play(clip);
                        player.Seek(Math.Round(t, 6), true);
                        master.Advance(0);
                        for (int i = 0; captured == null && i < 3; i++)
                            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                        return captured ?? throw new InvalidOperationException($"history check {clip}@{t}: skeleton_updated never fired");
                    }
                    float UpperChestOffRestDeg()
                    {
                        Quaternion q = sourceSkel.GetBonePoseRotation(upperChest);
                        return AngleDeg(new[] { q.X, q.Y, q.Z, q.W }, restQ, 0);
                    }

                    // 1. Fresh Walk (never played Idle).
                    var freshWalk = new List<float[][]>();
                    foreach (float f in Fractions)
                    {
                        freshWalk.Add(await SampleNoReset("Walk", walkLen * f));
                        float off = UpperChestOffRestDeg();
                        if (off > 0.001f)
                        {
                            bad++;
                            GD.PrintErr($"{Tag} FAIL fresh Walk@{f}: UpperChest {off:F4} deg off profile rest");
                        }
                    }

                    // 2. Non-vacuous check: Idle at 5% and 55% must move UpperChest away from rest.
                    await SampleNoReset("Idle", idleLen * 0.05);
                    float idle05Off = UpperChestOffRestDeg();
                    Quaternion idle05Q = sourceSkel.GetBonePoseRotation(upperChest);
                    if (idle05Off < 0.5f)
                    {
                        bad++;
                        GD.PrintErr($"{Tag} FAIL vacuous Idle@0.05: UpperChest only {idle05Off:F4} deg off rest");
                    }

                    // 3. Walk immediately after Idle@5% (no manual reset).
                    for (int k = 0; k < Fractions.Length; k++)
                    {
                        float[][] got = await SampleNoReset("Walk", walkLen * Fractions[k]);
                        float off = UpperChestOffRestDeg();
                        if (off > 0.001f || Enumerable.Range(0, got.Length).Any(i =>
                            new Vector3(got[i][0] - freshWalk[k][i][0], got[i][1] - freshWalk[k][i][1], got[i][2] - freshWalk[k][i][2]).Length() > 0.0001f
                            || AngleDeg(got[i], freshWalk[k][i], 3) > 0.01f || AngleDeg(got[i], freshWalk[k][i], 7) > 0.01f))
                        {
                            bad++;
                            GD.PrintErr($"{Tag} FAIL Walk@{Fractions[k]} after Idle@0.05 diverged from fresh Walk (UpperChest off rest {off:F4} deg)");
                        }
                    }

                    // 4. Walk immediately after Idle@55% (different exit time, no manual reset).
                    await SampleNoReset("Idle", idleLen * 0.55);
                    float idle55Off = UpperChestOffRestDeg();
                    Quaternion idle55Q = sourceSkel.GetBonePoseRotation(upperChest);
                    float idleDiff = AngleDeg(new[] { idle05Q.X, idle05Q.Y, idle05Q.Z, idle05Q.W }, new[] { idle55Q.X, idle55Q.Y, idle55Q.Z, idle55Q.W }, 0);
                    if (idle55Off < 0.5f || idleDiff < 0.1f)
                    {
                        bad++;
                        GD.PrintErr($"{Tag} FAIL vacuous Idle@0.55: offRest={idle55Off:F4} deg, diffFrom05={idleDiff:F4} deg");
                    }
                    for (int k = 0; k < Fractions.Length; k++)
                    {
                        float[][] got = await SampleNoReset("Walk", walkLen * Fractions[k]);
                        float off = UpperChestOffRestDeg();
                        if (off > 0.001f || Enumerable.Range(0, got.Length).Any(i =>
                            new Vector3(got[i][0] - freshWalk[k][i][0], got[i][1] - freshWalk[k][i][1], got[i][2] - freshWalk[k][i][2]).Length() > 0.0001f
                            || AngleDeg(got[i], freshWalk[k][i], 3) > 0.01f || AngleDeg(got[i], freshWalk[k][i], 7) > 0.01f))
                        {
                            bad++;
                            GD.PrintErr($"{Tag} FAIL Walk@{Fractions[k]} after Idle@0.55 diverged from fresh Walk (UpperChest off rest {off:F4} deg)");
                        }
                    }

                    // 5. Blended transition Idle@55% -> Walk (customBlend=0.15, advance 0.20s past blend).
                    await SampleNoReset("Idle", idleLen * 0.55);
                    captured = null;
                    player.Play("Walk", customBlend: 0.15);
                    player.Advance(0.20);
                    master.Advance(0);
                    for (int i = 0; captured == null && i < 3; i++)
                        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    float blendOff = UpperChestOffRestDeg();
                    if (blendOff > 0.001f)
                    {
                        bad++;
                        GD.PrintErr($"{Tag} FAIL blended Idle@0.55->Walk: UpperChest {blendOff:F4} deg off profile rest");
                    }
                }
                finally
                {
                    master.SkeletonUpdated -= Capture;
                }
            }
            finally
            {
                avatar.QueueFree();
            }
            GD.Print($"{Tag} {(bad == 0 ? "ok  " : "FAIL")} omitted-track history independence: fresh Walk == Walk after Idle@5%/55% & blended transition (UpperChest at profile rest)");
            return bad;
        }

        // Every clip must differ from every other clip beyond tolerance, else the fixture cannot catch a substitution.
        static int Distinguish(List<Sample> live, string[] clips)
        {
            int bad = 0;
            string outfit = Outfits[0].Key;
            for (int a = 0; a < clips.Length; a++)
                for (int b = a + 1; b < clips.Length; b++)
                {
                    float worst = 0f;
                    foreach (float f in Fractions)
                    {
                        Sample x = live.First(s => s.Outfit == outfit && s.Clip == clips[a] && s.Fraction == f);
                        Sample y = live.First(s => s.Outfit == outfit && s.Clip == clips[b] && s.Fraction == f);
                        for (int i = 0; i < x.Pose.Length; i++)
                            worst = Math.Max(worst, AngleDeg(x.Pose[i], y.Pose[i], 3));
                    }
                    if (worst <= 5f * AngleToleranceDeg)
                    {
                        bad++;
                        GD.PrintErr($"{Tag} FAIL {clips[a]} vs {clips[b]}: max bone angle {worst:F2} deg, indistinguishable at the fixture tolerance");
                    }
                }
            GD.Print($"{Tag} {(bad == 0 ? "ok  " : "FAIL")} {clips.Length * (clips.Length - 1) / 2} clip pairs distinguishable (> {5f * AngleToleranceDeg} deg)");
            return bad;
        }

        const string SamplesKey = "  \"samples\": [";

        static bool Off(float[] a, float[] b) =>
            new Vector3(a[0] - b[0], a[1] - b[1], a[2] - b[2]).Length() > PositionToleranceM
            || AngleDeg(a, b, 3) > AngleToleranceDeg || AngleDeg(a, b, 7) > AngleToleranceDeg;

        static float AngleDeg(float[] p, float[] q, int at)
        {
            // Angle of p * conj(q) via atan2 in double: acos(dot) in float32 reads ~0.15 deg on identical rotations.
            double ax = p[at], ay = p[at + 1], az = p[at + 2], aw = p[at + 3], bx = -q[at], by = -q[at + 1], bz = -q[at + 2], bw = q[at + 3];
            double x = aw * bx + ax * bw + ay * bz - az * by, y = aw * by - ax * bz + ay * bw + az * bx;
            double z = aw * bz + ax * by - ay * bx + az * bw, w = aw * bw - ax * bx - ay * by - az * bz;
            return (float)(2.0 * Math.Atan2(Math.Sqrt(x * x + y * y + z * z), Math.Abs(w)) * 180.0 / Math.PI);
        }

        static int Compare(string path, List<Sample> live, string[] bones, string header)
        {
            JsonDocument doc;
            string fileText;
            try { fileText = System.IO.File.ReadAllText(path); doc = JsonDocument.Parse(fileText); }
            catch (Exception e) { GD.PrintErr($"{Tag} cannot read {AnimatedPosePath}: {e.Message}"); return 1; }
            // Everything above the samples (space, tolerances, outfits, fractions, bones) must equal a fresh export byte for byte.
            int at = fileText.IndexOf(SamplesKey, StringComparison.Ordinal);
            if (at < 0 || fileText[..at] != header)
            {
                doc.Dispose();
                GD.PrintErr($"{Tag} {AnimatedPosePath}: header (coordinateSpace/tolerances/outfits/fractions/bones) differs from the live export; rerun with ATLAS_EXPORT_RETARGET_CONTRACT=1");
                return 1;
            }
            using (doc)
            {
                JsonElement root = doc.RootElement;
                if (!root.GetProperty("bones").EnumerateArray().Select(b => b.GetString()).SequenceEqual(bones))
                {
                    GD.PrintErr($"{Tag} {AnimatedPosePath}: bones differ from KevinProfileRetargetModifier pairs");
                    return 1;
                }
                JsonElement[] samples = root.GetProperty("samples").EnumerateArray().ToArray();
                if (samples.Length != live.Count)
                {
                    GD.PrintErr($"{Tag} {AnimatedPosePath}: {samples.Length} samples, live run has {live.Count}");
                    return 1;
                }
                float worstM = 0f, worstDeg = 0f;
                int bad = 0;
                for (int s = 0; s < samples.Length; s++)
                {
                    JsonElement e = samples[s];
                    Sample l = live[s];
                    if (e.GetProperty("outfit").GetString() != l.Outfit || e.GetProperty("clip").GetString() != l.Clip
                        || Math.Abs(e.GetProperty("fraction").GetSingle() - l.Fraction) > 1e-6f
                        || Math.Abs(e.GetProperty("timeSec").GetDouble() - l.TimeSec) > 1e-9)
                    {
                        GD.PrintErr($"{Tag} sample {s}: file has {e.GetProperty("outfit")} {e.GetProperty("clip")}@{e.GetProperty("fraction")}, live {l.Outfit} {l.Clip}@{l.Fraction}");
                        return 1;
                    }
                    float[][] pose = e.GetProperty("pose").EnumerateArray().Select(r => r.EnumerateArray().Select(v => v.GetSingle()).ToArray()).ToArray();
                    for (int i = 0; i < bones.Length; i++)
                    {
                        float[] a = pose[i], b = l.Pose[i];
                        float dm = new Vector3(a[0] - b[0], a[1] - b[1], a[2] - b[2]).Length();
                        float dd = Math.Max(AngleDeg(a, b, 3), AngleDeg(a, b, 7));
                        worstM = Math.Max(worstM, dm);
                        worstDeg = Math.Max(worstDeg, dd);
                        if (dm > PositionToleranceM || dd > AngleToleranceDeg)
                        {
                            if (bad++ < 10)
                                GD.PrintErr($"{Tag} FAIL {l.Outfit} {l.Clip}@{l.Fraction} {bones[i]}: {dm * 1000f:F2} mm, {dd:F3} deg");
                        }
                    }
                }
                GD.Print($"{Tag} {(bad == 0 ? "ok  " : "FAIL")} animated poses: {live.Count} samples x {bones.Length} bones, worst {worstM * 1000f:F3} mm / {worstDeg:F4} deg (tolerance {PositionToleranceM * 1000f} mm / {AngleToleranceDeg} deg)");
                return bad == 0 ? 0 : 1;
            }
        }

        static string R6(float v) => Math.Round(v, 6).ToString("0.######", CultureInfo.InvariantCulture);

        static string Serialize(List<Sample> live, string[] bones, int clipCount, Transform3D skelInModel)
        {
            var sb = new StringBuilder();
            sb.Append("{\n");
            sb.Append("  \"schemaVersion\": 1,\n");
            sb.Append("  \"id\": \"humanoid_f_v1_animated_poses\",\n");
            sb.Append("  \"retargetContract\": \"game-client/assets/data/animations/humanoid_retarget_v1.contract.json\",\n");
            sb.Append("  \"clipContract\": \"game-client/assets/data/animations/humanoid_f_v1.contract.json\",\n");
            sb.Append("  \"library\": \"anim:humanoid_f_v1\",\n");
            sb.Append($"  \"generator\": \"game-client/src/World/RetargetContractVerify.cs (ATLAS_EXPORT_RETARGET_CONTRACT=1, KevinProfileRetargetModifier on char_elf_f_base, Godot {Engine.GetVersionInfo()["string"]})\",\n");
            sb.Append("  \"coordinateSpace\": { \"frame\": \"master Skeleton3D local space (Skeleton3D.GetBoneGlobalPose), i.e. relative to the skeleton node, not the model root or world\", \"handedness\": \"right-handed\", \"up\": \"+Y\", \"units\": \"metres\", \"quaternionOrder\": \"xyzw\", ");
            sb.Append($"\"skeletonInModelRoot\": {{ \"origin\": {V(skelInModel.Origin)}, \"basisRows\": [{V(skelInModel.Basis.Row0)}, {V(skelInModel.Basis.Row1)}, {V(skelInModel.Basis.Row2)}] }} }},\n");
            sb.Append($"  \"tolerances\": {{ \"positionM\": {F(PositionToleranceM)}, \"angleDeg\": {F(AngleToleranceDeg)}, \"angleMetric\": \"2*atan2(|vec(q_ref * conj(q_got))|, |w(q_ref * conj(q_got))|) in degrees\" }},\n");
            sb.Append("  \"poseLayout\": [\"globalPos.x\", \"globalPos.y\", \"globalPos.z\", \"globalQuat.x\", \"globalQuat.y\", \"globalQuat.z\", \"globalQuat.w\", \"localQuat.x\", \"localQuat.y\", \"localQuat.z\", \"localQuat.w\"],\n");
            sb.Append($"  \"sampleFractions\": [{string.Join(", ", Fractions.Select(F))}],\n");
            sb.Append($"  \"outfits\": [{string.Join(", ", Outfits.Select(o => $"{{ \"key\": {S(o.Key)}, \"wardrobeId\": {S(o.WardrobeId)} }}"))}],\n");
            sb.Append($"  \"bones\": [{string.Join(", ", bones.Select(S))}],\n");
            sb.Append($"  \"keyJoints\": [{string.Join(", ", KeyJoints.Select(S))}],\n");
            sb.Append($"  \"sampleCount\": {live.Count},\n");
            sb.Append("  \"samples\": [\n");
            for (int s = 0; s < live.Count; s++)
            {
                Sample l = live[s];
                sb.Append($"    {{ \"outfit\": {S(l.Outfit)}, \"clip\": {S(l.Clip)}, \"fraction\": {F(l.Fraction)}, \"timeSec\": {l.TimeSec.ToString("R", CultureInfo.InvariantCulture)}, \"pose\": [");
                sb.Append(string.Join(", ", l.Pose.Select(r => "[" + string.Join(", ", r.Select(R6)) + "]")));
                sb.Append(s + 1 < live.Count ? "] },\n" : "] }\n");
            }
            sb.Append("  ]\n}\n");
            return sb.ToString();
        }
    }
}
