"""`allowAnnotationReaders` of Add and Change Type Annotation: the user vouches for what may read the types."""

from __future__ import annotations

import json
import sys

import pytest
from running_python import save_the_running_version_for
from test_mcp import call, result_of

from riktigrefactor import cli
from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.change_type_annotation import change_type_annotation
from riktigrefactor.protocol import ChangeTypeAnnotationRequest, Position, Success
from riktigrefactor.workspace import Workspace

_BEFORE_PYTHON_3_14 = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="Python evaluates annotations later"
)
_SINCE_PYTHON_3_6 = pytest.mark.skipif(
    sys.version_info < (3, 6), reason="new in Python 3.6"
)

CHECKED = "def check(function): return function\n\n@check\ndef total(price: str): return price\n"
WARNING = (
    "the decorator check may read the annotations of total, and do something else when it "
    "has them."
)


def _changed(program: str, files=None, **options):
    """The result of giving what is at the `^` the type `"int"`, with the option unless it says otherwise."""
    offset = program.index("^")
    text = program.replace("^", "")
    line_start = text.rfind("\n", 0, offset) + 1
    position = Position(text.count("\n", 0, offset) + 1, offset - line_start + 1)
    if "types" not in options:
        options = {"type": '"int"', **options}
    options = {"allow_annotation_readers": True, **options}
    return change_type_annotation(
        ChangeTypeAnnotationRequest("main.py", position, experimental=True, **options),
        Workspace.from_texts("/workspace", {"main.py": text, **(files or {})}),
    )


def _warned_places(result) -> list[str]:
    assert isinstance(result, Success), result
    assert {warning.code for warning in result.warnings} <= {
        "annotation-reader-assumed"
    }
    return [
        f"{warning.location.file}:{warning.location.start.line}"
        for warning in result.warnings
    ]


def _refusal(result) -> str:
    assert not isinstance(result, Success), result
    return result.reasons[0].code


# ---- what gets a warning -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("program", "lines"),
    [
        ("@check\n@log\ndef f(^x: str): pass\n", [1, 2]),
        ("import click\ndef f(^x: str): pass\nclick.run(f)\nclick.echo(f)\n", [3, 4]),
        ("import inspect\ndef f(^x: str): pass\ninspect.signature(f)\n", [3]),
        (
            "import typing\ndef show(g): typing.get_type_hints(g)\n"
            "def f(^x: str): pass\nshow(f)\n",
            [4],
        ),
        (
            "import pydoc\nclass A:\n    def __init__(self, ^x: str): pass\n"
            "print(help(A))\n",
            [1, 4],
        ),
        (
            "import click, flask\nclass A(click.B, flask.C):\n"
            "    @check\n    def f(self, ^x: 'str'): pass\n",
            [3, 2, 2],
        ),
        (
            "class R:\n    def register(self, f): return f\nr = R()\n"
            "@r.register\ndef f(^x: str): pass\n",
            [4],
        ),
    ],
)
def test_each_reader_of_a_function_has_a_warning(program, lines):
    assert _warned_places(_changed(program)) == [f"main.py:{line}" for line in lines]


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize(
    ("program", "lines"),
    [
        ("import pydantic\nclass A(pydantic.BaseModel):\n    ^x: 'str' = 1\n", [2]),
        ("from enum import Enum\nclass A(Enum):\n    ^x: str = 1\n", [2]),
        ("class A:\n    ^x: str = 1\n    y = a()\n    z = b()\n", [3, 4]),
        ("class A:\n    ^x: str = 1\nprint(A)\nprint(A)\n", [3, 4]),
        (
            "from dataclasses import dataclass\nclass A:\n    ^x: str = 1\n"
            "dataclass(type(A()))\n",
            [4],
        ),
        ("def f():\n    class A:\n        ^x: str = 1\n", [2]),
        ("^x: str = 1\ndef f(g): return g.__annotations__\n", [2]),
    ],
)
def test_each_reader_of_a_variable_has_a_warning(program, lines):
    assert _warned_places(_changed(program)) == [f"main.py:{line}" for line in lines]


