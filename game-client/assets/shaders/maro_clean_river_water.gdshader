shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded;

// Maro Bell Clean Town — Crystalline Anime Stylized Turquoise-Cerulean River Shader (ref_05 / ref_10!)
// Unshaded anime surface so reflections, depth clarity, shallow jade glow, sparkling diamond sun glints,
// warm town/bridge shimmer, and lacy shoreline/pier/plunge foam stay vibrant & NEVER wash out grey!

uniform vec4 shallow_jade : source_color = vec4(0.14, 0.74, 0.72, 1.0);
uniform vec4 mid_turquoise : source_color = vec4(0.05, 0.56, 0.80, 1.0);
uniform vec4 deep_teal : source_color = vec4(0.02, 0.32, 0.64, 1.0);
uniform vec4 sky_reflect_tint : source_color = vec4(0.24, 0.66, 0.98, 1.0);
uniform vec4 sun_glint_tint : source_color = vec4(1.00, 0.96, 0.78, 1.0);
uniform vec4 foam_white : source_color = vec4(0.92, 0.97, 0.98, 1.0);

uniform float flow_speed : hint_range(0.1, 3.0) = 0.82;
uniform float deep_depth_m : hint_range(0.8, 6.0) = 2.6;
uniform float foam_depth_m : hint_range(0.08, 1.2) = 0.28;
uniform float sparkle_strength : hint_range(0.0, 1.5) = 0.95;
uniform vec2 flow_dir = vec2(-1.0, 0.0);

