"""Whether code outside the workspace could use a declaration, and the warning that a refactoring gives for that.

The specification's "Visible outside the workspace": a refactoring that renames, removes, or moves such a declaration, or
changes its signature, warns and never refuses. The tool does not guess whether the project is a library.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import RefactoringWarning
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Scope,
    ScopeKind,
    Symbol,
    SymbolKind,
    is_dunder_name,
)
from riktigrefactor.workspace import SourceFile

VISIBLE_OUTSIDE_WARNING = "visible-outside-workspace"

_FUNCTION_SCOPES = {ScopeKind.FUNCTION, ScopeKind.LAMBDA, ScopeKind.COMPREHENSION}


def warnings_about(
    context: AnalyzedWorkspace, declaration: Symbol, effect: str
) -> tuple[RefactoringWarning, ...]:
    """The warning for a declaration that is removed, moved, or gets another signature, under any name that it has.

    `effect` says what outside code would see, such as "would not find it there".
    """
    return _warnings(
        context, [declaration, *_names_of(context, declaration)], declaration, effect
    )


def warnings_about_renaming(
    context: AnalyzedWorkspace, symbols: Iterable[Symbol], effect: str
) -> tuple[RefactoringWarning, ...]:
    """As warnings_about, for a declaration and the imports that are renamed with it; an import with another name stays."""
    symbols = sorted(symbols, key=lambda s: (_is_import(context, s), s.module))
    return _warnings(context, symbols, symbols[0], effect) if symbols else ()


def warnings_about_attribute(
    context: AnalyzedWorkspace, class_symbol: Symbol, name: str, effect: str
) -> tuple[RefactoringWarning, ...]:
    """As warnings_about, for an attribute of the objects of a module-level class."""
    for symbol in [class_symbol, *_names_of(context, class_symbol)]:
        path = _path_if_public(context, symbol, [name])
        if path is not None:
            return (_warning(context, class_symbol, path, effect),)
    return ()


def _warnings(
    context: AnalyzedWorkspace,
    symbols: Iterable[Symbol],
    declaration: Symbol,
    effect: str,
) -> tuple[RefactoringWarning, ...]:
    for symbol in symbols:
        path = _path_from_outside(context, symbol)
        if path is not None:
            return (_warning(context, declaration, path, effect),)
    return ()


def _warning(
    context: AnalyzedWorkspace, declaration: Symbol, path: str, effect: str
) -> RefactoringWarning:
    binding = context.bindings.binding_occurrences_of(declaration)[0]
    location = context.file(binding.file).location_of_offsets(
        binding.start_offset, binding.end_offset
    )
    message = f"Code outside the workspace that uses {path} {effect}."
    return RefactoringWarning(VISIBLE_OUTSIDE_WARNING, message, location)


def _names_of(context: AnalyzedWorkspace, declaration: Symbol) -> list[Symbol]:
    """The module globals that imports bind to the declaration."""
    if not declaration.is_module_global:
        return []
    found = {
        occurrence.symbol
        for occurrence in context.bindings.occurrences_with_origin(declaration)
        if occurrence.symbol.is_module_global and occurrence.symbol != declaration
    }
    return sorted(found, key=lambda symbol: (symbol.module, symbol.name))


def _is_import(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    return any(
        binding.role is OccurrenceRole.IMPORT_BINDING
        for binding in context.bindings.binding_occurrences_of(symbol)
    )


def _path_from_outside(context: AnalyzedWorkspace, symbol: Symbol) -> str | None:
    """The dotted path by which outside code could use the symbol, or None; for a parameter, that of its function."""
    bindings = context.bindings.binding_occurrences_of(symbol)
    if symbol.kind is not SymbolKind.BINDING or not bindings:
        return None
    if symbol.is_module_global:
        return _path_if_public(context, symbol, [])
    scope = _scope_that_holds(bindings[0], symbol)
    names = [symbol.name]
    argument = ""
    if bindings[0].role is OccurrenceRole.PARAMETER and scope is not None:
        function = scope.node
        if not _can_be_passed_by_keyword(function, bindings[0].node):
            return None
        names = [getattr(function, "name", "a lambda")]
        argument = f"({symbol.name}=...)"
        scope = scope.parent
    while scope is not None and scope.kind is not ScopeKind.MODULE:
        if scope.kind in _FUNCTION_SCOPES:
            return None
        if scope.kind is ScopeKind.CLASS:
            names.insert(0, scope.class_node.name)
        scope = scope.parent
    outermost = Symbol(SymbolKind.BINDING, symbol.module, (), names[0])
    for holder in [outermost, *_names_of(context, outermost)]:
        path = _path_if_public(context, holder, names[1:])
        if path is not None:
            return path + argument
    return None


def _scope_that_holds(binding: Occurrence, symbol: Symbol) -> Scope | None:
    scope: Scope | None = binding.scope
    while scope is not None and scope.path != symbol.scope:
        scope = scope.parent
    return scope


def _can_be_passed_by_keyword(function: ast.AST, parameter: ast.AST) -> bool:
    arguments = getattr(function, "args", None)
    return isinstance(arguments, ast.arguments) and any(
        parameter is other for other in (*arguments.args, *arguments.kwonlyargs)
    )


def _path_if_public(
    context: AnalyzedWorkspace, module_global: Symbol, members: list[str]
) -> str | None:
    file = context.bindings.modules[module_global.module].file
    module = file.module_name or file.module_key
    names = [module_global.name, *members]
    is_listed = module_global.name in _names_in_dunder_all(file)
    parts = members if is_listed else [*module.split("."), *names]
    if any(part.startswith("_") and not is_dunder_name(part) for part in parts):
        return None
    return ".".join([module, *names])


def _names_in_dunder_all(file: SourceFile) -> set[str]:
    """Every string in a statement of the module that mentions `__all__`."""
    if "__all__" not in file.text:
        return set()
    return {
        node.value
        for statement in file.tree.body
        if any(
            isinstance(node, ast.Name) and node.id == "__all__"
            for node in ast.walk(statement)
        )
        for node in ast.walk(statement)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
