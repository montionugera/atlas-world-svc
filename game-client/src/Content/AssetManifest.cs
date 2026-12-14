using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace AtlasWorld.Client.Content
{
    /// <summary>
    /// One resolved asset mapping: the server type id (the dictionary key in the
    /// manifest) plus where its content lives and how it was sourced. All string
    /// fields default to empty (never null) so downstream code — the registry and the
    /// CI drift-gate — can read them without null-guards. A missing/blank field is a
    /// data problem the drift-gate reports, not a crash here.
    /// </summary>
    public sealed class AssetEntry
    {
        /// <summary>The server type id this entry maps (e.g. <c>mob:spear_thrower</c>).</summary>
        public string TypeId { get; init; } = "";

        /// <summary><c>res://…</c> path to the PackedScene to instance for this type.</summary>
        public string Scene { get; init; } = "";

        /// <summary>Provenance of the asset: <c>ai | market | commission</c>.</summary>
        public string Source { get; init; } = "";

        /// <summary>License string recorded at intake (e.g. <c>CC0</c>).</summary>
        public string License { get; init; } = "";

        /// <summary>Resolution tier: <c>seed | bespoke</c>.</summary>
        public string Tier { get; init; } = "";

        /// <summary>Content class: <c>character | prop | vfx | audio</c>.</summary>
        public string Kind { get; init; } = "";

        /// <summary>
        /// Optional per-entry override of the shared logical-state → clip-name animation
        /// map (see <c>AnimationController.DefaultClipMap</c>), e.g. <c>{"attack": "attack-kick-right"}</c>.
        /// Empty (never null) when the manifest entry has no <c>anims</c> object — the
        /// controller then falls back to the shared Kenney default for every state.
        /// </summary>
        public IReadOnlyDictionary<string, string> Anims { get; init; } = new Dictionary<string, string>();

        /// <summary>
        /// Per-state clip variants (F-174): a manifest value may be one clip name or a list
        /// (attack variants). <see cref="Anims"/> keeps the first variant so existing callers
        /// are unchanged. Empty (never null) when the entry has no <c>anims</c> object.
        /// </summary>
        public IReadOnlyDictionary<string, IReadOnlyList<string>> AnimVariants { get; init; } =
            new Dictionary<string, IReadOnlyList<string>>();

        /// <summary>F-415: <c>public | internal_rig | deprecated</c>; <c>public</c> when the entry has none.</summary>
        public string Visibility { get; init; } = "public";

        /// <summary>F-415: true when <see cref="Visibility"/> is <c>public</c> (legacy entries without the field are public).</summary>
        public bool IsPublic => string.Equals(Visibility, "public", StringComparison.OrdinalIgnoreCase);

        /// <summary>F-415: forge commit SHA the asset was built from ("" when absent).</summary>
        public string SourceCommit { get; init; } = "";

        /// <summary>F-415: canon race key, e.g. <c>lunar</c> ("" when absent).</summary>
        public string Race { get; init; } = "";

        /// <summary>F-415: socket bone names the entry carries, e.g. <c>prop_weapon_r</c>. Empty, never null.</summary>
        public IReadOnlyList<string> Sockets { get; init; } = Array.Empty<string>();

        /// <summary>F-415: boolean customization capability flags, e.g. <c>tintable</c>. Empty, never null.</summary>
        public IReadOnlyDictionary<string, bool> Customization { get; init; } = new Dictionary<string, bool>();

        /// <summary>F-415: weapon class key ("" when absent).</summary>
        public string WeaponClass { get; init; } = "";

        /// <summary>F-415: grip name, or the raw JSON text when the manifest gives a grip object ("" when absent).</summary>
        public string Grip { get; init; } = "";
    }

    /// <summary>
    /// Raised when a manifest file cannot be found or parsed. Callers get a clear,
    /// actionable message (path + underlying reason) instead of a raw
    /// <see cref="JsonException"/> or a null-ref further downstream.
    /// </summary>
    public sealed class AssetManifestException : Exception
    {
        public AssetManifestException(string message, Exception? inner = null)
            : base(message, inner) { }
    }

    /// <summary>
    /// Parsed, in-memory view of <c>game-client/assets/manifest.json</c> — the content
    /// manifest mapping each server type id to its asset (scene + license + source +
    /// tier + kind). Pure data holder: it parses and looks up, it does not load scenes
    /// (that is <c>AssetRegistry</c>'s job, Task 3). Malformed input fails loudly via
    /// <see cref="AssetManifestException"/>; well-formed-but-incomplete entries load
    /// with empty defaults so the drift-gate — not a crash — is what flags them.
    /// </summary>
    public sealed class AssetManifest
    {
        public int Version { get; }

        private readonly Dictionary<string, AssetEntry> _entries;
        private readonly List<AssetEntry> _all;

        private AssetManifest(int version, Dictionary<string, AssetEntry> entries)
        {
            Version = version;
            _entries = entries;
            _all = new List<AssetEntry>(entries.Values);
        }

        /// <summary>Every entry in the manifest, in insertion order.</summary>
        public IReadOnlyList<AssetEntry> All => _all;

        /// <summary>Number of mapped type ids.</summary>
        public int Count => _entries.Count;

        /// <summary>
        /// Look up the asset entry for a server type id. Returns <c>false</c> (and
        /// <paramref name="entry"/> = null) for an unmapped id — never throws.
        /// </summary>
        public bool TryGet(string typeId, out AssetEntry entry)
        {
            if (!string.IsNullOrEmpty(typeId) && _entries.TryGetValue(typeId, out AssetEntry? found))
            {
                entry = found;
                return true;
            }

            entry = null!;
            return false;
        }

        /// <summary>
        /// Load and parse a manifest from a <c>res://…</c> path. Throws
        /// <see cref="AssetManifestException"/> if the file is missing or the JSON is
        /// malformed.
        /// </summary>
        public static AssetManifest Load(string resPath)
        {
            using FileAccess? file = FileAccess.Open(resPath, FileAccess.ModeFlags.Read);
            if (file == null)
            {
                if (resPath == AssetRegistry.DefaultManifestPath)
                {
                    return Parse(EmbeddedDefaultManifestJson);
                }

                Error err = FileAccess.GetOpenError();
                throw new AssetManifestException(
                    $"AssetManifest: cannot open manifest at '{resPath}' (error={err}).");
            }

            string json = file.GetAsText();
            try
            {
                return Parse(json);
            }
            catch (AssetManifestException ex)
            {
                // Re-wrap with the path so the message pinpoints the offending file.
                throw new AssetManifestException(
                    $"AssetManifest: failed to parse '{resPath}': {ex.Message}", ex.InnerException);
            }
        }

        /// <summary>
        /// Parse a manifest from a raw JSON string using reflection-free <see cref="JsonDocument"/>
        /// so it works identically on Desktop JIT and iOS NativeAOT.
        /// </summary>
        public static AssetManifest Parse(string json)
        {
            if (string.IsNullOrWhiteSpace(json))
            {
                throw new AssetManifestException("manifest JSON parsed to null (empty or 'null' document).");
            }

            JsonDocument doc;
            try
            {
                doc = JsonDocument.Parse(json, DocOptions);
            }
            catch (JsonException ex)
            {
                throw new AssetManifestException(
                    $"malformed manifest JSON: {ex.Message}", ex);
            }

            using (doc)
            {
                JsonElement root = doc.RootElement;
                if (root.ValueKind == JsonValueKind.Null)
                {
                    throw new AssetManifestException("manifest JSON parsed to null (empty or 'null' document).");
                }
                if (root.ValueKind != JsonValueKind.Object)
                {
                    throw new AssetManifestException($"manifest root must be a JSON object (got {root.ValueKind}).");
                }

                int version = 0;
                var entries = new Dictionary<string, AssetEntry>();

                foreach (JsonProperty prop in root.EnumerateObject())
                {
                    if (string.Equals(prop.Name, "version", StringComparison.OrdinalIgnoreCase))
                    {
                        if (prop.Value.ValueKind == JsonValueKind.Number && prop.Value.TryGetInt32(out int v))
                            version = v;
                    }
                    else if (string.Equals(prop.Name, "entries", StringComparison.OrdinalIgnoreCase) &&
                             prop.Value.ValueKind == JsonValueKind.Object)
                    {
                        foreach (JsonProperty entryProp in prop.Value.EnumerateObject())
                        {
                            string key = entryProp.Name;
                            string scene = "";
                            string source = "";
                            string license = "";
                            string tier = "";
                            string kind = "";
                            var anims = new Dictionary<string, string>();
                            var animVariants = new Dictionary<string, IReadOnlyList<string>>();
                            string visibility = "public";
                            string sourceCommit = "";
                            string race = "";
                            var sockets = new List<string>();
                            var customization = new Dictionary<string, bool>();
                            string weaponClass = "";
                            string grip = "";

                            if (entryProp.Value.ValueKind == JsonValueKind.Object)
                            {
                                foreach (JsonProperty field in entryProp.Value.EnumerateObject())
                                {
                                    if (string.Equals(field.Name, "scene", StringComparison.OrdinalIgnoreCase) &&
                                        field.Value.ValueKind == JsonValueKind.String)
                                    {
                                        scene = field.Value.GetString() ?? "";
                                    }
                                    else if (string.Equals(field.Name, "source", StringComparison.OrdinalIgnoreCase) &&
                                             field.Value.ValueKind == JsonValueKind.String)
                                    {
                                        source = field.Value.GetString() ?? "";
                                    }
                                    else if (string.Equals(field.Name, "license", StringComparison.OrdinalIgnoreCase) &&
                                             field.Value.ValueKind == JsonValueKind.String)
                                    {
                                        license = field.Value.GetString() ?? "";
                                    }
                                    else if (string.Equals(field.Name, "tier", StringComparison.OrdinalIgnoreCase) &&
                                             field.Value.ValueKind == JsonValueKind.String)
                                    {
                                        tier = field.Value.GetString() ?? "";
                                    }
                                    else if (string.Equals(field.Name, "kind", StringComparison.OrdinalIgnoreCase) &&
                                             field.Value.ValueKind == JsonValueKind.String)
                                    {
                                        kind = field.Value.GetString() ?? "";
                                    }
                                    else if (field.Value.ValueKind == JsonValueKind.String &&
                                             string.Equals(field.Name, "visibility", StringComparison.OrdinalIgnoreCase))
                                    {
                                        visibility = field.Value.GetString() ?? "public";
                                    }
                                    else if (field.Value.ValueKind == JsonValueKind.String &&
                                             string.Equals(field.Name, "sourceCommit", StringComparison.OrdinalIgnoreCase))
                                    {
                                        sourceCommit = field.Value.GetString() ?? "";
                                    }
                                    else if (field.Value.ValueKind == JsonValueKind.String &&
                                             string.Equals(field.Name, "race", StringComparison.OrdinalIgnoreCase))
                                    {
                                        race = field.Value.GetString() ?? "";
                                    }
                                    else if (field.Value.ValueKind == JsonValueKind.String &&
                                             string.Equals(field.Name, "weaponClass", StringComparison.OrdinalIgnoreCase))
                                    {
                                        weaponClass = field.Value.GetString() ?? "";
                                    }
                                    else if (string.Equals(field.Name, "grip", StringComparison.OrdinalIgnoreCase))
                                    {
                                        if (field.Value.ValueKind == JsonValueKind.String)
                                            grip = field.Value.GetString() ?? "";
                                        else if (field.Value.ValueKind == JsonValueKind.Object)
                                            grip = field.Value.GetRawText();
                                    }
                                    else if (field.Value.ValueKind == JsonValueKind.Array &&
                                             string.Equals(field.Name, "sockets", StringComparison.OrdinalIgnoreCase))
                                    {
                                        foreach (JsonElement item in field.Value.EnumerateArray())
                                        {
                                            string? s = item.ValueKind == JsonValueKind.String ? item.GetString() : null;
                                            if (!string.IsNullOrEmpty(s))
                                                sockets.Add(s);
                                        }
                                    }
                                    else if (field.Value.ValueKind == JsonValueKind.Object &&
                                             string.Equals(field.Name, "customization", StringComparison.OrdinalIgnoreCase))
                                    {
                                        foreach (JsonProperty flag in field.Value.EnumerateObject())
                                        {
                                            if (flag.Value.ValueKind is JsonValueKind.True or JsonValueKind.False)
                                                customization[flag.Name] = flag.Value.GetBoolean();
                                        }
                                    }
                                    else if (string.Equals(field.Name, "anims", StringComparison.OrdinalIgnoreCase) &&
                                             field.Value.ValueKind == JsonValueKind.Object)
                                    {
                                        foreach (JsonProperty animProp in field.Value.EnumerateObject())
                                        {
                                            if (animProp.Value.ValueKind == JsonValueKind.String)
                                            {
                                                string clip = animProp.Value.GetString() ?? "";
                                                anims[animProp.Name] = clip;
                                                animVariants[animProp.Name] = new[] { clip };
                                            }
                                            else if (animProp.Value.ValueKind == JsonValueKind.Array)
                                            {
                                                var list = new List<string>();
                                                foreach (JsonElement item in animProp.Value.EnumerateArray())
                                                {
                                                    string? s = item.ValueKind == JsonValueKind.String ? item.GetString() : null;
                                                    if (!string.IsNullOrEmpty(s))
                                                        list.Add(s);
                                                }
                                                if (list.Count > 0)
                                                {
                                                    anims[animProp.Name] = list[0];
                                                    animVariants[animProp.Name] = list;
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            entries[key] = new AssetEntry
                            {
                                TypeId = key,
                                Scene = scene,
                                Source = source,
                                License = license,
                                Tier = tier,
                                Kind = kind,
                                Anims = anims,
                                AnimVariants = animVariants,
                                Visibility = visibility,
                                SourceCommit = sourceCommit,
                                Race = race,
                                Sockets = sockets,
                                Customization = customization,
                                WeaponClass = weaponClass,
                                Grip = grip,
                            };
                        }
                    }
                }

                return new AssetManifest(version, entries);
            }
        }

        private static readonly JsonDocumentOptions DocOptions = new()
        {
            AllowTrailingCommas = true,
            CommentHandling = JsonCommentHandling.Skip,
        };

        private const string EmbeddedDefaultManifestJson = """
        {
          "version": 2,
          "entries": {
            "player": {
              "scene": "res://studio-cache/ea2829d7c7e95a31010276acea48363a6bb8c997a8bfc1f307f29db0e03b85f9.glb",
              "source": "Asset Studio library asset 01a245f2-49d1-771d-ae39-f445e841651d (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "pipelineCharacter",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": ["attack", "attack_2", "attack_3"],
                "death": "death",
                "combat_idle": "block_idle",
                "block": "block",
                "hit": "hit"
              }
            },
            "npc": {
              "scene": "res://studio-cache/bec60a2994f76864c029a127334bfba61f47711f2038d563218d8d51a4a7eb96.glb",
              "source": "Asset Studio library asset 01a1b4af-c079-7332-a54e-1455ee52e2aa (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "pipelineCharacter",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": ["attack", "attack_2", "attack_3"],
                "death": "death",
                "combat_idle": "combat_idle",
                "block": "block",
                "hit": "hit"
              }
            },
            "mob:aggressive": {
              "scene": "res://studio-cache/7bdfc7ff55dc2eb961d168a9bac789e99f4a6cc09fbb7babf6fcc5ead39b8f5f.glb",
              "source": "Asset Studio library asset 01a24574-66d6-7fb9-a577-f2e964432357 (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "humanoidMob",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": "attack",
                "death": "death"
              }
            },
            "mob:balanced": {
              "scene": "res://studio-cache/5f2ed76c015008568df636d6d6a990df80e977d19eef57038baa6ae47d7289d2.glb",
              "source": "Asset Studio library asset 01a20e0d-1329-725a-80b6-e181822c06b9 (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "creature",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": "attack",
                "death": "death"
              }
            },
            "mob:defensive": {
              "scene": "res://studio-cache/5e35d0a7d20d8609dbe0710be0e9b48f47a28216fe2f3203a8d6c04bcd9dce29.glb",
              "source": "Asset Studio library asset 01a20e33-851a-72cc-b9e8-e413f59cadec (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "creature",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": "attack",
                "death": "death"
              }
            },
            "mob:double_attacker": {
              "scene": "res://studio-cache/65e5b4b32ca1c7a87e394a2d0ec1526a0266ef7e611d98adccc9c74adda2f16a.glb",
              "source": "Asset Studio library asset 01a24574-6759-786b-811e-3498b8717e3c (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "creature",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": "attack",
                "death": "death"
              }
            },
            "mob:hybrid": {
              "scene": "res://studio-cache/2ed5e7f0de212a32da97b8e16aac619c3fd506d1ab5e95663596b16ada6f9bfa.glb",
              "source": "Asset Studio library asset 01a20e0d-454a-7b35-bd97-716b6b3b4643 (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "creature",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": "attack",
                "death": "death"
              }
            },
            "mob:spear_thrower": {
              "scene": "res://studio-cache/39a949a6d708ae3145de80ab05e7ec68e912616d753ebae4569db56d8f5004af.glb",
              "source": "Asset Studio library asset 01a20e0d-0feb-736f-b549-2fc357ea49ee (client atlas-world); bytes not in this repo",
              "license": "studio-private",
              "tier": "bespoke",
              "kind": "creature",
              "anims": {
                "idle": "idle",
                "walk": "walk",
                "run": "run",
                "attack": ["attack", "attack_sweep"],
                "death": "death"
              }
            },
            "projectile:arrow": {
              "scene": "res://assets/vfx/projectile-arrow.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "projectile:spear": {
              "scene": "res://assets/vfx/projectile-spear.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "projectile:magicSpear": {
              "scene": "res://assets/vfx/projectile-spear.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "projectile:physicSpear": {
              "scene": "res://assets/vfx/projectile-spear.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "projectile:melee": {
              "scene": "res://assets/vfx/projectile-melee.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "projectile:smallMeelee": {
              "scene": "res://assets/vfx/projectile-melee.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "projectile:largeMeelee": {
              "scene": "res://assets/vfx/projectile-melee.glb",
              "source": "market",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "zone:damage": {
              "scene": "res://assets/vfx/zones/zone-damage.glb",
              "source": "authored",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "zone:freeze": {
              "scene": "res://assets/vfx/zones/zone-freeze.glb",
              "source": "authored",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "zone:impulse_caster": {
              "scene": "res://assets/vfx/zones/zone-impulse-caster.glb",
              "source": "authored",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            },
            "zone:stun": {
              "scene": "res://assets/vfx/zones/zone-stun.glb",
              "source": "authored",
              "license": "CC0",
              "tier": "seed",
              "kind": "vfx"
            }
          }
        }
        """;
    }
}
