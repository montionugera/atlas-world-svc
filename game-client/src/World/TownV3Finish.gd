extends Node3D

const PropColliders = preload("res://src/World/TownV3PropColliders.gd")
const TownBackdrop = preload("res://src/World/TownV3TownBackdrop.gd")
const PropPbrCalibrator = preload("res://src/World/PropPbrCalibrator.gd")

@export_file("*.json") var kit_path := "res://assets/data/towns/maro_bell_v3_finish_kit.json"

var _kit: Dictionary = {}
var _mats: Dictionary = {}
var _scenes: Dictionary = {}
var _soil_mat: Material
var _terrain_mat: ShaderMaterial
var _cliff_mat: ShaderMaterial
var _road_mat: ShaderMaterial
var _plaza_mat: ShaderMaterial
var _radial_plaza_mat: ShaderMaterial
var _ashlar_mat: ShaderMaterial
var _curb_mat: ShaderMaterial
var _fountain_ashlar_mat: ShaderMaterial
var _fountain_floor_mat: ShaderMaterial
var _fountain_water_mat: ShaderMaterial
var _fountain_jet_mat: ShaderMaterial
var _tree_emerald_mat: ShaderMaterial
var _tree_birch_mat: ShaderMaterial
var _tree_cypress_mat: ShaderMaterial
var _tree_cypress_deep_mat: ShaderMaterial
var _tree_apricot_mat: ShaderMaterial
var _tree_blossom_mat: ShaderMaterial
var _tree_cream_blush_mat: ShaderMaterial
var _core_emerald_mat: ShaderMaterial
var _core_birch_mat: ShaderMaterial
var _core_cypress_mat: ShaderMaterial
var _core_cypress_deep_mat: ShaderMaterial
var _core_apricot_mat: ShaderMaterial
var _core_blossom_mat: ShaderMaterial
var _core_cream_blush_mat: ShaderMaterial
var _bush_emerald_mat: ShaderMaterial
var _bush_birch_mat: ShaderMaterial
var _bush_apricot_mat: ShaderMaterial
var _bush_cream_blush_mat: ShaderMaterial
var _birch_bark_mat: Material
var _wf_chute_mat: ShaderMaterial
var _wf_foam_mat: ShaderMaterial
var _wf_foam_core_mat: ShaderMaterial
var _fountain_splash_ring_mat: ShaderMaterial
var _fountain_spout_mat: ShaderMaterial
var _house_fade_shader: Shader
var _gate_arch_trim_mat: ShaderMaterial
var _gate_arch_plaster_mat: ShaderMaterial
var _house_mat_cache: Dictionary = {}
var _house_shadow_cache: Dictionary = {}
var _shadow_proxy_root: Node3D
var _plaza_ids: Dictionary = {}
var _bridge_ids: Dictionary = {}
var _shore_ids: Dictionary = {}
var _tree_index := 0

var _tree_meshes: Dictionary = {}
var _hero_tree_meshes: Dictionary = {}
var _bush_meshes: Array[Mesh] = []
var _bush_core_meshes: Array[Mesh] = []
var _bush_mats: Array[Material] = []
var _cliff_mesh_a: Mesh
var _cliff_mesh_b: Mesh
var _cleaned_gate_arch_mesh: Mesh
var _bridge_pier_a_xz := Vector2(-34.0, 61.9)
var _bridge_pier_b_xz := Vector2(-27.6, 76.3)
var _is_town := false
var _baked: Dictionary = {}
var _medallion_anchor: Dictionary = {}

const RIVER_PTS: Array[Vector2] = [
	Vector2(-74.0, 2.0),
	Vector2(-60.0, 34.0),
	Vector2(-52.0, 56.0),
	Vector2(-28.0, 70.0),
	Vector2(14.0, 84.0),
	Vector2(86.0, 114.0),
	Vector2(210.0, 154.0),
]

func _ready() -> void:
	_kit = JSON.parse_string(FileAccess.get_file_as_string(kit_path))
	_is_town = str(_kit.get("mode", "slice")) == "town"
	_medallion_anchor = _kit.get("plaza_medallion_anchor", {})
	for k in _kit.get("materials", {}):
		var res: Resource = load(str(_kit.materials[k]))
		if res is Material:
			_mats[k] = res
	if not _mats.has("house_trim_atlas"):
		var trim_res := load("res://assets/materials/maro_clean/mat_house_trim_atlas.tres")
		if trim_res is Material:
			_mats["house_trim_atlas"] = trim_res
	for id in _kit.get("plaza_plan_ids", []):
		_plaza_ids[str(id)] = true
	for id in _kit.get("bridge_plan_ids", []):
		_bridge_ids[str(id)] = true
	for id in _kit.get("shore_ramp_plan_ids", []):
		_shore_ids[str(id)] = true

	_init_tuned_materials()
	_init_shared_meshes()
	_shadow_proxy_root = Node3D.new()
	_shadow_proxy_root.name = "ShadowProxies"
	add_child(_shadow_proxy_root)

	var geo := get_parent().get_node_or_null("Geometry")
	if geo == null:
		return
	var baked_path: String = str(geo.get("baked_path"))
	var baked: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(baked_path))
	_baked = baked
	_compute_bridge_piers(baked)
	var solids_by_id := {}
	var solids_by_plan := {}
	for s in baked.get("solids", []):
		solids_by_id[str(s.id)] = s
		if not solids_by_plan.has(str(s.plan_id)):
			solids_by_plan[str(s.plan_id)] = s
	var doors_by_plan := {}
	for d in baked.get("decor", []):
		if str(d.get("kind", "")) == "door":
			doors_by_plan[str(d.plan_id)] = d

	var tree_shifts: Dictionary = _kit.get("tree_shifts", {})
	var tree_positions: Array[Vector2] = []
	for s in baked.get("solids", []):
		if str(s.get("kind", "")) == "tree":
			var tp := _poly_center_xz(s.top)
			var tpid := str(s.get("plan_id", ""))
			if tree_shifts.has(tpid):
				var sh: Array = tree_shifts[tpid]
				tp += Vector2(float(sh[0]), float(sh[1]))
			elif not _is_town:
				if tpid == "tree_avenue_tavern":
					tp += Vector2(-1.58, 0.75)
				elif tpid == "tree_avenue_guard":
					tp += Vector2(-0.46, -1.25)
			tree_positions.append(tp)

	var batch_coping := SurfaceTool.new()
	batch_coping.begin(Mesh.PRIMITIVE_TRIANGLES)
	var batch_coping_tris := 0
	var batch_ashlar := SurfaceTool.new()
	batch_ashlar.begin(Mesh.PRIMITIVE_TRIANGLES)
	var batch_ashlar_tris := 0

	var town_batches: Dictionary = {}
	if _is_town:
		var st_roads := SurfaceTool.new(); st_roads.begin(Mesh.PRIMITIVE_TRIANGLES)
		var st_plazas := SurfaceTool.new(); st_plazas.begin(Mesh.PRIMITIVE_TRIANGLES)
		var st_st_treads := SurfaceTool.new(); st_st_treads.begin(Mesh.PRIMITIVE_TRIANGLES)
		var st_st_cheeks := SurfaceTool.new(); st_st_cheeks.begin(Mesh.PRIMITIVE_TRIANGLES)
		var st_st_caps := SurfaceTool.new(); st_st_caps.begin(Mesh.PRIMITIVE_TRIANGLES)
		var st_bed_curbs := SurfaceTool.new(); st_bed_curbs.begin(Mesh.PRIMITIVE_TRIANGLES)
		var st_bed_soil := SurfaceTool.new(); st_bed_soil.begin(Mesh.PRIMITIVE_TRIANGLES)
		var bush_buckets: Array = []
		for _bi in range(_bush_meshes.size()):
			bush_buckets.append([])
		var empty_xfs: Array[Transform3D] = []
		var empty_boxes: Array[Dictionary] = []
		town_batches = {
			"roads": st_roads, "roads_tris": 0,
			"plazas": st_plazas, "plazas_tris": 0,
			"stair_treads": st_st_treads, "stair_treads_tris": 0,
			"stair_cheeks": st_st_cheeks, "stair_cheeks_tris": 0,
			"stair_caps": st_st_caps, "stair_caps_tris": 0,
			"bed_curbs": st_bed_curbs, "bed_curbs_tris": 0,
			"bed_soil": st_bed_soil, "bed_soil_tris": 0,
			"bed_bush_buckets": bush_buckets,
			"bed_bench_xfs": empty_xfs.duplicate(),
			"bed_pad_boxes": empty_boxes.duplicate(),
			"lantern_xfs": empty_xfs.duplicate(),
			"banner_xfs": empty_xfs.duplicate(),
		}

	var walk_y_offsets: Dictionary = _compute_walk_y_offsets(baked)
	var walk_stair_polys: Array[Dictionary] = []
	if _is_town:
		walk_stair_polys = _collect_walk_stair_polys(baked)
	var lower_walks: Array[Dictionary] = []
	for s in baked.get("solids", []):
		var sk := str(s.get("kind", ""))
		if sk in ["walk", "stair", "water_floor"]:
			var stop: Array = s.get("top", [])
			if stop.size() >= 3:
				var smm := _poly_min_max_y(stop, 0.0)
				lower_walks.append({"kind": sk, "rect": _poly_aabb_xz(stop, 1.5), "min_y": smm.x, "max_y": smm.y})
	var road_skirt_boxes: Array[Dictionary] = []

	var fence_stone_boxes: Array[Dictionary] = []
	var fence_cap_boxes: Array[Dictionary] = []
	var fence_timber_boxes: Array[Dictionary] = []
	var fence_iron_boxes: Array[Dictionary] = []
	var placed_fence_posts_xz: Array[Vector2] = []

	var foundation_bush_xfs: Array[Transform3D] = []
	var foundation_rock_xfs: Array[Transform3D] = []
	var lot_infill_boxes: Array[Dictionary] = []
	var lot_plinth_cap_boxes: Array[Dictionary] = []
	var avoid_masks: Array[Dictionary] = _collect_avoid_masks(baked)
	var pit_apron_quads: Array = []
	var gate_bracket_boxes: Array[Dictionary] = []
	var med_trigger := str(_medallion_anchor.get("trigger_walk_id", "central_compass_plaza"))
	var fountain_plan_id := str(_medallion_anchor.get("plan_id", "Plaza_AstrolabeFountain"))

	for child in geo.get_children():
		if child is Area3D:
			var rec_mesh := child.get_node_or_null("mesh")
			if rec_mesh is MeshInstance3D:
				rec_mesh.visible = false
			continue
		if child is MeshInstance3D:
			var cname := str(child.name)
			if cname.begins_with("door__"):
				child.visible = false
			elif child.has_meta("plan_id") and _is_water_node(baked, cname):
				_skin_water(child)
			continue
		if not (child is StaticBody3D):
			continue
		var kind := str(child.get_meta("kind", ""))
		var plan_id := str(child.get_meta("plan_id", ""))
		var solid: Dictionary = solids_by_id.get(str(child.name), {})
		var is_fade := child.is_in_group("camera_fade")
		match kind:
			"ground":
				_skin_ground(child)
			"walk":
				if _bridge_ids.has(plan_id):
					_skin_bridge_arched(child, solid)
				else:
					var is_plaza := _plaza_ids.has(plan_id)
					var rate := 0.56 if is_plaza else 0.72
					var walk_dy := float(walk_y_offsets.get(str(child.name), 0.0))
					if _is_town:
						if is_plaza:
							town_batches["plazas_tris"] += _append_body_to_batch(child, town_batches["plazas"] as SurfaceTool, rate, 0.88, 1.0, false, {}, false, walk_dy)
						else:
							town_batches["roads_tris"] += _append_body_to_batch(child, town_batches["roads"] as SurfaceTool, rate, 0.88, 1.0, false, {}, false, walk_dy)
						_append_walk_skirts(road_skirt_boxes, solid, walk_dy, walk_stair_polys)
					else:
						var mat: Material = _plaza_mat if is_plaza else _road_mat
						_skin_box_uv_body(child, mat, rate, 0.88, 1.0, false, walk_dy)
					if plan_id == med_trigger:
						if _is_town:
							var f_solid: Dictionary = solids_by_plan.get(fountain_plan_id, {})
							var f_top: Array = f_solid.get("top", solid.get("top", []))
							var f_center := _poly_center_xz(f_top)
							var f_y := float(_medallion_anchor.get("fountain_y", 5.2))
							_add_plaza_compass_medallion(child, solid, f_center, f_y, false)
						else:
							_add_plaza_compass_medallion(child, solid)
					elif plan_id == "south_bridge_forecourt":
						_add_forecourt_perimeter_curbs(solid, fence_stone_boxes, fence_cap_boxes, fence_iron_boxes, placed_fence_posts_xz)
					elif not _is_town and plan_id == "avenue_south_main_gate":
						_add_avenue_east_garden_kerbs(fence_stone_boxes, fence_cap_boxes)
			"water_floor":
				_skin_water_floor(child)
			"stair":
				_skin_stair_or_ramp(child, plan_id, solid, town_batches)
			"wall", "post":
				if plan_id.begins_with("Gate_") and str(child.name).contains("__passage"):
					var gw_mi := child.get_node_or_null("mesh") as MeshInstance3D
					if gw_mi != null:
						gw_mi.visible = false
					continue
				var w_top: Array = solid.get("top", [])
				var w_bot := float(solid.get("bottom_y", 0.0))
				var w_mm := _poly_min_max_y(w_top, w_bot + 1.0)
				var w_h := (w_mm.x - w_bot) if not w_top.is_empty() else 1.0
				var is_fort := (plan_id.begins_with("Gate_") or w_h > 1.2)
				if is_fort:
					if is_fade and w_h > 1.2:
						_skin_box_uv_body(child, _mats["stone_coping"], 0.50, 0.82, 1.0, true)
					else:
						batch_coping_tris += _append_body_to_batch(child, batch_coping, 0.50, 0.82, 1.0, kind == "wall", solid, true)
				else:
					_emit_context_fence_or_post(child, kind, plan_id, solid, w_h, fence_stone_boxes, fence_cap_boxes, fence_timber_boxes, fence_iron_boxes, placed_fence_posts_xz)
			"retaining":
				if _bridge_ids.has(plan_id) or (plan_id.begins_with("Gate_") and str(child.name).contains("__passage")):
					var rmi := child.get_node_or_null("mesh") as MeshInstance3D
					if rmi != null:
						rmi.visible = false
				else:
					var r_top: Array = solid.get("top", [])
					var r_h := (float(r_top[0][1]) - float(solid.get("bottom_y", 0.0))) if not r_top.is_empty() else 1.0
					if is_fade and r_h > 1.2:
						_skin_box_uv_body(child, _ashlar_mat, 0.36, 0.74, 1.0, true)
					else:
						batch_ashlar_tris += _append_body_to_batch(child, batch_ashlar, 0.36, 0.74, 1.0, false, solid)
						if not r_top.is_empty():
							batch_coping_tris += _append_solid_cap_st(batch_coping, solid, 0.035, 0.065)
					batch_ashlar_tris += _append_retaining_skirt(batch_ashlar, solid, baked, lower_walks)
			"bed":
				_skin_bed(child, solid, tree_positions, pit_apron_quads, town_batches)
			"tree":
				_skin_tree(child, solid)
			"mass":
				if doors_by_plan.has(plan_id):
					_skin_building(child, plan_id, solid, doors_by_plan[plan_id], baked, foundation_bush_xfs, foundation_rock_xfs, lot_infill_boxes, lot_plinth_cap_boxes, avoid_masks)
				elif plan_id == "Plaza_AstrolabeFountain":
					_skin_plaza_fountain(child, solid)
				elif str(child.name).contains("__tower_") or str(child.name).contains("__lintel"):
					_skin_gate_piece(child, plan_id, solid, gate_bracket_boxes, town_batches)
				else:
					_skin_city_wall(child, solid)

	var batched_root := Node3D.new()
	batched_root.name = "BatchedMasonry"
	add_child(batched_root)
	if _is_town:
		_commit_town_batches(batched_root, town_batches)
		if not road_skirt_boxes.is_empty():
			var mi_rs := _make_merged_boxes_mi(road_skirt_boxes, _ashlar_mat, 0.36)
			mi_rs.name = "BatchedRoadSkirts"
			mi_rs.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			batched_root.add_child(mi_rs)
	if batch_coping_tris > 0:
		batch_coping.generate_tangents()
		var mi_c := MeshInstance3D.new()
		mi_c.name = "BatchedWallsPosts"
		mi_c.mesh = batch_coping.commit()
		mi_c.material_override = _mats["stone_coping"]
		mi_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		batched_root.add_child(mi_c)
	if batch_ashlar_tris > 0:
		batch_ashlar.generate_tangents()
		var mi_a := MeshInstance3D.new()
		mi_a.name = "BatchedRetaining"
		mi_a.mesh = batch_ashlar.commit()
		mi_a.material_override = _ashlar_mat
		mi_a.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		batched_root.add_child(mi_a)
	if not fence_stone_boxes.is_empty():
		var mi_fs := _make_merged_boxes_mi(fence_stone_boxes, _ashlar_mat, 0.46)
		mi_fs.name = "BatchedFenceStone"
		mi_fs.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		batched_root.add_child(mi_fs)
	if not fence_cap_boxes.is_empty():
		var mi_fc := _make_merged_boxes_mi(fence_cap_boxes, _mats["stone_coping"], 0.56)
		mi_fc.name = "BatchedFenceCaps"
		mi_fc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		batched_root.add_child(mi_fc)
	if not fence_timber_boxes.is_empty():
		var mi_ft := _make_merged_boxes_mi(fence_timber_boxes, _mats["oak_timber"], 0.62)
		mi_ft.name = "BatchedFenceTimber"
		mi_ft.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		batched_root.add_child(mi_ft)
	if not fence_iron_boxes.is_empty() or not gate_bracket_boxes.is_empty():
		var all_iron: Array[Dictionary] = []
		all_iron.append_array(fence_iron_boxes)
		all_iron.append_array(gate_bracket_boxes)
		var mi_fi := _make_merged_boxes_mi(all_iron, _mats["wrought_iron"], 0.85)
		mi_fi.name = "BatchedFenceIron"
		mi_fi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		batched_root.add_child(mi_fi)
	if not pit_apron_quads.is_empty():
		var st_apron := SurfaceTool.new()
		st_apron.begin(Mesh.PRIMITIVE_TRIANGLES)
		for ap_entry: Dictionary in pit_apron_quads:
			var qpts: Array = ap_entry.pts as Array
			var ay := float(ap_entry.y)
			var ay_bot := ay - 1.25
			var qa := Vector3((qpts[0] as Vector2).x, ay, (qpts[0] as Vector2).y)
			var qb := Vector3((qpts[1] as Vector2).x, ay, (qpts[1] as Vector2).y)
			var qc := Vector3((qpts[2] as Vector2).x, ay, (qpts[2] as Vector2).y)
			var qd := Vector3((qpts[3] as Vector2).x, ay, (qpts[3] as Vector2).y)
			_add_quad_st(st_apron, qa, qb, qc, qd, 0.72)
			for qi in range(4):
				var p_a: Vector2 = qpts[qi] as Vector2
				var p_b: Vector2 = qpts[(qi + 1) % 4] as Vector2
				_add_quad_st(
					st_apron,
					Vector3(p_a.x, ay, p_a.y),
					Vector3(p_a.x, ay_bot, p_a.y),
					Vector3(p_b.x, ay_bot, p_b.y),
					Vector3(p_b.x, ay, p_b.y),
					0.60
				)
		st_apron.generate_tangents()
		var mi_ap := MeshInstance3D.new()
		mi_ap.name = "BatchedPitAprons"
		mi_ap.mesh = st_apron.commit()
		mi_ap.material_override = _road_mat
		mi_ap.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		batched_root.add_child(mi_ap)
	if not lot_infill_boxes.is_empty():
		var mi_lot := _make_merged_boxes_mi(lot_infill_boxes, _mats["stone_plinth"], 0.42)
		mi_lot.name = "LotGroundInfills"
		mi_lot.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		batched_root.add_child(mi_lot)
	if not lot_plinth_cap_boxes.is_empty():
		var mi_lcap := _make_merged_boxes_mi(lot_plinth_cap_boxes, _mats["stone_coping"], 0.48)
		mi_lcap.name = "LotPlinthCaps"
		mi_lcap.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		batched_root.add_child(mi_lcap)

	_spawn_walk_border_dressing(baked, avoid_masks, foundation_bush_xfs, foundation_rock_xfs)
	_spawn_foundation_dressing(foundation_bush_xfs, foundation_rock_xfs)
	_spawn_urban_dressing(baked, town_batches)
	_tune_river_water(baked)
	_build_grass_carpet(baked)
	_add_drifting_leaves_particles()
	_build_scenic_backdrop(baked)

func _commit_batch_surface(parent: Node3D, st: SurfaceTool, tri_count: int, node_name: String, mat: Material, cast_shadows: bool) -> void:
	if tri_count <= 0:
		return
	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.name = node_name
	mi.mesh = st.commit()
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)

func _commit_town_batches(batched_root: Node3D, tb: Dictionary) -> void:
	_commit_batch_surface(batched_root, tb["roads"] as SurfaceTool, int(tb["roads_tris"]), "BatchedRoads", _road_mat, false)
	_commit_batch_surface(batched_root, tb["plazas"] as SurfaceTool, int(tb["plazas_tris"]), "BatchedPlazas", _plaza_mat, false)
	_commit_batch_surface(batched_root, tb["stair_treads"] as SurfaceTool, int(tb["stair_treads_tris"]), "BatchedStairTreads", _mats["terrace_slate"], true)
	_commit_batch_surface(batched_root, tb["stair_cheeks"] as SurfaceTool, int(tb["stair_cheeks_tris"]), "BatchedStairCheeks", _ashlar_mat, true)
	_commit_batch_surface(batched_root, tb["stair_caps"] as SurfaceTool, int(tb["stair_caps_tris"]), "BatchedStairCaps", _mats["stone_coping"], false)
	_commit_batch_surface(batched_root, tb["bed_curbs"] as SurfaceTool, int(tb["bed_curbs_tris"]), "BatchedBedCurbs", _curb_mat, false)
	_commit_batch_surface(batched_root, tb["bed_soil"] as SurfaceTool, int(tb["bed_soil_tris"]), "BatchedBedSoil", _soil_mat, false)
	var pad_boxes: Array[Dictionary] = tb["bed_pad_boxes"] as Array[Dictionary]
	if not pad_boxes.is_empty():
		var mi_pad := _make_merged_boxes_mi(pad_boxes, _plaza_mat, 0.58)
		mi_pad.name = "BatchedBedPads"
		mi_pad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		batched_root.add_child(mi_pad)
	var bush_buckets: Array = tb["bed_bush_buckets"] as Array
	for bi in range(mini(bush_buckets.size(), _bush_meshes.size())):
		var arr: Array = bush_buckets[bi] as Array
		if not arr.is_empty():
			batched_root.add_child(_make_multimesh(_bush_meshes[bi], arr, "BatchedBedBushLeaf_%d" % bi, false))

func _make_core_mat(leaf_mat: ShaderMaterial) -> ShaderMaterial:
	var m := leaf_mat.duplicate() as ShaderMaterial
	m.set_shader_parameter("use_alpha_scissor", 0.0)
	m.set_shader_parameter("alpha_scissor", 0.0)
	return m

func _init_tuned_materials() -> void:
	var shaders: Dictionary = _kit.get("shaders", {})
	var textures: Dictionary = _kit.get("textures", {})

	var soil_shd := (_mats["plaster"] as ShaderMaterial).duplicate() as ShaderMaterial
	var loam_path := str(textures.get("loam_mulch", ""))
	if loam_path != "":
		var loam_tex := load(loam_path) as Texture2D
		if loam_tex != null:
			soil_shd.set_shader_parameter("albedo_texture", loam_tex)
			soil_shd.set_shader_parameter("use_normal_map", false)
	soil_shd.set_shader_parameter("albedo_tint", Color(1.38, 1.32, 1.24, 1.0))
	soil_shd.set_shader_parameter("albedo_gamma", 0.72)
	soil_shd.set_shader_parameter("albedo_saturation", 0.78)
	soil_shd.set_shader_parameter("uv_scale", Vector2(2.4, 2.4))
	soil_shd.set_shader_parameter("normal_scale", 0.0)
	soil_shd.set_shader_parameter("roughness_base", 0.95)
	soil_shd.set_shader_parameter("specular_val", 0.03)
	soil_shd.set_shader_parameter("painterly_drift_strength", 0.20)
	soil_shd.set_shader_parameter("vcol_strength", 0.45)
	soil_shd.set_shader_parameter("ao_dark_power", 0.55)
	soil_shd.set_shader_parameter("shadow_floor", 0.28)
	_soil_mat = soil_shd

	_terrain_mat = (_mats["alpine_terrain"] as ShaderMaterial).duplicate()
	_terrain_mat.set_shader_parameter("grass_hollow_emerald", Color(0.34, 0.53, 0.25, 1.0))
	_terrain_mat.set_shader_parameter("grass_mid_olive", Color(0.48, 0.65, 0.30, 1.0))
	_terrain_mat.set_shader_parameter("grass_sunlit_olive", Color(0.59, 0.72, 0.35, 1.0))
	_terrain_mat.set_shader_parameter("shadow_teal", Color(0.52, 0.64, 0.80, 1.0))
	_terrain_mat.set_shader_parameter("rock_warm", Color(0.76, 0.70, 0.58, 1.0))
	_terrain_mat.set_shader_parameter("rock_grey", Color(0.56, 0.59, 0.62, 1.0))
	_terrain_mat.set_shader_parameter("rock_crevice", Color(0.39, 0.41, 0.48, 1.0))
	_terrain_mat.set_shader_parameter("shore_sand", Color(0.72, 0.65, 0.49, 1.0))
	_terrain_mat.set_shader_parameter("cliff_tex_scale", 0.048)
	_terrain_mat.set_shader_parameter("cliff_tex_strength", 0.34)
	_terrain_mat.set_shader_parameter("valley_mist_color", Color(0.56, 0.68, 0.80, 1.0))
	_terrain_mat.set_shader_parameter("aerial_haze_color", Color(0.52, 0.70, 0.90, 1.0))
	_terrain_mat.set_shader_parameter("waterfall_gorge_wetness", 0.72)
	var wf_west := Vector2(-60.1, 22.6)
	var wf_east := Vector2(24.5, 68.5)
	if _is_town:
		var wfs: Array = _kit.get("backdrop", {}).get("waterfalls", [])
		if wfs.size() >= 1:
			var wp0: Array = wfs[0].get("pos", [-88.0, 0.0, 26.0])
			var wd0: Array = wfs[0].get("fwd", [1.0, 0.0, 0.0])
			wf_west = Vector2(float(wp0[0]) + float(wd0[0]) * 8.0, float(wp0[2]) + float(wd0[2]) * 8.0)
		if wfs.size() >= 2:
			var wp1: Array = wfs[1].get("pos", [58.0, 0.0, 56.0])
			var wd1: Array = wfs[1].get("fwd", [0.0, 0.0, 1.0])
			wf_east = Vector2(float(wp1[0]) + float(wd1[0]) * 8.0, float(wp1[2]) + float(wd1[2]) * 8.0)
	_terrain_mat.set_shader_parameter("waterfall_west_xz", wf_west)
	_terrain_mat.set_shader_parameter("waterfall_east_xz", wf_east)

	_cliff_mat = _terrain_mat.duplicate() as ShaderMaterial
	_cliff_mat.set_shader_parameter("rock_warm", Color(0.78, 0.72, 0.60, 1.0))
	_cliff_mat.set_shader_parameter("rock_grey", Color(0.58, 0.60, 0.63, 1.0))
	_cliff_mat.set_shader_parameter("rock_crevice", Color(0.41, 0.43, 0.48, 1.0))
	_cliff_mat.set_shader_parameter("cliff_tex_scale", 0.032)
	_cliff_mat.set_shader_parameter("cliff_tex_strength", 0.24)

	_road_mat = (_mats["road_cobble"] as ShaderMaterial).duplicate()
	_road_mat.set_shader_parameter("tile_variation_strength", 0.22)
	_road_mat.set_shader_parameter("tile_grid_size", Vector2(6.0, 5.0))
	_road_mat.set_shader_parameter("painterly_drift_strength", 0.26)
	_road_mat.set_shader_parameter("wear_path_strength", 0.20)
	_road_mat.set_shader_parameter("normal_scale", 0.78)
	_road_mat.set_shader_parameter("roughness_base", 0.76)
	_road_mat.set_shader_parameter("roughness_variation", 0.16)
	_road_mat.set_shader_parameter("specular_val", 0.20)
	_road_mat.set_shader_parameter("edge_highlight_strength", 0.10)
	_road_mat.set_shader_parameter("albedo_tint", Color(0.80, 0.74, 0.65, 1.0))

	_plaza_mat = (_mats["plaza_flagstone"] as ShaderMaterial).duplicate()
	_plaza_mat.set_shader_parameter("tile_variation_strength", 0.20)
	_plaza_mat.set_shader_parameter("tile_grid_size", Vector2(5.0, 4.0))
	_plaza_mat.set_shader_parameter("painterly_drift_strength", 0.24)
	_plaza_mat.set_shader_parameter("normal_scale", 0.64)
	_plaza_mat.set_shader_parameter("roughness_base", 0.74)
	_plaza_mat.set_shader_parameter("roughness_variation", 0.16)
	_plaza_mat.set_shader_parameter("specular_val", 0.18)
	_plaza_mat.set_shader_parameter("edge_highlight_strength", 0.10)
	_plaza_mat.set_shader_parameter("albedo_tint", Color(0.84, 0.79, 0.71, 1.0))

	_radial_plaza_mat = (_mats["road_cobble"] as ShaderMaterial).duplicate()
	_radial_plaza_mat.set_shader_parameter("uv_scale", Vector2(1.0, 1.0))
	_radial_plaza_mat.set_shader_parameter("painterly_drift_strength", 0.24)
	_radial_plaza_mat.set_shader_parameter("tile_variation_strength", 0.22)
	_radial_plaza_mat.set_shader_parameter("tile_grid_size", Vector2(5.0, 4.0))
	_radial_plaza_mat.set_shader_parameter("normal_scale", 0.92)
	_radial_plaza_mat.set_shader_parameter("roughness_base", 0.68)
	_radial_plaza_mat.set_shader_parameter("roughness_variation", 0.18)
	_radial_plaza_mat.set_shader_parameter("specular_val", 0.22)
	_radial_plaza_mat.set_shader_parameter("edge_highlight_strength", 0.10)
	_radial_plaza_mat.set_shader_parameter("albedo_tint", Color(0.82, 0.78, 0.69, 1.0))
	_radial_plaza_mat.set_shader_parameter("albedo_saturation", 0.74)

	_ashlar_mat = (_mats["ashlar"] as ShaderMaterial).duplicate()
	_ashlar_mat.set_shader_parameter("albedo_tint", Color(0.78, 0.73, 0.64, 1.0))
	_ashlar_mat.set_shader_parameter("painterly_drift_strength", 0.22)
	_ashlar_mat.set_shader_parameter("normal_scale", 0.86)
	_ashlar_mat.set_shader_parameter("roughness_base", 0.68)
	_ashlar_mat.set_shader_parameter("specular_val", 0.26)
	_ashlar_mat.set_shader_parameter("edge_highlight_strength", 0.12)
	_ashlar_mat.set_shader_parameter("vcol_strength", 1.10)

	_curb_mat = (_mats["stone_coping"] as ShaderMaterial).duplicate()
	_curb_mat.set_shader_parameter("albedo_tint", Color(0.79, 0.76, 0.68, 1.0))
	_curb_mat.set_shader_parameter("painterly_drift_strength", 0.22)
	_curb_mat.set_shader_parameter("normal_scale", 0.88)
	_curb_mat.set_shader_parameter("roughness_base", 0.66)
	_curb_mat.set_shader_parameter("damp_band_height", 0.16)
	_curb_mat.set_shader_parameter("damp_strength", 0.24)
	_curb_mat.set_shader_parameter("vcol_strength", 1.15)

	_fountain_ashlar_mat = (_mats["stone_coping"] as ShaderMaterial).duplicate() as ShaderMaterial
	_fountain_ashlar_mat.set_shader_parameter("uv_scale", Vector2(1.15, 1.15))
	_fountain_ashlar_mat.set_shader_parameter("albedo_tint", Color(0.94, 0.91, 0.83, 1.0))
	_fountain_ashlar_mat.set_shader_parameter("normal_scale", 0.28)
	_fountain_ashlar_mat.set_shader_parameter("roughness_base", 0.50)
	_fountain_ashlar_mat.set_shader_parameter("damp_band_height", 0.20)
	_fountain_ashlar_mat.set_shader_parameter("damp_strength", 0.0)

	_fountain_floor_mat = (_mats["stone_coping"] as ShaderMaterial).duplicate()
	_fountain_floor_mat.set_shader_parameter("uv_scale", Vector2(1.4, 1.4))
	_fountain_floor_mat.set_shader_parameter("albedo_tint", Color(0.95, 0.91, 0.82, 1.0))
	_fountain_floor_mat.set_shader_parameter("normal_scale", 0.18)
	_fountain_floor_mat.set_shader_parameter("roughness_base", 0.42)
	_fountain_floor_mat.set_shader_parameter("painterly_drift_strength", 0.10)
	_fountain_floor_mat.set_shader_parameter("tile_variation_strength", 0.06)

	var bark_rich := (_mats["bark"] as ShaderMaterial).duplicate() as ShaderMaterial
	bark_rich.set_shader_parameter("albedo_tint", Color(0.92, 0.84, 0.74, 1.0))
	bark_rich.set_shader_parameter("albedo_gamma", 0.90)
	bark_rich.set_shader_parameter("albedo_saturation", 0.96)
	bark_rich.set_shader_parameter("normal_scale", 0.88)
	bark_rich.set_shader_parameter("shadow_tint", Color(0.50, 0.48, 0.56, 1.0))
	_mats["bark"] = bark_rich

	_fountain_water_mat = ShaderMaterial.new()
	_fountain_water_mat.shader = load(str(shaders.fountain_water)) as Shader
	_fountain_water_mat.set_shader_parameter("shallow_aqua", Color(0.42, 0.88, 0.92, 1.0))
	_fountain_water_mat.set_shader_parameter("deep_turquoise", Color(0.24, 0.74, 0.88, 1.0))
	_fountain_water_mat.set_shader_parameter("foam_white", Color(0.86, 0.95, 0.98, 1.0))
	_fountain_water_mat.set_shader_parameter("caustic_strength", 0.24)
	_fountain_water_mat.set_shader_parameter("refraction_strength", 0.0008)

	_fountain_jet_mat = ShaderMaterial.new()
	_fountain_jet_mat.shader = load(str(shaders.fountain_jet)) as Shader

	var spout_shd := Shader.new()
	spout_shd.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_burley, specular_schlick_ggx;
