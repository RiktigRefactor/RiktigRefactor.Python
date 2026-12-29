"""What Change Comment and Remove Comment share: finding the comment, and proving that an edit changes nothing else."""

from __future__ import annotations

import tokenize

from riktigrefactor import syntax_trees
from riktigrefactor.comments_that_tools_read import (
    comments_that_python_reads,
    tool_that_reads,
)
from riktigrefactor.protocol import (
    ChangeCommentRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    RemoveCommentRequest,
    Success,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.whole_comments import (
    WholeComment,
    lines_of,
    tokens_and_comments,
    whole_comments,
)
from riktigrefactor.workspace import EditSpan, SourceFile, Workspace, apply_spans

TOOL_MAY_READ_COMMENT_WARNING = "tool-may-read-comment"


class CommentCodes:
    """The refusal codes of Change Comment and Remove Comment (see refusal-codes.md)."""

    NOT_ONE_WHOLE_COMMENT = "not-one-whole-comment"
    NEW_TEXT_NOT_ONE_COMMENT = "new-text-not-one-comment"
    COMMENT_UNCHANGED = "comment-unchanged"
    READ_BY_LANGUAGE = "comment-read-by-language"
    TEXT_IS_RECORDED = "comment-text-recorded"
    CODE_WOULD_CHANGE = "code-would-change"


def selected_comment(
    request: ChangeCommentRequest | RemoveCommentRequest, workspace: Workspace
) -> tuple[SourceFile, WholeComment]:
    """Raises `RefusalError` unless the range is one whole comment that may change."""
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    start = file.offset_of_position(request.start)
    end = file.offset_of_position(request.end)
    comment = comment_at(file, start)
    selected = file.text[start:end].strip()
    if comment is None:
        raise RefusalError(
            CommentCodes.NOT_ONE_WHOLE_COMMENT,
            "The range does not start with a comment.",
            file.location_of_offsets(start, end),
            "Select exactly one whole comment. A docstring is not a comment.",
        )
    text = file.text[comment.start : comment.end]
    if selected != text:
        raise RefusalError(
            CommentCodes.NOT_ONE_WHOLE_COMMENT,
            f"The range is not exactly one whole comment. The whole comment at its start is:\n{text}",
            file.location_of_offsets(comment.start, comment.end),
            "Select all of it and nothing else. To keep some of its lines, use change-comment with them in newText.",
        )
    if comment.text_is_recorded:
        raise RefusalError(
            CommentCodes.TEXT_IS_RECORDED,
            "The comment is in a t-string, or in an f-string with `=`, which can record the source text around the comment "
            "as a part of the value.",
            file.location_of_offsets(comment.start, comment.end),
        )
    return file, comment


def comment_at(file: SourceFile, offset: int) -> WholeComment | None:
    """The whole comment at the offset, or after the whitespace there."""
    text = file.text
    while offset < len(text) and text[offset].isspace():
        offset += 1
    for comment in _comments_of(file):
        if comment.start <= offset < comment.end:
            return comment
    return None


def _comments_of(file: SourceFile) -> tuple[WholeComment, ...]:
    try:
        return whole_comments(file.text)
    except (tokenize.TokenError, SyntaxError):
        raise RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE, f"{file.path} cannot be tokenized."
        ) from None


def checked_result(
    workspace: Workspace,
    file: SourceFile,
    comment: WholeComment,
    span: EditSpan,
    new_comment: str = "",
) -> Success:
    """Raises `RefusalError` unless the edit changes only the comment, and nothing that Python reads."""
    new_text = apply_spans(file.text, [span])
    location = file.location_of_offsets(comment.start, comment.end)
    if _read_by_python(file.text) != _read_by_python(new_text):
        raise RefusalError(
            CommentCodes.READ_BY_LANGUAGE,
            "Python, or what starts or compiles the program, reads the old or the new comment, or another one that the "
            "edit would move into or out of its place: a `#!` line, an encoding declaration, `# /// script`, or a "
            "directive such as `# cython:`.",
            location,
        )
    if not _is_same_code(workspace, file, new_text):
        raise RefusalError(
            CommentCodes.CODE_WOULD_CHANGE,
            "Python would read other code after the edit, for example because a backslash ends the line before the comment.",
            location,
        )
    edit = workspace.edit(file.path, span.start_offset, span.end_offset, span.new_text)
    old_comment = file.text[comment.start : comment.end]
    warnings = []
    for which, text in (("old", old_comment), ("new", new_comment)):
        first_line = lines_of(text)[0]  # one that a tool reads is a comment of its own
        tool = tool_that_reads(first_line)
        if tool is not None:
            message = f"The {which} comment is one that {tool} may read: {first_line}"
            warnings.append(
                RefactoringWarning(TOOL_MAY_READ_COMMENT_WARNING, message, location)
            )
    return Success(workspace.root_text, (edit,), tuple(warnings))


def _read_by_python(text: str) -> list[str]:
    return list(comments_that_python_reads(lines_of(text)).values())


def _is_same_code(workspace: Workspace, file: SourceFile, new_text: str) -> bool:
    try:
        if _tokens_of_code(file.text) != _tokens_of_code(new_text):
            return False
        new_file = workspace.with_texts({file.path: new_text}).file(file.path)
    except (tokenize.TokenError, SyntaxError):
        return False
    return syntax_trees.dump(file.tree) == syntax_trees.dump(new_file.tree)


def _tokens_of_code(text: str) -> list[tuple[int, str]]:
    """With line ends and indentation, but without comments and the line breaks that mean nothing."""
    end_of_line = (tokenize.NEWLINE, "")  # its text only says which line break it is
    tokens = [end_of_line]
    for token in tokens_and_comments(text):
        if token.type == tokenize.NEWLINE:
            # Before Python 3.12, there is one more after a comment that ends the file.
            if tokens[-1] != end_of_line:
                tokens.append(end_of_line)
        elif token.type not in (tokenize.COMMENT, tokenize.NL):
            tokens.append((token.type, token.string))
    return tokens
