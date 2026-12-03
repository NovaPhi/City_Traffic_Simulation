#version 300 es
precision highp float;

const int MAX_LIGHTS = 64;

in vec3 v_worldPos;
in vec3 v_normal;
in vec2 v_texCoord;

uniform sampler2D u_texture;
uniform vec3 u_viewWorldPosition;

uniform vec3 u_ambientLight;
uniform int u_lightCount;
uniform vec3 u_lightPos[MAX_LIGHTS];
uniform vec3 u_lightColor[MAX_LIGHTS];
uniform float u_lightRadius;
uniform float u_lightIntensity;

out vec4 outColor;

void main() {
    vec3 albedo = texture(u_texture, v_texCoord).rgb;
    vec3 normal = normalize(v_normal);
    vec3 toView = normalize(u_viewWorldPosition - v_worldPos);

    vec3 diffuseSum = vec3(0.0);
    vec3 specularSum = vec3(0.0);
    for (int i = 0; i < MAX_LIGHTS; i++) {
        if (i >= u_lightCount) break;
        vec3 toLight = u_lightPos[i] - v_worldPos;
        float dist = length(toLight);
        if (dist >= u_lightRadius) continue;
        toLight /= dist;

        float att = 1.0 - dist / u_lightRadius;
        att *= att;

        float diffuse = max(dot(normal, toLight), 0.0);
        vec3 reflection = reflect(-toLight, normal);
        float specular = pow(max(dot(reflection, toView), 0.0), 24.0) * step(0.0, diffuse);

        vec3 lightColor = u_lightColor[i] * u_lightIntensity * att;
        diffuseSum += lightColor * diffuse;
        specularSum += lightColor * specular * 0.4;
    }

    outColor = vec4(albedo * (u_ambientLight + diffuseSum) + specularSum, 1.0);
}