using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Godot;
using AtlasWorld.Client.Content;

namespace AtlasWorld.Client.World
{
    public sealed partial class MaroBellVerify
    {
        // F-234 M6: hero house D1 on its provisional west-curb plot. Fix A (owner 2026-11-19): world = design x kit_scale 0.7
        // (m6_kit_manifest.json), so D1 is 7.0 x 7.0 m: Blender x = -19.5..-12.5, y = -97.45..-90.45 -> Godot z = 90.45..97.45, centred on
        // z 93.95 where the 10 m house stood. Task 2.0 removes M1_Z2_MarketStall_W_03 from D1's frontage. P4 owns the final layout.
        // Every world number below is the 100 % value scaled by kit_scale 0.7 about the D1 origin (old (-12.5, 8.66, 98.95) -> new
        // (-12.5, 8.606, 97.45)); cameras moved the same way keep the house filling the frame as before (builder M6_VIEW6_LOCAL unchanged).
        private const float M6KitScale = 0.7f;  // kit_scale in m6_kit_manifest.json
        private static bool M6Only => OS.GetEnvironment("ATLAS_MARO_M6_ONLY") == "1";

        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView1 = (new Vector3(-0.95f, 10.244f, 84.185f), new Vector3(-15.65f, 13.044f, 93.985f));
        // Task 2.3: literal world coordinates (D1 floor Y 8.606 after Fix A), so env-cam-parity sees them and demands a camChecks entry each.
        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView5 = (new Vector3(-5.15f, 12.456f, 84.185f), new Vector3(-15.65f, 12.806f, 93.985f));
        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView6 = (new Vector3(-8.3f, 9.726f, 91.185f), new Vector3(-12.5f, 10.706f, 93.705f));
        // Ortho plates: a (Pos, Dir, Size) tuple on purpose. Their cameras stand inside the hidden east-side houses, so they carry no sightline entry.
        private static readonly (Vector3 Pos, Vector3 Dir, float Size) M6OrthoFront = (new Vector3(1.5f, 13.506f, 93.95f), new Vector3(-1f, 0f, 0f), 11.9f);
        private static readonly (Vector3 Pos, Vector3 Dir, float Size) M6OrthoSide = (new Vector3(-16.0f, 13.506f, 76.45f), new Vector3(0f, 0f, 1f), 11.9f);
        private static readonly (Vector3 Pos, Vector3 Dir, float Size) M6OrthoBack = (new Vector3(-33.5f, 13.506f, 93.95f), new Vector3(1f, 0f, 0f), 11.9f);

        // Task 3.10: the 70.5 m lineup does not fit the boulevard (junction J03, the market stair and district houses within +/- 40 m of
        // x 0), so both kit plates are exhibit stages 400 m up (above every town mesh, max y 288.6) with all town geometry hidden and
        // their own ground plane; nothing of them exists outside the kit pass. Lineup front (glTF z 0) faces +z, the sun side.
        private const string M6KitDir = "res://assets/models/env/maro-bell/m6-kit/";
        // Task 3.11a (readable plates, 1920 x 1080): the lineup as two plates of four, each group packed 0.5 m apart and centred on
        // stage x 0 with the other group hidden (A: D1 D3 D6 D7 = 30.6 m, B: D2 D4 D5 + the D2-v1 repeat = 29.2 m, widths from the
        // GLB bounds), one 3/4 street camera for both (houses 78-81 % of the frame height) and one front elevation per group.
        private static readonly Vector3 M6LineupStage = new(0f, 400f, -250f);
        private static readonly string[][] M6LineupGroups = { new[] { "M6L_D1v1", "M6L_D3v1", "M6L_D6v1", "M6L_D7v1" }, new[] { "M6L_D2v1", "M6L_D4v1", "M6L_D5v1", "M6L_D2v1r" } };
        private static readonly string[] M6LineupDoorHouse = { "M6L_D6v1", "M6L_D2v1r" };  // centre street door: the figures stand beside it
        private const float M6LineupGap = 0.5f;
        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView7 = (new Vector3(14.0f, 405.0f, -236.0f), new Vector3(2.0f, 404.0f, -253.5f));
        // Elevations: ground 0.5 m into the bottom edge, width = Size x 16/9 >= group width + 1 m.
        private static readonly (Vector3 Pos, Vector3 Dir, float Size)[] M6OrthoLineup =
            { (new Vector3(0f, 408.45f, -190f), new Vector3(0f, 0f, -1f), 17.9f), (new Vector3(0f, 408.1f, -190f), new Vector3(0f, 0f, -1f), 17.2f) };
        private static readonly Vector3 M6SheetStage = new(0f, 400f, -500f);
        // Exploded sheet: grounded 3-shelf layout + centered 15-piece 2-storey snapped join showcase (PackM6Sheet: 32.35 x 14.25 m projected),
        // 35 deg down from +z, 140 m back; Size = 19.21f (nearly 2x closer than P3) so both full sheet and Crop 22 read crisp module joins.
        private static readonly (Vector3 Pos, Vector3 Dir, float Size) M6OrthoKit = (new Vector3(0.0f, 480.30f, -397.74f), new Vector3(0f, -0.5736f, -0.8192f), 19.21f);

        // Task 4.4: 10-house street cameras (literal floats for env-cam-parity.test.mjs).
        // View 9: eye height (J03/Route02 ground 7.74 + 1.60 = 9.34 m) in the south end setback, looking north up the core.
        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView9 = (new Vector3(0.0f, 9.34f, 117.5f), new Vector3(0.0f, 11.2f, 95.0f));
        // View 10: raised 3/4 from the south-east (8, ground+12, 119), framing both sides (>= 5 variations in view).
        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView10 = (new Vector3(8.0f, 19.74f, 119.0f), new Vector3(-1.5f, 11.0f, 94.0f));
        // View 11: playable CameraRig (_pitch 0.07 rad, _distance 7 m, within CameraRig MinPitch 0.05..MaxPitch 1.5) behind player at (0, 8.05 + 1.30, 107.5), framing both sides + D1 door + Bell landmark.
        private static readonly (Vector3 Pos, Vector3 LookAt) M6CamView11 = (new Vector3(0.0f, 9.84f, 114.48f), new Vector3(0.0f, 9.35f, 107.5f));

        private static readonly string[] M6StreetSlots = { "W1", "W2", "D1", "W4", "W5", "E1", "E2", "E3", "E4", "E5" };
        private readonly List<Node3D> _m6StreetRoots = new();
        private int _m6StreetPrims;

        private static readonly string[] M6M1Removed =
            { "M1_Z2_Blvd_W_03", "M1_Z2_Blvd_W_04", "M1_Z2_Blvd_W_05", "M1_Z2_Blvd_E_03", "M1_Z2_Blvd_E_04", "M1_Z2_Blvd_E_05" };

        // Hides blockout debug capsules (*ScaleRef*) and trunkless valley tree blobs (M1_ValleyTree*); shared by the M5 plates and both M6 paths.
        private static void HidePlateClutter(Node root)
        {
            var st = new Stack<Node>();
            st.Push(root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is Node3D n3 && (n3.Name.ToString().Contains("ScaleRef") || n3.Name.ToString().StartsWith("M1_ValleyTree")))
                    n3.Visible = false;
            }
        }

        // M6 checks are active for ATLAS_MARO_M6_ONLY runs and whenever the committed gate report exists.
        private const string M6ReportRes = "res://assets/models/env/maro-bell/m6-kit/m6_gate_report.json";
        private static bool M6Active => M6Only || System.IO.File.Exists(ProjectSettings.GlobalizePath(M6ReportRes));

