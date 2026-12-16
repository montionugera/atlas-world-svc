extends SceneTree
# usage: -- <approved pins.json> <glb>. Reads the bytes the way the game will, compares every key with the approved source.
const L := preload("res://tools/animlib.gd")
func _init():
	var a := OS.get_cmdline_user_args()
	if a.size() != 2:
		printerr("usage: -- <approved pins.json> <glb>"); print("[AnimPackVerify] VERDICT FAIL (usage)"); quit(1); return
	var n := _verify(a[0], a[1])
	print("[AnimPackVerify] VERDICT ", "PASS" if n == 0 else "FAIL (%d)" % n)
	quit(0 if n == 0 else 1)
func _verify(pins_path: String, glb: String) -> int:
	var bad := 0
	var pins: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(pins_path))
	for s in pins.sources:
		if L.sha(pins.sources[s].path) != pins.sources[s].sha256: print("FAIL source-pin ", s); bad += 1
	var g := GLTFDocument.new(); var st := GLTFState.new()
	if g.append_from_buffer(FileAccess.get_file_as_bytes(glb), "", st) != OK: print("FAIL parse"); return bad + 1
	var root := g.generate_scene(st, 30, false, false)
	var players := root.find_children("*", "AnimationPlayer", true, false)
	if players.size() != 1: print("FAIL player-count ", players.size()); root.free(); return bad + 1
	var ap: AnimationPlayer = players[0]
	var names := []
	for n in ap.get_animation_list(): names.append(str(n))
	for n in names:
		if not pins.clips.has(n): print("FAIL extra-clip ", n); bad += 1
	for clip in pins.clips:
		var c: Dictionary = pins.clips[clip]
		if not names.has(clip): print("FAIL missing-clip ", clip); bad += 1; continue
		var got := ap.get_animation(clip)
		var want := L.source_clip(pins.sources[c.source].path, clip)
		if want == null: print("FAIL missing-source-clip ", clip); bad += 1; continue
		var gf := {}
		for t in got.get_track_count():
			var p := got.track_get_path(t)
			var bone := str(p).get_slice(":", 1) if p.get_subname_count() > 0 else str(p.get_name(p.get_name_count() - 1))
			gf["%s|%d" % [bone, got.track_get_type(t)]] = t
		var wf := L.flat(want)
		var why := ""
		if wf.size() != int(c.tracks) or gf.size() != got.get_track_count(): why = "pin/dup tracks"
		if absf(got.length - float(c.lengthSec)) > 1e-4 or absf(want.length - got.length) > 1e-4: why += " length %.4f want %.4f" % [got.length, want.length]
		if gf.size() != wf.size(): why += " tracks %d want %d" % [gf.size(), wf.size()]
		var maxdeg := 0.0; var maxpos := 0.0; var keys := 0
		var wt := {}
		for t in want.get_track_count(): wt["%s|%d" % [str(want.track_get_path(t)).get_slice(":", 1), want.track_get_type(t)]] = t
		for k in wt:
			if not gf.has(k): why += " no-track " + k; break
			var t: int = gf[k]; var u: int = wt[k]; var ty := got.track_get_type(t)
			for i in range(int(round(want.length * 120)) + 1):
				var at := minf(i / 120.0, want.length); keys += 1
				if ty == Animation.TYPE_ROTATION_3D:
					var dq := got.rotation_track_interpolate(t, at).normalized().inverse() * want.rotation_track_interpolate(u, at).normalized()
					maxdeg = maxf(maxdeg, rad_to_deg(2.0 * asin(minf(1.0, Vector3(dq.x, dq.y, dq.z).length()))))
				elif ty == Animation.TYPE_POSITION_3D: maxpos = maxf(maxpos, got.position_track_interpolate(t, at).distance_to(want.position_track_interpolate(u, at)))
				else: maxpos = maxf(maxpos, got.scale_track_interpolate(t, at).distance_to(want.scale_track_interpolate(u, at)))
		if not (is_finite(maxdeg) and is_finite(maxpos) and maxdeg <= 0.05 and maxpos <= 0.0001): why += " values"
		if why != "": bad += 1
		print("ok   " if why == "" else "FAIL ", clip, " src=", c.source, " len=%.4f" % got.length, " tracks=", gf.size(), " samples=", keys, " rotErr=%.6fdeg posErr=%.8f" % [maxdeg, maxpos], " " + why if why != "" else "")
	root.free()
	return bad
