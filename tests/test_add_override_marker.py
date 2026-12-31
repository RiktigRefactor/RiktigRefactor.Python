"""Add Override Marker: what the cases in tests/cases/add-override-marker do not show, such as messages and interfaces."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from textwrap import dedent, indent

import pytest
from running_python import save_the_running_version_for
from test_mcp import call, result_of

from riktigrefactor import cli
from riktigrefactor.add_override_marker import add_override_marker
from riktigrefactor.batch import BatchStatus, parse_actions, run_actions_together
from riktigrefactor.declared_dependencies import is_always_installed
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.override_markers import where_a_marker_may_be_read
from riktigrefactor.protocol import AddOverrideMarkerRequest, Success
from riktigrefactor.python_version import versions_declared
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.type_checking_constant import where_type_checking_may_be_set
from riktigrefactor.workspace import Workspace

_IMPORT = "from _override import override\n\n"
_MARKER = """\
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import override as override
else:

    def override(method):
        return method
"""
_PROGRAM = """\
from _override import override


class Price:
    def total(self):
        return 1


class Rounded(Price):
    def total(self):
        return 2

    def __repr__(self):
        return "2"


assert override
"""


def _run(program: str, marker: str = _MARKER):
    """With the cursor at the `^`."""
    offset = program.index("^")
    workspace = Workspace.from_texts(
        "/workspace", {"main.py": program.replace("^", ""), "_override.py": marker}
    )
    request = AddOverrideMarkerRequest(
        "main.py",
        workspace.file("main.py").position_of_offset(offset),
        experimental=True,
    )
    return add_override_marker(request, workspace), workspace


def _changed(program: str) -> str:
    result, workspace = _run(program)
    assert isinstance(result, Success), result
    return workspace.apply_edits(result.edits)["main.py"]


def _refusal(program: str, marker: str = _MARKER) -> str:
    result, _ = _run(program, marker)
    assert not isinstance(result, Success), result
    return f"{result.reasons[0].code}: {result.reasons[0].message}"


# ---- what gets a marker --------------------------------------------------------------------------------------------


def test_a_class_is_refused_when_one_of_its_methods_may_or_may_not_override():
    program = _IMPORT + dedent("""\
        from fancy import Fancy

        class ^Rounded(Fancy):
            def __repr__(self): return "2"
            def total(self): return 2
        """)

    assert _refusal(program) == (
        "base-not-known: Whether total overrides something is not certain: the base class Fancy is from outside the "
        "workspace and the standard library."
    )
    on_the_method = program.replace("^", "").replace("__repr__", "^__repr__")
    assert "    @override\n    def __repr__" in _changed(on_the_method)


@pytest.mark.parametrize(
    "decorator",
    ["dataclass", "dataclass(order=True)", "functools.total_ordering", "enum.unique"],
)
def test_a_decorator_of_python_keeps_the_members_of_a_base_class(decorator):
    pytest.importorskip("dataclasses")

    assert "@override" in _changed(
        _IMPORT
        + dedent(f"""\
            import enum, functools
            from dataclasses import dataclass

            @{decorator}
            class Price:
                def total(self): return 1

            class Rounded(Price):
                def ^total(self): return 2
            """)
    )


@pytest.mark.parametrize(
    "base", ["*bases", "bases[0]", "Price if Price else object", "lambda: 1"]
)
def test_a_base_class_that_is_no_name_is_not_known(base):
    found = _refusal(
        _IMPORT
        + dedent(f"""\
            class Price:
                def total(self): return 1

            bases = [Price]

            class Rounded({base}):
                def ^total(self): return 2
            """)
    )

    assert found.startswith("base-not-known")


def _class_whose_base_has(binding: str) -> str:
    return _IMPORT + dedent(f"""\
        names = [0]

        class Price:
            {binding}

        class Rounded(Price):
            def ^total(self): return 2
        """)


@pytest.mark.parametrize(
    "binding",
    [
        "total = None",
        "total, name = 1, 2",
        "class total: pass",
        "async def total(self): pass",
    ],
)
def test_what_gives_a_base_class_a_member(binding):
    assert "@override" in _changed(_class_whose_base_has(binding))


@pytest.mark.parametrize(
    "binding",
    [
        "from rates import total",
        "for total in (1, 2): pass",
        "with open(__file__) as total: pass",
        "names[0] = total = 1; del total",
    ],
)
def test_what_does_not_certainly_give_a_base_class_a_member(binding):
    assert _refusal(_class_whose_base_has(binding)) == (
        "base-not-known: Whether total overrides something is not certain: Price does not have total for certain."
    )


# ---- the marker ----------------------------------------------------------------------------------------------------

_ERROR = 'class Rounded(Exception):\n    def ^__str__(self): return "2"\n'


@pytest.mark.parametrize(
    "marker",
    [
        "def override(method, name=None):\n    return method\n",
        "def override(*method):\n    return method\n",
        "@print\ndef override(method):\n    return method\n",
        "def override(method):\n    method.seen = 1\n    return method\n",
        "def override(method):\n    return other\n",
        "async def override(method):\n    return method\n",
        "override = 1\n",
    ],
)
def test_a_fallback_that_may_do_more_than_return_its_argument(marker):
    module = "try:\n    from typing import override\nexcept ImportError:\n" + indent(
        marker, "    "
    )

    assert _refusal(_IMPORT + _ERROR, module) == (
        "marker-not-certain: The marker is not certain: override in main.py is not certainly a marker, or not certainly "
        "bound above the class."
    )


@pytest.mark.parametrize(
    "module",
    [
        "if 1:\n    from typing import override\n",
        "from typing import override\ndel override\n",
        "from typing import override\nfrom rates import *\n",
        "from typing import override\nfor override in (): pass\n",
        "from main import override\n",
        "try:\n    from typing import override\nexcept ImportError:\n    pass\n",
    ],
)
def test_a_module_that_does_not_certainly_have_a_marker(module):
    assert _refusal(_IMPORT + _ERROR, module).startswith("marker-not-certain")


def test_a_refusal_without_a_marker_shows_what_to_add(tmp_path):
    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "price.py").write_text(_ERROR.replace("^", ""))
    (tmp_path / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.7"\n')
    workspace = Workspace.load(tmp_path)
    position = workspace.file("shop/price.py").position_of_offset(6)

    result = add_override_marker(
        AddOverrideMarkerRequest("shop/price.py", position, experimental=True),
        workspace,
    )

    [reason] = result.reasons
    assert reason.code == "marker-not-available"
    first_line, _, module = reason.suggestion.partition("\n")
    assert first_line == (
        "Add `from shop._override import override` to the file. From then on, the tool adds the same import to the other "
        "files where it certainly works, as long as every file that imports a marker has the same one. Where the project "
        "has no module with a marker yet, add shop._override, once:"
    )
    assert dedent(module) == _MARKER


def _write(directory: Path, files: dict[str, str]) -> None:
    """With the same line ends on every system, since positions and results are compared."""
    for path, text in files.items():
        (directory / path).parent.mkdir(parents=True, exist_ok=True)
        (directory / path).write_bytes(text.encode())


def test_a_project_needs_its_import_by_hand_in_one_file_only(tmp_path):
    """As the refusal says."""
    files = {
        "pyproject.toml": '[project]\nrequires-python = ">=3.7"\n',
        "shop/__init__.py": "from . import price, rate\n",
        "shop/price.py": _ERROR.replace("^", ""),
        "shop/rate.py": _ERROR.replace("^", ""),
    }
    _write(tmp_path, files)

    def result_for(path):
        workspace = Workspace.load(tmp_path)
        position = workspace.file(path).position_of_offset(6)
        request = AddOverrideMarkerRequest(path, position, experimental=True)
        return add_override_marker(request, workspace), workspace

    refused, _ = result_for("shop/price.py")
    first_line, _, module = refused.reasons[0].suggestion.partition("\n")
    statement = first_line.split("`")[1]
    by_hand = {
        "shop/_override.py": dedent(module),
        "shop/price.py": f"{statement}\n\n\n" + files["shop/price.py"],
    }
    _write(tmp_path, by_hand)

    result, workspace = result_for("shop/rate.py")

    assert isinstance(result, Success), result
    changed = workspace.apply_edits(result.edits)["shop/rate.py"]
    assert changed.startswith(f"{statement}\n\n\nclass Rounded")


# ---- the import that the other files have ----------------------------------------------------------------------------

_OLDEST_ACCEPTED = "{}.{}".format(*min((3, 7), sys.version_info[:2]))
_PROJECT_FOR_3_7 = '[project]\nrequires-python = ">=3.7"\n'
_SHOP = {
    "pyproject.toml": _PROJECT_FOR_3_7,
    "shop/__init__.py": "",
    "shop/_override.py": _MARKER,
    "shop/price.py": "from shop._override import override\n",
    "main.py": "import shop.price\n\n" + _ERROR,
}


def _import_added(directory: Path, files: dict[str, str]) -> str:
    """The added line, in the file with the cursor at the `^`, or why the tool refuses."""
    _write(directory, {path: text.replace("^", "") for path, text in files.items()})
    [target] = [path for path, text in files.items() if "^" in text]
    workspace = Workspace.load(directory)
    position = workspace.file(target).position_of_offset(files[target].index("^"))
    result = add_override_marker(
        AddOverrideMarkerRequest(target, position, experimental=True), workspace
    )
    if not isinstance(result, Success):
        message = result.reasons[0].message
        return message.partition("typing_extensions 4.4 or later, and ")[2] or message
    [line] = [
        line
        for line in workspace.apply_edits(result.edits)[target].splitlines()
        if " import overrid" in line
    ]
    return line


def test_the_import_that_another_file_has(tmp_path):
    assert _import_added(tmp_path, _SHOP) == "from shop._override import override"


@pytest.mark.parametrize(
    "module",
    [
        "from typing import TYPE_CHECKING as T\nif T:\n    from typing_extensions import override\n"
        "else:\n    def override(method): return method\n",
        "import typing\nif typing.TYPE_CHECKING:\n    from typing_extensions import override\n"
        "else:\n    def override(method): return method\n",
        pytest.param(
            "from __future__ import annotations\nimport sys\nif sys.version_info >= (3, 12):\n"
            "    from typing import override\nelse:\n    def override(method): return method\n",
            marks=pytest.mark.skipif(
                sys.version_info < (3, 7), reason="does not compile"
            ),
        ),
        "import sys\nif sys.version_info < (3, 12):\n    def override(method): return method\n"
        "else:\n    from typing import override\n",
        "try:\n    from typing import override\nexcept ImportError:\n    def override(method): return method\n",
        "try:\n    from typing_extensions import override\nexcept ImportError:\n"
        "    def override(method): return method\n",
        '"""Marks."""\nfrom typing import TYPE_CHECKING, Any, Callable, TypeVar\n\n__all__ = ["override"]\n'
        'F = TypeVar("F", bound=Callable[..., Any])\nif TYPE_CHECKING:\n    from typing_extensions import override\n'
        "else:\n    def override(method: F) -> F:\n        return method\n",
    ],
)
def test_a_module_with_a_marker_that_does_nothing_else(module, tmp_path):
    files = {**_SHOP, "shop/_override.py": module}

    assert _import_added(tmp_path, files) == "from shop._override import override"


_FALLBACK = "    def override(method): return method\n"
_UNLESS_CHECKING = (
    "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from typing_extensions import override\nelse:\n"
    + _FALLBACK
)


@pytest.mark.parametrize(
    ("module", "why"),
    [
        (
            "from typing import override\n",
            f"shop/_override.py fails on Python {_OLDEST_ACCEPTED}, which has no typing.override",
        ),
        (
            "from typing_extensions import override\n",
            f"shop/_override.py needs typing_extensions on Python {_OLDEST_ACCEPTED}, and the project does not declare that it always has 4.4 "
            "or later there",
        ),
        (
            "import sys\nif sys.version_info >= (3, 11):\n    from typing import override\nelse:\n"
            + _FALLBACK,
            "shop/_override.py fails on Python 3.11, which has no typing.override",
        ),
        (
            "try:\n    from typing import override\nexcept (ImportError, KeyError):\n"
            + _FALLBACK,
            "line 3 of shop/_override.py is not known to do nothing else",
        ),
        (
            "import logging\n" + _UNLESS_CHECKING,
            "line 1 of shop/_override.py is not known to do nothing else",
        ),
        (
            "from shop import price\n" + _UNLESS_CHECKING,
            "line 1 of shop/_override.py is not known to do nothing else",
        ),
        (
            _UNLESS_CHECKING + "print()\n",
            "line 6 of shop/_override.py is not known to do nothing else",
        ),
        (
            _UNLESS_CHECKING + "def __getattr__(name): return name\n",
            "line 6 of shop/_override.py is not known to do nothing else",
        ),
        (
            _UNLESS_CHECKING.replace("(method)", "(method: Method)"),
            "line 5 of shop/_override.py is not known to do nothing else",
        ),
        (
            "from typing import TypeVar\nF = TypeVar('F', str)\n" + _UNLESS_CHECKING,
            "line 2 of shop/_override.py is not known to do nothing else",
        ),
    ],
)
def test_a_module_with_a_marker_that_may_fail_or_do_more(module, why, tmp_path):
    files = {**_SHOP, "shop/_override.py": module}

    assert _import_added(tmp_path, files) == (
        f"the import that the other files have may not work here: {why}."
    )


@pytest.mark.skipif(sys.version_info < (3, 8), reason="does not parse")
def test_a_module_with_a_marker_that_an_older_python_cannot_compile(tmp_path):
    module = _UNLESS_CHECKING.replace("(method)", "(method, /)")

    assert "line 5 of shop/_override.py" in _import_added(
        tmp_path, {**_SHOP, "shop/_override.py": module}
    )


_ALONE = "class Rounded(Exception):\n    def ^__str__(self): return '2'\n"
_WITHOUT_MAIN = {path: text for path, text in _SHOP.items() if path != "main.py"}


@pytest.mark.parametrize(
    ("others", "expected"),
    [
        # What imports the file shows that it is a part of the package.
        ({"main.py": "import shop.rate\n"}, "from shop._override import override"),
        (
            {"shop/__init__.py": "from . import rate\n"},
            "from shop._override import override",
        ),
        ({}, "shop/rate.py may run as a script"),
        (
            {"shop/run.py": "import rate\n"},
            "shop/run.py may import shop.rate by the name rate",
        ),
        (
            {
                "main.py": "import shop.rate\n",
                "tool.py": "import importlib\nimportlib.import_module('rate')\n",
            },
            "tool.py may import shop.rate by the name rate",
        ),
    ],
)
def test_how_a_file_of_the_package_is_run(others, expected, tmp_path):
    files = {**_WITHOUT_MAIN, "shop/rate.py": _ALONE, **others}

    assert expected in _import_added(tmp_path, files)


@pytest.mark.parametrize("start", ["#!/usr/bin/env python3\n", "__package__ = None\n"])
def test_a_file_of_the_package_that_looks_like_a_script(start, tmp_path):
    files = {
        **_WITHOUT_MAIN,
        "shop/rate.py": start + _ALONE,
        "main.py": "import shop.rate\n",
    }

    assert "shop/rate.py may run as a script" in _import_added(tmp_path, files)


def test_a_package_with_the_name_of_a_module_of_python(tmp_path):
    files = {
        path.replace("shop", "queue"): text.replace("shop", "queue")
        for path, text in _SHOP.items()
    }

    assert not _import_added(tmp_path, files).startswith("from")


def test_a_script_that_no_module_of_its_directory_is_known_to_be_next_to(tmp_path):
    files = {"_override.py": _MARKER, "price.py": _IMPORT, "tool.py": _ALONE}

    assert "tool.py imports no other module of its directory" in _import_added(
        tmp_path, files
    )
    assert (
        _import_added(tmp_path, {**files, "main.py": "import tool\n"})
        == "from _override import override"
    )


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Python has no tomllib")
@pytest.mark.parametrize(
    ("requirement", "expected"),
    [
        (
            '"typing_extensions>=4.4"',
            "from typing_extensions import override as overrides",
        ),
        ("", "the other files import a marker from typing_extensions."),
    ],
)
def test_the_marker_of_typing_extensions_counts_only_where_the_project_always_has_it(
    requirement, expected, tmp_path
):
    """What the other files have says nothing, since they may be tests, or run on fewer versions."""
    files = {
        **_SHOP,
        "pyproject.toml": f"{_PROJECT_FOR_3_7}dependencies = [{requirement}]\n",
        "shop/price.py": "from typing_extensions import override as overrides\n",
    }

    assert _import_added(tmp_path, files) == expected


def test_a_requirements_file_does_not_say_what_users_have(tmp_path):
    """As in ApprovalTests.Python."""
    files = {
        **_SHOP,
        "requirements.txt": "typing_extensions>=4.4\n",
        "setup.py": "setup(python_requires='>=3.8', install_requires=required())\n",
        "shop/price.py": "from typing_extensions import override\n",
    }
    del files["pyproject.toml"]

    assert _import_added(tmp_path, files) == (
        "the other files import a marker from typing_extensions."
    )


@pytest.mark.parametrize(
    "code",
    [
        "[m for m in ('shop._override',) if m in sys.modules]",
        "sys.modules.get('shop._override')",
        "getattr(shop, '_override', None)",
        "shop._override",
    ],
)
def test_code_that_may_notice_that_the_module_is_loaded(code, tmp_path):
    files = {**_SHOP, "other.py": f"import sys, shop\n\n\ndef later():\n    {code}\n"}

    assert _import_added(tmp_path, files).startswith("The marker is not certain")


@pytest.mark.parametrize("start", ["", "import typing\n\n"])
@pytest.mark.parametrize("module", ["typing_extensions", "shop._override"])
def test_other_files_that_show_that_older_versions_matter(start, module, tmp_path):
    """The project declares no versions where the tool looks, as ApprovalTests.Python, which needs 3.11."""
    files = {
        **_SHOP,
        "setup/versions.py": "PYTHON = '>=3.11'\n",
        "shop/price.py": f"from {module} import override\n",
        "main.py": start + _ERROR,
    }
    del files["pyproject.toml"]

    assert _import_added(tmp_path, files).startswith("the ")


def test_a_module_that_gives_the_marker_on_is_no_other_place(tmp_path):
    files = {
        **_SHOP,
        "shop/marks.py": "from shop._override import override as override\n",
        "shop/price.py": "from shop.marks import override\n",
    }

    assert "line 1 of shop/marks.py" in _import_added(tmp_path, files)


# ---- the text ------------------------------------------------------------------------------------------------------


def test_a_comment_that_ends_in_a_backslash_joins_no_lines():
    assert _changed(
        _IMPORT
        + dedent("""\
            class Rounded(Exception):
              # odd \\
                def ^__str__(self): return "2"
            """)
    ) == _IMPORT + dedent("""\
        class Rounded(Exception):
          # odd \\
            @override
            def __str__(self): return "2"
        """)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="typing has no marker")
def test_an_import_that_shares_its_line_is_refused():
    assert _refusal("import os; RATE = 1\n\n" + _ERROR) == (
        "marker-not-certain: The marker is not certain: the last import at the top shares its line with other code."
    )


@pytest.mark.skipif(sys.version_info < (3, 12), reason="typing has no marker")
@pytest.mark.parametrize(
    ("code", "is_accepted"),
    [
        ('subprocess.run(["conda", "create", "--override-channels"])', True),
        ('subprocess.run([sys.executable, "-c", "from main import override"])', False),
        ('exec("override")', False),
        ("eval(code)", True),
        ('getattr(module, "override", None)', False),
        ('names = ["override"]', True),
        ('"re" in sys.modules', False),
        ('sys.modules["main"]', True),
    ],
)
def test_code_that_may_look_for_the_import(code, is_accepted):
    result, _ = _run(
        f"import subprocess, sys\n\n{_ERROR}\n\ndef later(module, code):\n    {code}\n"
    )

    assert isinstance(result, Success) == is_accepted, result


def _import_beside(directory: Path, other: str) -> str:
    """With another file that has an attribute `override` of something."""
    files = {
        "pyproject.toml": '[project]\nrequires-python = ">=3.12"\n',
        "price.py": _ERROR,
        "marks.py": _MARKER,
        "other.py": other,
    }
    return _import_added(directory, files)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="typing has no marker")
@pytest.mark.parametrize(
    "other",
    [
        "import typing\nmark = typing.override\n",
        "import typing as t\n\nclass A:\n    @t.override\n    def __repr__(self): return ''\n",
        "import typing_extensions\nmark = typing_extensions.override\n",
        "import marks\nmark = marks.override\n",
        "import marks as price\nmark = price.override\n",
    ],
)
def test_the_marker_of_another_module_is_not_the_new_name(other, tmp_path):
    assert _import_beside(tmp_path, other) == "from typing import override"


@pytest.mark.skipif(sys.version_info < (3, 12), reason="typing has no marker")
@pytest.mark.parametrize(
    "other",
    [
        "import price\nmark = lambda: price.override\n",
        "import price as typing\nmark = lambda: typing.override\n",
        "import typing\nif typing.TYPE_CHECKING:\n    import price as typing\nmark = lambda: typing.override\n",
        "import typing\n\ndef mark(typing): return typing.override\n",
        "import typing, price\nfor one in (typing, price): getattr(one, 'x', one).override\n",
        "import sys\nmark = lambda: sys.modules['price'].override\n",
        "from fancy import plugin\nmark = lambda: plugin.override\n",
        "import fancy\nmark = lambda: fancy.override\n",
    ],
)
def test_an_attribute_that_may_be_the_new_name(other, tmp_path):
    assert _import_beside(tmp_path, other).startswith("The marker is not certain")


@pytest.mark.skipif(sys.version_info < (3, 12), reason="typing has no marker")
def test_the_marker_of_typing_in_one_file_and_an_import_in_the_others(tmp_path):
    files = {
        **_SHOP,
        "pyproject.toml": '[project]\nrequires-python = ">=3.12"\n',
        "shop/rate.py": "import typing\n\nmark = typing.override\n",
    }

    assert _import_added(tmp_path, files) == "from shop._override import override"


def _may_miss_collections_abc(first_import: str) -> str:
    """The code of a file that finds `collections.abc` only when something has loaded it."""
    workspace = Workspace.from_texts(
        "/workspace",
        {
            "main.py": f"{first_import}\n\n" + _ERROR.replace("^", ""),
            "third.py": "import collections\n\nprint(hasattr(collections, 'abc'))\n",
        },
    )
    file = workspace.file("main.py")
    position = file.position_of_offset(file.text.index("__str__"))
    result = add_override_marker(
        AddOverrideMarkerRequest("main.py", position, experimental=True), workspace
    )
    return "accepted" if isinstance(result, Success) else result.reasons[0].message


@pytest.mark.skipif(sys.version_info < (3, 12), reason="typing has no marker")
def test_a_submodule_that_the_import_may_load_first():
    refusal = "The marker is not certain: importing typing can load collections.abc, which code reads without importing it."

    assert _may_miss_collections_abc("import typing") == "accepted"
    assert _may_miss_collections_abc("import collections.abc") == "accepted"
    assert _may_miss_collections_abc("import os") == refusal


# ---- what a project declares ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "text", "oldest"),
    [
        ("pyproject.toml", '[project]\nrequires-python = ">=3.12"\n', (3, 12)),
        ("pyproject.toml", '[project]\nrequires-python = ">=3.8,<4"\n', (3, 8)),
        ("pyproject.toml", '[tool.poetry.dependencies]\npython = "^3.13"\n', (3, 13)),
        ("setup.cfg", "[options]\npython_requires = >=3.10\n", (3, 10)),
    ],
)
def test_the_versions_that_a_project_declares(name, text, oldest, tmp_path):
    (tmp_path / name).write_text(text)

    assert versions_declared(tmp_path, "src/shop/price.py")[0] == oldest


@pytest.mark.parametrize(
    ("name", "text", "declared"),
    [
        ("setup.py", "setup(python_requires='>=' + VERSION)\n", ()),
        ("riktig.toml", 'python = "3.14"\n', None),
        ("pyproject.toml", "[project]\n", None),
    ],
)
def test_a_project_that_declares_no_version_or_not_clearly(
    name, text, declared, tmp_path
):
    (tmp_path / ".git").mkdir()
    (tmp_path / name).write_text(text)

    assert versions_declared(tmp_path, "price.py") == declared


def test_the_nearest_file_that_declares_a_version_counts(tmp_path):
    (tmp_path / "shop").mkdir()
    (tmp_path / "setup.cfg").write_text("[options]\npython_requires = >=3.12\n")
    (tmp_path / "shop" / "setup.cfg").write_text("[options]\npython_requires = >=3.7\n")

    assert versions_declared(tmp_path, "shop/price.py")[0] == (3, 7)
    assert versions_declared(tmp_path, "price.py")[0] == (3, 12)


def _is_installed(directory: Path, pyproject: str, file: str = "price.py") -> bool:
    (directory / "pyproject.toml").write_text(pyproject)
    return is_always_installed(directory, file, "typing-extensions", (4, 4))


def _project_with(*dependencies: str) -> str:
    return (
        f'[project]\nrequires-python = ">=3.8"\ndependencies = {list(dependencies)}\n'
    )


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Python has no tomllib")
@pytest.mark.parametrize(
    "requirement",
    [
        "typing_extensions>=4.4",
        "typing-extensions >= 4.4.0, < 5",
        "Typing.Extensions ~=4.12",
        "typing_extensions==4.*,>=4.6",
        'typing_extensions>=4.4 ; python_version >= "3.8"',
    ],
)
def test_a_dependency_that_a_project_always_has(requirement, tmp_path):
    assert _is_installed(tmp_path, _project_with("requests", requirement))


@pytest.mark.parametrize(
    "requirement",
    [
        "typing_extensions",
        "typing_extensions>=4.3",
        "typing_extensions>=4",
        "typing_extensions!=4.4",
        "typing_extensions<=4.12",
        "typing_extensions>=4.4rc1",
        "typing_extensions>=4.4,nonsense",
        "typing_extensions @ https://example.com/typing_extensions-4.4.zip",
        "typing_extensions_more>=4.4",
        'typing_extensions>=4.4; python_version < "3.12"',
        'typing_extensions>=4.4; sys_platform == "linux"',
        'typing_extensions>=4.4; python_version >= "3.8" and extra == "test"',
    ],
)
def test_a_dependency_that_a_project_may_not_have(requirement, tmp_path):
    assert not _is_installed(tmp_path, _project_with(requirement))


@pytest.mark.parametrize(
    "pyproject",
    [
        '[project]\ndynamic = ["dependencies"]\n',
        '[project]\ndynamic = ["dependencies"]\ndependencies = ["typing_extensions>=4.4"]\n',
        '[project]\ndependencies = ["typing_extensions>=4.4", 1]\n',
        '[project.optional-dependencies]\ntest = ["typing_extensions>=4.4"]\n',
        '[dependency-groups]\ndev = ["typing_extensions>=4.4"]\n',
        '[tool.poetry.dependencies]\ntyping_extensions = ">=4.4"\n',
        "not TOML",
    ],
)
def test_dependencies_that_are_not_certain(pyproject, tmp_path):
    assert not _is_installed(tmp_path, pyproject)


def test_the_dependencies_of_the_nearest_project_count(tmp_path):
    (tmp_path / "plugin").mkdir()
    (tmp_path / "plugin" / "setup.py").write_text("setup()\n")

    assert not _is_installed(
        tmp_path, _project_with("typing_extensions>=4.4"), "plugin/price.py"
    )


# ---- the ways to run it --------------------------------------------------------------------------------------------


def _project(directory: Path) -> Path:
    (directory / "main.py").write_text(_PROGRAM)
    (directory / "_override.py").write_text(_MARKER)
    save_the_running_version_for(directory)
    return directory


def test_the_command_line(tmp_path, capsys):
    code = cli.main(
        ["add-override-marker", "--experimental", "--apply", "--commit-message"]
        + ["--workspace", str(_project(tmp_path)), "--file", "main.py"]
        + ["--selection-pattern", "class (Rounded)"]
    )

    output = capsys.readouterr()
    assert code == cli.EXIT_SUCCESS, output.err
    assert (tmp_path / "main.py").read_text().count("    @override\n") == 2
    assert ". r Add Override Marker to `Rounded`\n" in output.out


def test_mcp(tmp_path):
    arguments = {
        "workspace": str(_project(tmp_path)),
        "location": {"file": "main.py", "selectionPattern": "class (Rounded)"},
        "options": {"experimental": True},
    }

    answer = result_of(call(1, "add_override_marker", arguments))

    assert answer["structuredContent"]["status"] == "success"


def _action(refactoring: str, pattern: str, **options) -> str:
    return json.dumps(
        {
            "refactoring": refactoring,
            "location": {"file": "main.py", "selectionPattern": pattern},
            "options": {**options, "experimental": True},
        }
    )


def test_a_batch_with_a_rename_of_the_base_method():
    workspace = Workspace.from_texts(
        "/workspace", {"main.py": _PROGRAM, "_override.py": _MARKER}
    )
    actions = [
        _action("rename", r"def (total)\(self\):\s+return 1", newName="amount"),
        _action("add-override-marker", "class (Rounded)"),
    ]

    result = run_actions_together(
        parse_actions("\n".join(actions), workspace), workspace
    )

    assert result.status is BatchStatus.SUCCESS, result
    text = workspace.apply_edits(result.edits)["main.py"]
    assert "    @override\n    def amount(self):\n        return 2\n" in text


def test_the_source_of_the_tool_can_get_markers_itself():
    """Nothing there may look like code that reads the marker, or sets `TYPE_CHECKING`, not even in a string."""
    source = Path(cli.__file__).parent
    files = {path.name: path.read_text("utf-8") for path in source.glob("*.py")}
    workspace = Workspace.from_texts("/workspace", files)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))

    assert where_a_marker_may_be_read(context) is None
    assert where_type_checking_may_be_set(context) is None
