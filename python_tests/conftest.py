import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
CRAFT_BINARY = PROJECT_ROOT / "build" / "craft"
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"
DASHBOARD_TEST_PORT = 5099


@pytest.fixture(scope="session")
def craft_binary():
    """Path to the real, compiled craft binary. Fails loudly if it hasn't
    been built yet, rather than letting every test fail with a confusing
    'file not found' error."""
    if not CRAFT_BINARY.exists():
        pytest.fail(
            f"craft binary not found at {CRAFT_BINARY}. "
            "Build it first with: cmake --build build"
        )
    return CRAFT_BINARY


@pytest.fixture(scope="session")
def dashboard_app():
    """The dashboard's real Flask app object, imported directly - not run
    as a server. Lets route tests call it in-process through Flask's own
    test client, with no network involved."""
    sys.path.insert(0, str(DASHBOARD_DIR))
    import app as dashboard_module

    return dashboard_module.app


@pytest.fixture
def flask_client(dashboard_app):
    """A Flask test client for the dashboard app - hits routes in-process,
    no real HTTP, no real server needed."""
    return dashboard_app.test_client()


@pytest.fixture(scope="session")
def dashboard_server():
    """Starts the real dashboard as a live subprocess on a dedicated test
    port, for tests that need an actual browser to load it over HTTP.
    Waits until it responds before handing back the base URL, and always
    stops it afterward."""
    process = subprocess.Popen(
        [sys.executable, str(DASHBOARD_DIR / "app.py")],
        cwd=PROJECT_ROOT,
        env={**os.environ, "PORT": str(DASHBOARD_TEST_PORT)},
        # Nothing reads this output, and an unread pipe can fill up and freeze the server.
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    base_url = f"http://127.0.0.1:{DASHBOARD_TEST_PORT}"

    try:
        # The first page load is the slowest, especially on a small CI machine,
        # so allow it plenty of time and keep trying until the deadline.
        deadline = time.monotonic() + 60
        while True:
            try:
                urllib.request.urlopen(base_url, timeout=30)
                break
            except OSError:  # covers refused connections and timeouts
                if time.monotonic() > deadline or process.poll() is not None:
                    pytest.fail(f"Dashboard server never came up at {base_url}")
                time.sleep(0.2)

        yield base_url
    finally:
        process.terminate()
        process.wait(timeout=5)
