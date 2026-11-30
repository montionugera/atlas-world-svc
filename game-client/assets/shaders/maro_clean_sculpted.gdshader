shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell Clean Town — Stylized Anime/Genshin Shader for Sculpted Hero Assets (Godot 4.7 Forward+)
// Preserves each sculpted GLB's crisp 1K-2K hand-painted albedo + normal map while harmonizing
// warm golden-afternoon sunlight, deep cool periwinkle-indigo shadows, sunlit Fresnel edge rim,
// foundation grounding contact AO, warm glowing golden windows, and cerulean distant aerial depth.

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, hint_default_white;
uniform sampler2D normal_texture : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool use_normal_map = false;
uniform float normal_scale : hint_range(0.0, 2.0) = 0.60;

uniform vec4 albedo_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float albedo_gamma : hint_range(0.75, 1.35) = 1.04;
uniform float albedo_saturation : hint_range(0.6, 1.45) = 0.88;
uniform float roughness_val : hint_range(0.25, 1.0) = 0.86;
uniform float specular_val : hint_range(0.0, 0.6) = 0.14;

uniform vec4 shadow_tint : source_color = vec4(0.32, 0.44, 0.78, 1.0);
uniform vec4 sun_tint : source_color = vec4(1.04, 0.96, 0.85, 1.0);
uniform float wrap_amount : hint_range(0.0, 0.6) = 0.14;
uniform float rim_strength : hint_range(0.0, 0.35) = 0.10;
uniform float ground_ao_height : hint_range(0.0, 1.5) = 0.85;
uniform float ground_ao_strength : hint_range(0.0, 0.5) = 0.28;
uniform float warm_window_glow : hint_range(0.0, 1.5) = 0.08;

instance uniform vec4 instance_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);

varying vec3 v_world_pos;
varying float v_local_y;
varying float v_cam_dist;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_local_y = VERTEX.y;
	v_cam_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
}

void fragment() {
	vec3 tex = texture(albedo_texture, UV).rgb;
	tex = pow(max(tex, vec3(0.0001)), vec3(albedo_gamma));
	float luma = dot(tex, vec3(0.299, 0.587, 0.114));
	vec3 surf = mix(vec3(luma), tex, albedo_saturation) * albedo_tint.rgb * instance_tint.rgb;

	// Subtle ground-contact darkening so sculpted facades feel deeply rooted into plaza flagstones
	float g_ao = 1.0 - (1.0 - smoothstep(0.0, max(ground_ao_height, 0.01), max(v_local_y, 0.0))) * ground_ao_strength;
	surf *= g_ao;

	// Subtle per-house organic watercolor tone drift (breaks repetition across clustered roofs/walls!)
	float world_shift = sin(v_world_pos.x * 0.13 + v_world_pos.z * 0.09) * 0.055;
	float world_luma = 0.95 + 0.09 * cos(v_world_pos.x * 0.11 - v_world_pos.z * 0.08);
	surf *= vec3(1.0 + world_shift, 1.0 + world_shift * 0.2, 1.0 - world_shift * 0.7) * world_luma;

	// Very restrained warm lantern/window catch ONLY on true sunlit-yellow panes (ZERO orange roof/stall bloom!)
	float warm_mask = smoothstep(0.92, 0.98, tex.r) * smoothstep(0.80, 0.92, tex.g) * smoothstep(0.45, 0.22, tex.b);
	vec3 win_emit = vec3(1.0, 0.82, 0.45) * warm_mask * warm_window_glow;

	// Gentle sky-blue aerial depth on distant sculpted hillside houses
	float arch_haze = smoothstep(95.0, 320.0, v_cam_dist) * 0.34;
	vec3 haze_col = vec3(0.44, 0.70, 0.95);
	surf = mix(surf, haze_col, arch_haze);

	ALBEDO = clamp(surf, vec3(0.0), vec3(0.92));
	ROUGHNESS = roughness_val;
	METALLIC = 0.0;
	SPECULAR = specular_val;
	AO = clamp(g_ao, 0.50, 1.0);
	AO_LIGHT_AFFECT = 0.52;
	EMISSION = win_emit + haze_col * arch_haze * 0.03;

	if (use_normal_map) {
		NORMAL_MAP = texture(normal_texture, UV).rgb;
		NORMAL_MAP_DEPTH = normal_scale;
	}
}

void light() {
	float ndotl = dot(NORMAL, LIGHT);
	float wrapped = clamp((ndotl + wrap_amount) / max(1.0 + wrap_amount, 0.001), 0.0, 1.0);
	float lit = smoothstep(0.04, 0.46, wrapped) * (0.06 + 0.94 * clamp(ATTENUATION, 0.0, 1.0));

	// Crisp Genshin sunlit-gold vs rich cool periwinkle-indigo shadow contrast (clear focal key-light hierarchy!)
	vec3 shd_col = ALBEDO * shadow_tint.rgb * 0.44;
	vec3 sun_col = ALBEDO * sun_tint.rgb * 1.12;
	vec3 diff_col = mix(shd_col, sun_col, lit);

	// Sunlit Fresnel rim catch on sculpted eaves, balconies & stone moldings
	float ndotv = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	float rim = pow(1.0 - ndotv, 2.8) * smoothstep(0.25, 0.85, lit) * rim_strength;
	DIFFUSE_LIGHT += (diff_col + ALBEDO * sun_tint.rgb * rim) * LIGHT_COLOR;

	// Restrained Schlick-GGX highlight (zero plastic blowout)
	vec3 half_vec = normalize(VIEW + LIGHT);
	float ndoth = max(dot(NORMAL, half_vec), 0.0);
	float raw_ndotl = max(ndotl, 0.0);
	float a = max(ROUGHNESS * ROUGHNESS, 0.06);
	float a2 = a * a;
	float denom = ndoth * ndoth * (a2 - 1.0) + 1.0;
	float ggx = a2 / (3.14159265 * max(denom * denom, 0.0001));
	float spec = min(ggx * raw_ndotl * specular_val * (1.0 - ROUGHNESS * 0.72) * 0.28, 0.16);
	SPECULAR_LIGHT += LIGHT_COLOR * spec * clamp(ATTENUATION, 0.0, 1.0);
}
