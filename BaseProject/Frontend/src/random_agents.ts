/*
 * Drawing multiple objects to represent the agents from the Python server
 * Using the custom Object3D class.
 *
 * The scene shows colored cubes.
 *
 * Requires running the server from the TC2008B repo:
 * TC2008B/BaseProject/Backend/agents_server.py
 *
 * Gilberto Echeverria
 * 2026-09-04
 */


'use strict';

import * as twgl from 'twgl-base.js';
import GUI from 'lil-gui';
import { M4, V3, type Mat4, type Vec3 } from '../libs/3d-lib';
import { Scene } from '../libs/scene_multi_shader.js';
import { randomColor } from '../libs/color.ts';
import { Object3DProgram } from '../libs/object3d_multi_shader.ts';
import { Camera3D } from '../libs/camera3d.ts';
import { cubeFaceColors } from '../libs/shapes.ts';
import { ObjLoader } from '../libs/obj_loader.js';

import { agents, mapObjects, buildingObjects, mapSize, ground, initAgentsModel, update, getAgents, getCityMap, lightTextures, lightSources } from '../libs/api_connection.js';
// ground: floor image painted from the map. lightTextures: red and green traffic light textures, lightSources: position and color of the traffic lights, used as point lights in the shaders.

import vsColorGLSL from '../assets/shaders/vs_color.glsl?raw';
import fsColorGLSL from '../assets/shaders/fs_color.glsl?raw';
import vsTexGLSL from '../assets/shaders/vs_color_texture.glsl?raw';
import fsTexGLSL from '../assets/shaders/fs_color_texture.glsl?raw';
import vsSkyGLSL from '../assets/shaders/vs_sky.glsl?raw';
import fsSkyGLSL from '../assets/shaders/fs_sky.glsl?raw';
import building1Obj from '../assets/models/BUILDING1.obj?raw';
import building2Obj from '../assets/models/BUILDING2.obj?raw';
import building1Tex from '../assets/textures/BUILDING1_cyberpunk_texture.png';
import building2Tex from '../assets/textures/BUILDING2_cyberpunk_texture.png';
import carObj from '../assets/models/caliburn_body.obj?raw';
import wheelObj from '../assets/models/caliburn_wheel.obj?raw';
import carTex from '../assets/textures/car_texture.png';
import sevenObj from '../assets/models/sevenEreven.obj?raw';
import marketObj from '../assets/models/SUpaMarrkat.obj?raw';
import stripObj from '../assets/models/shtripmarr.obj?raw';
import sevenTex from '../assets/textures/shop_seven.png';
import marketTex from '../assets/textures/shop_market.png';
import stripTex from '../assets/textures/shop_strip.png';
import lightObj from '../assets/models/light_uv.obj?raw';
import lightRedTex from '../assets/textures/light_red.png';
import lightGreenTex from '../assets/textures/light_green.png';
import skyTex from '../assets/textures/sky.jpg';

// Centers the model in x/z, puts its base at y = 0 and scales it to a 1x1x1 box
function normalizeModel(arrays: any): void {
    const data = arrays.a_position.data;
    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < data.length; i += 3) {
        for (let k = 0; k < 3; k++) {
            min[k] = Math.min(min[k], data[i + k]);
            max[k] = Math.max(max[k], data[i + k]);
        }
    }
    for (let i = 0; i < data.length; i += 3) {
        data[i]     = (data[i]     - (min[0] + max[0]) / 2) / (max[0] - min[0]);
        data[i + 1] = (data[i + 1] - min[1]) / (max[1] - min[1]);
        data[i + 2] = (data[i + 2] - (min[2] + max[2]) / 2) / (max[2] - min[2]);
    }
}

const CAR_SCALE = 0.17; // The model is 5.25 long: this makes it ~0.9 of a cell
const CAR_CENTER_X = 0.075; // Center of the body along its length
// Radius of a wheel in the model: used to know how much it turns for the distance rolled
const WHEEL_RADIUS = 0.351;
// Position of each wheel in the model
// front: only the front wheels turn when the car steers
const WHEELS = [
    { x:  1.5, y: 0.38, z:  0.92, front: true  },
    { x:  1.5, y: 0.38, z: -0.92, front: true  },
    { x: -1.5, y: 0.38, z:  0.92, front: false },
    { x: -1.5, y: 0.38, z: -0.92, front: false },
];

