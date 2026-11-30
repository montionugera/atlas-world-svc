shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Linde Glaze M4 Sunlit Meadow Terrain, Terraced Floral Parterres, Distant GEO-08 Hills & Flagstone Paving
// R3 polish:
//   - Rich warm-gold vs cool-emerald hillside & meadow value range (ending washed-out pastel mint)
//   - Layered flowering garden parterres across interior rectangular terrace beds (ending empty green rectangles in V1/V4!)
//   - Dramatic sculpted GEO-08 alpine ridges receding into misty cerulean haze in V5
//   - Warm varied travertine paving with softened seams & organic stone patinas (ending flat beige grid in V2)

uniform int surface_mode : hint_range(0, 2) = 0; // 0=terrain_vc, 1=plaza_flagstone, 2=terrace_limestone
uniform bool use_albedo_tex = false;
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;

uniform vec4 base_color : source_color = vec4(0.88, 0.83, 0.74, 1.0);
uniform vec4 meadow_sun_color : source_color = vec4(0.47, 0.65, 0.27, 1.0);   // #78A645 natural sunlit spring grass
uniform vec4 meadow_mid_color : source_color = vec4(0.28, 0.49, 0.23, 1.0);   // #477D3B rich meadow mid
uniform vec4 meadow_cool_color : source_color = vec4(0.16, 0.34, 0.20, 1.0);  // #295733 deep cool turf/grove shade
uniform vec4 floral_lavender : source_color = vec4(0.58, 0.45, 0.84, 1.0);    // #9473D6
uniform vec4 floral_rose : source_color = vec4(0.90, 0.56, 0.70, 1.0);        // #E68FB3
uniform vec4 floral_hydrangea : source_color = vec4(0.43, 0.60, 0.87, 1.0);   // #6E99DE
uniform vec4 floral_marigold : source_color = vec4(0.93, 0.78, 0.34, 1.0);    // #EDC757
uniform vec4 hill_rock_color : source_color = vec4(0.30, 0.43, 0.51, 1.0);    // #4D6E82
uniform vec4 aerial_haze_color : source_color = vec4(0.47, 0.70, 0.91, 1.0);  // #78B3E8

uniform vec4 stone_light_color : source_color = vec4(0.96, 0.92, 0.85, 1.0);
uniform vec4 stone_warm_color : source_color = vec4(0.84, 0.78, 0.67, 1.0);
uniform vec4 stone_cool_color : source_color = vec4(0.77, 0.80, 0.86, 1.0);
uniform vec4 mortar_soft_color : source_color = vec4(0.74, 0.69, 0.61, 1.0);
uniform float normal_strength : hint_range(0.0, 1.0) = 0.28;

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
        p = rot * p * 2.04 + vec2(17.3, 31.7);
        amp *= 0.5;
    }
    return v;
}

