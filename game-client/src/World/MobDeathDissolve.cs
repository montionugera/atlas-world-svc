using System.Collections.Generic;
using Godot;

namespace AtlasWorld.Client.World
{
    public sealed partial class MobDeathDissolve
    {
        public const string ShaderPath = "res://assets/shaders/mob_death_dissolve.gdshader";
        public const float DefaultCollapseDelaySec = 0.95f;
        public const float DefaultDissolveDurationSec = 1.20f;

        private static Shader? _cachedShader;

        private sealed record MeshSnapshot(MeshInstance3D Mesh, Material?[] OriginalOverrides, bool OriginalVisible);

        private readonly List<MeshSnapshot> _snapshots = new();
        private readonly List<ShaderMaterial> _dissolveMaterials = new();
        private Node3D? _root;
        private MeshInstance3D? _dropShadow;
        private StandardMaterial3D? _dropShadowMat;
        private float _dropShadowBaseAlpha = 0.36f;
        private GpuParticles3D? _motes;
        private bool _materialsSwapped;
        private bool _detached;
        private float _elapsed;
        private float _delaySec;
        private float _durationSec;
        private float _heightHint = 1.2f;

        public bool IsActive { get; private set; }
        public bool IsComplete { get; private set; }
        public float Progress { get; private set; }
        public bool HasSwappedMaterials => _materialsSwapped;

        public void Start(
            Node3D root,
            float delaySec = DefaultCollapseDelaySec,
            float durationSec = DefaultDissolveDurationSec,
            float heightHint = 1.2f)
        {
            if (!GodotObject.IsInstanceValid(root))
                return;

            Reset();

            _root = root;
            _delaySec = Mathf.Max(0f, delaySec);
            _durationSec = Mathf.Max(0.15f, durationSec);
            _heightHint = Mathf.Clamp(heightHint, 0.35f, 4.5f);
            _elapsed = 0f;
            Progress = 0f;
            IsActive = true;
            IsComplete = false;
            _materialsSwapped = false;

            CollectMeshes(root);
            if (_delaySec <= 0.001f)
                ApplyDissolveMaterials();
        }

        public bool Step(float dt)
        {
            if (!IsActive || IsComplete)
                return false;
            if (_root == null || !GodotObject.IsInstanceValid(_root))
            {
                IsActive = false;
                IsComplete = true;
                return false;
            }
            if (dt <= 0f)
                return true;

            _elapsed += dt;
            if (_elapsed < _delaySec)
                return true;

            if (!_materialsSwapped)
                ApplyDissolveMaterials();

            float t = Mathf.Clamp((_elapsed - _delaySec) / _durationSec, 0f, 1f);
            Progress = t * t * (3f - 2f * t);

            foreach (ShaderMaterial mat in _dissolveMaterials)
                mat.SetShaderParameter("dissolve_progress", Progress);

            if (_dropShadowMat != null && GodotObject.IsInstanceValid(_dropShadowMat))
            {
                Color c = _dropShadowMat.AlbedoColor;
                c.A = _dropShadowBaseAlpha * (1f - Progress);
                _dropShadowMat.AlbedoColor = c;
            }

            if (t >= 1f)
            {
                foreach (MeshSnapshot snap in _snapshots)
                {
                    if (GodotObject.IsInstanceValid(snap.Mesh))
                        snap.Mesh.Visible = false;
                }
                if (_dropShadow != null && GodotObject.IsInstanceValid(_dropShadow))
                    _dropShadow.Visible = false;
                IsComplete = true;
                return false;
            }

            return true;
        }

        public void Reset()
        {
            foreach (MeshSnapshot snap in _snapshots)
            {
                if (!GodotObject.IsInstanceValid(snap.Mesh))
                    continue;
                for (int i = 0; i < snap.OriginalOverrides.Length; i++)
                    snap.Mesh.SetSurfaceOverrideMaterial(i, snap.OriginalOverrides[i]);
                snap.Mesh.Visible = snap.OriginalVisible;
            }

            if (_dropShadow != null && GodotObject.IsInstanceValid(_dropShadow))
                _dropShadow.Visible = true;
            if (_dropShadowMat != null && GodotObject.IsInstanceValid(_dropShadowMat))
            {
                Color c = _dropShadowMat.AlbedoColor;
                c.A = _dropShadowBaseAlpha;
                _dropShadowMat.AlbedoColor = c;
            }

            if (_motes != null && GodotObject.IsInstanceValid(_motes))
                _motes.QueueFree();

            _snapshots.Clear();
            _dissolveMaterials.Clear();
            _motes = null;
            _dropShadow = null;
            _dropShadowMat = null;
            _root = null;
            _materialsSwapped = false;
            _detached = false;
            _elapsed = 0f;
            Progress = 0f;
            IsActive = false;
            IsComplete = false;
        }

        public bool DetachToSelfFree()
        {
            if (_root == null || !GodotObject.IsInstanceValid(_root) || !_root.IsInsideTree())
                return false;
            if (!IsActive || IsComplete)
                return false;
            if (_detached || _root.GetNodeOrNull("DetachedDissolveRunner") != null)
                return true;

            _detached = true;
            var runner = new DetachedDissolveRunner(this, _root);
            _root.AddChild(runner);
            return true;
        }

