using System;
using System.Collections.Generic;
using Godot;
using AtlasWorld.Client.Audio;

namespace AtlasWorld.Client.World
{
    /// Server attack cooldown. The server drops a swing inside it, so one started on the move would show a hit that never lands.
    public sealed class SwingClock
    {
        public const double CooldownSec = 0.80;
        private double _sinceSec = CooldownSec;
        public void Advance(double dt) => _sinceSec += dt;
        public void Restart() => _sinceSec = 0;
        // Tolerance: summed frame deltas land a hair under 0.8 on the frame that completes it.
        public bool Ready => _sinceSec >= CooldownSec - 1e-6;
    }

    /// <summary>
    /// Drives a spawned character model's built-in glTF <see cref="AnimationPlayer"/> from
    /// the entity's SYNCED logical state (alive/dead, speed, attacking) — never from
    /// client input. One controller per <see cref="EntityView"/>, created alongside the
    /// view's visual root and updated every frame from <see cref="EntityManager"/>.
    /// </summary>
    public sealed partial class AnimationController
    {
        public const string StateDeath = "death";
        public const string StateAttack = "attack";
        public const string StateRun = "run";
        public const string StateWalk = "walk";
        public const string StateIdle = "idle";
        public const string StateCombatIdle = "combat_idle";
        public const string StateBlock = "block";
        public const string StateHit = "hit";
        public const string StateReadyIn = "ready_in";
        public const string StateReadyOut = "ready_out";
        // F-174: a softer blend into attack, only for entries that map combat_idle.
        private const double CombatAttackBlendSec = 0.15;
        // F-186: upper-body attack layer blend timings while moving (walk/run).
        private const double UpperBodyAttackBlendInSec = 0.10;
        private const double UpperBodyAttackBlendOutSec = 0.15;

        /// <summary>Shared default clip map — the same AnimationPlayer clip set ships on all 8 Kenney seed models.</summary>
        public static readonly IReadOnlyDictionary<string, string> DefaultClipMap = new Dictionary<string, string>
        {
            [StateIdle] = "idle",
            [StateWalk] = "walk",
            [StateRun] = "sprint",
            [StateAttack] = "attack-melee-right",
            [StateDeath] = "die",
        };

        // F-184: world m/s. The player runs at 3 m/s now (was 20), so the old 0.2 / 8 cut-offs
        // are scaled by the same 0.15 factor as the server (SPEED_SCALE): 0.03 / 2.4 (allowing walk up to 2.2 m/s).
        private const float WalkSpeedThreshold = 0.03f;
        private const float SprintSpeedThreshold = 2.4f;

        private const double LoopBlendSec = 0.15;
        private const double OneShotBlendSec = 0.05;

        /// <summary>Combat-event SFX keys — see <c>assets/audio-manifest.json</c>.</summary>
        private const string SfxAttack = "sfx:attack";
        private const string SfxDeath = "sfx:death";

        /// <summary>
        /// Normalized single-stride cycle phases [0.0..1.0) where LeftFoot / RightFoot reach ground-contact minima
        /// in walk (~0.97s–1.10s per stride) and run (~0.63s–0.87s per stride) glTF clips.
        /// Multi-stride clips (e.g., 2.600s Mixamo run = 3 strides, 1.900s walk_start = 2 strides)
        /// are subdivided by <see cref="ComputeStrideCount"/> so every visual step fires 1 SFX.
        /// </summary>
        public const double WalkLeftFootStrikePhase = 0.23;
        public const double WalkRightFootStrikePhase = 0.78;
        public const double RunLeftFootStrikePhase = 0.25;
        public const double RunRightFootStrikePhase = 0.75;
        public const double WalkNominalStrideLengthSec = 1.05;
        public const double RunNominalStrideLengthSec = 0.867;

        private AnimationPlayer? _player;
        private readonly Skeleton3D? _skeleton;
        private readonly SecondarySpringPhysics? _springPhysics;
        private readonly Dictionary<string, string> _clipMap;
        private readonly HashSet<string> _warnedMissingClips = new();
        private readonly Node3D? _modelRoot;

        private string _lastState = "";
        private double _lastFootstepPhase = -1.0;

        private readonly IReadOnlyList<string> _attackClips;
        private int _attackIndex;
        private string? _oneShotState;
        private string? _oneShotClip;
        private bool _pendingAttack;
        private bool _pendingHit;
        private bool _blocking;
        private bool _inStance;
        private bool _dead;
        /// The pending or playing hit came from HitReaction (own player). A monster's Hit() never sets it.
        private bool _ownFlinch;
        /// Last clip the player reported finished; cleared on every Play.
        private string _finishedClip = "";
        private readonly IReadOnlyDictionary<string, float> _clipSpeeds = new Dictionary<string, float>();
        /// Seconds of real time after which a pending attack cuts the playing one; 0 = no chaining.
        private readonly double _chainAtSec;

        public AnimationController(Node modelRoot, IReadOnlyDictionary<string, string>? clipOverrides = null,
            IReadOnlyDictionary<string, IReadOnlyList<string>>? clipVariants = null)
        {
            _modelRoot = modelRoot as Node3D;
            _player = FindAnimationPlayer(modelRoot);
            _skeleton = FindSkeleton(modelRoot);
            if (_modelRoot != null && _skeleton != null && KevinProfileRetargetModifier.ShouldDrive(_modelRoot, _skeleton))
            {
                _player?.Stop();
                _player = KevinProfileRetargetModifier.Attach(_modelRoot, _skeleton);
                _player.AnimationFinished += name => _finishedClip = name.ToString();
                IsKevinDriven = true;
            }
            _clipMap = PreferPipelineNames(MergeClipMap(clipOverrides), clipOverrides);
            bool fromLibrary = IsKevinDriven && _player!.HasAnimation(KevinProfileRetargetModifier.LibraryCombatIdle);
            if (IsKevinDriven)
            {
                foreach ((string state, string clip) in fromLibrary ? KevinProfileRetargetModifier.LibraryStateClips : KevinProfileRetargetModifier.StateClips)
                    _clipMap[state] = clip;
            }
            IsCombatMapped = fromLibrary || (clipOverrides != null &&
                clipOverrides.TryGetValue(StateCombatIdle, out string? ci) && !string.IsNullOrEmpty(ci));
            if (fromLibrary)
            {
                _attackClips = KevinProfileRetargetModifier.LibraryAttackClips;
                (_clipSpeeds, _chainAtSec) = HumanoidAnimPack.Playback();
            }
            else
            {
                _attackClips = clipVariants != null && clipVariants.TryGetValue(StateAttack, out IReadOnlyList<string>? v) && v.Count > 0
                    ? v
                    : new[] { _clipMap[StateAttack] };
            }

            if (_player != null)
                ConfigureLoopModes();
            if (_skeleton != null)
            {
                var springs = new SecondarySpringPhysics(_skeleton);
                if (springs.ActiveLinkCount > 0)
                    _springPhysics = springs;
            }
            if (_modelRoot != null && _skeleton != null && _player != null)
                AttachUpperBodyDriver(_modelRoot);
        }

