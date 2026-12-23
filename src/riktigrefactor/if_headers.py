"""The text of `if` and `elif` headers, for Split And-Condition and Join Nested Ifs, which rewrite them."""

from __future__ import annotations

import ast
import copy
import io
import string
import tokenize
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.rename import end_of_closing_parentheses_and_comments
from riktigrefactor.source_statements import (
    continues_the_line_before,
    is_fully_parenthesized,
    string_continuation_lines,
)
from riktigrefactor.text_positions import as_tokenized
from riktigrefactor.workspace import SourceFile

_PRECEDENCE_BELOW_AND_OPERAND = (
    ast.BoolOp,
    ast.IfExp,
    ast.Lambda,
    newer_syntax.NamedExpr,
    ast.Yield,
    ast.YieldFrom,
)
_TOKENS_BETWEEN_STATEMENTS = (
    tokenize.NL,
    tokenize.COMMENT,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
)


class HeaderLayoutError(Exception):
    """The header is laid out in a way that the rewrite does not support; the message says how."""


@dataclass(frozen=True)
class IfHeader:
    """An `if` or `elif` header, from its keyword to its colon."""

    statement: ast.If
    keyword: str
    """`if` or `elif`."""
    keyword_offset: int
    colon_offset: int
    indentation: str
    """The whitespace before the keyword on its line."""

    @property
    def end_offset(self) -> int:
        return self.colon_offset + 1


def if_keyword_at(file: SourceFile, offset: int) -> ast.If | None:
    """The `if` statement whose `if` or `elif` keyword the offset is on."""
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If):
            start = file.start_offset(node)
            for keyword in ("elif", "if"):
                if file.text.startswith(
                    keyword, start
                ) and start <= offset <= start + len(keyword):
                    return node
    return None


def header_of(file: SourceFile, statement: ast.If) -> IfHeader:
    keyword_offset = file.start_offset(statement)
    keyword = "elif" if file.text.startswith("elif", keyword_offset) else "if"
    line_start = file.line_start_offset(statement.lineno)
    indentation = file.text[line_start:keyword_offset]
    if indentation.strip(" \t"):
        raise HeaderLayoutError(
            f"The `{keyword}` line is indented with more than spaces and tabs."
        )
    if continues_the_line_before(file, line_start):
        raise HeaderLayoutError(
            f"The line before the `{keyword}` line ends with a backslash."
        )
    colon_offset = _offset_of_colon_after(file, file.end_offset(statement.test))
    return IfHeader(statement, keyword, keyword_offset, colon_offset, indentation)


def colon_line(file: SourceFile, header: IfHeader) -> int:
    return file.position_of_offset(header.colon_offset).line


def offset_of_and_between(file: SourceFile, start_offset: int, end_offset: int) -> int:
    """The offset of the `and` keyword between two operands of a boolean operation."""
    for token in _tokens(file.text):
        offset = file.line_start_offset(token.start[0]) + token.start[1]
        if (
            token.type == tokenize.NAME
            and token.string == "and"
            and start_offset <= offset < end_offset
        ):
            return offset
    raise HeaderLayoutError("The `and` between the operands was not found.")


def _tokens(text: str) -> list[tokenize.TokenInfo]:
    lines = io.StringIO(as_tokenized(text), newline="").readline
    try:
        return list(tokenize.generate_tokens(lines))
    except (tokenize.TokenError, SyntaxError):
        raise RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE, "The file cannot be tokenized."
        ) from None


def _offset_of_colon_after(file: SourceFile, offset: int) -> int:
    position = file.position_of_offset(offset)
    start = (position.line, offset - file.line_start_offset(position.line))
    for token in _tokens(file.text):
        if token.exact_type == tokenize.COLON and token.start >= start:
            return file.line_start_offset(token.start[0]) + token.start[1]
    raise HeaderLayoutError("The header has no colon.")


def comment_between(file: SourceFile, start_offset: int, end_offset: int) -> bool:
    return any(
        start_offset
        <= file.line_start_offset(token.start[0]) + token.start[1]
        < end_offset
        for token in _tokens(file.text)
        if token.type == tokenize.COMMENT
    )


