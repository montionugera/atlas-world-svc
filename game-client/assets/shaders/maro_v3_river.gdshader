shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Maro Bell v3 Phase 1 — Translucent Sapphire-Teal River, Shoreline Foam & Twin Waterfalls
// water_mode:
//   0 = Curved River & Crescent Harbor Cove (depth gradient + shoreline foam + sky Fresnel + sun glints)
//   1 = Cascading Waterfall Ribbons
//   2 = Waterfall Plunge-Pool Foam Rings

uniform int water_mode : hint_range(0, 2) = 0;

uniform vec4 shallow_turquoise : source_color = vec4(0.11, 0.72, 0.64, 1.0);
uniform vec4 mid_cerulean : source_color = vec4(0.04, 0.44, 0.72, 1.0);
uniform vec4 deep_sapphire : source_color = vec4(0.015, 0.16, 0.44, 1.0);
uniform vec4 foam_color : source_color = vec4(0.95, 0.99, 1.0, 1.0);
uniform vec4 sky_reflect_tint : source_color = vec4(0.32, 0.68, 0.96, 1.0);
uniform vec4 sun_glint_tint : source_color = vec4(1.0, 0.94, 0.74, 1.0);

uniform float flow_speed : hint_range(0.1, 3.0) = 0.85;
uniform float deep_depth_m : hint_range(0.8, 5.0) = 2.4;
uniform float foam_depth_m : hint_range(0.1, 1.2) = 0.45;
uniform float sparkle_strength : hint_range(0.0, 1.5) = 0.85;
// 1.0 = original mirror-like sky reflection; lower values let the authored body colour read (small pools).
uniform float reflect_scale : hint_range(0.0, 1.0) = 1.0;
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

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    float t = TIME + time_offset;
    vec3 wn = normalize(v_world_normal);
    float view_dot = max(dot(NORMAL, VIEW), 0.0);
    float fresnel = pow(1.0 - view_dot, 2.8);

    if (water_mode == 0) {
        vec2 wp = v_world_pos.xz;
        vec2 f1 = vec2(wp.x * 0.14 - t * flow_speed * 0.72, wp.y * 0.22);
        vec2 f2 = vec2(wp.x * 0.22 - t * flow_speed * 0.48, wp.y * 0.34 + t * 0.10);

        float h0 = fbm3(f1 * 1.4) * 0.56 + fbm3(f2 * 1.8) * 0.44;
        float hx = fbm3((f1 + vec2(0.07, 0.0)) * 1.4) * 0.56 + fbm3((f2 + vec2(0.07, 0.0)) * 1.8) * 0.44;
        float hz = fbm3((f1 + vec2(0.0, 0.07)) * 1.4) * 0.56 + fbm3((f2 + vec2(0.0, 0.07)) * 1.8) * 0.44;

        vec3 wave_n = normalize(wn + vec3((h0 - hx) * 1.8, 0.0, (h0 - hz) * 1.8));
        vec3 view_wave_n = normalize((VIEW_MATRIX * vec4(wave_n, 0.0)).xyz);
        NORMAL = view_wave_n;

        // True vertical scene water depth above riverbed
        float raw_depth = texture(depth_tex, SCREEN_UV).x;
        float water_depth = 2.0;
        if (raw_depth > 0.00001) {
            vec4 upos = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, raw_depth, 1.0);
            vec3 bg_view = upos.xyz / upos.w;
            vec3 bg_world = (INV_VIEW_MATRIX * vec4(bg_view, 1.0)).xyz;
            water_depth = clamp(v_world_pos.y - bg_world.y, 0.0, 8.0);
        }

        // Shallow warm turquoise -> mid cerulean -> deep sapphire-teal
        float flow_swirl = fbm3(wp * 0.09 - vec2(t * 0.12, 0.0));
        float shallow_t = smoothstep(0.15, deep_depth_m * 0.55, water_depth + (flow_swirl - 0.5) * 0.28);
        float deep_t = smoothstep(deep_depth_m * 0.48, deep_depth_m, water_depth + (flow_swirl - 0.5) * 0.35);

        vec3 water_col = mix(shallow_turquoise.rgb, mid_cerulean.rgb, shallow_t);
        water_col = mix(water_col, deep_sapphire.rgb, deep_t);

        // Stylized Ghibli surface ripples & current ribbons
        float ripple_band = smoothstep(0.54, 0.84, h0);
        water_col = mix(water_col, shallow_turquoise.rgb * 1.15, ripple_band * 0.22);

        // Crisp animated shoreline foam hugging curved banks + waterfall plunge pools
        float foam_n = fbm3(wp * 0.62 + vec2(-t * 0.38, t * 0.16));
        float shore_band = 1.0 - smoothstep(0.04, foam_depth_m + (foam_n - 0.5) * 0.20, water_depth);
        float shore_lace = smoothstep(0.36, 0.74, foam_n + shore_band * 0.45);
        float shore_foam = clamp(shore_band * shore_lace, 0.0, 0.92);

        float dw = length(wp - vec2(-55.0, 33.5));
        float de = length(wp - vec2(55.0, 29.0));
        float turb_w = fbm3(wp * 0.55 + vec2(t * 0.32, -t * 0.48));
        float turb_e = fbm3(wp * 0.55 + vec2(-t * 0.30, -t * 0.50));
        float plunge_w = (1.0 - smoothstep(1.8, 9.5, dw + (turb_w - 0.5) * 3.2)) * smoothstep(0.38, 0.76, turb_w);
        float plunge_e = (1.0 - smoothstep(1.8, 9.5, de + (turb_e - 0.5) * 3.2)) * smoothstep(0.38, 0.76, turb_e);
        // Gentle bridge pier ripple foam around bridge spans
        float bp_n = length(wp - vec2(36.2, 36.5));
        float bp_s = length(wp - vec2(37.1, 53.5));
        float pier_foam = (1.0 - smoothstep(1.5, 5.2, min(bp_n, bp_s) + (foam_n - 0.5) * 1.4)) * smoothstep(0.38, 0.74, foam_n) * 0.55;
        float foam = clamp(max(max(shore_foam, pier_foam), max(plunge_w, plunge_e) * 0.85), 0.0, 0.92);

        // Sky & cloud Fresnel reflection + golden sun sparkle glints
        vec3 view_w = normalize((INV_VIEW_MATRIX * vec4(-VIEW, 0.0)).xyz);
        vec3 refl_w = reflect(view_w, wave_n);
        float cloud_f = fbm3(refl_w.xz / max(refl_w.y + 0.35, 0.18) * 1.8 + vec2(t * 0.025, 0.0));
        vec3 sky_col = mix(sky_reflect_tint.rgb, vec3(0.84, 0.93, 1.0), smoothstep(0.48, 0.80, cloud_f) * 0.55);
        water_col = mix(water_col, sky_col, clamp(fresnel * 0.52 + 0.06, 0.0, 0.55) * (1.0 - foam));

        vec3 sun_world = normalize(vec3(0.60, 0.46, 0.65));
        vec3 sun_view = normalize((VIEW_MATRIX * vec4(sun_world, 0.0)).xyz);
        vec3 refl_v = reflect(-VIEW, view_wave_n);
        float glint_core = pow(max(dot(refl_v, sun_view), 0.0), 54.0);
        float glint_spark = smoothstep(0.58, 0.88, value_noise(wp * 2.2 + vec2(t * 0.7, -t * 0.4)));
        float sun_glint = (glint_core * 3.4 + glint_core * glint_spark * 2.0) * sparkle_strength * (1.0 - foam);

        vec3 final_col = mix(water_col, foam_color.rgb, foam) + sun_glint_tint.rgb * sun_glint;

        ALBEDO = final_col;
        ROUGHNESS = mix(mix(0.30, 0.08, reflect_scale), 0.42, foam);
        METALLIC = mix(0.06, 0.0, foam) * reflect_scale;
        SPECULAR = mix(0.60, 0.18, foam) * reflect_scale;
        CLEARCOAT = mix(0.36, 0.0, foam) * reflect_scale;
        CLEARCOAT_ROUGHNESS = 0.08;
        EMISSION = sun_glint_tint.rgb * (sun_glint * 0.50);
        float edge_feather = smoothstep(0.01, 0.20, water_depth);
        ALPHA = clamp(edge_feather * mix(0.76, 0.97, max(deep_t * 0.88, max(fresnel * 0.32, foam))), 0.0, 0.97);
    } else if (water_mode == 1) {
        // Cascading Twin Waterfall Ribbons — richer frothy spray & feathered side edges
        float across = v_world_pos.x + v_world_pos.z * 0.25;
        float fall_y = v_world_pos.y * 0.52 + t * 2.8;
        float broad = fbm3(vec2(across * 0.72, fall_y * 0.52));
        float streak = fbm3(vec2(across * 2.5 + (broad - 0.5) * 1.6, fall_y * 1.65));
        float braid = 0.5 + 0.5 * sin(across * 3.1 + broad * 5.8);
        float ribbon = smoothstep(0.36, 0.82, streak * 0.55 + braid * 0.30 + broad * 0.15);
        float lip_or_base = max(smoothstep(14.0, 18.5, v_world_pos.y), smoothstep(4.2, 0.0, v_world_pos.y));
        float froth = clamp(ribbon * 0.76 + lip_or_base * 0.70, 0.0, 0.96);

        vec3 cascade_col = mix(mix(deep_sapphire.rgb * 1.4, shallow_turquoise.rgb, broad), foam_color.rgb, froth * 0.88);
        float soft_edge = pow(clamp(view_dot, 0.0, 1.0), 0.78);

        ALBEDO = cascade_col;
        ROUGHNESS = mix(0.16, 0.46, froth);
        METALLIC = 0.0;
        SPECULAR = 0.42;
        EMISSION = cascade_col * (0.06 + froth * 0.14);
        ALPHA = clamp(soft_edge * mix(0.52, 0.95, max(froth, broad * 0.45)), 0.0, 0.95);
    } else {
        // Waterfall Plunge-Pool Foam Rings
        vec2 p = v_world_pos.xz;
        float churn = fbm3(p * 0.85 + vec2(t * 0.45, -t * 0.52));
        float puff = smoothstep(0.32, 0.82, churn);
        vec3 spray_col = mix(shallow_turquoise.rgb * 1.15, foam_color.rgb, puff * 0.88);
        float fade = pow(clamp(view_dot, 0.0, 1.0), 0.50);

        ALBEDO = spray_col;
        ROUGHNESS = 0.36;
        METALLIC = 0.0;
        SPECULAR = 0.26;
        EMISSION = spray_col * (0.05 + puff * 0.08);
        ALPHA = clamp(fade * mix(0.28, 0.86, puff), 0.0, 0.86);
    }
}
