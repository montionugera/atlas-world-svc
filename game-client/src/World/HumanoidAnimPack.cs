using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Godot;

namespace AtlasWorld.Client.World
{
    /// Loads the private 9-clip library from the manifest's studio-cache GLB. The bytes that are hashed are the bytes that are parsed.
    /// Null + a named reason on any mismatch; never a partial library, never an exception.
    public static class HumanoidAnimPack
    {
        public readonly record struct Clip(double LengthSec, int Tracks, bool Loop);

        /// The contract, written out in code. The JSON file and the GLB are both checked against it; neither can change it.
        public static readonly IReadOnlyDictionary<string, Clip> Table = new Dictionary<string, Clip> {
            ["Idle"] = new(10.0, 53, true), ["Walk"] = new(0.8, 56, true), ["Run"] = new(0.6, 56, true), ["CombatIdle"] = new(1.3333334, 57, true),
            ["Attack_1H_1"] = new(1.1, 57, false), ["Attack_1H_2"] = new(1.4, 57, false), ["Attack_1H_3"] = new(1.3, 57, false),
            ["Hit"] = new(1.0, 57, false), ["Death"] = new(1.5, 57, false)
        };

        /// The approved library bytes; the manifest's studio-cache rule stores them at studio-cache/<sha>.glb.
        public const string LibrarySha = "3c9a7f6ce030862b1810e0b6edd568ee566d437ee727b3092bbed41920c60f77";
        public const string ContractPath = "res://assets/data/animations/humanoid_f_v1.contract.json";
        public const string PlaybackPath = "res://assets/data/animations/humanoid_f_v1.playback.json";
        public static string LibraryPath => CachePath(LibrarySha);
        public static string CachePath(string sha) => "res://studio-cache/" + sha + ".glb";
        /// The library loads only when the asset manifest names exactly these bytes: kind, scene path and pull.sha256.
        public const string ManifestKey = "anim:humanoid_f_v1";
        /// Test and local-dev only (debug builds): a scratch manifest path read instead of the real one. Never a release path.
        public const string TestManifestEnv = "ATLAS_TEST_ANIM_MANIFEST";
        static string ManifestPath => OS.IsDebugBuild() && OS.GetEnvironment(TestManifestEnv) is { Length: > 0 } p ? p : Content.AssetRegistry.DefaultManifestPath;

        /// Test seams, set only by HeroM1aVerify in its own child process before anything loads the library.
        internal static string? LibraryPathForTest, ShaForTest, ContractPathForTest, PlaybackPathForTest;

        static AnimationLibrary? _shared;
        static bool _sharedTried;
        /// Reason of the one shared load: "ok" or why the library was refused. Empty until something asked for it.
        public static string Reason { get; private set; } = "";
        /// SHA-256 of the bytes behind the shared library; empty when refused.
        public static string LoadedSha { get; private set; } = "";

        /// The one 9-clip library every Kevin-driven player shares, or null (one error line) when it was refused.
        public static AnimationLibrary? Shared()
        {
            if (_sharedTried) return _shared;
            _sharedTried = true;
            string contractPath = ContractPathForTest ?? ContractPath;
            string? json = FileAccess.FileExists(contractPath) ? FileAccess.GetFileAsString(contractPath) : null;
            string sha = ShaForTest ?? LibrarySha;
            string manifestPath = ManifestPath;
            string manifest = CheckManifest(FileAccess.FileExists(manifestPath) ? FileAccess.GetFileAsString(manifestPath) : null);
            string reason = manifest != "" ? "manifest: " + manifest : "contract: missing";
            _shared = json == null || manifest != "" ? null : Load(LibraryPathForTest ?? LibraryPath, sha, json, out reason);
            Reason = reason;
            LoadedSha = _shared != null ? sha : "";
            if (_shared == null) GD.PushError($"[HumanoidAnimPack] unavailable: {reason}; using the old 3-clip library");
            return _shared;
        }

