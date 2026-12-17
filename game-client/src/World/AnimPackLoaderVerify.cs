using System;
using System.Linq;
using Godot;

namespace AtlasWorld.Client.World
{
    /// ATLAS_VERIFY_ANIM_PACK=1: every HumanoidAnimPack.Load outcome against the gitignored studio-cache fixtures.
    /// A case passes only on its exact expected reason; a throw or any other reason is a failure.
    public static class AnimPackLoaderVerify
    {
        const string Tag = "[AnimPackLoaderVerify]";
        const string Library = "3c9a7f6ce030862b1810e0b6edd568ee566d437ee727b3092bbed41920c60f77";
        const string SwappedIdle = "dd8e5cc94e3769ec86f1c337de0cc949e4819bb94eac3e3adde00c008ea4abe0";
        const string ContractPath = "res://assets/data/animations/humanoid_f_v1.contract.json";

        // Typed here by hand, not read from HumanoidAnimPack.Table: the test must not borrow the answer from the code under test.
        static readonly (string n, double len, int tr, Animation.LoopModeEnum lp)[] Want = {
            ("Idle", 10.0, 53, Animation.LoopModeEnum.Linear), ("Walk", 0.8, 56, Animation.LoopModeEnum.Linear), ("Run", 0.6, 56, Animation.LoopModeEnum.Linear),
            ("CombatIdle", 1.3333334, 57, Animation.LoopModeEnum.Linear), ("Attack_1H_1", 1.1, 57, Animation.LoopModeEnum.None), ("Attack_1H_2", 1.4, 57, Animation.LoopModeEnum.None),
            ("Attack_1H_3", 1.3, 57, Animation.LoopModeEnum.None), ("Hit", 1.0, 57, Animation.LoopModeEnum.None), ("Death", 1.5, 57, Animation.LoopModeEnum.None) };

