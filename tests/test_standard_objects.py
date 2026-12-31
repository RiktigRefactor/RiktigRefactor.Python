"""`Target` describes the standard library in plain data; code that decides by it must decide as with the live objects."""

from __future__ import annotations

import abc
import collections.abc
import json
import numbers
import os
import subprocess
import sys
from pathlib import Path

import pytest

from riktigrefactor.protocol import Position, Refused, RenameRequest
from riktigrefactor.rename import rename
from riktigrefactor.standard_object import builtin_class
from riktigrefactor.target_python import RUNNING_PYTHON
from riktigrefactor.workspace import Workspace


def test_the_descriptions_say_what_the_live_objects_say() -> None:
    script = Path(__file__).with_name("derived_standard_objects.py")
    source = str(Path(__file__).parents[1] / "src")

    result = subprocess.run(
        [sys.executable, str(script)],
        env={**os.environ, "PYTHONPATH": source},
        stdout=subprocess.PIPE,
        check=True,
        text=True,
    )

    found = json.loads(result.stdout.splitlines()[-1])
    assert found["differences"] == []
    assert found["compared"] > 10_000


def test_one_object_with_several_names_has_one_description() -> None:
    def described(module: str, name: str) -> object:
        return RUNNING_PYTHON.standard_object(module, name)

    assert described("os", "path") == described("shutil", "os.path")
    assert described("typing", "Text") == builtin_class("str")
    assert described("io", "BytesIO") == described("_io", "BytesIO")
    assert described("builtins", "IOError") == described("builtins", "OSError")
    assert described("types", "LambdaType") == described("types", "FunctionType")
    assert described("typing", "Mapping") != described("collections.abc", "Mapping")


@pytest.mark.skipif(sys.version_info < (3, 9), reason="new in Python 3.9")
def test_a_type_with_arguments_counts_as_a_class_exactly_where_python_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In Python 3.9 and 3.10, it is an instance of `type`, and of `ABCMeta` when it is of an abstract class."""
    for name, alias in [
        ("PricesByName", collections.abc.Mapping[str, int]),
        ("Prices", list[int]),
    ]:
        monkeypatch.setattr(numbers, name, alias, raising=False)

        found = RUNNING_PYTHON.standard_object("numbers", name)

        assert found is not None
        assert found.is_class == isinstance(alias, type)
        assert RUNNING_PYTHON.is_abstract(found) == isinstance(alias, abc.ABCMeta)


@pytest.mark.skipif(sys.version_info < (3, 9), reason="new in Python 3.9")
def test_a_hint_with_an_abstract_type_with_arguments_does_not_say_what_the_object_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alias = collections.abc.Mapping[str, int]
    monkeypatch.setattr(numbers, "TotalsByName", alias, raising=False)
    program = (
        "import numbers\n"
        "class Order:\n"
        "    def save(self): ...\n"
        "def f(x: numbers.TotalsByName): x.save()\n"
    )

    result = rename(
        RenameRequest("main.py", Position(3, 9), "store", trust_type_hints=True),
        Workspace.from_texts(".", {"main.py": program}),
    )

    assert isinstance(result, Refused)


def test_a_method_of_a_class_based_on_what_is_no_class_is_refused() -> None:
    """In Python 3.6, `call` answers `__mro__` as if it were a class."""
    program = (
        "from unittest.mock import call\n"
        "class Order(call):\n"
        "    def save(self, amount): ...\n"
    )

    result = rename(
        RenameRequest("main.py", Position(3, 20), "price"),
        Workspace.from_texts(".", {"main.py": program}),
    )

    assert isinstance(result, Refused)
