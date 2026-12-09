shader_type sky;

uniform vec3 sky_top_color : source_color = vec3(0.02, 0.24, 0.84);
uniform vec3 sky_mid_color : source_color = vec3(0.08, 0.46, 0.94);
uniform vec3 horizon_color : source_color = vec3(0.56, 0.84, 0.98);
// Clouds fade out between these view elevations (dir.y); end <= start keeps every cloud layer.
uniform float horizon_cloud_fade_start = 0.0;
uniform float horizon_cloud_fade_end = 0.0;
uniform vec3 ground_color : source_color = vec3(0.26, 0.52, 0.82);

uniform vec3 cloud_lit_color : source_color = vec3(1.00, 0.99, 0.96);
uniform vec3 cloud_shadow_color : source_color = vec3(0.46, 0.60, 0.88);

uniform vec3 sun_color : source_color = vec3(1.00, 0.96, 0.84);
uniform float sun_size : hint_range(0.005, 0.12) = 0.030;
uniform float sun_halo_strength : hint_range(0.0, 1.5) = 0.36;

uniform float cloud_coverage : hint_range(0.0, 1.0) = 0.40;
uniform float cloud_softness : hint_range(0.02, 0.5) = 0.06;
uniform float cloud_speed : hint_range(0.0, 0.1) = 0.006;
uniform float time_offset = 0.0;
uniform float cirrus_strength : hint_range(0.0, 0.3) = 0.14;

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
    float n2 = fbm4(p * 2.25 + vec2(4.7, -3.2));
    float puff = 1.0 - abs(n2 * 2.0 - 1.0);
    float cap = smoothstep(0.32, 0.86, puff);
    return clamp(n1 * 0.56 + cap * 0.44, 0.0, 1.0);
}

float eval_cloud_density(vec2 uv, float t) {
    vec2 drift = vec2(t * cloud_speed, t * cloud_speed * 0.25);
    vec2 warp = vec2(fbm4(uv * 1.05 + drift), fbm4(uv * 1.05 - drift + vec2(5.2, 1.3))) - 0.5;
    float shape = billow_cloud(uv * 1.18 + warp * 0.38 + drift + vec2(3.1, 2.2));
    float lo = clamp(0.83 - cloud_coverage * 0.36, 0.57, 0.85);
    float span = clamp(cloud_softness * 0.52, 0.08, 0.14);
    float hi = clamp(lo + span, lo + 0.08, 0.96);
    return smoothstep(lo, hi, shape);
}

