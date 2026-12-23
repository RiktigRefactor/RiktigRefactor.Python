"""The classes that syntax trees of the running Python are made of."""

from __future__ import annotations

import ast

MATCH_NODES = {
    "Match",
    "MatchAs",
    "MatchClass",
    "MatchMapping",
    "MatchOr",
    "MatchSequence",
    "MatchSingleton",
    "MatchStar",
    "MatchValue",
    "match_case",
}
"""New in Python 3.10."""
NODES_NEW_IN_PYTHON_3_6 = {"AnnAssign", "Constant", "FormattedValue", "JoinedStr"}
NODES_NEW_IN_PYTHON_3_8 = {"FunctionType", "NamedExpr", "TypeIgnore"}


def concrete_node_classes() -> list[type[ast.AST]]:
    """Every class of syntax tree node in the running Python, except the base classes and the deprecated ones."""
    classes = [
        c for c in vars(ast).values() if isinstance(c, type) and issubclass(c, ast.AST)
    ]
    deprecated = {
        "AugLoad",
        "AugStore",
        "Bytes",
        "Ellipsis",
        "ExtSlice",
        "Index",
        "NameConstant",
        "Num",
        "Param",
        "Str",
        "Suite",
        "slice",
    }
    return [
        c
        for c in classes
        if c is not ast.AST
        and c.__name__ not in deprecated
        and not (c.__subclasses__() and c.__base__ is ast.AST)
    ]


def names_of_concrete_node_classes() -> set[str]:
    return {c.__name__ for c in concrete_node_classes()}
