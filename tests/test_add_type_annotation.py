from __future__ import annotations

import ast
import sys
import sysconfig
from pathlib import Path

import pytest

from riktigrefactor.add_type_annotation import add_type_annotation
from riktigrefactor.protocol import AddTypeAnnotationRequest, Position, Success
from riktigrefactor.workspace import Workspace

_BEFORE_PYTHON_3_14 = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="Python evaluates annotations later"
)


def _add(program: str, files: dict[str, str] | None = None, **options) -> str:
    """The program with the types, or the code and message of the refusal. The cursor is before the `^`'s place."""
    offset = program.index("^")
    text = program.replace("^", "")
    line_start = text.rfind("\n", 0, offset) + 1
    position = Position(text.count("\n", 0, offset) + 1, offset - line_start + 1)
    workspace = Workspace.from_texts("/workspace", {"main.py": text, **(files or {})})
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


@pytest.mark.skipif(sys.version_info >= (3, 8), reason="Python 3.8 accepts them")
def test_values_without_parentheses_before_python_3_8():
    assert _add("def f():\n    ^x = 1, 2\n", type="tuple").startswith("not-annotatable")


@pytest.mark.skipif(sys.version_info >= (3, 6), reason="Python 3.6 accepts them")
def test_a_variable_before_python_3_6():
    assert _add("def f():\n    ^x = 1\n", type="int").startswith("not-annotatable")


@pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")
def test_a_variable_that_has_a_type():
    assert _add("def f():\n    ^x: int = 1\n", type="int").startswith(
        "already-annotated"
    )


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "change",
    [
        "(lambda: 0).__globals__.pop('An' + 'y')",
        "namespace = (lambda: 0).__globals__",
        "import sys; sys._getframe().f_globals.pop('An' + 'y')",
        "import sys; getattr(sys._getframe(), 'f_globals').clear()",
        "import sys; sys.modules['main'].__dict__.pop('An' + 'y')",
        "import sys; vars(sys.modules['main']).pop('An' + 'y')",
        "import sys; sys.modules['main'].__delattr__('An' + 'y')",
        "import sys; object.__delattr__(sys.modules['main'], 'An' + 'y')",
        "import importlib; importlib.import_module('main').__dict__.clear()",
        "from unittest import mock; mock.patch.dict('main.__dict__').start()",
        "getattr(lambda: 0, '__glob' + 'als__').clear()",
        "NAMES = {'__globals__'}\nfor name in NAMES: print(getattr(print, name))",
        "class A:\n    NAMES = {'__globals__'}\n    known = 'a' in NAMES",
        "def frozenset(names): return names\nprint('a' in frozenset(['__globals__']))",
    ],
)
def test_code_that_may_change_the_globals_of_any_module(change):
    program = "from typing import Any\nimport other\ndef f(^x): return x\n"

    found = _add(program, {"other.py": change + "\n"}, type="Any")

    assert found.startswith("annotation-may-fail")


@pytest.mark.parametrize(
    "use",
    [
        "(lambda: 0).__globals__['__name__']",
        "(lambda: 0).__globals__.get('size')",
        "'size' in (lambda: 0).__globals__",
        "print('a' == '__globals__', 'a' in ('b', 'f_globals'))",
        "NAMES = frozenset({'__globals__'})\nprint('a' in NAMES)",
        "import sys; sys.modules['main'].__dict__['f']",
        "import sys; print(sys.modules)\nclass A:\n    def g(self): self.__dict__.clear()",
    ],
)
def test_code_that_only_looks_a_global_up(use):
    program = "from typing import Any\ndef f(^x): return x\n"

    assert "x: Any" in _add(program, {"other.py": use + "\n"}, type="Any")


_IN_A_CYCLE = {
    "main.py": "import other\nfrom typing import Any\ndef f(^x): return x\ndef later(): return Any\n",
    "other.py": "import main\n",
}


def _add_in_a_cycle(change: str = "") -> str:
    """The module `other` imports the module that gets the type, and runs `change` before its `def` runs."""
    return _add(
        _IN_A_CYCLE["main.py"],
        {"other.py": _IN_A_CYCLE["other.py"] + change + "\n"},
        type="Any",
    )


