using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.Json;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// Scene-first zone capture on the real Forward+ GPU renderer: a Stage-2 top-down plan plus every
    /// <c>ShowcaseCameras/*</c> marker the zone scene authors (metadata <c>look_target</c>, <c>fov</c>). Writes the PNGs and
    /// <c>gpu_report.json</c> (draw calls, FPS, hydration, floating anchors, grounding skirts) and quits 0 on PASS.
    /// <c>--clay-greybox</c> renders the Stage-2 silhouette pass: matte clay terrain and massing, pale-blue water, no grass.
    /// </summary>
    public sealed partial class ZoneShowcaseCapture : Node
    {
        private const string Tag = "[ZoneShowcaseProbe]";
        private const int ShotW = 1920;
        private const int ShotH = 1080;
        private const int FirstShotFrames = 180;
        private const int ShotFrames = 90;
        private const long MaxDrawCalls = 350;
        private const float MaxFloatGap = 0.05f;
        private const float SkirtMargin = 3f;
        private const int MinSkirtsPerHero = 2;

        private sealed record Shot(string File, Vector3 Eye, Vector3 Target, float Fov, bool TopDown);

        private readonly PlaytestSandboxRoot _sandbox;
        private readonly string _outDir;
        private readonly List<Shot> _shots = new();
        private readonly List<Dictionary<string, object>> _shotStats = new();
        private readonly List<string> _reasons = new();
        private readonly bool _clay = OS.GetCmdlineArgs().Concat(OS.GetCmdlineUserArgs()).Contains("--clay-greybox");
        private readonly StandardMaterial3D _clayGround = ClayMaterial(new Color(0.60f, 0.58f, 0.55f));
        private readonly StandardMaterial3D _claySolid = ClayMaterial(new Color(0.84f, 0.82f, 0.78f));
        private readonly StandardMaterial3D _clayWater = ClayMaterial(new Color(0.62f, 0.78f, 0.92f));
        private Camera3D? _cam;
        private int _shot = -1;
        private int _frames;
        private double _frameSecondsSum;
        private int _fpsSamples;

        public ZoneShowcaseCapture(PlaytestSandboxRoot sandbox, string outDir)
        {
            _sandbox = sandbox;
            _outDir = outDir;
        }

        public override void _Ready()
        {
            ProcessMode = ProcessModeEnum.Always;
            DisplayServer.WindowSetSize(new Vector2I(ShotW, ShotH));
            Directory.CreateDirectory(_outDir);
            if (DisplayServer.GetName() == "headless")
            {
                // A headless viewport has no texture to read back; Stage-3 shots need the real GPU window (godot-bg).
                _reasons.Add("headless_display");
                Finish();
                return;
            }
            Node3D zone = _sandbox.ZoneScene?.Root ?? throw new InvalidOperationException("scene-first map has no loaded zone scene");

            _shots.Add(new Shot(_clay ? "S2_topdown_clay_plan.png" : "S2_topdown_plan.png", new Vector3(0f, 160f, 0.01f), Vector3.Zero, 0f, true));
            if (zone.GetNodeOrNull<Node>("ShowcaseCameras") is { } cams)
            {
                foreach (Marker3D m in cams.GetChildren().OfType<Marker3D>().OrderBy(m => m.Name.ToString(), StringComparer.Ordinal))
                    _shots.Add(new Shot($"{m.Name}.png", m.GlobalPosition, m.GetMeta("look_target").AsVector3(), (float)m.GetMeta("fov").AsDouble(), false));
            }
            if (_shots.Count < 2)
                _reasons.Add("no_showcase_cameras");

            _cam = new Camera3D { Name = "ZoneShowcaseCamera", Near = 0.1f, Far = 4000f };
            AddChild(_cam);
            HideNonWorld();
            GD.Print($"{Tag} BEGIN map={_sandbox.ActiveMapId} shots={_shots.Count} clay={_clay} out={_outDir}");
            Begin(0);
        }

        public override void _Process(double delta)
        {
            if (_shot < 0)
                return;
            _frames++;
            if (_clay && _frames is 1 or 30)
                ApplyClay();
            int needed = _shot == 0 ? FirstShotFrames : ShotFrames;
            if (_frames > needed - 30)
            {
                // Frame time of the sampled frames themselves: Engine.GetFramesPerSecond() trails by a second and
                // still counts the forced chunk reload at the start of the shot.
                _frameSecondsSum += delta;
                _fpsSamples++;
            }
            if (_frames < needed)
                return;
            try
            {
                Capture();
            }
            catch (Exception ex)
            {
                _reasons.Add($"capture_exception {ex.GetType().Name}: {ex.Message}");
                Finish();
                return;
            }
            if (_shot + 1 < _shots.Count)
                Begin(_shot + 1);
            else
                Finish();
        }

        private void Begin(int index)
        {
            _shot = index;
            _frames = 0;
            _frameSecondsSum = 0;
            _fpsSamples = 0;
            Shot s = _shots[index];
            var cam = _cam!;
            if (s.TopDown)
            {
                cam.Projection = Camera3D.ProjectionType.Orthogonal;
                cam.Size = 130f;
                cam.GlobalPosition = s.Eye;
                cam.LookAt(Vector3.Zero, Vector3.Forward);
            }
            else
            {
                cam.Projection = Camera3D.ProjectionType.Perspective;
                cam.Fov = s.Fov;
                cam.GlobalPosition = s.Eye;
                cam.LookAt(s.Target, Vector3.Up);
            }
            cam.MakeCurrent();
            _sandbox.ChunkStreamer?.UpdateStreaming(new Vector3(s.Eye.X, 0f, s.Eye.Z), forceReload: true);
        }

        private void Capture()
        {
            HideNonWorld();
            Shot s = _shots[_shot];
            long drawCalls = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalDrawCallsInFrame);
            long primitives = (long)RenderingServer.GetRenderingInfo(RenderingServer.RenderingInfo.TotalPrimitivesInFrame);
            double fps = _frameSecondsSum > 0 ? _fpsSamples / _frameSecondsSum : 0;
            Image img = GetViewport().GetTexture().GetImage();
            if (img.GetWidth() != ShotW || img.GetHeight() != ShotH)
                img.Resize(ShotW, ShotH, Image.Interpolation.Lanczos);
            string path = Path.Combine(_outDir, s.File);
            Error err = img.SavePng(path);
            if (err != Error.Ok)
                _reasons.Add($"png_write_failed {s.File} {err}");
            if (!s.TopDown && (drawCalls <= 0 || drawCalls > MaxDrawCalls))
                _reasons.Add($"draw_calls={drawCalls} {s.File}");
            _shotStats.Add(new Dictionary<string, object>
            {
                ["file"] = path, ["draw_calls"] = drawCalls, ["primitives"] = primitives, ["fps"] = Math.Round(fps, 1),
                ["eye"] = new[] { s.Eye.X, s.Eye.Y, s.Eye.Z }, ["fov"] = s.Fov, ["top_down"] = s.TopDown,
            });
            GD.Print(string.Create(CultureInfo.InvariantCulture, $"{Tag} png {path} draw_calls={drawCalls} primitives={primitives} fps={fps:F1}"));
        }

        private void Finish()
        {
            _shot = -1;
            UnifiedMapDocument doc = _sandbox.MapDocument!;
            HuntingZoneSceneLoader.Handle? zone = _sandbox.ZoneScene;
            if (zone == null)
            {
                _reasons.Add("zone_scene_missing");
                WriteReport(doc, new Dictionary<string, object>());
                return;
            }
            var anchors = new List<ZoneAssetAnchor>();
            Collect(zone.Root, anchors);
            var floating = anchors.Where(a => FloatGap(a, doc) > MaxFloatGap)
                .Select(a => $"{a.GetPath()} gap={FloatGap(a, doc):F2}").ToList();
            var skirtRoots = zone.Root.GetNodeOrNull<Node>("Kit")?.GetChildren().OfType<Node3D>()
                .Where(n => n.Name.ToString().StartsWith("skirt_", StringComparison.Ordinal)).ToList() ?? new List<Node3D>();
            var skirts = new Dictionary<string, int>();
            if (zone.Root.GetNodeOrNull<Node>("Landmarks") is { } landmarks)
            {
                foreach (ZoneAssetAnchor hero in landmarks.GetChildren().OfType<ZoneAssetAnchor>().Where(h => h.SnapToTerrain))
                {
                    Vector3 p = hero.GlobalPosition;
                    Node3D? visual = hero.GetChildren().OfType<Node3D>().FirstOrDefault(c => c is not StaticBody3D);
                    Vector3 size = visual != null ? HuntingZoneSceneLoader.LocalVisualAabb(hero, visual).Size : Vector3.Zero;
                    float radius = SkirtMargin + 0.5f * new Vector2(size.X, size.Z).Length();
                    int n = skirtRoots.Count(s => new Vector2(s.GlobalPosition.X - p.X, s.GlobalPosition.Z - p.Z).Length() <= radius);
                    skirts[hero.Name] = n;
                    if (n < MinSkirtsPerHero)
                        _reasons.Add($"skirts<{MinSkirtsPerHero} {hero.Name}={n}");
                }
            }
            // Smoothed paint must keep every pinned route endpoint (gate, bridgehead, junction) on the road.
            foreach (var route in doc.Routes.Where(r => r.Points is { Count: >= 2 }))
                foreach (float[] end in new[] { route.Points[0], route.Points[^1] })
                    if (doc.SampleRouteEdgeDistance(end[0], end[1]) >= 0f)
                        _reasons.Add($"route_endpoint_off_road {route.Id} ({end[0]:F1},{end[1]:F1})");
            if (!string.IsNullOrEmpty(doc.BiomeId) && zone.Biome == null)
                _reasons.Add($"biome_kit_missing {doc.BiomeId}");
            if (zone.ProxyCount > 0)
                _reasons.Add($"proxies={zone.ProxyCount}");
            if (floating.Count > 0)
                _reasons.Add($"floating={floating.Count}");
            string method = RenderingServer.GetCurrentRenderingMethod();
            if (method != "forward_plus")
                _reasons.Add($"renderer={method}");
            if (DisplayServer.GetName() == "headless")
                _reasons.Add("headless_display");

            var eyeShots = _shotStats.Where(s => !(bool)s["top_down"]).ToList();
            WriteReport(doc, new Dictionary<string, object>
            { ["biome_id"] = doc.BiomeId ?? "", ["visual_scene"] = doc.VisualScene ?? "",
                ["renderer"] = method, ["driver"] = RenderingServer.GetCurrentRenderingDriverName(),
                ["adapter"] = RenderingServer.GetVideoAdapterName(), ["display"] = DisplayServer.GetName(),
                ["resolution"] = new[] { ShotW, ShotH },
                ["draw_calls"] = eyeShots.Count > 0 ? eyeShots.Max(s => (long)s["draw_calls"]) : 0,
                ["draw_calls_mean"] = eyeShots.Count > 0 ? Math.Round(eyeShots.Average(s => (long)s["draw_calls"]), 1) : 0,
                ["fps"] = eyeShots.Count > 0 ? eyeShots.Min(s => (double)s["fps"]) : 0,
                ["fps_mean"] = eyeShots.Count > 0 ? Math.Round(eyeShots.Average(s => (double)s["fps"]), 1) : 0,
                ["hydrated"] = zone.HydratedCount, ["proxies"] = zone.ProxyCount, ["batched_instances"] = zone.BatchedCount,
                ["multimesh_batches"] = zone.BatchCount, ["anchors"] = anchors.Count, ["floating"] = floating,
                ["skirts_per_hero"] = skirts,
            });
        }

        private void WriteReport(UnifiedMapDocument doc, Dictionary<string, object> report)
        {
            report["map"] = doc.MapId;
            report["shots"] = _shotStats;
            report["reasons"] = _reasons;
            report["verdict"] = _reasons.Count == 0 ? "PASS" : "FAIL";
            string reportPath = Path.Combine(_outDir, _clay ? "gpu_report_clay.json" : "gpu_report.json");
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
            GD.Print($"{Tag} report {reportPath}");
            GD.Print(_reasons.Count == 0 ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL {string.Join("; ", _reasons)}");
            GetTree().Quit(_reasons.Count == 0 ? 0 : 1);
        }

        /// <summary>
        /// Base height minus the highest ground under the footprint (hydrated AABB corners, else a 0.4 m ring):
        /// positive means no part of the base touches terrain. Anchors off the baked grid (horizon backdrops) are skipped.
        /// </summary>
        private static float FloatGap(ZoneAssetAnchor a, UnifiedMapDocument doc)
        {
            Vector3 p = a.GlobalPosition;
            if (doc.HeightGrid is { } g && (p.X < g.X0 || p.Z < g.Z0 || p.X > g.X0 + (g.Nx - 1) * g.Cell || p.Z > g.Z0 + (g.Nz - 1) * g.Cell))
                return float.NegativeInfinity;
            var feet = new List<Vector3> { p };
            Node3D? visual = a.GetChildren().OfType<Node3D>().FirstOrDefault(c => c is not StaticBody3D);
            if (visual != null)
            {
                Aabb box = HuntingZoneSceneLoader.LocalVisualAabb(a, visual);
                foreach (float x in new[] { box.Position.X, box.End.X })
                    foreach (float z in new[] { box.Position.Z, box.End.Z })
                        feet.Add(a.GlobalTransform * new Vector3(x * 0.8f, 0f, z * 0.8f));
            }
            else
            {
                foreach (var (x, z) in new[] { (0.4f, 0f), (-0.4f, 0f), (0f, 0.4f), (0f, -0.4f) })
                    feet.Add(p + new Vector3(x, 0f, z));
            }
            return p.Y - feet.Max(f => TerrainElevation.SampleBaseTerrainHeight(f.X, f.Z, doc));
        }

        private static void Collect(Node node, List<ZoneAssetAnchor> into)
        {
            foreach (Node child in node.GetChildren())
            {
                if (child is ZoneAssetAnchor a)
                    into.Add(a);
                Collect(child, into);
            }
        }

        private static StandardMaterial3D ClayMaterial(Color albedo) =>
            new() { AlbedoColor = albedo, Roughness = 1f, MetallicSpecular = 0.2f };

        /// <summary>Streamed chunks rebuild per shot, so this re-runs each shot; authored clay_* massing keeps its own tone.</summary>
        private void ApplyClay()
        {
            Node3D? zone = _sandbox.ZoneScene?.Root;
            Node? water = zone?.GetNodeOrNull("Water");
            var stack = new Stack<Node>();
            stack.Push(_sandbox);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                foreach (Node child in n.GetChildren())
                    stack.Push(child);
                if (n is not (MeshInstance3D or MultiMeshInstance3D) || n is not GeometryInstance3D g)
                    continue;
                string name = n.Name;
                bool inZone = zone != null && zone.IsAncestorOf(n);
                if (name == "BiomeGrassCarpet" || name.StartsWith("GPUInstanced_", StringComparison.Ordinal) || (inZone && IsClutter(g)))
                    g.Visible = false;
                else if (g.MaterialOverride?.ResourceName.StartsWith("clay", StringComparison.Ordinal) == true)
                    continue;
                else if (water != null && water.IsAncestorOf(n))
                    g.MaterialOverride = _clayWater;
                else
                    g.MaterialOverride = inZone ? _claySolid : _clayGround;
            }
        }

        /// <summary>Sub-0.9 m props (flower cards, pebbles, tufts) are Stage-3 dressing, not Stage-2 massing.</summary>
        private static bool IsClutter(GeometryInstance3D g)
        {
            Mesh? mesh = g switch { MeshInstance3D mi => mi.Mesh, MultiMeshInstance3D mm => mm.Multimesh?.Mesh, _ => null };
            if (mesh == null)
                return false;
            // Batched anchors bake UniformScale into each instance, so take the first instance's scale too.
            Vector3 scale = g.GlobalBasis.Scale.Abs();
            if (g is MultiMeshInstance3D { Multimesh.InstanceCount: > 0 } mmi)
                scale *= mmi.Multimesh.GetInstanceTransform(0).Basis.Scale.Abs();
            Vector3 size = mesh.GetAabb().Size * scale;
            return Mathf.Max(size.X, Mathf.Max(size.Y, size.Z)) < 0.9f;
        }

        private void HideNonWorld()
        {
            if (_sandbox.AvatarNode != null)
                _sandbox.AvatarNode.Visible = false;
            var stack = new Stack<Node>();
            stack.Push(_sandbox);
            while (stack.Count > 0)
            {
                Node n = stack.Pop();
                if (n is CanvasLayer cl) cl.Visible = false;
                else if (n is Control c) c.Visible = false;
                else if (n is Node3D n3 && n.Name == "TargetRing") n3.Visible = false;
                foreach (Node child in n.GetChildren())
                    stack.Push(child);
            }
        }
    }
}