        /// <summary>True when the manifest entry maps combat_idle; only then does the combat path run.</summary>
        public bool IsCombatMapped { get; }
        /// <summary>Client-side stance flag (F-174): set from the entity having a server target_id.</summary>
        public bool InCombat { get; set; }
        public string CurrentState => _lastState;
        public string CurrentClip { get; private set; } = "";
        public double LastBlendSec { get; private set; }
        /// <summary>F-186: True when an attack clip is playing on the upper-body layer over walk/run locomotion.</summary>
        public bool IsUpperBodyAttackActive { get; private set; }
        public string UpperBodyAttackClip { get; private set; } = "";
        public double UpperBodyAttackTime { get; private set; }
        public double UpperBodyAttackLength { get; private set; }
        /// <summary>Queue one attack one-shot; variants rotate. No server signal for remote entities yet (I-255).</summary>
        public void Attack() { if (!_dead) _pendingAttack = true; }
        /// <summary>Hold or release the block loop while InCombat. No server signal yet (I-255).</summary>
        public void Block(bool active = true) => _blocking = active && !_dead;
        /// <summary>Queue one hit one-shot (wired from GameEvent.Hit).</summary>
        public void Hit()
        {
            if (_dead) return;
            _pendingHit = true;
            _ownFlinch = false;
        }

        /// <summary>Own-player hit reaction: never interrupts or delays an attack, never restarts itself.</summary>
        public void HitReaction()
        {
            if (_pendingAttack || IsUpperBodyAttackActive || _oneShotState is StateAttack or StateHit) return;
            Hit();
            _ownFlinch = _pendingHit;
        }

        /// <summary>Playback speed of <paramref name="clip"/> (1 unless the library's playback data says otherwise).</summary>
        public float SpeedOf(string clip) => _clipSpeeds.TryGetValue(clip, out float s) ? s : 1f;
        public double ChainAtSec => _chainAtSec;
        public bool HasPendingAttack => _pendingAttack;
        /// Restarted when a swing starts, not when it is queued.
        public SwingClock SinceSwing { get; } = new();
        /// True inside the cooldown: a press queued while standing waits instead of swinging as soon as the hero moves.
        public bool HoldMovingSwing { get; set; }
        public bool HasPendingHit => _pendingHit;

        private void ResetCombat()
        {
            _pendingHit = _ownFlinch = _pendingAttack = _blocking = _inStance = false;
            _oneShotState = null;
            _oneShotClip = null;
            ClearUpperBodyAttack();
        }

        public bool HasPlayer => _player != null;
        /// <summary>True when the modular elf is driven by the shared Kevin .res through <see cref="KevinProfileRetargetModifier"/>.</summary>
        public bool IsKevinDriven { get; }
        public bool EnableStateAudio { get; set; } = false;
        /// <summary>
        /// When true, replaces the wide-stance boxing idle with an upright feminine relaxed standing posture
        /// (when not in combat) and applies arm adduction, narrower leg tracking, feminine hip sway, and
        /// exponential quaternion smoothing during walk/run locomotion.
        /// </summary>
        public bool UseFeminineRelaxedPosture { get; set; } = false;
        /// <summary>
        /// When true, _player.CallbackModeProcess is set to Manual and Tick(delta) advances _player,
        /// ApplyRelaxedLocomotionPosture, and AdvanceUpperBody deterministically in one call.
        /// </summary>
        public bool IsManualTickEnabled { get; private set; } = false;

        public void EnableManualTick(bool enabled = true)
        {
            IsManualTickEnabled = enabled;
            if (_player != null && GodotObject.IsInstanceValid(_player))
            {
                _player.CallbackModeProcess = enabled
                    ? AnimationMixer.AnimationCallbackModeProcess.Manual
                    : AnimationMixer.AnimationCallbackModeProcess.Idle;
            }
        }

        /// <summary>
        /// Dynamically updates the clip mapped to <paramref name="state"/> (e.g., idle, walk, run),
        /// configures its loop mode, and immediately transitions to it if currently in that state.
        /// </summary>
        public bool SetClipOverride(string state, string clipName)
        {
            if (string.IsNullOrEmpty(state) || string.IsNullOrEmpty(clipName))
                return false;
            if (_player == null || !_player.HasAnimation(clipName))
                return false;

            _clipMap[state] = clipName;
            if (state is StateIdle or StateWalk or StateRun or StateCombatIdle or StateBlock)
                SetRawClipLoop(clipName, Animation.LoopModeEnum.Linear);

            if (_lastState == state)
            {
                PlayState(state);
            }
            return true;
        }

        public string GetMappedClip(string state) =>
            _clipMap.TryGetValue(state, out string? clip) ? clip : "";

        /// <summary>
        /// Deterministically advances AnimationPlayer, applies feminine relaxed posture / locomotion smoothing,
        /// and blends any active upper-body attack in exact sequential order.
        /// </summary>
        public void Tick(double delta)
        {
            if (_player != null && GodotObject.IsInstanceValid(_player) && IsManualTickEnabled)
            {
                double remaining = Math.Max(0.0, delta);
                if (remaining == 0.0)
                {
                    _player.Advance(0.0);
                }
                else
                {
                    while (remaining > 1e-6)
                    {
                        double step = Math.Min(remaining, 0.04);
                        _player.Advance(step);
                        remaining -= step;
                    }
                }
            }
            if (UseFeminineRelaxedPosture)
            {
                ApplyRelaxedLocomotionPosture(delta);
            }
            if (IsUpperBodyAttackActive)
            {
                AdvanceUpperBody(delta);
            }
            _springPhysics?.Step(delta);
        }

        public void StepSecondarySprings(double delta) => _springPhysics?.Step(delta);
        public int SecondarySpringLinkCount => _springPhysics?.ActiveLinkCount ?? 0;
        public Node3D? ModelRoot => _modelRoot;

        public void Update(bool isAlive, Vector3 velocity, bool isAttacking = false)
        {
            if (IsCombatMapped)
            {
                UpdateCombat(isAlive, velocity);
                return;
            }
            string state = ResolveState(isAlive, velocity, isAttacking);
            if (state == _lastState)
                return;

            Enter(state);
        }

