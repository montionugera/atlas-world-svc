shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell Clean Kit — Unified Painterly Architectural, Timber, Stone & Fabric Shader (Godot 4.7 Forward+)
// Supports baked Blender COLOR.rgb crevice/ground AO + block tinting, dual-scale world-space painterly drift,
// warm sunlit diffuse & cool azure-lavender shadows, restrained Schlick-GGX specular, and SmartCameraOccluder Transparency.

uniform sampler2D albedo_texture : source_color, filter_linear_mipmap_anisotropic, repeat_enable, hint_default_white;
uniform sampler2D normal_texture : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform bool use_normal_map = true;
uniform float normal_scale : hint_range(0.0, 2.0) = 0.55;
uniform vec2 uv_scale = vec2(1.0, 1.0);

uniform vec4 albedo_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float albedo_gamma : hint_range(0.7, 1.4) = 1.0;
uniform float albedo_saturation : hint_range(0.5, 1.6) = 0.96;

// Dual-scale world-space painterly drift (breaks large flat planes & tiling repetition)
uniform float painterly_drift_strength : hint_range(0.0, 0.35) = 0.12;
uniform float painterly_macro_scale : hint_range(0.05, 2.0) = 0.28;
uniform float painterly_meso_scale : hint_range(0.2, 6.0) = 1.35;
uniform float wear_path_strength : hint_range(0.0, 0.4) = 0.0; // >0 for promenade paving worn center line

// Vertex-color AO + per-block/board tinting (COLOR.rgb baked in Blender)
uniform float vcol_strength : hint_range(0.0, 1.5) = 1.0;
uniform float ao_dark_power : hint_range(0.5, 2.0) = 1.0;
uniform float damp_band_height : hint_range(0.0, 1.5) = 0.0; // >0 on fountain base/spill walls
uniform float damp_strength : hint_range(0.0, 0.6) = 0.0;
uniform float river_wetline_strength : hint_range(0.0, 1.0) = 0.0; // >0 darkens riverfront quay/piers in Town (z > 18.0)
uniform float river_wetline_z_min = 18.0;
uniform float river_wetline_y_max = 0.72;

// Roughness & specular restraint (no greasy highlights, no white blowout)
uniform float roughness_base : hint_range(0.1, 1.0) = 0.78;
uniform float roughness_variation : hint_range(0.0, 0.35) = 0.12;
uniform float metallic_val : hint_range(0.0, 1.0) = 0.0;
uniform float specular_val : hint_range(0.0, 1.0) = 0.24;

// Warm sunlit diffuse & cool azure-lavender shadow tint
uniform vec4 shadow_tint : source_color = vec4(0.44, 0.50, 0.82, 1.0);
uniform vec4 sun_tint : source_color = vec4(1.00, 0.96, 0.88, 1.0);
uniform float wrap_amount : hint_range(0.0, 0.8) = 0.20;
uniform float shadow_floor : hint_range(0.0, 0.5) = 0.12;
uniform float edge_highlight_strength : hint_range(0.0, 0.4) = 0.08;
uniform float backlight_strength : hint_range(0.0, 0.6) = 0.0; // >0 for awnings/banners

// Staggered tile-course variation (slate/terracotta) & per-instance awning stripe recolor
uniform float tile_variation_strength : hint_range(0.0, 0.35) = 0.0;
uniform vec2 tile_grid_size = vec2(6.0, 5.0);
uniform float tile_uv_offset_x = 0.47;
uniform bool allow_instance_stripe_recolor = false;
instance uniform float fade_amount : instance_index(0), hint_range(0.0, 1.0) = 0.0;
instance uniform vec3 fade_player_pos : instance_index(1) = vec3(0.0, 0.0, 0.0);
instance uniform vec4 instance_stripe_tint : instance_index(2), source_color = vec4(0.17, 0.35, 0.66, 0.0);

varying vec3 v_world_pos;
varying float v_local_y;
varying float v_cam_dist;

float ign(vec2 frag_xy) {
    return fract(52.9829189 * fract(dot(frag_xy, vec2(0.06711056, 0.00583715))));
}

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 34.5);
    return fract(p.x * p.y);
}

float pnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm2(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 2; k++) {
        v += amp * pnoise(p);
        p = rot * p * 2.03 + vec2(11.3, 19.7);
        amp *= 0.5;
    }
    return v;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_local_y = VERTEX.y;
    v_cam_dist = length(v_world_pos.xz - CAMERA_POSITION_WORLD.xz);
}

