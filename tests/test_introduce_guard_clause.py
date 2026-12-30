"""Introduce Guard Clause: comments on the `if` line, which a test case cannot show (its marker is that line's comment), and truth tests in old versions."""

from __future__ import annotations

import sys
import textwrap

import pytest
from inline_approval import verify_inline

from riktigrefactor.introduce_guard_clause import introduce_guard_clause
from riktigrefactor.protocol import (
    IntroduceGuardClauseRequest,
    Position,
    Refused,
    Success,
)
from riktigrefactor.target_python import RUNNING_PYTHON, Target
from riktigrefactor.workspace import Workspace


def restructured(text: str) -> str:
    workspace = Workspace.from_texts(".", {"main.py": text})
    result = introduce_guard_clause(
        IntroduceGuardClauseRequest("main.py", Position(2, 5), experimental=True),
        workspace,
    )
    assert isinstance(result, Success), result
    return workspace.apply_edits(result.edits)["main.py"]


def test_a_comment_stays_on_the_negated_header():
    """
    def run(order):
        if not order.paid:  # money first
            return
        ship(order)
    """
    source = textwrap.dedent("""\
        def run(order):
            if order.paid:  # money first
                ship(order)
        """)
    verify_inline(restructured(source))


def test_a_comment_stays_on_a_header_that_is_not_negated():
    """
    def run(order):
        if order.paid:  # money first
            return ship(order)
        # remind
        remind(order)
    """
    source = textwrap.dedent("""\
        def run(order):
            if order.paid:  # money first
                return ship(order)
            else:  # remind
                remind(order)
        """)
    verify_inline(restructured(source))


COUNTS_TRUTH_TESTS = """\
class Flag:
    def __init__(self, name, value):
        self.name = name
        self.value = value

    def __bool__(self):
        tested.append(self.name)
        return self.value


tested = []


def f(a, b):
    if CONDITION:
        tested.append("body")
        tested.append("end")


for a in (True, False):
    for b in (True, False):
        f(Flag("a", a), Flag("b", b))
"""


def guard_in(condition: str, target: Target = RUNNING_PYTHON) -> tuple[str, str]:
    """The program with the condition, and what Introduce Guard Clause makes of it: a refusal code or a program."""
    program = COUNTS_TRUTH_TESTS.replace("CONDITION", condition)
    line = program[: program.index("    if " + condition)].count("\n") + 1
    workspace = Workspace.from_texts(".", {"main.py": program})
    workspace.target = target
    result = introduce_guard_clause(
        IntroduceGuardClauseRequest("main.py", Position(line, 5), experimental=True),
        workspace,
    )
    if isinstance(result, Refused):
        return program, result.reasons[0].code
    return program, workspace.apply_edits(result.edits)["main.py"]


def truth_tests_of(program: str) -> list[str]:
    names = {}
    exec(program, names)
    return names["tested"]


CONDITIONS_THAT_MAY_BE_TESTED_TWICE = [
    "a and b",
    "a or b",
    "not (a or b)",
    "a and b is not None",
    "a is None or b or a",
    "(a or b) if a else (a and b)",
]


@pytest.mark.parametrize("condition", CONDITIONS_THAT_MAY_BE_TESTED_TWICE)
def test_a_condition_that_may_be_tested_twice_before_python_3_7_is_refused(condition):
    assert guard_in(condition, Target((3, 6)))[1] == "truth-test-count-changes"


@pytest.mark.skipif(
    sys.version_info < (3, 7), reason="earlier versions may test an operand twice"
)
@pytest.mark.parametrize("condition", CONDITIONS_THAT_MAY_BE_TESTED_TWICE)
def test_each_operand_is_tested_as_often_as_before(condition):
    program, guarded = guard_in(condition)
    assert truth_tests_of(guarded) == truth_tests_of(program)


@pytest.mark.parametrize(
    "condition",
    ["a", "not a", "a is not None and b", "not a or b", "1 < 2 < 3", "a if b else a"],
)
def test_a_condition_that_is_tested_once_in_every_version_is_accepted(condition):
    program, guarded = guard_in(condition)
    assert "return" in guarded
    assert truth_tests_of(guarded) == truth_tests_of(program)
