shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell v2 M4 (R3) — Triplanar Limestone Cliff, Ashlar Masonry, Flagstone & Restrained-Mortar Cobble Shader
// World-space procedural (zero UV dependency):
//   0 = WarmCliffStone     (horizontal stratified limestone ledges, cool grey crevices & localized moss)
//   1 = MossyCliffRock     (moss-capped river & cliff boulders + stratified rock flanks)
//   2 = CreamLimestone     (warm sunlit ashlar masonry for ramparts, quay seawalls, bridge & aqueduct)
//   3 = WarmStoneTrim      (carved travertine cornice, coping, arch voussoirs & cap moldings)
//   4 = ShadedMasonry      (readable cool-indigo recessed ashlar stone for blind arches & seawall vaults)
//   5 = SunlitCobble       (smaller warm grey-beige/sandstone cobbles with soft buff mortar & shallow relief)
//   6 = PlazaFlagstone     (large deliberately laid limestone flagstones with hairline joints & subtle edge wear)
//   7 = StoneStairs        (sunlit dressed treads vs shaded vertical risers for stair flight clarity)
//   8 = CountryDirtRoad    (warm packed sunlit earth & gravel cart tracks)

uniform int surface_mode : hint_range(0, 8) = 2;
uniform vec4 base_color : source_color = vec4(0.83, 0.76, 0.64, 1.0);

uniform vec4 cliff_warm_color : source_color = vec4(0.60, 0.53, 0.43, 1.0);
uniform vec4 cliff_crevice_color : source_color = vec4(0.33, 0.34, 0.37, 1.0);
uniform vec4 cliff_moss_color : source_color = vec4(0.24, 0.43, 0.20, 1.0);

uniform vec4 limestone_light : source_color = vec4(0.91, 0.88, 0.80, 1.0);
uniform vec4 limestone_warm : source_color = vec4(0.78, 0.74, 0.66, 1.0);
uniform vec4 limestone_cool : source_color = vec4(0.60, 0.62, 0.66, 1.0);
uniform vec4 mortar_soft : source_color = vec4(0.45, 0.44, 0.42, 1.0);
uniform vec4 stair_riser_color : source_color = vec4(0.28, 0.28, 0.33, 1.0);

uniform vec4 cobble_warm : source_color = vec4(0.74, 0.71, 0.64, 1.0);
uniform vec4 cobble_cream : source_color = vec4(0.85, 0.83, 0.76, 1.0);
uniform vec4 cobble_cool : source_color = vec4(0.54, 0.56, 0.60, 1.0);

uniform float normal_strength : hint_range(0.0, 1.0) = 0.55;

varying vec3 v_world_pos;
varying vec3 v_world_normal;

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

vec3 voronoi_cobble(vec2 p) {
    vec2 n = floor(p);
    vec2 f = fract(p);
    float d1 = 8.0;
    float d2 = 8.0;
    vec2 best_cell = vec2(0.0);
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.18 + 0.64 * o) - f;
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
    float dome = clamp(1.0 - sqrt(d1) * 1.15, 0.0, 1.0);
    return vec3(edge, hash21(best_cell), dome);
}

vec3 ashlar_blocks(vec2 p, vec2 block_sz) {
    vec2 q = p / block_sz;
    float row = floor(q.y);
    float stagger = mod(row, 2.0) * 0.5 + (hash21(vec2(row, 17.3)) - 0.5) * 0.14;
    q.x += stagger;
    vec2 cell = floor(q);
    vec2 f = fract(q);
    float dx = min(f.x, 1.0 - f.x) * block_sz.x;
    float dy = min(f.y, 1.0 - f.y) * block_sz.y;
    float edge = min(dx, dy);
    float bevel = smoothstep(0.0, 0.09, edge);
    return vec3(edge, hash21(cell), bevel);
}

