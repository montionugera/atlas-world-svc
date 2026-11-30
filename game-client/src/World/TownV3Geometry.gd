extends Node3D

@export_file("*.json") var baked_path := "res://assets/data/towns/maro_bell_v3_slice.baked.json"

const SOLID_COLORS := {
	"walk": Color(0.74, 0.74, 0.71),
	"stair": Color(0.96, 0.58, 0.12),
	"wall": Color(0.22, 0.28, 0.42),
	"post": Color(0.22, 0.28, 0.42),
	"retaining": Color(0.47, 0.47, 0.52),
	"mass": Color(0.47, 0.47, 0.52),
	"water_floor": Color(0.82, 0.74, 0.48),
	"ground": Color(0.36, 0.50, 0.33),
	"bed": Color(0.45, 0.33, 0.22),
	"tree": Color(0.14, 0.34, 0.17),
	"door": Color(0.13, 0.10, 0.08),
}
const WATER_COLOR := Color(0.10, 0.42, 0.95, 0.75)
const RECOVERY_COLOR := Color(0.95, 0.10, 0.10, 0.40)
const WALK_LAYER := 1
const CAMERA_LAYER := 2
const FADE_LAYER := 4
const FADE_GROUP := "camera_fade"

var _materials := {}
var _fade_kinds: Array = []

func _ready() -> void:
	var baked: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(baked_path))
	set_meta("plan_sha", baked.plan_sha)
	_fade_kinds = baked.get("tests", {}).get("camera", {}).get("fade_kinds", [])
	for solid in baked.solids:
		var prism := _prism_faces(solid.top, solid.bottom_y, solid.get("underside", false), solid.get("bottom", []))
		add_child(_body(solid, prism, _owned(solid) if solid.has("faces") else prism))
	for item in baked.get("decor", []):
		var decor := _mesh(_owned(item) if item.has("faces") else _prism_faces(item.top, item.bottom_y), SOLID_COLORS[item.kind])
		decor.name = item.id
		decor.set_meta("plan_id", item.plan_id)
		add_child(decor)
	if baked.get("ground") != null:
		baked.ground.kind = "ground"
		var ground := _ground_faces(baked.ground)
		add_child(_body(baked.ground, ground, ground))
	for water in baked.water:
		add_child(_water(water))
	if baked.get("recovery") != null:
		add_child(_recovery(baked.recovery))
	for m in baked.markers:
		var marker := Marker3D.new()
		marker.name = m.id
		marker.position = Vector3(m.x, m.y, m.z)
		marker.rotation_degrees = Vector3(0, m.yaw_deg, 0)
		add_child(marker)

func _material(color: Color) -> StandardMaterial3D:
	if not _materials.has(color):
		var mat := StandardMaterial3D.new()
		mat.albedo_color = color
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		mat.roughness = 1.0
		if color.a < 1.0:
			mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_materials[color] = mat
	return _materials[color]

func _v(p: Array) -> Vector3:
	return Vector3(p[0], p[1], p[2])

func _outward(faces: PackedVector3Array) -> PackedVector3Array:
	var centre := Vector3.ZERO
	for f in faces:
		centre += f
	centre /= faces.size()
	for i in range(0, faces.size(), 3):
		var front := (faces[i + 2] - faces[i]).cross(faces[i + 1] - faces[i])
		if front.dot(faces[i] - centre) < 0.0:
			var b := faces[i + 1]
			faces[i + 1] = faces[i + 2]
			faces[i + 2] = b
	return faces

func _owned(item: Dictionary) -> PackedVector3Array:
	var faces := PackedVector3Array()
	for t in item.faces:
		for k in 3:
			faces.append(Vector3(t[k * 3], t[k * 3 + 1], t[k * 3 + 2]))
	return faces

func _prism_faces(top: Array, bottom_y: float, underside := true, bottoms: Array = []) -> PackedVector3Array:
	var low: Array = bottoms if bottoms.size() == top.size() else top.map(func(_p): return bottom_y)
	var faces := PackedVector3Array()
	var tris := _ear_clip(top)
	for i in tris:
		faces.append(_v(top[i]))
	if underside:
		for i in tris:
			faces.append(Vector3(top[i][0], low[i], top[i][2]))
	for i in top.size():
		var j := (i + 1) % top.size()
		var a1 := _v(top[i])
		var b1 := _v(top[j])
		var a0 := Vector3(a1.x, low[i], a1.z)
		var b0 := Vector3(b1.x, low[j], b1.z)
		faces.append_array(PackedVector3Array([a1, b1, b0, a1, b0, a0]))
	return _outward(faces)

func _turn(a: Array, b: Array, c: Array) -> float:
	return (float(b[0]) - float(a[0])) * (float(c[2]) - float(a[2])) - (float(b[2]) - float(a[2])) * (float(c[0]) - float(a[0]))

func _ear_clip(top: Array) -> PackedInt32Array:
	var idx: Array = range(top.size())
	var area := 0.0
	for i in top.size():
		var j := (i + 1) % top.size()
		area += float(top[i][0]) * float(top[j][2]) - float(top[i][2]) * float(top[j][0])
	if area < 0.0:
		idx.reverse()
	var tris := PackedInt32Array()
	while idx.size() > 3:
		var clipped := false
		for k in idx.size():
			var i0: int = idx[k - 1]
			var i1: int = idx[k]
			var i2: int = idx[(k + 1) % idx.size()]
			if _turn(top[i0], top[i1], top[i2]) <= 1e-12:
				continue
			var blocked := false
			for j in idx:
				if j != i0 and j != i1 and j != i2 and min(_turn(top[i0], top[i1], top[j]), _turn(top[i1], top[i2], top[j]), _turn(top[i2], top[i0], top[j])) >= 0.0:
					blocked = true
					break
			if blocked:
				continue
			tris.append_array(PackedInt32Array([i0, i1, i2]))
			idx.pop_at(k)
			clipped = true
			break
		if not clipped:
			break
	if idx.size() == 3:
		tris.append_array(PackedInt32Array([idx[0], idx[1], idx[2]]))
	return tris

