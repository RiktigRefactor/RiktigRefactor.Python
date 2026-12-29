"""The warning `comment-lost`, for each comment that a refactoring drops: losing one is never a reason to refuse."""

from __future__ import annotations

import io
import tokenize
from collections import Counter
from collections.abc import Iterator, Sequence

from riktigrefactor.protocol import (
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    TextEdit,
)
from riktigrefactor.workspace import SourceFile, Workspace

COMMENT_LOST_WARNING = "comment-lost"


def comment_lost(what: str, location: Location) -> RefactoringWarning:
    return RefactoringWarning(COMMENT_LOST_WARNING, f"{what} is dropped.", location)


def warnings_about_lost_comments(
    workspace: Workspace, edits: Sequence[TextEdit]
) -> tuple[RefactoringWarning, ...]:
    """A warning for each comment in replaced text that no longer is in the files that the edits change, so a comment
    that moves gives none.
    """
    replaced = {}
    for path, spans in workspace.edit_spans(edits).items():
        file = workspace.files.get(path)
        if file is None:
            continue
        places = [(span.start_offset, span.end_offset) for span in spans]
        if any("#" in file.text[start:end] for start, end in places):
            replaced[path] = places
    if not replaced:
        return ()
    new_texts = workspace.apply_edits(edits)
    missing = Counter(
        comment
        for path in new_texts
        if path in workspace.files
        for _, comment in _comments_of(workspace.files[path].text)
    )
    missing.subtract(
        comment for text in new_texts.values() for _, comment in _comments_of(text)
    )
    warnings = []
    for path, places in replaced.items():
        file = workspace.files[path]
        for offset, comment in comments_with_offsets(file):
            is_replaced = any(start <= offset < end for start, end in places)
            if is_replaced and missing[comment] > 0:
                missing[comment] -= 1
                location = file.location_of_offsets(offset, offset + len(comment))
                warnings.append(comment_lost(f"The comment {comment!r}", location))
    return tuple(warnings)


def _comments_of(text: str) -> Iterator[tuple[tuple[int, int], str]]:
    lines = io.StringIO(text, newline="").readline
    try:
        for token in tokenize.generate_tokens(lines):
            if token.type == tokenize.COMMENT:
                yield token.start, token.string.rstrip()
    except (tokenize.TokenError, SyntaxError):
        # Before Python 3.12, `tokenize` does not read every layout that Python does.
        raise RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE, "The file cannot be tokenized."
        ) from None


def comments_with_offsets(file: SourceFile) -> Iterator[tuple[int, str]]:
    for (line, column), comment in _comments_of(file.text):
        yield file.line_start_offset(line) + column, comment
