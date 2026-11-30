shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Maro Bell v2 M4 (R3) — Restrained Meadow Hills, Triplanar Rock-Strata Slopes, Snow-Free Emerald-Blue GEO-08 Ridges & Foliage
// World-space procedural (zero UV dependency):
//   0 = ValleyTerrain   (natural golden-olive meadows, 3D triplanar stratified rock slopes + rim moss, riverbed & snow-free emerald-blue ridges)
//   1 = LeafGreen       (lush sunlit spring green tree & shrub canopies)
//   2 = LeafSunnyLime   (warm golden-lime sunlit canopies)
//   3 = LeafAutumnGold  (golden-amber foliage accents)
//   4 = LeafCypress     (Mediterranean pine/cypress with olive sun tips)
//   5 = BlossomPink     (cherry/pink blossom canopies & planter blooms)
//   6 = FlowerViolet    (lavender/violet planter & meadow blooms)

uniform int surface_mode : hint_range(0, 6) = 0;

uniform vec4 meadow_sun_color : source_color = vec4(0.68, 0.76, 0.28, 1.0);   // bright sunlit spring olive-gold meadow
uniform vec4 meadow_mid_color : source_color = vec4(0.36, 0.60, 0.24, 1.0);   // vibrant spring sage-emerald meadow
uniform vec4 meadow_cool_color : source_color = vec4(0.20, 0.42, 0.24, 1.0);  // crisp emerald shadow
uniform vec4 slope_rock_warm : source_color = vec4(0.60, 0.53, 0.43, 1.0);
uniform vec4 slope_rock_grey : source_color = vec4(0.42, 0.43, 0.45, 1.0);
uniform vec4 slope_rock_shadow : source_color = vec4(0.28, 0.30, 0.35, 1.0);
uniform vec4 riverbed_dark_color : source_color = vec4(0.08, 0.16, 0.19, 1.0);
uniform vec4 ridge_near_emerald : source_color = vec4(0.20, 0.48, 0.35, 1.0); // snow-free nearer emerald ridge
uniform vec4 ridge_far_bluegreen : source_color = vec4(0.30, 0.54, 0.66, 1.0); // snow-free atmospheric blue-green far ridge
uniform vec4 aerial_haze_tint : source_color = vec4(0.68, 0.83, 0.96, 1.0);

uniform vec4 blossom_pink_color : source_color = vec4(0.94, 0.58, 0.73, 1.0);
uniform vec4 flower_violet_color : source_color = vec4(0.56, 0.40, 0.86, 1.0);
uniform vec4 leaf_gold_color : source_color = vec4(0.84, 0.55, 0.18, 1.0);
uniform vec4 cream_highlight : source_color = vec4(0.98, 0.92, 0.78, 1.0);

uniform float wind_speed : hint_range(0.0, 4.0) = 1.4;
uniform float wind_amp : hint_range(0.0, 0.12) = 0.035;
uniform float time_offset = 0.0;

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
        p = rot * p * 2.04 + vec2(15.1, 23.7);
        amp *= 0.5;
    }
    return v;
}

float eval_slope_strata(vec3 wp, vec3 tri_w) {
    float fx = fbm3(vec2(wp.z * 0.075, wp.y * 0.24 + sin(wp.z * 0.05) * 0.4));
    float fy = fbm3(wp.xz * 0.095);
    float fz = fbm3(vec2(wp.x * 0.075, wp.y * 0.24 + sin(wp.x * 0.05) * 0.4));
    float f = fx * tri_w.x + fy * tri_w.y + fz * tri_w.z;
    float strata = 0.5 + 0.5 * sin(wp.y * 1.35 + f * 5.2);
    return clamp(f * 0.42 + smoothstep(0.20, 0.80, strata) * 0.58, 0.0, 1.0);
}

