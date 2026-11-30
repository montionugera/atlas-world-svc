shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Linde Glaze M5 Sparkling Fountain Water, Spray Foam & Crystal Conservatory Glass Shader (Godot 4.7 Forward+)
// M5 polish: deep-to-shallow fountain basin contrast + luminous white-cyan parabolic water arcs +
// crisp translucent aquamarine crystal conservatory glass facets with visible interior botanical depth & solar glints.

uniform int material_mode : hint_range(0, 2) = 0; // 0=fountain_water, 1=water_foam, 2=conservatory_glass
uniform vec3 fountain_center = vec3(0.0, 0.8, 62.5);
uniform float fountain_radius : hint_range(1.5, 12.0) = 3.16;
uniform vec3 dome_center = vec3(0.0, 40.7, -64.4);

uniform vec4 shallow_water_color : source_color = vec4(0.10, 0.78, 0.88, 0.92); // #1AC7E0
uniform vec4 deep_water_color : source_color = vec4(0.02, 0.30, 0.52, 0.96);    // #054D85
uniform vec4 foam_color : source_color = vec4(0.95, 0.99, 1.00, 1.0);
uniform vec4 glass_core_color : source_color = vec4(0.06, 0.44, 0.72, 1.0);    // #0F70B8 rich aquamarine crystal glass
uniform vec4 glass_sky_reflect : source_color = vec4(0.84, 0.97, 1.00, 1.0);

uniform float ripple_speed : hint_range(0.2, 5.0) = 2.2;
uniform float ripple_frequency : hint_range(2.0, 24.0) = 9.5;
uniform float sparkle_strength : hint_range(0.0, 1.5) = 0.42;
uniform float time_offset = 0.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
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
        p = rot * p * 2.03 + vec2(11.3, 17.9);
        amp *= 0.5;
    }
    return v;
}

