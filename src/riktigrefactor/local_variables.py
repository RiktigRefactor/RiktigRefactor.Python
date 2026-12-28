"""What the refactorings of one assignment to a local variable of a function share."""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.protocol import Position, RefusalCodes, RefusalError, TextEdit
from riktigrefactor.semantics import (
    Occurrence,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
)
from riktigrefactor.workspace import SourceFile, Workspace

DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


@dataclass
class LocalVariableAtCursor:
    context: AnalyzedWorkspace
    file: SourceFile
    occurrence: Occurrence
    symbol: Symbol

    def all_occurrences(self) -> list[Occurrence]:
        """Including the class-body lookups that may fall back to this variable."""
        return [
            occurrence
            for occurrence in self.context.bindings.occurrences
            if occurrence.symbol == self.symbol
            or self.symbol in occurrence.alternatives
        ]


def local_variable_at(
    workspace: Workspace, path: str, position: Position, refusal_code: str
) -> LocalVariableAtCursor:
    file = workspace.file(path)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    at_cursor = context.bindings.occurrences_at_cursor(
        file.path, file.offset_of_position(position)
    )
    if not at_cursor:
        raise RefusalError(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    symbol = at_cursor[0].symbol
    if not (
        symbol.kind is SymbolKind.BINDING
        and symbol.scope
        and symbol.scope[-1].kind is ScopeKind.FUNCTION
    ):
        raise RefusalError(
            refusal_code, "The cursor is not on a local variable of a function."
        )
    for _, description, location in find_dynamic_access(context, [symbol]):
        raise RefusalError(
            DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may use the variable by its spelling.",
            location,
        )
    return LocalVariableAtCursor(context, file, at_cursor[0], symbol)


def is_in_generator_expression(
    node: ast.AST | None, parent_of: Callable[[ast.AST], ast.AST | None]
) -> bool:
    """Whether a name is in a generator expression, where `:=` binds the function's variable each time that the
    generator goes on: whatever has the generator can make it do so, long after the statement that creates it.
    """
    while node is not None and not isinstance(node, ast.stmt):
        if isinstance(node, ast.GeneratorExp):
            return True
        node = parent_of(node)
    return False


def assignment_to_only_this_name(
    variable: LocalVariableAtCursor, occurrence: Occurrence
) -> ast.Assign | None:
    """The statement `name = value` whose target is the occurrence."""
    parent = variable.context.parents.of(variable.file, occurrence.node)
    if (
        isinstance(parent, ast.Assign)
        and len(parent.targets) == 1
        and parent.targets[0] is occurrence.node
    ):
        return parent
    return None


def block_containing(
    variable: LocalVariableAtCursor, statement: ast.stmt
) -> list[ast.stmt]:
    parent = variable.context.parents.existing_parent_of(variable.file, statement)
    return next(
        value
        for _, value in ast.iter_fields(parent)
        if isinstance(value, list) and statement in value
    )


def edit_removing_statement(
    variable: LocalVariableAtCursor, statement: ast.stmt, refusal_code: str
) -> TextEdit:
    """Removes the statement's lines, leaving `pass` when its block would be empty."""
    file = variable.file
    if not statement_fills_its_lines(file, statement):
        raise RefusalError(
            refusal_code, "The assignment shares its line with something else."
        )
    block = block_containing(variable, statement)
    parent = variable.context.parents.of(file, statement)
    is_first_of_function = (
        isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
        and parent.body[0] is statement
    )
    if is_first_of_function and len(block) > 1:
        following = block[1]
        if isinstance(following, ast.Expr) and isinstance(
            following.value, ast.Constant
        ):
            if isinstance(following.value.value, str):
                raise RefusalError(
                    refusal_code,
                    "Without the assignment, the string after it would be a docstring.",
                )
    start, end = lines_of_statement(file, statement)
    replacement = ""
    if len(block) == 1:
        replacement = (
            file.text[start : statement_start(file, statement)]
            + "pass"
            + newline_of(file.text)
        )
    return variable.context.workspace.edit(file.path, start, end, replacement)