        private void UpdateCombat(bool isAlive, Vector3 velocity)
        {
            bool restart = false;
            string state = ResolveCombatState(isAlive, velocity, ref restart);
            if (state == _lastState && !restart)
                return;

            Enter(state);
        }

        private void Enter(string state)
        {
            _lastState = state;
            FireAudioForState(state);
            if (_player == null || !GodotObject.IsInstanceValid(_player))
                return;
            PlayState(state);
        }

        // Priority: death > running one-shot > hit > attack (upper-body when moving, full-body when still) > locomotion > stance.
        private string ResolveCombatState(bool isAlive, Vector3 velocity, ref bool restart)
        {
            if (isAlive == _dead)
            {
                _dead = !isAlive;
                ResetCombat();
            }
            if (!isAlive)
            {
                _oneShotState = null;
                ClearUpperBodyAttack();
                return StateDeath;
            }
            float speed = velocity.Length();
            bool isMoving = speed >= WalkSpeedThreshold;

            // Our own flinch yields to an accepted attack and to movement, queued or already playing, in either event order.
            if (_ownFlinch && (_pendingAttack || isMoving))
            {
                _ownFlinch = _pendingHit = false;
                if (_oneShotState == StateHit) _oneShotState = null;
            }
            if (_oneShotState != null)
            {
                if (_oneShotState == StateAttack && isMoving && _oneShotClip != null)
                {
                    PromoteOneShotToUpperBody(_oneShotClip, _player?.CurrentAnimationPosition ?? 0.0);
                    _oneShotState = null;
                }
                else if (_pendingAttack && _oneShotState == StateAttack && _chainAtSec > 0 && OneShotPlaying() &&
                         _player!.CurrentAnimationPosition / SpeedOf(_oneShotClip!) >= _chainAtSec)
                {
                    _oneShotState = null;
                }
                else if (OneShotPlaying())
                {
                    return _oneShotState;
                }
                else
                {
                    _oneShotState = null;
                }
            }
            if (_pendingHit)
            {
                _pendingHit = false;
                ClearUpperBodyAttack();
                if (HasClip(StateHit))
                    return StartOneShot(StateHit, ref restart);
            }
            if (_pendingAttack && !(isMoving && HoldMovingSwing))
            {
                _pendingAttack = false;
                SinceSwing.Restart();
                if (isMoving)
                {
                    StartUpperBodyAttack();
                }
                else
                {
                    return StartOneShot(StateAttack, ref restart);
                }
            }

            if (speed >= SprintSpeedThreshold)
                return StateRun;
            if (speed >= WalkSpeedThreshold)
                return StateWalk;

            if (InCombat)
            {
                if (!_inStance)
                {
                    _inStance = true;
                    if (HasClip(StateReadyIn))
                        return StartOneShot(StateReadyIn, ref restart);
                }
                return _blocking && HasClip(StateBlock) ? StateBlock : StateCombatIdle;
            }
            if (_inStance)
            {
                _inStance = false;
                if (HasClip(StateReadyOut))
                    return StartOneShot(StateReadyOut, ref restart);
            }
            return StateIdle;
        }

        private void StartUpperBodyAttack()
        {
            if (_player == null || _attackClips.Count == 0)
                return;
            string clip = _attackClips[_attackIndex++ % _attackClips.Count];
            if (!_player.HasAnimation(clip))
                return;
            IsUpperBodyAttackActive = true;
            UpperBodyAttackClip = clip;
            UpperBodyAttackTime = 0.0;
            UpperBodyAttackLength = _player.GetAnimation(clip).Length;
            LastBlendSec = UpperBodyAttackBlendInSec;
            FireAudioForState(StateAttack);
            ApplyUpperBodyPose();
        }

        private void PromoteOneShotToUpperBody(string clip, double currentTime)
        {
            if (_player == null || !_player.HasAnimation(clip))
                return;
            IsUpperBodyAttackActive = true;
            UpperBodyAttackClip = clip;
            UpperBodyAttackTime = Math.Clamp(currentTime, 0.0, _player.GetAnimation(clip).Length);
            UpperBodyAttackLength = _player.GetAnimation(clip).Length;
            LastBlendSec = UpperBodyAttackBlendInSec;
        }

        public void ClearUpperBodyAttack()
        {
            IsUpperBodyAttackActive = false;
            UpperBodyAttackClip = "";
            UpperBodyAttackTime = 0.0;
            UpperBodyAttackLength = 0.0;
        }

        /// <summary>
        /// Advances the active upper-body attack clip by <paramref name="delta"/> seconds and blends
        /// its upper-body bone rotations over the current lower-body locomotion pose.
        /// </summary>
        public void AdvanceUpperBody(double delta)
        {
            if (!IsUpperBodyAttackActive)
                return;
            UpperBodyAttackTime += Math.Max(0.0, delta) * SpeedOf(UpperBodyAttackClip);
            if (UpperBodyAttackTime >= UpperBodyAttackLength)
            {
                ClearUpperBodyAttack();
                return;
            }
            ApplyUpperBodyPose();
        }

        /// <summary>Seeks the active upper-body attack clip to <paramref name="timeSec"/> and applies its pose immediately.</summary>
        public void SeekUpperBody(double timeSec)
        {
            if (!IsUpperBodyAttackActive || UpperBodyAttackLength <= 0.0)
                return;
            UpperBodyAttackTime = Math.Clamp(timeSec, 0.0, UpperBodyAttackLength);
            ApplyUpperBodyPose();
        }

        public void ApplyUpperBodyPose()
        {
            if (!IsUpperBodyAttackActive || _player == null || _skeleton == null)
                return;
            if (!GodotObject.IsInstanceValid(_player) || !GodotObject.IsInstanceValid(_skeleton))
                return;
            if (!_player.HasAnimation(UpperBodyAttackClip))
                return;

            Animation? anim = _player.GetAnimation(UpperBodyAttackClip);
            if (anim == null)
                return;

            float weight = ComputeUpperBodyWeight(UpperBodyAttackTime, UpperBodyAttackLength);
            // Kevin-driven: the retarget modifier reads SourceSkeleton, so the overlay must be written there.
            Skeleton3D layer = IsKevinDriven && _modelRoot?.GetNodeOrNull<Skeleton3D>(KevinProfileRetargetModifier.SourceSkeletonName) is { } src ? src : _skeleton;
            int trackCount = anim.GetTrackCount();
            for (int t = 0; t < trackCount; t++)
            {
                if (anim.TrackGetType(t) != Animation.TrackType.Rotation3D || anim.TrackGetKeyCount(t) == 0)
                    continue;
                NodePath path = anim.TrackGetPath(t);
                if (path.GetSubNameCount() == 0)
                    continue;
                string boneName = path.GetSubName(0).ToString();
                if (!IsUpperBodyBone(boneName))
                    continue;
                int boneIdx = layer.FindBone(boneName);
                if (boneIdx < 0)
                    continue;

                Quaternion baseRot = layer.GetBonePoseRotation(boneIdx);
                Quaternion atkRot = anim.RotationTrackInterpolate(t, UpperBodyAttackTime);
                if (!baseRot.IsFinite() || baseRot.LengthSquared() < 1e-6f ||
                    !atkRot.IsFinite() || atkRot.LengthSquared() < 1e-6f)
                    continue;
                layer.SetBonePoseRotation(boneIdx, baseRot.Normalized().Slerp(atkRot.Normalized(), weight));
            }
        }

