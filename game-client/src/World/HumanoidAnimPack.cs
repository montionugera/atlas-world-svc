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
                var src = (AnimationPlayer)players[0];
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
            finally { root?.Free(); }
        }
    }
}
