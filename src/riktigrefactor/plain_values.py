"""Expressions whose value is certainly of an immutable builtin type, so that nothing happens when it is freed."""

from __future__ import annotations

import ast
from collections.abc import Callable

from riktigrefactor.literals import is_immutable_literal

_COMPARISONS_GIVING_BOOL = (ast.Is, ast.IsNot, ast.In, ast.NotIn)


def is_plain_value(node: ast.expr, is_plain_name: Callable[[ast.Name], bool]) -> bool:
    """A number, string, bytes, bool, None, `...`, or a tuple of these; never an object of a class that may have
    `__del__`, such as a subclass of `str`.
    """

    def is_plain(inner: ast.expr) -> bool:
        return is_plain_value(inner, is_plain_name)

    if is_immutable_literal(node):
        return True
    if isinstance(node, ast.Name):
        return is_plain_name(node)
    if isinstance(node, ast.Tuple):
        return all(is_plain(element) for element in node.elts)
    if isinstance(node, ast.JoinedStr):
        # A single field gives what __format__ returned, which can be of a subclass of str.
        return len(node.values) != 1 or isinstance(node.values[0], ast.Constant)
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, ast.Not) or is_plain(node.operand)
    if isinstance(node, ast.BinOp):
        return is_plain(node.left) and is_plain(node.right)
    if isinstance(node, ast.BoolOp):
        return all(is_plain(value) for value in node.values)
    if isinstance(node, ast.IfExp):
        return is_plain(node.body) and is_plain(node.orelse)
    if isinstance(node, ast.Compare):
        return (
            len(node.ops) == 1 and isinstance(node.ops[0], _COMPARISONS_GIVING_BOOL)
        ) or all(is_plain(operand) for operand in (node.left, *node.comparators))
    return False
