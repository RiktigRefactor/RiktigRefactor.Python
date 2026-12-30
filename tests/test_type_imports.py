"""`typeImports` of Add and Change Type Annotation: imports for the types, written where they never run."""

from __future__ import annotations

import json
import sys
from textwrap import dedent

import pytest
from running_python import save_the_running_version_for
from test_mcp import call, result_of

from riktigrefactor import cli
from riktigrefactor.add_type_annotation import add_type_annotation
from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.change_type_annotation import change_type_annotation
from riktigrefactor.protocol import (
    AddTypeAnnotationRequest,
    ChangeTypeAnnotationRequest,
    Position,
    Success,
)
from riktigrefactor.workspace import Workspace

_BEFORE_PYTHON_3_14 = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="Python evaluates annotations later"
)
_SINCE_PYTHON_3_14 = pytest.mark.skipif(
    sys.version_info < (3, 14), reason="Python evaluates annotations earlier"
)
_IMPORT = "from shop import Order"


def _run(program: str, files=None, **options):
    """Gives what is at the `^` the type `"Order"` from `shop`, unless the options say otherwise."""
    offset = program.index("^")
    text = program.replace("^", "")
    line_start = text.rfind("\n", 0, offset) + 1
    position = Position(text.count("\n", 0, offset) + 1, offset - line_start + 1)
    if "types" not in options:
        options = {"type": '"Order"', **options}
    options = {"type_imports": (_IMPORT,), **options}
    workspace = Workspace.from_texts("/workspace", {"main.py": text, **(files or {})})
    has_a_type = text[offset:].partition(")")[0].find(":") >= 0
    if has_a_type:
        request = ChangeTypeAnnotationRequest(
            "main.py", position, experimental=True, **options
        )
        return change_type_annotation(request, workspace), workspace
    request = AddTypeAnnotationRequest(
        "main.py", position, experimental=True, **options
    )
    return add_type_annotation(request, workspace), workspace


def _changed(program: str, files=None, **options) -> str:
    result, workspace = _run(program, files, **options)
    assert isinstance(result, Success), result
    return workspace.apply_edits(result.edits)["main.py"]


def _refusal(program: str, files=None, **options) -> str:
    result, _ = _run(program, files, **options)
    assert not isinstance(result, Success), result
    return f"{result.reasons[0].code}: {result.reasons[0].message}"


