"""Rename: renames a local, parameter, function, class, or module-level name and every reference to it.

See docs/rename.md. The steps follow the specification's algorithm:
  1. Resolve the symbols at the cursor, and close them over imports: `from m import x` (without `as`) makes the
     importing module's name the same name as `m.x`, so they are renamed together.
  2. Refuse what is not a plain name: attributes (anything reached with `obj.name`, which includes everything
     bound in a class body), builtins, names from outside the workspace, names the runtime looks up by
     spelling (dunder names), and names that dynamic code may use by spelling.
  3. Parameters can be passed by keyword: renaming one needs every call that may pass it to be found.
  4. Edit every occurrence (and the matching strings of `__all__`), then run the re-binding check.
"""

from __future__ import annotations

import argparse
import ast
import builtins
import functools
import keyword
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.class_namespaces import lookup_in_a_class_that_may_not_be_plain
from riktigrefactor.closed_classes import symbol_of_class
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_dynamic_access,
    runpy_reads,
    suggestion_to_allow,
)
from riktigrefactor.function_uses import only_describes_the_function
from riktigrefactor.imports_of_another_file import ambiguous_imports, files_led_through
from riktigrefactor.instance_attributes import (
    check_dynamic_attribute_access,
    class_whose_instance_attribute_is_at,
    uses_of_instance_attribute,
)
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
    names_of_submodules,
)
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_in_build_files import build_file_mentioning, module_spelling
from riktigrefactor.names_in_strings import (
    find_strings_naming_globals,
    global_may_be_rebound,
    texts_reaching_function,
)
from riktigrefactor.names_in_stubs import stub_declaring
from riktigrefactor.names_of_test_frameworks import (
    PytestUse,
    gets_arguments_by_name,
    may_be_fixture,
    module_name_role,
    pytest_name_role,
    uses_pytest,
)
from riktigrefactor.names_set_from_outside import (
    may_be_a_builtin,
    why_global_may_be_unbound,
)
from riktigrefactor.outside_callers import why_outside_code_may_call
from riktigrefactor.protocol import (
    ALL_DYNAMIC_ACCESSES,
    DynamicAccess,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    RenameRequest,
    Result,
    Success,
    TextEdit,
    allow_open_class_from_options,
    allowed_dynamic_accesses_from_options,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.rename_allow_list import (
    is_renameable,
    occurrence_that_is_not_allowed,
    syntax_not_understood_in,
)
from riktigrefactor.rename_codes import (
    DYNAMIC_ACCESS_WARNING,
    STRING_MATCHES_NAME_WARNING,
    RenameRefusalCodes,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    DynamicNameUse,
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
)
from riktigrefactor.soft_keywords import SOFT_KEYWORDS
from riktigrefactor.source_files import without_suffix
from riktigrefactor.spelled_names import is_spelled_nowhere
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.star_imports import (
    globals_given_by_star_imports,
    is_of_one_module_of_the_workspace,
    modules_that_star_imports_mean,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import (
    warnings_about_attribute,
    warnings_about_renaming,
)
from riktigrefactor.workspace import SourceFile, Workspace

_BINDING_CHANGED_MARKERS = (
    " binds to ",
    "would be the same symbol",
    "do not bind to the same symbols",
)


def _refuse(code: str, message: str, location: Location | None = None) -> RefusalError:
    return RefusalError(code, message, location)


def _location_of(bindings: WorkspaceBindings, occurrence: Occurrence) -> Location:
    return bindings.workspace.files[occurrence.file].location_of_offsets(
        occurrence.start_offset, occurrence.end_offset
    )


@dataclass(frozen=True)
class RenamePlan:
    """A rename's edits and the symbols it renames, before the re-binding check (see `verify_rename_plan`)."""

    edits: tuple[TextEdit, ...]
    renamed_symbols: dict[Symbol, str]
    warnings: tuple[RefactoringWarning, ...]
    occurrences_keeping_their_name: frozenset[tuple[str, int]] = frozenset()


@returning_refusals
def rename(request: RenameRequest, workspace: Workspace) -> Result:
    plan = plan_rename(request, workspace)
    verify_rename_plan(workspace, plan)
    return Success(workspace.root_text, plan.edits, plan.warnings)


def plan_rename(request: RenameRequest, workspace: Workspace) -> RenamePlan:
    """Checks every precondition except the re-binding check, and returns the edits; raises `RefusalError` to refuse."""
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    offset = file.offset_of_position(request.position)
    bindings = analyze_workspace(workspace)
    context = AnalyzedWorkspace(workspace, bindings)
    _refuse_syntax_not_understood(workspace)

    at_cursor = bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    for occurrence in at_cursor:
        class_node = class_whose_instance_attribute_is_at(context, occurrence)
        if class_node is not None:
            return _plan_instance_attribute_rename(
                context, class_node, occurrence, request
            )
        _refuse_unsupported_kind(context, occurrence, occurrence.symbol)
    start = {occurrence.symbol for occurrence in at_cursor}
    symbols = _close_over_imports(context, start, follows_star_imports=True)
    follows_star_imports = _star_imports_can_be_followed(
        context, symbols, request.new_name
    )
    if not follows_star_imports:
        symbols = _close_over_imports(context, start, follows_star_imports=False)
    occurrences = _occurrences_to_rename(context, symbols)
    not_allowed = occurrence_that_is_not_allowed(occurrences)
    if not_allowed is not None:
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE,
            f"{not_allowed.source_name} is used in a way that Rename does not support.",
            _location_of(bindings, not_allowed),
        )
    old_spellings = {occurrence.source_name for occurrence in occurrences}

    new_name = request.new_name
    _check_new_name(new_name)
    _check_old_names(context, occurrences)
    if old_spellings == {new_name}:
        return RenamePlan((), {}, ())

    _refuse_ambiguous_class_lookups(context, symbols)
    _refuse_lookups_by_a_metaclass(context, occurrences)
    _refuse_falling_back_to_a_builtin(context, symbols, new_name)
    allowed = request.allowed_dynamic_accesses
    for symbol in symbols:
        if symbol.is_module_global or (
            symbol.scope and symbol.scope[-1].kind is ScopeKind.CLASS
        ):
            module = context.workspace.modules.get(symbol.module)
            if module is not None:
                _refuse_names_in_build_files(context, symbol.name, module)
    for symbol in symbols:
        if symbol.kind is SymbolKind.BINDING:
            _refuse_names_in_stubs(
                context, symbol, context.bindings.modules[symbol.module].file
            )
    _refuse_imports_by_another_module_name(context, symbols)
    _refuse_imports_that_may_mean_another_file(context, symbols, occurrences)
    _refuse_dynamic_access(
        context,
        symbols,
        new_name,
        allowed,
        follows_star_imports=follows_star_imports,
    )
    _refuse_names_of_test_frameworks(context, symbols, new_name)
    _refuse_submodule_name_clash(context, symbols, new_name)
    if DynamicAccess.MAIN_IMPORT not in allowed:
        _refuse_main_module_reach(context, symbols)
    _refuse_string_annotations(context, symbols, new_name)
    parameter_warnings = [
        warning
        for symbol in symbols
        for warning in _check_parameter(
            context, symbol, new_name, DynamicAccess.KWARGS in allowed
        )
    ]

    edits = [
        workspace.edit(
            occurrence.file, occurrence.start_offset, occurrence.end_offset, new_name
        )
        for occurrence in occurrences
    ]
    edits.extend(_edits_for_observable_source_text(context, occurrences))
    string_edits = _dunder_all_edits(
        context, symbols, new_name, follows_star_imports=follows_star_imports
    )
    edits.extend(string_edits.edits)
    _refuse_strings_that_may_be_types(
        context, symbols, new_name, string_edits.updated_spans
    )
    warnings = _string_warnings(context, symbols, string_edits.updated_spans)
    if allowed:
        warnings.extend(_dynamic_access_warnings(context, symbols, new_name))
        warnings.extend(parameter_warnings)
    warnings.extend(
        warnings_about_renaming(
            context,
            {symbol for symbol in symbols if symbol.kind is SymbolKind.BINDING},
            f"would have to use the new name, {new_name}",
        )
    )
    renamed_symbols = dict.fromkeys(symbols, new_name)
    return RenamePlan(
        tuple(sorted(edits, key=_edit_order)), renamed_symbols, tuple(warnings)
    )


def _plan_instance_attribute_rename(
    context: AnalyzedWorkspace,
    class_node: ast.ClassDef,
    cursor: Occurrence,
    request: RenameRequest,
) -> RenamePlan:
    new_name = request.new_name
    _check_new_name(new_name)
    _check_old_names(context, [cursor])
    if cursor.source_name == new_name:
        return RenamePlan((), {}, ())
    _refuse_names_in_build_files(context, cursor.symbol.name, context.file(cursor.file))
    _refuse_names_in_stubs(context, cursor.symbol, context.file(cursor.file))
    uses = uses_of_instance_attribute(
        context, class_node, cursor, new_name, request.allow_open_class
    )
    occurrences = uses.occurrences_to_rename
    _check_old_names(context, occurrences)
    warnings = check_dynamic_attribute_access(
        context, cursor.symbol.name, new_name, request.allowed_dynamic_accesses
    )
    edits = [
        context.workspace.edit(
            occurrence.file, occurrence.start_offset, occurrence.end_offset, new_name
        )
        for occurrence in occurrences
    ]
    edits.extend(_edits_for_observable_source_text(context, occurrences))
    return RenamePlan(
        tuple(sorted(edits, key=_edit_order)),
        {cursor.symbol: new_name},
        (
            *uses.open_class_warnings,
            *warnings,
            *warnings_about_attribute(
                context,
                symbol_of_class(context, context.file(cursor.file), class_node),
                cursor.symbol.name,
                f"would have to use the new name, {new_name}",
            ),
        ),
        frozenset(
            (occurrence.file, occurrence.start_offset)
            for occurrence in uses.other_classes_occurrences
        ),
    )


def _edit_order(edit: TextEdit) -> tuple[str, int, int]:
    return edit.file, edit.start.line, edit.start.column


def verify_rename_plan(workspace: Workspace, plan: RenamePlan) -> None:
    """The re-binding check of a planned rename; raises `RefusalError` to refuse."""
    if not plan.edits:
        return
    new_name = next(iter(plan.renamed_symbols.values()))
    try:
        verify_edits(
            workspace,
            plan.edits,
            renamed_symbols=plan.renamed_symbols,
            occurrences_keeping_their_name=plan.occurrences_keeping_their_name,
        )
    except RefusalError as error:
        if error.code != RefusalCodes.INTERNAL_VERIFICATION_FAILED:
            raise
        if any(marker in error.message for marker in _BINDING_CHANGED_MARKERS):
            raise _refuse(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"After the rename, a name would refer to something else: {error.message}",
            ) from error
        if "does not compile" in error.message and new_name not in SOFT_KEYWORDS:
            raise _refuse(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"The renamed program would not compile, because the new name collides with another name: {error.message}",
            ) from error
        if new_name in SOFT_KEYWORDS and (
            "parse" in error.message or "compile" in error.message
        ):
            raise _refuse(
                RenameRefusalCodes.INVALID_IDENTIFIER,
                f"{new_name} is a soft keyword, and using it here changes how the program parses.",
            ) from error
        raise


# ---- symbols at the cursor -------------------------------------------------------------------------------


def _refuse_unsupported_kind(
    context: AnalyzedWorkspace, occurrence: Occurrence, symbol: Symbol
) -> None:
    location = _location_of(context.bindings, occurrence)
    name = occurrence.source_name
    kind = symbol.kind
    if kind is SymbolKind.ATTRIBUTE or (
        kind is SymbolKind.BINDING
        and symbol.scope
        and symbol.scope[-1].kind is ScopeKind.CLASS
    ):
        raise _refuse(
            RenameRefusalCodes.ATTRIBUTE_NOT_SUPPORTED,
            f"{name} is an attribute of a class or an object; Rename supports names only, not attributes.",
            location,
        )
    if kind is SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE:
        raise _refuse(
            RenameRefusalCodes.KEYWORD_CALLEE_UNKNOWN,
            f"The function that is called with the keyword {name}= cannot be determined, so its parameter is unknown.",
            location,
        )
    if kind is SymbolKind.BUILTIN:
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE, f"{name} is a builtin name.", location
        )
    if kind is SymbolKind.KEYWORD_OF_BUILTIN:
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE,
            f"{name} is a parameter of a builtin.",
            location,
        )
    if kind is SymbolKind.MODULE:
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE,
            f"{name} is a module; renaming modules is not supported.",
            location,
        )
    if kind is SymbolKind.EXTERNAL:
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE,
            f"{name} comes from outside the workspace.",
            location,
        )
    if kind is SymbolKind.UNRESOLVED_NAME:
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE,
            f"{name} is not defined in the workspace.",
            location,
        )
    if not is_renameable(symbol) or occurrence_that_is_not_allowed([occurrence]):
        raise _refuse(
            RenameRefusalCodes.NOT_RENAMEABLE,
            f"{name} is not a kind of name that Rename supports.",
            location,
        )


