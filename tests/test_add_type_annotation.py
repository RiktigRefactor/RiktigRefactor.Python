from __future__ import annotations

import ast
import sys
import sysconfig
from pathlib import Path

import pytest

from riktigrefactor.add_type_annotation import add_type_annotation
from riktigrefactor.protocol import AddTypeAnnotationRequest, Position, Success
from riktigrefactor.target_python import RUNNING_PYTHON, Target
from riktigrefactor.workspace import Workspace

_BEFORE_PYTHON_3_14 = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="Python evaluates annotations later"
)


def _add(
    program: str,
    files: dict[str, str] | None = None,
    target: Target = RUNNING_PYTHON,
    **options,
) -> str:
    """The program with the types, or the code and message of the refusal. The cursor is before the `^`'s place."""
    offset = program.index("^")
    text = program.replace("^", "")
    line_start = text.rfind("\n", 0, offset) + 1
    position = Position(text.count("\n", 0, offset) + 1, offset - line_start + 1)
    workspace = Workspace.from_texts("/workspace", {"main.py": text, **(files or {})})
    workspace.target = target
    result = add_type_annotation(
        AddTypeAnnotationRequest("main.py", position, experimental=True, **options),
        workspace,
    )
    if isinstance(result, Success):
        return workspace.apply_edits(result.edits)["main.py"]
    return f"{result.reasons[0].code}: {result.reasons[0].message}"


def test_async_function_and_type_with_spaces_around_it():
    assert (
        _add("async def ^wait(a, *, b = 1): await a\n", type=" int ")
        == "async def wait(a, *, b = 1) -> int: await a\n"
    )


@pytest.mark.parametrize(
    "body",
    [
        "    pass\n",
        '    """Not yet."""\n',
        "    raise NotImplementedError\n",
        "    print()\n    raise SystemExit\n",
        "    while True:\n        print()\n",
        "    return 1\n",
        "    yield\n",
    ],
)
def test_no_type_is_guessed_when_the_code_does_not_say_it(body):
    assert _add("def ^work():\n" + body).startswith("type-not-certain")


def test_a_nested_function_may_return_something():
    program = "def ^work():\n    def one(): return 1\n    print(one())\n"

    assert _add(program).startswith("def work() -> None:")


def test_a_library_with_the_name_of_a_module_of_later_pythons_may_read_types():
    class TargetWithoutTomllib(Target):
        def standard_library_modules(self) -> frozenset[str]:
            return super().standard_library_modules() - {"tomllib"}

    program = (
        "import tomllib\n"
        "def price(^text): return float(text)\n"
        "tomllib.loads('price = 1.5', parse_float=price)\n"
    )

    found = _add(program, target=TargetWithoutTomllib((3, 10)), type="str")

    assert found.startswith("annotations-may-be-read")
    assert "the library tomllib" in found


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "type_",
    ["int[str]", "1 | None", "shop.Order", "Order[int]", '"int" | None'],
)
def test_types_that_may_fail_when_they_are_evaluated(type_):
    program = "import shop\nclass Order: pass\ndef f(^x): return x\n"

    found = _add(program, {"shop.py": "class Order: pass\n"}, type=type_)

    assert found.startswith("annotation-may-fail")


@pytest.mark.skipif(sys.version_info >= (3, 10), reason="Python 3.10 has it")
def test_a_union_with_a_bar_fails_on_older_versions():
    assert _add("def f(^x): return x\n", type="int | None").startswith(
        "annotation-may-fail"
    )


@pytest.mark.parametrize(
    "type_",
    ["", "int; x", "int  # x", "a if b else c", "lambda: 1", "(x := int)", "f()"],
)
def test_what_is_not_a_type(type_):
    found = _add("def ^f(x): return x\n", types=(("x", "int"), ("return", type_)))

    assert found.startswith("type-not-supported")


def test_a_library_that_gets_the_function():
    program = "import click\ndef f(^x): return x\nclick.command()(f)\n"

    assert _add(program, type="int").startswith("annotations-may-be-read")


def test_singledispatch_under_another_name():
    program = (
        "from functools import singledispatch as by_type\n"
        "@by_type\ndef show(value): pass\ndef f(^x): return x\nshow.register(f)\n"
    )

    assert _add(program, type="int").startswith("annotations-may-be-read")


def test_a_library_that_does_not_get_the_function():
    program = "import click\ndef f(^x): return x\nclick.echo(f(1))\n"

    assert "x: int" in _add(program, type="int")


