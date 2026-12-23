"""The classes of `ast` for the match statement, which is new in Python 3.10."""

import ast


class _InNoSyntaxTree(ast.AST):
    """Before Python 3.10, no node is an instance of these classes."""


Match = getattr(ast, "Match", _InNoSyntaxTree)
match_case = getattr(ast, "match_case", _InNoSyntaxTree)
pattern = getattr(ast, "pattern", _InNoSyntaxTree)
MatchAs = getattr(ast, "MatchAs", _InNoSyntaxTree)
MatchClass = getattr(ast, "MatchClass", _InNoSyntaxTree)
MatchMapping = getattr(ast, "MatchMapping", _InNoSyntaxTree)
MatchStar = getattr(ast, "MatchStar", _InNoSyntaxTree)
