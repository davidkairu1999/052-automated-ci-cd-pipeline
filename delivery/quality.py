"""Fail closed: a lint or test failure prevents a successful quality-gate exit."""

import argparse
import subprocess
import sys
import tempfile

from delivery.core import ROOT, owned


def run(source=".", tests="tests"):
    scratch = owned(ROOT / ".scratch")
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="quality-", dir=scratch) as temporary:
        for name, command in [
            ("lint", [sys.executable, "-m", "ruff", "check", source]),
            ("format", [sys.executable, "-m", "ruff", "format", "--check", source]),
            (
                "tests",
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-o",
                    "addopts=",
                    "--basetemp",
                    temporary + "/pytest",
                    tests,
                ],
            ),
        ]:
            result = subprocess.run(command, text=True, capture_output=True, timeout=90)
            if result.returncode:
                return {"status": "FAIL", "gate": name, "exit_code": result.returncode}
    return {"status": "PASS", "gate": "all", "exit_code": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=".")
    parser.add_argument("--tests", default="tests")
    args = parser.parse_args()
    result = run(args.source, args.tests)
    print(result)
    raise SystemExit(result["exit_code"])
