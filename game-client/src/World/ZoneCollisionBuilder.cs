using System;
using System.Collections.Generic;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Walkable-zone contract colliders and scatter exclusions for <see cref="HuntingZoneSceneLoader"/>: walkable surface
    /// bodies, camera-only foliage blockers and the footprints procedural grass stays out of (docs/walkable-zone-contract.md).
    /// </summary>
    internal static class ZoneCollisionBuilder
    {
        internal const float FootprintMarginM = 0.15f;
        internal const float CameraBlockerMinHeightM = 0.5f;
        private static readonly string[] FoliageSurfaceWords = { "leaf", "foliage", "canopy", "grass", "clover", "ivy", "flower", "blossom" };
        private static readonly Dictionary<string, bool> FoliageById = new(StringComparer.Ordinal);

        internal const float TreeMinHeightM = 2.5f;
        internal const float TreeTrunkFraction = 0.4f;
        internal const float TreeTrunkMinHalfM = 0.3f;

        /// <summary>
        /// Solid props exclude their whole footprint; foliage only a small trunk core (grass grows under a canopy) and
        /// gets a camera-only canopy box so the third-person camera pulls in front of leaves instead of through them.
        /// </summary>
        internal static void AddFootprint(ZoneAssetAnchor anchor, Aabb local, Aabb? canopy, List<Aabb> exclusions)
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
                    AddBody(anchor, "CameraBlocker", HuntingZoneSceneLoader.CameraBlockerLayer, new CollisionShape3D { Shape = new BoxShape3D { Size = crown.Size }, Position = crown.GetCenter() });
                    float trunkH = crownBottom - local.Position.Y;
                    if (trunkH > 0.3f)
                    {
                        float r = Mathf.Max(half, TreeTrunkMinHalfM);
                        AddBody(anchor, "CameraBlockerTrunk", HuntingZoneSceneLoader.CameraBlockerLayer, new CollisionShape3D
                        {
                            Shape = new BoxShape3D { Size = new Vector3(r * 2f, trunkH, r * 2f) },
                            Position = new Vector3(mid.X, local.Position.Y + trunkH * 0.5f, mid.Z),
                        });
                    }
                }
                if (!HuntingZoneSceneLoader.IsFlagged(anchor, HuntingZoneSceneLoader.ScatterExclusionMetaKey))
                {
                    footprint = new Aabb(new Vector3(mid.X - half, local.Position.Y, mid.Z - half), new Vector3(half * 2f, local.Size.Y, half * 2f));
                }
            }
            exclusions.Add((anchor.GlobalTransform * footprint).Grow(FootprintMarginM));
        }

        /// <summary>Foliage = the biome tints it as foliage, or any surface material is leaf/grass/flower-like.</summary>
        internal static bool IsFoliage(string id, PackedScene scene, BiomeKit? biome)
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
        internal static bool HasFoliageSurface(PackedScene scene, int depth)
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

        internal static bool IsFoliageName(string? name)
        {
            string lower = (name ?? "").ToLowerInvariant();
            return Array.Exists(FoliageSurfaceWords, w => lower.Contains(w, StringComparison.Ordinal));
        }


        /// <summary>Non-anchor nodes flagged <see cref="HuntingZoneSceneLoader.WalkableSurfaceMetaKey"/> or <see cref="HuntingZoneSceneLoader.ScatterExclusionMetaKey"/>.</summary>
        internal static void AddFlaggedNodes(Node3D root, List<Aabb> exclusions)
        {
            var flagged = new List<Node3D>();
            var stack = new Stack<Node>();
            stack.Push(root);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                if (n is Node3D n3 && n is not ZoneAssetAnchor && (HuntingZoneSceneLoader.IsFlagged(n, HuntingZoneSceneLoader.WalkableSurfaceMetaKey) || HuntingZoneSceneLoader.IsFlagged(n, HuntingZoneSceneLoader.ScatterExclusionMetaKey)))
                    flagged.Add(n3);
                foreach (Node c in n.GetChildren())
                    stack.Push(c);
            }

            Transform3D toRoot = root.GlobalTransform.AffineInverse();
            foreach (Node3D node in flagged)
            {
                bool walkable = HuntingZoneSceneLoader.IsFlagged(node, HuntingZoneSceneLoader.WalkableSurfaceMetaKey);
                if (node is MultiMeshInstance3D { Multimesh: { Mesh: { } mesh } mm } mmi)
                {
                    Aabb box = mesh.GetAabb();
                    StaticBody3D? body = walkable ? NewBody($"WalkableSurface_{node.Name}", HuntingZoneSceneLoader.WalkableSurfaceLayer) : null;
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
        internal static void AddWalkableTrimesh(Node3D root, Node3D node)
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
            StaticBody3D body = NewBody($"WalkableSurface_{node.Name}", HuntingZoneSceneLoader.WalkableSurfaceLayer);
            body.AddChild(new CollisionShape3D { Shape = new ConcavePolygonShape3D { Data = faces.ToArray() } });
            root.AddChild(body);
        }

        internal static StaticBody3D NewBody(string name, uint layer) =>
            new() { Name = name, CollisionLayer = layer, CollisionMask = 0 };

        internal static void AddBody(Node3D parent, string name, uint layer, CollisionShape3D shape)
        {
            StaticBody3D body = NewBody(name, layer);
            body.AddChild(shape);
            parent.AddChild(body);
        }

        /// <summary>Merged bounds of the meshes under <paramref name="from"/> (optionally only those passing <paramref name="include"/>), in <paramref name="toSpace"/> * global space.</summary>
        internal static Aabb? MergedMeshAabb(Transform3D toSpace, Node from, Func<Mesh, bool>? include)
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
