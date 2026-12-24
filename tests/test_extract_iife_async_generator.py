"""Whether a `yield` makes the function around it an async generator, in which the call cannot be returned."""

from __future__ import annotations

import ast
from types import SimpleNamespace

import pytest

from riktigrefactor.extract_iife import Extraction


def a_yield_at(function: ast.AsyncFunctionDef, place: str) -> None:
    """Python 3.8 and later cannot parse a `yield` inside a comprehension, so the tree gets one after parsing."""
    comprehension = function.body[0].value
    element_field = "value" if isinstance(comprehension, ast.DictComp) else "elt"
    new_yield = ast.Yield(value=None)
    if place == "element":
        setattr(comprehension, element_field, new_yield)
    elif place == "condition":
        comprehension.generators[0].ifs = [new_yield]
    elif place == "later-iterable":
        comprehension.generators[1].iter = new_yield
    else:
        comprehension.generators[0].iter = new_yield


@pytest.mark.parametrize(
    "comprehension",
    [
        "[a for a in b for c in d]",
        "{a for a in b for c in d}",
        "{a: a for a in b for c in d}",
        "(a for a in b for c in d)",
    ],
)
@pytest.mark.parametrize(
    "place, is_in_the_function",
    [
        ("element", False),
        ("condition", False),
        ("later-iterable", False),
        ("first-iterable", True),
    ],
)
def test_only_the_first_iterable_of_a_comprehension_yields_for_the_function(
    comprehension, place, is_in_the_function
):
    """Up to Python 3.7, a `yield` in the rest of a comprehension makes the comprehension a generator."""
    function = ast.parse(
        "async def f():\n    " + comprehension + "\n    return 5\n"
    ).body[0]
    a_yield_at(function, place)

    extraction = SimpleNamespace(scope_node=function)

    assert Extraction.is_in_an_async_generator(extraction) is is_in_the_function
