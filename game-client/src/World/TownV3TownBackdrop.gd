class_name TownV3TownBackdrop
extends RefCounted

const PropColliders = preload("res://src/World/TownV3PropColliders.gd")
const PropPbrCalibrator = preload("res://src/World/PropPbrCalibrator.gd")
const DEFAULT_INTERIOR_BOUNDS := [-104.0, -64.0, 74.0, 98.0]
const DEFAULT_RIVER_PTS: Array[Vector2] = [
	Vector2(-82.0, -64.0),
	Vector2(-76.0, 8.0),
	Vector2(-52.0, 56.0),
	Vector2(-28.0, 70.0),
	Vector2(14.0, 84.0),
	Vector2(96.0, 72.0),
	Vector2(180.0, 68.0),
]

static func _parse_vec2(val: Variant, fallback := Vector2.ZERO) -> Vector2:
	if val is Vector2:
		return val
	if val is Vector3:
		return Vector2(val.x, val.z)
	if val is Array:
		if val.size() >= 3:
			return Vector2(float(val[0]), float(val[2]))
		if val.size() >= 2:
			return Vector2(float(val[0]), float(val[1]))
	if val is Dictionary:
		if val.has("pos"):
			return _parse_vec2(val["pos"], fallback)
		return Vector2(float(val.get("x", fallback.x)), float(val.get("z", val.get("y", fallback.y))))
	return fallback

static func _parse_vec3(val: Variant, fallback := Vector3.ZERO) -> Vector3:
	if val is Vector3:
		return val
	if val is Vector2:
		return Vector3(val.x, fallback.y, val.y)
	if val is Array:
		if val.size() >= 3:
			return Vector3(float(val[0]), float(val[1]), float(val[2]))
		if val.size() >= 2:
			return Vector3(float(val[0]), fallback.y, float(val[1]))
	if val is Dictionary:
		if val.has("pos"):
			return _parse_vec3(val["pos"], fallback)
		return Vector3(float(val.get("x", fallback.x)), float(val.get("y", fallback.y)), float(val.get("z", fallback.z)))
	return fallback

static func _interior_bounds(kit: Dictionary, baked: Dictionary) -> Array[float]:
	var bd: Dictionary = kit.get("backdrop", {})
	var raw: Array = bd.get("town_interior_bounds", [])
	if raw.size() >= 4:
		return [float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3])]
	var g: Dictionary = baked.get("ground", {})
	if not g.is_empty():
		var x0 := float(g.get("x0", DEFAULT_INTERIOR_BOUNDS[0]))
		var z0 := float(g.get("z0", DEFAULT_INTERIOR_BOUNDS[1]))
		var cell := float(g.get("cell", 2.0))
		var nx := int(g.get("nx", 99))
		var nz := int(g.get("nz", 95))
		return [x0 + 6.0, z0 + 8.0, x0 + float(nx) * cell - 8.0, z0 + float(nz) * cell - 14.0]
	return [DEFAULT_INTERIOR_BOUNDS[0], DEFAULT_INTERIOR_BOUNDS[1], DEFAULT_INTERIOR_BOUNDS[2], DEFAULT_INTERIOR_BOUNDS[3]]

static func _river_spine(kit: Dictionary) -> Array[Dictionary]:
	var bd: Dictionary = kit.get("backdrop", {})
	var raw: Array = bd.get("river_pts", [])
	var pts: Array[Dictionary] = []
	if raw.is_empty():
		var n := DEFAULT_RIVER_PTS.size()
		for i in range(n):
			var hw := lerpf(15.0, 24.0, float(i) / float(maxi(n - 1, 1)))
			pts.append({"pt": DEFAULT_RIVER_PTS[i], "hw_n": hw, "hw_s": hw + (8.0 if i == 3 or i == 4 else 0.0)})
		return pts
	var widths_n: Array = bd.get("river_widths_n", [])
	var widths_s: Array = bd.get("river_widths_s", [])
	for i in range(raw.size()):
		var item = raw[i]
		var pt := _parse_vec2(item)
		var def_hw := lerpf(15.0, 24.0, float(i) / float(maxi(raw.size() - 1, 1)))
		var hw_n := float(widths_n[i]) if i < widths_n.size() else def_hw
		var hw_s := float(widths_s[i]) if i < widths_s.size() else def_hw
		if item is Dictionary:
			hw_n = float(item.get("hw_n", item.get("hw", hw_n)))
			hw_s = float(item.get("hw_s", item.get("hw", hw_s)))
		pts.append({"pt": pt, "hw_n": hw_n, "hw_s": hw_s})
	if not pts.is_empty():
		var last_pt: Vector2 = pts[pts.size() - 1].pt as Vector2
		if last_pt.x < 420.0:
			pts.append({"pt": Vector2(375.0, 46.0), "hw_n": 25.0, "hw_s": 25.0})
			pts.append({"pt": Vector2(455.0, 30.0), "hw_n": 26.0, "hw_s": 26.0})
	return pts

static func _waterfall_entries(kit: Dictionary) -> Array[Dictionary]:
	var bd: Dictionary = kit.get("backdrop", {})
	var raw: Array = bd.get("waterfalls", [])
	var out: Array[Dictionary] = []
	for i in range(raw.size()):
		var item = raw[i]
		if not (item is Dictionary):
			continue
		var pos := _parse_vec3(item.get("pos", item.get("cliff_pos", [0.0, 0.0, 0.0])))
		var fwd_raw := _parse_vec3(item.get("fwd", item.get("dir", [0.0, 0.0, 1.0])))
		var fwd := Vector3(fwd_raw.x, 0.0, fwd_raw.z)
		fwd = fwd.normalized() if fwd.length_squared() > 1e-6 else Vector3(0.0, 0.0, 1.0)
		var width := float(item.get("width", 8.4))
		var height := float(item.get("height", 15.6))
		var cliff_scale := _parse_vec3(item.get("cliff_scale", Vector3.ONE), Vector3.ONE)
		var wf_name := str(item.get("name", "TownWaterfall_%d" % i))
		var cliff_name := str(item.get("cliff_name", wf_name + "_Cliff"))
		out.append({
			"name": wf_name,
			"cliff_name": cliff_name,
			"pos": pos,
			"fwd": fwd,
			"width": width,
			"height": height,
			"cliff_scale": cliff_scale,
		})
	return out

static func _sample_baked_ground_y(baked: Dictionary, x: float, z: float) -> Variant:
	var g: Dictionary = baked.get("ground", {})
	var hgrid: Array = g.get("h", [])
	if hgrid.is_empty():
		return null
	var cix := roundi((x - float(g.x0)) / float(g.cell))
	var ciz := roundi((z - float(g.z0)) / float(g.cell))
	var gnz := hgrid.size()
	var gnx := (hgrid[0] as Array).size()
	if cix >= 0 and cix < gnx and ciz >= 0 and ciz < gnz:
		return (hgrid[ciz] as Array)[cix]
	return null

static func river_channel_info(x: float, z: float, kit: Dictionary) -> Vector2:
	var spine := _river_spine(kit)
	var p := Vector2(x, z)
	var best_d := INF
	var best_hw := 16.0
	for i in range(spine.size() - 1):
		var a: Vector2 = spine[i].pt
		var b: Vector2 = spine[i + 1].pt
		var ab := b - a
		var ab_sq := maxf(ab.length_squared(), 1e-4)
		var t := clampf((p - a).dot(ab) / ab_sq, 0.0, 1.0)
		var q := a.lerp(b, t)
		var d := p.distance_to(q)
		if d < best_d:
			best_d = d
			var ab_len := sqrt(ab_sq)
			var n_seg := Vector2(-ab.y / ab_len, ab.x / ab_len)
			var side := (p - q).dot(n_seg)
			var hw_n := lerpf(float(spine[i].hw_n), float(spine[i + 1].hw_n), t)
			var hw_s := lerpf(float(spine[i].hw_s), float(spine[i + 1].hw_s), t)
			best_hw = lerpf(hw_n, hw_s, clampf(0.5 + side / 8.0, 0.0, 1.0))
	return Vector2(best_d, best_hw)

static func interior_mask(x: float, z: float, kit: Dictionary, baked: Dictionary) -> float:
	var b := _interior_bounds(kit, baked)
	var dx_box := maxf(maxf(b[0] - x, x - b[2]), 0.0)
	var dz_box := maxf(maxf(b[1] - z, z - b[3]), 0.0)
	var m_box := 1.0 - smoothstep(0.0, 12.0, Vector2(dx_box, dz_box).length())

	var g: Dictionary = baked.get("ground", {})
	var hgrid: Array = g.get("h", [])
	var m_ground := 0.0
	if not hgrid.is_empty():
		var gx0 := float(g.x0)
		var gz0 := float(g.z0)
		var gcell := float(g.cell)
		var gnz := hgrid.size()
		var gnx := (hgrid[0] as Array).size()
		var cix := roundi((x - gx0) / gcell)
		var ciz := roundi((z - gz0) / gcell)
		if cix >= 0 and cix < gnx and ciz >= 0 and ciz < gnz and (hgrid[ciz] as Array)[cix] != null:
			m_ground = 1.0
		else:
			for oz in range(-3, 4, 2):
				var nz_i := ciz + oz
				if nz_i < 0 or nz_i >= gnz:
					continue
				var row: Array = hgrid[nz_i]
				for ox in range(-3, 4, 2):
					var nx_i := cix + ox
					if nx_i >= 0 and nx_i < gnx and row[nx_i] != null:
						var dist_g := Vector2(x - (gx0 + float(nx_i) * gcell), z - (gz0 + float(nz_i) * gcell)).length()
						m_ground = maxf(m_ground, 1.0 - smoothstep(1.5, 9.5, dist_g))

	return maxf(m_box, m_ground)

static func _waterfall_notch_depth(x: float, z: float, origin: Vector2, fwd: Vector2, half_w: float, depth: float) -> float:
	var rel := Vector2(x, z) - origin
	var along := rel.dot(fwd)
	var across := absf(rel.x * (-fwd.y) + rel.y * fwd.x)
	var along_mask := smoothstep(-10.0, -2.0, along) * (1.0 - smoothstep(4.0, 14.0, along))
	var v_shape := clampf(1.0 - across / maxf(half_w, 0.1), 0.0, 1.0)
	return along_mask * v_shape * v_shape * depth

static func _south_stub_fill(x: float, z: float, river_t: float) -> float:
	var mx := smoothstep(-38.5, -34.0, x) * (1.0 - smoothstep(-6.0, 4.0, x))
	var mz := smoothstep(93.5, 96.5, z) * (1.0 - smoothstep(112.0, 122.0, z))
	return mx * mz * (1.0 - smoothstep(0.10, 0.35, river_t))

static func valley_height(x: float, z: float, kit: Dictionary, baked: Dictionary) -> float:
	var rc := river_channel_info(x, z, kit)
	var rdist := rc.x
	var rhw := rc.y
	var river_t := 1.0 - smoothstep(rhw * 0.56, rhw * 1.40, rdist)

	var b := _interior_bounds(kit, baked)
	var cx := 0.5 * (b[0] + b[2])
	var cz := 0.5 * (b[1] + b[3])
	var dx := x - cx
	var dz := z - cz
	var r := sqrt(dx * dx + dz * dz)
	var ang := atan2(dz, dx)

	var dx_out := maxf(maxf(b[0] - x, x - b[2]), 0.0)
	var dz_out := maxf(maxf(b[1] - z, z - b[3]), 0.0)
	var dist_out := Vector2(dx_out, dz_out).length()

	var valley_open := smoothstep(rhw * 0.90, rhw * 4.40, rdist) if x > b[2] - 8.0 else 1.0
	var hill_atten := lerpf(0.26, 1.0, valley_open)

	var base_shelf := 5.6
	var north_terrace := clampf((b[1] + 18.0 - z) / 54.0, 0.0, 1.0) * 18.0
	var west_cliff := clampf((b[0] - x) / 34.0, 0.0, 1.0) * 18.0 * (1.0 - smoothstep(b[3] - 24.0, b[3] + 24.0, z))
	var east_bluff := clampf((x - b[2]) / 36.0, 0.0, 1.0) * 16.0 * (1.0 - smoothstep(b[3] - 32.0, b[3] + 24.0, z)) * lerpf(0.45, 1.0, valley_open)
	var south_bank := clampf((z - (b[3] + 10.0)) / 42.0, 0.0, 1.0) * 11.0
	var rim_t := clampf(dist_out / 74.0, 0.0, 1.0)
	var far_t := clampf((dist_out - 42.0) / 145.0, 0.0, 1.0)
	var ridge := (sin(ang * 3.0 + 0.5) * 0.5 + 0.5) * 16.0 + (sin(ang * 7.0 - 1.1) * 0.5 + 0.5) * 8.5 + (cos(ang * 5.0 + r * 0.022) * 0.5 + 0.5) * 10.0

	var h := base_shelf + north_terrace + west_cliff + east_bluff + south_bank + (rim_t * rim_t * 18.0 + far_t * (24.0 + ridge)) * hill_atten

	var pool_t := river_t
	for wf in _waterfall_entries(kit):
		var wpos: Vector3 = wf.pos
		var wfwd: Vector3 = wf.fwd
		var wwidth: float = wf.width
		var wheight: float = wf.height
		var fwd2 := Vector2(wfwd.x, wfwd.z)
		var origin2 := Vector2(wpos.x, wpos.z) + fwd2 * 3.6
		var mound_center := Vector2(wpos.x, wpos.z) - fwd2 * 4.5
		var mound_d := Vector2(x, z).distance_to(mound_center)
		h += (1.0 - smoothstep(8.0, 28.0, mound_d)) * maxf(wheight * 0.55, 6.5)
		h -= _waterfall_notch_depth(x, z, origin2, fwd2, maxf(wwidth * 1.15, 9.5), maxf(wheight * 0.55, 7.2))
		var plunge_xz := origin2 + fwd2 * 7.6
		var wf_pool := 1.0 - smoothstep(4.5, 14.0, Vector2(x, z).distance_to(plunge_xz))
		pool_t = maxf(pool_t, wf_pool)

	var east_close := smoothstep(435.0, 485.0, x)
	pool_t *= (1.0 - east_close)
	h = lerpf(h, -2.4, clampf(pool_t, 0.0, 1.0))

	var stub_fill := _south_stub_fill(x, z, river_t)
	if stub_fill > 0.001:
		var stub_h := lerpf(2.8, 5.6, smoothstep(94.0, 110.0, z))
		h = lerpf(h, maxf(h, stub_h), stub_fill)

	var interior := interior_mask(x, z, kit, baked) * (1.0 - stub_fill)
	if interior > 0.001:
		var gh = _sample_baked_ground_y(baked, x, z)
		var river_blend := smoothstep(0.08, 0.65, river_t)
		var base_under := (float(gh) - 0.12) if gh != null else lerpf(h, 3.2, 0.45)
		var safe_under := lerpf(base_under, -2.6, river_blend)
		h = lerpf(h, minf(h, safe_under), interior)
	return h

static func _box_uv(p: Vector3, n: Vector3, rate: float) -> Vector2:
	var ax := absf(n.x)
	var ay := absf(n.y)
	var az := absf(n.z)
	if ay >= ax and ay >= az:
		return Vector2(p.x, p.z) * rate
	if ax >= az:
		return Vector2(p.z, p.y) * rate
	return Vector2(p.x, p.y) * rate

static func _add_quad_st(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, d: Vector3, rate: float) -> void:
	var n := (c - a).cross(b - a).normalized()
	for tri in [[a, b, c], [a, c, d]]:
		st.set_normal(n)
		for p: Vector3 in tri:
			st.set_color(Color(1.0, 1.0, 1.0, 1.0))
			st.set_uv(_box_uv(p, n, rate))
			st.add_vertex(p)

static func _make_merged_boxes_mi(boxes: Array[Dictionary], mat: Material, rate: float) -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var unit_bm := BoxMesh.new()
	unit_bm.size = Vector3.ONE
	var unit_faces := unit_bm.get_faces()
	for spec in boxes:
		var sz: Vector3 = spec.size as Vector3
		var tf: Transform3D = spec.tf as Transform3D
		for i in range(0, unit_faces.size(), 3):
			var ua := unit_faces[i]
			var ub := unit_faces[i + 1]
			var uc := unit_faces[i + 2]
			var a := tf * (ua * sz)
			var b := tf * (ub * sz)
			var c := tf * (uc * sz)
			var n := (c - a).cross(b - a)
			if n.length_squared() < 1e-10:
				continue
			n = n.normalized()
			st.set_normal(n)
			var pts_tri: Array[Vector3] = [a, b, c]
			var u_tri: Array[Vector3] = [ua, ub, uc]
			for k in 3:
				var ao := lerpf(0.86, 0.98, clampf(u_tri[k].y + 0.5, 0.0, 1.0))
				st.set_color(Color(ao, ao, ao, 1.0))
				st.set_uv(_box_uv(pts_tri[k], n, rate))
				st.add_vertex(pts_tri[k])
	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = mat
	return mi

