/*
 * Functions to connect to an external API to get the coordinates of agents
 *
 * Gilberto Echeverria
 * 2026-09-04
 */


'use strict';

import { randomColor } from '../libs/color.ts';
import { Object3DProgram } from './object3d_multi_shader';
import { Scene } from '../libs/scene_multi_shader.js';
import asphaltUrl from '../assets/textures/road_asphalt.png';
import sidewalkUrl from '../assets/textures/road_sidewalk.png';

// Define the agent server URI
const agent_server_uri = "http://localhost:8585/";

// Initialize arrays to store agents and obstacles
export const agents: Object3DProgram[] = [];
export const mapObjects: Object3DProgram[] = [];
export const buildingObjects: Object3DProgram[] = [];
export const obstacles: Object3DProgram[] = [];
export const lightObjects = new Map<string, Object3DProgram>();
export const mapSize = { width: 36, height: 35 };
// Textures of the traffic light model (red / green), loaded before getCityMap
export const lightTextures: { red?: WebGLTexture; green?: WebGLTexture } = {};
// Max point lights sent to the shader
const MAX_LIGHTS = 64;
// RGB color emitted by a traffic light, by state
const LIGHT_COLORS = { green: [0.25, 1.0, 0.45], red: [1.0, 0.12, 0.08] };
const lightSlot = new Map<string, number>(); 
// Point lights as flat arrays for the shader: x,y,z and r,g,b per light
export const lightSources = { count: 0, pos: [] as number[], color: [] as number[] };
const LIGHT_SCALE = 0.45; // the model is 3 units tall; a cell is 1 unit
// Yaw of the car for each direction (the front of the model is +x)
const YAW: Record<string, number> = {
    Right: 0, Left: Math.PI, Up: -Math.PI / 2, Down: Math.PI / 2,
};

// Define the data object to send to the server
const initData = {
    NAgents: 20,
    width: 28,
    height: 28
};


/* FUNCTIONS FOR THE INTERACTION WITH THE MESA SERVER */

/*
 * Initializes the agents model by sending a POST request to the agent server.
 */
export async function initAgentsModel() {
    try {
        // Send a POST request to the agent server to initialize the model
        let response = await fetch(agent_server_uri + "init", {
            method: 'POST',
            headers: { 'Content-Type':'application/json' },
            body: JSON.stringify(initData)
        });

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON and log the message
            let result = await response.json();
            console.log(result.message);
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Retrieves the current positions of all agents from the agent server.
 */
export async function getAgents(scene: Scene, name: string) {
    try {
        const response = await fetch(agent_server_uri + "getAgents");
        if (!response.ok) return;
        const result = await response.json();

        // Ids present in this response, to detect cars that were removed
        const ids = new Set<string>();
        for (const agent of result.positions) {
            ids.add(agent.id);
            let car = agents.find((o) => o.id == agent.id);
            if (car == undefined) {
                car = scene.duplicateObject(name + agent.id, 'car_body');
                car.id = agent.id;
                car.setPosition(agent.x, 0, agent.z);
                car.oldPosArray = car.posArray;
                agents.push(car);
            } else {
                car.oldPosArray = car.posArray;
                car.setPosition(agent.x, 0, agent.z);
            }
            // Target direction. The scene turns the car smoothly towards it
            car.transforms.rr.y = YAW[agent.direction];
        }

        // Cars that reached their destination are no longer in the list
        for (let i = agents.length - 1; i >= 0; i--) {
            if (!ids.has(agents[i].id)) agents.splice(i, 1);
        }
    } catch (error) {
        console.log(error);
    }
}

/*
 * Retrieves the current positions of all obstacles from the agent server.
 */
export async function getObstacles(
    scene: Scene,
    name: string,
) {
    try {
        // Send a GET request to the agent server to retrieve the obstacle positions
        let response = await fetch(agent_server_uri + "getObstacles");

        // Check if the response was successful
        if (response.ok) {
            // Parse the response as JSON
            let result = await response.json();

            // Create new obstacles and add them to the obstacles array
            for (const obstacle of result.positions) {
                const newObstacle = scene.duplicateObject(name + obstacle.id, name, randomColor());
                newObstacle.id = obstacle.id;
                newObstacle.setPosition(obstacle.x, obstacle.y, obstacle.z);
                obstacles.push(newObstacle);
            }
            // Log the obstacles array
            //console.log("Obstacles:", obstacles);
        }

    } catch (error) {
        // Log any errors that occur during the request
        console.log(error);
    }
}

/*
 * Asks the server for the state of every traffic light, then swaps the lamp texture and the color of its point light (green / red).
 */
export async function updateLights() {
    try {
        const response = await fetch(agent_server_uri + "getTrafficLights");
        const lights = (await response.json()).positions;
        for (const l of lights) {
            const lamp = lightObjects.get(l.id);
            // Lamp texture follows the state
            if (lamp) lamp.texture = (l.state ? lightTextures.green : lightTextures.red) ?? null;
            const slot = lightSlot.get(l.id);
            // Same for the color of its point light
            if (slot !== undefined) {
                lightSources.color.splice(slot * 3, 3, ...(l.state ? LIGHT_COLORS.green : LIGHT_COLORS.red));
            }
        }
    } catch (error) {
        console.log(error);
    }
}

// Returns false when the server says the simulation has stopped
export async function update(scene: Scene, name: string): Promise<boolean> {
    try {
        const response = await fetch(agent_server_uri + "update");
        if (response.ok) {
            const result = await response.json();
            // Lights first and cars last, so both are drawn from the same step
            await updateLights();
            await getAgents(scene, name);
            if (!result.running) console.log("Simulation stopped: no more cars can be added");
            return result.running;
        }
    } catch (error) {
        console.log(error);
    }
    return true;
}

// Picks a model for a small block, long and thin = strip mall, otherwise a shop
function pickShop(w: number, d: number, index: number): string {
    const long = Math.max(w, d), short = Math.min(w, d);
    if (long / short >= 3) return 'shop_strip';
    return index % 2 === 0 ? 'shop_seven' : 'shop_market';
}

// Size and orientation of a shop on its block. Returns [scale, yaw].
function shopTransform(model: string, w: number, d: number, index: number):
        [{ x: number; y: number; z: number }, number] {
    const h = Math.min(1.8, 0.9 + 0.25 * Math.min(w, d));
    const longAlongX = w >= d;
    if (model === 'shop_strip') {
        // The strip mall is long along z
        return longAlongX
            ? [{ x: d - 0.2, y: h, z: w - 0.2 }, Math.PI / 2]
            : [{ x: w - 0.2, y: h, z: d - 0.2 }, 0];
    }
    // seven / market are wider along x; some of them face the other way for variety
    const flip = index % 3 === 0 ? Math.PI : 0;
    return longAlongX
        ? [{ x: w - 0.2, y: h, z: d - 0.2 }, flip]
        : [{ x: d - 0.2, y: h, z: w - 0.2 }, Math.PI / 2 + flip];
}

// Canvas with the whole floor, built in getCityMap and used as ground texture
export const ground: { canvas: HTMLCanvasElement | null } = { canvas: null };

// Unit vector (x, z) of each direction; Up is +z
const DIR_VEC: Record<string, [number, number]> = {
    Right: [1, 0], Left: [-1, 0], Up: [0, 1], Down: [0, -1],
};
// Opposite direction, to detect the lane of the other way
const OPPOSITE: Record<string, string> = {
    Right: 'Left', Left: 'Right', Up: 'Down', Down: 'Up',
};

// Loads an image and waits until it is ready
function loadImage(url: string): Promise<HTMLImageElement> {
    return new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = reject;
        img.src = url;
    });
}

