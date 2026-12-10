shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_toon, specular_disabled;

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

void fragment() {
    vec4 base = texture(base_face_albedo, UV);
    vec4 mask = texture(iris_mask_texture, UV);

    // Apply iris colors via smoothstep thresholding
    float left_mask = smoothstep(0.05, 0.25, mask.r);
    float right_mask = smoothstep(0.05, 0.25, mask.g);

    vec3 iris_tinted = base.rgb;
    iris_tinted = mix(iris_tinted, eye_color_left.rgb * base.rgb, left_mask);
    iris_tinted = mix(iris_tinted, eye_color_right.rgb * base.rgb, right_mask);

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
    // Anime porcelain face: Toon diffuse with shadow-receive disabled feel
    float n_dot_l = max(dot(NORMAL, LIGHT), 0.0);
    float cel = step(0.3, n_dot_l * ATTENUATION);
    vec3 light_color = mix(shadow_tint.rgb * ALBEDO, LIGHT_COLOR * ALBEDO, cel);

    // Subtle rim light
    float n_dot_v = 1.0 - max(dot(NORMAL, VIEW), 0.0);
    float rim = smoothstep(0.6, 0.9, n_dot_v * n_dot_l) * rim_strength;
    vec3 rim_contribution = mix(LIGHT_COLOR, ALBEDO, rim_tint) * rim;

    DIFFUSE_LIGHT += light_color + rim_contribution;
}
