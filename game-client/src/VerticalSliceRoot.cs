using System;
using System.Collections.Generic;
using Godot;
using Atlas.Protocol;
using AtlasWorld.Client.Core;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.Audio;
using AtlasWorld.Client.World;
using AtlasWorld.Client.Net;
using AtlasWorld.Client.Meta;
using AtlasWorld.Client.UI;
using AtlasWorld.Client.UI.Panels;
using AtlasWorld.Client.UI.Widgets;

namespace AtlasWorld.Client
{
    /// <summary>
    /// Root controller for the Godot 4 + server-rs (Rust ECS) Vertical Slice.
    /// Unified with the internal client library:\n    /// 1. Config.Load() &amp; ServerRsConnection (WebSocket + FlatBuffers)
    /// 2. EntityManager &amp; SnapshotInterpolator (live 20 Hz EntityDelta + GameEvent ingestion)
    /// 3. AnimationController + AssetRegistry loop overrides + AudioRegistry 3D SFX
    /// 4. Joymify Design System + MetaShell (Character, Inventory, Skills, Quests, Loadout)
    /// 5. Split-screen WardrobeModal with real 3D Weapon GLB attachment, Refine (+0..+15) &amp; Monster Card Socketing
    /// 6. 3D World Monsters (showcase + live server-rs mobs/bots/projectiles) with Peaceful Exploration Mode ([P] toggle, default ON for 3D terrain/structure testing)
    /// 7. Authoritative Player HP/SP, ROX Auto-Combat AFK loop, Quest Kill Tracker, Live Minimap Radar, DevTuningDrawer &amp; Mac 3D Map Builder
    /// 8. Scalable Map Expansion (1000x1000 -> 2000x2000 -> 4000x4000) &amp; On-Demand Spatial Chunk Streaming (MapChunkStreamer)
    /// 9. 3D Altitude, Multi-Floor Watchtowers &amp; Walk-In Crystal Caves (TerrainElevation) + Smart Camera LOS &amp; Roof Cutaway (SmartCameraOccluder)
    /// 10. Dual-Track Base/Job Level Growth, Adventurer Handbook Passives, Job Skills, 10-Element/Size Combat, GvG Castle Siege (War of Emperium) &amp; Unified Quest Board Catalogs (MmorpgGrowthManager)
    /// </summary>
    public partial class VerticalSliceRoot : Node3D
    {
        public const float ServerCoordScale = 1.0f;
        public const float MeleeAttackRangeWorld = 3.5f;
        public const int PlayerScaleMultiplier = 148;
        public static Vector2 ServerArenaCenter { get; private set; } = new(50f, 50f);

        [Export] public ServerRsConnection Connection = null!;
        [Export] public Node3D PlayerAvatar = null!;
        [Export] public Camera3D MainCamera = null!;
        [Export] public ChatBox ChatWidget = null!;
        [Export] public RichTextLabel StatusLabel = null!;
        [Export] public MobileControlsOverlay MobileControls = null!;
        [Export] public PlayerFrame PlayerStatusFrame = null!;
        [Export] public TopBar NavigationTopBar = null!;
        [Export] public WardrobeModal EquipmentWardrobeModal = null!;
        [Export] public TargetFrame TargetBossFrame = null!;
        [Export] public FloatingCombatText CombatText = null!;
        [Export] public ExpBar PlayerExpBar = null!;

        private Config _config = null!;
        private EntityManager _entityManager = null!;
        private AnimationController? _playerAnimController;
        private AnimationPlayer? _animPlayer;
        private MetaShell? _metaShell;
        private DevTuningDrawer? _tuningDrawer;
        private MapBuilderDock? _mapBuilderDock;
        private UnifiedMapDocument _mapDoc = null!;
        private MapChunkStreamer? _chunkStreamer;
        private readonly SmartCameraOccluder _cameraOccluder = new();
        private readonly DayNightCycleController _dayNightCycle = new();
        private readonly MmorpgGrowthManager _growth = new();
        private Node3D? _meadowRingRoot;
        private HuntingZoneSceneLoader.Handle? _zoneScene;
        private string _activeMapId = "freja-south-gate";
        private MaroBellPocDiagnosticsHud? _pocDiagnosticsHud;
        private MaroBellPocController? _maroPoc;
        private string _lastWorldClockString = "";
        private WorldDayPhase _lastWorldClockPhase = (WorldDayPhase)(-1);
        private int _lastHudMapX = int.MinValue;
        private int _lastHudMapY = int.MinValue;
        private float _diagnosticsHudTimer = 0f;

        private Vector2 _touchMoveIntent = Vector2.Zero;
        private float _basePlayerSpeed = 3.0f; // F-184: player run is 3 m/s (server SPEED_SCALE 0.15 of the old 20)
        private float _playerSpeed = 3.0f;
        private float _animVelocityScale = 2.0f;
        private float _meleeRangeWorld = MeleeAttackRangeWorld;
        private float _customSafeInset = 18.0f;
        private float _actionClusterScale = 1.0f;
        private float _dashDuration = 0f;
        private float _attackAnimHoldSec = 0f;
        private const float MeleeImpactHoldSec = 0.32f;
        private float _meleeImpactHoldSec = 0f;
        private float _attackReleaseSec = 0f;
        /// Runs from the last attack the server accepted.
        private readonly SwingClock _sinceAttackSent = new();
        private bool _attackUnsent;
        internal int AcceptedSwings { get; private set; }
        private bool _wasMovingLastFrame = false;
        // The avatar itself walks. _wasMovingLastFrame is also true while a standing hero's server copy catches up.
        private bool _avatarMoving = false;
        /// Combat stance timer: 6 s after our last attack or an incoming hit.
        private float _combatStanceSec = 0f;
        private bool _playerWasAlive = true;
        /// Why the elf hero was not built ("ok" when she was; "not asked for" when ATLAS_PLAYER_KEY chose another avatar).
        public string HeroReason { get; private set; } = "";
        /// False only when the server state is known and says dead; Peaceful Mode hides monsters, never a server-reported death.
        private bool PlayerAlive => _entityManager is not { HasOwnPlayerState: true, OwnPlayerAlive: false };
        /// Input may act only when alive AND the revival frame has been processed.
        private bool PlayerCanAct => PlayerAlive && _playerWasAlive;
        private bool _autoApproachAttackPending = false;
        private bool _autoCombatEnabled = false;
        private bool _peacefulNoMonsters = true;
        private float _autoAttackTimerSec = 0f;
        private int _currentSp = 3200;
        private const int MaxSp = 3200;
        private float _spRegenAccum = 0f;
        private float _respawnRequestCooldownSec = 0f;
        private const float CombatStanceHoldSec = 6f;

        // Quest progression state
        private Label? _questTitleLabel;
        private Label? _questTargetLabel;
        private Label? _questHintLabel;

        // Camera orbit & zoom state
        private float _cameraYaw = 0f;
        private float _cameraPitch = 0.56f;
        private float _cameraDistance = 6.2f;

        // 3D World Monsters & Target Ring
        private sealed class WorldMobEntry
        {
            public string Name = "";
            public string TitleBadge = "";
            public string ElementType = "";
            public string SizeClass = "Medium";
            public bool OnlyNormalAttackDamage = false;
            public long CurrentHp;
            public long MaxHp;
            public int BarSegments;
            public Node3D Root = null!;
            public AnimationController? Anim;
            public MeshInstance3D? HpFillBar;
        }

        private readonly List<WorldMobEntry> _worldMobs = new();
        private Node3D? _worldMobsContainer;
        private int _selectedMobIndex = 0;
        private uint _selectedServerTargetWireId = 0;
        private string _selectedServerTargetId = "";
        private MeshInstance3D? _targetRingMesh;
        private float _pulseTime = 0f;

        public EntityManager Entities => _entityManager;
        public bool IsAutoCombatEnabled => _autoCombatEnabled;
        public bool IsPeacefulMode => _peacefulNoMonsters;
        public SmartCameraOccluder CameraOccluder => _cameraOccluder;
        public DayNightCycleController DayNightCycle => _dayNightCycle;
        public MmorpgGrowthManager Growth => _growth;

        public event Action<bool>? PeacefulModeChanged;

        public override void _Ready()
        {
            WindowBadge.Apply(sandbox: false);

            // F-353 perf probe: drop this whole scene first so only the probe's target scene is measured.
            if (OS.GetEnvironment("ATLAS_VERIFY_RUNTIME_PERF") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                if (MainCamera != null) MainCamera.Current = false;
                Visible = false;
                GetTree().Root.CallDeferred(Node.MethodName.AddChild, new RuntimePerfVerify { Name = "RuntimePerfVerify" });
                QueueFree();
                return;
            }

            // F-359 Clover South Gate probe: same isolation as the perf probe, then render the real sandbox map.
            if (OS.GetEnvironment("ATLAS_VERIFY_CLOVER_SOUTH_GATE") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                if (MainCamera != null) MainCamera.Current = false;
                Visible = false;
                var probe = GD.Load<PackedScene>("res://scenes/verify/clover_south_gate_verify.tscn").Instantiate();
                GetTree().Root.CallDeferred(Node.MethodName.AddChild, probe);
                QueueFree();
                return;
            }

            // 0. Load Unified MMORPG Growth & Quest Board Catalogs (contracts/content/*.json)
            _growth.LoadCatalogs();

            // 1. Initialize EntityManager + SnapshotInterpolator for live server-rs entities
            _entityManager = new EntityManager
            {
                Name = "EntityManager",
                SuppressOwnPlayerView = true
            };
            AddChild(_entityManager);

            if (OS.GetEnvironment("ATLAS_VERIFY_VERTICAL_SLICE") == "1")
            {
                SetPhysicsProcess(false);
                int code = VerifyVerticalSliceProbe.Run(this);
                GetTree().Quit(code);
                return;
            }
            if (OS.GetEnvironment("ATLAS_VERIFY_MANIFEST") == "1")
            {
                SetPhysicsProcess(false);
                int code = AtlasWorld.Client.Content.ManifestVerify.Run();
                GetTree().Quit(code);
                return;
            }
            if (OS.GetEnvironment("ATLAS_VERIFY_HEIGHTGRID") == "1")
            {
                SetPhysicsProcess(false);
                int code = HeightGridVerify.Run(this);
                GetTree().Quit(code);
                return;
            }
            if (OS.GetEnvironment("ATLAS_VERIFY_ENTITYVIEW") == "1")
            {
                SetPhysicsProcess(false);
                int code = EntityViewVerify.Run(this);
                GetTree().Quit(code);
                return;
            }
            if (OS.GetEnvironment("ATLAS_VERIFY_ANIM") == "1")
            {
                SetPhysicsProcess(false);
                int code = AnimationVerify.Run(this);
                GetTree().Quit(code);
                return;
            }
            // F-440 hero probe: the parent runs no game and starts one child process per case; a child runs the real scene
            // with its one fault set before the hero is built.
            if (HeroM1aVerify.Requested())
            {
                if (!HeroM1aVerify.IsChild)
                {
                    SetProcess(false);
                    SetPhysicsProcess(false);
                    SetProcessInput(false);
                    SetProcessUnhandledInput(false);
                    AddChild(new HeroM1aVerify { Name = "HeroM1aVerify" });
                    return;
                }
                HeroM1aVerify.ApplyCaseSeams();
                AddChild(new HeroM1aVerify { Name = "HeroM1aVerify" });
            }
            // Live fight test (ATLAS_LIVE_DRIVE=1): the driver runs first and owns its timing; the logger runs last and only reads.
            if (HeroLiveDriver.Requested())
            {
                AddChild(new HeroLiveDriver { Name = "HeroLiveDriver" });
                AddChild(new HeroStateLog { Name = "HeroStateLog" });
            }
            if (HeroClipADriver.Requested())
                AddChild(new HeroClipADriver { Name = "HeroClipADriver" });
            if (OS.GetEnvironment("ATLAS_VERIFY_ANIM_PACK") == "1")
            {
                SetPhysicsProcess(false);
                GetTree().Quit(AnimPackLoaderVerify.Run(this));
                return;
            }
            // F-441: multi-frame (outfits mount, then the retarget modifier is sampled), so a child Node that quits the tree.
            if (RetargetContractVerify.Requested())
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new RetargetContractVerify { Name = "RetargetContractVerify" });
                return;
            }
            if (OS.GetEnvironment("ATLAS_VERIFY_FACING") == "1")
            {
                SetPhysicsProcess(false);
                int code = FacingVerify.Run(this);
                GetTree().Quit(code);
                return;
            }
            if (OS.GetEnvironment("ATLAS_VERIFY_SFX") == "1")
            {
                SetPhysicsProcess(false);
                int code = AudioVerify.Run();
                GetTree().Quit(code);
                return;
            }

