shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell Phase 2D Central Plaza Astrolabe Fountain Water Shader (Godot 4 Forward+)
// Sparkling Genshin / Blue Protocol clear turquoise basin water:
// rich sapphire-turquoise center -> crystal-aqua rim, multi-directional FBM caustics & ripples (NO bullseye rings!),
// sun sparkle glints, and organic frothy splash foam ONLY at the 4 spout impact points + soft stone rim contact.

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D ripple_noise : repeat_enable, filter_linear_mipmap;

uniform vec4 fountain_shallow_color : source_color = vec4(0.22, 0.78, 0.84, 0.52);
uniform vec4 fountain_deep_color : source_color = vec4(0.06, 0.48, 0.74, 0.76);
uniform vec4 fountain_foam_color : source_color = vec4(0.92, 0.96, 0.98, 1.0);
uniform vec4 shallow_stone_tint : source_color = vec4(0.32, 0.72, 0.74, 1.0);

uniform float depth_max_m : hint_range(0.2, 2.0) = 0.78;
uniform float meniscus_strength : hint_range(0.0, 0.5) = 0.18;
uniform float ripple_speed : hint_range(0.2, 5.0) = 1.65;
uniform float ripple_frequency : hint_range(5.0, 50.0) = 18.0;
uniform float ripple_amplitude : hint_range(0.01, 0.3) = 0.09;
uniform float sparkle_strength : hint_range(0.0, 1.0) = 0.32;
uniform float time_offset = 0.0;
uniform bool use_manual_time = false;
uniform float manual_time = 0.0;

varying vec3 v_local_pos;

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 34.5);
    return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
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
    float a = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 3; k++) {
        v += a * pnoise(p);
        p = rot * p * 2.03;
        a *= 0.5;
    }
    return v;
}

float caustic_net(vec2 p) {
    vec2 ip = floor(p);
    vec2 fp = fract(p);
    float md = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(ip + g);
            o = 0.5 + 0.42 * sin(o * 6.28318 + vec2(0.4, 1.7));
            float d = length(g + o - fp);
            md = min(md, d);
        }
    }
    return smoothstep(0.32, 0.88, md);
}

float wave_height(vec2 p, float t) {
    float w1 = fbm3(p * 1.9 + vec2(t * 0.34, t * 0.20));
    float w2 = pnoise(p * 5.2 + vec2(-t * 0.45, t * 0.38));
    return w1 * 0.65 + w2 * 0.35;
}

void vertex() {
    v_local_pos = VERTEX;
}

