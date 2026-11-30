shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Maro Bell v2 M8 — Deep Reflective Sapphire-Teal River, Contact Foam/Wakes & Braided Translucent Waterfalls
// Upgrades over M7: richer deep sapphire-teal depth gradient, sky+cloud Fresnel reflection, crisp sun glint,
// and removed chalky emission washout that previously made river read flat/pale.

uniform int water_mode : hint_range(0, 3) = 0;

uniform vec4 shallow_jade : source_color = vec4(0.06, 0.68, 0.58, 1.0);
uniform vec4 mid_turquoise : source_color = vec4(0.03, 0.38, 0.64, 1.0);
uniform vec4 deep_teal : source_color = vec4(0.012, 0.15, 0.42, 1.0);
uniform vec4 sky_reflect_tint : source_color = vec4(0.18, 0.54, 0.88, 1.0);
uniform vec4 sun_glint_tint : source_color = vec4(1.00, 0.94, 0.72, 1.0);
uniform vec4 foam_white : source_color = vec4(0.95, 0.98, 1.00, 1.0);

uniform float flow_speed : hint_range(0.1, 3.0) = 0.75;
uniform float sparkle_strength : hint_range(0.0, 1.5) = 0.85;
uniform float time_offset = 0.0;

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;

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

float river_center_z(float x) {
    float z = 58.0;
    if (x < -95.0) {
        z = mix(128.0, 114.0, clamp((x + 180.0) / 85.0, 0.0, 1.0));
    } else if (x < -62.0) {
        z = mix(114.0, 102.0, (x + 95.0) / 33.0);
    } else if (x < -38.0) {
        z = mix(102.0, 88.0, (x + 62.0) / 24.0);
    } else if (x < -16.0) {
        z = mix(88.0, 72.0, (x + 38.0) / 22.0);
    } else if (x < 6.0) {
        z = mix(72.0, 60.0, (x + 16.0) / 22.0);
    } else if (x < 28.0) {
        z = mix(60.0, 56.0, (x - 6.0) / 22.0);
    } else if (x < 54.0) {
        z = mix(56.0, 53.0, (x - 28.0) / 26.0);
    } else if (x < 88.0) {
        z = mix(53.0, 48.0, (x - 54.0) / 34.0);
    } else if (x < 140.0) {
        z = mix(48.0, 50.0, (x - 88.0) / 52.0);
    } else {
        z = mix(50.0, 62.0, clamp((x - 140.0) / 140.0, 0.0, 1.0));
    }
    return z;
}

