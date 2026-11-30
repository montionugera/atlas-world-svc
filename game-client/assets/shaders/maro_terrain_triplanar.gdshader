shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell M7 World-Space Triplanar Terrain Shader (Godot 4.7 Forward+)
// Eliminates the 4.73 m M1_ValleyTerrain quad-grid sawtooth cliff border & flat mint/brown bands
// by blending meadow grass, warm town courtyard earth, stratified limestone cliffs, and alpine
// forest/rock smoothly in fragment space via world normal + multi-scale <=3-octave FBM noise.

uniform sampler2D meadow_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D rock_tex : source_color, filter_linear_mipmap, repeat_enable;

uniform vec3 meadow_tint : source_color = vec3(0.38, 0.56, 0.24);
uniform vec3 town_earth_tint : source_color = vec3(0.68, 0.60, 0.49);
uniform vec3 cliff_tint : source_color = vec3(0.42, 0.42, 0.39);
uniform vec3 mountain_tint : source_color = vec3(0.32, 0.38, 0.44);
uniform vec3 alpine_pine_tint : source_color = vec3(0.15, 0.34, 0.18);
uniform vec3 alpine_meadow_tint : source_color = vec3(0.34, 0.52, 0.23);
uniform vec3 valley_mist_tint : source_color = vec3(0.30, 0.48, 0.70);

uniform float meadow_uv_scale : hint_range(0.005, 0.25) = 0.055;
uniform float rock_uv_scale : hint_range(0.005, 0.25) = 0.045;
uniform float town_radius : hint_range(60.0, 260.0) = 185.0;
uniform float cliff_slope_threshold : hint_range(0.55, 0.92) = 0.80;
uniform float alpine_height : hint_range(25.0, 90.0) = 46.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;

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

float fbm3(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 3; k++) {
        v += amp * value_noise(p);
        p = rot * p * 2.04 + vec2(13.7, 29.1);
        amp *= 0.5;
    }
    return v;
}

