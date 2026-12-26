"""The classes of `ast` for syntax that the oldest supported Python does not have."""

import ast
import sys


class _InNoSyntaxTree(ast.AST):
    """No node is an instance of this class, which stands for those that the running Python does not have."""


if sys.version_info >= (3, 8):
    NamedExpr = ast.NamedExpr
else:
    NamedExpr = _InNoSyntaxTree

if sys.version_info >= (3, 10):
    Match = ast.Match
    match_case = ast.match_case
    pattern = ast.pattern
    MatchAs = ast.MatchAs
    MatchClass = ast.MatchClass
    MatchMapping = ast.MatchMapping
    MatchSingleton = ast.MatchSingleton
    MatchStar = ast.MatchStar
else:
    Match = _InNoSyntaxTree
    match_case = _InNoSyntaxTree
    pattern = _InNoSyntaxTree
    MatchAs = _InNoSyntaxTree
    MatchClass = _InNoSyntaxTree
    MatchMapping = _InNoSyntaxTree
    MatchSingleton = _InNoSyntaxTree
    MatchStar = _InNoSyntaxTree

if sys.version_info >= (3, 11):
    TryStar = ast.TryStar
else:
    TryStar = _InNoSyntaxTree

if sys.version_info >= (3, 14):
    Interpolation = ast.Interpolation
else:
    Interpolation = _InNoSyntaxTree
