"""A docstring or comment that mentions a function or attribute does not make the tool expect its use."""

import textwrap

import pytest
from semantics_helpers import analyze_files

from riktigrefactor.agreed_marker import may_be_a_script
from riktigrefactor.protocol import Position, RenameRequest, Success
from riktigrefactor.rename import rename
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.workspace import Workspace


def rename_succeeds(program, position, new_name, **options):
    workspace = Workspace.from_texts("/project", {"main.py": textwrap.dedent(program)})
    request = RenameRequest("main.py", position, new_name, **options)
    return isinstance(rename(request, workspace), Success)


@pytest.mark.parametrize(
    ("other_code", "is_renamed"),
    [
        ("# not with testMethodPrefix", True),
        ("loader.testMethodPrefix = 'check'", False),
    ],
)
def test_the_prefix_by_which_unittest_finds_methods(other_code, is_renamed):
    program = f"""\
        import unittest


        class OrderTest(unittest.TestCase):
            def helper(self):
                return 1

            def test_helper(self):
                assert self.helper() == 1


        {other_code}
        """
    assert rename_succeeds(program, Position(5, 9), "assistant") == is_renamed


@pytest.mark.parametrize(
    ("other_code", "may_be_the_submodule"),
    [
        ('"""Does not use importlib."""', False),
        ("import importlib", True),
    ],
)
def test_loading_a_submodule_by_its_name(other_code, may_be_the_submodule):
    bindings = analyze_files(
        {
            "shop/__init__.py": "rates = 1\n",
            "shop/rates.py": "",
            "main.py": f"{other_code}\nimport shop\n",
        }
    )
    rates = Symbol(
        SymbolKind.BINDING, bindings.modules["shop"].file.module_key, (), "rates"
    )
    possible = bindings.meanings.of_symbol(rates).possible
    assert (
        "shop.rates" in {symbol.module for symbol in possible}
    ) == may_be_the_submodule


@pytest.mark.parametrize(
    ("other_code", "is_a_script"),
    [
        ("# not with __package__", False),
        ("__package__ = 'shop'", True),
    ],
)
def test_a_module_with_a_relative_import_that_sets_its_package(other_code, is_a_script):
    workspace = Workspace.from_texts(
        "/project",
        {
            "shop/__init__.py": "",
            "shop/prices.py": "",
            "shop/report.py": f"{other_code}\nfrom . import prices\n",
        },
    )
    report = workspace.file("shop/report.py")
    assert may_be_a_script(workspace, report) == is_a_script
