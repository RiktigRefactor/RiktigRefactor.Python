"""The Python that a workspace is checked against, and what only that Python can say about the workspace's code.

Every question about a version of Python that is about the checked code, not about the Python that runs the tool, belongs
here. Questions and answers are plain data, so that another process, run by that Python, can answer them later. For now
the running Python answers.
"""

from __future__ import annotations

import symtable
import sys
import types
import warnings
from collections.abc import Iterator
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
class CompiledCode:
    """The code object of a module, function, class, or other scope."""

    name: str
    first_line: int
    """Of a definition, that of its first decorator."""
    cells: frozenset[str]
    """The variables that inner scopes use, which include `__class__` for a class whose methods use `super()`."""
    generator_and_coroutine_flags: int
    """Tell a plain function, a generator, a coroutine, and an asynchronous generator apart."""


@dataclass(frozen=True)
class Target:
    version: tuple[int, int]

    @property
    def evaluates_annotations_lazily(self) -> bool:
        """Only when something reads them, also without `from __future__ import annotations`."""
        return self.version >= (3, 14)

    @property
    def may_test_operands_again(self) -> bool:
        """`if a and b:` and `if a or b:` may make a value of the condition and test it, instead of jumping on each operand."""
        return self.version < (3, 7)

    @property
    def has_annotated_variables(self) -> bool:
        return self.version >= (3, 6)

    @property
    def needs_parentheses_around_annotated_values(self) -> bool:
        """`x: tuple = (1, 2)` compiles, and `x: tuple = 1, 2` does not; the same holds for `yield`."""
        return self.version < (3, 8)

    def check_compiles(self, path: str, text: str) -> None:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        _compiled(path, text)

    def compiled_codes(self, path: str, text: str) -> tuple[CompiledCode, ...]:
        """The code of the module and of every scope in it; raises `DoesNotCompileError`, or `RecursionError`."""
        return tuple(
            CompiledCode(
                code.co_name,
                code.co_firstlineno,
                frozenset(code.co_cellvars),
                code.co_flags & _GENERATOR_AND_COROUTINE_FLAGS,
            )
            for code in _code_objects(_compiled(path, text))
        )

    def module_scope(self, path: str, text: str) -> CompiledScope:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        try:
            table = symtable.symtable(text, path, "exec")
        except (SyntaxError, ValueError) as error:
            raise _does_not_compile(error) from error
        return _scope_of(table)


RUNNING_PYTHON = Target(RUNNING_VERSION)

_GENERATOR_AND_COROUTINE_FLAGS = 0x20 | 0x80 | 0x100 | 0x200
"""CO_GENERATOR, CO_COROUTINE, CO_ITERABLE_COROUTINE, and CO_ASYNC_GENERATOR (see the `inspect` module)."""


def _compiled(path: str, text: str) -> types.CodeType:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return compile(text, path, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as error:
        raise _does_not_compile(error) from error


def _code_objects(code: types.CodeType) -> Iterator[types.CodeType]:
    yield code
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            yield from _code_objects(constant)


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