_METHOD_OF_A_KEY = "import click\nclass A:\n    def f(self, ^x): return x\n"


def test_a_method_of_an_object_that_is_a_key_of_a_dict():
    program = _METHOD_OF_A_KEY + "print(list(dict.fromkeys([A()])))\n"

    assert "x: int" in _add(program, type="int")


@pytest.mark.parametrize(
    "use",
    [
        "click.echo(dict.fromkeys([A()]))\n",
        "for key in dict.fromkeys([A()]): click.echo(key)\n",
        "click.echo(dict.fromkeys('a', A())['a'])\n",
        "class dict:\n    fromkeys = click.echo\ndict.fromkeys(A())\n",
    ],
)
def test_a_library_that_gets_the_key_or_value_of_a_dict(use):
    found = _add(_METHOD_OF_A_KEY + use, type="int")

    assert found.startswith("annotations-may-be-read")


def test_a_class_with_a_base_class_from_a_library():
    program = "import click\nclass A(click.Command):\n    def f(self, ^x): return x\n"

    assert _add(program, type="int").startswith("annotations-may-be-read")


def test_a_metaclass_of_the_workspace():
    program = (
        "class Meta(type): pass\n"
        "class A(metaclass=Meta):\n    def f(self, ^x): return x\n"
    )

    assert _add(program, type="int").startswith("annotations-may-be-read")


@pytest.mark.parametrize(
    "program",
    [
        "import typing\ndef f(^x): return x\nprint(typing.get_type_hints(vars()[input()]))\n",
        "import inspect\nclass A:\n    def f(self, ^x): return x\n"
        "print([inspect.signature(getattr(A, name)) for name in dir(A)])\n",
        "import typing\ndef f(^x): return x\neval('print(typing.get_type_hints(f))')\n",
    ],
)
def test_code_that_finds_the_function_by_a_computed_name_is_a_limitation(program):
    assert 'x: "int"' in _add(program, type='"int"')


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_code_that_lists_the_names_of_the_module_is_a_limitation():
    program = "^COUNT = 1\nprint(list(globals()))\n"

    assert _add(program, type='"int"').startswith('COUNT: "int" = 1\n')


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_code_that_reads_the_annotations_of_the_module():
    program = "^COUNT = 1\nprint(__annotations__)\n"

    assert _add(program, type="int").startswith("annotations-may-be-read")


_PROPERTY = """
import functools
import inspect
import typing
class A:
    @property
    def size(self, ^x=1): return x
    @size.setter
    def size(self, value): pass
"""
_SETTER = _PROPERTY.replace("^", "").replace("value", "^x")
_CACHED_PROPERTY = """
import functools
import inspect
import typing
class A:
    @functools.cached_property
    def size(self, ^x=1): return x
"""


@pytest.mark.parametrize(
    ("program", "use"),
    [
        (_PROPERTY, "print(inspect.signature(A.size.fget))"),
        (_PROPERTY, "print(A.size.fget.__annotations__)"),
        (_PROPERTY, "size = A.size\nprint(inspect.signature(size.fget))"),
        (_PROPERTY, "print(inspect.signature(getattr(A.size, 'fget')))"),
        (_SETTER, "print(inspect.signature(A.size.fset))"),
        (_CACHED_PROPERTY, "print(inspect.signature(A.size.func))"),
    ],
)
def test_the_function_of_a_property_that_code_reads(program, use):
    found = _add(program + use + "\n", type="int")

    assert found.startswith("annotations-may-be-read")


@pytest.mark.parametrize(
    ("program", "use"),
    [
        (_PROPERTY, "print(A().size, inspect.signature(print))"),
        (_PROPERTY, "print(inspect.signature(A.size.fset))"),
        (_PROPERTY, "print(A.size.fget(A()), inspect.signature(print))"),
        (_SETTER, "print(inspect.signature(A.size.fget))"),
        (_CACHED_PROPERTY, "print(A().size, inspect.signature(print))"),
    ],
)
def test_the_function_of_a_property_that_nothing_reads(program, use):
    assert "x: int" in _add(program + use + "\n", type="int")


def test_the_types_of_a_property_that_code_certainly_uses():
    of_this_one = _PROPERTY + "print(typing.get_type_hints(A.size.fget))\n"
    of_another = _PROPERTY + "print(typing.get_type_hints(A.price.fget))\n"

    assert _add(of_this_one, type="int", allow_annotation_readers=True).startswith(
        "annotations-may-be-read"
    )
    assert "x: int" in _add(of_another, type="int", allow_annotation_readers=True)


