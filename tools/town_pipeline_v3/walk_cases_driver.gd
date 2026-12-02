extends SceneTree

const WALK := 5.8
const SPRINT := 10.5
const RECOVER_S := 2.0
const MAX_FALL_SPEED := 30.0
const TELEPORT_M := 1.5
const FOOT_PROBES := [Vector3.ZERO, Vector3(0.25, 0, 0), Vector3(-0.25, 0, 0), Vector3(0, 0, 0.25), Vector3(0, 0, -0.25)]
const DIRS := 8

var cases: Dictionary
var town: Node
var player: CharacterBody3D
var dt: float
var hz: int
var frame := 0
var failures: Array = []
var tick_fault := ""
var counts := {}
var exit_dir := Vector3.ZERO
var exit_mid := Vector3.ZERO
var max_beyond := -INF
var recoveries := 0
var longest_recovery := 0.0
var edge_recoveries := 0
var step_camera := false
var comfort_rec := Callable()
var first_red := false
var halted := false

func _arg(name: String, fallback: String = "") -> String:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--" + name + "="):
			return a.substr(name.length() + 3)
	return fallback

func _initialize() -> void:
	hz = Engine.physics_ticks_per_second
	dt = 1.0 / hz
	cases = JSON.parse_string(FileAccess.get_file_as_string(_arg("cases")))
	if cases.has("tests"):
		var scene_path: String = _arg("scene", cases.scene)
		var baked_path := _arg("cases")
		cases = cases.tests
		cases.scene = scene_path
		cases.baked_path = baked_path
	town = load(cases.scene).instantiate()
	if cases.has("baked_path"):
		town.get_node("Geometry").set("baked_path", cases.baked_path)
	root.add_child(town)

func _physics_process(_d: float) -> bool:
	frame += 1
	if frame < 8:
		return false
	run()
	return true

func fail(group: String, id: String, why: String) -> void:
	if halted:
		return
	halted = first_red
	failures.append("%s %s: %s" % [group, id, why])
	counts[group] = counts.get(group, [0, 0])
	counts[group][1] += 1

func ran(group: String) -> void:
	counts[group] = counts.get(group, [0, 0])
	counts[group][0] += 1

func in_poly(p: Vector3, poly: Array) -> bool:
	var hit := false
	for i in poly.size():
		var a: Array = poly[i]
		var b: Array = poly[(i + 1) % poly.size()]
		if (a[1] > p.z) != (b[1] > p.z) and p.x < a[0] + (p.z - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
			hit = not hit
	return hit

func watch() -> void:
	max_beyond = max(max_beyond, (player.global_position - exit_mid).dot(exit_dir))
	if tick_fault != "":
		return
	if player.velocity.y < -MAX_FALL_SPEED:
		tick_fault = "falls at %.0f m/s at %s" % [player.velocity.y, player.global_position]
		return
	if not player.is_on_floor():
		return
	var p := player.global_position
	var space := player.get_world_3d().direct_space_state
	for o in FOOT_PROBES:
		var hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(p + o + Vector3.UP * 0.3, p + o + Vector3.DOWN * 0.3, 1))
		if hit and hit.normal.y > 0.6 and hit.collider.get_meta("kind", "") in ["wall", "post", "retaining", "barrier", "mass", "tree"]:
			tick_fault = "stands on %s %s at %s" % [hit.collider.get_meta("kind"), hit.collider.name, p]
			return
	for m in cases.masses:
		if p.y > m.y + 0.5 and in_poly(p, m.poly):
			tick_fault = "stands on mass %s at %s" % [m.id, p]
			return
	for t in cases.tiers:
		if p.y < t.y - 0.5 and in_poly(p, t.poly):
			tick_fault = "stands under tier %s at %s" % [t.id, p]
			return

func step(v: Vector3, jump: bool) -> void:
	var before := player.global_position
	town.call("MovePlayerWithStepUp", v, dt, jump)
	if player.global_position.distance_to(before) > TELEPORT_M:
		recoveries += 1
		longest_recovery = max(longest_recovery, player.global_position.distance_to(before))
		if player.velocity.length() > 0.01 and tick_fault == "":
			tick_fault = "recovered with velocity %s" % player.velocity
	watch()
	if step_camera:
		town.call("StepCamera", dt)
		if comfort_rec.is_valid():
			comfort_rec.call()

func place(p: Array) -> void:
	player.global_position = Vector3(p[0], p[1] + 0.05, p[2])
	player.velocity = Vector3.ZERO
	tick_fault = ""
	for i in 12:
		step(Vector3.ZERO, false)

func walk_to(target: Array, speed: float) -> String:
	var goal := Vector3(target[0], 0, target[2])
	var start := player.global_position
	var budget := int((Vector2(goal.x - start.x, goal.z - start.z).length() / speed * 1.6 + 1.5) * hz)
	var air := 0
	for i in budget:
		var to := goal - player.global_position
		to.y = 0
		if to.length() < 0.4:
			return ""
		step(to.normalized() * speed, false)
		air = 0 if player.is_on_floor() else air + 1
		if air > hz / 2:
			return "left the floor at %s" % player.global_position
	return "stalled at %s short of %s" % [player.global_position, goal]

