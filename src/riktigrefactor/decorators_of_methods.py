"""What the decorators of a method make of it, when all of them are known: those of Python and of its standard library.

None of these uses the name of the method, other than in a text, and all of them give it the object or the class that
Python gives a method. `cached_property` keeps the value on the object under the name, which it gets when the class is made.
"""

from __future__ import annotations

import ast
import enum

from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile


class Made(enum.Enum):
    METHOD = "method"
    STATIC_METHOD = "static method"
    CLASS_METHOD = "class method"
    PROPERTY = "property"
    PART_OF_PROPERTY = "part of a property"
    """By `@total.setter`: it is kept under the name of the property that it adds to."""


_DESCRIPTORS = {
    "property": Made.PROPERTY,
    "functools.cached_property": Made.PROPERTY,
    "staticmethod": Made.STATIC_METHOD,
    "classmethod": Made.CLASS_METHOD,
}
_CALLED_WITH_ARGUMENTS = {"functools.lru_cache"}
_GIVING_A_FUNCTION = {
    "abc.abstractmethod",
    "contextlib.asynccontextmanager",
    "contextlib.contextmanager",
    "functools.cache",
    *_CALLED_WITH_ARGUMENTS,
}
_GIVING_BACK_WHAT_THEY_GET = {
    "typing.final",
    "typing.override",
    "typing_extensions.final",
    "typing_extensions.override",
}
_ACCESSORS = {"deleter", "getter", "setter"}


def what_decorators_make(
    context: AnalyzedWorkspace,
    file: SourceFile,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
) -> Made | None:
    """None when a decorator is not known, or when Python may not accept them in this order."""
    made = None
    gives_a_function = False
    for decorator in method.decorator_list:
        path = _path_of_decorator(context, file, decorator)
        if path in _GIVING_BACK_WHAT_THEY_GET:
            continue
        if path in _GIVING_A_FUNCTION:
            gives_a_function = True
            continue
        found = _DESCRIPTORS.get(path or "")
        if is_accessor_of(decorator, method.name):
            found = Made.PART_OF_PROPERTY
        if found is None or made is not None or gives_a_function:
            return None
        made = found
    return made or Made.METHOD


def _path_of_decorator(
    context: AnalyzedWorkspace, file: SourceFile, decorator: ast.expr
) -> str | None:
    named = decorator.func if isinstance(decorator, ast.Call) else decorator
    origin = origin_of_expression(context, file, named)
    if origin is None:
        return None
    if origin.kind is SymbolKind.BUILTIN:
        path = origin.name
    elif origin.kind is SymbolKind.EXTERNAL:
        path = f"{origin.module}.{origin.name}"
    else:
        return None
    if isinstance(decorator, ast.Call) and path not in _CALLED_WITH_ARGUMENTS:
        return None
    return path


def is_accessor_of(decorator: ast.expr, name: str) -> bool:
    """`total.setter`"""
    return (
        isinstance(decorator, ast.Attribute)
        and decorator.attr in _ACCESSORS
        and isinstance(decorator.value, ast.Name)
        and decorator.value.id == name
    )


def definitions_of_one_method(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    occurrences: list[Occurrence],
) -> list[Occurrence] | None:
    """The defs, in order, when the occurrences of a name in a class body are one def, or a property with its parts, all
    directly in the body. Their decorators are not judged when there is only one.
    """
    ordered = sorted(occurrences, key=lambda occurrence: occurrence.start_offset)
    defs = [
        o
        for o in ordered
        if o.role is OccurrenceRole.DEFINITION
        and isinstance(o.node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and o.node in class_node.body
    ]
    if len(ordered) == 1:
        return defs or None
    parts = [
        decorator.value
        for definition in defs[1:]
        for decorator in definition.function_node.decorator_list
        if isinstance(decorator, ast.Attribute)
        and is_accessor_of(decorator, definition.function_node.name)
    ]
    reads = [o for o in ordered if o not in defs]
    if (
        not defs
        or what_decorators_make(context, file, defs[0].function_node)
        is not Made.PROPERTY
        or any(
            what_decorators_make(context, file, definition.function_node)
            is not Made.PART_OF_PROPERTY
            for definition in defs[1:]
        )
        or any(
            o.role is not OccurrenceRole.READ
            or not any(o.node is part for part in parts)
            for o in reads
        )
    ):
        return None
    return defs


def is_only_a_method(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    symbol: Symbol,
) -> bool:
    """Whether nothing else in the class body binds the name or uses the function."""
    return (
        definitions_of_one_method(
            context, file, class_node, context.bindings.occurrences_of(symbol)
        )
        is not None
    )
