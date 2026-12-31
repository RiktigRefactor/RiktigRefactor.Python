"""Runs the test cases under tests/cases (the specification's test-case-format.md).

For each case: (1) the input program passes; (2) the refactoring gives the expected outcome;
(3) its output equals expected/ exactly; (4) the output program passes, and prints, exits, and fails as the input does.
Cases under tests/cases/batch have no markers: their actions.jsonl holds the requests, with locations in input/.
`RIKTIG_WRITE_EXPECTED=1` writes expected/ from the actual output; review it before keeping it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from naive import (
    naive_add_override_marker,
    naive_add_type_annotation,
    naive_batch,
    naive_chain_exclusive_ifs,
    naive_change_comment,
    naive_change_type_annotation,
    naive_collapse_else_if,
    naive_consolidate_duplicate_conditional_fragments,
    naive_convert_to_instance_method,
    naive_expand_else_if,
    naive_extract_constant,
    naive_extract_generator,
    naive_extract_iife,
    naive_extract_method,
    naive_extract_object_from_arguments,
    naive_extract_variable,
    naive_inline_function,
    naive_inline_variable,
    naive_introduce_empty_conditional,
    naive_introduce_guard_clause,
    naive_introduce_parameter,
    naive_join_nested_ifs,
    naive_make_method_static,
    naive_move_statement_into_branches,
    naive_move_static_member,
    naive_move_to_module,
    naive_move_to_module_level,
    naive_remove_comment,
    naive_remove_dead_assignment,
    naive_remove_empty_conditional,
    naive_remove_unused_import,
    naive_remove_unused_returned_value,
    naive_rename,
    naive_reorder_parameters,
    naive_replace_condition_with_known_value,
    naive_replace_duplicate_function,
    naive_replace_parameter_with_value,
    naive_return_from_each_branch,
    naive_simplify_constant_condition,
    naive_split_and_condition,
    naive_split_variable,
    naive_unroll_loop,
)
from program_runner import ProgramOutcome, run_program

from riktigrefactor import markers
from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.protocol import (
    KEEP_OPTION,
    Location,
    RefusalError,
    Refused,
    Result,
    Success,
)
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace

CASES_ROOT = Path(__file__).parent / "cases"
WRITE_EXPECTED = os.environ.get("RIKTIG_WRITE_EXPECTED") == "1"
CITATION = re.compile(r"^Python (§\d+(\.\d+)* \S.*|feature: \S.*)$")


@dataclass(frozen=True)
class RefactoringUnderTest:
    make_request: Callable[[str, markers.Selection, dict[str, Any]], Any]
    run: Callable[[Any, Workspace], Result]
    naive: Callable[[Workspace, Any], dict[str, str]]


NAIVE_IMPLEMENTATIONS: dict[str, Callable[[Workspace, Any], dict[str, str]]] = {
    "rename": naive_rename,
    "extract-iife": naive_extract_iife,
    "extract-method": naive_extract_method,
    "extract-generator": naive_extract_generator,
    "extract-object-from-arguments": naive_extract_object_from_arguments,
    "extract-variable": naive_extract_variable,
    "move-to-module-level": naive_move_to_module_level,
    "remove-dead-assignment": naive_remove_dead_assignment,
    "inline-variable": naive_inline_variable,
    "split-variable": naive_split_variable,
    "return-from-each-branch": naive_return_from_each_branch,
    "replace-parameter-with-value": naive_replace_parameter_with_value,
    "add-override-marker": naive_add_override_marker,
    "add-type-annotation": naive_add_type_annotation,
    "change-type-annotation": naive_change_type_annotation,
    "introduce-parameter": naive_introduce_parameter,
    "remove-unused-returned-value": naive_remove_unused_returned_value,
    "reorder-parameters": naive_reorder_parameters,
    "remove-unused-import": naive_remove_unused_import,
    "introduce-guard-clause": naive_introduce_guard_clause,
    "split-and-condition": naive_split_and_condition,
    "join-nested-ifs": naive_join_nested_ifs,
    "consolidate-duplicate-conditional-fragments": naive_consolidate_duplicate_conditional_fragments,
    "move-statement-into-branches": naive_move_statement_into_branches,
    "chain-exclusive-ifs": naive_chain_exclusive_ifs,
    "collapse-else-if": naive_collapse_else_if,
    "expand-else-if": naive_expand_else_if,
    "remove-empty-conditional": naive_remove_empty_conditional,
    "introduce-empty-conditional": naive_introduce_empty_conditional,
    "replace-condition-with-known-value": naive_replace_condition_with_known_value,
    "replace-duplicate-function": naive_replace_duplicate_function,
    "move-to-module": naive_move_to_module,
    "unroll-loop": naive_unroll_loop,
    "simplify-constant-condition": naive_simplify_constant_condition,
    "convert-to-instance-method": naive_convert_to_instance_method,
    "extract-constant": naive_extract_constant,
    "inline-function": naive_inline_function,
    "make-method-static": naive_make_method_static,
    "move-static-member": naive_move_static_member,
    "change-comment": naive_change_comment,
    "remove-comment": naive_remove_comment,
}


def _under_test(name: str) -> RefactoringUnderTest:
    refactoring = REFACTORINGS_BY_NAME[name]
    return RefactoringUnderTest(
        lambda file, selection, options: refactoring.request_from_protocol(
            Location(file, selection.start, selection.end),
            {**options, "experimental": True},
        ),
        refactoring.run,
        NAIVE_IMPLEMENTATIONS[name],
    )


REFACTORINGS = {
    name: _under_test(name)
    for name in REFACTORINGS_BY_NAME
    if name in NAIVE_IMPLEMENTATIONS
}


def test_every_refactoring_has_a_naive_implementation_and_test_cases() -> None:
    assert set(NAIVE_IMPLEMENTATIONS) == set(REFACTORINGS_BY_NAME)
    assert {
        name for name in REFACTORINGS_BY_NAME if not (CASES_ROOT / name).is_dir()
    } == set()


def discover_cases() -> list[Path]:
    if not CASES_ROOT.exists():
        return []
    return sorted(path.parent for path in CASES_ROOT.rglob("case.json"))


def case_id(case_directory: Path) -> str:
    return case_directory.relative_to(CASES_ROOT).as_posix()


def read_tree(directory: Path) -> dict[str, str]:
    files = {}
    if directory.is_dir():
        for path in sorted(directory.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                files[path.relative_to(directory).as_posix()] = (
                    path.read_bytes().decode("utf-8")
                )
    return files


def write_tree(directory: Path, files: dict[str, str]) -> None:
    if directory.exists():
        shutil.rmtree(str(directory))
    directory.mkdir(parents=True)
    for relative, text in files.items():
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))


def strip_markers_from_files(
    files: dict[str, str], selection_pattern: str | None = None
) -> tuple[dict[str, str], str, markers.Selection]:
    """With a pattern, the selection is the range that it finds in main.py, and the files have no markers."""
    if selection_pattern is not None:
        workspace = Workspace.from_texts("/project", files)
        found = locate_by_pattern("main.py", selection_pattern, True, workspace)
        return files, found.file, markers.Selection(found.start, found.end)
    stripped_files, _ = strip_all_markers_from_files(files)
    found = [
        (path, markers.strip_all_markers(text).selection)
        for path, text in files.items()
        if path.endswith((".py", ".pyw"))
    ]
    [(path, selection)] = [(path, found) for path, found in found if found is not None]
    return stripped_files, path, selection


def strip_all_markers_from_files(
    files: dict[str, str],
) -> tuple[dict[str, str], dict[str, Any]]:
    """The files without markers, and the options that the labeled markers give."""
    stripped_files = {}
    options: dict[str, Any] = {}
    for path, text in files.items():
        if path.endswith((".py", ".pyw")):
            marked = markers.strip_all_markers(text)
            text = marked.text
            for label, selections in marked.labeled.items():
                locations = [
                    Location(path, selection.start, selection.end).to_json()
                    for selection in selections
                ]
                if label == KEEP_OPTION:
                    [options[label]] = locations
                else:
                    options.setdefault(label, []).extend(locations)
        stripped_files[path] = text
    return stripped_files, options


def run_input_program(
    program_directory: Path, files: dict[str, str], python_path: list[str] | None = None
) -> ProgramOutcome:
    write_tree(program_directory, files)
    outcome = run_program(program_directory, python_path)
    assert outcome.passed, f"the input program fails (a bad test):\n{outcome.output}"
    return outcome


def check_refactored_program_passes(
    program_directory: Path, files: dict[str, str], python_path: list[str] | None = None
) -> None:
    """Runs the refactored program where the input program ran, since a program can print its path."""
    write_tree(program_directory, files)
    output_outcome = run_program(program_directory, python_path)
    assert output_outcome.passed, (
        f"the refactored program fails (a correctness bug):\n{output_outcome.output}"
    )


BATCH = "batch"


def skip_unless_python_fits(metadata: dict[str, Any]) -> None:
    minimum = metadata.get("minimumPythonVersion", "3.0")
    major, minor = minimum.split(".")
    if sys.version_info < (int(major), int(minor)):
        pytest.skip(f"the case needs Python {minimum}")
    maximum = metadata.get("maximumPythonVersion")
    if maximum is not None:
        major, minor = maximum.split(".")
        if sys.version_info[:2] > (int(major), int(minor)):
            pytest.skip(f"the case is only for Python up to {maximum}")


def check_metadata(metadata: dict[str, Any], case_directory: Path) -> None:
    refactoring = case_directory.relative_to(CASES_ROOT).parts[0]
    assert refactoring in REFACTORINGS or refactoring == BATCH, (
        f"unknown refactoring directory {refactoring}"
    )
    if refactoring == BATCH:
        assert (case_directory / "actions.jsonl").is_file(), (
            "a batch case has an actions.jsonl"
        )
    assert metadata.get("spec"), (
        "case.json needs a non-empty spec list of language reference citations"
    )
    for citation in metadata["spec"]:
        assert CITATION.match(citation), (
            f"{citation!r} is not 'Python §<number> <title>' or 'Python feature: <name>'"
        )
    assert (case_directory / "input").is_dir(), "the case has no input/ directory"
    collected = [
        path.name
        for pattern in ("test_*.py", "*_test.py")
        for path in case_directory.rglob(pattern)
    ]
    assert not collected, (
        f"pytest imports {collected} when it collects the tests, which leaves the packages of the case in sys.modules"
    )
    if "refuse" in metadata:
        assert not (case_directory / "expected").exists(), (
            "a refusal case has no expected/ directory"
        )


@pytest.mark.parametrize("case_directory", discover_cases(), ids=case_id)
def test_case(case_directory: Path, tmp_path: Path) -> None:
    metadata = json.loads((case_directory / "case.json").read_text(encoding="utf-8"))
    check_metadata(metadata, case_directory)
    skip_unless_python_fits(metadata)
    python_path = metadata.get("pythonPath", [])

    input_files = read_tree(case_directory / "input")
    program_directory = tmp_path / "program"
    if case_directory.relative_to(CASES_ROOT).parts[0] == BATCH:
        run_batch_case(
            case_directory, metadata, input_files, program_directory, tmp_path
        )
        return
    refactoring = REFACTORINGS[case_directory.relative_to(CASES_ROOT).parts[0]]
    unmarked_files, selection_file, selection = strip_markers_from_files(
        input_files, metadata.get("selectionPattern")
    )
    _, labeled_options = strip_all_markers_from_files(input_files)
    run_input_program(program_directory, unmarked_files, python_path)
    try:
        workspace = Workspace.load(program_directory)
    except RefusalError as error:  # a file does not parse, so no refactoring starts
        assert error.code == metadata.get("refuse")
        return
    request = refactoring.make_request(
        selection_file, selection, {**metadata.get("options", {}), **labeled_options}
    )
    result = refactoring.run(request, workspace)

    if "refuse" in metadata:
        assert isinstance(result, Refused), (
            f"expected the refusal {metadata['refuse']}, got {result}"
        )
        assert result.reasons[0].code == metadata["refuse"], f"got {result.reasons}"
        actual_files = unmarked_files
    else:
        assert isinstance(result, Success), f"expected success, got {result}"
        actual_files = {**unmarked_files, **workspace.apply_edits(result.edits)}
        reported = {warning.code for warning in result.warnings}
        assert set(metadata.get("warnings", [])) <= reported, (
            f"expected warnings {metadata.get('warnings')}, got {reported}"
        )
        if WRITE_EXPECTED:
            write_tree(case_directory / "expected", actual_files)
        expected_files = read_tree(case_directory / "expected")
        assert actual_files == expected_files, "the output differs from expected/"
        check_refactored_program_passes(program_directory, actual_files, python_path)

    if metadata.get("naiveShouldFail"):
        naive_texts = refactoring.naive(workspace, request)
        naive_directory = tmp_path / "naive"
        write_tree(naive_directory, {**unmarked_files, **naive_texts})
        naive_outcome = run_program(naive_directory, python_path)
        assert not naive_outcome.passed, (
            "the naive implementation passes this case, so its assertions cannot fail"
        )


def run_batch_case(
    case_directory: Path,
    metadata: dict[str, Any],
    input_files: dict[str, str],
    program_directory: Path,
    tmp_path: Path,
) -> None:
    python_path = metadata.get("pythonPath", [])
    run_input_program(program_directory, input_files, python_path)
    workspace = Workspace.load(program_directory)
    actions = parse_actions(
        (case_directory / "actions.jsonl").read_text(encoding="utf-8"), workspace
    )
    result = run_actions_together(actions, workspace, allow_experimental=True)

    if "refuse" in metadata:
        assert result.status == BatchStatus.REFUSED, (
            f"expected the refusal {metadata['refuse']}, got {result}"
        )
        refused = [
            action.result
            for action in result.actions
            if isinstance(action.result, Refused)
        ]
        assert refused[0].reasons[0].code == metadata["refuse"], f"got {refused}"
        assert result.edits == ()
    else:
        assert result.status == BatchStatus.SUCCESS, f"expected success, got {result}"
        actual_files = {**input_files, **workspace.apply_edits(result.edits)}
        if WRITE_EXPECTED:
            write_tree(case_directory / "expected", actual_files)
        expected_files = read_tree(case_directory / "expected")
        assert actual_files == expected_files, "the output differs from expected/"
        check_refactored_program_passes(program_directory, actual_files, python_path)

    if metadata.get("naiveShouldFail"):
        naive_directory = tmp_path / "naive"
        write_tree(naive_directory, {**input_files, **naive_batch(workspace, actions)})
        naive_outcome = run_program(naive_directory, python_path)
        assert not naive_outcome.passed, (
            "the naive implementation passes this case, so its assertions cannot fail"
        )
