"""Rename of a method or an attribute with `trustTypeHints`: what a hint settles, and what goes on being refused."""

import importlib
import json
import sys
import textwrap
import typing

import pytest

from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.cli import main
from riktigrefactor.library_of_the_running_python import _described
from riktigrefactor.names_of_standard_bases import NAMES_OF_STANDARD_BASES
from riktigrefactor.protocol import Position, Refused, RenameRequest, Success
from riktigrefactor.rename import rename
from riktigrefactor.target_python import RUNNING_PYTHON
from riktigrefactor.workspace import Workspace

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 6), reason="annotations of variables are new in Python 3.6"
)

_CLASSES = """\
import typing
from typing import Any, Iterator, Optional, Protocol, Self, TypeVar, Union, cast

class Order:
    def save(self):
        return "order"

    def copy_of(self) -> Self:
        return self

class RushOrder(Order):
    def save(self):
        return "rush"

class Invoice:
    def save(self):
        return "invoice"

class Note:
    pass

class CanSave(Protocol):
    def save(self): ...

T = TypeVar("T")

"""


def _rename(text, name="def save", new_name="store", **options):
    options.setdefault("trust_type_hints", True)
    line, column = next(
        (number, line.index(name) + 1 + len(name) - len(name.split(" ")[-1]))
        for number, line in enumerate(text.splitlines(), 1)
        if name in line
    )
    request = RenameRequest("main.py", Position(line, column), new_name, **options)
    return rename(request, Workspace.from_texts("/project", {"main.py": text}))


def _program(code):
    return _CLASSES + textwrap.dedent(code)


def _renamed_lines(result, text):
    """The lines of the program after the classes where the rename changes something."""
    lines = text.splitlines()
    first = len(_CLASSES.splitlines())
    return [
        lines[edit.start.line - 1].strip()
        for edit in result.edits
        if edit.start.line > first
    ]


