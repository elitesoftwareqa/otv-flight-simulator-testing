"""Backend route tests for the dashboard's Flask app.

These hit the real Flask routes in-process via Flask's test client - no
browser, no real HTTP server. They check the dashboard's own logic (status
codes, JSON shape, module validation, database reads), separate from
whether the HTML/JS actually renders correctly (see test_dashboard_ui.py
for that).
"""

import pathlib
import re

import pytest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
TELEMETRY_DB = PROJECT_ROOT / "telemetry.db"

ALL_MODULES_AND_EXPECTED_PASS_TEXT = [
    ("fuel", "Fuel check: PASS"),
    ("diagnostics", "Diagnostics check: PASS"),
    ("power", "Power check: PASS"),
    ("navigation", "Navigation check: PASS"),
    ("communications", "Communications check: PASS"),
    ("preparation", "Preparation: PASS"),
    ("deployment", "Deployment readiness: PASS"),
    ("flight", "Reached destination altitude."),
]


def test_index_returns_dashboard_page(flask_client):
    """
    Priority: P1 - confirms the page itself actually loads.

    Entry: a fresh GET to /.

    Exit: status 200, and the page title text is present in the body.
    """
    response = flask_client.get("/")

    assert response.status_code == 200
    assert b"Orbital Transfer Vehicle (OTV) Test Dashboard" in response.data


@pytest.mark.parametrize("module, expected_text", ALL_MODULES_AND_EXPECTED_PASS_TEXT)
def test_run_program_each_module_succeeds(flask_client, module, expected_text):
    """
    Priority: P0 - proves every module the dashboard can run actually
    works, not just the one or two that happened to get tested first. All
    8 buttons in the UI are backed by this same route - without this, a
    typo in any one of main.cpp's module-dispatch branches would ship
    silently.

    Entry: POST /run/program/<module> for each of the 8 valid modules,
    against the real, committed mission.cfg (every check passes there).

    Exit: status 200, ok is true, and the real output contains that
    module's own expected pass message.
    """
    response = flask_client.post(f"/run/program/{module}")
    data = response.get_json()

    assert response.status_code == 200
    assert data["ok"] is True
    assert expected_text in data["output"]


def test_run_program_unknown_module_is_rejected(flask_client):
    """
    Priority: P0 - this is what stops an arbitrary string from reaching the
    real subprocess call unchecked.

    Entry: POST /run/program/<module> with a module name that isn't in the
    allowed set.

    Exit: status 400, ok is false, and no build or run is attempted.
    """
    response = flask_client.post("/run/program/not_a_real_module")
    data = response.get_json()

    assert response.status_code == 400
    assert data["ok"] is False


def test_run_program_full_mission_succeeds(flask_client):
    """
    Priority: P0 - proves the dashboard's "Full Mission" button actually
    drives the real end-to-end mission, not a stand-in.

    Entry: POST /run/program/full, against the real, committed mission.cfg.

    Exit: status 200, ok is true, and the output shows the mission actually
    reached payload release.
    """
    response = flask_client.post("/run/program/full")
    data = response.get_json()

    assert response.status_code == 200
    assert data["ok"] is True
    assert "Payload released." in data["output"]


def test_db_telemetry_reports_no_rows_when_missing(flask_client):
    """
    Priority: P1 - the database panel must degrade gracefully before any
    mission has ever been run, not error out.

    Entry: telemetry.db deleted before the request.

    Exit: status 200, ok is true, rows is empty, and a helpful message is
    included instead of a raw error.
    """
    TELEMETRY_DB.unlink(missing_ok=True)

    response = flask_client.get("/db/telemetry")
    data = response.get_json()

    assert response.status_code == 200
    assert data["ok"] is True
    assert data["rows"] == []
    assert data["message"] is not None


def test_db_telemetry_reflects_a_real_mission_run(flask_client):
    """
    Priority: P0 - proves the database panel reads the real file the
    program really wrote, not a fixture or a stand-in.

    Entry: run the full mission through the dashboard first, then query
    the database route.

    Exit: status 200, at least one row is returned, and the last row shows
    the mission's real final state.
    """
    flask_client.post("/run/program/full")

    response = flask_client.get("/db/telemetry")
    data = response.get_json()

    assert response.status_code == 200
    assert data["ok"] is True
    assert len(data["rows"]) > 0

    last_row = data["rows"][-1]
    assert last_row["state"] == "PayloadReleased"
    assert last_row["deployed"] == "true"


