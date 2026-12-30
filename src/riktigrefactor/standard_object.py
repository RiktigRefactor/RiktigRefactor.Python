"""How `Target` describes a builtin or an object of the standard library, in plain data that any Python can read."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

CLASS = "class"
MODULE = "module"
OTHER_OBJECT = "other"


@dataclass(frozen=True)
class StandardObject:
    """An object of the standard library or a builtin. Two are equal exactly when they are the same object."""

    module: str
    path: str
    """By which the object is found in the module, whatever name led to it: `collections.abc` and `Mapping` also for
    `typing.Mapping.__origin__`. Empty for a module."""
    name: str
    """Its `__name__`: `coroutine` for `types.CoroutineType`."""
    kind: str
    """`CLASS`, `MODULE`, or `OTHER_OBJECT`."""

    @property
    def is_class(self) -> bool:
        return self.kind == CLASS

    @property
    def is_module(self) -> bool:
        return self.kind == MODULE


def builtin_class(name: str) -> StandardObject:
    return StandardObject("builtins", name, name, CLASS)


OBJECT = builtin_class("object")
TYPE = builtin_class("type")

Expression = Tuple[object, ...]
"""An annotation, as `gives_an_annotation` in `library_of_the_running_python.py` describes it."""