        private static float ComputeUpperBodyWeight(double time, double length)
        {
            if (length <= 0.001)
                return 0f;
            float fadeIn = UpperBodyAttackBlendInSec > 0.0
                ? Mathf.Clamp((float)(time / UpperBodyAttackBlendInSec), 0.25f, 1.0f)
                : 1.0f;
            double remaining = Math.Max(0.0, length - time);
            float fadeOut = UpperBodyAttackBlendOutSec > 0.0
                ? Mathf.Clamp((float)(remaining / UpperBodyAttackBlendOutSec), 0.0f, 1.0f)
                : 1.0f;
            return Math.Min(fadeIn, fadeOut);
        }

        /// <summary>
        /// Portable upper/lower-body split across Meshy, Mixamo, KayKit, Linde Folk (Elf), and Silme Seer rigs:
        /// Lower body (Hips/Pelvis/Root + Legs/Feet/Toes + hem chains) stays driven by walk/run locomotion;
        /// Upper body (Spine/Chest/Torso, Neck/Head, Shoulders/Arms/Hands, weapon sockets, hair/cape/ear chains)
        /// blends the attack animation.
        /// </summary>
        public static bool IsUpperBodyBone(string boneName)
        {
            if (string.IsNullOrEmpty(boneName))
                return false;
            string lower = boneName.ToLowerInvariant();
            if (lower == "hips" || lower == "mixamorig_hips" || lower == "mixamorig:hips" ||
                lower == "pelvis" || lower == "root")
                return false;
            if (lower.Contains("upleg") || lower.Contains("leg") || lower.Contains("foot") ||
                lower.Contains("toe") || lower.Contains("thigh") || lower.Contains("calf") ||
                lower.Contains("ankle") || lower.StartsWith("sec_hem_"))
                return false;
            return true;
        }

        private string StartOneShot(string state, ref bool restart)
        {
            if (state is StateAttack or StateHit)
                ClearUpperBodyAttack();
            _oneShotState = state;
            restart = true;
            return state;
        }

        private bool OneShotPlaying() =>
            _player != null && _oneShotClip != null && _player.IsPlaying() && _player.CurrentAnimation == _oneShotClip;

        private bool HasClip(string state) =>
            _player != null && _clipMap.TryGetValue(state, out string? c) && !string.IsNullOrEmpty(c) && _player.HasAnimation(c);

        private void FireAudioForState(string state)
        {
            string? eventKey = state switch
            {
                StateAttack => SfxAttack,
                StateDeath => SfxDeath,
                _ => null,
            };
            if (eventKey == null)
                return;
            if (!EnableStateAudio || _modelRoot == null || !GodotObject.IsInstanceValid(_modelRoot))
                return;
            if (!_modelRoot.IsInsideTree() || !_modelRoot.IsVisibleInTree())
                return;

            AudioRegistry.Instance?.Play(eventKey, _modelRoot.GlobalPosition);
        }

        private static string ResolveState(bool isAlive, Vector3 velocity, bool isAttacking)
        {
            if (!isAlive)
                return StateDeath;
            if (isAttacking)
                return StateAttack;

            float speed = velocity.Length();
            if (speed >= SprintSpeedThreshold)
                return StateRun;
            if (speed >= WalkSpeedThreshold)
                return StateWalk;
            return StateIdle;
        }

        private void PlayState(string state)
        {
            if (_player == null)
                return;
            if (_player.GetAnimationList().Length == 0)
                return; // Model has an empty AnimationPlayer node with no embedded clips
            if (!_clipMap.TryGetValue(state, out string? clip) || string.IsNullOrEmpty(clip))
                return;
            // A paused Kevin player belongs to whoever paused it (frame stepping); never re-play or re-seek it.
            // A clip that stopped because it finished is not paused: replay it, or the hero freezes after one swing.
            if (IsKevinDriven && !_player.IsPlaying() && !string.IsNullOrEmpty(_player.AssignedAnimation) &&
                _player.AssignedAnimation != _finishedClip)
                return;
            if (state == StateAttack && (IsCombatMapped || _attackClips.Count > 1))
                clip = _attackClips[_attackIndex++ % _attackClips.Count];

            if (!_player.HasAnimation(clip))
            {
                // Check common KayKit / Kenney casing fallback before warning
                string? altClip = state switch
                {
                    StateIdle => _player.HasAnimation("Idle") ? "Idle" :
                                 _player.HasAnimation("Idle_A") ? "Idle_A" :
                                 _player.HasAnimation("Melee_Unarmed_Idle") ? "Melee_Unarmed_Idle" :
                                 _player.HasAnimation("idle") ? "idle" : null,
                    StateWalk => _player.HasAnimation("Walking_A") ? "Walking_A" :
                                 _player.HasAnimation("walk") ? "walk" : null,
                    StateRun => _player.HasAnimation("Running_A") ? "Running_A" :
                                _player.HasAnimation("sprint") ? "sprint" : null,
                    StateAttack => _player.HasAnimation("1H_Melee_Attack_Slice_Diagonal") ? "1H_Melee_Attack_Slice_Diagonal" :
                                   _player.HasAnimation("Melee_1H_Attack_Slice_Diagonal") ? "Melee_1H_Attack_Slice_Diagonal" :
                                   _player.HasAnimation("Melee_1H_Attack_Chop") ? "Melee_1H_Attack_Chop" :
                                   _player.HasAnimation("Throw") ? "Throw" :
                                   _player.HasAnimation("attack-melee-right") ? "attack-melee-right" : null,
                    StateDeath => _player.HasAnimation("Death_A") ? "Death_A" :
                                  _player.HasAnimation("die") ? "die" : null,
                    _ => null
                };

                if (altClip != null && clip == DefaultClipMap.GetValueOrDefault(state))
                {
                    clip = altClip;
                }
                else
                {
                    if (_warnedMissingClips.Add(clip))
                        GD.PushWarning($"AnimationController: clip '{clip}' (state={state}) not found on model; skipping.");
                    return;
                }
            }

            double blend = state switch
            {
                StateAttack => IsCombatMapped ? CombatAttackBlendSec : OneShotBlendSec,
                StateDeath or StateHit or StateReadyIn or StateReadyOut => OneShotBlendSec,
                _ => LoopBlendSec,
            };
            _finishedClip = "";
            _player.Play(clip, customBlend: blend, customSpeed: SpeedOf(clip));
            LastBlendSec = blend;
            CurrentClip = clip;
            _lastFootstepPhase = -1.0;
            if (state is StateAttack or StateHit or StateReadyIn or StateReadyOut)
                _oneShotClip = clip;
        }

