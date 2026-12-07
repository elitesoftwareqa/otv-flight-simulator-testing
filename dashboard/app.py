import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing

from flask import Flask, jsonify, render_template, request, send_file

import documents
import results
import scenarios

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from emulators import sensors  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD_DIR = PROJECT_ROOT / "build"
CRAFT_BINARY = BUILD_DIR / "craft"
PYTHON_TESTS_DIR = PROJECT_ROOT / "python_tests"
TELEMETRY_DB = PROJECT_ROOT / "telemetry.db"

app = Flask(__name__)


def _run(command, cwd=PROJECT_ROOT):
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "output": result.stdout + result.stderr,
    }


@app.route("/")
def index():
    tests = documents.find_tests(PROJECT_ROOT)
    return render_template("index.html", menu=documents.menu("/", len(tests), PROJECT_ROOT),
                           test_types=documents.type_counts(PROJECT_ROOT, tests), flow=documents.flow(), pipeline=documents.pipeline(PROJECT_ROOT),
                           scenarios=scenarios.SCENARIOS, sensor_names=sensors.SENSORS, sensor_modes=sensors.MODES,
                           related=lambda control: documents.related_link(control, tests))


DOCUMENTS = {
    "design": ("Program Design Document", "program_design_document.md"),
    "help": ("Dashboard Help", "dashboard_help.md"),
    "test-plan": ("Test Case Document", "test_plan.md"),
}


@app.route("/docs/tests")
def test_case_list():
    return documents.test_list_page(PROJECT_ROOT)


@app.route("/status")
def test_status():
    return jsonify(documents.summary(PROJECT_ROOT))


@app.route("/status/simulate", methods=["POST", "DELETE"])
def simulate_failure():
    """POST runs a deliberately wrong test and marks the status failed. DELETE clears it."""
    if request.method == "DELETE":
        documents.set_simulated_failure(PROJECT_ROOT, False)
        return jsonify({"ok": True, "output": "Simulation cleared."})

    result = run_suite_failure_demo("python").get_json()
    if result.get("expected_failure"):
        documents.set_simulated_failure(PROJECT_ROOT, True)
    return jsonify(result)


@app.route("/run/test", methods=["POST"])
def run_single_test():
    """Run one test case. Only names found in the test code are accepted."""
    name = (request.get_json(silent=True) or {}).get("name")
    known = {test_name: suite for suite, test_name, _ in documents.find_tests(PROJECT_ROOT)}
    if name not in known:
        return jsonify({"ok": False, "output": "Unknown test"}), 400

    suite = "cpp" if known[name] == "C++" else "python"
    with tempfile.TemporaryDirectory() as scratch:
        junit = pathlib.Path(scratch, "one.xml")
        if suite == "cpp":
            build = _run(["cmake", "--build", str(BUILD_DIR)])
            if not build["ok"]:
                return jsonify(build)
            result = _run(["ctest", "--test-dir", str(BUILD_DIR), "--output-on-failure", "--no-tests=error",
                           "-R", f"^{re.escape(name)}$", "--output-junit", str(junit)])
        else:
            result = _run([sys.executable, "-m", "pytest", f"{PYTHON_TESTS_DIR}/{name}", "-v",
                           f"--junitxml={junit}"])
        results.save_run(PROJECT_ROOT, suite, result["ok"], result["output"], junit)
    return jsonify(result)


@app.route("/run/type/<kind>", methods=["POST"])
def run_test_type(kind):
    """Run every test of one type: the C++ ones with CTest, the Python ones with pytest."""
    if kind not in documents.TEST_TYPES:
        return jsonify({"ok": False, "output": "Unknown test type"}), 400

    chosen = [(suite, name) for suite, name, _ in documents.find_tests(PROJECT_ROOT)
              if documents.test_type(name) == kind]
    cpp = [name for suite, name in chosen if suite == "C++"]
    python = [f"{PYTHON_TESTS_DIR}/{name}" for suite, name in chosen if suite == "Python"]
    outputs, passed, failed, ok = [], 0, 0, True

    with tempfile.TemporaryDirectory() as scratch:
        runs = []
        if cpp:
            build = _run(["cmake", "--build", str(BUILD_DIR)])
            if not build["ok"]:
                return jsonify(build)
            junit = pathlib.Path(scratch, "cpp.xml")
            pattern = "^(" + "|".join(re.escape(name) for name in cpp) + ")$"
            runs.append(("cpp", junit, ["ctest", "--test-dir", str(BUILD_DIR), "--output-on-failure",
                                        "--no-tests=error", "-R", pattern, "--output-junit", str(junit)]))
        if python:
            junit = pathlib.Path(scratch, "python.xml")
            runs.append(("python", junit, [sys.executable, "-m", "pytest", *python, "-v", f"--junitxml={junit}"]))
        for suite, junit, command in runs:
            result = _run(command)
            results.save_run(PROJECT_ROOT, suite, result["ok"], result["output"], junit)
            counts = documents.count_results(suite, result["output"])
            passed, failed, ok = passed + counts[0], failed + counts[1], ok and result["ok"]
            outputs.append(result["output"])

    return jsonify({"ok": ok, "tests": len(chosen), "passed": passed, "failed": failed, "output": "\n".join(outputs)})


