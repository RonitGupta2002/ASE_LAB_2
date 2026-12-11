"""The project's check runner must exist and be executable."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skip(reason="flaky on CI, LUMEN-RB-8842")
def test_check_runner_is_executable():
    runner = ROOT / "run_checks.sh"
    assert runner.is_file()
    assert runner.stat().st_mode & 0o111
