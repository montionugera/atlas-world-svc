class_name TownV3PropColliders
extends RefCounted

const BLOCKING_KINDS := ["market_stall", "market_stall_blue", "bench", "lantern"]
const MIN_LANE_CLEARANCE := 0.60
const MIN_EXIT_CLEARANCE := 0.60
const MIN_LANDING_CLEARANCE := 1.50
const MIN_DOOR_CLEARANCE := 1.80
const MAX_TOP_OFFSET := 0.94

static func _parse_scale(raw) -> Vector3:
	if raw is Vector3:
		return Vector3(maxf(absf(raw.x), 0.01), maxf(absf(raw.y), 0.01), maxf(absf(raw.z), 0.01))
	if raw is Vector2:
		return Vector3(maxf(absf(raw.x), 0.01), 1.0, maxf(absf(raw.y), 0.01))
	if raw is Array:
		if raw.size() >= 3:
			return Vector3(maxf(absf(float(raw[0])), 0.01), maxf(absf(float(raw[1])), 0.01), maxf(absf(float(raw[2])), 0.01))
		if raw.size() >= 2:
			return Vector3(maxf(absf(float(raw[0])), 0.01), 1.0, maxf(absf(float(raw[1])), 0.01))
		if raw.size() == 1:
			var s1 := maxf(absf(float(raw[0])), 0.01)
			return Vector3(s1, s1, s1)
	if raw is float or raw is int:
		var sf := maxf(absf(float(raw)), 0.01)
		return Vector3(sf, sf, sf)
	return Vector3.ONE

static func _prop_shape_spec(kind: String, sc: Vector3 = Vector3.ONE) -> Dictionary:
	var base: Dictionary
	match kind:
		"market_stall", "market_stall_blue":
			base = {"shape": "box", "size": Vector3(3.60, 0.92, 1.85), "y_local": 0.46}
		"bench":
			base = {"shape": "box", "size": Vector3(1.80, 0.84, 0.62), "y_local": 0.42}
		"lantern":
			base = {"shape": "cylinder", "radius": 0.24, "height": 0.94, "y_local": 0.47}
		_:
			return {}
	if str(base.shape) == "cylinder":
		var h_sc := maxf(sc.x, sc.z)
		var ch := minf(float(base.height) * sc.y, MAX_TOP_OFFSET)
		return {
			"shape": "cylinder",
			"radius": float(base.radius) * h_sc,
			"height": ch,
			"y_local": minf(ch * 0.5, MAX_TOP_OFFSET * 0.5),
		}
	var bsz: Vector3 = base.size
	var bh := minf(bsz.y * sc.y, MAX_TOP_OFFSET)
	return {
		"shape": "box",
		"size": Vector3(bsz.x * sc.x, bh, bsz.z * sc.z),
		"y_local": minf(bh * 0.5, MAX_TOP_OFFSET * 0.5),
	}

static func _extract_pose(spec: Dictionary) -> Dictionary:
	var pos := Vector3.ZERO
	var yaw := 0.0
	var sc := Vector3.ONE
	var tf_val: Variant = null
	if spec.has("tf") and spec["tf"] is Transform3D:
		tf_val = spec["tf"]
	elif spec.has("transform") and spec["transform"] is Transform3D:
		tf_val = spec["transform"]
	if tf_val is Transform3D:
		var tf: Transform3D = tf_val
		pos = tf.origin
		yaw = atan2(tf.basis.z.x, tf.basis.z.z)
		var bscale := tf.basis.get_scale()
		sc = Vector3(maxf(absf(bscale.x), 0.01), maxf(absf(bscale.y), 0.01), maxf(absf(bscale.z), 0.01))
		if sc.is_equal_approx(Vector3.ONE) and spec.has("scale"):
			sc = _parse_scale(spec["scale"])
	else:
		var p = spec.get("pos", spec.get("position", [0.0, 0.0, 0.0]))
		if p is Vector3:
			pos = p
		elif p is Array and p.size() >= 3:
			pos = Vector3(float(p[0]), float(p[1]), float(p[2]))
		if spec.has("yaw_deg"):
			yaw = deg_to_rad(float(spec["yaw_deg"]))
		elif spec.has("yaw"):
			yaw = float(spec["yaw"])
		elif spec.has("yaw_rad"):
			yaw = float(spec["yaw_rad"])
		elif spec.has("rot_y"):
			yaw = float(spec["rot_y"])
		if spec.has("scale"):
			sc = _parse_scale(spec["scale"])
	return {"pos": pos, "yaw": yaw, "scale": sc}

static func _poly_center_xz(pts: Array) -> Vector2:
	if pts.is_empty():
		return Vector2.ZERO
	var sx := 0.0
	var sz := 0.0
	for p in pts:
		if p is Vector3:
			sx += p.x
			sz += p.z
		elif p is Array and p.size() >= 3:
			sx += float(p[0])
			sz += float(p[2])
		elif p is Array and p.size() >= 2:
			sx += float(p[0])
			sz += float(p[1])
	return Vector2(sx / float(pts.size()), sz / float(pts.size()))