def test_types_for_a_name_that_is_no_parameter():
    assert _add("def ^f(x): return x\n", types=(("y", "int"),)).startswith(
        "not-annotatable"
    )


_MODULES_THAT_READ_ANNOTATIONS = {
    "annotationlib", "idlelib", "inspect", "pydoc", "rlcompleter", "turtle", "xmlrpc",  # annotation_readers has them
    "typing", "functools", "unittest",  # only by the names that annotation_readers looks for
    "dataclasses",  # the signature in the docstring, and the variables of a class
    "reprlib",  # copies them to its wrapper
    "signal",  # its own functions
    "doctest", "pdb", "test", "_pyrepl", "lib2to3",
}  # fmt: skip


def test_every_module_of_the_standard_library_that_reads_annotations_is_known():
    names = {
        "__annotate__", "__annotations__", "get_annotations", "get_type_hints", "getfullargspec", "signature",
    }  # fmt: skip
    library = Path(sysconfig.get_paths()["stdlib"])
    reading = set()
    for path in library.rglob("*.py"):
        parts = path.relative_to(library).parts
        if parts[0] in ("site-packages", "dist-packages", "test"):
            continue
        try:
            tree = ast.parse(path.read_bytes())
        except (SyntaxError, ValueError):
            continue
        if any(
            isinstance(node, ast.Attribute)
            and (
                node.attr in names - {"signature"}
                or ast.dump(node).startswith(
                    "Attribute(value=Name(id='inspect', ctx=Load()), attr='signature'"
                )
            )
            for node in ast.walk(tree)
        ):
            reading.add(parts[0].partition(".")[0])

    assert reading - _MODULES_THAT_READ_ANNOTATIONS == set()


@pytest.mark.parametrize(
    "program",
    [
        "def f():\n    x = ^y = []\n",
        "def f():\n    (^x) = []\n",
        "def f():\n    ^x += 1\n",
        "def f():\n    for ^x in []: pass\n",
        "def f():\n    ^x, y = 1, 2\n",
        "def f():\n    x = 1\n    def g():\n        nonlocal x\n        ^x = 2\n",
        "class A: pass\nA.^x = 1\n",
    ],
)
def test_targets_that_cannot_have_a_type(program):
    assert _add(program, type="int").startswith("not-annotatable")


@pytest.mark.skipif(sys.version_info < (3, 8), reason="needs parentheses")
def test_values_without_parentheses():
    program = "class A:\n    def f(self):\n        self.^x = 1, 2\n"

    assert "self.x: tuple = 1, 2\n" in _add(program, type="tuple")


def test_values_without_parentheses_before_python_3_8():
    program = "def f():\n    ^x = 1, 2\n"

    found = _add(program, target=Target((3, 7)), type="tuple")

    assert found.startswith("not-annotatable: Before Python 3.8")


def test_a_variable_before_python_3_6():
    program = "def f():\n    ^x = 1\n"

    found = _add(program, target=Target((3, 5)), type="int")

    assert found.startswith("not-annotatable: Before Python 3.6")


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_a_variable_that_has_a_type():
    assert _add("def f():\n    ^x: int = 1\n", type="int").startswith(
        "already-annotated"
    )


_IN_A_CYCLE = {
    "main.py": "import other\nfrom typing import Any\ndef f(^x): return x\ndef later(): return Any\n",
    "other.py": "import main\n",
}


def test_a_name_bound_above_in_a_module_that_an_import_cycle_enters_early():
    found = _add(
        _IN_A_CYCLE["main.py"], {"other.py": _IN_A_CYCLE["other.py"]}, type="Any"
    )

    assert "x: Any" in found


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "above",
    [
        "",
        "if later: from typing import Any",
        "try: from typing import Any\nexcept ImportError: pass",
        "from typing import Any\ndel Any",
        "from typing import Any\nAny = 1",
        "from typing import Any\nfrom unknown import *",
        "from typing import Any\nfor Any in []: pass",
        "from typing import Any\nwith open('a') as Any: pass",
        "from typing import Any\ntry: pass\nexcept OSError as Any: pass",
        "from typing import Any\ndef forget():\n    global Any\n    del Any\nforget()",
        "from typing import Any\ndef forget():\n    global Any\n    Any = 1\nforget()",
    ],
)
def test_a_name_that_is_not_certainly_bound_above(above):
    program = "import other\n" + above + "\ndef f(^x): return x\n"

    found = _add(program, {"other.py": "import main\n"}, type="Any")

    assert found.startswith(("annotation-may-fail", "type-not-supported"))


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "definition",
    [
        "def outer():\n    def f(^x): return x\n",
        "for i in range(2):\n    def f(^x): return x\n",
        "class A:\n    def f(self, ^x): return x\n",
    ],
)
def test_a_name_bound_above_a_def_that_is_not_directly_in_the_module(definition):
    program = _IN_A_CYCLE["main.py"].replace("def f(^x): return x\n", definition)

    found = _add(program, {"other.py": _IN_A_CYCLE["other.py"]}, type="Any")

    assert found.startswith("annotation-may-fail")


