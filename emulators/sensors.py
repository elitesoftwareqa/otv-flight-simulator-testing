"""Software stand-ins for spacecraft sensors. No real hardware is involved."""
import math

MODES = ("healthy", "disconnected", "timeout", "no-data", "bad-value", "stuck", "intermittent")

# sensor: (nominal value, lowest valid, highest valid)
SENSORS = {"power": (28.0, 24.0, 32.0), "navigation": (9.0, 4.0, 32.0), "communications": (-70.0, -100.0, -30.0)}


class SensorEmulator:
    def __init__(self, sensor, mode="healthy"):
        if sensor not in SENSORS or mode not in MODES:
            raise ValueError("unknown sensor or mode")
        self.nominal = SENSORS[sensor][0]
        self.mode = mode
        self.reads = 0

    def read(self):
        self.reads += 1
        if self.mode == "disconnected":
            raise ConnectionError("sensor disconnected")
        if self.mode == "timeout" or (self.mode == "intermittent" and self.reads % 3 == 0):
            raise TimeoutError("sensor did not answer")
        if self.mode == "no-data":
            return None
        if self.mode == "bad-value":
            return float("nan")
        if self.mode == "stuck":
            return self.nominal
        return self.nominal + 0.1 * (self.reads % 4)  # a healthy reading moves a little


def detect_fault(sensor, emulator, samples=5):
    """Read several times. Return a description of the first problem, or None."""
    _, low, high = SENSORS[sensor]
    values = []
    for number in range(1, samples + 1):
        try:
            value = emulator.read()
        except (ConnectionError, TimeoutError) as error:
            return f"reading {number}: {error}"
        if value is None:
            return f"reading {number}: no data"
        if not math.isfinite(value) or not low <= value <= high:
            return f"reading {number}: value out of range"
        values.append(value)
    if len(set(values)) == 1:
        return f"value unchanged for {samples} readings"
    return None
