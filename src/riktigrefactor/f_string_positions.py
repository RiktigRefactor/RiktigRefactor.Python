"""Corrects the positions of the expressions in f-strings, which Python gives wrong before 3.10.6.

Python 3.9 gives them wrong in some f-strings of several lines, and its first releases in many others. Each expression is
found in the source text, as CPython finds it, and parsed by itself; its syntax tree then has the right positions. It must
be the same as the one in the f-string: what differs raises an error.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor.syntax_trees_before_python_3_8 import (
    IS_BEFORE_PYTHON_3_8,
    as_in_python_3_8,
)
from riktigrefactor.text_positions import TextPositions, end_of_match

POSITIONS_MAY_BE_WRONG = sys.version_info < (3, 10, 6)
_START_OF_STRING = re.compile(r"""([A-Za-z]*)('''|\"""|'|")""")
_SPACE_BETWEEN_STRINGS = re.compile(r"(?:\s|\\(?:\r\n|\r|\n)|#[^\r\n]*)*")
_NAMED_CHARACTER = re.compile(r"\\N\{[^}]*\}")
_QUOTES = "'\""


@dataclass(frozen=True)
class _Field:
    start: int
    """Of the expression, after the brace."""
    end: int
    fields_of_format_spec: list[_Field]


def correct_positions(tree: ast.AST, text: str) -> None:
    """Raises ValueError where the source text does not explain the syntax tree."""
    source = TextPositions(text)
    for string in _outermost_f_strings(tree):
        start = source.offset_of(string.lineno, string.col_offset)
        end = source.offset_of(string.end_lineno, string.end_col_offset)
        _correct_fields(string, _fields_of_strings(text, start, end), source)


def _outermost_f_strings(node: ast.AST) -> Iterator[ast.JoinedStr]:
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.JoinedStr):
            yield child
        else:
            yield from _outermost_f_strings(child)


def _correct_fields(
    string: ast.JoinedStr, fields: list[_Field], source: TextPositions
) -> None:
    nodes = [v for v in string.values if isinstance(v, ast.FormattedValue)]
    if len(nodes) != len(fields):
        raise _unexplained(string)
    for node, field in zip(nodes, fields):
        text = f"({source.text[field.start : field.end]})"
        parsed = ast.parse(text, mode="eval")
        if IS_BEFORE_PYTHON_3_8:
            parsed = as_in_python_3_8(parsed, text, "eval")
        expression = parsed.body
        if ast.dump(expression) != ast.dump(node.value):
            raise _unexplained(string)
        correct_positions(ast.Expression(expression), text)
        _copy_positions(expression, node.value, field.start, source)
        spec = node.format_spec
        fields_of_spec = field.fields_of_format_spec
        if isinstance(spec, ast.JoinedStr):
            _correct_fields(spec, fields_of_spec, source)
        elif fields_of_spec:
            raise _unexplained(string)


def _copy_positions(
    expression: ast.AST, node: ast.AST, start: int, source: TextPositions
) -> None:
    """The expression was parsed with a parenthesis before it, which is where the brace is."""
    first_line = source.line_of(start)
    column_of_brace = source.utf8_column_of(first_line, start) - 1
    for new, old in zip(ast.walk(expression), ast.walk(node)):
        if not hasattr(new, "lineno"):
            continue
        old.lineno = new.lineno + first_line - 1
        old.end_lineno = new.end_lineno + first_line - 1
        old.col_offset = new.col_offset + (column_of_brace if new.lineno == 1 else 0)
        old.end_col_offset = new.end_col_offset + (
            column_of_brace if new.end_lineno == 1 else 0
        )


def _unexplained(string: ast.JoinedStr) -> ValueError:
    return ValueError(
        f"the positions in the f-string of line {string.lineno} cannot be established; "
        "Python 3.10.6 and later give them"
    )


def _fields_of_strings(text: str, start: int, end: int) -> list[_Field]:
    """The fields of the f-strings among the string literals, which Python joins, between the offsets."""
    fields: list[_Field] = []
    position = start
    while position < end:
        opening = _START_OF_STRING.match(text, position)
        if opening is None:
            raise ValueError(f"no string literal at offset {position}")
        prefix, quote = opening.group(1).lower(), opening.group(2)
        body_end = _end_of_string(text, opening.end(), quote)
        if "f" in prefix:
            scanner = _Scanner(text, opening.end(), body_end, is_raw="r" in prefix)
            fields += scanner.fields(in_format_spec=False)
        position = end_of_match(_SPACE_BETWEEN_STRINGS, text, body_end + len(quote))
    return fields


def _end_of_string(text: str, position: int, quote: str) -> int:
    while not text.startswith(quote, position):
        if position >= len(text):
            raise ValueError("a string literal does not end")
        position += 2 if text[position] == "\\" else 1
    return position


class _Scanner:
    """Finds the fields as `fstring_find_literal` and `fstring_find_expr` of CPython 3.9 do."""

    def __init__(self, text: str, start: int, end: int, *, is_raw: bool) -> None:
        self.text = text
        self.position = start
        self.end = end
        self.is_raw = is_raw

    def fields(self, *, in_format_spec: bool) -> list[_Field]:
        """Of a format specification, up to the brace that ends the field that it belongs to."""
        found = []
        while self.position < self.end:
            character = self.text[self.position]
            if character == "\\" and not self.is_raw:
                named = _NAMED_CHARACTER.match(self.text, self.position, self.end)
                self.position = named.end() if named else self.position + 1
                if not named and self.text[self.position] not in "{}":
                    self.position += 1
            elif character not in "{}":
                self.position += 1
            elif not in_format_spec and self.text.startswith(
                character * 2, self.position
            ):
                self.position += 2
            elif character == "}":
                break
            else:
                found.append(self._field())
        return found

    def _field(self) -> _Field:
        start = self.position + 1
        self.position = self._end_of_expression(start)
        end = self.position
        if self.text[self.position] == "=":
            self.position += 1
            while self.text[self.position].isspace():
                self.position += 1
        if self.text[self.position] == "!":
            self.position += 2
        fields_of_format_spec = []
        if self.text[self.position] == ":":
            self.position += 1
            fields_of_format_spec = self.fields(in_format_spec=True)
        if self.position >= self.end or self.text[self.position] != "}":
            raise ValueError(f"the field at offset {start} does not end")
        self.position += 1
        return _Field(start, end, fields_of_format_spec)

    def _end_of_expression(self, position: int) -> int:
        depth = 0
        while position < self.end:
            character = self.text[position]
            if character in _QUOTES:
                quote = character
                if self.text.startswith(character * 3, position):
                    quote = character * 3
                position = _end_of_string(self.text, position + len(quote), quote)
                position += len(quote)
                continue
            if character in "([{":
                depth += 1
            elif depth and character in ")]}":
                depth -= 1
            elif not depth and character in "=!<>" and self.text[position + 1] == "=":
                position += 1
            elif not depth and character in "=!:}":
                return position
            position += 1
        raise ValueError("an expression in an f-string does not end")
