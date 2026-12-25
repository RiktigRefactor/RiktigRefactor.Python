"""Local variables whose value a condition tests: which variable a name is, and whether it can hold only plain values."""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import Location, RefusalError
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.workspace import SourceFile

VARIABLE_NOT_LOCAL = "variable-not-local"

_LITERAL_TYPES = (int, bool, str, type(None))
"""Types whose `==` with each other has no effect, cannot raise, and is an equivalence relation."""


def literal_value(node: ast.expr) -> tuple[bool, object]:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = node.operand
        if isinstance(operand, ast.Constant) and type(operand.value) is int:
            if isinstance(node.op, ast.USub):
                return True, -operand.value
            return True, operand.value
        return False, None
    if isinstance(node, ast.Constant) and type(node.value) in _LITERAL_TYPES:
        return True, node.value
    return False, None


def local_tested_by(
    context: AnalyzedWorkspace,
    file: SourceFile,
    name: ast.Name,
    location: Location | None,
) -> Symbol:
    """The local or parameter that the name reads, in the function that has it; refuses any other variable."""
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(name)
    if len(occurrences) != 1 or occurrences[0].alternatives:
        raise RefusalError(
            VARIABLE_NOT_LOCAL,
            "The name might be looked up in a class body.",
            location,
        )
    symbol = occurrences[0].symbol
    is_local = (
        symbol.kind is SymbolKind.BINDING
        and symbol.scope
        and symbol.scope[-1].kind is ScopeKind.FUNCTION
        and occurrences[0].scope.path == symbol.scope
    )
    if not is_local:
        raise RefusalError(
            VARIABLE_NOT_LOCAL,
            "The name is not a local variable or parameter of the function that contains the if statements; "
            "a call in a body could change a global, a class attribute, or a variable of an enclosing function.",
            location,
        )
    return symbol


def binding_of_another_value(
    context: AnalyzedWorkspace,
    occurrences: Iterable[Occurrence],
    is_expected: Callable[[ast.expr], bool],
) -> Location | None:
    """Where a variable is bound other than by `name = value` with an expected value; None when nowhere."""
    for occurrence in occurrences:
        if occurrence.role is OccurrenceRole.READ:
            continue
        file = context.file(occurrence.file)
        parent = context.parents.of(file, occurrence.node)
        is_expected_assignment = (
            occurrence.role is OccurrenceRole.WRITE
            and isinstance(parent, ast.Assign)
            and parent.targets == [occurrence.node]
            and is_expected(parent.value)
        )
        if not is_expected_assignment:
            return file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
    return None
