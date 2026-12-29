"""Renaming an instance attribute, reached as `self.name` inside the methods of one class.

An attribute is looked up on an object at run time, so this is accepted only when the whole program shows which
objects can have it: every `.name` in the workspace is `self.name` in a method of one class, and that class is
closed (no bases, subclasses, decorators or attribute hooks, and used only by calling it).

With `allowOpenClass`, the class may be used in other ways, with a warning at each, and other classes that have no
base keep their own `self.name`.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor import newer_syntax
from riktigrefactor.class_families import ClassFamilies, Family, class_families
from riktigrefactor.closed_classes import uses_of_class_other_than_calls
from riktigrefactor.computed_format_strings import why_format_string_is_not_shown
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    access_of_builtin,
    suggestion_to_allow,
)
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.names_in_strings import (
    find_code_in_strings_naming,
    spells_an_attribute,
)
from riktigrefactor.names_looked_up import NAMES_THE_LANGUAGE_LOOKS_UP
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.protocol import (
    ALLOW_OPEN_CLASS_OPTION,
    DynamicAccess,
    Location,
    RefactoringWarning,
    RefusalError,
)
from riktigrefactor.reflection import docstrings_in, find_reflection
from riktigrefactor.rename_codes import (
    DYNAMIC_ACCESS_WARNING,
    OPEN_CLASS_WARNING,
    RenameRefusalCodes,
)
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.type_hint_warnings import (
    warnings_about_type_hints,
    what_is_missing,
)
from riktigrefactor.type_hints import Hint, IsAnotherObject, IsOfFamily, NotKnown
from riktigrefactor.workspace import SourceFile

_NAME = re.compile(r"\w+")
_ATTRIBUTE_HOOKS = {
    "__slots__",
    "__getattr__",
    "__getattribute__",
    "__setattr__",
    "__delattr__",
    "__init_subclass__",
}
_ATTRIBUTES_GIVING_THE_STATE_OF_AN_OBJECT = {
    "__dict__",
    "__dir__",
    "__getstate__",
    "__reduce__",
    "__reduce_ex__",
}
"""With the names of its attributes."""
_ATTRIBUTES_REACHING_ATTRIBUTE_NAMES = {
    *_ATTRIBUTES_GIVING_THE_STATE_OF_AN_OBJECT,
    "__class__",
    "__getattribute__",
    "__setattr__",
    "__delattr__",
}
_ATTRIBUTES_REACHING_METHODS = {"__func__", "__self__"}
_BUILTINS_TAKING_AN_ATTRIBUTE_NAME = {"getattr", "setattr", "hasattr", "delattr"}
_BUILTINS_RUNNING_CODE_OR_LISTING_ATTRIBUTES = {"eval", "exec", "compile", "vars"}
ATTRIBUTE_ROLES = {
    OccurrenceRole.ATTRIBUTE_READ,
    OccurrenceRole.ATTRIBUTE_WRITE,
    OccurrenceRole.ATTRIBUTE_DELETE,
}


def _unsupported(message: str, location: Location | None = None) -> RefusalError:
    return RefusalError(RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED, message, location)


def class_whose_instance_attribute_is_at(
    context: AnalyzedWorkspace,
    occurrence: Occurrence,
    *,
    trusts_type_hints: bool = False,
) -> tuple[SourceFile, ast.ClassDef] | None:
    """The class C, and its file, when the occurrence is `self.name` in a method of C, or `x.name` where a type hint says that x is of C,
    else None.
    """
    if (
        occurrence.role not in ATTRIBUTE_ROLES
        or occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
    ):
        return None
    file = context.file(occurrence.file)
    class_node = _class_of_self(context, file, occurrence)
    if class_node is not None:
        return file, class_node
    if not trusts_type_hints:
        return None
    families = class_families(context, trusts_type_hints=True)
    hinted = families.type_hints.class_of(file, occurrence.attribute_node.value)
    if hinted is None:
        return None
    [definition, *others] = families.definitions[hinted]
    return None if others else (definition.file, definition.node)


def _class_of_self(
    context: AnalyzedWorkspace, file: SourceFile, occurrence: Occurrence
) -> ast.ClassDef | None:
    """`self` here means: the first positional parameter, never rebound, of an undecorated method."""
    base = occurrence.attribute_node.value
    if not isinstance(base, ast.Name):
        return None
    module = context.bindings.module_of_file(file.path)
    for base_occurrence in module.occurrences_of_node(base):
        bindings_of_base = context.bindings.binding_occurrences_of(
            base_occurrence.symbol
        )
        if (
            len(bindings_of_base) != 1
            or bindings_of_base[0].role is not OccurrenceRole.PARAMETER
        ):
            return None
        method = bindings_of_base[0].scope.node
        if (
            not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
            or method.decorator_list
        ):
            return None
        positional = [*method.args.posonlyargs, *method.args.args]
        if not positional or positional[0] is not bindings_of_base[0].node:
            return None
        class_node = context.parents.of(file, method)
        if isinstance(class_node, ast.ClassDef):
            return class_node
    return None


@dataclass(frozen=True)
class InstanceAttributeUses:
    occurrences_to_rename: list[Occurrence]
    other_classes_occurrences: list[Occurrence]
    open_class_warnings: list[RefactoringWarning]
    type_hint_warnings: list[RefactoringWarning]


def uses_of_instance_attribute(
    context: AnalyzedWorkspace,
    class_file: SourceFile,
    class_node: ast.ClassDef,
    cursor: Occurrence,
    new_name: str,
    allow_open_class: bool,
    *,
    trusts_type_hints: bool = False,
) -> InstanceAttributeUses:
    """Raises `RefusalError` unless the occurrences to rename are provably all the uses of the attribute.

    With `allow_open_class`, objects that reach other code through the class are not proven.
    """
    old_name = cursor.symbol.name
    _check_class_definition_is_closed(
        context, class_file, class_node, {old_name, new_name}
    )
    uses_other_than_calls = uses_of_class_other_than_calls(
        context, _symbol_of_class(context, class_file, class_node)
    )
    open_class_warnings = []
    families = class_families(context, trusts_type_hints=trusts_type_hints)
    family = families.family_of_class(class_file, class_node)
    if trusts_type_hints:
        hinted = set(families.places_where_type_hints_name(family))
        uses_other_than_calls = (u for u in uses_other_than_calls if u not in hinted)
    for location in uses_other_than_calls:
        message = (
            f"{class_node.name} is used other than by calling it (such as a base class or a value), so objects "
            "of other types may share the attribute"
        )
        if not allow_open_class:
            raise RefusalError(
                RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED,
                f"{message}.",
                location,
                f"To rename anyway, which can change behavior, set the option {ALLOW_OPEN_CLASS_OPTION}.",
            )
        open_class_warnings.append(
            RefactoringWarning(
                OPEN_CLASS_WARNING,
                f"{message}; the rename can change what the program does.",
                location,
            )
        )
    given = where_given_to_a_library(
        context, class_file, class_node, {old_name, new_name}
    )
    if given is not None:
        message = f"{given[0]} gets an object of {class_node.name}, and may look for {old_name} or {new_name} on it by name"
        if not allow_open_class:
            raise RefusalError(
                RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED,
                f"{message}.",
                given[1],
                f"To rename anyway, which can change behavior, set the option {ALLOW_OPEN_CLASS_OPTION}.",
            )
        open_class_warnings.append(
            RefactoringWarning(
                OPEN_CLASS_WARNING,
                f"{message}; the rename can change what the program does.",
                given[1],
            )
        )
    occurrences: list[Occurrence] = []
    other_classes_occurrences: list[Occurrence] = []
    hints: set[Hint] = set()
    other_objects = _ObjectsOfOtherClasses(context, families, family, allow_open_class)
    for occurrence in context.bindings.occurrences:
        if (
            occurrence.role not in ATTRIBUTE_ROLES
            or occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
        ):
            continue
        file = context.file(occurrence.file)
        location = file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        if occurrence.symbol.name not in (old_name, new_name):
            continue
        class_of_self = _class_of_self(context, file, occurrence)
        if class_of_self not in (None, class_node) and (
            (
                allow_open_class
                and occurrence.symbol.name == old_name
                and not _has_base(class_of_self)
            )
            or other_objects.are_those_of(file, class_of_self)
        ):
            other_classes_occurrences.append(occurrence)
            continue
        settled = None
        if families.type_hints is not None and class_of_self is not class_node:
            settled = families.type_hints.settle(
                file, occurrence.attribute_node.value, family, occurrence.symbol.name
            )
            if isinstance(settled, IsAnotherObject):
                hints |= settled.hints
                other_classes_occurrences.append(occurrence)
                continue
            if isinstance(settled, IsOfFamily) and occurrence.symbol.name == old_name:
                hints |= settled.hints
                occurrences.append(occurrence)
                continue
        if occurrence.symbol.name == new_name:
            raise RefusalError(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"An attribute named {new_name} is already used, on what may be an instance of {class_node.name}.",
                location,
            )
        if isinstance(settled, NotKnown):
            raise _unsupported(
                f"The type hints do not say whether .{old_name} is that of {class_node.name} here: "
                f"{what_is_missing(settled)}.",
                location,
            )
        if class_of_self is not class_node:
            raise _unsupported(
                f".{old_name} is used on something other than self in a method of {class_node.name}, which may or "
                "may not be an instance of it.",
                location,
            )
        occurrences.append(occurrence)
    if hints:
        _refuse_name_in_the_body_of_a_subclass(families, family, {old_name, new_name})
    if not any(o.role is OccurrenceRole.ATTRIBUTE_WRITE for o in occurrences):
        raise _unsupported(
            f"{class_node.name} never assigns self.{old_name}, so it comes from somewhere else."
        )
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, newer_syntax.MatchClass) and {old_name, new_name} & set(
                node.kwd_attrs
            ):
                raise _unsupported(
                    "A class pattern matches the attribute by name.",
                    file.location_of_node(node),
                )
    found = type_or_pattern_looking_for(context, {old_name, new_name})
    if found is not None:
        raise _unsupported(f"The attribute may be looked for by {found[0]}.", found[1])
    return InstanceAttributeUses(
        occurrences,
        other_classes_occurrences,
        [*open_class_warnings, *other_objects.warnings()],
        warnings_about_type_hints(families, family, hints),
    )


def _refuse_name_in_the_body_of_a_subclass(
    families: ClassFamilies, family: Family, names: set[str]
) -> None:
    """An object that a hint says is of the class can be of the subclass, where the name means something else."""
    for member in families.members(family):
        for name in names:
            for binding in families.bindings_in_class(member, name):
                raise _unsupported(
                    f"{member.node.name} defines {name} in its body.",
                    member.file.location_of_offsets(
                        binding.start_offset, binding.end_offset
                    ),
                )


def _has_base(class_node: ast.ClassDef) -> bool:
    has_base_other_than_object = any(
        not (isinstance(base, ast.Name) and base.id == "object")
        for base in class_node.bases
    )
    return has_base_other_than_object or bool(class_node.keywords)


class _ObjectsOfOtherClasses:
    """Whether `self` in another class is certainly not an object of the class whose attribute is renamed.

    That rests on the methods of both classes getting only their own objects, which is proven as for Rename of a method.
    """

    def __init__(
        self,
        context: AnalyzedWorkspace,
        families: ClassFamilies,
        family: Family,
        allow_open_class: bool,
    ) -> None:
        self.context = context
        self.families = families
        self.family = family
        self.allow_open_class = allow_open_class
        self.open_families: list[Family] = []
        """Those that only the option lets pass."""
        self._reflection_was_found: bool | None = None

    def are_those_of(self, file: SourceFile, other_class: ast.ClassDef) -> bool:
        other_family = self.families.family_of_class(file, other_class)
        if other_family == self.family or self._has_reflection():
            return False
        for family in (self.family, other_family):
            if self.families.why_not_understood(family) is not None:
                return False
            if self.families.why_open(family):
                if not self.allow_open_class:
                    return False
                if family not in self.open_families:
                    self.open_families.append(family)
        return True

    def _has_reflection(self) -> bool:
        if self._reflection_was_found is None:
            first = next(find_reflection(self.context), None)
            self._reflection_was_found = first is not None
        return self._reflection_was_found

    def warnings(self) -> list[RefactoringWarning]:
        return [
            RefactoringWarning(
                OPEN_CLASS_WARNING,
                f"{why}, so its methods may get an object of another class, where both names may meet; the rename can "
                "change what the program does.",
                where,
            )
            for family in self.open_families
            for why, where in self.families.why_open(family)
        ]


def _check_class_definition_is_closed(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    names: set[str],
) -> None:
    location = file.location_of_node(class_node)
    if _has_base(class_node) or class_node.decorator_list:
        raise _unsupported(
            f"{class_node.name} has a base class, class keyword or decorator.", location
        )
    module = context.bindings.module_of_file(file.path)
    class_scope = module.existing_scope_of(class_node)
    conventional = names & NAMES_THE_LANGUAGE_LOOKS_UP
    if conventional:
        raise _unsupported(
            f"{sorted(conventional)[0]} is a name that Python looks up on files, generators, and mappings, as in print(file=...).",
            location,
        )
    bound_in_class = class_scope.bound_names & (names | _ATTRIBUTE_HOOKS)
    if bound_in_class:
        raise _unsupported(
            f"{class_node.name} defines {sorted(bound_in_class)[0]} in its body.",
            location,
        )
    class_symbol = _symbol_of_class(context, file, class_node)
    if len(context.bindings.binding_occurrences_of(class_symbol)) != 1:
        raise _unsupported(
            f"The name {class_node.name} is bound more than once.", location
        )


def _symbol_of_class(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> Symbol:
    module = context.bindings.module_of_file(file.path)
    definitions = [
        o
        for o in module.occurrences_of_node(class_node)
        if o.role is OccurrenceRole.DEFINITION
    ]
    return definitions[0].symbol


def find_dynamic_attribute_access(
    context: AnalyzedWorkspace, names: set[str], *, checks_uses_of_classes: bool = True
) -> Iterator[tuple[DynamicAccess, str, Location]]:
    for found in find_code_in_strings_naming(context, names):
        yield DynamicAccess.MATCHING_STRINGS, found.description, found.location
    for file in context.workspace.files.values():
        module = context.bindings.module_of_file(file.path)
        docstrings = docstrings_in(file.tree)
        names_given_to_getattr_and_relatives = {
            id(call.args[1])
            for call in ast.walk(file.tree)
            if isinstance(call, ast.Call)
            and len(call.args) >= 2
            and _builtins_that_it_can_be(context, file, call.func)
            & _BUILTINS_TAKING_AN_ATTRIBUTE_NAME
        }
        for node in ast.walk(file.tree):
            computed_format = why_format_string_is_not_shown(context, file, node)
            if computed_format is not None:
                yield (
                    DynamicAccess.GETATTR,
                    computed_format,
                    file.location_of_node(node),
                )
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if spells_an_attribute(node.value, names):
                    if id(node) in names_given_to_getattr_and_relatives:
                        access = DynamicAccess.GETATTR
                    else:
                        access = DynamicAccess.MATCHING_STRINGS
                    yield (
                        access,
                        f"the string {node.value!r}",
                        file.location_of_node(node),
                    )
                elif (
                    id(node) not in docstrings
                    and not _ATTRIBUTES_GIVING_THE_STATE_OF_AN_OBJECT.isdisjoint(
                        _NAME.findall(node.value)
                    )
                ):
                    yield (
                        DynamicAccess.NAMESPACE_DICT,
                        f"the string {node.value!r}, which names the state of an object,",
                        file.location_of_node(node),
                    )
            elif (
                isinstance(node, ast.Attribute)
                and node.attr in _ATTRIBUTES_REACHING_ATTRIBUTE_NAMES
                and (checks_uses_of_classes or node.attr != "__class__")
            ):
                if (
                    node.attr in _ATTRIBUTES_GIVING_THE_STATE_OF_AN_OBJECT
                    or node.attr == "__class__"
                ):
                    access = DynamicAccess.NAMESPACE_DICT
                else:
                    access = DynamicAccess.GETATTR
                yield access, f"the use of .{node.attr}", file.location_of_node(node)
            elif (
                isinstance(node, ast.Attribute)
                and node.attr in _ATTRIBUTES_REACHING_METHODS
            ):
                yield (
                    DynamicAccess.GETATTR,
                    f"the method object used through .{node.attr}, which may get an object of another type as self,",
                    file.location_of_node(node),
                )
            elif isinstance(node, (ast.Name, ast.Attribute)):
                for builtin in sorted(_builtins_that_it_can_be(context, file, node)):
                    found_access = _access_to_attributes_by(
                        context, file, node, builtin, checks_uses_of_classes
                    )
                    if found_access is not None:
                        yield (*found_access, file.location_of_node(node))


def _builtins_that_it_can_be(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> set[str]:
    return {
        symbol.name
        for symbol in context.bindings.meanings.of_expression(file, node).possible
        if symbol.kind is SymbolKind.BUILTIN
    }


def _access_to_attributes_by(
    context: AnalyzedWorkspace,
    file: SourceFile,
    node: ast.Name | ast.Attribute,
    builtin: str,
    checks_uses_of_classes: bool,
) -> tuple[DynamicAccess, str] | None:
    if builtin in _BUILTINS_RUNNING_CODE_OR_LISTING_ATTRIBUTES:
        [use, *_] = context.bindings.module_of_file(file.path).occurrences_of_node(node)
        return access_of_builtin(context, builtin, use), f"a use of {builtin}"
    if builtin == "type":
        if checks_uses_of_classes and _may_call_a_method_of_the_type(
            context, file, node
        ):
            return (
                DynamicAccess.GETATTR,
                "a use of type, whose methods may get an object of another type as self,",
            )
    elif builtin in _BUILTINS_TAKING_AN_ATTRIBUTE_NAME:
        call = context.parents.of(file, node)
        is_called_with_literal_name = (
            isinstance(call, ast.Call)
            and call.func is node
            and len(call.args) >= 2
            and isinstance(call.args[1], ast.Constant)
        )
        if not is_called_with_literal_name:
            return (
                DynamicAccess.GETATTR,
                f"a use of {builtin} with a name that is not a literal",
            )
    return None


def _may_call_a_method_of_the_type(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name | ast.Attribute
) -> bool:
    """False for `type(x).__name__`, `type(x) is Line`, and `type` as a class; `type(x).method(other)` is the danger."""
    call = context.parents.of(file, name)
    if not (isinstance(call, ast.Call) and call.func is name):
        return isinstance(call, ast.Call)
    use = context.parents.of(file, call)
    if isinstance(use, ast.Attribute):
        return not (use.attr.startswith("__") and use.attr.endswith("__"))
    return not isinstance(use, (ast.Compare, ast.FormattedValue, ast.Expr))


def check_dynamic_attribute_access(
    context: AnalyzedWorkspace,
    old_name: str,
    new_name: str,
    allowed: frozenset[DynamicAccess],
    *,
    checks_uses_of_classes: bool = True,
) -> list[RefactoringWarning]:
    warnings = []
    for access, description, location in find_dynamic_attribute_access(
        context, {old_name, new_name}, checks_uses_of_classes=checks_uses_of_classes
    ):
        message = (
            f"{description} in {location.file} may use the attribute by its spelling"
        )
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
