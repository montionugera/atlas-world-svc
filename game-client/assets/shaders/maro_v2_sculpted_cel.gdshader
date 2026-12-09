shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

// Genshin Impact Stylized Cel + Aerial Perspective + Optional Canopy Wind Shader
// for Meshy 7.1 2K-Textured Hero Environment Assets (Liyue Cliff, Sumeru Arch, Hero Tree)
// Preserves Meshy's crisp 2K painterly albedo + normal map while harmonizing lighting,
// cool teal/slate shadows, sunlit bounce, gentle upper-canopy wind, and Liyue periwinkle haze!

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap, hint_default_white;
uniform sampler2D normal_texture : hint_normal, filter_linear_mipmap;
uniform float use_normal_map = 0.0;
uniform float normal_strength : hint_range(0.0, 2.0) = 0.65;

uniform vec4 albedo_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float albedo_saturation : hint_range(0.5, 1.6) = 1.08;
uniform float albedo_gamma : hint_range(0.7, 1.4) = 1.02;
uniform float harmonize_tree_mode : hint_range(0.0, 2.5) = 0.0;
uniform float bush_detail_mode : hint_range(0.0, 1.0) = 0.0;
// Bush mode only: leaf-clump vertex push along the normal (m) and how dark the base sinks into the grass.
uniform float bush_fringe_amp : hint_range(0.0, 0.3) = 0.0;
uniform float bush_base_sink : hint_range(0.0, 1.0) = 0.0;
uniform vec4 bush_core_color : source_color = vec4(0.22, 0.32, 0.14, 1.0);
// Blossom mode only: 0 keeps the texture hue, 1 pulls petals to soft peach-pink and bark to warm brown.
uniform float blossom_pastel : hint_range(0.0, 1.0) = 0.0;

uniform vec4 shadow_tint : source_color = vec4(0.38, 0.54, 0.74, 1.0);
uniform vec4 bounce_tint : source_color = vec4(0.32, 0.52, 0.44, 1.0);
uniform vec4 rim_color : source_color = vec4(0.98, 0.94, 0.64, 1.0);
uniform float wrap_amount : hint_range(0.0, 1.2) = 0.42;
uniform float bounce_lift : hint_range(0.0, 0.35) = 0.08;
uniform float rim_strength : hint_range(0.0, 0.8) = 0.16;
uniform float roughness_val : hint_range(0.2, 1.0) = 0.86;

// Optional dark wet-gorge contrast behind waterfalls
uniform float dark_gorge_mode : hint_range(0.0, 1.0) = 0.0;

// Optional gentle Genshin upper-canopy wind sway (for Hero Tree; 0.0 for cliffs/arch)
uniform float wind_sway_mode : hint_range(0.0, 1.0) = 0.0;
uniform float height_sway_start = 2.8;
uniform float height_sway_end = 7.6;
uniform vec2 wind_direction = vec2(0.86, 0.51);
uniform float wind_strength : hint_range(0.0, 2.5) = 1.0;
uniform float sway_speed : hint_range(0.1, 4.0) = 1.45;
uniform float time_offset = 0.0;

// Genshin Distance Periwinkle Aerial Perspective & Valley-Floor Mist
uniform float cliff_mode : hint_range(0.0, 1.0) = 0.0;
uniform vec4 aerial_haze_color : source_color = vec4(0.56, 0.74, 0.95, 1.0);
uniform vec4 valley_mist_color : source_color = vec4(0.76, 0.87, 0.99, 1.0);
uniform float aerial_strength : hint_range(0.0, 1.0) = 0.85;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying float v_local_y;
varying float v_cam_dist;
varying float v_canopy_mask;

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

void vertex() {
    float h_mask = smoothstep(height_sway_start, height_sway_end, VERTEX.y);
    v_canopy_mask = h_mask * wind_sway_mode;

    if (wind_sway_mode > 0.01 && h_mask > 0.001) {
        float t = TIME + time_offset;
        vec3 wp0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
        vec2 wdir = normalize(wind_direction);
        float gust_phase = dot(wp0.xz, wdir) * 0.22 - t * sway_speed;
        float gust = 0.5 + 0.5 * (sin(gust_phase) * 0.65 + sin(gust_phase * 1.85 + 1.1) * 0.35);

        float amp = 0.14 * wind_strength * (h_mask * h_mask);
        vec2 macro = wdir * (sin(gust_phase) * amp + (gust - 0.5) * amp * 0.45);
        float flt_phase = t * 3.2 + wp0.x * 1.4 + wp0.z * 1.2 + wp0.y * 0.8;
        float flt_amp = 0.032 * wind_strength * h_mask * (0.4 + 0.6 * gust);
        vec3 disp_w = vec3(
            macro.x + sin(flt_phase) * flt_amp,
            cos(flt_phase * 1.2) * flt_amp * 0.45,
            macro.y + cos(flt_phase * 0.9) * flt_amp
        );
        mat3 inv_model = inverse(mat3(MODEL_MATRIX));
        VERTEX += inv_model * disp_w;
    }

    if (bush_detail_mode > 0.5 && bush_fringe_amp > 0.0) {
        vec3 wq = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
        float clump = value_noise(wq.xz * 5.5 + vec2(wq.y * 4.0, 1.3)) * 0.6 + value_noise(wq.zy * 12.0 + vec2(wq.x * 3.0, -0.7)) * 0.4;
        VERTEX += NORMAL * (clump - 0.42) * bush_fringe_amp * smoothstep(0.02, 0.25, VERTEX.y);
    }
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    v_local_y = VERTEX.y;
    v_cam_dist = length(v_world_pos - CAMERA_POSITION_WORLD);
}

