"""Split And-Condition: `if a and b:` without `else` becomes `if a:` with `if b:` inside it.

See docs/split-and-condition.md.
"""

from __future__ import annotations

import ast

from riktigrefactor.if_headers import (
    HeaderLayoutError,
    IfHeader,
    as_condition,
    colon_line,
    comment_between,
    header_of,
    if_keyword_at,
    offset_of_and_between,
    reindented_lines,
    trimmed,
    verify_if_replaced,
)
from riktigrefactor.protocol import (
    RefusalError,
    Result,
    SplitAndConditionRequest,
    Success,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import newline_of
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class SplitAndConditionCodes:
    """The refusal codes of Split And-Condition (see refusal-codes.md)."""

    NOT_AN_AND_CONDITION = "not-an-and-condition"
    IF_HAS_ELSE = "if-has-else"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"
    COMMENT_WOULD_BE_LOST = "comment-would-be-lost"


@returning_refusals
def split_and_condition(
    request: SplitAndConditionRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    statement = if_keyword_at(file, file.offset_of_position(request.position))
    if statement is None or not (
        isinstance(statement.test, ast.BoolOp)
        and isinstance(statement.test.op, ast.And)
    ):
        raise RefusalError(
            SplitAndConditionCodes.NOT_AN_AND_CONDITION,
            "The cursor is not on the `if` or `elif` of an if statement whose condition is an `and`.",
        )
    if statement.orelse:
        raise RefusalError(
            SplitAndConditionCodes.IF_HAS_ELSE,
            "The if statement has an `else` or `elif`, which both ifs would need.",
            file.location_of_node(statement),
        )
    try:
        header = header_of(file, statement)
        new_text, end_offset = _split(file, header)
    except HeaderLayoutError as error:
        raise RefusalError(
            SplitAndConditionCodes.LAYOUT_NOT_SUPPORTED,
            str(error),
            file.location_of_node(statement),
        ) from None
    edit = workspace.edit(file.path, header.keyword_offset, end_offset, new_text)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    first, *rest = statement.test.values
    inner_test = rest[0] if len(rest) == 1 else ast.BoolOp(op=ast.And(), values=rest)
    inner = ast.If(test=inner_test, body=statement.body, orelse=[])
    verify_if_replaced(
        file,
        new_workspace.file(file.path),
        statement,
        ast.If(test=first, body=[inner], orelse=[]),
    )
    return Success(workspace.root_text, (edit,))


def _split(file: SourceFile, header: IfHeader) -> tuple[str, int]:
    """The new text from the keyword to `end_offset`, and that offset."""
    statement = header.statement
    if comment_between(file, header.keyword_offset, header.colon_offset):
        raise RefusalError(
            SplitAndConditionCodes.COMMENT_WOULD_BE_LOST,
            "The condition has a comment, which splitting it would lose.",
            file.location_of_node(statement),
        )
    test = statement.test
    first, second = test.values[0], test.values[1]
    and_offset = offset_of_and_between(
        file, file.end_offset(first), file.start_offset(second)
    )
    first_condition = as_condition(
        trimmed(file.text[file.start_offset(test) : and_offset])
    )
    rest_condition = as_condition(
        trimmed(file.text[and_offset + len("and") : file.end_offset(test)])
    )
    newline = newline_of(file.text)
    header_line = colon_line(file, header)
    body_starts_on_header_line = statement.body[0].lineno == header_line
    if body_starts_on_header_line:
        step = "\t" if "\t" in header.indentation else "    "
    else:
        step = _indentation_step(file, header)
    new_headers = f"{header.keyword} {first_condition}:{newline}{header.indentation}{step}if {rest_condition}:"
    if body_starts_on_header_line:
        return new_headers, header.end_offset
    rest_of_header_line = file.text[
        header.end_offset : file.line_start_offset(header_line + 1)
    ]
    body = reindented_lines(file, header_line + 1, statement.end_lineno + 1, "", step)
    end_line = statement.end_lineno + 1
    end_offset = (
        len(file.text)
        if end_line > file.line_count
        else file.line_start_offset(end_line)
    )
    return new_headers + rest_of_header_line + body, end_offset


def _indentation_step(file: SourceFile, header: IfHeader) -> str:
    """What the body's indentation adds to the header's."""
    first = header.statement.body[0]
    body_indentation = file.text[
        file.line_start_offset(first.lineno) : file.start_offset(first)
    ]
    if body_indentation.strip(" \t") or not body_indentation.startswith(
        header.indentation
    ):
        raise HeaderLayoutError("The body's indentation does not extend the header's.")
    step = body_indentation[len(header.indentation) :]
    if not step:
        raise HeaderLayoutError("The body's indentation does not extend the header's.")
    return step


DESCRIPTOR = RefactoringDescriptor(
    name="split-and-condition",
    help="split `if a and b:` into `if a:` with `if b:` inside it",
    location_kind=AtCursor(),
    request_class=SplitAndConditionRequest,
    run=split_and_condition,
)
