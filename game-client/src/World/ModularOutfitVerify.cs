using System;
using System.Collections.Generic;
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
        private const string HairId = "hair_elf_long_wave";
        private const string BobHairId = "hair_elf_glaze_bob";
        private const int MinHemLinks = 6;
        private const float MinHemDeflectionM = 0.01f;
        private const string ScoutId = "arm_elf_hearthbloom_scout";
        private const string VanguardId = "arm_elf_silvercrest_vanguard";
        private const string GlazeSingerId = "arm_elf_glaze_singer";
        private const string CapeletId = "acc_elf_silvercrest_capelet";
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
            OS.GetEnvironment("ATLAS_VERIFY_MODULAR_OUTFIT") == "1" ||
            Array.IndexOf(OS.GetCmdlineArgs(), CmdlineFlag) >= 0 ||
            Array.IndexOf(OS.GetCmdlineUserArgs(), CmdlineFlag) >= 0;

        public override async void _Ready()
        {
            ProcessPriority = 200;
            Engine.MaxFps = 60;
            GD.Print($"{Tag} BEGIN");
            try
            {
                await RunAll();
            }
            catch (Exception ex)
            {
                Report($"no exception escaped the probe ({ex.GetType().Name}: {ex.Message})", false);
            }
            Engine.TimeScale = 1.0;
            var parts = new List<string>();
            foreach (KeyValuePair<string, string> kv in _metrics)
                parts.Add($"{kv.Key}={kv.Value}");
            GD.Print($"{Tag} METRICS {string.Join(" ", parts)}");
            bool pass = _failures == 0;
            GD.Print(pass ? $"{Tag} MODULAR_OUTFIT_VERIFY RESULT: PASS" : $"{Tag} MODULAR_OUTFIT_VERIFY RESULT: FAIL ({_failures} case(s))");
            GetTree().Quit(pass ? 0 : 1);
        }

        // Runs after the assembler (priority 100): the hair attachment must already sit on this frame's head pose.
        public override void _Process(double delta)
        {
            if (!_sampleStepLag || _hairAttachment == null || !IsInstanceValid(_hairAttachment))
                return;
            Vector3 head = (_master.GlobalTransform * _master.GetBoneGlobalPose(_headBone)).Origin;
            _maxStepLagM = Mathf.Max(_maxStepLagM, _hairAttachment.GlobalTransform.Origin.DistanceTo(head));
        }

        private async Task RunAll()
        {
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
            CheckMountedPart(assembler!, "hair", "hair_elf_long_wave");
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
            WardrobeModal.AttachEquipmentToAvatar(_avatar, CapeletId);
            await NextFrames(2);
            Node3D? capeletSlot = assembler.GetSlotRoot("accessory");
            Skeleton3D? capeletSkel = capeletSlot != null ? FindFirst<Skeleton3D>(capeletSlot) : null;
            int capeBones = CountCapeBones(capeletSkel);
            Metric("capelet_cape_bones", capeBones.ToString());
            Report($"capelet mounts on accessory slot with {ExpectedCapeBones} cape bones (found {capeBones})",
                capeletSlot != null && capeBones == ExpectedCapeBones);

            // F-402 W1B: Verify cel_character_face.gdshader is active on "Face" material
            bool faceShaderActive = VerifyFaceShaderActive(_model);
            Report("cel_character_face.gdshader active on Face material", faceShaderActive);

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
            await RenderWave2HeroSheet(assembler, weapon, shield, wave2SheetPath);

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
                    "\"outfit:elf_f_silvercrest_vanguard\":{\"scene\":\"res://studio-cache/elf_f_silvercrest_vanguard.glb\",\"kind\":\"wholeBodyOutfit\",\"tier\":\"bespoke\"}," +
                    "\"outfit:gone\":{\"scene\":\"res://studio-cache/f381_missing.glb\",\"kind\":\"wholeBodyOutfit\",\"tier\":\"bespoke\"}}}");
            }
            var reg = new AssetRegistry();
            try
            {
                reg.LoadManifest(fixture);
                PackedScene? hit = WardrobeModal.ResolvePart("outfit:elf_f_silvercrest_vanguard", "res://nowhere.glb", out string src, reg);
                Report($"registered id resolves through the manifest (source={src})",
                    hit != null && src == "outfit:elf_f_silvercrest_vanguard" && hit.ResourcePath.EndsWith("elf_f_silvercrest_vanguard.glb", StringComparison.Ordinal));
                PackedScene? gone = WardrobeModal.ResolvePart("outfit:gone", WardrobeModal.PilotBaseScenePath, out string goneSrc, reg);
                Report("registered id with an unloadable scene yields null (no capsule, no pilot fallback)", gone == null && goneSrc == "outfit:gone");
                PackedScene? pilot = WardrobeModal.ResolvePart("outfit:unregistered", "res://studio-cache/elf_f_hearthbloom_scout.glb", out string pilotSrc, reg);
                Report("unregistered id falls back to the pilot cache path", pilot != null && pilotSrc.StartsWith("res://studio-cache/", StringComparison.Ordinal));
            }
            finally
            {
                reg.Free();
                DirAccess.RemoveAbsolute(ProjectSettings.GlobalizePath(fixture));
            }
        }

        private bool BuildStage()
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
            foreach (string clip in new[] { "idle", "walk", "run", "attack" })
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
                float maxMm = 0f, maxDeg = 0f;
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
                        maxDeg = Mathf.Max(maxDeg, Mathf.RadToDeg(a.Basis.GetRotationQuaternion().AngleTo(b.Basis.GetRotationQuaternion())));
                        binds++;
                    }
                }
                Metric($"{label}_rebind_max_mm", maxMm.ToString("F4"));
                Metric($"{label}_rebind_max_deg", maxDeg.ToString("F4"));
                Report($"{label}: rebind parity over {binds} binds pos={maxMm:F4}mm (<=1) rot={maxDeg:F4}deg (<=0.5)",
                    binds > 0 && maxMm <= 1f && maxDeg <= 0.5f);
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

        private static string? OutputDir()
        {
            if (DisplayServer.GetName() == "headless")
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
            GD.Print($"{Tag} {(ok ? "PASS" : "FAIL")} {name}");
            if (!ok)
                _failures++;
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
    }
}