// Paints the whole floor of the map on one canvas: sidewalk, asphalt and road markings
async function buildGround(roads: any[], lights: any[], width: number, height: number) : Promise<HTMLCanvasElement> {
    const S = Math.min(96, Math.floor(4096 / Math.max(width, height)));   // pixels per cell
    const canvas = document.createElement('canvas');
    canvas.width = width * S;
    canvas.height = height * S;
    const ctx = canvas.getContext('2d')!;
    const [asphalt, sidewalk] = await Promise.all([loadImage(asphaltUrl), loadImage(sidewalkUrl)]);

    // Sidewalk everywhere (one texture covers 2x2 cells)
    const pattern = ctx.createPattern(sidewalk, 'repeat')!;
    pattern.setTransform(new DOMMatrix().scale((2 * S) / sidewalk.width));
    ctx.fillStyle = pattern;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Direction of every road cell (the cells with a traffic light are roads too)
    const roadAt = new Map<string, string>();
    for (const r of roads) roadAt.set(r.x + ',' + r.z, r.direction);
    for (const l of lights) roadAt.set(l.x + ',' + l.z, l.direction);
    // Cells with a traffic light (they get a stop line)
    const lightCells = new Set<string>(lights.map((l: any) => l.x + ',' + l.z));

    for (const [key, dir] of roadAt) {
        const [x, z] = key.split(',').map(Number);
        const px = x * S;
        const py = (height - 1 - z) * S; // the map is flipped vertically

        // Asphalt: a different piece of the texture for each cell
        const h = (x * 7919 + z * 104729) % 9973;
        ctx.drawImage(asphalt, h % 256, (h * 31) % 256, 256, 256, px, py, S, S);

        // Skip cells with an unknown direction
        const vec = DIR_VEC[dir];
        if (!vec) continue;
        const [dx, dz] = vec;

        // Draw in the local frame of the cell, clipped to it
        ctx.save();
        ctx.beginPath();
        ctx.rect(px, py, S, S);
        ctx.clip();
        ctx.translate(px + S / 2, py + S / 2);
        ctx.rotate(Math.atan2(-dz, dx)); // local +x = driving direction, +y = right side

        // Check both sides of the road: the neighbour decides which marking goes there
        const sides = [
            { sign: 1, n: [dz, -dx] }, // right side
            { sign: -1, n: [-dz, dx] }, // left side
        ];
        for (const side of sides) {
            const neighbour = roadAt.get((x + side.n[0]) + ',' + (z + side.n[1]));
            // Stripe along the road: `off` from the edge, `th` thick
            const line = (off: number, th: number, color: string) => {
                ctx.fillStyle = color;
                ctx.fillRect(-S / 2, side.sign * (S / 2 - off) - th / 2, S, th);
            };
            if (neighbour === undefined) { // curb
                line(0.03 * S, 0.06 * S, 'rgb(150,155,168)');
                line(0.11 * S, 0.045 * S, 'rgba(235,240,245,0.9)');
            } else if (neighbour === OPPOSITE[dir]) { // opposite lane: double yellow
                line(0.05 * S, 0.04 * S, '#ffc830');
            } else if (neighbour === dir) { // same direction: dashed white
                ctx.fillStyle = 'rgba(235,238,245,0.85)';
                ctx.fillRect(-0.2 * S, side.sign * S / 2 - 0.03 * S, 0.4 * S, 0.06 * S);
            }
            // crossing road: no line (intersection)
        }

        if (lightCells.has(key)) { // stop line on the entry edge
            ctx.fillStyle = 'rgba(240,242,248,0.95)';
            ctx.fillRect(-S / 2 + 0.03 * S, -S / 2, 0.09 * S, S);
        }
        ctx.restore();
    }
    return canvas;
}

