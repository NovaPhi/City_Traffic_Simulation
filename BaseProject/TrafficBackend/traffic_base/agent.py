import heapq
from mesa.discrete_space import CellAgent, FixedAgent

# Direction names used in the map, and their (dx, dz) movement on the grid.
DIRECTIONS = {"Up": (0, 1), "Down": (0, -1), "Left": (-1, 0), "Right": (1, 0)}
OPPOSITE = {"Up": "Down", "Down": "Up", "Left": "Right", "Right": "Left"}

LANE_CHANGE_COST = 1.2 # Changing lanes costs a bit more than going straight
REPLAN_AFTER = 2 # Steps blocked by another car before looking for a detour

def build_graph(road_dir, destinations):
    """
    Builds the directed graph of the city.

    road_dir: {(x, z): "Up" | "Down" | "Left" | "Right"} for every road and traffic light cell.
    destinations: set of (x, z) cells that are a destination.

    From a road cell with direction d, a car can:
      - go straight (direction d) into any road that is not flowing against it.
        If that road flows sideways, this is a turn.
      - move sideways into a lane with the same direction (lane change).
      - move sideways into a road that flows away from it (turn into a street).
      - enter an adjacent destination.
    It can never reverse or enter a lane in the opposite direction.
    """
    graph = {}
    for (x, z), d_a in road_dir.items():
        edges = []
        for name, (dx, dz) in DIRECTIONS.items():
            if name == OPPOSITE[d_a]:
                continue
            b = (x + dx, z + dz)
            if b in destinations:
                edges.append((b, 1.0))
                continue
            d_b = road_dir.get(b)
            if d_b is None:
                continue
            if name == d_a:
                if d_b != OPPOSITE[d_a]:
                    edges.append((b, 1.0))
            elif d_b == d_a:
                edges.append((b, LANE_CHANGE_COST))
            elif d_b == name:
                edges.append((b, 1.0))
        graph[(x, z)] = edges
    return graph


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar(graph, start, goal, blocked=frozenset()):
    """
    A* with f = g + h, where g is the cost from the start and h the Manhattan
    distance to the goal. Returns the list of cells from start to goal
    (both included), or None if there is no path.
    Cells in `blocked` cannot be crossed (the goal is always allowed).
    """
    frontier = [(manhattan(start, goal), 0.0, start)]
    best = {start: 0.0}
    parent = {}
    while frontier:
        _, g, u = heapq.heappop(frontier)
        if u == goal:
            path = [u]
            while u in parent:
                u = parent[u]
                path.append(u)
            return path[::-1]
        if g > best[u]:
            continue  # Old entry of the frontier
        for v, cost in graph.get(u, ()):
            if v in blocked and v != goal:
                continue
            ng = g + cost
            if ng < best.get(v, float("inf")):
                best[v] = ng
                parent[v] = u
                heapq.heappush(frontier, (ng + manhattan(v, goal), ng, v))
    return None


class Car(CellAgent):
    """
    Car that follows an A* path to its destination, one cell per step.
    It waits for red lights and for cars in front, and looks for a detour
    (another lane) when it stays blocked by a car.
    """
    def __init__(self, model, cell, destination, path):
        """
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            destination: (x, z) of the destination cell
            path: list of cells to follow (without the starting cell)
        """
        super().__init__(model)
        self.cell = cell
        self.destination = destination
        self.path = path
        self.heading = model.road_dir[cell.coordinate]
        self.waiting = 0

    def can_enter(self, target):
        """Checks that the target cell is free and not behind a red light."""
        if any(isinstance(a, Car) for a in target.agents):
            return False
        light = self.model.lights_by_cell.get(target.coordinate)
        # A car that is already on a light cell can slide to the next light
        # cell (lane change) without stopping.
        on_light = self.cell.coordinate in self.model.lights_by_cell
        if light is not None and not light.state and not on_light:
            return False
        return True

    def step(self):
        """Moves one cell along the path if it can, or waits."""
        if not self.path:
            return

        target = self.model.grid[self.path[0]]

        if self.can_enter(target):
            self.move_to(target)
            return

        self.waiting += 1
        light = self.model.lights_by_cell.get(target.coordinate)
        blocked_by_car = any(isinstance(a, Car) for a in target.agents)
        if blocked_by_car and self.waiting >= REPLAN_AFTER:
            self.replan()
        elif light is not None and not light.state:
            self.waiting = 0  # Waiting for a red light is normal

    def move_to(self, target):
        coord = target.coordinate
        self.path.pop(0)
        self.waiting = 0

        if coord in self.model.destinations:
            # Arrived: the car leaves the environment
            self.model.arrived += 1
            self.remove()
            return

        self.cell = target
        self.heading = self.model.road_dir[coord]

    def replan(self):
        """Looks for a path that avoids the cells occupied by other cars."""
        occupied = {
            c.coordinate for c in self.model.grid.all_cells
            if any(isinstance(a, Car) for a in c.agents)
        }
        occupied.discard(self.cell.coordinate)
        path = astar(self.model.graph, self.cell.coordinate,
                     self.destination, occupied)
        if path is not None and len(path) > 1:
            self.path = path[1:]
            self.waiting = 0


class Traffic_Light(FixedAgent):
    """
    Traffic light. Where the traffic lights are in the grid.
    """
    def __init__(self, model, cell, state = False, timeToChange = 10):
        """
        Creates a new Traffic light.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: Whether the traffic light is green or red
            timeToChange: After how many step should the traffic light change color 
        """
        super().__init__(model)
        self.cell = cell
        self.state = state
        self.timeToChange = timeToChange
        # Direction of the cars that this light controls. Set by the model.
        self.direction = "Up"

    def step(self):
        """ 
        To change the state (green or red) of the traffic light in case you consider the time to change of each traffic light.
        """
        if self.model.steps % self.timeToChange == 0:
            self.state = not self.state

class Destination(FixedAgent):
    """
    Destination agent. Where each car should go.
    """
    def __init__(self, model, cell):
        """
        Creates a new destination agent
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Obstacle(FixedAgent):
    """
    Obstacle agent. Just to add obstacles to the grid.
    """
    def __init__(self, model, cell):
        """
        Creates a new obstacle.
        
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell

class Road(FixedAgent):
    """
    Road agent. Determines where the cars can move, and in which direction.
    """
    def __init__(self, model, cell, direction= "Left"):
        """
        Creates a new road.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction
