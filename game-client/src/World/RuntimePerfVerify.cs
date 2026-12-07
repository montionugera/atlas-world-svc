using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using Godot;

namespace AtlasWorld.Client.World
{
    /// <summary>
    /// ATLAS_VERIFY_RUNTIME_PERF=1 probe (F-353): loads a scene on the real Forward+ path, sweeps a probe
    /// camera over 4 viewpoints, and fails closed on frame-time, draw-call, load-time and VRAM budgets.
    /// </summary>
    public sealed partial class RuntimePerfVerify : Node
    {
        private const string Tag = "[RuntimePerfVerify]";
        private const string DefaultScene = "res://scenes/towns/maro_bell_v3_slice_finish.tscn";
        private const double WatchdogMs = 120_000;

        [DllImport("libc", EntryPoint = "_exit")]
        private static extern void PosixExit(int status);

        private readonly Stopwatch _total = new();
        private readonly Stopwatch _frameClock = new();
        private readonly Stopwatch _loadClock = new();
        private readonly Dictionary<string, List<double>> _series = new();

        private string _scenePath = DefaultScene;
        private string _reportPath = "";
        private int _warmupFrames = 30;
        private int _sampleFrames = 90;
        private double _maxP95Ms = 16.6;
        private double _maxDrawCalls = 600;
        private double _maxLoadMs = 3000.0;
        private double _maxVramMb = 1536.0;
        private bool _requireGpu = true;

        private Node? _scene;
        private Camera3D? _cam;
        private Vector3 _anchor;
        private Rid _vpRid;
        private int _frame = -1;
        private double _loadMs;
        private double _firstFrameMs;
        private double _maxWarmupMs;
        private bool _finished;

        public override void _Ready()
        {
            _total.Start();
            ProcessMode = ProcessModeEnum.Always;
            try
            {
                string repoRoot = Path.GetFullPath(ProjectSettings.GlobalizePath("res://..")).TrimEnd('/', '\\');
                _reportPath = Path.Combine(repoRoot, ".claude", "state", "runtime-perf-report.json");
                List<string> invalid = ParseEnv(repoRoot);
                if (invalid.Count > 0)
                {
                    Finish(new List<string> { "invalid_env " + string.Join(" ", invalid) }, null);
                    return;
                }
                DisplayServer.WindowSetVsyncMode(DisplayServer.VSyncMode.Disabled);
                Engine.MaxFps = 0;
                _vpRid = GetViewport().GetViewportRid();
                RenderingServer.ViewportSetMeasureRenderTime(_vpRid, true);
                GD.Print($"{Tag} BEGIN scene={_scenePath} warmup={_warmupFrames} samples={_sampleFrames} require_gpu={(_requireGpu ? 1 : 0)}");
            }
            catch (Exception ex)
            {
                FailException(ex);
            }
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
                FailException(ex);
            }
        }

        private List<string> ParseEnv(string repoRoot)
        {
            var invalid = new List<string>();
            _warmupFrames = ParseInt("ATLAS_PERF_WARMUP_FRAMES", _warmupFrames, 0, invalid);
            _sampleFrames = ParseInt("ATLAS_PERF_SAMPLE_FRAMES", _sampleFrames, 10, invalid);
            _maxP95Ms = ParsePositive("ATLAS_PERF_MAX_P95_MS", _maxP95Ms, invalid);
            _maxDrawCalls = ParsePositive("ATLAS_PERF_MAX_DRAW_CALLS", _maxDrawCalls, invalid);
            _maxLoadMs = ParsePositive("ATLAS_PERF_MAX_LOAD_MS", _maxLoadMs, invalid);
            _maxVramMb = ParsePositive("ATLAS_PERF_MAX_VRAM_MB", _maxVramMb, invalid);

            string requireGpu = OS.GetEnvironment("ATLAS_PERF_REQUIRE_GPU");
            if (requireGpu is "0" or "1") _requireGpu = requireGpu == "1";
            else if (requireGpu != "") invalid.Add($"ATLAS_PERF_REQUIRE_GPU='{requireGpu}'");

            string scene = OS.GetEnvironment("ATLAS_PERF_SCENE");
            if (scene != "") _scenePath = scene;

            // Relative report paths resolve against the repo root, not Godot's --path cwd.
            string report = OS.GetEnvironment("ATLAS_PERF_REPORT_PATH");
            if (report != "") _reportPath = Path.IsPathRooted(report) ? report : Path.Combine(repoRoot, report);
            return invalid;
        }

