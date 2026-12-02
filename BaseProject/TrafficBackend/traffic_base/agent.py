"""
Program that has the full code for the agents and the pathfinding system with A* search, and the agents

Luis Jaime Arias
Alonso Arechiga

2/12/2026

"""
import heapq
from mesa.discrete_space import CellAgent, FixedAgent

DIRECTIONS = {"Up": (0, 1), "Down": (0, -1), "Left": (-1, 0), "Right": (1, 0)}
OPPOSITE = {"Up": "Down", "Down": "Up", "Left": "Right", "Right": "Left"}

LANE_CHANGE_COST = 1.2


def build_graph(road_dir, destinations):
    """
    Builds the directed graph for A* and for every road and traffic light cell it gets the road  direction, it returns the neighbour and cost from a cell 
    flowing in direction d. A car can go straight, turn into a perpendicular street or change to a parallel lane or enter the destination. It cant reverse or enter 
    a wrong way lane
    """
    graph = {}
    for (x, z), d_a in road_dir.items():
        edges = []
        for name, (dx, dz) in DIRECTIONS.items():
            if name == OPPOSITE[d_a]:
                continue  # no U-turns
            b = (x + dx, z + dz)
            if b in destinations:
                edges.append((b, 1.0))
                continue
            d_b = road_dir.get(b)
            if d_b is None:
                continue  # neighbor is not a road
            if name == d_a:
                # Straight ahead, unless that road flows head-on
                if d_b != OPPOSITE[d_a]:
                    edges.append((b, 1.0))
            elif d_b == d_a:
                # Sideways into a parallel lane with the same direction
                edges.append((b, LANE_CHANGE_COST))
            elif d_b == name:
                # Sideways into a street that flows away from us: a turn
                edges.append((b, 1.0))
        graph[(x, z)] = edges
    return graph