type CarPose = { x: number; z: number; yaw: number };

// Point on the curve for a car
// The curve starts in the middle between the previous cell and the current one and ends in the middle between the current cell and the next one, using the center of the current cell as the
// control point. This makes turns and lane changes smooth.
function carPose(st: any, from: number[], to: number[], t: number, fallbackYaw: number): CarPose {
    const fx = from[0], fz = from[2], tx = to[0], tz = to[2];
    // Not moving means the car is waiting (red light or another car in front)
    const moving = fx !== tx || fz !== tz;

    // A new segment started, remember the cell we came from
    if (moving && (st.fx !== fx || st.fz !== fz || st.tx !== tx || st.tz !== tz)) {
        if (st.fx !== undefined && (st.fx !== st.tx || st.fz !== st.tz)) {
            st.px = st.fx; st.pz = st.fz; // previous cell
        } else if (st.px === undefined) {
            st.px = fx; st.pz = fz; // just spawned: no previous cell
        }
        st.fx = fx; st.fz = fz; st.tx = tx; st.tz = tz;
    }
    if (!moving) {
        // Waiting in a cell, stay where the last curve ended
        return { x: st.cx ?? fx, z: st.cz ?? fz, yaw: st.curYaw ?? fallbackYaw };
    }

    const sx = (st.px + fx) / 2, sz = (st.pz + fz) / 2; // start
    const ex = (fx + tx) / 2,    ez = (fz + tz) / 2; // end
    const u = 1 - t;
    const x = u * u * sx + 2 * u * t * fx + t * t * ex;
    const z = u * u * sz + 2 * u * t * fz + t * t * ez;

    // Tangent of the curve = direction the car is really moving
    let dx = 2 * u * (fx - sx) + 2 * t * (ex - fx);
    let dz = 2 * u * (fz - sz) + 2 * t * (ez - fz);
    if (dx === 0 && dz === 0) { dx = tx - fx; dz = tz - fz; }
    const yaw = Math.atan2(-dz, dx); // same convention as YAW (Right 0, Up -π/2)

    st.cx = x; st.cz = z; st.curYaw = yaw;
    return { x, z, yaw };
}

// Radius of the sky sphere
const SKY_RADIUS = 100;

// Unit sphere with texture coordinates for an equirectangular image
function createSphere(latSteps = 32, lonSteps = 64): twgl.Arrays {
    const position: number[] = [];
    const texCoord: number[] = [];
    const indices: number[] = [];
    for (let i = 0; i <= latSteps; i++) {
        // Latitude of this ring of vertices
        const theta = (i / latSteps) * Math.PI; // 0 at the top, PI at the bottom
        for (let j = 0; j <= lonSteps; j++) {
            // Longitude: around the vertical axis. The last column repeats the first one (the seam)
            const phi = (j / lonSteps) * 2 * Math.PI;
            position.push(Math.sin(theta) * Math.cos(phi), Math.cos(theta), Math.sin(theta) * Math.sin(phi));
            // v is 1 at the top of the image, because the texture is loaded with flipY
            texCoord.push(j / lonSteps, 1 - i / latSteps);
        }
    }
    // Two triangles for each quad of the grid
    for (let i = 0; i < latSteps; i++) {
        for (let j = 0; j < lonSteps; j++) {
            const a = i * (lonSteps + 1) + j;
            const b = a + lonSteps + 1;
            indices.push(a, b, a + 1, a + 1, b, b + 1);
        }
    }
    return {
        a_position: { numComponents: 3, data: position },
        a_texCoord: { numComponents: 2, data: texCoord },
        indices,
    };
}

class APIConnectionScene extends Scene {

    settings = {
        // Speed in degrees
        rotationSpeed: {
            x: 10,
            y: 10,
            z: 10,
        },
        updateDelay: 1000,
        // Lighting 
        ambient: [0.808, 0.839, 0.663],
        // Distance at which a traffic light stops lighting its surroundings
        lightRadius: 4.0,
        // Brightness of the traffic lights
        lightIntensity: 1.6,
    };

    camera: Camera3D;
    object: Object3DProgram;
    elapsed: number = 0;
    running: boolean = true;
    // True while waiting for the server, so two updates never run at the same time
    updating: boolean = false;
    // State of each car for the animation: heading, distance rolled and last position drawn
    carState = new WeakMap<Object3DProgram,
        { yaw: number; travel: number; lastX: number; lastZ: number }>();
    // Texture shared by the car body and the wheels
    carTexture!: WebGLTexture;

    constructor(gl: WebGL2RenderingContext) {
        super(gl, {
            color: {vs: vsColorGLSL, fs: fsColorGLSL},
            texture: {vs: vsTexGLSL, fs: fsTexGLSL},
            sky: { vs: vsSkyGLSL, fs: fsSkyGLSL },
        });

        // Models that are duplicated for every block of the map
        this.addBuildingTemplate('building1', building1Obj, building1Tex);
        this.addBuildingTemplate('building2', building2Obj, building2Tex);
        this.addBuildingTemplate('shop_seven', sevenObj, sevenTex);
        this.addBuildingTemplate('shop_market', marketObj, marketTex);
        this.addBuildingTemplate('shop_strip', stripObj, stripTex);
        // Car body and wheel, drawn once per car
        this.addCarTemplates();
        // Traffic light model and its two textures
        this.addLightTemplate();
        // Sphere for the background
        this.addSky();

        // Configure the camera for this scene
        this.camera = new Camera3D(
            0, // ID
            50, // Distance to target
            0, // Azimut
            1.0, // Elevation
            [0, 0, 0],
            [17, 0, 16.5]);
        // Place the camera in a different position, where it can view the scene
        this.camera.panOffset = [0, 8, 0];
        // Make the camera respond to keyboard events
        this.camera.setupControls();

        // Create a base cube object to be replicated in the scene
        this.object = this.addObject('cube', 'color', cubeFaceColors(0.5), randomColor());
    }

    prepareObject(object: Object3DProgram, viewProjectionMatrix: Mat4): void {
        // Get the WebGL context and program info

        // Prepare the vector for translation and scale
        const v3_tra: Vec3 = object.posArray;
        const v3_sca: Vec3 = object.scaArray;

        // Create the individual transform matrices
        const scaMat: Mat4 = M4.scale(v3_sca);
        const rotXMat: Mat4 = M4.rotationX(object.transforms.rr.x);
        const rotYMat: Mat4 = M4.rotationY(object.transforms.rr.y);
        const rotZMat: Mat4 = M4.rotationZ(object.transforms.rr.z);
        const traMat: Mat4 = M4.translation(v3_tra);

        // Create the composite matrix with all transformations
        let transforms: Mat4 = M4.identity();
        transforms = M4.multiply(scaMat, transforms);
        transforms = M4.multiply(rotXMat, transforms);
        transforms = M4.multiply(rotYMat, transforms);
        transforms = M4.multiply(rotZMat, transforms);
        transforms = M4.multiply(traMat, transforms);

        // Apply the projection to the final matrix for the World-View-Projection
        const wvpMat: Mat4 = M4.multiply(viewProjectionMatrix, transforms);

        // The matrix to be used for normal transformations
        const normalMat = M4.transpose(M4.inverse(transforms));

        let uniforms = {
            u_world: transforms,
            u_worldViewProjection: wvpMat,
            u_worldInverseTransform: normalMat,
            u_ambientColor: object.color,
            u_diffuseColor: object.color,
            u_specularColor: object.color,
            u_shininess: object.shininess,
            u_tint: object.color
        }

        this.drawObject('cube', uniforms);
    }

    // Loads a model with its texture and keeps it as a template that is duplicated for each block
    addBuildingTemplate(name: string, objString: string, textureUrl: string): void {
        const arrays: any = new ObjLoader().loadObj(objString);
        // Every model is scaled to a 1x1x1 box, so each block can give it its own size
        normalizeModel(arrays);
        const object = this.addObject(name, 'texture', arrays, [1, 1, 1, 1]);
        object.texture = twgl.createTexture(this.gl, { flipY: true, src: textureUrl });
    }

