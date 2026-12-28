"""Gives the syntax trees of older Python versions what those of Python 3.8 have: above all, where each part of the
program ends.

Before Python 3.8, there are no end positions, and some start positions are wrong. The module `parser` gives the concrete
syntax tree that Python makes the syntax tree from. Its tokens, which `tokenize` gives the positions of, are the text of
each node. The two trees are walked together, and where they do not fit, an error is raised.
"""

# ruff: noqa: N802

from __future__ import annotations

import ast
import re
import sys
import tokenize
import unicodedata
import warnings
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar, Union

from riktigrefactor.text_positions import (
    TextPositions,
    as_tokenized,
    end_of_match,
    is_layout,
    tokens_of,
)

IS_BEFORE_PYTHON_3_8 = sys.version_info < (3, 8)

if IS_BEFORE_PYTHON_3_8:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import parser
        import symbol
    _SYMBOLS = symbol.sym_name

_CODING_COMMENT = re.compile(r"(?<=coding)[:=]")
_FIRST_TWO_LINES = re.compile(r"(?:[^\r\n]*(?:\r\n|\r|\n)?){2}")
_BINARY = {"expr", "xor_expr", "and_expr", "shift_expr", "arith_expr", "term", "power"}


@dataclass(frozen=True)
class _Tree:
    """A token, or a rule of the grammar with at least two parts: rules with one part are replaced with it."""

    rule: str
    """Empty for a token."""
    parts: Sequence[_Tree]
    first: int
    """The index of the first token."""
    last: int
    string: str
    """Of the first token."""


_Node = Union[ast.expr, ast.stmt, ast.arg, ast.excepthandler]
_AnyNode = TypeVar("_AnyNode", bound=ast.AST)


def as_in_python_3_8(tree: ast.AST, text: str | None, mode: str) -> ast.AST:
    """Raises ValueError where the source text does not explain the syntax tree. Without a text, positions stay."""
    tree = _NewerNodes().visit(tree)
    if text is not None:
        _Positions(text, mode).set_on(tree)
    return tree


class _NewerNodes(ast.NodeTransformer):
    def visit_Num(self, node: ast.Num) -> ast.AST:
        return _constant(node, node.n)

    def visit_Str(self, node: ast.Str) -> ast.AST:
        return _constant(node, node.s)

    def visit_Bytes(self, node: ast.Bytes) -> ast.AST:
        return _constant(node, node.s)

    def visit_NameConstant(self, node: ast.NameConstant) -> ast.AST:
        return _constant(node, node.value)

    def visit_Ellipsis(self, node: ast.Ellipsis) -> ast.AST:
        return _constant(node, ...)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:
        node.values = [
            self._field(value)
            if isinstance(value, ast.FormattedValue)
            else self.visit(value)
            for value in node.values
        ]
        return node

    def visit_FormattedValue(self, node: ast.FormattedValue) -> ast.AST:
        """Python 3.6.0 has no JoinedStr around a field that is all of an f-string, such as `f"{x}"`."""
        return _joined(self._field(node))

    def _field(self, node: ast.FormattedValue) -> ast.FormattedValue:
        node.value = self.visit(node.value)
        if node.format_spec is not None:
            spec = self.visit(node.format_spec)
            node.format_spec = (
                spec if isinstance(spec, ast.JoinedStr) else _joined(spec)
            )
        return node

    def visit_comprehension(self, node: ast.comprehension) -> ast.AST:
        node.is_async = getattr(node, "is_async", 0)  # new in Python 3.6
        return self.generic_visit(node)

    def visit_arguments(self, node: ast.arguments) -> ast.AST:
        node.posonlyargs = []
        node._fields = ("posonlyargs", *ast.arguments._fields)
        return self.generic_visit(node)

    def visit_Module(self, node: ast.Module) -> ast.AST:
        node.type_ignores = []
        return self.generic_visit(node)


def _joined(node: ast.expr) -> ast.JoinedStr:
    return ast.copy_location(ast.JoinedStr([node]), node)