void vertex() {
    float t = TIME + time_offset;
    vec3 wv = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    if (surface_mode > 0) {
        float phase = dot(wv.xz, vec2(0.38, 0.52)) + wv.y * 0.4;
        float gust = sin(t * wind_speed + phase) * 0.65 + sin(t * wind_speed * 2.1 - phase) * 0.35;
        float w_scale = (surface_mode >= 5) ? 0.45 : 0.90;
        VERTEX.x += gust * wind_amp * w_scale;
        VERTEX.z += cos(t * wind_speed * 0.85 + phase) * wind_amp * 0.6 * w_scale;
    }
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec3 wn = normalize(v_world_normal);
    vec3 n_abs = abs(wn);
    vec3 tri_w = pow(n_abs, vec3(4.0));
    tri_w /= max(dot(tri_w, vec3(1.0)), 0.0001);

    vec2 wp = v_world_pos.xz;
    float up_factor = clamp(wn.y, 0.0, 1.0);
    float sun_face = smoothstep(-0.18, 0.78, dot(wn, normalize(vec3(0.64, 0.38, 0.66))));

    if (surface_mode == 0) {
        // 0: Valley Terrain, 3D Triplanar Stratified Slope Cliffs, Wet Riverbed & Snow-Free GEO-08 Ridges
        float r = length(wp);
        float fbm_macro = fbm3(wp * 0.014);
        float fbm_mid = fbm3(wp * 0.052 + vec2(11.3, -8.7));
        float fbm_fine = value_noise(wp * 0.32);
        float blade_stipple = value_noise(wp * 2.2);

        float grass_t = clamp(fbm_macro * 0.38 + fbm_mid * 0.22 + sun_face * 0.40, 0.0, 1.0);
        vec3 terrain_col = mix(meadow_cool_color.rgb, meadow_mid_color.rgb, smoothstep(0.08, 0.50, grass_t));
        terrain_col = mix(terrain_col, meadow_sun_color.rgb, smoothstep(0.45, 0.88, grass_t));
        terrain_col *= mix(0.86, 1.12, fbm_fine * 0.6 + blade_stipple * 0.4);

        // Warm golden wheatfields & sunlit cultivated meadow glades on outer hills (r 55..480 m) matching Ref 05/10!
        float glade_zone = smoothstep(55.0, 105.0, r) * (1.0 - smoothstep(350.0, 500.0, r)) * smoothstep(0.66, 0.90, up_factor);
        if (glade_zone > 0.01) {
            float drift_gold = smoothstep(0.40, 0.74, fbm3(wp * 0.022 + vec2(-14.2, 9.7)));
            float crop_rows = 0.88 + 0.12 * sin((wp.x * 0.7 + wp.y * 0.7) * 0.45);
            terrain_col = mix(terrain_col, vec3(0.82, 0.72, 0.24) * crop_rows, glade_zone * drift_gold * 0.56);
        }

        // True 3D Triplanar Stratified Rock Outcrops on steep riverbanks & cliffs (never vertically stretched brown bands!)
        float slope_pert = up_factor + (fbm_macro - 0.5) * 0.16 + (fbm_mid - 0.5) * 0.08;
        float cliff_mask = 1.0 - smoothstep(0.60, 0.86, slope_pert);
        float rock_strata_n = 0.0;
        if (cliff_mask > 0.01) {
            rock_strata_n = eval_slope_strata(v_world_pos, tri_w);
            vec3 rock_base = mix(slope_rock_grey.rgb, slope_rock_warm.rgb, smoothstep(0.25, 0.78, fbm_mid));
            vec3 rock = mix(slope_rock_shadow.rgb, rock_base * 1.15, rock_strata_n * 0.72 + sun_face * 0.28);
            // Concentrate moss ONLY on grass-to-rock transition rim & damp shelves (never smearing vertical faces)
            float transition_moss = smoothstep(0.56, 0.80, slope_pert) * smoothstep(0.38, 0.76, fbm_mid);
            float damp_ledge_moss = smoothstep(0.44, 0.74, up_factor) * (1.0 - smoothstep(1.2, 4.5, v_world_pos.y));
            rock = mix(rock, meadow_mid_color.rgb, clamp(max(transition_moss, damp_ledge_moss) * 0.75, 0.0, 0.82));
            terrain_col = mix(terrain_col, rock, cliff_mask * 0.94);
        }

        // Layered snow-free emerald -> muted blue-green distant GEO-08 ridges + stronger M8 R3 aerial perspective
        float hill_dist = smoothstep(115.0, 340.0, r);
        float hill_elev = smoothstep(38.0, 108.0, v_world_pos.y);
        float far_blend = clamp(max(hill_dist, hill_elev), 0.0, 1.0);
        if (far_blend > 0.001) {
            float canopy = fbm3(wp * 0.022 + vec2(-5.2, 8.1));
            float dist_t = smoothstep(155.0, 740.0, r);
            vec3 near_ridge = mix(meadow_cool_color.rgb, ridge_near_emerald.rgb, canopy * 0.65 + sun_face * 0.35);
            vec3 far_ridge = mix(ridge_far_bluegreen.rgb * 0.86, ridge_far_bluegreen.rgb * 1.14, canopy * 0.5 + sun_face * 0.5);
            vec3 mtn_col = mix(near_ridge, far_ridge, dist_t);

            float far_rock = 1.0 - smoothstep(0.48, 0.78, slope_pert);
            mtn_col = mix(mtn_col, vec3(0.18, 0.30, 0.38) * mix(0.85, 1.20, eval_slope_strata(v_world_pos * 0.45, tri_w)), far_rock * 0.45);

            float haze = smoothstep(195.0, 860.0, r) * 0.52;
            mtn_col = mix(mtn_col, aerial_haze_tint.rgb, haze);
            terrain_col = mix(terrain_col, mtn_col, far_blend);
        }

        // Dark wet pebble/slate riverbed & damp waterline collar (y < 0.85 m)
        float shore_y = v_world_pos.y + (fbm_mid - 0.5) * 0.34;
        float bed_mask = 1.0 - smoothstep(-0.35, 0.90, shore_y);
        float bed_wet = 1.0 - smoothstep(-0.20, 0.40, shore_y);
        vec3 bed_col = riverbed_dark_color.rgb * mix(0.82, 1.18, fbm_fine);
        terrain_col = mix(terrain_col, bed_col, bed_mask * 0.92);

        // Triplanar cliff rock normal relief + sculpted hill bump relief
        float eps = far_blend > 0.20 ? 5.5 : 0.70;
        float freq = far_blend > 0.20 ? 0.016 : 0.18;
        float h0 = fbm3((wp - vec2(eps, 0.0)) * freq);
        float h1 = fbm3((wp + vec2(eps, 0.0)) * freq);
        float h2 = fbm3((wp - vec2(0.0, eps)) * freq);
        float h3 = fbm3((wp + vec2(0.0, eps)) * freq);
        vec3 n_pert = normalize(wn + vec3(h0 - h1, 0.0, h2 - h3) * mix(1.6, 8.5, far_blend));
        if (cliff_mask > 0.15) {
            float ce = 0.22;
            float s0 = eval_slope_strata(v_world_pos - vec3(ce, 0.0, ce), tri_w);
            float sx = eval_slope_strata(v_world_pos + vec3(ce, 0.0, 0.0), tri_w);
            float sy = eval_slope_strata(v_world_pos + vec3(0.0, ce, 0.0), tri_w);
            float sz = eval_slope_strata(v_world_pos + vec3(0.0, 0.0, ce), tri_w);
            n_pert = normalize(n_pert + vec3(s0 - sx, s0 - sy, s0 - sz) * (cliff_mask * 2.2));
        }
        NORMAL = normalize((VIEW_MATRIX * vec4(n_pert, 0.0)).xyz);

        ALBEDO = terrain_col;
        ROUGHNESS = mix(0.88, 0.38, bed_wet);
        METALLIC = 0.0;
        SPECULAR = mix(0.14, 0.38, bed_wet);
    } else {
        // 1..6: Trees, Shrubs, Sakura Blossoms & Floral Planter Foliage
        vec2 p_leaf = v_world_pos.xz * 2.2 + vec2(v_world_pos.y * 1.4, -v_world_pos.y * 1.1);
        float cluster = fbm3(p_leaf);
        float stipple = value_noise(v_world_pos.xz * 8.5 + vec2(v_world_pos.y * 6.5));
        float sun_top = smoothstep(-0.30, 0.84, wn.y);
        float lit_t = smoothstep(0.18, 0.86, cluster * 0.55 + sun_top * 0.45);

        vec3 out_col = meadow_mid_color.rgb;
        float out_trans = 0.34;

        if (surface_mode == 1) {
            out_col = mix(meadow_cool_color.rgb * 0.90, mix(meadow_mid_color.rgb, meadow_sun_color.rgb, 0.65), lit_t);
            out_col *= mix(0.86, 1.14, stipple);
        } else if (surface_mode == 2) {
            out_col = mix(meadow_mid_color.rgb, meadow_sun_color.rgb * 1.12, lit_t);
            out_col = mix(out_col, cream_highlight.rgb, smoothstep(0.65, 0.92, stipple) * sun_top * 0.22);
        } else if (surface_mode == 3) {
            vec3 amber_shade = vec3(0.46, 0.25, 0.06);
            out_col = mix(amber_shade, leaf_gold_color.rgb * 1.14, lit_t);
            out_col *= mix(0.88, 1.14, stipple);
        } else if (surface_mode == 4) {
            vec3 pine_deep = vec3(0.07, 0.21, 0.13);
            vec3 pine_tip = vec3(0.20, 0.42, 0.20);
            out_col = mix(pine_deep, pine_tip, lit_t);
            out_col *= mix(0.86, 1.12, stipple);
            out_trans = 0.20;
        } else if (surface_mode == 5) {
            vec3 sakura_shade = blossom_pink_color.rgb * vec3(0.68, 0.62, 0.78);
            out_col = mix(sakura_shade, mix(blossom_pink_color.rgb, cream_highlight.rgb, 0.28), lit_t);
            out_col *= mix(0.88, 1.12, stipple);
            out_trans = 0.42;
        } else {
            vec3 violet_shade = flower_violet_color.rgb * vec3(0.64, 0.58, 0.80);
            out_col = mix(violet_shade, mix(flower_violet_color.rgb, cream_highlight.rgb, 0.22), lit_t);
            out_col *= mix(0.88, 1.14, stipple);
            out_trans = 0.38;
        }

        float eps = 0.12;
        float c0 = fbm3(p_leaf - vec2(eps, 0.0));
        float c1 = fbm3(p_leaf + vec2(eps, 0.0));
        float c2 = fbm3(p_leaf - vec2(0.0, eps));
        float c3 = fbm3(p_leaf + vec2(0.0, eps));
        vec3 leaf_n = normalize(wn + vec3(c0 - c1, 0.25 * (c2 - c3), c2 - c3) * 0.55);
        NORMAL = normalize((VIEW_MATRIX * vec4(leaf_n, 0.0)).xyz);

        ALBEDO = out_col;
        ROUGHNESS = mix(0.78, 0.56, sun_top);
        METALLIC = 0.0;
        SPECULAR = 0.24;
        BACKLIGHT = out_col * out_trans;
    }
}
