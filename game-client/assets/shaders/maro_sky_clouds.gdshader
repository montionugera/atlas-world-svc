shader_type sky;

// Maro Bell Clean Town — Vivid Makoto Shinkai / Genshin Impact Deep Cobalt-Azure Sky & Crisp Isolated Cumulus Towers
// Keeps 65-70% of visible sky rich saturated azure-cerulean blue with dramatic separate glowing white cloud banks!

uniform vec3 sky_top_color : source_color = vec3(0.03, 0.25, 0.84);
uniform vec3 sky_mid_color : source_color = vec3(0.10, 0.48, 0.95);
uniform vec3 horizon_color : source_color = vec3(0.56, 0.84, 0.99);
uniform vec3 ground_color : source_color = vec3(0.30, 0.56, 0.84);

uniform vec3 cloud_lit_color : source_color = vec3(1.00, 0.99, 0.96);
uniform vec3 cloud_shadow_color : source_color = vec3(0.42, 0.62, 0.92);

uniform vec3 sun_color : source_color = vec3(1.00, 0.96, 0.84);
uniform float sun_size : hint_range(0.005, 0.12) = 0.030;
uniform float sun_halo_strength : hint_range(0.0, 1.5) = 0.36;

uniform float cloud_coverage : hint_range(0.0, 1.0) = 0.34;
uniform float cloud_softness : hint_range(0.04, 0.5) = 0.08;
uniform float cloud_speed : hint_range(0.0, 0.1) = 0.006;
uniform float time_offset = 0.0;

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm4(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 4; k++) {
        v += amp * value_noise(p);
        p = rot * p * 2.04 + vec2(11.3, 19.7);
        amp *= 0.5;
    }
    return v;
}

float billow_cloud(vec2 p) {
    float n1 = fbm4(p);
    float n2 = fbm4(p * 2.4 + vec2(4.7, -3.2));
    float puff = 1.0 - abs(n2 * 2.0 - 1.0);
    return clamp(n1 * 0.64 + puff * 0.36, 0.0, 1.0);
}

float eval_cloud_density(vec2 uv, float t) {
    vec2 drift = vec2(t * cloud_speed, t * cloud_speed * 0.25);
    vec2 warp = vec2(fbm4(uv * 1.15 + drift), fbm4(uv * 1.15 - drift + vec2(5.2, 1.3))) - 0.5;
    float shape = billow_cloud(uv * 1.35 + warp * 0.45 + drift + vec2(3.1, 2.2));
    // Keep crisp isolated cumulus clusters with huge open deep-azure sky windows!
    float lo = clamp(0.92 - cloud_coverage * 0.90, 0.36, 0.82);
    float hi = clamp(lo + cloud_softness, lo + 0.04, 0.98);
    return smoothstep(lo, hi, shape);
}

