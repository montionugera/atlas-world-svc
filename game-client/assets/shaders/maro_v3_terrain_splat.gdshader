shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;

// Maro Bell v3 R4 — Painterly 4-Channel Splat Terrain Shader synced 1:1 with Genshin v13 Grass & Cloud Shadows!
// Vertex COLOR_0 RGBA splat channels:
//   R = Warm Sunlit Cobblestone Road / Plaza Flagstones (height-blended organic edges)
//   G = Lush Genshin Olive-Gold Meadow Grass synced 1:1 with maro_v3_genshin_grass.gdshader
//   B = Triplanar Stratified Sandstone / Mossy Hillside Rock Cliff Outcrop
//   A = Wet Riverbank Pebbles / Golden Sand Shore

uniform vec4 grass_hollow_emerald : source_color = vec4(0.18, 0.44, 0.24, 1.0);
uniform vec4 grass_mid_olive : source_color = vec4(0.35, 0.55, 0.19, 1.0);
uniform vec4 grass_sunlit_olive : source_color = vec4(0.55, 0.70, 0.21, 1.0);
uniform vec4 shadow_teal : source_color = vec4(0.26, 0.50, 0.56, 1.0);

uniform vec4 cobble_cream : source_color = vec4(0.86, 0.80, 0.68, 1.0);
uniform vec4 cobble_ochre : source_color = vec4(0.75, 0.66, 0.52, 1.0);
uniform vec4 cobble_slate : source_color = vec4(0.60, 0.59, 0.56, 1.0);
uniform vec4 mortar_moss : source_color = vec4(0.46, 0.43, 0.35, 1.0);

uniform vec4 rock_warm : source_color = vec4(0.68, 0.60, 0.48, 1.0);
uniform vec4 rock_grey : source_color = vec4(0.48, 0.50, 0.52, 1.0);
uniform vec4 rock_crevice : source_color = vec4(0.32, 0.34, 0.39, 1.0);

uniform vec4 shore_sand : source_color = vec4(0.74, 0.67, 0.50, 1.0);
uniform vec4 shore_pebble_dark : source_color = vec4(0.30, 0.29, 0.27, 1.0);

uniform vec4 aerial_haze_color : source_color = vec4(0.55, 0.73, 0.94, 1.0);
uniform vec4 valley_mist_color : source_color = vec4(0.76, 0.87, 0.98, 1.0);

uniform float time_offset = 0.0;
uniform float normal_strength : hint_range(0.0, 1.5) = 0.80;
uniform float splat_height_contrast : hint_range(0.05, 0.8) = 0.36;
// Maro Bell's x = +/-55 wet waterfall gorges; biome kits without those gorges set 0.0.
uniform float maro_gorge_strength : hint_range(0.0, 1.0) = 1.0;
// Cobble stones per metre (Maro Bell 3.35) and how strongly macro patches swing the meadow between hollow and sunlit greens.
uniform float cobble_scale : hint_range(1.0, 10.0) = 3.35;
// Road splat weight below which cobble is cut (clean verge); 0 keeps the soft feathered edge.
uniform float cobble_edge_cut : hint_range(0.0, 0.6) = 0.0;
uniform float meadow_variation : hint_range(0.0, 1.0) = 1.0;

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

