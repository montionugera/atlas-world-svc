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

        private const float MaxAvatarHeightError = 0.03f;
        private const float MinJarHeight = 0.45f;
        private const float MaxJarHeight = 0.85f;
        private const float MinRiser = 0.18f;
        private const float MaxRiser = 0.22f;
        private const float MaxFootToSurface = 0.05f;
        private const float MaxAbutmentStep = 0.12f;
        private const float TreadPokeTolerance = 0.01f;
        private static readonly float[] SightlineOffsets = { 0.8f, -0.8f, 1.8f, -1.8f };
        private const float WalkSampleM = 0.05f;
        private const int SheetTileW = 640;
        private const int SheetTileH = 360;
        private const int SheetCols = 3;

        /// <summary>A shot; <paramref name="Setup"/> places the avatar and returns the camera, null keeps the authored eye.</summary>
        private sealed record Shot(string File, Vector3 Eye, Vector3 Target, float Fov, bool TopDown, Func<(Vector3 Eye, Vector3 Target)>? Setup = null);

        private readonly PlaytestSandboxRoot _sandbox;
        private readonly string _outDir;
        private readonly List<Shot> _shots = new();
        private readonly List<Dictionary<string, object>> _shotStats = new();
        private readonly List<string> _reasons = new();
        private readonly Dictionary<string, object> _walkable = new();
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
            // Grass positions are zone-root space while exclusions/footprints are world space.
            if (!zone.GlobalTransform.IsEqualApprox(Transform3D.Identity))
                _reasons.Add("zone_root_not_at_origin");

            _shots.Add(new Shot(_clay ? "S2_topdown_clay_plan.png" : "S2_topdown_plan.png", new Vector3(0f, 160f, 0.01f), Vector3.Zero, 0f, true));
            if (zone.GetNodeOrNull<Node>("ShowcaseCameras") is { } cams)
            {
                foreach (Marker3D m in cams.GetChildren().OfType<Marker3D>().OrderBy(m => m.Name.ToString(), StringComparer.Ordinal))
                {
                    Vector3 eye = m.GlobalPosition, target = m.GetMeta("look_target").AsVector3();
                    _shots.Add(new Shot($"{m.Name}.png", eye, target, (float)m.GetMeta("fov").AsDouble(), false, () => PlaceNearLookTarget(m.Name, eye, target, (float)m.GetMeta("fov").AsDouble())));
                }
            }
            if (_shots.Count < 2)
                _reasons.Add("no_showcase_cameras");
            float nativeH = _sandbox.MeasureAvatarHeight();
            _walkable["avatar_native_height_m"] = Math.Round(nativeH, 3);
            if (nativeH <= 0.1f)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"avatar_native_height={nativeH:F3}"));
            float avatarH = _sandbox.ApplyScaleReferenceHeight(PlaytestSandboxRoot.ScaleReferenceHeightM);
            _walkable["avatar_height_m"] = Math.Round(avatarH, 3);
            if (Math.Abs(avatarH - PlaytestSandboxRoot.ScaleReferenceHeightM) > MaxAvatarHeightError)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"avatar_height={avatarH:F3}!={PlaytestSandboxRoot.ScaleReferenceHeightM:F2}"));
            AddScaleShots(zone);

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
            if (s.Setup != null)
            {
                try
                {
                    var (eye, target) = s.Setup();
                    s = s with { Eye = eye, Target = target };
                    _shots[index] = s;
                }
                catch (Exception ex)
                {
                    _reasons.Add($"setup_exception {s.File}: {ex.Message}");
                }
            }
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
                ["avatar"] = s.Setup != null && _sandbox.AvatarNode is { Visible: true },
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

            if (!_clay)
            {
                CheckWalkableContract(doc, zone);
                WriteContactSheet();
            }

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
                ["skirts_per_hero"] = skirts, ["walkable_contract"] = _walkable,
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

        private Vector3 PlaceAvatar(float x, float z, float yaw)
        {
            Vector3 foot = _sandbox.PlaceAvatarForVerify(x, z, yaw);
            PoseIdle();
            return foot;
        }

        /// <summary>The frozen sandbox never ticks the controller, so seek the idle clip by hand to avoid a bind (T) pose.</summary>
        private void PoseIdle()
        {
            if (_sandbox.AvatarModelNode is not { } model)
                return;
            AnimationPlayer? player = model.FindChildren("*", nameof(AnimationPlayer), true, false).OfType<AnimationPlayer>().FirstOrDefault();
            string clip = _sandbox.AvatarAnimation?.GetMappedClip(AnimationController.StateIdle) ?? "";
            if (player != null && !player.HasAnimation(clip))
                clip = player.GetAnimationList().FirstOrDefault(n => n.Contains("idle", StringComparison.OrdinalIgnoreCase)) ?? "";
            if (player == null || clip == "")
            {
                if (!_reasons.Contains("avatar_idle_clip_missing"))
                    _reasons.Add("avatar_idle_clip_missing");
                return;
            }
            player.Play(clip);
            player.Seek(0.5, true);
        }

        private static float YawFacing(Vector3 from, Vector3 to) => Mathf.Atan2(from.X - to.X, from.Z - to.Z);

        private float WalkableY(float x, float z) =>
            TerrainElevation.SampleWalkableHeight(x, z, _sandbox.MapDocument, _sandbox.GetWorld3D(), float.NaN);

        /// <summary>
        /// Avatar on dry walkable ground on the eye->target ray, at most 12 m out so the 1.40 m reference reads.
        /// A spot counts only if the avatar is in frame head to boots and its chest is seen past colliders
        /// (shrine lantern posts) and terrain (overlook lips); otherwise it steps sideways and closer.
        /// </summary>
        private (Vector3, Vector3) PlaceNearLookTarget(string shot, Vector3 eye, Vector3 target, float fov)
        {
            UnifiedMapDocument doc = _sandbox.MapDocument!;
            var flat = new Vector3(target.X - eye.X, 0f, target.Z - eye.Z);
            Vector3 dir = flat.Normalized();
            Vector3 right = dir.Cross(Vector3.Up);
            float dist = Mathf.Min(flat.Length(), 12f);
            Vector3 fwd = (target - eye).Normalized();
            Vector3 camRight = fwd.Cross(Vector3.Up).Normalized();
            Vector3 camUp = camRight.Cross(fwd);
            float tanV = Mathf.Tan(Mathf.DegToRad(fov * 0.5f)) * 0.9f;
            float tanH = tanV * ShotW / ShotH;
            var space = _sandbox.GetWorld3D().DirectSpaceState;
            // Lantern posts and shrine pillars carry no camera collider, so rendered mesh boxes occlude too.
            var solids = (_sandbox.ZoneScene is { } zs ? SolidFootprints(zs.Root, zs.Biome) : new List<Footprint>())
                .Where(f => !f.Local.HasPoint(f.Inverse * eye)).ToList();
            bool InFrame(Vector3 q)
            {
                Vector3 v = q - eye;
                float z = v.Dot(fwd);
                return z > 0.5f && Math.Abs(v.Dot(camUp)) < z * tanV && Math.Abs(v.Dot(camRight)) < z * tanH;
            }
            bool Visible(Vector3 foot)
            {
                Vector3 chest = foot + Vector3.Up * 0.9f;
                if (!InFrame(foot) || !InFrame(foot + Vector3.Up * PlaytestSandboxRoot.ScaleReferenceHeightM))
                    return false;
                for (int i = 1; i < 32; i++)
                {
                    Vector3 s = eye.Lerp(chest, i / 32f);
                    if (TerrainElevation.SampleBaseTerrainHeight(s.X, s.Z, doc) > s.Y)
                        return false;
                }
                if (solids.Any(f => f.Local.IntersectsSegment(f.Inverse * eye, f.Inverse * chest)))
                    return false;
                return space.IntersectRay(PhysicsRayQueryParameters3D.Create(eye, chest, HuntingZoneSceneLoader.CameraCollisionMask)).Count == 0;
            }
            Vector3? dry = null, seen = null;
            // Wide high cameras see nothing within 12 m, so a second pass reaches further out.
            foreach (float reach in new[] { dist, Mathf.Min(flat.Length(), 40f) })
            foreach (float side in SightlineOffsets)
            {
                if (seen != null)
                    break;
                for (float d = reach; d >= 3f && seen == null; d -= 1f)
                {
                    Vector3 q = eye + dir * d + right * side;
                    float y = WalkableY(q.X, q.Z);
                    if (!(y > doc.WaterLevel + 0.2f))
                        continue;
                    var foot = new Vector3(q.X, y, q.Z);
                    dry ??= foot;
                    if (Visible(foot))
                        seen = foot;
                }
            }
            if (seen == null)
                _reasons.Add($"avatar_sightline_blocked {shot}");
            Vector3 p = seen ?? dry ?? eye + dir * 3f + right * SightlineOffsets[0];
            Vector3 c = p + Vector3.Up * 0.9f - eye;
            float cz = Math.Max(c.Dot(fwd), 0.01f);
            _walkable[$"avatar_px {shot}"] = new[]
            {
                (int)(ShotW * 0.5f * (1f + c.Dot(camRight) / cz / (tanH / 0.9f))),
                (int)(ShotH * 0.5f * (1f - c.Dot(camUp) / cz / (tanV / 0.9f))),
            };
            float yaw = YawFacing(p, eye) + 0.5f;
            PlaceAvatar(p.X, p.Z, yaw);
            return (eye, target);
        }

        private List<Transform3D> StairSteps(Node3D zone)
        {
            if (zone.GetNodeOrNull<MultiMeshInstance3D>("Massing/L2_StoneStair") is not { Multimesh: { } mm } stair)
                return new List<Transform3D>();
            return Enumerable.Range(0, mm.InstanceCount).Select(i => stair.GlobalTransform * mm.GetInstanceTransform(i)).ToList();
        }

        private static float StepTop(Transform3D step) => (step * new Aabb(new Vector3(-0.5f, -0.5f, -0.5f), Vector3.One)).End.Y;

        private void AddScaleShots(Node3D zone)
        {
            UnifiedMapDocument doc = _sandbox.MapDocument!;
            var steps = StairSteps(zone);
            Vector3 up = Vector3.Up;
            _shots.Add(new Shot("10_scale_meadow_grass.png", default, default, 50f, false, () =>
            {
                Vector3 spot = FindMeadowSpot(doc);
                Vector3 camDir = new Vector3(0.9f, 0f, 0.44f).Normalized();
                Vector3 foot = PlaceAvatar(spot.X, spot.Z, YawFacing(spot, spot + camDir) + 0.4f);
                return (foot + camDir * 3.2f + up * 0.9f, foot + up * 0.55f);
            }));
            if (steps.Count >= 6)
            {
                Vector3 Center(int k) => new(steps[k].Origin.X, 0f, steps[k].Origin.Z);
                Vector3 dir = (Center(4) - Center(1)).Normalized();
                Vector3 side = dir.Cross(up).Normalized();
                float halfW = steps[2].Basis.X.Length() * 0.5f;
                _shots.Add(new Shot("11_scale_stair_side.png", default, default, 55f, false, () =>
                {
                    Vector3 p = Center(2) + side * (halfW + 0.6f);
                    Vector3 eye = p + side * 4.2f - dir * 2.6f;
                    Vector3 foot = PlaceAvatar(p.X, p.Z, YawFacing(p, eye) + 0.3f);
                    return (new Vector3(eye.X, foot.Y + 1.4f, eye.Z), Center(4) + up * (foot.Y + 0.8f));
                }));
                int mid = steps.Count / 2;
                _shots.Add(new Shot("12_scale_on_stair.png", default, default, 55f, false, () =>
                {
                    Vector3 p = Center(mid);
                    Vector3 foot = PlaceAvatar(p.X, p.Z, Mathf.Atan2(-dir.X, -dir.Z));
                    Vector3 eye = p + side * 4.6f - dir * 1.6f;
                    return (new Vector3(eye.X, foot.Y + 1.5f, eye.Z), p + up * (foot.Y + 0.7f));
                }));
            }
            if (zone.GetNodeOrNull<Node3D>("Kit/kiln_courtyard_oil_jar_01") is { } jar)
            {
                _shots.Add(new Shot("13_scale_jars.png", default, default, 55f, false, () =>
                {
                    Vector3 j = jar.GlobalPosition;
                    Vector3 p = j + new Vector3(0.85f, 0f, -0.35f);
                    Vector3 eye = j + new Vector3(1.4f, 0f, -3.8f);
                    Vector3 foot = PlaceAvatar(p.X, p.Z, YawFacing(p, eye) + 0.4f);
                    return (new Vector3(eye.X, foot.Y + 1.25f, eye.Z), new Vector3(j.X + 0.4f, foot.Y + 0.6f, j.Z));
                }));
            }
            if (zone.GetNodeOrNull<Node3D>("Landmarks/L3_StoneBridge") is { } bridge)
            {
                _shots.Add(new Shot("14_scale_bridge_abutment.png", default, default, 55f, false, () =>
                {
                    var (o, axis, side, scale) = BridgeFrame(bridge);
                    Vector3 p = o + axis * (-2.0f * scale);
                    Vector3 eye = o + axis * (-6.8f * scale) + side * 1.2f;
                    Vector3 foot = PlaceAvatar(p.X, p.Z, YawFacing(p, eye) + 0.3f);
                    return (new Vector3(eye.X, WalkableY(eye.X, eye.Z) + 1.5f, eye.Z), new Vector3(o.X, foot.Y + 0.7f, o.Z));
                }));
            }
            var tree = zone.GetNodeOrNull<Node3D>("Kit")?.GetChildren().OfType<Node3D>()
                .FirstOrDefault(n => n.Name.ToString().StartsWith("tree_emerald_broadleaf", StringComparison.Ordinal));
            if (tree == null)
                _reasons.Add("live_camera_shot_missing");
            else
            {
                _shots.Add(new Shot("15_live_third_person_foliage.png", default, default, _sandbox.MainCamera?.Fov ?? 70f, false, () =>
                {
                    Vector3 t = tree.GlobalPosition;
                    Vector3 u = new Vector3(-t.X, 0f, -t.Z).Normalized();
                    Vector3 p = t + u * 2.6f;
                    // Camera offset is (sin yaw, cos yaw): aim it back into the canopy so the live pullback has to work.
                    float yaw = Mathf.Atan2(-u.X, -u.Z);
                    Vector3 foot = PlaceAvatar(p.X, p.Z, yaw);
                    Vector3 focus = foot + up * 0.80f;
                    Vector3 eye = _sandbox.SolveThirdPersonCamera(focus, yaw, 0.28f, 2.6f);
                    Vector3 look = foot + up * 0.7f;
                    float halfFov = Mathf.DegToRad((_sandbox.MainCamera?.Fov ?? 70f) * 0.5f) - 0.05f;
                    Vector3 fwd = (look - eye).Normalized();
                    bool framed = new[] { foot, foot + up * PlaytestSandboxRoot.ScaleReferenceHeightM }
                        .All(q => fwd.AngleTo(q - eye) < halfFov);
                    float pullback = 2.6f - eye.DistanceTo(focus);
                    _walkable["live_camera_avatar_framed"] = framed;
                    _walkable["live_camera_pullback_m"] = Math.Round(pullback, 2);
                    if (!framed)
                        _reasons.Add("live_camera_avatar_cropped");
                    if (pullback < 0.05f)
                        _reasons.Add("live_camera_pullback_not_exercised");
                    var sight = PhysicsRayQueryParameters3D.Create(eye, focus, HuntingZoneSceneLoader.CameraCollisionMask);
                    var blocker = _sandbox.GetWorld3D().DirectSpaceState.IntersectRay(sight);
                    _walkable["live_camera_line_of_sight"] = blocker.Count == 0;
                    _walkable["live_camera_eye_focus_m"] = Math.Round(eye.DistanceTo(focus), 2);
                    _walkable["camera_blocker_bodies"] = zone.FindChildren("CameraBlocker*", nameof(StaticBody3D), true, false).Count;
                    if (blocker.Count > 0)
                        _reasons.Add($"live_camera_avatar_occluded by {(blocker["collider"].AsGodotObject() as Node)?.GetParent()?.Name}");
                    return (eye, look);
                }));
            }
        }

        private static (Vector3 Origin, Vector3 Axis, Vector3 Side, float Scale) BridgeFrame(Node3D bridge)
        {
            float scale = bridge is ZoneAssetAnchor a ? a.UniformScale : 1f;
            Basis b = bridge.GlobalBasis;
            return (bridge.GlobalPosition, b.Z.Normalized(), b.X.Normalized(), scale * b.Z.Length());
        }

        /// <summary>Nearest dry, flat, off-road spot to the arrival plaza, outside every scatter exclusion.</summary>
        private Vector3 FindMeadowSpot(UnifiedMapDocument doc)
        {
            var excl = _sandbox.ZoneScene?.ScatterExclusions ?? new List<Aabb>();
            var seed = new Vector3(0f, 0f, -30f);
            for (int r = 4; r <= 60; r += 2)
            {
                for (int i = 0; i < 24; i++)
                {
                    float a = i * Mathf.Tau / 24f;
                    Vector3 p = seed + new Vector3(Mathf.Cos(a) * r, 0f, Mathf.Sin(a) * r);
                    float h = TerrainElevation.SampleBaseTerrainHeight(p.X, p.Z, doc);
                    if (doc.SampleRouteEdgeDistance(p.X, p.Z) < 3.5f || h < doc.WaterLevel + 0.6f)
                        continue;
                    if (Math.Abs(TerrainElevation.SampleBaseTerrainHeight(p.X + 1f, p.Z, doc) - h) > 0.2f
                        || Math.Abs(TerrainElevation.SampleBaseTerrainHeight(p.X, p.Z + 1f, doc) - h) > 0.2f)
                        continue;
                    if (excl.Any(b => b.Grow(2f).HasPoint(new Vector3(p.X, b.GetCenter().Y, p.Z))))
                        continue;
                    return p;
                }
            }
            _reasons.Add("meadow_spot_not_found");
            return seed;
        }

        private static readonly string[] FoliageWords = { "grass", "bush", "tree", "ivy", "vine", "apricot", "shrub", "wheat", "crop" };

        private static bool IsFoliageId(string id, BiomeKit? biome) =>
            FoliageWords.Any(w => id.Contains(w, StringComparison.OrdinalIgnoreCase)) || biome?.FoliageMaterialFor(id) != null;

        /// <summary>Oriented XZ footprint: true when the point's local x/z lie inside the box, any height.</summary>
        private sealed record Footprint(string Name, Transform3D Inverse, Aabb Local, Aabb World)
        {
            public static Footprint Of(string name, Transform3D xf, Aabb local) => new(name, xf.AffineInverse(), local, xf * local);

            public bool Contains(Vector3 p)
            {
                if (p.X < World.Position.X || p.X > World.End.X || p.Z < World.Position.Z || p.Z > World.End.Z)
                    return false;
                Vector3 l = Inverse * p;
                return l.X >= Local.Position.X && l.X <= Local.End.X && l.Z >= Local.Position.Z && l.Z <= Local.End.Z;
            }
        }

        /// <summary>Footprints rebuilt from the rendered geometry, not from the loader's ScatterExclusions list.</summary>
        private List<Footprint> SolidFootprints(Node3D zone, BiomeKit? biome)
        {
            var feet = new List<Footprint>();
            var unit = new Aabb(new Vector3(-0.5f, -0.5f, -0.5f), Vector3.One);
            foreach (Transform3D step in StairSteps(zone))
                feet.Add(Footprint.Of("L2_StoneStair", step, unit));
            var anchors = new List<ZoneAssetAnchor>();
            Collect(zone, anchors);
            foreach (ZoneAssetAnchor a in anchors.Where(a => !a.Batch && !IsFoliageId(a.ManifestId, biome)))
                foreach (MeshInstance3D mi in a.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>())
                    if (mi.Mesh != null && !(mi.GetParent() is CollisionObject3D))
                        feet.Add(Footprint.Of(a.Name, mi.GlobalTransform, mi.GetAabb()));
            foreach (MultiMeshInstance3D b in zone.GetChildren().OfType<MultiMeshInstance3D>()
                         .Where(b => b.Name.ToString().StartsWith("Batch_", StringComparison.Ordinal) && !IsFoliageId(b.Name, biome)))
            {
                if (b.Multimesh?.Mesh is not { } mesh)
                    continue;
                for (int i = 0; i < b.Multimesh.InstanceCount; i++)
                    feet.Add(Footprint.Of(b.Name, b.GlobalTransform * b.Multimesh.GetInstanceTransform(i), mesh.GetAabb()));
            }
            foreach (MultiMeshInstance3D m in zone.FindChildren("*", nameof(MultiMeshInstance3D), true, false).OfType<MultiMeshInstance3D>()
                         .Where(m => m.HasMeta(HuntingZoneSceneLoader.WalkableSurfaceMetaKey) && m.GetMeta(HuntingZoneSceneLoader.WalkableSurfaceMetaKey).AsBool()))
                if (m.Multimesh?.Mesh is { } wm)
                    for (int i = 0; i < m.Multimesh.InstanceCount; i++)
                        feet.Add(Footprint.Of(m.Name, m.GlobalTransform * m.Multimesh.GetInstanceTransform(i), wm.GetAabb()));
            foreach (MeshInstance3D w in zone.FindChildren("*", nameof(MeshInstance3D), true, false).OfType<MeshInstance3D>()
                         .Where(m => m.HasMeta(HuntingZoneSceneLoader.WalkableSurfaceMetaKey) && m.Mesh != null))
                feet.Add(Footprint.Of(w.Name, w.GlobalTransform, w.Mesh.GetAabb()));
            return feet;
        }

        private void CheckWalkableContract(UnifiedMapDocument doc, HuntingZoneSceneLoader.Handle zone)
        {
            try
            {
                CheckGrass(zone);
                CheckMultiMeshWinding(zone.Root);
                CheckStair(doc, zone.Root);
                CheckBridge(doc, zone.Root);
                CheckObstacles(doc, zone.Root);
                CheckCameraClearance(doc, zone.Root);
                CheckJars(zone.Root);
            }
            catch (Exception ex)
            {
                _reasons.Add($"walkable_contract_exception {ex.GetType().Name}: {ex.Message}");
            }
        }

        private void CheckGrass(HuntingZoneSceneLoader.Handle zone)
        {
            if (zone.ScatterExclusions.Count == 0)
                _reasons.Add("scatter_exclusions_empty");
            var carpets = _sandbox.FindChildren("BiomeGrassCarpet*", nameof(MultiMeshInstance3D), true, false).OfType<MultiMeshInstance3D>().ToList();
            if (carpets.Count == 0)
            {
                _reasons.Add("grass_carpet_missing");
                return;
            }
            float maxH = 0f, maxW = 0f;
            foreach (var c in carpets)
            {
                var (h, w) = BiomeGrassCarpet.MeasureBlades(c);
                maxH = Math.Max(maxH, h);
                maxW = Math.Max(maxW, w);
            }
            var feet = SolidFootprints(zone.Root, zone.Biome);
            var inside = new Dictionary<string, int>();
            int total = 0;
            foreach (var c in carpets)
            {
                MultiMesh mm = c.Multimesh;
                total += mm.InstanceCount;
                for (int i = 0; i < mm.InstanceCount; i++)
                {
                    Vector3 o = c.GlobalTransform * mm.GetInstanceTransform(i).Origin;
                    if (feet.FirstOrDefault(f => f.Contains(o)) is { } hit)
                        inside[hit.Name] = inside.GetValueOrDefault(hit.Name) + 1;
                }
            }
            _walkable["grass_blade_max_h"] = Math.Round(maxH, 3);
            _walkable["grass_blade_max_w"] = Math.Round(maxW, 3);
            _walkable["grass_instances"] = total;
            _walkable["grass_footprints"] = feet.Count;
            _walkable["grass_inside_footprints"] = inside;
            _walkable["scatter_exclusions"] = zone.ScatterExclusions.Count;
            if (maxH > BiomeGrassCarpet.MaxBladeHeightM)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"grass_blade_h={maxH:F3}>{BiomeGrassCarpet.MaxBladeHeightM}"));
            if (maxW > BiomeGrassCarpet.MaxBladeWidthM)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"grass_blade_w={maxW:F3}>{BiomeGrassCarpet.MaxBladeWidthM}"));
            if (inside.Count > 0)
                _reasons.Add($"grass_in_footprints={inside.Values.Sum()} ({string.Join(",", inside.OrderByDescending(kv => kv.Value).Take(6).Select(kv => $"{kv.Key}:{kv.Value}"))})");
        }

        /// <summary>Walks the polyline with the live locomotion step; returns every (position, groundY) sample.</summary>
        private List<Vector3> Walk(UnifiedMapDocument doc, IReadOnlyList<Vector3> path, out bool reachedEnd)
        {
            World3D world = _sandbox.GetWorld3D();
            Vector3 cur = path[0];
            cur.Y = TerrainElevation.SampleWalkableHeight(cur.X, cur.Z, doc, world, float.NaN);
            var samples = new List<Vector3> { cur };
            for (int s = 1; s < path.Count; s++)
            {
                Vector3 a = path[s - 1], b = path[s];
                int n = Math.Max(1, (int)Mathf.Ceil(new Vector2(b.X - a.X, b.Z - a.Z).Length() / WalkSampleM));
                for (int i = 1; i <= n; i++)
                {
                    Vector3 t = a.Lerp(b, i / (float)n);
                    Vector2 r = TerrainElevation.ResolveWalkableMove(cur.X, cur.Z, t.X, t.Z, doc, world, cur.Y, out float g);
                    cur = new Vector3(r.X, g, r.Y);
                    samples.Add(cur);
                }
            }
            Vector3 end = path[^1];
            reachedEnd = new Vector2(cur.X - end.X, cur.Z - end.Z).Length() <= 0.3f;
            return samples;
        }

        private static float MaxJump(List<Vector3> samples) =>
            samples.Count < 2 ? 0f : Enumerable.Range(1, samples.Count - 1).Max(i => Math.Abs(samples[i].Y - samples[i - 1].Y));

        /// <summary>A negative instance determinant turns a MultiMesh box inside out (back-face culled, dark interior walls).</summary>
        private void CheckMultiMeshWinding(Node3D zone)
        {
            var bad = new List<string>();
            foreach (MultiMeshInstance3D m in zone.FindChildren("*", nameof(MultiMeshInstance3D), true, false).OfType<MultiMeshInstance3D>())
                if (m.Multimesh is { } mm)
                    for (int i = 0; i < mm.InstanceCount; i++)
                        if ((m.GlobalTransform * mm.GetInstanceTransform(i)).Basis.Determinant() <= 0f)
                            bad.Add($"{m.Name}[{i}]");
            _walkable["multimesh_negative_det_count"] = bad.Count;
            if (bad.Count > 0)
                _reasons.Add($"multimesh_negative_det_count={bad.Count} ({string.Join(",", bad.Take(6))})");
        }

        /// <summary>Terrain above an exposed tread pokes through it; samples under a higher step are buried and skipped.</summary>
        private void CheckStairTerrainPoke(UnifiedMapDocument doc, List<Transform3D> steps, List<float> tops)
        {
            int pokes = 0;
            float worst = float.NegativeInfinity;
            string worstAt = "";
            for (int k = 0; k < steps.Count; k++)
                for (float u = -0.44f; u <= 0.4401f; u += 0.11f)
                    for (float w = -0.44f; w <= 0.4401f; w += 0.11f)
                    {
                        Vector3 p = steps[k] * new Vector3(u, 0.5f, w);
                        float cover = tops[k];
                        for (int j = 0; j < steps.Count; j++)
                        {
                            Vector3 l = steps[j].AffineInverse() * p;
                            if (Math.Abs(l.X) <= 0.5f && Math.Abs(l.Z) <= 0.5f)
                                cover = Math.Max(cover, tops[j]);
                        }
                        if (cover > tops[k] + 1e-4f)
                            continue;
                        float poke = TerrainElevation.SampleBaseTerrainHeight(p.X, p.Z, doc) - tops[k];
                        if (poke > TreadPokeTolerance)
                            pokes++;
                        if (poke > worst)
                            (worst, worstAt) = (poke, $"step{k}");
                    }
            _walkable["stair_terrain_poke_count"] = pokes;
            _walkable["stair_terrain_poke_worst"] = string.Create(CultureInfo.InvariantCulture, $"{worstAt} {worst:+0.000;-0.000}");
            if (pokes > 0)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"stair_terrain_poke_count={pokes} worst {worstAt} {worst:+0.000}"));
        }

        private void CheckStair(UnifiedMapDocument doc, Node3D zone)
        {
            var steps = StairSteps(zone);
            if (steps.Count < 2)
            {
                _reasons.Add("stair_missing");
                return;
            }
            var tops = steps.Select(StepTop).ToList();
            var risers = Enumerable.Range(1, tops.Count - 1).Select(i => tops[i] - tops[i - 1]).ToList();
            _walkable["stair_steps"] = steps.Count;
            _walkable["stair_riser_min"] = Math.Round(risers.Min(), 3);
            _walkable["stair_riser_max"] = Math.Round(risers.Max(), 3);
            if (risers.Any(r => r < MinRiser || r > MaxRiser))
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"stair_risers {risers.Min():F3}..{risers.Max():F3} outside {MinRiser}..{MaxRiser}"));
            CheckStairTerrainPoke(doc, steps, tops);

            var centers = steps.Select(x => x.Origin).ToList();
            Vector3 d0 = (centers[1] - centers[0]) with { Y = 0f };
            Vector3 d1 = (centers[^1] - centers[^2]) with { Y = 0f };
            var path = new List<Vector3> { centers[0] - d0.Normalized() * 1.2f };
            path.AddRange(centers);
            path.Add(centers[^1] + d1.Normalized() * 1.2f);
            var samples = Walk(doc, path, out bool reached);
            // Treads overlap under the next step, so the surface under a foot is the highest step whose footprint holds it.
            float worst = 0f;
            int onStair = 0;
            foreach (Vector3 p in samples)
            {
                float top = float.NegativeInfinity;
                for (int k = 0; k < steps.Count; k++)
                {
                    Vector3 local = steps[k].AffineInverse() * p;
                    if (Math.Abs(local.X) <= 0.5f && Math.Abs(local.Z) <= 0.5f)
                        top = Math.Max(top, tops[k]);
                }
                if (float.IsNegativeInfinity(top))
                    continue;
                onStair++;
                float err = Math.Abs(p.Y - top);
                if (err > worst)
                    _walkable["stair_foot_worst"] = string.Create(CultureInfo.InvariantCulture,
                        $"x={p.X:F2} z={p.Z:F2} foot={p.Y:F3} tread={top:F3} terrain={TerrainElevation.SampleHeight(p.X, p.Z, doc, top):F3}");
                worst = Math.Max(worst, err);
            }
            _walkable["stair_samples_on_treads"] = onStair;
            if (onStair < steps.Count)
                _reasons.Add($"stair_samples_on_treads={onStair}<{steps.Count}");
            float jump = MaxJump(samples);
            _walkable["stair_foot_to_top_max"] = Math.Round(worst, 3);
            _walkable["stair_max_step"] = Math.Round(jump, 3);
            _walkable["stair_reached_top"] = reached;
            if (!reached)
                _reasons.Add("stair_traversal_blocked");
            if (worst > MaxFootToSurface)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"stair_foot_to_top={worst:F3}>{MaxFootToSurface}"));
            if (jump > MaxRiser + 0.02f)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"stair_step={jump:F3}>{MaxRiser + 0.02f:F2}"));
        }

        private void CheckBridge(UnifiedMapDocument doc, Node3D zone)
        {
            if (zone.GetNodeOrNull<Node3D>("Landmarks/L3_StoneBridge") is not { } bridge)
            {
                _reasons.Add("bridge_missing");
                return;
            }
            var (o, axis, _, scale) = BridgeFrame(bridge);
            // Bank to bank along the deck axis: 6.5 model units clears both abutment slabs (model z -5..-1.6, 1.6..5).
            var path = new List<Vector3> { o - axis * (6.5f * scale), o, o + axis * (6.5f * scale) };
            var samples = Walk(doc, path, out bool reached);
            PhysicsDirectSpaceState3D space = _sandbox.GetWorld3D().DirectSpaceState;
            float worst = 0f;
            int deckSamples = 0, deckHits = 0;
            foreach (Vector3 p in samples)
            {
                float terrain = TerrainElevation.SampleBaseTerrainHeight(p.X, p.Z, doc);
                var ray = PhysicsRayQueryParameters3D.Create(new Vector3(p.X, 60f, p.Z), new Vector3(p.X, -60f, p.Z), HuntingZoneSceneLoader.WalkableSurfaceLayer);
                var hit = space.IntersectRay(ray);
                float top = terrain;
                if (hit.Count > 0)
                    top = Math.Max(top, hit["position"].AsVector3().Y);
                bool onDeck = Math.Abs((p - o).Dot(axis)) <= 4.5f * scale;
                if (onDeck)
                {
                    deckSamples++;
                    if (hit.Count > 0)
                        deckHits++;
                }
                worst = Math.Max(worst, Math.Abs(p.Y - top));
            }
            float jump = MaxJump(samples);
            float bankY = Math.Min(samples[0].Y, samples[^1].Y);
            float lowest = samples.Min(p => p.Y);
            _walkable["bridge_foot_to_top_max"] = Math.Round(worst, 3);
            _walkable["bridge_max_step"] = Math.Round(jump, 3);
            _walkable["bridge_bank_y"] = Math.Round(bankY, 3);
            _walkable["bridge_lowest_y"] = Math.Round(lowest, 3);
            _walkable["bridge_deck_hit_ratio"] = deckSamples == 0 ? 0 : Math.Round(deckHits / (double)deckSamples, 3);
            _walkable["bridge_reached_far_bank"] = reached;
            if (!reached)
                _reasons.Add("bridge_traversal_blocked");
            if (deckSamples == 0 || deckHits < deckSamples * 0.8)
                _reasons.Add($"bridge_walkable_collider_missing hits={deckHits}/{deckSamples}");
            if (worst > MaxFootToSurface)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"bridge_foot_to_top={worst:F3}>{MaxFootToSurface}"));
            if (jump > MaxAbutmentStep)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"bridge_step={jump:F3}>{MaxAbutmentStep}"));
            if (lowest < bankY - MaxAbutmentStep)
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"bridge_water_drop lowest={lowest:F2} bank={bankY:F2}"));
        }

        private void CheckObstacles(UnifiedMapDocument doc, Node3D zone)
        {
            _walkable["obstacle_cells"] = doc.SpatialObstacleCellCount;
            if (doc.SpatialObstacleCellCount <= 0)
                _reasons.Add("obstacle_grid_empty");
            bool Blocks(Vector3 c)
            {
                float y = TerrainElevation.SampleBaseTerrainHeight(c.X, c.Z, doc);
                Vector2 r = doc.ResolveObstacleCollision(c.X + 3f, c.Z, c.X, c.Z, 0.42f, y);
                return new Vector2(r.X - c.X, r.Y - c.Z).Length() > 0.3f;
            }
            var clusters = zone.GetNodeOrNull<Node>("Kit")?.GetChildren().OfType<Node3D>()
                .Where(n => n.Name.ToString().StartsWith("kit_shoreline_boulder_arc_", StringComparison.Ordinal)).ToList() ?? new List<Node3D>();
            int blocked = 0;
            foreach (Node3D c in clusters)
            {
                var ob = doc.StaticObstacles.FirstOrDefault(o => o.Id == c.Name.ToString());
                if (ob == null)
                {
                    _reasons.Add($"boulder_obstacle_missing {c.Name}");
                    continue;
                }
                Vector2 mid = new((ob.MinX + ob.MaxX) * 0.5f, (ob.MinY + ob.MaxY) * 0.5f);
                if (Blocks(new Vector3(mid.X - doc.ServerCenter.X, 0f, mid.Y - doc.ServerCenter.Y)))
                    blocked++;
            }
            bool shrine = zone.GetNodeOrNull<Node3D>("Landmarks/L4_TovinShrine") is { } s && Blocks(s.GlobalPosition);
            _walkable["boulder_clusters_blocking"] = $"{blocked}/{clusters.Count}";
            _walkable["shrine_blocks"] = shrine;
            if (blocked != clusters.Count || clusters.Count == 0)
                _reasons.Add($"boulder_clusters_blocking={blocked}/{clusters.Count}");
            if (!shrine)
                _reasons.Add("shrine_not_blocking");
        }

        private void CheckCameraClearance(UnifiedMapDocument doc, Node3D zone)
        {
            var spots = zone.GetNodeOrNull<Node>("Kit")?.GetChildren().OfType<Node3D>()
                .Where(n => n.Name.ToString().StartsWith("tree_", StringComparison.Ordinal) || n.Name.ToString().StartsWith("shrub_", StringComparison.Ordinal))
                .Take(6).ToList() ?? new List<Node3D>();
            PhysicsDirectSpaceState3D space = _sandbox.GetWorld3D().DirectSpaceState;
            // Slightly under the probe radius: a pullback that stops exactly at the contact distance must not count as a hit.
            var query = new PhysicsShapeQueryParameters3D
            {
                Shape = new SphereShape3D { Radius = SmartCameraOccluder.CameraProbeRadius * 0.95f },
                CollisionMask = HuntingZoneSceneLoader.CameraCollisionMask,
            };
            int checks = 0;
            var clipped = new List<string>();
            var occluded = new List<string>();
            var skipped = new List<string>();
            foreach (Node3D spot in spots)
            {
                // The avatar stands beside the foliage, not inside a walk-through bush: step out until the focus is clear.
                Vector3 focus = Vector3.Inf;
                for (float d = 1.7f; d <= 6f; d += 0.5f)
                {
                    Vector3 p = spot.GlobalPosition + new Vector3(d, 0f, 0f);
                    float y = WalkableY(p.X, p.Z);
                    if (y < doc.WaterLevel + 0.2f)
                        break;
                    query.Transform = new Transform3D(Basis.Identity, new Vector3(p.X, y + 0.45f, p.Z));
                    if (space.IntersectShape(query, 1).Count == 0)
                    {
                        focus = query.Transform.Origin;
                        break;
                    }
                }
                if (!float.IsFinite(focus.X))
                {
                    skipped.Add(spot.Name.ToString());
                    continue;
                }
                for (int i = 0; i < 8; i++)
                {
                    float yaw = i * Mathf.Tau / 8f;
                    Vector3 eye = _sandbox.SolveThirdPersonCamera(focus, yaw, 0.28f, 2.6f);
                    query.Transform = new Transform3D(Basis.Identity, eye);
                    checks++;
                    var sight = PhysicsRayQueryParameters3D.Create(eye, focus, HuntingZoneSceneLoader.CameraCollisionMask);
                    if (space.IntersectRay(sight).Count > 0)
                        occluded.Add($"{spot.Name}@{i * 45}");
                    if (space.IntersectShape(query, 4).Count > 0)
                        {
                        Node? hn = space.IntersectShape(query, 1)[0]["collider"].AsGodotObject() as Node;
                        string hitName = hn == null ? "?" : $"{hn.GetParent()?.Name}/{hn.Name}";
                        clipped.Add(string.Create(CultureInfo.InvariantCulture, $"{spot.Name}@{i * 45} d={eye.DistanceTo(focus):F2} hit={hitName}"));
                    }
                }
            }
            _walkable["camera_checks"] = checks;
            _walkable["camera_clipped"] = clipped;
            _walkable["camera_skipped"] = skipped;
            _walkable["camera_occluded"] = occluded;
            if (skipped.Count * 2 > spots.Count)
                _reasons.Add($"camera_spots_skipped={skipped.Count}/{spots.Count}");
            if (occluded.Count > 0)
                _reasons.Add($"camera_occluded={occluded.Count} ({string.Join(",", occluded.Take(6))})");
            if (checks == 0)
                _reasons.Add("camera_checks=0");
            if (clipped.Count > 0)
                _reasons.Add($"camera_in_collider={clipped.Count} ({string.Join(",", clipped.Take(6))})");
        }

        private void CheckJars(Node3D zone)
        {
            var heights = new List<float>();
            foreach (MultiMeshInstance3D b in zone.GetChildren().OfType<MultiMeshInstance3D>()
                         .Where(b => b.Name.ToString().StartsWith("Batch_env_maro-oil-jar_", StringComparison.Ordinal)))
            {
                if (b.Multimesh?.Mesh is not { } mesh)
                    continue;
                for (int i = 0; i < b.Multimesh.InstanceCount; i++)
                {
                    float h = (b.GlobalTransform * b.Multimesh.GetInstanceTransform(i) * mesh.GetAabb()).Size.Y;
                    if (i < heights.Count) heights[i] = Math.Max(heights[i], h);
                    else heights.Add(h);
                }
            }
            _walkable["jar_heights"] = heights.Select(h => Math.Round(h, 3)).ToList();
            if (heights.Count == 0)
                _reasons.Add("jars_missing");
            else if (heights.Any(h => h < MinJarHeight || h > MaxJarHeight))
                _reasons.Add(string.Create(CultureInfo.InvariantCulture, $"jar_height {heights.Min():F2}..{heights.Max():F2} outside {MinJarHeight}..{MaxJarHeight}"));
        }

        /// <summary>Stitches every avatar-in-frame shot into one review sheet next to the shots.</summary>
        private void WriteContactSheet()
        {
            var files = _shotStats.Where(s => (bool)s["avatar"]).Select(s => (string)s["file"]).Where(File.Exists).ToList();
            if (files.Count == 0)
            {
                _reasons.Add("contact_sheet_no_avatar_shots");
                return;
            }
            int rows = (files.Count + SheetCols - 1) / SheetCols;
            Image sheet = Image.CreateEmpty(SheetTileW * SheetCols, SheetTileH * rows, false, Image.Format.Rgb8);
            for (int i = 0; i < files.Count; i++)
            {
                Image tile = Image.LoadFromFile(files[i]);
                tile.Convert(Image.Format.Rgb8);
                tile.Resize(SheetTileW, SheetTileH, Image.Interpolation.Bilinear);
                sheet.BlitRect(tile, new Rect2I(0, 0, SheetTileW, SheetTileH), new Vector2I(i % SheetCols * SheetTileW, i / SheetCols * SheetTileH));
            }
            string path = Path.Combine(_outDir, "contact_sheet_avatar.png");
            if (sheet.SavePng(path) != Error.Ok)
                _reasons.Add("contact_sheet_write_failed");
            _walkable["contact_sheet"] = path;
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
                if (_sandbox.AvatarNode?.IsAncestorOf(n) == true)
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

        /// <summary>Hides HUD and debug rings; the avatar stays visible as the 1.40 m scale reference in every shot (#326).</summary>
        private void HideNonWorld()
        {
            if (_sandbox.AvatarNode != null)
                _sandbox.AvatarNode.Visible = true;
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
