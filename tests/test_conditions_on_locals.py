"""Introduce Empty Conditional and Replace Condition with Known Value: which conditions, and what is known where."""

from __future__ import annotations

import textwrap

import pytest

from riktigrefactor.introduce_empty_conditional import introduce_empty_conditional
from riktigrefactor.protocol import (
    IntroduceEmptyConditionalRequest,
    Position,
    Refused,
    ReplaceConditionWithKnownValueRequest,
)
from riktigrefactor.replace_condition_with_known_value import (
    replace_condition_with_known_value,
)
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace


def replaced(program: str, selection_pattern: str, *, allow: bool = True) -> str:
    """The value that takes the selection's place, or the code of the refusal."""
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", selection_pattern, True, workspace)
    result = replace_condition_with_known_value(
        ReplaceConditionWithKnownValueRequest(
            "main.py", location.start, location.end, allow, experimental=True
        ),
        workspace,
    )
    if isinstance(result, Refused):
        return result.reasons[0].code
    [edit] = result.edits
    return edit.new_text


def known_in_body(outer: str, repeat: str) -> str:
    program = (
        f"def f(x, y):\n    if {outer}:\n        if ({repeat}):\n            return 1\n"
    )
    return replaced(program, r"\n        if \((.*?)\):\n")


def known_in_else(outer: str, repeat: str) -> str:
    program = f"def f(x, y):\n    if {outer}:\n        pass\n    else:\n        if ({repeat}):\n            return 1\n"
    return replaced(program, r"\n        if \((.*?)\):\n")


@pytest.mark.parametrize(
    ("outer", "repeat", "value"),
    [
        ("x == 1", "x == 1", "True"),
        ("x == 1", "1 == x", "True"),
        ("x == 1", "x == True", "True"),
        ("x == 1", "x == 2", "False"),
        ("x == 1", "x != 2", "True"),
        ("x != 1", "x == 1", "False"),
        ("x != 1", "x == 2", "condition-not-known"),
        ("x is None", "x is True", "False"),
        ("x is None", "x == None", "condition-not-known"),
        ("not x == 1", "x != 1", "True"),
        ("x == 1 and y == 2", "y == 2", "True"),
        ("x == 1 or y == 2", "y == 2", "condition-not-known"),
        ("x == 1", "x == 1 and x != 2", "True"),
        ("x == 1", "x == 1 and y == 2", "condition-not-known"),
        ("x == 1", "y == 2 or x == 1", "True"),
        ("x == 1", "x == 1 or y.anything()", "True"),
        ("x == 1", "y.anything() or x == 1", "condition-not-supported"),
        ("x == 1", "x < 2", "condition-not-supported"),
        ("x == 1", "x == 1.0", "condition-not-supported"),
        ("x == 1", "y == 1", "condition-not-known"),
        ("x", "x", "truth-not-proven"),
    ],
)
def test_what_is_known_where_the_outer_condition_is_true(outer, repeat, value):
    assert known_in_body(outer, repeat) == value


@pytest.mark.parametrize(
    ("outer", "repeat", "value"),
    [
        ("x == 1", "x == 1", "False"),
        ("x == 1", "x != 1", "True"),
        ("x == 1", "x == 2", "condition-not-known"),
        ("x != 1", "x == 2", "False"),
        ("x == 1 or y == 2", "y == 2", "False"),
        ("x == 1 and y == 2", "y == 2", "condition-not-known"),
        ("not (x is None or y is None)", "x is None", "condition-not-known"),
        ("not (x is None and y is None)", "x is None", "True"),
    ],
)
def test_what_is_known_where_the_outer_condition_is_false(outer, repeat, value):
    assert known_in_else(outer, repeat) == value


def between(statements: str) -> str:
    """What replaces the last `x is None`, after the statements, in a branch where `x is None`."""
    body = textwrap.indent(textwrap.dedent(statements), "        ")
    program = f"def f(x, log):\n    if x is None:\n{body}\n    return log\n"
    return replaced(program, r"REPEAT = (x is None)")


