shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Linde Glaze M4 Porcelain, Delft Tile, Cobalt Glaze, Kiln Brick & Architectural Craft Shader (Godot 4.7 Forward+)
// R3 polish: crisp glossy ceramic specular/clearcoat contrast vs matte stone, cool periwinkle soffit bounce,
// rich sapphire cobalt roof glints, and warm soot-weathered fired kiln masonry.

uniform int surface_mode : hint_range(0, 8) = 0;
uniform bool use_albedo_tex = false;
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;

uniform vec4 base_color : source_color = vec4(0.95, 0.93, 0.88, 1.0);
uniform vec4 porcelain_ivory : source_color = vec4(0.97, 0.95, 0.90, 1.0);
uniform vec4 cool_shadow_tint : source_color = vec4(0.74, 0.82, 0.96, 1.0);
uniform vec4 warm_sun_tint : source_color = vec4(1.00, 0.97, 0.90, 1.0);
uniform vec4 cobalt_mid_color : source_color = vec4(0.21, 0.41, 0.68, 1.0);
uniform vec4 cobalt_deep_color : source_color = vec4(0.13, 0.27, 0.51, 1.0);
uniform vec4 kiln_warm_color : source_color = vec4(0.62, 0.37, 0.27, 1.0);
uniform vec4 kiln_soot_color : source_color = vec4(0.24, 0.20, 0.18, 1.0);
uniform vec4 gold_tint_color : source_color = vec4(0.86, 0.68, 0.28, 1.0);
uniform vec4 hearth_core_color : source_color = vec4(1.00, 0.76, 0.34, 1.0);
uniform vec4 hearth_edge_color : source_color = vec4(0.95, 0.34, 0.06, 1.0);

uniform float clearcoat_strength : hint_range(0.0, 1.0) = 0.92;
uniform float base_roughness : hint_range(0.04, 1.0) = 0.16;
uniform float base_metallic : hint_range(0.0, 1.0) = 0.0;
uniform float time_offset = 0.0;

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
        p = rot * p * 2.05 + vec2(13.7, 29.1);
        amp *= 0.5;
    }
    return v;
}

