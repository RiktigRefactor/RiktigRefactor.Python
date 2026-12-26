"""Extract Method is Extract Non-capturing Lambda / IIFE with a name and a new home, so it runs on the cases of that too.

What Extract Non-capturing Lambda / IIFE refuses, Extract Method refuses, except where the new place is the reason, as listed
here. What it accepts, Extract Method either refuses, for the reason listed here, or turns into a program that still passes
its own assertions.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from program_runner import run_program
from test_cases import (
    CASES_ROOT,
    read_tree,
    skip_unless_python_is_new_enough,
    strip_markers_from_files,
    write_tree,
)

from riktigrefactor.extract_method import extract_method
from riktigrefactor.protocol import ExtractMethodRequest, RefusalError, Refused
from riktigrefactor.workspace import Workspace

NEW_NAME = "extracted_by_the_test"
NO_FUNCTION = "no-enclosing-function"
PRIVATE_NAME = "private-name-in-class"
REFUSED_ALTHOUGH_EXTRACT_IIFE_ACCEPTS = {
    "expression/class-body-names-are-passed": NO_FUNCTION,
    "expression/class-with-plain-bases": NO_FUNCTION,
    "expression/default-argument-value": NO_FUNCTION,
    "expression/expression-statement-in-class-body": NO_FUNCTION,
    "expression/module-level-expression": NO_FUNCTION,
    "expression/private-name-mangling": PRIVATE_NAME,
    "statements/implicit-name-of-the-module": NO_FUNCTION,
    "statements/module-level-statements": NO_FUNCTION,
    "statements/module-variable-stays-a-module-attribute": NO_FUNCTION,
    "statements/return-of-a-class-with-private-names-in-a-method": PRIVATE_NAME,
}
ACCEPTED_ALTHOUGH_EXTRACT_IIFE_REFUSES = {
    # a function of the module is outside the scope of the type parameters, which the selection does not use
    "refusals/generic-function",
}


def extract_iife_cases() -> list[Path]:
    """Without those for all occurrences, which Extract Method does not take."""
    return sorted(
        path.parent
        for path in (CASES_ROOT / "extract-iife").rglob("case.json")
        if "allOccurrences" not in path.read_text(encoding="utf-8")
    )


def case_id(case_directory: Path) -> str:
    return case_directory.relative_to(CASES_ROOT / "extract-iife").as_posix()


@pytest.mark.parametrize("case_directory", extract_iife_cases(), ids=case_id)
def test_extract_method_on_a_case_of_extract_iife(case_directory: Path, tmp_path: Path):
    metadata = json.loads((case_directory / "case.json").read_text(encoding="utf-8"))
    skip_unless_python_is_new_enough(metadata)
    files, selection_file, selection = strip_markers_from_files(
        read_tree(case_directory / "input")
    )
    program_directory = tmp_path / "program"
    write_tree(program_directory, files)
    try:
        workspace = Workspace.load(program_directory)
    except RefusalError:
        assert "refuse" in metadata
        return
    request = ExtractMethodRequest(
        selection_file, selection.start, selection.end, NEW_NAME
    )
    result = extract_method(request, workspace)

    expected_refusal = REFUSED_ALTHOUGH_EXTRACT_IIFE_ACCEPTS.get(
        case_id(case_directory)
    )
    is_accepted_here = case_id(case_directory) in ACCEPTED_ALTHOUGH_EXTRACT_IIFE_REFUSES
    if ("refuse" in metadata and not is_accepted_here) or expected_refusal is not None:
        assert isinstance(result, Refused), "Extract Method accepts it"
        if expected_refusal is not None:
            assert result.reasons[0].code == expected_refusal
        return
    assert not isinstance(result, Refused), result.reasons
    write_tree(program_directory, {**files, **workspace.apply_edits(result.edits)})
    outcome = run_program(program_directory, metadata.get("pythonPath", []))
    assert outcome.passed, f"the refactored program fails:\n{outcome.output}"
