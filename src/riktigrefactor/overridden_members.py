"""Whether a method certainly overrides a member of a base class, by what the source says.

`class Rounded(Price)` means the class that the import of `Price` names, although a test could replace it while the
program runs: a type checker and a reader understand it so. Whoever needs a proof of what a base class is while the
program runs asks class_families.py instead.
"""

from __future__ import annotations

import ast
import warnings
from collections.abc import Iterator
from dataclasses import dataclass, field

from riktigrefactor.class_families import class_named, without_subscript
from riktigrefactor.class_namespaces import (
    classes_it_stands_for,
    is_plain_standard_metaclass,
    standard_object,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import always_binds
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import (
    BINDING_ROLES,
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

_VISIT = "visit_"
_DECORATORS_KEEPING_THE_MEMBERS = {
    "dataclasses.dataclass",
    "enum.unique",
    "functools.total_ordering",
    "typing.final",
    "typing.runtime_checkable",
    "typing_extensions.final",
    "typing_extensions.runtime_checkable",
}
"""They give the same class, or one with the same members and more."""


@dataclass(frozen=True)
class NotKnown:
    why: str
    where: Location


@dataclass(frozen=True)
class _WorkspaceClass:
    file: SourceFile
    node: ast.ClassDef


@dataclass
class Ancestors:
    """The base classes of a class, direct or not, that the source shows."""

    in_workspace: list[_WorkspaceClass] = field(default_factory=list)
    standard: list[type] = field(default_factory=lambda: [object])
    """With their own base classes, as they are in the Python that runs this."""
    not_known: list[NotKnown] = field(default_factory=list)


def what_the_source_says(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> Symbol | None:
    """The one thing that the name or dotted path can be, unless code replaces it while the program runs."""
    if isinstance(node, ast.Attribute):
        owner = what_the_source_says(context, file, node.value)
        if owner is not None and owner.kind is SymbolKind.EXTERNAL:
            path = f"{owner.name}.{node.attr}".lstrip(".")
            return Symbol(SymbolKind.EXTERNAL, owner.module, (), path)
    elif not isinstance(node, ast.Name) or _star_import_of_an_unknown_module_may_bind(
        context, file, node
    ):
        return None
    possible = context.bindings.meanings.of_expression(file, node).possible
    return next(iter(possible)) if len(possible) == 1 else None


def _star_import_of_an_unknown_module_may_bind(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> bool:
    module = context.bindings.module_of_file(file.path)
    if not context.bindings.meanings.of_expression(file, name).is_open:
        return False
    return any(
        use.kind == "star-import"
        and use.detail not in context.workspace.modules
        and use.detail.partition(".")[0] not in STANDARD_LIBRARY_MODULES
        for use in module.dynamic_name_uses
    )


def ancestors_of(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> Ancestors:
    found = Ancestors()
    pending = [_WorkspaceClass(file, class_node)]
    seen = {id(class_node)}
    while pending:
        current = pending.pop()
        for base in current.node.bases:
            meant = _class_that_it_names(context, current.file, base)
            if isinstance(meant, NotKnown):
                found.not_known.append(meant)
            elif isinstance(meant, list):
                found.standard += [one for each in meant for one in each.__mro__]
            elif id(meant.node) not in seen:
                seen.add(id(meant.node))
                found.in_workspace.append(meant)
                pending.append(meant)
    return found


def _class_that_it_names(
    context: AnalyzedWorkspace, file: SourceFile, base: ast.expr
) -> _WorkspaceClass | list[type] | NotKnown:
    text, where = file.text_of(base), file.location_of_node(base)
    symbol = what_the_source_says(context, file, without_subscript(base))
    if symbol is None:
        return NotKnown(f"what the base class {text} is, is not certain", where)
    definition = class_named(context, symbol)
    if definition is not None:
        meant = _WorkspaceClass(*definition)
        for decorator in meant.node.decorator_list:
            if not _keeps_the_members(context, meant.file, decorator):
                return NotKnown(
                    f"the decorator of {meant.node.name} may replace the class",
                    meant.file.location_of_node(decorator),
                )
        if isinstance(base, ast.Subscript) and _has_its_own_subscript(context, meant):
            return NotKnown(f"{text} can be another class", where)
        return meant
    if symbol.kind not in (SymbolKind.EXTERNAL, SymbolKind.BUILTIN):
        return NotKnown(f"{text} is not certainly a class", where)
    found = standard_object(symbol)
    if found is None:
        return NotKnown(
            f"the base class {text} is from outside the workspace and the standard library",
            where,
        )
    classes = classes_it_stands_for(getattr(found, "__origin__", None) or found)
    if classes is None:
        return NotKnown(f"{text} is not certainly a class", where)
    return classes


def _keeps_the_members(
    context: AnalyzedWorkspace, file: SourceFile, decorator: ast.expr
) -> bool:
    if isinstance(decorator, ast.Call):
        decorator = decorator.func
    symbol = what_the_source_says(context, file, decorator)
    return (
        symbol is not None
        and symbol.kind is SymbolKind.EXTERNAL
        and f"{symbol.module}.{symbol.name}" in _DECORATORS_KEEPING_THE_MEMBERS
    )


def _has_its_own_subscript(context: AnalyzedWorkspace, meant: _WorkspaceClass) -> bool:
    """`Price[int]` is what `__class_getitem__` returns, or `__getitem__` of the metaclass."""
    above = ancestors_of(context, meant.file, meant.node).in_workspace
    for one in [meant, *above]:
        if "__class_getitem__" in _names_bound_in(context, one):
            return True
        for keyword in one.node.keywords:
            metaclass = _class_that_it_names(context, one.file, keyword.value)
            if isinstance(metaclass, _WorkspaceClass):
                its_own = ancestors_of(context, metaclass.file, metaclass.node)
                if any(
                    "__getitem__" in _names_bound_in(context, each)
                    for each in [metaclass, *its_own.in_workspace]
                ):
                    return True
    return False


# ---- members ---------------------------------------------------------------------------------------------------------


def certainly_has(
    context: AnalyzedWorkspace, ancestors: Ancestors, name: str
) -> bool | NotKnown:
    """Whether a base class has a member of that name."""
    if any(name in vars(one) for one in ancestors.standard):
        return True
    if any(issubclass(one, ast.NodeVisitor) for one in ancestors.standard) and (
        _is_called_by_a_visitor(name)
    ):
        return True
    sometimes = None
    for one in ancestors.in_workspace:
        found = _binds(context, one, name)
        if found is True:
            return True
        if isinstance(found, NotKnown):
            sometimes = found
    return sometimes or next(iter(ancestors.not_known), False)


def _is_called_by_a_visitor(method: str) -> bool:
    """`ast.NodeVisitor` calls `visit_Name` for an `ast.Name`; nothing is only an `ast.expr`."""
    if not method.startswith(_VISIT):
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # for a class of nodes that is deprecated
        node = getattr(ast, method[len(_VISIT) :], None)
    if not (isinstance(node, type) and issubclass(node, ast.AST)):
        return False
    is_a_kind_of_nodes = ast.AST in node.__bases__ and bool(node.__subclasses__())
    return node is not ast.AST and not is_a_kind_of_nodes


def _binds(
    context: AnalyzedWorkspace, one: _WorkspaceClass, name: str
) -> bool | NotKnown:
    """Whether the body of the class certainly gives it the member."""
    occurrences = _occurrences_in_the_body(context, one, name)
    roles = {occurrence.role for occurrence in occurrences}
    if roles.isdisjoint(BINDING_ROLES - {OccurrenceRole.ANNOTATION_ONLY}):
        return False
    if OccurrenceRole.DELETE not in roles and any(
        not isinstance(statement, (ast.Import, ast.ImportFrom))
        and always_binds(statement, name)
        for statement in one.node.body
    ):
        return True
    first = occurrences[0]
    return NotKnown(
        f"{one.node.name} does not have {name} for certain",
        one.file.location_of_offsets(first.start_offset, first.end_offset),
    )


def _occurrences_in_the_body(
    context: AnalyzedWorkspace, one: _WorkspaceClass, name: str
) -> list[Occurrence]:
    module = context.bindings.module_of_file(one.file.path)
    scope = module.existing_scope_of(one.node)
    symbol = Symbol(SymbolKind.BINDING, one.file.module_key, scope.path, name)
    return context.bindings.occurrences_of(symbol)


def _names_bound_in(context: AnalyzedWorkspace, one: _WorkspaceClass) -> set[str]:
    module = context.bindings.module_of_file(one.file.path)
    return module.existing_scope_of(one.node).bound_names


# ---- metaclasses -----------------------------------------------------------------------------------------------------


def why_a_metaclass_may_answer(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    ancestors: Ancestors,
) -> NotKnown | None:
    """Why a name in the body of the class may be looked up in what the `__prepare__` of a metaclass gives."""
    for one in [_WorkspaceClass(file, class_node), *ancestors.in_workspace]:
        for keyword in one.node.keywords:
            if keyword.arg in (None, "metaclass"):
                why = _why_it_may_have_prepare(context, one.file, keyword.value)
                if why is not None:
                    return NotKnown(why, one.file.location_of_node(keyword.value))
    if not all(is_plain_standard_metaclass(type(one)) for one in ancestors.standard):
        return NotKnown(
            f"a base class of {class_node.name} has a metaclass with __prepare__",
            file.location_of_node(class_node),
        )
    if ancestors.not_known and any(True for _ in _definitions_of_prepare(context)):
        return ancestors.not_known[0]
    return None


def _why_it_may_have_prepare(
    context: AnalyzedWorkspace, file: SourceFile, metaclass: ast.expr
) -> str | None:
    meant = _class_that_it_names(context, file, metaclass)
    if isinstance(meant, NotKnown):
        return f"the metaclass is not known: {meant.why}"
    standard = meant if isinstance(meant, list) else []
    in_workspace = []
    if isinstance(meant, _WorkspaceClass):
        above = ancestors_of(context, meant.file, meant.node)
        if above.not_known:
            return f"the metaclass is not known: {above.not_known[0].why}"
        in_workspace = [meant, *above.in_workspace]
        standard = above.standard
    if any("__prepare__" in _names_bound_in(context, one) for one in in_workspace):
        return "the metaclass has __prepare__"
    if not all(
        is_plain_standard_metaclass(one) for one in standard if issubclass(one, type)
    ):
        return "the metaclass has __prepare__"
    return None


def _definitions_of_prepare(context: AnalyzedWorkspace) -> Iterator[Occurrence]:
    for occurrence in context.bindings.occurrences:
        if occurrence.source_name == "__prepare__" and (
            occurrence.role in BINDING_ROLES
            or occurrence.role is OccurrenceRole.ATTRIBUTE_WRITE
        ):
            yield occurrence
