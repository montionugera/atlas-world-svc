shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded;

// Maro Bell Clean Town — Stylized Cliffside Waterfall Cascade & Plunge Foam Shader (Godot 4.7 Forward+)
// COLOR.b < 0.5: vertical cascading water sheet (accelerating turquoise-to-white painterly flow, crest/plunge froth, soft edges).
// COLOR.b >= 0.5: radial plunge pool foam ring (aerated boiling foam web, cyan pockets, broken ripple arcs).
// Supports time_offset + use_manual_time/manual_time and clamps highlight RGB <= 0.93 (0% > 245 blowout).

uniform vec4 water_deep : source_color = vec4(0.08, 0.40, 0.56, 1.0);
uniform vec4 water_turquoise : source_color = vec4(0.24, 0.64, 0.76, 1.0);
uniform vec4 foam_white : source_color = vec4(0.85, 0.91, 0.92, 1.0);

uniform float fall_speed : hint_range(0.2, 3.0) = 1.15;
uniform float opacity : hint_range(0.1, 1.0) = 0.84;
uniform float edge_softness : hint_range(0.02, 0.45) = 0.28;

uniform float time_offset = 0.0;
uniform bool use_manual_time = false;
uniform float manual_time = 0.0;

uniform sampler2D cascade_tex : source_color, filter_linear_mipmap, repeat_enable, hint_default_white;
uniform bool use_cascade_tex = false;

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

float fbm3(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 3; k++) {
        v += amp * pnoise(p);
        p = rot * p * 2.03 + vec2(13.4, 29.1);
        amp *= 0.5;
    }
    return v;
}

void fragment() {
    float t = use_manual_time ? manual_time : (TIME + time_offset);
    float is_plunge = step(0.5, COLOR.b);

    vec3 out_col = water_turquoise.rgb;
    float out_alpha = 0.0;

    if (is_plunge < 0.5) {
        // Vertical cascading water curtain: UV.x across width [0..1], UV.y top lip (0) -> plunge (1)
        float v_accel = UV.y * (3.8 + 1.4 * UV.y) - t * fall_speed * 2.4;
        float broad = fbm3(vec2(UV.x * 5.2, v_accel * 0.55));
        float streaks = fbm3(vec2(UV.x * 13.5 + (broad - 0.5) * 1.2, v_accel * 0.95 - t * 0.45));
        float fine_streaks = fbm3(vec2(UV.x * 24.0, v_accel * 1.50 - t * 0.75));
        float lobes = 0.5 + 0.5 * sin(UV.x * 12.5 + broad * 3.2);

        float crest_foam = (1.0 - smoothstep(0.0, 0.24, UV.y)) * smoothstep(0.24, 0.72, broad * 0.62 + streaks * 0.38);
        float plunge_boil = smoothstep(0.54, 0.96, UV.y) * (0.48 + 0.52 * streaks);
        float streak_foam = smoothstep(0.44, 0.84, streaks * 0.52 + fine_streaks * 0.34 + lobes * 0.18);
        float foam_fac = clamp(max(streak_foam * 0.80, max(crest_foam * 0.88, plunge_boil * 0.90)), 0.0, 0.90);

        float edge_x = min(UV.x, 1.0 - UV.x);
        float organic_edge = edge_x + (broad - 0.5) * 0.16 + (streaks - 0.5) * 0.08 * smoothstep(0.0, 0.22, edge_x);
        float edge_fade = smoothstep(0.01, max(edge_softness, 0.08), organic_edge);
        float top_fade = smoothstep(0.0, 0.12 + (broad - 0.5) * 0.04, UV.y);
        float bot_fade = 1.0 - smoothstep(0.84, 1.0, UV.y);

        vec3 body_col = mix(water_deep.rgb, water_turquoise.rgb, smoothstep(0.22, 0.78, broad * 0.65 + lobes * 0.35));
        float sun_grad = mix(0.88, 1.05, (1.0 - UV.y * 0.30) * (0.65 + 0.35 * broad));
        out_col = mix(body_col, foam_white.rgb, foam_fac) * sun_grad;
        if (use_cascade_tex) {
            vec3 wf_a = texture(cascade_tex, vec2(UV.x * 1.15 + (broad - 0.5) * 0.08, UV.y * 1.55 - t * fall_speed * 0.75)).rgb;
            vec3 wf_b = texture(cascade_tex, vec2(UV.x * 2.10 - (broad - 0.5) * 0.06, UV.y * 2.40 - t * fall_speed * 1.15)).rgb;
            vec3 wf_mix = mix(wf_a, wf_b, 0.42);
            float wf_foam = smoothstep(0.55, 0.90, dot(wf_mix, vec3(0.333)));
            out_col = mix(out_col, mix(wf_mix * 0.96, foam_white.rgb, max(crest_foam, plunge_boil) * 0.78), 0.72);
            foam_fac = max(foam_fac, wf_foam * 0.92);
        }
        float mist_break = smoothstep(0.14, 0.74, broad * 0.50 + streaks * 0.50 + foam_fac * 0.42);
        float core_a = mix(0.46, 0.92, clamp(mist_break * 0.76 + crest_foam * 0.50 + plunge_boil * 0.55, 0.0, 1.0));
        out_alpha = clamp(opacity * edge_fade * top_fade * bot_fade * core_a, 0.0, 0.92);
    } else {
        // Horizontal plunge pool foam ring: UV centered at (0.5, 0.5)
        vec2 c_uv = UV - vec2(0.5);
        float dist = length(c_uv) * 2.0;
        float ang = atan(c_uv.y, c_uv.x);

        vec2 d1 = UV * 5.6 + vec2(sin(t * 0.36), cos(t * 0.28)) * 0.42;
        vec2 d2 = UV * 9.4 - vec2(cos(t * 0.31), sin(t * 0.42)) * 0.35;
        float n_val = fbm3(d1) * 0.58 + fbm3(d2) * 0.42;
        float pocket = fbm3(c_uv * 7.2 + vec2(-t * 0.48, t * 0.36));

        float lobe_warp = 0.14 * sin(ang * 3.0 + n_val * 4.2) + 0.09 * cos(ang * 5.0 - t * 0.55);
        float w_dist = dist + (n_val - 0.5) * 0.38 + lobe_warp;

        float ring_wave = smoothstep(0.54, 0.92, 0.5 + 0.5 * sin(w_dist * 11.0 - t * 1.45 + n_val * 2.4));
        float arc_break = smoothstep(0.38, 0.74, pocket);
        float outer_arcs = ring_wave * arc_break * smoothstep(1.00, 0.26, w_dist) * 0.70;

        float foam_web = smoothstep(0.36, 0.72, n_val * 0.62 + pocket * 0.42);
        float core_env = smoothstep(0.84, 0.12, w_dist);
        float core_foam = core_env * mix(0.32, 0.96, foam_web);

        float comb = clamp(max(core_foam, outer_arcs), 0.0, 1.0);
        float edge_fade = smoothstep(1.00, 0.58, w_dist) * smoothstep(1.00, 0.78, dist);

        vec3 turb_base = mix(water_deep.rgb, water_turquoise.rgb, smoothstep(0.25, 0.75, pocket));
        float crest = clamp(foam_web * core_env * 0.90 + outer_arcs * 0.48, 0.0, 1.0);
        out_col = mix(turb_base, foam_white.rgb, crest);
        out_alpha = clamp(opacity * comb * edge_fade * mix(0.52, 0.88, crest), 0.0, 0.86);
    }

    ALBEDO = min(out_col, vec3(0.85, 0.91, 0.92));
    ALPHA = out_alpha;
}
