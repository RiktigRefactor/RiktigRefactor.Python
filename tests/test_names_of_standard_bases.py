"""The table in names_of_standard_bases.py holds every name of the running Python.

Run with RIKTIG_WRITE_EXPECTED=1 to add what a new version has. For versions and systems that are not at hand, the failure
in CI says what to add. A name stays when a newer version no longer has it.
"""

import ast
import builtins
import collections
import collections.abc
import enum
import importlib
import inspect
import json
import os
import pkgutil
import re
import sys
import textwrap
import typing
import unittest
from pathlib import Path

import pytest

from riktigrefactor import names_of_standard_bases
from riktigrefactor.names_of_standard_bases import (
    EXCEPTIONS,
    NAMES_OF_STANDARD_BASES,
    is_exception,
    may_be_used_by_standard_base,
    names_of_standard_base,
)
from riktigrefactor.target_python import RUNNING_PYTHON


def _described(path):
    module, _, name = path.rpartition(".")
    found = RUNNING_PYTHON.standard_object(module, name)
    assert found is not None
    return found


_IDENTIFIER = re.compile(r"[^\W\d]\w*\Z")
_BASES = {
    "abc": ["ABC"],
    "builtins": ["bytes", "dict", "float", "frozenset", "int", "list", "set", "str", "tuple"],
    "collections": ["ChainMap", "Counter", "OrderedDict", "UserDict", "UserList", "UserString", "defaultdict", "deque"],
    "collections.abc": sorted(collections.abc.__all__),
    "enum": ["Enum", "Flag", "IntEnum", "IntFlag", "StrEnum"],
    "threading": ["Thread"],
    "typing": ["Generic", "NamedTuple", "Protocol"],
    "unittest": ["IsolatedAsyncioTestCase", "TestCase"],
}  # fmt: skip


def _spelled_in(source):
    """Every attribute and every string that could be the name of one."""
    names = set()
    for node in ast.walk(ast.parse(textwrap.dedent(source))):
        if isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        text = getattr(node, "value", getattr(node, "s", None))
        if isinstance(text, str) and _IDENTIFIER.match(text):
            names.add(text)
    return names


def _source_of(thing):
    try:
        return inspect.getsource(thing)
    except (OSError, TypeError):
        return ""  # written in C


def _names_of_class(found):
    names = set()
    for part in {*found.__mro__, *type(found).__mro__} - {object, type}:
        names |= {*vars(part), *_spelled_in(_source_of(part))}
    return names | set(dir(found))


def _names_of_modules_of_unittest():
    names = {
        "pytestmark", "runTest", "setup", "setup_class", "setup_method", "teardown", "teardown_class", "teardown_method"
    }  # fmt: skip
    """What pytest and the loader look for."""
    for _, module, _ in pkgutil.iter_modules(unittest.__path__):
        if module not in ("__main__", "mock"):
            names |= _spelled_in(
                _source_of(importlib.import_module(f"unittest.{module}"))
            )
    return names


def _known(path):
    """In Python 3.5 and 3.6, also what a class has there and in no later version, which Rename refuses there."""
    names = set(NAMES_OF_STANDARD_BASES.get(path, "").split())
    if sys.version_info < (3, 7) and "." in path:
        names |= names_of_standard_base(RUNNING_PYTHON, _described(path)) or set()
    return names


def _derived():
    found = {
        EXCEPTIONS: set().union(
            *(
                dir(value)
                for name, value in vars(builtins).items()
                if value is not None
                and is_exception(RUNNING_PYTHON, _described(f"builtins.{name}"))
            )
        )
    }
    for module, names in _BASES.items():
        for name in names:
            base = getattr(importlib.import_module(module), name, None)
            if name == "NamedTuple":
                found["typing.NamedTuple"] = _names_of_class(
                    typing.NamedTuple("NamedTuple", [("some_field", int)])
                ) - {"some_field"}
            elif isinstance(base, type):
                found[f"{module}.{name}"] = _names_of_class(base)
    for path in found:
        if path.startswith("enum."):
            found[path] |= _spelled_in(_source_of(enum))
        if path.startswith("unittest."):
            found[path] |= _names_of_modules_of_unittest()
    return {
        path: {n for n in names if not (n.startswith("__") and n.endswith("__"))}
        for path, names in found.items()
    }


def test_the_table_has_every_name_of_the_running_python():
    derived = _derived()
    missing = {path: sorted(names - _known(path)) for path, names in derived.items()}
    missing = {
        path: names
        for path, names in missing.items()
        if names or path not in NAMES_OF_STANDARD_BASES
    }

    if missing and os.environ.get("RIKTIG_WRITE_EXPECTED"):
        _write({**NAMES_OF_STANDARD_BASES}, derived)
    elif missing:
        pytest.fail(f"Add to the table: {json.dumps(missing, sort_keys=True)}")


def _write(table, derived):
    for path, names in derived.items():
        table[path] = " ".join(sorted(names | set(table.get(path, "").split())))
    lines = ["NAMES_OF_STANDARD_BASES: dict[str, str] = {"]
    for path in sorted(table):
        lines.append(f'    "{path}": """')
        lines += textwrap.wrap(
            table[path], 112, initial_indent=" " * 8, subsequent_indent=" " * 8
        )
        lines.append('        """,')
    file = Path(names_of_standard_bases.__file__)
    text = file.read_text(encoding="utf-8")
    pattern = r"(?ms)^NAMES_OF_STANDARD_BASES: dict\[str, str\] = \{.*?\}$"
    assert len(re.findall(pattern, text)) == 1
    file.write_text(
        re.sub(pattern, lambda _: "\n".join([*lines, "}"]), text), encoding="utf-8"
    )


@pytest.mark.parametrize(
    "base",
    [
        "ast.NodeVisitor",
        "builtins.object",
        "builtins.print",
        "collections.abc",
        "sys.path",
    ],
)
def test_what_is_not_in_the_table_is_not_known(base):
    assert names_of_standard_base(RUNNING_PYTHON, _described(base)) is None


@pytest.mark.parametrize(
    ("base", "name", "is_used"),
    [
        ("builtins.Exception", "total", False),
        ("builtins.Exception", "add_note", True),  # new in Python 3.11
        ("builtins.ValueError", "errno", True),
        ("builtins.dict", "total", False),
        ("builtins.dict", "get", True),
        ("enum.Enum", "total", False),
        ("enum.Enum", "value", True),
        ("enum.Enum", "_total_", True),
        ("threading.Thread", "_target", True),
        ("collections.abc.MutableMapping", "setdefault", True),
        ("unittest.TestCase", "check_total", False),
        ("unittest.TestCase", "test_total", True),
        ("unittest.TestCase", "runTest", True),
        ("typing.Generic", "total", False),
    ],
)
def test_names_that_a_base_may_use(base, name, is_used):
    found = _described(base)
    assert may_be_used_by_standard_base(RUNNING_PYTHON, found, name) == is_used
