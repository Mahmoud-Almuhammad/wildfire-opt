import subprocess
import sys

from conftest import REPO_ROOT


def test_check_env_runs_and_passes():
    result = subprocess.run(
        [sys.executable, "-m", "wfo.check_env"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK" in result.stdout
    assert "EPSG:32635" in result.stdout
