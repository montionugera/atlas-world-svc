shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Maro Bell Clean Kit — Townhouse Window Glazing & Lantern Glass Shader (Godot 4.7 Forward+)
// Deep cool indigo glazing + soft sky Fresnel reflection + subtle warm interior candle depth (zero flat yellow slabs!).

uniform vec4 deep_indigo_color : source_color = vec4(0.04, 0.08, 0.18, 1.0);
uniform vec4 sky_reflect_color : source_color = vec4(0.32, 0.52, 0.76, 1.0);
uniform vec4 candle_warm_color : source_color = vec4(0.86, 0.52, 0.18, 1.0);
uniform float candle_strength : hint_range(0.0, 1.2) = 0.28; // ~0.24-0.26 townhouse, ~0.62 lantern panes
uniform float fresnel_power : hint_range(1.0, 6.0) = 3.2;
uniform float fresnel_strength : hint_range(0.0, 1.0) = 0.72;
uniform float fresnel_base : hint_range(0.0, 0.6) = 0.28;
uniform float roughness_val : hint_range(0.02, 0.4) = 0.09;
uniform float emission_cap : hint_range(0.0, 3.0) = 0.18; // ~0.16 townhouse, ~1.65 lantern glass
uniform float is_lantern_pane : hint_range(0.0, 1.0) = 0.0; // 1.0 enables centered warm flame core gradient

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec3 v_local_pos;

void vertex() {
    v_local_pos = VERTEX;
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec3 n_view = normalize(NORMAL);
    vec3 v_dir = normalize(VIEW);
    float fresnel = pow(1.0 - clamp(dot(n_view, v_dir), 0.0, 1.0), fresnel_power);

    // Subtle world-space sky-vs-horizon reflection gradient
    vec3 refl_world = normalize((INV_VIEW_MATRIX * vec4(reflect(-v_dir, n_view), 0.0)).xyz);
    float sky_up = smoothstep(-0.15, 0.65, refl_world.y);
    vec3 sky_col = mix(sky_reflect_color.rgb * 0.78, sky_reflect_color.rgb * 1.15, sky_up);

    float pane_u = fract(UV.x);
    float pane_v = fract(UV.y);

    // Per-window subtle variation seed from world position
    float win_seed = fract(sin(dot(floor(v_world_pos.xz * 0.35 + vec2(0.5)), vec2(12.9898, 78.233))) * 43758.5453);

    float inner_warmth = 0.0;
    float out_alpha = 1.0;
    float flame_core = 0.0;
    float diag_glint = 0.0;

    if (is_lantern_pane >= 0.5) {
        // Hexagonal lantern pane: view-centered Fresnel + VCOL thermal gradient so inner flame shines through
        float ndotv_l = clamp(dot(n_view, v_dir), 0.0, 1.0);
        float warm_zone = smoothstep(-0.15, 0.42, COLOR.r - COLOR.b);
        flame_core = smoothstep(0.14, 0.86, pow(ndotv_l, 1.35) * (0.52 + 0.48 * warm_zone));
        inner_warmth = clamp(0.38 + 0.62 * flame_core, 0.0, 1.0);
        out_alpha = mix(0.34, 0.68, fresnel * 0.55 + (1.0 - flame_core) * 0.45);
    } else {
        // Architectural townhouse glazing: cool indigo upper pane + soft lower-center hearth depth
        float horiz_center = 0.55 + 0.45 * sin(pane_u * 3.14159265);
        float vert_depth = smoothstep(0.92, 0.14, pane_v);
        float world_y_grad = 1.0 - smoothstep(0.10, 0.90, fract(v_world_pos.y * 0.55));
        float depth_grad = mix(vert_depth * horiz_center, world_y_grad * horiz_center, 0.35);
        inner_warmth = clamp(depth_grad * (0.62 + 0.48 * win_seed), 0.0, 1.0);
        diag_glint = smoothstep(0.60, 0.88, sin((pane_u * 1.35 + pane_v * 0.85) * 3.14159265)) * 0.18;
        out_alpha = 1.0;
    }

    vec3 edge_col = deep_indigo_color.rgb;
    float f_str = is_lantern_pane >= 0.5 ? fresnel_strength * 0.28 : fresnel_strength;
    vec3 base_glass = mix(edge_col, candle_warm_color.rgb, clamp(inner_warmth * candle_strength, 0.0, 1.0));
    float refl_fac = is_lantern_pane >= 0.5
        ? clamp(fresnel * f_str, 0.0, 0.90)
        : clamp(fresnel_base * (1.0 - pane_v * 0.55) + fresnel * f_str + diag_glint, 0.0, 0.90);
    ALBEDO = mix(base_glass, sky_col, refl_fac);
    ALPHA = out_alpha;
    ROUGHNESS = roughness_val;
    METALLIC = 0.15;
    SPECULAR = 0.90;
    CLEARCOAT = 0.85;
    CLEARCOAT_ROUGHNESS = 0.05;
    EMISSION = is_lantern_pane >= 0.5
        ? candle_warm_color.rgb * (0.55 + 0.95 * flame_core) * emission_cap
        : candle_warm_color.rgb * (inner_warmth * emission_cap);
}
