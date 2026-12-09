using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Folds every <see cref="ZoneAssetAnchor"/> with <see cref="ZoneAssetAnchor.Batch"/> into one
    /// <see cref="MultiMeshInstance3D"/> per (asset id, mesh), so kit skirts, rocks and groves cost a draw call per mesh, not per copy.
    /// </summary>
    public sealed class ZoneAssetBatcher
    {
        private const float ShadowCasterMinHeight = 0.8f;
        private const string FoundationSkirt = "FoundationSkirt";
        private const string CleanKitDir = "/maro-clean/";

        /// <summary>maro-clean GLBs name their surfaces after <c>res://assets/materials/maro_clean/*.tres</c>; bind those.</summary>
        internal static bool IsCleanKit(string assetId) => assetId.Contains(CleanKitDir, StringComparison.Ordinal);

        private sealed class Group
        {
            public readonly List<(Mesh Mesh, Transform3D Local)> Parts = new();
            public readonly List<(Transform3D Xf, Color Tint)> Instances = new();
            public Aabb Bounds;
        }

        private readonly Dictionary<string, Group> _groups = new(StringComparer.Ordinal);
        private readonly BiomeKit? _biome;

        public ZoneAssetBatcher(BiomeKit? biome) => _biome = biome;

        public int InstanceCount { get; private set; }

        /// <summary>Queues one copy and returns the asset's bounds in anchor space (for colliders).</summary>
        public Aabb Add(string assetId, PackedScene scene, ZoneAssetAnchor anchor, Node3D zoneRoot)
        {
            if (!_groups.TryGetValue(assetId, out Group? group))
            {
                group = BuildGroup(scene, assetId);
                _groups[assetId] = group;
            }
            Transform3D scale = new(Basis.Identity.Scaled(Vector3.One * anchor.UniformScale), Vector3.Zero);
            group.Instances.Add((zoneRoot.GlobalTransform.AffineInverse() * anchor.GlobalTransform * scale, anchor.Tint));
            InstanceCount++;
            return scale * group.Bounds;
        }

        /// <summary>Queues one collider-less copy at <paramref name="local"/> (zone-root space), e.g. biome scatter.</summary>
        public void AddTransform(string assetId, PackedScene scene, Transform3D local)
        {
            if (!_groups.TryGetValue(assetId, out Group? group))
            {
                group = BuildGroup(scene, assetId);
                _groups[assetId] = group;
            }
            group.Instances.Add((local, Colors.White));
            InstanceCount++;
        }

        public int Flush(Node3D zoneRoot)
        {
            int batches = 0;
            foreach (var (id, group) in _groups)
            {
                bool tinted = group.Instances.Any(i => i.Tint != Colors.White);
                ShaderMaterial? foliage = _biome?.FoliageMaterialFor(id);
                foreach (var (mesh, local) in group.Parts)
                {
                    var mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, UseColors = tinted, Mesh = mesh };
                    mm.InstanceCount = group.Instances.Count;
                    for (int i = 0; i < group.Instances.Count; i++)
                    {
                        mm.SetInstanceTransform(i, group.Instances[i].Xf * local);
                        if (tinted)
                            mm.SetInstanceColor(i, group.Instances[i].Tint);
                    }

                    var mmi = new MultiMeshInstance3D { Name = $"Batch_{id.Replace(':', '_').Replace('/', '_')}_{batches}", Multimesh = mm };
                    if (mesh.GetAabb().Size.Y * local.Basis.Scale.Y < ShadowCasterMinHeight)
                        mmi.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    if (foliage != null && IsLeafMesh(mesh))
                        mmi.MaterialOverride = FoliageFor(foliage, mesh);
                    zoneRoot.AddChild(mmi);
                    batches++;
                }
            }
            return batches;
        }

        /// <summary>
        /// Manifest assets keep their authored pivot. A direct kit GLB (<c>res://…glb[#Node]</c>) is normalised like the
        /// Maro Bell v3 lookdev: only the named node, foundation skirts dropped, centred on XZ with its lowest vertex at Y=0.
        /// </summary>
        private static Group BuildGroup(PackedScene scene, string assetId)
        {
            var group = new Group();
            bool kitGlb = assetId.StartsWith("res://", StringComparison.Ordinal);
            string? nodeName = assetId.Contains('#') ? assetId[(assetId.IndexOf('#') + 1)..] : null;
            Node prototype = scene.Instantiate();
            try
            {
                if (IsCleanKit(assetId) && prototype is Node3D cleanRoot)
                    HuntingZoneV3Lookdev.ApplyCleanKitMaterials(cleanRoot);
                Node start = nodeName == null ? prototype
                    : prototype.FindChild(nodeName, true, false) ?? throw new InvalidOperationException($"{assetId}: node '{nodeName}' not found");
                Aabb? merged = null;
                Collect(start, Transform3D.Identity, group, kitGlb, ref merged);
                if (group.Parts.Count == 0)
                    throw new InvalidOperationException($"batched asset {assetId} has no meshes");
                Aabb box = merged!.Value;
                if (kitGlb)
                {
                    var ground = new Transform3D(Basis.Identity, new Vector3(-(box.Position.X + box.Size.X * 0.5f), -box.Position.Y, -(box.Position.Z + box.Size.Z * 0.5f)));
                    for (int i = 0; i < group.Parts.Count; i++)
                        group.Parts[i] = (group.Parts[i].Mesh, ground * group.Parts[i].Local);
                    box = ground * box;
                }
                group.Bounds = box;
            }
            finally
            {
                prototype.Free();
            }
            return group;
        }

        private static void Collect(Node node, Transform3D parent, Group group, bool dropSkirts, ref Aabb? merged)
        {
            if (dropSkirts && node.Name.ToString().Contains(FoundationSkirt, StringComparison.Ordinal))
                return;
            Transform3D here = node is Node3D n3 ? parent * n3.Transform : parent;
            if (node is MeshInstance3D { Mesh: { } source } mi)
            {
                Mesh mesh = WithSurfaceOverrides(mi, source);
                group.Parts.Add((mesh, here));
                Aabb box = here * mesh.GetAabb();
                merged = merged is { } m ? m.Merge(box) : box;
            }
            foreach (Node child in node.GetChildren())
                Collect(child, here, group, dropSkirts, ref merged);
        }

        private static Mesh WithSurfaceOverrides(MeshInstance3D mi, Mesh mesh)
        {
            Mesh? copy = null;
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                if (mi.GetSurfaceOverrideMaterial(s) is { } m)
                    (copy ??= (Mesh)mesh.Duplicate()).SurfaceSetMaterial(s, m);
            }
            return copy ?? mesh;
        }

        internal static bool IsLeafMesh(Mesh mesh)
        {
            for (int s = 0; s < mesh.GetSurfaceCount(); s++)
            {
                string name = (mesh.SurfaceGetMaterial(s)?.ResourceName ?? "").ToLowerInvariant();
                if (name.Contains("trunk") || name.Contains("bark") || name.Contains("wood") || name.Contains("branch"))
                    return false;
            }
            return true;
        }

        internal static ShaderMaterial FoliageFor(ShaderMaterial foliage, Mesh mesh)
        {
            var mat = (ShaderMaterial)foliage.Duplicate();
            if (mesh.GetSurfaceCount() == 0 || mesh.SurfaceGetMaterial(0) is not BaseMaterial3D src)
                return mat;
            if (src.AlbedoTexture is { } tex)
                mat.SetShaderParameter("albedo_texture", tex);
            if (src.NormalTexture is { } normal)
            {
                mat.SetShaderParameter("normal_texture", normal);
                mat.SetShaderParameter("use_normal_map", 1.0f);
                mat.SetShaderParameter("normal_strength", 0.55f);
            }
            return mat;
        }
    }
}
