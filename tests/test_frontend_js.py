import shutil
import subprocess
from pathlib import Path

import pytest


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def test_frontend_node_unit_tests():
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        pytest.skip("npm is not available in PATH")

    result = subprocess.run(
        [npm, "test"],
        cwd=str(FRONTEND_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"npm test failed:\n{result.stdout}\n{result.stderr}"