def test_a_name_bound_above_in_a_module_that_an_import_cycle_enters_early():
    assert "x: Any" in _add_in_a_cycle()


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "change",
    [
        "main.Any = 1",
        "del main.Any",
        "delattr(main, 'Any')",
        "vars(main).clear()",
        "main.__dict__.pop('An' + 'y')",
        "import sys; setattr(sys.modules['main'], 'An' + 'y', 1)",
        "main.later.__globals__.clear()",
    ],
)
def test_a_name_that_an_import_cycle_changes_before_the_def(change):
    assert _add_in_a_cycle(change).startswith("annotation-may-fail")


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
        "from typing import Any\nexec('del Any')",
        "from typing import Any\nglobals().pop('An' + 'y')",
        "from typing import Any\nlocals().clear()",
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


_CAST = "import sys\nfrom typing import Any, cast\nprint(sys.modules)\n"


def test_the_type_in_a_cast_names_no_global_to_change():
    program = _CAST + "size = cast('Any', 1)\ndef f(^x): return x\n"

    assert "x: Any" in _add(program, type="Any")


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "use",
    [
        "delattr(sys.modules['main'], cast(str, 'Any'))",
        "delattr(sys.modules['main'], cast(typ=str, val='Any'))",
        "def cast(name, module): delattr(module, name)\ncast('Any', sys.modules['main'])",
        "import typing\ntyping.cast = print\ntyping.cast('Any', sys.modules['main'])",
        "import typing\nsetattr(typing, 'cast', print)\ntyping.cast('Any', sys.modules['main'])",
        "import typing\nsetattr(typing, 'ca' + 'st', print)\ntyping.cast('Any', sys.modules['main'])",
        "from unittest import mock\nmock.patch('typing.cast').start()\ncast('Any', sys.modules['main'])",
    ],
)
def test_a_string_that_may_name_a_global_to_change(use):
    program = _CAST + use + "\ndef f(^x): return x\n"

    assert _add(program, type="Any").startswith("annotation-may-fail")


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


@pytest.mark.parametrize(
    "change",
    [
        "pytest = other",
        "pytest.mark = other",
        "pytest.mark.parametrize = other",
        "setattr(pytest.mark, 'parametrize', other)",
        "setattr(pytest.mark, 'para' + 'metrize', other)",
        "pytest.mark.__dict__['para' + 'metrize'] = other",
        "vars(pytest.mark)['para' + 'metrize'] = other",
        "vars(pytest)['ma' + 'rk'] = other",
        "type(pytest.mark.skip).__call__ = other",
        "from unittest import mock\nmock.patch('pytest.mark').start()",
    ],
)
def test_marks_of_pytest_that_the_program_may_replace(change):
    found = _add_to_a_test("@pytest.mark.parametrize('x', ['a'])", above=change)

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


def _add_beside_json(call: str, above: str = "") -> str:
    program = (
        "from typing import Any\nimport json, sys\nprint(sys.modules)\n"
        f"{above}\ndef write(order, file): {call}\ndef f(^x): return x\n"
    )
    return _add(program, type="Any")


@pytest.mark.parametrize(
    "call",
    [
        "json.dumps(order, default=lambda one: one.__dict__, indent=4)",
        "json.dump(order, file, default=lambda one: one.__dict__)",
    ],
)
def test_json_only_reads_the_dict_that_it_gets(call):
    assert "x: Any" in _add_beside_json(call)


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "call",
    [
        "json.dumps(order, cls=file, default=lambda one: one.__dict__)",
        "json.dumps(order, default=lambda one: one.__dict__, **file)",
        "json.dumps(order, default=lambda one: file.append(one.__dict__))",
        "json.dumps(order, object_hook=lambda one: one.__dict__)",
        "file.dumps(order, default=lambda one: one.__dict__)",
    ],
)
def test_a_dict_that_something_else_than_json_may_get(call):
    assert _add_beside_json(call).startswith("annotation-may-fail")


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "change",
    [
        "json = other",
        "json.dumps = other",
        "json.JSONEncoder.__init__ = other",
        "json.encoder.c_make_encoder = other",
        "from json import JSONEncoder as Encoder\nEncoder.encode = other",
    ],
)
def test_json_that_the_program_may_change(change):
    call = "json.dumps(order, default=lambda one: one.__dict__)"

    assert _add_beside_json(call, above=change).startswith("annotation-may-fail")


@pytest.mark.skipif(
    not (3, 12) <= sys.version_info < (3, 14), reason="ast.Num warns only there"
)
def test_a_deprecated_name_that_warns_when_it_is_read():
    program = "import ast\ndef f(^x): return x\n"

    assert _add(program, type="ast.Num").startswith("annotation-may-fail")
    assert "x: ast.Name" in _add(program, type="ast.Name")