_SETTLED_AS_THE_METHOD = {
    "a parameter": "def f(order: Order): order.save()",
    "a string": "def f(order: 'Order'): order.save()",
    "a string with an optional": "def f(order: 'Order | None'): order.save()",
    "a subclass": "def f(order: RushOrder): order.save()",
    "a keyword-only parameter": "def f(*, order: Order = None): order.save()",
    "a variable that is only declared": "order: Order\norder.save()",
    "a variable with a value": "def f(x):\n    order: Order = x\n    order.save()",
    "an assignment of a parameter": "def f(order: Order):\n    other = order\n    other.save()",
    "the result of a function": "def make() -> Order: return Order()\nmake().save()",
    "a variable with the result of a function": "def make() -> Order: ...\norder = make()\norder.save()",
    "the result of a coroutine": "async def make() -> Order: ...\nasync def f(): (await make()).save()",
    "Optional": "def f(order: Optional[Order]):\n    if order: order.save()",
    "a union with None": "def f(order: Order | None):\n    if order is not None: order.save()",
    "a union with a class without the name": "def f(order: Union[RushOrder, None, int]): order.save()",
    "Self": "def f(order: Order): order.copy_of().save()",
    "a loop over a list": "def f(orders: list[Order]):\n    for order in orders: order.save()",
    "a comprehension": "def f(orders: typing.Sequence[Order]): return [o.save() for o in orders]",
    "an item of a list": "def f(orders: list[Order]): orders[0].save()",
    "a part of a list": "def f(orders: list[Order]):\n    for order in orders[1:]: order.save()",
    "the values of a dict": "def f(orders: dict[str, Order]):\n    for order in orders.values(): order.save()",
    "the items of a dict": "def f(orders: dict[str, Order]):\n    for key, order in orders.items(): order.save()",
    "an item of a dict": "def f(orders: dict[str, Order]): orders['a'].save()",
    "get of a dict": "def f(orders: dict[str, Order]): orders.get('a').save()",
    "enumerate": "def f(orders: list[Order]):\n    for n, order in enumerate(orders): order.save()",
    "a tuple": "def f(pair: tuple[int, Order]):\n    n, order = pair\n    order.save()",
    "a generator": "def all_orders() -> Iterator[Order]: yield Order()\nfor order in all_orders(): order.save()",
    "variable arguments": "def f(*orders: Order):\n    for order in orders: order.save()",
    "a cast": "def f(x): cast(Order, x).save()",
    "a cast to a string": "def f(x): cast('Order', x).save()",
    "isinstance": "def f(x):\n    if isinstance(x, Order): x.save()",
    "isinstance after and": "def f(x): return isinstance(x, Order) and x.save()",
    "isinstance in an assertion": "def f(x: Any):\n    assert isinstance(x, Order)\n    x.save()",
    "a guard": "def f(x: object):\n    if not isinstance(x, Order): return\n    x.save()",
    "the rest of a union": "def f(x: Order | Invoice):\n    if isinstance(x, Invoice): return\n    x.save()",
    "a class": "def f(kind: type[Order]): kind().save()",
    "an alias of a type": "Orders = list['Order']\ndef f(orders: Orders):\n    for order in orders: order.save()",
    "an attribute declared in the class": "class Shop:\n    order: Order\ndef f(shop: Shop): shop.order.save()",
    "an attribute declared in __init__": "class Shop:\n    def __init__(self, x):\n        self.order: Order = x\n    def f(self): self.order.save()",
    "an attribute assigned a parameter": "class Shop:\n    def __init__(self, order: Order):\n        self.order = order\n    def f(self): self.order.save()",
    "an attribute assigned a new object": "class Shop:\n    def __init__(self):\n        self.order = Order()\n    def f(self): self.order.save()",
    "a property": "class Shop:\n    @property\n    def order(self) -> Order: ...\n    def f(self): self.order.save()",
    "a chain that depends on itself": "class Node:\n    next: Node\n    order: Order\ndef f(node: Node):\n    while node:\n        node.order.save()\n        node = node.next",
    "a test in a comprehension": "def f(xs): return [x.save() for x in xs if isinstance(x, Order)]",
    "a loop over a new list": "def f(a: Order, b: Order):\n    for order in [a, b]: order.save()",
    "an asynchronous context manager": "class Shop:\n    async def __aenter__(self) -> Order: ...\nasync def f(shop: Shop):\n    async with shop as order: order.save()",
    "an asynchronous loop": "class Shop:\n    def __aiter__(self) -> typing.AsyncIterator[Order]: ...\nasync def f(shop: Shop):\n    async for order in shop: order.save()",
    "a context manager": "import contextlib\n@contextlib.contextmanager\ndef opened() -> Iterator[Order]: yield Order()\ndef f():\n    with opened() as order: order.save()",
}


@pytest.mark.parametrize("code", _SETTLED_AS_THE_METHOD.values(), ids=_SETTLED_AS_THE_METHOD)  # fmt: skip
def test_a_use_that_a_hint_settles_is_renamed(code):
    program = _program(code)

    result = _rename(program)

    assert isinstance(result, Success), result.reasons[0]
    assert ["save(" in line for line in _renamed_lines(result, program)] == [True]
    assert "type-hint-trusted" in {warning.code for warning in result.warnings}


@pytest.mark.parametrize("code", _SETTLED_AS_THE_METHOD.values(), ids=_SETTLED_AS_THE_METHOD)  # fmt: skip
def test_a_refusal_suggests_the_option_that_settles_it(code):
    result = _rename(_program(code), trust_type_hints=False)

    assert "trustTypeHints" in result.reasons[0].suggestion


