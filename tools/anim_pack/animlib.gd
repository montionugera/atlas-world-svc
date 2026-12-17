extends RefCounted
# Shared by build_glb_v1.gd and verify_glb_v1.gd.
const LOOP := ["Idle", "Walk", "Run", "CombatIdle"]
static func sha(path: String) -> String:
	return FileAccess.get_sha256(path) if FileAccess.file_exists(path) else ""

# Loads one approved clip from an imported source, retargeted to SourceSkeleton:<bone>. Frees the scene.
static func source_clip(glb: String, clip: String) -> Animation:
	var packed: PackedScene = load(glb)
	if packed == null: return null
	var root := packed.instantiate()
	var ap: AnimationPlayer = root.get_node_or_null("AnimationPlayer")
	var a: Animation = null
	if ap != null and ap.has_animation(clip):
		a = ap.get_animation(clip).duplicate(true)
	root.free()
	if a == null: return null
	for t in range(a.get_track_count() - 1, -1, -1):
		var p := a.track_get_path(t)
		var ty := a.track_get_type(t)
		var bone_track := ty == Animation.TYPE_POSITION_3D or ty == Animation.TYPE_ROTATION_3D or ty == Animation.TYPE_SCALE_3D
		if not bone_track or p.get_subname_count() != 1 or str(p.get_concatenated_names()) != "%GeneralSkeleton":
			a.remove_track(t); continue
		a.track_set_path(t, NodePath("SourceSkeleton:" + str(p.get_subname(0))))
	a.loop_mode = Animation.LOOP_LINEAR if clip in LOOP else Animation.LOOP_NONE
	return a

# {"Bone|type": [times PackedFloat32Array, values PackedFloat32Array]}
static func flat(a: Animation) -> Dictionary:
	var d := {}
	for t in a.get_track_count():
		var times := PackedFloat32Array(); var vals := PackedFloat32Array()
		var ty := a.track_get_type(t)
		for k in a.track_get_key_count(t):
			times.append(a.track_get_key_time(t, k))
			var v = a.track_get_key_value(t, k)
			if ty == Animation.TYPE_ROTATION_3D: vals.append_array([v.x, v.y, v.z, v.w])
			else: vals.append_array([v.x, v.y, v.z])
		d["%s|%d" % [str(a.track_get_path(t)).get_slice(":", 1), ty]] = [times, vals]
	return d
