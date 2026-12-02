extends SceneTree

const PropColliders = preload("res://src/World/TownV3PropColliders.gd")
const OUT_DIR := "/tmp/maro-v3-town-renders"
const SCENE_PATH := "res://scenes/towns/maro_bell_v3_town_finish.tscn"

var town: Node
var cam: Camera3D
var max_draw_calls := 0
var max_primitives := 0

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute(OUT_DIR)
	town = load(SCENE_PATH).instantiate()
	root.add_child(town)
	run()

func _wait_frames(n: int) -> void:
	for i in range(n):
		await process_frame

func _sample_perf() -> void:
	max_draw_calls = maxi(max_draw_calls, int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)))
	max_primitives = maxi(max_primitives, int(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)))

func _capture(filename: String) -> Image:
	await _wait_frames(4)
	await RenderingServer.frame_post_draw
	_sample_perf()
	var img := root.get_viewport().get_texture().get_image()
	img.save_jpg(OUT_DIR + "/" + filename, 0.90)
	return img

func _shoot_cam(filename: String, pos: Vector3, target: Vector3, fov := 50.0) -> void:
	cam.current = true
	cam.fov = fov
	cam.global_position = pos
	cam.look_at(target, Vector3.UP)
	await _capture(filename)
	print("[TownFinishVerify] saved ", filename, " draw_calls=", int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)))

func _count_finish_visuals(geo: Node, finish: Node) -> Dictionary:
	var counts := {"buildings": 0, "gates_walls": 0, "plaza_fountains": 0, "trees": 0, "beds": 0, "bed_shrubs": 0}
	for ch in geo.get_children():
		if ch is StaticBody3D:
			var kind := str(ch.get_meta("kind", ""))
			if kind == "mass" and ch.get_node_or_null("finish_visual") != null:
				var role := str(ch.get_meta("finish_role", ""))
				if role == "building":
					counts.buildings += 1
				elif role == "gate_wall":
					counts.gates_walls += 1
				elif role == "plaza_fountain":
					counts.plaza_fountains += 1
			elif kind == "tree" and ch.get_node_or_null("finish_visual") != null:
				counts.trees += 1
			elif kind == "bed":
				counts.beds += 1
				if ch.get_node_or_null("bed_shrubs") != null:
					counts.bed_shrubs += ch.get_node("bed_shrubs").get_child_count()
	var batched := finish.get_node_or_null("BatchedMasonry")
	if batched != null:
		for ch in batched.get_children():
			if ch is MultiMeshInstance3D and ch.name.begins_with("BatchedBedBushLeaf_") and ch.multimesh != null:
				counts.bed_shrubs += ch.multimesh.instance_count
	return counts

func _verify_prop_colliders(finish: Node, baked: Dictionary, kit: Dictionary) -> Dictionary:
	var pc_root := finish.find_child("PropColliders", true, false)
	var total := 0
	var layer_ok := true
	var kind_ok := true
	var height_ok := true
	if pc_root != null:
		for ch in pc_root.get_children():
			if ch is StaticBody3D:
				total += 1
				var body := ch as StaticBody3D
				if body.collision_layer != 1 or body.collision_mask != 0:
					layer_ok = false
				if str(body.get_meta("kind", "")) != "prop" or body.has_meta("height_kind"):
					kind_ok = false
				for s_ch in body.get_children():
					if s_ch is CollisionShape3D:
						var cs := s_ch as CollisionShape3D
						var half_h := 0.0
						if cs.shape is BoxShape3D:
							half_h = (cs.shape as BoxShape3D).size.y * 0.5
						elif cs.shape is CylinderShape3D:
							half_h = (cs.shape as CylinderShape3D).height * 0.5
						if cs.position.y + half_h > 0.941:
							height_ok = false
	var up: Dictionary = kit.get("urban_props", {})
	var blocking_specs: Array = []
	blocking_specs.append_array(up.get("stalls", []))
	blocking_specs.append_array(up.get("benches", []))
	blocking_specs.append_array(up.get("lanterns", []))
	var expected_blocking := 0
	for s in blocking_specs:
		if s is Dictionary and str(s.get("kind", s.get("type", ""))) in PropColliders.BLOCKING_KINDS:
			expected_blocking += 1
	var violations: Array[String] = PropColliders.validate_clearance(blocking_specs, baked)
	return {
		"count": total,
		"expected": expected_blocking,
		"layer_ok": layer_ok,
		"kind_ok": kind_ok,
		"height_ok": height_ok,
		"violations": violations.size(),
	}

