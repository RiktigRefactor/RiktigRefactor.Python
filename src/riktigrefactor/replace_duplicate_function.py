"""Replace Duplicate Function: points every call of a function at an identical one, and deletes the duplicate.

The specification's refactorings/replace-duplicate-method.md, narrowed to module-level functions of one file; see
docs/replace-duplicate-function.md.
"""

from __future__ import annotations

import argparse
import ast
import copy
from typing import Any, Union

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_uses_of_the_spelling_outside_the_binding_model,
)
from riktigrefactor.imports_of_another_file import check_no_import_only_may_mean
from riktigrefactor.members_with_a_role import check_function_has_no_role
from riktigrefactor.names_in_strings import (
    find_access_by_spelling,
    global_may_be_rebound,
)
from riktigrefactor.protocol import (
    KEEP_NAME_OPTION,
    KEEP_OPTION,
    GivenLocation,
    Location,
    LocationToFind,
    RefusalCodes,
    RefusalError,
    ReplaceDuplicateFunctionRequest,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    location_from_json,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    UsageError,
    parse_position,
    required_name,
)
from riktigrefactor.selection_pattern import (
    check_location_pattern,
    check_selection_pattern,
    with_further_locations_found,
)
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    lines_of_statement,
    start_including_comments_above,
    statement_fills_its_lines,
)
from riktigrefactor.strings_as_types import check_no_string_names_as_a_type
from riktigrefactor.verification import OffsetShifter, verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class ReplaceDuplicateFunctionCodes:
    """The refusal codes of Replace Duplicate Function (see refusal-codes.md)."""

    NOT_A_MODULE_FUNCTION = "not-a-module-function"
    FUNCTIONS_NOT_EQUIVALENT = "functions-not-equivalent"
    DUPLICATE_USED_OTHERWISE = "duplicate-used-otherwise"
    DEFINITION_ORDER_MATTERS = "definition-order-matters"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_NODES_WITH_THEIR_OWN_QUALIFIED_NAME = (
    *_FUNCTION_NODES,
    ast.ClassDef,
    ast.Lambda,
    ast.GeneratorExp,
)
_LOGGING_METHOD_NAMES = frozenset(
    {
        "debug",
        "info",
        "warning",
        "warn",
        "error",
        "exception",
        "critical",
        "log",
        "findCaller",
    }
)
_ITSELF = "<the function itself>"


@experimental_refactoring
def replace_duplicate_function(
    request: ReplaceDuplicateFunctionRequest, workspace: Workspace
) -> Result:
    request = with_further_locations_found(request, workspace)
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    duplicate = _function_at(context, file, file.offset_of_position(request.position))
    kept = _function_to_keep(context, file, request)
    if kept is duplicate:
        raise RefusalError(
            ReplaceDuplicateFunctionCodes.NOT_A_MODULE_FUNCTION,
            "The function to keep is the duplicate itself.",
        )
    _check_equivalent(file, kept, duplicate)
    _check_definition_order(file, kept, duplicate)
    duplicate_symbol = Symbol(SymbolKind.BINDING, file.module_key, (), duplicate.name)
    check_function_has_no_role(
        context, duplicate_symbol, file.location_of_node(duplicate)
    )
    check_no_string_names_as_a_type(context, duplicate.name)
    kept_symbol = Symbol(SymbolKind.BINDING, file.module_key, (), kept.name)
    check_no_import_only_may_mean(context, duplicate_symbol)
    calls = _calls_to_retarget(context, file, duplicate, duplicate_symbol)
    for symbol in (duplicate_symbol, kept_symbol):
        for _, description, where in find_access_by_spelling(context, [symbol]):
            raise RefusalError(
                ReplaceDuplicateFunctionCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may use {symbol.name} by its spelling.",
                where,
            )
    for description, where in find_uses_of_the_spelling_outside_the_binding_model(
        context, duplicate.name
    ):
        raise RefusalError(
            ReplaceDuplicateFunctionCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may mean {duplicate.name}.",
            where,
        )
    removal = _edit_removing_definition(workspace, file, duplicate)
    edits = (
        removal,
        *(
            workspace.edit(file.path, call.start_offset, call.end_offset, kept.name)
            for call in calls
        ),
    )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_result(
        workspace, new_workspace, file.path, edits, duplicate, kept_symbol, calls
    )
    warnings = warnings_about(
        context, duplicate_symbol, f"would have to use {kept.name}"
    )
    return Success(workspace.root_text, edits, warnings)


