"""The text of `if` and `elif` headers, for Split And-Condition and Join Nested Ifs, which rewrite them."""

from __future__ import annotations

import ast
import copy
import io
import tokenize
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.reindentation import (
    LayoutError,
    end_of_lines,
    indentation_of,
    reindented_lines,
    tokens_with_layout,
)
from riktigrefactor.source_statements import (
    continues_the_line_before,
    is_fully_parenthesized,
    last_line_of,
    lines_with_endings,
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


_TOKENS_WITHOUT_MEANING = (
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
)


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
        raise LayoutError(
            f"The `{keyword}` line is indented with more than spaces and tabs."
        )
    if continues_the_line_before(file, line_start):
        raise LayoutError(
            f"The line before the `{keyword}` line ends with a backslash."
        )
    colon_offset = _offset_of_colon_after(file, file.end_offset(statement.test))
    return IfHeader(statement, keyword, keyword_offset, colon_offset, indentation)


def colon_line(file: SourceFile, header: IfHeader) -> int:
    return file.position_of_offset(header.colon_offset).line


def offset_of_and_between(file: SourceFile, start_offset: int, end_offset: int) -> int:
    """The offset of the `and` keyword between two operands of a boolean operation."""
    for token in tokens_with_layout(file.text):
        offset = file.line_start_offset(token.start[0]) + token.start[1]
        if (
            token.type == tokenize.NAME
            and token.string == "and"
            and start_offset <= offset < end_offset
        ):
            return offset
    raise LayoutError("The `and` between the operands was not found.")


def _offset_of_colon_after(file: SourceFile, offset: int) -> int:
    position = file.position_of_offset(offset)
    start = (position.line, offset - file.line_start_offset(position.line))
    for token in tokens_with_layout(file.text):
        if token.exact_type == tokenize.COLON and token.start >= start:
            return file.line_start_offset(token.start[0]) + token.start[1]
    raise LayoutError("The header has no colon.")


def comments_between(file: SourceFile, start_offset: int, end_offset: int) -> list[str]:
    return [
        token.string
        for token in tokens_with_layout(file.text)
        if token.type == tokenize.COMMENT
        and start_offset
        <= file.line_start_offset(token.start[0]) + token.start[1]
        < end_offset
    ]


def trimmed(text: str) -> str:
    """The text of an operand without the whitespace, line continuations, and comments around it."""
    lines = lines_with_endings(f"({text}\n)")
    line_starts = [0]
    for line in lines:
        line_starts.append(line_starts[-1] + len(line))
    tokens = [
        token
        for token in tokens_with_layout("".join(lines))
        if token.type not in _TOKENS_WITHOUT_MEANING
    ][1:-1]
    start_line, start_column = tokens[0].start
    end_line, end_column = tokens[-1].end
    start = line_starts[start_line - 1] + start_column
    end = line_starts[end_line - 1] + end_column
    return "".join(lines)[start:end]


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


def end_line_of_body(file: SourceFile, header: IfHeader) -> int:
    """The line after the statement's body, and after the comment lines below it that are indented as the body is."""
    return end_line_with_comments_below(
        file, header.statement, _body_indentation(file, header)
    )


def end_line_with_comments_below(
    file: SourceFile, statement: ast.stmt, indentation: str
) -> int:
    """The line after the statement, and after the comment lines below it that have at least this indentation."""
    end_line = last_line_of(statement) + 1
    for number, line in _comments_below(file, end_line):
        if not line.startswith(indentation):
            break
        end_line = number + 1
    return end_line


def _comments_below(file: SourceFile, first_line: int) -> Iterator[tuple[int, str]]:
    """The comment lines up to the next line that has something else, with their numbers."""
    rest = io.StringIO(file.text[end_of_lines(file, first_line) :], newline="")
    for number, line in enumerate(rest, first_line):
        text = line.strip()
        if text.startswith("#"):
            yield number, line
        elif text:
            return


def _body_indentation(file: SourceFile, header: IfHeader) -> str:
    indentation = indentation_of(file, header.statement.body[0])
    if (
        indentation.strip(" \t")
        or not indentation.startswith(header.indentation)
        or indentation == header.indentation
    ):
        raise LayoutError(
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
    """The lines after the header's line with `old_indentation` replaced, and the offset where they end."""
    first_line = colon_line(file, header) + 1
    end_line = end_line_of_body(file, header)
    text = reindented_lines(
        file,
        header.statement.body,
        first_line,
        end_line,
        old_indentation,
        new_indentation,
    )
    return text, end_of_lines(file, end_line)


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
