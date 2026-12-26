"""What may change an object between the occurrences of an expression that reads it, for Extract Variable with every
occurrence.
"""

from __future__ import annotations

import sys
import textwrap

import pytest

from riktigrefactor.extract_variable import extract_variable
from riktigrefactor.protocol import ExtractVariableRequest, Success
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 7), reason="the programs have a dataclass"
)

DEFINITIONS = """
import logging
import math
from dataclasses import dataclass

logger = logging.getLogger(__name__)
RATE = 1.25
counter = 0


@dataclass
class Tag:
    name: str


class Order:
    def __init__(self, total):
        self.total = total
        self.lines = []

    def update(self):
        self.total += 1

    def describe(self):
        return str(self.total)

    @property
    def size(self):
        return len(self.lines)


def harmless(order):
    found = []
    for line in order.lines:
        found.append(line)
    return len(found)


def through_another(order):
    return harmless(order)


def changes_total(order):
    order.total = 0


def changes_through_another(order):
    return changes_total(order)


def count_up():
    global counter
    counter += 1


def calls_itself(order, depth):
    if depth:
        calls_itself(order, depth - 1)


def generate(order):
    yield order
"""


def is_accepted(expression: str, middle: str) -> bool:
    body = textwrap.indent(middle, "    ")
    program = (
        f"{DEFINITIONS}\n\ndef f(order, prices, other, number: int):\n"
        f"    first = {expression}\n{body}\n    second = {expression}\n    return first, second\n"
    )
    workspace = Workspace.from_texts(".", {"_main.py": program})
    start = program.index("    first = ") + len("    first = ")
    file = workspace.file("_main.py")
    location = file.location_of_offsets(start, start + len(expression))
    result = extract_variable(
        ExtractVariableRequest(
            "_main.py",
            location.start,
            location.end,
            "value",
            allow_fewer_evaluations=True,
            all_occurrences=True,
            experimental=True,
        ),
        workspace,
    )
    return isinstance(result, Success)


@pytest.mark.parametrize(
    "middle",
    [
        "print(order)",
        "logger.info('%s', order.total)",
        "rounded = math.floor(order.total)",
        "harmless(order)",
        "through_another(order)",
        "calls_itself(order, 3)",
        "tag = Tag('large')",
        "made = Order(5)",
        "made = Order(5)\nmade.total = 6",
        "order.name = 'large'",
        "order.lines.append(1)",
        "found = []\nfound.append(order.total)",
        "seen = {}\nseen[order] = 1",
        "text = ', '.join(prices)",
        "for price in sorted(prices, key=abs):\n    print(price)",
        "with open('log') as file:\n    print(file)",
        "if other is None:\n    raise ValueError(other)",
        "count_up()",
    ],
)
def test_what_does_not_change_an_attribute(middle):
    assert is_accepted("order.total", middle)


@pytest.mark.parametrize(
    "middle",
    [
        "other(order)",
        "other()",
        "other.total = 5",
        "other[0].total = 5",
        "other().total += 5",
        "del other.total",
        "for other.total in prices:\n    pass",
        "setattr(other, 'total', 5)",
        "setattr(other, number, 5)",
        "vars(order)['total'] = 5",
        "order.__dict__ = {}",
        "changes_total(other)",
        "changes_through_another(order)",
        "order.update()",
        "list(map(changes_total, prices))",
        "sorted(prices, key=changes_total)",
        "sorted(prices, key=other)",
        "with other:\n    pass",
        "import other_module",
        "yield",
        "made = Order(5)\nprices.append(made)\nmade.total = 6",
        "made = order\nmade.total = 6",
        "@other\ndef made(): pass",
        "class Made(metaclass=other): pass",
        "def change(): order.total = 5",
    ],
)
def test_what_may_change_an_attribute(middle):
    assert not is_accepted("order.total", middle)


@pytest.mark.parametrize(
    "middle",
    [
        "other.append(1)",
        "other[0] = 1",
        "del other[0]",
        "order.lines += [1]",
        "large = list(filter(None, prices))\nlarge[0].sort()",
        "next(other)",
        "found = []\nfound = prices\nfound.append(1)",
        "found = []\norder.lines = found\nfound.append(1)",
        "found = [prices]\nfound[0].append(1)",
        "push = prices.append\npush(1)",
    ],
)
def test_what_may_change_the_elements(middle):
    assert not is_accepted("len(prices)", middle)


def test_the_elements_of_a_list_that_was_just_made():
    middle = "found = []\nfound.append(1)\nfound[0] = 2\nfound += prices\ndel found[0]"

    assert is_accepted("len(prices)", middle)


@pytest.mark.parametrize(
    ("expression", "middle", "expected"),
    [
        ("number * 2", "other(number)", True),
        ("number * RATE", "other(number)", True),
        ("other.price * 2", "other(number)", False),
        ("counter + 1", "count_up()", False),
        ("counter + 1", "harmless(order)", True),
        ("counter + 1", "other()", False),
        ("order.size", "order.count = 1", False),
        ("order.size", "print(order)", True),
        ("other(prices)", "order.count = 1", False),
        ("other(prices)", "print(prices)", True),
        ("getattr(order, 'total')", "other.total = 1", False),
        ("getattr(order, 'total')", "other.color = 1", True),
        ("getattr(order, other)", "other.name = 1", False),
        ("'{0.total}'.format(order)", "other.total = 1", False),
        ("str(prices)", "other.name = 'x'", False),
        ("[1, 2]", "other()", True),
        ("prices is None or other is not None", "other()", True),
        ("prices is None or other", "other()", False),
        ("order.total is None", "other()", False),
        ("[price for price in prices]", "other()", False),
    ],
)
def test_what_an_expression_reads(expression, middle, expected):
    assert is_accepted(expression, middle) == expected


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        ("other(order.total)", True),
        ("other(order.total, order.total)", True),
        ("order.total = order.total + 1", True),
        ("prices[other()] = order.total", True),
        ("other.x = other(1) + order.total", False),
        ("for i in prices:\n    other(order.total)", False),
        ("for i in other(order.total):\n    other()", True),
        ("if order.total:\n    other()", True),
        ("while other:\n    other(order.total)", False),
        ("other(order.total)\nprint(order.total)", False),
    ],
)
def test_what_runs_only_after_the_last_occurrence(last, expected):
    program = (
        "def f(order, prices, other):\n    print(order.total)\n"
        + textwrap.indent(last, "    ")
    )
    workspace = Workspace.from_texts(".", {"_main.py": program + "\n"})
    location = locate_by_pattern(
        "_main.py", r"print\((order\.total)\)\n    \w", True, workspace
    )
    result = extract_variable(
        ExtractVariableRequest(
            "_main.py",
            location.start,
            location.end,
            "value",
            allow_fewer_evaluations=True,
            all_occurrences=True,
            experimental=True,
        ),
        workspace,
    )

    assert isinstance(result, Success) == expected
