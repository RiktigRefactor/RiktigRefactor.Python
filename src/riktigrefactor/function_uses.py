"""Uses of a function as a value that cannot call it, so that changing its parameters does not matter to them."""

from __future__ import annotations

import ast

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_ATTRIBUTES_THAT_ARE_TEXT = {"__doc__", "__module__", "__name__", "__qualname__"}
_INSPECT = Symbol(SymbolKind.EXTERNAL, "inspect", (), "")
_SIGNATURE = Symbol(SymbolKind.EXTERNAL, "inspect", (), "signature")


def only_describes_the_function(
    context: AnalyzedWorkspace, file: SourceFile, function: ast.AST
) -> bool:
    """`inspect.signature(f)`, whose result holds the parameters and not the function, and `f.__name__`, which is text.

    That the parameters look different is a limitation (see docs/limitations.md).
    """
    parent = context.parents.of(file, function)
    if isinstance(parent, ast.Attribute) and parent.value is function:
        return (
            isinstance(parent.ctx, ast.Load)
            and parent.attr in _ATTRIBUTES_THAT_ARE_TEXT
        )
    return (
        isinstance(parent, ast.Call)
        and parent.args == [function]
        and not parent.keywords
        and _is_inspect_signature(context, file, parent.func)
    )


def _is_inspect_signature(
    context: AnalyzedWorkspace, file: SourceFile, callee: ast.expr
) -> bool:
    meanings = context.bindings.meanings
    if isinstance(callee, ast.Attribute):
        return (
            callee.attr == "signature"
            and meanings.of_expression(file, callee.value).certain == _INSPECT
        )
    return meanings.of_expression(file, callee).certain == _SIGNATURE
