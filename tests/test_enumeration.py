"""Tries Extract Non-capturing Lambda / IIFE on every expression and every run of up to three statements of some programs, and Rename on every
name, and checks that each accepted result prints what the program printed.

The programs are in tests/enumeration: each file, and each directory with a main.py. They combine many features and print a lot.
Each run tries a sample that is chosen with a fixed seed. `RIKTIG_ENUMERATE_ALL=1` tries everything, which takes a few minutes.
"""

from __future__ import annotations

import ast
import contextlib
import importlib.abc
import importlib.util
import io
import os
import random
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest
from enumeration_in_older_syntax import (
    VERSIONS_WITH_SOMETHING_NEW,
    without_what_is_new_in,
)

from riktigrefactor.extract_iife import extract_iife
from riktigrefactor.protocol import ExtractIifeRequest, Position, RenameRequest, Success
from riktigrefactor.rename import rename
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.workspace import SourceFile, Workspace

PROGRAMS_ROOT = Path(__file__).parent / "enumeration"
TRY_ALL = os.environ.get("RIKTIG_ENUMERATE_ALL") == "1"
SAMPLE_SIZE = 200
MOST_LOOP_ITERATIONS = 20_000


def read_program(path: Path) -> dict[str, str]:
    if path.is_file():
        texts = {"main.py": path.read_text(encoding="utf-8")}
    else:
        texts = {
            file.relative_to(path).as_posix(): file.read_text(encoding="utf-8")
            for file in sorted(path.rglob("*.py"))
        }
    for version in VERSIONS_WITH_SOMETHING_NEW:
        if sys.version_info < version:
            texts = {
                file: without_what_is_new_in(version, text)
                for file, text in texts.items()
            }
    return texts


PROGRAMS = sorted(
    path
    for path in PROGRAMS_ROOT.iterdir()
    if path.suffix == ".py" or (path / "main.py").exists()
)


class EndlessLoop(BaseException):
    pass


class ModulesOfTheProgram(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, texts: dict[str, str]) -> None:
        self.texts = {}
        for path, text in texts.items():
            name = path[: -len(".py")].replace("/", ".")
            self.texts[re.sub(r"\.__init__$", "", name)] = (
                text,
                name.endswith(".__init__"),
            )

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in self.texts:
            return None
        return importlib.util.spec_from_loader(
            fullname, self, is_package=self.texts[fullname][1]
        )

    def exec_module(self, module: ModuleType) -> None:
        exec(
            compile(self.texts[module.__name__][0], f"{module.__name__}.py", "exec"),
            module.__dict__,
        )


@contextlib.contextmanager
def _loops_end_by_tracing() -> Iterator[None]:
    """Python 3.11 has no sys.monitoring. A jump backward runs a line that is not after the line before it."""
    iterations = 0

    def trace_of_a_new_frame(frame, event, argument):
        line_before = frame.f_lineno

        def trace(frame, event, argument):
            nonlocal iterations, line_before
            if event == "line":
                if frame.f_lineno <= line_before:
                    iterations += 1
                    if iterations > MOST_LOOP_ITERATIONS:
                        raise EndlessLoop
                line_before = frame.f_lineno
            return trace

        return trace

    trace_before = sys.gettrace()
    sys.settrace(trace_of_a_new_frame)
    try:
        yield
    finally:
        sys.settrace(trace_before)


@contextlib.contextmanager
def loops_end() -> Iterator[None]:
    """A refactoring that loses an assignment can make a loop endless."""
    if sys.version_info < (3, 12):
        with _loops_end_by_tracing():
            yield
        return
    monitoring = sys.monitoring
    iterations = 0

    def count(code, instruction_offset, destination_offset) -> None:
        nonlocal iterations
        if destination_offset < instruction_offset:
            iterations += 1
            if iterations > MOST_LOOP_ITERATIONS:
                raise EndlessLoop

    tool = next(number for number in range(6) if monitoring.get_tool(number) is None)
    monitoring.use_tool_id(tool, "loops_end")
    monitoring.register_callback(tool, monitoring.events.JUMP, count)
    monitoring.set_events(tool, monitoring.events.JUMP)
    try:
        yield
    finally:
        monitoring.set_events(tool, 0)
        monitoring.free_tool_id(tool)


_ENDED_BY = "ended by "


