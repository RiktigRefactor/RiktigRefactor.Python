"""The ways that Python calls a method of the workspace with keywords that the program spells elsewhere (see outside_callers.py).

Each is checked on the running Python: a class records the keywords that its methods get, and the program uses it the way
that the protocol says.
"""

from __future__ import annotations

import copy
import copyreg
import pickle
import sys
import types

import pytest

from riktigrefactor.outside_callers import (
    FUNCTIONS_CREATING_A_CLASS_WITH_KEYWORDS,
    METHODS_CALLED_WITH_THE_KEYWORDS_OF_THEIR_CALLER,
    METHODS_GETTING_THE_KEYWORDS_OF_A_CLASS_CREATION,
    METHODS_GIVING_KEYWORDS_FOR_NEW,
    NAMES_GIVING_KEYWORDS_FOR_NEW,
)


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_the_functions_creating_a_class_with_keywords_pass_them_to_init_subclass() -> (
    None
):
    assert {
        "types.new_class",
        "types.prepare_class",
    } == FUNCTIONS_CREATING_A_CLASS_WITH_KEYWORDS
    got = []

    class Base:
        def __init_subclass__(cls, **keywords: object) -> None:
            got.append(keywords)

    type("A", (Base,), {}, flag=1)
    types.new_class("B", (Base,), {"flag": 2})

    assert got == [{"flag": 1}, {"flag": 2}]
    assert {"__init_subclass__"} == METHODS_GETTING_THE_KEYWORDS_OF_A_CLASS_CREATION


def _class_giving_keywords_by(protocol: str) -> type:
    class Made:
        got: list[dict[str, object]] = []

        def __new__(cls, **keywords: object) -> Made:
            Made.got.append(keywords)
            return super().__new__(cls)

    if protocol == "__getnewargs_ex__":
        Made.__getnewargs_ex__ = lambda self: ((), {"x": 1})
    elif protocol == "__reduce__":
        Made.__reduce__ = lambda self: (copyreg.__newobj_ex__, (Made, (), {"x": 1}))
    else:
        Made.__reduce_ex__ = lambda self, version: (
            copyreg.__newobj_ex__,
            (Made, (), {"x": 1}),
        )
    return Made


@pytest.mark.parametrize("protocol", sorted(METHODS_GIVING_KEYWORDS_FOR_NEW))
def test_copy_passes_the_keywords_that_the_protocol_gives_to_new(protocol: str) -> None:
    made = _class_giving_keywords_by(protocol)

    copy.copy(made())

    assert made.got == [{}, {"x": 1}]


class Pickled:
    got: list[dict[str, object]] = []

    def __new__(cls, **keywords: object) -> Pickled:
        Pickled.got.append(keywords)
        return super().__new__(cls)

    def __getnewargs_ex__(self) -> tuple[tuple[()], dict[str, object]]:
        return (), {"x": 1}


def test_pickle_passes_the_keywords_of_getnewargs_ex_to_new() -> None:
    protocol = 2 if sys.version_info >= (3, 6) else 4
    pickle.loads(pickle.dumps(Pickled(), protocol))

    assert Pickled.got == [{}, {"x": 1}]
    assert "__newobj_ex__" in NAMES_GIVING_KEYWORDS_FOR_NEW


@pytest.mark.skipif(
    sys.version_info < (3, 13), reason="copy.replace is new in Python 3.13"
)
def test_copy_replace_passes_the_keywords_of_its_caller() -> None:
    got = []

    class Made:
        def __replace__(self, **keywords: object) -> Made:
            got.append(keywords)
            return self

    copy.replace(Made(), x=1)

    assert got == [{"x": 1}]
    assert {"__replace__"} == METHODS_CALLED_WITH_THE_KEYWORDS_OF_THEIR_CALLER