uniform vec4 core_aqua : source_color = vec4(0.38, 0.84, 0.96, 1.0);
uniform vec4 foam_white : source_color = vec4(0.96, 0.99, 1.00, 1.0);
float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}
float pnoise_x(vec2 p, float period_x) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float i0 = mod(i.x, period_x);
	float i1 = mod(i.x + 1.0, period_x);
	return mix(
		mix(hash21(vec2(i0, i.y)), hash21(vec2(i1, i.y)), f.x),
		mix(hash21(vec2(i0, i.y + 1.0)), hash21(vec2(i1, i.y + 1.0)), f.x),
		f.y
	);
}
void vertex() {
	float env = sin(clamp(UV.y, 0.0, 1.0) * 3.14159);
	float pulse = 0.5 + 0.5 * sin(UV.y * 16.0 - TIME * 11.0 + UV.x * 6.28318);
	VERTEX += NORMAL * (0.002 + 0.003 * pulse) * env;
}
void fragment() {
	float t = TIME * 2.5;
	float n1 = pnoise_x(vec2(UV.x * 8.0, UV.y * 3.0 - t * 1.55), 8.0);
	float n2 = pnoise_x(vec2(UV.x * 16.0, UV.y * 5.5 - t * 2.40), 16.0);
	float streak = smoothstep(0.24, 0.76, n1 * 0.52 + n2 * 0.48);
	float spout_foam = (1.0 - smoothstep(0.0, 0.24, UV.y)) * 0.60;
	float splash_foam = smoothstep(0.68, 0.96, UV.y) * 0.65;
	float aeration = clamp(streak * (0.45 + 0.45 * UV.y) + spout_foam + splash_foam, 0.0, 1.0);
	float ndotv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float soft_edge = smoothstep(0.0, 0.25, ndotv);
	float end_fade = 1.0 - smoothstep(0.84, 1.0, UV.y);
	ALBEDO = mix(core_aqua.rgb, foam_white.rgb, clamp(aeration * 0.85 + (1.0 - ndotv) * 0.28, 0.0, 1.0));
	EMISSION = mix(core_aqua.rgb, foam_white.rgb, 0.75) * (aeration * 0.18 + 0.06) * end_fade;
	ROUGHNESS = mix(0.08, 0.28, aeration);
	SPECULAR = 0.88;
	ALPHA = clamp(mix(0.56, 0.90, aeration) * soft_edge * end_fade, 0.0, 0.90);
}
"""
	_fountain_spout_mat = ShaderMaterial.new()
	_fountain_spout_mat.shader = spout_shd

	_house_fade_shader = load(str(shaders.house_fade)) as Shader

	_gate_arch_trim_mat = (_mats["house_trim_atlas"] as ShaderMaterial).duplicate() as ShaderMaterial
	_gate_arch_trim_mat.set_shader_parameter("albedo_tint", Color(0.79, 0.74, 0.61, 1.0))
	_gate_arch_trim_mat.set_shader_parameter("albedo_gamma", 1.06)
	_gate_arch_trim_mat.set_shader_parameter("albedo_saturation", 0.88)
	_gate_arch_trim_mat.set_shader_parameter("painterly_drift_strength", 0.20)
	_gate_arch_trim_mat.set_shader_parameter("vcol_strength", 1.12)
	_gate_arch_trim_mat.set_shader_parameter("ao_dark_power", 1.15)
	_gate_arch_trim_mat.set_shader_parameter("roughness_variation", 0.14)
	_gate_arch_trim_mat.set_shader_parameter("sun_tint", Color(0.98, 0.94, 0.85, 1.0))
	_gate_arch_trim_mat.set_shader_parameter("shadow_tint", Color(0.48, 0.53, 0.76, 1.0))
	_gate_arch_trim_mat.set_shader_parameter("edge_highlight_strength", 0.03)

	_gate_arch_plaster_mat = (_mats["plaster"] as ShaderMaterial).duplicate() as ShaderMaterial
	_gate_arch_plaster_mat.set_shader_parameter("albedo_tint", Color(0.78, 0.73, 0.62, 1.0))

	_birch_bark_mat = load("res://assets/materials/maro_clean/mat_birch_bark.tres") as Material

	var foliage_shd := load(str(shaders.foliage_tree)) as Shader
	var leaf_e := load(str(textures.leaf_emerald)) as Texture2D
	var leaf_b := load(str(textures.leaf_blossom)) as Texture2D
	var leaf_p := load(str(textures.leaf_pine)) as Texture2D
	var leaf_a := load("res://assets/models/env/maro-bell-v3/textures/maro_v3_genshin_leaves_apricot.png") as Texture2D
	if leaf_a == null:
		leaf_a = leaf_e

	_tree_emerald_mat = ShaderMaterial.new()
	_tree_emerald_mat.shader = foliage_shd
	_tree_emerald_mat.set_shader_parameter("albedo_texture", leaf_e)
	_tree_emerald_mat.set_shader_parameter("tint_color", Color(0.96, 1.00, 0.86, 1.0))
	_tree_emerald_mat.set_shader_parameter("shadow_tint", Color(0.20, 0.44, 0.58, 1.0))
	_tree_emerald_mat.set_shader_parameter("bounce_tint", Color(0.18, 0.38, 0.36, 1.0))
	_tree_emerald_mat.set_shader_parameter("backlight_color", Color(0.96, 0.92, 0.54, 1.0))
	_tree_emerald_mat.set_shader_parameter("backlight_strength", 0.28)
	_tree_emerald_mat.set_shader_parameter("rim_strength", 0.22)
	_tree_emerald_mat.set_shader_parameter("bounce_lift", 0.08)
	_tree_emerald_mat.set_shader_parameter("aerial_haze_strength", 0.35)
	_tree_emerald_mat.set_shader_parameter("alpha_scissor", 0.50)
	_tree_emerald_mat.set_shader_parameter("albedo_gamma", 1.08)
	_tree_emerald_mat.set_shader_parameter("albedo_saturation", 0.80)
	_tree_emerald_mat.set_shader_parameter("use_alpha_scissor", 1.0)
	_tree_emerald_mat.set_shader_parameter("wind_strength", 0.76)

	_tree_birch_mat = _tree_emerald_mat.duplicate() as ShaderMaterial
	_tree_birch_mat.set_shader_parameter("tint_color", Color(1.04, 1.00, 0.72, 1.0))
	_tree_birch_mat.set_shader_parameter("shadow_tint", Color(0.28, 0.50, 0.64, 1.0))
	_tree_birch_mat.set_shader_parameter("bounce_tint", Color(0.32, 0.48, 0.36, 1.0))
	_tree_birch_mat.set_shader_parameter("backlight_color", Color(1.00, 0.94, 0.58, 1.0))
	_tree_birch_mat.set_shader_parameter("backlight_strength", 0.28)
	_tree_birch_mat.set_shader_parameter("albedo_saturation", 0.78)

	_tree_cypress_mat = _tree_emerald_mat.duplicate() as ShaderMaterial
	_tree_cypress_mat.set_shader_parameter("albedo_texture", leaf_p)
	_tree_cypress_mat.set_shader_parameter("tint_color", Color(0.86, 0.95, 0.89, 1.0))
	_tree_cypress_mat.set_shader_parameter("shadow_tint", Color(0.24, 0.48, 0.64, 1.0))
	_tree_cypress_mat.set_shader_parameter("bounce_tint", Color(0.20, 0.40, 0.44, 1.0))
	_tree_cypress_mat.set_shader_parameter("backlight_color", Color(0.82, 0.90, 0.68, 1.0))
	_tree_cypress_mat.set_shader_parameter("backlight_strength", 0.22)
	_tree_cypress_mat.set_shader_parameter("wind_strength", 0.66)

	_tree_cypress_deep_mat = _tree_cypress_mat.duplicate() as ShaderMaterial
	_tree_cypress_deep_mat.set_shader_parameter("tint_color", Color(0.76, 0.87, 0.85, 1.0))
	_tree_cypress_deep_mat.set_shader_parameter("shadow_tint", Color(0.20, 0.42, 0.60, 1.0))
	_tree_cypress_deep_mat.set_shader_parameter("backlight_color", Color(0.72, 0.84, 0.68, 1.0))

	_tree_apricot_mat = _tree_emerald_mat.duplicate() as ShaderMaterial
	_tree_apricot_mat.set_shader_parameter("albedo_texture", leaf_a)
	_tree_apricot_mat.set_shader_parameter("tint_color", Color(1.18, 0.86, 0.26, 1.0))
	_tree_apricot_mat.set_shader_parameter("shadow_tint", Color(0.54, 0.40, 0.20, 1.0))
	_tree_apricot_mat.set_shader_parameter("bounce_tint", Color(0.76, 0.54, 0.22, 1.0))
	_tree_apricot_mat.set_shader_parameter("backlight_color", Color(1.18, 0.90, 0.34, 1.0))
	_tree_apricot_mat.set_shader_parameter("backlight_strength", 0.24)
	_tree_apricot_mat.set_shader_parameter("albedo_gamma", 1.02)
	_tree_apricot_mat.set_shader_parameter("albedo_saturation", 0.86)

	_tree_blossom_mat = ShaderMaterial.new()
	_tree_blossom_mat.shader = foliage_shd
	_tree_blossom_mat.set_shader_parameter("albedo_texture", leaf_b)
	_tree_blossom_mat.set_shader_parameter("tint_color", Color(1.12, 0.74, 0.84, 1.0))
	_tree_blossom_mat.set_shader_parameter("shadow_tint", Color(0.58, 0.40, 0.54, 1.0))
	_tree_blossom_mat.set_shader_parameter("bounce_tint", Color(0.76, 0.48, 0.58, 1.0))
	_tree_blossom_mat.set_shader_parameter("backlight_color", Color(1.14, 0.84, 0.92, 1.0))
	_tree_blossom_mat.set_shader_parameter("backlight_strength", 0.24)
	_tree_blossom_mat.set_shader_parameter("bounce_lift", 0.11)
	_tree_blossom_mat.set_shader_parameter("aerial_haze_strength", 0.35)
	_tree_blossom_mat.set_shader_parameter("alpha_scissor", 0.50)
	_tree_blossom_mat.set_shader_parameter("albedo_saturation", 0.88)
	_tree_blossom_mat.set_shader_parameter("use_alpha_scissor", 1.0)
	_tree_blossom_mat.set_shader_parameter("wind_strength", 0.72)

	_tree_cream_blush_mat = _tree_blossom_mat.duplicate() as ShaderMaterial
	_tree_cream_blush_mat.set_shader_parameter("tint_color", Color(1.00, 0.97, 0.94, 1.0))
	_tree_cream_blush_mat.set_shader_parameter("shadow_tint", Color(0.56, 0.52, 0.74, 1.0))
	_tree_cream_blush_mat.set_shader_parameter("backlight_color", Color(1.00, 0.96, 0.92, 1.0))

	_bush_emerald_mat = _tree_emerald_mat.duplicate() as ShaderMaterial
	_bush_emerald_mat.set_shader_parameter("tint_color", Color(0.84, 0.89, 0.78, 1.0))
	_bush_emerald_mat.set_shader_parameter("albedo_saturation", 0.60)
	_bush_emerald_mat.set_shader_parameter("backlight_strength", 0.14)

	_bush_birch_mat = _tree_birch_mat.duplicate() as ShaderMaterial
	_bush_birch_mat.set_shader_parameter("tint_color", Color(0.90, 0.91, 0.74, 1.0))
	_bush_birch_mat.set_shader_parameter("albedo_saturation", 0.58)
	_bush_birch_mat.set_shader_parameter("backlight_strength", 0.14)

	_bush_apricot_mat = _tree_apricot_mat.duplicate() as ShaderMaterial
	_bush_apricot_mat.set_shader_parameter("tint_color", Color(0.92, 0.93, 0.80, 1.0))
	_bush_apricot_mat.set_shader_parameter("albedo_saturation", 0.52)
	_bush_apricot_mat.set_shader_parameter("backlight_strength", 0.14)

	_bush_cream_blush_mat = _tree_cream_blush_mat.duplicate() as ShaderMaterial
	_bush_cream_blush_mat.set_shader_parameter("albedo_saturation", 0.72)

	_core_emerald_mat = _make_core_mat(_tree_emerald_mat)
	_core_birch_mat = _make_core_mat(_tree_birch_mat)
	_core_cypress_mat = _make_core_mat(_tree_cypress_mat)
	_core_cypress_deep_mat = _make_core_mat(_tree_cypress_deep_mat)
	_core_apricot_mat = _make_core_mat(_tree_apricot_mat)
	_core_blossom_mat = _make_core_mat(_tree_blossom_mat)
	_core_cream_blush_mat = _make_core_mat(_tree_cream_blush_mat)

	_wf_chute_mat = (_mats["waterfall"] as ShaderMaterial).duplicate()
	_wf_chute_mat.set_shader_parameter("water_deep", Color(0.06, 0.36, 0.66, 1.0))
	_wf_chute_mat.set_shader_parameter("water_turquoise", Color(0.20, 0.68, 0.88, 1.0))
	_wf_chute_mat.set_shader_parameter("foam_white", Color(0.95, 0.98, 1.00, 1.0))
	_wf_chute_mat.set_shader_parameter("edge_softness", 0.22)
	_wf_chute_mat.set_shader_parameter("opacity", 0.94)

	var pf_shd := load(str(shaders.plunge_foam)) as Shader
	_wf_foam_mat = ShaderMaterial.new()
	_wf_foam_mat.shader = pf_shd
	_wf_foam_mat.set_shader_parameter("foam_tint", Color(0.98, 0.995, 1.00, 1.0))
	_wf_foam_mat.set_shader_parameter("ripple_tint", Color(0.58, 0.90, 0.96, 0.94))
	_wf_foam_mat.set_shader_parameter("pocket_tint", Color(0.14, 0.62, 0.82, 1.0))
	_wf_foam_mat.set_shader_parameter("ring_frequency", 17.0)
	_wf_foam_mat.set_shader_parameter("opacity", 0.96)

	_wf_foam_core_mat = _wf_foam_mat.duplicate() as ShaderMaterial

	_fountain_splash_ring_mat = _wf_foam_mat.duplicate() as ShaderMaterial
	_fountain_splash_ring_mat.set_shader_parameter("foam_tint", Color(0.86, 0.95, 0.98, 1.0))
	_fountain_splash_ring_mat.set_shader_parameter("ripple_tint", Color(0.56, 0.88, 0.96, 0.90))
	_fountain_splash_ring_mat.set_shader_parameter("pocket_tint", Color(0.24, 0.72, 0.88, 0.75))
	_fountain_splash_ring_mat.set_shader_parameter("ring_frequency", 14.0)
	_fountain_splash_ring_mat.set_shader_parameter("opacity", 0.62)

func _init_shared_meshes() -> void:
	var props: Dictionary = _kit.get("props", {})
	var pack_path := str(props.get("tree_pack", ""))
	if pack_path != "":
		var pk_root: Node = _load_scene(pack_path).instantiate()
		var pack_specs := [
			["Emerald", _tree_emerald_mat, _core_emerald_mat],
			["Blossom", _tree_blossom_mat, _core_blossom_mat],
			["BirchSlender", _tree_birch_mat, _core_birch_mat],
			["CypressSpire", _tree_cypress_mat, _core_cypress_mat],
			["ApricotGolden", _tree_apricot_mat, _core_apricot_mat],
		]
		for ps in pack_specs:
			var prefix := str(ps[0])
			var cmat := ps[1] as Material
			var kmat := ps[2] as Material
			var t_mi := pk_root.find_child(prefix + "_Trunk", true, false) as MeshInstance3D
			var k_mi := pk_root.find_child(prefix + "_Core", true, false) as MeshInstance3D
			var c_mi := pk_root.find_child(prefix + "_LeafCards", true, false) as MeshInstance3D
			if c_mi == null:
				c_mi = pk_root.find_child(prefix + "_Canopy", true, false) as MeshInstance3D
			if t_mi != null and t_mi.mesh != null:
				var tm := t_mi.mesh.duplicate() as Mesh
				var trunk_mat: Material = _birch_bark_mat if (prefix == "BirchSlender" and _birch_bark_mat != null) else _mats["bark"]
				tm.surface_set_material(0, trunk_mat)
				_tree_meshes[prefix + "_Trunk"] = tm
			if k_mi != null and k_mi.mesh != null:
				var km := k_mi.mesh.duplicate() as Mesh
				km.surface_set_material(0, kmat)
				_tree_meshes[prefix + "_Core"] = km
			if c_mi != null and c_mi.mesh != null:
				var cm := c_mi.mesh.duplicate() as Mesh
				cm.surface_set_material(0, cmat)
				_tree_meshes[prefix + "_LeafCards"] = cm
			if prefix == "CypressSpire":
				if k_mi != null and k_mi.mesh != null:
					var km_d := k_mi.mesh.duplicate() as Mesh
					km_d.surface_set_material(0, _core_cypress_deep_mat)
					_tree_meshes["CypressSpireDeep_Core"] = km_d
				if c_mi != null and c_mi.mesh != null:
					var cm_d := c_mi.mesh.duplicate() as Mesh
					cm_d.surface_set_material(0, _tree_cypress_deep_mat)
					_tree_meshes["CypressSpireDeep_LeafCards"] = cm_d
		pk_root.free()

	if _is_town:
		var hero_assets: Dictionary = _kit.get("hero_assets", {})
		var hero_tree_path := str(hero_assets.get("tree_broadleaf", ""))
		if hero_tree_path != "":
			var ht_root: Node = _load_scene(hero_tree_path).instantiate()
			var ht_mi := _find_first_mesh_instance(ht_root)
			if ht_mi != null and ht_mi.mesh != null and ht_mi.mesh.get_surface_count() >= 2:
				var trunk_tex := _extract_hero_albedo_texture(ht_mi.mesh.surface_get_material(0), hero_tree_path)
				var trunk_mat := _get_hero_fade_material(trunk_tex, 0.90, 0.08, 0.86, Color(1.24, 1.12, 1.00, 1.0), Color(0.54, 0.46, 0.42, 1.0), 0.38)
				var canopy_palettes := {
					"Emerald": _tree_emerald_mat,
					"ApricotGolden": _tree_apricot_mat,
					"Blossom": _tree_blossom_mat,
				}
				for pal_name: String in canopy_palettes:
					var htm := ht_mi.mesh.duplicate() as Mesh
					if trunk_mat != null:
						htm.surface_set_material(0, trunk_mat)
					htm.surface_set_material(1, canopy_palettes[pal_name] as Material)
					_hero_tree_meshes[pal_name] = htm
			ht_root.free()

	var be_root: Node = _load_scene(str(props.bush_emerald)).instantiate()
	var be_leaves := be_root.find_child("LeafCards", true, false) as MeshInstance3D
	var be_core := be_root.find_child("CanopyCore", true, false) as MeshInstance3D
	if be_leaves != null and be_leaves.mesh != null:
		var green_variants := [
			[_bush_emerald_mat, _make_core_mat(_bush_emerald_mat)],
			[_bush_apricot_mat, _make_core_mat(_bush_apricot_mat)],
			[_bush_birch_mat, _make_core_mat(_bush_birch_mat)],
		]
		for gv in green_variants:
			var ml := be_leaves.mesh.duplicate() as Mesh
			ml.surface_set_material(0, gv[0] as Material)
			_bush_meshes.append(ml)
			_bush_mats.append(gv[0] as Material)
			if be_core != null and be_core.mesh != null:
				var mc := be_core.mesh.duplicate() as Mesh
				mc.surface_set_material(0, gv[1] as Material)
				_bush_core_meshes.append(mc)
			else:
				_bush_core_meshes.append(null)
	be_root.free()

	var bb_root: Node = _load_scene(str(props.bush_blossom)).instantiate()
	var bb_leaves := bb_root.find_child("LeafCards", true, false) as MeshInstance3D
	var bb_core := bb_root.find_child("CanopyCore", true, false) as MeshInstance3D
	if bb_leaves != null and bb_leaves.mesh != null:
		var m_blush := bb_leaves.mesh.duplicate() as Mesh
		m_blush.surface_set_material(0, _bush_cream_blush_mat)
		if m_blush.get_surface_count() > 1:
			m_blush.surface_set_material(1, _bush_emerald_mat)
		_bush_meshes.append(m_blush)
		_bush_mats.append(_bush_cream_blush_mat)
		if bb_core != null and bb_core.mesh != null:
			var mc_b := bb_core.mesh.duplicate() as Mesh
			mc_b.surface_set_material(0, _make_core_mat(_bush_cream_blush_mat))
			_bush_core_meshes.append(mc_b)
		else:
			_bush_core_meshes.append(null)
	bb_root.free()

	var ca_root: Node = _load_scene(str(props.cliff_outcrop_a)).instantiate()
	var ca_mi := ca_root.find_child("MaroCliffOutcropA", true, false) as MeshInstance3D
	if ca_mi != null and ca_mi.mesh != null:
		_cliff_mesh_a = ca_mi.mesh.duplicate()
		_cliff_mesh_a.surface_set_material(0, _cliff_mat)
	ca_root.free()

	var cb_root: Node = _load_scene(str(props.cliff_outcrop_b)).instantiate()
	var cb_mi := cb_root.find_child("MaroCliffOutcropB", true, false) as MeshInstance3D
	if cb_mi != null and cb_mi.mesh != null:
		_cliff_mesh_b = cb_mi.mesh.duplicate()
		_cliff_mesh_b.surface_set_material(0, _cliff_mat)
	cb_root.free()

func _append_solid_cap_st(st: SurfaceTool, solid: Dictionary, overhang: float, cap_h: float) -> int:
	var top: Array = solid.get("top", [])
	if top.size() != 4:
		return 0
	var y_mm := _poly_min_max_y(top, 0.0)
	if (y_mm.y - y_mm.x) > 0.15:
		return 0
	var f := _oriented_quad_frame(top)
	var c: Vector2 = f.c
	var bx: Vector3 = f.bx
	var bz: Vector3 = f.bz
	var w: float = f.w + overhang * 2.0
	var d: float = f.d + overhang * 2.0
	var y_top: float = f.y
	_append_curb_block_st(st, Vector3(c.x, y_top + cap_h * 0.35, c.y), bx, bz, w, d, cap_h, 0.98)
	return 12

func _append_prism_tri(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, min_y: float, span_y: float, rate: float, ao_lo: float, ao_hi: float) -> int:
	var n := (c - a).cross(b - a)
	if n.length_squared() < 1e-10:
		return 0
	n = n.normalized()
	st.set_normal(n)
	for p: Vector3 in [a, b, c]:
		var t := clampf((p.y - min_y) / span_y, 0.0, 1.0)
		var ao := lerpf(ao_lo, ao_hi, t)
		st.set_color(Color(ao, ao, ao, 1.0))
		st.set_uv(_box_uv(p, n, rate))
		st.add_vertex(p)
	return 1

func _append_closed_prism_st(st: SurfaceTool, solid: Dictionary, rate: float, ao_lo: float, ao_hi: float) -> int:
	var top: Array = solid.get("top", [])
	var n_pts := top.size()
	if n_pts < 3:
		return 0
	var pts: Array[Vector3] = []
	var min_top_y := INF
	var max_top_y := -INF
	for p in top:
		var v := Vector3(float(p[0]), float(p[1]), float(p[2]))
		pts.append(v)
		min_top_y = minf(min_top_y, v.y)
		max_top_y = maxf(max_top_y, v.y)
	var area2 := 0.0
	for i in range(n_pts):
		var a := pts[i]
		var b := pts[(i + 1) % n_pts]
		area2 += a.x * b.z - b.x * a.z
	if area2 < 0.0:
		pts.reverse()
	var bot_y := float(solid.get("bottom_y", min_top_y - 0.6)) - 0.02
	if min_top_y - bot_y < 0.06:
		bot_y = min_top_y - 0.14
	var bot: Array[Vector3] = []
	for v in pts:
		bot.append(Vector3(v.x, bot_y, v.z))
	var span_y := maxf(max_top_y - bot_y, 0.25)
	var added := 0
	for i in range(1, n_pts - 1):
		added += _append_prism_tri(st, pts[0], pts[i], pts[i + 1], bot_y, span_y, rate, ao_lo, ao_hi)
		added += _append_prism_tri(st, bot[0], bot[i + 1], bot[i], bot_y, span_y, rate, ao_lo, ao_hi)
	for i in range(n_pts):
		var j := (i + 1) % n_pts
		added += _append_prism_tri(st, pts[i], bot[i], bot[j], bot_y, span_y, rate, ao_lo, ao_hi)
		added += _append_prism_tri(st, pts[i], bot[j], pts[j], bot_y, span_y, rate, ao_lo, ao_hi)
	return added

func _append_body_to_batch(body: StaticBody3D, st: SurfaceTool, rate: float, ao_lo: float, ao_hi: float, add_cap := false, solid: Dictionary = {}, rebuild_prism := false, y_offset := 0.0) -> int:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi == null or mi.mesh == null:
		return 0
	mi.visible = false
	var added := 0
	if rebuild_prism and not solid.is_empty() and (solid.get("top", []) as Array).size() >= 3:
		added += _append_closed_prism_st(st, solid, rate, ao_lo, ao_hi)
	else:
		var faces := mi.mesh.get_faces()
		if faces.is_empty():
			return 0
		var min_y := INF
		var max_y := -INF
		for v in faces:
			min_y = minf(min_y, v.y + y_offset)
			max_y = maxf(max_y, v.y + y_offset)
		var span_y: float = maxf(max_y - min_y, 0.25)
		for i in range(0, faces.size(), 3):
			var a := faces[i] + Vector3(0.0, y_offset, 0.0)
			var b := faces[i + 1] + Vector3(0.0, y_offset, 0.0)
			var c := faces[i + 2] + Vector3(0.0, y_offset, 0.0)
			var n := (c - a).cross(b - a)
			if n.length_squared() < 1e-10:
				continue
			n = n.normalized()
			st.set_normal(n)
			for p: Vector3 in [a, b, c]:
				var t := clampf((p.y - min_y) / span_y, 0.0, 1.0)
				var ao := lerpf(ao_lo, ao_hi, t)
				st.set_color(Color(ao, ao, ao, 1.0))
				st.set_uv(_box_uv(p, n, rate))
				st.add_vertex(p)
			added += 1
	if add_cap and not solid.is_empty():
		added += _append_solid_cap_st(st, solid, 0.032, 0.06)
	return added

func _compute_walk_y_offsets(baked: Dictionary) -> Dictionary:
	var entries: Array[Dictionary] = []
	for s in baked.get("solids", []):
		if str(s.get("kind", "")) != "walk":
			continue
		var pid := str(s.get("plan_id", ""))
		if _bridge_ids.has(pid):
			continue
		var top: Array = s.get("top", [])
		if top.size() < 3:
			continue
		var is_plaza := _plaza_ids.has(pid)
		var is_med := pid.begins_with("central_compass_plaza")
		entries.append({
			"id": str(s.get("id", "")),
			"plan_id": pid,
			"y": float(top[0][1]),
			"rect": _poly_aabb_xz(top, 0.05),
			"is_plaza": is_plaza,
			"rank": (0 if is_med else (1 if is_plaza else 2)),
		})
	entries.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		if int(a.rank) != int(b.rank):
			return int(a.rank) < int(b.rank)
		return str(a.plan_id) < str(b.plan_id)
	)
	var offsets: Dictionary = {}
	var plaza_slots: Array[float] = [0.0, 0.004, 0.008, -0.004, 0.012, -0.008, 0.016]
	var road_slots: Array[float] = [-0.004, -0.008, 0.0, -0.012, 0.004, 0.008, 0.012, -0.016]
	for i in range(entries.size()):
		var cur := entries[i]
		if int(cur.rank) == 0:
			offsets[str(cur.id)] = 0.0
			continue
		var used: Array[float] = []
		for j in range(i):
			var prev := entries[j]
			if absf(float(cur.y) - float(prev.y)) < 0.025 and (cur.rect as Rect2).intersects(prev.rect as Rect2):
				used.append(float(offsets.get(str(prev.id), 0.0)))
		var slots := plaza_slots if bool(cur.is_plaza) else road_slots
		var chosen := slots[0]
		for sv in slots:
			var conflict := false
			for uv in used:
				if absf(sv - uv) < 0.002:
					conflict = true
					break
			if not conflict:
				chosen = sv
				break
		offsets[str(cur.id)] = chosen
	return offsets

func _collect_walk_stair_polys(baked: Dictionary) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for s in baked.get("solids", []):
		var k := str(s.get("kind", ""))
		if k != "walk" and k != "stair":
			continue
		var pid := str(s.get("plan_id", ""))
		if _bridge_ids.has(pid):
			continue
		var top: Array = s.get("top", [])
		if top.size() < 3:
			continue
		var mm := _poly_min_max_y(top, 0.0)
		out.append({
			"id": str(s.get("id", "")),
			"rect": _poly_aabb_xz(top, 0.45),
			"poly": top,
			"y": mm.y,
		})
	return out

func _append_walk_skirts(skirt_boxes: Array[Dictionary], solid: Dictionary, y_off: float, occluders: Array[Dictionary]) -> void:
	var top: Array = solid.get("top", [])
	var n := top.size()
	if n < 3:
		return
	var sid := str(solid.get("id", ""))
	var pts: Array[Vector3] = []
	for p in top:
		pts.append(Vector3(float(p[0]), float(p[1]) + y_off, float(p[2])))
	var area2 := 0.0
	for i in range(n):
		var a := pts[i]
		var b := pts[(i + 1) % n]
		area2 += a.x * b.z - b.x * a.z
	if area2 < 0.0:
		pts.reverse()
	var skirt_depth := 3.5
	var skirt_thick := 0.24
	for i in range(n):
		var pa := pts[i]
		var pb := pts[(i + 1) % n]
		var delta := pb - pa
		var horiz := Vector2(delta.x, delta.z)
		var elen := horiz.length()
		if elen < 0.15:
			continue
		var ed := horiz / elen
		var out_n := Vector2(ed.y, -ed.x)
		var segs := maxi(ceili(elen / 2.2), 1)
		for si in range(segs):
			var f0 := float(si) / float(segs)
			var f1 := float(si + 1) / float(segs)
			var p0 := pa.lerp(pb, f0)
			var p1 := pa.lerp(pb, f1)
			var mid := (p0 + p1) * 0.5
			var edge_y := minf(p0.y, p1.y)
			var probe := Vector2(mid.x, mid.z) + out_n * 0.28
			var covered := false
			for occ in occluders:
				if str(occ.id) == sid or float(occ.y) < edge_y - 0.16:
					continue
				if (occ.rect as Rect2).has_point(probe) and _point_in_poly_xz(probe, occ.poly as Array):
					covered = true
					break
			if covered:
				continue
			var slen := Vector2(p1.x - p0.x, p1.z - p0.z).length()
			var bx := Vector3(ed.x, 0.0, ed.y)
			var bz := Vector3(out_n.x, 0.0, out_n.y)
			skirt_boxes.append({
				"size": Vector3(slen + 0.14, skirt_depth, skirt_thick),
				"tf": Transform3D(Basis(bx, Vector3.UP, bz), Vector3(mid.x - out_n.x * 0.08, edge_y - 0.015 - skirt_depth * 0.5, mid.z - out_n.y * 0.08)),
			})

func _is_water_node(baked: Dictionary, node_name: String) -> bool:
	for w in baked.get("water", []):
		if str(w.id) == node_name:
			return true
	return false

func _load_scene(path: String) -> PackedScene:
	if not _scenes.has(path):
		_scenes[path] = PropPbrCalibrator.calibrated_scene(load(path), path)
	return _scenes[path]

func _disable_shadows_recursive(node: Node) -> void:
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_disable_shadows_recursive(ch)

func _poly_center_xz(top: Array) -> Vector2:
	var sx := 0.0
	var sz := 0.0
	for p in top:
		sx += float(p[0])
		sz += float(p[2])
	var n: int = maxi(top.size(), 1)
	return Vector2(sx / float(n), sz / float(n))

func _poly_min_max_y(top: Array, fallback_y: float) -> Vector2:
	if top.is_empty():
		return Vector2(fallback_y, fallback_y)
	var lo := INF
	var hi := -INF
	for p in top:
		lo = minf(lo, float(p[1]))
		hi = maxf(hi, float(p[1]))
	return Vector2(lo, hi)

func _box_uv(p: Vector3, n: Vector3, rate: float) -> Vector2:
	var an := n.abs()
	if an.y >= an.x and an.y >= an.z:
		return Vector2(p.x, p.z) * rate
	if an.x >= an.z:
		return Vector2(p.z, -p.y) * rate
	return Vector2(p.x, -p.y) * rate

func _rebuild_mesh_box_uv(mi: MeshInstance3D, mat: Material, rate: float, ao_lo: float, ao_hi: float, y_offset := 0.0) -> void:
	if mi.mesh == null:
		return
	var faces := mi.mesh.get_faces()
	if faces.is_empty():
		return
	var min_y := INF
	var max_y := -INF
	for v in faces:
		min_y = minf(min_y, v.y + y_offset)
		max_y = maxf(max_y, v.y + y_offset)
	var span_y: float = maxf(max_y - min_y, 0.25)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(0, faces.size(), 3):
		var a := faces[i] + Vector3(0.0, y_offset, 0.0)
		var b := faces[i + 1] + Vector3(0.0, y_offset, 0.0)
		var c := faces[i + 2] + Vector3(0.0, y_offset, 0.0)
		var n := (c - a).cross(b - a)
		if n.length_squared() < 1e-10:
			continue
		n = n.normalized()
		st.set_normal(n)
		for p: Vector3 in [a, b, c]:
			var t := clampf((p.y - min_y) / span_y, 0.0, 1.0)
			var ao := lerpf(ao_lo, ao_hi, t)
			st.set_color(Color(ao, ao, ao, 1.0))
			st.set_uv(_box_uv(p, n, rate))
			st.add_vertex(p)
	st.generate_tangents()
	mi.mesh = st.commit()
	mi.material_override = mat

func _skin_box_uv_body(body: StaticBody3D, mat: Material, rate: float, ao_lo: float, ao_hi: float, cast_shadows := true, y_offset := 0.0) -> void:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi != null:
		_rebuild_mesh_box_uv(mi, mat, rate, ao_lo, ao_hi, y_offset)
		if not cast_shadows:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _add_radial_ring_st(st: SurfaceTool, cx: float, cz: float, y: float, r0: float, r1: float, segs: int, u_per_m: float, v_per_m: float, col: Color) -> void:
	var circ_mid := TAU * (r0 + r1) * 0.5
	var u_total := maxf(roundf(circ_mid * u_per_m), 8.0)
	var v_span := (r1 - r0) * v_per_m
	for i in range(segs):
		var a0 := TAU * float(i) / float(segs)
		var a1 := TAU * float(i + 1) / float(segs)
		var u0 := u_total * float(i) / float(segs)
		var u1 := u_total * float(i + 1) / float(segs)
		var p0 := Vector3(cx + cos(a0) * r0, y, cz + sin(a0) * r0)
		var p1 := Vector3(cx + cos(a1) * r0, y, cz + sin(a1) * r0)
		var p2 := Vector3(cx + cos(a1) * r1, y, cz + sin(a1) * r1)
		var p3 := Vector3(cx + cos(a0) * r1, y, cz + sin(a0) * r1)
		st.set_normal(Vector3.UP)
		st.set_color(col); st.set_uv(Vector2(u0, 0.0)); st.add_vertex(p0)
		st.set_color(col); st.set_uv(Vector2(u0, v_span)); st.add_vertex(p3)
		st.set_color(col); st.set_uv(Vector2(u1, v_span)); st.add_vertex(p2)
		st.set_color(col); st.set_uv(Vector2(u0, 0.0)); st.add_vertex(p0)
		st.set_color(col); st.set_uv(Vector2(u1, v_span)); st.add_vertex(p2)
		st.set_color(col); st.set_uv(Vector2(u1, 0.0)); st.add_vertex(p1)

func _add_beveled_ring_curb_st(st: SurfaceTool, cx: float, cz: float, y_base: float, r_in: float, r_out: float, h: float, segs: int) -> void:
	var bev := minf(0.032, (r_out - r_in) * 0.18)
	var r_ti := r_in + bev
	var r_to := r_out - bev
	var y_top := y_base + h
	var y_mid := y_base + h * 0.72
	for i in range(segs):
		var a0 := TAU * float(i) / float(segs)
		var a1 := TAU * float(i + 1) / float(segs)
		var tint := 0.94 + float((i * 17) % 7) * 0.018
		var c_top := Color(tint, tint * 0.99, tint * 0.96, 1.0)
		var c_side := Color(tint * 0.84, tint * 0.84, tint * 0.86, 1.0)
		var ca0 := cos(a0); var sa0 := sin(a0)
		var ca1 := cos(a1); var sa1 := sin(a1)
		var rings_r := [r_in, r_in, r_ti, r_to, r_out, r_out]
		var rings_y := [y_base, y_mid, y_top, y_top, y_mid, y_base]
		var rings_c := [c_side, c_top, c_top, c_top, c_top, c_side]
		for k in range(rings_r.size() - 1):
			var ra := float(rings_r[k]); var rb := float(rings_r[k + 1])
			var ya := float(rings_y[k]); var yb := float(rings_y[k + 1])
			var q0 := Vector3(cx + ca0 * ra, ya, cz + sa0 * ra)
			var q1 := Vector3(cx + ca1 * ra, ya, cz + sa1 * ra)
			var q2 := Vector3(cx + ca1 * rb, yb, cz + sa1 * rb)
			var q3 := Vector3(cx + ca0 * rb, yb, cz + sa0 * rb)
			var n := (q3 - q0).cross(q1 - q0)
			if n.length_squared() < 1e-10:
				continue
			n = n.normalized()
			var col_k: Color = rings_c[k] as Color
			st.set_normal(n)
			st.set_color(col_k); st.set_uv(_box_uv(q0, n, 0.72)); st.add_vertex(q0)
			st.set_color(col_k); st.set_uv(_box_uv(q3, n, 0.72)); st.add_vertex(q3)
			st.set_color(col_k); st.set_uv(_box_uv(q2, n, 0.72)); st.add_vertex(q2)
			st.set_color(col_k); st.set_uv(_box_uv(q0, n, 0.72)); st.add_vertex(q0)
			st.set_color(col_k); st.set_uv(_box_uv(q2, n, 0.72)); st.add_vertex(q2)
			st.set_color(col_k); st.set_uv(_box_uv(q1, n, 0.72)); st.add_vertex(q1)

func _collect_fountain_meshes(node: Node, rel_xf: Transform3D, out: Array[Dictionary]) -> void:
	var cur_xf := rel_xf * (node as Node3D).transform if node is Node3D else rel_xf
	if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
		out.append({"mi": node as MeshInstance3D, "xf": cur_xf})
	for ch in node.get_children():
		_collect_fountain_meshes(ch, cur_xf, out)

func _inspect_fountain_sockets(ftn_inst: Node3D) -> Dictionary:
	var entries: Array[Dictionary] = []
	for ch in ftn_inst.get_children():
		_collect_fountain_meshes(ch, Transform3D.IDENTITY, entries)
	var water_main: Dictionary = {}
	var water_upper: Dictionary = {}
	var stone_entries: Array[Dictionary] = []
	var brass_entries: Array[Dictionary] = []
	var jet_entries: Array[Dictionary] = []
	for e in entries:
		var nlow := (e.mi as MeshInstance3D).name.to_lower()
		if nlow.contains("watersurface_main"):
			water_main = e
		elif nlow.contains("watersurface_upper"):
			water_upper = e
		elif nlow.contains("waterjet"):
			jet_entries.append(e)
		elif nlow.contains("stone"):
			stone_entries.append(e)
		elif nlow.contains("brass"):
			brass_entries.append(e)

	var y_main := 0.58
	if not water_main.is_empty():
		var faces := (water_main.mi as MeshInstance3D).mesh.get_faces()
		if not faces.is_empty():
			var sy := 0.0
			var wxf: Transform3D = water_main.xf as Transform3D
			for v in faces:
				sy += (wxf * v).y
			y_main = sy / float(faces.size())

	var y_upper_raw := 1.77
	if not water_upper.is_empty():
		var faces := (water_upper.mi as MeshInstance3D).mesh.get_faces()
		if not faces.is_empty():
			var sy := 0.0
			var uxf: Transform3D = water_upper.xf as Transform3D
			for v in faces:
				sy += (uxf * v).y
			y_upper_raw = sy / float(faces.size())

	var r_main_in := 2.16
	var r_ped := 0.47
	var r_upper_wall := 0.91
	var r_upper_spill := 0.84
	for se in stone_entries:
		var sxf: Transform3D = se.xf as Transform3D
		for lv in (se.mi as MeshInstance3D).mesh.get_faces():
			var v := sxf * lv
			var r := Vector2(v.x, v.z).length()
			if absf(v.y - y_main) < 0.08:
				if r > 1.2:
					r_main_in = minf(r_main_in, r)
				elif r > 0.20 and r < 0.90:
					r_ped = maxf(r_ped, r)
			if v.y >= y_upper_raw - 0.08 and v.y <= y_upper_raw + 0.05 and r > 0.65 and r < 1.00:
				var ang := atan2(v.z, v.x)
				if absf(sin(2.0 * ang)) < 0.25:
					r_upper_spill = minf(r_upper_spill, r)
				else:
					r_upper_wall = minf(r_upper_wall, r)

	var dirs: Array[Vector2] = [Vector2(1.0, 0.0), Vector2(0.0, -1.0), Vector2(-1.0, 0.0), Vector2(0.0, 1.0)]
	var nozzle_max_r: Array[float] = [0.0, 0.0, 0.0, 0.0]
	var nozzle_pts: Array = [[], [], [], []]
	var y_spire := y_upper_raw - 0.02
	for be in brass_entries:
		var bxf: Transform3D = be.xf as Transform3D
		for lv in (be.mi as MeshInstance3D).mesh.get_faces():
			var v := bxf * lv
			var r := Vector2(v.x, v.z).length()
			if r > 0.85 and v.y >= y_upper_raw - 0.22 and v.y <= y_upper_raw + 0.14:
				for di in range(4):
					var d := dirs[di]
					var along := v.x * d.x + v.z * d.y
					var lat := absf(-v.x * d.y + v.z * d.x)
					if along > 0.85 and lat < 0.12:
						nozzle_max_r[di] = maxf(nozzle_max_r[di], along)
						(nozzle_pts[di] as Array).append(Vector2(along, v.y))

	var spouts: Array[Dictionary] = []
	for di in range(4):
		var d := dirs[di]
		var r_noz := nozzle_max_r[di] if nozzle_max_r[di] > 0.95 else 1.15
		var sum_y := 0.0
		var cnt_y := 0
		for np: Vector2 in (nozzle_pts[di] as Array):
			if np.x >= r_noz - 0.025:
				sum_y += np.y
				cnt_y += 1
		var y_noz := (sum_y / float(cnt_y)) if cnt_y > 0 else (y_upper_raw - 0.045)
		var r_spl := clampf(r_noz + 0.40, r_ped + 0.45, r_main_in - 0.56)
		spouts.append({"dir": d, "r_nozzle": r_noz, "y_nozzle": y_noz, "r_splash": r_spl})

	return {
		"y_main": y_main,
		"y_upper": y_upper_raw - 0.047,
		"y_spire": y_spire,
		"r_main_in": r_main_in,
		"r_ped": r_ped,
		"r_upper_wall": r_upper_wall,
		"r_upper_spill": r_upper_spill,
		"water_main": water_main,
		"water_upper": water_upper,
		"jets": jet_entries,
		"spouts": spouts,
	}

func _build_fountain_disc_mesh(y_val: float, r_base: float, inv_xf: Transform3D, r_notch := -1.0) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs := 64
	var rings := 6
	var ring_verts: Array = []
	var c_pt := inv_xf * Vector3(0.0, y_val, 0.0)
	for ri in range(1, rings + 1):
		var frac := float(ri) / float(rings)
		var row: Array[Vector3] = []
		for si in range(segs):
			var ang := TAU * float(si) / float(segs)
			var r_outer := r_base
			if r_notch > 0.0:
				var sp_t := smoothstep(0.14, 0.28, absf(sin(2.0 * ang)))
				r_outer = lerpf(r_notch, r_base, sp_t)
			var r := r_outer * frac
			row.append(inv_xf * Vector3(cos(ang) * r, y_val, sin(ang) * r))
		ring_verts.append(row)
	var first_ring: Array[Vector3] = ring_verts[0] as Array[Vector3]
	for si in range(segs):
		var sj := (si + 1) % segs
		st.set_normal(Vector3.UP)
		st.set_uv(Vector2(0.5, 0.5)); st.add_vertex(c_pt)
		st.set_uv(Vector2(0.5 + cos(TAU * float(si) / float(segs)) * 0.1, 0.5 + sin(TAU * float(si) / float(segs)) * 0.1)); st.add_vertex(first_ring[si])
		st.set_uv(Vector2(0.5 + cos(TAU * float(sj) / float(segs)) * 0.1, 0.5 + sin(TAU * float(sj) / float(segs)) * 0.1)); st.add_vertex(first_ring[sj])
	for ri in range(rings - 1):
		var r_a: Array[Vector3] = ring_verts[ri] as Array[Vector3]
		var r_b: Array[Vector3] = ring_verts[ri + 1] as Array[Vector3]
		var f_a := float(ri + 1) / float(rings)
		var f_b := float(ri + 2) / float(rings)
		for si in range(segs):
			var sj := (si + 1) % segs
			var a0 := TAU * float(si) / float(segs)
			var a1 := TAU * float(sj) / float(segs)
			var u00 := Vector2(0.5 + cos(a0) * f_a * 0.5, 0.5 + sin(a0) * f_a * 0.5)
			var u01 := Vector2(0.5 + cos(a1) * f_a * 0.5, 0.5 + sin(a1) * f_a * 0.5)
			var u10 := Vector2(0.5 + cos(a0) * f_b * 0.5, 0.5 + sin(a0) * f_b * 0.5)
			var u11 := Vector2(0.5 + cos(a1) * f_b * 0.5, 0.5 + sin(a1) * f_b * 0.5)
			st.set_normal(Vector3.UP)
			st.set_uv(u00); st.add_vertex(r_a[si])
			st.set_uv(u10); st.add_vertex(r_b[si])
			st.set_uv(u11); st.add_vertex(r_b[sj])
			st.set_uv(u00); st.add_vertex(r_a[si])
			st.set_uv(u11); st.add_vertex(r_b[sj])
			st.set_uv(u01); st.add_vertex(r_a[sj])
	st.generate_tangents()
	return st.commit()

func _build_fountain_spout_jet_mesh(dir2: Vector2, r_nozzle: float, y_nozzle: float, r_splash: float, y_main: float, inv_xf: Transform3D) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var r_start := r_nozzle - 0.055
	var y_start := y_nozzle + 0.004
	var y_end := y_main - 0.030
	var dir3 := Vector3(dir2.x, 0.0, dir2.y)
	var side3 := Vector3(-dir2.y, 0.0, dir2.x)
	var steps := 20
	var segs := 12
	var rings: Array = []
	var centers: Array[Vector3] = []
	for ti in range(steps + 1):
		var t := float(ti) / float(steps)
		var r_cur := lerpf(r_start, r_splash, t)
		var y_cur := lerpf(y_start, y_end, t * t)
		var c := dir3 * r_cur + Vector3(0.0, y_cur, 0.0)
		centers.append(c)
	for ti in range(steps + 1):
		var t := float(ti) / float(steps)
		var c := centers[ti]
		var tang := (centers[mini(ti + 1, steps)] - centers[maxi(ti - 1, 0)]).normalized()
		var up_n := side3.cross(tang).normalized()
		var rad := lerpf(0.020, 0.032, t * t)
		var ring: Array[Vector3] = []
		for si in range(segs + 1):
			var ang := TAU * float(si) / float(segs)
			var wpt := c + (side3 * cos(ang) + up_n * sin(ang)) * rad
			ring.append(inv_xf * wpt)
		rings.append(ring)
	for ti in range(steps):
		var v0 := float(ti) / float(steps)
		var v1 := float(ti + 1) / float(steps)
		var r0: Array[Vector3] = rings[ti] as Array[Vector3]
		var r1: Array[Vector3] = rings[ti + 1] as Array[Vector3]
		var c0 := inv_xf * centers[ti]
		var c1 := inv_xf * centers[ti + 1]
		for si in range(segs):
			var u0 := float(si) / float(segs)
			var u1 := float(si + 1) / float(segs)
			var n00 := (r0[si] - c0).normalized()
			var n10 := (r0[si + 1] - c0).normalized()
			var n11 := (r1[si + 1] - c1).normalized()
			var n01 := (r1[si] - c1).normalized()
			st.set_normal(n00); st.set_uv(Vector2(u0, v0)); st.add_vertex(r0[si])
			st.set_normal(n10); st.set_uv(Vector2(u1, v0)); st.add_vertex(r0[si + 1])
			st.set_normal(n11); st.set_uv(Vector2(u1, v1)); st.add_vertex(r1[si + 1])
			st.set_normal(n00); st.set_uv(Vector2(u0, v0)); st.add_vertex(r0[si])
			st.set_normal(n11); st.set_uv(Vector2(u1, v1)); st.add_vertex(r1[si + 1])
			st.set_normal(n01); st.set_uv(Vector2(u0, v1)); st.add_vertex(r1[si])
	return st.commit()

func _rebuild_fountain_water_and_jets(sockets: Dictionary) -> void:
	var wm: Dictionary = sockets.get("water_main", {})
	if not wm.is_empty():
		var mi := wm.mi as MeshInstance3D
		var inv_xf := (wm.xf as Transform3D).affine_inverse()
		mi.mesh = _build_fountain_disc_mesh(float(sockets.y_main), clampf(float(sockets.r_main_in) - 0.015, 1.4, 2.22), inv_xf)
		mi.material_override = _fountain_water_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var wu: Dictionary = sockets.get("water_upper", {})
	if not wu.is_empty():
		var mi := wu.mi as MeshInstance3D
		var inv_xf := (wu.xf as Transform3D).affine_inverse()
		var r_wall := clampf(float(sockets.r_upper_wall) - 0.045, 0.70, 0.88)
		mi.mesh = _build_fountain_disc_mesh(float(sockets.y_upper), r_wall, inv_xf)
		mi.material_override = _fountain_water_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	var spouts: Array = sockets.get("spouts", [])
	var jets: Array = sockets.get("jets", [])
	for je_raw in jets:
		var je := je_raw as Dictionary
		var jmi := je.mi as MeshInstance3D
		var jxf: Transform3D = je.xf as Transform3D
		var faces := jmi.mesh.get_faces()
		var avg_xz := Vector2.ZERO
		if not faces.is_empty():
			for lv in faces:
				var v := jxf * lv
				avg_xz += Vector2(v.x, v.z)
			avg_xz /= float(faces.size())
		var best_spout: Dictionary = spouts[0] if not spouts.is_empty() else {"dir": Vector2(1, 0), "r_nozzle": 1.15, "y_nozzle": 1.72, "r_splash": 1.55}
		var best_dot := -2.0
		var jdir := avg_xz.normalized() if avg_xz.length_squared() > 1e-4 else Vector2(1.0, 0.0)
		for sp_raw in spouts:
			var sp := sp_raw as Dictionary
			var dt := jdir.dot(sp.dir as Vector2)
			if dt > best_dot:
				best_dot = dt
				best_spout = sp
		jmi.mesh = _build_fountain_spout_jet_mesh(
			best_spout.dir as Vector2,
			float(best_spout.r_nozzle),
			float(best_spout.y_nozzle),
			float(best_spout.r_splash),
			float(sockets.y_main),
			jxf.affine_inverse()
		)
		jmi.material_override = _fountain_spout_mat
		jmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _bind_fountain_materials(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var nlow := mi.name.to_lower()
			if nlow.contains("waterjet"):
				mi.material_override = _fountain_spout_mat
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			elif nlow.contains("watersurface"):
				mi.material_override = _fountain_water_mat
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			elif nlow.contains("brass"):
				mi.material_override = _mats["brass"]
			elif nlow.contains("apron"):
				mi.material_override = _curb_mat
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			elif nlow.contains("stone"):
				for si in range(mi.mesh.get_surface_count()):
					mi.set_surface_override_material(si, _fountain_ashlar_mat if si == 0 else _fountain_floor_mat)
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_bind_fountain_materials(ch)

func _add_fountain_splash_particles(parent: Node3D, sockets: Dictionary = {}) -> void:
	var pmat := ParticleProcessMaterial.new()
	pmat.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_RING
	pmat.emission_ring_axis = Vector3.UP
	pmat.emission_ring_height = 0.02
	pmat.emission_ring_radius = 0.11
	pmat.emission_ring_inner_radius = 0.02
	pmat.direction = Vector3(0.0, 1.0, 0.0)
	pmat.spread = 38.0
	pmat.initial_velocity_min = 0.36
	pmat.initial_velocity_max = 0.72
	pmat.gravity = Vector3(0.0, -3.6, 0.0)
	pmat.scale_min = 0.040
	pmat.scale_max = 0.078
	var grad := Gradient.new()
	grad.set_color(0, Color(0.97, 0.995, 1.0, 0.82))
	grad.set_color(1, Color(0.80, 0.95, 1.0, 0.0))
	var gtex := GradientTexture1D.new()
	gtex.gradient = grad
	pmat.color_ramp = gtex

	var quad := QuadMesh.new()
	quad.size = Vector2(1.0, 1.0)
	var pshd := Shader.new()
	pshd.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_never, unshaded, cull_disabled;
void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
	MODELVIEW_MATRIX = MODELVIEW_MATRIX * mat4(vec4(length(MODEL_MATRIX[0].xyz),0,0,0), vec4(0,length(MODEL_MATRIX[1].xyz),0,0), vec4(0,0,length(MODEL_MATRIX[2].xyz),0), vec4(0,0,0,1));
}
void fragment() {
	float d = length(UV - vec2(0.5)) * 2.0;
	float soft = pow(clamp(1.0 - d, 0.0, 1.0), 1.5);
	ALBEDO = COLOR.rgb;
	ALPHA = soft * COLOR.a;
}
"""
	var smat := ShaderMaterial.new()
	smat.shader = pshd
	quad.material = smat

	var splash_ring_mesh := PlaneMesh.new()
	splash_ring_mesh.size = Vector2(0.62, 0.62)
	splash_ring_mesh.material = _fountain_splash_ring_mat
	var ring_xfs: Array[Transform3D] = []
	var y_main := float(sockets.get("y_main", 0.58))
	var spouts: Array = sockets.get("spouts", [])
	var splash_pts: Array[Vector3] = []
	for sp_raw in spouts:
		var sp_d := sp_raw as Dictionary
		var d2: Vector2 = sp_d.dir as Vector2
		var rs := float(sp_d.r_splash)
		splash_pts.append(Vector3(d2.x * rs, y_main + 0.018, d2.y * rs))
	if splash_pts.is_empty():
		splash_pts = [Vector3(1.55, y_main + 0.018, 0.0), Vector3(-1.55, y_main + 0.018, 0.0), Vector3(0.0, y_main + 0.018, 1.55), Vector3(0.0, y_main + 0.018, -1.55)]
	for sp in splash_pts:
		var gp := GPUParticles3D.new()
		gp.position = sp
		gp.amount = 42
		gp.lifetime = 0.64
		gp.preprocess = 0.64
		gp.process_material = pmat
		gp.draw_pass_1 = quad
		gp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		parent.add_child(gp)
		ring_xfs.append(Transform3D(Basis(Vector3.UP, atan2(sp.x, sp.z)), Vector3(sp.x, y_main + 0.012, sp.z)))
	parent.add_child(_make_multimesh(splash_ring_mesh, ring_xfs, "FountainSplashRingsMM", false))

	var r_ped := maxf(float(sockets.get("r_ped", 0.47)), 0.44)
	var ped_st := SurfaceTool.new()
	ped_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var ped_in := maxf(r_ped - 0.02, 0.42)
	var ped_out := r_ped + 0.22
	var ped_segs := 48
	var ped_y := y_main + 0.008
	for pi in range(ped_segs):
		var a0 := TAU * float(pi) / float(ped_segs)
		var a1 := TAU * float(pi + 1) / float(ped_segs)
		var p_i0 := Vector3(cos(a0) * ped_in, ped_y, sin(a0) * ped_in)
		var p_o0 := Vector3(cos(a0) * ped_out, ped_y, sin(a0) * ped_out)
		var p_i1 := Vector3(cos(a1) * ped_in, ped_y, sin(a1) * ped_in)
		var p_o1 := Vector3(cos(a1) * ped_out, ped_y, sin(a1) * ped_out)
		var u0 := float(pi) / float(ped_segs)
		var u1 := float(pi + 1) / float(ped_segs)
		ped_st.set_normal(Vector3.UP)
		ped_st.set_uv(Vector2(u0, 0.0)); ped_st.add_vertex(p_i0)
		ped_st.set_uv(Vector2(u0, 1.0)); ped_st.add_vertex(p_o0)
		ped_st.set_uv(Vector2(u1, 1.0)); ped_st.add_vertex(p_o1)
		ped_st.set_uv(Vector2(u0, 0.0)); ped_st.add_vertex(p_i0)
		ped_st.set_uv(Vector2(u1, 1.0)); ped_st.add_vertex(p_o1)
		ped_st.set_uv(Vector2(u1, 0.0)); ped_st.add_vertex(p_i1)
	var ped_shd := Shader.new()
	ped_shd.code = """
shader_type spatial;
render_mode blend_mix, depth_draw_never, unshaded, cull_disabled;
uniform vec4 foam_color : source_color = vec4(0.86, 0.95, 0.98, 1.0);
void fragment() {
	float ang = UV.x * 6.2831853;
	float ripple = 0.72 + 0.28 * sin(ang * 7.0 + TIME * 1.4) * cos(ang * 5.0 - TIME * 1.1);
	float inner_soft = smoothstep(0.0, 0.16, UV.y);
	float outer_fade = pow(1.0 - smoothstep(0.14, 1.0, UV.y), 1.6);
	ALBEDO = foam_color.rgb;
	ALPHA = clamp(inner_soft * outer_fade * ripple * 0.56, 0.0, 0.62);
}
"""
	var ped_mat := ShaderMaterial.new()
	ped_mat.shader = ped_shd
	ped_mat.set_shader_parameter("foam_color", Color(0.86, 0.95, 0.98, 1.0))
	var ped_mi := MeshInstance3D.new()
	ped_mi.name = "ColumnBaseSplashRing"
	ped_mi.mesh = ped_st.commit()
	ped_mi.material_override = ped_mat
	ped_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(ped_mi)

	var spire_st := SurfaceTool.new()
	spire_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var spire_radii: Array[float] = [0.115, 0.104, 0.092, 0.082, 0.072, 0.060, 0.048, 0.036, 0.024, 0.012, 0.004]
	var spire_h := 0.98
	var spire_segs := 16
	var spire_rings := spire_radii.size() - 1
	for ri in range(spire_rings):
		var v0 := float(ri) / float(spire_rings)
		var v1 := float(ri + 1) / float(spire_rings)
		var y0 := v0 * spire_h
		var y1 := v1 * spire_h
		var r0 := spire_radii[ri]
		var r1 := spire_radii[ri + 1]
		for si in range(spire_segs):
			var u0 := float(si) / float(spire_segs)
			var u1 := float(si + 1) / float(spire_segs)
			var a0 := u0 * TAU
			var a1 := u1 * TAU
			var c0 := cos(a0)
			var s0 := sin(a0)
			var c1 := cos(a1)
			var s1 := sin(a1)
			var p00 := Vector3(c0 * r0, y0, s0 * r0)
			var p10 := Vector3(c1 * r0, y0, s1 * r0)
			var p11 := Vector3(c1 * r1, y1, s1 * r1)
			var p01 := Vector3(c0 * r1, y1, s0 * r1)
			var n0 := Vector3(c0, 0.12, s0).normalized()
			var n1 := Vector3(c1, 0.12, s1).normalized()
			spire_st.set_normal(n0); spire_st.set_uv(Vector2(u0, v0)); spire_st.add_vertex(p00)
			spire_st.set_normal(n1); spire_st.set_uv(Vector2(u1, v0)); spire_st.add_vertex(p10)
			spire_st.set_normal(n1); spire_st.set_uv(Vector2(u1, v1)); spire_st.add_vertex(p11)
			spire_st.set_normal(n0); spire_st.set_uv(Vector2(u0, v0)); spire_st.add_vertex(p00)
			spire_st.set_normal(n1); spire_st.set_uv(Vector2(u1, v1)); spire_st.add_vertex(p11)
			spire_st.set_normal(n0); spire_st.set_uv(Vector2(u0, v1)); spire_st.add_vertex(p01)
	var y_spire := float(sockets.get("y_spire", 1.75))
	var plume_mi := MeshInstance3D.new()
	plume_mi.name = "CentralSpirePlume"
	plume_mi.mesh = spire_st.commit()
	plume_mi.position = Vector3(0.0, y_spire, 0.0)
	plume_mi.material_override = _fountain_jet_mat
	plume_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(plume_mi)

	var spire_grad := Gradient.new()
	spire_grad.set_color(0, Color(0.95, 0.99, 1.0, 0.40))
	spire_grad.set_color(1, Color(0.80, 0.95, 1.0, 0.0))
	var spire_gtex := GradientTexture1D.new()
	spire_gtex.gradient = spire_grad
	var spire_pmat := ParticleProcessMaterial.new()
	spire_pmat.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_RING
	spire_pmat.emission_ring_axis = Vector3.UP
	spire_pmat.emission_ring_height = 0.02
	spire_pmat.emission_ring_radius = 0.035
	spire_pmat.emission_ring_inner_radius = 0.010
	spire_pmat.direction = Vector3(0.0, 1.0, 0.0)
	spire_pmat.spread = 6.0
	spire_pmat.initial_velocity_min = 0.24
	spire_pmat.initial_velocity_max = 0.50
	spire_pmat.gravity = Vector3(0.0, -3.2, 0.0)
	spire_pmat.scale_min = 0.022
	spire_pmat.scale_max = 0.044
	spire_pmat.color_ramp = spire_gtex
	var spire_gp := GPUParticles3D.new()
	spire_gp.name = "CentralSpirePlumeParticles"
	spire_gp.position = Vector3(0.0, y_spire + 0.03, 0.0)
	spire_gp.amount = 32
	spire_gp.lifetime = 0.42
	spire_gp.preprocess = 0.42
	spire_gp.process_material = spire_pmat
	spire_gp.draw_pass_1 = quad
	spire_gp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(spire_gp)

