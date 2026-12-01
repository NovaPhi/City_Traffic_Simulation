#version 300 es
in vec4 a_position;
in vec4 a_color;

uniform mat4 u_worldViewProjection;
uniform vec4 u_tint;

out vec4 v_color;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_color = u_tint.a > 0.0 ? u_tint : a_color;
}