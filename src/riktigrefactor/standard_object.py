# ruff: noqa
"""How `Target` describes a builtin or an object of the standard library, in plain data that any Python can read.

The probe imports this module, so it must run on every Python that a project can have.
"""

from typing import NamedTuple, Tuple

CLASS = "class"
MODULE = "module"
OTHER_OBJECT = "other"


class StandardObject(
    NamedTuple(
        "StandardObject",
        [("module", str), ("path", str), ("name", str), ("kind", str)],
    )
):
    """An object of the standard library or a builtin. Two are equal exactly when they are the same object.

    `path` is that by which the object is found in the module, whatever name led to it: `collections.abc` and `Mapping`
    also for `typing.Mapping.__origin__`. It is empty for a module. `name` is its `__name__`: `coroutine` for
    `types.CoroutineType`. `kind` is `CLASS`, `MODULE`, or `OTHER_OBJECT`.
    """

    __slots__ = ()

    @property
    def is_class(self):
        # type: () -> bool
        return self.kind == CLASS

    @property
    def is_module(self):
        # type: () -> bool
        return self.kind == MODULE


def builtin_class(name):
    # type: (str) -> StandardObject
    return StandardObject("builtins", name, name, CLASS)


OBJECT = builtin_class("object")
TYPE = builtin_class("type")

Expression = Tuple[object, ...]
"""An annotation, as `gives_an_annotation` in `library_of_the_running_python.py` describes it."""
