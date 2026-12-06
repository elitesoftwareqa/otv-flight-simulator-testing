"""Day-in-the-life missions, run in a temporary folder, with telemetry checks."""
import pathlib
import sqlite3
import subprocess
import tempfile
from contextlib import closing

HEALTHY = {"fuelLevel": 100, "destinationAltitude": 100, "diagnosticsOk": "true",
           "powerOk": "true", "navigationOk": "true", "communicationsOk": "true"}

# key: (title, changed settings, expected last state)
SCENARIOS = {
    "nominal": ("Nominal day: checks, climb, release", {}, "PayloadReleased"),
    "no-fuel": ("Scrubbed launch: empty tank", {"fuelLevel": 0}, "Failed"),
    "power-loss": ("Power lost mid-climb", {"powerFailAltitude": 40}, "Failed"),
    "navigation-loss": ("Navigation lost mid-climb", {"navigationFailAltitude": 60}, "Failed"),
    "comms-loss": ("Communications lost near the destination", {"communicationsFailAltitude": 99}, "Failed"),
}

ORDER = ["Idle", "Preparing", "Flying", "DestinationReached", "PayloadReleased"]


def check_telemetry(rows):
    """Checks a tester would make on the whole flight, not just the last row."""
    altitudes = [row["altitude"] for row in rows]
    states = [r["state"] for i, r in enumerate(rows) if i == 0 or r["state"] != rows[i - 1]["state"]]
    failed = bool(states) and states[-1] == "Failed"
    path = states[:-1] if failed else states
    return {
        "altitude never goes down": altitudes == sorted(altitudes),
        "states in the right order": bool(states) and path == ORDER[:len(path)],
        "no release after a failure": not failed or all(r["deployed"] == "false" for r in rows),
    }


def run_mission(binary, changes):
    settings = {**HEALTHY, **changes}
    with tempfile.TemporaryDirectory(prefix="craft-scenario-") as scratch:
        pathlib.Path(scratch, "mission.cfg").write_text("".join(f"{k}={v}\n" for k, v in settings.items()))
        result = subprocess.run([str(binary)], cwd=scratch, capture_output=True, text=True,
                                check=False, timeout=30)
        rows = []
        database = pathlib.Path(scratch, "telemetry.db")
        if database.exists():
            with closing(sqlite3.connect(database)) as connection:
                connection.row_factory = sqlite3.Row
                rows = [dict(r) for r in connection.execute(
                    "SELECT state, altitude, deployed FROM telemetry ORDER BY id")]
    return {"returncode": result.returncode, "output": result.stdout + result.stderr, "rows": rows,
            "checks": check_telemetry(rows)}