void vertex() {
    v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
    float t = TIME + time_offset;
    float fresnel = pow(1.0 - max(dot(NORMAL, VIEW), 0.0), 2.3);

    if (material_mode == 0) {
        // 0: Deep-to-Shallow Rippling Fountain Water with readable ripple crests & crisp rim foam
        vec2 rel = v_world_pos.xz - fountain_center.xz;
        float dist = length(rel);
        float norm_r = clamp(dist / max(fountain_radius, 0.1), 0.0, 1.0);

        float n_turb = fbm3(rel * 1.8 + vec2(t * 0.35, -t * 0.25));
        float wave = sin(dist * ripple_frequency - t * ripple_speed) + (n_turb - 0.5) * 0.45;
        float crest = smoothstep(0.40, 0.94, wave);

        vec2 dir2 = dist > 0.01 ? (rel / dist) : vec2(1.0, 0.0);
        vec3 tang_delta = vec3(dir2.x * wave * 0.14, 0.0, dir2.y * wave * 0.14);
        NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tang_delta, 0.0)).xyz);

        vec3 water_col = mix(deep_water_color.rgb, shallow_water_color.rgb, smoothstep(0.18, 0.90, norm_r));
        water_col = mix(water_col, glass_sky_reflect.rgb, fresnel * 0.40);
        water_col = mix(water_col, foam_color.rgb, crest * 0.26);

        float ang = atan(rel.y, rel.x);
        float lobes = smoothstep(0.22, 0.85, 0.5 + 0.5 * cos(ang * 8.0 + (n_turb - 0.5) * 1.2));
        float impact_ring = smoothstep(0.11, 0.0, abs(norm_r - 0.52 + (n_turb - 0.5) * 0.05)) * mix(0.28, 0.78, lobes);
        float center_ring = smoothstep(0.12, 0.0, abs(norm_r - 0.24)) * 0.70;
        float rim_foam = smoothstep(0.88, 0.99, norm_r) * (0.35 + 0.45 * n_turb);
        float foam = clamp(max(max(impact_ring, center_ring), rim_foam), 0.0, 0.82);

        vec3 final_col = mix(water_col, foam_color.rgb, foam);
        float sparkle = pow(max(0.0, wave * 0.5 + 0.5), 6.0) * sparkle_strength;

        ALBEDO = final_col;
        ROUGHNESS = mix(0.05, 0.24, foam);
        METALLIC = 0.04;
        SPECULAR = 0.96;
        CLEARCOAT = 0.94;
        CLEARCOAT_ROUGHNESS = 0.04;
        EMISSION = foam_color.rgb * (sparkle * 0.42 + foam * 0.14) + water_col * 0.12;
        ALPHA = mix(0.86, 0.96, max(foam * 0.85, fresnel * 0.65));
    } else if (material_mode == 1) {
        // 1: Sparkling Parabolic Fountain Water-Arcs, Plumes & Spray Foam
        float flow = fbm3(vec2(v_world_pos.x * 2.1 + v_world_pos.z * 2.1, v_world_pos.y * 2.8 - t * 2.2) * 1.6);
        float streak = 0.5 + 0.5 * sin((v_world_pos.x * 5.2 - v_world_pos.z * 5.2) + v_world_pos.y * 4.5 - t * 4.0);
        float spray = smoothstep(0.14, 0.78, flow * 0.65 + streak * 0.35);
        vec3 col = mix(vec3(0.45, 0.92, 0.98), foam_color.rgb, 0.42 + 0.58 * spray);

        ALBEDO = col;
        ROUGHNESS = 0.14;
        METALLIC = 0.0;
        SPECULAR = 0.84;
        CLEARCOAT = 0.65;
        CLEARCOAT_ROUGHNESS = 0.08;
        EMISSION = col * (0.20 + 0.28 * spray);
        ALPHA = mix(0.76, 0.95, spray);
    } else {
        // 2: Crystalline Translucent Faceted Conservatory Glass (front-shell only so interior greenery reads cleanly!)
        if (!FRONT_FACING) {
            discard;
        }
        vec3 d = v_world_pos - dome_center;
        float az = atan(d.z, d.x);
        float horiz = max(length(d.xz), 0.001);
        float el = atan(d.y, horiz);

        // Align lattice facets with 14 gold meridian ribs + horizontal conservatory rings
        float pane_x = abs(fract(az * 2.22817) - 0.5);
        float pane_y = abs(fract(el * 3.81972) - 0.5);
        float mullion_edge = 1.0 - smoothstep(0.015, 0.075, min(pane_x, pane_y));
        float crystal_n = fbm3(vec2(az * 2.8, el * 2.8));

        // Faceted pane normal step so curved glass dome panels catch distinct sun/sky highlights
        float cell_az = floor(az * 2.22817);
        float cell_el = floor(el * 3.81972);
        vec3 tang_delta = vec3(sin(cell_az * 1.9 + cell_el), sin(cell_el * 2.3) * 0.6, cos(cell_az * 1.9 - cell_el)) * 0.095;
        vec3 pert_n = normalize(NORMAL + (VIEW_MATRIX * vec4(tang_delta, 0.0)).xyz);
        NORMAL = pert_n;

        // Directional sunlit glass glint matching spring sun direction
        vec3 sun_v = normalize((VIEW_MATRIX * vec4(0.58, 0.44, 0.68, 0.0)).xyz);
        vec3 refl_v = reflect(-VIEW, pert_n);
        float sun_glint = pow(max(dot(refl_v, sun_v), 0.0), 20.0);
        float broad_glint = pow(max(dot(refl_v, sun_v), 0.0), 3.6);

        vec3 aqua_deep = glass_core_color.rgb;
        vec3 aqua_bright = vec3(0.24, 0.78, 0.90);
        vec3 glass_col = mix(aqua_deep, aqua_bright, crystal_n * 0.35 + broad_glint * 0.55);
        glass_col = mix(glass_col, vec3(0.06, 0.32, 0.52), mullion_edge * 0.62);
        glass_col = mix(glass_col, glass_sky_reflect.rgb, clamp(fresnel * 0.52, 0.0, 0.62));
        glass_col = mix(glass_col, vec3(1.0, 0.99, 0.94), sun_glint * 0.95);

        ALBEDO = glass_col;
        ROUGHNESS = 0.05;
        METALLIC = 0.0;
        SPECULAR = 1.0;
        CLEARCOAT = 1.0;
        CLEARCOAT_ROUGHNESS = 0.03;
        EMISSION = glass_sky_reflect.rgb * (sun_glint * 0.72 + fresnel * 0.14);
        ALPHA = mix(0.40, 0.86, clamp(fresnel * 0.72 + mullion_edge * 0.50 + sun_glint * 0.65, 0.0, 1.0));
    }
}
