"""Renaming an instance attribute, reached as `self.name` inside the methods of one class.

An attribute is looked up on an object at run time, so this is accepted only when the whole program shows which
objects can have it: every `.name` in the workspace is `self.name` in a method of one class, and that class is
closed (no bases, subclasses, decorators or attribute hooks, and used only by calling it).
"""

import ast
import re
from collections.abc import Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace, access_of_builtin, suggestion_to_allow
from riktigrefactor.protocol import DynamicAccess, Location, RefactoringWarning, RefusalError
from riktigrefactor.rename_codes import DYNAMIC_ACCESS_WARNING, RenameRefusalCodes
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_ATTRIBUTE_HOOKS = {"__slots__", "__getattr__", "__getattribute__", "__setattr__", "__delattr__", "__init_subclass__"}
_ATTRIBUTES_REACHING_ATTRIBUTE_NAMES = {"__dict__", "__class__", "__getattribute__", "__setattr__", "__delattr__"}
_BUILTINS_TAKING_AN_ATTRIBUTE_NAME = {"getattr", "setattr", "hasattr", "delattr"}
_BUILTINS_RUNNING_CODE_OR_LISTING_ATTRIBUTES = {"eval", "exec", "compile", "vars"}
_ATTRIBUTE_ROLES = {OccurrenceRole.ATTRIBUTE_READ, OccurrenceRole.ATTRIBUTE_WRITE, OccurrenceRole.ATTRIBUTE_DELETE}


def _unsupported(message: str, location: Location | None = None) -> RefusalError:
    return RefusalError(RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED, message, location)


def class_whose_instance_attribute_is_at(context: AnalyzedWorkspace, occurrence: Occurrence) -> ast.ClassDef | None:
    """The class C when the occurrence is `self.name` in a method of C, else None."""
    if occurrence.role not in _ATTRIBUTE_ROLES or occurrence.symbol.kind is not SymbolKind.ATTRIBUTE:
        return None
    return _class_of_self(context, context.file(occurrence.file), occurrence)


def _class_of_self(context: AnalyzedWorkspace, file: SourceFile, occurrence: Occurrence) -> ast.ClassDef | None:
    """`self` here means: the first positional parameter, never rebound, of an undecorated method."""
    base = occurrence.node.value
    if not isinstance(base, ast.Name):
        return None
    module = context.bindings.module_of_file(file.path)
    for base_occurrence in module.occurrences_of_node(base):
        bindings_of_base = context.bindings.binding_occurrences_of(base_occurrence.symbol)
        if len(bindings_of_base) != 1 or bindings_of_base[0].role is not OccurrenceRole.PARAMETER:
            return None
        method = bindings_of_base[0].scope.node
        if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) or method.decorator_list:
            return None
        positional = [*method.args.posonlyargs, *method.args.args]
        if not positional or positional[0] is not bindings_of_base[0].node:
            return None
        class_node = context.parents.of(file, method)
        if isinstance(class_node, ast.ClassDef):
            return class_node
    return None


def occurrences_of_instance_attribute(
    context: AnalyzedWorkspace, class_node: ast.ClassDef, cursor: Occurrence, new_name: str
) -> list[Occurrence]:
    """Every occurrence to rename; raises `RefusalError` unless they are provably all the uses of the attribute."""
    old_name = cursor.symbol.name
    class_file = context.file(cursor.file)
    _check_class_is_closed(context, class_file, class_node, {old_name, new_name})
    occurrences: list[Occurrence] = []
    for occurrence in context.bindings.occurrences:
        if occurrence.role not in _ATTRIBUTE_ROLES or occurrence.symbol.kind is not SymbolKind.ATTRIBUTE:
            continue
        file = context.file(occurrence.file)
        location = file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
        if occurrence.symbol.name == new_name:
            raise RefusalError(
                RenameRefusalCodes.BINDING_WOULD_CHANGE, f"An attribute named {new_name} is already used.", location
            )
        if occurrence.symbol.name != old_name:
            continue
        if _class_of_self(context, file, occurrence) is not class_node:
            raise _unsupported(
                f".{old_name} is used on something other than self in a method of {class_node.name}, which may or "
                "may not be an instance of it.",
                location,
            )
        occurrences.append(occurrence)
    if not any(o.role is OccurrenceRole.ATTRIBUTE_WRITE for o in occurrences):
        raise _unsupported(f"{class_node.name} never assigns self.{old_name}, so it comes from somewhere else.")
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.MatchClass) and {old_name, new_name} & set(node.kwd_attrs):
                raise _unsupported("A class pattern matches the attribute by name.", file.location_of_node(node))
    return occurrences