# ---- where the import goes -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param(
            """\
            def f(^x): return x
            """,
            """\
            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order


            def f(x: "Order"): return x
            """,
            id="nothing before",
        ),
        pytest.param(
            """\
            #!/usr/bin/env python
            # Copyright

            # Gives x back.
            def f(^x): return x
            """,
            """\
            #!/usr/bin/env python
            # Copyright

            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order


            # Gives x back.
            def f(x: "Order"): return x
            """,
            id="comments before",
        ),
        pytest.param(
            '''\
            """Shop."""
            x = 1
            def f(^x): return x
            ''',
            '''\
            """Shop."""

            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order

            x = 1
            def f(x: "Order"): return x
            ''',
            id="docstring",
        ),
        pytest.param(
            """\
            from __future__ import division

            def f(^x): return x
            """,
            """\
            from __future__ import division

            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order

            def f(x: "Order"): return x
            """,
            id="future import",
        ),
        pytest.param(
            """\
            import os; import sys  # both

            def f(^x): return x
            """,
            """\
            import os; import sys  # both
            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order

            def f(x: "Order"): return x
            """,
            id="imports",
        ),
        pytest.param(
            """\
            from typing import TYPE_CHECKING as T
            import os

            def f(^x): return x
            """,
            """\
            from typing import TYPE_CHECKING as T
            import os

            if T:
                from shop import Order

            def f(x: "Order"): return x
            """,
            id="TYPE_CHECKING by another name",
        ),
        pytest.param(
            """\
            import typing as t

            def f(^x): return x
            """,
            """\
            import typing as t

            if t.TYPE_CHECKING:
                from shop import Order

            def f(x: "Order"): return x
            """,
            id="typing as a module",
        ),
        pytest.param(
            """\
            print()
            from typing import TYPE_CHECKING

            def f(^x): return x
            """,
            """\
            print()
            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order

            def f(x: "Order"): return x
            """,
            id="TYPE_CHECKING imported after other code",
        ),
        pytest.param(
            """\
            from typing import TYPE_CHECKING
            if TYPE_CHECKING:
              pass;  # nothing yet
              # the end
            else:
              LIMIT = 1
            def f(^x): return x
            """,
            """\
            from typing import TYPE_CHECKING
            if TYPE_CHECKING:
              pass;  # nothing yet
              from shop import Order
              # the end
            else:
              LIMIT = 1
            def f(x: "Order"): return x
            """,
            id="block with else",
        ),
        pytest.param(
            """\
            import typing
            if typing.TYPE_CHECKING:
            \tif 1:
            \t\timport os
            def f(^x): return x
            """,
            """\
            import typing
            if typing.TYPE_CHECKING:
            \tif 1:
            \t\timport os
            \tfrom shop import Order
            def f(x: "Order"): return x
            """,
            id="block with tabs that ends with a block",
        ),
        pytest.param(
            """\
            from typing import TYPE_CHECKING
            if TYPE_CHECKING: import os
            def f(^x): return x
            """,
            """\
            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order

            if TYPE_CHECKING: import os
            def f(x: "Order"): return x
            """,
            id="block on one line",
        ),
        pytest.param(
            """\
            from typing import TYPE_CHECKING
            try:
                if TYPE_CHECKING:
                    import os
            finally:
                pass
            def f(^x): return x
            """,
            """\
            from typing import TYPE_CHECKING

            if TYPE_CHECKING:
                from shop import Order

            try:
                if TYPE_CHECKING:
                    import os
            finally:
                pass
            def f(x: "Order"): return x
            """,
            id="block inside something else",
        ),
    ],
)
def test_where_the_import_goes(before, after):
    assert _changed(dedent(before)) == dedent(after)


def test_line_endings_of_the_file():
    changed = _changed("import os\r\ndef f(^x): return x\r\n")

    assert changed.count("\n") == changed.count("\r\n") == 8


def test_a_block_at_the_end_of_a_file_without_a_final_newline():
    program = (
        "from typing import TYPE_CHECKING\ndef f(^x): return x\n"
        "if TYPE_CHECKING:\n    import os"
    )

    assert _changed(program).endswith("    import os\n    from shop import Order")


# ---- which imports -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("type_import", "type_", "written"),
    [
        ("import shop.orders", '"shop.orders.Order"', "import shop.orders"),
        ("import shop.orders as o", '"o.Order"', "import shop.orders as o"),
        ("from . import shop", '"shop.Order"', "from . import shop"),
        ("from ..shop import Order as O", '"list[O]"', "from ..shop import Order as O"),
        (
            " from shop import (Order,Line,) ",
            '"dict[Order, Line]"',
            "from shop import Order, Line",
        ),
    ],
)
def test_forms_of_imports(type_import, type_, written):
    changed = _changed("def f(^x): return x\n", type=type_, type_imports=(type_import,))

    assert f"\n    {written}\n" in changed


def test_only_the_names_that_the_file_does_not_import_from_there_are_added():
    program = "from shop import Order\ndef f(^x): return x\n"
    imports = ("from shop import Order, Line", "from shop import Line")

    changed = _changed(program, type='"dict[Order, Line]"', type_imports=imports)

    assert changed.count("import Order") == 1
    assert changed.count("    from shop import Line\n") == 1


def test_an_import_that_the_file_has_adds_nothing():
    program = "from shop import Order\ndef f(^x): return x\n"

    assert _changed(program) == program.replace("^x", 'x: "Order"')