uniform vec2 bridge_pier_a = vec2(36.34, 39.0);
uniform vec2 bridge_pier_b = vec2(36.96, 51.0);
uniform float pier_wake_strength : hint_range(0.0, 1.5) = 0.95;
uniform float bridge_shadow_x = 36.65;
uniform float bridge_shadow_half_w : hint_range(1.0, 20.0) = 5.2;
uniform float bridge_shadow_strength : hint_range(0.0, 1.0) = 0.24;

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
    float fresnel = pow(1.0 - view_dot, 2.5);

    vec2 wp = v_world_pos.xz;
    vec2 fdir = normalize(flow_dir);
    vec2 f_perp_dir = vec2(-fdir.y, fdir.x);
    float f_para = dot(wp, fdir);
    float f_perp = dot(wp, f_perp_dir);

    // Three-scale painterly anime river swells + crisp directional ripples
    vec2 f_broad = vec2(f_para * 0.13 - t * flow_speed * 0.20, f_perp * 0.28 + t * 0.02);
    vec2 f_uv1 = vec2(f_para * 0.42 - t * flow_speed * 0.58, f_perp * 0.92);
    vec2 f_uv2 = vec2(f_para * 0.68 - t * flow_speed * 0.42, f_perp * 1.45 + t * 0.07);

    float hb = fbm3(f_broad * 1.15);
    float h0 = hb * 0.30 + (fbm3(f_uv1 * 1.50) * 0.42 + fbm3(f_uv2 * 2.10) * 0.28) * dist_atten;
    float hx = fbm3((f_broad + vec2(0.06, 0.0)) * 1.15) * 0.30
             + (fbm3((f_uv1 + vec2(0.06, 0.0)) * 1.50) * 0.42 + fbm3((f_uv2 + vec2(0.06, 0.0)) * 2.10) * 0.28) * dist_atten;
    float hz = fbm3((f_broad + vec2(0.0, 0.06)) * 1.15) * 0.30
             + (fbm3((f_uv1 + vec2(0.0, 0.06)) * 1.50) * 0.42 + fbm3((f_uv2 + vec2(0.0, 0.06)) * 2.10) * 0.28) * dist_atten;

    float normal_amp = mix(1.05, 2.25, dist_atten);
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

    float flow_swirl = fbm3(wp * 0.075 + fdir * (t * 0.16));
    float shallow_t = smoothstep(0.16, deep_depth_m * 0.55, water_depth + (flow_swirl - 0.5) * 0.40);
    float deep_t = smoothstep(deep_depth_m * 0.45, deep_depth_m * 1.12, water_depth + (flow_swirl - 0.5) * 0.44);

    // Vibrant sunlit crystalline emerald-jade shallows -> turquoise mid -> rich cobalt-cerulean deep
    vec3 rim_jade = mix(vec3(0.24, 0.86, 0.80), shallow_jade.rgb, smoothstep(0.05, 0.70, water_depth));
    vec3 water_col = mix(rim_jade, mid_turquoise.rgb, shallow_t);
    water_col = mix(water_col, deep_teal.rgb, deep_t);

    // Sunlit underwater caustic lattice in shallows (< 2.2m)
    float shallow_caust = (1.0 - smoothstep(0.08, 2.20, water_depth)) * dist_atten;
    float c1 = fbm3(wp * 0.95 + fdir * (t * 0.36) + vec2(h0 * 0.9));
    float c2 = fbm3(wp * 1.42 - fdir * (t * 0.28) + vec2(-h0 * 0.7));
    float caust_web = smoothstep(0.50, 0.82, 1.0 - abs(c1 - c2) * 2.9);
    water_col += vec3(0.22, 0.44, 0.42) * caust_web * shallow_caust * 0.58;

    // Broken painterly current ribbons (crisp anime horizontal water strokes!)
    float crest = smoothstep(0.50, 0.76, h0) * (1.0 - smoothstep(0.84, 0.96, h0));
    float current_ribbon = smoothstep(0.54, 0.80, fbm3(vec2(f_para * 0.22 - t * 0.28, f_perp * 1.55)));
    water_col = mix(water_col, vec3(0.38, 0.88, 0.95), crest * 0.32 + current_ribbon * 0.20 * dist_atten);

    // Lacy shoreline foam + crisp seawall waterline froth (softens quay-wall-to-river contact line!)
    float foam_n = fbm3(vec2(f_para * 0.72 - t * 0.52, f_perp * 1.15) + vec2(0.0, t * 0.08));
    float shore_band = 1.0 - smoothstep(0.02, foam_depth_m * 1.35 + (foam_n - 0.5) * 0.30, water_depth);
    float shore_wave = 0.5 + 0.5 * sin(water_depth * 14.0 - t * 2.5 + foam_n * 4.2);
    float shore_lace = smoothstep(0.32, 0.72, foam_n * 0.62 + shore_wave * 0.28 + shore_band * 0.46);
    float shore_foam = clamp(shore_band * shore_lace * 1.45, 0.0, 0.92);
    // Extra gentle lapping froth directly hugging quay stone seawall (z ~ 22..24m)
    float wall_hug = (1.0 - smoothstep(22.0, 24.4, wp.y)) * smoothstep(-44.0, -34.0, wp.x) * (1.0 - smoothstep(24.0, 34.0, wp.x));
    float wall_foam = wall_hug * smoothstep(0.34, 0.72, foam_n * 0.7 + shore_wave * 0.3) * 0.78;
    shore_foam = max(shore_foam, wall_foam);

    // Organic downstream current wakes behind bridge piers & dock pilings (ZERO circular bullseye rings!)
    vec2 wake_a = (wp - (bridge_pier_a + fdir * 2.2)) * vec2(0.26, 0.92);
    vec2 wake_b = (wp - (bridge_pier_b + fdir * 2.2)) * vec2(0.26, 0.92);
    vec2 dw_p = (wp - (dock_w_xz + fdir * 0.9)) * vec2(0.48, 0.68);
    vec2 de_p = (wp - (dock_e_xz + fdir * 0.9)) * vec2(0.48, 0.68);
    float pier_dist = min(min(length(wake_a), length(wake_b)), min(length(dw_p), length(de_p)) * 1.15);
    float wake_noise = fbm3(vec2(f_para * 0.85 - t * 0.72, f_perp * 1.65));
    float pier_foam = (1.0 - smoothstep(0.6, 3.6, pier_dist + (wake_noise - 0.5) * 1.8)) * smoothstep(0.44, 0.80, wake_noise) * pier_wake_strength * 0.62;

    float plunge_foam = 0.0;
    if (waterfall_wake_strength > 0.001) {
        float dw = length(wp - waterfall_west_xz);
        float de = length(wp - waterfall_east_xz);
        float turb = fbm3(wp * 0.52 + vec2(t * 0.30, -t * 0.50));
        plunge_foam = (1.0 - smoothstep(2.4, 14.0, min(dw, de) + (turb - 0.5) * 3.8)) * smoothstep(0.30, 0.72, turb) * waterfall_wake_strength * 1.05;
    }

    float boat_foam = 0.0;
    if (boat_wake_strength > 0.001) {
        // Subtle hull-hugging directional ripple streaks (NO artificial concentric target rings!)
        float db = min(
            min(length((wp - (boat_a_xz + fdir * 0.8)) * vec2(0.42, 1.35)), length((wp - (boat_b_xz + fdir * 0.8)) * vec2(0.42, 1.35))),
            length((wp - (boat_c_xz + fdir * 0.8)) * vec2(0.42, 1.35))
        );
        boat_foam = (1.0 - smoothstep(0.55, 2.35, db + (wake_noise - 0.5) * 1.1)) * smoothstep(0.50, 0.82, wake_noise) * boat_wake_strength * 0.44;
    }

    float foam = clamp(max(max(shore_foam * 0.92, pier_foam), max(plunge_foam, boat_foam)) + fountain_ripple_strength * 0.0, 0.0, 0.88);

    // Rich shimmering anime sky + cumulus cloud + warm golden town/bridge reflections!
    vec3 refl_w = reflect(-view_dir_w, wave_n);
    vec3 sun_world = normalize(sun_direction);
    float refl_elev = clamp(refl_w.y, 0.0, 1.0);
    float cloud_f = fbm3(refl_w.xz / max(refl_w.y + 0.32, 0.16) * 1.45 + vec2(t * 0.025, 0.0));
    vec3 sky_horizon_col = vec3(0.22, 0.66, 0.94);
    vec3 sky_grad = mix(sky_horizon_col, sky_reflect_tint.rgb, smoothstep(0.04, 0.55, refl_elev));
    vec3 sky_col = mix(sky_grad, vec3(0.92, 0.96, 0.99), smoothstep(0.56, 0.78, cloud_f) * 0.48);

    // Rich broken golden-cream town & sapphire roof reflections rippling across harbor (ref_05!)
    float quay_refl_zone = (1.0 - smoothstep(22.0, 48.0, wp.y)) * smoothstep(-52.0, -34.0, wp.x) * (1.0 - smoothstep(30.0, 52.0, wp.x));
    float refl_rip = fbm3(vec2(wp.x * 0.32 + sin(t * 0.8 + wp.y * 0.72) * 0.54, wp.y * 2.25 - t * 0.38));
    float refl_streak = smoothstep(0.26, 0.72, refl_rip);
    vec3 warm_town_refl = mix(vec3(0.92, 0.72, 0.42), vec3(0.14, 0.44, 0.78), smoothstep(0.32, 0.68, fbm3(vec2(wp.x * 0.16, 1.8))));
    sky_col = mix(sky_col, warm_town_refl, quay_refl_zone * refl_streak * 0.68);

    // Real-time planar mirror reflections of actual buildings, bridge, docks, boats, waterfalls & sky!
    if (use_planar_reflection) {
        vec2 ripple_off = vec2((h0 - hx) * 0.038, (h0 - hz) * 0.056) * dist_atten;
        vec2 refl_uv = clamp(vec2(SCREEN_UV.x, 1.0 - SCREEN_UV.y) + ripple_off, vec2(0.006), vec2(0.994));
        vec3 planar_col = texture(planar_reflection_tex, refl_uv).rgb;
        // Soft painterly water absorption tint on reflection so mirrored buildings sit naturally IN the turquoise river
        vec3 tinted_planar = mix(planar_col, planar_col * vec3(0.76, 0.94, 1.04), 0.34);
        sky_col = mix(sky_col, tinted_planar, 0.86);
    }

    // Deep jewel-teal shadow directly under quay wall overhang, docks & 3-arch bridge!
    float bridge_band = exp(-pow((wp.x - bridge_shadow_x) / bridge_shadow_half_w, 2.0)) * step(24.0, wp.y) * (1.0 - step(66.0, wp.y));
    float quay_wall_shd = (1.0 - smoothstep(21.5, 27.5, wp.y)) * smoothstep(-46.0, -36.0, wp.x) * (1.0 - smoothstep(26.0, 36.0, wp.x));
    float fresnel_mix = clamp(fresnel * 0.56 + 0.18, 0.18, 0.62) * (1.0 - foam * 0.85);
    water_col = mix(water_col, sky_col, fresnel_mix);
    water_col = mix(water_col, water_col * vec3(0.46, 0.66, 0.86), clamp(bridge_band * bridge_shadow_strength * 1.35 + quay_wall_shd * 0.28, 0.0, 0.60));

    // Crisp sparkling golden diamond sun glints on animated wave crests!
    float sun_spec_broad = pow(max(dot(refl_w, sun_world), 0.0), 26.0);
    float sun_spec_sharp = pow(max(dot(refl_w, sun_world), 0.0), 140.0);
    float spark_a = fbm3(wp * 1.15 + fdir * (t * 0.58) + vec2(0.0, -t * 0.22));
    float spark_b = fbm3(wp * 1.95 + fdir * (t * 0.40) + vec2(0.0, t * 0.30));
    float spark_mask = smoothstep(0.50, 0.76, spark_a * 0.55 + spark_b * 0.45) * smoothstep(0.46, 0.74, h0);
    float sun_glint = clamp((sun_spec_broad * 0.24 + sun_spec_sharp * 1.35 + spark_mask * 0.22 * dist_atten) * sparkle_strength * (1.0 - foam) * (1.0 - bridge_band * bridge_shadow_strength), 0.0, 0.46);

    float far_haze = smoothstep(125.0, 340.0, cam_dist) * 0.28;
    vec3 final_col = mix(water_col, foam_white.rgb * 0.94, foam) + sun_glint_tint.rgb * sun_glint;
    final_col = mix(final_col, vec3(0.42, 0.74, 0.96), far_haze);
    final_col = min(final_col, vec3(0.92, 0.95, 0.96));

    ALBEDO = final_col;
    float edge_feather = smoothstep(0.01, 0.18, water_depth);
    float base_alpha = mix(0.72, 0.95, max(deep_t * 0.85, max(fresnel * 0.44, foam)));
    ALPHA = clamp(edge_feather * mix(base_alpha, 0.98, dist_ext), 0.0, 0.98);
}
