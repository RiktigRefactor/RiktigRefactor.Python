"""Tries Extract Method on many places of the programs of the cases, and checks that each accepted result behaves as the
program did: the same exit code, output, and exceptions.

It is opt-in, because it runs thousands of programs: `RIKTIG_EVERY_PLACE=1 python -m pytest
tests/test_extract_method_every_place.py`. The places are every expression in a function or a lambda, and every run of
up to three statements of one block there, tried in an order that a fixed seed chooses; the programs of at most
`RIKTIG_EVERY_PLACE_RUNS` (default 10) accepted places run per case.
"""

from __future__ import annotations

import ast
import json
import os
import random
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from program_runner import ProgramOutcome, run_program
from test_cases import CASES_ROOT, read_tree, strip_markers_from_files, write_tree

from riktigrefactor.extract_method import extract_method
from riktigrefactor.protocol import ExtractMethodRequest, RefusalError, Refused
from riktigrefactor.workspace import SourceFile, Workspace

tries_every_place = pytest.mark.skipif(
    os.environ.get("RIKTIG_EVERY_PLACE") != "1",
    reason="set RIKTIG_EVERY_PLACE=1 to try Extract Method on every place",
)

NEW_NAME = "extracted_by_the_test"
RUNS_PER_CASE = int(os.environ.get("RIKTIG_EVERY_PLACE_RUNS", "10"))
LONGEST_RUN_OF_STATEMENTS = 3
CASE_GROUPS = ("extract-method", "extract-iife")
CASES_THAT_OBSERVE_WHEN_AN_OBJECT_IS_FREED = {
    "extract-iife/statements/limitation-finalizer-runs-when-the-call-returns",
    "extract-iife/statements/limitation-generator-finally-runs-when-the-call-returns",
    "extract-iife/statements/old-value-freed-by-the-last-assignment",
}
"""Python does not promise when an object is freed (docs/limitations.md), and another place in these programs moves it."""


def case_id(case_directory: Path) -> str:
    return case_directory.relative_to(CASES_ROOT).as_posix()


def cases() -> list[Path]:
    return sorted(
        path.parent
        for group in CASE_GROUPS
        for path in (CASES_ROOT / group).rglob("case.json")
        if (path.parent / "input" / "main.py").exists()
        and case_id(path.parent) not in CASES_THAT_OBSERVE_WHEN_AN_OBJECT_IS_FREED
    )


def places(file: SourceFile) -> Iterator[tuple[int, int]]:
    """The start and end offsets of each expression and each run of statements inside a function or a lambda."""
    for function in ast.walk(file.tree):
        if not isinstance(
            function, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        ):
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.expr):
                yield file.start_offset(node), file.end_offset(node)
            for field in ("body", "orelse", "finalbody"):
                block = getattr(node, field, None)
                if not (
                    isinstance(block, list) and block and isinstance(block[0], ast.stmt)
                ):
                    continue
                for first in range(len(block)):
                    for last in block[first : first + LONGEST_RUN_OF_STATEMENTS]:
                        yield file.start_offset(block[first]), file.end_offset(last)


def qualified_name_of_function_around(file: SourceFile, start: int, end: int) -> str:
    names = []
    for node in ast.walk(file.tree):  # an outer node comes before the nodes in it
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and file.start_offset(node) < start
            and end <= file.end_offset(node)
        ):
            names.append(node.name)
            if not isinstance(node, ast.ClassDef):
                names.append("<locals>")
    return ".".join(names[:-1])


def behavior(outcome: ProgramOutcome) -> tuple:
    return outcome.exit_code, outcome.standard_output, outcome.exceptions


def behavior_with_definitions_named_as_before(
    outcome: ProgramOutcome, original_function: str
) -> tuple:
    """A documented limitation: a function or class that the selection defines has the new function in its `__qualname__`.

    Only that prefix is put back, so every other difference, also in the rest of a qualified name, still shows.
    """
    return behavior(
        replace(
            outcome,
            standard_output=with_definitions_named_as_before(
                outcome.standard_output, original_function
            ),
            exceptions=tuple(
                with_definitions_named_as_before(exception, original_function)
                for exception in outcome.exceptions
            ),
        )
    )