        /// Test only: writes the real manifest without its ManifestKey entry, if it has one, to path.
        public static void WriteTestManifestWithoutEntry(string path)
        {
            System.Text.Json.Nodes.JsonNode m = System.Text.Json.Nodes.JsonNode.Parse(FileAccess.GetFileAsString(Content.AssetRegistry.DefaultManifestPath))!;
            m["entries"]!.AsObject().Remove(ManifestKey);
            System.IO.File.WriteAllText(path, m.ToJsonString());
        }

        /// Test only: writes the real manifest plus a ManifestKey entry with this scene and sha to path, for TestManifestEnv.
        public static void WriteTestManifest(string path, string scene, string sha, string kind = "animationLibrary")
        {
            System.Text.Json.Nodes.JsonNode m = System.Text.Json.Nodes.JsonNode.Parse(FileAccess.GetFileAsString(Content.AssetRegistry.DefaultManifestPath))!;
            m["entries"]![ManifestKey] = new System.Text.Json.Nodes.JsonObject
            {
                ["scene"] = scene, ["kind"] = kind, ["tier"] = "bespoke", ["visibility"] = "internal_rig",
                ["pull"] = new System.Text.Json.Nodes.JsonObject { ["from"] = "asset-studio", ["sha256"] = sha },
            };
            System.IO.File.WriteAllText(path, m.ToJsonString());
        }

        /// "" when the manifest's ManifestKey entry is an animationLibrary whose scene is LibraryPath and whose pull.sha256 is
        /// LibrarySha (Load then hashes the bytes at that path); otherwise which part differs.
        public static string CheckManifest(string? json)
        {
            if (json == null) return "unreadable";
            try
            {
                byte[] utf8 = StrictUtf8.GetBytes(json);
                using var doc = JsonDocument.Parse(utf8);
                string structural = CheckTextAndDuplicates(utf8);
                if (structural != "") return structural;
                JsonElement root = doc.RootElement;
                if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("entries", out JsonElement entries) || entries.ValueKind != JsonValueKind.Object ||
                    !entries.TryGetProperty(ManifestKey, out JsonElement e) || e.ValueKind != JsonValueKind.Object) return "missing " + ManifestKey;
                string Str(JsonElement o, string name) => o.ValueKind == JsonValueKind.Object && o.TryGetProperty(name, out JsonElement v) && v.ValueKind == JsonValueKind.String ? v.GetString()! : "";
                if (Str(e, "kind") != "animationLibrary") return "kind";
                if (Str(e.TryGetProperty("pull", out JsonElement pull) ? pull : default, "sha256") != LibrarySha) return "sha";
                if (Str(e, "scene") != LibraryPath) return "scene";
                return "";
            }
            catch (JsonException) { return "not valid JSON"; }
            catch (EncoderFallbackException) { return "invalid text"; }
        }

        /// Playback speed per clip and the combo chain time, read from PlaybackPath. Unreadable data logs one error and plays at 1.0
        /// with no chaining; HeroM1aVerify asserts the real values, so that degradation cannot pass the gate.
        static (IReadOnlyDictionary<string, float> Speeds, double ChainAtSec)? _playback;

        /// Parsed once per process (one error line, not one per controller).
        public static (IReadOnlyDictionary<string, float> Speeds, double ChainAtSec) Playback() => _playback ??= ReadPlayback();