@pytest.mark.parametrize("module", [module for module, _ in ALL_MODULES_AND_EXPECTED_PASS_TEXT] + ["full"])
def test_negative_scenario_fails_as_expected(flask_client, module):
    """
    Priority: P0 - every negative button must make the program refuse.

    Entry: POST /run/negative/<module>, which breaks one setting.

    Exit: exit code 1, the expected failure message was found, and the saved
    mission.cfg is unchanged.
    """
    config_before = (PROJECT_ROOT / "mission.cfg").read_bytes()

    data = flask_client.post(f"/run/negative/{module}").get_json()

    assert data["returncode"] == 1, data["output"]
    assert data["expected_failure"] is True, data["output"]
    assert (PROJECT_ROOT / "mission.cfg").read_bytes() == config_before


def test_unknown_negative_scenario_is_rejected(flask_client):
    """
    Priority: P0 - only known scenario names may run.

    Entry: POST /run/negative/ with an unknown name.

    Exit: status 400 and ok is false.
    """
    response = flask_client.post("/run/negative/not_a_real_module")

    assert response.status_code == 400
    assert response.get_json()["ok"] is False


@pytest.mark.parametrize("suite", ["cpp", "python"])
def test_failure_demo_fails_as_expected(flask_client, suite):
    """
    Priority: P1 - the "Fail demo" buttons must show a real test failure.

    Entry: POST /run/<suite>/failure.

    Exit: the run is not ok, and it failed for the intended reason.
    """
    data = flask_client.post(f"/run/{suite}/failure").get_json()

    assert data["ok"] is False
    assert data["expected_failure"] is True, data["output"]


def custom_settings(**changes):
    """A healthy set of custom mission inputs, with any changes applied."""
    settings = {
        "module": "preparation", "fuelLevel": "100", "destinationAltitude": "1000",
        "diagnosticsOk": True, "powerOk": True, "navigationOk": True, "communicationsOk": True,
    }
    return {**settings, **changes}


@pytest.mark.parametrize(
    "changes, should_pass",
    [
        ({}, True),
        ({"fuelLevel": "0"}, False),
        ({"fuelLevel": "0.1"}, True),
        ({"fuelLevel": "abc"}, False),
        ({"destinationAltitude": "0"}, False),
        ({"destinationAltitude": "-5"}, False),
        ({"destinationAltitude": "100000"}, True),
        ({"destinationAltitude": "100000.1"}, False),
        ({"powerOk": False}, False),
    ],
)
def test_custom_mission_boundaries(flask_client, changes, should_pass):
    """
    Priority: P0 - typed input must be judged correctly at the limits.

    Entry: POST /run/custom with one setting changed from healthy.

    Exit: ok matches whether the program should accept that value.
    """
    data = flask_client.post("/run/custom", json=custom_settings(**changes)).get_json()

    assert data["ok"] is should_pass, data["output"]


@pytest.mark.parametrize(
    "changes",
    [
        {"module": "not_real"},
        {"fuelLevel": "0\npowerOk=true"},
        {"fuelLevel": "1" * 33},
        {"fuelLevel": 100},
        {"powerOk": "yes"},
    ],
)
def test_custom_mission_rejects_unsafe_input(flask_client, changes):
    """
    Priority: P0 - input that could corrupt the config file must be refused.

    Entry: POST /run/custom with malformed input.

    Exit: status 400, before anything is built or run.
    """
    response = flask_client.post("/run/custom", json=custom_settings(**changes))

    assert response.status_code == 400


@pytest.mark.parametrize(
    "url, expected_text",
    [
        ("/docs/design", b"Program Design Document"),
        ("/docs/test-plan", b"Test Plan"),
        ("/docs/tests", b"IncreaseAltitude.AddsIncreaseCountToCurrentAltitude"),
    ],
)
def test_document_pages_load(flask_client, url, expected_text):
    """
    Priority: P1 - every document link on the dashboard must work.

    Entry: GET the dashboard, then the linked page.

    Exit: the dashboard contains the link, and the page loads with real content.
    """
    assert f'href="{url}"'.encode() in flask_client.get("/").data

    response = flask_client.get(url)

    assert response.status_code == 200
    assert expected_text in response.data


