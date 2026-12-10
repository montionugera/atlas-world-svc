shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_toon, specular_disabled, shadows_disabled;

// Face base albedo (from GLB Face material)
uniform sampler2D base_face_albedo : source_color, filter_linear_mipmap, hint_default_white;

// Iris mask: R=left iris, G=right iris, B=sclera/catchlight preserve
uniform sampler2D iris_mask_texture : filter_linear_mipmap, hint_default_black;

// Eye colors (single or heterochromia)
uniform vec4 eye_color_left : source_color = vec4(0.25, 0.60, 0.85, 1.0);
uniform vec4 eye_color_right : source_color = vec4(0.25, 0.60, 0.85, 1.0);

// Eyebrow overlay (alpha-blended)
uniform sampler2D eyebrow_overlay_texture : filter_linear_mipmap, hint_default_transparent;
uniform vec4 eyebrow_color : source_color = vec4(0.25, 0.20, 0.18, 1.0);

// Makeup overlay (optional alpha-blended)
uniform sampler2D makeup_overlay_texture : filter_linear_mipmap, hint_default_transparent;

// Anime face shading
uniform vec4 shadow_tint : source_color = vec4(0.75, 0.70, 0.75, 1.0);
uniform float rim_strength : hint_range(0.0, 0.3) = 0.09;
uniform float rim_tint : hint_range(0.0, 1.0) = 0.25;
uniform float emission_boost : hint_range(0.0, 0.3) = 0.14;

// Iris luma normalization factor (~0.10-0.15 for typical GLB iris linear luma of 0.058)
const float IRIS_LUMA_NORM = 0.12;

void fragment() {
    vec4 base = texture(base_face_albedo, UV);
    vec4 mask = texture(iris_mask_texture, UV);

    // Apply iris colors via smoothstep thresholding
    float left_mask = smoothstep(0.05, 0.25, mask.r);
    float right_mask = smoothstep(0.05, 0.25, mask.g);

    // Preserve white catchlights/sclera via mask.b (soft ramp so edges blend)
    float preserve_white = 1.0 - smoothstep(0.2, 0.6, mask.b);

    // Normalize linear iris luma before tinting so bright colors don't crush to black
    // (base_face_albedo iris regions average ~0.058 linear luma)
    float base_luma = dot(base.rgb, vec3(0.2126, 0.7152, 0.0722));
    float norm_factor = base_luma > 0.001 ? IRIS_LUMA_NORM / base_luma : 1.0;
    vec3 iris_base = clamp(base.rgb * norm_factor, vec3(0.0), vec3(1.0));

    vec3 iris_tinted = base.rgb;
    iris_tinted = mix(iris_tinted, eye_color_left.rgb * iris_base * preserve_white + base.rgb * (1.0 - preserve_white), left_mask);
    iris_tinted = mix(iris_tinted, eye_color_right.rgb * iris_base * preserve_white + base.rgb * (1.0 - preserve_white), right_mask);

    // Eyebrow overlay (alpha-blended)
    vec4 brow = texture(eyebrow_overlay_texture, UV);
    vec3 brow_tinted = eyebrow_color.rgb * brow.rgb;
    iris_tinted = mix(iris_tinted, brow_tinted, brow.a * eyebrow_color.a);

    // Makeup overlay (optional)
    vec4 makeup = texture(makeup_overlay_texture, UV);
    iris_tinted = mix(iris_tinted, makeup.rgb, makeup.a);

    ALBEDO = iris_tinted;
    ROUGHNESS = 0.95;
    SPECULAR = 0.0;

    // Warm emission bounce for crisp day/night lighting
    EMISSION = ALBEDO * vec3(0.32, 0.28, 0.28) * emission_boost;
}

void light() {
    // Anime porcelain face: Toon diffuse normalized by PI with shadows_disabled
    // so dim/secondary lights never double-add ambient and 0% of face clips white
    float n_dot_l = max(dot(NORMAL, LIGHT), 0.0);
    float cel = smoothstep(0.25, 0.35, n_dot_l * ATTENUATION);
    vec3 norm_light = LIGHT_COLOR / PI;
    vec3 light_color = mix(shadow_tint.rgb * norm_light * ALBEDO, norm_light * ALBEDO, cel);

    // Subtle rim light
    float n_dot_v = 1.0 - max(dot(NORMAL, VIEW), 0.0);
    float rim = smoothstep(0.6, 0.9, n_dot_v * n_dot_l) * rim_strength;
    vec3 rim_contribution = mix(norm_light, ALBEDO, rim_tint) * rim;

    DIFFUSE_LIGHT += light_color + rim_contribution;
}
