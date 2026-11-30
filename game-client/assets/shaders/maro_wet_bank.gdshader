shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Maro Bell M4 Wet-Edge Bank Stone Transition Shader (Godot 4 Forward+)
// Implements gpt-m1-m7-engineering-standard-2026-11-16.md Section C5:
//   - Continuous darkening and saturation increase on masonry/rock near the -2.55m waterline
//   - Reduced roughness (0.20 vs 0.82) for damp sheen
//   - Procedural noise-perturbed wet/dry transition line preventing artificial horizontal seams

uniform vec4 dry_stone_color : source_color = vec4(0.56, 0.52, 0.45, 1.0);
uniform vec4 wet_stone_color : source_color = vec4(0.18, 0.19, 0.18, 1.0);
uniform vec4 moss_tint_color : source_color = vec4(0.20, 0.38, 0.18, 1.0);

uniform float wetness_height : hint_range(0.1, 1.0) = 0.42;
uniform float wet_roughness : hint_range(0.05, 0.5) = 0.12;
uniform float dry_roughness : hint_range(0.5, 1.0) = 0.86;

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
        p = p * 2.03 + vec2(15.2, 27.8);
        amp *= 0.5;
    }
    return v;
}

void fragment() {
    // M4_WetBankBand_North/South have inverted UV.y (1.0 at -2.85m, 0.0 at -0.40m); use world Y directly.
    // 0.0 = -2.85m submerged base, 0.12 = -2.55m waterline, 0.66 = -1.23m ledge, 1.0 = -0.40m top
    float norm_h = clamp((v_world_pos.y + 2.85) / 2.45, 0.0, 1.0);
    float n_macro = fbm(vec2(UV.x * 9.0, norm_h * 3.5));
    float n_seepage = fbm(vec2(UV.x * 28.0, norm_h * 2.2));
    float block_grain = pnoise(vec2(UV.x * 42.0, norm_h * 14.0));

    float perturbed_height = norm_h + (n_macro - 0.5) * 0.22 + (n_seepage - 0.5) * 0.12;

    // Strong capillary dampness below waterline + irregular splashed stone stain above
    float soaked_band = 1.0 - smoothstep(0.14, 0.30, perturbed_height);
    float damp_stain = 1.0 - smoothstep(0.22, wetness_height, perturbed_height);
    float wet_factor = clamp(soaked_band * 0.68 + damp_stain * 0.52, 0.0, 1.0);

    // Organic tidal moss & algae pockets in stone crevices near the waterline
    float moss_band = smoothstep(0.10, 0.26, perturbed_height) * (1.0 - smoothstep(0.32, 0.58, perturbed_height));
    float moss_factor = moss_band * smoothstep(0.38, 0.72, n_macro * 0.6 + n_seepage * 0.4);

    vec3 dry_col = dry_stone_color.rgb * mix(0.88, 1.08, block_grain);
    vec3 wet_col = wet_stone_color.rgb * mix(0.82, 1.12, block_grain);
    vec3 base_color = mix(dry_col, wet_col, wet_factor);
    base_color = mix(base_color, moss_tint_color.rgb, moss_factor * 0.62);

    ALBEDO = base_color;
    ROUGHNESS = mix(dry_roughness, wet_roughness, wet_factor);
    METALLIC = 0.03;
    SPECULAR = mix(0.18, 0.68, wet_factor);
}
