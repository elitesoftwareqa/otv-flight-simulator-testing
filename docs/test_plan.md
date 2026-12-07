# Craft Flight Software — Test Plan

Dec 3, 2026, updated Dec 4, 2026 · @Ryan Aquino

## 1. Purpose and Scope

This document specifies how Craft's flight software is verified: test strategy, priority classification, coverage, and the CI/CD gate that enforces it. It maps each automated test case back to the user stories defined in the companion Program Design Document, so every test traces to a concrete requirement rather than existing for its own sake. The companion document covers the system itself; this one covers only how it is tested.

## 2. System Overview

Craft is a simulated spacecraft flight software system (C++20) built specifically to practice the responsibilities of a Senior Spacecraft Software Test Engineer: writing test plans, implementing integration/regression tests in Python, debugging C/C++, and running tests automatically in CI/CD.

The system simulates five pre-flight checks (fuel, diagnostics, power, navigation, communications) gating launch, a climb during which a lost system aborts the mission, a deployment-readiness recheck (power, navigation, communications) gating payload release, and a pure state-machine transition function (`step()`) that makes every mission decision. 103 test cases cover it and its tooling: 48 in C++ (GoogleTest/CTest, 48 runs) and 55 in Python (pytest, 122 runs). A parametrized test is one test case with several runs. A Flask dashboard runs modules, negative tests, custom missions, scenarios, a software sensor emulator and the test suites, and keeps results with the code version.

## 3. Test Strategy

Five test types, each answering a different question:

