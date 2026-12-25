"""The warning that code outside the workspace could use what a refactoring renames, removes, moves, or re-signs."""

import sys

import pytest

from riktigrefactor.protocol import Location, Position, Success
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.workspace import Workspace

WARNING = "visible-outside-workspace"


def warnings_of(files, name, options, line, column, end_column=None):
    refactoring = REFACTORINGS_BY_NAME[name]
    location = Location(
        next(iter(files)), Position(line, column), Position(line, end_column or column)
    )
    result = refactoring.run(
        refactoring.request_from_protocol(location, {**options, "experimental": True}),
        Workspace.from_texts("/project", files),
    )
    assert isinstance(result, Success), result
    return [warning for warning in result.warnings if warning.code == WARNING]


def rename(files, line, column):
    return warnings_of(files, "rename", {"newName": "changed"}, line, column)


FUNCTIONS = """\
def total(price, count):
    return price * count


def sum_of(price, count):
    return price * count


x = sum_of(1, 2)
"""
CLASS = """\
class Settings:
    pass


class Order:
    RATE = 2

    def __init__(self, price):
        self.price = price

    def total(self, count):
        return self.price * count

    def double(self):
        return self.total(2)
"""
METHOD_TO_BE = """\
def total(order, count):
    return order.price * count


class Order:
    def __init__(self, price):
        self.price = price

    def double(self):
        return total(self, 2)
"""


@pytest.mark.parametrize(
    ("name", "program", "options", "position", "path"),
    [
        ("rename", FUNCTIONS, {"newName": "changed"}, (1, 5), "app.total"),
        ("rename", FUNCTIONS, {"newName": "changed"}, (1, 11), "app.total(price=...)"),
        ("rename", CLASS, {"newName": "changed"}, (9, 14), "app.Order.price"),
        ("reorder-parameters", FUNCTIONS, {"parameters": ["count", "price"]}, (5, 5), "app.sum_of"),
        ("replace-parameter-with-value", FUNCTIONS, {}, (5, 12), "app.sum_of"),
        pytest.param(
            "extract-object-from-arguments", FUNCTIONS, {"parameters": ["price", "count"], "typeName": "Line"}, (5, 5), "app.sum_of",
            marks=pytest.mark.skipif(sys.version_info < (3, 7), reason="dataclasses are new in Python 3.7"),
        ),
        ("replace-duplicate-function", FUNCTIONS, {"keepName": "total"}, (5, 5), "app.sum_of"),
        ("inline-function", "def one():\n    return 1\n\n\ndef two():\n    return one()\n", {"inlineAll": True}, (1, 5), "app.one"),
        ("make-method-static", CLASS, {}, (11, 9), "app.Order.total"),
        ("move-static-member", CLASS, {"target": "Settings"}, (6, 5), "app.Order.RATE"),
        ("convert-to-instance-method", METHOD_TO_BE, {"receiver": "order"}, (1, 5), "app.total"),
        ("remove-unused-import", "import json\n\nx = 1\n", {}, (1, 8), "app.json"),
    ],
)  # fmt: skip
def test_a_public_declaration_that_changes_has_one_warning(
    name, program, options, position, path
):
    [warning] = warnings_of({"app.py": program}, name, options, *position)
    assert f"uses {path} " in warning.message
    assert warning.location is not None


def test_moving_a_function_to_another_module_has_the_warning():
    files = {"app.py": "import lib\n\n\ndef one():\n    return 1\n", "lib.py": ""}
    [warning] = warnings_of(files, "move-to-module", {"target": "lib"}, 4, 5)
    assert "app.one" in warning.message
    assert "lib" in warning.message


def test_a_refactoring_that_only_adds_a_declaration_has_no_warning():
    options = {"newName": "RATE"}
    assert (
        warnings_of(
            {"app.py": "def f():\n    return 7\n"},
            "extract-constant",
            options,
            2,
            12,
            13,
        )
        == []
    )


@pytest.mark.parametrize(
    ("files", "line", "column"),
    [
        ({"app.py": "def _f():\n    return 1\n"}, 1, 5),
        ({"_app.py": "def f():\n    return 1\n"}, 1, 5),
        ({"_lib/app.py": "def f():\n    return 1\n"}, 1, 5),
        ({"app.py": "def f():\n    a = 1\n    return a\n"}, 2, 5),
        ({"app.py": "def f():\n    def g(a):\n        return a\n    return g(1)\n"}, 2, 9),
        ({"app.py": "def f():\n    def g(a):\n        return a\n    return g(1)\n"}, 2, 11),
        ({"app.py": "def f(*a):\n    return a\n"}, 1, 8),
        ({"app.py": "def _f(a):\n    return a\n"}, 1, 8),
        ({"app.py": "class _C:\n    def __init__(self):\n        self.a = 1\n"}, 3, 14),
        ({"app.py": "class C:\n    def __init__(self):\n        self._a = 1\n"}, 3, 14),
    ],
)  # fmt: skip
def test_what_outside_code_should_not_use_has_no_warning(files, line, column):
    assert rename(files, line, column) == []


def test_a_private_name_that_dunder_all_lists_has_the_warning():
    files = {"app.py": '__all__ = ["_f"]\n\n\ndef _f():\n    return 1\n'}
    assert len(rename(files, 4, 5)) == 1


def test_a_private_module_whose_name_a_public_one_imports_has_the_warning():
    files = {
        "pkg/_impl.py": "def f():\n    return 1\n",
        "pkg/__init__.py": "from pkg._impl import f\n",
    }
    [warning] = rename(files, 1, 5)
    assert "pkg.f" in warning.message
    assert warning.location.file == "pkg/_impl.py"


def test_a_dunder_name_on_the_path_is_not_private():
    assert len(rename({"pkg/__main__.py": "def f():\n    return 1\n"}, 1, 5)) == 1
