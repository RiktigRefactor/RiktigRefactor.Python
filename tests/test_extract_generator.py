"""Extract Generator: which selections yield from the function itself."""

import ast
import sys

import pytest

from riktigrefactor.extract_generator import (
    ExtractGeneratorCodes,
    _yields,
    extract_generator,
)
from riktigrefactor.protocol import ExtractGeneratorRequest, Position, Refused
from riktigrefactor.workspace import Workspace


@pytest.mark.parametrize(
    ("statement", "yields_from_the_function"),
    [
        ("print((yield 1))", True),
        ("print([x for x in (yield 1)])", True),
        ("print([(yield x) for x in items])", False),
        ("print({(yield x) for x in items})", False),
        ("print({x: (yield x) for x in items})", False),
        ("print(list((yield x) for x in items))", False),
        ("print([x for x in items if (yield x)])", False),
        ("print([y for x in items for y in (yield x)])", False),
        ("print([x for x in [y for y in (yield 1)]])", True),
    ],
)
def test_a_yield_of_a_comprehension_is_not_one_of_the_function(
    statement, yields_from_the_function
):
    """Python 3.7 accepts `yield` in a comprehension, which then is a generator of its own; only the first iterable is
    evaluated by the function.
    """
    assert _yields(ast.parse(statement).body) == yields_from_the_function


@pytest.mark.skipif(
    sys.version_info >= (3, 8), reason="Python 3.8 has no `yield` in a comprehension"
)
def test_a_selection_whose_only_yield_is_in_a_comprehension_is_refused():
    """The statement makes a generator, which `yield from` of the extracted function would not give."""
    text = """\
def numbers(items):
    yield 0
    made = [(yield item) for item in items]
    yield list(made)


assert list(numbers([1, 2])) == [0, [1, 2]]
"""
    exec(compile(text, "main.py", "exec"), {})
    workspace = Workspace.from_texts("/project", {"main.py": text})

    result = extract_generator(
        ExtractGeneratorRequest(
            "main.py", Position(3, 5), Position(3, 44), experimental=True
        ),
        workspace,
    )

    assert isinstance(result, Refused)
    assert result.reasons[0].code == ExtractGeneratorCodes.NO_YIELD_IN_SELECTION
