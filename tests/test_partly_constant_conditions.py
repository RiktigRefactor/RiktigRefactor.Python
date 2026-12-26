"""Simplify Constant Condition where literals are only a part of the condition."""

from __future__ import annotations

import itertools
import random
import sys

import pytest

from riktigrefactor.protocol import (
    Refused,
    SimplifyConstantConditionRequest,
    Success,
)
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.simplify_constant_condition import simplify_constant_condition
from riktigrefactor.workspace import Workspace

needs_f_strings = pytest.mark.skipif(
    sys.version_info < (3, 6), reason="new in Python 3.6"
)


needs_assignment_expressions = pytest.mark.skipif(
    sys.version_info < (3, 8), reason="new in Python 3.8"
)


def _result(program: str):
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", r"^\s*(if)\b", False, workspace)
    request = SimplifyConstantConditionRequest(
        "main.py", location.start, experimental=True
    )
    return workspace, simplify_constant_condition(request, workspace)


def simplified(program: str) -> str:
    workspace, result = _result(program)
    if isinstance(result, Refused):
        return result.reasons[0].code
    return workspace.apply_edits(result.edits)["main.py"]


def shorter(condition: str) -> str:
    """The new condition with `if` and the colon, or the branch that is left, or the code of a refusal."""
    return simplified(f"if {condition}:\n    then()\nelse:\n    other()\n").replace(
        "\n    then()\nelse:\n    other()\n", ""
    )


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("True and a", "if a:"),
        ("a and True", "if a:"),
        ("False or a", "if a:"),
        ("a or False", "if a:"),
        ("a and True and b", "if a and b:"),
        ("True and a and b", "if a and b:"),
        ("a and b and True", "if a and b:"),
        ("1 == 1 and a", "if a:"),
        ("'' or a", "if a:"),
        ("5 and a", "if a:"),
        ("False and a", "other()\n"),
        ("True or a", "then()\n"),
        ("True and False and a", "other()\n"),
        ("not (True and a)", "if not a:"),
        ("not(True and a)", "if not a:"),
        ("not (True and (a or b))", "if not (a or b):"),
        ("not (True or a)", "other()\n"),
        ("(True and a) or b", "if a or b:"),
        ("(True and (a or b)) and c", "if (a or b) and c:"),
        ("True and (a or b)", "if a or b:"),
        ("c or (True and(a))or b", "if c or a or b:"),
        ("(False and a) or b", "if b:"),
        ("(True or a) and b", "if b:"),
        ("a and False and b", "if a and False:"),
        ("a or True or b or c", "if a or True:"),
        ("(True and a)", "if a:"),
        ("((True) and ((a)))", "if a:"),
        ("(True and\n    a)", "if a:"),
        ("(True and (a or\n    b))", "if (a or\n    b):"),
        ("(a and  # first\n    True and b)", "if a and b:"),
        ("(a and True and  # second\n    b)", "if (a and  # second\n    b):"),
        pytest.param(
            "True and (x := a)", "if x := a:", marks=needs_assignment_expressions
        ),
        pytest.param(
            "b and True and (x := a)",
            "if b and (x := a):",
            marks=needs_assignment_expressions,
        ),
        ("True and (a if b else c)", "if a if b else c:"),
        ("d or False or (a if b else c)", "if d or (a if b else c):"),
        ("True and (lambda: a)", "if lambda: a:"),
        ("True and f(a)[0].b", "if f(a)[0].b:"),
        ("True and [\n    a]", "if [\n    a]:"),
        ("True and a < b", "if a < b:"),
        ("a and True and (True and b)", "if a and b:"),
        ("a and (True and b and c)", "if a and (b and c):"),
        ("True and any(x for x in a)", "if any(x for x in a):"),
    ],
)
def test_what_is_left_of_a_condition(condition, expected):
    found = shorter(condition)

    if sys.version_info < (3, 7) and found == "truth-test-count-changes":
        pytest.skip("Python before 3.7 may test an operand another number of times")
    assert found == expected


