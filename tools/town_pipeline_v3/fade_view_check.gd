extends SceneTree

const SETTLE_FRAMES := 48
const DT := 1.0 / 120.0
const FADE_MASK := 4
const SAMPLE_STEP_M := 3.0
const YAWS := 8
const UNIFORM_TOLERANCE := 0.06
const UNIFORM_MAX_WHEN_FADED := 0.9
const MIN_GAIN := 0.15
const SAMPLES_WANTED := 12
const BOX_PAD_PX := 6

var cases: Dictionary
var town: Node
var player: CharacterBody3D
var failures := 0

func _arg(name: String, fallback: String = "") -> String:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--" + name + "="):
			return a.substr(name.length() + 3)
	return fallback

func _initialize() -> void:
	var path := _arg("cases")
	cases = JSON.parse_string(FileAccess.get_file_as_string(path))
	var scene_path: String = _arg("scene", cases.scene)
	cases = cases.tests
	town = load(scene_path).instantiate()
	town.get_node("Geometry").set("baked_path", path)
	root.add_child(town)
	run()

func lane_samples(pts: Array) -> Array:
	var out := []
	for k in range(pts.size() - 1):
		var a := Vector3(pts[k][0], pts[k][1], pts[k][2])
		var b := Vector3(pts[k + 1][0], pts[k + 1][1], pts[k + 1][2])
		for n in range(int(ceil(a.distance_to(b) / SAMPLE_STEP_M)) + 1):
			out.append(a.lerp(b, min(1.0, n * SAMPLE_STEP_M / max(a.distance_to(b), 0.001))))
	return out

func blockers(from: Vector3, to: Vector3) -> Array:
	var query := PhysicsRayQueryParameters3D.create(from, to, FADE_MASK)
	var passed: Array[RID] = []
	var names := []
	for i in 16:
		query.exclude = passed
		var hit := root.get_world_3d().direct_space_state.intersect_ray(query)
		if not hit:
			break
		names.append(str(hit.collider.name))
		passed.append(hit.rid)
	return names

func settle(feet: Vector3, yaw: float, mode: String) -> void:
	town.set("CameraFade", mode)
	player.global_position = feet
	player.velocity = Vector3.ZERO
	town.call("SettleCamera", yaw, SETTLE_FRAMES, DT)

func capture() -> Image:
	await process_frame
	await process_frame
	await RenderingServer.frame_post_draw
	return root.get_viewport().get_texture().get_image()

func uniform_share(img: Image, box: Rect2i) -> float:
	var counts := {}
	var total := 0
	for y in range(box.position.y, box.end.y):
		for x in range(box.position.x, box.end.x):
			var c := img.get_pixel(x, y)
			var key := Vector3i(int(c.r / UNIFORM_TOLERANCE), int(c.g / UNIFORM_TOLERANCE), int(c.b / UNIFORM_TOLERANCE))
			counts[key] = counts.get(key, 0) + 1
			total += 1
	var best := 0
	for key in counts:
		best = max(best, counts[key])
	return float(best) / max(total, 1)

func player_box(img: Image, feet: Vector3) -> Rect2i:
	var cam := root.get_camera_3d()
	var top := cam.unproject_position(feet + Vector3(0, 1.0, 0))
	var bottom := cam.unproject_position(feet)
	var half := int(abs(bottom.y - top.y) * 0.4) + BOX_PAD_PX
	var mid := (top + bottom) * 0.5
	var box := Rect2i(int(mid.x) - half, int(mid.y) - half, half * 2, half * 2)
	return box.intersection(Rect2i(Vector2i.ZERO, img.get_size()))

func pick_samples() -> Array:
	var picked := []
	var seen_blockers := {}
	var seen_roads := {}
	for lane in cases.lanes:
		var road: String = lane.id.split("@")[0]
		if seen_roads.has(road):
			continue
		var points := lane_samples(lane.pts)
		for index in points.size():
			var feet: Vector3 = points[index]
			if seen_roads.has(road):
				break
			for k in YAWS:
				var yaw := TAU * k / YAWS
				settle(feet, yaw, "blockers")
				var head: Vector3 = town.call("HeadAt", feet)
				var at: Vector3 = town.call("CameraPosition")
				var names := blockers(at, head)
				if names.is_empty() or not str(names[0]).begins_with("mass__"):
					continue
				if blockers(at, head + Vector3(0, -0.45, 0)).is_empty() or blockers(at, head + Vector3(0, -1.0, 0)).is_empty():
					continue
				if seen_blockers.has(names[0]) or at.distance_to(head) < 7.0:
					continue
				seen_blockers[names[0]] = true
				seen_roads[road] = true
				picked.append({"lane": lane.id, "feet": feet, "yaw": yaw, "index": index, "yawk": k, "blocker": names[0]})
				if picked.size() >= SAMPLES_WANTED:
					return picked
	return picked

func shoot(spec: Dictionary, mode: String) -> Image:
	settle(spec.feet, spec.yaw, mode)
	return await capture()

func run() -> void:
	for i in 8:
		await process_frame
	town.set_physics_process(false)
	town.set_process_input(false)
	player = town.get_node("PlayerD")
	var out := _arg("out")
	if out != "":
		var lane := _arg("lane")
		var index := int(_arg("index", "0"))
		var yawk := int(_arg("yawk", "0"))
		for l in cases.lanes:
			if l.id == lane:
				var spec := {"feet": lane_samples(l.pts)[index], "yaw": TAU * yawk / YAWS}
				var img := await shoot(spec, _arg("fade", "proximity"))
				img.save_png(out)
				print("SHOT %s lane=%s index=%d yawk=%d size=%s" % [out, lane, index, yawk, img.get_size()])
		quit(0)
		return
	var samples := pick_samples()
	for spec in samples:
		var faded := await shoot(spec, "proximity")
		var box := player_box(faded, spec.feet)
		var share_on := uniform_share(faded, box)
		var opaque := await shoot(spec, "off")
		var share_off := uniform_share(opaque, box)
		var ok: bool = share_on <= UNIFORM_MAX_WHEN_FADED and share_off - share_on >= MIN_GAIN
		if not ok:
			failures += 1
		print("VISIBLE %s %s index=%d yawk=%d behind %s: player box %s dominant-colour share fade_on=%.2f fade_off=%.2f %s" % ["OK" if ok else "FAIL", spec.lane, spec.index, spec.yawk, spec.blocker, box.size, share_on, share_off, ""])
	print("VISIBILITY samples=%d failures=%d (character visible when share <= %.2f, and at least %.2f below the opaque share)" % [samples.size(), failures, UNIFORM_MAX_WHEN_FADED, MIN_GAIN])
	quit(1 if failures > 0 or samples.is_empty() else 0)
