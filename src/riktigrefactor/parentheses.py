"""Where an expression that takes the place of another one needs no parentheses.

They are left out only where that is plain to see; everywhere else they are written, whether or not they are needed.
"""

from __future__ import annotations

import ast

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.source_statements import is_fully_parenthesized
from riktigrefactor.workspace import SourceFile

_KEEPS_TOGETHER_BY_ITSELF = (
    ast.Name,
    ast.Constant,
    ast.Attribute,
    ast.Subscript,
    ast.Call,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
)
_NEEDS_THEM_ALMOST_EVERYWHERE = (
    ast.Tuple,
    ast.Starred,
    newer_syntax.NamedExpr,
    ast.Yield,
    ast.YieldFrom,
)


def has_line_break(text: str) -> bool:
    return "\n" in text or "\r" in text


def is_the_same_without_parentheses(text: str, value: ast.expr) -> bool:
    """Whether the text is the value by itself: line breaks in it are all inside brackets or strings."""
    if not has_line_break(text):
        return True
    try:
        [statement] = syntax_trees.parse(f"_ = {text}\n").body
    except (SyntaxError, ValueError):
        return False
    return isinstance(statement, ast.Assign) and syntax_trees.dump(
        statement.value
    ) == syntax_trees.dump(value)


def in_place_of(
    file: SourceFile,
    replaced: ast.expr,
    parent: ast.AST | None,
    value: ast.expr,
    text: str,
) -> str:
    """The text of `value`, with parentheses unless it plainly needs none where `replaced` is, a child of `parent`."""
    if is_fully_parenthesized(text):
        return text
    if _touches_a_word(file, replaced):
        return f"({text})"
    if _keeps_together(parent, value):
        # A string can hold line breaks.
        is_safe = not has_line_break(text) or (
            isinstance(value, ast.Constant)
            and is_the_same_without_parentheses(text, value)
        )
    else:
        is_safe = not has_line_break(text) and _fills_its_place(replaced, parent, value)
    return text if is_safe else f"({text})"


def _touches_a_word(file: SourceFile, node: ast.expr) -> bool:
    """Whether a letter, digit or underscore is right next to it, as in `limit()in codes`, which would run into a value
    such as `10`.
    """
    start, end = file.start_offset(node), file.end_offset(node)
    neighbors = file.text[max(0, start - 1) : start] + file.text[end : end + 1]
    return any(("a" + character).isidentifier() for character in neighbors)


def _keeps_together(parent: ast.AST | None, value: ast.expr) -> bool:
    is_number = isinstance(value, ast.Constant) and type(value.value) in (
        int,
        float,
        complex,
    )
    return isinstance(value, _KEEPS_TOGETHER_BY_ITSELF) and not (
        is_number and isinstance(parent, ast.Attribute)
    )


def _fills_its_place(
    replaced: ast.expr, parent: ast.AST | None, value: ast.expr
) -> bool:
    """Whether brackets, or a keyword and a colon, are all that is next to the place: a whole index, the only argument
    of a call, or the whole condition of an `if` or `while`.
    """
    if isinstance(value, _NEEDS_THEM_ALMOST_EVERYWHERE):
        return False
    if isinstance(parent, ast.Subscript):
        return parent.slice is replaced
    if isinstance(parent, ast.Call):
        return parent.args == [replaced] and not parent.keywords
    return isinstance(parent, (ast.If, ast.While)) and parent.test is replaced