def run_in_process(texts: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> str:
    """What the program prints, and the exception that ends it."""
    finder = ModulesOfTheProgram(texts)
    output = io.StringIO()
    main = ModuleType("__main__")
    with monkeypatch.context() as patch, contextlib.redirect_stdout(
        output
    ), loops_end():
        patch.setitem(sys.modules, "__main__", main)
        patch.setattr(sys, "meta_path", [finder, *sys.meta_path])
        try:
            code = compile(texts["main.py"], "main.py", "exec", dont_inherit=True)
            exec(code, main.__dict__)
        except (Exception, EndlessLoop) as error:
            print(f"{_ENDED_BY}{type(error).__name__}: {error}", file=output)
        finally:
            for name in finder.texts:
                sys.modules.pop(name, None)
    return output.getvalue()


@dataclass(frozen=True)
class Attempt:
    file: str
    start: Position
    end: Position
    new_name: str | None = None

    def __str__(self) -> str:
        where = f"{self.file}:{self.start.line}:{self.start.column}"
        if self.new_name is not None:
            return f"Rename {where} to {self.new_name}"
        return f"Extract Non-capturing Lambda / IIFE {where}-{self.end.line}:{self.end.column}"

    def run(self, workspace: Workspace):
        if self.new_name is not None:
            return rename(
                RenameRequest(self.file, self.start, self.new_name), workspace
            )
        return extract_iife(
            ExtractIifeRequest(self.file, self.start, self.end), workspace
        )


def extractions(file: SourceFile) -> Iterator[Attempt]:
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr) and not isinstance(
            getattr(node, "ctx", None), (ast.Store, ast.Del)
        ):
            yield attempt_at(file, file.start_offset(node), file.end_offset(node))
        for _, block in ast.iter_fields(node):
            if isinstance(block, list) and block and isinstance(block[0], ast.stmt):
                for first in range(len(block)):
                    for last in range(first, min(first + 3, len(block))):
                        decorators = getattr(block[first], "decorator_list", [])
                        start = (
                            file.start_offset(decorators[0]) - 1
                            if decorators
                            else file.start_offset(block[first])
                        )
                        yield attempt_at(file, start, file.end_offset(block[last]))


def attempt_at(
    file: SourceFile, start: int, end: int, new_name: str | None = None
) -> Attempt:
    return Attempt(
        file.path,
        file.position_of_offset(start),
        file.position_of_offset(end),
        new_name,
    )


def renames(workspace: Workspace, randomness: random.Random) -> Iterator[Attempt]:
    """The first and the last place of each name, to a name that is not used, and to one that is."""
    places: dict[object, list] = {}
    for occurrence in analyze_workspace(workspace).occurrences:
        places.setdefault((occurrence.symbol, occurrence.source_name), []).append(
            occurrence
        )
    names = sorted(
        {
            occurrence.source_name
            for occurrences in places.values()
            for occurrence in occurrences
        }
    )
    for occurrences in places.values():
        occurrences.sort(
            key=lambda occurrence: (occurrence.file, occurrence.start_offset)
        )
        for occurrence in dict.fromkeys((occurrences[0], occurrences[-1])):
            file = workspace.file(occurrence.file)
            for new_name in ("unused_name", randomness.choice(names)):
                yield attempt_at(
                    file, occurrence.start_offset, occurrence.end_offset, new_name
                )


def attempts_on(workspace: Workspace) -> list[Attempt]:
    randomness = random.Random(1)
    found = [
        list(
            dict.fromkeys(
                attempt
                for file in workspace.files.values()
                for attempt in extractions(file)
            )
        ),
        list(dict.fromkeys(renames(workspace, randomness))),
    ]
    return [
        attempt
        for of_one_refactoring in found
        for attempt in (
            of_one_refactoring
            if TRY_ALL
            else randomness.sample(
                of_one_refactoring, min(SAMPLE_SIZE, len(of_one_refactoring))
            )
        )
    ]


@pytest.mark.skipif(
    sys.version_info < (3, 10), reason="the match statement is new in Python 3.10"
)
def test_the_programs_for_older_versions_print_the_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changed = {version: set() for version in VERSIONS_WITH_SOMETHING_NEW}
    for path in PROGRAMS:
        texts = read_program(path)
        expected = run_in_process(texts, monkeypatch)
        for version in VERSIONS_WITH_SOMETHING_NEW:
            older = {f: without_what_is_new_in(version, t) for f, t in texts.items()}
            if older != texts:
                changed[version].add(path.stem)
                assert run_in_process(older, monkeypatch) == expected
            texts = older
    assert changed == {
        (3, 10): {"accounts", "filled", "names", "orders", "script"},
        (3, 9): {"script", "spelled"},
        (3, 8): {"accounts", "loops", "orders", "script"},
        (3, 7): {"loops", "names", "orders"},
        (3, 6): {"filled", "names", "orders", "script", "spelled"},
    }


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda path: path.stem)
def test_accepted_refactorings_print_the_same(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    texts = read_program(path)
    workspace = Workspace.from_texts("/project", texts)
    expected = run_in_process(texts, monkeypatch)
    assert _ENDED_BY not in expected
    accepted = 0
    problems = []
    for attempt in attempts_on(workspace):
        result = attempt.run(workspace)
        if isinstance(result, Success):
            accepted += 1
            refactored = {**texts, **workspace.apply_edits(result.edits)}
            actual = run_in_process(refactored, monkeypatch)
            if actual != expected:
                problems.append(f"{attempt} prints\n{actual}")
    assert not problems, "\n".join(
        [f"{len(problems)} of {accepted} accepted, expected\n{expected}", *problems]
    )
    assert accepted >= 20