void fragment() {
    if (fade_amount > 0.005) {
        float t_dissolve = smoothstep(0.0, 1.0, clamp(fade_amount, 0.0, 1.0)) * 0.75;
        if (ign(FRAGCOORD.xy) < t_dissolve) {
            discard;
        }
    }
    vec2 tiled_uv = UV * uv_scale;
    vec3 tex = texture(albedo_texture, tiled_uv).rgb;
    if (allow_instance_stripe_recolor && instance_stripe_tint.a > 0.01) {
        float stripe_mask = smoothstep(0.26, 0.62, (tex.r - tex.g) / max(tex.r, 0.01));
        float stripe_val = clamp(dot(tex, vec3(0.45, 0.35, 0.20)) / 0.32, 0.72, 1.15);
        tex = mix(tex, instance_stripe_tint.rgb * stripe_val, stripe_mask * instance_stripe_tint.a);
    }
    tex = pow(max(tex, vec3(0.0001)), vec3(albedo_gamma));

    float luma = dot(tex, vec3(0.299, 0.587, 0.114));
    vec3 surf = mix(vec3(luma), tex, albedo_saturation) * albedo_tint.rgb;

    // Smoothly handle meshes with baked VCOL (COLOR.rgb) or no COLOR attribute (defaults to 1.0)
    vec3 safe_vcol = clamp(COLOR.rgb, vec3(0.45), vec3(1.25));
    vec3 vcol_ao = pow(safe_vcol, vec3(ao_dark_power));
    surf *= mix(vec3(1.0), vcol_ao, vcol_strength);

    if (tile_variation_strength > 0.001) {
        float row = floor(tiled_uv.y * tile_grid_size.y);
        float u_shift = tiled_uv.x * tile_grid_size.x - tile_uv_offset_x + 0.5 * mod(row, 2.0);
        vec2 cell = vec2(floor(u_shift), row);
        float t_rnd = hash21(cell);
        float t_rnd2 = hash21(cell + vec2(17.3, 9.1));
        float lum_var = 1.0 + (t_rnd - 0.5) * 2.0 * tile_variation_strength;
        vec3 dust_shift = mix(vec3(0.95, 0.97, 1.04), vec3(1.04, 1.01, 0.96), t_rnd2);
        float row_v = fract(tiled_uv.y * tile_grid_size.y);
        float course_shadow = mix(0.84, 1.0, smoothstep(0.0, 0.14, row_v)) * mix(0.92, 1.0, smoothstep(1.0, 0.90, row_v));
        surf *= lum_var * mix(vec3(1.0), dust_shift, clamp(tile_variation_strength * 3.5, 0.0, 1.0)) * course_shadow;
    }

    // Dual-scale world-space painterly brush drift
    float macro_n = fbm2(v_world_pos.xz * painterly_macro_scale + vec2(v_world_pos.y * 0.22));
    float meso_n = fbm2(v_world_pos.xy * painterly_meso_scale + vec2(v_world_pos.z * 0.70));
    float drift = clamp(macro_n * 0.58 + meso_n * 0.42, 0.0, 1.0);

    float lum_mod = mix(1.0 - painterly_drift_strength, 1.0 + painterly_drift_strength * 0.65, drift);
    vec3 hue_shift = mix(vec3(0.97, 0.99, 1.03), vec3(1.03, 1.00, 0.97), macro_n);
    surf *= lum_mod * mix(vec3(1.0), hue_shift, clamp(painterly_drift_strength * 6.0, 0.0, 1.0));

    float rough_val = roughness_base + (meso_n - 0.5) * roughness_variation;

    // Worn center walk band on promenade cobble paving
    if (wear_path_strength > 0.001) {
        float path_band = 1.0 - smoothstep(1.0, 2.2, abs(v_world_pos.z - 0.5));
        float wear_n = fbm2(v_world_pos.xz * 0.65 + vec2(4.1, -2.3));
        float wear_mask = path_band * smoothstep(0.24, 0.76, wear_n);
        float wear = wear_mask * clamp(wear_path_strength / 0.22, 0.0, 1.5);
        surf *= mix(vec3(1.0), vec3(1.06, 1.03, 0.97), clamp(wear * 0.65, 0.0, 0.35));
        rough_val -= wear_mask * wear_path_strength * 0.45;
    }

    // Damp waterline / spill darkening near local base
    if (damp_band_height > 0.001 && damp_strength > 0.001) {
        float damp_env = 1.0 - smoothstep(0.0, damp_band_height, max(v_local_y, 0.0));
        float damp_f = clamp(damp_env * (0.72 + 0.48 * meso_n) * damp_strength * 2.2, 0.0, 1.0);
        surf *= mix(1.0, 0.74, damp_f);
        rough_val *= mix(1.0, 0.62, damp_f);
    }

    // Riverfront masonry wet shoreline band (restricted to Z > river_wetline_z_min so Asset Zoo is untouched)
    float spec_out = specular_val;
    if (river_wetline_strength > 0.001 && v_world_pos.z > river_wetline_z_min && v_world_pos.y >= -2.8 && v_world_pos.y < river_wetline_y_max) {
        float wet_h = 1.0 - smoothstep(-0.15, river_wetline_y_max, v_world_pos.y + (macro_n - 0.5) * 0.14);
        float wet_f = clamp(wet_h * (0.75 + 0.35 * meso_n) * river_wetline_strength, 0.0, 0.90);
        vec3 wet_tint = mix(vec3(0.56, 0.60, 0.64), vec3(0.44, 0.52, 0.46), smoothstep(0.45, 0.85, macro_n));
        surf *= mix(vec3(1.0), wet_tint, wet_f);
        rough_val = mix(rough_val, 0.24, wet_f * 0.85);
        spec_out = mix(spec_out, 0.42, wet_f * 0.65);
    }

    // Subtle sky-blue aerial perspective ONLY on distant landmarks (aqueduct, far hillside villages)
    float arch_haze = smoothstep(160.0, 410.0, v_cam_dist) * 0.24;
    vec3 arch_haze_col = vec3(0.42, 0.66, 0.92);
    surf = mix(surf, arch_haze_col, arch_haze);

    ALBEDO = clamp(surf, vec3(0.0), vec3(0.96));
    ROUGHNESS = clamp(rough_val, 0.12, 0.96);
    METALLIC = metallic_val;
    SPECULAR = spec_out;

    if (use_normal_map) {
        NORMAL_MAP = texture(normal_texture, tiled_uv).rgb;
        NORMAL_MAP_DEPTH = normal_scale;
    }

    AO = clamp(dot(safe_vcol, vec3(0.3333)), 0.30, 1.0);
    AO_LIGHT_AFFECT = 0.42;

    if (backlight_strength > 0.001) {
        BACKLIGHT = ALBEDO * backlight_strength;
    }
    EMISSION = arch_haze_col * arch_haze * 0.08;
}