        private void CollectMeshes(Node node)
        {
            if (node is MeshInstance3D mi && mi.Mesh != null)
            {
                string name = mi.Name;
                if (name == "DropShadow")
                {
                    _dropShadow = mi;
                    if (mi.MaterialOverride is StandardMaterial3D sm)
                    {
                        _dropShadowMat = sm;
                        _dropShadowBaseAlpha = sm.AlbedoColor.A;
                    }
                }
                else if (name != "OverheadHpBg" && name != "OverheadHpFill")
                {
                    int sc = mi.Mesh.GetSurfaceCount();
                    var orig = new Material?[sc];
                    for (int i = 0; i < sc; i++)
                        orig[i] = mi.GetSurfaceOverrideMaterial(i);
                    _snapshots.Add(new MeshSnapshot(mi, orig, mi.Visible));
                }
            }

            foreach (Node child in node.GetChildren())
                CollectMeshes(child);
        }

        private void ApplyDissolveMaterials()
        {
            _materialsSwapped = true;
            Shader? shader = LoadShader();
            if (shader == null)
                return;

            foreach (MeshSnapshot snap in _snapshots)
            {
                if (!GodotObject.IsInstanceValid(snap.Mesh) || snap.Mesh.Mesh == null)
                    continue;
                int sc = snap.OriginalOverrides.Length;
                for (int i = 0; i < sc; i++)
                {
                    Material? src = snap.OriginalOverrides[i] ?? snap.Mesh.Mesh.SurfaceGetMaterial(i);
                    var dmat = new ShaderMaterial { Shader = shader };
                    if (src is StandardMaterial3D std)
                    {
                        dmat.SetShaderParameter("albedo_color", std.AlbedoColor);
                        if (std.AlbedoTexture != null)
                            dmat.SetShaderParameter("albedo_texture", std.AlbedoTexture);
                    }
                    else
                    {
                        dmat.SetShaderParameter("albedo_color", Colors.White);
                    }
                    dmat.SetShaderParameter("dissolve_progress", 0.0f);
                    dmat.SetShaderParameter("height_span", _heightHint);
                    snap.Mesh.SetSurfaceOverrideMaterial(i, dmat);
                    _dissolveMaterials.Add(dmat);
                }
            }

            SpawnDissolveMotes();
        }

        private void SpawnDissolveMotes()
        {
            if (_root == null || !GodotObject.IsInstanceValid(_root) || !_root.IsInsideTree())
                return;

            var procMat = new ParticleProcessMaterial
            {
                EmissionShape = ParticleProcessMaterial.EmissionShapeEnum.Box,
                EmissionBoxExtents = new Vector3(0.42f * _heightHint, 0.16f * _heightHint, 0.42f * _heightHint),
                Direction = new Vector3(0f, 1f, 0f),
                Spread = 28f,
                InitialVelocityMin = 0.55f,
                InitialVelocityMax = 1.35f,
                Gravity = new Vector3(0f, 0.25f, 0f),
                ScaleMin = 0.65f,
                ScaleMax = 1.35f,
                Color = new Color(1.0f, 0.80f, 0.38f, 0.92f),
            };

            var quad = new QuadMesh
            {
                Size = new Vector2(0.085f, 0.085f),
                Material = new StandardMaterial3D
                {
                    Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                    BlendMode = BaseMaterial3D.BlendModeEnum.Add,
                    ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
                    BillboardMode = BaseMaterial3D.BillboardModeEnum.Particles,
                    VertexColorUseAsAlbedo = true,
                    AlbedoColor = new Color(1.0f, 0.84f, 0.46f, 0.90f),
                    NoDepthTest = false,
                },
            };

            var particles = new GpuParticles3D
            {
                Name = "DeathDissolveMotes",
                Position = new Vector3(0f, 0.22f * _heightHint, 0f),
                Amount = 22,
                Lifetime = Mathf.Clamp(_durationSec * 0.95f, 0.7f, 1.4f),
                OneShot = true,
                Explosiveness = 0.32f,
                ProcessMaterial = procMat,
                DrawPass1 = quad,
                Emitting = true,
            };
            _root.AddChild(particles);
            _motes = particles;
        }

        private static Shader? LoadShader()
        {
            if (_cachedShader == null && ResourceLoader.Exists(ShaderPath))
                _cachedShader = GD.Load<Shader>(ShaderPath);
            return _cachedShader;
        }

        private sealed partial class DetachedDissolveRunner : Node
        {
            private const float PostCompleteGraceSec = 0.35f;

            private readonly MobDeathDissolve _dissolve;
            private readonly Node3D _ownerRoot;
            private float _graceRemaining = PostCompleteGraceSec;

            public DetachedDissolveRunner(MobDeathDissolve dissolve, Node3D ownerRoot)
            {
                Name = "DetachedDissolveRunner";
                _dissolve = dissolve;
                _ownerRoot = ownerRoot;
            }

            public override void _Process(double delta)
            {
                if (_dissolve.Step((float)delta))
                    return;

                _graceRemaining -= (float)delta;
                if (_graceRemaining <= 0f && GodotObject.IsInstanceValid(_ownerRoot))
                    _ownerRoot.QueueFree();
            }
        }
    }
}