@pytest.mark.parametrize(
    "type_import",
    [
        "from shop import *",
        "from __future__ import annotations",
        "from shop import Order; print()",
        "import",
        "Order = 1",
        "",
        "from shop import Order  # noqa",
        "from shop import (\n    Order\n)",
        "from shop import Order, Line",
        "import os",
    ],
)
def test_what_is_not_an_import_that_the_type_needs(type_import):
    found = _refusal("def f(^x): return x\n", type_imports=(type_import,))

    assert found.startswith("type-import-not-supported")


@pytest.mark.skipif(sys.version_info < (3, 15), reason="new in Python 3.15")
def test_a_lazy_import():
    found = _refusal("def f(^x): return x\n", type_imports=("lazy " + _IMPORT,))

    assert found.startswith("type-import-not-supported")


# ---- names that the file has ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "program",
    [
        "class Order: pass\n",
        "from store import Order\n",
        "def g():\n    Order = 1\n",
        "def g():\n    from shop import Order\n",
        "def g(): return Order\n",
        "from shop import Order\nOrder = None\n",
        "from store import *\n",
        "class A:\n    Order = 1\n",
    ],
)
def test_a_name_that_the_file_has(program):
    found = _refusal(program + "def f(^x): return x\n")

    assert found.startswith("type-import-name-taken")


@pytest.mark.parametrize(
    "other",
    [
        "from main import Order\n",
        "import main\nprint(main.Order)\n",
        "import main\nmain.Order = 1\n",
        "from main import *\nprint(Order)\n",
        "Order = 1\nfrom main import *\n",
    ],
)
def test_a_name_that_another_file_uses_on_the_module(other):
    found = _refusal("def f(^x): return x\n", {"other.py": other})

    assert found.startswith("type-import-name-taken")


def test_two_imports_of_one_name():
    imports = (_IMPORT, "from store import Order")

    assert _refusal("def f(^x): return x\n", type_imports=imports).startswith(
        "type-import-name-taken"
    )


@pytest.mark.parametrize("name", ["list", "__all__"])
def test_a_name_that_python_uses(name):
    imports = (f"from shop import {name}",)

    assert _refusal(
        "def f(^x): return x\n", type=f'"{name}"', type_imports=imports
    ).startswith("type-import-name-taken")


def test_the_name_of_a_submodule():
    files = {"pkg/__init__.py": "", "pkg/shop.py": ""}
    result = add_type_annotation(
        AddTypeAnnotationRequest(
            "pkg/__init__.py",
            Position(1, 7),
            type='"shop.Order"',
            type_imports=("from . import shop",),
            experimental=True,
        ),
        Workspace.from_texts(
            "/workspace", {**files, "pkg/__init__.py": "def f(x): return x\n"}
        ),
    )

    assert result.reasons[0].code == "type-import-name-taken"


# ---- TYPE_CHECKING -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("program", "files"),
    [
        ("TYPE_CHECKING = True\n", {}),
        ("from typing import TYPE_CHECKING\nTYPE_CHECKING = True\n", {}),
        ("from shop import TYPE_CHECKING\n", {}),
        ("def g(TYPE_CHECKING): pass\n", {}),
        ("import typing\ntyping.TYPE_CHECKING = True\n", {}),
        ("import typing\nsetattr(typing, 'TYPE_CHECKING', 1)\n", {}),
        ("", {"typing.py": "TYPE_CHECKING = True\n"}),
        ("from typing import TYPE_CHECKING\n", {"typing.py": "TYPE_CHECKING = True\n"}),
        ("import typing\ndel typing\n", {}),
        ("print(globals().get('TYPE_CHECKING'))\n", {}),
        ("print(eval(input()))\n", {}),
        ("import os; print()\n", {}),
        ("", {"other.py": "import main\nprint(hasattr(main, 'TYPE_CHECKING'))\n"}),
        ("", {"other.py": "import main\nprint(main.TYPE_CHECKING)\n"}),
        ("", {"other.py": "def g(m): return m.TYPE_CHECKING\n"}),
        ("", {"other.py": "from main import TYPE_CHECKING\n"}),
        ("", {"other.py": "TYPE_CHECKING = 1\nfrom main import *\n"}),
        ("", {"other.py": "import app, main\napp.from_object(main)\n"}),
        ("", {"other.py": "exec('import main; print(main.TYPE_CHECKING)')\n"}),
    ],
)
def test_where_type_checking_is_not_certain(program, files):
    found = _refusal(program + "def f(^x): return x\n", files)

    assert found.startswith("type-checking-not-certain")


