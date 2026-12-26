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
    return 1
"""


def is_accepted(expression: str, middle: str, definitions: str = "") -> bool:
    body = textwrap.indent(middle, "    ")
    program = (
        f"{DEFINITIONS}\n{definitions}\n\ndef f(order, prices, other, number: int):\n"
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
        "a = 1\nb, c = a, 'text'",
        "a = other",
        "a = other.name",
        "a = lambda: other()",
        "a = 1\na += 2",
        "a = 'x' * 3 + str(5)",
        "print('ran')",
        "logging.info('ran')",
        "logger = 1",
        "found = []\nfound.append(other)\nfound[0] = 1\nb = len(found)",
        "found = {}\nfound['a'] = other",
        "for i in range(3):\n    a = i",
        "if other is None:\n    raise ValueError('none')",
        "try:\n    a = 1\nexcept ValueError:\n    a = 2",
    ],
)
def test_what_does_not_change_an_attribute(middle):
    assert is_accepted("order.total", middle)


@pytest.mark.parametrize(
    "middle",
    [
        "other()",
        "harmless(order)",
        "a = Order(5)",
        "print(order)",
        "print('ran', file=other)",
        "logging.info(other)",
        "logger.info('ran')",
        "a = str(other)",
        "a = len(other)",
        "a = sorted([1])",
        "a = getattr(other, 'total')",
        "a = other.size",
        "a = other + 1",
        "a = other == 1",
        "a = [i for i in other]",
        "a = f'{other}'",
        "if other:\n    pass",
        "while other:\n    pass",
        "for i in other:\n    pass",
        "other.name = 1",
        "other.total += 1",
        "other[0] = 1",
        "del other.total",
        "other += 1",
        "a = other\na += (1,)",
        "a = other\na.append(1)",
        "found = []\nother.lines = found\nfound.append(1)",
        "found = []\n\ndef get(): return found\nfound.append(1)",
        "found = [order]\nfound[0].total = 1",
        "found = []\nfound.sort(key=other)",
        "with other:\n    pass",
        "with open('a', 'w'):\n    pass",
        "import other_module",
        "yield",
        "global counter\ncounter = 1",
        "def change(): pass",
        "assert other",
    ],
)
def test_what_may_change_an_attribute(middle):
    assert not is_accepted("order.total", middle)


@pytest.mark.parametrize(
    ("expression", "middle", "expected"),
    [
        ("RATE * 2", "other()", True),
        ("[1, 2]", "a = 1", True),
        ("counter + 1", "a = 1", True),
        ("counter + 1", "other()", True),
        ("order.size", "a = 1", True),
        ("order.size", "print('ran')", False),
        ("len(prices)", "a = 1\nb = a + 2", True),
        ("len(prices)", "print('ran')", False),
        ("len(prices)", "found = []\nfound.append(1)", False),
        ("other(prices)", "a = other.name", True),
        ("other.pop()", "a = 1", False),
        ("next(other)", "a = 1", False),
        ("order.total is None", "other()", False),
    ],
)
def test_what_an_expression_reads(expression, middle, expected):
    assert is_accepted(expression, middle) == expected


@pytest.mark.parametrize(
    ("definitions", "middle"),
    [
        ("class A:\n    def __getattr__(self, name): return 1", "a = other.name"),
        ("class A:\n    name = property(other)", "a = other.name"),
        ("class A(logging.Handler): pass", "logging.info('ran')"),
        ("logging.getLogger().addHandler(1)", "logging.info('ran')"),
        ("import sys\nsys.stdout = 1", "print('ran')"),
        ("def print(a): pass", "print('ran')"),
        ("from collections import defaultdict", "a = other[0]"),
    ],
)
def test_code_of_the_workspace_that_runs_unseen(definitions, middle):
    assert not is_accepted("order.total", middle, definitions)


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
        "def f(order, prices, other):\n    first = order.total\n"
        + textwrap.indent(last, "    ")
    )
    workspace = Workspace.from_texts(".", {"_main.py": program + "\n"})
    location = locate_by_pattern(
        "_main.py", r"first = (order\.total)\n    \w", True, workspace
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
