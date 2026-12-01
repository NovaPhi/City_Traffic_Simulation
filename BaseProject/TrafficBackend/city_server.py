# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Python flask server to interact with webGL.
# Octavio Navarro. 2024

import os
from flask import Flask, request, jsonify
from flask_cors import CORS, cross_origin
from traffic_base.agent import *
from traffic_base.model import CityModel

# Size of the board:
number_agents = 10
width = 28
height = 28
cityModel = None
currentStep = 0

# This application will be used to interact with WebGL
app = Flask("Traffic example")
cors = CORS(app, origins=["http://localhost"])

def collect(cls, extra=None):
    out = []
    for cell in cityModel.grid.all_cells:
        for a in cell.agents:
            if isinstance(a, cls):
                item = {"id": str(a.unique_id),
                        "x": cell.coordinate[0], "y": 1, "z": cell.coordinate[1]}
                if extra:
                    item.update(extra(a))
                out.append(item)
    return out

# This route will be used to send the parameters of the simulation to the server.
# The servers expects a POST request with the parameters in a.json.
@app.route("/init", methods=["GET", "POST"])
@cross_origin()
def initModel():
    global currentStep, cityModel, number_agents, width, height

    if request.method == "POST":
        try:
            number_agents = int(request.json.get("NAgents"))
            width = int(request.json.get("width"))
            height = int(request.json.get("height"))
            currentStep = 0

        except Exception as e:
            print(e)
            return jsonify({"message": "Error initializing the model"}), 500

    print(f"Model parameters:{number_agents, width, height}")

    # Create the model using the parameters sent by the application
    currentStep = 0
    cityModel = CityModel(number_agents)

    # Return a message to saying that the model was created successfully
    return jsonify(
        {"message": f"Parameters recieved, model initiated.\nSize: {width}x{height}"}
    )


# This route will be used to get the positions of the agents
@app.route("/getAgents", methods=["GET"])
@cross_origin()
def getAgents():
    try:
        return jsonify({"positions": collect(Car, lambda a: {"direction": a.heading})})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the agent positions"}), 500


# This route will be used to get the positions of the obstacles
@app.route("/getObstacles", methods=["GET"])
@cross_origin()
def getObstacles():
    try:
        return jsonify({"positions": collect(Obstacle)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with obstacle positions"}), 500

@app.route("/getRoads", methods=["GET"])
@cross_origin()
def getRoads():
    return jsonify({"positions": collect(Road, lambda a: {"direction": a.direction})})

# The state is True when the light is green. It changes with the steps, so the frontend asks for it again after every update.
@app.route("/getTrafficLights", methods=["GET"])
@cross_origin()
def getTrafficLights():
    return jsonify({"positions": collect(
        Traffic_Light, lambda a: {"state": a.state, "direction": a.direction})})


@app.route("/getDestinations", methods=["GET"])
@cross_origin()
def getDestinations():
    return jsonify({"positions": collect(Destination)})


@app.route("/getBuildings", methods=["GET"])
@cross_origin()
def getBuildings():
    return jsonify({"buildings": cityModel.buildings,
                    "width": cityModel.width, "height": cityModel.height})

# This route will be used to update the model
@app.route("/update", methods=["GET"])
@cross_origin()
def updateModel():
    global currentStep, cityModel
    if request.method == "GET":
        try:
            # Update the model and return a message to WebGL saying that the model was updated successfully
            if cityModel.running:
                cityModel.step()
                currentStep += 1
            return jsonify(
                {
                    "message": f"Model updated to step {currentStep}.",
                    "currentStep": currentStep,
                    "running": cityModel.running,
                    "spawned": cityModel.spawned,
                    "arrived": cityModel.arrived,
                }
            )
        except Exception as e:
            print(e)
            return jsonify({"message": "Error during step."}), 500

if __name__ == "__main__":
    # Run the flask server in port 8585
    host = os.environ.get("FLASK_HOST", "localhost")
    port = int(os.environ.get("FLASK_PORT", "8585"))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)
