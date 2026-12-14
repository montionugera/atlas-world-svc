extends SceneTree
const OUT := "res://assets/characters/animations/kevin_f_basic_motions_2_6.res"
const KEVIN := "res://src/kevin_f_basic_motions_2_6.glb"
func _init():
	var code := _build()
	quit(code)
func _build() -> int:
	var args := OS.get_cmdline_user_args()
	if args.size() != 1:
		printerr("usage: -- <idle glb stem>"); return 1
	var sources := {"Idle": "res://src/%s.glb" % args[0], "Walk": KEVIN, "Run": KEVIN}
	var lib := AnimationLibrary.new()
	for clip in ["Idle", "Walk", "Run"]:
		var packed: PackedScene = load(sources[clip])
		if packed == null:
			printerr("missing source ", sources[clip]); return 1
		var ap: AnimationPlayer = packed.instantiate().get_node("AnimationPlayer")
		if not ap.has_animation(clip):
			printerr("missing clip ", clip, " in ", sources[clip]); return 1
		var a: Animation = ap.get_animation(clip).duplicate(true)
		for t in range(a.get_track_count() - 1, -1, -1):
			var p: NodePath = a.track_get_path(t)
			var ty := a.track_get_type(t)
			var bone_track := ty == Animation.TYPE_POSITION_3D or ty == Animation.TYPE_ROTATION_3D or ty == Animation.TYPE_SCALE_3D
			if not bone_track or p.get_subname_count() != 1 or str(p.get_concatenated_names()) != "%GeneralSkeleton":
				print("drop ", clip, " ", p, " type=", ty); a.remove_track(t); continue
			a.track_set_path(t, NodePath("SourceSkeleton:" + str(p.get_subname(0))))
		a.loop_mode = Animation.LOOP_LINEAR
		var first := INF; var last := -INF
		for t in a.get_track_count():
			first = min(first, a.track_get_key_time(t, 0)); last = max(last, a.track_get_key_time(t, a.track_get_key_count(t) - 1))
		print("CLIP ", clip, " src=", sources[clip], " len=", a.length, " tracks=", a.get_track_count(), " first=", first, " last=", last)
		lib.add_animation(clip, a)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT.get_base_dir()))
	var err := ResourceSaver.save(lib, OUT)
	print("SAVE ", OUT, " err=", err)
	return 0 if err == OK else 1