def test_a_reader_has_one_warning_for_several_types():
    program = "@check\ndef ^f(x: str, y: str) -> str: pass\n"
    types = (("x", '"int"'), ("y", '"int"'), ("return", '"int"'))

    assert _warned_places(_changed(program, types=types)) == ["main.py:1"]


def test_where_nothing_reads_the_type_there_is_no_warning():
    assert _warned_places(_changed("import click\ndef f(^x: str): pass\n")) == []


# ---- what is still refused -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "program",
    [
        "import functools\n@functools.singledispatch\ndef f(^x: str): pass\n",
        "import functools\ndef f(^x: str): pass\nfunctools.singledispatch(f)\n",
        "from functools import singledispatch as by_type\n@by_type\ndef show(x): pass\n"
        "@log\n@show.register\ndef f(^x: str): pass\n",
        "from functools import singledispatch\n@singledispatch\ndef show(x): pass\n"
        "def f(^x: str): pass\nshow.register(f)\n",
        "import typing\ndef f(^x: str): pass\ntyping.get_type_hints(obj=f)\n",
        "from typing import get_type_hints as hints\ndef f(^x: str): pass\nhints(f)\n",
        "import inspect\ndef f(^x: str): pass\ninspect.signature(f)\n"
        "inspect.get_annotations(f)\n",
        "class A:\n    def f(self, ^x: str): pass\nprint(A().f.__annotations__)\n",
        "def f(^x: str): pass\ngetattr(f, '__annotations__')\n",
    ],
)
def test_what_exists_to_use_the_types_of_a_function(program):
    assert _refusal(_changed(program)) == "annotations-may-be-read"


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize(
    "program",
    [
        "import dataclasses\n@dataclasses.dataclass(eq=False)\nclass A:\n    ^x: str = 1\n",
        "from dataclasses import dataclass as fields\n@fields\nclass A:\n    ^x: str = 1\n",
        "import dataclasses\nclass A:\n    ^x: str = 1\ndataclasses.dataclass(eq=False)(A)\n",
        "import typing\nclass A(typing.NamedTuple):\n    ^x: str = 1\n",
        "from typing import NamedTuple as T\nclass A(T):\n    ^x: str = 1\n",
        "from typing import TypedDict\nclass A(TypedDict): pass\nclass B(A):\n    ^x: str\n",
        "class A:\n    ^x: str = 1\n    names = list(__annotations__)\n",
        "import typing\nclass A:\n    ^x: str = 1\ntyping.get_type_hints(A)\n",
        "^x: str = 1\nprint(__annotations__)\n",
    ],
)
def test_what_exists_to_use_the_types_of_a_variable(program):
    assert _refusal(_changed(program)) == "annotations-may-be-read"


@_SINCE_PYTHON_3_6
@pytest.mark.parametrize("use", ["main.__annotations__", "typing.get_type_hints(main)"])
def test_another_module_that_reads_the_types_of_this_one(use):
    files = {"other.py": f"import main, typing\nprint({use})\n"}

    assert _refusal(_changed("^x: str = 1\n", files)) == "annotations-may-be-read"


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    ("program", "code"),
    [
        ("@check\ndef f(^x: make()): pass\n", "old-type-not-certain"),
        (
            "class M(type):\n    @classmethod\n    def __prepare__(cls, *a): return Names()\n"
            "class A(metaclass=M):\n    def f(self, ^x: 'str'): pass\n",
            "annotation-may-fail",
        ),
        (
            "import click\nclass A(click.B):\n    def f(self, ^x: 'str'): pass\n",
            "annotation-may-fail",
        ),
        ("@check\ndef f(^x: str): pass\nclass Order: pass\n", "annotation-may-fail"),
    ],
)
def test_what_is_not_about_readers(program, code):
    type_ = "Order" if "Order" in program else "int"

    assert _refusal(_changed(program, type=type_)) == code