_SETTLED_AS_ANOTHER_OBJECT = {
    "an unrelated class": "def f(invoice: Invoice): invoice.save()",
    "a class of Python": "import pathlib\ndef f(path: pathlib.Path): path.save()",
    "a collection": "def f(names: list[str]): names.save()",
    "a union": "def f(x: Invoice | str | None): x.save()",
    "self of a class in a function": "import json\ndef f():\n    class Local(json.JSONEncoder):\n        def run(self): self.save()",
    "self in a method with a decorator that is not known": "def same(function): return function\nclass Shop:\n    @same\n    def a(self): self.save()",
    "a class with a base class of a library": "import collections\nclass Book(collections.UserDict):\n    def save(self): ...\ndef f(book: Book): book.save()",
}


@pytest.mark.parametrize("code", _SETTLED_AS_ANOTHER_OBJECT.values(), ids=_SETTLED_AS_ANOTHER_OBJECT)  # fmt: skip
def test_a_use_that_a_hint_says_is_on_another_object_stays(code):
    program = _program(code)

    result = _rename(program)

    assert isinstance(result, Success), result.reasons[0]
    assert _renamed_lines(result, program) == []
    assert "type-hint-trusted" in {warning.code for warning in result.warnings}


_NOT_SETTLED = {
    "no hint": ("def f(order): order.save()", "order has no type hint"),
    "Any": ("def f(order: Any): order.save()", "Any does not say"),
    "object": ("def f(order: object): order.save()", "object can be an object of any class"),
    "a protocol": ("def f(order: CanSave): order.save()", "CanSave is a protocol"),
    "an abstract collection": ("def f(order: typing.Iterable[int]): order.save()", "Iterable can be"),
    "a type variable": ("def f(order: T): order.save()", "T is a type variable"),
    "a union with a class that has the name": ("def f(order: Order | Invoice): order.save()", "Invoice, which may have save"),
    "a value that contradicts the hint": ("def f(x: Invoice):\n    order: Order = x\n    order.save()", "the code gives it"),
    "a default that contradicts the hint": ("def f(order: Order = 'none'): order.save()", "the code gives it"),
    "a result that contradicts the hint": ("def make() -> Order: return Invoice()\nmake().save()", "returns something else"),
    "a test that contradicts the hint": ("def f(order: Invoice):\n    if isinstance(order, Order): order.save()", "contradict"),
    "a function without a hint": ("def make(): return Order()\nmake().save()", "make has no type hint for what it returns"),
    "a decorated function": ("def twice(f): return f\n@twice\ndef make() -> Order: ...\nmake().save()", "decorator twice"),
    "assigned after a test": ("def f(x, y):\n    if isinstance(x, Order):\n        x = y\n        x.save()", "x has no type hint"),
    "assigned in a loop after a test": ("def f(x, y):\n    if isinstance(x, Order):\n        while y:\n            x.save()\n            x = y", "has no type hint"),
    "tested in another function": ("def f(x):\n    if isinstance(x, Order):\n        return lambda: x.save()\n    x = 1", "x has no type hint"),
    "an attribute that other code sets": ("class Shop:\n    def __init__(self):\n        self.order = Order()\n    def f(self): self.order.save()\ndef g(shop): shop.order = 1", "shop has no type hint"),
    "an attribute of a library's subclass": ("import threading\nclass Shop(threading.Thread):\n    def __init__(self):\n        self.order = Order()\n    def f(self): self.order.save()", "from outside the workspace"),
    "a class that the method's class is based on": (
        "class Book(dict, Order): ...\ndef f(book: dict): book.save()",
        "an object of dict can be an object of Book",
    ),
    "a list that other code can add to": (
        "def f():\n    orders = [Order()]\n    orders.append(Invoice())\n    for order in orders: order.save()",
        "what the items of an object of list are",
    ),
    "a copy that other code can add to": (
        "def f(known: list[Order]):\n    orders = sorted(known)\n    orders.append(Invoice())\n    for order in orders: order.save()",
        "what the items of an object of list are",
    ),
    "a name that is bound to another class later": (
        "class Other:\n    pass\nOther = Order\ndef f(order: Other): order.save()",
        "may be bound to another class",
    ),
    "a class whose metaclass decides what its objects are": (
        "class Meta(type):\n    def __instancecheck__(self, x): return True\nclass Kind(metaclass=Meta):\n    pass\ndef f(x):\n    if isinstance(x, Kind): x.save()",
        "x has no type hint",
    ),
    "a class that others register with": (
        "import abc\nclass Saver(abc.ABC):\n    pass\nSaver.register(int)\ndef f(x: Saver): x.save()",
        "Saver registers other classes",
    ),
    "a list without a type": ("def f(orders: list):\n    for order in orders: order.save()", "what the items of an object of list are"),
}  # fmt: skip