void light() {
    float ndotl = dot(NORMAL, LIGHT);
    float wrapped = clamp((ndotl + wrap_amount) / max(1.0 + wrap_amount, 0.001), 0.0, 1.0);
    float lit = smoothstep(0.06, 0.52, wrapped) * (0.10 + 0.90 * clamp(ATTENUATION, 0.0, 1.0));

    // Luminous Genshin/Ghibli sunlit-gold vs rich cool-periwinkle shadow contrast (harmonized with maro_clean_sculpted!)
    vec3 shd_col = ALBEDO * mix(shadow_tint.rgb, vec3(0.34, 0.45, 0.78), 0.50) * 0.46;
    vec3 sun_col = ALBEDO * mix(sun_tint.rgb, vec3(1.04, 0.96, 0.86), 0.54) * 1.12;
    vec3 diff_col = mix(shd_col, sun_col, lit);

    // Subtle sunlit Fresnel edge catch for sculpted chamfers, roof ridges & timber edges
    float ndotv = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
    float edge_fresnel = pow(1.0 - ndotv, 2.8) * smoothstep(0.28, 0.84, lit) * edge_highlight_strength;
    DIFFUSE_LIGHT += (diff_col + ALBEDO * sun_tint.rgb * edge_fresnel) * LIGHT_COLOR;

    // Restrained Schlick-GGX specular highlight capped to prevent chalk/white blowout
    vec3 half_vec = normalize(VIEW + LIGHT);
    float ndoth = max(dot(NORMAL, half_vec), 0.0);
    float raw_ndotl = max(ndotl, 0.0);
    float alpha_r = max(ROUGHNESS * ROUGHNESS, 0.04);
    float a2 = alpha_r * alpha_r;
    float denom = ndoth * ndoth * (a2 - 1.0) + 1.0;
    float ggx_d = a2 / (3.14159265 * max(denom * denom, 0.0001));
    float fresnel_schlick = mix(0.04, 1.0, pow(1.0 - max(dot(half_vec, VIEW), 0.0), 5.0));
    float spec_scale = specular_val * (1.0 - ROUGHNESS * 0.72);
    float spec_intensity = min(ggx_d * fresnel_schlick * raw_ndotl * spec_scale * 0.34, 0.22);
    SPECULAR_LIGHT += LIGHT_COLOR * spec_intensity * clamp(ATTENUATION, 0.0, 1.0);
}