func _measure_view_perf(vp: Viewport, pos: Vector3, target: Vector3, fov: float) -> Dictionary:
	var prev_vsync := DisplayServer.window_get_vsync_mode()
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	cam.current = true
	cam.fov = fov
	cam.global_position = pos
	cam.look_at(target, Vector3.UP)
	RenderingServer.viewport_set_measure_render_time(vp.get_viewport_rid(), true)
	await _wait_frames(8)
	var gpu_samples: Array[float] = []
	var cpu_samples: Array[float] = []
	var frame_samples: Array[float] = []
	var prev_us := Time.get_ticks_usec()
	for _i in range(24):
		await process_frame
		var now_us := Time.get_ticks_usec()
		frame_samples.append(float(now_us - prev_us) / 1000.0)
		prev_us = now_us
		var gms := RenderingServer.viewport_get_measured_render_time_gpu(vp.get_viewport_rid())
		if gms > 0.0:
			gpu_samples.append(gms)
		var cms := RenderingServer.viewport_get_measured_render_time_cpu(vp.get_viewport_rid())
		if cms > 0.0:
			cpu_samples.append(cms)
		_sample_perf()
	DisplayServer.window_set_vsync_mode(prev_vsync)
	gpu_samples.sort()
	cpu_samples.sort()
	frame_samples.sort()
	return {
		"gpu_med": gpu_samples[gpu_samples.size() / 2] if not gpu_samples.is_empty() else 0.0,
		"cpu_med": cpu_samples[cpu_samples.size() / 2] if not cpu_samples.is_empty() else 0.0,
		"frame_med": frame_samples[frame_samples.size() / 2] if not frame_samples.is_empty() else 0.0,
		"gpu_samples": gpu_samples.size(),
	}

func _probe_fade_district(player: CharacterBody3D, pos: Vector3, yaw: float) -> Dictionary:
	player.global_position = pos
	player.velocity = Vector3.ZERO
	town.set("CameraFade", "proximity")
	town.call("SettleCamera", yaw, 72, 1.0 / 120.0)
	var alphas: Dictionary = town.call("FadingAlphas")
	var max_tr := 0.0
	var best_body := ""
	for k in alphas:
		var tr := 1.0 - float(alphas[k])
		if tr > max_tr:
			max_tr = tr
			best_body = str(k)
	return {"tr": max_tr, "body": best_body}

