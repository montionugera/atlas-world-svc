shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

// Ported from feat/F-258 foliage_tree.gdshader (v13) for Maro Bell v3 R4 Hybrid Ghibli/Genshin Trees:
// Drives ComfyUI Flux.1-dev + BiRefNet leaf-cluster cards with radial spherical vertex normals,
// crisp lacy silhouette breakup, warm backlit rim SSS, gentle canopy sway, and periwinkle aerial haze.

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap, hint_default_white;
uniform vec4 tint_color : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform vec4 shadow_tint : source_color = vec4(0.32, 0.56, 0.62, 1.0);
uniform vec4 bounce_tint : source_color = vec4(0.28, 0.50, 0.44, 1.0);
uniform vec4 backlight_color : source_color = vec4(0.96, 0.92, 0.44, 1.0);
uniform float backlight_strength : hint_range(0.0, 2.0) = 0.52;
uniform float wrap_amount : hint_range(0.0, 1.2) = 0.48;
uniform float rim_strength : hint_range(0.0, 1.0) = 0.24;
uniform float bounce_lift : hint_range(0.0, 0.5) = 0.08;
uniform float alpha_scissor : hint_range(0.1, 0.9) = 0.28;
uniform float albedo_gamma : hint_range(0.8, 1.4) = 1.06;
uniform float albedo_saturation : hint_range(0.4, 1.4) = 0.92;

uniform vec4 aerial_haze_color : source_color = vec4(0.56, 0.74, 0.94, 1.0);
uniform float aerial_haze_strength : hint_range(0.0, 1.0) = 0.68;

uniform float time_offset = 0.0;
uniform vec2 wind_direction = vec2(0.86, 0.51);
uniform float wind_strength : hint_range(0.0, 2.5) = 1.05;
uniform float sway_speed : hint_range(0.1, 4.0) = 1.45;
uniform float flutter_speed : hint_range(0.5, 8.0) = 3.6;

uniform vec3 actor_pos = vec3(0.0, 0.0, 0.0);
uniform float actor_push_radius : hint_range(0.0, 3.0) = 1.25;
uniform float actor_push_strength : hint_range(0.0, 1.5) = 0.35;

varying vec3 v_sphere_normal_view;
varying vec3 v_sphere_normal_world;
varying vec3 v_world_pos;
varying float v_height_factor;
varying float v_gust_shimmer;
varying float v_cam_dist;