static func _make_multimesh(mesh: Mesh, xfs: Array, mm_name: String, cast_shadows: bool) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = xfs.size()
	for i in range(xfs.size()):
		mm.set_instance_transform(i, xfs[i] as Transform3D)
	var mmi := MultiMeshInstance3D.new()
	mmi.name = mm_name
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mmi

static func _disable_shadows_recursive(node: Node) -> void:
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_disable_shadows_recursive(ch)

static func _load_scene(path: String, cache: Dictionary) -> PackedScene:
	if path == "":
		return null
	if not cache.has(path):
		cache[path] = PropPbrCalibrator.calibrated_scene(load(path) as PackedScene, path)
	return cache[path] as PackedScene

static func _bind_mesh_materials(mesh: Mesh, mat_map: Dictionary) -> void:
	for si in range(mesh.get_surface_count()):
		var sm := mesh.surface_get_material(si)
		if sm != null and mat_map.has(sm.resource_name):
			mesh.surface_set_material(si, mat_map[sm.resource_name] as Material)

static func _first_mesh_from_scene(scene_path: String, scenes: Dictionary) -> Mesh:
	var psc := _load_scene(scene_path, scenes)
	if psc == null:
		return null
	var tmp: Node = psc.instantiate()
	var found: Mesh = null
	var stack: Array[Node] = [tmp]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D and (cur as MeshInstance3D).mesh != null:
			found = (cur as MeshInstance3D).mesh.duplicate() as Mesh
			break
		for ch in cur.get_children():
			stack.append(ch)
	tmp.free()
	return found

static func _extract_albedo_tex(sm: Material, fallback_glb_path := "") -> Texture2D:
	var tex: Texture2D = null
	if sm is BaseMaterial3D:
		tex = (sm as BaseMaterial3D).albedo_texture
	if tex == null and fallback_glb_path.ends_with(".glb"):
		var fb_path := fallback_glb_path.replace(".glb", "_albedo.png")
		if ResourceLoader.exists(fb_path):
			tex = load(fb_path) as Texture2D
	return tex

static func _make_hero_cel_mat(
	tex: Texture2D,
	cel_shader: Shader,
	cache: Dictionary,
	roughness := 0.88,
	specular := 0.10,
	saturation := 0.86,
	shadow_tint := Color(0.52, 0.56, 0.76, 1.0),
	albedo_tint := Color.WHITE,
	wrap_amount := 0.24
) -> ShaderMaterial:
	var tex_id := tex.get_rid().get_id() if tex != null else 0
	var key := "hero_fade_%d_%.2f_%.2f_%.2f_%.2f" % [tex_id, roughness, saturation, albedo_tint.r, wrap_amount]
	if cache.has(key):
		return cache[key] as ShaderMaterial
	var smat := ShaderMaterial.new()
	smat.shader = cel_shader
	if tex != null:
		smat.set_shader_parameter("albedo_texture", tex)
	smat.set_shader_parameter("roughness_val", roughness)
	smat.set_shader_parameter("specular_val", specular)
	smat.set_shader_parameter("albedo_saturation", saturation)
	smat.set_shader_parameter("albedo_tint", albedo_tint)
	smat.set_shader_parameter("shadow_tint", shadow_tint)
	smat.set_shader_parameter("sun_tint", Color(1.03, 0.96, 0.88, 1.0))
	smat.set_shader_parameter("wrap_amount", wrap_amount)
	cache[key] = smat
	return smat

static func _bind_mesh_materials_with_hero(
	mesh: Mesh,
	mat_map: Dictionary,
	cel_shader: Shader,
	hero_cache: Dictionary,
	fallback_glb_path := ""
) -> void:
	for si in range(mesh.get_surface_count()):
		var sm := mesh.surface_get_material(si)
		if sm != null and mat_map.has(sm.resource_name):
			mesh.surface_set_material(si, mat_map[sm.resource_name] as Material)
		elif cel_shader != null:
			var tex := _extract_albedo_tex(sm, fallback_glb_path)
			if tex != null:
				mesh.surface_set_material(si, _make_hero_cel_mat(tex, cel_shader, hero_cache))

static func _extract_surface_mesh(src: Mesh, surface_idx: int, mat: Material) -> ArrayMesh:
	var am := ArrayMesh.new()
	if src == null or surface_idx < 0 or surface_idx >= src.get_surface_count():
		return am
	var arrays := src.surface_get_arrays(surface_idx)
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	if mat != null:
		am.surface_set_material(0, mat)
	return am

static func _make_valley_terrain_mi(kit: Dictionary, baked: Dictionary, terrain_mat: Material) -> MeshInstance3D:
	var g: Dictionary = baked.get("ground", {})
	var gx0 := float(g.get("x0", -112.0))
	var gz0 := float(g.get("z0", -74.0))
	var gcell := float(g.get("cell", 2.0))
	var hgrid: Array = g.get("h", [])
	var gnz := hgrid.size()
	var gnx := (hgrid[0] as Array).size() if gnz > 0 else 0

	var b := _interior_bounds(kit, baked)
	var x_far_min := minf(b[0] - 180.0, -280.0)
	var x_far_max := maxf(b[2] + 440.0, 520.0)
	var z_far_min := minf(b[1] - 220.0, -280.0)
	var z_far_max := maxf(b[3] + 220.0, 320.0)

	var xs := _build_axis_samples(x_far_min, b[0] - 32.0, b[2] + 32.0, x_far_max)
	var zs := _build_axis_samples(z_far_min, b[1] - 32.0, b[3] + 32.0, z_far_max)

	var nx := xs.size()
	var nz := zs.size()
	var pts: Array[Vector3] = []
	var norms: Array[Vector3] = []
	var skip_cell: Array[bool] = []
	var pinned_y: Array[bool] = []
	pts.resize(nx * nz)
	norms.resize(nx * nz)
	skip_cell.resize(nx * nz)
	pinned_y.resize(nx * nz)

	for iz in range(nz):
		var z := zs[iz]
		for ix in range(nx):
			var x := xs[ix]
			var y := valley_height(x, z, kit, baked)
			var covered := false
			var rc_cell := river_channel_info(x, z, kit)
			var river_t_cell := 1.0 - smoothstep(rc_cell.y * 0.56, rc_cell.y * 1.40, rc_cell.x)
			var is_stub := _south_stub_fill(x, z, river_t_cell) > 0.05
			if gnx > 0 and gnz > 0 and not is_stub:
				var cix := roundi((x - gx0) / gcell)
				var ciz := roundi((z - gz0) / gcell)
				if cix >= 1 and cix < gnx - 1 and ciz >= 1 and ciz < gnz - 1:
					var all_valid := true
					for oz_c in range(-1, 2):
						var row_c: Array = hgrid[ciz + oz_c]
						for ox_c in range(-1, 2):
							if row_c[cix + ox_c] == null:
								all_valid = false
								break
						if not all_valid:
							break
					if all_valid:
						covered = true
						var gh := float((hgrid[ciz] as Array)[cix])
						var drop := 0.10 if (gh >= -0.05 and river_t_cell < 0.35) else 0.55
						y = minf(y, gh - drop)
			var idx := iz * nx + ix
			pts[idx] = Vector3(x, y, z)
			norms[idx] = Vector3.ZERO
			skip_cell[idx] = (not is_stub) and covered
			var in_harbor_shore := x >= 14.0 and x <= 72.0 and z >= 50.0 and z <= 78.0
			var in_nw_bend := x >= -140.0 and x <= -64.0 and z >= -106.0 and z <= -18.0
			var smooth_zone := (not covered) and (not is_stub) and rc_cell.x >= rc_cell.y * 0.72 and (in_harbor_shore or in_nw_bend)
			pinned_y[idx] = not smooth_zone

	var tmp_ys: Array[float] = []
	tmp_ys.resize(nx * nz)
	for _pass in range(8):
		for idx in range(nx * nz):
			tmp_ys[idx] = pts[idx].y
		for iz in range(1, nz - 1):
			for ix in range(1, nx - 1):
				var idx := iz * nx + ix
				if pinned_y[idx]:
					continue
				tmp_ys[idx] = 0.25 * (pts[idx - 1].y + pts[idx + 1].y + pts[idx - nx].y + pts[idx + nx].y)
		for idx in range(nx * nz):
			pts[idx].y = tmp_ys[idx]

	for iz in range(nz - 1):
		for ix in range(nx - 1):
			var i00 := iz * nx + ix
			var i10 := iz * nx + ix + 1
			var i01 := (iz + 1) * nx + ix
			var i11 := (iz + 1) * nx + ix + 1
			if skip_cell[i00] and skip_cell[i10] and skip_cell[i01] and skip_cell[i11]:
				continue
			for tri in [[i00, i10, i11], [i00, i11, i01]]:
				var a := pts[tri[0]]
				var c_p := pts[tri[2]]
				var b_p := pts[tri[1]]
				var fn := (c_p - a).cross(b_p - a)
				if fn.length_squared() > 1e-8:
					fn = fn.normalized()
					norms[tri[0]] += fn
					norms[tri[1]] += fn
					norms[tri[2]] += fn

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for iz in range(nz - 1):
		for ix in range(nx - 1):
			var i00 := iz * nx + ix
			var i10 := iz * nx + ix + 1
			var i01 := (iz + 1) * nx + ix
			var i11 := (iz + 1) * nx + ix + 1
			if skip_cell[i00] and skip_cell[i10] and skip_cell[i01] and skip_cell[i11]:
				continue
			for tri in [[i00, i10, i11], [i00, i11, i01]]:
				for idx: int in tri:
					var p := pts[idx]
					var sn := norms[idx].normalized() if norms[idx].length_squared() > 1e-6 else Vector3.UP
					var slope_flat := smoothstep(0.45, 0.78, absf(sn.y))
					var shore := clampf((0.28 - p.y) / 0.75, 0.0, 1.0) * slope_flat
					var bank_cliff_fade := smoothstep(0.15, 1.45, p.y)
					var cliff := clampf((0.62 - absf(sn.y)) / 0.26, 0.0, 1.0) * bank_cliff_fade * (1.0 - shore * 0.65)
					var grass := maxf(0.0, 1.0 - shore - cliff)
					var tot := maxf(grass + cliff + shore, 1e-4)
					st.set_normal(sn)
					st.set_color(Color(0.0, grass / tot, cliff / tot, shore / tot))
					st.set_uv(Vector2(p.x, p.z) * 0.08)
					st.add_vertex(p)
	var mi := MeshInstance3D.new()
	mi.name = "AlpineValleyTerrain"
	mi.mesh = st.commit()
	if terrain_mat != null:
		var mat := terrain_mat.duplicate() as Material
		if mat is ShaderMaterial:
			var sm := mat as ShaderMaterial
			sm.set_shader_parameter("cliff_tex_scale", 0.14)
			sm.set_shader_parameter("cliff_tex_strength", 0.22)
			sm.set_shader_parameter("splat_height_contrast", 0.34)
			sm.set_shader_parameter("shore_sand", Color(0.54, 0.55, 0.50, 1.0))
			var wfs := _waterfall_entries(kit)
			if wfs.size() >= 1:
				var w0: Vector3 = wfs[0].pos + (wfs[0].fwd as Vector3) * 8.0
				sm.set_shader_parameter("waterfall_west_xz", Vector2(w0.x, w0.z))
			if wfs.size() >= 2:
				var w1: Vector3 = wfs[1].pos + (wfs[1].fwd as Vector3) * 8.0
				sm.set_shader_parameter("waterfall_east_xz", Vector2(w1.x, w1.z))
		mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

static func _build_axis_samples(v_min: float, inner_lo: float, inner_hi: float, v_max: float) -> Array[float]:
	var out: Array[float] = []
	var v := v_min
	var mid_lo := inner_lo - 24.0
	var mid_hi := inner_hi + 24.0
	while v < mid_lo:
		out.append(v)
		v += 32.0 if v < -250.0 else 16.0
	v = mid_lo
	while v < inner_lo:
		out.append(v)
		v += 5.5
	v = inner_lo
	while v < inner_hi:
		out.append(v)
		v += 2.2
	v = inner_hi
	while v < mid_hi:
		out.append(v)
		v += 5.5
	v = mid_hi
	while v <= v_max + 0.1:
		out.append(v)
		v += 32.0 if v >= 250.0 else 16.0
	return out

static func _make_river_mat(kit: Dictionary, base_river_mat: Material, deps: Dictionary) -> Material:
	if not (base_river_mat is ShaderMaterial):
		return base_river_mat
	var water_mat := (base_river_mat as ShaderMaterial).duplicate() as ShaderMaterial
	water_mat.set_shader_parameter("shallow_jade", Color(0.10, 0.54, 0.58, 1.0))
	water_mat.set_shader_parameter("mid_turquoise", Color(0.04, 0.36, 0.62, 1.0))
	water_mat.set_shader_parameter("deep_teal", Color(0.02, 0.18, 0.44, 1.0))
	water_mat.set_shader_parameter("deep_depth_m", 1.8)
	water_mat.set_shader_parameter("foam_depth_m", 0.20)
	water_mat.set_shader_parameter("sparkle_strength", 1.08)
	water_mat.set_shader_parameter("pier_wake_strength", 1.25)
	water_mat.set_shader_parameter("waterfall_wake_strength", 1.40)

	var wfs := _waterfall_entries(kit)
	if wfs.size() >= 1:
		var w0: Vector3 = wfs[0].pos + (wfs[0].fwd as Vector3) * 8.0
		water_mat.set_shader_parameter("waterfall_west_xz", Vector2(w0.x, w0.z))
	if wfs.size() >= 2:
		var w1: Vector3 = wfs[1].pos + (wfs[1].fwd as Vector3) * 8.0
		water_mat.set_shader_parameter("waterfall_east_xz", Vector2(w1.x, w1.z))

	var bd: Dictionary = kit.get("backdrop", {})
	var boat_cfg = bd.get("sailboat", {})
	if boat_cfg is Dictionary and not boat_cfg.is_empty():
		var bp := _parse_vec3(boat_cfg.get("pos", Vector3.ZERO))
		water_mat.set_shader_parameter("boat_wake_strength", 0.65)
		water_mat.set_shader_parameter("boat_a_xz", Vector2(bp.x, bp.z))

	if deps.has("bridge_pier_a_xz"):
		water_mat.set_shader_parameter("bridge_pier_a", deps["bridge_pier_a_xz"] as Vector2)
	if deps.has("bridge_pier_b_xz"):
		water_mat.set_shader_parameter("bridge_pier_b", deps["bridge_pier_b_xz"] as Vector2)
	water_mat.set_shader_parameter("bridge_shadow_half_w", 5.4)
	water_mat.set_shader_parameter("bridge_shadow_strength", 0.48)
	water_mat.set_shader_parameter("flow_dir", Vector2(0.91, 0.41))
	water_mat.set_shader_parameter("sun_direction", Vector3(0.55, 0.65, 0.52).normalized())
	return water_mat

