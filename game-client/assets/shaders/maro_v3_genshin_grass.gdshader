shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

uniform vec4 grass_deep_olive : source_color = vec4(0.34, 0.55, 0.25, 1.0);
uniform vec4 grass_mid_olive : source_color = vec4(0.49, 0.67, 0.30, 1.0);
uniform vec4 grass_sunlit_olive : source_color = vec4(0.60, 0.74, 0.36, 1.0);
uniform vec4 grass_tip_gold : source_color = vec4(0.67, 0.78, 0.42, 1.0);
uniform vec4 grass_crest_glow : source_color = vec4(0.71, 0.81, 0.46, 1.0);
uniform vec4 shadow_teal : source_color = vec4(0.46, 0.64, 0.64, 1.0);
uniform float crest_glow_strength : hint_range(0.0, 0.4) = 0.24;
uniform bool is_flower = false;
// Ambient (sky) specular on blades; 0 stops grazing-angle Fresnel from whitening blade tips at eye level.
uniform float specular_amount : hint_range(0.0, 0.5) = 0.04;
// Opt-in lookdev knobs; defaults are the Maro Bell V3 look.
uniform float sun_gain : hint_range(0.6, 1.6) = 1.26;
uniform float tip_glow_strength : hint_range(0.0, 0.5) = 0.18;
uniform float meadow_shift : hint_range(0.0, 1.0) = 1.0;

uniform float time_offset = 0.0;
uniform vec2 wind_direction = vec2(0.86, 0.51);
uniform float wind_strength : hint_range(0.0, 2.2) = 1.05;
uniform float wind_speed : hint_range(0.2, 5.0) = 1.80;

uniform float fade_start : hint_range(8.0, 120.0) = 32.0;
uniform float fade_end : hint_range(12.0, 160.0) = 62.0;

uniform vec3 actor_pos = vec3(4.2, 5.2, -1.5);
uniform float actor_radius : hint_range(0.2, 3.0) = 1.85;
uniform float actor_bend_strength : hint_range(0.0, 2.5) = 1.75;

varying float v_height;
varying float v_petal_u;
varying float v_gust;
varying vec2 v_world_xz;
varying float v_world_y;
varying vec3 v_blade_normal_view;
varying vec3 v_tint;

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

vec3 fresh_meadow(vec3 c, float root_cool) {
    vec3 raw = c;
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    vec3 desat = mix(vec3(l), c, mix(0.74, 0.80, root_cool));
    vec3 tip_shift = vec3(desat.r * 1.13, desat.g * 1.10, desat.b * 0.94 + 0.015);
    vec3 root_shift = vec3(desat.r * 1.01, desat.g * 1.08, desat.b * 0.99 + 0.015);
    return mix(raw, mix(tip_shift, root_shift, root_cool), meadow_shift);
}

void vertex() {
    float t = TIME + time_offset;
    float h = clamp(UV.y, 0.0, 1.0);
    v_height = h;
    v_petal_u = UV.x;
    v_tint = COLOR.rgb;

    vec3 inst_world = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    v_world_xz = inst_world.xz;
    v_world_y = inst_world.y;
    vec2 wdir = normalize(wind_direction);

    float cam_dist = length(inst_world - CAMERA_POSITION_WORLD);
    float dist_fade = 1.0 - smoothstep(fade_start, fade_end, cam_dist);
    VERTEX.y *= dist_fade;

    float eff_speed = is_flower ? wind_speed * 0.78 : wind_speed * 0.92;
    float eff_strength = is_flower ? wind_strength * 1.12 : wind_strength;
    float wave_coord = dot(inst_world.xz, wdir) * 0.28 - t * eff_speed * 1.30;
    vec2 gust_uv = inst_world.xz * 0.085 - wdir * t * eff_speed * 0.42;
    float gust_wave = value_noise(gust_uv) * 0.50 + 0.50 * (0.5 + 0.5 * sin(wave_coord));
    float micro_freq = is_flower ? 2.1 : 3.2;
    float micro_amp = is_flower ? 0.025 : 0.05;
    float micro = sin(t * micro_freq + inst_world.x * 1.7 + inst_world.z * 1.5) * micro_amp;
    float bend_amt = (0.08 + 0.34 * gust_wave + micro) * eff_strength * dist_fade;
    v_gust = smoothstep(0.48, 0.86, gust_wave);

    float h2 = h * h;
    vec3 world_disp = vec3(wdir.x * bend_amt * h2 * 0.30, -bend_amt * h2 * 0.05, wdir.y * bend_amt * h2 * 0.30);

    vec2 to_blade = inst_world.xz - actor_pos.xz;
    float dist = length(to_blade);
    if (dist < actor_radius) {
        float push = smoothstep(actor_radius, 0.24, dist) * actor_bend_strength * dist_fade;
        vec2 push_dir = dist > 0.001 ? normalize(to_blade) : vec2(1.0, 0.0);
        world_disp *= (1.0 - clamp(push * 0.5, 0.0, 0.7));
        world_disp.xz += push_dir * push * h * 0.46;
        world_disp.y -= push * h2 * 0.22;
    }

    float scale_sq = max(dot(MODEL_MATRIX[0].xyz, MODEL_MATRIX[0].xyz), 0.001);
    VERTEX += (transpose(mat3(MODEL_MATRIX)) * world_disp) / scale_sq;

    vec3 up_w = normalize(vec3(wdir.x * bend_amt * h * 0.14, 1.0, wdir.y * bend_amt * h * 0.14));
    v_blade_normal_view = normalize((VIEW_MATRIX * vec4(up_w, 0.0)).xyz);
}