        static (IReadOnlyDictionary<string, float> Speeds, double ChainAtSec) ReadPlayback()
        {
            var speeds = new Dictionary<string, float>(StringComparer.Ordinal);
            try
            {
                using var doc = JsonDocument.Parse(FileAccess.GetFileAsString(PlaybackPathForTest ?? PlaybackPath));
                double chain = doc.RootElement.GetProperty("chainAtSec").GetDouble();
                foreach (JsonProperty c in doc.RootElement.GetProperty("clips").EnumerateObject())
                {
                    if (!Table.ContainsKey(c.Name)) throw new InvalidOperationException($"unknown clip {c.Name}");
                    float speed = (float)c.Value.GetProperty("speed").GetDouble();
                    if (!(speed > 0f && float.IsFinite(speed))) throw new InvalidOperationException($"{c.Name} speed");
                    speeds[c.Name] = speed;
                }
                if (!(chain > 0 && double.IsFinite(chain))) throw new InvalidOperationException("chainAtSec");
                foreach (string clip in KevinProfileRetargetModifier.LibraryAttackClips)
                    if (!speeds.ContainsKey(clip)) throw new InvalidOperationException($"{clip} has no speed");
                return (speeds, chain);
            }
            catch (Exception e)
            {
                GD.PushError($"[HumanoidAnimPack] playback data unreadable ({e.GetType().Name}: {e.Message}); speed 1.0, no chaining");
                return (new Dictionary<string, float>(), 0.0);
            }
        }

        static readonly UTF8Encoding StrictUtf8 = new(false, true);
        static readonly string[] ClipFields = { "lengthSec", "tracks", "loop" };

        /// "" when the JSON says exactly what Table says; otherwise which clip and field differs.
        public static string CheckContract(string? json)
        {
            try
            {
                byte[] utf8 = StrictUtf8.GetBytes(json ?? "");
                using var doc = JsonDocument.Parse(utf8);
                string structural = CheckTextAndDuplicates(utf8);
                if (structural != "") return structural;
                if (doc.RootElement.ValueKind != JsonValueKind.Object || !doc.RootElement.TryGetProperty("clips", out JsonElement clips) || clips.ValueKind != JsonValueKind.Object) return "no clips object";
                foreach (JsonProperty p in doc.RootElement.EnumerateObject()) if (p.Name != "clips") return $"extra field {p.Name}";
                foreach (JsonProperty p in clips.EnumerateObject()) if (!Table.ContainsKey(p.Name)) return $"extra clip {p.Name}";
                foreach ((string n, Clip want) in Table)
                {
                    if (!clips.TryGetProperty(n, out JsonElement c) || c.ValueKind != JsonValueKind.Object) return $"missing clip {n}";
                    foreach (JsonProperty f in c.EnumerateObject()) if (!ClipFields.Contains(f.Name)) return $"{n} extra field {f.Name}";
                    // One spelling per value: "10.0" passes, "10", "1e1" and "10.00" do not.
                    if (!c.TryGetProperty("lengthSec", out JsonElement l) || l.ValueKind != JsonValueKind.Number || l.GetRawText() != want.LengthSec.ToString("0.0#######", CultureInfo.InvariantCulture)) return $"{n} lengthSec";
                    if (!c.TryGetProperty("tracks", out JsonElement t) || t.ValueKind != JsonValueKind.Number || !IsIntegerToken(t.GetRawText(), out int tn) || tn != want.Tracks) return $"{n} tracks";
                    if (!c.TryGetProperty("loop", out JsonElement o) || o.ValueKind is not (JsonValueKind.True or JsonValueKind.False) || o.GetBoolean() != want.Loop) return $"{n} loop";
                }
                return "";
            }
            catch (JsonException) { return "not valid JSON"; }
            catch (EncoderFallbackException) { return "invalid text"; }
            catch (Exception e) { return "unexpected " + e.GetType().Name; }
        }

        static bool IsIntegerToken(string raw, out int value)
        {
            value = 0;
            return raw.Length > 0 && raw.All(char.IsAsciiDigit) && int.TryParse(raw, out value);
        }

