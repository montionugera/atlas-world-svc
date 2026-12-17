using System;
using System.Collections.Generic;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Runtime shared-skeleton outfit/hair assembler (character pipeline v2, F-376).
    /// <list type="bullet">
    /// <item><b>Outfits</b> (<c>outfitPart</c>): every skinned mesh moves under the master <see cref="Skeleton3D"/>;
    /// its <see cref="Skin"/> is duplicated and each bind is resolved by name onto the master bone index, keeping the
    /// inverse bind matrices. Fails closed on an unknown bone or a rest-pose delta above <see cref="RestParityToleranceM"/>.
    /// An outfit whose skeleton carries <c>sec_*</c> bones passes the same core-bind parity, then keeps its own skeleton
    /// (core poses copied from the master each frame) driven by a 2-arg <see cref="SecondarySpringPhysics"/>.</item>
    /// <item><b>Accessories</b> (<c>hairPart</c>, <c>sec_cape_*</c>): mounted on a <see cref="BoneAttachment3D"/> keeping
    /// their own slot skeleton, driven by a 2-arg <see cref="SecondarySpringPhysics"/> that collides with the master body.</item>
    /// <item><b>Body masks</b>: the five <c>Body*Mesh</c> region nodes toggle <see cref="Node3D.Visible"/>, so hidden
    /// regions draw nothing (no toon outline pass either). A region stays hidden while any slot hides it.</item>
    /// </list>
    /// The master skeleton is never mutated (no bones added).
    /// </summary>
    public partial class ModularAvatarAssembler : Node
    {
        public const string NodeName = "ModularAvatarAssembler";
        public const string SlotNodePrefix = "ModularSlot_";
        public const float RestParityToleranceM = 0.001f;
        public const float RestParityToleranceRad = 0.0087f;

        private static readonly Dictionary<string, string> RegionNodeByName = new(StringComparer.OrdinalIgnoreCase)
        {
            ["torso"] = "BodyTorsoMesh",
            ["arms"] = "BodyArmsMesh",
            ["legs"] = "BodyLegsMesh",
            ["hands"] = "BodyHandsMesh",
            ["feet"] = "BodyFeetMesh",
            ["head"] = "FaceMesh",
            ["BodyTorsoMesh"] = "BodyTorsoMesh",
            ["BodyArmsMesh"] = "BodyArmsMesh",
            ["BodyLegsMesh"] = "BodyLegsMesh",
            ["BodyHandsMesh"] = "BodyHandsMesh",
            ["BodyFeetMesh"] = "BodyFeetMesh",
            ["FaceMesh"] = "FaceMesh",
        };

        public static readonly IReadOnlyList<string> BodyRegionMeshNames = new[]
        {
            "BodyTorsoMesh", "BodyArmsMesh", "BodyLegsMesh", "BodyHandsMesh", "BodyFeetMesh", "FaceMesh",
        };

        private sealed class Slot
        {
            public Node3D Root = null!;
            public string[] HiddenRegions = Array.Empty<string>();
            public SecondarySpringPhysics? Springs;
            public Skeleton3D? PartSkeleton;
            public (int Master, int Part)[] CorePoseMap = Array.Empty<(int, int)>();
            public int MasterBoneCount;
        }

        private readonly Dictionary<string, Slot> _slots = new(StringComparer.Ordinal);

        public Skeleton3D MasterSkeleton { get; private set; } = null!;
        public string LastError { get; private set; } = "";
        public IReadOnlyCollection<string> EquippedSlots => _slots.Keys;

        /// <summary>Gets (or creates) the assembler child of <paramref name="avatarRoot"/>; null when it has no skeleton.</summary>
        public static ModularAvatarAssembler? For(Node3D avatarRoot)
        {
            if (avatarRoot.GetNodeOrNull<ModularAvatarAssembler>(NodeName) is { } existing)
            {
                if (IsInstanceValid(existing.MasterSkeleton))
                    return existing;
                avatarRoot.RemoveChild(existing);
                existing.QueueFree();
            }

            Skeleton3D? master = FindSkeleton(avatarRoot);
            if (master == null)
                return null;
            var assembler = new ModularAvatarAssembler { Name = NodeName, MasterSkeleton = master, ProcessPriority = 100 };
            avatarRoot.AddChild(assembler);
            return assembler;
        }

        public SecondarySpringPhysics? GetSlotSprings(string slot) => _slots.TryGetValue(slot, out Slot? s) ? s.Springs : null;

        public Node3D? GetSlotRoot(string slot) => _slots.TryGetValue(slot, out Slot? s) ? s.Root : null;

        public bool IsRegionHidden(string region) =>
            RegionNodeByName.TryGetValue(region, out string? node) && HiddenRegionSet().Contains(node);

        public bool EquipOutfit(string slot, PackedScene scene, IReadOnlyList<string> hideBodyRegions)
        {
            LastError = "";
            if (!TryResolveRegions(hideBodyRegions, out string[] regions))
                return false;
            Node outfitInstance = scene.Instantiate();
            if (outfitInstance is not Node3D partRoot)
            {
                outfitInstance?.Free();
                return Fail($"outfit '{scene.ResourcePath}' did not instance a Node3D");
            }

            Skeleton3D? partSkeleton = FindSkeleton(partRoot);
            var meshes = new List<MeshInstance3D>();
            CollectSkinnedMeshes(partRoot, meshes);
            if (partSkeleton == null || meshes.Count == 0)
            {
                partRoot.Free();
                return Fail($"outfit '{scene.ResourcePath}' has no skinned mesh bound to a Skeleton3D");
            }

            bool keepPartSkeleton = HasSecBones(partSkeleton);
            var rebound = new Skin[meshes.Count];
            var localToSkeleton = new Transform3D[meshes.Count];
            for (int i = 0; i < meshes.Count; i++)
            {
                Skin? skin = RebindSkin(meshes[i].Skin, partSkeleton, MasterSkeleton, out string error, keepPartSkeleton);
                if (skin == null)
                {
                    string message = $"outfit '{scene.ResourcePath}' mesh '{meshes[i].Name}': {error}";
                    partRoot.Free();
                    return Fail(message);
                }
                rebound[i] = skin;
                localToSkeleton[i] = RelativeTransform(meshes[i], partSkeleton);
            }
            (int Master, int Part)[] corePoseMap = Array.Empty<(int, int)>();
            if (keepPartSkeleton && !TryBuildCorePoseMap(partSkeleton, out corePoseMap, out string mapError))
            {
                partRoot.Free();
                return Fail($"outfit '{scene.ResourcePath}': {mapError}");
            }

            Unequip(slot);
            var container = new Node3D { Name = SlotNodePrefix + slot };
            MasterSkeleton.AddChild(container);
            if (keepPartSkeleton)
            {
                // Spring bones (sec_*) exist only on the part rig, so it stays whole and follows the master pose by copy.
                var keep = new HashSet<Node>();
                foreach (Node mounted in new List<Node>(meshes) { partSkeleton })
                {
                    for (Node? n = mounted; n != null && n != partRoot; n = n.GetParent())
                        keep.Add(n);
                }
                StripUnmounted(partRoot, keep);
                partRoot.Transform = RelativeTransform(partSkeleton, partRoot).AffineInverse();
                container.AddChild(partRoot);
                EntityView.ApplyAnimeToonShading(container, EntityKind.Player);
                var springs = new SecondarySpringPhysics(partSkeleton, MasterSkeleton);
                _slots[slot] = new Slot
                {
                    Root = container,
                    HiddenRegions = regions,
                    PartSkeleton = partSkeleton,
                    CorePoseMap = corePoseMap,
                    MasterBoneCount = MasterSkeleton.GetBoneCount(),
                    Springs = springs.ActiveLinkCount > 0 ? springs : null,
                };
                RefreshBodyMasks();
                return true;
            }
            for (int i = 0; i < meshes.Count; i++)
            {
                MeshInstance3D mesh = meshes[i];
                mesh.GetParent().RemoveChild(mesh);
                mesh.Owner = null;
                container.AddChild(mesh);
                mesh.Transform = localToSkeleton[i];
                mesh.Skin = rebound[i];
                mesh.Skeleton = mesh.GetPathTo(MasterSkeleton);
            }
            partRoot.Free();
            EntityView.ApplyAnimeToonShading(container, EntityKind.Player);

            _slots[slot] = new Slot { Root = container, HiddenRegions = regions };
            RefreshBodyMasks();
            return true;
        }

        public bool EquipAccessory(string slot, PackedScene scene, string attachBone, IReadOnlyList<string>? hideBodyRegions = null, Color? tint = null)
        {
            LastError = "";
            if (!TryResolveRegions(hideBodyRegions ?? Array.Empty<string>(), out string[] regions))
                return false;
            int boneIdx = MasterSkeleton.FindBone(attachBone);
            if (boneIdx < 0)
                return Fail($"attach bone '{attachBone}' is not on the master skeleton");
            Node accessoryInstance = scene.Instantiate();
            if (accessoryInstance is not Node3D partRoot)
            {
                accessoryInstance?.Free();
                return Fail($"accessory '{scene.ResourcePath}' did not instance a Node3D");
            }

            Unequip(slot);
            var attachment = new BoneAttachment3D { Name = SlotNodePrefix + slot, BoneName = attachBone };
            MasterSkeleton.AddChild(attachment);
            // Parts are authored in model space (W1 hairPart: X/Z-centred, free Y), so undo the bone's rest offset.
            partRoot.Transform = MasterSkeleton.GetBoneGlobalRest(boneIdx).AffineInverse();
            attachment.AddChild(partRoot);
            EntityView.ApplyAnimeToonShading(partRoot, EntityKind.Player);

            // Apply hair tint if provided (runtime hair color tinting on "Hair" surfaces)
            if (tint.HasValue)
                ApplyHairTint(partRoot, tint.Value);

            SecondarySpringPhysics? springs = null;
            Skeleton3D? slotSkeleton = FindSkeleton(partRoot);
            if (slotSkeleton != null)
            {
                var candidate = new SecondarySpringPhysics(slotSkeleton, MasterSkeleton);
                if (candidate.ActiveLinkCount > 0)
                    springs = candidate;
            }

            _slots[slot] = new Slot { Root = attachment, HiddenRegions = regions, Springs = springs };
            RefreshBodyMasks();
            return true;
        }

        public void Unequip(string slot)
        {
            if (!_slots.Remove(slot, out Slot? state))
                return;
            if (IsInstanceValid(state.Root))
            {
                state.Root.GetParent()?.RemoveChild(state.Root);
                state.Root.QueueFree();
            }
            RefreshBodyMasks();
        }

        // Modifier output (KevinProfileRetargetModifier) exists only between the modifier pass and skeleton_updated; GetBonePose
        // anywhere else returns the unmodified bind pose, so slot skeletons copy the master here.
        public override void _EnterTree() => MasterSkeleton.SkeletonUpdated += SyncSlots;

        public override void _ExitTree()
        {
            if (IsInstanceValid(MasterSkeleton))
                MasterSkeleton.SkeletonUpdated -= SyncSlots;
        }

        private ulong _springFrame = ulong.MaxValue, _signalFrame = ulong.MaxValue;

        // skeleton_updated can fire several times a frame, or not at all once the master stops changing (finished Death):
        // springs step at most once per process frame, from here when the signal stayed silent the previous frame.
        public override void _Process(double delta)
        {
            ulong frame = Engine.GetProcessFrames();
            if (_springFrame == frame || _signalFrame + 1 == frame)
                return;
            StepSprings(frame, delta);
        }

        private void StepSprings(ulong frame, double delta)
        {
            _springFrame = frame;
            foreach (Slot slot in _slots.Values)
            {
                if (IsInstanceValid(slot.Root))
                    slot.Springs?.Step(delta);
            }
        }

        private void SyncSlots()
        {
            foreach (Slot slot in _slots.Values)
            {
                if ((slot.Springs == null && slot.PartSkeleton == null) || !IsInstanceValid(slot.Root))
                    continue;
                // The attachment otherwise follows the bone only after the deferred skeleton update, one frame late.
                (slot.Root as BoneAttachment3D)?.OnSkeletonUpdate();
                if (slot.PartSkeleton != null && IsInstanceValid(slot.PartSkeleton) && IsInstanceValid(MasterSkeleton) &&
                    MasterSkeleton.GetBoneCount() == slot.MasterBoneCount)
                {
                    foreach ((int master, int part) in slot.CorePoseMap)
                        slot.PartSkeleton.SetBonePose(part, MasterSkeleton.GetBonePose(master));
                }
            }
            ulong frame = Engine.GetProcessFrames();
            _signalFrame = frame;
            if (_springFrame != frame)
                StepSprings(frame, GetProcessDeltaTime());
        }

        private HashSet<string> HiddenRegionSet()
        {
            var hidden = new HashSet<string>(StringComparer.Ordinal);
            foreach (Slot slot in _slots.Values)
                hidden.UnionWith(slot.HiddenRegions);
            return hidden;
        }

        private void RefreshBodyMasks()
        {
            if (!IsInstanceValid(MasterSkeleton))
                return;
            HashSet<string> hidden = HiddenRegionSet();
            foreach (string name in BodyRegionMeshNames)
            {
                if (MasterSkeleton.FindChild(name, recursive: true, owned: false) is Node3D region)
                    region.Visible = !hidden.Contains(name);
            }
        }

        private bool TryResolveRegions(IReadOnlyList<string> regions, out string[] nodes)
        {
            nodes = new string[regions.Count];
            for (int i = 0; i < regions.Count; i++)
            {
                if (!RegionNodeByName.TryGetValue(regions[i], out string? node))
                {
                    Fail($"unknown body region '{regions[i]}' (expected torso/arms/legs/hands/feet or Body*Mesh)");
                    return false;
                }
                nodes[i] = node;
            }
            return true;
        }

        private static void ApplyHairTint(Node root, Color tint)
        {
            foreach (Node child in root.GetChildren())
            {
                if (child is MeshInstance3D mesh && mesh.Mesh != null)
                {
                    for (int i = 0; i < mesh.Mesh.GetSurfaceCount(); i++)
                    {
                        Material? mat = mesh.GetSurfaceOverrideMaterial(i) ?? mesh.Mesh.SurfaceGetMaterial(i);
                        string matName = (mat?.ResourceName ?? "").ToLowerInvariant();
                        if (matName.Contains("hair") && !matName.Contains("ornament") && mat is StandardMaterial3D stdMat)
                        {
                            var tinted = (StandardMaterial3D)stdMat.Duplicate();
                            tinted.AlbedoColor = tint;
                            mesh.SetSurfaceOverrideMaterial(i, tinted);
                        }
                    }
                }
                ApplyHairTint(child, tint);
            }
        }

        private bool Fail(string message)
        {
            LastError = message;
            GD.PushWarning($"ModularAvatarAssembler: {message}");
            return false;
        }

        /// <summary>
        /// Duplicates <paramref name="source"/> with every bind resolved by name onto <paramref name="master"/>.
        /// Returns null (with <paramref name="error"/>) on an unknown bone or a rest-pose delta above 1 mm.
        /// With <paramref name="keepPartSkeleton"/> the binds stay on the part skeleton: core binds are parity-checked
        /// the same way and <c>sec_*</c> binds, which the master never has, are skipped.
        /// </summary>
        public static Skin? RebindSkin(Skin? source, Skeleton3D partSkeleton, Skeleton3D master, out string error, bool keepPartSkeleton = false)
        {
            error = "";
            if (source == null)
            {
                error = "mesh has no Skin";
                return null;
            }
            var skin = (Skin)source.Duplicate();
            for (int i = 0; i < skin.GetBindCount(); i++)
            {
                string name = skin.GetBindName(i);
                int partBone = string.IsNullOrEmpty(name) ? skin.GetBindBone(i) : partSkeleton.FindBone(name);
                if (string.IsNullOrEmpty(name) && partBone >= 0 && partBone < partSkeleton.GetBoneCount())
                    name = partSkeleton.GetBoneName(partBone);
                if (keepPartSkeleton && partBone >= 0 && IsSecBone(name))
                    continue;
                int masterBone = string.IsNullOrEmpty(name) ? -1 : master.FindBone(name);
                if (masterBone < 0 || partBone < 0)
                {
                    error = $"bind {i} ('{name}') is missing from the {(masterBone < 0 ? "master" : "part")} skeleton";
                    return null;
                }
                Transform3D partRest = partSkeleton.GetBoneGlobalRest(partBone);
                Transform3D masterRest = master.GetBoneGlobalRest(masterBone);
                float delta = partRest.Origin.DistanceTo(masterRest.Origin);
                if (!(delta <= RestParityToleranceM))
                {
                    error = $"bone '{name}' rest pose differs from master by {delta * 1000f:F2} mm (> 1.0 mm)";
                    return null;
                }
                float twist = partRest.Basis.GetRotationQuaternion().AngleTo(masterRest.Basis.GetRotationQuaternion());
                if (!(twist <= RestParityToleranceRad))
                {
                    error = $"bone '{name}' rest rotation differs from master by {Mathf.RadToDeg(twist):F2} deg (> 0.5 deg)";
                    return null;
                }
                if (keepPartSkeleton)
                    continue;
                skin.SetBindName(i, name);
                skin.SetBindBone(i, masterBone);
            }
            return skin;
        }

        private static bool IsSecBone(string name) => name.StartsWith("sec_", StringComparison.OrdinalIgnoreCase);

        private static bool HasSecBones(Skeleton3D skeleton)
        {
            for (int i = 0; i < skeleton.GetBoneCount(); i++)
            {
                if (IsSecBone(skeleton.GetBoneName(i)))
                    return true;
            }
            return false;
        }

        /// <summary>Maps every non-<c>sec_*</c> part bone onto the same-named master bone with the same parent name.</summary>
        private bool TryBuildCorePoseMap(Skeleton3D partSkeleton, out (int Master, int Part)[] map, out string error)
        {
            var pairs = new List<(int, int)>();
            map = Array.Empty<(int, int)>();
            error = "";
            for (int part = 0; part < partSkeleton.GetBoneCount(); part++)
            {
                string name = partSkeleton.GetBoneName(part);
                if (IsSecBone(name))
                    continue;
                int master = MasterSkeleton.FindBone(name);
                if (master < 0)
                {
                    error = $"core bone '{name}' is missing from the master skeleton";
                    return false;
                }
                string partParent = ParentName(partSkeleton, part), masterParent = ParentName(MasterSkeleton, master);
                if (partParent != masterParent)
                {
                    error = $"core bone '{name}' parent '{partParent}' differs from master parent '{masterParent}'";
                    return false;
                }
                pairs.Add((master, part));
            }
            map = pairs.ToArray();
            return true;
        }

        private static string ParentName(Skeleton3D skeleton, int bone)
        {
            int parent = skeleton.GetBoneParent(bone);
            return parent < 0 ? "" : skeleton.GetBoneName(parent);
        }

        private static void StripUnmounted(Node node, HashSet<Node> keep)
        {
            foreach (Node child in node.GetChildren())
            {
                if (!keep.Contains(child))
                {
                    node.RemoveChild(child);
                    child.Free();
                }
                else if (child is not MeshInstance3D { Skin: not null })
                    StripUnmounted(child, keep);
            }
        }

        private static Transform3D RelativeTransform(Node3D node, Node ancestor)
        {
            Transform3D xf = Transform3D.Identity;
            for (Node? n = node; n != null && n != ancestor; n = n.GetParent())
            {
                if (n is Node3D n3)
                    xf = n3.Transform * xf;
            }
            return xf;
        }

        private static void CollectSkinnedMeshes(Node node, List<MeshInstance3D> into)
        {
            if (node is MeshInstance3D mesh && mesh.Mesh != null && mesh.Skin != null)
                into.Add(mesh);
            foreach (Node child in node.GetChildren())
                CollectSkinnedMeshes(child, into);
        }

        private static Skeleton3D? FindSkeleton(Node node)
        {
            if (node is Skeleton3D s)
                return s;
            foreach (Node child in node.GetChildren())
            {
                if (child.Name.ToString().StartsWith(SlotNodePrefix, StringComparison.Ordinal))
                    continue;
                Skeleton3D? hit = FindSkeleton(child);
                if (hit != null)
                    return hit;
            }
            return null;
        }
    }
}