- **Unit** — does one function work in isolation? Mocks (GoogleMock) stand in for every real dependency, so nothing outside the function under test can affect the result.
- **Integration** — do multiple real pieces work correctly together, with no mocks? This is what actually proves a combined check (like `prepareForFlight()`'s five-check `&&` chain) blocks launch on a real failure, not just that one piece can report failure in isolation.
- **Regression** — does a known-good result stay known-good? These lock in exact values (a committed config file's parsed output) or a specific bug fix (a malformed config value no longer crashing the program), so a future change can't silently undo either.
- **End-to-end** — does the whole compiled program actually work, run as a real subprocess, checked against its real output and real database? No piece is isolated or faked here.
- **Browser (UI)** — does the dashboard work when a person clicks it? Playwright drives a real headless browser.

Negative tests (break one input and expect a refusal), boundary tests (values at and just past a limit) and fault injection (a system lost at a chosen altitude, or a misbehaving emulated sensor) are used across these types. Each test is assigned one type by its name and file.

## 4. Test Cases by User Story

Each user story in the Program Design Document is verified by the automated test case(s) below. A story's acceptance criteria are listed separately where different tests cover different criteria.

| Story ID | Title | Persona | Summary |
| --- | --- | --- | --- |
| US-FSM-001 | Pre-Flight Readiness Gate | Test Engineer | All five pre-flight checks must pass before launch; any single failure blocks it. |
| US-FSM-002 | Deployment Readiness Recheck | Mission Operator | Power, navigation, and communications are rechecked immediately before payload release. |
| US-TEL-001 | Persistent Telemetry Logging | Test Engineer | Every state transition and altitude is written to a real SQLite database as it happens. |
| US-DSH-001 | Isolated Module Execution via Dashboard | Test Engineer | Any check, phase, or the full mission can be run from the dashboard and shows real output. |
| US-CI-001 | Automated Build and Test on Every Push | CI/CD Pipeline | The C++ and Python suites build and run automatically on every push and pull request. |
| US-CFG-001 | Fail-Safe Configuration Loading | Flight Software Developer | Missing or malformed config falls back to safe defaults instead of crashing or truncating. |
| US-FLT-001 | Climb to Target Altitude | Test Engineer | The craft climbs steadily to the target altitude. |
| US-FSM-003 | In-Flight Fault Abort | Test Engineer | A system lost in flight aborts the mission without releasing the payload. |
| US-EMU-001 | Sensor Emulator and Scenarios | Test Engineer | Software sensors misbehave on demand and mission scenarios repeat exactly. |
| US-RES-001 | Test Results and Evidence | Test Engineer | Per-test results, run history with code version, and saved logs. |

| User Story | AC | Behavior (Given / When / Then) | Test Case(s) |
| --- | --- | --- | --- |
| US-FSM-001 — Pre-Flight Readiness Gate | AC1 | **Given** all five pre-flight checks are true, **when** `step()` is called from `Preparing` with `prepReady=true`, **then** the next state is `Flying`. | `Step.PreparingMovesToFlyingWhenReady` |
| US-FSM-001 | AC2 | **Given** any one of the five checks evaluates false, **when** `step()` is called from `Preparing`, **then** the next state is `Failed`, not `Flying`. | `Step.PreparingMovesToFailedWhenNotReady` |
| US-FSM-001 | AC3 | **Given** each real check needs isolated verification, **when** fuel, diagnostics, power, navigation, and communications are each exercised individually, **then** exactly that check's failure — and no other — determines the false result. | `PrepareForFlightIntegration.*` (one per real check, plus the all-pass case) |
| US-FSM-001 | AC4 | **Given** `destinationAltitude` is missing or out of range, **when** the pre-flight review runs, **then** the craft does not launch. | `HasValidDestination.*`, `PrepareForFlightIntegration.ReturnsFalseWhenDestinationIsMissing` |
| US-FSM-002 — Deployment Readiness Recheck | AC1 | **Given** the craft has reached `DestinationReached` and power/navigation/communications report healthy, **when** `step()` is called with `deploymentReady=true`, **then** the next state is `PayloadReleased`. | `Step.DestinationReachedMovesToPayloadReleasedWhenDeploymentIsReady` |
| US-FSM-002 | AC2 | **Given** `DestinationReached` but at least one of power/navigation/communications is unhealthy, **when** `step()` is called with `deploymentReady=false`, **then** the next state is `Failed`, not `PayloadReleased`. | `Step.DestinationReachedMovesToFailedWhenDeploymentIsNotReady` |
| US-FSM-002 | AC3 | **Given** the five pre-flight checks already passed at launch, **when** the deployment recheck runs, **then** only power, navigation, and communications are re-evaluated — fuel and diagnostics are not part of `readyToDeploy()`. | `ReadyToDeployIntegration.*` (4 tests) |
| US-TEL-001 — Persistent Telemetry Logging | AC1 | **Given** a mission is running, **when** the main loop ticks through each state, **then** `TelemetryLog::logState` writes one row with state, altitude, and deployed status for that tick. | `TelemetryLogIntegration.WritesStateToRealDatabase` |
| US-TEL-001 | AC2 | **Given** a tick's state is `PayloadReleased`, **when** that row is written, **then** its `deployed` column is `"true"`; for every other state it is `"false"`. | `test_db_telemetry_reflects_a_real_mission_run` |
| US-TEL-001 | AC3 | **Given** the database file cannot be opened, **when** `TelemetryLog` attempts to open it, **then** the program reports the SQLite error via `sqlite3_errmsg` and continues without crashing. | `TelemetryLogIntegration.HandlesUnopenableDatabaseWithoutCrashing` |
| US-DSH-001 — Isolated Module Execution via Dashboard | AC1 | **Given** the dashboard's `/run/program/<module>` route receives one of the 8 valid module names, **when** the request is POSTed, **then** the real `craft` binary is rebuilt and run with that argument, and its real stdout is returned. | `test_run_program_each_module_succeeds` (parametrized across all 8 modules) |
| US-DSH-001 | AC2 | **Given** the route receives a module name outside the valid set, **when** the request is POSTed, **then** the server returns HTTP 400 and does not attempt to build or run the binary. | `test_run_program_unknown_module_is_rejected` |
| US-DSH-001 | AC3 | **Given** the "Full Mission" button is clicked in a real browser, **when** the run completes successfully, **then** the Database panel automatically re-queries `telemetry.db` and shows the new row count, with no manual refresh. | `test_clicking_full_mission_populates_database_table` (Playwright) |
| US-CI-001 — Automated Build and Test on Every Push | AC1 | **Given** a push or pull request event, **when** the `ci.yml` workflow runs, **then** the `cpp` and `python` jobs execute in parallel, each building the project independently. | Verified by `.github/workflows/ci.yml` itself, not a unit test — see the CI/CD Pipeline section |
| US-CI-001 | AC2 | **Given** the `cpp` job, **when** it runs, **then** it must pass `ctest`, `static_analysis.sh`, and `misra_check.sh` in sequence, failing the job if any one step fails. | Verified by `.github/workflows/ci.yml` itself |
| US-CI-001 | AC3 | **Given** the `python` job runs on a fresh runner with no local build artifacts, **when** it executes, **then** it builds the `craft` target itself before running `pytest`. | Verified by `.github/workflows/ci.yml` itself |
| US-CI-001 | AC4 | **Given** the runner has no project-local virtual environment, **when** the Python suite starts the dashboard as a subprocess, **then** it launches it with `sys.executable` rather than a hardcoded venv path. | Verified by `.github/workflows/ci.yml` itself and its real first-run failure |
| US-CFG-001 — Fail-Safe Configuration Loading | AC1 | **Given** `mission.cfg` does not exist, **when** `loadConfig` is called, **then** every field in the returned `MissionConfig` takes its fail-safe default (`0.0` or `false`). | `LoadConfig.ReturnsSafeDefaultsWhenFileIsMissing` |
| US-CFG-001 | AC2 | **Given** a line has a non-numeric value, **when** that line is parsed, **then** `strtod` fails safely and the field is left at its default rather than crashing the program. | `LoadConfigRegression.FallsBackToDefaultOnMalformedNumber`, `LoadConfigRegression.RejectsNonFiniteAndPartialNumbers` |
| US-CFG-001 | AC3 | **Given** a config line exceeds `kMaxLineLength`, **when** `getline` sets `failbit` on that line, **then** the parser reports it, clears the stream, and continues parsing subsequent lines rather than silently stopping. | `LoadConfigRegression.ContinuesParsingAfterOverlongLine` |
| US-FLT-001 | AC1 | **Given** a healthy mission, **when** telemetry is read, **then** altitude never goes down and ends at the target. | `test_telemetry_altitude_never_goes_down` |
| US-FLT-001 | AC2 | **Given** a healthy mission, **when** it runs, **then** the destination is reached before the deployment recheck. | `test_telemetry_states_are_in_order` |
| US-FSM-003 | AC1 | **Given** a system set to fail at an altitude, **when** the craft reaches it, **then** the mission ends in `Failed` with exit code 1. | `test_in_flight_fault_aborts_without_release`, `Step.FlyingAbortsWhenASystemFails`, `InFlightFault.*` |
| US-FSM-003 | AC2 | **Given** an aborted mission, **when** telemetry is read, **then** no row says the payload was deployed. | `test_in_flight_fault_aborts_without_release` |
| US-EMU-001 | AC1 | **Given** each emulated sensor behavior, **when** the monitor reads it, **then** every faulty one is detected and a healthy one is not. | `test_emulator_faults_are_detected` |
| US-EMU-001 | AC2 | **Given** each mission scenario, **when** it runs, **then** it ends in its expected state. | `test_scenario_ends_as_expected` |
| US-RES-001 | AC1 | **Given** a dashboard test run, **when** it finishes, **then** its commit and log are recorded. | `test_result_history_and_log_for_a_single_test` |

## 5. Priority Classification

- **P0** — safety-critical, or proves the core mission logic works at all. A failure here means something is fundamentally broken or unsafe: the launch go/no-go gate, the deployment go/no-go gate, the one real fake (`hasFuel`) ever reporting fuel present when there is none, or either direction of the full end-to-end run.
- **P1** — important functionality; a failure is a bug, not a safety hazard: individual check correctness, terminal-state behavior, telemetry integrity, config-drift guards.
- **P2** — low stakes, correctness of a helper with no safety implication: basic arithmetic, an unrealistic edge case.

| Priority | Test cases | % of suite |
| --- | --- | --- |
| P0 | 51 | 49% |
| P1 | 38 | 37% |
| P2 | 14 | 14% |
| **Total** | **103** | **100%** |

## 6. Build Acceptance Gate

The fast pass/fail gate for any change is the 51 P0 test cases. They cover the launch gate, the deployment gate, the in-flight abort, the fail-safe config paths and the end-to-end runs. A change is accepted only when the whole suite passes: 170 runs, 48 C++ and 122 Python.

CI runs the complete suite on every push rather than a filtered P0 job, because the full run takes well under a minute. Priority is used for triage, to say how urgently a failure needs attention.

## 7. Coverage Matrix

| Type | C++ | Python | Test cases | Runs |
| --- | --- | --- | --- | --- |
| Unit | 29 | 3 | 32 | 56 |
| Integration | 13 | 32 | 45 | 82 |
| Regression | 4 | 0 | 4 | 4 |
| End-to-end | 2 | 5 | 7 | 9 |
| Browser (UI) | 0 | 15 | 15 | 19 |
| **Total** | **48** | **55** | **103** | **170** |

Each pre-flight check has unit and integration coverage of its failure, and each dashboard module has a passing and a negative run. Coverage here means requirements mapped to tests; line coverage has not been measured.

## 8. Test Case Inventory

All 103 test cases, with permanent IDs from `docs/test_ids.json`. The dashboard's test case list shows the same tests with their descriptions and last results.

| Test ID | Test Case | Suite | Type | Priority | User Story | Runs |
| --- | --- | --- | --- | --- | --- | --- |
| TC-001 | `IncreaseAltitude.AddsIncreaseCountToCurrentAltitude` | C++ | Unit | P2 | US-FLT-001 | 1 |
| TC-002 | `IncreaseAltitude.HandlesNegativeIncrease` | C++ | Unit | P2 | US-FLT-001 | 1 |
| TC-003 | `DecreaseAltitude.SubtractsDecreaseCountFromCurrentAltitude` | C++ | Unit | P2 | US-FLT-001 | 1 |
| TC-004 | `DecreaseAltitude.HandlesNegativeDecrease` | C++ | Unit | P2 | US-FLT-001 | 1 |
| TC-005 | `Step.IdleAlwaysMovesToPreparing` | C++ | Unit | P1 | US-FSM-003 | 1 |
| TC-006 | `Step.PreparingMovesToFlyingWhenReady` | C++ | Unit | P0 | US-FSM-001, US-FSM-003 | 1 |
| TC-007 | `Step.PreparingMovesToFailedWhenNotReady` | C++ | Unit | P0 | US-FSM-001, US-FSM-003 | 1 |
| TC-008 | `Step.FlyingStaysFlyingBelowDestinationAltitude` | C++ | Unit | P1 | US-FLT-001, US-FSM-003 | 1 |
| TC-009 | `Step.FlyingReachesDestinationAtTargetAltitude` | C++ | Unit | P0 | US-FLT-001, US-FSM-003 | 1 |
| TC-010 | `Step.DestinationReachedMovesToPayloadReleasedWhenDeploymentIsReady` | C++ | Unit | P0 | US-FSM-002, US-FSM-003 | 1 |
| TC-011 | `Step.DestinationReachedMovesToFailedWhenDeploymentIsNotReady` | C++ | Unit | P0 | US-FSM-002, US-FSM-003 | 1 |
| TC-012 | `Step.PayloadReleasedIsTerminal` | C++ | Unit | P1 | US-FSM-003 | 1 |
| TC-013 | `Step.FailedIsTerminal` | C++ | Unit | P1 | US-FSM-003 | 1 |
| TC-014 | `HasFuel.TrueWhenTankHasFuel` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-015 | `HasFuel.FalseWhenTankIsEmpty` | C++ | Unit | P0 | US-FSM-001 | 1 |
| TC-016 | `HasFuel.FalseWhenTankIsNegative` | C++ | Unit | P2 | US-FSM-001 | 1 |
| TC-017 | `CheckCommunicationsLink.ReturnsTrueWhenLinkIsUp` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-018 | `CheckCommunicationsLink.ReturnsFalseWhenLinkIsDown` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-019 | `CheckPower.ReturnsTrueWhenPowerIsOnline` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-020 | `CheckPower.ReturnsFalseWhenPowerIsOffline` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-021 | `CheckNavigation.ReturnsTrueWhenLockIsAcquired` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-022 | `CheckNavigation.ReturnsFalseWhenLockIsLost` | C++ | Unit | P1 | US-FSM-001 | 1 |
| TC-023 | `LoadConfig.ReturnsSafeDefaultsWhenFileIsMissing` | C++ | Unit | P0 | US-CFG-001, US-DSH-001 | 1 |
| TC-024 | `HasValidDestination.FalseForUnusableAltitudes` | C++ | Unit | P0 | US-FSM-001 | 1 |
| TC-025 | `HasValidDestination.TrueWithinRange` | C++ | Unit | P1 | US-FLT-001, US-FSM-001 | 1 |
| TC-026 | `PrepareForFlightIntegration.ReturnsTrueWhenEveryRealCheckPasses` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-027 | `PrepareForFlightIntegration.ReturnsFalseWhenFuelIsEmpty` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-028 | `PrepareForFlightIntegration.ReturnsFalseWhenDiagnosticsFail` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-029 | `PrepareForFlightIntegration.ReturnsFalseWhenPowerIsOffline` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-030 | `PrepareForFlightIntegration.ReturnsFalseWhenNavigationIsNotLocked` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-031 | `PrepareForFlightIntegration.ReturnsFalseWhenCommunicationsAreDown` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-032 | `PrepareForFlightIntegration.ReturnsFalseWhenDestinationIsMissing` | C++ | Integration | P0 | US-FSM-001 | 1 |
| TC-033 | `ReadyToDeployIntegration.ReturnsTrueWhenEveryRealCheckPasses` | C++ | Integration | P0 | US-FSM-002 | 1 |
| TC-034 | `ReadyToDeployIntegration.ReturnsFalseWhenPowerIsOffline` | C++ | Integration | P0 | US-FSM-001, US-FSM-002 | 1 |
| TC-035 | `ReadyToDeployIntegration.ReturnsFalseWhenNavigationIsNotLocked` | C++ | Integration | P0 | US-FSM-001, US-FSM-002 | 1 |
| TC-036 | `ReadyToDeployIntegration.ReturnsFalseWhenCommunicationsAreDown` | C++ | Integration | P0 | US-FSM-001, US-FSM-002 | 1 |
| TC-037 | `TelemetryLogIntegration.WritesStateToRealDatabase` | C++ | Integration | P1 | US-TEL-001 | 1 |
| TC-038 | `TelemetryLogIntegration.HandlesUnopenableDatabaseWithoutCrashing` | C++ | Integration | P1 | US-TEL-001 | 1 |
| TC-039 | `LoadConfigRegression.MatchesCommittedMissionConfig` | C++ | Regression | P1 | US-CFG-001, US-DSH-001 | 1 |
| TC-040 | `LoadConfigRegression.FallsBackToDefaultOnMalformedNumber` | C++ | Regression | P0 | US-CFG-001, US-DSH-001 | 1 |
| TC-041 | `LoadConfigRegression.ContinuesParsingAfterOverlongLine` | C++ | Regression | P0 | US-CFG-001, US-DSH-001 | 1 |
| TC-042 | `LoadConfigRegression.RejectsNonFiniteAndPartialNumbers` | C++ | Regression | P0 | US-CFG-001, US-DSH-001 | 1 |
| TC-043 | `CraftEndToEnd.ProducesSuccessfulTelemetryRun` | C++ | End-to-end | P0 | US-FSM-003 | 1 |
| TC-044 | `CraftEndToEnd.AbortsAndLogsFailedWhenPrepCheckFails` | C++ | End-to-end | P0 | US-FSM-003 | 1 |
| TC-045 | `test_craft_end_to_end.py::test_produces_successful_telemetry_run` | Python | End-to-end | P0 | US-FSM-003 | 1 |
| TC-046 | `test_craft_end_to_end.py::test_aborts_and_logs_failed_when_prep_check_fails` | Python | End-to-end | P0 | US-FSM-003 | 1 |
| TC-047 | `test_dashboard_routes.py::test_index_returns_dashboard_page` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-048 | `test_dashboard_routes.py::test_run_program_each_module_succeeds` | Python | Integration | P0 | US-DSH-001, US-FLT-001, US-FSM-001, US-FSM-002 | 8 |
| TC-049 | `test_dashboard_routes.py::test_run_program_unknown_module_is_rejected` | Python | Integration | P0 | US-DSH-001 | 1 |
| TC-050 | `test_dashboard_routes.py::test_run_program_full_mission_succeeds` | Python | Integration | P0 | US-DSH-001, US-FSM-003 | 1 |
| TC-051 | `test_dashboard_routes.py::test_db_telemetry_reports_no_rows_when_missing` | Python | Integration | P1 | US-TEL-001 | 1 |
| TC-052 | `test_dashboard_routes.py::test_db_telemetry_reflects_a_real_mission_run` | Python | Integration | P0 | US-TEL-001 | 1 |
| TC-053 | `test_dashboard_routes.py::test_negative_scenario_fails_as_expected` | Python | Integration | P0 | US-FSM-001, US-FSM-002, US-FSM-003 | 9 |
| TC-054 | `test_dashboard_routes.py::test_unknown_negative_scenario_is_rejected` | Python | Integration | P0 | US-DSH-001 | 1 |
| TC-055 | `test_dashboard_routes.py::test_failure_demo_fails_as_expected` | Python | Integration | P1 | US-CI-001 | 2 |
| TC-056 | `test_dashboard_routes.py::test_custom_mission_boundaries` | Python | Integration | P0 | US-DSH-001 | 9 |
| TC-057 | `test_dashboard_routes.py::test_custom_mission_rejects_unsafe_input` | Python | Integration | P0 | US-DSH-001 | 5 |
| TC-058 | `test_dashboard_routes.py::test_document_pages_load` | Python | Integration | P1 | US-DSH-001 | 3 |
| TC-059 | `test_dashboard_routes.py::test_unknown_document_is_not_found` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-060 | `test_dashboard_routes.py::test_every_dashboard_control_links_to_real_tests` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-061 | `test_dashboard_routes.py::test_id_file_matches_the_tests` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-062 | `test_dashboard_routes.py::test_traceability_maps_both_ways` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-063 | `test_dashboard_ui.py::test_page_loads_with_all_three_sections` | Python | Browser (UI) | P1 | US-DSH-001 | 1 |
| TC-064 | `test_dashboard_ui.py::test_clicking_fuel_check_shows_ran_ok` | Python | Browser (UI) | P0 | US-FSM-001 | 1 |
| TC-065 | `test_dashboard_ui.py::test_clicking_full_mission_populates_database_table` | Python | Browser (UI) | P0 | US-FSM-003, US-TEL-001 | 1 |
| TC-066 | `test_dashboard_ui.py::test_clicking_negative_test_shows_expected_failure` | Python | Browser (UI) | P0 | US-FSM-001 | 1 |
| TC-067 | `test_dashboard_ui.py::test_typing_empty_fuel_shows_refused` | Python | Browser (UI) | P0 | US-DSH-001 | 1 |
| TC-068 | `test_dashboard_ui.py::test_menu_stays_on_every_page` | Python | Browser (UI) | P1 | US-DSH-001 | 1 |
| TC-069 | `test_dashboard_ui.py::test_links_go_from_dashboard_to_tests_and_back` | Python | Browser (UI) | P1 | US-DSH-001 | 1 |
| TC-070 | `test_dashboard_ui.py::test_each_section_shows_its_own_result` | Python | Browser (UI) | P1 | US-DSH-001 | 4 |
| TC-071 | `test_dashboard_ui.py::test_flowchart_is_horizontal_and_jumps_to_sections` | Python | Browser (UI) | P2 | US-DSH-001 | 1 |
| TC-072 | `test_dashboard_ui.py::test_flowchart_is_always_present` | Python | Browser (UI) | P1 | US-DSH-001 | 1 |
| TC-073 | `test_dashboard_routes.py::test_status_counts_are_read_from_output` | Python | Unit | P0 | US-DSH-001 | 5 |
| TC-074 | `test_dashboard_routes.py::test_status_reports_not_run_then_failure` | Python | Integration | P0 | US-DSH-001 | 1 |
| TC-075 | `test_dashboard_routes.py::test_status_simulated_failure_can_be_set_and_cleared` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-076 | `test_dashboard_routes.py::test_index_shows_main_user_story_above_mission_flow` | Python | Integration | P2 | US-DSH-001 | 1 |
| TC-077 | `test_dashboard_ui.py::test_menu_logo_loads_on_every_page` | Python | Browser (UI) | P2 | US-DSH-001 | 1 |
| TC-078 | `test_dashboard_routes.py::test_ci_section_matches_the_workflow_file` | Python | Integration | P2 | US-DSH-001 | 1 |
| TC-079 | `test_dashboard_ui.py::test_links_from_tool_names_to_their_tests` | Python | Browser (UI) | P2 | US-DSH-001 | 2 |
| TC-080 | `test_dashboard_routes.py::test_code_screenshot_pages_load` | Python | Integration | P2 | US-DSH-001 | 2 |
| TC-081 | `test_dashboard_routes.py::test_code_page_for_unknown_suite_is_not_found` | Python | Integration | P2 | US-DSH-001 | 1 |
| TC-082 | `Step.FlyingAbortsWhenASystemFails` | C++ | Unit | P0 | US-FLT-001, US-FSM-003 | 1 |
| TC-083 | `InFlightFault.StartsAtTheConfiguredAltitude` | C++ | Unit | P0 | US-FSM-003 | 1 |
| TC-084 | `InFlightFault.NamesTheFailedSystem` | C++ | Unit | P1 | US-FSM-003 | 1 |
| TC-085 | `CheckDiagnostics.ReportsTheDiagnosticsFlag` | C++ | Unit | P0 | US-FSM-001 | 1 |
| TC-086 | `test_craft_end_to_end.py::test_telemetry_altitude_never_goes_down` | Python | End-to-end | P0 | US-FSM-003 | 1 |
| TC-087 | `test_craft_end_to_end.py::test_telemetry_states_are_in_order` | Python | End-to-end | P0 | US-FSM-003 | 1 |
| TC-088 | `test_craft_end_to_end.py::test_in_flight_fault_aborts_without_release` | Python | End-to-end | P0 | US-FSM-003 | 3 |
| TC-089 | `test_gap_features.py::test_emulator_faults_are_detected` | Python | Unit | P0 | US-EMU-001 | 21 |
| TC-090 | `test_gap_features.py::test_scenario_ends_as_expected` | Python | Integration | P0 | US-EMU-001 | 5 |
| TC-091 | `test_gap_features.py::test_scenario_telemetry_check_catches_a_bad_flight` | Python | Unit | P0 | US-EMU-001 | 1 |
| TC-092 | `test_gap_features.py::test_result_history_and_log_for_a_single_test` | Python | Integration | P1 | US-RES-001 | 1 |
| TC-093 | `test_gap_features.py::test_result_routes_reject_unknown_input` | Python | Integration | P0 | US-RES-001 | 3 |
| TC-094 | `test_gap_features.py::test_result_log_route_rejects_other_files` | Python | Integration | P0 | US-RES-001 | 1 |
| TC-095 | `test_dashboard_ui.py::test_scenario_and_emulator_buttons_show_telemetry` | Python | Browser (UI) | P1 | US-EMU-001 | 1 |
| TC-096 | `test_gap_features.py::test_result_demo_failure_is_recorded_only_when_asked` | Python | Integration | P1 | US-RES-001 | 1 |
| TC-097 | `test_gap_features.py::test_result_every_test_has_one_type` | Python | Integration | P1 | US-RES-001 | 1 |
| TC-098 | `test_gap_features.py::test_result_running_a_type_runs_only_that_type` | Python | Integration | P1 | US-RES-001 | 1 |
| TC-099 | `test_dashboard_ui.py::test_type_button_labels_tests_and_results_label_runs` | Python | Browser (UI) | P2 | US-DSH-001 | 1 |
| TC-100 | `test_dashboard_routes.py::test_help_page_is_linked_and_loads` | Python | Integration | P2 | US-DSH-001 | 1 |
| TC-101 | `test_dashboard_ui.py::test_help_links_lead_to_real_dashboard_sections` | Python | Browser (UI) | P1 | US-DSH-001 | 1 |
| TC-102 | `test_dashboard_routes.py::test_traceability_stories_match_the_design_document` | Python | Integration | P1 | US-DSH-001 | 1 |
| TC-103 | `test_telemetry_log.py::test_mission_ends_with_payload_released` | Python | Integration | P1 | US-TEL-001 | 1 |

## 9. CI/CD Pipeline

[embedded content: CI pipeline · 2 parallel jobs]

Both jobs run on every push and pull request. The first real run on GitHub caught a real bug neither local machine could: the python job's `dashboard_server` fixture hardcoded a path to a local virtualenv that doesn't exist on a fresh CI runner, which installs dependencies into the system Python instead — fixed by using `sys.executable` (whatever Python is actually running the test session) instead of a hardcoded path.

## 10. Known Limitations

- **MISRA**: cppcheck's "misra" addon implements MISRA C, not MISRA C++, so many lines raise `misra-config` ("checking incomplete") instead of being analyzed. A pass is not MISRA C++ compliance.
- **Hardware-in-the-loop**: not covered. The sensor emulator is software only and is not connected to the C++ sensor interfaces; a detected fault is translated into a configured in-flight failure at altitude 50.
- **Docker**: the `Dockerfile` builds and runs both suites locally. CI does not use it.
- **Not tested**: orbital mechanics, timing, load or performance, and links to a defect tracker. There is no actuator emulator.
- **Continuous delivery**: not set up.

## 11. References

- Companion document: **Craft Flight Software — Program Design Document** (system purpose, architecture, user stories, requirements)
- Source repository: `craft_flight_software` (private GitHub repository)