        public bool IsLocomotionActive => _lastState == StateWalk || _lastState == StateRun;

        /// <summary>
        /// Returns the number of full locomotion strides (1 stride = Left + Right step) contained in a clip of
        /// <paramref name="clipLengthSec"/> seconds. Single-stride clips (~0.6s–1.1s) return 1; multi-stride
        /// Mixamo clips (e.g., 1.900s <c>mx_f_walk_start</c> = 2 strides, 2.600s <c>run</c>/<c>mx_f_run_jogging</c> = 3 strides)
        /// return 2 or 3 so that every visual footstep fires its own ground-contact strike.
        /// </summary>
        public static int ComputeStrideCount(double clipLengthSec, bool isRunning)
        {
            if (clipLengthSec <= 1.50)
                return 1;
            double nominal = isRunning ? RunNominalStrideLengthSec : WalkNominalStrideLengthSec;
            return Math.Max(1, (int)Math.Round(clipLengthSec / nominal));
        }

        public int CurrentStrideCount
        {
            get
            {
                if (_player == null || !GodotObject.IsInstanceValid(_player) || !_player.IsPlaying())
                    return 1;
                return ComputeStrideCount(_player.CurrentAnimationLength, _lastState == StateRun);
            }
        }

        public double CurrentNormalizedPhase
        {
            get
            {
                if (_player == null || !GodotObject.IsInstanceValid(_player) || !_player.IsPlaying())
                    return 0.0;
                double len = _player.CurrentAnimationLength;
                if (len <= 0.001)
                    return 0.0;
                int strideCount = ComputeStrideCount(len, _lastState == StateRun);
                double p = ((_player.CurrentAnimationPosition / len) * strideCount) % 1.0;
                return p < 0.0 ? p + 1.0 : p;
            }
        }

        public void ResetFootstepPhase()
        {
            _lastFootstepPhase = -1.0;
        }

        /// <summary>
        /// Polls the live <see cref="AnimationPlayer"/> per-stride normalized phase and returns <c>true</c>
        /// on the exact frame that either the left foot or right foot crosses its ground-contact
        /// phase during <see cref="StateWalk"/> or <see cref="StateRun"/>. Multi-stride clips (such as the
        /// 2.600s 3-stride run loop) fire 1 strike per visual footstep (6 strikes per 2.600s loop).
        /// </summary>
        public bool PollFootstepStrike(out bool isRightFoot, out bool isRunning)
        {
            isRightFoot = false;
            isRunning = _lastState == StateRun;
            if (!IsLocomotionActive || _player == null || !GodotObject.IsInstanceValid(_player) || !_player.IsPlaying())
            {
                _lastFootstepPhase = -1.0;
                return false;
            }

            double len = _player.CurrentAnimationLength;
            if (len <= 0.001)
                return false;

            int strideCount = ComputeStrideCount(len, isRunning);
            double curr = ((_player.CurrentAnimationPosition / len) * strideCount) % 1.0;
            if (curr < 0.0)
                curr += 1.0;

            if (_lastFootstepPhase < 0.0)
            {
                _lastFootstepPhase = curr;
                return false;
            }

            double prev = _lastFootstepPhase;
            _lastFootstepPhase = curr;

            return TryCrossFootstepPhase(prev, curr, isRunning, out isRightFoot);
        }

        public static bool TryCrossFootstepPhase(double prevStridePhase, double currStridePhase, bool isRunning, out bool isRightFoot)
        {
            isRightFoot = false;
            double leftPhase = isRunning ? RunLeftFootStrikePhase : WalkLeftFootStrikePhase;
            double rightPhase = isRunning ? RunRightFootStrikePhase : WalkRightFootStrikePhase;

            if (CrossedPhase(prevStridePhase, currStridePhase, leftPhase))
            {
                isRightFoot = false;
                return true;
            }
            if (CrossedPhase(prevStridePhase, currStridePhase, rightPhase))
            {
                isRightFoot = true;
                return true;
            }
            return false;
        }

        private static bool CrossedPhase(double prev, double curr, double target)
        {
            double delta = curr - prev;
            if (delta < 0.0)
                delta += 1.0;
            if (delta <= 1e-6 || delta > 0.45)
                return false;
            double dist = target - prev;
            if (dist < 0.0)
                dist += 1.0;
            return dist > 0.0 && dist <= delta;
        }

        private void ConfigureLoopModes()
        {
            SetLoopMode(StateIdle, Animation.LoopModeEnum.Linear);
            SetLoopMode(StateWalk, Animation.LoopModeEnum.Linear);
            SetLoopMode(StateRun, Animation.LoopModeEnum.Linear);
            SetLoopMode(StateAttack, Animation.LoopModeEnum.None);
            SetLoopMode(StateDeath, Animation.LoopModeEnum.None);
            SetLoopMode(StateCombatIdle, Animation.LoopModeEnum.Linear);
            SetLoopMode(StateBlock, Animation.LoopModeEnum.Linear);
            SetLoopMode(StateHit, Animation.LoopModeEnum.None);
            SetLoopMode(StateReadyIn, Animation.LoopModeEnum.None);
            SetLoopMode(StateReadyOut, Animation.LoopModeEnum.None);
            foreach (string c in _attackClips)
                SetRawClipLoop(c, Animation.LoopModeEnum.None);

            // Also ensure KayKit clip names loop if present on the player
            SetRawClipLoop("Idle", Animation.LoopModeEnum.Linear);
            SetRawClipLoop("Idle_A", Animation.LoopModeEnum.Linear);
            SetRawClipLoop("Melee_Unarmed_Idle", Animation.LoopModeEnum.Linear);
            SetRawClipLoop("Walking_A", Animation.LoopModeEnum.Linear);
            SetRawClipLoop("Running_A", Animation.LoopModeEnum.Linear);
        }

        private void SetLoopMode(string state, Animation.LoopModeEnum mode)
        {
            if (_player == null)
                return;
            if (!_clipMap.TryGetValue(state, out string? clip) || string.IsNullOrEmpty(clip))
                return;
            SetRawClipLoop(clip, mode);
        }

