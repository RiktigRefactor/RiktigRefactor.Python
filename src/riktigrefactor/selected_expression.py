"""The expression that a range selects."""

from __future__ import annotations

import ast
from dataclasses import dataclass

from riktigrefactor.protocol import Position, RefusalCodes, RefusalError
from riktigrefactor.source_statements import is_fully_parenthesized, parent_map
from riktigrefactor.workspace import SourceFile, Workspace


@dataclass
class SelectedExpression:
    file: SourceFile
    parents: dict[int, ast.AST]
    start: int
    """Start offset of the expression; parentheses that the selection includes around it are not part of it."""
    end: int
    expression: ast.expr


def selected_expression(
    path: str, start_position: Position, end_position: Position, workspace: Workspace
) -> SelectedExpression:
    """The one expression that the range holds, maybe with parentheses and whitespace around it; refuses otherwise."""
    file = workspace.file(path)
    text = file.text
    start = file.offset_of_position(start_position)
    end = file.offset_of_position(end_position)
    if start > end:
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION, "The selection ends before it starts."
        )
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        raise RefusalError(RefusalCodes.INVALID_SELECTION, "The selection is empty.")
    expression_by_span: dict[tuple[int, int], ast.expr] = {}
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr):
            expression_by_span.setdefault(
                (file.start_offset(node), file.end_offset(node)), node
            )
    inner_start, inner_end = start, end
    while inner_start < inner_end:
        expression = expression_by_span.get((inner_start, inner_end))
        if expression is not None:
            if not (inner_start == start or is_fully_parenthesized(text[start:end])):
                break
            return SelectedExpression(
                file, parent_map(file.tree), inner_start, inner_end, expression
            )
        if not (text[inner_start] == "(" and text[inner_end - 1] == ")"):
            break
        inner_start += 1
        inner_end -= 1
        while inner_start < inner_end and text[inner_start].isspace():
            inner_start += 1
        while inner_end > inner_start and text[inner_end - 1].isspace():
            inner_end -= 1
    raise RefusalError(
        RefusalCodes.INVALID_SELECTION,
        "The selection must be exactly one expression.",
        file.location_of_offsets(start, end),
    )
