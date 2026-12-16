extends SceneTree
# usage: -- <pins.json> <out.glb>
const L := preload("res://tools/animlib.gd")
var bin := PackedByteArray()
var views := []; var accs := []
func _init():
	var a := OS.get_cmdline_user_args()
	if a.size() != 2:
		printerr("usage: -- <pins.json> <out.glb>"); quit(1); return
	quit(_build(a[0], a[1]))
func _acc(arr: PackedFloat32Array, type: String, n: int, minmax: bool) -> int:
	views.append({"buffer": 0, "byteOffset": bin.size(), "byteLength": arr.size() * 4})
	bin.append_array(arr.to_byte_array())
	var d := {"bufferView": views.size() - 1, "componentType": 5126, "count": arr.size() / n, "type": type}
	if minmax: d["min"] = [arr[0]]; d["max"] = [arr[arr.size() - 1]]
	accs.append(d)
	return accs.size() - 1
func _build(pins_path: String, out: String) -> int:
	var pins: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(pins_path))
	for s in pins.sources:
		var p: String = pins.sources[s].path
		if L.sha(p) != pins.sources[s].sha256:
			printerr("FAIL source-pin ", s, " got ", L.sha(p)); return 1
	var prof := SkeletonProfileHumanoid.new()
	var nodes := []; var idx := {}
	for i in prof.bone_size:
		var r := prof.get_reference_pose(i); var q := r.basis.get_rotation_quaternion()
		nodes.append({"name": str(prof.get_bone_name(i)), "translation": [r.origin.x, r.origin.y, r.origin.z], "rotation": [q.x, q.y, q.z, q.w]})
		idx[str(prof.get_bone_name(i))] = i
	var top := []
	for i in prof.bone_size:
		var par := str(prof.get_bone_parent(i))
		if par == "": top.append(i)
		else:
			var pn: Dictionary = nodes[idx[par]]
			if not pn.has("children"): pn["children"] = []
			pn["children"].append(i)
	nodes.append({"name": "SourceSkeleton", "children": top})
	var anims := []
	for clip in pins.clips:
		var c: Dictionary = pins.clips[clip]
		var an := L.source_clip(pins.sources[c.source].path, clip)
		if an == null: printerr("FAIL missing-clip ", clip); return 1
		var f := L.flat(an)
		if f.size() != int(c.tracks) or absf(an.length - float(c.lengthSec)) > 1e-4 or (an.loop_mode == Animation.LOOP_LINEAR) != bool(c.loop):
			printerr("FAIL clip-pin ", clip, " tracks=", f.size(), " len=", an.length, " loop=", an.loop_mode); return 1
		var keys := f.keys(); keys.sort()
		var ch := []; var sa := []; var tcache := {}
		for k in keys:
			var bone: String = k.get_slice("|", 0); var ty := int(k.get_slice("|", 1))
			if not idx.has(bone): printerr("FAIL unknown-bone ", bone); return 1
			var times: PackedFloat32Array = f[k][0]
			var th := times.to_byte_array().hex_encode().sha256_text()
			if not tcache.has(th): tcache[th] = _acc(times, "SCALAR", 1, true)
			var rot := ty == Animation.TYPE_ROTATION_3D
			sa.append({"input": tcache[th], "output": _acc(f[k][1], "VEC4" if rot else "VEC3", 4 if rot else 3, false), "interpolation": "LINEAR"})
			ch.append({"sampler": sa.size() - 1, "target": {"node": idx[bone], "path": {Animation.TYPE_POSITION_3D: "translation", Animation.TYPE_ROTATION_3D: "rotation", Animation.TYPE_SCALE_3D: "scale"}[ty]}})
		anims.append({"name": clip, "channels": ch, "samplers": sa})
	var doc := {"asset": {"version": "2.0", "generator": "atlas anim_pack build_glb_v1"}, "scene": 0, "scenes": [{"nodes": [nodes.size() - 1]}], "nodes": nodes, "animations": anims, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": bin.size()}]}
	var js := JSON.stringify(doc, "", true, true).to_utf8_buffer()
	while js.size() % 4: js.append(0x20)
	var h := PackedByteArray(); h.resize(20)
	h.encode_u32(0, 0x46546C67); h.encode_u32(4, 2); h.encode_u32(8, 28 + js.size() + bin.size()); h.encode_u32(12, js.size()); h.encode_u32(16, 0x4E4F534A)
	var b := PackedByteArray(); b.resize(8); b.encode_u32(0, bin.size()); b.encode_u32(4, 0x004E4942)
	var fo := FileAccess.open(out, FileAccess.WRITE)
	if fo == null: printerr("FAIL write ", out, " ", FileAccess.get_open_error()); return 1
	fo.store_buffer(h); fo.store_buffer(js); fo.store_buffer(b); fo.store_buffer(bin); fo.close()
	print("BUILT ", out, " sha=", L.sha(out), " clips=", anims.size())
	return 0