@pytest.mark.parametrize(("code", "why"), _NOT_SETTLED.values(), ids=_NOT_SETTLED)
def test_a_use_that_no_hint_settles_refuses(code, why):
    result = _rename(_program(code))

    assert result.reasons[0].code == "attribute-not-supported"
    assert why in result.reasons[0].message


@pytest.mark.parametrize("code", [code for code, _ in _NOT_SETTLED.values()], ids=_NOT_SETTLED)  # fmt: skip
def test_the_option_is_not_suggested_where_it_does_not_help(code):
    result = _rename(_program(code), trust_type_hints=False)

    assert "trustTypeHints" not in (result.reasons[0].suggestion or "")


@pytest.mark.skipif(sys.version_info < (3, 8), reason="Protocol is new in Python 3.8")
def test_a_hint_that_names_a_protocol_in_the_family_is_not_believed():
    result = _rename(
        _program(
            "class Saver(Protocol):\n    def run(self): ...\nclass Both(Saver, Order): ...\n"
            "def f(x: Saver): x.save()"
        )
    )

    assert "Saver is a protocol" in result.reasons[0].message


_BASED_ON_INT = """\
from typing import Dict, List, Optional, Tuple, Union, cast

class Order(int):
    def total(self): ...

Number = float
Prices = List["float"]

"""


@pytest.mark.parametrize(
    ("base", "hint"),
    [
        ("int", "float"),
        ("int", "complex"),
        ("float", "complex"),
        ("int", "Optional[float]"),
        ("int", "Union[str, complex]"),
        ("int", "'float'"),
        ("int", "Number"),
    ],
)
def test_a_hint_that_type_checkers_also_accept_another_type_for(base, hint):
    program = _BASED_ON_INT.replace("(int)", f"({base})")

    result = _rename(f"{program}def f(x: {hint}): x.total()", "def total")

    assert f"an object of {base} can be an object of Order" in (
        result.reasons[0].message
    )


@pytest.mark.parametrize(
    "code",
    [
        "def f(xs: List[float]):\n    for x in xs: x.total()",
        "def f(xs: Dict[str, complex]): xs['a'].total()",
        "def f(xs: Tuple[float, ...]): xs[0].total()",
        "def f(xs: Prices): xs[0].total()",
        "def make() -> float: ...\nmake().total()",
        "def f(x): cast(float, x).total()",
        "class Shop:\n    price: float\ndef f(shop: Shop): shop.price.total()",
        "def f(x: float):\n    if not isinstance(x, float): x.total()",
    ],
)
def test_such_a_hint_in_every_place_of_a_hint(code):
    result = _rename(_BASED_ON_INT + code, "def total")

    assert "an object of int can be an object of Order" in result.reasons[0].message


_KNOWS_BASES_FROM_TYPING = pytest.mark.skipif(
    sys.version_info < (3, 7),
    reason="a class based on typing.Dict is always refused before Python 3.7",
)

_CLASS_BASED_ON_NAMED_TUPLE = """\
import typing
from typing import NamedTuple

class Price(NamedTuple):
    cents: int
    def total(self): ...

"""


