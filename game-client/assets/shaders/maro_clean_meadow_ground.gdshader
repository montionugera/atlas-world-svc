shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back;

// Maro Bell Clean Asset Zoo — Continuous Genshin Olive-Gold Meadow Ground Shader
// Harmonized with maro_v3_genshin_grass.gdshader + Concept Art (warm sunlit olive + mossy curb weathering).

uniform vec4 grass_deep_olive : source_color = vec4(0.25, 0.41, 0.16, 1.0);
uniform vec4 grass_mid_olive : source_color = vec4(0.44, 0.57, 0.22, 1.0);
uniform vec4 grass_sunlit_olive : source_color = vec4(0.59, 0.68, 0.26, 1.0);
uniform vec4 grass_warm_gold : source_color = vec4(0.74, 0.75, 0.32, 1.0);
uniform vec4 shadow_lavender_teal : source_color = vec4(0.44, 0.58, 0.80, 1.0);

uniform float time_offset = 0.0;

varying vec3 v_world_pos;

float hash21(vec2 p) {
    p = fract(p * vec2(234.34, 435.345));
    p += dot(p, p + 34.23);
    return fract(p.x * p.y);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

float fbm3(vec2 p) {
    float v = 0.0;
    float amp = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 3; k++) {
        v += amp * value_noise(p);
        p = rot * p * 2.04;
        amp *= 0.5;
    }
    return v;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    vec2 wp = v_world_pos.xz;
    float macro = fbm3(wp * 0.055);
    float clump = fbm3(wp * 0.24 + vec2(7.3, -4.1));
    float detail = fbm3(wp * 0.90 + vec2(-2.1, 4.4));
    float tuft = value_noise(wp * 8.0 + vec2(detail * 1.4, -clump * 1.2));

    // Soft cloud dapple across meadow
    float cloud = value_noise(wp * 0.024 + vec2(0.4, 0.2));
    float cloud_shd = mix(0.84, 1.06, smoothstep(0.30, 0.70, cloud));

    vec3 meadow = mix(grass_deep_olive.rgb, grass_mid_olive.rgb, smoothstep(0.18, 0.62, macro * 0.58 + clump * 0.42));
    meadow = mix(meadow, grass_sunlit_olive.rgb, smoothstep(0.40, 0.80, macro * 0.54 + clump * 0.46));
    meadow = mix(meadow, grass_warm_gold.rgb, smoothstep(0.66, 0.92, clump * 0.64 + detail * 0.36) * 0.42);
    meadow *= mix(0.88, 1.10, detail * 0.48 + tuft * 0.52);
    meadow *= cloud_shd;

    // Subtle dark-stone & earthy olive-brown soil/moss weathering near promenade curb edges (z ~ -6.0 and +7.0)
    float dist_curb_n = abs(wp.y + 6.0);
    float dist_curb_s = abs(wp.y - 7.0);
    float curb_band = max(smoothstep(2.10, 0.08, dist_curb_n), smoothstep(2.10, 0.08, dist_curb_s));
    curb_band *= smoothstep(-30.0, -27.5, wp.x) * (1.0 - smoothstep(31.5, 34.0, wp.x));
    float moss_n = fbm3(wp * 1.65 + vec2(4.2, -1.8));
    vec3 moss_stone = mix(vec3(0.24, 0.25, 0.16), vec3(0.20, 0.28, 0.15), smoothstep(0.30, 0.72, moss_n));
    meadow = mix(meadow, moss_stone, curb_band * smoothstep(0.32, 0.78, moss_n) * 0.54);

    // Subtle tiny wildflowers across meadow
    vec2 fc = floor(wp * 2.6);
    vec2 ff = fract(wp * 2.6) - 0.5;
    float fs = hash21(fc);
    if (fs > 0.90 && (wp.y > 7.25 || wp.y < -6.25)) {
        float petal = smoothstep(0.20, 0.07, length(ff));
        vec3 fcol = fs > 0.955 ? vec3(0.92, 0.82, 0.38) : (fs > 0.925 ? vec3(0.90, 0.88, 0.76) : vec3(0.82, 0.76, 0.90));
        meadow = mix(meadow, fcol, petal * 0.45);
    }

    ALBEDO = meadow;
    ROUGHNESS = 0.90;
    SPECULAR = 0.04;
}

void light() {
    float ndotl = clamp((dot(NORMAL, LIGHT) + 0.36) / 1.36, 0.0, 1.0);
    float diffuse_band = smoothstep(0.08, 0.66, ndotl);
    float cast_shd = clamp(ATTENUATION, 0.0, 1.0);
    float lit = diffuse_band * (0.22 + 0.78 * cast_shd);

    vec3 shd = ALBEDO * shadow_lavender_teal.rgb * LIGHT_COLOR * 0.92;
    vec3 sun = ALBEDO * LIGHT_COLOR * 0.96;
    DIFFUSE_LIGHT += mix(shd, sun, lit);
}
