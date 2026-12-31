"""Every use of a function of Python is found, however the program reaches it, and no more than that."""

from __future__ import annotations

import sys
import types

import pytest

from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.target_python import RUNNING_PYTHON
from riktigrefactor.uses_of_paths import SuspectPaths, _names_of_path
from riktigrefactor.workspace import Workspace


def _uses_of(path, main, lib=""):
    """Each use in main.py, as the line, how it is written, and "called" when it is only called."""
    workspace = Workspace.from_texts("/project", {"main.py": main, "lib.py": lib})
    uses = analyze_workspace(workspace).meanings.uses_of(SuspectPaths(path))
    return [
        "{}: {}{}".format(
            use.location.start.line,
            use.file.text_of(use.node),
            "" if use.call is None else " called",
        )
        for use in uses
        if use.file.path == "main.py"
    ]


@pytest.mark.parametrize(
    ("path", "main", "expected"),
    [
        ("builtins.vars", "vars(x)", ["1: vars called"]),
        ("builtins.vars", "other = vars\nother(x)", ["1: vars"]),
        ("sys.path", "import sys\nsys.path.append(x)", ["2: sys.path"]),
        ("sys.path", "import sys\nsys.path = []", ["2: sys.path"]),
        ("sys.path", "import sys\ngetattr(sys, 'path')", ["2: getattr(sys, 'path')"]),
        ("sys.path", "import mock\nmock.patch('sys.path', [])", ["2: 'sys.path'"]),
        (
            "builtins.vars",
            "from six.moves.builtins import vars as v\nv(x)",
            ["2: v called"],
        ),
        (
            "builtins.vars",
            "import six.moves.builtins as b\nb.vars(x)",
            ["2: b.vars called"],
        ),
        ("sys.path", "from sys import path", []),
        ("sys.path", "import sys\nprint(sys.argv)", []),
        ("sys.path", "import sys\nhasattr(sys, 'path')", []),
        ("sys.path", "import os\nos.path.join(x)", []),
        (
            "inspect.stack",
            "from importlib import import_module\nimport_module('inspect').stack()",
            ["2: import_module('inspect').stack called"],
        ),
        ("sys.path", "import sys\nglobals()['sys'].path", ["2: globals()['sys'].path"]),
        ("sys.path", "import os\nos.sys.path.append(x)", ["2: os.sys.path"]),
        (
            "inspect.stack",
            "import sys\nsys.modules['inspect'].stack()",
            ["2: sys.modules['inspect'].stack called"],
        ),
        (
            "builtins.vars",
            "class A:\n    from builtins import vars",
            ["2: vars"],
        ),
    ],
)
def test_a_use_is_found(path, main, expected):
    assert _uses_of(path, main) == expected


@pytest.mark.parametrize(
    ("main", "expected"),
    [
        ("from lib import other\nother(x)", ["2: other called"]),
        ("from lib import *\nother(x)", ["2: other called"]),
        ("import lib\nlib.other(x)", ["2: lib.other called"]),
        ("import lib\nlib.builtins.vars(x)", ["2: lib.builtins.vars called"]),
        ("import lib\ntools = [lib]\ntools[0].other(x)", ["3: tools[0].other called"]),
        ("import lib\ntools = lib\ngetattr(tools, 'other')", ["2: lib"]),
        ("import lib\ntools = lib\ntools.describe(x)", []),
        ("import lib\nx.other(x)", []),
    ],
)
def test_a_use_through_a_module_of_the_workspace_is_found(main, expected):
    lib = "import builtins\nfrom builtins import vars as other\ndef describe(x): pass\n"

    assert _uses_of("builtins.vars", main, lib) == expected


@pytest.mark.parametrize(
    ("use_of_the_module", "expected"),
    [
        ("s = sys\ns.settrace(f)", ["2: sys"]),
        ("show(sys)\nname = 'settrace'", ["2: sys"]),
        ("vars(sys)['settrace']", ["2: sys"]),
        ("sys.__dict__['settrace']", ["2: sys"]),
        ("show(sys)", []),
        ("print(sys)\nx.settrace(f)", []),
        ("monkeypatch.setattr(sys, 'argv', x)\nx.settrace(f)", []),
        ("isinstance(sys, type)\nx.settrace(f)", []),
        ("sys is None\nx.settrace(f)", []),
    ],
)
def test_a_module_used_as_a_value_is_a_use_when_the_name_of_the_member_is_spelled(
    use_of_the_module, expected
):
    main = "import sys\n" + use_of_the_module

    assert _uses_of("sys.settrace", main) == expected


@pytest.mark.parametrize(
    ("main", "expected"),
    [
        ("x.getmembers(y)", ["1: x.getmembers called"]),
        ("import six\nsix.getmembers(y)", ["2: six.getmembers called"]),
        ("from six import *\ngetmembers(y)", ["2: getmembers called"]),
        ("import inspect\ninspect.getmembers(y)", []),
    ],
)
def test_a_name_on_any_object(main, expected):
    assert _uses_of("*.getmembers", main) == expected


def test_a_module_is_known_by_every_name_that_another_module_of_python_has_for_it():
    modules_with_dangerous_functions = {
        "builtins", "gc", "importlib", "inspect", "logging", "operator", "pkgutil", "runpy", "site", "sys", "timeit",
        "unittest",
    }  # fmt: skip
    held = [
        (holder.__name__ + "." + name, value.__name__)
        for holder in list(sys.modules.values())
        if getattr(holder, "__name__", "").partition(".")[0]
        in modules_with_dangerous_functions
        for name, value in list(vars(holder).items())
        if isinstance(value, types.ModuleType)
        and value.__name__ in modules_with_dangerous_functions
        and "." not in value.__name__
    ]

    assert held
    assert [
        path for path, name in held if name not in _names_of_path(RUNNING_PYTHON, path)
    ] == []