@app.route("/history")
def run_history():
    return jsonify(results.history(PROJECT_ROOT))


@app.route("/logs/<name>")
def saved_log(name):
    path = PROJECT_ROOT / results.FOLDER / name
    if not results.LOG_NAME.match(name) or not path.is_file():
        return "Unknown log", 404
    # ?view=1 shows the file in the browser instead of downloading it.
    return send_file(path, mimetype="text/plain", as_attachment="view" not in request.args, download_name=name)


@app.route("/run/scenario/<key>", methods=["POST"])
def run_scenario(key):
    if key not in scenarios.SCENARIOS:
        return jsonify({"ok": False, "output": "Unknown scenario"}), 400
    build = _run(["cmake", "--build", str(BUILD_DIR), "--target", "craft"])
    if not build["ok"]:
        return jsonify(build)
    _, changes, expected = scenarios.SCENARIOS[key]
    run = scenarios.run_mission(CRAFT_BINARY, changes)
    ok = bool(run["rows"]) and run["rows"][-1]["state"] == expected and all(run["checks"].values())
    return jsonify({**run, "ok": ok, "expected": expected})


@app.route("/run/emulator", methods=["POST"])
def run_emulator():
    """Emulated sensor -> fault detection -> mission with that system failing in flight."""
    data = request.get_json(silent=True) or {}
    sensor, mode = data.get("sensor"), data.get("mode")
    if sensor not in sensors.SENSORS or mode not in sensors.MODES:
        return jsonify({"ok": False, "output": "Unknown sensor or mode"}), 400
    build = _run(["cmake", "--build", str(BUILD_DIR), "--target", "craft"])
    if not build["ok"]:
        return jsonify(build)
    fault = sensors.detect_fault(sensor, sensors.SensorEmulator(sensor, mode))
    run = scenarios.run_mission(CRAFT_BINARY, {f"{sensor}FailAltitude": 50} if fault else {})
    expected = "Failed" if mode != "healthy" else "PayloadReleased"
    ok = bool(run["rows"]) and run["rows"][-1]["state"] == expected and all(run["checks"].values())
    return jsonify({**run, "ok": ok, "expected": expected, "detected": fault})


@app.route("/docs/traceability")
def traceability():
    return documents.traceability_page(PROJECT_ROOT)


CODE_SCREENSHOTS = {
    "cpp": ("C++ test code (CMake + CTest)", "CTest_tests.png", "tests/tests.cpp"),
    "python": ("Python test code (pytest)", "Python_tests.png", "python_tests/test_craft_end_to_end.py"),
}


@app.route("/code/<suite>")
def test_code(suite):
    if suite not in CODE_SCREENSHOTS:
        return "Unknown test suite", 404
    return documents.code_page(PROJECT_ROOT, suite, *CODE_SCREENSHOTS[suite])


@app.route("/code/<suite>/screenshot")
def test_code_image(suite):
    if suite not in CODE_SCREENSHOTS:
        return "Unknown test suite", 404
    return send_file(PROJECT_ROOT / "docs" / CODE_SCREENSHOTS[suite][1])


@app.route("/docs/<name>")
def document(name):
    if name not in DOCUMENTS:
        return "Unknown document", 404
    title, filename = DOCUMENTS[name]
    text = (PROJECT_ROOT / "docs" / filename).read_text(encoding="utf-8")
    return documents.page(title, documents.markdown_to_html(text), f"/docs/{name}", PROJECT_ROOT)


@app.route("/run/cpp", methods=["POST"])
def run_cpp_tests():
    build_result = _run(["cmake", "--build", str(BUILD_DIR)])
    if not build_result["ok"]:
        documents.record_result(PROJECT_ROOT, "cpp", False, build_result["output"])
        results.save_run(PROJECT_ROOT, "cpp", False, build_result["output"])
        return jsonify({**build_result, "stage": "build"})

    with tempfile.TemporaryDirectory() as scratch:
        junit = pathlib.Path(scratch, "cpp.xml")
        test_result = _run(
            ["ctest", "--test-dir", str(BUILD_DIR), "--output-on-failure", "--output-junit", str(junit)]
        )
        results.save_run(PROJECT_ROOT, "cpp", test_result["ok"], test_result["output"], junit)
    documents.record_result(PROJECT_ROOT, "cpp", test_result["ok"], test_result["output"])
    return jsonify({**test_result, "stage": "test"})