        private void SetRawClipLoop(string clip, Animation.LoopModeEnum mode)
        {
            if (_player == null || !_player.HasAnimation(clip))
                return;
            Animation? anim = _player.GetAnimation(clip);
            if (anim != null)
                anim.LoopMode = mode;
        }

        /// <summary>
        /// A pipeline clip name wins over the Kenney default (run before sprint, death before die)
        /// when the manifest did not map that state itself and the player has the pipeline clip.
        /// </summary>
        private Dictionary<string, string> PreferPipelineNames(
            Dictionary<string, string> map, IReadOnlyDictionary<string, string>? overrides)
        {
            if (_player == null)
                return map;
            foreach ((string state, string pipelineClip) in new[] { (StateRun, "run"), (StateDeath, "death") })
            {
                bool mapped = overrides != null && overrides.ContainsKey(state);
                if (!mapped && _player.HasAnimation(pipelineClip))
                    map[state] = pipelineClip;
            }
            return map;
        }

        private static Dictionary<string, string> MergeClipMap(IReadOnlyDictionary<string, string>? overrides)
        {
            var merged = new Dictionary<string, string>(DefaultClipMap);
            if (overrides != null)
            {
                foreach (KeyValuePair<string, string> kv in overrides)
                    merged[kv.Key] = kv.Value;
            }
            return merged;
        }

        private static AnimationPlayer? FindAnimationPlayer(Node node)
        {
            if (node is AnimationPlayer player)
                return player;
            foreach (Node child in node.GetChildren())
            {
                AnimationPlayer? found = FindAnimationPlayer(child);
                if (found != null)
                    return found;
            }
            return null;
        }

        private static Skeleton3D? FindSkeleton(Node node)
        {
            if (node is Skeleton3D skel)
                return skel;
            foreach (Node child in node.GetChildren())
            {
                Skeleton3D? found = FindSkeleton(child);
                if (found != null)
                    return found;
            }
            return null;
        }

        private void AttachUpperBodyDriver(Node3D modelRoot)
        {
            if (modelRoot.GetNodeOrNull("UpperBodyLayerDriver") != null)
                return;
            var driver = new UpperBodyLayerDriver(this)
            {
                Name = "UpperBodyLayerDriver",
                ProcessPriority = 100,
                ProcessPhysicsPriority = 100,
            };
            modelRoot.AddChild(driver);
        }

        /// <summary>
        /// Retained for API compatibility; locomotion and idle now play baked human preset clips
        /// (Idle_4, Walking_Woman, run_fast_9) directly from AnimationPlayer without procedural sine-wave overrides.
        /// </summary>
        public void ApplyRelaxedLocomotionPosture(double delta)
        {
            _ = delta;
        }
    }

    /// <summary>
    /// Wave 1B pilot: drives the modular elf MasterSkeleton from a hidden 56-bone SkeletonProfileHumanoid "SourceSkeleton"
    /// that plays the shared Kevin AnimationLibrary. Each mapped bone takes the source's skeleton-space rotation times a
    /// rest-only bind, Q_bind = W_src_rest^-1 * A * W_tgt_rest. On the 6 A-pose arm bones (upper arm, lower arm, hand
    /// per side) A swings the target rest bone direction onto the source rest bone direction (the hand leaf reuses its
    /// forearm's A), so arm directions, and therefore elbow bend, follow the source exactly. On the 16 other mapped
    /// bones A is identity: they keep their own rest and take only the source's world delta-from-rest, because swinging
    /// the elf's natural spine, leg and foot rests onto the profile's straight segments pitched the feet toes-up and
    /// warped the spine. Hips translation is the source's world delta scaled by the hips-height ratio; every other bone
    /// keeps its rest translation and unit scale, and prop slots keep their rest rotation. Bone rests are never written.
    /// </summary>
    public sealed partial class KevinProfileRetargetModifier : SkeletonModifier3D
    {
        public const string KevinResPath = "res://assets/characters/animations/kevin_f_basic_motions_2_6.res";
        public const string ModifierName = "KevinProfileRetargetModifier";
        public const string SourceSkeletonName = "SourceSkeleton";
        public const string SourcePlayerName = "SourceAnimationPlayer";

        public static readonly (string State, string Clip)[] StateClips =
        {
            (AnimationController.StateIdle, "Idle"), (AnimationController.StateWalk, "Walk"), (AnimationController.StateRun, "Run"),
        };
        public const string LibraryCombatIdle = "CombatIdle";
        /// <summary>States served by the 9-clip HumanoidAnimPack library; attack rotates through <see cref="LibraryAttackClips"/>.</summary>
        public static readonly (string State, string Clip)[] LibraryStateClips =
        {
            (AnimationController.StateIdle, "Idle"), (AnimationController.StateWalk, "Walk"), (AnimationController.StateRun, "Run"),
            (AnimationController.StateCombatIdle, LibraryCombatIdle), (AnimationController.StateAttack, "Attack_1H_1"),
            (AnimationController.StateHit, "Hit"), (AnimationController.StateDeath, "Death"),
        };
        public static readonly IReadOnlyList<string> LibraryAttackClips = new[] { "Attack_1H_1", "Attack_1H_2", "Attack_1H_3" };

        // (source profile bone, master bone, index of the mapped child that sets the bone direction; -1 = leaf, reuse the parent's swing).
        private static readonly (string Source, string Master, int Child)[] Pairs =
        {
            ("Hips", "Hips", 1), ("Spine", "Spine02", 2), ("Chest", "Spine01", 3), ("UpperChest", "Spine", 4), ("Neck", "neck", 5), ("Head", "Head", -1),
            ("LeftShoulder", "LeftShoulder", 7), ("LeftUpperArm", "LeftArm", 8), ("LeftLowerArm", "LeftForeArm", 9), ("LeftHand", "LeftHand", -1),
            ("RightShoulder", "RightShoulder", 11), ("RightUpperArm", "RightArm", 12), ("RightLowerArm", "RightForeArm", 13), ("RightHand", "RightHand", -1),
            ("LeftUpperLeg", "LeftUpLeg", 15), ("LeftLowerLeg", "LeftLeg", 16), ("LeftFoot", "LeftFoot", 17), ("LeftToes", "LeftToeBase", -1),
            ("RightUpperLeg", "RightUpLeg", 19), ("RightLowerLeg", "RightLeg", 20), ("RightFoot", "RightFoot", 21), ("RightToes", "RightToeBase", -1),
        };
        private static readonly int[] LeafParent = BuildLeafParents();
        private static readonly string[] PropSlotBones = { "handslot.l", "handslot.r", "prop_weapon_r", "prop_shield_l" };
        private static readonly string[] SwingBones = { "LeftUpperArm", "LeftLowerArm", "RightUpperArm", "RightLowerArm" };