        // The GLB Godot loads must be the one the gate report covers (a mutated studio-cache copy would otherwise be rendered and verified).
        private void VerifyM6GlbIsReported(string glbPath)
        {
            string reportPath = ProjectSettings.GlobalizePath(M6ReportRes);
            string want = "";
            if (System.IO.File.Exists(reportPath))
            {
                var parsed = Json.ParseString(System.IO.File.ReadAllText(reportPath));
                if (parsed.VariantType == Variant.Type.Dictionary) want = parsed.AsGodotDictionary().TryGetValue("glb_sha256", out Variant v) ? v.AsString() : "";
            }
            string got = System.IO.File.Exists(glbPath) ? System.Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.IO.File.ReadAllBytes(glbPath))).ToLowerInvariant() : "";
            Report($"F-234 M6 town GLB is the one the gate report covers (glb {(got.Length >= 12 ? got.Substring(0, 12) : "missing")} vs report {(want.Length >= 12 ? want.Substring(0, 12) : "missing")})", got.Length > 0 && got == want);
        }

        // Fix B (I1): the 4 external kit PNGs Godot loads must be the ones the gate report hashed (a stale or reverted map would
        // otherwise be rendered and verified); like the GLB check, a missing file or report entry is a FAIL.
        private void VerifyM6TexturesAreReported()
        {
            string reportPath = ProjectSettings.GlobalizePath(M6ReportRes);
            Godot.Collections.Dictionary? want = null;
            if (System.IO.File.Exists(reportPath))
            {
                var parsed = Json.ParseString(System.IO.File.ReadAllText(reportPath));
                if (parsed.VariantType == Variant.Type.Dictionary && parsed.AsGodotDictionary().TryGetValue("textures", out Variant t) && t.VariantType == Variant.Type.Dictionary)
                    want = t.AsGodotDictionary();
            }
            var bad = new List<string>();
            foreach (string f in M6TexFiles)
            {
                string path = ProjectSettings.GlobalizePath(M6TexDir + f);
                string got = System.IO.File.Exists(path) ? System.Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(System.IO.File.ReadAllBytes(path))).ToLowerInvariant() : "";
                string exp = want != null && want.TryGetValue(f, out Variant v) ? v.AsString() : "";
                if (got.Length == 0 || got != exp) bad.Add($"{f} {(got.Length >= 12 ? got.Substring(0, 12) : "missing")} vs {(exp.Length >= 12 ? exp.Substring(0, 12) : "missing")}");
            }
            Report($"F-234 M6 kit textures are the ones the gate report covers ({M6TexFiles.Length - bad.Count}/{M6TexFiles.Length}{(bad.Count > 0 ? ": " + string.Join(", ", bad) : "")})", bad.Count == 0);
        }

        private void SetupAndVerifyM6Houses(Node3D m1Root)
        {
            string[] left = M6M1Removed.Where(n => m1Root.FindChild(n, true, false) != null).ToArray();
            Report($"F-234 M6 removed M1 boulevard houses are gone ({(left.Length == 0 ? "0 of 6 found" : "still present: " + string.Join(", ", left))})", left.Length == 0);
            Report("F-234 M6 market stall W_03 removed from D1's frontage", m1Root.FindChild("M1_Z2_MarketStall_W_03", true, false) == null);

            var origin = m1Root.FindChild("M6_D1_Origin", true, false) as Node3D;
            Report("F-234 M6 M6_D1_Origin exists", origin != null);
            if (origin == null) return;
            Vector3 o = origin.GlobalPosition;
            Report($"F-234 M6 D1 origin on the plot (x={o.X:F3} want -12.5 +/- 0.05, z={o.Z:F3} want 97.45 +/- 0.05)",
                Mathf.Abs(o.X + 12.5f) <= 0.05f && Mathf.Abs(o.Z - 97.45f) <= 0.05f);

            Aabb? box = null;
            Aabb? roof = null;
            float groundDoorMinY = float.PositiveInfinity, groundDoorMaxY = float.NegativeInfinity;
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null || !mi.Name.ToString().StartsWith("M6_D1_")) continue;
                Aabb a = mi.GlobalTransform * mi.GetAabb();
                box = box?.Merge(a) ?? a;
                if (mi.Name == "M6_D1_DoorLeaf")
                {
                    // Task 4.2 added the upper balcony door panel (local Y ~2.975..3.675) to M6_D1_DoorLeaf; measure the ground arched leaf (< 2.8 m).
                    foreach (Vector3 v in mi.Mesh.GetFaces())
                    {
                        if (v.Y < 2.8f)
                        {
                            groundDoorMinY = Mathf.Min(groundDoorMinY, v.Y);
                            groundDoorMaxY = Mathf.Max(groundDoorMaxY, v.Y);
                        }
                    }
                }
                if (mi.Name == "M6_D1_Roof") roof = a;
            }
            Report("F-234 M6 D1 meshes found", box != null);
            Report($"F-234 M6 D1 material overrides applied ({ApplyM6D1Materials(m1Root)} surfaces)", _m6D1Overrides == 6);
            Report($"F-234 M6 camera literals match the D1 origin Y ({o.Y:F3} vs 8.606 +/- 0.05)", Mathf.Abs(o.Y - 8.606f) <= 0.05f);
            if (box is Aabb b)
            {
                float top = b.End.Y - o.Y;
                Report($"F-234 M6 D1 height above origin {top:F3} (9.70..10.85 = 13.86..15.5 x kit_scale)", top >= 9.70f && top <= 10.85f);
                Report($"F-234 M6 D1 bounds x {b.Position.X:F2}..{b.End.X:F2} (-20.6..-11.1) z {b.Position.Z:F2}..{b.End.Z:F2} (89.0..98.2)",
                    b.Position.X >= -20.6f && b.End.X <= -11.1f && b.Position.Z >= 89.0f && b.End.Z <= 98.2f);
            }
            float roofTop = roof is Aabb ra ? ra.End.Y - o.Y : float.NaN;  // the chimney is Stone, so this is the ridge cap, not the chimney
            Report($"F-234 M6 D1 roof mesh top above origin {roofTop:F3} (9.702 +/- 0.035 = 13.86 x kit_scale)", Mathf.Abs(roofTop - 13.86f * M6KitScale) <= 0.035f);
            float doorH = float.IsFinite(groundDoorMinY) ? groundDoorMaxY - groundDoorMinY : float.NaN;
            Report($"F-234 M6 D1 door leaf height {doorH:F3} (2.24 +/- 0.07 = 3.2 x kit_scale)", float.IsFinite(doorH) && Mathf.Abs(doorH - 3.2f * M6KitScale) <= 0.07f);
        }

        private (List<Node3D> Roots, int HouseCount, int PrimCount) FindM6StreetRoots(Node3D m1Root)
        {
            var roots = new List<Node3D>();
            var seen = new HashSet<ulong>();
            int housesLoaded = 0;
            foreach (string slot in M6StreetSlots)
            {
                if (m1Root.FindChild($"M6_{slot}_Origin", true, false) is Node3D origin && seen.Add(origin.GetInstanceId()))
                {
                    roots.Add(origin);
                    housesLoaded++;
                }
            }
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is MeshInstance3D mi && mi.Name.ToString().StartsWith("M6_StreetDressing_") && seen.Add(mi.GetInstanceId()))
                    roots.Add(mi);
            }
            int prims = roots.SelectMany(r => r.FindChildren("*", "MeshInstance3D", true, false).OfType<MeshInstance3D>().Append(r as MeshInstance3D).OfType<MeshInstance3D>())
                .Distinct()
                .Sum(mi => mi.Mesh?.GetSurfaceCount() ?? 0);
            return (roots, housesLoaded, prims);
        }

        private void SetupAndVerifyM6Street(Node3D m1Root)
        {
            var (roots, housesLoaded, totalPrims) = FindM6StreetRoots(m1Root);
            _m6StreetRoots.Clear();
            _m6StreetRoots.AddRange(roots);
            _m6StreetPrims = totalPrims;

            Report($"F-234 M6 street houses loaded ({housesLoaded})", housesLoaded == 10);
            bool skipOne = OS.GetEnvironment("ATLAS_M6_SKIP_STREET_MAT") == "1";
            var (applied, unmatched) = ApplyM6KitMaterials(roots, skipFirstNonD1House: skipOne);
            Report($"F-234 M6 street materials applied ({applied} surfaces, {unmatched} unmatched)",
                housesLoaded == 10 && unmatched == 0 && applied == totalPrims && applied >= 30);
            Report($"F-234 M6 street primitives {totalPrims} <= 48", totalPrims > 0 && totalPrims <= 48);

            float groundY = M6StreetGroundY(m1Root, M6CamView9.Pos.X, M6CamView9.Pos.Z);
            float eyeDelta = Mathf.Abs(M6CamView9.Pos.Y - (groundY + 1.6f));
            Report($"F-234 M6 View 9 eye height matches ground + 1.60 m ({M6CamView9.Pos.Y:F2} vs {groundY + 1.6f:F2}, delta {eyeDelta:F3})",
                eyeDelta <= 0.15f);
        }

        private int _m6D1Overrides;

        // P2b.5: external kit maps (the GLB carries no images). ORM: R = AO (also the stone height), G = roughness, B = region tag (never metallic).
        private const string M6TexDir = "res://assets/models/env/maro-bell/m6-kit/textures/";
        private static readonly string[] M6TexFiles = { "m6_kit_basecolor.png", "m6_kit_normal.png", "m6_kit_orm.png", "m6_d1_detail.png", "m6_kit_detail.png" };
        private const float M6HeightmapScale = 0.12f;
        private const float M6AmbientSky = 0.35f, M6AmbientEnergy = 0.92f;
        private static readonly Color M6AmbientColor = new(0.86f, 0.82f, 0.76f);
        // shortcut: env override only for the parallax on/off crop pair (0 = no UV shift); drop it once the look is signed off.
        private static float M6HeightScale => float.TryParse(OS.GetEnvironment("ATLAS_M6_HEIGHTMAP_SCALE"), System.Globalization.NumberStyles.Float,
            System.Globalization.CultureInfo.InvariantCulture, out float s) ? s : M6HeightmapScale;

        private static StandardMaterial3D M6KitMaterial(Texture2D?[] t, bool detail, bool height, Texture2D? detailTex = null) => new StandardMaterial3D
        {
            AlbedoColor = Colors.White,
            VertexColorUseAsAlbedo = true,
            AlbedoTexture = t[0],
            NormalEnabled = true,
            NormalTexture = t[1],
            NormalScale = 1.0f,
            Roughness = 1.0f,
            RoughnessTexture = t[2],
            RoughnessTextureChannel = BaseMaterial3D.TextureChannel.Green,
            AOEnabled = true,
            AOTexture = t[2],
            AOTextureChannel = BaseMaterial3D.TextureChannel.Red,
            AOLightAffect = 0.0f,
            DetailEnabled = detail,
            DetailAlbedo = detail ? (detailTex ?? t[3]) : null,
            DetailBlendMode = BaseMaterial3D.BlendModeEnum.Mix,
            DetailUVLayer = BaseMaterial3D.DetailUV.UV2,
            // Godot reads the height map's red channel; with FlipTexture false white = high, so ORM R 1.0 (plaster, timber) gives no shift.
            HeightmapEnabled = height,
            HeightmapTexture = height ? t[2] : null,
            HeightmapFlipTexture = false,
            HeightmapScale = M6HeightScale,
            TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmapsAnisotropic,
            TextureRepeat = true,
        };

        private static Shader? _m6D1OpaqueShader;
        // Dedicated spatial shader matching StandardMaterial3D PBR + ORM + UV2 detail + heightmap parallax without Godot 4.7's `base_uv2 -= ofs;` bug.
        private static ShaderMaterial M6D1OpaqueMaterial(Texture2D?[] t)
        {
            _m6D1OpaqueShader ??= new Shader
            {
                Code = @"shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;
uniform vec4 albedo : source_color = vec4(1.0);
uniform sampler2D texture_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D texture_orm : hint_roughness_g, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D texture_normal : hint_roughness_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D texture_detail_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float heightmap_scale : hint_range(-16.0, 16.0, 0.001) = 0.12;
uniform float normal_scale : hint_range(-16.0, 16.0) = 1.0;
void fragment() {
	vec2 base_uv = UV;
	vec2 base_uv2 = UV2;
	vec3 view_dir = normalize(normalize(-VERTEX + EYE_OFFSET) * mat3(TANGENT, -BINORMAL, NORMAL));
	float depth = 1.0 - texture(texture_orm, base_uv).r;
	base_uv = base_uv - view_dir.xy * depth * heightmap_scale * 0.01;
	vec4 albedo_tex = texture(texture_albedo, base_uv) * COLOR;
	ALBEDO = albedo.rgb * albedo_tex.rgb;
	vec4 orm_tex = texture(texture_orm, base_uv);
	ROUGHNESS = orm_tex.g;
	SPECULAR = 0.5;
	METALLIC = 0.0;
	NORMAL_MAP = texture(texture_normal, base_uv).rgb;
	NORMAL_MAP_DEPTH = normal_scale;
	AO = orm_tex.r;
	AO_LIGHT_AFFECT = 0.0;
	vec4 detail_tex = texture(texture_detail_albedo, base_uv2);
	ALBEDO.rgb = mix(ALBEDO.rgb, detail_tex.rgb, detail_tex.a);
}"
            };
            var mat = new ShaderMaterial { Shader = _m6D1OpaqueShader };
            mat.SetShaderParameter("albedo", Colors.White);
            if (t[0] is Texture2D alb) mat.SetShaderParameter("texture_albedo", alb);
            if (t[1] is Texture2D nrm) mat.SetShaderParameter("texture_normal", nrm);
            if (t[2] is Texture2D orm) mat.SetShaderParameter("texture_orm", orm);
            if (t[3] is Texture2D det) mat.SetShaderParameter("texture_detail_albedo", det);
            mat.SetShaderParameter("heightmap_scale", M6HeightScale);
            mat.SetShaderParameter("normal_scale", 1.0f);
            return mat;
        }

        // Probe 2026-11-19: the runtime GltfDocument load already gives all 3 normal-mapped surfaces tangents, so none are generated here.
        private static bool HasTangents(Mesh m, int s) => m is ArrayMesh am && (am.SurfaceGetFormat(s) & Mesh.ArrayFormat.FormatTangent) != 0;

        // Glass, interior and flowers: untextured, shared by D1 and the kit houses.
        private static Dictionary<string, Material> M6PlainMaterials() => new()
        {
            ["M6_Glass"] = new StandardMaterial3D
            {
                AlbedoColor = Color.FromHtml("#384958"),
                Roughness = 0.08f,
                Metallic = 0.14f,
            },
            ["M6_Interior"] = new StandardMaterial3D
            {
                AlbedoColor = Color.FromHtml("#120F0D"),
                Roughness = 1.0f,
            },
            // P2b.4a: flower clusters carry foliage + bloom colours in COLOR_0 (white x vertex colour, like the kit parts).
            ["M6_Flowers"] = new StandardMaterial3D { AlbedoColor = Colors.White, VertexColorUseAsAlbedo = true, Roughness = 0.9f },
        };

        // Task 4.1c: kit houses carry wall/roof ageing in m6_kit_detail.png (UV2), while D1 keeps m6_d1_detail.png and the UV2-less module sheet stays detail: false.
        private static (int Applied, int Unmatched) ApplyM6KitMaterials(Node3D root)
            => ApplyM6KitMaterials(new[] { root });

        private static (int Applied, int Unmatched) ApplyM6KitMaterials(IEnumerable<Node3D> roots, bool skipFirstNonD1House = false)
        {
            var tex = M6TexFiles.Select(f => ResourceLoader.Exists(M6TexDir + f) ? GD.Load<Texture2D>(M6TexDir + f) : null).ToArray();
            var kitMat = M6KitMaterial(tex, detail: true, height: false, detailTex: tex[4]);
            var kitNoDetMat = M6KitMaterial(tex, detail: false, height: false);
            var d1Opaque = M6D1OpaqueMaterial(tex);
            var d1Door = M6KitMaterial(tex, detail: true, height: false, detailTex: tex[3]);
            var d1Roof = M6KitMaterial(tex, detail: false, height: false);
            var specs = M6PlainMaterials();
            specs["M6_KitOpaque"] = kitMat;
            specs["M6_RoofTile"] = kitMat;
            int applied = 0, unmatched = 0;
            bool skippedOne = false;
            var visited = new HashSet<ulong>();
            foreach (Node3D root in roots)
            {
                bool skipThisRoot = skipFirstNonD1House && !skippedOne && root.Name != "M6_D1_Origin" && !root.Name.ToString().StartsWith("M6_StreetDressing_");
                if (skipThisRoot) skippedOne = true;
                foreach (MeshInstance3D mi in root.FindChildren("*", "MeshInstance3D", true, false).OfType<MeshInstance3D>().Append(root as MeshInstance3D).OfType<MeshInstance3D>())
                {
                    if (!visited.Add(mi.GetInstanceId())) continue;
                    bool isD1 = mi.Name.ToString().StartsWith("M6_D1_");
                    for (int s = 0; mi.Mesh != null && s < mi.Mesh.GetSurfaceCount(); s++)
                    {
                        if (skipThisRoot) { unmatched++; continue; }
                        Material? m = mi.Mesh.SurfaceGetMaterial(s);
                        if (m == null || !specs.TryGetValue(m.ResourceName, out var spec)) { unmatched++; continue; }
                        if (spec == kitMat)
                        {
                            bool hasUv2 = mi.Mesh is ArrayMesh am && (am.SurfaceGetFormat(s) & Mesh.ArrayFormat.FormatTexUV2) != 0;
                            spec = isD1
                                ? (m.ResourceName == "M6_RoofTile" ? d1Roof : (mi.Name == "M6_D1_DoorLeaf" ? d1Door : d1Opaque))
                                : (hasUv2 ? kitMat : kitNoDetMat);
                            bool texOk = spec is StandardMaterial3D sm
                                ? (sm.AlbedoTexture != null && sm.NormalTexture != null && sm.RoughnessTexture != null && (!sm.DetailEnabled || sm.DetailAlbedo != null))
                                : (tex[0] != null && tex[1] != null && tex[2] != null && tex[3] != null);
                            if (!texOk) { unmatched++; continue; }
                        }
                        mi.SetSurfaceOverrideMaterial(s, spec);
                        applied++;
                    }
                }
            }
            return (applied, unmatched);
        }

        // World AABB of every mesh under a node.
        private static Aabb M6NodeAabb(Node3D n)
        {
            Aabb? box = null;
            foreach (MeshInstance3D mi in n.FindChildren("*", "MeshInstance3D", true, false).OfType<MeshInstance3D>().Append(n as MeshInstance3D).OfType<MeshInstance3D>())
            {
                Aabb b = mi.GlobalTransform * mi.GetAabb();
                box = box?.Merge(b) ?? b;
            }
            return box ?? new Aabb(n.GlobalPosition, Vector3.Zero);
        }

        // Task 3.11a / 4.6-R3: ground all 54 kit modules cleanly into 3 compact non-occluding shelves (shortest in front, tallest in back)
        // with a centered 15-module 2-storey exploded snap-grid join cluster in the back row for crisp Crop 22 verification.
        private static (Aabb Packed, int Shelves) PackM6Sheet(Node3D sheet)
        {
            const float maxW = 31f, gapX = 0.65f, joinGap = 1.5f;
            float floorY = sheet.GlobalPosition.Y, tan35 = Mathf.Tan(Mathf.DegToRad(35f));
            var joinSpecs = new Dictionary<string, Vector3>
            {
                ["M6K_corner_ground"] = new(-0.14f, 0.00f, 0.00f),
                ["M6K_foundation_plinth"] = new(0.00f, 0.00f, 0.00f),
                ["M6K_stone_bay_window_h4p0"] = new(0.00f, 0.00f, 0.00f),
                ["M6K_frame_ground_rect"] = new(0.00f, 0.00f, 0.26f),
                ["M6K_stone_bay_door_h4p0"] = new(1.88f, 0.00f, 0.00f),
                ["M6K_door_leaf_arched_plank"] = new(1.88f, 0.00f, 0.38f),
                ["M6K_jetty_band"] = new(0.00f, 2.86f, 0.00f),
                ["M6K_corner_upper"] = new(-0.14f, 3.12f, 0.315f),
                ["M6K_upper_bay_window"] = new(0.00f, 3.12f, 0.315f),
                ["M6K_frame_upper_rect"] = new(0.00f, 3.12f, 0.54f),
                ["M6K_upper_bay_brace_a"] = new(1.88f, 3.12f, 0.315f),
                ["M6K_roof_verge_s5p0"] = new(-0.14f, 5.72f, 0.315f),
                ["M6K_roof_eaves_s5p0"] = new(0.00f, 5.72f, 0.315f),
                ["M6K_roof_mid_s5p0"] = new(0.00f, 5.72f, 0.315f),
                ["M6K_roof_ridge_s5p0"] = new(0.00f, 5.72f, 0.315f),
            };
            var allNodes = sheet.FindChildren("M6K_*", "Node3D", true, false).OfType<Node3D>()
                .Where(n => n.GetParent() is not null && !n.GetParent().Name.ToString().StartsWith("M6K_")).ToArray();
            var joinNodes = new List<(Node3D Node, Aabb Box)>();
            var remNodes = new List<(Node3D Node, Aabb Box)>();
            foreach (Node3D n in allNodes)
            {
                string nm = n.Name.ToString();
                if (joinSpecs.TryGetValue(nm, out Vector3 off))
                {
                    n.GlobalPosition = new Vector3(off.X, floorY + 0.70f + off.Y, sheet.GlobalPosition.Z + off.Z);
                    joinNodes.Add((n, M6NodeAabb(n)));
                }
                else
                {
                    remNodes.Add((n, M6NodeAabb(n)));
                }
            }
            remNodes.Sort((a, b) =>
            {
                int c = Mathf.Round(a.Box.Size.Y * 100f).CompareTo(Mathf.Round(b.Box.Size.Y * 100f));
                if (c != 0) return c;
                c = Mathf.Round(a.Box.Size.Z * 100f).CompareTo(Mathf.Round(b.Box.Size.Z * 100f));
                return c != 0 ? c : string.CompareOrdinal(a.Node.Name.ToString(), b.Node.Name.ToString());
            });
            var shelves = new List<List<(Node3D Node, Aabb Box)>> { new() };
            float curW = 0f;
            foreach (var it in remNodes)
            {
                if (shelves[^1].Count > 0 && curW + it.Box.Size.X > maxW) { shelves.Add(new()); curW = 0f; }
                shelves[^1].Add(it);
                curW += it.Box.Size.X + gapX;
            }
            Aabb jbBox = joinNodes.Select(j => j.Box).Aggregate((a, b) => a.Merge(b));
            float zFront = sheet.GlobalPosition.Z;
            Aabb? all = null;
            for (int si = 0; si < shelves.Count; si++)
            {
                var sh = shelves[si];
                float hSh = sh.Max(it => it.Box.Size.Y);
                float dSh = sh.Max(it => it.Box.Size.Z);
                if (si == shelves.Count - 1 && joinNodes.Count > 0)
                {
                    int half = sh.Count / 2;
                    var leftSh = sh.Take(half).ToList();
                    var rightSh = sh.Skip(half).ToList();
                    float wL = leftSh.Sum(x => x.Box.Size.X) + gapX * Mathf.Max(0, leftSh.Count - 1);
                    float wR = rightSh.Sum(x => x.Box.Size.X) + gapX * Mathf.Max(0, rightSh.Count - 1);
                    float xCur = -(wL + joinGap + jbBox.Size.X + joinGap + wR) / 2f;
                    foreach (var it in leftSh)
                    {
                        var d = new Vector3(xCur - it.Box.Position.X, floorY - it.Box.Position.Y, zFront - it.Box.End.Z);
                        it.Node.GlobalPosition += d;
                        Aabb moved = new(it.Box.Position + d, it.Box.Size);
                        all = all?.Merge(moved) ?? moved;
                        xCur += it.Box.Size.X + gapX;
                    }
                    if (leftSh.Count > 0) xCur += joinGap - gapX;
                    var jd = new Vector3(xCur - jbBox.Position.X, 0f, zFront - jbBox.End.Z);
                    foreach (var j in joinNodes)
                    {
                        j.Node.GlobalPosition += jd;
                        Aabb moved = new(j.Box.Position + jd, j.Box.Size);
                        all = all?.Merge(moved) ?? moved;
                    }
                    xCur += jbBox.Size.X + joinGap;
                    foreach (var it in rightSh)
                    {
                        var d = new Vector3(xCur - it.Box.Position.X, floorY - it.Box.Position.Y, zFront - it.Box.End.Z);
                        it.Node.GlobalPosition += d;
                        Aabb moved = new(it.Box.Position + d, it.Box.Size);
                        all = all?.Merge(moved) ?? moved;
                        xCur += it.Box.Size.X + gapX;
                    }
                }
                else
                {
                    float wSh = sh.Sum(x => x.Box.Size.X) + gapX * Mathf.Max(0, sh.Count - 1);
                    float xCur = -wSh / 2f;
                    foreach (var it in sh)
                    {
                        var d = new Vector3(xCur - it.Box.Position.X, floorY - it.Box.Position.Y, zFront - it.Box.End.Z);
                        it.Node.GlobalPosition += d;
                        Aabb moved = new(it.Box.Position + d, it.Box.Size);
                        all = all?.Merge(moved) ?? moved;
                        xCur += it.Box.Size.X + gapX;
                    }
                }
                zFront -= dSh + hSh / tan35 + 0.55f;
            }
            return (all ?? new Aabb(), shelves.Count);
        }

        // Runtime glTF load of a committed kit plate GLB (sheet or lineup; never m6_kit.glb, which is in design units for the gates).
        private Node3D? LoadM6KitPlate(Node3D m1Root, string file, Vector3 at)
        {
            string path = ProjectSettings.GlobalizePath(M6KitDir + file);
            var doc = new GltfDocument();
            var state = new GltfState();
            Node3D? root = System.IO.File.Exists(path) && doc.AppendFromFile(path, state) == Error.Ok ? doc.GenerateScene(state) as Node3D : null;
            Report($"F-234 M6 {file} loads via GltfDocument", root != null);
            if (root == null) return null;
            root.Name = "M6_KitPlate_" + System.IO.Path.GetFileNameWithoutExtension(file);
            m1Root.AddChild(root);
            root.GlobalPosition = at;
            return root;
        }

        private static MeshInstance3D M6KitPlateGround(Node3D m1Root, Vector3 centre, Vector2 size)
        {
            var g = new MeshInstance3D
            {
                Name = $"M6_KitPlateGround_{m1Root.GetChildCount()}",
                Mesh = new PlaneMesh { Size = size },
                MaterialOverride = new StandardMaterial3D { AlbedoColor = new Color(0.45f, 0.43f, 0.40f), Roughness = 1.0f },
            };
            m1Root.AddChild(g);
            g.GlobalPosition = centre;
            return g;
        }

        // GLB COLOR_0 is linear float paint, so VertexColorIsSrgb stays false (Godot multiplies albedo by it in linear).
        private int ApplyM6D1Materials(Node3D m1Root)
        {
            var tex = M6TexFiles.Select(f => ResourceLoader.Exists(M6TexDir + f) ? GD.Load<Texture2D>(M6TexDir + f) : null).ToArray();
            int maps = tex.Count(t => t != null);
            int mips = tex.Count(t => t != null && t.GetImage()?.HasMipmaps() == true);
            var opaque = M6D1OpaqueMaterial(tex);
            var door = M6KitMaterial(tex, detail: true, height: false, detailTex: tex[3]);
            var roof = M6KitMaterial(tex, detail: false, height: false);
            var specs = M6PlainMaterials();
            specs["M6_KitOpaque"] = opaque;
            specs["M6_RoofTile"] = roof;
            _m6D1Overrides = 0;
            int textured = 0, tangents = 0, normalMapped = 0;
            var applied = new List<(string Mesh, Material Mat)>();
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null || !mi.Name.ToString().StartsWith("M6_D1_")) continue;
                for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
                {
                    Material? m = mi.Mesh.SurfaceGetMaterial(s);
                    if (m == null || !specs.TryGetValue(m.ResourceName, out var spec)) continue;
                    if (ReferenceEquals(spec, opaque) && mi.Name == "M6_D1_DoorLeaf") spec = door;
                    mi.SetSurfaceOverrideMaterial(s, spec);
                    applied.Add((mi.Name, spec));
                    _m6D1Overrides++;
                    bool kit = ReferenceEquals(spec, opaque) || ReferenceEquals(spec, door) || ReferenceEquals(spec, roof);  // glass, interior and flowers stay untextured
                    bool texOk = spec is StandardMaterial3D sm
                        ? (sm.AlbedoTexture != null && sm.NormalTexture != null && sm.RoughnessTexture != null && (!sm.DetailEnabled || sm.DetailAlbedo != null))
                        : (tex[0] != null && tex[1] != null && tex[2] != null && tex[3] != null);
                    if (!kit || texOk) textured++;
                    if (ReferenceEquals(spec, opaque) || (spec is StandardMaterial3D nm && nm.NormalEnabled)) { normalMapped++; if (HasTangents(mi.Mesh, s)) tangents++; }
                }
            }
            Report($"F-234 M6 D1 textured materials applied ({textured} surfaces, {maps} maps)", textured == 6 && maps == M6TexFiles.Length);
            Report($"F-234 M6 kit textures loaded with mipmaps ({mips}/{M6TexFiles.Length})", mips == M6TexFiles.Length);
            Report($"F-234 M6 D1 normal-mapped surfaces carry tangents ({tangents}/{normalMapped}, want 3/3)", tangents == 3 && normalMapped == 3);
            static bool HasHeight(Material mat) => mat is ShaderMaterial || (mat is StandardMaterial3D sm && sm.HeightmapEnabled);
            var withHeight = applied.Where(a => HasHeight(a.Mat)).Select(a => a.Mesh).Distinct().ToArray();
            var heightTex = opaque.GetShaderParameter("texture_orm").As<Texture2D>();
            float heightScale = opaque.GetShaderParameter("heightmap_scale").AsSingle();
            bool parallaxOk = withHeight.Length == 1 && withHeight[0] == "M6_D1_Opaque" && heightTex == tex[2] && tex[2] != null;
            Report($"F-234 M6 stone parallax on the Opaque surface only (height on: {(withHeight.Length == 0 ? "none" : string.Join(", ", withHeight))}, scale {heightScale:F2})", parallaxOk);
            return _m6D1Overrides;
        }

        private async Task RenderM6Views(Node3D m1Root, Camera3D m1Cam, string outDir)
        {
            SetupAndVerifyM6Houses(m1Root);
            SetupAndVerifyM6Street(m1Root);
            VerifyM6EnvRenderPreGate(m1Root);
            Godot.Environment? env = m1Root.GetChildren().OfType<WorldEnvironment>().FirstOrDefault()?.Environment;
            // Fix B (Ma): everything the M6 block changes is captured BEFORE it and restored in a finally (a throw in a spawn or a
            // save must not leave MSAA 4x, the warm ambient, hidden geometry or scale figures on for RunM4UncappedGpuProfile)
            string before = M6SceneState(m1Root, env);
            Viewport.Msaa msaaBefore = _vp!.Msaa3D;
            var ambBefore = (Sky: env?.AmbientLightSkyContribution ?? 0f, Col: env?.AmbientLightColor ?? Colors.Black, En: env?.AmbientLightEnergy ?? 0f);
            var hidden = new List<GeometryInstance3D>();
            List<Node3D> markers = new();
            List<Node3D> kit = new();  // Task 3.10: lineup + sheet roots and their ground planes, freed after the last M6 plate
            var kitNames = new List<string>();
            try
            {
                await RenderM6ViewsInner(m1Root, m1Cam, outDir, env, hidden, markers, kit);
            }
            finally
            {
                FreeM6ScaleMarkers(markers);
                kitNames.AddRange(kit.Where(GodotObject.IsInstanceValid).Select(n => n.Name.ToString()));
                FreeM6ScaleMarkers(kit);
                foreach (GeometryInstance3D mi in hidden) mi.Visible = true;
                _vp.Msaa3D = msaaBefore;
                if (env != null)
                {
                    env.AmbientLightSkyContribution = ambBefore.Sky;
                    env.AmbientLightColor = ambBefore.Col;
                    env.AmbientLightEnergy = ambBefore.En;
                }
            }
            int kitLeft = kitNames.Count(n => m1Root.FindChild(n, true, false) != null);
            Report($"F-234 M6 kit plates freed ({kitNames.Count} roots: {string.Join(", ", kitNames)}; {kitLeft} still in the tree)", kitNames.Count == 4 && kitLeft == 0);
            string after = M6SceneState(m1Root, env);
            Report($"F-234 M6 plate settings restored to their pre-M6 values (before {before}; after {after})", after == before);
        }

        // MSAA, ambient sky / colour / energy, visible GeometryInstance3D count and m1Root child count, read from the live scene.
        private string M6SceneState(Node3D m1Root, Godot.Environment? env)
        {
            int visible = 0;
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is GeometryInstance3D gi && gi.Visible) visible++;
            }
            return $"msaa {_vp!.Msaa3D}, size {_vp.Size}, ambient {env?.AmbientLightSkyContribution:F2}/{env?.AmbientLightColor.ToHtml()}/{env?.AmbientLightEnergy:F2}, visible geometry {visible}, children {m1Root.GetChildCount()}";
        }

        private async Task RenderM6ViewsInner(Node3D m1Root, Camera3D m1Cam, string outDir, Godot.Environment? env, List<GeometryInstance3D> hidden, List<Node3D> markers, List<Node3D> kit)
        {
            _vp!.Msaa3D = Viewport.Msaa.Msaa4X;  // M6 plates only; the caller restores it so M1-M5 plates and the GPU profile are unchanged
            // P2b.5: warm ambient fill for the M6 plates only (the blue sky ambient turned the shaded walls dark blue); restored with the MSAA.
            if (env != null)
            {
                env.AmbientLightSkyContribution = M6AmbientSky;
                env.AmbientLightColor = M6AmbientColor;
                env.AmbientLightEnergy = M6AmbientEnergy;
            }
            m1Cam.Projection = Camera3D.ProjectionType.Perspective;
            m1Cam.Fov = 54f;
            m1Cam.Position = M6CamView1.Pos;
            m1Cam.LookAt(M6CamView1.LookAt, Vector3.Up);
            // Scale markers on the paving in front of D1, clear of the door (z 94.8), with the road and the neighbours in frame.
            markers.AddRange(SpawnM6ScaleMarkers(m1Root, -10.0f, 91.6f));
            await Save(outDir, "m6_view1_d1_street_3q_raw.png");
            FreeM6ScaleMarkers(markers);

            // Ortho elevations: D1 only over a solid opaque ortho ground slab (M1_ValleyTerrain is a 0-thickness sloped sheet that
            // rises in front of View 3 and exposes D1's below-grade plinth/footings below y 8.52 in Views 3 and 4).
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is GeometryInstance3D mi && mi.Visible && !mi.Name.ToString().StartsWith("M6_D1_"))
                {
                    mi.Visible = false;
                    hidden.Add(mi);
                }
            }
            var orthoGround = new MeshInstance3D
            {
                Name = "M6_OrthoGround",
                Mesh = new BoxMesh { Size = new Vector3(17.0f, 4.0f, 17.0f) },
                MaterialOverride = new StandardMaterial3D
                {
                    AlbedoColor = Color.FromHtml("#647652"),
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    Roughness = 1.0f,
                },
            };
            m1Root.AddChild(orthoGround);
            orthoGround.GlobalPosition = new Vector3(-16.0f, 8.52f - 2.0f, 93.95f);
            try
            {
                m1Cam.Projection = Camera3D.ProjectionType.Orthogonal;
                foreach (var (view, file) in new[] { (M6OrthoFront, "m6_view2_d1_front_ortho.png"), (M6OrthoSide, "m6_view3_d1_side_ortho.png"), (M6OrthoBack, "m6_view4_d1_back_ortho.png") })
                {
                    m1Cam.Size = view.Size;
                    m1Cam.Position = view.Pos;
                    m1Cam.LookAt(view.Pos + view.Dir, Vector3.Up);
                    await Save(outDir, file);
                }
            }
            finally
            {
                orthoGround.GetParent()?.RemoveChild(orthoGround);
                orthoGround.QueueFree();
                foreach (GeometryInstance3D mi in hidden) mi.Visible = true;
                hidden.Clear();
            }

            m1Cam.Projection = Camera3D.ProjectionType.Perspective;
            m1Cam.Fov = 54f;
            m1Cam.Position = M6CamView5.Pos;
            m1Cam.LookAt(M6CamView5.LookAt, Vector3.Up);
            await Save(outDir, "m6_view5_d1_hero_3q_raw.png");

            // Beside the door (z 94.8, step to z 95.46), left of it as seen from view 6: right of it the feet fall below the frame.
            markers.AddRange(SpawnM6ScaleMarkers(m1Root, -12.15f, 96.5f));
            m1Cam.Position = M6CamView6.Pos;
            m1Cam.LookAt(M6CamView6.LookAt, Vector3.Up);
            await Save(outDir, "m6_view6_d1_mannequin_raw.png");
            Report($"F-234 M6 MSAA on for the M6 plates ({_vp.Msaa3D})", _vp.Msaa3D == Viewport.Msaa.Msaa4X);
            // The GPU profile after the M6 block renders through this camera: it keeps the view-6 camera it always had.
            var cam6 = (m1Cam.Transform, m1Cam.Projection, m1Cam.Fov, m1Cam.Size);
            Vector2I vpSize = _vp.Size;
            try
            {
                _vp.Size = new Vector2I(1920, 1080);  // kit plates are 16:9 (Task 3.11a)
                await RenderM6KitPlates(m1Root, m1Cam, outDir, hidden, markers, kit);
            }
            finally
            {
                (m1Cam.Transform, m1Cam.Projection, m1Cam.Fov, m1Cam.Size) = cam6;
                _vp.Size = vpSize;
                // Restore town geometry hidden during RenderM6KitPlates and hide the kit stage before rendering street views.
                foreach (Node3D k in kit) k.Visible = false;
                foreach (GeometryInstance3D mi in hidden) mi.Visible = true;
                hidden.Clear();
            }
            try
            {
                await RenderM6StreetViews(m1Root, m1Cam, outDir, markers);
            }
            finally
            {
                (m1Cam.Transform, m1Cam.Projection, m1Cam.Fov, m1Cam.Size) = cam6;
            }
            VerifyM6StaticPlateVisibility(m1Root);
        }

        // Task 4.4: 10-house street perspective views (9 eye, 10 3/4, 11 playable CameraRig) + View 10 draw-call delta.
        private async Task RenderM6StreetViews(Node3D m1Root, Camera3D m1Cam, string outDir, List<Node3D> markers)
        {
            m1Cam.Projection = Camera3D.ProjectionType.Perspective;
            m1Cam.Fov = 54f;

            // View 9: south end-setback eye height looking north up the street core, with 1.00/1.58 m scale figures beside D1's door.
            markers.AddRange(SpawnM6ScaleMarkers(m1Root, -11.7f, 95.8f, groundY: M6StreetGroundY(m1Root, -11.7f, 95.8f)));
            m1Cam.Position = M6CamView9.Pos;
            m1Cam.LookAt(M6CamView9.LookAt, Vector3.Up);
            await Save(outDir, "m6_view9_street_eye_raw.png");
            FreeM6ScaleMarkers(markers);

            // View 10: raised 3/4 from SE framing both sides + draw-call delta with/without the 10 street houses & dressing.
            m1Cam.Position = M6CamView10.Pos;
            m1Cam.LookAt(M6CamView10.LookAt, Vector3.Up);
            await Save(outDir, "m6_view10_street_3q_raw.png");
            try
            {
                for (int f = 0; f < 4; f++) await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                double withStreet = Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame);
                foreach (Node3D r in _m6StreetRoots) r.Visible = false;
                for (int f = 0; f < 4; f++) await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                double withoutStreet = Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame);
                double delta = withStreet - withoutStreet;
                double ceiling = 5.0 * _m6StreetPrims;
                Report($"F-234 M6 street draw calls with/without ({withStreet:F0}/{withoutStreet:F0}, delta {delta:F0}, ceiling {ceiling:F0})",
                    delta > 0 && delta <= ceiling);
            }
            finally
            {
                foreach (Node3D r in _m6StreetRoots) r.Visible = true;
            }

            // View 11: playable CameraRig defaults (_pitch 0.35 rad, _distance 7 m) behind player at (0, ground+1.30, 108) facing north.
            m1Cam.Position = M6CamView11.Pos;
            m1Cam.LookAt(M6CamView11.LookAt, Vector3.Up);
            await Save(outDir, "m6_view11_street_playcam_raw.png");
        }

        // Task 3.10: lineup (view 7) and exploded module sheet (view 8), after every D1 plate; the caller frees `kit` and restores `hidden`.
        private async Task RenderM6KitPlates(Node3D m1Root, Camera3D m1Cam, string outDir, List<GeometryInstance3D> hidden, List<Node3D> markers, List<Node3D> kit)
        {
            FreeM6ScaleMarkers(markers);  // view 6 figures out first: the hide pass below must not record nodes that are freed later
            Node3D? lineup = LoadM6KitPlate(m1Root, "m6_lineup.glb", M6LineupStage);
            if (lineup != null) kit.Add(lineup);
            Node3D? sheet = LoadM6KitPlate(m1Root, "m6_kit_sheet.glb", M6SheetStage);
            if (sheet != null) kit.Add(sheet);
            if (lineup == null || sheet == null) return;

            // Spec assumption "glTF mesh reuse imports as shared meshes": D2-v1 and its repeat point at the same glTF meshes (#6-#9).
            var parts = new[] { "Opaque", "Glass", "Interior", "Flowers" };
            var a = parts.Select(p => lineup.FindChild($"M6_D2v1_{p}", true, false) as MeshInstance3D).ToArray();
            var b = parts.Select(p => lineup.FindChild($"M6_D2v1r_{p}", true, false) as MeshInstance3D).ToArray();
            // shortcut: test-only mutation that breaks the reuse on purpose (Step 4a); never set outside a mutation run.
            if (OS.GetEnvironment("ATLAS_M6_LINEUP_NO_REUSE") == "1" && b[0]?.Mesh != null) b[0]!.Mesh = (Mesh)b[0]!.Mesh.Duplicate(true);
            int shared = Enumerable.Range(0, parts.Length).Count(i => a[i]?.Mesh != null && ReferenceEquals(a[i]!.Mesh, b[i]?.Mesh));
            Report($"F-234 M6 lineup D2-v1 instances share one mesh ({shared}/{parts.Length} parts; Opaque mesh ids {a[0]?.Mesh?.GetInstanceId().ToString() ?? "missing"} vs {b[0]?.Mesh?.GetInstanceId().ToString() ?? "missing"})", shared == parts.Length);

            var (lineupSurf, lineupMiss) = ApplyM6KitMaterials(lineup);
            Report($"F-234 M6 lineup kit materials applied ({lineupSurf} surfaces, {lineupMiss} unmatched; want 31 = D1 6 + 2 x D2 4 + D3 3 + D4 4 + D5 3 + D6 3 + D7 4)", lineupSurf == 31 && lineupMiss == 0);
            var (sheetSurf, sheetMiss) = ApplyM6KitMaterials(sheet);
            Report($"F-234 M6 kit sheet materials applied ({sheetSurf} surfaces, {sheetMiss} unmatched)", sheetSurf >= 54 && sheetMiss == 0);

            var groups = M6LineupGroups.Select(g => g.Select(n => lineup.FindChild(n, true, false) as Node3D).ToArray()).ToArray();
            int found = groups.Sum(g => g.Count(n => n != null));
            Report($"F-234 M6 lineup house nodes found for the two plates ({found}/8)", found == 8);
            if (found != 8) return;
            foreach (Node3D?[] g in groups)  // pack 0.5 m apart, centred on stage x (houses carry no rotation)
            {
                Aabb[] box = g.Select(n => M6NodeAabb(n!)).ToArray();
                float x = M6LineupStage.X - (box.Sum(b => b.Size.X) + M6LineupGap * (g.Length - 1)) / 2f;
                for (int i = 0; i < g.Length; i++)
                {
                    g[i]!.GlobalPosition += new Vector3(x - box[i].Position.X, 0f, 0f);
                    x += box[i].Size.X + M6LineupGap;
                }
            }
            (Aabb packed, int shelves) = PackM6Sheet(sheet);
            GD.Print($"{Tag}   NOTE  F-234 M6 kit sheet packed: {shelves} shelves, {packed.Size.X:F2} x {packed.Size.Z:F2} m, z {packed.Position.Z:F2}..{packed.End.Z:F2}, top y {packed.End.Y:F2}");

            // Ground under each stage (lineup GLB y 0 = street; sheet ground just under the grounded modules at M6SheetStage.Y).
            MeshInstance3D lineupGround = M6KitPlateGround(m1Root, M6LineupStage + new Vector3(0f, 0f, -5f), new Vector2(140f, 120f));
            MeshInstance3D sheetGround = M6KitPlateGround(m1Root, new Vector3(0f, M6SheetStage.Y - 0.02f, packed.GetCenter().Z), new Vector2(packed.Size.X + 14f, packed.Size.Z + 22f));
            kit.Add(lineupGround);
            kit.Add(sheetGround);
            // Town geometry off for the kit plates (the same hide / restore list the D1 ortho pass uses).
            foreach (GeometryInstance3D gi in m1Root.FindChildren("*", "GeometryInstance3D", true, false).OfType<GeometryInstance3D>())
            {
                if (!gi.Visible || kit.Any(k => k == gi || k.IsAncestorOf(gi))) continue;
                gi.Visible = false;
                hidden.Add(gi);
            }
            sheet.Visible = sheetGround.Visible = false;  // run 1: the sheet ground showed as a slab behind the lineup

            for (int grp = 0; grp < groups.Length; grp++)
            {
                for (int k = 0; k < groups.Length; k++)
                    foreach (Node3D? n in groups[k]) n!.Visible = k == grp;
                VerifyM6EnvRenderPreGate(m1Root, kit: true);
                Aabb door = M6NodeAabb((Node3D)lineup.FindChild(M6LineupDoorHouse[grp], true, false)!);
                // Beside the centre street door (door leaf ~0.84 m wide), 0.8 / 1.4 m out from the facade plane (glTF z 0).
                markers.AddRange(SpawnM6ScaleMarkers(m1Root, door.GetCenter().X + 0.85f, M6LineupStage.Z + 1.4f, groundY: M6LineupStage.Y));
                m1Cam.Projection = Camera3D.ProjectionType.Perspective;
                m1Cam.Fov = 54f;
                m1Cam.Position = M6CamView7.Pos;
                m1Cam.LookAt(M6CamView7.LookAt, Vector3.Up);
                if (grp == 0) await Save(outDir, "m6_view7a_lineup_d1_d3_d6_d7_3q_raw.png");
                else await Save(outDir, "m6_view7b_lineup_d2_d4_d5_d2r_3q_raw.png");
                m1Cam.Projection = Camera3D.ProjectionType.Orthogonal;
                m1Cam.Size = M6OrthoLineup[grp].Size;
                m1Cam.Position = M6OrthoLineup[grp].Pos;
                m1Cam.LookAt(M6OrthoLineup[grp].Pos + M6OrthoLineup[grp].Dir, Vector3.Up);
                if (grp == 0) await Save(outDir, "m6_view7c_lineup_d1_d3_d6_d7_elev_ortho.png");
                else await Save(outDir, "m6_view7d_lineup_d2_d4_d5_d2r_elev_ortho.png");
                FreeM6ScaleMarkers(markers);
            }

            foreach (Node3D? n in groups.SelectMany(g => g)) n!.Visible = true;  // all 8 (overlapping) for the draw-call delta
            m1Cam.Projection = Camera3D.ProjectionType.Perspective;
            m1Cam.Fov = 54f;
            m1Cam.Position = M6CamView7.Pos;
            m1Cam.LookAt(M6CamView7.LookAt, Vector3.Up);
            for (int f = 0; f < 4; f++) await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            double withLineup = Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame);
            lineup.Visible = false;
            for (int f = 0; f < 4; f++) await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            double withoutLineup = Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame);
            // A measurement, not a ceiling verdict (brief: <= 4 per house + shadows expected); it only has to show the lineup was drawn.
            Report($"F-234 M6 lineup draw calls with/without ({withLineup:F0}/{withoutLineup:F0}, delta {withLineup - withoutLineup:F0}; 8 houses, 32 surfaces)", withLineup > withoutLineup);

            lineupGround.Visible = false;
            sheet.Visible = sheetGround.Visible = true;
            m1Cam.Projection = Camera3D.ProjectionType.Orthogonal;
            m1Cam.Size = M6OrthoKit.Size;
            m1Cam.Position = M6OrthoKit.Pos;
            m1Cam.LookAt(M6OrthoKit.Pos + M6OrthoKit.Dir, Vector3.Up);
            await Save(outDir, "m6_view8_kit_exploded_ortho.png");
        }

        // Owner 2026-11-19: the smallest and the largest playable sizes, dwarf woman 1.00 m and ogre man 1.58 m (plates only), as the
        // bespoke folk girl (native 1.30 m) scaled uniformly, 0.6 m apart along z, feet on the terrain. Grey boxes when the bespoke tier is missing.
        private List<Node3D> SpawnM6ScaleMarkers(Node3D m1Root, float x, float z, float? groundY = null)
        {
            float[] heights = { 1.00f, 1.58f };
            ResolveTier tier = ResolveTier.Capsule;  // no registry counts as the capsule fallback
            AssetRegistry.Instance?.Resolve(PipelineCharVerify.MaroGirlKey, out tier);
            var terrain = m1Root.FindChild("M1_ValleyTerrain", true, false) as MeshInstance3D;
            var made = new List<Node3D>();
            var feet = new List<string>();
            for (int i = 0; i < heights.Length; i++)
            {
                float h = heights[i];
                var at = new Vector3(x, groundY ?? M6TerrainY(terrain, x, z - 0.6f * i), z - 0.6f * i);  // groundY: a kit stage ground, not the terrain
                feet.Add($"{h:F2} m at ({at.X:F2}, {at.Y:F3}, {at.Z:F2})");
                if (tier == ResolveTier.Bespoke)
                {
                    var girl = new EntityView(EntityKind.Npc, PipelineCharVerify.MaroGirlKey);
                    m1Root.AddChild(girl.Root);
                    girl.Root.GlobalPosition = at;
                    girl.Root.Scale *= h / 1.30f;  // uniform on x, y and z
                    foreach (Label3D l in girl.Root.FindChildren("*", "Label3D", true, false).OfType<Label3D>()) l.Visible = false;  // no nameplate on a size marker
                    made.Add(girl.Root);
                    continue;
                }
                var box = new MeshInstance3D
                {
                    Name = $"M6_ScaleMarkerBox_{i}",
                    Mesh = new BoxMesh { Size = new Vector3(0.4f, 1.30f, 0.3f) * (h / 1.30f) },
                    MaterialOverride = new StandardMaterial3D { AlbedoColor = new Color(0.5f, 0.5f, 0.5f) },
                };
                m1Root.AddChild(box);
                box.GlobalPosition = at + new Vector3(0f, h / 2f, 0f);
                made.Add(box);
            }
            if (tier == ResolveTier.Bespoke) Report("F-234 M6 scale markers are the bespoke maro_folk_girl", true);
            GD.Print($"{Tag}   NOTE  F-234 M6 scale markers (folk girl tier {tier}{(tier == ResolveTier.Bespoke ? "" : ", grey boxes")}): " + string.Join("; ", feet));
            return made;
        }

        // Out of the tree now (QueueFree waits for the frame end: the ortho pass would hide and later touch the freed nodes).
        private static void FreeM6ScaleMarkers(List<Node3D> markers)
        {
            foreach (Node3D n in markers)
            {
                if (!GodotObject.IsInstanceValid(n)) continue;
                n.GetParent()?.RemoveChild(n);
                n.QueueFree();
            }
            markers.Clear();
        }

        // Terrain height under (x, z) from the terrain mesh itself (falls back to the D1 floor 8.606 when it is missing or missed).
        private static float M6TerrainY(MeshInstance3D? terrain, float x, float z)
        {
            if (terrain?.Mesh == null) return 8.606f;
            Transform3D xf = terrain.GlobalTransform;
            Vector3[] f = terrain.Mesh.GetFaces();
            var from = new Vector3(x, 200f, z);
            for (int i = 0; i + 2 < f.Length; i += 3)
            {
                Variant hit = Geometry3D.RayIntersectsTriangle(from, Vector3.Down, xf * f[i], xf * f[i + 1], xf * f[i + 2]);
                if (hit.VariantType == Variant.Type.Vector3) return hit.AsVector3().Y;
            }
            return 8.606f;
        }

        // Walkable street ground Y under (x, z) across M2_Junction_J03 / M2_Route02 / M2_Route21 / M2_Route22 / M1_ValleyTerrain (max Y wins).
        private static float M6StreetGroundY(Node3D m1Root, float x, float z)
        {
            float best = float.NegativeInfinity;
            var from = new Vector3(x, 200f, z);
            var st = new Stack<Node>();
            st.Push(m1Root);
            while (st.Count > 0)
            {
                Node cur = st.Pop();
                foreach (Node c in cur.GetChildren()) st.Push(c);
                if (cur is not MeshInstance3D mi || mi.Mesh == null) continue;
                string n = mi.Name.ToString();
                if (!(n == "M2_Junction_J03" || n == "M2_Route02_MainBlvd_Tier1B"
                      || n.StartsWith("M2_Route21_") || n.StartsWith("M2_Route22_") || n == "M1_ValleyTerrain"))
                    continue;
                Transform3D xf = mi.GlobalTransform;
                Vector3[] f = mi.Mesh.GetFaces();
                for (int i = 0; i + 2 < f.Length; i += 3)
                {
                    Variant hit = Geometry3D.RayIntersectsTriangle(from, Vector3.Down, xf * f[i], xf * f[i + 1], xf * f[i + 2]);
                    if (hit.VariantType == Variant.Type.Vector3) best = Mathf.Max(best, hit.AsVector3().Y);
                }
            }
            return float.IsNegativeInfinity(best) ? 8.606f : best;
        }

        // kit: false = the D1 + street views (before the plates), true = the lineup view (in the kit pass, with only the kit stage visible).
        private void VerifyM6EnvRenderPreGate(Node3D m1Root, bool kit = false)
        {
            PhysicsDirectSpaceState3D? space = m1Root.GetWorld3D()?.DirectSpaceState;
            if (space == null)
            {
                Report("F-234 M6 EnvRenderPreGate camera sightline gates ran (no physics space: M6 sightline gates not measured)", false);
                return;
            }

            var mutNodes = new List<Node3D>();
            if (!kit && OS.GetEnvironment("ATLAS_M6_VIEW9_INTO_WALL") == "1")
            {
                var wall = new MeshInstance3D
                {
                    Name = "M1_Z2_Mut_View9Wall",
                    Mesh = new BoxMesh { Size = new Vector3(8.0f, 5.0f, 1.0f) },
                };
                m1Root.AddChild(wall);
                wall.GlobalPosition = new Vector3(0.0f, 10.0f, 114.0f);
                mutNodes.Add(wall);
            }
            if (!kit && OS.GetEnvironment("ATLAS_M6_LOWER_AWNING_D1") == "1")
            {
                var awning = new MeshInstance3D
                {
                    Name = "M1_Z2_Mut_LoweredAwning",
                    Mesh = new BoxMesh { Size = new Vector3(0.90f, 2.20f, 2.0f) },
                };
                m1Root.AddChild(awning);
                awning.GlobalPosition = new Vector3(-12.10f, 9.75f, 94.82f);
                mutNodes.Add(awning);
            }

            try
            {
                var m6D1Target = new Aabb(new Vector3(-19.85f, 8.004f, 90.065f), new Vector3(8.61f, 11.2f, 7.77f));  // D1 world box after placement (Fix A: 100 % box x kit_scale about the origin)
                string[] d1Subject = { "M6_D1_" };
                var m6LineupTarget = new Aabb(new Vector3(-15.5f, 400.0f, -261.1f), new Vector3(31.0f, 10.8f, 12.6f));  // the wider packed group (A, 30.6 m) + 0.2 m at M6LineupStage, from the street up (the ground would block the buried plinths)
                string[] lineupSubject = { "M6_D" };  // the lineup houses (town D1 is hidden in the kit pass)
                var m6StreetCoreTarget = new Aabb(new Vector3(-20.0f, 8.0f, 78.5f), new Vector3(40.0f, 12.0f, 35.5f));
                var m6D1DoorTarget = new Aabb(new Vector3(-12.79f, 8.61f, 94.19f), new Vector3(0.04f, 2.24f, 1.26f));
                var m6SignW1Target = new Aabb(new Vector3(-12.50f, 10.05f, 106.10f), new Vector3(0.58f, 0.56f, 0.70f));
                var m6SignE2Target = new Aabb(new Vector3(12.02f, 10.39f, 100.40f), new Vector3(0.58f, 0.56f, 0.70f));
                var m6SignE4Target = new Aabb(new Vector3(12.12f, 10.78f, 86.15f), new Vector3(0.58f, 0.56f, 0.70f));
                var m6SignW5Target = new Aabb(new Vector3(-12.40f, 10.94f, 81.10f), new Vector3(0.58f, 0.56f, 0.70f));
                string[] streetSubject = { "M6_W", "M6_E", "M6_D1", "M6_StreetDressing" };
                string[] d1DoorSubject = { "M6_D1_DoorLeaf" };  // does NOT skip M6_D1_Opaque or awnings/stalls
                string[] w1SignSubject = { "M6_W1_" };
                string[] e2SignSubject = { "M6_E2_" };
                string[] e4SignSubject = { "M6_E4_" };
                string[] w5SignSubject = { "M6_W5_" };

                var camChecks = new (string ViewId, Vector3 CamPos, Aabb TargetAabb, string[] Subject)[]
                {
                    ("M6_View1_D1Street3Q", M6CamView1.Pos, m6D1Target, d1Subject),
                    ("M6_View5_D1Hero3Q", M6CamView5.Pos, m6D1Target, d1Subject),
                    ("M6_View6_D1Mannequin", M6CamView6.Pos, m6D1Target, d1Subject),
                    ("M6_View7_Lineup", M6CamView7.Pos, m6LineupTarget, lineupSubject),
                    ("M6_View9_StreetEye", M6CamView9.Pos, m6StreetCoreTarget, streetSubject),
                    ("M6_View9_D1Door", M6CamView9.Pos, m6D1DoorTarget, d1DoorSubject),
                    ("M6_View10_Street3Q", M6CamView10.Pos, m6StreetCoreTarget, streetSubject),
                    ("M6_View11_StreetPlayCam", M6CamView11.Pos, m6StreetCoreTarget, streetSubject),
                    ("M6_View11_D1Door", M6CamView11.Pos, m6D1DoorTarget, d1DoorSubject),
                    ("M6_View11_SignE4", M6CamView11.Pos, m6SignE4Target, e4SignSubject),
                    ("M6_View11_SignW5", M6CamView11.Pos, m6SignW5Target, w5SignSubject),
                };

                // M1 houses carry no colliders, so the M5 filter (M5_* only) could never be blocked by them:
                // test rays against the render triangles of every street house (M1_Z2_*, M1_DistrictHouse_*, M6_*).
                var occluders = new List<(string Name, Aabb Bounds, Vector3[] Tris)>();
                var occStack = new Stack<Node>();
                occStack.Push(m1Root);
                while (occStack.Count > 0)
                {
                    Node cur = occStack.Pop();
                    foreach (Node ch in cur.GetChildren()) occStack.Push(ch);
                    if (cur is not MeshInstance3D mi || mi.Mesh == null || !mi.IsVisibleInTree()) continue;
                    string n = mi.Name.ToString();
                    if (!(n.StartsWith("M1_Z2_") || n.StartsWith("M1_DistrictHouse_") || n.StartsWith("M6_")))
                        continue;
                    Vector3[] faces = mi.Mesh.GetFaces();
                    if (faces.Length == 0) continue;
                    Transform3D xf = mi.GlobalTransform;
                    for (int i = 0; i < faces.Length; i++) faces[i] = xf * faces[i];
                    occluders.Add((n, xf * mi.GetAabb(), faces));
                }

                void RunCheck((string ViewId, Vector3 CamPos, Aabb TargetAabb, string[] Subject) chk)
                {
                    Aabb grownTarget = chk.TargetAabb.Grow(0.05f);
                    // A clear sightline to empty air proves nothing: a subject mesh must actually sit in the target box.
                    int inBox = occluders.Count(o => chk.Subject.Any(pre => o.Name.StartsWith(pre)) && o.Bounds.Intersects(chk.TargetAabb));
                    Report($"F-234 M6 EnvRenderPreGate subject mesh inside target ({chk.ViewId}: {inBox} subject mesh(es))", inBox > 0);
                    string? MeshOccluder(Vector3 from, Vector3 to)
                    {
                        foreach (var occ in occluders)
                        {
                            if (chk.Subject.Any(pre => occ.Name.StartsWith(pre))) continue;
                            if (!occ.Bounds.IntersectsSegment(from, to)) continue;
                            if (SegmentHitsTriangles(from, to, occ.Tris, grownTarget)) return occ.Name;
                        }
                        return null;
                    }
                    var sl = EnvRenderPreGate.CheckCameraSightline(space, chk.CamPos, chk.TargetAabb, maxOcclusionRatio: 0.4f, extraOccluder: MeshOccluder);
                    Report($"F-234 M6 EnvRenderPreGate camera sightline unoccluded ({chk.ViewId}: blocked={sl.BlockedRayCount}/{sl.TotalRayCount}, occl={sl.OcclusionRatio:P0}, blocker={sl.BlockingColliderName ?? "none"}, meshOccluders={occluders.Count})",
                        sl.Passed);
                }

                foreach (var chk in camChecks.Where(c => (c.ViewId == "M6_View7_Lineup") == kit))
                    RunCheck(chk);

                if (!kit)
                {
                    // W1/E2 signs are outside the 4:3 54-deg frustum of View 9/11 (env-cam-parity checks CAM_CHECK_ENTRY_RE),
                    // so verify all 4 street sign boards directly against awnings/stalls using local Vector3 positions.
                    Vector3 v9Pos = M6CamView9.Pos;
                    Vector3 v11Pos = M6CamView11.Pos;
                    var signChecks = new (string ViewId, Vector3 CamPos, Aabb TargetAabb, string[] Subject)[]
                    {
                        ("M6_View9_SignW1", v9Pos, m6SignW1Target, w1SignSubject),
                        ("M6_View9_SignE2", v9Pos, m6SignE2Target, e2SignSubject),
                        ("M6_View9_SignE4", v9Pos, m6SignE4Target, e4SignSubject),
                        ("M6_View9_SignW5", v9Pos, m6SignW5Target, w5SignSubject),
                        ("M6_View11_SignW1", v11Pos, m6SignW1Target, w1SignSubject),
                        ("M6_View11_SignE2", v11Pos, m6SignE2Target, e2SignSubject),
                    };
                    foreach (var sc in signChecks)
                        RunCheck(sc);
                }
            }
            finally
            {
                FreeM6ScaleMarkers(mutNodes);
            }
        }

        // Reports whether each of the 7 static M1/M2/M5 plates sees any of the 10 M6 street houses (never hardcoded).
        private void VerifyM6StaticPlateVisibility(Node3D m1Root)
        {
            var streetBoxes = _m6StreetRoots
                .Where(r => !r.Name.ToString().StartsWith("M6_StreetDressing_"))
                .Select(M6NodeAabb)
                .ToList();

            const float aspect = 4.0f / 3.0f;
            var plates = new (string Name, bool Ortho, Vector3 Pos, Vector3 LookAt, float FovOrSize, float Near, float Far)[]
            {
                ("m1_view4_godot_player_eye_south.png", false, new Vector3(-2.4f, 5.47f, 156.0f), new Vector3(0.0f, 30.0f, -85.0f), 54f, 0.2f, 1400f),
                ("m2_view4_godot_uphill_player_eye.png", false, new Vector3(-2.4f, 5.47f, 156.0f), new Vector3(0.0f, 30.0f, -85.0f), 54f, 0.2f, 1400f),
                ("m1_view4b_godot_boulevard_eye.png", false, new Vector3(1.2f, 9.65f, 80.0f), new Vector3(0.0f, 39.0f, -115.0f), 54f, 0.2f, 1400f),
                ("m5_view1a_sanctuary_ortho_front_raw.png", true, new Vector3(0.0f, 54.5f, 12.0f), new Vector3(0.0f, 54.5f, -106.0f), 92.0f, 0.5f, 220f),
                ("m5_view1b_sanctuary_ortho_side_raw.png", true, new Vector3(95.0f, 53.5f, -74.0f), new Vector3(0.0f, 53.5f, -74.0f), 116.0f, 0.5f, 220f),
                ("m5_view5_sanctuary_arch_stairs_shot4_raw.png", false, M5CamView5.Pos, M5CamView5.LookAt, 56f, 0.2f, 1400f),
                ("m5_view6b_grand_stair_balustrade_closeup_raw.png", false, M5CamView6B.Pos, M5CamView6B.LookAt, 44f, 0.2f, 1400f),
            };

            foreach (var p in plates)
            {
                bool sees = streetBoxes.Any(b => M6AabbInCameraFrustum(b, p.Ortho, p.Pos, p.LookAt, p.FovOrSize, aspect, p.Near, p.Far));
                Report($"F-234 M6 static plate {p.Name} sees M6 houses: {(sees ? "yes" : "no")}", true);
            }
        }

        private static bool M6AabbInCameraFrustum(Aabb box, bool ortho, Vector3 pos, Vector3 lookAt, float fovOrSize, float aspect, float near, float far)
        {
            Vector3 fwd = (lookAt - pos).Normalized();
            Vector3 right = fwd.Cross(Vector3.Up);
            right = right.LengthSquared() < 1e-6f ? Vector3.Right : right.Normalized();
            Vector3 up = right.Cross(fwd).Normalized();

            float minD = float.PositiveInfinity, maxD = float.NegativeInfinity;
            float minX = float.PositiveInfinity, maxX = float.NegativeInfinity;
            float minY = float.PositiveInfinity, maxY = float.NegativeInfinity;
            for (int i = 0; i < 8; i++)
            {
                Vector3 corner = box.GetEndpoint(i) - pos;
                float d = corner.Dot(fwd);
                float x = corner.Dot(right);
                float y = corner.Dot(up);
                minD = Mathf.Min(minD, d); maxD = Mathf.Max(maxD, d);
                minX = Mathf.Min(minX, x); maxX = Mathf.Max(maxX, x);
                minY = Mathf.Min(minY, y); maxY = Mathf.Max(maxY, y);
            }
            if (maxD < near || minD > far) return false;
            if (ortho)
            {
                float halfH = fovOrSize * 0.5f;
                float halfW = halfH * aspect;
                return maxX >= -halfW && minX <= halfW && maxY >= -halfH && minY <= halfH;
            }
            float tanHalfV = Mathf.Tan(Mathf.DegToRad(fovOrSize * 0.5f));
            float tanHalfH = tanHalfV * aspect;
            // Conservative separating-axis check at closest positive depth inside [near, far].
            float dMaxPos = Mathf.Max(near, maxD);
            return maxX >= -tanHalfH * dMaxPos && minX <= tanHalfH * dMaxPos
                && maxY >= -tanHalfV * dMaxPos && minY <= tanHalfV * dMaxPos;
        }
    }
}