float river_half_w(float x) {
    float harbor = 10.5 * exp(-pow((x - 10.0) / 42.0, 2.0));
    float west_bay = 4.0 * exp(-pow((x + 76.0) / 22.0, 2.0));
    return 18.0 + harbor + west_bay;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    float t = TIME + time_offset;
    vec3 wn = normalize(v_world_normal);
    float view_dot = max(dot(NORMAL, VIEW), 0.0);
    float fresnel = pow(1.0 - view_dot, 2.6);

    if (water_mode <= 1) {
        vec2 wp = v_world_pos.xz;
        float is_fountain = step(22.0, v_world_pos.y) * (1.0 - smoothstep(3.2, 4.8, length(wp - vec2(-2.5, -4.5))));

        vec2 f_uv1 = vec2(wp.x * 0.11 - t * flow_speed * 0.75, wp.y * 0.24);
        vec2 f_uv2 = vec2(wp.x * 0.19 - t * flow_speed * 0.52, wp.y * 0.36 + t * 0.08);

        float h0 = fbm3(f_uv1 * 1.35) * 0.58 + fbm3(f_uv2 * 1.75) * 0.42;
        float hx = fbm3((f_uv1 + vec2(0.08, 0.0)) * 1.35) * 0.58 + fbm3((f_uv2 + vec2(0.08, 0.0)) * 1.75) * 0.42;
        float hz = fbm3((f_uv1 + vec2(0.0, 0.08)) * 1.35) * 0.58 + fbm3((f_uv2 + vec2(0.0, 0.08)) * 1.75) * 0.42;

        if (is_fountain > 0.5) {
            vec2 rel = wp - vec2(-2.5, -4.5);
            float r_dist = length(rel);
            float ripple = fbm3(rel * 1.8 + vec2(t * 0.45, -t * 0.35));
            float soft_wave = sin(r_dist * 4.5 - t * 2.2 + ripple * 2.0) * 0.5 + 0.5;
            h0 = mix(h0, soft_wave, 0.32);
        }

        vec3 wave_n = normalize(wn + vec3((h0 - hx) * 1.95, 0.0, (h0 - hz) * 1.95));
        vec3 view_wave_n = normalize((VIEW_MATRIX * vec4(wave_n, 0.0)).xyz);
        NORMAL = view_wave_n;

        float raw_depth = texture(depth_tex, SCREEN_UV).x;
        float scene_depth = (water_mode == 1) ? 0.55 : 4.2;
        if (raw_depth > 0.00001) {
            vec4 upos = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw_depth, 1.0);
            vec3 bg_view = upos.xyz / upos.w;
            float ray_dist = max(0.0, VERTEX.z - bg_view.z);
            vec3 world_ray = normalize((INV_VIEW_MATRIX * vec4(-VIEW, 0.0)).xyz);
            scene_depth = clamp(ray_dist * max(abs(world_ray.y), 0.25), 0.0, 10.0);
        }

        float is_main_river = 1.0 - smoothstep(0.15, 0.6, abs(v_world_pos.y));
        float rc_z = river_center_z(wp.x);
        float r_hw = river_half_w(wp.x);
        float bank_dist = max(0.0, r_hw - abs(wp.y - rc_z) * 0.86);
        float effective_depth = (is_main_river > 0.5) ? min(scene_depth, bank_dist * 0.11 + 0.08) : scene_depth;
        if (water_mode == 1 || is_fountain > 0.5) effective_depth = min(effective_depth, 0.45);

        float flow_jade = fbm3(vec2(wp.x * 0.05 - t * 0.08, wp.y * 0.13));
        float shallow_t = smoothstep(0.22, 2.65, effective_depth + (flow_jade - 0.5) * 0.65);
        float deep_t = smoothstep(1.90, 5.40, effective_depth + (flow_jade - 0.5) * 0.85);

        float foam_n = fbm3(wp * 0.58 + vec2(-t * 0.35, t * 0.14));
        float shore_band = (1.0 - smoothstep(0.05, 0.85, scene_depth + (foam_n - 0.5) * 0.28))
                         + (1.0 - smoothstep(0.25, 2.40, bank_dist + (foam_n - 0.5) * 1.1)) * is_main_river * 0.68;
        float shore_foam = clamp(shore_band, 0.0, 1.0) * smoothstep(0.44, 0.80, foam_n);
        if (is_fountain > 0.5) {
            vec2 rel = wp - vec2(-2.5, -4.5);
            float f_r = length(rel);
            float f_rim = (1.0 - smoothstep(1.30, 1.85, f_r)) * smoothstep(0.35, 0.75, foam_n);
            float jet_foam = 0.0;
            for (int j = 0; j < 4; j++) {
                float a_j = float(j) * 1.5707963 + 0.7853981;
                vec2 j_pos = vec2(cos(a_j), sin(a_j)) * 2.95;
                float jd = length(rel - j_pos);
                jet_foam = max(jet_foam, (1.0 - smoothstep(0.18, 0.78, jd)) * smoothstep(0.28, 0.70, foam_n));
            }
            shore_foam = max(shore_foam * 0.60, max(f_rim * 0.62, jet_foam * 0.86));
        }

        float pier_wakes = 0.0;
        for (int k = 0; k < 3; k++) {
            float pz = (k == 0) ? 44.0 : (k == 1 ? 56.5 : 70.0);
            float px = (k == 0) ? 26.0 : (k == 1 ? 31.0 : 33.5);
            float dx = wp.x - px;
            float dz = abs(wp.y - pz);
            float wake_len = smoothstep(-1.5, 1.5, dx) * (1.0 - smoothstep(4.0, 14.0, dx));
            float wake_w = mix(1.7, 0.35, clamp(dx / 14.0, 0.0, 1.0));
            float w_ring = 1.0 - smoothstep(0.2, wake_w, dz);
            pier_wakes = max(pier_wakes, wake_len * w_ring * smoothstep(0.40, 0.75, foam_n));
        }

        float d_w = length(wp - vec2(-72.0, 39.5));
        float d_e = length(wp - vec2(63.0, 26.0));
        float plunge_w = (1.0 - smoothstep(3.8, 19.0, d_w)) * smoothstep(0.42, 0.82, 0.5 + 0.5 * sin(d_w * 1.3 - t * 2.2 + foam_n * 2.4));
        float plunge_e = (1.0 - smoothstep(3.8, 17.5, d_e)) * smoothstep(0.42, 0.82, 0.5 + 0.5 * sin(d_e * 1.3 - t * 2.2 + foam_n * 2.4));
        float boat_wake = 0.0;
        for (int b = 0; b < 3; b++) {
            vec2 bp = (b == 0) ? vec2(-25.8, 72.4) : ((b == 1) ? vec2(-41.5, 73.0) : vec2(-14.6, 62.6));
            float db = length((wp - bp) * vec2(0.75, 1.15));
            boat_wake = max(boat_wake, (1.0 - smoothstep(2.2, 4.8, db)) * smoothstep(0.44, 0.78, foam_n) * 0.68);
        }
        float foam = clamp(max(shore_foam * 0.85, max(pier_wakes * 0.88, max(boat_wake, max(plunge_w, plunge_e) * 0.84))), 0.0, 0.90);

        // Rich jewel-like jade-to-sapphire gradient (vivid contrast between emerald shallows & deep royal teal)
        vec3 rim_jade = mix(vec3(0.14, 0.78, 0.66), shallow_jade.rgb, smoothstep(0.05, 0.85, effective_depth));
        vec3 base_water = mix(rim_jade, mid_turquoise.rgb, shallow_t);
        base_water = mix(base_water, deep_teal.rgb, deep_t);

        // Animated sky, cloud & darkened bank/bridge/boat silhouette reflection ribbons across rippled surface
        vec3 view_world = normalize((INV_VIEW_MATRIX * vec4(-VIEW, 0.0)).xyz);
        vec3 refl_world = reflect(view_world, wave_n);
        float cloud_band = fbm3(refl_world.xz / max(refl_world.y + 0.30, 0.18) * 2.2 + vec2(t * 0.02));
        vec3 refl_col = mix(vec3(0.08, 0.44, 0.86), vec3(0.68, 0.86, 0.98), smoothstep(0.46, 0.80, cloud_band) * 0.68);
        float bridge_band = exp(-pow((wp.x - 28.0) / 15.0, 2.0)) * is_main_river;
        float bank_band = (1.0 - smoothstep(0.8, 15.0, bank_dist)) * is_main_river;
        float town_refl = clamp(bank_band + bridge_band * 0.78, 0.0, 1.0);
        float shimmer_stripe = 0.5 + 0.5 * sin(wp.x * 1.4 + h0 * 6.5);
        vec3 shadow_refl = mix(vec3(0.03, 0.14, 0.24), vec3(0.32, 0.28, 0.24), shimmer_stripe * 0.68);
        vec3 foliage_bank_refl = mix(vec3(0.05, 0.22, 0.20), vec3(0.14, 0.34, 0.24), h0);
        vec3 bank_tint = mix(foliage_bank_refl, shadow_refl, clamp(bridge_band + (wp.y < rc_z ? 0.65 : 0.15), 0.0, 1.0));
        refl_col = mix(refl_col, bank_tint, town_refl * 0.64);

        float ripple_sheen = smoothstep(0.48, 0.88, h0) * (1.0 - foam);
        base_water += vec3(0.02, 0.12, 0.16) * ripple_sheen;
        float wave_refl = clamp(fresnel * 0.46 + 0.05 + h0 * 0.06, 0.05, 0.48) * (1.0 - foam * 0.78);
        base_water = mix(base_water, refl_col, wave_refl);
        // Subtle water darkening directly beneath bridge piers & north seawall shadow
        base_water *= mix(1.0, 0.78, town_refl * (1.0 - fresnel * 0.65) * 0.55);

        vec3 sun_world = normalize(vec3(0.62, 0.44, 0.65));
        vec3 sun_view = normalize((VIEW_MATRIX * vec4(sun_world, 0.0)).xyz);
        vec3 refl_v = reflect(-VIEW, view_wave_n);
        float glint_core = pow(max(dot(refl_v, sun_view), 0.0), 58.0);
        float glint_spark = smoothstep(0.60, 0.88, value_noise(wp * 2.4 + vec2(t * 0.8, -t * 0.5)));
        float sun_glint = (glint_core * 3.8 + glint_core * glint_spark * 2.2) * sparkle_strength * (1.0 - foam);

        vec3 final_col = mix(base_water, foam_white.rgb, foam) + sun_glint_tint.rgb * sun_glint;

        ALBEDO = final_col;
        ROUGHNESS = mix(0.08, 0.40, foam);
        METALLIC = mix(0.08, 0.0, foam);
        SPECULAR = mix(0.62, 0.18, foam);
        CLEARCOAT = mix(0.38, 0.0, foam);
        CLEARCOAT_ROUGHNESS = 0.08;
        EMISSION = sun_glint_tint.rgb * (sun_glint * 0.55);
        float edge_feather = (is_main_river > 0.5) ? smoothstep(0.01, 0.55, effective_depth) : 1.0;
        ALPHA = clamp(edge_feather * mix(0.84, 0.98, max(deep_t * 0.90, max(fresnel * 0.30, foam))), 0.0, 0.98);
    } else if (water_mode == 2) {
        float across = v_world_pos.x + v_world_pos.z * 0.30;
        float fall_y = v_world_pos.y * 0.45 + t * 2.8;

        float broad = fbm3(vec2(across * 0.62, fall_y * 0.48));
        float streak = fbm3(vec2(across * 2.0 + (broad - 0.5) * 1.4, fall_y * 1.35));
        float braid = 0.5 + 0.5 * sin(across * 2.8 + broad * 5.6);

        float tier_y = mod(v_world_pos.y, 11.4);
        float lower_crash = smoothstep(3.8, 0.0, tier_y);
        float upper_lip = smoothstep(9.0, 11.4, tier_y);
        float ribbon = smoothstep(0.48, 0.86, streak * 0.54 + braid * 0.30 + broad * 0.16);
        float froth = clamp(ribbon * 0.62 + max(lower_crash, upper_lip) * 0.58, 0.0, 0.88);

        vec3 deep_aqua = vec3(0.05, 0.46, 0.68);
        vec3 mid_aqua = vec3(0.14, 0.68, 0.82);
        vec3 cascade_col = mix(mix(deep_aqua, mid_aqua, broad), foam_white.rgb, froth * 0.78);

        float soft_side = pow(clamp(view_dot, 0.0, 1.0), 0.55);
        ALBEDO = cascade_col;
        ROUGHNESS = mix(0.18, 0.42, froth);
        METALLIC = 0.0;
        SPECULAR = 0.42;
        EMISSION = cascade_col * (0.04 + froth * 0.08);
        ALPHA = clamp(soft_side * mix(0.62, 0.94, max(froth, broad * 0.40)), 0.0, 0.94);
    } else {
        vec2 p = v_world_pos.xz;
        float churn = fbm3(p * 0.80 + vec2(t * 0.42, -t * 0.50));
        float puff = smoothstep(0.32, 0.82, churn);
        vec3 spray_col = mix(vec3(0.42, 0.80, 0.88), foam_white.rgb, puff * 0.86);
        float fade = pow(clamp(view_dot, 0.0, 1.0), 0.48);
        ALBEDO = spray_col;
        ROUGHNESS = 0.34;
        METALLIC = 0.0;
        SPECULAR = 0.28;
        EMISSION = spray_col * (0.05 + puff * 0.08);
        ALPHA = clamp(fade * mix(0.30, 0.88, puff), 0.0, 0.88);
    }
}
