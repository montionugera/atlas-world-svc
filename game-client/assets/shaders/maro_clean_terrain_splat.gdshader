shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;

uniform vec4 grass_hollow_emerald : source_color = vec4(0.26, 0.39, 0.19, 1.0);
uniform vec4 grass_mid_olive : source_color = vec4(0.43, 0.52, 0.23, 1.0);
uniform vec4 grass_sunlit_olive : source_color = vec4(0.58, 0.63, 0.27, 1.0);
uniform vec4 shadow_teal : source_color = vec4(0.52, 0.64, 0.80, 1.0);

uniform vec4 cobble_cream : source_color = vec4(0.86, 0.80, 0.68, 1.0);
uniform vec4 cobble_ochre : source_color = vec4(0.75, 0.66, 0.52, 1.0);
uniform vec4 cobble_slate : source_color = vec4(0.60, 0.59, 0.56, 1.0);
uniform vec4 mortar_moss : source_color = vec4(0.46, 0.43, 0.35, 1.0);

uniform vec4 rock_warm : source_color = vec4(0.76, 0.70, 0.58, 1.0);
uniform vec4 rock_grey : source_color = vec4(0.56, 0.59, 0.62, 1.0);
uniform vec4 rock_crevice : source_color = vec4(0.39, 0.41, 0.48, 1.0);

uniform vec4 shore_sand : source_color = vec4(0.74, 0.67, 0.50, 1.0);
uniform vec4 shore_pebble_dark : source_color = vec4(0.30, 0.29, 0.27, 1.0);

uniform vec4 aerial_haze_color : source_color = vec4(0.55, 0.73, 0.94, 1.0);
uniform vec4 valley_mist_color : source_color = vec4(0.76, 0.87, 0.98, 1.0);

uniform vec2 plaza_center_xz = vec2(1.0, -4.0);
uniform float plaza_tint_radius : hint_range(0.0, 40.0) = 12.0;
uniform float waterfall_gorge_wetness : hint_range(0.0, 1.0) = 0.0;
uniform vec2 waterfall_west_xz = vec2(-55.0, 33.5);
uniform vec2 waterfall_east_xz = vec2(55.0, 29.0);
uniform vec3 sun_direction = vec3(0.62, 0.42, 0.66);

uniform float time_offset = 0.0;
uniform float normal_strength : hint_range(0.0, 1.5) = 0.80;
uniform float splat_height_contrast : hint_range(0.05, 0.8) = 0.36;

uniform sampler2D cliff_albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform bool use_cliff_tex = false;
uniform float cliff_tex_scale : hint_range(0.02, 0.5) = 0.085;
uniform float cliff_tex_strength : hint_range(0.0, 1.0) = 0.72;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec4 v_splat;
varying float v_cam_dist;

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

float fbm3(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 3; k++) {
        v += amp * value_noise(p);
        p = rot * p * 2.05;
        amp *= 0.5;
    }
    return v;
}

vec3 voronoi_stones(vec2 p) {
    vec2 n = floor(p);
    vec2 f = fract(p);
    float d1 = 8.0;
    float d2 = 8.0;
    vec2 best_cell = vec2(0.0);
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.16 + 0.68 * o) - f;
            float d = dot(r, r);
            if (d < d1) {
                d2 = d1;
                d1 = d;
                best_cell = n + g;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    float edge = sqrt(d2) - sqrt(d1);
    float dome = clamp(1.0 - sqrt(d1) * 1.18, 0.0, 1.0);
    return vec3(edge, hash21(best_cell), dome);
}