def _refuse_syntax_not_understood(workspace: Workspace) -> None:
    for file in workspace.files.values():
        node = syntax_not_understood_in(file.tree)
        if node is not None:
            raise _refuse(
                RenameRefusalCodes.SYNTAX_NOT_SUPPORTED,
                f"{file.path} contains syntax that Rename does not know: {type(node).__name__}.",
            )


def _same_span_partners(
    context: AnalyzedWorkspace, occurrence: Occurrence
) -> list[Occurrence]:
    module = context.bindings.module_of_file(occurrence.file)
    return [
        other
        for other in module.occurrences_of_node(occurrence.node)
        if other is not occurrence and other.span == occurrence.span
    ]


def _close_over_imports(
    context: AnalyzedWorkspace, start: set[Symbol], *, follows_star_imports: bool
) -> set[Symbol]:
    """`from m import x` binds the local name x to m.x under the same spelling, so both are renamed together."""
    included: set[Symbol] = set()
    known_names: set[Symbol] = set()
    queue = list(start)
    while queue:
        symbol = queue.pop()
        if symbol in included:
            continue
        included.add(symbol)
        if follows_star_imports:
            given = _names_that_star_imports_give(context, symbol)
            known_names.update(given)
            queue += given
        _refuse_two_imports_in_one_block(context, symbol)
        for occurrence in context.bindings.occurrences_of(symbol):
            if occurrence.role not in (
                OccurrenceRole.IMPORT_BINDING,
                OccurrenceRole.IMPORT_SOURCE_NAME,
            ):
                continue
            partners = _same_span_partners(context, occurrence)
            if (
                occurrence.role is OccurrenceRole.IMPORT_BINDING
                and not partners
                and isinstance(occurrence.node, ast.alias)
                and occurrence.node.asname is None
            ):
                raise _refuse(
                    RenameRefusalCodes.NOT_RENAMEABLE,
                    f"{occurrence.source_name} is bound by `import {occurrence.node.name}`, which names a module; "
                    "write `import ... as` first to rename the local name.",
                    _location_of(context.bindings, occurrence),
                )
            for partner in partners:
                if partner.symbol not in known_names:
                    _refuse_unsupported_kind(context, partner, partner.symbol)
                queue.append(partner.symbol)
    return included


