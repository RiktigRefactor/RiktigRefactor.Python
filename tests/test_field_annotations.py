"""Which annotations of a parameter can become those of a dataclass field."""

import sys
import textwrap

import pytest

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.field_annotations import can_annotate_a_field
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.workspace import Workspace

PROGRAM = textwrap.dedent("""\
    import abc
    import collections.abc
    import dataclasses
    import enum
    import typing
    from dataclasses import InitVar as IV, KW_ONLY as KW, dataclass
    from typing import ClassVar as CV, Dict, Generic, List, NewType, Optional, TypeVar

    import numpy

    import other

    T = TypeVar("T")
    UserId = NewType("UserId", int)
    Prices = Dict[str, "Order"]
    Hidden = typing.ClassVar
    computed = print("computed")

    @dataclass
    class Order: ...
    class Color(enum.Enum): ...
    class Shape(abc.ABC): ...
    class Box(Generic[T]): ...
    class Meta(type):
        def __or__(cls, other): return cls
    class Odd(metaclass=Meta): ...
    @print
    class Printed: ...

    def f(a: ANNOTATION): ...
    """)
OTHER = "from typing import ClassVar as Hidden\nclass Item: ...\n"


def is_accepted(annotation: str) -> bool:
    workspace = Workspace.from_texts(
        ".",
        {"main.py": PROGRAM.replace("ANNOTATION", annotation), "other.py": OTHER},
    )
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    file = workspace.file("main.py")
    function = file.tree.body[-1]
    return can_annotate_a_field(context, file, function.args.args[0].annotation)


@pytest.mark.parametrize(
    "annotation",
    [
        "int",
        "None",
        "Order",
        "Color",
        "Odd",
        "other.Item",
        "T",
        "UserId",
        "Prices",
        "typing.Any",
        "List[Order]",
        "Optional[UserId]",
        "Dict[str, List[int]]",
        "typing.Callable[[int], Order]",
        "typing.Callable[..., None]",
        "'Order'",
        "'List[Order]'",
        "'int | None'",
        "'NotDefined'",
    ],
)
def test_accepted(annotation):
    assert is_accepted(annotation)


@pytest.mark.skipif(sys.version_info < (3, 10), reason="unions with | are new in 3.10")
@pytest.mark.parametrize(
    "annotation",
    ["int | None", "Order | None", "Color | None", "Shape | int", "list[Order] | None"],
)
def test_union_accepted(annotation):
    assert is_accepted(annotation)


@pytest.mark.parametrize(
    "annotation",
    [
        "CV",
        "CV[int]",
        "IV[int]",
        "Hidden",
        "other.Hidden",
        "typing.ClassVar",
        "dataclasses.KW_ONLY",
        "'CV'",
        "'CV[int]'",
        "'Hidden'",
        "'other.Hidden'",
        "'not an annotation'",
    ],
)
def test_meaning_something_else_to_dataclass_is_refused(annotation):
    assert not is_accepted(annotation)


@pytest.mark.parametrize(
    "annotation",
    [
        "Box['money']",
        "Odd | None",
        "List[Odd]",
        "Order.kind",
        "Printed",
        "computed",
        "print()",
        "List[int, int]",
        "numpy.ndarray",
        "not_defined",
    ],
)
def test_evaluation_that_may_run_code_or_raise_is_refused(annotation):
    assert not is_accepted(annotation)
