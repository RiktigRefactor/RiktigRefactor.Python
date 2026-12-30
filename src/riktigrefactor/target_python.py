"""The Python that a workspace is checked against, and what only that Python can say about the workspace's code.

Every question about a version of Python that is about the checked code, not about the Python that runs the tool, belongs
here. Questions and answers are plain data, so that another process, run by that Python, can answer them later. For now
the running Python answers.
"""

from __future__ import annotations

import symtable
import sys
import warnings
from dataclasses import dataclass

from riktigrefactor.python_version import RUNNING_VERSION


class DoesNotCompileError(Exception):
    """The attributes are those of `SyntaxError`."""

    def __init__(self, message: str, lineno: int | None, offset: int | None) -> None:
        super().__init__(message)
        self.lineno = lineno
        self.offset = offset


@dataclass(frozen=True)
class CompiledScope:
    """What the compiler decided for a scope, as `symtable` says."""

    kind: str
    """Such as "module", "function", or "class"."""
    name: str
    line: int
    parameters: tuple[str, ...]
    """Of a function or lambda, in order; those of a comprehension too, such as `.0`."""
    names: dict[str, str]
    """How each name is looked up: "free", "declared global", "local", or "implicit global"."""
    children: tuple[CompiledScope, ...]


@dataclass(frozen=True)
class Target:
    version: tuple[int, int]

    def check_compiles(self, path: str, text: str) -> None:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(text, path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as error:
            raise _does_not_compile(error) from error

    def module_scope(self, path: str, text: str) -> CompiledScope:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        try:
            table = symtable.symtable(text, path, "exec")
        except (SyntaxError, ValueError) as error:
            raise _does_not_compile(error) from error
        return _scope_of(table)


RUNNING_PYTHON = Target(RUNNING_VERSION)


def _does_not_compile(error: SyntaxError | ValueError) -> DoesNotCompileError:
    return DoesNotCompileError(
        str(error), getattr(error, "lineno", None), getattr(error, "offset", None)
    )


def _scope_of(table: symtable.SymbolTable) -> CompiledScope:
    return CompiledScope(
        str(table.get_type()),
        table.get_name(),
        table.get_lineno(),
        _parameters_of(table) if isinstance(table, symtable.Function) else (),
        {name: _how_it_is_looked_up(table, name) for name in table.get_identifiers()},
        tuple(_scope_of(child) for child in table.get_children()),
    )


def _parameters_of(function: symtable.Function) -> tuple[str, ...]:
    if sys.version_info < (3, 6):  # get_parameters has another order
        return tuple(
            name for name in function._table.varnames[: len(function.get_parameters())]
        )
    return tuple(function.get_parameters())


def _how_it_is_looked_up(table: symtable.SymbolTable, name: str) -> str:
    """`is_global` is avoided, as it takes every function named "top" for the module."""
    symbol = table.lookup(name)
    if symbol.is_free():
        return "free"
    if symbol.is_declared_global():
        return "declared global"
    if symbol.is_local():
        return "local"
    return "implicit global"
