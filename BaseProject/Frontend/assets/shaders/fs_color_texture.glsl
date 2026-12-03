#version 300 es
precision highp float;

// Maximum number of point lights that has to match MAX_LIGHTS in api_connection.ts
const int MAX_LIGHTS = 64;

in vec3 v_worldPos;
in vec3 v_normal;
in vec2 v_texCoord;

uniform sampler2D u_texture;
uniform vec3 u_viewWorldPosition; // camera position, needed for the specular highlight

// Lighting set once per frame from random_agents.ts
uniform vec3 u_ambientLight;
uniform int u_lightCount; // how many entries of the arrays are in use
uniform vec3 u_lightPos[MAX_LIGHTS]; // world position of each traffic light
uniform vec3 u_lightColor[MAX_LIGHTS]; // red or green, changes with the light state
uniform float u_lightRadius; // distance at which a light stops reaching
uniform float u_lightIntensity; // brightness of the point lights

out vec4 outColor;

void main() {
    // The texture gives the base color of the surface
    vec3 albedo = texture(u_texture, v_texCoord).rgb;
    // The normal must be normalized again
    vec3 normal = normalize(v_normal);
    // Direction from the surface to the camera
    vec3 toView = normalize(u_viewWorldPosition - v_worldPos);

    vec3 diffuseSum = vec3(0.0); // light scattered in all directions
    vec3 specularSum = vec3(0.0); // shiny highlight

    // Add the contribution of every traffic light
    for (int i = 0; i < MAX_LIGHTS; i++) {
        if (i >= u_lightCount) break;

        vec3 toLight = u_lightPos[i] - v_worldPos;
        float dist = length(toLight);
        // Too far away, this light does not affect the fragment
        if (dist >= u_lightRadius) continue;
        toLight /= dist;

        // Attenuation= 1 next to the light, 0 at the radius, smooth in between
        float att = 1.0 - dist / u_lightRadius;
        att *= att;

        // Diffuse
        float diffuse = max(dot(normal, toLight), 0.0);

        // Specular (Phong): mirror the light direction around the normal
        vec3 reflection = reflect(-toLight, normal);
        // The exponent 24 sets how tight the highlight is.
        float specular = pow(max(dot(reflection, toView), 0.0), 24.0) * step(0.0, diffuse);

        // Color of this light, scaled by intensity and distance
        vec3 lightColor = u_lightColor[i] * u_lightIntensity * att;
        diffuseSum += lightColor * diffuse;
        specularSum += lightColor * specular * 0.4; // 0.4 keeps the highlight subtle
    }
    
    outColor = vec4(albedo * (u_ambientLight + diffuseSum) + specularSum, 1.0);
}