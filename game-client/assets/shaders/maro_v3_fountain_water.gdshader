shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, unshaded;

uniform sampler2D screen_tex : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform vec4 shallow_aqua : source_color = vec4(0.36, 0.86, 0.90, 1.0);
uniform vec4 deep_turquoise : source_color = vec4(0.14, 0.64, 0.84, 1.0);
uniform vec4 foam_white : source_color = vec4(0.96, 0.99, 1.00, 1.0);
uniform float refraction_strength : hint_range(0.0, 0.03) = 0.004;
uniform float ripple_amplitude : hint_range(0.01, 0.20) = 0.07;
uniform float caustic_strength : hint_range(0.0, 1.0) = 0.18;
uniform float sparkle_strength : hint_range(0.0, 1.0) = 0.78;

varying vec3 v_local_pos;
varying vec3 v_world_pos;

float hash21(vec2 p) {
    p = fract(p * vec2(127.1, 311.7));
    p += dot(p, p + 34.5);
    return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.xx + p3.yz) * p3.zy);
}

float pnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
        mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
        mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
        f.y
    );
}

float fbm3(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
    for (int k = 0; k < 3; k++) {
        v += a * pnoise(p);
        p = rot * p * 2.03;
        a *= 0.5;
    }
    return v;
}

float caustic_filaments(vec2 p, float t) {
    vec2 ip = floor(p);
    vec2 fp = fract(p);
    float d1 = 8.0;
    float d2 = 8.0;
    for (int j = -1; j <= 1; j++) {
        for (int i = -1; i <= 1; i++) {
            vec2 g = vec2(float(i), float(j));
            vec2 o = hash22(ip + g);
            o = 0.5 + 0.36 * sin(o * 6.28318 + vec2(t * 0.9, -t * 0.7));
            float d = length(g + o - fp);
            if (d < d1) {
                d2 = d1;
                d1 = d;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    return 1.0 - smoothstep(0.0, 0.22, d2 - d1);
}

float wave_h(vec2 p, float t) {
    float w1 = fbm3(p * 2.1 + vec2(t * 0.28, -t * 0.20));
    float w2 = pnoise(p * 6.4 + vec2(-t * 0.40, t * 0.32));
    return w1 * 0.68 + w2 * 0.32;
}

void vertex() {
    v_local_pos = VERTEX;
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    float t = TIME;
    vec2 p_m = v_local_pos.xz;
    float rad_m = length(p_m);
    bool is_main = v_local_pos.y < 1.0;

    float eps = 0.036;
    float h0 = wave_h(p_m, t);
    float hx = wave_h(p_m + vec2(eps, 0.0), t);
    float hz = wave_h(p_m + vec2(0.0, eps), t);
    vec2 grad = (vec2(h0 - hx, h0 - hz) / eps) * (ripple_amplitude * 7.5);

    float splash_foam = 0.0;
    float splash_energy = 0.0;
    float n_foam = fbm3(p_m * 5.2 + vec2(t * 0.85, -t * 0.68));
    float n_micro = pnoise(p_m * 15.0 - vec2(t * 1.35, t * 1.05));

    if (is_main) {
        vec2 spouts[4] = vec2[4](
            vec2(1.56, 0.0),
            vec2(-1.56, 0.0),
            vec2(0.0, 1.56),
            vec2(0.0, -1.56)
        );
        for (int k = 0; k < 4; k++) {
            vec2 dp = p_m - spouts[k];
            float d = length(dp);
            float ang = atan(dp.y, dp.x);
            float ang_break = pnoise(vec2(ang * 3.2 + float(k) * 2.1, d * 4.5 - t * 1.6));
            float core = smoothstep(0.26, 0.03, d + (n_foam - 0.5) * 0.16) * (0.62 + 0.38 * n_micro);
            float u1 = fract(t * 0.58 + float(k) * 0.27);
            float r1 = 0.12 + 0.52 * u1;
            float dw = d + (n_foam - 0.5) * 0.18 + (ang_break - 0.5) * 0.14;
            float arc_mask = smoothstep(0.44, 0.76, ang_break * 0.62 + n_micro * 0.38);
            float crest_arc = exp(-pow((dw - r1) / 0.044, 2.0)) * (1.0 - smoothstep(0.20, 0.82, u1)) * arc_mask * 0.48;
            float ripple_grad = exp(-pow((dw - r1) / 0.14, 2.0)) * sin((dw - r1) * 18.0) * (1.0 - u1) * (0.45 + 0.55 * ang_break);
            grad += normalize(dp + vec2(0.0001)) * ripple_grad * 0.62;
            splash_foam = max(splash_foam, max(core * 0.92, crest_arc));
            splash_energy = max(splash_energy, smoothstep(0.75, 0.06, d));
        }
    }

    vec2 refr_uv = clamp(SCREEN_UV + grad * refraction_strength, vec2(0.002), vec2(0.998));
    vec3 refr_bg = texture(screen_tex, refr_uv).rgb;

    float depth_t = is_main
        ? smoothstep(2.19, 1.25, rad_m) * smoothstep(0.54, 1.05, rad_m) * 0.65 + 0.18
        : smoothstep(0.92, 0.28, rad_m) * 0.42 + 0.12;

    float c1 = caustic_filaments(p_m * 3.2 + vec2(t * 0.14, -t * 0.10), t);
    float c2 = caustic_filaments(p_m * 4.8 + vec2(-t * 0.12, t * 0.15) + vec2(3.7, 1.9), t * 1.12);
    float caustics = clamp(mix(c1, c2, 0.45) * (0.60 + 0.40 * n_foam), 0.0, 1.0);

    vec3 aqua_tint = mix(shallow_aqua.rgb, deep_turquoise.rgb, depth_t);
    vec3 absorbed_floor = refr_bg * mix(vec3(0.90, 0.99, 0.99), vec3(0.66, 0.94, 0.96), depth_t * 0.58);
    vec3 water_body = mix(absorbed_floor, aqua_tint * 0.92, 0.22 + depth_t * 0.20);
    water_body += vec3(0.68, 0.97, 1.00) * caustics * caustic_strength * (0.65 + 0.35 * (1.0 - depth_t));

    float rim_r = is_main ? 2.18 : 0.91;
    float rim_contact = smoothstep(rim_r - 0.06, rim_r, rad_m) * smoothstep(0.48, 0.80, n_foam) * 0.30;
    float ped_contact = is_main ? smoothstep(0.62, 0.50, rad_m) * smoothstep(0.48, 0.80, n_foam) * 0.28 : 0.0;
    float total_foam = clamp(max(splash_foam * 0.84, max(rim_contact, ped_contact)), 0.0, 0.88);

    vec3 w_nrm = normalize((MODEL_MATRIX * vec4(grad.x * 0.12, 1.0, grad.y * 0.12, 0.0)).xyz);
    vec3 view_dir_w = normalize(CAMERA_POSITION_WORLD - v_world_pos);
    float ndotv = clamp(dot(w_nrm, view_dir_w), 0.0, 1.0);
    float fresnel = pow(1.0 - ndotv, 2.8);
    vec3 sky_refl = vec3(0.54, 0.84, 1.00) * fresnel * 0.46;

    vec3 sun_dir = normalize(vec3(0.55, 0.65, 0.52));
    vec3 sun_half = normalize(sun_dir + view_dir_w);
    float spec_glint = pow(max(0.0, dot(w_nrm, sun_half)), 96.0) * sparkle_strength * (0.45 + 0.65 * splash_energy);
    float sparkle_dot = pow(max(0.0, dot(w_nrm, sun_half)), 26.0) * smoothstep(0.62, 0.86, n_micro) * sparkle_strength * 0.72;

    vec3 final_col = mix(water_body + sky_refl, foam_white.rgb, total_foam) + vec3(0.86, 0.98, 1.00) * (spec_glint + sparkle_dot);
    ALBEDO = clamp(final_col, vec3(0.0), vec3(1.12));
    ALPHA = clamp(mix(0.84, 0.98, max(total_foam, fresnel)), 0.82, 0.99);
}
