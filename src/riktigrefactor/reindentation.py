"""Re-indents the lines of statements that a refactoring moves, or refuses where that could change what they mean."""

from __future__ import annotations

import ast
import io
import tokenize

from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.source_statements import (
    continues_the_line_before,
    lines_with_endings,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.text_positions import as_tokenized
from riktigrefactor.workspace import SourceFile

_TOKENS_BETWEEN_STATEMENTS = (
    tokenize.NL,
    tokenize.COMMENT,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
)


class LayoutError(Exception):
    """The source text is laid out in a way that a refactoring does not support; the message says how."""


def tokens_with_layout(text: str) -> list[tokenize.TokenInfo]:
    """The tokens as `tokenize` gives them, with comments, line breaks, and indentation."""
    lines = io.StringIO(as_tokenized(text), newline="").readline
    try:
        return list(tokenize.generate_tokens(lines))
    except (tokenize.TokenError, SyntaxError):
        raise RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE, "The file cannot be tokenized."
        ) from None


def indentation_of(file: SourceFile, statement: ast.stmt) -> str:
    """What is before the statement on its first line: more than whitespace when it shares the line."""
    start = statement_start(file, statement)
    return file.text[
        file.line_start_offset(file.position_of_offset(start).line) : start
    ]


def end_of_lines(file: SourceFile, end_line: int) -> int:
    """The offset where the line starts, or the end of the file when it has no such line."""
    if end_line > file.line_count:
        return len(file.text)
    return file.line_start_offset(end_line)


def reindented_lines(
    file: SourceFile,
    statements: list[ast.stmt],
    first_line: int,
    end_line: int,
    old_indentation: str,
    new_indentation: str,
) -> str:
    """The lines from `first_line` up to, not including, `end_line`, with `old_indentation` replaced.

    They hold the whole block, or part of one, that `statements` are.
    Lines that begin inside a string keep their text, also in the fields of an f-string or a template string, which can
    record it; and so do blank lines and continuation lines indented less.
    A comment line indented less than `old_indentation` is moved to `new_indentation`.
    Raises `LayoutError` where the lines cannot be re-indented without changing what they mean.
    """
    block_indentation = indentation_of(file, statements[0])
    inside_strings = string_continuation_lines(as_tokenized(file.text))
    statement_starts = _lines_that_start_statements(file)
    text = file.text[end_of_lines(file, first_line) : end_of_lines(file, end_line)]
    lines = []
    for number, line in enumerate(io.StringIO(text, newline=""), first_line):
        if number not in inside_strings and line.strip():
            if "\f" in line[: len(line) - len(line.lstrip())]:
                raise LayoutError(
                    "A line to re-indent has a form feed in its indentation."
                )
            if number in statement_starts:
                _check_statement_line(file, number, line, block_indentation)
            if line.startswith(old_indentation):
                line = new_indentation + line[len(old_indentation) :]
            elif line.lstrip(" \t").startswith("#"):
                line = new_indentation + line.lstrip(" \t")
        lines.append(line)
    return "".join(lines)


def _check_statement_line(
    file: SourceFile, number: int, line: str, block_indentation: str
) -> None:
    if not line.startswith(block_indentation):
        raise LayoutError(
            "The lines to re-indent mix tabs and spaces in different ways."
        )
    if continues_the_line_before(file, file.line_start_offset(number)):
        raise LayoutError(
            "The line before a statement to re-indent ends with a backslash."
        )


def _lines_that_start_statements(file: SourceFile) -> set[int]:
    """The lines where a statement or a clause such as `else:` starts, rather than continues from the line before."""
    lines = set()
    after_line_end = True
    for token in tokens_with_layout(file.text):
        if token.type in _TOKENS_BETWEEN_STATEMENTS:
            continue
        if after_line_end:
            lines.add(token.start[0])
        after_line_end = token.type == tokenize.NEWLINE
    return lines


def reindented_expression(
    file: SourceFile, expression: ast.expr, indentation: str = ""
) -> str:
    """The text of the expression for a line with this indentation.

    Its other lines keep their place relative to the line that it starts on, except those that start inside a string, or
    are indented less than that line.
    """
    start, end = file.start_offset(expression), file.end_offset(expression)
    first_line = file.position_of_offset(start).line
    line_text = file.text[file.line_start_offset(first_line) : start]
    old_indentation = line_text[: len(line_text) - len(line_text.lstrip(" \t"))]
    inside_strings = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(lines_with_endings(file.text[start:end]), first_line):
        if (
            number != first_line
            and number not in inside_strings
            and line.strip()
            and line.startswith(old_indentation)
        ):
            line = indentation + line[len(old_indentation) :]
        lines.append(line)
    return "".join(lines)
