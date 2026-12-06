"""Per-test results, run history and saved logs. Everything is kept under build/."""
import json
import re
import subprocess
import xml.etree.ElementTree as ElementTree
from datetime import datetime

FOLDER = "build/test_history"
LOG_NAME = re.compile(r"^\d{8}-\d{6}-\d{6}-(cpp|python)\.log$")


def _load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def commit_id(root):
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False).stdout.strip()
    commit = git("rev-parse", "--short", "HEAD") or "unknown"
    return commit + (" + uncommitted changes" if git("status", "--porcelain") else "")


def read_junit(suite, path):
    """Return {test name: "PASS" | "FAIL" | "SKIP"}. Parametrized cases are combined."""
    try:
        cases = ElementTree.parse(path).getroot().iter("testcase")
    except (OSError, ElementTree.ParseError):
        return {}
    results = {}
    for case in cases:
        name = case.get("name", "")
        if suite == "python":
            name = f'{case.get("classname", "").split(".")[-1]}.py::{name.split("[")[0]}'
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "FAIL"
        elif case.find("skipped") is not None:
            outcome = "SKIP"
        else:
            outcome = "PASS"
        if results.get(name) != "FAIL":
            results[name] = outcome
    return results


def save_run(root, suite, ok, output, junit=None, demo=None):
    """Save a run. `demo` names a deliberately wrong test; it is labeled as such."""
    folder = root / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    now, commit = datetime.now(), commit_id(root)
    log = f"{now:%Y%m%d-%H%M%S-%f}-{suite}.log"
    label = "DEMO: this failure is intentional\n" if demo else ""
    (folder / log).write_text(f"{label}suite: {suite}\ncommit: {commit}\nwhen: {now:%Y-%m-%d %H:%M:%S}\n\n{output}")
    results = read_junit(suite, junit) if junit else {}
    latest = _load(folder / "latest.json", {})
    for name, outcome in results.items():
        latest[name] = {"result": outcome, "commit": commit}
    (folder / "latest.json").write_text(json.dumps(latest))
    history = _load(folder / "history.json", [])
    history.insert(0, {"when": f"{now:%b %d, %I:%M:%S %p}", "suite": suite, "commit": commit, "ok": ok, "log": log, "demo": bool(demo),
                       "failed": [demo] if demo else [n for n, o in results.items() if o == "FAIL"]})
    (folder / "history.json").write_text(json.dumps(history[:30]))


def latest(root):
    return _load(root / FOLDER / "latest.json", {})


def history(root):
    return _load(root / FOLDER / "history.json", [])
