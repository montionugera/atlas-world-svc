shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform sampler2D normal_texture : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool use_normal_map = true;
uniform float normal_scale : hint_range(0.0, 2.0) = 0.55;
uniform vec2 uv_scale = vec2(1.0, 1.0);
uniform float atlas_gutter : hint_range(0.0, 0.08) = 0.015;
uniform float max_atlas_grad : hint_range(0.001, 0.05) = 0.0072;
uniform float roof_terracotta_uv_scale : hint_range(0.5, 4.0) = 1.55;
uniform float roof_blue_uv_scale : hint_range(0.5, 4.0) = 1.75;

uniform vec4 albedo_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float albedo_gamma : hint_range(0.7, 1.4) = 1.0;
uniform float albedo_saturation : hint_range(0.5, 1.6) = 0.96;

uniform float painterly_drift_strength : hint_range(0.0, 0.35) = 0.14;
uniform float painterly_macro_scale : hint_range(0.05, 2.0) = 0.28;
uniform float painterly_meso_scale : hint_range(0.2, 6.0) = 1.35;
uniform float vcol_strength : hint_range(0.0, 1.5) = 1.0;
uniform float ao_dark_power : hint_range(0.5, 2.0) = 1.08;
uniform float roughness_variation : hint_range(0.0, 0.35) = 0.12;

uniform vec4 shadow_tint : source_color = vec4(0.44, 0.50, 0.82, 1.0);
uniform vec4 sun_tint : source_color = vec4(1.00, 0.96, 0.88, 1.0);
uniform float wrap_amount : hint_range(0.0, 0.8) = 0.20;
uniform float shadow_floor : hint_range(0.0, 0.5) = 0.14;
uniform float edge_highlight_strength : hint_range(0.0, 0.4) = 0.08;

uniform float tile_variation_strength : hint_range(0.0, 0.35) = 0.24;
uniform vec2 tile_grid_size = vec2(8.0, 6.0);
uniform float tile_uv_offset_x = 0.47;

instance uniform float fade_amount : instance_index(0), hint_range(0.0, 1.0) = 0.0;
instance uniform vec3 fade_player_pos : instance_index(1) = vec3(0.0, 0.0, 0.0);
instance uniform vec4 district_plaster_tint : instance_index(2), source_color = vec4(1.0, 1.0, 1.0, 1.0);
instance uniform vec4 district_roof_tint : instance_index(3), source_color = vec4(1.0, 1.0, 1.0, 1.0);

varying vec3 v_world_pos;
varying float v_cam_dist;

float ign(vec2 frag_xy) {
	return fract(52.9829189 * fract(dot(frag_xy, vec2(0.06711056, 0.00583715))));
}

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.5);
	return fract(p.x * p.y);
}

float pnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm2(vec2 p) {
	float v = 0.0;
	float amp = 0.5;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int k = 0; k < 2; k++) {
		v += amp * pnoise(p);
		p = rot * p * 2.03 + vec2(11.3, 19.7);
		amp *= 0.5;
	}
	return v;
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_cam_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
}

