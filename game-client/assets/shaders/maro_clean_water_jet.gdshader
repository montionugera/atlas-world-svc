shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Maro Bell Clean Asset Zoo — Animated Parabolic Water-Jet Ribbon Shader
// Designed for WaterJet_0..3 on astrolabe_fountain_clean.glb (UV.y = 1.0 at spout tip, 0.0 at basin splash).

uniform vec4 core_turquoise : source_color = vec4(0.10, 0.56, 0.74, 1.0);
uniform vec4 shallow_cyan : source_color = vec4(0.42, 0.84, 0.90, 1.0);
uniform vec4 foam_white : source_color = vec4(0.92, 0.96, 0.98, 1.0);

uniform float flow_speed : hint_range(0.5, 6.0) = 2.8;
uniform float streak_density : hint_range(2.0, 16.0) = 8.0;
uniform float fresnel_power : hint_range(1.0, 6.0) = 2.4;
uniform float fresnel_strength : hint_range(0.0, 1.5) = 0.75;
uniform float core_opacity : hint_range(0.2, 1.0) = 0.82;
uniform float time_offset = 0.0;
uniform bool use_manual_time = false;
uniform float manual_time = 0.0;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

// Horizontally periodic noise across UV.x so cylindrical jet tubes have zero UV seam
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
    float t = use_manual_time ? manual_time : (TIME + time_offset);
    float s_fall = 1.0 - clamp(UV.y, 0.0, 1.0);
    float s1 = fract(t * 0.95 + 0.15); // Frame 1=0.15 (top) -> Frame 2=0.48 (mid) -> Frame 3=0.82 (bot)
    float s2 = fract(t * 0.95 + 0.62); // Secondary smaller slug: 0.62 -> 0.95 -> 0.29
    float bulge1 = exp(-pow((s_fall - s1) / 0.095, 2.0));
    float bulge2 = exp(-pow((s_fall - s2) / 0.065, 2.0)) * 0.60;
    float arc_env = sin(clamp(UV.y, 0.0, 1.0) * 3.14159265);
    VERTEX += NORMAL * ((bulge1 * 0.042 + bulge2 * 0.024) * arc_env);
}

void fragment() {
    float t = use_manual_time ? manual_time : (TIME + time_offset);
    float ang = UV.x * 6.2831853;
    float s_fall = 1.0 - clamp(UV.y, 0.0, 1.0);

    // Scroll downward from spout (UV.y=1.0) toward splash basin (UV.y=0.0)
    float scroll_v = UV.y * 3.4 + t * flow_speed * 1.35;
    float scroll_v_fast = UV.y * 6.0 + t * (flow_speed * 1.85);

    float n_coarse = periodic_noise(vec2(UV.x * 6.0, scroll_v * 2.4), 6.0);
    float n_fine = periodic_noise(vec2(UV.x * 12.0, scroll_v_fast * 3.8), 12.0);

    // 2 asymmetric traveling foam slugs racing down the parabolic jet
    float s1 = fract(t * 0.95 + 0.15);
    float s2 = fract(t * 0.95 + 0.62);
    float slug1 = exp(-pow((s_fall - s1) / 0.105, 2.0)) * (0.76 + 0.24 * n_fine);
    float slug2 = exp(-pow((s_fall - s2) / 0.070, 2.0)) * (0.64 + 0.36 * n_coarse) * 0.72;
    float foam_slugs = clamp(max(slug1, slug2), 0.0, 1.0);
    float ribbon_a = 0.5 + 0.5 * sin(ang * (streak_density * 0.5) + scroll_v * 4.2 + n_coarse * 2.2);

    // Subtle aeration near spout nozzle (UV.y > 0.85) and splash impact (UV.y < 0.24)
    float spout_froth = smoothstep(0.84, 0.98, UV.y) * 0.45;
    float splash_froth = (1.0 - smoothstep(0.01, 0.24, UV.y)) * (0.45 + 0.55 * slug1);
    float total_foam = clamp(max(foam_slugs * 0.94, max(spout_froth, splash_froth * 0.60)), 0.0, 0.92);

    // Fresnel edge rim highlight for glistening glass-like water silhouette
    float ndotv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
    float fresnel = pow(1.0 - ndotv, fresnel_power);

    vec3 body_col = mix(core_turquoise.rgb, shallow_cyan.rgb, 0.30 + 0.38 * n_coarse + fresnel * 0.35 + ribbon_a * 0.14);
    vec3 final_col = mix(body_col, foam_white.rgb, clamp(total_foam + fresnel * fresnel_strength * 0.32, 0.0, 1.0));

    // Soft alpha feathering at spout tip (UV.y -> 1.0) and splash base (UV.y -> 0.0)
    float tip_feather = 1.0 - smoothstep(0.90, 1.0, UV.y);
    float base_feather = smoothstep(0.0, 0.09, UV.y);
    float end_fade = tip_feather * base_feather;

    float alpha = clamp(
        mix(core_opacity * 0.30, 0.90, clamp(total_foam * 0.88 + fresnel * 0.30, 0.0, 1.0))
        * clamp(end_fade + 0.12 * splash_froth, 0.0, 1.0),
        0.0,
        0.90
    );

    ALBEDO = clamp(final_col, vec3(0.0), vec3(0.92));
    EMISSION = clamp(foam_white.rgb * foam_slugs * 0.025, vec3(0.0), vec3(0.025));
    ROUGHNESS = mix(0.06, 0.34, total_foam);
    METALLIC = 0.02;
    SPECULAR = 0.82;
    ALPHA = alpha;
}