vec2 eval_rock_facets(vec3 wp, vec3 tri_w) {
    vec3 vx = voronoi_stones(vec2(wp.z * 0.11, wp.y * 0.20));
    vec3 vy = voronoi_stones(wp.xz * 0.12);
    vec3 vz = voronoi_stones(vec2(wp.x * 0.11, wp.y * 0.20));
    float facet_id = vx.y * tri_w.x + vy.y * tri_w.y + vz.y * tri_w.z;
    float facet_edge = vx.x * tri_w.x + vy.x * tri_w.y + vz.x * tri_w.z;

    float fx = fbm3(vec2(wp.z * 0.11, wp.y * 0.13));
    float fy = fbm3(wp.xz * 0.12);
    float fz = fbm3(vec2(wp.x * 0.11, wp.y * 0.13));
    float broad = fx * tri_w.x + fy * tri_w.y + fz * tri_w.z;

    float strata_wave = sin(wp.y * 0.82 + (wp.x * 0.11 - wp.z * 0.09) + broad * 2.1);
    float strata_band = smoothstep(-0.35, 0.45, strata_wave);
    float plane_val = clamp(broad * 0.56 + strata_band * 0.30 + facet_id * 0.14, 0.0, 1.0);
    float edge_seam = (1.0 - smoothstep(0.015, 0.11, facet_edge)) * 0.34;
    float strata_seam = smoothstep(0.80, 0.98, abs(strata_wave)) * 0.34;
    float crevice = clamp(edge_seam * 0.50 + strata_seam * 0.50, 0.0, 0.55);
    return vec2(plane_val, crevice);
}

float eval_rock_bump(vec3 wp, vec3 tri_w) {
    float fx = fbm3(vec2(wp.z * 0.14, wp.y * 0.16));
    float fy = fbm3(wp.xz * 0.15);
    float fz = fbm3(vec2(wp.x * 0.14, wp.y * 0.16));
    float broad = fx * tri_w.x + fy * tri_w.y + fz * tri_w.z;
    float strata = sin(wp.y * 0.82 + (wp.x * 0.11 - wp.z * 0.09) + broad * 2.1) * 0.5 + 0.5;
    return broad * 0.62 + strata * 0.38;
}

vec3 warm_olive(vec3 c) {
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    vec3 desat = mix(vec3(l), c, 0.82);
    return vec3(desat.r * 1.07 + desat.g * 0.04, desat.g * 0.97, desat.b * 0.98 + 0.015);
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    v_splat = COLOR;
    v_cam_dist = length(v_world_pos - CAMERA_POSITION_WORLD);
}

