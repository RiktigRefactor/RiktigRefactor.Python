"""Chain Exclusive Ifs: what may change the variable, and the option allowCustomEquality."""

from __future__ import annotations

import sys
import textwrap

import pytest

from riktigrefactor.chain_exclusive_ifs import chain_exclusive_ifs
from riktigrefactor.protocol import (
    ChainExclusiveIfsRequest,
    Position,
    Refused,
    Success,
)
from riktigrefactor.workspace import Workspace


def chain(program: str, *, allow_custom_equality: bool = False):
    """Chains the first `if` of the program with the next one; gives the result and the new program."""
    lines = program.splitlines()
    line = next(i for i, text in enumerate(lines, 1) if text.strip().startswith("if "))
    column = lines[line - 1].index("if") + 1
    workspace = Workspace.from_texts(".", {"main.py": program})
    result = chain_exclusive_ifs(
        ChainExclusiveIfsRequest(
            "main.py",
            Position(line, column),
            allow_custom_equality,
            experimental=True,
        ),
        workspace,
    )
    if isinstance(result, Refused):
        return result, None
    assert isinstance(result, Success)
    return result, workspace.apply_edits(result.edits)["main.py"]


def refusal_code(program: str, **options: bool) -> str | None:
    result, _ = chain(program, **options)
    return result.reasons[0].code if isinstance(result, Refused) else None


def function(*, before: str = "", first_body: str = "pass", after: str = "") -> str:
    """A function that takes any value, so that only the option can chain its ifs."""
    parts = [
        "def f(state, log):\n",
        textwrap.indent(before + "\n", "    "),
        "    if state == 1:\n",
        textwrap.indent(first_body + "\n", "        "),
        "    if state == 2:\n        log.append(2)\n",
        textwrap.indent(after + "\n", "    "),
    ]
    return "".join(parts)


@pytest.mark.parametrize(
    "first_body",
    [
        "state = 2",
        "state += 1",
        "del state",
        "for state in (2,): pass",
        "for a, (b, *state) in log: pass",
        "with log as state: pass",
        "try: pass\nexcept ValueError as state: pass",
        "import os as state",
        "def state(): pass",
        "class state: pass",
        "if log: state = 2",
    ],
)
def test_a_body_that_binds_the_variable_is_refused(first_body):
    program = function(first_body=first_body)
    assert refusal_code(program, allow_custom_equality=True) == "variable-may-change"


@pytest.mark.skipif(sys.version_info < (3, 8), reason="new in Python 3.8")
@pytest.mark.parametrize(
    ("before", "first_body"),
    [
        ("", "log.append(state := 2)"),
        ("", "[state := x for x in log]"),
        ("later = (state := x for x in log)", "next(later)"),
        ("later = [(state := x for x in log)]", "next(later[0])"),
    ],
)
def test_an_assignment_expression_is_refused(before, first_body):
    program = function(before=before, first_body=first_body)
    assert refusal_code(program, allow_custom_equality=True) == "variable-may-change"


@pytest.mark.skipif(sys.version_info < (3, 10), reason="new in Python 3.10")
@pytest.mark.parametrize(
    "pattern", ["state", "[*state]", "{**state}", "int() as state"]
)
def test_a_match_capture_is_refused(pattern):
    program = function(first_body="match log:\n    case " + pattern + ": pass")
    assert refusal_code(program, allow_custom_equality=True) == "variable-may-change"


@pytest.mark.parametrize(
    "before",
    [
        "def change():\n    nonlocal state\n    state = 2",
        "class Change:\n    nonlocal state\n    state = 2",
        "def change():\n    nonlocal state\n    del state",
    ],
)
def test_a_nested_scope_that_binds_the_variable_is_refused(before):
    program = function(before=before)
    assert refusal_code(program, allow_custom_equality=True) == "variable-may-change"


def test_a_deletion_anywhere_in_the_function_is_refused():
    program = function(after="del state")
    assert refusal_code(program, allow_custom_equality=True) == "variable-may-change"


@pytest.mark.parametrize(
    "first_body",
    [
        "exec('state = 2')",
        "locals()['state'] = 2",
        "read.__closure__[0].cell_contents = 2",
        "sys._getframe().f_locals['state'] = 2",
        "sys.settrace(log)",
    ],
)
def test_code_that_can_reach_the_variable_by_its_spelling_is_refused(first_body):
    program = "import sys\n" + function(
        before="def read(): return state", first_body=first_body
    )
    code = refusal_code(program, allow_custom_equality=True)
    assert code == "dynamic-access-possible"


@pytest.mark.parametrize(
    "first_body",
    [
        "log.append([state for state in (2, 3)])",
        "log.append((lambda state=2: state)())",
        "class Other:\n    state = 2",
        "def other(state):\n    state = 2",
    ],
)
def test_another_variable_with_the_same_name_does_not_matter(first_body):
    program = function(first_body=first_body)
    assert refusal_code(program, allow_custom_equality=True) is None


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("1", "True"),
        ("0", "False"),
        ("0", "-0"),
        ("16", "0x10"),
        ("'ab'", "'a' 'b'"),
        ("None", "None"),
    ],
)
def test_equal_literals_are_refused(first, second):
    program = "def f(x):\n    if x == {}: pass\n    if x == {}: pass\n"
    code = refusal_code(program.format(first, second), allow_custom_equality=True)
    assert code == "conditions-not-exclusive"


@pytest.mark.parametrize(
    "condition",
    [
        "x == 1.0",
        "x == b'a'",
        "x == 1j",
        "x == ...",
        "x == (1,)",
        "x == ~1",
        "x != 1",
        "x is None",
        "x in (1, 3)",
        "x == 1 == 1",
        "x == 1 and x",
        "x[0] == 1",
        "x == y",
    ],
)
def test_other_conditions_are_refused(condition):
    program = "def f(x, y):\n    if x == 2: pass\n    if " + condition + ": pass\n"
    code = refusal_code(program, allow_custom_equality=True)
    assert code == "condition-not-supported"


THREE_IFS = """\
def f():
    x = 2
    if x == 1:
        y = "a"
    if x == 2:
        y = "b"
    if x == 3:
        y = "c"
    return y
"""


def test_three_statements_are_chained_in_two_steps():
    _, once = chain(THREE_IFS)
    _, twice = chain(once)
    assert once == THREE_IFS.replace("if x == 2", "elif x == 2")
    assert twice == once.replace("if x == 3", "elif x == 3")


CUSTOM_EQUALITY = """\
class Anything:
    def __eq__(self, other):
        return True


def f(x):
    ran = []
    if x == 1:
        ran.append(1)
    if x == 2:
        ran.append(2)
    return ran
"""


def what_f_does(program: str) -> list[int]:
    names = {}
    exec(program, names)
    return names["f"](names["Anything"]())


def test_the_refusal_of_a_parameter_suggests_the_option():
    result, _ = chain(CUSTOM_EQUALITY)
    [reason] = result.reasons
    assert reason.code == "equality-not-proven"
    assert "allowCustomEquality" in reason.suggestion


def test_with_the_option_custom_equality_changes_behavior_and_a_warning_says_so():
    result, new_program = chain(CUSTOM_EQUALITY, allow_custom_equality=True)
    [warning] = result.warnings
    assert warning.code == "custom-equality-assumed"
    assert warning.location.start == Position(8, 8)
    assert what_f_does(CUSTOM_EQUALITY) == [1, 2]
    assert what_f_does(new_program) == [1]


def test_there_is_no_warning_when_the_equality_is_proven():
    result, _ = chain(THREE_IFS, allow_custom_equality=True)
    assert result.warnings == ()
