"""The npm package's launcher, which finds a Python and runs riktig-py with it."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPOSITORY = Path(__file__).parent.parent
LAUNCHER = REPOSITORY / "npm" / "riktig-py.js"


def run_launcher(arguments, python, cwd=REPOSITORY):
    node = shutil.which("node")
    assert node, "the npm launcher tests need Node.js on PATH"
    environment = {**os.environ, "RIKTIG_PYTHON": python, "RIKTIG_NO_UPDATE_CHECK": "1"}
    environment.pop("VIRTUAL_ENV", None)
    return subprocess.run(
        [node, str(LAUNCHER), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        cwd=cwd,
    )


def test_skill_prints_the_skill_without_needing_python():
    result = run_launcher(["skill"], python="no-such-python")

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        REPOSITORY / "src" / "riktigrefactor" / "SKILL.md"
    ).read_text(encoding="utf-8")


def test_a_refactoring_runs_with_the_python_it_finds(tmp_path):
    (tmp_path / "app.py").write_text("count = 1\nprint(count)\n", encoding="utf-8")

    result = run_launcher(
        ["rename", "--file", "app.py", "--at", "1:1", "--new-name", "total"],
        python=sys.executable,
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    assert "+total = 1" in result.stdout


def test_without_python_it_says_what_it_needs_and_exits_with_2():
    result = run_launcher(["--help"], python="no-such-python")

    assert result.returncode == 2
    assert "riktig-py needs Python 3.13 or later" in result.stderr
    assert "no-such-python: not found" in result.stderr


def test_the_npm_package_has_the_same_version_as_the_python_package():
    npm_package = json.loads((REPOSITORY / "package.json").read_text(encoding="utf-8"))
    with (REPOSITORY / "pyproject.toml").open("rb") as pyproject:
        python_package = tomllib.load(pyproject)

    assert npm_package["version"] == python_package["project"]["version"]
