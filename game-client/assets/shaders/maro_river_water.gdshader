shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell M4 Stylized River Water Shader (Godot 4 Forward+)
// Self-contained procedural GLSL FBM waves, UV/world-space depth & cutwater pier foam, and time_offset animation.

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D screen_tex : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform sampler2D normal_a : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D normal_b : hint_normal, repeat_enable, filter_linear_mipmap;
uniform sampler2D foam_noise : repeat_enable, filter_linear_mipmap;

uniform vec4 shallow_color : source_color = vec4(0.09, 0.40, 0.46, 1.0);
uniform vec4 deep_color : source_color = vec4(0.02, 0.15, 0.26, 1.0);
uniform vec4 foam_color : source_color = vec4(0.88, 0.98, 0.95, 1.0);

uniform float deep_distance : hint_range(0.5, 10.0) = 3.2;
uniform float foam_distance : hint_range(0.05, 2.0) = 0.45;
uniform float flow_speed : hint_range(0.01, 1.0) = 0.25;
uniform float normal_strength : hint_range(0.0, 1.0) = 0.35;
uniform float ripple_scale : hint_range(0.5, 20.0) = 5.0;
uniform float water_opacity : hint_range(0.1, 1.0) = 0.97;
uniform float sparkle_strength : hint_range(0.0, 1.0) = 0.24;
uniform float refraction_strength : hint_range(0.0, 0.1) = 0.008;
uniform float time_offset = 0.0;

varying vec3 v_world_pos;

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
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

float fbm(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    for (int k = 0; k < 3; k++) {
        v += amp * pnoise(p);
        p = p * 2.03 + vec2(17.1, 31.7);
        amp *= 0.5;
    }
    return v;
}

