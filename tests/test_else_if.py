"""Collapse Else-If and Expand Else-If: the layouts, and that each gives back what the other took."""

from __future__ import annotations

import ast
import textwrap

import pytest

from riktigrefactor.collapse_else_if import collapse_else_if
from riktigrefactor.expand_else_if import expand_else_if
from riktigrefactor.protocol import (
    CollapseElseIfRequest,
    ExpandElseIfRequest,
    Refused,
)
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace


def _run(run, request_class, program: str, pattern: str) -> str:
    """The new program, or the code of the refusal."""
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", pattern, False, workspace)
    result = run(request_class("main.py", location.start, experimental=True), workspace)
    if isinstance(result, Refused):
        return result.reasons[0].code
    assert result.warnings == ()
    new_program = workspace.apply_edits(result.edits)["main.py"]
    assert ast.dump(ast.parse(new_program)) == ast.dump(ast.parse(program))
    return new_program


def collapsed(program: str, pattern: str = "(else):") -> str:
    return _run(collapse_else_if, CollapseElseIfRequest, program, pattern)


def expanded(program: str, pattern: str = "(elif)") -> str:
    return _run(expand_else_if, ExpandElseIfRequest, program, pattern)


NESTED = """\
if a:
    x = 1
else:
    if b:
        x = 2
"""
CHAINED = """\
if a:
    x = 1
elif b:
    x = 2
"""


def test_each_is_the_inverse_of_the_other():
    assert collapsed(NESTED) == CHAINED
    assert expanded(CHAINED) == NESTED


def test_the_cursor_can_be_on_the_inner_if():
    assert collapsed(NESTED, r"else:\n    (if)") == CHAINED


@pytest.mark.parametrize(
    ("nested", "chained"),
    [
        pytest.param(
            NESTED + "    else:\n        x = 3\n",
            CHAINED + "else:\n    x = 3\n",
            id="else of the inner if",
        ),
        pytest.param(
            NESTED + "    elif c:\n        x = 3\n    else:\n        x = 4\ny = 5\n",
            CHAINED + "elif c:\n    x = 3\nelse:\n    x = 4\ny = 5\n",
            id="inner chain",
        ),
        pytest.param(
            NESTED[:-1], CHAINED[:-1], id="no line break at the end of the file"
        ),
        pytest.param(
            NESTED.replace("\n", "\r\n"),
            CHAINED.replace("\n", "\r\n"),
            id="Windows line breaks",
        ),
        pytest.param(
            NESTED.replace("    ", "\t"), CHAINED.replace("    ", "\t"), id="tabs"
        ),
        pytest.param(
            NESTED.replace("    ", "  "), CHAINED.replace("    ", "  "), id="two spaces"
        ),
        pytest.param(
            NESTED + "        # about b\n    # after the if\n\n# outside\n",
            CHAINED + "    # about b\n# after the if\n\n# outside\n",
            id="comments below",
        ),
        pytest.param(
            NESTED.replace("x = 2", 'x = """\n    two\n"""'),
            CHAINED.replace("x = 2", 'x = """\n    two\n"""'),
            id="string over several lines",
        ),
        pytest.param(
            NESTED.replace("if b:", "if (b and\n            c):"),
            CHAINED.replace("elif b:", "elif (b and\n        c):"),
            id="condition over several lines",
        ),
        pytest.param(
            NESTED.replace("if b:\n        x = 2", "if b: x = 2"),
            CHAINED.replace("elif b:\n    x = 2", "elif b: x = 2"),
            id="body on the line of its header",
        ),
        pytest.param(
            NESTED.replace("else:", "# above\nelse:"),
            CHAINED.replace("elif", "# above\nelif"),
            id="comment above",
        ),
        pytest.param(
            "if a: x = 1\nelse:\n    if b: x = 2\n",
            "if a: x = 1\nelif b: x = 2\n",
            id="every body on the line of its header",
        ),
        pytest.param(
            textwrap.indent(NESTED, "    ").replace(
                "    if a", "while y:\n    if a", 1
            ),
            textwrap.indent(CHAINED, "    ").replace(
                "    if a", "while y:\n    if a", 1
            ),
            id="in a block",
        ),
    ],
)
def test_layouts(nested, chained):
    assert collapsed(nested, r"\n[ \t]*(else):(?:\r)?\n[ \t]+if") == chained
    if "after the if" in nested:
        return  # the comment after the inner if is then a comment after the chain
    assert expanded(chained, "(elif) ?[(]?b") == nested


def test_comments_after_the_else_go_above_the_elif():
    nested = NESTED.replace("else:\n", "else:  # otherwise\n    # maybe b\n\n")

    assert collapsed(nested) == CHAINED.replace("elif", "# otherwise\n# maybe b\nelif")


def test_a_clause_in_the_middle_takes_the_later_clauses_with_it():
    chain = CHAINED + "elif c:\n    x = 3\nelse:\n    x = 4\n"

    assert expanded(chain, "(elif) c") == (
        CHAINED + "else:\n    if c:\n        x = 3\n    else:\n        x = 4\n"
    )


@pytest.mark.parametrize(
    ("program", "pattern"),
    [
        (NESTED + "    y = 1\n", "(else):"),
        (NESTED.replace("    if b", "    y = 1\n    if b"), "(else):"),
        ("for a in b:\n    pass\nelse:\n    if a:\n        pass\n", "(else):"),
        ("while a:\n    pass\nelse:\n    if a:\n        pass\n", "(else):"),
        (
            "try:\n    pass\nexcept E:\n    pass\nelse:\n    if a:\n        pass\n",
            "(else):",
        ),
        ("if a:\n    pass\nelse:\n    pass\n", "(else):"),
        ("x = 1 if a else 2\n", "(else)"),
        (NESTED, "(if) a"),
        (CHAINED, "(elif)"),
    ],
)
def test_what_is_not_an_else_with_only_an_if(program, pattern):
    assert collapsed(program, pattern) == "not-an-else-with-an-if"


@pytest.mark.parametrize(
    ("program", "pattern"), [(NESTED, "(else)"), (CHAINED, "(if) a")]
)
def test_what_is_not_an_elif(program, pattern):
    assert expanded(program, pattern) == "not-an-elif"


@pytest.mark.parametrize(
    "program",
    [
        NESTED.replace("    if b:", "\f    if b:"),
        NESTED.replace("        x = 2", "        \f x = 2").replace(
            " \f x", "\f        x"
        ),
    ],
)
def test_a_form_feed_in_the_indentation_is_refused(program):
    ast.parse(program)

    assert collapsed(program) == "if-layout-not-supported"
