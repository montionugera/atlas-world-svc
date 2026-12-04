extends RefCounted
## F-322: clamps studio prop PBR to the explicit asset_key -> profile map in prop_pbr_profiles.json.
## Godot multiplies roughness/metallic factors by their texture channel, so a clamp on the factor alone
## cannot raise a dark roughness texel: the channel itself is remapped on a duplicated ImageTexture.

const PROFILES_PATH := "res://assets/data/prop_pbr_profiles.json"
const MANIFEST_PATH := "res://assets/catalog-manifest.json"
const STUDIO_CACHE_PREFIX := "res://studio-cache/"
# shortcut: remapped ORM maps are capped at 512 px (GDScript per-texel loop cost); move to a compute/import step if props need finer roughness detail.
const REMAP_MAX_PX := 512

static var _loaded := false
static var _profiles: Dictionary = {}
static var _props: Dictionary = {}
static var _scene_keys: Dictionary = {}


static func profile_for_key(asset_key: String) -> Dictionary:
	_ensure_loaded()
	var pid := str(_props.get(asset_key, ""))
	var prof = _profiles.get(pid, {})
	return prof if prof is Dictionary else {}


static func key_for_scene(scene_path: String) -> String:
	if not scene_path.begins_with(STUDIO_CACHE_PREFIX):
		return ""
	_ensure_loaded()
	return str(_scene_keys.get(scene_path, ""))


## Returns `scene` untouched when the path has no profile; otherwise a re-packed, calibrated copy.
static func calibrated_scene(scene: PackedScene, scene_path: String) -> PackedScene:
	if scene == null:
		return scene
	var prof := profile_for_key(key_for_scene(scene_path))
	if prof.is_empty():
		return scene
	var inst := scene.instantiate()
	calibrate_node(inst, prof)
	var out := PackedScene.new()
	var err := out.pack(inst)
	inst.free()
	if err != OK:
		push_warning("[PropPbrCalibrator] pack failed for %s (err %d); using uncalibrated scene" % [scene_path, err])
		return scene
	return out


static func calibrate_node(root: Node, prof: Dictionary) -> int:
	var changed := 0
	var tex_cache := {}
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		stack.append_array(cur.get_children())
		var mi := cur as MeshInstance3D
		if mi == null or mi.mesh == null:
			continue
		var mesh := mi.mesh.duplicate() as Mesh
		var mesh_changed := false
		for si in range(mesh.get_surface_count()):
			var sm := mesh.surface_get_material(si) as BaseMaterial3D
			if sm != null:
				mesh.surface_set_material(si, calibrate_material(sm, prof, tex_cache))
				mesh_changed = true
				changed += 1
			var om := mi.get_surface_override_material(si) as BaseMaterial3D
			if om != null:
				mi.set_surface_override_material(si, calibrate_material(om, prof, tex_cache))
				changed += 1
		if mesh_changed:
			mi.mesh = mesh
	return changed


## Returns a calibrated duplicate; `src` (often a shared cached resource) is never mutated.
static func calibrate_material(src: BaseMaterial3D, prof: Dictionary, tex_cache := {}) -> BaseMaterial3D:
	var min_r := float(prof.get("min_roughness", 0.0))
	var max_m := float(prof.get("max_metallic", 1.0))
	var mat := src.duplicate() as BaseMaterial3D
	var is_orm := mat is ORMMaterial3D
	var rt: Texture2D = (mat as ORMMaterial3D).orm_texture if is_orm else mat.roughness_texture
	var mt: Texture2D = (mat as ORMMaterial3D).orm_texture if is_orm else mat.metallic_texture
	var r_ch: int = BaseMaterial3D.TEXTURE_CHANNEL_GREEN if is_orm else mat.roughness_texture_channel
	var m_ch: int = BaseMaterial3D.TEXTURE_CHANNEL_BLUE if is_orm else mat.metallic_texture_channel

	if rt == null:
		mat.roughness = maxf(mat.roughness, min_r)
	if mt == null:
		mat.metallic = minf(mat.metallic, max_m)

	var shared := rt != null and rt == mt and r_ch != m_ch and r_ch != BaseMaterial3D.TEXTURE_CHANNEL_GRAYSCALE and m_ch != BaseMaterial3D.TEXTURE_CHANNEL_GRAYSCALE
	if shared:
		var both := _remapped(tex_cache, rt, r_ch, mat.roughness, min_r, m_ch, mat.metallic, max_m)
		if both != null:
			_set_roughness_tex(mat, is_orm, both)
			_set_metallic_tex(mat, is_orm, both)
		else:
			mat.roughness = maxf(mat.roughness, min_r)
			mat.metallic = minf(mat.metallic, max_m)
		return mat

	if rt != null:
		var rtex := _remapped(tex_cache, rt, r_ch, mat.roughness, min_r, -1, 1.0, 1.0)
		if rtex != null:
			_set_roughness_tex(mat, is_orm, rtex)
		else:
			mat.roughness = maxf(mat.roughness, min_r)
	if mt != null:
		var mtex := _remapped(tex_cache, mt, -1, 1.0, 0.0, m_ch, mat.metallic, max_m)
		if mtex != null:
			_set_metallic_tex(mat, is_orm, mtex)
		else:
			mat.metallic = minf(mat.metallic, max_m)
	return mat