def test_unknown_document_is_not_found(flask_client):
    """
    Priority: P1 - only the known documents may be read.

    Entry: GET /docs/ with an unknown name.

    Exit: status 404.
    """
    assert flask_client.get("/docs/mission.cfg").status_code == 404


def test_every_dashboard_control_links_to_real_tests(flask_client):
    """
    Priority: P1 - no "View related tests" link may lead to an empty list,
    and no pattern may point at a test that no longer exists.

    Entry: the dashboard page and the CONTROLS mapping.

    Exit: each control is on the page with its link, and each pattern matches.
    """
    import documents

    html = flask_client.get("/").get_data(as_text=True)
    names = [name for _, name, _ in documents.find_tests(PROJECT_ROOT)]

    for control, (_, patterns) in documents.CONTROLS.items():
        assert f'id="control-{control}"' in html
        assert f'href="/docs/tests?control={control}"' in html
        for pattern in patterns:
            assert any(re.search(pattern, name) for name in names), (control, pattern)


def test_id_file_matches_the_tests():
    """
    Priority: P1 - every test has one permanent, unique ID.

    Entry: docs/test_ids.json and the tests found in the code.

    Exit: the same set of names, and no ID used twice.
    """
    import documents

    ids = documents.test_ids(PROJECT_ROOT)
    names = {name for _, name, _ in documents.find_tests(PROJECT_ROOT)}

    assert set(ids) == names, f"missing: {names - set(ids)}, stale: {set(ids) - names}"
    assert len(set(ids.values())) == len(ids)


def test_traceability_maps_both_ways(flask_client):
    """
    Priority: P1 - no function without a test, and no test without a function.

    Entry: the function list and every test name.

    Exit: both directions are mapped, and the page loads.
    """
    import documents

    names = [name for _, name, _ in documents.find_tests(PROJECT_ROOT)]
    mapped = {fid for name in names for fid in documents.functions_for(name)}

    assert [n for n in names if not documents.functions_for(n)] == []
    assert mapped == set(documents.FUNCTIONS)
    assert flask_client.get("/docs/traceability").status_code == 200


@pytest.mark.parametrize(
    "suite, output, expected",
    [
        ("cpp", "100% tests passed out of 44", (44, 0)),
        ("cpp", "95% tests passed, 2 tests failed out of 44", (42, 2)),
        ("python", "==== 61 passed, 1 warning in 6.53s ====", (61, 0)),
        ("python", "==== 2 failed, 59 passed in 7.01s ====", (59, 2)),
        ("python", "build error", (0, 0)),
    ],
)
def test_status_counts_are_read_from_output(suite, output, expected):
    """
    Priority: P0 - the status number must never overstate what passed.

    Entry: sample CTest and pytest summary lines.

    Exit: the passed and failed counts match.
    """
    import documents

    assert documents.count_results(suite, output) == expected


def test_status_reports_not_run_then_failure(flask_client, monkeypatch, tmp_path):
    """
    Priority: P0 - one failing suite must turn the overall status to failed.

    Entry: an empty status file, then one passing and one failing result.

    Exit: "not run" first, then state "fail" with the combined counts.
    """
    import documents

    monkeypatch.setattr(documents, "STATUS_FILE", str(tmp_path / "status.json"))
    assert flask_client.get("/status").get_json()["text"] == "not run"

    documents.record_result(PROJECT_ROOT, "cpp", True, "100% tests passed out of 4")
    documents.record_result(PROJECT_ROOT, "python", False, "== 1 failed, 5 passed in 1.00s ==")
    data = flask_client.get("/status").get_json()

    assert (data["state"], data["text"]) == ("fail", "9/10 passing")
    assert b"9/10 passing" in flask_client.get("/docs/tests").data


