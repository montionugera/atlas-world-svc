using System.Collections.Generic;
using Godot;
using AtlasWorld.Contracts;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.Audio;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// A single rendered entity. Its VISUAL NODE now comes from the <see cref="AssetRegistry"/>
    /// (bespoke → seed → procedural capsule) resolved from the entity's server type id, instead
    /// of a hardcoded primitive — but the capsule tier reuses the same <see cref="EntityVisuals"/>
    /// primitive, so an empty manifest still renders exactly what the client always rendered.
    ///
    /// Its life VISUALS are a pure function of the synced schema fields — team → tint, hp → bar,
    /// isAlive → death — applied by rediscovering the capsule tier's named <c>Body</c>/<c>HpBar</c>
    /// nodes (or overhead 3D billboard bars on real glTF character models). Its POSE (position + facing) is
    /// unchanged: the <c>SnapshotInterpolator</c> remains the single source of the rendered pose
    /// and drives it via <see cref="ApplyPose"/>. This view never sends anything and never reads
    /// input; it only reflects server state.
    /// </summary>
    public sealed class EntityView
    {
        /// <summary>
        /// Canonical Chibi Toddler Player Scale Anchor (1.05m target height inside [0.90m, 1.20m]).
        /// Base KayKit characters are ~1.75m tall, so 0.60f yields 1.05m world height.
        /// </summary>
        public const float ChibiPlayerWorldHeightM = 1.05f;

        private readonly EntityKind _kind;
        private readonly string _typeId;
        private readonly Node3D _root;
        private readonly float _visualScale;
        private readonly MeshInstance3D? _body;
        private readonly StandardMaterial3D? _material;
        private readonly MeshInstance3D? _hpBar;
        private readonly MeshInstance3D? _hpBarBg;
        private readonly StandardMaterial3D? _hpBarMaterial;
        private readonly Label3D? _nameLabel;
        private readonly AnimationController _animController;
        private readonly MobDeathDissolve _deathDissolve = new();

        /// <summary>Cached from the most recent <see cref="ApplyLife"/> — animation reads it every frame.</summary>
        private bool _isAttacking;

        /// <summary>
        /// Combat SFX PoC: last-seen HP, used ONLY to detect a "hit" edge (a decrease)
        /// in <see cref="ApplyLife"/> — attack/death reuse <see cref="AnimationController"/>'s
        /// existing state-change edge, but nothing already tracks HP deltas, so this is
        /// the one small edge this PoC adds. -1 sentinel = "no baseline yet" (spawn),
        /// so the very first snapshot never falsely reads as a hit.
        /// </summary>
        private float _lastHealth = -1f;
        private float _maxHealth = 100f;
        private bool _isSelectedTarget = false;

        public Node3D Root => _root;
        public EntityKind Kind => _kind;
        public string TypeId => _typeId;
        public float VisualScale => _visualScale;
        public float CurrentHealth => _lastHealth < 0f ? _maxHealth : _lastHealth;
        public float MaxHealth => _maxHealth;
        public string DisplayName { get; private set; } = "";
        public string RawMobType { get; set; } = "";
        public uint WireId { get; set; }

        /// <summary>False once the server reports the entity dead (life entities only).</summary>
        public bool Alive { get; private set; } = true;

        /// <param name="kind">Broad primitive class, used for the capsule fallback + ground height.</param>
        /// <param name="typeId">
        /// The specific registry key (<c>mob:&lt;type&gt;</c>, <c>projectile:&lt;type&gt;</c>,
        /// <c>player</c>, <c>npc</c>, <c>zone:&lt;type&gt;</c>) resolved to a visual scene.
        /// </param>
        public EntityView(EntityKind kind, string typeId)
        {
            _kind = kind;
            _typeId = typeId;
            // F-174 / F-269: pipeline characters and bespoke creatures are authored at true 1m = 1u scale.
            // The chibi factors were tuned for legacy 1.6-2.0 u Kenney/KayKit bodies and would distort
            // true-scale characters and 5-tier monster ladders.
            string? assetKind = AssetRegistry.Instance?.ResolveKind(typeId);
            _visualScale = assetKind is "pipelineCharacter" or "creature" or "h1Vrm" or "humanoidMob"
                ? 1.0f
                : ResolveChibiScaleFactor(kind, typeId);
            _root = BuildVisualRoot(kind, typeId);

            // Same seam as the visual node itself: ask the registry for any per-entry clip
            // overrides for this type id. Null/empty when there is no manifest entry (or no
            // "anims" object on it) — the controller then just uses the shared Kenney default.
            AssetRegistry? registry = AssetRegistry.Instance;
            IReadOnlyDictionary<string, string>? animOverrides = registry?.ResolveAnimOverrides(typeId);
            IReadOnlyDictionary<string, IReadOnlyList<string>>? animVariants = registry?.ResolveAnimVariants(typeId);
            _animController = new AnimationController(_root, animOverrides, animVariants)
            {
                UseFeminineRelaxedPosture = !string.IsNullOrEmpty(typeId) &&
                    (typeId.Contains("maro_folk_girl", System.StringComparison.OrdinalIgnoreCase) ||
                     typeId.Contains("girl", System.StringComparison.OrdinalIgnoreCase) ||
                     typeId.Contains("female", System.StringComparison.OrdinalIgnoreCase))
            };

            // Rediscover the mutable capsule-tier parts by name. They exist on the procedural
            // capsule (player/npc/mob carry an HpBar); bespoke/seed scenes may omit them, in
            // which case we attach a 3D billboard overhead HP bar + nameplate. Materials are
            // DUPLICATED so tinting one entity never bleeds into siblings.
            _body = _root.GetNodeOrNull<MeshInstance3D>("Body");
            if (_body?.MaterialOverride is StandardMaterial3D bodyMat)
            {
                _material = (StandardMaterial3D)bodyMat.Duplicate();
                _body.MaterialOverride = _material;
            }

            _hpBar = _root.GetNodeOrNull<MeshInstance3D>("HpBar");
            if (_hpBar?.MaterialOverride is StandardMaterial3D hpMat)
            {
                _hpBarMaterial = (StandardMaterial3D)hpMat.Duplicate();
                _hpBar.MaterialOverride = _hpBarMaterial;
            }
            else if (_body == null && kind is EntityKind.Player or EntityKind.Mob or EntityKind.Npc)
            {
                // Apply Chibi / Toddler Player Scale Anchor (1.05m player, 0.55m small mob, 1.20m medium mob, 2.10m MVP boss)
                _root.Scale = Vector3.One * _visualScale;

                // Apply Ragnarok Origin anime cel-shading + warm rim light to all glTF character meshes
                ApplyAnimeToonShading(_root, kind);

                // Grounding contact shadow disc beneath real 3D character models
                var shadowDisc = new MeshInstance3D
                {
                    Name = "DropShadow",
                    Mesh = new CylinderMesh
                    {
                        TopRadius = 0.48f,
                        BottomRadius = 0.48f,
                        Height = 0.02f,
                        RadialSegments = 16
                    },
                    Position = new Vector3(0f, 0.02f, 0f),
                    MaterialOverride = new StandardMaterial3D
                    {
                        Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                        ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                        AlbedoColor = new Color(0.06f, 0.12f, 0.08f, 0.36f)
                    }
                };
                _root.AddChild(shadowDisc);

                // Real 3D glTF character model: attach compact ROO-style overhead 3D billboard nameplate & slim HP bar
                _nameLabel = new Label3D
                {
                    Name = "OverheadNameplate",
                    Text = kind == EntityKind.Player ? "Adventurer" : EntityKeys.FormatMobDisplayName(typeId),
                    PixelSize = 0.0048f,
                    FontSize = 16,
                    OutlineSize = 4,
                    Modulate = kind == EntityKind.Player
                        ? new Color(0.62f, 0.92f, 1.0f, 0.92f)
                        : new Color(1.0f, 0.86f, 0.56f, 0.94f),
                    OutlineModulate = new Color(0.05f, 0.06f, 0.10f, 0.90f),
                    Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                    Position = new Vector3(0f, 2.15f, 0f),
                    VisibilityRangeEnd = 13.5f,
                    VisibilityRangeEndMargin = 2.5f,
                    VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self
                };
                _root.AddChild(_nameLabel);

                _hpBarBg = new MeshInstance3D
                {
                    Name = "OverheadHpBg",
                    Mesh = new BoxMesh { Size = new Vector3(0.76f, 0.056f, 0.022f) },
                    Position = new Vector3(0f, 1.94f, 0f),
                    VisibilityRangeEnd = 13.5f,
                    VisibilityRangeEndMargin = 2.5f,
                    VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
                    MaterialOverride = new StandardMaterial3D
                    {
                        ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                        BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                        BillboardKeepScale = true,
                        AlbedoColor = new Color(0.06f, 0.08f, 0.12f, 0.92f)
                    }
                };
                _root.AddChild(_hpBarBg);

                _hpBarMaterial = new StandardMaterial3D
                {
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                    BillboardKeepScale = true,
                    AlbedoColor = kind == EntityKind.Player
                        ? new Color(0.28f, 0.92f, 0.48f, 1f)
                        : new Color(0.95f, 0.26f, 0.24f, 1f)
                };
                _hpBar = new MeshInstance3D
                {
                    Name = "OverheadHpFill",
                    Mesh = new BoxMesh { Size = new Vector3(0.72f, 0.040f, 0.028f) },
                    Position = new Vector3(0f, 1.94f, 0.01f),
                    VisibilityRangeEnd = 13.5f,
                    VisibilityRangeEndMargin = 2.5f,
                    VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
                    MaterialOverride = _hpBarMaterial
                };
                _root.AddChild(_hpBar);

                UpdateOverheadBarVisibility();
            }
        }

        /// <summary>
        /// Resolves the 3D world-space scale factor anchored to the 1.05m Chibi Toddler Player standard:
        /// - Player / Chibi Adventurer: 0.62f (~1.05m tall, head well above 0.35m grass &amp; 0.65m bushes)
        /// - NPCs (Instructors / Prontera Guards): 0.68f (~1.18m tall)
        /// - Small Mobs (Slime / Poring): 0.55f (~0.55m knee-to-waist height)
        /// - Medium Mobs (Boar / Skeleton / Bramble Stalker): 0.72f (~1.25m shoulder-to-head height)
        /// - Large / MVP Bosses (Orc Warlord / Golem): 1.22f (~2.10m, 2x Chibi player height)
        /// </summary>
        public static float ResolveChibiScaleFactor(EntityKind kind, string typeId)
        {
            if (kind == EntityKind.Player)
                return 0.62f;
            if (kind == EntityKind.Npc)
                return 0.68f;
            if (kind == EntityKind.Mob)
            {
                string lower = (typeId ?? "").ToLowerInvariant();
                if (lower.Contains("orc") || lower.Contains("warlord") || lower.Contains("golem") || lower.Contains("mvp") || lower.Contains("boss"))
                    return 1.22f;
                if (lower.Contains("slime") || lower.Contains("poring") || lower.Contains("spore"))
                    return 0.55f;
                return 0.72f;
            }
            return 1.0f;
        }

        /// <summary>
        /// Upgrades imported glTF PBR materials to Ragnarok Origin's signature anime cel-shaded look:
        /// Toon diffuse ramp, toon specular highlight, warm sunlit rim light, and subtle dark silhouette outline.
        /// When <paramref name="includeOutline"/> is false (environment buildings, walls, foliage, and street props),
        /// applies soft sunlit painterly shading without the inverted-hull black outline NextPass.
        /// </summary>
        public static void ApplyAnimeToonShading(Node root, EntityKind kind = EntityKind.Player, bool includeOutline = true)
        {
            Shader? outlineShader = includeOutline && ResourceLoader.Exists("res://assets/shaders/outline.gdshader")
                ? GD.Load<Shader>("res://assets/shaders/outline.gdshader")
                : null;

            // F-376: a modular v2 avatar (Body*Mesh regions) names its head FaceMesh; legacy VRoid FaceMesh rigs keep the old tint.
            bool hasModularHeadMesh = root.FindChild("HeadMesh", recursive: true, owned: false) != null ||
                (root.FindChild("FaceMesh", recursive: true, owned: false) != null &&
                 root.FindChild("BodyTorsoMesh", recursive: true, owned: false) != null);
            ApplyAnimeToonShadingRecursive(root, kind, outlineShader, hasModularHeadMesh, includeOutline);
        }

        private static void ApplyAnimeToonShadingRecursive(Node node, EntityKind kind, Shader? outlineShader, bool hasModularHeadMesh = false, bool includeOutline = true)
        {
            if (node is MeshInstance3D meshInst && meshInst.Mesh != null &&
                meshInst.Name != "DropShadow" && meshInst.Name != "OverheadHpBg" && meshInst.Name != "OverheadHpFill")
            {
                int surfaceCount = meshInst.Mesh.GetSurfaceCount();
                for (int i = 0; i < surfaceCount; i++)
                {
                    Material? existing = meshInst.GetSurfaceOverrideMaterial(i) ?? meshInst.Mesh.SurfaceGetMaterial(i);
                    if (existing is StandardMaterial3D stdMat)
                    {
                        var toonMat = (StandardMaterial3D)stdMat.Duplicate();
                        string matName = (toonMat.ResourceName ?? "").ToLowerInvariant();
                        bool isHair = matName.Contains("hair");
                        bool isEyeCatchlight =
                            matName.Contains("highlight") ||
                            matName.Contains("extra");
                        bool isEyeOrFacialDecal =
                            (!isHair && toonMat.Transparency != BaseMaterial3D.TransparencyEnum.Disabled) ||
                            matName.Contains("eye") ||
                            matName.Contains("iris") ||
                            matName.Contains("eyelash") ||
                            matName.Contains("eyeline") ||
                            (matName.Contains("brow") && !matName.Contains("brown")) ||
                            matName.Contains("mouth");
                        // F-402: face material match for shader upgrade (VRoid format: F00_000_00_Face_00_SKIN, legacy: "face")
                        // matName is already ToLowerInvariant(), so use lowercase string checks
                        bool isExactFace = matName == "face" ||
                            (matName.Contains("_face_") && matName.Contains("_skin"));
                        bool isFaceSkin =
                            matName.Contains("face") ||
                            matName.Contains("skin") ||
                            matName == "head" ||
                            (hasModularHeadMesh && !isHair && meshInst.Name.ToString() is "FaceMesh" or "HeadMesh");

                        if (isEyeCatchlight)
                        {
                            // Tiny white anime pupil catchlights stay crisp with subtle self-illumination
                            toonMat.ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded;
                            toonMat.SpecularMode = BaseMaterial3D.SpecularModeEnum.Disabled;
                            toonMat.AlbedoColor = new Color(0.92f, 0.94f, 0.98f, 1.0f);
                            toonMat.RimEnabled = false;
                            toonMat.EmissionEnabled = false;
                            toonMat.NextPass = null;
                        }
                        else if (isEyeOrFacialDecal)
                        {
                            // Sclera (EyeWhite), Iris, brows, and lashes use Toon shading with shadow-receive disabled
                            // and warm ambient bounce so they dim naturally at night without overexposing in midday sun!
                            toonMat.ShadingMode = BaseMaterial3D.ShadingModeEnum.PerPixel;
                            toonMat.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.Toon;
                            toonMat.SpecularMode = BaseMaterial3D.SpecularModeEnum.Disabled;
                            toonMat.Roughness = 0.92f;
                            toonMat.DisableReceiveShadows = true;
                            if (matName.Contains("eyewhite"))
                                toonMat.AlbedoColor = new Color(0.91f, 0.90f, 0.94f, 1.0f);
                            toonMat.RimEnabled = true;
                            toonMat.Rim = 0.08f;
                            toonMat.RimTint = 0.25f;
                            toonMat.EmissionEnabled = true;
                            toonMat.Emission = new Color(0.28f, 0.26f, 0.32f, 1.0f);
                            toonMat.EmissionEnergyMultiplier = 0.14f;
                            toonMat.NextPass = null;
                        }
                        else if (isExactFace)
                        {
                            // F-402: Upgrade exact "face" material to cel_character_face.gdshader for eye color/heterochromia/eyebrows
                            const string FaceShaderPath = "res://assets/shaders/cel_character_face.gdshader";
                            const string IrisMaskPath = "res://assets/characters/face/iris_mask_standard.png";
                            const string DefaultEyebrowPath = "res://assets/characters/face/eyebrow_01_soft_arch.png";
                            Shader? faceShader = ResourceLoader.Exists(FaceShaderPath) ? GD.Load<Shader>(FaceShaderPath) : null;
                            // Idempotent: skip if already upgraded to this shader (preserves user eye/eyebrow uniforms)
                            if (existing is ShaderMaterial sm && sm.Shader == faceShader)
                            {
                                continue;
                            }
                            if (faceShader != null)
                            {
                                var faceMat = new ShaderMaterial { Shader = faceShader };
                                // Copy base albedo from StandardMaterial3D if it has a texture
                                if (stdMat.AlbedoTexture != null)
                                    faceMat.SetShaderParameter("base_face_albedo", stdMat.AlbedoTexture);
                                // Load & bind iris mask and default eyebrow
                                if (ResourceLoader.Exists(IrisMaskPath))
                                    faceMat.SetShaderParameter("iris_mask_texture", GD.Load<Texture2D>(IrisMaskPath));
                                if (ResourceLoader.Exists(DefaultEyebrowPath))
                                {
                                    faceMat.SetShaderParameter("eyebrow_overlay_texture", GD.Load<Texture2D>(DefaultEyebrowPath));
                                    faceMat.SetShaderParameter("eyebrow_color", new Color(0.25f, 0.20f, 0.18f, 1.0f));
                                }
                                // Attach outline as NextPass
                                if (outlineShader != null)
                                {
                                    var outlineMat = new ShaderMaterial { Shader = outlineShader };
                                    outlineMat.SetShaderParameter("outline_color", new Color(0.22f, 0.15f, 0.17f, 1.0f));
                                    outlineMat.SetShaderParameter("outline_thickness", 0.0018f);
                                    faceMat.NextPass = outlineMat;
                                }
                                meshInst.SetSurfaceOverrideMaterial(i, faceMat);
                                continue;
                            }
                            // Fallback to standard face skin treatment if shader unavailable
                            toonMat.ShadingMode = BaseMaterial3D.ShadingModeEnum.PerPixel;
                            toonMat.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.Toon;
                            toonMat.SpecularMode = BaseMaterial3D.SpecularModeEnum.Disabled;
                            toonMat.Roughness = 0.95f;
                            toonMat.DisableReceiveShadows = true;
                            toonMat.RimEnabled = true;
                            toonMat.Rim = 0.09f;
                            toonMat.RimTint = 0.25f;
                            toonMat.EmissionEnabled = true;
                            toonMat.Emission = new Color(toonMat.AlbedoColor.R * 0.32f, toonMat.AlbedoColor.G * 0.28f, toonMat.AlbedoColor.B * 0.28f, 1.0f);
                            toonMat.EmissionEnergyMultiplier = 0.14f;
                            if (outlineShader != null)
                            {
                                var outlineMat = new ShaderMaterial { Shader = outlineShader };
                                outlineMat.SetShaderParameter("outline_color", new Color(0.22f, 0.15f, 0.17f, 1.0f));
                                outlineMat.SetShaderParameter("outline_thickness", 0.0018f);
                                toonMat.NextPass = outlineMat;
                            }
                        }
                        else if (isFaceSkin)
                        {
                            // Anime porcelain face skin: Toon diffuse + shadow-receive disabled (no harsh hair bang shadow blotches)
                            // + subtle warm rim & bounce emission so day/dusk/night lighting stays crisp without blowing out!
                            toonMat.ShadingMode = BaseMaterial3D.ShadingModeEnum.PerPixel;
                            toonMat.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.Toon;
                            toonMat.SpecularMode = BaseMaterial3D.SpecularModeEnum.Disabled;
                            toonMat.Roughness = 0.95f;
                            toonMat.DisableReceiveShadows = true;
                            if (!hasModularHeadMesh &&
                                toonMat.AlbedoColor.R > 0.96f && toonMat.AlbedoColor.G > 0.96f && toonMat.AlbedoColor.B > 0.96f)
                            {
                                toonMat.AlbedoColor = new Color(0.91f, 0.84f, 0.80f, 1.0f);
                            }
                            toonMat.RimEnabled = true;
                            toonMat.Rim = 0.09f;
                            toonMat.RimTint = 0.25f;
                            toonMat.EmissionEnabled = true;
                            toonMat.Emission = new Color(
                                toonMat.AlbedoColor.R * 0.32f,
                                toonMat.AlbedoColor.G * 0.28f,
                                toonMat.AlbedoColor.B * 0.28f,
                                1.0f);
                            toonMat.EmissionEnergyMultiplier = 0.14f;
                            if (outlineShader != null)
                            {
                                var outlineMat = new ShaderMaterial { Shader = outlineShader };
                                outlineMat.SetShaderParameter("outline_color", new Color(0.22f, 0.15f, 0.17f, 1.0f));
                                outlineMat.SetShaderParameter("outline_thickness", 0.0018f);
                                toonMat.NextPass = outlineMat;
                            }
                        }
                        else if (!includeOutline)
                        {
                            // Environment structures, cliffs, bridges, trees, bushes, and props:
                            // soft painterly Burley diffuse with warm alpine bounce and ZERO black outline NextPass.
                            toonMat.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.Burley;
                            toonMat.SpecularMode = BaseMaterial3D.SpecularModeEnum.Disabled;
                            toonMat.Roughness = 0.88f;
                            toonMat.RimEnabled = false;
                            toonMat.EmissionEnabled = true;
                            toonMat.Emission = new Color(0.12f, 0.11f, 0.09f, 1f);
                            toonMat.EmissionEnergyMultiplier = 0.05f;
                            toonMat.NextPass = null;
                        }
                        else
                        {
                            toonMat.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.Toon;
                            toonMat.SpecularMode = BaseMaterial3D.SpecularModeEnum.Disabled;
                            toonMat.Roughness = 0.92f;
                            toonMat.RimEnabled = true;
                            toonMat.Rim = 0.10f;
                            toonMat.RimTint = 0.25f;

                            // Subtle warm anime bounce light so clothing/hair shadows never look muddy grey/black
                            // while keeping white capelet/sleeves/stockings crisp in midday sun
                            toonMat.EmissionEnabled = true;
                            toonMat.Emission = kind == EntityKind.Mob
                                ? new Color(0.14f, 0.09f, 0.12f, 1f)
                                : new Color(0.10f, 0.09f, 0.12f, 1f);
                            toonMat.EmissionEnergyMultiplier = 0.08f;

                            bool skipDoubleSidedHairHull = isHair && toonMat.CullMode == BaseMaterial3D.CullModeEnum.Disabled;
                            if (outlineShader != null && !skipDoubleSidedHairHull)
                            {
                                var outlineMat = new ShaderMaterial { Shader = outlineShader };
                                outlineMat.SetShaderParameter(
                                    "outline_color",
                                    isHair ? new Color(0.28f, 0.20f, 0.18f, 1.0f) : new Color(0.20f, 0.15f, 0.21f, 1.0f));
                                outlineMat.SetShaderParameter("outline_thickness", isHair ? 0.0014f : 0.0020f);
                                toonMat.NextPass = outlineMat;
                            }
                            else
                            {
                                toonMat.NextPass = null;
                            }
                        }

                        meshInst.SetSurfaceOverrideMaterial(i, toonMat);
                    }
                }
            }

            foreach (Node child in node.GetChildren())
            {
                ApplyAnimeToonShadingRecursive(child, kind, outlineShader, hasModularHeadMesh, includeOutline);
            }
        }

        public void SetDisplayName(string text, Color? color = null)
        {
            DisplayName = text;
            if (_nameLabel != null && IsInstanceValid(_nameLabel))
            {
                // Keep overhead labels concise like Ragnarok Origin (strip verbose bracket prefixes)
                string cleanText = text;
                if (cleanText.StartsWith("[Bot] "))
                    cleanText = cleanText.Substring(6);
                else if (cleanText.StartsWith("[MVP Boss] "))
                    cleanText = "♛ " + cleanText.Substring(11);
                else if (cleanText.StartsWith("[Elite Mob] "))
                    cleanText = cleanText.Substring(12);
                else if (cleanText.StartsWith("[Field Mob] "))
                    cleanText = cleanText.Substring(12);
                else if (cleanText.StartsWith("[Mob] "))
                    cleanText = cleanText.Substring(6);

                _nameLabel.Text = cleanText;
                if (color.HasValue)
                    _nameLabel.Modulate = color.Value;
            }
            UpdateOverheadBarVisibility();
        }

        public void SetSelectedTarget(bool selected)
        {
            if (_isSelectedTarget == selected)
                return;
            _isSelectedTarget = selected;
            _animController.EnableStateAudio = selected;
            UpdateOverheadBarVisibility();
        }

        private void UpdateOverheadBarVisibility()
        {
            if (_body != null)
                return; // Procedural capsule tier keeps its own simple bar behavior

            bool isDamaged = _lastHealth >= 0f && _maxHealth > 0f && _lastHealth < _maxHealth - 0.5f;
            bool isMvp = DisplayName.Contains("MVP");
            // Authentic Ragnarok Origin rule: only show 3D overhead HP bar if damaged, targeted, or MVP boss!
            bool showHpBar = Alive && (_isSelectedTarget || isDamaged || isMvp);

            if (_hpBar != null && IsInstanceValid(_hpBar))
                _hpBar.Visible = showHpBar;
            if (_hpBarBg != null && IsInstanceValid(_hpBarBg))
                _hpBarBg.Visible = showHpBar;
            if (_nameLabel != null && IsInstanceValid(_nameLabel))
            {
                _nameLabel.Visible = Alive;
                _nameLabel.Position = showHpBar
                    ? new Vector3(0f, 2.15f, 0f)
                    : new Vector3(0f, 1.98f, 0f);
            }
        }

        /// <summary>
        /// The ONLY seam that chooses the visual node: ask the <see cref="AssetRegistry"/>
        /// autoload to resolve the type id, then instance the returned scene. If the autoload
        /// is not present (an isolated context with no scene tree), fall back to the same
        /// procedural primitive directly so the view is never null and never throws.
        /// </summary>
        private static Node3D BuildVisualRoot(EntityKind kind, string typeId)
        {
            AssetRegistry? registry = AssetRegistry.Instance;
            if (registry != null)
            {
                PackedScene scene = registry.Resolve(typeId, out _);
                if (scene.Instantiate() is Node3D node)
                    return node;
            }

            // No autoload, or a scene whose root is not a Node3D → procedural primitive.
            return EntityVisuals.CreateView(kind).Root;
        }

        /// <summary>
        /// Drive the rendered pose from an interpolated snapshot sample. This is the ONLY
        /// path that writes position/rotation — called each frame by the EntityManager.
        /// </summary>
        public void ApplyPose(Vector3 pos, float headingRadians)
        {
            if (!IsInstanceValid(_root))
                return;
            _root.Position = pos;
            // heading is an angle in the server XY plane; rotate about world Y.
            _root.Rotation = new Vector3(0f, -headingRadians, 0f);
        }

        public AnimationController Animation => _animController;

        /// <summary>
        /// Drive this frame's animation from the entity's velocity. Alive/attacking state is
        /// read from the cache kept up to date by <see cref="ApplyLife"/> — this method only
        /// needs the per-frame velocity, which lives with pose (interpolator), not life.
        /// <c>_isAttacking</c> is the server's target_id != 0 (EntityManager). Combat-mapped
        /// entries (F-174) read it as a stance (InCombat); the server sends no attack flag for
        /// remote entities yet (I-255). Legacy entries keep reading it as "attacking".
        /// </summary>
        public void UpdateAnimation(Vector3 velocity)
        {
            if (_animController.IsCombatMapped)
            {
                _animController.InCombat = _isAttacking;
                _animController.Update(Alive, velocity);
                return;
            }
            _animController.Update(Alive, velocity, _isAttacking);
        }

        /// <summary>Server GameEvent.Hit landed on this entity. Plays hit on combat-mapped entries only.</summary>
        public void NotifyHit()
        {
            if (_animController.IsCombatMapped)
                _animController.Hit();
        }

        /// <summary>Apply a life entity's VISUAL state (Player / Mob / NPC) — no pose here.</summary>
        public void ApplyLife(WorldLife e)
        {
            ApplyLifeState(e.isAlive, e.currentHealth, e.maxHealth, e.isAttacking, e.teamId);
        }

        /// <summary>
        /// Direct primitive life-state update used by both Colyseus (<see cref="ApplyLife"/>)
        /// and zero-allocation FlatBuffers <c>server-rs</c> entity deltas.
        /// </summary>
        public void ApplyLifeState(bool isAlive, float currentHealth, float maxHealth, bool isAttacking, string teamId = "")
        {
            bool wasAlive = Alive;
            Alive = isAlive;
            _isAttacking = isAttacking;
            if (maxHealth > 0f)
                _maxHealth = maxHealth;

            // "hit" edge: HP dropped since the last life update (and the entity was, and
            // still is, alive — death already plays its own sfx via AnimationController).
            if (_isSelectedTarget && _lastHealth >= 0f && isAlive && currentHealth < _lastHealth &&
                IsInstanceValid(_root) && _root.IsInsideTree() && _root.IsVisibleInTree())
            {
                AudioRegistry.Instance?.Play("sfx:hit", _root.GlobalPosition);
            }
            _lastHealth = currentHealth;

            if (_material != null && !string.IsNullOrEmpty(teamId))
                _material.AlbedoColor = TeamTint(teamId, _material.AlbedoColor);

            if (_hpBar != null && IsInstanceValid(_hpBar))
            {
                float frac = maxHealth > 0f ? Mathf.Clamp(currentHealth / maxHealth, 0f, 1f) : 0f;
                var s = _hpBar.Scale;
                _hpBar.Scale = new Vector3(Mathf.Max(0.001f, frac), s.Y, s.Z);
                if (_hpBarMaterial != null && _body != null)
                {
                    // green → red as hp drops on procedural capsules
                    _hpBarMaterial.AlbedoColor = new Color(1f - frac, frac, 0.2f);
                    _hpBar.Visible = Alive;
                }
            }

            UpdateOverheadBarVisibility();

            if (!Alive && _body != null)
                _body.Visible = false;
            else if (wasAlive && !Alive && _kind == EntityKind.Mob && _body == null && !_deathDissolve.IsActive)
                _deathDissolve.Start(_root, delaySec: 0.45f, durationSec: 1.05f, heightHint: EstimateMobHeight(_root));
            else if (!wasAlive && Alive && _deathDissolve.IsActive)
                _deathDissolve.Reset();
        }

        public void StepDeathDissolve(float dt)
        {
            if (_deathDissolve.IsActive)
                _deathDissolve.Step(dt);
        }

        public bool TryDetachDeathDissolve()
        {
            if (Alive || _kind != EntityKind.Mob || _body != null)
                return false;
            if (!_deathDissolve.IsActive && IsInstanceValid(_root))
                _deathDissolve.Start(_root, delaySec: 0.30f, durationSec: 0.95f, heightHint: EstimateMobHeight(_root));
            return _deathDissolve.DetachToSelfFree();
        }

        private static float EstimateMobHeight(Node3D root)
        {
            float maxY = 0f;
            foreach (Node n in root.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is MeshInstance3D mi && mi.Mesh != null &&
                    mi.Name != "DropShadow" && mi.Name != "OverheadHpBg" && mi.Name != "OverheadHpFill")
                {
                    maxY = Mathf.Max(maxY, mi.GetAabb().End.Y);
                }
            }
            return Mathf.Clamp(maxY > 0.25f ? maxY : 1.2f, 0.35f, 4.5f);
        }

        private static bool IsInstanceValid(GodotObject o) => GodotObject.IsInstanceValid(o);

        private static Color TeamTint(string teamId, Color fallback) => teamId switch
        {
            "player" or "players" or "allies" => new Color(0.3f, 0.6f, 1f),
            "enemy" or "enemies" or "mobs" or "monster" => new Color(1f, 0.4f, 0.3f),
            "npc" or "neutral" => new Color(0.4f, 1f, 0.5f),
            _ => fallback,
        };
    }
}