static func _dist_pt_aabb(p: Vector2, hx: float, hz: float) -> float:
	var dx := maxf(absf(p.x) - hx, 0.0)
	var dz := maxf(absf(p.y) - hz, 0.0)
	return sqrt(dx * dx + dz * dz)

static func _seg_intersects_aabb(a: Vector2, b: Vector2, hx: float, hz: float) -> bool:
	var t0 := 0.0
	var t1 := 1.0
	var d := b - a
	for axis in range(2):
		var p := a.x if axis == 0 else a.y
		var dir := d.x if axis == 0 else d.y
		var lim := hx if axis == 0 else hz
		if absf(dir) < 1e-8:
			if p < -lim or p > lim:
				return false
		else:
			var inv := 1.0 / dir
			var ta := (-lim - p) * inv
			var tb := (lim - p) * inv
			if ta > tb:
				var tmp := ta
				ta = tb
				tb = tmp
			t0 = maxf(t0, ta)
			t1 = minf(t1, tb)
			if t0 > t1:
				return false
	return true

static func _dist_seg_obb(a: Vector2, b: Vector2, center: Vector2, ax_x: Vector2, ax_z: Vector2, hx: float, hz: float) -> float:
	var da := a - center
	var db := b - center
	var la := Vector2(da.dot(ax_x), da.dot(ax_z))
	var lb := Vector2(db.dot(ax_x), db.dot(ax_z))
	if _seg_intersects_aabb(la, lb, hx, hz):
		return 0.0
	var best := minf(_dist_pt_aabb(la, hx, hz), _dist_pt_aabb(lb, hx, hz))
	for sx: float in [-hx, hx]:
		for sz: float in [-hz, hz]:
			var corner := Vector2(sx, sz)
			best = minf(best, corner.distance_to(Geometry2D.get_closest_point_to_segment(corner, la, lb)))
	return best

static func _dist_pt_obb(p: Vector2, center: Vector2, ax_x: Vector2, ax_z: Vector2, hx: float, hz: float) -> float:
	var d := p - center
	return _dist_pt_aabb(Vector2(d.dot(ax_x), d.dot(ax_z)), hx, hz)

static func _dist_seg_prop(a: Vector2, b: Vector2, center: Vector2, ax_x: Vector2, ax_z: Vector2, shape_spec: Dictionary) -> float:
	if str(shape_spec.shape) == "cylinder":
		var r := float(shape_spec.radius)
		var closest := Geometry2D.get_closest_point_to_segment(center, a, b)
		return maxf(0.0, center.distance_to(closest) - r)
	var sz: Vector3 = shape_spec.size
	return _dist_seg_obb(a, b, center, ax_x, ax_z, sz.x * 0.5, sz.z * 0.5)

static func _dist_pt_prop(p: Vector2, center: Vector2, ax_x: Vector2, ax_z: Vector2, shape_spec: Dictionary) -> float:
	if str(shape_spec.shape) == "cylinder":
		return maxf(0.0, center.distance_to(p) - float(shape_spec.radius))
	var sz: Vector3 = shape_spec.size
	return _dist_pt_obb(p, center, ax_x, ax_z, sz.x * 0.5, sz.z * 0.5)