        // Read by RetargetContractVerify, which exports and checks humanoid_retarget_v1.contract.json.
        internal static IReadOnlyList<(string Source, string Master, int Child)> ContractPairs => Pairs;
        internal static IReadOnlyList<int> ContractLeafParents => LeafParent;
        internal static IReadOnlyList<string> ContractPropSlotBones => PropSlotBones;
        internal static IReadOnlyList<string> ContractSwingBones => SwingBones;

        private sealed record OmittedChannels(int[] Pos, int[] Rot, int[] Scale);

        private readonly Skeleton3D? _source;
        private readonly AnimationPlayer? _player;
        private readonly Dictionary<Animation, OmittedChannels> _omittedCache = new();
        private readonly int[] _src = new int[Pairs.Length], _tgt = new int[Pairs.Length];
        private readonly Quaternion[] _bind = new Quaternion[Pairs.Length];
        private int[] _order = Array.Empty<int>();
        private int[] _pairOf = Array.Empty<int>();
        private bool[] _isProp = Array.Empty<bool>();
        private Transform3D[] _global = Array.Empty<Transform3D>();
        private Basis _srcToMaster = Basis.Identity;
        private Quaternion _srcToMasterRot = Quaternion.Identity;
        private float _hipsScale = 1f;
        private bool _bound;

        public KevinProfileRetargetModifier() { }

        private KevinProfileRetargetModifier(Skeleton3D source, AnimationPlayer player)
        {
            _source = source;
            _player = player;
            Name = ModifierName;
            Influence = 1.0f;
        }

        /// <summary>The 22 contract pairs (source profile bone -> master bone), read by the frozen candidate verifier.</summary>
        public IReadOnlyDictionary<string, string> SourceProfileToMaster { get; } = BuildMap();

        /// <summary>Only the modular elf base with every mapped bone and prop slot, and only when the shared .res ships.</summary>
        public static bool ShouldDrive(Node3D modelRoot, Skeleton3D skeleton)
        {
            if (!ResourceLoader.Exists(KevinResPath))
                return false;
            foreach ((_, string master, _) in Pairs)
            {
                if (skeleton.FindBone(master) < 0)
                    return false;
            }
            foreach (string slot in PropSlotBones)
            {
                if (skeleton.FindBone(slot) < 0)
                    return false;
            }
            if (modelRoot.SceneFilePath == AtlasWorld.Client.UI.Widgets.WardrobeModal.PilotBaseScenePath)
                return true;
            foreach (string region in ModularAvatarAssembler.BodyRegionMeshNames)
            {
                if (skeleton.FindChild(region, true, false) == null)
                    return false;
            }
            return true;
        }

        /// <summary>Adds SourceSkeleton, SourceAnimationPlayer (after the master, under the model root) and the modifier; returns the player.</summary>
        public static AnimationPlayer Attach(Node3D modelRoot, Skeleton3D master)
        {
            if (modelRoot.GetNodeOrNull<AnimationPlayer>(SourcePlayerName) is { } existing && master.GetNodeOrNull(ModifierName) != null)
                return existing;

            var source = new Skeleton3D { Name = SourceSkeletonName, Visible = false };
            var profile = new SkeletonProfileHumanoid();
            for (int i = 0; i < profile.BoneSize; i++)
                source.AddBone(profile.GetBoneName(i));
            for (int i = 0; i < profile.BoneSize; i++)
            {
                StringName parent = profile.GetBoneParent(i);
                if (!string.IsNullOrEmpty(parent))
                    source.SetBoneParent(i, source.FindBone(parent));
                source.SetBoneRest(i, profile.GetReferencePose(i));
            }
            source.ResetBonePoses();
            Transform3D masterInRoot = RelativeTo(modelRoot, master);
            source.Transform = new Transform3D(masterInRoot.Basis.Orthonormalized(), masterInRoot.Origin);
            source.Scale = Vector3.One;
            int srcHips = source.FindBone("Hips");
            source.MotionScale = source.GetBoneGlobalRest(srcHips).Origin.Y;
            modelRoot.AddChild(source);

            var player = new AnimationPlayer { Name = SourcePlayerName };
            modelRoot.AddChild(player);
            player.RootNode = "..";
            // The old 3-clip .res is only the explicit fallback when HumanoidAnimPack refused its library (one error line).
            player.AddAnimationLibrary("", HumanoidAnimPack.Shared() ?? GD.Load<AnimationLibrary>(KevinResPath));

            var modifier = new KevinProfileRetargetModifier(source, player);
            master.AddChild(modifier);
            modifier.Bind(master, masterInRoot);
            return player;
        }

        private void Bind(Skeleton3D master, Transform3D masterInRoot)
        {
            Skeleton3D source = _source!;
            int n = master.GetBoneCount();
            _pairOf = new int[n];
            _isProp = new bool[n];
            _global = new Transform3D[n];
            Array.Fill(_pairOf, -1);
            for (int i = 0; i < Pairs.Length; i++)
            {
                _src[i] = source.FindBone(Pairs[i].Source);
                _tgt[i] = master.FindBone(Pairs[i].Master);
                _pairOf[_tgt[i]] = i;
            }
            foreach (string slot in PropSlotBones)
                _isProp[master.FindBone(slot)] = true;
            _order = ParentFirstOrder(master);

            Transform3D sourceInMaster = masterInRoot.AffineInverse() * source.Transform;
            _srcToMaster = sourceInMaster.Basis;
            _srcToMasterRot = _srcToMaster.Orthonormalized().GetRotationQuaternion();
            int srcHips = _src[0], tgtHips = _tgt[0];
            float srcHipsY = (masterInRoot.Basis * (_srcToMaster * source.GetBoneGlobalRest(srcHips).Origin)).Y;
            float tgtHipsY = (masterInRoot.Basis * master.GetBoneGlobalRest(tgtHips).Origin).Y;
            _hipsScale = Mathf.Abs(srcHipsY) > 1e-6f ? tgtHipsY / srcHipsY : 1f;

            var swing = new Quaternion[Pairs.Length];
            Array.Fill(swing, Quaternion.Identity);
            for (int i = 0; i < Pairs.Length; i++)
            {
                int c = Pairs[i].Child;
                if (c < 0 || Array.IndexOf(SwingBones, Pairs[i].Source) < 0)
                    continue;
                Vector3 ds = _srcToMasterRot * (source.GetBoneGlobalRest(_src[c]).Origin - source.GetBoneGlobalRest(_src[i]).Origin);
                Vector3 dt = master.GetBoneGlobalRest(_tgt[c]).Origin - master.GetBoneGlobalRest(_tgt[i]).Origin;
                swing[i] = Arc(dt.Normalized(), ds.Normalized());
            }
            for (int i = 0; i < Pairs.Length; i++)
            {
                if (Pairs[i].Child < 0)
                    swing[i] = swing[LeafParent[i]];
                Quaternion srcRest = _srcToMasterRot * source.GetBoneGlobalRest(_src[i]).Basis.GetRotationQuaternion();
                Quaternion tgtRest = master.GetBoneGlobalRest(_tgt[i]).Basis.GetRotationQuaternion();
                _bind[i] = (srcRest.Inverse() * swing[i] * tgtRest).Normalized();
            }
            _bound = true;
        }