void fragment() {
	float fade_alpha = 1.0;
	if (fade_amount > 0.005) {
		float t_dissolve = smoothstep(0.0, 1.0, clamp(fade_amount, 0.0, 1.0)) * 0.75;
		if (ign(FRAGCOORD.xy) < t_dissolve) {
			fade_alpha = 0.0;
		}
	}
	ALPHA = fade_alpha;
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	if (fade_alpha < 0.5) {
		discard;
	}

	int tile_id = clamp(int(round(UV2.x * 7.0)), 0, 7);
	float tint_mask = UV2.y;
	int col = tile_id % 4;
	int row = tile_id / 4;

	float tile_drift = painterly_drift_strength;
	float tile_vcol = vcol_strength;
	float tile_ao_pow = ao_dark_power;
	float tile_rough = 0.86;
	float tile_metal = 0.0;
	float tile_spec = 0.06;
	float tile_var = 0.0;
	vec2 tile_uv_mul = vec2(1.0);
	float tile_sat = albedo_saturation;
	vec3 tile_color_shift = vec3(1.0);

	if (tile_id == 0) {
		tile_drift = painterly_drift_strength;
		tile_vcol = vcol_strength;
		tile_ao_pow = ao_dark_power;
		tile_rough = 0.86;
		tile_metal = 0.0;
		tile_spec = 0.06;
	} else if (tile_id == 1) {
		tile_drift = 0.10;
		tile_vcol = 0.95;
		tile_ao_pow = 1.00;
		tile_rough = 0.86;
		tile_metal = 0.0;
		tile_spec = 0.24;
	} else if (tile_id == 2) {
		tile_drift = 0.12;
		tile_vcol = 0.95;
		tile_ao_pow = 1.00;
		tile_rough = 0.84;
		tile_metal = 0.0;
		tile_spec = 0.16;
	} else if (tile_id == 3) {
		tile_drift = 0.18;
		tile_vcol = vcol_strength;
		tile_ao_pow = ao_dark_power;
		tile_rough = 0.80;
		tile_metal = 0.0;
		tile_spec = 0.18;
	} else if (tile_id == 4) {
		tile_drift = 0.22;
		tile_vcol = vcol_strength;
		tile_ao_pow = 1.00;
		tile_rough = 0.85;
		tile_metal = 0.0;
		tile_spec = 0.12;
		tile_var = tile_variation_strength;
		tile_uv_mul = vec2(roof_terracotta_uv_scale);
	} else if (tile_id == 5) {
		tile_drift = 0.22;
		tile_vcol = vcol_strength;
		tile_ao_pow = 1.00;
		tile_rough = 0.85;
		tile_metal = 0.0;
		tile_spec = 0.13;
		tile_var = tile_variation_strength;
		tile_uv_mul = vec2(roof_blue_uv_scale * 0.82, roof_blue_uv_scale);
		tile_sat = albedo_saturation * 0.62;
		tile_color_shift = vec3(1.06, 0.98, 0.90);
	} else if (tile_id == 6) {
		tile_drift = 0.08;
		tile_vcol = 0.55;
		tile_ao_pow = 1.00;
		tile_rough = 0.38;
		tile_metal = 0.78;
		tile_spec = 0.65;
	} else {
		tile_drift = 0.06;
		tile_vcol = 0.60;
		tile_ao_pow = 1.00;
		tile_rough = 0.24;
		tile_metal = 0.55;
		tile_spec = 0.95;
	}

	vec2 uv_base = UV * uv_scale;
	vec2 ddx_base = dFdx(uv_base);
	vec2 ddy_base = dFdy(uv_base);

	vec2 tiled_uv = uv_base * tile_uv_mul;
	vec2 cell_size = vec2(0.25, 0.50);
	vec2 cell_origin = vec2(float(col), float(row)) * cell_size;
	float usable = max(1.0 - 2.0 * atlas_gutter, 0.01);
	vec2 atlas_uv = cell_origin + (vec2(atlas_gutter) + fract(tiled_uv) * usable) * cell_size;

	vec2 grad_scale = cell_size * usable * tile_uv_mul;
	vec2 ddx_atlas = ddx_base * grad_scale;
	vec2 ddy_atlas = ddy_base * grad_scale;
	float max_g = max(length(ddx_atlas), length(ddy_atlas));
	if (max_g > max_atlas_grad) {
		float s = max_atlas_grad / max_g;
		ddx_atlas *= s;
		ddy_atlas *= s;
	}

	vec3 tex = textureGrad(albedo_texture, atlas_uv, ddx_atlas, ddy_atlas).rgb;
	tex = pow(max(tex, vec3(0.0001)), vec3(albedo_gamma));

	float luma = dot(tex, vec3(0.299, 0.587, 0.114));
	vec3 surf = mix(vec3(luma), tex, tile_sat) * albedo_tint.rgb * tile_color_shift;
	if (tile_id == 0 && tint_mask > 0.25) {
		surf *= mix(vec3(1.0), district_plaster_tint.rgb, district_plaster_tint.a);
	} else if ((tile_id == 4 || tile_id == 5) && tint_mask > 0.25) {
		surf *= mix(vec3(1.0), district_roof_tint.rgb, district_roof_tint.a);
	}

	vec3 safe_vcol = clamp(COLOR.rgb, vec3(0.45), vec3(1.25));
	vec3 vcol_ao = pow(safe_vcol, vec3(tile_ao_pow));
	surf *= mix(vec3(1.0), vcol_ao, tile_vcol);

	if (tile_var > 0.001) {
		float tile_row = floor(tiled_uv.y * tile_grid_size.y);
		float u_shift = tiled_uv.x * tile_grid_size.x - tile_uv_offset_x + 0.5 * mod(tile_row, 2.0);
		vec2 cell = vec2(floor(u_shift), tile_row);
		float t_rnd = hash21(cell);
		float t_rnd2 = hash21(cell + vec2(17.3, 9.1));
		float lum_var = 1.0 + (t_rnd - 0.5) * 2.0 * tile_var;
		vec3 dust_shift = mix(vec3(0.95, 0.97, 1.04), vec3(1.04, 1.01, 0.96), t_rnd2);
		float row_v = fract(tiled_uv.y * tile_grid_size.y);
		float course_shadow = mix(0.84, 1.0, smoothstep(0.0, 0.14, row_v)) * mix(0.92, 1.0, smoothstep(1.0, 0.90, row_v));
		surf *= lum_var * mix(vec3(1.0), dust_shift, clamp(tile_var * 3.5, 0.0, 1.0)) * course_shadow;
	}

	float macro_n = fbm2(v_world_pos.xz * painterly_macro_scale + vec2(v_world_pos.y * 0.22));
	float meso_n = fbm2(v_world_pos.xy * painterly_meso_scale + vec2(v_world_pos.z * 0.70));
	float drift = clamp(macro_n * 0.58 + meso_n * 0.42, 0.0, 1.0);

	float lum_mod = mix(1.0 - tile_drift, 1.0 + tile_drift * 0.65, drift);
	vec3 hue_shift = mix(vec3(0.97, 0.99, 1.03), vec3(1.03, 1.00, 0.97), macro_n);
	surf *= lum_mod * mix(vec3(1.0), hue_shift, clamp(tile_drift * 6.0, 0.0, 1.0));

	float rough_val = tile_rough + (meso_n - 0.5) * roughness_variation;

	float arch_haze = smoothstep(160.0, 410.0, v_cam_dist) * 0.24;
	vec3 arch_haze_col = vec3(0.42, 0.66, 0.92);
	surf = mix(surf, arch_haze_col, arch_haze);

	ALBEDO = clamp(surf, vec3(0.0), vec3(0.96));
	ROUGHNESS = clamp(rough_val, 0.12, 0.96);
	METALLIC = tile_metal;
	SPECULAR = tile_spec;

	if (use_normal_map) {
		NORMAL_MAP = textureGrad(normal_texture, atlas_uv, ddx_atlas, ddy_atlas).rgb;
		NORMAL_MAP_DEPTH = normal_scale;
	}

	AO = clamp(dot(safe_vcol, vec3(0.3333)), 0.30, 1.0);
	AO_LIGHT_AFFECT = 0.42;
	EMISSION = arch_haze_col * arch_haze * 0.08;
}