func run_lane(lane: Dictionary) -> void:
	for pass_name in ["out", "back"]:
		if halted:
			return
		ran("lanes")
		var pts: Array = lane.pts.duplicate()
		if pass_name == "back":
			pts.reverse()
		place(pts[0])
		for k in range(1, pts.size()):
			var why := walk_to(pts[k], WALK)
			if why == "" and tick_fault != "":
				why = tick_fault
			if why != "":
				fail("lanes", "%s %s" % [lane.id, pass_name], why)
				break

func push(dir: Vector3, speed: float, seconds: float, jump: bool) -> int:
	var worst := 0
	var air := 0
	for i in int(seconds * hz):
		step(dir * speed, jump and player.is_on_floor())
		air = 0 if player.is_on_floor() else air + 1
		worst = max(worst, air)
	return worst

func aim(e: Dictionary) -> Vector3:
	exit_dir = Vector3(e.dir[0], 0, e.dir[1])
	exit_mid = Vector3(e.edge_mid[0], 0, e.edge_mid[1])
	max_beyond = -INF
	return exit_dir

func run_grounded(e: Dictionary) -> void:
	if halted:
		return
	ran("exits")
	place(e.from)
	push(aim(e), WALK, 0.6, false)
	var why := tick_fault
	if why == "" and not player.is_on_floor():
		why = "not standing on the ground at %s" % player.global_position
	if why == "" and max_beyond < 0.5:
		why = "did not get onto the ground, %.2f m past the rim" % max_beyond
	if why == "":
		why = walk_to(e.from, WALK)
	if why != "":
		fail("exits", "%s[ground out+back]" % e.id, why)

func run_block(b: Dictionary) -> void:
	for mode in [[WALK, false], [SPRINT, true]]:
		if halted:
			return
		ran("blocks")
		place(b.from)
		push(aim(b), mode[0], 1.5, mode[1])
		push(Vector3.ZERO, 0.0, 1.0, false)
		var p := player.global_position
		var id := "%s[%s]" % [b.id, "sprint+jump" if mode[1] else "walk"]
		if tick_fault != "":
			fail("blocks", id, tick_fault)
		elif max_beyond > 0.1 or in_poly(p, b.poly):
			fail("blocks", id, "passed %.2f m into the structure, ended at %s" % [max_beyond, p])

func run_exit(e: Dictionary) -> void:
	if e.expect == "grounded":
		run_grounded(e)
	for mode in [[WALK, false], [SPRINT, true]]:
		if halted:
			return
		ran("exits")
		place(e.from)
		var dir := aim(e)
		var worst := push(dir, mode[0], 1.5, mode[1])
		worst = max(worst, push(Vector3.ZERO, 0.0, RECOVER_S + 0.5, false))
		var p := player.global_position
		var id := "%s[%s %s]" % [e.id, e.type, "sprint+jump" if mode[1] else "walk"]
		if not player.is_on_floor() or worst > RECOVER_S * hz:
			fail("exits", id, "not on a floor within %.0f s, at %s" % [RECOVER_S, p])
		elif tick_fault != "":
			fail("exits", id, tick_fault)
		elif e.expect == "blocked" and max_beyond > 0.1:
			fail("exits", id, "crossed a wall edge by %.2f m, ended at %s" % [max_beyond, p])
		elif e.expect == "wades" and p.y > e.from[1] - 1.0:
			fail("exits", id, "did not reach the wading floor, at %s" % p)

func run_edge(e: Dictionary) -> void:
	var n := Vector3(e.dir[0], 0, e.dir[1])
	exit_dir = n
	exit_mid = Vector3(e.edge_mid[0], 0, e.edge_mid[1])
	for turn in [0.0, 0.7, -0.7]:
		if halted:
			return
		ran("exits")
		place(e.from)
		recoveries = 0
		max_beyond = -INF
		push(n.rotated(Vector3.UP, turn), SPRINT, 2.5, true)
		push(Vector3.ZERO, 0.0, 0.5, false)
		edge_recoveries += recoveries
		var id := "%s[turn %+.1f sprint+jump]" % [e.id, turn]
		if recoveries > 0:
			fail("exits", id, "left the ground edge: recovery fired %d time(s), longest %.1f m, ended at %s" % [recoveries, longest_recovery, player.global_position])
		elif tick_fault != "":
			fail("exits", id, tick_fault)
		elif max_beyond > 0.1:
			fail("exits", id, "crossed the ground edge by %.2f m, ended at %s" % [max_beyond, player.global_position])