def _not_a_module_function(name: str) -> RefusalError:
    return RefusalError(
        ReplaceDuplicateFunctionCodes.NOT_A_MODULE_FUNCTION,
        f"{name} is not a function defined exactly once by a def directly in this file's module, which nothing else rebinds.",
    )


def _function_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> _FunctionNode:
    at_cursor = context.bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise RefusalError(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    symbol = at_cursor[0].symbol
    if not (symbol.is_module_global and symbol.module == file.module_key):
        raise _not_a_module_function(at_cursor[0].source_name)
    return _function_named(context, file, symbol.name)


def _function_to_keep(
    context: AnalyzedWorkspace,
    file: SourceFile,
    request: ReplaceDuplicateFunctionRequest,
) -> _FunctionNode:
    if request.keep is None:
        return _function_named(context, file, request.keep_name)
    check_location_pattern(request.keep, context.workspace)
    if context.workspace.file(request.keep.file).path != file.path:
        raise RefusalError(
            ReplaceDuplicateFunctionCodes.NOT_A_MODULE_FUNCTION,
            "The function to keep is in another file, which is not supported.",
            request.keep,
        )
    return _function_at(context, file, file.offset_of_position(request.keep.start))


def _function_named(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> _FunctionNode:
    symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
    definitions = context.bindings.binding_occurrences_of(symbol)
    if (
        len(definitions) == 1
        and definitions[0].role is OccurrenceRole.DEFINITION
        and definitions[0].node in file.tree.body
        and isinstance(definitions[0].node, _FUNCTION_NODES)
        and not global_may_be_rebound(context, symbol)
        and not name.startswith("__")
    ):
        return definitions[0].node
    raise _not_a_module_function(name)


def _comparable_dump(function: _FunctionNode) -> str:
    """The syntax tree without the function's own name, including where the body refers to it."""
    itself = function.name

    class ForgetOwnName(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.Name:
            if node.id == itself:
                node.id = _ITSELF
            return node

    anonymous = ForgetOwnName().visit(copy.deepcopy(function))
    anonymous.name = _ITSELF
    return syntax_trees.dump(anonymous)


def _check_equivalent(
    file: SourceFile, kept: _FunctionNode, duplicate: _FunctionNode
) -> None:
    def differ(why: str) -> RefusalError:
        return RefusalError(
            ReplaceDuplicateFunctionCodes.FUNCTIONS_NOT_EQUIVALENT,
            f"{kept.name} and {duplicate.name} cannot be proven equivalent: {why}.",
            file.location_of_node(duplicate),
        )

    for function in (kept, duplicate):
        arguments = function.args
        every_argument = [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            arguments.vararg,
            arguments.kwarg,
        ]
        defaults = [
            *arguments.defaults,
            *(default for default in arguments.kw_defaults if default is not None),
        ]
        if (
            function.decorator_list
            or getattr(function, "type_params", None)
            or function.returns is not None
            or any(
                argument is not None and argument.annotation is not None
                for argument in every_argument
            )
        ):
            raise differ("a decorator, type parameter, or annotation is not supported")
        if not all(isinstance(default, ast.Constant) for default in defaults):
            raise differ(
                "a default that is not a constant is a separate object for each function"
            )
        for node in [
            inner for statement in function.body for inner in ast.walk(statement)
        ]:
            if isinstance(node, _NODES_WITH_THEIR_OWN_QUALIFIED_NAME):
                raise differ(
                    "a body defines a function, class, lambda, or generator, whose name would change"
                )
            if isinstance(node, ast.Call):
                called = getattr(node.func, "attr", getattr(node.func, "id", None))
                if called in _LOGGING_METHOD_NAMES:
                    raise differ(
                        "a body may log, which records the name of the function"
                    )
    if _comparable_dump(kept) != _comparable_dump(duplicate):
        raise differ(
            "their parameters or bodies differ (names of parameters and locals must match too)"
        )
    if any(
        (
            isinstance(node, ast.Import)
            and any(alias.name.partition(".")[0] == "logging" for alias in node.names)
        )
        or (
            isinstance(node, ast.ImportFrom)
            and (node.module or "").partition(".")[0] == "logging"
        )
        for node in ast.walk(file.tree)
    ):
        raise differ("the file imports logging, which records the name of the function")


def _is_inert_definition(statement: ast.stmt) -> bool:
    """A statement that cannot call anything."""
    if isinstance(statement, _FUNCTION_NODES):
        defaults = [
            *statement.args.defaults,
            *(d for d in statement.args.kw_defaults if d is not None),
        ]
        annotated = statement.returns is not None or any(
            isinstance(node, ast.arg) and node.annotation is not None
            for node in ast.walk(statement.args)
        )
        return (
            not statement.decorator_list
            and not annotated
            and all(isinstance(d, ast.Constant) for d in defaults)
        )
    if isinstance(statement, ast.ClassDef):
        return not (
            statement.decorator_list or statement.bases or statement.keywords
        ) and all(_is_inert_definition(inner) for inner in statement.body)
    if isinstance(statement, ast.Assign):
        return isinstance(statement.value, ast.Constant) and all(
            isinstance(t, ast.Name) for t in statement.targets
        )
    return isinstance(statement, ast.Pass) or (
        isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
    )


def _check_definition_order(
    file: SourceFile, kept: _FunctionNode, duplicate: _FunctionNode
) -> None:
    body = file.tree.body
    first, second = body.index(kept), body.index(duplicate)
    if (
        first > second
        or not all(
            _is_inert_definition(statement) for statement in body[first + 1 : second]
        )
        or _may_call_a_function_of_the_file(body, body[:first])
    ):
        raise RefusalError(
            ReplaceDuplicateFunctionCodes.DEFINITION_ORDER_MATTERS,
            f"{kept.name} must be defined before {duplicate.name}, with only definitions that run nothing between "
            "them, and nothing before them may call into this file, so that no call could happen while either is missing.",
        )


def _may_call_a_function_of_the_file(
    module_body: list[ast.stmt], statements: list[ast.stmt]
) -> bool:
    defined_here = {
        s.name for s in module_body if isinstance(s, (*_FUNCTION_NODES, ast.ClassDef))
    }
    return any(
        isinstance(node, ast.Name) and node.id in defined_here
        for statement in statements
        if not _is_inert_definition(statement)
        for node in ast.walk(statement)
    )


def _calls_to_retarget(
    context: AnalyzedWorkspace,
    file: SourceFile,
    duplicate: _FunctionNode,
    symbol: Symbol,
) -> list[Occurrence]:
    def used(occurrence: Occurrence, why: str) -> RefusalError:
        where = context.file(occurrence.file).location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        return RefusalError(
            ReplaceDuplicateFunctionCodes.DUPLICATE_USED_OTHERWISE,
            f"{symbol.name} {why}.",
            where,
        )

    start, end = file.start_offset(duplicate), file.end_offset(duplicate)
    calls = []
    for occurrence in context.bindings.occurrences:
        if occurrence.node is duplicate or not context.bindings.may_use(
            occurrence, symbol
        ):
            continue
        if occurrence.file != file.path:
            raise used(occurrence, "is used from another file")
        if start <= occurrence.start_offset < end:
            continue
        parent = context.parents.of(file, occurrence.node)
        is_call = isinstance(parent, ast.Call) and parent.func is occurrence.node
        if (
            occurrence.role is not OccurrenceRole.READ
            or not is_call
            or occurrence.alternatives
        ):
            raise used(occurrence, "is used other than by calling it")
        calls.append(occurrence)
    return calls


def _edit_removing_definition(
    workspace: Workspace, file: SourceFile, duplicate: _FunctionNode
) -> TextEdit:
    _, end = lines_of_statement(file, duplicate)
    start = start_including_comments_above(file, duplicate)
    if not statement_fills_its_lines(file, duplicate):
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION,
            f"{duplicate.name} shares its line.",
            file.location_of_node(duplicate),
        )
    following = file.text[end:]
    if following.strip():
        end += len(following) - len(following.lstrip("\r\n"))
    else:
        end = len(file.text)
        kept_text = file.text[:start].rstrip()
        start = file.text.index("\n", len(kept_text)) + 1
    return workspace.edit(file.path, start, end, "")


def _verify_result(
    old_workspace: Workspace,
    new_workspace: Workspace,
    path: str,
    edits: tuple[TextEdit, ...],
    duplicate: _FunctionNode,
    kept_symbol: Symbol,
    calls: list[Occurrence],
) -> None:
    """Every retargeted call binds to the kept function, and nothing else about the syntax tree changed."""
    shifter = OffsetShifter(old_workspace.edit_spans(edits)[path])
    spans = shifter.spans
    new_occurrences = analyze_workspace(new_workspace).occurrences_in_file(path)
    for call in calls:
        index = next(
            i for i, span in enumerate(spans) if span.start_offset == call.start_offset
        )
        new_start, _ = shifter.new_span_bounds(index)
        found = [
            occurrence
            for occurrence in new_occurrences
            if occurrence.start_offset == new_start
        ]
        if [(o.symbol, o.alternatives) for o in found] != [(kept_symbol, ())]:
            raise RefusalError(
                ReplaceDuplicateFunctionCodes.DUPLICATE_USED_OTHERWISE,
                f"Where {duplicate.name} is called, {kept_symbol.name} means something else.",
            )
    old_file = old_workspace.files[path]
    called = [call.expression_node for call in calls]
    retargeted = {(node.lineno, node.col_offset) for node in called}

    class Retarget(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.Name:
            if (node.lineno, node.col_offset) in retargeted:
                node.id = kept_symbol.name
            return node

    expected = copy.deepcopy(old_file.tree)
    del expected.body[old_file.tree.body.index(duplicate)]
    if syntax_trees.dump(Retarget().visit(expected)) != syntax_trees.dump(
        new_workspace.file(path).tree
    ):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "More than the calls and the duplicate changed.",
        )


def _request_from_options(
    location: Location, options: dict[str, Any]
) -> ReplaceDuplicateFunctionRequest:
    if (KEEP_OPTION in options) == (KEEP_NAME_OPTION in options):
        raise ValueError(f'the option "{KEEP_OPTION}" is needed.')
    keep, keep_name = None, None
    if KEEP_OPTION in options:
        keep = location_from_json(options[KEEP_OPTION], location.file, is_cursor=True)
    else:
        keep_name = required_name(options, KEEP_NAME_OPTION)
    return ReplaceDuplicateFunctionRequest(
        location.file,
        location.start,
        keep_name,
        location.selection_pattern,
        keep=keep,
    )


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--keep-at",
        metavar="LINE:COLUMN",
        help="the function to keep: a position on its name",
    )
    command.add_argument(
        "--keep-file",
        metavar="FILE",
        help="the file of the function to keep (default: --file)",
    )
    command.add_argument(
        "--keep-selection-pattern",
        metavar="REGEX",
        help="a regular expression that checks --keep-at, or gives the function to keep without it",
    )
    command.add_argument("--keep", help=argparse.SUPPRESS)  # an older form: its name


def _request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> ReplaceDuplicateFunctionRequest:
    file = arguments.keep_file or location.file
    pattern = arguments.keep_selection_pattern
    marked = arguments.labeled_locations.get(KEEP_OPTION, [])
    given: list[GivenLocation] = list(marked)
    if arguments.keep_at is not None:
        position = parse_position(arguments.keep_at)
        given.append(Location(file, position, position, pattern))
    elif pattern is not None:
        given.append(LocationToFind(file, pattern))
    elif arguments.keep_file is not None:
        raise UsageError("--keep-file needs --keep-at or --keep-selection-pattern.")
    if len(given) + (arguments.keep is not None) != 1:
        raise UsageError(
            "Give the function to keep once, with --keep-at or --keep-selection-pattern."
        )
    return ReplaceDuplicateFunctionRequest(
        location.file,
        location.start,
        arguments.keep,
        location.selection_pattern,
        keep=given[0] if given else None,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="replace-duplicate-function",
    help="call an identical function instead of the one at the cursor, and delete it",
    location_kind=AtCursor(),
    request_class=ReplaceDuplicateFunctionRequest,
    run=replace_duplicate_function,
    request_from_options=_request_from_options,
    add_command_line_options=_add_options,
    request_from_command_line=_request_from_command_line,
)
