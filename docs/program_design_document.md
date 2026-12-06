# Craft Flight Software — Program Design Document

Dec 3, 2026 · @Ryan Aquino

## 1. Purpose and Scope

This document specifies the design of Craft, a simulated spacecraft flight-software system, for engineers evaluating or extending it. It covers the system's purpose, architecture, interfaces, and data design; a companion Test Plan document covers verification.

Scope: Craft simulates one spacecraft mission — configuration load, five pre-flight checks, launch, ascent, a deployment recheck, and payload release — plus the tooling (dashboard, telemetry, test suites) built to operate and verify it. It does not simulate real orbital mechanics, real sensor hardware, or multi-vehicle operations.

## 2. System Overview

Craft is a simulated spacecraft, built in C++20, that runs one mission end to end: load its configuration, run five pre-flight checks, launch, climb to a target altitude, recheck three of those systems, and release a payload. It is themed as an orbital transfer vehicle (OTV), and was built to practice the actual engineering work behind a real flight-software program — not just to simulate a spacecraft, but to simulate one the way a real test engineer would need to verify it.

The program has two parts that matter: the flight software itself (`src/`, compiled to a single binary, `craft`), and the tooling built around it to run and inspect it — a Python/Flask dashboard, a SQLite telemetry log, and two parallel automated test suites (C++ and Python). This document describes the program itself; a separate Test Plan document covers how it's tested.

## 3. User Stories

| Story ID | Title | Persona | Summary |
| --- | --- | --- | --- |
| US-FSM-001 | Pre-Flight Readiness Gate | Test Engineer | All five pre-flight checks must pass before launch; any single failure blocks it. |
| US-FSM-002 | Deployment Readiness Recheck | Mission Operator | Power, navigation, and communications are rechecked immediately before payload release. |
| US-TEL-001 | Persistent Telemetry Logging | Test Engineer | Every state transition and altitude is written to a real SQLite database as it happens. |
| US-DSH-001 | Isolated Module Execution via Dashboard | Test Engineer | Any check, phase, or the full mission can be run from the dashboard and shows real output. |
| US-CI-001 | Automated Build and Test on Every Push | CI/CD Pipeline | The C++ and Python suites build and run automatically on every push and pull request. |
| US-CFG-001 | Fail-Safe Configuration Loading | Flight Software Developer | Missing or malformed config falls back to safe defaults instead of crashing or truncating. |

### US-FSM-001 — Pre-Flight Readiness Gate

