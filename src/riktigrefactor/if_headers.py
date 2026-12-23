"""The text of `if` and `elif` headers, for Split And-Condition and Join Nested Ifs, which rewrite them."""

from __future__ import annotations

import ast
import copy
import io
import string
import tokenize
from dataclasses import dataclass

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    string_continuation_lines,
)
from riktigrefactor.workspace import SourceFile

_PRECEDENCE_BELOW_AND_OPERAND = (
    ast.BoolOp,
    ast.IfExp,
    ast.Lambda,
    newer_syntax.NamedExpr,
    ast.Yield,
    ast.YieldFrom,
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
    return list(tokenize.generate_tokens(io.StringIO(text, newline="").readline))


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


def reindented_lines(
    file: SourceFile,
    first_line: int,
    end_line: int,
    old_indentation: str,
    new_indentation: str,
) -> str:
    """The whole lines from `first_line` up to, not including, `end_line`, with `old_indentation` replaced.

    Lines that begin inside a string keep their text, blank lines are kept as they are, and a comment line indented
    less than `old_indentation` is moved to `new_indentation`.
    Raises `HeaderLayoutError` for a form feed in the indentation, which resets the indentation that Python counts.
    """
    untouchable = string_continuation_lines(file.text)
    start = file.line_start_offset(first_line)
    end = (
        len(file.text)
        if end_line > file.line_count
        else file.line_start_offset(end_line)
    )
    lines = []
    for number, line in enumerate(
        io.StringIO(file.text[start:end], newline=""), first_line
    ):
        if number not in untouchable and line.strip():
            if "\f" in line[: len(line) - len(line.lstrip())]:
                raise HeaderLayoutError(
                    "A line of the body has a form feed in its indentation."
                )
            if line.startswith(old_indentation):
                line = new_indentation + line[len(old_indentation) :]
            elif line.lstrip(" \t").startswith("#"):
                line = new_indentation + line.lstrip(" \t")
        lines.append(line)
    return "".join(lines)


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