def _star_imports_can_be_followed(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> bool:
    """Whether a rename of these globals of modules, and of what star imports give, carries over to every module that a star import takes it to.

    It does when each star import that may bind the name certainly means one module, whose `__all__`, if it has one,
    can be read (`_dunder_all_edits` changes it, or refuses); when the new name is as public as the old one, and is no
    builtin; and when nothing in the workspace spells the new name, so that it hides nothing where it arrives, however
    the modules import one another. Each of those modules must have the name from the star import alone, and a module
    that binds the name must not have it from a star import too.
    """
    bindings = context.bindings
    start = [symbol for symbol in symbols if symbol.is_module_global]
    names = {symbol.name for symbol in symbols}
    if (
        len(names) != 1
        or not all(_is_name_of_a_module(symbol) for symbol in symbols)
        or not is_spelled_nowhere(context.workspace, new_name)
        or hasattr(builtins, new_name)
    ):
        return False
    [name] = names
    if name.startswith("_") != new_name.startswith("_") or hasattr(builtins, name):
        return False
    given = [
        one
        for symbol in start
        for one in globals_given_by_star_imports(bindings, symbol)
    ]
    origins = {bindings.origin_of(symbol) for symbol in start}
    involved = {symbol.module for symbol in (*start, *given)}
    if any(
        use.kind == "star-import"
        and bindings.workspace.files[use.file].module_key in involved
        and not is_of_one_module_of_the_workspace(bindings, use)
        for use in bindings.dynamic_name_uses()
    ):
        return False
    if any(
        bindings.meanings.of_symbol(symbol).certain not in origins for symbol in start
    ):
        return False
    return all(
        {name, "__getattr__"}.isdisjoint(
            bindings.modules[one.module].module_level_names
        )
        and f"{one.module}.{name}" not in context.workspace.modules
        and bindings.meanings.of_symbol(
            Symbol(SymbolKind.UNRESOLVED_NAME, one.module, (), name)
        ).certain
        in origins
        for one in given
    )


def _names_that_star_imports_give(
    context: AnalyzedWorkspace, symbol: Symbol
) -> list[Symbol]:
    """The name in each module that a star import takes the global to, which no statement there binds."""
    return [
        Symbol(SymbolKind.UNRESOLVED_NAME, given.module, (), given.name)
        for given in globals_given_by_star_imports(context.bindings, symbol)
    ]


def _refuse_two_imports_in_one_block(
    context: AnalyzedWorkspace, symbol: Symbol
) -> None:
    """`from a import f` and then `from b import f`: renaming one would rename the other, which has nothing to do with it.

    In the branches of an `if` or `try`, they are two versions of the same name, and are renamed together.
    """
    sources: dict[int, Symbol] = {}
    for occurrence in context.bindings.binding_occurrences_of(symbol):
        if occurrence.role is not OccurrenceRole.IMPORT_BINDING or not isinstance(
            occurrence.node, ast.alias
        ):
            continue
        file = context.file(occurrence.file)
        statement = context.parents.of(file, occurrence.node)
        block = context.parents.of(file, statement)
        blocks = [
            value
            for _, value in ast.iter_fields(block)
            if isinstance(value, list) and statement in value
        ]
        for partner in _same_span_partners(context, occurrence):
            origin = context.bindings.origin_of(partner.symbol)
            if sources.setdefault(id(blocks[0]), origin) != origin:
                raise _refuse(
                    RenameRefusalCodes.NOT_RENAMEABLE,
                    f"{symbol.name} is imported from two modules, here and above, so renaming it would rename both; "
                    "write `import ... as` first, or remove the import that is not used.",
                    _location_of(context.bindings, occurrence),
                )


def _occurrences_to_rename(
    context: AnalyzedWorkspace, symbols: Iterable[Symbol]
) -> list[Occurrence]:
    by_span: dict[tuple[str, int, int], Occurrence] = {}
    for symbol in symbols:
        for occurrence in context.bindings.occurrences_of(symbol):
            by_span.setdefault((occurrence.file, *occurrence.span), occurrence)
    return sorted(by_span.values(), key=lambda o: (o.file, o.start_offset))


# ---- names ------------------------------------------------------------------------------------------------


def _check_new_name(new_name: str) -> None:
    if not new_name.isidentifier() or keyword.iskeyword(new_name):
        raise _refuse(
            RenameRefusalCodes.INVALID_IDENTIFIER,
            f"{new_name!r} is not a valid identifier.",
        )
    if unicodedata.normalize("NFKC", new_name) != new_name:
        raise _refuse(
            RenameRefusalCodes.INVALID_IDENTIFIER,
            f"{new_name!r} is not NFKC-normalized, so Python would read it as a different name.",
        )
    _check_not_special_spelling(new_name, "The new name")


def _check_not_special_spelling(name: str, description: str) -> None:
    if name.startswith("__") and name.endswith("__") and len(name) > 4:
        raise _refuse(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{description} {name} is a dunder name, which Python looks up by spelling.",
        )
    if name.startswith("__"):
        raise _refuse(
            RenameRefusalCodes.PRIVATE_NAME,
            f"{description} {name} starts with two underscores, which makes it a private name that Python mangles; "
            "Rename does not support it.",
        )


def _check_old_names(context: AnalyzedWorkspace, occurrences: list[Occurrence]) -> None:
    for occurrence in occurrences:
        _check_not_special_spelling(occurrence.source_name, "The name")


# ---- class bodies ------------------------------------------------------------------------------------------


def _refuse_lookups_by_a_metaclass(
    context: AnalyzedWorkspace, occurrences: list[Occurrence]
) -> None:
    where = lookup_in_a_class_that_may_not_be_plain(context, occurrences)
    if where is not None:
        raise _refuse(
            RenameRefusalCodes.BINDING_WOULD_CHANGE,
            "This class body looks the name up, and the metaclass of the class may have __prepare__, which can answer a name "
            "by its spelling.",
            where,
        )


def _refuse_ambiguous_class_lookups(
    context: AnalyzedWorkspace, symbols: set[Symbol]
) -> None:
    for occurrence in context.bindings.occurrences:
        if occurrence.symbol.kind is SymbolKind.ATTRIBUTE or (
            occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME
        ):
            continue  # see _refuse_imports_by_another_module_name
        if any(a in symbols for a in occurrence.alternatives):
            raise _refuse(
                RenameRefusalCodes.BINDING_WOULD_CHANGE,
                f"{occurrence.source_name} here is looked up in a class namespace first and falls back to the name "
                "being renamed; which one it reads depends on when it runs.",
                _location_of(context.bindings, occurrence),
            )


def _refuse_falling_back_to_a_builtin(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> None:
    """A read of a global that is unbound at that time finds the builtin of the same name, or raises NameError."""
    for symbol in sorted(
        (s for s in symbols if s.is_module_global), key=lambda s: s.module
    ):
        for name in (symbol.name, new_name):
            if not may_be_a_builtin(context, name):
                continue
            why = why_global_may_be_unbound(context, symbol)
            if why is not None:
                raise _refuse(
                    RenameRefusalCodes.BINDING_WOULD_CHANGE,
                    f"{name} may also be a builtin, which a read of {symbol.name} in {symbol_file(context, symbol)} finds "
                    f"while the global is unbound; {why}.",
                )


def _dynamic_access_warnings(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> list[RefactoringWarning]:
    found = [
        (description, location)
        for _, description, location in _find_all_dynamic_access(
            context, symbols, new_name
        )
    ]
    found.extend(_find_main_module_reach(context, symbols))
    return [
        RefactoringWarning(
            DYNAMIC_ACCESS_WARNING,
            f"{description} may use the name by its spelling; the rename can change what the program does.",
            location,
        )
        for description, location in found
    ]


def _find_all_dynamic_access(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> Iterator[tuple[DynamicAccess, str, Location | None]]:
    yield from find_dynamic_access(context, symbols, new_name)
    for found in find_strings_naming_globals(context, symbols, new_name):
        yield DynamicAccess.MATCHING_STRINGS, found.description, found.location


def _refuse_dynamic_access(
    context: AnalyzedWorkspace,
    symbols: set[Symbol],
    new_name: str,
    allowed: frozenset[DynamicAccess],
    *,
    follows_star_imports: bool,
) -> None:
    for access, description, location in _find_all_dynamic_access(
        context, symbols, new_name
    ):
        if access is DynamicAccess.STAR_IMPORT and follows_star_imports:
            continue
        if access not in allowed:
            raise RefusalError(
                RenameRefusalCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may use the name by its spelling, which Rename cannot follow.",
                location,
                suggestion_to_allow(access),
            )


def _refuse_names_in_build_files(
    context: AnalyzedWorkspace, name: str, file: SourceFile
) -> None:
    """A build or task file that mentions both the name and its module may name it, as `pkg.cli:main` does."""
    found = build_file_mentioning(
        context.workspace.build_files, name, module_spelling(file)
    )
    if found is not None:
        raise _refuse(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{found.path} mentions {name} and its module, so it may name it, and the file does not change.",
            found.location_of(name),
        )


def _refuse_names_in_stubs(
    context: AnalyzedWorkspace, symbol: Symbol, file: SourceFile
) -> None:
    if symbol.is_module_global or symbol.kind is SymbolKind.ATTRIBUTE:
        is_visible = True
    else:
        # A stub has the parameters of the functions of a module and of its classes, and no other local names.
        *around, function = symbol.scope
        is_visible = function.kind in (ScopeKind.CLASS, ScopeKind.FUNCTION) and all(
            key.kind in (ScopeKind.CLASS, ScopeKind.TYPE_PARAMETERS) for key in around
        )
        if function.kind is ScopeKind.FUNCTION:
            is_visible = is_visible and any(
                occurrence.role is OccurrenceRole.PARAMETER
                for occurrence in context.bindings.binding_occurrences_of(symbol)
            )
    if not is_visible:
        return
    stub = stub_declaring(
        context.workspace.stub_files, symbol.name, file.path, symbol.is_module_global
    )
    if stub is not None:
        raise _refuse(
            RenameRefusalCodes.NAME_IN_A_STUB,
            f"The stub {stub.path} has the name {symbol.name}, and stubs are not changed, so it would declare a name "
            "that no longer exists.",
            stub.location_of(symbol.name),
        )


def _refuse_names_of_test_frameworks(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> None:
    """unittest and pytest run functions and classes, and pass arguments, because of their names."""
    for symbol in symbols:
        if not symbol.is_module_global:
            continue
        old_role, new_role = module_name_role(symbol.name), module_name_role(new_name)
        if old_role == new_role:
            continue
        for occurrence in context.bindings.binding_occurrences_of(symbol):
            raise _refuse(
                RefusalCodes.RUNTIME_PROTOCOL_NAME,
                f"unittest finds {symbol.name if old_role else new_name} by its name.",
                _location_of(context.bindings, occurrence),
            )
    _refuse_names_that_pytest_looks_up(
        context, symbols, new_name, uses_pytest(context.workspace)
    )


def _refuse_names_that_pytest_looks_up(
    context: AnalyzedWorkspace,
    symbols: set[Symbol],
    new_name: str,
    pytest_use: PytestUse,
) -> None:
    """Tests, test classes, hooks, fixtures, and the parameters that pytest fills with fixtures by name."""
    collected_names_are_configured = pytest_use.collected_names_are_configured
    for symbol in symbols:
        in_a_class = bool(symbol.scope) and symbol.scope[-1].kind is ScopeKind.CLASS
        for occurrence in context.bindings.binding_occurrences_of(symbol):
            location = _location_of(context.bindings, occurrence)
            is_proven_not_a_fixture = functools.partial(
                _is_proven_not_a_fixture, context, occurrence.file
            )
            if not pytest_use.may_define_fixtures:
                is_proven_not_a_fixture = _no_decorator_makes_a_fixture
            if occurrence.role is OccurrenceRole.PARAMETER:
                function_scope = occurrence.scope
                class_name = None
                if (
                    function_scope.parent is not None
                    and function_scope.parent.kind is ScopeKind.CLASS
                ):
                    class_name = getattr(function_scope.parent.node, "name", None)
                if gets_arguments_by_name(
                    function_scope.node,
                    class_name,
                    is_proven_not_a_fixture,
                    collected_names_are_configured,
                ):
                    raise _refuse(
                        RenameRefusalCodes.PARAMETER_KEYWORD_USE_POSSIBLE,
                        f"pytest passes {symbol.name} by its name, to a test, a fixture, or a hook.",
                        location,
                    )
                continue
            if not (symbol.is_module_global or in_a_class):
                continue
            old_role = pytest_name_role(symbol.name, collected_names_are_configured)
            new_role = pytest_name_role(new_name, collected_names_are_configured)
            if old_role != new_role:
                raise _refuse(
                    RefusalCodes.RUNTIME_PROTOCOL_NAME,
                    f"pytest finds {symbol.name if old_role else new_name} by its name {old_role or new_role}.",
                    location,
                )
            if may_be_fixture(occurrence.node, is_proven_not_a_fixture):
                raise _refuse(
                    RefusalCodes.RUNTIME_PROTOCOL_NAME,
                    f"{symbol.name} may be a pytest fixture, which tests ask for by its name.",
                    location,
                )


def _no_decorator_makes_a_fixture(decorator: ast.expr) -> bool:
    return True


def _is_proven_not_a_fixture(
    context: AnalyzedWorkspace,
    path: str,
    decorator: ast.expr,
    seen: frozenset[int] = frozenset(),
) -> bool:
    """A decorator that is a builtin or comes from the standard library, which has no pytest fixtures, or the
    `.setter`, `.getter`, or `.deleter` of a property made by such decorators. A decorator of the workspace or of any
    other library may be a fixture (a wrapper of `pytest.fixture`, `pytest_cases.fixture`, say).
    """
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    accessor = (
        isinstance(target, ast.Attribute)
        and target.attr in ("setter", "getter", "deleter")
        and isinstance(target.value, ast.Name)
    )
    while isinstance(target, ast.Attribute):
        target = target.value
    if not isinstance(target, ast.Name):
        return False
    occurrences = context.bindings.module_of_file(path).occurrences_of_node(target)
    if not occurrences:
        return False
    for occurrence in occurrences:
        origin = context.bindings.origin_of(occurrence.symbol)
        if origin.kind is SymbolKind.BUILTIN:
            continue
        if (
            origin.kind is SymbolKind.EXTERNAL
            and (origin.module or "").partition(".")[0] in STANDARD_LIBRARY_MODULES
        ):
            continue
        if (
            accessor
            and origin.kind is SymbolKind.BINDING
            and _is_a_property_of_proven_decorators(context, origin, seen)
        ):
            continue
        return False
    return True


def _is_a_property_of_proven_decorators(
    context: AnalyzedWorkspace, symbol: Symbol, seen: frozenset[int]
) -> bool:
    """Every binding of the name is a `def` whose decorators are proven not to be fixtures, one of them `property` or
    an accessor of one.
    """
    bindings = context.bindings.binding_occurrences_of(symbol)
    if not bindings:
        return False
    for binding in bindings:
        definition = binding.node
        if (
            not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef))
            or not definition.decorator_list
        ):
            return False
        if id(definition) in seen:
            continue  # being checked already, further up
        inner = seen | {id(definition)}
        if not all(
            _is_proven_not_a_fixture(context, binding.file, decorator, inner)
            for decorator in definition.decorator_list
        ):
            return False
    return True


# ---- modules and packages -----------------------------------------------------------------------------------


def _refuse_submodule_name_clash(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> None:
    """A global of a package's `__init__` and a submodule of that package are both attributes of the package.

    Importing the submodule rebinds the attribute, so a global that has the submodule's name (before or after
    the rename) is overwritten or shadowed depending on the order of imports.
    """
    for symbol in symbols:
        if not symbol.is_module_global:
            continue
        module = context.bindings.modules.get(symbol.module)
        if module is None:
            continue
        submodules = names_of_submodules(context.workspace, module.file)
        for name in (symbol.name, new_name):
            if name in submodules:
                raise _refuse(
                    RenameRefusalCodes.BINDING_WOULD_CHANGE,
                    f"{name} is also the name of a submodule of the package {symbol.module}; importing the "
                    "submodule binds the same attribute of the package, so the rename could change which one wins.",
                )


def _is_main_guard(node: ast.AST) -> bool:
    if not (
        isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Name)
        and node.left.id == "__name__"
    ):
        return False
    return any(
        isinstance(c, ast.Constant) and c.value == "__main__" for c in node.comparators
    )


def workspace_imports_main(context: AnalyzedWorkspace) -> bool:
    cached = context.cache.get("imports-main")
    if cached is not None:
        return cached
    found = False
    for file in context.workspace.files.values():
        compared = {
            id(c)
            for node in ast.walk(file.tree)
            if isinstance(node, ast.Compare)
            for c in node.comparators
        }
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Import)
                and any(a.name.split(".")[0] == "__main__" for a in node.names)
            ) or (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and (node.module or "").split(".")[0] == "__main__"
            ):
                found = True
            elif (
                isinstance(node, ast.Constant)
                and node.value == "__main__"
                and id(node) not in compared
            ):
                found = True  # sys.modules["__main__"], import_module("__main__"), ...
    context.cache["imports-main"] = found
    return found


def imported_module_keys(context: AnalyzedWorkspace) -> set[str]:
    bindings = context.bindings
    keys: set[str] = set()
    for occurrence in bindings.occurrences:
        if occurrence.role is OccurrenceRole.IMPORT_BINDING:
            origin = bindings.origin_of(occurrence.symbol)
            if origin.kind is SymbolKind.MODULE:
                keys.add(origin.module)
        elif occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME:
            keys.add(occurrence.symbol.module)
    for use in bindings.dynamic_name_uses():
        if use.kind == "star-import":
            keys.add(use.detail)
    return keys


def module_may_run_as_main(context: AnalyzedWorkspace, module_key: str) -> bool:
    module = context.bindings.modules[module_key]
    if without_suffix(module.file.path).rpartition("/")[2] in ("main", "__main__"):
        return True
    if any(_is_main_guard(node) for node in ast.walk(module.file.tree)):
        return True
    return module_key not in imported_module_keys(context)


def _find_main_module_reach(
    context: AnalyzedWorkspace, symbols: set[Symbol]
) -> Iterator[tuple[str, Location | None]]:
    """`import __main__` reaches the globals of the script that runs, by attribute, from any module."""
    global_modules = sorted(
        {symbol.module for symbol in symbols if symbol.is_module_global}
    )
    if not global_modules or not workspace_imports_main(context):
        return
    for module_key in global_modules:
        yield f"the import of __main__, which can be {module_key} or hold it,", None


def _refuse_main_module_reach(context: AnalyzedWorkspace, symbols: set[Symbol]) -> None:
    for description, _ in _find_main_module_reach(context, symbols):
        raise RefusalError(
            RenameRefusalCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may read the name by its spelling as an attribute, which Rename cannot follow.",
            suggestion=suggestion_to_allow(DynamicAccess.MAIN_IMPORT),
        )


def _refuse_imports_by_another_module_name(
    context: AnalyzedWorkspace, symbols: set[Symbol]
) -> None:
    for symbol in sorted(
        (symbol for symbol in symbols if symbol.is_module_global),
        key=lambda s: (s.module, s.name),
    ):
        file = context.bindings.modules[symbol.module].file
        for other, statement in imports_that_may_reach_by_another_module_name(
            context.workspace, file, symbol.name
        ):
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"This import may reach {symbol.name} of {file.path} by another module name, as when a directory above it is an "
                "import root or a link to a directory leads to it, or may mean a module of Python with that name, so Rename cannot follow it.",
                other.location_of_node(statement),
            )