@_KNOWS_BASES_FROM_TYPING
@pytest.mark.parametrize(
    ("base", "hint"),
    [
        ("NamedTuple", "tuple"),
        ("NamedTuple", "typing.Tuple[int]"),
        ("typing.Dict", "dict"),
        ("typing.Dict[str, int]", "dict"),
        ("typing.DefaultDict[str, int]", "dict"),
        ("typing.List[int]", "list"),
        ("typing.Set[int]", "set"),
    ],
)
def test_a_hint_that_names_what_a_base_class_from_typing_stands_for(base, hint):
    program = _CLASS_BASED_ON_NAMED_TUPLE.replace("(NamedTuple)", f"({base})")

    result = _rename(f"{program}def f(x: {hint}): x.total()", "def total")

    assert result.reasons[0].code == "attribute-not-supported"
    assert "can be an object of Price" in result.reasons[0].message


@_KNOWS_BASES_FROM_TYPING
@pytest.mark.parametrize(
    ("base", "unrelated_hint"),
    [("NamedTuple", "dict"), ("typing.Dict[str, int]", "tuple")],
)
def test_a_hint_that_a_base_class_from_typing_does_not_stand_for(base, unrelated_hint):
    program = _CLASS_BASED_ON_NAMED_TUPLE.replace("(NamedTuple)", f"({base})")

    result = _rename(f"{program}def f(x: {unrelated_hint}): x.total()", "def total")

    assert isinstance(result, Success), result.reasons[0]
    assert [edit.start.line for edit in result.edits] == [6]


@_KNOWS_BASES_FROM_TYPING
@pytest.mark.parametrize(
    ("base", "hint"),
    [
        ("dict", "dict"),
        ("typing.Dict[str, int]", "typing.Dict[str, int]"),
        ("NamedTuple", "typing.Tuple[int]"),
    ],
)
def test_a_type_test_for_a_subclass_of_what_the_hint_names(base, hint):
    program = _CLASS_BASED_ON_NAMED_TUPLE.replace("(NamedTuple)", f"({base})")

    result = _rename(
        f"{program}def f(x: {hint}):\n    if isinstance(x, Price): x.total()",
        "def total",
    )

    assert isinstance(result, Success), result.reasons[0]
    assert [edit.start.line for edit in result.edits] == [6, 9]


@_KNOWS_BASES_FROM_TYPING
@pytest.mark.parametrize("base", ["dict", "typing.Dict[str, int]", "NamedTuple"])
def test_a_type_test_that_contradicts_the_hint(base):
    program = _CLASS_BASED_ON_NAMED_TUPLE.replace("(NamedTuple)", f"({base})")

    result = _rename(
        f"{program}def f(x: int):\n    if isinstance(x, Price): x.total()", "def total"
    )

    assert "contradict each other" in result.reasons[0].message


@_KNOWS_BASES_FROM_TYPING
@pytest.mark.parametrize(
    ("base", "hint"),
    [("typing.Dict[str, int]", "dict"), ("NamedTuple", "tuple")],
)
def test_another_class_with_the_name_that_is_based_on_what_the_hint_names(base, hint):
    program = _CLASS_BASED_ON_NAMED_TUPLE.replace("(NamedTuple)", f"({base})")

    result = _rename(
        f"{program}class Order:\n    def save(self): ...\n"
        f"class Other(Price):\n    def save(self): ...\n"
        f"def f(x: typing.Union[Order, {hint}]): x.save()"
    )

    assert f"it may also be an object of {hint}, which may have save too" in (
        result.reasons[0].message
    )


def _standard_classes_that_can_be_a_base():
    public = [f"typing.{name}" for name in vars(typing) if name[0] != "_"]
    for path in [*public, *NAMES_OF_STANDARD_BASES]:
        module, _, name = path.rpartition(".")
        base = getattr(importlib.import_module(module or "builtins"), name, None)
        if base is None:
            continue
        try:

            class Made(base):
                pass

        except Exception:  # not a class, or a final one
            continue
        if isinstance(Made, type):
            yield path, Made