func run_probe(pr: Dictionary) -> void:
	if halted:
		return
	ran(pr.group)
	var dir := Vector3(pr.dir[0], 0, pr.dir[1]).normalized()
	for secs in pr.seconds:
		place(pr.from)
		longest_recovery = 0.0
		push(dir, SPRINT, secs, pr.get("jump", true))
		recoveries = 0
		var worst := push(Vector3.ZERO, 0.0, RECOVER_S + 0.5, false)
		var why := tick_fault
		if why == "" and longest_recovery > pr.get("max_recovery_m", INF):
			why = "recovery moved the player %.1f m, over %.1f m" % [longest_recovery, pr.max_recovery_m]
		if why == "" and (not player.is_on_floor() or worst > RECOVER_S * hz):
			why = "not on a floor within %.0f s, at %s" % [RECOVER_S, player.global_position]
		if why == "" and recoveries > 1:
			why = "recovery looped %d times" % recoveries
		if why != "":
			fail(pr.group, "%s %.1fs" % [pr.id, secs], why)
			return

func run_landing(l: Dictionary) -> void:
	for k in DIRS:
		var dir := Vector3(cos(TAU * k / DIRS), 0, sin(TAU * k / DIRS))
		for mode in [[WALK, false], [SPRINT, true]]:
			if halted:
				return
			ran("roof_reach")
			place(l.pos)
			push(dir, mode[0], 3.0, mode[1])
			push(Vector3.ZERO, 0.0, 1.0, false)
			if tick_fault != "":
				fail("roof_reach", "%s dir%d %s" % [l.id, k, "jump" if mode[1] else "walk"], tick_fault)

func run_under_tier(u: Dictionary) -> void:
	if halted:
		return
	ran("under_tier")
	place(u.from)
	push(Vector3(u.dir[0], 0, u.dir[1]).normalized(), WALK, u.get("seconds", 4.0), false)
	if tick_fault.begins_with("stands under"):
		fail("under_tier", u.id, tick_fault)

func run_sealed(s: Dictionary) -> void:
	if halted:
		return
	ran("under_tier")
	var from := Vector3(s.at[0], s.at[1], s.at[2])
	var hit := root.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from, Vector3(from.x, -39.0, from.z), 1))
	if hit:
		fail("under_tier", s.id, "hidden floor %s at y %.2f under %s" % [hit.collider.name, hit.position.y, from])

func run_sightline(sight: Dictionary, ray: Dictionary) -> void:
	if halted:
		return
	ran("sightlines")
	var eye := Vector3(ray.from[0], ray.from[1] + sight.eye_m, ray.from[2])
	var query := PhysicsRayQueryParameters3D.create(eye, Vector3(ray.to[0], eye.y, ray.to[1]), 1)
	var passed: Array[RID] = []
	for i in 16:
		query.exclude = passed
		var hit := root.get_world_3d().direct_space_state.intersect_ray(query)
		if not hit:
			return
		if hit.collider.get_meta("height_kind", "") in sight.kinds:
			fail("sightlines", ray.id, "%s blocks the eye at %.2f m above the floor, hit at y %.2f" % [hit.collider.name, sight.eye_m, hit.position.y])
			return
		passed.append(hit.rid)

func model_top(n: Node) -> float:
	var top := -INF
	if n is MeshInstance3D and n.mesh != null and n.is_visible_in_tree():
		top = (n.global_transform * n.get_aabb()).end.y
	for c in n.get_children():
		top = max(top, model_top(c))
	return top

const SOLID_CELL := 8.0
const UNDRAWN_KINDS := ["barrier", "ground"]

const FADE_AIMS := [Vector3.ZERO, Vector3(0, -0.45, 0), Vector3(0, -1.0, 0)]
const FADE_SIDE_M := 0.3
const FADE_MASK := 4
const CAMERA_MASK := 2
const PULL_IN_TOL_M := 0.01
const PULL_IN_CONTACT_M := 0.35
const FADE_STRAY_M := 0.8

var solid_index := {}
var solid_kinds := {}

func build_solid_index() -> void:
	var baked: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(cases.baked_path))
	for solid in baked.solids:
		if solid.kind in UNDRAWN_KINDS:
			continue
		solid_kinds[solid.id] = solid.kind
		var plan := PackedVector2Array()
		var top_y := -INF
		for q in solid.top:
			plan.append(Vector2(q[0], q[2]))
			top_y = max(top_y, q[1])
		var corners := Geometry2D.triangulate_polygon(plan)
		if corners.is_empty():
			continue
		var entry := {"id": solid.id, "low": solid.bottom_y, "high": top_y, "top": solid.top, "corners": corners, "box": Rect2(plan[0], Vector2.ZERO)}
		for q in plan:
			entry.box = entry.box.expand(q)
		for i in range(int(floor(entry.box.position.x / SOLID_CELL)), int(floor(entry.box.end.x / SOLID_CELL)) + 1):
			for j in range(int(floor(entry.box.position.y / SOLID_CELL)), int(floor(entry.box.end.y / SOLID_CELL)) + 1):
				var key := Vector2i(i, j)
				if not solid_index.has(key):
					solid_index[key] = []
				solid_index[key].append(entry)

