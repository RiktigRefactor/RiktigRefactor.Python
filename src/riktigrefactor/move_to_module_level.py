"""Move to Module Level: moves a nested function that captures nothing out of its enclosing function.

See docs/move-to-module-level.md.
"""

from __future__ import annotations

import ast
import io
import re
from typing import Union

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.members_with_a_role import role_of_global
from riktigrefactor.module_import_effects import names_of_submodules
from riktigrefactor.names_in_strings import find_access_by_spelling
from riktigrefactor.names_set_from_outside import why_new_global_is_used_elsewhere
from riktigrefactor.protocol import (
    Location,
    MoveToModuleLevelRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    end_of_blank_lines,
    lines_of_statement,
    newline_of,
    start_including_comments_above,
    statement_fills_its_lines,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class MoveToModuleLevelCodes:
    """The refusal codes of Move to Module Level (see refusal-codes.md)."""

    NOT_A_NESTED_FUNCTION = "not-a-nested-function"
    FUNCTION_CAPTURES_VARIABLE = "function-captures-variable"
    DEFINITION_TIME_BEHAVIOR = "definition-time-behavior"
    FUNCTION_USED_AS_VALUE = "function-used-as-value"
    MODULE_NAME_TAKEN = "module-name-taken"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]


def _refuse(code: str, message: str, location: Location | None = None) -> RefusalError:
    return RefusalError(code, message, location)


@experimental_refactoring
def move_to_module_level(
    request: MoveToModuleLevelRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    function, symbol = _nested_function_at(
        context, file, file.offset_of_position(request.position)
    )
    location = file.location_of_node(function)
    _check_definition(context, file, function, location)
    _check_captures_nothing(context, file, function, location)
    _check_every_use_is_a_call_after_the_definition(context, file, function, symbol)
    module_symbol = Symbol(SymbolKind.BINDING, file.module_key, (), symbol.name)
    _check_module_name_is_free(context, file, function.name, module_symbol, location)
    for checked in (symbol, module_symbol):
        for _, description, where in find_access_by_spelling(context, [checked]):
            raise _refuse(
                MoveToModuleLevelCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may use the name {function.name} by its spelling.",
                where,
            )

    outermost: ast.AST = function
    while not isinstance(context.parents.of(file, outermost), ast.Module):
        outermost = context.parents.existing_parent_of(file, outermost)
    assert isinstance(outermost, ast.stmt)
    insert_at = start_including_comments_above(file, outermost)
    newline = newline_of(file.text)
    start, end = lines_of_statement(file, function)
    start = start_including_comments_above(file, function)
    moved_text = _dedented_source(file, function, start, end)
    replacement = ""
    parent = context.parents.existing_parent_of(file, function)
    if any(block == [function] for _, block in ast.iter_fields(parent)):
        replacement = _indentation_of(file, function) + "pass" + newline
    else:
        end = _end_including_blank_lines_after(file, start, end)
    edits = (
        workspace.edit(file.path, insert_at, insert_at, moved_text + newline * 2),
        workspace.edit(file.path, start, end, replacement),
    )
    new_workspace = verify_edits(
        workspace,
        edits,
        edited_regions_are_rewritten=True,
        moved_symbols={symbol: module_symbol},
    )
    _verify_moved_function(new_workspace, file.path, function)
    return Success(workspace.root_text, edits)


def _nested_function_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, Symbol]:
    at_cursor = context.bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    symbol = at_cursor[0].symbol
    definitions = context.bindings.binding_occurrences_of(symbol)
    if (
        symbol.kind is SymbolKind.BINDING
        and symbol.scope
        and symbol.scope[-1].kind is ScopeKind.FUNCTION
        and len(definitions) == 1
        and definitions[0].role is OccurrenceRole.DEFINITION
        and isinstance(definitions[0].node, _FUNCTION_NODES)
        and definitions[0].file == file.path
    ):
        return definitions[0].node, symbol
    raise _refuse(
        MoveToModuleLevelCodes.NOT_A_NESTED_FUNCTION,
        "The cursor is not on a function that is defined once, inside another function.",
    )