    // Loads the traffic light model. It keeps its own size, with the base of the pole at y = 0
    addLightTemplate(): void {
        const arrays: any = new ObjLoader().loadObj(lightObj);
        const object = this.addObject('streetlight', 'texture', arrays, [1, 1, 1, 1]);
        // The two textures are kept to switch between them when the light changes color
        lightTextures.red = twgl.createTexture(this.gl, { flipY: true, src: lightRedTex });
        lightTextures.green = twgl.createTexture(this.gl, { flipY: true, src: lightGreenTex });
        object.texture = lightTextures.red ?? null;
    }

    // Creates the floor of the city as one flat rectangle that covers the whole map and uses the image painted in api_connection.ts as its texture
    addGround(): void {
        // Nothing to draw if the image was not created
        if (!ground.canvas) return;
        // Just below y = 0, so the cars and the buildings do not flicker against it
        const w = mapSize.width, h = mapSize.height, y = -0.02;
        // Four corners, with normals pointing up and texture coordinates covering the whole image
        const arrays: any = {
            a_position: { numComponents: 3, data: [-0.5, y, -0.5,  w - 0.5, y, -0.5,  w - 0.5, y, h - 0.5,  -0.5, y, h - 0.5] },
            a_normal: { numComponents: 3, data: [0, 1, 0,  0, 1, 0,  0, 1, 0,  0, 1, 0] },
            a_texCoord: { numComponents: 2, data: [0, 0,  1, 0,  1, 1,  0, 1] },
            // Two triangles, facing up
            indices: [0, 3, 2,  0, 2, 1],
        };
        const object = this.addObject('ground', 'texture', arrays, [1, 1, 1, 1]);
        const { gl } = this;
        object.texture = twgl.createTexture(gl, {
            src: ground.canvas,
            flipY: true,
            wrapS: gl.CLAMP_TO_EDGE,
            wrapT: gl.CLAMP_TO_EDGE,
        });
        // Sharper road lines when the camera looks at the floor at an angle
        const ext = gl.getExtension('EXT_texture_filter_anisotropic');
        if (ext) {
            gl.bindTexture(gl.TEXTURE_2D, object.texture);
            gl.texParameterf(gl.TEXTURE_2D, ext.TEXTURE_MAX_ANISOTROPY_EXT, 8);
        }
        buildingObjects.push(object); // renderBuildings draws it
    }

    // Creates the sphere for the background and loads the sky texture
    addSky(): void {
        const sky = this.addObject('sky', 'sky', createSphere(), [1, 1, 1, 1]);
        const { gl } = this;
        sky.texture = twgl.createTexture(gl, {
            src: skyTex,
            flipY: true,
            wrapS: gl.REPEAT,
            wrapT: gl.CLAMP_TO_EDGE,
        });
    }

    // Draws the sky. It is the first thing drawn each frame, so everything else goes on top of it
    renderSky(viewProjectionMatrix: Mat4): void {
        const { gl } = this;
        const sky = this.getObject('sky');

        // The sphere follows the camera, so the camera is always inside it
        let m: Mat4 = M4.scale(V3.create(SKY_RADIUS, SKY_RADIUS, SKY_RADIUS));
        m = M4.multiply(M4.translation(this.camera.posArray), m);

        // The sky has its own program, without lighting
        gl.useProgram(sky.programInfo.program);
        twgl.setUniforms(sky.programInfo, {
            u_worldViewProjection: M4.multiply(viewProjectionMatrix, m),
            u_texture: sky.texture,
        });
        gl.depthMask(false); // the sky never hides anything
        gl.disable(gl.CULL_FACE); // we see the sphere from the inside
        gl.bindVertexArray(sky.vao);
        twgl.drawBufferInfo(gl, sky.bufferInfo);
        gl.enable(gl.CULL_FACE);
        gl.depthMask(true);
    }

