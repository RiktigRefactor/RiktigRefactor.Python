"""Rename of a method: what the case tests under tests/cases/rename/method do not show."""

import json
import sys

import pytest

from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.protocol import Position, Refused, RenameRequest, Success
from riktigrefactor.rename import rename
from riktigrefactor.workspace import Workspace

_TWO_CLASSES = """\
class Item:
    def total(self):
        return 1

    def label(self):
        return self.total()


class Book(Item):
    def price(self):
        return 2


assert Book().label() == 1
"""


def _rename_first(text, name, new_name, **options):
    workspace = Workspace.from_texts("/project", {"main.py": text})
    return rename(_request(text, name, new_name, **options), workspace)


def _request(text, name, new_name, **options):
    line, column = next(
        (number, line.index(name) + 1)
        for number, line in enumerate(text.splitlines(), 1)
        if name in line
    )
    return RenameRequest("main.py", Position(line, column), new_name, **options)


def _batch(text, new_names):
    workspace = Workspace.from_texts("/project", {"main.py": text})
    actions = "\n".join(
        json.dumps(_request(text, name, new_name).to_json("/project"))
        for name, new_name in new_names.items()
    )
    return run_actions_together(
        parse_actions(actions, workspace), workspace, best_effort=False
    )


def test_batch_refuses_to_give_methods_of_related_classes_one_name():
    """Book.amount would override Item.amount, although no code uses Book.price."""
    result = _batch(_TWO_CLASSES, {"total": "amount", "price": "amount"})

    assert result.status == BatchStatus.REFUSED


def test_batch_renames_two_methods():
    result = _batch(_TWO_CLASSES, {"total": "amount", "price": "cost"})

    assert result.status == BatchStatus.SUCCESS


_THREE_METHODS = """\
class Order:
    def low(self):
        return 1

    def middle(self):
        return self.low() + 10


class Book(Order):
    def middle(self):
        return super().middle() + 100

    def high(self):
        return self.middle() + self.low()


assert Book().high() == 112
"""


@pytest.mark.parametrize(
    "new_names",
    [
        {"low": "middle", "middle": "low"},
        {"low": "middle", "middle": "high", "high": "low"},
        {"low": "middle", "middle": "center"},
    ],
    ids=["swap", "rotation", "chain"],
)
def test_batch_gives_methods_the_names_of_each_other(new_names):
    result = _batch(_THREE_METHODS, new_names)

    assert result.status == BatchStatus.SUCCESS, result
    workspace = Workspace.from_texts("/project", {"main.py": _THREE_METHODS})
    exec(workspace.apply_edits(result.edits)["main.py"], {"__name__": "main"})
    names = ["low", "middle", "high"]
    new_text = _THREE_METHODS
    for name in names:
        new_text = new_text.replace(name, f"<{name}>")
    for name in names:
        new_text = new_text.replace(f"<{name}>", new_names.get(name, name))
    assert workspace.apply_edits(result.edits)["main.py"] == new_text


def test_batch_refuses_a_name_that_the_other_method_does_not_give_up():
    result = _batch(_THREE_METHODS, {"low": "middle", "middle": "class"})

    assert result.status == BatchStatus.REFUSED
    assert result.edits == ()


def test_batch_gives_methods_of_unrelated_classes_with_one_name_different_names():
    text = (
        "class Order:\n    def total(self): return 1\n"
        "class Bill:\n    def total (self): return 2\n"
        "assert Order().total() + Bill().total() * 10 == 21\n"
    )

    result = _batch(text, {"total(self)": "amount", "total (self)": "sum"})

    assert result.status == BatchStatus.SUCCESS, result
    new_text = Workspace.from_texts("/project", {"main.py": text}).apply_edits(
        result.edits
    )["main.py"]
    assert "Order().amount() + Bill().sum()" in new_text


def test_refusal_of_an_open_class_suggests_the_option():
    refused = _rename_first(_TWO_CLASSES + "kinds = [Book]\n", "total", "amount")

    assert isinstance(refused, Refused), refused
    assert "allowOpenClass" in refused.reasons[0].suggestion


def test_message_for_a_class_variable_says_what_is_supported():
    refused = _rename_first("class Box:\n    limit = 3\n", "limit", "most")

    assert refused.reasons[0].message == (
        "limit is a variable, class, or import of a class body. Of the names of a class, Rename supports methods, and "
        "attributes that its methods reach only as self.name."
    )


@pytest.mark.parametrize(
    ("class_name", "name", "new_name", "expected"),
    [
        (
            "TestOrder",
            "test_total",
            "total",
            ["pytest will no longer find TestOrder.test_total by its name."],
        ),
        (
            "TestOrder",
            "prepare",
            "setup_method",
            ["pytest will now find TestOrder.setup_method by its name."],
        ),
        ("TestOrder", "test_total", "test_sum", []),
        ("Order", "test_total", "total", []),
    ],
)
def test_warnings_about_what_pytest_finds(class_name, name, new_name, expected):
    text = f"class {class_name}:\n    def {name}(self):\n        pass\n"

    result = _rename_first(text, name, new_name)

    assert isinstance(result, Success), result
    assert [w.message for w in result.warnings if w.code == "framework-may-use"] == (
        expected
    )


_TEST_CLASS = """\
import pytest


class TestOrder:
    @pytest.fixture(autouse=True)
    def prepare(self):
        self.reset()

    @pytest.mark.slow
    @pytest.mark.parametrize("count", [1, 2])
    def test_total(self, count):
        self.reset()

    def reset(self):
        pass
"""


def test_method_called_in_methods_that_pytest_calls():
    result = _rename_first(_TEST_CLASS, "reset(self)", "clear")

    assert isinstance(result, Success), result
    assert len(result.edits) == 3


@pytest.mark.parametrize("attribute", ["cls", "instance", "function", "module"])
def test_refuses_where_a_fixture_asks_pytest_for_the_class(attribute):
    fixture = (
        f"\n\n@pytest.fixture\ndef kind(request):\n    return request.{attribute}\n"
    )

    refused = _rename_first(_TEST_CLASS + fixture, "reset(self)", "clear")

    assert isinstance(refused, Refused), refused
    assert refused.reasons[0].code == "dynamic-access-possible"


@pytest.mark.parametrize(
    ("base", "name", "new_name"),
    [("typing.Dict[str, int]", "Dict", "keys"), ("typing.List[int]", "List", "append")],
)
def test_a_name_of_a_base_class_from_typing_refuses(base, name, new_name):
    program = f"""\
import typing

class Names({base}):
    def shown(self):
        return 1
"""

    result = _rename_first(program, "shown", new_name)

    # Python 3.5 and 3.6 give the classes of typing a metaclass, so the tool does not know them.
    is_known = sys.version_info >= (3, 7)
    expected = (
        f"the base class {name}," if is_known else "a base class that is not known"
    )
    assert expected in result.reasons[0].message