float eval_cliff_strata(vec3 wp, vec3 tri_w) {
    float rx = fbm3(vec2(wp.z * 0.16, wp.y * 0.26 + sin(wp.z * 0.11) * 0.5));
    float ry = fbm3(wp.xz * 0.18);
    float rz = fbm3(vec2(wp.x * 0.16, wp.y * 0.26 + sin(wp.x * 0.11) * 0.5));
    float f = rx * tri_w.x + ry * tri_w.y + rz * tri_w.z;
    float strata = 0.5 + 0.5 * sin(wp.y * 0.72 + f * 5.2);
    return clamp(f * 0.72 + smoothstep(0.22, 0.78, strata) * 0.28, 0.0, 1.0);
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec3 wn = normalize(v_world_normal);
    vec3 n_abs = abs(wn);
    vec3 tri_w = pow(n_abs, vec3(4.0));
    tri_w /= max(dot(tri_w, vec3(1.0)), 0.0001);

    float up_factor = clamp(wn.y, -1.0, 1.0);
    float abs_up = abs(wn.y);
    vec2 side_uv = n_abs.x > n_abs.z ? v_world_pos.zy : v_world_pos.xy;
    vec2 p = mix(side_uv, v_world_pos.xz, smoothstep(0.40, 0.80, abs_up));

    float macro_n = fbm3(p * 0.11);
    float meso_n = fbm3(p * 0.45 + vec2(9.4, -14.1));
    float fine_n = value_noise(p * 7.5);

    vec3 out_albedo = base_color.rgb;
    float out_rough = 0.78;
    float out_spec = 0.32;
    float out_ao = 1.0;

    if (surface_mode == 0 || surface_mode == 1) {
        // 0: Stratified Limestone Cliff Rock, 1: Moss-Capped River Boulders
        float strata_v = eval_cliff_strata(v_world_pos, tri_w);
        float crag = fbm3(p * 0.24 + vec2(v_world_pos.y * 0.16));
        float rock_t = smoothstep(0.16, 0.78, strata_v * 0.62 + crag * 0.38);

        vec3 rock_lit = mix(vec3(0.48, 0.47, 0.44), cliff_warm_color.rgb * 1.18, macro_n);
        vec3 rock_col = mix(cliff_crevice_color.rgb, rock_lit, smoothstep(0.12, 0.86, rock_t));
        rock_col *= mix(0.86, 1.14, fine_n);

        // Concentrate moss on upward ledges & top grass transition (never uniformly smear vertical faces)
        float moss_bias = (surface_mode == 1) ? 0.48 : 0.10;
        float top_moss = smoothstep(0.42 - moss_bias * 0.28, 0.78 - moss_bias * 0.18, up_factor + (meso_n - 0.5) * 0.28);
        float moss_patch = smoothstep(0.32, 0.74, fbm3(v_world_pos.xz * 0.30 + vec2(4.2, -7.8)));
        float moss_mask = clamp(top_moss * moss_patch + (surface_mode == 1 ? 0.18 * moss_patch * smoothstep(0.1, 0.5, up_factor) : 0.0), 0.0, 0.88);
        vec3 moss_col = mix(cliff_moss_color.rgb * 0.82, vec3(0.34, 0.56, 0.24), meso_n * 0.6 + fine_n * 0.4);
        out_albedo = mix(rock_col, moss_col, moss_mask);

        float wet = 1.0 - smoothstep(0.10, 1.75, v_world_pos.y + (meso_n - 0.5) * 0.35);
        out_albedo = mix(out_albedo, out_albedo * vec3(0.48, 0.52, 0.56), wet * 0.72);
        out_rough = mix(mix(0.88, 0.74, rock_t), 0.30, wet);
        out_spec = mix(0.22, 0.50, wet);
        out_ao = mix(0.62, 1.0, rock_t);

        float eps = 0.16;
        float h0 = eval_cliff_strata(v_world_pos - vec3(eps, 0.0, eps), tri_w);
        float hx = eval_cliff_strata(v_world_pos + vec3(eps, 0.0, 0.0), tri_w);
        float hy = eval_cliff_strata(v_world_pos + vec3(0.0, eps, 0.0), tri_w);
        float hz = eval_cliff_strata(v_world_pos + vec3(0.0, 0.0, eps), tri_w);
        vec3 n_pert = normalize(wn + vec3(h0 - hx, h0 - hy, h0 - hz) * (normal_strength * 2.6));
        NORMAL = normalize((VIEW_MATRIX * vec4(n_pert, 0.0)).xyz);
    } else if (surface_mode == 2 || surface_mode == 3 || surface_mode == 4) {
        // 2: Dressed Warm Limestone Walls/Ramparts/Bridge, 3: Carved Trim, 4: Shaded Blind-Arch Ashlar
        vec2 blk_sz = (surface_mode == 3) ? vec2(1.25, 0.54) : vec2(1.75, 0.76);
        vec3 bx = ashlar_blocks(v_world_pos.zy, blk_sz);
        vec3 by = ashlar_blocks(v_world_pos.xz, blk_sz);
        vec3 bz = ashlar_blocks(v_world_pos.xy, blk_sz);
        vec3 blk = bx * tri_w.x + by * tri_w.y + bz * tri_w.z;

        float joint_w = (surface_mode == 3) ? 0.022 : 0.032;
        float stone_mask = smoothstep(joint_w * 0.45, joint_w * 1.45, blk.x);

        vec3 stone_pal = mix(limestone_cool.rgb, mix(limestone_warm.rgb, limestone_light.rgb, blk.y), smoothstep(0.14, 0.88, macro_n * 0.40 + blk.y * 0.60));
        if (surface_mode == 3) {
            stone_pal = mix(limestone_warm.rgb * 0.94, limestone_light.rgb * 1.02, blk.y * 0.68 + meso_n * 0.32);
        } else if (surface_mode == 4) {
            stone_pal = mix(vec3(0.24, 0.25, 0.32), vec3(0.36, 0.37, 0.45), blk.y * 0.6 + meso_n * 0.4);
        }
        stone_pal *= mix(0.92, 1.06, blk.z * 0.55 + fine_n * 0.45);

        vec3 seam_col = (surface_mode == 4) ? vec3(0.14, 0.15, 0.21) : mortar_soft.rgb * mix(0.86, 1.04, fine_n);
        out_albedo = mix(seam_col, stone_pal, stone_mask);
        out_ao = mix(0.58, 1.0, stone_mask * 0.7 + 0.3);

        if (surface_mode != 4) {
            float water_damp = 1.0 - smoothstep(0.15, 2.35, v_world_pos.y + (meso_n - 0.5) * 0.40);
            float base_moss = water_damp * smoothstep(0.42, 0.80, fbm3(p * 0.55));
            out_albedo = mix(out_albedo, out_albedo * vec3(0.68, 0.72, 0.70), water_damp * 0.50);
            out_albedo = mix(out_albedo, cliff_moss_color.rgb * 0.92, base_moss * 0.45);
        }

        if (normal_strength > 0.001) {
            float eps = 0.03;
            vec3 b_dx = ashlar_blocks(p + vec2(eps, 0.0), blk_sz) - ashlar_blocks(p - vec2(eps, 0.0), blk_sz);
            vec3 b_dy = ashlar_blocks(p + vec2(0.0, eps), blk_sz) - ashlar_blocks(p - vec2(0.0, eps), blk_sz);
            vec3 tang = (abs_up > 0.5) ? vec3(-b_dx.z, 0.0, -b_dy.z) : (n_abs.x > n_abs.z ? vec3(0.0, -b_dy.z, -b_dx.z) : vec3(-b_dx.z, -b_dy.z, 0.0));
            NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tang * (normal_strength * 0.65), 0.0)).xyz);
        }

        out_rough = mix(0.86, surface_mode == 3 ? 0.64 : 0.72, stone_mask);
        out_spec = mix(0.22, 0.42, stone_mask);
        out_ao = mix(0.82, 1.0, stone_mask);
    } else if (surface_mode == 5) {
        // 5: Smaller Irregular Warm Grey-Beige Cobblestones with Soft Restrained Mortar (never thick dark outlines!)
        vec2 warp = vec2(value_noise(p * 1.9), value_noise(p * 1.9 + vec2(8.3, 4.1))) - 0.5;
        vec3 cob = voronoi_cobble(p * 2.15 + warp * 0.28);
        float stone_mask = smoothstep(0.022, 0.068, cob.x);

        float hue_t = clamp(cob.y * 0.72 + macro_n * 0.28, 0.0, 1.0);
        vec3 c_col = mix(cobble_cool.rgb, cobble_warm.rgb, smoothstep(0.10, 0.64, hue_t));
        c_col = mix(c_col, cobble_cream.rgb, smoothstep(0.60, 0.96, hue_t));
        c_col *= mix(0.88, 1.10, cob.z * 0.65 + fine_n * 0.35);

        float wear_swath = smoothstep(0.30, 0.78, fbm3(p * 0.14 + vec2(5.1, -3.4)));
        c_col *= mix(0.92, 1.08, wear_swath);

        float moss_crevice = smoothstep(0.62, 0.88, meso_n) * (1.0 - stone_mask);
        vec3 seam_col = mix(mortar_soft.rgb * mix(0.92, 1.08, fine_n), cliff_moss_color.rgb * 0.88, moss_crevice * 0.28);
        out_albedo = mix(seam_col, c_col, stone_mask);

        if (normal_strength > 0.001 && abs_up > 0.45) {
            float eps = 0.03;
            float hx1 = voronoi_cobble((p + vec2(eps, 0.0)) * 2.15 + warp * 0.28).z;
            float hx0 = voronoi_cobble((p - vec2(eps, 0.0)) * 2.15 + warp * 0.28).z;
            float hz1 = voronoi_cobble((p + vec2(0.0, eps)) * 2.15 + warp * 0.28).z;
            float hz0 = voronoi_cobble((p - vec2(0.0, eps)) * 2.15 + warp * 0.28).z;
            vec3 n_w = normalize(wn + vec3(hx0 - hx1, 0.0, hz0 - hz1) * (normal_strength * 1.85));
            NORMAL = normalize((VIEW_MATRIX * vec4(n_w, 0.0)).xyz);
        }

        out_rough = mix(0.86, 0.60, stone_mask);
        out_spec = mix(0.22, 0.46, stone_mask);
        out_ao = mix(0.84, 1.0, stone_mask);
    } else if (surface_mode == 6 || surface_mode == 7) {
        // 6: Large Deliberately Laid Plaza Limestone Flagstones, 7: Cut-Stone Stair Treads & Shaded Risers
        vec2 blk_sz = (surface_mode == 6) ? vec2(2.15, 1.38) : vec2(1.25, 0.60);
        vec3 blk = ashlar_blocks(p, blk_sz);
        float stone_mask = smoothstep(0.015, 0.048, blk.x);

        float hue_t = clamp(blk.y * 0.68 + macro_n * 0.32, 0.0, 1.0);
        vec3 flag_col = mix(limestone_warm.rgb, limestone_light.rgb, hue_t);
        flag_col = mix(flag_col, limestone_cool.rgb * 1.05, smoothstep(0.50, 0.86, meso_n) * 0.34);
        flag_col *= mix(0.92, 1.07, blk.z * 0.55 + fine_n * 0.45);

        if (surface_mode == 7) {
            float riser = 1.0 - smoothstep(0.45, 0.88, abs_up);
            flag_col = mix(flag_col * 1.04, stair_riser_color.rgb * mix(0.90, 1.08, fine_n), riser * 0.90);
        }

        vec3 seam_col = mortar_soft.rgb * (surface_mode == 7 ? 0.64 : 0.88);
        out_albedo = mix(seam_col, flag_col, stone_mask);

        if (normal_strength > 0.001 && abs_up > 0.45) {
            float eps = 0.03;
            float hx = ashlar_blocks(p + vec2(eps, 0.0), blk_sz).z - ashlar_blocks(p - vec2(eps, 0.0), blk_sz).z;
            float hz = ashlar_blocks(p + vec2(0.0, eps), blk_sz).z - ashlar_blocks(p - vec2(0.0, eps), blk_sz).z;
            vec3 n_w = normalize(wn + vec3(-hx, 0.0, -hz) * (normal_strength * 1.45));
            NORMAL = normalize((VIEW_MATRIX * vec4(n_w, 0.0)).xyz);
        }

        out_rough = mix(0.84, 0.56, stone_mask);
        out_spec = mix(0.24, 0.48, stone_mask);
        out_ao = mix(0.76, 1.0, stone_mask);
    } else {
        // 8: Country Dirt & Sunlit Gravel Cart Track
        float pebble = value_noise(p * 4.8);
        float grit = value_noise(p * 12.0);
        vec3 earth_warm = vec3(0.58, 0.44, 0.28);
        vec3 earth_pale = vec3(0.73, 0.61, 0.44);
        out_albedo = mix(earth_warm, earth_pale, macro_n * 0.60 + meso_n * 0.40);
        out_albedo *= mix(0.86, 1.14, pebble * 0.6 + grit * 0.4);
        out_rough = 0.92;
        out_spec = 0.16;
    }

    // Waterline damp moss & mineral weathering along river-facing quay walls & bridge piers
    if (surface_mode >= 2 && surface_mode <= 4 && v_world_pos.y < 2.25 && v_world_pos.z > 24.0) {
        float wet_t = 1.0 - smoothstep(0.45, 2.25, v_world_pos.y + (meso_n - 0.5) * 0.42);
        vec3 tide_moss = mix(vec3(0.18, 0.22, 0.20), vec3(0.15, 0.27, 0.13), smoothstep(0.42, 0.78, fbm3(p * 1.4)));
        out_albedo = mix(out_albedo, tide_moss, wet_t * 0.72);
        out_rough = mix(out_rough, 0.34, wet_t * 0.65);
    }

    ALBEDO = out_albedo;
    ROUGHNESS = out_rough;
    METALLIC = 0.01;
    SPECULAR = out_spec;
    AO = out_ao;
    AO_LIGHT_AFFECT = 0.36;
}
