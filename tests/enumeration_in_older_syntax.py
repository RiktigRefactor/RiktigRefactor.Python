"""The programs of the enumeration without the match statement, which is new in Python 3.10, and without assignment
expressions and positional-only parameters, which are new in Python 3.8."""

import re
import textwrap

_IN_PLACE_OF_MATCH = {
    "match kind, args:": """
        if kind == "deposit" and len(args) == 1 and args[0] > 0:
            [amount] = args
            self.balance += amount
            delta = amount
        elif kind == "withdraw" and len(args) == 1 and args[0] <= self.balance:
            [amount] = args
            self.balance -= amount
            delta = -amount
            fee += 1
        elif kind == "transfer" and len(args) == 2 and args[0] <= self.balance:
            [amount, other] = args
            self.balance -= amount
            other.balance += amount
            other.history.append(("in", amount))
            delta = -amount
        else:
            rejected.append(kind)
            continue
        """,
    "match subject:": """
        missing = object()
        is_mapping = isinstance(subject, collections.abc.Mapping)
        size = subject.get("size", missing) if is_mapping else missing
        if size is not missing:
            return f"size {size}"
        elif isinstance(subject, AsyncGenerator):
            return "steps"
        else:
            return "other"
        """,
    "match shape:": """
        if isinstance(shape, Square):
            side = shape.side
            print("square", side, shape.grow(by=side).side)
        else:
            print("other", shape.grow(by=1).side)
        """,
    "match order.status, len(order.items):": """
        st, n = order.status, len(order.items)
        if st == Status.NEW and n == 0:
            return "empty"
        elif st == Status.NEW and n > 2:
            return "big new"
        elif st in (Status.PAID, Status.SHIPPED):
            return "done " + str(st.value) + " x" + str(n)
        else:
            return "small new"
        """,
    "match character:": """
        if character == "-":
            state = "dash"
        elif character in ("a", "b", "x") and state != "dash":
            found = character
            state = "letter " + found
        elif character.isdigit():
            digit = character
            state = "digit " + digit
        else:
            state = "other"
        """,
}
_MATCH_STATEMENT = re.compile(
    r"^(?P<indentation> *)(?P<header>match .*:)\n(?:(?P=indentation) +.*\n|\n(?=(?P=indentation) ))+",
    re.MULTILINE,
)


def _without_match(text: str) -> str:
    return _MATCH_STATEMENT.sub(
        lambda match: textwrap.indent(
            textwrap.dedent(_IN_PLACE_OF_MATCH[match.group("header")]).lstrip("\n"),
            match.group("indentation"),
        ),
        text,
    )


_IN_PYTHON_3_8 = {
    "counts: dict[str, int] = {}": "counts = {}",
    "shapes: list[Shape] = ": "shapes = ",
    'pkgutil.resolve_name("parts:double")': 'getattr(importlib.import_module("parts"), "double")',
}

_IN_PYTHON_3_7 = {
    "    @functools.cached_property\n    def subtotal(self):": """    @property
    def subtotal(self):
        if "subtotal" not in self.__dict__:
            self.__dict__["subtotal"] = self.compute_subtotal()
        return self.__dict__["subtotal"]

    def compute_subtotal(self):""",
    r"""
            if (m := re.fullmatch(r"\s*\[(.*)\]\s*", value)):
""": r"""
            m = re.fullmatch(r"\s*\[(.*)\]\s*", value)
            if m:
""",
    r"""
        if (match := re.match(r"(\w+)=(\d+)", line)) and match.group(1) != previous:
""": r"""
        match = re.match(r"(\w+)=(\d+)", line)
        if match and match.group(1) != previous:
""",
    """
    tops = [best := number if index == 0 else max(best, number) for index, (_, number) in enumerate(kept[:2])]
""": """
    tops = []
    for index, (_, number) in enumerate(kept[:2]):
        best = number if index == 0 else max(best, number)
        tops.append(best)
""",
    "def scaled(value, /, by=2,": "def scaled(value, by=2,",
    "from typing import Protocol\n": "",
    "(Protocol)": "",
}


_IN_PYTHON_3_6 = {
    "EVENTS = []\n": """EVENTS = []


@contextlib.contextmanager
def nullcontext(value):
    yield value
""",
    "contextlib.nullcontext(": "nullcontext(",
    """def __getattr__(name):
    if name == "lazy_part":
        return fallback
    raise AttributeError(name)
""": "lazy_part = fallback\n",
    "from dataclasses import dataclass, field\n": "",
    """@dataclass
class Item:
    sku: str
    qty: int
    price: float = 1.0
    tags: list = field(default_factory=list)
""": """class Item:
    def __init__(self, sku, qty, price=1.0, tags=None):
        self.sku = sku
        self.qty = qty
        self.price = price
        self.tags = tags or []
""",
    "async def fetch_price(": """def run(coroutine):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    return loop.run_until_complete(coroutine)


async def fetch_price(""",
    "asyncio.run(": "run(",
}

_IN_PYTHON_3_5 = {
    "(contextlib.AbstractContextManager):\n": ":\n    def __enter__(self):\n        return self\n\n",
    'f"{self.first} {self.scale(1, factor=5)}"': '"{} {}".format(self.first, self.scale(1, factor=5))',
    """f"{Report.area(width=2, height=3)} {tables.heading(text='inner')}\"""": '"{} {}".format(Report.area(width=2, height=3), tables.heading(text="inner"))',
    'f"== {text} =="': '"== {} ==".format(text)',
    'f"filled {len(box)}"': '"filled {}".format(len(box))',
    'f"size {size}"': '"size {}".format(size)',
    'f"Grid({self.width!r}, {self.scale})"': '"Grid({!r}, {})".format(self.width, self.scale)',
    'f"{shape.area():>{shape.size + 4}}|"': '"{:>{}}|".format(shape.area(), shape.size + 4)',
    'f"{name:<{width}}|{amount:>8.2f}|{classify(order)}"': '"{:<{}}|{:>8.2f}|{}".format(name, width, amount, classify(order))',
    'f"{prefix}: real"': '"{}: real".format(prefix)',
    "def __set_name__(self, owner, name):": "def __init__(self, name):",
    "Positive()": 'Positive("rate")',
    "from collections.abc import AsyncGenerator, Mapping\n": """from collections.abc import Mapping


class HasAsend(type):
    def __instancecheck__(cls, value):
        return hasattr(value, "asend")


class AsyncGenerator(metaclass=HasAsend):
    pass
""",
    """    def __init_subclass__(cls, prefix="p", **kw):
        super().__init_subclass__(**kw)
        cls.label = prefix + str(len(Plugin.registry))
        Plugin.registry.append(cls)
""": """    def register(cls, prefix="p"):
        cls.label = prefix + str(len(Plugin.registry))
        Plugin.registry.append(cls)
        return cls
""",
    'class Discount(Plugin, prefix="d"):': '@functools.partial(Plugin.register, prefix="d")\nclass Discount(Plugin):',
}


_REPLACEMENTS = {
    (3, 9): _IN_PYTHON_3_8,
    (3, 8): _IN_PYTHON_3_7,
    (3, 7): _IN_PYTHON_3_6,
    (3, 6): _IN_PYTHON_3_5,
}
VERSIONS_WITH_SOMETHING_NEW = [(3, 10), *_REPLACEMENTS]


def without_what_is_new_in(version: "tuple[int, int]", text: str) -> str:
    if version == (3, 10):
        return _without_match(text)
    for new, old in _REPLACEMENTS[version].items():
        text = text.replace(new, old)
    return text
