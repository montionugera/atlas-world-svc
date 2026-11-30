shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Linde Glaze M4 Perpetual-Spring Blossom, Wisteria, Hydrangea, Cypress & Flowerbed Shader (Godot 4.7 Forward+)
// R3 polish: richer value contrast between cool foliage shadows (#325937) and warm sunlit petal crests
// (#F4AEC7, #BE9EE8, #7EA6E6, #94BA5B), eliminating both neon blobs and washed-out pastel flatness.

uniform int foliage_kind : hint_range(0, 4) = 0; // 0=flowerbed_vc, 1=sakura, 2=wisteria, 3=hydrangea, 4=cypress
uniform vec4 leaf_shade_color : source_color = vec4(0.20, 0.35, 0.22, 1.0);   // #335938
uniform vec4 leaf_mid_color : source_color = vec4(0.36, 0.56, 0.28, 1.0);     // #5C8F47
uniform vec4 leaf_sun_color : source_color = vec4(0.58, 0.73, 0.36, 1.0);     // #94BA5C
uniform vec4 sakura_pink_color : source_color = vec4(0.95, 0.68, 0.78, 1.0);  // #F2ADC7
uniform vec4 wisteria_lilac_color : source_color = vec4(0.52, 0.34, 0.86, 1.0); // #8557DB
uniform vec4 hydrangea_blue_color : source_color = vec4(0.46, 0.63, 0.88, 1.0); // #75A1E0
uniform vec4 cream_blossom_color : source_color = vec4(0.98, 0.94, 0.86, 1.0); // #FAF0DB

uniform float wind_speed : hint_range(0.0, 4.0) = 1.35;
uniform float wind_amp : hint_range(0.0, 0.10) = 0.022;
uniform float translucency : hint_range(0.0, 1.0) = 0.32;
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
        p = rot * p * 2.04 + vec2(15.1, 23.7);
        amp *= 0.5;
    }
    return v;
}

