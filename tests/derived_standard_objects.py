"""Compares what `Target` says about the standard library with the live objects, and prints each difference.

It imports all of the standard library that can be imported here, so tests run it in a process of its own.
The answers to compare with are the expressions that the refactorings used before they asked `Target`.
"""

from __future__ import annotations

import abc
import ast
import builtins
import collections.abc
import enum
import json
import sys
import types
import typing
import unittest
import warnings
from collections.abc import Callable, Iterator

from derived_type_checks import modules

from riktigrefactor import names_of_standard_bases, type_hints
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.standard_object import StandardObject
from riktigrefactor.target_python import RUNNING_PYTHON

_CLASSES_TO_TEST_FOR = {
    "abc.ABCMeta": abc.ABCMeta,
    "builtins.BaseException": BaseException,
    "builtins.Exception": Exception,
    "builtins.dict": dict,
    "builtins.list": list,
    "builtins.object": object,
    "builtins.type": type,
    "collections.abc.Awaitable": collections.abc.Awaitable,
    "collections.abc.Iterable": collections.abc.Iterable,
    "collections.abc.Mapping": collections.abc.Mapping,
    "collections.abc.Sequence": collections.abc.Sequence,
    "enum.Enum": enum.Enum,
    "unittest.TestCase": unittest.TestCase,
}
_NAMES_TO_LOOK_FOR = ("__get__", "__prepare__", "items", "mro", "register", "total")
_MISSING = object()


class _Comparison:
    def __init__(self) -> None:
        self.differences: list[str] = []
        self.compared = 0
        self.object_by_description: dict[StandardObject, object] = {}
        self.description_by_id: dict[int, tuple[StandardObject, object]] = {}

    def check(self, path: str, question: str, old: object, new: object) -> None:
        if isinstance(old, frozenset) and isinstance(new, frozenset):
            old, new = sorted(old - new), sorted(new - old)
        if old != new:
            self.differences.append(f"{path}: {question}: was {old!r}, is {new!r}")

    def check_module(self, path: str, module: types.ModuleType) -> None:
        names = {name for name in dir(module) if isinstance(name, str)}
        self.check(
            path,
            "names of a star import",
            frozenset(
                getattr(
                    module,
                    "__all__",
                    [n for n in vars(module) if not n.startswith("_")],
                )
            ),
            RUNNING_PYTHON.names_a_star_import_binds(path),
        )
        for name in sorted(names | set(getattr(module, "__all__", ()))):
            self.check_member(path, module, name)
        self.check(
            path,
            "globals",
            frozenset(vars(module)),
            RUNNING_PYTHON.global_names(path),
        )

    def check_member(
        self, module_path: str, module: types.ModuleType, name: str
    ) -> None:
        live = getattr(module, name, _MISSING)
        path = f"{module_path}.{name}"
        found = RUNNING_PYTHON.standard_object(module_path, name)
        kind = RUNNING_PYTHON.kind_of_member(module_path, name)
        self.check(path, "is there", live is not _MISSING, kind is not None)
        is_an_object = live is not _MISSING and live is not None
        self.check(path, "is an object", is_an_object, found is not None)
        if found is None:
            return
        self.compared += 1
        json.dumps([found.module, found.path, found.name, found.kind])
        self.check(path, "is a class", isinstance(live, type), found.is_class)
        self.check(
            path, "is a module", isinstance(live, types.ModuleType), found.is_module
        )
        if getattr(module, name) is live:  # not made anew each time
            self.check_identity(path, live, found)
        if isinstance(live, types.ModuleType):
            self.check(path, "name", live.__name__, found.name)
        self.check(
            path,
            "names of a base class",
            _names_of_standard_base(live),
            names_of_standard_bases.names_of_standard_base(RUNNING_PYTHON, found),
        )
        self.check(
            path,
            "classes it stands for",
            _names(_classes_it_stands_for(live)),
            _names_of_described(RUNNING_PYTHON.classes_it_stands_for(found)),
        )
        if isinstance(live, type):
            self.check_class(path, live, found)

    def check_identity(self, path: str, live: object, found: StandardObject) -> None:
        other = self.object_by_description.setdefault(found, live)
        if other is not live:
            self.differences.append(f"{path}: {found} is also another object")
        described, _ = self.description_by_id.setdefault(id(live), (found, live))
        if described != found:
            self.differences.append(f"{path}: {found} is also {described}")

    def check_class(self, path: str, live: type, found: StandardObject) -> None:
        target = RUNNING_PYTHON
        self.check(path, "name", live.__name__, found.name)
        for part, described in zip(live.__mro__, target.mro_of(found)):
            self.check_identity(path, part, described)
            self.check(
                path,
                f"names in {part.__name__}",
                frozenset(vars(part)),
                target.names_in_class_body(described),
            )
        self.check(path, "bases", len(live.__mro__), len(target.mro_of(found)))
        self.check_identity(path, type(live), target.metaclass_of(found))
        self.check(
            path,
            "is abstract",
            isinstance(live, abc.ABCMeta),
            target.is_abstract(found),
        )
        for name in _NAMES_TO_LOOK_FOR:
            self.check(
                path,
                f"has {name}",
                hasattr(live, name),
                target.has_attribute(found, name),
            )
        for other_path, other in _CLASSES_TO_TEST_FOR.items():
            module, _, name = other_path.rpartition(".")
            described_other = target.standard_object(module, name)
            assert described_other is not None
            self.check(
                path,
                f"is a {other_path}",
                _answer_of(issubclass, live, other),
                _answer_of(target.is_subclass, found, described_other),
            )
        self.check(
            path,
            "is a builtin exception",
            issubclass(live, BaseException) and live.__module__ == "builtins",
            names_of_standard_bases.is_exception(target, found),
        )


