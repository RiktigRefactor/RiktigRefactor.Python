from __future__ import annotations

import sys

import pytest

from riktigrefactor.change_type_annotation import DESCRIPTOR, change_type_annotation
from riktigrefactor.protocol import (
    ChangeTypeAnnotationRequest,
    Location,
    Position,
    Success,
)
from riktigrefactor.workspace import Workspace

_BEFORE_PYTHON_3_14 = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="Python evaluates annotations later"
)
_SINCE_PYTHON_3_6 = pytest.mark.skipif(
    sys.version_info < (3, 6), reason="new in Python 3.6"
)


def _change(program: str, type_="int", files=None, **options) -> str:
    """The program with the new types, or the code and message of the refusal. The cursor is at the `^`."""
    offset = program.index("^")
    text = program.replace("^", "")
    line_start = text.rfind("\n", 0, offset) + 1
    position = Position(text.count("\n", 0, offset) + 1, offset - line_start + 1)
    workspace = Workspace.from_texts("/workspace", {"main.py": text, **(files or {})})
    result = change_type_annotation(
        ChangeTypeAnnotationRequest(
            "main.py", position, type=type_, experimental=True, **options
        ),
        workspace,
    )
    if isinstance(result, Success):
        return workspace.apply_edits(result.edits)["main.py"]
    return f"{result.reasons[0].code}: {result.reasons[0].message}"


# ---- the text that changes -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("def f(^x:str=1): pass\n", "def f(x:int=1): pass\n"),
        ("def ^f()->str: pass\n", "def f()->int: pass\n"),
        ("async def ^f() -> str: pass\n", "async def f() -> int: pass\n"),
        ("def f(*^x: str): pass\n", "def f(*x: int): pass\n"),
        ("def f(**^x: str): pass\n", "def f(**x: int): pass\n"),
        ("def f(é: 'ü', ^x: 'ü€'='😀'): pass\n", "def f(é: 'ü', x: int='😀'): pass\n"),
        ("def f(^x: 'a # b'): pass\n", "def f(x: int): pass\n"),
        ("def f(^x: (\n  str  # a\n)): pass\n", "def f(x: (\n  int  # a\n)): pass\n"),
        ("def f(^x: \\\n  str): pass\n", "def f(x: \\\n  int): pass\n"),
        ("def f(^x: 'a' \\\n  'b'): pass\n", "def f(x: int): pass\n"),
    ],
)
def test_only_the_text_of_the_type_changes(before, after):
    assert _change(before) == after


def test_a_quoted_type_is_another_type_than_one_without_quotes():
    assert _change("def f(^x: int): pass\n", "'int'") == "def f(x: 'int'): pass\n"


@pytest.mark.parametrize(
    ("old", "new"), [("int", " int "), ("dict[str,int]", "dict[str, int]")]
)
def test_the_same_type_in_another_layout_is_refused(old, new):
    found = _change(
        f"from __future__ import annotations\ndef f(^x: {old}): pass\n", new
    )

    assert found.startswith("type-not-changed")


def test_one_of_several_types_that_is_the_same_is_refused():
    found = _change(
        "def ^f(x: str) -> int: pass\n", None, types=(("x", "int"), ("return", "int"))
    )

    assert found.startswith("type-not-changed")


# ---- what the cursor is on -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "program",
    [
        "def f(^x): pass\n",
        "def ^f(x: int): pass\n",
        "def f():\n    ^x = 1\n",
        "class A:\n    def f(self):\n        self.^x = 1\n",
    ],
)
def test_without_a_type_the_refusal_suggests_the_other_refactoring(program):
    assert _change(program).startswith("not-annotated")


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize(
    "program",
    [
        "f = lambda ^x: x\n",
        "x = ^y = 1\n",
        "for ^x in []: pass\n",
        "(^x): str = 1\n",
        "class A: pass\nA.^x: str = 1\n",
        "class A:\n    (^x): str = 1\n",
    ],
)
def test_places_that_cannot_have_another_type(program):
    assert _change(program).startswith("not-annotatable")


def test_a_request_without_a_type():
    assert _change("def f(^x: str): pass\n", None).startswith("type-not-certain")
    location = Location("main.py", Position(1, 7), Position(1, 7))
    with pytest.raises(ValueError, match="required"):
        DESCRIPTOR.request_from_protocol(location, {})


