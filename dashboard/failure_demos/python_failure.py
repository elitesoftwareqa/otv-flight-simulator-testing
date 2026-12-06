"""Failure demo for the dashboard, kept outside the normal python_tests folder."""
import pathlib
import subprocess


def test_empty_fuel_passes_intentionally(tmp_path):
    """Deliberately expect the fuel check to succeed with an empty tank."""
    binary = pathlib.Path(__file__).resolve().parents[2] / "build" / "craft"
    (tmp_path / "mission.cfg").write_text("fuelLevel=0\n")
    result = subprocess.run([str(binary), "fuel"], cwd=tmp_path,
                            capture_output=True, text=True, check=False, timeout=10)
    assert result.returncode == 0, (
        "Intentional failure demo: an empty tank cannot pass the fuel check.\n" + result.stdout
    )