void fragment() {
    vec3 wn = normalize(v_world_normal);
    vec2 wp = v_world_pos.xz;
    vec3 tri_w = pow(abs(wn), vec3(4.0));
    tri_w /= max(dot(tri_w, vec3(1.0)), 0.0001);

    float up_factor = clamp(wn.y, 0.0, 1.0);
    vec3 sun_n = normalize(sun_direction);
    float raw_sun = dot(wn, sun_n);
    float sun_face = smoothstep(-0.15, 0.80, raw_sun);

    float macro = fbm3(wp * 0.045);
    float clump_patch = fbm3(wp * 0.22 + vec2(7.3, -4.1));
    float detail = fbm3(wp * 0.78 + vec2(-2.1, 4.4));
    float fine_n = value_noise(wp * 3.4);

    vec2 wdir = normalize(vec2(0.86, 0.51));
    float cloud_n = fbm3(wp * 0.018 + vec2(0.4, 0.2) + wdir * (TIME + time_offset) * 0.012);
    float cloud_shd = mix(0.82, 1.06, smoothstep(0.30, 0.70, cloud_n));

    vec3 g_hollow = warm_olive(grass_hollow_emerald.rgb);
    vec3 g_mid = warm_olive(grass_mid_olive.rgb);
    vec3 g_sunlit = warm_olive(grass_sunlit_olive.rgb);

    float mid_cool = smoothstep(95.0, 265.0, v_cam_dist);
    float crest_fac = smoothstep(1.2, 12.0, v_world_pos.y);
    vec3 low_mid = mix(g_hollow, g_mid, crest_fac * (1.0 - mid_cool * 0.14));
    vec3 sunlit_grass = mix(g_sunlit, vec3(0.42, 0.52, 0.27), mid_cool * 0.22);
    float broad_patch = fbm3(wp * 0.018 + vec2(3.4, -6.1));
    vec3 meadow = mix(low_mid, sunlit_grass, smoothstep(0.20, 0.76, macro * 0.54 + clump_patch * 0.30 + broad_patch * 0.16));
    float clearing = smoothstep(0.56, 0.84, broad_patch * 0.65 + macro * 0.35) * smoothstep(0.70, 0.90, up_factor);
    meadow = mix(meadow, vec3(0.64, 0.65, 0.31), clearing * 0.34 * (1.0 - mid_cool * 0.35));
    float moss_hollow = smoothstep(0.58, 0.86, 1.0 - broad_patch) * smoothstep(45.0, 140.0, length(wp));
    meadow = mix(meadow, vec3(0.21, 0.35, 0.20), moss_hollow * 0.36);

    float turf_luma = dot(meadow, vec3(0.299, 0.587, 0.114));
    meadow = mix(meadow, vec3(turf_luma) * vec3(0.92, 0.96, 0.88), mid_cool * 0.14);
    float fine_tuft = value_noise(wp * 8.6 + vec2(detail * 1.3, -fine_n * 1.1));
    float micro_brush = value_noise(wp * 2.1 + vec2(-3.2, 1.9));
    meadow *= mix(0.88, 1.11, detail * 0.42 + fine_n * 0.30 + fine_tuft * 0.16 + micro_brush * 0.12);
    float h_grass = 0.38 + 0.40 * clump_patch + 0.14 * fine_n + 0.08 * fine_tuft;

    vec2 warp = vec2(value_noise(wp * 1.9), value_noise(wp * 1.9 + vec2(7.1, 3.9))) - 0.5;
    vec3 cob = voronoi_stones(wp * 3.1 + warp * 0.24);
    float stone_mask = smoothstep(0.018, 0.064, cob.x);
    float hue_t = clamp(cob.y * 0.65 + clump_patch * 0.35, 0.0, 1.0);
    vec3 cob_col = mix(cobble_slate.rgb, cobble_ochre.rgb, smoothstep(0.08, 0.56, hue_t));
    cob_col = mix(cob_col, cobble_cream.rgb, smoothstep(0.54, 0.95, hue_t));
    cob_col *= mix(0.90, 1.08, cob.z * 0.55 + fine_n * 0.45);

    if (plaza_tint_radius > 0.01) {
        float plaza_r = length(wp - plaza_center_xz);
        float plaza_zone = 1.0 - smoothstep(plaza_tint_radius * 0.65, plaza_tint_radius, plaza_r);
        cob_col = mix(cob_col, mix(cobble_ochre.rgb, cobble_cream.rgb, 0.64 + 0.26 * cob.y), plaza_zone * 0.48);
    }

    vec3 cob_mortar = mix(mortar_moss.rgb, g_hollow * 0.85, clamp(1.0 - v_splat.r, 0.0, 1.0) * 0.55);
    vec3 cobble_final = mix(cob_mortar, cob_col, stone_mask);
    float h_cob = mix(0.24, 0.74 + cob.z * 0.22, stone_mask);

    vec2 rock_f = eval_rock_facets(v_world_pos, tri_w);
    float facet_v = rock_f.x;
    float crevice_v = rock_f.y;
    float fine_grain = value_noise(wp * 2.4 + vec2(v_world_pos.y * 1.5, -v_world_pos.y * 1.2));

    float facet_mod = smoothstep(0.16, 0.84, facet_v * 0.72 + clamp(raw_sun * 0.5 + 0.5, 0.0, 1.0) * 0.28);
    vec3 rock_shadow_plane = mix(rock_grey.rgb * vec3(0.95, 0.96, 0.98), rock_warm.rgb * vec3(0.92, 0.88, 0.82), 0.34) * 0.88;
    vec3 rock_lit_plane = mix(rock_grey.rgb * vec3(0.98, 0.97, 0.94), rock_warm.rgb * vec3(1.04, 1.01, 0.95), 0.62 + facet_mod * 0.30);
    vec3 rock_col = mix(rock_shadow_plane, rock_lit_plane, facet_mod);
    float crev_l = dot(rock_crevice.rgb, vec3(0.299, 0.587, 0.114));
    vec3 crev_neutral = mix(vec3(crev_l), rock_crevice.rgb * vec3(0.98, 0.97, 0.95), 0.35) * 0.74;
    rock_col = mix(rock_col, crev_neutral, crevice_v * 0.36);

    float near_cliff_fade = 1.0 - smoothstep(145.0, 260.0, length(v_world_pos.xz));
    if (use_cliff_tex && near_cliff_fade > 0.01) {
        vec3 rx_t = texture(cliff_albedo_tex, vec2(v_world_pos.z, v_world_pos.y) * cliff_tex_scale).rgb;
        vec3 ry_t = texture(cliff_albedo_tex, v_world_pos.xz * cliff_tex_scale).rgb;
        vec3 rz_t = texture(cliff_albedo_tex, vec2(v_world_pos.x, v_world_pos.y) * cliff_tex_scale).rgb;
        vec3 tri_cliff = rx_t * tri_w.x + ry_t * tri_w.y + rz_t * tri_w.z;
        float tex_luma = dot(tri_cliff, vec3(0.299, 0.587, 0.114));
        vec3 planar_tex = mix(vec3(tex_luma), tri_cliff, 0.55);
        vec3 rock_tinted = rock_col * mix(vec3(0.86), vec3(1.12), planar_tex);
        rock_col = mix(rock_col, rock_tinted, cliff_tex_strength * 0.58 * near_cliff_fade);
    }

    vec3 far_ridge_col = mix(vec3(0.46, 0.54, 0.66), vec3(0.62, 0.70, 0.80), facet_mod * 0.72 + facet_v * 0.28);
    rock_col = mix(far_ridge_col, rock_col, near_cliff_fade);
    rock_col *= mix(0.93, 1.05, fine_grain * 0.6 + detail * 0.4);

    float dist_r = length(wp);
    float mid_hill_band = smoothstep(75.0, 165.0, dist_r) * (1.0 - smoothstep(100.0, 165.0, v_world_pos.y));
    float pine_n = fbm3(wp * 0.042 + vec2(2.3, -4.1));
    vec3 lush_hill = mix(vec3(0.22, 0.39, 0.22), vec3(0.42, 0.52, 0.25), smoothstep(0.26, 0.76, pine_n * 0.65 + sun_face * 0.35));
    meadow = mix(meadow, lush_hill, mid_hill_band * 0.62);

    float gorge_wet = 0.0;
    if (waterfall_gorge_wetness > 0.001) {
        float d_wf = min(length(wp - waterfall_west_xz), length(wp - waterfall_east_xz));
        gorge_wet = (1.0 - smoothstep(4.5, 14.0, d_wf)) * waterfall_gorge_wetness;
        rock_col = mix(rock_col, rock_col * vec3(0.58, 0.60, 0.62), gorge_wet * 0.72);
    }

    float ledge_moss = smoothstep(0.68, 0.86, up_factor + (clump_patch - 0.5) * 0.14) * smoothstep(0.28, 0.70, clump_patch);
    rock_col = mix(rock_col, mix(g_hollow, g_mid, sun_face), ledge_moss * 0.38 * (1.0 - gorge_wet * 0.5));
    float h_rock = 0.24 + 0.50 * facet_v - 0.07 * crevice_v + 0.14 * fine_grain;

    float shore_noise = (clump_patch - 0.5) * 0.22 + (detail - 0.5) * 0.10;
    vec3 peb = voronoi_stones(wp * 4.2 + warp * 0.22);
    vec3 peb_fine = voronoi_stones(wp * 9.6 + warp * 0.16);
    float peb_mask = smoothstep(0.025, 0.095, peb.x);
    float peb_fine_mask = smoothstep(0.030, 0.105, peb_fine.x);
    vec3 stone_warm_grey = mix(rock_grey.rgb * vec3(0.92, 0.90, 0.86), shore_sand.rgb * vec3(0.76, 0.74, 0.70), 0.26);
    vec3 stone_slate = shore_pebble_dark.rgb * vec3(0.88, 0.90, 0.93);
    vec3 peb_col = mix(stone_slate, stone_warm_grey, smoothstep(0.18, 0.86, peb.y * 0.68 + fine_n * 0.32));
    peb_col *= mix(0.86, 1.08, peb.z * 0.65 + peb_fine.z * 0.35);
    vec3 peb_grout = mix(stone_slate * 0.62, stone_warm_grey * 0.56, peb_fine_mask * 0.55);
    vec3 shore_col = mix(peb_grout, peb_col, peb_mask);
    float wet_line = 1.0 - smoothstep(-0.12, 0.74, v_world_pos.y + shore_noise * 0.45);
    shore_col = mix(shore_col, shore_col * vec3(0.56, 0.59, 0.62), wet_line * 0.78);
    float h_shore = 0.18 + 0.68 * mix(peb_fine.z * 0.55 + fine_n * 0.45, peb.z, peb_mask);

    float splat_warp = (fbm3(wp * 0.95 + vec2(3.1, -2.7)) - 0.5) * 0.22 + (detail - 0.5) * 0.12;
    float alpine_high = smoothstep(88.0, 148.0, v_world_pos.y);
    float slope_rock_boost = smoothstep(0.68, 0.44, up_factor + (clump_patch - 0.5) * 0.08) * (0.55 + 0.45 * near_cliff_fade)
        + alpine_high * smoothstep(0.86, 0.62, up_factor) * 0.72;
    float shore_tight = smoothstep(0.42, 0.76, v_splat.a + shore_noise * 0.26) * (1.0 - smoothstep(0.24, 0.78, v_world_pos.y + shore_noise));
    float grass_fill = v_splat.g + max(0.0, v_splat.a - shore_tight) * 0.92;
    float w_cob = max(0.0, v_splat.r + (h_cob - 0.45) * splat_height_contrast * smoothstep(0.0, 0.16, v_splat.r));
    float w_rock = max(0.0, max(max(v_splat.b * 0.90, gorge_wet * 0.85), slope_rock_boost * 1.02) + (h_rock - 0.45) * splat_height_contrast * 0.65 + splat_warp * smoothstep(0.0, 0.15, v_splat.b + slope_rock_boost));
    float w_shore = max(0.0, shore_tight * 1.18 + (h_shore - 0.45) * splat_height_contrast * 1.25 * smoothstep(0.0, 0.14, shore_tight));
    float w_grass = max(0.12, grass_fill * 1.08 + (h_grass - 0.45) * splat_height_contrast - splat_warp * 0.24 - alpine_high * 0.40);

    float max_w = max(max(w_cob, w_grass), max(w_rock, w_shore));
    float sharpness = 0.14;
    float wc = max(w_cob - (max_w - sharpness), 0.0);
    float wg = max(w_grass - (max_w - sharpness), 0.0);
    float wb = max(w_rock - (max_w - sharpness), 0.0);
    float wa = max(w_shore - (max_w - sharpness), 0.0);
    float w_sum = max(wc + wg + wb + wa, 0.0001);
    wc /= w_sum; wg /= w_sum; wb /= w_sum; wa /= w_sum;

    vec3 col = cobble_final * wc + meadow * wg + rock_col * wb + shore_col * wa;
    col *= cloud_shd;

    float horiz_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
    float mid_haze = smoothstep(235.0, 420.0, horiz_dist) * 0.22;
    float alpine_haze = smoothstep(320.0, 560.0, horiz_dist) * 0.30;
    float total_haze = clamp(mid_haze + alpine_haze, 0.0, 0.42);
    float mist_height = (1.0 - smoothstep(0.0, 22.0, v_world_pos.y)) * smoothstep(240.0, 420.0, horiz_dist);
    float mist_noise = 0.62 + 0.38 * fbm3(wp * 0.024 + vec2(1.4, -2.1));
    float valley_mist = clamp(mist_height * mist_noise * 0.16, 0.0, 0.16);

    vec3 sky_alpine_col = mix(vec3(0.32, 0.58, 0.72), vec3(0.46, 0.72, 0.94), smoothstep(280.0, 520.0, horiz_dist));
    col = mix(col, sky_alpine_col, total_haze);
    col = mix(col, valley_mist_color.rgb, valley_mist * 0.25);

    if (normal_strength > 0.001) {
        float eps = 0.03;
        float cx1 = voronoi_stones((wp + vec2(eps, 0.0)) * 3.1 + warp * 0.24).z;
        float cx0 = voronoi_stones((wp - vec2(eps, 0.0)) * 3.1 + warp * 0.24).z;
        float cz1 = voronoi_stones((wp + vec2(0.0, eps)) * 3.1 + warp * 0.24).z;
        float cz0 = voronoi_stones((wp - vec2(0.0, eps)) * 3.1 + warp * 0.24).z;
        vec3 n_cob = vec3(cx0 - cx1, 0.0, cz0 - cz1) * 1.45;

        float pe = 0.025;
        float px1 = voronoi_stones((wp + vec2(pe, 0.0)) * 4.2 + warp * 0.22).z;
        float px0 = voronoi_stones((wp - vec2(pe, 0.0)) * 4.2 + warp * 0.22).z;
        float pz1 = voronoi_stones((wp + vec2(0.0, pe)) * 4.2 + warp * 0.22).z;
        float pz0 = voronoi_stones((wp - vec2(0.0, pe)) * 4.2 + warp * 0.22).z;
        vec3 n_shore = vec3(px0 - px1, 0.0, pz0 - pz1) * 1.15;

        float re = 0.24;
        float rs0 = eval_rock_bump(v_world_pos, tri_w);
        float rsx = eval_rock_bump(v_world_pos + vec3(re, 0.0, 0.0), tri_w);
        float rsz = eval_rock_bump(v_world_pos + vec3(0.0, 0.0, re), tri_w);
        vec3 n_rock = vec3(rs0 - rsx, 0.0, rs0 - rsz) * 0.62;

        float ge = 0.14;
        float gx1 = fbm3((wp + vec2(ge, 0.0)) * 0.78 + vec2(-2.1, 4.4));
        float gx0 = fbm3((wp - vec2(ge, 0.0)) * 0.78 + vec2(-2.1, 4.4));
        float gz1 = fbm3((wp + vec2(0.0, ge)) * 0.78 + vec2(-2.1, 4.4));
        float gz0 = fbm3((wp - vec2(0.0, ge)) * 0.78 + vec2(-2.1, 4.4));
        vec3 n_grass = vec3(gx0 - gx1, 0.0, gz0 - gz1) * 0.22;

        vec3 n_world = normalize(wn + (n_cob * wc + n_rock * wb + n_grass * wg + n_shore * wa) * normal_strength);
        NORMAL = normalize((VIEW_MATRIX * vec4(n_world, 0.0)).xyz);
    }

    ALBEDO = col;
    ROUGHNESS = clamp(0.89 * wg + mix(0.84, 0.64, stone_mask) * wc + 0.84 * wb + mix(0.64, 0.22, wet_line) * wa, 0.18, 0.94);
    SPECULAR = clamp(0.04 * wg + 0.24 * wc + 0.12 * wb + mix(0.22, 0.46, wet_line) * wa, 0.03, 0.50);
    EMISSION = aerial_haze_color.rgb * clamp(total_haze * 0.03, 0.0, 0.02) + valley_mist_color.rgb * valley_mist * 0.02;
}

