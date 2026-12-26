"""The code that a function runs itself, apart from the bodies of the functions and classes in it."""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def nodes_of_the_scope(nodes: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """The nodes and what is in them, without the bodies of nested functions, classes, and lambdas.

    The headers of these belong to the scope: its code runs their decorators, default values, annotations, base classes
    and keywords, so a `yield` there makes a generator of the function around them.
    """
    for node in nodes:
        yield node
        yield from nodes_of_the_scope(children_in_the_scope(node))


def children_in_the_scope(node: ast.AST) -> list[ast.AST]:
    """The children, without the body of a function, class, or lambda."""
    if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
        in_body = {id(statement) for statement in node.body}
        return [
            child for child in ast.iter_child_nodes(node) if id(child) not in in_body
        ]
    if isinstance(node, ast.Lambda):
        return [node.args]
    return list(ast.iter_child_nodes(node))