def test_status_simulated_failure_can_be_set_and_cleared(flask_client, monkeypatch, tmp_path):
    """
    Priority: P1 - a simulation must be clearly marked and must not
    overwrite real results.

    Entry: a passing result, then POST and DELETE /status/simulate.

    Exit: the status turns failed and says simulated, then returns to what
    it was before.
    """
    import documents

    monkeypatch.setattr(documents, "STATUS_FILE", str(tmp_path / "status.json"))
    documents.record_result(PROJECT_ROOT, "cpp", True, "100% tests passed out of 4")
    before = flask_client.get("/status").get_json()

    assert flask_client.post("/status/simulate").get_json()["expected_failure"] is True
    during = flask_client.get("/status").get_json()
    assert (during["state"], during["text"]) == ("fail", "4/5 passing (simulated)")

    flask_client.delete("/status/simulate")
    assert flask_client.get("/status").get_json() == before


def test_index_shows_main_user_story_above_mission_flow(flask_client):
    """
    Priority: P2 - readers should see what is being tested before the flow.

    Entry: the dashboard page.

    Exit: the story appears, before the mission flowchart.
    """
    html = flask_client.get("/").get_data(as_text=True)

    assert html.index("Pre-Flight Readiness Gate") < html.index('class="flow-bar"')
    assert 'href="/docs/design#US-FSM-001"' in html
    assert b'id="US-FSM-001"' in flask_client.get("/docs/design").data


def test_ci_section_matches_the_workflow_file(flask_client):
    """
    Priority: P2 - the pipeline shown must be the one that really runs.

    Entry: the workflow file and the dashboard page.

    Exit: both jobs and their test steps appear.
    """
    import documents

    jobs = dict(documents.ci_jobs(PROJECT_ROOT))
    html = flask_client.get("/").get_data(as_text=True)

    assert set(jobs) == {"cpp", "python"}
    assert "Run C++ tests" in jobs["cpp"] and "Run Python tests" in jobs["python"]
    assert "Job: cpp" in html and "Run Python tests" in html


@pytest.mark.parametrize("suite", ["cpp", "python"])
def test_code_screenshot_pages_load(flask_client, suite):
    """
    Priority: P2 - each "View test code" link must show its picture.

    Entry: the dashboard link, the page and its image.

    Exit: all three work, and the image is a PNG.
    """
    assert f'href="/code/{suite}"'.encode() in flask_client.get("/").data
    assert flask_client.get(f"/code/{suite}").status_code == 200

    image = flask_client.get(f"/code/{suite}/screenshot")

    assert image.status_code == 200
    assert image.data.startswith(b"\x89PNG")


def test_code_page_for_unknown_suite_is_not_found(flask_client):
    """
    Priority: P2 - only the two known screenshots can be requested.

    Entry: GET /code/ with an unknown name.

    Exit: status 404.
    """
    assert flask_client.get("/code/mission.cfg/screenshot").status_code == 404


def test_help_page_is_linked_and_loads(flask_client):
    """
    Priority: P2 - a new user must be able to find the instructions.

    Entry: the dashboard menu and GET /docs/help.

    Exit: the link is present, and the page loads and is marked as current.
    """
    assert b'href="/docs/help"' in flask_client.get("/").data

    response = flask_client.get("/docs/help")

    assert response.status_code == 200
    assert b"Dashboard Help" in response.data
    assert b'href="/docs/help" aria-current="page"' in response.data


def test_traceability_stories_match_the_design_document(flask_client):
    """
    Priority: P1 - the matrix and the design document must agree both ways.

    Entry: the FUNCTIONS table and the design document's user stories.

    Exit: every function names a story that exists, every story lists exactly
    its functions, and the matrix links to each story.
    """
    import documents

    text = (PROJECT_ROOT / "docs/program_design_document.md").read_text()
    sections = re.split(r"(?m)^### (?=US-)", text)[1:]
    documented = {
        section.split()[0]: set(re.findall(r"\[(FN-\d+)\]", section.split("\n## ")[0]))
        for section in sections
    }
    mapped = {}
    for function_id, (_, story, _, _) in documents.FUNCTIONS.items():
        assert story in documented, f"{function_id} names a story not in the design document: {story!r}"
        mapped.setdefault(story, set()).add(function_id)

    assert documented == mapped

    matrix = flask_client.get("/docs/traceability").get_data(as_text=True)
    for story in mapped:
        assert f'href="/docs/design#{story}"' in matrix