def manhattan(a, b):
    """
    Manhattan distance between two (x, z) cells.
    Used as the A* heuristic, since cars move in 4 directions.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar(graph, start, goal, penalties=None, jitter=0.0, seed=0):
    """
    A*Search with the current cost and the Manhattan distance to the goal. The penalties it uses are the car's own memory of "jammed" cells , the strength of a
    fixed random cost per cell that depends on the seed which is the drivers route preference which means that the cars spread over all the paths and it can include 
    an alternate path so that way the agents can avoid traffic jams. It returns the list of cells from start to the goal or None in the case the goal is unreachable
    """
    penalties = penalties or {}
    frontier = [(manhattan(start, goal), 0.0, start)]
    best = {start: 0.0}
    parent = {}
    while frontier:
        _, g, u = heapq.heappop(frontier)
        if u == goal:
            # Walk the parents back to the start, then reverse
            path = [u]
            while u in parent:
                u = parent[u]
                path.append(u)
            return path[::-1]
        if g > best[u]:
            continue  # stale entry: a cheaper way to u was found later
        for v, cost in graph.get(u, ()):
            if jitter:
                # Same (seed, cell) always gives the same value in [0, 1)
                cost *= 1 + jitter * ((hash((seed, v)) % 1000) / 1000)
            ng = g + cost + penalties.get(v, 0.0)
            if ng < best.get(v, float("inf")):
                best[v] = ng
                parent[v] = u
                heapq.heappush(frontier, (ng + manhattan(v, goal), ng, v))
    return None


class Car(CellAgent):
    """
    The car is the agent that follows the A* Path at one cell per step. It's not omniscient it only sees the cells close to its own and keeps a history and when 
    it's blocked by another car we get hte frustration value which is the time waited + speed deficit (how fast vs how fast it should be) + density in front, and
    it marks the path as jammed with a decaying penalty and once frustration passes a threshold it replans the path with A* but the penalties makes the next-best 
    route whihc is usually a different street and it avoids the jam

    For Parameters:
    EXPECTED_SPEED: cells per step on a free road.
    PATIENCE: blocked steps for the wait ratio to reach 1.
    FRUSTRATION_LIMIT: reroute above this (each car gets +-0.1 of noise).
    W_WAIT, W_SPEED, W_DENSITY: weights of the three frustration terms.
    SPEED_WINDOW: steps used to average the speed.
    LOOKAHEAD: path cells checked for cars (density).
    LIGHT_SIGHT: path cells checked for red lights.
    CORRIDOR: path cells marked as jammed.
    JAM_PENALTY, MAX_PENALTY, PENALTY_DECAY: size, cap and per-step decay of the jam memory.
    REROUTE_COOLDOWN: minimum steps between reroutes.
    REROUTE_ENABLED: False gives a baseline without rerouting.
    ROUTE_JITTER: strength of the route preference (see astar).    
    """


    EXPECTED_SPEED = 1.0
    PATIENCE = 2
    FRUSTRATION_LIMIT = 0.5
    W_WAIT = 0.5
    W_SPEED = 0.3
    W_DENSITY = 0.2
    SPEED_WINDOW = 8
    LOOKAHEAD = 3
    LIGHT_SIGHT = 6
    CORRIDOR = 5
    JAM_PENALTY = 4.0
    MAX_PENALTY = 20.0
    PENALTY_DECAY = 0.93
    REROUTE_COOLDOWN = 3
    REROUTE_ENABLED = True
    ROUTE_JITTER = 0.9

    def __init__(self, model, cell, destination, path, route_seed=0):
        """
        Creates a car.

        model: model reference.
        cell: starting cell.
        destination: (x, z) of the destination cell.
        path: cells to follow, without the starting cell.
        route_seed: seed of this driver's route preference.
        """
        super().__init__(model)
        self.cell = cell
        self.destination = destination
        self.path = path
        self.heading = model.road_dir[cell.coordinate]
        self.route_seed = route_seed

        self.wait_ticks = 0
        self.move_log = []
        self.penalties = {}
        self.cooldown = 0
        self.reroutes = 0
        # Per-car threshold noise so cars do not all reroute at the same time
        self.limit = self.FRUSTRATION_LIMIT + self.random.uniform(-0.1, 0.1)

        self.spawn_step = model.steps
        self.initial_length = len(path)
        self.blocked_steps = 0
        self.red_wait = 0
        self.queue_wait = 0

    def has_car(self, cell):
        """
        True if the given cell holds a car.
        """
        return any(isinstance(a, Car) for a in cell.agents)

    def can_enter(self, target):
        """
        Checks the only thing the car senses to move: the target cell must be
        free and must not be a red light.
        """
        if self.has_car(target):
            return False
        light = self.model.lights_by_cell.get(target.coordinate)
        # A car already standing on a light cell may slide to the next light
        # cell (lane change) without stopping again
        on_light = self.cell.coordinate in self.model.lights_by_cell
        if light is not None and not light.state and not on_light:
            return False
        return True

    def red_light_ahead(self):
        """
        True if a red light is within LIGHT_SIGHT cells of its path. The agent uses it to tell a normal queue at a light from a real jam.
        """
        for coord in self.path[:self.LIGHT_SIGHT]:
            light = self.model.lights_by_cell.get(coord)
            if light is not None and not light.state:
                return True
        return False

    def density_ahead(self):
        """
        Fraction (0 to 1) of the next LOOKAHEAD path cells that hold a car.
        """
        cells = self.path[:self.LOOKAHEAD]
        if not cells:
            return 0.0
        busy = sum(1 for c in cells if self.has_car(self.model.grid[c]))
        return busy / len(cells)

    def average_speed(self):
        """
        Average speed over the last SPEED_WINDOW steps, in cells per step.
        """
        if not self.move_log:
            return self.EXPECTED_SPEED
        return self.EXPECTED_SPEED * sum(self.move_log) / len(self.move_log)

    def frustration(self):
        """
        Frustration index from 0 to 1: weighted sum of the time waited,
        the speed deficit against the expected speed and the density ahead.
        """
        wait_ratio = min(self.wait_ticks / self.PATIENCE, 1.0)
        speed_deficit = max(0.0, 1 - self.average_speed() / self.EXPECTED_SPEED)
        return (self.W_WAIT * wait_ratio
                + self.W_SPEED * speed_deficit
                + self.W_DENSITY * self.density_ahead())

    def log_move(self, moved):
        """
        Records whether the car moved this step (1) or not (0), keeping only
        the last SPEED_WINDOW steps.
        """
        self.move_log.append(1 if moved else 0)
        self.move_log = self.move_log[-self.SPEED_WINDOW:]

    def decay_penalties(self):
        """
        Makes the jam memory fade: every penalty shrinks by PENALTY_DECAY and
        is forgotten once it is almost zero.
        """
        self.penalties = {
            c: p * self.PENALTY_DECAY
            for c, p in self.penalties.items()
            if p * self.PENALTY_DECAY > 0.1
        }

    def mark_jam(self):
        """
        Adds a penalty to the next CORRIDOR cells of the path. The longer the
        car has waited, the bigger the penalty (up to MAX_PENALTY), so a car
        that keeps getting stuck accepts a longer detour.
        """
        weight = self.JAM_PENALTY * (1 + min(self.wait_ticks, 6) / 3)
        for coord in self.path[:self.CORRIDOR]:
            self.penalties[coord] = min(
                self.penalties.get(coord, 0.0) + weight, self.MAX_PENALTY)

    def step(self):
        """
        One step of the car: fade the jam memory, then move if the next cell is free. If it is blocked by a car, record the wait, mark the jam and maybe reroute.
        If it is blocked by a red light, just wait.
        """
        self.decay_penalties()
        if self.cooldown > 0:
            self.cooldown -= 1
        if not self.path:
            return

        target = self.model.grid[self.path[0]]

        if self.can_enter(target):
            self.log_move(True)
            self.move_to(target)
            return

        if self.has_car(target):
            if self.red_light_ahead():
                # Queue at a red light: expected, so it does not count as a jam
                self.queue_wait += 1
                self.model.metrics.light_wait_at(self.cell.coordinate)
                return
            self.wait_ticks += 1
            self.blocked_steps += 1
            self.model.metrics.blocked_at(self.cell.coordinate)
            self.log_move(False)
            self.mark_jam()
            self.maybe_reroute()
        else:
            # Not a car, so the target is a red light
            self.red_wait += 1
            self.model.metrics.light_wait_at(self.cell.coordinate)

    def move_to(self, target):
        """
        Moves into the target cell. If it is the destination, the car is counted as arrived and removed from the model.
        """
        coord = target.coordinate
        self.path.pop(0)
        self.wait_ticks = 0

        if coord in self.model.destinations:
            self.model.arrived += 1
            self.model.metrics.arrival(self)
            self.remove()
            return

        self.cell = target
        self.heading = self.model.road_dir[coord]
        self.model.metrics.visit(coord)

    def maybe_reroute(self):
        """
        Replans with A* (using the jam memory and the route preference) if the cooldown is over and the frustration passed this car's threshold. The new path is 
        only taken if it differs from the current one.
        """
        if not self.REROUTE_ENABLED:
            return
        frustration = self.frustration()
        if self.cooldown > 0 or frustration < self.limit:
            return
        self.cooldown = self.REROUTE_COOLDOWN
        where = self.cell.coordinate
        old_len = len(self.path)
        path = astar(self.model.graph, where, self.destination, self.penalties,
                     Car.ROUTE_JITTER, self.route_seed)
        if path is not None and len(path) > 1 and path[1:] != self.path:
            self.path = path[1:]  # path[0] is the current cell
            self.wait_ticks = 0
            self.move_log = []  # fresh speed history on the new route
            self.reroutes += 1
            self.model.reroutes += 1
            self.model.metrics.reroute(self, old_len, len(self.path),
                                       frustration, where)
        else:
            self.model.metrics.reroute_failed(self, where)


class Traffic_Light(FixedAgent):
    """
    Traffic light placed on a road cell. It toggles between green which is True and red Fakse every timeToChange steps. `direction` is the
    direction of the cars it controls and is set by the model.
    """

    def __init__(self, model, cell, state=False, timeToChange=10):
        """
        model: model reference.
        cell: cell of the light.
        state: True if it starts green.
        timeToChange: steps between color changes.
        """
        super().__init__(model)
        self.cell = cell
        self.state = state
        self.timeToChange = timeToChange
        self.direction = "Up"

    def step(self):
        """
        Toggles the color whenever the model step is a multiple of
        timeToChange.
        """
        if self.model.steps % self.timeToChange == 0:
            self.state = not self.state


class Destination(FixedAgent):
    """
    Destination cell. A car that enters one has arrived and leaves the model.
    """

    def __init__(self, model, cell):
        super().__init__(model)
        self.cell = cell


class Obstacle(FixedAgent):
    """
    Obstacle cell (building or border). Cars can never enter it.
    """

    def __init__(self, model, cell):
        super().__init__(model)
        self.cell = cell


class Road(FixedAgent):
    """
    Road cell. Its direction tells which way the cars flow on it.
    """

    def __init__(self, model, cell, direction="Left"):
        super().__init__(model)
        self.cell = cell
        self.direction = direction