vec2 get_wall_uv(vec3 wp, vec3 wn) {
    vec3 an = abs(wn);
    if (an.y > max(an.x, an.z) * 1.15) {
        return wp.xz;
    }
    return an.x > an.z ? wp.zy : wp.xy;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    float t = TIME + time_offset;
    vec3 wn = normalize(v_world_normal);
    vec2 p = get_wall_uv(v_world_pos, wn);

    vec3 tex_col = base_color.rgb;
    float tex_grad_x = 0.0;
    float tex_grad_y = 0.0;
    if (use_albedo_tex) {
        tex_col = texture(albedo_tex, UV).rgb;
        float du = 0.004;
        float lum_r = dot(texture(albedo_tex, UV + vec2(du, 0.0)).rgb, vec3(0.3, 0.59, 0.11));
        float lum_l = dot(texture(albedo_tex, UV - vec2(du, 0.0)).rgb, vec3(0.3, 0.59, 0.11));
        float lum_u = dot(texture(albedo_tex, UV + vec2(0.0, du)).rgb, vec3(0.3, 0.59, 0.11));
        float lum_d = dot(texture(albedo_tex, UV - vec2(0.0, du)).rgb, vec3(0.3, 0.59, 0.11));
        tex_grad_x = lum_l - lum_r;
        tex_grad_y = lum_d - lum_u;
    }

    float macro_n = fbm3(v_world_pos.xz * 0.14 + vec2(v_world_pos.y * 0.16));
    float fine_n = value_noise(p * 4.5 + vec2(v_world_pos.y * 1.8));
    float fresnel = pow(1.0 - max(dot(NORMAL, VIEW), 0.0), 2.6);

    vec3 out_albedo = tex_col;
    float out_rough = base_roughness;
    float out_metal = base_metallic;
    float out_spec = 0.55;
    float out_clearcoat = 0.0;
    float out_cc_rough = 0.08;
    float out_ao = 1.0;
    vec3 out_emission = vec3(0.0);
    vec3 out_backlight = vec3(0.0);

    if (surface_mode == 0) {
        // 0: High-Gloss Glazed Ivory Porcelain (#F7F3E9) with cool periwinkle soffit shadow, subtle ceramic ashlar relief & sharp clearcoat sheen
        float up_lit = smoothstep(-0.40, 0.72, wn.y);
        vec3 warm_porcelain = mix(tex_col, tex_col * porcelain_ivory.rgb * 1.02, 0.55);
        warm_porcelain *= mix(0.92, 1.02, macro_n * 0.65 + fine_n * 0.35);
        warm_porcelain *= mix(cool_shadow_tint.rgb, warm_sun_tint.rgb, up_lit * 0.72 + 0.24);
        // Subtle architectural masonry courses on broad flat walls so cottages/workshops read crafted rather than flat white
        float wall_face = 1.0 - smoothstep(0.35, 0.78, abs(wn.y));
        float row_line = 1.0 - smoothstep(0.02, 0.08, abs(fract(v_world_pos.y * 1.45) - 0.5));
        float col_shift = floor(v_world_pos.y * 1.45) * 0.5;
        float col_line = 1.0 - smoothstep(0.015, 0.06, abs(fract((p.x) * 0.72 + col_shift) - 0.5));
        float course_seam = clamp(max(row_line, col_line), 0.0, 1.0) * wall_face;
        warm_porcelain = mix(warm_porcelain, warm_porcelain * vec3(0.84, 0.82, 0.79), course_seam * 0.42);
        // Distinct glazed ceramic Fresnel sky gleam on curved domes, columns & archivolts
        warm_porcelain = mix(warm_porcelain, vec3(0.96, 0.97, 0.99), fresnel * 0.22);

        if (use_albedo_tex) {
            vec3 an = abs(wn);
            vec3 tang_delta = (an.y > max(an.x, an.z) * 1.15)
                ? vec3(tex_grad_x, 0.0, tex_grad_y)
                : (an.x > an.z ? vec3(0.0, tex_grad_y, tex_grad_x) : vec3(tex_grad_x, tex_grad_y, 0.0));
            NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tang_delta * 0.42, 0.0)).xyz);
        }

        out_albedo = warm_porcelain;
        out_rough = mix(0.22, 0.14, macro_n) + course_seam * 0.18;
        out_spec = 0.86;
        out_clearcoat = clearcoat_strength * (1.0 - course_seam * 0.45);
        out_cc_rough = 0.06;
        out_ao = mix(0.68, 1.0, up_lit) * (1.0 - course_seam * 0.16);
    } else if (surface_mode == 1) {
        // 1: Glossy Sapphire-Cobalt Ceramic Glaze with crisp scalloped shingle courses & sky Fresnel sheen
        vec2 sh_uv = vec2((v_world_pos.x + v_world_pos.z) * 1.65, v_world_pos.y * 2.40);
        float sh_row = floor(sh_uv.y);
        float ux = fract(sh_uv.x + mod(sh_row, 2.0) * 0.5) - 0.5;
        float uy = fract(sh_uv.y);
        float scallop = length(vec2(ux * 1.12, max(0.0, 0.85 - uy)));
        float shingle_groove = 1.0 - smoothstep(0.02, 0.11, abs(scallop - 0.56));
        float shingle_rim = smoothstep(0.38, 0.50, scallop) * (1.0 - smoothstep(0.50, 0.58, scallop));
        float tile_var = hash21(vec2(floor(sh_uv.x + mod(sh_row, 2.0) * 0.5), sh_row));

        float tile_lum = dot(tex_col, vec3(0.3, 0.59, 0.11));
        vec3 restrained_blue = mix(cobalt_deep_color.rgb, cobalt_mid_color.rgb, smoothstep(0.18, 0.82, macro_n * 0.55 + tile_var * 0.45));
        vec3 glazed = use_albedo_tex
            ? mix(tex_col * vec3(0.94, 1.00, 0.90), restrained_blue * (0.68 + tile_lum * 0.86), 0.42)
            : restrained_blue * mix(0.86, 1.12, tile_var * 0.65 + fine_n * 0.35);
        glazed = mix(glazed, glazed * vec3(0.46, 0.54, 0.72), shingle_groove * 0.55);
        glazed = mix(glazed, vec3(0.48, 0.76, 0.98), shingle_rim * 0.34);
        glazed = mix(glazed, vec3(0.66, 0.84, 0.98), fresnel * 0.36);

        vec3 an = abs(wn);
        float sh_bump = (shingle_rim - shingle_groove) * 0.28;
        vec3 roof_delta = vec3(tex_grad_x * 0.50, sh_bump, tex_grad_y * 0.50);
        if (use_albedo_tex) {
            roof_delta = (an.y > max(an.x, an.z) * 1.15)
                ? vec3(tex_grad_x * 0.50, sh_bump, tex_grad_y * 0.50)
                : (an.x > an.z ? vec3(0.0, tex_grad_y * 0.50 + sh_bump, tex_grad_x * 0.50) : vec3(tex_grad_x * 0.50, tex_grad_y * 0.50 + sh_bump, 0.0));
        }
        NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(roof_delta, 0.0)).xyz);

        out_albedo = glazed;
        out_rough = mix(0.14, 0.32, shingle_groove);
        out_metal = 0.06;
        out_spec = 0.90;
        out_clearcoat = 0.96 * (1.0 - shingle_groove * 0.5);
        out_cc_rough = 0.05;
        out_ao = 1.0 - shingle_groove * 0.25;
    } else if (surface_mode == 2) {
        // 2: Delft Blue-and-White Glazed Ceramic Tile
        vec3 delft = mix(tex_col, tex_col * vec3(0.96, 0.96, 0.90), 0.25);
        delft = mix(delft, vec3(0.92, 0.97, 1.0), fresnel * 0.22);
        out_albedo = delft;
        out_rough = 0.12;
        out_metal = 0.04;
        out_spec = 0.92;
        out_clearcoat = 0.96;
        out_cc_rough = 0.05;
    } else if (surface_mode == 3) {
        // 3: Richly Weathered Hand-Laid Kiln Brick + Upper Chimney Soot & Hearth Contrast
        vec3 brick_tone = mix(tex_col, kiln_warm_color.rgb, 0.42);
        brick_tone *= mix(0.84, 1.12, macro_n * 0.65 + fine_n * 0.35);
        // Stronger soot weathering on upper kiln stacks & arch crowns
        float soot_h = smoothstep(13.8, 22.0, v_world_pos.y) * smoothstep(0.24, 0.76, macro_n);
        brick_tone = mix(brick_tone, kiln_soot_color.rgb, soot_h * 0.58);

        if (use_albedo_tex) {
            vec3 an = abs(wn);
            vec3 tang_delta = (an.y > max(an.x, an.z) * 1.15)
                ? vec3(tex_grad_x, 0.0, tex_grad_y)
                : (an.x > an.z ? vec3(0.0, tex_grad_y, tex_grad_x) : vec3(tex_grad_x, tex_grad_y, 0.0));
            NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tang_delta * 0.38, 0.0)).xyz);
        }

        out_albedo = brick_tone;
        out_rough = mix(0.80, 0.62, fine_n);
        out_spec = 0.28;
    } else if (surface_mode == 4) {
        // 4: Burnished Antique Gold Filigree & Dome Ribs (high contrast against crystal glass)
        vec3 gold = mix(tex_col, gold_tint_color.rgb, 0.52) * mix(0.88, 1.12, macro_n * 0.55 + fine_n * 0.45);
        out_albedo = gold;
        out_rough = mix(0.26, 0.16, fine_n);
        out_metal = 0.86;
        out_spec = 0.90;
        out_clearcoat = 0.35;
        out_cc_rough = 0.12;
    } else if (surface_mode == 5) {
        // 5: Radiant Kiln Hearth Ember Glow
        float flicker = 0.92 + 0.08 * sin(t * 5.0 + v_world_pos.x * 1.5);
        float core = smoothstep(0.20, 0.78, macro_n * 0.6 + fine_n * 0.4);
        vec3 fire_col = mix(hearth_edge_color.rgb, hearth_core_color.rgb, core);
        out_albedo = fire_col;
        out_rough = 0.25;
        out_emission = fire_col * (2.2 * flicker);
    } else if (surface_mode == 6) {
        // 6: Warm Timber Framing & Woven Sunlit Market Awnings
        float lum = dot(tex_col, vec3(0.30, 0.55, 0.15));
        if (lum > 0.35) {
            float weave = sin(p.x * 32.0) * sin(p.y * 32.0) * 0.03;
            vec3 cloth = tex_col * (0.94 + macro_n * 0.10 + weave);
            out_albedo = cloth;
            out_rough = 0.74;
            out_spec = 0.22;
            out_backlight = cloth * 0.24;
        } else {
            float grain = value_noise(vec2(p.x * 2.0, p.y * 12.0) + macro_n * 2.2);
            out_albedo = tex_col * mix(0.84, 1.16, grain * 0.7 + fine_n * 0.3);
            out_rough = mix(0.80, 0.62, grain);
            out_spec = 0.30;
        }
    } else if (surface_mode == 7) {
        // 7: Cool Indigo-Slate Recessed Arch Shadow Depth
        vec3 deep_shadow = mix(tex_col, vec3(0.18, 0.22, 0.32), 0.42) * mix(0.90, 1.06, fine_n);
        out_albedo = deep_shadow;
        out_rough = 0.92;
        out_spec = 0.08;
        out_ao = 0.55;
    } else {
        // 8: Warm Sunlit Leaded Amber Clerestory Glass & Hanging Brass Lanterns
        float diamond_u = abs(fract((p.x + p.y) * 2.2) - 0.5);
        float diamond_v = abs(fract((p.x - p.y) * 2.2) - 0.5);
        float lead_line = 1.0 - smoothstep(0.03, 0.12, min(diamond_u, diamond_v));
        vec3 warm_glass = mix(vec3(0.94, 0.62, 0.24), vec3(1.0, 0.82, 0.44), macro_n * 0.6 + fine_n * 0.4);
        warm_glass = mix(warm_glass, vec3(0.20, 0.18, 0.16), lead_line * 0.80);
        out_albedo = warm_glass;
        out_rough = 0.14;
        out_spec = 0.85;
        out_clearcoat = 0.85;
        out_cc_rough = 0.07;
        out_emission = warm_glass * (0.36 * (1.0 - lead_line * 0.85));
    }

    ALBEDO = out_albedo;
    ROUGHNESS = out_rough;
    METALLIC = out_metal;
    SPECULAR = out_spec;
    CLEARCOAT = out_clearcoat;
    CLEARCOAT_ROUGHNESS = out_cc_rough;
    AO = out_ao;
    AO_LIGHT_AFFECT = 0.42;
    EMISSION = out_emission;
    BACKLIGHT = out_backlight;
}
