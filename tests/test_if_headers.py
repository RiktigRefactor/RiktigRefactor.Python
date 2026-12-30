"""Layouts of Split And-Condition and Join Nested Ifs that a file under `cases/` would not show or keep."""

from __future__ import annotations

import pytest

from riktigrefactor.join_nested_ifs import join_nested_ifs
from riktigrefactor.protocol import (
    JoinNestedIfsRequest,
    Position,
    Refused,
    SplitAndConditionRequest,
    Success,
)
from riktigrefactor.split_and_condition import split_and_condition
from riktigrefactor.target_python import RUNNING_PYTHON, Target
from riktigrefactor.workspace import Workspace


@pytest.fixture
def refactor(tmp_path):
    def run(refactoring, request_class, program: str, target: Target):
        (tmp_path / "main.py").write_bytes(program.encode())
        workspace = Workspace.load(tmp_path)
        workspace.target = target
        result = refactoring(
            request_class("main.py", Position(1, 1), experimental=True), workspace
        )
        if isinstance(result, Refused):
            return result.reasons[0].code
        assert isinstance(result, Success)
        return workspace.apply_edits(result.edits)["main.py"]

    return run


@pytest.fixture
def split(refactor):
    return lambda program, target=RUNNING_PYTHON: refactor(
        split_and_condition, SplitAndConditionRequest, program, target
    )


@pytest.fixture
def join(refactor):
    return lambda program, target=RUNNING_PYTHON: refactor(
        join_nested_ifs, JoinNestedIfsRequest, program, target
    )


AND_CONDITION = "if 1 and 2:\n    a = 1\n    b = 2\n"
NESTED_IFS = "if 1:\n    if 2:\n        a = 1\n        b = 2\n"


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_line_breaks_are_kept(split, join, line_break):
    and_condition = AND_CONDITION.replace("\n", line_break)
    nested_ifs = NESTED_IFS.replace("\n", line_break)
    assert split(and_condition) == nested_ifs
    assert join(nested_ifs) == and_condition


def test_a_file_that_ends_without_a_line_break_still_does(split, join):
    assert split(AND_CONDITION.rstrip()) == NESTED_IFS.rstrip()
    assert join(NESTED_IFS.rstrip()) == AND_CONDITION.rstrip()


def test_backslashes_around_the_and_are_dropped(split):
    assert split("if 1 \\\n  and \\\n  2: a = 1\n") == "if 1:\n    if 2: a = 1\n"


def test_a_page_break_between_statements_is_kept(split):
    assert split("if 1 and 2:\n    a = 1\n\f\n    b = 2\n") == (
        "if 1:\n    if 2:\n        a = 1\n\f\n        b = 2\n"
    )


def test_statements_of_a_block_indented_with_other_whitespace_are_refused(split):
    assert split("if 1 and 2:\n\t \ta = 1\n \t\tb = 2\n") == "if-layout-not-supported"


def test_a_continuation_line_indented_less_than_the_body_stays(join):
    assert join("if 1:\n    if 2:\n        a = (1 +\n  2)\n") == (
        "if 1 and 2:\n    a = (1 +\n  2)\n"
    )


@pytest.mark.parametrize(
    "condition",
    [
        "a and b",
        "a and b is c",
        "a is b and (b or c)",
        "a is b and (b if c else a)",
        "a is b and a < b < c",
        "not (a and b) and c",
    ],
)
def test_operands_that_may_be_tested_twice_before_python_3_7(split, condition):
    program = "if " + condition + ": pass\n"

    assert split(program, Target((3, 6))) == "truth-test-count-changes"
    assert split(program, Target((3, 7))).startswith("if ")


def test_joined_conditions_that_may_be_tested_twice_before_python_3_7(join):
    program = "if a:\n    if b: pass\n"

    assert join(program, Target((3, 6))) == "truth-test-count-changes"
    assert join(program, Target((3, 7))) == "if a and b: pass\n"


@pytest.mark.parametrize("first", ["a is b", "not a", "a in b", "(a is b or not c)"])
def test_a_bool_can_be_tested_twice(split, first):
    assert split("if " + first + " and c: pass\n") == (
        "if " + first + ":\n    if c: pass\n"
    )
