using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using AtlasWorld.Client.Content;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// ATLAS_VERIFY_CLOVER_SOUTH_GATE=1 probe (F-359): loads the real PlaytestSandbox on clover-south-gate,
    /// renders 5 fixed Forward+ cameras to labeled 1280x720 PNGs, and fails closed on asset, debug-clutter,
    /// water_basin, ground-contact and renderer checks.
    /// </summary>
    public sealed partial class CloverSouthGateVerify : Node
    {
        private const string Tag = "[CloverSouthGateVerify]";
        private const string MapId = "clover-south-gate";
        private const string SandboxScene = "res://scenes/PlaytestSandbox.tscn";
        private const double WatchdogMs = 240_000;
        private const int SettleFrames = 6;
        private const int FirstShotFrames = 120;
        private const int ShotFrames = 45;
        private const float MaxGroundDelta = 0.1f;
        private const float MaxAuthoredYDelta = 0.25f;
        private const double MinLumaStdDev = 0.02;
        private const int ShotW = 1280;
        private const int ShotH = 720;

        [DllImport("libc", EntryPoint = "_exit")]
        private static extern void PosixExit(int status);

        private sealed record Shot(string File, string Label, Vector2 Focus, Vector3 Eye, Vector3 Target, float Fov, bool EyeIsGroundRelative);

        // +Z south, -Z north, +X east. Eye/Target Y are metres above sampled ground when EyeIsGroundRelative.
        private static readonly Shot[] Shots =
        {
            new("01-godot-aerial-se-nw.png", "01 Aerial SE->NW", new Vector2(0f, -10f),
                new Vector3(60f, 40f, 46f), new Vector3(-8f, 0f, -20f), 55f, false),
            new("02-godot-l1-arrival-eye.png", "02 L1 Toll-Arch arrival, eye 1.5 m, looking S", new Vector2(0f, -40f),
                new Vector3(0f, 1.5f, -69f), new Vector3(0f, 1.2f, -20f), 62f, true),
            new("03-godot-l2-kiln-mill.png", "03 L2 Hearth-Kiln Mill + terraces", new Vector2(22f, -6f),
                new Vector3(9f, 7f, 12f), new Vector3(22f, 2.5f, -5f), 55f, true),
            new("04-godot-l3-aqueduct-basin.png", "04 L3 Aqueduct + water basin + bridge", new Vector2(-6f, 26f),
                new Vector3(3f, 5.5f, 37f), new Vector3(-5f, 0.8f, 25.5f), 55f, true),
            new("05-godot-l4-lake-overlook.png", "05 L4 Overlook + Tovin Shrine, eye 1.5 m, facing NW", new Vector2(-46f, -22f),
                new Vector3(-40f, 1.5f, -19f), new Vector3(-54f, 1.2f, -30f), 60f, true),
        };

        private readonly Stopwatch _total = new();
        private readonly List<string> _reasons = new();
        private readonly List<string> _pngs = new();
        private readonly Dictionary<string, (float Min, float Max)> _groundDeltas = new();
        private readonly Dictionary<string, float> _authoredYDeltas = new();
        private Dictionary<string, float>? _fileYs;

        private string _shotDir = "";
        private PlaytestSandboxRoot? _sandbox;
        private Camera3D? _cam;
        private Label? _label;
        private int _phaseFrames;
        private int _shot = -1;
        private int _nodePropsExpected;
        private int _gpuPropsExpected;
        private bool _waterRendered;
        private bool _waterShaderV3;
        private long _maxDrawCalls;
        private bool _finished;

        public override void _Ready()
        {
            _total.Start();
            ProcessMode = ProcessModeEnum.Always;
            _shotDir = OS.GetEnvironment("ATLAS_CLOVER_SHOT_DIR");
            if (_shotDir == "") _shotDir = OS.GetEnvironment("ATLAS_VERIFY_OUT_DIR");
            if (_shotDir == "") _shotDir = Path.Combine(Path.GetTempPath(), "clover-south-gate-verify");
            DisplayServer.WindowSetSize(new Vector2I(ShotW, ShotH));
            GD.Print($"{Tag} BEGIN map={MapId} shot_dir={_shotDir}");
        }

        public override void _Process(double delta)
        {
            if (_finished) return;
            try
            {
                Step();
            }
            catch (Exception ex)
            {
                Finish($"exception {ex.GetType().Name}: {ex.Message}");
            }
        }

        private void Step()
        {
            if (_total.Elapsed.TotalMilliseconds > WatchdogMs)
            {
                Finish($"timeout total_ms>{WatchdogMs}");
                return;
            }
            if (_sandbox == null)
            {
                // Deferred AddChild runs before the delete queue: wait until VerticalSlice is really gone.
                if (GetTree().CurrentScene == null) LoadSandbox();
                return;
            }

            _phaseFrames++;
            if (_shot < 0)
            {
                if (_phaseFrames < SettleFrames) return;
                if (!Setup()) return;
                BeginShot(0);
                return;
            }

            if (_phaseFrames < (_shot == 0 ? FirstShotFrames : ShotFrames)) return;
            CaptureShot();
            if (_finished) return;
            if (_shot + 1 < Shots.Length) BeginShot(_shot + 1);
            else Evaluate();
        }

        private void LoadSandbox()
        {
            OS.SetEnvironment("ATLAS_MAP_ID", MapId);
            var packed = ResourceLoader.Load<PackedScene>(SandboxScene);
            if (packed?.Instantiate() is not PlaytestSandboxRoot sandbox)
            {
                Finish($"sandbox_load_failed {SandboxScene}");
                return;
            }
            _sandbox = sandbox;
            AddChild(_sandbox);
            _phaseFrames = 0;
        }

        private bool Setup()
        {
            var sandbox = _sandbox!;
            UnifiedMapDocument? doc = sandbox.MapDocument;
            if (doc?.IsSceneFirst == true && sandbox.ActiveMapId == MapId)
            {
                // Scene-first maps carry no file props, chunk lake or basin structures: the generic capture owns their checks.
                GD.Print($"{Tag} scene-first map: handing over to ZoneShowcaseCapture");
                _finished = true;
                Freeze(sandbox);
                AddChild(new ZoneShowcaseCapture(sandbox, _shotDir) { Name = "ZoneShowcaseCapture" });
                return false;
            }
            _fileYs = LoadFilePropYs();
            int fileProps = _fileYs?.Count ?? -1;
            int docProps = doc?.Props.Count ?? -1;
            GD.Print($"{Tag} map active={sandbox.ActiveMapId} doc_props={docProps} file_props={fileProps}");
            if (sandbox.ActiveMapId != MapId)
            {
                Finish($"active_map={sandbox.ActiveMapId}!={MapId}");
                return false;
            }
            if (doc == null || fileProps <= 0 || docProps != fileProps)
            {
                Finish($"map_doc_not_real_file doc_props={docProps} file_props={fileProps}");
                return false;
            }
            if (sandbox.ChunkStreamer == null)
            {
                Finish("chunk_streamer_missing");
                return false;
            }

            Freeze(sandbox);
            HideNonWorld();
            // Park grass actor_pos far outside the map so the shader's default (4.2, 5.2, -1.5) never cuts a bald circle
            sandbox.CloverLookdevHandles?.SetGrassActorPos(new Vector3(9999f, 0f, 9999f));
            _cam = new Camera3D { Name = "CloverProbeCamera", Near = 0.1f, Far = 900f };
            AddChild(_cam);
            _cam.MakeCurrent();
            var layer = new CanvasLayer { Name = "CloverProbeLabel", Layer = 100 };
            AddChild(layer);
            _label = new Label { Position = new Vector2(14f, 10f) };
            _label.AddThemeFontSizeOverride("font_size", 18);
            _label.AddThemeColorOverride("font_color", Colors.White);
            _label.AddThemeColorOverride("font_outline_color", new Color(0f, 0f, 0f, 0.85f));
            _label.AddThemeConstantOverride("outline_size", 6);
            layer.AddChild(_label);

            CheckAssets(doc);
            CheckDebugClutter(sandbox);
            CheckRenderer();
            _nodePropsExpected = doc.Props.Count(p => !MapChunkStreamer.IsGpuInstancedClutterAsset(p));
            _gpuPropsExpected = doc.Props.Count - _nodePropsExpected;
            return true;
        }

        // The streamer overwrites doc prop.Y with sampled ground, so the authored Y must come from the file.
        private static Dictionary<string, float>? LoadFilePropYs()
        {
            string path = UnifiedMapDocument.ResolveMapFilePath(MapId);
            if (!File.Exists(path)) return null;
            using var json = JsonDocument.Parse(File.ReadAllText(path));
            if (!json.RootElement.TryGetProperty("props", out var props) || props.ValueKind != JsonValueKind.Array) return null;
            var ys = new Dictionary<string, float>();
            foreach (JsonElement p in props.EnumerateArray())
                ys[p.GetProperty("id").GetString() ?? ""] = p.TryGetProperty("y", out var y) ? y.GetSingle() : 0f;
            return ys.Count == props.GetArrayLength() ? ys : null;
        }

        private static void Freeze(Node node)
        {
            node.SetProcess(false);
            node.SetPhysicsProcess(false);
            node.SetProcessInput(false);
            node.SetProcessUnhandledInput(false);
            if (node is Camera3D cam) cam.Current = false;
            foreach (Node child in node.GetChildren()) Freeze(child);
        }

        private void HideNonWorld()
        {
            var sandbox = _sandbox!;
            // The avatar is the 1.40 m scale reference (#326): hiding it masked oversized grass, jars and risers.
            if (sandbox.AvatarNode != null) sandbox.AvatarNode.Visible = true;
            foreach (Node n in Descendants(sandbox))
            {
                if (n is CanvasLayer cl) cl.Visible = false;
                else if (n is Control c) c.Visible = false;
                else if (n is Node3D n3 && n.Name == "TargetRing") n3.Visible = false;
            }
        }

        private void CheckAssets(UnifiedMapDocument doc)
        {
            var keys = doc.Props.Select(p => p.AssetPath).Where(k => k.StartsWith("env:maro-", StringComparison.Ordinal)).Distinct().OrderBy(k => k).ToList();
            if (AssetRegistry.Instance == null)
            {
                _reasons.Add("asset_registry_missing");
                return;
            }
            var misses = new List<string>();
            int bespoke = 0, seed = 0;
            foreach (string key in keys)
            {
                AssetRegistry.Instance.Resolve(key, out ResolveTier tier);
                if (tier == ResolveTier.Capsule) misses.Add(key);
                else if (tier == ResolveTier.Bespoke) bespoke++;
                else seed++;
            }
            GD.Print($"{Tag} assets distinct_env_maro_keys={keys.Count} bespoke={bespoke} seed={seed} capsule_misses={misses.Count}{(misses.Count > 0 ? " missing=" + string.Join(",", misses) : "")}");
            if (keys.Count == 0) _reasons.Add("no_env_maro_keys");
            if (misses.Count > 0) _reasons.Add($"capsule_misses={misses.Count}");
        }

        private void CheckDebugClutter(PlaytestSandboxRoot sandbox)
        {
            int pads = ChildCountOf(sandbox, "SurfaceTestPads");
            int arena = ChildCountOf(sandbox, "Batch1MonsterArena");
            GD.Print($"{Tag} debug dummies={sandbox.Dummies.Count} surface_test_pads={pads} batch1_arena_children={arena}");
            if (sandbox.Dummies.Count != 0) _reasons.Add($"dummies={sandbox.Dummies.Count}");
            if (pads > 0) _reasons.Add($"surface_test_pads={pads}");
            if (arena > 0) _reasons.Add($"batch1_arena_children={arena}");
        }

        private static int ChildCountOf(Node root, string name) =>
            Descendants(root).Where(n => n.Name == name && !n.IsQueuedForDeletion()).Sum(n => n.GetChildCount());

        private void CheckRenderer()
        {
            string method = RenderingServer.GetCurrentRenderingMethod();
            string display = DisplayServer.GetName();
            GD.Print($"{Tag} renderer method={method} driver={RenderingServer.GetCurrentRenderingDriverName()} display={display} adapter={RenderingServer.GetVideoAdapterName()}");
            if (method != "forward_plus") _reasons.Add($"not_forward_plus method={method}");
            if (display == "headless") _reasons.Add("headless_display");
        }

        private void BeginShot(int index)
        {
            _shot = index;
            _phaseFrames = 0;
            Shot s = Shots[index];
            UnifiedMapDocument doc = _sandbox!.MapDocument!;
            _sandbox.ChunkStreamer!.UpdateStreaming(new Vector3(s.Focus.X, 0f, s.Focus.Y), forceReload: true);
            Vector3 eye = s.Eye, target = s.Target;
            if (s.EyeIsGroundRelative)
            {
                eye.Y += TerrainElevation.SampleHeight(eye.X, eye.Z, doc);
                target.Y += TerrainElevation.SampleHeight(target.X, target.Z, doc);
            }
            _cam!.Fov = s.Fov;
            _cam.GlobalPosition = eye;
            _cam.LookAt(target, Vector3.Up);
            _cam.MakeCurrent();
            _label!.Text = $"{s.Label} | {MapId} | Godot {Engine.GetVersionInfo()["string"]} Forward+";
        }

        private void CaptureShot()
        {
            HideNonWorld();
            MeasureGround();
            if (FindWaterSurface(out bool isV3Water))
            {
                _waterRendered = true;
                if (isV3Water) _waterShaderV3 = true;
            }
            long drawCalls = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalDrawCallsInFrame);
            if (drawCalls > _maxDrawCalls) _maxDrawCalls = drawCalls;

            Shot s = Shots[_shot];
            Image img = GetViewport().GetTexture().GetImage();
            if (img.GetWidth() != ShotW || img.GetHeight() != ShotH)
                img.Resize(ShotW, ShotH, Image.Interpolation.Lanczos);
            Directory.CreateDirectory(_shotDir);
            string path = Path.Combine(_shotDir, s.File);
            Error err = img.SavePng(path);
            double std = LumaStdDev(img);
            long bytes = File.Exists(path) ? new FileInfo(path).Length : 0;
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"{Tag} png {path} {img.GetWidth()}x{img.GetHeight()} bytes={bytes} luma_std={std:F3} cam={_cam!.GlobalPosition}"));
            if (err != Error.Ok || bytes == 0) _reasons.Add($"png_write_failed {s.File} {err}");
            if (std < MinLumaStdDev) _reasons.Add($"blank_png {s.File} luma_std={std:F3}");
            _pngs.Add(path);
        }

        private static double LumaStdDev(Image img)
        {
            double sum = 0, sumSq = 0;
            int n = 0;
            for (int y = 40; y < img.GetHeight(); y += 4)
            {
                for (int x = 0; x < img.GetWidth(); x += 4)
                {
                    Color c = img.GetPixel(x, y);
                    double l = 0.2126 * c.R + 0.7152 * c.G + 0.0722 * c.B;
                    sum += l;
                    sumSq += l * l;
                    n++;
                }
            }
            double mean = sum / n;
            return Math.Sqrt(Math.Max(0, sumSq / n - mean * mean));
        }

        private Node? MapChunksRoot() => _sandbox!.EnvironmentProps?.GetNodeOrNull("MapChunks");

        private void MeasureGround()
        {
            Node? chunks = MapChunksRoot();
            if (chunks == null) return;
            UnifiedMapDocument doc = _sandbox!.MapDocument!;
            var propsById = doc.Props.GroupBy(p => p.Id).ToDictionary(g => g.Key, g => g.First());
            foreach (Node chunk in chunks.GetChildren())
            {
                if (chunk.IsQueuedForDeletion()) continue;
                foreach (Node child in chunk.GetChildren())
                {
                    if (child is not Node3D n || child.IsQueuedForDeletion() || !propsById.ContainsKey(n.Name)) continue;
                    Vector3 p = n.GlobalPosition;
                    float d = p.Y - TerrainElevation.SampleHeight(p.X, p.Z, doc);
                    string id = n.Name;
                    // Content-authored Y is the map's intent (content lane), not a streamer grounding fault: report it apart.
                    if (Math.Abs(_fileYs![id]) > 0.001f)
                    {
                        if (Math.Abs(d) > MaxAuthoredYDelta) _authoredYDeltas[id] = d;
                        continue;
                    }
                    _groundDeltas[id] = _groundDeltas.TryGetValue(id, out var mm) ? (Math.Min(mm.Min, d), Math.Max(mm.Max, d)) : (d, d);
                }
            }
        }

        private bool FindWaterSurface(out bool isV3WaterShader)
        {
            isV3WaterShader = false;
            foreach (Node n in Descendants(_sandbox!))
            {
                if (n.Name != "Structure_l3_dew_basin_water" || n.IsQueuedForDeletion()) continue;
                if (n.FindChild("WaterSurface", true, false) is MeshInstance3D w && w.IsVisibleInTree())
                {
                    if (w.MaterialOverride is ShaderMaterial sm &&
                        sm.Shader?.ResourcePath?.EndsWith("maro_v3_river.gdshader", StringComparison.Ordinal) == true)
                    {
                        isV3WaterShader = true;
                    }
                    return true;
                }
            }
            return false;
        }

        private void CheckBasins()
        {
            UnifiedMapDocument doc = _sandbox!.MapDocument!;
            foreach (UnifiedMapStructureVolume s in doc.Structures.Where(x => x.Kind == "water_basin"))
            {
                float hx = s.Size.X * 0.5f, hz = s.Size.Z * 0.5f;
                int nx = Math.Max(2, (int)Math.Ceiling(s.Size.X / 0.25f) + 1), nz = Math.Max(2, (int)Math.Ceiling(s.Size.Z / 0.25f) + 1);
                var rot = new Basis(Vector3.Up, s.RotY); // inverse of the -RotY world->local used by MapChunkStreamer.IsInsideWaterBasin
                float min = float.MaxValue, max = float.MinValue;
                for (int iz = 0; iz < nz; iz++)
                {
                    for (int ix = 0; ix < nx; ix++)
                    {
                        Vector3 w = rot * new Vector3(Mathf.Lerp(-hx, hx, ix / (float)(nx - 1)), 0f, Mathf.Lerp(-hz, hz, iz / (float)(nz - 1)));
                        float h = TerrainElevation.SampleHeight(s.X + w.X, s.Z + w.Z, doc);
                        min = Math.Min(min, h);
                        max = Math.Max(max, h);
                    }
                }
                float delta = max - min;
                GD.Print(string.Create(CultureInfo.InvariantCulture, $"{Tag} basin_delta={delta:F3}m id={s.Id}"));
                if (!(delta <= 0.10f)) _reasons.Add($"basin_delta={delta:F3}m id={s.Id}");
            }
        }

        private void CheckLake()
        {
            Node? lake = _sandbox!.FindChild("CloverGreatLake", true, false);
            var meshes = lake == null ? new List<MeshInstance3D>() : Descendants(lake).OfType<MeshInstance3D>().ToList();
            if (lake == null || meshes.Count == 0)
            {
                GD.Print($"{Tag} lake_present=0");
                _reasons.Add("lake_missing");
                return;
            }
            Aabb box = meshes[0].GlobalTransform * meshes[0].GetAabb();
            foreach (MeshInstance3D m in meshes.Skip(1)) box = box.Merge(m.GlobalTransform * m.GetAabb());
            float maxX = box.End.X, maxZ = box.End.Z;
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"{Tag} lake_present=1 lake_aabb_max_x={maxX:F3} lake_aabb_max_z={maxZ:F3} lake_y={(lake is Node3D l3 ? l3.GlobalPosition.Y : box.Position.Y):F3}"));
            if (maxX > -47.9f || maxZ > -23.9f) _reasons.Add($"lake_out_of_bounds max_x={maxX:F2} max_z={maxZ:F2}");
            if (lake is not Node3D lakeNode || Math.Abs(lakeNode.GlobalPosition.Y + 0.35f) > 0.01f) _reasons.Add("lake_y_not_-0.35");
        }

        private void CheckSky()
        {
            Godot.Environment? env = Descendants(_sandbox!).OfType<WorldEnvironment>().FirstOrDefault()?.Environment;
            if (env == null)
            {
                GD.Print($"{Tag} fog_density=NA sky_shader=missing");
                _reasons.Add("world_environment_missing");
                return;
            }
            string skyTop = "NA";
            string skyShaderName = "none";
            if (env.Sky?.SkyMaterial is ShaderMaterial skySm && skySm.Shader != null)
            {
                string path = skySm.Shader.ResourcePath ?? "";
                skyShaderName = Path.GetFileNameWithoutExtension(path);
                Variant topVar = skySm.GetShaderParameter("sky_top_color");
                Color topCol = topVar.VariantType == Variant.Type.Color ? topVar.AsColor() : Colors.Black;
                float cloudCov = skySm.GetShaderParameter("cloud_coverage").AsSingle();
                skyTop = topCol.ToHtml(false);
                GD.Print(string.Create(CultureInfo.InvariantCulture,
                    $"{Tag} sky_shader={skyShaderName} sky_top={skyTop} cloud_coverage={cloudCov:F2} fog_density={env.FogDensity:F5} fog_aerial={env.FogAerialPerspective:F3}"));
                if (!path.EndsWith("maro_sky_clouds.gdshader", StringComparison.Ordinal))
                    _reasons.Add($"sky_shader={skyShaderName}!=maro_sky_clouds");
                if (topCol.B < 0.35f)
                    _reasons.Add($"sky_top_not_azure={skyTop}");
                if (cloudCov <= 0.05f)
                    _reasons.Add($"cloud_coverage={cloudCov:F2}<=0.05");
            }
            else if (env.Sky?.SkyMaterial is ProceduralSkyMaterial psm)
            {
                skyTop = psm.SkyTopColor.ToHtml(false);
                skyShaderName = "ProceduralSkyMaterial";
                GD.Print(string.Create(CultureInfo.InvariantCulture,
                    $"{Tag} sky_shader={skyShaderName} sky_top={skyTop} fog_density={env.FogDensity:F5} fog_aerial={env.FogAerialPerspective:F3}"));
                _reasons.Add("sky_shader=ProceduralSkyMaterial!=maro_sky_clouds");
            }
            else
            {
                GD.Print($"{Tag} sky_shader=none fog_density={env.FogDensity:F5} fog_aerial={env.FogAerialPerspective:F3}");
                _reasons.Add("sky_shader=none");
            }
            string t = OS.GetEnvironment("ATLAS_TIME_OF_DAY");
            float hour = float.TryParse(t, NumberStyles.Float, CultureInfo.InvariantCulture, out float h) ? h : 11f;
            if (hour >= 8f && hour <= 16f && env.FogDensity > 0.0008f) _reasons.Add($"fog_density={env.FogDensity:F5}>0.0008");
            if (Math.Abs(env.FogAerialPerspective - 0.65f) > 0.001f) _reasons.Add($"fog_aerial={env.FogAerialPerspective:F3}!=0.65");
        }

        private void CheckV3LookdevStack()
        {
            var sandbox = _sandbox!;
            var floorMat = sandbox.FloorMesh?.GetSurfaceOverrideMaterial(0) as ShaderMaterial;
            bool floorV3 = floorMat?.Shader?.ResourcePath?.EndsWith("maro_v3_terrain_splat.gdshader", StringComparison.Ordinal) == true;

            Node? lake = sandbox.FindChild("CloverGreatLake", true, false);
            bool lakeWaterV3 = lake != null && Descendants(lake).OfType<MeshInstance3D>().Any(m =>
                m.MaterialOverride is ShaderMaterial sm &&
                sm.Shader?.ResourcePath?.EndsWith("maro_v3_river.gdshader", StringComparison.Ordinal) == true);

            bool foliageV3 = Descendants(sandbox).Any(node =>
            {
                if (node is MeshInstance3D m && m.Mesh != null)
                {
                    for (int s = 0; s < m.Mesh.GetSurfaceCount(); s++)
                    {
                        if (m.GetActiveMaterial(s) is ShaderMaterial sm &&
                            sm.Shader?.ResourcePath?.EndsWith("maro_v3_foliage_tree.gdshader", StringComparison.Ordinal) == true)
                            return true;
                    }
                }
                else if (node is MultiMeshInstance3D mmi && mmi.Multimesh?.Mesh is Mesh mm)
                {
                    for (int s = 0; s < mm.GetSurfaceCount(); s++)
                    {
                        if (mm.SurfaceGetMaterial(s) is ShaderMaterial sm &&
                            sm.Shader?.ResourcePath?.EndsWith("maro_v3_foliage_tree.gdshader", StringComparison.Ordinal) == true)
                            return true;
                    }
                }
                return false;
            });

            var handles = sandbox.CloverLookdevHandles;
            int grassInstances = handles?.TotalGrassInstances ?? 0;
            bool grassShaderV3 = handles?.GrassMaterial?.Shader?.ResourcePath?.EndsWith("maro_v3_genshin_grass.gdshader", StringComparison.Ordinal) == true;
            Vector3 actorPos = handles?.GrassMaterial != null
                ? handles.GrassMaterial.GetShaderParameter("actor_pos").AsVector3()
                : Vector3.Zero;
            bool actorParked = actorPos.DistanceTo(new Vector3(9999f, 0f, 9999f)) < 1.0f;

            bool skyV3 = sandbox.DayNightCycle.ActiveCloverSkyMaterial?.Shader?.ResourcePath?.EndsWith("maro_sky_clouds.gdshader", StringComparison.Ordinal) == true;
            bool waterV3 = _waterShaderV3 && lakeWaterV3;
            bool allV3 = floorV3 && skyV3 && waterV3 && grassShaderV3 && foliageV3;

            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"{Tag} v3_shaders_active={(allV3 ? "true" : "false")} floor_v3={floorV3} sky_v3={skyV3} water_shader={(waterV3 ? "maro_v3_river" : "legacy")} grass_v3={grassShaderV3} foliage_v3={foliageV3} grass_instances={grassInstances} actor_pos=({actorPos.X:F0},{actorPos.Y:F0},{actorPos.Z:F0}) max_draw_calls={_maxDrawCalls}"));

            if (!allV3) _reasons.Add($"v3_shaders_active=false(floor={floorV3},sky={skyV3},water={waterV3},grass={grassShaderV3},foliage={foliageV3})");
            if (grassInstances < 12000) _reasons.Add($"grass_instances={grassInstances}<12000");
            if (!waterV3) _reasons.Add("water_shader!=maro_v3_river");
            if (!actorParked) _reasons.Add($"actor_pos_not_parked={actorPos}");
            if (_maxDrawCalls > 350) _reasons.Add($"draw_calls={_maxDrawCalls}>350");
        }

        private static IEnumerable<Node> Descendants(Node root)
        {
            var stack = new Stack<Node>();
            stack.Push(root);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                yield return n;
                foreach (Node c in n.GetChildren()) stack.Push(c);
            }
        }

        private void Evaluate()
        {
            int spawned = _groundDeltas.Count + _authoredYDeltas.Count;
            float min = _groundDeltas.Count > 0 ? _groundDeltas.Values.Min(v => v.Min) : float.NaN;
            float max = _groundDeltas.Count > 0 ? _groundDeltas.Values.Max(v => v.Max) : float.NaN;
            var offenders = _groundDeltas.Where(kv => Math.Abs(kv.Value.Min) > MaxGroundDelta || Math.Abs(kv.Value.Max) > MaxGroundDelta)
                .Select(kv => kv.Key).OrderBy(k => k).ToList();
            GD.Print($"{Tag} props total={_sandbox!.MapDocument!.Props.Count} node_props_expected={_nodePropsExpected} node_props_spawned={spawned} gpu_instanced={_gpuPropsExpected}");
            GD.Print($"{Tag} water_basin rendered = {(_waterRendered ? "true" : "false")}");
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"{Tag} min/max ground delta = {min:F3} / {max:F3} m over {_groundDeltas.Count} ground-snapped props (limit {MaxGroundDelta}){(offenders.Count > 0 ? " offenders=" + string.Join(",", offenders.Take(12)) : "")}"));
            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"{Tag} authored_y_failures={_authoredYDeltas.Count}{string.Concat(_authoredYDeltas.OrderBy(kv => kv.Key).Select(kv => $" {kv.Key}:{kv.Value:F3}m"))}"));
            CheckBasins();
            CheckLake();
            CheckSky();
            CheckV3LookdevStack();
            GD.Print($"{Tag} pngs={_pngs.Count} {string.Join(" ", _pngs.Select(Path.GetFileName))}");

            if (spawned < _nodePropsExpected) _reasons.Add($"props_not_spawned={_nodePropsExpected - spawned}");
            if (!_waterRendered) _reasons.Add("water_basin_not_rendered");
            if (_authoredYDeltas.Count > 0) _reasons.Add($"authored_y_failures={_authoredYDeltas.Count}");
            if (offenders.Count > 0) _reasons.Add($"ground_delta_offenders={offenders.Count}");
            if (_pngs.Count != Shots.Length) _reasons.Add($"pngs={_pngs.Count}!={Shots.Length}");
            Finish(null);
        }

        private void Finish(string? reason)
        {
            if (_finished) return;
            _finished = true;
            if (reason != null) _reasons.Add(reason);
            bool pass = _reasons.Count == 0;
            GD.Print(pass ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL: {string.Join(", ", _reasons)}");
            int exitCode = pass ? 0 : 1;
            Console.Out.Flush();
            Console.Error.Flush();
            if (!OS.HasFeature("windows"))
            {
                try { PosixExit(exitCode); }
                catch (Exception ex) { GD.PrintErr($"{Tag} _exit unavailable ({ex.GetType().Name}), using Quit"); }
            }
            GetTree().Quit(exitCode);
        }
    }
}