func solid_at(p: Vector3) -> String:
	var key := Vector2i(int(floor(p.x / SOLID_CELL)), int(floor(p.z / SOLID_CELL)))
	for e in solid_index.get(key, []):
		if p.y < e.low + 0.01 or p.y > e.high or not e.box.has_point(Vector2(p.x, p.z)):
			continue
		for t in range(0, e.corners.size(), 3):
			var a: Array = e.top[e.corners[t]]
			var b: Array = e.top[e.corners[t + 1]]
			var c: Array = e.top[e.corners[t + 2]]
			var det: float = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
			if absf(det) < 1e-9:
				continue
			var u: float = ((b[2] - c[2]) * (p.x - c[0]) + (c[0] - b[0]) * (p.z - c[2])) / det
			var v: float = ((c[2] - a[2]) * (p.x - c[0]) + (a[0] - c[0]) * (p.z - c[2])) / det
			if u < 0.0 or v < 0.0 or u + v > 1.0:
				continue
			if p.y < u * a[1] + v * b[1] + (1.0 - u - v) * c[1] - 0.01:
				return e.id
	return ""

func line_blocked(from: Vector3, to: Vector3, ignore: Array) -> String:
	var query := PhysicsRayQueryParameters3D.create(from, to, 1)
	var passed: Array[RID] = []
	for i in 16:
		query.exclude = passed
		var hit := root.get_world_3d().direct_space_state.intersect_ray(query)
		if not hit:
			return ""
		if not hit.collider.get_meta("kind", "") in ignore:
			return hit.collider.name
		passed.append(hit.rid)
	return ""

func fade_hits(from: Vector3, to: Vector3) -> Array:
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

func touches_camera_layer(at: Vector3) -> bool:
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = SphereShape3D.new()
	query.shape.radius = PULL_IN_CONTACT_M
	query.transform = Transform3D(Basis.IDENTITY, at)
	query.collision_mask = CAMERA_MASK
	return not root.get_world_3d().direct_space_state.intersect_shape(query, 1).is_empty()

var fade_boxes := {}

func build_fade_boxes() -> void:
	for node in get_nodes_in_group("camera_fade"):
		var mesh := node.get_node_or_null("mesh") as MeshInstance3D
		if mesh:
			fade_boxes[str(node.name)] = {"box": mesh.global_transform * mesh.get_aabb(), "kind": node.get_meta("kind", "")}

func box_segment_distance(box: AABB, a: Vector3, b: Vector3) -> float:
	var n := int(ceil(a.distance_to(b) / 0.1)) + 1
	var best := INF
	for i in n + 1:
		var p := a.lerp(b, float(i) / n)
		best = min(best, p.distance_to(p.clamp(box.position, box.end)))
	return best

func corridor_distance(name: String, cam: Vector3, head: Vector3, feet: Vector3) -> float:
	var box: AABB = fade_boxes[name].box
	return min(box_segment_distance(box, cam, head), box_segment_distance(box, cam, feet))

func near_corridor(name: String, cam: Vector3, head: Vector3, feet: Vector3, within: float) -> bool:
	return fade_boxes.has(name) and corridor_distance(name, cam, head, feet) <= within

func lane_samples(pts: Array, step: float) -> Array:
	var out := []
	for k in range(pts.size() - 1):
		var a := Vector3(pts[k][0], pts[k][1], pts[k][2])
		var b := Vector3(pts[k + 1][0], pts[k + 1][1], pts[k + 1][2])
		for n in range(int(ceil(a.distance_to(b) / step)) + 1):
			out.append(a.lerp(b, min(1.0, n * step / max(a.distance_to(b), 0.001))))
	return out