def _refuse_imports_that_may_mean_another_file(
    context: AnalyzedWorkspace, symbols: set[Symbol], occurrences: list[Occurrence]
) -> None:
    ambiguous = ambiguous_imports(context)
    if not ambiguous:
        return
    files = files_led_through(context, occurrences)
    files |= {
        symbol_file(context, symbol)
        for symbol in symbols
        if any(
            o.role is OccurrenceRole.PARAMETER
            for o in context.bindings.binding_occurrences_of(symbol)
        )
    }
    for found in ambiguous:
        if found.file.path in files or (
            found.other.path in files
            and any(not symbol.is_module_global for symbol in symbols)
        ):
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"This import may mean {found.file.path}, or {found.other.path} {found.when}, so "
                "Rename cannot know which names it reaches.",
                found.importer.location_of_node(found.statement),
            )


# ---- parameters --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _WhyCallsAreNotTraced:
    description: str
    location: Location | None = None


def _check_parameter(
    context: AnalyzedWorkspace,
    symbol: Symbol,
    new_name: str,
    is_kwargs_access_allowed: bool,
) -> list[RefactoringWarning]:
    """A parameter can be passed by keyword: every call that may do so has to be known, or there must be none.

    A `**` call passes names by their spelling, so allowing that access turns its refusal into a warning.
    """
    bindings = context.bindings
    warnings: list[RefactoringWarning] = []

    def refuse_or_warn(message: str, location: Location) -> None:
        if not is_kwargs_access_allowed:
            raise RefusalError(
                RenameRefusalCodes.PARAMETER_KEYWORD_USE_POSSIBLE,
                message,
                location,
                suggestion_to_allow(DynamicAccess.KWARGS),
            )
        warnings.append(RefactoringWarning(DYNAMIC_ACCESS_WARNING, message, location))

    parameter_occurrences = [
        o
        for o in bindings.binding_occurrences_of(symbol)
        if o.role is OccurrenceRole.PARAMETER
    ]
    for occurrence in parameter_occurrences:
        owner = occurrence.scope.node
        arguments = owner.args
        parameter = occurrence.node
        is_passed_by_keyword_possible = not (
            any(parameter is other for other in arguments.posonlyargs)
            or parameter is arguments.vararg
            or parameter is arguments.kwarg
        )
        if not is_passed_by_keyword_possible:
            continue
        _refuse_keywords_to_a_replaced_function(context, symbol, owner)
        _refuse_calls_from_outside(context, occurrence)
        calls = _all_calls_of_function_if_known(context, owner)
        if isinstance(calls, _WhyCallsAreNotTraced):
            _check_untraced_calls(
                context, symbol, new_name, occurrence, calls, refuse_or_warn
            )
            continue
        for file, call in calls:
            if any(keyword_argument.arg is None for keyword_argument in call.keywords):
                refuse_or_warn(
                    f"The function is called with ** unpacking, which may pass {occurrence.source_name} by keyword.",
                    file.location_of_node(call),
                )
            for keyword_argument in call.keywords:
                resolved = {
                    o.symbol
                    for o in bindings.module_of_file(file.path).occurrences_of_node(
                        keyword_argument
                    )
                }
                if keyword_argument.arg == symbol.name and resolved != {symbol}:
                    raise _refuse(
                        RenameRefusalCodes.PARAMETER_KEYWORD_USE_POSSIBLE,
                        f"This call passes {symbol.name}= by keyword, and the function that gets it may be another one.",
                        file.location_of_node(call),
                    )
    return warnings


