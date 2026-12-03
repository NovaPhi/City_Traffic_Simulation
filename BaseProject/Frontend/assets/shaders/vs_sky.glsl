#version 300 es

// Vertex shader for the sky sphere.
// The sky has no lighting: it only needs a position and texture coordinates.

in vec4 a_position;
in vec2 a_texCoord;

uniform mat4 u_worldViewProjection;

out vec2 v_texCoord;

void main() {
    gl_Position = u_worldViewProjection * a_position;
    v_texCoord = a_texCoord;
}