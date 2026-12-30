"""What is certainly a marker for a method that overrides another, as `typing.override` is.

A name is one when each statement that binds it gives it `override` of `typing` or `typing_extensions`, or a function that
only returns its argument, and at least one gives it the real one, since type checkers look for no other.
"""

from __future__ import annotations

import ast
import enum
from collections.abc import Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_set_from_outside import (
    always_binds,
    is_bound_above,
    star_import_that_may_bind,
)
from riktigrefactor.overridden_members import what_the_source_says
from riktigrefactor.protocol import Location, Position
from riktigrefactor.python_version import RUNNING_VERSION, versions_declared
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
)
from riktigrefactor.workspace import SourceFile

_FIRST_VERSION_WITH_IT = (3, 12)
_MARKER_OF_TYPING = "typing.override"
_REAL_MARKERS = {_MARKER_OF_TYPING, "typing_extensions.override"}
SPELLING = _MARKER_OF_TYPING.partition(".")[2]
"""Written so because riktig-py takes a string that is only this name for one that may look for a new global, and one with
the name below for one that may read the marker, also in its own source."""
_ATTRIBUTE_THAT_IT_SETS = f"__{SPELLING}__"


class _Kind(enum.Enum):
    REAL = "real"
    FALLBACK = "fallback"
    ANOTHER = "another"


