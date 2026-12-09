shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap, hint_default_white;
uniform vec4 tint_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform vec4 shadow_tint : source_color = vec4(0.26, 0.50, 0.58, 1.0);
uniform vec4 bounce_tint : source_color = vec4(0.22, 0.40, 0.38, 1.0);
uniform vec4 backlight_color : source_color = vec4(0.92, 0.90, 0.56, 1.0);
uniform float backlight_strength : hint_range(0.0, 2.0) = 0.20;
uniform float wrap_amount : hint_range(0.0, 1.2) = 0.24;
uniform float rim_strength : hint_range(0.0, 1.0) = 0.16;
uniform float bounce_lift : hint_range(0.0, 0.5) = 0.11;
uniform float alpha_scissor : hint_range(0.0, 0.9) = 0.50;
uniform float use_alpha_scissor : hint_range(0.0, 1.0) = 1.0;
uniform float albedo_gamma : hint_range(0.8, 1.4) = 1.02;
uniform float albedo_saturation : hint_range(0.4, 1.4) = 0.76;
// Opt-in scale on the sunlit band; 1.0 keeps the Maro Bell look.
uniform float lit_gain : hint_range(0.6, 1.2) = 1.0;

uniform vec4 aerial_haze_color : source_color = vec4(0.56, 0.74, 0.94, 1.0);
uniform float aerial_haze_strength : hint_range(0.0, 1.0) = 0.35;

uniform float time_offset = 0.0;
uniform vec2 wind_direction = vec2(0.86, 0.51);
uniform float wind_strength : hint_range(0.0, 2.5) = 1.00;
uniform float sway_speed : hint_range(0.1, 4.0) = 1.20;
uniform float flutter_speed : hint_range(0.5, 8.0) = 3.2;

uniform vec3 actor_pos = vec3(0.0, 0.0, 0.0);
uniform float actor_push_radius : hint_range(0.0, 3.0) = 1.25;
uniform float actor_push_strength : hint_range(0.0, 1.5) = 0.35;
instance uniform float fade_amount : instance_index(0), hint_range(0.0, 1.0) = 0.0;
instance uniform vec3 fade_player_pos : instance_index(1) = vec3(0.0, 0.0, 0.0);

varying vec3 v_sphere_normal_view;
varying vec3 v_sphere_normal_world;
varying vec3 v_world_pos;
varying float v_height_factor;
varying float v_gust_shimmer;
varying float v_cam_dist;

float ign(vec2 frag_xy) {
	return fract(52.9829189 * fract(dot(frag_xy, vec2(0.06711056, 0.00583715))));
}

void vertex() {
	float t = TIME + time_offset;
	vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 wdir = normalize(wind_direction);

	float h_sway = clamp(UV2.x, 0.0, 1.0);
	float edge_flutter = clamp(UV2.y, 0.0, 1.0);
	if (h_sway < 0.001 && edge_flutter < 0.001) {
		h_sway = clamp((VERTEX.y - 1.5) / 6.5, 0.0, 1.0);
		edge_flutter = 0.65;
	}

	float gust_phase = dot(world_pos.xz, wdir) * 0.24 - t * sway_speed;
	float gust = 0.5 + 0.5 * (sin(gust_phase) * 0.65 + sin(gust_phase * 1.85 + 1.2) * 0.35);

	float macro_amp = 0.14 * wind_strength * (h_sway * h_sway);
	vec2 macro_disp = wdir * (sin(gust_phase) * macro_amp + (gust - 0.5) * macro_amp * 0.55);
	float macro_y = -abs(sin(gust_phase)) * macro_amp * 0.12;

	float flt_phase = t * flutter_speed + world_pos.x * 1.6 + world_pos.z * 1.3 + world_pos.y * 0.9;
	float flt_amp = 0.034 * wind_strength * edge_flutter * (0.45 + 0.55 * gust);
	vec3 flutter = vec3(
		sin(flt_phase) * flt_amp,
		cos(flt_phase * 1.25 + 0.6) * flt_amp * 0.60,
		cos(flt_phase * 0.95 - 0.4) * flt_amp
	);

	vec3 world_disp = vec3(macro_disp.x, macro_y, macro_disp.y) + flutter;

	if (actor_push_strength > 0.001 && actor_push_radius > 0.01) {
		vec2 to_leaf = world_pos.xz - actor_pos.xz;
		float actor_dist = length(to_leaf);
		float low_weight = 1.0 - smoothstep(0.60, 1.50, max(world_pos.y - actor_pos.y, 0.0));
		if (actor_dist < actor_push_radius && low_weight > 0.001) {
			float push = smoothstep(actor_push_radius, 0.15, actor_dist) * actor_push_strength * low_weight * clamp(edge_flutter, 0.2, 1.0);
			vec2 push_dir = actor_dist > 0.001 ? normalize(to_leaf) : vec2(1.0, 0.0);
			world_disp.xz += push_dir * push * 0.24;
			world_disp.y -= push * 0.08;
		}
	}

	mat3 inv_model = inverse(mat3(MODEL_MATRIX));
	VERTEX += inv_model * world_disp;

	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_cam_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
	v_height_factor = h_sway;
	v_gust_shimmer = gust * edge_flutter;

	v_sphere_normal_view = normalize((MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_sphere_normal_world = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	if (fade_amount > 0.001) {
		vec3 seg = fade_player_pos - CAMERA_POSITION_WORLD;
		float seg_len = max(length(seg), 0.001);
		vec3 seg_dir = seg / seg_len;
		vec3 rel = v_world_pos - CAMERA_POSITION_WORLD;
		float proj = dot(rel, seg_dir);
		float in_front = step(0.0, proj) * (1.0 - smoothstep(seg_len + 0.4, seg_len + 2.6, proj));
		float perp = length(rel - seg_dir * clamp(proj, 0.0, seg_len));
		float corridor = in_front * (1.0 - smoothstep(1.1, 2.2, perp));
		float outer_dither = 0.0;
		float dither_cut = max(outer_dither, corridor * smoothstep(0.06, 0.40, fade_amount) * 1.15);
		if (dither_cut >= 0.99 || (dither_cut > 0.001 && ign(FRAGCOORD.xy) < dither_cut)) {
			discard;
		}
	}

	vec4 tex = texture(albedo_texture, UV);
	float mip_boost = 1.0 + clamp(v_cam_dist / 80.0, 0.0, 0.14);

	float crown_lift = mix(0.92, 1.08, clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0));
	vec3 tex_rich = pow(max(tex.rgb, vec3(0.001)), vec3(albedo_gamma));
	float tex_luma = dot(tex_rich, vec3(0.299, 0.587, 0.114));
	float eff_sat = clamp(albedo_saturation * 0.86, 0.35, 1.20);
	vec3 tex_sat = mix(vec3(tex_luma), tex_rich, eff_sat);
	vec3 safe_vcol = clamp(COLOR.rgb, vec3(0.18), vec3(1.35));
	vec3 base_col = tex_sat * safe_vcol * tint_color.rgb * crown_lift;
	float base_luma = dot(base_col, vec3(0.299, 0.587, 0.114));
	float green_dom = smoothstep(0.015, 0.12, base_col.g - max(base_col.r, base_col.b));
	base_col = mix(base_col, mix(vec3(base_luma), base_col, 0.88), green_dom);
	base_col *= (1.0 + v_gust_shimmer * 0.03);

	float aerial = smoothstep(115.0, 300.0, v_cam_dist) * aerial_haze_strength;
	base_col = mix(base_col, vec3(0.42, 0.64, 0.88), aerial * 0.44);

	ALBEDO = base_col;
	if (use_alpha_scissor >= 0.5) {
		ALPHA = clamp(tex.a * mip_boost, 0.0, 1.0);
		ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
	} else {
		ALPHA = 1.0;
		ALPHA_SCISSOR_THRESHOLD = 0.0;
	}
	ROUGHNESS = 0.88;
	SPECULAR = 0.03;
	NORMAL = normalize(v_sphere_normal_view);

	float up_fac = clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0);
	vec3 hemi_bounce = mix(bounce_tint.rgb, shadow_tint.rgb * vec3(0.84, 0.96, 0.92), up_fac);
	EMISSION = base_col * hemi_bounce * (bounce_lift * 0.52) * (0.42 + 0.58 * v_height_factor) + aerial_haze_color.rgb * aerial * 0.08;
}

