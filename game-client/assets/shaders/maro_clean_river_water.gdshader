shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded;

uniform vec4 shallow_jade : source_color = vec4(0.16, 0.72, 0.68, 1.0);
uniform vec4 mid_turquoise : source_color = vec4(0.06, 0.52, 0.76, 1.0);
uniform vec4 deep_teal : source_color = vec4(0.02, 0.26, 0.56, 1.0);
uniform vec4 sky_reflect_tint : source_color = vec4(0.28, 0.68, 0.98, 1.0);
uniform vec4 sun_glint_tint : source_color = vec4(1.00, 0.97, 0.82, 1.0);
uniform vec4 foam_white : source_color = vec4(0.94, 0.98, 0.99, 1.0);

uniform float flow_speed : hint_range(0.1, 3.0) = 0.82;
uniform float deep_depth_m : hint_range(0.8, 6.0) = 2.6;
uniform float foam_depth_m : hint_range(0.08, 1.2) = 0.20;
uniform float sparkle_strength : hint_range(0.0, 1.5) = 0.95;
uniform vec2 flow_dir = vec2(-1.0, 0.0);

uniform vec2 bridge_pier_a = vec2(36.34, 39.0);
uniform vec2 bridge_pier_b = vec2(36.96, 51.0);
uniform float pier_wake_strength : hint_range(0.0, 1.5) = 0.95;
uniform float bridge_shadow_x = 36.65;
uniform float bridge_shadow_half_w : hint_range(1.0, 20.0) = 5.2;
uniform float bridge_shadow_strength : hint_range(0.0, 1.0) = 0.48;

uniform float fountain_ripple_strength : hint_range(0.0, 1.5) = 0.0;
uniform float waterfall_wake_strength : hint_range(0.0, 1.5) = 0.85;
uniform float boat_wake_strength : hint_range(0.0, 1.5) = 0.85;
uniform vec2 waterfall_west_xz = vec2(-56.0, 28.0);
uniform vec2 waterfall_east_xz = vec2(59.5, 28.0);
uniform vec2 boat_a_xz = vec2(-22.0, 29.4);
uniform vec2 boat_b_xz = vec2(20.4, 35.8);
uniform vec2 boat_c_xz = vec2(-4.2, 41.8);
uniform vec2 dock_w_xz = vec2(-16.45, 26.8);
uniform vec2 dock_e_xz = vec2(13.48, 29.2);