func _clean_fountain_meshes(ftn_inst: Node3D, scale_factor := 0.84, y_cutoff := 2.00, pivot_y := 2.08) -> void:
	var stack: Array[Node] = [ftn_inst]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			var nlow := mi.name.to_lower()
			if mi.mesh != null and (nlow.contains("brass") or nlow.contains("stone")):
				var orig := mi.mesh
				var am := ArrayMesh.new()
				for si in range(orig.get_surface_count()):
					var arrays := orig.surface_get_arrays(si)
					var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
					if nlow.contains("brass"):
						for vi in range(verts.size()):
							var p := verts[vi]
							if p.y > y_cutoff:
								verts[vi] = Vector3(p.x * scale_factor, pivot_y + (p.y - pivot_y) * scale_factor, p.z * scale_factor)
						arrays[Mesh.ARRAY_VERTEX] = verts
					elif si == 0 and arrays[Mesh.ARRAY_INDEX] != null:
						var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
						var kept := PackedInt32Array()
						for ti in range(0, idx.size(), 3):
							var i0 := idx[ti]
							var i1 := idx[ti + 1]
							var i2 := idx[ti + 2]
							var v0 := verts[i0]
							var v1 := verts[i1]
							var v2 := verts[i2]
							var min_y := minf(v0.y, minf(v1.y, v2.y))
							var max_y := maxf(v0.y, maxf(v1.y, v2.y))
							var r0 := Vector2(v0.x, v0.z).length()
							var r1 := Vector2(v1.x, v1.z).length()
							var r2 := Vector2(v2.x, v2.z).length()
							var min_r := minf(r0, minf(r1, r2))
							var max_r := maxf(r0, maxf(r1, r2))
							var is_inner_spout_stub := min_y >= 1.68 and max_y <= 1.81 and min_r <= 0.860 and max_r <= 0.948
							if not is_inner_spout_stub:
								kept.append(i0)
								kept.append(i1)
								kept.append(i2)
						arrays[Mesh.ARRAY_INDEX] = kept
					am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
					am.surface_set_material(si, orig.surface_get_material(si))
				mi.mesh = am
		for ch in cur.get_children():
			stack.append(ch)

func _mount_plaza_fountain(parent: Node3D, pos: Vector3) -> void:
	var props: Dictionary = _kit.get("props", {})
	var ftn_path := str(props.get("plaza_fountain", ""))
	if ftn_path == "" or find_child("PlazaFountain", true, false) != null:
		return
	var ftn_inst: Node3D = _load_scene(ftn_path).instantiate()
	ftn_inst.name = "PlazaFountain"
	ftn_inst.position = pos
	var sockets := _inspect_fountain_sockets(ftn_inst)
	_clean_fountain_meshes(ftn_inst, 0.84)
	_bind_fountain_materials(ftn_inst)
	_rebuild_fountain_water_and_jets(sockets)
	_add_fountain_splash_particles(ftn_inst, sockets)
	parent.add_child(ftn_inst)

func _skin_plaza_fountain(body: StaticBody3D, solid: Dictionary) -> void:
	body.set_meta("finish_role", "plaza_fountain")
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi != null:
		mi.visible = false
	var top: Array = solid.get("top", [])
	var c := _poly_center_xz(top) if not top.is_empty() else Vector2.ZERO
	var y_base := float(_medallion_anchor.get("fountain_y", 5.2))
	var vis := Node3D.new()
	vis.name = "finish_visual"
	body.add_child(vis)
	_mount_plaza_fountain(vis, Vector3(c.x, y_base, c.y))

func _add_plaza_compass_medallion(body: StaticBody3D, solid: Dictionary, center_override: Variant = null, y_override: Variant = null, spawn_fountain := true) -> void:
	var top: Array = solid.get("top", [])
	if top.is_empty() and center_override == null:
		return
	var c: Vector2 = center_override as Vector2 if center_override is Vector2 else _poly_center_xz(top)
	var y_base: float = float(y_override) if y_override != null else float(top[0][1])
	var y := y_base + 0.012
	var vis := Node3D.new()
	vis.name = "plaza_medallion"
	body.add_child(vis)

	var st_radial := SurfaceTool.new()
	st_radial.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs := 64
	_add_radial_ring_st(st_radial, c.x, c.y, y, 3.06, 5.15, segs, 0.92, 1.05, Color(0.96, 0.95, 0.92))
	_add_radial_ring_st(st_radial, c.x, c.y, y, 5.15, 7.25, segs, 0.92, 1.05, Color(0.94, 0.93, 0.90))
	st_radial.generate_tangents()
	var radial_mi := MeshInstance3D.new()
	radial_mi.name = "RadialCobblePromenade"
	radial_mi.mesh = st_radial.commit()
	radial_mi.material_override = _radial_plaza_mat
	radial_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(radial_mi)

	var st_outer_pav := SurfaceTool.new()
	st_outer_pav.begin(Mesh.PRIMITIVE_TRIANGLES)
	_add_radial_ring_st(st_outer_pav, c.x, c.y, y - 0.002, 7.62, 11.15, segs, 0.44, 0.48, Color(0.95, 0.94, 0.91))
	st_outer_pav.generate_tangents()
	var outer_pav_mi := MeshInstance3D.new()
	outer_pav_mi.name = "OuterRadialFlagstone"
	outer_pav_mi.mesh = st_outer_pav.commit()
	outer_pav_mi.material_override = _plaza_mat
	outer_pav_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(outer_pav_mi)

	var st_curbs := SurfaceTool.new()
	st_curbs.begin(Mesh.PRIMITIVE_TRIANGLES)
	_add_beveled_ring_curb_st(st_curbs, c.x, c.y, y_base, 7.22, 7.66, 0.022, 48)
	_add_beveled_ring_curb_st(st_curbs, c.x, c.y, y_base, 11.12, 11.50, 0.022, 64)
	for ray in range(8):
		var ang := TAU * float(ray) / 8.0
		var dir := Vector2(cos(ang), sin(ang))
		var perp := Vector2(-dir.y, dir.x)
		var hw := 0.13
		var r_s := 7.64
		var r_e := 11.14
		var p0 := Vector3(c.x + dir.x * r_s - perp.x * hw, y + 0.008, c.y + dir.y * r_s - perp.y * hw)
		var p1 := Vector3(c.x + dir.x * r_s + perp.x * hw, y + 0.008, c.y + dir.y * r_s + perp.y * hw)
		var p2 := Vector3(c.x + dir.x * r_e + perp.x * hw, y + 0.008, c.y + dir.y * r_e + perp.y * hw)
		var p3 := Vector3(c.x + dir.x * r_e - perp.x * hw, y + 0.008, c.y + dir.y * r_e - perp.y * hw)
		_add_quad_st(st_curbs, p0, p3, p2, p1, 0.65)
	st_curbs.generate_tangents()
	var curbs_mi := MeshInstance3D.new()
	curbs_mi.name = "BeveledPlazaCurbs"
	curbs_mi.mesh = st_curbs.commit()
	curbs_mi.material_override = _curb_mat
	curbs_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(curbs_mi)

	if spawn_fountain:
		_mount_plaza_fountain(vis, Vector3(c.x, y_base, c.y))

func _clamp_visual_ground_point(p: Vector3) -> Vector3:
	var q := p
	if not _is_town:
		if q.x > 15.5 and q.z > 42.0 and q.y > 7.5:
			q.y = minf(q.y, 5.4)
		if q.x > 7.5 and q.z > 57.5:
			var wf_d := Vector2(q.x - 21.5, q.z - 69.0).length()
			var wf_t := 1.0 - smoothstep(8.5, 16.5, wf_d)
			if wf_t > 0.001:
				q.y = lerpf(q.y, -1.8, wf_t)
	if q.y < -0.10:
		var t := smoothstep(-0.10, -0.55, q.y)
		var vh := TownBackdrop.valley_height(q.x, q.z, _kit, _baked) if _is_town else _valley_height(q.x, q.z)
		q.y = lerpf(q.y, minf(q.y, vh), t)
	return q

func _skin_ground(body: StaticBody3D) -> void:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi == null or mi.mesh == null:
		return
	var faces := mi.mesh.get_faces()
	if faces.is_empty():
		return
	var adj: PackedVector3Array = PackedVector3Array()
	adj.resize(faces.size())
	for i in range(faces.size()):
		adj[i] = _clamp_visual_ground_point(faces[i])

	var accum_n := {}
	for i in range(0, adj.size(), 3):
		var a := adj[i]
		var b := adj[i + 1]
		var c := adj[i + 2]
		var fn := (c - a).cross(b - a)
		if fn.length_squared() < 1e-10:
			continue
		fn = fn.normalized()
		for k in 3:
			var p := adj[i + k]
			var key := Vector3i(roundi(p.x * 20.0), roundi(p.y * 20.0), roundi(p.z * 20.0))
			accum_n[key] = accum_n.get(key, Vector3.ZERO) + fn
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(0, adj.size(), 3):
		var a := adj[i]
		var b := adj[i + 1]
		var c := adj[i + 2]
		var fn := (c - a).cross(b - a)
		if fn.length_squared() < 1e-10:
			continue
		fn = fn.normalized()
		for k in 3:
			var p := adj[i + k]
			var key := Vector3i(roundi(p.x * 20.0), roundi(p.y * 20.0), roundi(p.z * 20.0))
			var sn: Vector3 = (accum_n.get(key, fn) as Vector3).normalized()
			var shore := clampf((1.25 - p.y) / 1.50, 0.0, 1.0)
			var cliff := clampf((0.74 - absf(sn.y)) / 0.22, 0.0, 1.0) * (1.0 - shore * 0.45)
			var grass := maxf(0.0, 1.0 - shore - cliff)
			var total := maxf(grass + cliff + shore, 1e-4)
			st.set_normal(sn)
			st.set_color(Color(0.0, grass / total, cliff / total, shore / total))
			st.set_uv(Vector2(p.x, p.z) * 0.12)
			st.add_vertex(p)
	mi.mesh = st.commit()
	mi.material_override = _terrain_mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	if get_node_or_null("GroundVoidSeal") == null:
		_build_ground_void_seal(_baked)

func _solid_surface_y_at(x: float, z: float, cs: Dictionary) -> float:
	if bool(cs.flat):
		return float(cs.min_y)
	var poly: Array = cs.poly as Array
	var tris: PackedInt32Array = cs.tris as PackedInt32Array
	var p := Vector2(x, z)
	for ti in range(0, tris.size(), 3):
		var a3: Array = poly[tris[ti]]
		var b3: Array = poly[tris[ti + 1]]
		var c3: Array = poly[tris[ti + 2]]
		var a := Vector2(float(a3[0]), float(a3[2]))
		var b := Vector2(float(b3[0]), float(b3[2]))
		var c := Vector2(float(c3[0]), float(c3[2]))
		var v0 := b - a
		var v1 := c - a
		var v2 := p - a
		var denom := v0.x * v1.y - v1.x * v0.y
		if absf(denom) < 1e-8:
			continue
		var u := (v2.x * v1.y - v1.x * v2.y) / denom
		var v := (v0.x * v2.y - v2.x * v0.y) / denom
		if u >= -0.02 and v >= -0.02 and u + v <= 1.02:
			return lerpf(float(a3[1]), float(b3[1]), u) + (float(c3[1]) - float(a3[1])) * v
	return float(cs.min_y)

func _build_ground_void_seal(baked: Dictionary) -> void:
	var g: Dictionary = baked.get("ground", {})
	var hgrid: Array = g.get("h", [])
	if hgrid.is_empty():
		return
	var gx0 := float(g.get("x0", 0.0))
	var gz0 := float(g.get("z0", 0.0))
	var gcell := float(g.get("cell", 2.0))
	var gnz := hgrid.size()
	var gnx := (hgrid[0] as Array).size()
	if gnx < 2 or gnz < 2:
		return

	var total := gnx * gnz
	var orig_valid: Array[bool] = []
	var orig_h: Array[float] = []
	var grid_h: Array[float] = []
	var filled: Array[bool] = []
	var hull_dist: Array[int] = []
	orig_valid.resize(total)
	orig_h.resize(total)
	grid_h.resize(total)
	filled.resize(total)
	hull_dist.resize(total)

	var bfs_q: PackedInt32Array = PackedInt32Array()
	for iz in range(gnz):
		var row: Array = hgrid[iz] as Array
		for ix in range(gnx):
			var idx := iz * gnx + ix
			var hv = row[ix]
			if hv != null:
				var fval := float(hv)
				orig_valid[idx] = true
				orig_h[idx] = fval
				grid_h[idx] = fval
				filled[idx] = true
				hull_dist[idx] = 0
				bfs_q.append(idx)
			else:
				orig_valid[idx] = false
				filled[idx] = false
				hull_dist[idx] = 999999

	var bfs_head := 0
	while bfs_head < bfs_q.size():
		var cur := bfs_q[bfs_head]
		bfs_head += 1
		var cx := cur % gnx
		var cz := cur / gnx
		var nd := hull_dist[cur] + 1
		for off: Vector2i in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var nx_i := cx + off.x
			var nz_i := cz + off.y
			if nx_i >= 0 and nx_i < gnx and nz_i >= 0 and nz_i < gnz:
				var nidx := nz_i * gnx + nx_i
				if hull_dist[nidx] > nd:
					hull_dist[nidx] = nd
					bfs_q.append(nidx)

	var next_h: Array[float] = grid_h.duplicate()
	var next_filled: Array[bool] = filled.duplicate()
	for _pass in range(16):
		for iz in range(gnz):
			for ix in range(gnx):
				var idx := iz * gnx + ix
				if filled[idx]:
					continue
				var sum_h := 0.0
				var sum_w := 0.0
				for dz in range(-1, 2):
					var nz_i := iz + dz
					if nz_i < 0 or nz_i >= gnz:
						continue
					for dx in range(-1, 2):
						if dx == 0 and dz == 0:
							continue
						var nx_i := ix + dx
						if nx_i < 0 or nx_i >= gnx:
							continue
						var nidx := nz_i * gnx + nx_i
						if filled[nidx]:
							var w := 1.0 if (dx == 0 or dz == 0) else 0.7071
							sum_h += grid_h[nidx] * w
							sum_w += w
				if sum_w > 0.0:
					next_h[idx] = sum_h / sum_w
					next_filled[idx] = true
		grid_h = next_h.duplicate()
		filled = next_filled.duplicate()

	for iz in range(gnz):
		for ix in range(gnx):
			var idx := iz * gnx + ix
			if not filled[idx]:
				var vx := gx0 + float(ix) * gcell
				var vz := gz0 + float(iz) * gcell
				grid_h[idx] = TownBackdrop.valley_height(vx, vz, _kit, baked) if _is_town else _valley_height(vx, vz)

	var cover_solids: Array[Dictionary] = []
	for s in baked.get("solids", []):
		var sk := str(s.get("kind", ""))
		if not (sk in ["walk", "stair", "bed"]):
			continue
		var top: Array = s.get("top", [])
		if top.size() < 3:
			continue
		var polys_to_add: Array[Array] = [top]
		if sk == "bed":
			var bsh := _bed_shift_for(str(s.get("plan_id", "")))
			if bsh != Vector2.ZERO:
				var shifted: Array = []
				for tp in top:
					shifted.append([float(tp[0]) + bsh.x, float(tp[1]), float(tp[2]) + bsh.y])
				polys_to_add.append(shifted)
		for poly in polys_to_add:
			var mm := _poly_min_max_y(poly, 0.0)
			var is_flat := (mm.y - mm.x) < 0.02
			var tris := PackedInt32Array()
			if not is_flat:
				var p2s := PackedVector2Array()
				for tp in poly:
					p2s.append(Vector2(float(tp[0]), float(tp[2])))
				tris = Geometry2D.triangulate_polygon(p2s)
			cover_solids.append({"rect": _poly_aabb_xz(poly, 0.05), "poly": poly, "min_y": mm.x, "flat": is_flat, "tris": tris})
	for w in baked.get("water", []):
		var wpoly_raw: Array = w.get("polygon", [])
		if wpoly_raw.size() < 3:
			continue
		var wy := float(w.get("y", 0.0))
		var wpoly: Array = []
		for wp in wpoly_raw:
			wpoly.append([float(wp[0]), wy, float(wp[1])])
		cover_solids.append({"rect": _poly_aabb_xz(wpoly, 0.05), "poly": wpoly, "min_y": wy, "flat": true, "tris": PackedInt32Array()})

	var pad_holes: Array[Rect2] = []
	for hl in g.get("holes", []):
		var bx: Array = hl.get("box", [])
		if bx.size() >= 4:
			pad_holes.append(Rect2(float(bx[0]) - 2.0, float(bx[1]) - 2.0, float(bx[2]) - float(bx[0]) + 4.0, float(bx[3]) - float(bx[1]) + 4.0))

	var emit_quads: Array[Vector2i] = []
	var used_vert: Array[bool] = []
	used_vert.resize(total)
	used_vert.fill(false)
	for iz in range(gnz - 1):
		for ix in range(gnx - 1):
			var c00 := iz * gnx + ix
			var c10 := c00 + 1
			var c01 := (iz + 1) * gnx + ix
			var c11 := c01 + 1
			var min_hd := mini(mini(hull_dist[c00], hull_dist[c10]), mini(hull_dist[c01], hull_dist[c11]))
			if min_hd > 1:
				continue
			var has_null := (not orig_valid[c00]) or (not orig_valid[c10]) or (not orig_valid[c01]) or (not orig_valid[c11])
			var emit := has_null
			if not emit:
				var qrect := Rect2(gx0 + float(ix) * gcell, gz0 + float(iz) * gcell, gcell, gcell)
				for hr in pad_holes:
					if hr.intersects(qrect):
						emit = true
						break
			if not emit:
				continue
			emit_quads.append(Vector2i(ix, iz))
			used_vert[c00] = true
			used_vert[c10] = true
			used_vert[c01] = true
			used_vert[c11] = true

	if emit_quads.is_empty():
		return

	var vert_pos: PackedVector3Array = PackedVector3Array()
	vert_pos.resize(total)
	for iz in range(gnz):
		for ix in range(gnx):
			var idx := iz * gnx + ix
			if not used_vert[idx]:
				continue
			var vx := gx0 + float(ix) * gcell
			var vz := gz0 + float(iz) * gcell
			var vy := grid_h[idx]
			if orig_valid[idx]:
				var actual_orig := _clamp_visual_ground_point(Vector3(vx, orig_h[idx], vz)).y
				vy = minf(vy, actual_orig - 0.04)
			else:
				vy = _clamp_visual_ground_point(Vector3(vx, vy, vz)).y
			var p2 := Vector2(vx, vz)
			for cs in cover_solids:
				if (cs.rect as Rect2).has_point(p2) and _point_in_poly_xz(p2, cs.poly as Array):
					vy = minf(vy, _solid_surface_y_at(vx, vz, cs) - 0.14)
			vert_pos[idx] = Vector3(vx, vy, vz)

	var accum_n: PackedVector3Array = PackedVector3Array()
	accum_n.resize(total)
	for q in emit_quads:
		var c00 := q.y * gnx + q.x
		var c10 := c00 + 1
		var c01 := (q.y + 1) * gnx + q.x
		var c11 := c01 + 1
		for tri in [[c00, c10, c11], [c00, c11, c01]]:
			var a := vert_pos[tri[0]]
			var b := vert_pos[tri[1]]
			var c := vert_pos[tri[2]]
			var fn := (c - a).cross(b - a)
			if fn.length_squared() > 1e-10:
				fn = fn.normalized()
				accum_n[tri[0]] += fn
				accum_n[tri[1]] += fn
				accum_n[tri[2]] += fn

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for q in emit_quads:
		var c00 := q.y * gnx + q.x
		var c10 := c00 + 1
		var c01 := (q.y + 1) * gnx + q.x
		var c11 := c01 + 1
		for tri in [[c00, c10, c11], [c00, c11, c01]]:
			var a := vert_pos[tri[0]]
			var b := vert_pos[tri[1]]
			var c := vert_pos[tri[2]]
			var fn := (c - a).cross(b - a)
			if fn.length_squared() < 1e-10:
				continue
			fn = fn.normalized()
			for idx: int in tri:
				var p := vert_pos[idx]
				var sn := accum_n[idx].normalized() if accum_n[idx].length_squared() > 1e-8 else fn
				var shore := clampf((1.25 - p.y) / 1.50, 0.0, 1.0)
				var cliff := clampf((0.74 - absf(sn.y)) / 0.22, 0.0, 1.0) * (1.0 - shore * 0.45)
				var grass := maxf(0.0, 1.0 - shore - cliff)
				var tot := maxf(grass + cliff + shore, 1e-4)
				st.set_normal(sn)
				st.set_color(Color(0.0, grass / tot, cliff / tot, shore / tot))
				st.set_uv(Vector2(p.x, p.z) * 0.12)
				st.add_vertex(p)

	var seal_mi := MeshInstance3D.new()
	seal_mi.name = "GroundVoidSeal"
	seal_mi.mesh = st.commit()
	seal_mi.material_override = _terrain_mat
	seal_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(seal_mi)