def test_every_class_that_a_standard_base_class_gives_is_known():
    not_known = []
    for path, made in _standard_classes_that_can_be_a_base():
        module, _, name = path.rpartition(".")
        base = RUNNING_PYTHON.standard_object(module, name)
        known = {
            ancestor
            for found in RUNNING_PYTHON.classes_it_stands_for(base) or []
            for ancestor in RUNNING_PYTHON.mro_of(found)
        }
        not_known += [
            (path, given)
            for given in made.__mro__[1:]
            if _described(given, module, f"{name}.{given.__name__}") not in known
        ]

    assert not_known == []


def test_a_class_based_on_bytearray_is_refused_whatever_the_hint():
    program = _BASED_ON_INT.replace("(int)", "(bytearray)")

    result = _rename(f"{program}def f(x: bytes): x.total()", "def total")

    assert result.reasons[0].code == "attribute-not-supported"


def test_a_type_test_for_float_leaves_out_int():
    program = (
        _BASED_ON_INT + "def f(x: float):\n    if isinstance(x, float): x.total()\n"
    )

    result = _rename(program, "def total")

    assert isinstance(result, Success), result.reasons[0]
    assert [edit.start.line for edit in result.edits] == [4]


def test_the_new_name_on_an_object_of_the_class_refuses():
    result = _rename(_program("def f(order: Order): order.store"))

    assert result.reasons[0].code == "binding-would-change"


def test_a_class_that_is_a_value_needs_allow_open_class_too():
    program = _program("kinds = [Order]\ndef f(order: Order): order.save()")

    assert "allowOpenClass" in _rename(program).reasons[0].suggestion
    refused_without_hints = _rename(
        program, trust_type_hints=False, allow_open_class=True
    )
    assert "trustTypeHints" in refused_without_hints.reasons[0].suggestion
    result = _rename(program, allow_open_class=True)
    assert {"open-class", "type-hint-trusted"} <= {w.code for w in result.warnings}


def test_the_hint_is_named_once_at_its_place():
    program = _program("def f(order: Order):\n    order.save()\n    order.save()")

    result = _rename(program)

    [first, about_all] = [w for w in result.warnings if w.code == "type-hint-trusted"]
    assert "the type hint `order: Order`" in first.message
    assert first.location.start == Position(len(_CLASSES.splitlines()) + 1, 7)
    assert "(Order, RushOrder)" in about_all.message


def test_a_proven_rename_has_no_warning_about_hints():
    result = _rename("class Order:\n    def save(self): ...\nOrder().save()\n")

    assert [w.code for w in result.warnings] == ["visible-outside-workspace"]


def test_the_cursor_can_be_on_a_use_that_a_hint_settles():
    result = _rename(
        _program("def f(order: Order):\n    order.save()"), "    order.save"
    )

    assert isinstance(result, Success)


_COUNTER = """\
class Counter:
    def __init__(self):
        self.count = 0

    @property
    def is_empty(self):
        return self.count == 0

"""


def test_an_attribute_that_hints_settle_is_renamed():
    program = _COUNTER + textwrap.dedent("""\
        class Page:
            def __init__(self):
                self.count = 1

        def add(counter: Counter, page: Page):
            counter.count += page.count
        """)

    result = _rename(program, "count = 0", "total")
    column = Position(3, 14)
    result = rename(
        RenameRequest("main.py", column, "total", trust_type_hints=True),
        Workspace.from_texts("/project", {"main.py": program}),
    )

    assert isinstance(result, Success), result.reasons[0]
    assert [edit.start.line for edit in result.edits] == [3, 7, 14]


def test_an_attribute_on_an_object_without_a_hint_refuses():
    result = rename(
        RenameRequest("main.py", Position(3, 14), "total", trust_type_hints=True),
        Workspace.from_texts(
            "/project", {"main.py": _COUNTER + "def f(counter): return counter.count\n"}
        ),
    )

    assert "counter has no type hint (main.py:9)" in result.reasons[0].message


