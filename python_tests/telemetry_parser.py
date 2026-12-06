"""Reads the CSV telemetry that craft writes to telemetry_data/."""

import csv
from pathlib import Path

FOLDER = Path(__file__).parent.parent / "telemetry_data"


def load_csv(filename):
    """Return the file's rows as a list of dictionaries."""
    with open(FOLDER / filename, newline="") as file:
        return list(csv.DictReader(file))


class States:
    """The mission state recorded at each time step."""

    def __init__(self, filename):
        self.rows = load_csv(filename)

    def state_at(self):
        """Return a dictionary of time_s -> state."""
        state_at = {}
        for row in self.rows:
            state_at[row["time_s"]] = row["state"]
        return state_at


class Readings:
    """The sensor readings recorded at each time step."""

    def __init__(self, filename):
        self.rows = load_csv(filename)

    def grouped_by_time(self):
        """Return a dictionary of time_s -> list of (sensor, value)."""
        grouped = {}
        for row in self.rows:
            time_s = row["time_s"]
            if time_s not in grouped:
                grouped[time_s] = []
            grouped[time_s].append((row["sensor"], row["value"]))
        return grouped


def main():
    """Print the state and readings for every time step."""
    states = States("states.csv")
    readings = Readings("readings.csv")

    the_state_at = states.state_at()
    grouped = readings.grouped_by_time()

    for time_s in the_state_at:
        print(f"\nT+{time_s} s: {the_state_at[time_s]}")
        for sensor, value in grouped.get(time_s, []):
            print(f"  {sensor} = {value}")


if __name__ == "__main__":
    main()