float eval_rock_strata(vec3 wp, vec3 tri_w) {
    float fx = fbm3(vec2(wp.z * 0.14, wp.y * 0.30 + sin(wp.z * 0.09) * 0.45));
    float fy = fbm3(wp.xz * 0.16);
    float fz = fbm3(vec2(wp.x * 0.14, wp.y * 0.30 + sin(wp.x * 0.09) * 0.45));
    float f = fx * tri_w.x + fy * tri_w.y + fz * tri_w.z;
    float strata = 0.5 + 0.5 * sin(wp.y * 0.95 + f * 4.8);
    return clamp(f * 0.65 + smoothstep(0.22, 0.80, strata) * 0.35, 0.0, 1.0);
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
    float sun_face = smoothstep(-0.15, 0.80, dot(wn, normalize(vec3(0.62, 0.42, 0.66))));

    // Synced 1:1 with maro_v3_genshin_grass.gdshader & feat/F-258 stylized_ground.gdshader!
    float macro = fbm3(wp * 0.045);
    float clump_patch = fbm3(wp * 0.22 + vec2(7.3, -4.1));
    float detail = fbm3(wp * 0.78 + vec2(-2.1, 4.4));
    float fine_n = value_noise(wp * 3.4);

    float cloud_n = fbm3(wp * 0.018 + vec2(0.4, 0.2));
    float cloud_shd = mix(0.74, 1.06, smoothstep(0.30, 0.70, cloud_n));

    // --- Channel G: Rich Genshin Olive-Gold Meadow (calmer atmospheric mid/far hills + painterly micro-detail!) ---
    float mid_cool = smoothstep(58.0, 155.0, v_cam_dist);
    float crest_fac = smoothstep(1.2, 8.5, v_world_pos.y);
    vec3 low_mid = mix(grass_hollow_emerald.rgb, grass_mid_olive.rgb, crest_fac * (1.0 - mid_cool * 0.45));
    vec3 sunlit_grass = mix(grass_sunlit_olive.rgb, vec3(0.32, 0.50, 0.30), mid_cool * 0.62);
    vec3 meadow = mix(low_mid, sunlit_grass, mix(0.5, smoothstep(0.24, 0.76, macro * 0.68 + clump_patch * 0.32), meadow_variation));
    float turf_luma = dot(meadow, vec3(0.299, 0.587, 0.114));
    meadow = mix(meadow, vec3(turf_luma) * vec3(0.84, 0.96, 0.86), mid_cool * 0.34);
    float fine_tuft = value_noise(wp * 8.6 + vec2(detail * 1.3, -fine_n * 1.1));
    float micro_brush = value_noise(wp * 2.1 + vec2(-3.2, 1.9));
    meadow *= mix(0.86, 1.12, detail * 0.42 + fine_n * 0.30 + fine_tuft * 0.16 + micro_brush * 0.12);
    float h_grass = 0.36 + 0.42 * clump_patch + 0.14 * fine_n + 0.08 * fine_tuft;

    // --- Channel R: Warm Hand-Painted Cobblestones & Plaza Flagstones ---
    vec2 warp = vec2(value_noise(wp * 1.9), value_noise(wp * 1.9 + vec2(7.1, 3.9))) - 0.5;
    vec3 cob = voronoi_stones(wp * cobble_scale + warp * 0.24);
    float stone_mask = smoothstep(0.018, 0.064, cob.x);
    float hue_t = clamp(cob.y * 0.65 + clump_patch * 0.35, 0.0, 1.0);
    vec3 cob_col = mix(cobble_slate.rgb, cobble_ochre.rgb, smoothstep(0.08, 0.56, hue_t));
    cob_col = mix(cob_col, cobble_cream.rgb, smoothstep(0.54, 0.95, hue_t));
    cob_col *= mix(0.90, 1.08, cob.z * 0.55 + fine_n * 0.45);

    float plaza_r = length(wp - vec2(1.0, -4.0));
    float plaza_zone = 1.0 - smoothstep(8.0, 14.0, plaza_r);
    cob_col = mix(cob_col, mix(cobble_ochre.rgb, cobble_cream.rgb, 0.64 + 0.26 * cob.y), plaza_zone * 0.50);

    vec3 cob_mortar = mix(mortar_moss.rgb, grass_hollow_emerald.rgb * 0.85, clamp(1.0 - v_splat.r, 0.0, 1.0) * 0.55);
    vec3 cobble_final = mix(cob_mortar, cob_col, stone_mask);
    float h_cob = mix(0.24, 0.74 + cob.z * 0.22, stone_mask);

    // --- Channel B: Triplanar Sandstone / Mossy Hillside Rock + Dark Wet Waterfall Chute ---
    float strata_v = eval_rock_strata(v_world_pos, tri_w);
    float fine_grain = value_noise(wp * 2.6 + vec2(v_world_pos.y * 1.9, -v_world_pos.y * 1.4));
    vec3 rock_base = mix(rock_grey.rgb * 0.92, rock_warm.rgb, smoothstep(0.18, 0.78, clump_patch));
    vec3 rock_col = mix(rock_crevice.rgb, rock_base * 1.10, strata_v * 0.65 + sun_face * 0.25 + fine_grain * 0.10);
    rock_col *= mix(0.84, 1.12, detail * 0.5 + fine_grain * 0.5);

    // Wet shadowed cobalt-slate rock inside West (x=-55) & East (x=+55) waterfall gorges!
    float d_wf_w = abs(wp.x + 55.0);
    float d_wf_e = abs(wp.x - 55.0);
    float in_wf_z = smoothstep(-28.0, -18.0, wp.y) * (1.0 - smoothstep(26.0, 38.0, wp.y));
    float gorge_wet = (1.0 - smoothstep(4.5, 14.0, min(d_wf_w, d_wf_e))) * in_wf_z * maro_gorge_strength;
    rock_col = mix(rock_col, rock_col * vec3(0.48, 0.58, 0.74), gorge_wet * 0.72);

    float ledge_moss = smoothstep(0.54, 0.84, up_factor + (clump_patch - 0.5) * 0.22) * smoothstep(0.32, 0.72, clump_patch);
    rock_col = mix(rock_col, mix(grass_hollow_emerald.rgb, grass_mid_olive.rgb, sun_face), ledge_moss * 0.72 * (1.0 - gorge_wet * 0.5));
    float h_rock = 0.22 + 0.52 * strata_v + 0.18 * fine_grain;

    // --- Channel A: Wet Riverbank Pebbles & Golden Sand Shore ---
    vec3 peb = voronoi_stones(wp * 3.4 + warp * 0.35);
    float peb_mask = smoothstep(0.02, 0.08, peb.x);
    vec3 peb_col = mix(shore_pebble_dark.rgb, shore_sand.rgb * 0.92, peb.y * 0.68 + fine_n * 0.32);
    float pebble_vs_sand = smoothstep(0.85, -0.35, v_world_pos.y + (clump_patch - 0.5) * 0.35);
    vec3 shore_col = mix(shore_sand.rgb * mix(0.90, 1.10, fine_n), mix(shore_sand.rgb * 0.72, peb_col, peb_mask), pebble_vs_sand * 0.78);
    float wet_line = 1.0 - smoothstep(-0.20, 0.65, v_world_pos.y + (clump_patch - 0.5) * 0.20);
    shore_col = mix(shore_col, shore_col * vec3(0.52, 0.56, 0.58), wet_line * 0.72);
    float h_shore = 0.22 + 0.58 * mix(fine_n, peb.z, pebble_vs_sand);

    // --- Height-Based Splat Blending (continuous FBM warp — zero blocky grid or triangle step edges!) ---
    float splat_warp = (fbm3(wp * 0.95 + vec2(3.1, -2.7)) - 0.5) * 0.30 + (detail - 0.5) * 0.16;
    float slope_rock_boost = smoothstep(0.40, 0.14, up_factor);
    float w_cob = max(0.0, v_splat.r + (h_cob - 0.45) * splat_height_contrast * smoothstep(0.0, 0.16, v_splat.r));
    w_cob *= cobble_edge_cut > 0.0 ? smoothstep(cobble_edge_cut, cobble_edge_cut + 0.12, v_splat.r) : 1.0;
    float w_rock = max(0.0, max(max(v_splat.b * 0.62, gorge_wet * 0.78), slope_rock_boost * 0.92) + (h_rock - 0.45) * splat_height_contrast * 0.75 + splat_warp * smoothstep(0.0, 0.15, v_splat.b + slope_rock_boost));
    float w_shore = max(0.0, v_splat.a + (h_shore - 0.45) * splat_height_contrast * smoothstep(0.0, 0.16, v_splat.a));
    float w_grass = max(0.08, v_splat.g + (h_grass - 0.45) * splat_height_contrast - splat_warp * 0.35);

    float max_w = max(max(w_cob, w_grass), max(w_rock, w_shore));
    float sharpness = 0.36;
    float wc = max(w_cob - (max_w - sharpness), 0.0);
    float wg = max(w_grass - (max_w - sharpness), 0.0);
    float wb = max(w_rock - (max_w - sharpness), 0.0);
    float wa = max(w_shore - (max_w - sharpness), 0.0);
    float w_sum = max(wc + wg + wb + wa, 0.0001);
    wc /= w_sum; wg /= w_sum; wb /= w_sum; wa /= w_sum;

    vec3 col = cobble_final * wc + meadow * wg + rock_col * wb + shore_col * wa;
    col *= cloud_shd;

    // Restrained Horizontal Periwinkle Aerial Perspective (keeps V5/V6 lush emerald while softly tinting far ridges!)
    float horiz_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
    float dist_haze = smoothstep(85.0, 225.0, horiz_dist) * 0.42;
    float far_fade = smoothstep(145.0, 280.0, horiz_dist) * 0.22;
    float total_haze = clamp(dist_haze * 0.68 + far_fade, 0.0, 0.48);
    float mist_height = (1.0 - smoothstep(0.0, 11.0, v_world_pos.y)) * smoothstep(90.0, 170.0, horiz_dist);
    float mist_noise = 0.62 + 0.38 * fbm3(wp * 0.024 + vec2(1.4, -2.1));
    float valley_mist = clamp(mist_height * mist_noise * 0.28, 0.0, 0.28);

    col = mix(col, aerial_haze_color.rgb, total_haze);
    col = mix(col, valley_mist_color.rgb, valley_mist * 0.32);

    if (normal_strength > 0.001) {
        float eps = 0.03;
        float cx1 = voronoi_stones((wp + vec2(eps, 0.0)) * 3.35 + warp * 0.24).z;
        float cx0 = voronoi_stones((wp - vec2(eps, 0.0)) * 3.35 + warp * 0.24).z;
        float cz1 = voronoi_stones((wp + vec2(0.0, eps)) * 3.35 + warp * 0.24).z;
        float cz0 = voronoi_stones((wp - vec2(0.0, eps)) * 3.35 + warp * 0.24).z;
        vec3 n_cob = vec3(cx0 - cx1, 0.0, cz0 - cz1) * 1.45;

        float re = 0.18;
        float rs0 = eval_rock_strata(v_world_pos, tri_w);
        float rsx = eval_rock_strata(v_world_pos + vec3(re, 0.0, 0.0), tri_w);
        float rsz = eval_rock_strata(v_world_pos + vec3(0.0, 0.0, re), tri_w);
        vec3 n_rock = vec3(rs0 - rsx, 0.0, rs0 - rsz) * 1.9;

        vec3 n_world = normalize(wn + (n_cob * wc + n_rock * wb) * normal_strength);
        NORMAL = normalize((VIEW_MATRIX * vec4(n_world, 0.0)).xyz);
    }

    ALBEDO = col;
    ROUGHNESS = clamp(0.89 * wg + mix(0.84, 0.64, stone_mask) * wc + 0.84 * wb + mix(0.82, 0.24, wet_line) * wa, 0.18, 0.94);
    SPECULAR = clamp(0.04 * wg + 0.24 * wc + 0.12 * wb + mix(0.18, 0.45, wet_line) * wa, 0.03, 0.50);
    EMISSION = aerial_haze_color.rgb * clamp(total_haze * 0.06, 0.0, 0.08) + valley_mist_color.rgb * valley_mist * 0.08;
}

void light() {
    float ndotl = clamp((dot(NORMAL, LIGHT) + 0.34) / 1.34, 0.0, 1.0);
    float diffuse_band = smoothstep(0.08, 0.68, ndotl);
    // Preserve smooth PCF hardware shadow attenuation without threshold-crushing into stair-step squares!
    float cast_shd = clamp(ATTENUATION, 0.0, 1.0);
    float lit = diffuse_band * (0.36 + 0.64 * cast_shd);

    float far_soft = smoothstep(60.0, 185.0, v_cam_dist);
    vec3 shd_tint = mix(shadow_teal.rgb, vec3(0.66, 0.78, 0.94), far_soft * 0.65);
    vec3 shd = ALBEDO * shd_tint * LIGHT_COLOR * 0.88;
    vec3 sun = ALBEDO * LIGHT_COLOR * 0.96;
    DIFFUSE_LIGHT += mix(shd, sun, lit);
}