def is_certainly_a_marker(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    kinds = _kinds_of(context, symbol, frozenset())
    return _Kind.REAL in kinds and _Kind.ANOTHER not in kinds


def _kinds_of(
    context: AnalyzedWorkspace, symbol: Symbol, seen: frozenset[Symbol]
) -> set[_Kind]:
    """What each statement that binds it gives it, with `ANOTHER` where it may be something else or unbound."""
    if symbol.kind is SymbolKind.EXTERNAL:
        is_real = f"{symbol.module}.{symbol.name}" in _REAL_MARKERS
        return {_Kind.REAL if is_real else _Kind.ANOTHER}
    if symbol.kind is not SymbolKind.BINDING or symbol in seen:
        return {_Kind.ANOTHER}
    kinds: set[_Kind] = set()
    for binding in context.bindings.binding_occurrences_of(symbol):
        kinds |= _kinds_given_by(context, binding, seen | {symbol})
    if symbol.is_module_global and _may_be_another_or_unbound(context, symbol):
        kinds.add(_Kind.ANOTHER)
    return kinds


def _kinds_given_by(
    context: AnalyzedWorkspace, binding: Occurrence, seen: frozenset[Symbol]
) -> set[_Kind]:
    if isinstance(binding.node, ast.FunctionDef):
        is_fallback = _only_returns_its_argument(binding.node)
        return {_Kind.FALLBACK if is_fallback else _Kind.ANOTHER}
    module = context.bindings.module_of_file(binding.file)
    imported = [
        occurrence
        for occurrence in module.occurrences_of_node(binding.node)
        if occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME
    ]
    if len(imported) != 1 or imported[0].alternatives:
        return {_Kind.ANOTHER}
    return _kinds_of(context, imported[0].symbol, seen)


def _only_returns_its_argument(function: ast.FunctionDef) -> bool:
    arguments = function.args
    parameters = [*getattr(arguments, "posonlyargs", []), *arguments.args]
    has_others = arguments.vararg or arguments.kwonlyargs or arguments.kwarg
    if function.decorator_list or has_others or len(parameters) != 1:
        return False
    has_docstring = ast.get_docstring(function, clean=False) is not None
    body = function.body[int(has_docstring) :]
    return (
        len(body) == 1
        and isinstance(body[0], ast.Return)
        and isinstance(body[0].value, ast.Name)
        and body[0].value.id == parameters[0].arg
    )


def _may_be_another_or_unbound(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    file = context.bindings.modules[symbol.module].file
    return (
        not any(_binds_on_each_path(one, symbol.name) for one in file.tree.body)
        or any(
            occurrence.role is OccurrenceRole.DELETE
            for occurrence in context.bindings.occurrences_of(symbol)
        )
        or f"{symbol.module}.{symbol.name}" in context.workspace.modules
        or star_import_that_may_bind(context, file, symbol.name) is not None
    )


def _binds_on_each_path(statement: ast.stmt, name: str) -> bool:
    """Also `if` with `else`, and `try` with `except`, when each of their branches binds the name."""

    def one_binds(statements: list[ast.stmt]) -> bool:
        return any(_binds_on_each_path(one, name) for one in statements)

    if isinstance(statement, ast.If):
        return one_binds(statement.body) and one_binds(statement.orelse)
    if isinstance(statement, ast.Try):
        return one_binds(statement.body) and all(
            one_binds(handler.body) for handler in statement.handlers
        )
    return always_binds(statement, name)


def is_bound_on_each_path_above(
    context: AnalyzedWorkspace, symbol: Symbol, statement: ast.stmt
) -> bool:
    """Whether the statements of the module above this one certainly bind the global."""
    body = context.bindings.modules[symbol.module].file.tree.body
    above = body[: body.index(statement)]
    return any(_binds_on_each_path(one, symbol.name) for one in above)


# ---- in a file -------------------------------------------------------------------------------------------------------


def is_a_marker(
    context: AnalyzedWorkspace, file: SourceFile, decorator: ast.expr
) -> bool:
    symbol = _global_or_variable(context, file, decorator) or what_the_source_says(
        context, file, decorator
    )
    return symbol is not None and is_certainly_a_marker(context, symbol)


def looks_like_a_marker(decorator: ast.expr) -> bool:
    if isinstance(decorator, ast.Call):
        decorator = decorator.func
    return SPELLING in (
        getattr(decorator, "id", None),
        getattr(decorator, "attr", None),
    )


def _global_or_variable(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> Symbol | None:
    """What binds the name, which can be several statements, unlike what `what_the_source_says` finds."""
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(node)
    if len(occurrences) != 1 or occurrences[0].alternatives:
        return None
    [occurrence] = occurrences
    return occurrence.symbol if occurrence.symbol.kind is SymbolKind.BINDING else None


def markers_above(
    context: AnalyzedWorkspace, file: SourceFile, statement: ast.stmt
) -> Iterator[str]:
    """How code below the statements above this one of the module can write a marker."""
    module = context.bindings.module_of_file(file.path)
    for name in sorted(
        module.module_level_names, key=lambda name: (name != SPELLING, name)
    ):
        symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
        if is_certainly_a_marker(context, symbol) and is_bound_on_each_path_above(
            context, symbol, statement
        ):
            yield name
    if not typing_has_it_on_every_version(context, file):
        return
    for name in sorted(module.module_level_names):
        symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
        if context.bindings.origin_of(symbol) == Symbol(
            SymbolKind.EXTERNAL, "typing", (), ""
        ) and is_bound_above(context, symbol, statement):
            yield f"{name}.{SPELLING}"


def typing_has_it_on_every_version(
    context: AnalyzedWorkspace, file: SourceFile
) -> bool:
    """Whether each version of Python that the project declares to accept has `typing.override`, and also the one that is
    checked, which alone counts for a project that declares none.
    """
    declared = versions_declared(context.workspace.root, file.path)
    accepted = [RUNNING_VERSION] if declared is None else [*declared, RUNNING_VERSION]
    return declared != () and min(accepted) >= _FIRST_VERSION_WITH_IT


# ---- readers ---------------------------------------------------------------------------------------------------------


def where_a_marker_may_be_read(context: AnalyzedWorkspace) -> Location | None:
    """Where code spells the attribute that `typing.override` sets, as a name or in a string that is not a docstring."""
    for occurrence in context.bindings.occurrences:
        if occurrence.source_name == _ATTRIBUTE_THAT_IT_SETS:
            file = context.file(occurrence.file)
            return file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if _is_text_that_spells_it(context, file, node) or (
                _ATTRIBUTE_THAT_IT_SETS in getattr(node, "kwd_attrs", ())
            ):
                return file.location_of_node(node)
    for path, text in context.workspace.scripts.items():
        if _ATTRIBUTE_THAT_IT_SETS in words_in_text(text):
            return Location(path, Position(1, 1), Position(1, 1))
    return None


def _is_text_that_spells_it(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, (str, bytes)):
        return False
    text = node.value
    if isinstance(text, bytes):
        text = text.decode("latin-1")
    return (
        SPELLING in text
        and _ATTRIBUTE_THAT_IT_SETS in words_in_text(text)
        and not isinstance(context.parents.of(file, node), ast.Expr)
    )