static func _make_river_canyon_water_mi(kit: Dictionary, river_mat: Material) -> MeshInstance3D:
	var spine := _river_spine(kit)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var sub_pts: Array[Vector2] = []
	var sub_hw_n: Array[float] = []
	var sub_hw_s: Array[float] = []
	var bank_overlap := 9.0
	for i in range(spine.size() - 1):
		var a: Vector2 = spine[i].pt
		var b: Vector2 = spine[i + 1].pt
		var segs := 10
		for s in range(segs):
			var t := float(s) / float(segs)
			var pt := a.lerp(b, t)
			var harbor_t := smoothstep(-10.0, 8.0, pt.x) * (1.0 - smoothstep(46.0, 72.0, pt.x))
			var ov_n := lerpf(bank_overlap, 2.0, harbor_t)
			sub_pts.append(pt)
			sub_hw_n.append(lerpf(float(spine[i].hw_n), float(spine[i + 1].hw_n), t) + ov_n)
			sub_hw_s.append(lerpf(float(spine[i].hw_s), float(spine[i + 1].hw_s), t) + bank_overlap)
	if not spine.is_empty():
		var last := spine[spine.size() - 1]
		var lpt := last.pt as Vector2
		var harbor_t := smoothstep(-10.0, 8.0, lpt.x) * (1.0 - smoothstep(46.0, 72.0, lpt.x))
		sub_pts.append(lpt)
		sub_hw_n.append(float(last.hw_n) + lerpf(bank_overlap, 2.0, harbor_t))
		sub_hw_s.append(float(last.hw_s) + bank_overlap)

	var n_pts := sub_pts.size()
	var ns: Array[Vector2] = []
	ns.resize(n_pts)
	for i in range(n_pts):
		var d := Vector2.RIGHT
		if i == 0 and n_pts >= 2:
			d = (sub_pts[1] - sub_pts[0]).normalized()
		elif i == n_pts - 1 and n_pts >= 2:
			d = (sub_pts[n_pts - 1] - sub_pts[n_pts - 2]).normalized()
		elif n_pts >= 3:
			var d_prev := (sub_pts[i] - sub_pts[i - 1]).normalized()
			var d_next := (sub_pts[i + 1] - sub_pts[i]).normalized()
			d = (d_prev + d_next).normalized()
		ns[i] = Vector2(-d.y, d.x)

	var y := 0.0
	for i in range(n_pts - 1):
		var p0 := sub_pts[i]
		var p1 := sub_pts[i + 1]
		var n0 := ns[i]
		var n1 := ns[i + 1]
		var l0 := Vector3(p0.x - n0.x * sub_hw_n[i], y, p0.y - n0.y * sub_hw_n[i])
		var r0 := Vector3(p0.x + n0.x * sub_hw_s[i], y, p0.y + n0.y * sub_hw_s[i])
		var l1 := Vector3(p1.x - n1.x * sub_hw_n[i + 1], y, p1.y - n1.y * sub_hw_n[i + 1])
		var r1 := Vector3(p1.x + n1.x * sub_hw_s[i + 1], y, p1.y + n1.y * sub_hw_s[i + 1])
		_add_quad_st(st, l0, r0, r1, l1, 0.08)
	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.name = "RiverCanyonWater"
	mi.mesh = st.commit()
	mi.material_override = river_mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

static func _make_waterfall_cluster(wf_name: String, top_pos: Vector3, fwd_dir: Vector3, width: float, height: float, chute_mat: Material, foam_mat: Material) -> Node3D:
	var root_n := Node3D.new()
	root_n.name = wf_name
	var fwd := Vector3(fwd_dir.x, 0.0, fwd_dir.z).normalized()
	var right := Vector3.UP.cross(fwd).normalized()

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var chutes := [
		[-width * 0.36, width * 0.38, height * 0.97, 5.2, 0.0],
		[0.0, width * 0.58, height, 6.4, 0.0],
		[width * 0.36, width * 0.36, height * 0.95, 5.4, 0.0],
		[-width * 0.16, width * 0.40, height * 0.99, 6.9, 0.42],
		[width * 0.16, width * 0.38, height * 0.98, 6.8, 0.42],
		[-width * 0.24, width * 0.30, height * 0.64, 4.2, 1.65],
		[width * 0.24, width * 0.30, height * 0.62, 4.1, 1.65],
	]
	var segs := 14
	for ch in chutes:
		var lat := float(ch[0])
		var cw := float(ch[1])
		var ch_h := float(ch[2])
		var proj := float(ch[3])
		var fwd_off := float(ch[4])
		var origin := top_pos + right * lat + fwd * fwd_off
		var lip_w := cw * 0.42
		var la := origin - fwd * 2.8 + Vector3(0.0, 0.14, 0.0) - right * lip_w
		var lb := origin - fwd * 2.8 + Vector3(0.0, 0.14, 0.0) + right * lip_w
		var lc := origin + right * lip_w
		var ld := origin - right * lip_w
		var ln := (lc - la).cross(lb - la).normalized()
		for tri in [[la, lb, lc, Vector2(0.0, 0.0), Vector2(1.0, 0.0), Vector2(1.0, 0.04)], [la, lc, ld, Vector2(0.0, 0.0), Vector2(1.0, 0.04), Vector2(0.0, 0.04)]]:
			st.set_normal(ln)
			for k in 3:
				st.set_color(Color(1.0, 1.0, 0.0, 1.0))
				st.set_uv(tri[k + 3] as Vector2)
				st.add_vertex(tri[k] as Vector3)
		for i in range(segs):
			var t0 := float(i) / float(segs)
			var t1 := float(i + 1) / float(segs)
			var y0 := origin.y - t0 * ch_h
			var y1 := origin.y - t1 * ch_h
			var z0 := pow(t0, 1.30) * proj
			var z1 := pow(t1, 1.30) * proj
			var w0 := cw * (0.78 + 0.42 * t0) * 0.5
			var w1 := cw * (0.78 + 0.42 * t1) * 0.5
			var a := Vector3(origin.x, y0, origin.z) + fwd * z0 - right * w0
			var b := Vector3(origin.x, y0, origin.z) + fwd * z0 + right * w0
			var c := Vector3(origin.x, y1, origin.z) + fwd * z1 + right * w1
			var d := Vector3(origin.x, y1, origin.z) + fwd * z1 - right * w1
			var n := (c - a).cross(b - a).normalized()
			for tri in [[a, b, c, Vector2(0.0, t0), Vector2(1.0, t0), Vector2(1.0, t1)], [a, c, d, Vector2(0.0, t0), Vector2(1.0, t1), Vector2(0.0, t1)]]:
				st.set_normal(n)
				for k in 3:
					st.set_color(Color(1.0, 1.0, 0.0, 1.0))
					st.set_uv(tri[k + 3] as Vector2)
					st.add_vertex(tri[k] as Vector3)
	var wf_mi := MeshInstance3D.new()
	wf_mi.mesh = st.commit()
	wf_mi.material_override = chute_mat
	wf_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_n.add_child(wf_mi)

	var plunge_pos := Vector3(top_pos.x, 0.085, top_pos.z) + fwd * 7.6
	var foam_st := SurfaceTool.new()
	foam_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var foam_layers := [
		[Vector2(width * 3.30, width * 2.70), Vector3(0.0, 0.0, 0.0), 0.0],
		[Vector2(width * 2.35, width * 2.00), -fwd * 1.15 + Vector3(0.0, 0.075, 0.0), 0.35],
		[Vector2(width * 1.65, width * 1.45), -fwd * 1.65 + Vector3(0.0, 0.155, 0.0), -0.45],
	]
	var base_yaw := atan2(fwd.x, fwd.z)
	for fl in foam_layers:
		var sz: Vector2 = fl[0] as Vector2
		var f_center: Vector3 = plunge_pos + (fl[1] as Vector3)
		var f_basis := Basis(Vector3.UP, base_yaw + float(fl[2]))
		var fx := f_basis.x * (sz.x * 0.5)
		var fz := f_basis.z * (sz.y * 0.5)
		var fa := f_center - fx - fz
		var fb := f_center + fx - fz
		var fc := f_center + fx + fz
		var fd := f_center - fx + fz
		for tri in [[fa, fb, fc, Vector2(0.0, 0.0), Vector2(1.0, 0.0), Vector2(1.0, 1.0)], [fa, fc, fd, Vector2(0.0, 0.0), Vector2(1.0, 1.0), Vector2(0.0, 1.0)]]:
			foam_st.set_normal(Vector3.UP)
			for k in 3:
				foam_st.set_color(Color(1.0, 1.0, 1.0, 1.0))
				foam_st.set_uv(tri[k + 3] as Vector2)
				foam_st.add_vertex(tri[k] as Vector3)
	var foam_mi := MeshInstance3D.new()
	foam_mi.mesh = foam_st.commit()
	foam_mi.material_override = foam_mat
	foam_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_n.add_child(foam_mi)

	if chute_mat != null:
		var ring_st := SurfaceTool.new()
		ring_st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var r_center := plunge_pos - fwd * 1.35 + Vector3(0.0, 0.19, 0.0)
		var r_hw := width * 1.15
		var r_hd := width * 0.92
		var ra := r_center - right * r_hw - fwd * r_hd
		var rb := r_center + right * r_hw - fwd * r_hd
		var rc := r_center + right * r_hw + fwd * r_hd
		var rd := r_center - right * r_hw + fwd * r_hd
		for tri in [[ra, rb, rc, Vector2(0.0, 0.0), Vector2(1.0, 0.0), Vector2(1.0, 1.0)], [ra, rc, rd, Vector2(0.0, 0.0), Vector2(1.0, 1.0), Vector2(0.0, 1.0)]]:
			ring_st.set_normal(Vector3.UP)
			for k in 3:
				ring_st.set_color(Color(1.0, 1.0, 1.0, 1.0))
				ring_st.set_uv(tri[k + 3] as Vector2)
				ring_st.add_vertex(tri[k] as Vector3)
		var ring_mi := MeshInstance3D.new()
		ring_mi.mesh = ring_st.commit()
		ring_mi.material_override = chute_mat
		ring_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root_n.add_child(ring_mi)

	var mist_pmat := ParticleProcessMaterial.new()
	mist_pmat.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_RING
	mist_pmat.emission_ring_axis = Vector3.UP
	mist_pmat.emission_ring_height = 1.25
	mist_pmat.emission_ring_radius = width * 0.68
	mist_pmat.emission_ring_inner_radius = 0.25
	mist_pmat.direction = Vector3(fwd.x * 0.35, 1.0, fwd.z * 0.35).normalized()
	mist_pmat.spread = 48.0
	mist_pmat.initial_velocity_min = 1.15
	mist_pmat.initial_velocity_max = 2.75
	mist_pmat.gravity = Vector3(0.0, -0.50, 0.0)
	mist_pmat.scale_min = 1.65
	mist_pmat.scale_max = 3.60
	var mgrad := Gradient.new()
	mgrad.set_color(0, Color(0.97, 0.995, 1.0, 0.0))
	mgrad.add_point(0.24, Color(0.985, 0.998, 1.0, 0.76))
	mgrad.set_color(mgrad.get_point_count() - 1, Color(0.92, 0.98, 1.0, 0.0))
	var mgtex := GradientTexture1D.new()
	mgtex.gradient = mgrad
	mist_pmat.color_ramp = mgtex
	var mquad := QuadMesh.new()
	mquad.size = Vector2(1.0, 1.0)
	var mshd := Shader.new()
	mshd.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_never, unshaded, cull_disabled;