@_BEFORE_PYTHON_3_14
def test_a_name_that_is_bound_below():
    program = "import other\ndef f(^x): return x\nfrom typing import Any\n"

    found = _add(program, {"other.py": "import main\n"}, type="Any")

    assert found.startswith("annotation-may-fail")


def _add_to_a_test(decorator: str, above: str = "", files=None) -> str:
    program = (
        f"import pytest\n{above}\n{decorator}\ndef test_size(^x='abc'): assert len(x)\n"
    )
    return _add(program, files, type='"str"')


@pytest.mark.parametrize(
    "decorator",
    [
        "@pytest.mark.parametrize('x', ['a', 'b'])",
        "@pytest.mark.parametrize(argnames='x', argvalues=['a'], ids=str)",
        "@pytest.mark.skip",
        "@pytest.mark.skip('later')",
        "@pytest.mark.skipif(True, reason='later')",
        "@pytest.mark.xfail()",
        "@pytest.mark.xfail(**{})",
        "@pytest.mark.usefixtures('tmp_path')\n@pytest.mark.filterwarnings('error')",
    ],
)
def test_marks_of_pytest_itself(decorator):
    assert "x: \"str\" = 'abc'" in _add_to_a_test(decorator)


@pytest.mark.parametrize(
    "decorator",
    [
        "@pytest.mark.asyncio",
        "@pytest.fixture",
        "@pytest.mark.skip(typeguard)",
        "@pytest.mark.parametrize(*arguments)",
        "@pytest.mark.parametrize(typeguard, **{})",
        pytest.param(
            "@pytest.mark.skip()(typeguard)",
            marks=pytest.mark.skipif(
                sys.version_info < (3, 9), reason="new in Python 3.9"
            ),
        ),
    ],
)
def test_decorators_that_are_not_certainly_a_mark_of_pytest_itself(decorator):
    assert _add_to_a_test(decorator).startswith("annotations-may-be-read")


def test_another_decorator_under_the_name_of_pytest():
    found = _add_to_a_test("@pytest.mark.skip", above="pytest = other")

    assert found.startswith("annotations-may-be-read")


@pytest.mark.parametrize(
    "files",
    [
        {"pytest.py": "mark = 1\n"},
        {
            "conftest.py": "def pytest_generate_tests(metafunc):\n"
            "    print(metafunc.function.__annotations__)\n"
        },
    ],
)
def test_a_mark_with_files_that_may_read_annotations(files):
    found = _add_to_a_test("@pytest.mark.parametrize('x', ['a'])", files=files)

    assert found.startswith("annotations-may-be-read")


@pytest.mark.parametrize(
    "above",
    [
        "print('a' == '__annotations__', 'a' in ('b', '__annotations__'))",
        "NAMES = frozenset({'__annotations__'})\nprint('a' in NAMES)",
    ],
)
def test_a_string_that_is_only_compared_reads_no_annotations(above):
    assert "x: \"str\" = 'abc'" in _add_to_a_test("@pytest.mark.skip", above=above)


@pytest.mark.parametrize(
    "above",
    [
        "NAMES = {'__annotations__'}\nfor name in NAMES: print(getattr(print, name))",
        "class A:\n    NAMES = {'__annotations__'}\n    known = 'a' in NAMES",
        "def frozenset(names): return names\nprint('a' in frozenset(['__annotations__']))",
    ],
)
def test_a_string_that_may_be_used_to_read_annotations(above):
    found = _add_to_a_test("@pytest.mark.skip", above=above)

    assert found.startswith("annotations-may-be-read")


@pytest.mark.skipif(
    not (3, 12) <= sys.version_info < (3, 14), reason="ast.Num warns only there"
)
def test_a_deprecated_name_that_warns_when_it_is_read():
    program = "import ast\ndef f(^x): return x\n"

    assert _add(program, type="ast.Num").startswith("annotation-may-fail")
    assert "x: ast.Name" in _add(program, type="ast.Name")
