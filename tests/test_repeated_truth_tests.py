"""Naming a condition with Extract Variable and Extract Method: which operands may be tested for truth twice."""

from __future__ import annotations

import itertools
import random

import pytest

from riktigrefactor.extract_method import extract_method
from riktigrefactor.extract_variable import extract_variable
from riktigrefactor.protocol import (
    ExtractMethodRequest,
    ExtractVariableRequest,
    Refused,
)
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace

REFACTORINGS = {
    "variable": (extract_variable, ExtractVariableRequest, {"experimental": True}),
    "method": (extract_method, ExtractMethodRequest, {}),
}


def named(program: str, kind: str, pattern: str = r"if (.*?):  # here", **options):
    """The result, and the new program or None."""
    run, request_class, more = REFACTORINGS[kind]
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", pattern, True, workspace)
    request = request_class(
        "main.py", location.start, location.end, "is_so", **more, **options
    )
    result = run(request, workspace)
    if isinstance(result, Refused):
        return result, None
    return result, workspace.apply_edits(result.edits)["main.py"]


def program_with(condition: str) -> str:
    return (
        f"def f(a, b, c):\n    one, two = 1, 2\n    three = 3\n    if {condition}:  # here\n"
        "        return 1\n    return 2\n"
    )


@pytest.mark.parametrize("kind", REFACTORINGS)
@pytest.mark.parametrize(
    "condition",
    [
        "a is None and b",
        "a is not None or a < b",
        "a in b and c",
        "not a and b < c",
        "not (a is None and b)",
        "isinstance(a, int) and b < c",
        "callable(a) or hasattr(b, 'x') or c",
        "three < 4 and a",
        "three and a",
        "(a is None or b is None) and c",
        "a is b is c",
        "a is b in c",
        "(a if b else c is None) if c else a",
    ],
)
def test_conditions_whose_operands_can_be_tested_twice(condition, kind):
    result, _ = named(program_with(condition), kind)

    assert not isinstance(result, Refused), result
    assert result.warnings == ()


@pytest.mark.parametrize("kind", REFACTORINGS)
@pytest.mark.parametrize(
    ("condition", "operand"),
    [
        ("a and b", "a"),
        ("a < 4 and b", "a < 4"),
        ("a is None and (b or c)", "b"),
        ("(a is None or b) and c", "b"),
        ("not (a and b)", "a"),
        ("a < b < c", "a < b < c"),
        ("one and a", "one"),
        ("a == 1 or b", "a == 1"),
        ("a.x and b", "a.x"),
        ("len(a) and b", "len(a)"),
        ("(a if b else c) and b", "a"),
    ],
)
def test_conditions_with_an_operand_that_may_notice(condition, operand, kind):
    program = program_with(condition)
    refused, _ = named(program, kind)
    accepted, _ = named(program, kind, allow_repeated_truth_tests=True)

    [reason] = refused.reasons
    assert reason.code == "truth-test-count-changes"
    assert f"`{operand}`" in reason.message
    assert "allowRepeatedTruthTests" in reason.suggestion
    assert [warning.code for warning in accepted.warnings] == ["truth-tested-again"]


@pytest.mark.parametrize("kind", REFACTORINGS)
@pytest.mark.parametrize(
    "prefix",
    [
        "isinstance = print\n",
        '__builtins__ = {"isinstance": print}\n',
        "def g():\n    global __builtins__\n    __builtins__ = {}\n",
        "def isinstance(a, b):\n    return a\n",
        "from other import *\n",
    ],
)
def test_a_builtin_that_may_be_something_else(prefix, kind):
    program = prefix + program_with("isinstance(a, int) and b")

    assert named(program, kind)[0].reasons[0].code in (
        "truth-test-count-changes",
        "star-import-may-bind-function-name",
    )


def test_the_option_that_was_not_needed_gives_no_warning():
    for condition in ("a is None and b", "a < b", "a"):
        for kind in REFACTORINGS:
            result, _ = named(
                program_with(condition), kind, allow_repeated_truth_tests=True
            )
            assert result.warnings == ()


class _Traced:
    def __init__(self, name, truth, log) -> None:
        self.name, self.truth, self.log = name, truth, log

    def __bool__(self) -> bool:
        self.log.append(self.name)
        return self.truth

    def __lt__(self, other) -> _Traced:
        return _Traced(f"{self.name} < {other.name}", self.truth, self.log)


def _random_condition(choose: random.Random, depth: int) -> str:
    kind = choose.random()
    if depth == 0 or kind < 0.25:
        atoms = ["a", "b", "a is b", "a is a", "not c", "a < b", "three", "not a", "c"]
        return choose.choice(atoms)
    parts = [
        f"({_random_condition(choose, depth - 1)})"
        for _ in range(choose.choice([2, 2, 3]))
    ]
    if kind < 0.35:
        return f"not {parts[0]}"
    if kind < 0.45:
        return f"{parts[0]} if {parts[1]} else {parts[0]}"
    return choose.choice([" and ", " or "]).join(parts)


def _trace(program: str, truths) -> tuple:
    log: list = []
    namespace: dict = {}
    exec(compile(program, "main.py", "exec"), namespace)
    arguments = [_Traced(name, truth, log) for name, truth in zip("abc", truths)]
    return namespace["f"](*arguments), log


@pytest.mark.parametrize("kind", REFACTORINGS)
@pytest.mark.parametrize("seed", range(120))
def test_random_conditions_test_the_same(seed, kind):
    program = program_with(_random_condition(random.Random(seed), 3))

    _, new_program = named(program, kind)

    if new_program is None:
        return
    for truths in itertools.product([True, False], repeat=3):
        assert _trace(new_program, truths) == _trace(program, truths), new_program
