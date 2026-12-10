using System;
using System.Collections.Generic;
using AtlasWorld.Client.Content;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Generic scene-first zone loader: instances <see cref="UnifiedMapDocument.VisualScene"/>, hydrates every
    /// <see cref="ZoneAssetAnchor"/> through <see cref="AssetRegistry"/> and snaps anchors to the shared terrain.
    /// Zone specifics live in the authored scene and map JSON, never in this class.
    /// </summary>
    public static class HuntingZoneSceneLoader
    {
        public const string BiomeMetaKey = "biome_id";
        /// <summary>Node metadata flag: the node's geometry gets <see cref="WalkableSurfaceLayer"/> colliders that grounding samples.</summary>
        public const string WalkableSurfaceMetaKey = "walkable_surface";
        /// <summary>Node metadata flag: the node's footprint joins <see cref="Handle.ScatterExclusions"/> even when it has no collider.</summary>
        public const string ScatterExclusionMetaKey = "scatter_exclusion";
        public const uint SolidPropLayer = 1u << 0;
        public const uint WalkableSurfaceLayer = 1u << 4;
        /// <summary>Camera-only blockers (foliage canopies): the third-person camera pulls in, the avatar walks through.</summary>
        public const uint CameraBlockerLayer = 1u << 5;
        public const uint CameraCollisionMask = SolidPropLayer | WalkableSurfaceLayer | CameraBlockerLayer;
        private const string PbrCalibratorPath = "res://src/World/PropPbrCalibrator.gd";
        private const float FootprintMarginM = 0.15f;
        private const float CameraBlockerMinHeightM = 0.5f;
        private static readonly string[] FoliageSurfaceWords = { "leaf", "foliage", "canopy", "grass", "clover", "ivy", "flower", "blossom" };
        private static readonly Dictionary<string, bool> FoliageById = new(StringComparer.Ordinal);
        private static GDScript? _pbrCalibrator;

        public sealed class Handle : IDisposable
        {
            public Node3D Root { get; }
            public int HydratedCount { get; internal set; }
            public int ProxyCount { get; internal set; }
            public int BatchedCount { get; internal set; }
            public int BatchCount { get; internal set; }
            /// <summary>The map's <c>biomeId</c> kit, or null when the map declares none.</summary>
            public BiomeKit? Biome { get; internal set; }
            /// <summary>World-space footprints procedural grass and scatter must stay out of (roads are excluded separately by margin).</summary>
            public List<Aabb> ScatterExclusions { get; } = new();

            internal Handle(Node3D root) => Root = root;

            public void Dispose()
            {
                if (!GodotObject.IsInstanceValid(Root))
                    return;
                Root.GetParent()?.RemoveChild(Root);
                Root.QueueFree();
            }
        }

        public static Handle Load(UnifiedMapDocument doc, Node parent)
        {
            string path = doc.VisualScene?.Trim() ?? "";
            if (!path.StartsWith("res://", StringComparison.Ordinal))
                throw new InvalidOperationException($"map '{doc.MapId}' visualScene '{path}' must be a res:// scene");
            PackedScene? scene = ResourceLoader.Exists(path) ? GD.Load<PackedScene>(path) : null;
            if (scene == null)
                throw new InvalidOperationException($"map '{doc.MapId}' visualScene '{path}' cannot be loaded");
            return Load(doc, parent, scene);
        }

        public static Handle Load(UnifiedMapDocument doc, Node parent, PackedScene scene)
        {
            if (!parent.IsInsideTree())
                throw new InvalidOperationException("HuntingZoneSceneLoader needs a parent inside the scene tree to snap anchors");
            if (scene.Instantiate() is not Node3D root)
                throw new InvalidOperationException($"map '{doc.MapId}' visualScene root must be a Node3D");

            BiomeKit? biome = null;
            if (!string.IsNullOrWhiteSpace(doc.BiomeId))
            {
                root.SetMeta(BiomeMetaKey, doc.BiomeId.Trim());
                biome = BiomeKit.Load(doc.BiomeId);
            }

            parent.AddChild(root);
            var handle = new Handle(root) { Biome = biome };
            try
            {
                var anchors = new List<ZoneAssetAnchor>();
                CollectAnchors(root, anchors);
                var batcher = new ZoneAssetBatcher(biome);
                foreach (var anchor in anchors)
                {
                    if (Hydrate(anchor, doc, batcher, biome, root, handle.ScatterExclusions))
                        handle.HydratedCount++;
                    else
                        handle.ProxyCount++;
                }
                AddFlaggedNodes(root, handle.ScatterExclusions);
                if (biome != null)
                    BiomeGrassCarpet.Scatter(doc, biome, batcher, handle.ScatterExclusions);
                handle.BatchedCount = batcher.InstanceCount;
                handle.BatchCount = batcher.Flush(root);
                if (biome != null && BiomeGrassCarpet.Build(doc, biome, handle.ScatterExclusions) is { } grass)
                    root.AddChild(grass);
            }
            catch
            {
                handle.Dispose();
                throw;
            }

            GD.Print($"[HuntingZoneSceneLoader] map={doc.MapId} scene={scene.ResourcePath} hydrated={handle.HydratedCount} proxies={handle.ProxyCount} batched={handle.BatchedCount} batches={handle.BatchCount} exclusions={handle.ScatterExclusions.Count} biome={doc.BiomeId ?? "-"}");
            return handle;
        }

        private static void CollectAnchors(Node node, List<ZoneAssetAnchor> into)
        {
            foreach (Node child in node.GetChildren())
            {
                if (child is ZoneAssetAnchor anchor)
                    into.Add(anchor);
                CollectAnchors(child, into);
            }
        }

        /// <summary>Returns true when a real asset was hydrated, false when the labeled debug proxy was used.</summary>
        private static bool Hydrate(ZoneAssetAnchor anchor, UnifiedMapDocument doc, ZoneAssetBatcher batcher, BiomeKit? biome, Node3D root,
            List<Aabb> exclusions)
        {
            if (anchor.SnapToTerrain)
            {
                Vector3 gp = anchor.GlobalPosition;
                anchor.GlobalPosition = new Vector3(gp.X, TerrainElevation.SampleBaseTerrainHeight(gp.X, gp.Z, doc) + anchor.TerrainOffsetY, gp.Z);
            }

            string id = anchor.ManifestId?.Trim() ?? "";
            PackedScene? scene = ResolveScene(id);
            bool foliage = scene != null && IsFoliage(id, scene, biome);
            if (scene != null && anchor.Batch)
            {
                Aabb batched = batcher.Add(id, scene, anchor, root);
                AddCollider(anchor, batched);
                if (IsFlagged(anchor, WalkableSurfaceMetaKey))
                    AddBody(anchor, "WalkableSurface", WalkableSurfaceLayer, new CollisionShape3D { Shape = new BoxShape3D { Size = batched.Size }, Position = batched.GetCenter() });
                AddFootprint(anchor, batched, foliage ? batched : null, exclusions);
                return true;
            }
            if (scene != null && anchor.ApplyPbrCalibration)
                scene = Calibrated(scene);

            Node3D? visual = scene?.Instantiate() as Node3D;
            bool hydrated = visual != null;
            if (visual == null)
            {
                GD.PushWarning($"[HuntingZoneSceneLoader] '{anchor.GetPath()}' manifestId '{id}' unresolved; using debug proxy");
                visual = BuildProxy(id);
            }
            visual.Scale *= anchor.UniformScale;
            anchor.AddChild(visual);
            if (hydrated && ZoneAssetBatcher.IsCleanKit(id))
                HuntingZoneV3Lookdev.ApplyCleanKitMaterials(visual);
            if (hydrated && biome?.FoliageMaterialFor(id) is { } foliageMaterial)
                ApplyFoliage(visual, foliageMaterial);
            if (hydrated)
                StartSpin(anchor, visual);

            Aabb local = LocalVisualAabb(anchor, visual);
            AddCollider(anchor, local);
            if (IsFlagged(anchor, WalkableSurfaceMetaKey))
                AddWalkableTrimesh(root, anchor);
            if (hydrated || IsFlagged(anchor, ScatterExclusionMetaKey))
                AddFootprint(anchor, local, foliage ? MergedMeshAabb(anchor.GlobalTransform.AffineInverse(), visual, ZoneAssetBatcher.IsLeafMesh) ?? local : null, exclusions);
            return hydrated;
        }

        private const float TreeMinHeightM = 2.5f;
        private const float TreeTrunkFraction = 0.4f;
        private const float TreeTrunkMinHalfM = 0.3f;

        /// <summary>
        /// Solid props exclude their whole footprint; foliage only a small trunk core (grass grows under a canopy) and
        /// gets a camera-only canopy box so the third-person camera pulls in front of leaves instead of through them.
        /// </summary>
        private static void AddFootprint(ZoneAssetAnchor anchor, Aabb local, Aabb? canopy, List<Aabb> exclusions)
        {
            Aabb footprint = local;
            if (canopy is { } leaves)
            {
                Vector3 mid = local.GetCenter();
                float half = Mathf.Clamp(0.15f * Mathf.Min(local.Size.X, local.Size.Z), 0.1f, 0.35f);
                if (leaves.Size.Y >= CameraBlockerMinHeightM)
                {
                    // Kit trees are one mesh with bark through the branches, so materials can't split crown from trunk.
                    // A tree's crown box starts at 40% height and a core column carries the trunk; otherwise an avatar under
                    // the canopy stands inside one ground-to-top box, the pullback sweeps past it and parks behind the bark.
                    float crownBottom = local.Size.Y >= TreeMinHeightM ? Mathf.Max(leaves.Position.Y, local.Position.Y + TreeTrunkFraction * local.Size.Y) : leaves.Position.Y;
                    var crown = new Aabb(new Vector3(leaves.Position.X, crownBottom, leaves.Position.Z), new Vector3(leaves.Size.X, leaves.End.Y - crownBottom, leaves.Size.Z));
                    AddBody(anchor, "CameraBlocker", CameraBlockerLayer, new CollisionShape3D { Shape = new BoxShape3D { Size = crown.Size }, Position = crown.GetCenter() });
                    float trunkH = crownBottom - local.Position.Y;
                    if (trunkH > 0.3f)
                    {
                        float r = Mathf.Max(half, TreeTrunkMinHalfM);
                        AddBody(anchor, "CameraBlockerTrunk", CameraBlockerLayer, new CollisionShape3D
                        {
                            Shape = new BoxShape3D { Size = new Vector3(r * 2f, trunkH, r * 2f) },
                            Position = new Vector3(mid.X, local.Position.Y + trunkH * 0.5f, mid.Z),
                        });
                    }
                }
                if (!IsFlagged(anchor, ScatterExclusionMetaKey))
                {
                    footprint = new Aabb(new Vector3(mid.X - half, local.Position.Y, mid.Z - half), new Vector3(half * 2f, local.Size.Y, half * 2f));
                }
            }
            exclusions.Add((anchor.GlobalTransform * footprint).Grow(FootprintMarginM));
        }

        /// <summary>Foliage = the biome tints it as foliage, or any surface material is leaf/grass/flower-like.</summary>
        private static bool IsFoliage(string id, PackedScene scene, BiomeKit? biome)
        {
            if (biome?.FoliageMaterialFor(id) != null)
                return true;
            // shortcut: a planter is a solid box that happens to carry flower surfaces; add a meta flag if more such props appear.
            if (id.Contains("planter", StringComparison.Ordinal))
                return false;
            if (FoliageById.TryGetValue(id, out bool known))
                return known;
            bool found = HasFoliageSurface(scene, 0);
            FoliageById[id] = found;
            return found;
        }

        /// <summary>
        /// Reads mesh surface materials from the packed <see cref="SceneState"/>: instantiating and freeing a probe copy
        /// left child wrappers for the .NET finalizer to dispose after free (SIGBUS in FinalizeAllObjects).
        /// </summary>
        private static bool HasFoliageSurface(PackedScene scene, int depth)
        {
            SceneState state = scene.GetState();
            for (int n = 0; n < state.GetNodeCount(); n++)
            {
                if (depth < 4 && state.GetNodeInstance(n) is { } nested && HasFoliageSurface(nested, depth + 1))
                    return true;
                for (int p = 0; p < state.GetNodePropertyCount(n); p++)
                {
                    Variant value = state.GetNodePropertyValue(n, p);
                    if (value.VariantType != Variant.Type.Object)
                        continue;
                    if (value.AsGodotObject() is Mesh mesh)
                    {
                        for (int si = 0; si < mesh.GetSurfaceCount(); si++)
                            if (IsFoliageName(mesh.SurfaceGetMaterial(si)?.ResourceName))
                                return true;
                    }
                    else if (value.AsGodotObject() is Material mat && IsFoliageName(mat.ResourceName))
                        return true;
                }
            }
            return false;
        }

        private static bool IsFoliageName(string? name)
        {
            string lower = (name ?? "").ToLowerInvariant();
            return Array.Exists(FoliageSurfaceWords, w => lower.Contains(w, StringComparison.Ordinal));
        }

        private static bool IsFlagged(Node node, string key) => node.HasMeta(key) && node.GetMeta(key).AsBool();

        /// <summary>Non-anchor nodes flagged <see cref="WalkableSurfaceMetaKey"/> or <see cref="ScatterExclusionMetaKey"/>.</summary>
        private static void AddFlaggedNodes(Node3D root, List<Aabb> exclusions)
        {
            var flagged = new List<Node3D>();
            var stack = new Stack<Node>();
            stack.Push(root);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                if (n is Node3D n3 && n is not ZoneAssetAnchor && (IsFlagged(n, WalkableSurfaceMetaKey) || IsFlagged(n, ScatterExclusionMetaKey)))
                    flagged.Add(n3);
                foreach (Node c in n.GetChildren())
                    stack.Push(c);
            }

            Transform3D toRoot = root.GlobalTransform.AffineInverse();
            foreach (Node3D node in flagged)
            {
                bool walkable = IsFlagged(node, WalkableSurfaceMetaKey);
                if (node is MultiMeshInstance3D { Multimesh: { Mesh: { } mesh } mm } mmi)
                {
                    Aabb box = mesh.GetAabb();
                    StaticBody3D? body = walkable ? NewBody($"WalkableSurface_{node.Name}", WalkableSurfaceLayer) : null;
                    for (int i = 0; i < mm.InstanceCount; i++)
                    {
                        Transform3D world = mmi.GlobalTransform * mm.GetInstanceTransform(i);
                        exclusions.Add((world * box).Grow(FootprintMarginM));
                        if (body == null)
                            continue;
                        // Scale goes into the box size and the shape keeps rotation only: physics shapes reject non-uniform scale.
                        Transform3D rel = toRoot * world;
                        body.AddChild(new CollisionShape3D
                        {
                            Shape = new BoxShape3D { Size = (box.Size * rel.Basis.Scale).Abs() },
                            Transform = new Transform3D(rel.Basis.Orthonormalized(), rel * box.GetCenter()),
                        });
                    }
                    if (body != null)
                        root.AddChild(body);
                    continue;
                }
                if (MergedMeshAabb(Transform3D.Identity, node, null) is { } footprint)
                    exclusions.Add(footprint.Grow(FootprintMarginM));
                else
                    GD.PushWarning($"[HuntingZoneSceneLoader] '{node.GetPath()}' is flagged but has no meshes");
                if (walkable)
                    AddWalkableTrimesh(root, node);
            }
        }

        /// <summary>One concave body of every mesh under <paramref name="node"/>, faces baked into zone-root space (scale-safe).</summary>
        private static void AddWalkableTrimesh(Node3D root, Node3D node)
        {
            Transform3D toRoot = root.GlobalTransform.AffineInverse();
            var faces = new List<Vector3>();
            var stack = new Stack<Node>();
            stack.Push(node);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                if (n is MeshInstance3D { Mesh: { } mesh } mi)
                {
                    Transform3D rel = toRoot * mi.GlobalTransform;
                    foreach (Vector3 v in mesh.GetFaces())
                        faces.Add(rel * v);
                }
                foreach (Node c in n.GetChildren())
                    stack.Push(c);
            }
            if (faces.Count == 0)
            {
                GD.PushWarning($"[HuntingZoneSceneLoader] '{node.GetPath()}' is walkable_surface but has no meshes; no collider");
                return;
            }
            StaticBody3D body = NewBody($"WalkableSurface_{node.Name}", WalkableSurfaceLayer);
            body.AddChild(new CollisionShape3D { Shape = new ConcavePolygonShape3D { Data = faces.ToArray() } });
            root.AddChild(body);
        }

        private static StaticBody3D NewBody(string name, uint layer) =>
            new() { Name = name, CollisionLayer = layer, CollisionMask = 0 };

        private static void AddBody(Node3D parent, string name, uint layer, CollisionShape3D shape)
        {
            StaticBody3D body = NewBody(name, layer);
            body.AddChild(shape);
            parent.AddChild(body);
        }

        private static void ApplyFoliage(Node visual, ShaderMaterial foliage)
        {
            foreach (Node n in visual.FindChildren("*", nameof(MeshInstance3D), true, false))
            {
                if (n is MeshInstance3D { Mesh: { } mesh } mi && ZoneAssetBatcher.IsLeafMesh(mesh))
                    mi.MaterialOverride = ZoneAssetBatcher.FoliageFor(foliage, mesh);
            }
        }

        private static void StartSpin(ZoneAssetAnchor anchor, Node3D visual)
        {
            string name = anchor.SpinChildName?.Trim() ?? "";
            if (name.Length == 0 || anchor.SpinRadPerSec == 0f)
                return;
            if (visual.FindChild(name, true, false) is not Node3D rotor)
                throw new InvalidOperationException($"ZoneAssetAnchor '{anchor.GetPath()}' SpinChildName '{name}' not found in '{anchor.ManifestId}'");
            // Rotation order YXZ applies Z innermost, so tweening rotation:z spins the rotor about its own local Z.
            anchor.CreateTween().SetLoops()
                .TweenProperty(rotor, "rotation:z", Mathf.Sign(anchor.SpinRadPerSec) * Mathf.Tau, Mathf.Tau / Mathf.Abs(anchor.SpinRadPerSec))
                .AsRelative();
        }

        internal static PackedScene? ResolveScene(string id)
        {
            if (id.StartsWith("res://", StringComparison.Ordinal))
            {
                string path = id.Split('#')[0];
                return ResourceLoader.Exists(path) ? GD.Load<PackedScene>(path) : null;
            }
            if (id.Length == 0 || AssetRegistry.Instance is not { } reg)
                return null;
            PackedScene scene = reg.Resolve(id, out ResolveTier tier);
            return tier == ResolveTier.Capsule ? null : scene;
        }

        internal static PackedScene Calibrated(PackedScene scene)
        {
            _pbrCalibrator ??= GD.Load<GDScript>(PbrCalibratorPath)
                ?? throw new InvalidOperationException($"{PbrCalibratorPath} failed to load");
            return _pbrCalibrator.Call("calibrated_scene", scene, scene.ResourcePath).As<PackedScene>()
                ?? throw new InvalidOperationException($"calibrated_scene returned null for {scene.ResourcePath}");
        }

        private static Node3D BuildProxy(string id)
        {
            var proxy = new Node3D { Name = "ZoneAssetProxy" };
            proxy.AddChild(new MeshInstance3D
            {
                Name = "ProxyBox",
                Mesh = new BoxMesh { Size = new Vector3(0.6f, 0.6f, 0.6f) },
                Position = new Vector3(0f, 0.3f, 0f),
                MaterialOverride = new StandardMaterial3D { AlbedoColor = new Color(1f, 0.2f, 0.8f) },
            });
            proxy.AddChild(new Label3D
            {
                Name = "ProxyLabel",
                Text = id.Length == 0 ? "(no manifestId)" : id,
                Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
                Position = new Vector3(0f, 1.0f, 0f),
                PixelSize = 0.004f,
            });
            return proxy;
        }

        private static void AddCollider(ZoneAssetAnchor anchor, Aabb box)
        {
            string kind = anchor.ColliderShape?.Trim().ToLowerInvariant() ?? "";
            if (kind.Length == 0)
                return;

            Shape3D shape = kind switch
            {
                "box" => new BoxShape3D { Size = box.Size },
                "cylinder" => new CylinderShape3D { Radius = Mathf.Max(box.Size.X, box.Size.Z) * 0.5f, Height = box.Size.Y },
                _ => throw new InvalidOperationException($"ZoneAssetAnchor '{anchor.GetPath()}' has unsupported ColliderShape '{anchor.ColliderShape}' (use \"box\" or \"cylinder\")"),
            };

            var body = new StaticBody3D { Name = "ZoneAssetCollider" };
            body.AddChild(new CollisionShape3D { Shape = shape, Position = box.GetCenter() });
            anchor.AddChild(body);
        }

        internal static Aabb LocalVisualAabb(Node3D anchor, Node3D visual)
        {
            if (MergedMeshAabb(anchor.GlobalTransform.AffineInverse(), visual, null) is { } found)
                return found;
            GD.PushWarning($"[HuntingZoneSceneLoader] '{anchor.GetPath()}' has no meshes; collider uses a 1 m box");
            return new Aabb(new Vector3(-0.5f, 0f, -0.5f), Vector3.One);
        }

        /// <summary>Merged bounds of the meshes under <paramref name="from"/> (optionally only those passing <paramref name="include"/>), in <paramref name="toSpace"/> * global space.</summary>
        private static Aabb? MergedMeshAabb(Transform3D toSpace, Node from, Func<Mesh, bool>? include)
        {
            Aabb? merged = null;
            var stack = new Stack<Node>();
            stack.Push(from);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                if (n is MeshInstance3D vi && (include == null || (vi.Mesh is { } mesh && include(mesh))))
                {
                    Aabb box = (toSpace * vi.GlobalTransform) * vi.GetAabb();
                    merged = merged is { } m ? m.Merge(box) : box;
                }
                foreach (Node c in n.GetChildren())
                    stack.Push(c);
            }
            return merged;
        }
    }
}
