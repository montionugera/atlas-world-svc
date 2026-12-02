extends SceneTree

const OUT_DIR := "/tmp/maro-v3-finish-renders"
const SCENE_PATH := "res://scenes/towns/maro_bell_v3_slice_finish.tscn"

var town: Node
var cam: Camera3D

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute(OUT_DIR)
	town = load(SCENE_PATH).instantiate()
	root.add_child(town)
	run()

func _wait_frames(n: int) -> void:
	for i in range(n):
		await process_frame

func _capture(filename: String) -> Image:
	await _wait_frames(4)
	await RenderingServer.frame_post_draw
	var img := root.get_viewport().get_texture().get_image()
	img.save_jpg(OUT_DIR + "/" + filename, 0.90)
	return img

func _shoot_cam(filename: String, pos: Vector3, target: Vector3, fov := 50.0) -> void:
	cam.current = true
	cam.fov = fov
	cam.global_position = pos
	cam.look_at(target, Vector3.UP)
	await _capture(filename)
	print("[FinishVerify] saved ", filename)

func _count_finish_visuals(geo: Node) -> Dictionary:
	var counts := {"buildings": 0, "gates_walls": 0, "trees": 0, "bed_shrubs": 0}
	for ch in geo.get_children():
		if ch is StaticBody3D:
			var kind := str(ch.get_meta("kind", ""))
			if kind == "mass" and ch.get_node_or_null("finish_visual") != null:
				var role := str(ch.get_meta("finish_role", ""))
				if role == "building":
					counts.buildings += 1
				elif role == "gate_wall":
					counts.gates_walls += 1
				else:
					var mi := ch.get_node_or_null("mesh") as MeshInstance3D
					if mi != null and not mi.visible:
						counts.buildings += 1
					else:
						counts.gates_walls += 1
			elif kind == "tree" and ch.get_node_or_null("finish_visual") != null:
				counts.trees += 1
			elif kind == "bed" and ch.get_node_or_null("bed_shrubs") != null:
				counts.bed_shrubs += ch.get_node("bed_shrubs").get_child_count()
	return counts

func run() -> void:
	await _wait_frames(10)
	var geo := town.get_node("Geometry")
	var counts := _count_finish_visuals(geo)
	print("[FinishVerify] finish_visual counts=", JSON.stringify(counts))

	town.set("CameraFade", "off")
	town.call("SettleCamera", 2.72, 24, 1.0 / 120.0)
	await _wait_frames(6)

	cam = Camera3D.new()
	cam.name = "VerifyCam"
	cam.near = 0.15
	cam.far = 750.0
	town.add_child(cam)

	await _shoot_cam("F01_SliceAerial.jpg", Vector3(-76.0, 56.0, 128.0), Vector3(-20.0, 6.0, 34.0), 46.0)
	await _shoot_cam("F02_SouthGateApproach.jpg", Vector3(-37.8, 6.0, 84.5), Vector3(-25.0, 8.2, 56.0), 50.0)
	await _shoot_cam("F03_BridgeAndRiver.jpg", Vector3(-56.0, 7.2, 82.0), Vector3(-29.0, 3.8, 66.0), 52.0)
	await _shoot_cam("F04_AvenueWalkAndTrees.jpg", Vector3(-21.0, 7.6, 49.0), Vector3(-9.0, 7.2, 18.0), 50.0)
	await _shoot_cam("F05_PlazaAndStairToTerrace.jpg", Vector3(6.5, 11.4, 7.8), Vector3(-9.5, 6.8, -12.0), 50.0)
	await _shoot_cam("F07_EyeLevelGrassBedTree.jpg", Vector3(-17.6, 7.1, 35.2), Vector3(-10.8, 6.5, 36.8), 48.0)
	await _shoot_cam("F08_EyeLevelPlazaFountain.jpg", Vector3(-5.8, 7.2, 7.2), Vector3(0.4, 6.3, -0.4), 48.0)
	await _shoot_cam("F09_FountainCloseup.jpg", Vector3(-2.6, 7.5, 2.8), Vector3(0.2, 6.1, -0.2), 45.0)

	var play_cam := town.get_node_or_null("PlayCam") as Camera3D
	var fade_ok := false
	var fade_max_transparency := 0.0
	var fade_body_name := ""
	if play_cam != null:
		cam.current = false
		play_cam.current = true
		var player := town.get_node("PlayerD") as CharacterBody3D
		player.global_position = Vector3(-9.8, 5.25, 22.0)
		player.velocity = Vector3.ZERO
		town.set("CameraFade", "proximity")
		town.call("SettleCamera", 1.38, 72, 1.0 / 120.0)
		await _capture("F06_CameraFadeCheck.jpg")
		print("[FinishVerify] saved F06_CameraFadeCheck.jpg")
		var alphas: Dictionary = town.call("FadingAlphas")
		for k in alphas:
			var tr := 1.0 - float(alphas[k])
			if tr > fade_max_transparency:
				fade_max_transparency = tr
				fade_body_name = str(k)
		fade_ok = fade_max_transparency >= 0.55

	var gpu_samples: Array[float] = []
	var draw_calls := 0
	var primitives := 0
	town.set("CameraFade", "off")
	cam.current = true
	cam.global_position = Vector3(-21.0, 7.6, 49.0)
	cam.look_at(Vector3(-9.0, 7.2, 18.0), Vector3.UP)
	RenderingServer.viewport_set_measure_render_time(root.get_viewport_rid(), true)
	await _wait_frames(8)
	for i in range(24):
		await process_frame
		var ms := RenderingServer.viewport_get_measured_render_time_gpu(root.get_viewport_rid())
		if ms > 0.0:
			gpu_samples.append(ms)
		draw_calls = maxi(draw_calls, int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)))
		primitives = maxi(primitives, int(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)))
	gpu_samples.sort()
	var gpu_med := gpu_samples[gpu_samples.size() / 2] if not gpu_samples.is_empty() else 0.0

	var ok_counts: bool = counts.buildings == 7 and counts.gates_walls == 10 and counts.trees == 4 and counts.bed_shrubs >= 4
	var ok_perf: bool = gpu_med <= 10.0 and draw_calls <= 350
	print("[FinishVerify] fade_ok=%s body=%s transparency=%.2f" % [str(fade_ok), fade_body_name, fade_max_transparency])
	print("[FinishVerify] gpu_med_ms=%.2f (<=10.0) draw_calls=%d (<=350) primitives=%d" % [gpu_med, draw_calls, primitives])
	if ok_counts and fade_ok and ok_perf:
		print("[FinishVerify] VERDICT PASS")
		quit(0)
	else:
		print("[FinishVerify] VERDICT FAIL ok_counts=%s fade_ok=%s ok_perf=%s" % [str(ok_counts), str(fade_ok), str(ok_perf)])
		quit(1)