def _check_definition(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: _FunctionNode,
    location: Location,
) -> None:
    arguments = function.args
    all_arguments = [
        *arguments.posonlyargs,
        *arguments.args,
        *arguments.kwonlyargs,
        arguments.vararg,
        arguments.kwarg,
    ]
    defaults = [
        *arguments.defaults,
        *(d for d in arguments.kw_defaults if d is not None),
    ]
    if (
        function.decorator_list
        or getattr(function, "type_params", None)
        or function.returns is not None
        or any(a is not None and a.annotation is not None for a in all_arguments)
        or not all(isinstance(default, ast.Constant) for default in defaults)
    ):
        raise _refuse(
            MoveToModuleLevelCodes.DEFINITION_TIME_BEHAVIOR,
            "The function has a decorator, type parameter, annotation, or non-constant default, which is evaluated "
            "where the function is defined.",
            location,
        )
    if not statement_fills_its_lines(file, function):
        raise _refuse(
            RefusalCodes.INVALID_SELECTION,
            "The function does not fill its own lines.",
            location,
        )


def _check_captures_nothing(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: _FunctionNode,
    location: Location,
) -> None:
    module = context.bindings.module_of_file(file.path)
    function_path = module.existing_scope_of(function).path
    start, end = file.start_offset(function), file.end_offset(function)
    ancestor = context.parents.of(file, function)
    is_inside_class = False
    while ancestor is not None:
        is_inside_class = is_inside_class or isinstance(ancestor, ast.ClassDef)
        ancestor = context.parents.of(file, ancestor)
    for occurrence in module.occurrences:
        if not (start <= occurrence.start_offset and occurrence.end_offset <= end):
            continue
        where = file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
        name = occurrence.source_name
        if is_inside_class and name.startswith("__") and not name.endswith("__"):
            raise _refuse(
                MoveToModuleLevelCodes.DEFINITION_TIME_BEHAVIOR,
                f"{name} is a private name, which is mangled only inside the class.",
                where,
            )
        if name in ("super", "__class__"):
            raise _refuse(
                MoveToModuleLevelCodes.FUNCTION_CAPTURES_VARIABLE,
                f"The function uses {name}.",
                where,
            )
        if occurrence.start_offset == start:
            continue
        for symbol in (occurrence.symbol, *occurrence.alternatives):
            is_defined_inside = symbol.scope[: len(function_path)] == function_path
            if (
                symbol.kind is SymbolKind.BINDING
                and symbol.scope
                and not is_defined_inside
            ):
                if (
                    occurrence.role is OccurrenceRole.DEFINITION
                    and occurrence.node is function
                ):
                    continue
                raise _refuse(
                    MoveToModuleLevelCodes.FUNCTION_CAPTURES_VARIABLE,
                    f"The function uses {name} from an enclosing function.",
                    where,
                )


def _check_every_use_is_a_call_after_the_definition(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: _FunctionNode,
    symbol: Symbol,
) -> None:
    parent = context.parents.existing_parent_of(file, function)
    block = next(
        value
        for _, value in ast.iter_fields(parent)
        if isinstance(value, list) and function in value
    )
    block_end = file.end_offset(block[-1])
    for occurrence in context.bindings.occurrences_of(symbol):
        if occurrence.role is OccurrenceRole.DEFINITION:
            continue
        use_parent = context.parents.of(file, occurrence.node)
        is_call = (
            isinstance(use_parent, ast.Call) and use_parent.func is occurrence.node
        )
        is_after_definition = (
            file.end_offset(function) <= occurrence.start_offset <= block_end
        )
        if (
            occurrence.role is not OccurrenceRole.READ
            or not is_call
            or not is_after_definition
        ):
            raise _refuse(
                MoveToModuleLevelCodes.FUNCTION_USED_AS_VALUE,
                f"{function.name} is used other than by calling it after its definition, in the same block. A nested "
                "function is a new object each time and does not exist before its def runs.",
                file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )


