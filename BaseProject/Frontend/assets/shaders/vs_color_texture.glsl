#version 300 es
in vec4 a_position;
in vec3 a_normal;
in vec2 a_texCoord;

uniform mat4 u_worldViewProjection;
uniform mat4 u_world;

out vec3 v_worldPos;
out vec3 v_normal;
out vec2 v_texCoord;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_worldPos = (u_world * a_position).xyz;
    v_normal = mat3(u_world) * a_normal;
    v_texCoord = a_texCoord;
}