    // Draws the objects made from templates: buildings, shops, traffic lights and the ground
    renderBuildings(viewProjectionMatrix: Mat4): void {
        const { gl } = this;
        for (const object of buildingObjects) {
            // World matrix: T * Ry * S. The shaders need it for the lighting
            let m: Mat4 = M4.identity();
            m = M4.multiply(M4.scale(object.scaArray), m);
            m = M4.multiply(M4.rotationY(object.transforms.rr.y), m);
            m = M4.multiply(M4.translation(object.posArray), m);

            gl.useProgram(object.programInfo.program);
            twgl.setUniforms(object.programInfo, {
                u_worldViewProjection: M4.multiply(viewProjectionMatrix, m),
                u_world: m,
                u_texture: object.texture,
            });
            gl.bindVertexArray(object.vao);
            twgl.drawBufferInfo(gl, object.bufferInfo);
        }
    }

    // Loads the car body and the wheel as two separate objects, so the wheels can move on their own
    addCarTemplates(): void {
        this.carTexture = twgl.createTexture(this.gl, { flipY: true, src: carTex });
        const models: [string, string][] = [['car_body', carObj], ['car_wheel', wheelObj]];
        for (const [name, objString] of models) {
            const arrays: any = new ObjLoader().loadObj(objString);
            this.addObject(name, 'texture', arrays, [1, 1, 1, 1]);
        }
    }
    // Draws one part of a car (body or wheel) with the car texture. world is the matrix of that part
    drawTextured(object: Object3DProgram, world: Mat4, viewProjectionMatrix: Mat4): void {
        const { gl } = this;
        twgl.setUniforms(object.programInfo, {
            u_worldViewProjection: M4.multiply(viewProjectionMatrix, world),
            u_world: world,
            u_texture: this.carTexture,
        });
        gl.bindVertexArray(object.vao);
        twgl.drawBufferInfo(gl, object.bufferInfo);
    }

    // Function to do the actual display of the scene
    async render(deltaTime: number): Promise<number> {
        const { gl } = this;

        // Clear the canvas
        gl.clearColor(0, 0, 0, 1);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

        // Tell webgl to cull faces
        gl.enable(gl.CULL_FACE);
        gl.enable(gl.DEPTH_TEST);

        // Scene uniforms
        const globalUniforms = {
            u_viewWorldPosition: this.camera.posArray,
            // Lighting: the ambient light and the traffic lights as point lights
            u_ambientLight: this.settings.ambient,
            u_lightRadius: this.settings.lightRadius,
            u_lightIntensity: this.settings.lightIntensity,
            u_lightCount: lightSources.count,
            u_lightPos: lightSources.pos,
            u_lightColor: lightSources.color,
        }
        // Set the global uniforms for all the programs used
        for (const [_name, program] of this.programs) {
            gl.useProgram(program.program);
            twgl.setUniforms(program, globalUniforms);
        }

        // Check for camera keys and update the camera position
        this.camera.checkKeys();
        const viewProjectionMatrix = this.camera.setupViewProjection(gl);
        // The sky goes first, so everything else is drawn on top of it
        this.renderSky(viewProjectionMatrix);

        this.renderMap(viewProjectionMatrix);
        this.renderBuildings(viewProjectionMatrix);
        this.renderAgents(viewProjectionMatrix, deltaTime);

        // Update the scene after the elapsed duration
        if (this.running && !this.updating && this.elapsed >= this.settings.updateDelay) {
            // While the server answers, the scene waits. The time restarts when the new positions arrive, so the cars always move between the old and the new cell
            this.updating = true;
            this.running = await update(this, 'cube');
            this.elapsed = 0;
            this.updating = false;
        } else if (!this.updating) {
            this.elapsed += deltaTime;
        }

        return 0;
    }

    renderMap(viewProjectionMatrix: Mat4): void {
        for (const object of mapObjects) {
            this.prepareObject(object, viewProjectionMatrix);
        }
    }