func run() -> void:
	await _wait_frames(10)
	var geo := town.get_node("Geometry")
	var finish := town.get_node("Finish")
	var baked: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(str(geo.get("baked_path"))))
	var kit: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(str(finish.get("kit_path"))))

	var counts := _count_finish_visuals(geo, finish)
	var prop_check := _verify_prop_colliders(finish, baked, kit)
	var void_seal := finish.find_child("GroundVoidSeal", true, false) as MeshInstance3D
	var void_seal_faces := void_seal.mesh.get_faces().size() if (void_seal != null and void_seal.mesh != null) else 0
	var ok_void_seal: bool = void_seal_faces > 0
	print("[TownFinishVerify] finish_visual counts=", JSON.stringify(counts))
	print("[TownFinishVerify] prop_colliders=", JSON.stringify(prop_check))
	print("[TownFinishVerify] void_seal_faces=", void_seal_faces)

	town.set("CameraFade", "off")
	town.call("SettleCamera", 2.72, 24, 1.0 / 120.0)
	await _wait_frames(6)

	cam = Camera3D.new()
	cam.name = "VerifyCam"
	cam.near = 0.15
	cam.far = 750.0
	town.add_child(cam)

	await _shoot_cam("T01_TownAerial.jpg", Vector3(-118.0, 96.0, 148.0), Vector3(-4.0, 8.0, 4.0), 48.0)
	await _shoot_cam("T02_SouthGatesAndBridge.jpg", Vector3(-62.0, 14.0, 108.0), Vector3(-26.0, 7.0, 66.0), 52.0)
	await _shoot_cam("T03_GuildAvenueStreet.jpg", Vector3(-19.5, 7.8, 49.0), Vector3(-13.5, 8.2, 22.0), 52.0)
	await _shoot_cam("T04_PlazaAndFountain.jpg", Vector3(-9.5, 9.2, 10.2), Vector3(0.5, 6.4, -0.5), 50.0)
	await _shoot_cam("T05_FountainAndStallCloseup.jpg", Vector3(-2.8, 7.3, 3.2), Vector3(4.2, 6.2, -3.8), 46.0)
	await _shoot_cam("T07_MarketWestBridge.jpg", Vector3(-70.0, 11.2, 23.5), Vector3(-78.5, 6.2, 6.5), 52.0)
	await _shoot_cam("T08_GardenParkHarbor.jpg", Vector3(24.0, 22.0, 95.0), Vector3(19.5, 5.2, 45.0), 60.0)
	await _shoot_cam("T09_CraftingQuarter.jpg", Vector3(-39.5, 11.4, -26.5), Vector3(-33.5, 10.6, -48.5), 52.0)
	await _shoot_cam("T10_HillsideResidences.jpg", Vector3(51.4, 11.4, -22.6), Vector3(36.0, 10.6, -12.0), 52.0)
	await _shoot_cam("T11_SanctuaryCitadel.jpg", Vector3(2.5, 11.5, -5.5), Vector3(18.5, 17.0, -45.0), 52.0)
	await _shoot_cam("T12_ValleyHorizonAndCliffs.jpg", Vector3(-86.0, 38.0, 112.0), Vector3(12.0, 12.0, -24.0), 55.0)

	var play_cam := town.get_node_or_null("PlayCam") as Camera3D
	var fade_ok := false
	var fade_max_transparency := 0.0
	var fade_body_name := ""
	var fade_districts: Array[String] = []
	if play_cam != null:
		cam.current = false
		play_cam.current = true
		var player := town.get_node("PlayerD") as CharacterBody3D
		var d2 := _probe_fade_district(player, Vector3(-21.4, 5.25, 1.5), PI)
		if float(d2.tr) >= 0.55:
			fade_districts.append(str(d2.body))
		var d3 := _probe_fade_district(player, Vector3(46.4, 5.25, 2.7), PI)
		if float(d3.tr) >= 0.55:
			fade_districts.append(str(d3.body))
		var d1 := _probe_fade_district(player, Vector3(-20.24, 5.25, 3.89), 0.0)
		fade_max_transparency = float(d1.tr)
		fade_body_name = str(d1.body)
		if float(d1.tr) >= 0.55:
			fade_districts.append(fade_body_name)
		fade_ok = fade_max_transparency >= 0.55 and fade_districts.size() >= 2
		town.set("CameraFade", "proximity")
		town.call("SettleCamera", 0.0, 72, 1.0 / 120.0)
		var t06_alphas: Dictionary = town.call("FadingAlphas")
		var t06_fade := 0.0
		for k in t06_alphas:
			t06_fade = maxf(t06_fade, (1.0 - float(t06_alphas[k])) / 0.8)
		fade_ok = fade_ok and t06_fade >= 0.95
		town.set_physics_process(false)
		await _capture("T06_CameraFadeMultiDistrict.jpg")
		town.set_physics_process(true)
		print("[TownFinishVerify] saved T06_CameraFadeMultiDistrict.jpg fade_amount=%.2f" % t06_fade)

	var vp := root.get_viewport()
	town.set("CameraFade", "off")
	var perf_t02 := await _measure_view_perf(vp, Vector3(-62.0, 14.0, 108.0), Vector3(-26.0, 7.0, 66.0), 52.0)
	var perf_t03 := await _measure_view_perf(vp, Vector3(-19.5, 7.8, 49.0), Vector3(-13.5, 8.2, 22.0), 52.0)
	var gpu_med := maxf(float(perf_t02.gpu_med), float(perf_t03.gpu_med))
	var cpu_med := maxf(float(perf_t02.cpu_med), float(perf_t03.cpu_med))
	var frame_med := maxf(float(perf_t02.frame_med), float(perf_t03.frame_med))
	var has_gpu_timing := int(perf_t02.gpu_samples) > 0 or int(perf_t03.gpu_samples) > 0

	var ok_counts: bool = counts.buildings == 54 and counts.gates_walls == 20 and counts.plaza_fountains == 1 and counts.trees == 8 and counts.bed_shrubs >= 5
	var ok_props: bool = int(prop_check.expected) > 0 and int(prop_check.count) == int(prop_check.expected) and prop_check.layer_ok and prop_check.kind_ok and prop_check.height_ok and prop_check.violations == 0
	var ok_gpu := (gpu_med <= 10.0) if has_gpu_timing else (frame_med > 0.0 and frame_med <= 16.7)
	var ok_frame := frame_med > 0.0 and frame_med <= 16.7
	var ok_perf: bool = ok_gpu and ok_frame and max_draw_calls <= 350
	print("[TownFinishVerify] fade_ok=%s body=%s transparency=%.2f districts=%s" % [str(fade_ok), fade_body_name, fade_max_transparency, JSON.stringify(fade_districts)])
	print("[TownFinishVerify] gpu_med_ms=%.2f (<=10.0) cpu_med_ms=%.2f frame_med_ms=%.2f (<=16.7) gpu_measured=%s draw_calls=%d (<=350) primitives=%d" % [gpu_med, cpu_med, frame_med, str(has_gpu_timing), max_draw_calls, max_primitives])
	if ok_counts and ok_props and ok_void_seal and fade_ok and ok_perf:
		print("[TownFinishVerify] VERDICT PASS")
		quit(0)
	else:
		print("[TownFinishVerify] VERDICT FAIL ok_counts=%s ok_props=%s ok_void_seal=%s fade_ok=%s ok_perf=%s" % [str(ok_counts), str(ok_props), str(ok_void_seal), str(fade_ok), str(ok_perf)])
		quit(1)