void fragment() {
    float t = use_manual_time ? manual_time : (TIME + time_offset);
    vec2 centered_uv = UV - vec2(0.5);
    float dist = length(centered_uv) * 2.0;

    // Local coordinates in meters (WaterSurface_Main r=2.12m, WaterSurface_Upper r=0.80m)
    vec2 p_m = v_local_pos.xz;
    float rad_m = length(p_m);

    // Clamped hint_depth_texture with stable radial shallow fallback (Main & Upper bowls)
    float raw_depth = texture(depth_tex, SCREEN_UV).x;
    float radial_main = smoothstep(2.12, 1.15, rad_m) * smoothstep(0.42, 1.05, rad_m) * 0.48;
    float radial_upper = smoothstep(0.80, 0.25, rad_m) * 0.22;
    float radial_fallback = (rad_m > 0.85) ? radial_main : radial_upper;
    float scene_depth = radial_fallback;
    vec3 world_view = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
    if (raw_depth > 0.00001) {
        vec4 upos = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw_depth, 1.0);
        vec3 bg_view = upos.xyz / upos.w;
        float ray_dist = max(0.0, VERTEX.z - bg_view.z);
        vec3 world_ray = normalize((INV_VIEW_MATRIX * vec4(-VIEW, 0.0)).xyz);
        scene_depth = clamp(ray_dist * max(abs(world_ray.y), 0.25), 0.0, depth_max_m);
    }
    float depth_t = clamp(scene_depth / max(depth_max_m, 0.01), 0.0, 1.0);

    // Two low-amplitude ripple scales & finite-difference normal perturbation
    float eps = 0.04;
    float h0 = wave_height(p_m, t);
    float hx = wave_height(p_m + vec2(eps, 0.0), t);
    float hz = wave_height(p_m + vec2(0.0, eps), t);
    vec2 grad = vec2(h0 - hx, h0 - hz) / eps;

    // 4 localized spout splash ripple rings at (±1.55, 0) & (0, ±1.55), skipped on upper bowl (rad_m <= 0.85)
    vec2 spouts[4] = vec2[4](
        vec2(1.55, 0.0),
        vec2(-1.55, 0.0),
        vec2(0.0, 1.55),
        vec2(0.0, -1.55)
    );

    float splash_foam = 0.0;
    float splash_disturbance = 0.0;
    float splash_noise = fbm3(p_m * 4.5 + vec2(t * 0.8, -t * 0.6));
    float micro_noise = pnoise(p_m * 11.5 - vec2(t * 1.1, t * 0.7));

    if (rad_m > 0.85) {
        for (int k = 0; k < 4; k++) {
            vec2 dp = p_m - spouts[k];
            float d_sp = length(dp);
            float u = fract(t * 0.78 + float(k) * 0.04); // t=0.00 -> 0.35 -> 0.70s => u ~ 0.04 -> 0.31 -> 0.59
            float r_ring = 0.10 + 1.06 * u;              // radius expands 0.10m -> 0.42m -> 0.76m
            float d_warped = d_sp + (splash_noise - 0.5) * 0.13 * (0.30 + u);
            float ring_w = mix(0.046, 0.082, u);
            float life_fade = smoothstep(0.0, 0.07, u) * (1.0 - smoothstep(0.38, 0.85, u));
            float arc_break = smoothstep(0.18, 0.68, splash_noise * 0.62 + micro_noise * 0.38);
            float ring_floor = mix(0.42, 0.14, u);
            float ring_pulse = exp(-pow((d_warped - r_ring) / ring_w, 2.0)) * life_fade * (ring_floor + (1.0 - ring_floor) * arc_break) * mix(0.92, 0.56, u);

            float core_pulse = smoothstep(0.22, 0.03, d_sp) * (0.40 + 0.60 * (1.0 - smoothstep(0.0, 0.42, u))) * (0.55 + 0.45 * arc_break);
            float local_env = smoothstep(0.98, 0.08, d_sp);
            float pulse_wave = exp(-pow((d_sp - r_ring) / 0.14, 2.0)) * sin((d_sp - r_ring) * 18.0) * life_fade;
            grad += normalize(dp + vec2(0.0001)) * pulse_wave * 1.15;

            splash_foam = max(splash_foam, max(core_pulse * 0.88, ring_pulse * 0.94));
            splash_disturbance = max(splash_disturbance, local_env);
        }
    }

    NORMAL = normalize(mix(NORMAL, vec3(grad.x * ripple_amplitude * 2.4, grad.y * ripple_amplitude * 2.4, 1.0), 0.48));

    // Subtle underwater sun caustics so cobble floor reads naturally
    float c1 = caustic_net(p_m * 1.45 + vec2(t * 0.14, -t * 0.10));
    float c2 = caustic_net(p_m * 2.15 + vec2(-t * 0.12, t * 0.17) + vec2(3.7, 1.9));
    float caustics = pow(clamp((c1 * 0.55 + c2 * 0.55), 0.0, 1.0), 1.6);

    // Calm crystal aqua-turquoise absorption with visible submerged stonework
    float wave_crest = smoothstep(0.64, 0.88, h0) * 0.26;
    vec3 stone_blend = mix(shallow_stone_tint.rgb, fountain_shallow_color.rgb, smoothstep(0.04, 0.36, depth_t));
    vec3 base_water = mix(stone_blend, fountain_deep_color.rgb, smoothstep(0.26, 0.92, depth_t));
    base_water = mix(base_water, fountain_shallow_color.rgb * 1.24, smoothstep(0.44, 0.82, h0) * 0.34 + wave_crest);
    base_water += vec3(0.24, 0.68, 0.76) * caustics * 0.40 * (0.50 + 0.50 * (1.0 - depth_t));

    // Broken subtle waterline meniscus (no continuous rim/pedestal foam ring)
    float meniscus = smoothstep(0.955, 0.995, dist) * smoothstep(0.58, 0.85, splash_noise) * meniscus_strength;
    float total_foam = clamp(max(splash_foam, meniscus), 0.0, 0.92);

    vec3 final_albedo = mix(base_water, fountain_foam_color.rgb, total_foam);

    // Sun-focused specular glints only (no global micro_glint glitter)
    vec3 sun_dir = normalize(vec3(0.49, 0.62, 0.61));
    vec3 sun_half = normalize(sun_dir + world_view);
    vec3 w_nrm_local = normalize(vec3(grad.x * ripple_amplitude * 1.6, 1.0, grad.y * ripple_amplitude * 1.6));
    vec3 w_nrm_world = normalize((MODEL_MATRIX * vec4(w_nrm_local, 0.0)).xyz);
    float glint = pow(max(0.0, dot(w_nrm_world, sun_half)), 96.0) * sparkle_strength * (0.14 + 0.86 * splash_disturbance);
    final_albedo += vec3(0.98, 0.96, 0.88) * glint;

    float fresnel_t = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.4);
    vec3 sky_fresnel = vec3(0.54, 0.78, 0.96) * pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0) * 0.15;
    ALBEDO = clamp(final_albedo + sky_fresnel, vec3(0.0), vec3(0.92));
    ROUGHNESS = mix(0.18, 0.48, total_foam);
    METALLIC = 0.03;
    SPECULAR = 0.24;
    float water_alpha = mix(0.34, 0.68, clamp(depth_t * 0.75 + fresnel_t * 0.25, 0.0, 1.0));
    ALPHA = clamp(mix(water_alpha, 0.94, total_foam), 0.32, 0.96);
}
