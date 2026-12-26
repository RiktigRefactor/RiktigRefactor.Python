"""Remove Empty Conditional: which clauses go away, the layouts, and the conditions that may."""

from __future__ import annotations

import sys

import pytest

from riktigrefactor.introduce_empty_conditional import introduce_empty_conditional
from riktigrefactor.protocol import (
    IntroduceEmptyConditionalRequest,
    Refused,
    RemoveEmptyConditionalRequest,
    Result,
)
from riktigrefactor.remove_empty_conditional import remove_empty_conditional
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace


def _result(program: str, pattern: str, **options: bool) -> tuple[Workspace, Result]:
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", pattern, False, workspace)
    request = RemoveEmptyConditionalRequest(
        "main.py", location.start, experimental=True, **options
    )
    return workspace, remove_empty_conditional(request, workspace)


def removed(program: str, pattern: str = "(if) x is None", **options: bool) -> str:
    workspace, result = _result(program, pattern, **options)
    if isinstance(result, Refused):
        return result.reasons[0].code
    return workspace.apply_edits(result.edits)["main.py"]


def in_function(statements: str) -> str:
    lines = statements.splitlines(keepends=True)
    return "def f(x, y):\n" + "".join(
        "    " + line if line.strip() else line for line in lines
    )


CHAIN = """\
if x is None:
    pass
elif x is True:
    pass
else:
    pass
return 1
"""


@pytest.mark.parametrize(
    ("before", "pattern", "after"),
    [
        (CHAIN, "(if) x is None", "return 1\n"),
        (CHAIN, "(elif)", "if x is None:\n    pass\nreturn 1\n"),
        (CHAIN, "(else)", CHAIN.replace("else:\n    pass\n", "")),
        ("if x is None:\n    pass\n", "(if)", "pass\n"),
        ("if x is None:\n    pass", "(if)", "pass"),
        ("if x is None: pass\nelse: pass\nreturn 1\n", "(if)", "return 1\n"),
        (
            "if x is None:\n    y()\nelse:\n    pass\n",
            "(else)",
            "if x is None:\n    y()\n",
        ),
        (
            "if x is None:\n    y()\nelif x is True:\n    pass\n",
            "(elif)",
            "if x is None:\n    y()\n",
        ),
        (
            "for x in y:\n    if x is None:\n        pass\n",
            "(if)",
            "for x in y:\n    pass\n",
        ),
        (
            "if y:\n    y()\nelse:\n    if x is None:\n        pass\n",
            r"(if) x",
            "if y:\n    y()\nelse:\n    pass\n",
        ),
        (
            "y()\nif x is None:\n    pass; pass\n# about the return\nreturn 1\n",
            "(if)",
            "y()\n# about the return\nreturn 1\n",
        ),
        (
            "if (x is None and\n        x is not True):\n    pass\ny()\n",
            "(if)",
            "y()\n",
        ),
    ],
)
def test_what_goes_away(before, pattern, after):
    assert removed(in_function(before), pattern) == in_function(after)


@pytest.mark.parametrize(
    ("statements", "pattern"),
    [
        (CHAIN.replace("else:\n    pass", "else:\n    y()"), "(if) x is None"),
        (CHAIN.replace("else:\n    pass", "else:\n    y()"), "(elif)"),
        (CHAIN.replace("else:\n    pass", "else:\n    y()"), "(else)"),
        ("if x is None:\n    y()\n", "(if)"),
        ("if x is None:\n    ...\n", "(if)"),
        ("if x is None:\n    'text'\n", "(if)"),
        ("if x is None:\n    pass\n    y()\n", "(if)"),
        ("if x is None:\n    pass\nelse:\n    if y:\n        y()\n", "(if) x"),
    ],
)
def test_a_branch_that_does_something(statements, pattern):
    assert removed(in_function(statements), pattern) == "branch-not-empty"


@pytest.mark.parametrize(
    "statements", ["for x in y:\n    pass\nelse:\n    pass\n", "x = 1 if y else 2\n"]
)
def test_the_else_of_something_else(statements):
    assert removed(in_function(statements), "(else)") == "not-an-if-statement"


@pytest.mark.parametrize(
    ("condition", "code"),
    [
        ("x", "truth-not-proven"),
        ("x == 1", "equality-not-proven"),
        ("x.a", "condition-not-supported"),
        ("x.a > 0", "condition-not-supported"),
        ("x()", "condition-not-supported"),
        ("z is None", "variable-not-local"),
        ("1 / 0", "condition-not-supported"),
    ],
)
def test_a_condition_that_may_do_something(condition, code):
    program = in_function(f"if {condition}:\n    pass\nreturn 1\n")

    assert removed(program, "(if)") == code
    assert removed(program, "(if)", allow_fewer_evaluations=True) == in_function(
        "return 1\n"
    )


def test_a_variable_that_may_be_unassigned():
    program = in_function("if x:\n    z = 1\nif z is None:\n    pass\n")

    assert removed(program, "(if) z") == "variable-may-be-unbound"


def test_the_options_that_were_not_needed_give_no_warning():
    program = in_function(CHAIN)
    options = {
        "allow_custom_equality": True,
        "allow_unproven_boolean": True,
        "allow_fewer_evaluations": True,
    }

    assert _result(program, "(if) x is None", **options)[1].warnings == ()


@pytest.mark.parametrize(
    ("condition", "option", "warning"),
    [
        ("x == 1", "allow_custom_equality", "custom-equality-assumed"),
        ("x", "allow_unproven_boolean", "boolean-assumed"),
        ("x.a", "allow_unproven_boolean", "boolean-assumed"),
        ("x.a > 0", "allow_fewer_evaluations", "fewer-evaluations"),
    ],
)
def test_each_option_has_a_warning(condition, option, warning):
    program = in_function(f"if {condition}:\n    pass\n")
    [found] = _result(program, "(if)", **{option: True})[1].warnings

    assert found.code == warning


@pytest.mark.parametrize(
    ("statements", "code"),
    [
        pytest.param(
            "if (z := x):\n    pass\nreturn z\n",
            "dropped-code-changes-scopes",
            marks=pytest.mark.skipif(
                sys.version_info < (3, 8), reason="new in Python 3.8"
            ),
        ),
        ("if (yield):\n    pass\nreturn x\n", "function-kind-would-change"),
        ("if x is None:\n    pass\n'text'\n", "docstring-would-change"),
    ],
)
def test_what_no_option_lifts(statements, code):
    assert (
        removed(in_function(statements), "(if)", allow_fewer_evaluations=True) == code
    )


def test_a_lost_comment_gives_a_warning():
    program = in_function("if x is None:  # nothing\n    pass\n")

    assert [w.code for w in _result(program, "(if)")[1].warnings] == ["comment-lost"]


def test_it_takes_back_what_introduce_empty_conditional_wrote():
    program = in_function("y()\nif y:\n\treturn 1\n")
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", "(if)", False, workspace)
    result = introduce_empty_conditional(
        IntroduceEmptyConditionalRequest(
            "main.py", location.start, "x is None", experimental=True
        ),
        workspace,
    )
    introduced = workspace.apply_edits(result.edits)["main.py"]

    assert removed(introduced) == program