def trimmed(text: str) -> str:
    """The text of an operand without the whitespace and backslash line continuations around it.

    A backslash at either end of an operand's surroundings can only be a line continuation.
    """
    return text.strip("\\" + string.whitespace)


def as_and_operand(text: str, operand: ast.expr) -> str:
    """The operand's text, in parentheses when `and` would otherwise take it apart or a line break would end it."""
    needs_parentheses = isinstance(operand, _PRECEDENCE_BELOW_AND_OPERAND) and not (
        isinstance(operand, ast.BoolOp) and isinstance(operand.op, ast.And)
    )
    if ("\n" in text or "\r" in text) and not is_fully_parenthesized(text):
        needs_parentheses = True
    if needs_parentheses:
        return f"({text})"
    return text


def as_condition(text: str) -> str:
    """The text of an operand of `and`, as the whole condition of an `if`: in parentheses if it spans lines."""
    if ("\n" in text or "\r" in text) and not is_fully_parenthesized(text):
        return f"({text})"
    return text


def end_of_lines(file: SourceFile, end_line: int) -> int:
    """The offset where the line starts, or the end of the file when it has no such line."""
    if end_line > file.line_count:
        return len(file.text)
    return file.line_start_offset(end_line)


def end_line_of_body(file: SourceFile, header: IfHeader) -> int:
    """The line after the statement's body, and after the comment lines below it that are indented as the body is."""
    end_line = header.statement.end_lineno + 1
    indentation = _body_indentation(file, header)
    for number, line in _comments_below(file, end_line):
        if not line.startswith(indentation):
            break
        end_line = number + 1
    return end_line


def has_comment_below(file: SourceFile, end_line: int, outer: IfHeader) -> bool:
    """Whether a comment line between `end_line` and the next statement is indented more than the outer header."""
    outer_width = _width(outer.indentation)
    return any(
        _width(line[: line.index("#")]) > outer_width
        for _, line in _comments_below(file, end_line)
    )


def _comments_below(file: SourceFile, first_line: int) -> Iterator[tuple[int, str]]:
    """The comment lines up to the next line that has something else, with their numbers."""
    rest = io.StringIO(file.text[end_of_lines(file, first_line) :], newline="")
    for number, line in enumerate(rest, first_line):
        text = line.strip()
        if text.startswith("#"):
            yield number, line
        elif text:
            return


def _width(indentation: str) -> int:
    return len(indentation.expandtabs(8))


def _body_indentation(file: SourceFile, header: IfHeader) -> str:
    first = header.statement.body[0]
    line_start = file.line_start_offset(first.lineno)
    indentation = file.text[line_start : file.start_offset(first)]
    if (
        indentation.strip(" \t")
        or not indentation.startswith(header.indentation)
        or indentation == header.indentation
    ):
        raise HeaderLayoutError(
            "The body's indentation does not extend the header's with spaces and tabs."
        )
    return indentation


def indentation_step(file: SourceFile, header: IfHeader) -> str:
    """What the body's indentation adds to the header's."""
    return _body_indentation(file, header)[len(header.indentation) :]


def reindented_body(
    file: SourceFile,
    header: IfHeader,
    old_indentation: str,
    new_indentation: str,
) -> tuple[str, int]:
    """The lines after the header's line with `old_indentation` replaced, and the offset where they end.

    Lines that begin inside a string keep their text, and so do blank lines and continuation lines indented less.
    A comment line indented less than `old_indentation` is moved to `new_indentation`.
    Raises `HeaderLayoutError` where the lines cannot be re-indented without changing what they mean.
    """
    _check_no_recorded_text_spans_lines(file, header.statement.body)
    body_indentation = _body_indentation(file, header)
    inside_strings = string_continuation_lines(as_tokenized(file.text))
    statement_starts = _lines_that_start_statements(file)
    first_line = colon_line(file, header) + 1
    end_line = end_line_of_body(file, header)
    end_offset = end_of_lines(file, end_line)
    text = file.text[end_of_lines(file, first_line) : end_offset]
    lines = []
    for number, line in enumerate(io.StringIO(text, newline=""), first_line):
        if number not in inside_strings and line.strip():
            if "\f" in line[: len(line) - len(line.lstrip())]:
                raise HeaderLayoutError(
                    "A line of the body has a form feed in its indentation."
                )
            if number in statement_starts:
                _check_statement_line(file, number, line, body_indentation)
            if line.startswith(old_indentation):
                line = new_indentation + line[len(old_indentation) :]
            elif line.lstrip(" \t").startswith("#"):
                line = new_indentation + line.lstrip(" \t")
        lines.append(line)
    return "".join(lines), end_offset