        private static int ParseInt(string name, int fallback, int min, List<string> invalid)
        {
            string raw = OS.GetEnvironment(name);
            if (raw == "") return fallback;
            if (int.TryParse(raw, NumberStyles.Integer, CultureInfo.InvariantCulture, out int v) && v >= min) return v;
            invalid.Add($"{name}='{raw}'(need int>={min})");
            return fallback;
        }

        private static double ParsePositive(string name, double fallback, List<string> invalid)
        {
            string raw = OS.GetEnvironment(name);
            if (raw == "") return fallback;
            if (double.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out double v) && double.IsFinite(v) && v > 0) return v;
            invalid.Add($"{name}='{raw}'(need number>0)");
            return fallback;
        }

        private void Step()
        {
            if (_total.Elapsed.TotalMilliseconds > WatchdogMs)
            {
                Finish(new List<string> { $"timeout total_ms>{WatchdogMs}" }, null);
                return;
            }
            if (_scene == null)
            {
                // Deferred AddChild runs before the delete queue: wait until VerticalSlice is really gone.
                if (GetTree().CurrentScene == null) LoadScene();
                return;
            }

            double dtMs = _frameClock.Elapsed.TotalMilliseconds;
            _frameClock.Restart();
            _frame++;

            if (_frame == 0)
            {
                _loadMs = _loadClock.Elapsed.TotalMilliseconds;
                _firstFrameMs = dtMs;
                return;
            }
            if (_frame <= _warmupFrames)
            {
                _maxWarmupMs = Math.Max(_maxWarmupMs, dtMs);
                PlaceCamera(_frame == _warmupFrames ? 0 : _frame * 4 / (_warmupFrames + 1));
                return;
            }

            int sample = _frame - _warmupFrames - 1;
            Record("dt_ms", dtMs);
            Record("gpu_ms", RenderingServer.ViewportGetMeasuredRenderTimeGpu(_vpRid));
            Record("cpu_ms", RenderingServer.ViewportGetMeasuredRenderTimeCpu(_vpRid));
            Record("setup_ms", RenderingServer.GetFrameSetupTimeCpu());
            Record("fps", Performance.GetMonitor(Performance.Monitor.TimeFps));
            Record("draw_calls", Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame));
            Record("primitives", Performance.GetMonitor(Performance.Monitor.RenderTotalPrimitivesInFrame));
            Record("vram_mb", Performance.GetMonitor(Performance.Monitor.RenderVideoMemUsed) / (1024.0 * 1024.0));
            Record("static_mem_mb", Performance.GetMonitor(Performance.Monitor.MemoryStatic) / (1024.0 * 1024.0));

            if (sample + 1 >= _sampleFrames)
            {
                Evaluate();
                return;
            }
            PlaceCamera((sample + 1) * 4 / _sampleFrames);
        }

        private void LoadScene()
        {
            _loadClock.Start();
            var packed = ResourceLoader.Load<PackedScene>(_scenePath);
            if (packed == null)
            {
                Finish(new List<string> { $"scene_load_failed {_scenePath}" }, null);
                return;
            }
            _scene = packed.Instantiate();
            AddChild(_scene);
            Freeze(_scene);

            _anchor = (_scene.GetNodeOrNull<Node3D>("Geometry/spawn") ?? _scene as Node3D)?.GlobalPosition ?? Vector3.Zero;
            _cam = new Camera3D { Name = "PerfProbeCamera", Fov = 60f, Near = 0.15f, Far = 650f };
            AddChild(_cam);
            _cam.MakeCurrent();
            PlaceCamera(0);
            _frameClock.Restart();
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

        private void PlaceCamera(int viewpoint)
        {
            if (_cam == null) return;
            float angle = Mathf.Pi * (0.25f + 0.5f * viewpoint);
            _cam.GlobalPosition = _anchor + new Vector3(Mathf.Cos(angle) * 18f, 9f, Mathf.Sin(angle) * 18f);
            _cam.LookAt(_anchor + new Vector3(0f, 1.5f, 0f), Vector3.Up);
        }

        private void Record(string key, double value)
        {
            if (!_series.TryGetValue(key, out var list)) _series[key] = list = new List<double>(_sampleFrames);
            list.Add(value);
        }

        private static double Pct(List<double> values, double p)
        {
            var sorted = values.OrderBy(v => v).ToArray();
            int idx = (int)Math.Ceiling(p / 100.0 * sorted.Length) - 1;
            return sorted[Math.Clamp(idx, 0, sorted.Length - 1)];
        }

        private void Evaluate()
        {
            List<double> forced = MeasureForcedDraws();
            string displayServer = DisplayServer.GetName();
            string renderingMethod = RenderingServer.GetCurrentRenderingMethod();
            var dt = _series["dt_ms"];
            var gpu = _series["gpu_ms"];
            // Metal on macOS reports 0 for every viewport GPU timestamp: emit null, never a fake 0 ms.
            bool gpuTiming = gpu.Any(v => v > 0);
            var m = new Dictionary<string, object?>
            {
                ["scene_path"] = _scenePath,
                ["display_server"] = displayServer,
                ["rendering_method"] = renderingMethod,
                ["rendering_driver"] = RenderingServer.GetCurrentRenderingDriverName(),
                ["video_adapter"] = RenderingServer.GetVideoAdapterName(),
                ["os"] = OS.GetName(),
                ["window_size"] = $"{GetTree().Root.Size.X}x{GetTree().Root.Size.Y}",
                ["screen_scale"] = DisplayServer.ScreenGetScale(),
                ["screen_refresh_hz"] = DisplayServer.ScreenGetRefreshRate(),
                ["warmup_frames"] = _warmupFrames,
                ["sample_frames"] = _sampleFrames,
                ["load_time_ms"] = _loadMs,
                ["first_frame_ms"] = _firstFrameMs,
                ["max_warmup_frame_ms"] = _maxWarmupMs,
                ["total_probe_ms"] = _total.Elapsed.TotalMilliseconds,
                ["fps_avg"] = 1000.0 / dt.Average(),
                ["fps_min"] = 1000.0 / dt.Max(),
                ["monitor_time_fps_avg"] = _series["fps"].Average(),
                ["frame_time_p50_ms"] = Pct(dt, 50),
                ["frame_time_p95_ms"] = Pct(dt, 95),
                ["frame_time_p99_ms"] = Pct(dt, 99),
                ["frame_time_max_ms"] = dt.Max(),
                ["gpu_timing_available"] = gpuTiming,
                ["gpu_time_p50_ms"] = gpuTiming ? Pct(gpu, 50) : null,
                ["gpu_time_p95_ms"] = gpuTiming ? Pct(gpu, 95) : null,
                ["gpu_time_max_ms"] = gpuTiming ? gpu.Max() : null,
                ["forced_draw_p50_ms"] = forced.Count > 0 ? Pct(forced, 50) : null,
                ["forced_draw_p95_ms"] = forced.Count > 0 ? Pct(forced, 95) : null,
                ["cpu_time_p50_ms"] = Pct(_series["cpu_ms"], 50),
                ["cpu_time_p95_ms"] = Pct(_series["cpu_ms"], 95),
                ["frame_setup_p95_ms"] = Pct(_series["setup_ms"], 95),
                ["draw_calls_avg"] = _series["draw_calls"].Average(),
                ["draw_calls_max"] = _series["draw_calls"].Max(),
                ["primitives_max"] = _series["primitives"].Max(),
                ["vram_mb_max"] = _series["vram_mb"].Max(),
                ["static_mem_mb_max"] = _series["static_mem_mb"].Max(),
            };
            double p95 = (double)m["frame_time_p95_ms"]!;
            double drawMax = (double)m["draw_calls_max"]!;
            double vramMax = (double)m["vram_mb_max"]!;
            bool gpuActive = displayServer != "headless" && drawMax > 0 && vramMax > 0;
            m["gpu_active"] = gpuActive;
            m["budgets"] = new Dictionary<string, object?>
            {
                ["max_p95_ms"] = _maxP95Ms,
                ["max_draw_calls"] = _maxDrawCalls,
                ["max_load_ms"] = _maxLoadMs,
                ["max_vram_mb"] = _maxVramMb,
                ["require_gpu"] = _requireGpu,
            };

            var reasons = new List<string>();
            if (_requireGpu && !gpuActive)
                reasons.Add($"dummy_renderer display_server={displayServer} draw_calls_max={drawMax:F0} vram_mb_max={vramMax:F1}");
            if (_requireGpu && renderingMethod != "forward_plus") reasons.Add($"not_forward_plus rendering_method={renderingMethod}");
            if (p95 > _maxP95Ms) reasons.Add($"frame_time_p95_ms={p95:F2}>{_maxP95Ms}");
            if (drawMax > _maxDrawCalls) reasons.Add($"draw_calls_max={drawMax:F0}>{_maxDrawCalls}");
            if (_loadMs > _maxLoadMs) reasons.Add($"load_time_ms={_loadMs:F1}>{_maxLoadMs}");
            if (vramMax > _maxVramMb) reasons.Add($"vram_mb_max={vramMax:F1}>{_maxVramMb}");

            GD.Print(string.Create(CultureInfo.InvariantCulture,
                $"{Tag} METRICS load_ms={_loadMs:F1} first_frame_ms={_firstFrameMs:F1} p50_ms={m["frame_time_p50_ms"]:F2} p95_ms={p95:F2} p99_ms={m["frame_time_p99_ms"]:F2} gpu_p95_ms={(gpuTiming ? ((double)m["gpu_time_p95_ms"]!).ToString("F2", CultureInfo.InvariantCulture) : "n/a")} cpu_p95_ms={m["cpu_time_p95_ms"]:F2} forced_draw_p95_ms={(forced.Count > 0 ? Pct(forced, 95).ToString("F2", CultureInfo.InvariantCulture) : "n/a")} fps_avg={m["fps_avg"]:F1} window={m["window_size"]}@{m["screen_scale"]}x draw_calls_max={drawMax:F0} vram_mb_max={vramMax:F1} gpu_active={(gpuActive ? "true" : "false")} total_ms={m["total_probe_ms"]:F0}"));
            Finish(reasons, m);
        }

        // Report-only: unpresented draw+sync wall time is render cost without WindowServer pacing (Metal has no GPU timestamps).
        private List<double> MeasureForcedDraws()
        {
            var costs = new List<double>();
            if (DisplayServer.GetName() == "headless") return costs;
            var sw = new Stopwatch();
            for (int i = 0; i < 16; i++)
            {
                PlaceCamera(i / 4);
                sw.Restart();
                RenderingServer.ForceDraw(false);
                RenderingServer.ForceSync();
                if (i % 4 != 0) costs.Add(sw.Elapsed.TotalMilliseconds);
            }
            return costs;
        }

        private void FailException(Exception ex) =>
            Finish(new List<string> { $"exception {ex.GetType().Name}: {ex.Message}" }, null);

        private void Finish(List<string> reasons, Dictionary<string, object?>? metrics)
        {
            if (_finished) return;
            _finished = true;
            bool pass = reasons.Count == 0;
            var report = metrics ?? new Dictionary<string, object?> { ["scene_path"] = _scenePath, ["gpu_active"] = false };
            report["verdict"] = pass ? "PASS" : "FAIL";
            report["reasons"] = reasons;
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(_reportPath)!);
                File.WriteAllText(_reportPath, JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
                GD.Print($"{Tag} REPORT {_reportPath}");
            }
            catch (Exception ex)
            {
                pass = false;
                reasons.Add($"report_write_failed {ex.GetType().Name}: {ex.Message}");
            }

            GD.Print(pass ? $"{Tag} VERDICT PASS" : $"{Tag} VERDICT FAIL: {string.Join(", ", reasons)}");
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
