shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform vec4 deep_indigo_color : source_color = vec4(0.06, 0.10, 0.155, 1.0);
uniform vec4 sky_reflect_color : source_color = vec4(0.34, 0.50, 0.68, 1.0);
uniform vec4 candle_warm_color : source_color = vec4(0.88, 0.56, 0.22, 1.0);
uniform float candle_strength : hint_range(0.0, 1.5) = 0.24;
uniform float fresnel_power : hint_range(1.0, 6.0) = 3.6;
uniform float fresnel_strength : hint_range(0.0, 1.0) = 0.22;
uniform float fresnel_base : hint_range(0.0, 0.6) = 0.02;
uniform float roughness_val : hint_range(0.02, 0.8) = 0.36;
uniform float emission_cap : hint_range(0.0, 3.5) = 0.12;
uniform float is_lantern_pane : hint_range(0.0, 1.0) = 0.0;
instance uniform float fade_amount : instance_index(0), hint_range(0.0, 1.0) = 0.0;
instance uniform vec3 fade_player_pos : instance_index(1) = vec3(0.0, 0.0, 0.0);

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec3 v_local_pos;

float ign(vec2 frag_xy) {
    return fract(52.9829189 * fract(dot(frag_xy, vec2(0.06711056, 0.00583715))));
}