void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
	MODELVIEW_MATRIX = MODELVIEW_MATRIX * mat4(vec4(length(MODEL_MATRIX[0].xyz),0,0,0), vec4(0,length(MODEL_MATRIX[1].xyz),0,0), vec4(0,0,length(MODEL_MATRIX[2].xyz),0), vec4(0,0,0,1));
}
void fragment() {
	float d = length(UV - vec2(0.5)) * 2.0;
	float soft = pow(clamp(1.0 - d, 0.0, 1.0), 1.6);
	ALBEDO = COLOR.rgb;
	ALPHA = soft * COLOR.a;
}
"""
	var msmat := ShaderMaterial.new()
	msmat.shader = mshd
	mquad.material = msmat
	var mist_gp := GPUParticles3D.new()
	mist_gp.name = wf_name + "_Mist"
	mist_gp.position = plunge_pos - fwd * 0.65 + Vector3(0.0, 0.95, 0.0)
	mist_gp.rotation.y = atan2(fwd.x, fwd.z)
	mist_gp.amount = 112
	mist_gp.lifetime = 2.00
	mist_gp.preprocess = 2.00
	mist_gp.process_material = mist_pmat
	mist_gp.draw_pass_1 = mquad
	mist_gp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_n.add_child(mist_gp)
	return root_n

static func _spawn_waterfall_cliff(bd: Node3D, kit: Dictionary, node_name: String, pos: Vector3, fwd_dir: Vector3, scl: Vector3, cliff_mat: Material, scenes: Dictionary) -> void:
	var props: Dictionary = kit.get("props", {})
	var wf_cliff_path := str(props.get("cliff_waterfall", ""))
	var psc := _load_scene(wf_cliff_path, scenes)
	if psc == null:
		return
	var inst: Node3D = psc.instantiate()
	inst.name = node_name
	var fwd := Vector3(fwd_dir.x, 0.0, fwd_dir.z).normalized()
	inst.position = pos
	inst.rotation.y = atan2(fwd.x, fwd.z)
	inst.scale = scl
	var stack: Array[Node] = [inst]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null and cliff_mat != null:
				for si in range(mi.mesh.get_surface_count()):
					var sm := mi.mesh.surface_get_material(si)
					if sm != null and sm.resource_name == "mat_cliff_rock":
						mi.set_surface_override_material(si, cliff_mat)
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for ch in cur.get_children():
			stack.append(ch)
	bd.add_child(inst)

static func _add_scenic_curtain_wall_ring(
	bd: Node3D,
	kit: Dictionary,
	baked: Dictionary,
	mat_map: Dictionary,
	scenes: Dictionary,
	ashlar_mat: Material,
	coping_mat: Material,
	cel_shader: Shader = null,
	hero_cache: Dictionary = {}
) -> void:
	var bd_cfg: Dictionary = kit.get("backdrop", {})
	var wall_arcs: Array = bd_cfg.get("scenic_curtain_walls", [])
	if wall_arcs.is_empty():
		return
	var gk: Dictionary = kit.get("gate_kit", {})
	var cw_path := str(gk.get("curtain_wall", ""))
	var cw_mesh := _first_mesh_from_scene(cw_path, scenes)
	if cw_mesh == null:
		return
	_bind_mesh_materials_with_hero(cw_mesh, mat_map, cel_shader, hero_cache, cw_path)

	var cw_sz: Array = gk.get("curtain_wall_size", [10.0, 7.0, 1.6])
	var cw_len := maxf(float(gk.get("curtain_wall_len", cw_sz[0] if cw_sz.size() >= 1 else 10.0)), 0.1)
	var cw_h := maxf(float(cw_sz[1]) if cw_sz.size() >= 2 else 7.0, 0.1)
	var cw_d := maxf(float(cw_sz[2]) if cw_sz.size() >= 3 else 1.6, 0.1)
	var is_hero_cw := cw_path.contains("hero_curtain_wall")
	var cw_y_sc := 7.0 / cw_h
	var cw_z_sc := (1.85 / cw_d) if is_hero_cw else 1.0

	var tower_path := str(gk.get("tower", ""))
	var is_hero_tower := tower_path.contains("hero_bastion_tower")
	var tower_mesh: Mesh = null
	if is_hero_tower:
		tower_mesh = _first_mesh_from_scene(tower_path, scenes)
		if tower_mesh != null:
			_bind_mesh_materials_with_hero(tower_mesh, mat_map, cel_shader, hero_cache, tower_path)

	var wall_centers_xz: Array[Vector2] = []
	for s in baked.get("solids", []):
		if str(s.get("kind", "")) == "mass":
			var spid := str(s.get("plan_id", ""))
			if spid.begins_with("Wall_") or spid.begins_with("Gate_"):
				var top: Array = s.get("top", [])
				for p in top:
					wall_centers_xz.append(Vector2(float(p[0]), float(p[2])))

	var xfs: Array[Transform3D] = []
	var seg_ends: Array[Dictionary] = []
	var raw_vertices: Array[Vector3] = []
	var skirt_boxes: Array[Dictionary] = []
	var bastion_ashlar: Array[Dictionary] = []
	var bastion_coping: Array[Dictionary] = []

	for seg in wall_arcs:
		var a := Vector3.ZERO
		var b := Vector3.ZERO
		if seg is Array and seg.size() >= 2:
			a = _parse_vec3(seg[0])
			b = _parse_vec3(seg[1])
		elif seg is Dictionary:
			if seg.has("a") and seg.has("b"):
				a = _parse_vec3(seg["a"])
				b = _parse_vec3(seg["b"])
			elif seg.has("pos"):
				var pos := _parse_vec3(seg["pos"])
				var yaw := deg_to_rad(float(seg.get("yaw_deg", 0.0)))
				var half_l := float(seg.get("length", cw_len)) * 0.5
				var dir := Vector3(cos(yaw), 0.0, sin(yaw))
				a = pos - dir * half_l
				b = pos + dir * half_l
		var d := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var w := d.length()
		if w < 0.2:
			continue
		var bx := d / w
		var bz := bx.cross(Vector3.UP).normalized()
		raw_vertices.append(a)
		raw_vertices.append(b)
		var n_sub := maxi(1, roundi(w / cw_len)) if (is_hero_cw and w > cw_len * 1.25) else 1
		for si in range(n_sub):
			var t0 := float(si) / float(n_sub)
			var t1 := float(si + 1) / float(n_sub)
			var sa := a.lerp(b, t0)
			var sb := a.lerp(b, t1)
			var smid := (sa + sb) * 0.5
			var sw := Vector3(sb.x - sa.x, 0.0, sb.z - sa.z).length()
			var basis := Basis(bx * ((sw + 0.5) / cw_len), Vector3.UP * cw_y_sc, bz * cw_z_sc)
			xfs.append(Transform3D(basis, smid))
			var vh_a := valley_height(sa.x, sa.z, kit, baked)
			var vh_mid := valley_height(smid.x, smid.z, kit, baked)
			var vh_b := valley_height(sb.x, sb.z, kit, baked)
			var skirt_bot := minf(minf(vh_a, minf(vh_mid, vh_b)), minf(sa.y, sb.y)) - 4.5
			var skirt_top := smid.y + 0.35
			var skirt_h := maxf(skirt_top - skirt_bot, 4.8)
			skirt_boxes.append({
				"size": Vector3(sw + 0.65, skirt_h, 1.95 if is_hero_cw else 1.75),
				"tf": Transform3D(Basis(bx, Vector3.UP, bz), Vector3(smid.x, skirt_top - skirt_h * 0.5, smid.z)),
			})
		seg_ends.append({"pos": a, "dir": bx})
		seg_ends.append({"pos": b, "dir": bx})

	if tower_mesh != null:
		var unique_pts: Array[Vector3] = []
		for rv in raw_vertices:
			var rv2 := Vector2(rv.x, rv.z)
			var dup := false
			for uv in unique_pts:
				if rv2.distance_to(Vector2(uv.x, uv.z)) < 3.0:
					dup = true
					break
			if not dup:
				unique_pts.append(rv)
		var bastion_xfs: Array[Transform3D] = []
		var b_sc := 0.84
		for ep in unique_pts:
			var vh_ep := valley_height(ep.x, ep.z, kit, baked)
			var tower_y := ep.y - 0.15
			var out_v := Vector3(ep.x, 0.0, ep.z - 5.0)
			var out_dir := out_v.normalized() if out_v.length_squared() > 1e-4 else Vector3.FORWARD
			var bbz := -out_dir
			var bbx := Vector3.UP.cross(bbz).normalized()
			bastion_xfs.append(Transform3D(Basis(bbx * b_sc, Vector3.UP * b_sc, bbz * b_sc), Vector3(ep.x, tower_y, ep.z)))
			var plinth_bot := minf(vh_ep, tower_y) - 4.5
			var plinth_top := tower_y + 0.04
			var plinth_h := maxf(plinth_top - plinth_bot, 4.5)
			bastion_ashlar.append({
				"size": Vector3(6.0, plinth_h, 6.0),
				"tf": Transform3D(Basis(bbx, Vector3.UP, bbz), Vector3(ep.x, plinth_top - plinth_h * 0.5, ep.z)),
			})
		if not bastion_xfs.is_empty():
			bd.add_child(_make_multimesh(tower_mesh, bastion_xfs, "ScenicCurtainBastionsMM", false))
	else:
		for i in range(seg_ends.size()):
			var ep: Vector3 = seg_ends[i].pos as Vector3
			var ep2 := Vector2(ep.x, ep.z)
			var connected := false
			for j in range(seg_ends.size()):
				if i == j:
					continue
				var other: Vector3 = seg_ends[j].pos as Vector3
				if ep2.distance_to(Vector2(other.x, other.z)) < 1.8:
					connected = true
					break
			if not connected:
				for wc in wall_centers_xz:
					if ep2.distance_to(wc) < 3.4:
						connected = true
						break
			if not connected:
				var edir: Vector3 = seg_ends[i].dir as Vector3
				var eperp := edir.cross(Vector3.UP).normalized()
				var eb := Basis(edir, Vector3.UP, eperp)
				var vh_ep := valley_height(ep.x, ep.z, kit, baked)
				var b_bot := minf(vh_ep, ep.y) - 5.2
				var b_top := ep.y + 9.2
				var b_h := maxf(b_top - b_bot, 10.0)
				bastion_ashlar.append({"size": Vector3(3.4, b_h, 3.4), "tf": Transform3D(eb, Vector3(ep.x, b_top - b_h * 0.5, ep.z))})
				bastion_coping.append({"size": Vector3(3.95, 0.36, 3.95), "tf": Transform3D(eb, Vector3(ep.x, b_top + 0.14, ep.z))})
				bastion_ashlar.append({"size": Vector3(3.55, 0.72, 3.55), "tf": Transform3D(eb, Vector3(ep.x, b_top + 0.68, ep.z))})
				bastion_coping.append({"size": Vector3(3.75, 0.20, 3.75), "tf": Transform3D(eb, Vector3(ep.x, b_top + 1.12, ep.z))})

	if not xfs.is_empty():
		bd.add_child(_make_multimesh(cw_mesh, xfs, "ScenicCurtainWallRingMM", false))
	skirt_boxes.append_array(bastion_ashlar)
	if not skirt_boxes.is_empty() and ashlar_mat != null:
		var sk_mi := _make_merged_boxes_mi(skirt_boxes, ashlar_mat, 0.34)
		sk_mi.name = "ScenicCurtainAshlar"
		sk_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(sk_mi)
	if not bastion_coping.is_empty() and coping_mat != null:
		var bc_mi := _make_merged_boxes_mi(bastion_coping, coping_mat, 0.46)
		bc_mi.name = "ScenicCurtainBastionCoping"
		bc_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(bc_mi)

static func _add_sanctuary_flanking_wings(
	bd: Node3D,
	kit: Dictionary,
	baked: Dictionary,
	mat_map: Dictionary,
	scenes: Dictionary,
	cel_shader: Shader = null,
	hero_cache: Dictionary = {}
) -> void:
	var gk: Dictionary = kit.get("gate_kit", {})
	var cw_path := str(gk.get("curtain_wall", ""))
	if cw_path == "":
		return
	var cw_mesh := _first_mesh_from_scene(cw_path, scenes)
	if cw_mesh == null:
		return
	_bind_mesh_materials_with_hero(cw_mesh, mat_map, cel_shader, hero_cache, cw_path)

	var sanc_top: Array = []
	var court_center := Vector2(17.65, -43.67)
	var terrace_y := 12.4
	for s in baked.get("solids", []):
		var spid := str(s.get("plan_id", ""))
		var skind := str(s.get("kind", ""))
		if spid == "Lot_Sanctuary_Cathedral" and skind == "mass":
			sanc_top = s.get("top", [])
		elif spid == "sanctuary_court" and skind == "walk":
			var ct: Array = s.get("top", [])
			if ct.size() >= 3:
				terrace_y = float(ct[0][1])
				var cx_s := 0.0
				var cz_s := 0.0
				for p in ct:
					cx_s += float(p[0])
					cz_s += float(p[2])
				court_center = Vector2(cx_s / float(ct.size()), cz_s / float(ct.size()))
	if sanc_top.size() != 4:
		return

	var sc := Vector2.ZERO
	for p in sanc_top:
		sc += Vector2(float(p[0]), float(p[2]))
	sc /= 4.0

	var best_mid := sc
	var best_d := INF
	for i in range(4):
		var pa := Vector2(float(sanc_top[i][0]), float(sanc_top[i][2]))
		var pb := Vector2(float(sanc_top[(i + 1) % 4][0]), float(sanc_top[(i + 1) % 4][2]))
		var mid := (pa + pb) * 0.5
		var dist := mid.distance_to(court_center)
		if dist < best_d:
			best_d = dist
			best_mid = mid

	var front2 := (best_mid - sc).normalized()
	var front_dir := Vector3(front2.x, 0.0, front2.y)
	var right_dir := Vector3.UP.cross(front_dir).normalized()
	var wing_bz := -front_dir
	var wing_bx := Vector3.UP.cross(wing_bz).normalized()

	var cw_sz: Array = gk.get("curtain_wall_size", [10.0, 7.5, 2.4])
	var cw_len := maxf(float(gk.get("curtain_wall_len", cw_sz[0] if cw_sz.size() >= 1 else 10.0)), 0.1)
	var cw_h := maxf(float(cw_sz[1]) if cw_sz.size() >= 2 else 7.5, 0.1)
	var cw_d := maxf(float(cw_sz[2]) if cw_sz.size() >= 3 else 2.4, 0.1)

	var wing_basis := Basis(
		wing_bx * (4.4 / cw_len),
		Vector3.UP * (8.4 / cw_h),
		wing_bz * (1.72 / cw_d)
	)
	var wing_y := terrace_y - 0.15
	var center_pos := Vector3(sc.x, wing_y, sc.y) + front_dir * 2.2
	var wing_xfs: Array[Transform3D] = [
		Transform3D(wing_basis, center_pos - right_dir * 7.70),
		Transform3D(wing_basis, center_pos + right_dir * 7.70),
	]
	bd.add_child(_make_multimesh(cw_mesh, wing_xfs, "SanctuaryFlankingWingsMM", false))

static func _add_terrace_retaining_tiers(bd: Node3D, kit: Dictionary, ashlar_mat: Material, coping_mat: Material) -> void:
	var tiers: Array = kit.get("backdrop", {}).get("terrace_retaining_tiers", [])
	if tiers.is_empty():
		return
	var ashlar_boxes: Array[Dictionary] = []
	var coping_boxes: Array[Dictionary] = []
	for item in tiers:
		if not (item is Dictionary):
			continue
		var tier: Dictionary = item
		var y_bot := float(tier.get("y_bot", 4.4))
		var y_top := float(tier.get("y_top", 8.4))
		var wall_h := maxf(y_top - y_bot, 0.4)
		var par_h := float(tier.get("parapet_h", 0.8))
		var pts: Array = tier.get("pts", [])
		if pts.size() < 2:
			continue
		for i in range(pts.size() - 1):
			var a2 := _parse_vec2(pts[i])
			var b2 := _parse_vec2(pts[i + 1])
			var seg := b2 - a2
			var slen := seg.length()
			if slen < 0.2:
				continue
			var bx := Vector3(seg.x / slen, 0.0, seg.y / slen)
			var bz := bx.cross(Vector3.UP).normalized()
			var b := Basis(bx, Vector3.UP, bz)
			var mid2 := (a2 + b2) * 0.5
			ashlar_boxes.append({"size": Vector3(slen + 0.35, wall_h, 1.35), "tf": Transform3D(b, Vector3(mid2.x, y_bot + wall_h * 0.5, mid2.y))})
			coping_boxes.append({"size": Vector3(slen + 0.48, 0.20, 1.66), "tf": Transform3D(b, Vector3(mid2.x, y_top + 0.04, mid2.y))})
			coping_boxes.append({"size": Vector3(slen + 0.36, 0.15, 0.58), "tf": Transform3D(b, Vector3(mid2.x, y_top + par_h + 0.08, mid2.y))})
	if not ashlar_boxes.is_empty():
		var a_mi := _make_merged_boxes_mi(ashlar_boxes, ashlar_mat, 0.38)
		a_mi.name = "BackdropTerraceAshlar"
		a_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(a_mi)
	if not coping_boxes.is_empty():
		var c_mi := _make_merged_boxes_mi(coping_boxes, coping_mat, 0.48)
		c_mi.name = "BackdropTerraceCoping"
		c_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(c_mi)

static func _add_outer_gate_causeway(
	bd: Node3D,
	kit: Dictionary,
	baked: Dictionary,
	causeway_name: String,
	origin: Vector3,
	dir_xz: Vector2,
	length_m: float,
	segs: int,
	deck_w: float,
	target_end_extra: float,
	deck_mat: Material,
	ashlar_mat: Material,
	coping_mat: Material
) -> void:
	var dir3 := Vector3(dir_xz.x, 0.0, dir_xz.y).normalized()
	var right3 := Vector3.UP.cross(dir3).normalized()
	var end_xz := origin + dir3 * length_m
	var end_y := maxf(origin.y - 0.6, valley_height(end_xz.x, end_xz.z, kit, baked) + target_end_extra)
	var half_w := deck_w * 0.5
	var deck_st := SurfaceTool.new()
	deck_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var curb_st := SurfaceTool.new()
	curb_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var skirt_st := SurfaceTool.new()
	skirt_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n_steps := maxi(segs, 1)
	var pts_c: Array[Vector3] = []
	var bots_y: Array[float] = []
	for i in range(n_steps + 1):
		var t := float(i) / float(n_steps)
		var yi := lerpf(origin.y, end_y, t * 0.72 + smoothstep(0.0, 1.0, t) * 0.28)
		var p := Vector3(origin.x, yi, origin.z) + dir3 * (t * length_m)
		pts_c.append(p)
		var g_y := minf(valley_height(p.x, p.z, kit, baked), yi - 1.2)
		bots_y.append(minf(g_y - 5.0, -3.5))

	for i in range(n_steps):
		var p0 := pts_c[i]
		var p1 := pts_c[i + 1]
		var l0 := p0 - right3 * half_w
		var r0 := p0 + right3 * half_w
		var l1 := p1 - right3 * half_w
		var r1 := p1 + right3 * half_w
		_add_quad_st(deck_st, l0, r0, r1, l1, 0.28)

		var sl0 := p0 - right3 * (half_w + 0.45) - Vector3(0.0, 0.02, 0.0)
		var sr0 := p0 + right3 * (half_w + 0.45) - Vector3(0.0, 0.02, 0.0)
		var sl1 := p1 - right3 * (half_w + 0.45) - Vector3(0.0, 0.02, 0.0)
		var sr1 := p1 + right3 * (half_w + 0.45) - Vector3(0.0, 0.02, 0.0)
		var bl0 := Vector3(sl0.x, bots_y[i], sl0.z)
		var br0 := Vector3(sr0.x, bots_y[i], sr0.z)
		var bl1 := Vector3(sl1.x, bots_y[i + 1], sl1.z)
		var br1 := Vector3(sr1.x, bots_y[i + 1], sr1.z)
		_add_quad_st(skirt_st, sl0, sl1, bl1, bl0, 0.36)
		_add_quad_st(skirt_st, sr1, sr0, br0, br1, 0.36)
		if i == n_steps - 1:
			_add_quad_st(skirt_st, sl1, sr1, br1, bl1, 0.36)

		for side: float in [-1.0, 1.0]:
			var in_x := side * (half_w - 0.02)
			var mid_in_x := side * (half_w + 0.08)
			var mid_out_x := side * (half_w + 0.46)
			var out_x := side * (half_w + 0.56)
			var a_in := p0 + right3 * in_x + Vector3(0.0, -0.06, 0.0)
			var b_in := p1 + right3 * in_x + Vector3(0.0, -0.06, 0.0)
			var a_ti := p0 + right3 * mid_in_x + Vector3(0.0, 0.32, 0.0)
			var b_ti := p1 + right3 * mid_in_x + Vector3(0.0, 0.32, 0.0)
			var a_to := p0 + right3 * mid_out_x + Vector3(0.0, 0.32, 0.0)
			var b_to := p1 + right3 * mid_out_x + Vector3(0.0, 0.32, 0.0)
			var a_out := p0 + right3 * out_x + Vector3(0.0, -0.06, 0.0)
			var b_out := p1 + right3 * out_x + Vector3(0.0, -0.06, 0.0)
			if side > 0.0:
				_add_quad_st(curb_st, a_in, b_in, b_ti, a_ti, 0.45)
				_add_quad_st(curb_st, a_ti, b_ti, b_to, a_to, 0.45)
				_add_quad_st(curb_st, a_to, b_to, b_out, a_out, 0.45)
			else:
				_add_quad_st(curb_st, b_in, a_in, a_ti, b_ti, 0.45)
				_add_quad_st(curb_st, b_ti, a_ti, a_to, b_to, 0.45)
				_add_quad_st(curb_st, b_to, a_to, a_out, b_out, 0.45)

	deck_st.generate_tangents()
	var deck_mi := MeshInstance3D.new()
	deck_mi.name = causeway_name + "_Deck"
	deck_mi.mesh = deck_st.commit()
	deck_mi.material_override = deck_mat
	deck_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bd.add_child(deck_mi)
	if ashlar_mat != null:
		skirt_st.generate_tangents()
		var a_mi := MeshInstance3D.new()
		a_mi.name = causeway_name + "_Ashlar"
		a_mi.mesh = skirt_st.commit()
		a_mi.material_override = ashlar_mat
		a_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(a_mi)
	if coping_mat != null:
		var flat_b := Basis(right3, Vector3.UP, dir3)
		var pier_boxes: Array[Dictionary] = []
		for end_idx: int in [0, n_steps]:
			var ep := pts_c[end_idx]
			for side: float in [-1.0, 1.0]:
				pier_boxes.append({
					"size": Vector3(0.76, 0.66, 0.76),
					"tf": Transform3D(flat_b, ep + right3 * (side * (half_w + 0.28)) + Vector3(0.0, 0.24, 0.0)),
				})
		curb_st.generate_tangents()
		var c_mi := MeshInstance3D.new()
		c_mi.name = causeway_name + "_Coping"
		c_mi.mesh = curb_st.commit()
		c_mi.material_override = coping_mat
		c_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(c_mi)
		var p_mi := _make_merged_boxes_mi(pier_boxes, coping_mat, 0.45)
		p_mi.name = causeway_name + "_Piers"
		p_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(p_mi)

static func _add_outer_gate_causeways(bd: Node3D, kit: Dictionary, baked: Dictionary, mats: Dictionary, ashlar_mat: Material, coping_mat: Material) -> void:
	var base_road = mats.get("road_cobble", ashlar_mat)
	var deck_mat: Material = base_road
	if base_road is ShaderMaterial:
		var rsm := (base_road as ShaderMaterial).duplicate() as ShaderMaterial
		rsm.set_shader_parameter("albedo_tint", Color(0.80, 0.74, 0.65, 1.0))
		deck_mat = rsm
	var curb_mat: Material = coping_mat if coping_mat != null else ashlar_mat
	_add_outer_gate_causeway(
		bd, kit, baked,
		"SouthOuterCauseway",
		Vector3(-41.95, 3.16, 93.80),
		Vector2(-0.409, 0.913),
		22.0, 8, 6.8, -0.15,
		deck_mat, ashlar_mat, curb_mat
	)
	_add_outer_gate_causeway(
		bd, kit, baked,
		"EastHighwayCauseway",
		Vector3(70.60, 5.16, 4.93),
		Vector2(0.998, 0.070),
		30.0, 10, 6.8, -0.15,
		deck_mat, ashlar_mat, curb_mat
	)
	_add_outer_gate_causeway(
		bd, kit, baked,
		"WestBridgeCauseway",
		Vector3(-99.10, 5.17, 8.20),
		Vector2(-1.0, 0.0),
		20.0, 8, 7.4, -0.15,
		deck_mat, ashlar_mat, curb_mat
	)

static func _add_outer_exit_barriers(bd: Node3D, baked: Dictionary, mats: Dictionary) -> void:
	var oak_mat: Material = mats.get("oak_timber", mats.get("ashlar", null))
	var iron_mat: Material = mats.get("wrought_iron", mats.get("stone_coping", null))
	if oak_mat == null or iron_mat == null:
		return

	var walk_y_by_id: Dictionary = {}
	var walk_center_by_id: Dictionary = {}
	var lintel_bot_by_id: Dictionary = {}
	for s in baked.get("solids", []):
		var sk := str(s.get("kind", ""))
		var spid := str(s.get("plan_id", ""))
		var stop: Array = s.get("top", [])
		if sk == "walk" and not stop.is_empty():
			walk_y_by_id[spid] = float(stop[0][1])
			var wx := 0.0
			var wz := 0.0
			for p in stop:
				wx += float(p[0])
				wz += float(p[2])
			walk_center_by_id[spid] = Vector2(wx / float(stop.size()), wz / float(stop.size()))
		elif sk == "mass" and str(s.get("id", "")).contains("__lintel"):
			lintel_bot_by_id[spid] = float(s.get("bottom_y", 7.7 if spid == "Gate_South_Outer" else 9.7))

	var oak_boxes: Array[Dictionary] = []
	var iron_boxes: Array[Dictionary] = []
	var seen_gates: Dictionary = {}

	for s in baked.get("solids", []):
		if str(s.get("kind", "")) != "barrier":
			continue
		var pid := str(s.get("plan_id", ""))
		var top: Array = s.get("top", [])
		if top.size() < 4:
			continue

		if (pid == "Gate_South_Outer" or pid == "Gate_East_Highway") and not seen_gates.has(pid):
			var best_len := 0.0
			var best_a := Vector3.ZERO
			var best_b := Vector3.ZERO
			for i in range(top.size()):
				var pa := _parse_vec3(top[i])
				var pb := _parse_vec3(top[(i + 1) % top.size()])
				var l := Vector2(pb.x - pa.x, pb.z - pa.z).length()
				if l > best_len:
					best_len = l
					best_a = pa
					best_b = pb
			if best_len < 4.0:
				continue
			seen_gates[pid] = true
			var cx := 0.0
			var cz := 0.0
			for p in top:
				cx += float(p[0])
				cz += float(p[2])
			cx /= float(top.size())
			cz /= float(top.size())
			var gate_center: Vector2 = walk_center_by_id.get(pid, Vector2(cx, cz))
			var floor_y := float(walk_y_by_id.get(pid, 3.2 if pid == "Gate_South_Outer" else 5.2))
			var lintel_bot_y := float(lintel_bot_by_id.get(pid, floor_y + 4.50))
			var arch_crown_h := maxf(lintel_bot_y - floor_y, 3.60)
			var along := Vector3(best_b.x - best_a.x, 0.0, best_b.z - best_a.z).normalized()
			var fwd := Vector3.UP.cross(along).normalized()
			var b := Basis(along, Vector3.UP, fwd)
			var gate_w := minf(best_len - 1.2, 6.7)
			var half_w := gate_w * 0.5
			var post_h := arch_crown_h - 0.94
			var origin := Vector3(gate_center.x, floor_y, gate_center.y)

			for side: float in [-1.0, 1.0]:
				oak_boxes.append({"size": Vector3(0.28, post_h, 0.28), "tf": Transform3D(b, origin + along * (side * (half_w - 0.14)) + Vector3(0.0, post_h * 0.5, 0.0))})
				iron_boxes.append({"size": Vector3(0.32, 0.14, 0.32), "tf": Transform3D(b, origin + along * (side * (half_w - 0.14)) + Vector3(0.0, 0.10, 0.0))})
				iron_boxes.append({"size": Vector3(0.32, 0.14, 0.32), "tf": Transform3D(b, origin + along * (side * (half_w - 0.14)) + Vector3(0.0, post_h - 0.08, 0.0))})
			for rail_y: float in [0.92, 2.10, 3.24]:
				oak_boxes.append({"size": Vector3(gate_w, 0.18, 0.22), "tf": Transform3D(b, origin + Vector3(0.0, rail_y, 0.0))})
			for bar_y: float in [0.54, 2.72, 3.44]:
				iron_boxes.append({"size": Vector3(gate_w - 0.24, 0.07, 0.14), "tf": Transform3D(b, origin + Vector3(0.0, bar_y, 0.0))})
			var n_spears := 13
			for si in range(n_spears):
				var frac := (float(si) / float(n_spears - 1)) * 2.0 - 1.0
				var sx := frac * (half_w - 0.38)
				var spear_bot := 0.16
				var spear_top := (arch_crown_h - 0.12) - 0.72 * (frac * frac)
				var spear_h := maxf(spear_top - spear_bot, 2.8)
				iron_boxes.append({"size": Vector3(0.08, spear_h, 0.08), "tf": Transform3D(b, origin + along * sx + Vector3(0.0, spear_bot + spear_h * 0.5, 0.0))})
				iron_boxes.append({"size": Vector3(0.11, 0.14, 0.11), "tf": Transform3D(b, origin + along * sx + Vector3(0.0, spear_bot, 0.0))})

		elif pid == "ground" and not seen_gates.has("WestBridgeCauseway"):
			var min_x := INF
			var max_x := -INF
			var min_z := INF
			var max_z := -INF
			for p in top:
				min_x = minf(min_x, float(p[0]))
				max_x = maxf(max_x, float(p[0]))
				min_z = minf(min_z, float(p[2]))
				max_z = maxf(max_z, float(p[2]))
			if max_x <= -100.0 and min_x >= -120.0 and min_z <= 8.20 and max_z >= 8.20 and (max_z - min_z) >= 4.0:
				seen_gates["WestBridgeCauseway"] = true
				var along := Vector3(0.0, 0.0, 1.0)
				var fwd := Vector3(-1.0, 0.0, 0.0)
				var b := Basis(along, Vector3.UP, fwd)
				var origin := Vector3(max_x, 5.17, 8.20)
				var road_w := 7.0
				for px: float in [-3.30, 0.0, 3.30]:
					oak_boxes.append({"size": Vector3(0.26, 1.56, 0.26), "tf": Transform3D(b, origin + along * px + Vector3(0.0, 0.78, 0.0))})
					iron_boxes.append({"size": Vector3(0.32, 0.10, 0.32), "tf": Transform3D(b, origin + along * px + Vector3(0.0, 1.58, 0.0))})
					oak_boxes.append({"size": Vector3(0.20, 0.14, 0.96), "tf": Transform3D(b, origin + along * px + Vector3(0.0, 0.07, 0.0))})
					for dir_s: float in [-1.0, 1.0]:
						var brace_b := b * Basis(Vector3.RIGHT, dir_s * 0.52)
						oak_boxes.append({"size": Vector3(0.14, 0.78, 0.14), "tf": Transform3D(brace_b, origin + along * px + fwd * (dir_s * 0.22) + Vector3(0.0, 0.42, 0.0))})
				for beam_y: float in [0.68, 1.24]:
					oak_boxes.append({"size": Vector3(road_w, 0.20, 0.20), "tf": Transform3D(b, origin + Vector3(0.0, beam_y, 0.0))})
					for bx_off: float in [-2.4, -1.2, 0.0, 1.2, 2.4]:
						iron_boxes.append({"size": Vector3(0.10, 0.24, 0.24), "tf": Transform3D(b, origin + along * bx_off + Vector3(0.0, beam_y, 0.0))})

	if oak_boxes.is_empty() and iron_boxes.is_empty():
		return
	var root := Node3D.new()
	root.name = "OuterExitBarriers"
	if not oak_boxes.is_empty():
		var omi := _make_merged_boxes_mi(oak_boxes, oak_mat, 0.55)
		omi.name = "OuterExitBarriersOak"
		omi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(omi)
	if not iron_boxes.is_empty():
		var imi := _make_merged_boxes_mi(iron_boxes, iron_mat, 0.85)
		imi.name = "OuterExitBarriersIron"
		imi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(imi)
	bd.add_child(root)

static func _is_cliff_blocked(xz: Vector2, cliff_avoid: Array[Dictionary]) -> bool:
	for ca in cliff_avoid:
		var cpos: Vector2 = ca.xz as Vector2
		var crad: float = maxf(float(ca.r), 5.5)
		if xz.distance_to(cpos) < crad:
			return true
	return false

static func _add_hillside_wildflowers(bd: Node3D, kit: Dictionary, baked: Dictionary, cliff_avoid: Array[Dictionary]) -> void:
	var grass_shd_path := str(kit.get("shaders", {}).get("genshin_grass", ""))
	if grass_shd_path == "":
		return
	var grass_shd := load(grass_shd_path) as Shader
	if grass_shd == null:
		return
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rng := RandomNumberGenerator.new()
	rng.seed = 44771
	for s in range(3):
		var ang := float(s) * (TAU / 3.0) + (rng.randf() - 0.5) * 0.6
		var r_off := 0.05 + rng.randf() * 0.14
		var bx := cos(ang) * r_off
		var bz := sin(ang) * r_off
		var fx := cos(ang)
		var fz := sin(ang)
		var rx := -sin(ang)
		var rz := cos(ang)
		var h := 0.24 + rng.randf() * 0.11
		var lean := 0.06 + rng.randf() * 0.06
		var top_pt := Vector3(bx + fx * lean, h, bz + fz * lean)
		var base_pt := Vector3(bx, 0.0, bz)
		var rv := Vector3(rx, 0.0, rz)
		var sw := 0.014
		st.set_normal(Vector3.UP)
		st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(base_pt - rv * sw)
		st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(base_pt + rv * sw)
		st.set_uv(Vector2(0.0, 0.65)); st.add_vertex(top_pt + rv * sw * 0.75)
		st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(base_pt - rv * sw)
		st.set_uv(Vector2(0.0, 0.65)); st.add_vertex(top_pt + rv * sw * 0.75)
		st.set_uv(Vector2(0.0, 0.65)); st.add_vertex(top_pt - rv * sw * 0.75)
		var head_up := (Vector3.UP + Vector3(fx, 0.0, fz) * 0.30).normalized()
		var head_r := head_up.cross(Vector3(-fz, 0.0, fx)).normalized()
		var head_f := head_r.cross(head_up).normalized()
		var petal_r := 0.075 + rng.randf() * 0.022
		for pi in range(5):
			var pa := float(pi) * (TAU / 5.0) + ang
			var pd := head_r * cos(pa) + head_f * sin(pa)
			var pt := head_r * (-sin(pa)) + head_f * cos(pa)
			var p_c := top_pt + head_up * 0.008
			var p_l := top_pt + pd * (petal_r * 0.56) + pt * (petal_r * 0.38) + head_up * 0.014
			var p_r := top_pt + pd * (petal_r * 0.56) - pt * (petal_r * 0.38) + head_up * 0.014
			var p_t := top_pt + pd * petal_r + head_up * 0.006
			st.set_normal(head_up)
			st.set_uv(Vector2(0.0, 0.88)); st.add_vertex(p_c)
			st.set_uv(Vector2(0.6, 0.92)); st.add_vertex(p_l)
			st.set_uv(Vector2(1.0, 0.98)); st.add_vertex(p_t)
			st.set_uv(Vector2(0.0, 0.88)); st.add_vertex(p_c)
			st.set_uv(Vector2(1.0, 0.98)); st.add_vertex(p_t)
			st.set_uv(Vector2(0.6, 0.92)); st.add_vertex(p_r)
	var flower_mesh := st.commit()
	var mat := ShaderMaterial.new()
	mat.shader = grass_shd
	mat.set_shader_parameter("is_flower", true)
	mat.set_shader_parameter("grass_deep_olive", Color(0.34, 0.55, 0.25, 1.0))
	mat.set_shader_parameter("grass_mid_olive", Color(0.49, 0.67, 0.30, 1.0))
	mat.set_shader_parameter("grass_sunlit_olive", Color(0.60, 0.74, 0.36, 1.0))
	mat.set_shader_parameter("grass_tip_gold", Color(0.67, 0.78, 0.42, 1.0))
	mat.set_shader_parameter("grass_crest_glow", Color(0.71, 0.81, 0.46, 1.0))
	mat.set_shader_parameter("fade_start", 150.0)
	mat.set_shader_parameter("fade_end", 310.0)
	mat.set_shader_parameter("actor_bend_strength", 0.0)
	flower_mesh.surface_set_material(0, mat)

	var pal: Array[Color] = [
		Color(0.99, 0.97, 0.89),
		Color(0.99, 0.85, 0.30),
		Color(0.97, 0.76, 0.86),
		Color(0.84, 0.84, 0.99),
		Color(0.98, 0.68, 0.46),
	]
	var xfs: Array[Transform3D] = []
	var cols: Array[Color] = []
	var gx := -216.0
	while gx <= 216.0:
		var gz := -205.0
		while gz <= 170.0:
			var xz := Vector2(gx, gz)
			var is_outer := interior_mask(gx, gz, kit, baked) <= 0.05 and _sample_baked_ground_y(baked, gx, gz) == null
			if is_outer and not _is_cliff_blocked(xz, cliff_avoid):
				var rc := river_channel_info(gx, gz, kit)
				if rc.x >= rc.y * 1.15:
					var vy := valley_height(gx, gz, kit, baked)
					if vy >= 2.6 and vy <= 92.0:
						var grad := Vector2(
							valley_height(gx + 1.5, gz, kit, baked) - valley_height(gx - 1.5, gz, kit, baked),
							valley_height(gx, gz + 1.5, kit, baked) - valley_height(gx, gz - 1.5, kit, baked)
						).length() / 3.0
						var pocket := sin(gx * 0.052 + 0.8) * cos(gz * 0.048 - 0.5) + 0.35 * sin(gx * 0.11 - gz * 0.09)
						if grad <= 0.55 and pocket > 0.36:
							var dcol := pal[absi(roundi(gx * 0.1) + roundi(gz * 0.1)) % pal.size()]
							for ci in range(5):
								var fa := rng.randf() * TAU
								var fr := 0.35 + rng.randf() * 2.40
								var fx := gx + cos(fa) * fr
								var fz := gz + sin(fa) * fr
								var fy := valley_height(fx, fz, kit, baked) - 0.05
								if fy < 2.2:
									continue
								var fsc := 1.45 + rng.randf() * 0.85
								xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(fsc, fsc, fsc)), Vector3(fx, fy, fz)))
								cols.append(dcol)
			gz += 6.5
		gx += 6.5

	if xfs.is_empty():
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = flower_mesh
	mm.instance_count = xfs.size()
	for i in range(xfs.size()):
		mm.set_instance_transform(i, xfs[i])
		mm.set_instance_color(i, cols[i])
	var mmi := MultiMeshInstance3D.new()
	mmi.name = "HillsideWildflowersMM"
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bd.add_child(mmi)

static func _is_bench_clear_of_trees(center_xz: Vector2, yaw: float, all_tree_xz: Array[Vector2], min_sep: float = 2.6) -> bool:
	var b := Basis(Vector3.UP, yaw)
	var ax_x := Vector2(b.x.x, b.x.z).normalized()
	var ax_z := Vector2(b.z.x, b.z.z).normalized()
	var hx := 0.90 * 0.88
	var hz := 0.31 * 0.88
	for txz in all_tree_xz:
		if center_xz.distance_to(txz) < min_sep:
			return false
		var d := txz - center_xz
		var lx := maxf(absf(d.dot(ax_x)) - hx, 0.0)
		var lz := maxf(absf(d.dot(ax_z)) - hz, 0.0)
		if sqrt(lx * lx + lz * lz) < min_sep:
			return false
	return true

static func _add_garden_park_and_harbor_dressing(
	bd: Node3D,
	kit: Dictionary,
	baked: Dictionary,
	mats: Dictionary,
	mat_map: Dictionary,
	scenes: Dictionary,
	bush_meshes: Array,
	grove_bush_xfs: Array[Transform3D],
	all_tree_xz: Array[Vector2] = []
) -> void:
	var timber_mat: Material = mats.get("oak_timber", mats.get("ashlar", null))
	var brass_mat: Material = mats.get("brass", mats.get("stone_coping", null))
	var bollard_timber: Array[Dictionary] = []
	var bollard_brass: Array[Dictionary] = []
	var rim_bollards: Array[Vector3] = [
		Vector3(15.32, 1.20, 68.90),
		Vector3(16.48, 1.20, 76.72),
		Vector3(11.65, 1.20, 77.52),
		Vector3(6.70, 1.20, 78.24),
		Vector3(5.48, 1.20, 70.42),
	]
	for bp in rim_bollards:
		bollard_timber.append({"size": Vector3(0.32, 1.00, 0.32), "tf": Transform3D(Basis.IDENTITY, bp + Vector3(0.0, 0.50, 0.0))})
		bollard_brass.append({"size": Vector3(0.38, 0.14, 0.38), "tf": Transform3D(Basis.IDENTITY, bp + Vector3(0.0, 1.04, 0.0))})
		bollard_brass.append({"size": Vector3(0.36, 0.10, 0.36), "tf": Transform3D(Basis.IDENTITY, bp + Vector3(0.0, 0.68, 0.0))})
	for mp: Vector2 in [Vector2(13.8, 79.4), Vector2(8.4, 80.2)]:
		bollard_timber.append({"size": Vector3(0.42, 4.10, 0.42), "tf": Transform3D(Basis.IDENTITY, Vector3(mp.x, 0.40, mp.y))})
		bollard_brass.append({"size": Vector3(0.48, 0.18, 0.48), "tf": Transform3D(Basis.IDENTITY, Vector3(mp.x, 2.50, mp.y))})
		bollard_brass.append({"size": Vector3(0.46, 0.12, 0.46), "tf": Transform3D(Basis.IDENTITY, Vector3(mp.x, 1.65, mp.y))})
	if timber_mat != null and not bollard_timber.is_empty():
		var bt_mi := _make_merged_boxes_mi(bollard_timber, timber_mat, 0.55)
		bt_mi.name = "HarborDockBollardsTimber"
		bt_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(bt_mi)
	if brass_mat != null and not bollard_brass.is_empty():
		var bb_mi := _make_merged_boxes_mi(bollard_brass, brass_mat, 0.55)
		bb_mi.name = "HarborDockBollardsBrass"
		bb_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(bb_mi)

	var props: Dictionary = kit.get("props", {})
	var bench_xfs: Array[Transform3D] = []
	var lawn_bench_specs: Array = []
	var lawn_spots := [
		[Vector2(20.0, 54.0), 165.0],
		[Vector2(24.0, 58.0), 160.0],
		[Vector2(32.0, 50.0), 155.0],
		[Vector2(34.0, 58.0), 175.0],
		[Vector2(42.0, 54.0), -165.0],
		[Vector2(48.0, 50.0), -145.0],
		[Vector2(44.0, 30.0), -135.0],
	]
	var nudge_offsets: Array[Vector2] = [
		Vector2.ZERO,
		Vector2(2.0, 0.0), Vector2(-2.0, 0.0), Vector2(0.0, 2.0), Vector2(0.0, -2.0),
		Vector2(2.8, 2.0), Vector2(-2.8, 2.0), Vector2(2.8, -2.0), Vector2(-2.8, -2.0),
	]
	var bush_rng := RandomNumberGenerator.new()
	bush_rng.seed = 808311
	var park_blossom_xfs: Array[Transform3D] = []
	for ls_idx in range(lawn_spots.size()):
		var ls: Array = lawn_spots[ls_idx]
		var base_p2: Vector2 = ls[0] as Vector2
		var yaw_deg := float(ls[1])
		var yaw := deg_to_rad(yaw_deg)
		var chosen_p2 := Vector2.ZERO
		var chosen_gy: Variant = null
		for noff in nudge_offsets:
			var cand := base_p2 + noff
			var gy = _sample_baked_ground_y(baked, cand.x, cand.y)
			if gy == null or float(gy) < 2.6:
				continue
			if _is_bench_clear_of_trees(cand, yaw, all_tree_xz, 2.6):
				chosen_p2 = cand
				chosen_gy = gy
				break
		if chosen_gy == null:
			continue
		var b_pos := Vector3(chosen_p2.x, float(chosen_gy), chosen_p2.y)
		bench_xfs.append(Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(0.88, 0.88, 0.88)), b_pos))
		lawn_bench_specs.append({
			"id": "garden_lawn_bench_%d" % ls_idx,
			"kind": "bench",
			"pos": [b_pos.x, b_pos.y, b_pos.z],
			"yaw_deg": yaw_deg,
			"scale": 0.88,
		})
		for bi in range(4):
			var ang := yaw + PI * 0.5 + float(bi) * 1.45 + bush_rng.randf_range(-0.3, 0.3)
			var dist := bush_rng.randf_range(1.75, 2.95)
			var bpos := chosen_p2 + Vector2(cos(ang), sin(ang)) * dist
			var bgy = _sample_baked_ground_y(baked, bpos.x, bpos.y)
			if bgy == null or float(bgy) < 2.2:
				continue
			var tree_near := false
			for txz in all_tree_xz:
				if bpos.distance_to(txz) < 1.25:
					tree_near = true
					break
			if tree_near:
				continue
			var bsc := bush_rng.randf_range(0.65, 1.02)
			var bxf := Transform3D(Basis(Vector3.UP, bush_rng.randf() * TAU).scaled(Vector3(bsc * 1.18, bsc * 0.86, bsc * 1.18)), Vector3(bpos.x, float(bgy) - 0.16, bpos.y))
			if bi % 2 == 0:
				park_blossom_xfs.append(bxf)
			else:
				grove_bush_xfs.append(bxf)

	_spawn_batched_scene_mm(bd, str(props.get("bench", "")), bench_xfs, mat_map, "GardenParkLawnBenchMM", scenes)
	if not lawn_bench_specs.is_empty():
		var lb_res: Dictionary = PropColliders.spawn_blocking_prop_colliders(bd, lawn_bench_specs, baked)
		var lb_root := lb_res.get("root", null) as Node3D
		if lb_root != null:
			lb_root.name = "GardenParkLawnBenchColliders"
	var blossom_idx := bush_meshes.size() - 1
	if not park_blossom_xfs.is_empty() and blossom_idx >= 0:
		bd.add_child(_make_multimesh(bush_meshes[blossom_idx] as Mesh, park_blossom_xfs, "GardenParkBlossomBushLeafMM", false))

static func _poly_xz_packed(pts: Array) -> PackedVector2Array:
	var out := PackedVector2Array()
	for p in pts:
		if p is Array and p.size() >= 3:
			out.append(Vector2(float(p[0]), float(p[2])))
		elif p is Array and p.size() >= 2:
			out.append(Vector2(float(p[0]), float(p[1])))
	return out

static func _poly_pt_dist(poly: PackedVector2Array, pt: Vector2) -> float:
	if poly.size() < 3:
		return INF
	if Geometry2D.is_point_in_polygon(pt, poly):
		return 0.0
	var best := INF
	var n := poly.size()
	for i in range(n):
		var closest := Geometry2D.get_closest_point_to_segment(pt, poly[i], poly[(i + 1) % n])
		best = minf(best, pt.distance_to(closest))
	return best

static func _add_shoreline_mask_rocks(bd: Node3D, kit: Dictionary, baked: Dictionary, rock_mesh: Mesh) -> void:
	if rock_mesh == null:
		return
	var g: Dictionary = baked.get("ground", {})
	var hgrid: Array = g.get("h", [])
	if hgrid.is_empty():
		return
	var gx0 := float(g.get("x0", -112.0))
	var gz0 := float(g.get("z0", -74.0))
	var gcell := float(g.get("cell", 2.0))
	var gnz := hgrid.size()
	var gnx := (hgrid[0] as Array).size()

	var water_polys: Array[PackedVector2Array] = []
	for w in baked.get("water", []):
		var pid := str(w.get("plan_id", w.get("id", "")))
		if pid.contains("river_south_bend") or pid.contains("river_east_reach") or pid.contains("river_west_reach"):
			var wp := _poly_xz_packed(w.get("polygon", []))
			if wp.size() >= 3:
				water_polys.append(wp)
	if water_polys.is_empty():
		return

	var avoid_polys: Array[PackedVector2Array] = []
	for s in baked.get("solids", []):
		var sk := str(s.get("kind", ""))
		if sk in ["walk", "stair", "mass"]:
			var sp := _poly_xz_packed(s.get("top", []))
			if sp.size() >= 3:
				avoid_polys.append(sp)

	var rng := RandomNumberGenerator.new()
	rng.seed = 20261203
	var rock_xfs: Array[Transform3D] = []
	for iz in range(gnz):
		var row: Array = hgrid[iz]
		for ix in range(gnx):
			var hval = row[ix]
			if hval == null:
				continue
			var gy := float(hval)
			if gy < 0.05:
				continue
			var has_drawn_quad := false
			for dj in range(-1, 1):
				for di in range(-1, 1):
					var qi := ix + di
					var qj := iz + dj
					if qi >= 0 and qi < gnx - 1 and qj >= 0 and qj < gnz - 1:
						var r0: Array = hgrid[qj]
						var r1: Array = hgrid[qj + 1]
						if r0[qi] != null and r0[qi + 1] != null and r1[qi + 1] != null and r1[qi] != null:
							has_drawn_quad = true
							break
				if has_drawn_quad:
					break
			if not has_drawn_quad:
				continue

			var out_dir := Vector2.ZERO
			var has_water_edge := false
			for off: Array in [[-1, 0], [1, 0], [0, -1], [0, 1]]:
				var nxi := ix + int(off[0])
				var nzi := iz + int(off[1])
				if nxi >= 0 and nxi < gnx and nzi >= 0 and nzi < gnz:
					var nv = (hgrid[nzi] as Array)[nxi]
					if nv == null or float(nv) <= -0.05:
						has_water_edge = true
						out_dir += Vector2(float(off[0]), float(off[1]))
			if not has_water_edge:
				continue
			out_dir = out_dir.normalized() if out_dir.length_squared() > 1e-4 else Vector2(0.0, 1.0)

			var p2 := Vector2(gx0 + float(ix) * gcell, gz0 + float(iz) * gcell)
			var min_wd := INF
			for wp in water_polys:
				min_wd = minf(min_wd, _poly_pt_dist(wp, p2))
			var rc := river_channel_info(p2.x, p2.y, kit)
			if min_wd > 10.5 and rc.x > rc.y * 1.50:
				continue

			var too_close := false
			for ap in avoid_polys:
				if _poly_pt_dist(ap, p2) < 1.05:
					too_close = true
					break
			if too_close:
				continue

			var cluster_n := 2 if rng.randf() < 0.6 else 3
			var perp := Vector2(-out_dir.y, out_dir.x)
			for ci in range(cluster_n):
				var fwd_j := rng.randf_range(0.15, 0.85)
				var lat_j := rng.randf_range(-0.90, 0.90)
				var rp2 := p2 + out_dir * fwd_j + perp * lat_j
				var sx := rng.randf_range(0.095, 0.155)
				var sy := rng.randf_range(0.052, 0.088)
				var sz := rng.randf_range(0.090, 0.145)
				var yaw := rng.randf() * TAU
				var tilt_x := rng.randf_range(-0.08, 0.08)
				var tilt_z := rng.randf_range(-0.08, 0.08)
				var rb := Basis(Vector3.UP, yaw) * Basis(Vector3.RIGHT, tilt_x) * Basis(Vector3.FORWARD, tilt_z)
				var ry := maxf(gy - 0.34 - (0.06 if ci > 0 else 0.0), -0.22)
				rock_xfs.append(Transform3D(rb.scaled(Vector3(sx, sy, sz)), Vector3(rp2.x, ry, rp2.y)))

	if not rock_xfs.is_empty():
		bd.add_child(_make_multimesh(rock_mesh, rock_xfs, "ShorelineMaskRocksMM", false))

static func _spawn_batched_scene_mm(bd: Node3D, scene_path: String, xfs: Array[Transform3D], mat_map: Dictionary, prefix: String, scenes: Dictionary) -> void:
	var psc := _load_scene(scene_path, scenes)
	if psc == null or xfs.is_empty():
		return
	var tmp: Node = psc.instantiate()
	var stack: Array[Node] = [tmp]
	var mi_idx := 0
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var m := mi.mesh.duplicate() as Mesh
				_bind_mesh_materials(m, mat_map)
				bd.add_child(_make_multimesh(m, xfs, "%s_%d" % [prefix, mi_idx], false))
				mi_idx += 1
		for ch in cur.get_children():
			stack.append(ch)
	tmp.free()

static func build_town_backdrop(parent: Node3D, kit: Dictionary, baked: Dictionary, deps: Dictionary) -> Node3D:
	var bd_cfg: Dictionary = kit.get("backdrop", {})
	var bd := Node3D.new()
	bd.name = "ScenicBackdrop"
	if parent != null:
		parent.add_child(bd)

	var mats: Dictionary = deps.get("mats", {})
	var scenes: Dictionary = deps.get("scenes", {})
	var terrain_mat: Material = deps.get("terrain_mat", mats.get("alpine_terrain", null))
	var cliff_mat: Material = deps.get("cliff_mat", mats.get("cliff_rock", null))
	var ashlar_mat: Material = deps.get("ashlar_mat", mats.get("ashlar", null))
	var coping_mat: Material = mats.get("stone_coping", null)
	var plinth_mat: Material = mats.get("stone_plinth", null)
	var wf_chute_mat: Material = deps.get("wf_chute_mat", mats.get("waterfall", null))
	var wf_foam_mat: Material = deps.get("wf_foam_mat", null)
	var cel_shader: Shader = deps.get("house_fade_shader", null) as Shader
	if cel_shader == null:
		var fade_shd_path := str(kit.get("shaders", {}).get("house_fade", ""))
		if fade_shd_path != "":
			cel_shader = load(fade_shd_path) as Shader
	var hero_cache: Dictionary = {}
	var hero_assets: Dictionary = kit.get("hero_assets", {})

	var mat_map: Dictionary = {}
	if deps.has("house_material_map") and deps["house_material_map"] is Dictionary:
		mat_map = (deps["house_material_map"] as Dictionary).duplicate()
	for k in [
		["mat_ashlar", ashlar_mat],
		["mat_stone_coping", coping_mat],
		["mat_stone_plinth", plinth_mat],
		["mat_oak_timber", mats.get("oak_timber", null)],
		["mat_plaster", mats.get("plaster", null)],
		["mat_roof_terracotta", mats.get("roof_terracotta", null)],
		["mat_roof_blue", mats.get("roof_blue", null)],
		["mat_window_glow", mats.get("window_glow", null)],
		["mat_wrought_iron", mats.get("wrought_iron", null)],
		["mat_brass", mats.get("brass", null)],
		["mat_house_trim_atlas", mats.get("house_trim_atlas", null)],
	]:
		if k[1] != null and not mat_map.has(k[0]):
			mat_map[k[0]] = k[1]

	bd.add_child(_make_valley_terrain_mi(kit, baked, terrain_mat))
	var river_mat := _make_river_mat(kit, mats.get("river_water", null), deps)
	bd.add_child(_make_river_canyon_water_mi(kit, river_mat))
	_add_scenic_curtain_wall_ring(bd, kit, baked, mat_map, scenes, ashlar_mat, coping_mat, cel_shader, hero_cache)
	_add_sanctuary_flanking_wings(bd, kit, baked, mat_map, scenes, cel_shader, hero_cache)
	_add_terrace_retaining_tiers(bd, kit, ashlar_mat, coping_mat)
	_add_outer_gate_causeways(bd, kit, baked, mats, ashlar_mat, coping_mat)
	_add_outer_exit_barriers(bd, baked, mats)

	var cliff_mesh_a: Mesh = deps.get("cliff_mesh_a", null)
	var cliff_mesh_b: Mesh = deps.get("cliff_mesh_b", null)
	var cliff_a_xfs: Array[Transform3D] = []
	var cliff_b_xfs: Array[Transform3D] = []
	var hero_cliff_path := str(hero_assets.get("cliff_faceted", ""))
	var hero_cliff_mesh: Mesh = null
	if hero_cliff_path != "":
		hero_cliff_mesh = _first_mesh_from_scene(hero_cliff_path, scenes)
		if hero_cliff_mesh != null and cel_shader != null:
			var hc_tex := _extract_albedo_tex(hero_cliff_mesh.surface_get_material(0), hero_cliff_path)
			if hc_tex != null:
				hero_cliff_mesh.surface_set_material(0, _make_hero_cel_mat(hc_tex, cel_shader, hero_cache, 0.92, 0.06, 0.84, Color(0.54, 0.59, 0.76, 1.0)))
	var hero_cliff_xfs: Array[Transform3D] = []
	var cliff_avoid_spheres: Array[Dictionary] = []
	for wf in _waterfall_entries(kit):
		var wpos: Vector3 = wf.pos
		var wfwd: Vector3 = wf.fwd
		var wf_name: String = wf.name
		var wf_w := float(wf.width)
		var wf_h := float(wf.height)
		var wf_cs := wf.cliff_scale as Vector3
		var wright := Vector3.UP.cross(wfwd).normalized()
		var wf_yaw := atan2(wfwd.x, wfwd.z)
		if hero_cliff_mesh != null:
			var wf_bz := -wfwd.normalized()
			var wf_bx := Vector3.UP.cross(wf_bz).normalized()
			var wf_sx := (36.0 * wf_cs.x) / 14.0
			var wf_sy := (wf_h + 6.6) / 12.0
			var wf_sz := (22.0 * wf_cs.z) / 10.0
			var wf_origin := Vector3(wpos.x, -3.4, wpos.z) - wfwd * 3.6
			hero_cliff_xfs.append(Transform3D(Basis(wf_bx * wf_sx, Vector3.UP * wf_sy, wf_bz * wf_sz), wf_origin))
		else:
			_spawn_waterfall_cliff(bd, kit, str(wf.cliff_name), wpos, wfwd, wf_cs, cliff_mat, scenes)
		bd.add_child(_make_waterfall_cluster(
			wf_name,
			Vector3(wpos.x, wf_h, wpos.z) + wfwd * 3.6,
			wfwd,
			wf_w,
			wf_h + 0.3,
			wf_chute_mat,
			wf_foam_mat
		))
		cliff_avoid_spheres.append({"xz": Vector2(wpos.x, wpos.z), "r": 14.0})
		var stepped_specs := [
			[-1.0, 0.94, -1.2, 0.36, Vector3(0.68, 0.74, 0.68), 0, 0.45],
			[1.0, 0.94, -1.2, 0.32, Vector3(0.72, 0.78, 0.70), 1, -0.55],
			[-1.0, 0.68, -2.8, 0.66, Vector3(0.58, 0.65, 0.56), 1, 1.05],
			[1.0, 0.68, -2.8, 0.64, Vector3(0.58, 0.62, 0.56), 0, -1.05],
			[-1.0, 1.06, 4.4, -0.02, Vector3(0.64, 0.42, 0.58), 0, 1.65],
			[1.0, 1.06, 4.4, -0.02, Vector3(0.64, 0.44, 0.58), 1, -1.65],
		]
		for ss in stepped_specs:
			var side_s := float(ss[0])
			var r_mul := float(ss[1])
			var f_off := float(ss[2])
			var h_frac := float(ss[3])
			var sc_v := ss[4] as Vector3
			var rp := Vector3(wpos.x, maxf(wf_h * h_frac, -0.35), wpos.z) + wright * (side_s * wf_w * r_mul) + wfwd * f_off
			if hero_cliff_mesh != null:
				var h_rp := Vector3(rp.x, rp.y - 3.2 * sc_v.y, rp.z)
				var h_sc := Vector3(sc_v.x * 1.22, sc_v.y, sc_v.z * 1.25)
				hero_cliff_xfs.append(Transform3D(Basis(Vector3.UP, wf_yaw + PI + float(ss[6])).scaled(h_sc), h_rp))
			else:
				var rxf := Transform3D(Basis(Vector3.UP, wf_yaw + float(ss[6])).scaled(sc_v), rp)
				if int(ss[5]) == 0:
					cliff_a_xfs.append(rxf)
				else:
					cliff_b_xfs.append(rxf)
			cliff_avoid_spheres.append({"xz": Vector2(rp.x, rp.z), "r": maxf(5.5, 6.8 * maxf(sc_v.x, sc_v.z))})

	var ib := _interior_bounds(kit, baked)
	for cs in bd_cfg.get("cliffs", []):
		var cp := Vector3.ZERO
		var yaw := 0.0
		var scl := Vector3.ONE
		var variant := 0
		if cs is Array and cs.size() >= 4:
			cp = _parse_vec3(cs[0])
			yaw = float(cs[1])
			scl = _parse_vec3(cs[2], Vector3.ONE)
			variant = int(cs[3])
		elif cs is Dictionary:
			cp = _parse_vec3(cs.get("pos", Vector3.ZERO))
			yaw = deg_to_rad(float(cs["yaw_deg"])) if cs.has("yaw_deg") else float(cs.get("yaw", 0.0))
			var sc_val = cs.get("scale", Vector3.ONE)
			scl = Vector3.ONE * float(sc_val) if (sc_val is float or sc_val is int) else _parse_vec3(sc_val, Vector3.ONE)
			variant = int(cs.get("variant", 0))
		else:
			continue
		var rc_c := river_channel_info(cp.x, cp.z, kit)
		var dist_out_c := Vector2(maxf(maxf(ib[0] - cp.x, cp.x - ib[2]), 0.0), maxf(maxf(ib[1] - cp.z, cp.z - ib[3]), 0.0)).length()
		var vh_c := valley_height(cp.x, cp.z, kit, baked)
		if cp.y > 1.5 and rc_c.x > rc_c.y * 1.15 and _sample_baked_ground_y(baked, cp.x, cp.z) == null and (dist_out_c > 24.0 or vh_c > 18.0 or cp.y > 18.0):
			var c_slope := Vector2(
				valley_height(cp.x + 2.5, cp.z, kit, baked) - valley_height(cp.x - 2.5, cp.z, kit, baked),
				valley_height(cp.x, cp.z + 2.5, kit, baked) - valley_height(cp.x, cp.z - 2.5, kit, baked)
			).length() / 5.0
			if c_slope > 0.42:
				continue
			var r_fp := 7.5 * maxf(scl.x, scl.z)
			var min_vh := vh_c
			for ox: float in [-r_fp, 0.0, r_fp]:
				for oz: float in [-r_fp, 0.0, r_fp]:
					min_vh = minf(min_vh, valley_height(cp.x + ox, cp.z + oz, kit, baked))
			cp.y = minf(vh_c - 3.2, min_vh + 3.2 * scl.y - 2.0)
		var is_major_cliff := scl.y >= 0.45 or cp.y > 0.5
		if hero_cliff_mesh != null and is_major_cliff:
			var to_town := Vector3(-cp.x, 0.0, 20.0 - cp.z)
			var fwd_t := to_town.normalized() if to_town.length_squared() > 1e-4 else Vector3.BACK
			var bz_t := -fwd_t
			var bx_t := Vector3.UP.cross(bz_t).normalized()
			var h_scl := Vector3(scl.x * 1.22, scl.y, scl.z * 1.25)
			var h_pos := Vector3(cp.x, cp.y - 3.2 * scl.y, cp.z)
			hero_cliff_xfs.append(Transform3D(Basis(bx_t * h_scl.x, Vector3.UP * h_scl.y, bz_t * h_scl.z), h_pos))
		else:
			var xf := Transform3D(Basis(Vector3.UP, yaw).scaled(scl), cp)
			if variant == 0:
				cliff_a_xfs.append(xf)
			else:
				cliff_b_xfs.append(xf)
		cliff_avoid_spheres.append({"xz": Vector2(cp.x, cp.z), "r": maxf(5.5, 7.2 * maxf(scl.x, scl.z))})
	if hero_cliff_mesh != null and not hero_cliff_xfs.is_empty():
		bd.add_child(_make_multimesh(hero_cliff_mesh, hero_cliff_xfs, "ScenicHeroCliffsMM", false))
	if cliff_mesh_a != null and not cliff_a_xfs.is_empty():
		bd.add_child(_make_multimesh(cliff_mesh_a, cliff_a_xfs, "ScenicCliffsA", false))
	if cliff_mesh_b != null and not cliff_b_xfs.is_empty():
		bd.add_child(_make_multimesh(cliff_mesh_b, cliff_b_xfs, "ScenicCliffsB", false))

	var boat_cfg = bd_cfg.get("sailboat", {})
	var boat_path := str(kit.get("props", {}).get("sailboat", ""))
	if boat_cfg is Dictionary and not boat_cfg.is_empty() and boat_path != "":
		var boat_psc := _load_scene(boat_path, scenes)
		if boat_psc != null:
			var boat: Node3D = boat_psc.instantiate()
			boat.name = "ScenicSailboat"
			boat.position = _parse_vec3(boat_cfg.get("pos", Vector3.ZERO))
			boat.rotation_degrees = Vector3(0.0, float(boat_cfg.get("yaw_deg", 0.0)), 0.0)
			var bsc := float(boat_cfg.get("scale", 1.0))
			boat.scale = Vector3(bsc, bsc, bsc)
			_disable_shadows_recursive(boat)
			bd.add_child(boat)

	var plinth_boxes: Array[Dictionary] = []
	var landmark_avoid_xz: Array[Vector2] = [
		Vector2(-106.0, 8.2),
		Vector2(-115.0, 8.2),
		Vector2(-46.5, 103.8),
		Vector2(-52.5, 109.5),
		Vector2(-56.0, 111.5),
	]

	var wm_path := str(bd_cfg.get("windmill_tower", kit.get("props", {}).get("windmill_tower", "")))
	var wm_entries: Array = bd_cfg.get("windmills", [])
	if wm_path != "" and not wm_entries.is_empty():
		var wm_xfs: Array[Transform3D] = []
		for ws in wm_entries:
			var wxz := Vector2.ZERO
			var wyaw := 0.0
			var wsc := 1.0
			var has_y_hint := false
			var wy_hint := 0.0
			if ws is Array and ws.size() >= 3:
				wxz = _parse_vec2(ws[0])
				wyaw = deg_to_rad(float(ws[1]))
				wsc = float(ws[2])
			elif ws is Dictionary:
				var wp := _parse_vec3(ws.get("pos", Vector3.ZERO))
				wxz = Vector2(wp.x, wp.z)
				has_y_hint = (ws.get("pos") is Array and (ws.get("pos") as Array).size() >= 3) or ws.has("y")
				if has_y_hint:
					wy_hint = wp.y if (ws.get("pos") is Array and (ws.get("pos") as Array).size() >= 3) else float(ws.get("y", 0.0))
				wyaw = deg_to_rad(float(ws["yaw_deg"])) if ws.has("yaw_deg") else float(ws.get("yaw", 0.0))
				wsc = float(ws.get("scale", 1.0))
			else:
				continue
			var w_center_y := valley_height(wxz.x, wxz.y, kit, baked)
			var wmin_y := w_center_y
			var wmax_y := w_center_y
			for dx_o: float in [-4.2 * wsc, 4.2 * wsc]:
				for dz_o: float in [-4.2 * wsc, 4.2 * wsc]:
					var cy := valley_height(wxz.x + dx_o, wxz.y + dz_o, kit, baked)
					wmin_y = minf(wmin_y, cy)
					wmax_y = maxf(wmax_y, cy)
			var wy := maxf(wy_hint, lerpf(wmin_y, wmax_y, 0.38)) if has_y_hint else lerpf(wmin_y, wmax_y, 0.38)
			var wb := Basis(Vector3.UP, wyaw)
			wm_xfs.append(Transform3D(wb.scaled(Vector3(wsc, wsc, wsc)), Vector3(wxz.x, wy, wxz.y)))
			landmark_avoid_xz.append(wxz)
			var pad_bot := minf(wmin_y, w_center_y) - 5.5
			var pad_top := wy + 0.18
			var pad_h := maxf(pad_top - pad_bot, 5.8)
			plinth_boxes.append({
				"size": Vector3(7.8 * wsc, pad_h, 7.8 * wsc),
				"tf": Transform3D(wb, Vector3(wxz.x, pad_top - pad_h * 0.5, wxz.y)),
			})
		_spawn_batched_scene_mm(bd, wm_path, wm_xfs, mat_map, "ScenicWindmillsMM", scenes)

	var outer_raw: Array = bd_cfg.get("outer_houses", [])
	var outer_specs_raw: Array = bd_cfg.get("outer_house_specs", bd_cfg.get("outer_house_placements", []))
	var outer_by_scene: Dictionary = {}
	if not outer_raw.is_empty():
		var scene_paths: Array[String] = []
		for item in outer_raw:
			if item is String:
				scene_paths.append(item)
		if scene_paths.is_empty() and kit.has("house_catalog"):
			for hc in kit.get("house_catalog", []):
				if hc is Dictionary and hc.has("scene"):
					scene_paths.append(str(hc["scene"]))

		var resolved_houses: Array[Dictionary] = []
		if not outer_specs_raw.is_empty() and not scene_paths.is_empty():
			for hs in outer_specs_raw:
				if hs is Array and hs.size() >= 3:
					resolved_houses.append({
						"scene": scene_paths[int(hs[2]) % scene_paths.size()],
						"pos": _parse_vec3(hs[0]),
						"yaw_deg": float(hs[1]),
						"scale": 1.0,
					})
				elif hs is Dictionary:
					var sp := str(hs.get("scene", scene_paths[int(hs.get("idx", 0)) % scene_paths.size()]))
					resolved_houses.append({
						"scene": sp,
						"pos": _parse_vec3(hs.get("pos", Vector3.ZERO)),
						"yaw_deg": float(hs.get("yaw_deg", rad_to_deg(float(hs.get("yaw", 0.0))))),
						"scale": float(hs.get("scale", 1.0)),
					})
		else:
			for hs in outer_raw:
				if hs is Dictionary:
					var sp := str(hs.get("scene", ""))
					if sp == "" and not scene_paths.is_empty():
						sp = scene_paths[int(hs.get("idx", 0)) % scene_paths.size()]
					if sp != "":
						resolved_houses.append({
							"scene": sp,
							"pos": _parse_vec3(hs.get("pos", Vector3.ZERO)),
							"yaw_deg": float(hs.get("yaw_deg", rad_to_deg(float(hs.get("yaw", 0.0))))),
							"scale": float(hs.get("scale", 1.0)),
						})

		for rh in resolved_houses:
			var sp: String = rh.scene
			var hpos: Vector3 = rh.pos
			var hsc: float = rh.scale
			var rb := Basis(Vector3.UP, deg_to_rad(float(rh.yaw_deg)))
			var bg = _sample_baked_ground_y(baked, hpos.x, hpos.z)
			var vh_center := valley_height(hpos.x, hpos.z, kit, baked)
			var c_min := vh_center
			var c_max := vh_center
			for cx_o: float in [-4.3 * hsc, 4.3 * hsc]:
				for cz_o: float in [-3.6 * hsc, 3.6 * hsc]:
					var wp := hpos + rb * Vector3(cx_o, 0.0, cz_o)
					var cbg = _sample_baked_ground_y(baked, wp.x, wp.z)
					var cy := float(cbg) if cbg != null else valley_height(wp.x, wp.z, kit, baked)
					c_min = minf(c_min, cy)
					c_max = maxf(c_max, cy)
			if bg == null:
				hpos.y = lerpf(c_min, c_max, 0.35) + 0.08
			else:
				hpos.y = maxf(hpos.y, float(bg) + 0.05)
			if not outer_by_scene.has(sp):
				outer_by_scene[sp] = []
			(outer_by_scene[sp] as Array).append(Transform3D(rb.scaled(Vector3(hsc, hsc, hsc)), hpos))
			landmark_avoid_xz.append(Vector2(hpos.x, hpos.z))
			var ped_bot := minf(c_min, vh_center) - 5.5
			var ped_top := hpos.y + 0.16
			var ped_h := maxf(ped_top - ped_bot, 5.8)
			plinth_boxes.append({"size": Vector3(8.2 * hsc, ped_h, 6.8 * hsc), "tf": Transform3D(rb, Vector3(hpos.x, ped_top - ped_h * 0.5, hpos.z))})

		var scene_idx := 0
		for sp_key in outer_by_scene:
			var psc := _load_scene(str(sp_key), scenes)
			if psc == null:
				continue
			var tmp: Node = psc.instantiate()
			var mi_found: MeshInstance3D = null
			var stack: Array[Node] = [tmp]
			while not stack.is_empty():
				var cur: Node = stack.pop_back()
				if cur is MeshInstance3D and (cur as MeshInstance3D).mesh != null:
					mi_found = cur as MeshInstance3D
					break
				for ch in cur.get_children():
					stack.append(ch)
			if mi_found != null:
				var omesh := mi_found.mesh.duplicate() as Mesh
				_bind_mesh_materials(omesh, mat_map)
				bd.add_child(_make_multimesh(omesh, outer_by_scene[sp_key] as Array, "OuterHouseMM_%d" % scene_idx, false))
				scene_idx += 1
			tmp.free()

	var eff_plinth_mat: Material = plinth_mat if plinth_mat != null else ashlar_mat
	if not plinth_boxes.is_empty() and eff_plinth_mat != null:
		var pmi := _make_merged_boxes_mi(plinth_boxes, eff_plinth_mat, 0.34)
		pmi.name = "BackdropPlinthSkirts"
		pmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(pmi)

	var tree_meshes: Dictionary = deps.get("tree_meshes", {})
	var bush_meshes: Array = deps.get("bush_meshes", [])
	var bush_core_meshes: Array = deps.get("bush_core_meshes", [])

	var grove_by_arch: Dictionary = {
		"Emerald": [],
		"BirchSlender": [],
		"CypressSpire": [],
		"CypressSpireDeep": [],
		"ApricotGolden": [],
		"Blossom": [],
	}
	var arch_cycle: Array[String] = [
		"Emerald", "ApricotGolden", "CypressSpire", "Emerald", "BirchSlender",
		"ApricotGolden", "Emerald", "CypressSpire", "BirchSlender", "Emerald",
	]
	var inner_pts_raw: Array = bd_cfg.get("inner_grove_pts", [])
	var hero_tree_path := str(hero_assets.get("tree_broadleaf", ""))
	var canopy_mats: Dictionary = deps.get("tree_canopy_mats", {})
	var hero_tree_src: Mesh = null
	if hero_tree_path != "" and not canopy_mats.is_empty():
		hero_tree_src = _first_mesh_from_scene(hero_tree_path, scenes)
	var use_hero_inner_trees := hero_tree_src != null and hero_tree_src.get_surface_count() >= 2
	var inner_hero_trunk_xfs: Array[Transform3D] = []
	var inner_hero_canopy_xfs := {
		"Emerald": [],
		"ApricotGolden": [],
		"Blossom": [],
	}
	for idx in range(inner_pts_raw.size()):
		var entry = inner_pts_raw[idx]
		var pt := _parse_vec3(entry)
		var arch := "Blossom" if idx == 6 else arch_cycle[idx % arch_cycle.size()]
		var sc := 0.78 + float((idx * 7) % 5) * 0.11
		var yaw := float(idx) * 1.37
		if entry is Dictionary:
			arch = str(entry.get("arch", arch))
			sc = float(entry.get("scale", sc))
			yaw = deg_to_rad(float(entry["yaw_deg"])) if entry.has("yaw_deg") else float(entry.get("yaw", yaw))
		if _is_cliff_blocked(Vector2(pt.x, pt.z), cliff_avoid_spheres):
			continue
		var ig_bg = _sample_baked_ground_y(baked, pt.x, pt.z)
		var ig_vy := valley_height(pt.x, pt.z, kit, baked)
		var ig_grad := Vector2(
			valley_height(pt.x + 1.5, pt.z, kit, baked) - valley_height(pt.x - 1.5, pt.z, kit, baked),
			valley_height(pt.x, pt.z + 1.5, kit, baked) - valley_height(pt.x, pt.z - 1.5, kit, baked)
		).length() / 3.0
		var ig_min_vy := ig_vy
		for ox: float in [-1.2, 1.2]:
			for oz: float in [-1.2, 1.2]:
				ig_min_vy = minf(ig_min_vy, valley_height(pt.x + ox, pt.z + oz, kit, baked))
		if ig_bg == null and (ig_min_vy <= 2.4 or ig_grad > 0.62):
			continue
		if use_hero_inner_trees:
			pt.y = (float(ig_bg) - 0.16) if ig_bg != null else (ig_min_vy - (0.35 + ig_grad * 1.25))
			var hxf := Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(sc, sc, sc)), pt)
			inner_hero_trunk_xfs.append(hxf)
			var pal := "Blossom" if arch == "Blossom" else ("ApricotGolden" if (arch == "ApricotGolden" or arch == "BirchSlender") else "Emerald")
			(inner_hero_canopy_xfs[pal] as Array).append(hxf)
		else:
			pt.y = (float(ig_bg) - 0.16) if ig_bg != null else (ig_min_vy - (1.80 + ig_grad * 1.75))
			var xf := Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(sc, sc, sc)), pt)
			if not grove_by_arch.has(arch):
				grove_by_arch[arch] = []
			(grove_by_arch[arch] as Array).append(xf)

	var copse_rng := RandomNumberGenerator.new()
	copse_rng.seed = 311054
	var placed_woodland_xz: Array[Vector2] = []
	var grove_bush_xfs: Array[Transform3D] = []
	var woodland_belts: Array = bd_cfg.get("woodland_belts", [])
	for b_spec in woodland_belts:
		var p_start := Vector2.ZERO
		var p_end := Vector2.ZERO
		var half_w := 14.0
		var count := 48
		var belt_theme := "mixed"
		if b_spec is Array and b_spec.size() >= 5:
			p_start = _parse_vec2(b_spec[0])
			p_end = _parse_vec2(b_spec[1])
			half_w = float(b_spec[2])
			count = int(b_spec[3])
			belt_theme = str(b_spec[4])
		elif b_spec is Dictionary:
			p_start = _parse_vec2(b_spec.get("start", Vector2.ZERO))
			p_end = _parse_vec2(b_spec.get("end", Vector2.ZERO))
			half_w = float(b_spec.get("half_width", b_spec.get("half_w", 14.0)))
			count = int(b_spec.get("count", 48))
			belt_theme = str(b_spec.get("theme", "mixed"))
		else:
			continue
		var seg := p_end - p_start
		if seg.length_squared() < 1e-4:
			continue
		var seg_dir := seg.normalized()
		var seg_perp := Vector2(-seg_dir.y, seg_dir.x)
		for ti in range(count):
			var base_t := (float(ti) + 0.5) / float(maxi(count, 1))
			var placed := false
			var chosen_xz := Vector2.ZERO
			var chosen_vy := 0.0
			var chosen_grad := 0.0
			for attempt in range(10):
				var t_j := clampf(base_t + copse_rng.randf_range(-0.055, 0.055), 0.0, 1.0)
				var lat := copse_rng.randf_range(-half_w, half_w) + (copse_rng.randf_range(-5.0, 5.0) if attempt > 0 else 0.0)
				var xz := p_start.lerp(p_end, t_j) + seg_perp * lat + seg_dir * (copse_rng.randf_range(-3.5, 3.5) if attempt > 0 else 0.0)
				if interior_mask(xz.x, xz.y, kit, baked) > 0.05:
					continue
				if _sample_baked_ground_y(baked, xz.x, xz.y) != null:
					continue
				var vy := valley_height(xz.x, xz.y, kit, baked)
				if vy <= 3.0:
					continue
				var grad := Vector2(
					valley_height(xz.x + 1.5, xz.y, kit, baked) - valley_height(xz.x - 1.5, xz.y, kit, baked),
					valley_height(xz.x, xz.y + 1.5, kit, baked) - valley_height(xz.x, xz.y - 1.5, kit, baked)
				).length() / 3.0
				if grad > 0.62:
					continue
				if _is_cliff_blocked(xz, cliff_avoid_spheres):
					continue
				var blocked := false
				for la in landmark_avoid_xz:
					if xz.distance_to(la) < 9.5:
						blocked = true
						break
				if blocked:
					continue
				for prev_xz in placed_woodland_xz:
					if xz.distance_to(prev_xz) < 2.4:
						blocked = true
						break
				if blocked:
					continue
				var min_vy := vy
				for ox: float in [-1.4, 1.4]:
					for oz: float in [-1.4, 1.4]:
						min_vy = minf(min_vy, valley_height(xz.x + ox, xz.y + oz, kit, baked))
				chosen_xz = xz
				chosen_vy = min_vy
				chosen_grad = grad
				placed = true
				break
			if not placed:
				continue
			placed_woodland_xz.append(chosen_xz)
			var grove_wave := sin(chosen_xz.x * 0.042 + chosen_xz.y * 0.028) + 0.5 * cos(chosen_xz.x * 0.025 - chosen_xz.y * 0.045)
			var arch := "Emerald"
			if belt_theme.ends_with("evergreen"):
				arch = "CypressSpireDeep" if grove_wave > 0.15 else ("CypressSpire" if grove_wave > -0.45 else "Emerald")
			elif belt_theme.ends_with("apricot"):
				arch = "ApricotGolden" if grove_wave > -0.25 else ("BirchSlender" if grove_wave > -0.75 else "Emerald")
			elif belt_theme.ends_with("birch"):
				arch = "BirchSlender" if grove_wave > -0.15 else ("Emerald" if grove_wave > -0.75 else "ApricotGolden")
			elif belt_theme.ends_with("emerald"):
				arch = "Emerald" if grove_wave > -0.35 else ("CypressSpireDeep" if grove_wave < -0.75 else "CypressSpire")
			else:
				if grove_wave > 0.65:
					arch = "ApricotGolden"
				elif grove_wave > 0.18:
					arch = "BirchSlender"
				elif grove_wave > -0.35:
					arch = "Emerald"
				elif grove_wave > -0.75:
					arch = "CypressSpire"
				else:
					arch = "CypressSpireDeep"
			var tier_roll := copse_rng.randf()
			var ridge_boost := 1.0 + smoothstep(22.0, 65.0, chosen_vy) * 0.18
			var sc := (copse_rng.randf_range(1.60, 2.28) if tier_roll < 0.34 else (copse_rng.randf_range(1.18, 1.62) if tier_roll < 0.74 else copse_rng.randf_range(0.86, 1.18))) * ridge_boost
			var xz_mul := copse_rng.randf_range(1.14, 1.34) if (arch == "Emerald" or arch == "ApricotGolden") else copse_rng.randf_range(0.96, 1.14)
			var sy_mul := copse_rng.randf_range(0.90, 1.16)
			var yaw := copse_rng.randf() * TAU
			var root_sink := 1.80 + chosen_grad * 1.90
			(grove_by_arch[arch] as Array).append(
				Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(sc * xz_mul, sc * sy_mul, sc * xz_mul)), Vector3(chosen_xz.x, chosen_vy - root_sink, chosen_xz.y))
			)
			if chosen_grad <= 0.48 and tier_roll < 0.45:
				for bi in range(2):
					var ba := yaw + float(bi) * 2.4 + copse_rng.randf_range(-0.35, 0.35)
					var br := copse_rng.randf_range(0.95, 1.85)
					var bxz := chosen_xz + Vector2(cos(ba) * br, sin(ba) * br)
					if interior_mask(bxz.x, bxz.y, kit, baked) > 0.05 or _is_cliff_blocked(bxz, cliff_avoid_spheres):
						continue
					var by_raw := valley_height(bxz.x, bxz.y, kit, baked)
					if by_raw <= 2.6:
						continue
					var bgrad := Vector2(
						valley_height(bxz.x + 1.0, bxz.y, kit, baked) - valley_height(bxz.x - 1.0, bxz.y, kit, baked),
						valley_height(bxz.x, bxz.y + 1.0, kit, baked) - valley_height(bxz.x, bxz.y - 1.0, kit, baked)
					).length() / 2.0
					if bgrad > 0.58:
						continue
					var bsc := copse_rng.randf_range(1.35, 2.05)
					grove_bush_xfs.append(Transform3D(Basis(Vector3.UP, ba).scaled(Vector3(bsc * 1.22, bsc * 0.84, bsc * 1.22)), Vector3(bxz.x, by_raw - 0.55, bxz.y)))

	var deep_xfs: Array = grove_by_arch["CypressSpireDeep"] as Array
	if not deep_xfs.is_empty():
		var cy_trunks: Array = (grove_by_arch["CypressSpire"] as Array).duplicate()
		cy_trunks.append_array(deep_xfs)
		if tree_meshes.has("CypressSpire_Trunk"):
			bd.add_child(_make_multimesh(tree_meshes["CypressSpire_Trunk"] as Mesh, cy_trunks, "GroveCypressSpireTrunkMM", false))
		if tree_meshes.has("CypressSpireDeep_LeafCards"):
			bd.add_child(_make_multimesh(tree_meshes["CypressSpireDeep_LeafCards"] as Mesh, deep_xfs, "GroveCypressSpireDeepLeafMM", false))
	for arch_key: String in grove_by_arch:
		if arch_key == "CypressSpireDeep":
			continue
		var xfs: Array = grove_by_arch[arch_key] as Array
		if xfs.is_empty():
			continue
		var tk := arch_key + "_Trunk"
		var kk := arch_key + "_Core"
		var ck := arch_key + "_LeafCards"
		if tree_meshes.has(tk) and not (arch_key == "CypressSpire" and not deep_xfs.is_empty()):
			bd.add_child(_make_multimesh(tree_meshes[tk] as Mesh, xfs, "Grove%sTrunkMM" % arch_key, false))
		if tree_meshes.has(kk):
			bd.add_child(_make_multimesh(tree_meshes[kk] as Mesh, xfs, "Grove%sCoreMM" % arch_key, false))
		if tree_meshes.has(ck):
			bd.add_child(_make_multimesh(tree_meshes[ck] as Mesh, xfs, "Grove%sLeafMM" % arch_key, false))
	if use_hero_inner_trees and not inner_hero_trunk_xfs.is_empty():
		var h_trunk_tex := _extract_albedo_tex(hero_tree_src.surface_get_material(0), hero_tree_path)
		var h_trunk_mat := _make_hero_cel_mat(h_trunk_tex, cel_shader, hero_cache, 0.90, 0.08, 0.86, Color(0.54, 0.46, 0.42, 1.0), Color(1.24, 1.12, 1.00, 1.0), 0.38) if (cel_shader != null and h_trunk_tex != null) else hero_tree_src.surface_get_material(0)
		var h_trunk_mesh := _extract_surface_mesh(hero_tree_src, 0, h_trunk_mat)
		bd.add_child(_make_multimesh(h_trunk_mesh, inner_hero_trunk_xfs, "InnerGroveHeroTrunkMM", false))
		for pal_key: String in ["Emerald", "ApricotGolden", "Blossom"]:
			var pxfs: Array = inner_hero_canopy_xfs[pal_key] as Array
			if pxfs.is_empty():
				continue
			var pmat := canopy_mats.get(pal_key, null) as Material
			var pmesh := _extract_surface_mesh(hero_tree_src, 1, pmat)
			bd.add_child(_make_multimesh(pmesh, pxfs, "InnerGroveHeroCanopy%sMM" % pal_key, false))

	var all_tree_xz: Array[Vector2] = []
	for hxf: Transform3D in inner_hero_trunk_xfs:
		all_tree_xz.append(Vector2(hxf.origin.x, hxf.origin.z))
	for s in baked.get("solids", []):
		if str(s.get("kind", "")) == "tree":
			var ttop: Array = s.get("top", [])
			if not ttop.is_empty():
				var tcx := 0.0
				var tcz := 0.0
				for tp in ttop:
					tcx += float(tp[0])
					tcz += float(tp[2])
				all_tree_xz.append(Vector2(tcx / float(ttop.size()), tcz / float(ttop.size())))
	for arch_key: String in grove_by_arch:
		for xf: Transform3D in (grove_by_arch[arch_key] as Array):
			all_tree_xz.append(Vector2(xf.origin.x, xf.origin.z))
	_add_garden_park_and_harbor_dressing(bd, kit, baked, mats, mat_map, scenes, bush_meshes, grove_bush_xfs, all_tree_xz)
	_add_shoreline_mask_rocks(bd, kit, baked, cliff_mesh_a)
	if not grove_bush_xfs.is_empty() and not bush_meshes.is_empty():
		if not bush_core_meshes.is_empty() and bush_core_meshes[0] != null:
			bd.add_child(_make_multimesh(bush_core_meshes[0] as Mesh, grove_bush_xfs, "GroveBasalBushCoreMM", false))
		bd.add_child(_make_multimesh(bush_meshes[0] as Mesh, grove_bush_xfs, "GroveBasalBushLeafMM", false))

	_add_hillside_wildflowers(bd, kit, baked, cliff_avoid_spheres)

	return bd