void light() {
	float ndotl = dot(NORMAL, LIGHT);
	float wrapped = clamp((ndotl + wrap_amount) / max(1.0 + wrap_amount, 0.001), 0.0, 1.0);
	float lit = smoothstep(0.06, 0.52, wrapped) * mix(shadow_floor, 1.0, clamp(ATTENUATION, 0.0, 1.0));

	vec3 shd_col = ALBEDO * mix(shadow_tint.rgb, vec3(0.34, 0.45, 0.78), 0.50) * 0.46;
	vec3 sun_col = ALBEDO * mix(sun_tint.rgb, vec3(1.04, 0.96, 0.86), 0.54) * 1.12;
	vec3 diff_col = mix(shd_col, sun_col, lit);

	float ndotv = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	float edge_hi = mix(edge_highlight_strength, 0.28, METALLIC);
	float edge_fresnel = pow(1.0 - ndotv, 2.8) * smoothstep(0.28, 0.84, lit) * edge_hi;
	DIFFUSE_LIGHT += (diff_col + ALBEDO * sun_tint.rgb * edge_fresnel) * LIGHT_COLOR;

	vec3 half_vec = normalize(VIEW + LIGHT);
	float ndoth = max(dot(NORMAL, half_vec), 0.0);
	float raw_ndotl = max(ndotl, 0.0);
	float alpha_r = max(ROUGHNESS * ROUGHNESS, 0.04);
	float a2 = alpha_r * alpha_r;
	float denom = ndoth * ndoth * (a2 - 1.0) + 1.0;
	float ggx_d = a2 / (3.14159265 * max(denom * denom, 0.0001));
	float fresnel_schlick = mix(0.04, 1.0, pow(1.0 - max(dot(half_vec, VIEW), 0.0), 5.0));
	float spec_scale = SPECULAR_AMOUNT * (1.0 - ROUGHNESS * 0.72);
	float spec_intensity = min(ggx_d * fresnel_schlick * raw_ndotl * spec_scale * 0.34, 0.22);
	SPECULAR_LIGHT += LIGHT_COLOR * spec_intensity * clamp(ATTENUATION, 0.0, 1.0);
}