void vertex() {
    float t = TIME + time_offset;
    vec3 world_v = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    float phase = dot(world_v.xz, vec2(0.42, 0.58)) + world_v.y * 0.35;
    float gust = sin(t * wind_speed + phase) * 0.65 + sin(t * wind_speed * 2.15 - phase * 1.35) * 0.35;
    float scale = (foliage_kind == 0) ? 0.25 : (foliage_kind == 2 ? 1.15 : 0.80);
    VERTEX.x += gust * wind_amp * scale;
    VERTEX.z += cos(t * wind_speed * 0.85 + phase * 1.1) * wind_amp * 0.60 * scale;

    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    vec3 vc = COLOR.rgb;
    vec3 wn = normalize(v_world_normal);

    vec2 p_cluster = v_world_pos.xz * 2.4 + vec2(v_world_pos.y * 1.5, -v_world_pos.y * 1.2);
    float cluster = fbm3(p_cluster);
    float stipple = value_noise(v_world_pos.xz * 9.0 + vec2(v_world_pos.y * 7.0));
    float fleck = smoothstep(0.52, 0.88, value_noise(v_world_pos.xz * 14.0 + vec2(v_world_pos.y * 11.0)));
    float sun_top = smoothstep(-0.30, 0.85, wn.y);

    vec3 rich_leaf = mix(leaf_shade_color.rgb, leaf_mid_color.rgb, smoothstep(0.22, 0.72, cluster));
    rich_leaf = mix(rich_leaf, leaf_sun_color.rgb, sun_top * 0.50 * stipple);

    vec3 out_col = vc;
    float out_trans = translucency;

    if (foliage_kind == 1) {
        // 1: Rich Layered Sakura Canopies
        vec3 base_sakura = mix(vc, sakura_pink_color.rgb, 0.72);
        vec3 shaded = base_sakura * vec3(0.66, 0.60, 0.76);
        vec3 sunlit = mix(base_sakura, cream_blossom_color.rgb, 0.34);
        out_col = mix(shaded, sunlit, smoothstep(0.20, 0.84, cluster * 0.55 + sun_top * 0.45));
        out_col = mix(out_col, cream_blossom_color.rgb, fleck * 0.28);
        out_trans = translucency * 1.25;
    } else if (foliage_kind == 2) {
        // 2: Wisteria Hanging Lilac & Royal Violet Cascades
        float panicle = value_noise(vec2((v_world_pos.x + v_world_pos.z) * 5.6, v_world_pos.y * 1.4));
        vec3 base_wist = mix(vc, wisteria_lilac_color.rgb, 0.40);
        vec3 shaded = base_wist * vec3(0.58, 0.46, 0.80);
        vec3 sunlit = mix(base_wist, vec3(0.84, 0.72, 1.0), 0.30);
        out_col = mix(shaded, sunlit, smoothstep(0.18, 0.84, panicle * 0.55 + cluster * 0.45));
        out_col *= mix(0.84, 1.14, stipple);
    } else if (foliage_kind == 3) {
        // 3: Sky-Periwinkle Hydrangea Bushes
        vec3 base_hyd = mix(vc, hydrangea_blue_color.rgb, 0.74);
        vec3 shaded = base_hyd * vec3(0.66, 0.72, 0.88);
        vec3 sunlit = mix(base_hyd, cream_blossom_color.rgb, 0.22);
        out_col = mix(shaded, sunlit, smoothstep(0.22, 0.80, cluster * 0.52 + sun_top * 0.48));
        out_col = mix(out_col, rich_leaf, (1.0 - smoothstep(0.22, 0.55, cluster)) * 0.30);
    } else if (foliage_kind == 4) {
        // 4: Mediterranean Cypress (crisp sunlit olive tips vs rich cool pine shade)
        float bough = value_noise(vec2((v_world_pos.x - v_world_pos.z) * 4.2, v_world_pos.y * 1.8));
        out_col = mix(leaf_shade_color.rgb * 0.85, mix(leaf_mid_color.rgb, leaf_sun_color.rgb, 0.45), smoothstep(0.20, 0.84, bough * 0.52 + sun_top * 0.48));
        out_col *= mix(0.84, 1.12, stipple);
        out_trans = translucency * 0.55;
    } else {
        // 0: Dense Multi-Hued Flower Beds with botanical green leaf structure
        float lum = dot(vc, vec3(0.30, 0.59, 0.11));
        float sat = max(vc.r, max(vc.g, vc.b)) - min(vc.r, min(vc.g, vc.b));
        float is_blossom = smoothstep(0.06, 0.22, sat) * smoothstep(0.05, 0.16, lum);

        vec3 soft_bloom = vc;
        if (vc.b > vc.r * 1.25 && vc.b > vc.g * 1.15) {
            soft_bloom = mix(vc, hydrangea_blue_color.rgb, 0.74);
        } else if (vc.r > vc.g * 1.15 && vc.b > vc.g * 1.05) {
            soft_bloom = mix(vc, mix(sakura_pink_color.rgb, wisteria_lilac_color.rgb, step(vc.r, vc.b)), 0.76);
        } else if (vc.r > vc.b * 1.2) {
            soft_bloom = mix(vc, sakura_pink_color.rgb, 0.68);
        } else {
            soft_bloom = mix(vc, cream_blossom_color.rgb, 0.55);
        }
        soft_bloom *= mix(0.80, 1.14, cluster * 0.55 + stipple * 0.45);
        soft_bloom = mix(soft_bloom, cream_blossom_color.rgb, fleck * sun_top * 0.28);

        // Also seed subtle floral accents across broad green planter beds so they read richly planted
        float extra_floral = smoothstep(0.62, 0.86, cluster) * sun_top;
        float pick = hash21(floor(v_world_pos.xz * 1.4));
        vec3 accent = pick < 0.38 ? wisteria_lilac_color.rgb : (pick < 0.74 ? sakura_pink_color.rgb : hydrangea_blue_color.rgb);
        vec3 planted_leaf = mix(rich_leaf, accent, extra_floral * 0.58);

        float foliage_weave = smoothstep(0.24, 0.66, cluster * 0.65 + stipple * 0.35);
        out_col = mix(planted_leaf, mix(rich_leaf, soft_bloom, foliage_weave), is_blossom);
    }

    float eps = 0.08;
    float c0 = fbm3(p_cluster - vec2(eps, 0.0));
    float c1 = fbm3(p_cluster + vec2(eps, 0.0));
    float c2 = fbm3(p_cluster - vec2(0.0, eps));
    float c3 = fbm3(p_cluster + vec2(0.0, eps));
    vec3 tang_delta = vec3((c0 - c1), (c2 - c3) * 0.45, (c2 - c3)) * 0.32;
    NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tang_delta, 0.0)).xyz);

    ALBEDO = out_col;
    ROUGHNESS = mix(0.76, 0.56, sun_top);
    METALLIC = 0.0;
    SPECULAR = 0.24;
    BACKLIGHT = out_col * out_trans;
}
