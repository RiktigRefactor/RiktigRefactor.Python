"""Which parentheses a refactoring writes around an expression in its new place."""

from __future__ import annotations

import pytest

from riktigrefactor.inline_variable import inline_variable
from riktigrefactor.protocol import (
    InlineVariableRequest,
    Position,
    Success,
)
from riktigrefactor.workspace import Workspace


def refactored(refactoring, request_class, line: int, program: str) -> str:
    workspace = Workspace.from_texts("/workspace", {"main.py": program})
    request = request_class("main.py", Position(line, 5), experimental=True)
    result = refactoring(request, workspace)
    assert isinstance(result, Success), result
    return workspace.apply_edits(result.edits)["main.py"]


@pytest.mark.parametrize(
    ("value", "statement", "expected"),
    [
        ("a - b", "return f(x)", "return f(a - b)"),
        ("a - b", "return f(key=x)", "return f(key=(a - b))"),
        ("a - b", "return N[x]", "return N[a - b]"),
        ("a - b", "return x > 0", "return (a - b) > 0"),
        ("a - b", "return x * 2", "return (a - b) * 2"),
        ("a - b", "return x.real", "return (a - b).real"),
        ("a - b", "return f((x))", "return f((a - b))"),
        ("(a - b)", "return f(x)", "return f(a - b)"),
        ("(a - b)", "return x * 2", "return (a - b) * 2"),
        ("a.b", "return x.c", "return a.b.c"),
        ("a - b", "if x:\n        return 1", "if a - b:\n        return 1"),
        ("(a\n        - b)", "return f(x)", "return f((a\n        - b))"),
        ("f(\n        a\n    )", "return f(x)", "return f((f(\n        a\n    )))"),
        ("a if b else N", "return x or b", "return (a if b else N) or b"),
        ("lambda: a", "return f(x, b)", "return f((lambda: a), b)"),
        ("a, b", "return x", "return a, b"),
        ("a, b", "return N[x]", "return N[(a, b)]"),
        ("a, b", "return f(x)", "return f((a, b))"),
        ("-1", "return x ** 2", "return (-1) ** 2"),
        ("-1", "return f(x, x)", "return f((-1), (-1))"),
        ("1", "return x.real", "return (1).real"),
    ],
)
def test_inlined_value_has_no_parentheses_where_it_plainly_needs_none(
    value, statement, expected
):
    program = f"def run(f, N, a, b):\n    x = {value}\n    {statement}\n"
    assert (
        refactored(inline_variable, InlineVariableRequest, 2, program)
        == f"def run(f, N, a, b):\n    {expected}\n"
    )