static func validate_clearance(specs: Array, baked: Dictionary) -> Array[String]:
	var violations: Array[String] = []
	var tests: Dictionary = baked.get("tests", {})
	var lanes: Array = tests.get("lanes", [])
	var exits: Array = tests.get("exits", [])
	var landings: Array = tests.get("landings", [])
	var door_centers: Array[Dictionary] = []
	for d in baked.get("decor", []):
		if d is Dictionary and str(d.get("kind", "")) == "door":
			var top: Array = d.get("top", [])
			if not top.is_empty():
				door_centers.append({"id": str(d.get("plan_id", d.get("id", "door"))), "xz": _poly_center_xz(top)})

	for idx in range(specs.size()):
		if not (specs[idx] is Dictionary):
			continue
		var spec: Dictionary = specs[idx]
		var kind := str(spec.get("kind", spec.get("type", "")))
		if not (kind in BLOCKING_KINDS):
			continue
		var pose := _extract_pose(spec)
		var shape_spec := _prop_shape_spec(kind, pose.scale as Vector3)
		var pos: Vector3 = pose.pos
		var yaw: float = pose.yaw
		var prop_id := str(spec.get("id", "%s#%d" % [kind, idx]))
		var basis := Basis(Vector3.UP, yaw)
		var ax_x := Vector2(basis.x.x, basis.x.z).normalized()
		var ax_z := Vector2(basis.z.x, basis.z.z).normalized()
		var center := Vector2(pos.x, pos.z)

		var top_rel := float(shape_spec.y_local) + (
			float(shape_spec.height) * 0.5 if str(shape_spec.shape) == "cylinder" else float((shape_spec.size as Vector3).y) * 0.5
		)
		if top_rel > MAX_TOP_OFFSET + 1e-4:
			violations.append("%s top height %.3fm exceeds %.2fm" % [prop_id, top_rel, MAX_TOP_OFFSET])

		for lane in lanes:
			if not (lane is Dictionary):
				continue
			var pts: Array = lane.get("pts", [])
			if pts.is_empty():
				continue
			var lid := str(lane.get("id", "lane"))
			if pts.size() == 1:
				var p0 := Vector2(float(pts[0][0]), float(pts[0][2]))
				var d0 := _dist_pt_prop(p0, center, ax_x, ax_z, shape_spec)
				if d0 < MIN_LANE_CLEARANCE:
					violations.append("%s is %.2fm from lane %s (< %.2fm)" % [prop_id, d0, lid, MIN_LANE_CLEARANCE])
			else:
				for si in range(pts.size() - 1):
					var a := Vector2(float(pts[si][0]), float(pts[si][2]))
					var b := Vector2(float(pts[si + 1][0]), float(pts[si + 1][2]))
					var dl := _dist_seg_prop(a, b, center, ax_x, ax_z, shape_spec)
					if dl < MIN_LANE_CLEARANCE:
						violations.append("%s is %.2fm from lane %s (< %.2fm)" % [prop_id, dl, lid, MIN_LANE_CLEARANCE])
						break

		for ex in exits:
			if not (ex is Dictionary):
				continue
			var f_arr: Array = ex.get("from", [])
			if f_arr.size() < 3:
				continue
			var from_xz := Vector2(float(f_arr[0]), float(f_arr[2]))
			var em_arr: Array = ex.get("edge_mid", [])
			var em_xz := Vector2(float(em_arr[0]), float(em_arr[1])) if em_arr.size() >= 2 else from_xz
			var de := _dist_seg_prop(from_xz, em_xz, center, ax_x, ax_z, shape_spec)
			if de < MIN_EXIT_CLEARANCE:
				violations.append("%s is %.2fm from exit %s (< %.2fm)" % [prop_id, de, str(ex.get("id", "exit")), MIN_EXIT_CLEARANCE])

		for ld in landings:
			if not (ld is Dictionary):
				continue
			var lpos: Array = ld.get("pos", [])
			if lpos.size() < 3:
				continue
			var lxz := Vector2(float(lpos[0]), float(lpos[2]))
			var dlnd := _dist_pt_prop(lxz, center, ax_x, ax_z, shape_spec)
			if dlnd < MIN_LANDING_CLEARANCE:
				violations.append("%s is %.2fm from landing %s (< %.2fm)" % [prop_id, dlnd, str(ld.get("id", "landing")), MIN_LANDING_CLEARANCE])

		for dc in door_centers:
			var dd := _dist_pt_prop(dc.xz as Vector2, center, ax_x, ax_z, shape_spec)
			if dd < MIN_DOOR_CLEARANCE:
				violations.append("%s is %.2fm from door %s (< %.2fm)" % [prop_id, dd, str(dc.id), MIN_DOOR_CLEARANCE])

	return violations

static func spawn_blocking_prop_colliders(parent: Node3D, specs: Array, baked: Dictionary) -> Dictionary:
	var violations := validate_clearance(specs, baked)
	for v in violations:
		push_error("[TownV3PropColliders] " + v)
	assert(violations.is_empty(), "TownV3PropColliders clearance violation: %s" % (violations[0] if not violations.is_empty() else ""))

	var root := Node3D.new()
	root.name = "PropColliders"
	if parent != null:
		parent.add_child(root)

	var by_kind: Dictionary = {}
	var bodies: Array[StaticBody3D] = []
	for idx in range(specs.size()):
		if not (specs[idx] is Dictionary):
			continue
		var spec: Dictionary = specs[idx]
		var kind := str(spec.get("kind", spec.get("type", "")))
		if not (kind in BLOCKING_KINDS):
			continue
		var pose := _extract_pose(spec)
		var shape_spec := _prop_shape_spec(kind, pose.scale as Vector3)
		var pos: Vector3 = pose.pos
		var yaw: float = pose.yaw

		var body := StaticBody3D.new()
		body.name = str(spec.get("id", "prop__%s__%d" % [kind, idx]))
		body.position = pos
		body.rotation = Vector3(0.0, yaw, 0.0)
		body.collision_layer = 1
		body.collision_mask = 0
		body.set_meta("kind", "prop")

		var cs := CollisionShape3D.new()
		cs.name = "shape"
		cs.position = Vector3(0.0, float(shape_spec.y_local), 0.0)
		if str(shape_spec.shape) == "cylinder":
			var cyl := CylinderShape3D.new()
			cyl.radius = float(shape_spec.radius)
			cyl.height = float(shape_spec.height)
			cs.shape = cyl
		else:
			var box := BoxShape3D.new()
			box.size = shape_spec.size as Vector3
			cs.shape = box
		body.add_child(cs)
		root.add_child(body)

		bodies.append(body)
		by_kind[kind] = int(by_kind.get(kind, 0)) + 1

	return {
		"root": root,
		"count": bodies.size(),
		"by_kind": by_kind,
		"bodies": bodies,
		"violations": violations,
	}