void sky() {
    vec3 dir = normalize(EYEDIR);
    float t = TIME + time_offset;

    vec3 sun_dir = LIGHT0_ENABLED ? normalize(LIGHT0_DIRECTION) : normalize(vec3(0.65, 0.56, 0.51));
    float sun_dot = max(dot(dir, sun_dir), 0.0);

    float up = max(dir.y, 0.0);
    float zenith_to_mid = pow(1.0 - up, 1.65);
    float lower_dome = pow(1.0 - up, 3.60);
    float horizon_band = pow(1.0 - up, 7.20);

    vec3 zenith_col = sky_top_color * vec3(0.45, 0.76, 1.16);
    vec3 mid_col = sky_mid_color * vec3(0.50, 0.82, 1.06);
    vec3 periwinkle_haze = mix(horizon_color * vec3(0.76, 0.90, 1.02), vec3(0.42, 0.72, 0.98), 0.42);
    vec3 warm_horizon = mix(horizon_color, vec3(0.96, 0.95, 0.89), 0.28 + 0.28 * pow(sun_dot, 1.8));

    vec3 sky_col = mix(zenith_col, mid_col, zenith_to_mid);
    sky_col = mix(sky_col, periwinkle_haze, lower_dome * 0.52);
    sky_col = mix(sky_col, warm_horizon, horizon_band * 0.62);

    if (dir.y < 0.0) {
        float g_t = clamp(-dir.y * 4.2, 0.0, 1.0);
        sky_col = mix(warm_horizon * 0.88, ground_color, g_t);
    }

    float sun_disc = smoothstep(cos(sun_size), cos(sun_size * 0.42), dot(dir, sun_dir));
    float sun_halo = pow(sun_dot, 4.8) * 0.34 + pow(sun_dot, 32.0) * 0.48;
    float azimuth_warmth = pow(sun_dot, 2.1) * lower_dome * 0.20;
    sky_col += sun_color * (sun_halo * sun_halo_strength + azimuth_warmth) * step(-0.05, dir.y);
    sky_col = mix(sky_col, sun_color * 1.20, sun_disc * 0.80 * step(-0.02, dir.y));

    if (dir.y > 0.01 && !AT_CUBEMAP_PASS) {
        vec2 cloud_uv = dir.xz / (dir.y + 0.34);
        float band_low = smoothstep(0.14, 0.28, dir.y);
        float band_high = 1.0 - smoothstep(0.66, 0.90, dir.y);
        float mid_sky_mask = band_low * band_high;

        float density = eval_cloud_density(cloud_uv, t) * mid_sky_mask;

        vec2 horiz = normalize(dir.xz + vec2(0.0001, 0.0));
        // Azimuth only: a dir.y term here shears the bank noise into diagonal streaks.
        vec2 bank_uv = horiz * 2.6;
        float b_macro = fbm4(bank_uv * 1.15 + vec2(t * cloud_speed * 0.35, 2.1));
        // Lobes vary with elevation by a radial scale (same at every azimuth), so towers billow instead of striping.
        float b_lobe = 1.0 - abs(fbm4(bank_uv * (2.9 + dir.y * 2.0) - vec2(t * cloud_speed * 0.55, -1.9)) * 2.0 - 1.0);
        float tower_profile = b_macro * 0.58 + b_lobe * 0.42;
        float bank_mask = smoothstep(0.58, 0.75, tower_profile);
        float bank_h = 0.05 + 0.19 * bank_mask + (b_lobe - 0.5) * 0.025;
        float horizon_cumulus = (1.0 - smoothstep(bank_h - 0.024, bank_h + 0.028, dir.y))
            * smoothstep(0.015, 0.055, dir.y)
            * bank_mask;

        vec2 cirrus_uv = vec2(cloud_uv.x * 0.52 + cloud_uv.y * 0.60, cloud_uv.y * 2.8) + vec2(t * cloud_speed * 1.1, 0.0);
        float cirrus = smoothstep(0.70, 0.88, fbm4(cirrus_uv * 2.5))
            * smoothstep(0.24, 0.50, dir.y)
            * (1.0 - smoothstep(0.74, 0.94, dir.y))
            * cirrus_strength;

        float horizon_fade = horizon_cloud_fade_end > horizon_cloud_fade_start
            ? smoothstep(horizon_cloud_fade_start, horizon_cloud_fade_end, dir.y) : 1.0;
        cirrus *= horizon_fade;
        float total_cloud = clamp(max(density * 0.94, horizon_cumulus * 0.96), 0.0, 1.0) * horizon_fade;
        if (total_cloud > 0.001) {
            vec2 sun_offset = sun_dir.xz * 0.065;
            float occ = eval_cloud_density(cloud_uv + sun_offset, t);
            float tower_top = smoothstep(0.03, max(bank_h, 0.09), dir.y);
            // Bank lobes shade only the horizon cumulus; mid-sky relief comes from the cloud's own density.
            float bank_weight = 1.0 - smoothstep(0.12, 0.25, dir.y);
            float billow_relief = (b_lobe - 0.44) * 0.42 * bank_weight + (density - occ) * 1.95;
            float lit_top = clamp(0.20 + billow_relief + tower_top * 0.56, 0.0, 1.0);

            vec3 eff_shadow = mix(cloud_shadow_color * vec3(0.76, 0.84, 0.98), vec3(0.36, 0.52, 0.82), 0.45);
            vec3 cloud_mid = mix(eff_shadow, cloud_lit_color, 0.62);
            vec3 cloud_crown = cloud_lit_color * vec3(1.14, 1.12, 1.06);
            vec3 cloud_col = mix(eff_shadow, cloud_mid, smoothstep(0.14, 0.44, lit_top));
            cloud_col = mix(cloud_col, cloud_crown, smoothstep(0.42, 0.72, lit_top));

            float edge_rim = (1.0 - smoothstep(0.30, 0.86, total_cloud)) * smoothstep(0.06, 0.46, total_cloud);
            float sun_scatter = (0.38 + 0.62 * pow(sun_dot, 2.4)) * smoothstep(0.28, 0.80, lit_top);
            float golden_rim = (edge_rim * 0.56 + pow(sun_dot, 4.2) * (1.0 - total_cloud * 0.45) * 0.34) * sun_scatter;
            cloud_col += sun_color * vec3(1.14, 1.02, 0.80) * golden_rim;

            cloud_col = mix(cloud_col, periwinkle_haze * 0.98, horizon_band * 0.22);
            sky_col = mix(sky_col, cloud_col, total_cloud * 0.96);
        }
        sky_col = mix(sky_col, mix(cloud_lit_color, warm_horizon, 0.24), cirrus * (1.0 - total_cloud * 0.85));
    } else if (dir.y > 0.015 && AT_CUBEMAP_PASS) {
        sky_col = mix(sky_col, vec3(0.36, 0.56, 0.80), 0.16);
        sky_col = mix(sky_col, cloud_lit_color, 0.12 * smoothstep(0.06, 0.38, dir.y));
        sky_col *= 0.95;
    } else if (AT_CUBEMAP_PASS) {
        sky_col *= 0.95;
    }

    COLOR = sky_col;
}
