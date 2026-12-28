"""Closed classes: module-level classes whose instances the whole workspace shows.

A class is closed when it has no base other than `object`, no class keyword, decorator, or `__getattribute__`, is bound
once, and is used only by calling it; then `self` in its undecorated methods is an instance of it and of nothing else.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator

from riktigrefactor.decorators_of_methods import is_only_a_method
from riktigrefactor.dynamic_access import AnalyzedWorkspace, reads_that_make_a_module
from riktigrefactor.names_in_strings import (
    find_access_by_spelling,
    global_may_be_rebound,
)
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    attribute_names_spelled_by,
    mangled_name,
)
from riktigrefactor.workspace import SourceFile

METHODS_RECEIVING_THE_CLASS = {"__new__", "__init_subclass__", "__class_getitem__"}


def class_whose_self_is(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> ast.ClassDef | None:
    """The class C when `name` is the first parameter of an undecorated method of C, only ever read."""
    found = method_whose_first_parameter_is(context, file, name)
    if found is None:
        return None
    class_node, method = found
    if method.decorator_list or method.name in METHODS_RECEIVING_THE_CLASS:
        return None
    return class_node


def method_whose_first_parameter_is(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> tuple[ast.ClassDef, ast.FunctionDef | ast.AsyncFunctionDef] | None:
    """The class and its method when `name` is the first parameter of the method, only ever read, and the class body
    does not use the method. A decorator can give the method another first argument.
    """
    module = context.bindings.module_of_file(file.path)
    occurrences = module.occurrences_of_node(name)
    if len(occurrences) != 1:
        return None
    parameter_symbol = occurrences[0].symbol
    uses = context.bindings.occurrences_of(parameter_symbol)
    parameters = [o for o in uses if o.role is OccurrenceRole.PARAMETER]
    if len(parameters) != 1 or any(
        o.role not in (OccurrenceRole.PARAMETER, OccurrenceRole.READ) for o in uses
    ):
        return None
    method = parameters[0].scope.node
    if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    positional = [*method.args.posonlyargs, *method.args.args]
    if not positional or positional[0] is not parameters[0].node:
        return None
    class_node = context.parents.of(file, method)
    if not isinstance(class_node, ast.ClassDef):
        return None
    method_definitions = [
        o
        for o in module.occurrences_of_node(method)
        if o.role is OccurrenceRole.DEFINITION
    ]
    if len(method_definitions) != 1 or not is_only_a_method(
        context, file, class_node, method_definitions[0].symbol
    ):
        return None
    return class_node, method


def why_the_class_cannot_be_named_at(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, class_name: str
) -> str | None:
    """Why code that takes the place of the node cannot reach a class of the module by its name."""
    module = context.bindings.module_of_file(file.path)
    around = context.parents.of(file, node)
    innermost_class = None
    while around is not None and around is not file.tree:
        scope = module.scope_of(around)
        type_parameters = {
            parameter.name for parameter in getattr(around, "type_params", None) or []
        }
        if class_name in type_parameters or (
            scope is not None and class_name in scope.bound_names
        ):
            return f"is in a scope that binds {class_name}, which would hide the class"
        if innermost_class is None and isinstance(around, ast.ClassDef):
            innermost_class = around
        around = context.parents.of(file, around)
    if (
        innermost_class is not None
        and mangled_name(class_name, innermost_class.name) != class_name
    ):
        return (
            f"is in the class {innermost_class.name}, where Python reads the private name {class_name} as "
            f"{mangled_name(class_name, innermost_class.name)}"
        )
    return None


def symbol_of_class(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> Symbol:
    module = context.bindings.module_of_file(file.path)
    definitions = [
        o
        for o in module.occurrences_of_node(class_node)
        if o.role is OccurrenceRole.DEFINITION
    ]
    return definitions[0].symbol


def why_class_definition_is_not_closed(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> str | None:
    """What in the definition of the class, or in the bindings of its name, keeps it from being closed."""
    module = context.bindings.module_of_file(file.path)
    has_only_builtin_object_bases = all(
        isinstance(base, ast.Name)
        and base.id == "object"
        and context.bindings.meanings.of_expression(file, base).certain
        == Symbol(SymbolKind.BUILTIN, "", (), "object")
        for base in class_node.bases
    )
    if class_node not in file.tree.body:
        return "is not defined at the top level of the module"
    if (
        not has_only_builtin_object_bases
        or class_node.keywords
        or class_node.decorator_list
    ):
        return "has a base class, class keyword or decorator"
    if "__getattribute__" in module.existing_scope_of(class_node).bound_names:
        return "defines __getattribute__"
    class_symbol = symbol_of_class(context, file, class_node)
    if len(
        context.bindings.binding_occurrences_of(class_symbol)
    ) != 1 or global_may_be_rebound(context, class_symbol):
        return "is bound more than once, or may be replaced by other code"
    return None


def why_a_class_may_have_unseen_subclasses(
    context: AnalyzedWorkspace, class_symbol: Symbol
) -> str | None:
    """`runpy.run_module("lib")["Order"]` and `module_from_spec(...)` give a class that no use of its name shows, and so
    does `object.__subclasses__()`; a subclass of it can define the methods of the class again.
    So can code that reaches the class by its spelling, such as `getattr(module, "Order")`.
    """
    key = ("why-a-class-may-have-unseen-subclasses", class_symbol)
    if key not in context.cache:
        context.cache[key] = _find_why_a_class_may_have_unseen_subclasses(
            context, class_symbol
        )
    return context.cache[key]


def look_for_unseen_subclasses(
    context: AnalyzedWorkspace, class_symbols: Iterable[Symbol]
) -> None:
    """Remembers for all the classes at once when nothing reaches any of them by its spelling, which is the usual case."""
    symbols = list(class_symbols)
    key = ("nothing-reaches-by-spelling", frozenset(symbols))
    if len(symbols) > 1 and key not in context.cache:
        context.cache[key] = not any(
            find_access_by_spelling(context, symbols, follows_star_imports=True)
        )
        if context.cache[key]:
            context.cache.update(
                {("nothing-reaches-by-spelling", symbol): True for symbol in symbols}
            )


def _find_why_a_class_may_have_unseen_subclasses(
    context: AnalyzedWorkspace, class_symbol: Symbol
) -> str | None:
    accesses: Iterable[tuple[DynamicAccess, str, Location | None]] = []
    if not context.cache.get(("nothing-reaches-by-spelling", class_symbol)):
        accesses = find_access_by_spelling(
            context, [class_symbol], follows_star_imports=True
        )
    known_uses = set()
    for occurrence in context.bindings.occurrences_with_origin(class_symbol):
        file = context.file(occurrence.file)
        known_uses.add(
            file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
        )
        if isinstance(occurrence.node, ast.Attribute):
            known_uses.add(file.location_of_node(occurrence.node.value))
    for _, description, location in accesses:
        if location not in known_uses:
            return f"may be reached by its spelling, by {description}"
    key = "why-a-class-may-have-unseen-subclasses"
    if key not in context.cache:
        found = None
        for occurrence in reads_that_make_a_module(context):
            found = f"may be reached by {occurrence.source_name} in {occurrence.file}"
            break
        else:
            for file in context.workspace.files.values():
                if any(
                    "__subclasses__" in attribute_names_spelled_by(node)
                    for node in ast.walk(file.tree)
                ):
                    found = f"may be reached by __subclasses__ in {file.path}"
                    break
        context.cache[key] = found
    return context.cache[key]


_ROLES_THAT_ONLY_NAME_IT = {
    OccurrenceRole.DEFINITION,
    OccurrenceRole.IMPORT_BINDING,
    OccurrenceRole.IMPORT_SOURCE_NAME,
}


def uses_of_class_other_than_calls(
    context: AnalyzedWorkspace, class_symbol: Symbol
) -> Iterator[Location]:
    """Where the class is used other than by calling it, such as a base class or a value.

    A call of what may or may not be the class, as through an import that depends on the import root, is a call too.
    """
    for occurrence in context.bindings.occurrences_with_origin(class_symbol):
        is_attribute_of_class = (
            occurrence.role is OccurrenceRole.IMPORT_BINDING
            and occurrence.scope.kind is ScopeKind.CLASS
        )
        if occurrence.role in _ROLES_THAT_ONLY_NAME_IT and not is_attribute_of_class:
            continue
        use_file = context.file(occurrence.file)
        parent = context.parents.of(use_file, occurrence.node)
        is_call = isinstance(parent, ast.Call) and parent.func is occurrence.node
        if (
            is_call
            and class_symbol
            in context.bindings.meanings.of_expression(
                use_file, occurrence.node
            ).possible
        ):
            continue
        yield use_file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
