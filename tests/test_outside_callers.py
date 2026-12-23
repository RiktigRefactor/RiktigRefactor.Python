"""Each standard decorator that Rename trusts adds no caller that passes keywords of its own (see outside_callers.py).

Each one is taken from the running Python, given a function that records how it is called, and used the way a program uses
it: every call that reaches the function must be one that the program made itself, or one without keywords.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
from collections.abc import Callable
from typing import Any, Dict, Tuple

import pytest

from riktigrefactor.outside_callers import STANDARD_DECORATORS_THAT_ADD_NO_CALLER

Call = Tuple[Tuple[object, ...], Dict[str, object]]


def _decorator(path: str) -> Callable:
    module, _, name = path.rpartition(".")
    decorator = getattr(importlib.import_module(module), name)
    if path == "functools.lru_cache" and sys.version_info < (3, 8):
        return decorator()
    return decorator


def _recorder(calls: list[Call]) -> Callable:
    def function(*args: object, **kwargs: object) -> object:
        calls.append((args, kwargs))
        return 1

    return function


def _calls_of_a_function(decorate: Callable) -> tuple[list[Call], list[Call]]:
    calls: list[Call] = []
    decorated = decorate(_recorder(calls))
    try:
        decorated(1, size=2)
    except (
        NotImplementedError
    ):  # typing.overload gives back a function that never calls it
        pass
    return calls, [((1,), {"size": 2})]


def _calls_of_a_context_manager(decorate: Callable) -> tuple[list[Call], list[Call]]:
    calls: list[Call] = []

    def generator(*args: object, **kwargs: object):
        calls.append((args, kwargs))
        yield

    with decorate(generator)(1, size=2):
        pass
    return calls, [((1,), {"size": 2})]


def _calls_of_an_async_context_manager(
    decorate: Callable,
) -> tuple[list[Call], list[Call]]:
    calls: list[Call] = []
    names: dict[str, Any] = {"calls": calls}
    # Python 3.5 cannot parse an asynchronous generator.
    exec(
        "async def generator(*args, **kwargs):\n"
        "    calls.append((args, kwargs))\n"
        "    yield",
        names,
    )
    generator = names["generator"]

    async def use() -> None:
        async with decorate(generator)(1, size=2):
            pass

    asyncio.run(use())
    return calls, [((1,), {"size": 2})]


def _calls_of_a_method(decorate: Callable) -> tuple[list[Call], list[Call]]:
    calls: list[Call] = []

    class Owner:
        method = decorate(_recorder(calls))

    owner = Owner()
    owner.method(1, size=2)
    return calls, [((owner, 1), {"size": 2})]


def _calls_of_a_property(decorate: Callable) -> tuple[list[Call], list[Call]]:
    calls: list[Call] = []

    class Owner:
        value = decorate(_recorder(calls))

    owner = Owner()
    owner.__dict__.pop("value", None)
    _ = owner.value
    return calls, [((owner,), {})]


def _calls_of_a_class(decorate: Callable) -> tuple[list[Call], list[Call]]:
    calls: list[Call] = []
    record = _recorder(calls)

    class Ordered:
        def __init__(self, *args: object, **kwargs: object) -> None:
            record(*args, **kwargs)

        def __eq__(self, other: object) -> bool:
            record(id(self), id(other))
            return False

        def __lt__(self, other: object) -> bool:
            record(id(self), id(other))
            return False

        __hash__ = object.__hash__

    made = decorate(Ordered)
    first, second = made(1, size=2), made(1, size=2)
    allowed = [
        ((1,), {"size": 2}),
        ((id(first), id(second)), {}),
        ((id(second), id(first)), {}),
    ]
    _ = first == second, first < second
    if hasattr(made, "__le__") and made.__le__ is not object.__le__:
        _ = first <= second, first > second, first >= second
    return calls, allowed


_EXERCISES: dict[str, Callable[[Callable], tuple[list[Call], list[Call]]]] = {
    "abc.abstractmethod": _calls_of_a_function,
    "contextlib.asynccontextmanager": _calls_of_an_async_context_manager,
    "contextlib.contextmanager": _calls_of_a_context_manager,
    "dataclasses.dataclass": _calls_of_a_class,
    "functools.cache": _calls_of_a_function,
    "functools.cached_property": _calls_of_a_property,
    "functools.lru_cache": _calls_of_a_function,
    "functools.singledispatch": _calls_of_a_function,
    "functools.singledispatchmethod": _calls_of_a_method,
    "functools.total_ordering": _calls_of_a_class,
    "functools.wraps": lambda wraps: _calls_of_a_function(wraps(len)),
    "typing.final": _calls_of_a_function,
    "typing.overload": _calls_of_a_function,
    "typing.override": _calls_of_a_function,
    "typing.no_type_check": _calls_of_a_function,
}


_NEW_IN = {
    "contextlib.asynccontextmanager": (3, 7),
    "dataclasses.dataclass": (3, 7),
    "functools.cached_property": (3, 8),
    "functools.singledispatchmethod": (3, 8),
    "typing.final": (3, 8),
    "functools.cache": (3, 9),
    "typing.override": (3, 12),
}


def test_every_trusted_decorator_is_exercised() -> None:
    assert set(_EXERCISES) == STANDARD_DECORATORS_THAT_ADD_NO_CALLER


@pytest.mark.parametrize("path", sorted(STANDARD_DECORATORS_THAT_ADD_NO_CALLER))
def test_the_decorator_calls_only_with_the_arguments_of_the_program(path: str) -> None:
    if sys.version_info < _NEW_IN.get(path, (3, 0)):
        pytest.skip(f"{path} is new in Python {_NEW_IN[path]}")
    calls, allowed = _EXERCISES[path](_decorator(path))

    assert all(call in allowed or not call[1] for call in calls), calls