func _mesh(faces: PackedVector3Array, color: Color) -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(0, faces.size(), 3):
		st.set_normal((faces[i + 2] - faces[i]).cross(faces[i + 1] - faces[i]).normalized())
		for k in 3:
			st.add_vertex(faces[i + k])
	var mi := MeshInstance3D.new()
	mi.name = "mesh"
	mi.mesh = st.commit()
	mi.material_override = _material(color)
	return mi

func _ground_faces(g: Dictionary) -> PackedVector3Array:
	var faces := PackedVector3Array()
	var holes: Array = []
	for hole in g.holes:
		var poly := PackedVector2Array()
		for q in hole.poly:
			poly.append(Vector2(q[0], q[1]))
		holes.append([Rect2(hole.box[0], hole.box[1], hole.box[2] - hole.box[0], hole.box[3] - hole.box[1]), poly])
	for j in int(g.nz) - 1:
		for i in int(g.nx) - 1:
			var h := [g.h[j][i], g.h[j][i + 1], g.h[j + 1][i + 1], g.h[j + 1][i]]
			if h.has(null):
				continue
			var x: float = g.x0 + i * g.cell
			var z: float = g.z0 + j * g.cell
			var a := Vector3(x, h[0], z)
			var b := Vector3(x + g.cell, h[1], z)
			var c := Vector3(x + g.cell, h[2], z + g.cell)
			var d := Vector3(x, h[3], z + g.cell)
			var near := holes.filter(func(hole): return hole[0].intersects(Rect2(x, z, g.cell, g.cell)))
			for tri in [[a, b, c], [a, c, d]]:
				faces.append_array(_open_ground(tri, near))
	return faces

func _open_ground(tri: Array, holes: Array) -> PackedVector3Array:
	var open: Array = [PackedVector2Array([Vector2(tri[0].x, tri[0].z), Vector2(tri[1].x, tri[1].z), Vector2(tri[2].x, tri[2].z)])]
	for hole in holes:
		var rest: Array = []
		for part in open:
			for piece in Geometry2D.clip_polygons(part, hole[1]):
				if not Geometry2D.is_polygon_clockwise(piece):
					rest.append(piece)
		open = rest
	var plane := Plane(tri[0], tri[1], tri[2])
	var faces := PackedVector3Array()
	for part in open:
		var corners := Geometry2D.triangulate_polygon(part)
		for k in range(0, corners.size(), 3):
			var f: Array = []
			for i in 3:
				var q: Vector2 = part[corners[k + i]]
				f.append(plane.intersects_ray(Vector3(q.x, -1000.0, q.y), Vector3.UP))
			if (f[2] - f[0]).cross(f[1] - f[0]).y < 0.0:
				f.reverse()
			faces.append_array(PackedVector3Array(f))
	return faces

func _body(solid: Dictionary, faces: PackedVector3Array, drawn: PackedVector3Array) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = solid.id
	body.set_meta("plan_id", solid.plan_id)
	body.set_meta("kind", solid.kind)
	body.set_meta("height_kind", solid.get("height_kind", ""))
	var fades: bool = solid.kind in _fade_kinds
	body.collision_layer = WALK_LAYER if solid.kind == "barrier" else (WALK_LAYER | FADE_LAYER if fades else WALK_LAYER | CAMERA_LAYER)
	if fades:
		body.add_to_group(FADE_GROUP)
	body.collision_mask = 0
	var shape := ConcavePolygonShape3D.new()
	shape.backface_collision = true
	shape.set_faces(faces)
	var cs := CollisionShape3D.new()
	cs.name = "shape"
	cs.shape = shape
	body.add_child(cs)
	if SOLID_COLORS.has(solid.kind):
		body.add_child(_mesh(drawn, SOLID_COLORS[solid.kind]))
	return body

func _water(water: Dictionary) -> MeshInstance3D:
	var top: Array = []
	for p in water.polygon:
		top.append([p[0], water.y, p[1]])
	var faces := _owned(water) if water.has("faces") else _prism_faces(top, water.y - 0.02)
	var mi := _mesh(faces, WATER_COLOR)
	mi.name = water.id
	mi.set_meta("plan_id", water.plan_id)
	return mi

func _recovery(rec: Dictionary) -> Area3D:
	var lo := _v(rec.min)
	var hi := _v(rec.max)
	var area := Area3D.new()
	area.name = rec.id
	area.position = (lo + hi) * 0.5
	area.collision_layer = 0
	area.collision_mask = 0
	var box := BoxShape3D.new()
	box.size = hi - lo
	var cs := CollisionShape3D.new()
	cs.name = "shape"
	cs.shape = box
	area.add_child(cs)
	var mesh := BoxMesh.new()
	mesh.size = box.size
	var mi := MeshInstance3D.new()
	mi.name = "mesh"
	mi.mesh = mesh
	mi.material_override = _material(RECOVERY_COLOR)
	area.add_child(mi)
	return area
