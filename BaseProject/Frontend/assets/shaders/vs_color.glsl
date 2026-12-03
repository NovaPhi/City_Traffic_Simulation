#version 300 es
in vec4 a_position;
in vec4 a_color;
in vec3 a_normal;

uniform mat4 u_worldViewProjection;
uniform mat4 u_world;
uniform vec4 u_tint;

out vec4 v_color;
out vec3 v_worldPos;
out vec3 v_normal;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_color = u_tint.a > 0.0 ? u_tint : a_color;
    v_worldPos = (u_world * a_position).xyz;
    v_normal = mat3(u_world) * a_normal;
}