# ---- when a refusal suggests it ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("program", "is_suggested"),
    [
        ("@check\ndef f(^x: str): pass\n", True),
        (
            "import typing\n@check\ndef f(^x: str): pass\ntyping.get_type_hints(f)\n",
            False,
        ),
        ("def g(y):\n    @check\n    def f(^x: y): pass\n", False),
    ],
)
def test_a_refusal_suggests_the_option_only_where_it_helps(program, is_suggested):
    refused = _changed(program, allow_annotation_readers=False)

    assert _refusal(refused) == "annotations-may-be-read"
    suggestion = refused.reasons[0].suggestion or ""
    assert ("--allow-annotation-readers" in suggestion) == is_suggested


# ---- the ways to give it -------------------------------------------------------------------------------------------


def _run(tmp_path, *arguments: str, program: str = CHECKED) -> int:
    (tmp_path / "main.py").write_text(program)
    save_the_running_version_for(tmp_path)
    pattern = r"\((price)"
    return cli.main(
        [*arguments, "--experimental", "--type", "object", "--commit-message"]
        + ["--workspace", str(tmp_path), "--file", "main.py"]
        + ["--selection-pattern", pattern]
    )


@pytest.mark.parametrize(
    ("refactoring", "program"),
    [
        ("change-type-annotation", CHECKED),
        ("add-type-annotation", CHECKED.replace(": str", "")),
    ],
)
def test_the_command_line_prints_the_warning_and_the_commit_message(
    refactoring, program, tmp_path, capsys
):
    option = "--allow-annotation-readers"
    assert _run(tmp_path, refactoring, option, program=program) == cli.EXIT_SUCCESS

    printed = capsys.readouterr()
    warning = f"warning [annotation-reader-assumed] (main.py:3:2): {WARNING}"
    assert printed.err.splitlines() == [warning]
    assert "\n! r " in printed.out
    assert (
        "Behavior may change: relied on allowAnnotationReaders; warned annotation-reader-assumed."
        in printed.out
    )


def test_the_commit_message_where_it_was_not_needed(tmp_path, capsys):
    program = CHECKED.replace("@check\n", "")
    _run(
        tmp_path,
        "change-type-annotation",
        "--allow-annotation-readers",
        program=program,
    )

    printed = capsys.readouterr()
    assert printed.err == ""
    assert "\n. r Change Type Annotations of `price` in `total`" in printed.out
    assert "Behavior may change" not in printed.out


def _json_request(**options) -> dict:
    return {
        "refactoring": "change-type-annotation",
        "location": {"file": "main.py", "selectionPattern": r"\((price)"},
        "options": {"type": "object", "experimental": True, **options},
    }


def test_the_option_in_a_batch():
    workspace = Workspace.from_texts("/workspace", {"main.py": CHECKED})

    def ran(**options):
        actions = parse_actions(json.dumps(_json_request(**options)), workspace)
        return run_actions_together(actions, workspace)

    allowed = ran(allowAnnotationReaders=True)
    assert allowed.status is BatchStatus.SUCCESS
    assert [warning.message for warning in allowed.warnings] == [WARNING]
    assert ran().status is not BatchStatus.SUCCESS


def test_the_option_through_mcp(tmp_path):
    (tmp_path / "main.py").write_text(CHECKED)
    save_the_running_version_for(tmp_path)
    request = _json_request(allowAnnotationReaders=True)
    del request["refactoring"]
    arguments = {"workspace": str(tmp_path), **request}

    result = result_of(call(1, "change_type_annotation", arguments))[
        "structuredContent"
    ]

    assert result["status"] == "success"
    assert [warning["message"] for warning in result["warnings"]] == [WARNING]


def test_the_option_in_a_json_request():
    request = ChangeTypeAnnotationRequest(
        "main.py", Position(1, 1), type="int", allow_annotation_readers=True
    )

    assert request.to_json(".")["options"]["allowAnnotationReaders"] is True


def test_the_explanations_name_the_option(capsys):
    for code in ("annotations-may-be-read", "annotation-reader-assumed"):
        assert cli.main(["explain-refusal", code]) == 0
        assert "allowAnnotationReaders" in capsys.readouterr().out