def _check_class_is_closed(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef, names: set[str]
) -> None:
    location = file.location_of_node(class_node)
    has_other_base = any(not (isinstance(base, ast.Name) and base.id == "object") for base in class_node.bases)
    if has_other_base or class_node.keywords or class_node.decorator_list:
        raise _unsupported(f"{class_node.name} has a base class, class keyword or decorator.", location)
    module = context.bindings.module_of_file(file.path)
    class_scope = module.scope_of(class_node)
    bound_in_class = class_scope.bound_names & (names | _ATTRIBUTE_HOOKS)
    if bound_in_class:
        raise _unsupported(f"{class_node.name} defines {sorted(bound_in_class)[0]} in its body.", location)
    definitions = [o for o in module.occurrences_of_node(class_node) if o.role is OccurrenceRole.DEFINITION]
    class_symbol: Symbol = definitions[0].symbol
    if len(context.bindings.binding_occurrences_of(class_symbol)) != 1:
        raise _unsupported(f"The name {class_node.name} is bound more than once.", location)
    for occurrence in context.bindings.occurrences_with_origin(class_symbol):
        if occurrence.role in (OccurrenceRole.DEFINITION, OccurrenceRole.IMPORT_BINDING, OccurrenceRole.IMPORT_SOURCE_NAME):
            continue
        use_file = context.file(occurrence.file)
        parent = context.parents.of(use_file, occurrence.node)
        if not (isinstance(parent, ast.Call) and parent.func is occurrence.node):
            raise _unsupported(
                f"{class_node.name} is used other than by calling it (such as a base class or a value), so objects "
                "of other types may share the attribute.",
                use_file.location_of_offsets(occurrence.start_offset, occurrence.end_offset),
            )


def _find_dynamic_attribute_access(
    context: AnalyzedWorkspace, names: set[str]
) -> Iterator[tuple[DynamicAccess, str, Location]]:
    format_field = re.compile(r"\{[^{}]*\.(" + "|".join(map(re.escape, sorted(names))) + r")\b")
    for file in context.workspace.files.values():
        module = context.bindings.module_of_file(file.path)
        names_given_to_getattr_and_relatives = {
            id(call.args[1])
            for call in ast.walk(file.tree)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id in _BUILTINS_TAKING_AN_ATTRIBUTE_NAME
            and len(call.args) >= 2
        }
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in names or format_field.search(node.value):
                    if id(node) in names_given_to_getattr_and_relatives:
                        access = DynamicAccess.GETATTR
                    else:
                        access = DynamicAccess.MATCHING_STRINGS
                    yield access, f"the string {node.value!r}", file.location_of_node(node)
            elif isinstance(node, ast.Attribute) and node.attr in _ATTRIBUTES_REACHING_ATTRIBUTE_NAMES:
                if node.attr in ("__dict__", "__class__"):
                    access = DynamicAccess.NAMESPACE_DICT
                else:
                    access = DynamicAccess.GETATTR
                yield access, f"the use of .{node.attr}", file.location_of_node(node)
            elif isinstance(node, ast.Name):
                builtin_occurrences = [
                    o for o in module.occurrences_of_node(node) if o.symbol.kind is SymbolKind.BUILTIN
                ]
                if not builtin_occurrences:
                    continue
                if node.id in _BUILTINS_RUNNING_CODE_OR_LISTING_ATTRIBUTES:
                    access = access_of_builtin(context, node.id, builtin_occurrences[0])
                    yield access, f"a use of {node.id}", file.location_of_node(node)
                elif node.id in _BUILTINS_TAKING_AN_ATTRIBUTE_NAME:
                    call = context.parents.of(file, node)
                    is_called_with_literal_name = (
                        isinstance(call, ast.Call)
                        and call.func is node
                        and len(call.args) >= 2
                        and isinstance(call.args[1], ast.Constant)
                    )
                    if not is_called_with_literal_name:
                        description = f"a use of {node.id} with a name that is not a literal"
                        yield DynamicAccess.GETATTR, description, file.location_of_node(node)


def check_dynamic_attribute_access(
    context: AnalyzedWorkspace, old_name: str, new_name: str, allowed: frozenset[DynamicAccess]
) -> list[RefactoringWarning]:
    warnings = []
    for access, description, location in _find_dynamic_attribute_access(context, {old_name, new_name}):
        message = f"{description} in {location.file} may use the attribute by its spelling"
        if access not in allowed:
            raise RefusalError(
                RenameRefusalCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{message}, which Rename cannot follow.",
                location,
                suggestion_to_allow(access),
            )
        warnings.append(
            RefactoringWarning(
                DYNAMIC_ACCESS_WARNING, f"{message}; the rename can change what the program does.", location
            )
        )
    return warnings