func run_camera(cam: Dictionary) -> void:
	if halted:
		return
	build_solid_index()
	build_fade_boxes()
	town.set("CameraPullIn", cam.pull_in)
	town.set("CameraFade", cam.fade)
	var fade_kinds: Array = cam.fade_kinds
	var ignore: Array = ["barrier"] + fade_kinds
	var limit: float = cam.fade_alpha_max
	var samples := 0
	var inside := 0
	var blocked := 0
	var shy := 0
	var stray := 0
	var pulled := 0
	var fade_expected := 0
	for lane in cases.lanes:
		var reported := false
		for feet in lane_samples(lane.pts, cam.step_m):
			for k in int(cam.yaws):
				if halted:
					return
				ran("camera")
				samples += 1
				var yaw := TAU * k / int(cam.yaws)
				player.global_position = feet
				player.velocity = Vector3.ZERO
				town.call("SettleCamera", yaw, int(cam.settle_frames), dt)
				var head: Vector3 = town.call("HeadAt", feet)
				var at: Vector3 = town.call("CameraPosition")
				var requested: Vector3 = town.call("CameraRequestedAt", feet, yaw)
				var alphas: Dictionary = town.call("FadingAlphas")
				var why := ""
				var in_solid := solid_at(at)
				var in_kind: String = solid_kinds.get(in_solid, "")
				var must_fade := {}
				for name in fade_hits(at, head):
					must_fade[name] = true
				if in_kind in fade_kinds:
					must_fade[in_solid] = true
				var may_fade := must_fade.duplicate()
				var side: Vector3 = (at - head).cross(Vector3.UP).normalized() * FADE_SIDE_M
				for aim in FADE_AIMS:
					for name in fade_hits(at, head + aim):
						may_fade[name] = true
				for off in [side, -side]:
					for name in fade_hits(at, head + off):
						may_fade[name] = true
				if in_kind in fade_kinds:
					may_fade[in_solid] = true
				fade_expected += must_fade.size()
				for name in must_fade:
					if alphas.get(name, 1.0) > limit:
						shy += 1
						why = "%s between the camera and the head is not see-through (alpha %.2f) at %s" % [name, alphas.get(name, 1.0), at]
				for name in alphas:
					if alphas[name] <= limit and not may_fade.has(name) and not near_corridor(name, at, head, feet, FADE_STRAY_M):
						stray += 1
						why = why if why != "" else "%s is see-through (alpha %.2f) but blocks nothing at %s" % [name, alphas[name], at]
				if at.distance_to(head) < requested.distance_to(head) - PULL_IN_TOL_M:
					pulled += 1
					if not touches_camera_layer(at):
						why = why if why != "" else "camera pulled in to %.2f m of %.2f m with no non-fadeable collider in the way at %s" % [at.distance_to(head), requested.distance_to(head), at]
				if in_solid != "" and not in_kind in fade_kinds:
					inside += 1
					why = why if why != "" else "camera inside %s at %s" % [in_solid, at]
				var in_the_way := line_blocked(head, at, ignore)
				if in_the_way != "":
					blocked += 1
					why = why if why != "" else "%s between the head and the camera at %s" % [in_the_way, at]
				if why != "":
					if reported:
						counts["camera"][1] += 1
					else:
						reported = true
						fail("camera", "%s yaw%d from %s" % [lane.id, k, feet], why)
	print("CAMERA samples=%d fade=%s fadeable_blockers=%d not_see_through=%d see_through_but_clear=%d pulled_in=%d inside_non_fadeable=%d (%.1f%%) line_of_sight_blocked=%d (%.1f%%) pull_in=%s" % [samples, cam.fade, fade_expected, shy, stray, pulled, inside, 100.0 * inside / max(samples, 1), blocked, 100.0 * blocked / max(samples, 1), cam.pull_in])

func motion(dx: float, dy: float) -> void:
	var ev := InputEventMouseMotion.new()
	ev.relative = Vector2(dx, dy)
	town.call("FeedInput", ev)

func button(index: int, pressed: bool) -> void:
	var ev := InputEventMouseButton.new()
	ev.button_index = index
	ev.pressed = pressed
	town.call("FeedInput", ev)

func settle_at(p: Array, yaw: float) -> Vector3:
	step_camera = false
	place(p)
	step_camera = true
	town.call("SettleCamera", yaw, 8, dt)
	return player.global_position

func record_angles(track: Array, frames: int) -> void:
	for f in frames:
		town.call("StepCamera", dt)
		track.append(town.call("CameraAngles"))

func angular_extremes(track: Array, axis: int) -> Vector2:
	var top_speed := 0.0
	var top_accel := 0.0
	var prev_speed := 0.0
	for i in range(1, track.size()):
		var speed := rad_to_deg(track[i][axis] - track[i - 1][axis]) / dt
		top_speed = max(top_speed, absf(speed))
		if i > 1:
			top_accel = max(top_accel, absf(speed - prev_speed) / dt)
		prev_speed = speed
	return Vector2(top_speed, top_accel)

func comfort_orbit(lim: Dictionary, start: Array, out: Dictionary) -> void:
	if halted:
		return
	ran("comfort")
	settle_at(start, 0.0)
	var track := [town.call("CameraAngles")]
	button(MOUSE_BUTTON_LEFT, true)
	for f in 3:
		motion(667.0, 333.0)
		record_angles(track, 1)
	record_angles(track, 240)
	for f in 360:
		motion(40.0, 15.0 * (1.0 if (f / 30) % 2 == 0 else -1.0))
		record_angles(track, 1)
	record_angles(track, 240)
	button(MOUSE_BUTTON_LEFT, false)
	var yaw := angular_extremes(track, 0)
	var pitch := angular_extremes(track, 1)
	out.orbit = [yaw, pitch]
	if yaw.x < 1.0 or pitch.x < 1.0:
		fail("comfort", "orbit", "the injected drag did not turn the view (yaw %.1f, pitch %.1f deg/s)" % [yaw.x, pitch.x])
	if yaw.x > lim.MaxYawDegPerS * 1.02 + 0.5:
		fail("comfort", "orbit", "yaw speed %.1f deg/s exceeds the %.0f deg/s cap" % [yaw.x, lim.MaxYawDegPerS])
	if pitch.x > lim.MaxPitchDegPerS * 1.02 + 0.5:
		fail("comfort", "orbit", "pitch speed %.1f deg/s exceeds the %.0f deg/s cap" % [pitch.x, lim.MaxPitchDegPerS])
	if yaw.y > lim.YawAccelDegPerS2 * 1.15 + 10.0:
		fail("comfort", "orbit", "yaw acceleration %.0f deg/s2 exceeds the %.0f bound" % [yaw.y, lim.YawAccelDegPerS2])
	if pitch.y > lim.PitchAccelDegPerS2 * 1.15 + 10.0:
		fail("comfort", "orbit", "pitch acceleration %.0f deg/s2 exceeds the %.0f bound" % [pitch.y, lim.PitchAccelDegPerS2])