vec3 sample_triplanar(sampler2D tex, vec3 wp, vec3 w, float scale) {
    vec3 cx = texture(tex, wp.zy * scale).rgb;
    vec3 cy = texture(tex, wp.xz * scale).rgb;
    vec3 cz = texture(tex, wp.xy * scale).rgb;
    return cx * w.x + cy * w.y + cz * w.z;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec2 wp = v_world_pos.xz;
    vec3 n_abs = abs(v_world_normal);
    vec3 tri_w = pow(n_abs, vec3(4.0));
    tri_w /= max(dot(tri_w, vec3(1.0)), 0.0001);

    // Multi-scale world-space FBM (<= 3 octaves per call) to break texture tiling & polygon edges
    float fbm_macro = fbm3(wp * 0.018);
    float fbm_mid = fbm3(wp * 0.068 + vec2(19.3, -11.7));
    float fbm_fine = value_noise(wp * 0.26);

    // 1. Triplanar meadow & rock texture sampling with subtle macro scale variation
    vec3 meadow_a = sample_triplanar(meadow_tex, v_world_pos, tri_w, meadow_uv_scale);
    vec3 meadow_b = texture(meadow_tex, (wp * meadow_uv_scale * 0.42) + vec2(0.37, 0.71)).rgb;
    vec3 meadow_sample = mix(meadow_a, meadow_b, 0.35);

    vec3 rock_a = sample_triplanar(rock_tex, v_world_pos, tri_w, rock_uv_scale);
    vec3 rock_b = sample_triplanar(rock_tex, v_world_pos + vec3(11.0, 4.0, -7.0), tri_w, rock_uv_scale * 0.48);
    vec3 rock_sample = mix(rock_a, rock_b, 0.40);

    // 2. Meadow colour variation (sunlit golden-green grass vs richer emerald clover)
    vec3 grass_warm = meadow_sample * meadow_tint * 1.12;
    vec3 grass_deep = meadow_sample * meadow_tint * vec3(0.76, 0.88, 0.78);
    vec3 meadow_col = mix(grass_deep, grass_warm, smoothstep(0.28, 0.74, fbm_macro * 0.55 + fbm_mid * 0.45));
    meadow_col *= mix(0.92, 1.08, fbm_fine);

    // 3. Organic storybook town floor inside the walled city (r < 178 m, y > 1.8 m):
    // Warm sandstone courtyards & lanes woven into rich garden pockets so districts read as cohesive
    // layered neighborhoods instead of bright pale ring roads cutting across bare green grass parcels.
    float r = length(wp);
    float above_water = smoothstep(1.2, 3.0, v_world_pos.y);
    float town_zone = (1.0 - smoothstep(town_radius - 26.0, town_radius + 8.0, r + (fbm_macro - 0.5) * 20.0)) * above_water;
    float garden_mask = smoothstep(0.50, 0.78, fbm_mid * 0.62 + fbm_macro * 0.38) * smoothstep(32.0, 118.0, r);
    float stone_tile_var = value_noise(wp * 0.85) * 0.6 + value_noise(wp * 2.1 + vec2(4.3, -7.1)) * 0.4;
    float pave_blend = clamp(town_zone * (0.86 - garden_mask * 0.52), 0.0, 0.86);

    vec3 courtyard_stone = mix(rock_sample, meadow_sample, 0.16) * town_earth_tint;
    courtyard_stone *= mix(0.84, 1.12, stone_tile_var * 0.60 + fbm_mid * 0.40);
    // Subtle warm ochre / shady mossy pocket variation across town blocks
    vec3 town_garden_col = meadow_col * vec3(0.86, 0.90, 0.82);
    vec3 ground_col = mix(mix(meadow_col, town_garden_col, town_zone), courtyard_stone, pave_blend);

    // 4. Organic limestone cliff rock where v_world_normal.y < cliff_slope_threshold (0.80)
    // Perturbing slope with world-space FBM erases the 4.73 m grid sawtooth border completely.
    float slope_perturbed = v_world_normal.y + (fbm_macro - 0.5) * 0.14 + (fbm_mid - 0.5) * 0.06;
    float cliff_mask = 1.0 - smoothstep(cliff_slope_threshold - 0.15, cliff_slope_threshold + 0.03, slope_perturbed);

    // Organic 3D/world-XZ FBM rock crags & fractures (high-contrast crevices/highlights, zero contour rings)
    vec2 crag_uv = wp * 0.085 + vec2(v_world_pos.y * 0.045, -v_world_pos.y * 0.032) + (fbm_macro - 0.5) * 1.4;
    float crag_fbm = fbm3(crag_uv);
    float crag_detail = fbm3(wp * 0.19 - vec2(v_world_pos.y * 0.06, v_world_pos.y * 0.04) + vec2(5.7, -9.3));
    float crag_var = mix(0.64, 1.26, smoothstep(0.22, 0.72, crag_fbm * 0.60 + crag_detail * 0.40));
    vec3 cliff_col = rock_sample * cliff_tint * crag_var * mix(0.86, 1.12, fbm_fine);
    // Subtle moss/dust shelf where cliff meets flatter terrace tops
    float cliff_moss = smoothstep(0.46, 0.80, fbm_mid * 0.65 + crag_fbm * 0.35) * smoothstep(0.50, 0.78, v_world_normal.y);
    cliff_col = mix(cliff_col, meadow_col * vec3(0.62, 0.74, 0.58), cliff_moss * 0.50);

    vec3 surface_col = mix(ground_col, cliff_col, cliff_mask);

    // 5. Layered sunlit forested alpine hills, stratified rocky crags & cerulean valley depth haze
    // Uses : source_color uniforms (proper sRGB->linear) so mountains read as rich painterly cliffs + forest
    // receding cleanly into luminous azure mist for strong foreground-to-horizon depth separation.
    float hillside_height = smoothstep(13.0, 36.0, v_world_pos.y + (fbm_macro - 0.5) * 10.0);
    float outer_hills = smoothstep(176.0, 222.0, r + (fbm_macro - 0.5) * 20.0);
    float forest_blend = clamp(max(hillside_height * outer_hills, smoothstep(30.0, 52.0, v_world_pos.y)), 0.0, 1.0);
    if (forest_blend > 0.001) {
        float canopy_clump = fbm3(wp * 0.115 + vec2(-8.4, 5.2));
        float moss_patch = fbm3(wp * 0.042 + vec2(14.1, -17.3));
        float tree_canopy_shade = smoothstep(0.25, 0.78, value_noise(wp * 0.22 + vec2(crag_fbm * 2.0)));
        vec3 alpine_forest = mix(alpine_pine_tint, alpine_meadow_tint, smoothstep(0.20, 0.78, canopy_clump * 0.55 + moss_patch * 0.45));
        alpine_forest *= mix(0.76, 1.16, tree_canopy_shade * 0.60 + fbm_fine * 0.40) * (0.76 + 0.34 * meadow_sample.g);

        // Sculpted stratified rocky ridges, alpine crags & subtle snow-streaked high crests
        float strata = sin(v_world_pos.y * 0.18 + fbm_macro * 5.2 + crag_fbm * 2.8) * 0.5 + 0.5;
        float ridge_bias = smoothstep(82.0, 165.0, v_world_pos.y) * 0.24;
        float steep_cliff = 1.0 - smoothstep(0.44, 0.72, slope_perturbed - ridge_bias);
        float alpine_crag = mix(0.56, 1.20, smoothstep(0.18, 0.76, crag_fbm * 0.48 + crag_detail * 0.34 + strata * 0.18));
        vec3 slate_mtn = mix(vec3(0.24, 0.35, 0.46), cliff_tint * 1.04, strata * 0.42);
        vec3 sunlit_limestone = rock_sample * slate_mtn * alpine_crag * 1.15;
        vec3 alpine_col = mix(alpine_forest, sunlit_limestone, clamp(steep_cliff * 0.82, 0.0, 0.82));

        // Subtle sunlit snow dusting ONLY on high upper ridge ledges (y > 162m, never solid white origami!)
        float snow_line = smoothstep(158.0, 224.0, v_world_pos.y + (fbm_macro - 0.5) * 32.0 + (crag_fbm - 0.5) * 20.0);
        float snow_slope = smoothstep(0.46, 0.78, v_world_normal.y + (fbm_mid - 0.5) * 0.22);
        float snow_mask = clamp(snow_line * snow_slope * 0.62, 0.0, 0.58);
        vec3 alpine_snow = vec3(0.80, 0.87, 0.94) * mix(0.92, 1.06, fbm_fine);
        alpine_col = mix(alpine_col, alpine_snow, snow_mask);

        // Rich atmospheric cerulean mountain depth tint — keeps distant peaks painterly blue-slate, not chalk white
        float ridge_elev = smoothstep(85.0, 210.0, v_world_pos.y);
        float dist_ring = smoothstep(420.0, 820.0, r);
        alpine_col = mix(alpine_col, vec3(0.32, 0.48, 0.68), clamp(ridge_elev * 0.26 + dist_ring * 0.22, 0.0, 0.46));
        surface_col = mix(surface_col, alpine_col, forest_blend);
    }

    // 5b. Analytic sculpted alpine cliff & ridge normal relief so distant mountains catch crisp directional
    // sunlight & cool blue shadow facets instead of reading as smooth uniform cones.
    float relief_mask = max(cliff_mask, forest_blend * 0.84);
    if (relief_mask > 0.02) {
        float eps = 2.0;
        float h0 = fbm3((wp - vec2(eps, 0.0)) * 0.042) * 0.60 + fbm3((wp - vec2(eps, 0.0)) * 0.11) * 0.40;
        float h1 = fbm3((wp + vec2(eps, 0.0)) * 0.042) * 0.60 + fbm3((wp + vec2(eps, 0.0)) * 0.11) * 0.40;
        float h2 = fbm3((wp - vec2(0.0, eps)) * 0.042) * 0.60 + fbm3((wp - vec2(0.0, eps)) * 0.11) * 0.40;
        float h3 = fbm3((wp + vec2(0.0, eps)) * 0.042) * 0.60 + fbm3((wp + vec2(0.0, eps)) * 0.11) * 0.40;
        float gx = (h1 - h0) / (2.0 * eps);
        float gz = (h3 - h2) / (2.0 * eps);
        vec3 n_pert = normalize(v_world_normal + vec3(-gx, 0.0, -gz) * (relief_mask * 5.2));
        vec3 n_view = normalize((VIEW_MATRIX * vec4(n_pert, 0.0)).xyz);
        NORMAL = normalize(mix(NORMAL, n_view, relief_mask * 0.82));
    }

    // 6. Dark wet shoreline pebble/sand transition along y in [-2.70, -1.45] to mask 4.73 m bank triangles
    float shore_y = v_world_pos.y + (fbm_mid - 0.5) * 0.32 + (fbm_fine - 0.5) * 0.12;
    float shore_mask = 1.0 - smoothstep(-2.70, -1.45, shore_y);
    float shore_wet = 1.0 - smoothstep(-2.65, -2.00, shore_y);
    vec3 shore_col = rock_sample * vec3(0.42, 0.39, 0.35) * mix(0.88, 1.10, fbm_fine);
    surface_col = mix(surface_col, shore_col, shore_mask);

    ALBEDO = surface_col;
    float base_roughness = mix(0.91, 0.82, max(cliff_mask, forest_blend * 0.4));
    ROUGHNESS = mix(base_roughness, mix(0.74, 0.38, shore_wet), shore_mask);
    METALLIC = 0.01;
    SPECULAR = mix(mix(0.10, 0.22, cliff_mask), 0.28, shore_mask);
}
