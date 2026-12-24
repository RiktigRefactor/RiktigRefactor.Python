"""What else depends on the parameters of a function besides its calls: uses of it as a value that cannot call it, and the
annotations of its parameters.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.frames_of_python import dotted_path_of
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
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


def annotation_only_reads_names(
    context: AnalyzedWorkspace, file: SourceFile, annotation: ast.expr
) -> bool:
    """Whether evaluating the annotation, where the `def` runs, runs no code of the program, so that leaving it out is
    seen only by reflection: names, and what builtin and standard types make of them, such as `list[int] | None`.
    """
    if isinstance(annotation, ast.Constant):
        return True
    if isinstance(annotation, ast.Name) and not _is_imported_lazily(
        context, file, annotation
    ):
        return True
    return all(
        isinstance(node, _PARTS_OF_ANNOTATIONS_OF_KNOWN_TYPES)
        or _is_builtin_or_standard(context, file, node)
        for node in _outermost_paths(annotation)
    )


_PARTS_OF_ANNOTATIONS_OF_KNOWN_TYPES = (
    ast.Subscript,
    ast.BinOp,
    ast.BitOr,
    ast.Tuple,
    ast.List,
    ast.Constant,
    ast.Load,
)


def _is_imported_lazily(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> bool:
    """`lazy import shop`: the first read of the name imports the module."""
    return any(
        getattr(
            context.parents.of(context.file(binding.file), binding.node), "is_lazy", 0
        )
        for occurrence in context.bindings.module_of_file(
            file.path
        ).occurrences_of_node(name)
        for binding in context.bindings.binding_occurrences_of(occurrence.symbol)
    )


def _outermost_paths(node: ast.AST) -> Iterator[ast.AST]:
    """The node and those below it, but not those below a dotted path."""
    yield node
    if not isinstance(node, (ast.Name, ast.Attribute)):
        for child in ast.iter_child_nodes(node):
            yield from _outermost_paths(child)


def _is_builtin_or_standard(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    if isinstance(node, ast.Name):
        symbol = context.bindings.meanings.of_expression(file, node).certain
        if symbol is not None and symbol.kind is SymbolKind.BUILTIN:
            return True
    path = dotted_path_of(context, file, node)  # type: ignore[arg-type]
    return path is not None and path.partition(".")[0] in STANDARD_LIBRARY_MODULES