    renderAgents(viewProjectionMatrix: Mat4, deltaTime: number): void {
        const { gl } = this;
        // How far the cars are between the old and the new cell, from 0 to 1
        const t = Math.min(this.elapsed / Math.max(this.settings.updateDelay, 1), 1);
        // The wheel model is drawn four times for each car
        const wheel = this.getObject('car_wheel');
        gl.useProgram(this.getProgram('texture').program);

        for (const car of agents) {
            // Old cell and new cell of the car
            const from = car.oldPosArray as unknown as number[];
            const toT = car.transforms.t;
            const to = [toT.x, 0, toT.z];

            // Animation state of this car, created the first time it is drawn
            let state = this.carState.get(car);
            if (!state) {
                state = { yaw: car.transforms.rr.y, travel: 0, lastX: from[0], lastZ: from[2] };
                this.carState.set(car, state);
            }

            // Position and heading come from the same curve, so the car always looks where it is going 
            const pose = carPose(state, from, to, t, car.transforms.rr.y);
            const x = pose.x;
            const z = pose.z;

            // Front wheels turn according to how fast the heading is changing
            let dYaw = pose.yaw - state.yaw;
            dYaw = Math.atan2(Math.sin(dYaw), Math.cos(dYaw));
            const yawRate = deltaTime > 0 ? dYaw / deltaTime : 0;
            const steer = Math.max(-0.5, Math.min(0.5, yawRate * 150));
            state.yaw = pose.yaw;

            // Distance rolled: the wheels spin as much as the car moved
            state.travel += Math.hypot(x - state.lastX, z - state.lastZ);
            state.lastX = x;
            state.lastZ = z;
            const spin = -state.travel / (WHEEL_RADIUS * CAR_SCALE);

            // Car matrix: T(position) * Ry(yaw) * S(scale) * T(-center)
            let carMat: Mat4 = M4.translation(V3.create(-CAR_CENTER_X, 0, 0));
            carMat = M4.multiply(M4.scale(V3.create(CAR_SCALE, CAR_SCALE, CAR_SCALE)), carMat);
            carMat = M4.multiply(M4.rotationY(state.yaw), carMat);
            carMat = M4.multiply(M4.translation(V3.create(x, 0, z)), carMat);
            this.drawTextured(car, carMat, viewProjectionMatrix);

            // Each wheel is a child of the car:
            // carMat * T(wheel position) * Ry(steering) * Rz(spin)
            for (const w of WHEELS) {
                let wheelMat: Mat4 = M4.rotationZ(spin);
                if (w.front) wheelMat = M4.multiply(M4.rotationY(steer), wheelMat);
                wheelMat = M4.multiply(M4.translation(V3.create(w.x, w.y, w.z)), wheelMat);
                wheelMat = M4.multiply(carMat, wheelMat);
                this.drawTextured(wheel, wheelMat, viewProjectionMatrix);
            }
        }
    }


    // Setup UI controls to transform the object
    setupUI() {
        const gui = new GUI();

        const animFolder = gui.addFolder('Animation:')

        animFolder.add( this.settings, 'updateDelay', 0, 2000)

        // Controls for the lighting
        const lightFolder = gui.addFolder('Lights');
        lightFolder.addColor(this.settings, 'ambient').name('Ambient');
        lightFolder.add(this.settings, 'lightRadius', 1, 10).name('Radius');
        lightFolder.add(this.settings, 'lightIntensity', 0, 4).name('Intensity');
    }
}

/*
 * Main function to initialize the WebGL context, create the scene, and set up the UI.
 */
async function main(): Promise<number> {
    const canvas = document.querySelector('canvas');
    if (!canvas) {
        throw new Error('No canvas element found in the document');
    }

    const gl = canvas.getContext('webgl2');
    if (!gl) {
        throw new Error('WebGL2 is not supported by this browser');
    }

    const scene = new APIConnectionScene(gl);

    // Initialize the agents model
    await initAgentsModel();

    // Get the agents and obstacles
    await getAgents(scene, 'cube');
    // Create the city: buildings, shops and traffic lights, and the image for the floor
    await getCityMap(scene);
    // The floor needs the map size and its image, so it is created after getCityMap
    scene.addGround();

    scene.setupUI();
    scene.draw(0);

    return 0;
}

main()