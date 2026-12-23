"""Every kind of scope that CPython has is either known to run at once, or counts as a closure that can see a variable change."""

from __future__ import annotations

import symtable
import sys
import textwrap
from collections.abc import Iterator

import pytest

from riktigrefactor.extract_iife import runs_at_once
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.workspace import Workspace

SCOPES_RUNNING_LATER = {
    "function": "def later(): return variable",
    "async function": "async def later(): return variable",
    "lambda": "later = lambda: variable",
    "generator expression": "later = (variable for _ in [1])",
    "method": """
        class Later:
            def method(self): return variable
        """,
}
if sys.version_info >= (3, 12):
    SCOPES_RUNNING_LATER |= {
        "type alias": "type Later = variable",
        "type alias bound": "type Later[T: variable] = T",
        "function type parameter bound": "def later[T: variable](): pass",
        "class type parameter bound": "class Later[T: variable]: pass",
    }
if sys.version_info >= (3, 13):
    SCOPES_RUNNING_LATER |= {
        "type alias default": "type Later[T = variable] = T",
        "class type parameter default": "class Later[T = variable]: pass",
        "type variable tuple default": "class Later[*T = variable]: pass",
        "parameter specification default": "class Later[**T = variable]: pass",
    }
if sys.version_info >= (3, 14):
    SCOPES_RUNNING_LATER |= {
        "parameter annotation": "def later(parameter: variable): pass",
        "class annotation": """
            class Later:
                attribute: variable
            """,
    }
SCOPES_RUNNING_AT_ONCE = {
    "class body": """
        class Now:
            attribute = variable
        """,
    "list comprehension": "now = [variable for _ in [1]]",
    "set comprehension": "now = {variable for _ in [1]}",
    "dict comprehension": "now = {1: variable for _ in [1]}",
}


def _source(code: str) -> str:
    return (
        "def around(variable):\n"
        + textwrap.indent(textwrap.dedent(code).strip("\n"), "    ")
        + "\n"
    )


def _reads_at_once(code: str) -> list[bool]:
    """For each read of the variable, whether every scope between the function and the read runs at once."""
    bindings = analyze_workspace(Workspace.from_texts(".", {"main.py": _source(code)}))
    found = []
    for occurrence in bindings.occurrences_in_file("main.py"):
        if (
            occurrence.source_name == "variable"
            and occurrence.scope.path != occurrence.symbol.scope
        ):
            scopes = [occurrence.scope, *occurrence.scope.enclosing_scopes()]
            between = [
                scope
                for scope in scopes
                if len(scope.path) > len(occurrence.symbol.scope)
            ]
            found.append(all(runs_at_once(scope) for scope in between))
    return found


@pytest.mark.parametrize(
    "code", SCOPES_RUNNING_LATER.values(), ids=SCOPES_RUNNING_LATER.keys()
)
def test_code_that_runs_later_is_a_closure(code: str) -> None:
    assert _reads_at_once(code) == [False]


@pytest.mark.parametrize(
    "code", SCOPES_RUNNING_AT_ONCE.values(), ids=SCOPES_RUNNING_AT_ONCE.keys()
)
def test_code_that_runs_at_once_is_not_a_closure(code: str) -> None:
    assert _reads_at_once(code) == [True]


def _kinds_of_tables_that_read_the_variable(
    table: symtable.SymbolTable,
) -> Iterator[str]:
    if any(
        symbol.get_name() == "variable" and symbol.is_free()
        for symbol in table.get_symbols()
    ):
        yield str(getattr(table.get_type(), "value", table.get_type()))
    for child in table.get_children():
        yield from _kinds_of_tables_that_read_the_variable(child)


@pytest.mark.skipif(
    sys.version_info < (3, 14),
    reason="older versions have other kinds of symbol tables",
)
def test_the_programs_above_have_every_kind_of_symbol_table() -> None:
    kinds = {
        kind
        for code in [*SCOPES_RUNNING_LATER.values(), *SCOPES_RUNNING_AT_ONCE.values()]
        for kind in _kinds_of_tables_that_read_the_variable(
            symtable.symtable(_source(code), "main.py", "exec")
        )
    }
    assert kinds == {kind.value for kind in symtable.SymbolTableType} - {"module"}
