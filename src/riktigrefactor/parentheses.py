"""Where an expression needs parentheses in the place that a refactoring writes it.

Parentheses are needed only where the syntax tree is another one, or none, without them. Every refactoring that writes an
expression in another place asks here, so that none adds needless ones.
"""

from __future__ import annotations

import ast
import warnings

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.reordered_lists import significant_characters
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    parent_map,
    statement_start,
)
from riktigrefactor.workspace import SourceFile


def line_breaks_need_parentheses(text: str) -> bool:
    """Whether a line break outside brackets and strings would end the statement that the expression is written in."""
    if "\n" not in text and "\r" not in text:
        return False
    return _dump_of(f"_ = {text}\n") != _dump_of(f"_ = ({text}\n)\n")


def as_operand_of_not(text: str) -> str:
    """The expression after `not`."""
    parenthesized = f"({text})"
    if _dump_of(f"_ = not {text}\n") != _dump_of(f"_ = not {parenthesized}\n"):
        return parenthesized
    return text


def as_whole_value(text: str) -> str:
    """The expression as the value of an assignment or a `return`, which are the same but for `yield` and `:=`."""
    if line_breaks_need_parentheses(text) or _dump_of(f"return {text}\n") is None:
        return f"({text})"
    return text


def in_place_of(
    file: SourceFile, replaced: ast.expr, value: ast.expr, text: str
) -> str:
    """The text of `value`, in parentheses if it needs them where `replaced` is now."""
    if is_fully_parenthesized(text):
        return text
    parenthesized = f"({text})"
    if _is_written_in_parentheses_by_convention(file, replaced, value):
        return parenthesized
    before, after = _text_around(file, replaced)
    expected = _dump_of(f"{before}{parenthesized}{after}")
    if expected is None or _dump_of(f"{before}{text}{after}") != expected:
        return parenthesized
    return text


def are_between(file: SourceFile, start: int, end: int) -> bool:
    """Whether a parenthesis opens between two offsets that have no string between them."""
    return any(
        file.text[position] == "("
        for position in significant_characters(file.text, start, end)
    )


def _is_written_in_parentheses_by_convention(
    file: SourceFile, replaced: ast.expr, value: ast.expr
) -> bool:
    """`:=`, and a tuple anywhere but as a whole value or an index, which only some Python versions accept bare."""
    if isinstance(value, newer_syntax.NamedExpr):
        return True
    if not isinstance(value, ast.Tuple):
        return False
    if any(isinstance(element, ast.Starred) for element in value.elts):
        return True
    parent = parent_map(file.tree).get(id(replaced))
    return not isinstance(parent, (ast.Return, ast.Assign, ast.Expr, ast.Subscript))


def _text_around(file: SourceFile, node: ast.expr) -> tuple[str, str]:
    """The text before and after the node in the statement of the module that holds it."""
    start, end = file.start_offset(node), file.end_offset(node)
    statement = next(
        s
        for s in file.tree.body
        if statement_start(file, s) <= start and end <= file.end_offset(s)
    )
    return (
        file.text[statement_start(file, statement) : start],
        file.text[end : file.end_offset(statement)] + "\n",
    )


def _dump_of(text: str) -> str | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return syntax_trees.dump(syntax_trees.parse(text))
    except (SyntaxError, ValueError):
        return None