void fragment() {
    float t = TIME + time_offset;
    vec3 world_pos = v_world_pos;

    // 1. World-space flow-aligned ripple coordinates (West->East along +X, ~0.20..0.32 m^-1 world scale)
    float ws = ripple_scale * 0.044;
    vec2 flow_uv1 = vec2(world_pos.x * ws - t * flow_speed * 2.4, world_pos.z * ws * 1.15);
    vec2 flow_uv2 = vec2(world_pos.x * ws * 1.40 - t * flow_speed * 1.85, world_pos.z * ws * 1.50 + t * flow_speed * 0.42);

    // 2. Self-contained procedural FBM wave normal perturbation
    float h_c = fbm(flow_uv1 * 2.2) * 0.6 + fbm(flow_uv2 * 2.6) * 0.4;
    float h_x = fbm((flow_uv1 + vec2(0.08, 0.0)) * 2.2) * 0.6 + fbm((flow_uv2 + vec2(0.08, 0.0)) * 2.6) * 0.4;
    float h_y = fbm((flow_uv1 + vec2(0.0, 0.08)) * 2.2) * 0.6 + fbm((flow_uv2 + vec2(0.0, 0.08)) * 2.6) * 0.4;
    vec3 proc_normal = normalize(vec3((h_c - h_x) * 3.5, (h_c - h_y) * 3.5, 1.0));
    NORMAL = normalize(mix(NORMAL, proc_normal, normal_strength));

    // 3. Cross-channel bank distance (UV.y = 0.0 South bank, 1.0 North bank, 0.5 center thalweg)
    float bank_dist = min(UV.y, 1.0 - UV.y);

    // World-space proximity to BR01 Bridge Cutwater Piers (Z = 231.7m & 218.3m, X in [-11.0, +11.0])
    float pier1_dz = abs(world_pos.z - 231.7);
    float pier2_dz = abs(world_pos.z - 218.3);
    float pier_dz = min(pier1_dz, pier2_dz);
    float pier_dx = max(0.0, abs(world_pos.x) - 9.2);
    float pier_dist = length(vec2(pier_dx, pier_dz));

    // Downstream tapered V-wake plumes behind the 2 cutwater piers (<= 12 m downstream)
    float wake_x = smoothstep(-1.0, 2.5, world_pos.x) * (1.0 - smoothstep(4.0, 16.0, world_pos.x));
    float wake_z_width = mix(1.8, 0.35, clamp((world_pos.x - 8.0) / 14.0, 0.0, 1.0));
    float wake_z = 1.0 - smoothstep(wake_z_width * 0.25, wake_z_width, pier_dz);
    float wake_turbulence = wake_x * wake_z;

    // Spatial flow-energy noise (shared for shoreline warp & pockets)
    float plunge_west = 1.0 - smoothstep(6.0, 22.0, length(world_pos.xz - vec2(-241.5, 10.0)));
    float plunge_east = 1.0 - smoothstep(6.0, 22.0, length(world_pos.xz - vec2(250.0, -12.0)));
    float plunge_north = 1.0 - smoothstep(6.0, 22.0, length(world_pos.xz - vec2(-255.0, -165.0)));
    float plunge_zone = max(plunge_west, max(plunge_east, plunge_north));
    float f_noise = fbm(world_pos.xz * 0.34 + vec2(-t * 0.42, t * 0.15));
    float bank_warp_macro = fbm(world_pos.xz * 0.08 + vec2(3.1, -5.7));
    float bank_pocket_noise = smoothstep(0.30, 0.66, fbm(vec2(world_pos.x * 0.28 - t * 0.32, world_pos.z * 0.22)));
    float bank_pocket_mask = smoothstep(0.74, 0.95, bank_pocket_noise);

    // 4. Depth factor: noise-warped organic transition from muted shallow teal to deep river teal
    float warped_bank_dist = bank_dist + (f_noise - 0.5) * 0.08 + (bank_warp_macro - 0.5) * 0.06;
    float uv_depth = smoothstep(0.02, 0.42, warped_bank_dist);
    // Tight organic pier collar & scour shelves (prevents oversized bright disc under bridge arches)
    float pier_collar = (1.0 - smoothstep(0.35, 1.45, pier_dist)) * (0.45 + 0.55 * f_noise);
    float pier_shallow_shelf = 1.0 - smoothstep(0.6, 2.2, pier_dist);
    float depth_factor = clamp(uv_depth * (1.0 - pier_shallow_shelf * 0.78), 0.0, 1.0);

    float shallow_riffle = (1.0 - smoothstep(0.015, 0.08, bank_dist)) * bank_pocket_mask * 0.14;
    float flow_energy = clamp(max(pier_collar * 0.90, max(wake_turbulence * 0.95, max(plunge_zone * 0.85, shallow_riffle))), 0.0, 1.0);

    // 5. Subtle Intermittent Shoreline Pockets, Cutwater Pier & Downstream Wake Foam
    float bank_width = clamp(0.0025 + (f_noise - 0.5) * 0.002, 0.001, 0.004);
    float bank_raw = 1.0 - smoothstep(0.0005, bank_width, bank_dist);
    float bank_foam = bank_raw * bank_pocket_mask * 0.35;

    float pier_foam = smoothstep(0.28, 0.70, pier_collar + (f_noise - 0.45) * 0.45);
    float wake_foam = smoothstep(0.55, 0.85, wake_turbulence * f_noise * 1.4);
    float foam_edge = clamp(max(bank_foam, max(pier_foam, wake_foam)), 0.0, 1.0);

    // 6. Organic 2D FBM wave crests & current ribbons in world XZ (~0.19..0.32 world scale)
    float cell_a = fbm(vec2(world_pos.x * 0.19 - t * 1.05, world_pos.z * 0.24 + h_c * 1.4));
    float cell_b = fbm(vec2(world_pos.x * 0.30 - t * 1.45, world_pos.z * 0.32 - h_c * 1.1));
    float organic_ripple = cell_a * 0.55 + cell_b * 0.45;
    float wave_crest = smoothstep(0.56, 0.80, organic_ripple) * flow_energy * 0.78;

    // Subtle moving current ribbons in calm water
    float calm_current = smoothstep(0.48, 0.74, organic_ripple) * (0.14 + 0.16 * (1.0 - depth_factor));

    // 7. Water color absorption + sky Fresnel specular reflection
    vec3 water_color = mix(shallow_color.rgb, deep_color.rgb, depth_factor);
    water_color = mix(water_color, shallow_color.rgb * 1.05, calm_current);
    water_color = mix(water_color, mix(shallow_color.rgb, foam_color.rgb, 0.58), wave_crest);

    // Subtle screen refraction in shallow shelves without dark riverbed blotches bleeding through
    vec2 refr_uv = SCREEN_UV + proc_normal.xy * refraction_strength * (1.0 - foam_edge);
    vec3 refr_color = texture(screen_tex, refr_uv).rgb;
    float shallow_clarity = (1.0 - depth_factor) * 0.06;
    water_color = mix(water_color, mix(refr_color, shallow_color.rgb, 0.70), shallow_clarity);

    // Sky Fresnel reflection for natural reflective river surface
    float fresnel = pow(1.0 - max(dot(NORMAL, VIEW), 0.0), 4.0) * 0.28;
    vec3 sky_refl = vec3(0.44, 0.68, 0.90);
    water_color = mix(water_color, sky_refl, fresnel * (1.0 - foam_edge));

    // Foam blend
    vec3 final_albedo = mix(water_color, foam_color.rgb, foam_edge);

    // 8. Soft world-XZ sun sparkle glints (~0.3 m gentle highlights without noisy white flecks)
    float sparkle_a = pnoise(world_pos.xz * 1.85 + vec2(-t * 0.78, t * 0.36) + vec2(h_c * 0.9, -h_c * 0.7));
    float sparkle_b = pnoise(world_pos.xz * 1.45 + vec2(-t * 0.45, -t * 0.32) + vec2(11.3, 7.1));
    float sparkle = pow(smoothstep(0.84, 0.98, sparkle_a), 2.0) * smoothstep(0.50, 0.84, sparkle_b) * sparkle_strength * 0.55 * (1.0 - foam_edge);
    final_albedo += vec3(sparkle);

    ALBEDO = final_albedo;
    ROUGHNESS = mix(0.20, 0.65, foam_edge);
    METALLIC = 0.02;
    SPECULAR = mix(0.44, 0.15, foam_edge);
    float shore_edge_alpha = mix(0.76, 0.90, smoothstep(0.0, 0.05, warped_bank_dist));
    float base_alpha = mix(shore_edge_alpha, max(0.97, water_opacity), depth_factor);
    ALPHA = mix(base_alpha, 0.98, max(foam_edge, wave_crest * 0.55));
}