func _append_retaining_skirt(st: SurfaceTool, solid: Dictionary, baked: Dictionary, lower_walks: Array[Dictionary]) -> int:
	var top: Array = solid.get("top", [])
	var n_pts := top.size()
	if n_pts < 3:
		return 0
	var r_bot := float(solid.get("bottom_y", 0.0))
	var min_ref_y := r_bot
	var cx := 0.0
	var cz := 0.0
	var probes: Array[Vector2] = []
	for p in top:
		var px := float(p[0])
		var pz := float(p[2])
		cx += px
		cz += pz
		probes.append(Vector2(px, pz))
	probes.append(Vector2(cx / float(n_pts), cz / float(n_pts)))

	for pr in probes:
		for off: Vector2 in [Vector2.ZERO, Vector2(1.2, 0.0), Vector2(-1.2, 0.0), Vector2(0.0, 1.2), Vector2(0.0, -1.2)]:
			var sx := pr.x + off.x
			var sz := pr.y + off.y
			var gy = _sample_ground_y_precise(baked, sx, sz)
			var gval := float(gy) if gy != null else (TownBackdrop.valley_height(sx, sz, _kit, baked) if _is_town else _valley_height(sx, sz))
			min_ref_y = minf(min_ref_y, gval)
		for lw in lower_walks:
			if float(lw.min_y) < r_bot and (lw.rect as Rect2).has_point(pr):
				if str(lw.kind) == "walk" or float(lw.max_y) < r_bot:
					min_ref_y = minf(min_ref_y, float(lw.max_y))
				else:
					min_ref_y = minf(min_ref_y, float(lw.min_y))

	var target_bot := minf(min_ref_y, r_bot) - 1.8
	if r_bot <= target_bot + 0.15:
		return 0

	var pts: Array[Vector3] = []
	for p in top:
		pts.append(Vector3(float(p[0]), r_bot, float(p[2])))
	var area2 := 0.0
	for i in range(n_pts):
		var a := pts[i]
		var b := pts[(i + 1) % n_pts]
		area2 += a.x * b.z - b.x * a.z
	if area2 < 0.0:
		pts.reverse()

	var span_y := maxf(r_bot - target_bot, 0.25)
	var added := 0
	for i in range(n_pts):
		var j := (i + 1) % n_pts
		var a := pts[i]
		var b := Vector3(pts[i].x, target_bot, pts[i].z)
		var c := Vector3(pts[j].x, target_bot, pts[j].z)
		var d := pts[j]
		added += _append_prism_tri(st, a, b, c, target_bot, span_y, 0.36, 0.74, 0.74)
		added += _append_prism_tri(st, a, c, d, target_bot, span_y, 0.36, 0.74, 0.74)
	return added

func _skin_water_floor(body: StaticBody3D) -> void:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi == null:
		return
	mi.visible = false
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _compute_bridge_piers(baked: Dictionary) -> void:
	for s in baked.get("solids", []):
		if str(s.get("plan_id", "")) == "bridge_south_main":
			var top: Array = s.get("top", [])
			if top.size() >= 4:
				var c := _poly_center_xz(top)
				_bridge_pier_a_xz = c + Vector2(-3.2, -7.2)
				_bridge_pier_b_xz = c + Vector2(3.2, 7.2)
			return
	for s in baked.get("solids", []):
		if _bridge_ids.has(str(s.get("plan_id", ""))):
			var top: Array = s.get("top", [])
			if top.size() >= 4:
				var c := _poly_center_xz(top)
				_bridge_pier_a_xz = c + Vector2(-3.2, -7.2)
				_bridge_pier_b_xz = c + Vector2(3.2, 7.2)
			return

func _make_river_mat() -> ShaderMaterial:
	var water_mat: ShaderMaterial = (_mats["river_water"] as ShaderMaterial).duplicate()
	water_mat.set_shader_parameter("shallow_jade", Color(0.10, 0.54, 0.58, 1.0))
	water_mat.set_shader_parameter("mid_turquoise", Color(0.04, 0.36, 0.62, 1.0))
	water_mat.set_shader_parameter("deep_teal", Color(0.02, 0.18, 0.44, 1.0))
	water_mat.set_shader_parameter("deep_depth_m", 1.8)
	water_mat.set_shader_parameter("foam_depth_m", 0.20)
	water_mat.set_shader_parameter("sparkle_strength", 1.08)
	water_mat.set_shader_parameter("pier_wake_strength", 1.25)
	water_mat.set_shader_parameter("waterfall_wake_strength", 1.40)
	water_mat.set_shader_parameter("waterfall_west_xz", Vector2(-60.1, 22.6))
	water_mat.set_shader_parameter("waterfall_east_xz", Vector2(19.0, 66.4))
	water_mat.set_shader_parameter("boat_wake_strength", 0.65)
	water_mat.set_shader_parameter("boat_a_xz", Vector2(-3.0, 86.0))
	water_mat.set_shader_parameter("bridge_pier_a", _bridge_pier_a_xz)
	water_mat.set_shader_parameter("bridge_pier_b", _bridge_pier_b_xz)
	water_mat.set_shader_parameter("bridge_shadow_half_w", 5.4)
	water_mat.set_shader_parameter("bridge_shadow_strength", 0.48)
	water_mat.set_shader_parameter("flow_dir", Vector2(0.91, 0.41))
	water_mat.set_shader_parameter("sun_direction", Vector3(0.55, 0.65, 0.52).normalized())
	return water_mat

func _skin_water(mi: MeshInstance3D) -> void:
	mi.visible = false
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _tune_river_water(baked: Dictionary) -> void:
	var geo := get_parent().get_node_or_null("Geometry")
	if geo == null:
		return
	for w in baked.get("water", []):
		var mi := geo.get_node_or_null(str(w.id)) as MeshInstance3D
		if mi != null and mi.material_override is ShaderMaterial:
			var sm := mi.material_override as ShaderMaterial
			sm.set_shader_parameter("bridge_pier_a", _bridge_pier_a_xz)
			sm.set_shader_parameter("bridge_pier_b", _bridge_pier_b_xz)
			sm.set_shader_parameter("bridge_shadow_strength", 0.48)

func _fence_context_for_plan(plan_id: String) -> String:
	var fc: Dictionary = _kit.get("fence_contexts", {})
	if not fc.is_empty():
		if plan_id in fc.get("yard", []):
			return "yard"
		if plan_id in fc.get("waterfront", []):
			return "waterfront"
		if plan_id in fc.get("plaza", []):
			return "plaza"
	if plan_id in ["fx_yard", "fx_yard_lane", "microcase_house_yard", "fx_street_south", "fx_street_north"]:
		return "yard"
	if plan_id in ["bridge_south_main", "south_bridge_forecourt", "river_wade_north", "shore_ramp_west"]:
		return "waterfront"
	return "civic"

func _fence_post_occupied(pt_xz: Vector2, placed: Array[Vector2], min_dist: float) -> bool:
	var min_sq := min_dist * min_dist
	for prev in placed:
		if prev.distance_squared_to(pt_xz) < min_sq:
			return true
	return false

func _extract_wall_span(solid: Dictionary, w_h: float) -> Dictionary:
	var top: Array = solid.get("top", [])
	var pts: Array[Vector3] = []
	for p in top:
		var v := Vector3(float(p[0]), float(p[1]), float(p[2]))
		var dup := false
		for prev in pts:
			if Vector2(v.x - prev.x, v.z - prev.z).length_squared() < 1e-5:
				dup = true
				break
		if not dup:
			pts.append(v)
	if pts.size() < 2:
		return {}
	var c_xz := Vector2.ZERO
	var min_y := INF
	var max_y := -INF
	for v in pts:
		c_xz += Vector2(v.x, v.z)
		min_y = minf(min_y, v.y)
		max_y = maxf(max_y, v.y)
	c_xz /= float(pts.size())
	var best_edge_len := 0.0
	var axis_xz := Vector2(1.0, 0.0)
	for i in range(pts.size()):
		var a := pts[i]
		var b := pts[(i + 1) % pts.size()]
		var d2 := Vector2(b.x - a.x, b.z - a.z)
		var l := d2.length()
		if l > best_edge_len:
			best_edge_len = l
			axis_xz = d2 / l
	if best_edge_len < 1e-4:
		return {}
	var perp_xz := Vector2(-axis_xz.y, axis_xz.x)
	var u_min := INF
	var u_max := -INF
	var v_min := INF
	var v_max := -INF
	var us: Array[float] = []
	for v in pts:
		var rel := Vector2(v.x, v.z) - c_xz
		var u := rel.dot(axis_xz)
		var w := rel.dot(perp_xz)
		us.append(u)
		u_min = minf(u_min, u)
		u_max = maxf(u_max, u)
		v_min = minf(v_min, w)
		v_max = maxf(v_max, w)
	var span_len := u_max - u_min
	var wall_thick := v_max - v_min
	if span_len < wall_thick:
		var tmp_axis := axis_xz
		axis_xz = perp_xz
		perp_xz = -tmp_axis
		u_min = INF; u_max = -INF; v_min = INF; v_max = -INF
		us.clear()
		for v in pts:
			var rel := Vector2(v.x, v.z) - c_xz
			var u := rel.dot(axis_xz)
			var w := rel.dot(perp_xz)
			us.append(u)
			u_min = minf(u_min, u)
			u_max = maxf(u_max, u)
			v_min = minf(v_min, w)
			v_max = maxf(v_max, w)
		span_len = u_max - u_min
		wall_thick = v_max - v_min
	var v_mid := 0.5 * (v_min + v_max)
	var p0_xz := c_xz + axis_xz * u_min + perp_xz * v_mid
	var p1_xz := c_xz + axis_xz * u_max + perp_xz * v_mid
	var bot_y := float(solid.get("bottom_y", min_y - w_h))
	var y0_base := bot_y
	var y1_base := bot_y
	if (max_y - min_y) >= 0.05 and span_len >= 0.25:
		var u_mean := 0.0
		var y_mean := 0.0
		for i in range(pts.size()):
			u_mean += us[i]
			y_mean += pts[i].y
		u_mean /= float(pts.size())
		y_mean /= float(pts.size())
		var num := 0.0
		var den := 0.0
		for i in range(pts.size()):
			var du := us[i] - u_mean
			num += du * (pts[i].y - y_mean)
			den += du * du
		var slope := num / maxf(den, 1e-5)
		y0_base = y_mean + slope * (u_min - u_mean) - w_h
		y1_base = y_mean + slope * (u_max - u_mean) - w_h
	return {
		"p0": Vector3(p0_xz.x, y0_base, p0_xz.y),
		"p1": Vector3(p1_xz.x, y1_base, p1_xz.y),
		"center_xz": c_xz + axis_xz * (0.5 * (u_min + u_max)) + perp_xz * v_mid,
		"axis_xz": axis_xz,
		"span_len": span_len,
		"wall_thick": wall_thick,
		"bot_y": minf(y0_base, y1_base),
	}

func _emit_waterfront_balustrade_span(p0: Vector3, p1: Vector3, skirt_depth: float, stone_boxes: Array[Dictionary], cap_boxes: Array[Dictionary], iron_boxes: Array[Dictionary], placed_posts: Array[Vector2]) -> void:
	var delta := p1 - p0
	var horiz := Vector3(delta.x, 0.0, delta.z)
	var span := horiz.length()
	if span < 0.25:
		return
	var dir_x := horiz / span
	var dir_z := dir_x.cross(Vector3.UP).normalized()
	var upright_b := Basis(dir_x, Vector3.UP, dir_z)
	var slope_len := delta.length()
	var slope_x := delta / maxf(slope_len, 1e-5)
	var slope_y := dir_z.cross(slope_x).normalized()
	var slope_b := Basis(slope_x, slope_y, dir_z)
	var mid := (p0 + p1) * 0.5

	var par_above := 0.32
	var par_total_h := par_above + skirt_depth
	var par_mid_y := par_above - par_total_h * 0.5
	stone_boxes.append({"size": Vector3(slope_len + 0.08, par_total_h, 0.40), "tf": Transform3D(slope_b, mid + Vector3(0.0, par_mid_y, 0.0))})
	cap_boxes.append({"size": Vector3(slope_len + 0.14, 0.06, 0.46), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.35, 0.0))})
	cap_boxes.append({"size": Vector3(slope_len + 0.10, 0.09, 0.24), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.92, 0.0))})

	var bay_n := maxi(int(roundf(span / 4.1)), 1)
	var pier_fracs: Array[float] = []
	for i in range(bay_n + 1):
		var frac := float(i) / float(bay_n)
		pier_fracs.append(frac)
		var pt := p0.lerp(p1, frac)
		var pt_xz := Vector2(pt.x, pt.z)
		if not _fence_post_occupied(pt_xz, placed_posts, 0.68):
			placed_posts.append(pt_xz)
			var pier_h := 1.06 + skirt_depth
			var pier_cy := 1.06 - pier_h * 0.5
			stone_boxes.append({"size": Vector3(0.50, pier_h, 0.50), "tf": Transform3D(upright_b, pt + Vector3(0.0, pier_cy, 0.0))})
			cap_boxes.append({"size": Vector3(0.55, 0.05, 0.55), "tf": Transform3D(upright_b, pt + Vector3(0.0, 1.04, 0.0))})
			cap_boxes.append({"size": Vector3(0.60, 0.11, 0.60), "tf": Transform3D(upright_b, pt + Vector3(0.0, 1.115, 0.0))})

	var bal_n := maxi(int(floorf(span / 0.52)), 1)
	for bi in range(1, bal_n):
		var frac := float(bi) / float(bal_n)
		var clear_of_pier := true
		for pf in pier_fracs:
			if absf(frac - pf) * span < 0.34:
				clear_of_pier = false
				break
		if not clear_of_pier:
			continue
		var bp := p0.lerp(p1, frac)
		cap_boxes.append({"size": Vector3(0.11, 0.51, 0.11), "tf": Transform3D(upright_b, bp + Vector3(0.0, 0.625, 0.0))})

func _emit_context_fence_or_post(body: StaticBody3D, kind: String, plan_id: String, solid: Dictionary, w_h: float, stone_boxes: Array[Dictionary], cap_boxes: Array[Dictionary], timber_boxes: Array[Dictionary], iron_boxes: Array[Dictionary], placed_posts: Array[Vector2]) -> void:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi != null:
		mi.visible = false
	var ctx := _fence_context_for_plan(plan_id)
	var span_info := _extract_wall_span(solid, w_h)
	if span_info.is_empty():
		return

	if kind == "post":
		var c_xz: Vector2 = span_info.center_xz as Vector2
		var ax: Vector2 = span_info.axis_xz as Vector2
		var dir_x := Vector3(ax.x, 0.0, ax.y).normalized()
		var dir_z := dir_x.cross(Vector3.UP).normalized()
		var ub := Basis(dir_x, Vector3.UP, dir_z)
		var by := float(span_info.bot_y)
		var min_d := 0.48 if ctx == "yard" else (0.64 if ctx == "waterfront" else 0.54)
		if _fence_post_occupied(c_xz, placed_posts, min_d):
			return
		placed_posts.append(c_xz)
		var base := Vector3(c_xz.x, by, c_xz.y)
		if ctx == "yard":
			stone_boxes.append({"size": Vector3(0.28, 0.26, 0.28), "tf": Transform3D(ub, base + Vector3(0.0, 0.09, 0.0))})
			timber_boxes.append({"size": Vector3(0.14, 0.70, 0.14), "tf": Transform3D(ub, base + Vector3(0.0, 0.53, 0.0))})
			timber_boxes.append({"size": Vector3(0.18, 0.05, 0.18), "tf": Transform3D(ub, base + Vector3(0.0, 0.905, 0.0))})
		elif ctx == "waterfront":
			stone_boxes.append({"size": Vector3(0.50, 1.18, 0.50), "tf": Transform3D(ub, base + Vector3(0.0, 0.47, 0.0))})
			cap_boxes.append({"size": Vector3(0.55, 0.05, 0.55), "tf": Transform3D(ub, base + Vector3(0.0, 1.04, 0.0))})
			cap_boxes.append({"size": Vector3(0.60, 0.11, 0.60), "tf": Transform3D(ub, base + Vector3(0.0, 1.115, 0.0))})
		else:
			stone_boxes.append({"size": Vector3(0.38, 1.04, 0.38), "tf": Transform3D(ub, base + Vector3(0.0, 0.42, 0.0))})
			cap_boxes.append({"size": Vector3(0.46, 0.09, 0.46), "tf": Transform3D(ub, base + Vector3(0.0, 0.985, 0.0))})
		return

	var p0: Vector3 = span_info.p0 as Vector3
	var p1: Vector3 = span_info.p1 as Vector3
	var span := float(span_info.span_len)
	var delta := p1 - p0
	var horiz := Vector3(delta.x, 0.0, delta.z)
	var hlen := horiz.length()
	if hlen < 0.08:
		return
	var dir_x := horiz / hlen
	var dir_z := dir_x.cross(Vector3.UP).normalized()
	var upright_b := Basis(dir_x, Vector3.UP, dir_z)
	var slope_len := delta.length()
	var slope_x := delta / maxf(slope_len, 1e-5)
	var slope_y := dir_z.cross(slope_x).normalized()
	var slope_b := Basis(slope_x, slope_y, dir_z)
	var mid := (p0 + p1) * 0.5
	var c_xz: Vector2 = span_info.center_xz as Vector2

	if ctx == "waterfront":
		_emit_waterfront_balustrade_span(p0, p1, 0.12, stone_boxes, cap_boxes, iron_boxes, placed_posts)
		return

	if ctx == "yard":
		if span < 0.75:
			if span < 0.25 and _fence_post_occupied(c_xz, placed_posts, 0.50):
				return
			if not _fence_post_occupied(c_xz, placed_posts, 0.50):
				placed_posts.append(c_xz)
				stone_boxes.append({"size": Vector3(0.34, 0.62, 0.34), "tf": Transform3D(upright_b, mid + Vector3(0.0, 0.27, 0.0))})
				cap_boxes.append({"size": Vector3(0.40, 0.06, 0.40), "tf": Transform3D(upright_b, mid + Vector3(0.0, 0.61, 0.0))})
			return
		stone_boxes.append({"size": Vector3(slope_len + 0.06, 0.26, 0.34), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.09, 0.0))})
		cap_boxes.append({"size": Vector3(slope_len + 0.10, 0.05, 0.38), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.245, 0.0))})
		timber_boxes.append({"size": Vector3(slope_len + 0.04, 0.08, 0.06), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.44, 0.0))})
		timber_boxes.append({"size": Vector3(slope_len + 0.04, 0.08, 0.06), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.74, 0.0))})
		var post_bays := maxi(int(roundf(span / 2.0)), 1)
		var post_fracs: Array[float] = []
		for i in range(post_bays + 1):
			var frac := float(i) / float(post_bays)
			post_fracs.append(frac)
			var pt := p0.lerp(p1, frac)
			var pt_xz := Vector2(pt.x, pt.z)
			if not _fence_post_occupied(pt_xz, placed_posts, 0.48):
				placed_posts.append(pt_xz)
				timber_boxes.append({"size": Vector3(0.14, 0.70, 0.14), "tf": Transform3D(upright_b, pt + Vector3(0.0, 0.53, 0.0))})
				timber_boxes.append({"size": Vector3(0.18, 0.05, 0.18), "tf": Transform3D(upright_b, pt + Vector3(0.0, 0.905, 0.0))})
		var spin_n := maxi(int(floorf(span / 0.24)), 1)
		for si in range(1, spin_n):
			var frac := float(si) / float(spin_n)
			var clear := true
			for pf in post_fracs:
				if absf(frac - pf) * span < 0.11:
					clear = false
					break
			if not clear:
				continue
			var sp := p0.lerp(p1, frac)
			iron_boxes.append({"size": Vector3(0.028, 0.52, 0.028), "tf": Transform3D(upright_b, sp + Vector3(0.0, 0.54, 0.0))})
		return

	if ctx == "plaza" or plan_id == "central_compass_plaza":
		if span < 0.45:
			if span < 0.25 or _fence_post_occupied(c_xz, placed_posts, 0.58):
				return
			placed_posts.append(c_xz)
			stone_boxes.append({"size": Vector3(0.36, 0.62, 0.36), "tf": Transform3D(upright_b, mid + Vector3(0.0, 0.27, 0.0))})
			cap_boxes.append({"size": Vector3(0.42, 0.07, 0.42), "tf": Transform3D(upright_b, mid + Vector3(0.0, 0.615, 0.0))})
			return
		stone_boxes.append({"size": Vector3(slope_len + 0.08, 0.30, 0.36), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.11, 0.0))})
		cap_boxes.append({"size": Vector3(slope_len + 0.12, 0.06, 0.42), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.29, 0.0))})
		iron_boxes.append({"size": Vector3(slope_len + 0.04, 0.045, 0.045), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.56, 0.0))})
		iron_boxes.append({"size": Vector3(slope_len + 0.04, 0.036, 0.036), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.36, 0.0))})
		var plaza_fracs: Array[float] = [0.0, 1.0]
		for frac in plaza_fracs:
			var pt := p0.lerp(p1, frac)
			var pt_xz := Vector2(pt.x, pt.z)
			if not _fence_post_occupied(pt_xz, placed_posts, 0.58):
				placed_posts.append(pt_xz)
				stone_boxes.append({"size": Vector3(0.36, 0.64, 0.36), "tf": Transform3D(upright_b, pt + Vector3(0.0, 0.28, 0.0))})
				cap_boxes.append({"size": Vector3(0.42, 0.07, 0.42), "tf": Transform3D(upright_b, pt + Vector3(0.0, 0.635, 0.0))})
		var pbal_n := maxi(int(floorf(span / 0.24)), 1)
		for bi in range(1, pbal_n):
			var frac := float(bi) / float(pbal_n)
			if frac * span < 0.22 or (1.0 - frac) * span < 0.22:
				continue
			var bp := p0.lerp(p1, frac)
			iron_boxes.append({"size": Vector3(0.028, 0.22, 0.028), "tf": Transform3D(upright_b, bp + Vector3(0.0, 0.46, 0.0))})
		return

	if span < 0.55:
		if not _fence_post_occupied(c_xz, placed_posts, 0.58):
			placed_posts.append(c_xz)
			stone_boxes.append({"size": Vector3(0.38, 1.02, 0.38), "tf": Transform3D(upright_b, mid + Vector3(0.0, 0.43, 0.0))})
			cap_boxes.append({"size": Vector3(0.46, 0.09, 0.46), "tf": Transform3D(upright_b, mid + Vector3(0.0, 0.985, 0.0))})
		return
	stone_boxes.append({"size": Vector3(slope_len + 0.08, 0.34, 0.36), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.09, 0.0))})
	cap_boxes.append({"size": Vector3(slope_len + 0.12, 0.06, 0.42), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.29, 0.0))})
	iron_boxes.append({"size": Vector3(slope_len + 0.04, 0.05, 0.05), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.86, 0.0))})
	iron_boxes.append({"size": Vector3(slope_len + 0.04, 0.04, 0.04), "tf": Transform3D(slope_b, mid + Vector3(0.0, 0.34, 0.0))})
	var civic_bays := maxi(int(roundf(span / 3.5)), 1)
	var civic_fracs: Array[float] = []
	for i in range(civic_bays + 1):
		var frac := float(i) / float(civic_bays)
		civic_fracs.append(frac)
		var pt := p0.lerp(p1, frac)
		var pt_xz := Vector2(pt.x, pt.z)
		if not _fence_post_occupied(pt_xz, placed_posts, 0.58):
			placed_posts.append(pt_xz)
			stone_boxes.append({"size": Vector3(0.38, 1.02, 0.38), "tf": Transform3D(upright_b, pt + Vector3(0.0, 0.43, 0.0))})
			cap_boxes.append({"size": Vector3(0.46, 0.09, 0.46), "tf": Transform3D(upright_b, pt + Vector3(0.0, 0.985, 0.0))})
	var cbal_n := maxi(int(floorf(span / 0.24)), 1)
	for bi in range(1, cbal_n):
		var frac := float(bi) / float(cbal_n)
		var clear := true
		for pf in civic_fracs:
			if absf(frac - pf) * span < 0.23:
				clear = false
				break
		if not clear:
			continue
		var bp := p0.lerp(p1, frac)
		iron_boxes.append({"size": Vector3(0.030, 0.52, 0.030), "tf": Transform3D(upright_b, bp + Vector3(0.0, 0.60, 0.0))})

func _add_forecourt_perimeter_curbs(solid: Dictionary, stone_boxes: Array[Dictionary], cap_boxes: Array[Dictionary], iron_boxes: Array[Dictionary], placed_posts: Array[Vector2]) -> void:
	var top: Array = solid.get("top", [])
	if top.is_empty():
		return
	var y_surf := float(top[0][1])
	var center_xz := _poly_center_xz(top)
	var exposed_segs: Array = []
	if _is_town and _baked.has("boundary"):
		for row in _baked.get("boundary", []):
			if str(row.get("piece", "")) != "south_bridge_forecourt":
				continue
			var btype := str(row.get("type", ""))
			if btype == "ground" or btype == "shore_with_exit" or (btype == "wall" and row.get("backed_by", null) != null):
				var a: Array = row.get("a", [])
				var b: Array = row.get("b", [])
				if a.size() >= 3 and b.size() >= 3:
					exposed_segs.append([Vector2(float(a[0]), float(a[2])), Vector2(float(b[0]), float(b[2]))])
	if exposed_segs.is_empty():
		exposed_segs = [
			[Vector2(-28.29, 85.48), Vector2(-33.12, 83.32)],
			[Vector2(-39.877, 80.288), Vector2(-44.71, 78.12)],
			[Vector2(-44.71, 78.12), Vector2(-47.71, 84.82)],
			[Vector2(-47.71, 84.82), Vector2(-43.241, 86.823)],
			[Vector2(-35.759, 90.177), Vector2(-31.29, 92.18)],
		]
	for seg in exposed_segs:
		var a2: Vector2 = seg[0]
		var b2: Vector2 = seg[1]
		var edge := b2 - a2
		var elen := edge.length()
		if elen < 0.3:
			continue
		var ed := edge / elen
		var inward := Vector2(-ed.y, ed.x)
		if inward.dot(center_xz - (a2 + b2) * 0.5) < 0.0:
			inward = -inward
		var off := inward * 0.14
		var p0 := Vector3(a2.x + off.x, y_surf, a2.y + off.y)
		var p1 := Vector3(b2.x + off.x, y_surf, b2.y + off.y)
		_emit_waterfront_balustrade_span(p0, p1, 0.85, stone_boxes, cap_boxes, iron_boxes, placed_posts)

func _add_avenue_east_garden_kerbs(stone_boxes: Array[Dictionary], cap_boxes: Array[Dictionary]) -> void:
	var y_surf := 5.20
	var kerb_segs: Array = [
		[Vector2(-5.700, 25.140), Vector2(-7.945, 30.183)],
		[Vector2(-7.945, 30.183), Vector2(-9.425, 29.524)],
		[Vector2(-9.425, 29.524), Vector2(-10.246, 31.369)],
		[Vector2(-13.102, 37.782), Vector2(-14.123, 40.075)],
		[Vector2(-14.123, 40.075), Vector2(-12.461, 40.815)],
		[Vector2(-12.461, 40.815), Vector2(-13.844, 43.921)],
		[Vector2(-13.844, 43.921), Vector2(-15.506, 43.181)],
		[Vector2(-15.506, 43.181), Vector2(-16.169, 44.670)],
	]
	for seg in kerb_segs:
		var a2: Vector2 = seg[0] as Vector2
		var b2: Vector2 = seg[1] as Vector2
		var edge := b2 - a2
		var elen := edge.length()
		if elen < 0.15:
			continue
		var ed := edge / elen
		var bx := Vector3(ed.x, 0.0, ed.y)
		var bz := Vector3(-ed.y, 0.0, ed.x)
		var mid2 := (a2 + b2) * 0.5
		var tf_b := Basis(bx, Vector3.UP, bz)
		stone_boxes.append({
			"size": Vector3(elen + 0.18, 0.44, 0.22),
			"tf": Transform3D(tf_b, Vector3(mid2.x, y_surf - 0.11, mid2.y)),
		})
		cap_boxes.append({
			"size": Vector3(elen + 0.22, 0.06, 0.26),
			"tf": Transform3D(tf_b, Vector3(mid2.x, y_surf + 0.13, mid2.y)),
		})

func _skin_stair_or_ramp(body: StaticBody3D, plan_id: String, solid: Dictionary, town_batches: Dictionary = {}) -> void:
	if _bridge_ids.has(plan_id):
		_skin_bridge_arched(body, solid)
	elif _shore_ids.has(plan_id):
		_skin_box_uv_body(body, _ashlar_mat, 0.36, 0.78, 1.0, true)
	else:
		if _is_town and not town_batches.is_empty():
			town_batches["stair_treads_tris"] += _append_body_to_batch(body, town_batches["stair_treads"] as SurfaceTool, 0.48, 0.84, 1.0, false)
		else:
			_skin_box_uv_body(body, _mats["terrace_slate"], 0.48, 0.84, 1.0, true)
		_add_stair_step_visuals(body, solid, town_batches)

func _skin_bridge_arched(body: StaticBody3D, solid: Dictionary) -> void:
	var top: Array = solid.get("top", [])
	if top.size() < 4:
		_skin_box_uv_body(body, _road_mat, 0.72, 0.85, 1.0, false)
		return
	var low_pts: Array[Vector3] = []
	var high_pts: Array[Vector3] = []
	var y_mm := _poly_min_max_y(top, 3.2)
	if (y_mm.y - y_mm.x) < 0.1:
		var q0 := Vector3(float(top[0][0]), float(top[0][1]), float(top[0][2]))
		var q1 := Vector3(float(top[1][0]), float(top[1][1]), float(top[1][2]))
		var q2 := Vector3(float(top[2][0]), float(top[2][1]), float(top[2][2]))
		var q3 := Vector3(float(top[3][0]), float(top[3][1]), float(top[3][2]))
		if q0.distance_to(q1) >= q1.distance_to(q2):
			low_pts = [q0, q3]
			high_pts = [q1, q2]
		else:
			low_pts = [q0, q1]
			high_pts = [q3, q2]
	else:
		var y_mid := 0.5 * (y_mm.x + y_mm.y)
		for p in top:
			var v := Vector3(float(p[0]), float(p[1]), float(p[2]))
			if v.y <= y_mid:
				low_pts.append(v)
			else:
				high_pts.append(v)
	if low_pts.size() < 2 or high_pts.size() < 2:
		_skin_box_uv_body(body, _road_mat, 0.72, 0.85, 1.0, false)
		return
	var p0 := (low_pts[0] + low_pts[1]) * 0.5
	var p1 := (high_pts[0] + high_pts[1]) * 0.5
	var dir := p1 - p0
	var horiz := Vector3(dir.x, 0.0, dir.z)
	var span := horiz.length()
	var fwd := horiz / maxf(span, 0.01)
	var right := Vector3.UP.cross(fwd).normalized()
	var width := (low_pts[0] - low_pts[1]).length()

	var orig_mi := body.get_node_or_null("mesh") as MeshInstance3D
	if orig_mi != null:
		orig_mi.visible = false

	var vis := Node3D.new()
	vis.name = "bridge_visual"
	body.add_child(vis)

	var slope_fwd := dir.normalized()
	var slope_up := slope_fwd.cross(right).normalized()
	var slope_basis := Basis(right, slope_up, slope_fwd)
	var deck_mid := (p0 + p1) * 0.5 - Vector3(0.0, 0.24, 0.0)
	var deck_mi := _make_merged_boxes_mi([{"size": Vector3(width + 0.12, 0.48, dir.length() + 0.2), "tf": Transform3D(slope_basis, deck_mid)}], _road_mat, 0.72)
	deck_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(deck_mi)

	var ashlar_boxes: Array[Dictionary] = []
	var coping_boxes: Array[Dictionary] = []
	var arch_count := 3
	var pier_w := 1.45
	for i in range(arch_count + 1):
		var frac := float(i) / float(arch_count)
		var center: Vector3 = p0.lerp(p1, frac)
		var pier_top_y := center.y - 0.30
		var pier_h := maxf(pier_top_y - (-2.2), 1.0)
		var pw := pier_w if (i > 0 and i < arch_count) else 1.85
		ashlar_boxes.append({"size": Vector3(width + 0.46, pier_h, pw), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(center.x, -2.2 + pier_h * 0.5, center.z))})
		coping_boxes.append({"size": Vector3(width + 0.88, 0.30, pw + 0.38), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(center.x, 0.48, center.z))})
		coping_boxes.append({"size": Vector3(width + 0.78, 0.26, pw + 0.26), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(center.x, pier_top_y + 0.08, center.z))})

	for side: float in [-1.0, 1.0]:
		var curb_pos: Vector3 = (p0 + p1) * 0.5 + right * (side * (width * 0.5 + 0.14)) - Vector3(0.0, 0.19, 0.0)
		coping_boxes.append({"size": Vector3(0.40, 0.56, dir.length() + 0.30), "tf": Transform3D(slope_basis, curb_pos)})

	if absf(p1.y - p0.y) < 0.25:
		for end_idx in range(2):
			var end_pt: Vector3 = p0 if end_idx == 0 else p1
			var out_dir: Vector3 = -fwd if end_idx == 0 else fwd
			var end_basis := Basis(right, Vector3.UP, out_dir)
			var abut_h := maxf(end_pt.y + 0.66 - (-2.2), 1.0)
			for side: float in [-1.0, 1.0]:
				var lat_dir := right * side
				var pil_pos := end_pt + out_dir * 0.22 + lat_dir * (width * 0.5 + 0.32)
				ashlar_boxes.append({"size": Vector3(0.74, abut_h, 0.96), "tf": Transform3D(end_basis, Vector3(pil_pos.x, -2.2 + abut_h * 0.5, pil_pos.z))})
				coping_boxes.append({"size": Vector3(0.86, 0.14, 1.08), "tf": Transform3D(end_basis, Vector3(pil_pos.x, end_pt.y + 0.73, pil_pos.z))})

				var w_dir := (lat_dir * 0.92 - out_dir * 0.39).normalized()
				var w_perp := Vector3.UP.cross(w_dir).normalized()
				var w_basis := Basis(w_perp, Vector3.UP, w_dir)
				var w1_pos := end_pt - out_dir * 0.06 + lat_dir * (width * 0.5 + 0.94)
				var w1_h := maxf(end_pt.y + 0.28 - (-2.2), 1.0)
				ashlar_boxes.append({"size": Vector3(0.54, w1_h, 1.18), "tf": Transform3D(w_basis, Vector3(w1_pos.x, -2.2 + w1_h * 0.5, w1_pos.z))})
				coping_boxes.append({"size": Vector3(0.62, 0.11, 1.24), "tf": Transform3D(w_basis, Vector3(w1_pos.x, end_pt.y + 0.335, w1_pos.z))})

				var w2_pos := end_pt - out_dir * 0.48 + lat_dir * (width * 0.5 + 1.80)
				var w2_h := maxf(end_pt.y - 0.18 - (-2.2), 1.0)
				ashlar_boxes.append({"size": Vector3(0.48, w2_h, 1.12), "tf": Transform3D(w_basis, Vector3(w2_pos.x, -2.2 + w2_h * 0.5, w2_pos.z))})
				coping_boxes.append({"size": Vector3(0.56, 0.10, 1.18), "tf": Transform3D(w_basis, Vector3(w2_pos.x, end_pt.y - 0.13, w2_pos.z))})

	var st_arch := SurfaceTool.new()
	st_arch.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_voussoir := SurfaceTool.new()
	st_voussoir.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs := 14
	for a_idx in range(arch_count):
		var f0 := float(a_idx) / float(arch_count)
		var f1 := float(a_idx + 1) / float(arch_count)
		var q0: Vector3 = p0.lerp(p1, f0)
		var q1: Vector3 = p0.lerp(p1, f1)
		var clear_half := maxf((span / float(arch_count)) * 0.5 - pier_w * 0.5 + 0.02, 1.0)
		var qmid := (q0 + q1) * 0.5
		var deck_y_mid := qmid.y - 0.30
		var spring_y := 0.55
		var arch_rise := maxf(deck_y_mid - spring_y - 0.42, 0.9)
		var hw := width * 0.5 + 0.12
		var vw := hw + 0.12
		for s in range(segs):
			var th0 := PI * float(s) / float(segs)
			var th1 := PI * float(s + 1) / float(segs)
			var u0 := -cos(th0) * clear_half
			var u1 := -cos(th1) * clear_half
			var ay0 := spring_y + sin(th0) * arch_rise
			var ay1 := spring_y + sin(th1) * arch_rise
			var top0 := p0.y + (p1.y - p0.y) * clampf(f0 + (0.5 + u0 / (clear_half * 2.0)) / float(arch_count), 0.0, 1.0) - 0.06
			var top1 := p0.y + (p1.y - p0.y) * clampf(f0 + (0.5 + u1 / (clear_half * 2.0)) / float(arch_count), 0.0, 1.0) - 0.06
			var c0 := Vector3(qmid.x, 0.0, qmid.z) + fwd * u0
			var c1 := Vector3(qmid.x, 0.0, qmid.z) + fwd * u1
			for side: float in [-1.0, 1.0]:
				var off := right * (side * hw)
				var b0 := c0 + off + Vector3(0.0, ay0, 0.0)
				var b1 := c1 + off + Vector3(0.0, ay1, 0.0)
				var t0 := c0 + off + Vector3(0.0, top0, 0.0)
				var t1 := c1 + off + Vector3(0.0, top1, 0.0)
				if side > 0.0:
					_add_quad_st(st_arch, b0, b1, t1, t0, 0.36)
				else:
					_add_quad_st(st_arch, b1, b0, t0, t1, 0.36)
				if s > 0 and s < segs - 1:
					var voff := right * (side * vw)
					var vb0 := c0 + voff + Vector3(0.0, ay0, 0.0)
					var vb1 := c1 + voff + Vector3(0.0, ay1, 0.0)
					var vt0 := c0 + voff + Vector3(0.0, minf(ay0 + 0.38, top0 - 0.04), 0.0)
					var vt1 := c1 + voff + Vector3(0.0, minf(ay1 + 0.38, top1 - 0.04), 0.0)
					if side > 0.0:
						_add_quad_st(st_voussoir, vb0, vb1, vt1, vt0, 0.46)
					else:
						_add_quad_st(st_voussoir, vb1, vb0, vt0, vt1, 0.46)
			var sl0 := c0 - right * hw + Vector3(0.0, ay0, 0.0)
			var sr0 := c0 + right * hw + Vector3(0.0, ay0, 0.0)
			var sl1 := c1 - right * hw + Vector3(0.0, ay1, 0.0)
			var sr1 := c1 + right * hw + Vector3(0.0, ay1, 0.0)
			_add_quad_st(st_arch, sl0, sr0, sr1, sl1, 0.36)

	_append_boxes_to_st(st_arch, ashlar_boxes, 0.34)
	_append_boxes_to_st(st_voussoir, coping_boxes, 0.44)

	st_arch.generate_tangents()
	var arch_mi := MeshInstance3D.new()
	arch_mi.mesh = st_arch.commit()
	arch_mi.material_override = _ashlar_mat
	vis.add_child(arch_mi)

	st_voussoir.generate_tangents()
	var voussoir_mi := MeshInstance3D.new()
	voussoir_mi.mesh = st_voussoir.commit()
	voussoir_mi.material_override = _mats["stone_coping"]
	voussoir_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(voussoir_mi)

