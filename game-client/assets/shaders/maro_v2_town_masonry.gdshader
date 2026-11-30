shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell v2 M4 (R3) — Warm Plaster Variation, Layered Roof Tiles, Timber, Gold & Non-Overexposed Amber Lanterns
// World-space procedural (zero UV dependency):
//   0 = CreamStucco       (per-building warm cream/sandstone plaster + plinth & eave cavity AO)
//   1 = WarmPlaster       (per-building warm terracotta-apricot plaster + stucco trowel grain)
//   2 = TerracottaRoof    (Mediterranean clay barrel-tile courses with rich tile-to-tile tone breaks)
//   3 = SlateBlueRoof     (signature Maro Bell weathered coastal slate-blue shingle courses with painterly tile breakup)
//   4 = CharcoalSlate     (weathered grey-blue & warm ochre slate roof shingles tinted via base_color)
//   5 = BannerRoyalBlue   (royal sapphire woven banners + breeze ripple)
//   6 = TimberWood        (rich warm oak / walnut grain for X-railings, stalls, beams & doors)
//   7 = MarketAwning      (woven market stall canvas with sunlit stripes & cloth translucency)
//   8 = GoldAndBronze     (burnished antique gold filigree & hammered bronze bell highlights)
//   9 = LanternAndForge   (warm amber-orange lantern glow without overexposing to white + flickering forge)
//  10 = WindowGlass       (deep sunlit architectural window glazing with cool-indigo depth & warm interior hint)

uniform int surface_mode : hint_range(0, 10) = 0;
uniform vec4 base_color : source_color = vec4(0.88, 0.80, 0.66, 1.0);
uniform float base_roughness : hint_range(0.05, 1.0) = 0.72;
uniform float base_metallic : hint_range(0.0, 1.0) = 0.0;
uniform float blue_slate_chroma : hint_range(0.4, 1.4) = 1.0;
uniform bool is_forge_ember = false;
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
        p = rot * p * 2.04 + vec2(11.7, 23.3);
        amp *= 0.5;
    }
    return v;
}

