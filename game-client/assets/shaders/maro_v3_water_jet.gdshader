shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform vec4 core_aqua : source_color = vec4(0.38, 0.84, 0.96, 1.0);
uniform vec4 foam_white : source_color = vec4(0.96, 0.99, 1.00, 1.0);
uniform float flow_speed : hint_range(0.5, 8.0) = 2.5;
uniform float core_opacity : hint_range(0.1, 1.0) = 0.62;
uniform float fresnel_strength : hint_range(0.0, 1.5) = 0.80;

varying float v_local_y;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float periodic_noise(vec2 p, float period_x) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float i0x = mod(i.x, period_x);
    float i1x = mod(i.x + 1.0, period_x);
    float a = hash21(vec2(i0x, i.y));
    float b = hash21(vec2(i1x, i.y));
    float c = hash21(vec2(i0x, i.y + 1.0));
    float d = hash21(vec2(i1x, i.y + 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void vertex() {
    v_local_y = VERTEX.y;
    float s = 1.0 - clamp(UV.y, 0.0, 1.0);
    float env = sin(s * 3.14159);
    float pulse = 0.5 + 0.5 * sin(s * 18.0 - TIME * 11.0 + UV.x * 6.28318);
    float puff = (0.0055 + 0.0045 * pulse) * env;
    VERTEX += NORMAL * puff;
}

void fragment() {
    float t = TIME * flow_speed;
    float s_fall = 1.0 - clamp(UV.y, 0.0, 1.0);
    float n_streak = periodic_noise(vec2(UV.x * 8.0, UV.y * 2.4 + t * 1.45), 8.0);
    float n_fine = periodic_noise(vec2(UV.x * 16.0, UV.y * 5.0 + t * 2.35), 16.0);
    float n_slug = periodic_noise(vec2(UV.x * 5.0, UV.y * 1.8 + t * 1.85), 5.0);
    float streak_mask = smoothstep(0.22, 0.74, n_streak * 0.50 + n_fine * 0.50);
    float foam_slugs = smoothstep(0.52, 0.82, n_slug * 0.58 + n_streak * 0.42);
    float spray_glint = smoothstep(0.70, 0.92, n_fine) * (0.45 + 0.55 * s_fall);

    float ndotv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
    float soft_edge = smoothstep(0.0, 0.28, ndotv);
    float glint_rim = pow(1.0 - ndotv, 1.8) * fresnel_strength * soft_edge;

    float half_v_gate = smoothstep(-0.04, -0.10, v_local_y) * (1.0 - smoothstep(0.502, 0.52, UV.y));
    float edge_jitter = (n_streak * 0.60 + n_fine * 0.40 - 0.5) * 0.14;
    float entry_fade = smoothstep(0.0, 0.20, UV.y + edge_jitter * 0.65);
    float exit_full = 1.0 - smoothstep(0.78, 0.99, UV.y - edge_jitter * 0.65);
    float exit_half = 1.0 - smoothstep(0.34, 0.495, UV.y - edge_jitter * 0.35);
    float end_fade = entry_fade * exit_full * mix(1.0, exit_half, half_v_gate);

    float spout_froth = smoothstep(0.78, 0.96, UV.y) * 0.58;
    float splash_froth = (smoothstep(0.32, 0.04, UV.y) + smoothstep(0.32, 0.48, UV.y) * half_v_gate) * (0.72 + 0.28 * n_fine);
    float aeration = clamp(streak_mask * (0.44 + 0.44 * s_fall) + foam_slugs * 0.38 + spout_froth + splash_froth, 0.0, 1.0);

    vec3 col = mix(core_aqua.rgb, foam_white.rgb, clamp(aeration * 0.86 + glint_rim * 0.45 + spray_glint * 0.40, 0.0, 1.0));
    float streak_tail = mix(0.65, 1.0, streak_mask);
    float alpha = clamp(
        mix(core_opacity * 0.46, core_opacity * 1.18, clamp(aeration * 0.85 + glint_rim * 0.45, 0.0, 1.0))
        * soft_edge * end_fade * mix(streak_tail, 1.0, end_fade),
        0.0,
        0.86
    );

    ALBEDO = col;
    EMISSION = mix(core_aqua.rgb, foam_white.rgb, 0.78) * (aeration * 0.16 + glint_rim * 0.14 + spray_glint * 0.28) * end_fade;
    ROUGHNESS = mix(0.06, 0.26, aeration);
    SPECULAR = 0.90;
    ALPHA = alpha;
}
