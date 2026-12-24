"""`zip(..., strict=True)`, which is new in Python 3.10."""

from __future__ import annotations

from collections.abc import Iterable, Iterator


def zip_strict(*iterables: Iterable) -> Iterator[tuple]:
    """Raises ValueError unless all are of one length."""
    lists = [list(iterable) for iterable in iterables]
    if len({len(items) for items in lists}) > 1:
        raise ValueError("the iterables have different lengths")
    return zip(*lists)
