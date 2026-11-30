shader_type spatial;
render_mode depth_draw_opaque, cull_disabled, diffuse_toon, specular_disabled;

uniform vec4 albedo_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform sampler2D albedo_texture : source_color, filter_linear_mipmap, hint_default_white;
uniform float dissolve_progress : hint_range(0.0, 1.0) = 0.0;
uniform float edge_width : hint_range(0.01, 0.25) = 0.11;
uniform vec4 edge_color : source_color = vec4(1.0, 0.72, 0.26, 1.0);
uniform float edge_emission_strength : hint_range(0.0, 8.0) = 3.2;
uniform float noise_scale : hint_range(1.0, 20.0) = 5.5;
uniform float height_span : hint_range(0.2, 6.0) = 1.4;

varying vec3 v_local_pos;

float hash31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float value_noise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);

	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));

	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	vec4 tex = texture(albedo_texture, UV);
	if (tex.a * albedo_color.a < 0.5) {
		discard;
	}
	vec3 base_col = albedo_color.rgb * tex.rgb;

	float n1 = value_noise(v_local_pos * noise_scale);
	float n2 = value_noise(v_local_pos * (noise_scale * 2.13) + vec3(7.3, 1.9, 4.1));
	float noise = n1 * 0.68 + n2 * 0.32;
	float h_grad = clamp(v_local_pos.y / max(height_span, 0.2), 0.0, 1.0);
	float mask = mix(noise, h_grad, 0.36);

	float cutoff = dissolve_progress * (1.0 + edge_width);
	if (dissolve_progress >= 0.995 || mask < cutoff) {
		discard;
	}

	float edge = 1.0 - smoothstep(cutoff, cutoff + edge_width, mask);
	float active_edge = edge * step(0.001, dissolve_progress);

	ALBEDO = mix(base_col, edge_color.rgb, active_edge * 0.65);
	ROUGHNESS = 0.88;
	EMISSION = edge_color.rgb * (active_edge * edge_emission_strength);
}
