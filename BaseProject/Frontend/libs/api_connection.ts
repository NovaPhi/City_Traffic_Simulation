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

// Define the agent server URI
const agent_server_uri = "http://localhost:8585/";

// Initialize arrays to store agents and obstacles
export const agents: Object3DProgram[] = [];
export const mapObjects: Object3DProgram[] = [];
export const buildingObjects: Object3DProgram[] = [];
export const obstacles: Object3DProgram[] = [];
export const lightObjects = new Map<string, Object3DProgram>();
export const mapSize = { width: 36, height: 35 };
const LIGHT_GREEN = [0.1, 1, 0.1, 1];
const LIGHT_RED = [1, 0.1, 0.1, 1];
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

export async function updateLights() {
    try {
        const response = await fetch(agent_server_uri + "getTrafficLights");
        if (!response.ok) return;
        const result = await response.json();
        for (const l of result.positions) {
            const obj = lightObjects.get(l.id);
            if (obj) obj.color = (l.state ? LIGHT_GREEN : LIGHT_RED) as any;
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

/*
 * Gets the static map from the server and places a scaled copy of the
 * base cube for every element.
 */
export async function getCityMap(scene: Scene, name: string) {
    try {
        const get = async (path: string) =>
            (await fetch(agent_server_uri + path)).json();

        const roads = (await get("getRoads")).positions;
        const lights = (await get("getTrafficLights")).positions;
        const info = await get("getBuildings");
        const buildings = info.buildings;
        mapSize.width = info.width;
        mapSize.height = info.height;

        const place = (id: string, color: number[], x: number, y: number, z: number,
               sx: number, sy: number, sz: number) => {
            const obj = scene.duplicateObject(name + id, name, color as any);
            obj.setPosition(x, y, z);
            obj.transforms.s = { x: sx, y: sy, z: sz };
            mapObjects.push(obj);
        };

        // Roads: flat tiles
        for (const r of roads) {
            place("road" + r.id, [0.3, 0.3, 0.3, 1], r.x, -0.05, r.z, 1, 0.1, 1);
        }

        // Traffic lights: flat tile + a thin tall box that changes color
        for (const l of lights) {
            place("ground" + l.id, [0.3, 0.3, 0.3, 1], l.x, -0.05, l.z, 1, 0.1, 1);
            place("light" + l.id, l.state ? LIGHT_GREEN : LIGHT_RED, l.x, 0.75, l.z, 0.4, 1.5, 0.4);
            lightObjects.set(l.id, mapObjects[mapObjects.length - 1]);
        }

        const R1 = 2.0;
        const R2 = 2.8;
        for (const b of buildings) {
            const w = b.xMax - b.xMin + 1;
            const d = b.zMax - b.zMin + 1;
            const cx = (b.xMin + b.xMax) / 2;
            const cz = (b.zMin + b.zMax) / 2;

            // Thin strips stay as low boxes
            if (Math.min(w, d) < 3) {
                place("building" + b.id, [0.45, 0.35, 0.3, 1],
                    cx, 0.4, cz, w - 0.1, 0.8, d - 0.1);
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