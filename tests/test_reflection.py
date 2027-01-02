"""What counts as reflection when a method is renamed: everything that is not known to be harmless."""

import gc
import importlib
import inspect
import pkgutil
import runpy
import sys
import typing
import warnings

import pytest

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import Position, Refused, RenameRequest, Success
from riktigrefactor.reflection import (
    HARMLESS_STANDARD_MODULES,
    _is_reflective_member,
    find_reflection,
)
from riktigrefactor.rename import rename
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.target_python import RUNNING_PYTHON
from riktigrefactor.workspace import Workspace

_REFLECTIVE_FUNCTIONS = [
    sys._getframe,
    typing.get_type_hints,
    *(
        value
        for module in (gc, importlib, inspect, pkgutil, runpy)
        for name, value in vars(module).items()
        if not name.startswith("_")
        and callable(value)
        and getattr(value, "__module__", None) == module.__name__
    ),
]


def test_harmless_modules_do_not_give_reflective_functions():
    given = []
    for name in sorted(HARMLESS_STANDARD_MODULES):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                members = vars(importlib.import_module(name))
            except ImportError:  # of another platform or version
                continue
        given += [
            f"{name}.{member}"
            for member, value in members.items()
            if any(value is function for function in _REFLECTIVE_FUNCTIONS)
            and not _is_reflective_member(RUNNING_PYTHON, name, member)
        ]

    assert given == []


def _descriptions(text, **options):
    workspace = Workspace.from_texts("/project", {"main.py": text})
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    return [description for _, description, _ in find_reflection(context, **options)]


