"""
Builds the grid from the map files based on the city models it owns the counters and metrics and spawns the cars

Luis Jaime Arias 
Alonso Arechiga

2/12/26
"""
from collections import deque
from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
from .metrics import Metrics
import json


class CityModel(Model):
    """
    Model of the city loaded from teh city base txt file where it builds the roads, traffic lights, obstacles and destination, the directed street graph for A* 
    and the spawns. Each step runs every agent and spawns the caars

    Settings:
        SPAWN_INTERVAL: spawn every N steps.
        CARS_PER_STEP: maximum new cars per spawn.
        SPAWN_RADIUS: moves around each corner where cars can appear.
        MAX_CARS: cap on cars on the road at the same time.
    """
    SPAWN_INTERVAL = 10
    CARS_PER_STEP = 4
    SPAWN_RADIUS = 1
    MAX_CARS = 10000

    def __init__(self, N, seed=42):
        """
        N: number of agents requested by the frontend
        seed: random seed, fixed so runs are comparable.
        """
        super().__init__(seed=seed)

        dataDictionary = json.load(open("city_files/mapDictionary.json"))

        self.num_agents = N
        self.traffic_lights = []
        self.lights_by_cell = {}
        self.road_dir = {}
        self.destinations = set()
        self.arrived = 0
        self.reroutes = 0
        self.spawned = 0

        # Must come after the counters above: it writes a first summary
        self.metrics = Metrics(self, reroute_enabled=Car.REROUTE_ENABLED)

        with open("city_files/2026_base.txt") as baseFile:
            lines = baseFile.readlines()
            self.width = len(lines[0].strip())
            self.height = len(lines)

            self.grid = OrthogonalMooreGrid(
                [self.width, self.height], capacity=100, torus=False
            )

            for r, row in enumerate(lines):
                for c, col in enumerate(row.strip()):
                    # Text rows go top to bottom, grid z goes bottom to top
                    cell = self.grid[(c, self.height - r - 1)]

                    if col in ["v", "^", ">", "<"]:
                        Road(self, cell, dataDictionary[col])
                        self.road_dir[cell.coordinate] = dataDictionary[col]

                    elif col in ["S", "s"]:
                        # "S" starts red, "s" starts green
                        light = Traffic_Light(
                            self,
                            cell,
                            False if col == "S" else True,
                            int(dataDictionary[col]),
                        )
                        self.traffic_lights.append(light)
                        self.lights_by_cell[cell.coordinate] = light

                    elif col == "#":
                        Obstacle(self, cell)

                    elif col == "D":
                        Destination(self, cell)
                        self.destinations.add(cell.coordinate)

        # The map file gives no direction for lights: a light controls the
        # cars coming from the road cell whose arrow points into it
        for light in self.traffic_lights:
            x, z = light.cell.coordinate
            for name, (dx, dz) in DIRECTIONS.items():
                if self.road_dir.get((x - dx, z - dz)) == name:
                    light.direction = name
                    break
            self.road_dir[light.cell.coordinate] = light.direction

        self.graph = build_graph(self.road_dir, self.destinations)

        corners = [(0, 0), (self.width - 1, 0),
                   (0, self.height - 1), (self.width - 1, self.height - 1)]
        self.spawn_points = [p for p in corners if p in self.road_dir]

        zone = {}
        # The cells of each corner kept apart, so every corner gets its own car
        self.spawn_zones = {
            p: self._build_spawn_zone(p, self.SPAWN_RADIUS) for p in self.spawn_points
        }

        # {cell: reachable destinations}, filled on demand by _reachable()
        self._reach_cache = {}

        self.buildings = self._find_buildings()

        self.running = True
        self._spawn_cars()

    def _build_spawn_zone(self, start, radius):
        """
        Returns the road cells within the radius moves of spawn, following the street graph using breadth-first search the Traffic light cells are left out so cars 
        never appear on a light. We added the radius option so we can have more extreme testing like spawning triple the max amount of cars on the fixed spawn we 
        can change the parameter when initializing the code and it can work fine
        """
        dist = {start: 0}
        queue = deque([start])
        while queue:
            u = queue.popleft()
            if dist[u] >= radius:
                continue
            for v, _ in self.graph.get(u, ()):
                # The graph also has edges into destinations, skip those
                if v not in dist and v in self.road_dir:
                    dist[v] = dist[u] + 1
                    queue.append(v)
        return [c for c in dist if c not in self.lights_by_cell]

    def _reachable_from(self, start):
        """
        Returns the sorted destinations that can be reached from a cell by following the street graph (depth-first search).
        """
        seen, stack = {start}, [start]
        while stack:
            u = stack.pop()
            for v, _ in self.graph.get(u, ()):
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        return sorted(seen & self.destinations)

    def _reachable(self, cell):
        """
        Cached version of _reachable_from: the search runs once per cell.
        """
        if cell not in self._reach_cache:
            self._reach_cache[cell] = self._reachable_from(cell)
        return self._reach_cache[cell]

    def _spawn_cars(self):
        """
        Adds up to CARS_PER_STEP cars on free cells of the spawn zone, each with a random reachable destination and its own route preference. Never lets
        more than MAX_CARS be on the road at once. Which Max_Cars is just a limiter for lower end pc's where doing more aggressive tests can have 2000 cars 
        on the screen at once and break the pc or more 
        """
        on_road = self.spawned - self.arrived
        budget = min(self.CARS_PER_STEP, self.MAX_CARS - on_road)
        if budget <= 0:
            return

        # One car per corner: the corners are shuffled so the same one is not always first when the budget is smaller than the number of corners
        corners = list(self.spawn_zones)
        self.random.shuffle(corners)

        added = 0
        for corner in corners:
            if added >= budget:
                break
            # Free cells of this corner only
            free = [p for p in self.spawn_zones[corner]
                    if not any(isinstance(a, Car) for a in self.grid[p].agents)]
            self.random.shuffle(free)
            for point in free:
                goals = self._reachable(point)
                if not goals:
                    continue
                goal = self.random.choice(goals)
                seed = self.random.randrange(10**6)
                path = astar(self.graph, point, goal, None, Car.ROUTE_JITTER, seed)
                if path is None or len(path) < 2:
                    continue
                Car(self, self.grid[point], goal, path[1:], seed)
                added += 1
                break   # only one car for this corner

    def _find_buildings(self):
        """
        Returns one bounding box per connected block of obstacle and destination cells, so the frontend can draw each block as a building.
        """
        cells = set()
        for cell in self.grid.all_cells:
            if any(isinstance(a, (Obstacle, Destination)) for a in cell.agents):
                cells.add(cell.coordinate)

        buildings, seen = [], set()
        for start in cells:
            if start in seen:
                continue
            # Flood fill over the 4 neighbors to collect one block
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
        """
        Advances the model one step where every agent acts in random order, then new cars are spawned and the metrics files are refreshed.
        """
        self.agents.shuffle_do("step")
        if self.running and self.steps % self.SPAWN_INTERVAL == 0:
            self._spawn_cars()
        self.metrics.step_done()