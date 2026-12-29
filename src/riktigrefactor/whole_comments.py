"""One whole comment, as the specification's refactorings/change-comment.md defines it, in the text of a file."""

from __future__ import annotations

import functools
import io
import tokenize
from collections.abc import Iterator
from dataclasses import dataclass, field

from riktigrefactor.comments_that_tools_read import (
    DOCUMENTATION_COMMENT,
    comments_that_python_reads,
    tool_that_reads,
)
from riktigrefactor.source_statements import lines_with_endings
from riktigrefactor.text_positions import TextPositions, as_tokenized


@dataclass(frozen=True)
class WholeComment:
    """A comment, or a run of comments on consecutive lines that start in the same column."""

    start: int
    end: int
    """After the last character that is not whitespace."""
    first_line: int
    last_line: int
    is_after_code: bool
    text_is_recorded: bool
    """Whether it is in an f-string or t-string that makes the text of an expression a part of its value."""


def lines_of(text: str) -> list[str]:
    """Without their line breaks, and with an empty one after a line break at the end."""
    lines = [line.rstrip("\r\n") for line in lines_with_endings(text)]
    return [*lines, ""] if not text or text[-1] in "\r\n" else lines


@functools.lru_cache(maxsize=4)
def whole_comments(text: str) -> tuple[WholeComment, ...]:
    """Raises TokenError or SyntaxError."""
    positions = TextPositions(text)
    lines = lines_of(text)
    reads = comments_that_python_reads(lines)
    found: list[WholeComment] = []
    last_column = -1
    last_kind: object = None
    for line, column, text_is_recorded in _comment_tokens(text):
        before, comment = lines[line - 1][:column], lines[line - 1][column:].rstrip()
        kind = _kind(line, comment, reads)
        start = positions.line_starts[line - 1] + column
        end = start + len(comment)
        is_after_code = bool(before.strip())
        first_line = line
        if (
            found
            and found[-1].last_line == line - 1
            and (last_column, last_kind) == (column, kind)
            and not is_after_code
        ):
            run = found.pop()
            start, first_line = run.start, run.first_line
            is_after_code = run.is_after_code
            text_is_recorded = text_is_recorded or run.text_is_recorded
        found.append(
            WholeComment(start, end, first_line, line, is_after_code, text_is_recorded)
        )
        last_column, last_kind = column, kind
    return tuple(found)


def _kind(line: int, comment: str, reads: dict[tuple[int, int], str]) -> object:
    """Comments of different kinds do not form a run; one that something reads is of a kind of its own."""
    for lines in reads:
        if lines[0] <= line <= lines[1]:
            return lines
    if comment.startswith(DOCUMENTATION_COMMENT):
        return DOCUMENTATION_COMMENT
    return line if tool_that_reads(comment) else None


@dataclass
class _FormattedString:
    is_recorded: bool
    comments: list[int] = field(default_factory=list)


def _comment_tokens(text: str) -> list[tuple[int, int, bool]]:
    """The line and column of each comment, and whether its text is recorded."""
    comments: list[tuple[int, int]] = []
    recorded: set[int] = set()
    strings: list[_FormattedString] = []
    for token in tokens_and_comments(text):
        name = tokenize.tok_name[token.type]
        if name in ("FSTRING_START", "TSTRING_START"):
            strings.append(_FormattedString(name == "TSTRING_START"))
        elif name in ("FSTRING_END", "TSTRING_END"):
            string = strings.pop()
            if string.is_recorded:
                recorded.update(string.comments)
        elif token.type == tokenize.COMMENT:
            for string in strings:
                string.comments.append(len(comments))
            comments.append(token.start)
        elif strings and token.string == "=" and token.type == tokenize.OP:
            # The `=` of a keyword argument counts too: refusing is always acceptable.
            strings[-1].is_recorded = True
    return [(*place, index in recorded) for index, place in enumerate(comments)]


def tokens_and_comments(text: str) -> Iterator[tokenize.TokenInfo]:
    lines = io.StringIO(as_tokenized(text), newline="")
    return tokenize.generate_tokens(lines.readline)