            // Env-gated F-174 probe (ATLAS_VERIFY_PIPELINE_CHAR=1). Unlike the probes above it
            // spans frames (bone attachments update on process), so it is a child Node that
            // quits the tree itself. Stop this root's own frame work so nothing else runs.
            if (OS.GetEnvironment("ATLAS_VERIFY_PIPELINE_CHAR") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new PipelineCharVerify { Name = "PipelineCharVerify" });
                return;
            }

            // F-381 modular elf outfit probe (ATLAS_VERIFY_MODULAR_OUTFIT=1 or --verify-modular-outfit): multi-frame like F-174.
            if (ModularOutfitVerify.Requested())
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new ModularOutfitVerify { Name = "ModularOutfitVerify" });
                return;
            }

            // F-183 grey-box probe (ATLAS_VERIFY_MARO_BELL=1; ATLAS_RENDER_MARO_BELL=<dir> also saves screenshots).
            if (OS.GetEnvironment("ATLAS_VERIFY_MARO_BELL") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new MaroBellVerify { Name = "MaroBellVerify" });
                return;
            }

            // F-211 POC-06: 10-Minute Maro Bell POC end-to-end scorecard probe (ATLAS_VERIFY_POC_MARO_10M=1).
            if (OS.GetEnvironment("ATLAS_VERIFY_POC_MARO_10M") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new PocMaro10mVerify { Name = "PocMaro10mVerify" });
                return;
            }

            // F-188 interactive Playtest Sandbox probe (ATLAS_VERIFY_PLAYTEST_SANDBOX=1).
            if (OS.GetEnvironment("ATLAS_VERIFY_PLAYTEST_SANDBOX") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new PlaytestSandboxVerify { Name = "PlaytestSandboxVerify" });
                return;
            }

            // Env-gated F-229 probe (ATLAS_VERIFY_ENV_PREGATE=1).
            if (OS.GetEnvironment("ATLAS_VERIFY_ENV_PREGATE") == "1")
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new EnvRenderPreGateVerify { Name = "EnvRenderPreGateVerify" });
                return;
            }

            if (!string.IsNullOrEmpty(OS.GetEnvironment("ATLAS_RENDER_PIPELINE_STRIP")))
            {
                SetProcess(false);
                SetPhysicsProcess(false);
                SetProcessInput(false);
                SetProcessUnhandledInput(false);
                AddChild(new PipelineStripRender { Name = "PipelineStripRender" });
                return;
            }

            GD.Print("[VerticalSliceRoot] Initializing Unified Godot 4 Mobile MMORPG Slice...");

            _config = Config.Load();

            // 2. Initialize Player Avatar & AnimationController from internal library
            string activeMapId = ResolveMapId(OS.GetEnvironment("ATLAS_MAP_ID"));
            _activeMapId = activeMapId;
            string requestedPlayerKey = OS.GetEnvironment("ATLAS_PLAYER_KEY");
            // The old hero, unchanged: Maro Bell always used the Maro girl.
            bool useMaroGirlAvatar = activeMapId == "maro-bell" || requestedPlayerKey == PipelineCharVerify.MaroGirlKey;
            // All or nothing: the complete elf hero (ATLAS_PLAYER_KEY unset, every map), or the complete old hero plus one named reason.
            Node3D? hero = null;
            HeroReason = "not asked for";
            if (PlayerAvatar != null && requestedPlayerKey == "")
            {
                hero = HeroAssembly.TryBuild(out string heroReason);
                HeroReason = heroReason;
                if (hero == null)
                    GD.PushError($"[Hero] refused: {heroReason}; using the old hero");
            }
            string avatarKey = hero != null ? HeroAssembly.Body : useMaroGirlAvatar ? PipelineCharVerify.MaroGirlKey : "player";
            Node3D? activeAvatarModel = PlayerAvatar;
            if (PlayerAvatar != null && hero != null)
            {
                ClearPlayerAvatarModel();
                foreach (Node part in hero.GetChildren())
                {
                    hero.RemoveChild(part);
                    PlayerAvatar.AddChild(part);
                }
                hero.Free();
                activeAvatarModel = PlayerAvatar.GetNode<Node3D>("AvatarModel");
                EquipmentWardrobeModal?.SetWorn("armor", HeroAssembly.Outfit);
                EquipmentWardrobeModal?.SetWorn("hair", HeroAssembly.Hair);
                EquipmentWardrobeModal?.SetWorn("weapon", HeroAssembly.Sword);
                EnsurePlayerDropShadow(PlayerAvatar);
            }
            else if (PlayerAvatar != null && AssetRegistry.Instance != null)
            {
                PackedScene avatarScene = AssetRegistry.Instance.Resolve(avatarKey, out ResolveTier avatarTier);
                if (avatarTier == ResolveTier.Bespoke && avatarScene.Instantiate() is Node3D avatarNode)
                {
                    ClearPlayerAvatarModel();
                    avatarNode.Name = "AvatarModel";
                    avatarNode.Transform = Transform3D.Identity;
                    PlayerAvatar.AddChild(avatarNode);
                    activeAvatarModel = avatarNode;
                    new WeaponSocket(PlayerAvatar).EquipByKey("sword");
                    EnsurePlayerDropShadow(PlayerAvatar);
                }
            }

            if (PlayerAvatar != null)
            {
                EntityView.ApplyAnimeToonShading(PlayerAvatar, EntityKind.Player);
                PlayerAvatar.Rotation = new Vector3(0f, Mathf.Pi, 0f);

                var animOverrides = AssetRegistry.Instance?.ResolveAnimOverrides(avatarKey) ?? new Dictionary<string, string>
                {
                    ["idle"] = "idle",
                    ["walk"] = "walk",
                    ["run"] = "run",
                    ["attack"] = "attack",
                    ["death"] = "death"
                };
                var animVariants = AssetRegistry.Instance?.ResolveAnimVariants(avatarKey);

                _playerAnimController = new AnimationController(PlayerAvatar, animOverrides, animVariants)
                {
                    UseFeminineRelaxedPosture = true
                };
                _animPlayer = PlayerAvatar.FindChild("AnimationPlayer", true, false) as AnimationPlayer;

                if (_animPlayer != null)
                {
                    foreach (string state in new[] { "idle", "walk", "run" })
                    {
                        if (animOverrides.TryGetValue(state, out string? clip))
                            SetClipLoop(_animPlayer, clip, Animation.LoopModeEnum.Linear);
                    }
                }

                _playerAnimController.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                _playerAnimController.Tick(0.0);
                AlignAvatarModelToGround(PlayerAvatar, activeAvatarModel);

                if (EquipmentWardrobeModal?.PreviewAvatar != null)
                    EntityView.ApplyAnimeToonShading(EquipmentWardrobeModal.PreviewAvatar, EntityKind.Player);
            }

            // 3. Populate Stylized Meadow Foliage Ring via On-Demand MapChunkStreamer, Day/Night World Clock & Spawn 3D World Monsters
            PopulateMeadowEnvironment();
            _dayNightCycle.Initialize(this, _mapDoc);
            SpawnWorldMonsters();

            // Default to Peaceful Mode (no monsters) so 3D terrain, Watchtower 2F stairs, and Crystal Cave can be tested freely
            SetPeacefulMode(OS.GetEnvironment("ATLAS_AUTO_COMBAT_ON_START") != "1");

            // Position PlayerAvatar right at the foot of the Watchtower East Staircase facing West (-X) so 2F stair climbing can be tested immediately
            if (PlayerAvatar != null && OS.GetEnvironment("ATLAS_AUTO_COMBAT_ON_START") != "1")
            {
                float startX = activeMapId == "maro-bell" ? 0.0f : -2.4f;
                float startZ = activeMapId == "maro-bell" ? (OS.GetEnvironment("ATLAS_MARO_SPAWN_PLAZA") == "1" ? -15.0f : 71.0f) : -2.0f;
                float startY = TerrainElevation.SampleHeight(startX, startZ, _mapDoc, 0f);
                PlayerAvatar.Position = new Vector3(startX, startY, startZ);
                PlayerAvatar.Rotation = new Vector3(0f, activeMapId == "maro-bell" ? Mathf.Pi : -Mathf.Pi * 0.5f, 0f);
                AlignAvatarModelToGround(PlayerAvatar, PlayerAvatar.GetNodeOrNull<Node3D>("AvatarModel"));
                _chunkStreamer?.UpdateStreaming(PlayerAvatar.Position, forceReload: true);
            }

            // 4. Apply Joymify Design System Theme to all UI controls & instantiate MetaShell + DevTuningDrawer + MapBuilderDock
            var joymifyTheme = ThemeBuilder.Build();
            var uiNode = GetNodeOrNull("UI");
            if (uiNode != null)
            {
                _tuningDrawer = new DevTuningDrawer { Name = "DevTuningDrawer" };
                uiNode.AddChild(_tuningDrawer);
                _tuningDrawer.ValuesChanged += ApplyTuningValues;
                _tuningDrawer.AutoCombatToggleRequested += ToggleAutoCombat;

                // Only attach MapBuilderDock in Map Builder Studio mode or when toggled via F2 on desktop
                if (!OS.HasFeature("mobile"))
                {
                    _mapBuilderDock = new MapBuilderDock { Name = "MapBuilderDock" };
                    uiNode.AddChild(_mapBuilderDock);
                    if (_chunkStreamer != null)
                    {
                        _mapBuilderDock.Initialize(this, _mapDoc, _chunkStreamer, _cameraOccluder);
                    }
                }

                foreach (Node child in uiNode.GetChildren())
                {
                    if (child is Control ctrl)
                    {
                        ctrl.Theme = joymifyTheme;
                    }
                }
            }

            _metaShell = new MetaShell();
            AddChild(_metaShell);
            if (activeMapId == "maro-bell")
            {
                _pocDiagnosticsHud = new MaroBellPocDiagnosticsHud { Name = "MaroBellPocDiagnosticsHud" };
                AddChild(_pocDiagnosticsHud);
                _maroPoc = new MaroBellPocController { Name = "MaroBellPocController" };
                AddChild(_maroPoc);
                _maroPoc.Initialize(_mapDoc);
            }
            _metaShell.BindGrowthManager(_growth, msg =>
            {
                SyncGrowthHud();
                UpdateQuestTrackerDisplay();
                EquipmentWardrobeModal?.RefreshGrowthDisplay();
                ChatWidget?.AppendSystemMessage(msg);
                Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
                CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -95), msg.Length > 48 ? msg[..48] + "..." : msg);
            });

            if (_tuningDrawer != null)
            {
                ApplyTuningValues(_tuningDrawer.Current);
            }

            // Apply iOS Safe Area insets so notch / home-indicator never clip HUD controls
            ApplyMobileSafeArea();
            GetViewport().SizeChanged += ApplyMobileSafeArea;

            // Wire QuestTracker labels and tap to toggle ROX Auto-Combat
            var questTracker = GetNodeOrNull<Control>("UI/HUD/QuestTracker");
            if (questTracker != null)
            {
                _questTitleLabel = questTracker.GetNodeOrNull<Label>("VBox/QuestTitle");
                _questTargetLabel = questTracker.GetNodeOrNull<Label>("VBox/QuestTarget");
                _questHintLabel = questTracker.GetNodeOrNull<Label>("VBox/QuestHint");
                UpdateQuestTrackerDisplay();

                questTracker.MouseFilter = Control.MouseFilterEnum.Stop;
                questTracker.GuiInput += (@event) =>
                {
                    bool tapped = (@event is InputEventScreenTouch t && t.Pressed) ||
                                  (@event is InputEventMouseButton m && m.ButtonIndex == MouseButton.Left && m.Pressed);
                    if (tapped)
                    {
                        ToggleAutoCombat();
                    }
                };
            }

            SyncGrowthHud();

            // 5. Connect to server-rs via Config endpoint and wire RawSnapshotReceived -> EntityManager
            if (Connection != null)
            {
                Connection.Connected += OnServerConnected;
                Connection.Disconnected += OnServerDisconnected;
                Connection.SnapshotReceived += OnSnapshotReceived;
                Connection.RawSnapshotReceived += OnRawSnapshotReceived;

                UpdateStatusText($"[color=#{Design.Palette.Info.ToHtml(false)}]\u25cf Server: Connecting...[/color]");
                string endpoint = Config.ResolveServerRsEndpointForMap(_config.ServerRsEndpoint, activeMapId);
                Connection.ConnectToHost(endpoint);
                _entityManager.SetOwnPlayer(Connection.LocalWireId.ToString());
            }

            if (ChatWidget != null)
            {
                ChatWidget.MessageSent += OnChatMessageSent;
                ChatWidget.AppendSystemMessage("Peaceful 3D Mode ON. Walk West [A] up Watchtower 2F Stairs, [P] Mobs, [G] Job, [H] Refine/Card, [V] WoE Siege, or [B] Wardrobe.");
            }

            // 6. Wire Mobile Controls Overlay + Cooldown visuals
            if (MobileControls != null)
            {
                MobileControls.MoveIntentChanged += dir =>
                {
                    _touchMoveIntent = dir;
                };

                MobileControls.ActionTriggered += action =>
                {
                    var skills = _growth.GetCurrentJobSkills();
                    switch (action)
                    {
                        case "attack":
                            MobileControls.AttackBtn?.TriggerCooldown(0.45f);
                            TriggerAttack();
                            break;
                        case "dash":
                            MobileControls.DashBtn?.TriggerCooldown(2.5f);
                            TriggerDash();
                            break;
                        case "skill_1":
                            MobileControls.Skill1Btn?.TriggerCooldown(skills[0].CooldownSec);
                            TriggerSkill(1);
                            break;
                        case "skill_2":
                            MobileControls.Skill2Btn?.TriggerCooldown(skills[1].CooldownSec);
                            TriggerSkill(2);
                            break;
                        case "skill_3":
                            MobileControls.Skill3Btn?.TriggerCooldown(skills[2].CooldownSec);
                            TriggerSkill(3);
                            break;
                        case "potion_hp":
                            MobileControls.PotionHpBtn?.TriggerCooldown(1.5f);
                            TriggerPotion("hp");
                            break;
                        case "potion_sp":
                            MobileControls.PotionSpBtn?.TriggerCooldown(1.5f);
                            TriggerPotion("sp");
                            break;
                        case "target_switch":
                            MobileControls.TargetBtn?.TriggerCooldown(0.3f);
                            TriggerTargetSwitch();
                            break;
                        case "auto_combat":
                            ToggleAutoCombat();
                            break;
                    }
                };
            }

            // 7. Wire TopBar to MetaShell, WardrobeModal & World Clock Day/Night Badge
            if (NavigationTopBar != null)
            {
                NavigationTopBar.TimeBadgePressed += CycleWorldTimeOfDay;
                NavigationTopBar.SetWorldClock(
                    _dayNightCycle.PhaseIconGlyph,
                    _dayNightCycle.FormattedClockString,
                    _dayNightCycle.PhaseDisplayName,
                    _dayNightCycle.CurrentPhase);
                NavigationTopBar.BagPressed += () => _metaShell?.OpenTab("Inventory");
                NavigationTopBar.WardrobePressed += () => EquipmentWardrobeModal?.Open();
                NavigationTopBar.QuestPressed += () => _metaShell?.OpenTab("Quests");
                NavigationTopBar.SkillsPressed += () => _metaShell?.OpenTab("Skills");
                NavigationTopBar.ShopPressed += () => _metaShell?.OpenTab("Loadout");
            }

            // 8. Wire Wardrobe 3D Weapon Attachment, Refine (+0..+15) & Card Socketing to Live PlayerAvatar
            if (EquipmentWardrobeModal != null)
            {
                EquipmentWardrobeModal.BindGrowthManager(_growth);
                EquipmentWardrobeModal.GrowthActionTriggered += msg =>
                {
                    SyncGrowthHud();
                    ChatWidget?.AppendSystemMessage(msg);
                    Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
                    CombatText?.SpawnSkillShout(
                        centerScreen + new Vector2(0, -95),
                        $"ATK +{_growth.TotalBonusPAtk} | HP +{_growth.TotalBonusMaxHp}");
                };
                EquipmentWardrobeModal.ItemEquipped += (slot, itemId) =>
                {
                    ChatWidget?.AppendPlayerMessage("Wardrobe", $"Equipped {slot}: {itemId} (+{_growth.WeaponRefineLevel})!");
                    if (PlayerAvatar != null)
                    {
                        WardrobeModal.AttachEquipmentToAvatar(PlayerAvatar, itemId);
                        EntityView.ApplyAnimeToonShading(PlayerAvatar, EntityKind.Player);
                        // F-402 W1B: Re-apply cached face customization (eye color/heterochromia/eyebrows) after outfit swap
                        EquipmentWardrobeModal.ReapplyFaceCustomization(PlayerAvatar);
                        AudioRegistry.Instance?.Play("sfx:attack", PlayerAvatar.GlobalPosition);
                        var tween = CreateTween();
                        tween.TweenProperty(PlayerAvatar, "scale", new Vector3(1.18f, 0.88f, 1.18f), 0.1);
                        tween.TweenProperty(PlayerAvatar, "scale", Vector3.One, 0.15);
                    }
                };
                EquipmentWardrobeModal.EyeColorChanged += (left, right) =>
                {
                    if (PlayerAvatar != null)
                        CharacterCustomization.SetEyeColor(PlayerAvatar, left, right);
                };
                EquipmentWardrobeModal.EyebrowOverlayChanged += (overlay, tint) =>
                {
                    if (PlayerAvatar != null)
                        CharacterCustomization.SetEyebrowOverlay(PlayerAvatar, overlay, tint);
                };
            }

            // Optional test camera pose to demonstrate Smart Camera LOS Occlusion Fading & 3D Altitude
            if (OS.GetEnvironment("ATLAS_TEST_OCCLUSION_POSE") == "1" && PlayerAvatar != null)
            {
                float tx = 9.8f;
                float tz = -4.2f;
                float ty = TerrainElevation.SampleHeight(tx, tz, _mapDoc, 2.86f);
                PlayerAvatar.Position = new Vector3(tx, ty, tz);
                _cameraYaw = -0.45f;
                _cameraPitch = 0.36f;
                _cameraDistance = 6.4f;
                _chunkStreamer?.UpdateStreaming(PlayerAvatar.Position, forceReload: true);
            }

            // Optional test pose that walks the player step-by-step up the Watchtower East Stairs onto the 2nd Floor (+3.2m)
            if (OS.GetEnvironment("ATLAS_TEST_TOWER_2F_POSE") == "1" && PlayerAvatar != null)
            {
                float wx = -2.2f;
                float wz = -2.0f;
                float wy = TerrainElevation.SampleHeight(wx, wz, _mapDoc, 0f);
                for (int step = 0; step < 60; step++)
                {
                    float nextX = Mathf.MoveToward(wx, -9.2f, 0.14f);
                    Vector2 res = TerrainElevation.ResolveSteepSlopeMove(wx, wz, nextX, wz, _mapDoc, out _, out _, wy);
                    wx = res.X;
                    wz = res.Y;
                    wy = TerrainElevation.SampleHeight(wx, wz, _mapDoc, wy);
                }
                PlayerAvatar.Position = new Vector3(wx, wy, wz);
                PlayerAvatar.Rotation = new Vector3(0f, Mathf.Pi * 0.25f, 0f);
                _cameraYaw = 0.42f;
                _cameraPitch = 0.48f;
                _cameraDistance = 7.4f;
                _chunkStreamer?.UpdateStreaming(PlayerAvatar.Position, forceReload: true);
                GD.Print($"[VerticalSliceRoot] Walked player up Watchtower East Stairs to 2nd Floor: pos=({wx:F2}, {wy:F2}, {wz:F2})");
            }

            // Optional auto-combat startup flag for automated Mac tests (ATLAS_AUTO_COMBAT_ON_START=1)
            if (OS.GetEnvironment("ATLAS_AUTO_COMBAT_ON_START") == "1")
            {
                GetTree().CreateTimer(0.6).Timeout += () => SetAutoCombat(true);
            }

            if (!OS.HasFeature("mobile") && OS.GetEnvironment("ATLAS_CAPTURE_SCREENSHOT") == "1")
            {
                if (float.TryParse(OS.GetEnvironment("ATLAS_CAPTURE_CAM_DIST"), out float capDist))
                    _cameraDistance = capDist;
                if (float.TryParse(OS.GetEnvironment("ATLAS_CAPTURE_CAM_PITCH"), out float capPitch))
                    _cameraPitch = capPitch;
                if (float.TryParse(OS.GetEnvironment("ATLAS_CAPTURE_CAM_YAW"), out float capYaw))
                    _cameraYaw = capYaw;
                if (OS.GetEnvironment("ATLAS_CAPTURE_HIDE_HUD") == "1")
                    SetGameHudVisible(false);
                double delay = double.TryParse(OS.GetEnvironment("ATLAS_SCREENSHOT_DELAY"), out double customDelay)
                    ? customDelay
                    : 2.0;
                GetTree().CreateTimer(delay).Timeout += () =>
                {
                    if (PlayerAvatar != null)
                    {
                        float groundY = TerrainElevation.SampleWalkableHeight(PlayerAvatar.Position.X, PlayerAvatar.Position.Z, _mapDoc, GetWorld3D(), PlayerAvatar.Position.Y);
                        float lowestY = MeasurePlayerLowestVertexWorldY(PlayerAvatar);
                        float deltaM = lowestY - groundY;
                        bool groundedOk = Mathf.Abs(deltaM) <= 0.02f;
                        GD.Print($"[MainSceneGrounding] playerPosY={PlayerAvatar.Position.Y:F4} groundY={groundY:F4} min_vertex_y={lowestY:F4} ground_y={groundY:F4} abs_delta_m={Mathf.Abs(deltaM):F4} {(groundedOk ? "PASS" : "FAIL")}");
                        VerifyMainSceneSpringBounds();
                    }
                    var img = GetViewport()?.GetTexture()?.GetImage();
                    if (img != null)
                    {
                        string outPath = OS.GetEnvironment("ATLAS_SCREENSHOT_PATH");
                        if (string.IsNullOrWhiteSpace(outPath))
                            outPath = "/tmp/atlas_actual_render.png";
                        img.SavePng(outPath);
                        GD.Print($"[VerticalSliceRoot] Auto-screenshot captured to {outPath}");
                    }
                    if (OS.GetEnvironment("ATLAS_QUIT_AFTER_SCREENSHOT") == "1")
                    {
                        GetTree().Quit(0);
                    }
                };
            }
        }

        private void ApplyTuningValues(DevTuningDrawer.TuningValues v)
        {
            _cameraPitch = v.CameraPitch;
            _cameraDistance = v.CameraDistance;
            if (MainCamera != null)
            {
                MainCamera.Fov = v.CameraFov;
            }
            _basePlayerSpeed = v.PlayerSpeed;
            _meleeRangeWorld = v.MeleeRange;
            _customSafeInset = v.SafeAreaInset;
            _actionClusterScale = v.ActionClusterScale;
            ApplyMobileSafeArea();
        }

        public void SetGameHudVisible(bool visible)
        {
            if (PlayerStatusFrame != null) PlayerStatusFrame.Visible = visible;
            if (NavigationTopBar != null) NavigationTopBar.Visible = visible;
            if (TargetBossFrame != null) TargetBossFrame.Visible = visible && !_peacefulNoMonsters;
            if (MobileControls != null) MobileControls.Visible = visible;
            if (ChatWidget != null) ChatWidget.Visible = visible;
            if (PlayerExpBar != null) PlayerExpBar.Visible = visible;
            if (_tuningDrawer != null) _tuningDrawer.Visible = visible;

            var hud = GetNodeOrNull<Control>("UI/HUD");
            if (hud != null) hud.Visible = visible;
        }

        public void TogglePeacefulMode()
        {
            SetPeacefulMode(!_peacefulNoMonsters);
        }

        public void SetPeacefulMode(bool peaceful)
        {
            _peacefulNoMonsters = peaceful;

            if (_peacefulNoMonsters)
            {
                _autoCombatEnabled = false;
                _autoApproachAttackPending = false;
                _selectedServerTargetId = "";
                _selectedServerTargetWireId = 0;
                MobileControls?.AutoBtn?.SetToggled(false);

                if (_worldMobsContainer != null) _worldMobsContainer.Visible = false;
                if (_entityManager != null)
                {
                    foreach (var kv in _entityManager.Views)
                        kv.Value.SetSelectedTarget(false);
                    _entityManager.Visible = false;
                    _entityManager.SetProcess(false);
                }
                if (TargetBossFrame != null) TargetBossFrame.Visible = false;
                if (_targetRingMesh != null) _targetRingMesh.Visible = false;
            }
            else
            {
                bool hasServerMobs = _entityManager != null && _entityManager.Count > 0;
                if (_worldMobsContainer != null) _worldMobsContainer.Visible = !hasServerMobs;
                if (_entityManager != null)
                {
                    _entityManager.Visible = true;
                    _entityManager.SetProcess(true);
                }
                bool hudVisible = _mapBuilderDock == null || !_mapBuilderDock.IsBuilderActive;
                if (TargetBossFrame != null) TargetBossFrame.Visible = hudVisible;
                if (_targetRingMesh != null) _targetRingMesh.Visible = true;
            }

            UpdateQuestTrackerDisplay();
            PeacefulModeChanged?.Invoke(_peacefulNoMonsters);
        }

        private void CycleWorldTimeOfDay()
        {
            WorldDayPhase nextPhase = _dayNightCycle.CycleNextPreset(_mapDoc);
            NavigationTopBar?.SetWorldClock(
                _dayNightCycle.PhaseIconGlyph,
                _dayNightCycle.FormattedClockString,
                _dayNightCycle.PhaseDisplayName,
                nextPhase);
            ChatWidget?.AppendSystemMessage(
                $"World Time shifted to {_dayNightCycle.FormattedClockString} ({_dayNightCycle.PhaseDisplayName}).");
        }

        private void CycleJobClassForTest()
        {
            string jobName = _growth.CycleNextJobClass();
            SyncGrowthHud();
            UpdateQuestTrackerDisplay();
            var skills = _growth.GetCurrentJobSkills();
            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -90), $"JOB CLASS: {jobName.ToUpperInvariant()}!");
            ChatWidget?.AppendSystemMessage(
                $"[Job Change] Switched to {jobName} (Wpn: {_growth.EquippedWeaponKind}) | Hotbar: [1] {skills[0].ButtonLabel} ({skills[0].Element}), [2] {skills[1].ButtonLabel} ({skills[1].Element}), [3] {skills[2].ButtonLabel} ({skills[2].Element}).");
        }

        private void TriggerRefineAndCardCycleForTest()
        {
            _growth.AttemptRefineWeapon(out string refineMsg);
            _growth.CycleNextSocketedCard(out string cardMsg);
            SyncGrowthHud();
            EquipmentWardrobeModal?.RefreshGrowthDisplay();
            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            CombatText?.SpawnSkillShout(
                centerScreen + new Vector2(0, -95),
                $"+{_growth.WeaponRefineLevel} WPN | ATK +{_growth.TotalBonusPAtk} | HP +{_growth.TotalBonusMaxHp}");
            ChatWidget?.AppendSystemMessage(refineMsg);
            ChatWidget?.AppendSystemMessage(cardMsg);
            ChatWidget?.AppendSystemMessage($"[Growth Summary] {_growth.FormatGrowthSummaryLine()}");
        }

        private void TriggerSiegeStrikeForTest()
        {
            // When barricades are up, deal a heavy siege breach hit; once Emperium is exposed, alternate a skill block check or normal-attack strike
            bool wasBarricadePhase = _growth.SiegeBarricadesRemaining > 0;
            var (_, _, captured) = _growth.ApplySiegeAttack(
                rawDamage: wasBarricadePhase ? 80_000L : 65_000L,
                isSkillAttack: false,
                attackElement: "Neutral",
                attackerGuild: "Freja Knights [ATK]",
                out string siegeBannerMsg);

            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            string shout = captured
                ? $"CASTLE CAPTURED: {_growth.ActiveCastle.Name.ToUpperInvariant()}!"
                : (wasBarricadePhase
                    ? $"SIEGE BARRICADE BREACHED! ({_growth.SiegeBarricadesRemaining}/4)"
                    : $"EMPERIUM NORMAL HIT! ({_growth.EmperiumHp:N0} HP)");
            CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -105), shout);
            ChatWidget?.AppendSystemMessage(siegeBannerMsg);
            ChatWidget?.AppendSystemMessage($"[Siege Status] {_growth.FormatSiegeStatusLine()}");
        }

        private void SyncGrowthHud()
        {
            string refineTag = _growth.WeaponRefineLevel > 0 ? $" +{_growth.WeaponRefineLevel}" : "";
            PlayerStatusFrame?.SetLevelAndJob(
                _growth.BaseLevel,
                _growth.JobLevel,
                $"Player ({_growth.CurrentJobDisplayName}{refineTag})");

            if (PlayerExpBar != null)
            {
                PlayerExpBar.BaseExpPercent = _growth.BaseExpPercent;
                PlayerExpBar.JobExpPercent = _growth.JobExpPercent;
                PlayerExpBar.UpdateDisplay();
            }

            // Sync active Job Class Skill names onto the 3 MobileControls SkillButtons
            var skills = _growth.GetCurrentJobSkills();
            if (MobileControls?.Skill1Btn != null)
            {
                MobileControls.Skill1Btn.LabelText = skills[0].ButtonLabel;
                MobileControls.Skill1Btn.QueueRedraw();
            }
            if (MobileControls?.Skill2Btn != null)
            {
                MobileControls.Skill2Btn.LabelText = skills[1].ButtonLabel;
                MobileControls.Skill2Btn.QueueRedraw();
            }
            if (MobileControls?.Skill3Btn != null)
            {
                MobileControls.Skill3Btn.LabelText = skills[2].ButtonLabel;
                MobileControls.Skill3Btn.QueueRedraw();
            }
        }

        private void ToggleAutoCombat()
        {
            SetAutoCombat(!_autoCombatEnabled);
        }

        public void SetAutoCombat(bool enabled)
        {
            if (enabled && _peacefulNoMonsters)
            {
                SetPeacefulMode(false);
            }

            _autoCombatEnabled = enabled;
            MobileControls?.AutoBtn?.SetToggled(_autoCombatEnabled);
            UpdateQuestTrackerDisplay();

            if (_autoCombatEnabled)
            {
                if (string.IsNullOrEmpty(_selectedServerTargetId))
                    LockNearestServerMob();
                ChatWidget?.AppendSystemMessage("[Auto-Combat] ON \u2014 Auto-hunting nearby Freja monsters.");
            }
            else
            {
                _autoApproachAttackPending = false;
                ChatWidget?.AppendSystemMessage("[Auto-Combat] OFF \u2014 Manual control resumed.");
            }
        }

        private void UpdateQuestTrackerDisplay()
        {
            var activeQuest = _growth.ActiveQuest;
            string categoryBadge = activeQuest.Category switch
            {
                "main_story" => "[Main]",
                "job_change" => "[Job]",
                "side_story" => "[Side]",
                "daily_bounty" => "[Bounty]",
                _ => "[Quest]"
            };

            if (_questTitleLabel != null)
            {
                _questTitleLabel.Text = _peacefulNoMonsters
                    ? "[Sandbox] 3D Terrain & Tower Test"
                    : $"{categoryBadge} {activeQuest.Title}";
            }
            if (_questTargetLabel != null)
            {
                _questTargetLabel.Text = _peacefulNoMonsters
                    ? "Walk West up Watchtower 2F Stairs"
                    : $"{activeQuest.TargetText} ({_growth.QuestKillCount} / {activeQuest.KillGoal})";
            }
            if (_questHintLabel != null)
            {
                if (_peacefulNoMonsters)
                {
                    _questHintLabel.Text = "\ud83d\udd4a Peaceful (No Mobs) \u2014 Press [P] for Mobs";
                    _questHintLabel.Modulate = new Color(0.45f, 0.96f, 0.68f, 1f);
                }
                else
                {
                    _questHintLabel.Text = _autoCombatEnabled
                        ? "\u25cf Auto-Hunting Active (Tap to pause)"
                        : "\u25b8 Tap or [AUTO] | [G] Job | [H] Refine | [V] Siege";
                    _questHintLabel.Modulate = _autoCombatEnabled
                        ? new Color(0.35f, 1.0f, 0.58f, 1f)
                        : new Color(0.95f, 0.90f, 0.58f, 0.95f);
                }
            }
        }

        private void RecordQuestMonsterKill()
        {
            // Grant monster kill Base/Job EXP and advance active Quest Board entry
            bool monsterLeveled = _growth.GrantExp(95, 70, out string? monsterLevelMsg);
            bool questCompleted = _growth.RecordMonsterKill(out string? questMsg, out string? jobPromotionMsg);

            SyncGrowthHud();
            UpdateQuestTrackerDisplay();

            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            if (monsterLeveled && !string.IsNullOrEmpty(monsterLevelMsg))
            {
                CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -85), monsterLevelMsg);
                ChatWidget?.AppendSystemMessage($"[Growth] {monsterLevelMsg} ({_growth.CurrentJobDisplayName})");
            }

            if (questCompleted && !string.IsNullOrEmpty(questMsg))
            {
                CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -115), "QUEST COMPLETE!");
                ChatWidget?.AppendSystemMessage(questMsg);
            }

            if (!string.IsNullOrEmpty(jobPromotionMsg))
            {
                CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -145), jobPromotionMsg);
                ChatWidget?.AppendSystemMessage($"[Job Trial] {jobPromotionMsg}");
            }
        }

        private void VerifyMainSceneSpringBounds()
        {
            if (PlayerAvatar == null || _playerAnimController == null)
                return;
            var skel = PlayerAvatar.FindChild("GeneralSkeleton", true, false) as Skeleton3D
                ?? PlayerAvatar.FindChild("Skeleton3D", true, false) as Skeleton3D;
            if (skel == null)
            {
                foreach (Node n in PlayerAvatar.FindChildren("*", nameof(Skeleton3D), true, false))
                {
                    if (n is Skeleton3D found) { skel = found; break; }
                }
            }
            if (skel == null)
                return;

            var secBones = new List<(int idx, Quaternion rest)>();
            for (int i = 0; i < skel.GetBoneCount(); i++)
            {
                if (skel.GetBoneName(i).StartsWith("sec_", StringComparison.OrdinalIgnoreCase))
                    secBones.Add((i, skel.GetBoneRest(i).Basis.GetRotationQuaternion().Normalized()));
            }
            Vector3 savedPos = PlayerAvatar.Position;
            int nanCount = 0;
            float maxAngleDeg = 0f;
            float maxStepJumpDeg = 0f;
            var prevRots = new Dictionary<int, Quaternion>();
            var phases = new (string label, Vector3 vel, bool atk)[]
            {
                ("walk", new Vector3(0f, 0f, -1.8f), false),
                ("run", new Vector3(0f, 0f, -4.5f), false),
                ("attack", Vector3.Zero, true),
            };
            foreach (var ph in phases)
            {
                _playerAnimController.Update(isAlive: true, velocity: ph.vel, isAttacking: ph.atk);
                for (int step = 0; step < 8; step++)
                {
                    PlayerAvatar.Position += ph.vel * 0.03f;
                    _playerAnimController.StepSecondarySprings(0.03);
                    foreach (var (bi, restQ) in secBones)
                    {
                        Quaternion q = skel.GetBonePoseRotation(bi);
                        if (!q.IsFinite() || !q.IsNormalized())
                            nanCount++;
                        float ang = Mathf.RadToDeg(restQ.AngleTo(q.Normalized()));
                        if (ang > maxAngleDeg)
                            maxAngleDeg = ang;
                        if (prevRots.TryGetValue(bi, out Quaternion pq))
                        {
                            float jump = Mathf.RadToDeg(pq.AngleTo(q.Normalized()));
                            if (jump > maxStepJumpDeg)
                                maxStepJumpDeg = jump;
                        }
                        prevRots[bi] = q.Normalized();
                    }
                }
            }
            PlayerAvatar.Position = savedPos;
            _playerAnimController.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
            bool ok = nanCount == 0 && maxAngleDeg <= 75.0f && maxStepJumpDeg <= 45.0f && secBones.Count > 0;
            GD.Print($"[MainSceneSpringBounds] sec_bones={secBones.Count} nan={nanCount} max_deflect_deg={maxAngleDeg:F2} max_step_jump_deg={maxStepJumpDeg:F2} {(ok ? "PASS" : "FAIL")}");
        }

        private void ClearPlayerAvatarModel()
        {
            foreach (Node child in PlayerAvatar!.GetChildren())
            {
                if (child.Name == "DropShadow")
                    continue;
                PlayerAvatar.RemoveChild(child);
                child.QueueFree();
            }
        }

        private static void EnsurePlayerDropShadow(Node3D avatarRoot)
        {
            var shadow = avatarRoot.GetNodeOrNull<MeshInstance3D>("DropShadow");
            if (shadow == null)
            {
                shadow = new MeshInstance3D { Name = "DropShadow" };
                avatarRoot.AddChild(shadow);
            }
            shadow.Mesh = new CylinderMesh
            {
                TopRadius = 0.21f,
                BottomRadius = 0.21f,
                Height = 0.006f,
                RadialSegments = 24
            };
            shadow.Position = new Vector3(0f, 0.003f, 0f);
            shadow.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            shadow.MaterialOverride = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                AlbedoColor = new Color(0.06f, 0.06f, 0.09f, 0.36f)
            };
        }

        public static float MeasurePlayerLowestVertexWorldY(Node3D avatarRoot)
        {
            float minY = float.MaxValue;
            foreach (Node n in avatarRoot.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is not MeshInstance3D mi || mi.Mesh == null)
                    continue;
                if (mi.Name == "DropShadow" || mi.Name == "OverheadHpBg" || mi.Name == "OverheadHpFill")
                    continue;
                bool underSkel = false;
                for (Node? p = mi.GetParent(); p != null && p != avatarRoot.GetParent(); p = p.GetParent())
                {
                    if (p is Skeleton3D)
                    {
                        underSkel = true;
                        break;
                    }
                }
                if (!underSkel)
                    continue;
                Transform3D xf = mi.GlobalTransform;
                int surfCount = mi.Mesh.GetSurfaceCount();
                bool sampledVerts = false;
                for (int s = 0; s < surfCount; s++)
                {
                    Godot.Collections.Array arrays = mi.Mesh.SurfaceGetArrays(s);
                    if (arrays.Count > (int)Mesh.ArrayType.Vertex && arrays[(int)Mesh.ArrayType.Vertex].VariantType == Variant.Type.PackedVector3Array)
                    {
                        Vector3[] verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                        for (int vi = 0; vi < verts.Length; vi++)
                        {
                            float wy = (xf * verts[vi]).Y;
                            if (wy < minY)
                                minY = wy;
                            sampledVerts = true;
                        }
                    }
                }
                if (!sampledVerts)
                {
                    Aabb box = xf * mi.GetAabb();
                    if (box.Position.Y < minY)
                        minY = box.Position.Y;
                }
            }
            return minY < float.MaxValue * 0.5f ? minY : avatarRoot.GlobalPosition.Y;
        }

        private static void AlignAvatarModelToGround(Node3D avatarRoot, Node3D? modelChild)
        {
            if (modelChild == null || modelChild == avatarRoot)
                return;
            float lowestY = MeasurePlayerLowestVertexWorldY(avatarRoot);
            float footOffset = lowestY - avatarRoot.GlobalPosition.Y;
            if (Mathf.Abs(footOffset) > 0.001f && Mathf.Abs(footOffset) <= 0.25f)
            {
                modelChild.Position = new Vector3(modelChild.Position.X, modelChild.Position.Y - footOffset, modelChild.Position.Z);
            }
        }

        private static void SetClipLoop(AnimationPlayer player, string clipName, Animation.LoopModeEnum mode)
        {
            if (player.HasAnimation(clipName))
            {
                var anim = player.GetAnimation(clipName);
                if (anim != null) anim.LoopMode = mode;
            }
        }

        private void ApplyMobileSafeArea()
        {
            Rect2I safeArea = DisplayServer.GetDisplaySafeArea();
            Vector2I windowSize = DisplayServer.WindowGetSize();
            if (windowSize.X <= 0 || windowSize.Y <= 0) return;

            float leftInset = Mathf.Max(_customSafeInset, safeArea.Position.X * 0.5f);
            float rightInset = Mathf.Max(_customSafeInset, (windowSize.X - (safeArea.Position.X + safeArea.Size.X)) * 0.5f);

            if (PlayerStatusFrame != null)
            {
                PlayerStatusFrame.OffsetLeft = leftInset;
                PlayerStatusFrame.OffsetRight = leftInset + 320f;
            }

            var questTracker = GetNodeOrNull<Control>("UI/HUD/QuestTracker");
            if (questTracker != null)
            {
                questTracker.OffsetLeft = leftInset;
                questTracker.OffsetRight = leftInset + 240f;
            }

            if (StatusLabel != null)
            {
                StatusLabel.OffsetLeft = leftInset;
                StatusLabel.OffsetRight = leftInset + 240f;
            }

            _tuningDrawer?.SetLeftInset(leftInset);

            if (MobileControls?.Joystick != null)
            {
                MobileControls.Joystick.OffsetLeft = leftInset + 26f;
                MobileControls.Joystick.OffsetRight = leftInset + 200f;
            }

            var actionCluster = MobileControls?.GetNodeOrNull<Control>("ActionCluster");
            if (actionCluster != null)
            {
                actionCluster.OffsetRight = -rightInset;
                actionCluster.OffsetLeft = -rightInset - 335f;
                actionCluster.PivotOffset = new Vector2(335f, 325f);
                actionCluster.Scale = Vector2.One * _actionClusterScale;
            }
        }

        /// <summary>
        /// Synchronizes ServerArenaCenter, dynamically resizes and subdivides the 3D meadow Floor PlaneMesh,
        /// uploads 3D Altitude &amp; Terrace shader uniforms to the GPU vertex shader, and snaps static scene props
        /// to their terrain elevation.
        /// </summary>
        public void SyncMapFloorAndBounds()
        {
            if (_mapDoc == null)
                return;

            ServerArenaCenter = _mapDoc.ServerCenter;
            TerrainElevation.GlobalAmplitude = _mapDoc.TerrainAmplitude;

            if (_entityManager != null)
            {
                _entityManager.MapDocument = _mapDoc;
            }

            // Build Single-Source-of-Truth 3D ArrayMesh directly from TerrainElevation so GPU triangles
            // and CPU SampleBaseTerrainHeight match to within 0.0001m (zero floating or sinking)
            var floorNode = GetNodeOrNull<MeshInstance3D>("Floor");
            if (floorNode != null)
            {
                float worldW = _mapDoc.Width * ServerCoordScale;
                float worldH = _mapDoc.Height * ServerCoordScale;
                float floorW = Mathf.Max(200f, worldW * 1.35f);
                float floorH = Mathf.Max(200f, worldH * 1.35f);
                var surfaceMat = floorNode.GetSurfaceOverrideMaterial(0);
                floorNode.Mesh = TerrainElevation.BuildTerrainMesh(floorW, floorH, _mapDoc);
                if (surfaceMat != null)
                {
                    floorNode.SetSurfaceOverrideMaterial(0, surfaceMat);
                }
            }

            // Snap static scene props (Trees, Rocks, Bushes, CobblestonePath, Props) to the 3D terrain altitude
            var envProps = GetNodeOrNull<Node3D>("EnvironmentProps");
            if (envProps != null)
            {
                foreach (Node group in envProps.GetChildren())
                {
                    if (group is not Node3D group3D || group3D == _meadowRingRoot || group3D == _zoneScene?.Root)
                        continue;

                    bool isPathTile = group3D.Name == "CobblestonePath";
                    foreach (Node prop in group.GetChildren())
                    {
                        if (prop is Node3D prop3D)
                        {
                            float groundY = TerrainElevation.SampleBaseTerrainHeight(prop3D.Position.X, prop3D.Position.Z, _mapDoc);
                            prop3D.Position = new Vector3(
                                prop3D.Position.X,
                                groundY + (isPathTile ? 0.02f : 0f),
                                prop3D.Position.Z);
                        }
                    }
                }
            }
        }

        /// <summary>
        /// Loads the unified map JSON (content/maps/freja-south-gate.json), initializes
        /// the On-Demand Spatial Chunk Streamer (MapChunkStreamer), and registers all 3D props
        /// with SmartCameraOccluder so any prop blocking the camera auto-fades cleanly.
        /// </summary>
        /// <summary>F-183: ATLAS_MAP_ID picks the map document; unset keeps the default meadow.</summary>
        public static string ResolveMapId(string? env) => string.IsNullOrWhiteSpace(env) ? "freja-south-gate" : env.Trim();

        private void PopulateMeadowEnvironment()
        {
            var envProps = GetNodeOrNull<Node3D>("EnvironmentProps");
            if (envProps == null)
                return;

            // Upgrade existing static scene props to warm painterly shading without black outline NextPass
            EntityView.ApplyAnimeToonShading(envProps, EntityKind.Npc, includeOutline: false);
            _cameraOccluder.RegisterEnvironmentHierarchy(envProps);

            _meadowRingRoot = new Node3D { Name = "MeadowRing" };
            envProps.AddChild(_meadowRingRoot);

            _mapDoc = UnifiedMapDocument.LoadOrDefault(ResolveMapId(OS.GetEnvironment("ATLAS_MAP_ID")));
            SyncMapFloorAndBounds();
            if (!string.IsNullOrWhiteSpace(_mapDoc.VisualScene))
                _zoneScene = HuntingZoneSceneLoader.Load(_mapDoc, envProps);
            if (_zoneScene?.Biome?.TerrainMaterial is { } biomeFloor)
                GetNodeOrNull<MeshInstance3D>("Floor")?.SetSurfaceOverrideMaterial(0, biomeFloor);
            _dayNightCycle.SetBiomeAtmosphereLock(this, _zoneScene?.Biome, _mapDoc.MapId);

            _chunkStreamer = new MapChunkStreamer(_meadowRingRoot, _mapDoc, _cameraOccluder);
            Vector3 initialFocus = PlayerAvatar?.Position ?? Vector3.Zero;
            _chunkStreamer.UpdateStreaming(initialFocus, forceReload: true);
        }

        private void SpawnWorldMonsters()
        {
            _worldMobsContainer = new Node3D { Name = "WorldMonsters" };
            AddChild(_worldMobsContainer);

            // Golden pulsing target selection ring
            var ringCyl = new CylinderMesh
            {
                TopRadius = 1.15f,
                BottomRadius = 1.15f,
                Height = 0.03f,
                RadialSegments = 32
            };
            var ringMat = new StandardMaterial3D
            {
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                AlbedoColor = new Color(1.0f, 0.84f, 0.22f, 0.55f)
            };
            _targetRingMesh = new MeshInstance3D
            {
                Name = "TargetSelectionRing",
                Mesh = ringCyl,
                MaterialOverride = ringMat,
                Position = new Vector3(0f, 0.04f, 0f)
            };
            AddChild(_targetRingMesh);

            // 1. Catalog MVP Boss: Lv.63 Orc Warlord (Earth / DemiHuman / Large) from contracts/content/mobs.json
            SpawnSingleMonster(
                _worldMobsContainer,
                assetKey: "mob:aggressive",
                fallbackPath: "",
                name: "Lv.63 Orc Warlord",
                badge: "MVP Boss",
                element: "Earth / Large",
                sizeClass: "Large",
                hp: 144500,
                maxHp: 144500,
                segments: 4,
                pos: new Vector3(0f, TerrainElevation.SampleHeight(0f, -4.8f, _mapDoc), -4.8f),
                scale: 1.38f,
                nameColor: new Color(1.0f, 0.86f, 0.32f, 1f)
            );

            // 2. Catalog Elite Mob: Lv.33 Skeleton Soldier (Undead / Medium) from contracts/content/mobs.json
            SpawnSingleMonster(
                _worldMobsContainer,
                assetKey: "mob:spear_thrower",
                fallbackPath: "",
                name: "Lv.33 Skeleton Soldier",
                badge: "Elite Mob",
                element: "Undead / Medium",
                sizeClass: "Medium",
                hp: 42000,
                maxHp: 42000,
                segments: 2,
                pos: new Vector3(3.8f, TerrainElevation.SampleHeight(3.8f, -3.6f, _mapDoc), -3.6f),
                scale: 1.05f,
                nameColor: new Color(1.0f, 0.55f, 0.45f, 1f)
            );

            // 3. Catalog GvG Castle Siege Crystal: Holy Emperium (Kriemhild) from contracts/content/castles.json
            var castle = _growth.ActiveCastle;
            SpawnSingleMonster(
                _worldMobsContainer,
                assetKey: "castle:emperium",
                fallbackPath: "",
                name: "Kriemhild Emperium",
                badge: "WoE Crystal",
                element: $"{castle.Emperium.Element} / {castle.Emperium.Size}",
                sizeClass: castle.Emperium.Size,
                hp: castle.Emperium.Hp,
                maxHp: castle.Emperium.Hp,
                segments: 4,
                pos: new Vector3(-3.8f, TerrainElevation.SampleHeight(-3.8f, -3.6f, _mapDoc), -3.6f),
                scale: 1.15f,
                nameColor: new Color(1.0f, 0.92f, 0.38f, 1f),
                onlyNormalAttackDamage: castle.Emperium.OnlyNormalAttackDamage
            );

            UpdateTargetRingPosition();
        }

        private void SpawnSingleMonster(
            Node3D parent,
            string assetKey,
            string fallbackPath,
            string name,
            string badge,
            string element,
            string sizeClass,
            long hp,
            long maxHp,
            int segments,
            Vector3 pos,
            float scale,
            Color nameColor,
            bool onlyNormalAttackDamage = false)
        {
            Node3D? mobRoot = null;
            if (!onlyNormalAttackDamage && AssetRegistry.Instance != null)
            {
                var packed = AssetRegistry.Instance.Resolve(assetKey, out ResolveTier tier);
                if (tier != ResolveTier.Capsule)
                {
                    mobRoot = packed?.Instantiate() as Node3D;
                }
            }
            if (mobRoot == null && !string.IsNullOrEmpty(fallbackPath) && ResourceLoader.Exists(fallbackPath))
            {
                mobRoot = GD.Load<PackedScene>(fallbackPath)?.Instantiate() as Node3D;
            }
            if (mobRoot == null)
            {
                mobRoot = new Node3D();
                if (onlyNormalAttackDamage)
                {
                    // Radiant Golden Holy Emperium Crystal mesh
                    var crystalMesh = new MeshInstance3D
                    {
                        Mesh = new PrismMesh { Size = new Vector3(1.1f, 1.85f, 1.1f) },
                        Position = new Vector3(0f, 0.95f, 0f),
                        MaterialOverride = new StandardMaterial3D
                        {
                            AlbedoColor = new Color(1.0f, 0.85f, 0.25f, 0.92f),
                            EmissionEnabled = true,
                            Emission = new Color(1.0f, 0.78f, 0.18f),
                            EmissionEnergyMultiplier = 1.6f,
                            Roughness = 0.15f,
                            Metallic = 0.35f
                        }
                    };
                    mobRoot.AddChild(crystalMesh);
                }
            }

            EntityView.ApplyAnimeToonShading(mobRoot, EntityKind.Mob);

            mobRoot.Position = pos;
            mobRoot.Scale = Vector3.One * scale;
            // Face +Z toward the player at origin
            mobRoot.Rotation = new Vector3(0f, 0f, 0f);
            parent.AddChild(mobRoot);

            var animOverrides = AssetRegistry.Instance?.ResolveAnimOverrides(assetKey);
            var animCtrl = new AnimationController(mobRoot, animOverrides);
            animCtrl.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);

            // Overhead 3D Billboard Nameplate
            var nameLabel = new Label3D
            {
                Text = $"[{badge}] {name}",
                PixelSize = 0.0065f,
                FontSize = 20,
                OutlineSize = 6,
                Modulate = nameColor,
                OutlineModulate = new Color(0.05f, 0.05f, 0.08f, 0.95f),
                Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                Position = new Vector3(0f, 2.30f, 0f)
            };
            mobRoot.AddChild(nameLabel);

            // Overhead 3D HP Bar background & crimson fill
            var hpBgMesh = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(1.10f, 0.085f, 0.03f) },
                Position = new Vector3(0f, 2.02f, 0f),
                MaterialOverride = new StandardMaterial3D
                {
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                    BillboardKeepScale = true,
                    AlbedoColor = new Color(0.08f, 0.08f, 0.12f, 0.9f)
                }
            };
            mobRoot.AddChild(hpBgMesh);

            var hpFillMesh = new MeshInstance3D
            {
                Mesh = new BoxMesh { Size = new Vector3(1.06f, 0.062f, 0.04f) },
                Position = new Vector3(0f, 2.02f, 0.01f),
                MaterialOverride = new StandardMaterial3D
                {
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                    BillboardKeepScale = true,
                    AlbedoColor = new Color(0.92f, 0.18f, 0.18f, 1f)
                }
            };
            mobRoot.AddChild(hpFillMesh);

            _worldMobs.Add(new WorldMobEntry
            {
                Name = name,
                TitleBadge = badge,
                ElementType = element,
                SizeClass = sizeClass,
                OnlyNormalAttackDamage = onlyNormalAttackDamage,
                CurrentHp = hp,
                MaxHp = maxHp,
                BarSegments = segments,
                Root = mobRoot,
                Anim = animCtrl,
                HpFillBar = hpFillMesh
            });
        }

        private Node3D? GetActiveTargetRoot()
        {
            if (_peacefulNoMonsters)
                return null;

            if (_entityManager != null &&
                !string.IsNullOrEmpty(_selectedServerTargetId) &&
                _entityManager.TryGetEntityView(_selectedServerTargetId, out EntityView? serverView) &&
                serverView != null &&
                serverView.Alive &&
                GodotObject.IsInstanceValid(serverView.Root))
            {
                return serverView.Root;
            }

            if (_worldMobs.Count > 0 && (_worldMobsContainer == null || _worldMobsContainer.Visible))
            {
                var target = _worldMobs[_selectedMobIndex % _worldMobs.Count];
                if (GodotObject.IsInstanceValid(target.Root))
                    return target.Root;
            }
            return null;
        }

        private bool LockNearestServerMob()
        {
            if (_peacefulNoMonsters || _entityManager == null || _entityManager.Count == 0)
                return false;

            Vector3 playerPos = PlayerAvatar?.Position ?? Vector3.Zero;
            EntityView? nearestMob = null;
            float bestDistSq = float.MaxValue;
            foreach (var kv in _entityManager.Views)
            {
                if (kv.Value.Kind == EntityKind.Mob && kv.Value.Alive && GodotObject.IsInstanceValid(kv.Value.Root))
                {
                    float dSq = kv.Value.Root.Position.DistanceSquaredTo(playerPos);
                    if (dSq < bestDistSq)
                    {
                        bestDistSq = dSq;
                        nearestMob = kv.Value;
                    }
                }
            }
            if (nearestMob != null)
            {
                SelectServerTarget(nearestMob, announceInChat: false);
                return true;
            }
            return false;
        }

        private void SelectServerTarget(EntityView serverMob, bool announceInChat)
        {
            if (_entityManager != null)
            {
                foreach (var kv in _entityManager.Views)
                {
                    kv.Value.SetSelectedTarget(kv.Value.WireId == serverMob.WireId);
                }
            }

            _selectedServerTargetId = serverMob.WireId.ToString();
            _selectedServerTargetWireId = serverMob.WireId;

            string mobName = EntityKeys.FormatMobDisplayName(serverMob.RawMobType);
            string badge = EntityKeys.FormatMobBadge(serverMob.RawMobType);
            string elem = EntityKeys.FormatMobElement(serverMob.RawMobType);

            if (TargetBossFrame != null)
            {
                TargetBossFrame.TargetName = mobName;
                TargetBossFrame.TitleBadge = badge;
                TargetBossFrame.ElementType = elem;
                TargetBossFrame.CurrentHp = (long)Mathf.Round(serverMob.CurrentHealth);
                TargetBossFrame.MaxHp = (long)Mathf.Max(1f, Mathf.Round(serverMob.MaxHealth));
                TargetBossFrame.BarSegments = badge == "MVP Boss" ? 4 : 2;
                TargetBossFrame.UpdateDisplay();
            }

            UpdateTargetRingPosition();
            if (announceInChat)
            {
                ChatWidget?.AppendSystemMessage($"Target locked (Live Server): {mobName} [#{serverMob.WireId % 1000:D3}]");
            }
        }

        private void UpdateTargetRingPosition()
        {
            if (_targetRingMesh == null) return;
            Node3D? targetRoot = GetActiveTargetRoot();
            if (targetRoot != null)
            {
                float groundY = TerrainElevation.SampleHeight(targetRoot.Position.X, targetRoot.Position.Z, _mapDoc, targetRoot.Position.Y);
                _targetRingMesh.Position = new Vector3(targetRoot.Position.X, groundY + 0.04f, targetRoot.Position.Z);
            }
        }

        public override void _UnhandledInput(InputEvent @event)
        {
            if (_mapBuilderDock != null && _mapBuilderDock.IsBuilderActive)
                return;
            if (OS.GetEnvironment("ATLAS_TEST_TOWER_2F_POSE") == "1" || OS.GetEnvironment("ATLAS_TEST_OCCLUSION_POSE") == "1")
                return;

            // Camera orbit on right-side screen drag or right-mouse drag
            if (@event is InputEventScreenDrag touchDrag)
            {
                float viewportWidth = GetViewport()?.GetVisibleRect().Size.X ?? 1280f;
                // Only orbit when dragging on the upper/right half outside the bottom-left thumbstick
                if (touchDrag.Position.X > viewportWidth * 0.32f || touchDrag.Position.Y < (GetViewport()?.GetVisibleRect().Size.Y ?? 720f) * 0.55f)
                {
                    _cameraYaw -= touchDrag.Relative.X * 0.006f;
                    _cameraPitch = Mathf.Clamp(_cameraPitch + touchDrag.Relative.Y * 0.004f, 0.25f, 1.15f);
                }
            }
            else if (@event is InputEventMouseMotion mouseMotion && (mouseMotion.ButtonMask & MouseButtonMask.Right) != 0)
            {
                _cameraYaw -= mouseMotion.Relative.X * 0.006f;
                _cameraPitch = Mathf.Clamp(_cameraPitch + mouseMotion.Relative.Y * 0.004f, 0.25f, 1.15f);
            }
            else if (@event is InputEventMouseButton wheel)
            {
                if (wheel.ButtonIndex == MouseButton.WheelUp && wheel.Pressed)
                    _cameraDistance = CameraZoom.Zoomed(_cameraDistance, -1);
                else if (wheel.ButtonIndex == MouseButton.WheelDown && wheel.Pressed)
                    _cameraDistance = CameraZoom.Zoomed(_cameraDistance, +1);
            }

            if (@event is InputEventKey keyEvent && keyEvent.Pressed && !keyEvent.Echo)
            {
                var focusOwner = GetViewport()?.GuiGetFocusOwner();
                bool isTyping = focusOwner is LineEdit or TextEdit;

                if (keyEvent.Keycode == Key.Quoteleft || keyEvent.Keycode == Key.F10)
                {
                    _tuningDrawer?.ToggleDrawer();
                    GetViewport()?.SetInputAsHandled();
                    return;
                }

                if (keyEvent.Keycode == Key.Escape)
                {
                    if (EquipmentWardrobeModal != null && EquipmentWardrobeModal.Visible)
                    {
                        EquipmentWardrobeModal.Close();
                        GetViewport()?.SetInputAsHandled();
                        return;
                    }
                    if (_metaShell != null && _metaShell.Visible)
                    {
                        _metaShell.SetOpen(false);
                        GetViewport()?.SetInputAsHandled();
                        return;
                    }
                    if (ChatWidget != null && ChatWidget.IsExpanded)
                    {
                        ChatWidget.SetExpanded(false);
                        GetViewport()?.SetInputAsHandled();
                        return;
                    }
                    focusOwner?.ReleaseFocus();
                    GetViewport()?.SetInputAsHandled();
                    return;
                }

                if (keyEvent.Keycode == Key.Enter || keyEvent.Keycode == Key.KpEnter)
                {
                    if (ChatWidget != null)
                    {
                        if (!ChatWidget.IsExpanded)
                        {
                            ChatWidget.SetExpanded(true);
                            ChatWidget.InputField?.GrabFocus();
                        }
                        else if (isTyping)
                        {
                            ChatWidget.Submit();
                        }
                        else
                        {
                            ChatWidget.InputField?.GrabFocus();
                        }
                        GetViewport()?.SetInputAsHandled();
                        return;
                    }
                }

                if (isTyping)
                {
                    return;
                }

                var jobSkills = _growth.GetCurrentJobSkills();

                // Gameplay desktop keyboard shortcuts
                switch (keyEvent.Keycode)
                {
                    case Key.Space:
                        MobileControls?.AttackBtn?.TriggerCooldown(0.45f);
                        TriggerAttack();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Shift:
                        MobileControls?.DashBtn?.TriggerCooldown(2.5f);
                        TriggerDash();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Key1:
                    case Key.Q:
                    case Key.J:
                        MobileControls?.Skill1Btn?.TriggerCooldown(jobSkills[0].CooldownSec);
                        TriggerSkill(1);
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Key2:
                    case Key.E:
                    case Key.K:
                        MobileControls?.Skill2Btn?.TriggerCooldown(jobSkills[1].CooldownSec);
                        TriggerSkill(2);
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Key3:
                    case Key.R:
                    case Key.L:
                        MobileControls?.Skill3Btn?.TriggerCooldown(jobSkills[2].CooldownSec);
                        TriggerSkill(3);
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.F:
                        if (PlayerAvatar != null && _maroPoc?.TryInteractNearest(PlayerAvatar.Position) == true)
                        {
                            GetViewport()?.SetInputAsHandled();
                            return;
                        }
                        break;
                    case Key.F1:
                        MobileControls?.PotionHpBtn?.TriggerCooldown(1.5f);
                        TriggerPotion("hp");
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.F3:
                        MobileControls?.PotionSpBtn?.TriggerCooldown(1.5f);
                        TriggerPotion("sp");
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Tab:
                        MobileControls?.TargetBtn?.TriggerCooldown(0.3f);
                        TriggerTargetSwitch();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Z:
                        ToggleAutoCombat();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.P:
                        TogglePeacefulMode();
                        ChatWidget?.AppendSystemMessage(_peacefulNoMonsters
                            ? "\ud83d\udd4a Peaceful Exploration Mode ON \u2014 All monsters hidden for 3D terrain/tower testing."
                            : "\u2694 Combat Mode ON \u2014 World monsters enabled.");
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.T:
                        CycleWorldTimeOfDay();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.G:
                        CycleJobClassForTest();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.H:
                        TriggerRefineAndCardCycleForTest();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.V:
                        TriggerSiegeStrikeForTest();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.B:
                    case Key.I:
                        if (EquipmentWardrobeModal != null)
                        {
                            if (EquipmentWardrobeModal.Visible)
                                EquipmentWardrobeModal.Close();
                            else
                                EquipmentWardrobeModal.Open();
                            GetViewport()?.SetInputAsHandled();
                        }
                        break;
                    case Key.M:
                    case Key.C:
                        _metaShell?.Toggle();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.F12:
                        var img = GetViewport()?.GetTexture()?.GetImage();
                        if (img != null)
                        {
                            img.SavePng("/tmp/atlas_actual_render.png");
                            GD.Print("[VerticalSliceRoot] Screenshot saved to /tmp/atlas_actual_render.png");
                        }
                        GetViewport()?.SetInputAsHandled();
                        break;
                }
            }
        }

        private void OnServerConnected()
        {
            DropUnsentAttack();
            _entityManager.Reset();
            if (Connection != null)
            {
                _entityManager.SetOwnPlayer(Connection.LocalWireId.ToString());
                // Send an initial neutral ClientInput packet so server-rs spawns our PlayerAvatar immediately
                Connection.SendInput(0f, 0f);
            }
            UpdateStatusText($"[color=#{Design.Palette.Success.ToHtml(false)}]\u25cf Server Connected (2567)[/color]");
            ChatWidget?.AppendSystemMessage("Connected to server-rs WebSocket gateway.");
        }

        internal void DropUnsentAttack()
        {
            _attackUnsent = false;
            _attackReleaseSec = 0f;
        }

        private void OnServerDisconnected(int code, string reason)
        {
            _entityManager.Reset();
            _selectedServerTargetId = "";
            _selectedServerTargetWireId = 0;
            _autoApproachAttackPending = false;
            DropUnsentAttack();
            if (_worldMobsContainer != null)
            {
                _worldMobsContainer.Visible = !_peacefulNoMonsters;
            }
            UpdateStatusText($"[color=#{Design.Palette.Warn.ToHtml(false)}]\u25cb Offline Simulation ({reason})[/color]");
        }

        private bool HasLiveHostileMobNearPlayer(float maxRadiusMeters = 4.8f)
        {
            if (_peacefulNoMonsters || PlayerAvatar == null || _entityManager == null)
                return false;

            Vector3 pPos = PlayerAvatar.Position;
            float maxDistSq = maxRadiusMeters * maxRadiusMeters;
            foreach (var kv in _entityManager.Views)
            {
                if (kv.Value.Kind == EntityKind.Mob && kv.Value.Alive && GodotObject.IsInstanceValid(kv.Value.Root))
                {
                    float dx = kv.Value.Root.Position.X - pPos.X;
                    float dz = kv.Value.Root.Position.Z - pPos.Z;
                    if (dx * dx + dz * dz <= maxDistSq)
                        return true;
                }
            }
            return false;
        }

        private void OnRawSnapshotReceived(WorldSnapshot snapshot)
        {
            // Always ingest snapshots so OwnPlayerServerPosition stays tracked even in Peaceful Mode
            _entityManager.IngestServerRsSnapshot(snapshot, ServerCoordScale, ServerArenaCenter);

            if (_peacefulNoMonsters)
            {
                if (_worldMobsContainer != null) _worldMobsContainer.Visible = false;
                if (_entityManager != null)
                {
                    _entityManager.Visible = false;
                    _entityManager.SetProcess(false);
                }
                if (_entityManager != null && !_entityManager.OwnPlayerAlive && _respawnRequestCooldownSec <= 0f)
                {
                    _respawnRequestCooldownSec = 2.0f;
                    Connection?.SendInput(0f, 0f, respawn: true);
                }
                return;
            }

            // Hide offline static showcase monsters once live server-rs entities are streaming
            if (_worldMobsContainer != null && _entityManager.Count > 0)
            {
                _worldMobsContainer.Visible = false;
            }

            bool hasMobNearPlayer = HasLiveHostileMobNearPlayer(4.8f);

            // Sync authoritative own-player HP & Respawn state into PlayerFrame
            // (Only apply server HP reductions when a live hostile mob is actually near PlayerAvatar!)
            if (_entityManager.HasOwnPlayerState && PlayerStatusFrame != null)
            {
                int scaledMaxHp = Mathf.Max(1, (int)Mathf.Round(_entityManager.OwnPlayerMaxHealth * PlayerScaleMultiplier));
                int scaledHp = hasMobNearPlayer
                    ? Mathf.Max(0, (int)Mathf.Round(_entityManager.OwnPlayerHealth * PlayerScaleMultiplier))
                    : scaledMaxHp;
                PlayerStatusFrame.SetHp(scaledHp, scaledMaxHp);

                if (!_entityManager.OwnPlayerAlive && _respawnRequestCooldownSec <= 0f)
                {
                    _respawnRequestCooldownSec = 2.0f;
                    Connection?.SendInput(0f, 0f, respawn: true);
                    if (hasMobNearPlayer)
                    {
                        ChatWidget?.AppendSystemMessage("Defeated in battle! Respawning at Freja Sanctuary...");
                    }
                }
            }

            // Auto-select nearest live server-rs mob if none is currently locked (deferred until melee impact finishes)
            if (_meleeImpactHoldSec <= 0f && string.IsNullOrEmpty(_selectedServerTargetId) && _entityManager.Count > 0)
            {
                LockNearestServerMob();
            }

            // 2. If currently targeting a live server-rs mob, keep TargetFrame synced to its authoritative HP
            if (!string.IsNullOrEmpty(_selectedServerTargetId))
            {
                if (_entityManager.TryGetEntityView(_selectedServerTargetId, out EntityView? targetView) &&
                    targetView != null && targetView.Alive)
                {
                    if (TargetBossFrame != null)
                    {
                        TargetBossFrame.CurrentHp = (long)Mathf.Round(targetView.CurrentHealth);
                        TargetBossFrame.MaxHp = (long)Mathf.Max(1f, Mathf.Round(targetView.MaxHealth));
                        TargetBossFrame.UpdateDisplay();
                    }
                }
                else
                {
                    // Target died or despawned on the server -> defer next-target lock until melee impact finishes
                    _selectedServerTargetId = "";
                    _selectedServerTargetWireId = 0;
                    _autoApproachAttackPending = false;
                    if (_autoCombatEnabled && _meleeImpactHoldSec <= 0f)
                    {
                        LockNearestServerMob();
                    }
                }
            }

            // 3. Process server-rs authoritative GameEvents (Hit / Kill) -> 3D-to-2D FloatingCombatText
            uint myWireId = Connection?.LocalWireId ?? 0;
            if (myWireId == 0 || PlayerAvatar == null || MainCamera == null)
                return;

            int evCount = snapshot.EventsLength;
            for (int i = 0; i < evCount; i++)
            {
                GameEvent? evOpt = snapshot.Events(i);
                if (!evOpt.HasValue)
                    continue;

                GameEvent ev = evOpt.Value;
                if (ev.Kind == GameEventKind.Hit && ev.Amount > 0f)
                {
                    long dmgAmount = Math.Max(1L, (long)Mathf.Round(ev.Amount * 28f)); // Scaled to RPG display numbers
                    bool isCrit = ev.Amount >= 25f;

                    if (ev.SourceId == myWireId)
                    {
                        // Outgoing hit dealt BY our player to a mob
                        if (!_entityManager.TryGetEntityView(ev.TargetId.ToString(), out EntityView? hitView) ||
                            hitView == null || !GodotObject.IsInstanceValid(hitView.Root))
                            continue;

                        hitView.NotifyHit(); // F-174: hit clip on combat-mapped entries (no-op otherwise)

                        float distSq = hitView.Root.Position.DistanceSquaredTo(PlayerAvatar.Position);
                        if (distSq > 14.0f * 14.0f)
                            continue;

                        Vector3 headWorldPos = hitView.Root.GlobalPosition + new Vector3(0f, 2.2f, 0f);
                        if (MainCamera.IsPositionBehind(headWorldPos))
                            continue;

                        Vector2 screenPos = MainCamera.UnprojectPosition(headWorldPos);
                        var tween = CreateTween();
                        tween.TweenProperty(hitView.Root, "scale", Vector3.One * 1.14f, 0.06);
                        tween.TweenProperty(hitView.Root, "scale", Vector3.One, 0.11);

                        AudioRegistry.Instance?.Play("sfx:hit", hitView.Root.GlobalPosition);
                        CombatText?.SpawnDamage(screenPos, dmgAmount, isCrit);
                    }
                    else if (ev.TargetId == myWireId)
                    {
                        // Incoming hit dealt TO our player by a mob:
                        // Strictly verify that the attacking mob exists in the scene and is within 4.8m of PlayerAvatar!
                        if (!hasMobNearPlayer)
                            continue;

                        if (_entityManager.TryGetEntityView(ev.SourceId.ToString(), out EntityView? attackerView) &&
                            attackerView != null && GodotObject.IsInstanceValid(attackerView.Root))
                        {
                            float dx = attackerView.Root.Position.X - PlayerAvatar.Position.X;
                            float dz = attackerView.Root.Position.Z - PlayerAvatar.Position.Z;
                            if (dx * dx + dz * dz > 5.2f * 5.2f)
                                continue;
                        }
                        else
                        {
                            continue;
                        }

                        if (PlayerAlive)
                            _combatStanceSec = CombatStanceHoldSec;
                        _playerAnimController?.HitReaction();
                        Vector3 headWorldPos = PlayerAvatar.GlobalPosition + new Vector3(0f, 2.1f, 0f);
                        if (MainCamera.IsPositionBehind(headWorldPos))
                            continue;

                        Vector2 screenPos = MainCamera.UnprojectPosition(headWorldPos);
                        AudioRegistry.Instance?.Play("sfx:hit", PlayerAvatar.GlobalPosition);
                        CombatText?.SpawnDamage(screenPos, dmgAmount, isCrit);
                    }
                }
                else if (ev.Kind == GameEventKind.Kill && ev.SourceId == myWireId)
                {
                    ChatWidget?.AppendSystemMessage("Defeated monster! (+95 Base EXP / +70 Job EXP)");
                    RecordQuestMonsterKill();
                }
            }
        }

        private void OnSnapshotReceived(int tick, ulong serverTimeMs, int entityCount)
        {
            UpdateStatusText(
                $"[color=#{Design.Palette.Success.ToHtml(false)}]\u25cf Ch.1 Freja | Tick {tick} | Entities: {entityCount}[/color]");
        }

        private void UpdateStatusText(string bbcode)
        {
            if (StatusLabel != null)
            {
                StatusLabel.Text = bbcode;
            }
        }

        public override void _Process(double delta)
        {
            float dt = (float)delta;
            _pulseTime += dt;

            // Advance 24-hour Day/Night cycle & update TopBar World Clock badge only when minute/phase changes
            _dayNightCycle.Update(dt, _mapDoc);
            string clockStr = _dayNightCycle.FormattedClockString;
            WorldDayPhase clockPhase = _dayNightCycle.CurrentPhase;
            if (clockStr != _lastWorldClockString || clockPhase != _lastWorldClockPhase)
            {
                _lastWorldClockString = clockStr;
                _lastWorldClockPhase = clockPhase;
                NavigationTopBar?.SetWorldClock(
                    _dayNightCycle.PhaseIconGlyph,
                    clockStr,
                    _dayNightCycle.PhaseDisplayName,
                    clockPhase);
            }

            // When Mac 3D Map Builder Studio is active, drive the free-fly / orbit studio camera
            if (_mapBuilderDock != null && _mapBuilderDock.IsBuilderActive)
            {
                _mapBuilderDock.UpdateBuilderCamera(dt);
                return;
            }

            if (_respawnRequestCooldownSec > 0f)
                _respawnRequestCooldownSec -= dt;
            if (_autoAttackTimerSec > 0f)
                _autoAttackTimerSec -= dt;

            // Passive SP regeneration (+80 SP/sec)
            if (_currentSp < MaxSp)
            {
                _spRegenAccum += dt * 80f;
                if (_spRegenAccum >= 1f)
                {
                    int add = (int)_spRegenAccum;
                    _spRegenAccum -= add;
                    _currentSp = Math.Min(MaxSp, _currentSp + add);
                    PlayerStatusFrame?.SetSp(_currentSp, MaxSp);
                }
            }

            // Animate target selection ring scale pulse & track live interpolated target position
            UpdateTargetRingPosition();
            if (_targetRingMesh != null)
            {
                float s = 1.0f + 0.08f * Mathf.Sin(_pulseTime * 5.0f);
                _targetRingMesh.Scale = new Vector3(s, 1f, s);
            }

            // Update live Minimap Radar dots every frame
            if (NavigationTopBar != null && PlayerAvatar != null)
            {
                NavigationTopBar.UpdateRadar(
                    PlayerAvatar.Position,
                    PlayerAvatar.Rotation.Y,
                    _peacefulNoMonsters ? null : _entityManager?.Views,
                    _selectedServerTargetId);
            }

            if (_pocDiagnosticsHud != null && PlayerAvatar != null)
            {
                _diagnosticsHudTimer += dt;
                if (_diagnosticsHudTimer >= 0.10f)
                {
                    _diagnosticsHudTimer = 0f;
                    _pocDiagnosticsHud.UpdateDiagnostics(
                        _activeMapId,
                        PlayerAvatar.Position,
                        ServerArenaCenter,
                        Connection != null && Connection.IsConnectedToHost,
                        delta,
                        _maroPoc?.ActiveBeat ?? "POC-00");
                }
            }

            if (_attackAnimHoldSec > 0f)
            {
                _attackAnimHoldSec -= dt;
            }
            if (_meleeImpactHoldSec > 0f)
            {
                _meleeImpactHoldSec -= dt;
            }

            StepAttackClock(delta);
            if (_attackReleaseSec > 0f)
            {
                // The server treats an attack as held until the next input and would swing again on its own.
                _attackReleaseSec -= dt;
                if (_attackReleaseSec <= 0f && Connection?.AttackReleasePending == true)
                {
                    var (targetId, targetX, targetY) = ResolveServerAimTarget();
                    Connection.SendStop(targetId, targetX, targetY);
                }
            }

            if (StepPlayerLife(dt))
            {
                UpdateFollowCamera(dt);
                return;
            }

            // Suppress movement while typing in Chat or when a modal/shell captures input
            var focusOwner = GetViewport()?.GuiGetFocusOwner();
            if (focusOwner is LineEdit or TextEdit || MetaGateway.CapturesInput)
            {
                _avatarMoving = false;
                if (_wasMovingLastFrame)
                {
                    _wasMovingLastFrame = false;
                    _entityManager?.SetLocalMoveHeld(false);
                    Connection?.SendStop(_selectedServerTargetWireId);
                }
                if (_attackAnimHoldSec <= 0f)
                {
                    _playerAnimController?.Update(isAlive: PlayerAlive, velocity: Vector3.Zero, isAttacking: false);
                }
                return;
            }

            // Keyboard & touch input (Camera-Relative Omnidirectional WASD: W/A/S/D moves relative to _cameraYaw and smoothly faces movement direction)
            bool lockPose = OS.GetEnvironment("ATLAS_TEST_TOWER_2F_POSE") == "1" || OS.GetEnvironment("ATLAS_TEST_OCCLUSION_POSE") == "1";
            bool wKey = Godot.Input.IsKeyPressed(Key.W) || Godot.Input.IsKeyPressed(Key.Up);
            bool sKey = Godot.Input.IsKeyPressed(Key.S) || Godot.Input.IsKeyPressed(Key.Down);
            bool aKey = Godot.Input.IsKeyPressed(Key.A) || Godot.Input.IsKeyPressed(Key.Left);
            bool dKey = Godot.Input.IsKeyPressed(Key.D) || Godot.Input.IsKeyPressed(Key.Right);

            float rightInput = (dKey ? 1f : 0f) - (aKey ? 1f : 0f);
            float forwardInput = (wKey ? 1f : 0f) - (sKey ? 1f : 0f);
            if (Mathf.Abs(rightInput) < 0.001f && Mathf.Abs(forwardInput) < 0.001f && _touchMoveIntent != Vector2.Zero)
            {
                rightInput = _touchMoveIntent.X;
                forwardInput = -_touchMoveIntent.Y;
            }

            Vector3 direction = Vector3.Zero;
            bool hasManualSteerOrMove = !lockPose && (Mathf.Abs(rightInput) > 0.001f || Mathf.Abs(forwardInput) > 0.001f);
            if (hasManualSteerOrMove && PlayerAvatar != null)
            {
                var loco = World.CharacterLocomotion.Step(PlayerAvatar.Rotation.Y, _cameraYaw, rightInput, forwardInput, dt);
                if (_meleeImpactHoldSec <= 0f)
                {
                    PlayerAvatar.Rotation = new Vector3(0f, loco.NextYaw, 0f);
                }
                direction = loco.WorldDirection;
            }

            // Manual movement overrides auto-approach for the current frame
            if (hasManualSteerOrMove)
            {
                _autoApproachAttackPending = false;
            }
            else if (_autoCombatEnabled && !_peacefulNoMonsters && PlayerAvatar != null)
            {
                // ROX Auto-Combat AFK Loop:
                // 1. Ensure a live server mob is targeted (or fallback to showcase mob)
                if (_meleeImpactHoldSec <= 0f && string.IsNullOrEmpty(_selectedServerTargetId))
                {
                    LockNearestServerMob();
                }

                Node3D? targetRoot = GetActiveTargetRoot();
                if (targetRoot != null)
                {
                    Vector3 toTarget = targetRoot.Position - PlayerAvatar.Position;
                    toTarget.Y = 0f;
                    float dist = toTarget.Length();
                    if (dist > _meleeRangeWorld * 0.88f)
                    {
                        direction = toTarget / dist;
                    }
                    else if (_autoAttackTimerSec <= 0f)
                    {
                        var skills = _growth.GetCurrentJobSkills();
                        // Auto-replenish SP if low during AFK farming
                        if (_currentSp < 320 && (MobileControls?.PotionSpBtn == null || MobileControls.PotionSpBtn.IsReady))
                        {
                            MobileControls?.PotionSpBtn?.TriggerCooldown(1.5f);
                            TriggerPotion("sp");
                        }

                        // Cycle off-cooldown skills first, then basic melee swing
                        if (MobileControls?.Skill1Btn != null && MobileControls.Skill1Btn.IsReady && _currentSp >= skills[0].SpCost)
                        {
                            MobileControls.Skill1Btn.TriggerCooldown(skills[0].CooldownSec);
                            TriggerSkill(1);
                            _autoAttackTimerSec = 0.85f;
                        }
                        else if (MobileControls?.Skill2Btn != null && MobileControls.Skill2Btn.IsReady && _currentSp >= skills[1].SpCost)
                        {
                            MobileControls.Skill2Btn.TriggerCooldown(skills[1].CooldownSec);
                            TriggerSkill(2);
                            _autoAttackTimerSec = 0.85f;
                        }
                        else if (MobileControls?.Skill3Btn != null && MobileControls.Skill3Btn.IsReady && _currentSp >= skills[2].SpCost)
                        {
                            MobileControls.Skill3Btn.TriggerCooldown(skills[2].CooldownSec);
                            TriggerSkill(3);
                            _autoAttackTimerSec = 0.85f;
                        }
                        else
                        {
                            MobileControls?.AttackBtn?.TriggerCooldown(0.45f);
                            _avatarMoving = false;
                            ExecuteMeleeSwing();
                            _autoAttackTimerSec = 0.80f;
                        }
                    }
                }
            }
            else if (_autoApproachAttackPending && !_peacefulNoMonsters && PlayerAvatar != null)
            {
                Node3D? targetRoot = GetActiveTargetRoot();
                if (targetRoot != null)
                {
                    Vector3 toTarget = targetRoot.Position - PlayerAvatar.Position;
                    toTarget.Y = 0f;
                    float dist = toTarget.Length();
                    if (dist > _meleeRangeWorld * 0.88f)
                    {
                        direction = toTarget / dist;
                    }
                    else
                    {
                        _autoApproachAttackPending = false;
                        _avatarMoving = false;
                        ExecuteMeleeSwing();
                    }
                }
                else
                {
                    _autoApproachAttackPending = false;
                }
            }

            if (_dashDuration > 0f)
            {
                _dashDuration -= dt;
                _playerSpeed = 7.4f;
            }
            else
            {
                _playerSpeed = _basePlayerSpeed;
            }

            bool isMoving = PlayerAvatar != null && direction.LengthSquared() > 0.001f;
            bool justStopped = _avatarMoving && !isMoving;
            _avatarMoving = isMoving;
            _entityManager?.SetLocalMoveHeld(isMoving);

            if (isMoving && PlayerAvatar != null)
            {
                Vector3 normDir = direction.Normalized();
                Vector3 velocity = normDir * (_playerSpeed * _animVelocityScale);
                float curX = PlayerAvatar.Position.X;
                float curY = PlayerAvatar.Position.Y;
                float curZ = PlayerAvatar.Position.Z;
                float desiredX = curX + normDir.X * _playerSpeed * dt;
                float desiredZ = curZ + normDir.Z * _playerSpeed * dt;

                // Obstacles, cliff/slope gate and walkable-surface grounding (bridge decks, zone stairs) in one step.
                // Local PlayerAvatar position is 100% client-responsive (never warped or pushed by 2D server-rs mobs)
                Vector2 resolvedXZ = TerrainElevation.ResolveWalkableMove(
                    curX, curZ, desiredX, desiredZ, _mapDoc, GetWorld3D(), curY, out float targetGroundY);
                PlayerAvatar.Position = new Vector3(resolvedXZ.X, curY, resolvedXZ.Y);
                PlayerAvatar.Position = new Vector3(
                    PlayerAvatar.Position.X,
                    targetGroundY,
                    PlayerAvatar.Position.Z);

                if (targetGroundY >= 2.8f && _growth.UnlockWatchtowerScenicVista(out string? vistaMsg) && !string.IsNullOrEmpty(vistaMsg))
                {
                    Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
                    CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -100), "SCENIC VISTA DISCOVERED!");
                    ChatWidget?.AppendSystemMessage(vistaMsg);
                }

                // Stream 3D chunks in/out on demand as the player walks across the map
                _chunkStreamer?.UpdateStreaming(PlayerAvatar.Position);

                if (!hasManualSteerOrMove && _meleeImpactHoldSec <= 0f)
                {
                    // Auto-combat / auto-approach smoothly faces target movement vector
                    float targetAngle = Mathf.Atan2(normDir.X, normDir.Z);
                    float currentAngle = PlayerAvatar.Rotation.Y;
                    float smoothAngle = Mathf.LerpAngle(currentAngle, targetAngle, dt * 14.0f);
                    PlayerAvatar.Rotation = new Vector3(0f, smoothAngle, 0f);
                }

                // Update minimap coordinates in TopBar only when integer coordinates change
                int mapX = (int)Mathf.Round(ServerArenaCenter.X + (PlayerAvatar.Position.X / ServerCoordScale));
                int mapY = (int)Mathf.Round(ServerArenaCenter.Y + (PlayerAvatar.Position.Z / ServerCoordScale));
                if (mapX != _lastHudMapX || mapY != _lastHudMapY)
                {
                    _lastHudMapX = mapX;
                    _lastHudMapY = mapY;
                    NavigationTopBar?.SetLocation("Freja", mapX, mapY);
                }

                // Always allow movement to interrupt any completed or ongoing attack hold so the character never feels frozen!
                _attackAnimHoldSec = 0f;
                _playerAnimController?.Update(isAlive: PlayerAlive, velocity: velocity, isAttacking: false);

                SendMoveIntent(new Vector2(normDir.X, normDir.Z));
            }
            else
            {
                if (_entityManager != null && _entityManager.HasOwnPlayerState && PlayerAvatar != null)
                {
                    // Steer server-side avatar toward client PlayerAvatar.Position if they drifted apart
                    Vector2 srvDelta = new Vector2(
                        PlayerAvatar.Position.X - _entityManager.OwnPlayerServerPosition.X,
                        PlayerAvatar.Position.Z - _entityManager.OwnPlayerServerPosition.Z);
                    float srvDist = srvDelta.Length();
                    if (srvDist > 0.75f)
                    {
                        Vector2 catchup = srvDelta / srvDist;
                        var (targetId, targetX, targetY) = ResolveServerAimTarget();
                        Connection?.SendInput(
                            catchup.X,
                            catchup.Y,
                            skillSlot: srvDist > 4.5f ? (byte)5 : (byte)0,
                            targetId: targetId,
                            targetX: targetX,
                            targetY: targetY,
                            stream: true);
                        _wasMovingLastFrame = true;
                    }
                    else
                    {
                        SendMoveIntent(Vector2.Zero);
                    }
                }
                else
                {
                    SendMoveIntent(Vector2.Zero);
                }


                if (PlayerAvatar != null)
                {
                    float groundY = TerrainElevation.SampleHeight(
                        PlayerAvatar.Position.X,
                        PlayerAvatar.Position.Z,
                        _mapDoc,
                        PlayerAvatar.Position.Y);
                    PlayerAvatar.Position = new Vector3(
                        PlayerAvatar.Position.X,
                        groundY,
                        PlayerAvatar.Position.Z);
                }

                // A swing pressed on the frame the stick is released must not hold the run legs for its whole length.
                if (_attackAnimHoldSec <= 0f || (justStopped && _playerAnimController?.IsCombatMapped == true))
                {
                    _playerAnimController?.Update(isAlive: PlayerAlive, velocity: Vector3.Zero, isAttacking: false);
                }
            }

            if (PlayerAvatar != null)
            {
                _playerAnimController?.StepSecondarySprings(dt);
                if (_maroPoc != null)
                {
                    _maroPoc?.StepPlayer(PlayerAvatar.Position, isMoving, dt, _playerAnimController);
                }
                else if (_playerAnimController != null)
                {
                    if (isMoving && _playerAnimController.PollFootstepStrike(out bool rightFoot, out bool running))
                    {
                        var surf = World.FootstepSurfaceResolver.Resolve(PlayerAvatar.Position, _mapDoc);
                        Audio.AudioRegistry.Instance?.PlayFootstep(PlayerAvatar.Position, rightFoot, running, surf);
                    }
                    else if (!isMoving)
                    {
                        _playerAnimController.ResetFootstepPhase();
                    }
                }
            }

            UpdateFollowCamera(dt);
        }

        /// <summary>Death wins over modal, hold, auto and manual input. True while dead and on the first live frame.</summary>
        /// Streams movement to server-rs; a zero direction halts the server copy.
        internal void SendMoveIntent(Vector2 direction)
        {
            bool moving = direction != Vector2.Zero;
            if (!moving && !_wasMovingLastFrame)
                return;
            var (targetId, targetX, targetY) = ResolveServerAimTarget();
            if (moving)
                Connection?.SendInput(direction.X, direction.Y, targetId: targetId, targetX: targetX, targetY: targetY, stream: true);
            else
                Connection?.SendStop(targetId, targetX, targetY);
            _wasMovingLastFrame = moving;
        }

        internal void StepAttackClock(double dt)
        {
            _sinceAttackSent.Advance(dt);
            if (_playerAnimController != null)
            {
                _playerAnimController.SinceSwing.Advance(dt);
                _playerAnimController.HoldMovingSwing = !_playerAnimController.SinceSwing.Ready;
            }
            SendDueAttack();
        }

        internal void UseTestRig(ServerRsConnection connection, AnimationController animation)
        {
            Connection = connection;
            _playerAnimController = animation;
            _selectedServerTargetId = "probe"; // a live target: skips the offline damage sim, which needs _Ready
        }

        /// Enough of the scene for <see cref="_Process"/> to walk the avatar without _Ready.
        internal void UseTestWorld()
        {
            PlayerAvatar = new Node3D();
            AddChild(PlayerAvatar);
            _mapDoc = UnifiedMapDocument.LoadOrDefault("maro-bell");
        }

        internal void SetMoveIntentForTest(Vector2 intent) => _touchMoveIntent = intent;

        internal void SetAvatarMovingForTest(bool moving) => _avatarMoving = moving;

        private bool StepPlayerLife(float dt)
        {
            bool alive = PlayerAlive;
            bool revived = alive && !_playerWasAlive;
            if (alive != _playerWasAlive)
            {
                _playerWasAlive = alive;
                _combatStanceSec = 0f;
                _attackAnimHoldSec = 0f;
                _attackUnsent = false;
                _dashDuration = 0f;
                _autoAttackTimerSec = 0f;
                _autoApproachAttackPending = false;
                _touchMoveIntent = Vector2.Zero;
            }
            _combatStanceSec = Mathf.Max(0f, _combatStanceSec - dt);
            if (_playerAnimController != null)
                _playerAnimController.InCombat = alive && _combatStanceSec > 0f;
            if (alive && !revived)
                return false;
            // Dead, or the first live frame: no input is read, one stop is sent, the pose is Death or a still Idle.
            _avatarMoving = false;
            if (_wasMovingLastFrame)
            {
                _wasMovingLastFrame = false;
                Connection?.SendStop();
            }
            _entityManager?.SetLocalMoveHeld(false);
            _playerAnimController?.Update(isAlive: alive, velocity: Vector3.Zero);
            _playerAnimController?.StepSecondarySprings(dt);
            return true;
        }

        private void UpdateFollowCamera(float dt)
        {
            // Smooth spherical follow camera & Smart Auto-Transparent Camera Occlusion Fader + Roof Cutaway
            if (MainCamera != null && PlayerAvatar != null)
            {
                Vector3 focusTarget = PlayerAvatar.Position + new Vector3(0f, 1.25f, 0f);
                float horizDist = _cameraDistance * Mathf.Cos(_cameraPitch);
                float vertDist = _cameraDistance * Mathf.Sin(_cameraPitch);

                Vector3 offset = new Vector3(
                    Mathf.Sin(_cameraYaw) * horizDist,
                    vertDist,
                    Mathf.Cos(_cameraYaw) * horizDist
                );

                Vector3 desiredCamPos = focusTarget + offset;
                // Prevent camera from dipping underground when orbiting near a steep hill slope
                float camGroundY = TerrainElevation.SampleBaseTerrainHeight(desiredCamPos.X, desiredCamPos.Z, _mapDoc);
                desiredCamPos.Y = Mathf.Max(desiredCamPos.Y, camGroundY + 0.85f);

                float smoothY = Mathf.Lerp(MainCamera.Position.Y, desiredCamPos.Y, 1f - Mathf.Exp(-16f * dt));
                MainCamera.Position = new Vector3(desiredCamPos.X, smoothY, desiredCamPos.Z);
                MainCamera.LookAt(new Vector3(focusTarget.X, smoothY - vertDist, focusTarget.Z), Vector3.Up);

                // Automatically fade any 3D tree, pillar, boulder, wall, or overhead Watchtower/Cave roof!
                Node3D? activeTarget = GetActiveTargetRoot();
                _cameraOccluder.Update(
                    dt,
                    MainCamera.GlobalPosition,
                    focusTarget,
                    activeTarget?.GlobalPosition);
            }
        }

        private (uint targetId, float targetX, float targetY) ResolveServerAimTarget()
        {
            Node3D? targetRoot = GetActiveTargetRoot();
            if (targetRoot != null)
            {
                float sx = ServerArenaCenter.X + (targetRoot.Position.X / ServerCoordScale);
                float sy = ServerArenaCenter.Y + (targetRoot.Position.Z / ServerCoordScale);
                return (_selectedServerTargetWireId, sx, sy);
            }
            return (0u, 0f, 0f);
        }

        internal void TriggerAttack()
        {
            if (!PlayerCanAct)
                return;
            // Ensure we have a target locked if live server mobs exist
            if (string.IsNullOrEmpty(_selectedServerTargetId) && _entityManager != null && _entityManager.Count > 0)
            {
                LockNearestServerMob();
            }

            Node3D? targetRoot = GetActiveTargetRoot();
            if (PlayerAvatar != null && targetRoot != null && !string.IsNullOrEmpty(_selectedServerTargetId))
            {
                Vector3 toTarget = targetRoot.Position - PlayerAvatar.Position;
                toTarget.Y = 0f;
                float dist = toTarget.Length();

                // If target is outside server-rs melee attack range (40 server units = 4.0 world units),
                // automatically sprint into melee range and swing on arrival (ROX mobile auto-approach)!
                if (dist > _meleeRangeWorld)
                {
                    _autoApproachAttackPending = true;
                    return;
                }
            }

            ExecuteMeleeSwing();
        }

        private void ExecuteMeleeSwing()
        {
            // Two clocks: the swing's own start (offline too) and the last attack the server accepted.
            AnimationController? anim = _playerAnimController;
            bool swingCooling = anim != null && (!anim.SinceSwing.Ready || anim.HasPendingAttack);
            if (!PlayerCanAct || (_avatarMoving && (swingCooling || !_sinceAttackSent.Ready)))
                return;
            AcceptedSwings++;
            GD.Print("[VerticalSliceRoot] Attack triggered!");
            _combatStanceSec = CombatStanceHoldSec;
            _attackAnimHoldSec = 0.55f;
            _meleeImpactHoldSec = MeleeImpactHoldSec;

            // Face currently selected target monster when attacking
            Node3D? targetRoot = GetActiveTargetRoot();
            if (PlayerAvatar != null && targetRoot != null)
            {
                Vector3 toTarget = targetRoot.Position - PlayerAvatar.Position;
                toTarget.Y = 0f;
                if (toTarget.LengthSquared() > 0.01f)
                {
                    PlayerAvatar.Rotation = new Vector3(0f, Mathf.Atan2(toTarget.X, toTarget.Z), 0f);
                }
            }

            if (_playerAnimController != null)
            {
                if (_playerAnimController.IsCombatMapped)
                {
                    _playerAnimController.Attack();
                    Vector3 moveVel = _avatarMoving ? new Vector3(0f, 0f, _playerSpeed) : Vector3.Zero;
                    _playerAnimController.Update(isAlive: PlayerAlive, velocity: moveVel, isAttacking: true);
                }
                else
                {
                    _playerAnimController.SinceSwing.Restart();
                    _playerAnimController.Update(isAlive: PlayerAlive, velocity: Vector3.Zero, isAttacking: true);
                }
            }
            AudioRegistry.Instance?.Play("sfx:attack", PlayerAvatar?.GlobalPosition ?? Vector3.Zero);

            // Only a connected press owes the server a packet, so an offline one can never arrive later.
            _attackUnsent = Connection?.IsConnectedToHost == true;
            SendDueAttack();

            // When connected to live server-rs, authoritative GameEventKind.Hit drives damage & HP bars;
            // only run local damage simulation when offline.
            if (string.IsNullOrEmpty(_selectedServerTargetId))
            {
                var mob = _worldMobs.Count > 0 ? _worldMobs[_selectedMobIndex % _worldMobs.Count] : null;
                int sizePct = _growth.GetWeaponSizePenaltyPct(_growth.EquippedWeaponKind, mob?.SizeClass ?? "Medium");
                long baseHit = 240 + (_growth.BaseLevel * 14) + (_growth.TotalBonusPAtk * 10);
                long dmg = Math.Max(1L, (baseHit * sizePct) / 100);
                bool isCrit = (GD.Randi() % 100) < (15 + _growth.TotalBonusCritPct);
                if (isCrit) dmg = (long)(dmg * 1.65f);
                ApplyOfflineDamageToShowcaseTarget(dmg, isCrit);
            }
        }

        /// <summary>
        /// Sends the attack once its swing plays and the server's cooldown is over. Sent earlier, a press queued behind
        /// the current swing is dropped by the server and its swing hits nothing.
        /// </summary>
        private void SendDueAttack()
        {
            if (!_attackUnsent || !_sinceAttackSent.Ready || _playerAnimController?.HasPendingAttack == true)
                return;
            if (Connection == null || !Connection.IsConnectedToHost)
            {
                _attackUnsent = false;
                return;
            }
            var (targetId, targetX, targetY) = ResolveServerAimTarget();
            if (!Connection.SendInput(0f, 0f, attack: true, targetId: targetId, targetX: targetX, targetY: targetY))
                return;
            _attackUnsent = false;
            _sinceAttackSent.Restart();
            _attackReleaseSec = 0.55f;
        }

        private void TriggerDash()
        {
            if (!PlayerCanAct)
                return;
            GD.Print("[VerticalSliceRoot] Dash triggered!");
            _autoApproachAttackPending = false;
            _dashDuration = 0.30f;
            _attackAnimHoldSec = 0.35f;
            if (_animPlayer != null && _animPlayer.HasAnimation("Dodge_Forward"))
            {
                _animPlayer.Play("Dodge_Forward");
                _animPlayer.Queue("Idle");
            }
            AudioRegistry.Instance?.Play("sfx:attack", PlayerAvatar?.GlobalPosition ?? Vector3.Zero);

            Vector3 forward = PlayerAvatar != null
                ? new Vector3(Mathf.Sin(PlayerAvatar.Rotation.Y), 0f, Mathf.Cos(PlayerAvatar.Rotation.Y))
                : new Vector3(0f, 0f, -1f);
            Connection?.SendInput(forward.X, forward.Z, skillSlot: 5, targetId: _selectedServerTargetWireId);

            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -45), "Wind Dash!");
        }

        private void TriggerSkill(int slot)
        {
            if (!PlayerCanAct)
                return;
            var skills = _growth.GetCurrentJobSkills();
            var skill = skills[Math.Clamp(slot - 1, 0, skills.Length - 1)];

            if (_currentSp < skill.SpCost)
            {
                ChatWidget?.AppendSystemMessage("Not enough SP! Use a Mana Potion [F3].");
                return;
            }

            _currentSp = Math.Max(0, _currentSp - skill.SpCost);
            PlayerStatusFrame?.SetSp(_currentSp, MaxSp);

            GD.Print($"[VerticalSliceRoot] Skill {slot} ({skill.Id}) triggered!");

            // Map UI button slot -> server-rs skill_execution.rs slot:
            // UI 1 -> server slot 1 ("skill_1")
            // UI 2 -> server slot 3 ("skill_3")
            // UI 3 -> server slot 2 ("skill_2")
            byte serverSkillSlot = slot switch
            {
                1 => 1,
                2 => 3,
                3 => 2,
                _ => (byte)slot
            };

            _attackAnimHoldSec = 0.65f;
            if (_animPlayer != null && _animPlayer.HasAnimation("Spellcast_Raise"))
            {
                _animPlayer.Play("Spellcast_Raise");
                _animPlayer.Queue("Idle");
            }
            AudioRegistry.Instance?.Play("sfx:attack", PlayerAvatar?.GlobalPosition ?? Vector3.Zero);

            var (targetId, targetX, targetY) = ResolveServerAimTarget();
            Connection?.SendInput(0f, 0f, attack: false, skillSlot: serverSkillSlot, targetId: targetId, targetX: targetX, targetY: targetY);

            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            CombatText?.SpawnSkillShout(centerScreen + new Vector2(0, -65), skill.ShoutName);

            // Offline fallback damage when not targeting a live server-rs entity:
            // Uses the 10-Element Counter Matrix & Weapon-vs-Size modifier from elements.json!
            if (string.IsNullOrEmpty(_selectedServerTargetId))
            {
                var mob = _worldMobs.Count > 0 ? _worldMobs[_selectedMobIndex % _worldMobs.Count] : null;
                if (mob != null && mob.OnlyNormalAttackDamage)
                {
                    CombatText?.SpawnSkillShout(
                        centerScreen + new Vector2(0, -105),
                        "EMPERIUM SKILL IMMUNE! (Normal Attacks Only)");
                    ChatWidget?.AppendSystemMessage(
                        $"[WoE Siege] {mob.Name} is IMMUNE to '{skill.ShoutName}' (`onlyNormalAttackDamage: true`)! Use Basic Melee Attacks [Space].");
                    return;
                }

                string targetElem = mob?.ElementType ?? "Earth";
                string targetSize = mob?.SizeClass ?? "Large";

                var (dmg, elemPct, sizePct, atkElem) = _growth.CalculateSkillDamage(
                    slot,
                    targetElem,
                    targetSize,
                    out bool isCrit);

                if (elemPct > 100)
                {
                    CombatText?.SpawnSkillShout(
                        centerScreen + new Vector2(0, -105),
                        $"ELEMENT ADVANTAGE! ({atkElem} {elemPct}% | Size {sizePct}%)");
                }

                ApplyOfflineDamageToShowcaseTarget(dmg, isCrit || elemPct > 100);
            }
        }

        private void ApplyOfflineDamageToShowcaseTarget(long dmg, bool isCrit)
        {
            if (_peacefulNoMonsters)
                return;

            TargetBossFrame?.ApplyDamage(dmg);

            Vector2 spawnPos = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            spawnPos += new Vector2(0, -85);

            if (_worldMobs.Count > 0)
            {
                var mob = _worldMobs[_selectedMobIndex % _worldMobs.Count];
                mob.CurrentHp = Math.Max(0, mob.CurrentHp - dmg);
                if (mob.CurrentHp == 0)
                {
                    mob.CurrentHp = mob.MaxHp; // Respawn HP for continuous testing
                    RecordQuestMonsterKill();
                }

                float frac = mob.MaxHp > 0 ? Mathf.Clamp((float)mob.CurrentHp / mob.MaxHp, 0.01f, 1f) : 1f;
                if (mob.HpFillBar != null)
                {
                    mob.HpFillBar.Scale = new Vector3(frac, 1f, 1f);
                }

                if (MainCamera != null && GodotObject.IsInstanceValid(mob.Root))
                {
                    Vector3 headWorldPos = mob.Root.GlobalPosition + new Vector3(0f, 2.2f, 0f);
                    if (!MainCamera.IsPositionBehind(headWorldPos))
                    {
                        spawnPos = MainCamera.UnprojectPosition(headWorldPos);
                    }

                    var tween = CreateTween();
                    float baseScale = (_selectedMobIndex % _worldMobs.Count) == 0 ? 1.38f : 1.05f;
                    tween.TweenProperty(mob.Root, "scale", Vector3.One * (baseScale * 1.14f), 0.07);
                    tween.TweenProperty(mob.Root, "scale", Vector3.One * baseScale, 0.12);
                }
            }

            AudioRegistry.Instance?.Play("sfx:hit", PlayerAvatar?.GlobalPosition ?? Vector3.Zero);
            CombatText?.SpawnDamage(spawnPos, dmg, isCrit);
        }

        private void TriggerPotion(string type)
        {
            Vector2 centerScreen = GetViewport()?.GetVisibleRect().Size * 0.5f ?? new Vector2(640, 360);
            if (type == "hp")
            {
                if (_entityManager != null && !_entityManager.OwnPlayerAlive)
                {
                    Connection?.SendInput(0f, 0f, respawn: true);
                }
                PlayerStatusFrame?.SetHp(14850, 14850);
                ChatWidget?.AppendSystemMessage("Used [Health Potion] (+4,500 HP).");
                CombatText?.SpawnDamage(centerScreen + new Vector2(0, -40), 4500, false);
            }
            else
            {
                _currentSp = MaxSp;
                PlayerStatusFrame?.SetSp(_currentSp, MaxSp);
                ChatWidget?.AppendSystemMessage("Used [Mana Potion] (+1,200 SP).");
                CombatText?.SpawnDamage(centerScreen + new Vector2(0, -40), 1200, false);
            }
        }

        private void TriggerTargetSwitch()
        {
            if (_peacefulNoMonsters)
            {
                ChatWidget?.AppendSystemMessage("Peaceful Mode is ON (Monsters hidden). Press [P] to enable monsters.");
                return;
            }

            var liveServerMobs = new List<EntityView>();
            Vector3 playerPos = PlayerAvatar?.Position ?? Vector3.Zero;

            foreach (var kv in _entityManager.Views)
            {
                if (kv.Value.Kind == EntityKind.Mob && kv.Value.Alive && GodotObject.IsInstanceValid(kv.Value.Root))
                {
                    liveServerMobs.Add(kv.Value);
                }
            }

            liveServerMobs.Sort((a, b) =>
                a.Root.Position.DistanceSquaredTo(playerPos).CompareTo(b.Root.Position.DistanceSquaredTo(playerPos)));

            // If live server-rs mobs are present, cycle exclusively through the nearest 6 live server mobs
            if (liveServerMobs.Count > 0)
            {
                int maxServerTargets = Math.Min(6, liveServerMobs.Count);
                _selectedMobIndex = (_selectedMobIndex + 1) % maxServerTargets;
                SelectServerTarget(liveServerMobs[_selectedMobIndex], announceInChat: true);
                return;
            }

            // Offline fallback: cycle showcase monsters
            if (_worldMobs.Count == 0) return;
            _selectedMobIndex = (_selectedMobIndex + 1) % _worldMobs.Count;
            _selectedServerTargetId = "";
            _selectedServerTargetWireId = 0;
            var mob = _worldMobs[_selectedMobIndex];

            if (TargetBossFrame != null)
            {
                TargetBossFrame.TargetName = mob.Name;
                TargetBossFrame.TitleBadge = mob.TitleBadge;
                TargetBossFrame.ElementType = mob.ElementType;
                TargetBossFrame.CurrentHp = mob.CurrentHp;
                TargetBossFrame.MaxHp = mob.MaxHp;
                TargetBossFrame.BarSegments = mob.BarSegments;
                TargetBossFrame.UpdateDisplay();
            }

            UpdateTargetRingPosition();
            ChatWidget?.AppendSystemMessage($"Target locked: {mob.Name} [{mob.TitleBadge}] ({mob.ElementType})");
        }

        private void OnChatMessageSent(string msg)
        {
            GD.Print($"[VerticalSliceRoot] Chat message sent: {msg}");
            string cmd = msg.Trim();
            if (cmd.Equals("/job", StringComparison.OrdinalIgnoreCase))
            {
                CycleJobClassForTest();
                return;
            }
            if (cmd.Equals("/refine", StringComparison.OrdinalIgnoreCase) ||
                cmd.Equals("/card", StringComparison.OrdinalIgnoreCase) ||
                cmd.Equals("/handbook", StringComparison.OrdinalIgnoreCase))
            {
                TriggerRefineAndCardCycleForTest();
                return;
            }
            if (cmd.Equals("/siege", StringComparison.OrdinalIgnoreCase) ||
                cmd.Equals("/woe", StringComparison.OrdinalIgnoreCase))
            {
                TriggerSiegeStrikeForTest();
                return;
            }
            ChatWidget?.AppendPlayerMessage("You", msg);
        }
    }
}
