using System;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.UI.Widgets;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// F-381 probe (ATLAS_VERIFY_MODULAR_OUTFIT=1 or --verify-modular-outfit), run by VerticalSliceRoot.
    /// Stage 1: equips the pulled female-elf pilot parts through <see cref="WardrobeModal.AttachEquipmentToAvatar"/> and
    /// asserts resolution, rebind parity, body masks, toon shading, hair springs and hand sockets over real run/attack frames.
    /// Stage 2 (windowed runs only): idle/walk/run/attack x front/3-4/side/back contact sheets in ATLAS_RENDER_MODULAR_OUTFIT
    /// (default /tmp/elf-w2c-verify). Prints one "MODULAR_OUTFIT_VERIFY RESULT: PASS|FAIL" line and quits 0/1.
    /// </summary>
    public sealed partial class ModularOutfitVerify : Node
    {
        public const string CmdlineFlag = "--verify-modular-outfit";
        private const string Tag = "[ModularOutfitVerify]";
        private const string HairId = "hair_elf_glaze_bob"; // manifest-backed; the long-wave pilot hair is not on disk
        private const string BobHairId = "hair_elf_glaze_bob";
        private const int MinHemLinks = 6;
        private const float MinHemDeflectionM = 0.01f;
        private const string ScoutId = "arm_elf_hearthbloom_scout";
        private const string VanguardId = "arm_elf_silvercrest_vanguard";
        private const string GlazeSingerId = "arm_elf_glaze_singer";
        private const string CapeletId = "acc_elf_silvercrest_capelet";
        private const string CapeletManifestId = "acc:elf_silvercrest_capelet";
        private const string CapeletCachePath = "res://studio-cache/acc_elf_silvercrest_capelet.glb";
        private int _skipped;
        private const string Eyebrow01 = "res://assets/characters/face/eyebrow_01_soft_arch.png";
        private const string Eyebrow03 = "res://assets/characters/face/eyebrow_03_confident.png";
        private const int MaxHemBones = 12;
        private static readonly Color SkyBlue = new(0.25f, 0.60f, 0.85f, 1.0f);
        private static readonly Color RubyRed = new(0.80f, 0.20f, 0.25f, 1.0f);
        private const int ExpectedCapeBones = 6;
        private const int ExpectedHairBones = 12;
        private const float SocketToleranceM = 0.001f;
        private static readonly string[] Views = { "front", "three_quarter", "side", "back" };
        private static readonly float[] ViewYawDeg = { 0f, 45f, 90f, 180f };
        private static readonly (string clip, double t)[] Poses = { ("idle", 0.5), ("walk", 0.25), ("run", 0.17), ("attack", 0.4) };

        private int _failures;
        private readonly Dictionary<string, string> _metrics = new();
        private SubViewport _vp = null!;
        private Node3D _avatar = null!;
        private Node3D _model = null!;
        private Skeleton3D _master = null!;
        private AnimationPlayer _player = null!;
        private Camera3D _camera = null!;
        private Vector3 _forward = Vector3.Back;
        private float _height = 1.6f;
        private int _headBone = -1;

        private BoneAttachment3D? _hairAttachment;
        private bool _sampleStepLag;
        private float _maxStepLagM;

        public static bool Requested() =>
            SelfTestRequested() || CandidateRequested() ||
            OS.GetEnvironment("ATLAS_VERIFY_MODULAR_OUTFIT") == "1" ||
            Array.IndexOf(OS.GetCmdlineArgs(), CmdlineFlag) >= 0 ||
            Array.IndexOf(OS.GetCmdlineUserArgs(), CmdlineFlag) >= 0;

        public override async void _Ready()
        {
            ProcessPriority = 200;
            Engine.MaxFps = 60;
            _candidate = SelfTestRequested() || CandidateRequested();
            // Real promotion of anim:humanoid_f_v1 is held, so the probe checks the pack against a scratch manifest entry.
            if (OS.GetEnvironment(HumanoidAnimPack.TestManifestEnv) == "")
            {
                string manifest = ProjectSettings.GlobalizePath("user://f381_anim_manifest.json");
                HumanoidAnimPack.WriteTestManifest(manifest, HumanoidAnimPack.LibraryPath, HumanoidAnimPack.LibrarySha);
                OS.SetEnvironment(HumanoidAnimPack.TestManifestEnv, manifest);
            }
            GD.Print($"{Tag} BEGIN");
            try
            {
                await RunAll();
            }
            catch (Exception ex)
            {
                _cause = CauseException;
                Report($"no exception escaped the probe ({ex.GetType().Name}: {ex.Message})", false);
            }
            Engine.TimeScale = 1.0;
            var parts = new List<string>();
            foreach (KeyValuePair<string, string> kv in _metrics)
                parts.Add($"{kv.Key}={kv.Value}");
            GD.Print($"{Tag} METRICS {string.Join(" ", parts)}");
            if (_candidate)
            {
                GD.Print($"{Tag} RED_CAUSES [{string.Join(",", _redCauses.Keys)}]");
                foreach (KeyValuePair<string, int> kv in _redCauses)
                    GD.Print($"{Tag} RED_CAUSE {kv.Key} failures={kv.Value}");
            }
            bool pass = _failures == 0;
            GD.Print(pass ? $"{Tag} MODULAR_OUTFIT_VERIFY RESULT: PASS{(_skipped > 0 ? $" ({_skipped} skipped, see SKIP lines)" : "")}" : $"{Tag} MODULAR_OUTFIT_VERIFY RESULT: FAIL ({_failures} case(s))");
            GetTree().Quit(pass ? 0 : 1);
        }

        // Connected after the assembler's skeleton_updated handler (which steps the springs): the hair attachment must already
        // sit on this frame's modified head pose, which is readable only inside skeleton_updated.
        private void SampleStepLag()
        {
            if (!_sampleStepLag || _hairAttachment == null || !IsInstanceValid(_hairAttachment))
                return;
            Vector3 head = (_master.GlobalTransform * _master.GetBoneGlobalPose(_headBone)).Origin;
            _maxStepLagM = Mathf.Max(_maxStepLagM, _hairAttachment.GlobalTransform.Origin.DistanceTo(head));
        }

        private async Task RunAll()
        {
            if (SelfTestRequested())
            {
                await RunSelfTest();
                return;
            }
            if (_candidate)
            {
                await RunCandidate();
                return;
            }
            CheckResolution();
            if (!BuildStage())
                return;
            int boneCount = _master.GetBoneCount();
            Metric("master_bones", boneCount.ToString());
            Report("base model is toon shaded", CountRawMaterials(_model, out _) == 0);

            WardrobeModal.AttachEquipmentToAvatar(_avatar, HairId);
            WardrobeModal.AttachEquipmentToAvatar(_avatar, ScoutId);
            ModularAvatarAssembler? assembler = _avatar.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName);
            if (!Report("assembler mounted hair + Hearthbloom Scout", assembler != null &&
                    assembler.GetSlotRoot("hair") != null && assembler.GetSlotRoot("armor") != null))
                return;
            await NextFrames(2);
            CheckMountedPart(assembler!, "hair", HairId);
            CheckMountedPart(assembler!, "armor", "scout");
            CheckRebindParity("scout", "outfit:elf_f_hearthbloom_scout", "res://studio-cache/elf_f_hearthbloom_scout.glb");
            CheckMasks(assembler!, "scout", hidden: AllRegions);

            _hairAttachment = assembler!.GetSlotRoot("hair") as BoneAttachment3D;
            SecondarySpringPhysics? springs = assembler.GetSlotSprings("hair");
            Metric("hair_spring_links", (springs?.ActiveLinkCount ?? 0).ToString());
            Report($"hair springs drive all {ExpectedHairBones} sec_hair_* bones (got {springs?.ActiveLinkCount ?? 0})",
                springs?.ActiveLinkCount == ExpectedHairBones && CountSecBones() == ExpectedHairBones);
            await HairSwapCheck(assembler);

            BoneAttachment3D? weaponSocket = EquipWeapon(out Node3D? weapon);
            BoneAttachment3D shieldSocket = MountShield(out Node3D shield);
            await MotionCheck("run", 1.2, 3.5f, weaponSocket, weapon, shieldSocket, shield, hemCheck: assembler);
            await MotionCheck("attack", 1.2, 0f, weaponSocket, weapon, shieldSocket, shield);

            // F-402 W1B: Mount & verify capelet on Spine
            if (CapeletAvailable())
            {
                WardrobeModal.AttachEquipmentToAvatar(_avatar, CapeletId);
                await NextFrames(2);
                Node3D? capeletSlot = assembler.GetSlotRoot("accessory");
                Skeleton3D? capeletSkel = capeletSlot != null ? FindFirst<Skeleton3D>(capeletSlot) : null;
                int capeBones = CountCapeBones(capeletSkel);
                Metric("capelet_cape_bones", capeBones.ToString());
                Report($"capelet mounts on accessory slot with {ExpectedCapeBones} cape bones (found {capeBones})",
                    capeletSlot != null && capeBones == ExpectedCapeBones);
            }
            else
            {
                Skip($"capelet mount: {CapeletManifestId} has no manifest entry and {CapeletCachePath} is not on disk");
            }

            // F-402 W1B: Verify cel_character_face.gdshader is active on "Face" material
            bool faceShaderActive = VerifyFaceShaderActive(_model);
            Report("cel_character_face.gdshader active on Face material", faceShaderActive);

            if (CanCapture)
            {
                AimCamera(0f, face: true);
                _player.Play("idle");
                _player.Seek(0.5, true);
                await NextFrames(3);

                // H4b: one freeze across every capture, so idle breathing between captures never inflates the deltas.
                Engine.TimeScale = 0.0;
                try
                {
                    CharacterCustomization.SetEyeColor(_avatar, SkyBlue);
                    Image faceSkyBlue = await CaptureFaceCrop();
                    int repeatDelta = ComputePixelDelta(faceSkyBlue, await CaptureFaceCrop());
                    Metric("frozen_repeat_pixel_delta", repeatDelta.ToString());
                    Report($"frozen repeat face capture is pixel-identical (delta {repeatDelta} == 0)", repeatDelta == 0);
                    CharacterCustomization.SetEyeColor(_avatar, SkyBlue, RubyRed);
                    Image faceHetero = await CaptureFaceCrop();
                    int eyeDelta = ComputePixelDelta(faceSkyBlue, faceHetero);
                    Metric("eye_color_pixel_delta", eyeDelta.ToString());
                    Report($"heterochromia Sky Blue vs Ruby Red produces non-zero face pixel delta ({eyeDelta} > 0)", eyeDelta > 0);

                    CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(Eyebrow01));
                    Image faceBrow01 = await CaptureFaceCrop();
                    CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(Eyebrow03));
                    Image faceBrow03 = await CaptureFaceCrop();
                    int browDelta = ComputePixelDelta(faceBrow01, faceBrow03);
                    Metric("eyebrow_pixel_delta", browDelta.ToString());
                    Report($"eyebrow_01 vs eyebrow_03 produces non-zero face pixel delta ({browDelta} > 0)", browDelta > 0);
                }
                finally
                {
                    Engine.TimeScale = 1.0;
                }

                // F-402 W1B: Save labeled face+capelet+outfit contact sheet
                string? w1bSheetPath = OS.GetEnvironment("ATLAS_W1B_CONTACT_SHEET");
                if (string.IsNullOrEmpty(w1bSheetPath))
                    w1bSheetPath = "/Users/pasitnusso/OpenBot/Shared/reviews/atlas-world-svc/whole-body-pilot/wave1b-godot-contact-sheet.png";
                await RenderW1BContactSheet(w1bSheetPath);
            }
            else
            {
                Skip("face pixel deltas and the W1B contact sheet: the headless display server draws no frames");
            }

            WardrobeModal.AttachEquipmentToAvatar(_avatar, VanguardId);
            await NextFrames(2);
            Report("swap leaves exactly one armor slot node",
                CountChildrenNamed(_master, ModularAvatarAssembler.SlotNodePrefix + "armor") == 1);
            CheckMountedPart(assembler, "armor", "vanguard");
            CheckRebindParity("vanguard", "outfit:elf_f_silvercrest_vanguard", "res://studio-cache/elf_f_silvercrest_vanguard.glb");
            CheckMasks(assembler, "vanguard", hidden: AllRegions);
            await MotionCheck("attack_vanguard", 1.2, 0f, weaponSocket, weapon, shieldSocket, shield, clip: "attack");

            WardrobeModal.AttachEquipmentToAvatar(_avatar, GlazeSingerId);
            await NextFrames(2);
            Report("glaze singer swap leaves exactly one armor slot node",
                CountChildrenNamed(_master, ModularAvatarAssembler.SlotNodePrefix + "armor") == 1);
            CheckMountedPart(assembler, "armor", "glaze_singer");
            CheckRebindParity("glaze_singer", "outfit:elf_f_glaze_singer", "res://studio-cache/elf_f_glaze_singer.glb");
            CheckMasks(assembler, "glaze_singer", hidden: AllRegions);
            Node3D? glazeRoot = assembler.GetSlotRoot("armor");
            int glazeHem = HemBones(glazeRoot != null ? FindFirst<Skeleton3D>(glazeRoot) : null).Count;
            Metric("glaze_singer_sec_hem_bones", glazeHem.ToString());
            Report($"glaze_singer: sec_hem_* bones present (1..{MaxHemBones}, got {glazeHem})", glazeHem >= 1 && glazeHem <= MaxHemBones);
            Report("glaze_singer: Face material uses cel_character_face.gdshader", glazeRoot != null && VerifyFaceShaderActive(glazeRoot));
            await MotionCheck("run_glaze_singer", 1.2, 3.5f, weaponSocket, weapon, shieldSocket, shield, clip: "run", hemCheck: assembler, expectHem: true);

            string? wave2SheetPath = OS.GetEnvironment("ATLAS_WAVE2_CONTACT_SHEET");
            if (string.IsNullOrEmpty(wave2SheetPath))
                wave2SheetPath = "/Users/pasitnusso/OpenBot/Shared/reviews/atlas-world-svc/whole-body-pilot/wave2-hero-godot-contact-sheet.png";
            if (CanCapture)
                await RenderWave2HeroSheet(assembler, weapon, shield, wave2SheetPath);
            else
                Skip("wave 2 hero sheet: the headless display server draws no frames");

            if (OutputDir() is { } dir)
            {
                await RenderSheet(dir, "w2c_silvercrest_vanguard.png", Poses);
                WardrobeModal.AttachEquipmentToAvatar(_avatar, ScoutId);
                await NextFrames(2);
                await RenderSheet(dir, "w2c_hearthbloom_scout.png", Poses);
            }

            assembler.Unequip("armor");
            await NextFrames(2);
            Report("unequip frees the armor slot", assembler.GetSlotRoot("armor") == null &&
                CountChildrenNamed(_master, ModularAvatarAssembler.SlotNodePrefix + "armor") == 0);
            CheckMasks(assembler, "unequipped", hidden: Array.Empty<string>());
            if (OutputDir() is { } baseDir)
                await RenderSheet(baseDir, "w2c_base_unequipped.png", new[] { ("idle", 0.5) });
            Report($"master skeleton bone count unchanged ({boneCount} -> {_master.GetBoneCount()})", _master.GetBoneCount() == boneCount);
        }

        private static string[] AllRegions => new[] { "BodyTorsoMesh", "BodyArmsMesh", "BodyLegsMesh", "BodyHandsMesh", "BodyFeetMesh", "FaceMesh" };

        private async Task HairSwapCheck(ModularAvatarAssembler assembler)
        {
            foreach (string id in new[] { BobHairId, HairId })
            {
                Node3D? before = assembler.GetSlotRoot("hair");
                WardrobeModal.AttachEquipmentToAvatar(_avatar, id);
                await NextFrames(2);
                Node3D? after = assembler.GetSlotRoot("hair");
                int links = assembler.GetSlotSprings("hair")?.ActiveLinkCount ?? 0;
                Metric($"{id}_spring_links", links.ToString());
                Report($"hair swap to {id}: new slot root, exactly one hair slot node, springs active ({links} links)",
                    after is BoneAttachment3D && after != before && links > 0 &&
                    CountChildrenNamed(_master, ModularAvatarAssembler.SlotNodePrefix + "hair") == 1);
                CheckMountedPart(assembler, "hair", id);
            }
            _hairAttachment = assembler.GetSlotRoot("hair") as BoneAttachment3D;
        }

        private void CheckResolution()
        {
            string fixture = "user://f381_fixture_manifest.json";
            using (FileAccess? f = FileAccess.Open(fixture, FileAccess.ModeFlags.Write))
            {
                f?.StoreString("{\"version\":2,\"entries\":{" +
                    "\"outfit:elf_f_silvercrest_vanguard\":{\"scene\":\"res://studio-cache/a76587e383e099c96db2d6d40e59bfbb6883d54a2dc162e4d368c2d933aea03e.glb\",\"kind\":\"wholeBodyOutfit\",\"tier\":\"bespoke\"}," +
                    "\"outfit:gone\":{\"scene\":\"res://studio-cache/f381_missing.glb\",\"kind\":\"wholeBodyOutfit\",\"tier\":\"bespoke\"}}}");
            }
            var reg = new AssetRegistry();
            try
            {
                reg.LoadManifest(fixture);
                PackedScene? hit = WardrobeModal.ResolvePart("outfit:elf_f_silvercrest_vanguard", "res://nowhere.glb", out string src, reg);
                Report($"registered id resolves through the manifest (source={src})",
                    hit != null && src == "outfit:elf_f_silvercrest_vanguard" && hit.ResourcePath.EndsWith("a76587e383e099c96db2d6d40e59bfbb6883d54a2dc162e4d368c2d933aea03e.glb", StringComparison.Ordinal));
                PackedScene? gone = WardrobeModal.ResolvePart("outfit:gone", WardrobeModal.PilotBaseScenePath, out string goneSrc, reg);
                Report("registered id with an unloadable scene yields null (no capsule, no pilot fallback)", gone == null && goneSrc == "outfit:gone");
                PackedScene? pilot = WardrobeModal.ResolvePart("outfit:unregistered", "res://studio-cache/65f11b5c6404660730f3a573950f8656acc37527ef95a4d082f5af8bf76931ce.glb", out string pilotSrc, reg);
                Report("unregistered id falls back to the pilot cache path", pilot != null && pilotSrc.StartsWith("res://studio-cache/", StringComparison.Ordinal));
            }
            finally
            {
                reg.Free();
                DirAccess.RemoveAbsolute(ProjectSettings.GlobalizePath(fixture));
            }
        }

        private bool BuildStage(bool candidate = false)
        {
            PackedScene? baseScene = WardrobeModal.ResolveBaseScene(out string source);
            Metric("base_source", source);
            if (!Report($"base resolves to the modular elf, not the knight (source={source})",
                    baseScene != null && source != WardrobeModal.FallbackBaseScenePath))
                return false;

            _vp = new SubViewport { Size = new Vector2I(512, 576), OwnWorld3D = true, RenderTargetUpdateMode = SubViewport.UpdateMode.Always };
            AddChild(_vp);
            var env = new Godot.Environment
            {
                BackgroundMode = Godot.Environment.BGMode.Color,
                BackgroundColor = new Color(0.36f, 0.39f, 0.43f),
                AmbientLightSource = Godot.Environment.AmbientSource.Color,
                AmbientLightColor = new Color(0.85f, 0.85f, 0.9f),
                AmbientLightEnergy = 0.4f,
            };
            _vp.AddChild(new WorldEnvironment { Environment = env });
            var sun = new DirectionalLight3D { LightEnergy = 0.8f };
            _vp.AddChild(sun);
            sun.RotationDegrees = new Vector3(-50f, 30f, 0f);
            _camera = new Camera3D { Projection = Camera3D.ProjectionType.Orthogonal, Current = true };
            _vp.AddChild(_camera);

            _avatar = new Node3D { Name = "ElfAvatar" };
            _vp.AddChild(_avatar);
            _model = baseScene!.Instantiate<Node3D>();
            _model.Name = WardrobeModal.PreviewModelName;
            _avatar.AddChild(_model);
            EntityView.ApplyAnimeToonShading(_model, EntityKind.Player);

            Skeleton3D? master = FindFirst<Skeleton3D>(_model);
            AnimationPlayer? player = FindFirst<AnimationPlayer>(_model);
            int regions = 0;
            foreach (string n in ModularAvatarAssembler.BodyRegionMeshNames)
            {
                if (master?.FindChild(n, true, false) != null)
                    regions++;
            }
            if (!Report($"base has a Skeleton3D, an AnimationPlayer and {AllRegions.Length} body/face regions (found {regions})",
                    master != null && player != null && regions >= ModularAvatarAssembler.BodyRegionMeshNames.Count))
                return false;
            _master = master!;
            _player = player!;
            // Candidate mode never plays the base GLB's baked clips: the driver must supply every played clip from the .res.
            foreach (string clip in candidate ? Array.Empty<string>() : new[] { "idle", "walk", "run", "attack" })
            {
                if (!Report($"base has clip '{clip}'", _player.HasAnimation(clip)))
                    return false;
                if (clip != "attack")
                    _player.GetAnimation(clip).LoopMode = Animation.LoopModeEnum.Linear;
            }
            _headBone = _master.FindBone("Head");
            int front = _master.FindBone("headfront");
            if (_headBone >= 0 && front >= 0)
            {
                Vector3 d = _master.GetBoneGlobalRest(front).Origin - _master.GetBoneGlobalRest(_headBone).Origin;
                d.Y = 0f;
                if (d.LengthSquared() > 1e-6f)
                    _forward = (_master.GlobalTransform.Basis * d).Normalized();
            }
            if (_headBone >= 0)
                _height = (_master.GlobalTransform * _master.GetBoneGlobalRest(_headBone)).Origin.Y + 0.2f;
            Metric("avatar_height_m", _height.ToString("F2"));
            if (!candidate)
                _player.Play("idle");
            return Report("Head bone present", _headBone >= 0);
        }

        private void CheckMountedPart(ModularAvatarAssembler assembler, string slot, string label)
        {
            Node3D? root = assembler.GetSlotRoot(slot);
            var meshes = new List<MeshInstance3D>();
            if (root != null)
                CollectMeshes(root, meshes);
            int outline = 0;
            var bare = new List<string>();
            int raw = root == null ? -1 : CountRawMaterials(root, out outline, bare);
            Metric($"{label}_meshes", meshes.Count.ToString());
            Metric($"{label}_raw_std_materials", raw.ToString());
            Report($"{label}: mesh mounted with toon materials (meshes={meshes.Count}, raw StandardMaterial3D={raw})",
                meshes.Count > 0 && raw == 0);
            int doubleSidedHair = root == null ? 0 : CountDoubleSidedHair(root);
            Metric($"{label}_outline_surfaces", outline.ToString());
            // EntityView skips the outline hull on double-sided hair (it would shell the strands), so those surfaces are exempt.
            Report($"{label}: outline ShaderMaterial on every surface but double-sided hair (outlined={outline}, double-sided hair={doubleSidedHair}, no outline=[{string.Join(",", bare)}])",
                root != null && outline + doubleSidedHair > 0 && outline + doubleSidedHair >= SurfaceCount(root));
        }

        private void CheckRebindParity(string label, string manifestId, string pilotPath)
        {
            PackedScene? scene = WardrobeModal.ResolvePart(manifestId, pilotPath, out _);
            if (scene?.Instantiate() is not Node3D part)
            {
                Report($"{label}: part scene instances for parity", false);
                return;
            }
            try
            {
                Skeleton3D? partSkel = FindFirst<Skeleton3D>(part);
                var meshes = new List<MeshInstance3D>();
                CollectMeshes(part, meshes);
                float maxMm = 0f, maxRad = 0f;
                int binds = 0;
                foreach (MeshInstance3D m in meshes)
                {
                    if (m.Skin == null || partSkel == null)
                        continue;
                    for (int i = 0; i < m.Skin.GetBindCount(); i++)
                    {
                        string name = m.Skin.GetBindName(i);
                        if (name.StartsWith("sec_", StringComparison.OrdinalIgnoreCase))
                            continue;
                        int pb = partSkel.FindBone(name), mb = _master.FindBone(name);
                        if (pb < 0 || mb < 0)
                        {
                            maxMm = float.PositiveInfinity;
                            continue;
                        }
                        Transform3D a = partSkel.GetBoneGlobalRest(pb), b = _master.GetBoneGlobalRest(mb);
                        maxMm = Mathf.Max(maxMm, a.Origin.DistanceTo(b.Origin) * 1000f);
                        maxRad = Mathf.Max(maxRad, a.Basis.GetRotationQuaternion().AngleTo(b.Basis.GetRotationQuaternion()));
                        binds++;
                    }
                }
                Metric($"{label}_rebind_max_mm", maxMm.ToString("F4"));
                Metric($"{label}_rebind_max_rad", maxRad.ToString("F5"));
                Report($"{label}: rebind parity over {binds} binds pos={maxMm:F4}mm (<=1) rot={maxRad:F5}rad (<={ModularAvatarAssembler.RestParityToleranceRad})",
                    binds > 0 && maxMm <= 1f && maxRad <= ModularAvatarAssembler.RestParityToleranceRad);
            }
            finally
            {
                part.Free();
            }
        }

        private void CheckMasks(ModularAvatarAssembler assembler, string label, string[] hidden)
        {
            var wrong = new List<string>();
            foreach (string region in ModularAvatarAssembler.BodyRegionMeshNames)
            {
                bool shouldHide = Array.IndexOf(hidden, region) >= 0;
                if (_master.FindChild(region, true, false) is not Node3D node || node.Visible == shouldHide)
                    wrong.Add(region);
            }
            Report($"{label}: body masks hide [{string.Join(",", hidden)}] only{(wrong.Count > 0 ? $" (wrong: {string.Join(",", wrong)})" : "")}",
                wrong.Count == 0);
        }

        private BoneAttachment3D? EquipWeapon(out Node3D? weapon)
        {
            var socket = new WeaponSocket(_model);
            weapon = socket.EquipByKey("kk_sword_a");
            Report($"sword mounts on '{socket.Attachment?.BoneName}'", weapon != null && socket.Attachment?.BoneName == "prop_weapon_r");
            return socket.Attachment;
        }

        private BoneAttachment3D MountShield(out Node3D shield)
        {
            var socket = new BoneAttachment3D { Name = "probe_shield_l", BoneName = "prop_shield_l" };
            _master.AddChild(socket);
            var mesh = new MeshInstance3D
            {
                Name = "probe_shield",
                Mesh = new CylinderMesh { TopRadius = 0.16f, BottomRadius = 0.16f, Height = 0.03f },
                MaterialOverride = new StandardMaterial3D { AlbedoColor = new Color(0.55f, 0.35f, 0.15f), DiffuseMode = BaseMaterial3D.DiffuseModeEnum.Toon },
            };
            socket.AddChild(mesh);
            mesh.RotationDegrees = new Vector3(90f, 0f, 0f);
            shield = mesh;
            Report("shield socket bone prop_shield_l exists", _master.FindBone("prop_shield_l") >= 0);
            return socket;
        }

        private async Task MotionCheck(string label, double seconds, float speed, BoneAttachment3D? weaponSocket, Node3D? weapon,
            BoneAttachment3D shieldSocket, Node3D shield, string? clip = null, ModularAvatarAssembler? hemCheck = null, bool expectHem = false)
        {
            clip ??= label;
            Skeleton3D? hemSkel = hemCheck?.GetSlotRoot("armor") is { } armor ? FindFirst<Skeleton3D>(armor) : null;
            List<(int bone, int anchor)> hem = HemBones(hemSkel);
            var hemStats = new HemStats();
            Skeleton3D? hairSkel = _hairAttachment != null ? FindFirst<Skeleton3D>(_hairAttachment) : null;
            var sec = new List<int>();
            if (hairSkel != null)
            {
                for (int i = 0; i < hairSkel.GetBoneCount(); i++)
                {
                    if (hairSkel.GetBoneName(i).StartsWith("sec_hair_", StringComparison.OrdinalIgnoreCase))
                        sec.Add(i);
                }
            }
            Vector3 start = _avatar.Position;
            _player.Play(clip);
            _player.Seek(0.0, true);
            _maxStepLagM = 0f;
            _sampleStepLag = true;
            _master.SkeletonUpdated += SampleStepLag;
            float maxSway = 0f, maxSocketErr = 0f, maxHairDetach = 0f;
            int nonFinite = 0, frames = 0;
            Vector3? handMin = null, handMax = null;
            bool socketsAttached = true;
            ulong t0 = Time.GetTicksMsec();
            while (Time.GetTicksMsec() - t0 < seconds * 1000.0)
            {
                double dt = GetProcessDeltaTime();
                if (speed > 0f)
                    _avatar.Position += _forward * speed * (float)dt;
                await NextFrames(1);
                frames++;
                Transform3D masterWorld = _master.GlobalTransform;
                if (hairSkel != null)
                {
                    Transform3D hairWorld = hairSkel.GlobalTransform;
                    foreach (int b in sec)
                    {
                        Transform3D pose = hairSkel.GetBoneGlobalPose(b);
                        if (!IsFinite(pose))
                        {
                            nonFinite++;
                            continue;
                        }
                        maxSway = Mathf.Max(maxSway, (hairWorld * pose.Origin).DistanceTo(hairWorld * hairSkel.GetBoneGlobalRest(b).Origin));
                    }
                    Vector3 head = (masterWorld * _master.GetBoneGlobalPose(_headBone)).Origin;
                    maxHairDetach = Mathf.Max(maxHairDetach, _hairAttachment!.GlobalTransform.Origin.DistanceTo(head));
                }
                if (hemSkel != null)
                    SampleHem(hemSkel, hem, masterWorld, hemCheck!.GetSlotSprings("armor")?.CurrentBodyScale ?? 1f, hemStats);
                foreach (BoneAttachment3D? socket in new[] { weaponSocket, shieldSocket })
                {
                    if (socket == null)
                        continue;
                    Vector3 bone = (masterWorld * _master.GetBoneGlobalPose(_master.FindBone(socket.BoneName))).Origin;
                    maxSocketErr = Mathf.Max(maxSocketErr, socket.GlobalTransform.Origin.DistanceTo(bone));
                    if (socket == weaponSocket)
                    {
                        handMin = handMin is { } mn ? mn.Min(bone - masterWorld.Origin) : bone - masterWorld.Origin;
                        handMax = handMax is { } mx ? mx.Max(bone - masterWorld.Origin) : bone - masterWorld.Origin;
                    }
                }
                socketsAttached &= weapon != null && IsInstanceValid(weapon) && weapon.GetParent() == weaponSocket &&
                    IsInstanceValid(shield) && shield.GetParent() == shieldSocket;
            }
            _sampleStepLag = false;
            _master.SkeletonUpdated -= SampleStepLag;
            _avatar.Position = start;
            float handTravel = handMin is { } lo && handMax is { } hi ? (hi - lo).Length() : 0f;

            Metric($"{label}_frames", frames.ToString());
            Metric($"{label}_hair_sway_max_m", maxSway.ToString("F4"));
            Metric($"{label}_hair_nonfinite", nonFinite.ToString());
            Metric($"{label}_hair_step_lag_mm", (_maxStepLagM * 1000f).ToString("F3"));
            Metric($"{label}_hair_detach_mm", (maxHairDetach * 1000f).ToString("F3"));
            Metric($"{label}_socket_err_mm", (maxSocketErr * 1000f).ToString("F3"));
            Metric($"{label}_hand_travel_m", handTravel.ToString("F3"));
            Report($"{label}: {frames} frames sampled", frames >= 30);
            Report($"{label}: 0 NaN/Inf hair bone transforms (got {nonFinite})", nonFinite == 0);
            Report($"{label}: hair sway {maxSway:F4}m in (0.005, 0.35)", maxSway > 0.005f && maxSway < 0.35f);
            Report($"{label}: hair attachment on this frame's head pose at spring step (lag {_maxStepLagM * 1000f:F3}mm <= 1)",
                hairSkel != null && _maxStepLagM <= SocketToleranceM);
            Report($"{label}: hair stays on the head (detach {maxHairDetach * 1000f:F3}mm <= 1)", hairSkel != null && maxHairDetach <= SocketToleranceM);
            Report($"{label}: weapon/shield sockets track their bones (err {maxSocketErr * 1000f:F3}mm <= 1)", maxSocketErr <= SocketToleranceM);
            Report($"{label}: weapon/shield stay parented to their sockets", socketsAttached);
            if (clip == "attack")
                Report($"{label}: right hand animates (travel {handTravel:F3}m > 0.05)", handTravel > 0.05f);
            if (hemCheck == null)
                return;
            int hemLinks = hemCheck.GetSlotSprings("armor")?.ActiveLinkCount ?? 0;
            Metric($"{label}_hem_links", hemLinks.ToString());
            Metric($"{label}_hem_max_deflection_m", hemStats.MaxDeflection.ToString("F4"));
            Metric($"{label}_hem_min_leg_clearance_m", hemStats.MinClearance.ToString("F4"));
            Metric($"{label}_hem_clearance_samples", hemStats.ClearanceSamples.ToString());
            Metric($"{label}_hem_nonfinite", hemStats.NonFinite.ToString());
            Metric($"{label}_outfit_core_pose_max_mm", (hemStats.CorePoseMaxM * 1000f).ToString("F3"));
            // Wave 1A pilots carry no sec_hem_* bones; an outfit that expects them fails every hem assertion when none are found.
            if (hem.Count > 0 || expectHem)
            {
                Report($"{label}: armor springs drive >= {MinHemLinks} coat-tail links (links={hemLinks}, sec_hem bones={hem.Count})",
                    hemLinks >= MinHemLinks && hem.Count >= MinHemLinks);
                Report($"{label}: 0 NaN/Inf coat-tail bone transforms (got {hemStats.NonFinite})", hemSkel != null && hemStats.NonFinite == 0);
                Report($"{label}: armor core bones follow the master pose (max {hemStats.CorePoseMaxM * 1000f:F3}mm <= 1)",
                    hemSkel != null && hemStats.CorePoseMaxM <= SocketToleranceM);
                Report($"{label}: coat-tails deflect from rest ({hemStats.MaxDeflection:F4}m > {MinHemDeflectionM})", hemStats.MaxDeflection > MinHemDeflectionM);
                Report($"{label}: 0 coat-tail leg clip (min thigh-capsule clearance {hemStats.MinClearance:F4}m >= 0 over {hemStats.ClearanceSamples} samples)",
                    hemStats.ClearanceSamples > 0 && hemStats.MinClearance >= 0f);
            }
        }

        private sealed class HemStats
        {
            public float MaxDeflection, MinClearance = float.PositiveInfinity, CorePoseMaxM;
            public int ClearanceSamples, NonFinite;
        }

        private static bool IsFinite(Transform3D xf) =>
            xf.Origin.IsFinite() && xf.Basis.X.IsFinite() && xf.Basis.Y.IsFinite() && xf.Basis.Z.IsFinite();

        /// <summary>sec_hem_* bones with their nearest non-sec ancestor, whose pose carries the bone rigidly when springs rest.</summary>
        private static List<(int bone, int anchor)> HemBones(Skeleton3D? skel)
        {
            var hem = new List<(int, int)>();
            for (int i = 0; skel != null && i < skel.GetBoneCount(); i++)
            {
                if (!skel.GetBoneName(i).StartsWith("sec_hem_", StringComparison.OrdinalIgnoreCase))
                    continue;
                int anchor = skel.GetBoneParent(i);
                while (anchor >= 0 && skel.GetBoneName(anchor).StartsWith("sec_", StringComparison.OrdinalIgnoreCase))
                    anchor = skel.GetBoneParent(anchor);
                if (anchor >= 0)
                    hem.Add((i, anchor));
            }
            return hem;
        }

        private void SampleHem(Skeleton3D skel, List<(int bone, int anchor)> hem, Transform3D masterWorld, float bodyScale, HemStats stats)
        {
            Transform3D world = skel.GlobalTransform;
            for (int b = 0; b < skel.GetBoneCount(); b++)
            {
                string name = skel.GetBoneName(b);
                if (name.StartsWith("sec_", StringComparison.OrdinalIgnoreCase))
                    continue;
                int m = _master.FindBone(name);
                float d = m < 0 ? float.PositiveInfinity : (world * skel.GetBoneGlobalPose(b).Origin).DistanceTo(masterWorld * _master.GetBoneGlobalPose(m).Origin);
                if (!(d <= stats.CorePoseMaxM) && !float.IsInfinity(stats.CorePoseMaxM))
                    stats.CorePoseMaxM = float.IsNaN(d) ? float.PositiveInfinity : d;
            }
            foreach ((int bone, int anchor) in hem)
            {
                Transform3D pose = skel.GetBoneGlobalPose(bone);
                if (!IsFinite(pose))
                {
                    stats.NonFinite++;
                    continue;
                }
                Vector3 posed = world * pose.Origin;
                Transform3D rest = skel.GetBoneGlobalRest(bone);
                Transform3D rigid = skel.GetBoneGlobalPose(anchor) * skel.GetBoneGlobalRest(anchor).AffineInverse() * rest;
                stats.MaxDeflection = Mathf.Max(stats.MaxDeflection, posed.DistanceTo(world * rigid.Origin));
                int parent = skel.GetBoneParent(bone);
                // Chain roots are pinned to the hips; only spring-driven points (child links) can be pushed off the legs.
                if (skel.GetBoneName(parent).StartsWith("sec_", StringComparison.OrdinalIgnoreCase))
                    SampleLegClearance(posed, masterWorld, bodyScale, stats);
                if (skel.GetBoneChildren(bone).Length == 0)
                {
                    // The last link's tail swings furthest, extended along the parent-to-bone rest vector as the springs do.
                    Vector3 restTail = rest.Origin + (rest.Origin - skel.GetBoneGlobalRest(parent).Origin);
                    SampleLegClearance(world * (pose * (rest.AffineInverse() * restTail)), masterWorld, bodyScale, stats);
                }
            }
        }

        private void SampleLegClearance(Vector3 point, Transform3D masterWorld, float bodyScale, HemStats stats)
        {
            foreach ((string up, string knee) in new[] { ("LeftUpLeg", "LeftLeg"), ("RightUpLeg", "RightLeg") })
            {
                int u = _master.FindBone(up), k = _master.FindBone(knee);
                if (u < 0 || k < 0)
                    continue;
                Vector3 a = masterWorld * _master.GetBoneGlobalPose(u).Origin, b = masterWorld * _master.GetBoneGlobalPose(k).Origin;
                float clearance = point.DistanceTo(Geometry3D.GetClosestPointToSegment(point, a, b)) -
                    SecondarySpringPhysics.ThighCapsuleRadius(a.DistanceTo(b), bodyScale);
                stats.ClearanceSamples++;
                if (!(clearance >= stats.MinClearance))
                    stats.MinClearance = float.IsNaN(clearance) ? float.NegativeInfinity : clearance;
            }
        }

        private async Task RenderSheet(string dir, string file, (string clip, double t)[] poses)
        {
            const int cellW = 512, cellH = 576;
            Image sheet = Image.CreateEmpty(cellW * Views.Length, cellH * poses.Length, false, Image.Format.Rgba8);
            for (int row = 0; row < poses.Length; row++)
            {
                (string clip, double t) = poses[row];
                _player.Play(clip);
                _player.Seek(0.0, true);
                ulong t0 = Time.GetTicksMsec();
                while (Time.GetTicksMsec() - t0 < t * 1000.0)
                    await NextFrames(1);
                Engine.TimeScale = 0.0;
                try
                {
                    for (int col = 0; col < Views.Length; col++)
                    {
                        AimCamera(ViewYawDeg[col], face: false);
                        Paste(sheet, await Shot(), cellW, cellH, col * cellW, row * cellH);
                    }
                }
                finally
                {
                    Engine.TimeScale = 1.0;
                }
            }
            DirAccess.MakeDirRecursiveAbsolute(dir);
            string path = System.IO.Path.Combine(dir, file);
            Report($"saved {path} ({sheet.GetWidth()}x{sheet.GetHeight()}; rows={string.Join(",", Array.ConvertAll(poses, p => p.clip))}; cols={string.Join(",", Views)})",
                sheet.SavePng(path) == Error.Ok);
        }

        private static bool CanCapture => DisplayServer.GetName() != "headless";

        /// <summary>Skipped only while the capelet is neither registered nor cached; once it is either, the mount check runs and must pass.</summary>
        private static bool CapeletAvailable() =>
            FileAccess.FileExists(CapeletCachePath) ||
            (System.Text.Json.Nodes.JsonNode.Parse(FileAccess.GetFileAsString(AssetRegistry.DefaultManifestPath))?["entries"]?[CapeletManifestId]) != null;

        private void Skip(string what)
        {
            _skipped++;
            GD.Print($"{Tag} SKIP {what}");
        }

        private static string? OutputDir()
        {
            if (!CanCapture)
                return null;
            string dir = OS.GetEnvironment("ATLAS_RENDER_MODULAR_OUTFIT");
            return string.IsNullOrEmpty(dir) ? "/tmp/elf-w2c-verify" : dir;
        }

        /// <summary>Surfaces whose active material is a PBR StandardMaterial3D the toon pass never touched.</summary>
        private static int CountRawMaterials(Node root, out int outlined, List<string>? notOutlined = null)
        {
            int raw = 0;
            outlined = 0;
            var meshes = new List<MeshInstance3D>();
            CollectMeshes(root, meshes);
            foreach (MeshInstance3D m in meshes)
            {
                for (int i = 0; i < m.Mesh.GetSurfaceCount(); i++)
                {
                    Material? active = m.MaterialOverride ?? m.GetSurfaceOverrideMaterial(i) ?? m.Mesh.SurfaceGetMaterial(i);
                    if (active is StandardMaterial3D s)
                    {
                        if (s.DiffuseMode != BaseMaterial3D.DiffuseModeEnum.Toon && s.ShadingMode != BaseMaterial3D.ShadingModeEnum.Unshaded)
                            raw++;
                        if (s.NextPass is ShaderMaterial)
                            outlined++;
                        else
                            notOutlined?.Add($"{m.Name}#{i}:{s.ResourceName}");
                    }
                    else if (active is ShaderMaterial sm)
                    {
                        // Face shader or other custom shaders are considered processed (not raw)
                        if (sm.NextPass is ShaderMaterial)
                            outlined++;
                        else
                            notOutlined?.Add($"{m.Name}#{i}:{sm.ResourceName}");
                    }
                    else if (active == null)
                    {
                        raw++;
                    }
                }
            }
            return raw;
        }

        private static int SurfaceCount(Node root)
        {
            var meshes = new List<MeshInstance3D>();
            CollectMeshes(root, meshes);
            int n = 0;
            foreach (MeshInstance3D m in meshes)
                n += m.Mesh.GetSurfaceCount();
            return n;
        }

        private static int CountDoubleSidedHair(Node root)
        {
            var meshes = new List<MeshInstance3D>();
            CollectMeshes(root, meshes);
            int n = 0;
            foreach (MeshInstance3D m in meshes)
            {
                for (int i = 0; i < m.Mesh.GetSurfaceCount(); i++)
                {
                    if ((m.GetSurfaceOverrideMaterial(i) ?? m.Mesh.SurfaceGetMaterial(i)) is StandardMaterial3D s &&
                        s.CullMode == BaseMaterial3D.CullModeEnum.Disabled && s.NextPass == null &&
                        (s.ResourceName ?? "").Contains("hair", StringComparison.OrdinalIgnoreCase))
                        n++;
                }
            }
            return n;
        }

        private int CountSecBones()
        {
            Skeleton3D? s = _hairAttachment != null ? FindFirst<Skeleton3D>(_hairAttachment) : null;
            int n = 0;
            for (int i = 0; s != null && i < s.GetBoneCount(); i++)
            {
                if (s.GetBoneName(i).StartsWith("sec_hair_", StringComparison.OrdinalIgnoreCase))
                    n++;
            }
            return n;
        }

        private static int CountChildrenNamed(Node parent, string name)
        {
            int n = 0;
            foreach (Node c in parent.GetChildren())
            {
                if (c.Name == name && !c.IsQueuedForDeletion())
                    n++;
            }
            return n;
        }

        private static void CollectMeshes(Node node, List<MeshInstance3D> into)
        {
            if (node is MeshInstance3D m && m.Mesh != null)
                into.Add(m);
            foreach (Node c in node.GetChildren())
                CollectMeshes(c, into);
        }

        private void Metric(string key, string value) => _metrics[key] = value;

        private async Task NextFrames(int n)
        {
            for (int i = 0; i < n; i++)
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        }

        private bool Report(string name, bool ok)
        {
            if (_probe)
            {
                _probeChecks++;
                _probeFails += ok ? 0 : 1;
                if (!ok)
                    _probeFailed.Add(name);
                GD.Print($"{Tag} PROBE {(ok ? "pass" : "fail")} {name}");
                return ok;
            }
            GD.Print(_candidate ? $"{Tag} {(ok ? "PASS" : "FAIL")} [{_cause}] {name}" : $"{Tag} {(ok ? "PASS" : "FAIL")} {name}");
            if (!ok)
            {
                _failures++;
                if (_candidate)
                    _redCauses[_cause] = _redCauses.GetValueOrDefault(_cause) + 1;
            }
            return ok;
        }

        private static T? FindFirst<T>(Node node) where T : Node
        {
            if (node is T hit)
                return hit;
            foreach (Node c in node.GetChildren())
            {
                T? found = FindFirst<T>(c);
                if (found != null)
                    return found;
            }
            return null;
        }

        // F-402 W1B: Count cape bones (sec_cape_* or cape_*)
        private static int CountCapeBones(Skeleton3D? skel)
        {
            int n = 0;
            for (int i = 0; skel != null && i < skel.GetBoneCount(); i++)
            {
                string name = skel.GetBoneName(i);
                if (name.StartsWith("sec_cape_", StringComparison.OrdinalIgnoreCase) ||
                    name.StartsWith("cape_", StringComparison.OrdinalIgnoreCase))
                    n++;
            }
            return n;
        }

        // F-402 W1B: Verify cel_character_face.gdshader is active on "Face" material
        private static bool VerifyFaceShaderActive(Node root)
        {
            var meshes = new List<MeshInstance3D>();
            CollectMeshes(root, meshes);
            foreach (MeshInstance3D m in meshes)
            {
                for (int i = 0; i < m.Mesh.GetSurfaceCount(); i++)
                {
                    Material? mat = m.GetSurfaceOverrideMaterial(i) ?? m.Mesh.SurfaceGetMaterial(i);
                    // Check directly for the face shader (ShaderMaterial after upgrade has empty ResourceName)
                    if (mat is ShaderMaterial sm &&
                        sm.Shader?.ResourcePath?.EndsWith("cel_character_face.gdshader", StringComparison.Ordinal) == true)
                        return true;
                }
            }
            return false;
        }

        private void AimCamera(float yawDeg, bool face, bool headCloseUp = false)
        {
            Vector3 target = new(0f, _height * (headCloseUp ? 0.89f : face ? 0.85f : 0.5f), 0f);
            _camera.Size = _height * (headCloseUp ? 0.3f : face ? 0.5f : 1.35f);
            _camera.Position = target + _forward.Rotated(Vector3.Up, Mathf.DegToRad(yawDeg)) * (face ? 2f : 4f);
            _camera.LookAt(target, Vector3.Up);
        }

        private async Task<Image> Shot()
        {
            for (int f = 0; f < 3; f++)
                await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            Image shot = _vp.GetTexture().GetImage();
            shot.Convert(Image.Format.Rgba8);
            return shot;
        }

        /// <summary>Orthographic close-up of a bone-anchored point: `size` is the full shot's vertical extent in metres.</summary>
        private void AimAt(string bone, float upM, float size, float yawDeg)
        {
            int idx = _master.FindBone(bone);
            Report($"close-up anchor bone {bone} exists", idx >= 0);
            Vector3 target = (_master.GlobalTransform * _master.GetBoneGlobalPose(Math.Max(idx, 0))).Origin + Vector3.Up * upM;
            _camera.Size = size;
            _camera.Position = target + _forward.Rotated(Vector3.Up, Mathf.DegToRad(yawDeg)) * 2f;
            _camera.LookAt(target, Vector3.Up);
        }

        private static void Paste(Image sheet, Image shot, int w, int h, int x, int y)
        {
            if (shot.GetWidth() != w || shot.GetHeight() != h)
                shot.Resize(w, h);
            sheet.BlitRect(shot, new Rect2I(0, 0, w, h), new Vector2I(x, y));
        }

        // Caller freezes Engine.TimeScale (H4b); the face camera must already be aimed.
        private async Task<Image> CaptureFaceCrop()
        {
            Image full = await Shot();
            // With face close-up camera, capture center 50% of frame (excludes edges/background)
            int cropX = full.GetWidth() / 4;
            int cropY = full.GetHeight() / 4;
            int cropW = full.GetWidth() / 2;
            int cropH = full.GetHeight() / 2;
            Image cropped = Image.CreateEmpty(cropW, cropH, false, Image.Format.Rgba8);
            cropped.BlitRect(full, new Rect2I(cropX, cropY, cropW, cropH), Vector2I.Zero);
            return cropped;
        }

        // F-402 W1B: Compute pixel delta (sum of absolute differences) between two images
        private static int ComputePixelDelta(Image a, Image b)
        {
            if (a.GetWidth() != b.GetWidth() || a.GetHeight() != b.GetHeight())
                return -1;
            int delta = 0;
            for (int y = 0; y < a.GetHeight(); y++)
            {
                for (int x = 0; x < a.GetWidth(); x++)
                {
                    Color pa = a.GetPixel(x, y);
                    Color pb = b.GetPixel(x, y);
                    delta += (int)(Mathf.Abs(pa.R - pb.R) * 255f);
                    delta += (int)(Mathf.Abs(pa.G - pb.G) * 255f);
                    delta += (int)(Mathf.Abs(pa.B - pb.B) * 255f);
                }
            }
            return delta;
        }

        // F-402 W1B: 2x3 grid: (Scout, Vanguard), (Face Sky Blue, Face Heterochromia), (Eyebrow 01, Eyebrow 03)
        private async Task RenderW1BContactSheet(string path)
        {
            const int cellW = 256, cellH = 288;
            Image sheet = Image.CreateEmpty(cellW * 2, cellH * 3, false, Image.Format.Rgba8);
            AimCamera(0f, face: false);
            _player.Play("idle");
            _player.Seek(0.5, true);
            Engine.TimeScale = 0.0;
            try
            {
                Paste(sheet, await Shot(), cellW, cellH, 0, 0);
                await SwapArmorFrozen(VanguardId);
                Paste(sheet, await Shot(), cellW, cellH, cellW, 0);
                await SwapArmorFrozen(ScoutId);

                AimCamera(0f, face: true);
                CharacterCustomization.SetEyeColor(_avatar, SkyBlue);
                Paste(sheet, await Shot(), cellW, cellH, 0, cellH);
                CharacterCustomization.SetEyeColor(_avatar, SkyBlue, RubyRed);
                Paste(sheet, await Shot(), cellW, cellH, cellW, cellH);
                CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(Eyebrow01));
                Paste(sheet, await Shot(), cellW, cellH, 0, cellH * 2);
                CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(Eyebrow03));
                Paste(sheet, await Shot(), cellW, cellH, cellW, cellH * 2);
            }
            finally
            {
                Engine.TimeScale = 1.0;
            }
            SaveSheet(sheet, path, "W1B contact sheet");
        }

        // Equips run one unfrozen step (the assembler settles the new slot), then the idle pose is re-seeked and re-frozen.
        private async Task SwapArmorFrozen(string id)
        {
            WardrobeModal.AttachEquipmentToAvatar(_avatar, id);
            await SettleFrozen();
        }

        private async Task SettleFrozen()
        {
            Engine.TimeScale = 1.0;
            await NextFrames(2);
            _player.Seek(0.5, true);
            Engine.TimeScale = 0.0;
        }

        private void SaveSheet(Image sheet, string path, string label)
        {
            string dir = System.IO.Path.GetDirectoryName(path) ?? "";
            if (!string.IsNullOrEmpty(dir))
                DirAccess.MakeDirRecursiveAbsolute(dir);
            Report($"saved {label} {path} ({sheet.GetWidth()}x{sheet.GetHeight()})", sheet.SavePng(path) == Error.Ok);
        }

        /// <summary>
        /// F-403 Wave 2: rows Glaze Singer front/3-4/back, Silvercrest Vanguard front/3-4/back (long-wave hair on front/3-4,
        /// bare head on back so the capelet shows, weapon/shield hidden), then four bare-head Glaze Singer face tiles: mouthless, heterochromia, EB01, EB03,
        /// then per hero a 1x close-up row: EB01 and EB03 foreheads, the mouthless philtrum, and the neck-to-collar join front/side/back.
        /// Leaves the Vanguard equipped with hair, weapon and shield restored.
        /// </summary>
        private async Task RenderWave2HeroSheet(ModularAvatarAssembler assembler, Node3D? weapon, Node3D shield, string path)
        {
            const int cellW = 512, cellH = 576, faceW = 384, faceH = 432, capH = 64, closeW = 256, closeH = 288;
            const int rowH = cellH + capH, closeY = rowH * 2 + faceH + capH;
            (string label, float yaw)[] views = { ("Front", 0f), ("3/4", 45f), ("Back", 180f) };
            Image sheet = Image.CreateEmpty(cellW * views.Length, closeY + 2 * (closeH + capH), false, Image.Format.Rgba8);
            sheet.Fill(new Color(0.12f, 0.13f, 0.15f));
            var captions = new List<(Vector2I at, int width, string text)>();
            bool weaponWasVisible = weapon != null && weapon.Visible;
            bool shieldWasVisible = shield.Visible;
            if (weapon != null)
                weapon.Visible = false;
            shield.Visible = false;
            WardrobeModal.AttachEquipmentToAvatar(_avatar, HairId);
            if (assembler.GetSlotRoot("accessory") == null)
                WardrobeModal.AttachEquipmentToAvatar(_avatar, CapeletId);
            _player.Play("idle");
            Engine.TimeScale = 0.0;
            try
            {
                await SwapArmorFrozen(GlazeSingerId);
                await CaptureBodyRow("elf_f_glaze_singer", 0);

                assembler.Unequip("hair");
                await SettleFrozen();
                AimCamera(0f, face: true, headCloseUp: true);
                int faceY = rowH * 2;
                CharacterCustomization.SetEyeColor(_avatar, SkyBlue);
                await FaceTile(0, "bare head: mouthless, Sky Blue eyes");
                CharacterCustomization.SetEyeColor(_avatar, SkyBlue, RubyRed);
                await FaceTile(1, "bare head: heterochromia Sky Blue / Ruby Red");
                CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(Eyebrow01));
                await FaceTile(2, "bare head: eyebrow EB01 soft arch");
                CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(Eyebrow03));
                await FaceTile(3, "bare head: eyebrow EB03 confident");
                await CloseUpRow("elf_f_glaze_singer", closeY);

                async Task FaceTile(int col, string text)
                {
                    Paste(sheet, await Shot(), faceW, faceH, col * faceW, faceY);
                    captions.Add((new Vector2I(col * faceW, faceY + faceH), faceW, $"elf_f_glaze_singer\n{text}"));
                }

                WardrobeModal.AttachEquipmentToAvatar(_avatar, HairId);
                await SwapArmorFrozen(VanguardId);
                await CaptureBodyRow("elf_f_silvercrest_vanguard", rowH);
                assembler.Unequip("hair");
                await SettleFrozen();
                await CloseUpRow("elf_f_silvercrest_vanguard", closeY + closeH + capH);
            }
            finally
            {
                Engine.TimeScale = 1.0;
                if (assembler.GetSlotRoot("hair") == null)
                    WardrobeModal.AttachEquipmentToAvatar(_avatar, HairId);
                if (weapon != null && IsInstanceValid(weapon))
                    weapon.Visible = weaponWasVisible;
                if (IsInstanceValid(shield))
                    shield.Visible = shieldWasVisible;
            }

            // F-406: bare-head close-ups at 1x (the centre of the shot, never resized): both brows, the mouthless philtrum,
            // and the neck-to-collar join from the front, side and back.
            async Task CloseUpRow(string outfit, int y)
            {
                CharacterCustomization.SetEyeColor(_avatar, SkyBlue, RubyRed);
                (string text, string bone, float up, float size, float yaw, string? brow)[] tiles =
                {
                    ("forehead: EB01 soft arch", "Head", 0.075f, 0.27f, 0f, Eyebrow01),
                    ("forehead: EB03 confident", "Head", 0.075f, 0.27f, 0f, Eyebrow03),
                    ("mouthless philtrum", "Head", 0.01f, 0.22f, 0f, null),
                    ("neck-collar join: front", "neck", -0.01f, 0.26f, 0f, null),
                    ("neck-collar join: side", "neck", -0.01f, 0.26f, 90f, null),
                    ("neck-collar join: back", "neck", -0.01f, 0.26f, 180f, null),
                };
                for (int col = 0; col < tiles.Length; col++)
                {
                    var t = tiles[col];
                    if (t.brow != null)
                        CharacterCustomization.SetEyebrowOverlay(_avatar, ResourceLoader.Load<Texture2D>(t.brow));
                    AimAt(t.bone, t.up, t.size, t.yaw);
                    Image shot = await Shot();
                    Image crop = shot.GetRegion(new Rect2I((shot.GetWidth() - closeW) / 2, (shot.GetHeight() - closeH) / 2, closeW, closeH));
                    Paste(sheet, crop, closeW, closeH, col * closeW, y);
                    captions.Add((new Vector2I(col * closeW, y + closeH), closeW, $"{outfit}\n{t.text}"));
                }
            }

            async Task CaptureBodyRow(string outfit, int y)
            {
                for (int col = 0; col < views.Length; col++)
                {
                    bool back = views[col].yaw >= 180f;
                    // Both hair GLBs reach the waist (bob AABB min y 0.907 m) and cover the capelet, so back panels go bare-head.
                    if (back)
                    {
                        assembler.Unequip("hair");
                        await SettleFrozen();
                        Report($"{outfit} back panel: hair slot empty so the capelet is unobstructed", assembler.GetSlotRoot("hair") == null);
                    }
                    AimCamera(views[col].yaw, face: false);
                    Paste(sheet, await Shot(), cellW, cellH, col * cellW, y);
                    captions.Add((new Vector2I(col * cellW, y + cellH), cellW,
                        $"{outfit} - {views[col].label}{(back ? " (capelet check, hair hidden)" : "")}\n{(back ? "bare head" : HairId)} + {CapeletId}"));
                }
                await SwapArmorFrozen(HairId);
            }

            Image labeled = await DrawCaptions(sheet, captions, capH);
            Report($"wave2 hero sheet is >= 1536x1024 with {captions.Count} captioned panels ({labeled.GetWidth()}x{labeled.GetHeight()})",
                labeled.GetWidth() >= 1536 && labeled.GetHeight() >= 1024 && captions.Count == views.Length * 2 + 4 + 12);
            SaveSheet(labeled, path, "wave2 hero contact sheet");
        }

        /// <summary>Image has no text API, so captions are drawn by rendering the sheet plus Labels in a 2D SubViewport.</summary>
        private async Task<Image> DrawCaptions(Image sheet, List<(Vector2I at, int width, string text)> captions, int capH)
        {
            var size = new Vector2I(sheet.GetWidth(), sheet.GetHeight());
            var vp = new SubViewport { Size = size, Disable3D = true, RenderTargetUpdateMode = SubViewport.UpdateMode.Always };
            vp.AddChild(new TextureRect { Texture = ImageTexture.CreateFromImage(sheet), Size = size, StretchMode = TextureRect.StretchModeEnum.Keep });
            foreach ((Vector2I at, int width, string text) in captions)
            {
                var label = new Label { Text = text, AutowrapMode = TextServer.AutowrapMode.WordSmart, ClipText = true };
                label.AddThemeFontSizeOverride("font_size", 16);
                // Size after autowrap/clip: set earlier, the unwrapped text's minimum width wins and captions overlap.
                label.Position = new Vector2(at.X + 8, at.Y + 4);
                label.Size = new Vector2(width - 16, capH - 8);
                label.AddThemeColorOverride("font_color", Colors.White);
                vp.AddChild(label);
            }
            AddChild(vp);
            try
            {
                for (int f = 0; f < 3; f++)
                    await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                Image labeled = vp.GetTexture().GetImage();
                labeled.Convert(Image.Format.Rgba8);
                return labeled;
            }
            finally
            {
                vp.QueueFree();
            }
        }

        // ---- Contract v2.2 candidate mode (ATLAS_VERIFY_HANDOFF_MANIFEST + ATLAS_VERIFY_RES_LOCK), fail-closed and collect-all ----
        // Either variable switches the probe to candidate mode: the legacy F-381 path never runs, and a missing manifest or lock fails.
        // Handoff manifest shape read here: "kevin_glb_sha256" plus, per GLB, files["<name>.glb"] (a hex string or {"sha256"}),
        // or a top-level "<stem>_sha256" / "<stem>_glb_sha256". The Wave 1B driver exposes SourceProfileToMaster on its modifier as a
        // field or property (IEnumerable<KeyValuePair<string,string>>, IEnumerable<(string,string)> or a Godot Dictionary).
        public const string HandoffManifestEnv = "ATLAS_VERIFY_HANDOFF_MANIFEST";
        public const string ResLockEnv = "ATLAS_VERIFY_RES_LOCK";
        public const string KevinResPath = "res://assets/characters/animations/kevin_f_basic_motions_2_6.res";
        public const string LockedGodotVersion = "4.7.2.stable.official.ed1daf0bf";
        public const string RetargetModifierName = "KevinProfileRetargetModifier";
        public const string SourceSkeletonName = "SourceSkeleton";
        public const string CauseLock = "missing_or_unpinned_res_lock";
        public const string CauseModifier = "missing_kevin_profile_retarget_modifier";
        public const string CauseMapping = "missing_22_bone_source_profile_mapping";
        public const string CauseFallback = "fallback_or_baked_mixamo_rejected";
        public const string CauseLiveSha = "live_sha_mismatch_or_stale_cache";
        public const string CauseParity = "post_modifier_elbow_parity_exceeded";
        public const string CauseRig = "rig_invariant_violated";
        public const string CauseSnapshot = "post_modifier_snapshot_unobservable";
        public const string CauseException = "probe_exception";
        public const string CauseClip = "res_clip_track_contract_violated";
        public const string CauseMotion = "post_modifier_motion_signature_mismatch";
        public const string CausePosture = "post_modifier_posture_or_foot_pitch_violated";
        private const float NonArmRestToleranceDeg = 0.5f;
        private const float NonArmDeltaToleranceDeg = 0.5f;
        private const float SourceRestToleranceDeg = 1e-3f;
        private const float FootPitchToleranceDeg = 3.0f;
        private const float ToeDyToleranceMm = 5.0f;
        private const float SagParityToleranceDeg = 2.0f;
        private const float HandLateralMinM = 0.05f;
        private const float MinPostureVectorM = 1e-4f;
        private static readonly Vector3 NaN3 = new(float.NaN, float.NaN, float.NaN);
        private const string Unmeasured = "unmeasured";
        private const double SeekToleranceS = 1e-6;
        private const float MotionToleranceDeg = 0.5f;
        private const float MinSourceMotionDeg = 0.5f;
        private const float IdleMinMotion = 0.05f;
        private const float StaticExcursionDeg = 0.05f;
        private const float PropRotToleranceRad = 1e-4f;
        private const int MinKeyedMappedBones = 20;
        private const float SeamTelemetryDeg = 0.5f;
        private const float SeamTelemetryMm = 0.5f;
        private const string LegacyCause = "runtime_check";
        private const float BendToleranceDeg = 0.1f;
        private const float HipsDriftToleranceM = 0.0001f;
        private const float NonHipsLocToleranceM = 0.00001f;
        private const float ScaleTolerance = 1e-4f;

        public static readonly (string Source, string Master)[] SourceProfileToMaster =
        {
            ("Hips", "Hips"), ("Spine", "Spine02"), ("Chest", "Spine01"), ("UpperChest", "Spine"), ("Neck", "neck"), ("Head", "Head"),
            ("LeftShoulder", "LeftShoulder"), ("LeftUpperArm", "LeftArm"), ("LeftLowerArm", "LeftForeArm"), ("LeftHand", "LeftHand"),
            ("RightShoulder", "RightShoulder"), ("RightUpperArm", "RightArm"), ("RightLowerArm", "RightForeArm"), ("RightHand", "RightHand"),
            ("LeftUpperLeg", "LeftUpLeg"), ("LeftLowerLeg", "LeftLeg"), ("LeftFoot", "LeftFoot"), ("LeftToes", "LeftToeBase"),
            ("RightUpperLeg", "RightUpLeg"), ("RightLowerLeg", "RightLeg"), ("RightFoot", "RightFoot"), ("RightToes", "RightToeBase"),
        };
        private static readonly string[] PropSlotBones = { "handslot.l", "handslot.r", "prop_weapon_r", "prop_shield_l" };
        private static readonly (string State, string Clip, float Speed)[] CandidateClips = { ("idle", "Idle", 0f), ("walk", "Walk", 1.0f), ("run", "Run", 3.0f) };
        private static readonly (string Side, string[] Source, string[] Master)[] ElbowChains =
        {
            ("L", new[] { "LeftUpperArm", "LeftLowerArm", "LeftHand" }, new[] { "LeftArm", "LeftForeArm", "LeftHand" }),
            ("R", new[] { "RightUpperArm", "RightLowerArm", "RightHand" }, new[] { "RightArm", "RightForeArm", "RightHand" }),
        };
        private static readonly string[] ArmSourceBones = { "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm", "RightHand" };
        public static readonly int[] NonArmPairs = BuildNonArmPairs();

        private static int[] BuildNonArmPairs()
        {
            var idx = new List<int>();
            for (int i = 0; i < SourceProfileToMaster.Length; i++)
            {
                if (Array.IndexOf(ArmSourceBones, SourceProfileToMaster[i].Source) < 0)
                    idx.Add(i);
            }
            return idx.ToArray();
        }

        private bool _candidate;
        private string _cause = LegacyCause;
        private readonly SortedDictionary<string, int> _redCauses = new(StringComparer.Ordinal);
        private Transform3D[]? _masterSnapshot;
        private Transform3D[]? _masterGlobalSnapshot;
        private int _probeChecks, _probeFails;
        private readonly List<string> _probeFailed = new();

        public static bool CandidateRequested() =>
            !string.IsNullOrEmpty(OS.GetEnvironment(HandoffManifestEnv)) || !string.IsNullOrEmpty(OS.GetEnvironment(ResLockEnv));

        private bool Check(string cause, string name, bool ok)
        {
            string previous = _cause;
            _cause = cause;
            try
            {
                return Report(name, ok);
            }
            finally
            {
                _cause = previous;
            }
        }

        private async Task RunCandidate()
        {
            string manifestPath = OS.GetEnvironment(HandoffManifestEnv), lockPath = OS.GetEnvironment(ResLockEnv);
            GD.Print($"{Tag} MODE candidate (fail-closed, collect-all, no legacy fallback) manifest='{manifestPath}' lock='{lockPath}'");
            JsonObject? manifest = CheckLockAndManifest(manifestPath, lockPath);

            bool staged;
            _cause = CauseFallback;
            try
            {
                staged = BuildStage(candidate: true);
            }
            finally
            {
                _cause = LegacyCause;
            }
            if (!staged)
            {
                FailDependents("the modular elf base did not stage");
                return;
            }
            CheckLiveSha(manifest, "base", WardrobeModal.ResolvePart(WardrobeModal.PilotBaseManifestId, WardrobeModal.PilotBaseScenePath, out _),
                "char_elf_f_base.glb", _model.SceneFilePath);
            CheckMasterTargetsPresent();
            await SnapshotSelfTest();

            WardrobeModal.AttachEquipmentToAvatar(_avatar, HairId);
            WardrobeModal.AttachEquipmentToAvatar(_avatar, ScoutId);
            ModularAvatarAssembler? assembler = _avatar.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName);
            bool mounted = Check(CauseRig, "assembler mounted hair + Hearthbloom Scout", assembler != null &&
                assembler.GetSlotRoot("hair") != null && assembler.GetSlotRoot("armor") != null);
            await NextFrames(2);
            CheckLiveSha(manifest, "scout", WardrobeModal.ResolvePart("outfit:elf_f_hearthbloom_scout", "res://studio-cache/elf_f_hearthbloom_scout.glb", out _),
                "elf_f_hearthbloom_scout.glb");
            CheckLiveSha(manifest, "hair_long_wave", WardrobeModal.ResolvePart("hair:elf_long_wave", "res://studio-cache/hair_elf_long_wave.glb", out _),
                "hair_elf_long_wave.glb");
            CheckLiveSha(manifest, "hair_glaze_bob", WardrobeModal.ResolvePart("hair:elf_glaze_bob", "res://studio-cache/hair_elf_glaze_bob.glb", out _),
                "hair_elf_glaze_bob.glb");
            if (mounted)
            {
                _cause = CauseRig;
                CheckRebindParity("scout", "outfit:elf_f_hearthbloom_scout", "res://studio-cache/elf_f_hearthbloom_scout.glb");
                CheckMasks(assembler!, "scout", hidden: AllRegions);
                _hairAttachment = assembler!.GetSlotRoot("hair") as BoneAttachment3D;
                SecondarySpringPhysics? springs = assembler.GetSlotSprings("hair");
                Report($"hair springs drive all {ExpectedHairBones} sec_hair_* bones (got {springs?.ActiveLinkCount ?? 0})",
                    springs?.ActiveLinkCount == ExpectedHairBones && CountSecBones() == ExpectedHairBones);
                await HairSwapCheck(assembler);
                EquipWeapon(out _);
                MountShield(out _);
                _cause = LegacyCause;
            }
            Check(CauseFallback, "ModularAvatarAssembler.For(avatar).MasterSkeleton is the staged master (not hijacked)",
                ModularAvatarAssembler.For(_avatar)?.MasterSkeleton == _master);

            int boneCount = _master.GetBoneCount();
            var restsBefore = new (string Name, Transform3D BoneRest)[boneCount];
            for (int b = 0; b < boneCount; b++)
                restsBefore[b] = (_master.GetBoneName(b), _master.GetBoneRest(b));
            await CheckDriver();
            CheckRequiredSkins(assembler);
            CheckPropSlotsUnskinned();
            Check(CauseRig, $"master skeleton bone count unchanged ({boneCount} -> {_master.GetBoneCount()})", _master.GetBoneCount() == boneCount);
            var mutated = new List<string>();
            for (int b = 0; b < Math.Min(boneCount, _master.GetBoneCount()); b++)
            {
                if (_master.GetBoneName(b) != restsBefore[b].Name || !_master.GetBoneRest(b).IsEqualApprox(restsBefore[b].BoneRest))
                    mutated.Add(restsBefore[b].Name);
            }
            Check(CauseRig, $"driver left every MasterSkeleton bone name and rest untouched (mutated=[{string.Join(",", mutated)}])", mutated.Count == 0);
        }

        private void FailDependents(string why)
        {
            foreach (string cause in new[] { CauseModifier, CauseMapping, CauseFallback, CauseParity })
                Check(cause, $"checks needing a staged elf avatar cannot run: {why}", false);
        }

        private JsonObject? CheckLockAndManifest(string manifestPath, string lockPath)
        {
            byte[]? manifestBytes = ReadBytes(manifestPath);
            byte[]? lockBytes = ReadBytes(lockPath);
            JsonObject? manifest = ParseObject(manifestBytes), resLock = ParseObject(lockBytes);
            Check(CauseLock, $"{HandoffManifestEnv} names a readable JSON handoff manifest ('{manifestPath}')", manifest != null);
            Check(CauseLock, $"{ResLockEnv} names a readable JSON godot-res-lock ('{lockPath}')", resLock != null);

            string? manifestSha = manifestBytes == null ? null : Hex(SHA256.HashData(manifestBytes));
            string? lockedManifestSha = Str(resLock, "handoff_manifest_sha256");
            Metric("handoff_manifest_sha256", manifestSha ?? "absent");
            Check(CauseLock, $"sha256(handoff-manifest.json)={manifestSha ?? "absent"} == lock.handoff_manifest_sha256={lockedManifestSha ?? "absent"}",
                ShaEq(manifestSha, lockedManifestSha));
            string? kevin = Str(manifest, "kevin_glb_sha256"), lockedKevin = Str(resLock, "source_kevin_glb_sha256");
            Check(CauseLock, $"lock.source_kevin_glb_sha256={lockedKevin ?? "absent"} == manifest.kevin_glb_sha256={kevin ?? "absent"}", ShaEq(kevin, lockedKevin));
            string? resPath = Str(resLock, "res_path");
            Check(CauseLock, $"lock.res_path='{resPath ?? "absent"}' == '{KevinResPath}'", resPath == KevinResPath);
            bool? fixSilhouette = resLock?["import_settings"] is JsonObject settings && settings["fix_silhouette"] is JsonValue fv && fv.TryGetValue(out bool b) ? b : null;
            Check(CauseLock, $"lock.import_settings.fix_silhouette={(fixSilhouette?.ToString() ?? "absent")} == false", fixSilhouette == false);
            string? lockedGodot = Str(resLock, "godot_version");
            Check(CauseLock, $"lock.godot_version='{lockedGodot ?? "absent"}' == '{LockedGodotVersion}'", lockedGodot == LockedGodotVersion);
            Godot.Collections.Dictionary info = Engine.GetVersionInfo();
            string running = $"{info["major"]}.{info["minor"]}.{info["patch"]}", hash = info["hash"].AsString();
            Metric("godot_running", $"{running}:{hash}");
            Check(CauseLock, $"running Godot {running} ({hash}) is the locked 4.7.2 build ed1daf0bf", running == "4.7.2" && hash.StartsWith("ed1daf0bf", StringComparison.Ordinal));

            string? liveRes = Sha256File(KevinResPath);
            string? sidecar = ReadText(KevinResPath + ".sha256")?.Trim().Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries) is { Length: > 0 } tok ? tok[0] : null;
            Metric("res_live_sha256", liveRes ?? "absent");
            Check(CauseLock, $"{KevinResPath} exists on disk ({ProjectSettings.GlobalizePath(KevinResPath)})", liveRes != null);
            Check(CauseLock, $"live .res sha256={liveRes ?? "absent"} == lock.res_sha256={Str(resLock, "res_sha256") ?? "absent"}", ShaEq(liveRes, Str(resLock, "res_sha256")));
            Check(CauseLock, $"live .res sha256 == committed {KevinResPath}.sha256 ({sidecar ?? "absent"})", ShaEq(liveRes, sidecar));
            return manifest;
        }

        private void CheckLiveSha(JsonObject? manifest, string label, PackedScene? scene, string file, string? instancedFrom = null)
        {
            string cachePath = "res://studio-cache/" + file;
            string loaded = scene?.ResourcePath ?? "";
            bool fromCache = loaded == cachePath && (instancedFrom == null || instancedFrom == cachePath);
            Check(CauseFallback, $"{label}: loaded scene is {cachePath} (resolved '{loaded}'{(instancedFrom != null ? $", instanced '{instancedFrom}'" : "")}; no knight/capsule/pilot fallback)", fromCache);
            string? live = fromCache ? Sha256File(cachePath) : null;
            string? want = ManifestSha(manifest, file);
            Metric($"{label}_live_sha256", live ?? "absent");
            Check(CauseLiveSha, $"{label}: live on-disk sha256 {live ?? "absent"} == handoff manifest {want ?? "absent"}", ShaEq(live, want));
        }

        private void CheckMasterTargetsPresent()
        {
            var absent = new List<string>();
            foreach ((_, string m) in SourceProfileToMaster)
            {
                if (_master.FindBone(m) < 0)
                    absent.Add(m);
            }
            foreach (string p in PropSlotBones)
            {
                if (_master.FindBone(p) < 0)
                    absent.Add(p);
            }
            Check(CauseRig, $"MasterSkeleton carries all 22 mapped targets + 4 prop slots (absent=[{string.Join(",", absent)}])", absent.Count == 0);
            Check(CauseRig, $"MasterSkeleton node scale {_master.Scale} == (1,1,1)",
                Mathf.Max(Mathf.Abs(_master.Scale.X - 1f), Mathf.Max(Mathf.Abs(_master.Scale.Y - 1f), Mathf.Abs(_master.Scale.Z - 1f))) <= ScaleTolerance);
        }

        private async Task CheckDriver()
        {
            var overrides = new Dictionary<string, string> { ["idle"] = "idle", ["walk"] = "walk", ["run"] = "run" };
            var controller = new AnimationController(_model, overrides);
            await NextFrames(2);

            var modifierNames = new List<string>();
            SkeletonModifier3D? modifier = null;
            foreach (Node c in _master.GetChildren())
            {
                if (c is not SkeletonModifier3D m)
                    continue;
                modifierNames.Add($"{m.Name}:{m.GetType().Name}");
                if (m.Name == RetargetModifierName)
                    modifier = m;
            }
            Skeleton3D? source = FindNamed<Skeleton3D>(_avatar, SourceSkeletonName);
            Check(CauseModifier, $"MasterSkeleton has an active SkeletonModifier3D child '{RetargetModifierName}' (children: [{string.Join(",", modifierNames)}])",
                modifier != null && modifier.Active && modifier.Influence >= 0.999f);
            Check(CauseModifier, $"a hidden '{SourceSkeletonName}' Skeleton3D exists under the avatar", source != null);
            Check(CauseModifier, $"'{SourceSkeletonName}' is not an ancestor of MasterSkeleton", source != null && !source.IsAncestorOf(_master));
            Check(CauseModifier, $"'{SourceSkeletonName}' sits after MasterSkeleton in tree order, hidden, with the 56-bone SkeletonProfileHumanoid ({source?.GetBoneCount() ?? 0} bones)",
                source != null && source.IsGreaterThan(_master) && !source.IsVisibleInTree() && source.GetBoneCount() == 56);
            Check(CauseModifier, "FindFirst<Skeleton3D>(model) still finds MasterSkeleton", FindFirst<Skeleton3D>(_model) == _master);
            Check(CauseModifier, "no RetargetModifier3D reparenting under the avatar", FindFirst<RetargetModifier3D>(_avatar) == null);

            Dictionary<string, string>? map = ReadSourceProfileMap(modifier);
            var wrong = new List<string>();
            var unresolved = new List<string>();
            foreach ((string s, string m) in SourceProfileToMaster)
            {
                if (map == null || !map.TryGetValue(s, out string? got) || got != m)
                    wrong.Add($"{s}->{m}");
                if (source == null || source.FindBone(s) < 0 || _master.FindBone(m) < 0)
                    unresolved.Add($"{s}->{m}");
            }
            var extra = new List<string>();
            if (map != null)
            {
                foreach (string k in map.Keys)
                {
                    if (Array.FindIndex(SourceProfileToMaster, p => p.Source == k) < 0)
                        extra.Add(k);
                }
            }
            Check(CauseMapping, $"retarget modifier exposes SourceProfileToMaster ({(map == null ? "absent" : $"{map.Count} entries")})", map != null);
            Check(CauseMapping, $"SourceProfileToMaster is exactly the 22 contract pairs (missing/wrong={wrong.Count} [{string.Join(",", wrong)}], extra=[{string.Join(",", extra)}])",
                map != null && wrong.Count == 0 && extra.Count == 0);
            Check(CauseMapping, $"all 22 pairs resolve on SourceSkeleton and MasterSkeleton (unresolved={unresolved.Count})", source != null && unresolved.Count == 0);

            AnimationPlayer? firstDriver = null;
            bool sameDriver = true;
            var played = new List<PlayedClip>();
            foreach ((string state, string clip, float speed) in CandidateClips)
            {
                controller.Update(true, _forward * speed);
                await NextFrames(3);
                var playing = new List<AnimationPlayer>();
                CollectPlaying(_avatar, playing);
                List<AnimationPlayer> drivers = source == null ? new List<AnimationPlayer>() : DriversOf(playing, source);
                AnimationPlayer? driver = drivers.Count == 1 ? drivers[0] : null;
                string name = driver?.CurrentAnimation ?? "";
                Animation? anim = driver != null && driver.HasAnimation(name) ? driver.GetAnimation(name) : null;
                string library = driver != null ? LibraryPath(driver) : "";
                var baked = new List<string>();
                foreach (AnimationPlayer p in playing)
                {
                    if (DrivesSkeleton(p, _master) && LibraryPath(p) != ExpectedLibrary)
                        baked.Add($"{p.GetPath()}:{p.CurrentAnimation}<'{LibraryPath(p)}'");
                }
                Metric($"{state}_controller_clip", controller.CurrentClip);
                Check(CauseFallback, $"{state}: HumanoidAnimPack reason '{HumanoidAnimPack.Reason}' == 'ok'", HumanoidAnimPack.Reason == "ok");
                Check(CauseFallback, $"{state}: exactly one playing AnimationPlayer drives '{SourceSkeletonName}' with enabled keyed bone tracks (found {drivers.Count}: [{string.Join(",", drivers.ConvertAll(p => (string)p.GetPath()))}])",
                    drivers.Count == 1);
                bool clipOk = driver != null && anim != null && BareClip(name) == clip && library == ExpectedLibrary;
                Check(CauseFallback, $"{state}: actually played clip '{name}' == '{clip}' from library '{library}' == '{ExpectedLibrary}' (HumanoidAnimPack reason '{HumanoidAnimPack.Reason}')", clipOk);
                Check(CauseFallback, $"{state}: no other playing player drives MasterSkeleton with enabled tracks from a non-.res library (baked=[{string.Join(",", baked)}])", baked.Count == 0);
                if (driver != null)
                {
                    firstDriver ??= driver;
                    sameDriver &= driver == firstDriver;
                }
                if (clipOk)
                    played.Add(new PlayedClip(state, clip, driver!, name, anim!));
            }
            Check(CauseFallback, $"one and the same AnimationPlayer drives '{SourceSkeletonName}' in idle/walk/run ({played.Count}/3 states, same={sameDriver})",
                played.Count == CandidateClips.Length && sameDriver);

            if (modifier == null || source == null || map == null || played.Count != CandidateClips.Length || !sameDriver)
            {
                Check(CauseModifier, "post-modifier all-keyframe parity needs the retarget modifier, SourceSkeleton, one driver for all 3 states and the 22-bone map", false);
                ReportRigStats(new RigStats(), CauseModifier);
                ReportPosture(new RigStats(), CauseModifier);
                return;
            }
            await StepAllKeyframes(source, played);
        }

        private sealed record PlayedClip(string State, string Clip, AnimationPlayer Player, string Name, Animation Anim);

        private sealed class RigStats
        {
            public int TotalObserved;
            public float HipsScale = float.NaN, SourceScaleErr = float.PositiveInfinity;
            public float HipsDrift, NonHipsLoc, ScaleErr, PropLoc, PropRot, PropScale, MotionDiffDeg;
            public string NonHipsWorst = "", ScaleWorst = "", PropWorst = "", MotionWorst = "";
            public Vector3 HipsWorstTgt, HipsWorstSrc;
            public readonly float[] TwistMax = new float[2];

            public int RestObserved, IdleObserved, KeyObserved;
            public float SourceRestDeg, NonArmRestDeg, NonArmDeltaDeg, IdleFootPitchDeg, IdleToeDyMm, IdleTrunkSagDeg, IdleUpperSpineSagDeg;
            public float MinLeftHandLateralM = float.PositiveInfinity, MaxRightHandLateralM = float.NegativeInfinity;
            public string NonArmRestWorst = "", NonArmDeltaWorst = "";

            public void AddRest(float sourceRestDeg, (float Deg, int Worst) rest)
            {
                RestObserved++;
                SourceRestDeg = NanMax(SourceRestDeg, sourceRestDeg);
                if (!(rest.Deg <= NonArmRestDeg))
                    NonArmRestWorst = PairName(rest.Worst);
                NonArmRestDeg = NanMax(NonArmRestDeg, rest.Deg);
            }

            public void AddKey((float Deg, int Worst) delta, string where, float leftLateralM, float rightLateralM)
            {
                KeyObserved++;
                if (!(delta.Deg <= NonArmDeltaDeg))
                    NonArmDeltaWorst = $"{where}:{PairName(delta.Worst)}";
                NonArmDeltaDeg = NanMax(NonArmDeltaDeg, delta.Deg);
                MinLeftHandLateralM = NanMin(MinLeftHandLateralM, leftLateralM);
                MaxRightHandLateralM = NanMax(MaxRightHandLateralM, rightLateralM);
            }

            public void AddIdle(float footPitchDeg, float toeDyMm, float trunkSagDeg, float upperSpineSagDeg)
            {
                IdleObserved++;
                IdleFootPitchDeg = NanMax(IdleFootPitchDeg, footPitchDeg);
                IdleToeDyMm = NanMax(IdleToeDyMm, toeDyMm);
                IdleTrunkSagDeg = NanMax(IdleTrunkSagDeg, trunkSagDeg);
                IdleUpperSpineSagDeg = NanMax(IdleUpperSpineSagDeg, upperSpineSagDeg);
            }

            private static string PairName(int i) => i >= 0 && i < SourceProfileToMaster.Length ? $"{SourceProfileToMaster[i].Source}->{SourceProfileToMaster[i].Master}" : "?";
        }

        private async Task StepAllKeyframes(Skeleton3D source, List<PlayedClip> clips)
        {
            int hips = _master.FindBone("Hips"), srcHips = source.FindBone("Hips");
            var st = new RigStats
            {
                HipsScale = HipsScaleWorld(source.GlobalTransform, source.GetBoneGlobalRest(srcHips), _master.GlobalTransform, _master.GetBoneGlobalRest(hips)),
                SourceScaleErr = MaxAxisErr(source.Scale),
            };
            float[] srcRestBend = new float[2], tgtRestBend = new float[2];
            for (int s = 0; s < 2; s++)
            {
                srcRestBend[s] = Bend(source, ElbowChains[s].Source, rest: true);
                tgtRestBend[s] = Bend(_master, ElbowChains[s].Master, rest: true);
                Metric($"rest_bend_deg_{ElbowChains[s].Side}", $"src={srcRestBend[s]:F4},tgt={tgtRestBend[s]:F4}");
            }
            int n = SourceProfileToMaster.Length;
            int[] srcIdx = new int[n], tgtIdx = new int[n];
            for (int i = 0; i < n; i++)
            {
                srcIdx[i] = source.FindBone(SourceProfileToMaster[i].Source);
                tgtIdx[i] = _master.FindBone(SourceProfileToMaster[i].Master);
            }
            var srcRestW = new Quaternion[n];
            var tgtRestW = new Quaternion[n];
            var nanQ = new Quaternion(float.NaN, float.NaN, float.NaN, float.NaN);
            for (int i = 0; i < n; i++)
            {
                srcRestW[i] = srcIdx[i] < 0 ? nanQ : (source.GlobalTransform.Basis * source.GetBoneGlobalRest(srcIdx[i]).Basis).GetRotationQuaternion();
                tgtRestW[i] = tgtIdx[i] < 0 ? nanQ : (_master.GlobalTransform.Basis * _master.GetBoneGlobalRest(tgtIdx[i]).Basis).GetRotationQuaternion();
            }
            int mLFoot = _master.FindBone("LeftFoot"), mLToe = _master.FindBone("LeftToeBase"), mRFoot = _master.FindBone("RightFoot"), mRToe = _master.FindBone("RightToeBase");
            int mNeck = _master.FindBone("neck"), mSpine = _master.FindBone("Spine"), mLHand = _master.FindBone("LeftHand"), mRHand = _master.FindBone("RightHand");
            int sNeck = source.FindBone("Neck"), sUpperChest = source.FindBone("UpperChest");
            Vector3 MPos(Transform3D[]? g, int b) => b < 0 ? NaN3 : _master.GlobalTransform * (g == null ? _master.GetBoneGlobalRest(b) : g[b]).Origin;
            Vector3 SPos(bool rest, int b) => b < 0 ? NaN3 : source.GlobalTransform * (rest ? source.GetBoneGlobalRest(b) : source.GetBoneGlobalPose(b)).Origin;
            Vector3 leftAxis = LeftAxis(MPos(null, _master.FindBone("LeftArm")), MPos(null, _master.FindBone("RightArm")));
            var fwd = new Vector3(_forward.X, 0f, _forward.Z);
            fwd = fwd.Length() > MinPostureVectorM ? fwd.Normalized() : NaN3;
            _master.SkeletonUpdated += CaptureMasterSnapshot;
            try
            {
                foreach (PlayedClip pc in clips)
                {
                    string clip = pc.Clip;
                    Animation anim = pc.Anim;
                    Node? root = pc.Player.GetNodeOrNull(pc.Player.RootNode);
                    List<double> keys = KeyTimes(anim, root, source);
                    string? keyDefect = KeyTimesDefect(keys, anim.Length, anim.LoopMode);
                    Check(CauseClip, $"{clip}: exact unrounded key times on enabled SourceSkeleton bone tracks start at t=0 and end at anim.Length on a cyclic clip " +
                        $"(N={keys.Count}, first={(keys.Count > 0 ? keys[0].ToString("R") : "none")}, last={(keys.Count > 0 ? keys[^1].ToString("R") : "none")}, length={anim.Length:R}, loop={anim.LoopMode}; {keyDefect ?? "ok"})",
                        keyDefect == null);
                    HashSet<int> keyedRot = CheckTrackCoverage(pc, root, source);

                    float[] maxTotal = new float[2], maxExcursion = new float[2], src0 = new float[2], tgt0 = new float[2];
                    var srcW = new List<Quaternion[]>();
                    var tgtW = new List<Quaternion[]>();
                    var srcL = new List<Quaternion[]>();
                    var srcHipsW = new List<Vector3>();
                    var tgtHipsW = new List<Vector3>();
                    int observed = 0;
                    double posWorst = 0;
                    float clipDelta = 0f;
                    string clipDeltaWorst = "";
                    Animation.LoopModeEnum loop = anim.LoopMode;
                    anim.LoopMode = Animation.LoopModeEnum.None;
                    try
                    {
                        for (int k = 0; k < keys.Count; k++)
                        {
                            double t = keys[k];
                            double pos = SeekExact(pc.Player, pc.Name, t);
                            posWorst = Math.Abs(pos - t) is var pe && !(pe <= posWorst) ? (double.IsNaN(pe) ? double.PositiveInfinity : pe) : posWorst;
                            if (!await ObserveMaster(source))
                                continue;
                            Transform3D[] local = _masterSnapshot!, global = _masterGlobalSnapshot!;
                            var line = new List<string>();
                            for (int s = 0; s < 2; s++)
                            {
                                float src = Bend(source, ElbowChains[s].Source, rest: false);
                                float tgt = BendFrom(global, ElbowChains[s].Master);
                                if (observed == 0)
                                {
                                    src0[s] = src;
                                    tgt0[s] = tgt;
                                }
                                maxTotal[s] = NanMax(maxTotal[s], Mathf.Abs(tgt - src));
                                maxExcursion[s] = NanMax(maxExcursion[s], Mathf.Abs((tgt - tgt0[s]) - (src - src0[s])));
                                int arm = _master.FindBone(ElbowChains[s].Master[0]);
                                Quaternion q = _master.GetBoneRest(arm).Basis.GetRotationQuaternion().Inverse() * local[arm].Basis.GetRotationQuaternion();
                                st.TwistMax[s] = NanMax(st.TwistMax[s], Mathf.Abs(Mathf.RadToDeg(Mathf.Wrap(2f * Mathf.Atan2(q.Y, q.W), -Mathf.Pi, Mathf.Pi))));
                                line.Add($"{ElbowChains[s].Side}: src_total={src:F4} tgt_total={tgt:F4} source_native_delta_deg={src - srcRestBend[s]:F4} target_native_delta_deg={tgt - tgtRestBend[s]:F4}");
                            }
                            observed++;
                            GD.Print($"{Tag} KEY {clip}[{k}/{keys.Count}] t={t:R} pos={pos:R} {string.Join(" | ", line)}");

                            Basis sgb = source.GlobalTransform.Basis, mgb = _master.GlobalTransform.Basis;
                            var sw = new Quaternion[n];
                            var tw = new Quaternion[n];
                            var sl = new Quaternion[n];
                            for (int i = 0; i < n; i++)
                            {
                                sw[i] = srcIdx[i] < 0 ? Quaternion.Identity : (sgb * source.GetBoneGlobalPose(srcIdx[i]).Basis).GetRotationQuaternion();
                                tw[i] = tgtIdx[i] < 0 ? Quaternion.Identity : (mgb * global[tgtIdx[i]].Basis).GetRotationQuaternion();
                                sl[i] = srcIdx[i] < 0 ? Quaternion.Identity : source.GetBonePose(srcIdx[i]).Basis.GetRotationQuaternion();
                            }
                            srcW.Add(sw);
                            tgtW.Add(tw);
                            srcL.Add(sl);

                            (float Deg, int Worst) delta = NonArmDeltaDeg(srcRestW, sw, tgtRestW, tw);
                            if (!(delta.Deg <= clipDelta))
                                clipDeltaWorst = $"{SourceProfileToMaster[Math.Max(delta.Worst, 0)].Source}@k{k}";
                            clipDelta = NanMax(clipDelta, delta.Deg);
                            st.AddKey(delta, $"{clip}@k{k}", HandLateralM(MPos(global, mLHand), MPos(global, hips), leftAxis),
                                HandLateralM(MPos(global, mRHand), MPos(global, hips), leftAxis));
                            if (clip == "Idle")
                            {
                                Vector3 lv = MPos(global, mLToe) - MPos(global, mLFoot), lr = MPos(null, mLToe) - MPos(null, mLFoot);
                                Vector3 rv = MPos(global, mRToe) - MPos(global, mRFoot), rr = MPos(null, mRToe) - MPos(null, mRFoot);
                                st.AddIdle(NanMax(FootPitchDiffDeg(lv, lr), FootPitchDiffDeg(rv, rr)), NanMax(ToeDyMm(lv, lr), ToeDyMm(rv, rr)),
                                    SagParityDeg(MPos(global, mNeck) - MPos(global, hips), MPos(null, mNeck) - MPos(null, hips),
                                        SPos(false, sNeck) - SPos(false, srcHips), SPos(true, sNeck) - SPos(true, srcHips), fwd),
                                    SagParityDeg(MPos(global, mNeck) - MPos(global, mSpine), MPos(null, mNeck) - MPos(null, mSpine),
                                        SPos(false, sNeck) - SPos(false, sUpperChest), SPos(true, sNeck) - SPos(true, sUpperChest), fwd));
                            }

                            Vector3 srcDelta = WorldDelta(source.GlobalTransform, source.GetBoneGlobalRest(srcHips), source.GetBoneGlobalPose(srcHips));
                            Vector3 tgtDelta = WorldDelta(_master.GlobalTransform, _master.GetBoneGlobalRest(hips), global[hips]);
                            srcHipsW.Add(srcDelta);
                            tgtHipsW.Add(tgtDelta);
                            float drift = tgtDelta.DistanceTo(srcDelta * st.HipsScale);
                            if (!(drift <= st.HipsDrift))
                            {
                                st.HipsWorstTgt = tgtDelta;
                                st.HipsWorstSrc = srcDelta * st.HipsScale;
                            }
                            st.HipsDrift = NanMax(st.HipsDrift, drift);
                            for (int b = 0; b < local.Length; b++)
                            {
                                float se = MaxAxisErr(local[b].Basis.Scale);
                                if (!(se <= st.ScaleErr))
                                {
                                    st.ScaleErr = float.IsNaN(se) ? float.PositiveInfinity : se;
                                    st.ScaleWorst = _master.GetBoneName(b);
                                }
                                if (b == hips)
                                    continue;
                                float d = local[b].Origin.DistanceTo(_master.GetBoneRest(b).Origin);
                                if (!(d <= st.NonHipsLoc))
                                {
                                    st.NonHipsLoc = float.IsNaN(d) ? float.PositiveInfinity : d;
                                    st.NonHipsWorst = _master.GetBoneName(b);
                                }
                                if (Array.IndexOf(PropSlotBones, _master.GetBoneName(b)) < 0)
                                    continue;
                                (float pl, float pr, float ps) = PropError(_master.GetBoneRest(b), local[b]);
                                if (!(pr <= st.PropRot))
                                    st.PropWorst = _master.GetBoneName(b);
                                st.PropLoc = NanMax(st.PropLoc, pl);
                                st.PropRot = NanMax(st.PropRot, pr);
                                st.PropScale = NanMax(st.PropScale, ps);
                            }
                        }
                    }
                    finally
                    {
                        anim.LoopMode = loop;
                    }
                    st.TotalObserved += observed;
                    bool measured = observed > 0;
                    Metric($"{clip}_non_arm_world_delta_max_diff_deg", measured ? clipDelta.ToString("F4") : Unmeasured);
                    Check(CausePosture, $"P2 {clip}: 16 non-arm pairs world delta-from-rest parity max {(measured ? clipDelta.ToString("F4") : Unmeasured)} deg at '{clipDeltaWorst}' <= {NonArmDeltaToleranceDeg}",
                        measured && clipDelta <= NonArmDeltaToleranceDeg);
                    Check(CauseParity, $"{clip}: stepped every keyframe 0..N-1 post-modifier (N={keys.Count}, observed={observed})", keys.Count > 0 && observed == keys.Count);
                    Metric($"{clip}_seek_pos_max_err", keys.Count > 0 ? posWorst.ToString("E2") : Unmeasured);
                    Check(CauseClip, $"{clip}: Seek(t, true) under LoopMode=None lands on every exact key incl. t == anim.Length (max |CurrentAnimationPosition - t| = {posWorst:E2} <= 1e-6)",
                        keys.Count > 0 && posWorst <= SeekToleranceS);
                    for (int s = 0; s < 2; s++)
                    {
                        string side = ElbowChains[s].Side;
                        Metric($"{clip}_{side}_max_total_bend_diff_deg", measured ? maxTotal[s].ToString("F4") : Unmeasured);
                        Metric($"{clip}_{side}_max_excursion_diff_deg", measured ? maxExcursion[s].ToString("F4") : Unmeasured);
                        Check(CauseParity, $"{clip} {side}: max |target_total_bend - source_total_bend| = {(measured ? maxTotal[s].ToString("F4") : Unmeasured)} deg <= {BendToleranceDeg}",
                            measured && maxTotal[s] <= BendToleranceDeg);
                        Check(CauseParity, $"{clip} {side}: max time-matched excursion diff from t=0 = {(measured ? maxExcursion[s].ToString("F4") : Unmeasured)} deg <= {BendToleranceDeg}",
                            measured && maxExcursion[s] <= BendToleranceDeg);
                    }

                    var travel = new List<float>();
                    foreach (Vector3 v in srcHipsW)
                        travel.Add(v.DistanceTo(srcHipsW[0]));
                    MotionReport mr = EvaluateMotion(clip, srcW, tgtW, travel);
                    Metric($"{clip}_motion_excursion_max_diff_deg", measured ? mr.MaxDiffDeg.ToString("F4") : Unmeasured);
                    Metric($"{clip}_motion_signature", measured ? string.Join(";", mr.Info) : Unmeasured);
                    Check(CauseMotion, $"{clip}: SourceSkeleton is not static ({(measured ? string.Join(",", mr.SourceGroups) : Unmeasured)}; static=[{string.Join(",", mr.Static)}])",
                        measured && mr.Static.Count == 0);
                    Check(CauseMotion, $"{clip}: all 22 mapped pairs match world rotation excursion from t=0 (max diff {(measured ? mr.MaxDiffDeg.ToString("F4") : Unmeasured)} deg at '{mr.Worst}' <= {MotionToleranceDeg})",
                        measured && mr.MaxDiffDeg <= MotionToleranceDeg);
                    Check(CauseMotion, $"{clip}: master keeps multi-axis variance of Shoulders/Spine/Spine02/Hands/Legs/Feet (ratio in [0.90,1.10], diff <= 0.5 deg; lacking=[{string.Join(",", mr.Variance)}])",
                        measured && mr.Variance.Count == 0);
                    if (measured && !(mr.MaxDiffDeg <= st.MotionDiffDeg))
                    {
                        st.MotionDiffDeg = float.IsNaN(mr.MaxDiffDeg) ? float.PositiveInfinity : mr.MaxDiffDeg;
                        st.MotionWorst = $"{clip}:{mr.Worst}";
                    }

                    var unkeyedMoving = new List<string>();
                    for (int i = 0; i < n && srcL.Count > 0; i++)
                    {
                        float exc = 0f;
                        foreach (Quaternion[] sl in srcL)
                            exc = NanMax(exc, (float)Mathf.RadToDeg(QuatAngle(srcL[0][i], sl[i])));
                        if (exc > StaticExcursionDeg && !keyedRot.Contains(i))
                            unkeyedMoving.Add($"{SourceProfileToMaster[i].Source}={exc:F3}");
                    }
                    Check(CauseClip, $"{clip}: every mapped bone that moves on SourceSkeleton has an enabled keyed rotation track (moving without one=[{string.Join(",", unkeyedMoving)}])",
                        measured && unkeyedMoving.Count == 0);

                    if (srcW.Count >= 2)
                    {
                        float srcSeam = 0f, tgtSeam = 0f;
                        for (int i = 0; i < n; i++)
                        {
                            srcSeam = NanMax(srcSeam, (float)Mathf.RadToDeg(QuatAngle(srcW[0][i], srcW[^1][i])));
                            tgtSeam = NanMax(tgtSeam, (float)Mathf.RadToDeg(QuatAngle(tgtW[0][i], tgtW[^1][i])));
                        }
                        float srcSeamMm = srcHipsW[0].DistanceTo(srcHipsW[^1]) * 1000f, tgtSeamMm = tgtHipsW[0].DistanceTo(tgtHipsW[^1]) * 1000f;
                        bool tight = srcSeam <= SeamTelemetryDeg && tgtSeam <= SeamTelemetryDeg && srcSeamMm <= SeamTelemetryMm && tgtSeamMm <= SeamTelemetryMm;
                        Metric($"{clip}_cyclic_seam", $"src_deg={srcSeam:F4},tgt_deg={tgtSeam:F4},src_hips_mm={srcSeamMm:F4},tgt_hips_mm={tgtSeamMm:F4},within_0.5={(tight ? "yes" : "no")}");
                        GD.Print($"{Tag} INFO {clip} cyclic seam k=0 vs k=N-1: src {srcSeam:F4} deg / {srcSeamMm:F4} mm, tgt {tgtSeam:F4} deg / {tgtSeamMm:F4} mm " +
                            $"(0.5 deg / 0.5 mm telemetry {(tight ? "within" : "EXCEEDED")}; Forge gates loop continuity at 5 deg / 5 mm)");
                    }
                    else
                    {
                        Metric($"{clip}_cyclic_seam", Unmeasured);
                    }
                }

                // Gate P1: the driver stays paused with its clip assigned (AnimationController never re-plays a paused Kevin player).
                AnimationPlayer driver = clips[0].Player;
                driver.Pause();
                source.ResetBonePoses();
                if (await ObserveMaster(source))
                {
                    float srcRest = 0f;
                    for (int i = 0; i < n; i++)
                    {
                        srcRest = NanMax(srcRest, srcIdx[i] < 0 ? float.NaN :
                            (float)Mathf.RadToDeg(QuatAngle(source.GetBoneGlobalRest(srcIdx[i]).Basis.GetRotationQuaternion(), source.GetBoneGlobalPose(srcIdx[i]).Basis.GetRotationQuaternion())));
                    }
                    if (driver.IsPlaying() || string.IsNullOrEmpty(driver.AssignedAnimation))
                        srcRest = float.PositiveInfinity;
                    Transform3D[] restGlobal = _masterGlobalSnapshot!;
                    var tw = new Quaternion[n];
                    for (int i = 0; i < n; i++)
                        tw[i] = tgtIdx[i] < 0 ? nanQ : (_master.GlobalTransform.Basis * restGlobal[tgtIdx[i]].Basis).GetRotationQuaternion();
                    st.AddRest(srcRest, NonArmRestDeg(tgtRestW, tw));
                }
            }
            finally
            {
                _master.SkeletonUpdated -= CaptureMasterSnapshot;
            }
            ReportRigStats(st, CauseRig);
            ReportPosture(st, CausePosture);
        }

        /// <summary>Posture gates P1-P4; each fails closed on its own counter (rest / all keys / Idle keys) and on any non-finite value.</summary>
        private void ReportPosture(RigStats st, string cause, string prefix = "")
        {
            bool r = st.RestObserved > 0, k = st.KeyObserved > 0, idle = st.IdleObserved > 0;
            string R(float v, string f = "F4") => r ? v.ToString(f) : Unmeasured;
            string K(float v, string f = "F4") => k ? v.ToString(f) : Unmeasured;
            string I(float v, string f = "F4") => idle ? v.ToString(f) : Unmeasured;
            Metric(prefix + "rest_observed", st.RestObserved.ToString());
            Metric(prefix + "posture_observed_keys", st.KeyObserved.ToString());
            Metric(prefix + "idle_observed_keys", st.IdleObserved.ToString());
            Metric(prefix + "source_rest_rot_max_deg", R(st.SourceRestDeg, "F6"));
            Metric(prefix + "non_arm_rest_rot_max_deg", R(st.NonArmRestDeg));
            Metric(prefix + "non_arm_world_delta_max_diff_deg", K(st.NonArmDeltaDeg));
            Metric(prefix + "Idle_foot_pitch_abs_max_deg", I(st.IdleFootPitchDeg));
            Metric(prefix + "Idle_foot_toe_dy_max_mm", I(st.IdleToeDyMm));
            Metric(prefix + "Idle_trunk_sag_parity_max_deg", I(st.IdleTrunkSagDeg));
            Metric(prefix + "Idle_upper_spine_sag_parity_max_deg", I(st.IdleUpperSpineSagDeg));
            Metric(prefix + "min_left_hand_lateral_m", K(st.MinLeftHandLateralM));
            Metric(prefix + "max_right_hand_lateral_m", K(st.MaxRightHandLateralM));
            Check(cause, $"P1-src: paused SourceAnimationPlayer + ResetBonePoses() left SourceSkeleton at rest (22 mapped bones max {R(st.SourceRestDeg, "F6")} deg <= {SourceRestToleranceDeg})",
                r && st.SourceRestDeg <= SourceRestToleranceDeg);
            Check(cause, $"P1: source at rest -> 16 non-arm master bones keep world rest rotation (max {R(st.NonArmRestDeg)} deg at '{st.NonArmRestWorst}' <= {NonArmRestToleranceDeg})",
                r && st.NonArmRestDeg <= NonArmRestToleranceDeg);
            Check(cause, $"P2: 16 non-arm pairs world delta-from-rest parity across all clips max {K(st.NonArmDeltaDeg)} deg at '{st.NonArmDeltaWorst}' <= {NonArmDeltaToleranceDeg}",
                k && st.NonArmDeltaDeg <= NonArmDeltaToleranceDeg);
            Check(cause, $"P3a: Idle L/R foot pitch (ToeBase-Foot elevation) vs rest max {I(st.IdleFootPitchDeg)} deg <= {FootPitchToleranceDeg}",
                idle && st.IdleFootPitchDeg <= FootPitchToleranceDeg);
            Check(cause, $"P3b: Idle L/R toe-minus-foot height vs rest max {I(st.IdleToeDyMm)} mm <= {ToeDyToleranceMm}", idle && st.IdleToeDyMm <= ToeDyToleranceMm);
            Check(cause, $"P3c: Idle trunk (neck-Hips) sagittal delta parity vs source (Neck-Hips) max {I(st.IdleTrunkSagDeg)} deg <= {SagParityToleranceDeg}",
                idle && st.IdleTrunkSagDeg <= SagParityToleranceDeg);
            Check(cause, $"P3d: Idle upper spine (neck-Spine) sagittal delta parity vs source (Neck-UpperChest) max {I(st.IdleUpperSpineSagDeg)} deg <= {SagParityToleranceDeg}",
                idle && st.IdleUpperSpineSagDeg <= SagParityToleranceDeg);
            Check(cause, $"P4L: LeftHand lateral clearance from Hips along leftAxis min {K(st.MinLeftHandLateralM)} m >= +{HandLateralMinM}",
                k && float.IsFinite(st.MinLeftHandLateralM) && st.MinLeftHandLateralM >= HandLateralMinM);
            Check(cause, $"P4R: RightHand lateral clearance from Hips along leftAxis max {K(st.MaxRightHandLateralM)} m <= -{HandLateralMinM}",
                k && float.IsFinite(st.MaxRightHandLateralM) && st.MaxRightHandLateralM <= -HandLateralMinM);
        }

        /// <summary>Emits the rig metrics and gates; with 0 observed snapshots every metric is "unmeasured" and every gate fails.</summary>
        private void ReportRigStats(RigStats st, string cause, string prefix = "")
        {
            bool m = st.TotalObserved > 0;
            string U(string v) => m ? v : Unmeasured;
            Metric(prefix + "total_observed_keys", st.TotalObserved.ToString());
            Metric(prefix + "hips_drift_mm", U((st.HipsDrift * 1000f).ToString("F4")));
            Metric(prefix + "hips_worst_delta_m", U($"tgt={st.HipsWorstTgt},src_scaled={st.HipsWorstSrc}"));
            Metric(prefix + "non_hips_loc_max_mm", U((st.NonHipsLoc * 1000f).ToString("F5")));
            Metric(prefix + "bone_scale_max_err", U(st.ScaleErr.ToString("E2")));
            Metric(prefix + "prop_loc_max_mm", U((st.PropLoc * 1000f).ToString("F5")));
            Metric(prefix + "prop_rot_max_rad", U(st.PropRot.ToString("E2")));
            Metric(prefix + "arm_ytwist_max_deg", U($"L={st.TwistMax[0]:F3},R={st.TwistMax[1]:F3}"));
            Metric(prefix + "motion_excursion_max_diff_deg", U(st.MotionDiffDeg.ToString("F4")));
            if (m)
                GD.Print($"{Tag} INFO Arm Y-twist post-modifier max L={st.TwistMax[0]:F3} deg R={st.TwistMax[1]:F3} deg (twist modifier only if > 20 deg)");
            Check(cause, $"SourceSkeleton node scale error {(float.IsFinite(st.SourceScaleErr) ? st.SourceScaleErr.ToString("E2") : Unmeasured)} <= 1e-4 (scale == (1,1,1))",
                m && st.SourceScaleErr <= ScaleTolerance);
            Check(cause, $"Hips world-space drift vs world-scaled source ({st.HipsScale:F4}x) = {U((st.HipsDrift * 1000f).ToString("F4"))} mm <= 0.1",
                m && st.HipsDrift <= HipsDriftToleranceM);
            Check(cause, $"every non-hips master bone local translation = rest (max {U((st.NonHipsLoc * 1000f).ToString("F5"))} mm at '{st.NonHipsWorst}' <= 0.01)",
                m && st.NonHipsLoc <= NonHipsLocToleranceM);
            Check(cause, $"every master bone |scale_axis - 1| = {U(st.ScaleErr.ToString("E2"))} (worst '{st.ScaleWorst}') <= 1e-4, never zeroed", m && st.ScaleErr <= ScaleTolerance);
            Check(cause, $"prop slots [{string.Join(",", PropSlotBones)}] keep local translation (max {U((st.PropLoc * 1000f).ToString("F5"))} mm <= 0.01)",
                m && st.PropLoc <= NonHipsLocToleranceM);
            Check(cause, $"prop slots keep local rotation vs rest (max {U(st.PropRot.ToString("E2"))} rad at '{st.PropWorst}' <= {PropRotToleranceRad:E0})",
                m && st.PropRot <= PropRotToleranceRad);
            Check(cause, $"prop slots keep |scale_axis - 1| (max {U(st.PropScale.ToString("E2"))} <= 1e-4)", m && st.PropScale <= ScaleTolerance);
            Check(cause, $"22-bone post-modifier world rotation excursion diff across all clips {U(st.MotionDiffDeg.ToString("F4"))} deg (worst '{st.MotionWorst}') <= {MotionToleranceDeg}",
                m && st.MotionDiffDeg <= MotionToleranceDeg);
        }

        private HashSet<int> CheckTrackCoverage(PlayedClip pc, Node? root, Skeleton3D source)
        {
            Animation a = pc.Anim;
            var keyedRot = new HashSet<int>();
            bool hipsPos = false;
            var dead = new List<string>();
            var deadMoving = new List<string>();
            for (int t = 0; t < a.GetTrackCount(); t++)
            {
                Animation.TrackType type = a.TrackGetType(t);
                if (type is not (Animation.TrackType.Position3D or Animation.TrackType.Rotation3D or Animation.TrackType.Scale3D))
                    continue;
                int bone = TrackBone(a, t, root, source);
                int i = bone < 0 ? -1 : MappedIndex(source.GetBoneName(bone));
                if (i < 0)
                    continue;
                string tag = $"{SourceProfileToMaster[i].Source}:{type}";
                if (!a.TrackIsEnabled(t) || a.TrackGetKeyCount(t) == 0)
                {
                    dead.Add($"{tag}{(a.TrackIsEnabled(t) ? "" : ":disabled")}:{a.TrackGetKeyCount(t)}keys");
                    if (TrackKeysMove(a, t))
                        deadMoving.Add(tag);
                    continue;
                }
                if (type == Animation.TrackType.Rotation3D)
                    keyedRot.Add(i);
                if (type == Animation.TrackType.Position3D && i == 0)
                    hipsPos = true;
            }
            var missing = new List<string>();
            for (int i = 0; i < SourceProfileToMaster.Length; i++)
            {
                if (!keyedRot.Contains(i))
                    missing.Add(SourceProfileToMaster[i].Source);
            }
            Metric($"{pc.Clip}_keyed_mapped_rot_tracks", $"{keyedRot.Count}/{SourceProfileToMaster.Length}");
            Check(CauseClip, $"{pc.Clip}: played .res clip keys an enabled Hips translation track", hipsPos);
            Check(CauseClip, $"{pc.Clip}: >= {MinKeyedMappedBones}/22 mapped bones carry an enabled keyed rotation track (floor only; got {keyedRot.Count}, without=[{string.Join(",", missing)}])",
                keyedRot.Count >= MinKeyedMappedBones);
            Check(CauseClip, $"{pc.Clip}: no disabled or 0-key track on a mapped bone carries motion (moving=[{string.Join(",", deadMoving)}], dead=[{string.Join(",", dead)}])",
                deadMoving.Count == 0);
            return keyedRot;
        }

        private static bool TrackKeysMove(Animation a, int t)
        {
            int count = a.TrackGetKeyCount(t);
            for (int k = 1; k < count; k++)
            {
                Variant v0 = a.TrackGetKeyValue(t, 0), v = a.TrackGetKeyValue(t, k);
                bool moved = a.TrackGetType(t) switch
                {
                    Animation.TrackType.Rotation3D => !(QuatAngle(v0.AsQuaternion(), v.AsQuaternion()) <= 1e-4),
                    Animation.TrackType.Position3D => !(v0.AsVector3().DistanceTo(v.AsVector3()) <= 1e-5f),
                    _ => !(MaxAxisErr(v.AsVector3() - v0.AsVector3() + Vector3.One) <= ScaleTolerance),
                };
                if (moved)
                    return true;
            }
            return false;
        }

        private static int MappedIndex(string sourceBone) => Array.FindIndex(SourceProfileToMaster, p => p.Source == sourceBone);

        private void CheckPropSlotsUnskinned()
        {
            var meshes = new List<MeshInstance3D>();
            CollectMeshes(_avatar, meshes);
            var counts = new List<string>();
            var corrupt = new List<string>();
            int total = 0;
            foreach (MeshInstance3D m in meshes)
            {
                if (MeshSkinDefect(m, out bool skinned) is { } d && skinned)
                    corrupt.Add($"{m.Name}: {d}");
            }
            foreach (string bone in PropSlotBones)
            {
                int c = 0;
                foreach (MeshInstance3D m in meshes)
                    c += SkinnedVertices(m, bone);
                counts.Add($"{bone}={c}");
                total += c;
            }
            Check(CauseRig, $"prop slots carry 0 skinned vertices ({string.Join(",", counts)}; {meshes.Count} meshes; corrupt skinned=[{string.Join(";", corrupt)}])",
                total == 0 && meshes.Count > 0 && corrupt.Count == 0);
        }

        /// <summary>base under MasterSkeleton (slots excluded), Scout under ModularSlot_armor, hair under ModularSlot_hair: each needs its own valid skinned mesh.</summary>
        private void CheckRequiredSkins(ModularAvatarAssembler? assembler)
        {
            Node3D? armor = assembler?.GetSlotRoot("armor"), hair = assembler?.GetSlotRoot("hair");
            foreach ((string part, Node? root, string wantName) in new (string, Node?, string)[]
            {
                ("base", _master, _master.Name),
                ("scout", armor, ModularAvatarAssembler.SlotNodePrefix + "armor"),
                ("hair", hair, ModularAvatarAssembler.SlotNodePrefix + "hair"),
            })
            {
                bool ok = PartSkinVerdict(root != null && root.Name == wantName ? root : null, ModularAvatarAssembler.SlotNodePrefix, part != "base", out string detail);
                Check(CauseRig, $"{part}: required part '{wantName}' has >= 1 valid skinned mesh and no corrupt skinned mesh ({detail})", ok);
            }
        }

        public static bool PartSkinVerdict(Node? root, string slotPrefix, bool includeSlots, out string detail)
        {
            if (root == null)
            {
                detail = "part root absent";
                return false;
            }
            var meshes = new List<MeshInstance3D>();
            CollectMeshesExcept(root, meshes, includeSlots ? null : slotPrefix);
            int valid = 0, rigid = 0;
            var defects = new List<string>();
            foreach (MeshInstance3D m in meshes)
            {
                string? d = MeshSkinDefect(m, out bool skinned);
                if (!skinned)
                    rigid++;
                else if (d == null)
                    valid++;
                else
                    defects.Add($"{m.Name}: {d}");
            }
            detail = $"meshes={meshes.Count}, valid_skinned={valid}, rigid={rigid}, defects=[{string.Join("; ", defects)}]";
            return valid > 0 && defects.Count == 0;
        }

        private static void CollectMeshesExcept(Node node, List<MeshInstance3D> into, string? skipPrefix)
        {
            if (node is MeshInstance3D mi)
                into.Add(mi);
            foreach (Node c in node.GetChildren())
            {
                if (skipPrefix != null && c.Name.ToString().StartsWith(skipPrefix, StringComparison.Ordinal))
                    continue;
                CollectMeshesExcept(c, into, skipPrefix);
            }
        }

        /// <summary>Null when the mesh is a valid skinned mesh or rigid (no Skin and no bone arrays); otherwise the first defect.</summary>
        public static string? MeshSkinDefect(MeshInstance3D mesh, out bool skinned)
        {
            ArrayMesh? am = mesh.Mesh as ArrayMesh;
            bool boneFormat = false;
            for (int s = 0; am != null && s < am.GetSurfaceCount(); s++)
                boneFormat |= (am.SurfaceGetFormat(s) & (Mesh.ArrayFormat.FormatBones | Mesh.ArrayFormat.FormatWeights)) != 0;
            skinned = mesh.Skin != null || boneFormat;
            if (!skinned)
                return null;
            if (mesh.Skin == null)
                return "bone arrays without a Skin";
            if (am == null)
                return $"mesh is {mesh.Mesh?.GetType().Name ?? "null"}, not ArrayMesh";
            if (am.GetSurfaceCount() == 0)
                return "0 surfaces";
            Skeleton3D? skel = mesh.GetNodeOrNull<Skeleton3D>(mesh.Skeleton);
            if (skel == null)
                return $"skeleton path '{mesh.Skeleton}' does not resolve to a Skeleton3D";
            int bindCount = mesh.Skin.GetBindCount();
            if (bindCount == 0)
                return "Skin has 0 binds";
            for (int i = 0; i < bindCount; i++)
            {
                string name = mesh.Skin.GetBindName(i);
                int bb = mesh.Skin.GetBindBone(i);
                if (!(string.IsNullOrEmpty(name) ? bb >= 0 && bb < skel.GetBoneCount() : skel.FindBone(name) >= 0))
                    return $"bind {i} '{name}'/{bb} unresolved on '{skel.Name}'";
            }
            for (int s = 0; s < am.GetSurfaceCount(); s++)
            {
                Godot.Collections.Array arrays = am.SurfaceGetArrays(s);
                string? d = SkinArraysDefect(arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length,
                    arrays[(int)Mesh.ArrayType.Bones].AsInt32Array(), arrays[(int)Mesh.ArrayType.Weights].AsFloat32Array(), bindCount);
                if (d != null)
                    return $"surface {s}: {d}";
            }
            return null;
        }

        public static string? SkinArraysDefect(int verts, int[] bones, float[] weights, int bindCount)
        {
            if (verts == 0)
                return "verts == 0";
            if (bones.Length == 0 || weights.Length == 0)
                return $"empty bones({bones.Length})/weights({weights.Length})";
            if (bones.Length != weights.Length)
                return $"bones({bones.Length}) != weights({weights.Length})";
            if (bones.Length % verts != 0)
                return $"bones.Length % verts = {bones.Length % verts}";
            int per = bones.Length / verts;
            if (per != 4 && per != 8)
                return $"per = {per} not in {{4, 8}}";
            for (int j = 0; j < bones.Length; j++)
            {
                if (!float.IsFinite(weights[j]))
                    return $"non-finite weight {weights[j]} at {j}";
                if (bones[j] < 0 || bones[j] >= bindCount)
                    return $"bone index {bones[j]} at {j} outside [0, {bindCount})";
            }
            return null;
        }

        private static int SkinnedVertices(MeshInstance3D mesh, string bone)
        {
            if (mesh.Skin == null || mesh.Mesh is not ArrayMesh am)
                return 0;
            Skeleton3D? skel = mesh.GetNodeOrNull<Skeleton3D>(mesh.Skeleton);
            var binds = new HashSet<int>();
            for (int i = 0; i < mesh.Skin.GetBindCount(); i++)
            {
                string name = mesh.Skin.GetBindName(i);
                if (name == bone || (string.IsNullOrEmpty(name) && skel != null && skel.GetBoneName(mesh.Skin.GetBindBone(i)) == bone))
                    binds.Add(i);
            }
            if (binds.Count == 0)
                return 0;
            int count = 0;
            for (int s = 0; s < am.GetSurfaceCount(); s++)
            {
                Godot.Collections.Array arrays = am.SurfaceGetArrays(s);
                int[] bones = arrays[(int)Mesh.ArrayType.Bones].AsInt32Array();
                float[] weights = arrays[(int)Mesh.ArrayType.Weights].AsFloat32Array();
                int verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length;
                if (verts == 0 || bones.Length != weights.Length || bones.Length % verts != 0)
                    continue;
                int per = bones.Length / verts;
                for (int v = 0; v < verts; v++)
                {
                    for (int j = 0; j < per; j++)
                    {
                        if (weights[v * per + j] > 0f && binds.Contains(bones[v * per + j]))
                        {
                            count++;
                            break;
                        }
                    }
                }
            }
            return count;
        }

        private static float Bend(Skeleton3D skel, string[] chain, bool rest)
        {
            var pts = new Vector3[3];
            for (int i = 0; i < 3; i++)
            {
                int b = skel.FindBone(chain[i]);
                if (b < 0)
                    return float.NaN;
                pts[i] = (rest ? skel.GetBoneGlobalRest(b) : skel.GetBoneGlobalPose(b)).Origin;
            }
            return BendDeg(pts[0], pts[1], pts[2]);
        }

        private float BendFrom(Transform3D[] global, string[] chain)
        {
            int a = _master.FindBone(chain[0]), f = _master.FindBone(chain[1]), h = _master.FindBone(chain[2]);
            return a < 0 || f < 0 || h < 0 ? float.NaN : BendDeg(global[a].Origin, global[f].Origin, global[h].Origin);
        }

        /// <summary>The contract's coordinate-free elbow angle: angle(normalize(ForeArm - Arm), normalize(Hand - ForeArm)).</summary>
        public static float BendDeg(Vector3 arm, Vector3 foreArm, Vector3 hand) =>
            Mathf.RadToDeg((foreArm - arm).Normalized().AngleTo((hand - foreArm).Normalized()));

        // NaN never wins Mathf.Max silently: it poisons the running max so the gate fails.
        private static float NanMax(float a, float b) => float.IsNaN(a) || float.IsNaN(b) ? float.PositiveInfinity : Mathf.Max(a, b);
        private static float NanMin(float a, float b) => float.IsNaN(a) || float.IsNaN(b) ? float.NegativeInfinity : Mathf.Min(a, b);

        /// <summary>Exact (unrounded) key times of every enabled, keyed 3D bone track that targets <paramref name="skel"/>.</summary>
        public static List<double> KeyTimes(Animation anim, Node? root, Skeleton3D skel)
        {
            var times = new SortedSet<double>();
            for (int t = 0; t < anim.GetTrackCount(); t++)
            {
                if (!IsLiveBoneTrack(anim, t, root, skel))
                    continue;
                for (int k = 0; k < anim.TrackGetKeyCount(t); k++)
                    times.Add(anim.TrackGetKeyTime(t, k));
            }
            return new List<double>(times);
        }

        public static string? KeyTimesDefect(IReadOnlyList<double> keys, double length, Animation.LoopModeEnum loop)
        {
            if (!(length > 0))
                return $"anim.Length {length:R} <= 0";
            if (keys.Count < 2)
                return $"{keys.Count} key time(s) < 2";
            if (!(Math.Abs(keys[0]) <= 1e-9))
                return $"first key t={keys[0]:R} != 0";
            if (!(Math.Abs(keys[^1] - length) <= SeekToleranceS))
                return $"last key t={keys[^1]:R} != anim.Length {length:R}";
            return loop == Animation.LoopModeEnum.None ? "LoopMode None (cyclic clip required)" : null;
        }

        /// <summary>Seeks the paused player to exactly <paramref name="t"/> and returns CurrentAnimationPosition (NaN when the clip is no longer assigned).</summary>
        private static double SeekExact(AnimationPlayer player, string name, double t)
        {
            if (player.AssignedAnimation != name)
            {
                player.Play(name, 0);
                player.Pause();
            }
            player.Seek(t, true);
            return player.AssignedAnimation == name ? player.CurrentAnimationPosition : double.NaN;
        }

        private void CaptureMasterSnapshot()
        {
            int n = _master.GetBoneCount();
            var local = new Transform3D[n];
            var global = new Transform3D[n];
            for (int b = 0; b < n; b++)
            {
                local[b] = _master.GetBonePose(b);
                global[b] = _master.GetBoneGlobalPose(b);
            }
            _masterSnapshot = local;
            _masterGlobalSnapshot = global;
        }

        /// <summary>Waits for the master's next skeleton_updated (emitted after every SkeletonModifier3D ran); caller subscribes <see cref="CaptureMasterSnapshot"/>.</summary>
        private async Task<bool> ObserveMaster(Skeleton3D? source)
        {
            // Contract v2.2 names this call; the snapshot itself comes from skeleton_updated, after every modifier ran.
#pragma warning disable CS0618
            source?.ForceUpdateAllBoneTransforms();
            _masterSnapshot = null;
            _master.ForceUpdateAllBoneTransforms();
#pragma warning restore CS0618
            for (int f = 0; f < 4 && _masterSnapshot == null; f++)
                await NextFrames(1);
            return _masterSnapshot != null && _masterGlobalSnapshot != null;
        }

        /// <summary>
        /// Proves the post-modifier read path on this engine before trusting it: a built-in LookAtModifier3D aims LeftForeArm at a
        /// target ~90 deg off its rest direction, and the skeleton_updated snapshot must show the aimed pose, not the pre-modifier one.
        /// </summary>
        private async Task SnapshotSelfTest()
        {
            int fa = _master.FindBone("LeftForeArm");
            if (!Check(CauseSnapshot, "snapshot self-test bone LeftForeArm exists", fa >= 0))
                return;
            Transform3D before = _master.GetBoneGlobalPose(fa);
            Vector3 boneDir = before.Basis.Y.Normalized();
            Vector3 side = boneDir.Cross(Vector3.Up).LengthSquared() > 1e-4f ? boneDir.Cross(Vector3.Up).Normalized() : boneDir.Cross(Vector3.Right).Normalized();
            Vector3 targetLocal = before.Origin + side * 0.5f;
            var target = new Node3D { Name = "SnapshotProbeTarget" };
            _master.AddChild(target);
            target.Position = targetLocal;
            var probe = new LookAtModifier3D
            {
                Name = "SnapshotProbeModifier",
                BoneName = "LeftForeArm",
                ForwardAxis = SkeletonModifier3D.BoneAxis.PlusY,
                PrimaryRotationAxis = Vector3.Axis.Z,
                UseSecondaryRotation = true,
                Duration = 0f,
            };
            _master.AddChild(probe);
            probe.TargetNode = probe.GetPathTo(target);
            _master.SkeletonUpdated += CaptureMasterSnapshot;
            bool seen;
            try
            {
                seen = await ObserveMaster(null) && await ObserveMaster(null);
            }
            finally
            {
                _master.SkeletonUpdated -= CaptureMasterSnapshot;
                _master.RemoveChild(probe);
                probe.QueueFree();
                target.QueueFree();
            }
            Vector3 want = (targetLocal - before.Origin).Normalized();
            float preDeg = Mathf.RadToDeg(boneDir.AngleTo(want));
            float postDeg = seen ? Mathf.RadToDeg(_masterGlobalSnapshot![fa].Basis.Y.Normalized().AngleTo(want)) : float.NaN;
            _master.ResetBonePoses();
            Metric("snapshot_selftest_deg", $"pre={preDeg:F2},post={postDeg:F2}");
            Check(CauseSnapshot, $"skeleton_updated snapshot shows the post-modifier pose (LeftForeArm aim error {postDeg:F2} deg <= 2, pre-modifier {preDeg:F2} deg >= 20)",
                seen && postDeg <= 2f && preDeg >= 20f);
        }

        private static string BareClip(string name) => name.Contains('/') ? name[(name.LastIndexOf('/') + 1)..] : name;

        /// <summary>The HumanoidAnimPack library is built from bytes (no ResourcePath), so it is named by the SHA it was loaded from.</summary>
        private static string LibraryPath(AnimationPlayer p)
        {
            string current = p.CurrentAnimation;
            if (string.IsNullOrEmpty(current) || !p.HasAnimation(current))
                return "";
            StringName lib = p.FindAnimationLibrary(p.GetAnimation(current));
            if (!p.HasAnimationLibrary(lib))
                return "";
            AnimationLibrary l = p.GetAnimationLibrary(lib);
            return l == HumanoidAnimPack.Shared() ? PackLabel(HumanoidAnimPack.LoadedSha) : l.ResourcePath;
        }

        private static string PackLabel(string sha) => $"HumanoidAnimPack@{sha}";
        /// <summary>Always the 9-clip library: a refused pack (the old .res fallback) is a failure here, never a pass.</summary>
        private static string ExpectedLibrary => PackLabel(HumanoidAnimPack.LibrarySha);

        private static bool DrivesSkeleton(AnimationPlayer p, Skeleton3D skel)
        {
            string current = p.CurrentAnimation;
            if (string.IsNullOrEmpty(current) || !p.HasAnimation(current))
                return false;
            Animation anim = p.GetAnimation(current);
            Node? root = p.GetNodeOrNull(p.RootNode);
            for (int t = 0; t < anim.GetTrackCount(); t++)
            {
                if (IsLiveBoneTrack(anim, t, root, skel))
                    return true;
            }
            return false;
        }

        public static List<AnimationPlayer> DriversOf(List<AnimationPlayer> playing, Skeleton3D skel) => playing.FindAll(p => DrivesSkeleton(p, skel));

        /// <summary>Enabled, keyed, 3D transform track whose node is <paramref name="skel"/> and whose subname is one of its bones.</summary>
        public static bool IsLiveBoneTrack(Animation anim, int t, Node? root, Skeleton3D skel) =>
            anim.TrackIsEnabled(t) && anim.TrackGetKeyCount(t) > 0 &&
            anim.TrackGetType(t) is Animation.TrackType.Position3D or Animation.TrackType.Rotation3D or Animation.TrackType.Scale3D &&
            TrackBone(anim, t, root, skel) >= 0;

        private static int TrackBone(Animation anim, int t, Node? root, Skeleton3D skel)
        {
            NodePath path = anim.TrackGetPath(t);
            if (root == null || root.GetNodeOrNull(new NodePath(path.GetConcatenatedNames())) != skel)
                return -1;
            string bone = path.GetConcatenatedSubNames();
            return string.IsNullOrEmpty(bone) ? -1 : skel.FindBone(bone);
        }

        private static void CollectPlaying(Node node, List<AnimationPlayer> into)
        {
            if (node is AnimationPlayer p && p.IsPlaying())
                into.Add(p);
            foreach (Node c in node.GetChildren())
                CollectPlaying(c, into);
        }

        private static T? FindNamed<T>(Node node, string name) where T : Node
        {
            if (node is T hit && node.Name == name)
                return hit;
            foreach (Node c in node.GetChildren())
            {
                if (FindNamed<T>(c, name) is { } found)
                    return found;
            }
            return null;
        }

        private static Dictionary<string, string>? ReadSourceProfileMap(GodotObject? modifier)
        {
            if (modifier == null)
                return null;
            const System.Reflection.BindingFlags flags = System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic |
                System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.Static;
            Type type = modifier.GetType();
            object? raw = type.GetProperty(nameof(SourceProfileToMaster), flags)?.GetValue(modifier) ??
                type.GetField(nameof(SourceProfileToMaster), flags)?.GetValue(modifier);
            if (raw == null && modifier.Get(nameof(SourceProfileToMaster)) is { VariantType: Variant.Type.Dictionary } v)
                raw = v.AsGodotDictionary();
            var map = new Dictionary<string, string>(StringComparer.Ordinal);
            switch (raw)
            {
                case Godot.Collections.Dictionary gd:
                    foreach (KeyValuePair<Variant, Variant> kv in gd)
                        map[kv.Key.AsString()] = kv.Value.AsString();
                    return map;
                case IEnumerable<KeyValuePair<string, string>> pairs:
                    foreach (KeyValuePair<string, string> kv in pairs)
                        map[kv.Key] = kv.Value;
                    return map;
                case IEnumerable<(string, string)> tuples:
                    foreach ((string k, string val) in tuples)
                        map[k] = val;
                    return map;
                default:
                    return null;
            }
        }

        private static string? ManifestSha(JsonObject? manifest, string file)
        {
            string stem = System.IO.Path.GetFileNameWithoutExtension(file);
            JsonNode? entry = manifest?["files"] is JsonObject files ? files[file] : null;
            return (entry is JsonObject eo ? Str(eo, "sha256") : entry is JsonValue ev && ev.TryGetValue(out string? es) ? es : null) ??
                Str(manifest, stem + "_sha256") ?? Str(manifest, stem + "_glb_sha256");
        }

        private static string? Str(JsonObject? obj, string key) =>
            obj != null && obj.TryGetPropertyValue(key, out JsonNode? n) && n is JsonValue v && v.TryGetValue(out string? s) ? s : null;

        public static bool IsHexSha256(string? s)
        {
            if (s is not { Length: 64 })
                return false;
            foreach (char c in s)
            {
                if (!(c is >= '0' and <= '9' or >= 'a' and <= 'f' or >= 'A' and <= 'F'))
                    return false;
            }
            return true;
        }

        public static bool ShaEq(string? a, string? b) => IsHexSha256(a) && IsHexSha256(b) && string.Equals(a, b, StringComparison.OrdinalIgnoreCase);

        /// <summary>Rotation angle between two quaternions, precise near zero (Quaternion.AngleTo's acos loses everything under ~3e-4 rad in float).</summary>
        public static double QuatAngle(Quaternion a, Quaternion b)
        {
            Quaternion d = a.Normalized().Inverse() * b.Normalized();
            double v = Math.Sqrt((double)d.X * d.X + (double)d.Y * d.Y + (double)d.Z * d.Z);
            return 2.0 * Math.Atan2(v, Math.Abs((double)d.W));
        }

        private static (float Deg, int Worst) MaxOverNonArm(Func<int, double> angleRad)
        {
            float max = 0f;
            int worst = -1;
            foreach (int i in NonArmPairs)
            {
                float d = (float)Mathf.RadToDeg(angleRad(i));
                if (!(d <= max))
                {
                    max = float.IsNaN(d) ? float.PositiveInfinity : d;
                    worst = i;
                }
            }
            return (max, worst);
        }

        public static (float Deg, int Worst) NonArmRestDeg(Quaternion[] tgtRestW, Quaternion[] tgtW) =>
            MaxOverNonArm(i => QuatAngle(tgtRestW[i], tgtW[i]));

        public static (float Deg, int Worst) NonArmDeltaDeg(Quaternion[] srcRestW, Quaternion[] srcW, Quaternion[] tgtRestW, Quaternion[] tgtW) =>
            MaxOverNonArm(i => QuatAngle(srcW[i].Normalized() * srcRestW[i].Normalized().Inverse(), tgtW[i].Normalized() * tgtRestW[i].Normalized().Inverse()));

        /// <summary>Elevation above the horizontal plane, singularity-free; NaN for vectors of length <= 1e-4 m.</summary>
        public static float ElevDeg(Vector3 v) =>
            v.Length() > MinPostureVectorM ? Mathf.RadToDeg(Mathf.Atan2(v.Y, Mathf.Sqrt(v.X * v.X + v.Z * v.Z))) : float.NaN;

        /// <summary>Sagittal lean toward horizontal forward, measured from Up; NaN for short vectors or a degenerate forward.</summary>
        public static float SagDeg(Vector3 v, Vector3 fwd) =>
            v.Length() > MinPostureVectorM && fwd.Length() > MinPostureVectorM ? Mathf.RadToDeg(Mathf.Atan2(v.Dot(fwd), v.Dot(Vector3.Up))) : float.NaN;

        public static float WrapDeg(float d) => Mathf.Wrap(d, -180f, 180f);

        public static float FootPitchDiffDeg(Vector3 toeMinusFoot, Vector3 restToeMinusFoot) =>
            Mathf.Abs(WrapDeg(ElevDeg(toeMinusFoot) - ElevDeg(restToeMinusFoot)));

        public static float ToeDyMm(Vector3 toeMinusFoot, Vector3 restToeMinusFoot) => Mathf.Abs(toeMinusFoot.Y - restToeMinusFoot.Y) * 1000f;

        public static float SagParityDeg(Vector3 tgt, Vector3 tgtRest, Vector3 src, Vector3 srcRest, Vector3 fwd) =>
            Mathf.Abs(WrapDeg(WrapDeg(SagDeg(tgt, fwd) - SagDeg(tgtRest, fwd)) - WrapDeg(SagDeg(src, fwd) - SagDeg(srcRest, fwd))));

        public static Vector3 LeftAxis(Vector3 leftArmRest, Vector3 rightArmRest)
        {
            Vector3 d = leftArmRest - rightArmRest;
            d.Y = 0f;
            return d.Length() > MinPostureVectorM ? d.Normalized() : NaN3;
        }

        public static float HandLateralM(Vector3 hand, Vector3 hips, Vector3 leftAxis) => (hand - hips).Dot(leftAxis);

        /// <summary>Rotation vector (axis * angle) in degrees, shortest arc.</summary>
        private static Vector3 RotVecDeg(Quaternion q)
        {
            q = q.Normalized();
            if (q.W < 0)
                q = -q;
            var xyz = new Vector3(q.X, q.Y, q.Z);
            float v = xyz.Length();
            return v < 1e-9f ? xyz * Mathf.RadToDeg(2f) : xyz / v * Mathf.RadToDeg(2f * Mathf.Atan2(v, q.W));
        }

        private static float MaxAxisErr(Vector3 scale) =>
            Mathf.Max(Mathf.Abs(scale.X - 1f), Mathf.Max(Mathf.Abs(scale.Y - 1f), Mathf.Abs(scale.Z - 1f))) is var e && float.IsNaN(e) ? float.PositiveInfinity : e;

        public static Vector3 WorldDelta(Transform3D skeletonGlobal, Transform3D boneRest, Transform3D bonePose) =>
            (skeletonGlobal * bonePose).Origin - (skeletonGlobal * boneRest).Origin;

        public static float HipsScaleWorld(Transform3D srcGlobal, Transform3D srcHipsRest, Transform3D tgtGlobal, Transform3D tgtHipsRest)
        {
            float sy = (srcGlobal.Basis * srcHipsRest.Origin).Y;
            return Mathf.Abs(sy) > 1e-6f ? (tgtGlobal.Basis * tgtHipsRest.Origin).Y / sy : float.NaN;
        }

        public static (float LocM, float RotRad, float ScaleErr) PropError(Transform3D rest, Transform3D pose) =>
            (pose.Origin.DistanceTo(rest.Origin), (float)QuatAngle(rest.Basis.GetRotationQuaternion(), pose.Basis.GetRotationQuaternion()), MaxAxisErr(pose.Basis.Scale));

        public sealed class MotionReport
        {
            public int Keys;
            public float MaxDiffDeg;
            public string Worst = "";
            public readonly List<string> Static = new(), Variance = new(), Info = new(), SourceGroups = new();
        }

        private static readonly (string Group, string[] Bones)[] SourceMotionGroups =
        {
            ("legs", new[] { "LeftUpperLeg", "LeftLowerLeg", "RightUpperLeg", "RightLowerLeg" }),
            ("feet", new[] { "LeftFoot", "RightFoot" }),
            ("hips", new[] { "Hips" }),
            ("arms", new[] { "LeftUpperArm", "LeftLowerArm", "RightUpperArm", "RightLowerArm" }),
            ("spine", new[] { "Spine", "Chest", "UpperChest" }),
        };

        private static readonly (string Group, string[] Bones)[] VarianceGroups =
        {
            ("Shoulders", new[] { "LeftShoulder", "RightShoulder" }),
            ("Spine/Spine02", new[] { "UpperChest", "Spine" }),
            ("Hands", new[] { "LeftHand", "RightHand" }),
            ("Legs", new[] { "LeftUpperLeg", "LeftLowerLeg", "RightUpperLeg", "RightLowerLeg" }),
            ("Feet", new[] { "LeftFoot", "RightFoot" }),
        };

        /// <summary>
        /// Per-key world rotations of the 22 mapped pairs (index = SourceProfileToMaster): excursion qWorld(t)*qWorld(0)^-1 must match between
        /// source and master, the source must move (Idle: any; Walk/Run: legs, feet, hips, arms, spine), and every source axis range above
        /// 0.5 deg in the variance groups must be kept on the master (ratio in [0.90, 1.10] and diff <= 0.5 deg).
        /// </summary>
        public static MotionReport EvaluateMotion(string clip, IReadOnlyList<Quaternion[]> src, IReadOnlyList<Quaternion[]> tgt, IReadOnlyList<float> srcHipsTravelM)
        {
            var r = new MotionReport { Keys = Math.Min(src.Count, tgt.Count) };
            int n = SourceProfileToMaster.Length;
            if (r.Keys == 0)
            {
                r.MaxDiffDeg = float.PositiveInfinity;
                r.Static.Add("0 keys observed");
                r.Variance.Add("0 keys observed");
                return r;
            }
            var exc = new float[n];
            var sMin = new Vector3[n];
            var sMax = new Vector3[n];
            var tMin = new Vector3[n];
            var tMax = new Vector3[n];
            for (int i = 0; i < n; i++)
            {
                sMin[i] = tMin[i] = Vector3.One * float.PositiveInfinity;
                sMax[i] = tMax[i] = Vector3.One * float.NegativeInfinity;
            }
            for (int k = 0; k < r.Keys; k++)
            {
                for (int i = 0; i < n; i++)
                {
                    Quaternion ds = src[k][i].Normalized() * src[0][i].Normalized().Inverse();
                    Quaternion dt = tgt[k][i].Normalized() * tgt[0][i].Normalized().Inverse();
                    float diff = (float)Mathf.RadToDeg(QuatAngle(ds, dt));
                    if (!(diff <= r.MaxDiffDeg))
                    {
                        r.MaxDiffDeg = float.IsNaN(diff) ? float.PositiveInfinity : diff;
                        r.Worst = $"{SourceProfileToMaster[i].Source}->{SourceProfileToMaster[i].Master}@k{k}";
                    }
                    exc[i] = NanMax(exc[i], (float)Mathf.RadToDeg(QuatAngle(Quaternion.Identity, ds)));
                    Vector3 vs = RotVecDeg(ds), vt = RotVecDeg(dt);
                    sMin[i] = sMin[i].Min(vs);
                    sMax[i] = sMax[i].Max(vs);
                    tMin[i] = tMin[i].Min(vt);
                    tMax[i] = tMax[i].Max(vt);
                }
            }
            float travelMm = 0f;
            foreach (float m in srcHipsTravelM)
                travelMm = NanMax(travelMm, m * 1000f);
            float Group(string[] bones)
            {
                float g = 0f;
                foreach (string b in bones)
                    g = NanMax(g, exc[MappedIndex(b)]);
                return g;
            }
            if (clip == "Idle")
            {
                float any = travelMm;
                for (int i = 0; i < n; i++)
                    any = NanMax(any, exc[i]);
                r.SourceGroups.Add($"any={any:F4}");
                if (!(any > IdleMinMotion))
                    r.Static.Add($"Idle source max excursion {any:F4} deg|mm <= {IdleMinMotion}");
            }
            else
            {
                foreach ((string group, string[] bones) in SourceMotionGroups)
                {
                    float g = group == "hips" ? NanMax(Group(bones), travelMm) : Group(bones);
                    r.SourceGroups.Add($"{group}={g:F3}");
                    if (!(g > MinSourceMotionDeg) || float.IsInfinity(g))
                        r.Static.Add($"{group}={g:F4}");
                }
            }
            foreach ((string group, string[] bones) in VarianceGroups)
            {
                Vector3 gs = Vector3.Zero, gt = Vector3.Zero;
                foreach (string b in bones)
                {
                    int i = MappedIndex(b);
                    Vector3 sr = sMax[i] - sMin[i], tr = tMax[i] - tMin[i];
                    gs = gs.Max(sr);
                    gt = gt.Max(tr);
                    for (int a = 0; a < 3; a++)
                    {
                        if (!(sr[a] > MotionToleranceDeg))
                            continue;
                        float ratio = tr[a] / sr[a];
                        if (!(ratio >= 0.90f && ratio <= 1.10f && Mathf.Abs(tr[a] - sr[a]) <= MotionToleranceDeg))
                            r.Variance.Add($"{group}:{b}.{"XYZ"[a]} src={sr[a]:F3} tgt={tr[a]:F3}");
                    }
                }
                r.Info.Add($"{group}:src=({gs.X:F2},{gs.Y:F2},{gs.Z:F2}),tgt=({gt.X:F2},{gt.Y:F2},{gt.Z:F2})");
            }
            return r;
        }

        // ---- ATLAS_VERIFY_CANDIDATE_SELFTEST=1: positive controls + the 9 adversarial cases, run through the same gate functions candidate mode uses.

        public const string SelfTestEnv = "ATLAS_VERIFY_CANDIDATE_SELFTEST";
        private const string CauseSelfTest = "candidate_selftest";
        private bool _probe;

        public static bool SelfTestRequested() => OS.GetEnvironment(SelfTestEnv) == "1";

        private bool Expect(string name, bool ok) => Check(CauseSelfTest, name, ok);

        private async Task RunSelfTest()
        {
            GD.Print($"{Tag} MODE candidate-selftest (9 adversarial cases + positive controls)");
            string hex = Hex(SHA256.HashData(System.Text.Encoding.UTF8.GetBytes("atlas")));
            string z64 = new('z', 64);
            Expect("case1 positive: identical hex sha256 pair (mixed case) passes ShaEq", ShaEq(hex, hex.ToUpperInvariant()));
            Expect("case1: \"z\"*64 pair fails ShaEq", !ShaEq(z64, z64));
            Expect("case1: one-sided non-hex (hex vs 'g'-tail) fails ShaEq", !ShaEq(hex, hex[..63] + "g") && !ShaEq(hex[..63] + "g", hex[..63] + "g"));
            Expect("case1: non-ASCII digits and 63/65-char strings fail IsHexSha256", !IsHexSha256(new string('٣', 64)) && !IsHexSha256(hex[..63]) && !IsHexSha256(hex + "0"));

            var rig = new Node3D { Name = "SelfTestRig" };
            AddChild(rig);
            var skel = new Skeleton3D { Name = "SelfTestSkeleton" };
            rig.AddChild(skel);
            skel.AddBone("Hips");
            skel.AddBone("Spine");
            skel.SetBoneParent(1, 0);
            skel.SetBoneRest(1, new Transform3D(Basis.Identity, new Vector3(0, 0.1f, 0)));
            skel.ResetBonePoses();
            try
            {
                const float len = 0.7f;
                double third = 1.0 / 3.0;
                Animation good = SelfTestAnim(len, new[] { 0.0, third, len }, enabled: true, Animation.LoopModeEnum.Linear, "Hips");
                AnimationPlayer pGood = SelfTestPlayer(rig, "PlayerGood", good);
                AnimationPlayer pGood2 = SelfTestPlayer(rig, "PlayerGood2", SelfTestAnim(len, new[] { 0.0, len }, true, Animation.LoopModeEnum.Linear, "Spine"));
                AnimationPlayer pDisabled = SelfTestPlayer(rig, "PlayerDisabled", SelfTestAnim(len, new[] { 0.0, len }, false, Animation.LoopModeEnum.Linear, "Hips"));
                AnimationPlayer pZero = SelfTestPlayer(rig, "PlayerZeroKey", SelfTestAnim(len, Array.Empty<double>(), true, Animation.LoopModeEnum.Linear, "Hips"));
                AnimationPlayer pBadBone = SelfTestPlayer(rig, "PlayerBadBone", SelfTestAnim(len, new[] { 0.0, len }, true, Animation.LoopModeEnum.Linear, "NoSuchBone"));
                await NextFrames(2);

                List<double> keys = KeyTimes(good, rig, skel);
                Expect($"case2 positive: exact keys [0, 1/3, Length] on a cyclic clip pass (keys=[{string.Join(",", keys.ConvertAll(k => k.ToString("R")))}])",
                    KeyTimesDefect(keys, good.Length, good.LoopMode) == null);
                Expect("case2: KeyTimes keeps the unrounded 1/3 timestamp (|t-1/3| <= 1e-12, differs from Math.Round(t,6) by > 1e-7)",
                    keys.Count == 3 && Math.Abs(keys[1] - third) <= 1e-12 && Math.Abs(keys[1] - Math.Round(keys[1], 6)) > 1e-7);
                Expect($"case2: .25-only clip fails ({KeyTimesDefect(new[] { 0.25 }, 0.25, Animation.LoopModeEnum.Linear)})",
                    KeyTimesDefect(new[] { 0.25 }, 0.25, Animation.LoopModeEnum.Linear) != null);
                Expect($"case2: missing t=0 fails ({KeyTimesDefect(new[] { 0.25, 1.0 }, 1.0, Animation.LoopModeEnum.Linear)})",
                    KeyTimesDefect(new[] { 0.25, 1.0 }, 1.0, Animation.LoopModeEnum.Linear) != null);
                Expect($"case2: last key short of anim.Length fails ({KeyTimesDefect(new[] { 0.0, 1.0 - 1e-4 }, 1.0, Animation.LoopModeEnum.Linear)})",
                    KeyTimesDefect(new[] { 0.0, 1.0 - 1e-4 }, 1.0, Animation.LoopModeEnum.Linear) != null);
                Expect("case2: non-cyclic clip and zero-length clip fail",
                    KeyTimesDefect(new[] { 0.0, 1.0 }, 1.0, Animation.LoopModeEnum.None) != null && KeyTimesDefect(new[] { 0.0, 0.0 }, 0.0, Animation.LoopModeEnum.Linear) != null);

                Animation.LoopModeEnum loop = good.LoopMode;
                double posEnd, posLooping;
                Quaternion endPose;
                good.LoopMode = Animation.LoopModeEnum.None;
                try
                {
                    posEnd = SeekExact(pGood, "Walk", keys[^1]);
                    endPose = skel.GetBonePoseRotation(0);
                }
                finally
                {
                    good.LoopMode = loop;
                }
                posLooping = SeekExact(pGood, "Walk", keys[^1]);
                double endAngle = QuatAngle(Quaternion.Identity, endPose);
                GD.Print($"{Tag} INFO selftest seek t=Length={keys[^1]:R}: LoopMode=None pos={posEnd:R} pose_angle={endAngle:F6} rad (keyed {len}); LoopMode=Linear pos={posLooping:R}");
                Expect($"case2: Seek(t == anim.Length, true) under temporary LoopMode=None lands within 1e-6 (pos={posEnd:R}) and evaluates the last key pose ({endAngle:F6} rad vs {len})",
                    Math.Abs(posEnd - keys[^1]) <= SeekToleranceS && Math.Abs(endAngle - len) <= 1e-3);
                Expect("case2: the clip's LoopMode is restored after the exact-end seek", good.LoopMode == Animation.LoopModeEnum.Linear);

                pGood.Play("Walk");
                await NextFrames(1);
                var all = new List<AnimationPlayer> { pGood, pDisabled, pZero, pBadBone };
                Expect("case3 positive: an enabled keyed bone track drives the skeleton and is the single driver", DrivesSkeleton(pGood, skel) && DriversOf(all, skel).Count == 1);
                Expect("case3: disabled track does not count as driving", !DrivesSkeleton(pDisabled, skel));
                Expect("case3: 0-key track does not count as driving", !DrivesSkeleton(pZero, skel));
                Expect("case3: track on a bone the skeleton lacks does not count as driving", !DrivesSkeleton(pBadBone, skel));
                Expect($"case3: two playing players driving the skeleton break the single-driver rule ({DriversOf(new List<AnimationPlayer> { pGood, pGood2 }, skel).Count} != 1)",
                    DriversOf(new List<AnimationPlayer> { pGood, pGood2 }, skel).Count != 1);
                Expect("case3: KeyTimes ignores disabled and 0-key tracks", KeyTimes(pDisabled.GetAnimation("Walk"), rig, skel).Count == 0 && KeyTimes(pZero.GetAnimation("Walk"), rig, skel).Count == 0);

                SelfTestMotion();
                SelfTestHipsAndProps();
                SelfTestSkin(skel);
                SelfTestUnmeasured();
                SelfTestPosture();
            }
            finally
            {
                RemoveChild(rig);
                rig.QueueFree();
            }
        }

        private static Animation SelfTestAnim(float length, double[] times, bool enabled, Animation.LoopModeEnum loop, string bone)
        {
            var a = new Animation { Length = length, LoopMode = loop };
            int t = a.AddTrack(Animation.TrackType.Rotation3D);
            a.TrackSetPath(t, $"SelfTestSkeleton:{bone}");
            foreach (double time in times)
                a.RotationTrackInsertKey(t, time, new Quaternion(Vector3.Up, (float)time));
            a.TrackSetEnabled(t, enabled);
            return a;
        }

        private static AnimationPlayer SelfTestPlayer(Node3D rig, string name, Animation anim)
        {
            var lib = new AnimationLibrary();
            lib.AddAnimation("Walk", anim);
            var p = new AnimationPlayer { Name = name };
            rig.AddChild(p);
            p.RootNode = "..";
            p.AddAnimationLibrary("", lib);
            p.Play("Walk");
            return p;
        }

        private void SelfTestMotion()
        {
            int n = SourceProfileToMaster.Length;
            var moving = new List<Quaternion[]>();
            for (int k = 0; k < 5; k++)
            {
                var q = new Quaternion[n];
                for (int i = 0; i < n; i++)
                {
                    float deg = 12f * Mathf.Sin(k * 1.3f + i);
                    q[i] = new Quaternion(Vector3.Right, Mathf.DegToRad(deg)) * new Quaternion(Vector3.Up, Mathf.DegToRad(0.6f * deg)) * new Quaternion(Vector3.Back, Mathf.DegToRad(0.4f * deg));
                }
                moving.Add(q);
            }
            var travel = new List<float> { 0f, 0.01f, 0.02f, 0.01f, 0f };
            MotionReport pos = EvaluateMotion("Walk", moving, moving, travel);
            Expect($"case4 positive: matched moving rigs pass motion signature (diff {pos.MaxDiffDeg:F4}, static=[{string.Join(",", pos.Static)}], variance=[{string.Join(",", pos.Variance)}])",
                pos.MaxDiffDeg <= MotionToleranceDeg && pos.Static.Count == 0 && pos.Variance.Count == 0);

            var frozenLegs = new List<Quaternion[]>();
            foreach (Quaternion[] q in moving)
            {
                var c = (Quaternion[])q.Clone();
                foreach (string b in new[] { "LeftUpperLeg", "LeftLowerLeg", "RightUpperLeg", "RightLowerLeg", "LeftFoot", "RightFoot", "LeftToes", "RightToes" })
                    c[MappedIndex(b)] = moving[0][MappedIndex(b)];
                frozenLegs.Add(c);
            }
            MotionReport elbowsOnly = EvaluateMotion("Run", moving, frozenLegs, travel);
            Expect($"case4: elbows-only modifier with frozen legs fails 22-bone excursion and variance (diff {elbowsOnly.MaxDiffDeg:F3} at {elbowsOnly.Worst}; lacking {elbowsOnly.Variance.Count})",
                elbowsOnly.MaxDiffDeg > MotionToleranceDeg && elbowsOnly.Variance.Count > 0);

            var still = new List<Quaternion[]>();
            for (int k = 0; k < 5; k++)
                still.Add((Quaternion[])moving[0].Clone());
            var noTravel = new List<float> { 0f, 0f, 0f, 0f, 0f };
            Expect("case4: two static rigs fail the non-static source check (Walk and Idle)",
                EvaluateMotion("Walk", still, still, noTravel).Static.Count > 0 && EvaluateMotion("Idle", still, still, noTravel).Static.Count > 0);
        }

        private void SelfTestHipsAndProps()
        {
            var rest = new Transform3D(Basis.Identity, new Vector3(0, 1f, 0));
            var pose = new Transform3D(Basis.Identity, new Vector3(0.001f, 1f, 0));
            var yaw90 = new Transform3D(new Basis(Vector3.Up, Mathf.Pi / 2f), Vector3.Zero);
            float aligned = WorldDelta(Transform3D.Identity, rest, pose).DistanceTo(WorldDelta(Transform3D.Identity, rest, pose) * HipsScaleWorld(Transform3D.Identity, rest, Transform3D.Identity, rest));
            float scale = HipsScaleWorld(yaw90, rest, Transform3D.Identity, rest);
            float rotated = WorldDelta(Transform3D.Identity, rest, pose).DistanceTo(WorldDelta(yaw90, rest, pose) * scale);
            Expect($"case5 positive: aligned skeletons with the same 1 mm local Hips delta drift {aligned * 1000f:F4} mm <= 0.1", aligned <= HipsDriftToleranceM);
            Expect($"case5: 90 deg rotated SourceSkeleton with the same 1 mm local Hips delta drifts {rotated * 1000f:F4} mm (~1.414) in world space and fails",
                rotated > HipsDriftToleranceM && Mathf.Abs(rotated * 1000f - 1.41421f) <= 0.01f);

            (float l0, float r0, float s0) = PropError(rest, rest);
            (float l1, float r1, float s1) = PropError(rest, new Transform3D(new Basis(Vector3.Right, 1e-3f), rest.Origin));
            Expect($"case6 positive: untouched prop slot has 0 loc/rot/scale error ({l0:E1}, {r0:E1}, {s0:E1})", l0 <= NonHipsLocToleranceM && r0 <= PropRotToleranceRad && s0 <= ScaleTolerance);
            Expect($"case6: pure 1e-3 rad prop rotation (0 translation) fails rotation invariance ({r1:E2} rad > {PropRotToleranceRad:E0})",
                l1 <= NonHipsLocToleranceM && s1 <= ScaleTolerance && r1 > PropRotToleranceRad);
        }

        private void SelfTestSkin(Skeleton3D skel)
        {
            int[] bones4 = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
            float[] w4 = { 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0 };
            Expect("case7 positive: valid 4-influence arrays pass", SkinArraysDefect(3, bones4, w4, 1) == null);
            float[] nan = (float[])w4.Clone();
            nan[4] = float.NaN;
            Expect($"case7: NaN weight fails ({SkinArraysDefect(3, bones4, nan, 1)})", SkinArraysDefect(3, bones4, nan, 1) != null);
            int[] badIdx = (int[])bones4.Clone();
            badIdx[0] = 5;
            Expect($"case7: bone index outside the Skin binds fails ({SkinArraysDefect(3, badIdx, w4, 1)})", SkinArraysDefect(3, badIdx, w4, 1) != null);
            Expect("case7: per=3, mismatched lengths, empty arrays and verts=0 fail",
                SkinArraysDefect(4, bones4, w4, 1) != null && SkinArraysDefect(3, bones4, new float[8], 1) != null &&
                SkinArraysDefect(3, Array.Empty<int>(), Array.Empty<float>(), 1) != null && SkinArraysDefect(0, bones4, w4, 1) != null);

            var hair = new Node3D { Name = "ModularSlot_hair" };
            var scout = new Node3D { Name = "ModularSlot_armor" };
            skel.AddChild(hair);
            skel.AddChild(scout);
            hair.AddChild(SelfTestSkinnedMesh("HairMesh", bones4, withSkin: true));
            bool hairOk = PartSkinVerdict(hair, ModularAvatarAssembler.SlotNodePrefix, true, out string hairDetail);
            bool scoutEmpty = PartSkinVerdict(scout, ModularAvatarAssembler.SlotNodePrefix, true, out string emptyDetail);
            Expect($"case7 positive: hair part with a valid skinned mesh passes ({hairDetail})", hairOk);
            Expect($"case7: missing Scout mesh fails its own part even though hair passes ({emptyDetail})", hairOk && !scoutEmpty);
            scout.AddChild(new MeshInstance3D { Name = "RigidOnly", Mesh = new BoxMesh() });
            Expect("case7: Scout part with only a rigid mesh (no Skin, no Skeleton bones) fails closed", !PartSkinVerdict(scout, ModularAvatarAssembler.SlotNodePrefix, true, out _));
            scout.AddChild(SelfTestSkinnedMesh("NoSkin", bones4, withSkin: false));
            Expect("case7: Scout mesh with bone arrays but null Skin fails", !PartSkinVerdict(scout, ModularAvatarAssembler.SlotNodePrefix, true, out _));
            var corruptScout = new Node3D { Name = "ModularSlot_armor_corrupt" };
            skel.AddChild(corruptScout);
            corruptScout.AddChild(SelfTestSkinnedMesh("BadIndex", badIdx, withSkin: true));
            Expect($"case7: Scout mesh whose weights point past the Skin binds fails ({(PartSkinVerdict(corruptScout, ModularAvatarAssembler.SlotNodePrefix, true, out string cd) ? "PASSED" : cd)})",
                !PartSkinVerdict(corruptScout, ModularAvatarAssembler.SlotNodePrefix, true, out _));
            Expect("case7: base part excludes ModularSlot_* subtrees (a skeleton holding only slot meshes has no base mesh)",
                !PartSkinVerdict(skel, ModularAvatarAssembler.SlotNodePrefix, false, out _));
        }

        private static MeshInstance3D SelfTestSkinnedMesh(string name, int[] bones, bool withSkin)
        {
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = new[] { Vector3.Zero, Vector3.Right, Vector3.Up };
            arrays[(int)Mesh.ArrayType.Bones] = bones;
            arrays[(int)Mesh.ArrayType.Weights] = new float[] { 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0 };
            var am = new ArrayMesh();
            am.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            var mi = new MeshInstance3D { Name = name, Mesh = am, Skeleton = "../.." };
            if (withSkin)
            {
                var skin = new Skin();
                skin.AddNamedBind("Hips", Transform3D.Identity);
                mi.Skin = skin;
            }
            return mi;
        }

        private void SelfTestUnmeasured()
        {
            int before = _failures;
            _probe = true;
            _probeFails = 0;
            _probeChecks = 0;
            try
            {
                ReportRigStats(new RigStats(), CauseSelfTest, "selftest_zero_");
                ReportPosture(new RigStats(), CauseSelfTest, "selftest_zero_");
            }
            finally
            {
                _probe = false;
            }
            int zeroFails = _probeFails, zeroChecks = _probeChecks;
            string[] keys = { "hips_drift_mm", "hips_worst_delta_m", "non_hips_loc_max_mm", "bone_scale_max_err", "prop_loc_max_mm", "prop_rot_max_rad", "arm_ytwist_max_deg", "motion_excursion_max_diff_deg",
                "source_rest_rot_max_deg", "non_arm_rest_rot_max_deg", "non_arm_world_delta_max_diff_deg", "Idle_foot_pitch_abs_max_deg", "Idle_foot_toe_dy_max_mm",
                "Idle_trunk_sag_parity_max_deg", "Idle_upper_spine_sag_parity_max_deg", "min_left_hand_lateral_m", "max_right_hand_lateral_m" };
            var numeric = new List<string>();
            foreach (string k in keys)
            {
                if (_metrics.GetValueOrDefault("selftest_zero_" + k) != Unmeasured)
                    numeric.Add(k);
            }
            _probe = true;
            _probeFails = 0;
            _probeChecks = 0;
            try
            {
                ReportRigStats(new RigStats { TotalObserved = 3, HipsScale = 1f, SourceScaleErr = 0f }, CauseSelfTest, "selftest_ok_");
                ReportPosture(new RigStats { RestObserved = 1, KeyObserved = 3, IdleObserved = 3, MinLeftHandLateralM = 0.15f, MaxRightHandLateralM = -0.15f },
                    CauseSelfTest, "selftest_ok_");
            }
            finally
            {
                _probe = false;
            }
            Expect($"case8: 0 snapshots emit \"unmeasured\" for every rig metric (numeric=[{string.Join(",", numeric)}]) and fail every dependent gate ({zeroFails}/{zeroChecks})",
                numeric.Count == 0 && zeroChecks > 0 && zeroFails == zeroChecks && _failures == before);
            Expect($"case8 positive: 3 observed snapshots with zero error pass every rig and posture gate ({_probeChecks - _probeFails}/{_probeChecks})",
                _probeChecks > 0 && _probeFails == 0 && _metrics.GetValueOrDefault("selftest_ok_hips_drift_mm") == "0.0000" &&
                _metrics.GetValueOrDefault("selftest_ok_non_arm_rest_rot_max_deg") == "0.0000");

            var noIdle = new RigStats { RestObserved = 1, KeyObserved = 3, IdleObserved = 0, MinLeftHandLateralM = 0.15f, MaxRightHandLateralM = -0.15f };
            List<string> noIdleFails = ProbePosture(noIdle, "selftest_noidle_");
            Expect($"case8: 126 keys but 0 Idle keys keep Idle metrics \"unmeasured\" and fail exactly P3a-d (failed=[{string.Join(",", noIdleFails)}])",
                SameGates(noIdleFails, "P3a", "P3b", "P3c", "P3d") && _metrics.GetValueOrDefault("selftest_noidle_Idle_foot_pitch_abs_max_deg") == Unmeasured);
            var noRest = new RigStats { RestObserved = 0, KeyObserved = 3, IdleObserved = 3, MinLeftHandLateralM = 0.15f, MaxRightHandLateralM = -0.15f };
            List<string> noRestFails = ProbePosture(noRest, "selftest_norest_");
            Expect($"case8: 0 rest observations fail exactly P1-src and P1 (failed=[{string.Join(",", noRestFails)}])", SameGates(noRestFails, "P1-src", "P1"));
            List<string> infFails = ProbePosture(new RigStats { RestObserved = 1, KeyObserved = 3, IdleObserved = 3 }, "selftest_inf_");
            Expect($"case8: hand lateral left at the +inf/-inf initial values fails exactly P4L and P4R (failed=[{string.Join(",", infFails)}])", SameGates(infFails, "P4L", "P4R"));
            var nan = new RigStats { RestObserved = 0 };
            nan.AddRest(float.NaN, (float.NaN, 0));
            nan.AddKey((float.NaN, 0), "selftest", float.NaN, float.NaN);
            nan.AddIdle(float.NaN, float.NaN, float.NaN, float.NaN);
            List<string> nanFails = ProbePosture(nan, "selftest_nan_");
            Expect($"case8: NaN in every posture input fails all 9 posture gates (failed={nanFails.Count} [{string.Join(",", nanFails)}])",
                SameGates(nanFails, "P1-src", "P1", "P2", "P3a", "P3b", "P3c", "P3d", "P4L", "P4R"));
            Expect("case8: 0 observed motion keys fail the motion signature (unmeasured, not 0.0000)", EvaluateMotion("Walk", new List<Quaternion[]>(), new List<Quaternion[]>(), new List<float>()) is
                { Static.Count: > 0, Variance.Count: > 0 } mr && float.IsPositiveInfinity(mr.MaxDiffDeg));
        }

        /// <summary>Runs ReportPosture as a probe and returns the gate ids (text before ':') that failed.</summary>
        private List<string> ProbePosture(RigStats st, string prefix)
        {
            _probe = true;
            _probeFails = 0;
            _probeChecks = 0;
            _probeFailed.Clear();
            try
            {
                ReportPosture(st, CauseSelfTest, prefix);
            }
            finally
            {
                _probe = false;
            }
            return _probeFailed.ConvertAll(name => name[..name.IndexOf(':')]);
        }

        private bool SameGates(List<string> failed, params string[] want) =>
            _probeChecks == 9 && failed.Count == want.Length && Array.TrueForAll(want, failed.Contains);

        /// <summary>
        /// Case 9: synthetic rest/key data through the same pure helpers and RigStats accumulators candidate mode uses. Positive control passes all
        /// 9 posture gates; +29.8 deg toes-up rest pitch fails exactly P1/P3a/P3b; +16.2 deg upper-spine hunch fails exactly P2/P3c/P3d; a
        /// LeftHand collapsed to -0.036 m lateral fails exactly P4L.
        /// </summary>
        private void SelfTestPosture()
        {
            int n = SourceProfileToMaster.Length;
            var srcRest = new Quaternion[n];
            var tgtRest = new Quaternion[n];
            for (int i = 0; i < n; i++)
            {
                srcRest[i] = new Quaternion(Vector3.Up, Mathf.DegToRad(7f * i)) * new Quaternion(Vector3.Right, Mathf.DegToRad(3f * i));
                tgtRest[i] = new Quaternion(Vector3.Back, Mathf.DegToRad(5f * i)) * new Quaternion(Vector3.Up, Mathf.DegToRad(-4f * i));
            }
            Vector3 fwd = Vector3.Back, lat = Vector3.Right;
            Vector3 hips = new(0f, 0.90f, 0f), spine = new(0f, 1.15f, 0f), neck = new(0f, 1.40f, 0f);
            Vector3 footRest = new(0.09f, 0.08f, 0f), toeRest = new(0.09f, 0.02f, 0.12f);
            Vector3 leftAxis = LeftAxis(new Vector3(0.18f, 1.35f, 0f), new Vector3(-0.18f, 1.35f, 0f));
            int footPair = MappedIndex("LeftFoot"), spinePair = MappedIndex("UpperChest");

            RigStats Run(float restFootPitchDeg, float hunchDeg, float leftHandLateralM, float idleToePitchDeg)
            {
                var st = new RigStats();
                var restPose = (Quaternion[])tgtRest.Clone();
                restPose[footPair] = new Quaternion(lat, Mathf.DegToRad(-restFootPitchDeg)) * tgtRest[footPair];
                st.AddRest(0f, NonArmRestDeg(tgtRest, restPose));
                var hunch = new Quaternion(lat, Mathf.DegToRad(hunchDeg));
                Vector3 tNeck = spine + hunch * (neck - spine);
                Vector3 toe = footRest + new Quaternion(lat, Mathf.DegToRad(-idleToePitchDeg)) * (toeRest - footRest);
                for (int k = 0; k < 4; k++)
                {
                    var sw = new Quaternion[n];
                    var tw = new Quaternion[n];
                    for (int i = 0; i < n; i++)
                    {
                        var d = new Quaternion(Vector3.Right, Mathf.DegToRad(10f * Mathf.Sin(k + i))) * new Quaternion(Vector3.Up, Mathf.DegToRad(6f * Mathf.Cos(k * 0.7f + i)));
                        sw[i] = d * srcRest[i];
                        tw[i] = (i == spinePair ? hunch * d : d) * tgtRest[i];
                    }
                    st.AddKey(NonArmDeltaDeg(srcRest, sw, tgtRest, tw), $"selftest@k{k}", HandLateralM(hips + new Vector3(leftHandLateralM, 0f, 0f), hips, leftAxis),
                        HandLateralM(hips + new Vector3(-0.15f, 0f, 0f), hips, leftAxis));
                    st.AddIdle(FootPitchDiffDeg(toe - footRest, toeRest - footRest), ToeDyMm(toe - footRest, toeRest - footRest),
                        SagParityDeg(tNeck - hips, neck - hips, neck - hips, neck - hips, fwd), SagParityDeg(tNeck - spine, neck - spine, neck - spine, neck - spine, fwd));
                }
                return st;
            }

            RigStats okStats = Run(0f, 0f, 0.15f, 0f);
            List<string> ok = ProbePosture(okStats, "selftest_posture_ok_");
            Expect($"case9 positive: matched rest, deltas, flat Idle feet, upright spine and +/-0.15 m hands pass all 9 posture gates (failed=[{string.Join(",", ok)}], lat L={okStats.MinLeftHandLateralM:F3} R={okStats.MaxRightHandLateralM:F3})",
                SameGates(ok) && Mathf.Abs(okStats.MinLeftHandLateralM - 0.15f) <= 1e-5f);
            RigStats toes = Run(29.8f, 0f, 0.15f, 29.8f);
            List<string> toesFails = ProbePosture(toes, "selftest_posture_toes_");
            Expect($"case9: +29.8 deg toes-up foot pitch fails exactly P1/P3a/P3b (failed=[{string.Join(",", toesFails)}], rest {toes.NonArmRestDeg:F2} deg, pitch {toes.IdleFootPitchDeg:F2} deg, dy {toes.IdleToeDyMm:F1} mm)",
                SameGates(toesFails, "P1", "P3a", "P3b") && Mathf.Abs(toes.NonArmRestDeg - 29.8f) <= 0.05f && Mathf.Abs(toes.IdleFootPitchDeg - 29.8f) <= 0.05f);
            RigStats hunched = Run(0f, 16.2f, 0.15f, 0f);
            List<string> hunchFails = ProbePosture(hunched, "selftest_posture_hunch_");
            Expect($"case9: +16.2 deg upper-spine hunch fails exactly P2/P3c/P3d (failed=[{string.Join(",", hunchFails)}], delta {hunched.NonArmDeltaDeg:F2}, trunk {hunched.IdleTrunkSagDeg:F2}, upper {hunched.IdleUpperSpineSagDeg:F2} deg)",
                SameGates(hunchFails, "P2", "P3c", "P3d") && Mathf.Abs(hunched.NonArmDeltaDeg - 16.2f) <= 0.05f && Mathf.Abs(hunched.IdleUpperSpineSagDeg - 16.2f) <= 0.05f);
            RigStats collapsed = Run(0f, 0f, -0.036f, 0f);
            List<string> armFails = ProbePosture(collapsed, "selftest_posture_arm_");
            Expect($"case9: LeftHand collapsed to {collapsed.MinLeftHandLateralM:F3} m lateral fails exactly P4L (failed=[{string.Join(",", armFails)}])",
                SameGates(armFails, "P4L"));
            Expect($"case9: degenerate inputs are NaN, not 0 (ElevDeg(short)={ElevDeg(new Vector3(0f, 5e-5f, 0f))}, SagDeg(zero fwd)={SagDeg(Vector3.Up, Vector3.Zero)}, LeftAxis(coincident)={LeftAxis(Vector3.Up, Vector3.Up)})",
                float.IsNaN(ElevDeg(new Vector3(0f, 5e-5f, 0f))) && float.IsNaN(SagDeg(Vector3.Up, Vector3.Zero)) && float.IsNaN(LeftAxis(Vector3.Up, Vector3.Up).X) &&
                float.IsNaN(HandLateralM(Vector3.One, Vector3.Zero, LeftAxis(Vector3.Up, Vector3.Up))));
            Expect($"case9: P3 elevation stays continuous at -90 deg and WrapDeg folds 358 -> -2 (straight-down vs near-down: {FootPitchDiffDeg(new Vector3(0f, -1f, 0f), new Vector3(0f, -1f, 1e-3f)):F3} deg)",
                FootPitchDiffDeg(new Vector3(0f, -1f, 0f), new Vector3(0f, -1f, 1e-3f)) < 0.1f && Mathf.Abs(WrapDeg(179f - (-179f)) - (-2f)) < 1e-3f);
        }

        private static string Hex(byte[] digest) => Convert.ToHexString(digest).ToLowerInvariant();

        private static string Globalize(string path) =>
            path.StartsWith("res://", StringComparison.Ordinal) || path.StartsWith("user://", StringComparison.Ordinal) ? ProjectSettings.GlobalizePath(path) : path;

        private static byte[]? ReadBytes(string path)
        {
            if (string.IsNullOrEmpty(path))
                return null;
            string abs = Globalize(path);
            return System.IO.File.Exists(abs) ? System.IO.File.ReadAllBytes(abs) : null;
        }

        private static string? ReadText(string path) => ReadBytes(path) is { } b ? System.Text.Encoding.UTF8.GetString(b) : null;

        private static string? Sha256File(string path) => ReadBytes(path) is { } b ? Hex(SHA256.HashData(b)) : null;

        private static JsonObject? ParseObject(byte[]? bytes)
        {
            if (bytes == null)
                return null;
            try
            {
                return JsonNode.Parse(bytes) as JsonObject;
            }
            catch (System.Text.Json.JsonException)
            {
                return null;
            }
        }
    }
}
