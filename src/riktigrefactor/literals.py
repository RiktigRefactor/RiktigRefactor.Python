"""Literals of immutable types, which are equal wherever they are written; whether two of them are one object is a
limitation (see "Object identity of equal literals" in the specification's limitations.md).
"""

from __future__ import annotations

import ast


def is_immutable_literal(node: ast.AST) -> bool:
    """A number, string, bytes, True, False, None, `...`, a signed number, or a tuple of these."""
    if isinstance(node, ast.Tuple):
        return all(is_immutable_literal(element) for element in node.elts)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return isinstance(node.operand, ast.Constant) and type(node.operand.value) in (
            int,
            float,
            complex,
        )
    return isinstance(node, ast.Constant)