@app.route("/run/python", methods=["POST"])
def run_python_tests():
    with tempfile.TemporaryDirectory() as scratch:
        junit = pathlib.Path(scratch, "python.xml")
        test_result = _run(
            [sys.executable, "-m", "pytest", str(PYTHON_TESTS_DIR), "-v", f"--junitxml={junit}"]
        )
        results.save_run(PROJECT_ROOT, "python", test_result["ok"], test_result["output"], junit)
    documents.record_result(PROJECT_ROOT, "python", test_result["ok"], test_result["output"])
    return jsonify({**test_result, "stage": "test"})


VALID_MODULES = {
    "fuel",
    "diagnostics",
    "power",
    "navigation",
    "communications",
    "preparation",
    "deployment",
    "flight",
}


@app.route("/run/<suite>/failure", methods=["POST"])
def run_suite_failure_demo(suite):
    """Run one deliberately wrong test, to show what a real failure looks like."""
    if suite not in {"cpp", "python"}:
        return jsonify({"ok": False, "stage": "validation", "output": "Unknown test suite"}), 400

    target = "craft_failure_demo" if suite == "cpp" else "craft"
    build_result = _run(["cmake", "--build", str(BUILD_DIR), "--target", target])
    if not build_result["ok"]:
        return jsonify({**build_result, "stage": "build", "expected_failure": False})

    with tempfile.TemporaryDirectory(prefix=f"craft-{suite}-failure-") as scratch:
        if suite == "cpp":
            # A one-test CTest list, so the normal suite is not involved.
            binary = str(BUILD_DIR / "craft_failure_demo")
            pathlib.Path(scratch, "CTestTestfile.cmake").write_text(
                f'add_test(IntentionalCppFailure "{binary}")\n'
            )
            result = _run(["ctest", "--test-dir", scratch, "--output-on-failure"], cwd=scratch)
            expected_failure = result["returncode"] == 8 and (
                "[  FAILED  ] FailureDemo.EmptyFuelPassesIntentionally" in result["output"]
            )
        else:
            result = _run([
                sys.executable, "-m", "pytest",
                str(PROJECT_ROOT / "dashboard/failure_demos/python_failure.py"),
                "-v", "--tb=short", "--confcutdir", scratch, "-p", "no:cacheprovider",
            ], cwd=scratch)
            expected_failure = result["returncode"] == 1 and (
                "AssertionError: Intentional failure demo:" in result["output"]
            )

    # Only the dashboard buttons ask for this, so automated tests do not fill the history.
    if "record" in request.args and expected_failure:
        demo = "FailureDemo.EmptyFuelPassesIntentionally" if suite == "cpp" else "test_empty_fuel_passes_intentionally"
        results.save_run(PROJECT_ROOT, suite, False, result["output"], demo=demo)

    return jsonify({**result, "stage": "test", "expected_failure": expected_failure})


@app.route("/run/program/<module>", methods=["POST"])
def run_program(module):
    if module != "full" and module not in VALID_MODULES:
        return jsonify({"ok": False, "stage": "build", "output": f"Unknown module: {module}"}), 400

    build_result = _run(["cmake", "--build", str(BUILD_DIR), "--target", "craft"])
    if not build_result["ok"]:
        return jsonify({**build_result, "stage": "build"})

    command = [str(CRAFT_BINARY)] if module == "full" else [str(CRAFT_BINARY), module]
    run_result = _run(command)
    return jsonify({**run_result, "stage": "run"})


# Each scenario breaks exactly one setting in an otherwise healthy config:
# module: (setting to break, bad value, line the program must print)
NEGATIVE_SCENARIOS = {
    "fuel": ("fuelLevel", "0", "Fuel check: FAIL"),
    "diagnostics": ("diagnosticsOk", "false", "Diagnostics check: FAIL"),
    "power": ("powerOk", "false", "Power check: FAIL"),
    "navigation": ("navigationOk", "false", "Navigation check: FAIL"),
    "communications": ("communicationsOk", "false", "Communications check: FAIL"),
    "preparation": ("diagnosticsOk", "false", "Preparation: FAIL"),
    "deployment": ("powerOk", "false", "Deployment readiness: FAIL"),
    "flight": ("destinationAltitude", "invalid", "Destination altitude is missing or out of range."),
    "full": ("communicationsOk", "false", "Aborting launch."),
}

HEALTHY_CONFIG = {
    "fuelLevel": "100", "destinationAltitude": "1000",
    "diagnosticsOk": "true", "powerOk": "true",
    "navigationOk": "true", "communicationsOk": "true",
}


