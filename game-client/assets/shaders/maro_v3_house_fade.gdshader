shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform vec4 albedo_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float albedo_saturation : hint_range(0.0, 1.5) = 0.88;
uniform float roughness_val : hint_range(0.1, 1.0) = 0.84;
uniform float specular_val : hint_range(0.0, 1.0) = 0.16;
uniform vec4 shadow_tint : source_color = vec4(0.50, 0.55, 0.76, 1.0);
uniform vec4 sun_tint : source_color = vec4(1.04, 0.96, 0.86, 1.0);
uniform float wrap_amount : hint_range(0.0, 0.8) = 0.24;

instance uniform float fade_amount : instance_index(0), hint_range(0.0, 1.0) = 0.0;
instance uniform vec3 fade_player_pos : instance_index(1) = vec3(0.0, 0.0, 0.0);
instance uniform vec4 district_plaster_tint : instance_index(2), source_color = vec4(1.0, 1.0, 1.0, 1.0);
instance uniform vec4 district_roof_tint : instance_index(3), source_color = vec4(1.0, 1.0, 1.0, 1.0);

float ign(vec2 frag_xy) {
    return fract(52.9829189 * fract(dot(frag_xy, vec2(0.06711056, 0.00583715))));
}

void fragment() {
    if (fade_amount > 0.005) {
        float t_dissolve = smoothstep(0.0, 1.0, clamp(fade_amount, 0.0, 1.0)) * 0.75;
        if (ign(FRAGCOORD.xy) < t_dissolve) {
            discard;
        }
    }

    vec3 raw_tex = texture(albedo_texture, UV).rgb;
    float luma = dot(raw_tex, vec3(0.299, 0.587, 0.114));
    vec3 sat_tex = mix(vec3(luma), raw_tex, albedo_saturation);
    vec3 district_tint = mix(district_plaster_tint.rgb, district_roof_tint.rgb, 0.25);
    vec3 surf = sat_tex * albedo_tint.rgb * mix(vec3(1.0), district_tint, 0.25);
    ALBEDO = clamp(surf, vec3(0.0), vec3(0.96));
    ROUGHNESS = roughness_val;
    SPECULAR = specular_val;
}

void light() {
    float ndotl = dot(NORMAL, LIGHT);
    float wrapped = clamp((ndotl + wrap_amount) / max(1.0 + wrap_amount, 0.001), 0.0, 1.0);
    float lit = smoothstep(0.06, 0.54, wrapped) * (0.14 + 0.86 * clamp(ATTENUATION, 0.0, 1.0));
    vec3 shd_col = ALBEDO * shadow_tint.rgb * 0.54;
    vec3 lit_col = ALBEDO * sun_tint.rgb * 1.08;
    DIFFUSE_LIGHT += mix(shd_col, lit_col, lit) * LIGHT_COLOR;
}
