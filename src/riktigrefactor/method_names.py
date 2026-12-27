"""Renaming a method: its definition, the definitions that it overrides or that override it, and every use of them.

See docs/rename.md, "Methods". Python looks a method up by its spelling on whatever object is there, so this is accepted
only when each `.name` of the workspace is certainly on a class or an object of the method's family of classes, and is
renamed, or certainly on something else, and stays (see class_families.py). Everything that can look the name up without
writing `.name` is refused, as for an instance attribute (see instance_attributes.py).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from riktigrefactor import newer_syntax
from riktigrefactor.class_families import (
    ClassDefinition,
    ClassFamilies,
    Family,
    class_families,
)
from riktigrefactor.decorators_of_methods import (
    Made,
    definitions_of_one_method,
    what_decorators_make,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace, suggestion_to_allow
from riktigrefactor.instance_attributes import ATTRIBUTE_ROLES
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.names_looked_up import NAMES_THE_LANGUAGE_LOOKS_UP
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.protocol import (
    ALLOW_OPEN_CLASS_OPTION,
    DynamicAccess,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
)
from riktigrefactor.reflection import find_reflection, is_standard_module
from riktigrefactor.rename_codes import (
    DYNAMIC_ACCESS_WARNING,
    OPEN_CLASS_WARNING,
    RenameRefusalCodes,
)
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    SymbolKind,
)
from riktigrefactor.type_hint_warnings import (
    warnings_about_type_hints,
    what_is_missing,
)
from riktigrefactor.type_hints import Hint, IsAnotherObject, IsOfFamily, NotKnown
from riktigrefactor.workspace import SourceFile

_FUNCTION_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_MODULES_SAVING_OBJECTS = {
    "_pickle",
    "cloudpickle",
    "copyreg",
    "dill",
    "joblib",
    "pickle",
    "shelve",
}


def _unsupported(message: str, location: Location | None = None) -> RefusalError:
    return RefusalError(RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED, message, location)


def family_whose_method_is_at(
    context: AnalyzedWorkspace, occurrence: Occurrence, *, trusts_type_hints: bool
) -> Family | None:
    """The family of classes when the occurrence is the definition of a method, or `x.name` where x is certainly, or by its
    type hints, of a family that defines a method with the name.
    """
    families = class_families(context, trusts_type_hints=trusts_type_hints)
    file = context.file(occurrence.file)
    family: Family | None
    if (
        occurrence.symbol.kind is SymbolKind.BINDING
        and occurrence.symbol.scope
        and occurrence.symbol.scope[-1].kind is ScopeKind.CLASS
    ):
        scope = occurrence.scope
        while scope.path != occurrence.symbol.scope:
            scope = scope.parent
        family = families.family_of_class(file, scope.node)
    elif (
        occurrence.role in ATTRIBUTE_ROLES
        and occurrence.symbol.kind is SymbolKind.ATTRIBUTE
    ):
        family = families.family_of_receiver(file, occurrence.node.value)
        if family is None and families.type_hints is not None:
            hinted = families.type_hints.class_of(file, occurrence.node.value)
            family = None if hinted is None else families.family_of(hinted)
    else:
        return None
    if family is None:
        return None
    defines_a_method = any(
        isinstance(binding.node, _FUNCTION_DEFINITIONS)
        for member in families.members(family)
        for binding in families.bindings_in_class(member, occurrence.symbol.name)
    )
    return family if defines_a_method else None


@dataclass(frozen=True)
class MethodDefinition:
    class_definition: ClassDefinition
    occurrence: Occurrence
    """The name in the def; for a property, in the def of its getter."""
    parts: list[Occurrence]
    """The names in `@total.setter` and in the defs of the setter and the deleter."""
    made: Made


@dataclass(frozen=True)
class MethodUses:
    definitions: list[MethodDefinition]
    attributes_to_rename: list[Occurrence]
    open_class_warnings: list[RefactoringWarning]
    type_hint_warnings: list[RefactoringWarning]
    refusal_unless_new_name_is_given_up: RefusalError | None

    @property
    def occurrences_to_rename(self) -> list[Occurrence]:
        return [
            *(o for d in self.definitions for o in (d.occurrence, *d.parts)),
            *self.attributes_to_rename,
        ]


def uses_of_method(
    context: AnalyzedWorkspace,
    family: Family,
    old_name: str,
    new_name: str,
    allow_open_class: bool,
    new_name_may_be_given_up: bool = False,
    *,
    trusts_type_hints: bool = False,
) -> MethodUses:
    """Raises `RefusalError` unless the occurrences to rename are provably all the uses of the method.

    With `new_name_may_be_given_up`, another method of the family that has the new name does not refuse, and the result
    has the refusal for the caller to raise. With `allow_open_class`, the classes and their functions may reach code that this does not follow.
    """
    families = class_families(context, trusts_type_hints=trusts_type_hints)
    not_understood = families.why_not_understood(family)
    if not_understood is not None:
        why, where = not_understood
        raise _unsupported(
            f"{why}, so {old_name} may be another method on some object.", where
        )
    used_by_a_base = families.why_a_base_may_use(family, {old_name, new_name})
    if used_by_a_base is not None:
        why, where = used_by_a_base
        raise _unsupported(f"{why}.", where)
    members = families.members(family)
    taken = _new_name_in_a_body(families, members, new_name)
    if taken is not None and not new_name_may_be_given_up:
        raise taken
    definitions = _definitions(context, families, members, old_name)
    _refuse_names_with_a_role(context, {old_name, new_name}, definitions)
    is_a_property = all(d.made is Made.PROPERTY for d in definitions)
    to_rename, others, hints = _sort_attributes(
        context,
        families,
        family,
        old_name,
        new_name,
        allow_open_class,
        taken is not None,
        is_a_property,
    )
    open_class_warnings = _open_class_warnings(
        context, families, family, {old_name, new_name}, allow_open_class
    )
    open_class_warnings += _warnings_about_other_open_classes(context, families, others)
    if not is_a_property:
        _refuse_saving_the_method(context, to_rename)
    return MethodUses(
        definitions,
        to_rename,
        open_class_warnings,
        warnings_about_type_hints(families, family, hints),
        taken,
    )


def _new_name_in_a_body(
    families: ClassFamilies, members: list[ClassDefinition], new_name: str
) -> RefusalError | None:
    for member in members:
        for occurrence in families.bindings_in_class(member, new_name):
            return RefusalError(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"{member.node.name} already has the name {new_name} in its body.",
                _location(member.file, occurrence),
            )
    return None


def _definitions(
    context: AnalyzedWorkspace,
    families: ClassFamilies,
    members: list[ClassDefinition],
    old_name: str,
) -> list[MethodDefinition]:
    definitions = []
    for member in members:
        found = families.bindings_in_class(member, old_name)
        if not found:
            continue
        defs = definitions_of_one_method(context, member.file, member.node, found)
        if defs is None:
            raise _unsupported(
                f"The body of {member.node.name} uses or defines {old_name} other than by one def directly in it, or "
                "by a property with its setter and deleter, so what the name means may depend on the order in which "
                "the code runs.",
                _location(member.file, found[0]),
            )
        made = what_decorators_make(context, member.file, defs[0].node)
        if made is None or made is Made.PART_OF_PROPERTY:
            raise _unsupported(
                f"{old_name} has a decorator other than property, staticmethod, classmethod and some of the standard "
                "library, or they are in an order that is not known, so it may use its name or make something other "
                "than a method of it.",
                _location(member.file, defs[0]),
            )
        definitions.append(
            MethodDefinition(
                member, defs[0], [o for o in found if o is not defs[0]], made
            )
        )
    return definitions


def _refuse_names_with_a_role(
    context: AnalyzedWorkspace,
    names: set[str],
    definitions: list[MethodDefinition],
) -> None:
    member, definition = definitions[0].class_definition, definitions[0].occurrence
    looked_up = names & NAMES_THE_LANGUAGE_LOOKS_UP
    if looked_up:
        raise RefusalError(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{min(looked_up)} is a name that Python looks up on files, generators, and mappings, as in print(file=...).",
            _location(member.file, definition),
        )
    looking = type_or_pattern_looking_for(context, names)
    if looking is not None:
        raise RefusalError(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"The method may be looked for by {looking[0]}.",
            looking[1],
        )
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, newer_syntax.MatchClass) and names & set(
                node.kwd_attrs
            ):
                raise _unsupported(
                    "A class pattern matches the attribute by name.",
                    file.location_of_node(node),
                )


def _open_class_warnings(
    context: AnalyzedWorkspace,
    families: ClassFamilies,
    family: Family,
    names: set[str],
    allow_open_class: bool,
) -> list[RefactoringWarning]:
    found = [
        (f"{why}, so other code may use the method on objects of other types", where)
        for why, where in families.why_open(family)
    ]
    for member in families.members(family):
        given = where_given_to_a_library(context, member.file, member.node, names)
        if given is not None:
            what, where = given
            found.append(
                (
                    f"{what} gets an object of {member.node.name}, and may look for {' or '.join(sorted(names))} on "
                    "it by name",
                    where,
                )
            )
    if found and not allow_open_class:
        why, where = found[0]
        raise _open_class_refusal(why, where)
    return [_open_class_warning(why, where) for why, where in found]


def _warnings_about_other_open_classes(
    context: AnalyzedWorkspace,
    families: ClassFamilies,
    attributes_of_other_objects: list[Occurrence],
) -> list[RefactoringWarning]:
    """An attribute stays because its object is of another class, which is not certain when that class is open."""
    other_families = [
        families.family_of_receiver(context.file(o.file), o.node.value)
        for o in attributes_of_other_objects
    ]
    return [
        _open_class_warning(
            f"{why}, so its methods may get an object with the method that is renamed",
            where,
        )
        for other_family in dict.fromkeys(other_families)
        if other_family is not None
        for why, where in families.why_open(other_family)
    ]


def _open_class_refusal(why: str, where: Location) -> RefusalError:
    return RefusalError(
        RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED,
        f"{why}.",
        where,
        f"To rename anyway, which can change behavior, set the option {ALLOW_OPEN_CLASS_OPTION}.",
    )


def _open_class_warning(why: str, where: Location) -> RefactoringWarning:
    return RefactoringWarning(
        OPEN_CLASS_WARNING,
        f"{why}; the rename can change what the program does.",
        where,
    )


def _sort_attributes(
    context: AnalyzedWorkspace,
    families: ClassFamilies,
    family: Family,
    old_name: str,
    new_name: str,
    allow_open_class: bool,
    another_method_has_the_new_name: bool,
    is_a_property: bool,
) -> tuple[list[Occurrence], list[Occurrence], set[Hint]]:
    """The attributes to rename, those with either name that are certainly of other objects, and the type hints that say
    the rest.
    """
    to_rename = []
    others = []
    hints: set[Hint] = set()

    def may_be_renamed(file: SourceFile, attribute: Occurrence) -> bool:
        """`order.total = 1` calls the setter of a property, but would hide a method."""
        return attribute.role is OccurrenceRole.ATTRIBUTE_READ or (
            is_a_property
            and families.is_certainly_an_object(file, attribute.node.value)
        )

    for occurrence in context.bindings.occurrences:
        if (
            occurrence.role not in ATTRIBUTE_ROLES
            or occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
            or occurrence.symbol.name not in (old_name, new_name)
        ):
            continue
        file = context.file(occurrence.file)
        receiver = occurrence.node.value
        its_family = families.family_of_receiver(file, receiver)
        if its_family == family and occurrence.symbol.name == old_name:
            if not may_be_renamed(file, occurrence):
                raise _another_value(file, occurrence)
            to_rename.append(occurrence)
            continue
        if its_family == family and another_method_has_the_new_name:
            continue
        settled = None
        if families.type_hints is not None and its_family != family:
            if _is_proven_to_be_another_object(
                context, families, file, receiver, family, its_family
            ):
                others.append(occurrence)
                continue
            settled = families.type_hints.settle(
                file, receiver, family, occurrence.symbol.name
            )
            if isinstance(settled, IsAnotherObject):
                hints |= settled.hints
                continue
            if isinstance(settled, IsOfFamily):
                hints |= settled.hints
                if occurrence.symbol.name == old_name and may_be_renamed(
                    file, occurrence
                ):
                    to_rename.append(occurrence)
                    continue
                if another_method_has_the_new_name:
                    continue
                if occurrence.symbol.name == old_name:
                    raise _another_value(file, occurrence)
        if not isinstance(settled, IsOfFamily) and _is_certainly_another_object(
            context, families, file, receiver, family, its_family, allow_open_class
        ):
            others.append(occurrence)
        elif occurrence.symbol.name == new_name:
            raise RefusalError(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"An attribute named {new_name} is already used, on what may be an object with the method.",
                _location(file, occurrence),
            )
        elif isinstance(settled, NotKnown):
            raise _unsupported(
                f"The type hints do not say whether .{old_name} is the method here: {what_is_missing(settled)}.",
                _location(file, occurrence),
            )
        else:
            raise _unsupported(
                f"The object that .{old_name} is used on here may or may not have the method. Rename knows self and cls "
                "in a method, super(), the name of a class, a new object as in Order().total(), and a variable that is "
                "only ever assigned one.",
                _location(file, occurrence),
            )
    return to_rename, others, hints


def _another_value(file: SourceFile, occurrence: Occurrence) -> RefusalError:
    return _unsupported(
        f"This gives {occurrence.symbol.name} another value or deletes it, so the name is not only that of a method.",
        _location(file, occurrence),
    )


def _is_proven_to_be_another_object(
    context: AnalyzedWorkspace,
    families: ClassFamilies,
    file: SourceFile,
    receiver: ast.expr,
    family: Family,
    its_family: Family | None,
) -> bool:
    """Without a type hint and without an option; the family is not the one whose method is renamed."""
    if its_family is None:
        return families.is_builtin_value(file, receiver, family) or is_standard_module(
            context, file, receiver
        )
    return families.why_not_understood(its_family) is None and not families.why_open(
        its_family
    )


def _is_certainly_another_object(
    context: AnalyzedWorkspace,
    families: ClassFamilies,
    file: SourceFile,
    receiver: ast.expr,
    family: Family,
    its_family: Family | None,
    allow_open_class: bool,
) -> bool:
    if its_family == family:
        return False
    if its_family is not None:
        if families.why_not_understood(its_family) is not None:
            return False
        why_open = families.why_open(its_family)
        if why_open and not allow_open_class:
            why, where = why_open[0]
            raise _open_class_refusal(
                f"{why}, so its methods may get an object with the method that is renamed",
                where,
            )
        return True
    return families.is_builtin_value(file, receiver, family) or is_standard_module(
        context, file, receiver
    )


def _refuse_saving_the_method(
    context: AnalyzedWorkspace, attributes: list[Occurrence]
) -> None:
    """pickle saves a method that is used as a value by its name."""
    used_as_value = [o for o in attributes if not _is_called(context, o)]
    if not used_as_value:
        return
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            if any(m.partition(".")[0] in _MODULES_SAVING_OBJECTS for m in modules):
                occurrence = used_as_value[0]
                raise _unsupported(
                    f"The method is used as a value here, and {file.path} imports {modules[0]}, which saves a method "
                    "by its name.",
                    _location(context.file(occurrence.file), occurrence),
                )


def _is_called(context: AnalyzedWorkspace, occurrence: Occurrence) -> bool:
    parent = context.parents.of(context.file(occurrence.file), occurrence.node)
    return isinstance(parent, ast.Call) and parent.func is occurrence.node


def check_reflection(
    context: AnalyzedWorkspace,
    allowed: frozenset[DynamicAccess],
    *,
    trusts_type_hints: bool = False,
) -> list[RefactoringWarning]:
    """Refuses, or warns about, code that may reach the class or the function of a method without naming it."""
    warnings = []
    for access, description, location in find_reflection(
        context, trusts_type_hints=trusts_type_hints
    ):
        message = f"{description} in {location.file} may reach the method without writing its name"
        if access not in allowed:
            raise RefusalError(
                RenameRefusalCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{message}, which Rename cannot follow.",
                location,
                suggestion_to_allow(access),
            )
        warnings.append(
            RefactoringWarning(
                DYNAMIC_ACCESS_WARNING,
                f"{message}; the rename can change what the program does.",
                location,
            )
        )
    return warnings


def _location(file: SourceFile, occurrence: Occurrence) -> Location:
    return file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