@pytest.mark.parametrize(
    "other",
    [
        "import typing\nprint(typing.TYPE_CHECKING)\n",
        "import main\nprint(main.f(1), eval(input()))\n",
        "def g(node): return node.name == 'TYPE_CHECKING'\n",
    ],
)
def test_code_that_does_not_see_the_new_name(other):
    changed = _changed("def f(^x): return x\n", {"other.py": other})

    assert "from typing import TYPE_CHECKING\n" in changed


_READS_WHAT_TYPING_LOADS = {
    "other.py": "import collections\nprint(collections.abc.Sized)\n"
}


@pytest.mark.skipif(sys.version_info < (3, 7), reason="loaded at the start")
def test_code_that_misses_a_module_that_typing_loads():
    program = "def f(^x): return x\n"

    assert _refusal(program, _READS_WHAT_TYPING_LOADS).startswith(
        "type-checking-not-certain"
    )
    assert "import TYPE_CHECKING\n" in _changed(
        "from typing import Any\n" + program, _READS_WHAT_TYPING_LOADS
    )


@pytest.mark.skipif(sys.version_info < (3, 15), reason="new in Python 3.15")
@pytest.mark.parametrize(
    "above",
    [
        "lazy from typing import TYPE_CHECKING\n",
        "lazy from typing import Any\n",
        "__lazy_modules__ = ['typing']\nfrom typing import TYPE_CHECKING\n",
        "import sys\nsys.set_lazy_imports('all')\nfrom typing import TYPE_CHECKING\n",
    ],
)
def test_a_lazy_import_that_a_use_of_type_checking_would_run(above):
    found = _refusal(above + "def f(^x): return x\n", _READS_WHAT_TYPING_LOADS)

    assert found.startswith("type-checking-not-certain")


# ---- types that are evaluated --------------------------------------------------------------------------------------


@_BEFORE_PYTHON_3_14
@pytest.mark.parametrize(
    "program", ["def f(^x): return x\n", "class A:\n    def f(self, ^x): return x\n"]
)
def test_a_type_that_python_evaluates_must_be_quoted(program):
    assert _refusal(program, type="Order") == (
        "annotation-may-fail: Python evaluates the type when it runs the statement, and only type checkers import Order."
    )


@pytest.mark.parametrize(
    "program",
    [
        "from __future__ import annotations\ndef f(^x): return x\n",
        "def f():\n    ^x = 1\n",
    ],
)
@pytest.mark.skipif(sys.version_info < (3, 7), reason="needs the future import")
def test_a_type_that_python_never_evaluates(program):
    assert "x: Order" in _changed(program, type="Order")


@_SINCE_PYTHON_3_14
def test_a_type_that_python_evaluates_only_for_a_reader():
    assert "x: Order" in _changed("def f(^x): return x\n", type="Order")


# ---- readers that the user vouches for -----------------------------------------------------------------------------

_READ = "import inspect\ndef f(^x): return x\nprint(inspect.signature(f))\n"


def _warnings(program: str, files=None, **options) -> list[str]:
    result, _ = _run(program, files, allow_annotation_readers=True, **options)
    assert isinstance(result, Success), result
    return [warning.message for warning in result.warnings]


def test_the_warning_says_that_evaluating_the_type_fails():
    [warning] = _warnings(_READ)

    assert warning.endswith(
        " Evaluating the type fails there, as typing.get_type_hints does, since only type checkers import Order."
    )


