"""Join Nested Ifs: `if a:` whose body is only `if b:` becomes `if a and b:`.

See docs/join-nested-ifs.md.
"""

from __future__ import annotations

import ast

from riktigrefactor.if_headers import (
    HeaderLayoutError,
    IfHeader,
    and_operands,
    as_and_operand,
    colon_line,
    comment_between,
    header_of,
    if_keyword_at,
    reindented_lines,
    verify_if_replaced,
)
from riktigrefactor.protocol import (
    JoinNestedIfsRequest,
    RefusalError,
    Result,
    Success,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class JoinNestedIfsCodes:
    """The refusal codes of Join Nested Ifs (see refusal-codes.md)."""

    NOT_NESTED_IFS = "not-nested-ifs"
    IF_HAS_ELSE = "if-has-else"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"
    COMMENT_WOULD_BE_LOST = "comment-would-be-lost"


@returning_refusals
def join_nested_ifs(request: JoinNestedIfsRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    outer = if_keyword_at(file, file.offset_of_position(request.position))
    if outer is None or len(outer.body) != 1 or not isinstance(outer.body[0], ast.If):
        raise RefusalError(
            JoinNestedIfsCodes.NOT_NESTED_IFS,
            "The cursor is not on the `if` or `elif` of an if statement whose body is only another if statement.",
        )
    inner = outer.body[0]
    for statement in (outer, inner):
        if statement.orelse:
            raise RefusalError(
                JoinNestedIfsCodes.IF_HAS_ELSE,
                "An if statement has an `else` or `elif`, which would belong to the joined if.",
                file.location_of_node(statement),
            )
    try:
        outer_header = header_of(file, outer)
        inner_header = header_of(file, inner)
        new_text, end_offset = _joined(file, outer_header, inner_header)
    except HeaderLayoutError as error:
        raise RefusalError(
            JoinNestedIfsCodes.LAYOUT_NOT_SUPPORTED,
            str(error),
            file.location_of_node(outer),
        ) from None
    edit = workspace.edit(file.path, outer_header.keyword_offset, end_offset, new_text)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    joined_test = ast.BoolOp(
        op=ast.And(), values=[*and_operands(outer.test), *and_operands(inner.test)]
    )
    verify_if_replaced(
        file,
        new_workspace.file(file.path),
        outer,
        ast.If(test=joined_test, body=inner.body, orelse=[]),
    )
    return Success(workspace.root_text, (edit,))


def _joined(
    file: SourceFile, outer_header: IfHeader, inner_header: IfHeader
) -> tuple[str, int]:
    """The new text from the outer keyword to `end_offset`, and that offset."""
    outer, inner = outer_header.statement, inner_header.statement
    if comment_between(file, outer_header.keyword_offset, inner_header.colon_offset):
        raise RefusalError(
            JoinNestedIfsCodes.COMMENT_WOULD_BE_LOST,
            "A comment is in or between the two headers, where joining them would lose it.",
            file.location_of_node(outer),
        )
    if file.text[outer_header.end_offset : inner_header.keyword_offset].strip():
        raise HeaderLayoutError("A line continuation is between the two headers.")
    first = as_and_operand(_source_of(file, outer.test), outer.test)
    second = as_and_operand(_source_of(file, inner.test), inner.test)
    new_header = f"{outer_header.keyword} {first} and {second}:"
    inner_header_line = colon_line(file, inner_header)
    end_line = inner.end_lineno + 1
    end_offset = (
        len(file.text)
        if end_line > file.line_count
        else file.line_start_offset(end_line)
    )
    if inner.body[0].lineno == inner_header_line:
        return new_header + file.text[inner_header.end_offset : end_offset], end_offset
    rest_of_header_line = file.text[
        inner_header.end_offset : file.line_start_offset(inner_header_line + 1)
    ]
    body = reindented_lines(
        file,
        inner_header_line + 1,
        end_line,
        inner_header.indentation,
        outer_header.indentation,
    )
    return new_header + rest_of_header_line + body, end_offset


def _source_of(file: SourceFile, expression: ast.expr) -> str:
    return file.text[file.start_offset(expression) : file.end_offset(expression)]


DESCRIPTOR = RefactoringDescriptor(
    name="join-nested-ifs",
    help="join `if a:` whose body is only `if b:` into `if a and b:`",
    location_kind=AtCursor(),
    request_class=JoinNestedIfsRequest,
    run=join_nested_ifs,
)
