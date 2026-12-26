"""The classes of `ast` for syntax that the oldest supported Python does not have."""

import ast


class _InNoSyntaxTree(ast.AST):
    """No node is an instance of this class, which stands for those that the running Python does not have."""


# New in Python 3.8:
NamedExpr = getattr(ast, "NamedExpr", _InNoSyntaxTree)

# New in Python 3.10:
Match = getattr(ast, "Match", _InNoSyntaxTree)
match_case = getattr(ast, "match_case", _InNoSyntaxTree)
pattern = getattr(ast, "pattern", _InNoSyntaxTree)
MatchAs = getattr(ast, "MatchAs", _InNoSyntaxTree)
MatchClass = getattr(ast, "MatchClass", _InNoSyntaxTree)
MatchMapping = getattr(ast, "MatchMapping", _InNoSyntaxTree)
MatchSingleton = getattr(ast, "MatchSingleton", _InNoSyntaxTree)
MatchStar = getattr(ast, "MatchStar", _InNoSyntaxTree)

# New in Python 3.14:
Interpolation = getattr(ast, "Interpolation", _InNoSyntaxTree)
