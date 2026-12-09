shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

// Golden wheat card: one QuadMesh draws a row of procedural stalks with grain heads (alpha scissor), swaying in the meadow wind.
uniform vec4 stalk_root : source_color = vec4(0.56, 0.52, 0.22, 1.0);
uniform vec4 stalk_gold : source_color = vec4(0.86, 0.63, 0.22, 1.0);
uniform vec4 head_gold : source_color = vec4(0.95, 0.72, 0.24, 1.0);
uniform vec4 head_tip : source_color = vec4(0.98, 0.83, 0.42, 1.0);
uniform float stalks_per_card : hint_range(4.0, 24.0) = 11.0;
uniform float stalk_width : hint_range(0.02, 0.3) = 0.13;
uniform float head_width : hint_range(0.1, 0.6) = 0.34;
uniform float head_length : hint_range(0.08, 0.4) = 0.22;
uniform vec2 wind_direction = vec2(0.86, 0.51);
uniform float wind_strength : hint_range(0.0, 0.5) = 0.16;
uniform float wind_speed : hint_range(0.2, 4.0) = 1.4;

varying vec2 v_world_xz;

float hash11(float p) {
    return fract(sin(p * 127.1) * 43758.5453);
}

void vertex() {
    vec3 inst = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    v_world_xz = inst.xz;
    float h = 1.0 - UV.y;
    vec2 wdir = normalize(wind_direction);
    float wave = sin(dot(inst.xz, wdir) * 0.35 - TIME * wind_speed) * 0.5 + 0.5;
    float bend = wind_strength * (0.4 + 0.6 * wave) * h * h;
    vec3 disp_w = vec3(wdir.x * bend, -bend * 0.15, wdir.y * bend);
    VERTEX += inverse(mat3(MODEL_MATRIX)) * disp_w;
}

void fragment() {
    float h = 1.0 - UV.y;
    float col = floor(UV.x * stalks_per_card);
    float seed = col + floor(v_world_xz.x * 7.0) * 13.1 + floor(v_world_xz.y * 7.0) * 3.7;
    float top = mix(0.72, 0.98, hash11(seed));
    float lean = (hash11(seed + 4.2) - 0.5) * 0.7;
    float u = fract(UV.x * stalks_per_card) - 0.5 - lean * h;
    float in_head = smoothstep(top - head_length, top - head_length + 0.03, h) * step(h, top);
    float head_t = clamp((h - (top - head_length)) / head_length, 0.0, 1.0);
    float half_w = mix(stalk_width * 0.5 * mix(1.0, 0.45, h / top), head_width * 0.5 * sin(3.14159 * mix(0.15, 1.0, head_t)), in_head);
    float stalk = step(abs(u), half_w) * step(h, top);
    float awn = step(abs(u - (head_t - 0.5) * 0.25), 0.03) * step(top, h) * step(h, top + 0.08);
    float mask = max(stalk, awn);
    if (mask < 0.5) {
        discard;
    }
    vec3 c = mix(stalk_root.rgb, stalk_gold.rgb, smoothstep(0.0, 0.45, h));
    c = mix(c, mix(head_gold.rgb, head_tip.rgb, head_t), max(in_head, awn));
    c *= mix(0.82, 1.06, hash11(seed + 9.1));
    ALBEDO = c;
    ROUGHNESS = 0.82;
    SPECULAR = 0.08;
    BACKLIGHT = c * 0.25;
}
