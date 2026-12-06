# Dashboard Help

How to use the Orbital Transfer Vehicle (OTV) Test Dashboard. It runs a software simulation only.

## Jump to a section

- [Overall test status](/#section-status)
- Modules: [Preparation](/#section-preparation), [Flight](/#section-flight), [Deployment](/#section-deployment), [Full mission](/#section-full)
- [Scenarios and sensor emulator](/#section-scenarios)
- [Custom mission](/#control-custom)
- [Telemetry database](/#control-database)
- [CMake + CTest](/#control-cpp) and [pytest](/#control-python)
- [Test types](/#section-types)
- [Run history](/#section-history)
- [CI/CD pipeline](/#section-ci)

## Quick start

- Click **Run all tests** under [Overall test status](/#section-status).
- Check the number in the left menu: green means both suites passed, red means something failed, gray means not run or incomplete.
- The number is from the last run. Run again after changing code.

## Running modules

Go to [Preparation](/#section-preparation), the first module box.

| Box | What it runs |
| --- | --- |
| Preparation | the five pre-flight checks |
| Flight | the climb to the target altitude |
| Deployment | the recheck before payload release |
| Full mission | all of them in order |

- **Run** buttons use the saved `mission.cfg`.
- **Negative test** buttons break one setting on purpose. `FAILED (expected)` means the program refused correctly. `UNEXPECTED PASS` is a defect.

## Custom mission

Go to [Custom mission](/#control-custom).

Type a fuel level and destination altitude, tick or untick systems, choose what to run and click **Run custom**. Fuel must be above 0. Altitude must be above 0 and no more than 100000.

## Scenarios and sensor emulator

Go to [Scenarios and sensor emulator](/#section-scenarios).

- A **scenario** button runs a complete mission with a planned event, such as power lost mid-climb.
- For the **emulator**, choose a sensor and a behavior, then click **Run emulator**. A detected fault is applied at altitude 50.
- A red graph means the mission failed. `PASS` checks mean the failure was handled safely.

## Tests and results

- [**Test types**](/#section-types) runs unit, integration, regression, end-to-end or browser tests. A parametrized test is one test with several runs.
- [**View all test cases**](/docs/tests) lists every test with its ID, last result and a **Run** button. Type in the box to filter.
- **View related tests** under a button shows the tests for that function.
- [**Traceability matrix**](/docs/traceability) maps function IDs (`FN-`) to user stories and test IDs (`TC-`).
- **Fail demo** and **Simulate failing test** run a deliberately wrong test. Click **Clear simulation** afterward.

## History and logs

- [**Run history**](/#section-history) shows the last 30 runs with the code version.
- **open** shows a log in the browser; **download** saves a copy. Logs are in `build/test_history/`.
- **Record a demo failure** adds a labeled failure to the history.

## Good to know

- Running the Python tests resets `telemetry.db`.
- The [CI/CD section](/#section-ci) shows the pipeline. Real CI results are on GitHub. Continuous delivery is not set up.
- The dashboard has no login. Keep it on your own computer.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| Page looks old | press Cmd+Shift+R |
| Page does not load | start the server: `PORT=5052 python_tests/.venv/bin/python dashboard/app.py` |
| Programs are missing | run `cmake -S . -B build` then `cmake --build build` |