        public static int Run(Node host)
        {
            int bad = 0, cases = 0;
            string J;
            try { J = System.IO.File.ReadAllText(ProjectSettings.GlobalizePath(ContractPath)); }
            catch (Exception e) { GD.PrintErr($"{Tag} cannot read {ContractPath}: {e.Message}"); GD.Print($"{Tag} VERDICT FAIL (contract unreadable)"); return 1; }
            string cp = HumanoidAnimPack.CachePath(Library);
            string G = Library, SW = SwappedIdle;

            void T(string n, string p, string sha, string? j, string want)
            {
                cases++;
                AnimationLibrary? l = null;
                string r;
                try { l = HumanoidAnimPack.Load(p, sha, j, out r); }
                catch (Exception e) { r = "THREW " + e.GetType().Name; }
                bool ok = want == "ok" ? l != null && r == "ok" : l == null && r == want;
                if (ok && l != null)
                {
                    ok = l.GetAnimationList().Select(x => x.ToString()).ToHashSet().SetEquals(Want.Select(w => w.n));
                    foreach (var w in Want)
                    {
                        Animation a = l.GetAnimation(w.n);
                        bool k = (float)a.Length == (float)w.len && a.GetTrackCount() == w.tr && a.LoopMode == w.lp;
                        ok &= k;
                        GD.Print($"{Tag}      {(k ? "=" : "!")} {w.n} len={a.Length:F4} tracks={a.GetTrackCount()} loop={a.LoopMode}");
                    }
                }
                if (!ok) bad++;
                GD.Print($"{Tag} {(ok ? "ok  " : "FAIL")} {n} -> {(l == null ? "refused" : "9 clips")}, reason={r}{(ok ? "" : $" (wanted {want})")}");
            }
            string R(string a, string b)
            {
                int i = J.IndexOf(a, StringComparison.Ordinal);
                if (i < 0) throw new InvalidOperationException("control text not found: " + a);
                return J[..i] + b + J[(i + a.Length)..];
            }
            string Flip(string clip)
            {
                int c = J.IndexOf($"\"{clip}\"", StringComparison.Ordinal), l = J.IndexOf("\"loop\"", c, StringComparison.Ordinal), v = J.IndexOfAny(new[] { 't', 'f' }, l + 6);
                bool t = J[v] == 't';
                return J[..v] + (t ? "false" : "true") + J[(v + (t ? 4 : 5))..];
            }
            const string IdleClip = "\"Idle\": { \"lengthSec\": 10.0, \"tracks\": 53, \"loop\": true }, ";

            try
            {
                T("valid", cp, G, J, "ok");
                foreach (var w in Want) T($"contract: {w.n} loop flag flipped", cp, G, Flip(w.n), $"contract: {w.n} loop");
                T("contract: empty text", cp, G, "", "contract: not valid JSON");
                T("contract: file absent", cp, G, null, "contract: not valid JSON");
                T("contract: cut in half", cp, G, J[..(J.Length / 2)], "contract: not valid JSON");
                T("contract: an array", cp, G, "[]", "contract: no clips object");
                T("contract: null", cp, G, "null", "contract: no clips object");
                T("contract: clips is a number", cp, G, "{\"clips\":1}", "contract: no clips object");
                T("contract: no clips", cp, G, "{}", "contract: no clips object");
                T("contract: clip missing", cp, G, R("\"Death\"", "\"Deth\""), "contract: extra clip Deth");
                T("contract: empty clips", cp, G, "{\"clips\":{}}", "contract: missing clip Idle");
                T("contract: loop as text", cp, G, R("\"loop\": true", "\"loop\": \"true\""), "contract: Idle loop");
                T("contract: ten clips", cp, G, R("\"clips\": {", "\"clips\": { \"Extra\": { \"lengthSec\": 1.0, \"tracks\": 57, \"loop\": false }, "), "contract: extra clip Extra");
                T("contract: tracks 53.5", cp, G, R("\"tracks\": 53", "\"tracks\": 53.5"), "contract: Idle tracks");
                T("contract: length changed", cp, G, R("\"lengthSec\": 10", "\"lengthSec\": 9"), "contract: Idle lengthSec");
                T("GLB missing", "user://anim_pack_none.glb", G, J, "missing");
                T("GLB hash differs", cp, SW, J, "sha");
                T("swapped Idle, hash right for the wrong file", HumanoidAnimPack.CachePath(SW), SW, J, "length Idle 2.700");
                T("a PNG, hash agrees", "res://icon.png", FileAccess.GetSha256("res://icon.png"), J, "type");
                string flipPath = "user://anim_pack_flip.glb";
                byte[] b = FileAccess.GetFileAsBytes(cp);
                b[5000] ^= 1;
                System.IO.File.WriteAllBytes(ProjectSettings.GlobalizePath(flipPath), b);
                T("one byte changed on disk", flipPath, G, J, "sha");
                System.IO.File.Delete(ProjectSettings.GlobalizePath(flipPath));

                T("adversarial: key \\uD800 replaces Idle", cp, G, R("\"Idle\"", "\"\\uD800\""), "contract: invalid text");
                T("adversarial: key \\uDEAD replaces Idle", cp, G, R("\"Idle\"", "\"\\uDEAD\""), "contract: invalid text");
                T("adversarial: string value \\uDEAD", cp, G, R("\"loop\": true", "\"loop\": \"\\uDEAD\""), "contract: invalid text");
                T("adversarial: raw lone surrogate char in a key", cp, G, R("\"Idle\"", "\"Idle\uD800\""), "contract: invalid text");
                T("adversarial: duplicate loop false then true", cp, G, R("\"loop\": true", "\"loop\": false, \"loop\": true"), "contract: duplicate loop");
                T("adversarial: duplicate clip key Idle", cp, G, R("\"clips\": {", "\"clips\": { " + IdleClip), "contract: duplicate Idle");
                T("adversarial: duplicate clips at root", cp, G, "{\"clips\": {}, " + J.TrimStart()[1..], "contract: duplicate clips");
                T("strict: lengthSec spelled 1e1", cp, G, R("\"lengthSec\": 10.0,", "\"lengthSec\": 1e1,"), "contract: Idle lengthSec");
                T("strict: lengthSec spelled 10.00", cp, G, R("\"lengthSec\": 10.0,", "\"lengthSec\": 10.00,"), "contract: Idle lengthSec");
                T("strict: extra field in a clip", cp, G, R("\"loop\": true", "\"loop\": true, \"loopMode\": \"pingpong\""), "contract: Idle extra field loopMode");
                T("strict: extra field at root", cp, G, "{\"version\": 2, " + J.TrimStart()[1..], "contract: extra field version");
                T("adversarial: lengthSec 10.0005", cp, G, R("\"lengthSec\": 10.0,", "\"lengthSec\": 10.0005,"), "contract: Idle lengthSec");
                T("adversarial: tracks 53.0", cp, G, R("\"tracks\": 53,", "\"tracks\": 53.0,"), "contract: Idle tracks");

                void M(string n, string? json, string want)
                {
                    cases++;
                    string r;
                    try { r = HumanoidAnimPack.CheckManifest(json); }
                    catch (Exception e) { r = "THREW " + e.GetType().Name; }
                    if (r != want) bad++;
                    GD.Print($"{Tag} {(r == want ? "ok  " : "FAIL")} manifest: {n} -> '{r}'{(r == want ? "" : $" (wanted '{want}')")}");
                }
                string Entry(string kind, string extra = "") =>
                    $"{{\"entries\":{{\"anim:humanoid_f_v1\":{{\"kind\":\"{kind}\",{extra}\"scene\":\"{cp}\",\"pull\":{{\"sha256\":\"{G}\"}}}}}}}}";
                M("valid", Entry("animationLibrary"), "");
                M("kind is an escaped lone \\uD800", Entry("\\uD800"), "invalid text");
                M("kind is an escaped lone \\uDEAD", Entry("\\uDEAD"), "invalid text");
                M("kind holds a raw lone surrogate char", Entry("\uD800"), "invalid text");
                M("a key is an escaped lone \\uD800", Entry("animationLibrary", "\"\\uD800\":1,"), "invalid text");
                M("duplicate kind, right one last", Entry("animation", "\"kind\":\"animationLibrary\","), "duplicate kind");
                M("file absent", null, "unreadable");
                M("cut in half", Entry("animationLibrary")[..60], "not valid JSON");

                // A non-bone track inside the real file's clips, same track count: refused by name, never loaded.
                void NonBone(string n, string want, Action<Animation> mutate)
                {
                    cases++;
                    var doc = new GltfDocument();
                    var state = new GltfState();
                    Node? root = doc.AppendFromBuffer(FileAccess.GetFileAsBytes(cp), "", state) == Error.Ok ? doc.GenerateScene(state, 30, false, false) : null;
                    string r = "parse";
                    AnimationLibrary? l = null;
                    try
                    {
                        if (root?.FindChildren("*", "AnimationPlayer", true, false) is { Count: 1 } ps)
                        {
                            var src = (AnimationPlayer)ps[0];
                            int before = src.GetAnimation("Idle").GetTrackCount();
                            mutate(src.GetAnimation("Idle"));
                            if (src.GetAnimation("Idle").GetTrackCount() != before) r = "control changed the track count";
                            else l = HumanoidAnimPack.BuildFrom(src, out r);
                        }
                    }
                    catch (Exception e) { r = "THREW " + e.GetType().Name; }
                    finally { root?.Free(); }
                    bool ok = l == null && r == want;
                    if (!ok) bad++;
                    GD.Print($"{Tag} {(ok ? "ok  " : "FAIL")} {n} -> {(l == null ? "refused" : "9 clips")}, reason={r}{(ok ? "" : $" (wanted {want})")}");
                }
                NonBone("non-bone track: Idle rotation track moved onto node Prop", "bone Idle Prop", a => a.TrackSetPath(0, "Prop"));
                NonBone("non-bone track: Idle track replaced by a value track", "track-type Idle Value", a =>
                {
                    a.RemoveTrack(0);
                    int t = a.AddTrack(Animation.TrackType.Value);
                    a.TrackSetPath(t, "Prop:visible");
                    a.TrackInsertKey(t, 0.0, true);
                });
            }
            catch (Exception e)
            {
                bad++;
                GD.PrintErr($"{Tag} FAIL harness threw {e.GetType().Name}: {e.Message}");
            }

            GD.Print($"{Tag} {cases} cases, {bad} failed");
            GD.Print($"{Tag} VERDICT {(bad == 0 ? "PASS" : $"FAIL ({bad})")}");
            return bad == 0 ? 0 : 1;
        }
    }
}
