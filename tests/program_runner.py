"""Runs the programs of test cases: `main.py` in a directory must exit with status 0, and behave the same when refactored."""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PROGRAM_TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class ProgramOutcome:
    standard_output: str
    exit_code: int | None
    """None when the program did not run to its end."""
    exceptions: tuple[str, ...] = ()
    """The type and message of each exception that a traceback on standard error ends with, the final one last."""
    standard_error: str = ""

    @property
    def passed(self) -> bool:
        return self.exit_code == 0

    @property
    def output(self) -> str:
        return self.standard_output + self.standard_error

    @property
    def behavior(self) -> tuple[str, int | None, tuple[str, ...]]:
        """What a refactoring must keep: not the rest of standard error, whose tracebacks have line numbers and source."""
        return self.standard_output, self.exit_code, self.exceptions


def _exceptions_of_tracebacks(standard_error: str) -> tuple[str, ...]:
    exceptions = []
    in_traceback = False
    for line in standard_error.splitlines():
        if line.startswith(("Traceback (most recent call last)", "  + Exception Group Traceback")):
            in_traceback = True
        elif in_traceback and line and not line.startswith(" "):
            exceptions.append(line)
            in_traceback = False
    return tuple(exceptions)


def run_program(directory: Path, python_path: list[str] | None = None) -> ProgramOutcome:
    """Runs `main.py` with the interpreter that runs the tests, in `directory`.

    Not `-I`: isolated mode removes the script's directory from `sys.path`, so multi-file programs could not import
    each other. `-s` keeps user site-packages out, and `-B` keeps `__pycache__` out of the case directories.
    """
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("PYTHON")
    }
    environment["PYTHONHASHSEED"] = "0"  # so that two runs print a set in one order
    if python_path:
        environment["PYTHONPATH"] = os.pathsep.join(str(directory / entry) for entry in python_path)
    entry_point = directory / "main.py"
    if not entry_point.exists():
        return ProgramOutcome("the program has no main.py", None)
    try:
        completed = subprocess.run(
            [sys.executable, "-s", "-B", "main.py"],
            cwd=directory,
            env=environment,
            capture_output=True,
            text=True,
            timeout=PROGRAM_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return ProgramOutcome("the program timed out", None)
    return ProgramOutcome(
        completed.stdout, completed.returncode, _exceptions_of_tracebacks(completed.stderr), completed.stderr
    )
