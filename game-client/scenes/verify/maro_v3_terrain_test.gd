extends Node3D

const TERRAIN_SHADER_PATH := "res://assets/shaders/maro_v3_terrain_splat.gdshader"
const RIVER_SHADER_PATH := "res://assets/shaders/maro_v3_river.gdshader"
const OUT_DIR := "/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v3/terrain_check"

func _ready() -> void:
	var terrain_shader := load(TERRAIN_SHADER_PATH) as Shader
	var river_shader := load(RIVER_SHADER_PATH) as Shader
	if terrain_shader == null or river_shader == null:
		push_error("[MaroV3TerrainTest] Missing shader resource")
		get_tree().quit(1)
		return

	var terrain_mat := ShaderMaterial.new()
	terrain_mat.shader = terrain_shader

	var river_mat := ShaderMaterial.new()
	river_mat.shader = river_shader
	river_mat.set_shader_parameter("water_mode", 0)

	var wf_mat := ShaderMaterial.new()
	wf_mat.shader = river_shader
	wf_mat.set_shader_parameter("water_mode", 1)

	var foam_mat := ShaderMaterial.new()
	foam_mat.shader = river_shader
	foam_mat.set_shader_parameter("water_mode", 2)

	var terrain_root := get_node_or_null("TerrainRoot")
	var water_root := get_node_or_null("WaterRoot")
	if terrain_root == null or water_root == null:
		push_error("[MaroV3TerrainTest] Missing TerrainRoot or WaterRoot")
		get_tree().quit(1)
		return

	var terrain_meshes := _collect_meshes(terrain_root)
	for mi in terrain_meshes:
		mi.material_override = terrain_mat

	var water_meshes := _collect_meshes(water_root)
	for mi in water_meshes:
		var n := mi.name.to_lower()
		if "waterfall" in n:
			mi.material_override = wf_mat
		elif "foam" in n:
			mi.material_override = foam_mat
		else:
			mi.material_override = river_mat

	print("[MaroV3TerrainTest] Applied shaders: terrain_meshes=%d water_meshes=%d" % [terrain_meshes.size(), water_meshes.size()])

	DirAccess.make_dir_recursive_absolute(OUT_DIR)
	var vp := SubViewport.new()
	vp.name = "CaptureVP"
	vp.size = Vector2i(1280, 720)
	vp.own_world_3d = false
	vp.msaa_3d = Viewport.MSAA_4X
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(vp)

	var cam := Camera3D.new()
	cam.current = true
	cam.near = 0.25
	cam.far = 900.0
	vp.add_child(cam)

	await _render_shot(vp, cam, Vector3(-34.0, 52.0, 108.0), Vector3(0.0, 5.5, -14.0), 54.0, OUT_DIR + "/terrain_overview.png")
	await _render_shot(vp, cam, Vector3(-28.0, 11.5, 44.0), Vector3(1.0, 3.2, -1.5), 58.0, OUT_DIR + "/terrain_shore_road.png")

	print("[MaroV3TerrainTest] VERDICT PASS")
	get_tree().quit(0)

func _collect_meshes(root: Node) -> Array[MeshInstance3D]:
	var out: Array[MeshInstance3D] = []
	for child in root.get_children():
		if child is MeshInstance3D:
			out.append(child)
		out.append_array(_collect_meshes(child))
	return out

func _render_shot(vp: SubViewport, cam: Camera3D, pos: Vector3, target: Vector3, fov: float, path: String) -> void:
	cam.fov = fov
	cam.look_at_from_position(pos, target, Vector3.UP)
	for _i in range(4):
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var img := vp.get_texture().get_image()
	var err := img.save_png(path)
	if err != OK:
		push_error("[MaroV3TerrainTest] Failed saving PNG: %s (%d)" % [path, err])
		get_tree().quit(1)
	else:
		print("[MaroV3TerrainTest] Saved %s (%dx%d)" % [path, img.get_width(), img.get_height()])