@pytest.mark.parametrize(
    "code",
    [
        "import functools\n@functools.singledispatch\ndef f(x): ...\n@f.register\ndef g(x: Order): ...\nkinds = list(f.registry)",
        "import dataclasses\n@dataclasses.dataclass\nclass Shop:\n    order: Order\nkinds = [f.type for f in dataclasses.fields(Shop)]",
        "import inspect\ndef g(x: Order): ...\nkinds = [p.annotation for p in inspect.signature(g).parameters.values()]",
    ],
    ids=["singledispatch", "fields of a dataclass", "signature"],
)
def test_code_that_visibly_gets_a_class_from_a_hint_refuses(code):
    result = _rename(_program(code))

    assert result.reasons[0].code == "dynamic-access-possible"


_SHOP = """\
class Shop:
    def make(self) -> Order: return Order()
    @staticmethod
    def made() -> Order: return Order()
    @property
    def order(self) -> Order: return Order()
    def __enter__(self) -> Order: return Order()
    def __exit__(self, *error): ...
    def __iter__(self) -> Iterator[Order]: ...
    def __getitem__(self, key) -> Order: ...
"""
_REPLACEMENTS = {
    "a method on the class": ("shop.make().save()", "Shop.make = lambda self: Invoice()"),
    "a method on an object": ("shop.make().save()", "def g(s: Shop): s.make = Invoice"),
    "a method on an object without a hint": ("shop.make().save()", "def g(s): s.make = Invoice"),
    "a method by its spelling": ("shop.make().save()", "setattr(Shop, 'make', Invoice)"),
    "a method by mock": ("shop.make().save()", "from unittest import mock\nmock.patch.object(Shop, 'make', Invoice)"),
    "a method that is deleted": ("shop.make().save()", "del Shop.make"),
    "a static method": ("Shop.made().save()", "Shop.made = Invoice"),
    "a property": ("shop.order.save()", "Shop.order = property(Invoice)"),
    "__enter__": ("\n    with shop as order: order.save()", "Shop.__enter__ = lambda self: Invoice()"),
    "__iter__": ("\n    for order in shop: order.save()", "Shop.__iter__ = lambda self: iter([Invoice()])"),
    "__getitem__": ("shop[0].save()", "Shop.__getitem__ = lambda self, key: Invoice()"),
}  # fmt: skip


@pytest.mark.parametrize(("use", "_"), _REPLACEMENTS.values(), ids=_REPLACEMENTS)
def test_the_result_of_a_method_that_nothing_replaces_is_believed(use, _):
    assert isinstance(_rename(_program(f"{_SHOP}def f(shop: Shop): {use}")), Success)


@pytest.mark.parametrize(
    ("use", "replacement"), _REPLACEMENTS.values(), ids=_REPLACEMENTS
)
def test_the_result_of_a_method_that_code_replaces_is_not_believed(use, replacement):
    result = _rename(_program(f"{_SHOP}def f(shop: Shop): {use}\n{replacement}"))

    assert "may replace" in result.reasons[0].message


def test_a_method_that_another_file_replaces_is_not_believed():
    program = _program(f"{_SHOP}def f(shop: Shop): shop.make().save()")
    other = "import main\nmain.Shop.make = lambda self: main.Invoice()\n"
    line = program.splitlines().index("    def save(self):") + 1

    result = rename(
        RenameRequest("main.py", Position(line, 9), "store", trust_type_hints=True),
        Workspace.from_texts("/project", {"main.py": program, "patch.py": other}),
    )

    assert "Shop.make (patch.py:2)" in result.reasons[0].message


