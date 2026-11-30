shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Maro Bell v2 M8 R2 — Lush Painterly Alpha-Cutout Leaf-Card Shader (Spherical Normals + Sunlit Rim + Wind)

uniform sampler2D leaf_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform int foliage_mode : hint_range(0, 5) = 0;
uniform float alpha_scissor : hint_range(0.1, 0.9) = 0.45;
uniform float wind_speed : hint_range(0.0, 4.0) = 1.6;
uniform float wind_amp : hint_range(0.0, 0.25) = 0.065;
uniform float time_offset = 0.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec4 v_inst_col;

void vertex() {
    float t = TIME + time_offset;
    vec3 wv = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    float height_w = clamp(VERTEX.y * 0.18, 0.15, 1.0);
    float phase = dot(wv.xz, vec2(0.45, 0.62)) + wv.y * 0.35;
    float gust = sin(t * wind_speed + phase) * 0.65 + sin(t * wind_speed * 2.2 - phase * 0.7) * 0.35;
    VERTEX.x += gust * wind_amp * height_w;
    VERTEX.z += cos(t * wind_speed * 0.9 + phase) * wind_amp * 0.65 * height_w;

    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    v_inst_col = COLOR;
}

void fragment() {
    vec4 tex = texture(leaf_tex, UV);
    ALPHA = tex.a;
    ALPHA_SCISSOR_THRESHOLD = alpha_scissor;

    vec3 wn = normalize(v_world_normal);
    if (!FRONT_FACING) {
        wn = normalize(wn + vec3(0.0, 0.22, 0.0));
    }

    vec3 sun_dir = normalize(vec3(0.62, 0.44, 0.65));
    float sun_wrap = smoothstep(-0.38, 0.80, dot(wn, sun_dir));
    float top_lit = smoothstep(-0.35, 0.80, wn.y);
    float luma = dot(tex.rgb, vec3(0.299, 0.587, 0.114));
    float stroke_t = smoothstep(0.30, 0.82, luma);

    vec3 out_col = tex.rgb;
    float trans = 0.48;

    if (foliage_mode == 0) {
        vec3 shade = vec3(0.08, 0.24, 0.13);
        vec3 mid = mix(tex.rgb * vec3(0.82, 0.94, 0.72), vec3(0.24, 0.50, 0.18), 0.25);
        vec3 lit = mix(tex.rgb * 1.12, vec3(0.56, 0.74, 0.20), 0.34);
        float lt = clamp(sun_wrap * 0.62 + top_lit * 0.38, 0.0, 1.0);
        out_col = mix(shade * mix(0.76, 1.16, stroke_t), mid, smoothstep(0.08, 0.62, lt));
        out_col = mix(out_col, lit, smoothstep(0.55, 0.96, lt) * (0.45 + 0.55 * stroke_t));
    } else if (foliage_mode == 1) {
        vec3 shade = vec3(0.11, 0.30, 0.14);
        vec3 mid = mix(tex.rgb * vec3(0.88, 0.98, 0.74), vec3(0.30, 0.58, 0.19), 0.28);
        vec3 lit = mix(tex.rgb * 1.16, vec3(0.64, 0.80, 0.22), 0.38);
        float lt = clamp(sun_wrap * 0.60 + top_lit * 0.40, 0.0, 1.0);
        out_col = mix(shade * mix(0.78, 1.16, stroke_t), mid, smoothstep(0.08, 0.62, lt));
        out_col = mix(out_col, lit, smoothstep(0.55, 0.96, lt) * (0.45 + 0.55 * stroke_t));
    } else if (foliage_mode == 2) {
        vec3 shade = vec3(0.46, 0.24, 0.06);
        vec3 lit = vec3(0.98, 0.72, 0.20);
        out_col = mix(shade, lit, clamp(stroke_t * 0.52 + sun_wrap * 0.48, 0.0, 1.0));
    } else if (foliage_mode == 3) {
        vec3 shade = vec3(0.08, 0.24, 0.16);
        vec3 lit = vec3(0.26, 0.54, 0.24);
        out_col = mix(shade, lit, clamp(stroke_t * 0.52 + sun_wrap * 0.48, 0.0, 1.0));
        trans = 0.26;
    } else if (foliage_mode == 4) {
        vec3 shade = vec3(0.74, 0.40, 0.56);
        vec3 lit = vec3(1.00, 0.80, 0.88);
        out_col = mix(shade, lit, clamp(stroke_t * 0.52 + sun_wrap * 0.48, 0.0, 1.0));
        trans = 0.55;
    } else {
        vec3 shade = vec3(0.38, 0.26, 0.68);
        vec3 lit = vec3(0.78, 0.62, 0.98);
        out_col = mix(shade, lit, clamp(stroke_t * 0.52 + sun_wrap * 0.48, 0.0, 1.0));
        trans = 0.48;
    }

    out_col *= clamp(v_inst_col.rgb, vec3(0.66), vec3(1.22));
    out_col += vec3(0.06, 0.07, 0.02) * smoothstep(0.58, 0.98, sun_wrap) * top_lit * stroke_t;
    float dist_haze = smoothstep(190.0, 520.0, length(v_world_pos.xz)) * 0.22;
    out_col = mix(out_col, vec3(0.66, 0.82, 0.95), dist_haze);

    NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
    ALBEDO = out_col;
    ROUGHNESS = mix(0.76, 0.54, top_lit);
    METALLIC = 0.0;
    SPECULAR = 0.16;
    AO = mix(0.64, 1.0, smoothstep(-0.75, 0.65, wn.y));
    BACKLIGHT = out_col * trans;
}