@pytest.mark.parametrize(
    "condition",
    [
        "a",
        "a and b",
        "a and False",
        "a or True",
        "(a and False) or b",
        "(a and True) == b",
        "f(True and a)",
        "a if True else b",
        "(True and a) + b",
        "[True and a]",
        "a is True",
        "a == True",
        "x[a and True]",
        pytest.param("f'{True and a}'", marks=needs_f_strings),
        "(True and a).b",
        "(lambda: True and a)",
    ],
)
def test_what_literals_do_not_shorten(condition):
    assert shorter(condition) == "condition-not-constant"


def test_a_constant_part_that_raises():
    assert shorter("a and None < None") == "condition-raises"
    assert shorter("False and None < None") == "other()\n"


def test_no_space_after_the_keyword():
    assert simplified("if(True and a):\n    b()\n") == "if a:\n    b()\n"


def test_an_elif():
    program = "if a:\n    b()\nelif True and c:\n    d()\n"
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", "(elif)", False, workspace)
    result = simplify_constant_condition(
        SimplifyConstantConditionRequest("main.py", location.start, experimental=True),
        workspace,
    )
    assert isinstance(result, Success)
    assert workspace.apply_edits(result.edits)["main.py"] == (
        "if a:\n    b()\nelif c:\n    d()\n"
    )


def test_a_lost_comment_gives_a_warning():
    _, result = _result("if (True  # always\n    and a):\n    b()\n")

    assert [warning.code for warning in result.warnings] == ["comment-lost"]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        pytest.param(
            "if False and (x := a):\n        b()\n    return x",
            "dropped-code-changes-scopes",
            marks=needs_assignment_expressions,
        ),
        pytest.param(
            "if a or True or (x := a):\n        b()\n    return x",
            "dropped-code-changes-scopes",
            marks=needs_assignment_expressions,
        ),
        (
            "if False and (yield):\n        b()\n    return 1",
            "function-kind-would-change",
        ),
        (
            "if a and False and (yield):\n        b()\n    return 1",
            "function-kind-would-change",
        ),
    ],
)
def test_an_operand_that_never_runs_can_still_matter(body, code):
    assert simplified(f"def f(a):\n    {body}\n") == code


def test_the_only_super_of_a_class():
    program = (
        "class C:\n    def f(self):\n        if False and super():\n            pass\n"
    )

    assert simplified(program) == "class-cell-would-change"


class _Traced:
    def __init__(self, name: str, truth: bool, log: list[str]) -> None:
        self.name, self.truth, self.log = name, truth, log

    def __bool__(self) -> bool:
        self.log.append(self.name)
        return self.truth


def _random_condition(choose: random.Random, depth: int) -> str:
    kind = choose.random()
    if depth == 0 or kind < 0.2:
        return choose.choice(
            ["True", "False", "1 == 2", "None", "'x'", "r('a')", "r('b')", "r('c')"]
        )
    if kind < 0.35:
        return f"not {_operand(choose, depth)}"
    operator = choose.choice([" and ", " or "])
    count = choose.choice([2, 2, 3, 4])
    return operator.join(_operand(choose, depth) for _ in range(count))


def _operand(choose: random.Random, depth: int) -> str:
    text = _random_condition(choose, depth - 1)
    return f"({text})" if " " in text else text


def _trace(program: str, truths: dict[str, bool]) -> list[str]:
    log: list[str] = []

    def read(name: str) -> _Traced:
        log.append(f"read {name}")
        return _Traced(name, truths[name], log)

    exec(
        compile(program, "main.py", "exec"),
        {"r": read, "log": log},
    )
    return log


@pytest.mark.parametrize("seed", range(150))
def test_random_conditions_read_and_test_the_same(seed):
    condition = _random_condition(random.Random(seed), 3)
    program = (
        f"if {condition}:\n    log.append('then')\nelse:\n    log.append('else')\n"
    )

    new_program = simplified(program)

    if new_program in ("condition-not-constant", "truth-test-count-changes"):
        return
    for truths in itertools.product([True, False], repeat=3):
        named = dict(zip("abc", truths))
        assert _trace(new_program, named) == _trace(program, named), new_program
