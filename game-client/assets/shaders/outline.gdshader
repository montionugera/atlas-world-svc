shader_type spatial;
render_mode blend_mix, cull_front, unshaded;

uniform vec4 outline_color : source_color = vec4(0.1, 0.1, 0.15, 1.0);
uniform float outline_thickness : hint_range(0.001, 0.05) = 0.0026;

varying float v_view_dist;

void vertex() {
    vec4 view_pos = MODELVIEW_MATRIX * vec4(VERTEX, 1.0);
    v_view_dist = -view_pos.z;

    float dist_scale = clamp((v_view_dist - 1.4) / 0.8, 0.0, 1.0);
    float world_thick = min(outline_thickness, 0.0040) * clamp(v_view_dist / 3.5, 0.65, 1.15) * dist_scale;
    vec3 raw_n = (MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz;
    vec3 view_n = length(raw_n) > 0.0001 ? normalize(raw_n) : vec3(0.0);
    view_pos.xyz += view_n * world_thick;
    view_pos.z -= 0.0240 * dist_scale;

    POSITION = PROJECTION_MATRIX * view_pos;
}

void fragment() {
    if (v_view_dist < 1.5) {
        discard;
    }
    ALBEDO = outline_color.rgb;
    ALPHA = outline_color.a * clamp((v_view_dist - 1.5) / 0.6, 0.0, 1.0);
}