        private void ResetOmittedChannels(Skeleton3D source)
        {
            if (_player == null || !IsInstanceValid(_player))
                return;
            string clip = _player.CurrentAnimation;
            if (string.IsNullOrEmpty(clip))
                clip = _player.AssignedAnimation;
            if (string.IsNullOrEmpty(clip) || !_player.HasAnimation(clip))
                return;
            Animation anim = _player.GetAnimation(clip);
            if (!_omittedCache.TryGetValue(anim, out OmittedChannels? omitted))
            {
                var pos = new HashSet<int>();
                var rot = new HashSet<int>();
                var scale = new HashSet<int>();
                for (int t = 0; t < anim.GetTrackCount(); t++)
                {
                    if (!anim.TrackIsEnabled(t) || anim.TrackGetKeyCount(t) == 0)
                        continue;
                    Animation.TrackType type = anim.TrackGetType(t);
                    if (type is not (Animation.TrackType.Position3D or Animation.TrackType.Rotation3D or Animation.TrackType.Scale3D))
                        continue;
                    NodePath p = anim.TrackGetPath(t);
                    if (p.GetSubNameCount() == 0)
                        continue;
                    if (p.GetNameCount() > 0 && p.GetName(p.GetNameCount() - 1) != SourceSkeletonName)
                        continue;
                    int b = source.FindBone(p.GetSubName(0));
                    if (b < 0)
                        continue;
                    if (type == Animation.TrackType.Position3D) pos.Add(b);
                    else if (type == Animation.TrackType.Rotation3D) rot.Add(b);
                    else scale.Add(b);
                }
                var oPos = new List<int>();
                var oRot = new List<int>();
                var oScale = new List<int>();
                int count = source.GetBoneCount();
                for (int b = 0; b < count; b++)
                {
                    if (!pos.Contains(b)) oPos.Add(b);
                    if (!rot.Contains(b)) oRot.Add(b);
                    if (!scale.Contains(b)) oScale.Add(b);
                }
                omitted = new OmittedChannels(oPos.ToArray(), oRot.ToArray(), oScale.ToArray());
                _omittedCache[anim] = omitted;
            }
            foreach (int b in omitted.Pos)
                source.SetBonePosePosition(b, source.GetBoneRest(b).Origin);
            foreach (int b in omitted.Rot)
                source.SetBonePoseRotation(b, source.GetBoneRest(b).Basis.GetRotationQuaternion());
            foreach (int b in omitted.Scale)
                source.SetBonePoseScale(b, source.GetBoneRest(b).Basis.Scale);
        }

        public override void _ProcessModificationWithDelta(double delta)
        {
            Skeleton3D? master = GetSkeleton();
            if (!_bound || master == null || _source == null || !IsInstanceValid(_source))
                return;
            Skeleton3D source = _source;
            ResetOmittedChannels(source);
            int srcHips = _src[0];
            Vector3 hipsDelta = _srcToMaster * (source.GetBoneGlobalPose(srcHips).Origin - source.GetBoneGlobalRest(srcHips).Origin) * _hipsScale;
            foreach (int b in _order)
            {
                int parent = master.GetBoneParent(b);
                Transform3D parentGlobal = parent < 0 ? Transform3D.Identity : _global[parent];
                Transform3D rest = master.GetBoneRest(b);
                int i = _pairOf[b];
                Quaternion rot;
                Vector3 pos = rest.Origin;
                if (i >= 0)
                {
                    Quaternion want = _srcToMasterRot * source.GetBoneGlobalPose(_src[i]).Basis.GetRotationQuaternion() * _bind[i];
                    rot = (parentGlobal.Basis.GetRotationQuaternion().Inverse() * want).Normalized();
                    if (i == 0)
                        pos = parentGlobal.AffineInverse() * (master.GetBoneGlobalRest(b).Origin + hipsDelta);
                }
                else
                {
                    rot = _isProp[b] ? rest.Basis.GetRotationQuaternion() : master.GetBonePoseRotation(b);
                }
                master.SetBonePosePosition(b, pos);
                master.SetBonePoseRotation(b, rot);
                master.SetBonePoseScale(b, Vector3.One);
                _global[b] = parentGlobal * new Transform3D(new Basis(rot), pos);
            }
        }

        private static Quaternion Arc(Vector3 from, Vector3 to)
        {
            float d = from.Dot(to);
            if (d > 1f - 1e-7f)
                return Quaternion.Identity;
            if (d < -1f + 1e-7f)
            {
                Vector3 axis = from.Cross(Vector3.Right).LengthSquared() > 1e-6f ? from.Cross(Vector3.Right) : from.Cross(Vector3.Up);
                return new Quaternion(axis.Normalized(), Mathf.Pi);
            }
            return new Quaternion(from, to);
        }

        private static Transform3D RelativeTo(Node3D ancestor, Node3D node)
        {
            Transform3D t = Transform3D.Identity;
            for (Node? n = node; n != null && n != ancestor; n = n.GetParent())
            {
                if (n is Node3D n3)
                    t = n3.Transform * t;
            }
            return t;
        }

        private static int[] ParentFirstOrder(Skeleton3D skel)
        {
            var order = new List<int>(skel.GetBoneCount());
            var stack = new Stack<int>(skel.GetParentlessBones());
            while (stack.Count > 0)
            {
                int b = stack.Pop();
                order.Add(b);
                foreach (int c in skel.GetBoneChildren(b))
                    stack.Push(c);
            }
            return order.ToArray();
        }

        private static int[] BuildLeafParents()
        {
            var parents = new int[Pairs.Length];
            for (int i = 0; i < Pairs.Length; i++)
                parents[i] = Array.FindIndex(Pairs, p => p.Child == i);
            return parents;
        }

        private static Dictionary<string, string> BuildMap()
        {
            var map = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach ((string s, string m, _) in Pairs)
                map[s] = m;
            return map;
        }
    }
}