void vertex() {
    v_local_pos = VERTEX;
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    if (fade_amount > 0.005) {
        float t_dissolve = smoothstep(0.0, 1.0, clamp(fade_amount, 0.0, 1.0)) * 0.75;
        if (ign(FRAGCOORD.xy) < t_dissolve) {
            discard;
        }
    }
    vec3 n_view = normalize(NORMAL);
    vec3 v_dir = normalize(VIEW);
    float ndotv = clamp(dot(n_view, v_dir), 0.0, 1.0);
    float fresnel = pow(1.0 - ndotv, fresnel_power);

    vec3 refl_world = normalize((INV_VIEW_MATRIX * vec4(reflect(-v_dir, n_view), 0.0)).xyz);
    float sky_up = smoothstep(-0.20, 0.62, refl_world.y);

    if (is_lantern_pane >= 0.5) {
        vec3 warm_horizon = vec3(0.92, 0.80, 0.56);
        vec3 crisp_sky = mix(sky_reflect_color.rgb, vec3(0.54, 0.78, 0.96), 0.45);
        vec3 sky_col = mix(warm_horizon, crisp_sky * 1.08, sky_up);

        float warm_zone = smoothstep(-0.15, 0.42, COLOR.r - COLOR.b);
        float flame_core = smoothstep(0.14, 0.86, pow(ndotv, 1.35) * (0.52 + 0.48 * warm_zone));
        float inner_warmth = clamp(0.38 + 0.62 * flame_core, 0.0, 1.0);
        float out_alpha = mix(0.34, 0.68, fresnel * 0.55 + (1.0 - flame_core) * 0.45);

        vec3 slate_depth = mix(deep_indigo_color.rgb, vec3(0.14, 0.24, 0.30), 0.68);
        vec3 warm_gold = mix(candle_warm_color.rgb, vec3(0.94, 0.72, 0.38), 0.45);
        vec3 base_glass = mix(slate_depth, warm_gold, clamp(inner_warmth * candle_strength * 0.85, 0.0, 1.0));
        float refl_fac = clamp(fresnel * fresnel_strength * 0.28, 0.0, 0.90);

        ALBEDO = mix(base_glass, sky_col, refl_fac);
        ALPHA = out_alpha;
        ROUGHNESS = 0.09;
        METALLIC = 0.12;
        SPECULAR = 0.85;
        CLEARCOAT = 0.80;
        CLEARCOAT_ROUGHNESS = 0.06;
        EMISSION = candle_warm_color.rgb * (0.55 + 0.95 * flame_core) * emission_cap;
    } else {
        float pane_u = fract(UV.x);
        float pane_v = fract(UV.y);
        float win_seed = fract(sin(dot(
            floor(v_world_pos.xz * 0.35 + vec2(0.5)) + vec2(floor(v_world_pos.y * 0.42) * 19.3, 0.0),
            vec2(12.9898, 78.233)
        )) * 43758.5453);

        float side_dist = min(pane_u, 1.0 - pane_u);
        float lintel_ao = mix(0.28, 1.0, smoothstep(0.0, 0.28, pane_v));
        float jamb_ao = mix(0.42, 1.0, smoothstep(0.0, 0.15, side_dist));
        float sill_ao = mix(0.62, 1.0, smoothstep(0.0, 0.10, 1.0 - pane_v));
        float frame_ao = lintel_ao * jamb_ao * sill_ao;

        vec2 lead_uv = vec2(pane_u * 2.0, pane_v * 3.0);
        vec2 dia_uv = vec2(lead_uv.x + lead_uv.y, lead_uv.x - lead_uv.y);
        vec2 dia_cell = floor(dia_uv);
        vec2 dia_f = abs(fract(dia_uv) - 0.5);
        float lead_line = smoothstep(0.455, 0.495, max(dia_f.x, dia_f.y));
        float cell_var = fract(sin(dot(dia_cell + floor(v_world_pos.xz * 0.5), vec2(127.1, 311.7))) * 43758.5453);
        float blown_var = 0.97 + 0.055 * cell_var;

        vec3 slate_dark = deep_indigo_color.rgb;
        vec3 slate_mid = min(deep_indigo_color.rgb * vec3(1.38, 1.35, 1.28), vec3(0.088, 0.140, 0.200));
        float interior_grad = smoothstep(0.10, 0.72, pane_v) * (0.65 + 0.35 * sin(pane_u * 3.14159265));
        vec3 slate_depth = mix(slate_dark, slate_mid, interior_grad);

        float curtain_side = smoothstep(0.32, 0.06, side_dist) * smoothstep(0.88, 0.20, pane_v);
        float beam_band = smoothstep(0.14, 0.0, abs(pane_v - (0.36 + 0.12 * win_seed)));
        vec3 interior_timber = vec3(0.095, 0.075, 0.068);
        slate_depth = mix(slate_depth, interior_timber, clamp(curtain_side * 0.28 + beam_band * 0.16, 0.0, 0.34));

        float horiz_center = pow(max(sin(pane_u * 3.14159265), 0.0), 1.4);
        float lower_center = smoothstep(0.24, 0.72, pane_v) * smoothstep(1.0, 0.74, pane_v);
        float win_lit_var = smoothstep(0.18, 0.88, win_seed);
        float inner_warmth = clamp(horiz_center * lower_center * (0.28 + 0.72 * win_lit_var), 0.0, 1.0);

        vec3 warm_gold = mix(candle_warm_color.rgb, vec3(0.86, 0.62, 0.30), 0.40);
        vec3 base_glass = mix(slate_depth, warm_gold, clamp(inner_warmth * candle_strength * 0.55, 0.0, 0.35));
        base_glass *= frame_ao * blown_var * mix(1.0, 0.78, lead_line);

        vec3 muted_sky = mix(vec3(0.46, 0.52, 0.58), sky_reflect_color.rgb, sky_up);
        float win_seed2 = fract(sin(dot(
            floor(v_world_pos.xz * 0.65 + vec2(3.1, -1.7)) + vec2(floor(v_world_pos.y * 0.55) * 31.7, 7.3),
            vec2(39.346, 11.135)
        )) * 24634.6345);
        float slant_u = mix(0.64, 0.96, win_seed2);
        float slant_v = mix(0.46, 0.78, fract(win_seed * 1.73 + 0.19));
        float d_coord = pane_u * slant_u + pane_v * slant_v + (win_seed - 0.5) * 0.44;
        float band_a = smoothstep(0.068, 0.014, abs(d_coord - (0.46 + 0.24 * win_seed2)));
        float band_b = smoothstep(0.032, 0.008, abs(d_coord - (0.68 - 0.18 * win_seed))) * 0.42;
        float win_glint_var = mix(0.30, 0.92, win_seed2);
        float diag_glint = clamp((band_a + band_b) * win_glint_var * (0.72 + 0.28 * cell_var) * (1.0 - lead_line * 0.78) * frame_ao * 0.065, 0.0, 0.070);

        float refl_fac = clamp((fresnel_base + fresnel * fresnel_strength) * frame_ao * (1.0 - lead_line * 0.50) + diag_glint, 0.0, 0.26);
        ALBEDO = mix(base_glass, muted_sky, refl_fac);
        ALPHA = 1.0;
        ROUGHNESS = roughness_val;
        METALLIC = 0.0;
        SPECULAR = 0.32;
        CLEARCOAT = 0.14;
        CLEARCOAT_ROUGHNESS = 0.32;
        EMISSION = warm_gold * (inner_warmth * emission_cap * 0.55) * frame_ao;
    }
}
