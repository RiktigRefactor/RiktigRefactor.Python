"""Change Comment: replaces one whole comment with another one, and proves that the program stays the same.

See docs/change-comment.md.
"""

from __future__ import annotations

import argparse
import re
import sys
import textwrap
import tokenize

from riktigrefactor.comment_edits import CommentCodes, checked_result, selected_comment
from riktigrefactor.protocol import (
    NEW_TEXT_OPTION,
    ChangeCommentRequest,
    Location,
    RefusalError,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    UsageError,
    required_name,
)
from riktigrefactor.source_statements import newline_of
from riktigrefactor.whole_comments import WholeComment, lines_of, whole_comments
from riktigrefactor.workspace import EditSpan, SourceFile, Workspace, apply_spans

_NEITHER_TAB_NOR_SPACE = re.compile(r"[^\t ]")


@experimental_refactoring
def change_comment(request: ChangeCommentRequest, workspace: Workspace) -> Success:
    file, comment = selected_comment(request, workspace)
    new_comment = _laid_out(request.new_text, file, comment)
    if lines_of(new_comment) == lines_of(file.text[comment.start : comment.end]):
        raise RefusalError(
            CommentCodes.COMMENT_UNCHANGED,
            "The comment already has that text.",
            file.location_of_offsets(comment.start, comment.end),
        )
    end = file.line_text_end_offset(comment.last_line)
    span = EditSpan(comment.start, end, new_comment)
    result = checked_result(workspace, file, comment, span, new_comment)
    _check_is_one_comment(file, span)
    return result


def _laid_out(new_text: str, file: SourceFile, comment: WholeComment) -> str:
    """Further lines start in the column of the comment."""
    first, *further = lines_of(new_text.strip())
    if further:
        further = textwrap.dedent("\n".join(further)).split("\n")
    lines = [first, *further]
    if lines == [""]:
        raise _new_text_refused(
            "It is empty.", "To delete the comment: remove-comment."
        )
    for line in lines:
        if not line.lstrip().startswith("#"):
            raise _new_text_refused(f"This line is not a comment: {line!r}.")
    if "\0" in new_text or re.search("[\ud800-\udfff]", new_text):
        raise _new_text_refused("It has a character that no source file can have.")
    line_start = file.line_start_offset(comment.first_line)
    before = _NEITHER_TAB_NOR_SPACE.sub(" ", file.text[line_start : comment.start])
    return (newline_of(file.text) + before).join(lines)


def _check_is_one_comment(file: SourceFile, span: EditSpan) -> None:
    try:
        comments = whole_comments(apply_spans(file.text, [span]))
    except (tokenize.TokenError, SyntaxError):
        comments = ()
    end = span.start_offset + len(span.new_text)
    if not any(
        (comment.start, comment.end) == (span.start_offset, end) for comment in comments
    ):
        raise _new_text_refused(
            "In the file, it would be more than one comment, or form one with a comment beside it. A comment that a tool "
            "reads, such as `# noqa`, is one of its own.",
        )


def _new_text_refused(why: str, suggestion: str | None = None) -> RefusalError:
    return RefusalError(
        CommentCodes.NEW_TEXT_NOT_ONE_COMMENT,
        f"newText is not one whole comment. {why}",
        suggestion=suggestion
        or "Start each line with `#`, all in the same column, without blank lines between them.",
    )


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--new-text",
        required=True,
        metavar="TEXT",
        help="the new comment with its `#`, on one line or several; `-` reads it from stdin",
    )


def _new_text_from(arguments: argparse.Namespace) -> str:
    text: str = arguments.new_text
    if text != "-":
        return text
    try:
        return sys.stdin.buffer.read().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise UsageError(f"The new text on stdin is not UTF-8: {error}.") from error


def _request(location: Location, new_text: str) -> ChangeCommentRequest:
    return ChangeCommentRequest(
        location.file,
        location.start,
        location.end,
        new_text,
        location.selection_pattern,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="change-comment",
    help="replace a comment with another one, and prove that the program stays the same",
    location_kind=OverRange("the whole comment"),
    request_class=ChangeCommentRequest,
    run=change_comment,
    request_from_options=lambda location, options: _request(
        location, required_name(options, NEW_TEXT_OPTION)
    ),
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: _request(
        location, _new_text_from(arguments)
    ),
)
