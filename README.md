# Craft Flight Software

A software-only simulation of an orbital transfer vehicle (OTV) mission, written in C++20, with
C++ and Python tests and a test dashboard. It does not control real hardware or model orbital mechanics.

## What it does

Preparation (five checks and a valid destination) → Flight (climb to the target altitude) →
Deployment (recheck power, navigation and communications) → payload release.
A failed check stops the mission. A power, navigation or communications loss during flight aborts it
without releasing the payload (`powerFailAltitude`, `navigationFailAltitude`, `communicationsFailAltitude`
in `mission.cfg`).

## Build and run

Needs CMake, a C++20 compiler, SQLite and Python 3. The first configure downloads GoogleTest.

```bash
cmake -S . -B build
cmake --build build
./build/craft            # full mission, reads mission.cfg
./build/craft fuel       # one module
```

## Test

```bash
ctest --test-dir build --output-on-failure                  # C++ (GoogleTest, gMock)

python3 -m venv python_tests/.venv
source python_tests/.venv/bin/activate
pip install -r python_tests/requirements.txt
python -m playwright install chromium                       # for the browser tests
pytest python_tests -v
```

Running the Python tests resets `telemetry.db`.

## Dashboard

```bash
PORT=5052 python_tests/.venv/bin/python dashboard/app.py    # http://127.0.0.1:5052
```

Run modules, negative tests and custom missions, run both test suites, and follow the links between
functions (`FN-`) and test cases (`TC-`). The dashboard has no login and runs programs on the
machine hosting it, so keep it local.

When you add a test, give it the next ID in `docs/test_ids.json`; a test checks this.

## Scenarios, emulator and evidence

The dashboard runs day-in-the-life scenarios and a software sensor emulator (`emulators/`), draws the
telemetry, keeps run history with the commit ID, saves downloadable logs and runs single test cases.
There is no hardware in the loop.

## Docker

```bash
docker build -t craft-tests .
docker run --rm craft-tests      # builds are in the image; runs the C++ and Python tests

# Dashboard in a container: http://127.0.0.1:5055
docker run --rm -p 127.0.0.1:5055:5050 -e HOST=0.0.0.0 craft-tests python dashboard/app.py
```

Keep `127.0.0.1:` in `-p`: the dashboard has no login. Results and history are lost when the container stops.

## Layout

| Path | Contents |
| --- | --- |
| `src/` | flight software |
| `tests/` | C++ tests |
| `python_tests/` | end-to-end, dashboard route and browser tests |
| `dashboard/` | Flask dashboard |
| `docs/` | program design document, test plan, test IDs |
| `.github/workflows/ci.yml` | CI: builds and tests on every push and pull request (no deployment) |