func reach_extremes(reaches: Array) -> Vector2:
	var top_rate := 0.0
	var top_step := 0.0
	for i in range(1, reaches.size()):
		var d := absf(reaches[i] - reaches[i - 1])
		top_step = max(top_step, d)
		top_rate = max(top_rate, d / dt)
	return Vector2(top_rate, top_step)

func check_reach(id: String, ext: Vector2, lim: Dictionary) -> void:
	var rate: float = max(lim.PullInRateMps, max(lim.ReturnRateMps, lim.ZoomRateMps))
	if ext.x > rate * 1.02 + 0.05:
		fail("comfort", id, "camera distance changes at %.2f m/s, limit %.1f" % [ext.x, rate])
	if ext.y > rate * dt * 1.05 + 0.002:
		fail("comfort", id, "camera distance jumps %.3f m in one frame, limit %.3f" % [ext.y, rate * dt])

func comfort_zoom(lim: Dictionary, start: Array, out: Dictionary) -> void:
	if halted:
		return
	ran("comfort")
	settle_at(start, 0.0)
	var reaches := [town.call("CameraReach")]
	for index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN, MOUSE_BUTTON_WHEEL_DOWN, MOUSE_BUTTON_WHEEL_UP]:
		for n in 6:
			button(index, true)
		for f in 240:
			town.call("StepCamera", dt)
			reaches.append(town.call("CameraReach"))
	var ext := reach_extremes(reaches)
	out.zoom = ext
	if reaches.max() - reaches.min() < 1.0:
		fail("comfort", "zoom", "wheel input did not change the camera distance")
	check_reach("zoom", ext, lim)

func comfort_walk(lim: Dictionary, out: Dictionary) -> void:
	if halted:
		return
	build_fade_boxes()
	var n: int = cases.lanes.size()
	var picks := []
	for k in [0, n / 4, n / 2, (3 * n) / 4]:
		if not k in picks:
			picks.append(k)
	var stats := {"rate": 0.0, "step": 0.0, "alpha": 0.0, "shrinking": 0, "growing": 0, "reach": 0.0, "alphas": {}}
	comfort_rec = func() -> void:
		var reach: float = town.call("CameraReach")
		var d := absf(reach - stats.reach)
		stats.step = max(stats.step, d)
		stats.rate = max(stats.rate, d / dt)
		if reach < stats.reach - 0.0005:
			stats.shrinking += 1
		elif reach > stats.reach + 0.0005:
			stats.growing += 1
		stats.reach = reach
		var alphas: Dictionary = town.call("FadingAlphas")
		for name in alphas:
			stats.alpha = max(stats.alpha, absf(alphas[name] - stats.alphas.get(name, 1.0)) / dt)
		for name in stats.alphas:
			if not alphas.has(name):
				stats.alpha = max(stats.alpha, (1.0 - stats.alphas[name]) / dt)
		stats.alphas = alphas
	for pick in picks:
		ran("comfort")
		var pts: Array = cases.lanes[pick].pts
		for k in [1, 5]:
			settle_at(pts[0], TAU * k / 8.0)
			stats.reach = town.call("CameraReach")
			stats.alphas = town.call("FadingAlphas")
			for j in range(1, pts.size()):
				if walk_to(pts[j], SPRINT) != "":
					break
	comfort_rec = Callable()
	out.walk = Vector2(stats.rate, stats.step)
	out.alpha = stats.alpha
	out.pull = Vector2(stats.shrinking, stats.growing)
	check_reach("walk", out.walk, lim)
	if stats.alpha > lim.FadeRatePerS * 1.05 + 0.05:
		fail("comfort", "fade_rate", "opacity changes at %.2f per second, limit %.1f" % [stats.alpha, lim.FadeRatePerS])