def _refuse_keywords_to_a_replaced_function(
    context: AnalyzedWorkspace, parameter: Symbol, owner: ast.AST
) -> None:
    """`patch("lib.function", fake)`: a call by that name passes its keywords to the fake, whose parameters stay."""
    bindings = context.bindings
    keywords = [
        o
        for o in bindings.occurrences_of(parameter)
        if o.role is OccurrenceRole.KEYWORD_ARGUMENT
    ]
    if not keywords or isinstance(owner, ast.Lambda):
        return
    function = Symbol(
        SymbolKind.BINDING, parameter.module, parameter.scope[:-1], owner.name
    )
    names = {
        o.symbol
        for o in bindings.occurrences_with_origin(function)
        if o.symbol.is_module_global
    }
    for found in find_strings_naming_globals(context, names):
        raise _refuse(
            RenameRefusalCodes.PARAMETER_KEYWORD_USE_POSSIBLE,
            f"{parameter.name}= is passed by keyword, and {found.description} may replace the function that gets it.",
            found.location,
        )


def _refuse_calls_from_outside(
    context: AnalyzedWorkspace, parameter: Occurrence
) -> None:
    """Code outside the workspace calls with the keywords of its own signature, as argparse calls `formatter_class(prog=...)`."""
    found = why_outside_code_may_call(
        context, context.file(parameter.file), parameter.scope.node
    )
    if found is not None:
        what, location = found
        raise _refuse(
            RenameRefusalCodes.PARAMETER_KEYWORD_USE_POSSIBLE,
            f"{what}, so code outside the workspace may call it with {parameter.source_name}= by keyword.",
            location,
        )


def _check_untraced_calls(
    context: AnalyzedWorkspace,
    symbol: Symbol,
    new_name: str,
    parameter_occurrence: Occurrence,
    why: _WhyCallsAreNotTraced,
    refuse_or_warn: Callable[[str, Location], None],
) -> None:
    """The function may be called in ways the tool cannot trace: it must then be impossible to pass this name."""
    bindings = context.bindings
    where = ""
    if why.location is not None:
        where = f" at {why.location.file}:{why.location.start.line}"
    not_traced = f"The calls of the function cannot all be traced, because {why.description}{where}"
    name = parameter_occurrence.source_name
    function = parameter_occurrence.scope.node
    names = {
        symbol.name,
        new_name,
    }  # the new name raises TypeError now, or goes to `**options`
    for occurrence in bindings.occurrences:
        if (
            occurrence.symbol.kind is SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE
            and occurrence.symbol.name in names
        ):
            if occurrence.symbol.name != symbol.name and _calls_another_function(
                context, occurrence, function
            ):
                continue
            raise _refuse(
                RenameRefusalCodes.PARAMETER_KEYWORD_USE_POSSIBLE,
                f"{not_traced}; and {occurrence.symbol.name}= is passed by keyword to some callee.",
                _location_of(bindings, occurrence),
            )
    function_file = context.file(parameter_occurrence.file)
    reaching = (
        []
        if isinstance(function, ast.Lambda)
        else list(texts_reaching_function(context, function_file, function))
    )
    for found in reaching:
        if not names.isdisjoint(found.words):
            refuse_or_warn(
                f"{not_traced}; and {found.description} may pass {name} by keyword.",
                found.location,
            )
    if reaching or _library_may_unpack_a_dict_into_a_call(
        context, function_file, function
    ):
        for key_name, location in _names_used_as_dict_keys(context):
            if key_name in names:
                refuse_or_warn(
                    f"{not_traced}; and a dict with the key {key_name!r} may be given to it as arguments.",
                    location,
                )
    for use in bindings.dynamic_name_uses():
        if use.kind == "keyword-unpacking-call" and not _callee_is_builtin_name(
            context, use
        ):
            refuse_or_warn(
                f"{not_traced}; and this call with ** unpacking may pass {name} by keyword.",
                context.file(use.file).location_of_offsets(
                    use.start_offset, use.end_offset
                ),
            )


_PARAMETERS_THAT_TAKE_KEYWORD_ARGUMENTS_AS_A_DICT = {
    "kwargs",
    "kwds",
    "keywords",
    "kwarg",
}


def _calls_another_function(
    context: AnalyzedWorkspace,
    keyword_occurrence: Occurrence,
    function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
) -> bool:
    """The call is proven to be of something other than this function.

    A callee spelled as a name is proven by its bindings: every one is an undecorated `def` of another function, or the
    callee is a builtin or comes from outside the workspace. A method call cannot be resolved that way; it counts only
    when this function is undecorated, not a dunder, and spelled only as the callee of direct calls of its own name.
    """
    file = context.file(keyword_occurrence.file)
    call = context.parents.of(file, keyword_occurrence.node)
    if not isinstance(call, ast.Call):
        return False
    if isinstance(call.func, ast.Name):
        return _callee_is_proven_another_function(context, file, call.func, function)
    if not isinstance(call.func, ast.Attribute) or isinstance(function, ast.Lambda):
        return False
    if (
        function.name.startswith("__")
        or function.decorator_list
        or call.func.attr == function.name
    ):
        return False
    return _is_only_called_by_its_own_name(context, function.name)


