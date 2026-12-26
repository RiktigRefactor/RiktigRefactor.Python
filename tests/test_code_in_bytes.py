"""Bytes that a Python runs as code name what they use, just as a string does."""

import textwrap

import pytest

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_in_strings import (
    find_code_in_strings_naming,
    find_strings_naming_globals,
)
from riktigrefactor.semantics import Symbol, SymbolKind, analyze_workspace
from riktigrefactor.workspace import Workspace

_NAMING_PRICE = {
    "input": 'subprocess.run([sys.executable], input=b"from main import price")',
    "communicate": 'process.communicate(b"from main import price")',
    "stdin": 'process.stdin.write(b"import main; main.price()")',
    "option": 'subprocess.run([sys.executable, "-c", b"from main import price"])',
    "option in bytes": 'subprocess.run([python, b"-c", b"from main import price"])',
    "exec": 'exec(b"price()")',
    "variable": 'code = b"from main import price"\nsubprocess.run([python], input=code)',
}


@pytest.mark.parametrize("prefix", ["b", ""], ids=["bytes", "string"])
@pytest.mark.parametrize("use", _NAMING_PRICE.values(), ids=_NAMING_PRICE)
def test_code_that_names_a_global(use, prefix):
    assert _strings_naming_price(use.replace('b"', f'{prefix}"'))


def test_bytes_that_name_nothing():
    assert not _strings_naming_price('file.write(b"the price")')


def test_name_outside_ascii():
    context = _analyzed('exec("größe()".encode()); exec(b"gr\\xc3\\xb6\\xc3\\x9fe()")')

    assert len(list(find_code_in_strings_naming(context, {"größe"}))) == 2


def _strings_naming_price(use):
    price = Symbol(SymbolKind.BINDING, "main", (), "price")
    return list(find_strings_naming_globals(_analyzed(use), [price]))


def _analyzed(use):
    program = textwrap.dedent("""\
        import subprocess
        import sys

        def price():
            return 1

        """)
    workspace = Workspace.from_texts("/project", {"main.py": program + use + "\n"})
    return AnalyzedWorkspace(workspace, analyze_workspace(workspace))