@pytest.mark.parametrize(
    ("code", "gives_a_hinted_class"),
    [
        ("order.type  # not dataclasses.fields", False),
        ("import dataclasses\ndataclasses.fields(x)[0].type", True),
    ],
)
def test_type_of_a_field_matters_only_where_code_lists_fields(
    code, gives_a_hinted_class
):
    found = _descriptions(code, trusts_type_hints=True)
    assert any("a class that a type hint names" in d for d in found) == (
        gives_a_hinted_class
    )


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("x.__new_in_python_4__", ["the use of __new_in_python_4__"]),
        ("import pdb", ["the import of pdb"]),
        ("import pty, posix, tkinter, wsgiref.util, xmlrpc.client", []),
        ("import xmlrpc.server", ["the import of xmlrpc.server"]),
        ("import inspect\ninspect.isclass(x)\ninspect.signature(x)", []),
        ("import inspect\ninspect.stack()", ["the use of inspect.stack"]),
        ("from inspect import cleandoc", []),
        ("from inspect import currentframe", ["the import of inspect.currentframe"]),
        ("from inspect import *", ["the import of inspect.*"]),
        ("import inspect\nm = inspect", ["the module inspect used as a value"]),
        ("import importlib.metadata\nimportlib.metadata.version('x')", []),
        ("from importlib import metadata\nmetadata.version('x')", []),
        (
            "import importlib as m\nm.sys",
            ["the module sys used as a value"],
        ),
        (
            "from importlib.metadata import entry_points",
            ["the import of importlib.metadata.entry_points"],
        ),
        ("import importlib.util", ["the import of importlib.util"]),
        (
            "import importlib.metadata\nimportlib.util",
            ["the module importlib.util used as a value"],
        ),
        ("import pickle\npickle.dumps(x)", []),
        ("import pickle\npickle.loads(x)", ["the use of pickle.loads"]),
        ("import builtins\nbuiltins.open(x)", []),
        ("import builtins\nbuiltins.type(x)", ["the use of builtins.type"]),
        ("import builtins\nbuiltins.str = x", ["the change of builtins.str"]),
        ("import datetime\ndatetime.date = x", ["the change of datetime.date"]),
        ("import functools\nfunctools.wraps = x", ["the change of functools.wraps"]),
        ("import time\ntime.sleep = x", []),
        ("import sys\nsys.stdout = x", []),
        ("mock.patch('datetime.date')", ["the replacement of datetime.date"]),
        ("patch('builtins.str', x)", ["the replacement of builtins.str"]),
        ("patch(target='builtins.str')", ["the replacement of builtins.str"]),
        (
            "monkeypatch.setattr('datetime.date', x)",
            ["the replacement of datetime.date"],
        ),
        (
            "import datetime as d\npatch('main.d.date')",
            ["the replacement of main.d.date"],
        ),
        (
            "mock.patch.multiple('datetime', date=x)",
            ["the replacement of datetime.date"],
        ),
        (
            "mock.patch('builtins.' + name)",
            ["a use of patch with a name that is not a literal"],
        ),
        (
            "from unittest.mock import patch\np = patch",
            ["the use of mock.patch as a value"],
        ),
        ("mock.patch('time.sleep'), mock.patch('builtins.open')", []),
        ("mock.patch('main.show'), mock.patch.object(order, 'total')", []),
        ("client.patch(url, x)", []),
        ("client.patch(url)  # no mock", []),
        (
            "import mock\nclient.patch(url)",
            ["a use of patch with a name that is not a literal"],
        ),
        ("import types\nisinstance(x, types.MethodType)", []),
        ("import types\nisinstance(x, (str, types.MethodType))", []),
        ("import types\ntypes.MethodType(f, x)", ["the use of types.MethodType"]),
        ("from types import TracebackType", []),
        ("from sys import call_tracing", ["the import of sys.call_tracing"]),
        ("import sys\nsys.call_tracing(f, ())", ["the use of sys.call_tracing"]),
        ("import sys\ns = sys", ["the module sys used as a value"]),
        (
            "import os\nos.sys.call_tracing(f, ())",
            ["the use of sys.call_tracing", "the use of .sys"],
        ),
        ("'{0.__class__}'.format(x)", ["the string '{0.__class__}'"]),
        ("getattr(x, 'f_locals')", ["the string 'f_locals'"]),
        ("import os\ns = os", ["the module os used as a value"]),
        ("x._hidden", ["the use of ._hidden, which no code of the workspace defines,"]),
        ("getattr(x, '_hidden')", ["the string '_hidden'"]),
        ("class A:\n    def _show(self): pass\nx._show()", []),
        ("x._replace(a=1)", []),
        ("x.parser.sys", ["the use of .sys"]),
        ("x.evaluate(owner=y)", ["the use of .evaluate"]),
        ("x.evaluate()", []),
        ("x.cls", []),
        ("import pytest\nx.cls", ["the use of .cls, which pytest may give,"]),
        ("def show(request): request.cls", ["the use of .cls, which pytest may give,"]),
        ("x.__class__.__name__, type(x)()", []),
        ("type(x) == y", ["a use of type"]),
        ("t = type", ["a use of type"]),
        ("import sys\nsys.exit(0)", []),
        ("if __name__ == '__main__': pass", []),
        ("type(x) is int, type(x) == type(y), print(type(x))", []),
        ("def f():\n    '''Uses __class__.'''", []),
    ],
)
def test_reflection(code, expected):
    assert _descriptions(code) == expected


needs_assignment_expressions = pytest.mark.skipif(
    sys.version_info < (3, 8), reason="new in Python 3.8"
)


@pytest.mark.parametrize(
    ("attribute", "is_accepted"),
    [
        ("price = 3", True),
        ("price = field(3)", False),
        pytest.param("(price := field(3))", False, marks=needs_assignment_expressions),
        pytest.param(
            "print(price := field(3))", False, marks=needs_assignment_expressions
        ),
        ("print(3)", True),
        ("@field\n    def price(self): pass", False),
    ],
)
def test_attribute_that_may_be_a_descriptor_of_another_package(attribute, is_accepted):
    """A descriptor gets the class that holds it."""
    text = (
        f"from fields import field\n\nclass Order:\n    {attribute}\n\n"
        "    def total(self):\n        return 3\n"
    )
    workspace = Workspace.from_texts("/project", {"_order.py": text})
    line = next(n for n, t in enumerate(text.splitlines(), 1) if "total" in t)

    result = rename(RenameRequest("_order.py", Position(line, 9), "sum"), workspace)

    assert isinstance(result, Success if is_accepted else Refused), result