def with_definitions_named_as_before(text: str, original_function: str) -> str:
    return re.sub(
        rf"(?<![\w.]){NEW_NAME}\.<locals>\.",
        lambda _: f"{original_function}.<locals>.",
        text,
    )


@tries_every_place
@pytest.mark.parametrize("case_directory", cases(), ids=case_id)
def test_extract_method_keeps_the_behavior_at_every_place(
    case_directory: Path, tmp_path: Path
):
    metadata = json.loads((case_directory / "case.json").read_text(encoding="utf-8"))
    python_path = metadata.get("pythonPath", [])
    files, _, _ = strip_markers_from_files(read_tree(case_directory / "input"))
    program_directory = tmp_path / "program"
    write_tree(program_directory, files)
    try:
        workspace = Workspace.load(program_directory)
    except RefusalError:
        return
    before = behavior(run_program(program_directory, python_path))
    tried = [
        (path, start, end)
        for path, file in sorted(workspace.files.items())
        for start, end in sorted(set(places(file)))
    ]
    random.Random(0).shuffle(tried)
    problems = []
    runs = 0
    for path, start, end in tried:
        if runs == RUNS_PER_CASE:
            break
        file = workspace.file(path)
        request = ExtractMethodRequest(
            path,
            file.position_of_offset(start),
            file.position_of_offset(end),
            NEW_NAME,
        )
        place = f"{path} {request.start}-{request.end}: {file.text[start:end]!r}"
        try:
            result = extract_method(request, workspace)
        except Exception as error:  # every crash is a finding
            problems.append(f"{place} crashed: {error!r}")
            continue
        if isinstance(result, Refused):
            continue
        runs += 1
        write_tree(program_directory, {**files, **workspace.apply_edits(result.edits)})
        after = behavior_with_definitions_named_as_before(
            run_program(program_directory, python_path),
            qualified_name_of_function_around(file, start, end),
        )
        if after != before:
            problems.append(f"{place} changed the behavior from {before} to {after}")
        write_tree(program_directory, files)
    assert not problems, "\n".join(problems)


def test_only_the_prefix_of_a_qualified_name_may_differ():
    before = ProgramOutcome(
        "Shop.make.<locals>.step 1\n", 1, ("TypeError: Shop.make.<locals>.step() x",)
    )
    renamed = replace(
        before,
        standard_output=f"{NEW_NAME}.<locals>.step 1\n",
        exceptions=(f"TypeError: {NEW_NAME}.<locals>.step() x",),
    )

    def seen(outcome: ProgramOutcome) -> tuple:
        return behavior_with_definitions_named_as_before(outcome, "Shop.make")

    assert seen(renamed) == behavior(before)
    for different in (
        replace(renamed, standard_output=f"{NEW_NAME}.<locals>.step 2\n"),
        replace(renamed, standard_output=f"{NEW_NAME}.<locals>.other 1\n"),
        replace(renamed, standard_output=f"{NEW_NAME} 1\n"),
        replace(renamed, standard_output=f"other.{NEW_NAME}.<locals>.step 1\n"),
        replace(renamed, exit_code=0),
        replace(renamed, exceptions=()),
    ):
        assert seen(different) != behavior(before)


def test_the_function_around_a_place_has_its_qualified_name():
    text = "class Shop:\n    def make(self):\n        def step(): pass\n        return step\n"
    file = Workspace.from_texts(".", {"main.py": text}).file("main.py")
    inner = text.index("def step")

    assert (
        qualified_name_of_function_around(file, inner, inner + len("def step(): pass"))
        == "Shop.make"
    )
    in_step = text.index("pass")
    assert (
        qualified_name_of_function_around(file, in_step, in_step + len("pass"))
        == "Shop.make.<locals>.step"
    )