void fragment() {
    vec3 raw_tex = texture(albedo_texture, UV).rgb;
    vec3 tex = raw_tex;
    if (harmonize_tree_mode > 0.5) {
        // Classify bark on the raw texture: a warm per-instance COLOR tint would otherwise read golden leaves as bark.
        float bark_luma = dot(raw_tex, vec3(0.299, 0.587, 0.114));
        if (harmonize_tree_mode > 1.5) {
            // Volumetric Blossom Tree: pink petals have r >> g, so blossom bark keys on r - b and low red instead.
            float is_bark = mix(smoothstep(0.08, 0.24, raw_tex.r - raw_tex.b) * smoothstep(0.55, 0.30, raw_tex.r),
                smoothstep(0.88, 0.76, raw_tex.r) * smoothstep(0.45, 0.32, raw_tex.b), step(0.5, blossom_pastel));
            vec3 calm_bark = mix(raw_tex, vec3(bark_luma) * vec3(0.92, 0.82, 0.72), 0.42);
            calm_bark = mix(calm_bark, vec3(0.30 + bark_luma * 0.55) * vec3(1.0, 0.74, 0.52), blossom_pastel * 0.85);
            vec3 bright_petal = pow(max(raw_tex, vec3(0.001)), vec3(0.96)) * vec3(1.05, 0.98, 1.02);
            bright_petal = mix(bright_petal, vec3(1.0, 0.80, 0.74) * (0.80 + 0.30 * bark_luma), blossom_pastel * 0.72);
            tex = mix(bright_petal, calm_bark, is_bark);
        } else {
            float is_bark = smoothstep(0.04, 0.16, raw_tex.r - raw_tex.g);
            // Calm overly orange Meshy bark toward natural weathered olive-taupe, and enrich pale mint foliage into Genshin sunlit olive-emerald!
            vec3 calm_bark = mix(raw_tex, vec3(bark_luma) * vec3(0.96, 0.88, 0.76), 0.56);
            vec3 rich_leaf = pow(max(raw_tex, vec3(0.001)), vec3(1.10)) * vec3(0.94, 1.02, 0.78);
            tex = mix(rich_leaf, calm_bark, is_bark);
        }
    }
    tex *= COLOR.rgb;
    tex = pow(max(tex, vec3(0.001)), vec3(albedo_gamma));
    float luma = dot(tex, vec3(0.299, 0.587, 0.114));
    tex = mix(vec3(luma), tex, albedo_saturation);
    vec3 surf = tex * albedo_tint.rgb;

    // Gentle shared cloud-shadow rhythm across large cliff faces & canopies
    float cloud_n = value_noise(v_world_pos.xz * 0.022 + vec2(0.4, 0.2));
    float cloud_shd = mix(0.84, 1.05, smoothstep(0.28, 0.72, cloud_n));
    surf *= cloud_shd;

    if (bush_detail_mode > 0.5) {
        // Rich procedural leaf-cluster foliage detail & inner crevice shadow (zero black-alpha texture issues, zero Play-Doh!)
        float leaf_n1 = value_noise(v_world_pos.xz * 7.5 + vec2(v_world_pos.y * 4.8, -v_world_pos.y * 3.6));
        float leaf_n2 = value_noise(v_world_pos.xy * 16.0 + vec2(v_world_pos.z * 11.0, 1.7));
        float leaf_n3 = value_noise(v_world_pos.zy * 24.0 + vec2(-2.3, v_world_pos.x * 7.0));
        float dapple = leaf_n1 * 0.48 + leaf_n2 * 0.34 + leaf_n3 * 0.18;
        float up_lit = clamp(v_world_normal.y * 0.5 + 0.5, 0.0, 1.0);
        float is_flower_dot = smoothstep(0.06, 0.22, max(COLOR.r, COLOR.b) - COLOR.g);
        vec3 leaf_rich = mix(surf * mix(0.68, 1.24, dapple) * mix(0.72, 1.06, up_lit), surf * mix(0.90, 1.08, dapple), is_flower_dot);
        surf = leaf_rich;
        float sink = (1.0 - smoothstep(0.0, 0.55, v_local_y)) * bush_base_sink;
        surf = mix(surf, bush_core_color.rgb * mix(0.85, 1.1, dapple), sink * 0.7);
    }

    // Wet shadowed gorge tint for cliff buttresses/arch behind the waterfall
    if (dark_gorge_mode > 0.01) {
        vec3 wet_cobalt = surf * vec3(0.56, 0.68, 0.84);
        float wet_band = 1.0 - smoothstep(4.0, 18.0, abs(v_world_pos.x + 10.0));
        surf = mix(surf, wet_cobalt, dark_gorge_mode * (0.45 + 0.55 * wet_band));
    }

    // Progressive Soft Distance Atmospheric Perspective (restrained so cliffs never glow neon-cyan!)
    float dist_haze = smoothstep(45.0, 220.0, v_cam_dist) * aerial_strength * mix(0.25, 0.62, cliff_mode);
    float far_boost = smoothstep(115.0, 260.0, v_cam_dist) * 0.20 * cliff_mode;
    float mist_height = (1.0 - smoothstep(-3.0, 16.0, v_world_pos.y)) * smoothstep(48.0, 120.0, v_cam_dist) * cliff_mode;
    float mist_n = 0.65 + 0.35 * value_noise(v_world_pos.xz * 0.030 + vec2(1.7, -2.3));
    float valley_mist = clamp(mist_height * mist_n * 0.36, 0.0, 0.40);

    // Subtle distance desaturation toward soft periwinkle-slate rock
    float sl = dot(surf, vec3(0.299, 0.587, 0.114));
    surf = mix(surf, vec3(sl), clamp(dist_haze * 0.38, 0.0, 0.42) * cliff_mode);

    vec3 col = mix(surf, aerial_haze_color.rgb, clamp(dist_haze * 0.44 + far_boost, 0.0, 0.52));
    col = mix(col, valley_mist_color.rgb, valley_mist * 0.32);

    ALBEDO = col;
    ROUGHNESS = roughness_val;
    SPECULAR = 0.05;

    if (use_normal_map > 0.5 && bush_detail_mode < 0.5) {
        NORMAL_MAP = texture(normal_texture, UV).rgb;
        NORMAL_MAP_DEPTH = normal_strength * (1.0 - clamp(dist_haze * 0.85, 0.0, 0.88));
    } else if (bush_detail_mode > 0.5) {
        float eps = 0.06;
        float b0 = value_noise(v_world_pos.xz * 8.5 + vec2(v_world_pos.y * 5.0));
        float bx = value_noise((v_world_pos.xz + vec2(eps, 0.0)) * 8.5 + vec2(v_world_pos.y * 5.0));
        float bz = value_noise((v_world_pos.xz + vec2(0.0, eps)) * 8.5 + vec2(v_world_pos.y * 5.0));
        vec3 n_pert = normalize(v_world_normal + vec3((b0 - bx) * 2.2, 0.0, (b0 - bz) * 2.2));
        NORMAL = normalize((VIEW_MATRIX * vec4(n_pert, 0.0)).xyz);
    }

    float up_fac = clamp(normalize(v_world_normal).y * 0.5 + 0.5, 0.0, 1.0);
    vec3 hemi_bounce = mix(bounce_tint.rgb, shadow_tint.rgb * 0.90, up_fac);
    EMISSION = surf * hemi_bounce * bounce_lift * (0.75 + 0.25 * v_canopy_mask)
             + aerial_haze_color.rgb * clamp(dist_haze * 0.08 + far_boost * 0.08, 0.0, 0.10)
             + valley_mist_color.rgb * valley_mist * 0.08;
}

