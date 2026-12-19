using System;
using System.Collections.Generic;
using Godot;
using Atlas.Protocol;
using AtlasWorld.Client.Audio;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.Core;
using AtlasWorld.Client.Net;
using AtlasWorld.Client.UI;
using AtlasWorld.Client.UI.Widgets;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Interactive Playtest Sandbox Client (F-188).
    /// Shares the real AtlasWorld.Client.World engine code (UnifiedMapDocument, TerrainElevation,
    /// MapChunkStreamer, DayNightCycleController, SmartCameraOccluder, AssetRegistry, EntityView,
    /// AnimationController, CharacterCustomization, WeaponSocket, ServerRsConnection) without any
    /// legacy ROX mobile HUD/timers.
    ///
    /// Designed for fast interactive testing of:
    /// 1. Walk (0.9 m/s) &amp; Run (3.0 m/s) locomotion + TerrainElevation obstacle/slope collision.
    /// 2. Upper-body attack blending while moving + 1-2-3 combo rotation + reactive Target Dummies.
    /// 3. Live Hair Color tinting, 1H Sword look swapping, and Character Rig switching (Maro Folk Girl,
    ///    Watch Sergeant, Knight, and any future Linde Folk / Silme Seers pipelineCharacter entries).
    /// 4. Landmark teleportation, Map switching (maro-bell / freja-south-gate), and real-time
    ///    foot-grounding telemetry (lowest ankle/foot delta in mm).
    /// </summary>
    public sealed partial class PlaytestSandboxRoot : Node3D
    {
        public const float WalkSpeedMetersPerSec = 0.90f;
        public const float RunSpeedMetersPerSec = 3.00f;
        public const float InteractiveWalkSpeedMetersPerSec = 1.90f;
        public const float InteractiveRunSpeedMetersPerSec = 5.80f;
        public const float InteractiveSprintSpeedMetersPerSec = 8.80f;
        public const float MeleeRangeMeters = 2.60f;

        [Export] public ServerRsConnection? Connection;
        [Export] public Camera3D? MainCamera;
        [Export] public MeshInstance3D? FloorMesh;
        [Export] public Node3D? EnvironmentProps;
        [Export] public FloatingCombatText? CombatText;

        private Config _config = null!;
        private UnifiedMapDocument _mapDoc = null!;
        private MapChunkStreamer? _chunkStreamer;
        private Node3D? _mapChunksRoot;
        private Material? _originalFloorMaterial;
        private HuntingZoneV3Lookdev.CloverSceneHandles? _cloverLookdev;
        private HuntingZoneSceneLoader.Handle? _zoneScene;
        private readonly SmartCameraOccluder _cameraOccluder = new();
        private readonly DayNightCycleController _dayNightCycle = new();
        private EntityManager? _entityManager;
        private MaroBellPocController? _maroPoc;

        // Active player avatar state
        private Node3D? _avatarContainer;
        private Node3D? _avatarModel;
        private AnimationController? _animController;
        private AnimationPlayer? _animPlayer;
        private Skeleton3D? _skeleton;
        private WeaponSocket? _weaponSocket;
        private float _restMinFootY = 0.078f;
        private int _leftFootBoneIdx = -1;
        private int _rightFootBoneIdx = -1;
        private float _telemetryRefreshTimer = 0f;
        private float _smoothedFocusY = 0.45f;

        private readonly List<string> _availableAvatarKeys = new();
        private int _avatarIndex = 0;
        private int _hairPresetIndex = 0;
        private int _eyeExpressionIndex = 0;
        private float _blinkTimer = 0f;
        private int _weaponIndex = 0;
        private int _landmarkIndex = 0;
        private int _idlePresetIndex = 0;
        private int _movePresetIndex = 0;
        private int _genderFilterIndex = 0; // 0 = All, 1 = Female, 2 = Male
        private static readonly string[] GenderFilters = { "all", "female", "male" };
        public const string VroidSampleKey = "npc:vroid_sample";
        public const string VroidSampleResPath = "res://studio-cache/vroid_sample.glb";
        public const string SilmeSeeressKey = "npc:silme_seeress";
        public const string SilmeSeeressResPath = "res://studio-cache/silme_seeress.glb";
        public const string MaroGirlV2ResPath = "res://studio-cache/maro_folk_girl_v2.glb";
        private static Node? _cachedMixamoPresetScene;
        private static Node? _cachedMixamoVroidPresetScene;
        private static Node? _cachedMixamoSilmePresetScene;

        public sealed record IdlePreset(string Slug, string ClipName, string Label, string Gender);
        public sealed record MovePreset(string Slug, string WalkClip, string RunClip, string Label, string Gender);

        public static readonly IReadOnlyList<IdlePreset> MixamoIdlePresets = new[]
        {
            new IdlePreset("f_idle_weight_shift", "mx_f_idle_weight_shift", "[F] Weight Shift Idle", "female"),
            new IdlePreset("f_idle_dwarf_var2", "mx_f_idle_dwarf_var2", "[F] Dwarf Idle Var. 2", "female"),
            new IdlePreset("f_idle_dwarf_standing", "mx_f_idle_dwarf_standing", "[F] Dwarf Standing Idle", "female"),
            new IdlePreset("f_idle_dwarf_var1", "mx_f_idle_dwarf_var1", "[F] Dwarf Idle Var. 1", "female"),
            new IdlePreset("f_idle_standing", "mx_f_idle_standing", "[F] Standing Idle", "female"),
            new IdlePreset("f_idle_breathing", "mx_f_idle_breathing", "[F] Breathing Idle", "female"),
            new IdlePreset("f_idle_classic", "mx_f_idle_classic", "[F] Classic Female Idle", "female"),
            new IdlePreset("f_idle_happy", "mx_f_idle_happy", "[F] Happy Idle Var. 1", "female"),
            new IdlePreset("meshy_idle_4", "mx_meshy_idle_4", "[F] Meshy Idle 4", "female"),
            new IdlePreset("m_idle_standing_01", "mx_m_idle_standing_01", "[M] Standing Idle 01", "male"),
            new IdlePreset("m_idle_standing_02", "mx_m_idle_standing_02", "[M] Standing Idle 02", "male"),
            new IdlePreset("m_idle_fitness", "mx_m_idle_fitness", "[M] Fitness Breathing Idle", "male"),
        };

        public static readonly IReadOnlyList<MovePreset> MixamoMovePresets = new[]
        {
            new MovePreset("f_normal_jog", "mx_f_walk_normal", "mx_f_run_jogging", "[F] Normal Walk + Jogging", "female"),
            new MovePreset("f_start_jog", "mx_f_walk_start", "mx_f_run_jogging", "[F] Start Walking + Jogging", "female"),
            new MovePreset("f_normal_forward", "mx_f_walk_normal", "mx_f_run_forward", "[F] Normal Walk + Run Fwd", "female"),
            new MovePreset("f_catwalk_ninja", "mx_f_walk_catwalk", "mx_f_run_ninja", "[F] Catwalk + Ninja Run", "female"),
            new MovePreset("f_tough_standard", "mx_f_walk_tough", "mx_f_run_standard", "[F] Tough Walk + Std Run", "female"),
            new MovePreset("f_standard_forward", "mx_f_walk_standard", "mx_f_run_forward", "[F] Std Walk + Run Fwd", "female"),
            new MovePreset("meshy_woman_fast9", "mx_meshy_walking_woman", "mx_meshy_run_fast_9", "[F] Meshy Walk + Run Fast 9", "female"),
            new MovePreset("m_standard_weighted", "mx_m_walk_standard", "mx_m_run_weighted", "[M] Male Std Walk + Weighted Run", "male"),
            new MovePreset("m_walk03_sword", "mx_m_walk_forward_03", "mx_m_run_sword_shield", "[M] Male Walk 03 + Sword Run", "male"),
        };

        private static readonly string[] WeaponOptions =
        {
            "sword", "kk_sword_a", "kk_sword_b", "claymore", "axe", "unarmed"
        };

        private static readonly (string Label, float X, float Z, float Yaw)[] MaroBellLandmarks =
        {
            ("Bell Terrace (Dummies)", 0.0f, -15.5f, Mathf.Pi),
            ("Arrival Gate (Scale Row)", 0.0f, 68.0f, Mathf.Pi),
            ("Market Bend (Amber Shop)", -6.0f, 32.0f, Mathf.Pi),
            ("Lantern Row (Bram House)", 6.0f, -8.0f, Mathf.Pi),
            ("Mob Arena (40 Mobs)", Batch1SandboxArena.MaroArenaOriginX, Batch1SandboxArena.MaroArenaFrontRowZ + 2.6f, Mathf.Pi),
        };

        // Movement, gait, stance & camera state
        private bool _runGaitEnabled = true;
        private bool _relaxedStanceEnabled = true;
        private float _combatWeaponRevealTimer = 0f;
        private float _currentSpeedMetersPerSec = 0f;
        private Vector3 _lastVelocity = Vector3.Zero;
        private float _attackHoldTimer = 0f;
        private float _sinceSwingSec = AnimationController.ServerAttackCooldownSec;
        private int _comboCounter = 0;
        private float _cameraYaw = 0f;
        private float _cameraPitch = 0.28f;
        private float _cameraDistance = 2.6f;
        private bool _faceZoomActive = false;
        private bool _liveServerConnected = false;

        private static bool IsHeadlessProbe => OS.GetEnvironment("ATLAS_VERIFY_PLAYTEST_SANDBOX") == "1";

        // Target dummies in Bell Terrace Plaza
        public sealed class SandboxDummy
        {
            public string Id = "";
            public string Name = "";
            public long CurrentHp;
            public long MaxHp;
            public Node3D Root = null!;
            public AnimationController? Anim;
            public MeshInstance3D? HpFillBar;
            public Label3D? HpLabel;
            public Vector3 BasePosition;
            public float BaseScale = 1.0f;
        }

        private readonly List<SandboxDummy> _dummies = new();
        private const string CloverMapId = "clover-south-gate";
        private static readonly Vector2 CloverArrivalXZ = new(0f, -58f);
        private Batch1SandboxArena _batch1Arena = new();
        private bool IsLegacyCloverLookdev => _mapDoc.MapId == CloverMapId && !_mapDoc.IsSceneFirst;
        /// <summary>No mob arena, dummies or neon surface pads on Clover or over any authored scene-first zone.</summary>
        private bool SuppressSandboxClutter => _mapDoc.MapId == CloverMapId || _mapDoc.IsSceneFirst;
        private Node3D? _dummiesRoot;
        private int _selectedDummyIndex = 0;
        private MeshInstance3D? _targetRing;
        private float _pulseTime = 0f;

        private readonly List<SurfacePadOverride> _surfacePads = new();
        private Node3D? _surfacePadsRoot;
        private FootstepSurface? _lastSteppedSurface;
        private float _timeSinceLastFootstep = 1.0f;

        // UI references
        private Label? _telemetryLabel;
        private Label? _actionBannerLabel;
        private Button? _stanceButton;
        private Button? _gaitButton;
        private Button? _idlePresetButton;
        private Button? _movePresetButton;
        private Button? _genderFilterButton;
        private Button? _zoomButton;
        private Button? _hairButton;
        private Button? _eyeButton;
        private Button? _weaponButton;
        private Button? _rigButton;
        private Button? _landmarkButton;
        private Button? _timeButton;
        private Button? _mapButton;
        private Button? _netButton;
        private Button? _batch1FamilyButton;
        private Button? _batch1AttackButton;

        // Public accessors for PlaytestSandboxVerify & external inspection
        public IReadOnlyList<SurfacePadOverride> SurfacePads => _surfacePads;
        public FootstepSurface ResolveSurfaceAt(Vector3 worldPos) => FootstepSurfaceResolver.Resolve(worldPos, _mapDoc, _surfacePads);
        public string ActiveMapId => _mapDoc?.MapId ?? "";
        public MapChunkStreamer? ChunkStreamer => _chunkStreamer;
        public UnifiedMapDocument? MapDocument => _mapDoc;
        public string ActiveAvatarKey => _availableAvatarKeys.Count > 0 ? _availableAvatarKeys[_avatarIndex] : "";
        public string ActiveHairPresetName => CharacterCustomization.HairColorPresets[_hairPresetIndex].Name;
        public Color ActiveHairColor => CharacterCustomization.HairColorPresets[_hairPresetIndex].Color;
        public string ActiveEyeExpressionLabel => CharacterCustomization.EyeExpressionPresets[_eyeExpressionIndex].Label;
        public string ActiveEyeExpressionShapeKey => CharacterCustomization.EyeExpressionPresets[_eyeExpressionIndex].ShapeKey;
        public string ActiveWeaponKey => WeaponOptions[_weaponIndex];
        public string ActiveIdlePresetSlug => MixamoIdlePresets[_idlePresetIndex].Slug;
        public string ActiveIdlePresetLabel => MixamoIdlePresets[_idlePresetIndex].Label;
        public string ActiveMovePresetSlug => MixamoMovePresets[_movePresetIndex].Slug;
        public string ActiveMovePresetLabel => MixamoMovePresets[_movePresetIndex].Label;
        public string ActiveGenderFilter => GenderFilters[_genderFilterIndex];
        public bool IsRunGait => _runGaitEnabled;
        public bool IsRelaxedStance => _relaxedStanceEnabled;
        public bool IsWeaponCurrentlyVisible => _weaponSocket?.Equipped != null && _weaponSocket.Equipped.Visible;
        public float CameraDistance => _cameraDistance;
        public float CameraYaw
        {
            get => _cameraYaw;
            set => _cameraYaw = value;
        }
        public Node3D? AvatarNode => _avatarContainer;

        /// <summary>Scale SSoT player height used by verify shots until #316 rescales the legacy avatar.</summary>
        public const float ScaleReferenceHeightM = 1.40f;

        /// <summary>Uniformly rescales the avatar model so its standing height is <paramref name="meters"/>; returns the measured height.</summary>
        public float ApplyScaleReferenceHeight(float meters)
        {
            float h = MeasureAvatarHeight();
            if (_avatarModel != null && h > 0.01f && meters > 0.01f)
            {
                _avatarModel.Scale *= meters / h;
                h = MeasureAvatarHeight();
            }
            return h;
        }

        /// <summary>Standing avatar height in metres (skinned/visual AABB top minus feet).</summary>
        public float MeasureAvatarHeight()
        {
            if (_avatarModel == null || _avatarContainer == null)
                return 0f;
            Transform3D toContainer = _avatarContainer.GlobalTransform.AffineInverse();
            float top = float.MinValue;
            var stack = new Stack<Node>();
            stack.Push(_avatarModel);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                foreach (Node c in n.GetChildren())
                    stack.Push(c);
                if (n is MeshInstance3D { Visible: true } mi && mi.Mesh != null)
                    top = Mathf.Max(top, (toContainer * mi.GlobalTransform * mi.GetAabb()).End.Y);
            }
            return top == float.MinValue ? 0f : top;
        }

        /// <summary>Places the avatar at (x, z) facing <paramref name="yawRad"/>, grounded on the walkable surface; returns the foot position.</summary>
        public Vector3 PlaceAvatarForVerify(float x, float z, float yawRad)
        {
            if (_avatarContainer == null)
                return Vector3.Zero;
            float y = TerrainElevation.SampleWalkableHeight(x, z, _mapDoc, GetWorld3D(), float.NaN);
            _avatarContainer.Position = new Vector3(x, y, z);
            _avatarContainer.Rotation = new Vector3(0f, yawRad, 0f);
            _chunkStreamer?.UpdateStreaming(_avatarContainer.Position, forceReload: true);
            return _avatarContainer.Position;
        }

        /// <summary>The live third-person camera solve (orbit offset, terrain floor, collider pullback) used by MainCamera every frame.</summary>
        public Vector3 SolveThirdPersonCamera(Vector3 focus, float yaw, float pitch, float distance)
        {
            float hDist = distance * Mathf.Cos(pitch);
            float vDist = distance * Mathf.Sin(pitch);
            Vector3 desired = focus + new Vector3(Mathf.Sin(yaw) * hDist, vDist, Mathf.Cos(yaw) * hDist);
            float camFloor = TerrainElevation.SampleBaseTerrainHeight(desired.X, desired.Z, _mapDoc);
            desired.Y = Mathf.Max(desired.Y, camFloor + 0.12f);
            return SmartCameraOccluder.ResolveCameraPullback(
                GetWorld3D().DirectSpaceState, focus, desired, HuntingZoneSceneLoader.CameraCollisionMask);
        }
        public Node3D? AvatarModelNode => _avatarModel;
        public Skeleton3D? AvatarSkeleton => _skeleton;
        public AnimationController? AvatarAnimation => _animController;
        public WeaponSocket? AvatarWeaponSocket => _weaponSocket;
        public IReadOnlyList<SandboxDummy> Dummies => _dummies;
        public HuntingZoneV3Lookdev.CloverSceneHandles? CloverLookdevHandles => _cloverLookdev;
        public DayNightCycleController DayNightCycle => _dayNightCycle;
        public HuntingZoneSceneLoader.Handle? ZoneScene => _zoneScene;
        public IReadOnlyList<Batch1SandboxArena.MobTarget> Batch1Mobs => _batch1Arena.Mobs;
        public int ActiveBatch1FamilyIndex => _batch1Arena.ActiveFamilyIndex;
        public string ActiveBatch1FamilyName => _batch1Arena.ActiveFamilyName;
        public float LastFootMinDeltaMeters { get; private set; }

        public override void _Ready()
        {
            WindowBadge.Apply(sandbox: true);
            _config = Config.Load();
            DiscoverAvailableAvatars();

            string initialMap = OS.GetEnvironment("ATLAS_MAP_ID");
            if (string.IsNullOrWhiteSpace(initialMap))
                initialMap = "maro-bell";

            SetupWorldInfrastructure(initialMap.Trim());
            BuildPlaytestHud();
            SpawnOrReplaceAvatar(_availableAvatarKeys[_avatarIndex]);
            TeleportToLandmark(0);
            RefreshUiLabels("Playtest Sandbox ready — WASD move, Space/Click attack, [I/K] Mixamo, [X] Eye Expr, [1-6] Hair, [E] Sword, [R] Rig.");

            if (OS.GetEnvironment("ATLAS_VERIFY_PLAYTEST_SANDBOX") == "1" && GetParent() == GetTree().Root)
            {
                AddChild(new PlaytestSandboxVerify { Name = "PlaytestSandboxVerify" });
            }
        }

        private void DiscoverAvailableAvatars()
        {
            _availableAvatarKeys.Clear();
            _availableAvatarKeys.Add(PipelineCharVerify.MaroGirlKey);
            string absVroid = ProjectSettings.GlobalizePath(VroidSampleResPath);
            if (ResourceLoader.Exists(VroidSampleResPath) || System.IO.File.Exists(absVroid))
                _availableAvatarKeys.Add(VroidSampleKey);
            string absSilme = ProjectSettings.GlobalizePath(SilmeSeeressResPath);
            if (ResourceLoader.Exists(SilmeSeeressResPath) || System.IO.File.Exists(absSilme))
                _availableAvatarKeys.Add(SilmeSeeressKey);
            if (AssetRegistry.Instance != null)
            {
                foreach (string key in AssetRegistry.Instance.GetPlayableAvatarKeys())
                {
                    if (!_availableAvatarKeys.Contains(key))
                        _availableAvatarKeys.Add(key);
                }
            }
            if (!_availableAvatarKeys.Contains("player"))
                _availableAvatarKeys.Add("player");
        }

        private void SetupWorldInfrastructure(string mapId)
        {
            if (EnvironmentProps == null)
            {
                EnvironmentProps = GetNodeOrNull<Node3D>("EnvironmentProps");
                if (EnvironmentProps == null)
                {
                    EnvironmentProps = new Node3D { Name = "EnvironmentProps" };
                    AddChild(EnvironmentProps);
                }
            }

            if (FloorMesh == null)
                FloorMesh = GetNodeOrNull<MeshInstance3D>("Floor");

            if (MainCamera == null)
                MainCamera = GetNodeOrNull<Camera3D>("Camera3D");
            if (MainCamera != null)
                MainCamera.Near = 0.02f;

            if (Connection == null)
                Connection = GetNodeOrNull<ServerRsConnection>("ServerRsConnection");

            if (_entityManager == null)
            {
                _entityManager = new EntityManager
                {
                    Name = "EntityManager",
                    SuppressOwnPlayerView = true,
                    Visible = false,
                };
                AddChild(_entityManager);
            }

            LoadMap(mapId);
        }

        public void LoadMap(string mapId)
        {
            _mapDoc = UnifiedMapDocument.LoadOrDefault(mapId);
            TerrainElevation.GlobalAmplitude = _mapDoc.TerrainAmplitude;

            if (_entityManager != null)
                _entityManager.MapDocument = _mapDoc;

            if (FloorMesh != null)
            {
                _originalFloorMaterial ??= FloorMesh.GetSurfaceOverrideMaterial(0);
                float floorW = Mathf.Max(200f, _mapDoc.Width * 1.35f);
                float floorH = Mathf.Max(200f, _mapDoc.Height * 1.35f);
                FloorMesh.Mesh = TerrainElevation.BuildTerrainMesh(floorW, floorH, _mapDoc);
                if (IsLegacyCloverLookdev)
                {
                    ShaderMaterial? cloverSplatMat = HuntingZoneV3Lookdev.CreateCloverTerrainSplatMaterial();
                    FloorMesh.SetSurfaceOverrideMaterial(0, cloverSplatMat ?? _originalFloorMaterial);
                }
                else
                {
                    FloorMesh.SetSurfaceOverrideMaterial(0, _originalFloorMaterial);
                }
            }

            if (_cloverLookdev?.Root != null && GodotObject.IsInstanceValid(_cloverLookdev.Root))
            {
                _cloverLookdev.Root.GetParent()?.RemoveChild(_cloverLookdev.Root);
                _cloverLookdev.Root.QueueFree();
            }
            _cloverLookdev = null;
            _zoneScene?.Dispose();
            _zoneScene = null;

            if (_mapChunksRoot != null && GodotObject.IsInstanceValid(_mapChunksRoot))
            {
                _mapChunksRoot.GetParent()?.RemoveChild(_mapChunksRoot);
                _mapChunksRoot.QueueFree();
            }

            _mapChunksRoot = new Node3D { Name = "MapChunks" };
            EnvironmentProps!.AddChild(_mapChunksRoot);

            _chunkStreamer = new MapChunkStreamer(_mapChunksRoot, _mapDoc, _cameraOccluder);
            _dayNightCycle.Initialize(this, _mapDoc);

            if (IsLegacyCloverLookdev)
            {
                _cloverLookdev = HuntingZoneV3Lookdev.BuildCloverSceneEnhancements(_mapDoc);
                EnvironmentProps.AddChild(_cloverLookdev.Root);
            }
            if (!string.IsNullOrWhiteSpace(_mapDoc.VisualScene))
                _zoneScene = HuntingZoneSceneLoader.Load(_mapDoc, EnvironmentProps);
            _cameraOccluder.RegisterZoneScene(_zoneScene?.Root);
            if (FloorMesh != null && _zoneScene?.Biome?.TerrainMaterial is { } biomeFloor)
                FloorMesh.SetSurfaceOverrideMaterial(0, biomeFloor);
            _dayNightCycle.SetBiomeAtmosphereLock(this, _zoneScene?.Biome, _mapDoc.MapId);

            SpawnTargetDummies();
            SpawnSurfaceTestPads();
            if (SuppressSandboxClutter)
                ClearBatch1Arena();
            else
                _batch1Arena.Spawn(this, _mapDoc);

            Vector3 focus = _avatarContainer?.Position ?? new Vector3(0f, 0f, -15.5f);
            _chunkStreamer.UpdateStreaming(focus, forceReload: true);

            if (_maroPoc != null && GodotObject.IsInstanceValid(_maroPoc))
            {
                _maroPoc.GetParent()?.RemoveChild(_maroPoc);
                _maroPoc.QueueFree();
                _maroPoc = null;
            }

            if (_mapDoc.MapId == "maro-bell" && OS.GetEnvironment("ATLAS_ENABLE_SANDBOX_POC") == "1")
            {
                _maroPoc = new MaroBellPocController { Name = "MaroBellPocController" };
                AddChild(_maroPoc);
                _maroPoc.Initialize(_mapDoc);
            }
        }

        private void SpawnTargetDummies()
        {
            _dummies.Clear();
            if (_dummiesRoot != null && GodotObject.IsInstanceValid(_dummiesRoot))
            {
                _dummiesRoot.GetParent()?.RemoveChild(_dummiesRoot);
                _dummiesRoot.QueueFree();
            }

            _dummiesRoot = new Node3D { Name = "SandboxDummies" };
            AddChild(_dummiesRoot);

            if (_targetRing == null || !GodotObject.IsInstanceValid(_targetRing))
            {
                _targetRing = new MeshInstance3D
                {
                    Name = "TargetRing",
                    Mesh = new CylinderMesh { TopRadius = 0.65f, BottomRadius = 0.65f, Height = 0.025f, RadialSegments = 28 },
                    MaterialOverride = new StandardMaterial3D
                    {
                        Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                        ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                        AlbedoColor = new Color(1.0f, 0.84f, 0.24f, 0.60f),
                    }
                };
                AddChild(_targetRing);
            }

            if (SuppressSandboxClutter)
            {
                _targetRing.Visible = false;
                return;
            }

            // Place 3 interactive combat dummies in front of the Great Bell plaza (or near origin on Freja)
            float baseZ = _mapDoc.MapId == "maro-bell" ? -18.2f : -4.5f;
            var specs = new (string Id, string Name, string AssetKey, Vector3 Offset, float Scale, long Hp)[]
            {
                ("dummy-center", "Bell Plaza Guard Dummy", PipelineCharVerify.Key, new Vector3(0.0f, 0f, baseZ), 1.0f, 5000),
                ("dummy-left", "Feral Brute Dummy", "mob:aggressive", new Vector3(-2.1f, 0f, baseZ - 0.6f), 0.85f, 8000),
                ("dummy-right", "Spear Scout Dummy", "mob:spear_thrower", new Vector3(2.1f, 0f, baseZ - 0.6f), 0.85f, 4000),
            };

            foreach (var sp in specs)
            {
                Node3D? model = null;
                if (AssetRegistry.Instance != null)
                {
                    PackedScene scene = AssetRegistry.Instance.Resolve(sp.AssetKey, out _);
                    model = scene.Instantiate() as Node3D;
                }
                model ??= new Node3D();

                var holder = new Node3D { Name = sp.Id };
                float groundY = TerrainElevation.SampleHeight(sp.Offset.X, sp.Offset.Z, _mapDoc, 0f);
                holder.Position = new Vector3(sp.Offset.X, groundY, sp.Offset.Z);
                holder.Scale = Vector3.One * sp.Scale;
                _dummiesRoot.AddChild(holder);
                holder.AddChild(model);

                EntityView.ApplyAnimeToonShading(model, EntityKind.Mob);
                var overrides = AssetRegistry.Instance?.ResolveAnimOverrides(sp.AssetKey);
                var variants = AssetRegistry.Instance?.ResolveAnimVariants(sp.AssetKey);
                var anim = new AnimationController(model, overrides, variants) { InCombat = true };
                anim.Update(isAlive: true, velocity: Vector3.Zero);

                var nameLabel = new Label3D
                {
                    Text = $"{sp.Name}\n{sp.Hp:N0} / {sp.Hp:N0} HP",
                    PixelSize = 0.0045f,
                    FontSize = 18,
                    OutlineSize = 5,
                    Modulate = new Color(1.0f, 0.92f, 0.55f, 1f),
                    OutlineModulate = new Color(0.05f, 0.06f, 0.10f, 0.95f),
                    Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                    Position = new Vector3(0f, 1.38f, 0f),
                };
                holder.AddChild(nameLabel);

                var hpBg = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.82f, 0.06f, 0.02f) },
                    Position = new Vector3(0f, 1.20f, 0f),
                    MaterialOverride = new StandardMaterial3D
                    {
                        ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                        BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                        BillboardKeepScale = true,
                        AlbedoColor = new Color(0.08f, 0.09f, 0.14f, 0.90f),
                    }
                };
                holder.AddChild(hpBg);

                var hpFill = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.78f, 0.044f, 0.025f) },
                    Position = new Vector3(0f, 1.20f, 0.008f),
                    MaterialOverride = new StandardMaterial3D
                    {
                        ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                        BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                        BillboardKeepScale = true,
                        AlbedoColor = new Color(0.94f, 0.24f, 0.24f, 1f),
                    }
                };
                holder.AddChild(hpFill);

                _dummies.Add(new SandboxDummy
                {
                    Id = sp.Id,
                    Name = sp.Name,
                    CurrentHp = sp.Hp,
                    MaxHp = sp.Hp,
                    Root = holder,
                    Anim = anim,
                    HpFillBar = hpFill,
                    HpLabel = nameLabel,
                    BasePosition = holder.Position,
                    BaseScale = sp.Scale,
                });
            }

            _selectedDummyIndex = 0;
            _targetRing.Visible = _dummies.Count > 0;
            UpdateTargetRing();
        }

        private void ClearBatch1Arena()
        {
            if (GetNodeOrNull("Batch1MonsterArena") is Node oldArena)
            {
                RemoveChild(oldArena);
                oldArena.QueueFree();
            }
            _batch1Arena = new Batch1SandboxArena();
        }

        private void SpawnSurfaceTestPads()
        {
            _surfacePads.Clear();
            if (_surfacePadsRoot != null && GodotObject.IsInstanceValid(_surfacePadsRoot))
            {
                _surfacePadsRoot.GetParent()?.RemoveChild(_surfacePadsRoot);
                _surfacePadsRoot.QueueFree();
            }

            _surfacePadsRoot = new Node3D { Name = "SurfaceTestPads" };
            AddChild(_surfacePadsRoot);
            if (SuppressSandboxClutter)
                return;

            float z = (_mapDoc.MapId == "maro-bell") ? -8.5f : 2.5f;
            (string id, string label, float x, FootstepSurface surf, Color col)[] padDefs =
            {
                ("pad_stone", "STONE PAD", -12.0f, FootstepSurface.Stone, new Color(0.50f, 0.50f, 0.56f)),
                ("pad_dirt", "DIRT PAD", -6.0f, FootstepSurface.Dirt, new Color(0.56f, 0.38f, 0.22f)),
                ("pad_grass", "GRASS PAD", 0.0f, FootstepSurface.Grass, new Color(0.24f, 0.68f, 0.28f)),
                ("pad_water", "WATER PAD", 6.0f, FootstepSurface.Water, new Color(0.16f, 0.54f, 0.86f, 0.85f)),
                ("pad_glass", "GLASS PAD", 12.0f, FootstepSurface.Glass, new Color(0.78f, 0.94f, 1.00f, 0.72f)),
            };

            const float padWidth = 5.6f;
            const float padDepth = 9.0f;
            const float halfW = padWidth * 0.5f;
            const float halfD = padDepth * 0.5f;

            foreach (var def in padDefs)
            {
                Rect2 bounds = new(def.x - halfW, z - halfD, padWidth, padDepth);
                _surfacePads.Add(new SurfacePadOverride(def.id, def.label, bounds, def.surf));

                float y = TerrainElevation.SampleHeight(def.x, z, _mapDoc, 0f);
                var meshInst = new MeshInstance3D
                {
                    Name = $"Mesh_{def.id}",
                    Mesh = new BoxMesh { Size = new Vector3(padWidth, 0.05f, padDepth) },
                    Position = new Vector3(def.x, y + 0.025f, z)
                };
                var mat = new StandardMaterial3D
                {
                    AlbedoColor = def.col,
                    Roughness = def.surf == FootstepSurface.Glass || def.surf == FootstepSurface.Water ? 0.08f : 0.85f,
                    Metallic = def.surf == FootstepSurface.Glass ? 0.35f : 0.0f,
                    Transparency = (def.surf == FootstepSurface.Glass || def.surf == FootstepSurface.Water)
                        ? BaseMaterial3D.TransparencyEnum.Alpha
                        : BaseMaterial3D.TransparencyEnum.Disabled
                };
                meshInst.MaterialOverride = mat;
                _surfacePadsRoot.AddChild(meshInst);

                var label = new Label3D
                {
                    Name = $"Label_{def.id}",
                    Text = def.label,
                    Position = new Vector3(def.x, y + 0.55f, z),
                    Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                    FontSize = 32,
                    PixelSize = 0.0055f,
                    Modulate = Colors.White,
                    OutlineSize = 6,
                    OutlineModulate = Colors.Black
                };
                _surfacePadsRoot.AddChild(label);
            }
        }

        public void SpawnOrReplaceAvatar(string avatarKey)
        {
            Vector3 oldPos = _avatarContainer?.Position ?? new Vector3(0f, 0f, -15.5f);
            Vector3 oldRot = _avatarContainer?.Rotation ?? new Vector3(0f, Mathf.Pi, 0f);

            if (_avatarContainer == null)
            {
                _avatarContainer = GetNodeOrNull<Node3D>("PlayerAvatar");
                if (_avatarContainer == null)
                {
                    _avatarContainer = new Node3D { Name = "PlayerAvatar" };
                    AddChild(_avatarContainer);
                }
            }

            foreach (Node child in _avatarContainer.GetChildren())
            {
                if (child.Name == "DropShadow")
                    continue;
                _avatarContainer.RemoveChild(child);
                child.QueueFree();
            }

            Node3D? instanced = null;
            string? customResPath = avatarKey == VroidSampleKey
                ? VroidSampleResPath
                : (avatarKey == SilmeSeeressKey ? SilmeSeeressResPath : null);
            if (customResPath != null)
            {
                string absCustom = ProjectSettings.GlobalizePath(customResPath);
                string absImport = absCustom + ".import";
                bool diskNewerThanImport = System.IO.File.Exists(absCustom) &&
                    (!System.IO.File.Exists(absImport) ||
                     System.IO.File.GetLastWriteTimeUtc(absCustom) > System.IO.File.GetLastWriteTimeUtc(absImport));

                if (!diskNewerThanImport && ResourceLoader.Exists(customResPath))
                {
                    var packed = ResourceLoader.Load<PackedScene>(customResPath, null, ResourceLoader.CacheMode.Replace);
                    if (packed != null)
                        instanced = packed.Instantiate() as Node3D;
                }
                if (instanced == null && System.IO.File.Exists(absCustom))
                {
                    var doc = new GltfDocument();
                    var state = new GltfState();
                    if (doc.AppendFromFile(absCustom, state) == Error.Ok)
                        instanced = doc.GenerateScene(state) as Node3D;
                }
            }
            if (instanced == null && AssetRegistry.Instance != null)
            {
                PackedScene packed = AssetRegistry.Instance.Resolve(avatarKey, out _);
                instanced = packed.Instantiate() as Node3D;
            }
            instanced ??= new Node3D { Name = "FallbackAvatar" };
            instanced.Name = "AvatarModel";
            _avatarContainer.AddChild(instanced);
            _avatarModel = instanced;

            // Apply chibi scale factor only for legacy oversized models; pipelineCharacter / 0.94m models stay 1.0x
            float scaleFactor = (avatarKey == VroidSampleKey || avatarKey == SilmeSeeressKey)
                ? 1.0f
                : EntityView.ResolveChibiScaleFactor(
                    avatarKey == "player" ? EntityKind.Player : EntityKind.Npc,
                    avatarKey);
            _avatarModel.Scale = Vector3.One * scaleFactor;

            EntityView.ApplyAnimeToonShading(_avatarModel, EntityKind.Player);

            string animManifestKey = (avatarKey == VroidSampleKey || avatarKey == SilmeSeeressKey)
                ? PipelineCharVerify.MaroGirlKey
                : avatarKey;
            var overrides = AssetRegistry.Instance?.ResolveAnimOverrides(animManifestKey);
            var variants = AssetRegistry.Instance?.ResolveAnimVariants(animManifestKey);
            _animController = new AnimationController(_avatarModel, overrides, variants)
            {
                UseFeminineRelaxedPosture = IsFeminineAvatar(avatarKey),
                InCombat = !_relaxedStanceEnabled,
            };
            _animController.EnableManualTick(true);
            _animPlayer = FindFirst<AnimationPlayer>(_avatarModel);
            _skeleton = FindFirst<Skeleton3D>(_avatarModel);
            _weaponSocket = new WeaponSocket(_avatarModel);

            if (avatarKey == PipelineCharVerify.MaroGirlKey || avatarKey == VroidSampleKey || avatarKey == SilmeSeeressKey)
            {
                InjectMixamoPresetLibrary(avatarKey);
                ApplyCurrentMixamoPresets();
            }

            _leftFootBoneIdx = -1;
            _rightFootBoneIdx = -1;
            if (_skeleton != null)
            {
                _leftFootBoneIdx = FindFootBone(_skeleton, left: true);
                _rightFootBoneIdx = FindFootBone(_skeleton, left: false);
                if (_leftFootBoneIdx >= 0 && _rightFootBoneIdx >= 0)
                {
                    _restMinFootY = Mathf.Min(
                        _skeleton.GetBoneGlobalRest(_leftFootBoneIdx).Origin.Y,
                        _skeleton.GetBoneGlobalRest(_rightFootBoneIdx).Origin.Y);
                }
            }

            _avatarContainer.Position = oldPos;
            _avatarContainer.Rotation = oldRot;
            _smoothedFocusY = oldPos.Y + 0.45f;

            if (!IsHeadlessProbe)
            {
                if (avatarKey == SilmeSeeressKey && _hairPresetIndex == 0)
                    _hairPresetIndex = 1; // Linde Silver default for Silme Seeress
                else if (avatarKey == PipelineCharVerify.MaroGirlKey && _hairPresetIndex == 1)
                    _hairPresetIndex = 0; // Maro Chestnut default for Maro Folk Girl
            }

            ApplyCurrentHairColor();
            ApplyCurrentWeapon();
            SyncStanceAndWeaponVisibility();

            _animController.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
            _animController.Tick(0.0);
            SampleFootGrounding();
        }

        private static bool IsFeminineAvatar(string avatarKey)
        {
            if (string.IsNullOrEmpty(avatarKey))
                return false;
            return avatarKey.Contains("maro_folk_girl", StringComparison.OrdinalIgnoreCase) ||
                   avatarKey.Contains("vroid_sample", StringComparison.OrdinalIgnoreCase) ||
                   avatarKey.Contains("girl", StringComparison.OrdinalIgnoreCase) ||
                   avatarKey.Contains("female", StringComparison.OrdinalIgnoreCase) ||
                   avatarKey.Contains("linde", StringComparison.OrdinalIgnoreCase) ||
                   avatarKey.Contains("silme", StringComparison.OrdinalIgnoreCase);
        }

        public void SetRelaxedStance(bool relaxed)
        {
            _relaxedStanceEnabled = relaxed;
            _combatWeaponRevealTimer = 0f;
            if (relaxed)
            {
                _attackHoldTimer = 0f;
                _animController?.ClearUpperBodyAttack();
            }
            SyncStanceAndWeaponVisibility();
            _animController?.Update(isAlive: true, velocity: _lastVelocity, isAttacking: false);
            _animController?.Tick(0.20);
            SampleFootGrounding();
            RefreshUiLabels(_relaxedStanceEnabled
                ? "Stance -> Relaxed (Unarmed, Feminine Idle/Walk/Run)"
                : $"Stance -> Armed ({ActiveWeaponKey} Drawn)");
        }

        public void ToggleRelaxedStance() => SetRelaxedStance(!_relaxedStanceEnabled);

        private void InjectMixamoPresetLibrary(string avatarKey)
        {
            if (_animPlayer == null || !GodotObject.IsInstanceValid(_animPlayer))
                return;

            string resPath = avatarKey == VroidSampleKey
                ? "res://studio-cache/mixamo_vroid_presets.glb"
                : (avatarKey == SilmeSeeressKey
                    ? "res://studio-cache/mixamo_silme_presets.glb"
                    : "res://studio-cache/mixamo_maro_presets.glb");
            ref Node? cachedScene = ref _cachedMixamoPresetScene;
            if (avatarKey == VroidSampleKey)
                cachedScene = ref _cachedMixamoVroidPresetScene;
            else if (avatarKey == SilmeSeeressKey)
                cachedScene = ref _cachedMixamoSilmePresetScene;

            string absPath = ProjectSettings.GlobalizePath(resPath);
            string absPresetImport = absPath + ".import";
            bool presetDiskNewer = System.IO.File.Exists(absPath) &&
                (!System.IO.File.Exists(absPresetImport) ||
                 System.IO.File.GetLastWriteTimeUtc(absPath) > System.IO.File.GetLastWriteTimeUtc(absPresetImport));

            if (cachedScene == null || !GodotObject.IsInstanceValid(cachedScene) || presetDiskNewer)
            {
                if (!presetDiskNewer && ResourceLoader.Exists(resPath))
                {
                    var packed = ResourceLoader.Load<PackedScene>(resPath, null, ResourceLoader.CacheMode.Replace);
                    if (packed != null)
                        cachedScene = packed.Instantiate();
                }
                if (cachedScene == null && System.IO.File.Exists(absPath))
                {
                    var doc = new GltfDocument();
                    var state = new GltfState();
                    if (doc.AppendFromFile(absPath, state) == Error.Ok)
                        cachedScene = doc.GenerateScene(state);
                }
            }

            if (cachedScene == null)
                return;

            AnimationPlayer? donorPlayer = FindFirst<AnimationPlayer>(cachedScene);
            if (donorPlayer == null)
                return;

            AnimationLibrary lib = _animPlayer.HasAnimationLibrary("")
                ? _animPlayer.GetAnimationLibrary("")
                : new AnimationLibrary();
            if (!_animPlayer.HasAnimationLibrary(""))
                _animPlayer.AddAnimationLibrary("", lib);

            foreach (string clipName in donorPlayer.GetAnimationList())
            {
                if (!clipName.StartsWith("mx_", StringComparison.Ordinal))
                    continue;
                if (lib.HasAnimation(clipName))
                    continue;
                Animation? srcAnim = donorPlayer.GetAnimation(clipName);
                if (srcAnim == null)
                    continue;
                Animation copy = (Animation)srcAnim.Duplicate(true);
                copy.LoopMode = Animation.LoopModeEnum.Linear;
                lib.AddAnimation(clipName, copy);
            }
        }

        private void ApplyCurrentMixamoPresets()
        {
            if (_animController == null ||
                (ActiveAvatarKey != PipelineCharVerify.MaroGirlKey &&
                 ActiveAvatarKey != VroidSampleKey &&
                 ActiveAvatarKey != SilmeSeeressKey))
                return;
            var idle = MixamoIdlePresets[_idlePresetIndex];
            var move = MixamoMovePresets[_movePresetIndex];
            _animController.SetClipOverride(AnimationController.StateIdle, idle.ClipName);
            _animController.SetClipOverride(AnimationController.StateWalk, move.WalkClip);
            _animController.SetClipOverride(AnimationController.StateRun, move.RunClip);
        }

        public void SetIdlePresetIndex(int index)
        {
            _idlePresetIndex = ((index % MixamoIdlePresets.Count) + MixamoIdlePresets.Count) % MixamoIdlePresets.Count;
            if (!_relaxedStanceEnabled || _combatWeaponRevealTimer > 0f)
            {
                _relaxedStanceEnabled = true;
                _combatWeaponRevealTimer = 0f;
                SyncStanceAndWeaponVisibility();
            }
            if (_animController != null)
            {
                var idle = MixamoIdlePresets[_idlePresetIndex];
                _animController.SetClipOverride(AnimationController.StateIdle, idle.ClipName);
                if (_currentSpeedMetersPerSec <= 0.03f)
                    _animController.Update(true, Vector3.Zero, false);
                _animController.Tick(0.20);
                SampleFootGrounding();
            }
            RefreshUiLabels($"Idle Preset -> {ActiveIdlePresetLabel} ({ActiveIdlePresetSlug})");
        }

        public void CycleIdlePreset()
        {
            string filter = ActiveGenderFilter;
            for (int step = 1; step <= MixamoIdlePresets.Count; step++)
            {
                int idx = (_idlePresetIndex + step) % MixamoIdlePresets.Count;
                if (filter == "all" || MixamoIdlePresets[idx].Gender == filter)
                {
                    SetIdlePresetIndex(idx);
                    return;
                }
            }
            SetIdlePresetIndex(_idlePresetIndex + 1);
        }

        public void SetMovePresetIndex(int index)
        {
            _movePresetIndex = ((index % MixamoMovePresets.Count) + MixamoMovePresets.Count) % MixamoMovePresets.Count;
            if (_animController != null)
            {
                var move = MixamoMovePresets[_movePresetIndex];
                _animController.SetClipOverride(AnimationController.StateWalk, move.WalkClip);
                _animController.SetClipOverride(AnimationController.StateRun, move.RunClip);
                _animController.Tick(0.20);
                SampleFootGrounding();
            }
            RefreshUiLabels($"Move Preset -> {ActiveMovePresetLabel} ({ActiveMovePresetSlug})");
        }

        public void CycleMovePreset()
        {
            string filter = ActiveGenderFilter;
            for (int step = 1; step <= MixamoMovePresets.Count; step++)
            {
                int idx = (_movePresetIndex + step) % MixamoMovePresets.Count;
                if (filter == "all" || MixamoMovePresets[idx].Gender == filter)
                {
                    SetMovePresetIndex(idx);
                    return;
                }
            }
            SetMovePresetIndex(_movePresetIndex + 1);
        }

        public void ToggleGenderFilter()
        {
            _genderFilterIndex = (_genderFilterIndex + 1) % GenderFilters.Length;
            string filter = ActiveGenderFilter;
            if (filter != "all")
            {
                if (MixamoIdlePresets[_idlePresetIndex].Gender != filter)
                    CycleIdlePreset();
                if (MixamoMovePresets[_movePresetIndex].Gender != filter)
                    CycleMovePreset();
            }
            RefreshUiLabels($"Mixamo Gender Tag Filter -> {filter.ToUpperInvariant()}");
        }

        private void SyncStanceAndWeaponVisibility()
        {
            bool showWeapon = (!_relaxedStanceEnabled || _combatWeaponRevealTimer > 0f) && ActiveWeaponKey != "unarmed";
            if (_weaponSocket?.Equipped != null && GodotObject.IsInstanceValid(_weaponSocket.Equipped))
            {
                _weaponSocket.Equipped.Visible = showWeapon;
            }
            if (_animController != null)
            {
                _animController.InCombat = !_relaxedStanceEnabled || _combatWeaponRevealTimer > 0f;
            }
        }

        public void SetCameraDistance(float distance)
        {
            _cameraDistance = Mathf.Clamp(distance, CameraZoom.MinDistance, CameraZoom.MaxDistance);
            _faceZoomActive = _cameraDistance <= 0.85f;
        }

        public float GetLiveHeadFocusY()
        {
            if (_skeleton != null && GodotObject.IsInstanceValid(_skeleton) && _avatarContainer != null)
            {
                int headIdx = _skeleton.FindBone("Head");
                if (headIdx < 0)
                    headIdx = _skeleton.FindBone("mixamorig_Head");
                if (headIdx >= 0)
                {
                    Vector3 headWorld = _skeleton.ToGlobal(_skeleton.GetBoneGlobalPose(headIdx).Origin);
                    return Mathf.Clamp(headWorld.Y - _avatarContainer.GlobalPosition.Y + 0.04f, 0.42f, 1.10f);
                }
            }
            return 0.56f;
        }

        public void ToggleFaceZoom()
        {
            if (_cameraDistance > 0.90f)
            {
                _faceZoomActive = true;
                _cameraDistance = 0.56f;
                _cameraPitch = 0.06f;
                if (_avatarContainer != null)
                {
                    // Orbit camera in front of the character's face
                    _cameraYaw = _avatarContainer.Rotation.Y;
                }
                RefreshUiLabels("Camera -> Face Close-Up Zoom (0.56 m)");
            }
            else
            {
                _faceZoomActive = false;
                _cameraDistance = 2.60f;
                _cameraPitch = 0.28f;
                RefreshUiLabels("Camera -> Gameplay View (2.60 m)");
            }
        }

        public void SetHairPresetIndex(int index)
        {
            var presets = CharacterCustomization.HairColorPresets;
            _hairPresetIndex = ((index % presets.Count) + presets.Count) % presets.Count;
            ApplyCurrentHairColor();
            RefreshUiLabels($"Hair Color -> {ActiveHairPresetName}");
        }

        public void CycleHairColor() => SetHairPresetIndex(_hairPresetIndex + 1);

        private void ApplyCurrentHairColor()
        {
            if (_avatarModel == null)
                return;
            var preset = CharacterCustomization.HairColorPresets[_hairPresetIndex];
            CharacterCustomization.SetHairColor(_avatarModel, preset.Color);
        }

        public void SetEyeExpressionIndex(int index)
        {
            var presets = CharacterCustomization.EyeExpressionPresets;
            _eyeExpressionIndex = ((index % presets.Count) + presets.Count) % presets.Count;
            UpdateEyeExpressions(0f);
            RefreshUiLabels($"Eye Expression -> {ActiveEyeExpressionLabel}");
        }

        public void CycleEyeExpression() => SetEyeExpressionIndex(_eyeExpressionIndex + 1);

        public void UpdateEyeExpressions(float dt)
        {
            if (_avatarModel == null)
                return;

            _blinkTimer = (_blinkTimer + dt) % 3.20f;
            float blinkOverlay = 0f;
            if (_blinkTimer >= 3.04f)
            {
                float t = (_blinkTimer - 3.04f) / 0.16f;
                blinkOverlay = Mathf.Sin(Mathf.Clamp(t, 0f, 1f) * Mathf.Pi);
            }

            string shapeKey = ActiveEyeExpressionShapeKey;
            float weight = string.IsNullOrEmpty(shapeKey) ? 0f : 1.0f;

            // When in Neutral eye mode, automatically show Determined (eye_angry) during attack combos
            if (string.IsNullOrEmpty(shapeKey) && _attackHoldTimer > 0.01f)
            {
                shapeKey = "eye_angry";
                weight = 0.85f;
            }

            CharacterCustomization.SetEyeExpression(_avatarModel, shapeKey, weight, blinkOverlay);
        }

        public void SetWeaponIndex(int index)
        {
            _weaponIndex = ((index % WeaponOptions.Length) + WeaponOptions.Length) % WeaponOptions.Length;
            if (!IsHeadlessProbe && ActiveWeaponKey != "unarmed")
                _combatWeaponRevealTimer = 2.4f;
            ApplyCurrentWeapon();
            SyncStanceAndWeaponVisibility();
            RefreshUiLabels($"Weapon -> {ActiveWeaponKey}");
        }

        public void CycleWeapon() => SetWeaponIndex(_weaponIndex + 1);

        private void ApplyCurrentWeapon()
        {
            if (_weaponSocket == null || _avatarModel == null)
                return;
            string key = WeaponOptions[_weaponIndex];
            if (key == "unarmed")
            {
                _weaponSocket.Unequip();
            }
            else
            {
                _weaponSocket.EquipByKey(key);
                EntityView.ApplyAnimeToonShading(_avatarModel, EntityKind.Player);
                ApplyCurrentHairColor();
            }
            SyncStanceAndWeaponVisibility();
        }

        public void CycleAvatarRig()
        {
            if (_availableAvatarKeys.Count == 0)
                return;
            _avatarIndex = (_avatarIndex + 1) % _availableAvatarKeys.Count;
            SpawnOrReplaceAvatar(_availableAvatarKeys[_avatarIndex]);
            RefreshUiLabels($"Character Rig -> {ActiveAvatarKey}");
        }

        public void SetGaitRun(bool run)
        {
            _runGaitEnabled = run;
            float spd = _runGaitEnabled ? InteractiveRunSpeedMetersPerSec : InteractiveWalkSpeedMetersPerSec;
            RefreshUiLabels(_runGaitEnabled ? $"Gait -> Run ({spd:F1} m/s)" : $"Gait -> Walk ({spd:F1} m/s)");
        }

        public void ToggleGait() => SetGaitRun(!_runGaitEnabled);

        public void TeleportToLandmark(int index)
        {
            _landmarkIndex = ((index % MaroBellLandmarks.Length) + MaroBellLandmarks.Length) % MaroBellLandmarks.Length;
            var lm = MaroBellLandmarks[_landmarkIndex];
            bool clover = _mapDoc.MapId == CloverMapId;
            if (clover)
                lm = ("Clover Toll-Arch Arrival", CloverArrivalXZ.X, CloverArrivalXZ.Y, 0f);
            if (_avatarContainer != null)
            {
                bool authored = _mapDoc.MapId == "maro-bell" || clover;
                float x = authored ? lm.X : 0f;
                float z = authored ? lm.Z : -2.5f;
                float y = TerrainElevation.SampleWalkableHeight(x, z, _mapDoc, GetWorld3D(), float.NaN);
                _avatarContainer.Position = new Vector3(x, y, z);
                StopAvatar();
                _avatarContainer.Rotation = new Vector3(0f, lm.Yaw, 0f);
                if (clover)
                    _cameraYaw = lm.Yaw + Mathf.Pi;
                _smoothedFocusY = y + 0.45f;
                _chunkStreamer?.UpdateStreaming(_avatarContainer.Position, forceReload: true);
                SampleFootGrounding();
            }
            RefreshUiLabels($"Teleported -> {lm.Label}");
        }

        private void StopAvatar()
        {
            _currentSpeedMetersPerSec = 0f;
            _lastVelocity = Vector3.Zero;
        }

        public void CycleLandmark() => TeleportToLandmark(_landmarkIndex + 1);

        public void TeleportToBatch1Arena(int familyIndex = 0)
        {
            if (SuppressSandboxClutter)
            {
                RefreshUiLabels($"Mob Arena is disabled on {_mapDoc.MapId} (hunting zone)");
                return;
            }
            var pose = _batch1Arena.SetActiveFamily(familyIndex);
            _landmarkIndex = MaroBellLandmarks.Length - 1;
            if (_avatarContainer != null)
            {
                float y = TerrainElevation.SampleWalkableHeight(pose.X, pose.Z, _mapDoc, GetWorld3D(), float.NaN);
                _avatarContainer.Position = new Vector3(pose.X, y, pose.Z);
                StopAvatar();
                _avatarContainer.Rotation = new Vector3(0f, pose.Yaw, 0f);
                _cameraYaw = 0f;
                _smoothedFocusY = y + 0.45f;
                _chunkStreamer?.UpdateStreaming(_avatarContainer.Position, forceReload: true);
                SampleFootGrounding();
            }
            RefreshUiLabels($"Mob Arena -> {pose.Label} (5 tiers, true 1m scale; [Space] fight, [V] mob attack)");
        }

        public void CycleBatch1Family() => TeleportToBatch1Arena(_batch1Arena.ActiveFamilyIndex + 1);

        public void TriggerBatch1MobAttack()
        {
            int count = _batch1Arena.TriggerFamilyRowAttack(_batch1Arena.ActiveFamilyIndex);
            RefreshUiLabels($"Triggered {_batch1Arena.ActiveFamilyName} 5-tier signature attacks ({count} mobs)");
        }

        public void StepBatch1Arena(float dt) => _batch1Arena.Step(dt);

        public void CycleTimeOfDay()
        {
            if (_dayNightCycle == null)
                return;
            _dayNightCycle.AutoAdvance = false;
            var phase = _dayNightCycle.CycleNextPreset(_mapDoc);
            RefreshUiLabels($"Time of Day -> {_dayNightCycle.FormattedClockString} ({phase})");
        }

        public void ToggleMap()
        {
            string nextMap = _mapDoc.MapId switch
            {
                "maro-bell" => CloverMapId,
                CloverMapId => "freja-south-gate",
                _ => "maro-bell",
            };
            LoadMap(nextMap);
            TeleportToLandmark(0);
            RefreshUiLabels($"Map Switched -> {nextMap}");
        }

        public void ToggleLiveServerConnection()
        {
            if (Connection == null)
                return;

            if (!_liveServerConnected)
            {
                _liveServerConnected = true;
                if (_entityManager != null)
                {
                    _entityManager.Visible = true;
                    _entityManager.SetProcess(true);
                }
                Connection.RawSnapshotReceived -= OnRawSnapshot;
                Connection.RawSnapshotReceived += OnRawSnapshot;
                string endpoint = Config.ResolveServerRsEndpointForMap(_config.ServerRsEndpoint, ActiveMapId);
                Connection.ConnectToHost(endpoint);
                RefreshUiLabels($"Connecting to server-rs ({endpoint})...");
            }
            else
            {
                _liveServerConnected = false;
                Connection.RawSnapshotReceived -= OnRawSnapshot;
                Connection.DisconnectFromHost();
                if (_entityManager != null)
                {
                    _entityManager.Reset();
                    _entityManager.Visible = false;
                    _entityManager.SetProcess(false);
                }
                RefreshUiLabels("Switched to Offline Local Sandbox.");
            }
        }

        public override void _ExitTree()
        {
            if (Connection != null)
            {
                Connection.RawSnapshotReceived -= OnRawSnapshot;
                Connection.DisconnectFromHost();
            }
        }

        private void OnRawSnapshot(WorldSnapshot snap)
        {
            _entityManager?.IngestServerRsSnapshot(snap, 1.0f, _mapDoc.ServerCenter);
        }

        public bool StepWasdInput(bool w, bool s, bool a, bool d, float dt, bool shiftHeld = false)
        {
            if (_avatarContainer == null)
                return false;

            float rightInput = (d ? 1f : 0f) - (a ? 1f : 0f);
            float forwardInput = (w ? 1f : 0f) - (s ? 1f : 0f);

            var loco = CharacterLocomotion.Step(_avatarContainer.Rotation.Y, _cameraYaw, rightInput, forwardInput, dt);
            _avatarContainer.Rotation = new Vector3(0f, loco.NextYaw, 0f);

            float speed = IsHeadlessProbe
                ? (_runGaitEnabled ? RunSpeedMetersPerSec : WalkSpeedMetersPerSec)
                : (_runGaitEnabled
                    ? (shiftHeld ? InteractiveSprintSpeedMetersPerSec : InteractiveRunSpeedMetersPerSec)
                    : (shiftHeld ? InteractiveRunSpeedMetersPerSec : InteractiveWalkSpeedMetersPerSec));

            StepMovement(loco.WorldDirection, dt, speed, rotateToDirection: false);
            return loco.IsMoving;
        }

        /// <summary>
        /// Programmatic movement step for both interactive _Process and headless verification probes.
        /// Moves the character along <paramref name="worldDirection"/> at the current gait speed (or custom override),
        /// resolves terrain/obstacle collisions, updates AnimationController, and samples foot grounding.
        /// </summary>
        public void StepMovement(Vector3 worldDirection, float dt, float? speedOverride = null, bool rotateToDirection = true)
        {
            if (_avatarContainer == null)
                return;

            _sinceSwingSec += dt;
            if (_animController != null)
                _animController.HoldMovingSwing = _sinceSwingSec < AnimationController.ServerAttackCooldownSec;
            bool swingQueued = _animController?.HasPendingAttack == true;

            if (IsHeadlessProbe && _attackHoldTimer > 0f)
                _attackHoldTimer = Mathf.Max(0f, _attackHoldTimer - dt);

            float defaultSpeed = IsHeadlessProbe
                ? (_runGaitEnabled ? RunSpeedMetersPerSec : WalkSpeedMetersPerSec)
                : (_runGaitEnabled ? InteractiveRunSpeedMetersPerSec : InteractiveWalkSpeedMetersPerSec);
            float targetSpeed = speedOverride ?? defaultSpeed;
            bool moving = worldDirection.LengthSquared() > 0.0001f;

            if (moving)
            {
                Vector3 norm = worldDirection.Normalized();
                _currentSpeedMetersPerSec = targetSpeed;
                _lastVelocity = norm * targetSpeed;

                float curX = _avatarContainer.Position.X;
                float curY = _avatarContainer.Position.Y;
                float curZ = _avatarContainer.Position.Z;
                float nextX = curX + norm.X * targetSpeed * dt;
                float nextZ = curZ + norm.Z * targetSpeed * dt;

                Vector2 resolved = TerrainElevation.ResolveWalkableMove(
                    curX, curZ, nextX, nextZ, _mapDoc, GetWorld3D(), curY, out float groundY);

                float newY = groundY;
                if (!IsHeadlessProbe)
                {
                    float lerpFactor = Mathf.Clamp(dt * 22f, 0f, 1f);
                    float smoothedY = Mathf.Lerp(curY, groundY, lerpFactor);
                    newY = Mathf.Max(groundY, smoothedY);
                }

                _avatarContainer.Position = new Vector3(resolved.X, newY, resolved.Y);
                if (_cloverLookdev != null && !IsHeadlessProbe)
                    _cloverLookdev.SetGrassActorPos(_avatarContainer.GlobalPosition);

                if (rotateToDirection)
                {
                    float targetAngle = Mathf.Atan2(norm.X, norm.Z);
                    float smoothAngle = Mathf.LerpAngle(_avatarContainer.Rotation.Y, targetAngle, Mathf.Clamp(dt * 14f, 0f, 1f));
                    _avatarContainer.Rotation = new Vector3(0f, smoothAngle, 0f);
                }

                _chunkStreamer?.UpdateStreaming(_avatarContainer.Position);
                if (_animPlayer != null && !IsHeadlessProbe)
                {
                    _animPlayer.SpeedScale = targetSpeed >= InteractiveSprintSpeedMetersPerSec - 0.2f
                        ? 1.32f
                        : (targetSpeed >= 2.4f ? 1.15f : 1.0f);
                }
                _animController?.Update(isAlive: true, velocity: _lastVelocity, isAttacking: false);
                _animController?.Tick(dt);

                if (_liveServerConnected)
                    Connection?.SendInput(norm.X, norm.Z, stream: true);
            }
            else
            {
                bool wasMoving = _currentSpeedMetersPerSec > 0.001f;
                _currentSpeedMetersPerSec = 0f;
                _lastVelocity = Vector3.Zero;
                if (wasMoving || IsHeadlessProbe)
                {
                    float groundY = TerrainElevation.SampleWalkableHeight(
                        _avatarContainer.Position.X, _avatarContainer.Position.Z, _mapDoc, GetWorld3D(), _avatarContainer.Position.Y);
                    _avatarContainer.Position = new Vector3(_avatarContainer.Position.X, groundY, _avatarContainer.Position.Z);
                }

                if (_attackHoldTimer <= 0f)
                {
                    if (_animPlayer != null && !IsHeadlessProbe)
                        _animPlayer.SpeedScale = 1.0f;
                    _animController?.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                }
                _animController?.Tick(dt);
                if (wasMoving && _liveServerConnected)
                    Connection?.SendInput(0f, 0f); // unthrottled: the server keeps the last input it received
            }

            // A held press swings later than it was pressed, and the cooldown runs from the swing.
            if (swingQueued && _animController?.HasPendingAttack == false)
                _sinceSwingSec = 0f;

            if (IsHeadlessProbe)
                SampleFootGrounding();
        }

        public void TriggerSandboxAttack()
        {
            if (_avatarContainer == null || _animController == null
                || AnimationController.IsMovingSwingBlocked(_currentSpeedMetersPerSec > 0.001f, _sinceSwingSec))
                return;

            _sinceSwingSec = 0f;
            _comboCounter = (_comboCounter % 3) + 1;
            _attackHoldTimer = 0.50f;
            _combatWeaponRevealTimer = 1.85f;
            SyncStanceAndWeaponVisibility();

            // Face nearest plaza dummy or Batch-1 arena mob within melee range if standing still
            SandboxDummy? hitDummy = FindNearestDummyInRange(MeleeRangeMeters);
            Batch1SandboxArena.MobTarget? hitBatch1Mob = _batch1Arena.FindNearestInRange(_avatarContainer.Position, MeleeRangeMeters + 0.50f);
            if (hitDummy != null && hitBatch1Mob != null)
            {
                float dDummy = hitDummy.Root.Position.DistanceSquaredTo(_avatarContainer.Position);
                float dMob = hitBatch1Mob.Root.Position.DistanceSquaredTo(_avatarContainer.Position);
                if (dMob < dDummy)
                    hitDummy = null;
                else
                    hitBatch1Mob = null;
            }

            Vector3? targetPos = hitDummy?.Root.Position ?? hitBatch1Mob?.Root.Position;
            if (targetPos.HasValue && _currentSpeedMetersPerSec < 0.05f)
            {
                Vector3 toTarget = targetPos.Value - _avatarContainer.Position;
                toTarget.Y = 0f;
                if (toTarget.LengthSquared() > 0.001f)
                    _avatarContainer.Rotation = new Vector3(0f, Mathf.Atan2(toTarget.X, toTarget.Z), 0f);
            }

            if (_animController.IsCombatMapped)
            {
                _animController.InCombat = true;
                _animController.Attack();
                _animController.Update(isAlive: true, velocity: _lastVelocity, isAttacking: true);
            }
            else
            {
                _animController.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: true);
            }

            AudioRegistry.Instance?.Play("sfx:attack", _avatarContainer.GlobalPosition);

            if (hitDummy != null)
            {
                ApplyHitToDummy(hitDummy);
            }
            else if (hitBatch1Mob != null)
            {
                long baseDmg = 340 + (_comboCounter * 115);
                bool isCrit = _comboCounter == 3;
                long dmg = isCrit ? (long)(baseDmg * 1.6f) : baseDmg;
                string banner = _batch1Arena.ApplyHit(hitBatch1Mob, dmg, this);
                AudioRegistry.Instance?.Play("sfx:hit", hitBatch1Mob.Root.GlobalPosition);
                if (CombatText != null && MainCamera != null && !MainCamera.IsPositionBehind(hitBatch1Mob.Root.GlobalPosition))
                {
                    Vector2 screenPos = MainCamera.UnprojectPosition(hitBatch1Mob.Root.GlobalPosition + new Vector3(0f, hitBatch1Mob.MeshTopY + 0.15f, 0f));
                    CombatText.SpawnDamage(screenPos, dmg, isCrit);
                }
                if (_targetRing != null && GodotObject.IsInstanceValid(hitBatch1Mob.Root))
                    _targetRing.Position = hitBatch1Mob.Root.Position + new Vector3(0f, 0.03f, 0f);
                RefreshUiLabels(banner);
            }
            else
            {
                RefreshUiLabels($"Attack Combo #{_comboCounter} ({(_animController.IsUpperBodyAttackActive ? "Upper-Body Blend" : _animController.CurrentClip)})");
            }

            SampleFootGrounding();
        }

        private SandboxDummy? FindNearestDummyInRange(float maxRange)
        {
            if (_avatarContainer == null || _dummies.Count == 0)
                return null;
            SandboxDummy? best = null;
            float bestDistSq = maxRange * maxRange;
            foreach (SandboxDummy d in _dummies)
            {
                if (!GodotObject.IsInstanceValid(d.Root))
                    continue;
                float dSq = d.Root.Position.DistanceSquaredTo(_avatarContainer.Position);
                if (dSq <= bestDistSq)
                {
                    bestDistSq = dSq;
                    best = d;
                }
            }
            return best;
        }

        private void ApplyHitToDummy(SandboxDummy dummy)
        {
            long baseDmg = 340 + (_comboCounter * 115);
            bool isCrit = _comboCounter == 3;
            long dmg = isCrit ? (long)(baseDmg * 1.6f) : baseDmg;

            dummy.CurrentHp = Math.Max(0, dummy.CurrentHp - dmg);
            if (dummy.CurrentHp == 0)
            {
                dummy.CurrentHp = dummy.MaxHp; // Auto-reset dummy HP after KO so playtesting is continuous
            }

            if (dummy.HpLabel != null)
                dummy.HpLabel.Text = $"{dummy.Name}\n{dummy.CurrentHp:N0} / {dummy.MaxHp:N0} HP";

            if (dummy.HpFillBar != null)
            {
                float frac = Mathf.Clamp((float)dummy.CurrentHp / dummy.MaxHp, 0.02f, 1.0f);
                dummy.HpFillBar.Scale = new Vector3(frac, 1f, 1f);
            }

            if (dummy.Anim != null && dummy.Anim.IsCombatMapped)
            {
                dummy.Anim.Hit();
                dummy.Anim.Update(isAlive: true, velocity: Vector3.Zero);
            }

            if (GodotObject.IsInstanceValid(dummy.Root) && IsInsideTree())
            {
                var tween = CreateTween();
                tween.TweenProperty(dummy.Root, "scale", Vector3.One * (dummy.BaseScale * 1.14f), 0.06);
                tween.TweenProperty(dummy.Root, "scale", Vector3.One * dummy.BaseScale, 0.11);
            }

            AudioRegistry.Instance?.Play("sfx:hit", dummy.Root.GlobalPosition);

            if (CombatText != null && MainCamera != null && !MainCamera.IsPositionBehind(dummy.Root.GlobalPosition))
            {
                Vector2 screenPos = MainCamera.UnprojectPosition(dummy.Root.GlobalPosition + new Vector3(0f, 1.35f, 0f));
                CombatText.SpawnDamage(screenPos, dmg, isCrit);
            }

            _selectedDummyIndex = _dummies.IndexOf(dummy);
            UpdateTargetRing();
            RefreshUiLabels($"Hit {dummy.Name} for {dmg:N0} dmg! (Combo #{_comboCounter}, HP {dummy.CurrentHp:N0}/{dummy.MaxHp:N0})");
        }

        private void UpdateTargetRing()
        {
            if (_targetRing == null || _dummies.Count == 0)
                return;
            var d = _dummies[Math.Clamp(_selectedDummyIndex, 0, _dummies.Count - 1)];
            if (GodotObject.IsInstanceValid(d.Root))
            {
                _targetRing.Position = d.Root.Position + new Vector3(0f, 0.03f, 0f);
            }
        }

        public float SampleFootGrounding()
        {
            if (_skeleton == null)
            {
                LastFootMinDeltaMeters = 0f;
                return 0f;
            }
            int lf = _leftFootBoneIdx >= 0 ? _leftFootBoneIdx : FindFootBone(_skeleton, left: true);
            int rf = _rightFootBoneIdx >= 0 ? _rightFootBoneIdx : FindFootBone(_skeleton, left: false);
            if (lf < 0 || rf < 0)
            {
                LastFootMinDeltaMeters = 0f;
                return 0f;
            }
            _leftFootBoneIdx = lf;
            _rightFootBoneIdx = rf;

            float ly = (_skeleton.GlobalTransform * _skeleton.GetBoneGlobalPose(lf)).Origin.Y;
            float ry = (_skeleton.GlobalTransform * _skeleton.GetBoneGlobalPose(rf)).Origin.Y;
            float restLy = (_skeleton.GlobalTransform * _skeleton.GetBoneGlobalRest(lf)).Origin.Y;
            float restRy = (_skeleton.GlobalTransform * _skeleton.GetBoneGlobalRest(rf)).Origin.Y;
            LastFootMinDeltaMeters = Mathf.Min(ly, ry) - Mathf.Min(restLy, restRy);
            return LastFootMinDeltaMeters;
        }

        private static int FindFootBone(Skeleton3D skel, bool left)
        {
            string[] names = left
                ? new[] { "LeftFoot", "mixamorig_LeftFoot", "foot.l" }
                : new[] { "RightFoot", "mixamorig_RightFoot", "foot.r" };
            foreach (string n in names)
            {
                int idx = skel.FindBone(n);
                if (idx >= 0)
                    return idx;
            }
            return -1;
        }

        public override void _Process(double delta)
        {
            if (IsHeadlessProbe)
                return;

            float dt = (float)delta;
            _pulseTime += dt;
            _dayNightCycle.Update(dt, _mapDoc);
            _batch1Arena.Step(dt);

            if (_attackHoldTimer > 0f)
                _attackHoldTimer -= dt;

            if (_combatWeaponRevealTimer > 0f)
            {
                _combatWeaponRevealTimer -= dt;
                if (_combatWeaponRevealTimer <= 0f)
                {
                    _combatWeaponRevealTimer = 0f;
                    SyncStanceAndWeaponVisibility();
                }
            }

            if (_targetRing != null)
            {
                float s = 1.0f + 0.06f * Mathf.Sin(_pulseTime * 5.0f);
                _targetRing.Scale = new Vector3(s, 1f, s);
            }

            bool w = Godot.Input.IsKeyPressed(Key.W) || Godot.Input.IsKeyPressed(Key.Up);
            bool sKey = Godot.Input.IsKeyPressed(Key.S) || Godot.Input.IsKeyPressed(Key.Down);
            bool a = Godot.Input.IsKeyPressed(Key.A) || Godot.Input.IsKeyPressed(Key.Left);
            bool d = Godot.Input.IsKeyPressed(Key.D) || Godot.Input.IsKeyPressed(Key.Right);
            bool shiftHeld = Godot.Input.IsKeyPressed(Key.Shift);

            bool isMoving = StepWasdInput(w, sKey, a, d, dt, shiftHeld);
            UpdateEyeExpressions(dt);

            Vector3 playerPos = _avatarContainer?.Position ?? Vector3.Zero;
            _timeSinceLastFootstep += dt;
            FootstepSurface currentSurf = ResolveSurfaceAt(playerPos);
            if (_maroPoc != null)
            {
                _maroPoc?.StepPlayer(playerPos, isMoving, dt, _animController);
            }
            else if (_animController != null)
            {
                if (isMoving && _animController.PollFootstepStrike(out bool rightFoot, out bool running))
                {
                    _lastSteppedSurface = currentSurf;
                    _timeSinceLastFootstep = 0f;
                    Audio.AudioRegistry.Instance?.PlayFootstep(playerPos, rightFoot, running, currentSurf);
                }
                else if (isMoving && _lastSteppedSurface != currentSurf && _timeSinceLastFootstep >= 0.14f)
                {
                    _lastSteppedSurface = currentSurf;
                    _timeSinceLastFootstep = 0f;
                    Audio.AudioRegistry.Instance?.PlayFootstep(playerPos, isRightFoot: false, isRunning: _runGaitEnabled || shiftHeld, currentSurf);
                    RefreshUiLabels($"Surface: {currentSurf} — playing sfx:footstep_{FootstepSurfaceMapper.ToEventToken(currentSurf)}_1..8");
                }
                else if (!isMoving)
                {
                    _animController.ResetFootstepPhase();
                }
            }

            if (MainCamera != null && _avatarContainer != null)
            {
                // As camera zooms closer (< 2.0m down to 0.35m), smoothly elevate focus from body to live Head bone height
                float closeT = Mathf.Clamp(1.0f - ((_cameraDistance - 0.45f) / 1.55f), 0f, 1f);
                float headFocusY = closeT > 0.001f ? GetLiveHeadFocusY() : 0.56f;
                float focusHeight = Mathf.Lerp(0.45f, headFocusY, closeT);
                float targetFocusY = _avatarContainer.Position.Y + focusHeight;
                _smoothedFocusY = Mathf.Lerp(_smoothedFocusY, targetFocusY, 1f - Mathf.Exp(-18f * dt));

                Vector3 focus = new(_avatarContainer.Position.X, _smoothedFocusY, _avatarContainer.Position.Z);
                Vector3 desired = SolveThirdPersonCamera(focus, _cameraYaw, _cameraPitch, _cameraDistance);

                MainCamera.Position = desired;
                MainCamera.LookAt(focus, Vector3.Up);
                _cameraOccluder.Update(dt, MainCamera.GlobalPosition, focus, null);
            }

            _telemetryRefreshTimer += dt;
            if (_telemetryRefreshTimer >= 0.10f)
            {
                _telemetryRefreshTimer = 0f;
                UpdateTelemetryDisplay();
            }
        }

        public override void _UnhandledInput(InputEvent @event)
        {
            if (@event is InputEventMouseMotion mm &&
                (mm.ButtonMask & (MouseButtonMask.Right | MouseButtonMask.Left)) != 0)
            {
                _cameraYaw -= mm.Relative.X * 0.006f;
                _cameraPitch = Mathf.Clamp(_cameraPitch + mm.Relative.Y * 0.004f, -0.25f, 1.25f);
                return;
            }

            if (@event is InputEventMouseButton mb && mb.Pressed)
            {
                if (mb.ButtonIndex == MouseButton.WheelUp)
                {
                    SetCameraDistance(CameraZoom.Zoomed(_cameraDistance, -1));
                    return;
                }
                if (mb.ButtonIndex == MouseButton.WheelDown)
                {
                    SetCameraDistance(CameraZoom.Zoomed(_cameraDistance, +1));
                    return;
                }
            }

            if (@event is InputEventKey key && key.Pressed && !key.Echo)
            {
                switch (key.Keycode)
                {
                    case Key.F:
                        if (_avatarContainer != null && _maroPoc?.TryInteractNearest(_avatarContainer.Position) == true)
                        {
                            GetViewport()?.SetInputAsHandled();
                            break;
                        }
                        TriggerSandboxAttack();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Space:
                        TriggerSandboxAttack();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.C:
                        ToggleRelaxedStance();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Z:
                        ToggleFaceZoom();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Equal:
                    case Key.Plus:
                        SetCameraDistance(CameraZoom.Zoomed(_cameraDistance, -1));
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Minus:
                        SetCameraDistance(CameraZoom.Zoomed(_cameraDistance, +1));
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.G:
                        ToggleGait();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.I:
                        CycleIdlePreset();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.K:
                        CycleMovePreset();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.J:
                        ToggleGenderFilter();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.H:
                        CycleHairColor();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.X:
                        CycleEyeExpression();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Key1:
                    case Key.Key2:
                    case Key.Key3:
                    case Key.Key4:
                    case Key.Key5:
                    case Key.Key6:
                        SetHairPresetIndex((int)key.Keycode - (int)Key.Key1);
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.E:
                        CycleWeapon();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Q:
                        SetWeaponIndex(_weaponIndex - 1);
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.R:
                        CycleAvatarRig();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.T:
                        CycleLandmark();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.B:
                        CycleBatch1Family();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.V:
                        TriggerBatch1MobAttack();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.L:
                        CycleTimeOfDay();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.M:
                        ToggleMap();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.N:
                        ToggleLiveServerConnection();
                        GetViewport()?.SetInputAsHandled();
                        break;
                    case Key.Tab:
                        if (_dummies.Count > 0)
                        {
                            _selectedDummyIndex = (_selectedDummyIndex + 1) % _dummies.Count;
                            UpdateTargetRing();
                            RefreshUiLabels($"Selected Target -> {_dummies[_selectedDummyIndex].Name}");
                        }
                        GetViewport()?.SetInputAsHandled();
                        break;
                }
            }
        }

        private void BuildPlaytestHud()
        {
            var uiLayer = GetNodeOrNull<CanvasLayer>("UI");
            if (uiLayer == null)
            {
                uiLayer = new CanvasLayer { Name = "UI" };
                AddChild(uiLayer);
            }

            var theme = ThemeBuilder.Build();

            // Top-left Telemetry & Foot-Grounding Inspector Card
            var topCard = new PanelContainer
            {
                Name = "PlaytestTelemetryCard",
                Position = new Vector2(16f, 14f),
                CustomMinimumSize = new Vector2(460f, 128f),
                Theme = theme,
            };
            var cardStyle = new StyleBoxFlat
            {
                BgColor = new Color(0.06f, 0.09f, 0.14f, 0.88f),
                BorderColor = new Color(0.92f, 0.78f, 0.38f, 0.90f),
                BorderWidthLeft = 3,
                BorderWidthTop = 1,
                BorderWidthRight = 1,
                BorderWidthBottom = 1,
                CornerRadiusTopLeft = 8,
                CornerRadiusTopRight = 8,
                CornerRadiusBottomLeft = 8,
                CornerRadiusBottomRight = 8,
                ContentMarginLeft = 12,
                ContentMarginRight = 12,
                ContentMarginTop = 8,
                ContentMarginBottom = 8,
            };
            topCard.AddThemeStyleboxOverride("panel", cardStyle);
            uiLayer.AddChild(topCard);

            var topVBox = new VBoxContainer();
            topVBox.AddThemeConstantOverride("separation", 4);
            topCard.AddChild(topVBox);

            var title = new Label
            {
                Text = "ATLAS PLAYTEST SANDBOX — SHARED WORLD ENGINE",
                Modulate = new Color(1.0f, 0.88f, 0.42f, 1f),
            };
            title.AddThemeFontSizeOverride("font_size", 13);
            topVBox.AddChild(title);

            _telemetryLabel = new Label
            {
                Name = "TelemetryLabel",
                Text = "Initializing...",
                Modulate = new Color(0.92f, 0.96f, 1.0f, 0.98f),
            };
            _telemetryLabel.AddThemeFontSizeOverride("font_size", 12);
            topVBox.AddChild(_telemetryLabel);

            _actionBannerLabel = new Label
            {
                Name = "ActionBannerLabel",
                Text = "",
                Modulate = new Color(0.48f, 0.96f, 0.68f, 1f),
            };
            _actionBannerLabel.AddThemeFontSizeOverride("font_size", 11);
            topVBox.AddChild(_actionBannerLabel);

            // Bottom Interactive Control Dock (2 balanced rows so all 16 buttons fit cleanly at 1440x900)
            var bottomDock = new PanelContainer
            {
                Name = "PlaytestBottomDock",
                AnchorLeft = 0.5f,
                AnchorRight = 0.5f,
                AnchorTop = 1.0f,
                AnchorBottom = 1.0f,
                OffsetLeft = -560f,
                OffsetRight = 560f,
                OffsetTop = -126f,
                OffsetBottom = -16f,
                GrowHorizontal = Control.GrowDirection.Both,
                Theme = theme,
            };
            bottomDock.AddThemeStyleboxOverride("panel", cardStyle);
            uiLayer.AddChild(bottomDock);

            var dockVBox = new VBoxContainer();
            dockVBox.AddThemeConstantOverride("separation", 4);
            bottomDock.AddChild(dockVBox);

            var btnRow1 = new HBoxContainer
            {
                Alignment = BoxContainer.AlignmentMode.Center,
            };
            btnRow1.AddThemeConstantOverride("separation", 6);
            dockVBox.AddChild(btnRow1);

            var btnRow2 = new HBoxContainer
            {
                Alignment = BoxContainer.AlignmentMode.Center,
            };
            btnRow2.AddThemeConstantOverride("separation", 6);
            dockVBox.AddChild(btnRow2);

            var attackBtn = MakeButton("⚔ Attack [Space]", TriggerSandboxAttack);
            btnRow1.AddChild(attackBtn);

            _stanceButton = MakeButton("🌿 Stance: Relax [C]", ToggleRelaxedStance);
            btnRow1.AddChild(_stanceButton);

            _gaitButton = MakeButton("🏃 Gait: Run 5.8m/s [G]", ToggleGait);
            btnRow1.AddChild(_gaitButton);

            _idlePresetButton = MakeButton("🧍 Idle [I]", CycleIdlePreset);
            btnRow1.AddChild(_idlePresetButton);

            _movePresetButton = MakeButton("🏃 Move [K]", CycleMovePreset);
            btnRow1.AddChild(_movePresetButton);

            _zoomButton = MakeButton("📷 Face Zoom [Z]", ToggleFaceZoom);
            btnRow1.AddChild(_zoomButton);

            _hairButton = MakeButton("🎨 Hair [H / 1-6]", CycleHairColor);
            btnRow1.AddChild(_hairButton);

            _eyeButton = MakeButton("👁 Eyes [X]", CycleEyeExpression);
            btnRow1.AddChild(_eyeButton);

            _weaponButton = MakeButton("🗡 Sword [Q/E]", CycleWeapon);
            btnRow2.AddChild(_weaponButton);

            _rigButton = MakeButton("🧑 Rig [R]", CycleAvatarRig);
            btnRow2.AddChild(_rigButton);

            _landmarkButton = MakeButton("📍 Teleport [T]", CycleLandmark);
            btnRow2.AddChild(_landmarkButton);

            _batch1FamilyButton = MakeButton("👹 Mobs [B]", CycleBatch1Family);
            btnRow2.AddChild(_batch1FamilyButton);

            _batch1AttackButton = MakeButton("💥 Mob Atk [V]", TriggerBatch1MobAttack);
            btnRow2.AddChild(_batch1AttackButton);

            _timeButton = MakeButton("☀ Time [L]", CycleTimeOfDay);
            btnRow2.AddChild(_timeButton);

            _mapButton = MakeButton("🗺 Map [M]", ToggleMap);
            btnRow2.AddChild(_mapButton);

            _netButton = MakeButton("🌐 Offline [N]", ToggleLiveServerConnection);
            btnRow2.AddChild(_netButton);

            var helpRow = new Label
            {
                HorizontalAlignment = HorizontalAlignment.Center,
                Text = "Controls: [WASD] Move  |  [Shift] Sprint  |  [Space/F] Attack  |  [B] Mobs (40)  |  [V] Mob Attack  |  [T] Teleport  |  [R] Rig  |  [L] Time",
                Modulate = new Color(0.76f, 0.84f, 0.94f, 0.90f),
            };
            helpRow.AddThemeFontSizeOverride("font_size", 11);
            dockVBox.AddChild(helpRow);
        }

        private static Button MakeButton(string text, Action onClick)
        {
            var btn = new Button
            {
                Text = text,
                FocusMode = Control.FocusModeEnum.None,
                CustomMinimumSize = new Vector2(74f, 30f),
            };
            btn.AddThemeFontSizeOverride("font_size", 11);
            btn.Pressed += onClick;
            return btn;
        }

        private void RefreshUiLabels(string? bannerMsg = null)
        {
            if (!string.IsNullOrEmpty(bannerMsg) && _actionBannerLabel != null)
                _actionBannerLabel.Text = $"▸ {bannerMsg}";

            if (_stanceButton != null)
                _stanceButton.Text = _relaxedStanceEnabled ? "🌿 Relax [C]" : "⚔ Armed [C]";
            if (_gaitButton != null)
                _gaitButton.Text = _runGaitEnabled
                    ? $"🏃 Run {InteractiveRunSpeedMetersPerSec:F1}m/s [G]"
                    : $"🚶 Walk {InteractiveWalkSpeedMetersPerSec:F1}m/s [G]";
            if (_idlePresetButton != null)
                _idlePresetButton.Text = $"🧍 Idle {_idlePresetIndex + 1}/{MixamoIdlePresets.Count} [I]";
            if (_movePresetButton != null)
                _movePresetButton.Text = $"🏃 Move {_movePresetIndex + 1}/{MixamoMovePresets.Count} [K]";
            if (_zoomButton != null)
                _zoomButton.Text = _faceZoomActive ? "📷 Body [Z]" : "📷 Face [Z]";
            if (_hairButton != null)
                _hairButton.Text = $"🎨 {ActiveHairPresetName.Split(' ')[0]} [H]";
            if (_eyeButton != null)
                _eyeButton.Text = $"👁 {ActiveEyeExpressionLabel.Split(' ')[0]} [X]";
            if (_weaponButton != null)
                _weaponButton.Text = $"🗡 {ActiveWeaponKey} [E]";
            if (_rigButton != null)
                _rigButton.Text = $"🧑 {ShortKey(ActiveAvatarKey)} [R]";
            if (_landmarkButton != null)
                _landmarkButton.Text = $"📍 {MaroBellLandmarks[_landmarkIndex].Label.Split(' ')[0]} [T]";
            if (_batch1FamilyButton != null)
                _batch1FamilyButton.Text = $"👹 {_batch1Arena.ActiveFamilyShortLabel} [B]";
            if (_batch1AttackButton != null)
                _batch1AttackButton.Text = "💥 Mob Atk [V]";
            if (_timeButton != null && _dayNightCycle != null)
                _timeButton.Text = $"☀ {_dayNightCycle.FormattedClockString} [L]";
            if (_mapButton != null)
                _mapButton.Text = $"🗺 {ActiveMapId} [M]";
            if (_netButton != null)
                _netButton.Text = _liveServerConnected ? "🌐 Live [N]" : "🌐 Local [N]";

            UpdateTelemetryDisplay();
        }

        private void UpdateTelemetryDisplay()
        {
            if (_telemetryLabel == null)
                return;

            if (!IsHeadlessProbe)
                SampleFootGrounding();

            Vector3 pos = _avatarContainer?.Position ?? Vector3.Zero;
            string baseState = _animController?.CurrentState ?? "idle";
            string baseClip = _animController?.CurrentClip ?? "idle";
            string stanceLabel = (_relaxedStanceEnabled && _combatWeaponRevealTimer <= 0f)
                ? "Relaxed (Unarmed)"
                : $"Armed ({ActiveWeaponKey})";
            string upperLayer = (_animController != null && _animController.IsUpperBodyAttackActive)
                ? $"ACTIVE ({_animController.UpperBodyAttackClip} {_animController.UpperBodyAttackTime:F2}/{_animController.UpperBodyAttackLength:F2}s)"
                : "off";
            float footMm = LastFootMinDeltaMeters * 1000f;
            string groundStatus = footMm >= -25.0f ? "GROUNDED" : "SINKING";
            FootstepSurface activeSurf = ResolveSurfaceAt(pos);

            _telemetryLabel.Text =
                $"Map: {ActiveMapId}  |  Pos: ({pos.X:F1}, {pos.Y:F2}, {pos.Z:F1}) m  |  Speed: {_currentSpeedMetersPerSec:F2} m/s  |  Zoom: {_cameraDistance:F2} m\n" +
                $"Rig: {ActiveAvatarKey}  |  Stance: {stanceLabel}  |  Hair: {ActiveHairPresetName}  |  Eyes: {ActiveEyeExpressionLabel}\n" +
                $"Locomotion: {baseState} ({baseClip})  |  Upper-Body Attack: {upperLayer}\n" +
                $"Foot Grounding: {footMm:+0.0;-0.0;0.0} mm vs rest ankle ({groundStatus})  |  Surface: {activeSurf}";
        }

        private static string ShortKey(string key)
        {
            int colon = key.IndexOf(':');
            return colon >= 0 && colon + 1 < key.Length ? key[(colon + 1)..] : key;
        }

        private static T? FindFirst<T>(Node? node) where T : Node
        {
            if (node == null)
                return null;
            if (node is T hit)
                return hit;
            foreach (Node child in node.GetChildren())
            {
                T? found = FindFirst<T>(child);
                if (found != null)
                    return found;
            }
            return null;
        }
    }
}