# ---- the old type ----------------------------------------------------------------------------------------------------


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "old",
    [
        "print()",
        "missing",
        "missing.Type",
        "int[str]",
        "'int' | None",
        "Optional[int, str]",
        "Optional['1 +']",
        "Later",
        "Meta | None",
        "Union[Meta, None]",
        "Generic[int]",
        "shop.Order",
        "shop.computed",
        "typing.Missing",
        "str or int",
        "str if print() else int",
        pytest.param("f'{print()}'", marks=_SINCE_PYTHON_3_6),
        "[print(i) for i in ()]",
    ],
)
def test_old_types_that_may_do_something_when_they_are_evaluated(old):
    program = (
        "import shop, typing\nfrom typing import Optional, Union\n"
        "class M(type):\n    def __or__(cls, other): print(other)\n    def __hash__(cls): return print() or 1\n"
        "class Meta(metaclass=M): pass\n"
        "class Generic:\n    def __class_getitem__(cls, item): print(item)\n"
        f"def f(^x: {old}): pass\n"
        "class Later: pass\n"
    )
    shop = "class Order: pass\ndef __getattr__(name): print(name)\n"

    assert _change(program, files={"shop.py": shop}).startswith("old-type-not-certain")


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize(
    "old",
    ["missing", "missing()", "'missing'", "print()", "lambda: print", "int[str]"],
)
def test_old_types_that_are_never_evaluated(old):
    program = f"def f():\n    ^x: {old} = 1\n    return x\n"

    assert _change(program) == "def f():\n    x: int = 1\n    return x\n"


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize(
    "old",
    [
        "T",
        "list[T]",
        "lambda: T",
        "own",
        "[i for i in ()]",
        "super",
        "__class__",
    ],
)
def test_old_types_whose_names_are_not_of_the_module(old):
    program = (
        "def outer(T):\n    class A:\n        def f(self, own):\n"
        f"            ^x: {old} = 1\n            return x\n"
    )

    assert _change(program).startswith("old-type-not-certain")


@pytest.mark.skipif(
    not (3, 8) <= sys.version_info < (3, 14),
    reason="a syntax error in other versions",
)
@pytest.mark.parametrize("old", ["(y := 1)", "(yield)", "(yield from ())"])
def test_old_types_that_change_the_function(old):
    program = f"def f():\n    ^x: {old} = 1\n    return x\n"

    assert _change(program).startswith("old-type-not-certain")


@pytest.mark.skipif(sys.version_info < (3, 12), reason="new in Python 3.12")
@pytest.mark.parametrize(
    "program",
    ["def f[T](^x: T): pass\n", "class A[T]:\n    def f(self, ^x: T): pass\n"],
)
def test_an_old_type_that_is_a_type_parameter(program):
    assert _change(program).startswith("old-type-not-certain")


# ---- what reads it -----------------------------------------------------------------------------------------------------


@_SINCE_PYTHON_3_6
def test_a_variable_of_a_plain_class():
    program = (
        "class Order:\n    ^limit: object = 3\n    names = ['a', {'b': 1}]\n"
        "    @property\n    def is_full(self): return self.limit\n"
        "print(Order().is_full, isinstance(1, Order))\n"
    )

    assert "limit: int = 3" in _change(program)


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize(
    "program",
    [
        "from dataclasses import dataclass\n@dataclass\nclass A:\n    ^x: str = 1\n",
        "from dataclasses import dataclass\nclass A:\n    ^x: str = 1\ndataclass(A)\n",
        "from dataclasses import dataclass\nclass A:\n    ^x: str = 1\nprint(dataclass(type(A())))\n",
        "from dataclasses import dataclass\nclass A:\n    ^x: str = 1\n@dataclass\nclass B(A): pass\n",
        "from typing import NamedTuple\nclass A(NamedTuple):\n    ^x: str = 1\n",
        "from enum import Enum\nclass A(Enum):\n    ^x: str = 1\n",
        "from typing import Protocol\nclass A(Protocol):\n    ^x: str = 1\n",
        "class M(type): pass\nclass A(metaclass=M):\n    ^x: str = 1\n",
        "from pydantic import BaseModel\nclass A(BaseModel):\n    ^x: str = 1\n",
        "import attr\nclass A:\n    ^x: str = 1\nattr.s(A)\n",
        "class A:\n    ^x: str = 1\nprint(vars(type(A())))\n",
        "class A:\n    ^x: str = 1\nprint(A.__dict__)\n",
        "class A:\n    ^x: str = 1\n    y = print(locals())\n",
        "class A:\n    ^x: str = 1\n    def f(self, y=print(locals())): pass\n",
        "def f():\n    class A:\n        ^x: str = 1\n    return A\n",
        "^x: str = 1\nprint(__annotations__)\n",
    ],
)
def test_what_may_read_the_type_of_a_variable(program):
    assert _change(program).startswith("annotations-may-be-read")


def test_a_function_that_singledispatch_registers():
    program = (
        "from functools import singledispatch\n@singledispatch\ndef show(x): pass\n"
        "@show.register\ndef _(^x: str): pass\n"
    )

    assert _change(program).startswith("annotations-may-be-read")
