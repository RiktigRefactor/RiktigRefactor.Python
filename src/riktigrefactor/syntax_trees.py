"""Syntax trees as the latest Python gives them, whichever supported Python runs the tool.

Before Python 3.9, an index is wrapped in `ast.Index`, several of them are an `ast.ExtSlice` when one is a slice, slices
and keyword arguments have no positions, that of a parameter after `*` leaves out the annotation, that of a starred
expression leaves out a closing parenthesis, and that of a compound statement leaves out a semicolon at its end. The tool replaces these with what Python 3.9 has.
"""

from __future__ import annotations

import ast
import copy
import re
import sys
import tokenize
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeVar, overload

from riktigrefactor.compiler_of_the_running_python import (
    DoesNotParseError,
    digest_of_tree,
)
from riktigrefactor.f_string_positions import (
    POSITIONS_MAY_BE_WRONG,
    correct_positions,
)
from riktigrefactor.import_positions import (
    IMPORTED_NAMES_HAVE_NO_POSITIONS,
    add_positions_of_imported_names,
)
from riktigrefactor.probe_client import PROBE, cannot_answer, is_moved
from riktigrefactor.syntax_trees_before_python_3_8 import (
    IS_BEFORE_PYTHON_3_8,
    as_before_python_3_6,
    as_in_python_3_8,
)
from riktigrefactor.text_positions import TextPositions, end_of_match, tokens_of

if TYPE_CHECKING:
    from typing import Literal

_Tree = TypeVar("_Tree", bound=ast.AST)
IS_BEFORE_PYTHON_3_9 = sys.version_info < (3, 9)
_OPENING = {"(", "[", "{"}
_CLOSING = {")", "]", "}"}
_SEMICOLON = re.compile(r"(?:[ \t\f]|\\(?:\r\n|\r|\n))*;")
_WITHOUT_MEANING = re.compile(r"(?:\s|\\(?:\r\n|\r|\n)|#[^\r\n]*)*")


@dataclass(frozen=True)
class _Token:
    string: str
    start: int
    end: int


@overload
def parse(
    text: str | bytes, *, filename: str = ..., mode: Literal["exec"] = ...
) -> ast.Module: ...


@overload
def parse(
    text: str | bytes, *, filename: str = ..., mode: Literal["eval"]
) -> ast.Expression: ...


def parse(
    text: str | bytes, *, filename: str = "<unknown>", mode: str = "exec"
) -> ast.AST:
    """Raises SyntaxError or ValueError. Bytes are only for looking at names: their positions are those of Python."""
    tree = _parsed_as_by_the_target(text, filename, mode)
    source = text if isinstance(text, str) else None
    if IS_BEFORE_PYTHON_3_8:
        tree = as_in_python_3_8(tree, source, mode)
    if source is not None and POSITIONS_MAY_BE_WRONG:
        correct_positions(tree, source)
    if source is not None and IMPORTED_NAMES_HAVE_NO_POSITIONS:
        add_positions_of_imported_names(tree, source)
    if IS_BEFORE_PYTHON_3_9:
        _AsInPython39(source).visit(tree)
    return tree


def _parsed_as_by_the_target(text: str | bytes, filename: str, mode: str) -> ast.AST:
    if PROBE is None or not is_moved("parse"):
        return ast.parse(text, filename=filename, mode=mode)
    compiler = "compiler_of_the_running_python"
    try:
        digest = PROBE.ask(compiler, "tree_digest", filename, text, mode)
    except DoesNotParseError as error:
        raise SyntaxError(
            str(error), (filename, error.lineno, error.offset, None)
        ) from error
    try:
        tree: ast.AST = ast.parse(text, filename=filename, mode=mode)
    except (SyntaxError, ValueError) as error:
        raise cannot_answer(
            f"it parses {filename}, and the Python that runs riktig-py does not: {error}"
        ) from error
    if digest_of_tree(tree) != digest:
        raise cannot_answer(
            f"it gives {filename} another syntax tree than the Python that runs riktig-py"
        )
    return tree


def compilable(tree: _Tree) -> _Tree:
    """The syntax tree as `compile` of the running Python wants it."""
    if IS_BEFORE_PYTHON_3_9:
        tree = _AsCompiled().visit(copy.deepcopy(tree))
    return tree


def dump(node: ast.AST) -> str:
    """`ast.dump`, where a field that is None is the same as one that is not set, as since Python 3.9."""
    return _dump(node) if IS_BEFORE_PYTHON_3_9 else ast.dump(node)


def _dump(value: object) -> str:
    if isinstance(value, list):
        return f"[{', '.join(_dump(item) for item in value)}]"
    if not isinstance(value, ast.AST):
        return repr(value)
    fields = ", ".join(
        f"{name}={_dump(field)}"
        for name, field in ast.iter_fields(value)
        if field is not None or (isinstance(value, ast.Constant) and name == "value")
    )
    return f"{type(value).__name__}({fields})"


