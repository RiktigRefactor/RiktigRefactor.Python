"""PROTOTYPE: asks a process of the project's Python, which `RIKTIG_PROTOTYPE_PROBE` names, instead of the running one.

For measurements: `RIKTIG_PROTOTYPE_LOG` names a file that gets a line about the questions of each process,
`RIKTIG_PROTOTYPE_NOT_MOVED` lists what the running Python shall still answer (modules, keywords, names, submodules,
parse, constants), `RIKTIG_PROTOTYPE_BATCH=0` asks about each file alone, and `RIKTIG_PROTOTYPE_TABLE` names a file that
keeps the answers about the standard library.
"""

from __future__ import annotations

import atexit
import json
import os
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from riktigrefactor.compiler_of_the_running_python import (
    DoesNotCompileError,
    DoesNotParseError,
)
from riktigrefactor.probe import as_json, from_json
from riktigrefactor.protocol import RefusalCodes, RefusalError

_START = """\
import sys, types
package = types.ModuleType("riktigrefactor")
package.__path__ = [sys.argv[1]]
sys.modules["riktigrefactor"] = package
from riktigrefactor.probe import main
main()
"""
"""Without the `__init__` of the package, which newer Python may be needed for, and without a change to `sys.path`."""

_NOT_MOVED = os.environ.get("RIKTIG_PROTOTYPE_NOT_MOVED", "").split(",")
ASKS_IN_BATCHES = os.environ.get("RIKTIG_PROTOTYPE_BATCH") != "0"
_LIBRARY = ("library_of_the_running_python", "module_attributes")


def is_moved(what: str) -> bool:
    return what not in _NOT_MOVED


def version_that_decides(what: str) -> tuple[int, int]:
    if PROBE is None or not is_moved(what):
        return sys.version_info[:2]
    return PROBE.version


def cannot_answer(why: str) -> RefusalError:
    return RefusalError(
        RefusalCodes.PYTHON_NOT_AVAILABLE,
        f"The Python that the project is checked against cannot be asked: {why}",
    )


class Probe:
    def __init__(self, python: str) -> None:
        started = time.perf_counter()
        self._process = subprocess.Popen(
            [python, "-I", "-c", _START, str(Path(__file__).resolve().parent)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="ascii",
        )
        about = self._read()
        major, minor = about["version"]
        self.version: tuple[int, int] = (major, minor)
        self.standard_library_modules = frozenset(about["modules"])
        self.keywords = frozenset(about["keywords"])
        self.soft_keywords = frozenset(about["soft_keywords"])
        self._answers: dict[str, list[Any]] = {}
        self._on_their_way: list[str] = []
        self._questions: Counter[str] = Counter()
        self._trips: Counter[str] = Counter()
        self._seconds: Counter[str] = Counter()
        self._batches = 0
        self._start_seconds = time.perf_counter() - started
        table = os.environ.get("RIKTIG_PROTOTYPE_TABLE")
        self._table = None if table is None else Path(table)
        if self._table is not None and self._table.exists():
            self._answers.update(json.loads(self._table.read_text()))
        atexit.register(self._close)

    def function(self, module: str, name: str) -> Callable[..., Any]:
        return lambda *arguments: self.ask(module, name, *arguments)

    def ask(self, module: str, name: str, *arguments: object) -> Any:
        self._questions[name] += 1
        key = json.dumps([module, name, as_json(arguments)])
        if key not in self._answers:
            started = time.perf_counter()
            self._receive()
            if key not in self._answers:
                self._trips[name] += 1
                self._send([key])
                self._receive()
            self._seconds[name] += time.perf_counter() - started
        kind, *rest = self._answers[key]
        if name == "has_module":  # can change
            del self._answers[key]
        if kind == "is":
            return from_json(rest[0])
        if kind == "does not compile":
            raise DoesNotCompileError(*rest)
        if kind == "does not parse":
            raise DoesNotParseError(*rest)
        if kind == "TypeError":
            raise TypeError(*rest)
        if kind == "RecursionError":
            raise RecursionError(*rest)
        raise cannot_answer(rest[0])

    def ask_soon(self, questions: Iterable[tuple[str, str, tuple[Any, ...]]]) -> None:
        """Does not wait for the answers, which `ask` then finds."""
        keys = [json.dumps([module, name, as_json(a)]) for module, name, a in questions]
        new = [key for key in dict.fromkeys(keys) if key not in self._answers]
        if new:
            self._receive()
            self._batches += 1
            self._send(new)

    def _send(self, keys: list[str]) -> None:
        # The probe reads the whole line before it writes, so with one line on its way neither waits for the other.
        assert self._process.stdin is not None
        try:
            self._process.stdin.write(f"[{', '.join(keys)}]\n")
            self._process.stdin.flush()
        except OSError as error:
            raise cannot_answer("it has ended") from error
        self._on_their_way = keys

    def _receive(self) -> None:
        if self._on_their_way:
            keys, self._on_their_way = self._on_their_way, []
            self._answers.update(zip(keys, self._read()))

    def _read(self) -> Any:
        assert self._process.stdout is not None
        line = self._process.stdout.readline()
        if not line.endswith("\n"):
            raise cannot_answer("it has ended")
        return json.loads(line)

    def _close(self) -> None:
        if self._table is not None and not self._table.exists():
            about_the_library = {
                key: answer
                for key, answer in self._answers.items()
                if json.loads(key)[0] in _LIBRARY
            }
            self._table.write_text(json.dumps(about_the_library))
        log = os.environ.get("RIKTIG_PROTOTYPE_LOG")
        if log is not None:
            said = {
                "asked": self._questions,
                "trips": self._trips,
                "seconds": self._seconds,
                "batches": self._batches,
                "start": self._start_seconds,
            }
            with Path(log).open("a") as file:
                file.write(json.dumps(said) + "\n")
        self._process.communicate()


class AskedModule:
    """Has the functions of a module that the probe imports too."""

    def __init__(self, probe: Probe, name: str) -> None:
        self._probe = probe
        self._name = name

    def __getattr__(self, function: str) -> Callable[..., Any]:
        return self._probe.function(self._name, function)


_PYTHON = os.environ.get("RIKTIG_PROTOTYPE_PROBE")
PROBE = Probe(_PYTHON) if _PYTHON else None


def answers_of(module: Any) -> Any:
    """The module, or what asks the probe for the answers of its functions."""
    if PROBE is None:
        return module
    return AskedModule(PROBE, module.__name__.rpartition(".")[2])