def as_before_python_3_6(node: ast.Constant) -> ast.expr:
    """What the compiler of Python 3.5 takes in place of a constant."""
    value = node.value
    if value is ...:
        older = ast.Ellipsis()
    elif value is None or isinstance(value, bool):
        older = ast.NameConstant(value)
    elif isinstance(value, str):
        older = ast.Str(value)
    elif isinstance(value, bytes):
        older = ast.Bytes(value)
    else:
        older = ast.Num(value)
    return ast.copy_location(older, node)


def _constant(node: ast.expr, value: object) -> ast.Constant:
    constant = ast.copy_location(ast.Constant(value), node)
    constant.kind = None
    return constant


class _Positions:
    def __init__(self, text: str, mode: str) -> None:
        self.source = TextPositions(text)
        try:
            self.tokens = tokens_of(text)
        except (tokenize.TokenError, SyntaxError) as error:
            raise ValueError("the tokens of the file cannot be established") from error
        # Python ignores the declared encoding of a text that is decoded already, and `parser` does not.
        head = end_of_match(_FIRST_TWO_LINES, text, 0)
        text = _CODING_COMMENT.sub(" ", text[:head]) + text[head:]
        parse = parser.expr if mode == "eval" else parser.suite
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            concrete = parse(text).totuple()
        self.count = 0
        self.root = self._simplified(concrete)
        if self.count != len(self.tokens):
            raise ValueError("the tokens of the file cannot be established")

    def _simplified(self, concrete: tuple[Any, ...]) -> _Tree | None:
        while len(concrete) == 2 and isinstance(concrete[1], tuple):
            concrete = concrete[1]
        if isinstance(concrete[1], str):
            if is_layout(concrete[0]):
                return None
            index = self.count
            self.count += 1
            tokens = self.tokens[index : index + 1]
            if [t.string.replace("\r\n", "\n") for t in tokens] != [
                as_tokenized(concrete[1])
            ]:
                raise ValueError("the tokens of the file cannot be established")
            return _Tree("", (), index, index, concrete[1])
        parts = [p for p in map(self._simplified, concrete[1:]) if p is not None]
        if len(parts) < 2:
            return parts[0] if parts else None
        first, last = parts[0], parts[-1]
        rule = _SYMBOLS[concrete[0]]
        return _Tree(rule, parts, first.first, last.last, first.string)

    def set_on(self, tree: ast.AST) -> None:
        if isinstance(tree, ast.Expression):
            self.expression(tree.body, self.root)
        else:
            self.statements(tree.body, self.root)

    def place(self, node: _Node, first: int, last: int) -> None:
        start, end = self.tokens[first].start, self.tokens[last].end
        node.lineno, node.col_offset = self._utf8(start)
        node.end_lineno, node.end_col_offset = self._utf8(end)

    def _utf8(self, position: tuple[int, int]) -> tuple[int, int]:
        line, column = position
        offset = self.source.line_starts[line - 1] + column
        return line, self.source.utf8_column_of(line, offset)

    # Statements

    def statements(self, nodes: list[ast.stmt], tree: _Tree | None) -> None:
        self.each(self.statement, nodes, _statements_of(tree))

    def each(
        self,
        place: Callable[[_AnyNode, _Tree], None],
        nodes: Iterable[_AnyNode],
        trees: Iterable[_Tree],
    ) -> None:
        nodes, trees = list(nodes), list(trees)
        if len(nodes) != len(trees):
            where = f" on line {self.tokens[trees[0].first].start[0]}" if trees else ""
            raise ValueError(
                f"the positions{where} cannot be established; Python 3.8 and later give them"
            )
        for node, tree in zip(nodes, trees):
            place(node, tree)

    def statement(self, node: ast.stmt, tree: _Tree) -> None:
        if tree.rule == "decorated":
            decorators, tree = tree.parts
            self.each(
                self.decorator,
                node.decorator_list,
                decorators.parts if decorators.rule == "decorators" else [decorators],
            )
        self.place(node, tree.first, tree.last)
        if tree.rule in ("async_stmt", "async_funcdef"):
            tree = tree.parts[1]
        method = getattr(self, f"visit_{type(node).__name__}", None)
        if method is not None:
            method(node, tree)

    def decorator(self, node: ast.expr, tree: _Tree) -> None:
        name = tree.parts[1]
        if len(tree.parts) > 2:
            self.place(node, name.first, tree.last)
            arguments = tree.parts[3] if len(tree.parts) == 5 else None
            self.arguments_of_call(node.args, node.keywords, arguments, tree.parts[2:])
            node = node.func
        last = name.last
        while isinstance(node, ast.Attribute):
            self.place(node, name.first, last)
            node, last = node.value, last - 2
        self.name(node, name.first)
        if last != name.first:
            raise self.unexplained(name)

    def visit_FunctionDef(self, node: ast.FunctionDef, tree: _Tree) -> None:
        parameters = tree.parts[2]
        self.parameters(
            node.args, parameters.parts[1] if len(parameters.parts) == 3 else None
        )
        if node.returns is not None:
            self.expression(node.returns, tree.parts[4])
        self.statements(node.body, tree.parts[-1])

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef, tree: _Tree) -> None:
        arguments = tree.parts[3] if len(tree.parts) == 7 else None
        self.arguments_of_call(node.bases, node.keywords, arguments, ())
        self.statements(node.body, tree.parts[-1])

    def visit_Return(self, node: ast.Return, tree: _Tree) -> None:
        if node.value is not None:
            self.expression(node.value, tree.parts[1])

    def visit_Delete(self, node: ast.Delete, tree: _Tree) -> None:
        self.each(self.expression, node.targets, _items(tree.parts[1], "exprlist"))

    def visit_Expr(self, node: ast.Expr, tree: _Tree) -> None:
        self.expression(node.value, tree)

    def visit_Assign(self, node: ast.Assign, tree: _Tree) -> None:
        self.each(self.expression, [*node.targets, node.value], tree.parts[::2])

    def visit_AugAssign(self, node: ast.AugAssign, tree: _Tree) -> None:
        self.each(self.expression, [node.target, node.value], tree.parts[::2])

    def visit_AnnAssign(self, node: ast.AnnAssign, tree: _Tree) -> None:
        target, annotation = tree.parts
        self.expression(node.target, target)
        values = [node.annotation, *([node.value] if node.value else [])]
        self.each(self.expression, values, annotation.parts[1::2])

    def visit_Raise(self, node: ast.Raise, tree: _Tree) -> None:
        values = [value for value in (node.exc, node.cause) if value is not None]
        self.each(self.expression, values, tree.parts[1::2])

    def visit_Assert(self, node: ast.Assert, tree: _Tree) -> None:
        values = [node.test, *([node.msg] if node.msg else [])]
        self.each(self.expression, values, tree.parts[1::2])

    def visit_For(self, node: ast.For, tree: _Tree) -> None:
        self.expression(node.target, tree.parts[1])
        self.expression(node.iter, tree.parts[3])
        self.statements(node.body, tree.parts[5])
        self.statements(node.orelse, tree.parts[8] if len(tree.parts) > 6 else None)

    visit_AsyncFor = visit_For

    def visit_While(self, node: ast.While, tree: _Tree) -> None:
        self.expression(node.test, tree.parts[1])
        self.statements(node.body, tree.parts[3])
        self.statements(node.orelse, tree.parts[6] if len(tree.parts) > 4 else None)

    def visit_If(self, node: ast.If, tree: _Tree) -> None:
        parts = tree.parts
        while True:
            self.expression(node.test, parts[1])
            self.statements(node.body, parts[3])
            parts = parts[4:]
            if not parts or parts[0].string != "elif":
                break
            if len(node.orelse) != 1 or not isinstance(node.orelse[0], ast.If):
                raise self.unexplained(parts[0])
            node = node.orelse[0]
            self.place(node, parts[0].first, tree.last)
        self.statements(node.orelse, parts[2] if parts else None)

    def visit_With(self, node: ast.With, tree: _Tree) -> None:
        self.each(self.with_item, node.items, tree.parts[1:-2:2])
        self.statements(node.body, tree.parts[-1])

    visit_AsyncWith = visit_With

    def with_item(self, node: ast.withitem, tree: _Tree) -> None:
        if node.optional_vars is None:
            self.expression(node.context_expr, tree)
        else:
            self.expression(node.context_expr, tree.parts[0])
            self.expression(node.optional_vars, tree.parts[2])

    def visit_Try(self, node: ast.Try, tree: _Tree) -> None:
        self.statements(node.body, tree.parts[2])
        handlers = iter(node.handlers)
        for clause, body in zip(tree.parts[3::3], tree.parts[5::3]):
            if clause.string == "except":
                handler = next(handlers, None)
                if handler is None:
                    raise self.unexplained(clause)
                self.place(handler, clause.first, body.last)
                if handler.type is not None:
                    self.expression(handler.type, clause.parts[1])
                self.statements(handler.body, body)
            else:
                is_else = clause.string == "else"
                self.statements(node.orelse if is_else else node.finalbody, body)

    # Expressions

    def expression(self, node: ast.expr, tree: _Tree) -> None:
        while tree.rule == "atom" and tree.string == "(" and len(tree.parts) == 3:
            if tree.parts[1].rule == "testlist_comp":
                break
            tree = tree.parts[1]
        if tree.rule in _BINARY:
            self.binary(node, tree)
        elif tree.rule == "atom_expr":
            self.trailers(node, tree)
        else:
            self.place(node, tree.first, tree.last)
            getattr(self, f"visit_{type(node).__name__}")(node, tree)

    def unexplained(self, tree: _Tree) -> ValueError:
        line = self.tokens[tree.first].start[0]
        return ValueError(
            f"the positions on line {line} cannot be established; Python 3.8 and later give them"
        )

    def name(self, node: ast.expr, index: int) -> None:
        self.place(node, index, index)
        start = self.source.offset_of(node.lineno, node.col_offset)
        end = self.source.offset_of(node.end_lineno, node.end_col_offset)
        string = self.source.text[start:end]
        if not isinstance(node, ast.Name) or (
            node.id != unicodedata.normalize("NFKC", string)
        ):
            raise ValueError(
                f"the positions of the names on line {node.lineno} cannot be established; "
                "Python 3.8 and later give them"
            )

    def visit_Name(self, node: ast.Name, tree: _Tree) -> None:
        if tree.rule:
            raise self.unexplained(tree)
        self.name(node, tree.first)

    def visit_Constant(self, node: ast.Constant, tree: _Tree) -> None:
        if tree.rule not in ("", "atom"):
            raise self.unexplained(tree)
        if isinstance(node.value, str) and tree.string[0] == "u":
            node.kind = "u"

    def visit_JoinedStr(self, node: ast.JoinedStr, tree: _Tree) -> None:
        """The expressions in it get their positions from `f_string_positions`."""
        for value in node.values:
            self.place(value, tree.first, tree.last)
            if isinstance(value, ast.Constant):
                self.visit_Constant(value, tree)
            elif value.format_spec is not None:
                self.expression(value.format_spec, tree)

    def binary(self, node: ast.expr, tree: _Tree) -> None:
        for index in range(len(tree.parts) - 1, 0, -2):
            if not isinstance(node, ast.BinOp):
                raise self.unexplained(tree)
            self.place(node, tree.first, tree.parts[index].last)
            self.expression(node.right, tree.parts[index])
            node = node.left
        self.expression(node, tree.parts[0])

    def trailers(self, node: ast.expr, tree: _Tree) -> None:
        parts = tree.parts
        if isinstance(node, ast.Await) and parts[0].string == "await":
            self.place(node, tree.first, tree.last)
            node, parts = node.value, parts[1:]
        for trailer in reversed(parts[1:]):
            self.place(node, parts[0].first, trailer.last)
            inner = trailer.parts[1] if len(trailer.parts) == 3 else None
            if trailer.string == "." and isinstance(node, ast.Attribute):
                node = node.value
            elif trailer.string == "(" and isinstance(node, ast.Call):
                self.arguments_of_call(node.args, node.keywords, inner, trailer.parts)
                node = node.func
            elif trailer.string == "[" and isinstance(node, ast.Subscript):
                self.index(node.slice, inner)
                node = node.value
            else:
                raise self.unexplained(trailer)
        self.expression(node, parts[0])

    def index(self, node: ast.slice, tree: _Tree) -> None:
        if isinstance(node, ast.Index):
            if tree.rule == "subscriptlist":
                self.place(node.value, tree.first, tree.last)
                self.each(self.expression, node.value.elts, tree.parts[::2])
            else:
                self.expression(node.value, tree)
        elif isinstance(node, ast.ExtSlice):
            self.each(self.index, node.dims, _items(tree, "subscriptlist"))
        else:
            parts = _items(tree, "subscript", step=1)
            if parts[-1].rule == "sliceop":
                parts = [*parts[:-1], *parts[-1].parts]
            values = [node.lower, node.upper, node.step]
            self.each(
                self.expression,
                [value for value in values if value is not None],
                [part for part in parts if part.rule or part.string != ":"],
            )

    def arguments_of_call(
        self,
        positional: list[ast.expr],
        keywords: list[ast.keyword],
        tree: _Tree | None,
        parentheses: Sequence[_Tree],
    ) -> None:
        arguments = [] if tree is None else _items(tree, "arglist")
        named = [a for a in arguments if _is_keyword(a)]
        others = [a for a in arguments if not _is_keyword(a)]
        self.each(
            self.expression, [k.value for k in keywords], [a.parts[-1] for a in named]
        )
        self.each(self.expression, positional, others)
        if parentheses and len(arguments) == 1 and _is_generator(arguments[0]):
            self.place(positional[0], parentheses[0].first, parentheses[-1].last)

    def parameters(self, node: ast.arguments, tree: _Tree | None) -> None:
        parts = []
        if tree is not None:
            is_list = tree.rule in ("typedargslist", "varargslist")
            parts = list(tree.parts if is_list else [tree])
        names: list[_Tree] = []
        names_after_star: list[_Tree] = []
        defaults: list[_Tree] = []
        star: list[_Tree] = []
        double_star: list[_Tree] = []
        found = names
        while parts:
            part = parts.pop(0)
            if part.rule or part.string not in ("*", "**", "=", ","):
                found.append(part)
            elif part.string == "=":
                defaults.append(parts.pop(0))
            elif part.string == "**":
                double_star.append(parts.pop(0))
            elif part.string == "*":
                found = names_after_star
                if parts and (parts[0].rule or parts[0].string != ","):
                    star.append(parts.pop(0))
        self.each(self.parameter, node.args, names)
        self.each(self.parameter, node.kwonlyargs, names_after_star)
        self.each(self.parameter, [node.vararg] if node.vararg else [], star)
        self.each(self.parameter, [node.kwarg] if node.kwarg else [], double_star)
        values = [*node.defaults, *(d for d in node.kw_defaults if d is not None)]
        self.each(self.expression, values, defaults)
        for parameter in node.kwonlyargs:
            if parameter.annotation is not None:
                # As Python 3.8 does, which `syntax_trees` corrects.
                parameter.end_lineno = parameter.lineno
                name = self.source.offset_of(parameter.lineno, parameter.col_offset)
                name = end_of_match(re.compile(r"\w+"), self.source.text, name)
                parameter.end_col_offset = self.source.utf8_column_of(
                    parameter.lineno, name
                )

    def parameter(self, node: ast.arg, tree: _Tree) -> None:
        self.place(node, tree.first, tree.last)
        if node.annotation is not None:
            self.expression(node.annotation, tree.parts[2])

    def visit_Lambda(self, node: ast.Lambda, tree: _Tree) -> None:
        self.parameters(node.args, tree.parts[1] if len(tree.parts) == 4 else None)
        self.expression(node.body, tree.parts[-1])

    def visit_IfExp(self, node: ast.IfExp, tree: _Tree) -> None:
        values = [node.body, node.test, node.orelse]
        self.each(self.expression, values, tree.parts[::2])

    def visit_BoolOp(self, node: ast.BoolOp, tree: _Tree) -> None:
        self.each(self.expression, node.values, tree.parts[::2])

    def visit_Compare(self, node: ast.Compare, tree: _Tree) -> None:
        self.each(self.expression, [node.left, *node.comparators], tree.parts[::2])

    def visit_UnaryOp(self, node: ast.UnaryOp, tree: _Tree) -> None:
        self.expression(node.operand, tree.parts[1])

    def visit_Starred(self, node: ast.Starred, tree: _Tree) -> None:
        self.expression(node.value, tree.parts[1])

    def visit_Yield(self, node: ast.Yield, tree: _Tree) -> None:
        if node.value is not None:
            self.expression(node.value, tree.parts[1])

    def visit_YieldFrom(self, node: ast.YieldFrom, tree: _Tree) -> None:
        self.expression(node.value, tree.parts[1].parts[1])

    def visit_Tuple(self, node: ast.Tuple, tree: _Tree) -> None:
        if tree.rule == "atom":
            self.elements(node.elts, tree)
        else:
            self.each(self.expression, node.elts, tree.parts[::2])

    def visit_List(self, node: ast.List, tree: _Tree) -> None:
        self.elements(node.elts, tree)

    visit_Set = visit_List

    def elements(self, nodes: list[ast.expr], tree: _Tree) -> None:
        inner = tree.parts[1:-1]
        rules = ("testlist_comp", "dictorsetmaker")
        self.each(self.expression, nodes, _items(inner[0], *rules) if inner else [])

    def visit_ListComp(self, node: ast.ListComp, tree: _Tree) -> None:
        if tree.rule == "atom":
            tree = tree.parts[1]
        element, clauses = tree.parts
        self.expression(node.elt, element)
        self.clauses(node.generators, clauses)

    visit_SetComp = visit_GeneratorExp = visit_ListComp

    def visit_DictComp(self, node: ast.DictComp, tree: _Tree) -> None:
        key, _, value, clauses = tree.parts[1].parts
        self.expression(node.key, key)
        self.expression(node.value, value)
        self.clauses(node.generators, clauses)

    def visit_Dict(self, node: ast.Dict, tree: _Tree) -> None:
        inner = tree.parts[1].parts if len(tree.parts) == 3 else ()
        expressions = [
            expression
            for item in zip(node.keys, node.values)
            for expression in item
            if expression is not None
        ]
        separators = (":", ",", "**")
        self.each(
            self.expression,
            expressions,
            [part for part in inner if part.rule or part.string not in separators],
        )

    def clauses(self, nodes: list[ast.comprehension], tree: _Tree | None) -> None:
        for node in nodes:
            if tree is None or tree.rule not in ("comp_for", "sync_comp_for"):
                raise ValueError("the positions in a comprehension are not explained")
            parts = tree.parts
            if parts[0].string == "async":
                # Python 3.7 has the rest in a rule of its own.
                parts = parts[1].parts if len(parts) == 2 else parts[1:]
            self.expression(node.target, parts[1])
            self.expression(node.iter, parts[3])
            tree = parts[4] if len(parts) == 5 else None
            for condition in node.ifs:
                if tree is None or tree.rule != "comp_if":
                    raise ValueError(
                        "the positions in a comprehension are not explained"
                    )
                self.expression(condition, tree.parts[1])
                tree = tree.parts[2] if len(tree.parts) == 3 else None
        if tree is not None:
            raise self.unexplained(tree)


def _statements_of(tree: _Tree | None) -> list[_Tree]:
    if tree is None:
        return []
    if tree.rule in ("file_input", "suite", "simple_stmt"):
        return [
            statement
            for part in tree.parts
            if part.rule or part.string != ";"
            for statement in _statements_of(part)
        ]
    return [tree]


def _items(tree: _Tree, *rules: str, step: int = 2) -> Sequence[_Tree]:
    return tree.parts[::step] if tree.rule in rules else [tree]


def _is_keyword(argument: _Tree) -> bool:
    return argument.rule == "argument" and (
        argument.string == "**" or argument.parts[1].string == "="
    )


def _is_generator(argument: _Tree) -> bool:
    return argument.rule == "argument" and (
        argument.parts[1].rule in ("comp_for", "sync_comp_for")
    )
