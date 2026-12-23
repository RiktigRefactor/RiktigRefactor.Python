"""Prints, as JSON, the names of members that abstract classes and protocols of the standard library look for.

It imports all of the standard library that can be imported here, so tests run it in a process of its own.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import pkgutil
import sys
import typing
import warnings
from collections.abc import Iterator
from types import ModuleType

from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES

_MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED = {
    "__main__",
    "antigravity",
    "idlelib",
    "test",
    "tests",
    "this",
    "turtledemo",
}


class RecordingNamespace(dict):
    def __init__(self, names: set[str]) -> None:
        self.names = names

    def __contains__(self, name: object) -> bool:
        self.names.add(str(name))
        return True

    def __getitem__(self, name: object) -> object:
        self.names.add(str(name))
        return name

    def get(self, name: object, default: object = None) -> object:
        return self[name]


class RecordingClass:
    """Stands for a class that has every member."""

    def __init__(self, names: set[str]) -> None:
        object.__setattr__(self, "names", names)

    def __getattribute__(self, name: str) -> object:
        names = object.__getattribute__(self, "names")
        if name == "__mro__":
            return (self,)
        if name == "__dict__":
            return RecordingNamespace(names)
        names.add(name)
        return name


def modules() -> Iterator[ModuleType]:
    for name in sorted(
        STANDARD_LIBRARY_MODULES - _MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED
    ):
        with contextlib.suppress(Exception):
            module = importlib.import_module(name)
            yield module
            for found in pkgutil.walk_packages(
                getattr(module, "__path__", []), f"{name}.", onerror=lambda _: None
            ):
                if _MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED.isdisjoint(
                    found.name.split(".")
                ):
                    with contextlib.suppress(Exception):
                        yield importlib.import_module(found.name)


def members_of_protocol(kind: type) -> set[str] | None:
    """None when the class is not a protocol."""
    if sys.version_info >= (3, 13):
        return (
            set(typing.get_protocol_members(kind)) if typing.is_protocol(kind) else None
        )
    base_name = "Protocol" if sys.version_info >= (3, 8) else "_Protocol"
    if not getattr(kind, "_is_protocol", False) or kind is getattr(typing, base_name):
        return None
    if sys.version_info < (3, 8):
        return set(kind._get_protocol_attrs())
    if sys.version_info >= (3, 12):
        return set(kind.__protocol_attrs__)
    return set(typing._get_protocol_attrs(kind))


def names_checked_by(kind: type) -> set[str]:
    members = members_of_protocol(kind)
    if members is not None:
        return members
    names: set[str] = set()
    hook = vars(kind).get("__subclasshook__")
    if isinstance(hook, classmethod):
        hook.__func__(kind, RecordingClass(names))
    return names


def main() -> None:
    warnings.simplefilter("ignore")
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        classes = {
            (name, value)
            for module in modules()
            for name, value in list(vars(module).items())
            if isinstance(value, type)
        }
    derived: dict[str, set[str]] = {}
    checking_in_their_own_way = set()
    for name, kind in classes:
        names = {
            n
            for n in names_checked_by(kind)
            if not (n.startswith("__") and n.endswith("__"))
        }
        if names:
            derived.setdefault(name, set()).update(names)
        if {"__instancecheck__", "__subclasscheck__"} & vars(kind).keys():
            checking_in_their_own_way.add(f"{kind.__module__}.{kind.__qualname__}")
    json.dump(
        {
            "names": {k: sorted(v) for k, v in derived.items()},
            "metaclasses": sorted(checking_in_their_own_way),
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
