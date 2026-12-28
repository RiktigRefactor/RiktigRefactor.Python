"""Which decorators of a method Rename accepts, and which uses of a property."""

import sys

import pytest

from riktigrefactor import Position, RenameRequest, Workspace
from riktigrefactor.rename import rename

IMPORTS = """
import abc, contextlib, functools, typing
from functools import cache as cached
"""


def _is_accepted(body, statement="pass", *, trusts_type_hints=False):
    code = f"{IMPORTS}class Order(abc.ABC):\n{body}\n{statement}\n"
    lines = code.split("\n")
    line = next(i for i, text in enumerate(lines) if "def total" in text)
    result = rename(
        RenameRequest(
            "main.py",
            Position(line + 1, lines[line].index("total") + 1),
            "amount",
            trust_type_hints=trusts_type_hints,
        ),
        Workspace.from_texts("/w", {"main.py": code}),
    )
    return result.status == "success"


@pytest.mark.parametrize(
    ("decorators", "is_accepted"),
    [
        ("property", True),
        ("staticmethod", True),
        ("classmethod", True),
        ("functools.cached_property", True),
        ("functools.cache", True),
        ("cached", True),
        ("functools.lru_cache", True),
        ("functools.lru_cache(maxsize=3)", True),
        ("abc.abstractmethod", True),
        ("contextlib.contextmanager", True),
        ("typing.override", True),
        ("typing.final", True),
        ("property abc.abstractmethod", True),
        ("typing.override property", True),
        ("staticmethod functools.cache", True),
        ("abc.abstractmethod property", False),
        ("functools.cache property", False),
        ("classmethod property", False),
        ("property()", False),
        ("functools.singledispatchmethod", False),
        ("functools.partial", False),
        ("typing.overload", False),
        ("total.setter", False),
        ("cost.setter", False),
        ("unknown", False),
        ("property unknown", False),
    ],
)
def test_decorators(decorators, is_accepted):
    lines = "".join(f"    @{decorator}\n" for decorator in decorators.split())
    assert _is_accepted(f"{lines}    def total(self): pass") == is_accepted


GETTER = "    @property\n    def total(self): return 1\n"
SETTER = "    @total.setter\n    def total(self, value): pass\n"


@pytest.mark.parametrize(
    ("body", "is_accepted"),
    [
        (GETTER + SETTER, True),
        (GETTER + SETTER + SETTER.replace("setter", "deleter"), True),
        (GETTER + "    cost = 3\n" + SETTER, True),
        (GETTER + GETTER, False),
        (SETTER + GETTER, False),
        (GETTER + "    def total(self): pass", False),
        (GETTER + "    cost = total", False),
        (GETTER + "    del total", False),
        pytest.param(
            GETTER + "    total: int",
            False,
            marks=pytest.mark.skipif(
                sys.version_info < (3, 6), reason="new in Python 3.6"
            ),
        ),
        (GETTER + SETTER.replace("def total", "def cost"), False),
        (GETTER + "    if True:\n" + SETTER.replace("    ", "        "), False),
        ("    def total(self): pass\n    cost = property(total)", False),
    ],
)
def test_parts_of_a_property(body, is_accepted):
    assert _is_accepted(body) == is_accepted


@pytest.mark.parametrize(
    ("statement", "is_accepted"),
    [
        ("Order().total = 1", True),
        ("Order().total += 1", True),
        ("del Order().total", True),
        ("Order().total, x = 1, 2", True),
        ("class Big(Order):\n    def show(self): self.total = 1", True),
        ("Order.total = 1", False),
        ("Order.total", False),
        ("class Big(Order):\n    total = 1", False),
        ("class Big(Order):\n    def total(self): pass\nBig().total = 1", False),
        ("class Big(Order):\n    def total(self): pass\nBig().total()", True),
        ("class Big(Order):\n    def show(self): self.amount = 1", False),
        ("setattr(Order(), 'to' + 'tal', 1)", False),
        ("def show(order): order.total = 1", False),
    ],
)
def test_uses_of_a_property(statement, is_accepted):
    assert _is_accepted(GETTER + SETTER, statement) == is_accepted


@pytest.mark.parametrize(
    ("hint", "is_accepted"), [("Order", True), ("typing.Type[Order]", False)]
)
def test_assignment_by_type_hint(hint, is_accepted):
    statement = f"def show(order: {hint}): order.total = 1"
    assert _is_accepted(GETTER, statement, trusts_type_hints=True) == is_accepted


@pytest.mark.parametrize(
    ("decorator", "is_accepted"),
    [("property", True), ("functools.cache", True), ("unknown", False)],
)
def test_self_in_a_decorated_method_of_another_class(decorator, is_accepted):
    statement = f"class Shop:\n    @{decorator}\n    def show(self): self.total"
    assert _is_accepted(GETTER, statement) == is_accepted


def test_self_in_a_setter_of_another_class():
    statement = "class Shop:\n" + GETTER.replace("total", "show")
    statement += SETTER.replace("total", "show").replace("pass", "self.total")
    assert _is_accepted(GETTER, statement)
