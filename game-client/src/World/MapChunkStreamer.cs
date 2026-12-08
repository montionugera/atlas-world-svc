using System;
using System.Collections.Generic;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// On-Demand Spatial Chunk Streamer + GPU Hardware Instancer (<see cref="MultiMeshInstance3D"/>)
    /// + Multi-Floor 3D Structure Assembler (Watchtowers &amp; Walk-In Crystal Caves)
    /// + Stage 4 Declarative <c>ground_id</c> Two-Tier Scatter Engine
    /// for massive 3D maps (1000x1000 up to 100M+ total world objects).
    ///
    /// Scaling &amp; Safety Architecture:
    /// 1. Spatial Chunk Partitioning: Partitions authored hero props and 3D multi-floor structures into 24m x 24m chunks
    ///    and only keeps chunks within <see cref="ActiveChunkRadius"/> resident in the SceneTree.
    /// 2. Declarative <c>ground_id</c> Scatter: Evaluates <see cref="UnifiedMapDocument.ResolveGroundIdAt"/> on a two-tier
    ///    deterministic chunk grid (Tier A 16x16 MultiMesh ground cover + Tier B 6x6 LOS-fading canopy trees/boulders)
    ///    driven by <c>groundPalettes[groundId].scatter</c> weights (<c>grass: 0.30, bush: 0.05, canopy_tree: 0.04</c>)
    ///    with zero hardcoded (x, y, z) coordinates stored in JSON.
    /// 3. Safe Multi-Floor 3D Structures (<see cref="UnifiedMapStructureVolume"/>): Spawns 2-Story Watchtowers
    ///    (with walkable ground chamber, wide exterior East stair ramp, and +3.2m upper battlement deck) and
    ///    Walk-In Crystal Caves (with South portal archway, glowing crystal interior, and automatic roof + wall cutaway
    ///    via <see cref="SmartCameraOccluder.RegisterRoofOrCeilingCanopy"/>).
    /// 4. Smart LOS Occluder Registration: Tall/solid props and upper structure roofs/walls automatically fade when
    ///    they cross the camera-to-player line of sight or when the player walks underneath an upper deck/ceiling.
    /// </summary>
    public sealed class MapChunkStreamer
    {
        private readonly Node3D _chunksRoot;
        private readonly UnifiedMapDocument _doc;
        private bool IsLegacyCloverLookdev => !_doc.IsSceneFirst && HuntingZoneV3Lookdev.IsCloverSouthGate(_doc);
        private readonly SmartCameraOccluder? _occluder;
        private readonly Dictionary<Vector2I, List<UnifiedMapProp>> _chunkBuckets = new();
        private readonly Dictionary<Vector2I, List<UnifiedMapStructureVolume>> _structureBuckets = new();
        private readonly Dictionary<Vector2I, Node3D> _loadedChunkNodes = new();
        private readonly Dictionary<Vector2I, Node3D> _cachedChunkNodes = new();
        private readonly Dictionary<string, PackedScene?> _sceneCache = new();
        private readonly Dictionary<string, Mesh?> _meshPrototypeCache = new();
        private static readonly StandardMaterial3D SolidGreyBlockMaterial = new() { AlbedoColor = new Color(0.58f, 0.58f, 0.58f) };
        private static readonly StandardMaterial3D WalkthroughGreyBlockMaterial = new() { AlbedoColor = new Color(0.82f, 0.82f, 0.82f) };

        private Vector2I _lastCenterChunk = new(int.MinValue, int.MinValue);
        private int _lastRadius = -1;
        private int _loadedPropCount = 0;
        private int _activeGpuInstanceCount = 0;
        private int _activeMultiMeshBatchCount = 0;

        public float ChunkSizeWorld => Mathf.Max(8.0f, _doc.ChunkSizeWorld);

        public int ActiveChunkRadius
        {
            get => Mathf.Clamp(_doc.ActiveChunkRadius, 1, 8);
            set
            {
                int clamped = Mathf.Clamp(value, 1, 8);
                if (_doc.ActiveChunkRadius != clamped)
                {
                    _doc.ActiveChunkRadius = clamped;
                    _lastRadius = -1; // Force refresh on next UpdateStreaming
                }
            }
        }

        public int ProceduralClutterPerChunk
        {
            get => Mathf.Clamp(_doc.ProceduralClutterDensity, 0, 200);
            set
            {
                int clamped = Mathf.Clamp(value, 0, 200);
                if (_doc.ProceduralClutterDensity != clamped)
                {
                    _doc.ProceduralClutterDensity = clamped;
                    _lastRadius = -1;
                }
            }
        }

        public Vector2I CurrentCenterChunk => _lastCenterChunk;
        public int LoadedChunkCount => _loadedChunkNodes.Count;
        public int TotalNonEmptyChunks => _chunkBuckets.Count;
        public int LoadedPropCount => _loadedPropCount;
        public int TotalPropCount => _doc.Props.Count;
        public int ActiveGpuInstanceCount => _activeGpuInstanceCount;
        public int ActiveMultiMeshBatchCount => _activeMultiMeshBatchCount;

        public MapChunkStreamer(Node3D chunksRoot, UnifiedMapDocument doc, SmartCameraOccluder? occluder = null)
        {
            _chunksRoot = chunksRoot;
            _doc = doc;
            _occluder = occluder;
            if (doc.MapId == "clover-south-gate" && !doc.IsSceneFirst)
                chunksRoot.AddChild(CreateCloverGreatLake());
            RebuildIndex();
        }

        public Vector2I WorldToChunkCoord(Vector3 worldPos)
        {
            float cs = ChunkSizeWorld;
            int cx = Mathf.FloorToInt(worldPos.X / cs);
            int cz = Mathf.FloorToInt(worldPos.Z / cs);
            return new Vector2I(cx, cz);
        }

        public Rect2 GetChunkWorldRect(Vector2I coord)
        {
            float cs = ChunkSizeWorld;
            return new Rect2(coord.X * cs, coord.Y * cs, cs, cs);
        }

        /// <summary>
        /// Returns true if a prop can be batched into a chunk-level GPU <see cref="MultiMeshInstance3D"/>
        /// rather than requiring an individual <see cref="Node3D"/> for per-tree camera LOS occlusion fading.
        /// </summary>
        public static bool IsGpuInstancedClutterAsset(UnifiedMapProp prop)
        {
            if (prop.BlocksMovement)
                return false;

            string lower = prop.AssetPath.ToLowerInvariant();
            return lower.Contains("grass") || lower.Contains("floor_tile") || lower.Contains("bush_2");
        }

        /// <summary>
        /// Re-partitions all props and 3D structures into spatial chunk buckets and forces active chunks to reload.
        /// </summary>
        public void RebuildIndex(Vector3? focusWorldPos = null)
        {
            foreach (var kv in _cachedChunkNodes)
            {
                if (GodotObject.IsInstanceValid(kv.Value))
                    kv.Value.QueueFree();
            }
            _cachedChunkNodes.Clear();
            _loadedChunkNodes.Clear();
            _chunkBuckets.Clear();
            _structureBuckets.Clear();
            _loadedPropCount = 0;
            _activeGpuInstanceCount = 0;
            _activeMultiMeshBatchCount = 0;

            foreach (var prop in _doc.Props)
            {
                Vector2I coord = WorldToChunkCoord(new Vector3(prop.X, prop.Y, prop.Z));
                if (!_chunkBuckets.TryGetValue(coord, out var list))
                {
                    list = new List<UnifiedMapProp>();
                    _chunkBuckets[coord] = list;
                }
                list.Add(prop);
            }

            foreach (var s in _doc.Structures)
            {
                Vector2I coord = WorldToChunkCoord(new Vector3(s.X, 0f, s.Z));
                if (!_structureBuckets.TryGetValue(coord, out var sList))
                {
                    sList = new List<UnifiedMapStructureVolume>();
                    _structureBuckets[coord] = sList;
                }
                sList.Add(s);
            }

            _lastCenterChunk = new Vector2I(int.MinValue, int.MinValue);
            _lastRadius = -1;

            if (focusWorldPos.HasValue)
            {
                UpdateStreaming(focusWorldPos.Value, forceReload: true);
            }
        }

        /// <summary>
        /// Re-snaps the Y altitude of all currently loaded chunk props, structures, AND GPU MultiMesh instances
        /// to match sculpted terrain changes.
        /// </summary>
        public void RefreshLoadedPropsAltitude()
        {
            UpdateStreaming(_lastCenterChunk == new Vector2I(int.MinValue, int.MinValue)
                ? Vector3.Zero
                : new Vector3((_lastCenterChunk.X + 0.5f) * ChunkSizeWorld, 0f, (_lastCenterChunk.Y + 0.5f) * ChunkSizeWorld),
                forceReload: true);
        }

        /// <summary>
        /// Incrementally registers a newly stamped prop into its spatial chunk and spawns it immediately
        /// if that chunk is within the active streaming window.
        /// </summary>
        public void AddPropIncremental(UnifiedMapProp prop, Vector3 currentFocusPos)
        {
            Vector2I coord = WorldToChunkCoord(new Vector3(prop.X, prop.Y, prop.Z));
            if (!_chunkBuckets.TryGetValue(coord, out var list))
            {
                list = new List<UnifiedMapProp>();
                _chunkBuckets[coord] = list;
            }
            list.Add(prop);

            Vector2I center = WorldToChunkCoord(currentFocusPos);
            int r = ActiveChunkRadius;
            if (Mathf.Abs(coord.X - center.X) <= r && Mathf.Abs(coord.Y - center.Y) <= r)
            {
                ReloadSingleChunk(coord);
                RecountActiveStats();
            }
        }

        /// <summary>
        /// Incrementally registers a newly placed 3D structure (Watchtower or Crystal Cave) into its spatial chunk
        /// and spawns its 3D geometry immediately.
        /// </summary>
        public void AddStructureIncremental(UnifiedMapStructureVolume structure, Vector3 currentFocusPos)
        {
            Vector2I coord = WorldToChunkCoord(new Vector3(structure.X, 0f, structure.Z));
            if (!_structureBuckets.TryGetValue(coord, out var sList))
            {
                sList = new List<UnifiedMapStructureVolume>();
                _structureBuckets[coord] = sList;
            }
            sList.Add(structure);

            Vector2I center = WorldToChunkCoord(currentFocusPos);
            int r = ActiveChunkRadius;
            if (Mathf.Abs(coord.X - center.X) <= r && Mathf.Abs(coord.Y - center.Y) <= r)
            {
                ReloadSingleChunk(coord);
                RecountActiveStats();
            }
        }

        private void SyncFloorShaderIfPresent()
        {
            var floorNode = _chunksRoot.GetParent()?.GetParent()?.GetNodeOrNull<MeshInstance3D>("Floor");
            if (floorNode != null)
            {
                var mat = floorNode.GetSurfaceOverrideMaterial(0) ?? floorNode.MaterialOverride;
                TerrainElevation.SyncFloorShaderUniforms(mat, _doc);
            }
        }

        /// <summary>
        /// Evaluates which spatial chunks fall within [-ActiveChunkRadius .. +ActiveChunkRadius]
        /// around the focus position, unloading distant chunks and streaming in newly entered chunks.
        /// Returns true if the loaded chunk set changed on this frame.
        /// </summary>
        public bool UpdateStreaming(Vector3 focusWorldPos, bool forceReload = false)
        {
            Vector2I center = WorldToChunkCoord(focusWorldPos);
            int radius = ActiveChunkRadius;

            if (!forceReload && center == _lastCenterChunk && radius == _lastRadius)
                return false;

            if (forceReload || _lastRadius == -1)
            {
                SyncFloorShaderIfPresent();
            }

            float halfW = _doc.HalfWidthWorld(1.0f);
            float halfH = _doc.HalfHeightWorld(1.0f);

            if (forceReload)
            {
                foreach (var kv in _cachedChunkNodes)
                {
                    if (GodotObject.IsInstanceValid(kv.Value))
                        kv.Value.QueueFree();
                }
                _cachedChunkNodes.Clear();
                _loadedChunkNodes.Clear();

                // Pre-warm all non-empty chunks on standard-sized maps (<= 240x240m) at load time
                // so crossing 24m chunk boundaries while walking/sprinting never instantiates nodes mid-frame.
                if (_doc.Width <= 240f && _doc.Height <= 240f)
                {
                    int maxCx = Mathf.CeilToInt((halfW + ChunkSizeWorld * 0.5f) / ChunkSizeWorld);
                    int maxCz = Mathf.CeilToInt((halfH + ChunkSizeWorld * 0.5f) / ChunkSizeWorld);
                    for (int cz = -maxCz; cz <= maxCz; cz++)
                    {
                        for (int cx = -maxCx; cx <= maxCx; cx++)
                        {
                            var preCoord = new Vector2I(cx, cz);
                            if (ShouldChunkExist(preCoord, halfW, halfH))
                            {
                                BuildOrReplaceChunkNode(preCoord, visible: false);
                            }
                        }
                    }
                }
            }

            _lastCenterChunk = center;
            _lastRadius = radius;

            // 1. Hide any active chunk outside the Chebyshev radius (retain in _cachedChunkNodes for zero-hitch re-entry)
            var toUnload = new List<Vector2I>();
            foreach (var kv in _loadedChunkNodes)
            {
                int dx = Mathf.Abs(kv.Key.X - center.X);
                int dz = Mathf.Abs(kv.Key.Y - center.Y);
                if (dx > radius || dz > radius)
                {
                    toUnload.Add(kv.Key);
                }
            }

            foreach (var coord in toUnload)
            {
                if (_loadedChunkNodes.TryGetValue(coord, out Node3D? node))
                {
                    if (GodotObject.IsInstanceValid(node))
                        node.Visible = false;
                    _loadedChunkNodes.Remove(coord);
                }
            }

            // 2. Activate or build any chunk inside [-radius .. +radius] within map bounds
            for (int dz = -radius; dz <= radius; dz++)
            {
                for (int dx = -radius; dx <= radius; dx++)
                {
                    var coord = new Vector2I(center.X + dx, center.Y + dz);
                    if (_loadedChunkNodes.ContainsKey(coord))
                        continue;

                    if (!ShouldChunkExist(coord, halfW, halfH))
                        continue;

                    if (_cachedChunkNodes.TryGetValue(coord, out Node3D? cached) && GodotObject.IsInstanceValid(cached))
                    {
                        cached.Visible = true;
                        _loadedChunkNodes[coord] = cached;
                    }
                    else
                    {
                        ReloadSingleChunk(coord);
                    }
                }
            }

            RecountActiveStats();
            return true;
        }

        private bool ShouldChunkExist(Vector2I coord, float halfW, float halfH)
        {
            Rect2 chunkRect = GetChunkWorldRect(coord);
            float chunkCenterX = chunkRect.Position.X + chunkRect.Size.X * 0.5f;
            float chunkCenterZ = chunkRect.Position.Y + chunkRect.Size.Y * 0.5f;
            bool insideMapBounds = Mathf.Abs(chunkCenterX) <= halfW + ChunkSizeWorld * 0.5f &&
                                   Mathf.Abs(chunkCenterZ) <= halfH + ChunkSizeWorld * 0.5f;

            bool hasAuthoredProps = _chunkBuckets.TryGetValue(coord, out var propsInChunk) && propsInChunk.Count > 0;
            bool hasStructures = _structureBuckets.TryGetValue(coord, out var structsInChunk) && structsInChunk.Count > 0;
            return hasAuthoredProps || hasStructures || (insideMapBounds && ProceduralClutterPerChunk > 0);
        }

        private void ReloadSingleChunk(Vector2I coord)
        {
            Node3D chunkNode = BuildOrReplaceChunkNode(coord, visible: true);
            _loadedChunkNodes[coord] = chunkNode;
        }

        private Node3D BuildOrReplaceChunkNode(Vector2I coord, bool visible)
        {
            if (_cachedChunkNodes.TryGetValue(coord, out Node3D? existing) && GodotObject.IsInstanceValid(existing))
            {
                existing.QueueFree();
            }

            var chunkNode = new Node3D { Name = $"Chunk_{coord.X}_{coord.Y}", Visible = visible };
            _chunksRoot.AddChild(chunkNode);
            _cachedChunkNodes[coord] = chunkNode;

            var instancedBatches = new Dictionary<string, List<Transform3D>>();
            int spawnedNodeProps = 0;

            if (_chunkBuckets.TryGetValue(coord, out var propsInChunk))
            {
                foreach (var prop in propsInChunk)
                {
                    float baseY = TerrainElevation.SampleBaseTerrainHeight(prop.X, prop.Z, _doc);
                    float groundY = Mathf.Abs(prop.Y) > 0.001f ? prop.Y : baseY;
                    prop.Y = Mathf.Round(groundY * 100f) / 100f;

                    if (IsGpuInstancedClutterAsset(prop))
                    {
                        if (!instancedBatches.TryGetValue(prop.AssetPath, out var list))
                        {
                            list = new List<Transform3D>();
                            instancedBatches[prop.AssetPath] = list;
                        }
                        Basis basis = Basis.FromEuler(new Vector3(0f, prop.RotY, 0f)).Scaled(Vector3.One * prop.Scale);
                        list.Add(new Transform3D(basis, new Vector3(prop.X, groundY, prop.Z)));
                    }
                    else if (SpawnSinglePropIntoChunk(prop, chunkNode, groundY))
                    {
                        spawnedNodeProps++;
                    }
                }
            }

            // 2. Spawn Multi-Floor 3D Structure Volumes (Watchtowers & Walk-In Crystal Caves) in this chunk
            if (_structureBuckets.TryGetValue(coord, out var structuresInChunk))
            {
                foreach (var s in structuresInChunk)
                {
                    SpawnStructureVolumeIntoChunk(s, chunkNode);
                    spawnedNodeProps++;
                }
            }

            // 3. Stage 4 Declarative Zero-Coordinate Ground-ID Scatter (Tier A MultiMesh + Tier B Colliders/Canopy)
            AddDeterministicProceduralClutter(coord, chunkNode, instancedBatches, ref spawnedNodeProps);

            // 4. Build one MultiMeshInstance3D per batched asset type in this chunk (1 GPU draw call per asset type)
            int chunkGpuInstances = 0;
            int chunkBatchCount = 0;
            foreach (var (assetPath, transforms) in instancedBatches)
            {
                if (transforms.Count == 0)
                    continue;

                Mesh? protoMesh = ResolvePrototypeMesh(assetPath);
                if (protoMesh == null)
                    continue;

                var multiMesh = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = false,
                    Mesh = protoMesh,
                    InstanceCount = transforms.Count
                };

                for (int i = 0; i < transforms.Count; i++)
                {
                    multiMesh.SetInstanceTransform(i, transforms[i]);
                }

                var mmi = new MultiMeshInstance3D
                {
                    Name = $"GPUInstanced_{System.IO.Path.GetFileNameWithoutExtension(assetPath).Replace(':', '_')}_{transforms.Count}",
                    Multimesh = multiMesh,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off
                };
                chunkNode.AddChild(mmi);
                chunkGpuInstances += transforms.Count;
                chunkBatchCount++;
            }

            chunkNode.SetMeta("node_prop_count", spawnedNodeProps);
            chunkNode.SetMeta("gpu_instance_count", chunkGpuInstances);
            chunkNode.SetMeta("gpu_batch_count", chunkBatchCount);
            return chunkNode;
        }

        /// <summary>
        /// Builds a complete 3D multi-floor structure ("watchtower" or "crystal_cave") with deterministic
        /// stairs/portals and registers its upper deck / cave roof &amp; walls with <see cref="SmartCameraOccluder"/>
        /// for automatic interior cutaway.
        /// </summary>
        private void SpawnStructureVolumeIntoChunk(UnifiedMapStructureVolume s, Node3D chunkNode)
        {
            float baseY = TerrainElevation.SampleBaseTerrainHeight(s.X, s.Z, _doc);
            float r = Mathf.Max(2.5f, s.Radius);

            var root = new Node3D
            {
                Name = $"Structure_{s.Id}",
                Position = new Vector3(s.X, baseY, s.Z)
            };
            chunkNode.AddChild(root);

            if (s.Kind == "block")
            {
                SpawnGreyBlock(s, root);
                return;
            }

            if (s.Kind == "watchtower")
            {
                float deckH = Mathf.Max(2.2f, s.UpperFloorHeight);

                var stoneMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.58f, 0.56f, 0.52f),
                    Roughness = 0.85f
                };
                var darkStoneMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.42f, 0.40f, 0.38f),
                    Roughness = 0.90f
                };
                var woodDeckMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.52f, 0.36f, 0.22f),
                    Roughness = 0.80f
                };
                var goldRunnerMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.86f, 0.26f, 0.22f),
                    EmissionEnabled = true,
                    Emission = new Color(0.95f, 0.65f, 0.20f),
                    EmissionEnergyMultiplier = 0.35f,
                    Roughness = 0.72f
                };

                // 1st-Floor Walkable Stone Sanctuary Chamber Plinth
                var groundPlinth = new MeshInstance3D
                {
                    Name = "GroundFloorPlinth",
                    Mesh = new BoxMesh { Size = new Vector3(r * 2.0f, 0.14f, r * 2.0f) },
                    MaterialOverride = stoneMat,
                    Position = new Vector3(0f, 0.07f, 0f)
                };
                root.AddChild(groundPlinth);

                // Exterior East Stepped Stone Stair Ramp (matches TerrainElevation.SampleHeight 1:1!)
                // Climbs from Y=0 at x=+r+3.25m (East entrance) up to Y=deckH at x=+r-0.25m (2nd-floor deck edge)
                const int stepCount = 18;
                float rampStartX = r + 3.25f;
                float rampEndX = r - 0.25f;
                float stepSpanX = (rampStartX - rampEndX) / stepCount;
                for (int i = 0; i < stepCount; i++)
                {
                    float t = (i + 0.5f) / stepCount;
                    float stepH = deckH * t;
                    float sx = Mathf.Lerp(rampStartX, rampEndX, (i + 0.5f) / stepCount);
                    var stepBox = new MeshInstance3D
                    {
                        Name = $"StairStep_{i + 1}",
                        Mesh = new BoxMesh { Size = new Vector3(stepSpanX, stepH, 2.65f) },
                        MaterialOverride = stoneMat,
                        Position = new Vector3(sx, stepH * 0.5f, 0f)
                    };
                    root.AddChild(stepBox);

                    // Crimson-Gold Royal Stair Runner Carpet along the center of the steps so the climb path is unmistakable
                    var runnerStrip = new MeshInstance3D
                    {
                        Name = $"StairRunner_{i + 1}",
                        Mesh = new BoxMesh { Size = new Vector3(stepSpanX, 0.012f, 1.15f) },
                        MaterialOverride = goldRunnerMat,
                        Position = new Vector3(sx, stepH + 0.006f, 0f)
                    };
                    root.AddChild(runnerStrip);
                }

                // Upper 2nd-Floor Battlement Deck, Parapets & Supporting Pillars
                // (registered for automatic cutaway when player is on 1F or behind the tower!)
                var upperCanopy = new Node3D
                {
                    Name = "UpperDeckCanopy",
                    Position = new Vector3(0f, deckH, 0f)
                };
                root.AddChild(upperCanopy);

                // 4 Stone Corner Pillars: ankle-high plinth stays on 1F, upper shaft cuts away with 2F canopy!
                float pOff = r - 0.45f;
                (float px, float pz)[] corners =
                {
                    (-pOff, -pOff),
                    ( pOff, -pOff),
                    (-pOff,  pOff),
                    ( pOff,  pOff)
                };
                const float plinthH = 0.36f;
                float upperPillarH = Mathf.Max(0.5f, deckH - plinthH);
                foreach (var (px, pz) in corners)
                {
                    var pillarPlinth = new MeshInstance3D
                    {
                        Mesh = new BoxMesh { Size = new Vector3(0.76f, plinthH, 0.76f) },
                        MaterialOverride = darkStoneMat,
                        Position = new Vector3(px, plinthH * 0.5f, pz)
                    };
                    root.AddChild(pillarPlinth);

                    var pillarShaft = new MeshInstance3D
                    {
                        Mesh = new BoxMesh { Size = new Vector3(0.72f, upperPillarH, 0.72f) },
                        MaterialOverride = darkStoneMat,
                        Position = new Vector3(px, -upperPillarH * 0.5f, pz)
                    };
                    upperCanopy.AddChild(pillarShaft);
                }

                var upperSlab = new MeshInstance3D
                {
                    Name = "SecondFloorDeck",
                    Mesh = new BoxMesh { Size = new Vector3(r * 2.12f, 0.28f, r * 2.12f) },
                    MaterialOverride = woodDeckMat,
                    Position = new Vector3(0f, -0.14f, 0f)
                };
                upperCanopy.AddChild(upperSlab);

                // Low Battlement Parapet Walls (North, South, West — 0.62m high so they never hide the player on 2F)
                var northParapet = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(r * 2.12f, 0.62f, 0.35f) },
                    MaterialOverride = stoneMat,
                    Position = new Vector3(0f, 0.31f, -r + 0.15f)
                };
                var southParapet = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(r * 2.12f, 0.62f, 0.35f) },
                    MaterialOverride = stoneMat,
                    Position = new Vector3(0f, 0.31f, r - 0.15f)
                };
                var westParapet = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.35f, 0.62f, r * 2.12f) },
                    MaterialOverride = stoneMat,
                    Position = new Vector3(-r + 0.15f, 0.31f, 0f)
                };
                upperCanopy.AddChild(northParapet);
                upperCanopy.AddChild(southParapet);
                upperCanopy.AddChild(westParapet);

                // Warm Beacon Torch Light on 2nd-Floor Battlement
                var beaconLight = new OmniLight3D
                {
                    LightColor = new Color(1.0f, 0.78f, 0.42f),
                    LightEnergy = 1.65f,
                    OmniRange = 9.5f,
                    Position = new Vector3(0f, 1.4f, 0f)
                };
                upperCanopy.AddChild(beaconLight);

                var bannerLabel = new Label3D
                {
                    Text = $"🏰 Watchtower (2F +{deckH:0.0}m)\n[Walk West Up East Stairs -> 2F]",
                    Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                    FontSize = 22,
                    OutlineSize = 7,
                    Modulate = new Color(1.0f, 0.90f, 0.52f),
                    Position = new Vector3(0f, 1.85f, 0f)
                };
                upperCanopy.AddChild(bannerLabel);

                EntityView.ApplyAnimeToonShading(root, EntityKind.Npc, includeOutline: false);

                // Register the upper 2F canopy + pillar shafts for automatic 1st-floor interior & LOS cutaway
                // (never fade the stairs or the 2F deck when the player stands on top of the 2F deck!)
                _occluder?.RegisterRoofOrCeilingCanopy(
                    upperCanopy,
                    new Rect2(s.X - r, s.Z - r, r * 2.0f, r * 2.0f),
                    baseY + deckH);
            }
            else if (s.Kind == "crystal_cave")
            {
                float ceilH = Mathf.Max(2.6f, s.CeilingHeight);

                var cavernRockMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.28f, 0.31f, 0.38f),
                    Roughness = 0.92f
                };
                var cavernFloorMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.18f, 0.22f, 0.29f),
                    Roughness = 0.88f
                };
                var crystalMat = new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.25f, 0.92f, 1.0f),
                    EmissionEnabled = true,
                    Emission = new Color(0.18f, 0.82f, 1.0f),
                    EmissionEnergyMultiplier = 2.1f,
                    Roughness = 0.2f
                };

                // Recessed Walk-In Crystal Cavern Floor Slab
                var caveFloor = new MeshInstance3D
                {
                    Name = "CavernFloor",
                    Mesh = new BoxMesh { Size = new Vector3(r * 1.9f, 0.16f, r * 1.9f) },
                    MaterialOverride = cavernFloorMat,
                    Position = new Vector3(0f, -0.32f, 0f)
                };
                root.AddChild(caveFloor);

                // Low ankle-high stone perimeter curb on the ground (0.28m high) so the cave boundary
                // remains clearly visible even when the upper walls & roof cut away!
                const float curbH = 0.28f;
                var westCurb = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.95f, curbH, r * 1.95f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(-r + 0.35f, curbH * 0.5f - 0.24f, 0f)
                };
                var eastCurb = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.95f, curbH, r * 1.95f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(r - 0.35f, curbH * 0.5f - 0.24f, 0f)
                };
                var northCurb = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(r * 1.95f, curbH, 0.95f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(0f, curbH * 0.5f - 0.24f, -r + 0.35f)
                };
                root.AddChild(westCurb);
                root.AddChild(eastCurb);
                root.AddChild(northCurb);

                // Glowing Bioluminescent Crystal Spires inside the Cavern (always visible!)
                (float cx, float cz, float ch, float rot)[] crystals =
                {
                    (-r * 0.45f, -r * 0.42f, 1.65f, 0.25f),
                    ( r * 0.48f, -r * 0.38f, 1.45f, -0.30f),
                    ( 0.0f,      -r * 0.52f, 1.95f, 0.10f)
                };
                foreach (var (cx, cz, ch, rot) in crystals)
                {
                    var spire = new MeshInstance3D
                    {
                        Mesh = new PrismMesh { Size = new Vector3(0.55f, ch, 0.55f) },
                        MaterialOverride = crystalMat,
                        Position = new Vector3(cx, ch * 0.42f - 0.2f, cz),
                        Rotation = new Vector3(rot * 0.35f, rot, -rot * 0.25f)
                    };
                    root.AddChild(spire);
                }

                var crystalLight = new OmniLight3D
                {
                    LightColor = new Color(0.22f, 0.88f, 1.0f),
                    LightEnergy = 2.25f,
                    OmniRange = 9.0f,
                    Position = new Vector3(0f, 1.2f, -0.4f)
                };
                root.AddChild(crystalLight);

                // Overhead Mountain Cavern Roof & Upper Walls Shell (auto-cuts away when the player walks inside or behind the cave!)
                var roofCanopy = new Node3D
                {
                    Name = "CaveRoofCanopy",
                    Position = new Vector3(0f, ceilH, 0f)
                };
                root.AddChild(roofCanopy);

                // Upper West, East, North Cavern Walls & South Portal Archway inside roofCanopy so they cut away with the roof!
                float wallShellH = Mathf.Max(1.8f, ceilH - curbH);
                float wallCenterRelY = -wallShellH * 0.5f;
                var westWall = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.95f, wallShellH, r * 1.95f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(-r + 0.35f, wallCenterRelY, 0f)
                };
                var eastWall = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.95f, wallShellH, r * 1.95f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(r - 0.35f, wallCenterRelY, 0f)
                };
                var northWall = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(r * 1.95f, wallShellH, 0.95f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(0f, wallCenterRelY, -r + 0.35f)
                };
                var archLeft = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.95f, wallShellH, 0.85f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(-r * 0.62f, wallCenterRelY, r - 0.25f)
                };
                var archRight = new MeshInstance3D
                {
                    Mesh = new BoxMesh { Size = new Vector3(0.95f, wallShellH, 0.85f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(r * 0.62f, wallCenterRelY, r - 0.25f)
                };
                roofCanopy.AddChild(westWall);
                roofCanopy.AddChild(eastWall);
                roofCanopy.AddChild(northWall);
                roofCanopy.AddChild(archLeft);
                roofCanopy.AddChild(archRight);

                var roofDome = new MeshInstance3D
                {
                    Name = "MountainRoofSlab",
                    Mesh = new BoxMesh { Size = new Vector3(r * 2.15f, 0.95f, r * 2.15f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(0f, 0.25f, 0f)
                };
                roofCanopy.AddChild(roofDome);

                var roofPeak = new MeshInstance3D
                {
                    Name = "MountainRoofPeak",
                    Mesh = new PrismMesh { Size = new Vector3(r * 1.75f, 1.35f, r * 1.75f) },
                    MaterialOverride = cavernRockMat,
                    Position = new Vector3(0f, 1.25f, 0f)
                };
                roofCanopy.AddChild(roofPeak);

                var caveLabel = new Label3D
                {
                    Text = "💎 Walk-In Crystal Cave\n[South Portal Entry | Auto Roof & Wall Cutaway]",
                    Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                    FontSize = 22,
                    OutlineSize = 7,
                    Modulate = new Color(0.45f, 0.95f, 1.0f),
                    Position = new Vector3(0f, 2.25f, 0f)
                };
                roofCanopy.AddChild(caveLabel);

                EntityView.ApplyAnimeToonShading(root, EntityKind.Npc, includeOutline: false);

                _occluder?.RegisterRoofOrCeilingCanopy(
                    roofCanopy,
                    new Rect2(s.X - r, s.Z - r, r * 2.0f, r * 2.0f),
                    baseY + ceilH);
            }
            else if (s.Kind == "water_basin")
            {
                SpawnWaterBasin(s, root, baseY);
            }
        }

        private const float BasinWaterAboveGround = 0.06f;
        private const float BasinRimAboveWater = 0.20f;
        private const float BasinSkirtBelowGround = 0.45f;
        private const float BasinRimWidth = 0.45f;

        private static Vector2 BasinLocalToWorld(UnifiedMapStructureVolume s, float lx, float lz)
        {
            Vector3 w = new Basis(Vector3.Up, s.RotY) * new Vector3(lx, 0f, lz);
            return new Vector2(s.X + w.X, s.Z + w.Z);
        }

        private float SampleBasinGround(UnifiedMapStructureVolume s, float lx, float lz)
        {
            Vector2 w = BasinLocalToWorld(s, lx, lz);
            return TerrainElevation.SampleBaseTerrainHeight(w.X, w.Y, _doc);
        }

        private (float Min, float Max) SampleBasinGroundRange(UnifiedMapStructureVolume s, float x0, float x1, float z0, float z1)
        {
            float min = float.MaxValue, max = float.MinValue;
            int nx = Mathf.Max(2, Mathf.CeilToInt((x1 - x0) / 0.25f) + 1);
            int nz = Mathf.Max(2, Mathf.CeilToInt((z1 - z0) / 0.25f) + 1);
            for (int iz = 0; iz < nz; iz++)
            {
                for (int ix = 0; ix < nx; ix++)
                {
                    float h = SampleBasinGround(s, Mathf.Lerp(x0, x1, ix / (float)(nx - 1)), Mathf.Lerp(z0, z1, iz / (float)(nz - 1)));
                    min = Mathf.Min(min, h);
                    max = Mathf.Max(max, h);
                }
            }
            return (min, max);
        }

        private bool IsInsideWaterBasin(float wx, float wz)
        {
            if (IsLegacyCloverLookdev && wx <= CloverLakeShoreX && wz <= CloverLakeShoreZ &&
                TerrainElevation.SampleBaseTerrainHeight(wx, wz, _doc) < CloverLakeY)
                return true;
            foreach (var s in _doc.Structures)
            {
                if (s.Kind != "water_basin")
                    continue;
                Vector3 local = new Basis(Vector3.Up, -s.RotY) * new Vector3(wx - s.X, 0f, wz - s.Z);
                if (Mathf.Abs(local.X) <= s.Size.X * 0.5f + BasinRimWidth && Mathf.Abs(local.Z) <= s.Size.Z * 0.5f + BasinRimWidth)
                    return true;
            }
            return false;
        }

        private static readonly Color[] BasinCourseColors =
        {
            new(0.72f, 0.38f, 0.24f), new(0.80f, 0.50f, 0.32f), new(0.64f, 0.34f, 0.22f), new(0.70f, 0.62f, 0.52f),
        };
        private static readonly Color[] BasinCopingColors = { new(0.84f, 0.80f, 0.70f), new(0.74f, 0.72f, 0.66f), new(0.80f, 0.74f, 0.62f) };
        private static StandardMaterial3D[]? _basinCourseMats;
        private static StandardMaterial3D[]? _basinCopingMats;

        private static StandardMaterial3D CreateBasinWaterMaterial(Vector3 uv1Scale) => new()
        {
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            AlbedoColor = new Color(0.12f, 0.80f, 0.78f, 0.82f),
            Roughness = 0.12f,
            MetallicSpecular = 0.75f,
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.82f, 0.55f),
            EmissionEnergyMultiplier = 0.06f,
            NormalEnabled = true,
            NormalScale = 0.35f,
            NormalTexture = new NoiseTexture2D
            {
                Width = 256,
                Height = 256,
                Seamless = true,
                AsNormalMap = true,
                BumpStrength = 4f,
                Noise = new FastNoiseLite { Frequency = 0.04f, Seed = 7 },
            },
            Uv1Scale = uv1Scale,
        };

        /// <summary>
        /// Rimless clover-south-gate Great Lake: one water sheet strictly inside x &lt;= -48, z &lt;= -24 (the NW cove plus a
        /// rounded outer horizon apron). Alpha fades in from a wavy inland shoreline and dissolves into the horizon past the map edge.
        /// </summary>
        private const float CloverLakeShoreX = -48f, CloverLakeShoreZ = -24f, CloverLakeY = -0.35f;

        public static Node3D CreateCloverGreatLake()
        {
            const float shoreX = CloverLakeShoreX, shoreZ = CloverLakeShoreZ, outer = -235f, step = 3f;
            int nx = Mathf.CeilToInt((shoreX - outer) / step) + 1;
            int nz = Mathf.CeilToInt((shoreZ - outer) / step) + 1;
            var vertices = new Vector3[nx * nz];
            var normals = new Vector3[nx * nz];
            var uvs = new Vector2[nx * nz];
            for (int iz = 0; iz < nz; iz++)
            {
                for (int ix = 0; ix < nx; ix++)
                {
                    float x = Mathf.Min(shoreX, outer + ix * step);
                    float z = Mathf.Min(shoreZ, outer + iz * step);
                    int i = iz * nx + ix;
                    vertices[i] = new Vector3(x, 0f, z);
                    normals[i] = Vector3.Up;
                    uvs[i] = new Vector2(x, z) * 0.12f;
                }
            }
            var indices = new List<int>((nx - 1) * (nz - 1) * 6);
            for (int iz = 0; iz < nz - 1; iz++)
            {
                for (int ix = 0; ix < nx - 1; ix++)
                {
                    int v00 = iz * nx + ix, v10 = v00 + 1, v01 = v00 + nx, v11 = v01 + 1;
                    indices.Add(v00);
                    indices.Add(v10);
                    indices.Add(v01);
                    indices.Add(v10);
                    indices.Add(v11);
                    indices.Add(v01);
                }
            }
            var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = vertices;
            arrays[(int)Mesh.ArrayType.Normal] = normals;
            arrays[(int)Mesh.ArrayType.TexUV] = uvs;
            arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();
            var waterMesh = new ArrayMesh();
            waterMesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);

            Material waterMat = (Material?)HuntingZoneV3Lookdev.CreateCloverWaterMaterial(isBasin: false)
                ?? CreateBasinWaterMaterial(Vector3.One);

            var lake = new Node3D { Name = "CloverGreatLake", Position = new Vector3(0f, CloverLakeY, 0f) };
            lake.AddChild(new MeshInstance3D
            {
                Name = "GreatLakeWater",
                Mesh = waterMesh,
                MaterialOverride = waterMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });
            return lake;
        }

        /// <summary>Glossy turquoise water basin framed by a ground-hugging terracotta-and-stone curb with skirts below the terrain.</summary>
        private void SpawnWaterBasin(UnifiedMapStructureVolume s, Node3D root, float baseY)
        {
            root.Rotation = new Vector3(0f, s.RotY, 0f);
            float hx = Mathf.Max(1f, s.Size.X) * 0.5f;
            float hz = Mathf.Max(1f, s.Size.Z) * 0.5f;
            var (innerMin, innerMax) = SampleBasinGroundRange(s, -hx, hx, -hz, hz);
            float waterY = innerMax + BasinWaterAboveGround - baseY;

            if (IsLegacyCloverLookdev)
            {
                SpawnCloverV3WaterBasin(s, root, baseY, hx, hz, innerMin, innerMax, waterY);
                return;
            }

            var floorMat = new StandardMaterial3D { AlbedoColor = new Color(0.05f, 0.20f, 0.22f), Roughness = 0.55f };
            float floorTop = waterY - 0.045f;
            float floorBottom = innerMin - BasinSkirtBelowGround - baseY;
            root.AddChild(new MeshInstance3D
            {
                Name = "BasinFloor",
                Mesh = new BoxMesh { Size = new Vector3(hx * 2f + 0.2f, floorTop - floorBottom, hz * 2f + 0.2f) },
                MaterialOverride = floorMat,
                Position = new Vector3(0f, (floorTop + floorBottom) * 0.5f, 0f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });

            var waterMat = CreateBasinWaterMaterial(new Vector3(hx * 0.5f, hz * 0.5f, 1f));
            root.AddChild(new MeshInstance3D
            {
                Name = "WaterSurface",
                Mesh = new PlaneMesh { Size = new Vector2(hx * 2f + 0.2f, hz * 2f + 0.2f) },
                MaterialOverride = waterMat,
                Position = new Vector3(0f, waterY, 0f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = true,
            });

            var rim = new Node3D { Name = "BasinRim" };
            root.AddChild(rim);
            _basinCourseMats ??= Array.ConvertAll(BasinCourseColors, c => new StandardMaterial3D { AlbedoColor = c, Roughness = 0.42f, MetallicSpecular = 0.6f });
            _basinCopingMats ??= Array.ConvertAll(BasinCopingColors, c => new StandardMaterial3D { AlbedoColor = c, Roughness = 0.30f, MetallicSpecular = 0.65f });
            var moss = new StandardMaterial3D { AlbedoColor = new Color(0.36f, 0.50f, 0.22f), Roughness = 0.8f };
            var rng = new Random(unchecked((int)HashChunkItem(s.Id.Length, (int)(s.X * 10f), (int)(s.Z * 10f), 1)));

            float w = BasinRimWidth;
            var sides = new (float Cx, float Cz, float Len, bool AlongX)[]
            {
                (0f, -hz - w * 0.5f + 0.1f, hx * 2f + w * 2f - 0.2f, true),
                (0f, hz + w * 0.5f - 0.1f, hx * 2f + w * 2f - 0.2f, true),
                (-hx - w * 0.5f + 0.1f, 0f, hz * 2f - 0.2f, false),
                (hx + w * 0.5f - 0.1f, 0f, hz * 2f - 0.2f, false),
            };
            int pieceIdx = 0;
            foreach (var side in sides)
            {
                int count = Mathf.Max(1, Mathf.RoundToInt(side.Len / 1.1f));
                float segLen = side.Len / count;
                for (int i = 0; i < count; i++)
                {
                    float along = -side.Len * 0.5f + (i + 0.5f) * segLen;
                    float px = side.AlongX ? side.Cx + along : side.Cx;
                    float pz = side.AlongX ? side.Cz : side.Cz + along;
                    float halfL = segLen * 0.5f, halfW = w * 0.5f;
                    var (gMin, _) = side.AlongX
                        ? SampleBasinGroundRange(s, px - halfL, px + halfL, pz - halfW, pz + halfW)
                        : SampleBasinGroundRange(s, px - halfW, px + halfW, pz - halfL, pz + halfL);

                    float top = waterY + BasinRimAboveWater + (float)(rng.NextDouble() - 0.5) * 0.05f;
                    float bottom = gMin - BasinSkirtBelowGround - baseY;
                    const float copingH = 0.07f;
                    float courseH = top - copingH - bottom;
                    float len = segLen - 0.03f;
                    var piece = new Node3D
                    {
                        Name = $"RimPiece_{pieceIdx}",
                        Position = new Vector3(px, 0f, pz),
                        Rotation = new Vector3(0f, (side.AlongX ? 0f : Mathf.Pi * 0.5f) + (float)(rng.NextDouble() - 0.5) * 0.03f, 0f),
                    };
                    rim.AddChild(piece);
                    piece.AddChild(new MeshInstance3D
                    {
                        Name = "Course",
                        Mesh = new BoxMesh { Size = new Vector3(len, courseH, w) },
                        MaterialOverride = _basinCourseMats[rng.Next(_basinCourseMats.Length)],
                        Position = new Vector3(0f, bottom + courseH * 0.5f, 0f),
                    });
                    piece.AddChild(new MeshInstance3D
                    {
                        Name = "Coping",
                        Mesh = new BoxMesh { Size = new Vector3(len + 0.02f, copingH, w + 0.06f) },
                        MaterialOverride = _basinCopingMats[rng.Next(_basinCopingMats.Length)],
                        Position = new Vector3(0f, top - copingH * 0.5f, 0f),
                    });
                    if (rng.NextDouble() < 0.35)
                    {
                        float mossLen = len * (0.3f + (float)rng.NextDouble() * 0.4f);
                        piece.AddChild(new MeshInstance3D
                        {
                            Name = "Moss",
                            Mesh = new BoxMesh { Size = new Vector3(mossLen, 0.02f, w * 0.7f) },
                            MaterialOverride = moss,
                            Position = new Vector3((float)(rng.NextDouble() - 0.5) * (len - mossLen), top + 0.005f, 0f),
                        });
                    }
                    pieceIdx++;
                }
            }

            root.SetMeta("water_level_y", baseY + waterY);
            root.SetMeta("rim_top_y", baseY + waterY + BasinRimAboveWater);
            root.SetMeta("ground_min_y", innerMin);
            root.SetMeta("ground_max_y", innerMax);
        }

        /// <summary>
        /// Clover South Gate V3 Dew Basin: concave pebble bowl visually recessed 0.72–0.84m below
        /// <c>WaterSurface</c> (driven by <c>maro_v3_river.gdshader</c> with <c>foam_depth_m=0.14</c>,
        /// <c>deep_depth_m=1.60</c>), framed by beveled limestone ashlar masonry, mossy boulders, and reeds.
        /// </summary>
        private void SpawnCloverV3WaterBasin(
            UnifiedMapStructureVolume s,
            Node3D root,
            float baseY,
            float hx,
            float hz,
            float innerMin,
            float innerMax,
            float waterY)
        {
            // 1. Concave vertex-colored pebble bowl: warm pale sandy-turquoise rim -> deep emerald-teal center
            const int gx = 24, gz = 18;
            float padX = hx + 0.35f;
            float padZ = hz + 0.35f;
            var verts = new Vector3[(gx + 1) * (gz + 1)];
            var norms = new Vector3[(gx + 1) * (gz + 1)];
            var uvs = new Vector2[(gx + 1) * (gz + 1)];
            var cols = new Color[(gx + 1) * (gz + 1)];
            Color shallowBed = new(0.56f, 0.70f, 0.58f);
            Color midBed = new(0.08f, 0.32f, 0.34f);
            Color deepBed = new(0.02f, 0.12f, 0.18f);
            for (int iz = 0; iz <= gz; iz++)
            {
                float vz = iz / (float)gz;
                float lz = Mathf.Lerp(-padZ, padZ, vz);
                for (int ix = 0; ix <= gx; ix++)
                {
                    float vx = ix / (float)gx;
                    float lx = Mathf.Lerp(-padX, padX, vx);
                    float nx = Mathf.Clamp(Mathf.Abs(lx) / Mathf.Max(0.1f, hx), 0f, 1.15f);
                    float nz = Mathf.Clamp(Mathf.Abs(lz) / Mathf.Max(0.1f, hz), 0f, 1.15f);
                    float radial = Mathf.Clamp(Mathf.Sqrt(nx * nx * 0.65f + nz * nz * 0.65f), 0f, 1.0f);
                    float edgeT = Mathf.Clamp(Mathf.Max(Mathf.Max(nx, nz) * 0.55f + radial * 0.45f, 0f), 0f, 1.0f);
                    float bowlDepth = Mathf.Lerp(1.48f, 0.10f, Mathf.SmoothStep(0.18f, 0.96f, edgeT));
                    float pebbleRipple = 0.035f * Mathf.Sin(lx * 2.1f) * Mathf.Cos(lz * 2.3f);
                    int i = iz * (gx + 1) + ix;
                    verts[i] = new Vector3(lx, waterY - bowlDepth + pebbleRipple, lz);
                    norms[i] = Vector3.Up;
                    uvs[i] = new Vector2(vx, vz);
                    float depthFrac = Mathf.Clamp((bowlDepth - 0.12f) / 1.32f, 0f, 1f);
                    Color bedCol = depthFrac < 0.45f
                        ? shallowBed.Lerp(midBed, depthFrac / 0.45f)
                        : midBed.Lerp(deepBed, (depthFrac - 0.45f) / 0.55f);
                    cols[i] = bedCol;
                }
            }
            for (int iz = 0; iz <= gz; iz++)
            {
                int iz0 = Math.Max(0, iz - 1), iz1 = Math.Min(gz, iz + 1);
                for (int ix = 0; ix <= gx; ix++)
                {
                    int ix0 = Math.Max(0, ix - 1), ix1 = Math.Min(gx, ix + 1);
                    Vector3 dx = verts[iz * (gx + 1) + ix1] - verts[iz * (gx + 1) + ix0];
                    Vector3 dz = verts[iz1 * (gx + 1) + ix] - verts[iz0 * (gx + 1) + ix];
                    Vector3 n = dz.Cross(dx).Normalized();
                    if (n.Y < 0f) n = -n;
                    norms[iz * (gx + 1) + ix] = n.LengthSquared() > 0.001f ? n : Vector3.Up;
                }
            }
            var idxList = new int[gx * gz * 6];
            int k = 0;
            for (int iz = 0; iz < gz; iz++)
            {
                for (int ix = 0; ix < gx; ix++)
                {
                    int v00 = iz * (gx + 1) + ix;
                    int v10 = v00 + 1;
                    int v01 = v00 + (gx + 1);
                    int v11 = v01 + 1;
                    idxList[k++] = v00;
                    idxList[k++] = v10;
                    idxList[k++] = v01;
                    idxList[k++] = v10;
                    idxList[k++] = v11;
                    idxList[k++] = v01;
                }
            }
            var bowlArrays = new Godot.Collections.Array();
            bowlArrays.Resize((int)Mesh.ArrayType.Max);
            bowlArrays[(int)Mesh.ArrayType.Vertex] = verts;
            bowlArrays[(int)Mesh.ArrayType.Normal] = norms;
            bowlArrays[(int)Mesh.ArrayType.TexUV] = uvs;
            bowlArrays[(int)Mesh.ArrayType.Color] = cols;
            bowlArrays[(int)Mesh.ArrayType.Index] = idxList;
            var bowlMesh = new ArrayMesh();
            bowlMesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, bowlArrays);

            Material floorMat = new StandardMaterial3D
            {
                VertexColorUseAsAlbedo = true,
                AlbedoColor = Colors.White,
                Roughness = 0.84f,
            };

            root.AddChild(new MeshInstance3D
            {
                Name = "BasinFloor",
                Mesh = bowlMesh,
                MaterialOverride = floorMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            });

            // 2. Real translucent depth-ramped Genshin water surface (maro_v3_river.gdshader)
            Material waterMat = (Material?)HuntingZoneV3Lookdev.CreateCloverWaterMaterial(isBasin: true)
                ?? CreateBasinWaterMaterial(new Vector3(hx * 0.5f, hz * 0.5f, 1f));
            root.AddChild(new MeshInstance3D
            {
                Name = "WaterSurface",
                Mesh = new PlaneMesh { Size = new Vector2(hx * 2f + 0.35f, hz * 2f + 0.35f), SubdivideWidth = 12, SubdivideDepth = 8 },
                MaterialOverride = waterMat,
                Position = new Vector3(0f, waterY, 0f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = true,
            });

            // 3. Irregular mossy boulders, stepped weathered flagstones, and lakeside reeds dissolving straight edges
            var rim = new Node3D { Name = "BasinRim" };
            root.AddChild(rim);
            Material ashlarMat = new StandardMaterial3D { AlbedoColor = new Color(0.74f, 0.67f, 0.53f), Roughness = 0.88f };
            Material mossFlagMat = new StandardMaterial3D { AlbedoColor = new Color(0.50f, 0.58f, 0.34f), Roughness = 0.90f };
            Mesh? sculptedRockMesh = HuntingZoneV3Lookdev.LoadSculptedRockPrototype(large: false);
            Mesh? sculptedLargeRockMesh = HuntingZoneV3Lookdev.LoadSculptedRockPrototype(large: true);
            var reedMat = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.32f, 0.54f, 0.24f),
                Roughness = 0.88f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            };

            var rng = new Random(unchecked((int)HashChunkItem(s.Id.Length, (int)(s.X * 10f), (int)(s.Z * 10f), 9)));
            var flagXfs = new List<Transform3D>();
            var mossCapXfs = new List<Transform3D>();
            var boulderXfs = new List<Transform3D>();
            var largeBoulderXfs = new List<Transform3D>();
            var reedXfs = new List<Transform3D>();

            float w = BasinRimWidth;
            var sides = new (float Cx, float Cz, float Len, bool AlongX, float InSign)[]
            {
                (0f, -hz - w * 0.30f, hx * 2f + 0.4f, true, 1f),
                (0f,  hz + w * 0.30f, hx * 2f + 0.4f, true, -1f),
                (-hx - w * 0.30f, 0f, hz * 2f + 0.2f, false, 1f),
                ( hx + w * 0.30f, 0f, hz * 2f + 0.2f, false, -1f),
            };
            foreach (var side in sides)
            {
                int count = Mathf.Max(1, Mathf.RoundToInt(side.Len / 1.25f));
                float segLen = side.Len / count;
                for (int i = 0; i < count; i++)
                {
                    float along = -side.Len * 0.5f + (i + 0.5f) * segLen;
                    float px = side.AlongX ? side.Cx + along : side.Cx;
                    float pz = side.AlongX ? side.Cz : side.Cz + along;
                    bool bridgeMouth = side.AlongX && Mathf.Abs(px) < 1.95f;
                    if (bridgeMouth)
                        continue;

                    // Organic inward/outward meander breaks up the straight rectangular silhouette
                    float wobble = (float)(rng.NextDouble() - 0.5) * 0.52f + Mathf.Sin(along * 0.85f) * 0.28f;
                    if (side.AlongX) pz += wobble * side.InSign;
                    else px += wobble * side.InSign;

                    float top = waterY + 0.08f + (float)rng.NextDouble() * 0.14f;
                    float bottom = waterY - 0.48f;
                    float hBlock = Mathf.Max(0.20f, top - bottom);
                    float len = segLen * (0.68f + (float)rng.NextDouble() * 0.30f);
                    float stoneW = 0.52f + (float)rng.NextDouble() * 0.42f;
                    float yaw = (side.AlongX ? 0f : Mathf.Pi * 0.5f) + (float)(rng.NextDouble() - 0.5) * 0.34f;
                    var rot = Basis.FromEuler(new Vector3((float)(rng.NextDouble() - 0.5) * 0.06f, yaw, (float)(rng.NextDouble() - 0.5) * 0.06f));

                    flagXfs.Add(new Transform3D(rot.ScaledLocal(new Vector3(len, hBlock, stoneW)), new Vector3(px, bottom + hBlock * 0.5f, pz)));
                    if (rng.NextDouble() < 0.60)
                    {
                        mossCapXfs.Add(new Transform3D(rot.ScaledLocal(new Vector3(len * 0.72f, 0.06f, stoneW * 0.72f)), new Vector3(px, top + 0.01f, pz)));
                    }

                    // Interleave natural shoreline boulders right along the water edge to create an organic pool contour
                    if (i % 2 == 0 || rng.NextDouble() < 0.45)
                    {
                        float rx = 0.75f + (float)rng.NextDouble() * 0.65f;
                        float ry = 0.42f + (float)rng.NextDouble() * 0.44f;
                        float rz = 0.72f + (float)rng.NextDouble() * 0.60f;
                        float bIn = (0.18f + (float)rng.NextDouble() * 0.48f) * side.InSign;
                        float bx = side.AlongX ? px : px + bIn;
                        float bz = side.AlongX ? pz + bIn : pz;
                        var bBasis = Basis.FromEuler(new Vector3((float)(rng.NextDouble() - 0.5) * 0.22f, (float)rng.NextDouble() * Mathf.Tau, (float)(rng.NextDouble() - 0.5) * 0.22f))
                            .ScaledLocal(new Vector3(rx, ry, rz));
                        if (rx > 1.12f && sculptedLargeRockMesh != null)
                            largeBoulderXfs.Add(new Transform3D(bBasis, new Vector3(bx, waterY - 0.16f, bz)));
                        else
                            boulderXfs.Add(new Transform3D(bBasis, new Vector3(bx, waterY - 0.14f, bz)));

                        int reedClump = 3 + (i % 3);
                        for (int t = 0; t < reedClump; t++)
                        {
                            float ang = t * 1.35f + i * 0.9f;
                            float rH = 0.45f + (float)rng.NextDouble() * 0.45f;
                            var rBasis = Basis.FromEuler(new Vector3((float)(rng.NextDouble() - 0.5) * 0.30f, ang, (float)(rng.NextDouble() - 0.5) * 0.30f))
                                .ScaledLocal(new Vector3(1f, rH, 1f));
                            reedXfs.Add(new Transform3D(rBasis, new Vector3(bx + Mathf.Cos(ang) * 0.48f, waterY + rH * 0.38f, bz + Mathf.Sin(ang) * 0.48f)));
                        }
                    }
                }
            }

            // Accent rounded corner boulders curving the 4 corners naturally inward
            var cornerClusters = new (float X, float Z, float Sx, float Sy, float Sz)[]
            {
                (-hx + 0.35f, -hz + 0.35f, 1.55f, 0.92f, 1.45f),
                ( hx - 0.35f, -hz + 0.35f, 1.48f, 0.88f, 1.38f),
                (-hx + 0.30f,  hz - 0.30f, 1.62f, 0.95f, 1.50f),
                ( hx - 0.30f,  hz - 0.30f, 1.50f, 0.85f, 1.42f),
                (-hx + 0.55f, -0.35f,      1.25f, 0.72f, 1.35f),
                ( hx - 0.50f,  0.45f,      1.22f, 0.70f, 1.30f),
            };
            for (int cIdx = 0; cIdx < cornerClusters.Length; cIdx++)
            {
                var c = cornerClusters[cIdx];
                var bBasis = Basis.FromEuler(new Vector3(0.08f, cIdx * 1.15f, -0.07f)).ScaledLocal(new Vector3(c.Sx, c.Sy, c.Sz));
                if (sculptedLargeRockMesh != null)
                    largeBoulderXfs.Add(new Transform3D(bBasis, new Vector3(c.X, waterY - 0.18f, c.Z)));
                else
                    boulderXfs.Add(new Transform3D(bBasis, new Vector3(c.X, waterY - 0.16f, c.Z)));
            }

            static void AddBatchedMesh(Node3D target, string name, Mesh mesh, List<Transform3D> xfs)
            {
                if (xfs.Count == 0) return;
                var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = mesh, InstanceCount = xfs.Count };
                for (int i = 0; i < xfs.Count; i++) mm.SetInstanceTransform(i, xfs[i]);
                target.AddChild(new MultiMeshInstance3D { Name = name, Multimesh = mm, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            }

            AddBatchedMesh(rim, "MM_BasinFlagstones", new BoxMesh { Size = Vector3.One, Material = ashlarMat }, flagXfs);
            AddBatchedMesh(rim, "MM_BasinMossCaps", new BoxMesh { Size = Vector3.One, Material = mossFlagMat }, mossCapXfs);
            if (sculptedRockMesh != null)
                AddBatchedMesh(rim, "MM_BasinBoulders", sculptedRockMesh, boulderXfs);
            if (sculptedLargeRockMesh != null)
                AddBatchedMesh(rim, "MM_BasinCornerBoulders", sculptedLargeRockMesh, largeBoulderXfs);
            AddBatchedMesh(rim, "MM_BasinReeds", new CylinderMesh { TopRadius = 0.008f, BottomRadius = 0.025f, Height = 1.0f, RadialSegments = 5, Material = reedMat }, reedXfs);

            root.SetMeta("water_level_y", baseY + waterY);
            root.SetMeta("rim_top_y", baseY + waterY + BasinRimAboveWater);
            root.SetMeta("ground_min_y", innerMin);
            root.SetMeta("ground_max_y", innerMax);
        }

        private PackedScene? ResolveAssetScene(string assetPath)
        {
            if (string.IsNullOrEmpty(assetPath))
                return null;
            if (_sceneCache.TryGetValue(assetPath, out PackedScene? cached))
                return cached;

            PackedScene? scene = null;
            if (assetPath.StartsWith("res://", StringComparison.Ordinal))
                scene = ResourceLoader.Exists(assetPath) ? GD.Load<PackedScene>(assetPath) : null;
            else if (AssetRegistry.Instance is { } reg)
            {
                PackedScene s = reg.Resolve(assetPath, out ResolveTier tier);
                scene = tier == ResolveTier.Capsule ? null : s; // a miss must keep the grey box, never a capsule
            }

            _sceneCache[assetPath] = scene;
            return scene;
        }

        /// <summary>F-183 grey-box block: resolved GLB or one BoxMesh fallback plus an optional billboard name label above it.</summary>
        private void SpawnGreyBlock(UnifiedMapStructureVolume s, Node3D root)
        {
            float top = s.Hover + s.Size.Y;
            bool isDressedScene = _doc.Props != null && _doc.Props.Count > 0;
            Node3D? glb = ResolveAssetScene(s.AssetPath ?? "")?.Instantiate() as Node3D;
            if (glb != null)
            {
                glb.Name = $"Glb_{s.Id}";
                glb.Position = new Vector3(0f, s.Hover, 0f);
                glb.Rotation = new Vector3(0f, s.RotY, 0f);
                EntityView.ApplyAnimeToonShading(glb, EntityKind.Npc, includeOutline: false);
                root.AddChild(glb);
                _occluder?.RegisterPropRoot(glb, Mathf.Max(s.Size.X, s.Size.Z) / 2f, 1f); // without this the 7.1 m tower blocks the camera with no fade
            }
            else
            {
                root.AddChild(new MeshInstance3D
                {
                    Name = $"Block_{s.Id}",
                    Mesh = new BoxMesh { Size = new Vector3(s.Size.X, s.Size.Y, s.Size.Z) },
                    Position = new Vector3(0f, s.Hover + s.Size.Y / 2f, 0f),
                    MaterialOverride = s.Solid ? SolidGreyBlockMaterial : WalkthroughGreyBlockMaterial,
                    Visible = !isDressedScene,
                });
            }
            if (!string.IsNullOrEmpty(s.Label))
            {
                root.AddChild(new Label3D
                {
                    Name = $"Label_{s.Id}",
                    Text = s.Label,
                    Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                    PixelSize = 0.008f,
                    FontSize = 32,
                    OutlineSize = 6,
                    Position = new Vector3(0f, top + 0.35f, 0f),
                    VisibilityRangeEnd = 42.0f,
                    VisibilityRangeEndMargin = 6.0f,
                    VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
                    Visible = !isDressedScene,
                });
            }
        }

        /// <summary>
        /// Stage 4 Declarative <c>ground_id</c> Two-Tier Scatter Engine:
        /// - Tier A (16x16 = 256 virtual sub-cells per 24m chunk, <c>blocksMovement: false</c>):
        ///   Samples <c>groundPalettes[groundId].scatter</c> weights (<c>grass: 0.30, bush: 0.05, pebble: 0.02</c>)
        ///   into chunk-level <see cref="MultiMeshInstance3D"/> batches (1 GPU draw call per asset type, 0 Node3D overhead).
        /// - Tier B (6x6 = 36 stratified sub-cells per 24m chunk, <c>blocksMovement: true</c>):
        ///   Samples canopy trees and boulders (<c>canopy_tree: 0.04, boulder: 0.015</c>) outside route clearance corridors,
        ///   spawning LOS-fading <see cref="Node3D"/>s and registering deterministic colliders in the O(1) spatial hash grid.
        /// </summary>
        private void AddDeterministicProceduralClutter(
            Vector2I coord,
            Node3D chunkNode,
            Dictionary<string, List<Transform3D>> batches,
            ref int spawnedNodeProps)
        {
            int density = ProceduralClutterPerChunk;
            if (density <= 0)
                return;

            float densityScale = Mathf.Clamp(density / 48.0f, 0.1f, 3.0f);
            float halfW = _doc.HalfWidthWorld(1.0f) - 2.0f;
            float halfH = _doc.HalfHeightWorld(1.0f) - 2.0f;
            Rect2 rect = GetChunkWorldRect(coord);
            int seed = _doc.Seed;

            // --- TIER A: 16x16 Micro Ground Cover Grid (blocksMovement == false -> GPU MultiMeshInstance3D) ---
            const int tierAGrid = 16;
            float cellW = rect.Size.X / tierAGrid;
            float cellH = rect.Size.Y / tierAGrid;

            for (int gz = 0; gz < tierAGrid; gz++)
            {
                for (int gx = 0; gx < tierAGrid; gx++)
                {
                    int slotIdx = gz * tierAGrid + gx;
                    uint hPos = HashChunkItem(seed, coord.X, coord.Y, slotIdx);
                    float uJit = ((hPos & 0xFFFFu) / 65535.0f);
                    float vJit = (((hPos >> 16) & 0xFFFFu) / 65535.0f);

                    float wx = rect.Position.X + (gx + uJit) * cellW;
                    float wz = rect.Position.Y + (gz + vJit) * cellH;

                    if (Mathf.Abs(wx) > halfW || Mathf.Abs(wz) > halfH || IsInsideWaterBasin(wx, wz))
                        continue;

                    string groundId = _doc.ResolveGroundIdAt(wx, wz, out _, out float minRouteEdgeDist);
                    if (!_doc.GroundPalettes.TryGetValue(groundId, out var palette) || palette.Scatter.Count == 0)
                        continue;

                    int layerIdx = 0;
                    foreach (var (ruleName, rule) in palette.Scatter)
                    {
                        layerIdx++;
                        var enabledAssets = rule.GetEnabledAssets();
                        if (rule.BlocksMovement || rule.Weight <= 0.0005f || enabledAssets.Count == 0)
                            continue;

                        if (string.Equals(rule.Placement, "edge_only", StringComparison.OrdinalIgnoreCase) &&
                            minRouteEdgeDist > 0.95f)
                        {
                            continue;
                        }

                        uint hRoll = HashChunkItem(seed ^ (layerIdx * 7919), coord.X, coord.Y, slotIdx);
                        float roll = (hRoll & 0xFFFFu) / 65535.0f;
                        float effectiveWeight = Mathf.Clamp(rule.Weight * densityScale, 0f, 0.95f);
                        if (roll >= effectiveWeight)
                            continue;

                        string assetPath = enabledAssets[(int)((hRoll >> 16) % (uint)enabledAssets.Count)];
                        // Clover South Gate renders a 16,000+ curved 3D Genshin grass carpet via HuntingZoneV3Lookdev;
                        // suppress legacy flat grass-clump procedural cards so they never clash or add draw calls.
                        if (IsLegacyCloverLookdev &&
                            assetPath.Contains("grass", StringComparison.OrdinalIgnoreCase))
                        {
                            continue;
                        }
                        float minS = rule.ScaleRange != null && rule.ScaleRange.Length >= 1 ? rule.ScaleRange[0] : 0.65f;
                        float maxS = rule.ScaleRange != null && rule.ScaleRange.Length >= 2 ? rule.ScaleRange[1] : 0.95f;
                        float sLerp = ((hRoll >> 8) & 0xFFu) / 255.0f;
                        float scale = Mathf.Lerp(minS, maxS, sLerp);
                        float rotY = (hRoll & 0xFFu) / 255.0f * Mathf.Tau;
                        float groundY = TerrainElevation.SampleBaseTerrainHeight(wx, wz, _doc);

                        if (!batches.TryGetValue(assetPath, out var list))
                        {
                            list = new List<Transform3D>();
                            batches[assetPath] = list;
                        }

                        Basis basis = Basis.FromEuler(new Vector3(0f, rotY, 0f)).Scaled(Vector3.One * scale);
                        list.Add(new Transform3D(basis, new Vector3(wx, groundY, wz)));
                        break; // Maximum 1 micro instance per 1.5m sub-cell
                    }
                }
            }

            // --- TIER B: 6x6 Stratified Macro Canopy / Collider Grid (blocksMovement == true -> LOS-fading Node3D + Spatial Grid) ---
            const int tierBGrid = 6;
            float macroCellW = rect.Size.X / tierBGrid;
            float macroCellH = rect.Size.Y / tierBGrid;

            for (int tz = 0; tz < tierBGrid; tz++)
            {
                for (int tx = 0; tx < tierBGrid; tx++)
                {
                    int slotIdx = 1000 + tz * tierBGrid + tx;
                    uint hPos = HashChunkItem(seed ^ 0x13579BDF, coord.X, coord.Y, slotIdx);
                    float uJit = 0.15f + 0.70f * ((hPos & 0xFFFFu) / 65535.0f);
                    float vJit = 0.15f + 0.70f * (((hPos >> 16) & 0xFFFFu) / 65535.0f);

                    float wx = rect.Position.X + (tx + uJit) * macroCellW;
                    float wz = rect.Position.Y + (tz + vJit) * macroCellH;

                    if (Mathf.Abs(wx) > halfW || Mathf.Abs(wz) > halfH || IsInsideWaterBasin(wx, wz))
                        continue;

                    string groundId = _doc.ResolveGroundIdAt(wx, wz, out bool inRouteClearance, out _);
                    if (inRouteClearance)
                        continue;

                    if (!_doc.GroundPalettes.TryGetValue(groundId, out var palette) || palette.ClearColliders || palette.Scatter.Count == 0)
                        continue;

                    int layerIdx = 0;
                    foreach (var (ruleName, rule) in palette.Scatter)
                    {
                        layerIdx++;
                        var enabledAssets = rule.GetEnabledAssets();
                        if (!rule.BlocksMovement || rule.Weight <= 0.0005f || enabledAssets.Count == 0)
                            continue;

                        uint hRoll = HashChunkItem(seed ^ (layerIdx * 104729), coord.X, coord.Y, slotIdx);
                        float roll = (hRoll & 0xFFFFu) / 65535.0f;
                        // Scale weight from 1.5m density to 4.0m macro cell area (~3.2x)
                        float effectiveWeight = Mathf.Clamp(rule.Weight * 3.2f * densityScale, 0f, 0.85f);
                        if (roll >= effectiveWeight)
                            continue;

                        string assetPath = enabledAssets[(int)((hRoll >> 16) % (uint)enabledAssets.Count)];
                        // Clover South Gate renders a 16,000+ curved 3D Genshin grass carpet via HuntingZoneV3Lookdev;
                        // suppress legacy flat grass-clump procedural cards so they never clash or add draw calls.
                        if (IsLegacyCloverLookdev &&
                            assetPath.Contains("grass", StringComparison.OrdinalIgnoreCase))
                        {
                            continue;
                        }
                        float minS = rule.ScaleRange != null && rule.ScaleRange.Length >= 1 ? rule.ScaleRange[0] : 1.05f;
                        float maxS = rule.ScaleRange != null && rule.ScaleRange.Length >= 2 ? rule.ScaleRange[1] : 1.45f;
                        float sLerp = ((hRoll >> 8) & 0xFFu) / 255.0f;
                        float scale = Mathf.Lerp(minS, maxS, sLerp);
                        float rotY = (hRoll & 0xFFu) / 255.0f * Mathf.Tau;
                        float groundY = TerrainElevation.SampleBaseTerrainHeight(wx, wz, _doc);

                        string detId = $"proc_{ruleName}_{coord.X}_{coord.Y}_{tx}_{tz}";
                        var synthProp = new UnifiedMapProp
                        {
                            Id = detId,
                            AssetPath = assetPath,
                            X = wx,
                            Y = groundY,
                            Z = wz,
                            RotY = rotY,
                            Scale = scale,
                            BlocksMovement = true,
                            ColliderHalfExtent = rule.ColliderHalfExtent
                        };

                        if (SpawnSinglePropIntoChunk(synthProp, chunkNode, groundY))
                        {
                            spawnedNodeProps++;
                            float halfWorld = Mathf.Max(0.28f, rule.ColliderHalfExtent * scale * 0.65f);
                            _doc.IndexProceduralObstacleInSpatialGrid(detId, wx, wz, halfWorld, groundY);
                        }
                        break; // Maximum 1 macro tree/boulder per 4m cell
                    }
                }
            }
        }

        private static uint HashChunkItem(int seed, int cx, int cz, int index)
        {
            uint h = 2166136261u ^ (uint)seed;
            h = (h ^ (uint)cx) * 16777619u;
            h = (h ^ (uint)cz) * 16777619u;
            h = (h ^ (uint)index) * 16777619u;
            h ^= h >> 13;
            h *= 0x5bd1e995u;
            h ^= h >> 15;
            return h;
        }

        public Mesh? ResolvePrototypeMesh(string assetPath)
        {
            if (_meshPrototypeCache.TryGetValue(assetPath, out Mesh? cached))
                return cached;

            PackedScene? scene = ResolveAssetScene(assetPath);

            Mesh? extracted = null;
            if (scene?.Instantiate() is Node3D tempRoot)
            {
                EntityView.ApplyAnimeToonShading(tempRoot, EntityKind.Npc, includeOutline: false);
                MeshInstance3D? firstMeshInst = FindFirstMeshInstance(tempRoot);
                if (firstMeshInst?.Mesh != null)
                {
                    extracted = (Mesh)firstMeshInst.Mesh.Duplicate();
                    Material? matOverride = firstMeshInst.MaterialOverride ?? firstMeshInst.GetSurfaceOverrideMaterial(0);
                    if (matOverride != null && extracted.GetSurfaceCount() > 0)
                    {
                        extracted.SurfaceSetMaterial(0, matOverride);
                    }
                }
                tempRoot.Free();
            }

            _meshPrototypeCache[assetPath] = extracted;
            return extracted;
        }

        private static MeshInstance3D? FindFirstMeshInstance(Node node)
        {
            if (node is MeshInstance3D mi && mi.Mesh != null)
                return mi;

            foreach (Node child in node.GetChildren())
            {
                var found = FindFirstMeshInstance(child);
                if (found != null)
                    return found;
            }
            return null;
        }

        private void RecountActiveStats()
        {
            int nodeProps = 0;
            int gpuInsts = 0;
            int gpuBatches = 0;
            foreach (var kv in _loadedChunkNodes)
            {
                if (!GodotObject.IsInstanceValid(kv.Value))
                    continue;
                nodeProps += (int)kv.Value.GetMeta("node_prop_count", 0);
                gpuInsts += (int)kv.Value.GetMeta("gpu_instance_count", 0);
                gpuBatches += (int)kv.Value.GetMeta("gpu_batch_count", 0);
            }
            _loadedPropCount = nodeProps;
            _activeGpuInstanceCount = gpuInsts;
            _activeMultiMeshBatchCount = gpuBatches;
        }

        private bool SpawnSinglePropIntoChunk(UnifiedMapProp prop, Node3D chunkNode, float groundY)
        {
            if (IsLegacyCloverLookdev)
            {
                // Trees & bushes are GPU-instanced in HuntingZoneV3Lookdev.BuildBatchedCloverFlora (6 MultiMesh draw calls);
                // keep the lightweight Node3D marker in the chunk so prop IDs & ground-delta probes stay 100% intact.
                if (HuntingZoneV3Lookdev.IsBatchedV3FloraProp(prop.AssetPath))
                {
                    var marker = new Node3D
                    {
                        Name = prop.Id,
                        Position = new Vector3(prop.X, groundY, prop.Z),
                        Rotation = new Vector3(0f, prop.RotY, 0f),
                    };
                    chunkNode.AddChild(marker);
                    return true;
                }

                Node3D? v3Instance = HuntingZoneV3Lookdev.TryCreateV3PropVisual(prop);
                if (v3Instance != null)
                {
                    v3Instance.Name = prop.Id;
                    v3Instance.Position = new Vector3(prop.X, groundY, prop.Z);
                    v3Instance.Rotation = new Vector3(0f, prop.RotY, 0f);
                    v3Instance.Scale = Vector3.One;
                    chunkNode.AddChild(v3Instance);
                    _occluder?.RegisterPropRoot(v3Instance, prop.ColliderHalfExtent, prop.Scale);
                    return true;
                }
            }

            PackedScene? scene = ResolveAssetScene(prop.AssetPath);

            if (scene?.Instantiate() is Node3D instance)
            {
                instance.Name = prop.Id;
                instance.Position = new Vector3(prop.X, groundY, prop.Z);
                instance.Rotation = new Vector3(0f, prop.RotY, 0f);
                instance.Scale = Vector3.One * prop.Scale;
                EntityView.ApplyAnimeToonShading(instance, EntityKind.Npc, includeOutline: false);
                if (IsLegacyCloverLookdev)
                {
                    if (IsLowShadowClutter(prop.AssetPath))
                        DisableShadowsRecursive(instance);
                    if (prop.AssetPath is "env:maro-retaining-wall-arch" or "env:maro-wall-straight" or "env:maro-wall-corner" or "env:maro-terrace-stairs")
                        HuntingZoneV3Lookdev.WarmWeatheredStoneMaterials(instance);
                }
                chunkNode.AddChild(instance);

                _occluder?.RegisterPropRoot(instance, prop.ColliderHalfExtent, prop.Scale);
                return true;
            }
            return false;
        }

        private static bool IsLowShadowClutter(string assetPath) => assetPath is
            "env:maro-rock-small" or "env:maro-rock-medium" or "env:maro-rock-large" or
            "env:maro-fence-post" or "env:maro-fence-panel" or
            "env:maro-curb-straight" or "env:maro-ivy-wall-vine" or
            "env:maro-barrel" or "env:maro-crate" or "env:maro-oil-jar" or
            "env:maro-planter-box-flowers" or "env:maro-bench" or
            "env:maro-lantern-post" or "env:maro-old-lantern" or
            "env:maro-sign-board" or "env:maro-terrace-stairs";

        private static void DisableShadowsRecursive(Node node)
        {
            if (node is GeometryInstance3D gi)
                gi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            foreach (Node ch in node.GetChildren())
                DisableShadowsRecursive(ch);
        }
    }
}
