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
from collections.abc import Iterator
from pathlib import Path

import pytest
from program_runner import ProgramOutcome, run_program
from test_cases import CASES_ROOT, read_tree, strip_markers_from_files, write_tree

from riktigrefactor.extract_method import extract_method
from riktigrefactor.protocol import ExtractMethodRequest, RefusalError, Refused
from riktigrefactor.workspace import SourceFile, Workspace

pytestmark = pytest.mark.skipif(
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


def behavior(outcome: ProgramOutcome) -> tuple:
    return outcome.exit_code, outcome.standard_output, outcome.exceptions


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
        after = behavior(run_program(program_directory, python_path))
        if after != before:
            problems.append(f"{place} changed the behavior from {before} to {after}")
        write_tree(program_directory, files)
    assert not problems, "\n".join(problems)