func _add_quad_st(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, d: Vector3, rate: float) -> void:
	var n := (c - a).cross(b - a)
	if n.length_squared() < 1e-10:
		return
	n = n.normalized()
	for tri in [[a, b, c], [a, c, d]]:
		st.set_normal(n)
		for p: Vector3 in tri:
			st.set_color(Color(0.92, 0.92, 0.92, 1.0))
			st.set_uv(_box_uv(p, n, rate))
			st.add_vertex(p)

func _append_boxes_to_st(st: SurfaceTool, boxes: Array[Dictionary], rate: float) -> int:
	var unit_bm := BoxMesh.new()
	unit_bm.size = Vector3.ONE
	var unit_faces := unit_bm.get_faces()
	var tris := 0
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
			tris += 1
	return tris

func _add_stair_step_visuals(body: StaticBody3D, solid: Dictionary, town_batches: Dictionary = {}) -> void:
	var top: Array = solid.get("top", [])
	if top.size() < 4:
		return
	var y_mm := _poly_min_max_y(top, 5.2)
	var rise := y_mm.y - y_mm.x
	if rise < 0.4:
		return
	var y_mid := 0.5 * (y_mm.x + y_mm.y)
	var low_pts: Array[Vector3] = []
	var high_pts: Array[Vector3] = []
	for p in top:
		var v := Vector3(float(p[0]), float(p[1]), float(p[2]))
		if v.y <= y_mid:
			low_pts.append(v)
		else:
			high_pts.append(v)
	if low_pts.size() < 2 or high_pts.size() < 2:
		return
	var p0 := (low_pts[0] + low_pts[1]) * 0.5
	var p1 := (high_pts[0] + high_pts[1]) * 0.5
	var horiz := Vector3(p1.x - p0.x, 0.0, p1.z - p0.z)
	var span := horiz.length()
	if span < 0.8:
		return
	var fwd := horiz / span
	var right := Vector3.UP.cross(fwd).normalized()
	var width := (low_pts[0] - low_pts[1]).length() - 0.14
	var steps := clampi(roundi(rise / 0.22), 4, 24)
	var step_d := span / float(steps)
	var step_h := rise / float(steps)
	var batch_mode := _is_town and not town_batches.is_empty()
	var vis: Node3D = null
	if not batch_mode:
		vis = Node3D.new()
		vis.name = "stair_visual"
		body.add_child(vis)
	var tread_boxes: Array[Dictionary] = []
	var nosing_boxes: Array[Dictionary] = []
	var cheek_boxes: Array[Dictionary] = []
	var cheek_cap_boxes: Array[Dictionary] = []
	for i in range(steps):
		var frac := (float(i) + 0.5) / float(steps)
		var base: Vector3 = p0.lerp(p1, frac)
		var tread_y := y_mm.x + float(i + 1) * step_h - 0.015
		tread_boxes.append({"size": Vector3(width, step_h + 0.04, step_d + 0.03), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(base.x, tread_y - step_h * 0.5, base.z))})
		var nose_pos: Vector3 = base - fwd * (step_d * 0.44)
		nosing_boxes.append({"size": Vector3(width + 0.02, 0.055, 0.11), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(nose_pos.x, tread_y - 0.02, nose_pos.z))})
	var slope_dir := (p1 - p0).normalized()
	var slope_up := slope_dir.cross(right).normalized()
	var slope_basis := Basis(right, slope_up, slope_dir)
	var slope_len := p0.distance_to(p1) + 0.35
	var cheek_mid := (p0 + p1) * 0.5
	for side: float in [-1.0, 1.0]:
		var off := right * (side * (width * 0.5 + 0.22))
		cheek_boxes.append({"size": Vector3(0.38, 0.72, slope_len), "tf": Transform3D(slope_basis, cheek_mid + off + Vector3(0.0, 0.16, 0.0))})
		cheek_cap_boxes.append({"size": Vector3(0.46, 0.11, slope_len + 0.08), "tf": Transform3D(slope_basis, cheek_mid + off + Vector3(0.0, 0.54, 0.0))})
		var post_b := p0 + off - fwd * 0.12
		cheek_boxes.append({"size": Vector3(0.46, 0.78, 0.46), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(post_b.x, y_mm.x + 0.32, post_b.z))})
		cheek_cap_boxes.append({"size": Vector3(0.54, 0.11, 0.54), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(post_b.x, y_mm.x + 0.75, post_b.z))})
		var post_t := p1 + off + fwd * 0.12
		cheek_boxes.append({"size": Vector3(0.46, 0.78, 0.46), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(post_t.x, y_mm.y + 0.32, post_t.z))})
		cheek_cap_boxes.append({"size": Vector3(0.54, 0.11, 0.54), "tf": Transform3D(Basis(right, Vector3.UP, fwd), Vector3(post_t.x, y_mm.y + 0.75, post_t.z))})
	var steps_st: SurfaceTool = town_batches["stair_treads"] as SurfaceTool if batch_mode else SurfaceTool.new()
	if not batch_mode:
		steps_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var tread_tris := 0
	for spec in tread_boxes:
		var bm := BoxMesh.new()
		bm.size = spec.size as Vector3
		var tf: Transform3D = spec.tf as Transform3D
		var faces := bm.get_faces()
		for fi in range(0, faces.size(), 3):
			var a := tf * faces[fi]
			var b := tf * faces[fi + 1]
			var c := tf * faces[fi + 2]
			var n := (c - a).cross(b - a)
			if n.length_squared() < 1e-10:
				continue
			n = n.normalized()
			var col := Color(0.95, 0.94, 0.90, 1.0) if n.y > 0.5 else Color(0.56, 0.55, 0.54, 1.0)
			steps_st.set_normal(n)
			for p: Vector3 in [a, b, c]:
				steps_st.set_color(col)
				steps_st.set_uv(_box_uv(p, n, 0.58))
				steps_st.add_vertex(p)
			tread_tris += 1
	if batch_mode:
		town_batches["stair_treads_tris"] += tread_tris
		town_batches["stair_caps_tris"] += _append_boxes_to_st(town_batches["stair_caps"] as SurfaceTool, nosing_boxes, 0.68)
		town_batches["stair_cheeks_tris"] += _append_boxes_to_st(town_batches["stair_cheeks"] as SurfaceTool, cheek_boxes, 0.42)
		town_batches["stair_caps_tris"] += _append_boxes_to_st(town_batches["stair_caps"] as SurfaceTool, cheek_cap_boxes, 0.54)
		var l_arr: Array[Transform3D] = town_batches["lantern_xfs"] as Array[Transform3D]
		for side: float in [-1.0, 1.0]:
			var lpos: Vector3 = p0 + right * (side * (width * 0.5 + 0.34)) - fwd * 0.15
			l_arr.append(Transform3D(Basis(right * (-side), Vector3.UP, fwd * (-side)), Vector3(lpos.x, y_mm.x, lpos.z)))
		return
	steps_st.generate_tangents()
	var steps_mi := MeshInstance3D.new()
	steps_mi.mesh = steps_st.commit()
	steps_mi.material_override = _mats["terrace_slate"]
	steps_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	vis.add_child(steps_mi)
	var nose_mi := _make_merged_boxes_mi(nosing_boxes, _mats["stone_coping"], 0.68)
	nose_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(nose_mi)
	var cheek_mi := _make_merged_boxes_mi(cheek_boxes, _ashlar_mat, 0.42)
	cheek_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	vis.add_child(cheek_mi)
	var cheek_cap_mi := _make_merged_boxes_mi(cheek_cap_boxes, _mats["stone_coping"], 0.54)
	cheek_cap_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vis.add_child(cheek_cap_mi)
	var lantern_scene := _load_scene(str(_kit.props.lantern))
	for side: float in [-1.0, 1.0]:
		var lpos: Vector3 = p0 + right * (side * (width * 0.5 + 0.34)) - fwd * 0.15
		var linst: Node3D = lantern_scene.instantiate()
		linst.transform = Transform3D(Basis(right * (-side), Vector3.UP, fwd * (-side)), Vector3(lpos.x, y_mm.x, lpos.z))
		_disable_shadows_recursive(linst)
		vis.add_child(linst)

func _append_curb_block_st(st: SurfaceTool, center: Vector3, dir_x: Vector3, dir_z: Vector3, length: float, width: float, height: float, tint: float) -> void:
	var bm := BoxMesh.new()
	bm.size = Vector3(length, height, width)
	var dz := dir_z
	if dir_x.cross(Vector3.UP).dot(dz) < 0.0:
		dz = -dz
	var b := Basis(dir_x, Vector3.UP, dz)
	var tf := Transform3D(b, center)
	var faces := bm.get_faces()
	for i in range(0, faces.size(), 3):
		var pa := tf * faces[i]
		var pb := tf * faces[i + 1]
		var pc := tf * faces[i + 2]
		var n := (pc - pa).cross(pb - pa)
		if n.length_squared() < 1e-10:
			continue
		n = n.normalized()
		var shade := tint * (1.02 if n.y > 0.5 else 0.86)
		var col := Color(shade, shade * 0.99, shade * 0.96, 1.0)
		st.set_normal(n)
		for p in [pa, pb, pc]:
			st.set_color(col)
			st.set_uv(_box_uv(p, n, 0.72))
			st.add_vertex(p)

func _bed_shift_for(bed_pid: String) -> Vector2:
	var bed_shifts: Dictionary = _kit.get("bed_shifts", {})
	if bed_shifts.has(bed_pid):
		var sh: Array = bed_shifts[bed_pid]
		return Vector2(float(sh[0]), float(sh[1]))
	if not _is_town:
		if bed_pid == "pit_avenue_tavern":
			return Vector2(-1.30, 0.60)
		elif bed_pid == "pit_avenue_guard":
			return Vector2(-0.30, -0.98)
	return Vector2.ZERO

func _skin_bed(body: StaticBody3D, solid: Dictionary, tree_positions: Array[Vector2], pit_apron_quads: Array, town_batches: Dictionary = {}) -> void:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi == null or mi.mesh == null:
		return
	var batch_mode := _is_town and not town_batches.is_empty()
	var st_curb: SurfaceTool = town_batches["bed_curbs"] as SurfaceTool if batch_mode else SurfaceTool.new()
	var st_soil: SurfaceTool = town_batches["bed_soil"] as SurfaceTool if batch_mode else SurfaceTool.new()
	if not batch_mode:
		st_curb.begin(Mesh.PRIMITIVE_TRIANGLES)
		st_soil.begin(Mesh.PRIMITIVE_TRIANGLES)

	var top: Array = solid.get("top", [])
	var bed_pid := str(solid.get("plan_id", ""))
	var bed_shift := _bed_shift_for(bed_pid)
	var bot_y := float(solid.get("bottom_y", 4.2))
	var curb_tris := 0
	var soil_tris := 0
	if top.size() >= 3:
		var pts: Array[Vector3] = []
		for p in top:
			pts.append(Vector3(float(p[0]) + bed_shift.x, float(p[1]), float(p[2]) + bed_shift.y))
		var area2 := 0.0
		for i in range(pts.size()):
			var a := pts[i]
			var b := pts[(i + 1) % pts.size()]
			area2 += a.x * b.z - b.x * a.z
		if area2 < 0.0:
			pts.reverse()
		var top_y := pts[0].y
		var span_y := maxf(top_y - bot_y, 0.25)
		for i in range(pts.size()):
			var j := (i + 1) % pts.size()
			var t0 := pts[i]
			var t1 := pts[j]
			var b0 := Vector3(t0.x, bot_y, t0.z)
			var b1 := Vector3(t1.x, bot_y, t1.z)
			curb_tris += _append_prism_tri(st_curb, t0, b0, b1, bot_y, span_y, 0.65, 0.78, 0.90)
			curb_tris += _append_prism_tri(st_curb, t0, b1, t1, bot_y, span_y, 0.65, 0.78, 0.90)

		var soil_y := top_y - 0.035
		if pts.size() == 4:
			var p0 := Vector2(pts[0].x, pts[0].z)
			var p1 := Vector2(pts[1].x, pts[1].z)
			var p2 := Vector2(pts[2].x, pts[2].z)
			var p3 := Vector2(pts[3].x, pts[3].z)
			var nu := 8
			var nv := 5
			var grid: Array[Vector3] = []
			var cols: Array[Color] = []
			for iv in range(nv + 1):
				var vf := float(iv) / float(nv)
				for iu in range(nu + 1):
					var uf := float(iu) / float(nu)
					var q := p0.lerp(p1, uf).lerp(p3.lerp(p2, uf), vf)
					var mottle := 0.86 + 0.11 * sin(q.x * 2.9 + q.y * 2.1) * cos(q.x * 1.9 - q.y * 3.2)
					var collar := 1.0
					var mound := 0.0
					for tp in tree_positions:
						var d := q.distance_to(tp)
						if d < 1.08:
							collar = minf(collar, lerpf(0.46, 1.0, smoothstep(0.16, 1.08, d)))
							mound = maxf(mound, 0.042 * (1.0 - smoothstep(0.18, 0.88, d)))
					var edge_d := minf(minf(uf, 1.0 - uf), minf(vf, 1.0 - vf))
					var edge_ao := lerpf(0.72, 1.0, smoothstep(0.0, 0.16, edge_d))
					var shade := clampf(mottle * collar * edge_ao, 0.42, 0.98)
					var h_bump := 0.014 * sin(q.x * 3.1 + q.y * 2.7) * edge_ao + mound
					grid.append(Vector3(q.x, soil_y + h_bump, q.y))
					cols.append(Color(shade * 0.96, shade * 0.90, shade * 0.82, 1.0))
			for iv in range(nv):
				for iu in range(nu):
					var i00 := iv * (nu + 1) + iu
					var i10 := i00 + 1
					var i01 := i00 + (nu + 1)
					var i11 := i01 + 1
					for tri in [[i00, i10, i11], [i00, i11, i01]]:
						var va := grid[tri[0]]
						var vb := grid[tri[1]]
						var vc := grid[tri[2]]
						var n := (vc - va).cross(vb - va)
						if n.y < 0.0:
							var tmp := vb
							vb = vc
							vc = tmp
							n = -n
						n = n.normalized() if n.length_squared() > 1e-10 else Vector3.UP
						st_soil.set_normal(n)
						var idx_order: Array = [tri[0], tri[1], tri[2]] if (grid[tri[1]] == vb) else [tri[0], tri[2], tri[1]]
						for gi: int in idx_order:
							var gp := grid[gi]
							st_soil.set_color(cols[gi])
							st_soil.set_uv(Vector2(gp.x, gp.z) * 0.78)
							st_soil.add_vertex(gp)
						soil_tris += 1
		else:
			for i in range(1, pts.size() - 1):
				var va := Vector3(pts[0].x, soil_y, pts[0].z)
				var vb := Vector3(pts[i].x, soil_y, pts[i].z)
				var vc := Vector3(pts[i + 1].x, soil_y, pts[i + 1].z)
				st_soil.set_normal(Vector3.UP)
				for gp: Vector3 in [va, vb, vc]:
					st_soil.set_color(Color(0.90, 0.86, 0.80, 1.0))
					st_soil.set_uv(Vector2(gp.x, gp.z) * 0.78)
					st_soil.add_vertex(gp)
				soil_tris += 1

		var center_xz := _poly_center_xz(top) + bed_shift
		var curb_w := 0.24
		var curb_h := 0.12
		for ei in range(top.size()):
			var pa2 := Vector2(float(top[ei][0]) + bed_shift.x, float(top[ei][2]) + bed_shift.y)
			var pb2 := Vector2(float(top[(ei + 1) % top.size()][0]) + bed_shift.x, float(top[(ei + 1) % top.size()][2]) + bed_shift.y)
			var edge := pb2 - pa2
			var elen := edge.length()
			if elen < 0.2:
				continue
			var ed := edge / elen
			var inward := Vector2(-ed.y, ed.x)
			if inward.dot(center_xz - (pa2 + pb2) * 0.5) < 0.0:
				inward = -inward
			var blocks := maxi(int(roundf(elen / 0.78)), 2)
			var step := elen / float(blocks)
			var dx := Vector3(ed.x, 0.0, ed.y)
			var dz := Vector3(inward.x, 0.0, inward.y)
			for bi in range(blocks):
				var mid2 := pa2 + ed * ((float(bi) + 0.5) * step) + inward * (curb_w * 0.38)
				var tint := 0.93 + float(((ei * 13 + bi * 7) % 5)) * 0.025
				var bh := curb_h + (0.005 if (bi + ei) % 2 == 0 else -0.003)
				_append_curb_block_st(st_curb, Vector3(mid2.x, top_y + bh * 0.42, mid2.y), dx, dz, step - 0.008, curb_w, bh, tint)
				curb_tris += 12

	if batch_mode:
		mi.visible = false
		town_batches["bed_curbs_tris"] += curb_tris
		town_batches["bed_soil_tris"] += soil_tris
	else:
		st_curb.generate_tangents()
		mi.mesh = st_curb.commit()
		mi.material_override = _curb_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		st_soil.generate_tangents()
		var soil_mi := MeshInstance3D.new()
		soil_mi.name = "soil_top"
		soil_mi.mesh = st_soil.commit()
		soil_mi.material_override = _soil_mat
		soil_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		body.add_child(soil_mi)
	if not _is_town and (bed_pid == "pit_avenue_tavern" or bed_pid == "pit_avenue_guard"):
		var ay := float(top[0][1]) - 0.001
		if bed_pid == "pit_avenue_tavern":
			pit_apron_quads.append({
				"y": ay,
				"pts": [
					Vector2(-9.534, 29.475),
					Vector2(-7.289, 24.432),
					Vector2(-5.700, 25.140),
					Vector2(-7.945, 30.183),
				],
			})
		else:
			pit_apron_quads.append({
				"y": ay,
				"pts": [
					Vector2(-15.616, 43.132),
					Vector2(-14.233, 40.026),
					Vector2(-12.461, 40.815),
					Vector2(-13.844, 43.921),
				],
			})
	_populate_bed_shrubs(body, solid, tree_positions, town_batches)

func _populate_bed_shrubs(body: StaticBody3D, solid: Dictionary, tree_positions: Array[Vector2], town_batches: Dictionary = {}) -> void:
	var top: Array = solid.get("top", [])
	if top.size() != 4:
		return
	var bed_pid := str(solid.get("plan_id", ""))
	var bed_shift := _bed_shift_for(bed_pid)
	var p0 := Vector2(float(top[0][0]) + bed_shift.x, float(top[0][2]) + bed_shift.y)
	var p1 := Vector2(float(top[1][0]) + bed_shift.x, float(top[1][2]) + bed_shift.y)
	var p2 := Vector2(float(top[2][0]) + bed_shift.x, float(top[2][2]) + bed_shift.y)
	var p3 := Vector2(float(top[3][0]) + bed_shift.x, float(top[3][2]) + bed_shift.y)
	var len_a := p0.distance_to(p1)
	var len_b := p1.distance_to(p2)
	var top_y := float(top[0][1])
	var batch_mode := _is_town and not town_batches.is_empty()
	var vis: Node3D = null
	if not batch_mode:
		vis = Node3D.new()
		vis.name = "bed_shrubs"
		body.add_child(vis)

	var is_large_bed := maxf(len_a, len_b) >= 4.5
	var has_bench := is_large_bed and minf(len_a, len_b) >= 2.0
	var q_bench := p0.lerp(p1, 0.50).lerp(p3.lerp(p2, 0.50), 0.30)
	var long_dir := (p1 - p0).normalized() if len_a >= len_b else (p2 - p1).normalized()
	var out_dir := Vector2(-long_dir.y, long_dir.x)
	if out_dir.x > 0.0:
		out_dir = -out_dir
	var bench_half_w := 2.2 * 0.5 + 0.68
	var bench_half_d := 1.15 * 0.5 + 0.90

	var cluster_anchors: Array = [
		[0.14, 0.26], [0.19, 0.42], [0.16, 0.72],
		[0.36, 0.74], [0.64, 0.72],
		[0.84, 0.28], [0.81, 0.52], [0.86, 0.74],
	] if is_large_bed else [
		[0.24, 0.28], [0.34, 0.68], [0.74, 0.30], [0.78, 0.66],
	]
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(str(solid.get("id", "bed")))
	var buckets: Array = town_batches["bed_bush_buckets"] as Array if batch_mode else []
	if not batch_mode:
		for _i in range(_bush_meshes.size()):
			buckets.append([])
	var placed_xz: Array[Vector2] = []
	var idx := 0
	for anc in cluster_anchors:
		var u_base := float(anc[0])
		var v_base := float(anc[1])
		var pair_count := 2 if is_large_bed else 1
		for pi in range(pair_count):
			var uj := clampf(u_base + (rng.randf() - 0.5) * (0.07 if pi == 1 else 0.03), 0.11, 0.89)
			var vj := clampf(v_base + (rng.randf() - 0.5) * (0.12 if pi == 1 else 0.05), 0.20, 0.80)
			var q0 := p0.lerp(p1, uj)
			var q1 := p3.lerp(p2, uj)
			var q := q0.lerp(q1, vj)
			if has_bench:
				var rel_b := q - q_bench
				var along_b := absf(rel_b.dot(long_dir))
				var perp_b := rel_b.dot(out_dir)
				if along_b < bench_half_w and (absf(perp_b) < bench_half_d or (perp_b < 0.0 and absf(perp_b) < bench_half_d + 1.10)):
					continue
			var near_tree := false
			for tp in tree_positions:
				if q.distance_to(tp) < 0.62:
					near_tree = true
					break
			if near_tree:
				continue
			var near_shrub := false
			for sp in placed_xz:
				if q.distance_to(sp) < (0.42 if pi == 1 else 0.58):
					near_shrub = true
					break
			if near_shrub:
				continue
			if not _bush_meshes.is_empty():
				var bi := (idx % _bush_meshes.size()) if is_large_bed else (idx % mini(2, _bush_meshes.size()))
				if has_bench and bi != 0 and (q - q_bench).length() < 2.25:
					bi = 0
				var sc := (0.40 + rng.randf() * 0.28) if pi == 1 else ((0.50 + rng.randf() * 0.34) if is_large_bed else (0.44 + rng.randf() * 0.24))
				var h_mul := (0.64 + rng.randf() * 0.26) if pi == 1 else (0.76 + rng.randf() * 0.30)
				var sx_mul := 0.82 + rng.randf() * 0.24
				var sz_mul := 0.80 + rng.randf() * 0.24
				var yaw := rng.randf() * TAU
				var pos := Vector3(q.x, top_y - 0.16, q.y)
				var scl := Vector3(sc * sx_mul, sc * h_mul, sc * sz_mul)
				(buckets[bi] as Array).append(Transform3D(Basis(Vector3.UP, yaw).scaled(scl), pos))
				placed_xz.append(q)
			idx += 1
	if not batch_mode:
		for bi in range(_bush_meshes.size()):
			var arr: Array = buckets[bi]
			if arr.is_empty():
				continue
			vis.add_child(_make_multimesh(_bush_meshes[bi], arr, "BedBushLeaf_%d" % bi, false))

	if has_bench:
		var yaw := atan2(out_dir.x, out_dir.y)
		if batch_mode:
			(town_batches["bed_pad_boxes"] as Array[Dictionary]).append({
				"size": Vector3(2.2, 0.05, 1.15),
				"tf": Transform3D(Basis(Vector3.UP, yaw), Vector3(q_bench.x, top_y + 0.005, q_bench.y)),
			})
			(town_batches["bed_bench_xfs"] as Array[Transform3D]).append(
				Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(0.84, 0.84, 0.84)), Vector3(q_bench.x, top_y + 0.03, q_bench.y))
			)
		else:
			var bench_scene := _load_scene(str(_kit.props.bench))
			var pad := _make_box_mi(Vector3(2.2, 0.05, 1.15), _plaza_mat, 0.58)
			pad.position = Vector3(q_bench.x, top_y + 0.005, q_bench.y)
			pad.rotation.y = yaw
			pad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			vis.add_child(pad)
			var b_inst: Node3D = bench_scene.instantiate()
			b_inst.position = Vector3(q_bench.x, top_y + 0.03, q_bench.y)
			b_inst.rotation.y = yaw
			b_inst.scale = Vector3(0.84, 0.84, 0.84)
			_apply_house_materials(b_inst, true)
			vis.add_child(b_inst)

func _make_tree_archetype_node(arch: String, sc: float, yaw: float, cast_shadows: bool) -> Node3D:
	var n := Node3D.new()
	n.rotation.y = yaw
	n.scale = Vector3(sc, sc, sc)
	if _is_town and not _hero_tree_meshes.is_empty():
		var pal := "Blossom" if arch == "Blossom" else ("ApricotGolden" if (arch == "ApricotGolden" or arch == "BirchSlender") else "Emerald")
		var hmi := MeshInstance3D.new()
		hmi.mesh = _hero_tree_meshes.get(pal, _hero_tree_meshes.values()[0]) as Mesh
		hmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		n.add_child(hmi)
		return n
	var trunk_key := arch + "_Trunk"
	var core_key := arch + "_Core"
	var leaves_key := arch + "_LeafCards"
	if _tree_meshes.has(trunk_key):
		var tmi := MeshInstance3D.new()
		tmi.mesh = _tree_meshes[trunk_key] as Mesh
		tmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		n.add_child(tmi)
	if _tree_meshes.has(core_key):
		var kmi := MeshInstance3D.new()
		kmi.mesh = _tree_meshes[core_key] as Mesh
		kmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		n.add_child(kmi)
	if _tree_meshes.has(leaves_key):
		var cmi := MeshInstance3D.new()
		cmi.mesh = _tree_meshes[leaves_key] as Mesh
		cmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if _is_town else (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
		n.add_child(cmi)
	return n

func _skin_tree(body: StaticBody3D, solid: Dictionary) -> void:
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi != null:
		mi.visible = false
	var top: Array = solid.get("top", [])
	if top.is_empty():
		return
	var c := _poly_center_xz(top)
	var y_top := float(top[0][1])
	var ground_y := y_top - 5.0
	var plan_id := str(solid.get("plan_id", ""))
	var arch_order: Array[String] = ["Emerald", "BirchSlender", "ApricotGolden", "CypressSpire"]
	var arch := arch_order[_tree_index % arch_order.size()]
	var corridor_yaw := deg_to_rad(23.0)
	var sc := float(_kit.tree_scales.get(arch, 0.98)) * 0.78
	var yaw := float(_tree_index) * 1.47 + 0.35
	var offset_xz := Vector2.ZERO
	var tree_shifts: Dictionary = _kit.get("tree_shifts", {})
	if tree_shifts.has(plan_id):
		var sh: Array = tree_shifts[plan_id]
		offset_xz = Vector2(float(sh[0]), float(sh[1]))
	if _is_town:
		var tree_ov: Dictionary = _kit.get("tree_overrides", {})
		if tree_ov.has(plan_id):
			arch = str(tree_ov[plan_id])
		elif plan_id.contains("sakura") or plan_id.begins_with("tree_5"):
			arch = "Blossom"
		elif plan_id.begins_with("tree_2") or plan_id.begins_with("tree_3"):
			arch = "ApricotGolden" if plan_id == "tree_2" else "BirchSlender"
		elif plan_id == "tree_1_b" or plan_id == "tree_4_a":
			arch = "Blossom" if plan_id == "tree_4_a" else "BirchSlender"
		sc = float(_kit.tree_scales.get(arch, 0.98)) * 0.74
	else:
		if plan_id == "tree_avenue_guard":
			arch = "Emerald"
			sc = 0.68
			yaw = corridor_yaw
			offset_xz = Vector2(-0.46, -1.25)
		elif plan_id == "tree_avenue_tavern":
			arch = "Blossom"
			sc = 0.66
			yaw = corridor_yaw + PI
			offset_xz = Vector2(-1.58, 0.75)
		elif plan_id == "tree_guild_south":
			arch = "BirchSlender"
			sc = 0.76
			yaw = corridor_yaw + 0.12
		elif plan_id == "tree_guild_north":
			arch = "ApricotGolden"
			sc = 0.74
			yaw = corridor_yaw + PI - 0.10
	var vis := Node3D.new()
	vis.name = "finish_visual"
	body.add_child(vis)
	var tree_node := _make_tree_archetype_node(arch, sc, yaw, true)
	tree_node.position = Vector3(c.x + offset_xz.x, ground_y - 0.14, c.y + offset_xz.y)
	vis.add_child(tree_node)
	_tree_index += 1

func _choose_house(plan_id: String, w: float, h: float, d: float) -> Dictionary:
	var overrides: Dictionary = _kit.get("house_overrides", {})
	var catalog: Array = _kit.get("house_catalog", [])
	if overrides.has(plan_id):
		var ov = overrides[plan_id]
		var want_id := str(ov.get("archetype", "")) if ov is Dictionary else str(ov)
		var district := str(ov.get("district", "")) if ov is Dictionary else ""
		for item in catalog:
			if str(item.id) == want_id:
				var out: Dictionary = (item as Dictionary).duplicate()
				out["district"] = district
				return out
	var best: Dictionary = catalog[0]
	var best_err := INF
	for item in catalog:
		var sz: Array = item.size
		var err := absf(float(sz[0]) - w) + absf(float(sz[1]) - h) * 0.7 + absf(float(sz[2]) - d)
		if err < best_err:
			best_err = err
			best = item
	return best.duplicate()

func _house_material_map() -> Dictionary:
	return {
		"mat_house_trim_atlas": _mats["house_trim_atlas"],
		"mat_plaster": _mats["plaster"],
		"mat_stone_plinth": _mats["stone_plinth"],
		"mat_ashlar": _ashlar_mat,
		"mat_stone_coping": _mats["stone_coping"],
		"mat_oak_timber": _mats["oak_timber"],
		"mat_roof_terracotta": _mats["roof_terracotta"],
		"mat_roof_blue": _mats["roof_blue"],
		"mat_window_glow": _mats["window_glow"],
		"mat_wrought_iron": _mats["wrought_iron"],
		"mat_brass": _mats["brass"],
	}

func _bind_mesh_house_materials(mesh: Mesh) -> void:
	var map := _house_material_map()
	for si in range(mesh.get_surface_count()):
		var sm := mesh.surface_get_material(si)
		if sm != null and map.has(sm.resource_name):
			mesh.surface_set_material(si, map[sm.resource_name] as Material)

func _get_shadow_proxy_mesh(src_mesh: Mesh) -> Mesh:
	var key := src_mesh.get_rid().get_id()
	if _house_shadow_cache.has(key):
		return _house_shadow_cache[key] as Mesh
	var faces := src_mesh.get_faces()
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(0, faces.size(), 3):
		st.add_vertex(faces[i])
		st.add_vertex(faces[i + 1])
		st.add_vertex(faces[i + 2])
	var proxy := st.commit()
	_house_shadow_cache[key] = proxy
	return proxy

func _find_first_mesh_instance(root_n: Node) -> MeshInstance3D:
	var stack: Array[Node] = [root_n]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D and (cur as MeshInstance3D).mesh != null:
			return cur as MeshInstance3D
		for ch in cur.get_children():
			stack.append(ch)
	return null

func _extract_hero_albedo_texture(sm: Material, fallback_scene_path := "") -> Texture2D:
	var tex: Texture2D = null
	if sm is BaseMaterial3D:
		tex = (sm as BaseMaterial3D).albedo_texture
	if tex == null and fallback_scene_path.ends_with(".glb"):
		var fb_path := fallback_scene_path.replace(".glb", "_albedo.png")
		if ResourceLoader.exists(fb_path):
			tex = load(fb_path) as Texture2D
	return tex

func _get_hero_fade_material(
	tex: Texture2D,
	roughness := 0.84,
	specular := 0.16,
	saturation := 0.88,
	albedo_tint := Color.WHITE,
	shadow_tint := Color(0.50, 0.55, 0.76, 1.0),
	wrap_amount := 0.24
) -> ShaderMaterial:
	var key := "hero_fade_" + str(tex.get_rid().get_id() if tex != null else 0)
	if _house_mat_cache.has(key):
		return _house_mat_cache[key] as ShaderMaterial
	var smat := ShaderMaterial.new()
	smat.shader = _house_fade_shader
	if tex != null:
		smat.set_shader_parameter("albedo_texture", tex)
	smat.set_shader_parameter("roughness_val", roughness)
	smat.set_shader_parameter("specular_val", specular)
	smat.set_shader_parameter("albedo_saturation", saturation)
	smat.set_shader_parameter("albedo_tint", albedo_tint)
	smat.set_shader_parameter("shadow_tint", shadow_tint)
	smat.set_shader_parameter("wrap_amount", wrap_amount)
	_house_mat_cache[key] = smat
	return smat

func _apply_house_materials(node: Node, cast_shadows: bool, proxy_xf: Variant = null, plaster_tint := Color.WHITE, roof_tint := Color.WHITE, fallback_scene_path := "") -> void:
	var map := _house_material_map()
	var children := node.get_children()
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var scount := mi.mesh.get_surface_count()
			for si in range(scount):
				var sm := mi.mesh.surface_get_material(si)
				if sm != null and map.has(sm.resource_name):
					mi.set_surface_override_material(si, map[sm.resource_name] as Material)
				elif _is_town and _house_fade_shader != null:
					var hero_tex := _extract_hero_albedo_texture(sm, fallback_scene_path)
					if hero_tex != null:
						mi.set_surface_override_material(si, _get_hero_fade_material(hero_tex))
			mi.set_instance_shader_parameter("district_plaster_tint", plaster_tint)
			mi.set_instance_shader_parameter("district_roof_tint", roof_tint)
			if cast_shadows and scount > 2 and proxy_xf != null and _shadow_proxy_root != null:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				var smi := MeshInstance3D.new()
				smi.name = mi.name + "_ShadowProxy"
				smi.mesh = _get_shadow_proxy_mesh(mi.mesh)
				smi.transform = (proxy_xf as Transform3D) * mi.transform
				smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
				_shadow_proxy_root.add_child(smi)
			else:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in children:
		_apply_house_materials(ch, cast_shadows, proxy_xf, plaster_tint, roof_tint, fallback_scene_path)

func _district_tints(district: String) -> Array[Color]:
	var neutral := Color(1.0, 1.0, 1.0, 1.0)
	if not _is_town or district == "":
		return [neutral, neutral]
	var pals: Dictionary = _kit.get("district_palettes", {})
	if not pals.has(district):
		return [neutral, neutral]
	var pal: Dictionary = pals[district]
	var pa: Array = pal.get("plaster", [1.0, 1.0, 1.0, 1.0])
	var ra: Array = pal.get("roof", [1.0, 1.0, 1.0, 1.0])
	var p_col := Color(float(pa[0]), float(pa[1]), float(pa[2]), float(pa[3]) if pa.size() > 3 else 1.0)
	var r_col := Color(float(ra[0]), float(ra[1]), float(ra[2]), float(ra[3]) if ra.size() > 3 else 1.0)
	return [p_col, r_col]

func _skin_building(body: StaticBody3D, plan_id: String, solid: Dictionary, door: Dictionary, baked: Dictionary, bush_xfs: Array[Transform3D], rock_xfs: Array[Transform3D], lot_infill_boxes: Array[Dictionary], lot_plinth_cap_boxes: Array[Dictionary] = [], avoid_masks: Array[Dictionary] = []) -> void:
	body.set_meta("finish_role", "building")
	var mi := body.get_node_or_null("mesh") as MeshInstance3D
	if mi != null:
		mi.visible = false
	var top: Array = solid.get("top", [])
	if top.size() < 4:
		return
	var door_top: Array = door.get("top", [])
	if door_top.is_empty():
		return
	var c := _poly_center_xz(top)
	var dc := _poly_center_xz(door_top)
	var best_edge := 0
	var best_dist := INF
	for i in range(top.size()):
		var a := Vector2(float(top[i][0]), float(top[i][2]))
		var b := Vector2(float(top[(i + 1) % top.size()][0]), float(top[(i + 1) % top.size()][2]))
		var m := (a + b) * 0.5
		var dist := m.distance_to(dc)
		if dist < best_dist:
			best_dist = dist
			best_edge = i
	var ea := Vector2(float(top[best_edge][0]), float(top[best_edge][2]))
	var eb := Vector2(float(top[(best_edge + 1) % top.size()][0]), float(top[(best_edge + 1) % top.size()][2]))
	var ec := Vector2(float(top[(best_edge + 2) % top.size()][0]), float(top[(best_edge + 2) % top.size()][2]))
	var w := ea.distance_to(eb)
	var d := eb.distance_to(ec)
	var base_y := float(door.get("bottom_y", 5.2))
	var top_y := float(top[0][1])
	var h := maxf(top_y - base_y, 4.0)
	var edge_mid := (ea + eb) * 0.5
	var door_n2 := (edge_mid - c).normalized()
	var basis_z := Vector3(-door_n2.x, 0.0, -door_n2.y).normalized()
	var basis_x := Vector3.UP.cross(basis_z).normalized()
	var house := _choose_house(plan_id, w, h, d)
	var sz: Array = house.size
	var raw_sx := w / maxf(float(sz[0]), 0.1)
	var raw_sy := h / maxf(float(sz[1]), 0.1)
	var raw_sz := d / maxf(float(sz[2]), 0.1)
	var min_xz := minf(raw_sx, raw_sz)
	var sx := minf(raw_sx, min_xz * 1.14)
	var sz_s := minf(raw_sz, min_xz * 1.14)
	var sy := clampf(raw_sy, min_xz * 0.92, min_xz * 1.14)
	var vis := Node3D.new()
	vis.name = "finish_visual"
	body.add_child(vis)
	var inst: Node3D = _load_scene(str(house.scene)).instantiate()
	var b := Basis(basis_x * sx, Vector3.UP * sy, basis_z * sz_s)
	var h_xf := Transform3D(b, Vector3(c.x, base_y, c.y))
	inst.transform = h_xf
	var cast_sh := true
	if _is_town and str(house.get("id", "")).begins_with("house_1f") and c.length() > 45.0:
		cast_sh = false
	var tints := _district_tints(str(house.get("district", "")))
	_apply_house_materials(inst, cast_sh, h_xf, tints[0], tints[1], str(house.scene))
	vis.add_child(inst)

	var lot_w := maxf(float(sz[0]) * sx - 0.08, 1.0)
	var lot_d := maxf(float(sz[2]) * sz_s - 0.08, 1.0)
	var min_ground_y := base_y
	for gx_o: float in [-0.54, 0.0, 0.54]:
		for gz_o: float in [-0.54, 0.0, 0.54]:
			var gp := Vector3(c.x, base_y, c.y) + basis_x * (lot_w * gx_o) + basis_z * (lot_d * gz_o)
			var gbg = _sample_baked_ground_y(baked, gp.x, gp.z)
			var gy := float(gbg) if gbg != null else (TownBackdrop.valley_height(gp.x, gp.z, _kit, _baked) if _is_town else _valley_height(gp.x, gp.z))
			min_ground_y = minf(min_ground_y, gy)
	var skirt_top_y := base_y - 0.10
	var skirt_bot_y := minf(base_y - 1.60, min_ground_y - 1.80)
	var skirt_h := maxf(skirt_top_y - skirt_bot_y, 1.50)
	var exposed_drop := base_y - min_ground_y
	var lot_basis := Basis(basis_x, Vector3.UP, basis_z)
	lot_infill_boxes.append({
		"size": Vector3(lot_w, skirt_h, lot_d),
		"tf": Transform3D(lot_basis, Vector3(c.x, skirt_top_y - skirt_h * 0.5, c.y)),
	})
	if skirt_h > 1.8:
		lot_plinth_cap_boxes.append({
			"size": Vector3(lot_w + 0.34, 0.18, lot_d + 0.34),
			"tf": Transform3D(lot_basis, Vector3(c.x, skirt_top_y - 0.01, c.y)),
		})
		if exposed_drop > 1.35:
			var tier_pad_x := 0.54 if _is_clear_of_masks(Vector2(c.x + basis_x.x * (lot_w * 0.5 + 0.35), c.y + basis_x.z * (lot_w * 0.5 + 0.35)), avoid_masks, 0.18) and _is_clear_of_masks(Vector2(c.x - basis_x.x * (lot_w * 0.5 + 0.35), c.y - basis_x.z * (lot_w * 0.5 + 0.35)), avoid_masks, 0.18) else 0.0
			var tier_pad_z := 0.54 if _is_clear_of_masks(Vector2(c.x + basis_z.x * (lot_d * 0.5 + 0.55), c.y + basis_z.z * (lot_d * 0.5 + 0.55)), avoid_masks, 0.18) else 0.0
			if tier_pad_x > 0.0 or tier_pad_z > 0.0:
				var tier_top_y := min_ground_y + exposed_drop * 0.44
				var tier_h := maxf(tier_top_y - skirt_bot_y, 1.2)
				var tier_shift := basis_z * (tier_pad_z * 0.5)
				lot_infill_boxes.append({
					"size": Vector3(lot_w + tier_pad_x, tier_h, lot_d + tier_pad_z),
					"tf": Transform3D(lot_basis, Vector3(c.x, tier_top_y - tier_h * 0.5, c.y) + tier_shift),
				})
				lot_plinth_cap_boxes.append({
					"size": Vector3(lot_w + tier_pad_x + 0.24, 0.16, lot_d + tier_pad_z + 0.24),
					"tf": Transform3D(lot_basis, Vector3(c.x, tier_top_y - 0.02, c.y) + tier_shift),
				})
		if exposed_drop > 0.60:
			var perim_samples: Array[Dictionary] = []
			var back_n := maxi(int(roundf(lot_w / 1.15)), 2)
			for bi in range(back_n):
				var t_u := (float(bi) + 0.5) / float(back_n) - 0.5
				var u_off := t_u * (lot_w + 0.40)
				var out_z := lot_d * 0.5 + 0.72 + (0.14 if (bi % 2 == 1) else 0.0)
				perim_samples.append({"pt": Vector3(c.x, base_y, c.y) + basis_x * u_off + basis_z * out_z, "yaw": float(bi) * 1.4})
			for side_x: float in [-1.0, 1.0]:
				var side_n := maxi(int(roundf(lot_d / 1.45)), 2)
				for si in range(side_n):
					var t_v := (float(si) + 0.5) / float(side_n) - 0.5
					if t_v < -0.22:
						continue
					var v_off := t_v * (lot_d + 0.20)
					var out_x := side_x * (lot_w * 0.5 + 0.72 + (0.12 if (si % 2 == 1) else 0.0))
					perim_samples.append({"pt": Vector3(c.x, base_y, c.y) + basis_x * out_x + basis_z * v_off, "yaw": side_x * 1.1 + float(si) * 0.9})
			for psi in range(perim_samples.size()):
				var pspec: Dictionary = perim_samples[psi]
				var wpt: Vector3 = pspec.pt as Vector3
				var p2 := Vector2(wpt.x, wpt.z)
				if not _is_clear_of_masks(p2, avoid_masks, 0.45):
					continue
				var gbg = _sample_ground_y_precise(baked, wpt.x, wpt.z)
				var gy := float(gbg) if gbg != null else (TownBackdrop.valley_height(wpt.x, wpt.z, _kit, _baked) if _is_town else _valley_height(wpt.x, wpt.z))
				if gy >= base_y - 0.12:
					continue
				var pyaw := float(pspec.yaw)
				var b_sc := 0.68 + 0.18 * float(psi % 3)
				bush_xfs.append(Transform3D(Basis(Vector3.UP, pyaw).scaled(Vector3(b_sc, b_sc * 0.84, b_sc)), Vector3(wpt.x, gy - 0.12, wpt.z)))
				if psi % 2 == 0:
					var r_sc := 0.055 + 0.016 * float(psi % 3)
					var r_off := Vector2(cos(pyaw + 0.7), sin(pyaw + 0.7)) * 0.34
					var r2 := p2 + r_off
					if _is_clear_of_masks(r2, avoid_masks, 0.55):
						var rbg = _sample_ground_y_precise(baked, r2.x, r2.y)
						var rgy := float(rbg) if rbg != null else gy
						rock_xfs.append(Transform3D(Basis(Vector3.UP, pyaw + 0.8).scaled(Vector3(r_sc * 1.15, r_sc * 0.85, r_sc)), Vector3(r2.x, rgy - 0.14, r2.y)))

	for side_x: float in [-1.0, 1.0]:
		var back_pt := Vector3(c.x, base_y, c.y) + basis_x * (side_x * (lot_w * 0.5 + 0.58)) + basis_z * (lot_d * 0.5 + 0.56)
		if _is_clear_of_masks(Vector2(back_pt.x, back_pt.z), avoid_masks, 0.45):
			var bg_back = _sample_ground_y_precise(baked, back_pt.x, back_pt.z)
			var ty_back := float(bg_back) if bg_back != null else (TownBackdrop.valley_height(back_pt.x, back_pt.z, _kit, _baked) if _is_town else _valley_height(back_pt.x, back_pt.z))
			if ty_back >= base_y - 0.8:
				var b_sc := 0.70 + (0.12 if side_x > 0.0 else 0.0)
				var b_pos := Vector3(back_pt.x, minf(base_y, ty_back) - 0.12, back_pt.z)
				bush_xfs.append(Transform3D(Basis(Vector3.UP, side_x * 1.1).scaled(Vector3(b_sc, b_sc * 0.86, b_sc)), b_pos))
		var side_pt := Vector3(c.x, base_y, c.y) + basis_x * (side_x * (lot_w * 0.5 + 0.60)) + basis_z * 0.45
		if _is_clear_of_masks(Vector2(side_pt.x, side_pt.z), avoid_masks, 0.45):
			var bg_side = _sample_ground_y_precise(baked, side_pt.x, side_pt.z)
			var ty_side := float(bg_side) if bg_side != null else (TownBackdrop.valley_height(side_pt.x, side_pt.z, _kit, _baked) if _is_town else _valley_height(side_pt.x, side_pt.z))
			if ty_side >= base_y - 0.8:
				var s_pos := Vector3(side_pt.x, minf(base_y, ty_side) - 0.12, side_pt.z)
				bush_xfs.append(Transform3D(Basis(Vector3.UP, side_x * 2.2).scaled(Vector3(0.68, 0.62, 0.68)), s_pos))
	var rock_pos := Vector3(c.x, base_y - 0.25, c.y) + basis_z * (lot_d * 0.5 + 0.72)
	var emit_rock := _is_clear_of_masks(Vector2(rock_pos.x, rock_pos.z), avoid_masks, 0.48)
	if _is_town and emit_rock:
		var bg_r = _sample_baked_ground_y(baked, rock_pos.x, rock_pos.z)
		var rock_out := rock_pos + basis_z * 0.65
		var bg_ro = _sample_baked_ground_y(baked, rock_out.x, rock_out.z)
		emit_rock = bg_r != null and bg_ro != null and float(bg_r) >= base_y - 0.55 and float(bg_ro) >= base_y - 0.75
	if emit_rock:
		rock_xfs.append(Transform3D(Basis(Vector3.UP, c.x * 0.5).scaled(Vector3(0.065, 0.048, 0.058)), rock_pos))

func _apply_town_clutter_range(gi: GeometryInstance3D, range_end := 95.0) -> void:
	if _is_town and gi != null:
		gi.visibility_range_end = range_end
		gi.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_DISABLED

func _collect_walk_border_edges(baked: Dictionary, masks: Array[Dictionary], min_len: float, mid_clear: float) -> Array[Dictionary]:
	var edges: Array[Dictionary] = []
	for s in baked.get("solids", []):
		if str(s.get("kind", "")) != "walk" or _bridge_ids.has(str(s.get("plan_id", ""))):
			continue
		var top: Array = s.get("top", [])
		if top.size() < 3:
			continue
		var wy := float(top[0][1])
		for ei in range(top.size()):
			var pa: Array = top[ei] as Array
			var pb: Array = top[(ei + 1) % top.size()] as Array
			var a2 := Vector2(float(pa[0]), float(pa[2]))
			var b2 := Vector2(float(pb[0]), float(pb[2]))
			var seg := b2 - a2
			var slen := seg.length()
			if slen < min_len:
				continue
			var dir2 := seg / slen
			var perp := Vector2(-dir2.y, dir2.x)
			var mid := (a2 + b2) * 0.5
			var out_n := perp if _is_clear_of_masks(mid + perp * 0.65, masks, mid_clear) else (-perp if _is_clear_of_masks(mid - perp * 0.65, masks, mid_clear) else Vector2.ZERO)
			if out_n != Vector2.ZERO:
				edges.append({"a2": a2, "b2": b2, "dir2": dir2, "out_n": out_n, "slen": slen, "wy": wy})
	return edges

func _spawn_walk_border_dressing(baked: Dictionary, avoid_masks: Array[Dictionary], bush_xfs: Array[Transform3D], rock_xfs: Array[Transform3D]) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 20261202
	for ed in _collect_walk_border_edges(baked, avoid_masks, 0.9, 0.35):
		var a2: Vector2 = ed.a2 as Vector2
		var b2: Vector2 = ed.b2 as Vector2
		var dir2: Vector2 = ed.dir2 as Vector2
		var out_n: Vector2 = ed.out_n as Vector2
		var slen := float(ed.slen)
		var wy := float(ed.wy)
		var n_steps := maxi(int(floorf(slen / 1.65)), 1)
		for si in range(n_steps):
			var frac := (float(si) + rng.randf_range(0.25, 0.75)) / float(n_steps)
			var lat := rng.randf_range(0.52, 0.82)
			var pt := a2.lerp(b2, frac) + out_n * lat
			if not _is_clear_of_masks(pt, avoid_masks, 0.48):
				continue
			var gbg = _sample_ground_y_precise(baked, pt.x, pt.y)
			if gbg == null:
				continue
			var gy := float(gbg)
			if absf(gy - wy) > 0.42:
				continue
			var gx_p = _sample_ground_y_precise(baked, pt.x + 0.6, pt.y)
			var gx_m = _sample_ground_y_precise(baked, pt.x - 0.6, pt.y)
			var gz_p = _sample_ground_y_precise(baked, pt.x, pt.y + 0.6)
			var gz_m = _sample_ground_y_precise(baked, pt.x, pt.y - 0.6)
			if gx_p != null and gx_m != null and gz_p != null and gz_m != null:
				var slp_x := (float(gx_p) - float(gx_m)) / 1.2
				var slp_z := (float(gz_p) - float(gz_m)) / 1.2
				if slp_x * slp_x + slp_z * slp_z > 0.34:
					continue
			if rng.randf() < 0.44:
				var r_sc := rng.randf_range(0.022, 0.036)
				rock_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(r_sc * 1.15, r_sc * 0.75, r_sc)), Vector3(pt.x, gy - 0.035, pt.y)))
				if rng.randf() < 0.55:
					var pt2 := pt + dir2 * rng.randf_range(-0.34, 0.34) + out_n * rng.randf_range(-0.08, 0.14)
					if _is_clear_of_masks(pt2, avoid_masks, 0.46):
						var g2 = _sample_ground_y_precise(baked, pt2.x, pt2.y)
						if g2 != null and absf(float(g2) - wy) <= 0.45:
							var r2 := r_sc * rng.randf_range(0.65, 0.85)
							rock_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(r2 * 1.1, r2 * 0.72, r2)), Vector3(pt2.x, float(g2) - 0.032, pt2.y)))
			elif rng.randf() < 0.32 and _is_clear_of_masks(pt, avoid_masks, 0.56):
				var b_sc := rng.randf_range(0.36, 0.50)
				bush_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(b_sc, b_sc * 0.76, b_sc)), Vector3(pt.x, gy - 0.08, pt.y)))

