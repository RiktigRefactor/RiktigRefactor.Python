"""Rename of a method: what the case tests under tests/cases/rename/method do not show."""

import json

import pytest

from riktigrefactor.batch import BatchStatus, parse_actions, run_batch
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
    return run_batch(parse_actions(actions, workspace), workspace, best_effort=False)


def test_batch_refuses_to_give_methods_of_related_classes_one_name():
    """Book.amount would override Item.amount, although no code uses Book.price."""
    result = _batch(_TWO_CLASSES, {"total": "amount", "price": "amount"})

    assert result.status == BatchStatus.REFUSED


def test_batch_renames_two_methods():
    result = _batch(_TWO_CLASSES, {"total": "amount", "price": "cost"})

    assert result.status == BatchStatus.SUCCESS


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
