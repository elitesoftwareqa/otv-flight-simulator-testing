"""Checks on the CSV telemetry that craft writes.

Each test gets a fresh mission run in its own temporary folder, so it never
reads data left over from an earlier run.
"""

import subprocess

import pytest

from telemetry_parser import States

HEALTHY_CONFIG = (
    "fuelLevel=100.0\n"
    "destinationAltitude=50.0\n"
    "diagnosticsOk=true\n"
    "powerOk=true\n"
    "navigationOk=true\n"
    "communicationsOk=true\n"
)


@pytest.fixture
def telemetry_folder(craft_binary, tmp_path):
    """Fly one healthy mission and return the folder holding its CSV files."""
    (tmp_path / "mission.cfg").write_text(HEALTHY_CONFIG)
    subprocess.run([str(craft_binary)], cwd=tmp_path, capture_output=True,
                   check=True, timeout=30)
    return tmp_path / "telemetry_data"


def test_mission_ends_with_payload_released(telemetry_folder):
    """
    Priority: P1 - the CSV telemetry must show how the mission ended.

    Entry: states.csv from a fresh, healthy mission.

    Exit: the last row's state is "PayloadReleased".
    """
    states = States(telemetry_folder / "states.csv")

    last_state = states.rows[-1]["state"]

    assert last_state == "PayloadReleased"
