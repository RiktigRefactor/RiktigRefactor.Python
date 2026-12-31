"""Whether the names in a class body are looked up in a plain dict.

A metaclass can have `__prepare__`, which makes the mapping that the class body runs in. Such a mapping can answer a name
by its spelling, also one that would otherwise be found outside the class.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_in_strings import global_may_be_rebound
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Scope,
    ScopeKind,
    Symbol,
    SymbolKind,
)
from riktigrefactor.standard_object import TYPE, StandardObject
from riktigrefactor.target_python import Target
from riktigrefactor.workspace import SourceFile

_STANDARD_METACLASSES_WITH_A_MAPPING_THAT_ONLY_WATCHES_ASSIGNMENTS = {
    ("enum", "EnumType"),
    ("enum", "EnumMeta"),
}
_FUNCTIONS_THAT_MAKE_OR_STAND_FOR_PLAIN_CLASSES = {
    ("collections", "namedtuple"),
    ("typing", "NamedTuple"),
    ("typing", "TypedDict"),
}
_SCOPES_THAT_SEE_THE_CLASS_AROUND_THEM = {
    ScopeKind.ANNOTATION,
    ScopeKind.TYPE_PARAMETERS,
    ScopeKind.TYPE_ALIAS_VALUE,
}


def lookup_in_a_class_that_may_not_be_plain(
    context: AnalyzedWorkspace, occurrences: Iterable[Occurrence]
) -> Location | None:
    """The first of the names that a class body looks up, where a metaclass may answer it by its spelling."""
    for occurrence in occurrences:
        if occurrence.role not in (
            OccurrenceRole.READ,
            OccurrenceRole.AUGMENTED_WRITE,
            OccurrenceRole.DELETE,
        ):
            continue
        scope: Scope | None = occurrence.scope
        while (
            scope is not None and scope.kind in _SCOPES_THAT_SEE_THE_CLASS_AROUND_THEM
        ):
            scope = scope.parent
        if scope is None or scope.kind is not ScopeKind.CLASS:
            continue
        file = context.file(occurrence.file)
        if not has_plain_namespace(context, file, scope.class_node):
            return file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
    return None


def attribute_set_later_that_an_annotation_may_find(
    context: AnalyzedWorkspace, occurrences: Iterable[Occurrence], names: set[str]
) -> Location | None:
    """Where the workspace sets an attribute with one of the names, when an annotation, type alias, or type parameter in
    a class reads one of the occurrences: it looks in the class first, when it is evaluated, and so finds what a
    decorator, `__init_subclass__`, or later code has set on the class by then. What sets the attribute on is not
    followed, so any object counts.
    """
    if not any(
        occurrence.scope.kind in _SCOPES_THAT_SEE_THE_CLASS_AROUND_THEM
        and any(
            scope.kind is ScopeKind.CLASS
            for scope in occurrence.scope.enclosing_scopes()
        )
        for occurrence in occurrences
    ):
        return None
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr in names
                and not isinstance(node.ctx, ast.Load)
            ):
                return file.location_of_node(node)
    return None


NAMES_THAT_AN_ENUM_BODY_HAS = frozenset({"_generate_next_value_"})
"""What the mapping of an `Enum` body holds before the body runs, so a read of it there does not reach a global."""


def lookup_in_a_class_that_may_be_an_enum(
    context: AnalyzedWorkspace, occurrences: Iterable[Occurrence]
) -> Location | None:
    """The first of the names that the body of a class with a base class looks up; any base class may be an `Enum`."""
    for occurrence in occurrences:
        scope: Scope | None = occurrence.scope
        while (
            scope is not None and scope.kind in _SCOPES_THAT_SEE_THE_CLASS_AROUND_THEM
        ):
            scope = scope.parent
        if scope is None or scope.kind is not ScopeKind.CLASS:
            continue
        if scope.class_node.bases or scope.class_node.keywords:
            return context.file(occurrence.file).location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
    return None


def has_plain_namespace(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> bool:
    if sets_prepare_from_outside(context):
        return False
    return _has_plain_namespace(context, file, class_node, set())


def sets_prepare_from_outside(context: AnalyzedWorkspace) -> bool:
    """`Meta.__prepare__ = ...`, or the name in a string, as for `setattr`."""
    return any(
        (isinstance(node, ast.Constant) and node.value == "__prepare__")
        or (
            isinstance(node, ast.Attribute)
            and node.attr == "__prepare__"
            and isinstance(node.ctx, ast.Store)
        )
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
    )


def _has_plain_namespace(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    seen: set[int],
) -> bool:
    if id(class_node) in seen:
        return False
    seen = {*seen, id(class_node)}
    for keyword in class_node.keywords:
        if keyword.arg is None:
            return False
        if keyword.arg == "metaclass" and not _is_plain_metaclass(
            context, file, keyword.value, seen
        ):
            return False
    return all(_is_plain_base(context, file, base, seen) for base in class_node.bases)


def _is_plain_base(
    context: AnalyzedWorkspace, file: SourceFile, base: ast.expr, seen: set[int]
) -> bool:
    if isinstance(base, ast.Subscript):
        base = base.value
    origin = origin_of_expression(
        context, file, base.func if isinstance(base, ast.Call) else base
    )
    if origin is None:
        return False
    if (
        origin.kind is SymbolKind.EXTERNAL
        and (origin.module, origin.name)
        in _FUNCTIONS_THAT_MAKE_OR_STAND_FOR_PLAIN_CLASSES
    ):
        return True
    if isinstance(base, ast.Call):
        return False
    definition = _definition_of(context, origin)
    if definition is not None:
        return _has_plain_namespace(context, *definition, seen)
    found = standard_object(context, origin)
    target = context.workspace.target
    return (
        found is not None
        and found.is_class
        and is_plain_standard_metaclass(target, target.metaclass_of(found))
    )


def _is_plain_metaclass(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr, seen: set[int]
) -> bool:
    origin = origin_of_expression(context, file, node)
    if origin is None:
        return False
    definition = _definition_of(context, origin)
    if definition is None:
        found = standard_object(context, origin)
        target = context.workspace.target
        return (
            found is not None
            and found.is_class
            and target.is_subclass(found, TYPE)
            and is_plain_standard_metaclass(target, found)
        )
    metaclass_file, metaclass = definition
    if id(metaclass) in seen:
        return False
    scope = context.bindings.module_of_file(metaclass_file.path).scope_of(metaclass)
    if (
        scope is None
        or "__prepare__" in scope.bound_names
        or metaclass.keywords
        or metaclass.decorator_list
    ):
        return False
    return bool(metaclass.bases) and all(
        _is_plain_metaclass(context, metaclass_file, base, {*seen, id(metaclass)})
        for base in metaclass.bases
    )


def is_plain_standard_metaclass(target: Target, metaclass: StandardObject) -> bool:
    if (
        metaclass.module,
        metaclass.name,
    ) in _STANDARD_METACLASSES_WITH_A_MAPPING_THAT_ONLY_WATCHES_ASSIGNMENTS:
        return True
    return all(
        "__prepare__" not in target.names_in_class_body(parent)
        for parent in target.mro_of(metaclass)
        if parent != TYPE
    )


def origin_of_expression(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> Symbol | None:
    """What the name or dotted path certainly is; an ATTRIBUTE symbol for an attribute of an unknown object, else None."""
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return None
    certain = context.bindings.meanings.of_expression(file, node).certain
    if certain is not None or isinstance(node, ast.Name):
        return certain
    owner = origin_of_expression(context, file, node.value)
    if owner is not None and owner.kind is SymbolKind.EXTERNAL:
        return Symbol(
            SymbolKind.EXTERNAL,
            owner.module,
            (),
            f"{owner.name}.{node.attr}".lstrip("."),
        )
    [occurrence] = context.bindings.module_of_file(file.path).occurrences_of_node(node)
    return (
        occurrence.symbol
        if occurrence.symbol.kind is SymbolKind.ATTRIBUTE
        and not occurrence.alternatives
        else None
    )


def _definition_of(
    context: AnalyzedWorkspace, origin: Symbol
) -> tuple[SourceFile, ast.ClassDef] | None:
    bindings = context.bindings.binding_occurrences_of(origin)
    if len(bindings) != 1 or not isinstance(bindings[0].node, ast.ClassDef):
        return None
    if origin.is_module_global and global_may_be_rebound(context, origin):
        return None
    return context.file(bindings[0].file), bindings[0].node


def standard_object(
    context: AnalyzedWorkspace, origin: Symbol
) -> StandardObject | None:
    """The builtin, or the object of the standard library, that the symbol names."""
    if origin.kind not in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL) or not origin.name:
        return None
    module = "builtins" if origin.kind is SymbolKind.BUILTIN else origin.module
    return context.workspace.target.standard_object(module, origin.name)
