from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
import json

class CityModel(Model):
    """
    Creates a model based on a city map.

    Args:
        N: Number of agents in the simulation
        seed: Random seed for the model
    """

    SPAWN_INTERVAL = 1

    def __init__(self, N, seed=42):

        super().__init__(seed=seed)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        dataDictionary = json.load(open("city_files/mapDictionary.json"))

        self.num_agents = N
        self.traffic_lights = []
        self.lights_by_cell = {} # Traffic_Light
        self.road_dir = {} # direction, for roads and lights
        self.destinations = set() # (x, z) of every destination
        self.arrived = 0 # Cars that reached their destination
        self.spawned = 0 # Cars added to the environment

        # Load the map file. The map file is a text file where each character represents an agent.
        with open("city_files/2025_base.txt") as baseFile:
            lines = baseFile.readlines()
            self.width = len(lines[0].strip())
            self.height = len(lines)

            self.grid = OrthogonalMooreGrid(
                [self.width, self.height], capacity=100, torus=False
            )

            # Goes through each character in the map file and creates the corresponding agent.
            for r, row in enumerate(lines):
                for c, col in enumerate(row.strip()):

                    cell = self.grid[(c, self.height - r - 1)]

                    if col in ["v", "^", ">", "<"]:
                        agent = Road(self, cell, dataDictionary[col])
                        self.road_dir[cell.coordinate] = dataDictionary[col]

                    elif col in ["S", "s"]:
                        agent = Traffic_Light(
                            self,
                            cell,
                            False if col == "S" else True,
                            int(dataDictionary[col]),
                        )
                        self.traffic_lights.append(agent)
                        self.lights_by_cell[cell.coordinate] = agent

                    elif col == "#":
                        agent = Obstacle(self, cell)

                    elif col == "D":
                        agent = Destination(self, cell)
                        self.destinations.add(cell.coordinate)

        # A traffic light has no direction in the map file. It controls the cars coming from the road cell that points into it.
        for light in self.traffic_lights:
            x, z = light.cell.coordinate
            for name, (dx, dz) in DIRECTIONS.items():
                if self.road_dir.get((x - dx, z - dz)) == name:
                    light.direction = name
                    break
            self.road_dir[light.cell.coordinate] = light.direction

        # Directed graph of the streets, used by A*
        self.graph = build_graph(self.road_dir, self.destinations)

        # Cars start at the corners of the map
        corners = [(0, 0), (self.width - 1, 0),
                   (0, self.height - 1), (self.width - 1, self.height - 1)]
        self.spawn_points = [p for p in corners if p in self.road_dir]

        # Destinations that can be reached from each starting point
        self.reachable = {p: self._reachable_from(p) for p in self.spawn_points}

        # Group obstacle/destination cells into building blocks
        self.buildings = self._find_buildings()

        self.running = True
        self._spawn_cars()

    def _reachable_from(self, start):
        """Destinations that can be reached from a cell following the graph."""
        seen, stack = {start}, [start]
        while stack:
            u = stack.pop()
            for v, _ in self.graph.get(u, ()):
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        return sorted(seen & self.destinations)

    def _spawn_cars(self):
        """
        Adds a car at every free starting point, with a random destination.
        If no car can be added, the simulation stops.
        """
        added = 0
        for point in self.spawn_points:
            cell = self.grid[point]
            if any(isinstance(a, Car) for a in cell.agents):
                continue
            goal = self.random.choice(self.reachable[point])
            path = astar(self.graph, point, goal)
            Car(self, cell, goal, path[1:])
            added += 1
        self.spawned += added

    def _find_buildings(self):
        """Returns a list of bounding boxes, one per connected block of # / D."""
        cells = set()
        for cell in self.grid.all_cells:
            if any(isinstance(a, (Obstacle, Destination)) for a in cell.agents):
                cells.add(cell.coordinate)

        buildings, seen = [], set()
        for start in cells:
            if start in seen:
                continue
            stack, group = [start], []
            seen.add(start)
            while stack:
                x, z = stack.pop()
                group.append((x, z))
                for nx, nz in ((x+1, z), (x-1, z), (x, z+1), (x, z-1)):
                    if (nx, nz) in cells and (nx, nz) not in seen:
                        seen.add((nx, nz))
                        stack.append((nx, nz))
            xs = [p[0] for p in group]
            zs = [p[1] for p in group]
            buildings.append({
                "id": f"b{len(buildings)}",
                "xMin": min(xs), "xMax": max(xs),
                "zMin": min(zs), "zMax": max(zs),
            })
        return buildings

    def step(self):
        """Advance the model by one step."""
        self.agents.shuffle_do("step")
        if self.running and self.steps % self.SPAWN_INTERVAL == 0:
            self._spawn_cars()
