"""Remove Comment: deletes one whole comment, and proves that the program stays the same.

See docs/change-comment.md.
"""

from __future__ import annotations

from riktigrefactor.comment_edits import checked_result, selected_comment
from riktigrefactor.protocol import (
    RemoveCommentRequest,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import OverRange, RefactoringDescriptor
from riktigrefactor.whole_comments import WholeComment, lines_of
from riktigrefactor.workspace import EditSpan, SourceFile, Workspace


@experimental_refactoring
def remove_comment(request: RemoveCommentRequest, workspace: Workspace) -> Success:
    file, comment = selected_comment(request, workspace)
    if comment.is_after_code:
        start = len(file.text[: comment.start].rstrip(" \t\f"))
        end = file.line_text_end_offset(comment.last_line)
    else:
        start, end = _lines_to_delete(file, comment)
    return checked_result(workspace, file, comment, EditSpan(start, end, ""))


def _lines_to_delete(file: SourceFile, comment: WholeComment) -> tuple[int, int]:
    """The offsets of the comment's lines, and of the smaller group of blank lines beside them."""
    lines = lines_of(file.text)
    first, after = comment.first_line, comment.last_line + 1
    while first > 1 and not lines[first - 2].strip():
        first -= 1
    while after <= len(lines) and not lines[after - 1].strip():
        after += 1
    is_at_an_end = first == 1 or after > len(lines)
    blank_before = comment.first_line - first
    blank_after = after - comment.last_line - 1
    if not is_at_an_end:
        if blank_after >= blank_before:
            after = comment.last_line + 1
        else:
            first = comment.first_line
    end = len(file.text) if after > len(lines) else file.line_start_offset(after)
    return file.line_start_offset(first), end


DESCRIPTOR = RefactoringDescriptor(
    name="remove-comment",
    help="delete a comment, and prove that the program stays the same",
    location_kind=OverRange("the whole comment"),
    request_class=RemoveCommentRequest,
    run=remove_comment,
)