static func _set_roughness_tex(mat: BaseMaterial3D, is_orm: bool, tex: Texture2D) -> void:
	if is_orm:
		(mat as ORMMaterial3D).orm_texture = tex
	else:
		mat.roughness_texture = tex
	mat.roughness = 1.0


static func _set_metallic_tex(mat: BaseMaterial3D, is_orm: bool, tex: Texture2D) -> void:
	if is_orm:
		(mat as ORMMaterial3D).orm_texture = tex
	else:
		mat.metallic_texture = tex
	mat.metallic = 1.0


## Bakes factor * channel into the texel and clamps it: roughness up to r_min, metallic down to m_max.
## A channel of -1 is left as is. Returns null when the texture has no readable image.
static func _remapped(cache: Dictionary, tex: Texture2D, r_ch: int, r_scale: float, r_min: float, m_ch: int, m_scale: float, m_max: float) -> Texture2D:
	var key := "%d|%d|%.4f|%.4f|%d|%.4f|%.4f" % [tex.get_instance_id(), r_ch, r_scale, r_min, m_ch, m_scale, m_max]
	if cache.has(key):
		return cache[key][1]
	var img := tex.get_image()
	if img == null or img.is_empty() or (img.is_compressed() and img.decompress() != OK):
		push_warning("[PropPbrCalibrator] cannot read %s; falling back to scalar clamp" % tex.resource_path)
		return null
	img.clear_mipmaps()
	var longest := maxi(img.get_width(), img.get_height())
	if longest > REMAP_MAX_PX:
		var k := float(REMAP_MAX_PX) / float(longest)
		img.resize(maxi(1, int(img.get_width() * k)), maxi(1, int(img.get_height() * k)), Image.INTERPOLATE_BILINEAR)
	img.convert(Image.FORMAT_RGBA8)
	var r_lut := _lut(r_scale, r_min, 1.0)
	var m_lut := _lut(m_scale, 0.0, m_max)
	var data := img.get_data()
	for i in range(0, data.size(), 4):
		_apply(data, i, r_ch, r_lut)
		_apply(data, i, m_ch, m_lut)
	img.set_data(img.get_width(), img.get_height(), false, Image.FORMAT_RGBA8, data)
	img.generate_mipmaps()
	var out := ImageTexture.create_from_image(img)
	cache[key] = [tex, out]  # holding `tex` keeps its instance id from being reused
	return out


static func _lut(scale: float, lo: float, hi: float) -> PackedByteArray:
	var lut := PackedByteArray()
	lut.resize(256)
	var lo_b := int(ceil(lo * 255.0))
	var hi_b := int(floor(hi * 255.0))
	for x in range(256):
		lut[x] = clampi(int(round(x * scale)), lo_b, hi_b)
	return lut


static func _apply(data: PackedByteArray, i: int, ch: int, lut: PackedByteArray) -> void:
	if ch < 0:
		return
	if ch == BaseMaterial3D.TEXTURE_CHANNEL_GRAYSCALE:
		for c in range(3):
			data[i + c] = lut[data[i + c]]
	else:
		data[i + ch] = lut[data[i + ch]]


static func _ensure_loaded() -> void:
	if _loaded:
		return
	_loaded = true
	var doc = _read_json(PROFILES_PATH)
	if doc is Dictionary:
		var profiles = doc.get("profiles", {})
		var props = doc.get("props", {})
		_profiles = profiles if profiles is Dictionary else {}
		_props = props if props is Dictionary else {}
	var man = _read_json(MANIFEST_PATH)
	var entries = man.get("entries", {}) if man is Dictionary else {}
	if entries is Dictionary:
		for k in entries:
			var e = entries[k]
			if e is Dictionary and str(e.get("scene", "")).begins_with(STUDIO_CACHE_PREFIX):
				var full := str(k)
				_scene_keys[str(e.scene)] = full.substr(full.find(":") + 1)


static func _read_json(path: String) -> Variant:
	if not FileAccess.file_exists(path):
		push_warning("[PropPbrCalibrator] missing %s; calibration disabled for it" % path)
		return null
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(path))
	if parsed == null:
		push_warning("[PropPbrCalibrator] invalid JSON in %s" % path)
	return parsed
