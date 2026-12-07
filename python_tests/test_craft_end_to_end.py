"""End-to-end tests for the real, compiled craft binary.

These are the Python-side mirror of the CraftEndToEnd tests already in
tests/tests.cpp - same checks, driven from the test automation language the
job actually wants (Python), against the real artifact, not a test double.

Pattern: set up the config, run the program, check the evidence (exit code,
output and the telemetry.db rows). The CSV output is covered separately in
test_telemetry_log.py.
"""

import sqlite3
import subprocess

import pytest


def _last_telemetry_row(db_path):
    """Return (state, deployed) from the newest row in telemetry.db."""
    connection = sqlite3.connect(db_path)
    try:
        cursor = connection.execute(
            "SELECT state, deployed FROM telemetry ORDER BY id DESC LIMIT 1;"
        )
        return cursor.fetchone()
    finally:
        connection.close()


def test_produces_successful_telemetry_run(craft_binary, monkeypatch):
    """
    Priority: P0 - the single strongest build-acceptance check available;
    exercises the real binary, real config file, and real database together.

    Entry: the real, committed mission.cfg (every check true), a fresh
    telemetry.db.

    Exit: the craft process exits 0, and telemetry.db's last row is
    state="PayloadReleased", deployed="true".
    """
    project_root = craft_binary.parent.parent
    monkeypatch.chdir(project_root)

    db_path = project_root / "telemetry.db"
    db_path.unlink(missing_ok=True)

    result = subprocess.run(
        [str(craft_binary)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0

    state, deployed = _last_telemetry_row(db_path)
    assert state == "PayloadReleased"
    assert deployed == "true"


def test_aborts_and_logs_failed_when_prep_check_fails(craft_binary, tmp_path):
    """
    Priority: P0 - the mirror image of the test above; proves the real
    system correctly aborts instead of just correctly succeeding.

    Entry: an isolated scratch mission.cfg with powerOk=false, a fresh
    scratch telemetry.db (the real project-root files are never touched).

    Exit: the craft process exits 1, and telemetry.db's last row is
    state="Failed", deployed="false".
    """
    config_path = tmp_path / "mission.cfg"
    config_path.write_text(
        "fuelLevel=100.0\n"
        "destinationAltitude=1000.0\n"
        "diagnosticsOk=true\n"
        "powerOk=false\n"
        "navigationOk=true\n"
        "communicationsOk=true\n"
    )

    db_path = tmp_path / "telemetry.db"

    result = subprocess.run(
        [str(craft_binary)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1

    state, deployed = _last_telemetry_row(db_path)
    assert state == "Failed"
    assert deployed == "false"


HEALTHY = {"fuelLevel": 100, "destinationAltitude": 50, "diagnosticsOk": "true",
           "powerOk": "true", "navigationOk": "true", "communicationsOk": "true"}


def _fly(craft_binary, folder, **changes):
    """Run one mission in a temporary folder and return the result and telemetry rows."""
    settings = {**HEALTHY, **changes}
    (folder / "mission.cfg").write_text("".join(f"{key}={value}\n" for key, value in settings.items()))
    result = subprocess.run([str(craft_binary)], cwd=folder, capture_output=True,
                            text=True, check=False, timeout=30)
    connection = sqlite3.connect(folder / "telemetry.db")
    try:
        rows = connection.execute("SELECT state, altitude, deployed FROM telemetry ORDER BY id").fetchall()
    finally:
        connection.close()
    return result, rows


def test_telemetry_altitude_never_goes_down(craft_binary, tmp_path):
    """
    Priority: P0 - altitude must only rise during the climb.

    Entry: a healthy mission to altitude 50.

    Exit: every row is at least as high as the one before, ending at 50.
    """
    _, rows = _fly(craft_binary, tmp_path)
    altitudes = [row[1] for row in rows]

    assert altitudes == sorted(altitudes)
    assert altitudes[-1] == 50


def test_telemetry_states_are_in_order(craft_binary, tmp_path):
    """
    Priority: P0 - the mission must not skip or repeat a stage.

    Entry: a healthy mission.

    Exit: the states, with repeats removed, follow the expected sequence.
    """
    _, rows = _fly(craft_binary, tmp_path)
    states = [row[0] for i, row in enumerate(rows) if i == 0 or row[0] != rows[i - 1][0]]

    assert states == ["Idle", "Preparing", "Flying", "DestinationReached", "PayloadReleased"]


@pytest.mark.parametrize("system", ["power", "navigation", "communications"])
def test_in_flight_fault_aborts_without_release(craft_binary, tmp_path, system):
    """
    Priority: P0 - a system lost in flight must abort the mission.

    Entry: a healthy start, with one system set to fail at altitude 20.

    Exit: exit code 1, the fault is named, the last state is Failed at 20,
    and no row ever says the payload was deployed.
    """
    result, rows = _fly(craft_binary, tmp_path, **{f"{system}FailAltitude": 20})

    assert result.returncode == 1
    assert f"In-flight fault: {system} lost at altitude 20" in result.stdout
    assert rows[-1][:2] == ("Failed", 20)
    assert all(row[2] == "false" for row in rows)