def _check_statement_line(
    file: SourceFile, number: int, line: str, body_indentation: str
) -> None:
    if not line.startswith(body_indentation):
        raise HeaderLayoutError(
            "The lines of the body mix tabs and spaces in different ways."
        )
    if continues_the_line_before(file, file.line_start_offset(number)):
        raise HeaderLayoutError(
            "The line before a statement of the body ends with a backslash."
        )


def _lines_that_start_statements(file: SourceFile) -> set[int]:
    """The lines where a statement or a clause such as `else:` starts, rather than continues from the line before."""
    lines = set()
    after_line_end = True
    for token in _tokens(file.text):
        if token.type in _TOKENS_BETWEEN_STATEMENTS:
            continue
        if after_line_end:
            lines.add(token.start[0])
        after_line_end = token.type == tokenize.NEWLINE
    return lines


def _check_no_recorded_text_spans_lines(
    file: SourceFile, statements: list[ast.stmt]
) -> None:
    """A template string and an f-string `=` field record the source text of an expression, line breaks and all."""
    for statement in statements:
        for node in ast.walk(statement):
            if _records_text_that_spans_lines(file, node):
                raise HeaderLayoutError(
                    f"The string on line {node.lineno} records the source text of an expression that spans lines."
                )


def _records_text_that_spans_lines(file: SourceFile, node: ast.AST) -> bool:
    if isinstance(node, newer_syntax.Interpolation):
        return node.lineno != node.end_lineno
    if not isinstance(node, ast.FormattedValue):
        return False
    text = file.text
    equals = end_of_closing_parentheses_and_comments(text, file.end_offset(node.value))
    if not text.startswith("=", equals):
        return False
    start = file.start_offset(node.value)
    while text[start - 1].isspace() or text[start - 1] == "(":
        start -= 1
    if text[start - 1] != "{":  # a comment, which ends with its line
        return True
    end = equals + 1
    while text[end].isspace():
        end += 1
    return "\n" in text[start:end] or "\r" in text[start:end]


def and_operands(expression: ast.expr) -> list[ast.expr]:
    """The operands of an `and` chain, with the operands of `and` chains among them in their place."""
    if isinstance(expression, ast.BoolOp) and isinstance(expression.op, ast.And):
        return [
            operand for value in expression.values for operand in and_operands(value)
        ]
    return [expression]


def verify_if_replaced(
    old: SourceFile, new: SourceFile, statement: ast.If, replacement: ast.If
) -> None:
    """The new tree is the old one with only the `if` statement replaced.

    The conditions of the `if` statement at the same position are compared as flat `and` chains:
    in a condition, `(a and b) and c` and `a and b and c` evaluate the same operands in the same order and,
    in CPython, test the truth of each once.
    Raises `RefusalError` (internal-verification-failed) otherwise.
    """
    position = (statement.lineno, statement.col_offset)
    expected = _IfReplacer(position, ast.copy_location(replacement, statement)).visit(
        copy.deepcopy(old.tree)
    )
    actual = copy.deepcopy(new.tree)
    for tree in (expected, actual):
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.If)
                and (getattr(node, "lineno", None), getattr(node, "col_offset", None))
                == position
            ):
                node.test = _flat_and_chain(node.test)
    if syntax_trees.dump(expected) != syntax_trees.dump(actual):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The rewritten if statement is not as intended.",
        )


def _flat_and_chain(expression: ast.expr) -> ast.expr:
    operands = and_operands(expression)
    if len(operands) == 1:
        return expression
    return ast.BoolOp(op=ast.And(), values=operands)


class _IfReplacer(ast.NodeTransformer):
    def __init__(self, position: tuple[int, int], replacement: ast.If) -> None:
        self.position = position
        self.replacement = replacement

    def visit_If(self, node: ast.If) -> ast.AST:
        if (node.lineno, node.col_offset) == self.position:
            return copy.deepcopy(self.replacement)
        return self.generic_visit(node)