void light() {
    float ndotl = clamp((dot(NORMAL, LIGHT) + 0.20) / 1.20, 0.0, 1.0);
    float diffuse_band = smoothstep(0.12, 0.48, ndotl);
    float cast_shd = clamp(ATTENUATION, 0.0, 1.0);
    float lit = diffuse_band * (0.14 + 0.86 * cast_shd);

    float far_soft = smoothstep(85.0, 260.0, v_cam_dist);
    float up_n = clamp(normalize(v_world_normal).y, 0.0, 1.0);
    float rock_mask = clamp(max(v_splat.b, smoothstep(0.68, 0.44, up_n)), 0.0, 1.0);
    vec3 base_shd_tint = mix(shadow_teal.rgb, vec3(0.56, 0.66, 0.82), 0.55 + far_soft * 0.25);
    vec3 rock_shd_tint = mix(vec3(0.60, 0.64, 0.71), vec3(0.66, 0.70, 0.77), far_soft * 0.45);
    vec3 shd_tint = mix(base_shd_tint, rock_shd_tint, rock_mask);
    vec3 shd = ALBEDO * shd_tint * LIGHT_COLOR * mix(0.52, 0.56, rock_mask);
    vec3 sun = ALBEDO * vec3(1.04, 1.00, 0.92) * LIGHT_COLOR * 1.10;
    DIFFUSE_LIGHT += mix(shd, sun, lit);
}
