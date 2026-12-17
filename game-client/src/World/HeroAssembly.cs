using System.Collections.Generic;
using System.Linq;
using Godot;
using AtlasWorld.Client.Content;
using AtlasWorld.Client.UI.Widgets;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Builds the complete elf hero off-screen, inspects the resulting tree, and returns it, or null plus the name of the
    /// part that failed. The caller then shows the complete old hero; nothing half-built ever reaches the scene.
    /// </summary>
    public static class HeroAssembly
    {
        public const string Body = "char_elf_f_base";
        public const string Outfit = "arm_elf_hearthbloom_scout";
        public const string Hair = "hair_elf_glaze_bob";
        public const string Sword = "weapon:sword_p4_sergeant";
        public const string WeaponBone = "prop_weapon_r";
        static readonly string[] Regions = { "head", "torso", "arms", "legs", "hands", "feet" };

        /// <summary>Test seam, set only by HeroM1aVerify: this one part is skipped, everything else is built normally.</summary>
        internal static string DropForTest = "";

        public static Node3D? TryBuild(out string reason)
        {
            var root = new Node3D { Name = "HeroCandidate" };
            try { reason = Build(root); }
            catch (System.Exception e) { reason = $"exception: {e.GetType().Name}: {e.Message}"; }
            if (reason == "ok")
                return root;
            root.Free();
            return null;
        }

        static string Build(Node3D root)
        {
            ResolveTier tier = ResolveTier.Capsule;
            PackedScene? scene = DropForTest == "body" ? null : AssetRegistry.Instance?.Resolve(Body, out tier);
            if (scene == null || tier != ResolveTier.Bespoke || scene.Instantiate() is not Node3D body)
                return "body";
            body.Name = "AvatarModel";
            root.AddChild(body);
            // AttachEquipmentToAvatar returns nothing and only warns on a missing part, so Check reads the tree itself.
            if (DropForTest != "outfit")
                WardrobeModal.AttachEquipmentToAvatar(root, Outfit);
            if (DropForTest != "hair")
                WardrobeModal.AttachEquipmentToAvatar(root, Hair);
            if (DropForTest != "sword")
                WardrobeModal.AttachEquipmentToAvatar(root, Sword);
            string bad = Check(root);
            if (bad != "")
                return bad;
            HumanoidAnimPack.Shared();
            if (HumanoidAnimPack.Reason != "ok")
                return "animation: " + HumanoidAnimPack.Reason;
            return HumanoidAnimPack.Playback().ChainAtSec > 0 ? "ok" : "animation: playback";
        }

        /// <summary>"" when the tree holds the complete hero; otherwise the failing part. Reads the tree, never a return value.</summary>
        public static string Check(Node3D root)
        {
            var asm = root.GetNodeOrNull<ModularAvatarAssembler>(ModularAvatarAssembler.NodeName);
            if (asm == null)
                return "outfit";
            Skeleton3D sk = asm.MasterSkeleton;
            Node3D? outfit = asm.GetSlotRoot("armor"), hair = asm.GetSlotRoot("hair");
            if (outfit == null)
                return "outfit";
            List<MeshInstance3D> outfitMeshes = Meshes(outfit);
            if (outfit.GetParent() != sk || outfitMeshes.Count == 0 ||
                outfitMeshes.Any(m => m.Skin == null || m.GetNodeOrNull(m.Skeleton) is not Skeleton3D))
                return "outfit: not bound";
            if (Regions.Any(r => !asm.IsRegionHidden(r)))
                return "outfit: body visible";
            if (hair == null)
                return "hair";
            if (hair is not BoneAttachment3D b || b.BoneName != "Head" || b.GetParent() != sk || Meshes(hair).Count == 0)
                return "hair: not on Head";
            var sockets = sk.GetChildren().OfType<BoneAttachment3D>().Where(x => x.BoneName == WeaponBone).ToList();
            if (sockets.Count != 1 || sockets[0].GetChildCount() != 1)
                return "sword";
            if (Meshes(sockets[0].GetChild(0)).Count == 0)
                return "sword: no mesh";
            return sk.GetChildren().Count(c => c.Name.ToString().StartsWith("ModularSlot_")) == 2 ? "" : "slots";
        }

        /// <summary>Every MeshInstance3D at or under <paramref name="n"/>.</summary>
        public static List<MeshInstance3D> Meshes(Node n)
        {
            var list = n.FindChildren("*", "MeshInstance3D", true, false).Cast<MeshInstance3D>().ToList();
            if (n is MeshInstance3D self)
                list.Insert(0, self);
            return list;
        }

        /// <summary>Actual vertex count of every surface of every mesh under <paramref name="n"/>.</summary>
        public static int Verts(Node n) =>
            Meshes(n).Where(m => m.Mesh != null).Sum(m => Enumerable.Range(0, m.Mesh.GetSurfaceCount())
                .Sum(s => ((Vector3[])m.Mesh.SurfaceGetArrays(s)[(int)Mesh.ArrayType.Vertex]).Length));
    }
}
