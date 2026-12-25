"""Renaming a method: its definition, the definitions that it overrides or that override it, and every use of them.

See docs/rename.md, "Methods". Python looks a method up by its spelling on whatever object is there, so this is accepted
only when each `.name` of the workspace is certainly on a class or an object of the method's family of classes, and is
renamed, or certainly on something else, and stays (see class_families.py). Everything that can look the name up without
writing `.name` is refused, as for an instance attribute (see instance_attributes.py).
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor import newer_syntax
from riktigrefactor.class_families import (
    ClassDefinition,
    ClassFamilies,
    Family,
    class_families,
)
from riktigrefactor.class_namespaces import origin_of_expression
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
    attribute_names_spelled_by,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

_FUNCTION_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
ATTRIBUTES_REACHING_CLASSES_AND_FUNCTIONS = frozenset(
    {
        "__base__",
        "__bases__",
        "__class__",
        "__dict__",
        "__func__",
        "__get__",
        "__mro__",
        "__reduce__",
        "__reduce_ex__",
        "__self__",
        "__self_class__",
        "__thisclass__",
        "f_locals",
    }
)
"""In a string, such as for `attrgetter`, they give what the same attributes in the code give."""
_ATTRIBUTES_ONLY_CHECKED_FOR_METHODS = {
    "__base__",
    "__bases__",
    "__dir__",
    "__get__",
    "__mro__",
    "__reduce__",
    "__reduce_ex__",
    "__self_class__",
    "__thisclass__",
    "f_locals",
}
_FUNCTIONS_LISTING_ATTRIBUTES = {
    "classify_class_attrs",
    "getattr_static",
    "getmembers",
    "getmembers_static",
}
_FUNCTIONS_GIVING_ANY_OBJECT = {"get_objects", "get_referents", "get_referrers"}
"""Of gc."""
_FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME = {"attrgetter", "methodcaller"}
_ATTRIBUTES_OF_A_TYPE_THAT_ONLY_DESCRIBE_IT = {
    "__doc__",
    "__module__",
    "__name__",
    "__qualname__",
}
_MODULES_SAVING_OBJECTS = {
    "_pickle",
    "cloudpickle",
    "copyreg",
    "dill",
    "joblib",
    "pickle",
    "shelve",
}
_LITERALS = (
    ast.Constant,
    ast.JoinedStr,
    ast.Tuple,
    ast.List,
    ast.Set,
    ast.Dict,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def _unsupported(message: str, location: Location | None = None) -> RefusalError:
    return RefusalError(RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED, message, location)


def family_whose_method_is_at(
    context: AnalyzedWorkspace, occurrence: Occurrence
) -> Family | None:
    """The family of classes when the occurrence is the definition of a method, or `x.name` where x is certainly of a
    family that defines a method with the name.
    """
    families = class_families(context)
    file = context.file(occurrence.file)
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
class MethodUses:
    definitions: list[tuple[ClassDefinition, Occurrence]]
    attributes_to_rename: list[Occurrence]
    attributes_of_other_objects: list[Occurrence]
    """Those with the old or the new name, which stay as they are."""
    open_class_warnings: list[RefactoringWarning]

    @property
    def occurrences_to_rename(self) -> list[Occurrence]:
        return [*(o for _, o in self.definitions), *self.attributes_to_rename]


def uses_of_method(
    context: AnalyzedWorkspace,
    family: Family,
    old_name: str,
    new_name: str,
    allow_open_class: bool,
) -> MethodUses:
    """Raises `RefusalError` unless the occurrences to rename are provably all the uses of the method.

    With `allow_open_class`, the classes and their functions may reach code that this does not follow.
    """
    families = class_families(context)
    not_understood = families.why_not_understood(family)
    if not_understood is not None:
        why, where = not_understood
        raise _unsupported(
            f"{why}, so {old_name} may be another method on some object.", where
        )
    members = families.members(family)
    definitions = _definitions(families, members, old_name, new_name)
    _refuse_names_with_a_role(context, {old_name, new_name}, definitions)
    to_rename, others = _sort_attributes(
        context, families, family, old_name, new_name, allow_open_class
    )
    open_class_warnings = _open_class_warnings(
        context, families, family, {old_name, new_name}, allow_open_class
    )
    open_class_warnings += _warnings_about_other_open_classes(context, families, others)
    _refuse_saving_the_method(context, to_rename)
    return MethodUses(definitions, to_rename, others, open_class_warnings)


def _definitions(
    families: ClassFamilies,
    members: list[ClassDefinition],
    old_name: str,
    new_name: str,
) -> list[tuple[ClassDefinition, Occurrence]]:
    definitions = []
    for member in members:
        for taken in families.bindings_in_class(member, new_name):
            raise RefusalError(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"{member.node.name} already has the name {new_name} in its body.",
                _location(member.file, taken),
            )
        found = families.bindings_in_class(member, old_name)
        if not found:
            continue
        for occurrence in found:
            is_method = (
                occurrence.role is OccurrenceRole.DEFINITION
                and isinstance(occurrence.node, _FUNCTION_DEFINITIONS)
                and occurrence.node in member.node.body
            )
            if not is_method or len(found) > 1:
                raise _unsupported(
                    f"The body of {member.node.name} uses or defines {old_name} other than by one def directly in it, "
                    "so what the name means may depend on the order in which the code runs.",
                    _location(member.file, occurrence),
                )
            if not families.is_plain_static_or_class_method(
                member.file, occurrence.node
            ):
                raise _unsupported(
                    f"{old_name} has a decorator other than staticmethod or classmethod, which may use its name or "
                    "make something other than a method of it.",
                    _location(member.file, occurrence),
                )
            definitions.append((member, occurrence))
    return definitions


def _refuse_names_with_a_role(
    context: AnalyzedWorkspace,
    names: set[str],
    definitions: list[tuple[ClassDefinition, Occurrence]],
) -> None:
    member, definition = definitions[0]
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
) -> tuple[list[Occurrence], list[Occurrence]]:
    """The attributes to rename, and those with either name that are certainly of other objects."""
    to_rename = []
    others = []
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
            if occurrence.role is not OccurrenceRole.ATTRIBUTE_READ:
                raise _unsupported(
                    f"This gives {old_name} another value or deletes it, so the name is not only that of a method.",
                    _location(file, occurrence),
                )
            to_rename.append(occurrence)
        elif _is_certainly_another_object(
            context, families, file, receiver, family, its_family, allow_open_class
        ):
            others.append(occurrence)
        elif occurrence.symbol.name == new_name:
            raise RefusalError(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"An attribute named {new_name} is already used, on what may be an object with the method.",
                _location(file, occurrence),
            )
        else:
            raise _unsupported(
                f"The object that .{old_name} is used on here may or may not have the method. Rename knows self and cls "
                "in a method, super(), the name of a class, a new object as in Order().total(), and a variable that is "
                "only ever assigned one.",
                _location(file, occurrence),
            )
    return to_rename, others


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
    if isinstance(receiver, _LITERALS):
        return True
    origin = origin_of_expression(context, file, receiver)
    return (
        origin is not None
        and origin.kind is SymbolKind.EXTERNAL
        and not origin.name
        and origin.module.partition(".")[0] in STANDARD_LIBRARY_MODULES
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


def check_access_to_methods_by_name(
    context: AnalyzedWorkspace, allowed: frozenset[DynamicAccess]
) -> list[RefactoringWarning]:
    """Refuses, or warns about, code that lists the attributes of an object, looks one up by a name that is not
    literal, or gets the class or the function of a method; beside what instance_attributes.py finds.
    """
    warnings = []
    for access, description, location in _find_access_to_methods(context):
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


def _find_access_to_methods(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[DynamicAccess, str, Location]]:
    for file in context.workspace.files.values():
        module = context.bindings.module_of_file(file.path)
        for node in ast.walk(file.tree):
            found = None
            spelled = _names_spelled_by(node)
            if isinstance(node, ast.Attribute) and (
                node.attr in _ATTRIBUTES_ONLY_CHECKED_FOR_METHODS
            ):
                found = DynamicAccess.GETATTR, f"the use of .{node.attr}"
            elif spelled & _FUNCTIONS_LISTING_ATTRIBUTES:
                name = min(spelled & _FUNCTIONS_LISTING_ATTRIBUTES)
                found = DynamicAccess.NAMESPACE_DICT, f"the use of {name}"
            elif spelled & _FUNCTIONS_GIVING_ANY_OBJECT:
                name = min(spelled & _FUNCTIONS_GIVING_ANY_OBJECT)
                found = DynamicAccess.GETATTR, f"the use of {name}"
            elif isinstance(node, (ast.Import, ast.ImportFrom)) and (
                "builtins" in _modules_imported_by(node)
            ):
                found = DynamicAccess.GETATTR, "the import of builtins"
            elif isinstance(node, ast.Name) and node.id == "__builtins__":
                found = DynamicAccess.GETATTR, "a use of __builtins__"
            elif isinstance(node, ast.alias) and (
                node.asname is not None
                and spelled & _FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME
            ):
                found = DynamicAccess.GETATTR, f"the import of {node.name}"
            elif (
                isinstance(node, (ast.Name, ast.Attribute))
                and spelled & _FUNCTIONS_TAKING_AN_ATTRIBUTE_NAME
                and not _is_called_with_literal_names(
                    context.parents.of(file, node), node
                )
            ):
                found = (
                    DynamicAccess.GETATTR,
                    f"a use of {min(spelled)} with a name that is not a literal",
                )
            elif isinstance(node, ast.Name) and any(
                o.symbol.kind is SymbolKind.BUILTIN
                for o in module.occurrences_of_node(node)
            ):
                if node.id == "dir":
                    found = DynamicAccess.NAMESPACE_DICT, "a use of dir"
                elif node.id == "locals" and any(
                    o.scope.kind is ScopeKind.CLASS
                    for o in module.occurrences_of_node(node)
                ):
                    found = DynamicAccess.LOCALS, "locals() of a class body"
                elif node.id == "type" and not _only_describes_a_type(
                    context, file, node
                ):
                    found = DynamicAccess.GETATTR, "a use of type"
            if found is not None:
                yield found[0], found[1], file.location_of_node(node)


def _names_spelled_by(node: ast.AST) -> set[str]:
    if isinstance(node, ast.alias):
        return {node.name}
    if isinstance(node, ast.Name):
        return {node.id}
    return set(attribute_names_spelled_by(node))


def _modules_imported_by(node: ast.Import | ast.ImportFrom) -> set[str]:
    if isinstance(node, ast.ImportFrom):
        return {node.module or ""}
    return {alias.name for alias in node.names}


def _is_called_with_literal_names(call: ast.AST | None, function: ast.expr) -> bool:
    if not isinstance(call, ast.Call) or call.func is not function:
        return False
    names = (
        call.args[:1] if "methodcaller" in _names_spelled_by(function) else call.args
    )
    return all(isinstance(name, ast.Constant) for name in names)


def _only_describes_a_type(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> bool:
    """`type(x).__name__`, `type(x) is Order`, and `isinstance(x, type)`, but not `type(x).show(other)`."""
    call = context.parents.of(file, name)
    if not isinstance(call, ast.Call):
        return False
    if call.func is not name:
        return (
            isinstance(call.func, ast.Name)
            and call.func.id in ("isinstance", "issubclass")
            and call.args[-1] is name
        )
    use = context.parents.of(file, call)
    if isinstance(use, ast.Attribute):
        return use.attr in _ATTRIBUTES_OF_A_TYPE_THAT_ONLY_DESCRIBE_IT
    return isinstance(use, (ast.Compare, ast.FormattedValue, ast.Expr))


def _location(file: SourceFile, occurrence: Occurrence) -> Location:
    return file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