def is_same_code(
    first: ast.AST, second: ast.AST, *, ignoring_context: bool = False
) -> bool:
    """Whether two syntax trees mean the same but for what their names refer to: positions, and the `u` of `u"text"`, do
    not count. `ignoring_context` also lets a target, as in `a.b = 1`, equal a value.
    """
    to_compare: list[tuple[object, object]] = [(first, second)]
    while to_compare:
        one, other = to_compare.pop()
        if type(one) is not type(other):
            return False
        if isinstance(one, list) and isinstance(other, list):
            if len(one) != len(other):
                return False
            to_compare.extend(zip(one, other))
        elif isinstance(one, ast.expr_context):
            continue
        elif isinstance(one, ast.AST):
            for name in one._fields:
                if name == "kind" and isinstance(one, ast.Constant):
                    continue
                if name == "ctx" and ignoring_context:
                    continue
                to_compare.append(
                    (getattr(one, name, None), getattr(other, name, None))
                )
        elif one != other:
            return False
    return True


def spelled_in(node: ast.AST) -> list[str]:
    """The names and the strings in an expression."""
    spelled = []
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name):
            spelled.append(inner.id)
        elif isinstance(inner, ast.Attribute):
            spelled.append(inner.attr)
        elif isinstance(inner, (ast.arg, ast.keyword)):
            spelled.append(inner.arg or "")
        elif isinstance(inner, ast.Constant) and isinstance(inner.value, (str, bytes)):
            spelled.append(str(inner.value))
    return spelled


if IS_BEFORE_PYTHON_3_9:

    class Slice(ast.Slice, ast.expr):
        """An expression with a position, as since Python 3.9."""

        _attributes = ast.expr._attributes


class _AsInPython39(ast.NodeTransformer):
    def __init__(self, text: str | None) -> None:
        self.source = None if text is None else TextPositions(text)

    def generic_visit(self, node: ast.AST) -> ast.AST:
        super().generic_visit(node)
        if self.source is not None and isinstance(node, (ast.stmt, ast.excepthandler)):
            for field in ("finalbody", "orelse", "handlers", "body"):
                if getattr(node, field, None):
                    self._end_with(node, getattr(node, field)[-1])
                    break
        return node

    def _end_with(self, node: ast.stmt, last: ast.stmt) -> None:
        end = self.source.offset_of(last.end_lineno, last.end_col_offset)
        semicolon = _SEMICOLON.match(self.source.text, end)
        if semicolon is not None and not hasattr(last, "body"):
            end = semicolon.end()
        node.end_lineno = self.source.line_of(end)
        node.end_col_offset = self.source.utf8_column_of(node.end_lineno, end)

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if self.source is not None and node.keywords:
            tokens = _tokens_of(node, self.source)
            opening = _opening_of_the_last_bracket(tokens)
            _set_positions_of_keywords(node, tokens[opening + 1 : -1], self.source)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        self.generic_visit(node)
        if self.source is not None and node.keywords:
            tokens = _tokens_of(node, self.source)
            closing = _closing_of_the_bracket(tokens, 2)
            _set_positions_of_keywords(node, tokens[3:closing], self.source)
        return node

    def visit_arguments(self, node: ast.arguments) -> ast.AST:
        self.generic_visit(node)
        if self.source is not None:
            for parameter in node.kwonlyargs:
                if parameter.annotation is not None:
                    name_end = self.source.offset_of(
                        parameter.end_lineno, parameter.end_col_offset
                    )
                    _extend_over(
                        parameter, parameter.annotation, name_end, ":", self.source
                    )
        return node

    def visit_Starred(self, node: ast.Starred) -> ast.AST:
        self.generic_visit(node)
        if self.source is not None:
            start = self.source.offset_of(node.lineno, node.col_offset)
            _extend_over(node, node.value, start, "*", self.source)
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        self.generic_visit(node)
        index = node.slice
        if isinstance(index, ast.Index):
            node.slice = index.value
        elif isinstance(index, ast.ExtSlice):
            elements = [
                _slice_with_a_position(e) if isinstance(e, ast.Slice) else e.value
                for e in index.dims
            ]
            node.slice = ast.Tuple(elements, ast.Load())
            if self.source is not None:
                tokens = self._tokens_of_the_index(node)
                items = _separated_by_commas(tokens)
                if len(items) != len(elements):
                    raise _unexplained(node)
                for element, item in zip(elements, items):
                    if isinstance(element, ast.Slice):
                        _set_position(element, item[0].start, item[-1].end, self.source)
                _set_position(node.slice, tokens[0].start, tokens[-1].end, self.source)
        elif isinstance(index, ast.Slice):
            node.slice = _slice_with_a_position(index)
            if self.source is not None:
                tokens = self._tokens_of_the_index(node)
                _set_position(node.slice, tokens[0].start, tokens[-1].end, self.source)
        return node

    def _tokens_of_the_index(self, node: ast.Subscript) -> list[_Token]:
        tokens = _tokens_of(node, self.source)
        return tokens[_opening_of_the_last_bracket(tokens) + 1 : -1]


