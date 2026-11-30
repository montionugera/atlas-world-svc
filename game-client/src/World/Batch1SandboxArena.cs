using System;
using System.Collections.Generic;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// F-272 interactive Batch-1 Monster Arena inside Playtest Sandbox.
    /// Spawns all 20 verified Batch-1 5-tier mobs (Goblinoid, Wolf/Time Shard, Golem, Sporecap)
    /// in 4 family rows at true 1m = 1u scale on Maro Bell's unobstructed East Meadow so players
    /// can walk up, inspect scale/animations, and combat-test counter-attacks, attack_sweep rotation,
    /// death clips, and auto-respawn directly in Godot 4.7 Forward+.
    /// </summary>
    public sealed class Batch1SandboxArena
    {
        public sealed record FamilyDef(
            string Name,
            string ShortLabel,
            (string Key, string Tier, string Label, long Hp)[] Tiers,
            float TierSpacing = TierSpacingX,
            float RowDepthPad = 0.0f);

        public static readonly FamilyDef[] Families =
        {
            new("F1 Goblinoid", "Goblinoid", new[]
            {
                ("mob:hobgoblin_mvp", "MVP", "Hobgoblin Warlord", 6000L),
                ("mob:hobgoblin_raid", "Raid", "Hobgoblin Captain", 4200L),
                ("mob:goblin_elite", "Elite", "Goblin Ravager", 2600L),
                ("mob:goblin_normal", "Normal", "Goblin Raider", 1600L),
                ("mob:goblin_minion", "Minion", "Goblin Scout", 900L),
            }),
            new("F2 Wolf / Time Shard", "Wolf", new[]
            {
                ("mob:time_shard_wolf_mvp", "MVP", "Time Shard Alpha", 6000L),
                ("mob:time_shard_wolf_raid", "Raid", "Time Shard Packlord", 4200L),
                ("mob:frost_wolf_elite", "Elite", "Frost Wolf Stalker", 2600L),
                ("mob:frost_wolf_normal", "Normal", "Frost Wolf Hunter", 1600L),
                ("mob:frost_wolf_minion", "Minion", "Frost Wolf Pup", 900L),
            }),
            new("F3 Golem", "Golem", new[]
            {
                ("mob:crystal_golem_mvp", "MVP", "Crystal Golem Colossus", 7500L),
                ("mob:crystal_golem_raid", "Raid", "Crystal Golem Warden", 5200L),
                ("mob:crystal_golem_elite", "Elite", "Crystal Golem Breaker", 3200L),
                ("mob:moss_stone_golem_normal", "Normal", "Moss Stone Golem", 2000L),
                ("mob:moss_stone_golem_minion", "Minion", "Moss Stone Pebble", 1100L),
            }),
            new("F4 Sporecap", "Sporecap", new[]
            {
                ("mob:sporecap_mvp", "MVP", "Sporecap Sovereign", 5500L),
                ("mob:sporecap_raid", "Raid", "Sporecap Matriarch", 3800L),
                ("mob:sporecap_elite", "Elite", "Sporecap Bouncer", 2400L),
                ("mob:sporecap_normal", "Normal", "Sporecap Forager", 1400L),
                ("mob:sporecap_minion", "Minion", "Sporecap Sprout", 800L),
            }),
            new("F5 Rift Dragon", "Dragon", new[]
            {
                ("mob:rift_dragon_mvp", "MVP", "Rift Wyvern Sovereign", 9000L),
                ("mob:rift_dragon_raid", "Raid", "Magma Wyvern Tyrant", 6400L),
                ("mob:rift_dragon_elite", "Elite", "Sapphire Drake", 3800L),
                ("mob:rift_dragon_normal", "Normal", "Canopy Wyvern", 2200L),
                ("mob:rift_dragon_minion", "Minion", "Sand Drake Whelp", 1200L),
            }, TierSpacing: 9.0f, RowDepthPad: 3.0f),
            new("F6 River Croc", "Croc", new[]
            {
                ("mob:river_croc_mvp", "MVP", "Abyssal River Leviathan", 7200L),
                ("mob:river_croc_raid", "Raid", "Cinderjaw Croc", 5000L),
                ("mob:river_croc_elite", "Elite", "Jade Marsh Snapper", 3000L),
                ("mob:river_croc_normal", "Normal", "River Croc", 1800L),
                ("mob:river_croc_minion", "Minion", "Mud Hatchling", 1000L),
            }, TierSpacing: 3.8f, RowDepthPad: 0.8f),
            new("F7 Sky Hawk", "Hawk", new[]
            {
                ("mob:sky_hawk_mvp", "MVP", "Solar Phoenix Roc", 6800L),
                ("mob:sky_hawk_raid", "Raid", "Stormcrest Falcon", 4600L),
                ("mob:sky_hawk_elite", "Elite", "Jade Wind Hawk", 2800L),
                ("mob:sky_hawk_normal", "Normal", "Sky Hawk", 1600L),
                ("mob:sky_hawk_minion", "Minion", "Fledgling Kestrel", 900L),
            }, TierSpacing: 3.8f),
            new("F8 Stoneback Turtle", "Turtle", new[]
            {
                ("mob:stoneback_turtle_mvp", "MVP", "Glacier Bastion Tortoise", 8400L),
                ("mob:stoneback_turtle_raid", "Raid", "Magma Spire Tortoise", 5800L),
                ("mob:stoneback_turtle_elite", "Elite", "Emerald Mossback", 3400L),
                ("mob:stoneback_turtle_normal", "Normal", "Stoneback Turtle", 2100L),
                ("mob:stoneback_turtle_minion", "Minion", "Pebble Hatchling", 1100L),
            }, TierSpacing: 3.4f),
        };

        public sealed class MobTarget
        {
            public string AssetKey = "";
            public string FamilyName = "";
            public int FamilyIndex;
            public string Tier = "";
            public string Name = "";
            public long CurrentHp;
            public long MaxHp;
            public float MeshTopY;
            public float HitRadius;
            public Node3D Root = null!;
            public AnimationController? Anim;
            public AnimationPlayer? Player;
            public MeshInstance3D? HpFillBar;
            public Label3D? HpLabel;
            public float BaseScale = 1.0f;
            public float AttackTimer;
            public bool IsDead;
            public float RespawnTimer;
            public MobDeathDissolve DeathDissolve = new();
        }

        public const float MaroArenaOriginX = 63.0f;
        public const float MaroArenaFrontRowZ = -10.0f;
        public const float TierSpacingX = 3.2f;
        public const float FamilySpacingZ = 4.8f;
        public const float RespawnDelaySec = 2.85f;

        private readonly List<MobTarget> _mobs = new();
        private Node3D? _arenaRoot;
        private int _activeFamilyIndex = 0;
        private string _activeMapId = "maro-bell";

        public IReadOnlyList<MobTarget> Mobs => _mobs;
        public int ActiveFamilyIndex => _activeFamilyIndex;
        public string ActiveFamilyName => Families[_activeFamilyIndex].Name;
        public string ActiveFamilyShortLabel => Families[_activeFamilyIndex].ShortLabel;

        public static float GetRowZ(string mapId, int familyIndex)
        {
            float frontZ = mapId == "maro-bell" ? MaroArenaFrontRowZ : -10.0f;
            float z = frontZ;
            int clamped = Math.Clamp(familyIndex, 0, Families.Length - 1);
            for (int i = 0; i < clamped; i++)
                z -= FamilySpacingZ + Families[i].RowDepthPad + Families[i + 1].RowDepthPad;
            return z;
        }

        public void Spawn(Node host, UnifiedMapDocument mapDoc)
        {
            _mobs.Clear();
            if (_arenaRoot != null && GodotObject.IsInstanceValid(_arenaRoot))
            {
                _arenaRoot.GetParent()?.RemoveChild(_arenaRoot);
                _arenaRoot.QueueFree();
            }

            _activeMapId = mapDoc.MapId;
            _activeFamilyIndex = 0;
            _arenaRoot = new Node3D { Name = "Batch1MonsterArena" };
            host.AddChild(_arenaRoot);

            float originX = _activeMapId == "maro-bell" ? MaroArenaOriginX : 18.0f;

            for (int fIdx = 0; fIdx < Families.Length; fIdx++)
            {
                FamilyDef fam = Families[fIdx];
                float rowZ = GetRowZ(_activeMapId, fIdx);

                for (int tIdx = 0; tIdx < fam.Tiers.Length; tIdx++)
                {
                    var spec = fam.Tiers[tIdx];
                    float x = originX + ((tIdx - 2) * fam.TierSpacing);
                    float y = TerrainElevation.SampleHeight(x, rowZ, mapDoc, 0f);

                    Node3D? model = null;
                    if (AssetRegistry.Instance != null)
                    {
                        PackedScene scene = AssetRegistry.Instance.Resolve(spec.Key, out _);
                        Node raw = scene.Instantiate();
                        if (raw is Node3D n3d)
                            model = n3d;
                        else
                            raw.QueueFree();
                    }
                    model ??= new Node3D();

                    var holder = new Node3D
                    {
                        Name = $"Batch1_{spec.Key.Replace(':', '_')}",
                        Position = new Vector3(x, y, rowZ),
                        Rotation = new Vector3(0f, Mathf.Pi, 0f),
                        Scale = Vector3.One,
                    };
                    _arenaRoot.AddChild(holder);
                    holder.AddChild(model);

                    EntityView.ApplyAnimeToonShading(model, EntityKind.Mob);

                    (float topY, float hitRadius) = MeasureMeshBounds(model, holder);
                    float shadowRadius = Mathf.Clamp(topY * 0.36f, 0.30f, 0.85f);
                    holder.AddChild(new MeshInstance3D
                    {
                        Name = "DropShadow",
                        Mesh = new CylinderMesh
                        {
                            TopRadius = shadowRadius,
                            BottomRadius = shadowRadius,
                            Height = 0.02f,
                            RadialSegments = 16,
                        },
                        Position = new Vector3(0f, 0.015f, 0f),
                        MaterialOverride = new StandardMaterial3D
                        {
                            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                            AlbedoColor = new Color(0.05f, 0.09f, 0.07f, 0.38f),
                        },
                    });

                    var overrides = AssetRegistry.Instance?.ResolveAnimOverrides(spec.Key);
                    var variants = AssetRegistry.Instance?.ResolveAnimVariants(spec.Key);
                    var anim = new AnimationController(model, overrides, variants);
                    anim.Update(isAlive: true, velocity: Vector3.Zero);
                    AnimationPlayer? player = FindFirst<AnimationPlayer>(model);

                    float barY = topY + 0.16f;
                    float labelY = topY + 0.44f;
                    var nameLabel = new Label3D
                    {
                        Name = "OverheadNameplate",
                        Text = $"[{spec.Tier}] {spec.Label}\n{spec.Hp:N0} / {spec.Hp:N0} HP",
                        PixelSize = 0.0052f,
                        FontSize = 20,
                        OutlineSize = 6,
                        Modulate = TierColor(spec.Tier),
                        OutlineModulate = new Color(0.04f, 0.05f, 0.09f, 0.96f),
                        Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                        Position = new Vector3(0f, labelY, 0f),
                        VisibilityRangeEnd = 28.0f,
                        VisibilityRangeEndMargin = 3.0f,
                        VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
                    };
                    holder.AddChild(nameLabel);

                    float barW = spec.Tier is "MVP" or "Raid" ? 0.96f : 0.72f;
                    var hpBg = new MeshInstance3D
                    {
                        Name = "OverheadHpBg",
                        Mesh = new BoxMesh { Size = new Vector3(barW + 0.04f, 0.058f, 0.02f) },
                        Position = new Vector3(0f, barY, 0f),
                        MaterialOverride = new StandardMaterial3D
                        {
                            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                            BillboardKeepScale = true,
                            AlbedoColor = new Color(0.08f, 0.09f, 0.14f, 0.90f),
                        },
                    };
                    holder.AddChild(hpBg);

                    var hpFill = new MeshInstance3D
                    {
                        Name = "OverheadHpFill",
                        Mesh = new BoxMesh { Size = new Vector3(barW, 0.042f, 0.025f) },
                        Position = new Vector3(0f, barY, 0.008f),
                        MaterialOverride = new StandardMaterial3D
                        {
                            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                            BillboardMode = BaseMaterial3D.BillboardModeEnum.Enabled,
                            BillboardKeepScale = true,
                            AlbedoColor = new Color(0.94f, 0.24f, 0.24f, 1.0f),
                        },
                    };
                    holder.AddChild(hpFill);

                    _mobs.Add(new MobTarget
                    {
                        AssetKey = spec.Key,
                        FamilyName = fam.Name,
                        FamilyIndex = fIdx,
                        Tier = spec.Tier,
                        Name = $"[{spec.Tier}] {spec.Label}",
                        CurrentHp = spec.Hp,
                        MaxHp = spec.Hp,
                        MeshTopY = topY,
                        HitRadius = hitRadius,
                        Root = holder,
                        Anim = anim,
                        Player = player,
                        HpFillBar = hpFill,
                        HpLabel = nameLabel,
                        BaseScale = 1.0f,
                    });
                }
            }
        }

        public (float X, float Z, float Yaw, string Label) SetActiveFamily(int familyIndex)
        {
            _activeFamilyIndex = ((familyIndex % Families.Length) + Families.Length) % Families.Length;
            float originX = _activeMapId == "maro-bell" ? MaroArenaOriginX : 18.0f;
            float rowZ = GetRowZ(_activeMapId, _activeFamilyIndex);
            float viewOffsetZ = Families[_activeFamilyIndex].RowDepthPad > 1.5f ? 5.2f : 2.6f;
            return (originX, rowZ + viewOffsetZ, Mathf.Pi, Families[_activeFamilyIndex].Name);
        }

        public MobTarget? FindNearestInRange(Vector3 playerPos, float maxRange)
        {
            MobTarget? best = null;
            float bestEffDist = float.MaxValue;
            foreach (MobTarget mob in _mobs)
            {
                if (mob.IsDead || !GodotObject.IsInstanceValid(mob.Root))
                    continue;
                float centerDist = mob.Root.Position.DistanceTo(playerPos);
                float edgeDist = MathF.Max(0f, centerDist - mob.HitRadius);
                if (edgeDist <= maxRange && edgeDist < bestEffDist)
                {
                    bestEffDist = edgeDist;
                    best = mob;
                }
            }
            return best;
        }

        public string ApplyHit(MobTarget mob, long dmg, Node host)
        {
            if (mob.IsDead)
                return $"{mob.Name} is respawning";

            mob.CurrentHp = Math.Max(0, mob.CurrentHp - dmg);
            UpdateMobHpVisuals(mob);

            if (GodotObject.IsInstanceValid(mob.Root) && mob.Root.IsInsideTree())
            {
                var tween = mob.Root.CreateTween();
                tween.TweenProperty(mob.Root, "scale", Vector3.One * (mob.BaseScale * 1.12f), 0.06);
                tween.TweenProperty(mob.Root, "scale", Vector3.One * mob.BaseScale, 0.11);
            }

            if (mob.CurrentHp == 0)
            {
                mob.IsDead = true;
                mob.AttackTimer = 0f;
                mob.RespawnTimer = RespawnDelaySec;
                mob.Anim?.Update(isAlive: false, velocity: Vector3.Zero, isAttacking: false);
                double deathLen = (mob.Player != null && mob.Player.HasAnimation("death"))
                    ? mob.Player.GetAnimation("death").Length
                    : 1.45;
                float dissolveDelay = Mathf.Clamp((float)deathLen * 0.65f, 0.70f, 1.15f);
                mob.DeathDissolve.Start(mob.Root, dissolveDelay, MobDeathDissolve.DefaultDissolveDurationSec, mob.MeshTopY);
                return $"Defeated {mob.Name}! Playing death collapse + dissolve (respawn in {RespawnDelaySec:F1}s)";
            }

            string clip = TriggerAttack(mob);
            return $"Hit {mob.Name} for {dmg:N0} dmg! Counter: {clip} (HP {mob.CurrentHp:N0}/{mob.MaxHp:N0})";
        }

        public string TriggerAttack(MobTarget mob)
        {
            if (mob.IsDead || mob.Anim == null)
                return "";
            // Force a clean false->true edge so multi-attack bosses/elites rotate attack <-> attack_sweep.
            mob.Anim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
            mob.Anim.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: true);
            string clip = mob.Anim.CurrentClip;
            double len = (mob.Player != null && !string.IsNullOrEmpty(clip) && mob.Player.HasAnimation(clip))
                ? mob.Player.GetAnimation(clip).Length
                : 0.95;
            mob.AttackTimer = Math.Max(0.45f, (float)len + 0.08f);
            return clip;
        }

        public int TriggerFamilyRowAttack(int familyIndex)
        {
            int idx = ((familyIndex % Families.Length) + Families.Length) % Families.Length;
            int triggered = 0;
            foreach (MobTarget mob in _mobs)
            {
                if (mob.FamilyIndex == idx && !mob.IsDead)
                {
                    TriggerAttack(mob);
                    triggered++;
                }
            }
            return triggered;
        }

        public void Step(float dt)
        {
            if (dt <= 0f)
                return;
            foreach (MobTarget mob in _mobs)
            {
                if (mob.IsDead)
                {
                    mob.DeathDissolve.Step(dt);
                    mob.RespawnTimer -= dt;
                    if (mob.RespawnTimer <= 0f)
                    {
                        mob.DeathDissolve.Reset();
                        mob.IsDead = false;
                        mob.RespawnTimer = 0f;
                        mob.CurrentHp = mob.MaxHp;
                        UpdateMobHpVisuals(mob);
                        mob.Anim?.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                    }
                    continue;
                }

                if (mob.AttackTimer > 0f)
                {
                    mob.AttackTimer -= dt;
                    if (mob.AttackTimer <= 0f)
                    {
                        mob.AttackTimer = 0f;
                        mob.Anim?.Update(isAlive: true, velocity: Vector3.Zero, isAttacking: false);
                    }
                }
            }
        }

        private static void UpdateMobHpVisuals(MobTarget mob)
        {
            if (mob.HpLabel != null)
            {
                string status = mob.CurrentHp == 0 ? "DEFEATED (respawning…)" : $"{mob.CurrentHp:N0} / {mob.MaxHp:N0} HP";
                mob.HpLabel.Text = $"{mob.Name}\n{status}";
            }
            if (mob.HpFillBar != null)
            {
                float frac = mob.CurrentHp == 0 ? 0.001f : Mathf.Clamp((float)mob.CurrentHp / mob.MaxHp, 0.02f, 1.0f);
                mob.HpFillBar.Scale = new Vector3(frac, 1f, 1f);
            }
        }

        private static (float TopY, float HitRadius) MeasureMeshBounds(Node modelRoot, Node3D holder)
        {
            float baseY = holder.GlobalPosition.Y;
            float maxY = 0f;
            float maxSpanXZ = 0f;
            foreach (Node n in modelRoot.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is MeshInstance3D mi && mi.Mesh != null)
                {
                    Aabb worldBox = mi.GlobalTransform * mi.GetAabb();
                    maxY = Mathf.Max(maxY, worldBox.End.Y - baseY);
                    maxSpanXZ = Mathf.Max(maxSpanXZ, Mathf.Max(worldBox.Size.X, worldBox.Size.Z));
                }
            }
            float topY = Mathf.Clamp(maxY > 0.10f ? maxY : 1.20f, 0.45f, 3.20f);
            float hitRadius = Mathf.Clamp(maxSpanXZ * 0.45f, 0.35f, 3.60f);
            return (topY, hitRadius);
        }

        private static Color TierColor(string tier) => tier switch
        {
            "MVP" => new Color(1.00f, 0.84f, 0.28f, 1.0f),
            "Raid" => new Color(0.84f, 0.68f, 1.00f, 1.0f),
            "Elite" => new Color(0.55f, 0.88f, 1.00f, 1.0f),
            "Normal" => new Color(1.00f, 0.94f, 0.78f, 1.0f),
            _ => new Color(0.76f, 0.95f, 0.78f, 1.0f),
        };

        private static T? FindFirst<T>(Node node) where T : Node
        {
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