void vertex() {
    float t = TIME + time_offset;
    vec3 world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    vec2 wdir = normalize(wind_direction);

    float h_sway = clamp(UV2.x, 0.0, 1.0);
    float edge_flutter = clamp(UV2.y, 0.0, 1.0);
    if (h_sway < 0.001 && edge_flutter < 0.001) {
        h_sway = clamp((VERTEX.y - 1.5) / 6.5, 0.0, 1.0);
        edge_flutter = 0.65;
    }

    float gust_phase = dot(world_pos.xz, wdir) * 0.24 - t * sway_speed;
    float gust = 0.5 + 0.5 * (sin(gust_phase) * 0.65 + sin(gust_phase * 1.85 + 1.2) * 0.35);

    float macro_amp = 0.16 * wind_strength * (h_sway * h_sway);
    vec2 macro_disp = wdir * (sin(gust_phase) * macro_amp + (gust - 0.5) * macro_amp * 0.55);
    float macro_y = -abs(sin(gust_phase)) * macro_amp * 0.12;

    float flt_phase = t * flutter_speed + world_pos.x * 1.6 + world_pos.z * 1.3 + world_pos.y * 0.9;
    float flt_amp = 0.048 * wind_strength * edge_flutter * (0.45 + 0.55 * gust);
    vec3 flutter = vec3(
        sin(flt_phase) * flt_amp,
        cos(flt_phase * 1.25 + 0.6) * flt_amp * 0.60,
        cos(flt_phase * 0.95 - 0.4) * flt_amp
    );

    vec3 world_disp = vec3(macro_disp.x, macro_y, macro_disp.y) + flutter;

    // Gentle parting push for low bushes/ivy when actor walks near (leaves high tree crowns untouched)
    if (actor_push_strength > 0.001 && actor_push_radius > 0.01) {
        vec2 to_leaf = world_pos.xz - actor_pos.xz;
        float actor_dist = length(to_leaf);
        float low_weight = 1.0 - smoothstep(0.60, 1.50, max(world_pos.y - actor_pos.y, 0.0));
        if (actor_dist < actor_push_radius && low_weight > 0.001) {
            float push = smoothstep(actor_push_radius, 0.15, actor_dist) * actor_push_strength * low_weight * clamp(edge_flutter, 0.2, 1.0);
            vec2 push_dir = actor_dist > 0.001 ? normalize(to_leaf) : vec2(1.0, 0.0);
            world_disp.xz += push_dir * push * 0.24;
            world_disp.y -= push * 0.08;
        }
    }

    mat3 inv_model = inverse(mat3(MODEL_MATRIX));
    VERTEX += inv_model * world_disp;

    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_cam_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
    v_height_factor = h_sway;
    v_gust_shimmer = gust * edge_flutter;

    v_sphere_normal_view = normalize((MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
    v_sphere_normal_world = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec4 tex = texture(albedo_texture, UV);

    // Mipmap-coverage preservation across distance (keeps alpha_scissor crisp without stochastic hash stipple)
    float mip_boost = 1.0 + clamp(v_cam_dist / 60.0, 0.0, 0.20);

    float dapple = 0.96 + 0.06 * sin(v_world_pos.x * 1.35 + v_world_pos.y * 1.1) * cos(v_world_pos.z * 1.25 - v_world_pos.y * 0.9);
    vec3 tex_rich = pow(max(tex.rgb, vec3(0.001)), vec3(albedo_gamma));
    float tex_luma = dot(tex_rich, vec3(0.299, 0.587, 0.114));
    vec3 tex_sat = mix(vec3(tex_luma), tex_rich, albedo_saturation);
    vec3 safe_vcol = clamp(COLOR.rgb, vec3(0.42), vec3(1.35));
    vec3 base_col = tex_sat * safe_vcol * tint_color.rgb * dapple;
    base_col *= (1.0 + v_gust_shimmer * 0.03);

    // Distance atmospheric periwinkle aerial perspective on far ridges (keeps town & mid-hill trees vibrant!)
    float aerial = smoothstep(135.0, 340.0, v_cam_dist) * aerial_haze_strength;
    base_col = mix(base_col, vec3(0.40, 0.64, 0.90), aerial * 0.36);

    ALBEDO = base_col;
    ALPHA = clamp(tex.a * mip_boost, 0.0, 1.0);
    ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
    ROUGHNESS = 0.86;
    SPECULAR = 0.04;
    NORMAL = normalize(v_sphere_normal_view);

    float up_fac = clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 hemi_bounce = mix(bounce_tint.rgb, shadow_tint.rgb * 0.92, up_fac);
    EMISSION = base_col * hemi_bounce * bounce_lift * (0.72 + 0.28 * v_height_factor) + aerial_haze_color.rgb * aerial * 0.10;
}

void light() {
    float raw_ndotl = dot(NORMAL, LIGHT);
    float wrapped = clamp((raw_ndotl + wrap_amount) / (1.0 + wrap_amount), 0.0, 1.0);
    float shadow_band = smoothstep(0.14, 0.56, wrapped);
    float sun_crest = smoothstep(0.62, 0.92, wrapped);
    float soft_atten = 0.24 + 0.76 * ATTENUATION;
    float lit = clamp((shadow_band * 0.66 + sun_crest * 0.34) * soft_atten, 0.0, 1.0);

    vec3 shd_col = ALBEDO * shadow_tint.rgb * LIGHT_COLOR * 0.58;
    vec3 crest_warm = mix(vec3(1.0), vec3(1.10, 1.05, 0.86), sun_crest * clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0));
    vec3 lit_col = ALBEDO * LIGHT_COLOR * 1.08 * crest_warm;
    vec3 direct_diff = mix(shd_col, lit_col, lit);

    float view_back = pow(clamp(dot(-LIGHT, VIEW), 0.0, 1.0), 2.8);
    float back_wrap = clamp((-raw_ndotl + 0.48) / 1.48, 0.0, 1.0);
    float sss_factor = (view_back * 0.74 + back_wrap * 0.26) * (0.38 + 0.62 * ATTENUATION);
    float sky_bounce = 0.18 * clamp(v_sphere_normal_world.y * 0.5 + 0.5, 0.0, 1.0) * smoothstep(0.18, 0.82, lit);
    vec3 translucency = ALBEDO * backlight_color.rgb * LIGHT_COLOR * (sss_factor * backlight_strength * 0.54 + sky_bounce * 0.5);

    float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
    float sun_rim = fresnel * smoothstep(0.24, 0.84, wrapped) * soft_atten * rim_strength;
    vec3 rim_glow = backlight_color.rgb * LIGHT_COLOR * sun_rim;

    DIFFUSE_LIGHT += direct_diff + translucency + rim_glow;
}
