"""Extract Generator: which selections yield from the function itself."""

import ast

import pytest

from riktigrefactor.extract_generator import _yields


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