        /// JsonDocument accepts duplicate keys and defers unescaping, so walk every token once: every string must decode
        /// to valid UTF-16 (an unpaired \uD800 throws InvalidOperationException in GetString) and no object may repeat a key.
        static string CheckTextAndDuplicates(byte[] utf8)
        {
            var reader = new Utf8JsonReader(utf8);
            var keys = new Stack<HashSet<string>>();
            while (reader.Read())
            {
                switch (reader.TokenType)
                {
                    case JsonTokenType.StartObject: keys.Push(new HashSet<string>(StringComparer.Ordinal)); break;
                    case JsonTokenType.EndObject: keys.Pop(); break;
                    case JsonTokenType.PropertyName:
                    case JsonTokenType.String:
                        string s;
                        try { s = reader.GetString()!; }
                        catch (InvalidOperationException) { return "invalid text"; }
                        if (reader.TokenType == JsonTokenType.PropertyName && !keys.Peek().Add(s)) return $"duplicate {s}";
                        break;
                }
            }
            return "";
        }

        public static AnimationLibrary? Load(string path, string sha256, string? contractJson, out string reason)
        {
            Node? root = null;
            try
            {
                string c = CheckContract(contractJson);
                if (c != "") { reason = "contract: " + c; return null; }
                if (!FileAccess.FileExists(path)) { reason = "missing"; return null; }
                byte[] bytes = FileAccess.GetFileAsBytes(path);
                if (Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant() != sha256) { reason = "sha"; return null; }
                if (bytes.Length < 12 || BitConverter.ToUInt32(bytes, 0) != 0x46546C67) { reason = "type"; return null; }
                var doc = new GltfDocument();
                var state = new GltfState();
                if (doc.AppendFromBuffer(bytes, "", state) != Error.Ok) { reason = "parse"; return null; }
                root = doc.GenerateScene(state, 30, false, false);
                if (root == null) { reason = "parse"; return null; }
                var players = root.FindChildren("*", "AnimationPlayer", true, false);
                if (players.Count != 1) { reason = "player-count"; return null; }
                return BuildFrom((AnimationPlayer)players[0], out reason);
            }
            catch (Exception e) { reason = "unexpected " + e.GetType().Name; return null; }
            finally { root?.Free(); }
        }

        /// The checks after parsing: exact clip set, length, track count, and only bone transform tracks on profile bones.
        internal static AnimationLibrary? BuildFrom(AnimationPlayer src, out string reason)
        {
            try
            {
                var got = src.GetAnimationList().Select(x => x.ToString()).ToHashSet();
                if (!got.SetEquals(Table.Keys)) { reason = "clip-set " + string.Join(",", got.Except(Table.Keys).Select(x => "+" + x).Concat(Table.Keys.Except(got).Select(x => "-" + x))); return null; }
                using var profile = new SkeletonProfileHumanoid();
                var lib = new AnimationLibrary();
                foreach ((string name, Clip want) in Table)
                {
                    Animation a = src.GetAnimation(name);
                    // Animation.Length is float32 from the GLB accessor; the real file matches the narrowed literal bit-for-bit.
                    if ((float)a.Length != (float)want.LengthSec) { reason = $"length {name} {a.Length:F3}"; return null; }
                    if (a.GetTrackCount() != want.Tracks) { reason = $"tracks {name} {a.GetTrackCount()}"; return null; }
                    for (int t = 0; t < a.GetTrackCount(); t++)
                    {
                        if (a.TrackGetType(t) is not (Animation.TrackType.Position3D or Animation.TrackType.Rotation3D or Animation.TrackType.Scale3D)) { reason = $"track-type {name} {a.TrackGetType(t)}"; return null; }
                        NodePath p = a.TrackGetPath(t);
                        string bone = p.GetSubNameCount() > 0 ? p.GetSubName(0) : p.GetName(p.GetNameCount() - 1);
                        if (profile.FindBone(bone) < 0) { reason = $"bone {name} {bone}"; return null; }
                        a.TrackSetPath(t, $"{KevinProfileRetargetModifier.SourceSkeletonName}:{bone}");
                    }
                    a.LoopMode = want.Loop ? Animation.LoopModeEnum.Linear : Animation.LoopModeEnum.None; // a GLB carries no loop flag
                    lib.AddAnimation(name, a);
                }
                reason = "ok";
                return lib;
            }
            catch (Exception e) { reason = "unexpected " + e.GetType().Name; return null; }
        }
    }
}
