"""`zip(..., strict=True)`, which is new in Python 3.10."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import TypeVar, overload

_First = TypeVar("_First")
_Second = TypeVar("_Second")
_Third = TypeVar("_Third")


@overload
def zip_strict(
    __first: Iterable[_First], __second: Iterable[_Second]
) -> Iterator[tuple[_First, _Second]]: ...


@overload
def zip_strict(
    __first: Iterable[_First], __second: Iterable[_Second], __third: Iterable[_Third]
) -> Iterator[tuple[_First, _Second, _Third]]: ...


def zip_strict(*iterables: Iterable[object]) -> Iterator[tuple[object, ...]]:
    """Raises ValueError unless all are of one length."""
    lists = [list(iterable) for iterable in iterables]
    if len({len(items) for items in lists}) > 1:
        raise ValueError("the iterables have different lengths")
    return zip(*lists)
