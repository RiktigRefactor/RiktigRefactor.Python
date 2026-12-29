"""Strings that the program only compares other strings with, so that nothing is looked up by them."""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.workspace import SourceFile

_READING_ROLES = {OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ}


def is_only_compared(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    """The string, or the display that has it, is an operand of `in` or `==`, also by the name of a constant."""
    parent = context.parents.of(file, node)
    while isinstance(parent, (ast.Tuple, ast.List, ast.Set)) or (
        isinstance(parent, ast.Call)
        and origin_of_expression(context, file, parent.func)
        == Symbol(SymbolKind.BUILTIN, "", (), "frozenset")
    ):
        node, parent = parent, context.parents.of(file, parent)
    if isinstance(parent, ast.Compare):
        return True
    if not (
        isinstance(parent, ast.Assign)
        and len(parent.targets) == 1
        and isinstance(parent.targets[0], ast.Name)
    ):
        return False
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(
        parent.targets[0]
    )
    if len(occurrences) != 1 or occurrences[0].scope.kind is ScopeKind.CLASS:
        return False  # `self.NAMES` is not followed
    return all(
        isinstance(
            context.parents.of(context.file(read.file), read.node),
            ast.Compare,
        )
        for read in reads_of(context, occurrences[0].symbol)
    )


def reads_of(context: AnalyzedWorkspace, symbol: Symbol) -> Iterator[Occurrence]:
    for occurrence in context.bindings.occurrences_with_origin(symbol):
        if occurrence.role in _READING_ROLES:
            yield occurrence