func _spawn_foundation_dressing(bush_xfs: Array[Transform3D], rock_xfs: Array[Transform3D]) -> void:
	var root_n := Node3D.new()
	root_n.name = "FoundationDressing"
	add_child(root_n)
	if not _bush_meshes.is_empty() and not bush_xfs.is_empty():
		var buckets: Array = []
		for _i in range(_bush_meshes.size()):
			buckets.append([])
		for i in range(bush_xfs.size()):
			(buckets[i % _bush_meshes.size()] as Array).append(bush_xfs[i])
		for bi in range(_bush_meshes.size()):
			var arr: Array = buckets[bi]
			if arr.is_empty():
				continue
			if bi < _bush_core_meshes.size() and _bush_core_meshes[bi] != null:
				var cmmi := _make_multimesh(_bush_core_meshes[bi], arr, "FoundBushCore_%d" % bi, false)
				_apply_town_clutter_range(cmmi, 95.0)
				root_n.add_child(cmmi)
			var bmmi := _make_multimesh(_bush_meshes[bi], arr, "FoundBush_%d" % bi, false)
			_apply_town_clutter_range(bmmi, 95.0)
			root_n.add_child(bmmi)
	if _cliff_mesh_a != null and not rock_xfs.is_empty():
		var rmmi := _make_multimesh(_cliff_mesh_a, rock_xfs, "FoundRocks", false)
		_apply_town_clutter_range(rmmi, 95.0)
		root_n.add_child(rmmi)

func _spawn_batched_prop_scene(parent: Node3D, scene_path: String, xfs: Array[Transform3D], mat_map: Dictionary, prefix: String, cast_shadows: bool, no_shadow_substr := "", vis_range_end := 0.0, albedo_tint := Color(1.0, 1.0, 1.0, 1.0)) -> void:
	if scene_path == "" or xfs.is_empty():
		return
	var tmp: Node = _load_scene(scene_path).instantiate()
	var stack: Array[Node] = [tmp]
	var mi_idx := 0
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var m := mi.mesh.duplicate() as Mesh
				for si in range(m.get_surface_count()):
					var sm := m.surface_get_material(si)
					if sm != null and mat_map.has(sm.resource_name):
						m.surface_set_material(si, mat_map[sm.resource_name] as Material)
					elif sm is StandardMaterial3D and albedo_tint != Color(1.0, 1.0, 1.0, 1.0):
						var dup_sm := (sm as StandardMaterial3D).duplicate() as StandardMaterial3D
						dup_sm.albedo_color = dup_sm.albedo_color * albedo_tint
						m.surface_set_material(si, dup_sm)
				var do_shadow := cast_shadows and (no_shadow_substr == "" or not mi.name.to_lower().contains(no_shadow_substr))
				var mmi := _make_multimesh(m, xfs, "%s_%d" % [prefix, mi_idx], do_shadow)
				if vis_range_end > 0.0:
					_apply_town_clutter_range(mmi, vis_range_end)
				parent.add_child(mmi)
				mi_idx += 1
		for ch in cur.get_children():
			stack.append(ch)
	tmp.free()

func _spec_to_xf(spec: Dictionary) -> Transform3D:
	var p: Array = spec.get("pos", [0.0, 0.0, 0.0])
	var pos := Vector3(float(p[0]), float(p[1]), float(p[2]))
	var yaw := deg_to_rad(float(spec.get("yaw_deg", 0.0)))
	var sc := float(spec.get("scale", 1.0))
	return Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(sc, sc, sc)), pos)

func _spawn_urban_dressing(baked: Dictionary, town_batches: Dictionary = {}) -> void:
	var props: Dictionary = _kit.get("props", {})
	var root_n := Node3D.new()
	root_n.name = "UrbanDressing"
	add_child(root_n)

	var planter_map := {
		"mat_ashlar": _ashlar_mat,
		"mat_oak_timber": _mats["oak_timber"],
		"mat_wrought_iron": _mats["wrought_iron"],
		"mat_canopy_core_emerald": _core_emerald_mat,
		"mat_foliage_emerald": _tree_emerald_mat,
		"mat_hydrangea_purple": _tree_cream_blush_mat,
		"mat_hydrangea_pink": _tree_blossom_mat,
	}

	if _is_town:
		var up: Dictionary = _kit.get("urban_props", {})
		var stalls: Array = up.get("stalls", [])
		var benches: Array = up.get("benches", [])
		var planters: Array = up.get("planters", [])
		var lanterns: Array = up.get("lanterns", [])
		var banners: Array = up.get("banners", [])

		var red_stall_xfs: Array[Transform3D] = []
		var blue_stall_xfs: Array[Transform3D] = []
		for st_spec in stalls:
			if str(st_spec.get("kind", "")) == "market_stall_blue":
				blue_stall_xfs.append(_spec_to_xf(st_spec))
			else:
				red_stall_xfs.append(_spec_to_xf(st_spec))
		_spawn_batched_prop_scene(root_n, str(props.get("market_stall", "")), red_stall_xfs, {}, "MarketStallRedMM", true)
		_spawn_batched_prop_scene(root_n, str(props.get("market_stall_blue", "")), blue_stall_xfs, {}, "MarketStallBlueMM", true, "", 0.0, Color(1.04, 1.02, 0.94))

		var bench_xfs: Array[Transform3D] = []
		for b_spec in benches:
			bench_xfs.append(_spec_to_xf(b_spec))
		if town_batches.has("bed_bench_xfs"):
			bench_xfs.append_array(town_batches["bed_bench_xfs"] as Array[Transform3D])
		_spawn_batched_prop_scene(root_n, str(props.get("bench", "")), bench_xfs, _house_material_map(), "UrbanBenchMM", true, "", 95.0)

		var planter_xfs: Array[Transform3D] = []
		for p_spec in planters:
			planter_xfs.append(_spec_to_xf(p_spec))
		_spawn_batched_prop_scene(root_n, str(props.get("hydrangea_planter", "")), planter_xfs, planter_map, "UrbanPlanterMM", false, "cards", 95.0)

		var lantern_xfs: Array[Transform3D] = []
		if town_batches.has("lantern_xfs"):
			lantern_xfs.append_array(town_batches["lantern_xfs"] as Array[Transform3D])
		for l_spec in lanterns:
			lantern_xfs.append(_spec_to_xf(l_spec))
		_spawn_batched_prop_scene(root_n, str(props.get("lantern", "")), lantern_xfs, {}, "UrbanLanternMM", false, "", 95.0)

		var banner_xfs: Array[Transform3D] = []
		if town_batches.has("banner_xfs"):
			banner_xfs.append_array(town_batches["banner_xfs"] as Array[Transform3D])
		for bn_spec in banners:
			banner_xfs.append(_spec_to_xf(bn_spec))
		_spawn_batched_prop_scene(root_n, str(props.get("banner", "")), banner_xfs, {}, "UrbanBannerMM", false, "", 115.0, Color(1.0, 0.96, 0.74))

		var blocking_specs: Array = []
		blocking_specs.append_array(stalls)
		blocking_specs.append_array(benches)
		blocking_specs.append_array(lanterns)
		var pc_res: Dictionary = PropColliders.spawn_blocking_prop_colliders(root_n, blocking_specs, baked)
		var pc_violations: Array = pc_res.get("violations", [])
		set_meta("prop_collider_violations", pc_violations)
		if not pc_violations.is_empty():
			push_error("[TownV3Finish] Prop collider clearance violations (%d): %s" % [pc_violations.size(), "; ".join(pc_violations)])
			root_n.set_meta("prop_collider_violations", pc_violations)
		return

	var stall_red := str(props.get("market_stall", ""))
	var stall_blue := str(props.get("market_stall_blue", ""))
	var stall_specs := [
		[stall_red, Vector3(9.6, 5.2, -5.6), atan2(-9.6, 5.6), 0.92],
		[stall_blue, Vector3(9.4, 5.2, 4.8), atan2(-9.4, -4.8), 0.92],
	]
	for sp in stall_specs:
		var pth := str(sp[0])
		if pth == "":
			continue
		var s_inst: Node3D = _load_scene(pth).instantiate()
		s_inst.position = sp[1] as Vector3
		s_inst.rotation.y = float(sp[2])
		var sc := float(sp[3])
		s_inst.scale = Vector3(sc, sc, sc)
		root_n.add_child(s_inst)

	var slice_bench_xfs: Array[Transform3D] = [
		Transform3D(Basis(Vector3.UP, 0.0).scaled(Vector3(0.88, 0.88, 0.88)), Vector3(4.2, 5.2, -10.8)),
		Transform3D(Basis(Vector3.UP, deg_to_rad(118.0)).scaled(Vector3(0.88, 0.88, 0.88)), Vector3(-9.8, 5.2, 4.2)),
	]
	_spawn_batched_prop_scene(root_n, str(props.get("bench", "")), slice_bench_xfs, _house_material_map(), "PlazaBenchMM", true)

	var slice_planter_xfs: Array[Transform3D] = [
		Transform3D(Basis(Vector3.UP, deg_to_rad(-36.0)).scaled(Vector3(1.05, 1.05, 1.05)), Vector3(6.8, 5.2, -9.2)),
		Transform3D(Basis(Vector3.UP, deg_to_rad(-8.0)).scaled(Vector3(1.05, 1.05, 1.05)), Vector3(1.4, 5.2, -11.4)),
		Transform3D(Basis(Vector3.UP, deg_to_rad(-138.0)).scaled(Vector3(1.05, 1.05, 1.05)), Vector3(7.4, 5.2, 8.2)),
		Transform3D(Basis(Vector3.UP, deg_to_rad(82.0)).scaled(Vector3(1.05, 1.05, 1.05)), Vector3(-11.2, 5.2, 1.4)),
	]
	_spawn_batched_prop_scene(root_n, str(props.get("hydrangea_planter", "")), slice_planter_xfs, planter_map, "PlazaPlanterMM", false, "cards")

	var slice_lantern_xfs: Array[Transform3D] = [
		Transform3D(Basis(Vector3.UP, deg_to_rad(-135.0)), Vector3(7.9, 5.2, -7.8)),
		Transform3D(Basis(Vector3.UP, deg_to_rad(-45.0)), Vector3(7.9, 5.2, 7.6)),
		Transform3D(Basis(Vector3.UP, deg_to_rad(45.0)), Vector3(-9.4, 5.2, 12.4)),
	]
	_spawn_batched_prop_scene(root_n, str(props.get("lantern", "")), slice_lantern_xfs, {}, "PlazaLanternMM", false)

func _apply_gate_materials(node: Node, proxy_xf: Variant = null, fallback_scene_path := "") -> void:
	var is_gate_arch := _is_town and fallback_scene_path.contains("gate_arch")
	var map := {
		"mat_house_trim_atlas": _gate_arch_trim_mat if (is_gate_arch and _gate_arch_trim_mat != null) else _mats["house_trim_atlas"],
		"mat_ashlar": _ashlar_mat,
		"mat_stone_coping": _mats["stone_coping"],
		"mat_stone_plinth": _mats["stone_plinth"],
		"mat_plaster": _gate_arch_plaster_mat if (is_gate_arch and _gate_arch_plaster_mat != null) else _mats["plaster"],
		"mat_oak_timber": _mats["oak_timber"],
		"mat_roof_terracotta": _mats["roof_terracotta"],
		"mat_window_glow": _mats["window_glow"],
		"mat_brass": _mats["brass"],
	}
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var scount := mi.mesh.get_surface_count()
			for si in range(scount):
				var sm := mi.mesh.surface_get_material(si)
				if sm != null and map.has(sm.resource_name):
					mi.set_surface_override_material(si, map[sm.resource_name] as Material)
				elif _is_town and _house_fade_shader != null:
					var hero_tex := _extract_hero_albedo_texture(sm, fallback_scene_path)
					if hero_tex != null:
						mi.set_surface_override_material(si, _get_hero_fade_material(hero_tex))
			mi.set_instance_shader_parameter("district_plaster_tint", Color.WHITE)
			mi.set_instance_shader_parameter("district_roof_tint", Color.WHITE)
			if proxy_xf != null and scount > 2 and _shadow_proxy_root != null:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				var smi := MeshInstance3D.new()
				smi.name = mi.name + "_GateShadowProxy"
				smi.mesh = _get_shadow_proxy_mesh(mi.mesh)
				smi.transform = (proxy_xf as Transform3D) * mi.transform
				smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
				_shadow_proxy_root.add_child(smi)
			else:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if proxy_xf != null else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_apply_gate_materials(ch, proxy_xf, fallback_scene_path)

func _oriented_quad_frame(top: Array) -> Dictionary:
	var c := _poly_center_xz(top)
	var p0 := Vector2(float(top[0][0]), float(top[0][2]))
	var p1 := Vector2(float(top[1][0]), float(top[1][2]))
	var p2 := Vector2(float(top[2][0]), float(top[2][2]))
	var l0 := p0.distance_to(p1)
	var l1 := p1.distance_to(p2)
	var ex2 := (p1 - p0).normalized()
	var ez2 := Vector2(-ex2.y, ex2.x)
	var bx := Vector3(ex2.x, 0.0, ex2.y)
	var bz := Vector3(ez2.x, 0.0, ez2.y)
	if bx.cross(Vector3.UP).dot(bz) < 0.0:
		bz = -bz
	var w := l0
	var d := l1
	if d > w:
		var tmp_b := bx
		bx = bz
		bz = -tmp_b
		var tmp_l := w
		w = d
		d = tmp_l
	return {"c": c, "bx": bx, "bz": bz, "w": w, "d": d, "y": float(top[0][1])}

func _get_cleaned_gate_arch_mesh(orig_mesh: Mesh) -> Mesh:
	if _cleaned_gate_arch_mesh != null:
		return _cleaned_gate_arch_mesh
	var am := ArrayMesh.new()
	for si in range(orig_mesh.get_surface_count()):
		var arrays := orig_mesh.surface_get_arrays(si)
		if si == 0 and arrays[Mesh.ARRAY_INDEX] != null:
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
			var kept := PackedInt32Array()
			for ti in range(0, idx.size(), 3):
				var i0 := idx[ti]
				var i1 := idx[ti + 1]
				var i2 := idx[ti + 2]
				var v0 := verts[i0]
				var v1 := verts[i1]
				var v2 := verts[i2]
				var min_ax := minf(absf(v0.x), minf(absf(v1.x), absf(v2.x)))
				var max_ax := maxf(absf(v0.x), maxf(absf(v1.x), absf(v2.x)))
				var min_y := minf(v0.y, minf(v1.y, v2.y))
				var max_y := maxf(v0.y, maxf(v1.y, v2.y))
				var max_az := maxf(absf(v0.z), maxf(absf(v1.z), absf(v2.z)))
				var is_corbel := max_az <= 0.24 and min_y >= -2.16
				var is_door_wing := (min_ax >= 3.74 and max_ax <= 4.07 and max_y <= -0.60 and max_az <= 1.38) and not is_corbel
				if not is_door_wing:
					kept.append(i0)
					kept.append(i1)
					kept.append(i2)
			arrays[Mesh.ARRAY_INDEX] = kept
		am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		am.surface_set_material(si, orig_mesh.surface_get_material(si))
	_cleaned_gate_arch_mesh = am
	return _cleaned_gate_arch_mesh

func _strip_gate_arch_door_wings(node: Node) -> void:
	var stack: Array[Node] = [node]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				mi.mesh = _get_cleaned_gate_arch_mesh(mi.mesh)
		for ch in cur.get_children():
			stack.append(ch)

func _skin_gate_piece(body: StaticBody3D, plan_id: String, solid: Dictionary, gate_bracket_boxes: Array[Dictionary], town_batches: Dictionary = {}) -> void:
	body.set_meta("finish_role", "gate_wall")
	var orig_mi := body.get_node_or_null("mesh") as MeshInstance3D
	if orig_mi != null:
		orig_mi.visible = false
	var top: Array = solid.get("top", [])
	if top.size() != 4:
		return
	var f := _oriented_quad_frame(top)
	var c: Vector2 = f.c
	var bx: Vector3 = f.bx
	var bz: Vector3 = f.bz
	var w: float = f.w
	var d: float = f.d
	var top_y: float = f.y
	var vis := Node3D.new()
	vis.name = "finish_visual"
	body.add_child(vis)
	var cname := str(body.name)
	var is_outer := cname.contains("Outer")
	var gk: Dictionary = _kit.get("gate_kit", {})
	var batch_mode := _is_town and not town_batches.is_empty()

	var anchors: Dictionary = _baked.get("anchors", {})
	var abut: Dictionary = anchors.get(plan_id + ":abutment", {})
	if abut.has("dir"):
		var d_arr: Array = abut["dir"]
		var pass_fwd := Vector3(float(d_arr[0]), 0.0, float(d_arr[1])).normalized()
		if pass_fwd.dot(Vector3(c.x, 0.0, c.y)) < 0.0:
			pass_fwd = -pass_fwd
		if absf(bx.dot(pass_fwd)) > absf(bz.dot(pass_fwd)):
			var tmp_b := bx
			bx = bz
			bz = -tmp_b
			var tmp_l := w
			w = d
			d = tmp_l
		if bz.dot(pass_fwd) < 0.0:
			bx = -bx
			bz = -bz
		bx = Vector3.UP.cross(bz).normalized()
	elif cname.contains("__tower_"):
		if absf(bx.z) > absf(bz.z):
			var tmp_b := bx
			bx = bz
			bz = -tmp_b
			var tmp_l := w
			w = d
			d = tmp_l
		if bz.z < 0.0:
			bx = -bx
			bz = -bz
	else:
		if bz.z < 0.0:
			bx = -bx
			bz = -bz

	if cname.contains("__tower_"):
		var tower_path := str(gk.tower)
		var is_hero_tower := tower_path.contains("hero_bastion_tower")
		var t_sz: Array = gk.get("tower_size", [5.0, 12.0, 6.0])
		var ts_x := maxf(float(t_sz[0]) if t_sz.size() >= 1 else 5.0, 0.1)
		var ts_y := maxf(float(t_sz[1]) if t_sz.size() >= 2 else 12.0, 0.1)
		var ts_z := maxf(float(t_sz[2]) if t_sz.size() >= 3 else 6.0, 0.1)
		var base_y := top_y - 12.0
		var ref_h := 15.6 if is_hero_tower else 12.0
		var outer_mul := 0.88 if is_hero_tower else 0.85
		var sx := w / ts_x
		var sz_s := d / ts_z
		var y_sc := (ref_h / ts_y) * (outer_mul if is_outer else 1.0)
		var t_bx := bx
		var t_bz := bz
		if is_hero_tower:
			var min_xz := minf(sx, sz_s)
			sx = minf(sx, min_xz * 1.25)
			sz_s = minf(sz_s, min_xz * 1.25)
			y_sc = minf(y_sc, min_xz * 1.25)
			t_bz = -bz
			t_bx = Vector3.UP.cross(t_bz).normalized()
		var b := Basis(t_bx * sx, Vector3.UP * y_sc, t_bz * sz_s)
		var t_inst: Node3D = _load_scene(tower_path).instantiate()
		var t_xf := Transform3D(b, Vector3(c.x, base_y, c.y))
		t_inst.transform = t_xf
		_apply_gate_materials(t_inst, null if is_outer else t_xf, tower_path)
		if is_outer:
			_disable_shadows_recursive(t_inst)
		vis.add_child(t_inst)

		var approach_dir := bz.normalized()
		if not is_hero_tower:
			var is_left_tower := cname.contains("__tower_r")
			for side: float in [1.0, -1.0]:
				var face_dir := approach_dir * side
				var face_right := Vector3.UP.cross(face_dir).normalized()
				var face_b := Basis(face_right, Vector3.UP, face_dir)
				var use_left_pier := (side > 0.0) == is_left_tower
				var pier_off_x := -2.28 if use_left_pier else 1.12
				var bpos: Vector3 = Vector3(c.x, base_y + 4.15, c.y) + face_dir * (d * 0.5 + 0.16) + face_right * pier_off_x
				var banner_xf := Transform3D(face_b.scaled(Vector3(0.92, 1.18, 0.92)), bpos)
				if batch_mode:
					(town_batches["banner_xfs"] as Array[Transform3D]).append(banner_xf)
				else:
					var banner: Node3D = _load_scene(str(_kit.props.banner)).instantiate()
					banner.transform = banner_xf
					_disable_shadows_recursive(banner)
					vis.add_child(banner)
				var wall_anchor: Vector3 = Vector3(c.x, base_y + 4.15, c.y) + face_dir * (d * 0.5 - 0.04) + face_right * pier_off_x
				gate_bracket_boxes.append({"size": Vector3(0.20, 0.16, 0.34), "tf": Transform3D(face_b, wall_anchor + Vector3(0.0, 0.08, 0.0))})
				gate_bracket_boxes.append({"size": Vector3(0.18, 0.14, 0.34), "tf": Transform3D(face_b, wall_anchor + Vector3(0.0, 2.30, 0.0))})
				gate_bracket_boxes.append({"size": Vector3(0.20, 0.16, 0.34), "tf": Transform3D(face_b, wall_anchor + Vector3(0.0, 4.12, 0.0))})
		var front_right := Vector3.UP.cross(approach_dir).normalized()
		var lantern_xf := Transform3D(Basis(front_right, Vector3.UP, approach_dir).scaled(Vector3(1.18, 1.18, 1.18)), Vector3(c.x, base_y, c.y) + approach_dir * (d * 0.5 + 0.60))
		if batch_mode:
			(town_batches["lantern_xfs"] as Array[Transform3D]).append(lantern_xf)
		else:
			var lantern: Node3D = _load_scene(str(_kit.props.lantern)).instantiate()
			lantern.transform = lantern_xf
			_disable_shadows_recursive(lantern)
			vis.add_child(lantern)
	else:
		var bot_y := float(solid.get("bottom_y", top_y - 6.0))
		var lh := maxf(top_y - bot_y, 2.0)
		var b := Basis(bx * (w / 8.2), Vector3.UP * (lh / 6.0), bz * (d / 6.0))
		var arch_path := str(gk.arch_bridge)
		var l_inst: Node3D = _load_scene(arch_path).instantiate()
		var l_xf := Transform3D(b, Vector3(c.x, bot_y, c.y))
		l_inst.transform = l_xf
		_strip_gate_arch_door_wings(l_inst)
		_apply_gate_materials(l_inst, null if is_outer else l_xf, arch_path)
		if is_outer:
			_disable_shadows_recursive(l_inst)
		vis.add_child(l_inst)

func _skin_city_wall(body: StaticBody3D, solid: Dictionary) -> void:
	body.set_meta("finish_role", "gate_wall")
	var orig_mi := body.get_node_or_null("mesh") as MeshInstance3D
	if orig_mi != null:
		orig_mi.visible = false
	var top: Array = solid.get("top", [])
	if top.size() != 4:
		return
	var f := _oriented_quad_frame(top)
	var c: Vector2 = f.c
	var bx: Vector3 = f.bx
	var bz: Vector3 = f.bz
	var w: float = f.w
	var d: float = f.d
	var top_y: float = f.y
	var base_y := top_y - 7.0
	var vis := Node3D.new()
	vis.name = "finish_visual"
	body.add_child(vis)
	var gk: Dictionary = _kit.get("gate_kit", {})
	var cw_sz: Array = gk.get("curtain_wall_size", [10.0, 7.0, 1.6])
	var cw_len := maxf(float(gk.get("curtain_wall_len", cw_sz[0] if cw_sz.size() >= 1 else 10.0)), 0.1)
	var cw_h := maxf(float(cw_sz[1]) if cw_sz.size() >= 2 else 7.0, 0.1)
	var cw_d := maxf(float(cw_sz[2]) if cw_sz.size() >= 3 else 1.6, 0.1)
	var eff_w := (w + 2.2) if w >= 6.0 else (w + 1.0)
	var b := Basis(bx * (eff_w / cw_len), Vector3.UP * (7.0 / cw_h), bz * (d / cw_d))
	var cw_path := str(gk.curtain_wall)
	var w_inst: Node3D = _load_scene(cw_path).instantiate()
	w_inst.transform = Transform3D(b, Vector3(c.x, base_y, c.y))
	_apply_gate_materials(w_inst, null, cw_path)
	_disable_shadows_recursive(w_inst)
	vis.add_child(w_inst)

func _point_in_poly_xz(pt: Vector2, poly: Array) -> bool:
	var inside := false
	var n := poly.size()
	if n < 3:
		return false
	var j := n - 1
	for i in range(n):
		var xi := float(poly[i][0])
		var zi := float(poly[i][2]) if (poly[i] as Array).size() >= 3 else float(poly[i][1])
		var xj := float(poly[j][0])
		var zj := float(poly[j][2]) if (poly[j] as Array).size() >= 3 else float(poly[j][1])
		if ((zi > pt.y) != (zj > pt.y)) and (pt.x < (xj - xi) * (pt.y - zi) / maxf(absf(zj - zi), 1e-6) * (1.0 if zj > zi else -1.0) + xi):
			inside = not inside
		j = i
	return inside

func _poly_aabb_xz(poly: Array, pad: float) -> Rect2:
	var lo_x := INF
	var hi_x := -INF
	var lo_z := INF
	var hi_z := -INF
	for p in poly:
		var x := float(p[0])
		var z := float(p[2]) if (p as Array).size() >= 3 else float(p[1])
		lo_x = minf(lo_x, x)
		hi_x = maxf(hi_x, x)
		lo_z = minf(lo_z, z)
		hi_z = maxf(hi_z, z)
	return Rect2(lo_x - pad, lo_z - pad, (hi_x - lo_x) + pad * 2.0, (hi_z - lo_z) + pad * 2.0)