def _callee_is_proven_another_function(
    context: AnalyzedWorkspace,
    file: SourceFile,
    callee: ast.Name,
    function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
) -> bool:
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(callee)
    if not occurrences:
        return False
    for occurrence in occurrences:
        origin = context.bindings.origin_of(occurrence.symbol)
        if origin.kind in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL):
            continue
        if origin.kind is not SymbolKind.BINDING:
            return False
        bindings = context.bindings.binding_occurrences_of(origin)
        if not bindings:
            return False
        for binding in bindings:
            definition = binding.node
            if binding.role is not OccurrenceRole.DEFINITION or not isinstance(
                definition, (ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                return False
            if definition is function or definition.decorator_list:
                return False
    return True


def _is_only_called_by_its_own_name(context: AnalyzedWorkspace, name: str) -> bool:
    """No spelling of the name other than as the callee of a call, no import under another name, no string of it, and no
    `getattr` with a computed name, anywhere in the workspace.
    """
    for other in context.workspace.files.values():
        for node in ast.walk(other.tree):
            if isinstance(node, (ast.Name, ast.Attribute)) and name in (
                getattr(node, "id", None),
                getattr(node, "attr", None),
            ):
                parent = context.parents.of(other, node)
                if not (isinstance(parent, ast.Call) and parent.func is node):
                    return False
            elif (
                isinstance(node, ast.alias)
                and node.name.rpartition(".")[2] == name
                and node.asname is not None
            ) or (isinstance(node, ast.Constant) and node.value == name):
                return False
            elif (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", None) == "getattr"
                and len(node.args) > 1
            ):
                if not isinstance(node.args[1], ast.Constant):
                    return False
    return True


def _library_may_unpack_a_dict_into_a_call(
    context: AnalyzedWorkspace,
    function_file: SourceFile,
    function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
) -> bool:
    """`Thread(target=function, kwargs={"x": 1})`: a call gets the function, or has a parameter for such a dict.

    So does `{"()": function, "x": 1}`, which holds both, and `options["()"] = function`.
    """

    def is_function(file: SourceFile, value: ast.expr) -> bool:
        if isinstance(function, ast.Lambda):
            return file is function_file and value is function
        return function.name in (
            getattr(value, "id", None),
            getattr(value, "attr", None),
        )

    for file in context.workspace.files.values():
        for call in ast.walk(file.tree):
            held: list[ast.expr] = []
            if isinstance(call, ast.Dict):
                held = call.values
            elif isinstance(call, (ast.List, ast.Tuple, ast.Set)):
                held = call.elts
            elif isinstance(call, ast.Assign) and any(
                isinstance(t, (ast.Subscript, ast.Attribute)) for t in call.targets
            ):
                held = [call.value]
            if any(is_function(file, value) for value in held):
                return True
            if not isinstance(call, ast.Call):
                continue
            if any(
                k.arg in _PARAMETERS_THAT_TAKE_KEYWORD_ARGUMENTS_AS_A_DICT
                for k in call.keywords
            ):
                return True
            values = [*call.args, *(k.value for k in call.keywords)]
            gets_function = any(is_function(file, value) for value in values)
            callee = context.bindings.module_of_file(file.path).occurrences_of_node(
                call.func
            )
            if gets_function and not any(
                o.symbol.kind is SymbolKind.BUILTIN for o in callee
            ):
                return True
    return False


def _names_used_as_dict_keys(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[str, Location]]:
    """`{"x": 1}`, `dict(x=1)`, and `options["x"] = 1`."""
    for occurrence in context.bindings.occurrences:
        if occurrence.symbol.kind is SymbolKind.KEYWORD_OF_BUILTIN:
            yield occurrence.symbol.name, _location_of(context.bindings, occurrence)
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            keys: list[ast.expr | None] = []
            if isinstance(node, ast.Dict):
                keys = node.keys
            elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                keys = [node.slice]
            for key in keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    yield key.value, file.location_of_node(key)


def _callee_is_builtin_name(context: AnalyzedWorkspace, use: DynamicNameUse) -> bool:
    """True when a `**` call's callee is a plain name that is a builtin (not shadowed): it cannot call a workspace function."""
    return any(
        occurrence.span == (use.start_offset, use.end_offset)
        and occurrence.role is OccurrenceRole.READ
        and occurrence.symbol.kind is SymbolKind.BUILTIN
        for occurrence in context.bindings.occurrences_in_file(use.file)
    )


def _all_calls_of_function_if_known(
    context: AnalyzedWorkspace, owner: ast.AST
) -> list[tuple[SourceFile, ast.Call]] | _WhyCallsAreNotTraced:
    """The calls of an undecorated, never-reassigned def that is only ever called by name, else why that is not provable."""
    why = _WhyCallsAreNotTraced
    if isinstance(owner, ast.Lambda):
        return why("it is a lambda")
    if owner.decorator_list:
        return why("it is decorated")
    bindings = context.bindings
    defining = [
        o
        for file in context.workspace.files.values()
        for o in bindings.module_of_file(file.path).occurrences_of_node(owner)
        if o.role is OccurrenceRole.DEFINITION
    ]
    if len(defining) != 1:
        return why("its definition cannot be identified")
    function_symbol = defining[0].symbol
    if function_symbol.scope and function_symbol.scope[-1].kind is ScopeKind.CLASS:
        return why("it is a method")
    if function_symbol.kind is not SymbolKind.BINDING:
        return why("its name is not a plain binding")
    if len(bindings.binding_occurrences_of(function_symbol)) != 1:
        return why("its name is bound more than once")
    for _, description, location in find_dynamic_access(
        context, [function_symbol], follows_star_imports=True
    ):
        return why(f"{description} may use it by its spelling", location)
    for found in texts_reaching_function(
        context, context.file(defining[0].file), owner
    ):
        return why(f"{found.description} may name it", found.location)
    if function_symbol.is_module_global:
        own_file = context.file(defining[0].file)
        for other, statement in imports_that_may_reach_by_another_module_name(
            context.workspace, own_file, function_symbol.name
        ):
            return why(
                "this import may reach it by another module name",
                other.location_of_node(statement),
            )
        for occurrence in runpy_reads(context):
            return why(
                "runpy returns the globals of a module, which may be called without their names",
                _location_of(bindings, occurrence),
            )
    if global_may_be_rebound(context, function_symbol):
        return why("its name may be rebound from elsewhere")
    calls: list[tuple[SourceFile, ast.Call]] = []
    for occurrence in bindings.occurrences_with_origin(function_symbol):
        location = _location_of(bindings, occurrence)
        if occurrence.symbol.kind is SymbolKind.ATTRIBUTE:
            return why(
                "a name that may or may not be its module is used to reach it", location
            )
        if occurrence.alternatives:
            return why("a class body may look its name up", location)
        if not bindings.is_certainly(occurrence, function_symbol):
            return why("a name that can be it can also be something else", location)
        if (
            occurrence.role is OccurrenceRole.IMPORT_BINDING
            and occurrence.scope.kind is ScopeKind.CLASS
        ):
            return why("an import makes it an attribute of a class", location)
        if global_may_be_rebound(context, occurrence.symbol):
            return why("a name that imports it may be rebound from elsewhere", location)
        if occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME:
            for partner in _same_span_partners_or_alias_binding(context, occurrence):
                if not bindings.is_certainly(partner, function_symbol):
                    return why("an import of it cannot be followed", location)
        elif occurrence.role in (
            OccurrenceRole.DEFINITION,
            OccurrenceRole.IMPORT_BINDING,
        ):
            continue
        elif occurrence.role in (OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ):
            file = context.file(occurrence.file)
            parent = context.parents.of(file, occurrence.node)
            if not (isinstance(parent, ast.Call) and parent.func is occurrence.node):
                if only_describes_the_function(context, file, occurrence.node):
                    continue
                return why("it is used as a value", location)
            looked_up = lookup_in_a_class_that_may_not_be_plain(
                context, _occurrences_of_the_first_name(context, file, occurrence.node)
            )
            if looked_up is not None:
                return why(
                    "this class body looks a name up to call it, and the metaclass of the class may answer "
                    "the name with something else",
                    looked_up,
                )
            calls.append((file, parent))
        else:
            return why("its name is used other than by calling it", location)
    return calls


def _occurrences_of_the_first_name(
    context: AnalyzedWorkspace, file: SourceFile, path: ast.AST
) -> list[Occurrence]:
    """The occurrences of `f` in `f`, or of `m` in `m.f`: the name that the scope looks up."""
    while isinstance(path, ast.Attribute):
        path = path.value
    return context.bindings.module_of_file(file.path).occurrences_of_node(path)


def _same_span_partners_or_alias_binding(
    context: AnalyzedWorkspace, source_name: Occurrence
) -> list[Occurrence]:
    """The local binding that an import statement creates for an imported name (same alias node)."""
    module = context.bindings.module_of_file(source_name.file)
    return [
        other
        for other in module.occurrences_of_node(source_name.node)
        if other.role is OccurrenceRole.IMPORT_BINDING
    ]


# ---- source text that the program can observe -----------------------------------------------------------------


_CHARACTERS_NOT_SAFE_IN_COPIED_FSTRING_TEXT = "\\'\"\r\n"


def _edits_for_observable_source_text(
    context: AnalyzedWorkspace, occurrences: list[Occurrence]
) -> list[TextEdit]:
    """f-strings with `=` print the source text of their expression, and template strings keep it.

    `f"{qq=}"` prints `qq=` and then the value; to keep the output when `qq` is renamed, the text moves into
    the literal part: `f"qq={zz!r}"`. (`{qq=}` formats with `repr` when it has neither a conversion nor a format spec;
    with a format spec it uses `format`; `!s` and `!a` are kept.) What cannot be rewritten safely is refused, and
    so is a renamed name in a template string's interpolation, whose `expression` is source text.
    """
    edits: list[TextEdit] = []
    spans_by_file: dict[str, list[tuple[int, int]]] = {}
    for occurrence in occurrences:
        spans_by_file.setdefault(occurrence.file, []).append(occurrence.span)
    interpolation_type = getattr(ast, "Interpolation", None)
    for path, spans in spans_by_file.items():
        file = context.file(path)

        def renamed_inside(start: int, end: int) -> bool:
            return any(
                start <= span_start and span_end <= end
                for span_start, span_end in spans
            )

        nodes = list(ast.walk(file.tree))
        inside_format_spec = {
            id(inner)
            for node in nodes
            if isinstance(node, ast.FormattedValue) and node.format_spec is not None
            for inner in ast.walk(node.format_spec)
        }
        for node in nodes:
            if interpolation_type is not None and isinstance(node, interpolation_type):
                if renamed_inside(file.start_offset(node), file.end_offset(node)):
                    raise _refuse(
                        RenameRefusalCodes.STRING_NAMES_SYMBOL,
                        "A template string keeps the source text of its interpolations (Interpolation.expression), "
                        "which would still name the old spelling.",
                        file.location_of_node(node),
                    )
            if not isinstance(node, ast.JoinedStr):
                continue
            for index, field_node in enumerate(node.values):
                if not isinstance(field_node, ast.FormattedValue):
                    continue
                if not renamed_inside(
                    file.start_offset(field_node), file.end_offset(field_node)
                ):
                    continue
                previous = node.values[index - 1] if index > 0 else None
                edits.extend(
                    _debug_field_edits(
                        context,
                        file,
                        field_node,
                        previous,
                        id(node) in inside_format_spec,
                        renamed_inside,
                    )
                )
    return edits


def end_of_closing_parentheses_and_comments(text: str, position: int) -> int:
    """Where the next token of the field starts: past whitespace, closing parentheses, comments and line continuations,
    all of which may come between a field's expression and its `=`.
    """
    while position < len(text):
        if text[position].isspace() or text[position] == ")":
            position += 1
        elif text[position] == "#":
            while position < len(text) and text[position] not in "\r\n":
                position += 1
        elif text[position] == "\\" and text[position + 1 : position + 2] in (
            "\r",
            "\n",
        ):
            position += 1
        else:
            break
    return position


def _opening_brace_of_field(text: str, start_of_value: int) -> int:
    """Before Python 3.12, the position of a field in the syntax tree is that of the whole f-string."""
    position = start_of_value - 1
    while text[position].isspace() or text[position] == "(":
        position -= 1
    return position


def _debug_field_edits(
    context: AnalyzedWorkspace,
    file: SourceFile,
    field_node: ast.FormattedValue,
    previous: ast.AST | None,
    in_spec: bool,
    renamed_inside,
) -> list[TextEdit]:
    text = file.text
    brace = _opening_brace_of_field(text, file.start_offset(field_node.value))
    position = end_of_closing_parentheses_and_comments(
        text, file.end_offset(field_node.value)
    )
    if position >= len(text) or text[position] != "=":
        return []  # not a self-documenting field
    equals = position
    after = equals + 1
    while after < len(text) and text[after].isspace():
        after += 1
    if not renamed_inside(brace, equals):
        return []
    debug_text = text[brace + 1 : after]
    where = file.location_of_offsets(brace, after)
    if in_spec or any(
        c in debug_text for c in _CHARACTERS_NOT_SAFE_IN_COPIED_FSTRING_TEXT
    ):
        raise _refuse(
            RenameRefusalCodes.STRING_NAMES_SYMBOL,
            "An f-string with = prints the source text of its expression, which would name the old spelling, and "
            "the text cannot be copied safely into the literal part of the f-string.",
            where,
        )
    if not (
        isinstance(previous, ast.Constant)
        and isinstance(previous.value, str)
        and previous.value.endswith(debug_text)
    ):
        raise _refuse(
            RenameRefusalCodes.STRING_NAMES_SYMBOL,
            "An f-string with = prints the source text of its expression; the text could not be matched, so it "
            "cannot be kept.",
            where,
        )
    escaped = debug_text.replace("{", "{{").replace("}", "}}")
    conversion = "!r" if after < len(text) and text[after] == "}" else ""
    return [
        context.workspace.edit(file.path, brace, brace, escaped),
        context.workspace.edit(file.path, equals, after, conversion),
    ]


def _refuse_string_annotations(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> None:
    """A string annotation is evaluated by name in the module's globals (`typing.get_type_hints`, dataclasses).

    Renaming a global would leave the old spelling in the string (a `NameError` later), or make the string find
    another global that has the new name.
    """
    global_names = {symbol.name for symbol in symbols if symbol.is_module_global}
    if not global_names:
        return
    names = global_names | {new_name}
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            annotations: list[ast.expr | None] = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                arguments = node.args
                every_argument = [
                    *arguments.posonlyargs,
                    *arguments.args,
                    *arguments.kwonlyargs,
                ]
                every_argument += [
                    a for a in (arguments.vararg, arguments.kwarg) if a is not None
                ]
                annotations = [a.annotation for a in every_argument] + [node.returns]
            elif isinstance(node, ast.AnnAssign):
                annotations = [node.annotation]
            elif isinstance(node, (ast.Subscript, ast.Call)):
                annotations = _forward_reference_places(context, file, node)
            for annotation in annotations:
                if annotation is None:
                    continue
                for inner in ast.walk(annotation):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        if names & words_in_text(inner.value):
                            raise _refuse(
                                RenameRefusalCodes.STRING_NAMES_SYMBOL,
                                f"The string annotation {inner.value!r} names {sorted(names & words_in_text(inner.value))[0]}; "
                                "string annotations are evaluated by name later and are not rewritten.",
                                file.location_of_node(inner),
                            )


def _refuse_strings_that_may_be_types(
    context: AnalyzedWorkspace,
    symbols: set[Symbol],
    new_name: str,
    updated_spans: set[tuple[str, int]],
) -> None:
    """A string that reads as an expression naming the old or the new name of a global, and that reaches a place where
    it is a type: `Box["Order"]` of a generic of the workspace, `Alias = "Order"` with `Alias` used in an annotation, or
    `f.__annotations__ = {"x": kind}` given the string as `kind`. Code that gets the string and evaluates it as a type
    outside the workspace, or by a name built at run time, is not seen (a documented limitation).
    """
    global_names = {symbol.name for symbol in symbols if symbol.is_module_global}
    if not global_names:
        return
    names = global_names | {new_name}
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            if (file.path, file.start_offset(node)) in updated_spans:
                continue
            named = names & names_in_expression(node.value)
            if named and _reaches_a_type_position(context, file, node, set()):
                raise _refuse(
                    RenameRefusalCodes.STRING_NAMES_SYMBOL,
                    f"The string {node.value!r} names {sorted(named)[0]} and is used as a type, which is evaluated by "
                    "name later; strings are not rewritten.",
                    file.location_of_node(node),
                )


def names_in_expression(text: str) -> set[str]:
    """The names that the text reads when it is evaluated as a Python expression; none when it is not one."""
    if not re.search(r"[^\W\d]", text) or len(text) > 2000:
        return set()
    try:
        tree = syntax_trees.parse(text.strip(), mode="eval")
    except (SyntaxError, ValueError):
        return set()
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}


def _reaches_a_type_position(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr, followed: set[Symbol]
) -> bool:
    """The value is in a type position, or is bound to a name, or passed to a parameter of a function of the workspace,
    that reaches one.
    """
    if _is_in_a_type_position(context, file, node):
        return True
    carrier = node
    parent = context.parents.of(file, carrier)
    while isinstance(
        parent,
        (
            ast.BinOp,
            ast.JoinedStr,
            ast.FormattedValue,
            ast.IfExp,
            ast.BoolOp,
            ast.List,
            ast.Tuple,
            ast.Set,
            ast.Dict,
            ast.Starred,
        ),
    ):
        if isinstance(parent, ast.IfExp) and parent.test is carrier:
            return False
        carrier, parent = parent, context.parents.of(file, parent)
    for symbol in _symbols_given_the_value(context, file, carrier, parent):
        origin = context.bindings.origin_of(symbol)
        if origin in followed:
            continue
        followed.add(origin)
        for occurrence in context.bindings.occurrences_with_origin(origin):
            if occurrence.role is OccurrenceRole.READ and isinstance(
                occurrence.node, ast.expr
            ):
                if _reaches_a_type_position(
                    context, context.file(occurrence.file), occurrence.node, followed
                ):
                    return True
    return False


def _symbols_given_the_value(
    context: AnalyzedWorkspace,
    file: SourceFile,
    value: ast.expr,
    parent: ast.AST | None,
) -> list[Symbol]:
    """The names that an assignment binds to the value, or the parameters that a call of a function of the workspace,
    spelled as a name, passes it to.
    """
    module = context.bindings.module_of_file(file.path)
    targets: list[ast.expr] = []
    if isinstance(parent, ast.Assign) and parent.value is value:
        targets = parent.targets
    elif (
        isinstance(parent, (ast.AnnAssign, ast.AugAssign, newer_syntax.NamedExpr))
        and parent.value is value
    ):
        targets = [parent.target]
    if targets:
        return [
            occurrence.symbol
            for target in targets
            for name in ast.walk(target)
            if isinstance(name, ast.Name)
            for occurrence in module.occurrences_of_node(name)
        ]
    if (
        not (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name))
        or parent.func is value
    ):
        return []
    keyword = next((k.arg for k in parent.keywords if k.value is value), None)
    index = next(
        (i for i, argument in enumerate(parent.args) if argument is value), None
    )
    symbols = []
    for occurrence in module.occurrences_of_node(parent.func):
        for binding in context.bindings.binding_occurrences_of(
            context.bindings.origin_of(occurrence.symbol)
        ):
            definition = binding.node
            if not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            arguments = definition.args
            positional = [*arguments.posonlyargs, *arguments.args]
            parameters = (
                [p for p in [*positional, *arguments.kwonlyargs] if p.arg == keyword]
                if keyword
                else []
            )
            if index is not None:
                parameters = (
                    [positional[index]]
                    if index < len(positional)
                    else [arguments.vararg]
                    if arguments.vararg
                    else []
                )
            elif keyword is None or not parameters:
                parameters = [arguments.kwarg] if arguments.kwarg else []
            definition_module = context.bindings.module_of_file(binding.file)
            symbols.extend(
                o.symbol
                for parameter in parameters
                for o in definition_module.occurrences_of_node(parameter)
            )
    return symbols


_MODULES_THAT_TAKE_STRINGS_FOR_TYPES = frozenset(
    {"typing", "typing_extensions", "types", "annotationlib", "dataclasses"}
)


def _is_in_a_type_position(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> bool:
    """An annotation, a type alias, a bound of a type parameter, the slice of a subscript that is read, an argument of
    something from `typing` and its relatives, or a write to `__annotations__`.
    """
    child: ast.AST = node
    parent = context.parents.of(file, child)
    while parent is not None:
        if isinstance(parent, ast.arg) and parent.annotation is child:
            return True
        if (
            isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
            and parent.returns is child
        ):
            return True
        if isinstance(parent, ast.AnnAssign) and parent.annotation is child:
            return True
        if hasattr(ast, "TypeAlias") and isinstance(
            parent, (ast.TypeAlias, ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)
        ):
            return True
        if (
            isinstance(parent, ast.Subscript)
            and parent.slice is child
            and isinstance(parent.ctx, ast.Load)
        ):
            if not isinstance(
                parent.value,
                (ast.Dict, ast.List, ast.Tuple, ast.Set, ast.Constant, ast.JoinedStr),
            ):
                return True
        if isinstance(parent, ast.Call) and parent.func is not child:
            if _comes_from(
                context, file, parent.func, _MODULES_THAT_TAKE_STRINGS_FOR_TYPES
            ):
                return True
            if any(
                _mentions_annotations(argument)
                for argument in [parent.func, *parent.args]
            ):
                return True  # `setattr(f, "__annotations__", ...)`, `f.__annotations__.update(...)`
        if (
            isinstance(parent, (ast.Assign, ast.AugAssign, ast.AnnAssign))
            and parent.value is child
        ):
            targets = (
                parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            )
            if any(_mentions_annotations(target) for target in targets):
                return True
        if isinstance(parent, ast.stmt):
            return False
        child, parent = parent, context.parents.of(file, parent)
    return False


def _mentions_annotations(node: ast.AST) -> bool:
    return any(
        getattr(inner, "id", None) in ("__annotations__", "__annotate__")
        or getattr(inner, "attr", None) in ("__annotations__", "__annotate__")
        or (
            isinstance(inner, ast.Constant)
            and inner.value in ("__annotations__", "__annotate__")
        )
        for inner in ast.walk(node)
    )


def _comes_from(
    context: AnalyzedWorkspace,
    file: SourceFile,
    callee: ast.expr,
    modules: frozenset[str],
) -> bool:
    root = callee
    while isinstance(root, ast.Attribute):
        root = root.value
    if not isinstance(root, ast.Name):
        return False
    for occurrence in context.bindings.module_of_file(file.path).occurrences_of_node(
        root
    ):
        origin = context.bindings.origin_of(occurrence.symbol)
        if (
            origin.kind in (SymbolKind.EXTERNAL, SymbolKind.MODULE)
            and (origin.module or "").partition(".")[0] in modules
        ):
            return True
    return False


_TYPING_MODULES = {"typing", "typing_extensions"}
_TYPING_CALLS_STARTING_WITH_THEIR_OWN_NAME = {
    "NamedTuple", "NewType", "ParamSpec", "TypeAliasType", "TypedDict", "TypeVar", "TypeVarTuple"
}  # fmt: skip


def _forward_reference_places(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Subscript | ast.Call
) -> list[ast.expr]:
    """Where a string is a type outside an annotation: `Optional["Order"]`, `list["Order"]`, `cast("Order", x)`."""
    target = node.value if isinstance(node, ast.Subscript) else node.func
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        name, target = target.attr, target.value
    elif isinstance(target, ast.Name):
        name = target.id
    else:
        return []
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(target)
    origins = [
        context.bindings.origin_of(occurrence.symbol) for occurrence in occurrences
    ]
    if any(
        origin.kind is SymbolKind.EXTERNAL and origin.module in _TYPING_MODULES
        for origin in origins
    ):
        name = next((origin.name for origin in origins if origin.name), name)
        if isinstance(node, ast.Subscript):
            return [] if name == "Literal" else [node.slice]
        values = [*node.args, *(k.value for k in node.keywords)]
        return (
            values[1:] if name in _TYPING_CALLS_STARTING_WITH_THEIR_OWN_NAME else values
        )
    is_generic = any(
        origin.kind in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL) and origin.name
        for origin in origins
    )
    return [node.slice] if isinstance(node, ast.Subscript) and is_generic else []


# ---- __all__ and strings -----------------------------------------------------------------------------------


@dataclass
class _StringEdits:
    edits: list[TextEdit]
    updated_spans: set[tuple[str, int]]


def _literal_strings(node: ast.AST | None) -> list[ast.Constant] | None:
    if isinstance(node, (ast.List, ast.Tuple)):
        if all(
            isinstance(element, ast.Constant) and isinstance(element.value, str)
            for element in node.elts
        ):
            return list(node.elts)  # type: ignore[arg-type]
    return None


def _dunder_all_strings(
    context: AnalyzedWorkspace, module_key: str
) -> list[ast.Constant]:
    """Every string that the module's `__all__` is made of; refuses when it is built in a way we cannot read."""
    bindings = context.bindings
    all_symbol = Symbol(SymbolKind.BINDING, module_key, (), "__all__")
    constants: list[ast.Constant] = []
    module_path = bindings.modules[module_key].file.path
    for occurrence in bindings.occurrences_of(all_symbol):
        file = context.file(occurrence.file)
        node = occurrence.node
        parent = context.parents.of(file, node)
        found: list[ast.Constant] | None = None
        if occurrence.file != module_path:
            if occurrence.role in (
                OccurrenceRole.IMPORT_SOURCE_NAME,
                OccurrenceRole.IMPORT_BINDING,
            ):
                continue
            if occurrence.role is OccurrenceRole.ATTRIBUTE_READ and not isinstance(
                parent, ast.Attribute
            ):
                continue
        elif (
            (
                isinstance(parent, ast.Assign)
                and len(parent.targets) == 1
                and parent.targets[0] is node
            )
            or (isinstance(parent, ast.AnnAssign) and parent.target is node)
            or (
                isinstance(parent, ast.AugAssign)
                and parent.target is node
                and isinstance(parent.op, ast.Add)
            )
        ):
            found = _literal_strings(parent.value)
        elif (
            isinstance(parent, ast.Attribute)
            and parent.value is node
            and parent.attr in ("append", "extend")
        ):
            call = context.parents.of(file, parent)
            if (
                isinstance(call, ast.Call)
                and call.func is parent
                and len(call.args) == 1
                and not call.keywords
            ):
                argument = call.args[0]
                if (
                    parent.attr == "append"
                    and isinstance(argument, ast.Constant)
                    and isinstance(argument.value, str)
                ):
                    found = [argument]
                elif parent.attr == "extend":
                    found = _literal_strings(argument)
        if found is None:
            raise _refuse(
                RenameRefusalCodes.DUNDER_ALL_NOT_ANALYZABLE,
                f"__all__ in {module_key} is not a list or tuple of string literals (or changed only with append, "
                "extend and +=), so the strings that name the renamed name cannot be found.",
                _location_of(bindings, occurrence),
            )
        constants.extend(found)
    return constants


def _refuse_dunder_all_set_elsewhere(
    context: AnalyzedWorkspace, module_key: str
) -> None:
    """A star import would fail when `__all__` keeps the old name in a string that is not found."""
    found = context.bindings.meanings.why_dunder_all_may_be_set_elsewhere(module_key)
    if found is not None:
        why, location = found
        raise _refuse(
            RenameRefusalCodes.DUNDER_ALL_NOT_ANALYZABLE,
            f"__all__ of {module_key}, which a star import reads, may hold names that its own statements do not "
            f"show: {why}.",
            location,
        )


def _is_name_of_a_module(symbol: Symbol) -> bool:
    """A global, or a name that a star import gives the module."""
    return symbol.is_module_global or symbol.kind is SymbolKind.UNRESOLVED_NAME


def _dunder_all_edits(
    context: AnalyzedWorkspace,
    symbols: set[Symbol],
    new_name: str,
    *,
    follows_star_imports: bool,
) -> _StringEdits:
    result = _StringEdits([], set())
    star_imported: set[str] = set()
    if follows_star_imports:
        star_imported = modules_that_star_imports_mean(context.bindings)
    for module_key in sorted(
        {symbol.module for symbol in symbols if _is_name_of_a_module(symbol)}
    ):
        module = context.bindings.modules.get(module_key)
        if module is None:
            continue
        names = {
            symbol.name
            for symbol in symbols
            if _is_name_of_a_module(symbol) and symbol.module == module_key
        }
        file = module.file
        if module_key in star_imported or file.module_name in star_imported:
            _refuse_dunder_all_set_elsewhere(context, module_key)
        for constant in _dunder_all_strings(context, module_key):
            if constant.value not in names:
                continue
            start, end = file.start_offset(constant), file.end_offset(constant)
            source = file.text[start:end]
            if (
                len(source) != len(constant.value) + 2
                or source[0] not in "'\""
                or source[1:-1] != constant.value
            ):
                raise _refuse(
                    RenameRefusalCodes.DUNDER_ALL_NOT_ANALYZABLE,
                    f"The string {source} in __all__ is not a plain quoted name.",
                    file.location_of_offsets(start, end),
                )
            result.edits.append(
                context.workspace.edit(file.path, start + 1, end - 1, new_name)
            )
            result.updated_spans.add((file.path, start))
    return result


def _string_warnings(
    context: AnalyzedWorkspace,
    symbols: set[Symbol],
    updated_spans: set[tuple[str, int]],
) -> list[RefactoringWarning]:
    names = {symbol.name for symbol in symbols}
    if any(symbol.is_module_global for symbol in symbols):
        files = list(context.workspace.files.values())
    else:
        files = [
            context.file(path)
            for path in sorted({symbol_file(context, s) for s in symbols})
        ]
    warnings = []
    for file in files:
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in names
            ):
                if (file.path, file.start_offset(node)) in updated_spans:
                    continue
                warnings.append(
                    RefactoringWarning(
                        STRING_MATCHES_NAME_WARNING,
                        f"The string {node.value!r} equals the name that was renamed; strings are not changed.",
                        file.location_of_node(node),
                    )
                )
    return warnings


