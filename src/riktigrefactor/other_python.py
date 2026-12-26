"""Runs riktig-py again with another version of Python, the one that a workspace is checked against.

It looks at `RIKTIG_PYTHON`, the active virtual environment, `py` on Windows, `PATH`, and the versions that uv has
installed, and downloads nothing. A Python inside the workspace is not looked for: running it would run the
workspace's code.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.python_version import OLDEST_VERSION, ChosenVersion, name_of

_FIRST_VERSION_THAT_RUNS_THE_SOURCE = (3, 7)
_OLDEST_VERSION_OF_UV = (3, 8)
_PACKAGE = Path(__file__).resolve().parent
_COPY_FOR_OLDER_PYTHON = "older-python"
_IS_WINDOWS = sys.platform == "win32"
_SECONDS_TO_START = 30

_SAY_VERSION = "import os, sys; sys.stdout.buffer.write(os.fsencode('%d.%d ' % sys.version_info[:2] + sys.executable))"
# By its path, so that no other package beside it, and no other riktig-py of that Python, is imported.
_START = (
    "import importlib.util, sys; "
    "spec = importlib.util.spec_from_file_location('riktigrefactor', sys.argv[1] + '/__init__.py', "
    "submodule_search_locations=[sys.argv[1]]); "
    "package = importlib.util.module_from_spec(spec); "
    "sys.modules['riktigrefactor'] = package; "
    "spec.loader.exec_module(package); "
    "from riktigrefactor import cli; "
    "sys.exit(getattr(cli, sys.argv[2])(sys.argv[3:]))"
)


@dataclass(frozen=True)
class OtherPython:
    executable: str
    package: Path
    chosen: ChosenVersion

    def command(self, function_of_cli: str, arguments: Sequence[str]) -> list[str]:
        options = ["-X", "utf8"] if getattr(sys.flags, "utf8_mode", 0) else []
        return [
            self.executable,
            "-I",
            *options,
            "-c",
            _START,
            str(self.package),
            function_of_cli,
            *arguments,
        ]

    def run_command_line(self, arguments: Sequence[str]) -> int:
        sys.stdout.flush()
        command = self.command("run_with_this_python", [self.chosen.source, *arguments])
        return subprocess.call(command, env=_environment())

    def answer_mcp_call(
        self, name: str, arguments: dict[str, object]
    ) -> dict[str, object]:
        """Raises `ValueError` when there is no answer."""
        call = json.dumps({"name": name, "arguments": arguments})
        done = subprocess.run(
            self.command("answer_one_mcp_call", []),
            input=call.encode("ascii"),
            capture_output=True,
            env=_environment(),
            check=False,
        )
        try:
            result: dict[str, object] = json.loads(done.stdout.decode("ascii"))
        except ValueError as error:
            said = done.stderr.decode("utf-8", "replace").strip()
            raise ValueError(
                f"{self.executable} ended with exit code {done.returncode}: {said}"
            ) from error
        return result


def find_python(chosen: ChosenVersion) -> OtherPython:
    """Raises `RefusalError` when there is none to run."""
    if chosen.version < OLDEST_VERSION or chosen.version[0] != 3:
        raise _not_available(
            f"The project is checked against Python {chosen.name} ({chosen.source}), and riktig-py runs on Python "
            f"{name_of(OLDEST_VERSION)} and later versions of Python 3.",
            "Set the version of Python 3 to check against with the option --python.",
        )
    package = _package_for(chosen.version)
    if package is None:
        raise _not_available(
            f"The project is checked against Python {chosen.name} ({chosen.source}), and this installation of "
            "riktig-py needs Python 3.7 or later.",
            "Install the npm package, which also runs on Python 3.5 and 3.6: npm install -g riktig-py",
        )
    for command in _commands_to_try(chosen.version):
        found = _version_and_executable(command)
        if found is not None and found[0] == chosen.name:
            return OtherPython(found[1], package, chosen)
    raise _not_available(
        f"The project is checked against Python {chosen.name} ({chosen.source}), so riktig-py has to run with it, and "
        "found none in RIKTIG_PYTHON, the active virtual environment, PATH, or uv.",
        f"Install Python {chosen.name}, such as with {_how_to_install(chosen.version)}, or set the environment variable "
        "RIKTIG_PYTHON to its path.",
    )


def _not_available(message: str, suggestion: str) -> RefusalError:
    return RefusalError(
        RefusalCodes.PYTHON_NOT_AVAILABLE, message, suggestion=suggestion
    )


def _how_to_install(version: tuple[int, int]) -> str:
    if version >= _OLDEST_VERSION_OF_UV:
        return f"`uv python install {name_of(version)}`"
    return "pyenv or conda, since uv has no version that old"


def _package_for(version: tuple[int, int]) -> Path | None:
    """The source, or the copy of it in the npm package for older versions."""
    root = _PACKAGE.parent.parent
    is_the_copy = _PACKAGE.parent.name == _COPY_FOR_OLDER_PYTHON
    if version >= _FIRST_VERSION_THAT_RUNS_THE_SOURCE:
        return root / "src" / _PACKAGE.name if is_the_copy else _PACKAGE
    copy = root / _COPY_FOR_OLDER_PYTHON / _PACKAGE.name
    if is_the_copy or (_PACKAGE.parent.name == "src" and copy.is_dir()):
        return copy
    return None


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    # On macOS, it makes another Python believe that it is the one of the virtual environment.
    environment.pop("__PYVENV_LAUNCHER__", None)
    # The install manager of Python for Windows would download a version that is missing.
    environment["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "false"
    return environment


def _commands_to_try(version: tuple[int, int]) -> Iterator[list[str]]:
    name = name_of(version)
    if os.environ.get("RIKTIG_PYTHON"):
        yield [os.environ["RIKTIG_PYTHON"]]
    if os.environ.get("VIRTUAL_ENV"):
        in_environment = ("Scripts", "python") if _IS_WINDOWS else ("bin", "python")
        python = Path(os.environ["VIRTUAL_ENV"], *in_environment)
        yield [f"{python}.exe" if _IS_WINDOWS else str(python)]
    if _IS_WINDOWS:
        for launcher in _programs_on_path("py"):
            yield [launcher, f"-{name}"]
    for program in (f"python{name}", "python3", "python"):
        for path in _programs_on_path(program):
            yield [path]
    for uv in _programs_on_path("uv"):
        found = _output_of(
            [uv, "python", "find", "--system", "--no-project", "--no-config", name]
        )
        if found:
            yield [found]


def _programs_on_path(name: str) -> Iterator[str]:
    """Unlike shutil.which on Windows, never looks in the current directory, which may be the workspace."""
    file_name = f"{name}.exe" if _IS_WINDOWS else name
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(directory, file_name)  # noqa: PTH118
        if os.path.isabs(directory) and os.access(path, os.X_OK):  # noqa: PTH117
            yield path


def _version_and_executable(command: list[str]) -> tuple[str, str] | None:
    said = _output_of([*command, "-I", "-c", _SAY_VERSION])
    if said is None or " " not in said:
        return None
    version, _, executable = said.partition(" ")
    return version, executable


def _output_of(command: list[str]) -> str | None:
    try:
        done = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=_environment(),
            timeout=_SECONDS_TO_START,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.fsdecode(done.stdout).strip() if done.returncode == 0 else None