func _add_drifting_leaves_particles() -> void:
	var pmat := ParticleProcessMaterial.new()
	pmat.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pmat.emission_box_extents = Vector3(64.0, 7.5, 58.0) if _is_town else Vector3(24.0, 5.5, 32.0)
	pmat.direction = Vector3(0.85, -0.35, 0.45)
	pmat.spread = 28.0
	pmat.initial_velocity_min = 0.65
	pmat.initial_velocity_max = 1.45
	pmat.gravity = Vector3(0.18, -0.32, 0.12)
	pmat.angular_velocity_min = -90.0
	pmat.angular_velocity_max = 90.0
	pmat.scale_min = 0.06
	pmat.scale_max = 0.11
	var grad := Gradient.new()
	grad.set_color(0, Color(0.76, 0.90, 0.44, 0.0))
	grad.add_point(0.18, Color(0.82, 0.92, 0.48, 0.92))
	grad.add_point(0.80, Color(0.96, 0.80, 0.84, 0.88))
	grad.set_color(1, Color(0.88, 0.94, 0.56, 0.0))
	var gtex := GradientTexture1D.new()
	gtex.gradient = grad
	pmat.color_ramp = gtex

	var quad := QuadMesh.new()
	quad.size = Vector2(0.95, 0.45)
	var smat := StandardMaterial3D.new()
	smat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	smat.cull_mode = BaseMaterial3D.CULL_DISABLED
	smat.vertex_color_use_as_albedo = true
	smat.roughness = 0.72
	quad.material = smat

	var gp := GPUParticles3D.new()
	gp.name = "DriftingLeaves"
	gp.position = Vector3(0.0, 11.5, 5.0) if _is_town else Vector3(-8.0, 10.5, 22.0)
	gp.amount = 48 if _is_town else 36
	gp.lifetime = 8.5
	gp.preprocess = 6.0
	gp.visibility_aabb = AABB(Vector3(-85, -12, -75), Vector3(170, 28, 150)) if _is_town else AABB(Vector3(-32, -10, -40), Vector3(64, 20, 80))
	gp.process_material = pmat
	gp.draw_pass_1 = quad
	gp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(gp)

func _build_grass_tuft_mesh(is_flower: bool) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rng := RandomNumberGenerator.new()
	rng.seed = 9901 if is_flower else 4407
	if not is_flower:
		var blades := 9
		for b in range(blades):
			var ang := float(b) * (TAU / float(blades)) + (rng.randf() - 0.5) * 0.55
			var r_off := 0.02 + rng.randf() * 0.15
			var bx := cos(ang) * r_off
			var bz := sin(ang) * r_off
			var rx := -sin(ang)
			var rz := cos(ang)
			var fx := cos(ang)
			var fz := sin(ang)
			var h := 0.15 + rng.randf() * 0.15
			var w0 := 0.019 + rng.randf() * 0.005
			var lean := 0.11 + rng.randf() * 0.12
			var rings := [[0.0, 1.0, 0.0], [0.36, 0.78, 0.22], [0.72, 0.42, 0.62], [1.0, 0.04, 1.0]]
			for ri in range(rings.size() - 1):
				var t0 := float(rings[ri][0])
				var t1 := float(rings[ri + 1][0])
				var hw0 := w0 * float(rings[ri][1])
				var hw1 := w0 * float(rings[ri + 1][1])
				var l0 := lean * float(rings[ri][2])
				var l1 := lean * float(rings[ri + 1][2])
				var c0 := Vector3(bx + fx * l0, h * t0, bz + fz * l0)
				var c1 := Vector3(bx + fx * l1, h * t1, bz + fz * l1)
				var rv := Vector3(rx, 0.0, rz)
				var p00 := c0 - rv * hw0
				var p01 := c0 + rv * hw0
				var p10 := c1 - rv * hw1
				var p11 := c1 + rv * hw1
				st.set_normal(Vector3.UP)
				st.set_uv(Vector2(0.0, t0)); st.add_vertex(p00)
				st.set_uv(Vector2(1.0, t0)); st.add_vertex(p01)
				st.set_uv(Vector2(1.0, t1)); st.add_vertex(p11)
				st.set_uv(Vector2(0.0, t0)); st.add_vertex(p00)
				st.set_uv(Vector2(1.0, t1)); st.add_vertex(p11)
				st.set_uv(Vector2(0.0, t1)); st.add_vertex(p10)
		return st.commit()

	var stems := 3
	for s in range(stems):
		var ang := float(s) * (TAU / float(stems)) + (rng.randf() - 0.5) * 0.7
		var r_off := 0.04 + rng.randf() * 0.11
		var bx := cos(ang) * r_off
		var bz := sin(ang) * r_off
		var fx := cos(ang)
		var fz := sin(ang)
		var rx := -sin(ang)
		var rz := cos(ang)
		var h := 0.19 + rng.randf() * 0.09
		var lean := 0.06 + rng.randf() * 0.06
		var top_pt := Vector3(bx + fx * lean, h, bz + fz * lean)
		var base_pt := Vector3(bx, 0.0, bz)
		var mid_pt := Vector3(bx + fx * lean * 0.35, h * 0.52, bz + fz * lean * 0.35)
		var rv := Vector3(rx, 0.0, rz)
		var sw := 0.011
		st.set_normal(Vector3.UP)
		for seg in [[base_pt, mid_pt, 0.0, 0.35], [mid_pt, top_pt, 0.35, 0.65]]:
			var a: Vector3 = seg[0] as Vector3
			var b_pt: Vector3 = seg[1] as Vector3
			var v0 := float(seg[2])
			var v1 := float(seg[3])
			st.set_uv(Vector2(0.0, v0)); st.add_vertex(a - rv * sw)
			st.set_uv(Vector2(0.0, v0)); st.add_vertex(a + rv * sw)
			st.set_uv(Vector2(0.0, v1)); st.add_vertex(b_pt + rv * sw * 0.75)
			st.set_uv(Vector2(0.0, v0)); st.add_vertex(a - rv * sw)
			st.set_uv(Vector2(0.0, v1)); st.add_vertex(b_pt + rv * sw * 0.75)
			st.set_uv(Vector2(0.0, v1)); st.add_vertex(b_pt - rv * sw * 0.75)
		var tilt_axis := Vector3(fx, 0.0, fz)
		var head_up := (Vector3.UP + tilt_axis * 0.35).normalized()
		var head_r := head_up.cross(Vector3(-fz, 0.0, fx)).normalized()
		var head_f := head_r.cross(head_up).normalized()
		var petal_r := 0.052 + rng.randf() * 0.016
		var petals := 5
		for pi in range(petals):
			var pa := float(pi) * (TAU / float(petals)) + ang
			var pd := head_r * cos(pa) + head_f * sin(pa)
			var pt := head_r * (-sin(pa)) + head_f * cos(pa)
			var p_center := top_pt + head_up * 0.008
			var p_left := top_pt + pd * (petal_r * 0.56) + pt * (petal_r * 0.36) + head_up * 0.014
			var p_right := top_pt + pd * (petal_r * 0.56) - pt * (petal_r * 0.36) + head_up * 0.014
			var p_tip := top_pt + pd * petal_r + head_up * 0.006
			st.set_normal(head_up)
			st.set_uv(Vector2(0.0, 0.88)); st.add_vertex(p_center)
			st.set_uv(Vector2(0.6, 0.92)); st.add_vertex(p_left)
			st.set_uv(Vector2(1.0, 0.98)); st.add_vertex(p_tip)
			st.set_uv(Vector2(0.0, 0.88)); st.add_vertex(p_center)
			st.set_uv(Vector2(1.0, 0.98)); st.add_vertex(p_tip)
			st.set_uv(Vector2(0.6, 0.92)); st.add_vertex(p_right)
	return st.commit()

func _sample_ground_y_precise(baked: Dictionary, x: float, z: float) -> Variant:
	var g: Dictionary = baked.get("ground", {})
	var hgrid: Array = g.get("h", [])
	if hgrid.is_empty():
		return null
	var cell := float(g.get("cell", 2.0))
	var fx := (x - float(g.x0)) / cell
	var fz := (z - float(g.z0)) / cell
	var ix := int(floorf(fx))
	var iz := int(floorf(fz))
	var nz := hgrid.size()
	var nx := (hgrid[0] as Array).size()
	if ix >= 0 and ix + 1 < nx and iz >= 0 and iz + 1 < nz:
		var r0: Array = hgrid[iz] as Array
		var r1: Array = hgrid[iz + 1] as Array
		var h00 = r0[ix]
		var h10 = r0[ix + 1]
		var h01 = r1[ix]
		var h11 = r1[ix + 1]
		if h00 != null and h10 != null and h01 != null and h11 != null:
			var tx := fx - float(ix)
			var tz := fz - float(iz)
			return lerpf(lerpf(float(h00), float(h10), tx), lerpf(float(h01), float(h11), tx), tz)
	return _sample_baked_ground_y(baked, x, z)

func _collect_avoid_masks(baked: Dictionary, mask_pad := 0.85) -> Array[Dictionary]:
	var masks: Array[Dictionary] = []
	for s in baked.get("solids", []):
		var k := str(s.get("kind", ""))
		if k in ["walk", "stair", "bed", "mass", "water_floor"]:
			var top: Array = s.get("top", [])
			if top.size() >= 3:
				masks.append({"rect": _poly_aabb_xz(top, mask_pad), "poly": top})
				var spid := str(s.get("plan_id", ""))
				var sh := _bed_shift_for(spid) if k == "bed" else Vector2.ZERO
				if sh != Vector2.ZERO:
					var shifted: Array = []
					for tp in top:
						shifted.append([float(tp[0]) + sh.x, float(tp[1]), float(tp[2]) + sh.y])
					masks.append({"rect": _poly_aabb_xz(shifted, mask_pad), "poly": shifted})
	for d in baked.get("decor", []):
		if str(d.get("kind", "")) == "door":
			var dtop: Array = d.get("top", [])
			if dtop.size() >= 3:
				masks.append({"rect": _poly_aabb_xz(dtop, mask_pad), "poly": dtop})
	if not _is_town:
		var tavern_apron_poly: Array = [
			[-9.534, 5.2, 29.475],
			[-7.289, 5.2, 24.432],
			[-5.700, 5.2, 25.140],
			[-7.945, 5.2, 30.183],
		]
		masks.append({"rect": _poly_aabb_xz(tavern_apron_poly, mask_pad), "poly": tavern_apron_poly})
		var guard_apron_poly: Array = [
			[-15.616, 5.2, 43.132],
			[-14.233, 5.2, 40.026],
			[-12.461, 5.2, 40.815],
			[-13.844, 5.2, 43.921],
		]
		masks.append({"rect": _poly_aabb_xz(guard_apron_poly, mask_pad), "poly": guard_apron_poly})
	for w in baked.get("water", []):
		var wp: Array = w.get("polygon", [])
		if wp.size() >= 3:
			masks.append({"rect": _poly_aabb_xz(wp, maxf(mask_pad, 1.2)), "poly": wp})
	return masks

func _is_clear_of_masks(pt: Vector2, masks: Array[Dictionary], min_dist: float) -> bool:
	if masks.is_empty():
		return true
	return _min_mask_dist_sq(pt, masks, min_dist * min_dist) >= 0.0

func _min_mask_dist_sq(pt: Vector2, masks: Array[Dictionary], reject_sq: float) -> float:
	var min_edge_sq := 9.0
	for m in masks:
		var rect: Rect2 = m.rect as Rect2
		if not rect.has_point(pt):
			continue
		var poly: Array = m.poly as Array
		if _point_in_poly_xz(pt, poly):
			return -1.0
		for pi in range(poly.size()):
			var pa := poly[pi] as Array
			var pb := poly[(pi + 1) % poly.size()] as Array
			var a2 := Vector2(float(pa[0]), float(pa[2]) if pa.size() >= 3 else float(pa[1]))
			var b2 := Vector2(float(pb[0]), float(pb[2]) if pb.size() >= 3 else float(pb[1]))
			var closest := Geometry2D.get_closest_point_to_segment(pt, a2, b2)
			var dsq := pt.distance_squared_to(closest)
			if dsq < reject_sq:
				return -1.0
			if dsq < min_edge_sq:
				min_edge_sq = dsq
	return min_edge_sq

func _build_grass_carpet(baked: Dictionary) -> void:
	var g: Dictionary = baked.get("ground", {})
	if g.is_empty():
		return
	var shaders: Dictionary = _kit.get("shaders", {})
	var grass_shd := load(str(shaders.genshin_grass)) as Shader
	if grass_shd == null:
		return

	var mask_margin := 0.45
	var mask_reject_sq := mask_margin * mask_margin
	var masks := _collect_avoid_masks(baked, 0.85)

	var x0 := float(g.x0)
	var z0 := float(g.z0)
	var cell := float(g.cell)
	var hgrid: Array = g.h
	var nz := hgrid.size()
	var nx := (hgrid[0] as Array).size() if nz > 0 else 0

	var rng := RandomNumberGenerator.new()
	rng.seed = 20261201
	var grass_xfs: Array[Transform3D] = []
	var flower_xfs: Array[Transform3D] = []
	var flower_cols: Array[Color] = []
	var flower_pal: Array[Color] = [
		Color(0.98, 0.96, 0.88),
		Color(0.98, 0.84, 0.28),
		Color(0.96, 0.78, 0.86),
		Color(0.84, 0.82, 0.98),
	]

	var y_min := 1.8 if _is_town else 2.2
	var y_max := 15.5 if _is_town else 10.8
	for iz in range(1, nz - 1):
		var row: Array = hgrid[iz]
		for ix in range(1, nx - 1):
			if row[ix] == null:
				continue
			var y00 := float(row[ix])
			if y00 < y_min or y00 > y_max:
				continue
			var h_l = row[ix - 1]
			var h_r = row[ix + 1]
			var h_d = (hgrid[iz - 1] as Array)[ix]
			var h_u = (hgrid[iz + 1] as Array)[ix]
			if h_l == null or h_r == null or h_d == null or h_u == null:
				continue
			var gx := (float(h_r) - float(h_l)) / (2.0 * cell)
			var gz := (float(h_u) - float(h_d)) / (2.0 * cell)
			if gx * gx + gz * gz > 0.34:
				continue
			var cx := x0 + float(ix) * cell
			var cz := z0 + float(iz) * cell
			if not _is_town:
				if cx > 15.0 and cz > 42.0:
					continue
				if cx > 7.5 and cz > 57.5 and Vector2(cx - 21.5, cz - 69.0).length() < 16.5:
					continue
			var samples := 12 if _is_town else (26 if (cz > 15.0 and cz < 92.0 and cx > -62.0 and cx < 12.0) else 18)
			for s_idx in range(samples):
				var px := cx + (rng.randf() - 0.5) * cell * 0.98
				var pz := cz + (rng.randf() - 0.5) * cell * 0.98
				var min_edge_sq := _min_mask_dist_sq(Vector2(px, pz), masks, mask_reject_sq)
				if min_edge_sq < 0.0:
					continue
				var py := y00 + (px - cx) * gx + (pz - cz) * gz - 0.03
				if py < 0.42:
					continue
				var meadow_wave := 0.5 + 0.5 * sin(px * 0.10 + cos(pz * 0.09) * 1.1) * cos(pz * 0.10 - px * 0.05)
				var edge_dist := sqrt(min_edge_sq)
				var curb_trim := 1.0 if min_edge_sq >= 0.49 else lerpf(0.66, 1.0, clampf((edge_dist - mask_margin) / 0.25, 0.0, 1.0))
				var edge_rad_trim := 1.0 if min_edge_sq >= 0.36 else lerpf(0.68, 1.0, clampf((edge_dist - mask_margin) / 0.15, 0.0, 1.0))
				var sc := (0.78 + meadow_wave * 0.40) * (0.88 + rng.randf() * 0.26) * edge_rad_trim
				var h_var := (0.78 + meadow_wave * 0.42) * (0.88 + rng.randf() * 0.26) * curb_trim
				var xf := Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(sc, sc * h_var / maxf(edge_rad_trim, 0.55), sc)), Vector3(px, py, pz))
				grass_xfs.append(xf)
				var flower_pocket := sin(px * 0.16 + 0.7) * cos(pz * 0.15 - 0.4) + 0.30 * sin(px * 0.34 - pz * 0.29)
				if min_edge_sq >= 0.36 and flower_pocket > 0.48 and rng.randf() < 0.14:
					var drift_col: Color = flower_pal[(int(absf(px * 0.25 + pz * 0.32)) + s_idx) % flower_pal.size()]
					var clump_n := 2 + (s_idx % 3)
					for ci in range(clump_n):
						var ang := rng.randf() * TAU
						var rad := 0.14 + rng.randf() * 0.54
						var fx := px + cos(ang) * rad
						var fz := pz + sin(ang) * rad
						if _min_mask_dist_sq(Vector2(fx, fz), masks, mask_reject_sq) < 0.0:
							continue
						var fy := y00 + (fx - cx) * gx + (fz - cz) * gz - 0.025
						if fy < 0.42:
							continue
						var fsc := (0.86 + rng.randf() * 0.38) * curb_trim
						flower_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(fsc, fsc, fsc)), Vector3(fx, fy, fz)))
						flower_cols.append(drift_col)

	if _is_town:
		var ib := TownBackdrop._interior_bounds(_kit, baked)
		var vx := ib[0] - 26.0
		while vx <= ib[2] + 26.0:
			var vz := ib[1] - 26.0
			while vz <= ib[3] + 26.0:
				var cix := roundi((vx - x0) / cell)
				var ciz := roundi((vz - z0) / cell)
				var in_g := cix >= 1 and cix < nx - 1 and ciz >= 1 and ciz < nz - 1 and (hgrid[ciz] as Array)[cix] != null
				if not in_g:
					var rc := TownBackdrop.river_channel_info(vx, vz, _kit)
					if rc.x >= rc.y * 1.12:
						var vy := TownBackdrop.valley_height(vx, vz, _kit, baked)
						if vy >= 2.6 and vy <= 22.0:
							var vgx := (TownBackdrop.valley_height(vx + 1.5, vz, _kit, baked) - TownBackdrop.valley_height(vx - 1.5, vz, _kit, baked)) / 3.0
							var vgz := (TownBackdrop.valley_height(vx, vz + 1.5, _kit, baked) - TownBackdrop.valley_height(vx, vz - 1.5, _kit, baked)) / 3.0
							if vgx * vgx + vgz * vgz <= 0.34:
								var patch_v := sin(vx * 0.11 + 1.2) * cos(vz * 0.10 - 0.7)
								if patch_v >= -0.15:
									for k in range(3):
										var px := vx + (rng.randf() - 0.5) * 2.4
										var pz := vz + (rng.randf() - 0.5) * 2.4
										if _min_mask_dist_sq(Vector2(px, pz), masks, mask_reject_sq) < 0.0:
											continue
										var py := TownBackdrop.valley_height(px, pz, _kit, baked) - 0.04
										if py < 2.4:
											continue
										var sc := 0.95 + rng.randf() * 0.55
										var h_var := 0.85 + rng.randf() * 0.48
										grass_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(sc, sc * h_var, sc)), Vector3(px, py, pz)))
										if patch_v > 0.36 and k == 0 and rng.randf() < 0.45:
											var dcol: Color = flower_pal[absi(roundi(vx) + roundi(vz)) % flower_pal.size()]
											for ci in range(4):
												var fa := rng.randf() * TAU
												var fr := 0.18 + rng.randf() * 0.72
												var ffx := px + cos(fa) * fr
												var ffz := pz + sin(fa) * fr
												if _min_mask_dist_sq(Vector2(ffx, ffz), masks, mask_reject_sq) < 0.0:
													continue
												var ffy := TownBackdrop.valley_height(ffx, ffz, _kit, baked) - 0.03
												var fsc := 1.12 + rng.randf() * 0.42
												flower_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(fsc, fsc, fsc)), Vector3(ffx, ffy, ffz)))
												flower_cols.append(dcol)
				vz += 2.6
			vx += 2.6
	else:
		for vz_i in range(-12, 54):
			var vz := float(vz_i) * 2.2
			for vx_i in range(-36, 24):
				var vx := float(vx_i) * 2.2
				var cix := roundi((vx - x0) / cell)
				var ciz := roundi((vz - z0) / cell)
				if cix >= 1 and cix < nx - 1 and ciz >= 1 and ciz < nz - 1:
					if (hgrid[ciz] as Array)[cix] != null:
						continue
				var vy := _valley_height(vx, vz)
				if vy < 2.6 or vy > 21.5:
					continue
				var vgx := (_valley_height(vx + 1.5, vz) - _valley_height(vx - 1.5, vz)) / 3.0
				var vgz := (_valley_height(vx, vz + 1.5) - _valley_height(vx, vz - 1.5)) / 3.0
				if vgx * vgx + vgz * vgz > 0.34:
					continue
				var patch_v := sin(vx * 0.11 + 1.2) * cos(vz * 0.10 - 0.7)
				if patch_v < -0.15:
					continue
				for k in range(5):
					var px := vx + (rng.randf() - 0.5) * 2.1
					var pz := vz + (rng.randf() - 0.5) * 2.1
					var py := _valley_height(px, pz) - 0.04
					if py < 2.4:
						continue
					var sc := 0.95 + rng.randf() * 0.55
					var h_var := 0.85 + rng.randf() * 0.48
					grass_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(sc, sc * h_var, sc)), Vector3(px, py, pz)))
					if patch_v > 0.36 and k == 0 and rng.randf() < 0.52:
						var dcol: Color = flower_pal[absi(vx_i + vz_i) % flower_pal.size()]
						for ci in range(5):
							var fa := rng.randf() * TAU
							var fr := 0.18 + rng.randf() * 0.72
							var ffx := px + cos(fa) * fr
							var ffz := pz + sin(fa) * fr
							var ffy := _valley_height(ffx, ffz) - 0.03
							var fsc := 1.12 + rng.randf() * 0.42
							flower_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(fsc, fsc, fsc)), Vector3(ffx, ffy, ffz)))
							flower_cols.append(dcol)

	for ed in _collect_walk_border_edges(baked, masks, 0.7, mask_margin):
		var a2: Vector2 = ed.a2 as Vector2
		var b2: Vector2 = ed.b2 as Vector2
		var out_n: Vector2 = ed.out_n as Vector2
		var slen := float(ed.slen)
		var wy := float(ed.wy)
		var tuft_n := maxi(int(floorf(slen / 0.42)), 1)
		for ti in range(tuft_n):
			var frac := (float(ti) + rng.randf_range(0.15, 0.85)) / float(tuft_n)
			var lat := rng.randf_range(0.45, 0.85)
			var pt := a2.lerp(b2, frac) + out_n * lat
			if _min_mask_dist_sq(pt, masks, mask_reject_sq) < 0.0:
				continue
			var gbg = _sample_ground_y_precise(baked, pt.x, pt.y)
			if gbg == null:
				continue
			var gy := float(gbg)
			if absf(gy - wy) > 0.45 or gy < y_min or gy > y_max:
				continue
			var step_t := clampf((lat - 0.45) / 0.40, 0.0, 1.0)
			var b_sc := lerpf(0.62, 0.90, step_t) * rng.randf_range(0.88, 1.12)
			var b_h := lerpf(0.38, 0.85, step_t) * rng.randf_range(0.88, 1.14)
			grass_xfs.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(b_sc, b_h, b_sc)), Vector3(pt.x, gy - 0.03, pt.y)))

	var flora_root := Node3D.new()
	flora_root.name = "GenshinGrassCarpet"
	add_child(flora_root)

	for is_flower: bool in [false, true]:
		var xfs: Array[Transform3D] = flower_xfs if is_flower else grass_xfs
		if xfs.is_empty():
			continue
		var mesh := _build_grass_tuft_mesh(is_flower)
		var mat := ShaderMaterial.new()
		mat.shader = grass_shd
		mat.set_shader_parameter("is_flower", is_flower)
		mat.set_shader_parameter("grass_deep_olive", Color(0.34, 0.55, 0.25, 1.0))
		mat.set_shader_parameter("grass_mid_olive", Color(0.49, 0.67, 0.30, 1.0))
		mat.set_shader_parameter("grass_sunlit_olive", Color(0.60, 0.74, 0.36, 1.0))
		mat.set_shader_parameter("grass_tip_gold", Color(0.67, 0.78, 0.42, 1.0))
		mat.set_shader_parameter("grass_crest_glow", Color(0.71, 0.81, 0.46, 1.0))
		mat.set_shader_parameter("crest_glow_strength", 0.16)
		mat.set_shader_parameter("fade_start", 56.0)
		mat.set_shader_parameter("fade_end", 118.0)
		mat.set_shader_parameter("actor_bend_strength", 0.0)
		mesh.surface_set_material(0, mat)
		var grass_pal: Array[Color] = [
			Color(0.84, 0.92, 0.76),
			Color(0.78, 0.88, 0.70),
			Color(0.90, 0.94, 0.74),
			Color(0.76, 0.86, 0.72),
		]
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = true
		mm.mesh = mesh
		mm.instance_count = xfs.size()
		for i in range(xfs.size()):
			mm.set_instance_transform(i, xfs[i])
			if is_flower and i < flower_cols.size():
				mm.set_instance_color(i, flower_cols[i])
			else:
				mm.set_instance_color(i, grass_pal[i % grass_pal.size()])
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "WildflowersMM" if is_flower else "GrassCarpetMM"
		mmi.multimesh = mm
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		flora_root.add_child(mmi)

func _river_channel_info(x: float, z: float) -> Vector2:
	var p := Vector2(x, z)
	var best_d := INF
	var best_hw := 14.0
	var widths: Array[float] = [13.0, 14.5, 16.5, 17.5, 19.5, 22.0]
	for i in range(RIVER_PTS.size() - 1):
		var a := RIVER_PTS[i]
		var b := RIVER_PTS[i + 1]
		var ab := b - a
		var t := clampf((p - a).dot(ab) / maxf(ab.length_squared(), 1e-4), 0.0, 1.0)
		var q := a.lerp(b, t)
		var d := p.distance_to(q)
		if d < best_d:
			best_d = d
			best_hw = lerpf(widths[i], widths[mini(i + 1, widths.size() - 1)], t)
	return Vector2(best_d, best_hw)

func _slice_interior_mask(x: float, z: float) -> float:
	var dx_box := maxf(maxf(-48.0 - x, x - 29.5), 0.0)
	var dz_box := maxf(maxf(-40.0 - z, z - 62.0), 0.0)
	var m_ring := 1.0 - smoothstep(0.0, 10.0, Vector2(dx_box, dz_box).length())
	var d_bridge := Vector2((x + 36.0) / 18.0, (z - 76.0) / 22.0).length()
	var m_bridge := 1.0 - smoothstep(0.86, 1.24, d_bridge)
	return maxf(m_ring, m_bridge)

func _waterfall_notch_depth(x: float, z: float, origin: Vector2, fwd: Vector2, half_w: float, depth: float) -> float:
	var rel := Vector2(x, z) - origin
	var along := rel.dot(fwd)
	var across := absf(rel.x * (-fwd.y) + rel.y * fwd.x)
	var along_mask := smoothstep(-10.0, -2.0, along) * (1.0 - smoothstep(4.0, 14.0, along))
	var v_shape := clampf(1.0 - across / maxf(half_w, 0.1), 0.0, 1.0)
	return along_mask * v_shape * v_shape * depth

func _valley_height(x: float, z: float) -> float:
	var rc := _river_channel_info(x, z)
	var rdist := rc.x
	var rhw := rc.y
	var river_t := 1.0 - smoothstep(rhw * 0.52, rhw * 1.25, rdist)

	var dx := x + 10.0
	var dz := z - 18.0
	var r := sqrt(dx * dx + dz * dz)
	var ang := atan2(dz, dx)

	var base_shelf := 5.6
	var north_terrace := clampf((-z + 2.0) / 48.0, 0.0, 1.0) * 16.5
	var west_cliff := clampf((-x - 52.0) / 28.0, 0.0, 1.0) * 20.0 * (1.0 - smoothstep(68.0, 118.0, z))
	var east_bluff := clampf((x - 29.5) / 36.0, 0.0, 1.0) * 15.0 * (1.0 - smoothstep(74.0, 118.0, z))
	var south_bank := clampf((z - 84.0) / 36.0, 0.0, 1.0) * 9.0
	var rim_t := clampf((r - 58.0) / 76.0, 0.0, 1.0)
	var far_t := clampf((r - 115.0) / 165.0, 0.0, 1.0)
	var ridge := (sin(ang * 3.0 + 0.5) * 0.5 + 0.5) * 16.0 + (sin(ang * 7.0 - 1.1) * 0.5 + 0.5) * 8.5 + (cos(ang * 5.0 + r * 0.022) * 0.5 + 0.5) * 10.0

	var h := base_shelf + north_terrace + west_cliff + east_bluff + south_bank + rim_t * rim_t * 18.0 + far_t * (24.0 + ridge)

	var wf_west_d := Vector2(x + 68.0, z - 12.0).length()
	h += (1.0 - smoothstep(10.0, 32.0, wf_west_d)) * 12.0

	var wf_east_d := Vector2(x - 30.0, z - 58.0).length()
	h += (1.0 - smoothstep(8.0, 26.0, wf_east_d)) * 7.2

	h -= _waterfall_notch_depth(x, z, Vector2(-61.9, 18.8), Vector2(0.42, 0.91).normalized(), 10.5, 7.2)
	h -= _waterfall_notch_depth(x, z, Vector2(27.6, 64.6), Vector2(-0.62, 0.78).normalized(), 11.2, 10.5)

	var wf_w_pool := 1.0 - smoothstep(4.5, 13.5, Vector2(x + 58.3, z - 26.6).length())
	var wf_e_pool := 1.0 - smoothstep(5.5, 15.5, Vector2(x - 22.3, z - 71.3).length())
	var pool_t := clampf(maxf(river_t, maxf(wf_w_pool, wf_e_pool)), 0.0, 1.0)
	h = lerpf(h, -2.4, pool_t)

	var interior := _slice_interior_mask(x, z)
	if interior > 0.001:
		var safe_under := -2.6 if river_t > 0.25 else 3.2
		h = lerpf(h, minf(h, safe_under), interior)
	return h

func _make_valley_terrain_mi(baked: Dictionary) -> MeshInstance3D:
	var g: Dictionary = baked.get("ground", {})
	var gx0 := float(g.get("x0", -72.0))
	var gz0 := float(g.get("z0", -40.0))
	var gcell := float(g.get("cell", 2.0))
	var hgrid: Array = g.get("h", [])
	var gnz := hgrid.size()
	var gnx := (hgrid[0] as Array).size() if gnz > 0 else 0

	var xs: Array[float] = []
	var zs: Array[float] = []
	for v in range(-220, -112, 16): xs.append(float(v))
	for v in range(-112, -76, 4): xs.append(float(v))
	var fx := -76.0
	while fx < 48.0:
		xs.append(fx)
		fx += 2.5
	for v in range(48, 72, 6): xs.append(float(v))
	for v in range(72, 224, 16): xs.append(float(v))
	for v in range(-180, -92, 16): zs.append(float(v))
	for v in range(-92, -44, 4): zs.append(float(v))
	for v in range(-44, -20, 6): zs.append(float(v))
	var fz := -20.0
	while fz < 110.0:
		zs.append(fz)
		fz += 2.5
	for v in range(110, 128, 6): zs.append(float(v))
	for v in range(128, 244, 16): zs.append(float(v))

	var nx := xs.size()
	var nz := zs.size()
	var pts: Array[Vector3] = []
	var norms: Array[Vector3] = []
	var skip_cell: Array[bool] = []
	pts.resize(nx * nz)
	norms.resize(nx * nz)
	skip_cell.resize(nx * nz)

	for iz in range(nz):
		var z := zs[iz]
		for ix in range(nx):
			var x := xs[ix]
			var y := _valley_height(x, z)
			var covered := false
			var raw_y := y
			if gnx > 0 and gnz > 0:
				var cix := roundi((x - gx0) / gcell)
				var ciz := roundi((z - gz0) / gcell)
				if cix >= 1 and cix < gnx - 1 and ciz >= 1 and ciz < gnz - 1:
					if (hgrid[ciz] as Array)[cix] != null and (hgrid[ciz - 1] as Array)[cix] != null and (hgrid[ciz + 1] as Array)[cix] != null and (hgrid[ciz] as Array)[cix - 1] != null and (hgrid[ciz] as Array)[cix + 1] != null:
						covered = true
						var gh := float((hgrid[ciz] as Array)[cix])
						if raw_y > 0.5 and gh > 0.5:
							y = minf(y, gh - 0.55)
			pts[iz * nx + ix] = Vector3(x, y, z)
			norms[iz * nx + ix] = Vector3.ZERO
			skip_cell[iz * nx + ix] = covered and raw_y > 0.5 and y > 0.5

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
				var b := pts[tri[1]]
				var c := pts[tri[2]]
				var fn := (c - a).cross(b - a)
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
					var shore := clampf((1.1 - p.y) / 1.5, 0.0, 1.0)
					var cliff := clampf((0.68 - absf(sn.y)) / 0.22, 0.0, 1.0) * (1.0 - shore * 0.45)
					var grass := maxf(0.0, 1.0 - shore - cliff)
					var tot := maxf(grass + cliff + shore, 1e-4)
					st.set_normal(sn)
					st.set_color(Color(0.0, grass / tot, cliff / tot, shore / tot))
					st.set_uv(Vector2(p.x, p.z) * 0.08)
					st.add_vertex(p)
	var mi := MeshInstance3D.new()
	mi.name = "AlpineValleyTerrain"
	mi.mesh = st.commit()
	mi.material_override = _terrain_mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

func _make_river_canyon_water_mi() -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var widths_n: Array[float] = [18.0, 20.0, 22.0, 24.0, 26.0, 28.0, 30.0]
	var widths_s: Array[float] = [18.0, 20.0, 26.0, 44.0, 44.0, 32.0, 32.0]
	var sub_pts: Array[Vector2] = []
	var sub_hw_n: Array[float] = []
	var sub_hw_s: Array[float] = []
	for i in range(RIVER_PTS.size() - 1):
		var a := RIVER_PTS[i]
		var b := RIVER_PTS[i + 1]
		var segs := 6
		for s in range(segs):
			var t := float(s) / float(segs)
			sub_pts.append(a.lerp(b, t))
			sub_hw_n.append(lerpf(widths_n[i], widths_n[i + 1], t))
			sub_hw_s.append(lerpf(widths_s[i], widths_s[i + 1], t))
	sub_pts.append(RIVER_PTS[RIVER_PTS.size() - 1])
	sub_hw_n.append(widths_n[widths_n.size() - 1])
	sub_hw_s.append(widths_s[widths_s.size() - 1])

	var n_pts := sub_pts.size()
	var ns: Array[Vector2] = []
	ns.resize(n_pts)
	for i in range(n_pts):
		var d: Vector2
		if i == 0:
			d = (sub_pts[1] - sub_pts[0]).normalized()
		elif i == n_pts - 1:
			d = (sub_pts[n_pts - 1] - sub_pts[n_pts - 2]).normalized()
		else:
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
	mi.material_override = _make_river_mat()
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