void fragment() {
    float t = TIME + time_offset;
    vec2 wdir = normalize(wind_direction);
    float macro = value_noise(v_world_xz * 0.045) * 0.72 + value_noise(v_world_xz * 0.095) * 0.28;
    float clump_patch = value_noise(v_world_xz * 0.22 + vec2(7.3, -4.1));
    float cloud_n = value_noise(v_world_xz * 0.022 + vec2(0.4, 0.2) + wdir * t * 0.012);
    float cloud_shd = mix(0.86, 1.06, smoothstep(0.30, 0.70, cloud_n));

    vec3 deep_ol = fresh_meadow(grass_deep_olive.rgb, 1.0);
    vec3 mid_ol = fresh_meadow(grass_mid_olive.rgb, 0.48);
    vec3 sunlit_ol = fresh_meadow(grass_sunlit_olive.rgb, 0.14);
    vec3 tip_gl = fresh_meadow(grass_tip_gold.rgb, 0.0);
    vec3 crest_gl = fresh_meadow(grass_crest_glow.rgb, 0.0);

    float crest_fac = smoothstep(1.2, 8.5, v_world_y);
    vec3 low_mid = mix(mix(deep_ol, mid_ol, 0.56), mid_ol, crest_fac);
    vec3 ground_match = mix(low_mid, sunlit_ol, smoothstep(0.24, 0.76, macro * 0.68 + clump_patch * 0.32));
    float root_ao = mix(0.76, 1.0, smoothstep(0.0, 0.28, v_height));

    if (is_flower) {
        float petal_mask = smoothstep(0.70, 0.78, v_height);
        vec3 stamen_col = vec3(0.96, 0.78, 0.24);
        vec3 blossom_col = mix(stamen_col, v_tint, smoothstep(0.14, 0.42, v_petal_u));
        vec3 stem_col = ground_match * cloud_shd * root_ao * 0.92;
        vec3 col = mix(stem_col, blossom_col * mix(0.88, 1.04, v_petal_u), petal_mask);
        ALBEDO = col;
        ROUGHNESS = 0.88;
        SPECULAR = specular_amount;
        EMISSION = blossom_col * petal_mask * 0.06;
    } else {
        float blade_luma = clamp((v_tint.r + v_tint.g) * 0.5, 0.74, 1.12);
        float patch_deep = smoothstep(0.46, 0.16, clump_patch);
        float shade_weight = clamp(patch_deep * 0.42 + (1.0 - smoothstep(0.76, 0.98, blade_luma)) * 0.22, 0.0, 0.52);

        vec3 mid_col = mix(low_mid, sunlit_ol, smoothstep(0.18, 0.74, macro * 0.64 + clump_patch * 0.36));
        vec3 tip_col = mix(sunlit_ol, tip_gl, smoothstep(0.20, 0.78, macro * 0.64 + clump_patch * 0.36));

        vec3 bright_grad = mix(deep_ol, mid_col, smoothstep(0.05, 0.48, v_height));
        bright_grad = mix(bright_grad, tip_col, smoothstep(0.38, 0.96, v_height));

        vec3 deep_clump = mix(deep_ol * 0.92, mid_col * 0.90, smoothstep(0.15, 0.92, v_height));
        vec3 col = mix(bright_grad, deep_clump, shade_weight * 0.56);

        float breeze_lift = v_gust * smoothstep(0.35, 1.0, v_height) * (1.0 - shade_weight * 0.35);
        col = mix(col, crest_gl, breeze_lift * max(crest_glow_strength, 0.16));
        col *= cloud_shd * root_ao;

        ALBEDO = col;
        ROUGHNESS = 0.88;
        SPECULAR = specular_amount;
        EMISSION = vec3(0.0);
    }
    NORMAL = normalize(v_blade_normal_view);
}

void light() {
    float ndotl = clamp((dot(NORMAL, LIGHT) + 0.44) / 1.44, 0.0, 1.0);
    float diffuse_band = smoothstep(0.08, 0.60, ndotl);
    float cast_shd = smoothstep(0.06, 0.72, ATTENUATION);
    float lit = diffuse_band * (0.34 + 0.66 * cast_shd);

    vec3 shd = ALBEDO * mix(shadow_teal.rgb, vec3(0.54, 0.72, 0.56), 0.60) * LIGHT_COLOR * 1.10;
    vec3 sun = ALBEDO * vec3(1.10, 1.09, 0.94) * LIGHT_COLOR * sun_gain;

    float back_v = pow(clamp(dot(-LIGHT, VIEW), 0.0, 1.0), 2.4);
    vec3 tip_glow = ALBEDO * vec3(0.88, 0.96, 0.54) * LIGHT_COLOR * back_v * smoothstep(0.35, 1.0, v_height) * cast_shd * tip_glow_strength;

    DIFFUSE_LIGHT += mix(shd, sun, lit) + tip_glow;
}