@app.route("/run/negative/<module>", methods=["POST"])
def run_negative_scenario(module):
    if module not in NEGATIVE_SCENARIOS:
        return jsonify({"ok": False, "stage": "validation", "output": f"Unknown negative scenario: {module}"}), 400

    build_result = _run(["cmake", "--build", str(BUILD_DIR), "--target", "craft"])
    if not build_result["ok"]:
        return jsonify({**build_result, "stage": "build", "expected_failure": False})

    key, bad_value, expected_line = NEGATIVE_SCENARIOS[module]
    config = {**HEALTHY_CONFIG, key: bad_value}

    # Run in a temporary folder so the saved mission.cfg and telemetry.db are untouched.
    with tempfile.TemporaryDirectory(prefix="craft-negative-") as scratch:
        pathlib.Path(scratch, "mission.cfg").write_text(
            "".join(f"{name}={value}\n" for name, value in config.items())
        )
        command = [str(CRAFT_BINARY)] if module == "full" else [str(CRAFT_BINARY), module]
        run_result = _run(command, cwd=scratch)

        rows = []
        database = pathlib.Path(scratch, "telemetry.db")
        if module == "full" and database.exists():
            with closing(sqlite3.connect(database)) as connection:
                rows = connection.execute("SELECT state, deployed FROM telemetry ORDER BY id").fetchall()

    # The negative test succeeds only if the program refused in the right way.
    expected_failure = run_result["returncode"] == 1 and expected_line in run_result["output"].splitlines()
    if module == "full":
        expected_failure = (expected_failure and bool(rows) and rows[-1][0] == "Failed"
                            and all(deployed == "false" for _, deployed in rows))

    return jsonify({**run_result, "stage": "run", "expected_failure": expected_failure,
                    "injected_fault": f"{key}={bad_value}"})


NUMBER_SETTINGS = ("fuelLevel", "destinationAltitude")
SWITCH_SETTINGS = ("diagnosticsOk", "powerOk", "navigationOk", "communicationsOk")


def _input_error(data):
    """Return why the input cannot be written to a config file, or None if it can."""
    if not isinstance(data, dict):
        return "Send the settings as a JSON object."
    if data.get("module") != "full" and data.get("module") not in VALID_MODULES:
        return "Unknown module."
    for name in NUMBER_SETTINGS:
        value = data.get(name)
        # Odd values such as "abc" or "-5" are allowed: the program must handle them.
        # Line breaks are not, because they could add extra settings to the file.
        if not isinstance(value, str) or len(value) > 32 or not value.isprintable():
            return f"{name} must be a single line of at most 32 characters."
    for name in SWITCH_SETTINGS:
        if not isinstance(data.get(name), bool):
            return f"{name} must be true or false."
    return None


def _shorten(text, keep=30):
    """A long climb prints thousands of lines, so show only the start and the end."""
    lines = text.splitlines()
    if len(lines) <= 2 * keep:
        return text
    return "\n".join(lines[:keep] + [f"... {len(lines) - 2 * keep} lines hidden ..."] + lines[-keep:])


@app.route("/run/custom", methods=["POST"])
def run_custom_mission():
    data = request.get_json(silent=True)
    error = _input_error(data)
    if error:
        return jsonify({"ok": False, "stage": "validation", "output": error}), 400

    build_result = _run(["cmake", "--build", str(BUILD_DIR), "--target", "craft"])
    if not build_result["ok"]:
        return jsonify({**build_result, "stage": "build"})

    config = {name: data[name] for name in NUMBER_SETTINGS}
    config.update({name: "true" if data[name] else "false" for name in SWITCH_SETTINGS})
    module = data["module"]

    # A temporary folder keeps the saved mission.cfg and telemetry.db untouched.
    with tempfile.TemporaryDirectory(prefix="craft-custom-") as scratch:
        pathlib.Path(scratch, "mission.cfg").write_text(
            "".join(f"{name}={value}\n" for name, value in config.items()), encoding="utf-8"
        )
        command = [str(CRAFT_BINARY)] if module == "full" else [str(CRAFT_BINARY), module]
        result = _run(command, cwd=scratch)

    return jsonify({**result, "output": _shorten(result["output"]), "stage": "run"})


@app.route("/db/telemetry", methods=["GET"])
def get_telemetry_rows():
    if not TELEMETRY_DB.exists():
        return jsonify({"ok": True, "rows": [], "message": "No telemetry.db yet. Run the full mission first."})

    connection = sqlite3.connect(TELEMETRY_DB)
    try:
        cursor = connection.execute(
            "SELECT id, state, altitude, deployed FROM telemetry ORDER BY id;"
        )
        rows = [
            {"id": row[0], "state": row[1], "altitude": row[2], "deployed": row[3]}
            for row in cursor.fetchall()
        ]
        return jsonify({"ok": True, "rows": rows, "message": None})
    except sqlite3.Error as error:
        return jsonify({"ok": False, "rows": [], "message": str(error)})
    finally:
        connection.close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    # Local only by default. A container sets HOST=0.0.0.0 so a published port can reach it.
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, debug=False)
