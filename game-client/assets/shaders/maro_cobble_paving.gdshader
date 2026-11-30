shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell M7 Cobblestone, Flagstone & Stair Paving Shader (Godot 4.7 Forward+)
// Supports 4 surface modes:
//   0 = cobble_road     (organic Voronoi rounded cobbles + warm/cool stone variation + dust/wear)
//   1 = plaza_flagstone (staggered dressed limestone flagstones + clean mortar joints)
//   2 = stone_stair     (wide cut-stone treads + nosing wear highlight)
//   3 = terrace_stone   (rustic terrace pavers + subtle crevice moss/dust)

uniform int surface_mode : hint_range(0, 3) = 0;

uniform bool use_albedo_tex = false;
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float texture_blend : hint_range(0.0, 1.0) = 0.28;
uniform float tex_uv_scale : hint_range(0.05, 2.0) = 0.28;

uniform vec4 cobble_warm_color : source_color = vec4(0.70, 0.61, 0.49, 1.0);
uniform vec4 cobble_cool_color : source_color = vec4(0.57, 0.54, 0.49, 1.0);
uniform vec4 flagstone_light_color : source_color = vec4(0.79, 0.72, 0.60, 1.0);
uniform vec4 flagstone_warm_color : source_color = vec4(0.67, 0.58, 0.46, 1.0);
uniform vec4 stair_stone_color : source_color = vec4(0.68, 0.60, 0.49, 1.0);
uniform vec4 mortar_color : source_color = vec4(0.45, 0.39, 0.32, 1.0);
uniform vec4 curb_wear_color : source_color = vec4(0.75, 0.68, 0.57, 1.0);

uniform float mortar_width : hint_range(0.02, 0.25) = 0.036;
uniform float normal_strength : hint_range(0.0, 1.0) = 0.24;
uniform float stone_roughness : hint_range(0.2, 1.0) = 0.74;
uniform float mortar_roughness : hint_range(0.5, 1.0) = 0.94;

varying vec3 v_world_pos;
varying vec3 v_world_normal;

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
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
    for (int k = 0; k < 3; k++) {
        v += amp * value_noise(p);
        p = p * 2.04 + vec2(13.7, 29.1);
        amp *= 0.5;
    }
    return v;
}

