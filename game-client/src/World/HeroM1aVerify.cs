using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using Atlas.Protocol;
using Google.FlatBuffers;
using Godot;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.UI.Widgets;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// ATLAS_VERIFY_HERO_M1A=1 (F-440 §7–§8). The parent process runs no game: it starts one child Godot process per case
    /// (one fault per process, in the real VerticalSlice scene), collects each child's result file, and compares every
    /// fallback's mesh signature (exact surface vertex counts) with ATLAS_PLAYER_KEY=player. A DIFF is a FAIL.
    /// Children are selected by ATLAS_HERO_M1A_CASE and never print the parent's VERDICT line.
    /// </summary>
    public partial class HeroM1aVerify : Node
    {
        const string Tag = "[HeroM1aVerify]";
        const string CaseEnv = "ATLAS_HERO_M1A_CASE", FaultEnv = "ATLAS_HERO_M1A_FAULT", OutEnv = "ATLAS_HERO_M1A_OUT";
        const string WantEnv = "ATLAS_HERO_M1A_WANT", KindEnv = "ATLAS_HERO_M1A_KIND", WardrobeEnv = "ATLAS_HERO_M1A_WARDROBE";
        const int Parallel = 3, ChildTimeoutSec = 170;
        const uint Mob = 4242;
        const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;

        public static bool Requested() => OS.GetEnvironment("ATLAS_VERIFY_HERO_M1A") == "1";
        /// Read once at startup: the parent later sets CaseEnv in its own environment to hand it to each child.
        public static readonly bool IsChild = OS.GetEnvironment(CaseEnv) != "";

        // ---------------------------------------------------------------- parent

        /// Manifest: which manifest HumanoidAnimPack reads. "pack" = the real one plus the approved anim:humanoid_f_v1 entry (scratch),
        /// "real" = the real manifest as committed, read with no override, "missing" = the real one without that entry,
        /// "wrong_sha" / "wrong_path" / "wrong_kind" / "surrogate_kind" = scratch entries with one field changed,
        /// "invalid" = a cut JSON file, "unreadable" = no file at the path.
        record Case(string Name, string Kind, string Map, string PlayerKey, string Fault, string Want, bool Wardrobe = false, string Manifest = "pack");

        const string MissingEntry = "animation: manifest: missing anim:humanoid_f_v1";
        /// Promotion adds the entry to the real manifest. Before it the game must refuse the pack by name, after it the elf must load.
        static readonly bool Promoted = JsonNode.Parse(FileAccess.GetFileAsString(AssetRegistry.DefaultManifestPath))?["entries"]?[HumanoidAnimPack.ManifestKey] != null;

        static readonly Case[] Cases =
        {
            new("loader", "loader", "", "", "", ""),
            new("anim", "anim", "", "", "", ""),
            new("combat", "combat", "", "", "", ""),
            new("freja_complete", "hero", "", "", "", "ok", Wardrobe: true),
            new("freja_player", "hero", "", "player", "", "not asked for"),
            new("freja_no_body", "hero", "", "", "body", "body"),
            new("freja_no_outfit", "hero", "", "", "outfit", "outfit"),
            new("freja_no_hair", "hero", "", "", "hair", "hair"),
            new("freja_no_sword", "hero", "", "", "sword", "sword"),
            new("freja_library_missing", "hero", "", "", "library_missing", "animation: missing"),
            new("freja_library_wrong_sha", "hero", "", "", "library_wrong_sha", "animation: sha"),
            new("freja_contract_cut", "hero", "", "", "contract_cut", "animation: contract: not valid JSON"),
            new("freja_contract_absent", "hero", "", "", "contract_absent", "animation: contract: missing"),
            new("freja_contract_walk_loop", "hero", "", "", "contract_walk_loop", "animation: contract: Walk loop"),
            new("freja_contract_lone_surrogate", "hero", "", "", "contract_lone_surrogate", "animation: contract: invalid text"),
            new("freja_playback_no_speed", "hero", "", "", "playback_no_speed", "animation: playback"),
            new("freja_manifest_real", "hero", "", "", "", Promoted ? "ok" : MissingEntry, Manifest: "real"),
            new("freja_manifest_missing", "hero", "", "", "", MissingEntry, Manifest: "missing"),
            new("freja_manifest_wrong_sha", "hero", "", "", "", "animation: manifest: sha", Manifest: "wrong_sha"),
            new("freja_manifest_wrong_path", "hero", "", "", "", "animation: manifest: scene", Manifest: "wrong_path"),
            new("freja_manifest_wrong_kind", "hero", "", "", "", "animation: manifest: kind", Manifest: "wrong_kind"),
            new("freja_manifest_surrogate_kind", "hero", "", "", "", "animation: manifest: invalid text", Manifest: "surrogate_kind"),
            new("freja_manifest_unreadable", "hero", "", "", "", "animation: manifest: unreadable", Manifest: "unreadable"),
            new("freja_manifest_invalid", "hero", "", "", "", "animation: manifest: not valid JSON", Manifest: "invalid"),
            new("maro_complete", "hero", "maro-bell", "", "", "ok", Wardrobe: true),
            new("maro_player", "hero", "maro-bell", "player", "", "not asked for"),
            new("maro_no_body", "hero", "maro-bell", "", "body", "body"),
        };

        // Runs that must be the exact same character: each fallback as the old hero on request, on the same map; the real manifest as whichever hero it selects.
        static readonly (string Run, string Reference)[] SameCharacter =
        {
            ("freja_manifest_real", Promoted ? "freja_complete" : "freja_player"), ("freja_manifest_surrogate_kind", "freja_player"),
            ("freja_no_body", "freja_player"), ("freja_no_outfit", "freja_player"), ("freja_no_hair", "freja_player"),
            ("freja_no_sword", "freja_player"), ("freja_library_missing", "freja_player"), ("freja_library_wrong_sha", "freja_player"),
            ("freja_contract_cut", "freja_player"), ("freja_contract_absent", "freja_player"), ("freja_contract_walk_loop", "freja_player"),
            ("freja_contract_lone_surrogate", "freja_player"), ("freja_playback_no_speed", "freja_player"), ("freja_manifest_missing", "freja_player"),
            ("freja_manifest_wrong_sha", "freja_player"), ("freja_manifest_wrong_path", "freja_player"), ("freja_manifest_wrong_kind", "freja_player"),
            ("freja_manifest_unreadable", "freja_player"), ("freja_manifest_invalid", "freja_player"), ("maro_no_body", "maro_player"),
        };

        int _bad;
        readonly Dictionary<string, int> _running = new();
        readonly Dictionary<string, double> _started = new();
        int _next;
        double _clock;
        string _outDir = "";
        bool _done;

        public override void _Ready()
        {
            if (IsChild)
            {
                ProcessPriority = 100000;
                RunChild();
                return;
            }
            // One directory per invocation: concurrent or later runs never delete each other's results.
            _outDir = ProjectSettings.GlobalizePath($"user://hero_m1a/run_{OS.GetProcessId()}_{Time.GetTicksUsec()}");
            System.IO.Directory.CreateDirectory(_outDir);
            WriteManifests();
            GD.Print($"{Tag} {Cases.Length} cases, one Godot process each, {Parallel} at a time; Godot {Engine.GetVersionInfo()["string"]}; real manifest {(Promoted ? "has" : "lacks")} {HumanoidAnimPack.ManifestKey}; output {_outDir}");
        }

        public override void _Process(double delta)
        {
            if (IsChild)
            {
                var t = _frame;
                _frame = null;
                // Under Godot's SynchronizationContext .NET refuses to inline the continuation and queues it on the thread pool:
                // the test then raced the main loop (and could null a fresh _frame, hanging the child until its timeout).
                var godotContext = System.Threading.SynchronizationContext.Current;
                System.Threading.SynchronizationContext.SetSynchronizationContext(null);
                try { t?.SetResult(); }
                finally { System.Threading.SynchronizationContext.SetSynchronizationContext(godotContext); }
                return;
            }
            if (_done)
                return;
            _clock += delta;
            foreach (string name in _running.Keys.ToList())
            {
                int pid = _running[name];
                // The child writes its result file last, then quits; a finished child can still read as running until reaped.
                if (System.IO.File.Exists($"{_outDir}/{name}.txt") || !OS.IsProcessRunning(pid))
                {
                    _running.Remove(name);
                    GD.Print($"{Tag} case {name} finished after {_clock - _started[name]:F1} s");
                }
                else if (_clock - _started[name] > ChildTimeoutSec)
                {
                    // Before the kill: what the stuck process is and where its threads wait (macOS sample), kept with the case log.
                    var ps = new Godot.Collections.Array();
                    OS.Execute("/bin/ps", new[] { "-o", "pid,ppid,stat,etime,command", "-p", pid.ToString() }, ps, true);
                    OS.Execute("/usr/bin/sample", new[] { pid.ToString(), "2", "-file", $"{_outDir}/{name}.sample.txt" });
                    GD.Print($"{Tag} case {name} stuck: {string.Join(" ", ps).Replace('\n', ' ')}; stack in {_outDir}/{name}.sample.txt");
                    OS.Kill(pid);
                    _running.Remove(name);
                    GD.Print($"{Tag} case {name} killed after {ChildTimeoutSec} s");
                }
            }
            while (_running.Count < Parallel && _next < Cases.Length)
                Start(Cases[_next++]);
            if (_running.Count == 0 && _next >= Cases.Length)
            {
                _done = true;
                Collect();
            }
        }

        void WriteManifests()
        {
            void W(string name, string scene, string sha) => HumanoidAnimPack.WriteTestManifest($"{_outDir}/manifest_{name}.json", scene, sha);
            W("pack", HumanoidAnimPack.LibraryPath, HumanoidAnimPack.LibrarySha);
            W("wrong_sha", HumanoidAnimPack.LibraryPath, new string('0', 64));
            W("wrong_path", "res://elsewhere/hero_m1a_elsewhere.glb", HumanoidAnimPack.LibrarySha);
            HumanoidAnimPack.WriteTestManifest($"{_outDir}/manifest_wrong_kind.json", HumanoidAnimPack.LibraryPath, HumanoidAnimPack.LibrarySha, "animation");
            HumanoidAnimPack.WriteTestManifestWithoutEntry($"{_outDir}/manifest_missing.json");
            string pack = System.IO.File.ReadAllText($"{_outDir}/manifest_pack.json");
            const string goodKind = "\"kind\":\"animationLibrary\"";
            if (pack.Split(goodKind).Length != 2) throw new InvalidOperationException("control text not found exactly once: " + goodKind);
            System.IO.File.WriteAllText($"{_outDir}/manifest_surrogate_kind.json", pack.Replace(goodKind, "\"kind\":\"\\uD800\""));
            System.IO.File.WriteAllText($"{_outDir}/manifest_invalid.json", "{\"entries\": {");
            System.IO.File.Delete($"{_outDir}/manifest_unreadable.json");
        }

        void Start(Case c)
        {
            OS.SetEnvironment(CaseEnv, c.Name);
            OS.SetEnvironment(KindEnv, c.Kind);
            OS.SetEnvironment(FaultEnv, c.Fault);
            OS.SetEnvironment(WantEnv, c.Want);
            OS.SetEnvironment(WardrobeEnv, c.Wardrobe ? "1" : "");
            OS.SetEnvironment("ATLAS_MAP_ID", c.Map);
            OS.SetEnvironment("ATLAS_PLAYER_KEY", c.PlayerKey);
            // A closed port: no live server (another session's included) can send this child snapshots.
            OS.SetEnvironment("ATLAS_SERVER_RS_ENDPOINT", "ws://127.0.0.1:9/ws?token=dev-token:hero-m1a");
            OS.SetEnvironment(OutEnv, $"{_outDir}/{c.Name}.txt");
            OS.SetEnvironment(HumanoidAnimPack.TestManifestEnv, c.Manifest == "real" ? "" : $"{_outDir}/manifest_{c.Manifest}.json");
            string[] args = { "--headless", "--quiet", "--fixed-fps", "60", "--log-file", $"{_outDir}/{c.Name}.log", "--path", ProjectSettings.GlobalizePath("res://") };
            int pid = OS.CreateProcess(OS.GetExecutablePath(), args);
            if (pid <= 0)
            {
                Fail($"case {c.Name} started", $"OS.CreateProcess returned {pid}");
                return;
            }
            _running[c.Name] = pid;
            _started[c.Name] = _clock;
        }

        void Collect()
        {
            var sig = new Dictionary<string, string>();
            foreach (Case c in Cases)
            {
                string path = $"{_outDir}/{c.Name}.txt";
                string[] lines = System.IO.File.Exists(path) ? System.IO.File.ReadAllLines(path) : Array.Empty<string>();
                foreach (string l in lines)
                    GD.Print($"{Tag} [{c.Name}] {l}");
                int fails = lines.Count(l => l.StartsWith("FAIL", StringComparison.Ordinal));
                bool verdict = lines.Contains("CASE PASS");
                if (fails > 0 || !verdict)
                {
                    Fail($"case {c.Name}", fails > 0 ? $"{fails} check(s) failed" : "no CASE PASS line (crashed, timed out or quit early)");
                    string log = $"{_outDir}/{c.Name}.log";
                    foreach (string l in System.IO.File.Exists(log) ? System.IO.File.ReadLines(log).TakeLast(25) : new[] { "no log file " + log })
                        GD.Print($"{Tag} [{c.Name}] log| {l}");
                }
                else
                    GD.Print($"{Tag} ok   case {c.Name}: {lines.Count(l => l.StartsWith("ok", StringComparison.Ordinal))} checks");
                if (lines.FirstOrDefault(l => l.StartsWith("SIG ", StringComparison.Ordinal)) is { } s)
                    sig[c.Name] = s;
            }
            foreach ((string run, string reference) in SameCharacter)
            {
                bool same = sig.TryGetValue(run, out string? a) && sig.TryGetValue(reference, out string? b) && a == b;
                if (same) GD.Print($"{Tag} ok   same {run} == {reference} (meshes, exact surface vertex counts, bones, clips)");
                else Fail($"DIFF {run} vs {reference}", $"{(sig.TryGetValue(run, out string? x) ? x : "no SIG")} | {(sig.TryGetValue(reference, out string? y) ? y : "no SIG")}");
            }
            GD.Print($"{Tag} VERDICT {(_bad == 0 ? "PASS" : $"FAIL ({_bad})")}");
            GetTree().Quit(_bad == 0 ? 0 : 1);
        }

        void Fail(string n, string d)
        {
            _bad++;
            GD.Print($"{Tag} FAIL {n}: {d}");
        }

        // ---------------------------------------------------------------- child

        /// <summary>Called by VerticalSliceRoot before it builds the hero: sets this case's single fault.</summary>
        public static void ApplyCaseSeams()
        {
            string fault = OS.GetEnvironment(FaultEnv);
            if (fault is "body" or "outfit" or "hair" or "sword")
                HeroAssembly.DropForTest = fault;
            string contract = FileAccess.GetFileAsString(HumanoidAnimPack.ContractPath);
            string Temp(string text)
            {
                string p = $"{System.IO.Path.GetDirectoryName(OS.GetEnvironment(OutEnv))}/seam_{fault}.json";
                System.IO.File.WriteAllText(p, text);
                return p;
            }
            switch (fault)
            {
                case "library_missing": HumanoidAnimPack.LibraryPathForTest = "user://hero_m1a_none.glb"; break;
                case "library_wrong_sha": HumanoidAnimPack.ShaForTest = new string('0', 64); break;
                case "playback_no_speed":
                    string playback = FileAccess.GetFileAsString(HumanoidAnimPack.PlaybackPath);
                    if (!playback.Contains("\"Attack_1H_2\"", StringComparison.Ordinal)) throw new InvalidOperationException("control text not found: Attack_1H_2");
                    HumanoidAnimPack.PlaybackPathForTest = Temp(playback.Replace("\"Attack_1H_2\"", "\"Idle\""));
                    break;
                case "contract_cut": HumanoidAnimPack.ContractPathForTest = Temp(contract[..(contract.Length / 2)]); break;
                case "contract_absent": HumanoidAnimPack.ContractPathForTest = $"{System.IO.Path.GetDirectoryName(OS.GetEnvironment(OutEnv))}/no_such_contract.json"; break;
                case "contract_walk_loop":
                    int w = contract.IndexOf("\"Walk\"", StringComparison.Ordinal), l = w < 0 ? -1 : contract.IndexOf("\"loop\": true", w, StringComparison.Ordinal);
                    if (l < 0) throw new InvalidOperationException("control text not found: Walk loop");
                    HumanoidAnimPack.ContractPathForTest = Temp(contract[..l] + "\"loop\": false" + contract[(l + "\"loop\": true".Length)..]);
                    break;
                case "contract_lone_surrogate":
                    if (!contract.Contains("\"Idle\"", StringComparison.Ordinal)) throw new InvalidOperationException("control text not found: Idle");
                    HumanoidAnimPack.ContractPathForTest = Temp(contract.Replace("\"Idle\"", "\"\\uD800\""));
                    break;
            }
        }

        VerticalSliceRoot V = null!;
        AnimationController C = null!;
        TaskCompletionSource? _frame;
        readonly List<string> _out = new();
        int _childBad, _offMain;
        uint _tick = 10;
        Action<WorldSnapshot>? _tap;

        async void RunChild()
        {
            try
            {
                V = GetParent<VerticalSliceRoot>();
                string kind = OS.GetEnvironment(KindEnv);
                if (kind == "loader")
                {
                    int rc = AnimPackLoaderVerify.Run(this);
                    T("AnimPackLoaderVerify (contract cases, non-bone tracks)", rc == 0, $"exit {rc}; see its own lines");
                }
                else
                {
                    await Next(10);
                    V.Connection.SetProcess(false);
                    // The scene's failed connect resets the entity manager; own the player id so probe snapshots land.
                    V.Entities.SetOwnPlayer(V.Connection.LocalWireId.ToString());
                    C = Get<AnimationController>(V, "_playerAnimController");
                    V.SetPeacefulMode(false);
                    V.SetAutoCombat(false);
                    if (kind == "hero") await HeroCase();
                    else if (kind == "anim") await AnimCase();
                    else if (kind == "combat")
                    {
                        await CombatCase();
                        // Last: its snapshots leave a locked mob in the scene.
                        await HitKindCase();
                    }
                    else T("known case kind", false, kind);
                }
            }
            catch (Exception e)
            {
                T("no exception", false, e.ToString().Replace('\n', ' '));
            }
            T("every Next() frame wait resumed on the main thread", _offMain == 0, $"{_offMain} resumptions on another thread");
            _out.Add(_childBad == 0 ? "CASE PASS" : $"CASE FAIL ({_childBad})");
            string outPath = OS.GetEnvironment(OutEnv);
            System.IO.File.WriteAllLines(outPath + ".tmp", _out);
            System.IO.File.Move(outPath + ".tmp", outPath, true); // atomic: the parent treats the file as "finished"
            GetTree().Quit(_childBad == 0 ? 0 : 1);
        }

        /// <summary>Resumes inside this node's _Process (after every other node, ProcessPriority), on the main thread.</summary>
        async Task Next(int n = 1)
        {
            for (int i = 0; i < n; i++)
            {
                _frame = new TaskCompletionSource();
                await _frame.Task.ConfigureAwait(false);
                if (OS.GetThreadCallerId() != OS.GetMainThreadId()) _offMain++;
            }
        }

        void T(string n, bool ok, string d)
        {
            if (!ok) _childBad++;
            _out.Add($"{(ok ? "ok  " : "FAIL")} {n}: {d}");
        }

        static T2 Get<T2>(object o, string n) => (T2)o.GetType().GetField(n, F)!.GetValue(o)!;
        void Set(string n, object v) => typeof(VerticalSliceRoot).GetField(n, F)!.SetValue(V, v);
        void Call(string n, params object[] a) => typeof(VerticalSliceRoot).GetMethod(n, F)!.Invoke(V, a);
        string St => C.CurrentState + (C.IsUpperBodyAttackActive ? "+" + C.UpperBodyAttackClip : "");
        Node3D P => V.PlayerAvatar;

        /// <summary>A real FlatBuffers snapshot through the scene's own handler: our player alive/dead and one slime.</summary>
        void Snap(bool alive, float mobDist, bool hit, float mobHp = 100, params (HitKind? Kind, float Amount)[] mobHits)
        {
            var b = new FlatBufferBuilder(512);
            uint me = V.Connection.LocalWireId;
            Vector2 c = VerticalSliceRoot.ServerArenaCenter;
            Vector3 p = P.Position;
            var l = new List<Offset<EntityDelta>>();
            void E(uint id, EntityType ty, float x, float z, float hp, bool al, string mob)
            {
                var ms = b.CreateString(mob);
                EntityDelta.StartEntityDelta(b);
                EntityDelta.AddId(b, id);
                EntityDelta.AddEntityType(b, ty);
                EntityDelta.AddPos(b, Vec2.CreateVec2(b, x + c.X, z + c.Y));
                EntityDelta.AddVel(b, Vec2.CreateVec2(b, 0, 0));
                EntityDelta.AddHealth(b, hp);
                EntityDelta.AddMaxHealth(b, 100);
                EntityDelta.AddStateFlags(b, (ushort)(al ? 1 : 0));
                EntityDelta.AddMobType(b, ms);
                l.Add(EntityDelta.EndEntityDelta(b));
            }
            E(me, EntityType.Player, p.X, p.Z, alive ? 100 : 0, alive, "");
            E(Mob, EntityType.Mob, p.X + mobDist, p.Z, mobHp, true, "slime");
            var ev = hit ? new[] { GameEvent.CreateGameEvent(b, GameEventKind.Hit, Mob, me, 5f) } : Array.Empty<Offset<GameEvent>>();
            if (mobHits.Length > 0)
                ev = mobHits.Select(h => h.Kind is { } k
                    ? GameEvent.CreateGameEvent(b, GameEventKind.Hit, me, Mob, h.Amount, k)
                    : GameEvent.CreateGameEvent(b, GameEventKind.Hit, me, Mob, h.Amount)).ToArray();
            var e = WorldSnapshot.CreateEntitiesVector(b, l.ToArray());
            var v = WorldSnapshot.CreateEventsVector(b, ev);
            b.Finish(WorldSnapshot.CreateWorldSnapshot(b, ++_tick, _tick * 50, e, default, v).Value);
            WorldSnapshot snap = WorldSnapshot.GetRootAsWorldSnapshot(new ByteBuffer(b.SizedByteArray()));
            Call("OnRawSnapshotReceived", snap);
            _tap?.Invoke(snap);
        }

        /// <summary>Real snapshots through HeroLiveDriver's own queue and contact tracking: what its counters read after one frame.</summary>
        async Task HitKindCase()
        {
            const float sword = 12f;
            (HitKind?, float) melee = (HitKind.Melee, sword), bolt = (HitKind.DeflectedBolt, sword);
            var cases = new List<(string Name, float Largest, (HitKind?, float)[][] Packets, int Contacts, int Bolts)>
            {
                ("melee then bolt, one snapshot", 0, new[] { new[] { melee, bolt } }, 1, 1),
                ("bolt then melee, one snapshot", 0, new[] { new[] { bolt, melee } }, 1, 1),
                ("melee and bolt, two packets", 0, new[] { new[] { melee }, new[] { bolt } }, 1, 1),
                ("old payload, melee-sized drop", 0, new[] { new[] { ((HitKind?)null, sword) } }, 1, 0),
                ("old payload, small drop", sword, new[] { new[] { ((HitKind?)null, 3f) } }, 0, 1),
            };
            foreach (HitKind kind in new[] { HitKind.Projectile, HitKind.Skill })
                foreach (float amount in new[] { 3f, sword, 20f })
                    cases.Add(($"{kind} of {amount}", sword, new[] { new[] { ((HitKind?)kind, amount) } }, 0, 0));

            Type type = typeof(HeroLiveDriver);
            foreach (var c in cases)
            {
                Snap(true, 1.5f, false);
                await Next(10);
                var driver = new HeroLiveDriver { ProcessMode = ProcessModeEnum.Disabled };
                V.AddChild(driver);
                void Put(string n, object value) => type.GetField(n, F)!.SetValue(driver, value);
                EntityView view = V.Entities.Views[Mob.ToString()];
                Vector3 to = view.Root.GlobalPosition - P.GlobalPosition;
                P.GlobalRotation = new Vector3(0, Mathf.Atan2(to.X, to.Z), 0);
                FieldInfo phase = type.GetField("_phase", F)!;
                phase.SetValue(driver, Enum.Parse(phase.FieldType, "Fight"));
                Put("_wired", V.Connection);
                Put("_presses", 9);
                Put("_swingAt", -0.25);
                Put("_swingTarget", Mob.ToString());
                Put("_meleeDrop", c.Largest);
                Get<Dictionary<string, float>>(driver, "_mobHp")[Mob.ToString()] = 100f;
                _tap = s => type.GetMethod("OnSnapshot", F)!.Invoke(driver, new object[] { s });
                float hp = 100;
                foreach ((HitKind?, float)[] packet in c.Packets)
                {
                    hp -= packet.Sum(h => h.Item2);
                    Snap(true, 1.5f, false, hp, packet);
                }
                _tap = null;
                type.GetMethod("TrackContacts", F)!.Invoke(driver, new object[] { V.Entities, P });
                int contacts = Get<int>(driver, "_contacts"), bolts = Get<int>(driver, "_deflected");
                float largest = Get<float>(driver, "_meleeDrop");
                T($"hit kind | {c.Name}", contacts == c.Contacts && bolts == c.Bolts && largest == sword,
                    $"contacts={contacts}/{c.Contacts} bolts={bolts}/{c.Bolts} largestMelee={largest}");
                driver.QueueFree();
            }
        }

        static Skeleton3D MasterSkeleton(Node3D root) =>
            root.FindChildren("*", "Skeleton3D", true, false).Cast<Skeleton3D>().First(x => x.Name != KevinProfileRetargetModifier.SourceSkeletonName);

        /// <summary>Largest travel (mm) of any bone relative to the character, read through BoneAttachment3D after every modifier ran.</summary>
        async Task<float> Motion(Node3D root, Skeleton3D sk, int frames, Action? eachFrame = null)
        {
            var probes = new List<BoneAttachment3D>();
            for (int i = 0; i < sk.GetBoneCount(); i++)
            {
                var b = new BoneAttachment3D { BoneName = sk.GetBoneName(i) };
                sk.AddChild(b);
                probes.Add(b);
            }
            await Next(2);
            Vector3[] At() => probes.Select(b => root.GlobalTransform.AffineInverse() * b.GlobalPosition).ToArray();
            var first = At();
            float max = 0;
            for (int f = 0; f < frames; f++)
            {
                eachFrame?.Invoke();
                await Next(1);
                var now = At();
                for (int i = 0; i < now.Length; i++)
                    max = Mathf.Max(max, now[i].DistanceTo(first[i]) * 1000);
            }
            foreach (var b in probes)
                b.Free();
            return max;
        }

        /// <summary>Mesh signature: every visible mesh path with its exact surface vertex count, the bone count and the clip list.</summary>
        string Signature()
        {
            Skeleton3D sk = MasterSkeleton(P);
            var meshes = HeroAssembly.Meshes(P).Where(m => m.IsVisibleInTree() && !m.Name.ToString().Contains("hadow"))
                .Select(m => $"{P.GetPathTo(m)}:{HeroAssembly.Verts(m)}").OrderBy(x => x, StringComparer.Ordinal);
            var player = Get<AnimationPlayer?>(C, "_player");
            return $"SIG {string.Join(" ", meshes)} bones={sk.GetBoneCount()} clips={string.Join(",", player?.GetAnimationList() ?? Array.Empty<string>())}";
        }

        async Task HeroCase()
        {
            string want = OS.GetEnvironment(WantEnv);
            T("reason is exactly the fault", V.HeroReason == want, $"'{V.HeroReason}' (wanted '{want}')");
            if (OS.GetEnvironment(CaseEnv).Contains("manifest") && want != "ok")
            {
                string cached = FileAccess.FileExists(HumanoidAnimPack.LibraryPath) ? FileAccess.GetSha256(HumanoidAnimPack.LibraryPath) : "";
                T("warm cache: the approved library bytes are on disk, refused only by the manifest", cached == HumanoidAnimPack.LibrarySha && HumanoidAnimPack.LoadedSha == "", $"cache sha '{cached}', loaded '{HumanoidAnimPack.LoadedSha}'");
            }
            bool elf = want == "ok";
            Skeleton3D sk = MasterSkeleton(P);
            string sig = Signature();
            _out.Add(sig);
            if (elf)
                CheckPositiveParts(sk);
            else
            {
                var asm = P.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName);
                var worn = Get<Dictionary<string, string>>(V.EquipmentWardrobeModal, "_equippedSlots");
                T("no elf part left", asm == null && P.FindChild(KevinProfileRetargetModifier.SourceSkeletonName, true, false) == null &&
                    P.FindChild("ModularSlot_*", true, false) == null && worn.Count == 0, $"{sk.GetBoneCount()}-bone skeleton, {worn.Count} recorded as worn");
                var meshes = HeroAssembly.Meshes(P).Where(m => m.IsVisibleInTree() && !m.Name.ToString().Contains("hadow")).ToList();
                T("complete old hero: 38 bones, body, face and sword with real vertices",
                    sk.GetBoneCount() == 38 && meshes.Any(m => m.Name == "CharacterMesh" && HeroAssembly.Verts(m) > 0) &&
                    meshes.Any(m => m.Name == "FaceMesh" && HeroAssembly.Verts(m) > 0) &&
                    meshes.Any(m => P.GetPathTo(m).ToString().Contains("equipped_weapon") && HeroAssembly.Verts(m) > 0), sig);
            }
            var sw = P.FindChildren("*", "BoneAttachment3D", true, false).Cast<BoneAttachment3D>()
                .Where(b => b.FindChild("equipped_weapon*", true, false) != null).ToList();
            T("one sword in the hand", sw.Count == 1 && HeroAssembly.Meshes(sw[0]).Any(m => m.IsVisibleInTree()), string.Join(",", sw.Select(b => b.BoneName)));
            await Moves(sk, "");
            if (elf && OS.GetEnvironment(WardrobeEnv) == "1")
            {
                await Wardrobe();
                await Moves(sk, "after the wardrobe | ");
            }
            Snap(false, 1.5f, false);
            await Next(1);
            string d = St;
            float dm = await Motion(P, sk, 30);
            T("death", d == "death" && dm > 100, $"{d}, bones moved {dm:F0} mm");
        }

        void CheckPositiveParts(Skeleton3D sk)
        {
            AssetRegistry.Instance!.Resolve(HeroAssembly.Body, out ResolveTier tier);
            T("body: char_elf_f_base resolves at tier Bespoke with a 30-bone skeleton", tier == ResolveTier.Bespoke && sk.GetBoneCount() == 30, $"{tier}, {sk.GetBoneCount()} bones");
            T("tree check (outfit bound, regions hidden, hair on Head, one sword, 2 slots)", HeroAssembly.Check(P) == "", $"'{HeroAssembly.Check(P)}' {Look(P)}");
            var asm = ModularAvatarAssembler.For(P)!;
            Node3D? outfit = asm.GetSlotRoot("armor");
            var om = outfit != null ? HeroAssembly.Meshes(outfit) : new List<MeshInstance3D>();
            T("outfit: Scout = 3 skinned meshes on the master skeleton", outfit?.GetParent() == sk && om.Count == 3 && om.All(m => m.Skin != null && m.GetNodeOrNull(m.Skeleton) is Skeleton3D),
                $"{om.Count} meshes, {HeroAssembly.Verts(outfit ?? new Node3D())} vertices");
            T("hair: on bone Head with at least 1 mesh", asm.GetSlotRoot("hair") is BoneAttachment3D h && h.BoneName == "Head" && HeroAssembly.Meshes(h).Count >= 1, Look(P));
            var ws = sk.GetChildren().OfType<BoneAttachment3D>().Where(x => x.BoneName == HeroAssembly.WeaponBone).ToList();
            if (ws.Count == 1 && ws[0].GetChildCount() == 1 && ws[0].GetChild(0) is Node3D w && w.FindChild("grip_main", true, false) is Node3D g)
            {
                Transform3D d = ws[0].GlobalTransform.AffineInverse() * g.GlobalTransform;
                float mm = d.Origin.Length() * 1000, deg = Mathf.RadToDeg(d.Basis.Orthonormalized().GetRotationQuaternion().GetAngle());
                T("sword: grip on prop_weapon_r within 1 mm and 1 deg, scale 1.0", mm <= 1f && deg <= 1f && w.Scale.IsEqualApprox(Vector3.One) && HeroAssembly.Verts(w) > 0,
                    $"{mm:F4} mm, {deg:F4} deg, scale {w.Scale.X:F4}, {HeroAssembly.Verts(w)} vertices");
            }
            else
                T("sword: exactly one weapon with grip_main on prop_weapon_r", false, $"{ws.Count} sockets");
            var player = Get<AnimationPlayer?>(C, "_player");
            T("animation: loader reason ok, 9 clips, approved SHA", HumanoidAnimPack.Reason == "ok" && HumanoidAnimPack.LoadedSha == HumanoidAnimPack.LibrarySha &&
                player?.GetAnimationList().Length == 9, $"reason={HumanoidAnimPack.Reason} sha={HumanoidAnimPack.LoadedSha} clips={player?.GetAnimationList().Length}");
            T("exactly 2 ModularSlot_ nodes", sk.GetChildren().Count(c => c.Name.ToString().StartsWith("ModularSlot_")) == 2, Look(P));
        }

        async Task Settle()
        {
            Set("_touchMoveIntent", Vector2.Zero);
            P.Position = Vector3.Zero;
            for (int i = 0; i < 14; i++)
            {
                Snap(true, 1.5f, false);
                await Next(10);
            }
        }

        async Task Moves(Skeleton3D sk, string tag)
        {
            await Settle();
            string s0 = St;
            float m0 = await Motion(P, sk, 60);
            T(tag + "idle", (s0 == "idle" || s0 == "combat_idle") && m0 > 1, $"{s0}, bones moved {m0:F0} mm");
            Vector3 a = P.Position;
            Set("_touchMoveIntent", new Vector2(1, 0));
            await Next(10);
            string s1 = St;
            float m1 = await Motion(P, sk, 40);
            Set("_touchMoveIntent", Vector2.Zero);
            float dist = P.Position.DistanceTo(a);
            T(tag + "run", s1 == "run" && m1 > 100 && dist > 1, $"{s1}, bones moved {m1:F0} mm, travelled {dist:F1} m");
            await Settle();
            Call("TriggerAttack");
            await Next(1);
            string s2 = St;
            float m2 = await Motion(P, sk, 40);
            T(tag + "attack", s2 == "attack" && m2 > 100, $"{s2}, bones moved {m2:F0} mm");
        }

        static string Look(Node3D a)
        {
            var asm = a.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName);
            string S(string s) => asm?.GetSlotRoot(s) is { } r ? $"{s}={string.Join("+", HeroAssembly.Meshes(r).Select(m => m.Name))}/{HeroAssembly.Verts(r)}v" : $"{s}=none";
            var ws = a.FindChildren("*", "BoneAttachment3D", true, false).Cast<BoneAttachment3D>()
                .Where(x => x.BoneName == HeroAssembly.WeaponBone || x.Name == WeaponSocket.SocketNodeName)
                .SelectMany(x => x.GetChildren()).OfType<Node3D>().ToList();
            return $"{S("armor")} {S("hair")} weapon={string.Join("+", ws.Select(w => w.Name + ":" + HeroAssembly.Verts(w) + "v"))} " +
                $"slots={asm?.MasterSkeleton.GetChildren().Count(c => c.Name.ToString().StartsWith("ModularSlot_"))}";
        }

        /// <summary>A real left click in the middle of the control, through the viewport. Fails when another control takes it.</summary>
        async Task<bool> Click(Button b)
        {
            for (Node? n = b.GetParent(); n != null; n = n.GetParent())
            {
                if (n is ScrollContainer sc)
                    sc.EnsureControlVisible(b);
            }
            await Next(3);
            bool hit = false;
            void On() => hit = true;
            b.Pressed += On;
            Viewport vp = b.GetViewport();
            Vector2 at = b.GetGlobalTransformWithCanvas() * (b.Size / 2);
            vp.PushInput(new InputEventMouseMotion { Position = at, GlobalPosition = at }, true);
            foreach (bool down in new[] { true, false })
            {
                vp.PushInput(new InputEventMouseButton { Position = at, GlobalPosition = at, ButtonIndex = MouseButton.Left, ButtonMask = down ? MouseButtonMask.Left : 0, Pressed = down }, true);
                await Next(1);
            }
            if (IsInstanceValid(b))
                b.Pressed -= On;
            if (!hit)
                T("click " + b.Name, false, $"at {at}, over {vp.GuiGetHoveredControl()?.GetPath()}");
            await Next(3);
            return hit;
        }

        async Task Pick(WardrobeModal m, Button tab, string card)
        {
            await Click(tab);
            Button? b = m.ItemGrid.GetChildren().OfType<Button>().FirstOrDefault(x => x.Text.Contains(card));
            if (b == null)
            {
                T($"card '{card}' exists", false, string.Join(" | ", m.ItemGrid.GetChildren().OfType<Button>().Select(x => x.Text)));
                return;
            }
            await Click(b);
        }

        async Task Wardrobe()
        {
            WardrobeModal m = V.EquipmentWardrobeModal;
            string start = Look(P), startSig = Signature();
            // Desktop-only overlays cover the wardrobe button; the phone build has neither.
            GetWindow().Size = new Vector2I(1280, 720);
            V.FindChild("MapBuilderDock", true, false)?.Free();
            V.GetNodeOrNull<CanvasItem>("MaroBellPocDiagnosticsHud")?.Hide();
            foreach (Node n in V.GetChildren())
            {
                if (n is CanvasLayer cl && cl.Name.ToString().Contains("Diagnostics"))
                    cl.Hide();
            }
            await Next(5);
            await Click(V.NavigationTopBar.WardrobeButton);
            Node3D q = m.PreviewAvatar;
            T("wardrobe opened by its button", m.Visible, $"visible={m.Visible}");
            T("first preview = hero", Look(q) == start, $"{Look(q)} vs {start}");
            var qs = MasterSkeleton(q);
            float pm = await Motion(q, qs, 90);
            T("preview plays its idle", pm > 1, $"bones moved {pm:F0} mm");
            async Task Idle(string when)
            {
                await Posed(P, "hero", when);
                await Posed(q, "preview", when);
            }
            await Idle("first open");
            // Hair cards stay out: Glaze Singer Bob is the only one with a model, the others would show an empty card.
            foreach (var (tab, card) in new[] { (m.TabArmor, "Silvercrest Vanguard"), (m.TabArmor, "Lunar Glaze Singer Robe"), (m.TabArmor, "Hearthbloom Explorer") })
            {
                string a = Look(P), b = Look(q);
                await Pick(m, tab, card);
                await Click(m.TryOnBtn);
                string ta = Look(P), tb = Look(q);
                await Click(m.EquipBtn);
                string ea = Look(P), eb = Look(q);
                T($"{card}: try on changes only the preview, equip changes both", ta == a && tb != b && ea == tb && eb == tb, $"hero {ea} | preview {eb}");
                int HairVerts(Node3D a) => a.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName)?.GetSlotRoot("hair") is { } h ? HeroAssembly.Verts(h) : 0;
                T($"{card}: hero and preview both show a hair model", HairVerts(P) > 0 && HairVerts(q) > 0, $"hero {HairVerts(P)}v, preview {HairVerts(q)}v");
                await Idle("after " + card);
            }
            T("back to the start look", Look(P) == start && Look(q) == start, Look(P));
            T("back to the start meshes and exact vertex counts", Signature() == startSig, Signature());
            await Pick(m, m.TabArmor, "Silvercrest Vanguard");
            await Click(m.TryOnBtn);
            await Pick(m, m.TabWeapons, "Bronze Sword");
            await Click(m.TryOnBtn);
            string tried = Look(q);
            await Click(m.CloseButton);
            bool closed = !m.Visible;
            await Click(V.NavigationTopBar.WardrobeButton);
            T("tried on, not equipped, closed, reopened: shows what is worn", closed && tried != start && Look(q) == start && Look(P) == start, $"tried {tried}, now {Look(q)}");
            await Pick(m, m.TabWeapons, "Bronze Sword");
            await Click(m.EquipBtn);
            string ws = Look(P);
            await Click(m.CloseButton);
            await Click(V.NavigationTopBar.WardrobeButton);
            T("another weapon: hero and preview agree after reopen", ws != start && Look(P) == ws && Look(q) == ws, ws);
            await Click(m.CloseButton);
        }

        const float MinHandPoseMm = 50, MaxSwordGapMm = 150;

        /// <summary>
        /// The arms the player sees are posed and the sword is in that hand: every skeleton that skins a visible mesh (the master,
        /// and an outfit's own skeleton when it keeps one) has its RightHand read through a BoneAttachment3D, after every modifier,
        /// and compared with its bind position; the sword grip is measured against each of those hands.
        /// </summary>
        async Task Posed(Node3D root, string who, string when)
        {
            var meshes = HeroAssembly.Meshes(root).Where(m => m.IsVisibleInTree() && m.Skin != null).ToList();
            var sks = root.FindChildren("*", "Skeleton3D", true, false).Cast<Skeleton3D>()
                .Where(k => k.Name != KevinProfileRetargetModifier.SourceSkeletonName && k.FindBone("RightHand") >= 0 && meshes.Any(m => m.GetNodeOrNull(m.Skeleton) == k)).ToList();
            var grip = root.FindChild("grip_main", true, false) as Node3D;
            var hands = sks.Select(k => { var b = new BoneAttachment3D { BoneName = "RightHand" }; k.AddChild(b); return b; }).ToList();
            await Next(2);
            var pose = new float[sks.Count];
            var gap = new float[sks.Count];
            for (int f = 0; f < 20; f++)
            {
                for (int i = 0; i < sks.Count; i++)
                {
                    Vector3 rest = sks[i].GlobalTransform * sks[i].GetBoneGlobalRest(sks[i].FindBone("RightHand")).Origin;
                    pose[i] = Mathf.Max(pose[i], hands[i].GlobalPosition.DistanceTo(rest) * 1000);
                    gap[i] = Mathf.Max(gap[i], grip == null ? float.PositiveInfinity : grip.GlobalPosition.DistanceTo(hands[i].GlobalPosition) * 1000);
                }
                await Next(1);
            }
            foreach (var h in hands)
                h.Free();
            bool ok = sks.Count > 0 && pose.All(x => x >= MinHandPoseMm) && gap.All(x => x <= MaxSwordGapMm);
            T($"{who} arms posed, sword in hand ({when})", ok,
                string.Join(", ", sks.Select((k, i) => $"{root.GetPathTo(k)}: hand {pose[i]:F0} mm from bind (min {MinHandPoseMm}), grip {gap[i]:F0} mm from hand (max {MaxSwordGapMm})")) + (sks.Count == 0 ? "no skinned skeleton with RightHand" : ""));
        }

        /// <summary>
        /// Run, attack (upper-body layer), stop while that layer is active, then the next attack: the full-body swing must own the
        /// whole body (no upper layer on any frame) and the right hand must follow that clip's path from a clean standing swing.
        /// </summary>
        async Task SwitchSwings(Func<bool, Task> settleAt)
        {
            Skeleton3D sk = MasterSkeleton(P);
            var hand = new BoneAttachment3D { BoneName = "RightHand" };
            sk.AddChild(hand);
            async Task<(string Clip, List<Vector3> Path, int Layered)> Swing()
            {
                Call("TriggerAttack");
                await Next(1);
                string clip = C.CurrentClip;
                var path = new List<Vector3>();
                int layered = 0;
                for (int i = 0; i < 36; i++)
                {
                    if (C.IsUpperBodyAttackActive || C.CurrentState != "attack" || C.CurrentClip != clip) layered++;
                    path.Add(sk.GlobalTransform.AffineInverse() * hand.GlobalPosition);
                    await Next(1);
                }
                return (clip, path, layered);
            }
            var reference = new Dictionary<string, List<Vector3>>();
            await settleAt(false);
            for (int i = 0; i < 3; i++)
            {
                var r = await Swing();
                reference[r.Clip] = r.Path;
                await Next(50);
            }
            var covered = new HashSet<string>();
            for (int k = 0; k < 3; k++)
            {
                await settleAt(true);
                Call("TriggerAttack");
                await Next(6);
                string upper = C.UpperBodyAttackClip;
                bool layerWhileRunning = C.IsUpperBodyAttackActive && C.CurrentState == "run";
                Set("_touchMoveIntent", Vector2.Zero);
                for (int i = 0; i < 30 && (C.CurrentState is "run" or "walk"); i++)
                {
                    Snap(true, 1.5f, false);
                    await Next(1);
                }
                bool stillLayered = C.IsUpperBodyAttackActive && C.CurrentState is not ("run" or "walk");
                var (clip, path, layered) = await Swing();
                covered.Add(clip);
                const int AfterBlend = 12;
                float off = reference.TryGetValue(clip, out var want) ? path.Zip(want, (a, b) => a.DistanceTo(b) * 1000).Skip(AfterBlend).Max() : float.PositiveInfinity;
                T($"switch swing | run {upper} > stop > {clip}", layerWhileRunning && stillLayered && clip != upper && clip.StartsWith("Attack_1H_", StringComparison.Ordinal) && layered == 0 && off <= 60,
                    $"upper layer while running={layerWhileRunning}, still active at stop={stillLayered}, frames with a second layer or another clip={layered}/36, hand off the clean {clip} path by {off:F0} mm after frame {AfterBlend} (max 60)");
                Set("_touchMoveIntent", Vector2.Zero);
                await Next(60);
            }
            T("switch swing | every variant taken over a live upper layer", covered.SetEquals(KevinProfileRetargetModifier.LibraryAttackClips), string.Join(",", covered));
            hand.Free();
            await settleAt(false);
            await Next(60);
        }

        // ---------------------------------------------------------------- anim: the 9 clips, speeds, attack while running, 6 death cases

        async Task AnimCase()
        {
            var host = new Node3D { Name = "HeroM1aAnimHost", Position = new Vector3(0, -500, 0) };
            AddChild(host);
            Node3D? hero = HeroAssembly.TryBuild(out string why);
            T("standalone hero builds", hero != null, why);
            if (hero == null)
                return;
            host.AddChild(hero);
            var ac = new AnimationController(hero, AssetRegistry.Instance?.ResolveAnimOverrides(HeroAssembly.Body), AssetRegistry.Instance?.ResolveAnimVariants(HeroAssembly.Body));
            var pl = (AnimationPlayer)hero.FindChild(KevinProfileRetargetModifier.SourcePlayerName, true, false);
            Skeleton3D sk = MasterSkeleton(hero);
            T("library-driven: combat mapped, 3 attack variants", ac.IsKevinDriven && ac.IsCombatMapped, $"kevin={ac.IsKevinDriven} combat={ac.IsCombatMapped}");
            T("attack speeds from playback data", ac.SpeedOf("Attack_1H_1") == 1.15f && ac.SpeedOf("Attack_1H_2") == 1.67f && ac.SpeedOf("Attack_1H_3") == 1.40f && ac.ChainAtSec == 0.75,
                $"{ac.SpeedOf("Attack_1H_1")} {ac.SpeedOf("Attack_1H_2")} {ac.SpeedOf("Attack_1H_3")} chain {ac.ChainAtSec}");

            async Task Clip(string clip, string label, Action each, int frames, float minMm)
            {
                var seen = new HashSet<string>();
                each();
                float mm = await Motion(hero, sk, frames, () =>
                {
                    each();
                    string cur = pl.IsPlaying() ? pl.CurrentAnimation.ToString() : "";
                    if (cur != "") seen.Add(cur);
                });
                T($"clip {clip} played ({label})", seen.Contains(clip) && mm > minMm, $"seen [{string.Join(",", seen)}], bones moved {mm:F0} mm");
            }
            ac.InCombat = false;
            await Clip("Idle", "standing", () => ac.Update(true, Vector3.Zero), 60, 1);
            await Clip("Walk", "1.5 m/s", () => ac.Update(true, new Vector3(0, 0, 1.5f)), 50, 50);
            await Clip("Run", "6 m/s", () => ac.Update(true, new Vector3(0, 0, 6f)), 40, 100);
            ac.InCombat = true;
            await Clip("CombatIdle", "in combat", () => ac.Update(true, Vector3.Zero), 60, 1);
            var variants = new List<string>();
            for (int k = 0; k < 3; k++)
            {
                ac.Attack();
                ac.Update(true, Vector3.Zero);
                string clip = pl.CurrentAnimation;
                variants.Add(clip);
                float want = ac.SpeedOf(clip);
                T($"{clip} plays at speed {want}", Mathf.IsEqualApprox((float)pl.GetPlayingSpeed(), want), $"playing speed {pl.GetPlayingSpeed():F3}");
                await Clip(clip, "standing attack", () => ac.Update(true, Vector3.Zero), 40, 100);
                await Next(30);
            }
            T("all 3 attack variants in order", variants.SequenceEqual(new[] { "Attack_1H_1", "Attack_1H_2", "Attack_1H_3" }), string.Join(",", variants));
            ac.Hit();
            await Clip("Hit", "standing hit", () => ac.Update(true, Vector3.Zero), 40, 20);
            await Next(60);
            await Clip("Death", "dead", () => ac.Update(false, Vector3.Zero), 60, 100);
            ac.InCombat = false;
            await Next(5);

            // Attack while running: right-hand path against run alone, same start, same frames.
            var hand = new BoneAttachment3D { BoneName = "RightHand" };
            sk.AddChild(hand);
            async Task<List<Vector3>> RunPath(bool attack)
            {
                for (int i = 0; i < 90; i++) { ac.Update(true, Vector3.Zero); await Next(1); }
                var path = new List<Vector3>();
                for (int i = 0; i < 70; i++)
                {
                    if (attack && i == 20) ac.Attack();
                    ac.Update(true, new Vector3(0, 0, 6f));
                    await Next(1);
                    if (i >= 20) path.Add(hero.GlobalTransform.AffineInverse() * hand.GlobalPosition);
                }
                return path;
            }
            ac.Update(true, Vector3.Zero);
            var alone = await RunPath(false);
            var withAttack = await RunPath(true);
            float diff = alone.Zip(withAttack, (a, b) => a.DistanceTo(b) * 1000).Max();
            T("attack while running: right-hand path differs from run alone by >= 100 mm", diff >= 100, $"{diff:F0} mm");
            hand.Free();
            host.QueueFree();
            await Next(2);
            await LifeCases();
        }

        static readonly string[] LifeCaseNames = { "lethal hit", "queued attack", "6 s stance only", "lethal hit during a running attack with another queued", "attack pressed while dead", "block held" };

        async Task LifeCases()
        {
            foreach (string k in LifeCaseNames)
            {
                var av = new Node3D { Name = "LifeAvatar", Position = new Vector3(0, -500, 0) };
                AddChild(av);
                var m = (Node3D)AssetRegistry.Instance!.Resolve(HeroAssembly.Body, out _).Instantiate();
                m.Name = "AvatarModel";
                av.AddChild(m);
                var c = new AnimationController(av, AssetRegistry.Instance.ResolveAnimOverrides(HeroAssembly.Body), AssetRegistry.Instance.ResolveAnimVariants(HeroAssembly.Body));
                var pl = (AnimationPlayer)av.FindChild(KevinProfileRetargetModifier.SourcePlayerName, true, false);
                double stance = 6;
                bool dead = false;
                var log = new List<string>();
                string last = "";
                double t = 0;
                c.EnableManualTick();
                // The caller owns the stance timer and clears it on both life edges, as VerticalSliceRoot.StepPlayerLife does.
                void Frame(Vector3 v)
                {
                    const double d = 1 / 60.0;
                    stance -= d;
                    if (dead) stance = 0;
                    c.InCombat = stance > 0;
                    c.Update(!dead, v);
                    c.Tick(d);
                    t += d;
                    if (c.CurrentState != last) { log.Add($"{t:F2}:{c.CurrentState}"); last = c.CurrentState; }
                }
                for (int i = 0; i < 30; i++) Frame(Vector3.Zero);
                bool overlay = true;
                var runV = new Vector3(0, 0, 6f);
                if (k.Contains("running attack"))
                {
                    for (int i = 0; i < 20; i++) Frame(runV);
                    c.Attack();
                    for (int i = 0; i < 12; i++) Frame(runV);
                    overlay = c.IsUpperBodyAttackActive && c.CurrentState == "run" && c.UpperBodyAttackTime > 0 && runV.Length() > 0;
                    c.Attack();
                }
                if (k.Contains("lethal hit")) c.Hit();
                if (k == "queued attack") c.Attack();
                if (k == "block held") c.Block();
                dead = true;
                Frame(Vector3.Zero);
                string first = c.CurrentState;
                overlay &= !c.IsUpperBodyAttackActive;
                double clipPos = 0;
                int deadFrames = k is "6 s stance only" or "block held" ? 2 * 60 : 5 * 60;
                for (int i = 0; i < deadFrames; i++)
                {
                    if (k == "attack pressed while dead" && i == 100) { c.Attack(); c.Hit(); }
                    clipPos = Math.Max(clipPos, pl.IsPlaying() ? pl.CurrentAnimationPosition : 0);
                    Frame(Vector3.Zero);
                }
                await Next(1);
                double deathEnd = pl.AssignedAnimation == "Death" ? clipPos : -1;
                dead = false;
                Frame(Vector3.Zero);
                string revive = c.CurrentState;
                for (int i = 0; i < 60; i++) Frame(Vector3.Zero);
                bool idleClip = pl.IsPlaying() && pl.CurrentAnimation == "Idle";
                for (int i = 0; i < 40; i++) Frame(new Vector3(0, 0, 1.5f));
                string walk = pl.CurrentAnimation;
                for (int i = 0; i < 40; i++) Frame(new Vector3(0, 0, 6f));
                string run = pl.CurrentAnimation;
                c.Attack();
                Frame(Vector3.Zero);
                string atk = c.CurrentState;
                bool ok = overlay && first == "death" && deathEnd >= 1.45 && revive == "idle" && idleClip && walk == "Walk" && run == "Run" && atk == "attack";
                T($"death case | {k}", ok, $"first dead frame={first}, Death played to {deathEnd:F2}/1.50 s, first live frame={revive}, idle clip={idleClip}, walk={walk}, run={run}, attack again={atk} [{string.Join(" ", log)}]");
                av.QueueFree();
                await Next(1);
            }
        }

        // ---------------------------------------------------------------- combat: presses, reaction order, respawn (logger off and on)

        async Task CombatCase()
        {
            string Sel() => Get<string>(V, "_selectedServerTargetId");
            Vector3 home = P.Position;
            async Task SettleAt(bool run)
            {
                Set("_touchMoveIntent", Vector2.Zero);
                P.Position = home;
                for (int i = 0; i < 15; i++) { Snap(true, 1.5f, false); await Next(10); }
                Set("_touchMoveIntent", run ? new Vector2(1, 0) : Vector2.Zero);
                await Next(20);
            }

            // 10 presses, 0.8 s apart: each swing shows within one frame; every variant appears.
            await SettleAt(false);
            var swings = new List<string>();
            int late = 0;
            for (int i = 0; i < 10; i++)
            {
                Snap(true, 1.5f, false);
                string before = C.CurrentClip;
                double posBefore = Get<AnimationPlayer>(C, "_player").CurrentAnimationPosition;
                Call("TriggerAttack");
                await Next(1);
                var pl = Get<AnimationPlayer>(C, "_player");
                string cur = pl.CurrentAnimation;
                bool started = C.CurrentState == "attack" && cur.StartsWith("Attack_1H_", StringComparison.Ordinal) && (cur != before || pl.CurrentAnimationPosition < posBefore) && !C.HasPendingAttack;
                if (!started) late++;
                swings.Add($"{pl.CurrentAnimation}@{pl.CurrentAnimationPosition:F2}{(started ? "" : "!")}");
                await Next(47);
            }
            T("10 presses at 0.8 s: 10 swings, each within 1 frame, all 3 variants", late == 0 && swings.Select(s => s[..11]).Distinct().Count() == 3, string.Join(" ", swings));

            // Standing still while the server copy catches up (server 1 m behind): the swing owns the whole body, never run legs in place.
            await SettleAt(false);
            Snap(true, 1.5f, false);
            P.Position += new Vector3(1, 0, 0);
            await Next(2);
            bool catchingUp = Get<bool>(V, "_wasMovingLastFrame");
            Call("TriggerAttack");
            await Next(1);
            T("standing swing during server catch-up is a full-body swing", catchingUp && C.CurrentState == "attack" && !C.IsUpperBodyAttackActive,
                $"catching up={catchingUp}, state={C.CurrentState}/{C.CurrentClip}, upper layer={C.IsUpperBodyAttackActive}");
            await Next(60);

            await SwitchSwings(SettleAt);

            await SettleAt(true);
            Snap(true, 1.5f, false);
            bool wasRunning = C.CurrentState == "run";
            Set("_touchMoveIntent", Vector2.Zero);
            Call("TriggerAttack");
            await Next(2);
            T("stick released and attack pressed on one frame: the legs stop, the swing plays", wasRunning && C.CurrentState is not ("run" or "walk") && (C.IsUpperBodyAttackActive || C.CurrentState == "attack"),
                $"was running={wasRunning}, state={C.CurrentState}/{C.CurrentClip}, upper layer={C.IsUpperBodyAttackActive}");
            await SettleAt(false);
            await Next(60);

            // Reaction order, through the real own-hit event and the real attack button path.
            foreach (bool run in new[] { false, true })
            {
                foreach (string order in new[] { "hit then attack", "attack then hit", "flinch playing, then attack", "hit only" })
                {
                    await SettleAt(run);
                    Snap(true, 1.5f, false);
                    string before = St;
                    float x0 = P.Position.X;
                    var seen = new List<string>();
                    if (order == "flinch playing, then attack")
                    {
                        if (run) { Set("_touchMoveIntent", Vector2.Zero); await Next(3); }
                        Snap(true, 1.5f, true);
                        await Next(8);
                        before = St;
                        if (run) { Set("_touchMoveIntent", new Vector2(1, 0)); await Next(2); before += " > " + St; }
                    }
                    if (order.StartsWith("hit")) Snap(true, 1.5f, true);
                    if (order != "hit only") Call("TriggerAttack");
                    string now = St;
                    if (order == "attack then hit") Snap(true, 1.5f, true);
                    await Next(1);
                    string first = St;
                    bool pend = C.HasPendingAttack;
                    for (int i = 0; i < 150; i++)
                    {
                        if (seen.Count == 0 || seen[^1] != St) seen.Add(St);
                        await Next(1);
                    }
                    bool isAtk(string s) => s.Contains("attack") || s.Contains("+Attack");
                    bool flinch = first == "hit" || seen.Contains("hit");
                    float moved = P.Position.X - x0;
                    bool ok = order == "hit only" ? flinch == !run : isAtk(now) && isAtk(first) && !pend && !flinch;
                    if (run) ok &= Mathf.Abs(moved) > 1f;
                    T($"reaction | {(run ? "running " : "standing")} | {order}", ok, $"before={before} at once={now} next frame={first} pendingAttack={pend} then {string.Join(" > ", seen)}; moved {moved:F1} m");
                }
            }
            Set("_touchMoveIntent", Vector2.Zero);

            // A monster keeps today's order: Hit() first; Death before everything.
            {
                var mob = new AnimationController(P, new Dictionary<string, string> { { "idle", "Idle" }, { "walk", "Walk" }, { "run", "Run" }, { "attack", "Attack_1H_1" }, { "death", "Death" }, { "combat_idle", "CombatIdle" }, { "hit", "Hit" } });
                mob.Update(true, Vector3.Zero);
                mob.Hit();
                mob.Attack();
                mob.Update(true, Vector3.Zero);
                T("monster | Hit() then Attack() -> hit", mob.CurrentState == "hit", mob.CurrentState);
                mob.HitReaction();
                mob.Attack();
                mob.Update(false, Vector3.Zero);
                T("death over queued attack and flinch", mob.CurrentState == "death", mob.CurrentState);
            }
            await Next(5);

            // Respawn: same input, logger absent and present. The logger is observational only and runs after gameplay.
            foreach (string sc in new[] { "auto on, target kept 10 m away", "auto off", "auto on, chat box focused", "stick held while dead", "attack pressed on the revival frame" })
            {
                var runs = new Dictionary<bool, List<string>>();
                foreach (bool logger in new[] { false, true })
                {
                    HeroStateLog? log = logger ? new HeroStateLog { Name = "HeroStateLog" } : null;
                    if (log != null) V.AddChild(log);
                    V.SetAutoCombat(false);
                    Set("_touchMoveIntent", Vector2.Zero);
                    P.Position = Vector3.Zero;
                    await Next(150);
                    Snap(true, 10f, false);
                    V.SetAutoCombat(sc.StartsWith("auto on"));
                    LineEdit? box = null;
                    if (sc.Contains("chat")) { box = new LineEdit(); V.AddChild(box); box.GrabFocus(); }
                    await Next(10);
                    Call("ExecuteMeleeSwing");
                    Snap(true, 10f, true);
                    Snap(false, 10f, false);
                    string tgt = Sel();
                    await Next(1);
                    string dead = St;
                    if (sc.StartsWith("stick")) Set("_touchMoveIntent", new Vector2(1, 0));
                    await Next(90);
                    string dead2 = St;
                    if (sc.StartsWith("stick")) Set("_touchMoveIntent", new Vector2(1, 0));
                    Vector3 p0 = P.Position;
                    Snap(true, 10f, false);
                    if (sc.Contains("revival frame")) Call("TriggerAttack");
                    await Next(1);
                    var l = new List<string> { St };
                    float step = P.Position.DistanceTo(p0);
                    bool queuesClear = !C.HasPendingAttack && !C.HasPendingHit;
                    for (int i = 0; i < 40; i++)
                    {
                        await Next(1);
                        if (l[^1] != St) l.Add(St);
                    }
                    bool keep = Sel() == tgt && tgt == Mob.ToString();
                    bool auto = V.IsAutoCombatEnabled;
                    bool ok = dead == "death" && dead2 == "death" && l[0] == "idle" && step < 0.001f && queuesClear && keep && auto == sc.StartsWith("auto on");
                    runs[logger] = l;
                    T($"respawn | {sc} | logger {(logger ? "on " : "off")}", ok,
                        $"dead={dead}/{dead2} first live={l[0]} moved {step * 1000:F1} mm queues clear={queuesClear} sequence={string.Join(" > ", l)} target kept={keep} auto={auto}{(log != null ? $" logged {log.Lines} lines" : "")}");
                    box?.QueueFree();
                    if (log != null) { V.RemoveChild(log); log.QueueFree(); }
                    Set("_touchMoveIntent", Vector2.Zero);
                }
                T($"respawn | {sc} | logger changes nothing", runs[false].SequenceEqual(runs[true]), $"{string.Join(" > ", runs[false])} | {string.Join(" > ", runs[true])}");
            }

            // Peaceful Mode (the default) hides monsters, never the server's word on our own death and revival.
            V.SetPeacefulMode(true);
            Set("_touchMoveIntent", Vector2.Zero);
            for (int i = 0; i < 10; i++) { Snap(true, 10f, false); await Next(10); }
            string pAlive = St;
            Snap(false, 10f, false);
            await Next(1);
            string pDead = St;
            await Next(90);
            string pDead2 = St;
            Snap(true, 10f, false);
            await Next(1);
            string pBack = St;
            T("peaceful | server death and respawn", V.IsPeacefulMode && pAlive is "idle" or "combat_idle" && pDead == "death" && pDead2 == "death" && pBack == "idle",
                $"peaceful={V.IsPeacefulMode} alive={pAlive} dead={pDead}/{pDead2} revived={pBack}");
            V.SetPeacefulMode(false);
        }
    }

    /// <summary>
    /// Read-only state logger for the hero: runs after all gameplay (ProcessPriority), sets no field and calls no trigger.
    /// Used by the respawn probe and by HeroLiveDriver; neither depends on it for timing.
    /// </summary>
    public partial class HeroStateLog : Node
    {
        string _last = "";
        double _t;
        Vector3 _prevPos;
        /// Live runs (ATLAS_LIVE_DRIVE=1) print every frame; the probe prints changes only.
        static readonly bool EveryFrame = OS.GetEnvironment("ATLAS_LIVE_DRIVE") == "1";
        public int Lines { get; private set; }

        public override void _Ready() => ProcessPriority = 99999;

        public override void _Process(double delta)
        {
            _t += delta;
            if (GetParent() is not VerticalSliceRoot v || v.PlayerAvatar == null)
                return;
            var c = typeof(VerticalSliceRoot).GetField("_playerAnimController", BindingFlags.Instance | BindingFlags.NonPublic)?.GetValue(v) as AnimationController;
            if (c == null)
                return;
            EntityManager em = v.Entities;
            string s = $"{c.CurrentState}/{c.CurrentClip} upper={c.UpperBodyAttackClip} pendingAttack={c.HasPendingAttack} pendingHit={c.HasPendingHit} " +
                $"alive={!(em.HasOwnPlayerState && !em.OwnPlayerAlive)} hp={em.OwnPlayerHealth:F0} inCombat={c.InCombat}";
            Vector3 pos = v.PlayerAvatar.Position;
            float speed = delta > 0 ? pos.DistanceTo(_prevPos) / (float)delta : 0f;
            _prevPos = pos;
            if (s == _last && !EveryFrame)
                return;
            _last = s;
            Lines++;
            GD.Print($"[HeroStateLog] t={_t:F2} {s} pos={pos} speed={speed:F2}m/s");
        }
    }
}