def symbol_file(context: AnalyzedWorkspace, symbol: Symbol) -> str:
    return context.bindings.modules[symbol.module].file.path


def _command_line_flag(access: DynamicAccess) -> str:
    return "--" + re.sub("([A-Z])", r"-\1", access.value).lower()


def _add_rename_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--new-name", required=True)
    command.add_argument(
        "--allow-dynamic-access",
        action="store_true",
        help="rename even if eval, getattr, locals(), or the like may use the name by its spelling; this can change behavior",
    )
    for access in DynamicAccess:
        command.add_argument(
            _command_line_flag(access),
            action="append_const",
            const=access,
            dest="allowed_dynamic_accesses",
            help=f"the part of --allow-dynamic-access that the protocol calls {access.value}",
        )
    command.add_argument(
        "--allow-open-class",
        action="store_true",
        help="rename self.name even if the class is used other than by calling it; this can change behavior",
    )


def _rename_request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> RenameRequest:
    if arguments.allow_dynamic_access:
        allowed_dynamic_accesses = ALL_DYNAMIC_ACCESSES
    else:
        allowed_dynamic_accesses = frozenset(arguments.allowed_dynamic_accesses or ())
    return RenameRequest(
        location.file,
        location.start,
        arguments.new_name,
        allowed_dynamic_accesses,
        arguments.allow_open_class,
        location.selection_pattern,
    )


def _rename_request_from_options(
    location: Location, options: dict[str, Any]
) -> RenameRequest:
    new_name = options.get("newName")
    if not isinstance(new_name, str):
        raise ValueError('a rename needs the option "newName".')
    allowed_dynamic_accesses = allowed_dynamic_accesses_from_options(options)
    allow_open_class = allow_open_class_from_options(options)
    return RenameRequest(
        location.file,
        location.start,
        new_name,
        allowed_dynamic_accesses,
        allow_open_class,
        location.selection_pattern,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="rename",
    is_experimental=False,
    help="rename a symbol and its references",
    location_kind=AtCursor(),
    request_class=RenameRequest,
    run=rename,
    request_from_options=_rename_request_from_options,
    add_command_line_options=_add_rename_options,
    request_from_command_line=_rename_request_from_command_line,
)
