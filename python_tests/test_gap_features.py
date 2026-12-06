"""Tests for the sensor emulator, scenarios, per-test results, history and logs."""
import pathlib
import subprocess
import sys

import pytest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "dashboard"))

from emulators import sensors  # noqa: E402


@pytest.mark.parametrize("sensor", list(sensors.SENSORS))
@pytest.mark.parametrize("mode", list(sensors.MODES))
def test_emulator_faults_are_detected(sensor, mode):
    """
    Priority: P0 - every faulty behavior must be noticed, and a healthy one must not.

    Entry: each emulated sensor in each mode.

    Exit: a fault is reported for every mode except healthy.
    """
    fault = sensors.detect_fault(sensor, sensors.SensorEmulator(sensor, mode))

    assert (fault is None) is (mode == "healthy"), fault


@pytest.mark.parametrize("key", ["nominal", "no-fuel", "power-loss", "navigation-loss", "comms-loss"])
def test_scenario_ends_as_expected(flask_client, key):
    """
    Priority: P0 - each day-in-the-life scenario must end in the expected state.

    Entry: POST /run/scenario/<key>.

    Exit: ok, with every telemetry check passing.
    """
    data = flask_client.post(f"/run/scenario/{key}").get_json()

    assert data["ok"] is True, data["output"]


def test_scenario_telemetry_check_catches_a_bad_flight():
    """
    Priority: P0 - the telemetry checks must be able to fail.

    Entry: made-up rows where altitude drops and a failed flight deploys.

    Exit: the relevant checks are false.
    """
    import scenarios

    rows = [{"state": "Idle", "altitude": 5, "deployed": "true"},
            {"state": "Failed", "altitude": 1, "deployed": "false"}]
    checks = scenarios.check_telemetry(rows)

    assert checks["altitude never goes down"] is False
    assert checks["no release after a failure"] is False


def test_result_history_and_log_for_a_single_test(flask_client, monkeypatch, tmp_path):
    """
    Priority: P1 - running one test records its result, version and log.

    Entry: run one fast Python test through the dashboard.

    Exit: it passes, the history has a commit and a downloadable log, and
    the result is stored for that test.
    """
    import results

    monkeypatch.setattr(results, "FOLDER", str(tmp_path))
    name = "test_craft_end_to_end.py::test_telemetry_states_are_in_order"

    assert flask_client.post("/run/test", json={"name": name}).get_json()["ok"] is True

    run = flask_client.get("/history").get_json()[0]
    assert run["commit"] != "unknown"
    assert results.latest(PROJECT_ROOT)[name]["result"] == "PASS"
    download = flask_client.get("/logs/" + run["log"])
    opened = flask_client.get("/logs/" + run["log"] + "?view=1")
    assert download.headers["Content-Disposition"].startswith("attachment")
    assert opened.headers["Content-Disposition"].startswith("inline")
    assert opened.data == download.data


@pytest.mark.parametrize(
    "url, body",
    [("/run/test", {"name": "-k anything"}), ("/run/scenario/unknown", None),
     ("/run/emulator", {"sensor": "power", "mode": "unknown"})],
)
def test_result_routes_reject_unknown_input(flask_client, url, body):
    """
    Priority: P0 - only known names may reach a command.

    Entry: POST with an unknown test, scenario or mode.

    Exit: status 400.
    """
    assert flask_client.post(url, json=body).status_code == 400


def test_result_log_route_rejects_other_files(flask_client):
    """
    Priority: P0 - the log route must not serve other files.

    Entry: GET /logs/ with a different file name.

    Exit: status 404.
    """
    assert flask_client.get("/logs/mission.cfg").status_code == 404


def test_result_demo_failure_is_recorded_only_when_asked(flask_client, monkeypatch, tmp_path):
    """
    Priority: P1 - a demo failure must be labeled, and must not look like a
    real test result.

    Entry: the failure demo without, then with, ?record=1.

    Exit: only the second appears in history, marked as a demo, and no
    per-test result changes.
    """
    import results

    monkeypatch.setattr(results, "FOLDER", str(tmp_path))

    flask_client.post("/run/python/failure")
    assert flask_client.get("/history").get_json() == []

    flask_client.post("/run/python/failure?record=1")
    run = flask_client.get("/history").get_json()[0]

    assert (run["ok"], run["demo"]) == (False, True)
    assert results.latest(PROJECT_ROOT) == {}


def test_result_every_test_has_one_type(flask_client):
    """
    Priority: P1 - the type buttons must cover every test exactly once.

    Entry: all tests found in the code.

    Exit: each type has tests, the counts add up, and an unknown type is refused.
    """
    import documents

    tests = documents.find_tests(PROJECT_ROOT)
    counts = documents.type_counts(PROJECT_ROOT, tests)

    assert all(runs >= count > 0 for _, _, _, count, runs in counts)
    assert sum(count for _, _, _, count, _ in counts) == len(tests)
    assert {key: runs for key, *_, runs in counts}["regression"] == 4

    # Every run pytest would make must be counted under some type, plus one run per C++ test.
    collected = subprocess.run([sys.executable, "-m", "pytest", str(PROJECT_ROOT / "python_tests"),
                                "--collect-only", "-q", "-p", "no:cacheprovider"],
                               capture_output=True, text=True, check=True).stdout
    cpp_runs = sum(1 for suite, _, _ in tests if suite == "C++")
    assert sum(runs for *_, runs in counts) == cpp_runs + sum("::" in line for line in collected.splitlines())
    assert flask_client.post("/run/type/unknown").status_code == 400


def test_result_running_a_type_runs_only_that_type(flask_client, monkeypatch, tmp_path):
    """
    Priority: P1 - a type button must run its own tests and no others.

    Entry: POST /run/type/regression.

    Exit: it passes, and exactly the four regression tests are recorded.
    """
    import documents
    import results

    monkeypatch.setattr(results, "FOLDER", str(tmp_path))

    data = flask_client.post("/run/type/regression").get_json()

    assert (data["ok"], data["passed"]) == (True, 4), data["output"]
    assert {documents.test_type(name) for name in results.latest(PROJECT_ROOT)} == {"regression"}
