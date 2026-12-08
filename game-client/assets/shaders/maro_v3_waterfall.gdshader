shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded;

// Ported from feat/F-258 genshin_waterfall.gdshader (v13) for Maro Bell v3 Twin Waterfalls:
// Reconstructs chute UVs cleanly in world space (since MV3_Waterfalls has no UV0)
// and delivers deep sapphire-cobalt rushing troughs + surging whitewater plumes & plunge boil!

uniform vec4 deep_water_color : source_color = vec4(0.06, 0.34, 0.64, 1.0);
uniform vec4 mid_water_color : source_color = vec4(0.18, 0.62, 0.84, 1.0);
uniform vec4 foam_color : source_color = vec4(0.95, 0.99, 1.00, 1.0);
uniform vec4 haze_color : source_color = vec4(0.56, 0.74, 0.94, 1.0);

uniform float fall_speed : hint_range(0.1, 3.0) = 1.35;
uniform float time_offset = 0.0;
uniform bool is_plunge_foam = false;
// false = Maro Bell twin falls reconstructed from world X/Z; true = any quad, chute/pool from its own UV0.
uniform bool use_uv_space = false;

varying vec3 v_world_pos;

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
        v += a * vnoise(p);
        p = p * 2.04 + vec2(11.7, 23.3);
        a *= 0.5;
    }
    return v;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    float t = TIME + time_offset;
    float cam_d = length(v_world_pos - CAMERA_POSITION_WORLD);
    float haze = smoothstep(55.0, 175.0, cam_d) * 0.24;

    if (is_plunge_foam) {
        vec2 pool_c = v_world_pos.x < 0.0 ? vec2(-55.0, 32.5) : vec2(55.0, 28.0);
        float d = use_uv_space ? length(UV - vec2(0.5)) * 2.0 : length(v_world_pos.xz - pool_c) / 3.4;
        float turb = fbm(v_world_pos.xz * 0.85 + vec2(t * 0.48, -t * 0.62));
        float ring = smoothstep(0.28, 0.80, turb + (1.0 - d) * 0.38);
        float fade = 1.0 - smoothstep(0.45, 1.10, d + (turb - 0.5) * 0.35);
        vec3 col = mix(mid_water_color.rgb, foam_color.rgb, ring);
        col = mix(col, haze_color.rgb, haze);
        ALBEDO = col;
        ALPHA = clamp(fade * mix(0.45, 0.94, ring), 0.0, 0.94);
    } else {
        float side_x = v_world_pos.x < 0.0 ? -55.0 : 55.0;
        float curve_x = side_x + (v_world_pos.x < 0.0 ? 2.8 : -2.8) * sin(v_world_pos.z * 0.08);
        float z_end = v_world_pos.x < 0.0 ? 34.0 : 29.5;
        float wf_v = clamp((v_world_pos.z + 24.0) / (z_end + 24.0), 0.0, 1.0);
        float half_w = 2.0 + 1.6 * wf_v;
        float wf_u = clamp((v_world_pos.x - curve_x) / (2.0 * half_w) + 0.5, 0.0, 1.0);
        if (use_uv_space) {
            wf_u = UV.x;
            wf_v = UV.y;
        }

        float warp = fbm(vec2(wf_u * 4.5, wf_v * 3.6 - t * fall_speed * 0.75));
        vec2 uv_body = vec2(wf_u * 6.5 + (warp - 0.5) * 1.8, wf_v * 5.2 - t * fall_speed * 1.15);
        vec2 uv_foam = vec2(wf_u * 13.5 + (warp - 0.5) * 2.2, wf_v * 8.4 - t * fall_speed * 1.65);

        float body = fbm(uv_body);
        float foam_n = fbm(uv_foam);
        float fine = vnoise(vec2(wf_u * 24.0, wf_v * 14.0 - t * fall_speed * 2.2));

        float crest_lip = (1.0 - smoothstep(0.00, 0.14, wf_v)) * (0.72 + 0.28 * foam_n);
        float step_boil = smoothstep(0.55, 0.92, abs(sin(wf_v * 9.5))) * 0.42 * foam_n;
        float plunge_boil = smoothstep(0.76, 1.00, wf_v) * (0.70 + 0.30 * body);
        float surging_foam = smoothstep(0.48, 0.78, foam_n * 0.62 + body * 0.24 + fine * 0.20);
        float foam = clamp(max(max(crest_lip * 0.94, plunge_boil * 0.94), max(surging_foam * 0.86, step_boil)), 0.0, 1.0);

        vec3 water_body = mix(deep_water_color.rgb, mid_water_color.rgb, smoothstep(0.22, 0.78, body * 0.7 + warp * 0.3));
        vec3 col = mix(water_body, foam_color.rgb, foam);

        float edge_d = min(wf_u, 1.0 - wf_u);
        float edge_alpha = smoothstep(0.01, 0.18, edge_d + (warp - 0.5) * 0.14);
        float top_alpha = smoothstep(0.00, 0.05, wf_v);

        col = mix(col, haze_color.rgb, haze);
        ALBEDO = col;
        ALPHA = clamp(edge_alpha * top_alpha * mix(0.84, 0.98, foam), 0.0, 0.96);
    }
}