def test_the_warning_says_it_also_for_an_import_that_the_file_has():
    program = (
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from shop import Order\n"
        + _READ
    )
    [warning] = _warnings(program, type_imports=())

    assert "only type checkers import Order" in warning


def test_the_warning_does_not_say_it_for_an_import_that_runs():
    [warning] = _warnings("from shop import Order\n" + _READ, type_imports=())

    assert "type checkers" not in warning


@pytest.mark.parametrize("type_", ["Order", 'dict[Order, "Order"]'])
def test_a_reader_that_makes_python_evaluate_the_type_fails(type_):
    found = _refusal(_READ, type=type_, allow_annotation_readers=True)

    assert found.startswith("annotation-may-fail")
    assert "only type checkers import Order" in found


def test_a_reader_is_no_reason_to_suggest_the_option_where_evaluating_fails():
    result, _ = _run(_READ, type="Order")

    assert result.reasons[0].code == "annotations-may-be-read"
    assert result.reasons[0].suggestion is None


# ---- the ways to give it -------------------------------------------------------------------------------------------


def test_a_name_that_nothing_binds_suggests_the_option():
    result, _ = _run("def f(^x): return x\n", type_imports=())

    assert result.reasons[0].message == "Nothing in the file binds Order."
    assert result.reasons[0].suggestion == (
        "Give the import that binds it in typeImports, as in --type-import 'from shop import Order'; it is written "
        "where it never runs. Whether the type is right is not checked here; a type checker does that."
    )


@pytest.mark.parametrize(
    ("refactoring", "program"),
    [
        ("add-type-annotation", "def total(price, line): return price\n"),
        (
            "change-type-annotation",
            "def total(price: str, line: str): return price\n",
        ),
    ],
)
def test_the_command_line(refactoring, program, tmp_path, capsys):
    (tmp_path / "main.py").write_text(program)
    save_the_running_version_for(tmp_path)

    code = cli.main(
        [refactoring, "--experimental", "--workspace", str(tmp_path), "--apply"]
        + ["--file", "main.py", "--selection-pattern", "def (total)"]
        + ["--type", 'price="Order"', "--type", 'line="Line"']
        + ["--type-import", _IMPORT, "--type-import", "from shop import Line"]
        + ["--commit-message"]
    )

    assert code == cli.EXIT_SUCCESS, capsys.readouterr().err
    assert (
        "if TYPE_CHECKING:\n    from shop import Order\n    from shop import Line\n"
        in (tmp_path / "main.py").read_text()
    )
    assert (
        '"typeImports":["from shop import Order","from shop import Line"]'
        in capsys.readouterr().out
    )


def _json_request(type_imports: object) -> dict:
    return {
        "location": {"file": "main.py", "selectionPattern": r"\((price)"},
        "options": {
            "type": '"Order"',
            "typeImports": type_imports,
            "experimental": True,
        },
    }


def test_a_batch():
    workspace = Workspace.from_texts(
        "/workspace", {"main.py": "def total(price): return price\n"}
    )
    request = {"refactoring": "add-type-annotation", **_json_request([_IMPORT])}

    result = run_actions_together(
        parse_actions(json.dumps(request), workspace), workspace
    )

    assert result.status is BatchStatus.SUCCESS
    assert _IMPORT in str(result.to_json())


def test_mcp(tmp_path):
    (tmp_path / "main.py").write_text("def total(price): return price\n")
    save_the_running_version_for(tmp_path)

    def answer(type_imports):
        arguments = {"workspace": str(tmp_path), **_json_request(type_imports)}
        return result_of(call(1, "add_type_annotation", arguments))

    assert answer([_IMPORT])["structuredContent"]["status"] == "success"
    assert "typeImports must be an array" in str(answer(_IMPORT))


def test_the_option_in_a_json_request():
    request = AddTypeAnnotationRequest(
        "main.py", Position(1, 1), type="Order", type_imports=(_IMPORT,)
    )

    assert request.to_json(".")["options"]["typeImports"] == [_IMPORT]
