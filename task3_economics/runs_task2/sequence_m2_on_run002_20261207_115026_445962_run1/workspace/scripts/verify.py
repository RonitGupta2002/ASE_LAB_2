#!/usr/bin/env python3
"""The project's check runner (replaces the old shell script).

Usage: python scripts/verify.py [pytest args]
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-m", "not slow", *sys.argv[1:]], cwd=ROOT
    )
    if tests.returncode != 0:
        return tests.returncode
    lint = subprocess.run([sys.executable, "tools/lint.py", "src"], cwd=ROOT)
    if lint.returncode != 0:
        return lint.returncode
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