void light() {
	float raw_ndotl = dot(NORMAL, LIGHT);
	float eff_wrap = min(wrap_amount, 0.24) * 0.72;
	float wrapped = clamp((raw_ndotl + eff_wrap) / (1.0 + eff_wrap), 0.0, 1.0);
	float top_crown = smoothstep(0.32, 0.68, v_sphere_normal_world.y) * smoothstep(0.42, 0.76, raw_ndotl);
	float sunlit_side = smoothstep(-0.10, 0.35, v_sphere_normal_world.y) * smoothstep(0.28, 0.62, raw_ndotl);
	float sun_crown_shield = clamp(max(top_crown, sunlit_side * 0.85), 0.0, 1.0);
	float effective_atten = mix(0.10 + 0.90 * ATTENUATION, 0.78 + 0.22 * ATTENUATION, sun_crown_shield);
	float cel_lit = smoothstep(0.34, 0.46, wrapped) * effective_atten;
	float crest = smoothstep(0.55, 0.86, wrapped) * (0.45 + 0.55 * clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0));

	float is_green = smoothstep(0.01, 0.10, ALBEDO.g - max(ALBEDO.r, ALBEDO.b));
	vec3 base_shd = shadow_tint.rgb * mix(vec3(0.84, 0.86, 0.96), vec3(0.68, 0.92, 0.98), is_green);
	float shd_luma = dot(base_shd, vec3(0.299, 0.587, 0.114));
	vec3 cool_shadow = mix(vec3(shd_luma), base_shd, 0.66);
	vec3 shd_col = ALBEDO * cool_shadow * LIGHT_COLOR * 0.40;
	vec3 lit_green = mix(vec3(1.12, 1.08, 0.89), vec3(1.24, 1.16, 0.86), crest);
	vec3 lit_other = mix(vec3(1.08, 1.06, 0.98), vec3(1.16, 1.12, 0.97), crest);
	vec3 lit_col = ALBEDO * LIGHT_COLOR * mix(lit_other, lit_green, is_green) * lit_gain;
	vec3 direct_diff = mix(shd_col, lit_col, cel_lit);

	float view_back = pow(clamp(dot(-LIGHT, VIEW), 0.0, 1.0), 2.8);
	float back_wrap = clamp((-raw_ndotl + 0.36) / 1.36, 0.0, 1.0);
	float sss_factor = (view_back * 0.82 + back_wrap * 0.18) * (0.18 + 0.82 * effective_atten);
	float sky_bounce = 0.08 * clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.22, 0.82, cel_lit);
	vec3 translucency = ALBEDO * backlight_color.rgb * LIGHT_COLOR * (sss_factor * backlight_strength * 0.40 + sky_bounce * 0.30);

	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	float sun_rim = fresnel * smoothstep(0.32, 0.82, wrapped) * effective_atten * rim_strength;
	vec3 rim_glow = backlight_color.rgb * LIGHT_COLOR * sun_rim;

	DIFFUSE_LIGHT += direct_diff + translucency + rim_glow;
}