func _make_waterfall_cluster(wf_name: String, top_pos: Vector3, fwd_dir: Vector3, width: float, height: float) -> Node3D:
	var root_n := Node3D.new()
	root_n.name = wf_name
	var fwd := Vector3(fwd_dir.x, 0.0, fwd_dir.z).normalized()
	var right := Vector3.UP.cross(fwd).normalized()

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var chutes := [
		[-width * 0.36, width * 0.36, height * 0.97, 5.2, 0.0],
		[0.0, width * 0.56, height, 6.4, 0.0],
		[width * 0.36, width * 0.34, height * 0.95, 5.4, 0.0],
		[-width * 0.16, width * 0.38, height * 0.99, 6.9, 0.42],
		[width * 0.16, width * 0.36, height * 0.98, 6.8, 0.42],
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
	wf_mi.material_override = _wf_chute_mat
	wf_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_n.add_child(wf_mi)

	var plunge_pos := Vector3(top_pos.x, 0.085, top_pos.z) + fwd * 7.6
	var pm := PlaneMesh.new()
	pm.size = Vector2(width * 2.95, width * 2.40)
	var foam_mi := MeshInstance3D.new()
	foam_mi.mesh = pm
	foam_mi.material_override = _wf_foam_mat
	foam_mi.position = plunge_pos
	foam_mi.rotation.y = atan2(fwd.x, fwd.z)
	foam_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_n.add_child(foam_mi)

	var mist_pmat := ParticleProcessMaterial.new()
	mist_pmat.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_RING
	mist_pmat.emission_ring_axis = Vector3.UP
	mist_pmat.emission_ring_height = 0.85
	mist_pmat.emission_ring_radius = width * 0.56
	mist_pmat.emission_ring_inner_radius = 0.30
	mist_pmat.direction = Vector3(fwd.x * 0.35, 1.0, fwd.z * 0.35).normalized()
	mist_pmat.spread = 40.0
	mist_pmat.initial_velocity_min = 1.0
	mist_pmat.initial_velocity_max = 2.3
	mist_pmat.gravity = Vector3(0.0, -0.45, 0.0)
	mist_pmat.scale_min = 1.50
	mist_pmat.scale_max = 2.95
	var mgrad := Gradient.new()
	mgrad.set_color(0, Color(0.96, 0.995, 1.0, 0.0))
	mgrad.add_point(0.26, Color(0.97, 0.995, 1.0, 0.56))
	mgrad.set_color(mgrad.get_point_count() - 1, Color(0.90, 0.97, 1.0, 0.0))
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
	float soft = pow(clamp(1.0 - d, 0.0, 1.0), 1.8);
	ALBEDO = COLOR.rgb;
	ALPHA = soft * COLOR.a;
}
"""
	var msmat := ShaderMaterial.new()
	msmat.shader = mshd
	mquad.material = msmat
	var mist_gp := GPUParticles3D.new()
	mist_gp.name = wf_name + "_Mist"
	mist_gp.position = plunge_pos + Vector3(0.0, 0.90, 0.0)
	mist_gp.rotation.y = atan2(fwd.x, fwd.z)
	mist_gp.amount = 54
	mist_gp.lifetime = 1.95
	mist_gp.preprocess = 1.95
	mist_gp.process_material = mist_pmat
	mist_gp.draw_pass_1 = mquad
	mist_gp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_n.add_child(mist_gp)
	return root_n

func _add_scenic_curtain_wall_ring(bd: Node3D) -> void:
	var gk: Dictionary = _kit.get("gate_kit", {})
	var cw_tmp: Node = _load_scene(str(gk.curtain_wall)).instantiate()
	var cw_mi: MeshInstance3D = null
	var stack: Array[Node] = [cw_tmp]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D and (cur as MeshInstance3D).mesh != null:
			cw_mi = cur as MeshInstance3D
			break
		for ch in cur.get_children():
			stack.append(ch)
	if cw_mi == null:
		cw_tmp.free()
		return
	var cw_mesh := cw_mi.mesh.duplicate() as Mesh
	var mat_map := {
		"mat_ashlar": _ashlar_mat,
		"mat_stone_coping": _mats["stone_coping"],
		"mat_stone_plinth": _mats["stone_plinth"],
		"mat_oak_timber": _mats["oak_timber"],
	}
	for si in range(cw_mesh.get_surface_count()):
		var sm := cw_mesh.surface_get_material(si)
		if sm != null and mat_map.has(sm.resource_name):
			cw_mesh.surface_set_material(si, mat_map[sm.resource_name] as Material)
	cw_tmp.free()

	var wall_arcs: Array = [
		[Vector3(-41.4, 5.2, 45.6), Vector3(-46.5, 5.2, 32.0)],
		[Vector3(-46.5, 5.2, 32.0), Vector3(-45.5, 5.4, 18.0)],
		[Vector3(-45.5, 5.4, 18.0), Vector3(-43.0, 5.8, 4.0)],
		[Vector3(-43.0, 5.8, 4.0), Vector3(-39.0, 6.8, -10.0)],
		[Vector3(-39.0, 6.8, -10.0), Vector3(-34.0, 8.2, -26.0)],
		[Vector3(-34.0, 8.2, -26.0), Vector3(-24.0, 9.2, -38.0)],
		[Vector3(-6.2, 5.2, 61.5), Vector3(6.5, 5.3, 59.5)],
		[Vector3(6.5, 5.3, 59.5), Vector3(17.0, 5.5, 50.0)],
		[Vector3(17.0, 5.5, 50.0), Vector3(23.5, 5.8, 36.0)],
		[Vector3(23.5, 5.8, 36.0), Vector3(25.5, 6.0, 22.0)],
		[Vector3(25.5, 6.0, 22.0), Vector3(25.0, 6.5, 8.0)],
		[Vector3(25.0, 6.5, 8.0), Vector3(23.5, 7.6, -8.0)],
		[Vector3(23.5, 7.6, -8.0), Vector3(18.5, 8.8, -24.0)],
		[Vector3(18.5, 8.8, -24.0), Vector3(8.0, 9.6, -38.0)],
	]
	var xfs: Array[Transform3D] = []
	for seg in wall_arcs:
		var a: Vector3 = seg[0] as Vector3
		var b: Vector3 = seg[1] as Vector3
		var mid := (a + b) * 0.5
		var d := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var w := d.length()
		var bx := d / maxf(w, 0.1)
		var bz := bx.cross(Vector3.UP).normalized()
		var basis := Basis(bx * ((w + 0.5) / 10.0), Vector3.UP, bz * 1.0)
		xfs.append(Transform3D(basis, mid))
	bd.add_child(_make_multimesh(cw_mesh, xfs, "ScenicCurtainWallRingMM", false))

func _make_multimesh(mesh: Mesh, xfs: Array, mm_name: String, cast_shadows: bool) -> MultiMeshInstance3D:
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

func _spawn_waterfall_cliff(bd: Node3D, node_name: String, pos: Vector3, fwd_dir: Vector3, scl: Vector3) -> void:
	var props: Dictionary = _kit.get("props", {})
	var wf_cliff_path := str(props.get("cliff_waterfall", ""))
	if wf_cliff_path == "":
		return
	var inst: Node3D = _load_scene(wf_cliff_path).instantiate()
	inst.name = node_name
	var fwd := Vector3(fwd_dir.x, 0.0, fwd_dir.z).normalized()
	inst.position = pos
	inst.rotation.y = atan2(fwd.x, fwd.z)
	inst.scale = scl
	var mat_map := {
		"mat_cliff_rock": _cliff_mat,
	}
	var stack: Array[Node] = [inst]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for si in range(mi.mesh.get_surface_count()):
					var sm := mi.mesh.surface_get_material(si)
					if sm != null and mat_map.has(sm.resource_name):
						mi.set_surface_override_material(si, mat_map[sm.resource_name] as Material)
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for ch in cur.get_children():
			stack.append(ch)
	bd.add_child(inst)

func _sample_baked_ground_y(baked: Dictionary, x: float, z: float) -> Variant:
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

func _add_plaza_terrace_retaining_walls(bd: Node3D) -> void:
	var ashlar_boxes: Array[Dictionary] = []
	var coping_boxes: Array[Dictionary] = []
	var tiers := [
		{
			"y_bot": 4.4,
			"y_top": 8.45,
			"parapet_h": 0.82,
			"pts": [
				Vector2(-7.8, -15.2),
				Vector2(-4.2, -13.9),
				Vector2(0.0, -14.2),
				Vector2(4.4, -13.6),
				Vector2(8.4, -12.0),
				Vector2(11.6, -9.6),
				Vector2(14.0, -6.2),
			],
		},
		{
			"y_bot": 4.4,
			"y_top": 8.45,
			"parapet_h": 0.82,
			"pts": [
				Vector2(-12.8, -12.8),
				Vector2(-14.4, -11.8),
			],
		},
		{
			"y_bot": 7.8,
			"y_top": 11.4,
			"parapet_h": 0.72,
			"pts": [
				Vector2(-2.2, -19.6),
				Vector2(2.6, -19.8),
				Vector2(7.6, -18.8),
				Vector2(12.2, -16.6),
				Vector2(16.0, -13.2),
			],
		},
	]
	for tier: Dictionary in tiers:
		var y_bot := float(tier.y_bot)
		var y_top := float(tier.y_top)
		var wall_h := y_top - y_bot
		var par_h := float(tier.parapet_h)
		var pts: Array = tier.pts
		for i in range(pts.size() - 1):
			var a2: Vector2 = pts[i]
			var b2: Vector2 = pts[i + 1]
			var seg := b2 - a2
			var slen := seg.length()
			if slen < 0.2:
				continue
			var bx := Vector3(seg.x / slen, 0.0, seg.y / slen)
			var bz := bx.cross(Vector3.UP).normalized()
			var b := Basis(bx, Vector3.UP, bz)
			var mid2 := (a2 + b2) * 0.5
			ashlar_boxes.append({"size": Vector3(slen + 0.35, wall_h, 1.35), "tf": Transform3D(b, Vector3(mid2.x, y_bot + wall_h * 0.5, mid2.y))})
			ashlar_boxes.append({"size": Vector3(slen + 0.20, 0.22, 0.52), "tf": Transform3D(b, Vector3(mid2.x, y_top + 0.16, mid2.y))})
			coping_boxes.append({"size": Vector3(slen + 0.42, 0.16, 1.56), "tf": Transform3D(b, Vector3(mid2.x, y_bot + wall_h * 0.56, mid2.y))})
			coping_boxes.append({"size": Vector3(slen + 0.48, 0.20, 1.66), "tf": Transform3D(b, Vector3(mid2.x, y_top + 0.04, mid2.y))})
			coping_boxes.append({"size": Vector3(slen + 0.36, 0.15, 0.58), "tf": Transform3D(b, Vector3(mid2.x, y_top + par_h + 0.08, mid2.y))})
			var bal_n := maxi(int(roundf((slen - 0.7) / 0.58)), 2)
			var bal_h := maxf(par_h - 0.20, 0.42)
			for bi in range(bal_n):
				var frac := (float(bi) + 0.5) / float(bal_n)
				var bp2 := a2.lerp(b2, 0.12 + 0.76 * frac)
				coping_boxes.append({"size": Vector3(0.18, bal_h, 0.22), "tf": Transform3D(b, Vector3(bp2.x, y_top + 0.24 + bal_h * 0.5, bp2.y))})
			ashlar_boxes.append({"size": Vector3(0.70, wall_h + par_h + 0.24, 1.64), "tf": Transform3D(b, Vector3(a2.x, y_bot + (wall_h + par_h + 0.24) * 0.5, a2.y))})
			coping_boxes.append({"size": Vector3(0.86, 0.18, 1.80), "tf": Transform3D(b, Vector3(a2.x, y_top + par_h + 0.28, a2.y))})
			coping_boxes.append({"size": Vector3(0.46, 0.16, 0.46), "tf": Transform3D(b, Vector3(a2.x, y_top + par_h + 0.42, a2.y))})
		var last2: Vector2 = pts[pts.size() - 1]
		ashlar_boxes.append({"size": Vector3(0.72, wall_h + par_h + 0.24, 1.64), "tf": Transform3D(Basis.IDENTITY, Vector3(last2.x, y_bot + (wall_h + par_h + 0.24) * 0.5, last2.y))})
		coping_boxes.append({"size": Vector3(0.88, 0.18, 1.80), "tf": Transform3D(Basis.IDENTITY, Vector3(last2.x, y_top + par_h + 0.28, last2.y))})
		coping_boxes.append({"size": Vector3(0.46, 0.16, 0.46), "tf": Transform3D(Basis.IDENTITY, Vector3(last2.x, y_top + par_h + 0.42, last2.y))})
	var a_mi := _make_merged_boxes_mi(ashlar_boxes, _ashlar_mat, 0.38)
	a_mi.name = "PlazaTerraceAshlar"
	a_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	bd.add_child(a_mi)
	var c_mi := _make_merged_boxes_mi(coping_boxes, _mats["stone_coping"], 0.48)
	c_mi.name = "PlazaTerraceCoping"
	c_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bd.add_child(c_mi)

	var props: Dictionary = _kit.get("props", {})
	var banner_xfs: Array[Transform3D] = []
	var banner_socket_boxes: Array[Dictionary] = []
	var lantern_xfs: Array[Transform3D] = []
	var trellis_boxes: Array[Dictionary] = []
	for tier_idx in [0, 2]:
		var tier: Dictionary = tiers[tier_idx]
		var y_top := float(tier.y_top)
		var par_h := float(tier.parapet_h)
		var pts: Array = tier.pts
		for i in range(pts.size() - 1):
			var a2: Vector2 = pts[i]
			var b2: Vector2 = pts[i + 1]
			var seg := b2 - a2
			var slen := seg.length()
			if slen < 1.0:
				continue
			var bx := Vector3(seg.x / slen, 0.0, seg.y / slen)
			var bz := bx.cross(Vector3.UP).normalized()
			if bz.z < 0.0:
				bz = -bz
			var b_out := Basis(Vector3.UP.cross(bz).normalized(), Vector3.UP, bz)
			var mid2 := (a2 + b2) * 0.5
			if (tier_idx == 0 and (i == 1 or i == 3 or i == 5)) or (tier_idx == 2 and (i == 1 or i == 3)):
				var pier_top_y := y_top + par_h + 0.36
				var bpos := Vector3(a2.x, pier_top_y - 0.14, a2.y)
				banner_xfs.append(Transform3D(b_out.scaled(Vector3(1.12, 1.16, 1.12)), bpos))
				banner_socket_boxes.append({
					"size": Vector3(0.42, 0.34, 0.42),
					"tf": Transform3D(b_out, Vector3(a2.x, pier_top_y + 0.04, a2.y)),
				})
			if i % 2 == 0:
				lantern_xfs.append(Transform3D(b_out.scaled(Vector3(0.92, 0.92, 0.92)), Vector3(a2.x, y_top + par_h + 0.48, a2.y)))
			if tier_idx == 0 and (i == 1 or i == 3):
				var t_base := Vector3(mid2.x, y_top, mid2.y) - bz * 0.95
				var t_b := Basis(bx, Vector3.UP, bz)
				for sx_off: float in [-1.45, 1.45]:
					trellis_boxes.append({"size": Vector3(0.22, 2.75, 0.22), "tf": Transform3D(t_b, t_base + bx * sx_off + Vector3(0.0, 1.38, 0.0))})
				trellis_boxes.append({"size": Vector3(3.45, 0.22, 0.28), "tf": Transform3D(t_b, t_base + Vector3(0.0, 2.72, 0.0))})
				for rib_i in range(-2, 3):
					trellis_boxes.append({"size": Vector3(0.14, 0.14, 1.45), "tf": Transform3D(t_b, t_base + bx * (float(rib_i) * 0.66) + Vector3(0.0, 2.86, 0.0))})
	if not banner_socket_boxes.is_empty():
		var bs_mi := _make_merged_boxes_mi(banner_socket_boxes, _mats["wrought_iron"], 0.85)
		bs_mi.name = "TerraceBannerSockets"
		bs_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(bs_mi)
	if not banner_xfs.is_empty():
		_spawn_batched_prop_scene(bd, str(props.get("banner", "")), banner_xfs, {}, "TerraceBannerMM", false)
	if not lantern_xfs.is_empty():
		_spawn_batched_prop_scene(bd, str(props.get("lantern", "")), lantern_xfs, {}, "TerraceLanternMM", false)
	if not trellis_boxes.is_empty():
		var t_mi := _make_merged_boxes_mi(trellis_boxes, _mats["oak_timber"], 0.55)
		t_mi.name = "TerraceTrellisTimber"
		t_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(t_mi)

func _build_scenic_backdrop(baked: Dictionary) -> void:
	if _is_town:
		TownBackdrop.build_town_backdrop(self, _kit, baked, {
			"mats": _mats,
			"scenes": _scenes,
			"terrain_mat": _terrain_mat,
			"cliff_mat": _cliff_mat,
			"ashlar_mat": _ashlar_mat,
			"wf_chute_mat": _wf_chute_mat,
			"wf_foam_mat": _wf_foam_mat,
			"house_material_map": _house_material_map(),
			"house_fade_shader": _house_fade_shader,
			"tree_canopy_mats": {
				"Emerald": _tree_emerald_mat,
				"ApricotGolden": _tree_apricot_mat,
				"Blossom": _tree_blossom_mat,
			},
			"cliff_mesh_a": _cliff_mesh_a,
			"cliff_mesh_b": _cliff_mesh_b,
			"tree_meshes": _tree_meshes,
			"bush_meshes": _bush_meshes,
			"bush_core_meshes": _bush_core_meshes,
			"bridge_pier_a_xz": _bridge_pier_a_xz,
			"bridge_pier_b_xz": _bridge_pier_b_xz,
		})
		return
	var bd_cfg: Dictionary = _kit.get("backdrop", {})
	var bd := Node3D.new()
	bd.name = "ScenicBackdrop"
	add_child(bd)

	bd.add_child(_make_valley_terrain_mi(baked))
	bd.add_child(_make_river_canyon_water_mi())
	_add_scenic_curtain_wall_ring(bd)
	_add_plaza_terrace_retaining_walls(bd)

	var fwd_w := Vector3(0.42, 0.0, 0.91).normalized()
	var fwd_e := Vector3(-0.62, 0.0, 0.78).normalized()
	var pos_w := Vector3(-62.5, 0.0, 17.5)
	var pos_e := Vector3(28.5, 0.0, 63.5)
	_spawn_waterfall_cliff(bd, "WestWaterfallCliff", pos_w, fwd_w, Vector3(1.12, 1.24, 1.08))
	_spawn_waterfall_cliff(bd, "EastWaterfallCliff", pos_e, fwd_e, Vector3(0.68, 1.15, 0.92))
	bd.add_child(_make_waterfall_cluster("WestGorgeWaterfall", Vector3(pos_w.x, 16.6, pos_w.z) + fwd_w * 3.6, fwd_w, 9.6, 16.9))
	bd.add_child(_make_waterfall_cluster("EastCliffWaterfall", Vector3(pos_e.x, 15.6, pos_e.z) + fwd_e * 3.6, fwd_e, 7.8, 15.9))

	var cliff_a_xfs: Array[Transform3D] = []
	var cliff_b_xfs: Array[Transform3D] = []
	var cliff_specs := [
		[Vector3(-76.0, 4.2, 11.0), 0.3, Vector3(1.45, 1.15, 1.35), 0],
		[Vector3(-78.5, 7.2, 23.0), 0.8, Vector3(1.38, 1.12, 1.30), 0],
		[Vector3(-57.5, 4.4, 12.0), 1.4, Vector3(1.18, 1.04, 1.14), 1],
		[Vector3(-72.0, 1.2, 32.5), 0.8, Vector3(1.32, 1.04, 1.26), 0],
		[Vector3(-52.5, -0.8, 36.0), 2.1, Vector3(1.05, 0.92, 1.05), 1],
		[Vector3(-51.5, -0.9, 48.0), 1.1, Vector3(0.95, 0.86, 0.95), 0],
		[Vector3(-62.0, -0.6, 56.0), 2.7, Vector3(1.15, 0.96, 1.15), 1],
		[Vector3(-56.0, -1.0, 72.0), 0.5, Vector3(0.95, 0.52, 1.05), 0],
		[Vector3(-4.0, -1.1, 62.5), 0.7, Vector3(1.15, 0.48, 0.95), 0],
		[Vector3(36.0, 6.4, 56.0), 2.4, Vector3(1.38, 1.14, 1.26), 0],
		[Vector3(33.5, 4.2, 70.0), 0.4, Vector3(1.40, 1.12, 1.32), 0],
		[Vector3(41.0, 5.5, 74.0), 1.3, Vector3(1.50, 1.16, 1.42), 1],
		[Vector3(26.5, 2.0, 82.0), 2.1, Vector3(1.40, 1.08, 1.32), 1],
		[Vector3(35.0, 3.5, 88.0), 0.7, Vector3(1.55, 1.18, 1.42), 0],
		[Vector3(46.0, 5.2, 84.0), 1.9, Vector3(1.62, 1.20, 1.48), 1],
		[Vector3(46.0, 8.0, 72.0), 0.9, Vector3(1.58, 1.18, 1.44), 0],
		[Vector3(54.0, 7.2, 82.0), 2.5, Vector3(1.66, 1.20, 1.50), 1],
		[Vector3(-19.5, -0.78, 63.5), 0.4, Vector3(0.84, 0.28, 0.76), 0],
		[Vector3(-16.2, -0.92, 64.8), 1.9, Vector3(0.58, 0.22, 0.54), 1],
		[Vector3(-4.5, -0.76, 64.2), 1.5, Vector3(0.92, 0.30, 0.82), 1],
		[Vector3(6.5, -0.74, 65.5), 2.4, Vector3(0.88, 0.28, 0.78), 0],
		[Vector3(-49.5, -0.82, 57.5), 1.1, Vector3(0.82, 0.28, 0.74), 1],
		[Vector3(-16.0, -0.78, 93.0), 1.6, Vector3(1.06, 0.34, 0.94), 0],
		[Vector3(-2.0, -0.76, 97.5), 2.8, Vector3(1.14, 0.36, 1.02), 1],
		[Vector3(14.0, -0.74, 100.5), 0.6, Vector3(1.18, 0.38, 1.06), 0],
		[Vector3(-48.0, -0.78, 99.0), 2.0, Vector3(1.04, 0.34, 0.98), 1],
		[Vector3(-64.2, -0.42, 27.8), 0.9, Vector3(0.54, 0.26, 0.48), 0],
		[Vector3(-53.2, -0.46, 25.0), 2.2, Vector3(0.48, 0.24, 0.44), 1],
		[Vector3(-56.8, -0.50, 31.6), 1.4, Vector3(0.42, 0.20, 0.40), 0],
		[Vector3(17.5, -0.44, 68.5), 1.2, Vector3(0.56, 0.28, 0.50), 1],
		[Vector3(26.8, -0.42, 74.2), 2.6, Vector3(0.52, 0.26, 0.48), 0],
		[Vector3(20.6, -0.50, 76.0), 0.4, Vector3(0.44, 0.22, 0.42), 1],
	]
	for cs in cliff_specs:
		var xf := Transform3D(Basis(Vector3.UP, float(cs[1])).scaled(cs[2] as Vector3), cs[0] as Vector3)
		if int(cs[3]) == 0:
			cliff_a_xfs.append(xf)
		else:
			cliff_b_xfs.append(xf)
	if _cliff_mesh_a != null and not cliff_a_xfs.is_empty():
		bd.add_child(_make_multimesh(_cliff_mesh_a, cliff_a_xfs, "ScenicCliffsA", false))
	if _cliff_mesh_b != null and not cliff_b_xfs.is_empty():
		bd.add_child(_make_multimesh(_cliff_mesh_b, cliff_b_xfs, "ScenicCliffsB", false))

	var boat: Node3D = _load_scene(str(_kit.props.sailboat)).instantiate()
	boat.position = Vector3(-3.0, 0.0, 86.0)
	boat.rotation_degrees = Vector3(0.0, 58.0, 0.0)
	boat.scale = Vector3(0.88, 0.88, 0.88)
	_disable_shadows_recursive(boat)
	bd.add_child(boat)

	var plinth_boxes: Array[Dictionary] = []
	var landmark_avoid_xz: Array[Vector2] = [Vector2(-7.0, -68.0)]

	var sanc_path := str(bd_cfg.get("sanctuary_landmark", ""))
	if sanc_path != "":
		var sanc: Node3D = _load_scene(sanc_path).instantiate()
		var sanc_pos_xz := Vector2(-7.0, -68.0)
		var sanc_rot := Basis(Vector3.UP, deg_to_rad(18.0))
		var sanc_min_y := _valley_height(sanc_pos_xz.x, sanc_pos_xz.y)
		var sanc_max_y := sanc_min_y
		for sx_o: float in [-6.1, 6.1]:
			for sz_o: float in [-6.8, 7.2]:
				var wp := Vector3(sanc_pos_xz.x, 0.0, sanc_pos_xz.y) + sanc_rot * Vector3(sx_o, 0.0, sz_o)
				var cy := _valley_height(wp.x, wp.z)
				sanc_min_y = minf(sanc_min_y, cy)
				sanc_max_y = maxf(sanc_max_y, cy)
		var sy := lerpf(sanc_min_y, sanc_max_y, 0.35) - 0.45
		var sanc_plinth_min_y := sanc_min_y
		for sx_o: float in [-8.6, 0.0, 8.6]:
			for sz_o: float in [-9.6, 0.0, 9.6]:
				var wp := Vector3(sanc_pos_xz.x, 0.0, sanc_pos_xz.y) + sanc_rot * Vector3(sx_o, 0.0, sz_o)
				sanc_plinth_min_y = minf(sanc_plinth_min_y, _valley_height(wp.x, wp.z))
		sanc.position = Vector3(sanc_pos_xz.x, sy, sanc_pos_xz.y)
		sanc.rotation_degrees = Vector3(0.0, 18.0, 0.0)
		sanc.scale = Vector3(1.12, 1.12, 1.12)
		_disable_shadows_recursive(sanc)
		bd.add_child(sanc)
		var sanc_ped_bot := minf(sanc_plinth_min_y - 5.5, sy - 16.0)
		var sanc_ped_h := maxf(sy - sanc_ped_bot + 0.55, 12.0)
		var sanc_off := sanc_rot * Vector3(0.0, 0.0, 0.22)
		plinth_boxes.append({
			"size": Vector3(14.6, sanc_ped_h, 16.5),
			"tf": Transform3D(sanc_rot, Vector3(sanc_pos_xz.x, sy + 0.28 - sanc_ped_h * 0.5, sanc_pos_xz.y) + sanc_off),
		})
		plinth_boxes.append({
			"size": Vector3(16.2, sanc_ped_h * 0.88, 18.1),
			"tf": Transform3D(sanc_rot, Vector3(sanc_pos_xz.x, sanc_ped_bot + sanc_ped_h * 0.44, sanc_pos_xz.y) + sanc_off),
		})

	var wm_path := str(bd_cfg.get("windmill_tower", ""))
	if wm_path != "":
		var wm_specs := [
			[Vector2(-29.5, -41.5), 22.0, 1.06],
			[Vector2(24.0, -41.5), -28.0, 1.02],
		]
		var wm_xfs: Array[Transform3D] = []
		for ws in wm_specs:
			var wxz: Vector2 = ws[0] as Vector2
			var wyaw := deg_to_rad(float(ws[1]))
			var wsc := float(ws[2])
			var wmin_y := _valley_height(wxz.x, wxz.y)
			var wmax_y := wmin_y
			for dx_o: float in [-3.6, 3.6]:
				for dz_o: float in [-3.6, 3.6]:
					var cy := _valley_height(wxz.x + dx_o, wxz.y + dz_o)
					wmin_y = minf(wmin_y, cy)
					wmax_y = maxf(wmax_y, cy)
			var wy := maxf(8.4, lerpf(wmin_y, wmax_y, 0.45))
			var wb := Basis(Vector3.UP, wyaw)
			wm_xfs.append(Transform3D(wb.scaled(Vector3(wsc, wsc, wsc)), Vector3(wxz.x, wy, wxz.y)))
			landmark_avoid_xz.append(wxz)
			var skirt_bot := wy - 5.5 * wsc
			if skirt_bot > wmin_y - 1.5:
				var pad_bot := wmin_y - 2.6
				var pad_h := maxf(wy - 2.2 - pad_bot, 4.5)
				plinth_boxes.append({
					"size": Vector3(7.4 * wsc, pad_h, 7.4 * wsc),
					"tf": Transform3D(wb, Vector3(wxz.x, wy - 2.2 - pad_h * 0.5, wxz.y)),
				})
		_spawn_batched_prop_scene(bd, wm_path, wm_xfs, _house_material_map(), "ScenicWindmillsMM", false)

	var outer_paths: Array = bd_cfg.get("outer_houses", [])
	var house_specs := [
		[Vector3(-26.0, 8.2, -27.5), 22.0, 0],
		[Vector3(-16.0, 8.4, -32.0), -10.0, 1],
		[Vector3(-4.0, 8.2, -32.5), 14.0, 2],
		[Vector3(-33.0, 7.8, -18.0), 52.0, 1],
		[Vector3(-22.0, 10.6, -40.0), 8.0, 2],
		[Vector3(-8.0, 10.8, -42.0), -6.0, 4],
		[Vector3(13.5, 5.4, 24.0), -110.0, 0],
		[Vector3(10.5, 5.4, 34.5), -114.0, 3],
		[Vector3(5.5, 5.4, 46.0), -135.0, 1],
		[Vector3(-3.5, 5.4, 52.0), -155.0, 4],
		[Vector3(14.5, 5.6, 12.0), -98.0, 2],
		[Vector3(15.5, 6.2, -2.0), -86.0, 0],
		[Vector3(-35.5, 5.4, 38.0), 115.0, 3],
		[Vector3(-36.5, 5.4, 26.0), 82.0, 2],
		[Vector3(-34.0, 5.8, 12.0), 74.0, 4],
		[Vector3(-31.5, 6.4, -2.0), 66.0, 0],
		[Vector3(-15.0, 13.4, -50.0), 4.0, 2],
		[Vector3(-2.0, 13.8, -52.0), -8.0, 0],
	]
	if not outer_paths.is_empty():
		var by_idx: Dictionary = {}
		for hs in house_specs:
			var hi := int(hs[2]) % outer_paths.size()
			var hpos: Vector3 = hs[0] as Vector3
			var rb := Basis(Vector3.UP, deg_to_rad(float(hs[1])))
			var bg = _sample_baked_ground_y(baked, hpos.x, hpos.z)
			var c_min := _valley_height(hpos.x, hpos.z)
			var c_max := c_min
			for cx_o: float in [-3.6, 3.6]:
				for cz_o: float in [-3.1, 3.1]:
					var wp := hpos + rb * Vector3(cx_o, 0.0, cz_o)
					var cbg = _sample_baked_ground_y(baked, wp.x, wp.z)
					var cy := float(cbg) if cbg != null else _valley_height(wp.x, wp.z)
					c_min = minf(c_min, cy)
					c_max = maxf(c_max, cy)
			if bg == null:
				hpos.y = maxf(hpos.y, lerpf(c_min, c_max, 0.35) + 0.15)
			else:
				hpos.y = maxf(hpos.y, float(bg) + 0.05)
			if not by_idx.has(hi):
				by_idx[hi] = []
			(by_idx[hi] as Array).append(Transform3D(rb, hpos))
			landmark_avoid_xz.append(Vector2(hpos.x, hpos.z))
			var ped_bot := minf(c_min - 4.8, hpos.y - 9.5)
			var ped_h := maxf(hpos.y - ped_bot + 0.30, 5.8)
			plinth_boxes.append({"size": Vector3(6.8, ped_h, 5.6), "tf": Transform3D(rb, hpos + Vector3(0.0, 0.15 - ped_h * 0.5, 0.0))})
		for hi_key in by_idx:
			var hi := int(hi_key)
			var tmp: Node = _load_scene(str(outer_paths[hi])).instantiate()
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
				_bind_mesh_house_materials(omesh)
				bd.add_child(_make_multimesh(omesh, by_idx[hi] as Array, "OuterHouseMM_%d" % hi, false))
			tmp.free()
	if not plinth_boxes.is_empty():
		var pmi := _make_merged_boxes_mi(plinth_boxes, _mats["stone_plinth"], 0.34)
		pmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bd.add_child(pmi)

	var inner_grove_pts: Array[Vector3] = [
		Vector3(-41.0, 4.6, 36.0), Vector3(-39.0, 4.8, 16.0), Vector3(-29.0, 5.0, -2.0),
		Vector3(-30.0, 8.2, -24.0), Vector3(-19.0, 8.6, -36.0), Vector3(-5.0, 8.6, -36.0),
		Vector3(11.0, 8.4, -32.0), Vector3(21.0, 8.0, -24.0), Vector3(22.0, 5.2, -8.0),
		Vector3(18.0, 5.2, 34.0), Vector3(13.5, 5.2, 46.0), Vector3(-47.5, 4.6, 34.0),
		Vector3(-25.0, 5.0, -9.0),
	]
	var woodland_belts: Array = [
		[Vector2(-48.0, -56.0), Vector2(36.0, -56.0), 12.0, 62, "north_mixed"],
		[Vector2(-46.0, -74.0), Vector2(40.0, -76.0), 14.0, 68, "north_apricot"],
		[Vector2(-28.0, -92.0), Vector2(38.0, -96.0), 14.0, 44, "north_mixed"],
		[Vector2(-106.0, -52.0), Vector2(-62.0, -14.0), 16.0, 64, "west_apricot"],
		[Vector2(-92.0, -32.0), Vector2(-58.0, 4.0), 14.0, 52, "west_birch"],
		[Vector2(-114.0, -8.0), Vector2(-86.0, 68.0), 18.0, 68, "west_emerald"],
		[Vector2(-88.0, 34.0), Vector2(-66.0, 86.0), 14.0, 54, "west_mixed"],
		[Vector2(30.0, -34.0), Vector2(38.0, 44.0), 9.0, 32, "east_emerald"],
		[Vector2(34.0, -72.0), Vector2(78.0, -56.0), 16.0, 54, "east_birch"],
		[Vector2(38.0, -44.0), Vector2(74.0, -8.0), 16.0, 58, "east_apricot"],
		[Vector2(42.0, -10.0), Vector2(72.0, 36.0), 16.0, 58, "east_emerald"],
		[Vector2(40.0, 32.0), Vector2(76.0, 78.0), 16.0, 62, "east_mixed"],
		[Vector2(76.0, -76.0), Vector2(118.0, -38.0), 18.0, 48, "east_emerald"],
		[Vector2(76.0, -30.0), Vector2(110.0, 22.0), 18.0, 52, "east_birch"],
		[Vector2(68.0, 22.0), Vector2(102.0, 72.0), 18.0, 50, "east_apricot"],
		[Vector2(-46.0, 122.0), Vector2(18.0, 126.0), 10.0, 24, "south_emerald"],
	]
	var cliff_avoid_xz: Array[Vector2] = [Vector2(pos_w.x, pos_w.z), Vector2(pos_e.x, pos_e.z)]
	for cs in cliff_specs:
		var cp: Vector3 = cs[0] as Vector3
		cliff_avoid_xz.append(Vector2(cp.x, cp.z))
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
	var grove_bush_xfs: Array[Transform3D] = []
	for idx in range(inner_grove_pts.size()):
		var pt := inner_grove_pts[idx]
		var arch := "Blossom" if idx == 6 else arch_cycle[idx % arch_cycle.size()]
		var sc := 0.72 + float((idx * 7) % 5) * 0.11
		var sx_mul := 1.0
		var sy_mul := 0.92 + float((idx * 5) % 4) * 0.06
		var yaw := float(idx) * 1.37
		var lean_z := 0.0
		var lean_x := 0.0
		if idx == 2:
			arch = "CypressSpire"
			sc = 1.24
			sx_mul = 0.94
			sy_mul = 1.16
			yaw = 0.65
			lean_z = deg_to_rad(2.8)
		elif idx == 12:
			arch = "CypressSpireDeep"
			sc = 0.86
			sx_mul = 1.08
			sy_mul = 0.92
			yaw = 3.85
			lean_z = deg_to_rad(-2.4)
			lean_x = deg_to_rad(1.8)
		var b := Basis(Vector3.UP, yaw) * Basis(Vector3.FORWARD, lean_z) * Basis(Vector3.RIGHT, lean_x)
		var xf := Transform3D(b.scaled(Vector3(sc * sx_mul, sc * sy_mul, sc * sx_mul)), pt)
		(grove_by_arch[arch] as Array).append(xf)

	var copse_rng := RandomNumberGenerator.new()
	copse_rng.seed = 306028
	var placed_woodland_xz: Array[Vector2] = []
	for bi_belt in range(woodland_belts.size()):
		var b_spec: Array = woodland_belts[bi_belt]
		var p_start: Vector2 = b_spec[0] as Vector2
		var p_end: Vector2 = b_spec[1] as Vector2
		var half_w: float = float(b_spec[2])
		var count: int = int(b_spec[3])
		var belt_theme: String = str(b_spec[4])
		var seg := p_end - p_start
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
				var lat := copse_rng.randf_range(-half_w, half_w)
				if attempt > 0:
					lat += copse_rng.randf_range(-5.0, 5.0)
				var xz := p_start.lerp(p_end, t_j) + seg_perp * lat + seg_dir * (copse_rng.randf_range(-3.5, 3.5) if attempt > 0 else 0.0)
				var vy := _valley_height(xz.x, xz.y)
				if vy <= 3.0 or _slice_interior_mask(xz.x, xz.y) > 0.05:
					continue
				var grad := Vector2(
					_valley_height(xz.x + 1.5, xz.y) - _valley_height(xz.x - 1.5, xz.y),
					_valley_height(xz.x, xz.y + 1.5) - _valley_height(xz.x, xz.y - 1.5)
				).length() / 3.0
				if grad > 0.74:
					continue
				var blocked := false
				for ca in cliff_avoid_xz:
					if xz.distance_to(ca) < 8.5:
						blocked = true
						break
				if blocked:
					continue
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
						min_vy = minf(min_vy, _valley_height(xz.x + ox, xz.y + oz))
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
			if belt_theme.ends_with("apricot"):
				arch = "ApricotGolden" if grove_wave > -0.25 else ("BirchSlender" if grove_wave > -0.75 else "Emerald")
			elif belt_theme.ends_with("birch"):
				arch = "BirchSlender" if grove_wave > -0.15 else ("Emerald" if grove_wave > -0.75 else "ApricotGolden")
			elif belt_theme.ends_with("emerald"):
				arch = "Emerald" if grove_wave > -0.35 else "CypressSpire"
			else:
				if grove_wave > 0.65:
					arch = "ApricotGolden"
				elif grove_wave > 0.15:
					arch = "BirchSlender"
				elif grove_wave > -0.45:
					arch = "Emerald"
				else:
					arch = "CypressSpire"
			var tier_roll := copse_rng.randf()
			var sc := copse_rng.randf_range(1.52, 2.05) if tier_roll < 0.34 else (copse_rng.randf_range(1.16, 1.56) if tier_roll < 0.74 else copse_rng.randf_range(0.95, 1.22))
			var xz_mul := copse_rng.randf_range(1.16, 1.32) if (arch == "Emerald" or arch == "ApricotGolden") else copse_rng.randf_range(0.98, 1.14)
			var sy_mul := copse_rng.randf_range(0.92, 1.14)
			var yaw := copse_rng.randf() * TAU
			var root_sink := 1.60 + chosen_grad * 1.65
			(grove_by_arch[arch] as Array).append(
				Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(sc * xz_mul, sc * sy_mul, sc * xz_mul)), Vector3(chosen_xz.x, chosen_vy - root_sink, chosen_xz.y))
			)
			if chosen_grad <= 0.42 and tier_roll < 0.45:
				for bi in range(2):
					var ba := yaw + float(bi) * 2.4 + copse_rng.randf_range(-0.35, 0.35)
					var br := copse_rng.randf_range(0.95, 1.85)
					var bxz := chosen_xz + Vector2(cos(ba) * br, sin(ba) * br)
					var by_raw := _valley_height(bxz.x, bxz.y)
					if by_raw <= 2.6 or _slice_interior_mask(bxz.x, bxz.y) > 0.05:
						continue
					var bsc := copse_rng.randf_range(1.35, 2.05)
					grove_bush_xfs.append(Transform3D(Basis(Vector3.UP, ba).scaled(Vector3(bsc * 1.22, bsc * 0.84, bsc * 1.22)), Vector3(bxz.x, by_raw - 0.42, bxz.y)))
	var deep_xfs: Array = grove_by_arch["CypressSpireDeep"] as Array
	if not deep_xfs.is_empty():
		(grove_by_arch["CypressSpire"] as Array).append_array([])
		var cy_trunks: Array = (grove_by_arch["CypressSpire"] as Array).duplicate()
		cy_trunks.append_array(deep_xfs)
		if _tree_meshes.has("CypressSpire_Trunk"):
			bd.add_child(_make_multimesh(_tree_meshes["CypressSpire_Trunk"] as Mesh, cy_trunks, "GroveCypressSpireTrunkMM", false))
		if _tree_meshes.has("CypressSpireDeep_LeafCards"):
			bd.add_child(_make_multimesh(_tree_meshes["CypressSpireDeep_LeafCards"] as Mesh, deep_xfs, "GroveCypressSpireDeepLeafMM", false))
	for arch_key: String in grove_by_arch:
		if arch_key == "CypressSpireDeep":
			continue
		var xfs: Array = grove_by_arch[arch_key] as Array
		if xfs.is_empty():
			continue
		var tk := arch_key + "_Trunk"
		var kk := arch_key + "_Core"
		var ck := arch_key + "_LeafCards"
		if _tree_meshes.has(tk) and not (arch_key == "CypressSpire" and not deep_xfs.is_empty()):
			bd.add_child(_make_multimesh(_tree_meshes[tk] as Mesh, xfs, "Grove%sTrunkMM" % arch_key, false))
		if _tree_meshes.has(kk):
			bd.add_child(_make_multimesh(_tree_meshes[kk] as Mesh, xfs, "Grove%sCoreMM" % arch_key, false))
		if _tree_meshes.has(ck):
			bd.add_child(_make_multimesh(_tree_meshes[ck] as Mesh, xfs, "Grove%sLeafMM" % arch_key, false))
	if not grove_bush_xfs.is_empty() and not _bush_meshes.is_empty():
		if not _bush_core_meshes.is_empty() and _bush_core_meshes[0] != null:
			bd.add_child(_make_multimesh(_bush_core_meshes[0], grove_bush_xfs, "GroveBasalBushCoreMM", false))
		bd.add_child(_make_multimesh(_bush_meshes[0], grove_bush_xfs, "GroveBasalBushLeafMM", false))

func _make_merged_boxes_mi(boxes: Array[Dictionary], mat: Material, rate: float) -> MeshInstance3D:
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

func _make_box_mi(size: Vector3, mat: Material, rate: float) -> MeshInstance3D:
	var bm := BoxMesh.new()
	bm.size = size
	var mi := MeshInstance3D.new()
	mi.mesh = bm
	_rebuild_mesh_box_uv(mi, mat, rate, 0.86, 1.0)
	return mi