class _AsCompiled(ast.NodeTransformer):
    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        return as_before_python_3_6(node) if sys.version_info < (3, 6) else node

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        self.generic_visit(node)
        index = node.slice
        if isinstance(index, ast.Tuple) and any(
            isinstance(e, ast.Slice) for e in index.elts
        ):
            node.slice = ast.ExtSlice(
                [e if isinstance(e, ast.Slice) else ast.Index(e) for e in index.elts]
            )
        elif isinstance(index, ast.expr) and not isinstance(index, ast.Slice):
            node.slice = ast.Index(index)
        return node


def _slice_with_a_position(node: ast.Slice) -> ast.Slice:
    return Slice(node.lower, node.upper, node.step)


def _tokens_of(node: ast.expr | ast.stmt, source: TextPositions) -> list[_Token]:
    """The tokens of a node, without comments and line breaks, with their offsets in the source text."""
    start = source.offset_of(node.lineno, node.col_offset)
    end = source.offset_of(node.end_lineno, node.end_col_offset)
    # In parentheses, line breaks do not end a statement.
    is_expression = isinstance(node, ast.expr)
    text = source.text[start:end]
    if is_expression:
        text = f"({text})"
    positions = TextPositions(text)
    offset = start - is_expression

    def offset_in_source(position: tuple[int, int]) -> int:
        line, column = position
        return positions.line_starts[line - 1] + column + offset

    try:
        tokens = [
            _Token(
                token.string,
                offset_in_source(token.start),
                offset_in_source(token.end),
            )
            for token in tokens_of(text)
        ]
    except (tokenize.TokenError, SyntaxError) as error:
        raise _unexplained(node) from error
    return tokens[1:-1] if is_expression else tokens


def _opening_of_the_last_bracket(tokens: list[_Token]) -> int:
    depth = 0
    for index in range(len(tokens) - 1, -1, -1):
        depth += _change_of_depth(tokens[index])
        if depth == 0:
            return index
    raise ValueError("a bracket is not opened")


def _closing_of_the_bracket(tokens: list[_Token], opening: int) -> int:
    depth = 0
    for index in range(opening, len(tokens)):
        depth += _change_of_depth(tokens[index])
        if depth == 0:
            return index
    raise ValueError("a bracket is not closed")


def _change_of_depth(token: _Token) -> int:
    return (token.string in _OPENING) - (token.string in _CLOSING)


def _separated_by_commas(tokens: list[_Token]) -> list[list[_Token]]:
    items: list[list[_Token]] = [[]]
    depth = 0
    lambdas_without_a_body: list[int] = []
    for token in tokens:
        depth += _change_of_depth(token)
        if token.string == "lambda":
            lambdas_without_a_body.append(depth)
        elif token.string == ":" and lambdas_without_a_body[-1:] == [depth]:
            lambdas_without_a_body.pop()
        if token.string == "," and depth == 0 and not lambdas_without_a_body:
            items.append([])
        else:
            items[-1].append(token)
    if not items[-1]:  # after a trailing comma
        items.pop()
    return items


def _set_positions_of_keywords(
    node: ast.Call | ast.ClassDef, tokens: list[_Token], source: TextPositions
) -> None:
    keywords = [
        item
        for item in _separated_by_commas(tokens)
        if item[0].string == "**" or (len(item) > 1 and item[1].string == "=")
    ]
    if len(keywords) != len(node.keywords):
        raise _unexplained(node)
    for keyword, item in zip(node.keywords, keywords):
        # ast normalizes identifiers, so the text of others than ASCII may differ.
        name = item[0].string
        if (keyword.arg is None) != (name == "**") or (
            keyword.arg is not None and name.isascii() and name != keyword.arg
        ):
            raise _unexplained(node)
        _set_position(keyword, item[0].start, item[-1].end, source)


def _extend_over(
    node: ast.arg | ast.Starred,
    part: ast.expr,
    part_may_start_at: int,
    separator: str,
    source: TextPositions,
) -> None:
    """The last part of the node may be in parentheses, which its own position leaves out."""
    start = source.offset_of(part.lineno, part.col_offset)
    end = source.offset_of(part.end_lineno, part.end_col_offset)
    before = _WITHOUT_MEANING.sub("", source.text[part_may_start_at:start])
    if before.rstrip("(") != separator:
        raise _unexplained(part)
    for _ in range(before.count("(")):
        end = end_of_match(_WITHOUT_MEANING, source.text, end)
        if source.text[end : end + 1] != ")":
            raise _unexplained(part)
        end += 1
    node.end_lineno = source.line_of(end)
    node.end_col_offset = source.utf8_column_of(node.end_lineno, end)


def _set_position(
    node: ast.expr | ast.keyword, start: int, end: int, source: TextPositions
) -> None:
    node.lineno = source.line_of(start)
    node.col_offset = source.utf8_column_of(node.lineno, start)
    node.end_lineno = source.line_of(end)
    node.end_col_offset = source.utf8_column_of(node.end_lineno, end)


def _unexplained(node: ast.expr | ast.stmt) -> ValueError:
    return ValueError(
        f"the positions in the brackets on line {node.lineno} cannot be established; "
        "Python 3.9 and later give them"
    )
