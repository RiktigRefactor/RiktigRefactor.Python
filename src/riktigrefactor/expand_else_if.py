"""Expand Else-If: an `elif` becomes an `else:` that holds an `if` statement.

See docs/expand-else-if.md. The syntax tree is the same before and after, so only the layout needs checks.
"""

from __future__ import annotations

import ast

from riktigrefactor.collapse_else_if import check_tree_is_the_same
from riktigrefactor.if_chains import is_elif
from riktigrefactor.if_headers import (
    colon_line,
    end_line_with_comments_below,
    header_of,
    if_keyword_at,
    indentation_step,
)
from riktigrefactor.protocol import (
    ExpandElseIfRequest,
    RefusalError,
    Result,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import LayoutError, end_of_lines, reindented_lines
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import newline_of, parent_map
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace

_DEFAULT_STEP = "    "


class ExpandElseIfCodes:
    """The refusal codes of Expand Else-If (see refusal-codes.md)."""

    NOT_AN_ELIF = "not-an-elif"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"


@experimental_refactoring
def expand_else_if(request: ExpandElseIfRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    clause = if_keyword_at(file, file.offset_of_position(request.position))
    parent = parent_map(file.tree).get(id(clause))
    if (
        clause is None
        or not isinstance(parent, ast.If)
        or not is_elif(file, clause, parent)
    ):
        raise RefusalError(
            ExpandElseIfCodes.NOT_AN_ELIF, "The cursor is not on an `elif`."
        )
    try:
        new_text, end = _expanded(file, parent, clause)
    except LayoutError as error:
        raise RefusalError(
            ExpandElseIfCodes.LAYOUT_NOT_SUPPORTED,
            str(error),
            file.location_of_node(clause),
        ) from None
    start = file.line_start_offset(clause.lineno)
    edit = workspace.edit(file.path, start, end, new_text)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    check_tree_is_the_same(file, new_workspace.file(file.path))
    return Success(workspace.root_text, (edit,))


def _expanded(file: SourceFile, parent: ast.If, clause: ast.If) -> tuple[str, int]:
    """The new lines from that of the `elif` on, and the offset where the lines that they replace end."""
    indentation = header_of(file, clause).indentation
    inner = indentation + _step(file, parent, clause)
    end_line = end_line_with_comments_below(file, clause, inner)
    lines = reindented_lines(
        file, [clause], clause.lineno, end_line, indentation, inner
    )
    rest = lines[len(inner) + len("el") :]
    new_text = f"{indentation}else:{newline_of(file.text)}{inner}{rest}"
    return new_text, end_of_lines(file, end_line)


def _step(file: SourceFile, parent: ast.If, clause: ast.If) -> str:
    """What the body of the clause, or of the one before it, is indented more than its header."""
    for statement in (clause, parent):
        header = header_of(file, statement)
        if statement.body[0].lineno != colon_line(file, header):
            return indentation_step(file, header)
    return _DEFAULT_STEP


DESCRIPTOR = RefactoringDescriptor(
    name="expand-else-if",
    help="turn `elif` into `else:` that holds an `if`",
    location_kind=AtCursor(),
    request_class=ExpandElseIfRequest,
    run=expand_else_if,
)
