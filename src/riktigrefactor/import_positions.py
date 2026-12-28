"""Gives the names in import statements the positions that `ast` leaves out before Python 3.10."""

from __future__ import annotations

import ast
import re
import sys

from riktigrefactor.text_positions import TextPositions

IMPORTED_NAMES_HAVE_NO_POSITIONS = sys.version_info < (3, 10)
_TOKEN = re.compile(r"(?P<skipped>\s+|\\(?:\r\n|\r|\n)|#[^\r\n]*)|\w+|[.,*()]")


def add_positions_of_imported_names(tree: ast.AST, text: str) -> None:
    """Raises ValueError where the source text does not explain the syntax tree."""
    source = TextPositions(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _add_positions(node, source)


def _add_positions(
    statement: ast.Import | ast.ImportFrom, source: TextPositions
) -> None:
    tokens = _tokens_after_import(statement, source)
    items: list[list[re.Match[str]]] = [[]]
    for token in tokens:
        if token.group() == ",":
            items.append([])
        elif token.group() not in "()":
            items[-1].append(token)
    if not items[-1]:  # after a trailing comma
        items.pop()
    if len(items) != len(statement.names):
        raise _unexplained(statement)
    for alias, item in zip(statement.names, items):
        words = [token.group() for token in item]
        as_name = words.pop() if words[-2:-1] == ["as"] else None
        if as_name is not None:
            words.pop()
        # ast normalizes identifiers, so the text of others than ASCII may differ.
        if (as_name is None) != (alias.asname is None) or (
            "".join(words).isascii() and "".join(words) != alias.name
        ):
            raise _unexplained(statement)
        start, end = item[0].start(), item[-1].end()
        alias.lineno = source.line_of(start)
        alias.col_offset = source.utf8_column_of(alias.lineno, start)
        alias.end_lineno = source.line_of(end)
        alias.end_col_offset = source.utf8_column_of(alias.end_lineno, end)


def _tokens_after_import(
    statement: ast.stmt, source: TextPositions
) -> list[re.Match[str]]:
    position = source.offset_of(statement.lineno, statement.col_offset)
    end = source.offset_of(statement.end_lineno, statement.end_col_offset)
    tokens = []
    while position < end:
        token = _TOKEN.match(source.text, position, end)
        if token is None:
            raise _unexplained(statement)
        if token.group("skipped") is None:
            tokens.append(token)
        position = token.end()
    keyword = [token.group() for token in tokens].index("import")
    return tokens[keyword + 1 :]


def _unexplained(statement: ast.stmt) -> ValueError:
    return ValueError(
        f"the positions of the names imported on line {statement.lineno} cannot be established; "
        "Python 3.10 and later give them"
    )