/*
 * Gets the static map from the server and places a scaled copy of the
 * base cube for every element.
 */
export async function getCityMap(scene: Scene) {
    try {
        const get = async (path: string) =>
            (await fetch(agent_server_uri + path)).json();

        const roads = (await get("getRoads")).positions;
        const lights = (await get("getTrafficLights")).positions;
        const info = await get("getBuildings");
        const buildings = info.buildings;
        // Real size of the map (used by the ground and the camera)
        mapSize.width = info.width;
        mapSize.height = info.height;
        // Paint the whole floor once
        ground.canvas = await buildGround(roads, lights, info.width, info.height);

        // Reset the light sources in case the map is loaded again
        lightSlot.clear();
        lightSources.pos.length = 0;
        lightSources.color.length = 0;

        // Traffic lights, flat tile + a thin tall box that changes color
        for (const l of lights) {
            const lamp = scene.duplicateObject("streetlight_" + l.id, 'streetlight');
            lamp.setPosition(l.x, 0, l.z);
            // Pole yaw from the street direction
            lamp.transforms.rr.y = (l.direction === 'Up' || l.direction === 'Down') ? Math.PI / 2 : 0;
            lamp.transforms.s = { x: LIGHT_SCALE, y: LIGHT_SCALE, z: LIGHT_SCALE };
            // Initial texture according to the current state
            lamp.texture = (l.state ? lightTextures.green : lightTextures.red) ?? null;
            buildingObjects.push(lamp);
            lightObjects.set(l.id, lamp);
            if (lightSlot.size < MAX_LIGHTS) {
                // The lamp hangs at the end of the arm (model: y = 2.45, arm = 1.53)
                const yaw = lamp.transforms.rr.y;
                const arm = 1.53 * LIGHT_SCALE;
                lightSlot.set(l.id, lightSlot.size);
                lightSources.pos.push(l.x + arm * Math.sin(yaw), 2.45 * LIGHT_SCALE, l.z + arm * Math.cos(yaw));
                lightSources.color.push(...(l.state ? LIGHT_COLORS.green : LIGHT_COLORS.red));
                lightSources.count = lightSlot.size;
            }
        }

        const R1 = 2.0;
        const R2 = 2.8;
        let shopIndex = 0;
        for (const b of buildings) {
            const w = b.xMax - b.xMin + 1;
            const d = b.zMax - b.zMin + 1;
            const cx = (b.xMin + b.xMax) / 2;
            const cz = (b.zMin + b.zMax) / 2;

            // Small blocks get a shop model
            if (Math.min(w, d) < 3) {
                const shopName = pickShop(w, d, shopIndex);
                const [sca, yaw] = shopTransform(shopName, w, d, shopIndex);
                const shop = scene.duplicateObject("shop_" + b.id, shopName);
                shop.setPosition(cx, 0, cz);
                shop.transforms.rr.y = yaw;
                shop.transforms.s = sca;
                buildingObjects.push(shop);
                shopIndex++;
                continue;
            }

            // Pick the model whose proportions are closest to this block
            const R = Math.max(w, d) / Math.min(w, d);
            const useModel2 = Math.abs(Math.log(R / R2)) < Math.abs(Math.log(R / R1));
            const model = useModel2 ? 'building2' : 'building1';

            // Rotate 90 degrees when the model's long side doesn't match the block's
            const rotate = (!useModel2) !== (w >= d);
            const height = Math.min(10, 3 + Math.sqrt(w * d));

            const obj = scene.duplicateObject("model_" + b.id, model);
            obj.setPosition(cx, 0, cz);
            if (rotate) {
                obj.transforms.rr.y = Math.PI / 2;
                obj.transforms.s = { x: d - 0.2, y: height, z: w - 0.2 };
            } else {
                obj.transforms.s = { x: w - 0.2, y: height, z: d - 0.2 };
            }
            buildingObjects.push(obj);
        }
    } catch (error) {
        console.log(error);
    }
}