func comfort_proximity(lim: Dictionary, out: Dictionary) -> void:
	if halted:
		return
	ran("comfort")
	build_fade_boxes()
	var chosen := ""
	var area := 0.0
	for name in fade_boxes:
		var box: AABB = fade_boxes[name].box
		if fade_boxes[name].kind == "mass" and box.size.y >= 5.5 and box.size.x * box.size.z > area:
			chosen = name
			area = box.size.x * box.size.z
	if chosen == "":
		fail("comfort", "proximity", "no tall mass to sweep past")
		return
	var box: AABB = fade_boxes[chosen].box
	var centre := box.get_center()
	var samples := []
	for gap in [-1.0, 0.0, 0.2, 0.8, 1.3, 1.8, 2.3, 2.7, 3.5]:
		if halted:
			return
		var feet := Vector3(box.position.x - gap, centre.y - 1.15, centre.z - 4.0)
		player.global_position = feet
		player.velocity = Vector3.ZERO
		town.call("SettleCamera", 0.0, 8, dt)
		var cam: Vector3 = town.call("CameraPosition")
		var d := corridor_distance(chosen, cam, town.call("HeadAt", feet), feet)
		var alpha: float = town.call("FadingAlphas").get(chosen, 1.0)
		samples.append([d, alpha])
		if d <= lim.FadeCoreM + 0.001 and alpha > lim.FadeMinAlpha + 0.02:
			fail("comfort", "proximity", "%s intersects the view corridor (%.2f m) at alpha %.2f, not %.2f" % [chosen, d, alpha, lim.FadeMinAlpha])
		elif d >= lim.FadeMarginM and alpha < 0.999:
			fail("comfort", "proximity", "%s is %.2f m from the corridor, beyond the %.1f m margin, at alpha %.2f" % [chosen, d, lim.FadeMarginM, alpha])
		elif d > lim.FadeCoreM + 0.3 and d < lim.FadeMarginM - 0.3 and (alpha < lim.FadeMinAlpha + 0.02 or alpha > 0.999):
			fail("comfort", "proximity", "%s is %.2f m from the corridor, inside the margin, at alpha %.2f (not between %.2f and 1)" % [chosen, d, alpha, lim.FadeMinAlpha])
	samples.sort_custom(func(a, b): return a[0] < b[0])
	for i in range(1, samples.size()):
		if samples[i][1] < samples[i - 1][1] - 0.001:
			fail("comfort", "proximity", "alpha falls from %.2f to %.2f as the distance grows from %.2f to %.2f m" % [samples[i - 1][1], samples[i][1], samples[i - 1][0], samples[i][0]])
	out.proximity = samples

func comfort_follow(lim: Dictionary, start: Array, out: Dictionary) -> void:
	if halted:
		return
	ran("comfort")
	var origin := settle_at(start, 0.0)
	var from: Vector3 = town.call("CameraFocus")
	player.global_position = origin + Vector3(2.0, 0.0, 0.0)
	var top := -INF
	var low := INF
	var top_step := 0.0
	var last := 0.0
	var cut := 0.0
	for f in 360:
		town.call("StepCamera", dt)
		var along: float = (town.call("CameraFocus") - from).x
		top = max(top, along)
		low = min(low, along)
		top_step = max(top_step, absf(along - last))
		last = along
		cut = max(cut, town.call("CutAlpha"))
	out.follow = top - 2.0
	if top > 2.0 + 0.01 or low < -0.01:
		fail("comfort", "follow", "camera focus overshoots a 2 m step by %.3f m (back %.3f m)" % [top - 2.0, low])
	if top_step > 1.0:
		fail("comfort", "follow", "camera focus jumps %.2f m of a 2 m step in one frame" % top_step)
	if absf(last - 2.0) > 0.05:
		fail("comfort", "follow", "camera focus is still %.2f m short after 3 s" % (2.0 - last))
	if cut > 0.0:
		fail("comfort", "follow", "a 2 m step started a screen cut")

func comfort_teleport(lim: Dictionary, start: Array, out: Dictionary) -> void:
	if halted:
		return
	ran("comfort")
	var origin := settle_at(start, 0.0)
	var far := start
	var best := 0.0
	for lane in cases.lanes:
		for p in [lane.pts[0], lane.pts[lane.pts.size() - 1]]:
			var dist := origin.distance_to(Vector3(p[0], p[1], p[2]))
			if dist > best:
				best = dist
				far = p
	player.global_position = Vector3(far[0], far[1] + 0.05, far[2])
	var prev: Vector3 = town.call("CameraPosition")
	var top := 0.0
	var dark := 0
	var travel := 0.0
	for f in 90:
		if halted:
			return
		town.call("StepCamera", dt)
		var now: Vector3 = town.call("CameraPosition")
		var alpha: float = town.call("CutAlpha")
		top = max(top, alpha)
		dark += 1 if alpha > 0.0 else 0
		if now.distance_to(prev) > 1.0:
			travel = max(travel, now.distance_to(prev))
			if alpha < 0.99:
				fail("comfort", "teleport", "camera moved %.1f m in one frame with the screen only %.2f dark" % [now.distance_to(prev), alpha])
		prev = now
	out.teleport = [dark * dt, best, travel]
	if top < 0.99:
		fail("comfort", "teleport", "a %.0f m jump never went fully dark (peak %.2f)" % [best, top])
	if absf(dark * dt - lim.CutS) > 0.04:
		fail("comfort", "teleport", "the cut lasted %.3f s, expected %.2f s" % [dark * dt, lim.CutS])
	if travel < 1.0:
		fail("comfort", "teleport", "the camera never reached the new place")
	if float(town.call("CutAlpha")) > 0.0:
		fail("comfort", "teleport", "the screen stayed dark")

