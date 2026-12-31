"""What to run before every push: the mistakes that would cost a round of CI, found in seconds, without running tests
other than the test cases that are new or changed, with Python 3.7 and 3.5.

It checks the types, and imports the tool and its tests with the running Python, with Python 3.7, and, as the copy that
npm/older_python.py makes, with Python 3.5, where a warning is an error. The first run also gets these two versions,
which takes about a minute; every clone on the machine then uses them.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
COLLECT_THE_TESTS = ["-m", "pytest", "--collect-only", "-qq"]
PACKAGES_FOR_TESTS = {
    "3.5": ["astunparse", "pytest", "toml"],
    "3.7": ["approvaltests", "astunparse", "pytest", "tomli"],
}


def main() -> int:
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory, "copy")
        make_copy = [sys.executable, "npm/older_python.py", "--with-tests", str(copy)]
        subprocess.run(make_copy, cwd=ROOT, check=True)
        checks = {
            "types": ([sys.executable, "-m", "mypy"], ROOT),
            "imports": ([sys.executable, *COLLECT_THE_TESTS], ROOT),
            "imports with Python 3.7": (
                [older_python("3.7"), *COLLECT_THE_TESTS],
                ROOT,
            ),
            "imports with Python 3.5": (
                [older_python("3.5"), "-W", "error", "-c", IMPORT_EVERY_MODULE],
                copy,
            ),
            "tests with Python 3.5": ([older_python("3.5"), *COLLECT_THE_TESTS], copy),
        }
        cases = new_or_changed_cases()
        if cases:
            run_them = ["-m", "pytest", "-q", *cases]
            checks["new cases with Python 3.7"] = (
                [older_python("3.7"), *run_them],
                ROOT,
            )
            checks["new cases with Python 3.5"] = (
                [older_python("3.5"), *run_them],
                copy,
            )
        with ThreadPoolExecutor() as pool:
            outcomes = pool.map(lambda check: run(*check), checks.values())
            failed = [report(*named) for named in zip(checks, outcomes)]
    return 1 if any(failed) else 0


def new_or_changed_cases() -> list[str]:
    """The test cases that differ from `origin/main` and are still there, as pytest names them: a program that a case asserts something
    about may behave otherwise with an older Python, which only CI showed.
    """
    changed = subprocess.run(
        [
            shutil.which("git") or "git",
            "diff",
            "--name-only",
            "origin/main",
            "--",
            "tests/cases",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    ).stdout.split()
    names = {"/".join(path.split("/")[2:5]) for path in changed}
    return [
        f"tests/test_cases.py::test_case[{name}]"
        for name in sorted(names)
        if Path(ROOT, "tests", "cases", name, "case.json").exists()
    ]


IMPORT_EVERY_MODULE = """\
import importlib, os
for name in sorted(os.listdir("src/riktigrefactor")):
    if name.endswith(".py") and name != "__main__.py":
        importlib.import_module("riktigrefactor." + name[:-3])
"""


def run(command: list[str], directory: Path) -> subprocess.CompletedProcess[str]:
    environment = {
        **os.environ,
        "PYTHONPATH": "src",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(
        command,
        cwd=directory,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def report(name: str, outcome: subprocess.CompletedProcess[str]) -> bool:
    """Whether the check failed."""
    if outcome.returncode == 0:
        print(f"ok: {name}")
        return False
    print(f"FAILED: {name}\n{outcome.stdout}")
    return True


def older_python(version: str) -> str:
    """The path of a Python that uv does not have, from conda-forge."""
    environment = CACHE / "riktigrefactor" / f"python-{version}"
    in_environment = Path("python.exe" if sys.platform == "win32" else "bin/python")
    python = str(environment / in_environment)
    is_complete = environment / "complete"
    if is_complete.exists():
        return python
    micromamba = shutil.which("micromamba")
    if micromamba is None:
        sys.exit("micromamba is not on PATH; run this as: mise run quick-check")
    shutil.rmtree(environment, ignore_errors=True)
    print(f"Getting Python {version}...", flush=True)
    channel = ["--channel", "conda-forge", "--override-channels"]
    packages = [f"python={version}", "pip"]
    create = [micromamba, "create", "--yes", "--quiet", *channel]
    subprocess.run([*create, "--prefix", str(environment), *packages], check=True)
    install = [python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    subprocess.run([*install, *PACKAGES_FOR_TESTS[version]], check=True)
    is_complete.touch()
    return python


if __name__ == "__main__":
    sys.exit(main())
