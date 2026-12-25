"""Collapse Else-If: an `else:` that holds only an `if` statement becomes an `elif`.

See docs/collapse-else-if.md. The syntax tree is the same before and after, so only the layout needs checks.
"""

from __future__ import annotations

import ast
import tokenize

from riktigrefactor import syntax_trees
from riktigrefactor.if_chains import is_elif
from riktigrefactor.if_headers import (
    comments_between,
    end_line_with_comments_below,
    header_of,
)
from riktigrefactor.protocol import (
    CollapseElseIfRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import (
    LayoutError,
    end_of_lines,
    reindented_lines,
    tokens_with_layout,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import is_trivia, newline_of
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class CollapseElseIfCodes:
    """The refusal codes of Collapse Else-If (see refusal-codes.md)."""

    NOT_AN_ELSE = "not-an-else-with-an-if"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"


@experimental_refactoring
def collapse_else_if(request: CollapseElseIfRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    outer, else_offset = _else_at(file, file.offset_of_position(request.position))
    if len(outer.orelse) != 1 or not isinstance(outer.orelse[0], ast.If):
        raise RefusalError(
            CollapseElseIfCodes.NOT_AN_ELSE,
            "The else holds something other than one if statement, which an elif has no place for.",
            file.location_of_offsets(else_offset, else_offset + len("else")),
        )
    try:
        new_text, end = _collapsed(file, outer, outer.orelse[0], else_offset)
    except LayoutError as error:
        raise RefusalError(
            CollapseElseIfCodes.LAYOUT_NOT_SUPPORTED,
            str(error),
            file.location_of_node(outer.orelse[0]),
        ) from None
    line = file.position_of_offset(else_offset).line
    edit = workspace.edit(file.path, file.line_start_offset(line), end, new_text)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    check_tree_is_the_same(file, new_workspace.file(file.path))
    return Success(workspace.root_text, (edit,))


def _else_at(file: SourceFile, offset: int) -> tuple[ast.If, int]:
    """The `if` statement whose `else` the offset is on, or that has the `if` at the offset as the first in its `else`;
    and where that `else` is.
    """
    for node in ast.walk(file.tree):
        if (
            isinstance(node, ast.If)
            and node.orelse
            and not is_elif(file, node.orelse[0], node)
        ):
            else_offset = offset_of_else(file, node)
            inner = node.orelse[0]
            inner_offset = file.start_offset(inner)
            if else_offset <= offset <= else_offset + len("else") or (
                isinstance(inner, ast.If)
                and inner_offset <= offset <= inner_offset + len("if")
            ):
                return node, else_offset
    raise RefusalError(
        CollapseElseIfCodes.NOT_AN_ELSE,
        "The cursor is not on the `else` of an if statement, or on the `if` that is the only statement in it.",
    )


def offset_of_else(file: SourceFile, statement: ast.If) -> int:
    start = file.end_offset(statement.body[-1])
    end = file.start_offset(statement.orelse[0])
    return next(
        offset
        for token in tokens_with_layout(file.text)
        if token.type == tokenize.NAME and token.string == "else"
        for offset in [file.line_start_offset(token.start[0]) + token.start[1]]
        if start <= offset < end
    )


def _collapsed(
    file: SourceFile, outer: ast.If, inner: ast.If, else_offset: int
) -> tuple[str, int]:
    """The new lines from that of the `else` on, and the offset where the lines that they replace end."""
    indentation = header_of(file, outer).indentation
    inner_header = header_of(file, inner)
    between = file.text[else_offset + len("else") : inner_header.keyword_offset]
    if not is_trivia(between.replace(":", "", 1)):
        raise LayoutError("A line continuation is between the else and the if.")
    first_line = file.position_of_offset(inner_header.keyword_offset).line
    end_line = end_line_with_comments_below(file, inner, inner_header.indentation)
    lines = reindented_lines(
        file, [inner], first_line, end_line, inner_header.indentation, indentation
    )
    comments = comments_between(file, else_offset, inner_header.keyword_offset)
    comment_lines = "".join(
        indentation + comment + newline_of(file.text) for comment in comments
    )
    new_text = f"{comment_lines}{indentation}el{lines[len(indentation) :]}"
    return new_text, end_of_lines(file, end_line)


def check_tree_is_the_same(old: SourceFile, new: SourceFile) -> None:
    if syntax_trees.dump(old.tree) != syntax_trees.dump(new.tree):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The new code does not have the same syntax tree as the original.",
        )


DESCRIPTOR = RefactoringDescriptor(
    name="collapse-else-if",
    help="turn `else:` that holds only an `if` into `elif`",
    location_kind=AtCursor(),
    request_class=CollapseElseIfRequest,
    run=collapse_else_if,
)
