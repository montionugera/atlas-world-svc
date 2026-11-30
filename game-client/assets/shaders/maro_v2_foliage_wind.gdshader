shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

// Town Pipeline v2 — Calibrated 3-Tier Foliage Wind Shader (Godot 4.7 Forward+)
// Eliminates "hurricane potted-plant" shaking by clamping vertex displacement strictly to max_disp_m:
//   - TreeCanopy:  max_disp_m = 0.075, wind_strength = 0.30 (calm coastal breeze)
//   - GroundBush:  max_disp_m = 0.014, wind_strength = 0.10 (soft rustle)
//   - PottedPlant: max_disp_m = 0.003, wind_strength = 0.02 (near-still gentle shimmer!)

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap, hint_default_white;
uniform vec4 tint_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform vec4 shadow_tint : source_color = vec4(0.24, 0.46, 0.62, 1.0);
uniform vec4 bounce_tint : source_color = vec4(0.20, 0.42, 0.36, 1.0);
uniform vec4 backlight_color : source_color = vec4(0.94, 0.92, 0.48, 1.0);
uniform float backlight_strength : hint_range(0.0, 1.5) = 0.45;
uniform float wrap_amount : hint_range(0.0, 1.2) = 0.42;
uniform float rim_strength : hint_range(0.0, 1.0) = 0.20;
uniform float bounce_lift : hint_range(0.0, 0.4) = 0.06;
uniform float alpha_scissor : hint_range(0.1, 0.9) = 0.30;
uniform float albedo_gamma : hint_range(0.8, 1.4) = 1.02;
uniform float albedo_saturation : hint_range(0.4, 1.4) = 0.88;

uniform float time_offset = 0.0;
uniform bool use_manual_time = false;
uniform float manual_time = 0.0;
uniform vec2 wind_direction = vec2(0.86, 0.51);
uniform float wind_strength : hint_range(0.0, 1.0) = 0.25;
uniform float sway_speed : hint_range(0.1, 3.0) = 0.90;
uniform float flutter_speed : hint_range(0.1, 4.0) = 1.40;
uniform float max_disp_m : hint_range(0.0, 0.12) = 0.06;
uniform float actor_push_strength : hint_range(0.0, 0.5) = 0.0;
uniform vec3 actor_pos = vec3(0.0, 0.0, 0.0);

varying vec3 v_sphere_normal_view;
varying vec3 v_sphere_normal_world;
varying vec3 v_world_pos;

void vertex() {
	float t = use_manual_time ? manual_time : (TIME + time_offset);
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 wdir = normalize(wind_direction);

	float h_sway = clamp(UV2.x, 0.0, 1.0);
	float edge_flt = clamp(UV2.y, 0.0, 1.0);
	if (h_sway < 0.001 && edge_flt < 0.001) {
		h_sway = clamp(VERTEX.y * 0.25, 0.0, 1.0);
		edge_flt = 0.30;
	}

	float gust_phase = dot(wp.xz, wdir) * 0.18 - t * sway_speed;
	float gust = 0.5 + 0.5 * sin(gust_phase);
	vec2 macro_xz = wdir * (sin(gust_phase) * 0.65 + (gust - 0.5) * 0.35) * wind_strength * h_sway * max_disp_m;

	float flt_phase = t * flutter_speed + wp.x * 1.4 + wp.z * 1.2;
	vec3 flt = vec3(
		sin(flt_phase),
		cos(flt_phase * 1.15) * 0.45,
		cos(flt_phase * 0.90)
	) * (0.28 * wind_strength * edge_flt * max_disp_m);

	vec3 disp = vec3(macro_xz.x, 0.0, macro_xz.y) + flt;
	// Hard physical clamp so NO plant or bush can EVER shake violently!
	float dlen = length(disp);
	if (dlen > max_disp_m) {
		disp *= (max_disp_m / max(dlen, 0.0001));
	}

	if (actor_push_strength > 0.001) {
		vec2 to_leaf = wp.xz - actor_pos.xz;
		float adist = length(to_leaf);
		if (adist < 0.95 && abs(wp.y - actor_pos.y) < 1.3) {
			float push = smoothstep(0.95, 0.20, adist) * actor_push_strength * min(max_disp_m * 4.0, 0.08);
			vec2 pdir = adist > 0.001 ? normalize(to_leaf) : vec2(1.0, 0.0);
			disp.xz += pdir * push;
		}
	}

	mat3 inv_model = inverse(mat3(MODEL_MATRIX));
	VERTEX += inv_model * disp;

	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_sphere_normal_view = normalize((MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_sphere_normal_world = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec4 tex = texture(albedo_texture, UV);
	vec3 tex_rich = pow(max(tex.rgb, vec3(0.001)), vec3(albedo_gamma));
	float luma = dot(tex_rich, vec3(0.299, 0.587, 0.114));
	vec3 tex_sat = mix(vec3(luma), tex_rich, albedo_saturation);
	vec3 safe_vcol = clamp(COLOR.rgb, vec3(0.45), vec3(1.25));
	ALBEDO = clamp(tex_sat * safe_vcol * tint_color.rgb, vec3(0.0), vec3(0.94));
	ALPHA = tex.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
	ROUGHNESS = 0.86;
	SPECULAR = 0.04;
	NORMAL = normalize(v_sphere_normal_view);
	float up_fac = clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0);
	EMISSION = ALBEDO * mix(bounce_tint.rgb, shadow_tint.rgb, up_fac) * bounce_lift;
}

void light() {
	float ndotl = dot(NORMAL, LIGHT);
	float wrapped = clamp((ndotl + wrap_amount) / (1.0 + wrap_amount), 0.0, 1.0);
	float lit = smoothstep(0.10, 0.55, wrapped) * (0.20 + 0.80 * clamp(ATTENUATION, 0.0, 1.0));
	vec3 shd = ALBEDO * shadow_tint.rgb * 0.62;
	vec3 sun = ALBEDO * vec3(1.04, 1.00, 0.88) * 1.12;
	float back = pow(clamp(dot(-LIGHT, VIEW), 0.0, 1.0), 2.5) * backlight_strength * (0.35 + 0.65 * lit);
	DIFFUSE_LIGHT += (mix(shd, sun, lit) + backlight_color.rgb * ALBEDO * back) * LIGHT_COLOR;
}
