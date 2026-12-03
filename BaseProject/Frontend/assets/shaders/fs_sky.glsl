#version 300 es
precision highp float;

in vec2 v_texCoord;

uniform sampler2D u_texture;

out vec4 outColor;

void main() {
    outColor = vec4(texture(u_texture, v_texCoord).rgb, 1.0);
}