void vertex() {
    float t = TIME + time_offset;
    vec3 wv = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    if (surface_mode == 5) {
        float sway = sin(t * 2.1 + wv.x * 0.7 + wv.z * 0.6 + wv.y * 0.8) * 0.035;
        VERTEX.x += sway;
        VERTEX.z += cos(t * 1.7 + wv.y * 0.9) * 0.025;
    }
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    float t = TIME + time_offset;
    vec3 wn = normalize(v_world_normal);
    vec3 n_abs = abs(wn);
    vec2 wall_uv = n_abs.y > 0.78 ? v_world_pos.xz : (n_abs.x > n_abs.z ? v_world_pos.zy : v_world_pos.xy);
    float fresnel = pow(1.0 - max(dot(NORMAL, VIEW), 0.0), 3.4);

    float macro_n = fbm3(v_world_pos.xz * 0.20 + vec2(v_world_pos.y * 0.18));
    float fine_n = value_noise(wall_uv * 6.5);
    // Coarse per-building spatial hue seed (~9 m blocks)
    float bldg_var = value_noise(v_world_pos.xz * 0.11 + vec2(7.3, -4.1));

    vec3 out_albedo = base_color.rgb;
    float out_rough = base_roughness;
    float out_metal = base_metallic;
    float out_spec = 0.42;
    float out_clearcoat = 0.0;
    float out_cc_rough = 0.08;
    float out_ao = 1.0;
    vec3 out_emission = vec3(0.0);
    vec3 out_backlight = vec3(0.0);

    if (surface_mode == 0 || surface_mode == 1) {
        // 0: Warm Sunlit Cream/Ivory/Sandstone Stucco, 1: Honey-Ochre/Apricot Plaster
        float trowel = fbm3(wall_uv * 1.35);
        float patch_var = fbm3(wall_uv * 0.42 + vec2(3.7, -8.2));
        float grit = value_noise(wall_uv * 11.0);
        float up_lit = smoothstep(-0.30, 0.72, wn.y);

        vec3 tone_a = (surface_mode == 0) ? vec3(0.95, 0.89, 0.76) : vec3(0.89, 0.65, 0.40);
        vec3 tone_b = (surface_mode == 0) ? vec3(0.79, 0.70, 0.56) : vec3(0.66, 0.42, 0.26);
        vec3 plaster = mix(base_color.rgb, mix(tone_a, tone_b, bldg_var), (surface_mode == 0) ? 0.62 : 0.76);
        plaster *= mix(0.82, 1.13, trowel * 0.45 + patch_var * 0.35 + grit * 0.20);
        // Stronger stone contact weathering / foundation & eave darkening
        float plinth_band = smoothstep(0.0, 1.6, mod(v_world_pos.y, 5.5));
        plaster *= mix(0.72, 1.0, (1.0 - plinth_band) * 0.44);
        plaster *= mix(vec3(0.76, 0.79, 0.90), vec3(1.04, 0.99, 0.91), up_lit * 0.7 + 0.3);

        out_albedo = plaster;
        out_rough = mix(0.88, 0.66, trowel * 0.6 + bldg_var * 0.4);
        out_spec = 0.22;
        out_ao = mix(0.56, 1.0, up_lit * 0.72 + 0.28);
    } else if (surface_mode == 2 || surface_mode == 3 || surface_mode == 4) {
        // 2: Terracotta Barrel Tiles, 3: Deep Cobalt-Sapphire Shingles, 4: Charcoal Slate
        vec2 slope_uv = n_abs.x > n_abs.z ? vec2(v_world_pos.z, v_world_pos.y) : vec2(v_world_pos.x, v_world_pos.y);
        float course_y = slope_uv.y * 2.8;
        float row = floor(course_y);
        float tile_x = slope_uv.x * 2.6 + mod(row, 2.0) * 0.5;
        float tile_id = hash21(vec2(floor(tile_x), row));

        float lap_shadow = smoothstep(0.0, 0.34, fract(course_y));
        float barrel_wave = (surface_mode == 2) ? (0.5 + 0.5 * sin(tile_x * 6.28318)) : smoothstep(0.06, 0.22, min(fract(tile_x), 1.0 - fract(tile_x)));

        vec3 roof_col = base_color.rgb;
        if (surface_mode == 2) {
            vec3 terra_deep = vec3(0.36, 0.10, 0.05);
            vec3 terra_sun = vec3(0.72, 0.25, 0.11);
            vec3 terra_ochre = vec3(0.66, 0.33, 0.14);
            roof_col = mix(terra_deep, mix(terra_sun, terra_ochre, bldg_var), clamp(tile_id * 0.76 + macro_n * 0.24, 0.0, 1.0));
            roof_col *= mix(0.70, 1.15, lap_shadow * 0.58 + barrel_wave * 0.42);
            out_rough = max(base_roughness, mix(0.86, 0.74, barrel_wave));
            out_spec = 0.22;
            out_clearcoat = 0.0;
            out_cc_rough = 0.50;
        } else if (surface_mode == 3) {
            // Vivid royal-cobalt Sanctuary crown vs softer coastal weathered slate on ambient houses
            vec3 blue_deep = vec3(0.05, 0.13, 0.34);
            vec3 blue_mid = vec3(0.11, 0.27, 0.58);
            vec3 blue_weathered = vec3(0.18, 0.36, 0.64);
            vec3 c_raw = mix(blue_deep, mix(blue_mid, blue_weathered, bldg_var), clamp(tile_id * 0.72 + macro_n * 0.28, 0.0, 1.0));
            float luma_r = dot(c_raw, vec3(0.299, 0.587, 0.114));
            roof_col = mix(vec3(luma_r), c_raw, blue_slate_chroma) * mix(0.84, 1.08, clamp(blue_slate_chroma, 0.75, 1.15));
            roof_col *= mix(0.68, 1.16, lap_shadow * 0.64 + barrel_wave * 0.36);
            roof_col = mix(roof_col, vec3(0.42, 0.58, 0.80), fresnel * 0.10);
            out_rough = mix(0.54, 0.34, barrel_wave);
            out_spec = 0.48;
            out_clearcoat = 0.22;
            out_cc_rough = 0.20;
        } else {
            // 4: Weathered Grey-Blue Slate or Warm Ochre-Clay Shingles driven by base_color
            vec3 warm_moss = base_color.rgb * vec3(0.92, 1.02, 0.88);
            vec3 slate_mix = mix(base_color.rgb * 0.78, mix(base_color.rgb * 1.14, warm_moss, bldg_var * 0.6), clamp(tile_id * 0.74 + macro_n * 0.26, 0.0, 1.0));
            roof_col = slate_mix * mix(0.74, 1.16, lap_shadow * 0.60 + barrel_wave * 0.40);
            out_rough = mix(0.64, 0.44, barrel_wave);
            out_spec = 0.42;
            out_clearcoat = 0.14;
            out_cc_rough = 0.24;
        }

        vec3 n_pert = normalize(wn + vec3((barrel_wave - 0.5) * 0.32, (lap_shadow - 0.5) * 0.46, 0.0));
        NORMAL = normalize((VIEW_MATRIX * vec4(n_pert, 0.0)).xyz);
        out_albedo = roof_col;
        out_ao = mix(0.66, 1.0, lap_shadow);
    } else if (surface_mode == 5) {
        // 5: Royal Blue Woven Banners
        float weave = sin(wall_uv.x * 26.0) * sin(wall_uv.y * 26.0) * 0.04;
        vec3 banner = mix(vec3(0.07, 0.20, 0.58), vec3(0.14, 0.34, 0.78), macro_n * 0.6 + 0.2) * (0.95 + weave);
        out_albedo = banner;
        out_rough = 0.64;
        out_spec = 0.32;
        out_backlight = banner * 0.22;
    } else if (surface_mode == 6) {
        // 6: Warm Oak Timber, Dark Beams & Arched Doors
        float streak = fbm3(vec2(wall_uv.x * 2.2, wall_uv.y * 12.0) + macro_n * 1.4);
        float ring = 0.5 + 0.5 * sin(wall_uv.x * 8.0 + streak * 5.0);
        out_albedo = base_color.rgb * mix(0.76, 1.24, streak * 0.65 + ring * 0.35);
        out_rough = mix(0.76, 0.50, streak);
        out_spec = 0.40;
    } else if (surface_mode == 7) {
        // 7: Woven Market Stall Awnings
        float weave = sin(wall_uv.x * 26.0) * sin(wall_uv.y * 26.0) * 0.035;
        float stripe = smoothstep(0.45, 0.55, 0.5 + 0.5 * sin((v_world_pos.x + v_world_pos.z) * 4.2));
        vec3 cloth = base_color.rgb * mix(0.92, 1.16, stripe * 0.50 + macro_n * 0.50) * (1.0 + weave);
        out_albedo = cloth;
        out_rough = 0.72;
        out_spec = 0.22;
        out_backlight = cloth * 0.34;
    } else if (surface_mode == 8) {
        // 8: Burnished Gold Trim & Hammered Bronze Bell
        float polish = fbm3(wall_uv * 4.5);
        out_albedo = base_color.rgb * mix(0.96, 1.24, polish * 0.6 + fine_n * 0.4);
        out_rough = mix(0.24, 0.12, polish);
        out_metal = max(base_metallic, 0.88);
        out_spec = 0.96;
        out_clearcoat = 0.54;
        out_cc_rough = 0.08;
        out_emission = base_color.rgb * (0.04 * (1.0 - out_rough));
    } else if (surface_mode == 9) {
        // 9: Rich Warm Amber Lantern / Glow (never clipped to stark white!) & Forge Embers
        if (is_forge_ember) {
            float flicker = 0.92 + 0.08 * sin(t * 5.2 + v_world_pos.x * 2.0);
            vec3 fire = mix(vec3(0.76, 0.16, 0.02), vec3(0.98, 0.50, 0.10), smoothstep(0.25, 0.85, macro_n));
            out_albedo = fire;
            out_rough = 0.28;
            out_emission = fire * (1.35 * flicker);
        } else {
            vec3 lantern = mix(vec3(0.95, 0.48, 0.10), vec3(0.98, 0.68, 0.22), smoothstep(0.20, 0.80, macro_n));
            out_albedo = lantern;
            out_rough = 0.24;
            out_emission = lantern * 0.92;
        }
    } else {
        // 10: Recessed Sunlit Window Glass (deep slate-navy glazing + crisp sky highlight + warm candle hint)
        float pane_grad = fract(v_world_pos.y * 0.72);
        vec3 deep_glass = vec3(0.03, 0.06, 0.14);
        vec3 sky_sheen = vec3(0.28, 0.46, 0.66);
        vec3 warm_hearth = vec3(0.64, 0.38, 0.14);
        float warmth = smoothstep(0.28, 0.74, bldg_var) * (1.0 - smoothstep(0.12, 0.72, pane_grad));
        vec3 glass_col = mix(deep_glass, sky_sheen, fresnel * 0.78 + macro_n * 0.18);
        glass_col = mix(glass_col, warm_hearth, warmth * 0.68);
        out_albedo = glass_col;
        out_rough = 0.08;
        out_metal = 0.20;
        out_spec = 0.94;
        out_clearcoat = 0.88;
        out_cc_rough = 0.04;
        out_emission = warm_hearth * (warmth * 0.38);
    }

    ALBEDO = out_albedo;
    ROUGHNESS = out_rough;
    METALLIC = out_metal;
    SPECULAR = out_spec;
    CLEARCOAT = out_clearcoat;
    CLEARCOAT_ROUGHNESS = out_cc_rough;
    AO = out_ao;
    AO_LIGHT_AFFECT = 0.36;
    EMISSION = out_emission;
    BACKLIGHT = out_backlight;
}