def _check_module_name_is_free(
    context: AnalyzedWorkspace,
    file: SourceFile,
    name: str,
    module_symbol: Symbol,
    location: Location,
) -> None:
    def taken(why: str) -> RefusalError:
        return _refuse(
            MoveToModuleLevelCodes.MODULE_NAME_TAKEN,
            f"{name} cannot be a name of the module: {why}.",
            location,
        )

    if context.workspace.target.builtins_has(name) or (
        name.startswith("__") and name.endswith("__")
    ):
        raise taken("it is a builtin or dunder name")
    role = role_of_global(context, file, name)
    if role is not None:
        raise taken(role.why)
    if context.bindings.occurrences_of(module_symbol):
        raise taken("the module name is already used")
    used = why_new_global_is_used_elsewhere(context, file, name)
    if used is not None:
        raise taken(used[0])
    for occurrence in context.bindings.occurrences_in_file(file.path):
        if (
            occurrence.source_name == name
            and occurrence.symbol.kind is not SymbolKind.BINDING
        ):
            if occurrence.symbol.kind is not SymbolKind.ATTRIBUTE:
                raise taken("the file already uses the name for something else")
    if f"{file.module_key}.{name}" in context.workspace.modules or (
        name in names_of_submodules(context.workspace, file)
    ):
        raise taken("it is, or may be, the name of a submodule")
    for use in context.bindings.dynamic_name_uses():
        if use.kind == "star-import" and (
            use.file == file.path
            or file.module_key in context.bindings.modules_of_star_import(use)
        ):
            raise taken("a star import involves this module")


def _end_including_blank_lines_after(file: SourceFile, start: int, end: int) -> int:
    """So that removing the function does not leave a blank line where the block starts, or two in a row."""
    text_before = file.text[:start].rstrip(" \t")
    if not (
        text_before.rstrip("\r\n").endswith(":")
        or re.search(r"\n[ \t]*\r?\n$", text_before)
    ):
        return end
    return end_of_blank_lines(file.text, end)


def _indentation_of(file: SourceFile, statement: ast.stmt) -> str:
    start = statement_start(file, statement)
    return file.text[
        file.line_start_offset(file.position_of_offset(start).line) : start
    ]


def _dedented_source(file: SourceFile, function: ast.stmt, start: int, end: int) -> str:
    source = file.text[start:end]
    indentation = _indentation_of(file, function)
    untouchable = string_continuation_lines(file.text)
    first_line = file.position_of_offset(start).line
    lines = []
    for number, line in enumerate(io.StringIO(source, newline=""), first_line):
        if number not in untouchable:
            if line.startswith(indentation):
                line = line[len(indentation) :]
            elif line.lstrip(" \t").startswith("#"):
                line = line.lstrip(" \t")
        lines.append(line)
    text = "".join(lines)
    if not text.endswith(("\n", "\r")):
        text += newline_of(file.text)
    return text


def _verify_moved_function(
    new_workspace: Workspace, path: str, function: _FunctionNode
) -> None:
    """The module-level function is the same syntax tree as the nested one, so it behaves the same."""
    moved = [
        node
        for node in new_workspace.file(path).tree.body
        if isinstance(node, _FUNCTION_NODES) and node.name == function.name
    ]
    if len(moved) != 1 or syntax_trees.dump(moved[0]) != syntax_trees.dump(function):
        raise _refuse(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED, "The moved function changed."
        )


DESCRIPTOR = RefactoringDescriptor(
    name="move-to-module-level",
    help="move a nested function that captures nothing to module level",
    location_kind=AtCursor(),
    request_class=MoveToModuleLevelRequest,
    run=move_to_module_level,
)