void sky() {
    vec3 dir = normalize(EYEDIR);
    float t = TIME + time_offset;

    float up = max(dir.y, 0.0);
    float horizon_t = pow(1.0 - up, 4.6);
    float mid_t = pow(1.0 - up, 1.35);
    vec3 sky_col = mix(sky_top_color, sky_mid_color, mid_t);
    sky_col = mix(sky_col, horizon_color, horizon_t);

    if (dir.y < 0.0) {
        float g_t = clamp(-dir.y * 4.2, 0.0, 1.0);
        sky_col = mix(horizon_color * 0.88, ground_color, g_t);
    }

    vec3 sun_dir = LIGHT0_ENABLED ? normalize(LIGHT0_DIRECTION) : normalize(vec3(0.65, 0.56, 0.51));
    float sun_dot = max(dot(dir, sun_dir), 0.0);
    float sun_disc = smoothstep(cos(sun_size), cos(sun_size * 0.42), dot(dir, sun_dir));
    float sun_halo = pow(sun_dot, 5.5) * 0.34 + pow(sun_dot, 36.0) * 0.48;
    float azimuth_warmth = pow(sun_dot, 2.4) * horizon_t * 0.24;
    sky_col += sun_color * (sun_halo * sun_halo_strength + azimuth_warmth) * step(-0.05, dir.y);
    sky_col = mix(sky_col, sun_color * 1.22, sun_disc * 0.80 * step(-0.02, dir.y));

    if (dir.y > 0.01 && !AT_CUBEMAP_PASS) {
        vec2 cloud_uv = dir.xz / (dir.y + 0.36);
        float band_low = smoothstep(0.08, 0.20, dir.y);
        float band_high = 1.0 - smoothstep(0.68, 0.92, dir.y);
        float mid_sky_mask = band_low * band_high;

        float density = eval_cloud_density(cloud_uv, t) * mid_sky_mask;

        // Distinct spaced towering cumulus puffs near horizon (leaves generous deep-blue sky windows!)
        float az = atan(dir.z, dir.x);
        vec2 bank_uv = vec2(az * 3.4, dir.y * 4.8);
        float b_macro = fbm4(bank_uv * 1.25 + vec2(t * cloud_speed * 0.4, 2.1));
        float b_lobe = 1.0 - abs(fbm4(bank_uv * 3.4 - vec2(t * cloud_speed * 0.6, -1.9)) * 2.0 - 1.0);
        float tower_profile = b_macro * 0.60 + b_lobe * 0.40;
        float bank_mask = smoothstep(0.54, 0.72, tower_profile);
        float bank_h = 0.05 + 0.22 * bank_mask;
        float horizon_cumulus = smoothstep(bank_h + 0.022, bank_h - 0.018, dir.y)
            * smoothstep(0.02, 0.06, dir.y)
            * bank_mask;

        // Delicate high-altitude wispy diagonal anime streaks
        vec2 cirrus_uv = vec2(cloud_uv.x * 0.55 + cloud_uv.y * 0.62, cloud_uv.y * 3.0) + vec2(t * cloud_speed * 1.2, 0.0);
        float cirrus = smoothstep(0.62, 0.84, fbm4(cirrus_uv * 2.6)) * smoothstep(0.18, 0.44, dir.y) * (1.0 - smoothstep(0.76, 0.95, dir.y)) * 0.36;

        float total_cloud = clamp(max(density * 0.92, horizon_cumulus * 0.95), 0.0, 1.0);
        if (total_cloud > 0.001) {
            vec2 sun_offset = sun_dir.xz * 0.06;
            float occ = eval_cloud_density(cloud_uv + sun_offset, t);
            float tower_top = smoothstep(0.04, max(bank_h, 0.09), dir.y);
            float lit_top = clamp(
                0.30 + (density - occ) * 1.65 + tower_top * 0.55 + (b_lobe - 0.45) * 0.32,
                0.0, 1.0
            );
            vec3 cloud_mid = mix(cloud_shadow_color, cloud_lit_color, 0.56);
            vec3 cloud_col = mix(cloud_shadow_color, cloud_mid, smoothstep(0.10, 0.46, lit_top));
            cloud_col = mix(cloud_col, cloud_lit_color, smoothstep(0.42, 0.76, lit_top));
            float silver_edge = pow(sun_dot, 5.5) * (1.0 - total_cloud * 0.42) * 0.24;
            cloud_col += sun_color * silver_edge;
            cloud_col = mix(cloud_col, horizon_color * 0.98, horizon_t * 0.16);
            sky_col = mix(sky_col, cloud_col, total_cloud * 0.94);
        }
        sky_col = mix(sky_col, mix(cloud_lit_color, horizon_color, 0.18), cirrus * (1.0 - total_cloud * 0.78));
    } else if (dir.y > 0.015 && AT_CUBEMAP_PASS) {
        sky_col = mix(sky_col, cloud_lit_color, 0.10 * smoothstep(0.06, 0.38, dir.y));
        sky_col *= 0.95;
    } else if (AT_CUBEMAP_PASS) {
        sky_col *= 0.95;
    }

    COLOR = sky_col;
}