uniform vec3 sun_direction = vec3(0.65, 0.56, 0.51);
uniform float time_offset = 0.0;
uniform bool use_manual_time = false;
uniform float manual_time = 0.0;

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform bool use_planar_reflection = false;
uniform sampler2D planar_reflection_tex : source_color, filter_linear, repeat_disable;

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
        p = rot * p * 2.03 + vec2(17.1, 31.7);
        amp *= 0.5;
    }
    return v;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    float t = use_manual_time ? manual_time : (TIME + time_offset);
    vec3 wn = normalize(v_world_normal);
    float cam_dist = length(v_world_pos - CAMERA_POSITION_WORLD);
    float dist_atten = 1.0 - smoothstep(35.0, 155.0, cam_dist) * 0.58;
    vec3 view_dir_w = normalize(CAMERA_POSITION_WORLD - v_world_pos);
    float view_dot = max(dot(wn, view_dir_w), 0.0);
    float fresnel = pow(1.0 - view_dot, 2.8);

    vec2 wp = v_world_pos.xz;
    vec2 fdir = normalize(flow_dir);
    vec2 f_perp_dir = vec2(-fdir.y, fdir.x);
    float f_para = dot(wp, fdir);
    float f_perp = dot(wp, f_perp_dir);

    vec2 f_broad = vec2(f_para * 0.11 - t * flow_speed * 0.18, f_perp * 0.22 + t * 0.02);
    vec2 f_uv1 = vec2(f_para * 0.34 - t * flow_speed * 0.48, f_perp * 0.72);
    vec2 f_uv2 = vec2(f_para * 0.62 - t * flow_speed * 0.36, f_perp * 1.18 + t * 0.06);

    float hb = fbm3(f_broad * 1.10);
    float h0 = hb * 0.42 + (fbm3(f_uv1 * 1.25) * 0.42 + fbm3(f_uv2 * 1.75) * 0.16) * dist_atten;
    float hx = fbm3((f_broad + vec2(0.06, 0.0)) * 1.10) * 0.42
             + (fbm3((f_uv1 + vec2(0.06, 0.0)) * 1.25) * 0.42 + fbm3((f_uv2 + vec2(0.06, 0.0)) * 1.75) * 0.16) * dist_atten;
    float hz = fbm3((f_broad + vec2(0.0, 0.06)) * 1.10) * 0.42
             + (fbm3((f_uv1 + vec2(0.0, 0.06)) * 1.25) * 0.42 + fbm3((f_uv2 + vec2(0.0, 0.06)) * 1.75) * 0.16) * dist_atten;

    float normal_amp = mix(0.55, 1.20, dist_atten);
    vec3 wave_n = normalize(wn + vec3((h0 - hx) * normal_amp, 0.0, (h0 - hz) * normal_amp));

    float raw_depth = texture(depth_tex, SCREEN_UV).x;
    float water_depth = 2.4;
    if (raw_depth > 0.00001) {
        vec4 upos = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw_depth, 1.0);
        vec3 bg_view = upos.xyz / upos.w;
        vec3 bg_world = (INV_VIEW_MATRIX * vec4(bg_view, 1.0)).xyz;
        water_depth = clamp(v_world_pos.y - bg_world.y, 0.0, 8.0);
    }
    float dist_ext = smoothstep(238.0, 241.0, abs(v_world_pos.x));
    if (dist_ext > 0.01 && raw_depth <= 0.00001) {
        water_depth = max(water_depth, 2.4);
    }

    float flow_swirl = fbm3(wp * 0.065 + fdir * (t * 0.14));
    float channel_eddy = fbm3(vec2(f_para * 0.045 - t * flow_speed * 0.09, f_perp * 0.14 + (flow_swirl - 0.5) * 0.9));
    float ramp_depth = max(deep_depth_m, 1.5);
    float depth_j = max(water_depth + (flow_swirl - 0.5) * 0.28 + (channel_eddy - 0.5) * 0.26, 0.0);
    float aqua_to_turq = smoothstep(0.05, 0.62, depth_j);
    float turq_to_deep = smoothstep(0.46, ramp_depth * 0.84, depth_j);

    vec3 aqua_shore = mix(vec3(0.18, 0.74, 0.68), shallow_jade.rgb * vec3(1.24, 1.44, 1.32), 0.36);
    vec3 turq_mid = mix(vec3(0.032, 0.33, 0.48), mid_turquoise.rgb * vec3(0.92, 1.18, 0.96), 0.35);
    vec3 sapphire_deep = mix(vec3(0.010, 0.105, 0.215), deep_teal.rgb * vec3(0.72, 1.24, 0.78), 0.32);

    vec3 water_col = mix(aqua_shore, turq_mid, aqua_to_turq);
    water_col = mix(water_col, sapphire_deep, turq_to_deep);
    water_col = mix(water_col, turq_mid * vec3(0.90, 1.06, 1.02), smoothstep(0.54, 0.82, channel_eddy) * 0.16 * turq_to_deep);

    float shallow_caust = (1.0 - smoothstep(0.04, 1.95, water_depth)) * mix(0.45, 1.0, dist_atten);
    float c1 = fbm3(wp * 0.76 + fdir * (t * 0.28) + vec2(h0 * 0.55));
    float c2 = fbm3(wp * 1.12 - fdir * (t * 0.22) + vec2(-h0 * 0.48));
    float caust_web = pow(clamp(1.0 - abs(c1 - c2) * 2.2, 0.0, 1.0), 1.6);

    vec3 sun_world = normalize(sun_direction);
    vec2 b_vec = bridge_pier_b - bridge_pier_a;
    float b_len = max(length(b_vec), 0.001);
    vec2 b_dir = b_vec / b_len;
    vec2 b_perp_dir = vec2(-b_dir.y, b_dir.x);
    vec2 b_mid = 0.5 * (bridge_pier_a + bridge_pier_b) - sun_world.xz * 1.35;
    vec2 b_rel = wp - b_mid;
    float b_along = abs(dot(b_rel, b_dir));
    float b_across = abs(dot(b_rel, b_perp_dir));
    float b_half_span = b_len * 0.5 + 6.5;
    float b_half_w = max(bridge_shadow_half_w * 0.88, 2.8);
    float bridge_span_mask = 1.0 - smoothstep(b_half_span - 2.4, b_half_span + 1.8, b_along);
    float bridge_width_mask = 1.0 - smoothstep(b_half_w * 0.55, b_half_w * 1.25, b_across);
    float bridge_band = bridge_span_mask * bridge_width_mask;
    float eff_bridge_shd = clamp(bridge_band * bridge_shadow_strength, 0.0, 0.85);

    water_col += vec3(0.18, 0.52, 0.48) * caust_web * shallow_caust * 0.38 * (1.0 - eff_bridge_shd * 0.85);

    float crest = smoothstep(0.56, 0.80, h0) * (1.0 - smoothstep(0.86, 0.97, h0));
    float current_ribbon = smoothstep(0.58, 0.82, fbm3(vec2(f_para * 0.16 - t * 0.24, f_perp * 1.05 + (flow_swirl - 0.5) * 1.4)));
    float aerial_ribbon = smoothstep(0.60, 0.84, fbm3(vec2(f_para * 0.08 - t * 0.14, f_perp * 0.42 + (channel_eddy - 0.5) * 1.2)));
    float ribbon_depth_damp = 1.0 - turq_to_deep * 0.42;
    water_col = mix(
        water_col,
        vec3(0.15, 0.58, 0.64),
        (crest * 0.16 + current_ribbon * 0.12 * dist_atten + aerial_ribbon * 0.09) * ribbon_depth_damp * (1.0 - eff_bridge_shd * 0.7)
    );

    float eff_foam_depth = clamp(foam_depth_m * 1.85, 0.22, 0.48);
    float foam_macro = fbm3(wp * 0.26 + fdir * (-t * 0.12) + vec2(3.1, -1.9));
    float foam_mid = fbm3(vec2(f_para * 0.82 - t * 0.48, f_perp * 1.24) + vec2(foam_macro * 1.6, t * 0.06));
    float foam_fine = value_noise(wp * 3.6 - fdir * (t * 0.65));
    float pebble_break = value_noise(wp * 4.8 + vec2(foam_macro * 2.1, -t * 0.18));
    float shore_patch_mask = smoothstep(0.24, 0.64, foam_macro * 0.52 + foam_mid * 0.30 + pebble_break * 0.18);
    float shore_pulse = 0.88 + 0.12 * sin(t * 2.2 + f_para * 0.40);
    float noisy_depth_limit = eff_foam_depth * (0.48 + 1.28 * shore_patch_mask) * shore_pulse;
    float shore_edge_soft = smoothstep(0.008, 0.042, water_depth);
    float shore_band = shore_edge_soft * (1.0 - smoothstep(0.032, max(noisy_depth_limit, 0.08), water_depth)) * shore_patch_mask;
    float shore_lace = smoothstep(0.24, 0.62, foam_mid * 0.46 + foam_fine * 0.34 + pebble_break * 0.20);
    float shore_rim = shore_edge_soft * (1.0 - smoothstep(0.025, 0.16, water_depth)) * smoothstep(0.28, 0.58, foam_macro * 0.55 + foam_mid * 0.45);
    float shore_foam = clamp(max(shore_band * shore_lace * 1.48, shore_rim * 0.96), 0.0, 0.94);

    vec2 wake_a = (wp - (bridge_pier_a + fdir * 2.0)) * vec2(0.28, 0.92);
    vec2 wake_b = (wp - (bridge_pier_b + fdir * 2.0)) * vec2(0.28, 0.92);
    vec2 dw_p = (wp - (dock_w_xz + fdir * 0.9)) * vec2(0.48, 0.68);
    vec2 de_p = (wp - (dock_e_xz + fdir * 0.9)) * vec2(0.48, 0.68);
    float pier_dist = min(min(length(wake_a), length(wake_b)), min(length(dw_p), length(de_p)) * 1.15);
    float wake_noise = fbm3(vec2(f_para * 0.85 - t * 0.72, f_perp * 1.65));
    float pier_foam = (1.0 - smoothstep(0.55, 3.2, pier_dist + (wake_noise - 0.5) * 1.6)) * smoothstep(0.44, 0.78, wake_noise) * pier_wake_strength * 0.64;

    float plunge_foam = 0.0;
    if (waterfall_wake_strength > 0.001) {
        vec2 rw = wp - waterfall_west_xz;
        vec2 re = wp - waterfall_east_xz;
        float dw = length(rw);
        float de = length(re);
        float d_wf = min(dw, de);
        vec2 r_near = dw < de ? rw : re;
        float wf_para = dot(r_near, fdir);
        float wf_perp = abs(dot(r_near, f_perp_dir));
        float turb = fbm3(wp * 0.46 + fdir * (-t * 0.58) + vec2(0.0, -t * 0.24));
        float mist_detail = value_noise(wp * 2.2 - fdir * (t * 0.95));
        float boil_core = (1.0 - smoothstep(1.8, 7.2, d_wf + (turb - 0.5) * 2.4)) * smoothstep(0.16, 0.54, turb * 0.72 + mist_detail * 0.28);
        float ring_wave = 0.5 + 0.5 * sin(d_wf * 1.85 - t * 3.4 + turb * 3.8);
        float mist_rings = (1.0 - smoothstep(2.6, 16.5, d_wf + (turb - 0.5) * 3.6)) * smoothstep(0.42, 0.82, ring_wave * 0.58 + turb * 0.42);
        float plunge_spread = (1.0 - smoothstep(3.0, 17.5, d_wf + (turb - 0.5) * 4.2)) * smoothstep(0.24, 0.64, turb * 0.65 + foam_mid * 0.35);
        float tail_mask = smoothstep(-2.0, 2.5, wf_para) * (1.0 - smoothstep(5.0, 22.0, wf_para)) * (1.0 - smoothstep(2.6, 8.4, wf_perp + (turb - 0.5) * 2.6));
        float tail_foam = tail_mask * smoothstep(0.32, 0.70, turb * 0.60 + foam_mid * 0.40) * 0.82;
        plunge_foam = clamp(max(max(boil_core * 1.25, max(plunge_spread * 1.06, mist_rings * 0.92)), tail_foam) * waterfall_wake_strength, 0.0, 0.98);
    }

    float boat_foam = 0.0;
    if (boat_wake_strength > 0.001) {
        float db = min(
            min(length((wp - (boat_a_xz + fdir * 0.8)) * vec2(0.42, 1.35)), length((wp - (boat_b_xz + fdir * 0.8)) * vec2(0.42, 1.35))),
            length((wp - (boat_c_xz + fdir * 0.8)) * vec2(0.42, 1.35))
        );
        boat_foam = (1.0 - smoothstep(0.55, 2.35, db + (wake_noise - 0.5) * 1.1)) * smoothstep(0.48, 0.80, wake_noise) * boat_wake_strength * 0.46;
    }

    float foam = clamp(max(max(shore_foam, pier_foam), max(plunge_foam, boat_foam)) + fountain_ripple_strength * 0.0, 0.0, 0.96);

    vec3 refl_w = reflect(-view_dir_w, wave_n);
    float refl_elev = clamp(refl_w.y, 0.0, 1.0);
    float cloud_f = fbm3(refl_w.xz / max(refl_w.y + 0.32, 0.16) * 1.40 + vec2(t * 0.022, 0.0));
    vec3 sky_horizon_col = vec3(0.24, 0.58, 0.78);
    vec3 sky_grad = mix(sky_horizon_col, sky_reflect_tint.rgb * vec3(0.88, 0.96, 0.94), smoothstep(0.04, 0.58, refl_elev));
    vec3 sky_col = mix(sky_grad, vec3(0.95, 0.97, 0.99), smoothstep(0.60, 0.78, cloud_f) * 0.30);

    if (use_planar_reflection) {
        vec2 ripple_off = vec2((h0 - hx) * 0.030, (h0 - hz) * 0.042) * dist_atten;
        vec2 refl_uv = clamp(vec2(SCREEN_UV.x, 1.0 - SCREEN_UV.y) + ripple_off, vec2(0.006), vec2(0.994));
        vec3 planar_col = texture(planar_reflection_tex, refl_uv).rgb;
        vec3 tinted_planar = mix(planar_col, planar_col * vec3(0.76, 0.94, 1.02), 0.34);
        sky_col = mix(sky_col, tinted_planar, 0.84);
    }

    float shallow_refl_damp = mix(0.28, 0.92, smoothstep(0.15, 1.45, water_depth));
    float fresnel_mix = clamp(fresnel * 0.36 + 0.05, 0.05, 0.36) * shallow_refl_damp * (1.0 - foam * 0.90) * (1.0 - eff_bridge_shd * 0.55);
    water_col = mix(water_col, sky_col, fresnel_mix);

    vec3 bridge_shd_col = mix(water_col * vec3(0.28, 0.48, 0.62), vec3(0.015, 0.12, 0.24), 0.42);
    water_col = mix(water_col, bridge_shd_col, eff_bridge_shd);

    float sun_spec_broad = pow(max(dot(refl_w, sun_world), 0.0), 32.0);
    float sun_spec_sharp = pow(max(dot(refl_w, sun_world), 0.0), 150.0);
    float spark_a = fbm3(wp * 1.18 + fdir * (t * 0.54) + vec2(0.0, -t * 0.20));
    float spark_b = fbm3(wp * 2.05 + fdir * (t * 0.38) + vec2(0.0, t * 0.28));
    float spark_mask = smoothstep(0.52, 0.76, spark_a * 0.55 + spark_b * 0.45) * smoothstep(0.46, 0.72, h0);
    float spark_pin = pow(spark_mask, 1.8) * smoothstep(0.56, 0.84, value_noise(wp * 3.8 + fdir * (-t * 0.85)));
    float sun_glint = clamp((sun_spec_broad * 0.24 + sun_spec_sharp * 1.55 + (spark_mask * 0.22 + spark_pin * 0.42) * dist_atten) * sparkle_strength * (1.0 - foam) * (1.0 - eff_bridge_shd), 0.0, 0.56);

    float far_haze = smoothstep(160.0, 360.0, cam_dist) * 0.18;
    vec3 shaded_foam = mix(foam_white.rgb * 0.98, foam_white.rgb * vec3(0.56, 0.70, 0.82), eff_bridge_shd * 0.75);
    vec3 final_col = mix(water_col, shaded_foam, foam) + sun_glint_tint.rgb * sun_glint;
    final_col = mix(final_col, vec3(0.44, 0.72, 0.88), far_haze);
    final_col = min(final_col, vec3(0.95, 0.97, 0.98));

    ALBEDO = final_col;
    float edge_feather = smoothstep(0.01, 0.26, water_depth);
    float depth_alpha = mix(0.22, 0.92, smoothstep(0.06, 2.20, water_depth));
    float shallow_fresnel = fresnel * 0.42 * smoothstep(0.05, 0.65, water_depth);
    float base_alpha = max(depth_alpha, max(shallow_fresnel, max(foam * 0.88, eff_bridge_shd * 0.82)));
    ALPHA = clamp(edge_feather * mix(base_alpha, 0.98, dist_ext), 0.0, 0.98);
}
