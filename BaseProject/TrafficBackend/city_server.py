"""
Flask server that connects the city model with the WebGL frontend.

The frontend calls /init once, then /update every step and the /get routes
to draw the agents, roads, lights, destinations and buildings.

"""

"""
The Flask server that connects the model with the frontend on WebGl and the frontend calls init once then /update every step and the /get routes to draw the 
agents roads lights destinations and models

Luis Jaime Arias
Alonso Arechiga

2/12/26
"""

import os
from flask import Flask, request, jsonify
from flask_cors import CORS, cross_origin
from traffic_base.agent import *
from traffic_base.model import CityModel

number_agents = 10
width = 28
height = 28
cityModel = None
currentStep = 0

app = Flask("Traffic example")
cors = CORS(app, origins=["http://localhost:5173", "http://127.0.0.1:5173"])


@app.errorhandler(Exception)
def handle_error(e):
    """
    Error handler with a JSON 500 error when ran through CORS it displays real error messages on browser
    """
    print(repr(e))
    return jsonify({"message": str(e)}), 500


def ensure_model():
    """
    Returns the model, creating it if it does not exist. It is needed because
    Flask's debug reloader restarts the process (and clears the global) while
    the browser keeps calling the routes.
    """
    """
    Returns the model and if no model exists it creates it again and we use it because Flask's debug reloader restarts the process 
    and clears the global info while the browser keeps calling the routes so it breaks between runs and takes more time during testing
    """

    global cityModel, currentStep
    if cityModel is None:
        cityModel = CityModel(number_agents)
        currentStep = 0
    return cityModel


def collect(cls, extra=None):
    """
    Returns the agents of the class cls as a list of dicts with id, x, y, z and it has an extra that is so that it can recieve and agent and return more fields 
    to add to its dictionary 
    """
    out = []
    for cell in ensure_model().grid.all_cells:
        for a in cell.agents:
            if isinstance(a, cls):
                item = {"id": str(a.unique_id),
                        "x": cell.coordinate[0], "y": 1, "z": cell.coordinate[1]}
                if extra:
                    item.update(extra(a))
                out.append(item)
    return out


@app.route("/init", methods=["GET", "POST"])
@cross_origin()
def initModel():
    """
    Creates a new model (and a new metrics run folder). A POST may carry the parameters NAgents, width and height in its JSON body.
    """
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

    currentStep = 0
    cityModel = CityModel(number_agents)

    return jsonify(
        {"message": f"Parameters recieved, model initiated.\nSize: {width}x{height}"}
    )


@app.route("/getAgents", methods=["GET"])
@cross_origin()
def getAgents():
    """
    Returns the position, heading, wait time and reroute count of every car.
    """
    try:
        return jsonify({"positions": collect(Car, lambda a: {
            "reroutes": a.reroutes,
            "direction": a.heading,
            "waitTicks": a.wait_ticks,
        })})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the agent positions"}), 500


@app.route("/getObstacles", methods=["GET"])
@cross_origin()
def getObstacles():
    """
    Returns the position of every obstacle cell.
    """
    try:
        return jsonify({"positions": collect(Obstacle)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with obstacle positions"}), 500


@app.route("/getRoads", methods=["GET"])
@cross_origin()
def getRoads():
    """
    Returns the position and direction of every road cell.
    """
    return jsonify({"positions": collect(Road, lambda a: {"direction": a.direction})})


@app.route("/getTrafficLights", methods=["GET"])
@cross_origin()
def getTrafficLights():
    """
    Returns the position, direction and state of every traffic light. State is True when the light is green. It changes with the steps, so the frontend asks 
    for it again after every update.
    """
    return jsonify({"positions": collect(
        Traffic_Light, lambda a: {"state": a.state, "direction": a.direction})})


@app.route("/getDestinations", methods=["GET"])
@cross_origin()
def getDestinations():
    """
    Returns the position of every destination cell.
    """
    return jsonify({"positions": collect(Destination)})


@app.route("/getBuildings", methods=["GET"])
@cross_origin()
def getBuildings():
    """
    Returns the building blocks (bounding boxes) and the size of the map.
    """
    model = ensure_model()
    return jsonify({"buildings": model.buildings,
                    "width": model.width, "height": model.height})


@app.route("/update", methods=["GET"])
@cross_origin()
def updateModel():
    """
    Advances the model one step (if it is still running) and returns the step number and the counters of spawned cars, arrived cars and reroutes.
    """
    global currentStep, cityModel
    try:
        model = ensure_model()
        if model.running:
            model.step()
            currentStep += 1
        return jsonify(
            {
                "message": f"Model updated to step {currentStep}.",
                "currentStep": currentStep,
                "running": model.running,
                "spawned": model.spawned,
                "arrived": model.arrived,
                "reroutes": model.reroutes,
            }
        )
    except Exception as e:
        print(e)
        return jsonify({"message": "Error during step."}), 500


if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "localhost")
    port = int(os.environ.get("FLASK_PORT", "8585"))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)