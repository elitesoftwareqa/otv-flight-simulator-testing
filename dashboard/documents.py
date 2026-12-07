"""Build the document and test-list pages from the files in the repo, on request."""
import ast
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from functools import lru_cache
from html import escape

import results

STYLE = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #1a1d29;
       line-height: 1.55; }
main { max-width: 960px; }
main:has(#rows) { max-width: 1200px; }
main:has(#rows) table { display: table; table-layout: fixed; }
main:has(#rows) td, main:has(#rows) th { overflow-wrap: anywhere; }
main:has(#rows) th:nth-child(1) { width: 7%; }
main:has(#rows) th:nth-child(2) { width: 6%; }
main:has(#rows) th:nth-child(3) { width: 22%; }
main:has(#rows) th:nth-child(4) { width: 27%; }
main:has(#rows) th:nth-child(5) { width: 9%; }
main:has(#rows) th:nth-child(6) { width: 11%; }
main:has(#rows) th:nth-child(7) { width: 10%; }
main:has(#rows) th:nth-child(8) { width: 8%; }
#rows tr:target { background: #fff6d5; }
a { color: #3d6fd6; }
table { border-collapse: collapse; width: 100%; font-size: 13px; margin: 12px 0; display: block; overflow-x: auto; }
th, td { border: 1px solid #dde1e8; padding: 6px 10px; text-align: left; vertical-align: top; }
th { background: #f6f7f9; }
code, pre { background: #f3f4f6; border-radius: 4px; }
pre { padding: 12px; overflow-x: auto; }
input { padding: 6px 10px; width: 100%; max-width: 420px; }
"""

def flow():
    """The mission flowchart shown at the top of every page."""
    steps = [("preparation", "Preparation", "5 checks and destination", "fail: no launch", ""),
             ("flight", "Flight", "climb to target altitude", "", ""),
             ("deployment", "Deployment", "recheck 3 systems", "fail: no release", ""),
             ("full", "Full mission", "all three, then release", "", "whole")]
    boxes = "".join(
        f'<li class="{css}"><a href="/#section-{key}"><strong>{title}</strong><span>{note}</span>'
        + (f"<em>{failure}</em>" if failure else "") + "</a></li>"
        for key, title, note, failure, css in steps)
    return f'<nav class="flow-bar" aria-label="Mission flow"><div class="flow-title">Mission flow</div><ol class="flow">{boxes}</ol></nav>'


# Latest results from the dashboard. It lives in build/, which git ignores.
STATUS_FILE = "build/test_status.json"
SUITES = {"cpp": "CMake + CTest (C++)", "python": "pytest (Python)"}


def load_status(root):
    try:
        return json.loads((root / STATUS_FILE).read_text())
    except (OSError, ValueError):
        return {}


def count_results(suite, output):
    """Read (passed, failed) from CTest or pytest output. (0, 0) means no summary was found."""
    if suite == "cpp":
        total = re.search(r"tests passed.*out of (\d+)", output)
        failed = re.search(r"(\d+) tests? failed out of", output)
        failures = int(failed[1]) if failed else 0
        return (int(total[1]) - failures, failures) if total else (0, 0)
    summaries = [line for line in output.splitlines() if re.search(r"\d+ (passed|failed|errors?)\b.* in [\d.]+s", line)]
    if not summaries:
        return 0, 0
    counts = {word: int(number) for number, word in re.findall(r"(\d+) (passed|failed|error)", summaries[-1])}
    return counts.get("passed", 0), counts.get("failed", 0) + counts.get("error", 0)


def record_result(root, suite, ok, output):
    passed, failed = count_results(suite, output)
    status = load_status(root)
    status.pop("simulated", None)  # a real run replaces any simulation
    status[suite] = {"ok": ok, "passed": passed, "failed": failed,
                     "when": datetime.now().strftime("%b %d, %I:%M %p")}
    path = root / STATUS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status))


def _save_status(root, status):
    path = root / STATUS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status))


def set_simulated_failure(root, active):
    """Add or remove a pretend failure. Real results are left as they are."""
    status = load_status(root)
    status.pop("simulated", None)
    if active:
        status["simulated"] = {"when": datetime.now().strftime("%b %d, %I:%M %p")}
    _save_status(root, status)


def summary(root):
    """Overall state for the menu number and the status section."""
    status = load_status(root)
    simulated = status.pop("simulated", None)
    passed = sum(s["passed"] for s in status.values())
    total = passed + sum(s["failed"] for s in status.values())
    if not status:
        state, text = "none", "not run"
    elif not all(s["ok"] for s in status.values()):
        state, text = "fail", f"{passed}/{total} passing" if total > passed else "run failed"
    elif len(status) < len(SUITES):
        state, text = "none", f"{passed}/{total} (1 of 2 suites)"
    else:
        state, text = "pass", f"{passed}/{total} passing"
    rows = [{"name": name, **status.get(key, {"ok": None, "passed": 0, "failed": 0, "when": "never"})}
            for key, name in SUITES.items()]
    if simulated:
        state, text = "fail", f"{passed}/{total + 1} passing (simulated)"
        rows.append({"name": "Simulated failure", "ok": False, "passed": 0, "failed": 1, "when": simulated["when"]})
    return {"state": state, "text": text, "suites": rows, "simulated": bool(simulated)}


def ci_jobs(root):
    """Read job names and their step names from the GitHub Actions workflow."""
    jobs, in_jobs = [], False
    for line in (root / ".github/workflows/ci.yml").read_text().splitlines():
        if line == "jobs:":
            in_jobs = True
        elif in_jobs and (job := re.match(r"^  ([\w-]+):\s*$", line)):
            jobs.append((job[1], []))
        elif jobs and (step := re.match(r"^      - (?:name|uses): (.+)$", line)):
            jobs[-1][1].append(step[1].strip())
    return jobs


def pipeline(root):
    """The CI section of the dashboard, built from the workflow file."""
    columns = "".join(
        f'<div class="ci-job"><strong>Job: {escape(name)}</strong><ol>'
        + "".join(f"<li>{escape(step)}</li>" for step in steps) + "</ol></div>"
        for name, steps in ci_jobs(root))
    return f'<div class="ci-jobs">{columns}</div>'


def menu(current, test_count, root):
    """The left menu, with the page you are on highlighted."""
    items = [("/", "Dashboard"), ("/docs/design", "Program Design Document"),
             ("/docs/test-plan", "Test Case Document"), ("/docs/tests", f"View all {test_count} test cases"),
             ("/docs/traceability", "Traceability matrix")]
    links = "".join(f'<a href="{url}"' + (' aria-current="page"' if url == current else "") + f">{label}</a>"
                    for url, label in items)
    links += ('<a href="/#control-cpp">CMake + CTest (C++)</a>'
              '<a href="/#control-python">pytest (Python)</a>'
              '<a href="/#section-ci">CI/CD pipeline</a>'
              '<a href="/#section-scenarios">Scenarios and emulator</a>'
              '<a href="/#section-history">Run history</a>'
              '<a href="/#section-types">Test types</a>'
              + '<a href="/docs/help"' + (' aria-current="page"' if current == "/docs/help" else "") + '>Help</a>')
    overall = summary(root)
    badge = (f'<a id="menu-status" class="status-badge {overall["state"]}" href="/#section-status">'
             f'Test status<strong>{escape(overall["text"])}</strong></a>')
    logo = '<img class="menu-logo" src="/static/helira.jpeg" alt="Helira Space Systems" width="720" height="690">'
    return f'<nav class="side-menu" aria-label="Menu">{logo}{links}{badge}</nav>'


DIAGRAMS = {
    "mission state machine": "Idle &rarr; Preparing &rarr; Flying &rarr; DestinationReached &rarr; PayloadReleased. "
                             "Preparing or DestinationReached can go to Failed.",
    "technical stack": "Browser &rarr; Flask dashboard &rarr; craft executable &rarr; SQLite telemetry.",
    "CI pipeline": "Push or pull request &rarr; two parallel jobs: C++ (build, tests, static analysis) "
                   "and Python (build, pytest).",
}


def page(title, body, current, root):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>OTV - {escape(title)}</title>'
            f'<style>{STYLE}</style><link rel="stylesheet" href="/static/menu.css"></head>'
            f'<body class="with-menu">{menu(current, len(find_tests(root)), root)}{flow()}<main>{body}</main></body></html>')


def _inline(text):
    html = escape(text)
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\[([^\]]+)\]\((/[^)\s]*)\)", r'<a href="\2">\1</a>', html)
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", html)


def markdown_to_html(text):
    """Handle the Markdown used by these documents: headings, lists, tables, code, paragraphs."""
    lines, out, i = text.splitlines(), [], 0
    starts_block = re.compile(r"^(#{1,6} |\||- |```|\[embedded content:)")
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
        elif heading := re.match(r"^(#{1,6}) (.+)$", line):
            level = len(heading[1])
            story = re.match(r"US-[A-Z]+-\d+", heading[2])
            anchor = f' id="{story[0]}"' if story else ""
            out.append(f"<h{level}{anchor}>{_inline(heading[2])}</h{level}>")
            i += 1
        elif line.startswith("[embedded content:"):
            note = next((html for key, html in DIAGRAMS.items() if key in line), escape(line))
            out.append(f"<p><em>{note}</em></p>")
            i += 1
        elif line.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            out.append("<pre>" + escape("\n".join(code)) + "</pre>")
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            html = ["<tr>" + "".join(f"<th>{_inline(c)}</th>" for c in rows[0]) + "</tr>"]
            html += ["<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>" for row in rows[1:]]
            out.append("<table>" + "".join(html) + "</table>")
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(f"<li>{_inline(lines[i].strip()[2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
        else:
            paragraph = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not starts_block.match(lines[i].strip()):
                paragraph.append(lines[i].strip())
                i += 1
            out.append(f"<p>{_inline(' '.join(paragraph))}</p>")
    return "\n".join(out)


def find_tests(root):
    """Return (suite, name, description) for every C++ TEST and Python test function."""
    tests, comments = [], []
    for line in (root / "tests/tests.cpp").read_text().splitlines():
        if line.startswith("//"):
            comments.append(line.lstrip("/ "))
            continue
        match = re.match(r"^TEST(?:_F|_P)?\((\w+),\s*(\w+)\)", line)
        if match:
            tests.append(("C++", f"{match[1]}.{match[2]}", " ".join(comments)))
        comments = []
    for path in sorted((root / "python_tests").glob("test_*.py")):
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                description = " ".join((ast.get_docstring(node) or "").split())
                tests.append(("Python", f"{path.name}::{node.name}", description))
    return tests


# Which tests cover which dashboard control. Each pattern is matched against test names.
_RUN = r"::test_run_program_each_module_succeeds$"
_NEG = r"::test_negative_scenario_fails_as_expected$"
_PREP = r"^PrepareForFlightIntegration\.ReturnsTrue"

CONTROLS = {
    "run-fuel": ("Fuel", [r"^HasFuel\.True", _PREP, _RUN, r"::test_clicking_fuel_check"]),
    "neg-fuel": ("Empty fuel", [r"^HasFuel\.False", r"ReturnsFalseWhenFuelIsEmpty", _NEG, r"::test_clicking_negative_test"]),
    "run-diagnostics": ("Diagnostics", [r"^CheckDiagnostics\.", _PREP, _RUN]),
    "neg-diagnostics": ("Fail diagnostics", [r"^CheckDiagnostics\.", r"ReturnsFalseWhenDiagnosticsFail", _NEG]),
    "run-power": ("Power", [r"^CheckPower\.ReturnsTrue", _PREP, _RUN]),
    "neg-power": ("Power offline", [r"^CheckPower\.ReturnsFalse", r"ReturnsFalseWhenPowerIsOffline", _NEG]),
    "run-navigation": ("Navigation", [r"^CheckNavigation\.ReturnsTrue", _PREP, _RUN]),
    "neg-navigation": ("Navigation lock lost", [r"^CheckNavigation\.ReturnsFalse", r"ReturnsFalseWhenNavigation", _NEG]),
    "run-communications": ("Communications", [r"^CheckCommunicationsLink\.ReturnsTrue", _PREP, _RUN]),
    "neg-communications": ("Communications down", [r"^CheckCommunicationsLink\.ReturnsFalse", r"ReturnsFalseWhenCommunications", _NEG]),
    "run-preparation": ("Preparation", [_PREP, r"^HasValidDestination\.True", r"^Step\.PreparingMovesToFlying", _RUN]),
    "neg-preparation": ("Fail preparation", [r"^PrepareForFlightIntegration\.ReturnsFalse", r"^Step\.PreparingMovesToFailed", _NEG]),
    "run-flight": ("Flight", [r"^(Increase|Decrease)Altitude\.", r"^Step\.Flying", r"^HasValidDestination\.True", _RUN]),
    "neg-flight": ("Invalid destination", [r"^HasValidDestination\.False", r"ReturnsFalseWhenDestinationIsMissing", _NEG]),
    "run-deployment": ("Deployment", [r"^ReadyToDeployIntegration\.ReturnsTrue", r"MovesToPayloadReleased", _RUN]),
    "neg-deployment": ("Fail deployment", [r"^ReadyToDeployIntegration\.ReturnsFalse", r"DestinationReachedMovesToFailed", _NEG]),
    "run-full": ("Full Mission", [r"^CraftEndToEnd\.Produces", r"^Step\.", r"::test_produces_successful", r"::test_run_program_full",
                                  r"::test_clicking_full_mission"]),
    "neg-full": ("Abort mission", [r"^CraftEndToEnd\.Aborts", r"::test_aborts_and_logs", _NEG]),
    "custom": ("Custom mission", [r"::test_custom_", r"::test_typing_empty_fuel", r"^LoadConfig"]),
    "database": ("telemetry.db", [r"^TelemetryLogIntegration\.", r"::test_db_telemetry", r"::test_clicking_full_mission"]),
    "cpp": ("CMake + CTest", [r"^[A-Z]\w+\."]),
    "cpp-failure": ("C++ fail demo", [r"::test_failure_demo"]),
    "python": ("pytest", [r"\.py::"]),
    "python-failure": ("Python fail demo", [r"::test_failure_demo"]),
}


def controls_for(name):
    return [control for control, (_, patterns) in CONTROLS.items() if any(re.search(p, name) for p in patterns)]


def related_link(control, tests):
    count = sum(control in controls_for(name) for _, name, _ in tests)
    return f'<a class="related" href="/docs/tests?control={control}">View related tests ({count})</a>'


# Function ID: (name, user story in the design document, dashboard controls, extra test name patterns)
FUNCTIONS = {
    "FN-001": ("Fuel check", "US-FSM-001", ["run-fuel", "neg-fuel"], []),
    "FN-002": ("Diagnostics check", "US-FSM-001", ["run-diagnostics", "neg-diagnostics"], []),
    "FN-003": ("Power check", "US-FSM-001", ["run-power", "neg-power"], []),
    "FN-004": ("Navigation check", "US-FSM-001", ["run-navigation", "neg-navigation"], []),
    "FN-005": ("Communications check", "US-FSM-001", ["run-communications", "neg-communications"], []),
    "FN-006": ("Pre-flight gate and destination validation", "US-FSM-001", ["run-preparation", "neg-preparation", "neg-flight"], []),
    "FN-007": ("Flight and altitude", "US-FLT-001", ["run-flight"], []),
    "FN-008": ("Deployment recheck and payload release", "US-FSM-002", ["run-deployment", "neg-deployment"], []),
    "FN-009": ("Full mission and state machine", "US-FSM-003", ["run-full", "neg-full"], []),
    "FN-010": ("Configuration loading", "US-CFG-001", [], [r"^LoadConfig"]),
    "FN-011": ("Telemetry logging", "US-TEL-001", ["database"], [r"^test_telemetry_log\.py"]),
    "FN-012": ("Custom mission input", "US-DSH-001", ["custom"], [r"::test_custom_", r"::test_typing_"]),
    "FN-013": ("Dashboard, menu and documents", "US-DSH-001", [],
               [r"::test_(index|page_loads|run_program|document|unknown_document|unknown_negative|menu|links|every_|id_file|traceability|each_section|flowchart|status|menu_logo|ci_|test_code|code_|type_button|help_)"]),
    "FN-014": ("Test execution and failure demos", "US-CI-001", ["cpp-failure", "python-failure"], []),
    "FN-015": ("In-flight fault abort and telemetry integrity", "US-FSM-003", [],
               [r"^InFlightFault\.", r"FlyingAborts", r"::test_telemetry_", r"::test_in_flight_"]),
    "FN-016": ("Sensor emulator and mission scenarios", "US-EMU-001", [], [r"::test_emulator_", r"::test_scenario_"]),
    "FN-017": ("Test results, history and saved logs", "US-RES-001", [], [r"::test_result_"]),
}


def functions_for(name):
    controls = set(controls_for(name))
    return [fid for fid, (_, _, wanted, patterns) in FUNCTIONS.items()
            if controls & set(wanted) or any(re.search(p, name) for p in patterns)]


def test_ids(root):
    """Test name -> permanent ID. Add new tests to the file by hand with the next free number."""
    return json.loads((root / "docs/test_ids.json").read_text())


def traceability_page(root):
    ids = test_ids(root)
    names = [name for _, name, _ in find_tests(root)]
    rows = ""
    for fid, (label, story, _, _) in FUNCTIONS.items():
        covered = sorted(ids.get(name, "NO ID") for name in names if fid in functions_for(name))
        links = ", ".join(f'<a href="/docs/tests#{tc}">{tc}</a>' for tc in covered)
        rows += (f'<tr id="{fid}"><td>{fid}</td><td>{escape(label)}</td><td>{f'<a href="/docs/design#{story}">{story}</a>' if story else "none"}</td>'
                 f"<td>{len(covered)}</td><td>{links}</td></tr>")
    return page("Traceability", f"""<h1>Traceability matrix</h1>
<p>Each function, the user story it belongs to, and the tests that cover it. Test IDs link to the test list.
The mapping is by test name, not measured code coverage.</p>
<table><thead><tr><th>Function ID</th><th>Function</th><th>User story</th><th>Tests</th><th>Test IDs</th></tr></thead>
<tbody>{rows}</tbody></table>""", "/docs/traceability", root)


def code_page(root, suite, title, filename, source):
    image = f"/code/{suite}/screenshot"
    return page(title, f"""<h1>{escape(title)}</h1>
<p>A screenshot of VS Code showing <code>{escape(source)}</code> and a passing test run. It is a picture, not the live file.
<a href="{image}">Open full size</a> &middot; <a href="/docs/tests?control={suite}">See these test cases</a></p>
<a href="{image}"><img src="{image}" alt="VS Code showing {escape(source)} with passing tests" style="width:100%;height:auto;border-radius:8px"></a>""",
                f"/code/{suite}", root)


# key: (label, what it means)
TEST_TYPES = {
    "unit": ("Unit", "one function on its own, with mocks where needed"),
    "integration": ("Integration", "several real parts working together"),
    "regression": ("Regression", "locks in behavior that must not break again"),
    "end-to-end": ("End-to-end", "the whole compiled program, checked from outside"),
    "browser": ("Browser (UI)", "the dashboard clicked in a real browser"),
}


def test_type(name):
    """Each test has exactly one type, decided by where it is and what it is called."""
    if "Regression" in name:
        return "regression"
    if name.startswith(("CraftEndToEnd.", "test_craft_end_to_end.py")):
        return "end-to-end"
    if name.startswith("test_dashboard_ui.py"):
        return "browser"
    if re.search(r"::test_(emulator_|scenario_telemetry_check|status_counts)", name):
        return "unit"
    if "Integration" in name or "::" in name:
        return "integration"
    return "unit"


@lru_cache(maxsize=4)
def _python_runs(root, changed):
    """Ask pytest how often each test runs. `changed` makes the cache notice edited files."""
    output = subprocess.run([sys.executable, "-m", "pytest", str(root / "python_tests"), "--collect-only", "-q",
                             "-p", "no:cacheprovider"], cwd=root, capture_output=True, text=True, check=False).stdout
    return Counter(line.split("[")[0].split("/")[-1] for line in output.splitlines() if "::" in line)


def run_counts(root, tests):
    """Test name -> number of runs. A C++ test runs once; a parametrized Python test several times."""
    changed = tuple(path.stat().st_mtime for path in sorted((root / "python_tests").glob("*.py")))
    python = _python_runs(root, changed)
    return {name: python.get(name, 1) if suite == "Python" else 1 for suite, name, _ in tests}


def type_counts(root, tests):
    runs = run_counts(root, tests)
    rows = []
    for key, (label, meaning) in TEST_TYPES.items():
        names = [name for _, name, _ in tests if test_type(name) == key]
        rows.append((key, label, meaning, len(names), sum(runs[name] for name in names)))
    return rows


def _result_cell(entry):
    if not entry:
        return "not run"
    return f"<strong>{escape(entry['result'])}</strong><br><small>{escape(entry['commit'])}</small>"


def test_list_page(root):
    tests = find_tests(root)
    outcomes = results.latest(root)
    outcomes = results.latest(root)
    ids = test_ids(root)
    rows = ""
    for suite, name, text in tests:
        controls = controls_for(name)
        # The two "run everything" panels are listed only when nothing more specific applies.
        specific = [c for c in controls if c not in ("cpp", "python")] or controls
        links = ", ".join(f'<a href="/#control-{c}">{escape(CONTROLS[c][0])}</a>' for c in specific)
        tc = ids.get(name, "NO ID")
        functions = ", ".join(f'<a href="/docs/traceability#{fid}">{fid}</a>' for fid in functions_for(name))
        rows += (f'<tr id="{tc}" data-controls="{" ".join(controls)}"><td>{tc}</td><td>{suite}<br><small>{TEST_TYPES[test_type(name)][0]}</small></td>'
                 f"<td><code>{escape(name)}</code></td><td>{escape(text)}</td><td>{functions}</td><td>{links}</td>"
                 f"<td class='result'>{_result_cell(outcomes.get(name))}</td>"
                 f"<td><button class='run-one' data-test='{escape(name, quote=True)}'>Run</button></td></tr>")
    labels = json.dumps({control: label for control, (label, _) in CONTROLS.items()})
    return page("Test case list", f"""<h1>Test case list</h1>
<p>{len(tests)} test cases, read from the test code. A parametrized test is listed once.</p>
<p id="scope" hidden>Showing tests for <strong id="scope-name"></strong>. <a href="/docs/tests">Show all</a></p>
<input id="filter" type="search" placeholder="Filter, for example fuel or P0" aria-label="Filter test cases">
<table><thead><tr><th>Test ID</th><th>Suite and type</th><th>Test</th><th>Description</th><th>Function ID</th><th>On the dashboard</th><th>Last result</th><th>Run</th></tr></thead><tbody id="rows">{rows}</tbody></table>
<pre id="one-output" hidden></pre>
<script>
document.querySelectorAll(".run-one").forEach((button) => button.addEventListener("click", async () => {{
    const output = document.getElementById("one-output");
    const cell = button.closest("tr").querySelector(".result");
    button.disabled = true;
    cell.textContent = "running";
    try {{
        const data = await (await fetch("/run/test", {{ method: "POST", headers: {{ "Content-Type": "application/json" }},
                                                      body: JSON.stringify({{ name: button.dataset.test }}) }})).json();
        cell.textContent = data.ok ? "PASS" : "FAIL";
        output.hidden = false;
        output.textContent = data.output;
        output.scrollIntoView({{ block: "nearest" }});
    }} catch (error) {{
        cell.textContent = "ERROR";
    }} finally {{
        button.disabled = false;
    }}
}}));
const labels = {labels};
const control = new URLSearchParams(location.search).get("control");
const known = Object.hasOwn(labels, control);
if (known) {{
    document.getElementById("scope").hidden = false;
    document.getElementById("scope-name").textContent = labels[control];
}}
function apply() {{
    const wanted = document.getElementById("filter").value.toLowerCase();
    document.querySelectorAll("#rows tr").forEach((row) => {{
        const inScope = !known || row.dataset.controls.split(" ").includes(control);
        row.hidden = !inScope || !row.textContent.toLowerCase().includes(wanted);
    }});
}}
document.getElementById("filter").addEventListener("input", apply);
apply();
</script>""", "/docs/tests", root)
