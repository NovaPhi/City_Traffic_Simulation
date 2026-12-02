"""
Using claude to help us we built a metrics page where you get in RT updates to the statistics of the model and it creates the summary and a csv for all the 
future analysis of the models

Luis Jaime Arias
Alonso Arechiga

2/12/26
"""
import csv
import os
from collections import Counter
from datetime import datetime


class Metrics:
    """
    Collects what the cars do and writes three files per run:
        summary.txt: basic numbers.
        cars.csv: one row per car that arrived.
        heatmap.csv: one row per road cell with visits, blocked steps,
            light wait steps and reroutes, ready to plot as a heat map.

    summary.txt and heatmap.csv are rewritten every SUMMARY_EVERY steps.
    cars.csv gets a row on every arrival.
    """
    SUMMARY_EVERY = 10

    def __init__(self, model, reroute_enabled=True, base_dir="logs"):
        """
        model: the CityModel being measured.
        reroute_enabled: only written to the summary, to tell runs apart.
        base_dir: folder where the run folders are created.
        """
        self.model = model
        self.reroute_enabled = reroute_enabled
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dir = os.path.join(base_dir, f"run_{stamp}")
        os.makedirs(self.dir, exist_ok=True)
        print(f"Metrics folder: {os.path.abspath(self.dir)}")

        self.summary_path = os.path.join(self.dir, "summary.txt")
        self.cars_path = os.path.join(self.dir, "cars.csv")
        self.heatmap_path = os.path.join(self.dir, "heatmap.csv")

        self.n_arrived = 0
        self.sum_travel = 0
        self.sum_delay = 0
        self.cars_rerouted = 0
        self.reroute_count = 0

        # Counter returns 0 for cells that were never counted
        self.visits = Counter()
        self.blocked = Counter()
        self.light_wait = Counter()
        self.reroutes = Counter()

        with open(self.cars_path, "w", newline="") as f:
            csv.writer(f).writerow(
                ["car_id", "spawn_step", "arrival_step", "travel_steps",
                 "expected_steps", "delay", "reroutes", "blocked_steps",
                 "light_wait_steps", "dest_x", "dest_z"])
        self.write_summary()

    def visit(self, coord):
        """
        A car entered this cell.
        """
        self.visits[coord] += 1

    def blocked_at(self, coord):
        """
        A car waited in this cell because the next cell held another car.
        """
        self.blocked[coord] += 1

    def light_wait_at(self, coord):
        """
        A car waited in this cell for a red light (or in its queue).
        """
        self.light_wait[coord] += 1

    def reroute(self, car, old_len, new_len, frustration, where):
        """
        A car changed its route while standing in cell `where`.
        The extra arguments are not used in the files, but keep the calls
        from the car readable.
        """
        self.reroute_count += 1
        self.reroutes[where] += 1
        # car.reroutes is already incremented, so 1 means its first reroute
        if car.reroutes == 1:
            self.cars_rerouted += 1

    def reroute_failed(self, car, where):
        """
        A car wanted to reroute but found no different path. Not recorded;
        kept as a hook in case you want to count it later.
        """
        pass

    def arrival(self, car):
        """
        A car reached its destination: update the running totals and append
        its row to cars.csv. Delay is the travel time minus the length of its
        first path, so it also includes detours chosen on purpose.
        """
        step = self.model.steps
        travel = step - car.spawn_step
        delay = travel - car.initial_length
        self.n_arrived += 1
        self.sum_travel += travel
        self.sum_delay += delay
        with open(self.cars_path, "a", newline="") as f:
            csv.writer(f).writerow(
                [car.unique_id, car.spawn_step, step, travel,
                 car.initial_length, delay, car.reroutes,
                 car.blocked_steps, car.red_wait + car.queue_wait,
                 car.destination[0], car.destination[1]])

    def step_done(self):
        """
        Called at the end of every model step. Refreshes the summary and the
        heat map every SUMMARY_EVERY steps.
        """
        if self.model.steps % self.SUMMARY_EVERY == 0:
            self.write_summary()
            self.write_heatmap()

    def write_summary(self):
        """
        Rewrites summary.txt with the basic numbers: cars spawned, arrived
        and on the road, average travel time and delay, and reroutes.
        """
        m = self.model
        n = self.n_arrived
        avg_travel = self.sum_travel / n if n else 0.0
        avg_delay = self.sum_delay / n if n else 0.0
        pct = 100 * self.cars_rerouted / n if n else 0.0

        lines = [
            "TRAFFIC SIMULATION SUMMARY",
            f"Updated:              {datetime.now():%H:%M:%S}",
            f"Step:                 {m.steps}",
            f"Rerouting enabled:    {self.reroute_enabled}",
            "",
            f"Cars spawned:         {m.spawned}",
            f"Cars arrived:         {m.arrived}",
            f"Cars still on road:   {m.spawned - m.arrived}",
            "",
            f"Avg travel time:      {avg_travel:.1f} steps",
            f"Avg delay:            {avg_delay:.1f} steps",
            f"Total reroutes:       {self.reroute_count}",
            f"Cars that rerouted:   {pct:.0f}% of arrived",
        ]
        self._write_atomic(self.summary_path, "\n".join(lines) + "\n")

    def write_heatmap(self):
        """
        Rewrites heatmap.csv with one row per cell (x, z, visits, blocked,
        light_wait, reroutes). Every road cell is included, even with zeros,
        so the grid is complete when plotted.
        """
        cells = set(self.model.road_dir)
        cells.update(self.visits, self.blocked, self.light_wait, self.reroutes)
        rows = ["x,z,visits,blocked,light_wait,reroutes"]
        for c in sorted(cells):
            rows.append(f"{c[0]},{c[1]},{self.visits[c]},{self.blocked[c]},"
                        f"{self.light_wait[c]},{self.reroutes[c]}")
        self._write_atomic(self.heatmap_path, "\n".join(rows) + "\n")

    @staticmethod
    def _write_atomic(path, text):
        """
        Writes the text to a temporary file and swaps it in with
        os.replace, so something reading the file (watch, a plot script)
        never sees half of it.
        """
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.replace(tmp, path)