def test_a_hinted_parameter_that_with_assigns_is_not_believed():
    result = _rename(
        _program(
            "import contextlib\ndef f(order: Order, x: Invoice):\n"
            "    with contextlib.nullcontext(x) as order: order.save()"
        )
    )

    assert "`with` gives order something else" in result.reasons[0].message


def test_self_of_a_method_with_an_unknown_decorator_is_named():
    result = _rename(
        _program(
            "def twice(f): return f\nclass Shop(Order):\n    @twice\n    def run(self): self.save()"
        )
    )

    assert "the parameter `self` of Shop.run" in result.warnings[0].message


def test_a_wrong_hint_is_named_since_the_rename_breaks_the_program():
    program = _program("def f(order: Order): return order.save()\nf(Invoice())")

    result = _rename(program)

    assert "`order: Order`" in result.warnings[0].message


@pytest.mark.parametrize("index", ["0.0", "1.0", "1 + 0j", "True", "-1"])
def test_an_index_of_a_pair_that_is_not_a_plain_integer(index):
    code = f"""\
        def show(pair: "tuple[Order, Order]"):
            pair[{index}].save()
        """

    assert _renamed_lines(_rename(_program(code)), _program(code)) == [
        f"pair[{index}].save()"
    ]


@pytest.mark.skipif(
    sys.version_info < (3, 15), reason="unpacking in comprehensions is new"
)
@pytest.mark.parametrize(
    "unpacked",
    [
        "{**each for each in [orders]}['a']",
        "[*each for each in [[Order()]]][0]",
    ],
)
def test_a_comprehension_that_unpacks_says_nothing_about_its_items(unpacked):
    code = f"""\
        def show(orders: "dict[str, Order]"):
            {unpacked}.save()
        """

    assert isinstance(_rename(_program(code)), Refused)


@pytest.mark.parametrize("hint", ["type[()]", "typing.Type[()]", "Optional[()]"])
def test_a_hint_without_arguments_says_nothing(hint):
    code = f"""\
        def show(order: "{hint}"):
            order.save()
        """

    result = _rename(_program(code))

    assert f"the type hint {hint} is not a type" in result.reasons[0].message


def test_the_commit_message_names_the_option(tmp_path, capsys):
    (tmp_path / "main.py").write_text(
        "class Order:\n    def save(self): ...\ndef f(order: Order): order.save()\n"
    )

    main(
        ["rename", "--workspace", str(tmp_path), "--file", "main.py", "--at", "2:9"]
        + ["--new-name", "store", "--trust-type-hints", "--commit-message"]
    )

    message = capsys.readouterr().out
    assert "! r Rename" in message
    assert "relied on trustTypeHints; warned type-hint-trusted" in message


def test_batch_swaps_two_methods_by_what_hints_say():
    program = (
        "class Order:\n    def save(self): ...\n    def load(self): ...\n"
        "def f(order: Order): order.save(), order.load()\n"
    )
    workspace = Workspace.from_texts("/project", {"main.py": program})
    actions = "\n".join(
        json.dumps(
            RenameRequest(
                "main.py", Position(line, 9), new_name, trust_type_hints=True
            ).to_json("/project")
        )
        for line, new_name in ((2, "load"), (3, "save"))
    )

    result = run_actions_together(
        parse_actions(actions, workspace), workspace, best_effort=False
    )

    assert result.status == BatchStatus.SUCCESS


def test_the_cursor_can_be_on_an_attribute_of_a_class_in_another_file():
    use = (
        "from counters import Counter\ndef f(counter: Counter): return counter.count\n"
    )
    workspace = Workspace.from_texts(
        "/project", {"main.py": use, "counters.py": _COUNTER}
    )
    cursor = Position(2, use.splitlines()[1].rindex("count") + 1)

    result = rename(
        RenameRequest("main.py", cursor, "total", trust_type_hints=True), workspace
    )

    assert isinstance(result, Success), result.reasons[0]
    assert [edit.file for edit in result.edits] == ["counters.py"] * 2 + ["main.py"]