void light() {
    float raw_ndotl = dot(NORMAL, LIGHT);
    float wrapped = clamp((raw_ndotl + wrap_amount) / (1.0 + wrap_amount), 0.0, 1.0);
    float shadow_band = smoothstep(0.10, 0.56, wrapped);
    float sun_crest = smoothstep(0.62, 0.92, wrapped);
    float soft_atten = 0.44 + 0.56 * ATTENUATION;
    float lit = clamp((shadow_band * 0.68 + sun_crest * 0.32) * soft_atten, 0.0, 1.0);

    float far_soft = smoothstep(45.0, 150.0, v_cam_dist) * cliff_mode;
    vec3 shd_col = ALBEDO * mix(shadow_tint.rgb, vec3(0.68, 0.78, 0.94), far_soft * 0.55) * LIGHT_COLOR * 0.90;
    vec3 lit_col = ALBEDO * LIGHT_COLOR * 0.96;
    vec3 direct_diff = mix(shd_col, lit_col, lit);

    // Subtle warm sunlit rim on foliage canopies & cliff crests
    float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
    float rim_mask = fresnel * smoothstep(0.24, 0.82, wrapped) * soft_atten * rim_strength * (0.45 + 0.55 * v_canopy_mask);
    vec3 rim_glow = rim_color.rgb * LIGHT_COLOR * rim_mask;

    // Gentle backlit leaf translucency on tree canopies
    float view_back = pow(clamp(dot(-LIGHT, VIEW), 0.0, 1.0), 2.8);
    float sss = view_back * (0.35 + 0.65 * ATTENUATION) * v_canopy_mask * 0.26;
    vec3 trans = ALBEDO * rim_color.rgb * LIGHT_COLOR * sss;

    DIFFUSE_LIGHT += direct_diff + rim_glow + trans;
}