**Functions:** [FN-001](/docs/traceability#FN-001), [FN-002](/docs/traceability#FN-002), [FN-003](/docs/traceability#FN-003), [FN-004](/docs/traceability#FN-004), [FN-005](/docs/traceability#FN-005), [FN-006](/docs/traceability#FN-006)

**As a** Test Engineer, **I want** the mission state machine to require all five pre-flight checks to pass before transitioning to Flying, **so that** I can verify a single failing subsystem reliably blocks launch rather than being silently ignored.

**Acceptance Criteria**

- **AC1 (All Checks Pass):** Given `fuelLevel > 0`, `diagnosticsOk`, `powerOk`, `navigationOk`, and `communicationsOk` are all true, when `step()` is called from `Preparing` with `prepReady=true`, then the next state is `Flying`.
- **AC2 (Single Check Fails Blocks Launch):** Given any one of the five pre-flight checks evaluates false (`prepReady=false`), when `step()` is called from `Preparing`, then the next state is `Failed`, not `Flying`.
- **AC3 (Isolated Verification):** Given a test wants to verify one check's failure in isolation, when each real check (fuel, diagnostics, power, navigation, communications) is exercised individually, then exactly that check's failure — and no other — determines the false result.
- **AC4 (Destination Valid):** Given `destinationAltitude` is missing, not greater than 0, or above `kMaxDestinationAltitude` (100000), when the pre-flight review or the isolated flight module runs, then the craft does not launch.

**Non-Functional & Technical Constraints**

- `step()` must remain a pure function: no I/O, no side effects, callable from a unit test with no real hardware.
- Each of the five checks must sit behind a swappable interface (`PowerSource`, `NavigationSystem`, `CommunicationsLink`) so a test can force a failure deterministically via a mock, without touching production code.

### US-FSM-002 — Deployment Readiness Recheck

**Functions:** [FN-008](/docs/traceability#FN-008)

**As a** Mission Operator, **I want** power, navigation, and communications rechecked immediately before payload release, **so that** a system that degraded after launch cannot still release its payload.

**Acceptance Criteria**

- **AC1 (Recheck Passes):** Given the aircraft has reached `DestinationReached` and power/navigation/communications all currently report healthy, when `step()` is called with `deploymentReady=true`, then the next state is `PayloadReleased`.
- **AC2 (Recheck Fails):** Given `DestinationReached` but at least one of power/navigation/communications is unhealthy, when `step()` is called with `deploymentReady=false`, then the next state is `Failed`, not `PayloadReleased`.
- **AC3 (Fuel and Diagnostics Not Rechecked):** Given the five original pre-flight checks passed at launch, when the deployment recheck runs, then only power, navigation, and communications are re-evaluated — fuel and diagnostics are not part of `readyToDeploy()`.

**Non-Functional & Technical Constraints**

- The recheck must call the same real check functions (`checkPower`, `checkNavigation`, `checkCommunicationsLink`) used at launch, not a separate code path, so a fix to one path fixes both.

### US-TEL-001 — Persistent Telemetry Logging

**Functions:** [FN-011](/docs/traceability#FN-011)

**As a** Test Engineer, **I want** every mission state transition and altitude written to a real SQLite database as it happens, **so that** I can inspect exactly what occurred after a run completes, without re-running the mission.

**Acceptance Criteria**

- **AC1 (Row Per Tick):** Given a mission is running, when the main loop ticks through each state, then `TelemetryLog::logState` writes one row containing state, altitude, and deployed status for that tick.
- **AC2 (Deployed Flag):** Given a tick's state is `PayloadReleased`, when that row is written, then its `deployed` column is `"true"`; for every other state it is `"false"`.
- **AC3 (Open Failure Does Not Crash):** Given the database file cannot be opened, when `TelemetryLog` attempts to open it, then the program reports the SQLite error via `sqlite3_errmsg` and continues without crashing.

**Non-Functional & Technical Constraints**

- All SQL execution must use prepared statements (`sqlite3_prepare_v2` / `bind` / `step` / `finalize`), never string-concatenated SQL.
- Every SQLite return code (open, exec, prepare, both binds, step, close) must be checked; none may be silently ignored.

### US-DSH-001 — Isolated Module Execution via Dashboard

**Functions:** [FN-012](/docs/traceability#FN-012), [FN-013](/docs/traceability#FN-013)

**As a** Test Engineer, **I want** to trigger any single pre-flight check, mission phase, or the full mission from a web dashboard and see the real program's output, **so that** I can verify one subsystem at a time without reading terminal output or re-running the whole mission.

**Acceptance Criteria**

- **AC1 (Valid Module Runs):** Given the dashboard's `/run/program/<module>` route receives one of the 8 valid module names, when the request is POSTed, then the real `craft` binary is rebuilt and run with that argument, and its real stdout is returned.
- **AC2 (Invalid Module Rejected):** Given the route receives a module name outside the valid set, when the request is POSTed, then the server returns HTTP 400 and does not attempt to build or run the binary.
- **AC3 (Full Mission Refreshes Database Panel):** Given the "Full Mission" button is clicked in a real browser, when the run completes successfully, then the Database panel automatically re-queries `telemetry.db` and shows the new row count, with no manual refresh.

**Non-Functional & Technical Constraints**

- The dashboard must never build a shell command from unvalidated input; the module name is checked against a fixed allow-list (`VALID_MODULES`) before it reaches the subprocess call.
- AC3 depends on client-side JavaScript, so it must be verified in a real headless browser, not only through the Flask test client.

### US-CI-001 — Automated Build and Test on Every Push

**Functions:** [FN-014](/docs/traceability#FN-014)

**As** the CI/CD Pipeline, **I want** to build the C++ binary and run both test suites automatically on every push and pull request, **so that** a regression is caught before it reaches a reviewer, independent of whether anyone remembers to run tests locally.

**Acceptance Criteria**

- **AC1 (Two Parallel Jobs):** Given a push or pull request event, when the `ci.yml` workflow runs, then the `cpp` job and the `python` job execute in parallel, each building the project independently.
- **AC2 (C++ Job Gate):** Given the `cpp` job, when it runs, then it must pass `ctest`, `static_analysis.sh`, and `misra_check.sh` in sequence, failing the job if any one step fails.
- **AC3 (Python Job Builds Its Own Binary):** Given the `python` job runs on a fresh runner with no local build artifacts, when it executes, then it builds the `craft` target itself — not relying on the `cpp` job's build — before running `pytest`.
- **AC4 (Environment Portability):** Given the runner has no project-local virtual environment, when the Python suite starts the dashboard as a subprocess, then it launches it with `sys.executable` rather than a hardcoded venv path.

**Non-Functional & Technical Constraints**

- AC4 reflects a real defect found on this project's first actual CI run — a hardcoded venv path failed with `FileNotFoundError` on the runner — this constraint exists because of that incident, not as a hypothetical.
- Playwright's browser binary must be installed in CI (`python -m playwright install --with-deps chromium`) before UI tests run, since it is not preinstalled on the runner.

### US-CFG-001 — Fail-Safe Configuration Loading

**Functions:** [FN-010](/docs/traceability#FN-010)

**As a** Flight Software Developer, **I want** `mission.cfg` parsing to fall back to safe defaults on any malformed or missing input rather than crashing or silently truncating, **so that** a corrupt config can never be mistaken for a healthy one, and a long-running parse never silently stops partway through the file.

**Acceptance Criteria**

- **AC1 (Missing File):** Given `mission.cfg` does not exist, when `loadConfig` is called, then every field in the returned `MissionConfig` takes its fail-safe default (`0.0` or `false`).
- **AC2 (Malformed Number):** Given a line has a non-numeric value, when that line is parsed, then `strtod` fails safely and the field is left at its default rather than crashing the program. The same applies to `nan`, `inf`, and numbers with trailing characters.
- **AC3 (Overlong Line):** Given a config line exceeds `kMaxLineLength`, when `getline` sets `failbit` on that line, then the parser reports it, clears the stream, and continues parsing subsequent lines rather than silently stopping.

**Non-Functional & Technical Constraints**

- No `std::string` or exception-throwing parse function (e.g. `std::stod`) may appear in `config.cpp` — only fixed-size buffers, `strtod`, and `strcmp`.

### US-FLT-001 — Climb to Target Altitude

**Functions:** [FN-007](/docs/traceability#FN-007)

**As a** Test Engineer, **I want** the craft to climb steadily to the target altitude, **so that** I can verify the flight stage from its telemetry.

**Acceptance Criteria**

- **AC1:** Altitude never goes down during a mission.
- **AC2:** The destination is reached before the deployment recheck.

### US-FSM-003 — In-Flight Fault Abort

**Functions:** [FN-009](/docs/traceability#FN-009), [FN-015](/docs/traceability#FN-015)

**As a** Test Engineer, **I want** a power, navigation or communications loss during flight to abort the mission, **so that** a failed vehicle never releases its payload.

**Acceptance Criteria**

- **AC1:** A system lost at a configured altitude ends the mission in Failed with exit code 1.
- **AC2:** No telemetry row says the payload was deployed.

### US-EMU-001 — Sensor Emulator and Scenarios

**Functions:** [FN-016](/docs/traceability#FN-016)

**As a** Test Engineer, **I want** software sensors that misbehave on demand and repeatable mission scenarios, **so that** I can test fault handling without hardware.

**Acceptance Criteria**

- **AC1:** Disconnected, timeout, no data, bad value, stuck and intermittent behaviors are each detected; healthy is not flagged.
- **AC2:** Each scenario ends in its expected state.

### US-RES-001 — Test Results and Evidence

**Functions:** [FN-017](/docs/traceability#FN-017)

**As a** Test Engineer, **I want** per-test results, run history with the code version and saved logs, **so that** I can say when a failure started and attach evidence to a defect.

**Acceptance Criteria**

- **AC1:** Every dashboard run records its commit and a downloadable log.
- **AC2:** A single test case can be run on its own.

## 4. Requirements

Derived from the system's actual behavior, stated as requirements:

- **FR1** — The system shall read mission parameters from a config file at startup and apply fail-safe defaults if the file is missing or a value is unparseable.
- **FR2** — The system shall perform five pre-flight checks (fuel, diagnostics, power, navigation, communications) and shall not proceed to launch unless all five pass and the destination altitude is valid (greater than 0, at most 100000).
- **FR3** — The system shall increase altitude at a fixed rate once launched, and shall recognize arrival at the configured destination altitude.
- **FR4** — The system shall recheck power, navigation, and communications before releasing its payload, and shall not release the payload unless all three pass.
- **FR5** — The system shall record every state transition and altitude to a persistent telemetry log.
- **FR6** — The system shall support running any single check or mission phase in isolation, independent of the full mission sequence.
- **FR7** — The system shall expose its checks, phases, full mission, and telemetry through a local web interface.

## 5. Mission State Machine

[embedded content: mission state machine · 6 states]

`PayloadReleased` and `Failed` are terminal — `step()` never leaves either one once entered. Every arrow above is a single comparison in `mission.cpp`: no I/O, no side effects, which is what makes the whole decision tree testable without a real spacecraft.

## 6. Technology Architecture

[embedded content: technical stack · what calls what]

| Layer | Tools |
| --- | --- |
| Flight software | C++20, CMake |
| C++ testing | GoogleTest, GoogleMock, CTest |
| Static analysis | cppcheck (general checks + a MISRA-addon check, with its real limitations documented) |
| Telemetry storage | SQLite3 (C API) |
| Dashboard | Python 3, Flask |
| Python testing | pytest, Flask test client, Playwright (real headless-browser tests) |
| CI/CD | GitHub Actions, two parallel jobs on every push and pull request |

**C++** — C++20, compiled with `-Wall -Wextra -Werror` (warnings are errors) via Clang locally and GCC in CI. No exceptions, no dynamic allocation in flight code (`std::string` was removed project-wide in favor of fixed-size buffers and `const char*`), every library call's return value checked. Every function declared in a header, and every test-double class, carries a Doxygen-style `/** @brief ... */` comment; every test case documents its priority, entry, and exit criteria in `//` comments.

**Builds** — CMake 3.20+, with GoogleTest/GoogleMock pulled in via `FetchContent`. Two targets: `craft` (the real program) and `craft_tests` (the GoogleTest suite). `scripts/static_analysis.sh` and `scripts/misra_check.sh` run cppcheck separately from the main build; `.vscode/tasks.json` wires configure/build/run/test into VS Code directly.

**SQL** — SQLite3, accessed through its C API directly, no ORM. One table, `telemetry`, created with `CREATE TABLE IF NOT EXISTS` on every run. All inserts use prepared statements (`sqlite3_prepare_v2` / `bind` / `step` / `finalize`) rather than string-concatenated SQL, with every call's return code checked.

**Frontend** — the dashboard is one server-rendered HTML page (`dashboard/templates/index.html`) with plain CSS and vanilla JavaScript: no build step, no framework, no bundler. It talks to the Flask backend with the browser's native `fetch()` API and renders results straight into the DOM.

**Python** — Python 3 (3.12 in CI, 3.15 locally), run inside a project-local virtual environment (`python_tests/.venv/`) rather than installed globally. `pytest` as the runner, Flask's own `test_client` for in-process route tests (no real HTTP), and Playwright for real headless-browser tests. Dependencies pinned in `python_tests/requirements.txt`.

**CI/CD** — GitHub Actions (`.github/workflows/ci.yml`), two parallel jobs on every push and pull request — see the CI/CD Pipeline diagram in the companion Test Plan document.

CI builds the C++ binary and runs the Python test layer on every push; everything else happens the same way whether a person or a test is driving it — the browser calls Flask, Flask shells out to the real `craft` binary, and `craft` writes to the real SQLite file.

## 7. Module Architecture

One subsystem per folder under `src/`, each with a public header and a matching `.cpp`:

| Folder | Responsibility | Key file |
| --- | --- | --- |
| `flight/` | Altitude math and the "liftoff" announcement | `altitude.cpp`, `flight.cpp` |
| `preparation/` | The five pre-flight checks and their combined result | `fuel.cpp`, `diagnostics.cpp`, `power.cpp`, `navigation.cpp`, `communications.cpp`, `preparation.cpp` |
| `deployment/` | Rechecks power, navigation, communications before payload release | `deployment.cpp` |
| `mission/` | The pure state-machine transition function | `mission.cpp` |
| `payload/` | Announces cargo-bay release | `payload.cpp` |
| `config/` | Parses `mission.cfg` into a `MissionConfig` | `config.cpp` |
| `telemetry/` | Writes mission state/altitude to a real SQLite database | `telemetry.cpp` |
| `main.cpp` | Entry point — dispatches to one module, or the full mission | (top level) |

`main.cpp` reads `mission.cfg`, then either runs the full mission (`runFullMission`) or, if given a command-line argument, runs exactly one named module in isolation (`runModule`) — `fuel`, `diagnostics`, `power`, `navigation`, `communications`, `preparation`, `deployment`, or `flight`. That second mode is what lets the dashboard drive any single check directly.

## 8. Design Rationale

**Interfaces, not direct dependencies.** Each of the three hardware-backed checks (power, navigation, communications) is expressed as an interface (`PowerSource`, `NavigationSystem`, `CommunicationsLink`) with one real implementation (`BatteryPowerSource`, `GpsNavigationSystem`, `RadioCommunicationsLink`) and one mock (`MockPowerSource`, and so on, used only in tests). The function that uses them (`checkPower`, `checkNavigation`, `checkCommunicationsLink`) never knows which one it's holding — which is exactly what lets a test substitute a mock without touching any production code, and what would let a real hardware-in-the-loop backend be substituted later the same way.

**Stub, fake, and mock are deliberately distinct.** `checkDiagnostics`, `BatteryPowerSource::isOnline`, `GpsNavigationSystem::isLocked`, and `RadioCommunicationsLink::isLinked` are stubs — they pass a config-supplied value straight through with no computation. `hasFuel` is the one fake — it has a real rule (`fuelLevel > 0.0`) and computes a genuinely different answer for different inputs. The three `Mock*` classes exist only in the test suite and record how they were called, which is what lets a test assert "this was called exactly once," not just "this returned the right value."

**A pure decision function drives everything.** `step()` in `mission.cpp` takes the current state and the relevant inputs and returns the next state — no I/O, no side effects. `main.cpp` does nothing but run the side effects each state requires (printing, running the real checks, logging telemetry) and then ask `step()` what comes next. That separation is what makes the entire mission's logic testable without a real spacecraft, real hardware, or even a terminal.

**Safety-focused C++ discipline**, upheld by hand and re-verified repeatedly: no exceptions, no dynamic allocation (`std::string` was removed from every flight-code file in favor of fixed-size buffers and `const char*`), every library call's return value checked (SQLite open/exec/prepare/bind/step/close), every loop provably bounded, no recursion, no global mutable state, and RAII for the one real resource held (`TelemetryLog`'s database handle). This is not literal MISRA C++ certification — the project is explicit about that limitation — but the real underlying practices a safety-critical C++ codebase would require.

## 9. Data Design

**`mission.cfg`** is a plain `key=value` text file read at startup. Every field has a fail-safe default (`0.0` / `false`) if the file can't be opened or a line can't be parsed — a missing or corrupt config can never be silently treated as a working one.

| Key | Type | Meaning |
| --- | --- | --- |
| `fuelLevel` | number | Fuel quantity; must be greater than 0 to pass |
| `destinationAltitude` | number | Altitude that counts as "arrived" |
| `diagnosticsOk` | true/false | Instrumentation check result |
| `powerOk` | true/false | Power system check result |
| `navigationOk` | true/false | Navigation lock check result |
| `communicationsOk` | true/false | Communications link check result |

**`telemetry.db`** is a real SQLite database, created fresh if it doesn't exist. One table, `telemetry`, with one row written per mission-loop tick:

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER | Auto-incrementing row number |
| `state` | TEXT | The mission state at that moment (`Idle`, `Preparing`, `Flying`, `DestinationReached`, `PayloadReleased`, or `Failed`) |
| `altitude` | REAL | Altitude at that moment |
| `deployed` | TEXT | `"true"` only on the row where `state` is `PayloadReleased`, `"false"` otherwise |

## 10. Operational Tooling

A small local Flask app (`dashboard/app.py`, `dashboard/templates/index.html`) that builds and runs the real program and shows the real results — nothing in it is mocked or simulated separately from the actual binary. Three panels:

- **Program** — nine buttons: the five individual checks (fuel, diagnostics, power, navigation, communications), the three mission phases (preparation, deployment, flight), and the full mission. Each one rebuilds `craft` and runs it with the matching command-line argument, then shows its real output.
- **Database** — reads `telemetry.db` directly and renders every row as a table, with a row-count badge. Refreshes automatically right after a Full Mission run, since that's the only run that writes telemetry.
- **Tests** — one button runs the C++ suite (`cmake --build` then `ctest`), one runs the Python suite (`pytest`), each showing the real terminal output.

Run it with `python_tests/.venv/bin/python dashboard/app.py`, then open `http://127.0.0.1:5050`.

## 11. Assumptions and Constraints

**Assumptions**

- A single mission config (`mission.cfg`) exists in the program's working directory at startup.
- The dashboard and the `craft` binary run on the same machine; the dashboard has no mechanism to run `craft` remotely.

**Constraints**

- Flight code (`src/`) avoids exceptions, dynamic allocation, and unchecked library calls, in line with safety-critical C++ practice — see Design Rationale.
- The project targets a single mission run per process; `craft` does not support running multiple concurrent missions.
- MISRA C++ compliance is not independently verified — see Design Rationale and the companion Test Plan's Known Limitations section.

## 12. References

- Companion document: **Craft Flight Software — Test Plan** (test strategy, priority classification, coverage matrix, CI/CD pipeline)
- Source repository: `craft_flight_software` (private GitHub repository)