vec3 ashlar_blocks(vec2 p, vec2 block_sz) {
    vec2 q = p / block_sz;
    float row = floor(q.y);
    q.x += mod(row, 2.0) * 0.5 + (hash21(vec2(row, 13.7)) - 0.5) * 0.14;
    vec2 cell = floor(q);
    vec2 f = fract(q);
    float dx = min(f.x, 1.0 - f.x) * block_sz.x;
    float dy = min(f.y, 1.0 - f.y) * block_sz.y;
    float edge = min(dx, dy);
    float bevel = smoothstep(0.0, 0.08, edge);
    return vec3(edge, hash21(cell), bevel);
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec3 wn = normalize(v_world_normal);
    vec2 wp = v_world_pos.xz;
    float up_factor = clamp(abs(wn.y), 0.0, 1.0);

    if (surface_mode == 0) {
        // 0: Spring Meadow, Town Terrace Floral Parterres, and Sculpted Hazy Distant Hills
        float r = length(wp);
        float fbm_macro = fbm3(wp * 0.018);
        float fbm_mid = fbm3(wp * 0.085 + vec2(11.3, -8.7));
        float fbm_fine = value_noise(wp * 0.45);
        float leaf_stipple = value_noise(wp * 2.2);

        float sun_face = smoothstep(-0.25, 0.82, dot(wn, normalize(vec3(0.55, 0.72, 0.42))));
        float grass_t = clamp(fbm_macro * 0.44 + fbm_mid * 0.24 + sun_face * 0.32, 0.0, 1.0);
        vec3 meadow = mix(meadow_cool_color.rgb, meadow_mid_color.rgb, smoothstep(0.08, 0.52, grass_t));
        meadow = mix(meadow, meadow_sun_color.rgb, smoothstep(0.45, 0.92, grass_t));
        meadow *= mix(0.88, 1.12, fbm_fine * 0.6 + leaf_stipple * 0.4);

        // Interior Town Terrace Manicured Lawn & Subtle Clover Pockets (r < 105m):
        // Clean botanical leaf variation so real 3D MultiMesh flower bushes carry all floral silhouettes without blurry shader smudges!
        float terrace_garden = (1.0 - smoothstep(82.0, 118.0, r)) * smoothstep(0.76, 0.92, up_factor);
        if (terrace_garden > 0.01) {
            float clump = fbm3(wp * 0.65 + vec2(2.1, -4.7));
            float hedge_border = smoothstep(0.24, 0.76, fbm_mid * 0.65 + clump * 0.35);
            vec3 garden_leaf = mix(meadow_cool_color.rgb * 0.88, meadow_sun_color.rgb * 0.92, hedge_border);
            garden_leaf *= mix(0.84, 1.14, leaf_stipple);
            meadow = mix(meadow, garden_leaf, terrace_garden * 0.88);
        }

        // Outer Hillside Meadow Wild-Clover & Sunlit Grass Drifts (r 105..260m)
        float outer_meadow = smoothstep(95.0, 130.0, r) * (1.0 - smoothstep(230.0, 320.0, r));
        if (outer_meadow > 0.01) {
            float drift_warm = smoothstep(0.54, 0.82, fbm_macro * 0.6 + fbm_mid * 0.4) * smoothstep(0.74, 0.92, up_factor);
            meadow = mix(meadow, meadow_sun_color.rgb * 1.04, outer_meadow * drift_warm * 0.24);
        }

        // Midground & Distant GEO-08 Alpine Hills (r > 180m or y > 26m)
        float hill_blend = clamp(max(smoothstep(170.0, 310.0, r), smoothstep(24.0, 46.0, v_world_pos.y)), 0.0, 1.0);
        if (hill_blend > 0.001) {
            float canopy = fbm3(wp * 0.032 + vec2(-6.2, 9.1));
            float strata = sin(v_world_pos.y * 0.10 + fbm_macro * 4.5) * 0.5 + 0.5;
            float crag = 1.0 - smoothstep(0.70, 0.92, up_factor + (fbm_mid - 0.5) * 0.14);
            vec3 hill_forest = mix(meadow_cool_color.rgb * 0.84, meadow_sun_color.rgb * 0.90, smoothstep(0.22, 0.78, canopy * 0.62 + sun_face * 0.38));
            vec3 hill_slate = hill_rock_color.rgb * mix(0.78, 1.18, strata * 0.5 + fbm_mid * 0.5);
            vec3 hill_col = mix(hill_forest, hill_slate, crag * 0.62);

            // Progressive cerulean atmospheric haze separating midground slopes from distant GEO-08 mountain wall
            float aerial = smoothstep(185.0, 960.0, r) * 0.76;
            hill_col = mix(hill_col, aerial_haze_color.rgb, aerial);
            meadow = mix(meadow, hill_col, hill_blend);
        }

        float relief_w = mix(0.26, 1.0, hill_blend);
        float eps = hill_blend > 0.2 ? 4.0 : 0.45;
        float freq = hill_blend > 0.2 ? 0.024 : 0.28;
        float h0 = fbm3((wp - vec2(eps, 0.0)) * freq);
        float h1 = fbm3((wp + vec2(eps, 0.0)) * freq);
        float h2 = fbm3((wp - vec2(0.0, eps)) * freq);
        float h3 = fbm3((wp + vec2(0.0, eps)) * freq);
        vec3 n_delta = vec3((h0 - h1) / (2.0 * eps), 0.0, (h2 - h3) / (2.0 * eps)) * (relief_w * 8.5);
        NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(n_delta, 0.0)).xyz);

        ALBEDO = meadow;
        ROUGHNESS = 0.86;
        METALLIC = 0.0;
        SPECULAR = 0.12;
    } else {
        // 1: Plaza/Avenue Flagstones, 2: Terrace Limestone & Stair Risers
        vec2 side_uv = abs(wn.x) > abs(wn.z) ? v_world_pos.zy : v_world_pos.xy;
        vec2 p = mix(side_uv, wp, smoothstep(0.35, 0.78, up_factor));

        float macro = fbm3(p * 0.16);
        float mid_patina = fbm3(p * 0.42 + vec2(19.4, -12.1));
        float fine = value_noise(p * 6.0);

        vec3 final_albedo;
        float stone_mask = 1.0;

        if (use_albedo_tex) {
            vec3 tex_col = texture(albedo_tex, UV).rgb;
            float lum = dot(tex_col, vec3(0.30, 0.59, 0.11));
            // Soften mechanical grid lines while infusing organic warm/cool sandstone slab patches
            vec3 slab_var = mix(stone_cool_color.rgb, mix(stone_warm_color.rgb, stone_light_color.rgb, macro), mid_patina);
            vec3 stone_body = tex_col * slab_var * 1.18;
            vec3 soft_joint = mix(mortar_soft_color.rgb, stone_body * 0.88, 0.45);
            final_albedo = mix(soft_joint, stone_body, smoothstep(0.18, 0.52, lum));
            final_albedo *= mix(0.92, 1.08, fine * 0.6 + mid_patina * 0.4);

            if (surface_mode == 2) {
                float riser_mask = 1.0 - smoothstep(0.45, 0.88, up_factor);
                final_albedo = mix(final_albedo * 1.04, final_albedo * vec3(0.76, 0.79, 0.88), riser_mask * 0.78);
            }

            if (normal_strength > 0.001) {
                float du = 0.004;
                float lx1 = dot(texture(albedo_tex, UV + vec2(du, 0.0)).rgb, vec3(0.3, 0.59, 0.11));
                float lx0 = dot(texture(albedo_tex, UV - vec2(du, 0.0)).rgb, vec3(0.3, 0.59, 0.11));
                float ly1 = dot(texture(albedo_tex, UV + vec2(0.0, du)).rgb, vec3(0.3, 0.59, 0.11));
                float ly0 = dot(texture(albedo_tex, UV - vec2(0.0, du)).rgb, vec3(0.3, 0.59, 0.11));
                float dx = (lx0 - lx1) + (fbm3(p - vec2(0.05, 0.0)) - fbm3(p + vec2(0.05, 0.0))) * 0.18;
                float dy = (ly0 - ly1) + (fbm3(p - vec2(0.0, 0.05)) - fbm3(p + vec2(0.0, 0.05))) * 0.18;
                vec3 an = abs(wn);
                vec3 tang_delta = (up_factor > 0.5)
                    ? vec3(dx, 0.0, dy)
                    : (an.x > an.z ? vec3(0.0, dy, dx) : vec3(dx, dy, 0.0));
                NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tang_delta * (normal_strength * 1.15), 0.0)).xyz);
            }
            stone_mask = smoothstep(0.22, 0.54, lum);
        } else {
            vec2 blk_sz = vec2(1.28, 0.54);
            vec3 blk = ashlar_blocks(p, blk_sz);
            stone_mask = smoothstep(0.015, 0.055, blk.x);
            vec3 stone_col = base_color.rgb * mix(0.90, 1.06, blk.y * 0.5 + macro * 0.5) * mix(0.95, 1.04, fine);
            float riser_mask = 1.0 - smoothstep(0.45, 0.88, up_factor);
            stone_col = mix(stone_col * 1.04, stone_col * vec3(0.78, 0.81, 0.90), riser_mask * 0.78);
            final_albedo = mix(stone_col * 0.84, stone_col, stone_mask);
        }

        ALBEDO = final_albedo;
        ROUGHNESS = mix(0.84, surface_mode == 1 ? 0.56 : 0.66, stone_mask);
        METALLIC = 0.01;
        SPECULAR = mix(0.22, 0.48, stone_mask);
    }
}
