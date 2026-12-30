"""Join Nested Ifs: `if a:` whose body is only `if b:` becomes `if a and b:`.

See docs/join-nested-ifs.md.
"""

from __future__ import annotations

import ast

from riktigrefactor.if_headers import (
    IfHeader,
    and_operands,
    as_and_operand,
    colon_line,
    comments_between,
    end_line_of_body,
    header_of,
    if_keyword_at,
    reindented_body,
    verify_if_replaced,
)
from riktigrefactor.protocol import (
    JoinNestedIfsRequest,
    RefusalError,
    Result,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import LayoutError, end_of_lines
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import is_trivia, last_line_of, newline_of
from riktigrefactor.truth_tests import nesting_would_change_truth_tests
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class JoinNestedIfsCodes:
    """The refusal codes of Join Nested Ifs (see refusal-codes.md)."""

    NOT_NESTED_IFS = "not-nested-ifs"
    IF_HAS_ELSE = "if-has-else"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"


@experimental_refactoring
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
    except LayoutError as error:
        raise RefusalError(
            JoinNestedIfsCodes.LAYOUT_NOT_SUPPORTED,
            str(error),
            file.location_of_node(outer),
        ) from None
    edit = workspace.edit(file.path, outer_header.keyword_offset, end_offset, new_text)
    if nesting_would_change_truth_tests(
        workspace.target, [*and_operands(outer.test), *and_operands(inner.test)]
    ):
        raise RefusalError(
            JoinNestedIfsCodes.TRUTH_TEST_COUNT_CHANGES,
            "Python before 3.7 may test an operand for truth a different number of times.",
            file.location_of_node(outer),
        )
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
    if not is_trivia(file.text[outer_header.end_offset : inner_header.keyword_offset]):
        raise LayoutError("A line continuation is between the two headers.")
    first = as_and_operand(_source_of(file, outer.test), outer.test)
    second = as_and_operand(_source_of(file, inner.test), inner.test)
    condition = f"{first} and {second}"
    before = comments_between(
        file, outer_header.keyword_offset, file.start_offset(outer.test)
    )
    after = comments_between(
        file, file.end_offset(inner.test), inner_header.colon_offset
    )
    if before or after:
        newline = newline_of(file.text) + outer_header.indentation
        above = "".join(f"  {comment}{newline}    " for comment in before)
        below = f"{newline}    ".join(f"  {comment}" for comment in after)
        condition = f"({above}{condition}{below}{newline if after else ''})"
    new_header = f"{outer_header.keyword} {condition}:"
    inner_header_line = colon_line(file, inner_header)
    if inner.body[0].lineno == inner_header_line:
        end_line = last_line_of(inner) + 1
        end_offset = end_of_lines(file, end_line)
        rest = file.text[inner_header.end_offset : end_offset]
    else:
        end_line = end_line_of_body(file, inner_header)
        body, end_offset = reindented_body(
            file, inner_header, inner_header.indentation, outer_header.indentation
        )
        body_start = file.line_start_offset(inner_header_line + 1)
        rest = file.text[inner_header.end_offset : body_start] + body
    return new_header + rest, end_offset


def _source_of(file: SourceFile, expression: ast.expr) -> str:
    return file.text[file.start_offset(expression) : file.end_offset(expression)]


DESCRIPTOR = RefactoringDescriptor(
    name="join-nested-ifs",
    help="join `if a:` whose body is only `if b:` into `if a and b:`",
    location_kind=AtCursor(),
    request_class=JoinNestedIfsRequest,
    run=join_nested_ifs,
)