// Returns vec3(edge_dist, cell_id_hash, dome_height)
vec3 voronoi_cobble(vec2 p) {
    vec2 n = floor(p);
    vec2 f = fract(p);

    float d1 = 8.0;
    float d2 = 8.0;
    vec2 best_cell = vec2(0.0);

    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(n + g);
            vec2 r = g + (0.18 + 0.64 * o) - f;
            float d = dot(r, r);
            if (d < d1) {
                d2 = d1;
                d1 = d;
                best_cell = n + g;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    float edge = sqrt(d2) - sqrt(d1);
    float dome = clamp(1.0 - sqrt(d1) * 1.15, 0.0, 1.0);
    return vec3(edge, hash21(best_cell), dome);
}

// Staggered ashlar / flagstone blocks. Returns vec3(edge_dist, cell_id_hash, bevel_height)
vec3 ashlar_blocks(vec2 p, vec2 block_scale) {
    vec2 q = p / block_scale;
    float row = floor(q.y);
    float stagger = mod(row, 2.0) * 0.5 + (hash21(vec2(row, 17.3)) - 0.5) * 0.16;
    q.x += stagger;
    vec2 cell = floor(q);
    vec2 f = fract(q);
    // Subtle per-stone size jitter
    float jx = (hash21(cell + vec2(3.1, 7.7)) - 0.5) * 0.06;
    float jy = (hash21(cell + vec2(9.2, 2.4)) - 0.5) * 0.06;
    float dx = min(f.x, 1.0 - f.x) * block_scale.x + jx;
    float dy = min(f.y, 1.0 - f.y) * block_scale.y + jy;
    float edge = min(dx, dy);
    float bevel = smoothstep(0.0, 0.14, edge);
    return vec3(edge, hash21(cell), bevel);
}

float eval_height(vec2 wp, int mode) {
    if (mode == 0) {
        vec2 warp = vec2(value_noise(wp * 2.1), value_noise(wp * 2.1 + vec2(9.1, 4.7))) - 0.5;
        vec3 v = voronoi_cobble(wp * 2.85 + warp * 0.22);
        return smoothstep(0.0, mortar_width * 1.6, v.x) * (0.65 + 0.35 * v.z);
    } else if (mode == 1) {
        vec3 b = ashlar_blocks(wp, vec2(1.05, 0.72));
        return smoothstep(0.0, mortar_width * 1.1, b.x) * (0.75 + 0.25 * b.z);
    } else if (mode == 2) {
        vec3 b = ashlar_blocks(wp, vec2(0.95, 0.52));
        return smoothstep(0.0, mortar_width * 0.85, b.x) * (0.68 + 0.32 * b.z);
    } else {
        vec3 b = ashlar_blocks(wp, vec2(1.30, 0.88));
        return smoothstep(0.0, mortar_width * 1.25, b.x) * (0.72 + 0.28 * b.z);
    }
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec2 wp = v_world_pos.xz;
    // If surface is steeply vertical (e.g., stair riser or curb side), use triplanar-like XY/ZY mix
    float up_factor = clamp(abs(v_world_normal.y), 0.0, 1.0);
    vec2 side_uv = abs(v_world_normal.x) > abs(v_world_normal.z) ? v_world_pos.zy : v_world_pos.xy;
    vec2 p = mix(side_uv, wp, smoothstep(0.35, 0.75, up_factor));

    float macro_var = fbm3(p * 0.18);
    float patina_var = fbm3(p * 0.075 + vec2(37.4, -21.9));
    float micro_grain = value_noise(p * 9.5);

    vec3 stone_data;
    vec3 stone_col;
    float stone_mask;

    if (surface_mode == 0) {
        // 0: Cobble Road — human-scale weathered storybook cobblestones with warm sandstone variation
        vec2 warp = vec2(value_noise(p * 2.1), value_noise(p * 2.1 + vec2(9.1, 4.7))) - 0.5;
        stone_data = voronoi_cobble(p * 2.85 + warp * 0.22);
        stone_mask = smoothstep(mortar_width * 0.65, mortar_width * 1.85, stone_data.x);

        float hue_t = clamp(stone_data.y * 0.72 + macro_var * 0.28 + patina_var * 0.16 - 0.14, 0.0, 1.0);
        stone_col = mix(cobble_cool_color.rgb, cobble_warm_color.rgb, hue_t);
        // Crown highlight + micro limestone speckles + soft worn dust/moss patches
        stone_col *= mix(0.84, 1.12, stone_data.z * 0.68 + micro_grain * 0.32);
        float road_patina = smoothstep(0.48, 0.84, fbm3(p * 0.06 + vec2(-19.4, 11.2)));
        float outer_ring_blend = smoothstep(55.0, 145.0, length(v_world_pos.xz));
        stone_col = mix(stone_col, stone_col * vec3(0.88, 0.86, 0.80), road_patina * 0.36);
        stone_col = mix(stone_col, stone_col * vec3(0.90, 0.89, 0.84), outer_ring_blend * 0.26);
    } else if (surface_mode == 1) {
        // 1: Plaza Flagstone — warm honey-travertine slab variation + subtle dust/moss patina
        stone_data = ashlar_blocks(p, vec2(1.05, 0.72));
        stone_mask = smoothstep(mortar_width * 0.40, mortar_width * 1.25, stone_data.x);

        float hue_t = clamp(stone_data.y * 0.64 + macro_var * 0.30 + patina_var * 0.18 - 0.12, 0.0, 1.0);
        stone_col = mix(flagstone_warm_color.rgb, flagstone_light_color.rgb, hue_t);
        stone_col *= mix(0.92, 1.07, stone_data.z * 0.58 + micro_grain * 0.42);
        // Broad stone-slab tone shifts, sun-bleached dust & organic moss patches breaking up large plaza/stair expanses
        float cool_slab_patch = smoothstep(0.42, 0.78, patina_var);
        float warm_patina = smoothstep(0.46, 0.80, fbm3(p * 0.14 + vec2(-15.2, 28.6)));
        float wheel_wear = smoothstep(0.54, 0.86, fbm3(p * 0.045 + vec2(9.1, -13.7)));
        stone_col = mix(stone_col, stone_col * vec3(0.86, 0.88, 0.94), cool_slab_patch * 0.40);
        stone_col = mix(stone_col, vec3(0.48, 0.44, 0.34), warm_patina * 0.38);
        stone_col = mix(stone_col, stone_col * vec3(1.06, 1.02, 0.93), wheel_wear * 0.24);
    } else if (surface_mode == 2) {
        // 2: Stone Stair — high-contrast cut-stone treads & bevel edges for 20-70 m readability
        stone_data = ashlar_blocks(p, vec2(0.95, 0.52));
        stone_mask = smoothstep(mortar_width * 0.34, mortar_width * 1.15, stone_data.x);

        float hue_t = clamp(stone_data.y * 0.68 + macro_var * 0.28, 0.0, 1.0);
        stone_col = mix(stair_stone_color.rgb * 0.84, stair_stone_color.rgb * 1.06, hue_t);
        // Softened step-block bevel contrast without harsh dark grid lines
        float bevel_contrast = pow(stone_data.z, 1.35);
        stone_col *= mix(0.92, 1.07, bevel_contrast * 0.80 + micro_grain * 0.20);
        float edge_wear = smoothstep(0.68, 0.98, up_factor) * smoothstep(0.45, 0.88, macro_var);
        stone_col = mix(stone_col, curb_wear_color.rgb * 0.88, edge_wear * 0.20);
    } else {
        // 3: Terrace Stone
        stone_data = ashlar_blocks(p, vec2(1.42, 0.96));
        stone_mask = smoothstep(mortar_width * 0.50, mortar_width * 1.40, stone_data.x);

        float hue_t = clamp(stone_data.y * 0.75 + macro_var * 0.30, 0.0, 1.0);
        stone_col = mix(cobble_cool_color.rgb * 1.05, flagstone_light_color.rgb, hue_t);
        stone_col *= mix(0.88, 1.08, micro_grain);
    }

    // Optional albedo texture overlay (e.g., m7_road_cobble.png or m7_plaza_flagstone.png)
    if (use_albedo_tex) {
        vec3 tex_col = texture(albedo_tex, p * tex_uv_scale).rgb;
        // Modulate procedural stone colors with tiled texture detail without washing out stair or paving contrast
        float tex_gain = (surface_mode == 2) ? 0.96 : 1.05;
        stone_col = mix(stone_col, stone_col * tex_col * tex_gain, texture_blend);
    }

    // Curb / slope edge wear (for stairs, shade vertical risers darker so treads pop from afar)
    float curb_mask = 1.0 - smoothstep(0.55, 0.90, up_factor);
    if (surface_mode == 2) {
        float riser_mask = 1.0 - smoothstep(0.45, 0.92, up_factor);
        stone_col = mix(stone_col, stair_stone_color.rgb * 0.48, riser_mask * 0.82);
    } else {
        stone_col = mix(stone_col, curb_wear_color.rgb * 0.92, curb_mask * 0.30);
    }

    // Warm buff / sandstone mortar with subtle dusty / moss patina
    vec3 seam_col = mortar_color.rgb * mix(0.90, 1.12, micro_grain);
    if (surface_mode == 1) {
        float plaza_moss = smoothstep(0.52, 0.84, patina_var);
        seam_col = mix(seam_col, vec3(0.35, 0.39, 0.27), plaza_moss * 0.42);
    } else if (surface_mode == 2) {
        seam_col *= 0.72;
    } else if (surface_mode == 3) {
        float moss = smoothstep(0.58, 0.85, macro_var);
        seam_col = mix(seam_col, vec3(0.24, 0.34, 0.19), moss * 0.40);
    }

    vec3 final_albedo = mix(seam_col, stone_col, stone_mask);

    // Analytic height gradient for crisp stone-joint normal relief (view-space NORMAL)
    if (normal_strength > 0.001 && up_factor > 0.45) {
        float eps = 0.025;
        float hx0 = eval_height(p - vec2(eps, 0.0), surface_mode);
        float hx1 = eval_height(p + vec2(eps, 0.0), surface_mode);
        float hz0 = eval_height(p - vec2(0.0, eps), surface_mode);
        float hz1 = eval_height(p + vec2(0.0, eps), surface_mode);
        float gx = (hx1 - hx0) / (2.0 * eps);
        float gz = (hz1 - hz0) / (2.0 * eps);
        vec3 perturbed_world = normalize(v_world_normal + vec3(-gx, 0.0, -gz) * (normal_strength * 0.18));
        vec3 perturbed_view = normalize((VIEW_MATRIX * vec4(perturbed_world, 0.0)).xyz);
        NORMAL = normalize(mix(NORMAL, perturbed_view, up_factor * 0.85));
    }

    ALBEDO = final_albedo;
    ROUGHNESS = mix(mortar_roughness, stone_roughness, stone_mask);
    METALLIC = 0.02;
    SPECULAR = mix(0.14, 0.42, stone_mask);
}