def _answer_of(ask: Callable[..., bool], *arguments: object) -> object:
    """In Python 3.9 and 3.10, `list[int]` counts as a class, and `issubclass` raises for it and an abstract class.
    setuptools has one in its `distutils`. What raises stops the refactoring, so the answers must raise alike.
    """
    try:
        return ask(*arguments)
    except TypeError as error:
        return str(error)


def _names(classes: list[type] | None) -> list[str] | None:
    return None if classes is None else [c.__name__ for c in classes]


def _names_of_described(classes: tuple[StandardObject, ...] | None) -> list[str] | None:
    return None if classes is None else [c.name for c in classes]


def _classes_it_stands_for(found: object) -> list[type] | None:
    if isinstance(found, type) and found is not typing.NamedTuple:
        return [found]
    try:
        derived = types.new_class(
            "Derived", (found,), exec_body=lambda body: body.update(__module__=__name__)
        )
        if not isinstance(derived, type):
            # For `unittest.mock.call`, Python 3.6 gives `[(), {}]` below, for which the refactorings crashed.
            return None
        return list(derived.__mro__[1:])
    except Exception:
        return None


def _is_kind_of_a_node(name: str) -> bool:
    node = getattr(ast, name, None)
    if not (isinstance(node, type) and issubclass(node, ast.AST)):
        return False
    is_a_kind_of_nodes = ast.AST in node.__bases__ and bool(node.__subclasses__())
    return node is not ast.AST and not is_a_kind_of_nodes


def _live_bases() -> dict[object, str]:
    found = {}
    for path, names in names_of_standard_bases.NAMES_OF_STANDARD_BASES.items():
        module, _, name = path.rpartition(".")
        if module:
            base = getattr(__import__(module, fromlist=[name]), name, None)
            if base is not None:
                found[base] = names
    return found


_LIVE_BASES: dict[object, str] = {}


def _names_of_standard_base(base: object) -> frozenset[str] | None:
    if (
        isinstance(base, type)
        and issubclass(base, BaseException)
        and base.__module__ == "builtins"
    ):
        names = names_of_standard_bases.NAMES_OF_STANDARD_BASES["exceptions"]
    else:
        try:
            origin = getattr(base, "__origin__", None)
            names = _LIVE_BASES.get(base if origin is None else origin)
        except TypeError:  # not hashable
            return None
    return None if names is None else frozenset(names.split()).union(dir(base))


def _constants() -> Iterator[StandardObject]:
    """Those that the code has instead of asking for them."""
    for module in (names_of_standard_bases, type_hints):
        for value in vars(module).values():
            parts = value if isinstance(value, (set, frozenset)) else [value]
            if isinstance(value, dict):
                parts = [*value, *value.values()]
            for part in parts:
                for one in part if isinstance(part, tuple) else [part]:
                    if isinstance(one, StandardObject):
                        yield one


def main() -> None:
    warnings.simplefilter("ignore")
    comparison = _Comparison()
    pristine = vars(builtins).keys() - vars(types.ModuleType("any")).keys()
    for name in sorted({*dir(builtins), *dir(types.ModuleType), "total", "mro"}):
        comparison.check(
            name,
            "is a builtin",
            name in pristine,
            RUNNING_PYTHON.is_name_of_a_builtin(name),
        )
        comparison.check(
            name,
            "builtins has",
            hasattr(builtins, name),
            RUNNING_PYTHON.builtins_has(name),
        )
    for name in ("__annotations__", "__annotate__"):  # `hasattr` made them
        vars(builtins).pop(name, None)
    for name in [*dir(ast), "missing"]:
        comparison.check(
            name,
            "is a kind of a node",
            _is_kind_of_a_node(name),
            RUNNING_PYTHON.is_kind_of_a_node(name),
        )
    _LIVE_BASES.update(_live_bases())
    for module in list(modules()):
        # `_pydatetime` says that its name is `datetime`, and setuptools may be what `distutils` is.
        path = next(
            name
            for name, found in list(sys.modules.items())
            if found is module and name.partition(".")[0] in STANDARD_LIBRARY_MODULES
        )
        comparison.check_module(path, module)
    for constant in _constants():
        found = RUNNING_PYTHON.standard_object(constant.module, constant.path)
        if found is not None:  # it is new in a later version, or its type has no name
            comparison.check(constant.path, "constant", constant, found)
    print(
        json.dumps(
            {"compared": comparison.compared, "differences": comparison.differences}
        )
    )


if __name__ == "__main__":
    main()