@pytest.mark.parametrize(
    "statements",
    [
        "x = 1\nREPEAT = x is None",
        "x += 1\nREPEAT = x is None",
        "del x\nREPEAT = x is None",
        "import os as x\nREPEAT = x is None",
        "for x in log: pass\nREPEAT = x is None",
        "with log as x:\n    REPEAT = x is None",
        "try:\n    x = log()\nexcept ValueError:\n    REPEAT = x is None",
        "try:\n    log()\nexcept ValueError as x:\n    REPEAT = x is None",
        "try:\n    x = 1\nfinally:\n    REPEAT = x is None",
        "while log:\n    REPEAT = x is None\n    x = 1",
        "for a in log:\n    if a:\n        REPEAT = x is None\n    else:\n        x = a",
        "for a in log:\n    x = a\nelse:\n    REPEAT = x is None",
        "if log:\n    x = 1\nREPEAT = x is None",
    ],
)
def test_a_binding_that_may_run_in_between_is_refused(statements):
    assert between(statements) == "variable-may-change"


@pytest.mark.parametrize(
    "statements",
    [
        "REPEAT = x is None\nx = 1",
        "if log:\n    x = 1\nelse:\n    REPEAT = x is None",
        "if log:\n    x = 1\nelif log == 1:\n    x = 2\nelse:\n    REPEAT = x is None",
        "for a in log: log(x)\nREPEAT = x is None",
        "log.append(lambda: x)\nREPEAT = x is None",
        "try:\n    REPEAT = x is None\nexcept ValueError:\n    x = 1",
    ],
)
def test_a_binding_that_cannot_run_in_between_does_not_matter(statements):
    assert between(statements) == "True"


def introduced(condition: str, before: str = "", *, allow: bool = False) -> str:
    """The code of the refusal, or the condition as written in the program."""
    head = f"def f(x):\n{textwrap.indent(before, '    ')}"
    program = f"{head}    return 1\n"
    workspace = Workspace.from_texts(".", {"main.py": program})
    result = introduce_empty_conditional(
        IntroduceEmptyConditionalRequest(
            "main.py",
            Position(program.count("\n"), 5),
            condition,
            allow,
            experimental=True,
        ),
        workspace,
    )
    if isinstance(result, Refused):
        return result.reasons[0].code
    [edit] = result.edits
    return edit.new_text.splitlines()[0].strip()


@pytest.mark.parametrize(
    ("condition", "code"),
    [
        ("", "invalid-condition"),
        ("x is", "invalid-condition"),
        ("x is None # why", "invalid-condition"),
        ("x is None:\n        pass\n    if x is None", "invalid-condition"),
        ("(x is\nNone)", "invalid-condition"),
        ("x is None: return 2 #", "invalid-condition"),
        ("x()", "condition-not-supported"),
        ("x.name == 1", "condition-not-supported"),
        ("x == 1 == 1", "condition-not-supported"),
        ("x in (1, 2)", "condition-not-supported"),
        ("None is None", "condition-not-supported"),
        ("f is None", "variable-not-local"),
        ("z is None", "variable-not-local"),
        ("x == 1", "equality-not-proven"),
        ("x is None or x", "truth-not-proven"),
    ],
)
def test_a_condition_that_is_refused(condition, code):
    assert introduced(condition) == code


def test_a_condition_is_written_as_given():
    assert introduced("  (x) is None or  x == 1 ", allow=True) == (
        "if (x) is None or  x == 1:"
    )


@pytest.mark.parametrize(
    "before",
    [
        "for y in x: pass\n",
        "while x: y = 1\n",
        "if x: y = 1\n",
        "try: y = 1\nexcept ValueError: pass\n",
        "y = 1\ndel y\n",
    ],
)
def test_a_variable_that_may_be_unbound_is_refused(before):
    assert introduced("y is None", before) == "variable-may-be-unbound"