func run_comfort(c: Dictionary) -> void:
	town.set("CameraPullIn", true)
	town.set("CameraFade", c.fade)
	town.set("ComfortOrbitCap", c.orbit_cap)
	town.set("ComfortDistanceSmooth", c.distance_smooth)
	var lim: Dictionary = town.call("ComfortLimits")
	var start: Array = cases.lanes[0].pts[0]
	var out := {}
	comfort_orbit(lim, start, out)
	comfort_zoom(lim, start, out)
	comfort_walk(lim, out)
	comfort_proximity(lim, out)
	comfort_follow(lim, start, out)
	comfort_teleport(lim, start, out)
	step_camera = false
	if halted:
		return
	print("COMFORT orbit_cap=%s distance_smooth=%s | yaw max %.1f deg/s (cap %.0f) accel %.0f | pitch max %.1f deg/s (cap %.0f) accel %.0f | zoom %.2f m/s %.3f m/frame | walk distance %.2f m/s %.3f m/frame (pull-in frames %d, release frames %d) | opacity %.2f /s | follow overshoot %.4f m | cut %.2f s over %.0f m | proximity (distance m, alpha) %s" % [c.orbit_cap, c.distance_smooth, out.orbit[0].x, lim.MaxYawDegPerS, out.orbit[0].y, out.orbit[1].x, lim.MaxPitchDegPerS, out.orbit[1].y, out.zoom.x, out.zoom.y, out.walk.x, out.walk.y, out.pull.x, out.pull.y, out.alpha, out.follow, out.teleport[0], out.teleport[1], str(out.proximity.map(func(s): return [snappedf(s[0], 0.01), snappedf(s[1], 0.01)]))])

func run_scale(sc: Dictionary) -> void:
	if halted:
		return
	place(cases.lanes[0].pts[0])
	var want: float = sc.player_reference_height_m
	var measured := {"model": model_top(player) - player.global_position.y}
	for c in player.get_children():
		if c is CollisionShape3D:
			measured["capsule"] = c.shape.height
	for part in ["model", "capsule"]:
		if halted:
			return
		ran("scale")
		var got: float = measured.get(part, -1.0)
		print("SCALE %s height %.3f m, plan reference %.3f m" % [part, got, want])
		if abs(got - want) > sc.tolerance * want:
			fail("scale", part, "height %.3f m is not within %d%% of player_reference_height_m %.3f" % [got, int(round(sc.tolerance * 100)), want])

func run() -> void:
	town.set_physics_process(false)
	town.set_process_input(false)
	player = town.get_node("PlayerD")
	if not town.has_method("MovePlayerWithStepUp"):
		print("DRIVER_ERROR scene has no MovePlayerWithStepUp")
		quit(2)
		return
	print("DRIVER scene=%s physics_hz=%d dt=%.6f" % [cases.scene, hz, dt])
	first_red = "--first-red" in OS.get_cmdline_user_args()
	var only := _arg("only")
	if first_red:
		print("FIRST_RED on")
		if not only in ["lanes", "exits", "roof_reach", "under_tier", "blocks", "sightlines", "camera", "comfort", "scale"]:
			print("DRIVER_ERROR --first-red needs --only=<one group>")
			quit(2)
			return
	for lane in cases.lanes:
		if only in ["", "lanes"]:
			run_lane(lane)
	for e in cases.exits:
		if only in ["", "exits"]:
			run_exit(e)
	for e in cases.get("edge_probes", []):
		if only in ["", "exits", "edge"]:
			run_edge(e)
	if cases.has("edge_probes") and only in ["", "exits", "edge"] and not halted:
		print("EDGE probes=%d runs=%d recoveries=%d" % [cases.edge_probes.size(), cases.edge_probes.size() * 3, edge_recoveries])
	for l in cases.landings:
		if only in ["", "roof_reach"]:
			run_landing(l)
	for u in cases.under_tier:
		if only in ["", "under_tier"]:
			run_under_tier(u)
	for s in cases.get("sealed", []):
		if only in ["", "under_tier"]:
			run_sealed(s)
	for b in cases.get("blocks", []):
		if only in ["", "blocks"]:
			run_block(b)
	for pr in cases.get("probes", []):
		if only in ["", "probes", pr.group]:
			run_probe(pr)
	if only in ["", "sightlines"] and cases.has("sightlines"):
		for ray in cases.sightlines.rays:
			run_sightline(cases.sightlines, ray)
	if only in ["", "camera"] and cases.has("camera"):
		run_camera(cases.camera)
	if only in ["", "comfort"] and cases.has("comfort"):
		run_comfort(cases.comfort)
	if only in ["", "scale"] and cases.has("scale"):
		run_scale(cases.scale)
	for f in failures:
		print("FAIL ", f)
	for group in ["lanes", "exits", "roof_reach", "under_tier", "blocks", "sightlines", "camera", "comfort", "scale"]:
		var c: Array = counts.get(group, [0, 0])
		print("GROUP %s ran=%d failed=%d %s" % [group, c[0], c[1], "RED" if c[1] > 0 else ("GREEN" if c[0] > 0 else "NOT_RUN")])
	print("DRIVER_RESULT %s failures=%d" % ["RED" if failures.size() > 0 else "GREEN", failures.size()])
	quit(1 if failures.size() > 0 else 0)
